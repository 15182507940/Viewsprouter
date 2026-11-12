"""用默认 profile（用户真实浏览器数据）启动，验证抖音是否还风控。"""
import base64
import json
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, r"D:/My Boys/信息破茧/minibuddy")
import douyin_login as D

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 9222
OUT = r"D:/My Boys/信息破茧/demo/.workbuddy/tmp"


def shot(cdp, sid, name):
    r = cdp.call("Page.captureScreenshot", {"format": "png"}, sid, timeout=30)
    raw = base64.b64decode(r["data"])
    open(f"{OUT}/{name}.png", "wb").write(raw)
    return len(raw)


def main():
    # 关键差别：不给 --user-data-dir，用用户默认 profile（有 cookie、有浏览历史、指纹正常）
    subprocess.Popen(
        [EDGE, f"--remote-debugging-port={PORT}",
         "--no-first-run", "--no-default-browser-check",
         "--disable-blink-features=AutomationControlled",
         "--window-size=1200,900", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ver = None
    for _ in range(40):
        time.sleep(0.5)
        try:
            ver = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=2).read())
            break
        except Exception:
            pass
    if not ver:
        print("调试端口没起来（Edge 可能已有实例在跑，参数被忽略）")
        return
    print("Browser:", ver.get("Browser"))

    cdp = D._CDP(ver["webSocketDebuggerUrl"])
    tgt = cdp.call("Target.createTarget", {"url": "https://www.douyin.com/"})
    sid = cdp.call("Target.attachToTarget", {"targetId": tgt["targetId"], "flatten": True})["sessionId"]
    cdp.call("Page.enable", {}, sid)
    cdp.call("Runtime.enable", {}, sid)
    # 抹掉自动化痕迹
    cdp.call("Page.addScriptToEvaluateOnNewDocument", {"source":
             "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"}, sid)
    time.sleep(9)

    info = cdp.eval("({url: location.href, title: document.title})", sid, await_promise=False)
    print("页面:", info.get("title"), info.get("url"))

    # 已登录？
    me = cdp.eval(r"""
    (() => {
      const a = document.querySelector('a[href*="/user/self"]');
      return !!a;
    })()
    """, sid, await_promise=False)
    print("是否已登录（有「我的」入口）:", me)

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
    print("登录按钮:", rects)
    if rects:
        for t in ("mousePressed", "mouseReleased"):
            cdp.call("Input.dispatchMouseEvent",
                     {"type": t, "x": rects["x"], "y": rects["y"],
                      "button": "left", "clickCount": 1}, sid, timeout=15)

    for i in range(6):
        time.sleep(2)
        q = cdp.eval(r"""
        (() => {
          const img = document.querySelector('#animate_qrcode_container img') ||
                      document.querySelector('#douyin_login_comp_scan_code img') ||
                      document.querySelector('img[aria-label="二维码"]');
          if (!img) return null;
          const s = img.getAttribute('src') || '';
          const r = img.getBoundingClientRect();
          return {len: s.length, w: Math.round(r.width),
                  x: Math.round(r.left), y: Math.round(r.top),
                  data: s.startsWith('data:image') ? s : ''};
        })()
        """, sid, await_promise=False)
        if q:
            print(f"  [{(i+1)*2}s] 二维码 img: {q['len']} 字节, {q['w']}px")
            if q["data"] and q["len"] > 3000:
                open(f"{OUT}/qr_real.txt", "w").write(q["data"])
                raw = base64.b64decode(q["data"].split(",", 1)[1])
                open(f"{OUT}/qr_real.png", "wb").write(raw)
                print(f"  ✅ 真二维码！PNG {len(raw)} 字节 → qr_real.png")
                shot(cdp, sid, "dy_real_qr")
                return
        else:
            print(f"  [{(i+1)*2}s] 还没有二维码元素")
    shot(cdp, sid, "dy_after_wait")
    print("没拿到真二维码，见 dy_after_wait.png")


main()
