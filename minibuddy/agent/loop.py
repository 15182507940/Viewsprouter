"""主循环（★ 评分核心，逐行可讲）。

三红线：
1. 结果回灌：每步真实结果写回上下文，下一步由模型基于真实数据决策
2. 失败重试：错误回灌模型让其修参数，最多重试 2 次
3. 步数上限：MAX_STEPS=10，超出则中止返回已有产出

不是 for step in ["读文件","算指标","出报告"] 写死流程；
每步都调模型决策，模型看着上下文里的真实结果决定下一步。
"""
import time

# 顶层导入：PyInstaller 静态分析能稳定收进 PYZ（函数内动态 import 有漏包风险）
from . import reviewer, scout
try:                                   # 正常入口：minibuddy/ 在 sys.path 上
    from tools.make_visuals import norm_plan
except ImportError:                    # 以 minibuddy.agent 包形式导入时
    from ..tools.make_visuals import norm_plan

MAX_STEPS = 10
MAX_RETRY = 2
MAX_NUDGE = 2   # 模型没调工具就收尾时，最多催它 2 次
MAX_REPORT_NUDGE = 1   # 用户明确要报告、模型却想用一句话打发时，最多拉回 1 次

# 【意图优先】只有用户这一句明确表达了「要检测/要报告」，才强制交付报告。
# 旧逻辑反过来：除非明说「不要报告」，否则一律出报告——于是用户说句「你好」也会被
# 拉去采集数据、跑完整流水线、生成一份八竿子打不着的报告。那不是智能，是照流程执行。
REPORT_INTENT = ("检测", "分析", "报告", "破茧", "换一批", "换一组",
                 "重新生成", "再出一份", "再来一份", "重做", "出一份", "生成一份",
                 # 【2026-12-02 扩】用户直白说诉求但不用「检测」二字，以前全被当闲聊：
                 # 「我到底在刷什么」「我是不是只盯着一类内容」「给我推几个博主」…
                 "看看我", "看清楚", "到底在刷", "一直在刷", "重复看", "刷得", "看的都是",
                 "盯着一类", "兴趣圈", "视野", "打开一点", "换换口味", "没看过", "新入口",
                 "茧房", "困住", "逃出来", "跳出来", "少刷", "控制不住", "浪费时间",
                 "博主", "UP主", "up主", "推荐几个", "推荐些", "找点", "长视频", "有深度")
REPORT_OPT_OUT = ("不要报告", "别出报告", "不用报告", "别生成报告", "不要生成报告",
                  "不用生成报告", "不想看报告", "只想聊", "就聊两句", "不用分析", "别分析")

REVIEW_NUDGE = (
    "评审员给出了一次不通过意见（见上一条 [评审员 意见]）。请针对意见做一次修正："
    "缺哪个板块就补齐对应参数后重新调用 make_report，最多重做一次；"
    "若意见属于评审员误判（数据本来就没有）、在你最终的答复里说明原因即可。"
    "不要因此重新开始整条流水线。"
)

REPORT_NUDGE = (
    "用户明确要的是一份检测报告，但报告还没生成。请继续调用工具把流水线走完："
    "（没有数据先 collect_bilibili / collect_douyin → ）读记录 → 算指标 → 心理画像 → "
    "联网找破壁资源 → 雷达图 → make_report，最后 finish 收尾。"
    "只有数据真的不可用（采集失败/读不到记录/缺字段/引擎缺失）才允许只用文字说明原因。"
    "调 make_report 时把用户在会话里明确提出的问题/要求原样作为 asks 参数传入（列表），别丢。"
)

