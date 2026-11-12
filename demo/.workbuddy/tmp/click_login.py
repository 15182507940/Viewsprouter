"""真实鼠标点击「登录」，看弹窗里二维码是什么元素。"""
import base64
import json
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, r"D:/My Boys/信息破茧/minibuddy")
import douyin_login as D

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PROFILE = r"C:\tmp\dy_click"
PORT = 9555
OUT = r"D:/My Boys/信息破茧/demo/.workbuddy/tmp"


def shot(cdp, sid, name):
    r = cdp.call("Page.captureScreenshot", {"format": "png"}, sid, timeout=30)
    raw = base64.b64decode(r["data"])
    open(f"{OUT}/{name}.png", "wb").write(raw)
    print(f"  截图 {name}.png {len(raw)//1024}KB")


def click_at(cdp, sid, x, y):
    for t in ("mousePressed", "mouseReleased"):
        cdp.call("Input.dispatchMouseEvent", {
            "type": t, "x": x, "y": y, "button": "left", "clickCount": 1}, sid, timeout=15)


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
    time.sleep(8)

    # 先关掉可能挡路的「默认首页设置」浮层
    cdp.eval(r"""
    (() => {
      const btns = [...document.querySelectorAll('button, div, span')];
      const x = btns.find(e => /不再提示|知道了|关闭/.test((e.textContent||'').trim()) && e.offsetParent && (e.textContent||'').length < 8);
      if (x) { x.click(); return 'closed tip'; }
      return 'no tip';
    })()
    """, sid, await_promise=False)

    # 找所有「登录」元素的坐标，选最靠右上的
    rects = cdp.eval(r"""
    (() => {
      const out = [];
      for (const e of document.querySelectorAll('*')) {
        const t = (e.textContent || '').trim();
        if (t !== '登录' || !e.offsetParent) continue;
        const r = e.getBoundingClientRect();
        if (r.width < 20 || r.height < 12) continue;
        out.push({x: r.left + r.width/2, y: r.top + r.height/2, w: Math.round(r.width),
                  h: Math.round(r.height), tag: e.tagName, cls: (e.className||'').toString().slice(0,40)});
      }
      out.sort((a, b) => (a.x - b.x) || (a.y - b.y));
      return out.slice(0, 6);
    })()
    """, sid, await_promise=False)
    print("「登录」候选:", json.dumps(rects, ensure_ascii=False)[:500])

    target = None
    if rects:
        # 取最靠上、且在右侧的那个（右上角登录按钮）
        target = sorted(rects, key=lambda r: (r["y"], -r["x"]))[0]
    if not target:
        print("没找到登录按钮")
        return
    print(f"点击 ({target['x']:.0f},{target['y']:.0f}) tag={target['tag']}")
    click_at(cdp, sid, target["x"], target["y"])
    time.sleep(3.5)

    dom = cdp.eval(r"""
    (() => {
      const out = {imgs: [], canvas: [], iframe: []};
      for (const el of document.querySelectorAll('img')) {
        const s = el.getAttribute('src') || '';
        const r = el.getBoundingClientRect();
        if (r.width >= 90 || s.startsWith('data:image')) {
          out.imgs.push({label: el.getAttribute('aria-label') || '', w: Math.round(r.width),
                         h: Math.round(r.height), nw: el.naturalWidth, len: s.length,
                         kind: s.startsWith('data:') ? 'data' : s.slice(0, 32)});
        }
      }
      for (const el of document.querySelectorAll('canvas')) {
        const r = el.getBoundingClientRect();
        out.canvas.push({w: Math.round(r.width), h: Math.round(r.height),
                         x: Math.round(r.left), y: Math.round(r.top), cls: (el.className||'').toString().slice(0,30)});
      }
      for (const el of document.querySelectorAll('iframe')) {
        const r = el.getBoundingClientRect();
        out.iframe.push({src: (el.getAttribute('src')||'').slice(0,60), w: Math.round(r.width), h: Math.round(r.height)});
      }
      return out;
    })()
    """, sid, await_promise=False)
    print("\nimg:", json.dumps(dom["imgs"], ensure_ascii=False)[:700])
    print("canvas:", json.dumps(dom["canvas"], ensure_ascii=False)[:400])
    print("iframe:", json.dumps(dom["iframe"], ensure_ascii=False)[:300])
    shot(cdp, sid, "dy_clicked_login")
    cdp.call("Browser.close", timeout=5)


main()
