"""Viewsprouter 后端：Flask 路由层 + SSE 推送。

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
import shutil
import threading
import datetime
import tempfile

import requests
from dotenv import load_dotenv
from flask import Flask, request, jsonify, Response, send_from_directory

import runtime_paths as P      # 源码树 / exe 冻结包 双兼容的路径垫片
import cloud_team              # 团队测试台账（可选联网功能，默认关闭、失败静默）

HERE = P.HERE

# Windows 下隐藏子进程的控制台窗口。启动时会调 netstat/tasklist/taskkill
# 探测并结束旧实例，不加这个标志每个命令都会闪一个黑框，很影响观感；
# 它们又是同步阻塞的，弹框和「启动慢」其实是同一个原因。
# 非 Windows 平台 creationflags=0 会被忽略，安全。
_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

# 本进程起来的时间（epoch 秒）。/api/ping 会报出去：启动器据此判断
# 「已经在跑的这份是不是我刚刚起的」，以及要不要因为「改了代码」重启。
_BOOT_TS = time.time()


# ---------------------------------------------------------------------------
# 钥匙：只从「工程目录之外」的用户目录读取，绝不在工程里找 .env。
# 这样整个工程目录可以随便打包、随便传、随便 git add，都带不走密钥。
# 环境变量 DEEPSEEK_API_KEY 优先级更高（自己写测试/别人填自己的 key 用），
# load_dotenv(override=False) 保证它不会被文件覆盖。
# ---------------------------------------------------------------------------
def _key_file():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "Viewsprouter", "key.env")


KEY_FILE = _key_file()
PLACEHOLDER = ("sk-在此", "在此填入", "your-key", "yourkey", "***")

# ---------------------------------------------------------------------------
# 多服务商：底层本来就是 OpenAI 兼容 SDK，不必只认 DeepSeek。
# key 仍存 DEEPSEEK_API_KEY（旧钥匙文件不用改），另存 provider/base/model。
# 学校网关这类只需加一个预设；自定义填地址+模型名即可，不用动代码。
# ---------------------------------------------------------------------------
LLM_PROVIDERS = {
    "deepseek": {
        "label": "DeepSeek 官方",
        "base": "https://api.deepseek.com",
        # 2026-11-18 实测：这把官方 key 的 /models 返回 deepseek-flash 与
        # deepseek-v4-pro 两个新 ID（都带 reasoning_content，content 正常可用）；
        # 老的 deepseek-chat / deepseek-reasoner 也仍可调用。四个 ID 全部实测 200。
        # 顺序有含义：角色分工时主循环用 chat（非推理、快），
        # 侦察员用 flash、评审员用 v4-pro（详见 build_role_llm）。
        "models": ["deepseek-chat", "deepseek-flash", "deepseek-v4-pro", "deepseek-reasoner"],
        "model_labels": {
            "deepseek-chat": "DeepSeek Chat（快·主循环）",
            "deepseek-flash": "DeepSeek Flash（侦察员）",
            "deepseek-v4-pro": "DeepSeek V4 Pro（评审员）",
            "deepseek-reasoner": "DeepSeek Reasoner（推理）",
        },
        "default_model": "deepseek-chat",
        "apply_url": "https://platform.deepseek.com",
    },
    "bupt": {
        "label": "北邮 AI 网关（校内）",
        "base": "https://myai.bupt.edu.cn/llm-gw/v1",
        # ⚠️ 必须是 /chat/completions 认的「模型 ID」，不是 /models 展示名。
        # 网关按 ID 做权限校验：传 "DeepSeek V4 Flash" 会 403
        #   key not allowed to access model ... Tried to access DeepSeek V4 Flash
        # 实测 GET /models 里唯一 mode=chat 且当前 key 有权访问的是 deepseek-v4-flash。
        # bge-*/jina-* 是嵌入重排模型，不能对话，故不列。
        # 模型 ID → 界面友好名（下拉显示友好名，提交/存盘用 ID）。
        "models": ["deepseek-v4-flash"],
        "model_labels": {"deepseek-v4-flash": "DeepSeek V4 Flash（推荐）"},
        "default_model": "deepseek-v4-flash",
        "apply_url": "",
    },
}


def llm_provider():
    p = (os.getenv("LLM_PROVIDER") or "deepseek").strip().lower()
    return p if p in LLM_PROVIDERS or p == "custom" else "deepseek"


def llm_base_url():
    p = llm_provider()
    custom = (os.getenv("LLM_BASE_URL") or "").strip().rstrip("/")
    if custom:
        return custom
    if p == "deepseek":
        legacy = (os.getenv("DEEPSEEK_BASE_URL") or "").strip().rstrip("/")
        if legacy:
            return legacy
    return LLM_PROVIDERS.get(p, LLM_PROVIDERS["deepseek"])["base"] if p != "custom" else ""


# 旧钥匙文件里存过 /models 的展示名（如 "DeepSeek V4 Flash"），网关按 ID 鉴权会 403。
# 这里把已知展示名归一化成真实 ID，用户不必重新激活即可用旧钥匙文件跑通。
_MODEL_ALIAS = {
    "DeepSeek V4 Flash": "deepseek-v4-flash",
    "deepseek v4 flash": "deepseek-v4-flash",
    "Qwen3.8 27B": "qwen3.8-27b",
}


def _normalize_model(m, provider=None):
    m = (m or "").strip()
    return _MODEL_ALIAS.get(m, m)


def llm_model():
    m = _normalize_model(os.getenv("LLM_MODEL"), llm_provider())
    if m:
        return m
    p = llm_provider()
    if p == "deepseek":
        legacy = _normalize_model(os.getenv("DEEPSEEK_MODEL"), p)
        if legacy:
            return legacy
    return LLM_PROVIDERS.get(p, LLM_PROVIDERS["deepseek"])["default_model"] if p != "custom" else ""


def _load_key_file():
    """显式加载单一路径；不再用无参 load_dotenv()（那会从运行目录向上翻 .env）。"""
    try:
        if os.path.isfile(KEY_FILE):
            load_dotenv(KEY_FILE, override=False)
    except Exception:
        pass


def api_key():
    """返回可用的 key；空 / 占位符一律视为没有。绝不打印、绝不回显。"""
    k = (os.getenv("DEEPSEEK_API_KEY") or "").strip().strip('"\'')
    if not k or any(p in k for p in PLACEHOLDER):
        return ""
    return k


_LLM_PROBE = {"done": False, "ok": False, "err": ""}


def probe_llm(force=False):
    """真造一次客户端，确认 key / base_url / openai×httpx 版本都没问题。

    12-08 教训：原来 ai_ready() 只判断有没有 key，于是启动照样打印「AI 已就绪」，
    可一点发送 build_llm() 就抛 TypeError（openai 1.35 内部还传 proxies=，
    httpx 0.28 已删掉该参数），界面永远 0%。这叫假绿灯，比锁死更坑——
    用户以为在等模型，其实后台线程早就死了。

    这里只「构造」不发请求（断网也能过），结果缓存：
    不会每来一次 /api/ai-status 就付一次 openai 的 0.9 秒导入开销。
    改了 key / 服务商之后要 force=True 重测，否则读到的还是旧结论。
    """
    if _LLM_PROBE["done"] and not force:
        return _LLM_PROBE["ok"], _LLM_PROBE["err"]
    if MOCK_MODE:
        _LLM_PROBE.update(done=True, ok=True, err="")
        return True, ""
    if not api_key():
        _LLM_PROBE.update(done=True, ok=False, err="没有可用的大模型钥匙")
        return False, "没有可用的大模型钥匙"
    try:
        build_llm()
    except Exception as e:
        err = "%s: %s" % (type(e).__name__, str(e)[:120])
        print("[自检] 大模型客户端建不起来：%s" % err)
        _LLM_PROBE.update(done=True, ok=False, err=err)
        return False, err
    _LLM_PROBE.update(done=True, ok=True, err="")
    return True, ""


def ai_ready():
    """有没有可用的大模型——决定软件是「可用」还是「全锁死」。

    12-08 起不再只查钥匙：宁可启动多花 0.9 秒，也不给一个连客户端都
    建不出来的假「AI 已就绪」。
    """
    return probe_llm()[0]


_load_key_file()
sys.path.insert(0, HERE)

from agent.llm import LLM
from agent.executor import Executor
import douyin_import
import douyin_plugin
import douyin_live
import auto_discover
from agent.loop import run as loop_run
from agent.planner import plan
import chat_flow
import session_store
from tools.read_records import ReadRecords
from tools.compute_metrics import ComputeMetrics, _fold_categories
from tools.profile_psych import ProfilePsych
from tools.search_resources import SearchResources
from tools.make_chart import MakeChart
from tools.make_report import MakeReport
from tools.office import WriteDocument, CreateSummary
from tools.answer import AnswerUser, AskUser

SAMPLES = {}
# 工作区：采集/导入的 CSV、报告、历次档案。放 %LOCALAPPDATA%\\Viewsprouter\\workspace，
# 不再放 %TEMP%（会被清理工具删掉）。首次启动把旧 temp 目录的数据搬一次过来。
WORKSPACE = P.workspace_root()
_MIGRATED_FILES = P.migrate_legacy_workspace(WORKSPACE)
os.makedirs(WORKSPACE, exist_ok=True)


# ---------------------------------------------------------------------------
# 会话隔离（2026-11-19）
#
# 为什么要这一层：以前采集只落一个固定文件 bilibili_records.csv，SAMPLES 也是
# 全局 dict。于是「新对话」只是清掉聊天气泡，数据和报告还挂在那里——用户在新对
# 话里说一句，模型直接拿上一个对话采的数据出报告，看起来像「串台」。
#
# 现在：每条会话一个目录 workspace/sessions/<sid>/，采集与导入都写进自己的目录，
# 数据源表按 sid 分开。新对话 = 新 sid = 目录里没有 CSV = 必须重新采集。
#
# 兼容：sid 为 "default"（老接口、测试脚本、命令行直调）时仍走全局 SAMPLES 与
# WORKSPACE 根目录，行为与改造前完全一致，不会把既有测试和零星调用打坏。
# ---------------------------------------------------------------------------
_SID_STRIP = re.compile(r"[^0-9A-Za-z_\-]")
SAMPLE_BY_SID = {}          # session_id -> {key: path}；"default" 直接用上面的 SAMPLES
SESSION_DIRNAME = "sessions"


def _sid(session_id=None):
    """把前端传来的会话 id 收敛成能安全当目录名的形式。

    只留字母数字下划线连字符，既防路径穿越（../），也避免中文/空格在
    Windows 上引出的编码问题。空值一律回落到 "default"。
    """
    s = _SID_STRIP.sub("", str(session_id or ""))[:64]
    return s or "default"


def _cat_list(rows):
    """归并后的品类名列表（给导入/采集的提示文案用）。

    原始 category 列里混着大量话题标签（抖音采集的兜底策略），直接展示会变成
    「16型人格、185体育生、一只小土狗」这种莫名其妙的前 8 个。这里复用
    compute_metrics 的同一套归并规则，保证「提示里说的分类」和「报告里画的分类」一致。
    """
    try:
        dist = _fold_categories(list(rows or []), {}).get("category_dist") or {}
        if dist:
            return list(dist.keys())
    except Exception:
        pass
    return sorted({str(r.get("category") or "").strip() for r in (rows or [])} - {""})


def samples_for(session_id=None):
    """取某条会话的数据源表。"""
    sid = _sid(session_id)
    if sid == "default":
        return SAMPLES
    return SAMPLE_BY_SID.setdefault(sid, {})


def session_dir(session_id=None):
    """某条会话的私有目录（存放它的采集/导入 CSV）。"""
    d = os.path.join(WORKSPACE, SESSION_DIRNAME, _sid(session_id))
    os.makedirs(d, exist_ok=True)
    return d


def data_dir_for(session_id=None):
    """会话私有目录；default 会话落到 WORKSPACE 根，保持历史行为不变。"""
    return WORKSPACE if _sid(session_id) == "default" else session_dir(session_id)

# MOCK 只给本地 tests/ 与 self_check.py 用：必须同时满足
#   ① 源码树里有 .devmode 标记（该文件不进 git、不进发布包）
#   ② 显式设了 MOCK_MODE=true
# 发布包里没有 .devmode，所以别人就算设 MOCK_MODE=true 也绕不过「无钥匙全锁死」。
DEV_MARK = os.path.join(HERE, ".devmode")
MOCK_MODE = (os.path.isfile(DEV_MARK)
             and os.getenv("MOCK_MODE", "false").lower() == "true")


# 时间范围裁剪产生的副本：{源}_last{N}d.csv
_LASTD_RE = re.compile(r"^(?P<base>.+)_last\d+d\.csv$")


def _purge_derived(base, keep=None, folder=None):
    """删掉同一数据源下其它时间范围的裁剪副本。

    每换一个范围就多落一份 *_last{N}d.csv，内容几乎一样、而且同样是真实观看记录。
    不清理会越堆越多（7 天 / 30 天 / 90 天各一份），隐私上也说不清「到底删干净没有」。
    保留 keep（本次要用的那份），其余删掉。

    folder 指定在哪个目录里找：会话隔离后每个对话的 CSV 在自己的 sessions/<sid>/ 里，
    不传则仍按老的 WORKSPACE 根目录处理。
    """
    folder = folder or WORKSPACE
    removed = []
    keep_abs = os.path.abspath(keep) if keep else None
    try:
        names = os.listdir(folder)
    except OSError:
        return removed
    for fn in names:
        m = _LASTD_RE.match(fn)
        if not m or m.group("base") != base:
            continue
        p = os.path.join(folder, fn)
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
    # 裁剪副本跟着源文件走：会话隔离后源在 sessions/<sid>/ 里，
    # 副本落到根目录会让「这条会话的数据」散在两处，清理也清不干净。
    src_dir = os.path.dirname(os.path.abspath(src)) or WORKSPACE
    # 一条都没被排除 → 这次筛选等于没做：不落副本、不打扰用户，只留一行日志。
    # （否则界面上会出现「已按最近 7 天裁剪：1794 条 → 1794 条」这种自相矛盾的一句，
    #   用户只能理解为「程序在念废话」。）
    if len(kept) == len(rows):
        _purge_derived(base, folder=src_dir)   # 顺手清掉以前范围留下的副本
        print(f"[范围] 最近 {days} 天覆盖了全部 {len(rows)} 条，无需裁剪")
        return src, len(rows), len(rows), True, ""
    out = os.path.join(src_dir, f"{base}_last{days}d.csv")
    _purge_derived(base, keep=out, folder=src_dir)   # 只留这一次要用的那份
    try:
        fields = list(rows[0].keys())
        with open(out, "w", encoding="utf-8-sig", newline="") as f:
            w = _csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(kept)
    except Exception as e:
        return src, None, len(rows), None, f"裁剪结果写入失败，按全量处理（{e}）"
    note = f"已按最近 {days} 天筛选：{len(rows)} 条 → {len(kept)} 条"
    if no_time:
        note += f"（另有 {no_time} 条缺观看时间，未计入）"
    print(f"[范围] {note}")
    return out, len(kept), len(rows), True, note

# 「最近一次数据落到本机」的记号：B站插件/粘贴脚本在自己那一步把数据 POST 进来，
# 产品页看不到那个请求，只能靠这个计数器变化判断「采完了」，好立刻把视线切回来。
_ACTIVITY = {"seq": 0, "source": "", "count": 0, "ts": 0.0}
_ACTIVITY_LOCK = threading.Lock()

# 「关闭浏览器 → 后端退出」机制（2026-11-17 重做，治「刷新就断连」）：
#   老做法：pagehide→shutdown 设 3 秒定时炸弹，刷新靠新页面 alive 取消。
#   但 sendBeacon 是异步的，刷新时旧 shutdown 常晚于新 alive 到达 → 把取消覆盖 →
#   3 秒后服务真的退出 → 用户看到「刷新就连不上」。这是竞态，不是偶发。
#   新做法：alive 心跳（前端每 4 秒）持续续命，且每次请求带客户端时间戳 ts；
#   后端只接受「更新的 ts」，迟到的旧 shutdown（ts 更小）一律忽略。
#   另加心跳超时兜底（90 秒保护期后 30 秒无心跳才退出），防 sendBeacon 丢失。
_EXIT_STATE = {"deadline": 0.0, "last_ts": 0.0,
               "last_alive": time.time(), "started": time.time()}
_EXIT_LOCK = threading.Lock()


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
    """按 view_at 算「覆盖了多长时间」，向上取整到天，最少 1 天。

    这里算的是**首末两条记录之间的真实间隔**，不是「数了几个自然日」。
    以前用「日期相差 + 1」：选「近 1 天」只要跨过午夜就显示「2 天」，选 7 天显示 8 天，
    和用户自己选的范围自相矛盾，看起来就像筛选算错了。C++ 引擎里是同一口径。
    """
    ts = [int(r.get("view_at") or 0) for r in (records or []) if int(r.get("view_at") or 0) > 0]
    if not ts:
        return ""
    lo, hi = min(ts), max(ts)
    first, last = _fmt_ts(lo)[:10], _fmt_ts(hi)[:10]
    days = max(1, (hi - lo + 86399) // 86400)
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
            # 标记必须是 fav：C++ 引擎按 source != "fav" 判定「这是观看历史」，
            # 改成 favorite 会让收藏条目被算成历史（收藏率、深夜占比一起失真）
            "source": "fav",
        })
        if fb:
            seen.add(fb)
        if ft:
            seen.add(ft)
    return rows


def _write_bili_csv(rows, session_id=None):
    """写 B站记录 CSV 并注册为可用的数据源；空数据返回 None（不写空文件）。

    覆盖前先留一份 .bak：这个文件是「采一次覆盖一次」的，
    万一新采回来的数据不完整（风控只给了几条），旧数据不至于一次全丢。

    session_id：写到这条会话自己的目录里。同一台机器上不同对话各采各的，
    互不覆盖——这是「新对话必须重新采集」的落点。
    """
    import csv
    if not rows:
        return None
    folder = data_dir_for(session_id)
    path = os.path.join(folder, "bilibili_records.csv")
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
    samples_for(session_id)["bilibili"] = path
    _purge_derived("bilibili_records", folder=folder)   # 旧范围裁出来的副本对新数据没意义，删掉
    sav = sum(1 for r in rows if r.get("saved") == 1)
    cats = _cat_list(rows)
    auth = len({r.get("author") for r in rows})
    print(f"[B站] CSV {len(rows)} 行：收藏 {sav}、品类 {len(cats)}、作者 {auth}")
    return path


app = Flask(__name__, static_folder=P.FRONTEND, static_url_path="")


# ---------------------------------------------------------------------------
# 无钥匙全锁死：只要没有可用的 API key，所有干活接口一律拒绝。
# 前端的不可关闭弹窗只是「看得见的拒绝」，真正的锁在这里 ——
# 否则按 F12 删掉遮罩 DOM 就能绕过。静态资源与下面两个查询接口放行：
#   /api/ai-status  前端查状态（用来决定要不要显示弹窗）
#   /api/alive      心跳（不干活，放行以免控制台刷错误）
#   /api/activate-key 锁死弹窗里填 key 激活：先真实验证，通过才写钥匙文件
#   /api/open-key-folder 打开钥匙目录（锁死态也要能开，否则按钮调不到）
#   /api/reload-key   手动放好 key.env 后重读钥匙文件，读到就当场解锁
#   /api/key-info     「钥匙管理」面板的只读状态：脱敏 key / 来源 / 路径
#   /api/clear-key    面板里的「移除本机钥匙」（锁死态也要能撤销误填的 key）
# ---------------------------------------------------------------------------
_GATE_ALLOW = {
    "/api/ai-status", "/api/alive", "/api/activate-key", "/api/open-key-folder",
    "/api/reload-key", "/api/key-info", "/api/clear-key", "/api/llm-providers",
    "/api/build-info",
}


@app.before_request
def _lock_gate():
    if ai_ready() or MOCK_MODE:
        return None
    path = request.path or ""
    if not path.startswith("/api/") or path in _GATE_ALLOW:
        return None
    return jsonify({
        "ok": False, "locked": True,
        "message": "没有接入 API：需要本机钥匙文件才能使用，所有功能已锁定",
    }), 403


# 【接口级鉴权 11-26】可选启用：没设 VP_ADMIN_TOKEN 时完全不改变现有行为；
# 设置后，每个 /api/admin/* 都必须验签（不是靠前端藏按钮）。
# 独立模块实现，不碰队友原有的 admin 路由函数体。
@app.before_request
def _admin_gate():
    try:
        import admin_auth as _AA
    except ImportError:
        return None
    if not _AA.enabled():
        return None
    path = request.path or ""
    if not path.startswith("/api/admin/") or path == "/api/admin/auth/token":
        return None
    if _AA.verify(_AA.from_request(request)):
        return None
    return jsonify({"ok": False, "error": "管理员 token 缺失或已过期",
                    "auth_required": True}), 401


# 【操作审计 11-26】在鉴权之后统一记一条哈希链，不碰队友的路由函数体。
# 只记「动作类型 + 路径 + 时间 + 操作者」，不记请求体里的敏感内容。
@app.after_request
def _audit_admin(resp):
    path = request.path or ""
    if path.startswith("/api/admin/") and request.method == "POST":
        try:
            import audit_log as _AL
            _AL.record(WORKSPACE, request.endpoint or path,
                       detail=f"{request.method} {path}",
                       actor=_sid((request.get_json(silent=True) or {}).get("session_id")))
        except Exception:
            pass
    return resp


@app.route("/api/admin/audit/verify")
def admin_audit_verify():
    """校验审计哈希链完整性；返回 ok / count / broken_at。"""
    import audit_log as _AL
    return jsonify(dict(_AL.verify(WORKSPACE),
                        recent=_AL.recent(WORKSPACE, limit=20)))


@app.route("/api/admin/auth/token")
def admin_token():
    """拿一个 12 小时有效的 token（需先设 VP_ADMIN_TOKEN 并带它来换）。"""
    import admin_auth as _AA
    if not _AA.enabled():
        return jsonify({"ok": False, "error": "未启用管理员鉴权（未设 VP_ADMIN_TOKEN）"})
    # 换 token 时自己必须先证明知道口令
    if not _AA.verify(_AA.from_request(request)):
        return jsonify({"ok": False, "error": "口令不对"}), 401
    return jsonify({"ok": True, "token": _AA.issue(), "ttl": _AA.TTL})


@app.route("/api/ai-status")
def api_ai_status():
    """只回报有/无，绝不回显 key 的任何内容。"""
    ready = ai_ready() or MOCK_MODE
    return jsonify({
        "ai_ready": ready,
        "locked": not ready,
        "key_path_hint": r"%APPDATA%\Viewsprouter\key.env",
        "message": "" if ready else "没有检测到钥匙文件，请放入你自己的 API key 后重启软件",
    })


# ---------------------------------------------------------------------------
# 激活接口：锁死弹窗里填 key → 先真实验证 → 通过才写入钥匙文件并解锁。
# 安全设计：
#   1. 验证不通过，key 绝不落盘（留在内存里，请求结束就丢）
#   2. 验证走 DeepSeek 免费接口 GET /models（一次 GET，不产生对话计费）
#   3. 任何响应（成功/失败）都绝不回显 key 本体，只回报结论
#   4. 锁死态下本接口也在 _GATE_ALLOW 白名单里，否则弹窗根本调不到它
# ---------------------------------------------------------------------------
# 放宽：DeepSeek 官方 key 是 sk- + 32 位十六进制；学校/自定义网关的 token
# 可能更短或含 - _，只要 sk- 开头、后续 6 位以上就算形状合法，真伪交给远端验证。
_KEY_RE = re.compile(r"^sk-[A-Za-z0-9_-]{6,}$")


def _verify_key_remote(key, base=None, label=None, timeout=12, model=None):
    """拿 key 真实调一次服务商，返回 (ok, 用户可读的失败原因)。
    成功与否都不打印、不记录 key 本体。默认走当前配置的地址，也可显式传 base。
    label 由激活接口传入新选的服务商名（此时环境变量还没写入，不能用 llm_provider()）。

    两步验证：
      1) GET /models —— key 本身是否有效（所有服务商通用，便宜）；
      2) 若传了 model，再 POST /chat/completions 发一个 max_tokens=1 的极简对话 ——
         确认「这个模型真能对话」。学校网关这类按模型 ID 鉴权的服务商，
         key 有效但模型名写错/无权限时第 1 步会过、检测时才 403，
         加这一步把问题挡在激活阶段（几乎不耗 token）。"""
    base = (base or llm_base_url() or "https://api.deepseek.com").rstrip("/")
    if not base:
        return False, "需要先填写 API 地址（自定义服务商）"
    label = label or LLM_PROVIDERS.get(llm_provider(), {}).get("label", "服务商")
    try:
        resp = requests.get(
            base + "/models",
            headers={"Authorization": "Bearer " + key},
            timeout=timeout,
        )
    except requests.exceptions.Timeout:
        return False, "验证超时：连不上服务商（检查网络或地址后重试）"
    except requests.exceptions.RequestException as e:
        return False, "网络错误：无法连接验证服务（%s），请检查地址与本机网络" % (
            getattr(e, "__class__", type(e)).__name__)

    if resp.status_code in (401, 403):
        return False, f"key 无效：{label} 拒绝了这把钥匙（HTTP {resp.status_code}），请检查是否复制完整"
    if resp.status_code == 402:
        return False, f"账户额度不足（402）：{label} 要求先充值或有可用额度"
    if resp.status_code != 200:
        return False, f"验证失败：{label} 返回 HTTP {resp.status_code}"

    # 第 2 步：模型级验证。network/格式问题都算「验证未通过」，但给出可操作提示。
    if model:
        try:
            chat = requests.post(
                base + "/chat/completions",
                headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
                json={"model": model, "messages": [{"role": "user", "content": "hi"}],
                      "max_tokens": 1, "temperature": 0},
                timeout=timeout,
            )
        except requests.exceptions.RequestException:
            return False, "key 有效，但模型探测请求失败，请稍后重试或换一个模型"
        if chat.status_code in (400, 403, 404):
            try:
                emsg = (chat.json().get("error") or {}).get("message", "")
            except Exception:
                emsg = ""
            hint = ("：模型名不对或这把 key 无权访问该模型，请在「模型」下拉里换一个"
                    if chat.status_code == 403 else "：请检查模型名是否正确")
            return False, f"模型验证失败（HTTP {chat.status_code}）{hint}" + (f"｜{emsg[:120]}" if emsg else "")
        if chat.status_code == 402:
            return False, "账户额度不足（402）：请在服务商后台确认有可用额度"
        if chat.status_code not in (200, 201):
            return False, f"模型验证失败：{label} 返回 HTTP {chat.status_code}"
    return True, ""


@app.route("/api/activate-key", methods=["POST"])
def api_activate_key():
    """先验证再落盘：验证失败什么都不写，前端留在锁死页。"""
    # MOCK 模式下不需要激活（本来就全解锁），直接说明即可
    if MOCK_MODE:
        return jsonify({"ok": True, "verified": True,
                        "message": "当前是本地演示模式，无需激活"})

    data = request.get_json(silent=True) or {}
    key = (data.get("key") or "").strip().strip('"\'')
    provider = (data.get("provider") or "deepseek").strip().lower()
    base_in = (data.get("base_url") or "").strip().rstrip("/")
    model_in = (data.get("model") or "").strip()

    # 服务商白名单：预设或 custom（自定义必须自带地址和模型名）
    if provider not in LLM_PROVIDERS and provider != "custom":
        return jsonify({"ok": False, "verified": False,
                        "message": "未知的服务商，请重新选择"}), 400
    if provider == "custom":
        if not base_in.startswith(("http://", "https://")):
            return jsonify({"ok": False, "verified": False,
                            "message": "自定义服务商请填写完整 API 地址（以 http:// 或 https:// 开头）"}), 400
        if not model_in:
            return jsonify({"ok": False, "verified": False,
                            "message": "自定义服务商请填写模型名"}), 400
        base_final, model_final = base_in, model_in
    else:
        preset = LLM_PROVIDERS[provider]
        base_final = base_in or preset["base"]
        model_final = model_in or preset["default_model"]
        if not base_final.startswith(("http://", "https://")):
            return jsonify({"ok": False, "verified": False,
                            "message": "API 地址格式不对，请重新选择服务商"}), 400

    # 1) 格式预检：占位符 / 空值 / 形状不对的直接拒，不打扰远端
    if not key or any(p in key for p in PLACEHOLDER):
        return jsonify({"ok": False, "verified": False,
                        "message": "请先粘贴你的 API key（以 sk- 开头）"}), 400
    if not _KEY_RE.match(key):
        return jsonify({"ok": False, "verified": False,
                        "message": "格式不对：key 应为 sk- 开头、后面至少 6 位字母数字（- _ 也可），请检查是否复制完整"}), 400

    # 2) 真实验证：验 key + 验所选模型真能对话，失败不落盘
    #    model_final 归一化后再探，兼容用户从旧展示名下拉里选中的值。
    vlabel = (preset["label"] if provider in LLM_PROVIDERS else "自定义服务商")
    probe_model = _normalize_model(model_final, provider)
    ok, why = _verify_key_remote(key, base=base_final, label=vlabel, model=probe_model)
    if not ok:
        return jsonify({"ok": False, "verified": False, "message": why}), 400
    # 存盘/注入用归一化后的真实 ID，避免旧展示名再次写回钥匙文件
    model_final = probe_model

    # 3) 验证通过才写入钥匙文件（固定单一位置，与启动加载逻辑一致）
    #    key 仍存 DEEPSEEK_API_KEY，旧版钥匙文件不用改也能读。
    key_path = KEY_FILE
    try:
        os.makedirs(os.path.dirname(key_path), exist_ok=True)
        with open(key_path, "w", encoding="utf-8") as f:
            f.write('DEEPSEEK_API_KEY="%s"\n' % key)
            f.write('LLM_PROVIDER="%s"\n' % provider)
            f.write('LLM_BASE_URL="%s"\n' % base_final)
            f.write('LLM_MODEL="%s"\n' % model_final)
    except OSError as e:
        return jsonify({"ok": False, "verified": True,
                        "message": "key 验证通过，但本机写入钥匙文件失败（%s），请手动写入 %s"
                                   % (e.strerror or e, key_path)}), 500

    # 4) 当场生效：直接注入本进程环境变量，立刻解锁（不用重启软件）
    os.environ["DEEPSEEK_API_KEY"] = key
    os.environ["LLM_PROVIDER"] = provider
    os.environ["LLM_BASE_URL"] = base_final
    os.environ["LLM_MODEL"] = model_final
    ready = probe_llm(force=True)[0]
    return jsonify({"ok": True, "verified": True, "ai_ready": ready,
                    "message": "验证通过，已解锁" if ready else "验证通过但解锁失败，请重启软件"})


@app.route("/api/open-key-folder", methods=["POST"])
def api_open_key_folder():
    """在本机资源管理器里打开钥匙目录（%APPDATA%\\Viewsprouter）。
    目录不存在就先建好再打开，保证用户看到的是空目录而不是报错。
    浏览器从 http 页面打不开 file:// 链接，所以必须借后端 os.startfile。"""
    folder = os.path.dirname(KEY_FILE)
    try:
        os.makedirs(folder, exist_ok=True)
        if hasattr(os, "startfile"):        # Windows
            os.startfile(folder)
        else:                                # 非 Windows 兜底
            import subprocess
            subprocess.Popen(["xdg-open", folder])
        return jsonify({"ok": True, "path": folder,
                        "message": "已在资源管理器打开钥匙目录"})
    except OSError as e:
        return jsonify({"ok": False, "path": folder,
                        "message": "打开失败（%s），请手动前往：%s" % (e, folder)}), 500


