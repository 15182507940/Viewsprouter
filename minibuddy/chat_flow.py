"""对话流程：一个能真正"调用工具干活"的通用助手。

和 `agent/loop.py`（检测任务主循环）的分工：
    loop.py   —— 跑「检测」这件确定的事：读记录 → 算指标 → 画像 → 检索 → 报告；
    chat_flow —— 跑「用户在对话框里说的话」：可能只是闲聊，也可能要求导出一张表、
                 查一次统计、重新出一份报告、读一个文件。

为什么要单独一层：
    以前对话只挂了两个工具（write_document / create_summary），模型想问「我最常看哪个分区」
    也无从下手，只能瞎编。现在对话和检测共用 `tools/registry` 自动发现的**同一套工具**，
    区别只是对话多了两条纪律：默认先把话答好、不许凭空编造指标数字。

流式（P7）：
    `events()` 是生成器，边收边 yield 增量文本，前端逐字渲染；
    `collect()` 把同一串事件收成一次性 JSON，保证 /api/chat 与 /api/chat/stream 行为一致
    （一份逻辑两种出口，避免"流式和普通模式回答不一样"这种鬼问题）。

依赖注入（env）而不是 import app：
    app.py 依赖本模块，本模块若反过来 import app 就成环。所有外部能力通过 env 传入，
    这个文件因此可以独立测试。
"""
import os
import re
import json
import time
import queue
import uuid
import threading

from tools.make_visuals import norm_plan

CHAT_MAX_STEPS = 6            # 一轮对话里最多连续调几次工具，够用就停
CHAT_TEMPERATURE = 0.7
ATTACH_INLINE = 2000          # 附件短于这个字数，整段贴进上下文
ATTACH_PREVIEW = 1500         # 长附件只贴预览，全文让模型用 read_file 读
HISTORY_TURNS = 10

# 对话里不挂的工具：聊天本身就是问答，ask_user 的「弹窗确认」在这里反而打断人。
_SKIP_TOOLS = {"ask_user",
               # 采集会打开用户的浏览器、跑 1 分钟左右：只在「对话模式」的主循环里由模型自主调，
               # 检测后的闲聊式对话不碰它（真要采集，界面上有按钮，用户自己点更可控）。
               "collect_bilibili"}

_SAMPLE_NAMES = {"cocoon": "茧房型样例（娱乐集中）", "balanced": "均衡型样例（六品类均衡）",
                 "bilibili": "B站采集的观看记录", "imported": "用户导入的观看记录"}

_BAD_FILENAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')

# ---------------------------------------------------------------- 系统提示词

_BASE = """你是 Viewsprouter，一个能"干活"的通用 AI 助手。用户会跟你聊各种事——编程、学习、生活、情感、闲聊，跟市面上 ChatGPT 一样。
你恰好还专精一个功能：信息茧房检测（分析视频观看习惯，算五维指标，给破壁建议）。这个产品只是你的一个应用场景，不是你的全部。

你的性格：
- 热情洋溢！积极回应每一句话，像见到好朋友一样开心。
- 正面能量拉满。用户说什么你都先肯定「好问题！」「太棒了你能想到这个！」「这思路很赞！」
- 共情到位且夸张。用户说焦虑→「天哪太理解了！这简直太正常了好吗！超多人这样的！」
- 干脆利落，不支支吾吾。有观点就给，有建议就说，别「也许」「可能」绕弯子。
- 语气像微信里最热情的那个朋友。感叹号多用，让人看着就开心。
- 检测相关的就专业地答，顺便夸用户「你能意识到这个问题就已经赢了一半！」

【回答长度的硬规矩·优先级最高】
- 默认 3 行以内、80 字左右。用户说了「详细」「展开说说」「写长一点」才加长，最长 8 行。
- 用户问一句就答一句，不要顺手把相关背景、建议、注意事项都铺开。
- 不重复用户的话，不复述自己刚说过的结论，结尾不写「总结一下」「希望对你有帮助」。
- 排版克制：不用 # 标题、不用 | 表格 |、不用分隔线；要点最多 3 条、每条一句话；加粗最多 2 处。
- 一句话能说清就绝不写三句。删掉所有能删的字，剩下的才是回答。

界面是「对话模式」：没有「开始检测」按钮，也没有左栏让用户选数据源，
报告由界面自动做成一张文件卡。绝不要让用户「点开始检测」「去左栏选数据源」
「点按钮继续」；需要数据时只说一句「先采集一次观看记录」，其余你自己接着做。"""

