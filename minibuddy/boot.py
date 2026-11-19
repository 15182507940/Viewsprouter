"""启动器：一次 Python 调用，干完「判活 → 起后端 → 等通 → 开浏览器」。

为什么要重写（原来双击到看见页面要 6 秒左右，拆开看全耗在启动本身，不是业务）：

    run.bat 里 py -3.14 -c "import sys"         0.45s   只为确认 py 在
    run.bat 里 import flask,openai,dotenv,...   1.90s   每次都完整导入一遍
    start_background.py 起一个解释器            0.45s   只为了 Popen
    wait_port.py        再起一个解释器          0.45s + 2.0s 固定复查
    ping -n 4                                   3.00s   只是让窗口别关太快

现在合成一个进程，一次解释器启动就够了；依赖检查改成戳文件（命中即跳过）；
等待端口从 2 秒固定复查改成 0.25 秒复查一次还能正常就放行。

另外加一条「快路径」：双击图标时后端十有八九本来就在跑（它是后台常驻的）。
原来那种情况仍然完整重启一遍 —— 慢，而且会把正在进行的对话状态一起丢掉。
现在先探一下 8000 上的是不是自己（/api/ping 带固定标记），是的话直接开浏览器，
0.6 秒内出页面；只有「后端没起」或「源码比它新」才真正重启。

退出码：0 = 页面可以看了；1 = 没起来（会打印 backend.log 末尾）
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.getenv("PORT", "8000"))
URL = "http://127.0.0.1:%d" % PORT

LOGDIR = os.path.join(HERE, "logs")
LOG = os.path.join(LOGDIR, "backend.log")

# 依赖检查用的模块名。注意这里只在「戳文件失效」时才真去 import。
DEPS = ("flask", "openai", "dotenv", "requests")

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_NO_WINDOW = 0x08000000

# 源码比进程晚多少秒才算「改了」：NTFS 的 mtime 精度够，但用 0.5 秒留余量，
# 免得同一秒内的两次写入被误判成「没改」。
MTIME_SLACK = 0.5


# ------------------------------------------------------------------ 探针
def port_open(timeout=0.25):
    try:
        s = socket.create_connection(("127.0.0.1", PORT), timeout)
        s.close()
        return True
    except OSError:
        return False


def ping(timeout=1.0):
    """端口上跑的是不是 Viewsprouter？是则返回 /api/ping 的 dict，否则 None。

    只探端口不够：8000 是常用端口，可能被别的程序占着。
    只看端口通就开浏览器，用户会看到别人的网页 —— 比慢更糟。
    """
    try:
        with urllib.request.urlopen(URL + "/api/ping", timeout=timeout) as r:
            info = json.loads(r.read().decode("utf-8", "ignore"))
        return info if info.get("app") == "viewsprouter" else None
    except Exception:
        return None


def newest_source_mtime():
    """后端源码最新修改时间。与 app.py 里的同名函数保持一致（三目录、只认 .py）。"""
    newest = 0.0
    for d in (HERE, os.path.join(HERE, "agent"), os.path.join(HERE, "tools")):
        try:
            for f in os.listdir(d):
                if not f.endswith(".py"):
                    continue
                try:
                    newest = max(newest, os.path.getmtime(os.path.join(d, f)))
                except OSError:
                    pass
        except OSError:
            pass
    return newest


# ------------------------------------------------------------------ 依赖
def _deps_stamp_key():
    """戳文件内容：换了 Python 解释器或改了 requirements.txt，就自动失效。"""
    req = os.path.join(HERE, "requirements.txt")
    try:
        rm = int(os.path.getmtime(req))
    except OSError:
        rm = 0
    return "%s|%d" % (sys.executable, rm)


def ensure_deps():
    """依赖齐了就直接返回；缺了才装。

    原来是每次启动都 `import flask, openai, dotenv, requests` 来验证 —— 这一句
    本身要 1.9 秒（openai 一个就 0.9 秒）。现在改成：
      · 有戳文件且和当前解释器/requirements 对得上 → 只查包目录在不在（毫秒级）；
      · 对不上 → 老老实实 import 一次，成功了写下戳文件。
    代价：以后手工 pip 卸载了某个包，戳文件不会自动发现 —— 那种情况下
    import 会失败并给出明确报错，仍然能定位。
    """
    stamp = os.path.join(HERE, ".deps.stamp")
    key = _deps_stamp_key()
    try:
        with open(stamp, encoding="utf-8") as f:
            if f.read().strip() == key:
                import importlib.util
                if all(importlib.util.find_spec(m) for m in DEPS):
                    return True
    except (OSError, ValueError):
        pass

    try:
        import flask, openai, dotenv, requests  # noqa: F401
        with open(stamp, "w", encoding="utf-8") as f:
            f.write(key)
        return True
    except ImportError:
        pass

    print("首次运行，正在安装依赖（约 1 分钟）...")
    rc = subprocess.call([sys.executable, "-m", "pip", "install", "-q", "-r",
                          os.path.join(HERE, "requirements.txt")])
    if rc != 0:
        print("[X] 依赖安装失败（flask / openai / python-dotenv / requests）。")
        print("    常见原因：pip 太旧 / 网络不通。手动重试：")
        print("    %s -m pip install -r requirements.txt" % sys.executable)
        return False
    try:
        import flask, openai, dotenv, requests  # noqa: F401
    except ImportError as e:
        print("[X] 依赖装完仍然导入失败：%s" % e)
        return False
    with open(stamp, "w", encoding="utf-8") as f:
        f.write(key)
    return True


# ------------------------------------------------------------------ 起停
def spawn():
    """后台拉起 app.py：无窗口、脱离当前控制台、日志写 backend.log。

    沿用原来 start_background.py 的做法：pythonw + DETACHED_PROCESS + CREATE_NO_WINDOW，
    三个一起上是为了「cmd 窗口关了、vbs 退了，后端还活着」。
    """
    os.makedirs(LOGDIR, exist_ok=True)
    py = sys.executable
    pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
    if os.path.exists(pyw):
        py = pyw

    env = dict(os.environ)
    if not want_browser():
        env["VIEWSPROUTER_NO_BROWSER"] = "1"

    with open(LOG, "ab", buffering=0) as log:
        log.write(("\n===== %s  启动 =====\n"
                   % time.strftime("%Y-%m-%d %H:%M:%S")).encode("utf-8"))
        proc = subprocess.Popen(
            [py, "-u", "app.py"],
            cwd=HERE, env=env,
            stdin=subprocess.DEVNULL, stdout=log, stderr=log,
            creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW,
            close_fds=True,
        )
    print("[后台] 已启动，PID %d" % proc.pid)
    return proc


def kill_pid(pid):
    try:
        subprocess.run(["taskkill", "/F", "/PID", str(pid)],
                       capture_output=True, timeout=10)
        return True
    except Exception:
        return False


def wait_free(timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not port_open(0.2):
            return True
        time.sleep(0.05)
    return not port_open(0.2)


def wait_ready(proc, timeout=25.0):
    """等后端真的能应答 /api/ping。

    原来 wait_port.py 是「端口通 + 等满 2 秒再复查」：那 2 秒是给「刚起来就崩」
    留的余量，但代价是所有正常启动都白等 2 秒。这里改成 0.25 秒后复查一次 ——
    依赖缺失/端口被抢这类失败，基本都在 0.2 秒内就退出了，够用。

    另外盯着子进程是否已经退出：它死了就立刻失败，不必陪着等满 25 秒。
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc is not None and proc.poll() is not None:
            return False        # 进程已经没了，等下去没有意义
        if port_open(0.2):
            break
        time.sleep(0.08)
    else:
        return False
    time.sleep(0.25)
    return bool(ping())