@app.route("/api/reload-key", methods=["POST"])
def api_reload_key():
    """手动放好 key.env 后重读钥匙文件，读到有效 key 就当场解锁（不用重启）。
    只重读文件、不调远端——文件里的 key 是否真能用，由第一次真实调用见分晓；
    与 /api/activate-key 分工：那个是「新 key 先验证再落盘」，这个是「文件已在盘上，读进来」。"""
    # 先清掉本进程里上一轮读到的值：load_dotenv(override=False) 不会覆盖已存在的
    # 环境变量，不清的话「用户改了 key.env 内容再点重新检测」永远读不到新值。
    # 注意不能清用户在系统级设的 DEEPSEEK_API_KEY（那种本来就该优先）——
    # 但进程内无法区分来源，折衷：只在「文件存在」时清，环境变量优先场景不走文件。
    if os.path.isfile(KEY_FILE):
        for var in ("DEEPSEEK_API_KEY", "LLM_PROVIDER", "LLM_BASE_URL", "LLM_MODEL"):
            os.environ.pop(var, None)
    _load_key_file()
    ready, _why = probe_llm(force=True)
    ready = ready or MOCK_MODE
    if ready:
        msg = "检测到钥匙，已解锁"
    elif api_key():
        # 钥匙读到了，但客户端造不出来（版本冲突 / base_url 不合法等）——
        # 以前这里会报「钥匙内容无效」，把人带到错误的排查方向。
        msg = "钥匙读到了，但大模型客户端建不起来：%s" % _why
    elif os.path.isfile(KEY_FILE):
        msg = ("钥匙文件存在但内容无效：用记事本打开 key.env，"
               "确认 DEEPSEEK_API_KEY= 后面是 sk- 开头的真实 key（不能是占位文字）")
    else:
        msg = ("没检测到 key.env：请确认文件名是 key.env——"
               "注意别被记事本存成了 key.env.txt（在资源管理器打开「文件扩展名」显示检查）")
    return jsonify({"ok": True, "ai_ready": ready, "message": msg})


@app.route("/api/llm-providers")
def api_llm_providers():
    """给激活表单用：可选服务商 + 各自地址/模型/申请链接。锁死态可读。"""
    return jsonify({
        "ok": True,
        "providers": [
            {"id": pid, "label": p["label"], "base": p["base"],
             "models": p["models"], "default_model": p["default_model"],
             "model_labels": p.get("model_labels", {}),
             "apply_url": p.get("apply_url", "")}
            for pid, p in LLM_PROVIDERS.items()
        ],
        "custom_label": "自定义（OpenAI 兼容）",
    })