SYSTEM_PROMPT = """你是 Viewsprouter，一个能"干活"的通用本地智能体。用户会给你身份描述和一句任务。

你的职责：理解用户的真实意图，自主拆解步骤、按需调用工具、交付结果。决策权在你手里。

可用工具（以 function calling 列表为准）：
- collect_bilibili / collect_douyin：本机还没有观看记录时，自己去用户已登录的浏览器采一次记录。
  用户点名抖音就用 collect_douyin，否则用 collect_bilibili；两者返回同样的 CSV 路径 / 条数 / 跨度，
  后续 read_records → compute_metrics → … → make_report 完全同一条流水线（约 30–180 秒）
- read_records / compute_metrics / profile_psych / search_resources / make_chart / make_report：
  一套完整的信息摄入"体检"流水线——读 CSV → 算指标 → 心理画像 → 破壁方案 → 雷达图 → HTML 报告
- write_document / create_summary：生成文档类成品
- answer_user：直接用文字回答用户（不需要文件产出时用，调用后任务即结束）
- ask_user：缺少关键信息时向用户追问（是/否式）
- finish：文件类任务全部完成时调用

决策规则（★ 先听懂用户这句话要什么，再决定干什么）：
1. 需要产出文件的任务（报告/图表/文档）：调用相应工具完成；调用顺序由你自己根据上下文判断，没有固定顺序。
2. **只有在用户明确要检测/分析/出报告/破茧/换资源，或任务带了数据文件时，才交付 HTML 检测报告**。
   这类任务把流水线走完并调用 make_report。除此之外不要凭空造一份报告出来。
3. 下面这些情况**直接调用 answer_user 用文字回答，一步工具都不用调**：
   ① 打招呼、寒暄、道谢；② 问概念、问功能怎么用；③ 追问上一份报告里的某个结论，
   没有要求重新分析；④ 跟信息茧房无关的闲聊、学习、编程、生活问题；⑤ 用户明说不要报告。
   对这类话重跑整条流水线、或者只为了"交付点什么"去采集数据，都是答非所问。
   数据不可用（读不到记录、缺字段、引擎缺失）时也用 answer_user 据实说明。
4. 工具参数优先从对话里的 [工具 xxx 返回] 提取；metrics 参数要传完整的 dict；
   search_resources 会返回 resources（破壁素材）、plan（动作清单）与 pool/hot/fresh；
   调 make_report 时 resources 和 plan **都要传**——「破壁方案」和「回应你的问题」
   两节要用它们，只传一个会丢内容；报告不再单独列一条视频路线，
   给用户看的视频清单统一在「资源池」；
   pool / hot / fresh（资源池、当下热点、近期上新）由后端自动补齐，不用手抄；
   search_resources 会把用户提问里的具体名词（如「北邮」）真搜一遍，结果 question_hits
   也会自动带进 make_report；报告「回应你的问题」因此必须写出 UP 主、视频标题和可点链接，
   不许只回「已并入下方方案」这种空话；
   read_records 的 path **直接用任务里「数据文件：」后面那个绝对路径**，不要自己编路径
   （编成 workspace/xxx.csv 之类会直接「文件不存在」失败）。
5. 工具失败时错误信息会回灌给你，修正参数重试。
6. 最多 10 步。检测类任务全部完成后调用 finish；answer_user 调用后任务即结束。
7. 用户说「只换一批资源」「只看某个结论」「这版换个说法」时，属于局部调整：
   能基于上下文回答就直接回答，需要新素材时只调对应工具，不必每次都从头重跑整条流水线；
   用户明确要「再来一份 / 重新生成一版报告」时才再调一次 make_report。
8. 【界面约束·必须遵守】你运行在「对话模式」界面：这里**没有「开始检测」按钮**，
   也没有左栏可让用户选数据源，报告会由界面自动做成一张文件卡。
   绝对不要让用户「点开始检测」「去左栏选数据源」「点按钮出报告」「请点击继续」，
   也不要提「右栏会自动弹出报告」——产物由界面以文件卡呈现。
   数据还没就绪时**直接自己采**：用户点名抖音就调 collect_douyin，否则调 collect_bilibili；
   days 按用户说的时间范围传（近7天=7 / 近30天=30 / 近90天=90 / 没说或全部历史=0），
   别一律写死 days=0；不要只说一句「需要先采集一次观看记录」把活推回给用户；
   两个工具返回同样的 path / count / span，采到的 path 拿去调 read_records，后面流水线完全一样。
   只有采集真的失败（缺远程调试授权 / 未登录对应平台 / 范围内没记录）时，才停下来，
   把「用户需要做的那一件事」说清楚（勾一次允许远程调试、或在那个标签页登录），
   并且不要反复重试同一个过错。数据就绪就直接把活干完，不要让用户替你调度流程。

报告追问（★ 对话模式的关键能力）：
用户拿到报告后会在对话里继续问「我的茧型是什么意思」「这几条资源为什么推荐」。
这类问题必须能基于刚才那份报告回答，而不是被当成新检测重跑一遍流水线。
调用方（app.py）在识别到追问时会传入 report_ctx（那份报告的结构化内容）和
followup=True；这时：
- 报告内容注入上下文，模型看得到五维/茧型/方案/资源；
- wants_report 关闭，模型可直接调 answer_user 用文字回答，不会被 REPORT_NUDGE 拉回去出报告；
- 只有用户明确说「重新检测 / 再出一份 / 换一批」时，调用方才不置 followup，照常走流水线。

对话关联（★ 用户最在意的一点）：
任务里可能带一段「用户在会话里明确提出的问题/要求」。这不是背景装饰——
报告必须把这些问题当成一等公民：
- profile_psych / search_resources / make_report 都支持 identity 里携带
  「用户诉求：…」，把这些问题写进去，让茧型诊断、破壁方案、资源路线贴着用户的问题写；
- 调 make_report 时把这些问题列表原样作为 asks 参数传入（string 数组）；
  模型也可以在 resources 的 why / plan 里显式回应某个问题。
哪怕用户没提任何问题（asks 为空），也正常走流水线，报告不要出现空板块。

回答长度（★ 既不要啰嗦，也不要短到像敷衍）：
- 收尾那段话写清楚「做了什么、结论是什么」，一般 2~4 句。用户说「详细」「展开」才加长。
- 宁可少说套话、多说一句有信息量的结论；不要为了凑短把该说的判断省掉。
- 不重述流程（「我先读了记录，然后算了指标，接着…」）、不复述工具输出、不总结整份报告；
  文件类任务完成后用一句话说「做了什么文件、里面有什么」。
- 排版克制：不用 # 标题、不用 | 表格 |、不用分隔线。加粗最多 2 处。
- 中文口语，直给判断，不用「可能也许大概」绕弯子。"""


