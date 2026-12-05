"""抖音观看记录采集（cookie 直连版）—— 给「只有 IE」的机器用。

和 bili_api.py 是同一套思路，只是换了平台：

    douyin_live.py  开一个 Chromium 页面，在页面里 fetch，浏览器自动带 cookie（要 CDP）
    douyin_api.py   从 IE 的 cookie 库读出 sessionid，Python 自己带 cookie 请求（不要浏览器）

为什么这条路能成：抖音这几个 web 接口（history / favorite / listcollection）对
**登录态**的要求是 cookie，签名参数 a_bogus 由页面里的 webmssdk 顺手加上——但它
不是硬门槛：不带签名的裸请求，服务端会先判登录态，未登录就回 `status_code=8`。
也就是说「有登录 cookie」才是卡点，「能不能算签名」不是。所以从 IE 里把
sessionid 读出来带上，就能直接拿数据，全程不需要任何浏览器自动化。

请求参数、翻页游标、字段解析、按游标插值补观看时间，全部照搬 douyin_live.py 里的
_PAGE_JS / _FINALIZE_JS，产出同一个 payload 结构（schemaVersion=2 + records 三段），
所以入库、报告、前端不需要区分这两条路。
"""
import json
import time
from datetime import datetime, timezone

import requests

import douyin_live as dl
import ie_cookie

HOME = "https://www.douyin.com/"
LOGIN_URL = "https://www.douyin.com/"
API = "https://www.douyin.com"

# 2024 起 web 接口要求完整公共参数，只传 count/max_cursor 会回 code 4
BASE = {
    "device_platform": "webapp",
    "aid": "6383",
    "channel": "channel_pc_web",
    "os_method": "1",
    "os_platform": "WIN",
    "version_code": "170400",
    "version_name": "17.4.0",
}

PS = 20                     # 观看历史/点赞 单页条数（和页面里一致）
FAV_PS = 10
MAX_PAGES = 300
RETRY = 3
TIME_BUDGET = 240           # 秒；超了就带着已采到的收尾，不无限翻

UA = ("Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/109.0.0.0 Safari/537.36")

# 抖音的登录态就这几个；少一个都可能导致「已登录」判成未登录
COOKIE_NAMES = ("sessionid", "sessionid_ss", "sid_tt", "sid_guard", "ttwid",
                "msToken", "odin_tt", "passport_csrf_token", "UIFID",
                "s_v_web_id", "tt_webid", "tt_webid_v2", "__ac_nonce")


# --------------------------------------------------------------------------
# cookie：从 IE 的库里取
# --------------------------------------------------------------------------
def cookies():
    """返回 IE 里抖音的登录 cookie；没有 sessionid 就算没登录。"""
    ck = ie_cookie.load_for("douyin.com", COOKIE_NAMES)
    if not _has_session(ck):
        ck2 = ie_cookie.load_for("douyin.com")
        for k in COOKIE_NAMES:
            if not ck.get(k) and ck2.get(k):
                ck[k] = ck2[k]
    return ck if _has_session(ck) else {}


def _has_session(ck):
    return bool(ck.get("sessionid") or ck.get("sessionid_ss") or ck.get("sid_tt"))


def has_login():
    return bool(cookies())


def describe():
    ck = cookies()
    if not ck:
        return "IE 里的抖音登录态：无"
    names = [k for k in ("sessionid", "sessionid_ss", "sid_tt", "ttwid", "msToken") if ck.get(k)]
    return "IE 里的抖音登录态：有（%s）" % "、".join(names)


# --------------------------------------------------------------------------
# HTTP：会话 + 退避
# --------------------------------------------------------------------------
def _session(ck):
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Referer": HOME,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    for k, v in (ck or {}).items():
        try:
            s.cookies.set(k, v, domain=".douyin.com")
        except Exception:
            pass
    return s


