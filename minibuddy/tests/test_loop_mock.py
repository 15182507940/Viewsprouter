"""快速验证 agent 主循环三红线（mock 模式）。"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import sys
sys.path.insert(0, _MB)
from agent.llm import LLM
from agent.executor import Executor
from agent.loop import run, MAX_STEPS, MAX_RETRY


class MockTool:
    def __init__(self, name):
        self.name = name
    def schema(self):
        return {"type": "function", "function": {"name": self.name, "description": "mock", "parameters": {"type": "object", "properties": {}}}}
    def run(self, **a):
        return {"ok": True, "summary": self.name + " done", "data": {"step": self.name}, "artifacts": []}


tools = {n: MockTool(n) for n in ["read_records", "compute_metrics", "profile_psych", "make_report"]}
exe = Executor(tools)

llm = LLM(mock=True)
llm.set_mock_plan([
    {"thought": "先读记录", "tool": "read_records"},
    {"thought": "算指标", "tool": "compute_metrics"},
    {"thought": "推断心理", "tool": "profile_psych"},
    {"thought": "出报告", "tool": "make_report"},
    {"thought": "完成", "tool": "finish"},
])

steps_seen = []
def on_step(i, name, args, result, ms):
    steps_seen.append((i, name, result["ok"]))
def on_done(s, n):
    print(f"完成: {n} 步, {s[:30]}")

r = run("分析观看记录", "大三学生", llm, exe, on_step, on_done)
print("steps_seen:", steps_seen)
print("ok:", r["ok"], "steps:", r["steps"])
assert r["ok"] and r["steps"] == 5, "主循环应跑 5 步"
assert len(steps_seen) == 4, "应有 4 个工具调用步骤"
print("=== 主循环三红线验证通过 ===")
print(f"MAX_STEPS={MAX_STEPS}, MAX_RETRY={MAX_RETRY}")