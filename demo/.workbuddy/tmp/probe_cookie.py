"""诊断：复制出来的 profile 里，cookie 到底解出来没有。

Edge 127+ 起用 App-Bound Encryption，密钥不放在可复制的文件里，
所以「复制 profile」很可能拿到的是加不密的密文 —— 这决定了方案可行性。
"""
import json
import os
import subprocess
import time
import urllib.request

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
DST = r"C:\tmp\dy_auto_probe"
PORT = 9503

proc = subprocess.Popen(
    [EDGE, f"--remote-debugging-port={PORT}", f"--user-data-dir={DST}",
     "--no-first-run", "--no-default-browser-check", "about:blank"],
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
    print("调试端口没起来")
    raise SystemExit

import base64
import socket
import struct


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


ws = WS(ver["webSocketDebuggerUrl"])


def call(mid, method, params=None):
    ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
    while True:
        ev = json.loads(ws.recv())
        if ev.get("id") == mid:
            return ev.get("result", {})


r = call(1, "Network.getAllCookies")
cookies = r.get("cookies", [])
dy = [c for c in cookies if "douyin" in c.get("domain", "")]
print(f"浏览器里抖音 cookie 共 {len(dy)} 条\n")

print("=== 关键凭据是否解出（只显示长度，不显示值）===")
for name in ("sessionid", "sessionid_ss", "sid_tt", "sid_guard", "uid_tt", "ttwid", "UIFID"):
    hit = [c for c in dy if c["name"] == name]
    if hit:
        v = hit[0].get("value", "")
        print(f"  {name:14s} 长度 {len(v):4d}  {'✅ 有值' if len(v) > 5 else '❌ 空（解密失败）'}")
    else:
        print(f"  {name:14s} 不存在")

empty = [c["name"] for c in dy if len(c.get("value", "")) < 3]
print(f"\n值为空的 cookie 有 {len(empty)} 条:", empty[:12])

try:
    call(2, "Browser.close")
except Exception:
    pass
time.sleep(1)
proc.terminate()
