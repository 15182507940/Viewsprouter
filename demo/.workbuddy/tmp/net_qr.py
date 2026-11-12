"""监听网络：登录弹窗打开时，二维码相关请求到底发生了什么。"""
import base64
import json
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, r"D:/My Boys/信息破茧/minibuddy")
import douyin_login as D

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PROFILE = r"C:\tmp\dy_net"
PORT = 9777


def main():
    subprocess.Popen(
        [EDGE, f"--remote-debugging-port={PORT}", f"--user-data-dir={PROFILE}",
         "--no-first-run", "--no-default-browser-check", "--window-size=1200,900",
         "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ver = None
    for _ in range(40):
        time.sleep(0.5)
        try:
            ver = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=2).read())
            break
        except Exception:
            pass
    cdp = D._CDP(ver["webSocketDebuggerUrl"])
    tgt = cdp.call("Target.createTarget", {"url": "https://www.douyin.com/"})
    sid = cdp.call("Target.attachToTarget", {"targetId": tgt["targetId"], "flatten": True})["sessionId"]
    cdp.call("Page.enable", {}, sid)
    cdp.call("Runtime.enable", {}, sid)
    cdp.call("Network.enable", {}, sid)
    time.sleep(8)

    # 用直接读 socket 的方式收集事件（_CDP.call 会丢弃非本次 id 的消息）
    ws = cdp.ws
    ws.sock.settimeout(0.2)

    def drain(sec=3.0):
        end = time.time() + sec
        hits = {}
        while time.time() < end:
            try:
                ev = json.loads(ws.recv())
            except Exception:
                time.sleep(0.05)
                continue
            m = ev.get("method") or ""
            p = ev.get("params") or {}
            if m == "Network.responseReceived":
                r = p.get("response") or {}
                u = r.get("url") or ""
                if any(k in u for k in ("qrcode", "login", "passport", "verify", "captcha")):
                    hits[u[:110]] = f"{r.get('status')} {r.get('mimeType','')}"
            elif m == "Network.loadingFailed":
                rid = p.get("requestId")
                if p.get("errorText") and "abort" not in str(p.get("errorText")).lower():
                    hits["FAILED:" + str(rid)[:8]] = p.get("errorText")
        return hits

    def click(x, y):
        for t in ("mousePressed", "mouseReleased"):
            msg = {"id": 9000 + (0 if t == "mousePressed" else 1), "sessionId": sid,
                   "method": "Input.dispatchMouseEvent",
                   "params": {"type": t, "x": x, "y": y, "button": "left", "clickCount": 1}}
            ws.send(json.dumps(msg))
            time.sleep(0.05)

    rects = cdp.eval(r"""
    (() => {
      const out = [];
      for (const e of document.querySelectorAll('*')) {
        if ((e.textContent || '').trim() !== '登录' || !e.offsetParent) continue;
        const r = e.getBoundingClientRect();
        if (r.width < 20 || r.height < 12) continue;
        out.push({x: r.left + r.width/2, y: r.top + r.height/2});
      }
      out.sort((a, b) => (a.y - b.y) || (b.x - a.x));
      return out[0] || null;
    })()
    """, sid, await_promise=False)
    print("点登录:", rects)
    click(rects["x"], rects["y"])

    print("\n=== 登录弹窗打开后的网络事件 ===")
    for i in range(4):
        hits = drain(2.5)
        for k, v in hits.items():
            print(f"  [{i*2.5+2.5:.0f}s] {v}  {k}")
        if not hits:
            print(f"  [{i*2.5+2.5:.0f}s] （无相关请求）")

    # 再看那个 img 的完整 src 头，判断是不是真二维码
    info = cdp.eval(r"""
    (() => {
      const img = document.querySelector('#animate_qrcode_container img') ||
                  document.querySelector('#douyin_login_comp_scan_code img');
      if (!img) return 'no img';
      const s = img.getAttribute('src') || '';
      return {len: s.length, head: s.slice(0, 60),
              nw: img.naturalWidth, nh: img.naturalHeight};
    })()
    """, sid, await_promise=False)
    print("\n二维码 img:", json.dumps(info, ensure_ascii=False)[:300])
    cdp.call("Browser.close", timeout=5)


main()
