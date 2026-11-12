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
_MEM_SEARCH = {}             # 本轮搜索内存缓存：同一关键词在不同站之间复用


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


# ---------------------------------------------------------------- 推荐记忆
# 解决「每个报告都一样」的第一层：同一个用户重跑，如果还是同一批人，
# 他会觉得「你就认识这几个人」。这里记住推过谁，短期内降权。
#
# 为什么降权而不是排除：万一某个方向只有一位合格博主，直接排除这一站就空了。
# 降权让「有得换就换，没得换还留得住」。
_SEEN_TTL = 30 * 86400
_SEEN = {"data": None}


def _seen_path():
    return _ws("hunt_seen.json")


def _seen_all():
    if _SEEN["data"] is None:
        now = time.time()
        raw = _read_json(_seen_path()) or {}
        _SEEN["data"] = {str(k): v for k, v in raw.items()
                         if isinstance(v, dict) and now - float(v.get("ts") or 0) < _SEEN_TTL}
    return _SEEN["data"]


def _seen_w(mid):
    """7 天内推过 ×0.45，30 天内 ×0.75，没推过 ×1。

    不能压太狠：压到 0.25 时实测第二轮的资源池从 27 位掉到 12 位——
    老朋友被挤下去，顶上来的新人又过不了质量线，整栏就空了。
    0.45 的力度刚好「有得换就换」，又不至于把池子抽干。
    """
    item = _seen_all().get(str(mid or ""))
    if not item:
        return 1.0
    age = time.time() - float(item.get("ts") or 0)
    return 0.45 if age < 7 * 86400 else 0.75


def seen_mark(items):
    """记下这一轮真正推出去的人。items 可以是 mid，也可以是带 mid 的 dict。"""
    mids = [str(it.get("mid") if isinstance(it, dict) else it) for it in (items or [])]
    mids = [m for m in mids if m and m != "None"]
    if not mids:
        return
    data = _seen_all()
    now = int(time.time())
    for m in mids:
        data[m] = {"ts": now}
    _SEEN["data"] = data
    _write_json(_seen_path(), data)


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
def search_videos(keyword, order="stow", duration=None, page=1, tids=None,
                  use_cache=True, recent_days=0):
    """按关键词搜视频。返回清洗后的列表。

    order=stow 按收藏（默认，代表「值得看」），click 按播放，pubdate 按最新。
    duration 传 None 表示不限时长（本地再按 band 筛，一次拿全档更省请求）；
    传 2 = 10-30 分钟，3 = 30-60 分钟，4 = 60 分钟以上。
    tids 限定分区（36=知识、188=科技、177=纪录片），能挡掉「游戏区的科普史」这类误伤。
    recent_days>0 时附带 pubtime_begin_s / pubtime_end_s，直接向接口要
    「最近 N 天 + 按收藏排序」的结果——实测返回的是 11~107 天前、几百万播放的
    内容，既有真时效又有质量，比从 stow 老片堆里碰运气可靠得多。
    """
    ck = f"v4|{keyword}|{order}|{duration or 'all'}|{page}|{tids or ''}"
    # 只有带时间范围的请求才改 key：不这么做，随包种子缓存里所有旧 key
    # 都会失配，断网演示直接开天窗。
    if recent_days:
        ck += f"|r{recent_days}"
    # 本轮内存缓存：第一站和第二站搜的是同一个关键词（一站要短的、一站要长的），
    # 磁盘缓存 TTL 是 0（每次都要新的），如果不在这里拦一下，
    # 同一个词会在同一轮里被完整搜两遍，白白多花一半请求。
    if ck in _MEM_SEARCH:
        return _MEM_SEARCH[ck]
    if use_cache:
        hit = _cache_get(ck)
        if hit:
            return hit
    if _OFFLINE["down"]:
        # 断网走的种子缓存也要进本轮内存快照：fresh_picks() 靠它挑近期内容，
        # 不写进去的话「断网演示」时新片区块会整块消失。
        got = _cache_get(ck, allow_stale=True) or []
        if got:
            _MEM_SEARCH[ck] = got
        return got

    params = {"search_type": "video", "keyword": keyword, "page": page, "order": order}
    if duration:
        params["duration"] = duration
    if tids:
        params["tids"] = tids
    if recent_days:
        now = int(time.time())
        params["pubtime_begin_s"] = now - int(recent_days) * 86400
        params["pubtime_end_s"] = now
    for attempt in range(2):
        try:
            url = f"{SEARCH_API}?{_sign(params)}"
            j = _http_json(url)
            if j.get("code") == 0:
                out = _clean_videos((j.get("data") or {}).get("result") or [])
                _MEM_SEARCH[ck] = out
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
    got = _cache_get(ck, allow_stale=True) or []
    if got:
        _MEM_SEARCH[ck] = got
    return got


def search_wide(keyword, pages=(1, 2), tids=None, fresh=True):
    """一个关键词，收藏（质量）+ 最新发布（新鲜）各取一半。

    以前只按收藏排，推出来的永远是「长期收藏高的经典老片」——质量稳但没有时效，
    每次跑结果都差不多。改成两路各取一半、交错合并：收藏路保证「值得看」，
    最新发布路保证「刚发的、还在涨的」也能进来。最新路的视频打 fresh 标记，
    后面筛选时播放门槛会放宽，不然新片永远被百万播放的老片压死。

    fresh=False 只走收藏路：资源池有十六个方向，每个方向再翻一遍最新，
    请求数直接翻倍、耗时翻倍，而池子的作用是「这张地图上有谁」，
    不需要「今天刚发的」——新鲜度留给路线的那五站。
    """
    seen, stow, fresh_list = set(), [], []
    # 断网时**不能**在这里 break：search_videos 自己会退回随包的种子缓存，
    # 而 break 会让第二个关键词之后全部空着——「断网也能出真链接」就只剩第一句有效。
    for p in pages:
        for v in search_videos(keyword, order="stow", page=p, tids=tids):
            if v["bvid"] in seen:
                continue
            seen.add(v["bvid"])
            stow.append(v)
    if not fresh:
        return stow
    for p in pages:
        for v in search_videos(keyword, order="pubdate", page=p, tids=tids):
            if v["bvid"] in seen:
                continue
            seen.add(v["bvid"])
            v["fresh"] = True
            fresh_list.append(v)
    # 交错合并：收藏一条、最新一条，两边数量均衡（差 1），自然「各占一半」
    out, n = [], max(len(stow), len(fresh_list))
    for i in range(n):
        if i < len(stow):
            out.append(stow[i])
        if i < len(fresh_list):
            out.append(fresh_list[i])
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
# 每站的作用。写在数据里而不是交给模型——台阶的坡度是设计出来的，
# 不是让模型每次重新解释一遍。报告直接读这里，不再用硬编码字典覆盖，
# 规划层改了站名/换了方向，展示层自动跟上。
_AIM = {
    1: "门槛最低：不换你爱看的形式，只换内容",
    2: "同一类东西里更硬的一端：长片、讲原理，不是盘点",
    3: "换的不再是题材，是解释世界的方式",
    4: "你从没碰过的方向，多开一扇窗",
    5: "万一前几站不合口味，从这里拐",
}

