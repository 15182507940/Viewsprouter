"""keyword_pool：资源池只按「用户给的那批关键词」组织，不跨领域。

2026-11-14 晚。用户原话：「这个资源池不要莫名其妙地跨领域」。
旧版把「穿搭」当门牌、里面装的却是「服装与纺织 / 气味与香料 / 社会学」
这些破茧方向的内容，于是穿搭栏里出现云锦、红烧肉、藏传佛教——
标签与内容不是一个领域，看着就是莫名其妙地跨。

现在资源池的定义收紧成一句话：
    8 大类 → 关键词 → 用这个关键词在两个平台搜到的、标题里真有这个词的视频。
不借位、不补别的方向、不拿高播放的无关片凑数；搜不到就不画这一栏，
但会用随包的真实关键词视频快照把 8 大类都填满，绝不出现空栏或空态提示。

2026-11-15 起，报告里那条跨领域路线整节已移除：资源池就是唯一的内容出口，
不再另设「第几站」的编排，也不在资源池里悄悄换掉内容。

数据来源只有两种，都是真视频：
  ① 本轮现场用关键词调 B站 公开搜索接口（标「B站·本轮」）
  ② 随包真实视频快照 keyword_cache.seed.json（标「B站·补位库」）
绝不生成标题、作者或链接。
"""
import json
import os

try:
    from . import creator_hunt as H
    from . import interests as I
except ImportError:                       # 被当独立脚本跑时
    import creator_hunt as H
    import interests as I

SEED_NAME = "keyword_cache.seed.json"
MIN_PLAY = 30000                          # 关键词栏的播放地板（比学科栏低一档）
PER_CARD = 2                              # 每个关键词 2 条代表作
# 2026-11-24：用户反馈「没根据推的资源太多、纯文字太长」。
# 原来 8 类 × 3 组 = 20+ 栏、40+ 条，大半来自随包补位库，看着多其实没针对性。
# 收到 12 组（每类最多 1 组熟词 + 1 组没碰过的词），把篇幅让给用户点名主题的
# 真搜结果和本轮现场抓到的内容。仍保持 8 大类都出现，不牺牲覆盖。
MAX_GROUP_PER_CATEGORY = 2
_KB = {"data": None}

# 标题里带关键词、但明显是整活 / 二创 / 蹭词的语境：直接不收。
# 实测「火锅」搜回来《联合国五常军粮！牛肉火锅！红烧肉》、
# 「穿搭」搜回来《穿搭测评交友》——词对了，内容不是这一栏要的东西。
KW_TITLE_BAN = ("军粮", "白嫖", "交友", "整活", "恶搞", "鬼畜", "去违和",
                "Mashup", "混剪", "名场面", "高燃", "填翻", "拜年纪",
                "气疯对手", "多离谱", "挑战", "整蛊", "整点活",
                # 关键词只是背景板：健身操用周杰伦歌单、火锅只是情侣 vlog 背景
                "老师让你", "祭奠", "瘦背", "燃脂", "帕梅拉", "瘦身",
                "减肥", "老公", "老婆", "太幸福", "仪式感", "用战斗来",
                "卡点", "BGM", "背景音乐")
# 讲清楚一件事的内容优先于纯搬运 / 纯片段：只用来排序，不做硬门槛。
KW_GOOD_MARK = ("教程", "教学", "入门", "讲解", "解析", "原理", "为什么",
                "技巧", "科普", "知识", "分析", "攻略", "干货", "实测",
                "测评", "对比", "发展史", "设计", "制作", "训练", "复盘",
                "指南", "拆解", "逻辑", "结构", "面料", "配方", "做法")

# 分区比标题可靠：搜「历史」排在最前的全是影视剪辑 / 鬼畜调教，
# 标题里带「历史」也不等于在讲历史。这些分区在关键词栏一律不收。
KW_BAD_TYPES = {
    "影视剪辑", "影视整活", "鬼畜", "鬼畜调教", "综艺", "搞笑", "明星综合",
    "娱乐杂谈", "娱乐粉丝团", "搞笑短剧", "小剧场", "生活vlog", "搞笑配音",
    "同人·手书", "MMD·3D", "原创音乐", "音乐现场", "翻唱", "演奏",
    "VOCALOID·UTAU", "日常", "热点", "出行", "三农", "军事", "电影",
    "电视剧", "纪录片解说", "番剧", "动画", "舞蹈", "影视杂谈",
}
# 但「羽毛球」本来就在篮球/足球/健身这些分区，「火影」本来就是番剧，
# 一刀切会把整类搜空。按大类放行自己地盘的分区，别的一律不借。
KW_ALLOW_BY_GROUP = {
    "影视动漫": {"影视杂谈", "番剧", "动画", "动漫杂谈"},
    "游戏": {"手机游戏", "单机游戏", "网络游戏", "电子竞技", "游戏赛事"},
    "音乐": {"音乐现场", "翻唱", "演奏", "原创音乐", "VOCALOID·UTAU",
             "音乐综合", "MV", "音乐教学"},
    "美食": {"美食制作", "美食记录", "美食测评", "美食侦探", "探店", "美食"},
    "运动": {"篮球", "足球", "健身", "竞技体育", "运动", "运动综合"},
    "美妆时尚": {"时尚", "穿搭", "美妆", "服饰", "美妆护肤"},
    "创造力": {"绘画", "摄影", "设计·创意", "手工", "模型", "极客DIY"},
    "阅读学习": {"人文历史", "社科·法律·心理", "校园学习", "科学科普"},
}


