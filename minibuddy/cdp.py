"""零依赖 CDP 客户端（WebSocket 手写，只用标准库）。

用途：连接用户自己已经打开的 Chromium 系浏览器（Edge / Chrome），
在真实页面里执行脚本。这样拿到的登录态、设备指纹都是用户本人的，
不会被平台判定为陌生设备。

不引入 websocket-client / playwright 等第三方包，避免改 requirements.txt。
"""
import base64
import json
import os
import socket
import struct
import time


class WSClosed(Exception):
    pass


class WebSocket:
    def __init__(self, url, timeout=30):
        if not url.startswith("ws://"):
            raise ValueError("只支持 ws:// 地址")
        rest = url[5:]
        hostport, path = rest.split("/", 1)
        host, _, port = hostport.partition(":")
        self.sock = socket.create_connection((host, int(port or 80)), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        handshake = (
            "GET /%s HTTP/1.1\r\nHost: %s\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
            % (path, hostport, key)
        )
        self.sock.sendall(handshake.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise WSClosed("握手失败")
            buf += chunk
        head, self._buf = buf.split(b"\r\n\r\n", 1)
        if b"101" not in head.split(b"\r\n")[0]:
            raise WSClosed("握手被拒：%s" % head[:120])

    # ---------------------------------------------------------- 底层帧
    def _read(self, n):
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise WSClosed("连接已关闭")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def send(self, text):
        data = text.encode()
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        n = len(data)
        frame = b"\x81"
        if n < 126:
            frame += struct.pack("!B", 0x80 | n)
        elif n < 65536:
            frame += struct.pack("!BH", 0x80 | 126, n)
        else:
            frame += struct.pack("!BQ", 0x80 | 127, n)
        self.sock.sendall(frame + mask + masked)

    def recv(self, timeout=None):
        if timeout is not None:
            self.sock.settimeout(timeout)
        while True:
            b0, b1 = self._read(2)
            opcode = b0 & 0x0F
            length = b1 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._read(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._read(8))[0]
            payload = self._read(length) if length else b""
            if opcode == 0x1:
                return payload.decode("utf-8", "ignore")
            if opcode == 0x8:
                raise WSClosed("服务端关闭")
            if opcode == 0x9:                      # ping → pong
                self.sock.sendall(b"\x8a" + bytes([0x80 | len(payload)]) + os.urandom(4) + payload)

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


class CDP:
    """极简 CDP 会话：只实现 call()，够用。"""

    def __init__(self, ws_url, timeout=25):
        self.ws = WebSocket(ws_url, timeout)
        self._id = 0
        self._events = []

    def call(self, method, params=None, session_id=None, timeout=45):
        self._id += 1
        mid = self._id
        msg = {"id": mid, "method": method, "params": params or {}}
        if session_id:
            msg["sessionId"] = session_id
        self.ws.send(json.dumps(msg))
        deadline = time.time() + timeout
        while time.time() < deadline:
            left = max(0.5, deadline - time.time())
            raw = self.ws.recv(timeout=left)
            ev = json.loads(raw)
            if ev.get("id") == mid:
                if "error" in ev:
                    raise RuntimeError("%s: %s" % (method, ev["error"]))
                return ev.get("result", {})
            if ev.get("method"):
                self._events.append(ev)
        raise TimeoutError("CDP 调用超时：%s" % method)

    def eval(self, expression, session_id=None, await_promise=False, timeout=90):
        r = self.call("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": await_promise,
        }, session_id, timeout)
        res = r.get("result", {})
        if res.get("subtype") == "error":
            raise RuntimeError("页面脚本报错：%s" % res.get("description", "")[:200])
        return res.get("value")

    def close(self):
        self.ws.close()
