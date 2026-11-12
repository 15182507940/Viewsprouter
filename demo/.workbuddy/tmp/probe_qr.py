"""调试：抖音登录弹窗里二维码到底是什么元素。"""
import json
import os
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, r"D:/My Boys/信息破茧/minibuddy")
import douyin_login as D

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PROFILE = r"C:\tmp\dy_probe_qr"
PORT = 9333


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
    if not ver:
        print("浏览器没起来")
        return
    cdp = D._CDP(ver["webSocketDebuggerUrl"])
    tgt = cdp.call("Target.createTarget", {"url": "about:blank"})
    sid = cdp.call("Target.attachToTarget", {"targetId": tgt["targetId"], "flatten": True})["sessionId"]
    cdp.call("Page.enable", {}, sid)
    cdp.call("Runtime.enable", {}, sid)
    cdp.call("Page.navigate", {"url": "https://www.douyin.com/"}, sid, timeout=60)
    time.sleep(8)

    print("=== 页面标题 ===", cdp.eval("document.title", sid, await_promise=False))

    # 点登录
    r = cdp.eval(r"""
    (() => {
      const all = [...document.querySelectorAll('button, div, span, a, p')];
      const btn = all.find(e => {
        const t = (e.textContent || '').trim();
        return (t === '登录' || t === '登录/注册') && e.offsetParent !== null && e.children.length <= 2;
      });
      if (!btn) return 'no button';
      btn.click();
      return 'clicked: ' + btn.className;
    })()
    """, sid, await_promise=False)
    print("=== 点击登录 ===", r)

    for sec in (2, 4, 7):
        time.sleep(2)
        info = cdp.eval(r"""
        (() => {
          const out = {imgs: [], canvas: [], dialogs: []};
          for (const el of document.querySelectorAll('img')) {
            const s = el.getAttribute('src') || '';
            if (s.startsWith('data:image')) {
              out.imgs.push({label: el.getAttribute('aria-label') || '', cls: (el.className||'').slice(0,40),
                             w: el.naturalWidth, h: el.naturalHeight, len: s.length, head: s.slice(0, 26)});
            }
          }
          for (const el of document.querySelectorAll('canvas')) {
            const w = el.width || 0, h = el.height || 0;
            if (w >= 60 && h >= 60) out.canvas.push({w, h, cls: (el.className||'').slice(0,40)});
          }
          for (const el of document.querySelectorAll('[class*="login"], [class*="Login"], [id*="login"]')) {
            const r = el.getBoundingClientRect();
            if (r.width > 150 && r.height > 150) out.dialogs.push({cls: (el.className||'').slice(0,60), w: Math.round(r.width), h: Math.round(r.height)});
          }
          return out;
        })()
        """, sid, await_promise=False)
        print(f"\n--- t+{sec}s ---")
        print("  data:image 图片:", json.dumps(info.get("imgs"), ensure_ascii=False)[:700])
        print("  大 canvas:", json.dumps(info.get("canvas"), ensure_ascii=False)[:300])
        print("  登录容器:", json.dumps(info.get("dialogs")[:4], ensure_ascii=False)[:400])

    # 整页截图看看真实样子
    shot = cdp.call("Page.captureScreenshot", {"format": "png"}, sid)
    import base64
    open(r"D:/My Boys/信息破茧/demo/.workbuddy/tmp/dy_page.png", "wb").write(base64.b64decode(shot["data"]))
    print("\n截图已存 dy_page.png")
    cdp.call("Browser.close", timeout=5)


main()
