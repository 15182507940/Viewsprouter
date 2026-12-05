"""douyin_api（只有 IE 时的 cookie 直连）回归测试：不联网、不开浏览器。

覆盖四件事：
1. IE 里没有抖音登录态 → 立刻给 need_login（不是「采不了」），并且秒回；
2. 有登录态时：翻页、按游标插值补观看时间、字段映射、去重、payload 结构；
3. 接口回 status_code=8（登录态失效）→ 仍判 need_login，不误报成「没数据」；
4. 已登录但接口空 → 说清是风控/没数据，且工具层给的是「在 IE 里登录」而不是「去开远程调试」。

用法：py -3 tests/test_douyin_api.py
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("DEEPSEEK_API_KEY", "sk-test-not-real")
# 这组测试只验证 IE cookie 直连：别让内置浏览器被打起来（否则测试会弹窗口）
os.environ["MW_NO_BUILTIN_BROWSER"] = "1"

import app                                    # noqa: E402
import douyin_api as DA                       # noqa: E402

fails = []


def check(name, cond, extra=""):
    print(("[√] " if cond else "[X] ") + name + (("  → " + str(extra)) if (extra and not cond) else ""))
    if not cond:
        fails.append(name)


NOW_MS = int(time.time() * 1000)


def _aweme(vid, desc="视频", dur_ms=120000, nick="作者甲", topics=("知识",)):
    return {
        "aweme_id": vid,
        "desc": desc,
        "author": {"nickname": nick, "sec_uid": "SEC_AUTHOR"},
        "video": {"duration": dur_ms},
        "statistics": {"play_count": 10, "digg_count": 3, "comment_count": 1,
                       "share_count": 0, "collect_count": 2},
        "text_extra": [{"hashtag_name": t} for t in topics],
    }


def fake_api_factory(pages):
    """pages: {path: [resp1, resp2, ...]}；按调用次数依次返回。"""
    calls = {"n": 0, "urls": []}

    def _fake(session, path, params=None, timeout=(8, 20)):
        calls["n"] += 1
        calls["urls"].append((path, dict(params or {})))
        seq = pages.get(path)
        if seq is None:
            return None, "未预期的接口：%s" % path
        idx = min(len(seq) - 1, sum(1 for p, _ in calls["urls"] if p == path) - 1)
        return seq[idx], ""

    _fake.calls = calls
    return _fake


def case_no_cookie():
    DA.cookies = lambda: {}
    t0 = time.time()
    payload, err, info = DA.collect(0)
    dt = time.time() - t0
    check("没有登录态时秒回（< 1 秒，不等超时）", dt < 1.0, "%.2fs" % dt)
    check("返回 need_login 而不是「采不了」", info.get("need_login") is True, str(info))
    check("错误里说清要在 IE 里登录", "IE" in str(err) and "登录" in str(err), str(err)[:80])
    check("带上抖音登录页", "douyin.com" in str(info.get("login_url")), str(info.get("login_url")))


def case_ok():
    DA.cookies = lambda: {"sessionid": "s", "ttwid": "t"}
    pages = {
        "/aweme/v1/web/user/profile/self/": [{"status_code": 0, "user": {"sec_uid": "SEC123"}}],
        "/aweme/v1/web/history/read/": [
            # 第一页：2 条，游标比「现在」早 1 小时
            {"status_code": 0, "aweme_list": [_aweme("1", "第一条"), _aweme("2", "第二条")],
             "max_cursor": NOW_MS - 3600 * 1000, "has_more": 1},
            # 第二页：1 条（其中一条与第一页重复，验证去重），游标早 2 小时
            {"status_code": 0, "aweme_list": [_aweme("2", "第二条"), _aweme("3", "第三条")],
             "max_cursor": NOW_MS - 7200 * 1000, "has_more": 0},
        ],
        "/aweme/v1/web/aweme/favorite/": [
            {"status_code": 0, "aweme_list": [_aweme("9", "点赞的", topics=("美食",))],
             "max_cursor": NOW_MS - 1800 * 1000, "has_more": 0},
        ],
        "/aweme/v1/web/aweme/listcollection/": [
            {"status_code": 0, "aweme_list": [_aweme("7", "收藏的")], "has_more": 0},
        ],
    }
    fake = fake_api_factory(pages)
    DA._api = fake

    payload, err, info = DA.collect(0)
    check("采集成功", payload is not None and not err, str(err)[:80])
    if not payload:
        return
    c = payload.get("counts") or {}
    check("观看历史 3 条（重复的已去重）", c.get("history") == 3, str(c))
    check("点赞 1 条", c.get("liked") == 1, str(c))
    check("收藏 1 条", c.get("favorite") == 1, str(c))
    check("payload 结构可入库（schemaVersion/records）",
          payload.get("schemaVersion") == 2 and isinstance(payload.get("records"), dict),
          str(sorted(payload.keys()))[:120])

    rec = (payload["records"]["watch_history"] or [{}])[0]
    check("标题映射正确", rec.get("title") == "第一条", str(rec.get("title")))
    check("作者映射正确", rec.get("author") == "作者甲", str(rec.get("author")))
    check("时长按毫秒→秒换算", rec.get("durationSeconds") == 120, str(rec.get("durationSeconds")))
    check("话题去掉 # 号", rec.get("topics") == ["知识"], str(rec.get("topics")))
    check("URL 用 videoId 拼", rec.get("url", "").endswith("/video/1"), str(rec.get("url")))
    check("观看历史补出了时间（接口本身不给）", bool(rec.get("occurredAt")),
          str(rec.get("occurredAt")))
    ts = [r.get("occurredAt") for r in payload["records"]["watch_history"]]
    check("补出的时间逐条递减（越往后越早）", ts == sorted(ts, reverse=True), str(ts))

    hist_calls = [u for u in fake.calls["urls"] if u[0].endswith("/history/read/")]
    check("历史翻了两页就停（has_more=0 不再请求）", len(hist_calls) == 2, str(len(hist_calls)))
    check("第二页带上了上一页的游标",
          int(hist_calls[-1][1].get("max_cursor") or 0) == NOW_MS - 3600 * 1000,
          str(hist_calls[-1][1].get("max_cursor")))
    like_call = [u for u in fake.calls["urls"] if u[0].endswith("/favorite/")][0]
    check("点赞接口带上了 sec_user_id", like_call[1].get("sec_user_id") == "SEC123",
          str(like_call[1].get("sec_user_id")))

    # 最关键的一步：这份 payload 要真的能被入库链路吃下去（否则采到了也出不了报告）
    import json as _json
    rows, ierr, meta = app._parse_import(_json.dumps(payload, ensure_ascii=False))
    check("payload 能被入库链路解析", not ierr, str(ierr)[:100])
    check("入库行数 = 历史 3 + 点赞 1 + 收藏 1", len(rows) == 5, str(len(rows)))
    if rows:
        r0 = [r for r in rows if r.get("platform")][0]
        check("平台标成抖音", r0.get("platform") == "抖音", str(r0.get("platform")))
        check("观看时间落成北京时间字符串",
              len(str(r0.get("watched_at") or "")) == 19, str(r0.get("watched_at")))


def case_expired():
    DA.cookies = lambda: {"sessionid": "s"}
    DA._api = fake_api_factory({
        "/aweme/v1/web/user/profile/self/": [{"status_code": 8, "status_msg": "用户未登录"}],
    })
    payload, err, info = DA.collect(0)
    check("登录态失效时判 need_login", info.get("need_login") is True and payload is None,
          str(info))
    check("失效文案让用户去 IE 重新登录", "IE" in str(err) and "登录" in str(err), str(err)[:80])


def case_empty():
    DA.cookies = lambda: {"sessionid": "s"}
    DA._api = fake_api_factory({
        "/aweme/v1/web/user/profile/self/": [{"status_code": 0, "user": {"sec_uid": "SEC123"}}],
        "/aweme/v1/web/history/read/": [{"status_code": 0, "aweme_list": [], "has_more": 0}],
        "/aweme/v1/web/aweme/favorite/": [{"status_code": 0, "aweme_list": [], "has_more": 0}],
        "/aweme/v1/web/aweme/listcollection/": [{"status_code": 0, "aweme_list": [], "has_more": 0}],
    })
    payload, err, info = DA.collect(0)
    check("已登录但空 → 不当成未登录", payload is None and not info.get("need_login"), str(info))
    check("空数据文案说明是风控/没数据，并给下一步", "风控" in str(err) or "导入" in str(err),
          str(err)[:100])


def case_fallback():
    """只有 IE（没有可驱动浏览器）时，agent 采集应自动切到 IE 直连。"""
    import douyin_live
    douyin_live.find_browsers = lambda: []
    DA.cookies = lambda: {}
    payload, err, info = A_collect_raw(0)
    check("没有浏览器时走 IE 直连并给 need_login",
          payload is None and info.get("need_login") is True and info.get("via") == "ie_cookie",
          str(info))

    from tools.collect_douyin import CollectDouyin
    coll = app._make_agent_douyin_collector({"tools": {}}, "dy-test")
    tool = CollectDouyin(collector=coll)
    out = tool.run(days=0)
    check("工具层的下一步指向「在 IE 里登录抖音」",
          out.get("ok") is False and "IE" in out.get("summary", "") and "登录" in out.get("summary", ""),
          out.get("summary", "")[:110])


def A_collect_raw(days=0):
    return app._douyin_collect_raw(days)


if __name__ == "__main__":
    case_no_cookie()
    case_ok()
    case_expired()
    case_empty()
    case_fallback()

    print()
    if fails:
        print("存在失败项：%d 个 → %s" % (len(fails), "; ".join(fails)))
        sys.exit(1)
    print("抖音 IE 直连全部通过：没有登录态说得清、有登录态拿得到、字段与时间都对")
