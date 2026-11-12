"""抖音扫码登录 + 自动采集（零第三方依赖）。

做法
----
在本机启动一个受控浏览器（Edge/Chrome 均可），通过 CDP 协议：

1. 打开 douyin.com，把登录框里**现成的**二维码图片（base64）读出来 → 交给网页显示
2. 用户用抖音 App 扫码，页面自己完成登录
3. 登录后，**在抖音页面上下文里**调用它自己的接口取观看历史/喜欢/收藏
   （请求由页面发出，a_bogus 等签名由抖音页面自己的 SDK 补，我们不实现、不伪造）
4. 采集结果归一化后直接交给导入链路

因此本模块不包含任何签名算法、不复制第三方代码、不构造伪造请求。
接口路径属于抓包可见的公开信息，风险边界见 README「数据来源」一节。
"""
from __future__ import annotations

import base64
import json
import os
import socket
import struct
import subprocess
import threading
import time
import urllib.request

# ---------------------------------------------------------------- 常量

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
]

DOUYIN_HOME = "https://www.douyin.com/"

# 页面上下文中运行的采集脚本：全部用抖音页面自己的 fetch，签名由页面 SDK 负责
COLLECT_JS = r"""
(async () => {
  const out = {self: null, history: [], liked: [], favorite: [], errors: []};
  const j = async (url) => {
    const r = await fetch(url, {credentials: 'include'});
    const t = await r.text();
    try { return JSON.parse(t); } catch (e) { throw new Error('非 JSON 响应: ' + t.slice(0, 80)); }
  };
  const num = (v) => (typeof v === 'number' && isFinite(v) ? v : 0);

  // ---- 1. 本人信息（判断登录状态 + 拿 sec_uid）----
  try {
    const p = await j('https://www.douyin.com/aweme/v1/web/user/profile/self/?');
    out.self = (p && p.user) || null;
  } catch (e) { out.errors.push('profile: ' + e.message); }
  const secUid = out.self && out.self.sec_uid;
  if (!secUid) { return out; }

  // ---- 2. 观看历史（游标翻页）----
  try {
    let cursor = 0;
    for (let page = 0; page < 12; page++) {
      const d = await j('https://www.douyin.com/aweme/v1/web/history/read/?count=20&cursor=' + cursor);
      const list = (d && d.aweme_list) || [];
      out.history.push(...list);
      if (!d || !d.has_more || !list.length) break;
      const next = num(d.max_cursor) || num(d.cursor);
      if (!next || next === cursor) break;
      cursor = next;
    }
  } catch (e) { out.errors.push('history: ' + e.message); }

  // ---- 3. 喜欢 ----
  try {
    let mc = 0;
    for (let page = 0; page < 12; page++) {
      const d = await j('https://www-hj.douyin.com/aweme/v1/web/aweme/favorite/?'
        + 'sec_user_id=' + encodeURIComponent(secUid)
        + '&count=18&max_cursor=' + mc + '&min_cursor=0&publish_video_strategy_type=2');
      const list = (d && d.aweme_list) || [];
      out.liked.push(...list);
      if (!d || !d.has_more || !list.length) break;
      const next = num(d.max_cursor);
      if (!next || next === mc) break;
      mc = next;
    }
  } catch (e) { out.errors.push('liked: ' + e.message); }

  // ---- 4. 收藏 ----
  try {
    let cursor = 0;
    for (let page = 0; page < 12; page++) {
      const d = await j('https://www-hj.douyin.com/aweme/v1/web/aweme/listcollection/?count=10&cursor=' + cursor);
      const list = (d && d.aweme_list) || (d && d.collect_list) || [];
      out.favorite.push(...list);
      if (!d || !d.has_more || !list.length) break;
      const next = num(d.cursor) || num(d.max_cursor);
      if (!next || next === cursor) break;
      cursor = next;
    }
  } catch (e) { out.errors.push('favorite: ' + e.message); }

  return out;
})()
"""