# ---------------------------------------------------------------- 词表
FAMILIAR_CAP = 1   # 每个大类最多留 1 个熟词栏，其余都换成本类没碰过的词


def cards(ev=None, per_group=3):
    """挑出这一轮要做成栏目的关键词：破茧优先，熟词只留一栏作「认出我」。

    2026-11-15 改口径。旧版写的是「熟词优先」，偏食用户（例如美食看得多）
    会在美食这一类里连开三栏熟词，整张池子变成观看记录的一面镜子——
    信息破茧产品反而在加固茧房。现在每个大类最多 1 个熟词，其余从同一类
    里没碰过的词补齐；词仍然只从用户给的 8 大类词表取，标题仍须真出现该词。

    返回 [{"word","group","n","hit"}]，顺序即树枝里的顺序。
    """
    p = I.detect(ev or {}, topn=80)
    familiar = {}
    for t in (p.get("tags") or []):
        gs = t.get("groups") or []
        if gs:
            familiar.setdefault(gs[0], []).append((str(t.get("tag") or ""),
                                                   int(t.get("n") or 0)))
    # 断网时只有快照里有真视频的词能出栏；先挑这些词，8 大类才不会
    # 因为「哲学 / 健身」这类词搜不到就少一栏。联网时它们一样按词实抓。
    seed_words = set(_load_seed())
    out = []
    for g in I.GROUP_ORDER:
        picked, seen = [], set()

        def take(word, n, hit):
            w = str(word or "").strip()
            if (not w or w in seen or w in I._FRAGMENT or len(w) < 2
                    or w in I.FOOD_DIRS):
                return len(picked) >= per_group
            seen.add(w)
            picked.append({"word": w, "group": g, "n": n, "hit": hit})
            return len(picked) >= per_group

        # 熟词只留一栏：让用户认出「你确实看过这个」，但不许整类都泡在同温层。
        fam_taken = 0
        for w, n in sorted(familiar.get(g, []), key=lambda x: (-x[1], x[0])):
            if fam_taken >= FAMILIAR_CAP:
                break
            before = len(picked)
            if take(w, n, True):
                break
            if len(picked) > before:
                fam_taken += 1
        pool_words = list(I.GROUPS.get(g, ()))
        # 有快照覆盖的词优先；没有快照时也照样按词表顺序取，联网照样能抓到。
        ordered = ([w for w in pool_words if w in seed_words]
                   + [w for w in pool_words if w not in seed_words])
        for w in ordered:
            if take(w, 0, False):
                break
        out.extend(picked[:per_group])
    return out


def match(word, title):
    """标题必须真的出现这个词（或它的别名），否则这一条不许进这一栏。

    只认标题实词，不看 tag / 分区：tag 是 UP 主自己填的，实测「基建」会
    撞进洪水视频、「海洋」会撞进滴胶手工。别名走人工标过的 ALIASES，
    不搞模糊语义——「看起来相关」正是莫名其妙跨领域的入口。
    """
    t = str(title or "")
    if not t:
        return False
    w = str(word or "").strip()
    if not w:
        return False
    tn = t.lower().replace("·", "").replace("•", "").replace(" ", "")
    wn = w.lower().replace("·", "").replace("•", "").replace(" ", "")
    if wn and wn in tn:
        return True
    for a in (I.ALIASES.get(w) or ()):
        an = str(a).lower().replace("·", "").replace("•", "").replace(" ", "")
        if len(an) >= 2 and an in tn:
            return True
    return False


# ---------------------------------------------------------------- 真实视频库
def _seed_path():
    return H._ws(SEED_NAME)


def _load_seed():
    if _KB["data"] is None:
        data = H._read_json(_seed_path())
        _KB["data"] = data if isinstance(data, dict) else {}
    return _KB["data"]


def _row(v, seed):
    """真实视频 → 报告资源池条目（与旧 _pool 输出同形）。"""
    mid = str(v.get("mid") or "")
    play, fav = H._int(v.get("play")), H._int(v.get("fav"))
    fans = H._int(v.get("_fans"))
    return {
        "who": v.get("author") or "", "mid": mid,
        "fans_text": H._wan(fans) if fans else "",
        "space": f"https://space.bilibili.com/{mid}" if mid else "",
        "proof": "", "seed": bool(seed), "keyword": True,
        "video": {
            "title": v.get("title") or "",
            "url": f"https://www.bilibili.com/video/{v.get('bvid','')}",
            "duration": v.get("duration") or H._fmt_dur(H._int(v.get("sec"))),
            "play_text": H._wan(play), "fav_text": H._wan(fav),
            "fav_rate": round(fav / play, 4) if play > 0 else 0.0,
            "bvid": v.get("bvid") or "",
        },
    }