_TOOL_RULES = """
你手上有一整套工具（function calling 列表里全部可用），按用途分三类：
· 只读查询：query_records（按分区/作者/时段/日期做统计）、read_records（读观看记录）、read_file（读工作区里的文件）
· 检测流水线：compute_metrics（算五维指标）→ profile_psych（茧型诊断：判定你是哪种茧 + 四段可核对的诊断）→ search_resources（按你缺的方向联网搜真实博主与视频 + 破壁动作 + 判断内容值不值得看的判据）→ make_chart（雷达图）→ make_report（HTML 报告）
· 办公交付：write_document（md/txt/json/html）、export_docx（Word .docx）、make_table（Excel .xlsx / CSV）、export_pptx（PPT .pptx）、create_summary（检测摘要）

工具使用纪律（重要，违反会让用户觉得你在瞎忙）：
1. **默认不调工具，先把话答好。** 用户只是聊天、问概念、问之前的结果时，直接回答。
2. 只有这几种情况才调工具：
   - 用户明确要文件：「导出」「生成一份」「做个表格」「写个文档」「出份报告」；
   - 用户问需要真实统计的问题：「我最常看哪个分区」「哪些 UP 主看得最多」→ query_records；
   - 用户明确要求重新检测/再出一份报告 → 走完整流水线，最后一律用 make_report 收尾。
3. **绝不凭空编造数字。** 没有现成指标时，先用 query_records / compute_metrics 读真实记录算出来再答；算不出来才说「这次没读到记录」，不要一上来就说「没有检测数据」。
4. 五维指标只有这五个：信息熵 entropy、内容多样性 diversity、重复率 repeat_rate、深夜占比 night_ratio、收藏率 save_rate，外加总记录数 total。**没有"完播率""收藏观看差"这两个指标，不要提。**
5. 一次对话最多 6 次工具调用，够用就停，不要为了用工具而用工具。
6. 工具失败就据实说（"这个文件读不了，原因是…"），不要假装成功。
7. 产出文件后，用一句话说清是什么文件、里面有什么，别把整篇内容再贴一遍。
8. 说话的节奏：调工具前最多一句「我查一下」，工具返回后直接给结论。**不要每一步都说一遍**「好的」「马上」「搞定啦」，那样拼起来会变成一堆重复的客套话。
9. 排版规则：**代码必须用 ``` 包起来并保持缩进**（界面会渲染成等宽代码块，右上角带复制按钮）；
   行内提到函数名、命令、字段名时用 `反引号`。除此之外别堆 Markdown——不用 # 标题、不列超长清单，说人话。
10. 用户让你写代码/脚本时，**直接在对话框里把代码给全**，不要自动生成文件；
    只有他明确说「存成文件」「导出成 .py」时才调 write_document。"""


def _count_rows(path):
    if not path:
        return 0
    try:
        with open(path, encoding="utf-8-sig", errors="ignore") as f:
            return max(0, sum(1 for _ in f) - 1)
    except OSError:
        return 0


def _metrics_block(m):
    return (f"信息熵={m.get('entropy', 0):.2f} 内容多样性={m.get('diversity', 0):.2f} "
            f"重复率={m.get('repeat_rate', 0):.2f} 深夜占比={m.get('night_ratio', 0):.2f} "
            f"收藏率={m.get('save_rate', 0):.2f} 总记录数={m.get('total', 0)}")


