"""search_resources：给出「怎么破」——真实资源 + 动作清单 + 判断内容的通用判据。

产品定位是「信息破茧」，所以这一层不能只输出「关掉自动连播」「开休息提醒」这类
平台设置技巧——那只解决「少刷」，不解决「怎么获取信息」。现在的输出分三块：

1. resources：**真去网上搜来的博主和视频**（creator_hunt），带博主名、主页、
   一条真实视频的标题/时长/播放量和可点链接。以前这里由模型写名字，
   用户一点开就发现查无此人——资源层不许有编造，这是底线。
2. plan：4 条本周动作，至少一条直接落到上面那条真实视频上。
3. method：3 条判断「一条内容值不值得花时间」的通用问题。

模型在这里只做两件事：从真实候选中挑哪几条、以及解释「为什么给你」。
名字、链接、播放量全部来自搜索结果，模型碰不到，所以不会编。
"""
import collections
import random
import json
import os
import re
import time

from .base import Tool
from .make_visuals import norm_plan
from . import evidence as ev_mod
from . import creator_hunt as hunt_mod

# 抖音站内搜索：默认开启。软件会自己拉起独立 profile 的 Chrome/Edge
# （见 douyin_search.ensure_browser），首次需在该窗口登录一次抖音，之后复用。
# 没找到浏览器 / 没登录 / 页面没结果时自动降级只出 B 站，绝不编内容。
# 想彻底关掉这一档，改成 False 即可，_no_douyin() 会在数据出口再拦一道。
ENABLE_DOUYIN = True


def _no_douyin(pool):
    """开关关闭时，剔掉抖音栏与抖音条目。

    保留这道闸是为了：光靠开关挡不住旧缓存、旧报告数据里混进来的抖音内容，
    需要一个能直接单测的数据出口函数；也方便以后一键退回纯 B 站。
    """
    clean = []
    for g in (pool or []):
        if g.get("dy") or str(g.get("platform") or "") == "抖音":
            continue
        items = [it for it in (g.get("items") or [])
                 if not it.get("dy")
                 and str(it.get("platform") or "") != "抖音"
                 and "douyin.com" not in str((it.get("video") or {}).get("url") or "")]
        if items:
            ng = dict(g)
            ng["items"] = items
            clean.append(ng)
    return clean


# 用户提问里的「具体名词」：报告第五节的回答不能只说「已并入方案」，
# 要拿这个词真去 B站 搜一遍，把真视频链接摆出来。
# 只认动词后面的名词，避免把「我想多了解一些信息」里的「信息」当主题去搜。
# 两种句式都要认：
#   「想多了解一些北邮相关的信息」→ 动词 + 名词 + 相关/的
#   「想了解有关 ai 制作游戏的知识」→ 「有关 X 的知识」，X 里常带英文/空格
# 2026-11-24 修：旧版只认第一种，「帮我看看我的B站记录，我像了解有关ai制作游戏的知识」
# 会把「我的B站记录」当成主题（匹配到「看看」），真去搜这个词当然一条都没有，
# 用户就看到「没搜到合格视频」——不是没接上，是抽错了词。
_TOPIC_RE = re.compile(
    r"(?:了解|知晓|知道|搜|搜一下|找|查找|推荐|关注|学习|看看|看一下|研究)"
    r"(?:一些|一下|一点|更多|多)?"
    r"([\u4e00-\u9fa5A-Za-z0-9\s]{2,16}?)"
    r"(?=相关|方面|的|信息|资料|视频|内容|消息|知识|有哪些|怎么样|[，。？！?,、]|$)"
)
_RELATED_RE = re.compile(
    r"(?:有关|关于|关于说|有关说)\s*([\u4e00-\u9fa5A-Za-z0-9\s]{2,16}?)"
    r"(?=的?\s*(?:知识|信息|资料|内容|视频|教程|方向)|[，。？！?,、]|$)"
)
_TOPIC_STOP = {
    "信息", "资料", "视频", "内容", "消息", "数据", "报告", "情况",
    "东西", "这个", "这些", "那些", "一些", "更多", "一下", "相关", "方面",
    "我的", "你的", "什么", "怎么", "怎样", "有没有", "相关的内容",
    "几个博主", "博主", "up主", "UP主", "老师", "老师好", "作品", "东西", "方向",
    "b站记录", "B站记录", "我的b站记录", "我的B站记录", "观看记录", "我的观看记录",
    "b站", "B站", "我的b站", "记录", "知识", "有关", "关于",
}
# 只含这些字的一律不是主题（「我的」「看看」「一下」之类）
_NOUN_NOISE = re.compile(r"^[\s的了和在把我你他她它这那某个是有所很就都也还而及与]+$")


def _clean_topic(t):
    t = re.sub(r"\s+", "", str(t or "")).strip("的了和在把")
    if _NOUN_NOISE.match(t):
        return ""
    if len(t) < 2 or len(t) > 16 or t in _TOPIC_STOP:
        return ""
    # 「我的B站记录」这类元话题（在说数据本身，不是在说兴趣）也要挡掉
    if any(x in t for x in ("我的B站", "我的b站", "观看记录", "B站记录", "b站记录")):
        return ""
    return t


def question_topics(asks):
    """从用户诉求里抽出可以直接拿去搜索的名词，返回 [(原问题, 主题)]。

    一条问题最多给一个主题：先找「有关 X 的知识」这种最明确的结构，
    再退回「想了解 X」。两者都抽不到才放弃，绝不用「我的B站记录」这种
    元话题去搜——搜不到还会让用户以为功能没接上。
    """
    out = []
    for a in asks or []:
        q = str(a).strip()
        if not q:
            continue
        topic = ""
        for rx in (_RELATED_RE, _TOPIC_RE):
            for m in rx.finditer(q):
                got = _clean_topic(m.group(1))
                if got:
                    topic = got
                    break
            if topic:
                break
        if topic:
            out.append((q, topic))
    return out


def attach_douyin(pool, dy_rows, kp):
    """把抖音候选按关键词挂回资源池对应栏；返回 (挂上条数, 丢掉条数)。

    2026-11-15：抖音条目不再单独成块。搜索页 hook 会把「相关推荐 / 猜你
    喜欢」一起收进来，所以这里必须逐条复核标题真的出现该词；对不上就丢，
    宁缺毋滥，不硬塞内容。质量筛（时长 / 点赞 / 反整活反带货）已在采集侧
    douyin_search._ok() 做过，这里不重复叠加，免得两套筛子把正常教学片误杀。
    每栏最多 1 条抖音，别把 B 站代表作挤掉。
    """
    by_word = {}
    for g in (pool or []):
        if g.get("keyword") and g.get("label"):
            by_word.setdefault(str(g["label"]), g)
    # 同一个词常有好几条候选：优先留「讲清楚一件事」的那条（教学 / 解析 /
    # 原理 / 科普 / 攻略…），别把打一局的录屏排在教程前面。
    pending = {}
    for r in dy_rows or []:
        w = str(r.get("kw") or "").strip()
        if not w or w not in by_word:
            continue
        title = str((r.get("video") or {}).get("title") or "")
        if not kp.match(w, title):
            continue
        score = sum(1 for m in kp.KW_GOOD_MARK if m in title)
        if w not in pending or score > pending[w][0]:
            pending[w] = (score, r)
    attached = 0
    for w, (_score, r) in pending.items():
        g = by_word[w]
        items = list(g.get("items") or [])
        if any(x.get("dy") for x in items):
            continue
        g["items"] = items + [r]
        attached += 1
    return attached, len(dy_rows or []) - attached

# 平台入口只能写这些，且只写「大致在哪」，不写死菜单层级——
# 各 App 版本一换菜单就搬，写死了第二天就是错的信息，比不写更糟。
PLATFORM_HINT = {
    "bilibili": "B站：设置里有「播放设置」（自动连播开关在那一带），「稍后再看」相当于第二个收藏夹，"
                "长按视频卡片有「不感兴趣」。不确定具体层级时只写动作，不要编菜单名。",
    "douyin": "抖音：设置里「使用管理」一带是时间管理，长按视频有「不感兴趣」，"
              "「我」页可以看自己的收藏。不确定具体层级时只写动作，不要编菜单名。",
}

# 四条动作必须覆盖不同毛病，否则就是同一句话换四种说法。
# 关键词只放「表征这个毛病本身」的词：不能放「20 分钟」「看完」这类动作细节，
# 否则任何具体建议都会命中，校验会误杀（实测把 3 条好方案判成重复）。
THEME_GROUPS = {
    "深夜": ("深夜", "半夜", "睡前", "凌晨", "夜里", "熬夜", "床上"),
    "收藏": ("收藏", "稍后再看", "存下来", "存了"),
    "视野": ("分区", "品类", "换一类", "没碰过", "别的区", "新鲜方向", "太窄"),
    "注意力": ("专注", "注意力", "切走", "快进", "一口气"),
}


# 深夜时刻：不能只靠关键词，方案里更常写成「22:00 到 02:00」这种时刻区间
NIGHT_RE = re.compile(r"(2[0-3]|[01])[:：]\d{2}|凌晨|深夜|半夜|睡前|夜里|熬夜|床上")

# 主推的收藏率门槛。低于它说明「看完的人并不觉得值得存」——
# 百万播放只有 0.5% 收藏的，多半是猎奇、时评或标题党，撑不起「破茧」。
# 1% 是实测出来的线：全部桥接关键词在 1% 以上仍有 118 位合格作者，
# 每个方向至少留 3 个候选，不会把池子抽干。
MIN_FAV_RATE = 0.01
# 第二站是「看深一层」，时长动辄二三十分钟——只有真的讲透了，人才会存下来。
# 实测这一档里收藏率 1% 左右的常常是「阅兵 + 制造业升级」这类时评，
# 播放高、留不下东西；把门槛提到 1.5%，长片才真的是长知识。
MIN_FAV_RATE_DEEP = 0.015

