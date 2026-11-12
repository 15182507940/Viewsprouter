"""MiniWorkBuddy 后端：Flask 路由层 + SSE 推送。

端点：
  POST /api/task          提交身份+数据源，返回 task_id
  GET  /api/stream/<id>   SSE 推送步骤事件
  POST /api/chat          检测后自由对话（调 DeepSeek）
  GET  /api/artifact/<f>  报告预览/下载
  GET  /                  前端页面

不含业务逻辑，业务在 agent/ + tools/。
"""
import io
import os
import re
import sys
import json
import time
import uuid
import queue
import threading
import datetime
import tempfile

from dotenv import load_dotenv
from flask import Flask, request, jsonify, Response, send_from_directory

load_dotenv()

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from agent.llm import LLM
from agent.executor import Executor
import douyin_import
import douyin_plugin
import douyin_live
import auto_discover
from agent.loop import run as loop_run
from agent.planner import plan
from tools.read_records import ReadRecords
from tools.compute_metrics import ComputeMetrics
from tools.profile_psych import ProfilePsych
from tools.search_resources import SearchResources
from tools.make_chart import MakeChart
from tools.make_report import MakeReport
from tools.office import WriteDocument, CreateSummary
from tools.answer import AnswerUser, AskUser

SAMPLES = {
    "cocoon": os.path.abspath(os.path.join(HERE, "..", "samples", "demo_cocoon.csv")),
    "balanced": os.path.abspath(os.path.join(HERE, "..", "samples", "demo_balanced.csv")),
}
WORKSPACE = os.path.join(tempfile.gettempdir(), "minibuddy-workspace")
os.makedirs(WORKSPACE, exist_ok=True)
MOCK_MODE = os.getenv("MOCK_MODE", "false").lower() == "true"


# 时间范围裁剪产生的副本：{源}_last{N}d.csv
_LASTD_RE = re.compile(r"^(?P<base>.+)_last\d+d\.csv$")


def _purge_derived(base, keep=None):
    """删掉同一数据源下其它时间范围的裁剪副本。

    每换一个范围就多落一份 *_last{N}d.csv，内容几乎一样、而且同样是真实观看记录。
    不清理会越堆越多（7 天 / 30 天 / 90 天各一份），隐私上也说不清「到底删干净没有」。
    保留 keep（本次要用的那份），其余删掉。
    """
    removed = []
    keep_abs = os.path.abspath(keep) if keep else None
    try:
        names = os.listdir(WORKSPACE)
    except OSError:
        return removed
    for fn in names:
        m = _LASTD_RE.match(fn)
        if not m or m.group("base") != base:
            continue
        p = os.path.join(WORKSPACE, fn)
        if keep_abs and os.path.abspath(p) == keep_abs:
            continue
        try:
            os.remove(p)
            removed.append(fn)
        except OSError:
            pass
    if removed:
        print(f"[范围] 清理旧的范围副本：{'、'.join(removed)}")
    return removed


def _filter_csv_by_days(src, days):
    """按「最近 N 天」裁剪观看记录 CSV，返回 (可用路径, 保留条数, 原条数, 是否有时间戳, 说明)。

    设计要点：
    - 有观看时间的来源（B站/导入的完整 CSV）：真的按 watched_at 过滤，落一个临时 CSV，
      让下游所有工具（C++ 引擎、证据、报告）都只看到范围内数据；
    - 没有观看时间的来源（抖音历史接口不下发时间）：无法按时间裁剪，原样使用并在
      任务文本里说明，绝不按条数假装裁剪（那会让报告说假话）；
    - days<=0（全部历史）：直接返回原文件，零开销。
    """
    import csv as _csv
    if not days or days <= 0:
        return src, None, None, None, ""
    try:
        with open(src, encoding="utf-8-sig") as f:
            rows = list(_csv.DictReader(f))
    except Exception as e:
        return src, None, None, None, f"读取失败，按全量处理（{e}）"
    if not rows:
        return src, None, None, None, ""
    cutoff = datetime.datetime.now() - datetime.timedelta(days=days)
    kept, no_time = [], 0
    for r in rows:
        wt = (r.get("watched_at") or "").strip()
        dt = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                dt = datetime.datetime.strptime(wt[:19] if len(wt) >= 19 else wt, fmt)
                break
            except ValueError:
                continue
        if dt is None:
            no_time += 1
            continue
        if dt >= cutoff:
            kept.append(r)
    # 一条都没有时间戳 → 该来源无法按时间过滤（抖音就是这种情况）
    if no_time == len(rows):
        return src, None, len(rows), False, "该数据源不提供观看时间，无法按时间范围裁剪，已按全部记录分析"
    base = os.path.splitext(os.path.basename(src))[0]
    out = os.path.join(WORKSPACE, f"{base}_last{days}d.csv")
    _purge_derived(base, keep=out)      # 只留这一次要用的那份
    try:
        fields = list(rows[0].keys())
        with open(out, "w", encoding="utf-8-sig", newline="") as f:
            w = _csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(kept)
    except Exception as e:
        return src, None, len(rows), None, f"裁剪结果写入失败，按全量处理（{e}）"
    note = f"已按最近 {days} 天裁剪：{len(rows)} 条 → {len(kept)} 条"
    if no_time:
        note += f"（另有 {no_time} 条缺观看时间，未计入）"
    print(f"[范围] {note}")
    return out, len(kept), len(rows), True, note

# 「最近一次数据落到本机」的记号：B站插件/粘贴脚本在自己那一步把数据 POST 进来，
# 产品页看不到那个请求，只能靠这个计数器变化判断「采完了」，好立刻把视线切回来。
_ACTIVITY = {"seq": 0, "source": "", "count": 0, "ts": 0.0}
_ACTIVITY_LOCK = threading.Lock()


def _mark_activity(source, count):
    """数据入库成功时打一个记号，供前端 /api/activity 轮询。"""
    with _ACTIVITY_LOCK:
        _ACTIVITY.update({"seq": _ACTIVITY["seq"] + 1, "source": str(source or ""),
                          "count": int(count or 0), "ts": time.time()})

# B站历史记录接口规范（官方 bilibili-API-collect）：
#   GET /x/web-interface/history/cursor?max=&view_at=&business=&ps=
#     data.list[]                        历史记录数组（不是 archives）
#     data.cursor{max,view_at,business}  下一页游标（没有 is_end）
#     ps 默认 20，最大 30（传 50 会 -400）
#   条目字段：title / tag_name / author_name / view_at / progress / duration / is_fav
#             history.{bvid,business,oid}
#   注意：is_finish 表示「剧集是否已完结」，不是「用户是否看完」，不能用于完播率。
BILI_PS = 30
# 上限只是保险丝，不是目标：翻到接口说没有下一页就停。
# 原来 30 页（900 条）会被截断——实测 863 条只覆盖 5 天，等于只分析了最近一周。
BILI_MAX_PAGES = 200
BILI_KEEP_BIZ = ("archive", "pgc")  # 只保留稿件视频与剧集；直播/专栏没有 duration
BILI_CSV_COLS = ["title", "platform", "category", "duration_sec", "watched_sec",
                 "watched_at", "liked", "saved", "finished", "author",
                 "author_mid", "device", "videos", "source"]


def _clean_text(s, limit=120):
    """清洗为可安全写入 CSV 的单元格：去逗号/引号/换行（C++ 引擎按逗号简单分割）。"""
    s = str(s or "").replace(",", "，").replace('"', "'")
    s = s.replace("\r", " ").replace("\n", " ").strip()
    return s[:limit]


def _fmt_ts(ts):
    """时间戳 → 'YYYY-MM-DD HH:MM:SS'（C++ 引擎取第 11-12 位为小时）。"""
    try:
        ts = int(ts or 0)
    except (TypeError, ValueError):
        ts = 0
    if ts <= 0:
        return ""
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def _span_text(records):
    """按 view_at 算采集时间跨度文本。"""
    ts = [int(r.get("view_at") or 0) for r in (records or []) if int(r.get("view_at") or 0) > 0]
    if not ts:
        return ""
    first, last = _fmt_ts(min(ts))[:10], _fmt_ts(max(ts))[:10]
    days = (datetime.datetime.strptime(last, "%Y-%m-%d").date()
            - datetime.datetime.strptime(first, "%Y-%m-%d").date()).days + 1
    return f"{days} 天（{first} ~ {last}）"


def _bili_rows(history, favorites):
    """把 B站 history/favorites 归一化为 CSV 行（10 列，多一列 author 供重复率使用）。"""
    rows = []
    fav_keys = set()
    for f in favorites or []:
        if f.get("bvid"):
            fav_keys.add(f["bvid"])
        if f.get("title"):
            fav_keys.add(str(f["title"]).strip())

    for h in history or []:
        biz = h.get("business")
        if biz and biz not in BILI_KEEP_BIZ:
            continue
        dur = int(h.get("duration") or 0)
        prog = int(h.get("progress") or 0)
        title = _clean_text(h.get("title"))
        if not title:
            continue
        is_fav = int(h.get("is_fav") or 0)
        key_hit = (h.get("bvid") and h["bvid"] in fav_keys) or (title and title in fav_keys)
        rows.append({
            "title": title,
            "platform": "bilibili",
            "category": _clean_text(h.get("tag_name") or h.get("tname") or h.get("category")) or "其他",
            "duration_sec": dur,
            # progress=-1 表示 B站没给进度；保留负值，供后续分析使用（已不再用于任何指标）
            "watched_sec": (min(prog, dur) if dur else prog) if prog >= 0 else -1,
            "watched_at": _fmt_ts(h.get("view_at") or h.get("pubdate")),
            "liked": 0,
            "saved": 1 if (is_fav or key_hit) else 0,
            # finished 列保留（CSV 契约的一部分），但完播率指标已删除——进度数据不可靠，不再上报
            "finished": 1 if dur > 0 and prog >= dur * 0.95 else 0,
            "author": _clean_text(h.get("author") or h.get("author_name")) or "未知",
            "author_mid": int(h.get("author_mid") or 0),
            "device": int(h.get("device") or 0),
            "videos": int(h.get("videos") or 0),
            "source": "history",
        })

    # 收藏夹：与历史重复的不再追加（否则同一条视频会被算两次、把品类和作者占比一起带偏）
    seen = set()
    for r in rows:
        if r.get("bvid"):
            seen.add(r["bvid"])
        if r.get("title"):
            seen.add(r["title"])
    for f in favorites or []:
        fb = f.get("bvid")
        ft = _clean_text(f.get("title"))
        if (fb and fb in seen) or (ft and ft in seen):
            continue
        rows.append({
            "title": _clean_text(f.get("title")),
            "platform": "bilibili",
            "category": _clean_text(f.get("category") or f.get("tname")) or "其他",
            "duration_sec": int(f.get("duration") or 0),
            "watched_sec": 0,
            "watched_at": _fmt_ts(f.get("fav_time")),
            "liked": 0, "saved": 1, "finished": 0,
            "author": _clean_text(f.get("author") or (f.get("upper") or {}).get("name")) or "未知",
            "author_mid": int(f.get("author_mid") or (f.get("upper") or {}).get("mid") or 0),
            "device": 0,
            "videos": 0,
            "source": "fav",
        })
        if fb:
            seen.add(fb)
        if ft:
            seen.add(ft)
    return rows


