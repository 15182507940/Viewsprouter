"""「覆盖几天」的口径测试（离线，不需要浏览器）。

为什么单独测这个：跨度以前按「首末日期相差 + 1」数自然日，
选「近 1 天」只要跨过午夜就显示「2 天」，选 7 天显示 8 天 ——
和用户选的范围自相矛盾，看起来像筛选算错了。
现在统一为「首末记录之间的真实间隔，向上取整，最少 1 天」，
而且 Python、C++ 引擎、各来源统计三处必须一致。

运行：python test_span.py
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
import csv
import json
import subprocess
import tempfile
import datetime

HERE = _MB
sys.path.insert(0, HERE)
os.chdir(HERE)
os.environ["MOCK_MODE"] = "true"

import app as A  # noqa: E402

FE = []


def check(name, ok, extra=""):
    print(("  ok   " if ok else "  FAIL ") + name + ("" if ok else " → %s" % (extra,)))
    if not ok:
        FE.append(name)


def ts(s):
    return int(datetime.datetime.strptime(s, "%Y-%m-%d %H:%M:%S").timestamp())


print("[1] Python：_span_text 覆盖时长")
cases = [
    ("跨午夜的 1 天", ["2026-10-26 18:00:00", "2026-10-27 17:50:00"], 1),
    ("7 天窗口", ["2026-10-20 22:56:00", "2026-10-27 14:02:00"], 7),
    ("同一天", ["2026-10-25 09:00:00", "2026-10-25 22:00:00"], 1),
    ("92 天", ["2026-07-27 10:00:00", "2026-10-27 10:00:00"], 92),
    ("单条记录", ["2026-10-27 10:00:00"], 1),
    ("刚刚超过 1 天", ["2026-10-26 10:00:00", "2026-10-27 10:30:00"], 2),
]
for label, stamps, want in cases:
    recs = [{"view_at": ts(s)} for s in stamps]
    got = A._span_text(recs)
    check("%s → %d 天" % (label, want), got.startswith("%d 天" % want), got)

print("\n[2] C++ 引擎：days_span 与 Python 同口径")
exe = os.path.join(HERE, "..", "cpp-engine", "engine.exe")
if not os.path.exists(exe):
    print("  （跳过：engine.exe 不在，先运行 cpp-engine/build.bat）")
else:
    head = ["title", "platform", "category", "duration_sec", "watched_sec",
            "watched_at", "liked", "saved", "finished"]
    for label, stamps, want in cases:
        p = os.path.join(tempfile.gettempdir(), "span_test.csv")
        with open(p, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(head)
            for s in stamps:
                w.writerow(["t", "bilibili", "知识", "300", "300", s, "0", "0", "1"])
        out = subprocess.run([exe], stdin=open(p, "rb"), capture_output=True).stdout
        d = json.loads(out.decode("utf-8"))
        check("引擎 %s → %d 天" % (label, want), d.get("days_span") == want,
              d.get("days_span"))

print("\n[3] 各来源统计（compute_metrics 的 source_stats）不会倒退回数自然日")
rows = []
for s in ("2026-10-26 18:00:00", "2026-10-27 17:50:00"):
    rows.append({"title": "t", "platform": "bilibili", "category": "知识",
                 "duration_sec": "300", "watched_sec": "300", "watched_at": s,
                 "liked": "0", "saved": "0", "finished": "1", "source": "history",
                 "author": "a"})
p = os.path.join(tempfile.gettempdir(), "span_comp.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
from tools.compute_metrics import ComputeMetrics  # noqa: E402

m = ComputeMetrics().run(path=p)
stats = ((m.get("data") or {}).get("source_stats")) or []
hist = [s for s in stats if s.get("source") == "history"]
check("来源统计里已有一条 history", bool(hist), stats)
if hist:
    check("跨午夜只算 1 天（不是 2 天）", hist[0].get("days") == 1, hist[0])

print()
if FE:
    print("失败 %d 项：%s" % (len(FE), FE))
    sys.exit(1)
print("全部通过：跨度按真实间隔、向上取整，三处口径一致")
