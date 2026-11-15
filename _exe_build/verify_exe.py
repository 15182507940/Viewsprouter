"""打包后端到端验收：静态资源 / 工具发现 / 钥匙状态 / 完整检测出报告。

用法（先另起终端把 exe 跑在 8011）：
    _exe_build\\.venv\\Scripts\\python.exe _exe_build\\verify_exe.py
可选：环境变量 VERIFY_FULL=0 时跳过耗时约 2 分钟的完整检测。
"""
import os
import sys
import json
import time
import requests

BASE = os.getenv("VERIFY_BASE", "http://127.0.0.1:8011")
FULL = os.getenv("VERIFY_FULL", "1") != "0"
S = requests.Session()


def get(path, **kw):
    try:
        r = S.get(BASE + path, timeout=kw.pop("timeout", 8), **kw)
        return r
    except Exception as e:
        print("  ✗ %-32s 连接失败 %s: %s" % (path, type(e).__name__, e))
        return None


def main():
    print("== 1. 静态与基础接口 ==")
    r = get("/")
    ok_home = bool(r is not None and r.status_code == 200 and len(r.content) > 8000)
    print("  %s 首页                       HTTP %s, %s bytes" %
          ("✓" if ok_home else "✗", getattr(r, "status_code", "-"), len(r.content) if r else 0))
    for f in ("app.js", "style.css", "motion.js", "index.html"):
        rr = get("/" + f)
        good = rr is not None and rr.status_code == 200 and len(rr.content) > 1000
        print("  %s /%-30s HTTP %s, %s bytes" %
              ("✓" if good else "✗", f, getattr(rr, "status_code", "-"),
               len(rr.content) if rr else 0))
    for api in ("/api/ai-status", "/api/key-info", "/api/shortcut", "/api/reports"):
        rr = get(api)
        good = rr is not None and rr.status_code == 200
        extra = ""
        if good and api == "/api/key-info":
            extra = " → " + json.dumps({k: rr.json().get(k) for k in ("has_key", "ai_ready", "source")},
                                       ensure_ascii=False)
        if good and api == "/api/ai-status":
            extra = " → " + rr.text[:100]
        print("  %s %-31s HTTP %s%s" %
              ("✓" if good else "✗", api, getattr(rr, "status_code", "-"), extra))

    print("\n== 2. 工具发现（冻结包清单是否生效）==")
    log = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Viewsprouter", "exe", "logs", "backend.log")
    if os.path.isfile(log):
        tail = open(log, encoding="utf-8", errors="replace").read()[-4000:]
        for line in tail.splitlines():
            if "[工具" in line or "启动 →" in line or "冻结包清单" in line:
                print("  |", line.strip())
    else:
        print("  ✗ 日志文件不存在：", log)

    if not FULL:
        print("\n（VERIFY_FULL=0，跳过完整检测）")
        return 0

    print("\n== 3. 完整检测（约 1~3 分钟）==")
    t0 = time.time()
    try:
        resp = S.post(BASE + "/api/task", json={
            "sample": "imported", "identity": "exe 打包验收",
            "task": "生成检测报告", "days": 0}, timeout=15)
        print("  POST /api/task →", resp.status_code, resp.text[:160])
        if resp.status_code != 200:
            return 1
        tid = resp.json()["task_id"]
    except Exception as e:
        print("  ✗ 提交任务失败", type(e).__name__, e)
        return 1

    steps, final, bad = [], None, []
    with S.get(BASE + "/api/stream/" + tid, stream=True, timeout=(10, 300)) as st:
        print("  SSE HTTP", st.status_code)
        ev = ""
        for raw in st.iter_lines(decode_unicode=True):
            if raw is None:
                continue
            line = raw.strip("\r")
            if line.startswith("event:"):
                ev = line[6:].strip()
                continue
            if not line.startswith("data:"):
                continue
            try:
                d = json.loads(line[5:].strip())
            except Exception as e:
                bad.append((ev, str(e)[:60]))
                continue
            if ev == "step_end":
                steps.append((d.get("tool"), d.get("ok"), str(d.get("summary", ""))[:48]))
                print("   · %-22s ok=%-5s %s" % steps[-1])
            if ev in ("done", "failed"):
                final = (ev, d)
                break
    print("  耗时 %.1fs，步骤 %d 个，解析失败 %d 条" % (time.time() - t0, len(steps), len(bad)))
    print("  终态：", final[0] if final else "（未收到）", json.dumps(final[1], ensure_ascii=False)[:220] if final else "")
    if not final or final[0] != "done":
        return 1

    rid = final[1].get("report_id") or ""
    if rid:
        r = get("/api/artifact/" + rid + ".html")
        good = r is not None and r.status_code == 200 and len(r.content) > 20000
        print("  %s 报告 %s.html  HTTP %s, %s bytes" %
              ("✓" if good else "✗", rid, getattr(r, "status_code", "-"), len(r.content) if r else 0))
        if good:
            txt = r.text
            print("     含兴趣版图:", "你的兴趣版图" in txt,
                  "含来源标注:", "资源来源说明" in txt or "破茧资源统一来自 B 站" in txt,
                  "含资源卡:", "破茧路线" in txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