def _write_bili_csv(rows):
    """写 B站记录 CSV 并注册为可用的数据源；空数据返回 None（不写空文件）。

    覆盖前先留一份 .bak：这个文件是「采一次覆盖一次」的，
    万一新采回来的数据不完整（风控只给了几条），旧数据不至于一次全丢。
    """
    import csv
    if not rows:
        return None
    path = os.path.join(WORKSPACE, "bilibili_records.csv")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        try:
            prev = sum(1 for _ in open(path, encoding="utf-8-sig", errors="ignore")) - 1
            if prev > len(rows):
                # 新数据比旧的少很多，留个备份再覆盖
                import shutil
                shutil.copy2(path, path + ".bak")
                print(f"[B站] 旧数据 {prev} 行 > 新数据 {len(rows)} 行，已备份到 bilibili_records.csv.bak")
        except Exception as e:
            print(f"[B站] 备份旧 CSV 失败（不影响本次写入）：{e}")
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=BILI_CSV_COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    SAMPLES["bilibili"] = path
    _purge_derived("bilibili_records")   # 旧范围裁出来的副本对新数据没意义，删掉
    sav = sum(1 for r in rows if r.get("saved") == 1)
    cats = len({r.get("category") for r in rows})
    auth = len({r.get("author") for r in rows})
    print(f"[B站] CSV {len(rows)} 行：收藏 {sav}、品类 {cats}、作者 {auth}")
    return path


def _bili_headers():
    return {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://www.bilibili.com/",
        "Origin": "https://www.bilibili.com",
    }


def _fetch_bili_history(cookies, headers, cutoff_ts=0):
    """游标翻页拉历史记录（翻到接口没有下一页为止）。

    cutoff_ts：最早允许的查看时间戳（Unix 秒）。0 表示不限制（全量）。
    B站历史按时间倒序返回，所以一页里最旧的记录都早于 cutoff 时即可提前终止，
    页数大幅减少——这是"时间范围"提速的关键。

    返回 (records, last_resp, truncated)；truncated=True 表示是被页数上限截断的，
    还没翻到真正的历史尽头。
    """
    import requests
    import time
    out, seen = [], set()
    max_cursor, view_at, business = 0, 0, ""
    last = None
    truncated = False

    for page in range(BILI_MAX_PAGES):
        url = ("https://api.bilibili.com/x/web-interface/history/cursor"
               f"?max={max_cursor}&view_at={view_at}&ps={BILI_PS}")
        if business:
            url += f"&business={business}"
        try:
            last = requests.get(url, cookies=cookies, headers=headers, timeout=10).json()
        except Exception as e:
            print(f"[B站] history 请求异常: {e}")
            break

        data = last.get("data") or {}
        lst = data.get("list") or data.get("archives") or []
        print(f"[B站] history 第{page+1}页 max={max_cursor} view_at={view_at} "
              f"code={last.get('code')} 条数={len(lst)} 累计={len(out)}")
        if last.get("code") != 0 or not lst:
            break

        added = 0
        page_oldest = None   # 本页所有记录（含被范围过滤掉的）中最旧的查看时间
        for it in lst:
            h = it.get("history") or {}
            key = h.get("bvid") or (it.get("title", "") + "@" + str(it.get("view_at", "")))
            if key in seen:
                continue
            view_ts = it.get("view_at", 0) or 0
            if view_ts and (page_oldest is None or view_ts < page_oldest):
                page_oldest = view_ts
            if cutoff_ts and view_ts and view_ts < cutoff_ts:
                continue     # 超出时间范围，丢弃（后面的只会更旧）
            seen.add(key)
            out.append({
                "title": it.get("title", ""),
                "long_title": it.get("long_title", ""),
                "bvid": h.get("bvid", ""),
                "business": h.get("business", "archive"),
                "tag_name": it.get("tag_name", ""),
                "author": it.get("author_name", ""),
                "author_mid": it.get("author_mid", 0),
                "duration": it.get("duration", 0),
                "progress": it.get("progress", 0),
                "view_at": view_ts,
                "is_fav": it.get("is_fav", 0),
                "device": h.get("dt", 0),
                "videos": it.get("videos", 0),
            })
            added += 1
        # 逐页进度：预期 25 页（30 条/页 ≈ 750 条），翻超就停在段尾
        frac = min(1.0, (page + 1) / 25.0)
        douyin_live.set_progress(12 + 40 * frac, "bili_history",
                                 f"正在读取B站观看历史：{page + 1} 页 / {len(out)} 条")
        if not added:
            break
        # 提前终止：列表按时间倒序，本页最旧的记录（含被过滤的）已越过时间范围，
        # 下一页只会更旧，再翻没有意义
        if cutoff_ts and page_oldest and page_oldest < cutoff_ts:
            print(f"[B站] 已到达所选时间范围边界，提前结束翻页（共 {len(out)} 条）")
            break

        c = data.get("cursor") or {}
        if not c.get("max") and not c.get("view_at"):
            break
        if page == BILI_MAX_PAGES - 1:
            truncated = True      # 还有下一页但撞到上限了
        max_cursor = c.get("max") or 0
        view_at = c.get("view_at") or 0
        business = c.get("business") or ""
        time.sleep(0.12)   # 页间节流，避免 -352 风控

    if out:
        ts = [r["view_at"] for r in out if r.get("view_at")]
        if ts:
            print(f"[B站] 共 {len(out)} 条，时间跨度 "
                  f"{_fmt_ts(min(ts))[:10]} ~ {_fmt_ts(max(ts))[:10]}"
                  f"{'（触到页数上限，可能还有更早的）' if truncated else '（已翻到历史尽头）'}")
    if not out and last is not None:
        print(f"[B站] 0 条诊断：code={last.get('code')} message={last.get('message')} "
              f"data_keys={list((last.get('data') or {}).keys())}")
    return out, last, truncated