def _api(session, path, params=None, timeout=(8, 20)):
    """请求一个 web 接口。返回 (json|None, 错误说明)。

    抖音的风控不返回 4xx，而是 200 + 空列表 + status_code；所以这里只在
    网络层失败时重试，业务状态交给调用方判断（别把「未登录」当成「网络抖动」）。
    """
    p = dict(BASE)
    p.update(params or {})
    url = API + path
    last = ""
    for attempt in range(RETRY):
        try:
            r = session.get(url, params=p, timeout=timeout)
        except requests.exceptions.Timeout:
            last = "请求超时（网络慢或被墙）"
        except requests.exceptions.RequestException as e:
            last = "网络错误：%s" % str(e)[:80]
        else:
            try:
                return r.json(), ""
            except ValueError:
                # 风控偶尔不返回 JSON，而是验证页/空包——把开头一段带上，日志里能看出是哪种
                snippet = (r.text or "")[:80].replace("\n", " ")
                last = "接口返回的不是 JSON（HTTP %s）：%s" % (r.status_code, snippet)
        time.sleep(0.8 * (attempt + 1))
    return None, last


def _status(j):
    try:
        return int((j or {}).get("status_code") or 0)
    except (TypeError, ValueError):
        return 0


# --------------------------------------------------------------------------
# 身份
# --------------------------------------------------------------------------
def whoami(session):
    """确认登录态还有效。返回 (sec_uid, 错误, 附加信息)。"""
    j, err = _api(session, "/aweme/v1/web/user/profile/self/")
    if j is None:
        return "", err or "读取登录状态失败", {}
    if _status(j) == 8:
        return "", "抖音登录态已失效，请在 IE 里重新登录一次抖音", \
               {"need_login": True, "login_url": LOGIN_URL, "via": "ie_cookie"}
    u = (j.get("user") or j.get("user_info") or j.get("data") or {})
    if not isinstance(u, dict):
        u = {}
    sec = str(u.get("sec_uid") or u.get("sec_user_id") or "")
    return sec, "", {"probe": json.dumps(j, ensure_ascii=False)[:160]}


# --------------------------------------------------------------------------
# 逐条转换（照搬 _FINALIZE_JS 的 conv）
# --------------------------------------------------------------------------
def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0
    return f if f == f and f not in (float("inf"), float("-inf")) else 0


def _item_ts(it):
    """行为时间（秒）。没有就返回 0——绝不拿 create_time（发布时间）冒充。"""
    for k in ("watch_time", "view_time", "last_view_time", "update_time", "like_time"):
        v = _num(it.get(k))
        if v:
            return int(v / 1000) if v > 1e12 else int(v)
    return 0


def _iso(ts):
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (OverflowError, OSError, ValueError):
        return ""


def convert(item, source):
    """一条接口原始记录 → 入库格式（与 douyin_live 的 conv 逐字段一致）。"""
    aw = (item.get("aweme_info") if isinstance(item.get("aweme_info"), dict) else item) or {}
    st = aw.get("statistics") or {}

    topics = []
    for t in (aw.get("text_extra") or aw.get("tag_list") or []):
        if not isinstance(t, dict):
            continue
        n = t.get("hashtag_name") or t.get("tag_name") or t.get("tagName")
        if n:
            topics.append(str(n).lstrip("#"))

    ts = _item_ts(item)
    # 抖音 aweme 的 video.duration 是**毫秒**，直接当秒用会得到 141067 秒这种数
    dur_raw = _num((aw.get("video") or {}).get("duration")) or _num(aw.get("duration"))
    dur = int(round(dur_raw / 1000)) if dur_raw > 1000 else int(round(dur_raw))

    vid = str(aw.get("aweme_id") or "")
    author = aw.get("author") or {}
    wc = item.get("watch_completed")

    return {
        "id": vid,
        "videoId": vid,
        "title": str(aw.get("desc") or "").strip() or "未命名视频",
        "author": str(author.get("nickname") or ""),
        "authorId": str(author.get("sec_uid") or ""),
        "url": ("https://www.douyin.com/video/" + vid) if vid else "",
        "occurredAt": _iso(ts),
        "durationSeconds": dur if dur > 0 else 0,
        "watchCompleted": None if wc is None else int(_num(wc)),
        "topics": topics,
        "stats": {
            "play": int(_num(st.get("play_count"))),
            "digg": int(_num(st.get("digg_count"))),
            "comment": int(_num(st.get("comment_count"))),
            "share": int(_num(st.get("share_count"))),
            "collect": int(_num(st.get("collect_count"))),
        },
        "source": source,
    }


