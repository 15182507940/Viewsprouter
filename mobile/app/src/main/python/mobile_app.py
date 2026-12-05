# -*- coding: utf-8 -*-
"""手机端后端入口：复用 app.py 的全部业务逻辑，只做移动端所需的最小改造。

改造点
------
1) 大模型改走 llm_http（requests 直连，去掉 openai/pydantic 依赖）。
   在 import app 之前替换 agent.llm.LLM，使 app / chat_flow / agent 全部绑定到新实现。
2) 首页 `/` 指向前端移动版 frontend/mobile/index.html；
   静态资源仍由 app.py 的 Flask(static_folder=FRONTEND) 从 /mobile/... 提供。
3) 引擎路径取自环境变量 VIEWSPROUTER_ENGINE（App 启动时注入，指向私有目录里的 arm64 引擎）。
4) 拦截移动端不需要的路由（admin / team / skills / users 等）。
5) 新增采集入库接口：接收 WebView 抓到的记录（原始 raw 或已归一化 rows），落 CSV。
6) 新增导入接口：接收 SAF 选中的文件文本，归一化落 CSV。

不改动桌面版任何代码路径：桌面仍用 openai SDK + 完整路由。
"""
import os

import agent.llm as _llm_mod
import llm_http

_llm_mod.LLM = llm_http.LLM

import app as B  # noqa: E402  （必须在替换 LLM 之后导入）
from flask import request, jsonify, send_from_directory  # noqa: E402

_engine = os.environ.get("VIEWSPROUTER_ENGINE")
if _engine:
    try:
        B.P.ENGINE = _engine
    except Exception as e:
        print("[mobile] 注入引擎路径失败:", e)

MOBILE_DIR = os.path.join(B.P.FRONTEND, "mobile")

_FIELDS = ["title", "platform", "category", "duration_sec", "watched_sec",
           "watched_at", "liked", "saved", "finished", "source"]


def _mobile_index():
    return send_from_directory(MOBILE_DIR, "index.html")


try:
    B.app.view_functions["index"] = _mobile_index
except Exception as e:
    print("[mobile] 覆盖首页失败:", e)

_BLOCK_PREFIX = ("/admin", "/api/admin", "/api/team", "/api/skills", "/api/users",
                 "/api/auto-discover", "/api/focus", "/api/shortcut", "/douyin_console")


@B.app.before_request
def _mobile_block():
    p = request.path or ""
    for pre in _BLOCK_PREFIX:
        if p == pre or p.startswith(pre + "/"):
            return ("not found", 404)
    return None