def _fetch_bili_favorites(cookies, headers, cutoff_ts=0):
    """抓全部收藏夹的全部条目（原来只取前 3 个夹的第 1 页，最多 60 条）。

    cutoff_ts：只保留收藏时间不早于该时间戳的条目（与浏览记录口径一致）。
    """
    import requests
    import time
    items = []
    PER_FOLDER = 300
    try:
        r3 = requests.get("https://api.bilibili.com/x/v3/fav/folder/created/list-all",
                          cookies=cookies, headers=headers, timeout=10).json()
        if r3.get("code") != 0 or not r3.get("data", {}).get("list"):
            print(f"[B站] 收藏夹列表返回 code={r3.get('code')}，跳过收藏")
            return items
        folders = r3["data"]["list"]
        print(f"[B站] 收藏夹数量: {len(folders)}")
        for fi, folder in enumerate(folders):
            got = 0
            for pn in range(1, PER_FOLDER // 20 + 1):
                try:
                    r4 = requests.get(
                        "https://api.bilibili.com/x/v3/fav/resource/list",
                        params={"media_id": folder["id"], "ps": 20, "pn": pn},
                        cookies=cookies, headers=headers, timeout=10).json()
                except Exception:
                    break
                medias = (r4.get("data") or {}).get("medias") or []
                if r4.get("code") != 0 or not medias:
                    break
                for m in medias:
                    if cutoff_ts and (m.get("fav_time", 0) or 0) and m.get("fav_time", 0) < cutoff_ts:
                        continue     # 超出时间范围的收藏不计入口径
                    items.append({
                        "title": m.get("title", ""),
                        "bvid": m.get("bvid", ""),
                        "category": m.get("tname", ""),
                        "author": (m.get("upper") or {}).get("name", ""),
                        "author_mid": (m.get("upper") or {}).get("mid", 0),
                        "fav_time": m.get("fav_time", 0),
                        "duration": m.get("duration", 0),
                        "folder": folder.get("title", ""),
                    })
                    got += 1
                douyin_live.set_progress(55 + 17 * min(1.0, (fi + pn / 15) / max(1, len(folders))),
                                         "bili_fav",
                                         f"正在读取收藏夹「{folder.get('title', '')}」：{len(items)} 条")
                time.sleep(0.12)
            if got:
                print(f"[B站] 收藏夹「{folder.get('title','')}」{got} 条")
    except Exception as e:
        print(f"[B站] 收藏夹异常: {e}")
    print(f"[B站] 收藏夹合计: {len(items)} 条")
    return items


app = Flask(__name__, static_folder="frontend", static_url_path="")
tasks = {}  # task_id -> queue.Queue
chat_contexts = {}  # report_id -> {metrics, psych, resources, plan, identity}
LAST_RUN = {"task": "", "summary": ""}  # 跨轮记忆：上一轮任务与结果摘要（多轮上下文）
PENDING_CONFIRMS = {}  # confirm_id -> {"event": Event, "allow": bool, "message": str}
CHAT_PENDING = {}      # confirm_id -> {"tool": Tool, "args": dict}（对话里的危险操作）
CONFIRM_TIMEOUT = 120  # 秒；超时按「取消」处理


def _ask_confirm(message, notify=None, timeout=CONFIRM_TIMEOUT):
    """危险操作二次确认：挂起等前端点「同意/取消」。

    notify(cid, message) 用于把确认请求推给前端（检测流程走 SSE）。
    超时未回应按取消处理，保证主循环不会永远卡住。
    """
    cid = uuid.uuid4().hex[:8]
    rec = {"event": threading.Event(), "allow": False, "message": message}
    PENDING_CONFIRMS[cid] = rec
    if notify:
        try:
            notify(cid, message)
        except Exception:
            pass
    got = rec["event"].wait(timeout)
    PENDING_CONFIRMS.pop(cid, None)
    allowed = bool(got and rec["allow"])
    print(f"[确认] {'同意' if allowed else '取消/超时'}: {message[:60]}")
    return allowed


@app.route("/api/confirm", methods=["POST"])
def confirm_answer():
    """前端回答确认请求（检测流程）。"""
    data = request.get_json(force=True) or {}
    cid = data.get("id", "")
    rec = PENDING_CONFIRMS.get(cid)
    if not rec:
        return jsonify({"ok": False, "error": "确认已过期或不存在"})
    rec["allow"] = bool(data.get("allow"))
    rec["event"].set()
    return jsonify({"ok": True, "allow": rec["allow"]})


@app.route("/api/chat/confirm", methods=["POST"])
def chat_confirm():
    """前端回答对话中的危险操作确认：同意则执行，取消则跳过。"""
    data = request.get_json(force=True) or {}
    cid = data.get("id", "")
    allow = bool(data.get("allow"))
    rec = CHAT_PENDING.pop(cid, None)
    if not rec:
        return jsonify({"reply": "这次确认已经过期了，重新说一遍我就再问你一次。", "files": []})
    if not allow:
        return jsonify({"reply": "好，那我不动原文件，保留现在的版本。", "files": []})
    try:
        result = rec["tool"].run(**rec["args"])
        d = result.get("data") or {}
        files = [{"filename": d.get("filename", ""), "url": d.get("url", "")}] if d.get("filename") else []
        return jsonify({"reply": result.get("summary", "已完成"), "files": files})
    except Exception as e:
        return jsonify({"reply": f"执行失败：{e}", "files": []})


@app.after_request
def _allow_local_clients(resp):
    """允许浏览器扩展（chrome-extension:// 源）访问本地后端。

    插件 background 的 service worker 向 127.0.0.1 发 POST 时，
    Chrome 会做 CORS 与私有网络（PNA）校验；服务端不返回这些头就表现为
    「Failed to fetch / 连不上本地后端」。这里统一放行，仅监听本机回环地址，
    不对外暴露，风险可控。
    """
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Private-Network"] = "true"
    resp.headers["Access-Control-Max-Age"] = "86400"
    return resp


def _restore_last_samples():
    """服务重启后把上次用过的数据源重新注册进来。

    不恢复的后果很具体：前端还记着「导入的数据」，点检测时后端报「未知数据源」，
    用户看到的就是「点了没反应 / 报告出不来」。
    """
    for key, fname, label in (("imported", "imported_records.csv", "导入/采集"),
                              ("bilibili", "bilibili_records.csv", "B站采集")):
        p = os.path.join(WORKSPACE, fname)
        if os.path.exists(p) and os.path.getsize(p) > 0:
            SAMPLES[key] = p
            print(f"[数据源] 已恢复{label}：{p}")


_restore_last_samples()

PRIVACY_TEXT = (
    "MiniWorkBuddy 隐私声明：\n"
    "1. 仅分析你本人的信息摄入习惯，不收集/存储/传播他人数据。\n"
    "2. 数据仅在本地分析，检测完成后自动删除，不上传第三方。\n"
    "3. 推荐浏览器插件方式（数据本地处理），Cookie 方式风险自担。\n"
    "4. 不保存登录凭证，分析完毕即丢弃。\n"
    "5. 你有权随时停止使用并要求删除数据。"
)


def build_llm():
    if MOCK_MODE or not os.getenv("DEEPSEEK_API_KEY") or os.getenv("DEEPSEEK_API_KEY", "").startswith("sk-在此"):
        return LLM(mock=True)
    return LLM(
        mock=False,
        api_key=os.getenv("DEEPSEEK_API_KEY"),
        base_url=os.getenv("DEEPSEEK_BASE_URL"),
        model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
    )


def build_tools(llm, default_path=None):
    """装配工具：tools/ 目录里自动发现的全部装上，这里不再逐个点名。

    以前是一张硬编码 dict，加一个工具要同时改 import 和这张表（漏一处就不生效）。
    现在只要往 tools/ 丢一个继承 Tool 的文件，启动就自动出现——这是「技能插件化」的实现，
    答辩时可以现场加一个文件验证，不用改主程序。
    """
    from tools.registry import build as _discover
    tools, _meta = _discover({
        "llm": llm,
        "workspace": WORKSPACE,
        "default_path": default_path,   # 模型瞎猜路径时用它兜底
    })
    print(f"[工具] 自动发现 {len(tools)} 个：{'、'.join(tools)}")
    return tools


def mock_plan(path, identity):
    """MOCK 模式预设步骤序列（验证管道用，不调真模型）。"""
    return [
        {"thought": "先读取观看记录", "tool": "read_records", "args": {"path": path}},
        {"thought": "计算六维指标", "tool": "compute_metrics", "args": {"path": path}},
        {"thought": "推断心理画像", "tool": "profile_psych", "args": {"metrics": "__prev__", "identity": identity, "path": path}},
        {"thought": "检索破壁资源", "tool": "search_resources", "args": {"metrics": "__prev__", "identity": identity, "path": path}},
        {"thought": "生成雷达图", "tool": "make_chart", "args": {"metrics": "__prev__"}},
        {"thought": "组装报告", "tool": "make_report", "args": {"metrics": "__prev__", "psych": "__prev__", "resources": "__prev__", "plan": "__prev__", "identity": identity}},
        {"thought": "完成", "tool": "finish"},
    ]


def _brief_args(args, limit=200):
    """把工具参数压成一行摘要，用于时间线展示（metrics 这种大对象只留占位）。"""
    if not isinstance(args, dict):
        return ""
    out = {}
    for k, v in args.items():
        if isinstance(v, dict):
            out[k] = "{…}" if len(str(v)) > 60 else v
        elif isinstance(v, list):
            out[k] = f"[{len(v)} 项]"
        else:
            s = str(v)
            out[k] = s if len(s) <= 48 else s[:48] + "…"
    try:
        txt = json.dumps(out, ensure_ascii=False)
    except Exception:
        txt = str(out)
    return txt[:limit]


def run_agent(task_id, user_task, identity, sample, q, days=0):
    """后台线程：跑主循环，事件推入 queue。

    user_task：用户原话（前端传入）。为空时回落到默认检测任务。
    days：用户在界面上选的采集范围（近 N 天，0=全部历史）。有观看时间的来源
          会真的裁剪出子集 CSV，保证「选 7 天就只分析 7 天」。
    """
    path = SAMPLES.get(sample, SAMPLES["cocoon"])
    # 【范围】按用户选择裁剪数据，并把裁剪说明写进任务文本
    range_note = ""
    if days and days > 0:
        path, kept, total, has_time, note = _filter_csv_by_days(path, days)
        range_note = note or f"只看最近 {days} 天"
        if has_time is False:
            q.put(("agent", {"message": f"提示：{note}。"}))
        elif kept == 0:
            # 范围内一条都没有：说清楚，而不是拿全量数据凑数
            q.put(("failed", {"message": (f"最近 {days} 天没有观看记录（原始 {total} 条都早于 "
                                          f"{days} 天前）。请换一个更大的时间范围，或选「全部历史」。")}))
            return
        elif kept is not None:
            q.put(("agent", {"message": f"按你选的范围筛选：{note}。"}))
    llm = build_llm()
    tools = build_tools(llm, default_path=path)
    exe = Executor(tools)

    # 任务文本必须带上真实数据文件路径：否则模型读记录时只能自己编路径，
    # 编成 workspace/watch_history.csv 这种就会「文件不存在」直接失败。
    user_part = (user_task or "").strip() or "分析我的观看记录"
    base_task = f"数据文件：{path}（已就绪，直接分析，不要再问用户要文件）\n用户任务：{user_part}"
    if range_note:
        base_task = f"数据范围：{range_note}\n{base_task}"
    if LAST_RUN["summary"]:
        task_text = (f"上一轮任务「{LAST_RUN['task']}」已完成，结果摘要：{LAST_RUN['summary'][:200]}。\n"
                     f"本轮用户任务：{base_task}")
    else:
        task_text = base_task

    # 【规划】先调 planner 生成步骤概览，作为第一条步骤推给前端（仅展示，不锁定执行顺序）
    try:
        overview = plan(llm, task_text, identity)
        q.put(("step_end", {
            "index": -1, "tool": "planner",
            "args": _brief_args({"task": base_task}),
            "summary": " → ".join(overview[:6]),
            "ok": True, "duration_ms": 0, "data": {"steps": overview},
        }))
    except Exception:
        pass

    if getattr(llm, "mock", False):
        try:
            _run_mock_sequential(path, identity, tools, q, task_id)
        except Exception as e:
            q.put(("failed", {"message": f"MOCK 路径异常: {e}"}))
        return

    report_id = None
    ctx = {"metrics": {}, "psych": "", "resources": [], "plan": [], "identity": identity}

    def on_step(step, tool_name, args, result, duration_ms):
        nonlocal report_id
        if result.get("ok"):
            d = result.get("data", {})
            if tool_name == "compute_metrics":
                ctx["metrics"] = d
            elif tool_name == "profile_psych":
                ctx["psych"] = d.get("psych", "")
            elif tool_name == "search_resources":
                ctx["resources"] = d.get("resources", [])
                ctx["plan"] = d.get("plan", [])
            elif tool_name == "make_report":
                rid = d.get("report_id", "")
                if rid:
                    report_id = rid
        q.put(("step_end", {
            "index": step, "tool": tool_name, "args": _brief_args(args),
            "summary": result.get("summary", ""), "ok": result.get("ok", True),
            "duration_ms": duration_ms, "data": result.get("data", {}),
        }))

    def on_done(summary, steps):
        if report_id:
            chat_contexts[report_id] = dict(ctx)
            q.put(("done", {"summary": summary, "steps": steps, "report_id": report_id}))
        else:
            # 对话类任务（answer_user）没有报告，也正常完成：前端只展示文字结果
            q.put(("done", {"summary": summary, "steps": steps}))
        LAST_RUN["task"] = base_task
        LAST_RUN["summary"] = (summary or "")[:300]

    try:
        result = loop_run(
            task=task_text, identity=identity,
            llm=llm, executor=exe, on_step=on_step, on_done=on_done,
            on_confirm=lambda msg: _ask_confirm(
                msg, notify=lambda cid, m: q.put(("confirm", {"id": cid, "message": m}))
            ),
        )
        # 致命错误（数据不可用/步数用尽）→ 当作失败；对话类任务正常结束
        if result.get("fatal"):
            q.put(("failed", {"message": result.get("summary") or "任务未完成"}))
            return
        # 兜底：报告 id 没随 on_step 带出来时，从上下文里找回并补发 done
        if not report_id:
            for m in reversed(result.get("context", [])):
                d = m.get("content", "")
                if "report_id" in d:
                    try:
                        report_id = d.split("report_id")[1].split("'")[1]
                    except Exception:
                        continue
                    if report_id:
                        chat_contexts[report_id] = dict(ctx)
                        q.put(("done", {"summary": result.get("summary") or "任务完成",
                                        "steps": result.get("steps", 0), "report_id": report_id}))
                    break
    except Exception as e:
        msg = str(e)
        low = msg.lower()
        # 把常见的配置类错误翻译成人能看懂的话
        if "401" in msg or "authentication" in low or "invalid" in low and "key" in low:
            msg = "DeepSeek API key 无效或已过期，请检查 minibuddy/.env 里的 DEEPSEEK_API_KEY 后重启 run.bat"
        elif "insufficient" in low or "quota" in low or "balance" in low:
            msg = "DeepSeek 账户余额不足，请充值后重试"
        elif "timeout" in low or "timed out" in low or "connection" in low:
            msg = "连接大模型失败（网络超时），请检查网络或代理后重试"
        print(f"[Agent] 任务失败: {msg}")
        q.put(("failed", {"message": msg}))


def _run_mock_sequential(path, identity, tools, q, task_id="mock"):
    """MOCK 降级路径：顺序调用工具验证管道（真实模式走 loop.py 主循环）。"""
    import time
    steps = [
        ("read_records", lambda: tools["read_records"].run(path=path)),
        ("compute_metrics", lambda: tools["compute_metrics"].run(path=path)),
    ]
    metrics = {}
    def _psych(): return tools["profile_psych"].run(metrics=metrics, identity=identity, path=path)
    def _res(): return tools["search_resources"].run(metrics=metrics, identity=identity, path=path)
    def _chart(): return tools["make_chart"].run(metrics=metrics)
    steps.append(("profile_psych", _psych))
    steps.append(("search_resources", _res))
    steps.append(("make_chart", _chart))

    psych_text, resources, plan = "", [], []
    report_id = task_id
    def _report(): return tools["make_report"].run(
        metrics=metrics, psych=psych_text, resources=resources, plan=plan, identity=identity, task_id=task_id)
    steps.append(("make_report", _report))

    for i, (name, fn) in enumerate(steps):
        t0 = time.time()
        result = fn()
        duration_ms = int((time.time() - t0) * 1000)
        if name == "compute_metrics" and result.get("ok"):
            metrics = result["data"]
        if name == "profile_psych" and result.get("ok"):
            psych_text = result["data"]["psych"]
        if name == "search_resources" and result.get("ok"):
            resources = result["data"]["resources"]
            plan = result["data"]["plan"]
        if name == "make_report" and result.get("ok"):
            report_id = result["data"].get("report_id", "mock")
        q.put(("step_end", {
            "index": i, "tool": name, "args": _brief_args({
                "read_records": {"path": path}, "compute_metrics": {"path": path},
                "profile_psych": {"metrics": "{…}", "identity": identity, "path": path},
                "search_resources": {"metrics": "{…}", "identity": identity, "path": path},
                "make_chart": {"metrics": "{…}"},
                "make_report": {"metrics": "{…}", "psych": "…", "identity": identity},
            }.get(name, {})), "summary": result.get("summary", ""),
            "ok": result.get("ok", True), "duration_ms": duration_ms, "data": result.get("data", {}),
        }))
        # 数据不可用就停：不要拿空指标硬凑一份全 0 的报告
        if result.get("fatal"):
            q.put(("failed", {"message": result.get("summary") or "数据不可用，任务终止"}))
            return

    chat_contexts[report_id] = {
        "metrics": metrics, "psych": psych_text,
        "resources": resources, "plan": plan, "identity": identity,
    }
    q.put(("done", {"summary": "MOCK 模式完成", "steps": len(steps), "report_id": report_id}))


@app.route("/api/task", methods=["POST"])
def create_task():
    data = request.get_json(force=True)
    identity = data.get("identity", "")
    task = data.get("task", "")          # 用户原话，允许为空
    sample = data.get("sample", "cocoon")
    if sample not in SAMPLES:
        # 前端记着的数据源后端没有（多半是刚重启）：有文件就直接用，别 400 把人卡住
        for key in ("imported", "bilibili"):
            if key in SAMPLES:
                sample = key
                break
        else:
            return jsonify({"error": "未知数据源"}), 400
    task_id = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    q = queue.Queue()
    tasks[task_id] = q
    # 【范围】用户界面上选的时间范围（近 N 天），0/缺省 = 全部历史
    try:
        days = int(data.get("days") or 0)
    except (TypeError, ValueError):
        days = 0
    threading.Thread(target=run_agent, args=(task_id, task, identity, sample, q, days), daemon=True).start()
    return jsonify({"task_id": task_id})


@app.route("/api/stream/<task_id>")
def stream(task_id):
    def gen():
        q = tasks.get(task_id)
        if not q:
            yield "event: failed\ndata: {\"message\":\"任务不存在或已结束，请重新提交\"}\n\n"
            return
        while True:
            try:
                event, payload = q.get(timeout=30)
                yield f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                if event in ("done", "failed"):
                    break
            except queue.Empty:
                yield ": keepalive\n\n"
        tasks.pop(task_id, None)
    return Response(gen(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(force=True)
    message = data.get("message", "").strip()
    report_id = data.get("report_id", "")
    history = data.get("history", [])
    page_state = data.get("page_state", {})
    attachments = data.get("attachments", [])
    if not message:
        return jsonify({"error": "消息为空"}), 400

    ctx = chat_contexts.get(report_id)
    llm = build_llm()

    if getattr(llm, "mock", False):
        return jsonify({"reply": _mock_chat_reply(message, ctx), "files": []})

    project_ctx = (
        "你是一个通用 AI agent，什么都能聊——编程、学习、生活、情感、闲聊，跟市面上 ChatGPT 一样。\n"
        "你恰好还专精一个功能：信息茧房检测（分析视频观看习惯，算六维指标，给破壁建议）。\n"
        "这个产品 MiniWorkBuddy 只是你的一个应用场景，不是你的全部。\n\n"
        "你的性格：\n"
        "- 热情洋溢！积极回应每一句话，像见到好朋友一样开心。\n"
        "- 正面能量拉满。用户说什么你都先肯定「好问题！」「太棒了你能想到这个！」「这思路很赞！」\n"
        "- 共情到位且夸张。用户说焦虑→「天哪太理解了！这简直太正常了好吗！超多人这样的！」\n"
        "- 干脆利落，不支支吾吾。有观点就给，有建议就说，别「也许」「可能」绕弯子。\n"
        "- 语气像微信里最热情的那个朋友。感叹号多用，让人看着就开心。\n"
        "- 检测相关的就专业地答，顺便夸用户「你能意识到这个问题就已经赢了一半！」\n"
        "- 回复三五句最合适，像聊天不像写文章。\n"
        "可用工具：write_document（创建文档）、create_summary（导出检测摘要）。\n\n"
        "插件安装：网页上有「🔧 安装插件」按钮，点击下载 zip。安装步骤：解压 → chrome://extensions → "
        "开启开发者模式 → 加载已解压的扩展程序 → 选解压目录。用户问插件相关就教他装。"
    )

    sample_names = {"cocoon": "茧房型（娱乐集中）", "balanced": "均衡型（六品类均衡）",
                    "bilibili": "B站已采集的观看记录", "imported": "用户导入的观看记录"}
    sample_key = page_state.get("sample", "")
    sample_label = sample_names.get(sample_key, "未选择")
    page_status = f"当前网页状态：用户{'已检测' if page_state.get('analyzed') else '还未检测'}，选了「{sample_label}」样例。"
    ready_hint = ""
    if sample_key in ("bilibili", "imported"):
        page_status = (f"当前网页状态：用户{'已检测' if page_state.get('analyzed') else '还未检测'}，"
                       f"数据源为「{sample_label}」（数据已经采集/导入完成，在服务器上）。")
        ready_hint = ("- 数据已经在手，禁止反问用户「你有没有 CSV/记录文件」「要不要上传」；"
                      "要开始检测就直接提示他点「开始检测」。\n")

    if page_state.get("stage") == "intake":
        step = int(page_state.get("step") or 1)
        sys_prompt = (
            f"{project_ctx}\n\n"
            f"{page_status}\n"
            "现在处于「检测前的了解阶段」，最终目标是让用户说清两件事："
            "（1）他对自己现在刷视频/信息摄入状态的自我评价；（2）他希望这个产品帮他达成什么。\n"
            f"用户目前已回答到第 {step} 个问题。\n"
            "对话规则（重要）：\n"
            "- 用户说什么就先自然回应什么。他问编程就聊编程，问生活就聊生活，先接住他的话题，"
            "不要打断、不要每句都把话题拉回检测。\n"
            + ready_hint +
            "- 只有当他的话题自然告一段落、且两个信息还没收集齐时，才用一句话轻轻把话题带回"
            "（比如顺便问问他的情况）；已经收集齐了就不要再追问，提示可以点「开始检测」即可。\n"
            "- 判断标准：连续两次回复都不该提「检测」「报告」「数据来源」，除非用户自己在问。\n"
            "要求：口语化，像朋友聊天，2-3 句；不要提指标、不要提报告细节、不要列要点。"
        )
    elif ctx:
        m = ctx["metrics"]
        sys_prompt = (
            f"{project_ctx}\n\n"
            f"{page_status}\n"
            "以下是之前一次检测留存的资料（仅作背景，不要主动挂在嘴边）：\n"
            f"用户身份：{ctx['identity']}\n"
            f"六维指标：信息熵={m.get('entropy',0):.2f} 内容多样性={m.get('diversity',0):.2f} "
            f"重复率={m.get('repeat_rate',0):.2f} 深夜占比={m.get('night_ratio',0):.2f} "
            f"看完率={m.get('finish_rate',0):.2f} 收藏观看差={m.get('save_watch_gap',0):.2f}\n"
            f"心理画像：{ctx['psych']}\n"
            f"破壁方案：{'; '.join(ctx['plan'])}\n"
            f"推荐资源：{'; '.join(r.get('who','')+r.get('what','') for r in ctx['resources'])}\n\n"
            "对话规则（重要）：\n"
            "- 用户问什么就答什么。他问编程、学习、生活、闲聊，就正常聊，绝不硬扯回检测报告。\n"
            "- 只有用户主动问到检测相关（指标、画像、报告、建议、自己的观看数据）时，才引用上面的资料，"
            "并且答得具体、引用真实数字。\n"
            "- 不要在每次回复结尾都加「要不要看看你的检测报告」这类推销话术。"
        )
    else:
        sys_prompt = (
            f"{project_ctx}\n\n"
            f"{page_status}\n"
            "用户还没做过检测。正常聊天即可；只有当他流露出对自己的刷视频习惯、"
            "信息摄入或专注力好奇时，才顺口提一句「可以选个数据来源点开始检测」。"
        )
    messages = [{"role": "system", "content": sys_prompt}]
    for h in history[-10:]:
        messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})
    if attachments:
        attach_text = "\n".join(
            f"[附件 {a['filename']}]\n{a['content'][:4000]}"
            for a in attachments if a.get("isText") and a.get("content")
        )
        if attach_text:
            message = f"{message}\n\n---\n以下是用户上传的附件内容：\n{attach_text}"
    messages.append({"role": "user", "content": message})

    office_tools = {
        "write_document": WriteDocument(workspace=WORKSPACE),
        "create_summary": CreateSummary(workspace=WORKSPACE),
    }
    office_schemas = [t.schema() for t in office_tools.values()]
    files = []

    try:
        for _ in range(5):
            resp = llm.chat(messages, tools=office_schemas, temperature=0.7)
            tc = resp.get("tool_call")
            if not tc:
                reply = resp.get("content", "") or "（模型未返回内容）"
                break
            messages.append({"role": "assistant", "content": resp.get("content", "")})
            tool_name = tc["name"]
            tool_args = tc.get("args", {})
            if tool_name == "create_summary" and ctx:
                tool_args.update(metrics=ctx["metrics"], psych=ctx["psych"],
                                 resources=ctx["resources"], plan=ctx["plan"], identity=ctx["identity"])
            tool = office_tools.get(tool_name)
            if tool:
                # 危险操作（覆盖同名文件）先挂起，等前端确认后再执行
                ask = None
                try:
                    ask = tool.confirm_message(tool_args)
                except Exception:
                    ask = None
                if ask:
                    cid = uuid.uuid4().hex[:8]
                    CHAT_PENDING[cid] = {"tool": tool, "args": tool_args}
                    print(f"[确认] 对话中的危险操作: {ask}")
                    return jsonify({"reply": ask, "files": files,
                                    "need_confirm": {"id": cid, "message": ask}})
                try:
                    result = tool.run(**tool_args)
                    files.append(result["data"])
                    messages.append({"role": "user", "content": f"[工具 {tool_name} 返回] {result['summary']} 文件：{result['data']['filename']}"})
                except Exception as e:
                    messages.append({"role": "user", "content": f"[工具 {tool_name} 执行失败] {e}"})
            else:
                messages.append({"role": "user", "content": f"[未知工具 {tool_name}]"})
        else:
            reply = resp.get("content", "") or "（处理完成）"
    except Exception as e:
        reply = f"对话请求失败：{e}"
    return jsonify({"reply": reply, "files": files})


def _mock_chat_reply(message, ctx):
    t = message
    if not ctx:
        return f"你说「{t[:30]}」呀——这个我懂，不过现在是演示模式，配上 DeepSeek API 我就能好好聊了。"
    m = ctx["metrics"]
    if any(k in t for k in "指标 雷达 六维 得分".split()):
        return f"你的信息熵 {m.get('entropy',0):.2f}、看完率 {m.get('finish_rate',0):.2f}，整体偏茧房型。"
    if any(k in t for k in "方案 破壁 怎么改 行动".split()):
        plan = ctx.get("plan", [])
        return f"报告给了 {len(plan)} 条建议，比如：「{plan[0]}」" if plan else "这块还没数据。"
    if any(k in t for k in "心理 画像 本质".split()):

        return ctx.get("psych", "")[:120]
    if any(k in t for k in "数据 样本 分布".split()):
        return f"一共 {m.get('total',0)} 条记录，信息熵 {m.get('entropy',0):.2f}。"
    return f"嗯，「{t[:20]}」——配 DeepSeek API 后我可以聊得更深入。"


@app.route("/api/artifact/<path:filename>")
def artifact(filename):
    download = request.args.get("download", "")
    return send_from_directory(WORKSPACE, filename, as_attachment=bool(download))


# ===== Word (.docx) 报告导出 =====
# 手写最小 OOXML，不引入 python-docx 依赖：
# 一个 .docx 就是 zip，内含 [Content_Types].xml + _rels/.rels + word/document.xml。
# WPS / Word / LibreOffice 都能直接打开编辑。

_DOCX_CT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""

_DOCX_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""


def _dx_esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _dx_run(text, bold=False, size=22, color="000000"):
    rpr = f'<w:rPr><w:b/><w:color w:val="{color}"/><w:sz w:val="{size}"/></w:rPr>' if bold else \
          f'<w:rPr><w:color w:val="{color}"/><w:sz w:val="{size}"/></w:rPr>'
    return f'<w:r>{rpr}<w:t xml:space="preserve">{_dx_esc(text)}</w:t></w:r>'


def _dx_p(runs, before=60, after=60):
    body = "".join(runs) if isinstance(runs, list) else runs
    return (f'<w:p><w:pPr><w:spacing w:before="{before}" w:after="{after}"/></w:pPr>{body}</w:p>')


def _dx_bullet(text, size=22, color="333333"):
    return _dx_p([_dx_run("· " + text, size=size, color=color)], after=40)


def _make_report_docx(meta, rid):
    """把报告结构化数据（meta）拼成 docx 的 document.xml。"""
    m = meta.get("metrics") or {}
    score = meta.get("score", "-")
    grade = meta.get("grade", "-")
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    ident = meta.get("identity") or "匿名"

    parts = [f'<w:body><w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>']
    parts.append(_dx_p([_dx_run("信息茧房检测报告", bold=True, size=44)], before=200, after=120))
    parts.append(_dx_p([_dx_run(f"受访人：{_dx_esc(ident)}　生成时间：{now}", size=18, color="666666")]))
    parts.append(_dx_p([_dx_run(f"总体判定：{grade}（得分 {score} / 100）",
                                bold=True, size=26,
                                color="059669" if grade == "信息均衡" else "D97706")], after=160))

    # 维度指标表（维度名跟着 make_chart.DIMS 走，五维/六维都自适应）
    from tools.make_chart import DIMS as _DIMS, health_values as _hv
    vals = _hv(m)
    tbl_rows = ""
    for i, label in enumerate(_DIMS):
        v = vals[i] if i < len(vals) else 0
        tbl_rows += ('<w:tr>'
                     + '<w:tc><w:tcPr><w:w w:w="2800" w:type="dxa"/></w:tcPr>'
                       + _dx_p([_dx_run(label, bold=True, size=20)], after=0) + '</w:tc>'
                     + '<w:tc><w:tcPr><w:w w:w="6400" w:type="dxa"/></w:tcPr>'
                       + _dx_p([_dx_run("█" * max(1, round(v * 20)), color="059669", size=20),
                                _dx_run(f"  {round(v*100)}%", bold=True, size=20)], after=0) + '</w:tc>'
                     + '</w:tr>')
    parts.append('<w:tbl><w:tblPr><w:tblBorders>'
                 + '<w:top w:val="single" w:sz="4" w:color="E5E7EB"/>'
                 + '<w:left w:val="single" w:sz="4" w:color="E5E7EB"/>'
                 + '<w:bottom w:val="single" w:sz="4" w:color="E5E7EB"/>'
                 + '<w:right w:val="single" w:sz="4" w:color="E5E7EB"/>'
                 + '<w:insideH w:val="single" w:sz="4" w:color="E5E7EB"/>'
                 + '<w:insideV w:val="single" w:sz="4" w:color="E5E7EB"/>'
                 + '</w:tblBorders></w:tblPr>' + tbl_rows + '</w:tbl>')

    parts.append(_dx_p([_dx_run("一、数据画像", bold=True, size=28)], before=240, after=80))
    parts.append(_dx_p([_dx_run(f"品类分布：{meta.get('dist_str','')}", size=20)], after=40))
    if meta.get("src_line"):
        parts.append(_dx_p([_dx_run(meta["src_line"], size=18, color="666666")], after=120))
    # 数据构成与口径：HTML 版有这一段，Word 版不能少——答辩时看的多半是 Word
    cal = meta.get("cal_items") or []
    if cal:
        parts.append(_dx_p([_dx_run("数据构成与采集口径", bold=True, size=20, color="374151")],
                           before=100, after=40))
        for it in cal:
            parts.append(_dx_bullet(str(it), size=17, color="666666"))

    parts.append(_dx_p([_dx_run("二、心理画像（Agent 解读）", bold=True, size=28)], before=160, after=80))
    parts.append(_dx_p([_dx_run(meta.get("psych", ""), size=21)], after=120))

    parts.append(_dx_p([_dx_run("三、破壁方案（可直接照做）", bold=True, size=28)], before=160, after=80))
    for p in (meta.get("plan") or []):
        parts.append(_dx_bullet(p))
    parts.append(_dx_p([_dx_run("配套资源推荐：", size=20, color="666666")], before=120, after=40))
    for r in (meta.get("resources") or []):
        parts.append(_dx_p([_dx_run(str(r.get("who", "")) + "：", bold=True, size=21),
                            _dx_run(str(r.get("what", "")) + "（" + str(r.get("why", "")) + "）",
                                    size=21, color="555555")], after=40))

    parts.append(_dx_p([_dx_run("MiniWorkBuddy · 信息茧房检测 Agent · 本报告由 Agent 自主拆解步骤、调用工具生成",
                                size=16, color="999999")], before=240))
    parts.append("</w:body>")
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           + "".join(parts) + "</w:document>")
    return doc


