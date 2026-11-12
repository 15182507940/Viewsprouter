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
MAX_REPORT_NUDGE = 2   # 「没出报告就想结束」最多拉回来 2 次

# 用户明确表示不要报告时，才允许只用文字结束。除此之外一律默认出报告。
REPORT_OPT_OUT = ("不要报告", "别出报告", "不用报告", "别生成报告", "不要生成报告",
                  "不用生成报告", "不想看报告", "只想聊", "就聊两句", "不用分析", "别分析")

REPORT_NUDGE = (
    "本产品的默认交付物是一份 HTML 检测报告，用户并没有明确说不要报告。"
    "你刚才的答复可以保留，但任务不能就这么结束：请继续调用下一个工具，"
    "按「读记录 → 算指标 → 心理画像 → 联网找破壁资源 → 雷达图 → make_report」把流水线走完，"
    "最后用 finish 收尾。只有数据真的不可用（读不到记录/缺字段/引擎缺失）才允许只用文字回答。"
    "注意：报告里必须有「回应你的问题」内容——调 make_report 时把任务文本里"
    "「检测前用户明确提出的问题/要求」原样作为 asks 参数传入（列表），别丢。"
)

SYSTEM_PROMPT = """你是 Viewsprouter，一个能"干活"的通用本地智能体。用户会给你身份描述和一句任务。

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
2. **本产品的默认交付物是一份 HTML 检测报告**。除非用户在任务或身份描述里明确说了
   「不要报告 / 别生成报告 / 只想聊两句 / 不用分析」，否则必须把流水线走完并调用 make_report：
   哪怕用户只说了句「你好」「随便看看」，也要先读数据、算指标、出报告。
   闲聊几句可以放在答复里，但**不能代替报告**。
3. 只有下面两种情况才允许只用 answer_user 结束、不出报告：
   ① 用户明确说过不要报告；② 数据不可用（读不到记录、缺字段、引擎缺失）。
4. 工具参数优先从对话里的 [工具 xxx 返回] 提取；metrics 参数要传完整的 dict；
   search_resources 会同时返回 resources（5 站路线）和 pool（按领域分组的资源池），
   调 make_report 时**两个都要传**——只传 resources 报告会少掉「还有这些领域」那一节；
   pool / hot / fresh（资源池、当下热点、近期上新）由后端自动补齐，不用手抄；
   read_records 的 path **直接用任务里「数据文件：」后面那个绝对路径**，不要自己编路径
   （编成 workspace/xxx.csv 之类会直接「文件不存在」失败）。
5. 工具失败时错误信息会回灌给你，修正参数重试。
6. 最多 10 步。检测类任务全部完成后调用 finish；answer_user 调用后任务即结束。

对话关联（★ 用户最在意的一点）：
任务里可能带一段「检测前用户明确提出的问题/要求」。这不是背景装饰——
报告必须把这些问题当成一等公民：
- profile_psych / search_resources / make_report 都支持 identity 里携带
  「用户诉求：…」，把这些问题写进去，让茧型诊断、破壁方案、资源路线贴着用户的问题写；
- 调 make_report 时把这些问题列表原样作为 asks 参数传入（string 数组）；
  模型也可以在 resources 的 why / plan 里显式回应某个问题。
哪怕用户没提任何问题（asks 为空），也正常走流水线，报告不要出现空板块。"""


def run(task, identity, llm, executor, on_step=None, on_done=None, on_confirm=None,
        dialog=None, asks=None):
    """主循环。

    参数：
        task: 用户一句话任务
        identity: 用户身份描述
        llm: LLM 实例
        executor: Executor 实例（持有工具）
        on_step(step_idx, tool_name, args, result, duration_ms): 每步回调（SSE 推送）
        on_done(summary, steps): 完成回调
        on_confirm(msg) -> bool: 危险操作确认回调
        dialog: 检测前完整对话往返 [{role, content}]（可空）
        asks: 从对话里抽出的用户问题/要求清单（list[str]，可空）

    返回：{ok, summary, steps, context}
    """
    from .memory import Memory

    dialog = [d for d in (dialog or [])
              if isinstance(d, dict) and str(d.get("content") or "").strip()]
    asks = [str(a).strip() for a in (asks or []) if str(a).strip()]

    # 【对话关联兜底】把本次对话上下文交给执行器：模型调 make_report 时几乎
    # 不会主动传 dialog/asks，executor 会用这里的值补齐参数。
    try:
        executor.set_live_context(dialog=dialog, asks=asks)
    except Exception:
        pass

    mem = Memory()
    mem.add_system(SYSTEM_PROMPT)
    # 【对话关联】任务文本之外，把检测前对话原文作为独立背景注入：
    # 模型能看到 AI 当时怎么回应、用户怎么追问，报告的回答才接得上语境。
    if dialog:
        dlg_lines = "\n".join(
            f"{'用户' if (d.get('role') == 'user') else '助手'}：{str(d.get('content'))[:300]}"
            for d in dialog[-16:]
        )
        mem.add_user(f"【检测前对话记录】（报告要回应这里的诉求）\n{dlg_lines}")
    mem.add_user(f"身份描述：{identity}\n任务：{task}")
    nudges = 0
    report_nudges = 0
    report_done = False                       # make_report 成功过没有
    blob = f"{task or ''} {identity or ''}"
    wants_report = not any(k in blob for k in REPORT_OPT_OUT)

    for step in range(MAX_STEPS):
        # 【思考】带着上下文调模型，决定下一步
        decision = llm.chat(mem.get(), tools=executor.schema())
        mem.add_assistant(decision["content"], decision.get("tool_call"))

        tc = decision.get("tool_call")
        if not tc or tc["name"] == "finish":
            # ① 还没出报告就想收尾：拉回来继续（默认必须交付报告）
            if wants_report and not report_done and report_nudges < MAX_REPORT_NUDGE \
                    and step < MAX_STEPS - 2:
                report_nudges += 1
                mem.add_user(REPORT_NUDGE)
                continue
            # ② 模型没调工具就想收尾：先催一次，避免「只回一段文字、报告没生成」被当成完成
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
            if tc["name"] == "make_report":
                report_done = True

        if on_step:
            on_step(step, tc["name"], tc["args"], result, duration_ms)

        # 【终止·对话类】answer_user 是终端工具 —— 但「还没出报告」时不许直接结束，
        # 否则用户说句「你好」就被判定成「不需要报告」，右边一份报告都没有。
        if tc["name"] == "answer_user" and result and result.get("ok"):
            if wants_report and not report_done and report_nudges < MAX_REPORT_NUDGE \
                    and step < MAX_STEPS - 2:
                report_nudges += 1
                mem.add_user(REPORT_NUDGE)
                continue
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