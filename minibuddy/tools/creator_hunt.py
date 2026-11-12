"""creator_hunt：去网上把「破茧路径」上的博主和视频真抓回来。

为什么需要这一层
----------------
以前报告里的「配套资源」是模型自己写的名字（"UP: 硬核科技观察"），用户点开搜索
发现查无此人——这是最伤信任的一种错。资源层不该由模型生成名字，而应该真的去搜：

    破茧路径（第一站 / 第二站 / 第三站）
      → B站 搜索接口（wbi 签名，按**收藏**排序，翻 2 页）
      → 清洗：要原创、要单条、要能一口气看完
      → 按作者聚合，查粉丝量，排除用户已经看过的作者
      → 每位博主配一条真实入口视频（标题 / 时长 / 播放 / 收藏 / 可点链接）

为什么按「收藏」排而不是「播放」排
----------------------------------
播放量高只说明封面和标题吸引点击，不代表值得看完。实测同一个关键词：

    order=click  → 最高 14 万播放（"技术史 科普"这种窄词搜出来的都是冷门号）
    order=stow   → 最高 281 万播放（收藏是"我看完且认为有价值"的行为）

收藏率高 = 看完的人愿意存下来再看。这才是「值得推荐」的直接证据。
所以主排序用 stow，click 只作补充（有些新视频收藏还没攒起来）。

接口要点
--------
- 2023 年后 /x/web-interface/wbi/search/type 要求 wbi 签名：
  w_rid = md5(按 key 排序的 query + mixinKey)，
  mixinKey = (img_key + sub_key) 按固定的 64 位置表重排后取前 32 位。
- 不登录也能搜（nav 返回 isLogin=false 时依然给 wbi_img），
  但风控（-352）会随频率出现，所以有退避重试 + 节流 + 磁盘缓存。
- 搜索结果里自带 favorites / like / danmaku，不用再请求详情页。
- 粉丝量走 /x/relation/stat（免登录可用），带 30 天缓存 + 并发批量。
- 搜索「视频」按收藏排序，比直接搜「用户」靠谱得多：账号名里带关键词的
  大多是几百粉的小号，而高收藏视频的 UP 主才是真实存在、有人看的内容源。
"""
import collections
import concurrent.futures
import hashlib
import json
import os
import random
import re
import threading
import time
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
SEARCH_API = "https://api.bilibili.com/x/web-interface/wbi/search/type"
NAV_API = "https://api.bilibili.com/x/web-interface/nav"
STAT_API = "https://api.bilibili.com/x/relation/stat?vmid="
POPULAR_API = "https://api.bilibili.com/x/web-interface/popular"   # 全站热门，免登录、免签名

# wbi 混淆表：B站前端固定数组，64 个位置的置换
_MIXIN_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
]

TIMEOUT = 8                 # 单个请求上限，检测流程不能被网络拖死
THROTTLE = 0.35             # 两次请求之间的最小间隔，太快必吃 -352
CACHE_TTL = 0               # 每次联网：不读本地缓存，推荐随 B站 实时变化；断网时仍走种子兜底
FANS_TTL = 30 * 86400       # 粉丝量变动慢，缓存久一点

# 时长分档（秒）。入口片要「能一口气看完」，所以有上限；
# 617 分钟、1518 分钟那种合集放进来只会让人关掉页面，不算资源。
MIN_SEC = 480               # 低于 8 分钟撑不起「破茧」
MAX_SEC = 5400              # 超过 90 分钟不作为单条资源（合集另行识别）
ENTRY_MAX_SEC = 1500        # 第一站上限 25 分钟：先看完，再谈看深
DEEP_MIN_SEC = 1200         # 第二站下限 20 分钟：要有完整的推演空间

# 播放门槛：入口必须有人验证过。50 万是「真的有人看」的下限，
# 冷门垂类（社会学、材料学）实测最火也都在 200 万上下，这个门槛不苛刻。
MIN_PLAY_ENTRY = 500000
MIN_PLAY_DEEP = 300000      # 进深内容播放天然低一些，但 30 万仍是「有人验证过」
MIN_PLAY_ALT = 150000

_LOCK = threading.Lock()
_WBI = {"key": "", "ts": 0.0}
_OFFLINE = {"down": False}   # 一旦确认网络不通，本轮不再重试，避免每个关键词都等 8 秒
_NET = {"req": 0}            # 本轮真实发出的请求数：0 表示全部走缓存


# ---------------------------------------------------------------- 基础请求
def _http_json(url, referer="https://search.bilibili.com/"):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Referer": referer,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    # 记一笔真实请求：用来区分「这次真联网抓的」和「全是本地缓存」——
    # 两者都可能是真数据，但报告导语必须说实话，不能把缓存说成「现场搜回来的」。
    with _LOCK:
        _NET["req"] += 1
    return data


def _wbi_key():
    """img_key + sub_key，30 分钟内复用（B站一天只轮换几次）。"""
    with _LOCK:
        if _WBI["key"] and time.time() - _WBI["ts"] < 1800:
            return _WBI["key"]
    d = (_http_json(NAV_API, referer="https://www.bilibili.com/").get("data") or {}).get("wbi_img") or {}
    img = (d.get("img_url") or "").rsplit("/", 1)[-1].split(".")[0]
    sub = (d.get("sub_url") or "").rsplit("/", 1)[-1].split(".")[0]
    key = img + sub
    if len(key) < 64:
        raise RuntimeError("wbi 密钥没拿到")
    with _LOCK:
        _WBI.update({"key": key, "ts": time.time()})
    return key