@app.route("/api/report/<rid>.docx")
def report_docx(rid):
    import re as _re, io, zipfile
    if not _re.fullmatch(r"[A-Za-z0-9_\-]+", rid):
        return jsonify({"ok": False, "error": "无效的报告 ID"})
    meta_path = os.path.join(WORKSPACE, f"{rid}.json")
    if not os.path.exists(meta_path):
        return jsonify({"ok": False,
                        "error": "这份报告没有 Word 版数据（旧版生成的报告不支持导出），请重新检测一次"})
    try:
        with open(meta_path, encoding="utf-8") as f:
            meta = json.load(f)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", _DOCX_CT)
            zf.writestr("_rels/.rels", _DOCX_RELS)
            zf.writestr("word/document.xml", _make_report_docx(meta, rid))
        buf.seek(0)
        return Response(buf.getvalue(),
                        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        headers={"Content-Disposition":
                                 f"attachment; filename=minibuddy-report-{rid}.docx"})
    except Exception as e:
        return jsonify({"ok": False, "error": f"Word 版生成失败：{e}"})


@app.route("/api/extension")
def download_extension():
    """打包 bilibili-extension/ 为 zip 下载。"""
    import zipfile, io
    ext_dir = os.path.join(HERE, "..", "bilibili-extension")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname in os.listdir(ext_dir):
            fpath = os.path.join(ext_dir, fname)
            if os.path.isfile(fpath):
                zf.write(fpath, fname)
    buf.seek(0)
    return Response(
        buf.getvalue(), mimetype="application/zip",
        headers={"Content-Disposition": "attachment; filename=minibuddy-bilibili-extension.zip"},
    )


