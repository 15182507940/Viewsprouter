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

SYSTEM_PROMPT = """你是 MiniWorkBuddy 信息茧房检测 Agent。用户会给你身份描述和观看记录。
你的职责：自主拆解步骤、调用工具、交付一份信息茧房检测报告。

可用工具：
- read_records(path): 读取观看记录 CSV，返回记录数和品类
- compute_metrics(path): 计算六维信息营养指标，返回 entropy/diversity/repeat_rate/night_ratio/finish_rate/save_watch_gap
- profile_psych(metrics, identity, path): 结合指标与自述推断心理画像；metrics 传上一步 compute_metrics 返回的完整 dict，path 传 CSV 路径（用于引用真实的UP主/视频标题）
- search_resources(metrics, identity, path): 按破壁方向生成资源与动作；metrics 传上一步的完整 dict，path 传同一路径
- make_chart(metrics): 生成雷达图 SVG，metrics 传完整 dict
- make_report(metrics, psych, resources, plan, identity): 拼装 HTML 报告，metrics 传完整 dict，psych 传 profile_psych 返回的 psych 文本，resources 传 search_resources 返回的 resources 列表，plan 传 plan 列表
- finish: 全部完成

关键规则：
1. 按顺序调用：read_records → compute_metrics → profile_psych → search_resources → make_chart → make_report → finish
2. 每一步的工具返回结果会以 [工具 xxx 返回] 格式出现在对话里，从中提取参数传给下一步
3. metrics 参数需要传完整的 dict（从 compute_metrics 返回结果中复制），path 参数始终传用户给的 CSV 路径
4. 最多 10 步，全部完成时调用 finish"""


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
                    "你还没有交付最终文件。请继续调用下一个工具；"
                    "若所有步骤都已完成，请调用 finish。只回复文字不算完成。"
                )
                continue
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