def tail(n=15):
    if not os.path.exists(LOG):
        return "（没有 backend.log —— 后端可能根本没启动）"
    try:
        with open(LOG, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except Exception as e:
        return "（读日志失败：%s）" % e
    return ("".join(lines[-n:]).rstrip() or "（backend.log 是空的）")


def want_browser():
    """要不要开浏览器：命令行 --no-browser 或环境变量都能关。

    环境变量这条是给测试和无人值守场景用的：不想让一个测量脚本
    在用户屏幕上弹出十几个标签页。
    """
    if "--no-browser" in sys.argv:
        return False
    return os.getenv("VIEWSPROUTER_NO_BROWSER", "").lower() not in ("1", "true", "yes")


def open_browser():
    import webbrowser
    webbrowser.open(URL)


# ------------------------------------------------------------------ 主流程
def main():
    if "--tail" in sys.argv:
        print(tail(15))
        return 0

    proc = None
    # ① 端口已经有人在听 —— 先问清楚是谁
    if port_open():
        info = ping()
        if info:
            src = newest_source_mtime()
            served = float(info.get("mtime") or 0)
            if src <= served + MTIME_SLACK:
                # 快路径：后端已经在跑，代码也没变。直接给页面，不动进程。
                print("[快路径] 后端已在运行（PID %s），直接打开页面" % info.get("pid"))
                if want_browser():
                    open_browser()
                return 0
            print("[重启] 后端代码有更新，重启后端以生效…")
            kill_pid(info.get("pid"))
            wait_free()
            if not ensure_deps():
                return 1
            proc = spawn()
        else:
            print("[X] %d 端口被别的程序占着（不是 Viewsprouter），本次启动取消。" % PORT)
            print("    换端口启动：set PORT=8011 后重试")
            return 1
    else:
        # ② 端口空着 —— 冷启动
        if not ensure_deps():
            return 1
        proc = spawn()

    # ③ 等它真的能应答
    if not wait_ready(proc):
        print("[X] 后端没能起来。")
        print("    常见原因：端口被抢 / 依赖缺失 / 钥匙配置异常。")
        print("    想看实时打印：双击「调试启动.bat」。")
        print("--- backend.log 最后 15 行 ---")
        print(tail(15))
        return 1

    print("[OK] 后端已就绪：%s" % URL)
    print("     日志：%s" % LOG)
    if want_browser():
        print("     页面已在浏览器打开（由后端自己拉起）")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