# 第一站：按「你现在看什么」给一扇能跨过去的门。
#
# 只存方向名，关键词从 FRAME_KW 查——上一版这里自己写了一套词，
# 结果「政治学」在这里只有「国际关系|政治制度」（漏了地缘，实测 0 人），
# 在路线里却有 2 人：同一个方向，桥接站空着，第三站有人。
#
# 每品类 6 个方向，都经过实测有货。筛选标准不是「相关性最高」，
# 而是「形式不吓人」：看娱乐的人第一站点开《跨海大桥》不别扭，
# 点开《拓扑学入门》就关掉了。
BRIDGE = {
    "娱乐": ["工业与工程", "古生物", "动物与演化", "地理与地貌", "航空航天", "物理"],
    "影视": ["艺术史", "战争史", "宗教史", "建筑与城市", "政治学", "地理与地貌"],
    "游戏": ["战争史", "芯片与制造", "工业与工程", "航空航天", "密码学", "科学方法"],
    "美食": ["食物与农业", "生态与环境", "地理与地貌", "生物与演化", "动物与演化", "制造业"],
    "知识": ["社会学", "逻辑与推理", "科学方法", "物理", "哲学", "语言学"],
    "科技": ["芯片与制造", "航空航天", "密码学", "电力与能源", "汽车工程", "遗传与基因"],
    "纪录片": ["生物与演化", "社会学", "宗教史", "政治学", "生态与环境", "考古"],
    "人文": ["社会学", "哲学", "宗教史", "艺术史", "语言学", "教育学"],
    "历史": ["战争史", "经济史", "考古", "地图与测绘", "宗教史", "政治学"],
    "财经": ["制造业", "经济史", "博弈论", "政治学", "电力与能源", "食物与农业"],
    "生活": ["地理与地貌", "工业与工程", "食物与农业", "生态与环境", "汽车工程", "建筑与城市"],
    "音乐": ["声学", "艺术史", "宗教史", "语言学", "物理", "哲学"],
    "动物": ["动物与演化", "生物与演化", "古生物", "生态与环境", "免疫与疫苗", "遗传与基因"],
    "运动": ["医学与健康", "神经科学", "免疫与疫苗", "食物与农业", "物理", "生态与环境"],
    "时尚": ["艺术史", "建筑与城市", "制造业", "语言学", "地理与地貌", "食物与农业"],
    "汽车": ["芯片与制造", "制造业", "汽车工程", "电力与能源", "土木工程", "工业与工程"],
    "鬼畜": ["社会学", "工业与工程", "逻辑与推理", "政治学", "密码学", "科学方法"],
    "其他": ["工业与工程", "社会学", "科学方法", "逻辑与推理", "物理", "考古"],
}

# 第三站之后：换一副眼镜用的「框架型」领域——不是补一个题材，而是换一套解释世界的方式。
#
# 这一版从 11 个扩到 37 个，每个方向配 3 个关键词（用 | 分隔）。
#
# 【关键词怎么选——这一条比数量重要】
# 不能直接用领域名。「基建 工程」这种词，UP 主根本不会写在标题里：
# 正经内容写「造桥」「隧道贯通」，倒是跑题内容的 tag 里塞满了「工程」。
# 实测「基建 工程」推上来的是《1998 年之后，中国洪水为什么再没造成特大伤亡》，
# 「海洋 探索」推上来的是《【滴胶】爆肝 300 小时，手工制作—山海鲸》——
# 都跟这个方向没关系，只因为 tag 撞上了。
#
# 所以每个词都必须是**标题里真会出现的实词**：桥梁 / 隧道 / 深海 / 疫苗 / 光刻。
# 搜的时候按这个词搜，过滤时也要求标题含这个词，两头对齐，跑题的进不来。
#
# 淘汰的方向与原因（实测）：
#   心理 学   —— 整栏是「15 秒进入学习状态」「一句话反杀杠精」这类技巧爽文
#   药学 研发 / 法律 实务 / 机械 加工 / 采矿 冶金 / 电力 系统 / 纺织 工艺 / 鉴定 真伪
#             —— 单页合格作者 0，搜回来的全是课程广告或考试资料
#   铁路 交通 / 实验 实录 —— 作者不足 3 人，凑不成一栏
FRAMES = [
    # ── 科学与自然 ──
    ("物理|量子力学|相对论|流体力学", "物理"),
    ("气候|冰川|极端天气", "气候与地球"),
    ("细胞|进化论|物种起源", "生物与演化"),
    ("动物学|演化|动物行为", "动物与演化"),
    ("宇宙|黑洞|天文观测", "天文与宇宙"),
    ("古生物学|化石|恐龙化石", "古生物"),
    ("生态系统|物种|生物多样性", "生态与环境"),
    ("地貌|峡湾|地理", "地理与地貌"),
    # ── 生命与医学 ──
    ("脑科学|神经科学|认知科学", "神经科学"),
    ("免疫系统|疫苗|抗体", "免疫与疫苗"),
    ("病毒|传染病|免疫学", "病毒与传染病"),
    ("基因|DNA|遗传学", "遗传与基因"),
    ("医学|临床|病理", "医学与健康"),
    # ── 人文与制度 ──
    ("社会学|阶层|社会结构", "社会学"),
    ("二战|战役|战争史", "战争史"),
    ("考古发掘|遗址|出土文物", "考古"),
    ("艺术史|名画|绘画史", "艺术史"),
    ("国际关系|政治制度|地缘", "政治学"),
    ("宗教史|佛教|基督教史", "宗教史"),
    ("城市规划|古建筑|建筑史", "建筑与城市"),
    ("哲学史|哲学入门|形而上学", "哲学"),
    ("方言|汉字|文字起源", "语言学"),
    ("经济史|货币史|金融史", "经济史"),
    ("教育学|教育制度|教学方法", "教育学"),
    ("地图史|测绘|疆域", "地图与测绘"),
    ("食品工业|农业|饮食史", "食物与农业"),
    # ── 工程与制造 ──
    ("跨海大桥|隧道|水利工程", "工业与工程"),
    ("芯片|半导体|光刻机", "芯片与制造"),
    ("制造业|生产线|流水线", "制造业"),
    ("航天|运载火箭|卫星", "航空航天"),
    ("光伏|电网|核电", "电力与能源"),
    ("混凝土|结构工程|土木", "土木工程"),
    # 「发动机|底盘|汽车工程」召回的全是评测与试驾，换成这三个词才捞得到原理型内容
    ("变速箱|汽车产业|发动机原理", "汽车工程"),
    ("声学|声波|噪声", "声学"),
    # ── 方法与工具 ──
    ("逻辑学|谬误|推理", "逻辑与推理"),
    ("实验设计|科研方法|论文", "科学方法"),
    ("密码学|加密算法|加密方式", "密码学"),
    ("微积分|数论|拓扑", "数学与逻辑"),
    ("博弈论|纳什|策略", "博弈论"),
]

# 方向名 → 关键词。BRIDGE / 池子 / 路线都从这里查，不再各写一份。
# 上一版 BRIDGE 自己维护了一套词（政治学只写「国际关系|政治制度」，漏了「地缘」），
# 同一个方向在路线里能搜到 2 人，在桥接站里是 0 人——第一站直接空掉。
FRAME_KW = {name: kw for kw, name in FRAMES}

# 实测每个方向按「第一站」口径只捞到 1 位合格博主。
# 它们仍进资源池和备选（「这个方向存在」本身有价值），但排在门和池子的后面：
# 那两处要的是「一定有人能看」，抽到窄方向就等于又把名额让给补位。
WEAK_DIRS = {"天文与宇宙", "古生物", "地理与地貌", "医学与健康", "遗传与基因",
             "经济史", "教育学", "地图与测绘", "声学", "数学与逻辑", "博弈论",
             "哲学"}