def _sign(params):
    mixin = "".join(_wbi_key()[i] for i in _MIXIN_TAB)[:32]
    p = dict(params)
    p["wts"] = int(time.time())
    q = urllib.parse.urlencode(sorted(p.items()))
    p["w_rid"] = hashlib.md5((q + mixin).encode("utf-8")).hexdigest()
    return urllib.parse.urlencode(sorted(p.items()))


# ---------------------------------------------------------------- 解析工具
_EM = re.compile(r"<[^>]+>")
_CN_NUM = re.compile(r"([全共]?\s*\d+\s*[集季部]|第\s*[一二三四五六七八九十\d]+\s*[季集部])")


def _clean(s, limit=60):
    s = _EM.sub("", str(s or ""))
    s = (s.replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<")
         .replace("&gt;", ">").replace("&#39;", "'").replace("&nbsp;", " "))
    return s.strip()[:limit]


def _sec(dur):
    """'22:18' / '1:02:33' → 秒。"""
    parts = [p for p in str(dur or "").split(":") if p.isdigit()]
    if not parts:
        return 0
    sec = 0
    for p in parts:
        sec = sec * 60 + int(p)
    return sec


def _fmt_dur(sec):
    """1562 → '26:02'，3900 → '1:05:00'。B站 原始值是 '12:2' 这种，缺零很难看。"""
    h, r = divmod(int(sec or 0), 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _int(v):
    try:
        return int(v)
    except Exception:
        return 0


def _wan(n):
    """14320000 → '1432 万'，24800 → '2.5 万'。"""
    n = _int(n)
    if n >= 100000000:
        return f"{n / 100000000:.1f} 亿"
    if n >= 10000:
        return f"{n / 10000:.0f} 万" if n >= 1000000 else f"{n / 10000:.1f} 万"
    return str(n)


# ---------------------------------------------------------------- 磁盘缓存
def _ws(*parts):
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # → minibuddy/
    return os.path.join(here, "workspace", *parts)


def _cache_path():
    return _ws("hunt_cache.json")


def _seed_path():
    """随包发出去的种子缓存：答辩/教室网络连不上 B站 时，至少还能给出真实结果。"""
    return _ws("hunt_cache.seed.json")


def _fans_path():
    return _ws("up_fans.json")


def _seed_fans_path():
    return _ws("up_fans.seed.json")


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _write_json(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        pass


def _cache_load():
    """读的时候把种子和本机缓存合并：本机的优先（更新）。"""
    data = _read_json(_seed_path())
    data.update(_read_json(_cache_path()))
    return data


def _cache_get(key, allow_stale=False):
    item = _cache_load().get(key)
    if not item or not item.get("videos"):
        return None
    if allow_stale or time.time() - item.get("ts", 0) < CACHE_TTL:
        return item["videos"]
    return None


def _cache_put(key, videos):
    with _LOCK:
        data = _read_json(_cache_path())     # 只写本机缓存，不把种子搬一遍
        data[key] = {"ts": int(time.time()), "videos": videos}
        _write_json(_cache_path(), data)


# ---------------------------------------------------------------- 粉丝量
_FANS_MEM = {}


def _fans_load():
    data = _read_json(_seed_fans_path())
    data.update(_read_json(_fans_path()))
    return data


def fans(mid):
    """UP 主粉丝数。查不到返回 0（调用方按 0 处理，不阻塞）。

    这个数字是「小众感」的照妖镜：实测旧版推荐的 @工部Alice 只有 1.1 万粉，
    难怪用户点进去觉得没劲。粉丝 ≥10 万才算有公信力的内容源。
    """
    mid = str(mid or "")
    if not mid:
        return 0
    if mid in _FANS_MEM:
        return _FANS_MEM[mid]
    item = _fans_load().get(mid)
    if item and time.time() - item.get("ts", 0) < FANS_TTL:
        _FANS_MEM[mid] = _int(item.get("fans"))
        return _FANS_MEM[mid]
    if _OFFLINE["down"]:
        return _int((item or {}).get("fans"))
    try:
        j = _http_json(STAT_API + mid, referer="https://space.bilibili.com/")
        if j.get("code") == 0:
            n = _int((j.get("data") or {}).get("follower"))
            _FANS_MEM[mid] = n
            with _LOCK:
                data = _read_json(_fans_path())
                data[mid] = {"ts": int(time.time()), "fans": n}
                _write_json(_fans_path(), data)
            time.sleep(0.12)
            return n
    except Exception:
        pass
    return _int((item or {}).get("fans"))


def fans_batch(mids, workers=4):
    """批量查粉丝量。并发 4 路，30 个 mid 大约 2 秒。"""
    mids = [m for m in {str(x) for x in (mids or []) if x}]
    if not mids:
        return {}
    if len(mids) == 1 or _OFFLINE["down"]:
        return {m: fans(m) for m in mids}
    out = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fans, m): m for m in mids}
        for f in concurrent.futures.as_completed(futs):
            try:
                out[futs[f]] = f.result()
            except Exception:
                out[futs[f]] = 0
    return out


