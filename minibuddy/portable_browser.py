"""随包携带的便携 Chromium：让「只有 IE」的机器也能真扫码登录、真采集。

为什么必须自带
--------------
抖音（B站也一样）的网页版现在是现代前端，IE11 打开是白屏，在 IE 里根本登不上。
所以「在 IE 里登录一次」这条路对抖音是死的：不是用户不肯登录，是 IE 渲染不了那页面。
要在这台机器上真的采到数据，只能把浏览器一起带上：

    程序启动自带的 Chromium → 用户在窗口里扫码登录一次
    → 采集端照旧走 CDP 读数据（和「用户自己装了 Edge」时完全同一条代码路径）

登录态记在这个浏览器自己的 profile 里，下次不用再扫。

东西放哪
--------
· 压缩包：打包态在 exe 解包根 `_browser/chrome.tar.xz`，开发态在仓库 `_browser/`。
· 解压到：`%LOCALAPPDATA%\\Viewsprouter\\_browser\\chrome-win`（只解一次）。
· profile：`%LOCALAPPDATA%\\Viewsprouter\\_browser\\profile`（登录态就存这儿）。
"""
import os
import shutil
import socket
import subprocess
import sys
import tarfile
import threading
import time

_ARCHIVE_NAME = "chrome.tar.xz"
_UNPACK_DIR = "chrome-win"
_EXE_REL = os.path.join("chrome-win", "chrome.exe")

_LOCK = threading.Lock()
_EXTRACTING = {"running": False, "done": False, "error": ""}
_PROC = {"p": None}


# ---------------------------------------------------------------- 路径
def _res_candidates():
    out = []
    base = getattr(sys, "_MEIPASS", "") or ""
    if base:
        out.append(os.path.join(base, "_browser"))
    here = os.path.dirname(os.path.abspath(__file__))
    out.append(os.path.join(here, "_browser"))
    out.append(os.path.join(os.path.dirname(here), "_browser"))
    return out


def archive_path():
    for d in _res_candidates():
        p = os.path.join(d, _ARCHIVE_NAME)
        if os.path.isfile(p):
            return p
    return ""


def _disabled():
    """测试 / 冒烟时用：设了 MW_NO_BUILTIN_BROWSER=1 就当作没有内置浏览器。"""
    return (os.environ.get("MW_NO_BUILTIN_BROWSER") or "").strip().lower() in ("1", "true", "yes")


def bundled():
    """包里有浏览器（还没解压也算）。"""
    return not _disabled() and (bool(archive_path()) or installed())


def payload_dir():
    """可写目录：%LOCALAPPDATA%\\Viewsprouter\\_browser。"""
    try:
        import runtime_paths
        ws = runtime_paths.workspace_root()
        base = os.path.dirname(os.path.abspath(ws))
    except Exception:
        base = os.path.join(os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP") or ".",
                            "Viewsprouter")
    return os.path.join(base, "_browser")


def chrome_exe():
    return os.path.join(payload_dir(), _EXE_REL)


def profile_dir():
    return os.path.join(payload_dir(), "profile")


def installed():
    return not _disabled() and os.path.isfile(chrome_exe())


# ---------------------------------------------------------------- 解压
def _extract_sync(progress=None):
    ar = archive_path()
    if not ar:
        return False, "安装包里没有内置浏览器（_browser/chrome.tar.xz 缺失）"
    dst = payload_dir()
    if os.path.isdir(os.path.join(dst, _UNPACK_DIR)):
        shutil.rmtree(os.path.join(dst, _UNPACK_DIR), ignore_errors=True)
    os.makedirs(dst, exist_ok=True)
    try:
        with tarfile.open(ar, "r:xz") as t:
            members = t.getmembers()
            total = len(members) or 1
            for i, m in enumerate(members):
                t.extract(m, dst)
                if progress and (i % 40 == 0):
                    progress(int(i * 100 / total))
    except Exception as e:
        return False, "解压内置浏览器失败：%s" % e
    if not installed():
        return False, "解压完成但没找到 chrome.exe"
    return True, ""


def ensure_extracted(progress=None):
    """保证 chrome.exe 就位。第一次要解压 200MB 左右，约 10–30 秒。"""
    if installed():
        return True, ""
    with _LOCK:
        if installed():
            return True, ""
        _EXTRACTING["running"] = True
        _EXTRACTING["done"] = False
        _EXTRACTING["error"] = ""
        try:
            ok, err = _extract_sync(progress)
        finally:
            _EXTRACTING["running"] = False
            _EXTRACTING["done"] = ok
            _EXTRACTING["error"] = err
        return ok, err


def extract_state():
    return dict(_EXTRACTING)


# ---------------------------------------------------------------- 调试端点
def _read_endpoint(prof=None):
    """读 profile 下的 DevToolsActivePort（Chrome 自己写的），确认端口活着。"""
    prof = prof or profile_dir()
    try:
        with open(os.path.join(prof, "DevToolsActivePort"), "r",
                  encoding="utf-8", errors="ignore") as f:
            lines = f.read().strip().splitlines()
        port = int(lines[0].strip())
        route = lines[1].strip() if len(lines) > 1 else ""
    except Exception:
        return None
    if not (0 < port < 65536) or not route.startswith("/devtools/browser"):
        return None
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=0.8)
        s.shutdown(socket.SHUT_RDWR)
        s.close()
    except Exception:
        return None
    return {"url": "ws://127.0.0.1:%d%s" % (port, route), "port": port,
            "browser": "Chromium（内置）"}