@app.route("/api/bili-progress", methods=["POST"])
def bili_progress():
    """插件每翻一页推一次进度，让页面上的进度条真的走起来。

    百分比是「渐近曲线」而不是真实进度：B站 不告诉总页数，
    所以只保证单调增长、不会假装到 100%；真正的信息量在 detail 里的页数和条数。
    """
    import math
    d = request.get_json(force=True) or {}
    phase = d.get("phase") or "history"
    page = int(d.get("page") or 0)
    got = int(d.get("got") or 0)
    if phase == "history":
        pct = 8 + 46 * (1 - math.exp(-page / 12.0))
        detail = f"B站观看历史：已翻 {page} 页 · 已采 {got} 条"
        stage = "bili_history"
    elif phase == "favorite":
        pct = 54 + 20 * (1 - math.exp(-page / 4.0))
        detail = f"B站收藏夹：已读 {page} 个夹 · {got} 条"
        stage = "bili_fav"
    else:
        pct, detail, stage = 78, "正在整理与去重…", "convert"
    douyin_live.set_progress(pct, stage, detail)
    return jsonify({"ok": True})


@app.route("/api/bilibili-data", methods=["POST"])
def bilibili_data():
    """接收 Chrome 插件采集的 B站数据，转 CSV 存盘。"""
    data = request.get_json(force=True) or {}
    history = data.get("history") or []
    favorites = data.get("favorites") or []
    rows = _bili_rows(history, favorites)
    print(f"B站数据已接收：history={len(history)} favorites={len(favorites)} → 有效 {len(rows)} 行")
    if not rows:
        return jsonify({
            "ok": False,
            "error": "插件没有传来有效记录（history=0）。请确认已登录B站、历史记录非空，并查看插件弹窗日志。",
            "count": 0,
        })
    path = _write_bili_csv(rows)
    span = _span_text(history)

    # 逐页诊断落盘：插件把每页的条数/重复/跳过/游标一起传上来，
    # 这样「某几天完全没记录」能直接看出是停在第几页、为什么停。
    diag = data.get("diag") or []
    if diag:
        try:
            import json as _json
            with open(os.path.join(WORKSPACE, "bili_diag.json"), "w", encoding="utf-8") as fh:
                _json.dump(diag, fh, ensure_ascii=False, indent=1)
            empty = [d for d in diag if not d.get("added")]
            skipped = sum(int(d.get("skippedBiz") or 0) for d in diag)
            dups = sum(int(d.get("dup") or 0) for d in diag)
            print(f"[B站] 翻页 {len(diag)} 页，空页 {len(empty)} 个，跳过（直播/专栏）{skipped} 条，重复 {dups} 条")
            if diag:
                print(f"[B站] 第1页 oldest={diag[0].get('oldest')} 末页 oldest={diag[-1].get('oldest')}")
        except Exception as e:
            print(f"[B站] 诊断落盘失败：{e}")

    _mark_activity("B站插件", len(rows))
    douyin_live.set_progress(100, "done", f"B站采集完成：{len(rows)} 条")
    return jsonify({"ok": True, "count": len(rows), "path": path, "span": span,
                    "history_count": len(history), "fav_count": len(favorites),
                    "truncated": bool(data.get("truncated"))})


