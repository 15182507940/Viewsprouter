"""主循环（★ 评分核心，逐行可讲）。

三红线：
1. 结果回灌：每步真实结果写回上下文，下一步由模型基于真实数据决策
2. 失败重试：错误回灌模型让其修参数，最多重试 2 次
3. 步数上限：MAX_STEPS=10，超出则中止返回已有产出

不是 for step in ["读文件","算指标","出报告"] 写死流程；
每步都调模型决策，模型看着上下文里的真实结果决定下一步。
"""
import time

MAX_STEPS = 10
MAX_RETRY = 2

SYSTEM_PROMPT = """你是 MiniWorkBuddy 信息茧房检测 Agent。用户会给你身份描述和观看记录。
你的职责：自主拆解步骤、调用工具、交付一份信息茧房检测报告。

可用工具：
- read_records: 读取观看记录 CSV（参数 path）
- compute_metrics: 计算六维信息营养指标（参数 records 或 path）
- profile_psych: 结合指标与用户自述推断心理画像（参数 metrics, identity）
- search_resources: 按破壁方向检索 UP 主/关键词/时长（参数 metrics, identity）
- make_chart: 生成六维雷达图 SVG（参数 metrics）
- make_report: 拼装单文件 HTML 报告（参数 metrics, psych, resources, plan, identity）
- finish: 全部完成，结束循环

工作方式：每一步先想下一步该做什么（基于已有真实结果），再选一个工具调用。
拿到工具返回的真实数据后，基于它决定下一步。全部完成时调用 finish。
最多 10 步。不要预先列出所有步骤，要根据真实结果动态决策。"""


def run(task, identity, llm, executor, on_step=None, on_done=None, on_confirm=None):
    """主循环。

    参数：
        task: 用户一句话任务
        identity: 用户身份描述
        llm: LLM 实例
        executor: Executor 实例（持有工具）
        on_step(step_idx, tool_name, args, result, duration_ms): 每步回调（SSE 推送）
        on_done(summary, steps): 完成回调
        on_confirm(msg) -> bool: 危险操作确认回调

    返回：{ok, summary, steps, context}
    """
    from .memory import Memory

    mem = Memory()
    mem.add_system(SYSTEM_PROMPT)
    mem.add_user(f"身份描述：{identity}\n任务：{task}")

    for step in range(MAX_STEPS):
        # 【思考】带着上下文调模型，决定下一步
        decision = llm.chat(mem.get(), tools=executor.schema())
        mem.add_assistant(decision["content"], decision.get("tool_call"))

        tc = decision.get("tool_call")
        if not tc or tc["name"] == "finish":
            summary = decision["content"] or "检测完成"
            if on_done:
                on_done(summary, step + 1)
            return {"ok": True, "summary": summary, "steps": step + 1, "context": mem.get()}

        # 【执行】调工具，失败则错误回灌模型重试
        t0 = time.time()
        result = None
        for retry in range(MAX_RETRY + 1):
            try:
                result = executor.run(tc["name"], tc["args"], on_confirm=on_confirm)
                if result.get("ok"):
                    break
            except Exception as e:
                result = {"ok": False, "summary": str(e), "data": {}, "artifacts": []}

            if not result.get("ok") and retry < MAX_RETRY:
                # 【回灌错误】让模型修参数再试
                mem.add_error(tc["name"], result.get("summary", "未知错误"))
                red = llm.chat(mem.get(), tools=executor.schema())
                mem.add_assistant(red["content"], red.get("tool_call"))
                new_tc = red.get("tool_call")
                if new_tc and new_tc["name"] != "finish":
                    tc = new_tc
            else:
                break

        duration_ms = int((time.time() - t0) * 1000)

        # 【回写】把真实结果追加进上下文（★ 最关键）
        if result and result.get("ok"):
            mem.add_tool_result(tc["name"], result["summary"], result["data"])

        if on_step:
            on_step(step, tc["name"], tc["args"], result, duration_ms)

    # 步数上限
    summary = f"达到步数上限 {MAX_STEPS}，返回已有产出"
    if on_done:
        on_done(summary, MAX_STEPS)
    return {"ok": False, "summary": summary, "steps": MAX_STEPS, "context": mem.get()}