# ---------------------------------------------------------------- 搜索
def search_videos(keyword, order="stow", duration=None, page=1, tids=None, use_cache=True):
    """按关键词搜视频。返回清洗后的列表。

    order=stow 按收藏（默认，代表「值得看」），click 按播放，pubdate 按最新。
    duration 传 None 表示不限时长（本地再按 band 筛，一次拿全档更省请求）；
    传 2 = 10-30 分钟，3 = 30-60 分钟，4 = 60 分钟以上。
    tids 限定分区（36=知识、188=科技、177=纪录片），能挡掉「游戏区的科普史」这类误伤。
    """
    ck = f"v4|{keyword}|{order}|{duration or 'all'}|{page}|{tids or ''}"
    if use_cache:
        hit = _cache_get(ck)
        if hit:
            return hit
    if _OFFLINE["down"]:
        return _cache_get(ck, allow_stale=True) or []

    params = {"search_type": "video", "keyword": keyword, "page": page, "order": order}
    if duration:
        params["duration"] = duration
    if tids:
        params["tids"] = tids
    for attempt in range(2):
        try:
            url = f"{SEARCH_API}?{_sign(params)}"
            j = _http_json(url)
            if j.get("code") == 0:
                out = _clean_videos((j.get("data") or {}).get("result") or [])
                _cache_put(ck, out)
                time.sleep(THROTTLE)
                return out
            if j.get("code") in (-352, -799, -412):     # 风控：退一步再试
                time.sleep(1.2 * (attempt + 1))
                continue
            break
        except Exception:
            if attempt == 0:
                time.sleep(0.6)
                continue
            _OFFLINE["down"] = True
            break
    return _cache_get(ck, allow_stale=True) or []


def search_wide(keyword, pages=(1, 2), tids=None):
    """一个关键词，收藏（质量）+ 最新发布（新鲜）各取一半。

    以前只按收藏排，推出来的永远是「长期收藏高的经典老片」——质量稳但没有时效，
    每次跑结果都差不多。改成两路各取一半、交错合并：收藏路保证「值得看」，
    最新发布路保证「刚发的、还在涨的」也能进来。最新路的视频打 fresh 标记，
    后面筛选时播放门槛会放宽，不然新片永远被百万播放的老片压死。
    """
    seen, stow, fresh = set(), [], []
    for p in pages:
        if _OFFLINE["down"]:
            break
        for v in search_videos(keyword, order="stow", page=p, tids=tids):
            if v["bvid"] in seen:
                continue
            seen.add(v["bvid"])
            stow.append(v)
    for p in pages:
        if _OFFLINE["down"]:
            break
        for v in search_videos(keyword, order="pubdate", page=p, tids=tids):
            if v["bvid"] in seen:
                continue
            seen.add(v["bvid"])
            v["fresh"] = True
            fresh.append(v)
    # 交错合并：收藏一条、最新一条，两边数量均衡（差 1），自然「各占一半」
    out, n = [], max(len(stow), len(fresh))
    for i in range(n):
        if i < len(stow):
            out.append(stow[i])
        if i < len(fresh):
            out.append(fresh[i])
    return out


def _clean_videos(raw):
    out = []
    for v in raw:
        sec = _sec(v.get("duration"))
        if sec < MIN_SEC or sec > MAX_SEC:
            continue
        bvid = str(v.get("bvid") or "")
        if not bvid:
            continue
        play = _int(v.get("play"))
        fav = _int(v.get("favorites"))
        out.append({
            "title": _clean(v.get("title"), 56),
            "author": _clean(v.get("author"), 24),
            "mid": str(v.get("mid") or ""),
            "bvid": bvid,
            "sec": sec,
            "duration": _fmt_dur(sec),
            "play": play,
            "fav": fav,
            "like": _int(v.get("like")),
            "dm": _int(v.get("danmaku")),
            "fav_rate": round(fav / play, 4) if play > 0 else 0.0,
            "pubdate": _int(v.get("pubdate")),
            "desc": _clean(v.get("description"), 40),
            "typename": _clean(v.get("typename"), 12),
            "tag": _clean(v.get("tag"), 40),
        })
    return out


# ---------------------------------------------------------------- 破茧路径
# 桥接表：用户常看的品类 → 「形式相近但内容全新」的垂类关键词。
#
# 为什么不是直接补占比最低的分区
# ------------------------------
# 「你科技只占 7%，去补科技」这种建议等于让人从综艺直接跳到公开课：
# 跳不过去，所以点开就关掉，最后回到原来的茧。真正能走过去的路要满足
# 「形式熟悉、门槛低、看完有收获」，所以第一站选的是**同一形态的邻接内容**
# （爱看片 → 看工程纪录；爱听故事 → 听历史），第二站才加深，第三站才换框架。
#
# 关键词都是实测过的名词性垂类词：这类词的搜索结果干净、口碑高；
# 而「XX 科普」「XX 纪录片」这种词会被探店/整活/影视解说占满（实测过）。
# 关键词都是**实测过通过率**的：右边注释是「入口合格人数 / 最高播放」。
# 这类名词性垂类词的搜索结果干净、口碑高；而「XX 科普」「XX 纪录片」这种词
# 会被探店/整活/影视解说占满（实测过，「纪录片」搜出来第一名是美食探店）。
#
# 淘汰过的词（附实测原因，避免以后有人又加回来）：
#   食物 起源  —— 最高播放 8 万，整词太窄，B站 没人在这个说法下做内容
#   考古 遗址  —— 最高 155 万、入口合格仅 1 人，考古区被"未解之谜"占领
#   建筑 史 / 文物 修复 / 博物馆 讲解 —— 合格作者不足 2 人，凑不成一站
BRIDGE = {
    "娱乐": [("基建 工程", "工业与工程"), ("地理 中国", "地理与地貌"), ("动物 演化", "动物与演化")],
    "影视": [("电影 幕后", "电影幕后"), ("基建 工程", "工业与工程"), ("食物 历史", "食物与农业")],
    "游戏": [("战争 历史", "战争史"), ("芯片 制造", "芯片与制造"), ("基建 工程", "工业与工程")],
    "美食": [("食物 历史", "食物与农业"), ("饮食 文化", "饮食与文化"), ("地理 中国", "地理与地貌")],
    "知识": [("社会学", "社会学"), ("材料 科学", "材料科学"), ("天文 观测", "天文与宇宙")],
    "科技": [("芯片 制造", "芯片与制造"), ("材料 科学", "材料科学"), ("能源 电力", "能源与电力")],
    "纪录片": [("生物 学", "生物与演化"), ("社会学", "社会学")],
    "人文": [("社会学", "社会学"), ("心理 学", "心理学")],
    "历史": [("战争 历史", "战争史"), ("经济 史", "经济史")],
    "财经": [("工业 制造", "制造业"), ("经济 史", "经济史")],
    "生活": [("地理 中国", "地理与地貌"), ("基建 工程", "工业与工程")],
    "音乐": [("电影 幕后", "电影幕后"), ("天文 观测", "天文与宇宙")],
    "动物": [("动物 演化", "动物与演化"), ("生物 学", "生物与演化")],
    "运动": [("材料 科学", "材料科学"), ("心理 学", "心理学")],
    "时尚": [("材料 科学", "材料科学"), ("工业 制造", "制造业")],
    "汽车": [("芯片 制造", "芯片与制造"), ("工业 制造", "制造业")],
    "鬼畜": [("社会学", "社会学"), ("基建 工程", "工业与工程")],
    "其他": [("基建 工程", "工业与工程"), ("社会学", "社会学")],
}