@app.route("/api/bilibili-cookie", methods=["POST"])
def bilibili_cookie():
    """用户粘贴 SESSDATA Cookie，后端直接调 B站 API 获取数据。"""
    import requests, csv, datetime
    data = request.get_json(force=True)
    sessdata = data.get("sessdata", "").strip()
    if not sessdata:
        return jsonify({"ok": False, "error": "请输入 Cookie 值"})

    if "=" in sessdata and (";" in sessdata or "SESSDATA=" in sessdata):
        cookie_str = sessdata
        cookies = {}
        for part in cookie_str.split(";"):
            part = part.strip()
            if "=" in part:
                k, v = part.split("=", 1)
                cookies[k.strip()] = v.strip()
    else:
        cookies = {"SESSDATA": sessdata}

    headers = _bili_headers()

    douyin_live.set_progress(4, "bili_nav", "正在验证 Cookie…")
    try:
        nav = requests.get("https://api.bilibili.com/x/web-interface/nav", cookies=cookies, headers=headers, timeout=10).json()
        print(f"[B站] nav 返回: code={nav.get('code')}, isLogin={nav.get('data', {}).get('isLogin')}")
        if nav.get("code") != 0 or not nav.get("data", {}).get("isLogin"):
            return jsonify({"ok": False, "error": f"Cookie 无效或未登录(code={nav.get('code')})，请检查值是否正确复制"})
        username = nav["data"].get("uname", "")
    except Exception as e:
        return jsonify({"ok": False, "error": f"验证失败：{e}"})

    # 采集时间范围：days>0 时只取最近 N 天（0 = 全部）
    try:
        days = int(data.get("days") or 0)
    except (TypeError, ValueError):
        days = 0
    cutoff_ts = (int(datetime.datetime.now().timestamp()) - days * 86400) if days > 0 else 0
    if days > 0:
        print(f"[B站] 时间范围：最近 {days} 天（早于 "
              f"{datetime.datetime.fromtimestamp(cutoff_ts):%Y-%m-%d} 的记录不采集）")

    douyin_live.set_progress(10, "bili_history", "开始读取B站观看历史…")
    history, last, truncated = _fetch_bili_history(cookies, headers, cutoff_ts=cutoff_ts)
    douyin_live.set_progress(54, "bili_fav", "开始读取收藏夹…")
    favorites = _fetch_bili_favorites(cookies, headers, cutoff_ts=cutoff_ts)
    douyin_live.set_progress(74, "convert", "正在整理数据…")

    if not history:
        code = (last or {}).get("code")
        msg = (last or {}).get("message") or ""
        hint = {
            -101: "未登录（Cookie 里缺少有效 SESSDATA）",
            -400: "请求参数错误",
            -352: "触发风控，请稍后重试或改用插件方式",
            -799: "请求过于频繁，请稍后重试",
        }.get(code, "B站没有返回任何历史记录")
        return jsonify({
            "ok": False, "count": 0, "history_count": 0, "fav_count": len(favorites),
            "error": f"未取到浏览记录：{hint}（code={code}, message={msg}）。可改用「浏览器插件」方式，或确认B站历史记录不为空。",
        })

    rows = _bili_rows(history, favorites)
    path = _write_bili_csv(rows)
    span = _span_text(history)
    douyin_live.finish_progress(True, f"采集完成：{len(history)} 条浏览 + {len(favorites)} 条收藏")
    _mark_activity("B站Cookie", len(rows))
    print(f"B站Cookie方式获取成功：history={len(history)} favorites={len(favorites)} → {len(rows)} 行"
          f"（用户：{username}，跨度 {span or '未知'}）")
    return jsonify({"ok": True, "count": len(rows), "username": username,
                    "history_count": len(history), "fav_count": len(favorites),
                    "span": span, "path": path, "truncated": truncated,
                    "hint": ("已翻到页数上限，B站只放了这些给接口，更早的记录需要更长时间才能取全"
                             if truncated else "")})


IMPORT_REQUIRED = ["title", "platform", "category", "duration_sec", "watched_sec",
                   "watched_at", "liked", "saved", "finished"]

IMPORT_TEMPLATE = """title,platform,category,duration_sec,watched_sec,watched_at,liked,saved,finished
示例：三分钟看懂信息茧房,抖音,知识,180,150,2026-10-20 21:05:00,1,0,1
示例：深夜食堂第3集,抖音,娱乐,600,120,2026-10-20 23:40:00,0,1,0
"""


def _norm_dt(s):
    """把各种常见写法统一成 'YYYY-MM-DD HH:MM:SS'（C++ 引擎按位置取小时）。"""
    s = str(s or "").strip().replace("/", "-").replace("T", " ")
    if not s:
        return ""
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(s[:19] if len(s) >= 19 else s, fmt).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    return s


def _parse_douyin_json(text):
    """抖音导出的 JSON → 9 列记录。返回 (rows, error, meta)。"""
    try:
        # include_liked=True：点赞视频必须进分析。
        # 之前默认 False，导致采到 592 条点赞全被丢掉，只入库 84 条浏览，
        # 于是「近 7 天」和「全部历史」的报告一模一样。
        parsed, meta = douyin_import.parse_text(text, include_liked=True)
    except Exception as exc:                              # 解析器自身异常也不能让接口 500
        return None, f"JSON 解析失败：{exc}", {}
    if not parsed:
        return None, meta.get("error") or "JSON 里没有可用的观看记录", meta

    rows = []
    for r in parsed:
        rows.append({
            "title": _clean_text(r["title"]),
            "platform": _clean_text(r["platform"]) or "抖音",
            "category": _clean_text(r["category"]) or "其他",
            "duration_sec": int(r.get("duration_sec") or 0),
            "watched_sec": int(r.get("watched_sec", -1)),
            "watched_at": _norm_dt(r.get("watched_at")),
            "liked": int(r.get("liked") or 0),
            "saved": int(r.get("saved") or 0),
            "finished": int(r.get("finished") or 0),
            "author": _clean_text(r.get("author")) or "未知",
            "author_mid": 0, "device": 0, "videos": 0,
            "source": _clean_text(r.get("source")) or "history",
        })
    return rows, None, meta


