# -*- coding: utf-8 -*-
"""采集兜底链路回归：只有 IE 的机器也必须能采、能出报告。

背景（2026-12-02 实测）：验收机器上只有 IE。CDP 驱动 Edge/Chrome 那条路走不通，
界面曾停在「正在准备采集 0%」。

现在有两条路，测试要把「两条路各自该说什么」都钉住：
  1. /api/env-check 说清本机有没有可驱动的浏览器、IE 里有没有登录态；
  2. /api/demo/load 把安装包里的示例数据走 _ingest 入库（和导入 CSV 同一条链路）；
  3. 只有 IE、IE 也没登录 → 立刻返回 need_login（不是「采不了」，而是「登录一次就能采」）；
  4. 有浏览器只是没开调试 → 建议去开调试，而不是让用户绕去 IE 登录；
  5. 采集工具把「下一步做什么」写成人话交给模型，而不是让它原地打转。

运行：python tests/test_demo_fallback.py
"""
import os
import sys
import tempfile
import time
import atexit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("DEEPSEEK_API_KEY", "sk-test-not-real")
os.environ["MOCK_MODE"] = "true"
# 这一组测的是「没带内置浏览器时，只有 IE 的机器怎么兜底」。
# 置 1 让 portable_browser 装作不存在，否则它会真的解压/拉起 Chromium：
# 既拖慢测试，也会把「IE 兜底」的断言全带偏。
os.environ["MW_NO_BUILTIN_BROWSER"] = "1"

# MOCK_MODE 还必须配合 .devmode 标记才生效（发布包防绕过）。
# 单独跑这个测试时自己建一个，跑完删掉——和 test_all.py 的做法一致。
_DEV = os.path.join(os.path.dirname(HERE), ".devmode")
_OWN_DEV = False
if not os.path.isfile(_DEV):
    try:
        open(_DEV, "w", encoding="utf-8").close()
        _OWN_DEV = True
        atexit.register(lambda: os.path.isfile(_DEV) and os.remove(_DEV))
    except OSError:
        pass

import app as A                                   # noqa: E402

assert A.MOCK_MODE, "本测试需要 MOCK_MODE（缺 .devmode 或 MOCK_MODE 环境变量）"

A.WORKSPACE = tempfile.mkdtemp(prefix="vw_demo_test_")
A.SAMPLES.clear()
A.SAMPLE_BY_SID.clear()
C = A.app.test_client()

fails = []


def check(name, cond, extra=""):
    if cond:
        print(f"[√] {name}")
    else:
        print(f"[X] {name} {extra}")
        fails.append(name)


# ---------------------------------------------------------------- 1. 环境体检
r = C.get("/api/env-check?session_id=demo1")
d = r.get_json() or {}
check("env-check 返回 200", r.status_code == 200, str(r.status_code))
check("env-check 说明有无浏览器", "has_chromium" in d and isinstance(d["has_chromium"], bool), str(d))
check("env-check 报告示例数据可用", d.get("demo_available") is True, str(d))
check("没有数据时 has_data 为 False", d.get("has_data") is False, str(d))

# ---------------------------------------------------------------- 2. 示例数据入库
r = C.post("/api/demo/load", json={"session_id": "demo1", "kind": "cocoon"})
d = r.get_json() or {}
check("demo/load 返回 200", r.status_code == 200, str(r.status_code))
check("载入了示例记录", int(d.get("count") or 0) >= 100, str(d.get("count")))
check("跨度为一段真实时间", bool(d.get("span")), str(d.get("span")))
check("注册到本会话的 imported", A.samples_for("demo1").get("imported") == d.get("path"),
      str(A.samples_for("demo1")))
p = d.get("path") or ""
check("落盘的 CSV 真的存在", os.path.isfile(p) and os.path.getsize(p) > 0, p)
with open(p, encoding="utf-8-sig") as f:
    head = f.readline()
check("列结构与引擎一致", "title" in head and "watched_at" in head, head[:80])

r2 = C.get("/api/env-check?session_id=demo1")
check("载入后 env-check 说已有数据", (r2.get_json() or {}).get("has_data") is True)

