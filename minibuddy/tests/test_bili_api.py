"""验证 bili_api（IE cookie 直连）的翻页与判错逻辑。

真实登录态没法在测试里造，所以分两层：
  1. 没有 cookie → 必须明确说「去 IE 里登录」，不能假装在采；
  2. 用假的 SESSDATA + 伪造的接口响应 → 验证翻页、游标推进、时间过滤、到底判定。
第 2 层用 monkeypatch 换掉 requests 的 get，不联网。
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

fails = []


def check(name, cond, extra=""):
    print(("[√] " if cond else "[X] ") + name + (("  → " + str(extra)) if (extra and not cond) else ""))
    if not cond:
        fails.append(name)


import bili_api  # noqa: E402
import ie_cookie  # noqa: E402


# ---------- 1) 没有登录态 ----------
real_bili = ie_cookie.bili_cookies
ie_cookie.bili_cookies = lambda: {}
try:
    rows, err, info = bili_api.collect(days=0)
    check("无 cookie 时返回 None", rows is None)
    check("无 cookie 时说明要登录", "登录" in (err or ""), err)
    check("无 cookie 时给 need_login", (info or {}).get("need_login") is True, info)
    check("无 cookie 时带登录地址",
          "passport.bilibili.com" in str((info or {}).get("login_url")), info)
finally:
    ie_cookie.bili_cookies = real_bili


# ---------- 2) 伪造接口响应，验证翻页 ----------
NOW = int(time.time())
PAGES = [
    # 第 1 页：3 条，游标往前走
    {"code": 0, "data": {"cursor": {"max": 100, "view_at": NOW - 3600, "business": "archive"},
                         "list": [
                             {"title": "视频A", "history": {"bvid": "BV1", "business": "archive", "dt": 1},
                              "author_name": "UP1", "duration": 600, "progress": 600,
                              "view_at": NOW - 100, "tag_name": "科技", "author_mid": 11,
                              "is_fav": 0, "videos": 1},
                             {"title": "视频B", "history": {"bvid": "BV2", "business": "archive", "dt": 1},
                              "author_name": "UP2", "duration": 300, "progress": 120,
                              "view_at": NOW - 2000, "tag_name": "游戏", "author_mid": 22,
                              "is_fav": 1, "videos": 1},
                             {"title": "直播回放", "history": {"business": "live"},
                              "author_name": "UP3", "view_at": NOW - 3000},
                         ]}},
    # 第 2 页：1 条 archive + 1 条超出时间范围
    {"code": 0, "data": {"cursor": {"max": 50, "view_at": NOW - 86400 * 40, "business": "archive"},
                         "list": [
                             {"title": "视频C", "history": {"bvid": "BV3", "business": "archive", "dt": 2},
                              "author_name": "UP1", "duration": 900, "progress": 900,
                              "view_at": NOW - 86400 * 2, "tag_name": "科技", "author_mid": 11,
                              "is_fav": 0, "videos": 1},
                             {"title": "很老的视频", "history": {"bvid": "BV4", "business": "archive"},
                              "author_name": "UP9", "duration": 100, "progress": 100,
                              "view_at": NOW - 86400 * 60, "tag_name": "老", "author_mid": 99,
                              "is_fav": 0, "videos": 1},
                         ]}},
    # 第 3 页：番剧分支（business=pgc）开始，返回空 → 到底
    {"code": 0, "data": {"cursor": {}, "list": []}},
]

calls = []


class _FakeResp(object):
    def __init__(self, payload):
        self._p = payload
        self.status_code = 200

    def json(self):
        return self._p


def fake_get(self, url, params=None, timeout=None):
    calls.append(dict(params or {}))
    if "nav" in url:
        return _FakeResp({"code": 0, "data": {"isLogin": True, "uname": "测试用户"}})
    idx = len([c for c in calls if "history" in str(c) or "max" in c]) - 2  # nav 之后按序取
    n = sum(1 for c in calls if "max" in c) - 1
    return _FakeResp(PAGES[min(n, len(PAGES) - 1)])


import requests  # noqa: E402
real_get = requests.Session.get
requests.Session.get = fake_get
ie_cookie.bili_cookies = lambda: {"SESSDATA": "fake-for-test"}

try:
    rows, err, info = bili_api.collect(days=7)      # 只看最近 7 天
    check("有登录态时采集成功", rows is not None and not err, err)
    rows = rows or []
    titles = [r["title"] for r in rows]
    check("第 1 页 3 条里的 2 条 archive 采到", "视频A" in titles and "视频B" in titles, titles)
    check("直播类（live）被跳过", "直播回放" not in titles, titles)
    check("第 2 页继续翻到了", "视频C" in titles, titles)
    check("超出时间范围（60 天前）的被过滤", "很老的视频" not in titles, titles)
    check("共采到 3 条", len(rows) == 3, len(rows))
    check("按观看时间倒序", rows[0]["title"] == "视频A", [r["title"] for r in rows])
    check("用户名带回来了", (info or {}).get("uname") == "测试用户", info)
    check("标记了走的是 IE 直连", (info or {}).get("via") == "ie_cookie", info)
    check("翻页会推进游标（第 2 次请求带着第 1 页给的 max）",
          any(c.get("max") == 100 for c in calls if "max" in c), calls)
    check("番剧分支也发起了请求", any(c.get("business") == "pgc" for c in calls if "max" in c), calls)
    check("请求次数有上限，不会死循环", len(calls) < 10, len(calls))
finally:
    requests.Session.get = real_get
    ie_cookie.bili_cookies = real_bili


# ---------- 3) 登录态失效 ----------
class _DeadResp(object):
    status_code = 200

    def json(self):
        return {"code": -101, "message": "账号未登录"}


requests.Session.get = lambda self, url, params=None, timeout=None: _DeadResp()
ie_cookie.bili_cookies = lambda: {"SESSDATA": "expired"}
try:
    rows, err, info = bili_api.collect(days=0)
    check("登录态失效时返回 None", rows is None)
    check("登录态失效时提示需要登录", (info or {}).get("need_login") is True, info)
finally:
    requests.Session.get = real_get
    ie_cookie.bili_cookies = real_bili

print()
if fails:
    print("存在失败项：%d 个 → %s" % (len(fails), "; ".join(fails)))
    sys.exit(1)
print("IE cookie 直连采集逻辑全部通过")
