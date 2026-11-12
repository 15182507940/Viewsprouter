"""验证 6 个工具能独立跑通全链路。"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import sys, os, tempfile
sys.path.insert(0, _MB)
from tools.read_records import ReadRecords
from tools.compute_metrics import ComputeMetrics
from tools.profile_psych import ProfilePsych
from tools.search_resources import SearchResources
from tools.make_chart import MakeChart
from tools.make_report import MakeReport

HERE = _MB
COCOON = os.path.abspath(os.path.join(HERE, "..", "samples", "demo_cocoon.csv"))
BALANCED = os.path.abspath(os.path.join(HERE, "..", "samples", "demo_balanced.csv"))
WS = os.path.join(tempfile.gettempdir(), "minibuddy-workspace")
os.makedirs(WS, exist_ok=True)

print("=== 工具链验证（茧房型）===")
r1 = ReadRecords().run(path=COCOON)
print("1. read_records:", r1["ok"], r1["summary"])
assert r1["ok"]

r2 = ComputeMetrics().run(path=COCOON)
print("2. compute_metrics:", r2["ok"], r2["summary"])
assert r2["ok"]
metrics = r2["data"]
print("   指标:", {k: round(v, 3) for k, v in metrics.items()
                  if isinstance(v, (int, float)) and k != "category_dist"})

r3 = ProfilePsych().run(metrics=metrics, identity="大三计算机学生")
print("3. profile_psych:", r3["ok"], r3["data"]["psych"][:40] + "...")
assert r3["ok"]

r4 = SearchResources().run(metrics=metrics, identity="大三计算机学生")
print("4. search_resources:", r4["ok"], f"{len(r4['data']['resources'])} 资源 + {len(r4['data']['plan'])} 动作")
assert r4["ok"]

r5 = MakeChart().run(metrics=metrics)
print("5. make_chart:", r5["ok"], f"SVG {len(r5['data']['svg'])} 字符")
assert r5["ok"] and "<svg" in r5["data"]["svg"]

r6 = MakeReport(workspace=WS).run(
    metrics=metrics, psych=r3["data"]["psych"],
    resources=r4["data"]["resources"], plan=r4["data"]["plan"],
    identity="大三计算机学生", task_id="test-cocoon",
)
print("6. make_report:", r6["ok"], r6["summary"])
assert r6["ok"] and os.path.exists(r6["data"]["report_path"])

print("\n=== 均衡型对比 ===")
m2 = ComputeMetrics().run(path=BALANCED)["data"]
print("茧房型 熵:", round(metrics["entropy"], 3), " 收藏率:", round(metrics["save_rate"], 3))
print("均衡型 熵:", round(m2["entropy"], 3), "  收藏率:", round(m2["save_rate"], 3))
assert m2["entropy"] > metrics["entropy"], "均衡型熵应高于茧房型"
assert m2["save_rate"] < metrics["save_rate"], "均衡型收藏率应低于茧房型"

print("\n=== 6 个工具全部验证通过，三类覆盖：读文件/算数据/出成品 ===")
print(f"报告已生成: {r6['data']['report_path']}")