# 第三站之后：换一副眼镜用的「框架型」领域——不是补一个题材，而是换一套解释世界的方式。
# 十个领域互相不重叠（社会 / 宇宙 / 生命 / 物理 / 数学 / 经济 / 心理 / 海洋 / 地理 / 工业），
# 且都实测有 ≥6 位百万播放级的原创博主。
FRAMES = [
    ("社会学", "社会学"),
    ("天文 观测", "天文与宇宙"),
    ("生物 学", "生物与演化"),
    ("物理 学", "物理与数学"),
    ("数学 科普", "数学与逻辑"),
    ("经济 史", "经济史"),
    # 原来这里是「心理 学」：实测这个方向在 B站 的供给全是「快速自律」「15 秒进入学习状态」
    # 「一句话反杀杠精」这类技巧爽文，收藏率还很高（人想存下来备用），排名压不住。
    # 换成「医学 科普」：11 条合格、5 位作者、最高 1089 万播放，供给硬得多。
    ("医学 科普", "医学与健康"),
    ("气候 变化", "气候与地球"),
    ("海洋 探索", "海洋与深海"),
    ("地理 中国", "地理与地貌"),
    ("工业 制造", "制造业"),
]

# 机构号/政务号：播放量高但不是「一个人的知识」，推荐给用户没有意义
BAD_AUTHOR = ("共青团", "中央", "政府", "机关", "基地", "电视台", "日报", "晚报", "新闻",
              "广播", "融媒", "宣传部", "智库", "军区", "法院", "检察院", "派出所",
              "党建", "文明办", "关工委", "党校", "新华社", "人民日报",
              # 搬运/资料号：不是内容生产者，推荐过去等于给用户一个网盘
              "自用", "考研", "生财", "搬运", "精选", "网盘", "资料", "资源站",
              "合集", "整理", "转载")

# 这些分区的「视频」几乎都是解说/切片/情绪内容，撑不起「破茧资源」。
# 纪录片正片的 typename 是「纪录片」，影视解说是「影视杂谈」，一字之差质量差一个量级。
BAD_TYPENAME = {
    "影视杂谈", "影视剪辑", "影视整活", "热点", "日常", "网络游戏", "单机游戏", "手机游戏",
    "综艺", "搞笑", "明星综合", "娱乐杂谈", "娱乐粉丝团", "出行", "三农", "军事",
    "电影", "电视剧", "纪录片解说", "番剧", "动画", "鬼畜", "舞蹈", "音乐现场",
    "翻唱", "演奏", "VOCALOID·UTAU", "美食测评", "探店", "健身", "篮球", "足球",
    "竞技体育", "搞笑短剧", "小剧场", "生活vlog", "搞笑配音",
}

# 标题词权重：知识密度高的加分，情绪/时政驱动的减分。
TITLE_BOOST = {"详解": 1.2, "原理": 1.18, "硬核": 1.12, "全流程": 1.1, "从零": 1.08,
               "科普": 1.1, "纪录": 1.12, "档案": 1.08, "实测": 1.05, "拆解": 1.1}
TITLE_PENALTY = {"揭秘": 0.8, "震惊": 0.5, "震撼": 0.7, "曝光": 0.65, "内幕": 0.7,
                 "必看": 0.7, "建议收藏": 0.65, "reaction": 0.5, "解说": 0.6,
                 "混剪": 0.55, "整活": 0.5, "挑战": 0.75, "开箱": 0.8,
                 # 应试课：有用，但不是「破茧」——它是把已有知识再压一遍，不打开新视角。
                 # 实测「初中物理知识点 极速全面复习」242 万播放、28.5 万收藏，
                 # 各项指标都过线，唯独和「让推荐页不再只有一种东西」无关。
                 "知识点": 0.5, "考点": 0.45, "复习": 0.55, "中考": 0.4, "高考": 0.45,
                 "考研": 0.5, "押题": 0.4, "速成": 0.5}

# 猎奇 / 未解之谜 / 阴谋论：播放量高、收藏也不低，但给不了可验证的知识。
# 实测抓到过「神的禁令，写在20号染色体上」（1118 万播放、13.3 万收藏）、
# 「科学家：已不敢想象」「如何一句话反杀杠精」——收藏率过得了门槛，
# 但把这种东西推给一个想破茧的人，等于用一个更黏的茧换掉旧的。
HYPE_MARK = ("未解之谜", "不敢想象", "科学家警告", "神的", "禁忌", "阴谋", "惊天",
             "细思极恐", "颠覆认知", "反杀", "吊打", "封神", "神级", "禁地",
             "外星人", "穿越", "预言", "灵异", "超自然", "神秘力量",
             # 「技巧爽文」：教的是话术，不是认知。收藏率往往很高（人想存下来备用），
             # 但看完不会让你多一个理解世界的角度——实测心理学方向整栏都是这类。
             "杠精", "话术", "拿捏", "套路", "3步", "三步", "一句话", "教你", "学会")
