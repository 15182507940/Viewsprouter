"""profile_psych：结合指标与真实记录证据推断「茧型」，并给出可验证的诊断（产品灵魂）。

为什么要重写：
原来的实现把画像限制成「2-3 句话、不要列要点」，结果模型只能写一句
「你八成时间都在看同一类」——用户读完拿不到任何可用的东西，反馈就是「讲空话」。
现在改成结构化诊断：先由数据判定一个能叫出名字的茧型，再用四段说清
「数据里最反直觉的发现 / 这个模式让你失去什么 / 你说的和数据哪里对不上 / 今晚先做哪一步」。

三条硬约束（不是靠提示词许愿，是代码校验后重试）：
1. 数字白名单：正文里的百分比必须来自给定事实，禁止「八成」这类模糊量词
2. 具体性：必须引用至少一个真实标题（《》）或真实作者名
3. 茧型必须在候选集合里——候选是代码按数据算出来的，模型只能选，不能发明
"""
import re
import os

from .base import Tool
from . import evidence as ev_mod

# 空话词：出现即判定「讲空话」，重写。这些词在原报告里出现频率极高，但读者拿不到信息
EMPTY_WORDS = ("信息茧房", "认知边界", "拓宽视野", "多元视角", "批判性思维", "信息素养",
               "舒适区", "自我提升", "深度思考能力", "精神内耗")

# 模糊量词：等于把真实数字抹掉了，必须换成具体比例
VAGUE_WORDS = ("八成", "七成", "六成", "九成", "一半多", "大半", "绝大多数", "大部分",
               "很少一部分", "绝大多数时候")

# 2026-11-16：茧型名全部改成大白话。原名「深夜自动驾驶型」这类比喻被用户指出太花哨，
# 而且模型只能从固定候选里选，来回就那几个名字。现在名字直接说行为，用户一眼知道在讲什么。
TYPE_FOLLOWUP = {
    "只存不看": "你把「存下来」当成了「看过了」，收藏夹变成了待办清单",
    "总看那几个人": "你的信息看着很多，实际上就靠几个人撑着",
    "深夜刷到停不下": "夜里那段不是你选的，是手带你滑的",
    "只看短的": "每条都在三分钟内给你结论，你已经很久没跟一件事待够十分钟",
    "圈子太窄": "你在一个品类里来回走，走得很熟，但一直没出门",
    "看一眼就走": "你看了很多人的东西，但没有一个人的东西你真的跟完过",
    "还算均衡": "结构上没明显短板，问题在能不能保持",
    # 新增 3 个：判定字段都是 evidence 里现成的，不依赖新采集
    "连着刷一个人": "你不是挑内容，是一口气顺着一个人往下刷，中间没换过",
    "一个类别刷到底": "你连着看好几条同一类，像被同一个话题粘住了",
    "老刷同一批": "标题翻来覆去就那几条，很多是重复看过的",
}

# 每种茧的「今晚就做这一件」。必须是一个具体的动作（打开哪里、看多久、做什么），
# 不能是「少看点娱乐」这种正确的废话——用户已经听过太多遍了。
TYPE_TURN = {
    "只存不看": "打开收藏夹，从最早那条开始，只看一条；看完再决定它要不要留着。",
    "总看那几个人": "搜你最近最常看的那个词，在一堆结果里挑一个你没点过的作者，看完他的一条。",
    "深夜刷到停不下": "睡前把首屏的推荐入口移走一格，只留搜索框——你要多按一次，才有机会停下。",
    "只看短的": "挑一条 20 分钟以上的，看到第 10 分钟再决定关不关。",
    "圈子太窄": "打开一个你从没点过的分区，随便点一条，看完再退出。",
    "看一眼就走": "选一个人的系列，把第 2 集和第 3 集连着看完，别跳。",
    "还算均衡": "从你最少看的那个分区里挑一条，把唯一的那块缺口补上。",
    "连着刷一个人": "下次连刷到第 3 条时停下来，退出去搜一个别的话题，看满 5 分钟。",
    "一个类别刷到底": "连着看第 4 条同类时强制换一个分区，哪怕只挑一条 3 分钟的。",
    "老刷同一批": "从你的记录里找一个只出现过一次的标题，今晚就点开它。",
}


