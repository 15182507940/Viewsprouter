"""看 edge://inspect/#remote-debugging 页面上到底有没有「允许远程调试」开关。"""
import base64
import json
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, r"D:/My Boys/信息破茧/minibuddy")
import douyin_login as D

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 9888
OUT = r"D:/My Boys/信息破茧/demo/.workbuddy/tmp"

subprocess.Popen([EDGE, f"--remote-debugging-port={PORT}",
                  r"--user-data-dir=C:\tmp\dy_inspect",
                  "--no-first-run", "--no-default-browser-check",
                  "--window-size=1100,860",
                  "edge://inspect/#remote-debugging"],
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
    print("没起来")
    sys.exit(1)
print("Browser:", ver.get("Browser"))

cdp = D._CDP(ver["webSocketDebuggerUrl"])
t = cdp.call("Target.getTargets")
page = [x for x in t["targetInfos"] if x["type"] == "page"]
print("已开标签:", [(p.get("url") or "")[:50] for p in page])
tid = page[0]["targetId"]
sid = cdp.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
cdp.call("Page.enable", {}, sid)
cdp.call("Runtime.enable", {}, sid)
time.sleep(3)

# inspect 页面是多层 shadow DOM，递归挖文本
txt = cdp.eval(r"""
(() => {
  const out = [];
  const walk = (root, depth) => {
    if (!root || depth > 8) return;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) walk(el.shadowRoot, depth + 1);
      const t = (el.textContent || '').trim();
      if (t && t.length < 60 && el.children.length === 0) out.push(t);
    }
  };
  walk(document, 0);
  return [...new Set(out)].slice(0, 60);
})()
""", sid, await_promise=False)
print("\n页面文本节点:")
for s in (txt or []):
    print("  ·", s)

shot = cdp.call("Page.captureScreenshot", {"format": "png"}, sid)
open(f"{OUT}/inspect_page.png", "wb").write(base64.b64decode(shot["data"]))
print("\n截图: inspect_page.png")
cdp.call("Browser.close", timeout=5)