# 资源池的门槛比路线松一档：池子是「地图」，宁可多铺两个领域，
# 也不要因为一个硬指标把整栏砍掉。粉丝线从 10 万降到 3 万——
# 5 万粉以下的垂类作者往往正是「被算法漏掉的」那一批，
# 卡在 10 万等于把池子又交还给头部。
POOL_MIN_PLAY = 300000
POOL_MIN_FANS = 30000
POOL_HEAD_FANS = 500000      # 这一档以上算「标杆」，每领域只放 1 位


def _age_text(pub):
    """把接口给的 Unix 发布时间翻成人话：「3 天前发布 / 5 个月前发布 / 3 年前发布」。

    pubdate 从 B站 接口一路传到了 video 里，以前报告只显示笼统的「近日发布」，
    用户根本看不出这条到底是新片还是六年前的老片——时效性等于没做。
    """
    try:
        pub = int(pub or 0)
    except (TypeError, ValueError):
        return ""
    if pub <= 0:
        return ""
    days = max(0, (int(time.time()) - pub) // 86400)
    if days == 0:
        return "今天发布"
    if days < 30:
        return f"{days} 天前发布"
    if days < 365:
        return f"{max(1, days // 30)} 个月前发布"
    return f"{days // 365} 年前发布"


def _themes(plan):
    hit = {}
    for i, p in enumerate(plan):
        for name, kws in THEME_GROUPS.items():
            if name == "深夜":
                if NIGHT_RE.search(p):
                    hit.setdefault(name, []).append(i)
                continue
            if any(k in p for k in kws):
                hit.setdefault(name, []).append(i)
    return hit


class SearchResources(Tool):
    name = "search_resources"
    display_name = "破壁方案"
    category = "生成"
    # workspace/session_id 是 11-24 加的依赖。为了不让老脚本/测试桩/外部插件
    # 只给 llm+default_path 时整套工具被 registry 跳过，这里仍声明老依赖，
    # 新依赖从参数里取，缺失时退回 default（反馈文件读不到 = 无反馈，行为等同改动前）。
    needs = ("llm", "default_path")
    description = ("按用户缺的方向去 B站 真搜博主和视频（带真实链接、时长、播放量），"
                   "再配 4 条本周动作与 3 条判断标准。资源不是生成的，模型只负责挑选和解释")
    parameters = {
        "metrics": {"type": "object", "description": "五项指标"},
        "identity": {"type": "string", "description": "用户身份描述"},
        "path": {"type": "string", "description": "观看记录 CSV 路径，用于引用真实数据"},
        "asks": {"type": "array", "description": "用户在检测前提出的问题/要求；会按问题里的具体名词真搜一批视频，供报告的「回应你的问题」引用。可不传，后端会自动带上"},
        "dialog": {"type": "array", "description": "检测前的对话记录 [{role,content}]，用于让破壁动作贴着用户自己说过的话写。可不传，后端会自动带上"},
    }

    def __init__(self, llm=None, default_path=None, workspace=None, session_id=None):
        self.llm = llm
        # 模型不传 path 时用它兜底：没有原始记录，方案会退化成「多接触新东西」这种空话
        self.default_path = default_path
        # 【反馈闭环】按会话读「有用/没用」，只影响排序，不动候选来源
        self.workspace = workspace
        self.session_id = session_id

    def run(self, metrics=None, identity="", path="", asks=None, dialog=None, **_):
        metrics = metrics or {}
        path = (path or "").strip()
        if not path or not os.path.exists(path):
            path = self.default_path if (self.default_path and os.path.exists(self.default_path)) else ""
        ev = ev_mod.build(path, metrics)

        # ① 真去网上找：这一步拿回来的是真人、真视频、真链接
        real, extras, pool, diag = self._hunt(metrics, ev, identity)

        off = bool((diag or {}).get("offline"))
        reqs = int((diag or {}).get("requests") or 0)
        # 三种来源：断网 / 全命中缓存 / 真联网。缓存也是真数据，但不能说成「现场搜的」。
        kind = "offline" if off else ("cache" if reqs == 0 else "live")
        head = {"offline": "本地种子缓存（本次没连上外网）",
                "cache": "本地缓存",
                "live": "联网抓取"}[kind]
        # 时效性分三路落地，缺一路都不算「这次真的联网看过今天」：
        #   ① fresh = 本轮搜到的「近半年发布、质量已验证」的新片（报告里单列一块）
        #   ② 破茧方向热点：新片优先，常青兜底且明确标出年龄
        #   ③ 全站热榜：按画像分「破茧/常看/无关」，模型语义精判 + 写 why
        # fresh_picks 只读本轮搜索的内存快照，断网时也能从种子缓存里挑，
        # 所以故意放在 if not off 外面。
        dirs = (diag or {}).get("directions", []) or []
        try:
            fresh = hunt_mod.fresh_picks(dirs)
        except Exception as e:
            print(f"[资源] 近期上新筛选失败：{type(e).__name__}: {e}")
            fresh = []
        hot = []
        if not off:
            try:
                break_topics = [str(d.get("label") or d.get("kw") or "") for d in dirs]
                seen_topics = [str(c) for c, _ in (ev.get("top_categories") or [])]
                # ① 破茧方向：真新片排前，老片标「常青」，不再冒充近期热点
                hot = hunt_mod.direction_hotspots(dirs, fresh=fresh)
                # ② 全站热榜：规则先粗分，模型再语义精判
                ranking = hunt_mod.hot_ranking(break_topics=break_topics, seen_topics=seen_topics)
                if ranking and self.llm and not getattr(self.llm, "mock", False):
                    ranking = self._llm_rank_hot(ranking, ev, identity, break_topics, seen_topics)
                hot.extend(ranking)
                # 统一排序：破茧 > 常看 > 无关，重新编号
                order = {"破茧": 0, "常看": 1, "无关": 2}
                hot.sort(key=lambda h: order.get(h.get("kind"), 2))
                for k, h in enumerate(hot):
                    h["rank"] = k + 1
            except Exception:
                hot = []
        if real:
            # ② 模型只在真实候选里挑选并解释；挑不出来就用规则排序（仍然是真数据）
            if self.llm and not getattr(self.llm, "mock", False):
                for attempt in range(2):
                    got = self._llm_plan(metrics, identity, ev, real,
                                         strict=(attempt > 0), dialog=dialog)
                    if got:
                        plan, check, method = got
                        source = f"{head} + 模型排布动作"
                        break
                else:
                    plan, check, method = self._rule_plan(metrics, ev, real)
                    source = f"{head} + 规则排布动作"
            else:
                plan, check, method = self._rule_plan(metrics, ev, real)
                source = f"{head} + 规则排布动作"
            resources = [self._to_resource(r, cached=(kind != "live"), kind=kind) for r in real]
            # 备选：这次一共检索到的人不止 3 个，其余按方向留着，用户想换一批时有得换
            resources += [self._to_resource(c, alt=True, cached=(kind != "live"), kind=kind)
                          for c in extras]
        else:
            # ③ 没网/被风控/缓存为空：退到「关键词指路」，并如实标注未联网
            resources, plan, check, method = self._rule_recommend(metrics, ev)
            source = "未联网：给出搜索关键词与动作"
            pool = []

        # 资源池：只按用户给的那批关键词分栏，8 大类每类都有真视频。
        # 放在 if real / else 之后，连「没联网 → pool=[]」这条极端路径也接得住：
        # keyword_pool 会退回随包真实视频快照，不编内容、不画空栏、不跨领域借位。
        try:
            from . import keyword_pool as _KP
        except ImportError:
            import keyword_pool as _KP
        try:
            pool = _KP.build(ev)
            print(f"[资源] 关键词资源池：{len(pool)} 栏 / "
                  f"{sum(len(g['items']) for g in pool)} 条真视频")
        except Exception as e:
            print(f"[资源] 关键词资源池失败：{type(e).__name__}: {e}")
            pool = []

        # ② 同一批关键词，抖音站内也搜一遍。不读收藏 / 观看历史，
        # 搜索请求由抖音页面自己发（签名也由页面补），我们只读已经收到的结果。
        # 浏览器由 douyin_search 自己拉起，连不上就快速降级，不拖慢主流程。
        #
        # 2026-11-15：抖音条目不再单独倒进一个「抖音·关键词搜索」大锅。
        # 搜索页 hook 会把「相关推荐 / 猜你喜欢」一起收进来，旧版全量展示，
        # 于是健身词下出现《第五人格》整活、20 秒碎片、2260 赞的路人片——
        # 用户说的「低质量且分类杂乱」就是这么来的。现在每条都必须：
        #   ① 用 keyword_pool.match 复核标题里真的出现这个关键词
        #   ② 过一遍与 B 站同口径的垃圾词 / tag 堆砌 / 时长 / 点赞门槛
        #   ③ 挂回它自己的那个关键词栏，和 B 站条目并列、标抖音徽标
        # 挂不上就丢掉，宁缺毋滥，绝不为了「有抖音」硬塞内容。
        # MOCK 模式（跑测试）绝不能拉浏览器：会弹出抖音窗口，而且无头环境里
        # 会一直等设备响应，整个测试卡几分钟。这里直接跳过，只出 B 站资源。
        _mock = hunt_mod._mock_mode()
        dy_diag = {"tried": 0, "got": 0, "raw": 0, "attached": 0,
                   "dropped": 0, "enabled": ENABLE_DOUYIN and not _mock,
                   "browser": "",
                   "reason": "" if ENABLE_DOUYIN and not _mock
                   else ("MOCK 模式不拉抖音浏览器" if _mock else "抖音采集已关闭")}
        if ENABLE_DOUYIN and not _mock:
            try:
                from . import douyin_search as _DS
                # 和资源池用同一批词，每大类取一个，最多 6 个摊在不同类目里。
                words, seen_g = [], set()
                for c in (_KP.cards(ev, per_group=3) or []):
                    g = str(c.get("group") or "")
                    if g in seen_g:
                        continue
                    w = str(c.get("word") or "").strip()
                    if w:
                        seen_g.add(g)
                        words.append(w)
                    if len(words) >= 6:
                        break
                if not words:
                    words = [str(g.get("label") or "") for g in (pool or [])[:2]
                             if g.get("label")]
                dy_rows, _why = _DS.collect(words)
                dy_diag.update({"tried": (_why or {}).get("tried", 0),
                                "raw": len(dy_rows),
                                "browser": (_why or {}).get("browser", ""),
                                "reason": (_why or {}).get("reason", "")})
                attached, dropped = attach_douyin(pool, dy_rows, _KP)
                dy_diag.update({"got": attached, "attached": attached,
                                "dropped": dropped})
                print(f"[资源] 抖音：抓到 {len(dy_rows)} 条候选，"
                      f"按词复核后挂进树枝 {attached} 条")
            except Exception as e:
                dy_diag["reason"] = "%s: %s" % (type(e).__name__, str(e)[:100])

        # 开关关掉时，不管上游缓存 / 旧报告数据里混进什么，都在数据出口
        # 再拦一道，保证池子里不出现抖音栏与抖音条目。
        if not ENABLE_DOUYIN:
            pool = _no_douyin(pool)
        # 【反馈闭环】把用户上次点的「有用/没用」作用到排序：有用靠前、没用靠后。
        # 只在出口重排，不删条目、不改来源，报告里仍能核对每条是真搜还是补位库。
        votes = {}
        try:
            from . import resource_feedback as _RF
            votes = _RF.load(self.workspace, self.session_id)
            pool = _RF.apply(pool, votes)
            if votes:
                print(f"[资源] 按本会话反馈重排：{len(votes)} 条投票")
        except Exception as e:
            print(f"[资源] 反馈读取失败（不影响报告）：{type(e).__name__}: {e}")
        # ③ 用户问到的具体东西（「北邮」「考研」…）单独真搜一次。
        #    前面的 hunt()/pool 是按「破茧方向」搜的，用户的问题不一定在里面；
        #    不补这一路，报告的「回应你的问题」只能回一句「已并入方案」。
        question_hits = []
        for q, topic in question_topics(asks):
            try:
                # 交给模型自己改写搜索词、自己判断相关性；规则只在 MOCK/异常时兜底
                vids = hunt_mod.topic_hits(topic, llm=self.llm, question=q)
            except Exception as e:
                print(f"[资源] 问题主题「{topic}」检索失败：{type(e).__name__}: {e}")
                vids = []
            # 试过的搜索词要带出来：没结果时报告得说清楚试了什么，
            # 而不是只甩一句「没搜到」让用户觉得软件很蠢。
            tried = []
            try:
                tried = hunt_mod._fallback_queries(topic)
            except Exception:
                tried = [topic]
            question_hits.append({
                "q": q, "topic": topic, "videos": vids, "tried": tried,
                "offline": bool((diag or {}).get("offline")),
            })
            print(f"[资源] 问题「{topic[:12]}」：搜到 {len(vids)} 条真视频")
            # 【个性化优先】把这条真搜结果直接做成资源池的第一栏：
            # 用户点名想了解的东西，不能只躺在第五节的链接块里，
            # 资源池（用户实际会翻的那节）也得第一个就看到它。
            # 条目沿用 keyword_pool 的同形结构，渲染层的来源徽标照常工作。
            if vids:
                group = {"label": topic, "gate": topic, "group": "你的问题",
                         "anchor": True, "keyword": True, "hit": True,
                         "personal": True, "items": []}
                for v in vids[:4]:
                    bvid = str(v.get("url") or "").split("/")[-1]
                    group["items"].append({
                        "who": v.get("author") or "",
                        "mid": v.get("mid") or "",
                        "space": v.get("space") or "",
                        "fans_text": "",
                        "proof": "你点名想了解的",
                        "seed": False, "keyword": True, "personal": True,
                        "video": {
                            "title": v.get("title") or "",
                            "url": v.get("url") or "",
                            "duration": v.get("duration") or "",
                            "play_text": v.get("play_text") or "",
                            "bvid": bvid,
                        },
                    })
                pool.insert(0, group)

        pool_n = sum(len(g["items"]) for g in (pool or []))
        return {
            "ok": True,
            "summary": f"{source}：{len(real)} 位博主"
                       + (f"（另备选 {len(extras)} 位）" if extras else "")
                       + (f"，资源池 {pool_n} 条 / {len(pool)} 组关键词" if pool else "")
                       + f" + {len(plan)} 条动作"
                       + (f"；按提问另搜 {sum(len(h['videos']) for h in question_hits)} 条" if question_hits else ""),
            "data": {"resources": resources, "plan": plan, "check": check,
                     "method": method, "source": source, "pool": pool,
                     "hot": hot, "fresh": fresh, "question_hits": question_hits,
                     "hunt": {"directions": (diag or {}).get("directions", []),
                              "offline": (diag or {}).get("offline", False),
                              "fetched": len(real), "douyin": dy_diag}},
            "artifacts": [],
        }

    # ---------- 联网抓取 ----------
    def _hunt(self, m, ev, identity):
        """抓一批真实视频 → 反推博主 → 排掉你看过的人（供第五节动作清单使用）。

        这里抓的是旧版路线用的那批视频，2026-11-15 起报告已不再展示那条路线，
        但第五节的动作清单仍拿它当素材。资源池改由 keyword_pool.build() 单独
        按关键词建（不跨领域），两件事彻底分开，避免「穿搭栏里挂社会学」这类错位。
        """
        try:
            hunt_mod.reset()
            dirs = hunt_mod.directions(ev, m, identity)
            if not dirs:
                return [], [], [], {}
            exclude = set(ev.get("authors_all") or [])
            exclude.update(a for a, _, _ in (ev.get("top_authors") or []))
            cands = hunt_mod.hunt(dirs, exclude=exclude, per_dir=3)
            if not cands:
                return [], [], [], {"directions": dirs, **hunt_mod.status()}
            # 搜空的那一站换方向重搜：不修的话，_select 只能用别方向的人补位，
            # 报告里就是「第二站·看深一层」配一条二战视频。
            cands = list(cands)
            dirs, cands = hunt_mod.repair_dirs(
                dirs, cands, exclude=exclude,
                seed=f"{identity}|{ev.get('total')}")
            quotas = {d["step"]: d.get("need") or 2 for d in dirs if d.get("step")}
            labels = {d["step"]: d.get("step_label", "") for d in dirs if d.get("step")}
            picks = self._select(cands, m, ev, identity, quotas=quotas, step_labels=labels)
            chosen = {c["who"] for c in picks}
            # 备选留 8 位：用户想换一批、或者主推里有人不合口味时，还有得挑
            extras = [c for c in cands if c["who"] not in chosen][:8]

            # ② 资源池不再在这里建。2026-11-14 起它只按用户给的关键词分栏
            #    （keyword_pool.build），不铺学科方向、不把别领域的人挂到熟词下。
            #    这里省下十几个方向的请求，也让「资源池莫名其妙跨领域」彻底没有入口。
            # 记下这一轮真正推出去的人：下次重跑，这批人自动往后站。
            hunt_mod.seen_mark(picks + extras)
            return picks, extras, [], {"directions": dirs, **hunt_mod.status()}
        except Exception as e:
            print(f"[资源] 抓取失败，退回关键词方案：{type(e).__name__}: {e}")
            return [], [], [], {"directions": [], "offline": True}

    def _pool(self, cands, taken, max_groups=14, seed=""):
        """按领域分组，每个领域留几位。过不了质量线的领域整个不出现——
        「某个领域只有一条猎奇片」比「这个领域没有」更糟。

        每组建制：1 位标杆 + 1-2 位腰部。
        全给头部，又变成「人人都知道的那几个」；全给腰部，用户心里没底、
        不敢点开。1+2 的组合既给参照，又给新鲜感。
        """
        groups = collections.OrderedDict()
        for c in cands:
            if c.get("who") in taken:
                continue
            s = c.get("sample") or {}
            # L1 放宽档抓到的候选：同一套池子里按对应地板走，
            # 否则刚放宽出来的真内容会在这一层又被原门槛整批砍掉。
            rx = bool(c.get("relaxed"))
            min_rate = hunt_mod.RELAX_MIN_FAV_RATE if rx else MIN_FAV_RATE
            min_play = hunt_mod.RELAX_MIN_PLAY if rx else POOL_MIN_PLAY
            min_fans = hunt_mod.RELAX_MIN_FANS if rx else POOL_MIN_FANS
            if (s.get("fav_rate") or 0) < min_rate:
                continue
            if (s.get("play") or 0) < min_play:
                continue
            # 池子是用来「挑人」的，粉丝太少会显得小众——这正是上一版的毛病。
            # 没有粉丝数据（断网且种子缓存也没覆盖）时放行，不因为查不到就排除人。
            if (c.get("fans") or 0) and c["fans"] < min_fans:
                continue
            label = c.get("direction") or c.get("kw") or "其他"
            groups.setdefault(label, []).append(c)
        order = [name for _, name in hunt_mod.FRAMES]
        out = []
        for label, items in groups.items():
            if not items:
                continue
            items.sort(key=lambda c: -c.get("score", 0))
            top = [c for c in items if (c.get("fans") or 0) >= POOL_HEAD_FANS]
            rest = [c for c in items if (c.get("fans") or 0) < POOL_HEAD_FANS]
            picked, seen_mid = [], set()
            if top:
                picked.append(top[0])          # 标杆固定：这栏有个「参照物」
                seen_mid.add(top[0].get("mid"))
            # 腰部按画像抽：先把够格的排前面取 6 个，再用画像指纹打散取 2 个。
            # 固定取前 2 个的话，换个用户打开还是同两个人——「每个报告都一样」
            # 说的就是这件事。同一个人重跑 seed 不变，名单仍然稳定。
            rest = rest[:6]
            if seed and len(rest) > 2:
                random.Random("pool|" + str(seed) + "|" + label).shuffle(rest)
            for c in rest:
                if len(picked) >= 3:
                    break
                if c.get("mid") in seen_mid:
                    continue
                picked.append(c)
                seen_mid.add(c.get("mid"))
            # 一个人也保留：严格白名单之后，有些领域真的只有一位合格博主。
            # 把这一栏砍掉，用户连「这个方向存在」都不知道——
            # 而破茧最要紧的恰恰是让他看见「原来还有这个方向」。
            if not picked:
                continue
            rows = []
            for c in picked[:3]:
                r = self._to_resource(c)
                v = r.get("video") or {}
                rows.append({
                    "who": r.get("who", ""), "mid": c.get("mid") or "",
                    "fans_text": r.get("fans_text", ""),
                    "space": r.get("space", ""), "proof": r.get("proof", ""),
                    "video": {k: v.get(k) for k in
                              ("title", "url", "duration", "play_text", "fav_text", "fav_rate")},
                })
            # 用这一栏最好那位的分数排序：报告是从上往下读的，
            # 第一栏的质量决定他会不会继续往下翻。原来按 FRAMES 固定顺序排，
            # 两份不同画像的报告开头永远是「物理、气候、生物」同一串。
            # 锚点栏（熟词当门牌）在同等质量下优先露面：它们走的是
            # WEAK_DIRS 的窄方向，常只有 1-2 位合格博主，分数比不过供给稳的
            # 老方向；不加权会被 out[:max_groups] 整批截掉，等于白改。
            # 只给 1.15 倍，质量明显差的仍排在后面，不会把烂内容顶到第一。
            is_anchor = any(c.get("anchor") for c in items)
            out.append({
                "label": label, "items": rows,
                "gate": next((c.get("gate") for c in items if c.get("gate")), ""),
                "anchor": bool(is_anchor),
                "_best": max((c.get("score") or 0) for c in items)
                         * (1.15 if is_anchor else 1.0),
            })
        out.sort(key=lambda g: (-g["_best"],
                                order.index(g["label"]) if g["label"] in order else 99))
        for g in out:
            g.pop("_best", None)
        return out[:max_groups]

    def _select(self, cands, m, ev, identity, quotas=None, step_labels=None, need=5):
        """从真实候选里挑出主推：模型当裁判排序，规则保证每站名额。

        模型只输出下标和一句 why，不输出任何名字——所以即使它判断跑偏，
        也不会编出不存在的 UP 主。但「每站各几条」不给模型定，因为模型
        经常挑回三条同类型的长视频，看着像三个建议其实是一个。
        """
        quotas = dict(quotas or {})
        step_labels = dict(step_labels or {})
        if not quotas:
            quotas = {1: min(2, need)}
        total_need = min(need, sum(quotas.values()) or need)
        # 某个方向确实没合格内容时，补位的人接着空出来的台阶站——
        # 否则他会被标成「备选方向」，路径上凭空少一站。
        free_steps = sorted(quotas)

        # ── 模型排序（不是挑选）：按「让他愿意点开并看完」排优先级 ──
        order, whys = [], {}
        if self.llm and not getattr(self.llm, "mock", False) and len(cands) > 1:
            facts = ev_mod.to_prompt(ev)
            rows = []
            for i, c in enumerate(cands):
                s = c["sample"]
                rows.append(f'{i}. {c["who"]}（粉丝 {c.get("fans_text") or "未知"}）'
                            f'｜《{s["title"]}》｜{s["duration"]}｜{s.get("play_text", "")}播放'
                            f'｜收藏 {s.get("fav_text", "0")}｜{s.get("typename", "")}'
                            f'｜{_age_text(s.get("pubdate")) or "发布时间未知"}'
                            f'｜站：{c.get("step_label") or c.get("direction") or ""}')
            try:
                resp = self.llm.chat([
                    {"role": "system", "content": (
                        "你在帮一个年轻人挑「破茧」要看的博主和视频。下面是真实搜索到的 B站 内容，"
                        "带作者、粉丝量、标题、时长、播放量、收藏量、分区。\n"
                        f"任务：把它们按「他会愿意点开、而且能看完」从高到低排序，最多 {len(cands)} 条。\n"
                        "判断标准（按重要性）：\n"
                        "0. **先看方向对不对**：每条都标了它属于哪个方向，这条视频必须真的在讲那个方向。\n"
                        "   标题里有那个词但讲别的东西，一律排到最后——不管播放量多高。例如：\n"
                        "   标「战争史」却是《一口气看完那些男生必看的二战电影》（影评盘点）→ 跑题；\n"
                        "   标「汽车工程」却是《流浪地球苏拉威西转向发动机复刻》（电影道具）→ 跑题；\n"
                        "   标「逻辑与推理」却是《由户型图推理出命案》（推理小说解说）→ 跑题。\n"
                        "   这类内容会把「换一副眼镜」变成「换个题材继续爽」，是最需要避免的错。\n"
                        "1. 能一口气看完：10-30 分钟最好；超过 45 分钟要有「系列/分集」的由头；"
                        "不要合集搬运、不要影视解说、不要情绪向时评（「不如」「痛」「正在毁掉」这类）；\n"
                        "2. 有真东西：原理、工程、考据、一手记录；看完能复述出来；\n"
                        "3. 这个人值得订阅：粉丝量、收藏率说明他稳定产出，不是靠一条爆款；\n"
                        "4. 站在不同台阶上：不要一整排都是同一种深度。\n"
                        "5. 同等质量下优先近期发布的：每条都标了发布时间，"
                        "别让整条路全是三五年前的老片；但也不许为了新而选播放收藏明显不够的。\n"
                        "每条写一句 why：为什么这条给他——必须挂他自己的数据"
                        "（他的条数、几点刷、多长、几个作者、收藏几次），20 字以内，不要形容词。\n"
                        '只输出 JSON：{"picks":[{"i":0,"why":""},{"i":3,"why":""}]}'
                    )},
                    {"role": "user", "content": "\n".join(rows) + "\n\n" + facts},
                ], temperature=0.3)
                data = self._parse_json(resp.get("content") or "")
                for p in (data or {}).get("picks") or []:
                    try:
                        i = int(p.get("i"))
                    except Exception:
                        continue
                    if not (0 <= i < len(cands)) or i in order:
                        continue
                    order.append(i)
                    why = str(p.get("why") or "").strip()
                    if 8 <= len(why) <= 40:
                        whys[i] = why
            except Exception as e:
                print(f"[资源] 排序失败，用规则排序：{type(e).__name__}")

        # ── 组装：模型序在前，未提到的按分数补在后面 ──
        ranked = [cands[i] for i in order]
        ranked += [c for c in sorted(cands, key=lambda x: -x.get("score", 0))
                   if c not in ranked]

        picked, seen = [], set()

        # 收藏率是「值不值得看」最硬的信号：它要求「看完 + 主动存下来」。
        # 实测百万播放的内容收藏率普遍 1.5%-4%，低于 0.8% 的基本是猎奇/时评——
        # 看完就过，留不下东西。这类可以当备选，但不占主推的名额。
        def _solid(c, step=0):
            rate = (c.get("sample") or {}).get("fav_rate", 0)
            return rate >= (MIN_FAV_RATE_DEEP if step == 2 else MIN_FAV_RATE)

        # ① 按站分配，只收合格候选
        for step, quota in sorted(quotas.items()):
            got = 0
            for c in ranked:
                if got >= quota:
                    break
                if c.get("step") != step or c["who"] in seen or not _solid(c, step):
                    continue
                picked.append(dict(c))
                seen.add(c["who"])
                got += 1
        # ①b 这一站只有收藏率略低的候选时，用它，别空着等别方向的人来占。
        #    对路线来说「方向对」比「收藏率高 0.3 个百分点」重要——
        #    站名是用户判断这一步在干什么的唯一线索，方向错了整条路的坡度就断了。
        for step, quota in sorted(quotas.items()):
            if sum(1 for c in picked if c.get("step") == step) >= quota:
                continue
            # 退而求其次也要挑这一站里最值得存的：按收藏率排，
            # 不是按模型给的顺序——模型看的是「贴不贴题」，收藏率看的是「留不留得住」。
            pool_step = [c for c in ranked if c.get("step") == step and c["who"] not in seen]
            if not pool_step:
                continue
            pool_step.sort(key=lambda c: (-(c.get("sample") or {}).get("fav_rate", 0),
                                          -c.get("score", 0)))
            picked.append(dict(pool_step[0]))
            seen.add(pool_step[0]["who"])
        # ② 名额不够时先跨领域补合格的——视野宽比站数齐更重要。
        #    某个方向确实没有好内容（比如考古区全是未解之谜），不该硬塞一条凑数。
        #    补位的人只接「还没填满的台阶」，不能抢已占的站。
        free_steps = [s for s in sorted(quotas)
                      if sum(1 for c in picked if c.get("step") == s) < quotas[s]]
        # 补位优先找「还没出现过的方向」：某个站搜空了，如果随手抓一个同方向的人
        # 顶上去，报告里就会出现「第三站战争史、第五站战争史」——
        # 看着像五站，其实只有四扇门。
        dirs_used = {c.get("direction") for c in picked}
        fill = sorted(ranked, key=lambda c: (c.get("direction") in dirs_used,
                                             -c.get("score", 0)))
        # 两轮：第一轮只给「还没出现过的方向」，第二轮才允许重复。
        # 只排一次序不够——补进去一个人之后 dirs_used 没更新，
        # 下一个还是同一个方向，报告里就出现「第二站战争史、第三站战争史」。
        for strict in (True, False):
            for c in fill:
                if len(picked) >= total_need:
                    break
                if c["who"] in seen or not _solid(c):
                    continue
                d = c.get("direction")
                if strict and d and d in dirs_used:
                    continue
                c = dict(c)
                st = c.get("step") or 0
                # 他原来的站已经有人了（或这个方向根本没有台阶），就把他挪到空出来的站上，
                # 否则会出现「第三站两个人、第四站空着」的错位。
                if st and sum(1 for x in picked if x.get("step") == st) >= quotas.get(st, 99):
                    st = 0
                if not st and free_steps:
                    st = free_steps.pop(0)
                    # 原方向这次真的一条都没捞到时，站名就说实话（用他自己的方向），
                    # 而不是把「看深一层」贴在一段不相干的内容上。
                    planned = next((x.get("direction") for x in cands
                                    if x.get("step") == st), "")
                    if planned and d and d != planned:
                        c["step_label"] = f"第{st}站 · {d}"
                        c["aim"] = "原来的方向这次没搜到能看的内容，先换个方向把这个入口打开"
                    else:
                        c["step_label"] = step_labels.get(st, "")
                    c["step"] = st
                    c["step_filled"] = True      # 标记：这个站是补位来的，不是原方向
                picked.append(c)
                seen.add(c["who"])
                if d:
                    dirs_used.add(d)
        # ③ 实在凑不满（候选池本来就小），才放宽收藏率
        for c in ranked:
            if len(picked) >= total_need:
                break
            if c["who"] in seen:
                continue
            picked.append(dict(c))
            seen.add(c["who"])
        picked.sort(key=lambda c: c.get("step") or 9)

        # 把模型写的 why 挂回去（用 who 对齐，避免列表里 `in` 比较失真）
        for c in picked:
            for i, src in enumerate(cands):
                if src["who"] == c["who"] and i in whys:
                    c["_pick_why"] = whys[i]
                    break
        return picked[:total_need]

    @staticmethod
    def _to_resource(c, alt=False, cached=False, kind="live"):
        """把抓取结果整理成报告/前端统一使用的资源结构。

        kind 区分三种来源，报告导语要按它说实话：
          live    = 这次真发请求抓的
          cache   = 全部命中本地缓存（7 天内的真数据，没重新请求）
          offline = 网络不通，用的是随包种子缓存
        """
        s = c.get("sample") or {}
        try:
            pub = int(s.get("pubdate") or 0)
        except (TypeError, ValueError):
            pub = 0
        age_days = max(0, (int(time.time()) - pub) // 86400) if pub > 0 else -1
        mins = round((s.get("sec") or 0) / 60)
        play = s.get("play") or 0
        play_txt = s.get("play_text") or (f"{play / 10000:.0f} 万" if play >= 10000 else str(play))
        fav = s.get("fav") or 0
        fav_txt = s.get("fav_text") or ""
        rate = s.get("fav_rate") or 0
        # 社会证明：粉丝量 + 播放 + 收藏率，三个数一起才让人相信「这个值得点」
        proof = " · ".join(x for x in [
            f"粉丝 {c['fans_text']}" if c.get("fans_text") else "",
            f"{play_txt}播放",
            f"收藏 {fav_txt}（{rate * 100:.1f}%）" if fav and rate else "",
        ] if x)
        return {
            "who": c.get("who", ""),
            "real": True,
            "alt": bool(alt),
            "cached": bool(cached),
            "cache_kind": kind,
            "platform": "B站",
            "space": c.get("space", ""),
            "mid": c.get("mid", ""),
            "fans": c.get("fans") or 0,
            "fans_text": c.get("fans_text") or "",
            "proof": proof,
            "step": c.get("step") or 0,
            "step_label": c.get("step_label") or "",
            "aim": c.get("aim") or "",
            "tip": c.get("tip") or "",
            "direction": c.get("direction", ""),
            # 备选不标「第几站」——它不在路径上，标了会让人以为还得按顺序看
            "tag": (c.get("direction", "") if alt else (c.get("step_label") or c.get("direction", ""))),
            "kw": c.get("kw", ""),
            "what": f'《{s.get("title", "")}》{s.get("duration", "")}',
            "why": c.get("_pick_why") or c.get("reason", ""),
            "reason": c.get("reason", ""),
            "video": {
                "title": s.get("title", ""), "url": s.get("url", ""),
                "duration": s.get("duration", ""), "minutes": mins,
                "play": play, "play_text": play_txt, "bvid": s.get("bvid", ""),
                "fav": fav, "fav_text": fav_txt, "fav_rate": rate,
                "fresh": bool(s.get("fresh")), "pubdate": s.get("pubdate") or 0,
                "age_text": _age_text(s.get("pubdate")), "age_days": age_days,
                "typename": s.get("typename", ""),
            },
        }

    # ---------- 动作生成（资源为真，模型只负责排布） ----------
    def _llm_plan(self, m, identity, ev, real, strict=False, dialog=None):
        """拿着已抓到的真实资源，让模型写 4 条动作。

        与旧版的区别：模型不再产出资源，只产动作。所以「编一个 UP 主名字」这条路被堵死了。
        """
        lines = []
        for i, r in enumerate(real, 1):
            s = r["sample"]
            lines.append(f"{i}. {r['who']}（{r['direction']}）：《{s['title']}》"
                         f"，{s['duration']}，{s['play'] // 10000} 万播放。{r['reason']}")
        from .dialog_brief import brief as _brief
        talk = _brief(dialog)
        facts = ev_mod.to_prompt(ev)
        strict_note = ("\n上一次输出没通过检查：可能是引用了不存在的标题、"
                       "四条动作没有一条落到真实视频上，或没接住用户对话里明确说的要求。"
                       "这次只许引用这 3 条视频的标题，并且至少一条要接住用户的原话。\n"
                       if strict else "")
        try:
            resp = self.llm.chat([
                {"role": "system", "content": (
                    "你是信息营养师。用户的刷手机记录已经查完，我们已经替他在 B站 真找到了 3 条"
                    "可以看的东西（下面的清单是真搜索来的，标题、时长、播放量都是真的）。\n"
                    "你的活只有一件：把「这周做什么」写成 4 条他今晚能动手的动作。\n\n"
                    "【硬性规则】\n"
                    "1. 四条里必须有一条直接落到清单上的某条视频：写清 UP 主名字 + 视频标题"
                    "（用《》原样引用，一个字都不许改）+ 什么时候看；\n"
                    "2. 其余三条各治一个毛病：深夜刷 / 收藏吃灰 / 注意力碎片化，主题不许重复；\n"
                    "3. 每条 25-45 字，一件事说完就停，不要写「做完看会不会…」这种自查句；\n"
                    "4. 至少两条要带上用户自己的数字（多少条、几点、连着几条），"
                    "数字只能来自下面的事实；\n"
                    "5. 除了清单里的 3 个标题和事实里他自己的标题，不许出现任何新的《》书名号内容；\n"
                    "6. 不要写「多接触」「拓宽视野」「信息茧房」「坚持下去」这类词；\n"
                    "7. 用户在对话里点名想了解的东西（如「北邮」「考研」），至少一条动作要接住它："
                    "原话里的关键词要点名，行动仍必须落到清单里的真视频上。"
                    "用户没在对话里提要求时，这条作废。\n\n"
                    "check（1 条，20-35 字）：这周怎么判断有没有用，给一个看得见的信号。\n"
                    "method（3 条，各不超过 30 字）：判断「一条内容值不值得花这 20 分钟」的通用问题，"
                    "不带数字。\n\n"
                    "只输出 JSON："
                    '{"plan":["","","",""],"check":"","method":["","",""]}'
                    + strict_note
                )},
                {"role": "user", "content": (
                    f"用户自述：{identity or '（未填写）'}\n\n"
                    + (f"{talk}\n\n" if talk else "")
                    + f"真实记录事实：\n{facts}\n\n"
                    + f"这次真搜到的 3 条资源（只能引用这些）：\n" + "\n".join(lines)
                )},
            ], temperature=0.8)
            data = self._parse_json(resp.get("content") or "")
            if not data:
                return None
            # 模型有时把四条动作写成 {"action":…, "why":…}（还带数字）。
            # 以前这里只收字符串，dict 会被整条丢掉，四条变零条 → 退回规则版方案，
            # 用户看到的「破壁方案」质量会莫名掉一档。这里取 action 继续走后面的校验。
            plan = [p["action"] for p in norm_plan(data.get("plan") or [])]
            plan = [p for p in plan if len(p) >= 12][:4]
            method = [x.strip() for x in (data.get("method") or []) if isinstance(x, str) and 5 <= len(x.strip()) <= 40][:3]
            check = str(data.get("check") or "").strip()
            if len(plan) < 3:
                return None
            # 允许稍长一点：11-24 起要求动作点名用户对话里的具体诉求（如「北邮」），
            # 60 字太紧会让模型为了塞进这个词反复超长，结果退回规则版丢掉个性化。
            if any(len(p) > 72 for p in plan):
                print("[方案] 动作超长，退回重写")
                return None
            if not self._plan_ok(plan, ev, real):
                return None
            if not self._titles_ok(plan, real, ev):
                return None
            if not self._refs_ok(plan, real):
                print("[方案] 四条动作里没有一条落到真实视频上，退回重写")
                return None
            # 【个性化硬校验】用户明说想了解的东西，方案里必须点名。
            # 不能只靠 prompt 要求——模型很容易又写成通用的「少刷+看长片」。
            if talk:
                from .dialog_brief import user_lines
                topics = [t for _, t in question_topics(user_lines(dialog, limit=6))]
                if topics and not any(t in " ".join(plan) for t in topics):
                    print(f"[方案] 动作没接住用户对话里的主题 {topics}，退回重写")
                    return None
            if not self._platform_ok([], plan + method, ev):
                return None
            if not self._claim_ok([], plan, ev):
                return None
            if len(method) < 3:
                method = self._default_method(ev)[:3]
            return plan, check or self._default_check(ev), method
        except Exception as e:
            print(f"[方案] 生成异常：{type(e).__name__}: {e}")
            return None

    def _llm_rank_hot(self, hot, ev, identity, break_topics, seen_topics):
        """让模型判断每条热点和「这个用户」的关系，并写一句为什么（更聪明）。

        关键词只能认出「游戏」「美食」这种字面词，判断不了「这条 LPL 决赛，
        和爱看游戏的他相关」这种语义层。模型在这里做两件事：
          ① 给每条热点分类：破茧（往新方向走）/ 常看（他正在看的）/ 无关；
          ② 给「破茧」「常看」各写一句 ≤16 字的 why。
        破茧优先：同一条热点，能算破茧就不算常看。模型失败时退回规则版。
        """
        if not hot:
            return hot
        cats = [c for c, _ in (ev.get("top_categories") or [])][:5]
        dirs = list(dict.fromkeys([str(t) for t in (break_topics or []) if str(t).strip()]))[:6]
        rows = []
        for i, h in enumerate(hot):
            rows.append(f'{i}. {h["title"]}｜{h.get("typename") or ""}'
                        f'｜{h.get("author") or ""}｜{h.get("play_text") or ""}播放')
        try:
            resp = self.llm.chat([
                {"role": "system", "content": (
                    "你是信息营养师。用户正在刷手机，我们想帮他「破茧」——走出他常看的那一类，"
                    "多看几个新方向。下面是今天 B站 的全站热门榜。\n"
                    "对每一条热点，判断它和这个用户的关系，归到三类之一：\n"
                    "·「破茧」= 正好落在用户想走的新方向上（帮他走出去的），优先级最高；\n"
                    "·「常看」= 用户平时就在看的品类（加深他现有茧房的）；\n"
                    "·「无关」= 两者都不沾。\n"
                    "判断靠语义，不要只看字面：比如用户爱看游戏，一条讲 LPL 决赛的也算「常看」"
                    "（哪怕标题没有「游戏」二字）；只有落在破茧方向（如社会学、地理）上才算「破茧」。\n"
                    "给「破茧」和「常看」的每一条写一句 why（≤16 字，说明为什么算这一类）。\n"
                    "只输出 JSON：{\"picks\":[{\"i\":0,\"kind\":\"破茧\",\"why\":\"\"}]}"
                )},
                {"role": "user", "content": (
                    f"用户自述：{identity or '（未填写）'}\n"
                    f"他常看的品类：{('、'.join(cats)) if cats else '未知'}\n"
                    f"他想走的破茧方向：{('、'.join(dirs)) if dirs else '未知'}\n\n"
                    f"今天的全站热榜：\n" + "\n".join(rows)
                )},
            ], temperature=0.2)
            data = self._parse_json(resp.get("content") or "")
            picks = (data or {}).get("picks") or []
            if not picks:
                return hot
            kind_of, why_of = {}, {}
            for p in picks:
                try:
                    i = int(p.get("i"))
                except Exception:
                    continue
                k = str(p.get("kind") or "").strip()
                if k not in ("破茧", "常看", "无关") or not (0 <= i < len(hot)):
                    continue
                kind_of[i] = k
                w = str(p.get("why") or "").strip()
                if w:
                    why_of[i] = w[:20]
            for i, h in enumerate(hot):
                if i in kind_of:
                    h["kind"] = kind_of[i]
                if i in why_of:
                    h["why"] = why_of[i]
            order = {"破茧": 0, "常看": 1, "无关": 2}
            hot.sort(key=lambda h: order.get(h.get("kind"), 2))
            for k, h in enumerate(hot):
                h["rank"] = k + 1
            return hot
        except Exception as e:
            print(f"[热点] 模型判断失败，退回规则版：{type(e).__name__}")
            return hot

    @staticmethod
    def _refs_ok(plan, real):
        """至少一条动作必须落在真实抓到的视频上——否则「资源」和「动作」是两张皮。"""
        heads = []
        for r in real:
            t = (r.get("sample") or {}).get("title") or ""
            heads.append(t[:8])
            heads.append(r.get("who", ""))
        text = " ".join(plan)
        return any(h and h in text for h in heads)

    @staticmethod
    def _titles_ok(plan, real, ev):
        """《》里只许出现真实存在的标题：抓到的视频，或用户自己看过的。"""
        allowed = [(r.get("sample") or {}).get("title", "") for r in real]
        for c in (ev.get("cat_samples") or []):
            allowed.extend(c.get("titles") or [])
        allowed.extend(ev.get("fav_unwatched") or [])
        allowed = [a for a in allowed if a]
        for mm in re.finditer(r"《([^》]{2,50})》", " ".join(plan)):
            title = mm.group(1)
            if not any(title[:6] in a or a[:6] in title for a in allowed):
                print(f"[方案] 引用了不存在的标题《{title}》，退回重写")
                return False
        return True

    def _rule_plan(self, m, ev, real):
        """没有模型时的动作排布：第一条用真实资源，其余用规则版里最硬的几条。"""
        _, plan, check, method = self._rule_recommend(m, ev)
        head = self._real_action(real[0]) if real else (plan[0] if plan else "")
        others = [p for p in plan
                  if p != head and not re.search(r"搜「|按播放量|搜索框", p)]
        # 去掉「去哪找」那类之后可能不够三条，用剩下的补齐，别让方案缩水成两条
        for p in plan:
            if len(others) >= 3:
                break
            if p != head and p not in others:
                others.append(p)
        return [head] + others[:3], check, method

    @staticmethod
    def _real_action(c):
        """把一条真实资源写成动作：看谁、看哪条、看多久。

        不写「搜某关键词」——那是没有具体资源时的指路话。现在资源是现成的，
        该直接说「打开这条」，用户不用再自己在搜索结果里挑一遍。
        """
        s = c.get("sample") or {}
        title = (s.get("title") or "")[:20]
        mins = round((s.get("sec") or 0) / 60)
        step = c.get("step") or 0
        where = f"第 {step} 站" if step else "换口味时"
        return (f"{where}打开 {c.get('who','')} 的《{title}》，"
                f"一次看完 {mins} 分钟，别中途切走")

    def _llm_recommend(self, m, identity, ev, strict=False):
        known_authors = [a for a, _, _ in ev.get("top_authors", [])]
        plats = ev.get("platforms") or ["bilibili"]
        hints = "\n".join(PLATFORM_HINT.get(p, "") for p in plats if PLATFORM_HINT.get(p))
        unwatched = ev.get("fav_unwatched") or []
        strict_note = ("\n注意：上一次的输出没通过检查。常见原因：①四条动作里没有一条告诉他「去哪找新东西」；"
                       "②四条都在讲同一个毛病（多半是都在讲深夜）；③三条资源里有两条都在讲收藏；"
                       "④编了数据里没有的数字。这次逐条避开。\n"
                       if strict else "")
        prompt_user = (
            f"用户自述：{identity or '（未填写）'}\n\n"
            f"五项指标：信息熵 {m.get('entropy',0):.2f}、多样性 {m.get('diversity',0):.2f}、"
            f"重复率 {m.get('repeat_rate',0):.2f}、深夜占比 {m.get('night_ratio',0):.2f}、"
            f"收藏率 {m.get('save_rate',0):.2f}\n\n"
            f"真实记录事实：\n{ev_mod.to_prompt(ev)}\n"
            f"平台：{'、'.join(plats)}\n"
            f"观看记录 {m.get('history_count', m.get('total', 0))} 条，收藏夹另 {m.get('fav_count', 0)} 条\n\n"
            f"可引用的真实{('UP 主' if '抖音' not in plats else '创作者')}"
            f"（只能用这些名字）：{'、'.join(known_authors) or '（无）'}\n"
            f"确认「收藏了但从没看过」的标题只有这些（其他收藏过的都看过，不许说没看）："
            f"{'、'.join(unwatched) or '（一条都没有）'}\n\n"
            f"这个平台的入口大致在这（只能在这个范围内描述，不确定就不写路径）：\n{hints or '（无）'}"
        )
        try:
            resp = self.llm.chat([
                {"role": "system", "content": (
                    "你是信息营养师，在给一个年轻人看他自己的刷视频记录。"
                    "他刚看完一份体检报告，现在只想问一句：那我该怎么办。\n"
                    "唯一标准：这四条他今晚真能做，而且做完能自己判断有没有用。\n\n"
                    "【三部分，都要写】\n"
                    "plan（4 条本周动作，全篇最重要的部分）：\n"
                    "- 每条 30-45 字，一件事说完就停，不要在同一条里塞第二件事，不要写自查；\n"
                    "- 四条各治一个毛病，主题不许重复（内容面窄 / 深夜刷 / 收藏吃灰 / 注意力碎片化）；\n"
                    "- 至少一条必须回答「去哪找新东西」：搜什么词、看哪个榜单、从哪个入口进、看谁——"
                    "这是「破茧」的实质，缺了这条整份方案就只剩自我克制；\n"
                    "- 至少两条要带上这份数据里的数字（多少条、几点、连着几条），换个用户就不成立；\n"
                    "- 句式必须错开，有的长有的短；\n"
                    "- 别设计奇怪的动作（写纸条贴手机、在评论区留一句话、取消收藏再重新收藏），"
                    "要像正常人真会做的事。\n"
                    "check（1 条，20-40 字）：\n"
                    "- 这周怎么判断上面四条有没有用——给一个看得见的信号（一个数字、一个现象），"
                    "不要写「坚持下去就会有效果」。\n"
                    "method（3 条通用判据）：\n"
                    "- 回答「一条内容值不值得我花这 20 分钟」，三条各给一个可当场问自己的问题；\n"
                    "- 不限平台、不限品类，明年还能用；\n"
                    "- 每条不超过 32 字，不带任何数字和百分比。\n\n"
                    "【反例（上次就是这么写的，别重复）】\n"
                    "差：「随便点开一条你常看的 UP 主视频，看满三分钟就退出」"
                    "（无意义的微动作，等于什么都没做）\n"
                    "差：「在观看历史里翻到昨晚刷的那几条，逐条问自己为什么点开，答案写下来贴手机背面」"
                    "（正常人不会做）\n"
                    "差：「今晚 22:00 前把手机放到客厅充电，睡前只看某条 12 小时精读——"
                    "你 151 条深夜记录里 45 条挤在 22:00，判断有没有用：明早看使用时间是否还有新记录」"
                    "（一条塞了动作+数字+自查，读者看不下去）\n"
                    "差：四条全是「打开收藏夹→点开一条→看五分钟」（句式雷同，且没有一条告诉他去哪找新东西）\n"
                    "好：「B站搜「二战 纪录片」，按播放量挑一条 40 分钟以上的，周日晚上一次看完"
                    "——你 352 条里一条纪录片都没有。」\n"
                    "【禁用】\n"
                    "建议您 / 建议你 / 多接触 / 拓宽视野 / 培养习惯 / 坚持下去 / 循序渐进 / "
                    "提升自我 / 信息茧房 / 走出舒适区 / 批判性思维 / 信息素养；\n"
                    "也不许写「信息熵 / 多样性 / 重复率」这些指标名，说人话。\n\n"
                    "【硬性规则（违反就作废）】\n"
                    "1. 3 条资源、4 条动作、3 条判据，全部基于给定事实，不许编造数据；\n"
                    "2. 资源的 who 只能是 \"UP: 真实作者名\"（必须来自给定名单）或 \"关键词: 搜索词\"；\n"
                    "3. 只有「确认收藏了但从没看过」清单里的标题，才能说没看过；"
                    "清单外的标题不许说「你收藏了却没看」；\n"
                    "4. 引用作者时只能说「你已经点开过他 N 条」，"
                    "严禁猜测他讲什么领域、粉丝多少、是否优质；\n"
                    "4b. 记录里没有的东西不许当事实说：这条是从首页刷到的还是搜到的、"
                    "你当时在想什么、这个作者讲得好不好——数据里都没有，不许写「你全是首页推的」这种句子；\n"
                    "5. 平台只能提事实里给的那个，不许出现别的产品；"
                    "入口描述只能在上面的提示范围内，不许自创菜单路径；\n"
                    "6. 数字只能来自给定事实，不许四舍五入出新数，不许用「八成」「大部分」；\n"
                    "7. 只输出 JSON，不要解释："
                    '{"resources":[{"who":"","what":"","why":""}],"plan":["","","",""],'
                    '"check":"","method":["","",""]}'
                    + strict_note
                )},
                {"role": "user", "content": prompt_user},
            ], temperature=0.8)
            data = self._parse_json(resp.get("content") or "")
            if not data:
                return None
            resources, plan = data.get("resources") or [], data.get("plan") or []
            method = data.get("method") or []
            check = str(data.get("check") or "").strip()

            resources = [r for r in resources if isinstance(r, dict)
                         and str(r.get("who", "")).strip() and str(r.get("what", "")).strip()
                         and str(r.get("why", "")).strip()][:3]
            plan = [p.strip() for p in plan if isinstance(p, str) and len(p.strip()) >= 14][:4]
            method = [x.strip() for x in method if isinstance(x, str) and 6 <= len(x.strip()) <= 40][:3]

            if len(resources) < 2 or len(plan) < 3:
                return None
            # 篇幅：一条动作超过 60 字就不是动作，是文章。用户抱怨的「堆砌」多半出在这里
            over = [p for p in plan if len(p) > 60]
            if over:
                print(f"[方案] {len(over)} 条动作超过 60 字（最长 {max(len(p) for p in over)}），退回重写")
                return None
            if not self._plan_ok(plan, ev):
                return None
            if not self._resources_ok(resources, ev):
                return None
            if not self._platform_ok(resources, plan + method, ev):
                return None
            if not self._claim_ok(resources, plan, ev):
                return None

            for r in list(resources):
                who = str(r.get("who", ""))
                if who.startswith("UP:"):
                    name = who.split(":", 1)[1].strip()
                    if name not in known_authors:
                        resources.remove(r)      # 编造的 UP 主：只删这一条，不连坐
                elif not who.startswith("关键词:"):
                    resources.remove(r)
            for r in list(resources):
                what = str(r.get("what", ""))
                # what 必须是动作：只写一个标题（《xxx》）等于没告诉他做什么
                if len(what) < 8 or not re.search(r"看|搜|挑|打开|读|听|翻|找|点开|收藏", what):
                    resources.remove(r)
                elif any(w in what for w in ("不用改", "保持就行", "这挺好", "挺好的")):
                    resources.remove(r)
            # 模型只肯给两条时，用规则版（也基于真实数据）补到位，不让资源区开天窗
            if len(resources) < 3:
                extra = self._rule_recommend(m, ev)[0]
                for r in extra:
                    if len(resources) >= 3:
                        break
                    if r["who"] not in {x.get("who") for x in resources}:
                        resources.append(r)
            if not resources:
                return None
            if len(method) < 3:
                method = self._default_method(ev)[:3]
            if not check:
                check = self._default_check(ev)
            return resources, plan, check, method
        except Exception as e:
            import traceback
            print(f"[方案] 生成过程异常，回退规则版：{type(e).__name__}: {e}")
            traceback.print_exc()
            return None

    # ---------- 校验 ----------
    # 「去哪找新东西」的路径词：方案里必须出现至少一处，否则整份方案只剩自我克制
    PATH_WORDS = ("搜索", "搜「", "搜“", "搜一下", "榜单", "排行", "按播放", "按收藏", "话题页",
                  "合集", "专栏", "分区", "频道", "关注列表", "推荐页以外的")

    @staticmethod
    def _plan_ok(plan, ev, real=None):
        """四条动作不能都落在同一个毛病上，也不能一条实质建议都没有。"""
        # ① 填表句式
        if len(plan) >= 3 and sum(1 for p in plan if "本周目标" in p) >= 2:
            print("[方案] 多条用「本周目标」收尾，判定模板化")
            return False
        # ② 开头雷同
        heads = [p[:6] for p in plan]
        if len(plan) >= 3 and max(heads.count(h) for h in heads) >= 3:
            print("[方案] 多条动作开头雷同（%s…），判定模板化" % heads[0])
            return False
        # ③ 主题覆盖：某一主题占了 3 条以上，说明其余毛病没被处理
        hit = _themes(plan)
        if hit and max(len(v) for v in hit.values()) >= 3:
            worst = max(hit, key=lambda k: len(hit[k]))
            print(f"[方案] {len(plan)} 条里有 {len(hit[worst])} 条都在讲「{worst}」，退回重写")
            return False
        # ④ 必须有「去哪找」的路径——这是「破茧」和「少刷」的分界线。
        #    已经点名了真实抓到的视频，就等于给了路径（不用再写「搜」字）。
        joined = " ".join(plan)
        has_path = any(w in joined for w in SearchResources.PATH_WORDS)
        if not has_path and real:
            has_path = SearchResources._refs_ok(plan, real)
        if not has_path:
            print("[方案] 四条里没有一条告诉用户去哪找新东西，退回重写")
            return False
        # ⑤ 至少两条带真实数字，否则就是通用建议换个说法
        if sum(1 for p in plan if any(ch.isdigit() for ch in p)) < 2:
            print("[方案] 带数字的动作不足两条，判定为空泛建议")
            return False
        return True

    @staticmethod
    def _resources_ok(resources, ev):
        """三条资源不能挤在同一个地方。

        实测模型会连着给三条「你收藏了没看的那条」——因为清单里正好有标题，
        最好写。但用户看到的是「怎么全在说收藏夹」，资源区就废了。
        """
        whys = " ".join(str(r.get("why", "")) for r in resources)
        if len(resources) >= 3 and whys.count("收藏") >= 2:
            # 只有收藏夹里确实堆了一批未读时才说得过去；即便如此也不该三条都说
            print("[方案] 三条资源里有两条在讲收藏，退回重写")
            return False
        whos = [str(r.get("who", "")) for r in resources]
        if len(set(whos)) < len(whos):
            print("[方案] 资源里出现重复条目")
            return False
        return True

    @staticmethod
    def _claim_ok(resources, plan, ev):
        """「这条你收藏了没看」只能用在确证清单里的标题上。

        实测这是模型最容易想当然的地方：只要某条标题 saved=1，它就敢写「你收藏了
        却没看」——可实际上用户当天就看完并收藏了。这种话一旦印在报告上，
        用户立刻不信整份报告，所以宁可退回规则版。
        """
        unwatched = [t for t in (ev.get("fav_unwatched") or []) if t]
        text = json.dumps(resources, ensure_ascii=False) + " ".join(plan)
        for mm in re.finditer(r"《([^》]{2,40})》(.{0,16})", text):
            title, tail = mm.group(1), mm.group(2)
            if re.search(r"没看|没点开|吃灰|没打开|从没看过|一直没", tail):
                if not any(title[:8] in t or t[:8] in title for t in unwatched):
                    print(f"[方案] 说《{title}》收藏了没看，但它不在未看清单里，退回重写")
                    return False
        # 没有任何未看标题时，不许出现「收藏了没看」这种整体陈述
        if not unwatched and re.search(r"收藏[^。；\n]{0,10}(没看|没点开|吃灰|没打开|从未出现|从没出现|没进过|从未进过)", text):
            print("[方案] 数据里没有未看的收藏，却写了收藏吃灰，退回重写")
            return False
        return True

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
        # 资源是我们真在 B站 搜到的：这时候方案里出现「B站」不算串平台，
        # 那是用户真的要打开的地方（抖音数据尤其如此——抖音没有长内容生态）
        if any(r.get("real") for r in resources):
            allowed.update(a.lower() for a in self.ALIAS["bilibili"])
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

    # ---------- 规则兜底 ----------
    PLAT = {
        "bilibili": {"name": "B站", "entry": "我的 → 设置 → 播放设置 → 关掉「自动连播」"},
        "douyin": {"name": "抖音", "entry": "长按视频 → 不感兴趣；设置 → 使用管理 → 开时长提醒"},
        "抖音": {"name": "抖音", "entry": "长按视频 → 不感兴趣；设置 → 使用管理 → 开时长提醒"},
    }

    @staticmethod
    def _default_method(ev):
        """通用判据：这是产品的方法论资产，换个人、换平台都成立，所以允许固定。"""
        return [
            "看完能一句话说出你原来不知道的东西吗？说不出就是白看",
            "它给你的是结论，还是通向结论的路？只给结论的当娱乐看",
            "三天后你还会想起它吗？想不起的，下次别再给 20 分钟",
        ]

    def _rule_recommend(self, m, ev):
        total = ev.get("total", 0) or m.get("total", 0)
        cats = ev.get("top_categories", [])
        authors = ev.get("top_authors", [])
        top_cat, top_pct = (cats[0][0], cats[0][1]) if cats else ("常看分区", 0)
        low_cat, low_pct = (cats[-1][0], cats[-1][1]) if len(cats) > 1 else ("陌生领域", 0)
        top_author, author_cnt = (authors[0][0], authors[0][1]) if authors else ("", 0)
        avg_watch = ev.get("avg_watched_sec", 0)
        night_hour = ev.get("night_peak_hour", "23 点")
        night_cnt = ev.get("night_count", 0)
        if not night_cnt and m.get("night_ratio") and total:
            # 没有原始记录时按占比折算，不然「深夜 59%」的人会被建议「保持深夜干净」
            night_cnt = round(m["night_ratio"] * total)
        history_cnt = m.get("history_count", total)
        # 没有原始记录时 ev 是空字典，收藏率只能从指标里取——
        # 否则「收藏率 86%」这种最硬的证据会凭空消失，方案立刻退化成空话
        save_rate = ev.get("save_rate")
        if save_rate is None:
            save_rate = m.get("save_rate", 0)
        unwatched = ev.get("fav_unwatched") or []

        plat_key = (ev.get("platforms") or ["bilibili"])[0]
        plat = self.PLAT.get(plat_key, self.PLAT["bilibili"])
        name = plat["name"]
        author_word = "创作者" if name == "抖音" else "UP 主"
        cat_word = "分类" if name == "抖音" else "分区"

        resources = []
        if top_author:
            resources.append({
                "who": f"UP: {top_author}",
                "what": f"挑他 1 条 20 分钟以上的，一次看完",
                "why": f"你已经点开过他 {author_cnt} 次，是重复最多的一位",
            })
        else:
            resources.append({
                "who": f"关键词: {top_cat} 完整版",
                "what": "按「最多播放」排序，挑 1 条 20 分钟以上的看完",
                "why": f"「{top_cat}」占你 {top_pct*100:.0f}% 的观看，但你大多看的是切片",
            })
        resources.append({
            "who": f"关键词: {low_cat} 入门",
            "what": "按播放量排序，本周挑 3 条，每条看满 20 分钟",
            "why": (f"「{low_cat}」在你 {history_cnt} 条观看里只占 {low_pct*100:.0f}%，是最空的一格"
                    if len(cats) > 1 else "这是你完全没碰过的方向"),
        })
        if unwatched:
            resources.append({
                "who": f"关键词: {unwatched[0]}",
                "what": "把它看完，看完再决定要不要留着",
                "why": f"它在收藏夹里待了很久，观看记录里一次都没出现",
            })
        elif night_cnt:
            resources.append({
                "who": f"关键词: 助眠 白噪音 30 分钟",
                "what": "固定一个 25 分钟的轻内容，代替睡前无目的刷",
                "why": f"你 {night_hour} 前后还有 {night_cnt} 条记录，这个时段需要有个替代品",
            })
        else:
            resources.append({
                "who": f"关键词: {low_cat} 合集",
                "what": "挑一个 30 分钟以上的系列，本周看完前 2 集",
                "why": "长内容能把碎片化的注意力重新拉回来",
            })

        # plan：每条只做一件事，控制在 30-45 字；自查集中到 check，避免四条都拖成长句
        plan = []
        if night_cnt:
            plan.append(f"{name}设置里关掉「自动连播」。你 {night_hour} 前后有 {night_cnt} 条，"
                        f"基本是一条带一条。")
        else:
            plan.append(f"22:30 之后只从搜索进，不点首页。现在深夜那栏是干净的，别让它长出来。")

        streak_a = ev.get("streak_author") or ""
        streak_n = ev.get("streak_count") or 0
        if streak_a and streak_n >= 3:
            plan.append(f"连着看到第 3 条同一个{author_word}就退回首页一次。"
                        f"「{streak_a}」你一次连过 {streak_n} 条。")

        if save_rate > 0.4:
            plan.append(f"新建一个只放 5 条的收藏夹，看完一条才许加一条。"
                        f"你现在的收藏率是 {save_rate*100:.0f}%。")
        elif unwatched:
            plan.append(f"收藏夹里 {ev.get('fav_unwatched_count', len(unwatched))} 条从没进过观看记录，"
                        f"本周清 2 条：看完的留，看不下去的删。")

        if len(cats) > 1:
            plan.append(f"{name}搜「{low_cat}」，按播放量排序挑 2 条看满 20 分钟。"
                        f"这个{cat_word}你只有 {low_pct*100:.0f}%。")

        if avg_watch and avg_watch < 20:
            plan.append(f"这周挑 3 条 10 分钟以上的，一次只开一条、不切走。"
                        f"你现在每条平均只停 {avg_watch:.0f} 秒。")

        liked = ev.get("liked_count", 0)
        both = ev.get("liked_and_saved", 0)
        if liked and liked - both >= 5:
            plan.append(f"把点赞过的翻一遍，值得二刷的收进小夹，其余放过。"
                        f"{liked} 条赞只有 {both} 条进了收藏。")

        return (resources[:3], self._pick_four(plan), self._default_check(ev),
                self._default_method(ev))

    @staticmethod
    def _default_check(ev):
        """一条看得见的自查信号：让用户一周后自己就能验证，不用回来问。"""
        night = ev.get("night_count") or 0
        total = ev.get("total") or 1
        if night:
            return (f"一周后再跑一次，看深夜占比有没有从 {night/total*100:.0f}% 掉下来；"
                    f"没掉就是这几条没打中。")
        if ev.get("category_count"):
            return f"一周后重跑，看{ev['category_count']}个分类的分布有没有变宽。"
        return "一周后再跑一次，跟这次的五项分数对一遍，看哪一项真的动了。"

    @staticmethod
    def _pick_four(plan):
        """按主题挑四条，保证不重复讲同一个毛病（顺序即优先级）。"""
        picked, used = [], {}
        for p in plan:
            t = next((n for n, kws in THEME_GROUPS.items() if any(k in p for k in kws)), f"m{len(picked)}")
            if used.get(t):
                continue
            used[t] = 1
            picked.append(p)
            if len(picked) >= 4:
                break
        for p in plan:                      # 主题不够就按原顺序补齐
            if len(picked) >= 4:
                break
            if p not in picked:
                picked.append(p)
        return picked[:4]
