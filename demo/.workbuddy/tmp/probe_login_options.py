"""验证：程序打开的浏览器里，抖音登录弹窗除了扫码还有没有别的登录方式。

如果存在「验证码登录 / 密码登录」，那么「用户只需要登录」就能成立：
程序开浏览器 → 用户在窗口里用手机号登录一次 → profile 持久化 → 以后全自动。
如果只有扫码、且扫码被风控（只给占位图），这条路就彻底不通。
"""
import base64
import json
import os
import socket
import struct
import subprocess
import time
import urllib.request

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PROFILE = r"C:\tmp\dy_login_probe"
PORT = 9511
OUT = r"D:/My Boys/信息破茧/demo/.workbuddy/tmp"


class WS:
    def __init__(self, url):
        rest = url[5:]
        hostport, path = rest.split("/", 1)
        host, port = hostport.split(":")
        self.sock = socket.create_connection((host, int(port)), timeout=20)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET /{path} HTTP/1.1\r\nHost: {hostport}\r\n"
                           f"Upgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.sock.recv(4096)
        self.buf = buf.split(b"\r\n\r\n", 1)[1]

    def _recv(self, n):
        while len(self.buf) < n:
            c = self.sock.recv(65536)
            if not c:
                raise ConnectionError
            self.buf += c
        o, self.buf = self.buf[:n], self.buf[n:]
        return o

    def send(self, t):
        d = t.encode()
        m = os.urandom(4)
        mk = bytes(b ^ m[i % 4] for i, b in enumerate(d))
        n = len(d)
        h = b"\x81"
        if n < 126:
            h += struct.pack("!B", 0x80 | n)
        elif n < 65536:
            h += struct.pack("!BH", 0x80 | 126, n)
        else:
            h += struct.pack("!BQ", 0x80 | 127, n)
        self.sock.sendall(h + m + mk)

    def recv(self):
        while True:
            b0, b1 = self._recv(2)
            ln = b1 & 0x7F
            if ln == 126:
                ln = struct.unpack("!H", self._recv(2))[0]
            elif ln == 127:
                ln = struct.unpack("!Q", self._recv(8))[0]
            p = self._recv(ln) if ln else b""
            if b0 & 0x0F == 0x1:
                return p.decode("utf-8", "ignore")


class CDP:
    def __init__(self, url):
        self.ws = WS(url)
        self.i = 0

    def call(self, method, params=None, sid=None, timeout=60):
        self.i += 1
        mid = self.i
        msg = {"id": mid, "method": method, "params": params or {}}
        if sid:
            msg["sessionId"] = sid
        self.ws.send(json.dumps(msg))
        dl = time.time() + timeout
        while time.time() < dl:
            ev = json.loads(self.ws.recv())
            if ev.get("id") == mid:
                if "error" in ev:
                    raise RuntimeError(f"{method}: {ev['error']}")
                return ev.get("result", {})
        raise TimeoutError(method)


def main():
    os.makedirs(PROFILE, exist_ok=True)
    proc = subprocess.Popen(
        [EDGE, f"--remote-debugging-port={PORT}", f"--user-data-dir={PROFILE}",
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
        return

    c = CDP(ver["webSocketDebuggerUrl"])
    tid = c.call("Target.createTarget", {"url": "about:blank"})["targetId"]
    sid = c.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
    page = lambda m, p=None, t=90: c.call(m, p, sid, t)

    page("Page.enable")
    page("Emulation.setUserAgentOverride", {
        "userAgent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36 Edg/155.0.0.0")})

    print("1) 打开抖音，让页面先跑完风控组件…")
    page("Page.navigate", {"url": "https://www.douyin.com/"})
    time.sleep(10)

    def ev(expr, aw=False):
        r = page("Runtime.evaluate", {"expression": expr, "returnByValue": True,
                                      "awaitPromise": aw}, 90)
        return r.get("result", {}).get("value")

    # 模拟人的预热动作：滚动、移动鼠标
    ev("window.scrollBy(0, 300); window.scrollBy(0, -200); 1")
    time.sleep(2)
    print("   当前地址:", ev("location.href"))
    print("   有登录按钮:", ev("""[...document.querySelectorAll('button,div,span,a')]
        .some(e => (e.textContent||'').trim() === '登录' && e.offsetParent)"""))

    print("2) 点开登录弹窗（真实鼠标事件）")
    pos = ev("""
    (() => {
      const el = [...document.querySelectorAll('button,div,span,a')]
        .filter(e => (e.textContent||'').trim() === '登录' && e.offsetParent &&
                     e.getBoundingClientRect().width > 8 &&
                     e.getBoundingClientRect().top < 240)
        .sort((a,b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top)[0];
      if (!el) return null;
      const r = el.getBoundingClientRect();
      return JSON.stringify({x: r.left + r.width/2, y: r.top + r.height/2});
    })()
    """)
    print("   位置:", pos)
    if pos:
        p = json.loads(pos)
        for t in ("mouseMoved", "mousePressed", "mouseReleased"):
            page("Input.dispatchMouseEvent", {
                "type": t, "x": p["x"], "y": p["y"],
                "button": "left" if t != "mouseMoved" else "none",
                "clickCount": 1 if t != "mouseMoved" else 0})
            time.sleep(0.12)

    time.sleep(4)

    print("\n3) 登录弹窗里的文本（找替代登录方式）")
    txt = ev("""
    (() => {
      const nodes = [...document.querySelectorAll('div,span,p,button,a')]
        .filter(e => e.offsetParent && e.children.length === 0)
        .map(e => (e.textContent || '').trim())
        .filter(t => t && t.length < 24);
      return JSON.stringify([...new Set(nodes)].slice(0, 60));
    })()
    """)
    print("  ", txt)

    print("\n4) 是否出现二维码 <img>（含占位图）")
    print("  ", ev("""
    (() => {
      const img = document.querySelector('#animate_qrcode_container img') ||
                  document.querySelector('img[aria-label="二维码"]');
      if (!img) return '无 img 元素';
      const s = img.getAttribute('src') || '';
      return JSON.stringify({len: s.length, head: s.slice(0, 30),
                             w: img.width, h: img.height});
    })()
    """))

    print("\n5) 截图")
    shot = page("Page.captureScreenshot", {"format": "png"})
    data = shot.get("data")
    if data:
        with open(os.path.join(OUT, "dy_login_options.png"), "wb") as f:
            f.write(base64.b64decode(data))
        print("   已存 dy_login_options.png")

    print("\n6) 关浏览器")
    try:
        c.call("Browser.close")
    except Exception:
        pass
    time.sleep(1)
    if proc.poll() is None:
        proc.terminate()


if __name__ == "__main__":
    main()