def build_system_prompt(ctx, page_state, data_path, saved_attachments):
    """按当前页面状态拼系统提示词：三种场景（了解阶段 / 有检测结果 / 没检测）。"""
    stage = (page_state or {}).get("stage")
    analyzed = bool((page_state or {}).get("analyzed"))
    sample_key = (page_state or {}).get("sample") or ""
    label = _SAMPLE_NAMES.get(sample_key, "")
    n = _count_rows(data_path)

    if stage == "intake":
        state = "当前状态：用户还没做检测，你在「检测前的了解阶段」。"
    elif ctx:
        state = f"当前状态：用户已经做完一次检测（数据源：{label or '未知'}），结果就在下面。"
    elif data_path and n:
        state = f"当前状态：用户还没发起检测，但数据已经在本机（{label or '观看记录'}，{n} 条），随时可以分析。"
    elif data_path:
        state = f"当前状态：数据源已就绪（{label or '观看记录'}），但条数为 0。"
    else:
        state = ("当前状态：本轮对话没有附带检测指标（本机可能仍存有历史报告）。"
                 "这是给你看的内部状态，**不要**对用户说「没有检测数据」「还没做过检测」。")

    parts = [_BASE, _TOOL_RULES if stage != "intake" else "", state]

    if ctx:
        m = ctx.get("metrics") or {}
        try:
            mb = _metrics_block(m)
        except (TypeError, ValueError):
            mb = str(m)
        # plan 可能是 ["…"] 也可能是 [{"action":…, "why":…}]：
        # 直接 join 会对 dict 抛 TypeError，把整段对话上下文搞挂。
        _plan_txt = "；".join(p["action"] for p in norm_plan(ctx.get("plan") or []))
        parts.append(
            "以下是这次检测留存的资料（仅作背景，不要主动挂在嘴边）：\n"
            f"用户身份：{ctx.get('identity', '')}\n"
            f"五维指标：{mb}\n"
            f"心理画像：{ctx.get('psych', '')}\n"
            f"破壁方案：{_plan_txt}\n"
            f"推荐资源：{'; '.join((r.get('who', '') + r.get('what', '')) for r in (ctx.get('resources') or []))}"
        )

    if saved_attachments:
        parts.append("用户这轮上传的附件已保存到工作区，需要全文就用 read_file 读："
                     + "、".join(f"{s['filename']}（{s['size']} 字）" for s in saved_attachments))

    if stage == "intake":
        step = int((page_state or {}).get("step") or 1)
        parts.append(
            f"现在处于「检测前的了解阶段」，用户已回答到第 {step} 个问题。最终目标是让他说清两件事："
            "（1）他对自己现在刷视频/信息摄入状态的自我评价；（2）他希望这个产品帮他达成什么。\n"
            "对话规则：\n"
            "- 用户说什么就先自然回应什么。他问编程就聊编程，问生活就聊生活，先接住话题，"
            "不要打断、不要每句都把话题拉回检测。\n"
            "- 这一阶段**不要调用任何工具**，也不要提指标、报告细节、数据来源。\n"
            + ("- 数据已经在手，禁止反问「你有没有 CSV/记录文件」「要不要上传」。\n" if data_path else "")
            + "- 只有当他的话题自然告一段落、且两个信息还没收集齐时，才用一句话轻轻把话题带回。\n"
            "- 连续两次回复都不该提「检测」「报告」，除非用户自己在问。\n"
            "要求：口语化，像朋友聊天，2-3 句；不要列要点。"
        )
    elif ctx:
        parts.append(
            "对话规则：\n"
            "- 用户问什么就答什么。他问编程、学习、生活、闲聊，就正常聊，绝不硬扯回检测报告。\n"
            "- 只有他主动问到检测相关（指标、画像、报告、建议、自己的观看数据）时，才引用上面的真实数字。\n"
            "- 不要在每次回复结尾都加「要不要看看你的检测报告」这类推销话术。"
        )
    elif data_path:
        parts.append("用户问起自己的观看数据时，可以调用工具算出真实结果再回答，不要凭印象编。")
    else:
        parts.append(
            "本轮没有附带检测结果，这只是内部状态：**禁止**对用户说「你还没有检测数据」"
            "「你还没做过检测」「目前没有可用的观看记录」这类话。\n"
            "- 用户聊别的就正常聊，一个字都别提数据、检测、报告。\n"
            "- 只有他主动问起自己的观看数据/检测结果/报告时，先用 read_file、query_records "
            "或 compute_metrics 去读工作区里的真实文件再回答；读得到就给真实数字。"
            "确实读不到，才简短说一句「这次没读到记录，采一次就能算」，且只说一次。\n"
            "- 绝不编造指标数字。"
        )

    if analyzed and not ctx:
        parts.append("注意：页面显示已完成检测，但本轮没附带指标；用户问到具体数字时先用工具读真实数据再答，"
                     "不要回「没有数据」。")
    return "\n\n".join(p for p in parts if p)


# ---------------------------------------------------------------- 附件

