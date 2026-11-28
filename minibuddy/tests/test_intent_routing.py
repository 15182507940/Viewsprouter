"""意图路由回归：闲聊/问概念不生成报告，明确要检测才走流水线。

背景：旧逻辑「除非用户明说不要，否则一律出报告」，导致对话模式下说句「你好」
也会被拉去采集数据、跑完整流水线、生成一份无关报告。此测试把新行为钉死。
"""
import os as _os
import sys as _sys

_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)

from agent.llm import LLM
from agent.executor import Executor
from agent.loop import run, SYSTEM_PROMPT
import agent.loop as loop_mod


class MockTool:
    def __init__(self, name):
        self.name = name

    def schema(self):
        return {"type": "function", "function": {
            "name": self.name, "description": "mock",
            "parameters": {"type": "object", "properties": {}},
        }}

    def run(self, **a):
        return {"ok": True, "summary": self.name + " done",
                "data": {"step": self.name}, "artifacts": []}


TOOLS = ["read_records", "compute_metrics", "profile_psych", "search_resources",
         "make_chart", "make_report", "answer_user", "finish"]
BUSINESS = ("read_records", "compute_metrics", "make_report", "search_resources")


def make_env(plan):
    llm = LLM(mock=True)
    llm.set_mock_plan(plan)
    exe = Executor({n: MockTool(n) for n in TOOLS})
    seen = []

    def on_step(i, name, args, result, ms):
        seen.append(name)

    return llm, exe, seen, on_step


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    assert cond, name


# 1. 打招呼：模型调 answer_user，应立刻结束，一个业务工具都不调
llm, exe, seen, on_step = make_env([
    {"thought": "用户只是打招呼", "tool": "answer_user",
     "args": {"answer": "你好，有什么能帮你的？"}},
])
r = run("你好", "匿名用户", llm, exe, on_step)
check("闲聊一步结束", r["ok"] and r["steps"] == 1)
check("闲聊不调任何业务工具", not any(n in seen for n in BUSINESS))
check("闲聊不生成报告", "make_report" not in seen)

# 2. 问概念：同样直接回答
llm, exe, seen, on_step = make_env([
    {"thought": "问概念", "tool": "answer_user", "args": {"answer": "信息熵是衡量…"}},
])
r = run("信息熵是什么意思", "匿名用户", llm, exe, on_step)
check("问概念不出报告", r["ok"] and r["steps"] == 1 and "make_report" not in seen)

# 3. 明确要分析：模型想用一句话偷懒时，必须被拉回把流水线走完
llm, exe, seen, on_step = make_env([
    {"thought": "想偷懒", "tool": "answer_user", "args": {"answer": "还行"}},
    {"thought": "读记录", "tool": "read_records"},
    {"thought": "算指标", "tool": "compute_metrics"},
    {"thought": "出报告", "tool": "make_report"},
    {"thought": "完成", "tool": "finish"},
])
r = run("分析一下我的观看记录", "大三学生", llm, exe, on_step)
check("明确要报告不会被一句话打发", "make_report" in seen)
check("检测流水线真实跑完", r["ok"] and "compute_metrics" in seen)

# 4. 明确拒绝：即便句子里有「分析」，也尊重用户意愿
llm, exe, seen, on_step = make_env([
    {"thought": "用户不要报告", "tool": "answer_user", "args": {"answer": "好，不出报告"}},
])
r = run("分析一下但不要报告", "", llm, exe, on_step)
check("明确拒绝报告时尊重意愿", r["ok"] and r["steps"] == 1 and "make_report" not in seen)

# 5. 后端必须把 answer_user 的回答推送给用户，且无报告任务按「已回答」收尾
app_src = open(_os.path.join(_MB, "app.py"), encoding="utf-8").read()
check("answer_user 一律推成对话气泡",
      'if tool_name == "answer_user":' in app_src
      and 'if followup and tool_name == "answer_user":' not in app_src)
check("无报告任务按已回答收尾", app_src.count('"chat_answer": True') >= 2)

# 6. 提示词与常量不再含有「默认必须出报告」
check("提示词不再默认强制报告", "一律默认出报告" not in SYSTEM_PROMPT)
check("强制报告改为正向意图", "REPORT_INTENT" in SYSTEM_PROMPT or
      any("REPORT_INTENT" in line for line in open(
          _os.path.join(_MB, "agent", "loop.py"), encoding="utf-8").read().splitlines()))

print("\n=== 意图路由回归全部通过 ===")
