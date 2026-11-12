"""profile_psych：结合指标与真实记录证据推断心理画像（产品灵魂）。覆盖「算数据」类。

有 LLM 时调模型推理，并把真实记录里的 UP 主/视频标题/分区/时段一起喂进去，
要求引用具体事实，避免模型凭空编造。无 LLM 时按指标+证据生成规则文案。
"""
from .base import Tool
from . import evidence as ev_mod


class ProfilePsych(Tool):
    name = "profile_psych"
    display_name = "心理画像"
    category = "分析"
    needs = ("llm",)
    description = ("结合五项指标与用户身份自述，推断观看行为背后的心理模式（产品灵魂）。"
                   "传入 path 可引用真实记录中的 UP 主/视频标题，画像会更具体")
    parameters = {
        "metrics": {"type": "object", "description": "五项指标"},
        "identity": {"type": "string", "description": "用户身份描述"},
        "path": {"type": "string", "description": "观看记录 CSV 路径，用于引用真实数据"},
    }

    def __init__(self, llm=None):
        self.llm = llm

    def run(self, metrics=None, identity="", path="", **_):
        metrics = metrics or {}
        ev = ev_mod.build(path, metrics)
        psych = self._infer(metrics, identity, ev)
        return {
            "ok": True,
            "summary": "心理画像推断完成" + ("（已引用真实记录）" if ev else ""),
            "data": {"psych": psych, "evidence_used": bool(ev)},
            "artifacts": [],
        }

    @staticmethod
    def _window_text(m):
        """把「这次分析的是哪一段数据」说成一句人话。

        为什么必须有：同一批指标喂给同一个模型，出来的文字会高度相似，
        用户看到「7 天」和「30 天」两份报告措辞几乎一样，第一反应就是「它根本没重新跑」。
        把窗口写进提示词、并要求模型点明，两份报告的措辞就必然不同，而且这个不同是诚实的。
        """
        bits = []
        if m.get("total"):
            bits.append(f"{m['total']} 条")
        if m.get("date_first") and m.get("date_last"):
            bits.append(f"{m['date_first']} ~ {m['date_last']}")
        if m.get("days_span"):
            bits.append(f"{m['days_span']} 天")
        return "，".join(bits)

    def _infer(self, m, identity, ev):
        win = self._window_text(m)
        if self.llm and not getattr(self.llm, "mock", False):
            try:
                msg = [
                    {"role": "system", "content": (
                        "你是信息消费心理分析师。下面给你的是从用户真实观看记录里统计出来的事实，"
                        "请据此解读他行为背后的心理模式。\n"
                        "硬性要求：\n"
                        "1. 只能引用给定事实里的数字、分区名、UP 主名、视频标题，严禁编造数据里没有的信息；\n"
                        "1b. 开头先用一句自然的话交代这次看的是哪一段数据（例如「这 1200 多条、横跨八天的记录」），"
                        "把条数和时间跨度说出来，不要用「本次」「该数据集」这种统计口吻；\n"
                        "2. 至少引用 2 个具体事实（例如某个分区占比、某位 UP 主、某个时段、某个视频标题）；\n"
                        "3. 写 2-3 句话，口语化，像懂行的朋友聊天，不要列要点、不要小标题；\n"
                        "3b. 禁止出现「信息熵、多样性、重复率、深夜占比、收藏率」这些词，"
                        "换成日常说法（「你八成时间都在看同一类」「夜里刷得比白天狠」「存了却很少回头看」）；\n"
                        "4. 不要下诊断式结论（如「你有焦虑症」），只描述行为模式。"
                    )},
                    {"role": "user", "content": (
                        f"本次数据窗口：{win or '（未知）'}\n"
                        f"用户自述：{identity or '（未填写）'}\n\n"
                        f"五项指标：信息熵 {m.get('entropy',0):.2f}、多样性 {m.get('diversity',0):.2f}、"
                        f"重复率 {m.get('repeat_rate',0):.2f}、深夜占比 {m.get('night_ratio',0):.2f}、"
                        f"收藏率 {m.get('save_rate',0):.2f}\n\n"
                        f"真实记录事实：\n{ev_mod.to_prompt(ev)}"
                    )},
                ]
                resp = self.llm.chat(msg, temperature=0.65)
                text = (resp.get("content") or "").strip()
                if len(text) >= 30:
                    return text
            except Exception:
                pass
        return self._rule_based(m, ev)

    def _rule_based(self, m, ev):
        """无模型时的兜底：仍然引用真实数据，不写死文案。"""
        parts = []
        win = self._window_text(m)
        if win:
            parts.append(f"这次看的是 {win}。")
        ent = m.get("entropy", 0)
        night = m.get("night_ratio", 0)
        save_rate = m.get("save_rate", 0)

        if ev:
            top_cat, top_pct = ev["top_categories"][0]
            parts.append(f"你的 {ev['total']} 条记录铺到了 {ev['category_count']} 个分区、"
                         f"{ev['author_count']} 位 UP 主，其中「{top_cat}」占 {top_pct*100:.0f}%。")
            if ev["top_authors"]:
                a, c, _ = ev["top_authors"][0]
                parts.append(f"重复出现最多的是「{a}」（{c} 条）。")
            if night and ev["night_peak_hour"]:
                parts.append(f"深夜时段有 {ev['night_count']} 条，最集中在 {ev['night_peak_hour']}。")
            if ev.get("saved_count"):
                parts.append(f"其中 {ev['saved_count']} 条被收藏过（占 {save_rate*100:.0f}%）。")
        else:
            parts.append(f"品类集中度较高（信息熵 {ent:.2f}），深夜占比 {night*100:.0f}%。")

        avg_watch = (ev or {}).get("avg_watched_sec", 0)
        if avg_watch and avg_watch < 20:
            parts.append(f"平均每条只停留 {avg_watch:.0f} 秒，这种「划过就获得信息量」的错觉"
                         "会持续消耗注意力。")
        if save_rate > 0.5:
            parts.append(f"收藏率高达 {save_rate*100:.0f}%，收藏带来的「我先存下来」的安全感，"
                         "容易替代掉真正去看的那一步。")
        return "".join(parts) if parts else "记录不足，暂时无法给出可靠画像。"
