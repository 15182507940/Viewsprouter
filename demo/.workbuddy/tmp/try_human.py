"""模拟正常浏览节奏：先停留+滚动+移动鼠标，再点登录，看二维码是否出来。"""
import base64
import json
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, r"D:/My Boys/信息破茧/minibuddy")
import douyin_login as D

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PROFILE = r"C:\tmp\dy_human"
PORT = 9999
OUT = r"D:/My Boys/信息破茧/demo/.workbuddy/tmp"


def main():
    subprocess.Popen([EDGE, f"--remote-debugging-port={PORT}", f"--user-data-dir={PROFILE}",
                      "--no-first-run", "--no-default-browser-check",
                      "--disable-blink-features=AutomationControlled",
                      "--window-size=1280,900", "about:blank"],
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
    cdp.call("Page.addScriptToEvaluateOnNewDocument", {"source":
             "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"}, sid)

    # 1) 先安安静静等页面完全加载
    print("等待页面加载 10s …")
    time.sleep(10)
    info = cdp.eval("({u: location.href, t: document.title, n: document.querySelectorAll('img').length})",
                    sid, await_promise=False)
    print("  页面:", info.get("t"), "|", info.get("u"), "| img 数", info.get("n"))

    # 2) 像人一样动一动鼠标、滚两下
    print("模拟浏览动作 …")
    for x, y in ((640, 420), (700, 500), (520, 380), (800, 300)):
        cdp.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y}, sid, timeout=10)
        time.sleep(0.3)
    for _ in range(2):
        cdp.call("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": 640, "y": 420,
                                              "deltaX": 0, "deltaY": 400}, sid, timeout=10)
        time.sleep(1.0)
    time.sleep(2)

    # 3) 点登录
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
    if not rects:
        return
    for t in ("mouseMoved", "mousePressed", "mouseReleased"):
        p = {"type": t, "x": rects["x"], "y": rects["y"]}
        if t != "mouseMoved":
            p.update({"button": "left", "clickCount": 1})
        cdp.call("Input.dispatchMouseEvent", p, sid, timeout=10)
        time.sleep(0.08)

    # 4) 慢慢等二维码
    for i in range(10):
        time.sleep(2)
        q = cdp.eval(r"""
        (() => {
          const img = document.querySelector('#animate_qrcode_container img') ||
                      document.querySelector('#douyin_login_comp_scan_code img') ||
                      document.querySelector('img[aria-label="二维码"]');
          if (!img) return null;
          const s = img.getAttribute('src') || '';
          const r = img.getBoundingClientRect();
          return {len: s.length, w: Math.round(r.width), x: Math.round(r.left),
                  y: Math.round(r.top), h: Math.round(r.height),
                  data: s.startsWith('data:image') ? s : ''};
        })()
        """, sid, await_promise=False)
        if q:
            print(f"  [+{(i+1)*2}s] img {q['len']} 字节 {q['w']}x{q['h']} @({q['x']},{q['y']})")
            if q["data"] and q["len"] > 3000:
                raw = base64.b64decode(q["data"].split(",", 1)[1])
                open(f"{OUT}/qr_human.png", "wb").write(raw)
                print(f"  ✅ 真二维码 PNG {len(raw)} 字节")
                sh = cdp.call("Page.captureScreenshot", {"format": "png"}, sid)
                open(f"{OUT}/dy_human_ok.png", "wb").write(base64.b64decode(sh["data"]))
                return
        else:
            print(f"  [+{(i+1)*2}s] 无二维码元素")
    sh = cdp.call("Page.captureScreenshot", {"format": "png"}, sid)
    open(f"{OUT}/dy_human_fail.png", "wb").write(base64.b64decode(sh["data"]))
    print("仍未出码，见 dy_human_fail.png")


main()
