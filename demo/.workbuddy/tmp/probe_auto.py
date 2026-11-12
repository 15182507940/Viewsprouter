"""验证：复用用户 Edge 的登录态，启动受控浏览器，能否直接读到抖音账号。

原理：Chromium 的 cookie 加密密钥存在 profile 的 `Local State` 里，用 Windows
DPAPI 加密（绑定当前登录的 Windows 用户）。在**同一台机器、同一个 Windows 用户**
下整目录复制，密钥依然能解开，所以副本里带着有效的登录 cookie。

如果这个能通，用户就完全不用扫码 —— 程序自己打开浏览器、自己采集。
"""
import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import time
import urllib.request

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SRC_USER_DATA = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\User Data")
DST = r"C:\tmp\dy_auto_probe"
PORT = 9501


class WS:
    def __init__(self, url):
        rest = url[5:]
        hostport, path = rest.split("/", 1)
        host, port = hostport.split(":")
        self.sock = socket.create_connection((host, int(port)), timeout=20)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET /{path} HTTP/1.1\r\nHost: {hostport}\r\n"
               f"Upgrade: websocket\r\nConnection: Upgrade\r\n"
               f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.sock.recv(4096)
        self.buf = buf.split(b"\r\n\r\n", 1)[1]

    def _recv(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send(self, text):
        data = text.encode()
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        n = len(data)
        hdr = b"\x81"
        if n < 126:
            hdr += struct.pack("!B", 0x80 | n)
        elif n < 65536:
            hdr += struct.pack("!BH", 0x80 | 126, n)
        else:
            hdr += struct.pack("!BQ", 0x80 | 127, n)
        self.sock.sendall(hdr + mask + masked)

    def recv(self):
        while True:
            b0, b1 = self._recv(2)
            opcode = b0 & 0x0F
            length = b1 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv(8))[0]
            payload = self._recv(length) if length else b""
            if opcode == 0x1:
                return payload.decode("utf-8", "ignore")
            if opcode == 0x8:
                raise ConnectionError("server closed")


class CDP:
    def __init__(self, ws_url):
        self.ws = WS(ws_url)
        self.id = 0
        self.pending = []

    def call(self, method, params=None, session_id=None, timeout=30):
        self.id += 1
        mid = self.id
        msg = {"id": mid, "method": method, "params": params or {}}
        if session_id:
            msg["sessionId"] = session_id
        self.ws.send(json.dumps(msg))
        dl = time.time() + timeout
        while time.time() < dl:
            ev = json.loads(self.ws.recv())
            if ev.get("id") == mid:
                if "error" in ev:
                    raise RuntimeError(f"{method}: {ev['error']}")
                return ev.get("result", {})
        raise TimeoutError(method)


def copy_profile():
    if os.path.exists(DST):
        shutil.rmtree(DST, ignore_errors=True)
    os.makedirs(os.path.join(DST, "Default", "Network"), exist_ok=True)

    # 关键：加密密钥在这两个文件里，缺一个 cookie 就解不开
    shutil.copy2(os.path.join(SRC_USER_DATA, "Local State"),
                 os.path.join(DST, "Local State"))

    got = []
    for name in ("Cookies", "Cookies-wal", "Cookies-shm"):
        s = os.path.join(SRC_USER_DATA, "Default", "Network", name)
        if os.path.exists(s):
            try:
                shutil.copy2(s, os.path.join(DST, "Default", "Network", name))
                got.append(name)
            except Exception as e:
                print(f"  复制 {name} 失败：{e}")
    # Edge 有时把 Cookies 放在 Default 根下（老版本）
    legacy = os.path.join(SRC_USER_DATA, "Default", "Cookies")
    if not got and os.path.exists(legacy):
        shutil.copy2(legacy, os.path.join(DST, "Default", "Cookies"))
        got.append("Default/Cookies(legacy)")

    print("  已复制:", ", ".join(got) or "无")
    return bool(got)


def main():
    print("1) 复制用户 profile（只带 cookie 与密钥，不带历史/密码）")
    if not copy_profile():
        print("FAIL: 没复制到 cookie")
        return

    print("2) 启动浏览器（带远程调试，用复制出来的 profile）")
    proc = subprocess.Popen(
        [EDGE, f"--remote-debugging-port={PORT}", f"--user-data-dir={DST}",
         "--no-first-run", "--no-default-browser-check",
         "--disable-blink-features=AutomationControlled",
         "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    ver = None
    for _ in range(40):
        time.sleep(0.5)
        try:
            ver = json.loads(urllib.request.urlopen(
                f"http://127.0.0.1:{PORT}/json/version", timeout=3).read().decode())
            break
        except Exception:
            pass
    if not ver:
        print("FAIL: 调试端口没起来")
        proc.terminate()
        return
    print("   ", ver["Browser"])

    c = CDP(ver["webSocketDebuggerUrl"])
    tid = c.call("Target.createTarget", {"url": "about:blank"})["targetId"]
    sid = c.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
    page = lambda m, p=None, t=60: c.call(m, p, sid, t)

    page("Page.enable")
    print("3) 打开抖音…")
    page("Page.navigate", {"url": "https://www.douyin.com/"})
    time.sleep(9)

    def ev(expr, await_promise=False):
        r = page("Runtime.evaluate", {
            "expression": expr, "returnByValue": True,
            "awaitPromise": await_promise}, 90)
        return r.get("result", {}).get("value")

    print("   实际地址:", ev("location.href"))
    print("   cookie 长度:", ev("document.cookie.length"))

    print("4) 问抖音「我是谁」")
    me = ev("""
    (async () => {
      try {
        const r = await fetch('https://www.douyin.com/aweme/v1/web/user/profile/self/?',
                              {credentials:'include'});
        const j = await r.json();
        if (j && j.user && j.user.sec_uid) {
          return JSON.stringify({ok:true, name:j.user.nickname,
                                 sec:j.user.sec_uid.slice(0,12),
                                 uid:j.user.uid});
        }
        return JSON.stringify({ok:false, keys:Object.keys(j||{}).slice(0,8),
                               sc:j&&j.status_code});
      } catch (e) { return JSON.stringify({ok:false, err:String(e)}); }
    })()
    """, True)
    print("   结果:", me)

    if me and '"ok":true' in me:
        print("\n✅ 登录态复用成功 —— 用户完全不用扫码，程序可以自己采集")
        print("5) 试读一页观看历史")
        h = ev("""
        (async () => {
          try {
            const r = await fetch('https://www.douyin.com/aweme/v1/web/history/read/?count=20&cursor=0',
                                  {credentials:'include'});
            const j = await r.json();
            const n = (j && j.aweme_list || []).length;
            return JSON.stringify({ok:true, count:n, has_more:!!(j&&j.has_more),
                                   sc:j&&j.status_code});
          } catch (e) { return JSON.stringify({ok:false, err:String(e)}); }
        })()
        """, True)
        print("   结果:", h)
    else:
        print("\n❌ 没读到账号 —— 需要扫码，或 cookie 已失效")

    print("\n关闭测试浏览器…")
    try:
        c.call("Browser.close")
    except Exception:
        pass
    time.sleep(2)
    if proc.poll() is None:
        proc.terminate()


if __name__ == "__main__":
    main()