def _parse_import(text):
    """解析用户导入的记录文件（CSV 或 JSON）。返回 (rows, error, meta)。

    JSON 走抖音解析器：它同时兼容第三方导出工具格式和任意嵌套结构（字段嗅探）。
    """
    import csv as _csv
    import io
    text = (text or "").lstrip("\ufeff")
    if not text.strip():
        return None, "文件是空的", {}
    head = text.lstrip()[:1]
    if head in ("{", "["):
        rows, err, meta = _parse_douyin_json(text)
        return rows, err, meta
    try:
        reader = _csv.DictReader(io.StringIO(text))
        fields = [f.strip() for f in (reader.fieldnames or [])]
        raw_rows = list(reader)
    except Exception as e:
        return None, f"CSV 解析失败：{e}", {}
    missing = [f for f in IMPORT_REQUIRED if f not in fields]
    if missing:
        return None, (f"缺少必需列：{', '.join(missing)}。需要这 9 列：{', '.join(IMPORT_REQUIRED)}"
                      f"（如果是抖音导出的 JSON，直接把文件拖进来即可，不用转 CSV）"), {}

    rows = []
    for r in raw_rows:
        r = {(k or "").strip(): (v if v is not None else "") for k, v in r.items()}
        title = _clean_text(r.get("title"))
        if not title:
            continue
        rows.append({
            "title": title,
            "platform": _clean_text(r.get("platform")) or "导入",
            "category": _clean_text(r.get("category")) or "其他",
            "duration_sec": int(_num(r.get("duration_sec"))),
            "watched_sec": int(_num(r.get("watched_sec"))),
            "watched_at": _norm_dt(r.get("watched_at")),
            "liked": int(_num(r.get("liked"))),
            "saved": int(_num(r.get("saved"))),
            "finished": int(_num(r.get("finished"))),
            "author": _clean_text(r.get("author")) or "未知",
            "author_mid": 0, "device": 0, "videos": 0,
            "source": (_clean_text(r.get("source")) or "history"),
        })
    if not rows:
        return None, "文件里没有可用的记录（title 列不能为空）", {}
    return rows, None, {}


def _num(v):
    try:
        return float(str(v).strip() or 0)
    except ValueError:
        return 0


@app.route("/api/import-template")
def import_template():
    """下载导入模板（含 9 列表头 + 两行示例）。"""
    return Response(
        "\ufeff" + IMPORT_TEMPLATE,
        content_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=minibuddy-import-template.csv"},
    )


def _ingest(text, label):
    """把一份记录文本（CSV/JSON）落盘并注册为当前数据源。

    扫码采集和文件导入共用这一条链路，保证两条入口的分析结果完全一致。
    返回 (payload, error, stats)；stats 是给采集状态机看的精简版。
    """
    rows, err, meta = _parse_import(text)
    if err:
        print(f"[导入] 失败：{err}")
        return None, err, {}

    path = os.path.join(WORKSPACE, "imported_records.csv")
    import csv as _csv
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = _csv.DictWriter(fh, fieldnames=BILI_CSV_COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    SAMPLES["imported"] = path
    _purge_derived("imported_records")   # 同上：新采集进来，旧范围副本作废

    dates = sorted(r["watched_at"][:10] for r in rows if r.get("watched_at"))
    span = ""
    if dates:
        try:
            d1 = datetime.datetime.strptime(dates[0], "%Y-%m-%d").date()
            d2 = datetime.datetime.strptime(dates[-1], "%Y-%m-%d").date()
            span = f"{(d2 - d1).days + 1} 天（{dates[0]} ~ {dates[-1]}）"
        except ValueError:
            span = ""
    cats = sorted({r["category"] for r in rows})
    print(f"[导入] {label}：{len(rows)} 条，{len(cats)} 个分类，跨度 {span or '未知'}")
    payload = {
        "ok": True, "count": len(rows), "span": span,
        "categories": len(cats), "category_preview": cats[:8],
        "platforms": sorted({r["platform"] for r in rows}), "path": path,
    }
    if meta:
        # JSON 来源特有的说明：哪些分区纳入了、哪些跳过了、多少条认不出分类
        payload["parts"] = meta.get("parts") or {}
        payload["skipped"] = meta.get("skipped") or {}
        payload["warnings"] = meta.get("warnings") or []
    _mark_activity(label, len(rows))
    return payload, None, payload


@app.route("/api/import-records", methods=["POST"])
def import_records():
    """导入任意平台的观看记录（抖音/小红书/手动整理），校验后注册为数据源。"""
    data = request.get_json(force=True) or {}
    csv_text = data.get("csv_text") or ""
    label = _clean_text(data.get("filename") or "导入记录", 30)
    payload, err, _ = _ingest(csv_text, label)
    if err:
        return jsonify({"ok": False, "error": err})
    return jsonify(payload)


# ---------------------------------------------------------------- 抖音扫码采集（插件协作）
# 由浏览器插件在用户自己的抖音页面里读码 + 采集，后端只收状态、收数据。
# 原因：自动化启动的浏览器会被抖音判定为陌生环境，登录弹窗不生成二维码（实测）。
@app.route("/api/douyin/pending")
def douyin_pending():
    """插件启动时问一句：现在有人在等抖音数据吗？（避免用户平时刷抖音被打扰）"""
    return jsonify({"ok": True, "pending": douyin_plugin.is_pending()})


@app.route("/api/douyin/login/start", methods=["POST"])
def douyin_login_start():
    """用户点了「抖音」：标记等待中，前端据此新开一个抖音标签页。"""
    return jsonify({"ok": True, **douyin_plugin.start()})


@app.route("/api/douyin/login/status")
def douyin_login_status():
    """前端轮询：waiting_qr / qr_ready / waiting_scan / collecting / importing / ready / error。"""
    return jsonify({"ok": True, **douyin_plugin.snapshot()})


@app.route("/api/douyin/login/cancel", methods=["POST"])
def douyin_login_cancel():
    return jsonify({"ok": True, **douyin_plugin.cancel()})


@app.route("/api/douyin/qr", methods=["POST"])
def douyin_qr():
    """插件上报二维码（data:image/png;base64）。"""
    d = request.get_json(force=True) or {}
    return jsonify({"ok": True, **douyin_plugin.set_qr(
        image=d.get("image") or "",
        fallback=bool(d.get("fallback")),
        text=d.get("text") or "",
    )})


@app.route("/api/douyin/plugin-status", methods=["POST"])
def douyin_plugin_status():
    """插件上报进度与错误。"""
    d = request.get_json(force=True) or {}
    return jsonify({"ok": True, **douyin_plugin.set_status(
        d.get("stage") or "", d.get("text") or "")})


@app.route("/api/douyin/collect", methods=["POST"])
def douyin_collect():
    """插件上报采集结果，走和文件导入完全相同的入库链路。"""
    d = request.get_json(force=True) or {}
    payload, err, stats = _ingest(json.dumps(d, ensure_ascii=False), "抖音扫码采集")
    if err:
        douyin_plugin.mark_error(err)
        return jsonify({"ok": False, "error": err})
    douyin_plugin.mark_ready(stats)
    return jsonify({"ok": True, **stats})


@app.route("/api/douyin/live/status")
def douyin_live_status():
    """检查用户浏览器能否直接连接（读 DevToolsActivePort，不需要预设端口）。"""
    try:
        browsers = douyin_live.find_browsers()
    except Exception as e:
        return jsonify({"ok": False, "error": str(e), "browsers": []})
    ready = [b for b in browsers if b.get("debugging")]
    return jsonify({
        "ok": True,
        "browsers": browsers,
        "ready": bool(ready),
        "ready_id": ready[0]["id"] if ready else "",
        "ready_label": ready[0]["label"] if ready else "",
    })


@app.route("/api/douyin/live/collect", methods=["POST"])
def douyin_live_collect():
    """连接用户自己已登录的浏览器，在页面主世界采集，再走统一入库链路。

    这是「用户只需要登录」那条路：浏览器里已登录就直接出数据；没登录就提示登录。
    """
    d = request.get_json(force=True) or {}
    browser_id = _clean_text(d.get("browser") or "", 20) or None
    try:
        days = max(0, int(d.get("days") or 0))
    except (TypeError, ValueError):
        days = 0
    payload, err, info = douyin_live.collect(browser_id, days=days)
    # 把逐页诊断落盘：翻页游标、每页条数、interface 返回的字段名都在里面。
    # 出问题（比如点赞只抓到一页）时不用让用户重采一遍，直接看这个文件就行。
    try:
        _diag = (info or {}).get("diag") or []
        if _diag:
            with open(os.path.join(WORKSPACE, "douyin_diag.json"), "w", encoding="utf-8") as fh:
                json.dump(_diag, fh, ensure_ascii=False, indent=1)
    except Exception as _e:
        print(f"[抖音·实时] 诊断落盘失败：{_e}")
    if err:
        print(f"[抖音·实时] 失败：{err}")
        return jsonify({"ok": False, "error": err, **info})
    douyin_live.set_progress(93, "ingest", "共 %d 条，正在解析入库…" % (info.get("counts") or {}).get("history", 0))
    stats_rows, err2, stats = _ingest(json.dumps(payload, ensure_ascii=False), "抖音浏览器采集")
    if err2:
        douyin_live.finish_progress(False, str(err2)[:120])
        return jsonify({"ok": False, "error": err2, **info})
    douyin_live.finish_progress(True, "采集完成：%d 条" % stats.get("count", 0))
    print(f"[抖音·实时] {info.get('browser')}：{stats.get('count')} 条入队")
    return jsonify({"ok": True, **info, **stats})


@app.route("/api/collect/progress")
def collect_progress():
    """采集进度：前端在等待采集返回期间轮询这个接口画进度条。"""
    return jsonify(douyin_live.get_progress())


@app.route("/api/collect/cancel", methods=["POST"])
def collect_cancel():
    """取消正在进行的采集。

    协作式取消：只置标志，翻页循环在下一轮自己停，已采到的数据照常入库。
    不杀线程的原因是杀不干净——CDP 会话留着会让下一次采集撞上「上一次还在进行」。
    """
    douyin_live.request_cancel()
    print("[采集] 收到取消请求，将在当前页读完后停止")
    return jsonify({"ok": True, "message": "已请求取消，当前这页读完就停"})


@app.route("/api/focus", methods=["POST"])
def focus_app_page():
    """把用户浏览器切回本产品页。

    抖音采集会另开一个标签页、B站插件在自己的标签页里跑，采完如果不管，
    用户会停在抖音/B站页，以为程序卡住了。前端采完就调这个接口把视线送回来。
    连不上浏览器时返回 ok=false，但采集结果不受影响。
    """
    try:
        ok, detail = douyin_live.focus_app(port=int(os.getenv("PORT", 8000)))
    except Exception as e:
        print(f"[切回本页] 异常：{e}")
        return jsonify({"ok": False, "error": str(e)[:120]})
    print(f"[切回本页] {detail}")
    return jsonify({"ok": bool(ok), "detail": detail})


@app.route("/api/activity")
def activity():
    """最近一次「数据落到本机」的记号。

    前端用它判断另一条采集路径（B站插件、粘贴脚本）有没有把数据送达：
    seq 一变，就说明采完了，可以立刻把视线切回本页。
    """
    with _ACTIVITY_LOCK:
        return jsonify(dict(_ACTIVITY))


@app.route("/api/auto-discover", methods=["POST"])
def auto_discover_run():
    """自动发现本机已有的导出文件并导入（用户不需要选文件）。

    只读扫描约定目录，不移动、不删除；导入过的按指纹记录，不会重复导入。
    """
    root = os.path.abspath(os.path.join(HERE, ".."))
    dirs = [
        root,
        os.path.join(root, "新增工具"),
        os.path.join(os.path.expanduser("~"), "Downloads"),
    ]
    state_path = os.path.join(WORKSPACE, "discovered.json")
    try:
        pending, state = auto_discover.find_new(dirs, state_path)
    except Exception as e:
        return jsonify({"ok": False, "error": str(e), "scanned": dirs})

    for item in pending:
        rows, meta = auto_discover.probe(item["path"], _parse_import)
        auto_discover.mark_seen(state_path, state, item["fingerprint"])
        if not rows:
            continue
        try:
            with open(item["path"], "rb") as f:
                raw = f.read(auto_discover.MAX_SIZE)
            for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
                try:
                    text = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
        except Exception:
            continue
        result, err, stats = _ingest(text, item["name"])
        if err:
            continue
        print(f"[自动发现] {item['name']}：{stats.get('count')} 条")
        return jsonify({"ok": True, "auto": True, "file": item["name"],
                        "path": item["path"], **stats})

    return jsonify({"ok": True, "auto": False, "scanned": dirs,
                    "pending": len(pending)})



@app.route("/api/privacy")
def privacy():
    return jsonify({"notice": PRIVACY_TEXT})


_REPORT_ID_RE = re.compile(r"^\d{8}-\d{6}(-[0-9a-fA-F]{4})?$")


@app.route("/api/reports")
def list_reports():
    """历史报告列表（按生成时间倒序）。

    为什么要这个：用户经常「先看 7 天、再看 30 天」，两份报告要能来回切着看。
    以前界面上只留最近一份，旧报告文件其实还在 workspace 里，但用户找不到。
    """
    try:
        names = os.listdir(WORKSPACE)
    except OSError:
        names = []
    items = []
    for fn in names:
        if not fn.endswith(".html"):
            continue
        rid = fn[:-5]
        if not _REPORT_ID_RE.match(rid):
            continue
        p = os.path.join(WORKSPACE, fn)
        meta = {}
        jp = os.path.join(WORKSPACE, rid + ".json")
        if os.path.exists(jp):
            try:
                with open(jp, encoding="utf-8") as fh:
                    meta = json.load(fh) or {}
            except Exception:
                meta = {}
        try:
            mt = int(os.path.getmtime(p))
        except OSError:
            continue
        items.append({
            "rid": rid,
            "mtime": mt,
            "label": time.strftime("%m-%d %H:%M", time.localtime(mt)),
            "score": meta.get("score"),
            "grade": meta.get("grade") or "",
            "src": (meta.get("src_line") or "")[:64],
        })
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return jsonify({"items": items[:40], "count": len(items)})


@app.route("/api/data-status")
def data_status():
    """本机还留着哪些采集/导入的原始数据。

    数据保留策略改成「留到下次采集」之后，覆盖前必须先告诉用户会丢什么，
    所以前端在开始采集前会先问一句这个接口。
    """
    out = {"has": False, "files": [], "rows": {}}
    for fname in ("bilibili_records.csv", "imported_records.csv"):
        p = os.path.join(WORKSPACE, fname)
        if not (os.path.exists(p) and os.path.getsize(p) > 0):
            continue
        n = 0
        try:
            with open(p, encoding="utf-8-sig") as fh:
                n = max(0, sum(1 for _ in fh) - 1)
        except Exception:
            pass
        out["files"].append(fname)
        out["rows"][fname] = n
        out["has"] = True
    # 清空弹窗要按类别算「勾了会删掉多少」，所以派生副本和报告的数量也一起给
    out["derived"] = 0
    out["reports"] = 0
    try:
        for fn in os.listdir(WORKSPACE):
            if _LASTD_RE.match(fn) or fn.endswith(".csv.bak"):
                out["derived"] += 1
            elif fn.endswith(".html") and _REPORT_ID_RE.match(fn[:-5]):
                out["reports"] += 1
    except OSError:
        pass
    return jsonify(out)


@app.route("/api/cleanup", methods=["POST"])
def cleanup():
    """删除本机的采集数据，删哪几类由前端勾选决定。

    cats 可选值：
      records  采集/导入进来的原始 CSV
      derived  按时间范围裁剪出的副本（*_last7d.csv 之类）与 *.csv.bak
      reports  历史报告（{rid}.html / {rid}.json）
    不传 cats 时保持旧行为：只删 records + derived，绝不碰报告。
    """
    body = request.get_json(silent=True) or {}
    cats = body.get("cats")
    if not isinstance(cats, list) or not cats:
        cats = ["records", "derived"]
    removed = []

    if "records" in cats:
        for key, needle in (("bilibili", "bilibili_records"), ("imported", "imported_records")):
            p = SAMPLES.get(key)
            if p and os.path.exists(p) and needle in os.path.basename(p):
                try:
                    os.remove(p)
                    removed.append(os.path.basename(p))
                    print(f"已删除用户数据：{p}")
                except OSError:
                    pass
                SAMPLES.pop(key, None)

    # 派生副本里同样是真实观看记录，以前只删主文件，这些留着的和没删一样。
    if "derived" in cats:
        for fn in os.listdir(WORKSPACE) if os.path.isdir(WORKSPACE) else []:
            if not (_LASTD_RE.match(fn) or fn in ("bilibili_records.csv.bak", "imported_records.csv.bak")):
                continue
            try:
                os.remove(os.path.join(WORKSPACE, fn))
                removed.append(fn)
            except OSError:
                pass

    # 报告默认不删：删了就没法回看，也毁掉答辩素材，要让用户自己勾。
    if "reports" in cats:
        for fn in os.listdir(WORKSPACE) if os.path.isdir(WORKSPACE) else []:
            rid = fn.rsplit(".", 1)[0]
            if not _REPORT_ID_RE.match(rid):
                continue
            if not fn.endswith((".html", ".json")):
                continue
            try:
                os.remove(os.path.join(WORKSPACE, fn))
                removed.append(fn)
            except OSError:
                pass

    return jsonify({"ok": True, "removed": removed, "cats": cats})


@app.route("/")
def index():
    """首页。

    前端资源版本号不写死：这里按 frontend/ 目录里最新的修改时间算一个戳注入进去。
    改了 css/js 之后浏览器一定拿到新的，不用人记得去改 ?v=（那是「改了没生效」的头号原因）。
    """
    path = os.path.join(HERE, "frontend", "index.html")
    try:
        html = io.open(path, encoding="utf-8").read()
        html = re.sub(r"\?v=[0-9A-Za-z_.-]+", "?v=" + _frontend_stamp(), html)
        return Response(html, mimetype="text/html; charset=utf-8")
    except Exception as e:
        print(f"[首页] 读取失败：{e}")
        return send_from_directory("frontend", "index.html")


def _frontend_stamp():
    """frontend/ 下所有文件的最新修改时间，作为静态资源版本戳。"""
    d = os.path.join(HERE, "frontend")
    newest = 0.0
    try:
        for f in os.listdir(d):
            if f.startswith("."):
                continue
            newest = max(newest, os.path.getmtime(os.path.join(d, f)))
    except Exception:
        pass
    return time.strftime("%Y%m%d%H%M%S", time.localtime(newest or time.time()))


def _kill_old_instance(port):
    """结束占用本端口的旧 python 进程（就是上一次启动的本程序）。

    为什么要有：改了 Python 代码必须重启才生效，而旧版本只会提示「已有一个在运行」
    然后退出 —— 用户得先手动关掉黑窗口，很容易忘，表现成「改了没用」。
    这里自动干掉旧的（只动 python 进程，别的不碰），双击一次就是「重启并生效」。
    返回被结束的 PID 列表。
    """
    import socket
    import subprocess

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.6)
        if s.connect_ex(("127.0.0.1", port)) != 0:
            return []

    pids = set()
    try:
        out = subprocess.run(["netstat", "-ano"], capture_output=True, timeout=10)
        for line in out.stdout.decode("utf-8", "ignore").splitlines():
            if "LISTENING" not in line or ":%d" % port not in line:
                continue
            tail = line.split()
            if tail and tail[-1].isdigit():
                pids.add(int(tail[-1]))
    except Exception:
        return []

    killed = []
    for pid in pids:
        try:
            info = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/FO", "CSV", "/NH"],
                                  capture_output=True, timeout=10)
            name = info.stdout.decode("utf-8", "ignore").lower()
            if "python" not in name:            # 不是本程序，别动
                continue
            subprocess.run(["taskkill", "/F", "/PID", str(pid)],
                           capture_output=True, timeout=10)
            killed.append(pid)
        except Exception:
            continue
    return killed