# ---------------------------------------------------------------------------
# 「钥匙管理」面板：在软件里查看 / 更换 key，不再让用户去翻资源管理器。
# 安全底线：任何接口都绝不回显完整 key，只给脱敏串与文件路径。
# ---------------------------------------------------------------------------
def _read_key_file_value():
    """读钥匙文件里 DEEPSEEK_API_KEY= 后面的值，只用于判断来源，绝不外发。"""
    if not os.path.isfile(KEY_FILE):
        return ""
    try:
        with open(KEY_FILE, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if s.startswith("DEEPSEEK_API_KEY") and "=" in s:
                    return s.split("=", 1)[1].strip().strip('"\'')
    except (OSError, UnicodeError):
        pass
    return ""


def _mask_key(k):
    """只留前缀 + 末 4 位，中间打点。前端永远拿不到完整钥匙。"""
    if not k:
        return ""
    if len(k) <= 10:
        return k[:3] + "•" * 4
    return k[:3] + "•" * min(18, len(k) - 7) + k[-4:]


@app.route("/api/key-info")
def api_key_info():
    """面板数据源：有没有、是哪把（脱敏）、从哪来、存在哪。锁死态也可用。"""
    k = api_key()
    file_exists = os.path.isfile(KEY_FILE)
    file_key = _read_key_file_value()
    if not k:
        source = "未配置"
    elif file_key and file_key == k:
        source = "本机钥匙文件"
    else:
        source = "系统环境变量"
    return jsonify({
        "ok": True,
        "has_key": bool(k),
        "masked": _mask_key(k),
        "source": source,
        "key_path": KEY_FILE,
        "key_path_hint": r"%APPDATA%\Viewsprouter\key.env",
        "file_exists": file_exists,
        "ai_ready": bool(ai_ready() or MOCK_MODE),
        "mock": bool(MOCK_MODE),
        "provider": llm_provider(),
        "provider_label": (LLM_PROVIDERS.get(llm_provider(), {}).get("label")
                           or ("自定义服务商" if llm_provider() == "custom" else "未知")),
        "base_url": llm_base_url(),
        "model": llm_model(),
        "role_models": dict(zip(
            ("detect", "chat", "aux", "scout", "reviewer"), role_models())),
    })


@app.route("/api/clear-key", methods=["POST"])
def api_clear_key():
    """移除本机钥匙 → 刷新后回到启动检查。用于换号 / 撤回误填的 key。"""
    removed = False
    try:
        if os.path.isfile(KEY_FILE):
            os.remove(KEY_FILE)
            removed = True
    except OSError as e:
        return jsonify({"ok": False, "message": "删除失败（%s），可手动删除：%s"
                        % (e.strerror or e, KEY_FILE)}), 500
    for var in ("DEEPSEEK_API_KEY", "LLM_PROVIDER", "LLM_BASE_URL", "LLM_MODEL"):
        os.environ.pop(var, None)
    return jsonify({
        "ok": True, "removed": removed,
        "ai_ready": bool(ai_ready() or MOCK_MODE),
        "message": ("已移除本机钥匙，刷新页面即可重新激活" if removed
                    else "本机没有钥匙文件，已清空进程内的钥匙"),
    })


class _TaskChannel:
    """一条任务的事件通道：SSE 推、轮询拉，两条路读同一份事件。

    为什么要有轮询：IE11 没有 EventSource，前端只能靠定时 GET 取事件。
    以前 tasks 里只放一个 queue.Queue，queue 被读一次就没了，轮询拿不到历史，
    所以这里额外留一份带序号的列表（_items），两种读法各取所需、互不干扰。
    """

    def __init__(self):
        self._q = queue.Queue()
        self._items = []          # [(event, payload), ...] 全量事件，供轮询回放
        self._lock = threading.Lock()
        self.ended = False
        self.created = time.time()

    def put(self, item):
        event = item[0] if isinstance(item, tuple) and item else ""
        with self._lock:
            self._items.append(item)
            if event in ("done", "failed"):
                self.ended = True
        self._q.put(item)

    def get(self, timeout=None):
        """给 SSE 用：行为和原来的 queue.Queue.get 一致，空队列抛 queue.Empty。"""
        return self._q.get(timeout=timeout)

    def since(self, idx):
        """给轮询用：返回 [(序号, 事件名, 数据), ...]，序号是全局稳定的。"""
        with self._lock:
            total = len(self._items)
            start = max(0, min(idx, total))
            return [(i, self._items[i][0], self._items[i][1])
                    for i in range(start, total)]

    @property
    def size(self):
        with self._lock:
            return len(self._items)


def _sweep_tasks(max_age=3 * 3600):
    """清掉太老的通道，别让这个 dict 一直涨（一轮任务留 3 小时够前端回看）。"""
    now = time.time()
    for tid, ch in list(tasks.items()):
        if now - getattr(ch, "created", now) > max_age:
            tasks.pop(tid, None)


tasks = {}  # task_id -> _TaskChannel（事件队列 + 可轮询的事件列表）
chat_contexts = {}  # report_id -> {metrics, psych, resources, plan, identity}
LAST_RUN = {"task": "", "summary": ""}  # 跨轮记忆：上一轮任务与结果摘要（多轮上下文）
# 会话隔离：上一轮摘要也得分开放。以前只有一份全局的，新对话第一句就把上一条
# 对话的「上一轮任务…」塞进提示词，模型据此接着聊 —— 这是"串台"的另一半来源。
LAST_RUN_BY_SID = {}     # session_id -> {"task": ..., "summary": ...}


def last_run_for(session_id=None):
    """取某条会话的「上一轮」摘要。

    default 会话继续用全局 LAST_RUN：老接口、测试脚本、命令行直调行为不变，
    也能接上 session.json 里恢复的那条记忆。
    """
    sid = _sid(session_id)
    if sid == "default":
        return LAST_RUN
    return LAST_RUN_BY_SID.setdefault(sid, {"task": "", "summary": ""})
# 跨会话记忆：启动时把上次落盘的报告上下文 / 上一轮任务摘要恢复回来，
# 进程重启后用户还能接着问「上次那份报告」。文件损坏时 load() 自己回退成空记忆。
_SESSION_BOOT = session_store.load()
chat_contexts.update(_SESSION_BOOT.get("contexts") or {})
LAST_RUN.update(_SESSION_BOOT.get("last_run") or {})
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

    会话隔离后要按会话恢复：根目录那份属于 default，sessions/<sid>/ 里各归各的。
    前端 localStorage 里记着当前 sid，刷新后接回的是同一条对话的数据；
    换了对话（新 sid）就找不到文件，正好逼出一次重新采集。
    """
    def _take(folder, table, label):
        for key, fname in (("imported", "imported_records.csv"),
                           ("bilibili", "bilibili_records.csv")):
            p = os.path.join(folder, fname)
            if os.path.exists(p) and os.path.getsize(p) > 0:
                table[key] = p
                print(f"[数据源] 已恢复{label}{key}：{p}")

    _take(WORKSPACE, SAMPLES, "")
    root = os.path.join(WORKSPACE, SESSION_DIRNAME)
    try:
        sids = [d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))]
    except OSError:
        sids = []
    for sid in sids:
        _take(os.path.join(root, sid), SAMPLE_BY_SID.setdefault(_sid(sid), {}), f"会话 {sid} 的")


_restore_last_samples()


def _register_demo_samples_for_tests():
    """仅本地 MOCK 测试时注册两份对比样例。

    测试脚本会直接 POST {"sample": "cocoon"/"balanced"}，而产品运行时的
    SAMPLES 只由「用户主动采集/导入」填入 —— 两者不能混为一谈。
    只在 MOCK_MODE（且需 .devmode 标记）下注册，产品运行、发布包里一律不注册，
    所以不会出现「没采集就能拿旧数据出报告」。
    """
    if not MOCK_MODE:
        return
    root = os.path.dirname(HERE)
    for key, fname in (("cocoon", "demo_cocoon.csv"), ("balanced", "demo_balanced.csv")):
        p = os.path.join(root, "samples", fname)
        if os.path.isfile(p):
            SAMPLES[key] = p


_register_demo_samples_for_tests()

PRIVACY_TEXT = (
    "Viewsprouter 隐私声明：\n"
    "1. 仅分析你本人的信息摄入习惯，不收集/存储/传播他人数据。\n"
    "2. 数据仅在本地分析，检测完成后自动删除，不上传第三方。\n"
    "3. 推荐浏览器插件方式（数据本地处理），Cookie 方式风险自担。\n"
    "4. 不保存登录凭证，分析完毕即丢弃。\n"
    "5. 你有权随时停止使用并要求删除数据。"
)


def build_llm(model=None):
    """造一个 LLM 实例。model 覆盖时用于「同一把 key、不同角色用不同模型」。

    只有本地开发测试（.devmode + MOCK_MODE=true）才允许 mock。
    产品运行时没有钥匙就绝不能返回 mock —— 否则「没 AI 干不了活」形同虚设。
    """
    if MOCK_MODE:
        return LLM(mock=True)
    key = api_key()
    if not key:
        raise RuntimeError("未接入 API：没有可用的大模型钥匙")
    return LLM(
        mock=False,
        api_key=key,
        base_url=llm_base_url() or None,
        model=model or llm_model() or "deepseek-chat",
    )


# ---------------------------------------------------------------------------
# 多模型协作：一把 key，多个角色各用各的模型。
# 实测（2026-11-18）DeepSeek 官方 key 可用 ID：
#   deepseek-chat（非推理，快） / deepseek-flash / deepseek-v4-pro / deepseek-reasoner
# 分工理由：
#   主循环 = 用户选的模型（默认 chat）—— 最多 10 步，推理模型会又慢又贵；
#   侦察员 = flash —— 只调一次，需要判断方向，推理模型正好；
#   评审员 = v4-pro —— 只调一次，用更强的模型交叉检查，避免「自己查自己」。
# 环境变量 ROLE_SCOUT_MODEL / ROLE_REVIEWER_MODEL 可改；设成空则退回主模型。
# 任一角色模型建不出来（比如老 key 没权限）就 fallback 主模型，绝不拖挂检测。
# ---------------------------------------------------------------------------
ROLE_SCOUT_MODEL = (os.getenv("ROLE_SCOUT_MODEL") or "deepseek-flash").strip()
ROLE_REVIEWER_MODEL = (os.getenv("ROLE_REVIEWER_MODEL") or "deepseek-v4-pro").strip()
# 【2026-12-02 超时根因】主循环用 v4-pro 做决策/回答（聪明），但 search_resources
# 等工具内部还要连着调 4~6 次排序/热点/方案，v4-pro 长提示词会 40s 超时。
# 这些「工具内部二次加工」统一走 flash（实测 0.7s），不再拖挂整条流水线。
AUX_LLM_MODEL = (os.getenv("AUX_LLM_MODEL") or "deepseek-flash").strip()
# 主循环分两种：检测/出报告走快而稳的 chat（最多 10 步工具调用，用推理模型会超时），
# 纯聊天/报告追问走 v4-pro（回答更聪明，但只调一两次）。这样「检测不出来」和
# 「答案不够聪明」不会互相拖累。可用环境变量覆盖。
DETECT_LLM_MODEL = (os.getenv("DETECT_LLM_MODEL") or "deepseek-chat").strip()
CHAT_LLM_MODEL = (os.getenv("CHAT_LLM_MODEL") or "deepseek-v4-pro").strip()


def role_models():
    """按当前服务商解析各角色模型（检测 / 对话 / 辅助 / 侦察 / 评审）。

    第三方网关（北邮 myai.bupt.edu.cn 等）的 key 通常有模型白名单：实测该校 key
    只允许 deepseek-v4-flash、qwen3.8-27b 等，代码却去调 deepseek-chat → 403
    key_model_access_denied。这类服务商一律使用用户激活时选定的模型，
    五个角色共用，避免任何跨模型调用；只有官方 DeepSeek 才启用上面的分流。
    """
    configured = (llm_model() or "").strip() or "deepseek-chat"
    base = (llm_base_url() or "").lower()
    if "api.deepseek.com" not in base:
        # 北邮网关的 deepseek-v4-flash 是推理模型：实测主循环 10 分钟才到第 3 步，
        # 做辅助模型时单次画像/资源排序又要 100~240s，整条流水线拖到超时。
        # qwen3.8-27b 同在 key 白名单、非推理、工具调用已实测可用，
        # 这类网关五个角色统一用它，白名单外的模型一律不碰（避免 403）。
        stable = "qwen3.8-27b" if configured in ("deepseek-v4-flash", "qwen3.8-27b") else configured
        return stable, stable, stable, stable, stable
    return (
        (os.getenv("DETECT_LLM_MODEL") or "deepseek-chat").strip() or configured,
        (os.getenv("CHAT_LLM_MODEL") or "deepseek-v4-pro").strip() or configured,
        (os.getenv("AUX_LLM_MODEL") or "deepseek-flash").strip() or configured,
        (os.getenv("ROLE_SCOUT_MODEL") or "deepseek-flash").strip() or configured,
        (os.getenv("ROLE_REVIEWER_MODEL") or "deepseek-v4-pro").strip() or configured,
    )


def build_role_llm(role_model, fallback):
    if not role_model or role_model == (fallback.model if fallback else None):
        return fallback
    try:
        return build_llm(model=role_model)
    except Exception as e:
        print(f"[多模型] {role_model} 初始化失败，角色退回主模型：{type(e).__name__}: {e}")
        return fallback


# ---------------------------------------------------------------------------
# Skill 插件库：开关状态 + 清单 + 核心技能锁定
# ---------------------------------------------------------------------------
# 核心链路工具锁死不允许关——关掉一个，整条检测流水线就断在半路，用户只会看到
# 「检测失败」却想不起来是自己刚关掉的。可选能力（导出 / 雷达图 / 每日一破等）随便切。
CORE_SKILLS = {
    "read_records", "compute_metrics", "profile_psych",
    "search_resources", "make_report",
}

# 开关状态写用户目录，不随包外发（和 key / 打卡记录同一原则）。
def _skill_state_path():
    d = getattr(P, "USER_DIR", "") or WORKSPACE
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass
    return os.path.join(d, "skills_state.json")


def _skill_state():
    try:
        with open(_skill_state_path(), encoding="utf-8") as f:
            d = json.load(f) or {}
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save_skill_state(d):
    try:
        with open(_skill_state_path(), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"[技能] 状态写入失败：{type(e).__name__}: {e}")
        return False


def _skills_catalog():
    """Skill 面板清单：一次自动发现，附上核心/开关/来源标记。

    直接读 Tool 子类属性，不实例化——实例化要建 LLM 客户端，有副作用且慢。
    冻结态的外部插件（用户插件目录里的 .py）同样会被 discover() 扫到，
    所以现场新丢一个插件、点「重新扫描」，这里立刻能列出它。
    """
    from tools.registry import discover, plugin_dirs
    pairs = discover()
    disabled = set(str(x) for x in (_skill_state().get("disabled") or []) if str(x))
    items = []
    for cls, module in pairs:
        name = getattr(cls, "name", "") or ""
        if not name:
            continue
        params = getattr(cls, "parameters", {}) or {}
        items.append({
            "name": name,
            "display_name": getattr(cls, "display_name", "") or name,
            "category": getattr(cls, "category", "") or "其他",
            "description": getattr(cls, "description", "") or "",
            "parameters": sorted(params.keys()) if isinstance(params, dict) else [],
            "core": name in CORE_SKILLS,
            "enabled": name not in disabled or name in CORE_SKILLS,
            "external": "@" in str(module),
            "source": str(module),
        })
    # 分类顺序固定，方便前端分组；同名只留第一个（registry 已保证，这里再兜底）
    items.sort(key=lambda x: (("数据", "分析", "生成", "交互", "其他").index(x["category"])
                              if x["category"] in ("数据", "分析", "生成", "交互", "其他") else 9,
                              x["name"]))
    dirs = [d for d in plugin_dirs() if d]
    primary = next((d for d in dirs if os.path.isdir(d)), (dirs[0] if dirs else ""))
    return items, primary


@app.route("/api/skills")
def api_skills():
    """Skill 插件库面板的数据源：清单 + 插件目录 + 核心名单。锁死态也可看。"""
    try:
        items, plugin_dir = _skills_catalog()
        return jsonify({"ok": True, "items": items, "count": len(items),
                        "plugin_dir": plugin_dir, "core": sorted(CORE_SKILLS)})
    except Exception as e:
        print(f"[技能] 清单读取失败：{type(e).__name__}: {e}")
        return jsonify({"ok": False, "items": [], "count": 0, "plugin_dir": "",
                        "error": str(e)[:160]})


@app.route("/api/skills/toggle", methods=["POST"])
def api_skill_toggle():
    """开/关一个技能。核心技能拒绝关闭——否则检测流水线会半路断掉。"""
    data = request.get_json(force=True) or {}
    name = str(data.get("name") or "").strip()
    enable = bool(data.get("enabled"))
    if not name:
        return jsonify({"ok": False, "error": "缺少技能名"}), 400
    st = _skill_state()
    disabled = [str(x) for x in (st.get("disabled") or []) if str(x)]
    if name in CORE_SKILLS and not enable:
        return jsonify({"ok": False, "error": "这是核心技能，不能关闭（否则检测流程会中断）"})
    if enable:
        disabled = [x for x in disabled if x != name]
    elif name not in disabled:
        disabled.append(name)
    st["disabled"] = disabled
    if not _save_skill_state(st):
        return jsonify({"ok": False, "error": "开关状态写入失败"})
    return jsonify({"ok": True, "name": name, "enabled": enable,
                    "note": "下次对话生效"})


@app.route("/api/skills/rescan", methods=["POST"])
def api_skill_rescan():
    """重新扫描插件目录：现场新丢进去的 .py 立刻出现在面板里。"""
    items, plugin_dir = _skills_catalog()
    print(f"[技能] 重新扫描：{len(items)} 个，插件目录 {plugin_dir}")
    return jsonify({"ok": True, "items": items, "count": len(items),
                    "plugin_dir": plugin_dir, "core": sorted(CORE_SKILLS)})


@app.route("/api/skills/try", methods=["POST"])
def api_skill_try():
    """试一下：单独跑一次某个技能，不进主对话流水线。

    只装配被点名的那一个工具（用真实依赖），返回它的 summary/data。
    核心工具里 make_report 需要一堆上游参数，单独试没有意义——拦掉并说清楚。
    """
    data = request.get_json(force=True) or {}
    name = str(data.get("name") or "").strip()
    args = data.get("args") or {}
    if not isinstance(args, dict):
        return jsonify({"ok": False, "error": "参数格式不对"}), 400
    if not name:
        return jsonify({"ok": False, "error": "缺少技能名"}), 400
    if name in ("make_report",):
        return jsonify({"ok": False,
                        "summary": "检测报告需要整条流水线的数据，请在对话里说「出一份报告」来试。"})
    items, _ = _skills_catalog()
    if not any(x["name"] == name for x in items):
        return jsonify({"ok": False, "summary": f"找不到技能 {name}"})
    try:
        from tools.registry import discover
        from tools.base import Tool
        cls = next((c for c, _ in discover()
                    if getattr(c, "name", "") == name), None)
        if cls is None:
            return jsonify({"ok": False, "summary": "技能加载失败"})
        # 【2026-12-05 修复】把真实依赖都备齐，避免采集类技能「试一下」必然报
        # collector 未注入、读记录类拿不到数据路径。默认路径取最近一次样本，
        # 采集回调用与界面按钮完全相同的代码路径（只是试跑不写会话上下文）。
        box = {"tools": {}}
        deps = {
            "llm": build_llm(),
            "workspace": WORKSPACE,
            "default_path": _chat_data_path({}),
            "collector": _make_agent_collector(box, session_id=None),
            "douyin_collector": _make_agent_douyin_collector(box, session_id=None),
        }
        need = tuple(getattr(cls, "needs", ()) or ())
        # 缺依赖的技能给一句人话说明，而不是抛 AttributeError
        missing = [k for k in need if k not in deps]
        if missing:
            return jsonify({"ok": False,
                            "summary": "这个技能缺少运行条件：" + "、".join(missing)
                                       + "，请在完整检测流程里使用。"})
        inst = cls(**{k: deps[k] for k in need})
        result = inst.run(**args)
        if not isinstance(result, dict):
            result = {"ok": True, "summary": str(result), "data": {}}
        return jsonify(result)
    except Exception as e:
        print(f"[技能] 试跑 {name} 失败：{type(e).__name__}: {e}")
        return jsonify({"ok": False, "summary": f"试跑失败：{type(e).__name__}: {e}"})


def _rebind_data_path(tools, path):
    """采集成功后，把所有「读数据」工具的 default_path 换成新文件。

    没有这一步会出现这种怪事：模型先调 collect_bilibili 采到 600 条，
    紧接着调 read_records 时却因为兜底路径还是任务开始时的空值/旧值而失败。
    """
    if not path:
        return
    n = 0
    for t in (tools or {}).values():
        if hasattr(t, "default_path"):
            t.default_path = path
            n += 1
    if n:
        print(f"[采集] 已把 {n} 个工具的默认数据路径切到 {path}")


def _bili_collect_raw(days=0, browser_id=None, mod=None):
    """B站采集的三条路：内置浏览器 → 用户自己的浏览器(CDP) → IE 登录态直连。

    为什么要内置浏览器优先：只有 IE 的机器上，IE11 打开 B站 同样是白屏/降级页，
    「在 IE 里登录」只能让接口直连拿到 SESSDATA，用户根本没法在 IE 里完成扫码。
    真正能完成「扫码登录 → 采到数据」闭环的，只有随包携带的那个 Chromium。
    它登录一次就一直有效（登录态存在自己的 profile 里），所以先问它。

    返回 (rows, err, info)，与 bili_live.collect 同签名，调用方不用关心走的是哪条路。
    """
    import douyin_live as dl

    days_i = 0
    try:
        days_i = int(days or 0)
    except (TypeError, ValueError):
        days_i = 0

    if mod is None:
        import bili_live as mod

    # 标记平台：前端失败时要靠这个决定出口文案（B站 给「登录 / 重试」）
    try:
        dl.set_platform("bilibili")
    except Exception:
        pass

    has_chromium = False
    try:
        has_chromium = bool(dl.find_browsers())
    except Exception:
        pass

    ok, why = _browser_probe()
    rows, err, info = None, "", {}
    builtin_fail = None          # (err, info)：内置浏览器给出的结论，优先级最高

    # ① 内置浏览器优先（只有 IE 的机器上，这是唯一能扫码登录的地方）
    try:
        import portable_browser
        if portable_browser.bundled():
            # 第一次要解压（约 80MB → 200MB，10–30 秒），先把进度条说清楚
            if not portable_browser.installed():
                dl.set_progress(2, "connect", "正在准备内置浏览器（首次约需十几秒）…")
            b_ok, b_msg = portable_browser.ensure_running("https://www.bilibili.com/")
            print(f"[Agent·B站] 内置浏览器：{b_msg}")
            if b_ok:
                dl.set_progress(3, "connect", "正在用内置浏览器读取…")
                try:
                    rows, err, info = mod.collect("builtin", days=days_i)
                except Exception as e:
                    print(f"[Agent·B站] 内置浏览器采集异常：{e}")
                    rows, err, info = None, f"采集异常：{e}", {}
                if rows is None:
                    builtin_fail = (err, dict(info or {}))
    except Exception as e:
        print(f"[Agent·B站] 内置浏览器不可用：{e}")

    # ② 用户自己装着的 Edge/Chrome（并且已经勾了「允许远程调试」）
    #    内置浏览器已经给过结论就不再试：那是平台级的结论（没登录/风控），
    #    换一个浏览器也只会回同一句，白等几十秒还多一句让人困惑的报错。
    cdp_err = ""
    if rows is None and ok and builtin_fail is None:
        dl.set_progress(3, "connect", "正在连接浏览器…")
        try:
            rows, err, info = mod.collect(browser_id, days=days_i)
            if rows is None:
                cdp_err = err
        except Exception as e:
            print(f"[Agent·B站] CDP 路径异常：{e}")
            rows, err, info = None, f"采集异常：{e}", {}
            cdp_err = err
    elif rows is None and builtin_fail is None:
        print(f"[Agent·B站] CDP 不可用（{why}）")

    if rows is None and builtin_fail is not None:
        # 内置浏览器已经给过结论（没登录 / 风控 / 其它）：以它为准，
        # 别再用「IE 没登录」把更贴近本机的事实盖掉。
        b_err, b_info = builtin_fail
        out = dict(b_info)
        out["via"] = "builtin"
        out.setdefault("login_url", "https://passport.bilibili.com/login")
        if cdp_err:
            out["cdp_error"] = cdp_err
        return None, b_err or "内置浏览器没能读到数据", out

    # ③ IE 登录态直连：完全不碰浏览器自动化，只有 IE 的机器照样能采
    if rows is None:
        try:
            import bili_api
            import ie_cookie
            print(f"[Agent·B站] {ie_cookie.describe()}")
            dl.set_progress(5, "connect", "正在从 IE 读取 B站 登录态…")
            _r2, _e2, _i2 = bili_api.collect(days=days_i)
        except Exception as e:
            print(f"[Agent·B站] IE 直连异常：{e}")
            _r2, _e2, _i2 = None, f"读取 IE 登录态失败：{e}", {}
        if _r2 is not None:
            rows, err, info = _r2, "", _i2
        elif ok and err:
            # CDP 真跑过、并且给了明确失败原因（没登录 / 没数据 / 被风控）。
            # IE 只是兜底，兜底也失败时不该用它把更准确的诊断盖掉。
            pass
        elif not rows:
            if has_chromium and not ok:
                err = ("浏览器在，但还没开远程调试：在 Edge 地址栏打开 "
                       "edge://inspect/#remote-debugging，勾上「允许远程调试」，再点一次采集")
                info = {"need_debug": True, "reason": why}
            else:
                err = _e2 or err
                info = dict(_i2 or {})
                info.setdefault("login_url", "https://passport.bilibili.com/login")
                info.setdefault("via", "ie_cookie")
    return rows, err, info


def _make_agent_collector(box, session_id=None):
    """给 collect_bilibili 工具用的采集入口（真正的活在 app.py 里）。

    box 是可变的 {"tools": {...}}：工具装配完成后再 bind，采集成功时回灌路径。
    采集本身复用界面按钮那条完全相同的代码路径（bili_live → 归一化 → 落盘 → 入库），
    所以「Agent 采的」和「用户点按钮采的」是同一份数据、同一个进度条、同一套报错文案。

    session_id 决定这份数据归哪个对话：写进它自己的目录，不覆盖别的对话。
    """
    def collect(days=0):
        import importlib
        import bili_live
        try:
            bili_live = importlib.reload(bili_live)
        except Exception as _e:
            print(f"[Agent·采集] 重载采集模块失败（继续用已加载版本）：{_e}")

        rows, err, info = _bili_collect_raw(days, mod=bili_live)

        if rows is None and err:
            print(f"[Agent·采集] 失败：{err}")
            douyin_live.finish_progress(False, err)
            payload = {"ok": False, "error": err}
            payload.update(info or {})
            return payload

        csv_rows = _bili_rows(rows, [])
        if not csv_rows:
            douyin_live.finish_progress(False, "0 条")
            return {"ok": False, "error": "没采到记录（这个时间范围内可能没有观看历史）",
                    **(info or {})}

        path = _write_bili_csv(csv_rows, session_id)
        span = _span_text(rows)
        douyin_live.set_progress(100, "done", f"B站采集完成：{len(csv_rows)} 条")
        douyin_live.finish_progress(True, f"B站采集完成：{len(csv_rows)} 条")
        _mark_activity("B站直采（Agent）", len(csv_rows))
        _rebind_data_path(box.get("tools") or {}, path)
        print(f"[Agent·采集] 入库 {len(csv_rows)} 条，跨度 {span}")
        return {
            "ok": True,
            "count": len(csv_rows),
            "history_count": len(rows),
            "span": span,
            "path": path,
            "username": (info or {}).get("uname", ""),
            "days": (info or {}).get("days", days),
        }
    return collect


def _douyin_collect_raw(days=0, browser_id=None):
    """抖音采集的两条路：CDP 驱动浏览器 → 读 IE 登录态直连接口。

    和 B站 的 _make_agent_collector 一个套路，理由也一样：本机没有可被 CDP 驱动的
    浏览器（只有 IE）时，「采不到」不是事实，只是「登录态拿不到」——而 IE 里登录过
    抖音之后，sessionid 就躺在 IE 的 cookie 库里，读出来直连接口即可。

    返回 (payload, err, info)，与 douyin_live.collect 同签名，调用方不用关心走的是哪条路。
    """
    import douyin_live as dl

    days_i = 0
    try:
        days_i = int(days or 0)
    except (TypeError, ValueError):
        days_i = 0

    # 标记平台：前端失败时要靠这个决定出口（抖音只给「登录 / 重试」，不给示例数据）
    try:
        dl.set_platform("douyin")
    except Exception:
        pass

    has_chromium = False
    try:
        import douyin_live as _dl
        has_chromium = bool(_dl.find_browsers())
    except Exception:
        pass

    ok, why = _browser_probe()
    payload, err, info = None, "", {}
    builtin_fail = None          # (err, info)：内置浏览器给出的结论，优先级最高

    # ① 内置浏览器优先：抖音网页版是现代前端，IE11 打开是白屏，用户能扫码登录的
    #    只有这个「程序自带的浏览器」。它登录过一次就一直有效，所以先问它。
    try:
        import portable_browser
        if portable_browser.bundled():
            if not portable_browser.installed():
                dl.set_progress(2, "connect", "正在准备内置浏览器（首次约需十几秒）…")
            b_ok, b_msg = portable_browser.ensure_running()
            print(f"[Agent·抖音] 内置浏览器：{b_msg}")
            if b_ok:
                dl.set_progress(3, "connect", "正在用内置浏览器读取…")
                try:
                    payload, err, info = dl.collect("builtin", days=days_i)
                except Exception as e:
                    print(f"[Agent·抖音] 内置浏览器采集异常：{e}")
                    payload, err, info = None, f"采集异常：{e}", {}
                if payload is None:
                    builtin_fail = (err, dict(info or {}))
    except Exception as e:
        print(f"[Agent·抖音] 内置浏览器不可用：{e}")

    # ② 用户自己装着的 Edge/Chrome（并且已经勾了「允许远程调试」）
    #    内置浏览器已经给过结论（没登录 / 风控）就不再试：结论是平台级的，
    #    换一个浏览器也只是同一句「没登录」，白等 40 秒还多一句让人困惑的报错。
    cdp_err = ""
    if payload is None and ok and builtin_fail is None:
        dl.set_progress(3, "connect", "正在连接浏览器…")
        try:
            payload, err, info = dl.collect(browser_id, days=days_i)
            if payload is None:
                cdp_err = err
        except Exception as e:
            print(f"[Agent·抖音] CDP 路径异常：{e}")
            payload, err, info = None, f"采集异常：{e}", {}
            cdp_err = err
    elif payload is None and builtin_fail is None:
        print(f"[Agent·抖音] CDP 不可用（{why}）")

    if payload is None and builtin_fail is not None:
        # 内置浏览器这条路已经给过结论了（需要登录 / 风控 / 其它）：以它为准，
        # 不再往 IE cookie 那条死路（IE 根本登不上抖音）上绕。
        b_err, b_info = builtin_fail
        out = dict(b_info)
        out["via"] = "builtin"
        out.setdefault("login_url", "https://www.douyin.com/")
        if cdp_err:
            out["cdp_error"] = cdp_err
        return None, b_err or "内置浏览器没能读到数据", out

    if payload is None:
        try:
            import douyin_api
            print(f"[Agent·抖音] {douyin_api.describe()}")
            _p2, _e2, _i2 = douyin_api.collect(days=days_i)
        except Exception as e:
            print(f"[Agent·抖音] IE 直连异常：{e}")
            _p2, _e2, _i2 = None, f"读取 IE 登录态失败：{e}", {}
        if _p2 is not None:
            payload, err, info = _p2, "", _i2
        elif _i2.get("need_login"):
            # 登录是唯一硬前置：IE 里没有抖音登录态时，不管 CDP 那边报什么，
            # 先把「去登录」这条可执行的路摆在前面（CDP 的原因放进 cdp_error，
            # 前端弹窗的备用方案里还能看到「勾一次允许远程调试」）。
            _cdp_err = err
            err = _e2 or "抖音还没登录"
            info = dict(_i2 or {})
            info.setdefault("login_url", "https://www.douyin.com/")
            info.setdefault("via", "ie_cookie")
            if ok and _cdp_err:
                info["cdp_error"] = _cdp_err
        elif ok and err:
            # CDP 真跑过并给了原因，别被 IE 兜底的报错盖掉
            pass
        elif has_chromium and not ok:
            err = ("浏览器在，但还没开远程调试：在 Edge 地址栏打开 "
                   "edge://inspect/#remote-debugging，勾上「允许远程调试」，再点一次采集")
            info = {"need_debug": True, "reason": why}
        else:
            err = _e2 or err
            info = dict(_i2 or {})
            info.setdefault("login_url", "https://www.douyin.com/")
            info.setdefault("via", "ie_cookie")
    return payload, err, info


def _make_agent_douyin_collector(box, session_id=None):
    """抖音采集回调：与界面「采集抖音观看记录」按钮走同一条代码路径。

    B站在 _make_agent_collector 里是 bili_live → _bili_rows → _write_bili_csv；
    抖音这里是「CDP 或 IE 直连」→ _ingest（同一套 CSV 列）→ 注册样本 → 回灌路径。
    两边最后都落到「本会话的 CSV + 工具默认路径」，所以后续报告链路完全一致。
    """
    def collect(days=0):
        import json
        import douyin_live

        payload, err, info = _douyin_collect_raw(days)
        if err:
            print(f"[Agent·抖音] 失败：{err}")
            douyin_live.finish_progress(False, err)
            return {"ok": False, "error": err, **(info or {})}
        _rows, err2, stats = _ingest(json.dumps(payload, ensure_ascii=False),
                                     "抖音采集（Agent）", session_id)
        if err2:
            douyin_live.finish_progress(False, str(err2)[:120])
            return {"ok": False, "error": err2, **(info or {})}
        douyin_live.finish_progress(True, "采集完成：%d 条" % stats.get("count", 0))
        _rebind_data_path(box.get("tools") or {}, stats.get("path") or "")
        print(f"[Agent·抖音] 入库 {stats.get('count')} 条")
        return {
            "ok": True,
            "count": stats.get("count", 0),
            "span": stats.get("span") or "",
            "path": stats.get("path") or "",
            "history_count": stats.get("count", 0),
        }
    return collect


def build_tools(llm, default_path=None, collector=None, douyin_collector=None,
                session_id=None):
    """装配工具：tools/ 目录里自动发现的全部装上，这里不再逐个点名。

    以前是一张硬编码 dict，加一个工具要同时改 import 和这张表（漏一处就不生效）。
    现在只要往 tools/ 丢一个继承 Tool 的文件，启动就自动出现——这是「技能插件化」的实现，
    答辩时可以现场加一个文件验证，不用改主程序。

    Skill 开关在这里生效：被用户关掉的可选技能不进装配表，模型 function calling
    列表里看不到它，自然就不会再调用。核心技能即使状态文件被改坏也强制保留。
    """
    from tools.registry import build as _discover
    tools, _meta = _discover({
        "llm": llm,
        "workspace": WORKSPACE,
        "default_path": default_path,            # 模型瞎猜路径时用它兜底
        "collector": collector,                  # collect_bilibili 工具用它真去采
        "douyin_collector": douyin_collector,    # collect_douyin 工具用它真去采
        "session_id": session_id,                # 报告历史/资源反馈按对话隔离
    })
    state = _skill_state().get("disabled") or []
    disabled = set(str(x) for x in state if str(x)) - CORE_SKILLS
    if disabled:
        for name in list(disabled):
            tools.pop(name, None)
        print(f"[技能] 已按开关停用 {len(disabled)} 个：{'、'.join(sorted(disabled))}")
    print(f"[工具] 自动发现 {len(tools)} 个：{'、'.join(tools)}")
    return tools


def mock_plan(path, identity):
    """MOCK 模式预设步骤序列（验证管道用，不调真模型）。"""
    return [
        {"thought": "先读取观看记录", "tool": "read_records", "args": {"path": path}},
        {"thought": "计算五维指标", "tool": "compute_metrics", "args": {"path": path}},
        {"thought": "推断心理画像", "tool": "profile_psych", "args": {"metrics": "__prev__", "identity": identity, "path": path}},
        {"thought": "检索破壁资源", "tool": "search_resources", "args": {"metrics": "__prev__", "identity": identity, "path": path}},
        {"thought": "生成雷达图", "tool": "make_chart", "args": {"metrics": "__prev__"}},
        {"thought": "组装报告", "tool": "make_report", "args": {"metrics": "__prev__", "psych": "__prev__", "resources": "__prev__", "plan": "__prev__", "method": "__prev__", "check": "__prev__", "identity": identity, "path": path}},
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


_ASK_PATTERNS = ("?", "？", "为什么", "怎么", "如何", "能不能", "可以不可以", "帮我", "推荐",
                 "想要", "希望", "想看", "想学", "想改", "想控制", "少刷", "多看", "解决",
                 "建议", "该看", "别再", "不要再", "如何才能", "求", "给我")


def _extract_asks(dialog):
    """从检测前对话里抽取用户明确提出的问题/要求（规则版，快且可解释）。

    规则：只看用户消息；带疑问词/诉求动词的句子优先，纯陈述兜底取前 2 句。
    每句截断 80 字，最多 6 条——报告的「回应专章」要逐条对着这些写。
    """
    out = []
    for d in dialog or []:
        if (d.get("role") or "") != "user":
            continue
        t = re.sub(r"\s+", " ", str(d.get("content") or "")).strip()
        if not t or len(t) < 4:
            continue
        score = sum(1 for k in _ASK_PATTERNS if k in t)
        out.append((score, t[:80]))
    out.sort(key=lambda x: -x[0])
    picked = [t for _, t in out[:6]]
    return picked


def _explicit_collect_platform(text):
    """用户是否明确点名了某个平台要「采集/重新采」。

    只认「采集抖音 / 抖音采集 / 读取B站记录」这类明确动作，
    不把「多给点抖音的资源」这种普通提及误判成重新采集。
    """
    t = str(text or "")
    low = t.lower()
    if not any(v in t for v in ("采集", "收集", "抓取", "抓", "读取")):
        return ""
    dy = ("抖音" in t) or ("douyin" in low)
    bili = ("b站" in low) or ("哔哩哔哩" in t) or ("bilibili" in low)
    if dy and not bili:
        return "douyin"
    if bili and not dy:
        return "bilibili"
    return ""


def run_agent(task_id, user_task, identity, sample, q, days=0, dialog=None,
              session_id="default", report_id="", uid="", force_report=False):
    """后台线程入口：把整条链路包起来，**任何**异常都必须变成前端看得见的事件。

    为什么需要这层包装（12-02 验收机器实测）：原来只有主循环那一小段在 try 里，
    它前面的「建 LLM / 装配工具 / 裁剪时间范围」如果抛错，线程会静默死掉——
    前端一个事件都收不到，界面永远停在「正在准备采集 0%」，
    用户只能判断成"卡死了"。现在前置步骤出错也会推 failed，界面会当场说明原因。
    """
    try:
        return _run_agent_impl(task_id, user_task, identity, sample, q, days, dialog,
                               session_id, report_id, uid, force_report)
    except Exception as e:
        import traceback
        traceback.print_exc()
        msg = ("这一轮没跑起来：%s: %s" % (type(e).__name__, str(e)[:160]))
        try:
            q.put(("failed", {"message": msg + "。可以点右下角「用示例数据继续」先把流程跑通；"
                                         "把这段提示截图发回来能定位到具体位置。"}))
        except Exception:
            pass
        return None


def _run_agent_impl(task_id, user_task, identity, sample, q, days=0, dialog=None,
              session_id="default", report_id="", uid="", force_report=False):
    """后台线程：跑主循环，事件推入 queue。

    user_task：用户原话（前端传入）。为空时回落到默认检测任务。
    days：用户在界面上选的采集范围（近 N 天，0=全部历史）。有观看时间的来源
          会真的裁剪出子集 CSV，保证「选 7 天就只分析 7 天」。
    dialog：检测前的完整对话往返 [{role, content}]（含 AI 回复）。
          报告必须逐条回应用户在这里提出的问题和要求——
          以前这条链路只传一句拼接的「用户任务」，对话上下文到前端就断了。
    session_id：对话模式下的一条会话 id。历史消息从这里读出并注入主循环，
          不再只靠前端每轮重传；报告产出也登记成这条会话里的产物卡。
    """
    user_part = (user_task or "").strip() or "分析我的观看记录"
    force_platform = _explicit_collect_platform(user_part)
    # 对话模式下允许「还没数据」就开跑：模型先用 collect_bilibili 自己采一次。
    # 手动模式仍然由界面在提交前拦（dataReady 门），所以这条兜底不会走到这里。
    # 【会话隔离】只认这条会话自己的数据源。新对话是新的 session_id，
    # 它的表里没有 CSV，于是 need_collect=True → 模型必须先采集，拿不到别的对话的数据。
    path = samples_for(session_id).get(sample) or ""
    # 【兼容】这条会话没有这份数据源时，回落到根目录真实存在的导入/采集文件。
    # 注意：必须落到具体文件路径——SAMPLES 是空表，回落到它等于没回落，
    # 会导致「用户导入了几千条，检测却跑去现采、只采到几条」（11-25 实测踩坑）。
    # 用户主动导入的记录不该因为「开了一个新对话」就消失；报告历史与资源反馈
    # 仍严格按会话隔离，互不影响。
    if not (path and os.path.exists(path)):
        _fallback = {
            "imported": ("imported_records.csv", "bilibili_records.csv"),
            "bilibili": ("bilibili_records.csv", "imported_records.csv"),
        }.get(sample, ("imported_records.csv", "bilibili_records.csv"))
        for _fn in _fallback:
            _cand = os.path.join(WORKSPACE, _fn)
            if os.path.exists(_cand) and os.path.getsize(_cand) > 0:
                path = _cand
                break
    need_collect = not (path and os.path.exists(path))
    if force_platform:
        # 「抖音采集」/「重新采集B站」是明确动作：即使本机已有别的平台数据，
        # 也不能拿旧数据凑数，必须重新采用户点名的那个平台。
        need_collect = True
        path = ""
    # 【范围】按用户选择裁剪数据，并把裁剪说明写进任务文本
    range_note = ""
    if not need_collect and days and days > 0:
        path, kept, total, has_time, note = _filter_csv_by_days(path, days)
        if has_time is False:
            range_note = note
            q.put(("agent", {"message": f"提示：{note}。"}))
        elif kept == 0:
            # 范围内一条都没有：说清楚，而不是拿全量数据凑数
            q.put(("failed", {"message": (f"最近 {days} 天没有观看记录（原始 {total} 条都早于 "
                                          f"{days} 天前）。请换一个更大的时间范围，或选「全部历史」。")}))
            return
        elif kept is not None:
            # note 为空 = 数据本来就全在范围内，没有一条被排除。
            # 这种情况只在任务文本里写明窗口，不再弹一句「1794 条 → 1794 条」。
            range_note = note or f"最近 {days} 天（全部 {total} 条都在范围内）"
            if note:
                q.put(("agent", {"message": f"按你选的范围筛选：{note}。"}))
    # 每次任务重新解析模型：用户可能在界面上换了 key / 服务商 / 模型，
    # 不需要重启也能生效。第三方网关统一用激活时选定的模型，避开白名单 403。
    (DETECT_LLM_MODEL, CHAT_LLM_MODEL, AUX_LLM_MODEL,
     ROLE_SCOUT_MODEL, ROLE_REVIEWER_MODEL) = role_models()
    main_model = CHAT_LLM_MODEL if not force_report else DETECT_LLM_MODEL
    llm = build_llm(model=main_model)
    print(f"[模型] 主循环={main_model}（{'检测' if force_report else '对话'}）辅助={AUX_LLM_MODEL}")
    # 工具内部二次加工（资源排序/热点判断/破茧方案/画像）走快模型，主循环仍用强模型。
    # 建不出来就退回主模型，绝不因为辅助模型挂了而让整次检测失败。
    try:
        aux_llm = build_llm(model=AUX_LLM_MODEL)
    except Exception as e:
        print(f"[模型] 辅助模型 {AUX_LLM_MODEL} 初始化失败，退回主模型：{type(e).__name__}: {e}")
        aux_llm = llm
    # 【提速】工具内部二次加工（资源排序/热点/方案/画像）都有规则兜底，
    # 不值得为一次排序干等。第三方网关上一次检测实测有 4 次加工（画像/排序/方案×2）
    # 各自撞满 30s 才降级，光等超时就 2 分钟。压到 12s、不重试：慢网关模型多半
    # 来不及回，早点走规则，报告内容照样完整（规则版是设计好的正式兜底）。
    # 主循环仍保留 240s；官方 DeepSeek key 不受影响。
    if aux_llm is not llm and "api.deepseek.com" not in (llm_base_url() or "").lower():
        aux_llm.timeout = min(aux_llm.timeout, 12.0)
        try:                      # 请求级超时也得同步，否则只有 client 默认值变了
            import httpx
            aux_llm._req_timeout = httpx.Timeout(aux_llm.timeout,
                                                connect=min(8.0, aux_llm.timeout))
        except Exception:
            aux_llm._req_timeout = aux_llm.timeout
        try:
            aux_llm.client.max_retries = 0
        except Exception:
            pass
        print("[模型] 第三方网关：辅助加工 12s 超时即走规则，避免干等拖慢检测")
    # box 让采集回调在「工具装配完之后」还能把新数据路径回灌给读数据的工具
    box = {"tools": {}}
    tools = build_tools(aux_llm, default_path=path,
                        collector=_make_agent_collector(box, session_id),
                        douyin_collector=_make_agent_douyin_collector(box, session_id),
                        session_id=session_id)
    box["tools"] = tools
    exe = Executor(tools)

    # 任务文本必须带上真实数据文件路径：否则模型读记录时只能自己编路径，
    # 编成 workspace/watch_history.csv 这种就会「文件不存在」直接失败。
    if need_collect:
        # 两个平台同一形状：用户点名抖音就采抖音，否则采 B站；
        # 工具返回的 path / count / span 字段一致，后续流水线不用分叉。
        want_douyin = (force_platform == "douyin") if force_platform else (
            "抖音" in user_part or "douyin" in user_part.lower())
        tool_name = "collect_douyin" if want_douyin else "collect_bilibili"
        plat_name = "抖音" if want_douyin else "B站"
        days_hint = (f"用户只看最近 {days} 天：{tool_name} 的 days 传 {days}。"
                     if days and days > 0 else f"{tool_name} 的 days 传 0（全部历史，样本更全）。")
        status_line = (f"用户明确要求重新采集{plat_name}记录；本机旧数据不作为本次依据，必须先采集。"
                       if force_platform else "数据状态：本机还没有观看记录，需要你先采集。")
        base_task = (
            status_line + "\n"
            f"第一步请调用 {tool_name} 采集 {plat_name}记录——{days_hint}"
            "它返回的 path 就是数据文件，之后调 read_records / compute_metrics 时用它，"
            "不要问用户要文件、也不要说「请先去采集/点按钮」——采集由你完成。\n"
            f"只有 {tool_name} 不存在或采集失败时，才改用另一个平台的采集工具；"
            f"采集失败时，把失败原因和用户需要做的那一件事（勾远程调试 / 登录 {plat_name}）说清楚，"
            "然后停下来等用户，不要反复重试。\n"
            f"用户任务：{user_part}"
        )
    else:
        base_task = f"数据文件：{path}（已就绪，直接分析，不要再问用户要文件）\n用户任务：{user_part}"
    # 个性化：把「身份自述」和「用户原话」合成一份用户上下文，传给诊断/方案/报告整条链路，
    # 让所有产出（茧型诊断、破壁方案、推荐资源、热点）都以这两样为依据，而不是通用模板。
    identity_full = identity
    if user_task and user_task.strip():
        _u = f"用户原话：{user_task.strip()}"
        identity_full = f"{identity}；{_u}" if identity.strip() else _u
    # 【对话关联】把检测前对话整理成「对话上下文 + 诉求清单」两份材料：
    # 对话原文给主循环当背景，诉求清单要求报告逐条回应。传空 = 用户一句没说，走原路。
    dialog = [d for d in (dialog or [])
              if isinstance(d, dict) and str(d.get("content") or "").strip()]
    dialog = dialog[-16:]
    asks = _extract_asks(dialog)
    # 【对话模式】把这条会话的历史读出来，交给主循环注入 Memory。
    # 以前只靠 LAST_RUN 里 300 字摘要假装「多轮」，模型其实看不到上一句说了什么。
    session_id = str(session_id or "default")
    try:
        session_history = session_store.load_agent(session_id).get("messages", [])[-12:]
    except Exception:
        session_history = []
    if range_note:
        base_task = f"数据范围：{range_note}\n{base_task}"
    # 【对话关联】检测前有对话时，把诉求清单写进任务文本——主循环和所有工具
    # 都能从这里看到「用户到底想解决什么」，报告不再是无对话语境的通用模板。
    dialog_block = ""
    if asks:
        ask_lines = "\n".join(f"  {i+1}. {a}" for i, a in enumerate(asks))
        dialog_block = (f"检测前用户在对话里明确提出的问题/要求（报告必须逐条回应）：\n{ask_lines}")
        base_task = f"{base_task}\n{dialog_block}"
    # 【报告追问判定】用户已有报告、且这一句不是在要求重新分析时，按「追问」处理：
    # 把那份报告的真实内容注入主循环，让模型基于它回答，而不是重跑流水线出第二份报告。
    new_analysis_marks = ("重新检测", "重新分析", "再检测", "再分析", "再出一份", "再生成一份",
                          "重新生成", "换一批", "换一组", "重做", "从头", "重新来")
    wants_new = any(k in user_part for k in new_analysis_marks)
    report_ctx = chat_contexts.get(report_id) if report_id else None
    followup = bool(report_ctx) and not wants_new
    # 「上一轮做了什么」只取这条会话的：新对话读到的是空串，任务文本从干净状态开始，
    # 不会把上一条对话的结论当成自己的前情。
    lr = last_run_for(session_id)
    if followup:
        # 追问不需要「数据文件已就绪」那套检测开场，直接把用户原话作为任务
        task_text = f"用户追问（关于刚才那份检测报告）：{user_part}"
        q.put(("agent", {"message": "我来看一下那份报告里的数据，再回答你。"}))
    elif lr["summary"]:
        task_text = (f"上一轮任务「{lr['task']}」已完成，结果摘要：{lr['summary'][:200]}。\n"
                     f"本轮用户任务：{base_task}")
    else:
        task_text = base_task

    # 【慢网关快速通道判定】第三方网关上，主循环 10 步每步一次 LLM 决策会慢到
    # 10 分钟；检测报告的流水线是确定的，不必逐步问模型。只在四条件同时满足时启用：
    # ① 第三方网关（非官方 DeepSeek）② 明确要报告 ③ 数据已就绪 ④ 非报告追问。
    # 闲聊/追问/需先采集仍走原主循环，保持模型自由决策。
    _is_third_party = "api.deepseek.com" not in (llm_base_url() or "").lower()
    _fast_track = (_is_third_party and bool(force_report)
                   and not need_collect and not followup)

    # 【规划】先调 planner 生成步骤概览，作为第一条步骤推给前端（仅展示，不锁定执行顺序）
    # 快速通道下 planner 也要一次 LLM 调用（慢网关上几十秒），直接用固定概览跳过。
    try:
        if _fast_track:
            overview = ["读取记录", "计算五维指标", "心理画像推断",
                        "破壁资源检索", "生成雷达图", "组装报告"]
        else:
            overview = plan(llm, task_text, identity_full)
        q.put(("step_end", {
            "index": -1, "tool": "planner",
            "args": _brief_args({"task": base_task}),
            "summary": " → ".join(overview[:6]),
            "ok": True, "duration_ms": 0, "data": {"steps": overview},
        }))
        # 对话模式专用：把「拆步骤」作为一条独立消息推进会话，
        # 前端据此在对话流里渲染计划卡（step_end 仍保留给旧三栏看）。
        q.put(("plan", {"steps": overview, "task": user_part[:120]}))
    except Exception:
        pass

    if getattr(llm, "mock", False):
        try:
            _run_mock_sequential(path, identity_full, tools, q, task_id,
                                 asks=asks, dialog=dialog)
        except Exception as e:
            q.put(("failed", {"message": f"MOCK 路径异常: {e}"}))
        return

    report_id = None
    ctx = {"metrics": {}, "psych": "", "resources": [], "plan": [], "identity": identity_full,
           "asks": asks, "dialog": dialog}

    def on_step(step, tool_name, args, result, duration_ms):
        nonlocal report_id
        if result.get("ok"):
            d = result.get("data", {})
            # answer_user 的答案就是给用户的回复，一律推成对话气泡。
            # 以前只在 followup（追问报告）时推：于是模型明明决定"直接回答你"，
            # 用户却只看到「检测完成」——话答了但人看不见。闲聊/问概念同样要走这里。
            if tool_name == "answer_user":
                answer = str(result.get("summary") or d.get("answer") or "")
                q.put(("agent", {"message": answer}))
            if tool_name == "compute_metrics":
                ctx["metrics"] = d
            elif tool_name == "profile_psych":
                ctx["psych"] = d.get("psych", "")
            elif tool_name == "search_resources":
                ctx["resources"] = d.get("resources", [])
                ctx["plan"] = d.get("plan", [])
                ctx["check"] = d.get("check", "")
                ctx["method"] = d.get("method", [])
            elif tool_name == "make_report":
                rid = d.get("report_id", "")
                # 追问时模型要能引用时段/作者/内容明细，光有五维分数答不具体
                if d.get("chat_brief"):
                    ctx["evidence"] = d["chat_brief"]
                if rid:
                    report_id = rid
                    # 【会话隔离】给报告打上归属标记：
                    # 新对话的 /api/reports 只列自己的报告，不会把这份当成自己的成果。
                    _tag_report_session(rid, session_id)
                    # 【使用者归属】这份报告归当前使用者，管理页按 uid 分账。
                    _tag_report_user(rid, uid)
                    # 【对话模式】报告不是「右栏自动出现的一块 DOM」，而是
                    # 这条会话里的一张产物卡；登记 + 推事件，由用户点开才预览。
                    try:
                        _, version = session_store.add_agent_artifact({
                            "rid": rid,
                            "title": "信息茧房检测报告",
                            "subtitle": "7 节 · 可预览 / 下载 Word",
                            "url": f"/api/artifact/{rid}.html",
                            "word_url": f"/api/report/{rid}.docx",
                            "sections": 7,
                        }, session_id=session_id)
                        q.put(("artifact", {
                            "rid": rid, "version": version,
                            "title": "信息茧房检测报告",
                            "subtitle": f"{time.strftime('%H:%M')} 生成 · 7 节 · 点击预览",
                            "url": f"/api/artifact/{rid}.html",
                            "word_url": f"/api/report/{rid}.docx",
                            # 破茧进度：前端在产物卡下面补一句话，不额外推一条消息
                            "progress": d.get("progress") or {},
                        }))
                    except Exception as e:
                        print(f"[会话] 产物卡登记失败（不影响报告本身）：{e}")
        q.put(("step_end", {
            "index": step, "tool": tool_name, "args": _brief_args(args),
            "summary": result.get("summary", ""), "ok": result.get("ok", True),
            "duration_ms": duration_ms, "data": result.get("data", {}),
        }))

    def on_done(summary, steps):
        try:
            arts = session_store.load_agent(session_id).get("artifacts", [])[-3:]
            session_store.append_agent_message("agent", "完成：" + str(summary or "")[:300],
                                               session_id=session_id)
        except Exception:
            arts = []
        if report_id:
            chat_contexts[report_id] = dict(ctx)
            q.put(("done", {"summary": summary, "steps": steps,
                            "report_id": report_id, "artifacts": arts}))
        elif followup:
            # 报告追问：答案已由 on_step 推成对话气泡；done 只做收尾，
            # 别让前端把文字塞进报告区、也别再弹一条「检测完成」。
            q.put(("done", {"summary": summary, "steps": steps,
                            "chat_answer": True, "artifacts": arts}))
        else:
            # 对话类任务（answer_user）没有报告：按「已回答」收尾。
            # 不能走通用的「检测完成」分支——那会弹「报告已生成」、把状态置成 analyzed，
            # 明明只是答了一句话，界面却像刚做完一次检测。
            q.put(("done", {"summary": summary, "steps": steps,
                            "chat_answer": True, "artifacts": arts}))
        lr["task"] = base_task
        lr["summary"] = (summary or "")[:300]
        # session.json 里那条 last_run 只写 default 通道：它没有会话概念，
        # 写进别的会话的摘要会在进程重启后被当成「上一次」端给新对话。
        if _sid(session_id) == "default":
            LAST_RUN["task"] = base_task
            LAST_RUN["summary"] = (summary or "")[:300]
        session_store.save(chat_contexts, LAST_RUN)

    def _confirm(msg):
        return _ask_confirm(
            msg, notify=lambda cid, m: q.put(("confirm", {"id": cid, "message": m}))
        )

    try:
        if _fast_track:
            print("[提速] 慢网关快速通道：固定 6 步出报告，跳过逐次 LLM 决策")
            result = _run_fast_track(path, identity_full, tools, exe,
                                     on_step, on_done, _confirm, asks, dialog, task_id)
        else:
            result = loop_run(
                task=task_text, identity=identity_full,
                llm=llm, executor=exe, on_step=on_step, on_done=on_done,
                dialog=dialog, asks=asks, history=session_history,
                report_ctx=report_ctx, followup=followup,
                on_confirm=_confirm,
                on_retry=lambda step, tool, args, msg, attempt, phase: q.put(("retry", {
                    "index": step, "tool": tool, "args": _brief_args(args),
                    "message": msg, "attempt": attempt, "phase": phase,
                })),
                on_review=lambda verdict: q.put(("review", verdict)),
                on_role=lambda role, phase, payload: q.put(("role", {
                    "role": role, "phase": phase, **payload,
                })),
                # 多模型协作：一把 key、三个模型。造不出来会自动退回主 llm（见 build_role_llm）。
                scout_llm=build_role_llm(ROLE_SCOUT_MODEL, llm),
                reviewer_llm=build_role_llm(ROLE_REVIEWER_MODEL, llm),
                force_report=force_report,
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
        raw = "%s: %s" % (type(e).__name__, str(e))
        # 先留原始异常：前端只给一句人话，但日志里必须能看见到底哪一层断的。
        # 12-08 那次「网络超时」真实原因是 IPv6 TLS 握手 EOF，翻译把线索吃掉了。
        print("[Agent] 任务失败（原始）：%s" % raw[:400])
        msg = str(e)
        low = msg.lower()
        # 把常见的配置类错误翻译成人能看懂的话
        if "401" in msg or "authentication" in low or "invalid" in low and "key" in low:
            msg = "API key 无效或已过期，请点左栏底部「API 钥匙」换成有效的 key 后重试"
        elif "insufficient" in low or "quota" in low or "balance" in low:
            msg = "账户额度不足，请充值（或确认学校网关额度）后重试"
        elif "timeout" in low or "timed out" in low:
            msg = "连接大模型失败（响应超时），请检查网络或代理后重试。原始错误：%s" % raw[:120]
        elif "connection" in low or "connect" in low or "ssl" in low or "eof" in low:
            msg = ("连接大模型失败（网络或代理不通，已自动改走 IPv4 重试仍失败）。"
                   "原始错误：%s" % raw[:120])
        print(f"[Agent] 任务失败: {msg}")
        q.put(("failed", {"message": msg}))


def _run_mock_sequential(path, identity, tools, q, task_id="mock", asks=None, dialog=None):
    """MOCK 降级路径：顺序调用工具验证管道（真实模式走 loop.py 主循环）。"""
    import time
    steps = [
        ("read_records", lambda: tools["read_records"].run(path=path)),
        ("compute_metrics", lambda: tools["compute_metrics"].run(path=path)),
    ]
    metrics = {}
    def _psych(): return tools["profile_psych"].run(metrics=metrics, identity=identity,
                                                    path=path, dialog=dialog)
    def _res(): return tools["search_resources"].run(metrics=metrics, identity=identity,
                                                     path=path, asks=asks, dialog=dialog)
    def _chart(): return tools["make_chart"].run(metrics=metrics)
    steps.append(("profile_psych", _psych))
    steps.append(("search_resources", _res))
    steps.append(("make_chart", _chart))

    psych_text, resources, plan, check, method = "", [], [], "", []
    pool = []
    hot = []
    fresh = []
    question_hits = []
    report_id = task_id
    def _report(): return tools["make_report"].run(
        metrics=metrics, psych=psych_text, resources=resources, plan=plan,
        check=check, method=method, identity=identity, path=path, task_id=task_id,
        pool=pool, hot=hot, fresh=fresh, asks=asks, question_hits=question_hits,
        dialog=dialog)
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
            check = result["data"].get("check", "")
            method = result["data"].get("method", [])
            pool = result["data"].get("pool") or []
            hot = result["data"].get("hot") or []
            fresh = result["data"].get("fresh") or []
            question_hits = result["data"].get("question_hits") or []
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
        "resources": resources, "plan": plan, "check": check, "method": method,
        "identity": identity, "asks": asks or [],
    }
    q.put(("done", {"summary": "MOCK 模式完成", "steps": len(steps), "report_id": report_id}))


def _run_fast_track(path, identity, tools, exe, on_step, on_done, on_confirm,
                    asks, dialog, task_id):
    """慢速第三方网关（如学校/北邮 API）检测专用快速通道。

    背景：主循环固定跑 10 步、每步都让主模型决策一次，慢网关上每步 100~200s，
    整份报告要 10 分钟。检测报告的流水线本身是确定的（读记录→算指标→画像→
    资源→雷达图→报告），不需要逐步问模型「下一步做什么」。

    这条通道固定顺序执行 6 步，跳过 planner 和 10 次决策，但：
      - 仍走 Executor.run，保留 dialog/asks/pool/hot/fresh 等确定性兜底；
      - 工具内部的 aux_llm 加工仍有 30s 超时降级（quality 与速度平衡）；
      - on_step / on_done 完全复用 run_agent 的闭包 —— 产物卡、会话归属、
        chat_contexts、done 事件行为与主循环一致，前端无需任何改动。

    只在「明确要报告 + 数据已就绪 + 非追问 + 第三方网关」时启用；
    闲聊/追问/需先采集的场景仍走原主循环，保持模型自由决策。
    """
    import time as _t
    metrics = {}
    psych = ""
    resources, plan, method = [], [], []
    check = ""
    pipeline = ["read_records", "compute_metrics", "profile_psych",
                "search_resources", "make_chart", "make_report"]
    for i, name in enumerate(pipeline):
        if name == "read_records":
            args = {"path": path}
        elif name == "compute_metrics":
            args = {"path": path}
        elif name == "profile_psych":
            args = {"metrics": metrics, "identity": identity, "path": path}
        elif name == "search_resources":
            args = {"metrics": metrics, "identity": identity, "path": path}
        elif name == "make_chart":
            args = {"metrics": metrics}
        else:  # make_report
            # Executor 会自动补 dialog/asks/pool/hot/fresh/question_hits；
            # 这里只补它不持有的画像/资源/方案字段（与主循环 make_report 参数一致）。
            args = {"metrics": metrics, "psych": psych, "resources": resources,
                    "plan": plan, "check": check, "method": method,
                    "identity": identity, "path": path, "task_id": task_id}
        t0 = _t.time()
        result = exe.run(name, args, on_confirm=on_confirm)
        duration_ms = int((_t.time() - t0) * 1000)
        if result.get("ok"):
            d = result.get("data") or {}
            if name == "compute_metrics":
                metrics = d
            elif name == "profile_psych":
                psych = d.get("psych", "")
            elif name == "search_resources":
                resources = d.get("resources") or []
                plan = d.get("plan") or []
                check = d.get("check", "")
                method = d.get("method") or []
        on_step(i, name, args, result, duration_ms)
        if result.get("fatal"):
            return {"ok": False, "fatal": True,
                    "summary": result.get("summary") or "数据不可用，任务终止",
                    "steps": i + 1, "context": []}
    on_done("检测报告已生成", len(pipeline))
    return {"ok": True, "summary": "检测报告已生成", "steps": len(pipeline), "context": []}


@app.route("/api/task", methods=["POST"])
def create_task():
    data = request.get_json(force=True)
    identity = data.get("identity", "")
    task = data.get("task", "")          # 用户原话，允许为空
    sample = data.get("sample", "")
    sid = str(data.get("session_id") or "default")
    # 【会话隔离】只认这条对话自己的数据源表。新对话表是空的，
    # 于是下面一定走到「没数据」分支，模型只能先去采集，拿不到别的对话的记录。
    table = samples_for(sid)
    if sample not in table:
        # 前端记着的数据源后端没有（多半是刚重启）：有文件就直接用，别 400 把人卡住
        picked = ""
        for key in ("imported", "bilibili"):
            if key in table:
                picked = key
                break
        if picked:
            sample = picked
        elif sample in ("imported", "bilibili") and any(
            os.path.exists(os.path.join(WORKSPACE, fn))
            and os.path.getsize(os.path.join(WORKSPACE, fn)) > 0
            for fn in ("imported_records.csv", "bilibili_records.csv")
        ):
            # 本会话表里没有，但根目录留着用户刚导入/采集的那份文件（抖音采集就落这里）。
            # 以前这种情况直接 400「未知数据源」→ 用户「采集成功了却检测不了」，
            # 看到的还是上一份旧报告（11-25 实测）。放行，路径由 run_agent 回落。
            pass
        elif data.get("allow_collect"):
            # 对话模式：允许「还没数据」就提交，模型自己去调 collect_bilibili 采。
            # 手动模式不传这个标记，仍然由界面在提交前拦住，不会空跑。
            sample = ""
        else:
            return jsonify({"error": "未知数据源"}), 400
    task_id = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    _sweep_tasks()
    q = _TaskChannel()
    tasks[task_id] = q
    # 【范围】用户界面上选的时间范围（近 N 天），0/缺省 = 全部历史
    try:
        days = int(data.get("days") or 0)
    except (TypeError, ValueError):
        days = 0
    # 【报告追问】前端带上当前报告的 rid：后端据此取出那份报告的真实内容注入主循环，
    # 让用户「问我这份报告」能被答上来，而不是被当成新检测重跑一遍。
    report_id = str(data.get("report_id") or "")
    # 【强制出报告】手动模式点「开始检测」、或用户明确要报告时置位。
    # 这类任务文本常是自述短语，不含"检测/报告"关键词，不显式置位会被主循环
    # 当闲聊用一句话打发 —— 用户看到的就是「切手动挡只出文字、没有报告」。
    force_report = bool(data.get("force_report"))
    # 【使用者归属】前端下拉选中的 uid；没带（老前端 / 脚本直调）就用当前 active。
    with _USERS_LOCK:
        _ud = _load_users()
    _uid = str(data.get("uid") or "")
    if not _user_by_uid(_ud, _uid):
        _uid = _ud.get("active") or DEFAULT_UID
    _tag_session_user(sid, _uid)
    try:
        session_store.append_agent_message("user", task or "分析我的观看记录", session_id=sid)
    except Exception:
        pass
    threading.Thread(target=run_agent,
                     args=(task_id, task, identity, sample, q, days,
                           data.get("dialog") or [], sid, report_id, _uid, force_report),
                     daemon=True).start()
    return jsonify({"task_id": task_id})


@app.route("/api/agent/session", methods=["GET", "POST"])
def agent_session():
    """对话模式的一条会话：读消息流 / 追加消息 / 清空开新对话。

    前端刷新页面后靠 GET 把「这句话 → 计划 → 步骤 → 产物卡」接回来；
    不存任何 API key、不存观看记录全文，落盘位置与其它可写数据一致。
    """
    sid = str(request.args.get("session_id") or "default")
    if request.method == "GET":
        return jsonify(session_store.load_agent(sid))
    try:
        data = request.get_json(force=True) or {}
    except Exception:
        data = {}
    sid = str(data.get("session_id") or sid)
    if data.get("clear"):
        return jsonify(session_store.clear_agent(sid))
    return jsonify(session_store.append_agent_message(
        str(data.get("role") or "user"), str(data.get("content") or ""),
        session_id=sid))


def _sse_safe(obj):
    """SSE 事件里混进非 JSON 类型时降级成可序列化形式。

    曾经因为工具结果里带了一个 set，json.dumps 抛 TypeError，
    整个生成器断掉 → 前端进度卡住 → 连接掉线 → 后端随后自动退出。
    宁可丢一条明细，也不能把整条事件流打死。
    """
    if isinstance(obj, (set, frozenset)):
        return sorted(str(x) for x in obj)
    if isinstance(obj, (bytes, bytearray)):
        return obj.decode("utf-8", "replace")
    if isinstance(obj, (datetime.datetime, datetime.date)):
        return obj.isoformat()
    return str(obj)


@app.route("/api/stream/<task_id>")
def stream(task_id):
    """同一个地址两种读法。

    · 不带 poll：SSE 长连接，现代浏览器用（推得即时）。
    · 带 poll=1&from=N：返回从第 N 条开始的增量事件，IE11 用（它没有 EventSource）。
    两种读法都从 _TaskChannel 拿同一份事件，互不消耗。
    """
    ch = tasks.get(task_id)

    if "poll" in request.args:
        # —— IE11 轮询分支 ——
        try:
            frm = int(request.args.get("from") or 0)
        except (TypeError, ValueError):
            frm = 0
        if ch is None:
            return jsonify({"items": [{"i": 0, "event": "failed",
                                       "data": {"message": "任务不存在或已结束，请重新提交"}}],
                            "ended": True, "next": 1})
        items = []
        for idx, event, payload in ch.since(frm):
            try:
                body = json.dumps(payload, ensure_ascii=False, default=_sse_safe)
                data = json.loads(body)          # 过一遍，保证能安全再序列化回去
            except Exception as ex:
                print(f"[轮询] 事件数据异常，已跳过明细：{type(ex).__name__}: {ex}")
                data = {"message": "这一步的数据明细格式异常，已跳过明细",
                        "error": str(ex)[:120]}
            items.append({"i": idx, "event": event, "data": data})
        next_idx = items[-1]["i"] + 1 if items else frm
        # 任务已结束、且这次把剩下的事件都给出去了，才告诉前端可以停
        return jsonify({"items": items,
                        "ended": bool(ch.ended and next_idx >= ch.size),
                        "next": next_idx})

    def gen():
        if ch is None:
            yield "event: failed\ndata: {\"message\":\"任务不存在或已结束，请重新提交\"}\n\n"
            return
        while True:
            try:
                event, payload = ch.get(timeout=30)
                try:
                    body = json.dumps(payload, ensure_ascii=False, default=_sse_safe)
                except Exception as ex:
                    # 单个事件坏了就降级，后面的步骤（含 done）还得继续送到前端
                    print(f"[SSE] 事件数据异常，已跳过明细：{type(ex).__name__}: {ex}")
                    body = json.dumps({"message": "这一步的数据明细格式异常，已跳过明细",
                                       "error": str(ex)[:120]}, ensure_ascii=False)
                yield f"event: {event}\ndata: {body}\n\n"
                if event in ("done", "failed"):
                    break
            except queue.Empty:
                yield ": keepalive\n\n"
    return Response(gen(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _chat_env(data_path, session_id=None):
    """对话流程需要的外部能力，在这里统一注入。

    chat_flow 不 import app（会成环），所有外部能力都从这份 env 里拿。

    session_id：这条对话的 id。对话路径自己不采集（采集只在主循环里发生），
    但工具兜底路径、上下文归属都要跟着它走，免得跨对话串数据。
    """
    # 工具装配要带上采集回调，否则 collect_bilibili 会因「缺少依赖」被跳过、
    # 每次对话都在控制台刷一行日志。对话路径本身把这个工具再 pop 掉（见 chat_flow._SKIP_TOOLS），
    # 采集只让「对话模式」的主循环自己调。
    box = {}

    def _build_tools(llm, default_path=None):
        # 测试或外部替换可能只认 (llm, default_path) 两个参数：带 collector 调不通就退回老签名，
        # 不能因为多了一个关键字参数把整条对话打挂。
        try:
            tools = build_tools(llm, default_path=default_path,
                                collector=_make_agent_collector(box, session_id),
                                douyin_collector=_make_agent_douyin_collector(box, session_id),
                                session_id=session_id)
        except TypeError:
            tools = build_tools(llm, default_path=default_path)
        box["tools"] = tools
        return tools

    return {
        "workspace": data_dir_for(session_id),
        "session_id": _sid(session_id),
        "build_llm": build_llm,
        "build_tools": _build_tools,
        "pending": CHAT_PENDING,
        "chat_contexts": chat_contexts,
        "mock_reply": _mock_chat_reply,
        "data_path": data_path,
        "session": session_store,      # 跨会话记忆（重启后仍能接上上次聊到哪）
        "last_run": last_run_for(session_id),
        # 前端没带 report_id 时给对话一份「最近一次检测结果」回落，
        # 否则新会话/重启后模型只会说「你没有检测数据」。
        "latest_context": _latest_chat_context(session_id),
    }


def _latest_chat_context(session_id=None):
    """本轮没带 report_id 时，回落到最近一份属于当前使用者的检测结果。

    为什么需要：chat_contexts 以 report_id 为键，前端只有打开报告卡才会带
    report_id；新会话 / 刷新 / 重启 exe 后它是空的，模型就会被提示词告知
    「还没做过检测」，于是对着本机存了上百份报告的用户回「你没有检测数据」。

    隔离口径按使用者 uid（没打标记的历史报告归默认档案），不按会话：
    同一使用者的历史检测本来就该能接着问，不同使用者之间仍互不可见。
    """
    try:
        uid = _session_owner_uid(session_id)
    except Exception:
        uid = DEFAULT_UID
    rows = sorted((r for r, c in chat_contexts.items()
                   if isinstance(c, dict) and c.get("metrics")), reverse=True)
    own, same_user = [], []
    for rid in rows[:60]:
        try:
            if _report_owner_uid(rid) != uid:
                continue
        except Exception:
            continue
        if _report_belongs_to(rid, session_id):
            own.append(rid)
        else:
            same_user.append(rid)
    pick = own or same_user
    if pick:
        return chat_contexts.get(pick[0])
    # chat_contexts 只存最近几轮的上下文；再兜一层：直接读报告元数据 json
    # 里的 metrics（每份检测报告都带；文件名即生成时间，倒序即最新）。
    try:
        names = [fn for fn in os.listdir(WORKSPACE)
                 if fn.endswith(".json") and _REPORT_ID_RE.match(fn[:-5])]
    except OSError:
        return None
    for fn in sorted(names, reverse=True)[:30]:
        rid = fn[:-5]
        try:
            if _report_owner_uid(rid) != uid:
                continue
            with open(os.path.join(WORKSPACE, fn), encoding="utf-8") as f:
                d = json.load(f) or {}
        except Exception:
            continue
        m = d.get("metrics")
        if isinstance(m, dict) and m.get("total"):
            return {"metrics": m, "psych": "", "resources": [], "plan": [],
                    "identity": "", "report_id": rid}
    return None


def _chat_data_path(page_state, session_id=None):
    """当前可用的观看记录文件。

    优先这条会话自己的数据源表；表空时按「会话私有目录 → WORKSPACE 根」补一次，
    避免新建会话 / 刚重启时对话一开口就说没数据。根目录共享数据只给默认使用者，
    切到别的使用者后不会串到别人的记录。
    """
    table = samples_for(session_id)
    key = (page_state or {}).get("sample") or ""
    if key in table and os.path.exists(table[key]):
        return table[key]
    for k in ("imported", "bilibili"):
        p = table.get(k)
        if p and os.path.exists(p):
            return p
    folder = data_dir_for(session_id)
    for fname, k in (("imported_records.csv", "imported"),
                     ("bilibili_records.csv", "bilibili")):
        p = os.path.join(folder, fname)
        if os.path.exists(p) and os.path.getsize(p) > 0:
            table[k] = p
            return p
    if _session_owner_uid(session_id) == DEFAULT_UID:
        for fname in ("imported_records.csv", "bilibili_records.csv"):
            p = os.path.join(WORKSPACE, fname)
            if os.path.exists(p) and os.path.getsize(p) > 0:
                return p
    return None


@app.route("/api/chat", methods=["POST"])
def chat():
    """一次性返回的对话接口（给不支持流式的调用方；行为和流式版完全一致）。"""
    data = request.get_json(force=True) or {}
    if not (data.get("message") or "").strip():
        return jsonify({"error": "消息为空"}), 400
    # 打一行端点标记：排查"改了没生效"时，看一眼就知道浏览器走的是新路还是老路
    print("[对话] 走的是 /api/chat（非流式）——浏览器可能还在用旧缓存的 app.js")
    sid = data.get("session_id")
    env = _chat_env(_chat_data_path(data.get("page_state"), sid), sid)
    return jsonify(chat_flow.collect(data, env))


@app.route("/api/chat/stream", methods=["POST"])
def chat_stream():
    """SSE 流式对话：边生成边推 delta，前端逐字渲染。"""
    data = request.get_json(force=True) or {}
    if not (data.get("message") or "").strip():
        return jsonify({"error": "消息为空"}), 400
    print("[对话] 走的是 /api/chat/stream（流式）")
    sid = data.get("session_id")
    env = _chat_env(_chat_data_path(data.get("page_state"), sid), sid)
    return Response(chat_flow.sse(data, env), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _mock_chat_reply(message, ctx):
    t = message
    if not ctx:
        return f"你说「{t[:30]}」呀——这个我懂，不过现在是演示模式，配上 DeepSeek API 我就能好好聊了。"
    m = ctx["metrics"]
    if any(k in t for k in "指标 雷达 六维 五维 得分".split()):
        return f"你的信息熵 {m.get('entropy',0):.2f}、收藏率 {m.get('save_rate',0):.2f}，整体偏茧房型。"
    if any(k in t for k in "方案 破壁 怎么改 行动".split()):
        plan = ctx.get("plan", [])
        if plan:
            _p0 = plan[0]
            _p0 = _p0.get("action") if isinstance(_p0, dict) else _p0
            return f"报告给了 {len(plan)} 条建议，比如：「{_p0}」"
        return "这块还没数据。"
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


def _cn_num(n):
    """章节序号：1→一、2→二…（HTML 版是写死的中文序号，Word 版要跟它对齐）。"""
    return "一二三四五六七八九十"[n - 1] if 1 <= n <= 10 else str(n)


def _dx_title(t):
    """标题加书名号；标题本身带《》时不再套一层。"""
    t = str(t or "").strip()
    return t if ("《" in t or "》" in t) else f"《{t}》"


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

    # 破茧进度：和上一份报告对照。和网页版读同一个 meta.progress，
    # 保证 Word 打印稿和屏幕上的数字一致。
    _prog = meta.get("progress") or {}
    if _prog.get("state"):
        parts.append(_dx_p([_dx_run("破茧进度 · 和上次对照", bold=True, size=24,
                                    color="0F6E56")], before=200, after=60))
        if _prog.get("state") == "baseline":
            parts.append(_dx_bullet("这是第一份基线，下次检测后就能看到前后对照。", size=19))
        else:
            n = int(_prog.get("new_count") or 0)
            parts.append(_dx_bullet(f"多看见了 {n} 个原来没有的入口。", size=19))
            if _prog.get("new_words"):
                parts.append(_dx_bullet("新入口：" + "、".join(str(w) for w in _prog["new_words"]),
                                        size=18, color="374151"))
            if _prog.get("state") == "mismatch":
                parts.append(_dx_bullet(
                    f"上次采 {(_prog.get('prev') or {}).get('days', 0)} 天、"
                    f"这次 {_prog.get('cur_days', 0)} 天，范围差得多，数字只能粗看。",
                    size=17, color="D97706"))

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

    # 「你的茧长什么样」：和网页版同一套证据——先说重复度，再说三件反复看的事，
    # 最后是各时段的实际内容。Word 版是打印稿，标题必须写在纸面上，不能只说「这类内容」。
    evd = meta.get("evidence") or {}
    sec = 2
    if evd:
        parts.append(_dx_p([_dx_run(f"{_cn_num(sec)}、你的茧长什么样", bold=True, size=28)],
                           before=200, after=80))
        total = evd.get("total") or 0
        distinct = evd.get("distinct_titles") or 0
        rep = evd.get("repeat_ratio") or 0
        # 茧房地图：Word 是打印稿，把 8 大类的命中分布逐行写出来，
        # 和网页版同一份数据（_build_html 里算好塞进 meta.bubble）。
        _bub = meta.get("bubble") or {}
        if _bub.get("valid"):
            parts.append(_dx_p([_dx_run("茧房地图：8 个大类里你踩过几类"
                                        "（分母是这次读到的真实标题）",
                                        bold=True, size=20, color="0F8F7E")],
                               before=80, after=30))
            for r in (_bub.get("rows") or []):
                n = int(r.get("n") or 0)
                mark = ("空白 · 0 次命中" if not n else
                        f'{n} 次 · {float(r.get("share") or 0) * 100:.0f}%')
                parts.append(_dx_bullet(f'{r.get("group", "")}：{mark}',
                                        size=17, color="666666"))
            parts.append(_dx_p([_dx_run(
                f'茧房浓度 {int(_bub.get("narrow") or 0)}/100；'
                f'{int(_bub.get("blank") or 0)} 类一次都没出现。'
                '资源池已改成「空白大类优先」：先给原来没有的入口，'
                '不是把观看记录再照一遍给你。', size=18, color="374151")],
                after=60))
        if total and distinct:
            if rep >= 0.35:
                lead = (f"{total} 条记录，只有 {distinct} 个不同的标题——"
                        f"平均每个标题你看了 {total / distinct:.1f} 遍。")
            else:
                lead = f"{total} 条记录，覆盖 {distinct} 个不同标题，摊得比较开。"
            parts.append(_dx_p([_dx_run(lead, size=20, color="374151")], after=60))

        for i, c in enumerate([x for x in (evd.get("topic_clusters") or [])
                               if (x.get("share") or 0) >= 0.05][:3], 1):
            head = (f'{c.get("name","")}　{c.get("n",0)} 条 · {(c.get("share") or 0)*100:.0f}%'
                    + (f'　{evd.get("days_span") or 0} 天里有 {c.get("days",0)} 天出现'
                       if evd.get("days_span") else ""))
            parts.append(_dx_p([_dx_run(f"{i}. ", bold=True, size=20, color="0F8F7E"),
                                _dx_run(head, bold=True, size=21)], before=80, after=20))
            for t in (c.get("titles") or [])[:3]:
                parts.append(_dx_bullet(_dx_title(t), size=18, color="374151"))
            au = [a for a in (c.get("authors") or []) if a]
            if au:
                who = (f"全部来自同一个人：{au[0]}" if c.get("author_n") == 1
                       else "主要来自：" + "、".join(au[:2]))
                parts.append(_dx_p([_dx_run(who, size=17, color="B45309")], after=30))

        slots = evd.get("hour_slots") or []
        if slots:
            parts.append(_dx_p([_dx_run("几点在看什么", bold=True, size=20, color="374151")],
                               before=100, after=30))
            for s in slots:
                parts.append(_dx_bullet(f'{s.get("slot","")}：{s.get("n",0)} 条'
                                        f'（{s.get("cat","")} {s.get("cat_n",0)} 条）', size=19))

        clusters = [x for x in (evd.get("topic_clusters") or []) if (x.get("share") or 0) >= 0.05]
        if clusters and slots:
            cover = sum(x.get("n", 0) for x in clusters[:3])
            names, seen = [], set()
            for x in clusters[:3]:
                for a in (x.get("authors") or []):
                    if a and a not in seen:
                        seen.add(a)
                        names.append(a)
            big = max(slots, key=lambda s: s.get("n", 0))
            if cover >= total * 0.5 and names:
                parts.append(_dx_p([_dx_run(
                    f'所以你的茧不是「爱看{clusters[0].get("cats", ["某一类"])[0]}」这种笼统说法——'
                    f'是 {len(names)} 个人、{len(clusters[:3])} 种东西，在 {big.get("slot","")} '
                    f'反复出现，占了你这 {total} 条里的 {cover} 条。', size=20, color="0F172A")],
                    before=100, after=60))
        sec += 1

    # 茧型诊断：Word 版按四段排开，不要糊成一大段——否则导出来又变成「一堆字」
    pp = meta.get("psych_parts") or {}
    if pp.get("TYPE"):
        parts.append(_dx_p([_dx_run(f"{_cn_num(sec)}、茧型诊断", bold=True, size=28)],
                           before=200, after=80))
        parts.append(_dx_p([_dx_run("你的茧型：", size=20, color="666666"),
                            _dx_run(pp["TYPE"], bold=True, size=30, color="0F8F7E")], after=80))
        for key, label in (("FINDING", "数据里最反常的一条"), ("COST", "它在让你失去什么"),
                           ("MISMATCH", "你说的和数据哪里不一样"), ("TURN", "今晚先做这一件")):
            if pp.get(key):
                parts.append(_dx_p([_dx_run(label, bold=True, size=18, color="0F8F7E")],
                                   before=100, after=20))
                parts.append(_dx_p([_dx_run(pp[key], size=21)], after=80))
    else:
        parts.append(_dx_p([_dx_run(f"{_cn_num(sec)}、心理画像（Agent 解读）", bold=True, size=28)],
                           before=200, after=80))
        parts.append(_dx_p([_dx_run(meta.get("psych", ""), size=21)], after=120))
    sec += 1

    parts.append(_dx_p([_dx_run(f"{_cn_num(sec)}、破壁方案（可直接照做）", bold=True, size=28)],
                       before=200, after=80))
    for i, p in enumerate((meta.get("plan") or []), 1):
        # 报告里的动作可能是 {"action":…, "why":…}（模型有时这么给），
        # 直接塞进 _dx_run 会打出字典源码；这里拆成主句 + 依据两句。
        if isinstance(p, dict):
            _act = str(p.get("action") or p.get("do") or p.get("动作") or "").strip()
            _why = str(p.get("why") or p.get("原因") or p.get("理由") or "").strip()
        else:
            _act, _why = str(p or "").strip(), ""
        parts.append(_dx_p([_dx_run(f"{i}. ", bold=True, size=21, color="0F8F7E"),
                            _dx_run(_act, size=21)], after=50))
        if _why:
            parts.append(_dx_p([_dx_run(f"　　{_why}", size=19, color="666666")], after=50))
    if meta.get("check"):
        parts.append(_dx_p([_dx_run("怎么知道这四条有没有用", bold=True, size=20, color="92400E")],
                           before=140, after=30))
        parts.append(_dx_p([_dx_run(meta["check"], size=21)], after=100))
    if meta.get("method"):
        parts.append(_dx_p([_dx_run("判断一条内容值不值得花时间", bold=True, size=20, color="0F8F7E")],
                           before=140, after=30))
        for i, x in enumerate(meta["method"], 1):
            parts.append(_dx_p([_dx_run(f"{i}. ", bold=True, size=20, color="0F8F7E"),
                                _dx_run(x, size=20)], after=40))
    # 资源池：报告里唯一的内容出口。Word 版把链接写成纯文本，打印出来也能抄。
    pool = meta.get("pool") or []
    pool_n = sum(len(g.get("items") or []) for g in pool)
    if pool and pool_n >= 6:
        sec += 1
        parts.append(_dx_p([_dx_run(f"{_cn_num(sec)}、资源池：{len(pool)} 组关键词，{pool_n} 条",
                                    bold=True, size=28)], before=200, after=60))
        parts.append(_dx_p([_dx_run("这是一张按你给的关键词摊开的地图——默认不是「最熟的先来」，"
                                    "而是「没碰过的先来」：空白大类排在前，每栏再按"
                                    "茧外 → 半步 → 茧内排，每栏都写了为什么算破茧。"
                                    "一栏一个词，栏里的视频标题都真的出现这个词，"
                                    "每一栏都留在自己的类目里，不跨领域、不借别处的内容凑数。"
                                    "标「B站·本轮」的是这一轮"
                                    "现场调 B 站公开搜索接口抓回来的，过了标题实词 / 分区 / 播放 / "
                                    "原创号 / 反垃圾那套筛子；标「B站·补位库」的取自随包真实"
                                    "视频快照（更早用同批词真抓过的 B 站视频，带真实 BV 号、播放、"
                                    "收藏、发布时间），在断网或窄词搜空时补足，同样只认标题命中，"
                                    "不是模型编的名字。",
                                    size=18, color="666666")], after=60))
        parts.append(_dx_p([_dx_run("资源从哪来：这一轮用同一批关键词搜了 B 站和抖音两个平台。"
                                    "B 站条目是现场调公开搜索接口抓的（标「B站·本轮」）或随包真实"
                                    "视频快照补的位（标「B站·补位库」）；抖音条目是在抖音页面自己的"
                                    "上下文里读搜索结果（标「抖音·站内搜索」），不读收藏 / 观看历史，"
                                    "也不伪造请求签名。软件会自动拉起一个独立 profile 的 Chrome/Edge，"
                                    "首次在窗口里登录一次抖音后长期复用，登录态只留本机、不随包分发；"
                                    "没连上就只出 B 站内容，不编造。抖音条目与 B 站按同一套词归类，"
                                    "标题必须真的出现该词，并过时长 / 点赞 / 反整活、反游戏实况、"
                                    "反带货、反平台活动投稿筛子，"
                                    "对不上词的一律丢掉，不单独成块、不为凑数硬塞。",
                                    size=16, color="888888")], after=60))
        # 与 HTML 报告共用同一句资源池导语
        _anchor = str(meta.get("anchor_text") or "")
        if _anchor:
            parts.append(_dx_p([_dx_run(_anchor, size=18, color="0F8F7E")], after=60))
        # 破茧起点：HTML 版那三张卡在 Word 里压成三条能抄下来的清单。
        _starts = meta.get("starts") or []
        if _starts:
            parts.append(_dx_p([_dx_run("先走这三步（都来自记录里没出现过的方向）",
                                        bold=True, size=20, color="0F8F7E")],
                               before=100, after=30))
            for i, s in enumerate(_starts, 1):
                parts.append(_dx_bullet(
                    f'{i}. 「{s.get("word", "")}」（{s.get("group", "")} · '
                    f'{s.get("zone_label", "")}）：{s.get("why", "")} '
                    f'先看 {s.get("title", "")}　{s.get("url", "")}',
                    size=17, color="555555"))
        # 与 HTML 版同一份「8 大类 → 关键词 → 该词的真实视频」编排，Word 里压成清单
        _tree = meta.get("pool_tree") or []
        if _tree:
            parts.append(_dx_p([_dx_run("兴趣分类：按你给的词分成 8 类，"
                                        "空白大类排在前，括号里标这一栏离茧有多远",
                                        bold=True, size=20, color="0F8F7E")], before=80, after=30))
            for br in _tree:
                bits = []
                for t in (br.get("tags") or []):
                    n_it = len(t.get("items") or [])
                    bits.append(f'{t.get("tag", "")}（{n_it} 条视频 · '
                                f'{t.get("zone_label", "未判定")}）')
                sugs = br.get("suggest") or []
                if sugs:
                    words = [str(x.get("word") or "") if isinstance(x, dict) else str(x)
                             for x in sugs]
                    bits.append("还没碰过：" + "、".join(w for w in words if w))
                if bits:
                    parts.append(_dx_bullet(f'{br.get("group", "")}：' + "；".join(bits),
                                            size=17, color="555555"))
        # 与 HTML 版一致（2026-11-15）：抖音条目按关键词挂在各自那一栏里，
        # 和 B 站条目并列；不再单独提前成「抖音·关键词搜索」大锅。
        for g in (pool or []):
            parts.append(_dx_p([_dx_run(f'{g.get("label", "")}（{len(g.get("items") or [])} 位）',
                                        bold=True, size=21, color="0F8F7E")],
                               before=100, after=30))
            for it in g.get("items") or []:
                v = it.get("video") or {}
                bits = []
                if it.get("fans_text"):
                    bits.append(f'粉丝 {it["fans_text"]}')
                if v.get("duration"):
                    bits.append(v["duration"])
                if v.get("play_text"):
                    bits.append(f'{v["play_text"]}播放')
                if v.get("fav_rate"):
                    bits.append(f'收藏率 {v["fav_rate"] * 100:.1f}%')
                if it.get("dy"):
                    _src = "[抖音·站内搜索] "
                elif it.get("seed"):
                    _src = "[B站·补位库] "
                else:
                    _src = "[B站·本轮] "
                if (v.get("extra") or "") and " · ".join(bits) == "":
                    bits.append(v["extra"])
                parts.append(_dx_p([_dx_run(f'{it.get("who", "")}　', bold=True, size=19),
                                    _dx_run(_src + " · ".join(bits),
                                            size=16, color="0F8F7E")], after=10))
                parts.append(_dx_p([_dx_run(_dx_title(v.get("title", "")), size=18, color="374151")],
                                   after=10))
                if v.get("url"):
                    parts.append(_dx_p([_dx_run(v["url"], size=15, color="2563EB")], after=40))

    parts.append(_dx_p([_dx_run("Viewsprouter · 信息茧房检测 Agent · 本报告由 Agent 自主拆解步骤、调用工具生成",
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


@app.route("/api/bilibili/live/collect", methods=["POST"])
def bilibili_live_collect():
    """B站采集：CDP 驱动用户自己的浏览器（不装插件、不要 cookie）。

    和 /api/douyin/live/collect 同一套路：在 bilibili.com 页面里 fetch，
    登录态由浏览器自动带上，cookie 全程不出浏览器。
    """
    import importlib
    import bili_live
    try:
        # 采集脚本改完不必重启后端：重启会断开浏览器调试会话，用户又得去勾一次授权。
        # 这里每次调用重新加载一次源文件（毫秒级，无副作用）。
        bili_live = importlib.reload(bili_live)
    except Exception as _e:
        print(f"[B站·直采] 重载采集模块失败（继续用已加载版本）：{_e}")
    body = request.get_json(silent=True) or {}
    try:
        days = int(body.get("days") or 0)
    except (TypeError, ValueError):
        days = 0
    # 采到的记录归当前这条对话：前端每次请求都带 session_id，
    # 这样在 A 对话采的数据不会被 B 对话拿去出报告。
    sid = body.get("session_id")

    douyin_live.set_progress(3, "connect", "正在连接浏览器…")
    try:
        # 和 Agent 侧共用同一条采集链路（内置浏览器 → 用户浏览器 → IE 直连），
        # 这样「点按钮采的」和「Agent 采的」不会给出两种不同的诊断。
        rows, err, info = _bili_collect_raw(days, body.get("browser"), mod=bili_live)
    except Exception as e:
        print(f"[B站·直采] 异常：{e}")
        douyin_live.finish_progress(False, f"采集异常：{e}")
        return jsonify({"ok": False, "error": f"采集异常：{e}"})

    if err:
        print(f"[B站·直采] 失败：{err}")
        douyin_live.finish_progress(False, err)
        payload = {"ok": False, "error": err}
        payload.update(info or {})
        return jsonify(payload)

    csv_rows = _bili_rows(rows, [])
    if not csv_rows:
        douyin_live.finish_progress(False, "0 条")
        return jsonify({"ok": False, "error": "这次没采到记录（这个时间范围内可能没有观看历史）",
                        **(info or {})})

    path = _write_bili_csv(csv_rows, sid)
    span = _span_text(rows)
    douyin_live.set_progress(100, "done", f"B站采集完成：{len(csv_rows)} 条")
    douyin_live.finish_progress(True, f"B站采集完成：{len(csv_rows)} 条")
    _mark_activity("B站直采", len(csv_rows))
    print(f"[B站·直采] 入库 {len(csv_rows)} 条，跨度 {span}")
    return jsonify({
        "ok": True,
        "count": len(csv_rows),
        "history_count": len(rows),
        "fav_count": 0,
        "span": span,
        "path": path,
        "username": (info or {}).get("uname", ""),
        "days": (info or {}).get("days", days),
        "browser": (info or {}).get("browser", ""),
    })


IMPORT_REQUIRED = ["title", "platform", "category", "duration_sec", "watched_sec",
                   "watched_at", "liked", "saved", "finished"]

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
        # 导入的 CSV 常有 category 空列。旧版一律记「其他」，于是再多样的数据
        # 在报告里也顶着一堆「其他」。标题里带着可识别的实词，先用六类词表认一遍，
        # 认不出才落「其他」——比无条件记「其他」更接近真实兴趣分布。
        cat = _clean_text(r.get("category"))
        if not cat:
            cat = douyin_import.classify([], title) or "其他"
        rows.append({
            "title": title,
            "platform": _clean_text(r.get("platform")) or "导入",
            "category": cat,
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


def _ingest(text, label, session_id=None):
    """把一份记录文本（CSV/JSON）落盘并注册为当前数据源。

    扫码采集和文件导入共用这一条链路，保证两条入口的分析结果完全一致。
    返回 (payload, error, stats)；stats 是给采集状态机看的精简版。

    session_id：落到这条对话自己的目录，不与其它对话共用同一个 CSV。
    """
    rows, err, meta = _parse_import(text)
    if err:
        print(f"[导入] 失败：{err}")
        return None, err, {}

    folder = data_dir_for(session_id)
    path = os.path.join(folder, "imported_records.csv")
    import csv as _csv
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = _csv.DictWriter(fh, fieldnames=BILI_CSV_COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    samples_for(session_id)["imported"] = path
    _purge_derived("imported_records", folder=folder)   # 同上：新采集进来，旧范围副本作废

    # 与 _span_text 同口径：按完整时刻算真实覆盖时长（向上取整），不数自然日
    stamps = sorted(str(r.get("watched_at") or "")[:19] for r in rows if r.get("watched_at"))
    span = ""
    if stamps:
        try:
            t1 = datetime.datetime.strptime(stamps[0], "%Y-%m-%d %H:%M:%S")
            t2 = datetime.datetime.strptime(stamps[-1], "%Y-%m-%d %H:%M:%S")
            secs = max(0, int((t2 - t1).total_seconds()))
            days = max(1, (secs + 86399) // 86400)
            span = f"{days} 天（{stamps[0][:10]} ~ {stamps[-1][:10]}）"
        except ValueError:
            span = ""
            stamps = []
    cats = _cat_list(rows)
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
    payload, err, stats = _ingest(json.dumps(d, ensure_ascii=False), "抖音扫码采集",
                                  d.get("session_id"))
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
    payload, err, info = _douyin_collect_raw(days, browser_id)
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
    stats_rows, err2, stats = _ingest(json.dumps(payload, ensure_ascii=False), "抖音浏览器采集",
                                      d.get("session_id"))
    if err2:
        douyin_live.finish_progress(False, str(err2)[:120])
        return jsonify({"ok": False, "error": err2, **info})
    douyin_live.finish_progress(True, "采集完成：%d 条" % stats.get("count", 0))
    print(f"[抖音·实时] {info.get('browser')}：{stats.get('count')} 条入队")
    return jsonify({"ok": True, **info, **stats})


@app.route("/api/resource-feedback", methods=["GET", "POST"])
def resource_feedback_api():
    """资源「有用/没用」反馈：按会话隔离，只影响下次推荐顺序。

    前端在报告 iframe 里调这个接口（同源，cookie/会话 id 由 URL 带上）。
    写失败一律回 ok=false，不抛异常打断界面。
    """
    from tools import resource_feedback as RF
    body = request.get_json(silent=True) or {}
    sid = _sid(body.get("session_id") or request.args.get("session_id"))
    if request.method == "GET":
        return jsonify({"ok": True, "votes": RF.load(WORKSPACE, sid)})
    ok, state = RF.set_vote(WORKSPACE, sid,
                            body.get("key"), body.get("vote"))
    return jsonify({"ok": ok, "state": state,
                    "error": "" if ok else "反馈未保存（key 或选项无效）"})


@app.route("/api/collect/progress")
def collect_progress():
    """采集进度：前端在等待采集返回期间轮询这个接口画进度条。"""
    return jsonify(douyin_live.get_progress())


# ---------------------------------------------------------------------------
# 内置示例数据：机器上只有 IE、没有可驱动的浏览器时的兜底数据源。
#
# 为什么需要它：自动采集靠 CDP 驱动用户自己的 Chromium 浏览器（Edge / Chrome），
# 只有 IE 的机器上根本连不上，采集必然失败。此时给用户一条「一键载入示例数据」的
# 路，整条检测/报告链路就能当场跑完，而不是卡在采集那一步。
# 明确标注为「示例数据」，不冒充用户本人的观看记录。
# ---------------------------------------------------------------------------
DEMO_FILES = {
    "cocoon": ("demo_cocoon.csv", "茧房型示例（同类内容反复推送）"),
    "balanced": ("demo_balanced.csv", "均衡型示例（话题比较分散）"),
}


def _bundled_sample_dir():
    """内置示例数据目录：开发态在仓库根 samples/，打包后在 exe 解包根 samples/。"""
    cands = []
    base = getattr(sys, "_MEIPASS", "") or ""
    if base:
        cands.append(os.path.join(base, "samples"))
    cands.append(os.path.join(os.path.dirname(HERE), "samples"))
    cands.append(os.path.join(HERE, "samples"))
    for d in cands:
        if d and os.path.isdir(d):
            return d
    return ""


def _browser_probe():
    """本机有没有「能被 CDP 驱动」的浏览器 —— 只用来决定走哪条采集路。

    注意：这**不是**「能不能采集」的判定。返回 False 只代表「浏览器自动化那条路
    不通」，采集会改走 bili_api（从 IE 的 cookie 库取登录态直连接口）。
    只有在两条路都不通时，才轮到提示用户去登录。

    返回 (ok, 人话原因)。
    """
    try:
        import douyin_live as _dl
        browsers = _dl.find_browsers()
    except Exception as e:                                    # 探测本身出错也不该拖住任务
        return False, "浏览器探测失败（%s）" % str(e)[:60]
    if not browsers:
        return False, "没找到 Edge / Chrome（本机只有 IE）"
    if not any(b.get("debugging") for b in browsers):
        return False, "浏览器没打开远程调试（edge://inspect 里勾「允许远程调试」）"
    return True, ""


@app.route("/api/demo/load", methods=["POST"])
def demo_load():
    """把内置示例数据入库，注册成当前会话的数据源。

    走的是和「导入 CSV」完全相同的 _ingest 链路（同一份解析、同一份落盘、同一套统计），
    所以示例数据能跑通的东西，真实导入的数据一定也能跑通。
    """
    body = request.get_json(silent=True) or {}
    sid = _sid(body.get("session_id") or request.args.get("session_id"))
    kind = str(body.get("kind") or "cocoon").lower()
    fname, label = DEMO_FILES.get(kind, DEMO_FILES["cocoon"])
    folder = _bundled_sample_dir()
    if not folder:
        return jsonify({"ok": False,
                        "error": "这个安装包里没有内置示例数据（samples 目录缺失）"}), 404
    path = os.path.join(folder, fname)
    if not os.path.isfile(path):
        return jsonify({"ok": False, "error": "示例数据文件缺失：%s" % fname}), 404
    try:
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
    except Exception as e:
        return jsonify({"ok": False, "error": "示例数据读取失败：%s" % e}), 500
    payload, err, stats = _ingest(text, "内置示例数据", sid)
    if err:
        return jsonify({"ok": False, "error": err}), 400
    payload.update({"ok": True, "sample": "imported", "kind": kind, "label": label})
    print("[示例] 已载入 %s：%s 条（会话 %s）" % (fname, stats.get("count"), sid))
    return jsonify(payload)


@app.route("/api/env-check")
def env_check():
    """给我自己看的体检：本机能不能自动采集、有没有现成数据、示例数据在不在。

    前端拿它决定「要不要在一开始就提示用示例数据」，省得用户盯着进度条猜。
    现在还要回答一个新问题：**只有 IE 的机器能不能采** —— 能，只要 IE 里登录过。
    """
    ok_browser, why = _browser_probe()
    sid = _sid(request.args.get("session_id"))
    table = samples_for(sid)
    has_data = any(os.path.exists(p) and os.path.getsize(p) > 0 for p in table.values())
    folder = _bundled_sample_dir()
    demo = bool(folder) and all(
        os.path.isfile(os.path.join(folder, fn)) for fn, _ in DEMO_FILES.values())

    # IE 登录态：有浏览器自动化就不必问；没有才需要这条路兜底
    ie_login = False
    dy_login = False
    try:
        import ie_cookie
        ie_login = ie_cookie.has_bili_login()
    except Exception as e:
        print(f"[env-check] 读 IE cookie 失败：{e}")
    try:
        import douyin_api
        dy_login = douyin_api.has_login()
    except Exception as e:
        print(f"[env-check] 读 IE 里的抖音登录态失败：{e}")

    # 内置浏览器：只有 IE 的机器靠它「真登录、真采集」，所以体检里要说清楚它在不在
    builtin = {"bundled": False, "installed": False, "running": False,
               "bili_login": False, "douyin_login": False}
    try:
        import portable_browser
        builtin["bundled"] = bool(portable_browser.bundled())
        builtin["installed"] = bool(portable_browser.installed())
        if builtin["installed"] and portable_browser.running():
            builtin["running"] = True
            builtin["bili_login"] = bool(portable_browser.bili_logged_in())
            builtin["douyin_login"] = bool(portable_browser.douyin_logged_in())
    except Exception as e:
        print(f"[env-check] 内置浏览器状态读取失败：{e}")

    return jsonify({"ok": True, "has_chromium": bool(ok_browser), "browser_reason": why,
                    "ie_login": bool(ie_login),
                    "douyin_login": bool(dy_login),
                    "builtin_browser": builtin,
                    "can_collect": bool(ok_browser) or bool(ie_login) or builtin["bundled"],
                    "can_collect_douyin": (bool(ok_browser) or bool(dy_login)
                                           or builtin["bundled"]),
                    "has_data": has_data, "demo_available": demo,
                    "login_url": "https://passport.bilibili.com/login",
                    "douyin_login_url": "https://www.douyin.com/"})


@app.route("/api/douyin/browser/open", methods=["POST"])
def douyin_browser_open():
    """启动随包携带的便携 Chromium，让用户在里面扫码登录。

    为什么不用 IE：抖音/B站 网页版都是现代前端，IE11 打开是白屏，在 IE 里根本登不上。
    所以「只有 IE 的机器」要真采，只能把浏览器一起带上——浏览器由程序带着走，
    登录态存在它自己的 profile 里，下次不用再扫。首次需要解压（约 80MB，10–30 秒）。

    body.platform 决定打开哪个站：douyin（默认）/ bilibili。
    """
    body = request.get_json(silent=True) or {}
    plat = str(body.get("platform") or request.args.get("platform") or "douyin").lower()
    is_bili = plat.startswith("bili")
    url = "https://www.bilibili.com/" if is_bili else "https://www.douyin.com/"
    try:
        import portable_browser
        if not portable_browser.bundled():
            return jsonify({"ok": False,
                            "error": "安装包里没有内置浏览器（_browser/chrome.tar.xz 缺失）"}), 404
        ok, msg = portable_browser.ensure_running(url)
        print(f"[内置浏览器] {msg}")
        if not ok:
            return jsonify({"ok": False, "error": msg}), 500
        # 用户点了平台按钮，窗口必须到最前面 —— 否则 IE 全屏挡着，看起来像没反应
        portable_browser.focus_page()
        return jsonify({"ok": True, "running": True, "platform": plat,
                        "logged_in": bool(portable_browser.logged_in(plat)),
                        "detail": portable_browser.describe()})
    except Exception as e:
        return jsonify({"ok": False, "error": "启动内置浏览器失败：%s" % e}), 500


@app.route("/api/douyin/browser/status")
def douyin_browser_status():
    """前端轮询：内置浏览器起来没、对应平台登录了没（登录后自动开始采集）。

    ?platform=bilibili 时查 B站 的登录态（SESSDATA），默认查抖音。
    """
    plat = str(request.args.get("platform") or "douyin").lower()
    try:
        import portable_browser
        running = bool(portable_browser.running())
        return jsonify({"ok": True, "platform": plat,
                        "bundled": bool(portable_browser.bundled()),
                        "installed": bool(portable_browser.installed()),
                        "running": running,
                        "logged_in": bool(portable_browser.logged_in(plat)) if running else False,
                        "detail": portable_browser.describe(),
                        "extract": portable_browser.extract_state()})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/ie-login/open", methods=["POST"])
def ie_login_open():
    """用 IE 打开登录页 —— 只有 IE 的机器上，这是拿到登录态的唯一入口。

    不需要用户理解 cookie、不需要远程调试：在 IE 里登录一次，SESSDATA / sessionid
    就会落到 IE 自己的 cookie 库里，采集端读出来直接用。platform 支持 bilibili / douyin。
    """
    try:
        import ie_cookie
        body = request.get_json(silent=True) or {}
        plat = str(body.get("platform") or "bilibili").lower()
        default_url = ("https://www.douyin.com/" if plat == "douyin"
                       else "https://passport.bilibili.com/login")
        url = body.get("url") or default_url
        launched = ie_cookie.open_ie(url)
        print(f"[IE登录] 打开 {url} → {'成功' if launched else '失败'}")
        if not launched:
            return jsonify({"ok": False, "error": "没能启动 IE，请手动打开浏览器访问 %s" % url}), 500
        return jsonify({"ok": True, "url": url, "platform": plat})
    except Exception as e:
        return jsonify({"ok": False, "error": "启动 IE 失败：%s" % e}), 500


@app.route("/api/ie-login/check")
def ie_login_check():
    """用户说「我登录好了」之后，确认登录态是否真的落到 IE 的 cookie 库里。

    两个平台都查：前端只问一次就能知道该开哪条采集路（不用让用户为两个平台各点一遍）。
    """
    try:
        import ie_cookie
        ck = ie_cookie.bili_cookies()
        names = sorted(ck)
        dy_ck, dy_names, dy_detail = {}, [], ""
        try:
            import douyin_api
            dy_ck = douyin_api.cookies()
            dy_names = sorted(dy_ck)
            dy_detail = douyin_api.describe()
        except Exception as e:
            print(f"[IE登录] 抖音登录态检查失败：{e}")
        print(f"[IE登录] 检查结果：B站 {names or '无'} / 抖音 {dy_names or '无'}")
        plat = str(request.args.get("platform") or "").lower()
        if plat == "douyin":
            logged = bool(dy_ck)
            return jsonify({"ok": True, "logged_in": logged, "names": dy_names,
                            "platform": "douyin", "detail": dy_detail or ie_cookie.describe(),
                            "bilibili_logged_in": bool(ck), "douyin_logged_in": bool(dy_ck)})
        return jsonify({"ok": True, "logged_in": bool(ck), "names": names,
                        "detail": ie_cookie.describe(),
                        "bilibili_logged_in": bool(ck), "douyin_logged_in": bool(dy_ck),
                        "douyin_names": dy_names})
    except Exception as e:
        return jsonify({"ok": False, "error": "检查登录态失败：%s" % e}), 500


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


def _client_ts():
    """从请求里取客户端时间戳（毫秒）。前端 alive/shutdown 都带 ts，用于丢弃迟到消息。"""
    try:
        raw = request.values.get("ts") or (request.get_json(silent=True) or {}).get("ts")
        return float(raw) if raw is not None else 0.0
    except (TypeError, ValueError):
        return 0.0


@app.route("/api/alive", methods=["POST"])
def alive():
    """心跳：页面加载 + 每 4 秒一次。取消即将退出，并记录最新的客户端时间戳。"""
    ts = _client_ts()
    now = time.time()
    with _EXIT_LOCK:
        if ts >= _EXIT_STATE["last_ts"]:   # 迟到的旧心跳不覆盖新状态
            _EXIT_STATE["last_ts"] = ts
            _EXIT_STATE["deadline"] = 0.0
        _EXIT_STATE["last_alive"] = now
    return jsonify({"ok": True})


@app.route("/api/shutdown", methods=["POST"])
def shutdown():
    """浏览器关闭时 pagehide+sendBeacon 触发。只有比心跳更新的 ts 才安排退出。"""
    ts = _client_ts()
    now = time.time()
    with _EXIT_LOCK:
        # 关键：刷新时旧页面的 shutdown 会晚于新页面 alive 到达，
        # 它的 ts 更小，这里直接忽略，避免误设退出定时。
        if ts > _EXIT_STATE["last_ts"]:
            _EXIT_STATE["last_ts"] = ts
            _EXIT_STATE["deadline"] = now + 12.0   # 放宽到 12 秒，给慢机器/后台标签页留余量
    return jsonify({"ok": True})


def _exit_watchdog():
    """后台线程：shutdown 定时到点，或心跳超时（防 sendBeacon 丢失），才结束进程。"""
    while True:
        time.sleep(0.5)
        now = time.time()
        with _EXIT_LOCK:
            d = _EXIT_STATE["deadline"]
            last = _EXIT_STATE["last_alive"]
            started = _EXIT_STATE["started"]
        # 正常关闭：收到 shutdown 且无人再心跳
        if d and now >= d:
            print("[自动退出] 浏览器已关闭，后端进程退出")
            os._exit(0)
        # 兜底：sendBeacon 没送到时，运行满 90 秒后长时间无心跳才退出。
        # 原来是 30 秒，和浏览器的后台节流冲突：把窗口切到旁边、标签页进后台后，
        # setInterval 会被节流甚至冻结，4 秒心跳一停，30 秒一到就把自己杀了，
        # 用户切回来看到「连不上本机服务」——日志里大量「心跳超时」就是这么来的。
        # 放宽到 5 分钟：足够扛住后台冻结，又不会让真关掉的常驻进程永远留着。
        # 注意「页面真关了」走上面 shutdown 那条（12 秒），不受这里影响。
        if now - started > 90 and now - last > 300:
            print("[自动退出] 心跳超时（5 分钟无心跳），后端进程退出")
            os._exit(0)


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
    sid = (request.get_json(silent=True) or {}).get("session_id")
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
        result, err, stats = _ingest(text, item["name"], sid)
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


def _tag_report_session(rid, session_id=None):
    """给报告元数据打上「属于哪条对话」的标记。

    报告文件本身留在 WORKSPACE 根（rid 唯一，不会撞名），但元数据要记住归属，
    否则 /api/reports 分不清这份报告是哪条对话生成的，新对话会看到旧报告。
    """
    if not rid:
        return
    p = os.path.join(WORKSPACE, str(rid) + ".json")
    if not os.path.exists(p):
        return
    try:
        with open(p, encoding="utf-8") as f:
            meta = json.load(f) or {}
        meta["session_id"] = _sid(session_id)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, default=str)
        os.replace(tmp, p)
    except Exception as e:
        print(f"[会话] 报告归属标记失败（不影响报告本身）：{e}")


def _report_owner(rid):
    """某份报告属于哪条会话；没有标记的老报告返回空串。"""
    p = os.path.join(WORKSPACE, str(rid) + ".json")
    try:
        with open(p, encoding="utf-8") as f:
            meta = json.load(f) or {}
    except Exception:
        return ""
    owner = meta.get("session_id")
    return _sid(owner) if owner else ""


def _report_belongs_to(rid, session_id=None):
    """报告是否属于这条会话。

    改造前的报告没有 session_id 字段：只在「不传会话」的老通道（default）里算数，
    这样新对话不会把它们当成自己的成果端出来。
    """
    owner = _report_owner(rid)
    if not owner:
        return _sid(session_id) == "default"
    return owner == _sid(session_id)


@app.route("/api/reports")
def list_reports():
    """历史报告列表（按生成时间倒序）。

    为什么要这个：用户经常「先看 7 天、再看 30 天」，两份报告要能来回切着看。
    以前界面上只留最近一份，旧报告文件其实还在 workspace 里，但用户找不到。

    会话隔离：传 session_id 时只列这条对话生成的报告（前端总会传）。
    不带 session_id 的调用（脚本 / 老页面）保持原样，列全部。
    """
    want = request.args.get("session_id")
    sid = _sid(want) if want is not None else ""
    try:
        names = os.listdir(WORKSPACE)
    except OSError:
        names = []
    items = []
    for fn in names:
        # 每份报告会同时落一个 -poster.html（A4 摘要海报）。它是同一份检测的
        # 附属物，不该在历史列表里占一格，否则列表会平白多出一倍条目。
        if not fn.endswith(".html") or fn.endswith("-poster.html"):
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
        if sid and _sid(meta.get("session_id")) != sid:
            # 没打标记的老报告：会话隔离后不再出现在任何对话的列表里
            # （文件还在磁盘上，没有被删；只是不再被当作本对话的成果）。
            continue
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

    只报这条对话自己的东西：别的对话采过的数据不该在这个对话的「清空前提醒」里出现。
    """
    sid = request.args.get("session_id")
    folder = data_dir_for(sid)
    out = {"has": False, "files": [], "rows": {}}
    for fname in ("bilibili_records.csv", "imported_records.csv"):
        p = os.path.join(folder, fname)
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
        for fn in os.listdir(folder):
            if _LASTD_RE.match(fn) or fn.endswith(".csv.bak"):
                out["derived"] += 1
        for fn in os.listdir(WORKSPACE):
            if not (fn.endswith(".html") and not fn.endswith("-poster.html")
                    and _REPORT_ID_RE.match(fn[:-5])):
                continue
            if not _report_belongs_to(fn[:-5], sid):
                continue
            out["reports"] += 1
    except OSError:
        pass
    # 根目录（default）还留着哪些数据：本对话没数据时，前端用来提示「沿用上次导入」。
    shared = {"has": False, "rows": 0, "sample": ""}
    if os.path.normpath(folder) != os.path.normpath(WORKSPACE):
        for key, fname in (("imported", "imported_records.csv"),
                           ("bilibili", "bilibili_records.csv")):
            p = os.path.join(WORKSPACE, fname)
            if not (os.path.exists(p) and os.path.getsize(p) > 0):
                continue
            n = 0
            try:
                with open(p, encoding="utf-8-sig") as fh:
                    n = max(0, sum(1 for _ in fh) - 1)
            except Exception:
                n = 0
            if n > shared["rows"]:
                shared = {"has": True, "rows": n, "sample": key}
    out["shared"] = shared
    return jsonify(out)


@app.route("/api/report/<rid>", methods=["DELETE", "POST"])
def delete_report(rid):
    """删除一条历史报告（右键菜单用）。

    安全边界（复用现有规则，不新造一套）：
      · rid 必须匹配 _REPORT_ID_RE，挡住 ../ 之类的路径穿越；
      · 必须属于这条对话，A 对话不能删 B 对话的报告；
      · 只删报告派生物：html / json / -poster.html，
        绝不动采集 CSV、资源反馈、历次档案（那些是别的功能的数据）。
    """
    sid = _sid((request.get_json(silent=True) or {}).get("session_id")
               or request.args.get("session_id"))
    if not _REPORT_ID_RE.match(str(rid or "")):
        return jsonify({"ok": False, "error": "报告编号不合法"}), 400
    if not _report_belongs_to(rid, sid):
        return jsonify({"ok": False, "error": "这份报告不属于当前对话"}), 403
    removed = []
    for name in (f"{rid}.html", f"{rid}.json", f"{rid}-poster.html"):
        p = os.path.join(WORKSPACE, name)
        try:
            if os.path.exists(p):
                os.remove(p)
                removed.append(name)
        except OSError:
            pass
    return jsonify({"ok": True, "removed": removed, "rid": rid})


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
    sid = body.get("session_id")
    table = samples_for(sid)
    folder = data_dir_for(sid)
    removed = []

    if "records" in cats:
        for key, needle in (("bilibili", "bilibili_records"), ("imported", "imported_records")):
            p = table.get(key)
            if p and os.path.exists(p) and needle in os.path.basename(p):
                try:
                    os.remove(p)
                    removed.append(os.path.basename(p))
                    print(f"已删除用户数据：{p}")
                except OSError:
                    pass
                table.pop(key, None)

    # 派生副本里同样是真实观看记录，以前只删主文件，这些留着的和没删一样。
    if "derived" in cats:
        for fn in os.listdir(folder) if os.path.isdir(folder) else []:
            if not (_LASTD_RE.match(fn) or fn in ("bilibili_records.csv.bak", "imported_records.csv.bak")):
                continue
            try:
                os.remove(os.path.join(folder, fn))
                removed.append(fn)
            except OSError:
                pass

    # 报告默认不删：删了就没法回看，也毁掉答辩素材，要让用户自己勾。
    # 会话隔离后只删「属于这条对话」的报告：其它对话的报告不该被这里连带清掉。
    if "reports" in cats:
        for fn in os.listdir(WORKSPACE) if os.path.isdir(WORKSPACE) else []:
            rid = fn.rsplit(".", 1)[0]
            # 摘要海报跟着主报告一起清掉，否则勾了「删除历史报告」还会留一堆孤儿文件
            if rid.endswith("-poster"):
                rid = rid[:-len("-poster")]
            if not _REPORT_ID_RE.match(rid):
                continue
            if not fn.endswith((".html", ".json")):
                continue
            if not _report_belongs_to(rid, sid):
                continue
            try:
                os.remove(os.path.join(WORKSPACE, fn))
                removed.append(fn)
            except OSError:
                pass

    return jsonify({"ok": True, "removed": removed, "cats": cats})


# ---------------------------------------------------------------------------
# 本地使用者（用户）档案 —— 单机版「管理用户」。
#
# 软件是本地单机设计，不做联网账号 / 密码登录（钥匙门禁是激活，不是身份）。
# 「用户」= 本机上的使用者档案：一台电脑可以有多位使用者，各有名字与身份自述，
# 各自生成的报告、采集数据按 uid 归属并互相隔离。档案只存本机工作区，不出网。
#
# 归属规则：报告元数据写 uid；会话目录写 user.json。更早的历史数据没有标记，
# 一律归到默认档案 u-local，不会凭空消失，也不会错挂到新建的使用者名下。
#
# 管理页 /admin 同时管这些数据：报告档案、每条对话的采集数据、缓存、日志。
# 全部接口都在 /api/admin/ 下，未解锁时一样被 _lock_gate 403，不会变成绕过
# 钥匙的后门。删除只允许落在 WORKSPACE 域内（与 /api/cleanup 同一沙箱纪律）。
# ---------------------------------------------------------------------------
DEFAULT_UID = "u-local"
_USERS_LOCK = threading.Lock()
_UID_RE = re.compile(r"^u-[0-9a-f]{8}$")


def _users_file():
    """动态取路径：测试/迁移覆盖 WORKSPACE 后不会写到别处去。"""
    return os.path.join(WORKSPACE, "users.json")


def _default_users():
    now = int(time.time())
    return {
        "active": DEFAULT_UID,
        "users": [{
            "uid": DEFAULT_UID, "name": "本机使用者",
            "identity": "", "note": "软件自动创建；改造前的历史数据都归在这份档案下",
            "created": now, "last_used": now,
        }],
    }


def _load_users():
    """读档案表；文件不存在 / 损坏都回落到默认档案（并写回一份）。"""
    try:
        with open(_users_file(), encoding="utf-8") as f:
            d = json.load(f) or {}
        if not isinstance(d.get("users"), list) or not d["users"]:
            raise ValueError("empty users")
        return d
    except Exception:
        d = _default_users()
        try:
            _save_users(d)
        except OSError:
            pass
        return d


def _save_users(d):
    tmp = _users_file() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _users_file())