def _num_set(m, ev):
    """收集「允许出现在正文里的数字」。校验时只放行这些（±1 容差）。"""
    out = set()
    for src in (m or {}, ev or {}):
        for v in src.values():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out.add(round(float(v), 3))
                out.add(round(float(v) * 100, 0))
    # 嵌套里的占比：品类分布、作者占比、时间窗条数等
    for k, v in (ev or {}).items():
        if isinstance(v, list):
            for item in v:
                if isinstance(item, (list, tuple)):
                    for x in item:
                        if isinstance(x, (int, float)):
                            out.add(round(float(x), 3))
                            out.add(round(float(x) * 100, 0))
                elif isinstance(item, dict):
                    for x in item.values():
                        if isinstance(x, (int, float)):
                            out.add(round(float(x), 3))
                            out.add(round(float(x) * 100, 0))
        elif isinstance(v, dict):
            for x in v.values():
                if isinstance(x, (int, float)):
                    out.add(round(float(x), 3))
                    out.add(round(float(x) * 100, 0))
    return out


def _cocoon_candidates(m, ev):
    """按数据算出候选茧型（可解释、可答辩），返回 [(名字, 依据句)]。

    每个依据句都带真实数字，模型写不出东西时直接能用。
    """
    if not ev:
        return []
    total = ev.get("total") or 1
    save_rate = ev.get("save_rate") or 0
    saved = ev.get("saved_count") or 0
    fav_unwatched = ev.get("fav_unwatched_count") or 0
    night = (ev.get("night_count") or 0) / total
    short = ev.get("short_video_ratio") or 0
    long_form = ev.get("long_form_ratio") or 0
    avg_w = ev.get("avg_watched_sec") or 0
    cats = ev.get("top_categories") or []
    top1 = cats[0][1] if cats else 0
    top3a = ev.get("top3_author_ratio") or 0
    single = ev.get("single_author_ratio") or 0
    authors = ev.get("author_count") or 0
    streak = ev.get("streak_count") or 0
    win = ev.get("busiest_window") or {}

    cands = []
    if save_rate >= 0.3 or (saved >= 10 and fav_unwatched >= 3):
        # 没有「收藏了没看」的确证时不能写「其中 0 条从未出现」——那样自己是矛盾的
        why = f"收藏了 {saved} 条（占 {save_rate*100:.0f}%）"
        why += (f"，其中 {fav_unwatched} 条从未出现在观看记录里" if fav_unwatched
                else "，存下来的动作比看完多")
        cands.append(("只存不看", why))
    # 收藏夹独立判定：只看「存了之后有没有真的打开」。
    # 收藏率是按「看了并且存了」算的，所以一批存了从没看过的人 save_rate 是 0，
    # 上面那条永远不触发——这恰好是「只存不看」最典型的样子。
    fv = ev.get("fav_layer") or {}
    if fv.get("n", 0) >= 5 and fv.get("unwatched_n", 0) >= max(5, fv["n"] * 0.5):
        cands.append(("只存不看",
                      f"收藏夹 {fv['n']} 条里有 {fv['unwatched_n']} 条"
                      f"从没进过观看记录"))
    if authors >= 5 and top3a >= 0.45:
        cands.append(("总看那几个人",
                      f"{authors} 位作者里，前三位的观看合计占了 {top3a*100:.0f}%"))
    if night >= 0.3 or (win and win.get("count", 0) >= 10 and win.get("start", "  ")[11:13] in
                        ("22", "23", "00", "01")):
        cands.append(("深夜刷到停不下",
                      f"22:00–02:00 之间 {ev.get('night_count', 0)} 条，占全部 {night*100:.0f}%"
                      + (f"；最密集的一段是 {win.get('start','')} 到 {win.get('end','')}，{win.get('count',0)} 条"
                         if win else "")))
    if short >= 0.55 and (not ev.get("watch_progress_available") or avg_w < 90) and long_form < 0.2:
        cands.append(("只看短的",
                      f"60 秒以内的短视频占 {short*100:.0f}%，10 分钟以上的只有 {long_form*100:.0f}%"))
    if top1 >= 0.5 and len(cats) <= 6:
        cands.append(("圈子太窄",
                      f"「{cats[0][0]}」一个品类就占了 {top1*100:.0f}%，总共只碰过 {len(cats)} 个品类"))
    if authors >= 15 and single >= 0.75 and long_form < 0.2:
        cands.append(("看一眼就走",
                      f"{authors} 位作者里有 {single*100:.0f}% 只出现过一次，10 分钟以上的内容只占 {long_form*100:.0f}%"))
    if streak >= 5:
        # 连刷单独成一个茧型：它讲的是「被顺着往下带」，
        # 和「总看那几个人」讲的「反复回到同几个人」是两回事
        cands.append(("连着刷一个人",
                      f"「{ev.get('streak_author','')}」的记录连续出现 {streak} 条"))
    # 以下两个是 2026-11-16 新增，判据都用 evidence 现成字段
    cat_streak = ev.get("cat_streak_count") or 0
    if cat_streak >= 6:
        cands.append(("一个类别刷到底",
                      f"「{ev.get('cat_streak_name','')}」连着看了 {cat_streak} 条，中间没换类别"))
    repeat = ev.get("repeat_ratio") or 0
    if repeat >= 0.4 and ev.get("distinct_titles"):
        cands.append(("老刷同一批",
                      f"{ev['distinct_titles']} 个不同标题里有 {ev['total']} 条记录，"
                      f"重复看了 {repeat*100:.0f}%"))
    if not cands:
        cands.append(("还算均衡", f"{ev['category_count']} 个品类、{authors} 位作者，没有明显塌陷的一项"))
    # 去重保序
    seen, out = set(), []
    for name, why in cands:
        if name in seen:
            continue
        seen.add(name)
        out.append((name, why))
    return out