# 另一个会话不该凭空拿到这份数据（会话隔离不能被兜底破坏）
r3 = C.get("/api/env-check?session_id=demo2")
check("新会话仍是无数据状态", (r3.get_json() or {}).get("has_data") is False)

# ---------------------------------------------------------------- 3. 只有 IE：该说「登录一次就能采」
# 钉死「本机没有 IE 登录态」这个前提，否则在真有 B站 cookie 的机器上测试会跑去联网
import ie_cookie as _iec                                # noqa: E402
_iec.bili_cookies = lambda: {}

A.douyin_live.find_browsers = lambda: []          # 模拟「只有 IE，没有 Edge/Chrome」
collect = A._make_agent_collector({}, "demo1")
t0 = time.time()
res = collect(0)
dt = time.time() - t0
check("没有浏览器时立即返回（<2 秒）", dt < 2.0, "用时 %.2fs" % dt)
check("只有 IE 时给 need_login（登录一次就能采，不是「采不了」）",
      res.get("need_login") is True, str(res))
check("错误里说清是在 IE 里登录", "IE" in str(res.get("error")) and "登录" in str(res.get("error")),
      str(res.get("error"))[:80])
check("带上了登录页地址", "passport.bilibili.com" in str(res.get("login_url")),
      str(res.get("login_url")))

prog = A.douyin_live.get_progress()
check("进度停在 error 而不是一直在跑", prog.get("stage") == "error", str(prog.get("stage")))

# 有浏览器但没开调试：这条路比「绕去 IE 登录」省事，要优先建议开调试
A.douyin_live.find_browsers = lambda: [{"id": "edge", "label": "Edge", "dir": "x",
                                        "debugging": False}]
res2 = collect(0)
check("浏览器在但没开调试时，建议去开调试（而不是让用户换 IE）",
      res2.get("need_debug") is True and "远程调试" in str(res2.get("error")),
      str(res2.get("error"))[:80])

# ---------------------------------------------------------------- 4. 工具层的人话
from tools.collect_bilibili import CollectBilibili      # noqa: E402
A.douyin_live.find_browsers = lambda: []
tool = CollectBilibili(collector=collect)
out = tool.run(days=0)
check("工具失败但仍给出可执行的下一步",
      out.get("ok") is False and "登录" in out.get("summary", ""),
      out.get("summary", "")[:100])

# ---------------------------------------------------------------- 5. 示例数据能跑检测
A.douyin_live.find_browsers = lambda: []
r = C.post("/api/task", json={"identity": "大三学生", "sample": "imported",
                              "session_id": "demo1"})
check("有示例数据时 task 被接受", r.status_code == 200, str(r.status_code))
tid = (r.get_json() or {}).get("task_id")
check("拿到了 task_id", bool(tid), str(tid))
if tid:
    ev = C.get("/api/stream/" + str(tid)).data.decode("utf-8", "ignore")
    check("任务不是立刻失败", "event: failed" not in ev, ev[:120])

# ---------------------------------------------------------------- 6. 前置步骤异常也要「看得见」
# 12-02 卡死的另一种形态：线程在「建 LLM / 装配工具」阶段就抛错，
# 原来没有兜底，线程静默死掉 → 前端一个事件都收不到 → 永远停在 0%。
import queue as _queue                                  # noqa: E402

_real_build_llm = A.build_llm


def _boom(*a, **k):
    raise RuntimeError("模拟装配阶段失败")


A.build_llm = _boom
q2 = _queue.Queue()
try:
    A.run_agent("t-boom", "测一下", "", "imported", q2, 0, [], "demo1", "", "")
finally:
    A.build_llm = _real_build_llm
events = []
while not q2.empty():
    events.append(q2.get())
kinds = [k for k, _ in events]
check("前置步骤异常也会推 failed（不会静默卡死）", "failed" in kinds, str(kinds))
payload = {}
for k, v in events:
    if k == "failed":
        payload = v or {}
check("failed 里有人话原因", "没跑起来" in str(payload.get("message")), str(payload)[:100])

print("")
if fails:
    print("存在失败项：%d 个 → %s" % (len(fails), "; ".join(fails)))
    sys.exit(1)
print("示例数据兜底链路验证通过")