def _ok(v, word, group):
    """一套所有来源共用的筛子：垃圾、应试、猎奇、借题、串味、原创号。"""
    title = v.get("title") or ""
    if not match(word, title):
        return False
    if not v.get("bvid") or not v.get("mid"):
        return False
    if H._int(v.get("play")) < MIN_PLAY:
        return False
    if H._is_collection(v) or not H._author_ok(v.get("author")):
        return False
    if any(w in title for w in H.CONTEXT_CLASH):
        return False
    if any(w in title for w in KW_TITLE_BAN):
        return False
    tname = (v.get("typename") or "").strip()
    if (tname and tname in KW_BAD_TYPES
            and tname not in (KW_ALLOW_BY_GROUP.get(group) or ())):
        return False
    # 非美食大类不许混进做菜内容（穿搭 → 红烧肉 那次的根因）。
    ban = H.GROUP_BAN_TYPES.get(group, ()) if group != "美食" else ()
    return (H._junk_ok(v) and H._exam_ok(v) and H._hype_ok(v)
            and H._offtopic_ok(v, ban))


def _quality(v, word):
    """同栏内排序：讲清楚一件事 > 纯片段；播放只作很弱的加权。"""
    t = v.get("title") or ""
    mark = sum(1 for w in KW_GOOD_MARK if w in t)
    exact = 2 if word in t else 0
    return (mark * 100 + exact * 20
            + min(H._int(v.get("play")), 3000000) / 100000)


def live_videos(word, group, limit=PER_CARD, used=None):
    """本轮现场：用这个关键词调 B站 公开搜索，只收标题命中的真视频。"""
    used = set(used or ())
    try:
        raw = H.search_wide(word, pages=(1,), fresh=False, min_sec=60)
    except Exception:
        return []
    good = [v for v in (raw or [])
            if v.get("bvid") not in used and _ok(v, word, group)]
    good.sort(key=lambda v: -_quality(v, word))
    return good[:limit]


def live_rows(word, group, limit=PER_CARD, used=None):
    return [_row(v, False) for v in live_videos(word, group, limit, used)]


def seed_rows(word, group, limit=PER_CARD, used=None):
    """随包真实视频快照：同样只认标题命中，绝不拿别处的高播放片子补数。"""
    used = set(used or ())
    good = [v for v in (_load_seed().get(word) or [])
            if v.get("bvid") not in used and _ok(v, word, group)]
    good.sort(key=lambda v: -_quality(v, word))
    return [_row(v, True) for v in good[:limit]]


# ---------------------------------------------------------------- 组装
def build(ev=None, per_group=None, per_card=PER_CARD):
    """返回资源池分组（按关键词），每一栏的每条都直接对得上栏名那个词。

    per_group 默认 MAX_GROUP_PER_CATEGORY（2），比旧版 3 少一栏/类；
    老脚本显式传 3 时仍按 3 走，行为不变。
    """
    per_group = MAX_GROUP_PER_CATEGORY if per_group is None else per_group
    cs = cards(ev, per_group=per_group)
    used, pool = set(), []
    for c in cs:
        word, g = c["word"], c["group"]
        rows = live_rows(word, g, limit=per_card, used=used)
        used.update(r["video"].get("bvid") or "" for r in rows)
        if len(rows) < per_card:
            rows += seed_rows(word, g, limit=per_card - len(rows), used=used)
        if not rows:
            continue
        pool.append({"label": word, "gate": word, "group": g,
                     "anchor": True, "keyword": True, "hit": bool(c["hit"]),
                     "items": rows})
        used.update(r["video"].get("bvid") or "" for r in rows)

    # 某一大类的栏目不足：只在**这一类自己的词**里继续找，全部走随包真实
    # 视频快照（不再追加联网请求），不跨类借内容、不画空栏。
    used_words = {p["label"] for p in pool}
    count = {}
    for p in pool:
        count[p["group"]] = count.get(p["group"], 0) + 1
    for g in I.GROUP_ORDER:
        n = count.get(g, 0)
        for w in I.GROUPS.get(g, ()):
            if n >= per_group:
                break
            if (w in used_words or w in I._FRAGMENT or len(w) < 2
                    or w in I.FOOD_DIRS):
                continue
            rows = seed_rows(w, g, limit=per_card, used=used)
            if not rows:
                continue
            pool.append({"label": w, "gate": w, "group": g,
                         "anchor": True, "keyword": True, "hit": False,
                         "items": rows})
            used.update(r["video"].get("bvid") or "" for r in rows)
            used_words.add(w)
            n += 1
    return pool


def stats():
    """开发自检：快照覆盖多少个词、每个词几条真视频。"""
    d = _load_seed()
    return {"words": len(d), "videos": sum(len(v) for v in d.values()),
            "empty": [k for k, v in d.items() if not v]}
