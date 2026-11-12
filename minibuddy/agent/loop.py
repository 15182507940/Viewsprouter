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
MAX_NUDGE = 2   # 模型没调工具就收尾时，最多催它 2 次

SYSTEM_PROMPT = """你是 MiniWorkBuddy，一个能"干活"的通用本地智能体。用户会给你身份描述和一句任务。

你的职责：理解用户的真实意图，自主拆解步骤、按需调用工具、交付结果。决策权在你手里。

可用工具（以 function calling 列表为准）：
- read_records / compute_metrics / profile_psych / search_resources / make_chart / make_report：
  一套完整的信息摄入"体检"流水线——读 CSV → 算指标 → 心理画像 → 破壁方案 → 雷达图 → HTML 报告
- write_document / create_summary：生成文档类成品
- answer_user：直接用文字回答用户（不需要文件产出时用，调用后任务即结束）
- ask_user：缺少关键信息时向用户追问（是/否式）
- finish：文件类任务全部完成时调用

决策规则：
1. 需要产出文件的任务（报告/图表/文档）：调用相应工具完成；调用顺序由你自己根据上下文判断，没有固定顺序。
2. 用户在提问、闲聊、追问，或任务不需要产出文件：直接调用 answer_user，把回答写在 answer 参数里。
3. 工具参数优先从对话里的 [工具 xxx 返回] 提取；metrics 参数要传完整的 dict；path 传用户数据文件路径。
4. 工具失败时错误信息会回灌给你，修正参数重试。
5. 最多 10 步。检测类任务全部完成后调用 finish；answer_user 调用后任务即结束。"""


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
    nudges = 0

    for step in range(MAX_STEPS):
        # 【思考】带着上下文调模型，决定下一步
        decision = llm.chat(mem.get(), tools=executor.schema())
        mem.add_assistant(decision["content"], decision.get("tool_call"))

        tc = decision.get("tool_call")
        if not tc or tc["name"] == "finish":
            # 模型没调工具就想收尾：先催一次，避免「只回一段文字、报告没生成」被当成完成
            if not tc and nudges < MAX_NUDGE and step < MAX_STEPS - 1:
                nudges += 1
                mem.add_user(
                    "请继续：若用户任务需要产出文件且尚未完成，调用下一个工具；"
                    "若用户的问题不需要文件、可以直接回答，调用 answer_user 并把回答写进 answer 参数；"
                    "若所有步骤都已完成，调用 finish。只回复文字不算完成。"
                )
                continue
            summary = decision["content"] or "任务完成"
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

            if not result.get("ok") and not result.get("fatal") and retry < MAX_RETRY:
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

        # 【终止·对话类】answer_user 是终端工具：文字回答即任务完成
        if tc["name"] == "answer_user" and result and result.get("ok"):
            summary = result.get("summary") or "已完成"
            if on_done:
                on_done(summary, step + 1)
            return {"ok": True, "summary": summary, "steps": step + 1, "context": mem.get()}

        # 【终止】数据本身不可用（空CSV/缺字段/引擎缺失）：重试没意义，直接停，
        # 不调用 on_done，避免前端把「没出报告」当成「已完成」
        if result and result.get("fatal"):
            summary = result.get("summary") or "数据不可用，任务终止"
            return {"ok": False, "fatal": True, "summary": summary,
                    "steps": step + 1, "context": mem.get()}

    # 步数上限
    summary = f"达到步数上限 {MAX_STEPS}，返回已有产出"
    if on_done:
        on_done(summary, MAX_STEPS)
    return {"ok": False, "summary": summary, "steps": MAX_STEPS, "context": mem.get()}