def _write_records_csv(rows):
    import csv
    path = os.path.join(B.WORKSPACE, "bilibili_records.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=_FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            if isinstance(r, dict) and (r.get("title") or r.get("platform")):
                w.writerow(r)
    return path


def _naive_bili_rows(raw):
    """兜底：把 B站历史接口的原始 item 列表粗略映射成 9 列。"""
    if isinstance(raw, dict):
        raw = raw.get("list") or raw.get("data") or []
    out = []
    for it in raw or []:
        if not isinstance(it, dict):
            continue
        hist = it.get("history") or {}
        out.append({
            "title": it.get("title") or "",
            "platform": "bilibili",
            "category": it.get("tag_name") or "未分类",
            "duration_sec": it.get("duration") or 0,
            "watched_sec": hist.get("progress") or -1,
            "watched_at": it.get("view_at") or 0,
            "liked": 0, "saved": 0, "finished": it.get("is_finish") or 0,
            "source": "watch",
        })
    return out


@B.app.route("/api/mobile/ingest", methods=["POST"])
def _mobile_ingest():
    """接收 WebView 抓到的记录，走电脑版同一套归一化 + 落盘。

    B站：raw 是 bili_live._PAGE_JS 同结构的 history 行 → B._bili_rows → B._write_bili_csv
    抖音：raw 是原始接口对象 → douyin_import.parse → B._write_bili_csv
    """
    data = request.get_json(force=True) or {}
    platform = (data.get("platform") or "bilibili").lower()
    raw = data.get("raw")
    rows = data.get("rows")
    try:
        if platform == "douyin":
            import douyin_import
            if rows:
                csv_rows = rows
            else:
                feed = raw if isinstance(raw, dict) else {"records": raw}
                # 注意：douyin_import.parse 返回 (rows, meta) 二元组，必须解包
                _parsed = douyin_import.parse(feed, include_liked=True, platform="抖音")
                csv_rows = _parsed[0] if isinstance(_parsed, tuple) else _parsed
        else:
            hist = rows if rows is not None else raw
            if not isinstance(hist, list):
                hist = _naive_bili_rows(hist)
            csv_rows = B._bili_rows(hist, [])
        csv_rows = [r for r in (csv_rows or []) if isinstance(r, dict) and r.get("title")]
        if not csv_rows:
            return jsonify({"ok": False, "error": "没有解析到记录（可能未登录或该范围无历史）"}), 400
        path = B._write_bili_csv(csv_rows, None)
        if not path:
            return jsonify({"ok": False, "error": "记录写入失败"}), 500
        return jsonify({"ok": True, "count": len(csv_rows), "path": path})
    except Exception as e:
        return jsonify({"ok": False, "error": "解析失败: %s" % e}), 400


@B.app.route("/api/mobile/import-text", methods=["POST"])
def _mobile_import_text():
    data = request.get_json(force=True) or {}
    text = data.get("text") or ""
    platform = data.get("platform") or "抖音"
    rows = None
    try:
        import douyin_import
        # 注意：parse_text 同样返回 (rows, meta) 二元组，必须解包
        _res = douyin_import.parse_text(text, include_liked=True, platform=platform)
        rows = _res[0] if isinstance(_res, tuple) else _res
    except Exception:
        rows = None
    if not rows:
        import csv
        import io
        try:
            rd = csv.DictReader(io.StringIO(text))
            rows = [r for r in rd if r.get("title")]
        except Exception:
            rows = None
    if not rows:
        return jsonify({"ok": False, "error": "无法识别文件内容（支持抖音导出 JSON 或 9 列 CSV）"}), 400
    path = _write_records_csv(rows)
    return jsonify({"ok": True, "count": len(rows), "path": path})


# ---------------------------------------------------------------------------
# B站采集（手机端）：WebView 只负责登录拿 Cookie，采集交给 Python requests 直连。
# 这样不在前台重页面里跑长时间的 fetch 循环，彻底避开 WebView 渲染进程崩溃/黑屏。
# 原理与电脑版一致——都是带上用户本人的登录态去请求 B站历史接口，只是执行宿主
# 从"浏览器页面"换成了"Python 请求"，对手机更稳（不占 UI/GPU）。
# ---------------------------------------------------------------------------
_BILI_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")


def _collect_bili_via_cookie(cookie, max_pages=80):
    """用登录 Cookie 直接翻页 B站历史接口，返回 (history_rows, error)。"""
    import time
    import requests
    s = requests.Session()
    s.headers.update({
        "User-Agent": _BILI_UA,
        "Referer": "https://www.bilibili.com/",
        "Cookie": cookie or "",
        "Accept": "application/json, text/plain, */*",
    })
    try:
        nav = s.get("https://api.bilibili.com/x/web-interface/nav", timeout=15).json()
    except Exception as e:
        return None, "网络错误：%s" % e
    if not (nav.get("data") or {}).get("isLogin"):
        return None, "未登录（请先在采集页登录 B站 后再试）"

    rows = []
    max_c, view = 0, 0
    for _ in range(max_pages):
        try:
            j = s.get("https://api.bilibili.com/x/web-interface/history/cursor",
                      params={"max": max_c, "view_at": view, "business": "", "ps": 30},
                      timeout=20).json()
        except Exception as e:
            return None, "请求失败：%s" % e
        code = j.get("code")
        if code in (-352, -799):
            time.sleep(2)
            continue
        if code == -101:
            return None, "登录态失效，请重新登录 B站"
        if code != 0:
            return None, "接口返回 code=%s" % code
        data = j.get("data") or {}
        lst = data.get("list") or []
        if not lst:
            break
        for it in lst:
            h = it.get("history") or {}
            biz = h.get("business") or "archive"
            if biz not in ("archive", "pgc"):
                continue
            rows.append({
                "title": it.get("title") or "", "long_title": it.get("long_title") or "",
                "bvid": h.get("bvid") or "", "business": biz, "tag_name": it.get("tag_name") or "",
                "author": it.get("author_name") or "", "author_mid": int(it.get("author_mid") or 0),
                "duration": int(it.get("duration") or 0), "progress": int(it.get("progress") or 0),
                "view_at": int(it.get("view_at") or 0), "is_fav": int(it.get("is_fav") or 0),
                "device": int(h.get("dt") or 0), "videos": int(it.get("videos") or 0),
            })
        cur = data.get("cursor") or {}
        if not cur.get("max"):
            break
        max_c = cur.get("max")
        view = cur.get("view_at") or 0
        time.sleep(0.2)
    return rows, ""


@B.app.route("/api/mobile/collect-bili", methods=["POST"])
def _mobile_collect_bili():
    data = request.get_json(force=True) or {}
    cookie = (data.get("cookie") or "").strip()
    if not cookie:
        return jsonify({"ok": False, "error": "没有拿到 B站 登录态，请先登录"}), 400
    try:
        rows, err = _collect_bili_via_cookie(cookie)
    except Exception as e:
        return jsonify({"ok": False, "error": "采集异常：%s" % e}), 400
    if err:
        return jsonify({"ok": False, "error": err}), 400
    csv_rows = [r for r in (B._bili_rows(rows, []) or []) if r.get("title")]
    if not csv_rows:
        return jsonify({"ok": False, "error": "没有采到观看记录（可能该账号无历史）"}), 400
    path = B._write_bili_csv(csv_rows, None)
    if not path:
        return jsonify({"ok": False, "error": "记录写入失败"}), 500
    return jsonify({"ok": True, "count": len(csv_rows), "path": path})


def run(port=8123):
    B.app.run(host="127.0.0.1", port=port, threaded=True,
              use_reloader=False, debug=False)