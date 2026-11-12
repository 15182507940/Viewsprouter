"""验证：从 HTTPS 页面（模拟 douyin.com）能否 POST 到 http://127.0.0.1:8000。

这是控制台方案的关键风险点 —— 浏览器对「HTTPS 页面请求本机 HTTP」有
混合内容（mixed content）和私有网络访问（Private Network Access）两层限制。
服务端已返回 Access-Control-Allow-Origin: * 与 Allow-Private-Network: true，
本脚本在真实 Chromium 里确认这些头是否真的被接受。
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
PORT = 9477
PROFILE = r"C:\tmp\dy_pna_probe"


class WS:
    def __init__(self, url):
        rest = url[5:]
        hostport, path = rest.split("/", 1)
        host, port = hostport.split(":")
        self.sock = socket.create_connection((host, int(port)), timeout=15)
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

    def call(self, method, params=None, session_id=None):
        self.id += 1
        msg = {"id": self.id, "method": method, "params": params or {}}
        if session_id:
            msg["sessionId"] = session_id
        self.ws.send(json.dumps(msg))
        while True:
            ev = json.loads(self.ws.recv())
            if ev.get("id") == self.id:
                if "error" in ev:
                    raise RuntimeError(f"{method}: {ev['error']}")
                return ev.get("result", {})


def http_json(url):
    return json.loads(urllib.request.urlopen(url, timeout=5).read().decode())


def main():
    subprocess.Popen(
        [EDGE, "--headless=new", f"--remote-debugging-port={PORT}",
         f"--user-data-dir={PROFILE}", "--no-first-run",
         "--no-default-browser-check", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ver = None
    for _ in range(40):
        time.sleep(0.5)
        try:
            ver = http_json(f"http://127.0.0.1:{PORT}/json/version")
            break
        except Exception:
            pass
    if not ver:
        print("FAIL: 浏览器没起来")
        return
    print("浏览器:", ver["Browser"])

    c = CDP(ver["webSocketDebuggerUrl"])
    tid = c.call("Target.createTarget", {"url": "about:blank"})["targetId"]
    sid = c.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
    page = lambda m, p=None: c.call(m, p, sid)

    page("Page.enable")
    page("Network.enable")

    # 用真实的 HTTPS 站点模拟 douyin.com 的协议环境
    page("Page.navigate", {"url": "https://example.com/"})
    time.sleep(3)

    origin = page("Runtime.evaluate", {
        "expression": "location.origin + ' | ' + location.protocol",
        "returnByValue": True})["result"]["value"]
    print("页面环境:", origin)

    cases = [
        ("GET  pending", "http://127.0.0.1:8000/api/douyin/pending", None),
        ("POST qr", "http://127.0.0.1:8000/api/douyin/qr",
         json.dumps({"image": "data:image/png;base64," + "A" * 4000, "source": "probe"})),
        ("POST collect(空)", "http://127.0.0.1:8000/api/douyin/collect", "{}"),
    ]

    for name, url, body in cases:
        opts = "{cache:'no-store'}"
        if body is not None:
            opts = ("{method:'POST', headers:{'Content-Type':'application/json'},"
                    f" body:{json.dumps(body)}}}")
        expr = f"""
        (async () => {{
          try {{
            const r = await fetch({json.dumps(url)}, {opts});
            const t = await r.text();
            return 'OK ' + r.status + ' ' + t.slice(0, 90);
          }} catch (e) {{
            return 'ERR ' + e.name + ': ' + e.message;
          }}
        }})()
        """
        res = page("Runtime.evaluate", {
            "expression": expr, "awaitPromise": True, "returnByValue": True})
        out = res.get("result", {}).get("value")
        print(f"  {name:16s} -> {out}")

    # 顺带看看控制台有没有被浏览器拦的报错
    print("\n（若上面出现 ERR TypeError: Failed to fetch，说明被混合内容/PNA 拦了）")


if __name__ == "__main__":
    main()