# 命中这些，直接不要（不是降权——这类内容没有「稍微少一点」的价值）
HYPE_HARD = ("未解之谜", "细思极恐", "灵异", "预言", "超自然", "阴谋", "神的")

# 观点型时评：给的是立场，不是能带走的认知。
# 这类内容播放量往往很高（情绪传播快），但收藏率极低——实测「大搞基建不如补民生」
# 285 万播放只有 0.8% 收藏，而同一批里真正的知识内容收藏率都在 2% 以上。
OPINION_MARK = ("不如", "才是", "做对了什么", "正在", "该不该", "凭什么", "谁来", "什么时候",
                "痛", "醒醒", "别再", "真相是", "说白了", "谁在")
OPINION_AUTHOR = ("观察室", "评论", "时评", "说事", "锐评", "视角", "观天下")


def _pct(x):
    return f"{round((x or 0) * 100)}%"


def _cats(ev, m):
    """观看品类分布，按占比降序。

    三处来源取第一个有值的：证据层的 top_categories（最准）→ cat_samples →
    指标层的 category_dist。少一个来源就退回上一个，不让占比算错成 100%。
    """
    m = m or {}
    src = ev.get("top_categories")
    if not src:
        src = [(c.get("cat"), c.get("share")) for c in (ev.get("cat_samples") or [])]
    if not src:
        src = m.get("category_dist") or m.get("cat_dist") or []
    if isinstance(src, dict):
        src = list(src.items())
    out = []
    for c in src:
        try:
            cat, share = str(c[0]), float(c[1])
        except Exception:
            continue
        if cat:
            out.append((cat, share))
    out.sort(key=lambda x: -x[1])
    return out


def _fresh(kw, seen_kw):
    """关键词里不能带用户已经在刷的词——否则等于在茧里再挖深一层。"""
    toks = [t for t in str(kw).split() if len(t) >= 2]
    return not any(t in s or s in t for t in toks for s in (seen_kw or []) if len(s) >= 2)


def directions(ev, m=None, identity=""):
    """算出这条破茧路径：第一站（能走过去）→ 第二站（讲透）→ 第三站（换框架）。

    每一站都带真实依据。返回的每一项都有：
      step / step_label：第几站、这一站的作用
      label：方向名（同一方向只出现一次）
      kws：候选关键词（第一个能用就用）
      pick：entry（挑能一口气看完的）/ deep（挑系列或长片）
      need：这一站要推几位博主
    """
    m = m or {}
    ev = ev or {}
    total = ev.get("total") or m.get("total") or 0
    cats = _cats(ev, m)
    cat_names = [c for c, _ in cats]
    seen_kw = {w for w, _ in (ev.get("title_keywords") or [])}
    if not cats:
        cats = [("娱乐", 1.0)]
        cat_names = ["娱乐"]

    long_ratio = ev.get("long_form_ratio") or 0
    avg = ev.get("avg_watched_sec") or 0
    top1 = cats[0][1] if cats else 1.0
    out, used = [], set()

    def _add(step, step_label, pool, why, pick="entry", need=2, prefer=None):
        """从候选池里挑一个还没用过的方向。prefer 用来指定优先尝试的领域名。"""
        items = list(pool)
        if prefer:
            items.sort(key=lambda x: 0 if x[1] == prefer else 1)
        for kw, name in items:
            if kw in used or name in used:
                continue
            if not _fresh(kw, seen_kw):
                continue
            used.add(kw)
            used.add(name)
            out.append({"key": f"s{step}", "step": step, "step_label": step_label,
                        "label": name, "kw": kw, "kws": [kw], "why": why,
                        "order": "stow", "duration": None, "tids": None,
                        "pick": pick, "need": need})
            return True
        return False

    main_cat = cat_names[0] if cat_names else "娱乐"
    pool1 = BRIDGE.get(main_cat) or BRIDGE["其他"]

    # ── 第一站：形式熟悉、门槛最低，先把脚放进一个新领域 ──
    # 只推 1 位：第一站的任务是「让他真的点开并看完」，不是把同领域的人都摆上。
    why1 = (f"你 {total} 条里「{main_cat}」占 {_pct(top1)}，"
            f"这一站不换你爱看的形式，只换内容")
    if not _add(1, "第一站 · 先看点好看的", pool1, why1, pick="entry", need=1):
        _add(1, "第一站 · 先看点好看的", BRIDGE["其他"], why1, pick="entry", need=1)

    # ── 第二站：同一个领域的纵深。一条线走两级，路径才立得住 ──
    d1 = out[0]
    out.append({"key": "s2", "step": 2, "step_label": "第二站 · 把这件事讲透",
                "label": f"{d1['label']}·进深", "kw": d1["kw"], "kws": [d1["kw"]],
                "why": "同一件事，换个把它讲透的人；短片负责让你入迷，长片负责让你懂",
                "order": "stow", "duration": None, "tids": None,
                "pick": "deep", "need": 1})

    # ── 第三到五站：各开一扇门。破茧不是把一个新领域挖到底，
    #    而是让他知道「世界上还有这几个方向存在」——所以横向铺开，每站一个人。
    #
    #    顺序不能固定：固定的话所有用户看到的都是「社会学→天文→生物」，
    #    换个画像还是这三样，个性化就没了。用画像做种子打乱后半段，
    #    同一个人每次跑结果一致（可复现），不同人拿到的门不一样。
    #    前两个保留：社会学与天文是实测收藏率最稳的两个领域，当基准。
    frames = [(kw, name) for kw, name in FRAMES
              if name not in used and kw not in used and name != d1["label"]]
    if len(frames) > 1:
        seed = f"{main_cat}|{round(top1, 2)}|{total}|{len(cat_names)}"
        tail = frames[1:]
        random.Random(seed).shuffle(tail)
        frames = frames[:1] + tail
    labels = [(3, "第三站 · 换一副眼镜"), (4, "第四站 · 再开一扇门"),
              (5, "第五站 · 顺手多带一个")]
    for (step, lab), (kw, name) in zip(labels, frames):
        out.append({"key": f"s{step}", "step": step, "step_label": lab,
                    "label": name, "kw": kw, "kws": [kw],
                    "why": f"你的记录里没有「{name}」——这一站是全新的框架，"
                           f"不是换个题材继续看",
                    "order": "stow", "duration": None, "tids": None,
                    "pick": "entry", "need": 1})
        used.add(kw)
        used.add(name)

    # ── 备选池：再铺几个方向，让人「有得挑」而不是只有五条 ──
    extra_pool = []
    for c in cat_names[1:4]:
        extra_pool.extend(BRIDGE.get(c) or [])
    extra_pool.extend(FRAMES)
    for _ in range(2):
        _add(0, "备选方向", extra_pool,
             f"你 {total} 条里只有 {len(cat_names)} 个分区，这些是你还没碰过的地界",
             pick="entry", need=3)

    # 长内容短板单独提一句，作为第一站的注解（不新增站，避免又变成清单）。
    # 只在证据层真的算出了这个比例时才提——字段缺失时说「只占 0%」是假话。
    if ("long_form_ratio" in ev and long_ratio < 0.2) or (0 < avg < 240):
        out[0]["tip"] = f"你 10 分钟以上的只占 {_pct(long_ratio)}，先从短的开始"
    return out