def _candidates_from_metrics(m):
    """没有原始记录时的降级判定：只能看五项指标，说不出标题，但至少不说「数据不足」。"""
    cands = []
    night = m.get("night_ratio") or 0
    save = m.get("save_rate") or 0
    div = m.get("diversity") or 0
    rep = m.get("repeat_rate") or 0
    if night >= 0.35:
        cands.append(("深夜刷到停不下", f"深夜占比 {night*100:.0f}%，超过三成"))
    if save >= 0.35:
        cands.append(("只存不看", f"收藏率 {save*100:.0f}%，存的动作比看多"))
    if div and div < 0.45:
        cands.append(("圈子太窄", f"多样性只有 {div*100:.0f}%，一直在同一片区域里"))
    if rep >= 0.6:
        cands.append(("老刷同一批", f"重复率 {rep*100:.0f}%，同样的东西反复出现"))
    if not cands:
        cands.append(("还算均衡", "五项指标都没有明显塌陷"))
    return cands


class ProfilePsych(Tool):
    name = "profile_psych"
    display_name = "心理画像"
    category = "分析"
    needs = ("llm", "default_path")
    description = ("结合五项指标与真实记录证据，判定用户的「茧型」并给出四段诊断"
                   "（最反直觉的发现 / 失去什么 / 自述与数据的差 / 今晚第一步）。"
                   "传入 path 可引用真实标题与作者，画像是可核对的，不是模板")
    parameters = {
        "metrics": {"type": "object", "description": "五项指标"},
        "identity": {"type": "string", "description": "用户身份描述"},
        "dialog": {"type": "array", "description": "检测前的对话记录 [{role,content}]，用于让诊断贴着用户自己的话写。可不传，后端会自动带上"},
        "path": {"type": "string", "description": "观看记录 CSV 路径，用于引用真实数据"},
    }

    def __init__(self, llm=None, default_path=None):
        self.llm = llm
        # 模型经常只传 metrics 就调过来，不传 path。没有原始记录就只能写出
        # 「数据不足型」——那种画像用户读了等于没读，所以这里用本次数据源兜底。
        self.default_path = default_path

    def run(self, metrics=None, identity="", path="", dialog=None, **_):
        metrics = metrics or {}
        path = (path or "").strip()
        if not path or not os.path.exists(path):
            path = self.default_path if (self.default_path and os.path.exists(self.default_path)) else ""
        ev = ev_mod.build(path, metrics)
        cands = _cocoon_candidates(metrics, ev)
        psych = self._infer(metrics, identity, ev, cands, dialog=dialog)
        return {
            "ok": True,
            "summary": "茧型诊断完成" + ("（已引用真实记录）" if ev else ""),
            "data": {
                "psych": psych,
                "evidence_used": bool(ev),
                "cocoon_type": (psych.split("\n")[0].split(":", 1)[1].strip()
                                if psych.startswith("TYPE:") else ""),
            },
            "artifacts": [],
        }

    @staticmethod
    def _window_text(m):
        """把「这次分析的是哪一段数据」说成一句人话。"""
        bits = []
        if m.get("total"):
            bits.append(f"{m['total']} 条")
        if m.get("date_first") and m.get("date_last"):
            bits.append(f"{m['date_first']} ~ {m['date_last']}")
        if m.get("days_span"):
            bits.append(f"{m['days_span']} 天")
        return "，".join(bits)

    # ---------- 生成 ----------
    def _infer(self, m, identity, ev, cands, dialog=None):
        if self.llm and not getattr(self.llm, "mock", False):
            for attempt in range(2):
                txt = self._llm_infer(m, identity, ev, cands, strict=(attempt > 0),
                                      dialog=dialog)
                if txt and not self._audit(txt, m, ev, cands):
                    return self._tidy(txt)
                if txt:
                    print(f"[画像] 第 {attempt + 1} 次输出未通过校验：{self._audit(txt, m, ev, cands)[:2]}")
                else:
                    # 空输出 = 模型调用异常（超时/限流/断网）。第二次大概率还是失败，
                    # 别再让用户干等第二轮，直接降级到规则版（同样有信息量）。
                    print("[画像] 模型调用异常（超时/限流/断网），降级到规则判定")
                    break
        return self._tidy(self._rule_based(m, ev, cands, identity))

    @staticmethod
    def _tidy(text):
        """修模型给本就带书名号的标题再套一层的「《《…》…》」。

        真实数据里大量标题自带《》（如《人类简史》精读），模型一包就成
        「《《人类简史》精读》」，报告上很难看，用户会以为程序坏了。
        """
        text = text or ""
        # 先合并嵌套：《A》B》 → 《AB》
        text = re.sub(r"《([^《》]{1,40})》([^《》]{1,40})》", r"《\1\2》", text)
        text = text.replace("《《", "《").replace("》》", "》")
        return re.sub(r"\n{3,}", "\n\n", text).strip()

    def _llm_infer(self, m, identity, ev, cands, strict=False, dialog=None):
        from .dialog_brief import brief as _brief
        talk = _brief(dialog)
        type_list = "\n".join(f"- {n}：{why}" for n, why in cands)
        strict_note = ("\n注意：上一次的输出不符合要求。这次务必逐个数字核对，"
                       "只用上面事实里出现过的数字，不要再写「八成」「大部分」这类词。\n" if strict else "")
        try:
            resp = self.llm.chat([
                {"role": "system", "content": (
                    "你在给一个年轻人看他自己的刷视频记录，像医生看完检查单说话："
                    "先给结论，再讲依据，不讲套话。\n\n"
                    "【输出格式（严格照抄字段名，每个字段一行或两三行，不要额外加标题和表情）】\n"
                    "TYPE: （从下面候选茧型里原样选一个，不要自己造名字）\n"
                    "FINDING: （数据里最让他意外的那个事实。2-3 句。必须引用真实标题用《》括起来，"
                    "或引用真实作者名，或说出具体时刻。不要复述指标名）\n"
                    "COST: （这个模式正在让他失去什么。2 句。写具体的东西："
                    "「存了 42 条没看的课」比「知识没有内化」有用一百倍。不要写焦虑、内耗这类大词）\n"
                    "MISMATCH: （他自己说的和数据显示的差在哪。1-2 句。如果他自述和数据一致，"
                    "就写「你说的和数据是一致的」，不要硬编矛盾）\n"
                    "TURN: （今晚就能动手的第一步，一句话。要具体到一个动作、一个时间、一个数量）\n\n"
                    "【硬性规则（违反就作废）】\n"
                    "1. 只用给定事实里的数字。要提占比就写具体百分比（如 43%），"
                    "禁止「八成」「大半」「大部分」「绝大多数」这类模糊说法；\n"
                    "2. 必须出现至少一个真实标题（《》）或真实作者名；\n"
                    "3. 禁止出现：信息茧房、认知边界、拓宽视野、多元视角、批判性思维、自我提升、"
                    "舒适区、精神内耗、深度思考能力；\n"
                    "4. 不要推断作者讲什么内容、粉丝多少、是否优质——你只知道他出现过几次；\n"
                    "5. 不要下诊断（「你有焦虑症」「你有 ADHD」），只描述行为；\n"
                    "6. 总字数 300 字以内，宁短勿长；\n"
                    "7. 不要用「本次」「该数据集」「用户」这种统计口吻，对「你」说话；\n"
                    "8. MISMATCH 必须接住用户在对话里说过的具体内容：他提到想了解什么、"
                    "自述是什么身份/习惯，就点名那个词（如「北邮」「考研」）和数据对照；"
                    "他没提过的就写「你没在对话里提这个，但数据显示…」，不要冒充他；\n"
                    "9. TURN 要落在用户自己提过的目标或诉求上——他说想往哪走，第一步就往那迈；"
                    "他说只想少刷，就别硬塞学习任务。"
                    + strict_note
                )},
                {"role": "user", "content": (
                    f"数据窗口：{self._window_text(m) or '（未知）'}\n"
                    f"用户自述：{identity or '（未填写）'}\n\n"
                    + (f"{talk}\n\n" if talk else "")
                    + f"候选茧型（选一个，原样写进 TYPE）：\n{type_list}\n\n"
                    f"五项指标：信息熵 {m.get('entropy', 0):.2f}、多样性 {m.get('diversity', 0):.2f}、"
                    f"重复率 {m.get('repeat_rate', 0):.2f}、深夜占比 {m.get('night_ratio', 0):.2f}、"
                    f"收藏率 {m.get('save_rate', 0):.2f}\n\n"
                    f"真实记录事实：\n{ev_mod.to_prompt(ev)}"
                )},
            ], temperature=0.75)
            text = (resp.get("content") or "").strip()
            return text if len(text) >= 60 else ""
        except Exception:
            return ""

    # ---------- 校验（这是「不空话」的机械保障，不靠模型自觉） ----------
    @staticmethod
    def _audit(text, m, ev, cands):
        """返回问题列表；空列表表示通过。"""
        bad = []
        # ① 模糊量词：等于把真实数字抹掉了
        for w in VAGUE_WORDS:
            if w in text:
                bad.append(f"模糊量词「{w}」")
        # ② 空话词
        for w in EMPTY_WORDS:
            if w in text:
                bad.append(f"空话词「{w}」")
        # ③ 茧型必须是候选之一
        mt = re.search(r"TYPE:\s*(.+)", text)
        if not mt:
            bad.append("缺 TYPE 字段")
        else:
            picked = mt.group(1).strip().strip("（）()")
            if cands and not any(picked == n or n in picked for n, _ in cands):
                bad.append(f"茧型「{picked}」不在候选里")
        # ④ 字段齐全
        for f in ("FINDING", "COST", "TURN"):
            if f + ":" not in text:
                bad.append(f"缺 {f} 字段")
        # ⑤ 具体性：必须有真实标题或作者名
        titles = [t for c in (ev.get("cat_samples") or []) for t in (c.get("titles") or [])]
        # 主题簇里的标题也是真标题，规则兜底会引用它们，校验得认
        titles += [t for c in (ev.get("topic_clusters") or []) for t in (c.get("titles") or [])]
        authors = [a for a in (ev.get("top_authors") or [])]
        has_title = any(f"《{t[:12]}" in text or t[:8] in text for t in titles if t)
        has_author = any(a and a in text for a in
                         [x[0] if isinstance(x, (list, tuple)) else x for x in authors])
        if (titles or authors) and not (has_title or has_author):
            bad.append("没有引用任何真实标题或作者")
        # ⑥ 数字白名单：正文里出现的百分比要能在事实里找到
        allowed = _num_set(m, ev)
        for mm in re.finditer(r"(\d+(?:\.\d+)?)\s*%", text):
            v = round(float(mm.group(1)), 0)
            if not any(abs(v - a) <= 1 for a in allowed if a is not None):
                bad.append(f"数字 {mm.group(0)} 不在事实里")
                break
        # ⑦「收藏了再没打开」只能用在确证的未看标题上。
        #    实测模型会随手拿一个 saved=1 的标题编出「存了不会再打开」——
        #    用户当天就看完并收藏了，看到这句立刻不信整份报告。
        unwatched = [t for t in (ev.get("fav_unwatched") or []) if t]
        for mm in re.finditer(r"《([^》]{2,40})》(.{0,20})", text):
            title, tail = mm.group(1), mm.group(2)
            if re.search(r"(收藏|存了|存下)", tail) and re.search(r"(没|不会|再也没|吃灰|从未|从没)", tail):
                if not any(title[:8] in t or t[:8] in title for t in unwatched):
                    bad.append(f"《{title}》被说成收藏后没再看，但它不在未看清单里")
                    break
        if not unwatched and re.search(r"收藏[^。；\n]{0,10}(没看|没点开|吃灰|没打开|从未出现|从没出现|没进过|从未进过)", text):
            bad.append("数据里没有未看的收藏，却写了收藏吃灰")
        return bad

    # ---------- 规则兜底（无模型时也要有信息量） ----------
    def _rule_based(self, m, ev, cands=None, identity=""):
        cands = cands or _cocoon_candidates(m, ev)
        if not ev:
            if m.get("total"):
                # 有指标、没原始记录：能判茧型，但必须说清「看不到具体内容」，
                # 否则用户会把「猜的」当成「算出来的」
                name, why = _candidates_from_metrics(m)[0]
                return (f"TYPE: {name}\n"
                        f"FINDING: 这次只拿到了五项分数（{m.get('total')} 条记录），没读到原始标题，"
                        f"所以下面这句是结构层面的：{why}。\n"
                        f"COST: {TYPE_FOLLOWUP.get(name, '这个结构在慢慢收窄你能碰到的东西')}。"
                        f"具体是哪几条把你留住的，要等原始记录进来才能说。\n"
                        f"MISMATCH: 你的自述和分数基本对得上，但细节无从核对。\n"
                        f"TURN: 先把观看历史导进来再跑一次，这份诊断才能落到具体标题上。")
            return ("TYPE: 数据不足型\n"
                    "FINDING: 这次没读到任何记录，也没有可用的分数，说什么都是猜的。\n"
                    "COST: 没有原始数据，任何结论都只能是编的，不如不说。\n"
                    "MISMATCH: 无法判断。\n"
                    "TURN: 先重新采集一次，把观看历史导进来，再跑一遍。")

        name, why = cands[0]
        total = ev.get("total") or 0
        cats = ev.get("top_categories") or []
        top_cat, top_pct = (cats[0][0], cats[0][1]) if cats else ("常看品类", 0)
        win = ev.get("busiest_window") or {}
        samples = (ev.get("cat_samples") or [{}])[0]
        sample_titles = samples.get("titles") or []
        top_author = (ev.get("top_authors") or [["", 0, 0]])[0]
        clusters = [c for c in (ev.get("topic_clusters") or []) if c.get("share", 0) >= 0.05]
        span = ev.get("days_span") or 0

        # FINDING：先给最硬的一个事实。有主题簇就用簇——
        # 「你 52 条都在看同一类，全来自一个人」比「娱乐占 83%」具体一个数量级。
        finding = []
        # 只存不看：最硬的证据在收藏夹里，不在主题簇里。
        # 主题簇只能说「你在看什么」，收藏夹能说「你想看什么、为什么没看」。
        fv = ev.get("fav_layer") or {}
        if name == "只存不看" and fv.get("unwatched_n"):
            seg = (f"收藏夹 {fv['n']} 条里有 {fv['unwatched_n']} 条"
                   f"从来没进过观看记录")
            od = fv.get("oldest") or {}
            if od.get("days", 0) >= 30 and od.get("title"):
                seg += f"，最久的一条《{od['title']}》是 {od['days']} 天前存的"
            finding.append(seg + "。")
        if clusters:
            c0 = clusters[0]
            au = next((a for a in (c0.get("authors") or []) if a), "")
            seg = f"你这 {total} 条里，有 {c0['n']} 条是同一类东西：「{c0['name']}」"
            if c0.get("days"):
                seg += (f"，{span} 天里有 {c0['days']} 天出现" if span
                        else f"，分布在 {c0['days']} 天")
            if c0.get("author_n") == 1 and au:
                seg += f"，而且全部来自「{au}」一个人"
            finding.append(seg + "。")
            if len(clusters) > 1:
                rest = "、".join(f"「{c['name']}」{c['n']} 条" for c in clusters[1:3])
                finding.append(f"后面接着的是 {rest}。")
            if c0.get("titles"):
                finding.append(f"比如《{c0['titles'][0]}》。")
        elif sample_titles:
            finding.append(f"你这 {total} 条记录里，「{top_cat}」占 {top_pct*100:.0f}%，"
                           f"《{sample_titles[0]}》这类东西反复出现。")
        else:
            finding.append(f"你这 {total} 条记录里，「{top_cat}」占 {top_pct*100:.0f}%。")
        if win and not clusters:
            finding.append(f"最密的一段是 {win['start'][5:]} 到 {win['end'][11:16]}，"
                           f"{win['count']} 条挤在这几十分钟里。")
        if top_author[0] and not clusters:
            finding.append(f"出现最多的是「{top_author[0]}」，{top_author[1]} 条。")

        # COST：茧型的那句话 + 结构事实。两句之间必须有句号——
        # 之前少了句号，报告里印成「…变成了待办清单按这个结构，收藏了 154 条」。
        cost = TYPE_FOLLOWUP.get(name, "这个模式在慢慢收窄你能碰到的东西")
        cost = cost.rstrip("。；，")
        if name == "还算均衡":
            # 均衡型没有「塌陷的那一项」，代价是另一个方向的：浅。
            # 直接说「没问题」等于白写一栏，得说出他没意识到的那件事。
            top = (ev.get("top_authors") or [["", 0, 0]])[0]
            au_cnt = ev.get("author_count") or 0
            if top[0] and au_cnt:
                cost = (f"结构上没明显短板，真正的代价是浅：{au_cnt} 个人、"
                        f"{ev.get('distinct_titles') or 0} 个标题，"
                        f"最常看的「{top[0]}」也只有 {top[1]} 条——"
                        f"你换得很勤，但没有一个人被你真正跟住。")
            else:
                cost = cost + f"。按这个结构，{why}"
        else:
            cost += f"。按这个结构，{why}"
        if not cost.endswith(("。", "！", "？")):
            cost += "。"

        # MISMATCH：自述 vs 数据。没有自述就直说没有，不编一句「基本对得上」。
        mismatch = self._mismatch(identity, ev, name, why, total, clusters)
        turn = TYPE_TURN.get(name) or f"今晚先把「{top_cat}」以外的任意一条搜出来，看满 10 分钟。"

        return (f"TYPE: {name}\n"
                f"FINDING: {''.join(finding)}\n"
                f"COST: {cost}\n"
                f"MISMATCH: {mismatch}\n"
                f"TURN: {turn}")

    @staticmethod
    def _mismatch(identity, ev, name, why, total, clusters):
        """「你说的」和「数据说的」差在哪。差不了就承认差不了，别硬凑一句敷衍话。"""
        txt = (identity or "").strip()
        if not txt:
            return ("你没写自述，这一栏先空着——下次补一句「你觉得自己卡在哪」，"
                    "才有的对照；现在只能看数据这一面。")
        night = ev.get("night_count") or 0
        win = ev.get("busiest_window") or {}
        cats = ev.get("top_categories") or []
        c0 = clusters[0] if clusters else None
        if re.search(r"(有没有偏|偏不偏|窄不窄|是不是.{0,3}窄|被困|茧|困住)", txt):
            # 用户在问「我偏不偏」。这个问题必须正面回答，不能换成一句结构描述。
            if cats and cats[0][1] < 0.35:
                line = (f"你问有没有偏。题材上确实没偏——最多的「{cats[0][0]}」"
                        f"也只占 {cats[0][1]*100:.0f}%")
                if win.get("count"):
                    line += (f"；偏的是时段：{win['count']} 条挤在 "
                             f"{win['start'][11:16]} 到 {win['end'][11:16]} 之间")
                else:
                    slots = ev.get("hour_slots") or []
                    big = max(slots, key=lambda s: s["n"]) if slots else None
                    if big:
                        line += (f"；偏的是时段：{big['slot']}一段就有 {big['n']} 条，"
                                 f"占全天的最大头")
                return line + "。"
            if cats:
                return (f"你问有没有偏。偏得很清楚：「{cats[0][0]}」一项就占了 "
                        f"{cats[0][1]*100:.0f}%，你说的「杂」只在剩下那几项里。")
        if re.search(r"(停不下来|上瘾|刷不停|控制不住|熬夜|睡前)", txt) and night:
            seg = f"你说自己停不下来，数据是同一件事，只是更具体：22 点以后有 {night} 条"
            if win.get("count"):
                seg += f"，最狠的一段 {win['count']} 条挤在 {win['start'][11:16]} 到 {win['end'][11:16]} 之间"
            return seg + "。"
        if re.search(r"(杂|多元|均衡|什么都看|不窄|广泛)", txt) and cats and cats[0][1] >= 0.5:
            return (f"你说自己看得杂，但「{cats[0][0]}」一项就占了 {cats[0][1]*100:.0f}%，"
                    f"其余几项加起来才是零头。")
        if c0 and c0.get("author_n") == 1:
            au = next((a for a in (c0.get("authors") or []) if a), "")
            return (f"你说的是「{txt[:26]}」。数据没有反驳你，但补了一件你可能没注意的事："
                    f"「{c0['name']}」这 {c0['n']} 条全出自「{au}」一个人——"
                    f"你以为在挑内容，其实在挑同一个人。")
        return (f"你说的是「{txt[:26]}」。数据基本对得上，更准确的说法是：{why}。")
