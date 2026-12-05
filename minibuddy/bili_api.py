"""B站观看记录采集（cookie 直连版）—— 给「只有 IE」的机器用。

和 bili_live.py 的区别只在「登录态从哪来」：

    bili_live.py   开一个 Chromium 页面，在页面里 fetch，浏览器自动带 cookie（要 CDP）
    bili_api.py    从 IE 的 cookie 库读出 SESSDATA，Python 自己带 cookie 请求（不要浏览器）

请求的接口、翻页参数、返回字段解析都和页面版一致，所以入库后的数据形状完全
一样；前端和报告侧不需要区分这两条路。风控（-352 / -799）的处理也照搬：
退避后重试同一页，而不是把空页当成「采完了」。
"""
import time

import requests

import douyin_live as dl
import ie_cookie

API = "https://api.bilibili.com/x/web-interface/history/cursor"
NAV = "https://api.bilibili.com/x/web-interface/nav"
LOGIN_URL = "https://passport.bilibili.com/login"

PS = 30                      # 接口单页上限
MAX_PAGES = 200
PGC_MAX_PAGES = 20
RETRY = 3                    # 风控退避重试次数

# 用真实浏览器 UA：B站 对非浏览器 UA 的历史接口会更容易触发风控
UA = ("Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/109.0.0.0 Safari/537.36")


def _session(cookies):
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Referer": "https://www.bilibili.com/",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    for k, v in (cookies or {}).items():
        try:
            s.cookies.set(k, v, domain=".bilibili.com")
        except Exception:
            pass
    return s


def _get_json(session, url, params=None, timeout=(8, 20)):
    """请求 + 风控退避。返回 (json_dict|None, 错误说明)。"""
    last = ""
    for attempt in range(RETRY):
        try:
            r = session.get(url, params=params, timeout=timeout)
        except requests.exceptions.Timeout:
            last = "请求超时（网络慢或被墙）"
        except requests.exceptions.RequestException as e:
            last = "网络错误：%s" % str(e)[:80]
        else:
            try:
                j = r.json()
            except ValueError:
                last = "接口返回的不是 JSON（HTTP %s）" % r.status_code
            else:
                code = j.get("code")
                if code in (-352, -799):          # 风控：等一下再来
                    last = "被 B站 风控拦了（code %s）" % code
                    time.sleep(1.2 * (attempt + 1))
                    continue
                return j, ""
        time.sleep(0.8 * (attempt + 1))
    return None, last


def whoami(session):
    """确认登录态还有效，返回 (uname, 错误, 附加信息)。"""
    j, err = _get_json(session, NAV)
    if j is None:
        return "", err or "读取登录状态失败", {}
    data = j.get("data") or {}
    if j.get("code") == -101 or not data.get("isLogin"):
        return "", "IE 里的 B站 登录态已失效", {"need_login": True, "nav_code": j.get("code")}
    return data.get("uname") or "B站账号", "", {}


def _rows_from(items, cutoff):
    """把接口返回的 list 转成和页面版一致的 row 结构。"""
    rows = []
    oldest = newest = 0
    for it in items or []:
        h = it.get("history") or {}
        biz = h.get("business") or "archive"
        t = int(it.get("view_at") or 0)
        if t and (not oldest or t < oldest):
            oldest = t
        if t > newest:
            newest = t
        if biz not in ("archive", "pgc"):
            continue
        if cutoff and t and t < cutoff:
            continue
        rows.append({
            "title": it.get("title") or "",
            "long_title": it.get("long_title") or "",
            "bvid": h.get("bvid") or "",
            "business": biz,
            "tag_name": it.get("tag_name") or "",
            "author": it.get("author_name") or "",
            "author_mid": int(it.get("author_mid") or 0),
            "duration": int(it.get("duration") or 0),
            "progress": int(it.get("progress") or 0),
            "view_at": t,
            "is_fav": int(it.get("is_fav") or 0),
            "device": int(h.get("dt") or 0),
            "videos": int(it.get("videos") or 0),
        })
    return rows, oldest, newest


def collect(days=0, max_pages=MAX_PAGES, on_page=None):
    """用 IE 的登录态采 B站 观看记录。

    返回 (rows, error, info)，签名和 bili_live.collect 一致，方便上层无感切换。
    """
    cookies = ie_cookie.bili_cookies()
    if not cookies:
        return None, ("这台机器只有 IE，可以照常采 —— 但需要先在 IE 里登录一次 B站"
                      "（登录后我就能取到登录态，不用装任何东西）"), {
            "need_login": True,
            "login_url": LOGIN_URL,
            "via": "ie_cookie",
        }

    session = _session(cookies)
    uname, err, extra = whoami(session)
    if err:
        return None, err, dict(extra or {}, via="ie_cookie", login_url=LOGIN_URL)

    dl.set_progress(10, "identity", "已从 IE 取到登录态：%s" % uname)

    days_i = int(days or 0)
    cutoff = int(time.time()) - days_i * 86400 if days_i > 0 else 0

    all_rows = []
    got_base = 0
    import math

    for biz, cap in (("archive", max_pages), ("pgc", PGC_MAX_PAGES)):
        max_id, view_at = 0, 0
        got_here = 0
        for page in range(1, cap + 1):
            j, perr = _get_json(session, API, {
                "max": max_id, "view_at": view_at, "business": biz, "ps": PS,
            })
            if j is None:
                # 第一页就失败说明这条路不通，老实报错；翻到后面失败就把已有的交出去
                if page == 1:
                    return None, "读取观看记录失败：%s" % (perr or "未知原因"), {"via": "ie_cookie"}
                break

            data = j.get("data") or {}
            items = data.get("list") or []
            if not items:
                break

            rows, _o, _n = _rows_from(items, cutoff)
            all_rows.extend(rows)
            got_here += len(rows)

            if on_page is None:
                if biz == "archive":
                    pct = 10 + 45 * (1 - math.exp(-page / 14.0))
                else:
                    pct = 56 + 18 * (1 - math.exp(-page / 5.0))
                dl.set_progress(min(78, pct), "bili_history",
                                "B站%s：已翻 %d 页 · 已采 %d 条"
                                % ("综合" if biz == "archive" else "番剧", page,
                                   got_base + got_here))

            cur = data.get("cursor") or {}
            next_max = int(cur.get("max") or 0)
            next_view = int(cur.get("view_at") or 0)
            # 游标不再前进 = 到底了，别死循环
            if next_max == max_id and next_view == view_at:
                break
            max_id, view_at = next_max, next_view

            # 已经翻到时间范围之前，后面全是更老的，没必要再拉
            if cutoff and view_at and view_at < cutoff:
                break

            time.sleep(0.25)          # 轻微节流，别把接口惹毛

        got_base += got_here

    if not all_rows:
        return None, ("这个时间范围内没有观看记录"
                      if days_i else "B站 历史记录是空的（账号可能从没在网页端看过视频）"), {
            "via": "ie_cookie", "uname": uname}

    all_rows.sort(key=lambda r: r.get("view_at") or 0, reverse=True)
    dl.set_progress(88, "convert", "采到 %d 条，正在整理…" % len(all_rows))
    return all_rows, None, {"via": "ie_cookie", "uname": uname,
                            "days": days_i, "cutoff": cutoff, "browser": "IE"}
