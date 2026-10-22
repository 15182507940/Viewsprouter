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
            f"真实记录事实：\n{ev_mod.to_prompt(ev)}\n"
            f"平台：{'、'.join(ev.get('platforms') or ['bilibili'])}\n"
            f"观看记录 {m.get('history_count', m.get('total', 0))} 条，收藏夹另 {m.get('fav_count', 0)} 条\n\n"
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
                    "4a. 【必须】每条动作都要写清楚「在哪个平台、点哪里、做什么」，"
                    "例如「在B站：我的→设置→播放设置→关掉自动连播」「在抖音长按视频选不感兴趣」；"
                    "平台名从给定事实里的平台字段来；\n"
                    "4b. 不要提「完播率/看完率」，这个数据源拿不到可靠进度；要提专注与停留时长；\n"
                    "4c. 【说人话】禁止出现「信息熵/多样性指数/重复率/熵值」这类术语，"
                    "要换成日常说法（如「你八成时间都在看同一类」「你反复刷同几个UP」）；"
                    "像一个懂行的朋友在给建议，不要像体检报告；\n"
                    "5. 引用 UP 主时只能说「你已看过他 N 条」这类数据里存在的事实，"
                    "严禁猜测他讲什么领域、粉丝多少、是否优质——你不知道这些；\n"
                    "5b. 【平台只能在给定范围内】事实里给的是哪个平台，就只提那个平台，"
                    "严禁提到 B站/抖音 之外的产品（YouTube、小红书、微博、快手、知乎等一律不许出现）；\n"
                    "5c. 收藏夹只知道「条数」，不知道里面是什么题材，禁止说「你收藏的多是搞笑视频」这类编造内容；\n"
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
            if not self._platform_ok(resources, plan, ev):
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

    # 平台别名：只允许出现数据里真实存在的平台
    ALIAS = {
        "bilibili": ["B站", "bilibili", "哔哩哔哩", "B 站"],
        "douyin": ["抖音", "douyin"],
        "抖音": ["抖音"],
    }
    # 数据里没出现的平台一律不许提（含 B站↔抖音 互串）
    KNOWN = ["b站", "哔哩哔哩", "bilibili", "抖音", "douyin", "youtube", "小红书", "微博",
             "快手", "tiktok", "instagram", "twitter", "知乎", "贴吧", "视频号", "西瓜视频"]

    def _platform_ok(self, resources, plan, ev):
        text = json.dumps(resources, ensure_ascii=False) + " ".join(plan)
        low = text.lower()
        allowed = set()
        for p in (ev.get("platforms") or ["bilibili"]):
            allowed.update(a.lower() for a in self.ALIAS.get(p, [p]))
        for name in self.KNOWN:
            if name in low and name not in allowed:
                print(f"[方案] 出现数据里没有的平台「{name}」，回退规则方案")
                return False
        return True

    @staticmethod
    def _parse_json(txt):
        m = re.search(r"\{.*\}", txt or "", re.S)
        if not m:
            return None
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            return None

    # ---------- 规则兜底（说人话 + 落到平台上的具体操作） ----------
    # 平台名、入口路径：决策要在用户真实的 App 里可执行，而不是停在"要专注"这种口号
    PLAT = {
        "bilibili": {"name": "B站", "entry": "我的 → 设置 → 播放设置 → 关掉「自动连播」"},
        "douyin": {"name": "抖音", "entry": "长按视频 → 不感兴趣；设置 → 使用管理 → 开时长提醒"},
        "抖音": {"name": "抖音", "entry": "长按视频 → 不感兴趣；设置 → 使用管理 → 开时长提醒"},
    }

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
        history_cnt = m.get("history_count", total)
        fav_cnt = m.get("fav_count", 0)
        save_rate = m.get("save_rate", 0)

        plat_key = (ev.get("platforms") or ["bilibili"])[0]
        plat = self.PLAT.get(plat_key, self.PLAT["bilibili"])
        name = plat["name"]

        resources = []
        if top_author:
            resources.append({
                "who": f"{name}搜「{top_author}」",
                "what": f"挑他 1 条 20 分钟以上的，一次看完（你已经点过他 {author_cnt} 次）",
                "why": f"他是你重复最多的作者，「{top_cat}」占你 {top_pct*100:.0f}% 的观看",
            })
        else:
            # 抖音等来源没有观看进度，不能说「平均只停留 0 秒」，换成不依赖该字段的理由
            why = (f"你现在每条平均只停留 {avg_watch:.0f} 秒，需要一次完整的注意力"
                   if ev.get("watch_progress_available") and avg_watch
                   else f"「{top_cat}」占你 {top_pct*100:.0f}% 的观看，但多是短切片，需要一次完整的")
            resources.append({
                "who": f"{name}搜「{top_cat}」",
                "what": "按「最多播放」排序，挑 1 条 20 分钟以上的看完",
                "why": why,
            })
        resources.append({
            "who": f"{name}搜「{low_cat}」",
            "what": "按播放量排序，本周挑 3 条，每条看满 20 分钟",
            "why": (f"「{low_cat}」在你 {history_cnt} 条观看里只占 {low_pct*100:.0f}%，是最空的一格"
                    if len(cats) > 1 else "这是你完全没碰过的方向"),
        })
        resources.append({
            "who": f"{name}搜「助眠 / 睡前 30 分钟」",
            "what": "固定一个 25 分钟的轻内容，代替睡前无目的刷",
            "why": f"你 {night_hour} 前后还有 {night_cnt} 条记录，这个时段需要有个替代品",
        })

        plan = []
        # 1. 深夜：给具体开关，不说"要早睡"
        if night_cnt:
            plan.append(f"{name}：{plat['entry']}。你 {night_hour} 前后还有 {night_cnt} 条记录，"
                        f"连播不关，这个数只会往上走。")
        else:
            plan.append(f"深夜已经很干净了，继续保持：{name} 里 22:30 之后不点开首页就行。")

        # 2. 收藏：给收藏夹结构改造方案
        if save_rate > 0.4:
            plan.append(f"收藏率 {save_rate*100:.0f}% 说明你在用「先存下来」代替「现在就看」："
                        f"在{name}新建一个「本周必看」夹，只放 5 条，看完一条才允许加一条。"
                        + (f"（现在收藏夹里另有 {fav_cnt} 条没进过观看记录）" if fav_cnt else ""))
        elif fav_cnt:
            plan.append(f"你收藏夹里有 {fav_cnt} 条是从来没过观看记录的——本周先挑 2 条看完，"
                        f"其余的按「还想不想看」清一遍。")

        # 3. 视野：给搜索入口，而不是泛泛"多看点别的"
        if len(cats) > 1:
            plan.append(f"{name}首页先别点，直接在搜索框搜「{low_cat}」按播放量排序，"
                        f"凑够 2 条完整观看（现在这项占比只有 {low_pct*100:.0f}%）。")

        # 4. 注意力：用平均停留做依据
        if avg_watch and avg_watch < 20:
            plan.append(f"你现在每条平均只停留 {avg_watch:.0f} 秒：这周挑 3 条 10 分钟以上的，"
                        f"一次只开一条，不切走、不退回首页。")

        # 5. 反推荐位
        plan.append(f"想刷「{top_cat}」的时候，从搜索进去挑，别从推荐流里点——"
                    f"推荐位已经把你 {top_pct*100:.0f}% 的时间锁在这一类上了。")
        return resources, plan