# 实测**一个合格博主都捞不到**的方向，已剔除，记在这里防止再加回来：
#   海洋与深海（只剩「恐怖生物」猎奇）、统计与数据（全是考研课）、
#   光学（词太窄，只有课程）、材料科学（「合金」撞 Minecraft 下界合金）、
#   系统思维（「复杂系统/涌现」在 B站 没有大众化内容）、
#   档案与解密（「绝密文件」只捞得到阴谋论）、
#   电影幕后 / 化学 / 时尚 / 运动（换了三到四组实词，合格作者仍为 0）。

# 37 个领域归成 5 个大类。第二站要从「同一个大类里换一个更硬的领域」，
# 而不是「同一个关键词下换一个人」——后者在 B站 根本凑不出来：
# 「跨海大桥」这个词下做长片的只有星球研究所一位，第二站必然落空，
# 补位机制就会把二战的内容挂到「把这件事讲透」的标签下（原来报告里的错位）。
FRAME_CATS = {
    # 自然科学
    "物理": "自然科学", "气候与地球": "自然科学", "生物与演化": "自然科学",
    "动物与演化": "自然科学", "天文与宇宙": "自然科学", "古生物": "自然科学",
    "生态与环境": "自然科学", "地理与地貌": "自然科学",
    # 生命与医学
    "神经科学": "生命医学", "免疫与疫苗": "生命医学", "病毒与传染病": "生命医学",
    "遗传与基因": "生命医学", "医学与健康": "生命医学",
    # 人文与社会
    "社会学": "人文社会", "战争史": "人文社会", "考古": "人文社会",
    "艺术史": "人文社会", "政治学": "人文社会", "宗教史": "人文社会",
    "建筑与城市": "人文社会", "哲学": "人文社会", "语言学": "人文社会",
    "经济史": "人文社会", "教育学": "人文社会", "地图与测绘": "人文社会",
    "食物与农业": "人文社会",
    # 工程与制造
    "工业与工程": "工程制造", "芯片与制造": "工程制造", "制造业": "工程制造",
    "航空航天": "工程制造", "电力与能源": "工程制造", "土木工程": "工程制造",
    "汽车工程": "工程制造", "声学": "工程制造",
    # 方法与工具
    "逻辑与推理": "方法工具", "科学方法": "方法工具", "密码学": "方法工具",
    "数学与逻辑": "方法工具", "博弈论": "方法工具",
}


def _siblings(name):
    """同一大类里、除自己以外的领域（保持 FRAMES 原始顺序）。"""
    cat = FRAME_CATS.get(name)
    if not cat:
        return []
    return [(kw, n) for kw, n in FRAMES if n != name and FRAME_CATS.get(n) == cat]


def _frame_kw(name):
    """方向名 → 关键词串。查不到就退回方向名本身，不让它崩。"""
    return FRAME_KW.get(name) or name

# 机构号/政务号：播放量高但不是「一个人的知识」，推荐给用户没有意义
BAD_AUTHOR = ("共青团", "中央", "政府", "机关", "基地", "电视台", "日报", "晚报", "新闻",
              "广播", "融媒", "宣传部", "智库", "军区", "法院", "检察院", "派出所",
              "党建", "文明办", "关工委", "党校", "新华社", "人民日报",
              # 搬运/资料号：不是内容生产者，推荐过去等于给用户一个网盘
              "自用", "考研", "生财", "搬运", "精选", "网盘", "资料", "资源站",
              "合集", "整理", "转载")

# 这些分区的「视频」几乎都是解说/切片/情绪内容，撑不起「破茧资源」。
# 黑名单只用来做兜底，真正把关的是下面的白名单。
BAD_TYPENAME = {
    "影视杂谈", "影视剪辑", "影视整活", "热点", "日常", "网络游戏", "单机游戏", "手机游戏",
    "综艺", "搞笑", "明星综合", "娱乐杂谈", "娱乐粉丝团", "出行", "三农", "军事",
    "电影", "电视剧", "纪录片解说", "番剧", "动画", "鬼畜", "舞蹈", "音乐现场",
    "翻唱", "演奏", "VOCALOID·UTAU", "美食测评", "探店", "健身", "篮球", "足球",
    "竞技体育", "搞笑短剧", "小剧场", "生活vlog", "搞笑配音",
}

# 只收知识类分区。
#
# 为什么从黑名单改成白名单：黑名单永远补不完。实测三条典型的误伤——
#   「桥梁」→《带朋友玩大坝真是太爽啦！【三角洲动画】》  分区：同人·手书
#   「免疫」→《中秋特辑:免疫必入！深入刺激的乳液手指掏耳》分区：电台（ASMR）
#   「档案」→《【爆率测试】连开1005个机密大保险》        分区：电子竞技
# 它们都通过关键词匹配、播放量、收藏率三道筛子，但一眼就知道不是「破茧资源」。
# 分区是 B站 官方标的，比标题可靠得多：不是知识分区，直接不进。
GOOD_TYPENAME = {
    "科学科普", "人文历史", "社科·法律·心理", "财经商业",
    "计算机技术", "科工机械", "职业职场", "野生技能协会", "极客DIY",
    "设计·创意", "汽车知识科普", "野生动物", "动物综合", "绘画", "音乐教学",
}
# 刻意不收的：校园学习 / 短片 / 数码 / 手工 / 三农 / 家居房产 / 汽车生活。
# 「校园学习」看着像知识，实测混着《出演爆笑特摄剧 二战风云》《Origin 科研绘图上手》
# 和一堆考研速成——标题里带「二战」「科研」，内容跟这个方向没关系，噪声太大；
# 「短片」里是 ASMR 和情感短剧；「数码」是开箱测评。
# 它们都能过播放和收藏门槛，但都不是「破茧」。

# 应试课：有用，但不是破茧——它把已有知识再压一遍，不打开新视角。
# 实测「学会泰勒展开，数学直接开挂」（收藏率 8.9%）、
# 「概率统计期末速成，2 小时冲刺 60 分」（3.5%）都轻松过收藏率门槛：
# 学生真的会存。但对「让推荐页多出一种东西」这件事，毫无帮助。
EXAM_HARD = ("知识点", "考点", "复习", "中考", "高考", "考研", "押题", "速成",
             "期末", "开挂", "必刷", "满分", "真题", "模拟卷", "冲刺", "网课",
             "教材", "习题", "初二", "初三", "高一", "高二", "高三")