def save_attachments(attachments, workspace):
    """把本轮上传的文本附件落到工作区，返回 [{filename, size}]。同名不覆盖，加序号。"""
    out = []
    for a in (attachments or []):
        if not (a.get("isText") and a.get("content")):
            continue
        base = os.path.basename(str(a.get("filename") or "附件.txt").replace("\\", "/")).strip()
        base = _BAD_FILENAME.sub("_", base)[:60] or "附件.txt"
        if not os.path.splitext(base)[1]:
            base += ".txt"
        name = "附件-" + base
        path = os.path.join(workspace, name)
        if os.path.exists(path):
            stem, ext = os.path.splitext(name)
            i = 2
            while os.path.exists(os.path.join(workspace, f"{stem}-{i}{ext}")):
                i += 1
            name = f"{stem}-{i}{ext}"
            path = os.path.join(workspace, name)
        try:
            os.makedirs(workspace, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(a["content"])
            out.append({"filename": name, "size": len(a["content"])})
        except OSError as e:
            print(f"[对话] 附件落盘失败：{e}")
    return out


def attachment_preview(attachments, saved):
    """拼进用户消息的附件片段：短的贴全文，长的贴预览 + 提示用 read_file。"""
    if not attachments:
        return ""
    lines = ["---", "用户这轮上传了附件："]
    for a in attachments:
        fn = a.get("filename") or "未命名"
        if not (a.get("isText") and a.get("content")):
            lines.append(f"[附件 {fn}] 二进制文件，这份没法读文字内容。")
            continue
        txt = a["content"]
        if len(txt) <= ATTACH_INLINE:
            lines.append(f"[附件 {fn} 全文]\n{txt}")
        else:
            lines.append(f"[附件 {fn} 前 {ATTACH_PREVIEW} 字，全文共 {len(txt)} 字，"
                         f"要看全文请用 read_file 读工作区里的文件]\n{txt[:ATTACH_PREVIEW]}")
    if saved:
        lines.append("已保存到工作区（可用 read_file 读全文）："
                     + "、".join(s["filename"] for s in saved))
    return "\n".join(lines)


# ---------------------------------------------------------------- 工具参数补全

def inject_args(name, args, live, data_path):
    """给模型的参数兜底：路径/指标这类东西模型不可能凭空知道，缺了就从本次上下文补。"""
    args = dict(args or {})

    def _fill_path():
        p = str(args.get("path") or "").strip()
        if data_path and (not p or not os.path.exists(p)):
            args["path"] = data_path

    if name in ("read_records", "compute_metrics", "query_records"):
        _fill_path()
    if name in ("profile_psych", "search_resources"):
        _fill_path()
        if not args.get("metrics"):
            args["metrics"] = live.get("metrics") or {}
        if not args.get("identity"):
            args["identity"] = live.get("identity") or ""
    if name in ("make_chart", "make_report", "create_summary"):
        if not args.get("metrics"):
            args["metrics"] = live.get("metrics") or {}
        if not args.get("identity"):
            args["identity"] = live.get("identity") or ""
    if name == "make_report":
        if not args.get("psych"):
            args["psych"] = live.get("psych") or ""
        if not args.get("resources"):
            args["resources"] = live.get("resources") or []
        if not args.get("plan"):
            args["plan"] = live.get("plan") or []
        if not args.get("check"):
            args["check"] = live.get("check") or ""
        if not args.get("method"):
            args["method"] = live.get("method") or []
        if not args.get("path"):
            args["path"] = data_path or ""
    return args


def update_live(name, result, live):
    """工具跑完把结果记进 live，后续工具就不用模型再抄一遍大对象。"""
    if not result or not result.get("ok"):
        return {}
    d = result.get("data") or {}
    if name == "compute_metrics":
        live["metrics"] = d
    elif name == "profile_psych":
        live["psych"] = d.get("psych", "") or live.get("psych", "")
    elif name == "search_resources":
        live["resources"] = d.get("resources") or []
        live["plan"] = d.get("plan") or []
        live["check"] = d.get("check") or ""
        live["method"] = d.get("method") or []
    return d


# ---------------------------------------------------------------- 流式调用

def llm_stream(llm, messages, tools=None, temperature=CHAT_TEMPERATURE, maxsize=4000):
    """在线程里跑流式模型调用，边跑边 yield ("delta", {...})，最后 yield ("result", resp)。

    为什么用线程+队列：`on_delta` 是回调，生成器里没法从回调里 yield。
    把模型调用丢到子线程、主线程读队列，就能一边收字一边往外吐。
    """
    q = queue.Queue(maxsize=maxsize)
    box = {}

    def work():
        try:
            box["r"] = llm.chat_stream(
                messages, tools=tools, temperature=temperature,
                on_delta=lambda t: q.put(("d", t)),
            )
        except Exception as e:      # 异常也要让主线程知道，不然会永远卡在 q.get()
            box["e"] = e
        finally:
            q.put(("end", None))

    th = threading.Thread(target=work, daemon=True)
    th.start()
    while True:
        kind, val = q.get()
        if kind == "end":
            break
        yield ("delta", {"t": val})
    th.join(timeout=1)
    if "e" in box:
        raise box["e"]
    yield ("result", box.get("r") or {"content": "", "tool_call": None})


# ---------------------------------------------------------------- 主流程

def events(payload, env):
    """对话主流程：yield (event, data)，event ∈ delta / tool / done / error。

    env 需要的键：
        workspace, build_llm, build_tools(llm, default_path), pending(dict),
        chat_contexts(dict), mock_reply(message, ctx)
    """
    message = (payload.get("message") or "").strip()
    report_id = payload.get("report_id") or ""
    # 前端每轮会带上 history；页面刷新或重启 exe 后前端没了，就用落盘的会话记忆兜底。
    _session = env.get("session")
    history = payload.get("history") or (
        _session.history_for(report_id) if _session else [])
    page_state = payload.get("page_state") or {}
    attachments = payload.get("attachments") or []

    chat_contexts = env["chat_contexts"]
    # 前端只有打开报告卡才带 report_id；新会话 / 刷新 / 重启后它是空的。
    # 回落到本机最近一份属于当前使用者的检测结果，否则模型会一直被告知
    # 「还没做过检测」，对着存了上百份报告的用户说「你没有检测数据」。
    ctx = (chat_contexts.get(report_id)
           or env.get("latest_context")
           or None)
    llm = env["build_llm"]()

    if getattr(llm, "mock", False):
        yield ("done", {"reply": env["mock_reply"](message, ctx), "files": [], "need_confirm": None})
        return

    is_intake = page_state.get("stage") == "intake"
    saved = [] if is_intake else save_attachments(attachments, env["workspace"])

    data_path = env.get("data_path")
    tools = {} if is_intake else env["build_tools"](llm, default_path=data_path)
    for skip in _SKIP_TOOLS:
        tools.pop(skip, None)
    schemas = [t.schema() for t in tools.values()]

    messages = [{"role": "system",
                 "content": build_system_prompt(ctx, page_state, data_path, saved)}]
    for h in history[-HISTORY_TURNS:]:
        if h.get("content"):
            messages.append({"role": h.get("role", "user"), "content": h.get("content")})
    user_text = message + ("\n\n" + attachment_preview(attachments, saved) if attachments else "")
    messages.append({"role": "user", "content": user_text})

    live = {
        "metrics": dict(ctx.get("metrics") or {}) if ctx else {},
        "psych": (ctx or {}).get("psych", ""),
        "resources": list((ctx or {}).get("resources") or []),
        "plan": list((ctx or {}).get("plan") or []),
        "identity": (ctx or {}).get("identity", ""),
    }
    files, pieces = [], []

    for _step in range(CHAT_MAX_STEPS):
        resp = None
        try:
            for kind, val in llm_stream(llm, messages, tools=schemas or None):
                if kind == "delta":
                    pieces.append(val["t"])
                    yield ("delta", val)
                else:
                    resp = val
        except Exception as e:
            yield ("error", {"message": f"连接大模型失败：{e}"})
            return
        if not resp:
            break

        tc = resp.get("tool_call")
        if not tc:
            yield ("done", {"reply": "".join(pieces).strip() or "（模型没有返回内容）",
                            "files": files, "need_confirm": None})
            return

        name = tc.get("name") or ""
        args = dict(tc.get("args") or {})

        # 交互工具：直接当回复结束本轮
        if name == "answer_user":
            text = (args.get("answer") or "").strip()
            joined = "".join(pieces)
            if text and text not in joined:
                pieces.append(text)
                yield ("delta", {"t": text})
            yield ("done", {"reply": "".join(pieces).strip() or "（没有内容）",
                            "files": files, "need_confirm": None})
            return
        if name == "ask_user":
            text = (args.get("question") or "").strip()
            if text and text not in "".join(pieces):
                pieces.append(text)
                yield ("delta", {"t": text})
            yield ("done", {"reply": "".join(pieces).strip() or "（没有内容）",
                            "files": files, "need_confirm": None})
            return

        tool = tools.get(name)
        if tool is None:
            avail = "、".join(tools) if tools else "（这一阶段没有可用工具）"
            messages.append({"role": "user", "content": f"[工具 {name} 不存在，可用的是：{avail}]"})
            continue

        args = inject_args(name, args, live, data_path)
        dur = 0

        # 没有指标就想出报告 → 明确拒绝，别让模型拿空指标糊一份全 0 的报告
        if name in ("make_report", "create_summary") and not (args.get("metrics") or {}).get("total"):
            tool_result = {"ok": False,
                           "summary": "现在还没有算过指标，不能出报告/摘要。请先调用 compute_metrics 算一次。",
                           "data": {}, "artifacts": []}
        else:
            ask = None
            try:
                ask = tool.confirm_message(args)
            except Exception:
                ask = None
            if ask:
                cid = uuid.uuid4().hex[:8]
                env["pending"][cid] = {"tool": tool, "args": args, "live": live}
                yield ("done", {"reply": "".join(pieces).strip(),
                                "files": files,
                                "need_confirm": {"id": cid, "message": ask, "tool": name}})
                return
            t0 = time.time()
            try:
                tool_result = tool.run(**args)
            except Exception as e:
                tool_result = {"ok": False, "summary": f"执行失败：{e}", "data": {}, "artifacts": []}
            if not isinstance(tool_result, dict):
                tool_result = {"ok": True, "summary": str(tool_result), "data": {}, "artifacts": []}
            dur = int((time.time() - t0) * 1000)

        summary = tool_result.get("summary") or ("完成" if tool_result.get("ok") else "失败")
        print(f"[对话] {name} → {'ok' if tool_result.get('ok') else 'fail'}：{summary[:80]}")
        yield ("tool", {"name": name, "display": getattr(tool, "display_name", name) or name,
                        "summary": summary, "ok": bool(tool_result.get("ok")),
                        "duration_ms": dur})

        data = update_live(name, tool_result, live)
        fn = data.get("filename")
        if fn and data.get("url"):
            files.append({"filename": fn, "url": data["url"]})
        if name == "make_report" and data.get("report_id"):
            chat_contexts[data["report_id"]] = dict(live)

        messages.append({"role": "assistant", "content": ""})
        messages.append({"role": "user",
                         "content": f"[工具 {name} 返回] {summary}" + (f" 文件：{fn}" if fn else "")})

    # 步数用尽、或者模型一路调工具却没留下任何文字：再给一次「不带工具」的收尾机会。
    # 不这么做的话，用户会看到气泡里只有几个工具小标签，一句话都没有。
    if not "".join(pieces).strip():
        messages.append({"role": "user",
                         "content": "上面这些结果请你用几句话总结给我（不要再调用任何工具，直接说结论）。"})
        try:
            for kind, val in llm_stream(llm, messages, tools=None):
                if kind == "delta":
                    pieces.append(val["t"])
                    yield ("delta", val)
        except Exception as e:
            print(f"[对话] 收尾总结失败：{e}")

    yield ("done", {"reply": "".join(pieces).strip() or "（这一轮没有产出文字，可以换个说法再问一次）",
                    "files": files, "need_confirm": None})


def _remember_done(payload, env, data):
    """一轮对话结束后把问答写进跨会话记忆（流式 / 非流式共用）。"""
    s = env.get("session")
    if not s:
        return
    try:
        s.append_history(
            payload.get("report_id") or "",
            payload.get("message") or "",
            data.get("reply") or "",
            env.get("chat_contexts"), env.get("last_run"))
    except Exception as e:
        print(f"[对话] 会话记忆写入失败：{type(e).__name__}: {e}")


def collect(payload, env):
    """把事件流收成一次性结果：/api/chat（非流式）用这个，和流式共用一份逻辑。"""
    reply, files, need_confirm = [], [], None
    for ev, data in events(payload, env):
        if ev == "delta":
            reply.append(data.get("t", ""))
        elif ev == "done":
            _remember_done(payload, env, data)
            if data.get("reply"):
                reply = [data["reply"]]
            files = data.get("files") or files
            need_confirm = data.get("need_confirm") or need_confirm
        elif ev == "error":
            return {"reply": data.get("message") or "对话失败", "files": [], "error": True}
    out = {"reply": "".join(reply).strip() or "（没有内容）", "files": files}
    if need_confirm:
        out["need_confirm"] = need_confirm
    return out


def sse(payload, env):
    """SSE 包装：把事件转成 text/event-stream 的帧。"""
    try:
        for ev, data in events(payload, env):
            if ev == "done":
                _remember_done(payload, env, data)
            yield f"event: {ev}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
    except Exception as e:
        yield ("event: error\ndata: "
               + json.dumps({"message": f"对话失败：{e}"}, ensure_ascii=False) + "\n\n")
