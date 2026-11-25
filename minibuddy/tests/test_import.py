"""导入记录验证：CSV 导入 → 注册为数据源 → 跑完整检测。

覆盖：
  1. 表头契约：缺列必须报得出来（引擎要求的 9 列）
  2. 合法 CSV 经 _ingest 落盘并注册为数据源，返回条数/跨度/分类/平台
  3. 缺列的 CSV 给出可读错误，不注册数据源
  4. 导入后 sample=imported 能跑通 6 步并产出报告（含自述块）

历史说明：本测试原来打 /api/import-template / /api/import-records 两个路由，
这两个路由在「Agent 化首页」改版时随手动三栏一起移除了——现在的导入链路是
前端把文件内容塞进对话附件 → chat_flow.save_attachments → _ingest 落盘注册。
测试改为直接打 _parse_import / _ingest，验证的是同一条链路的后半段。
运行：python test_import.py
"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import os
import sys
import json
import tempfile

HERE = _MB
sys.path.insert(0, HERE)
os.chdir(HERE)
os.environ["MOCK_MODE"] = "true"

import app as A

A.WORKSPACE = tempfile.mkdtemp(prefix="minibuddy-import-")
A.SAMPLES.pop("bilibili", None)
c = A.app.test_client()

HEADER = "title,platform,category,duration_sec,watched_sec,watched_at,liked,saved,finished"


def make_csv(n=40):
    cats = ["知识", "娱乐", "生活", "游戏"]
    rows = [HEADER]
    for i in range(n):
        rows.append(f"测试视频{i},抖音,{cats[i % 4]},120,30,2026-10-{10 + i % 10:02d} 2{i % 4}:0{i % 6}:00,"
                    f"0,{1 if i % 5 == 0 else 0},0")
    return "\n".join(rows)


print("[1] 表头契约：缺列必须报得出来（引擎要求的 9 列）")
rows, err, meta = A._parse_import("a,b\n1,2\n")
print("   ", (err or "")[:70])
assert rows is None and "缺少必需列" in (err or ""), "缺列必须报「缺少必需列」"
rows, err, meta = A._parse_import(make_csv(3))
assert rows and len(rows) == 3 and not err, "9 列齐全必须能解析"

print("\n[2] 合法 CSV 经 _ingest 落盘并注册为数据源")
d, err, stats = A._ingest(make_csv(40), "douyin.csv")
assert err is None and d and d.get("ok"), d
print("   ", {k: d[k] for k in ("ok", "count", "span", "categories", "platforms")})
assert d["count"] == 40
assert d["categories"] == 4 and d["platforms"] == ["抖音"]
assert "imported" in A.SAMPLES, "导入后应注册为数据源"
assert os.path.exists(A.SAMPLES["imported"])

print("\n[3] 缺列 CSV：必须报错且不污染已有数据源")
before = A.SAMPLES.get("imported")
d, err, stats = A._ingest("a,b\n1,2\n", "bad.csv")
print("   ", (err or "")[:70], "…")
assert d is None and "缺少必需列" in (err or "")
assert A.SAMPLES.get("imported") == before, "失败时不应替换已有数据源"

print("\n[4] 空文件 / 只有表头")
d, err, stats = A._ingest(HEADER + "\n", "empty.csv")
print("   ", err)
assert d is None and err, "空文件必须报错"

print("\n[5] 导入的数据能跑完整检测（sample=imported）")
r = c.post("/api/task", json={"identity": "现状自评：刷完就忘；期望目标：想真正用上", "sample": "imported"})
assert r.status_code == 200, r.get_json()
tid = r.get_json()["task_id"]
events, tools, rid = [], [], None
for line in c.get("/api/stream/" + tid).data.decode("utf-8").split("\n"):
    if line.startswith("event:"):
        events.append(line.split(":", 1)[1].strip())
    elif line.startswith("data:"):
        j = json.loads(line[5:].strip())
        if j.get("tool"):
            tools.append(j["tool"])
        if j.get("report_id"):
            rid = j["report_id"]
print("   事件:", events[-2:], "| 步数:", len(tools), "| 报告:", rid)
assert "done" in events
assert len(tools) == 7, f"应跑 7 步（任务拆解 + 6 个工具），实际 {tools}"
assert rid and os.path.exists(os.path.join(A.WORKSPACE, rid + ".html"))

html = open(os.path.join(A.WORKSPACE, rid + ".html"), encoding="utf-8").read()
assert "你的自述" in html, "报告应包含对话里收集的自述"
assert "现状自评" in html and "期望目标" in html

print("\n" + "=" * 60)
print("全部通过：表头契约 / 导入 / 错误处理 / 导入数据跑通检测")
