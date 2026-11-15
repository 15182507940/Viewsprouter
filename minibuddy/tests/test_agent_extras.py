# -*- coding: utf-8 -*-
"""加分项验收：失败重试可见 / 评审 Agent / 跨会话记忆。

跑法：python tests/test_agent_extras.py
纯离线：不联网、不调真模型、不写真实工作区（session_store 被重定向到临时目录）。
"""
import os as _os
import sys as _sys
import tempfile

_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)

from agent.loop import run as loop_run          # noqa: E402
from agent import reviewer                      # noqa: E402
import session_store as SS                      # noqa: E402
import runtime_paths as P                       # noqa: E402

fails = []


def ok(cond, label):
    print(("  OK   " if cond else "  FAIL ") + label)
    if not cond:
        fails.append(label)


class FakeLLM:
    """按脚本依次返回决策；不联网、不产生随机性。"""
    mock = False

    def __init__(self, script):
        self.script = list(script)
        self.n = 0

    def chat(self, messages, tools=None, temperature=0.3):
        self.n += 1
        if self.n > len(self.script):
            return {"content": "结束", "tool_call": {"name": "finish", "args": {}}}
        return self.script[self.n - 1]


class FakeExecutor:
    def __init__(self, handler):
        self.handler = handler
        self.calls = []

    def schema(self):
        return []

    def run(self, name, args, on_confirm=None):
        self.calls.append((name, dict(args or {})))
        return self.handler(name, args or {})


def tc(name, args=None):
    return {"content": "思考", "tool_call": {"name": name, "args": args or {}}}


print("[1] 失败重试：错误回灌 → 改参数 → 成功，三个阶段都要推给前端")
events = []


def handler_retry(name, args):
    if args.get("path") == "bad.csv":
        return {"ok": False, "summary": "文件不存在：bad.csv", "data": {}, "artifacts": []}
    return {"ok": True, "summary": "读到 30 条", "data": {"total": 30}, "artifacts": []}


llm = FakeLLM([
    tc("read_records", {"path": "bad.csv"}),
    tc("read_records", {"path": "good.csv"}),
    tc("finish"),
])
exe = FakeExecutor(handler_retry)
r = loop_run(task="不要报告，只读个文件", identity="测试", llm=llm, executor=exe,
             on_retry=lambda s, t, a, m, n, p: events.append((p, t, m)))
phases = [e[0] for e in events]
ok("failed" in phases, "推了「失败」事件")
ok("redo" in phases, "推了「已修正参数」事件")
ok("recovered" in phases, "推了「重试后成功」事件")
ok(len(exe.calls) == 2, "恰好执行两次（没有拿旧参数空转）")
ok(exe.calls[1][1].get("path") == "good.csv", "第二次用的是模型修正后的参数")
ok(r.get("ok") is True, "主循环正常收尾，没有被重试卡死")

print("[2] 重试边界：模型不给新工具时立即停止，不空转")
events2 = []
llm2 = FakeLLM([
    tc("read_records", {"path": "bad.csv"}),
    {"content": "我不改了", "tool_call": {"name": "finish", "args": {}}},
    tc("finish"),
])
exe2 = FakeExecutor(handler_retry)
loop_run(task="不要报告", identity="测试", llm=llm2, executor=exe2,
         on_retry=lambda s, t, a, m, n, p: events2.append(p))
ok(len(exe2.calls) == 1, "模型说收尾后没有再执行一次旧工具")
ok("redo" not in events2, "没有误报「已修正参数」")

print("[3] 评审 Agent：报告生成后自审一次，结论回灌上下文")
reviews = []
report_data = {
    "report_id": "r1",
    "review": {"sections": ["一、指标", "二、茧型", "三、你的茧长什么样", "四、破壁方案",
                            "五、资源池", "六、当下热点"],
               "asks": ["深夜时段怎么改"], "asks_used": True,
               "metrics": {"total": 30}, "pool_cards": 3, "plan_items": 4},
}


def handler_report(name, args):
    return {"ok": True, "summary": "报告已生成", "data": report_data, "artifacts": []}


llm3 = FakeLLM([
    tc("make_report"),
    {"content": '```json\n{"pass": false, "issues": ["回应不够具体"], "note": "评审未通过"}\n```',
     "tool_call": None},
    tc("finish"),
])
exe3 = FakeExecutor(handler_report)
r3 = loop_run(task="不要报告，只验证评审", identity="测试", llm=llm3, executor=exe3,
              on_review=lambda v: reviews.append(v))
ok(len(reviews) == 1, "评审员只审一次")
ok(reviews and reviews[0].get("pass") is False, "不通过结论被正确解析（带 Markdown 围栏也能解析）")
ok(reviews and reviews[0].get("issues") == ["回应不够具体"], "issues 保留")
ok(any("[评审员 意见]" in str(m.get("content", "")) for m in r3.get("context", [])),
   "评审意见回灌进主循环上下文")
ok(any("评审员给出了一次不通过意见" in str(m.get("content", "")) for m in r3.get("context", [])),
   "不通过时给主 Agent 下了一次修正指令")

print("[4] 评审 Agent：模型返回垃圾 / 抛异常时降级为通过，不拖挂")
ok(reviewer.review(FakeLLM([{"content": "我不是 JSON", "tool_call": None}]),
                   report_data, []).get("pass") is True, "输出不合法 → 按通过处理")


class BoomLLM:
    mock = False

    def chat(self, *a, **k):
        raise RuntimeError("网络断了")


ok(reviewer.review(BoomLLM(), report_data, []).get("pass") is True, "请求抛异常 → 按通过处理")

print("[5] 跨会话记忆：落盘 → 重启恢复 → 损坏自愈 → 容量上限")
tmp = tempfile.mkdtemp(prefix="wb_session_")
_orig = P.default_workspace
P.default_workspace = lambda: tmp
try:
    contexts = {"r1": {"metrics": {"total": 30}, "psych": "茧型", "dialog": [{"role": "user", "content": "x"}]}}
    last = {"task": "上周检测", "summary": "信息熵偏高"}
    SS.save(contexts, last)
    SS.append_history("r1", "深夜时段怎么改", "把 23 点后的推送关掉", contexts, last)
    ok(_os.path.isfile(_os.path.join(tmp, "session.json")), "session.json 已落盘")
    loaded = SS.load()
    ok(loaded["contexts"].get("r1", {}).get("metrics", {}).get("total") == 30, "重启后指标上下文恢复")
    ok(loaded["last_run"].get("summary") == "信息熵偏高", "重启后上一轮任务摘要恢复")
    ok(len(SS.history_for("r1")) == 2, "重启后对话历史恢复（一问一答）")
    ok(SS.history_for("r1")[0]["content"] == "深夜时段怎么改", "历史内容正确")
    with open(_os.path.join(tmp, "session.json"), "w", encoding="utf-8") as f:
        f.write("{ this is broken")
    broken = SS.load()
    ok(broken["contexts"] == {} and broken["last_run"]["task"] == "", "损坏文件自愈为空记忆")
    big = {f"r{i}": {"metrics": {"total": i}} for i in range(25)}
    SS.save(big, last)
    ok(len(SS.load()["contexts"]) == 20, "上下文容量上限 20 份")
finally:
    P.default_workspace = _orig

print()
if fails:
    print(f"结果：{len(fails)} 项未通过 -> {fails}")
    raise SystemExit(1)
print("结果：加分项验收全部通过")