def _user_by_uid(d, uid):
    for u in d["users"]:
        if u.get("uid") == uid:
            return u
    return None


def _report_owner_uid(rid):
    """报告属于哪位使用者；没打标记的历史报告归默认档案。"""
    p = os.path.join(WORKSPACE, str(rid) + ".json")
    try:
        with open(p, encoding="utf-8") as f:
            uid = (json.load(f) or {}).get("uid")
    except Exception:
        return DEFAULT_UID
    return uid if uid and (uid == DEFAULT_UID or _UID_RE.match(uid)) else DEFAULT_UID


def _session_owner_uid(sid):
    d = os.path.join(WORKSPACE, SESSION_DIRNAME, _sid(sid))
    try:
        with open(os.path.join(d, "user.json"), encoding="utf-8") as f:
            uid = (json.load(f) or {}).get("uid")
    except Exception:
        return DEFAULT_UID
    return uid if uid and (uid == DEFAULT_UID or _UID_RE.match(uid)) else DEFAULT_UID


def _tag_report_user(rid, uid=None):
    """报告元数据写入使用者 uid（与 _tag_report_session 同一处调用）。"""
    if not rid:
        return
    p = os.path.join(WORKSPACE, str(rid) + ".json")
    if not os.path.exists(p):
        return
    uid = uid or _load_users().get("active") or DEFAULT_UID
    try:
        with open(p, encoding="utf-8") as f:
            meta = json.load(f) or {}
        meta["uid"] = uid
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, default=str)
        os.replace(tmp, p)
    except Exception as e:
        print(f"[使用者] 报告归属标记失败（不影响报告本身）：{e}")


