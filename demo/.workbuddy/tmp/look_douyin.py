"""看浏览器到底打开了什么：URL / 标题 / 截图。"""
import base64
import json
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, r"D:/My Boys/信息破茧/minibuddy")
import douyin_login as D

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PROFILE = r"C:\tmp\dy_look"
PORT = 9444
OUT = r"D:/My Boys/信息破茧/demo/.workbuddy/tmp"


def shot(cdp, sid, name, clip=None):
    p = {"format": "png"}
    if clip:
        p["clip"] = clip
    r = cdp.call("Page.captureScreenshot", p, sid, timeout=30)
    raw = base64.b64decode(r["data"])
    open(f"{OUT}/{name}.png", "wb").write(raw)
    print(f"  截图 {name}.png {len(raw)} 字节")


def main():
    subprocess.Popen(
        [EDGE, f"--remote-debugging-port={PORT}", f"--user-data-dir={PROFILE}",
         "--no-first-run", "--no-default-browser-check", "--window-size=1100,850",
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
    if not ver:
        print("浏览器没起来")
        return
    print("Browser:", ver.get("Browser"))

    cdp = D._CDP(ver["webSocketDebuggerUrl"])
    tgt = cdp.call("Target.createTarget", {"url": "https://www.douyin.com/"})
    sid = cdp.call("Target.attachToTarget", {"targetId": tgt["targetId"], "flatten": True})["sessionId"]
    cdp.call("Page.enable", {}, sid)
    cdp.call("Runtime.enable", {}, sid)

    for wait in (6, 6):
        time.sleep(wait)
        info = cdp.eval("({url: location.href, title: document.title, "
                        "body: (document.body?document.body.innerText.slice(0,180):''), "
                        "imgs: document.querySelectorAll('img').length})",
                        sid, await_promise=False, timeout=20)
        print(f"\n[{wait}s 后]")
        print("  URL:", info.get("url"))
        print("  标题:", info.get("title"))
        print("  正文:", (info.get("body") or "").replace("\n", " ")[:180])
        print("  img 数:", info.get("imgs"))
        shot(cdp, sid, f"dy_view_{wait}_{int(time.time())%1000}")

    # 尝试点登录并截图
    r = cdp.eval(r"""
    (() => {
      const all = [...document.querySelectorAll('button, div, span, a, p')];
      const btn = all.find(e => {
        const t = (e.textContent || '').trim();
        return (t === '登录' || t === '登录/注册') && e.offsetParent !== null;
      });
      if (!btn) return 'no login button';
      btn.click();
      return 'clicked';
    })()
    """, sid, await_promise=False)
    print("\n点登录:", r)
    time.sleep(4)

    dom = cdp.eval(r"""
    (() => {
      const out = {imgs: [], canvas: 0, big: []};
      for (const el of document.querySelectorAll('img')) {
        const s = el.getAttribute('src') || '';
        const w = el.naturalWidth || 0;
        if (w >= 80 || s.startsWith('data:image')) {
          out.imgs.push({label: el.getAttribute('aria-label') || '', w, h: el.naturalHeight || 0,
                         len: s.length, kind: s.startsWith('data:') ? 'data' : s.slice(0, 40)});
        }
      }
      out.canvas = document.querySelectorAll('canvas').length;
      out.big = [...document.querySelectorAll('div')]
        .filter(e => { const r = e.getBoundingClientRect(); return r.width > 280 && r.height > 280 && r.height < 800; })
        .slice(0, 5).map(e => ({cls: (e.className || '').toString().slice(0, 50),
                                w: Math.round(e.getBoundingClientRect().width),
                                h: Math.round(e.getBoundingClientRect().height)}));
      return out;
    })()
    """, sid, await_promise=False)
    print("\n图片:", json.dumps(dom.get("imgs"), ensure_ascii=False)[:800])
    print("canvas 数:", dom.get("canvas"))
    print("大容器:", json.dumps(dom.get("big"), ensure_ascii=False)[:400])
    shot(cdp, sid, "dy_after_login_click")
    cdp.call("Browser.close", timeout=5)


main()
