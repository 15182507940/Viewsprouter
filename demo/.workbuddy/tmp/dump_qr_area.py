"""点击登录后，dump 二维码区域的真实 DOM，并等更久看是否会加载出来。"""
import base64
import json
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, r"D:/My Boys/信息破茧/minibuddy")
import douyin_login as D

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PROFILE = r"C:\tmp\dy_click2"
PORT = 9666
OUT = r"D:/My Boys/信息破茧/demo/.workbuddy/tmp"


def shot(cdp, sid, name):
    r = cdp.call("Page.captureScreenshot", {"format": "png"}, sid, timeout=30)
    raw = base64.b64decode(r["data"])
    open(f"{OUT}/{name}.png", "wb").write(raw)
    return len(raw)


def click_at(cdp, sid, x, y):
    for t in ("mousePressed", "mouseReleased"):
        cdp.call("Input.dispatchMouseEvent", {
            "type": t, "x": x, "y": y, "button": "left", "clickCount": 1}, sid, timeout=15)


def main():
    subprocess.Popen(
        [EDGE, f"--remote-debugging-port={PORT}", f"--user-data-dir={PROFILE}",
         "--no-first-run", "--no-default-browser-check", "--window-size=1200,900",
         "--disable-blink-features=AutomationControlled",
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
    time.sleep(8)

    rects = cdp.eval(r"""
    (() => {
      const out = [];
      for (const e of document.querySelectorAll('*')) {
        const t = (e.textContent || '').trim();
        if (t !== '登录' || !e.offsetParent) continue;
        const r = e.getBoundingClientRect();
        if (r.width < 20 || r.height < 12) continue;
        out.push({x: r.left + r.width/2, y: r.top + r.height/2});
      }
      out.sort((a, b) => (a.y - b.y) || (b.x - a.x));
      return out[0] || null;
    })()
    """, sid, await_promise=False)
    print("登录按钮:", rects)
    click_at(cdp, sid, rects["x"], rects["y"])

    for sec in (3, 6, 10):
        time.sleep(sec if sec == 3 else sec - 3)
        print(f"\n=== 点击后 {sec}s ===")
        info = cdp.eval(r"""
        (() => {
          // 找「扫码登录」标签，从它的容器里找二维码
          const tab = [...document.querySelectorAll('*')]
            .find(e => (e.textContent||'').trim() === '扫码登录' && e.offsetParent);
          const out = {tabFound: !!tab, area: null, html: '', imgs: []};
          if (tab) {
            let box = tab.parentElement;
            for (let i = 0; i < 5 && box; i++) {
              const r = box.getBoundingClientRect();
              if (r.width > 200 && r.height > 200) break;
              box = box.parentElement;
            }
            if (box) {
              const r = box.getBoundingClientRect();
              out.area = {x: Math.round(r.left), y: Math.round(r.top),
                          w: Math.round(r.width), h: Math.round(r.height)};
              // 收集该盒子里所有 img 的 src 前缀
              for (const im of box.querySelectorAll('img')) {
                const s = im.getAttribute('src') || '';
                const rr = im.getBoundingClientRect();
                out.imgs.push({w: Math.round(rr.width), h: Math.round(rr.height), len: s.length,
                               kind: s.startsWith('data:') ? 'data' : s.slice(0, 50)});
              }
              out.html = box.outerHTML.slice(0, 1200);
            }
          }
          return out;
        })()
        """, sid, await_promise=False)
        print("  扫码区:", info.get("area"))
        print("  其中 img:", json.dumps(info.get("imgs"), ensure_ascii=False)[:400])
        print("  HTML 片段:", (info.get("html") or "").replace("\n", " ")[:700])
        shot(cdp, sid, f"dy_qr_{sec}s")

    cdp.call("Browser.close", timeout=5)


main()