def _tag_session_user(sid, uid=None):
    """在这条会话自己的目录里记下归属使用者。"""
    s = _sid(sid)
    if s == "default":
        return
    d = os.path.join(WORKSPACE, SESSION_DIRNAME, s)
    try:
        os.makedirs(d, exist_ok=True)
        uid = uid or _load_users().get("active") or DEFAULT_UID
        with open(os.path.join(d, "user.json"), "w", encoding="utf-8") as f:
            json.dump({"uid": uid}, f, ensure_ascii=False)
    except Exception as e:
        print(f"[使用者] 会话归属标记失败（不影响采集）：{e}")


def _admin_users(reports=None, sessions=None):
    """每位使用者的档案 + 名下报告 / 会话统计。"""
    with _USERS_LOCK:
        d = _load_users()
    reports = reports if reports is not None else _admin_reports()[0]
    sessions = sessions if sessions is not None else _admin_sessions()
    active = d.get("active") or DEFAULT_UID
    out = []
    for u in d["users"]:
        uid = u["uid"]
        rs = [r for r in reports if _report_owner_uid(r["rid"]) == uid]
        ss = [s for s in sessions if _session_owner_uid(s["sid"]) == uid]
        size = sum(r["size"] for r in rs) + sum(s["size"] for s in ss)
        out.append({
            **u,
            "reports": len(rs), "sessions": len(ss),
            "size": size, "size_text": _fmt_size(size),
            "is_default": uid == DEFAULT_UID,
            "is_active": uid == active,
        })
    return active, out