# --------------------------------------------------------------------------
# 拉取（按游标翻页 + 按游标区间补观看时间）
# --------------------------------------------------------------------------
def _pull(session, path, params, label, cutoff_ts=0, page_size=PS, cursor_key="max_cursor",
          interp=True):
    """翻页拉一个接口。返回 (原始条目列表, 停止了没, 错误, 页数)。

    观看历史/点赞的接口**不给逐条时间**，但翻页游标本身就是时间轴（毫秒、逐页递减）。
    所以用「上一页游标 ~ 本页游标」这个区间按顺序给每条插值一个时间——精度是页内
    几分钟到几小时，算深夜占比、时间跨度完全够；不补的话时间范围筛选对这些记录失效。
    """
    out, cursor, pages = [], 0, 0
    t0 = time.time()
    last_raw = ""
    while pages < MAX_PAGES:
        if dl.is_cancelled():
            return out, "cancelled", "", pages
        p = dict(params)
        p[cursor_key] = cursor
        p["count"] = page_size
        j, err = _api(session, path, p)
        if err:
            return out, "error", err, pages
        if j is None:
            return out, "error", "接口没有响应", pages
        code = _status(j)
        if code == 8:
            return out, "need_login", "抖音还没登录", pages
        lst = j.get("aweme_list") or j.get("collect_list") or []
        if not isinstance(lst, list) or not lst:
            last_raw = json.dumps(j, ensure_ascii=False)[:200]
            break
        pages += 1

        maxc = _num(j.get("max_cursor")) or (_num(j.get("cursor")) if cursor_key == "cursor" else 0)
        if interp and maxc > 1e12 and not _item_ts(lst[0]):
            prev_ms = cursor if cursor and cursor > 1e12 else time.time() * 1000
            span = max(60000.0, prev_ms - maxc)
            n = len(lst)
            for i, it in enumerate(lst):
                if not isinstance(it, dict):
                    continue
                it["watch_time"] = int((prev_ms - span * (i + 0.5) / n) / 1000)

        out.extend([x for x in lst if isinstance(x, dict)])
        if not int(_num(j.get("has_more"))):
            break
        if not maxc:
            break
        if cutoff_ts and maxc < cutoff_ts * 1000:
            break
        if time.time() - t0 > TIME_BUDGET:
            return out, "time_budget", "", pages
        cursor = maxc
    else:
        return out, "max_pages", "", pages
    return out, "", "", pages