# ---------------------------------------------------------------- 聚合
def _fans_w(fans):
    """粉丝量权重。1 万粉以下的号不该出现在「推荐给你」里。"""
    f = _int(fans)
    if f >= 1000000:
        return 1.35
    if f >= 100000:
        return 1.18
    if f >= 50000:
        return 1.05
    if f >= 10000:
        return 0.85
    return 0.55


def _dur_w(sec, pick="entry"):
    """时长适宜度：入口片 10-30 分钟最舒服，超过 45 分钟对「第一站」是劝退。"""
    sec = _int(sec)
    if pick == "deep":
        return 1.15 if sec >= 1200 else (1.0 if sec >= 720 else 0.8)
    if sec <= 1800:
        return 1.15
    if sec <= 2700:
        return 1.05
    return 0.82


def _opinion(v, author=""):
    """观点型时评：情绪浓度高、可复用信息少。降权而不是删除——
    有些好的社科内容标题也带「为什么」，一刀切会误伤。"""
    text = (v.get("title") or "")
    w = 1.0
    if any(k in text for k in OPINION_MARK):
        w *= 0.72
    if any(k in (author or "") for k in OPINION_AUTHOR):
        w *= 0.8
    # 收藏率是最硬的诚实信号：观点文看完就过，知识内容会被存下来
    rate = float(v.get("fav_rate") or 0)
    if rate and rate < 0.01:
        w *= 0.75
    return w


def _title_w(v):
    text = (v.get("title") or "") + (v.get("tag") or "")
    w = 1.0
    for k, val in TITLE_BOOST.items():
        if k in text:
            w *= val
            break
    for k, val in TITLE_PENALTY.items():
        if k in text:
            w *= val
            break
    hype = sum(1 for k in HYPE_MARK if k in text)
    if hype >= 2:
        w *= 0.45
    elif hype == 1:
        w *= 0.78
    return w


def _hype_ok(v):
    """猎奇硬拦截：标题里有「未解之谜/灵异/预言/超自然/阴谋」，直接不要。

    为什么不只是降权：这类内容收藏率高得反常（人会被吓到、会被勾住），
    排名机制压不住它。给一个想破茧的人推「神的禁令」，等于用更黏的茧换掉旧的。
    """
    text = (v.get("title") or "") + (v.get("tag") or "")
    return not any(k in text for k in HYPE_HARD)


def _alive(v):
    """这条视频是不是「真的有人在看」。

    搜索接口会把 tag 堆砌的垃圾带进来：实测搜「基建 工程」回来一条
    《汽车与未完工道路 x 陡坡 x 减速带 x 巨坑》——110 万播放，弹幕只有 4 条，
    点赞 1297（0.1%），desc 写着 BEAMNG.drive 游戏实况。tag 里塞满
    「基建,工程,机械,汽车,道路」，光看关键词根本挡不住。

    真实互动是最后的照妖镜：百万播放的内容，弹幕或点赞不可能低到看不见。
    """
    play = _int(v.get("play"))
    if play <= 0:
        return False
    if _int(v.get("dm")) >= 30:
        return True
    return _int(v.get("like")) / play >= 0.015


def _is_collection(v):
    """合集/搬运转载：几百集的合集是资料库，不是「今晚能看完的东西」。"""
    title = v.get("title") or ""
    if "合集" in title or "全集" in title or "完整版" in title:
        return True
    if _CN_NUM.search(title) and _int(v.get("sec")) >= 1800:
        return True
    return False