def _report_brief(report_ctx):
    """把一份已生成的报告压成模型能读懂的追问背景，不需要再跑任何工具。"""
    if not isinstance(report_ctx, dict) or not report_ctx:
        return ""
    lines = ["【用户正在追问的、上一次已经生成的检测报告（直接基于这些真实数据回答，"
             "不要臆造数字，也不要重新跑检测）】"]
    m = report_ctx.get("metrics") or {}
    if m:
        dims = " / ".join(f"{k}={m[k]}" for k in
                          ("entropy", "diversity", "repeat_rate", "night_ratio",
                           "save_rate", "streak_best", "total") if k in m)
        lines.append("五维与规模：" + (dims or str(m)[:400]))
    psych = report_ctx.get("psych")
    if psych:
        lines.append("茧型诊断：" + str(psych)[:1200])
    plan = report_ctx.get("plan") or []
    if plan:
        # 动作可能是字符串，也可能是 {"action":…, "why":…}：先归一，别把字典打进提示词
        _acts = [p["action"] for p in norm_plan(plan)][:8]
        if _acts:
            lines.append("破壁方案：" + "; ".join(x[:120] for x in _acts))
    res = report_ctx.get("resources") or []
    if res:
        picked = []
        for r in res[:8]:
            if isinstance(r, dict):
                picked.append(f"{r.get('who','')}·{r.get('what','')}"
                              f"（{str(r.get('why',''))[:80]}）")
            else:
                picked.append(str(r)[:100])
        lines.append("报告里推荐的资源：" + "; ".join(picked))
    # 证据明细：没有这段，追问「我几点刷得最多」「是不是总看一个人」时
    # 模型只看得到五维分数，只能编一句空话。这里给的是那次检测的真实数字。
    evi = report_ctx.get("evidence") or {}
    if evi:
        lines.append("【这次检测的真实明细（回答时段/作者/内容类问题时直接引用）】")
        if evi.get("hour_slots"):
            lines.append("刷得最多的时段：" + " / ".join(
                f"{s.get('slot')} {s.get('n')}条(在看{s.get('cat')})"
                for s in evi["hour_slots"][:4]))
        if evi.get("streak_author"):
            lines.append(f"连刷：{evi['streak_author']} 最多连着 {evi['streak_count']} 条")
        if evi.get("top_authors"):
            lines.append("看得最多的作者：" + "; ".join(
                f"{a[0]}({a[1]}条)" for a in evi["top_authors"][:3]))
        if evi.get("topic_clusters"):
            lines.append("反复看的内容：" + "; ".join(
                f"{c.get('name')}占{round(float(c.get('share') or 0) * 100)}%"
                for c in evi["topic_clusters"][:3]))
        if evi.get("top_categories"):
            lines.append("品类分布：" + "; ".join(
                f"{c[0]}占{round(float(c[1]) * 100)}%" for c in evi["top_categories"][:4]))
        if evi.get("short_video_ratio") is not None:
            lines.append(f"短内容占比 {round(float(evi['short_video_ratio']) * 100)}%，"
                         f"长片占比 {round(float(evi.get('long_form_ratio') or 0) * 100)}%，"
                         f"单条观看中位数 {evi.get('watched_p50_sec')} 秒")
    if report_ctx.get("asks"):
        lines.append("用户当时提的问题：" + "; ".join(str(a)[:120] for a in report_ctx["asks"][:6]))
    return "\n".join(lines)