def _purge_user_data(uid):
    """删使用者时连带清理其名下报告与会话数据（全部在 WORKSPACE 域内）。"""
    removed = []
    for r in _admin_reports()[0]:
        rid = r["rid"]
        if _report_owner_uid(rid) != uid or not _REPORT_ID_RE.match(rid):
            continue
        for suffix in (".html", ".json", "-poster.html"):
            p = os.path.join(WORKSPACE, rid + suffix)
            if os.path.exists(p):
                try:
                    os.remove(p)
                    removed.append(rid + suffix)
                except OSError:
                    pass
    base = os.path.join(WORKSPACE, SESSION_DIRNAME)
    for s in _admin_sessions():
        sid = _sid(s["sid"])
        if _session_owner_uid(sid) != uid:
            continue
        d = os.path.join(base, sid)
        if os.path.normpath(d).startswith(os.path.normpath(base)) and os.path.isdir(d):
            shutil.rmtree(d, ignore_errors=True)
            removed.append(f"sessions/{sid}/")
            SAMPLE_BY_SID.pop(sid, None)
    return removed
def _dir_size(path):
    """递归算目录占用的字节数；目录不存在返回 0。"""
    total = 0
    for root, _dirs, files in os.walk(path):
        for fn in files:
            try:
                total += os.path.getsize(os.path.join(root, fn))
            except OSError:
                pass
    return total


