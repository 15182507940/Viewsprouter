"""search_resources：给出破壁资源与本周动作。覆盖「算数据」类。

原先只有「茧房型/均衡型」两套硬编码文案，所有用户拿到一模一样的内容。
现在改为：把真实记录的短板 + 真实 UP 主/分区/时段喂给模型现场生成；
模型不可用或输出不合格时，用同一份真实数据做规则生成（不再是写死的字符串）。
"""
import json
import re

from .base import Tool
from . import evidence as ev_mod


class SearchResources(Tool):
    name = "search_resources"
    description = ("根据五项指标短板生成破壁资源与本周动作清单，会引用用户真实看过的 UP 主/分区。"
                   "传入 path 可从记录中取真实作者与分区")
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
        resources, plan, source = self._recommend(metrics, identity, ev)
        return {
            "ok": True,
            "summary": f"{source}：{len(resources)} 条破壁资源 + {len(plan)} 条动作",
            "data": {"resources": resources, "plan": plan, "source": source},
            "artifacts": [],
        }

    # ---------- 生成 ----------
    def _recommend(self, m, identity, ev):
        if self.llm and not getattr(self.llm, "mock", False):
            got = self._llm_recommend(m, identity, ev)
            if got:
                return got[0], got[1], "模型按真实记录生成"
        resources, plan = self._rule_recommend(m, ev)
        return resources, plan, "规则引擎按真实记录生成"

    def _llm_recommend(self, m, identity, ev):
        known_authors = [a for a, _, _ in ev.get("top_authors", [])]
        prompt_user = (
            f"用户自述：{identity or '（未填写）'}\n\n"
            f"五项指标：信息熵 {m.get('entropy',0):.2f}、多样性 {m.get('diversity',0):.2f}、"
            f"重复率 {m.get('repeat_rate',0):.2f}、深夜占比 {m.get('night_ratio',0):.2f}、"
            f"收藏率 {m.get('save_rate',0):.2f}\n\n"
            f"真实记录事实：\n{ev_mod.to_prompt(ev)}\n\n"
            f"可引用的真实 UP 主（只能用这些名字）：{'、'.join(known_authors) or '（无）'}"
        )
        try:
            resp = self.llm.chat([
                {"role": "system", "content": (
                    "你是信息营养师，给学生开「信息饮食」处方。\n"
                    "规则：\n"
                    "1. 输出 3 条资源、4 条本周动作，必须基于给定指标与事实，不许编造数据；\n"
                    "2. 资源里的 who 字段只能是两种：\"UP: 真实作者名\"（必须来自给定名单），"
                    "或 \"关键词: 搜索词\"（不要给 UP 主起名，因为你不知道谁真实存在）；\n"
                    "3. 每条动作必须带具体数字或具体时段，数字来自给定指标；\n"
                    "4. 动作要可执行（有频道/时长/频次），不要写「多看看其他内容」这种空话；\n"
                    "4b. 不要提「完播率/看完率」，这个数据源拿不到可靠进度；要提专注与停留时长；\n"
                    "5. 引用 UP 主时只能说「你已看过他 N 条」这类数据里存在的事实，"
                    "严禁猜测他讲什么领域、粉丝多少、是否优质——你不知道这些；\n"
                    "6. 只输出 JSON，不要解释："
                    '{"resources":[{"who":"","what":"","why":""}],"plan":["","","",""]}'
                )},
                {"role": "user", "content": prompt_user},
            ])
            data = self._parse_json(resp.get("content") or "")
            if not data:
                return None
            resources, plan = data.get("resources") or [], data.get("plan") or []
            if len(resources) != 3 or len(plan) != 4:
                return None
            for r in resources:
                who = str(r.get("who", ""))
                why = str(r.get("why", ""))
                if who.startswith("UP:"):
                    name = who.split(":", 1)[1].strip()
                    if name not in known_authors:
                        return None          # 编了不存在的 UP 主，整批弃用
                    if not any(ch.isdigit() for ch in why):
                        return None          # 引用 UP 主必须带「看过 N 条」这类真实数字
                elif not who.startswith("关键词:"):
                    return None
                if not r.get("what") or not why:
                    return None
            for p in plan:
                if not isinstance(p, str) or len(p) < 10:
                    return None
            return resources, plan
        except Exception:
            return None

    @staticmethod
    def _parse_json(txt):
        m = re.search(r"\{.*\}", txt or "", re.S)
        if not m:
            return None
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            return None

    # ---------- 规则兜底（同样引用真实数据） ----------
    def _rule_recommend(self, m, ev):
        cats = ev.get("top_categories", [])
        authors = ev.get("top_authors", [])
        top_cat, top_pct = (cats[0][0], cats[0][1]) if cats else ("常看分区", 0)
        low_cat, low_pct = (cats[-1][0], cats[-1][1]) if len(cats) > 1 else ("陌生领域", 0)
        top_author, author_cnt = (authors[0][0], authors[0][1]) if authors else ("", 0)
        avg_watch = ev.get("avg_watched_sec", 0)
        night_hour = ev.get("night_peak_hour", "23点")
        night_cnt = ev.get("night_count", 0)
        total = ev.get("total", 0)
        save_rate = m.get("save_rate", 0)

        resources = []
        if top_author:
            resources.append({
                "who": f"UP: {top_author}",
                "what": f"完整看完 1 期（你已看过他 {author_cnt} 条）",
                "why": f"他是你重复次数最多的作者，「{top_cat}」占你 {top_pct*100:.0f}% 的记录",
            })
        else:
            resources.append({
                "who": f"关键词: {top_cat} 深度长视频",
                "what": "挑 1 条时长 ≥20 分钟的看完",
                "why": f"你的平均观看只有 {avg_watch} 秒，需要一次完整的注意力训练",
            })
        resources.append({
            "who": f"关键词: {low_cat} 入门",
            "what": "每次 ≥20 分钟，本周 3 次",
            "why": (f"「{low_cat}」在你 {total} 条记录里只占 {low_pct*100:.0f}%，是最大的空白区"
                    if len(cats) > 1 else "补一个完全没接触过的分区"),
        })
        resources.append({
            "who": f"关键词: {night_hour} 睡前替代",
            "what": "固定 25 分钟的轻量学习内容",
            "why": f"深夜有 {night_cnt} 条记录、最集中在 {night_hour}，这个时段需要替代物",
        })

        plan = []
        if avg_watch and avg_watch < 20:
            plan.append(f"本周挑 3 条 ≥10 分钟的视频，每次只看一条、不切走（你现在平均停留 {avg_watch:.0f} 秒）。")
        else:
            plan.append("保持现在的观看节奏，把其中 1 条换成跨分区内容，避免越刷越窄。")
        if save_rate > 0.4:
            plan.append(f"收藏率已达 {save_rate*100:.0f}%：本周先看完收藏夹里的 1 条，再允许新增收藏。")
        if night_cnt:
            plan.append(f"把 {night_hour} 之后的观看压到每晚 1 条以内（现在深夜共 {night_cnt} 条）。")
        else:
            plan.append("深夜时段已经干净，保持住，22:30 后不再开新视频。")
        if len(cats) > 1:
            plan.append(f"本周补 2 条「{low_cat}」的记录（当前占比 {low_pct*100:.0f}%）。")
        plan.append(f"看「{top_cat}」时先关掉推荐位：它已占你 {top_pct*100:.0f}% 的记录，推荐位会继续放大。")
        return resources, plan