# 标题层面的硬否决：这些词出现在标题里，基本就不是知识内容。
# 为什么还要这一层——分区是 UP 主自己选的，会选错也会钻空子：
# 实测《恐龙岛大猎杀（上），工厂被鳄鱼欺负》这种游戏实况，
# 在 B站 上同时挂着「野生动物」「单机游戏」「网络游戏」三个分区；
# 相声《帽子工厂》挂在「校园学习」。白名单挡不住标错的分区，
# 但标题一定会露馅——游戏实况的标题里跑不掉「实况」「开黑」「通关」。
JUNK_TITLE = ("实况", "开黑", "通关", "抽卡", "爆率", "开箱", "相声", "小品",
             # 混剪：「影视化剪辑」「燃向混剪」是二创，不是知识内容
             "混剪", "影视化剪辑", "燃向", "踩点", "盘点向",
             "带你看完", "一口气看完",
              "吃播", "直播回放", "鬼畜", "整活", "混剪", "reaction", "读评论",
              "爆笑", "特摄", "沙雕", "短剧", "搞笑配音",
              # 「借关键词上位」的一类：标题里有那个词，但讲的是别的东西。
              # 实测：「发动机」→《流浪地球苏拉威西三号转向发动机复刻》、
              # 「二战」→《一口气带你看完那些男生必看的二战电影》、
              # 「逻辑与推理」→《由户型图就能推理出命案？》。
              # 它们不是坏内容，但不属于被标注的那个方向——放进去，
              # 用户会觉得「你说的汽车工程，怎么给我一个手办」。
              "复刻", "手办", "道具", "影评", "谜案", "玩具", "开模")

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
                 "考研": 0.5, "押题": 0.4, "速成": 0.5,
                 # 借词上位：内容是影评/小说解读/年度盘点，不是这个方向的知识
                 "盘点": 0.5, "剧集": 0.5, "小说": 0.6}

# 猎奇 / 未解之谜 / 阴谋论：播放量高、收藏也不低，但给不了可验证的知识。
# 实测抓到过「神的禁令，写在20号染色体上」（1118 万播放、13.3 万收藏）、
# 「科学家：已不敢想象」「如何一句话反杀杠精」——收藏率过得了门槛，
# 但把这种东西推给一个想破茧的人，等于用一个更黏的茧换掉旧的。
HYPE_MARK = ("不敢想象", "科学家警告", "神的", "禁忌", "阴谋", "惊天",
             "细思极恐", "颠覆认知", "反杀", "吊打", "封神", "神级", "禁地",
             "外星人", "穿越", "预言", "灵异", "超自然", "神秘力量", "恐怖",
             # 「技巧爽文」：教的是话术，不是认知。收藏率往往很高（人想存下来备用），
             # 但看完不会让你多一个理解世界的角度——实测心理学方向整栏都是这类。
             "杠精", "话术", "拿捏", "套路", "3步", "三步", "一句话", "教你", "学会",
             # 恐慌/标题党：常见于「极端气候」这类方向的营销号
             "竟然", "震惊", "万万没想到", "真相了")
# 命中这些，直接不要（不是降权——这类内容没有「稍微少一点」的价值）
HYPE_HARD = ("未解之谜", "细思极恐", "灵异", "预言", "超自然", "阴谋", "神的",
             "不敢想象", "恐怖程度", "吓尿", "慎入", "恐怖！", "真恐怖",
             # 「……怎么了！」是营销号最典型的一问：其实什么都没解释
             "怎么了")

# 观点型时评：给的是立场，不是能带走的认知。
# 这类内容播放量往往很高（情绪传播快），但收藏率极低——实测「大搞基建不如补民生」
# 285 万播放只有 0.8% 收藏，而同一批里真正的知识内容收藏率都在 2% 以上。
OPINION_MARK = ("不如", "才是", "做对了什么", "正在", "该不该", "凭什么", "谁来", "什么时候",
                "痛", "醒醒", "别再", "真相是", "说白了", "谁在")
OPINION_AUTHOR = ("观察室", "评论", "时评", "说事", "锐评", "视角", "观天下")

# 借题内容：标题里带着领域实词，讲的却是案子、剧情或整活。
# 这类在娱乐区是精品，塞进「工程 / 科学」的方向里就是跑题——
# 实测《土木工程搞刺杀有没有搞头【中国推理01】》412 万播放、37 分钟，
# 靠播放量和时长一定排第一，可它讲的是推理，不是工程。
# 只有在本来就要「案子 / 剧情」的方向里才放行。
CLASH_WORDS = ("刺杀", "命案", "凶手", "谋杀", "悬案", "谍战", "穿越", "重生",
               "开局", "沙雕", "整活", "剧本")
CLASH_KEEP = {"战争史", "考古", "逻辑与推理", "艺术史", "密码学", "政治学", "哲学"}


def _clash_ok(v, label):
    if label in CLASH_KEEP:
        return True
    t = v.get("title") or ""
    return not any(w in t for w in CLASH_WORDS)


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


def _kws_of(kw):
    """一个方向可以带多个近义关键词，用 | 分隔。

    「神经 科学」这一个词在 B站 只搜得到十来个人，换成
    「神经 科学 | 脑科学 | 认知 科学」三个词一起搜，候选作者翻两三倍。
    池子里的人够多，才有「换一批」的余地。
    """
    return [k.strip() for k in str(kw).split("|") if k.strip()]


def _fresh(kw, seen_kw):
    """关键词里不能带用户已经在刷的词——否则等于在茧里再挖深一层。"""
    toks = [t for t in str(kw).split() if len(t) >= 2]
    return not any(t in s or s in t for t in toks for s in (seen_kw or []) if len(s) >= 2)