def _fmt_size(n):
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n} B"


def _admin_reports():
    """WORKSPACE 里所有报告（含海报与元数据）的清单与占用。"""
    items, total = [], 0
    try:
        names = os.listdir(WORKSPACE)
    except OSError:
        names = []
    seen = set()
    for fn in names:
        rid = fn[:-5] if fn.endswith(".html") else fn[:-5] if fn.endswith(".json") else ""
        if not rid or not _REPORT_ID_RE.match(rid):
            continue
        if rid in seen:
            continue
        seen.add(rid)
        main = os.path.join(WORKSPACE, rid + ".html")
        poster = os.path.join(WORKSPACE, rid + "-poster.html")
        meta = os.path.join(WORKSPACE, rid + ".json")
        size = sum(os.path.getsize(p) for p in (main, poster, meta)
                   if os.path.exists(p))
        total += size
        info = {}
        if os.path.exists(meta):
            try:
                with open(meta, encoding="utf-8") as fh:
                    info = json.load(fh) or {}
            except Exception:
                info = {}
        try:
            mt = int(os.path.getmtime(main))
        except OSError:
            mt = 0
        items.append({
            "rid": rid,
            "mtime": mt,
            "label": time.strftime("%Y-%m-%d %H:%M", time.localtime(mt)) if mt else "（时间未知）",
            "size": size,
            "size_text": _fmt_size(size),
            "has_poster": os.path.exists(poster),
            "score": info.get("score"),
            "grade": info.get("grade") or "",
            "session_id": _sid(info.get("session_id")) if info.get("session_id") else "",
        })
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return items, total


def _admin_sessions():
    """sessions/ 下每条对话的数据目录（文件数 / 占用 / 最近活动时间）。"""
    root = os.path.join(WORKSPACE, SESSION_DIRNAME)
    out = []
    try:
        sids = os.listdir(root)
    except OSError:
        sids = []
    for sid in sids:
        d = os.path.join(root, sid)
        if not os.path.isdir(d):
            continue
        files = []
        for root2, _d2, fs2 in os.walk(d):
            files.extend(fs2)
        newest = 0
        for root2, _d2, fs2 in os.walk(d):
            for fn in fs2:
                try:
                    newest = max(newest, os.path.getmtime(os.path.join(root2, fn)))
                except OSError:
                    pass
        out.append({
            "sid": sid,
            "files": len(files),
            "size": _dir_size(d),
            "mtime": int(newest),
            "label": time.strftime("%Y-%m-%d %H:%M", time.localtime(newest)) if newest else "",
        })
    out.sort(key=lambda x: x["mtime"], reverse=True)
    return out


def _admin_cache():
    """WORKSPACE 根目录里的缓存/数据文件（报告与海报除外）。"""
    out = []
    try:
        names = os.listdir(WORKSPACE)
    except OSError:
        names = []
    for fn in names:
        p = os.path.join(WORKSPACE, fn)
        if not os.path.isfile(p):
            continue
        if fn.endswith(".html"):
            continue                       # 报告走报告区
        if fn.endswith(".json") and _REPORT_ID_RE.match(fn[:-5]):
            continue                       # 报告元数据跟着报告走
        try:
            st = os.stat(p)
        except OSError:
            continue
        out.append({"name": fn, "size": st.st_size, "mtime": int(st.st_mtime)})
    out.sort(key=lambda x: x["mtime"], reverse=True)
    return out


@app.route("/admin")
@app.route("/admin-data")
@app.route("/admin-users")
@app.route("/admin-team")
def admin_page():
    # 11-26：管理页拆成三个独立页面，各有自己的路由；/admin 保留兼容指向数据页。
    page = request.path.strip("/") or "admin"
    name = {"admin": "admin-data", "admin-data": "admin-data",
            "admin-users": "admin-users", "admin-team": "admin-team"}.get(page, "admin-data")
    resp = send_from_directory(P.FRONTEND, name + ".html")
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp


@app.route("/api/users")
def api_users():
    """主界面下拉：当前使用者 + 本机档案 + 云端测试者（只读展示）。

    云端名单只是让分发者「看到谁在测」，不能切换——切换只会影响本机的数据归属。
    拿不到云端时静默返回空列表，下拉与以前完全一样。
    """
    with _USERS_LOCK:
        d = _load_users()
    peers = []
    try:
        cfg = cloud_team._config()
        if cfg["enabled"]:
            r = cloud_team._request(cloud_team._cloud_url("/api/peers"), timeout=1.5)
            if r and r.get("ok"):
                peers = [{"name": str(x.get("name") or "")[:24],
                          "online": bool(x.get("online")),
                          "version": str(x.get("version") or "")[:24],
                          "reports": int(x.get("reports") or 0)}
                         for x in (r.get("peers") or [])][:100]
    except Exception:
        peers = []
    return jsonify({
        "ok": True,
        "active": d.get("active") or DEFAULT_UID,
        "users": [{"uid": u.get("uid"), "name": u.get("name", ""),
                   "identity": u.get("identity", "")} for u in d["users"]],
        "cloud_enabled": cloud_team._config()["enabled"],
        "peers": peers,
    })


@app.route("/api/admin/users")
def admin_users_get():
    active, users = _admin_users()
    return jsonify({"ok": True, "active": active, "users": users})


@app.route("/api/admin/users", methods=["POST"])
def admin_users_post():
    """使用者档案：create / switch / update / delete。"""
    body = request.get_json(silent=True) or {}
    action = str(body.get("action") or "")
    with _USERS_LOCK:
        d = _load_users()
        if action == "create":
            name = str(body.get("name") or "").strip()[:32]
            if not name:
                return jsonify({"ok": False, "error": "使用者名称不能为空"}), 400
            if len(d["users"]) >= 20:
                return jsonify({"ok": False, "error": "最多 20 位使用者"}), 400
            uid = "u-" + uuid.uuid4().hex[:8]
            now = int(time.time())
            d["users"].append({
                "uid": uid, "name": name,
                "identity": str(body.get("identity") or "").strip()[:120],
                "note": str(body.get("note") or "").strip()[:200],
                "created": now, "last_used": now,
            })
            d["active"] = uid
            _save_users(d)
            return jsonify({"ok": True, "uid": uid, "active": uid})
        uid = str(body.get("uid") or "")
        u = _user_by_uid(d, uid)
        if not u:
            return jsonify({"ok": False, "error": "找不到这位使用者"}), 404
        if action == "switch":
            d["active"] = uid
            u["last_used"] = int(time.time())
            _save_users(d)
            return jsonify({"ok": True, "active": uid})
        if action == "update":
            if "name" in body:
                name = str(body.get("name") or "").strip()[:32]
                if not name:
                    return jsonify({"ok": False, "error": "使用者名称不能为空"}), 400
                u["name"] = name
            if "identity" in body:
                u["identity"] = str(body.get("identity") or "").strip()[:120]
            if "note" in body:
                u["note"] = str(body.get("note") or "").strip()[:200]
            _save_users(d)
            return jsonify({"ok": True, "uid": uid})
        if action == "delete":
            if uid == DEFAULT_UID:
                return jsonify({"ok": False,
                                "error": "默认档案不可删除（可以改名）；历史数据都归在它名下"}), 400
            d["users"] = [x for x in d["users"] if x.get("uid") != uid]
            if d.get("active") == uid:
                d["active"] = d["users"][0]["uid"] if d["users"] else DEFAULT_UID
            _save_users(d)
            removed = _purge_user_data(uid)
            return jsonify({"ok": True, "removed": removed, "active": d["active"]})
        return jsonify({"ok": False, "error": "未知操作"}), 400