# 把抖音原始 aweme 归一化成 douyin_import.py 认得的字段（与第三方导出工具同构）
NORMALIZE_JS = r"""
(() => {
  const S = window.__mw_douyin_raw || {};
  const pick = (o, keys, dflt) => {
    for (const k of keys) {
      const v = k.split('.').reduce((a, p) => (a == null ? a : a[p]), o);
      if (v !== undefined && v !== null && v !== '') return v;
    }
    return dflt;
  };
  const conv = (it, source) => {
    const aw = (it && it.aweme_info) ? it.aweme_info : (it || {});
    const st = aw.statistics || {};
    const topics = [];
    for (const t of (aw.text_extra || aw.tag_list || [])) {
      const n = t && (t.hashtag_name || t.tag_name || t.tagName);
      if (n) topics.push(String(n).replace(/^#/, ''));
    }
    let occurred = pick(it, ['watch_time', 'view_time', 'last_view_time'], 0)
      || pick(aw, ['create_time'], 0);
    let ms = Number(occurred) || 0;
    if (ms > 1e12) ms = Math.floor(ms / 1000);        // 微秒 → 秒
    const dsec = Math.round(Number(pick(aw, ['video.duration', 'duration'], 0)) / 1000);
    const id = String(pick(aw, ['aweme_id', 'awemeId'], ''));
    return {
      id: id, videoId: id,
      title: String(pick(aw, ['desc', 'preview_title'], '') || '').trim() || '未命名视频',
      author: String(pick(aw, ['author.nickname', 'author.name'], '') || ''),
      authorId: String(pick(aw, ['author.sec_uid', 'author.uid'], '') || ''),
      url: id ? ('https://www.douyin.com/video/' + id) : '',
      occurredAt: ms ? new Date(ms * 1000).toISOString() : '',
      durationSeconds: dsec > 0 ? dsec : 0,
      watchCompleted: (it && it.watch_completed != null) ? Number(it.watch_completed) : null,
      topics: topics,
      stats: {
        play: Number(pick(st, ['play_count'], 0) || 0),
        digg: Number(pick(st, ['digg_count'], 0) || 0),
        comment: Number(pick(st, ['comment_count'], 0) || 0),
        share: Number(pick(st, ['share_count'], 0) || 0),
        collect: Number(pick(st, ['collect_count'], 0) || 0),
      },
      source: source,
    };
  };
  const out = {schemaVersion: 2, source: 'minibuddy-scan', exportedAt: new Date().toISOString(),
               records: {watch_history: [], liked_videos: [], favorite_videos: []}};
  const seen = new Set();
  const add = (arr, source, list) => {
    for (const it of (list || [])) {
      const r = conv(it, source);
      if (!r.videoId || seen.has(source + r.videoId)) continue;
      seen.add(source + r.videoId);
      arr.push(r);
    }
  };
  add(out.records.watch_history, 'history', S.history);
  add(out.records.liked_videos, 'like', S.liked);
  add(out.records.favorite_videos, 'favorite', S.favorite);
  return out;
})()
"""