def browser_entry():
    """给 douyin_live.find_browsers() 用的一条记录；没内置浏览器就返回 None。"""
    if not bundled():
        return None
    prof = profile_dir()
    return {"id": "builtin", "label": "内置浏览器", "dir": prof,
            "debugging": bool(_read_endpoint(prof))}


def running():
    return bool(_read_endpoint())


# ---------------------------------------------------------------- 启动
def _alive():
    p = _PROC.get("p")
    return bool(p and p.poll() is None)


def ensure_running(url="https://www.douyin.com/", timeout=40):
    """启动（或复用）内置浏览器，等调试端口可用。返回 (ok, 说明)。"""
    ok, err = ensure_extracted()
    if not ok:
        return False, err

    ep = _read_endpoint()
    if ep:
        return True, "内置浏览器已在运行"

    prof = profile_dir()
    try:
        os.makedirs(prof, exist_ok=True)
    except Exception as e:
        return False, "创建浏览器目录失败：%s" % e

    # 残留的 DevToolsActivePort 会让读端点误判，先清掉
    try:
        os.remove(os.path.join(prof, "DevToolsActivePort"))
    except Exception:
        pass

    args = [chrome_exe(),
            "--user-data-dir=" + prof,
            "--remote-debugging-port=0",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-features=Translate,GlobalMediaControls",
            "--start-maximized"]
    # Windows 上的 Chrome 不读 HTTP_PROXY 环境变量，只读系统设置。有些机器（公司网络、
    # 校园网）只在环境变量里配了代理，这里顺手带过去，省得用户看到「未连接到互联网」。
    proxy = (os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
             or os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy") or "").strip()
    if proxy:
        args.append("--proxy-server=" + proxy)
    args.append(url)
    try:
        _PROC["p"] = subprocess.Popen(args, close_fds=True)
    except Exception as e:
        return False, "启动内置浏览器失败：%s" % e

    t0 = time.time()
    while time.time() - t0 < timeout:
        if _read_endpoint(prof):
            focus_page()
            return True, "内置浏览器已启动"
        time.sleep(0.4)
    return False, "内置浏览器启动超时（调试端口没起来）"


def focus_page(timeout=10):
    """把浏览器窗口切到最前面。

    IE 是全屏的，浏览器若开在后面，用户会以为「什么都没发生」——
    这正是「点了抖音没反应」的常见观感。所以拉起来之后主动抢一次焦点。
    """
    ep = _read_endpoint()
    if not ep:
        return False
    try:
        import cdp
        c = cdp.CDP(ep["url"], timeout=timeout)
    except Exception:
        return False
    try:
        targets = (c.call("Target.getTargets", timeout=timeout) or {}).get("targetInfos", [])
        pages = [t for t in targets if t.get("type") == "page"]
        if not pages:
            return False
        page = next((t for t in pages if "douyin" in (t.get("url") or "")), pages[0])
        sid = c.call("Target.attachToTarget",
                     {"targetId": page["targetId"], "flatten": True}, timeout=timeout)["sessionId"]
        c.call("Page.bringToFront", session_id=sid, timeout=timeout)
        return True
    except Exception:
        return False
    finally:
        try:
            c.close()
        except Exception:
            pass


def stop():
    p = _PROC.get("p")
    if p and p.poll() is None:
        try:
            p.terminate()
        except Exception:
            pass
    _PROC["p"] = None


# ---------------------------------------------------------------- 登录态
_DY_COOKIES = ("sessionid", "sessionid_ss", "sid_tt")
_BILI_COOKIES = ("SESSDATA", "DedeUserID")


def cookies(names=None, timeout=12, domain="douyin.com"):
    """从内置浏览器里读 cookie（含 HttpOnly：走 CDP 的 Storage.getCookies）。

    domain 只用于「按平台过滤」：同一个浏览器里同时有抖音和 B站 的 cookie，
    读取时按域名挑，免得多平台串味。
    """
    ep = _read_endpoint()
    if not ep:
        return {}
    try:
        import cdp
        c = cdp.CDP(ep["url"], timeout=timeout)
    except Exception:
        return {}
    try:
        r = c.call("Storage.getCookies", timeout=timeout) or {}
        out = {}
        for ck in (r.get("cookies") or []):
            n = ck.get("name") or ""
            if names and n not in names:
                continue
            if domain and names and domain not in (ck.get("domain") or ""):
                continue
            out[n] = ck.get("value") or ""
        return out
    except Exception:
        return {}
    finally:
        try:
            c.close()
        except Exception:
            pass


def douyin_logged_in():
    ck = cookies(_DY_COOKIES)
    return any(ck.get(n) for n in _DY_COOKIES)


def bili_logged_in():
    ck = cookies(_BILI_COOKIES, domain="bilibili.com")
    return any(ck.get(n) for n in _BILI_COOKIES)


def logged_in(platform="douyin"):
    """按平台查登录态，给 /api/douyin/browser/status 这类「不分平台」的接口用。"""
    return bili_logged_in() if str(platform).lower().startswith("bili") else douyin_logged_in()


def describe():
    if not bundled():
        return "安装包里没有内置浏览器"
    if not installed():
        return "内置浏览器待解压"
    ep = _read_endpoint()
    return "内置浏览器%s" % ("运行中" if ep else "未启动")