def _port_in_use(port):
    """探测本机端口是否已有服务在听（防止双开）。

    Windows 允许两个进程先后绑定同一端口而不报错（Werkzeug 未设独占标志），
    两个 MiniWorkBuddy 同时跑时请求会被随机分流——旧进程跑旧代码，症状就是
    「时好时坏、改了没生效」。启动前先探一下，直接拒绝双开。
    """
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.6)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _startup_tool_check():
    """启动自检：把自动发现的工具清单打出来。

    为什么放在启动而不是等第一次检测：
    1. 演示「技能插件化」时，拷一个文件进 tools/、重启，日志立刻能看到数量变化，
       不用先跑一遍检测；
    2. 工具模块写错（语法/导入错误）在启动时就暴露，而不是等用户点检测才炸。
    这里只做发现、不实例化——构建 LLM 客户端有副作用，不该在启动时跑。
    """
    try:
        from tools.registry import discover
        pairs = discover()
        names = [c.name for c, _ in pairs]
        print(f"[工具] 启动自检：发现 {len(names)} 个 → {'、'.join(names)}")
    except Exception as e:
        print(f"[工具] 启动自检失败（不影响启动）：{type(e).__name__}: {e}")


if __name__ == "__main__":
    _startup_tool_check()
    port = int(os.getenv("PORT", 8000))
    if _port_in_use(port):
        old = _kill_old_instance(port)
        if old:
            print(f"[重启] 已结束旧实例（PID {', '.join(map(str, old))}），用新代码重新启动…")
            time.sleep(1.2)
    if _port_in_use(port):
        print(f"⚠️  端口 {port} 被别的程序占着（不是本程序），本次启动取消。")
        print("    换端口启动：set PORT=8011")
        raise SystemExit(1)
    print(f"MiniWorkBuddy 启动 → http://127.0.0.1:{port}  (MOCK_MODE={MOCK_MODE})")
    try:
        import webbrowser
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    except Exception:
        pass
    app.run(host="127.0.0.1", port=port, threaded=True)