def _score(v, hits, fans=0, pick="entry"):
    """挑代表视频的分数：播放量打底，收藏率加权，粉丝量与时长修正。

    播放量开 0.45 次方：100 万和 1000 万差了 10 倍播放，但不该差 10 倍优先级。
    """
    base = (_int(v.get("play")) ** 0.45)
    fav = min(float(v.get("fav_rate") or 0), 0.15)
    base *= (1 + fav * 10)                    # 收藏率 3% → ×1.3；8% → ×1.8
    base *= (1 + 0.12 * max(0, hits - 1))      # 同一作者多条命中 = 稳定输出
    base *= _fans_w(fans)
    base *= _title_w(v)
    base *= _dur_w(v.get("sec"), pick)
    base *= _opinion(v, v.get("author") or "")
    return round(base, 1)


def _relevant(v, kw):
    """搜索接口是分词模糊匹配：搜「技术史 科普」会把《…削弱史》也带回来。

    要求标题/tag/分区里出现关键词的完整片段（至少一个），只沾一个字的丢掉。
    """
    hay = (v.get("title") or "") + " " + (v.get("tag") or "") + " " + (v.get("typename") or "")
    toks = [t for t in str(kw).split() if len(t) >= 2]
    return (not toks) or any(t in hay for t in toks)


def _author_ok(name):
    return bool(name) and not any(b in name for b in BAD_AUTHOR)


def _typename_ok(name):
    return (name or "").strip() not in BAD_TYPENAME


def pool_directions(used=None, per=3):
    """资源池：把十来个领域并列铺开，每个领域要几位博主。

    和 directions() 的分工：
      directions() 是一条**路线**——有台阶、有先后，用来让人迈出第一步；
      pool_directions() 是一张**地图**——并列、可按兴趣挑，用来让人有得选。

    只有路线没有地图，用户会觉得「你就给我五个人」；
    只有地图没有路线，用户不知道从哪开始。两个都要。
    """
    used = used or set()
    out = []
    for kw, name in FRAMES:
        if name in used or kw in used:
            continue
        out.append({
            "key": "pool|" + kw, "step": 0, "step_label": "资源池",
            "label": name, "kw": kw, "kws": [kw], "why": "",
            "order": "stow", "duration": None, "tids": None,
            "pick": "entry", "need": per,
        })
    return out


def hunt_one(direction, exclude=None, topn=2):
    """一个方向 → 至多 topn 位真实博主（每人带一条代表视频）。"""
    exclude = {a.strip() for a in (exclude or set()) if a and a.strip()}
    kws = direction.get("kws") or [direction["kw"]]
    pick = direction.get("pick") or "entry"
    chosen_kw, videos = "", []
    for kw in kws:
        raw = search_wide(kw, tids=direction.get("tids"))
        base = [v for v in raw
                if _relevant(v, kw) and _alive(v) and _hype_ok(v) and _author_ok(v["author"])
                and _typename_ok(v.get("typename")) and v["author"] not in exclude]
        if pick == "entry":
            # 入口站：25 分钟以内、单条不成集。第一站的作用是「让他看完」，
            # 不是「让他看完最大部头」——26 分钟以上放到第二站去。
            got = [v for v in base if not _is_collection(v) and v["sec"] <= ENTRY_MAX_SEC]
            if len({v["author"] for v in got}) < 2:      # 太严就退一步，别把方向搜空
                got = [v for v in base if not _is_collection(v)]
        else:
            # 进深站：20 分钟以上。和入口站形成坡度，而不是同一批人换个排序。
            got = [v for v in base if v["sec"] >= DEEP_MIN_SEC]
            if len({v["author"] for v in got}) < 2:
                got = [v for v in base if v["sec"] >= 900]
        if len({v["author"] for v in got}) >= 2:
            chosen_kw, videos = kw, got
            break
        if not videos:
            chosen_kw, videos = kw, got
    if not videos:
        return []

    by_author = collections.defaultdict(list)
    for v in videos:
        by_author[v["author"]].append(v)

    fs = fans_batch([vs[0]["mid"] for vs in by_author.values()])

    cands = []
    for author, vs in by_author.items():
        best = max(vs, key=lambda v: _score(v, len(vs), fs.get(v["mid"], 0), pick))
        # 最新发布路（fresh）的片播放还没攒起来，用更低门槛（15 万），
        # 否则「最近刚发的爆款」永远被百万播放的老片挤掉，时效性就没了。
        floor = (MIN_PLAY_ALT if best.get("fresh")
                 else {"deep": MIN_PLAY_DEEP, "entry": MIN_PLAY_ENTRY}.get(pick, MIN_PLAY_ALT))
        if _int(best.get("play")) < floor:
            continue
        mid = best["mid"]
        fans_n = fs.get(mid, 0)
        cands.append({
            "who": author,
            "mid": mid,
            "space": f"https://space.bilibili.com/{mid}" if mid else "",
            "fans": fans_n,
            "fans_text": _wan(fans_n) if fans_n else "",
            "hits": len(vs),
            "sample": {
                "title": best["title"], "url": f"https://www.bilibili.com/video/{best['bvid']}",
                "bvid": best["bvid"], "sec": best["sec"], "duration": best["duration"],
                "play": best["play"], "play_text": _wan(best["play"]),
                "fav": best["fav"], "fav_text": _wan(best["fav"]),
                "fav_rate": best["fav_rate"], "pubdate": best["pubdate"],
                "fresh": bool(best.get("fresh")), "typename": best["typename"],
            },
            "kw": chosen_kw,
            "direction": direction["label"],
            "step": direction.get("step") or 0,
            "step_label": direction.get("step_label") or "",
            "tip": direction.get("tip") or "",
            "reason": direction["why"],
            "score": _score(best, len(vs), fans_n, pick),
        })
    cands.sort(key=lambda c: -c["score"])
    return cands[:topn]


