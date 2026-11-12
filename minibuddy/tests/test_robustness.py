"""鲁棒性验证：坏数据/缺依赖时必须明确失败，不能"假装出报告"。

对齐任务书阶段 5 验收项：
  空 CSV → 不崩、友好提示
  删掉 engine.exe → 提示"请先编译引擎"
  出错时前端能拿到失败原因（事件名必须是 failed，不能和 EventSource 原生 error 混用）
运行：python test_robustness.py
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

A.WORKSPACE = tempfile.mkdtemp(prefix="minibuddy-robust-")
A.SAMPLES.pop("bilibili", None)
# v1.1 起 app.py 不再内置样例（SAMPLES 默认空，改成「用户自己导入」），
# 所以测试要自己把 samples/ 里的 CSV 注册进去，否则 /api/task 直接 400。
_SAMPLES_DIR = os.path.join(os.path.dirname(_MB), "samples")
for _name in ("cocoon", "balanced"):
    _p = os.path.join(_SAMPLES_DIR, f"demo_{_name}.csv")
    if os.path.exists(_p):
        A.SAMPLES[_name] = _p
c = A.app.test_client()


def run(sample):
    r = c.post("/api/task", json={"identity": "测试用户", "sample": sample})
    assert r.status_code == 200, f"{sample} 任务提交失败: {r.status_code}"
    tid = r.get_json()["task_id"]
    resp = c.get("/api/stream/" + tid)
    events, messages, report_id = [], [], None
    for line in resp.data.decode("utf-8").split("\n"):
        if line.startswith("event:"):
            events.append(line.split(":", 1)[1].strip())
        elif line.startswith("data:"):
            d = json.loads(line[5:].strip())
            if d.get("message"):
                messages.append(d["message"])
            if d.get("report_id"):
                report_id = d["report_id"]
    return events, messages, report_id


print("[1] 正常样例：必须 done + 有报告")
ev, msg, rid = run("cocoon")
print("   事件:", ev, "报告:", rid)
assert "done" in ev and rid, "正常样例应产出报告"

print("\n[2] 空 CSV（只有表头）：必须 failed、无报告、有可读原因")
empty = os.path.join(A.WORKSPACE, "empty.csv")
with open(empty, "w", encoding="utf-8") as f:
    f.write("title,platform,category,duration_sec,watched_sec,watched_at,liked,saved,finished\n")
A.SAMPLES["empty"] = empty
ev, msg, rid = run("empty")
print("   事件:", ev)
print("   原因:", msg)
assert "failed" in ev, "空 CSV 必须走 failed 事件"
assert "done" not in ev, "空 CSV 不能报完成"
assert rid is None, "空 CSV 不能产出报告"
assert any("没有任何记录" in m for m in msg), "应给出可读的失败原因"
assert "error" not in ev, "不能再用 error 事件名（会和 EventSource 原生错误混淆）"

print("\n[3] 缺字段 CSV：必须 failed、无报告")
bad = os.path.join(A.WORKSPACE, "bad.csv")
with open(bad, "w", encoding="utf-8") as f:
    f.write("a,b,c\n1,2,3\n")
A.SAMPLES["bad"] = bad
ev, msg, rid = run("bad")
print("   事件:", ev)
print("   原因:", msg)
assert "failed" in ev and rid is None
assert any("缺少必需字段" in m for m in msg), "应提示缺哪些字段"

print("\n[4] 引擎缺失：compute_metrics 必须标记 fatal 并给编译提示")
from tools.compute_metrics import ComputeMetrics
r = ComputeMetrics(engine_path=os.path.join(A.WORKSPACE, "not-built.exe")).run(path=A.SAMPLES["cocoon"])
print("   ", r["summary"])
assert r.get("fatal") is True, "引擎缺失属于致命错误"
assert "build.bat" in r["summary"], "应提示运行 build.bat"

print("\n[5] read_records 的致命错误都带 fatal，主循环才能及时停")
from tools.read_records import ReadRecords
r = ReadRecords().run(path=os.path.join(A.WORKSPACE, "missing.csv"))
print("   文件不存在:", r["summary"])
assert r.get("fatal") is True
r = ReadRecords().run(path=A.SAMPLES["empty"])
print("   空文件:", r["summary"])
assert r.get("fatal") is True

print("\n" + "=" * 60)
print("全部通过：坏数据/缺依赖都会明确失败，不会产出假报告")
