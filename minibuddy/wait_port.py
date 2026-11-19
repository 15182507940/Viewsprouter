"""等后端端口通（给 run.bat 的「后台隐藏启动」用）。

【已被 boot.py 取代 · 2026-11-19】
合并进 boot.py 了，run.bat 不再调用这里。合并的两个理由：
  1. 为了等端口再起一个解释器，白花 0.45 秒；
  2. 那个「稳定复查固定 sleep 2 秒」让每次正常启动都多等 2 秒，
     而真正的失败（依赖缺失/端口被抢）在 0.2 秒内就退出了。

为什么需要它：原来 run.bat 结尾是 `python app.py`，控制台一直开着，起没起来一眼能看到。
现在改成后台启动、黑色窗口立刻关掉，就必须有程序替用户确认「真的起来了」——
否则启动失败时，用户只会看到一个打不开的网页，什么线索都没有。

除了「能连上」，还要再等 2 秒复查一次：
后台进程如果刚起来就死（依赖缺失、端口被抢、.env 写错），只查一次会误判成成功。

退出码：0 = 端口通了且稳定；1 = 没起来 / 起来又挂了（会打印 backend.log 末尾）
"""
import os
import socket
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.getenv("PORT", "8000"))
LOGDIR = os.path.join(HERE, "logs")
LOG = os.path.join(LOGDIR, "backend.log")
os.makedirs(LOGDIR, exist_ok=True)


def port_open(port, timeout=0.4):
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout)
        s.close()
        return True
    except OSError:
        return False


def tail(n=15):
    if not os.path.exists(LOG):
        return "（没有 backend.log —— 后端可能根本没启动）"
    try:
        with open(LOG, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except Exception as e:
        return f"（读日志失败：{e}）"
    body = "".join(lines[-n:]).rstrip()
    return body or "（backend.log 是空的）"


def wait_open(seconds):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if port_open(PORT):
            return True
        time.sleep(0.4)
    return False


def main():
    if "--tail" in sys.argv:
        print(tail(15))
        return 0
    if not wait_open(20):
        print(f"[!] 等了 20 秒，127.0.0.1:{PORT} 还是没通。")
        print("--- backend.log 最后 15 行 ---")
        print(tail(15))
        return 1
    # 稳定复查：刚起来就死的，多半是端口被抢 / 依赖缺失 / .env 写错
    time.sleep(2.0)
    if not port_open(PORT):
        print(f"[!] 端口 {PORT} 起来后又断了（进程刚启动就退出了）。")
        print("--- backend.log 最后 15 行 ---")
        print(tail(15))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