def hunt(dirs, exclude=None, per_dir=3):
    """多个方向 → 一批候选博主。同一个人只出现一次。

    这里**不按 need 截断**：每个方向都吐 per_dir 个候选，谁进主推、谁做备选
    由上层按站分配。截断在这里做过一次，上层就只能看到 5 个人，
    备选区永远是空的——「收集足够多的博主」就是在这里丢掉的。

    注意 exclude 要带上已选的人：第二站和第一站搜的是同一个关键词，
    如果不把第一站的人排掉，第二站的名额会全被同一批高分作者占掉，
    最后只剩一条——看起来像「这个领域只有一个人」，其实是排重排掉了。
    """
    picked, seen = [], set()
    base_exclude = {a.strip() for a in (exclude or set()) if a and a.strip()}
    for d in dirs:
        got = hunt_one(d, exclude=base_exclude | seen, topn=per_dir)
        for c in got:
            if c["who"] in seen:
                continue
            seen.add(c["who"])
            picked.append(c)
    return picked


# ---------------------------------------------------------------- 当下热点
def hot_ranking(limit=10, break_topics=None, seen_topics=None):
    """拉 B站 全站热门，按用户画像分三类（规则版，供模型判断兜底）。

    break_topics = 破茧方向关键词（用户想走的新方向）→ 命中标 kind=「破茧」
    seen_topics  = 用户常看品类             → 命中标 kind=「常看」
    都未命中 → kind=「无关」。破茧优先于常看（同一条热点先看能不能算破茧）。

    这是「优先破茧」的规则兜底：破茧方向排最前。但关键词只能认出字面词，
    语义层（「这条讲 LPL 的，和爱看游戏的他相关」）交给上层模型判断，
    模型不可用时才退回这里。
    """
    if _OFFLINE["down"]:
        return []
    try:
        j = _http_json(f"{POPULAR_API}?ps=30&pn=1", referer="https://www.bilibili.com/")
        if j.get("code") != 0:
            return []
        break_topics = [str(t).strip() for t in (break_topics or []) if str(t).strip()]
        seen_topics = [str(t).strip() for t in (seen_topics or []) if str(t).strip()]
        items = []
        for i, v in enumerate((j.get("data") or {}).get("list") or []):
            bvid = str(v.get("bvid") or "")
            if not bvid:
                continue
            stat = v.get("stat") or {}
            owner = v.get("owner") or {}
            title = _clean(v.get("title"), 40)
            author = _clean(owner.get("name"), 20)
            typename = _clean(v.get("tname") or v.get("typename"), 12)
            hay = title + " " + author + " " + typename
            if any(t in hay for t in break_topics):
                kind = "破茧"
            elif any(t in hay for t in seen_topics):
                kind = "常看"
            else:
                kind = "无关"
            items.append((i, {
                "title": title, "bvid": bvid,
                "url": f"https://www.bilibili.com/video/{bvid}",
                "author": author, "play": _int(stat.get("view")),
                "play_text": _wan(_int(stat.get("view"))),
                "typename": typename, "kind": kind,
            }))
        # 破茧 > 常看 > 无关，各自保持热榜原始顺序；截取 limit 后重新编号
        order = {"破茧": 0, "常看": 1, "无关": 2}
        items.sort(key=lambda x: (order.get(x[1]["kind"], 2), x[0]))
        out = []
        for k, (_, d) in enumerate(items[:limit]):
            d["rank"] = k + 1
            out.append(d)
        return out
    except Exception:
        return []


def direction_hotspots(dirs, limit=6, min_play=300000):
    """破茧方向上的「当下热榜」：按收藏搜，标注发布时间。

    知识垂类（地理、芯片、社会学）的爆款多是几年前就发出来的常青内容，
    「最新发布」的第一页播放量只有几百——那不是热点，是没人看的新投稿。
    所以这里按收藏取 top，并带上发布时间（X 天/年前），让用户看到：
    这个方向当下最值得看的，以及它是什么时候发的。时效性用「发布时间」标，
    不硬造一个「今天刚火」的假象。
    """
    if _OFFLINE["down"]:
        return []
    now = int(time.time())
    out, seen = [], set()
    for d in (dirs or []):
        kw = (d.get("kw") or "").strip()
        if not kw or kw in seen:
            continue
        seen.add(kw)
        try:
            videos = search_videos(kw, order="stow", page=1)
            for v in videos[:2]:
                if not _alive(v) or _int(v.get("play")) < min_play:
                    continue
                age = (now - _int(v.get("pubdate"))) // 86400
                if age < 0:
                    age = 0
                out.append({
                    "title": v["title"],
                    "url": f"https://www.bilibili.com/video/{v['bvid']}",
                    "author": v["author"],
                    "play_text": _wan(_int(v.get("play"))),
                    "typename": v.get("typename") or "",
                    "direction": d.get("label") or kw,
                    "age_text": f"{age} 天前" if age < 365 else f"{age // 365} 年前",
                    "kind": "破茧",
                })
        except Exception:
            continue
        if len(out) >= limit:
            break
    return out[:limit]


def status():
    """给 upper 层判断这次是「真联网抓的」还是「吃了缓存/断网」。"""
    return {"offline": bool(_OFFLINE["down"]), "requests": _NET["req"],
            "cache": _cache_path(),
            "cached": len(_cache_load()), "fans": len(_fans_load())}


def reset():
    """每次检测重新给一次机会：上一次断网不该让这一次直接放弃联网。"""
    _OFFLINE["down"] = False
    _NET["req"] = 0