def collect(days=0):
    """采集一次。返回 (payload, error, info) —— 与 douyin_live.collect 同签名。"""
    try:
        days_i = int(days or 0)
    except (TypeError, ValueError):
        days_i = 0
    cutoff_ts = int(time.time()) - days_i * 86400 if days_i > 0 else 0

    ck = cookies()
    if not ck:
        print("[Agent·抖音] IE 里没有抖音登录态")
        return None, ("抖音还没登录：这台机器只有 IE，可以照常采 —— "
                      "但需要先在 IE 里登录一次抖音（登录后我就能取到登录态，不用装任何东西）"), \
               {"need_login": True, "login_url": LOGIN_URL, "via": "ie_cookie"}

    s = _session(ck)
    print("[Agent·抖音] 用 IE 里的登录态直连接口（不需要浏览器自动化）")
    dl.set_progress(9, "connect", "已从 IE 取到抖音登录态，正在确认…")

    sec_uid, err, info = whoami(s)
    if err:
        print(f"[Agent·抖音] 身份确认失败：{err}")
        dl.finish_progress(False, err)
        out = {"need_login": True, "login_url": LOGIN_URL, "via": "ie_cookie"}
        out.update(info or {})
        return None, err, out

    diag = []
    records = {"watch_history": [], "liked_videos": [], "favorite_videos": []}
    seen = set()

    def add(bucket, source, items):
        got = 0
        for it in items:
            r = convert(it, source)
            if not r["videoId"]:
                continue
            k = source + ":" + r["videoId"]
            if k in seen:
                continue
            seen.add(k)
            records[bucket].append(r)
            got += 1
        return got

    # ① 观看历史
    dl.set_progress(20, "history", "正在读取观看历史…")
    hist, stop, herr, hpages = _pull(s, "/aweme/v1/web/history/read/", {}, "history", cutoff_ts)
    if herr == "need_login":
        dl.finish_progress(False, "抖音登录态已失效")
        return None, "抖音登录态已失效，请在 IE 里重新登录一次抖音", \
               {"need_login": True, "login_url": LOGIN_URL, "via": "ie_cookie"}
    if herr and herr not in ("cancelled",):
        print(f"[Agent·抖音] 观看历史失败：{herr}")
        dl.finish_progress(False, herr)
        return None, herr, {"via": "ie_cookie"}
    n_hist = add("watch_history", "history", hist)
    diag.append({"label": "history", "total": n_hist, "pages": hpages, "stop": stop or "done"})
    print(f"[Agent·抖音] 观看历史：{n_hist} 条 / {hpages} 页")
    dl.set_progress(60, "history", f"观看历史 {n_hist} 条")

    # ② 点赞（接口要 sec_user_id；拿不到就跳过，不因此让整次采集失败）
    if sec_uid:
        dl.set_progress(66, "liked", "正在读取点赞…")
        liked, stop2, lerr, lpages = _pull(
            s, "/aweme/v1/web/aweme/favorite/",
            {"sec_user_id": sec_uid, "min_cursor": 0, "publish_video_strategy_type": 2},
            "liked", cutoff_ts)
        n_like = add("liked_videos", "like", liked) if not lerr or lerr == "cancelled" else 0
        if lerr and lerr != "cancelled":
            diag.append({"label": "liked", "err": lerr, "pages": lpages})
            print(f"[Agent·抖音] 点赞失败（不影响观看历史）：{lerr}")
        else:
            diag.append({"label": "liked", "total": n_like, "pages": lpages, "stop": stop2 or "done"})
        print(f"[Agent·抖音] 点赞：{n_like} 条 / {lpages} 页")

    # ③ 收藏（接口被抖音改过路径时会回 Unsupported path，要如实记下来）
    dl.set_progress(78, "favorite", "正在读取收藏…")
    fav, stop3, ferr, fpages = _pull(s, "/aweme/v1/web/aweme/listcollection/",
                                     {}, "favorite", cutoff_ts, FAV_PS,
                                     cursor_key="cursor", interp=False)
    if ferr and ferr != "cancelled":
        diag.append({"label": "favorite", "err": ferr, "pages": fpages})
        print(f"[Agent·抖音] 收藏失败（不影响观看历史）：{ferr}")
    else:
        n_fav = add("favorite_videos", "favorite", fav)
        diag.append({"label": "favorite", "total": n_fav, "pages": fpages, "stop": stop3 or "done"})

    # 和 douyin_live 同一套键名：前端与 _ingest 都按 history/liked/favorite 读
    counts = {"history": len(records["watch_history"]),
              "liked": len(records["liked_videos"]),
              "favorite": len(records["favorite_videos"])}
    total = sum(counts.values())
    if not total:
        dl.finish_progress(False, "接口一条记录都没返回")
        print(f"[Agent·抖音] 已登录但 0 条：{json.dumps(diag, ensure_ascii=False)[:300]}")
        return None, ("抖音登录态是有效的，但接口一条记录都没返回——多半是风控临时拦了。"
                      "可以先在 IE 里刷几个视频再重试；还不行就改用「导入记录」。"), \
               {"collect_empty": True, "via": "ie_cookie", "diag": diag}

    dl.set_progress(90, "ingest", f"共 {total} 条，正在入库…")
    payload = {
        "schemaVersion": 2,
        "source": "minibuddy-ie",
        "exportedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "records": records,
        "counts": counts,
        "diag": diag,
        "secUid": sec_uid,
        "sampleKeys": list(hist[0].keys())[:20] if hist else [],
    }
    return payload, None, {"via": "ie_cookie", "counts": counts, "days": days_i,
                           "cutoff": cutoff_ts, "diag": diag, "secUid": sec_uid}