def _profile_seed(ev, identity, main_cat, top1, total, cat_names):
    """画像指纹：让不同的人拿到不同的路线。

    旧版种子只有「主品类|占比|总数|分区数」四项。绝大多数手机用户抓下来
    都是「娱乐|0.83|180|5」，四项全撞——于是第三、四、五站永远是同一组，
    第一站还固定取 BRIDGE 列表第一项（娱乐 → 基建工程）。
    「每个报告都一样」就是这么来的，个性化其实从没生效过。

    现在把标题高频词、时段结构、重复度、自述、身份都混进指纹，再加一个
    日期盐：同一天内同一个人可复现（演示、答辩时结果稳定），
    换个人、换一天就是另一条路。
    """
    kws = "|".join(sorted({str(w) for w, _ in (ev.get("title_keywords") or [])})[:10])
    slots = "|".join(sorted({
        str(s.get("slot")) for s in (ev.get("hour_slots") or [])
        if (s.get("n") or 0) >= max(3, total // 50)
    }))
    rr = round(float(ev.get("repeat_ratio") or 0), 1)
    n_auth = len(ev.get("authors_all") or [])
    ident = hashlib.md5(str(identity or "").encode("utf-8")).hexdigest()[:6]
    day = time.strftime("%Y%m%d")
    return f"{main_cat}|{round(top1, 2)}|{total}|{len(cat_names)}|{kws}|{slots}|{rr}|{n_auth}|{ident}|{day}"


def directions(ev, m=None, identity=""):
    """算出这条破茧路径：第一站（能走过去）→ 第二站（同类深一层）→ 之后（换框架）。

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
            words = _kws_of(kw)
            if not words:
                continue
            if name in used or any(w in used for w in words):
                continue
            if not _fresh(words[0], seen_kw):
                continue
            used.update(words)
            used.add(name)
            out.append({"key": f"s{step}", "step": step, "step_label": step_label,
                        "label": name, "kw": words[0], "kws": words, "why": why,
                        "aim": _AIM.get(step, ""),
                        "order": "stow", "duration": None, "tids": None,
                        "pick": pick, "need": need})
            return True
        return False

    main_cat = cat_names[0] if cat_names else "娱乐"
    rng = random.Random(_profile_seed(ev, identity, main_cat, top1, total, cat_names))

    # ── 第一站：形式熟悉、门槛最低，先把脚放进一个新领域 ──
    # 只推 1 位：第一站的任务是「让他真的点开并看完」，不是把同领域的人都摆上。
    #
    # 旧版直接取 BRIDGE 列表第一项 —— 娱乐用户的第一站永远是「基建工程」。
    # 现在按画像指纹打乱：同样是娱乐茧，不同的人第一站落在不同方向。
    pool1 = [(_frame_kw(n), n) for n in (BRIDGE.get(main_cat) or BRIDGE["其他"])]
    rng.shuffle(pool1)
    # 第一站一旦搜空，整条路就断了——所以窄方向排到最后
    pool1.sort(key=lambda x: x[1] in WEAK_DIRS)
    why1 = (f"你 {total} 条里「{main_cat}」占 {_pct(top1)}，"
            f"这一站不换你爱看的形式，只换内容")
    if not _add(1, "第一站 · 先看点好看的", pool1, why1, pick="entry", need=1):
        _add(1, "第一站 · 先看点好看的",
             [(_frame_kw(n), n) for n in BRIDGE["其他"]], why1, pick="entry", need=1)

    # ── 第二站：同一大类里更硬的一端。一条线走两级，路径才立得住 ──
    #
    # 旧版第二站用第一站的关键词再搜一遍，想「换个把这件事讲透的人」。
    # 但 B站 一个具体关键词下的长片往往只有一两个号，第一站取走之后第二站就是空的，
    # 补位机制会把别方向的内容挂到「把这件事讲透」标签下——报告的站名和内容对不上。
    # 现在改成「同一个大类、换一个更硬的领域」：跨海大桥（工业与工程）之后是
    # 芯片与制造 / 航空航天 这类同属工程制造的深内容，供给稳，梯度也还在。
    d1 = out[0]
    sib = _siblings(d1["label"])
    rng.shuffle(sib)
    # 窄方向排在后面：先试本大类里供给稳的，真的都占完了才退到窄方向
    sib.sort(key=lambda x: x[1] in WEAK_DIRS)
    picked2 = None
    for kw, name in sib:
        words = _kws_of(kw)
        if not words or name in used or any(w in used for w in words):
            continue
        if not _fresh(words[0], seen_kw):
            continue
        picked2 = (words, name)
        break
    if not picked2:
        # 同大类都被用过（画像很窄时不会发生，但要兜住）
        rest = [( _kws_of(kw), n) for kw, n in FRAMES
                if n != d1["label"] and n not in used]
        rng.shuffle(rest)
        picked2 = rest[0] if rest else ([d1["kw"]], d1["label"] + "·进深")
    words2, name2 = picked2
    used.update(words2)
    used.add(name2)
    out.append({"key": "s2", "step": 2, "step_label": "第二站 · 看深一层",
                "label": name2, "kw": words2[0], "kws": words2,
                "aim": "同一类东西里更硬的一端：长片、讲原理，不是盘点",
                "why": f"「{d1['label']}」那站让你先看得进去；"
                       f"这一站是同一类里更硬的一端，长片、讲原理",
                "order": "stow", "duration": None, "tids": None,
                "pick": "deep", "need": 1})

    # ── 第三到五站：各开一扇门。破茧不是把一个新领域挖到底，
    #    而是让他知道「世界上还有这几个方向存在」——所以横向铺开，每站一个人。
    #
    #    旧版把社会学钉在第三站（frames[:1] 固定），再对剩下的打乱——
    #    所以每个用户打开报告，第三节永远是「社会学」。现在整段打乱，
    #    社会学仍在候选里（它确实是供给最稳的领域之一），但不再固定当门面。
    frames = []
    for kw, name in FRAMES:
        words = _kws_of(kw)
        if not words or name == d1["label"] or name in used:
            continue
        if any(w in used for w in words):
            continue
        frames.append((words, name))
    rng.shuffle(frames)
    # 第三到五站是用户真正会点开的门，先给供给稳的方向；
    # 只有 1 位候选的窄方向排到后面兜底（它们更适合出现在资源池里）。
    frames.sort(key=lambda x: x[1] in WEAK_DIRS)
    labels = [(3, "第三站 · 换一副眼镜"), (4, "第四站 · 再开一扇门"),
              (5, "第五站 · 顺手多带一个")]
    for (step, lab), (words, name) in zip(labels, frames):
        out.append({"key": f"s{step}", "step": step, "step_label": lab,
                    "label": name, "kw": words[0], "kws": words,
                    "aim": _AIM.get(step, ""),
                    "why": f"你的记录里没有「{name}」——这一站是全新的框架，"
                           f"不是换个题材继续看",
                    "order": "stow", "duration": None, "tids": None,
                    "pick": "entry", "need": 1})
        used.update(words)
        used.add(name)

    # ── 备选池：再铺几个方向，让人「有得挑」而不是只有五条 ──
    extra_pool = []
    for c in cat_names[1:4]:
        extra_pool.extend((_frame_kw(n), n) for n in (BRIDGE.get(c) or []))
    extra_pool.extend(FRAMES)
    rng.shuffle(extra_pool)
    for _ in range(2):
        _add(0, "备选方向", extra_pool,
             f"你 {total} 条里只有 {len(cat_names)} 个分区，这些是你还没碰过的地界",
             pick="entry", need=3)

    # 长内容短板单独提一句，作为第一站的注解（不新增站，避免又变成清单）。
    # 只在证据层真的算出了这个比例时才提——字段缺失时说「只占 0%」是假话。
    if ("long_form_ratio" in ev and long_ratio < 0.2) or (0 < avg < 240):
        out[0]["tip"] = f"你 10 分钟以上的只占 {_pct(long_ratio)}，先从短的开始"
    return out


def repair_dirs(dirs, cands, exclude=None, seed="", tries=4):
    """哪一站一个人都没捞到 → 把那个方向换掉，别让上层用别的方向顶替。

    这是「站名和内容对不上」的根治点。报告的站名取自方向名；某个方向搜空时，
    上层只能「补位」——把另一个方向的人挂到这一站上，于是出现
    「第二站·看深一层」配一条二战视频、第三站标「教育学」放的是教育批判时评。
    在展示层改文案只是遮住症状，换掉方向才是真的。

    返回 (新 dirs, 追加后的 cands)。替代方向只从实测有货的方向里挑。
    """
    exclude = exclude or set()
    filled = {c.get("step") for c in cands if c.get("step")}
    out = list(dirs)
    extra = list(cands)
    rnd = random.Random("repair|" + str(seed))
    for i, d in enumerate(out):
        st = d.get("step")
        if not st or st in filled:
            continue
        used = {x.get("label") for x in out}
        # 同类里优先（台阶的坡度不变），其次是全局供给最稳的方向
        near = [n for _, n in _siblings(d.get("label") or "") if n not in used]
        far = [n for _, n in FRAMES if n not in used and n not in WEAK_DIRS]
        rnd.shuffle(near)
        rnd.shuffle(far)
        for name in (near + far)[:tries]:
            nd = dict(d)
            kw = _frame_kw(name)
            nd.update({"label": name, "kw": _kws_of(kw)[0], "kws": _kws_of(kw)})
            nd["why"] = (f"你的记录里没有「{name}」——这一站是全新的框架，"
                         f"不是换个题材继续看")
            if st == 2:
                nd["why"] = (f"「{out[0].get('label')}」那站让你先看得进去；"
                             f"这一站是同一类里更硬的一端，长片、讲原理")
            got = hunt_one(nd, exclude=exclude, topn=3, pages=(1, 2))
            if not got and st == 2:
                # 深片实在没有，退回短一点的同一方向：宁可短，也不要站名错
                nd["pick"] = "entry"
                got = hunt_one(nd, exclude=exclude, topn=3, pages=(1, 2))
                if got:
                    nd["step_label"] = "第二站 · 换个方向"
                    nd["aim"] = "同一类里换一个方向：先打开入口，不追求时长"
            if got:
                out[i] = nd
                extra.extend(got)
                filled.add(st)
                break
    return out, extra


# ---------------------------------------------------------------- 聚合
def _fans_w(fans):
    """粉丝量权重——**中腰部最高，超头部反而降权**。

    旧版是单调递增（百万粉 ×1.35），结果每个用户拿到的都是 B站 知识区
    最有名的那二十个号：它们不是不好，是「不需要被推荐」——用户首页上
    早就刷到过，推给他等于什么都没说。

    真正被漏掉的是 5-20 万粉这一档：有稳定产出、有专业度、还没被算法
    推成通识符号。把权重峰值放在这里，推荐名单才会换一批人；
    上了千万粉的通识号压到 0.75——它们不是不好，是「不需要被推荐」，
    用户首页上早就刷到过，推给他等于什么都没说。
    1 万粉以下仍压到 0.6：太小众，用户点开看不到播放量会先怀疑。
    """
    f = _int(fans)
    if f >= 10000000:
        return 0.75
    if f >= 5000000:
        return 0.82
    if f >= 2000000:
        return 0.90
    if f >= 500000:
        return 1.00
    if f >= 200000:
        return 1.16
    if f >= 50000:
        return 1.25
    if f >= 20000:
        return 1.22
    if f >= 10000:
        return 0.95
    return 0.60


# 「人人都刷到过」的通识泛讲：不是差内容，但推荐它等于没推荐。
GENERIC_MARK = ("99%的人", "你一定不知道", "冷知识", "涨知识", "一分钟了解",
                "三分钟看懂", "5分钟看懂", "全网最全", "盘点", "合集推荐",
                "你绝对", "居然", "竟然", "原来是这样")

# 系列化倾向：愿意做长线的人，比只做一条爆款的人更值得跟。
_SERIES_RE = re.compile(
    r"[（(【\[]\s*[1-9１-９]\s*[)）】\]]"     # （1）（2）【1】
    r"|第[一二三四五六七八九十\d]+[集讲期课卷]"   # 第三集 / 第2讲
    r"|[Pp]\s?[1-9]\b"                     # P1 / p2
    r"|[Ee][Pp]\s?0?[1-9]\b"               # EP01
)


def _generic_w(v):
    """通识泛讲降权：命中越多降得越狠。

    这类内容不是差，是「推荐它等于没推荐」——用户首页上早就有。
    """
    text = (v.get("title") or "") + (v.get("tag") or "")
    n = sum(1 for k in GENERIC_MARK if k in text)
    if n >= 2:
        return 0.62
    if n == 1:
        return 0.80
    return 1.0


def _shape_w(v):
    """内容形状：系列化 + 标题长度。

    系列化说明这个人在做长线，不是蹭一条爆款。
    长度用来区分「讲清楚一件事」和「标题党」：正经知识内容的标题通常在
    10-34 字之间——再短就只剩情绪词，再长是关键词堆砌。
    """
    title = v.get("title") or ""
    w = 1.0
    if _SERIES_RE.search(title):
        w *= 1.12
    n = len(re.sub(r"\s", "", title))
    if 10 <= n <= 34:
        w *= 1.06
    elif n < 8:
        w *= 0.90
    return w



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
        w *= 0.60          # 一个就够可疑了：「恐怖程度不断升级」这种标题撑不起信任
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


def _score(v, hits, fans=0, pick="entry", use_seen=True):
    """挑代表视频的分数：播放量打底，收藏率加权，粉丝量与时长修正。

    播放量开 0.45 次方：100 万和 1000 万差了 10 倍播放，但不该差 10 倍优先级。
    """
    base = (_int(v.get("play")) ** 0.45)
    fav = min(float(v.get("fav_rate") or 0), 0.15)
    base *= (1 + fav * 14)                    # 收藏率 3% → ×1.42；8% → ×2.1
    base *= (1 + 0.15 * max(0, hits - 1))     # 同一作者多条命中 = 稳定输出
    base *= _fans_w(fans)
    base *= _title_w(v)
    base *= _generic_w(v)
    base *= _shape_w(v)
    base *= _dur_w(v.get("sec"), pick)
    base *= _opinion(v, v.get("author") or "")
    if use_seen:
        base *= _seen_w(v.get("mid"))         # 最近推过的人往后站
    return round(base, 1)


def _relevant(v, kw):
    """搜索接口是分词模糊匹配：搜「技术史 科普」会把《…削弱史》也带回来。

    只看**标题**，不看 tag 和分区。这一条是实测出来的：
    旧版把 tag 也算进"相关"，结果「基建 工程」推上来
    《1998 年之后，中国洪水为什么再没造成特大伤亡？》——它 tag 里塞了"工程"；
    「海洋 探索」推上来《【滴胶】爆肝 300 小时，手工制作—山海鲸》——
    tag 里有"海洋"。标题里一个词都没有，内容跟这个方向毫无关系。
    tag 是 UP 主自己填的，不是内容属性；标题才是他真正在讲什么。
    """
    title = v.get("title") or ""
    toks = [t for t in str(kw).split() if len(t) >= 2]
    return (not toks) or any(t in title for t in toks)


def _author_ok(name):
    return bool(name) and not any(b in name for b in BAD_AUTHOR)


def _typename_ok(name):
    """只收知识类分区。没有分区信息时放行（种子缓存可能缺字段）。"""
    n = (name or "").strip()
    return (not n) or n in GOOD_TYPENAME


def _typename_bad(name):
    return (name or "").strip() in BAD_TYPENAME


def _exam_ok(v):
    """应试课直接不要：它让人更会考试，不让人多一个看世界的角度。"""
    text = (v.get("title") or "") + (v.get("tag") or "")
    return not any(k in text for k in EXAM_HARD)


def _junk_ok(v):
    """标题层面的垃圾拦截：游戏实况、相声小品、开箱、鬼畜、借词上位。"""
    text = (v.get("title") or "")
    if any(k in text for k in JUNK_TITLE):
        return False
    # 「电影」要分两种：讲拍摄/特效/导演的是知识（电影幕后），
    # 讲剧情、做盘点的是影评。实测《一口气带你看完那些男生必看的二战电影》
    # 顶着「二战」进了战争史那一站，收藏率 6.1%，规则排序根本压不住。
    if "电影" in text and not any(k in text for k in
                                 ("幕后", "拍摄", "摄影", "导演", "特效", "剪辑手法")):
        return False
    return True


def _pick_by_band(items, pick):
    """按时长分档挑。入口站要短、进深站要长，两站形成坡度而不是同一批人换排序。"""
    if pick == "entry":
        got = [v for v in items if not _is_collection(v) and v["sec"] <= ENTRY_MAX_SEC]
        if len({v["author"] for v in got}) < 2:      # 太严就退一步，别把方向搜空
            got = [v for v in items if not _is_collection(v)]
    else:
        # 进深站优先 15 分钟以上的长片；不够就退到 8 分钟。
        # 原来要求 20 分钟，实测工业、材料这类方向根本没有那么多长片，
        # 第二站经常一条都搜不到，只能让别的领域补位——
        # 于是「第二站·把这件事讲透」后面挂着一条二战内容。
        # 「讲透」靠的是讲得清楚，不是时长数字。
        got = [v for v in items if v["sec"] >= 900]
        if len({v["author"] for v in got}) < 2:
            got = [v for v in items if v["sec"] >= MIN_SEC]
    return got


def pool_directions(used=None, per=3, limit=20, fixed=6, seed=""):
    """资源池：把领域并列铺开，每个领域要几位博主。

    和 directions() 的分工：
      directions() 是一条**路线**——有台阶、有先后，用来让人迈出第一步；
      pool_directions() 是一张**地图**——并列、可按兴趣挑，用来让人有得选。

    只有路线没有地图，用户会觉得「你就给我五个人」；
    只有地图没有路线，用户不知道从哪开始。两个都要。

    为什么不是「全抓」：库里有三十多个领域，全抓要发两百多个请求，
    用户等到一半就关了。所以前 fixed 个是实测供给最稳的（保证每次都有货），
    后面从剩下的里按画像抽，凑到 limit 个——库大保证「不同人看到不同领域」，
    抽样保证「一次别等太久」。

    fixed 从 12 降到 6：12 个固定方向意味着**任何两个人的池子前 12 栏一模一样**，
    换个画像打开还是「物理 / 气候 / 生物 / 动物 / 神经 / 免疫」这一串。
    留 6 个保底，其余 14 个按画像指纹抽，方向不重样。

    每个方向只用前两个关键词：第一个是主词，第二个补供给；
    池子求「这个人存在」，不求「搜得干净」，第三个词留给路线去用。
    """
    used = used or set()
    items = []
    for kw, name in FRAMES:
        words = _kws_of(kw)
        if not words or name in used or any(w in used for w in words):
            continue
        items.append((words[:2], name))
    # 稳定排序：供给稳的方向在前（保持 FRAMES 原顺序，便于人工核对），窄方向垫底。
    # 池子每栏要过 30 万播放 + 3 万粉 + 1% 收藏，窄方向基本只有 1 个人能过线，
    # 把它们排进 fixed 名额等于用「只有一栏」换掉「三栏都有货」。
    items.sort(key=lambda x: x[1] in WEAK_DIRS)
    head, tail = items[:fixed], list(items[fixed:])
    tail_solid = [x for x in tail if x[1] not in WEAK_DIRS]
    tail_weak = [x for x in tail if x[1] in WEAK_DIRS]
    if seed:
        r = random.Random("pool|" + str(seed))
        r.shuffle(tail_solid)
        r.shuffle(tail_weak)
    else:
        random.shuffle(tail_solid)
        random.shuffle(tail_weak)
    room = max(0, limit - len(head))
    picked = head + tail_solid[:room] + tail_weak[:max(0, room - len(tail_solid))]
    out = []
    for words, name in picked:
        out.append({
            "key": "pool|" + words[0], "step": 0, "step_label": "资源池",
            "label": name, "kw": words[0], "kws": words, "why": "",
            "order": "stow", "duration": None, "tids": None,
            "pick": "entry", "need": per,
        })
    return out


def hunt_one(direction, exclude=None, topn=2, pages=(1, 2), fresh=True, use_seen=True):
    """一个方向 → 至多 topn 位真实博主（每人带一条代表视频）。

    多关键词合并，不再「搜到一个够用的就停」。旧版每个方向只有 1 个词、
    2 页、十几个作者，挑 2 位——池子就那么大，换个用户还是这批人。
    现在把同一方向的同义词全搜一遍（社会学 / 社科 / 社会观察），
    候选作者数翻两三倍，「换人」才有得换。
    """
    exclude = {a.strip() for a in (exclude or set()) if a and a.strip()}
    kws = []
    for raw in (direction.get("kws") or [direction["kw"]]):
        kws.extend(_kws_of(raw))
    pick = direction.get("pick") or "entry"
    chosen_kw, videos, seen_bvid = "", [], set()
    for kw in kws:
        raw = search_wide(kw, tids=direction.get("tids"), pages=pages, fresh=fresh)
        base = [v for v in raw
                if _relevant(v, kw) and _alive(v) and _hype_ok(v) and _exam_ok(v)
                and _junk_ok(v) and _clash_ok(v, direction.get("label"))
                and _author_ok(v["author"]) and v["author"] not in exclude]
        if not base:
            continue
        # 只留知识分区。这里**不设兜底**——兜底等于把白名单作废：
        # 实测「桥梁」在知识分区里搜不到货时，兜底会放进来游戏区的
        # 《带朋友玩大坝真是太爽啦》。宁可这一栏空着，也不要烂内容。
        got = _pick_by_band([v for v in base if _typename_ok(v.get("typename"))], pick)
        if not got:
            continue
        if not chosen_kw:
            chosen_kw = kw
        for v in got:
            if v["bvid"] not in seen_bvid:
                seen_bvid.add(v["bvid"])
                videos.append(v)
    if not videos:
        return []

    by_author = collections.defaultdict(list)
    for v in videos:
        by_author[v["author"]].append(v)

    fs = fans_batch([vs[0]["mid"] for vs in by_author.values()])

    cands = []
    for author, vs in by_author.items():
        best = max(vs, key=lambda v: _score(v, len(vs), fs.get(v["mid"], 0), pick, use_seen))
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
            "score": _score(best, len(vs), fans_n, pick, use_seen),
        })
    cands.sort(key=lambda c: -c["score"])
    return cands[:topn]


def hunt(dirs, exclude=None, per_dir=3, pages=(1, 2), fresh=True, use_seen=True):
    """多个方向 → 一批候选博主。同一个人只出现一次。

    这里**不按 need 截断**：每个方向都吐 per_dir 个候选，谁进主推、谁做备选
    由上层按站分配。截断在这里做过一次，上层就只能看到 5 个人，
    备选区永远是空的——「收集足够多的博主」就是在这里丢掉的。

    注意 exclude 要带上已选的人：第二站和第一站搜的是同一个关键词，
    如果不把第一站的人排掉，第二站的名额会全被同一批高分作者占掉，
    最后只剩一条——看起来像「这个领域只有一个人」，其实是排重排掉了。

    pages 给资源池用：池子有十几个方向，每个方向只翻 1 页，
    否则一次检测要发四百多个请求，用户等到一半就关了。
    """
    picked, seen = [], set()
    base_exclude = {a.strip() for a in (exclude or set()) if a and a.strip()}
    for d in dirs:
        # 每一站都排掉本轮已经取走的人。
        # 旧版对进深站特批「不排」，是因为第一站和第二站搜同一个关键词，
        # 排掉之后第二站就空了；现在第二站换了同类里的另一个领域（见 directions），
        # 两站本来就不该出现同一个人——排掉反而让它去捞更深一层的号。
        ex = base_exclude | seen
        got = hunt_one(d, exclude=ex, topn=per_dir, pages=pages,
                       fresh=fresh, use_seen=use_seen)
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
        now = int(time.time())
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
            # 全站热榜也要有时间锚点：光写「今天在看」却没有发布时间，
            # 答辩一问「怎么证明是今天的」就答不上来。popular 接口带 pubdate。
            pub = _int(v.get("pubdate"))
            age = max(0, (now - pub) // 86400) if pub else None
            age_text = ("" if age is None else
                        "今天" if age == 0 else
                        f"{age} 天前" if age < 365 else f"{age // 365} 年前")
            items.append((i, {
                "title": title, "bvid": bvid,
                "url": f"https://www.bilibili.com/video/{bvid}",
                "author": author, "play": _int(stat.get("view")),
                "play_text": _wan(_int(stat.get("view"))),
                "typename": typename, "kind": kind, "age_text": age_text,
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


def fresh_picks(dirs, limit=6, max_age_days=180, min_play=100000):
    """从本轮已经搜到的结果里，挑「近期发布、质量也已经被验证」的内容。

    为什么不直接推 order=pubdate 的结果
    ------------------------------------
    随包缓存实测：pubdate 路 1353 条，播放中位数 132、90 分位 1669，
    只有 1 条 ≥15 万； sociology/声学/芯片 三路第一页共 18 条长视频，
    全是 2 天前、播放 4~301 的投稿，内容是「暗黑心理学」「单词速记」
    「考研经验」。旧版把「收藏路 + 最新路各一半」合并后又用 15 万播放去卡，
    等于把最新路整个关掉，推出来的仍是 stow 路 3~6 年前的老片——
    这正是「改过一次却没效果」的根因；而硬把几百播放的投稿塞进去，
    只会用垃圾换掉质量，同样不是用户要的时效性。

    真正同时具备「新」和「值得看」的，是**按收藏搜到的结果里发布时间很近的那些**：
    同一份缓存里 stow 路近 90 天有 37 条，例如 14 天前 35 万播放的
    《钱到底是什么？》、26 天前 94 万播放的黑洞观测、53 天前 213 万播放的
    后发国家工业化拆解。所以这里改为：扫本轮 _MEM_SEARCH 里所有 stow 结果，
    卡近 90 天 + 10 万播放 + 全套内容筛子，破茧方向命中优先、越新越靠前。

    零额外请求：这些结果是 hunt() 为算路线/资源池时已经搜过并缓存的。
    """
    now = int(time.time())
    label_of = {}
    for d in (dirs or []):
        for raw in (d.get("kws") or [d.get("kw") or ""]):
            for kw in _kws_of(raw):
                if kw:
                    label_of.setdefault(kw, str(d.get("label") or kw))
    sources = []
    # ① 联网主源：直接向接口要「近 N 天 + 按收藏排序」的结果。
    #    实测「芯片」近 180 天返回 20 条，全是 11~107 天前、200~376 万播放的内容，
    #    既有真时效又有质量；最多 5 个方向 × 1 个请求，不给流水线加太多负担。
    if not _OFFLINE["down"]:
        for d in (dirs or [])[:5]:
            kws = []
            for raw in (d.get("kws") or [d.get("kw") or ""]):
                kws.extend(_kws_of(raw))
            kw = kws[0] if kws else ""
            if not kw:
                continue
            try:
                vs = search_videos(kw, order="stow", page=1, tids=d.get("tids"),
                                   recent_days=max_age_days)
            except Exception:
                vs = []
            sources.append((kw, str(d.get("label") or kw), 0, vs or []))
    # ② 断网兜底 + 补充：本轮已搜过的普通 stow 结果（含随包种子缓存）。
    #    带 |r 的是 ① 刚发的带时间范围请求，跳过以免同一条算两遍。
    for ck, videos in list(_MEM_SEARCH.items()):
        if "|stow|" not in ck or "|r" in ck:
            continue
        kw = ck.split("|")[1]
        sources.append((kw, label_of.get(kw, kw),
                        0 if kw in label_of else 1, videos or []))
    buckets = []
    for kw, label, priority, videos in sources:
        for v in videos:
            pub = _int(v.get("pubdate"))
            age = (now - pub) // 86400 if pub else 10 ** 6
            if age < 0 or age > max_age_days:
                continue
            play = _int(v.get("play"))
            if play < min_play:
                continue
            if not (_alive(v) and _relevant(v, kw) and _hype_ok(v)
                    and _exam_ok(v) and _junk_ok(v) and _clash_ok(v, label)
                    and _author_ok(v.get("author") or "")
                    and _typename_ok(v.get("typename"))):
                continue
            buckets.append((priority, age, -play, label, v))
    # 破茧方向的先排；同优先级里越新越前；同一天里播放高的先排
    buckets.sort(key=lambda x: (x[0], x[1], x[2]))
    out, seen, seen_author = [], set(), set()
    for priority, age, negplay, label, v in buckets:
        if len(out) >= limit:
            break
        if v["bvid"] in seen:
            continue
        # 同系列分两期（「锐评逻辑谬误」/「…第二期」）别占掉两个名额，
        # 一个作者在这一块里只留一条，剩下的名额留给别的方向。
        author = v.get("author") or ""
        if author and author in seen_author:
            continue
        seen.add(v["bvid"])
        if author:
            seen_author.add(author)
        out.append({
            "title": v["title"],
            "url": f"https://www.bilibili.com/video/{v['bvid']}",
            "author": v.get("author") or "",
            "play": -negplay, "play_text": _wan(-negplay),
            "age_days": age,
            "age_text": ("今天" if age == 0 else
                         f"{age} 天前" if age < 365 else f"{age // 365} 年前"),
            "typename": v.get("typename") or "",
            "direction": label,
            "why": ("本月上新" if age <= 30 else
                    "近三个月上新" if age <= 90 else "近半年上新"),
            "kind": "新片", "fresh": True,
        })
    return out


def direction_hotspots(dirs, limit=6, min_play=300000, fresh=None):
    """破茧方向上的「当下」内容：近期新片优先，常青兜底且明确标注。

    旧版这里按收藏搜，回来的是 3~6 年前的老片，却挂在「近期热点」标题下、
    标着「3 年前」自相矛盾。现在先把 fresh_picks() 抓到的真新片放前面，
    不够才用按收藏搜的常青片补，并在 age_text 前加「常青」二字：
    不硬造「今天刚火」的假象，也不把好内容因为是老片就藏起来。
    """
    now = int(time.time())
    out = []
    for f in (fresh or [])[:limit]:
        out.append({
            "title": f.get("title") or "", "url": f.get("url") or "",
            "author": f.get("author") or "", "play_text": f.get("play_text") or "",
            "typename": f.get("typename") or "", "direction": f.get("direction") or "",
            "age_text": f.get("age_text") or "", "kind": "破茧",
            "why": f.get("why") or "近期上新", "fresh": True,
        })
    if _OFFLINE["down"] or len(out) >= limit:
        return out[:limit]
    seen = {x.get("url") for x in out}
    for d in (dirs or []):
        if len(out) >= limit:
            break
        kw = (d.get("kw") or "").strip()
        if not kw or kw in seen:
            continue
        seen.add(kw)
        try:
            videos = search_videos(kw, order="stow", page=1)
            for v in videos[:2]:
                if not _alive(v) or _int(v.get("play")) < min_play:
                    continue
                age = max(0, (now - _int(v.get("pubdate"))) // 86400)
                out.append({
                    "title": v["title"],
                    "url": f"https://www.bilibili.com/video/{v['bvid']}",
                    "author": v["author"],
                    "play_text": _wan(_int(v.get("play"))),
                    "typename": v.get("typename") or "",
                    "direction": d.get("label") or kw,
                    "age_text": (("常青 · " if age >= 365 else "")
                                 + (f"{age} 天前" if age < 365 else f"{age // 365} 年前")),
                    "kind": "破茧", "evergreen": age >= 365,
                })
                if len(out) >= limit:
                    break
        except Exception:
            continue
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
    _SEEN["data"] = None       # 推荐记忆重新读盘：上一轮刚写完，别用旧快照
    _MEM_SEARCH.clear()        # 新一轮要新结果，不能复用上一轮的搜索