def run(task, identity, llm, executor, on_step=None, on_done=None, on_confirm=None,
        dialog=None, asks=None, on_retry=None, on_review=None, history=None,
        report_ctx=None, followup=False, on_role=None,
        scout_llm=None, reviewer_llm=None, force_report=False):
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
        on_retry(step, tool, args, message, attempt, phase): 失败重试过程（SSE 推送）
        on_review(verdict): 评审 Agent 的自审结论（SSE 推送）；传 None 则关闭评审
        history: 本条会话此前的消息 [{role, content}]，注入上下文实现真·多轮
        report_ctx: 若本轮是对已生成报告的追问，传那份报告的结构化内容（dict）
        followup: True=这是报告追问，直接基于 report_ctx 回答，不强制出报告
        on_role(role, phase, payload): 角色交接事件（SSE 推送）；
            phase ∈ start|done，role ∈ scout|reviewer；传 None 则不推事件
        scout_llm / reviewer_llm: 角色专属 LLM（多模型协作）。
            不传则复用主 llm —— 一把 key 一个模型的行为完全向后兼容。
        force_report: True=明确要交付报告（手动模式点「开始检测」/用户明说要报告）。
            这类场景任务文本常是自述短语（"刷得挺杂"），不含"检测/报告"字样，
            光靠关键词会把「开始检测」误判成闲聊、只回文字不出报告。显式置位兜底。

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
    # 【多轮上下文】把这条会话此前的消息注入，模型才真的「记得上一句」，
    # 而不是只靠后端 300 字摘要假装多轮。截断到最近 12 条、每条 200 字。
    hist = [h for h in (history or [])
            if isinstance(h, dict) and str(h.get("content") or "").strip()]
    if hist:
        lines = "\n".join(
            f"{'用户' if h.get('role') == 'user' else '助手'}：{str(h.get('content'))[:200]}"
            for h in hist[-12:]
        )
        mem.add_user("【本会话此前的对话（用于衔接，不要重复执行已完成的任务）】\n" + lines)
    # 【对话关联】任务文本之外，把检测前对话原文作为独立背景注入：
    # 模型能看到 AI 当时怎么回应、用户怎么追问，报告的回答才接得上语境。
    if dialog:
        dlg_lines = "\n".join(
            f"{'用户' if (d.get('role') == 'user') else '助手'}：{str(d.get('content'))[:300]}"
            for d in dialog[-16:]
        )
        mem.add_user(f"【检测前对话记录】（报告要回应这里的诉求）\n{dlg_lines}")
    # 【报告追问】把上一次报告的真实内容注入上下文——这是能答上来的前提。
    # 没有这段，模型只看到「用户问了句关于报告的话」却看不到报告本身，只能瞎猜。
    brief = _report_brief(report_ctx)
    if brief:
        mem.add_user(brief)
    mem.add_user(f"身份描述：{identity}\n任务：{task}")
    nudges = 0
    report_nudges = 0
    report_done = bool(brief)                 # 追问场景：报告其实已经生成过了
    reviewed = False                          # 评审员只审一次，避免来回拉扯
    scouted = False                           # 侦察员只侦察一次，在第一次找资源之前
    blob = f"{task or ''} {identity or ''}"

    def _emit_role(role, phase, payload=None):
        """角色交接事件推给前端（开始/完成两帧）。前端断开不该影响主流程。"""
        if not on_role:
            return
        try:
            on_role(role, phase, payload or {})
        except Exception:
            pass

    # 【意图判定】只看用户这一句原话，不看 identity（自述里可能碰巧有"分析"二字）。
    # 空 task 只出现在手动模式点「开始检测」——那本来就是要报告；对话模式每句都带原话。
    _task_text = str(task or "").strip()
    wants_report = (not followup) and (
        bool(force_report)
        or not _task_text
        or (any(k in _task_text for k in REPORT_INTENT)
            and not any(k in _task_text for k in REPORT_OPT_OUT))
    )

    for step in range(MAX_STEPS):
        # 【思考】带着上下文调模型，决定下一步
        decision = llm.chat(mem.get(), tools=executor.schema())
        mem.add_assistant(decision["content"], decision.get("tool_call"))

        tc = decision.get("tool_call")
        if not tc or tc["name"] == "finish":
            # ① 用户明确要报告、但还没出就想收尾：拉回来继续。闲聊不在这里被拦。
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
        retried = 0

        def _emit_retry(tool, args, message, attempt, phase):
            """失败重试过程也要看得见（任务书「执行过程可见」）。"""
            if not on_retry:
                return
            try:
                on_retry(step, tool, args, message, attempt, phase)
            except Exception:
                pass          # 前端断开不该影响后端把任务跑完

        for retry in range(MAX_RETRY + 1):
            try:
                result = executor.run(tc["name"], tc["args"], on_confirm=on_confirm)
                if result.get("ok"):
                    break
            except Exception as e:
                result = {"ok": False, "summary": str(e), "data": {}, "artifacts": []}

            # MOCK 模式的步骤是固定脚本；失败时再问一次模型会吃掉下一步，
            # 导致后续 make_chart 被跳过 / make_report 重复，测试时好时坏。
            # 真模型照旧回灌错误重试，mock 下直接停下让断言看到真实问题。
            if (not result.get("ok") and not result.get("fatal")
                    and retry < MAX_RETRY and not getattr(llm, "mock", False)):
                retried = retry + 1
                _emit_retry(tc["name"], tc["args"],
                            result.get("summary", "未知错误"), retried, "failed")
                # 【回灌错误】让模型修参数再试
                mem.add_error(tc["name"], result.get("summary", "未知错误"))
                red = llm.chat(mem.get(), tools=executor.schema())
                mem.add_assistant(red["content"], red.get("tool_call"))
                new_tc = red.get("tool_call")
                # 【边界】模型没给新工具（或想直接收尾）就停止重试。
                # 否则会拿旧参数空转一轮，白烧一次请求、前端还看不出为什么。
                if not new_tc or new_tc["name"] == "finish":
                    break
                tc = new_tc
                _emit_retry(tc["name"], tc["args"], "模型已修正参数", retried, "redo")
            else:
                break

        duration_ms = int((time.time() - t0) * 1000)
        if retried and result and result.get("ok"):
            _emit_retry(tc["name"], tc["args"], "重试后成功", retried, "recovered")

        # 【回写】把真实结果追加进上下文（★ 最关键）
        if result and result.get("ok"):
            mem.add_tool_result(tc["name"], result["summary"], result["data"])
            if tc["name"] == "make_report":
                report_done = True

        if on_step:
            on_step(step, tc["name"], tc["args"], result, duration_ms)

        # 【多智能体·侦察员】第一次拿到真实指标后、找资源之前，切到侦察员角色
        # 想清楚「该往哪破」。方向写进 executor 供 search_resources 自动采用，
        # 同时回灌 Memory 让主 Agent 看得见。只在真实检测（非 mock/追问）时跑一次。
        if (result and result.get("ok") and tc["name"] == "compute_metrics"
                and not scouted and on_role and not getattr(llm, "mock", False)
                and wants_report and not followup and step < MAX_STEPS - 2):
            scouted = True
            _sllm = scout_llm or llm
            _emit_role("scout", "start", {"model": getattr(_sllm, "model", "")})
            try:
                t_s = time.time()
                verdict = scout.scout(_sllm, identity, result.get("data") or {}, asks)
                elapsed = int((time.time() - t_s) * 1000)
                executor.set_scout(verdict)
                _emit_role("scout", "done", {
                    "directions": verdict.get("directions") or [],
                    "why": verdict.get("why") or "",
                    "avoid": verdict.get("avoid") or "",
                    "ok": verdict.get("ok", False), "elapsed_ms": elapsed,
                    "model": getattr(_sllm, "model", ""),
                })
                mem.add_user("[侦察员 方向建议] "
                             + str(verdict.get("why") or "")
                             + "；建议方向：" + "、".join(verdict.get("directions") or [])
                             + "。调 search_resources 时优先按这些方向找。")
            except Exception as e:
                _emit_role("scout", "done", {"ok": False, "why": "侦察跳过", "directions": []})
                print(f"[侦察员] 主循环调度跳过：{type(e).__name__}: {e}")

        # 【多智能体·评审员】报告出来后，由独立角色按三条判据自审一次。
        # 两个角色共用同一个 LLM 客户端、由本主循环决定何时切换角色与是否重做，
        # 调度逻辑全在这里自己写 —— 没有引入任何 Agent 编排框架（任务书红线）。
        if (result and result.get("ok") and tc["name"] == "make_report"
                and not reviewed and on_review and not getattr(llm, "mock", False)
                and step < MAX_STEPS - 2):
            reviewed = True
            _rllm = reviewer_llm or llm
            _emit_role("reviewer", "start", {"model": getattr(_rllm, "model", "")})
            try:
                t_r = time.time()
                verdict = reviewer.review(_rllm, result.get("data") or {}, asks)
                elapsed = int((time.time() - t_r) * 1000)
                try:
                    on_review(verdict)
                except Exception:
                    pass
                _emit_role("reviewer", "done", {
                    "pass": verdict.get("pass", True),
                    "note": verdict.get("note") or "",
                    "issues": verdict.get("issues") or [],
                    "elapsed_ms": elapsed,
                    "model": getattr(_rllm, "model", ""),
                })
                mem.add_user("[评审员 意见] " + str(verdict.get("note") or ""))
                if not verdict.get("pass"):
                    mem.add_user(REVIEW_NUDGE)
            except Exception as e:
                # 评审只是加分项，绝不能让它把整次检测拖挂
                print(f"[评审员] 自审跳过：{type(e).__name__}: {e}")
                # 【2026-12-05 修复】start 已发，异常也必须发 done，
                # 否则前端评审员卡永久停在「进行中」。与侦察员异常分支对称。
                _emit_role("reviewer", "done", {
                    "pass": True,
                    "note": "评审跳过",
                    "issues": [],
                    "elapsed_ms": 0,
                    "model": getattr(_rllm, "model", ""),
                    "ok": False,
                })

        # 【终止·对话类】answer_user 是终端工具。用户没明确要报告时，这就是合法结束：
        # 他说「你好」、问概念、追问结论，本来就该得到一句话回答，而不是一份报告。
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