# ---------------------------------------------------------------- 最小 WebSocket
class _WS:
    """RFC6455 客户端，只实现 CDP 需要的最小子集（文本帧 + 分片长度）。"""

    def __init__(self, url: str, timeout: float = 20.0):
        assert url.startswith("ws://"), url
        hostport, path = url[5:].split("/", 1)
        host, port = hostport.split(":")
        self.sock = socket.create_connection((host, int(port)), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET /{path} HTTP/1.1\r\nHost: {hostport}\r\n"
            f"Upgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("握手失败")
            buf += chunk
        if b"101" not in buf.split(b"\r\n")[0]:
            raise ConnectionError(f"握手被拒: {buf[:120]!r}")
        self.buf = buf.split(b"\r\n\r\n", 1)[1]

    def _read(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(1 << 18)
            if not chunk:
                raise ConnectionError("连接已关闭")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send(self, text: str) -> None:
        data = text.encode()
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        n = len(data)
        if n < 126:
            hdr = struct.pack("!BB", 0x81, 0x80 | n)
        elif n < 65536:
            hdr = struct.pack("!BBH", 0x81, 0x80 | 126, n)
        else:
            hdr = struct.pack("!BBQ", 0x81, 0x80 | 127, n)
        self.sock.sendall(hdr + mask + masked)

    def recv(self) -> str:
        while True:
            b0, b1 = self._read(2)
            op, ln = b0 & 0x0F, b1 & 0x7F
            if ln == 126:
                ln = struct.unpack("!H", self._read(2))[0]
            elif ln == 127:
                ln = struct.unpack("!Q", self._read(8))[0]
            payload = self._read(ln) if ln else b""
            if op == 0x1:
                return payload.decode("utf-8", "ignore")
            if op == 0x8:
                raise ConnectionError("对端关闭")

    def close(self) -> None:
        try:
            self.sock.close()
        except Exception:
            pass


class _CDP:
    def __init__(self, ws_url: str):
        self.ws = _WS(ws_url)
        self.n = 0
        self.lock = threading.Lock()

    def call(self, method: str, params: dict | None = None, sid: str | None = None, timeout: float = 90):
        with self.lock:
            self.n += 1
            mid = self.n
            msg = {"id": mid, "method": method, "params": params or {}}
            if sid:
                msg["sessionId"] = sid
            self.ws.send(json.dumps(msg))
            self.ws.sock.settimeout(timeout)
            while True:
                ev = json.loads(self.ws.recv())
                if ev.get("id") != mid:
                    continue                     # 忽略事件通知
                if "error" in ev:
                    raise RuntimeError(f"{method}: {ev['error'].get('message')}")
                return ev.get("result", {})

    def eval(self, expr: str, sid: str, await_promise: bool = True, timeout: float = 90):
        res = self.call("Runtime.evaluate", {
            "expression": expr,
            "returnByValue": True,
            "awaitPromise": await_promise,
            "userGesture": True,
        }, sid, timeout=timeout)
        if res.get("exceptionDetails"):
            d = res["exceptionDetails"]
            raise RuntimeError(d.get("exception", {}).get("description") or d.get("text") or "JS 异常")
        return res.get("result", {}).get("value")

    def close(self) -> None:
        self.ws.close()


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _find_browser():
    for p in CHROME_CANDIDATES + EDGE_CANDIDATES:
        if p and os.path.isfile(p):
            return p
    return None


# ---------------------------------------------------------------- 会话
class DouyinSession:
    """一次「点抖音 → 扫码 → 采集」的完整过程。

    状态机：idle → launching → qr_ready → waiting_scan → collecting → importing → ready
    任何环节失败都会落到 error，并给出可读原因 + 兜底建议。
    """

    def __init__(self, profile_dir: str):
        self.profile_dir = profile_dir
        self.lock = threading.RLock()
        self.state = "idle"
        self.message = ""
        self.qr = ""
        self.count = 0
        self.stats: dict = {}
        self.error = ""
        self._proc: subprocess.Popen | None = None
        self._cdp: _CDP | None = None
        self._sid: str | None = None
        self._thread: threading.Thread | None = None
        self._stop = False

    # ---- 对外 ----
    def snapshot(self) -> dict:
        with self.lock:
            return {
                "state": self.state, "message": self.message, "qr": self.qr,
                "count": self.count, "stats": self.stats, "error": self.error,
            }

    def start(self) -> dict:
        with self.lock:
            if self.state in ("launching", "qr_ready", "waiting_scan", "collecting", "importing"):
                return self.snapshot()
            if self.state == "ready" and self.qr:
                return self.snapshot()
            self.state, self.message, self.error = "launching", "正在启动浏览器…", ""
            self.qr, self.count, self.stats = "", 0, {}
            self._stop = False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self.snapshot()

    def cancel(self) -> dict:
        with self.lock:
            self._stop = True
        self._teardown()
        with self.lock:
            self.state, self.message = "idle", ""
            self.qr = ""
        return self.snapshot()

    # ---- 内部 ----
    def _set(self, state: str, message: str, **kw):
        with self.lock:
            self.state, self.message = state, message
            for k, v in kw.items():
                setattr(self, k, v)

    def _teardown(self):
        if self._cdp:
            try:
                self._cdp.call("Browser.close", timeout=3)
            except Exception:
                pass
            self._cdp.close()
            self._cdp = None
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass
        self._proc = None
        self._sid = None

    def _run(self):
        try:
            self._launch_browser()
            if self._stop:
                return
            self._open_douyin()
            if self._stop:
                return
            self._grab_qr()
            if self._stop:
                return
            self._wait_login()
            if self._stop:
                return
            payload = self._collect()
            if self._stop:
                return
            self._import(payload)
        except Exception as exc:
            self._set("error", f"抖音采集失败：{exc}", error=str(exc))
            print(f"[抖音] 失败：{exc}")
        finally:
            self._teardown()

    def _launch_browser(self):
        exe = _find_browser()
        if not exe:
            raise RuntimeError("没找到 Chrome/Edge，请先安装其中一个浏览器")
        port = _free_port()
        os.makedirs(self.profile_dir, exist_ok=True)
        args = [
            exe,
            f"--remote-debugging-port={port}",
            f"--user-data-dir={self.profile_dir}",
            "--no-first-run", "--no-default-browser-check",
            "--disable-popup-blocking", "--window-size=520,760",
            "--window-position=80,80",
            "about:blank",
        ]
        self._proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        ver = None
        for _ in range(60):
            if self._stop:
                return
            time.sleep(0.5)
            try:
                raw = urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2).read()
                ver = json.loads(raw)
                break
            except Exception:
                continue
        if not ver:
            raise RuntimeError("浏览器启动超时（调试端口未就绪）")
        self._cdp = _CDP(ver["webSocketDebuggerUrl"])
        print(f"[抖音] 浏览器就绪：{ver.get('Browser')}")

    def _open_douyin(self):
        tgt = self._cdp.call("Target.createTarget", {"url": "about:blank"})
        tid = tgt["targetId"]
        att = self._cdp.call("Target.attachToTarget", {"targetId": tid, "flatten": True})
        self._sid = att["sessionId"]
        self._cdp.call("Page.enable", {}, self._sid)
        self._cdp.call("Runtime.enable", {}, self._sid)
        self._set("launching", "正在打开抖音…")
        self._cdp.call("Page.navigate", {"url": DOUYIN_HOME}, self._sid, timeout=60)

    def _grab_qr(self):
        """等页面加载后点开登录框，把二维码区域截下来。

        注意：抖音登录弹窗里的 <img aria-label="二维码"> 往往只是**空白占位图**，
        真正的二维码是叠在上面的 canvas/背景渲染。所以这里不取 img 的 src，
        而是对那个区域的屏幕渲染结果截图——不管它内部怎么画，截出来都是用户看到的样子。
        """
        self._set("launching", "正在获取登录二维码…")
        click_js = r"""
        (() => {
          const logged = !!document.querySelector('a[href*="/user/self"]');
          const all = [...document.querySelectorAll('button, div, span, a')];
          const btn = all.find(e => {
            const t = (e.textContent || '').trim();
            return (t === '登录' || t === '登錄' || t === '登录/注册') && e.offsetParent !== null;
          });
          if (btn) { btn.click(); return 'clicked'; }
          if (document.querySelector('img[aria-label="二维码"]')) return 'already';
          return logged ? 'maybe_logged' : 'no_button';
        })()
        """
        rect_js = r"""
        (() => {
          const pick = (el) => {
            if (!el) return null;
            const r = el.getBoundingClientRect();
            if (r.width >= 100 && r.height >= 100 && r.top >= 0 && r.left >= 0) {
              return {x: r.left, y: r.top, w: r.width, h: r.height};
            }
            return null;
          };
          const direct = pick(document.querySelector('img[aria-label="二维码"]')) ||
                         pick(document.querySelector('img[aria-label="QR code"]'));
          if (direct) return direct;
          // canvas 兜底：二维码通常是最接近正方形的那个
          const cs = [...document.querySelectorAll('canvas')]
            .map(el => ({el, r: el.getBoundingClientRect()}))
            .filter(o => o.r.width >= 100 && o.r.height >= 100)
            .sort((a, b) => Math.abs(a.r.width - a.r.height) - Math.abs(b.r.width - b.r.height));
          if (cs.length) {
            const r = cs[0].r;
            return {x: r.left, y: r.top, w: r.width, h: r.height};
          }
          return null;
        })()
        """
        for _ in range(40):
            if self._stop:
                return
            try:
                self._cdp.eval(click_js, self._sid, await_promise=False, timeout=20)
            except Exception:
                pass
            time.sleep(1.0)

            rect = None
            try:
                rect = self._cdp.eval(rect_js, self._sid, await_promise=False, timeout=20)
            except Exception:
                rect = None

            if rect:
                try:
                    shot = self._cdp.call("Page.captureScreenshot", {
                        "format": "png",
                        "clip": {"x": rect["x"], "y": rect["y"],
                                 "width": rect["w"], "height": rect["h"], "scale": 1},
                        "captureBeyondViewport": False,
                    }, self._sid, timeout=30)
                    raw = base64.b64decode(shot["data"])
                except Exception as exc:
                    print(f"[抖音] 截图失败：{exc}")
                    raw = b""
                # 空白占位图压缩后只有 ~1.5KB；真二维码黑白噪点多，明显更大
                if len(raw) > 3000:
                    self.qr = "data:image/png;base64," + shot["data"]
                    self._set("waiting_scan", "请用抖音 App 扫码登录", qr=self.qr)
                    print(f"[抖音] 二维码已获取（区域 {int(rect['w'])}x{int(rect['h'])}，{len(raw)} 字节）")
                    return

            # 可能已登录（复用了上次的会话）→ 直接往下走
            if self._logged_in():
                self._set("collecting", "已登录，开始采集…")
                return
            time.sleep(0.5)
        raise RuntimeError("没拿到二维码：抖音可能改版了登录弹窗，请用「导入记录」兜底")

    def _logged_in(self) -> bool:
        js = r"""
        (async () => {
          try {
            const r = await fetch('https://www.douyin.com/aweme/v1/web/user/profile/self/?', {credentials: 'include'});
            const j = await r.json();
            return !!(j && j.user && j.user.sec_uid);
          } catch (e) { return false; }
        })()
        """
        try:
            return bool(self._cdp.eval(js, self._sid, timeout=25))
        except Exception:
            return False

    def _wait_login(self):
        self._set("waiting_scan", "等待扫码…")
        for _ in range(300):                 # 最多等 5 分钟
            if self._stop:
                return
            if self._logged_in():
                self._set("collecting", "登录成功，正在采集数据…")
                print("[抖音] 登录成功")
                # 收掉登录弹窗，避免遮住页面影响后续请求
                try:
                    self._cdp.eval("document.body.click(); 1", self._sid, await_promise=False, timeout=10)
                except Exception:
                    pass
                return
            time.sleep(1.0)
        raise RuntimeError("等待扫码超时（5 分钟），请重试")

    def _collect(self) -> dict:
        raw = self._cdp.eval(COLLECT_JS, self._sid, timeout=180) or {}
        errs = raw.get("errors") or []
        if errs:
            print(f"[抖音] 部分接口异常：{errs}")
        if not (raw.get("history") or raw.get("liked") or raw.get("favorite")):
            raise RuntimeError("接口没有返回数据（可能被风控），请稍后重试或用「导入记录」")
        try:
            self._cdp.eval("window.__mw_douyin_raw = " + json.dumps(raw, ensure_ascii=False) + "; 1",
                           self._sid, await_promise=False, timeout=60)
        except Exception:
            pass
        payload = self._cdp.eval(NORMALIZE_JS, self._sid, await_promise=False, timeout=60) or {}
        n = sum(len(v or []) for v in (payload.get("records") or {}).values())
        if not n:
            raise RuntimeError("采集到接口响应但解析不出记录")
        print(f"[抖音] 采集完成：history={len(payload['records']['watch_history'])} "
              f"liked={len(payload['records']['liked_videos'])} "
              f"favorite={len(payload['records']['favorite_videos'])}")
        return payload

    def _import(self, payload: dict):
        self._set("importing", "正在解析并写入…")
        text = json.dumps(payload, ensure_ascii=False)
        rows, err, meta, stats = _ingest(text, "抖音扫码采集")
        if err:
            raise RuntimeError(err)
        self._set("ready", f"已采集 {stats['count']} 条", count=stats["count"], stats=stats)
        print(f"[抖音] {stats}")


# ---------------------------------------------------------------- 入库（由 app.py 注入）
_ingest = None


def bind_ingest(fn):
    """由 app.py 注入真正的入库函数，避免循环 import。"""
    global _ingest
    _ingest = fn


_sessions: dict[str, DouyinSession] = {}
_sessions_lock = threading.Lock()


def get_session(profile_dir: str, key: str = "default") -> DouyinSession:
    with _sessions_lock:
        s = _sessions.get(key)
        if s is None:
            s = DouyinSession(profile_dir)
            _sessions[key] = s
        return s