@app.route("/api/admin/overview")
def admin_overview():
    """管理页总览：报告 / 会话 / 缓存三张清单 + 工作区占用 + 进程信息。"""
    reports, report_size = _admin_reports()
    sessions = _admin_sessions()
    cache = _admin_cache()
    active, users = _admin_users(reports, sessions)
    # 报告 / 会话清单带上所属使用者，管理页按人分账
    _uname = {u["uid"]: u.get("name", "") for u in users}
    for r in reports:
        r["uid"] = _report_owner_uid(r["rid"])
        r["user_name"] = _uname.get(r["uid"], "（档案已删除）")
    for s in sessions:
        s["uid"] = _session_owner_uid(s["sid"])
        s["user_name"] = _uname.get(s["uid"], "（档案已删除）")
    log_file = P.LOG_FILE
    try:
        team = cloud_team.status(WORKSPACE)
    except Exception:
        team = {"enabled": False, "registered": False, "name": "", "cloud_ok": False}
    return jsonify({
        "ok": True,
        "workspace": WORKSPACE,
        "team": team,
        "active_user": active,
        "user_count": len(users),
        "users": users,
        "workspace_size": _dir_size(WORKSPACE),
        "workspace_size_text": _fmt_size(_dir_size(WORKSPACE)),
        "reports": reports,
        "report_size_text": _fmt_size(report_size),
        "sessions": sessions,
        "cache": cache,
        "boot_ts": int(_BOOT_TS),
        "boot_label": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(_BOOT_TS)),
        "pid": os.getpid(),
        "log_file": log_file,
        "log_exists": os.path.exists(log_file),
    })


@app.route("/api/admin/delete", methods=["POST"])
def admin_delete():
    """管理页删除：kind = report / session / cache，id 由总览接口给过。"""
    body = request.get_json(silent=True) or {}
    kind = str(body.get("kind") or "")
    ident = str(body.get("id") or "")
    removed = []
    if kind == "report":
        rid = ident
        if not _REPORT_ID_RE.match(rid):
            return jsonify({"ok": False, "error": "报告 id 形状不对"}), 400
        for suffix in (".html", ".json", "-poster.html"):
            p = os.path.join(WORKSPACE, rid + suffix)
            if os.path.exists(p):
                try:
                    os.remove(p)
                    removed.append(rid + suffix)
                except OSError:
                    pass
    elif kind == "session":
        sid = _sid(ident)
        if sid == "default":
            return jsonify({"ok": False, "error": "default 会话是根目录，不在会话管理范围"}), 400
        d = os.path.join(WORKSPACE, SESSION_DIRNAME, sid)
        # 沙箱纪律：只允许删 WORKSPACE/sessions/ 这一层以下的目录
        if os.path.normpath(d).startswith(os.path.normpath(os.path.join(WORKSPACE, SESSION_DIRNAME))) \
                and os.path.isdir(d):
            shutil.rmtree(d, ignore_errors=True)
            removed.append(f"sessions/{sid}/")
            # 这条对话的数据源表还挂在内存里的话，一并摘掉，避免「删了还在用」
            SAMPLE_BY_SID.pop(sid, None)
    elif kind == "cache":
        fn = os.path.basename(ident)         # 防路径穿越：只留文件名
        p = os.path.join(WORKSPACE, fn)
        if os.path.normpath(p).startswith(os.path.normpath(WORKSPACE)) and os.path.isfile(p):
            try:
                os.remove(p)
                removed.append(fn)
            except OSError:
                pass
    else:
        return jsonify({"ok": False, "error": "未知类型"}), 400
    return jsonify({"ok": True, "removed": removed})


@app.route("/api/admin/log")
def admin_log():
    """日志尾部（只读）。冻结包写 %LOCALAPPDATA%\\Viewsprouter\\exe\\logs\\backend.log。"""
    try:
        n = max(10, min(500, int(request.args.get("lines") or 150)))
    except (TypeError, ValueError):
        n = 150
    path = P.LOG_FILE
    if not os.path.exists(path):
        return jsonify({"ok": True, "lines": [], "path": path,
                        "note": "本机还没有日志文件（源码树直接跑时日志只打到控制台）"})
    try:
        with io.open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except OSError as e:
        return jsonify({"ok": False, "error": str(e)[:120], "path": path}), 500
    return jsonify({"ok": True, "path": path,
                    "lines": [ln.rstrip("\n") for ln in lines[-n:]]})


# ---------------------------------------------------------------------------
# 团队测试台账（可选联网功能）
#
# 分发出去的 exe 可以登记到一个公网台账上，分发者在管理页输入管理员口令，
# 就能看到「谁在测 / 什么版本 / 出了几份报告 / 最近什么时候在线」。
# 只传元数据，绝不上传观看记录、标题、报告正文或 key —— 客户端与服务端各有一
# 层字段白名单。未配置云端 / 断网 / 云端故障时全部静默降级，本地功能不受影响。
# 全部接口都在 _lock_gate 之内（未解锁 403），管理员口令只在请求里，不落盘。
# ---------------------------------------------------------------------------
@app.route("/api/team/status")
def team_status():
    return jsonify(cloud_team.status(WORKSPACE))


@app.route("/api/team/consent", methods=["GET", "POST"])
def team_consent():
    """查看/设置测试同意状态：joined / local / left。

    前端启动弹窗选「仅本机」时 POST local；加入/退出按钮也走这里同步状态。
    """
    b = request.get_json(silent=True) or {}
    if request.method == "POST":
        state = str(b.get("state") or "")
        if state == "local":
            cloud_team.set_consent(WORKSPACE, "local")
        elif state == "left":
            cloud_team.unregister(WORKSPACE)
        out = {"ok": True, "consent": cloud_team.consent(WORKSPACE)}
        out.update(cloud_team.local_state(WORKSPACE))
        return jsonify(out)
    # 左栏开关要显示「测试中 · 昵称」，所以这里带上本机身份名（不联网、不查云端）
    out = {"ok": True, "needs_prompt": cloud_team.needs_prompt(WORKSPACE)}
    out.update(cloud_team.local_state(WORKSPACE))
    return jsonify(out)


@app.route("/api/team/register", methods=["POST"])
def team_register():
    b = request.get_json(silent=True) or {}
    # 昵称自动加机器区分码（如「张三7F2A」），两个同名同学也能分清；
    # 邀请码留空 → cloud_team.register 自动用 team_config.json 里的值，测试者不用填。
    raw_name = str(b.get("name") or "").strip()[:24]
    name = cloud_team.display_name(WORKSPACE, raw_name)
    d = cloud_team.register(
        WORKSPACE, name, str(b.get("invite") or ""),
        build=_frontend_stamp(), version="1.3")
    if d.get("ok"):
        cloud_team.beat(WORKSPACE, build=_frontend_stamp(), version="1.3")
    return jsonify(d)


@app.route("/api/team/unregister", methods=["POST"])
def team_unregister():
    return jsonify(cloud_team.unregister(WORKSPACE))


@app.route("/api/team/beat", methods=["POST"])
def team_beat():
    return jsonify(cloud_team.beat(WORKSPACE, build=_frontend_stamp(), version="1.3"))


@app.route("/api/team/roster", methods=["POST"])
def team_roster():
    b = request.get_json(silent=True) or {}
    # 口令只经本次调用转发给云端，不写日志、不落盘。
    return jsonify(cloud_team.roster(str(b.get("admin_key") or "")))


@app.route("/api/ping")
def ping():
    """启动器用的存活探针：回答「这个端口上跑的是不是 Viewsprouter」。

    为什么不能只探端口通不通：8000 是常用端口，别的程序也可能占着。
    启动器（boot.py）如果只看到端口通就开浏览器，用户会看到一个陌生的网页。
    这里带一个固定标记，启动器才敢认定「是我自己的上一份进程」，
    从而走「直接开浏览器、不起新进程」的快路径。
    """
    return jsonify({
        "app": "viewsprouter",
        "pid": os.getpid(),
        "started": _BOOT_TS,
        # 必须是「本进程加载这份代码时」的 mtime，不能现算。
        # 现算的话它永远等于磁盘上的最新值，启动器一比较就永远「没改」，
        # 于是改了 Python 代码双击图标也不会重启 —— 那正是最容易被当成
        # 「改了没用」的坑，这里必须冻结。
        "mtime": _BOOT_SRC_MTIME,
    })


@app.route("/api/build-info")
def api_build_info():
    """「我打开的是哪一版」的自证接口。

    以前首页没有任何版本信息，新旧界面长得一模一样，改完用户看不到变化、
    我也没法自证。这里返回打包时冻结的构建戳 + 本版功能清单，锁死态也放行：
    浏览器开 /api/build-info 就能确认，不必先解锁。
    """
    stamp = _frontend_stamp()
    return jsonify({
        "ok": True,
        "app": "viewsprouter",
        "build": stamp,
        "build_label": time.strftime("%Y-%m-%d %H:%M", time.strptime(stamp, "%Y%m%d%H%M%S")),
        "pid": os.getpid(),
        "booted_at": _BOOT_TS,
        "source_mtime": _BOOT_SRC_MTIME,
        "workspace": WORKSPACE,
        "features": [
            "心跳超时 5 分钟 / 切回页面补心跳",
            "报告追问抽主题真搜 B 站",
            "整段对话全链路输入 + 你说过的话对照卡",
            "有关 X 的知识句式识别",
            "历次体检档案 + 资源有用/没用反馈",
            "资源池收紧 + 报告瘦身",
            "左栏历史记录右键删除",
            "品类归并 473→8 类 / 报告导语修正",
            "本地管理页 /admin",
            "使用者档案与数据按人隔离",
        ],
    })


@app.route("/")
def index():
    """首页。

    前端资源版本号不写死：这里按 frontend/ 目录里最新的修改时间算一个戳注入进去。
    改了 css/js 之后浏览器一定拿到新的，不用人记得去改 ?v=（那是「改了没生效」的头号原因）。
    """
    path = os.path.join(P.FRONTEND, "index.html")
    try:
        html = io.open(path, encoding="utf-8").read()
        stamp = _frontend_stamp()
        # 构建标记：取打包产物里前端文件的修改时间（打包时冻结），
        # 让用户一眼能分辨「我打开的是哪一版」——此前界面没有任何版本信息，
        # 新旧长得完全一样，改了也常被当成没改。
        label = time.strftime("%m-%d %H:%M", time.strptime(stamp, "%Y%m%d%H%M%S"))
        html = html.replace("__BUILD_STAMP__", stamp).replace("__BUILD_LABEL__", label)
        html = re.sub(r"\?v=[0-9A-Za-z_.-]+", "?v=" + stamp, html)
        resp = Response(html, mimetype="text/html; charset=utf-8")
    except Exception as e:
        print(f"[首页] 读取失败：{e}")
        return send_from_directory(P.FRONTEND, "index.html")
    # 首页本身必须禁缓存：否则浏览器一直用缓存的旧 HTML，
    # 换了新 exe 也还是旧界面（静态资源有 ?v=，HTML 自己却没有）。
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp


def _newest_source_mtime():
    """后端源码（*.py）的最新修改时间，epoch 秒。

    给启动器判断「代码有没有比我正在跑的这一份新」：
      · 没新 → 直接开浏览器，不重启（这才是双击图标时 90% 的情况）；
      · 有新 → 老老实实重启，保住「改了代码双击就生效」这个习惯。
    只扫三个固定目录、只认 .py，二十来个 os.stat 合计 <1ms。
    故意不递归：workspace/ 和 logs/ 里没有代码，递归只会把这事做慢。
    """
    newest = 0.0
    for d in (HERE, os.path.join(HERE, "agent"), os.path.join(HERE, "tools")):
        try:
            for f in os.listdir(d):
                if not f.endswith(".py"):
                    continue
                try:
                    newest = max(newest, os.path.getmtime(os.path.join(d, f)))
                except OSError:
                    pass
        except OSError:
            pass
    return newest


# 进程启动时冻结一次，之后不再变：这是「本进程用的是哪一版代码」的唯一凭据。
# 定义放在 _newest_source_mtime 之后是必须的（要靠它算），
# /api/ping 只在请求时才读，那时模块早已加载完，顺序没有问题。
_BOOT_SRC_MTIME = _newest_source_mtime()


def _frontend_stamp():
    """静态资源版本戳 = 打包时间，不是启动时间。

    单文件版每次启动会把 frontend/ 解压到临时目录，所有文件 mtime 被重置成
    **启动那一刻**——旧实现取 frontend/ 最新 mtime，于是徽标和 /api/build-info
    每次打开都变成当前时间，根本没法自证「我打开的是哪一版」（用户反复因此
    以为改动没生效）。冻结包改用 exe 自身 mtime：那是打包落盘的固定时间。
    源码直跑仍用 frontend/ 文件 mtime，保持开发时改前端自动刷缓存的行为。
    """
    if getattr(sys, "frozen", False):
        try:
            exe_mtime = os.path.getmtime(sys.executable)
            if exe_mtime > 0:
                return time.strftime("%Y%m%d%H%M%S", time.localtime(exe_mtime))
        except Exception:
            pass
    d = P.FRONTEND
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
    import subprocess

    if not _port_in_use(port):
        return []

    pids = set()
    try:
        out = subprocess.run(["netstat", "-ano"], capture_output=True, timeout=10,
                             creationflags=_CREATE_NO_WINDOW)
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
                                  capture_output=True, timeout=10,
                                  creationflags=_CREATE_NO_WINDOW)
            name = info.stdout.decode("utf-8", "ignore").lower()
            if "python" not in name and not (P.FROZEN and "viewsprouter" in name):
                continue   # 不是本程序，别动
            subprocess.run(["taskkill", "/F", "/PID", str(pid)],
                           capture_output=True, timeout=10,
                           creationflags=_CREATE_NO_WINDOW)
            killed.append(pid)
        except Exception:
            continue
    return killed


def _port_in_use(port, timeout=0.08):
    """探测本机端口是否已有服务在听（防止双开）。

    Windows 允许两个进程先后绑定同一端口而不报错（Werkzeug 未设独占标志），
    两个 Viewsprouter 同时跑时请求会被随机分流——旧进程跑旧代码，症状就是
    「时好时坏、改了没生效」。启动前先探一下，直接拒绝双开。

    ⚠ 这里必须用 connect() 而不是 connect_ex()：
    connect_ex 不等待，连不上时立刻返回 WSAEWOULDBLOCK(10035) 而不是
    WSAECONNREFUSED(10061)。按 `== 0` 判断虽然结果没错，但代价是**白等满整个
    settimeout**。启动流程里会调两次，光这一句就吃掉一整秒。

    ⚠ timeout 也别给大：本机回环握手是毫秒级，真监听着的端口 connect 立刻返回；
    「连不上」才是要等的那个方向。0.08 秒足够区分，等 0.6 秒只是在为
    一条根本不会来的 RST 排队（这台机器实测未监听端口要挂满超时才返回）。
    """
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _wait_port_free(port, timeout=2.0):
    """等旧进程把端口放掉。

    原来是 `time.sleep(1.2)` 硬等：taskkill 之后端口通常 0.1~0.3 秒就释放了，
    固定等 1.2 秒等于每次重启白扔一秒。改成「放开了就走」，最坏仍由 timeout 兜底。
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not _port_in_use(port):
            return True
        time.sleep(0.05)
    return not _port_in_use(port)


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


# ---------------------------------------------------------------- 桌面快捷方式
# 设计取舍：不做「启动时弹系统对话框问要不要建」。
#   · 弹窗会和「零窗口静默启动 + 自动开浏览器」抢焦点，用户点一下先被问一句，体验是倒退的；
#   · 拒绝标记要写进程序目录，解压到 Program Files 下写不进去，就会每次开机都问一遍。
# 改成页面里一个按钮：想建就点，不想建就永远不打扰。代价是用户得自己看到它。
_SHORTCUT_NAME = "View sprouter.lnk"   # 故意留一个空格：Windows 只在空格处换行，不加就是单行截断成 "Viewsprouter…"


def _desktop_dir():
    """桌面真实位置（兼容 OneDrive 重定向）。"""
    home = os.path.expanduser("~")
    for p in (os.path.join(home, "Desktop"),
              os.path.join(home, "OneDrive", "Desktop"),
              os.path.join(home, "OneDrive", "桌面"),
              os.path.join(home, "桌面")):
        if os.path.isdir(p):
            return p
    return os.path.join(home, "Desktop")


def _shortcut_path():
    return os.path.join(_desktop_dir(), _SHORTCUT_NAME)


def _shortcut_target():
    """快捷方式该指向什么：exe 包指向 exe 自己；源码树优先静默启动器。"""
    if P.FROZEN:
        return P.EXE_PATH
    silent = os.path.join(P.HERE, "启动.vbs")
    return silent if os.path.exists(silent) else os.path.join(P.HERE, "run.bat")


def _icon_path():
    """嫩芽图标。源码目录和分发包里位置不一样，两处都找。"""
    here = P.HERE                                          # minibuddy/
    root = P.ROOT                                           # 包根
    for p in (os.path.join(root, "assets", "icon", "icon-N17.ico"),
              os.path.join(here, "assets", "icon", "icon-N17.ico")):
        if os.path.exists(p):
            return p
    return ""


def _record_file():
    """记录「上次把快捷方式指向了哪里」。

    为什么不直接解析 .lnk：.lnk 是二进制 Shell Link 结构，解析它要写一堆偏移量；
    用 PowerShell 读 COM 在这台机器上又拿不到返回（超时/编码问题）。
    自己记一份 JSON 最省事：文件夹改名后当前位置和记录对不上，就能识别成「失效」。
    """
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "Viewsprouter")
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass
    return os.path.join(d, "shortcut.json")


def _load_record():
    try:
        with open(_record_file(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_record(lnk, target):
    try:
        with open(_record_file(), "w", encoding="utf-8") as f:
            json.dump({"lnk": lnk, "target": target,
                       "at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
                      f, ensure_ascii=False, indent=1)
    except OSError as e:
        print(f"[快捷方式] 记录写入失败（不影响使用）：{e}")


def _norm(p):
    return os.path.normcase(os.path.abspath(str(p or "")))


# 改名前留下的桌面图标名。改名之后它们指向已不存在的路径，留着就是死链。
_LEGACY_SHORTCUTS = ("信息破茧.lnk", "Viewsprouter.lnk", "Viewsprout.lnk", "Viewsprouter.lnk")


def _cleanup_legacy_shortcuts():
    """只在用户主动创建/修复快捷方式时顺带清掉旧图标——不擅自动他的桌面。"""
    desk = _desktop_dir()
    for name in _LEGACY_SHORTCUTS:
        p = os.path.join(desk, name)
        if not os.path.exists(p):
            continue
        try:
            os.remove(p)
            print(f"[快捷方式] 已清理旧命名图标：{name}")
        except OSError as e:
            print(f"[快捷方式] 旧图标删不掉（不影响使用）：{name} {e}")


def _make_shortcut():
    import subprocess
    base = P.ROOT if P.FROZEN else P.HERE                 # exe 目录 / minibuddy/
    target = _shortcut_target()
    icon = _icon_path() or target                          # 图标缺失就拿目标文件当图标，别让创建失败
    lnk = _shortcut_path()
    _cleanup_legacy_shortcuts()
    ps = ("$ws = New-Object -ComObject WScript.Shell; "
          "$s = $ws.CreateShortcut('{lnk}'); "
          "$s.TargetPath = '{tp}'; "
          "$s.WorkingDirectory = '{wd}'; "
          "$s.IconLocation = '{ic},0'; "
          "$s.Description = 'Viewsprouter - 信息摄入分析'; "
          "$s.Save()").format(lnk=lnk.replace("'", "''"), tp=target.replace("'", "''"),
                              wd=base.replace("'", "''"), ic=icon.replace("'", "''"))
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                    "-Command", ps], check=True, timeout=30, capture_output=True,
                   creationflags=_CREATE_NO_WINDOW)
    _save_record(lnk, target)
    print(f"[快捷方式] 已创建/更新 → {lnk}")
    return lnk


def _shortcut_state():
    """桌面快捷方式的状态。

    missing 桌面上没有；stale 有但指向别处（工程文件夹被改名/移动过就是这种，
    这个项目一天改一次名，所以必须能识别出来）；ok 指向当前这份。
    """
    lnk = _shortcut_path()
    want = _shortcut_target()
    if not (os.path.exists(lnk) and os.path.getsize(lnk) > 0):
        return {"state": "missing", "lnk": lnk, "want": want}
    rec = _load_record()
    same = (_norm(rec.get("lnk")) == _norm(lnk) and _norm(rec.get("target")) == _norm(want))
    return {"state": "ok" if same else "stale", "lnk": lnk, "want": want,
            "recorded": rec.get("target", "")}


@app.route("/api/shortcut")
def shortcut_status():
    return jsonify(_shortcut_state())


@app.route("/api/shortcut", methods=["POST"])
def shortcut_create():
    try:
        _make_shortcut()
    except Exception as e:
        return jsonify({"ok": False, "error": "创建失败：%s" % e})
    st = _shortcut_state()
    return jsonify(dict(ok=(st["state"] == "ok"), **st))


def _open_browser_when_ready(port, timeout=90):
    """等服务真正监听了再开浏览器。

    单文件版（onefile）启动时要先把几十 MB 解到临时目录，固定等 1.5 秒
    会打开一个「无法访问此页面」。这里改成轮询端口，最多等 90 秒。
    """
    import socket
    import webbrowser
    url = f"http://127.0.0.1:{port}"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                pass
            webbrowser.open(url)
            return
        except OSError:
            # 0.4 秒一探 vs 0.08 秒一探：端口是瞬间开的，粗间隔唯一的作用
            # 就是让页面平均晚 0.2 秒出现。短间隔是纯轮询，没有额外代价。
            time.sleep(0.08)
    print("[提示] 服务未就绪，未自动打开浏览器；可手动访问 " + url)


def main():
    """启动入口：源码树 `python app.py`，exe 包由 exe_entry.py 调用本函数。"""
    # 工具自检放后台：它要 import 全部 17 个工具模块（几百毫秒），
    # 而这些模块第一次真正被用到，是用户点「开始检测」的那一刻。
    # 压在 app.run 之前同步跑，等于让每次启动都多等半秒，只为打一行日志。
    threading.Thread(target=_startup_tool_check, daemon=True).start()
    threading.Thread(target=_exit_watchdog, daemon=True).start()
    # 已登记到团队台账的话，启动时在后台补一次在线心跳（失败静默，不影响启动）。
    try:
        cloud_team.beat(WORKSPACE, build=_frontend_stamp(), version="1.3")
    except Exception:
        pass
    port = int(os.getenv("PORT", "8000"))
    # 只探一次：探两次意味着「连不上」这条路径要走两遍，而这条路径正是要
    # 等满 timeout 的那条。第一次的结果存下来，重启之后再复查一次才需要第二遍。
    busy = _port_in_use(port)
    if busy:
        old = _kill_old_instance(port)
        if old:
            print(f"[重启] 已结束旧实例（PID {', '.join(map(str, old))}），用新代码重新启动…")
            # 原来固定 sleep(1.2) 等端口释放。实测通常 0.2 秒就放开了，
            # 剩下 1 秒纯属白等；改成轮询，一放开立刻往下走。
            _wait_port_free(port, timeout=2.0)
            busy = _port_in_use(port)
    if busy:
        print(f"⚠️  端口 {port} 被别的程序占着（不是本程序），本次启动取消。")
        print("    换端口启动：set PORT=8011")
        raise SystemExit(1)
    if ai_ready():
        _state = "AI 已就绪"
    elif MOCK_MODE:
        _state = "开发测试模式（MOCK，仅本地源码树可用）"
    elif api_key():
        # 钥匙有，但客户端造不出来 —— 报真话，别让用户以为「在等模型」
        _state = "大模型不可用：%s（详见后端日志）" % probe_llm()[1][:90]
    else:
        _state = "未接入 API：所有功能已锁定，请放入钥匙文件后重启"
    print(f"Viewsprouter 启动 → http://127.0.0.1:{port}  ({_state})")
    print(f"工作区 → {WORKSPACE}" + (f"（已从旧目录迁入 {_MIGRATED_FILES} 个文件）" if _MIGRATED_FILES else ""))
    if os.getenv("VIEWSPROUTER_NO_BROWSER", "").lower() not in ("1", "true", "yes"):
        threading.Thread(target=_open_browser_when_ready, args=(port,), daemon=True).start()
    app.run(host="127.0.0.1", port=port, threaded=True)


if __name__ == "__main__":
    main()