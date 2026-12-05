"""连接用户自己已登录的浏览器，采抖音数据。

为什么走这条路（而不是启动一个新浏览器）：
  · 程序启动的浏览器是「陌生设备 + 无登录态」，抖音判定为自动化环境，
    登录弹窗只渲染占位图，不发起 get_qrcode 请求（实测 20 秒无二维码）。
  · 用户自己的浏览器里，登录态、设备指纹、cookie 全是真的，
    抖音按正常用户对待，二维码正常出、接口正常返回。
  · 签名由页面自己的安全 SDK 补，我们不实现、不伪造任何签名。

连接方式（与主流做法一致）：
  用户在浏览器里打开 `edge://inspect/#remote-debugging` 并允许远程调试后，
  Chromium 会在 profile 目录写入 `DevToolsActivePort`（第一行端口，第二行路由）。
  读这个文件就能连上，不需要预设端口。

安全边界：
  · 只连 127.0.0.1 上的本地调试端口。
  · 只读数据，不修改用户页面内容、不点任何按钮。
  · 数据只在内存中处理并交给本地后端，不外发。
"""
import json
import os
import socket
import threading
import time
import urllib.request

import cdp

BROWSERS = [
    {"id": "edge", "label": "Edge", "dir": r"%LOCALAPPDATA%\Microsoft\Edge\User Data"},
    {"id": "chrome", "label": "Chrome", "dir": r"%LOCALAPPDATA%\Google\Chrome\User Data"},
]

_DOUYIN_HOME = "https://www.douyin.com/"


# ---------------------------------------------------------------- 环境探测
def find_browsers():
    out = []
    for b in BROWSERS:
        d = os.path.expandvars(b["dir"])
        if os.path.isdir(d):
            out.append({"id": b["id"], "label": b["label"], "dir": d,
                        "debugging": bool(read_endpoint(d))})
    # 随包携带的便携 Chromium：只有 IE 的机器上，这是唯一能真正登录抖音的浏览器。
    try:
        import portable_browser
        e = portable_browser.browser_entry()
        if e:
            out.append(e)
    except Exception:
        pass
    return out


def read_endpoint(profile_dir):
    """读 profile 下的 DevToolsActivePort，返回 {'url','port','browser'} 或 None。

    注意：`edge://inspect` 授权出来的调试端口**不提供 /json/* 这些 HTTP 端点**
    （一律 404），所以不能用 /json/version 判断是否可用——那样永远判定未开启。
    这里只做端口连通性探测，路由格式由文件本身保证。
    """
    path = os.path.join(profile_dir, "DevToolsActivePort")
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.read().strip().splitlines()
        port = int(lines[0].strip())
        route = lines[1].strip() if len(lines) > 1 else ""
    except Exception:
        return None
    if not (0 < port < 65536):
        return None
    if not route.startswith("/devtools/browser"):
        return None
    # 端口关闭 = 文件是上次的残留
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=0.8)
        s.shutdown(socket.SHUT_RDWR)   # 立刻断，别占住这个一次性的调试端口
        s.close()
        alive = True
    except Exception:
        alive = False
    if not alive:
        return None
    # 这里不再请求 /json/version：该端点在这个授权端口上一律 404，而且每次
    # 请求都会占住「一次只服务一条连接」的调试端口，白白拉长后续握手时间。
    label = "Edge" if "Edge" in profile_dir else ("Chrome" if "Chrome" in profile_dir else "")
    if "_browser" in profile_dir or "chrome-win" in profile_dir:
        label = "Chromium（内置）"
    return {"url": "ws://127.0.0.1:%d%s" % (port, route),
            "port": port, "browser": label}

# ---------------------------------------------------------------- 页面内脚本
# 在抖音页面主世界执行：签名由页面自己的 SDK 负责，这里只调它自己的接口。
# 拆成三段执行（而不是一个大脚本跑到底），后端才能在每页之间更新进度条：
#   _META_JS     身份探测（登录判定 + sec_uid），秒级
#   _PAGE_JS     拉一页某个列表，把结果累积在 window.__MW_RAW 里，返回极小的摘要
#   _FINALIZE_JS 读累积结果做转换/去重/登录判定，返回最终 payload

_META_JS = r"""
(async () => {
  const api = async (u) => {
    const r = await fetch(u, { credentials: 'include' });
    const t = await r.text();
    try { return JSON.parse(t); } catch (e) { return { __raw: String(t).slice(0, 300) }; }
  };
  // 登录判定：这个接口的返回结构会改（user / user_info / 直接给 sec_uid 都见过），
  // 不能因为它为空就直接判「未登录」，还要靠页面里的个人主页链接兜底。
  let me = null, meRaw = '';
  try {
    const j = await api('https://www.douyin.com/aweme/v1/web/user/profile/self/?');
    meRaw = JSON.stringify(j).slice(0, 160);
    const u = (j && (j.user || j.user_info || j.data)) || null;
    if (u && (u.sec_uid || u.sec_user_id || u.uid)) me = u;
  } catch (e) { meRaw = String(e); }
  let secUid = me ? String(me.sec_uid || me.sec_user_id || '') : '';
  if (!secUid) {
    const m = (document.documentElement.innerHTML || '').match(/\/user\/(MS4wLjABAAAA[\w-]{10,})/);
    if (m) secUid = m[1];
  }
  const hasLoginEntry = Array.from(document.querySelectorAll('button,div,span,a')).some(e => {
    const t = (e.textContent || '').trim();
    return (t === '登录' || t === '立即登录' || t === '登录/注册') && (e.offsetWidth || e.offsetHeight);
  });
  return JSON.stringify({ meFound: Boolean(me), secUid: secUid,
                          hasLoginEntry: hasLoginEntry, probe: meRaw });
})()
"""

_PAGE_JS = r"""
(async () => {
  const S = __STATE__;
  const api = async (u) => {
    const r = await fetch(u, { credentials: 'include' });
    const t = await r.text();
    try { return JSON.parse(t); } catch (e) { return { __raw: String(t).slice(0, 300) }; }
  };
  const num = v => (typeof v === 'number' && isFinite(v)) ? v : 0;
  const pick = (o, path, dflt) => {
    let v = o;
    for (const k of path.split('.')) { if (v == null) break; v = v[k]; }
    return (v === undefined || v === null || v === '') ? dflt : v;
  };
  const itemTs = (it) => {
    let ts = Number(pick(it, 'watch_time', 0)) || Number(pick(it, 'view_time', 0)) ||
             Number(pick(it, 'last_view_time', 0)) || Number(pick(it, 'update_time', 0)) ||
             Number(pick(it, 'like_time', 0));
    if (ts > 1e12) ts = Math.floor(ts / 1000);
    return ts;
  };
  // 抖音 web 接口 2024 起要求完整公共参数，只传 count/max_cursor 会回 code 4
  const BASE = 'device_platform=webapp&aid=6383&channel=channel_pc_web' +
               '&os_method=1&os_platform=WIN&version_code=170400&version_name=17.4.0';

  const src = S.source;
  const url = src === 'history'
    ? 'https://www.douyin.com/aweme/v1/web/history/read/?' + BASE +
      '&count=20&max_cursor=' + S.cursor
    : src === 'liked'
    ? 'https://www.douyin.com/aweme/v1/web/aweme/favorite/?' + BASE +
      '&sec_user_id=' + encodeURIComponent(S.secUid || '') + '&count=20&max_cursor=' + S.cursor +
      '&min_cursor=0&publish_video_strategy_type=2'
    : 'https://www.douyin.com/aweme/v1/web/aweme/listcollection/?' + BASE +
      '&count=10&cursor=' + S.cursor;

  window.__MW_RAW = window.__MW_RAW || { history: [], liked: [], favorite: [], diag: [] };

  let d;
  try { d = await api(url); }
  catch (e) {
    window.__MW_RAW.diag.push({ label: src, page: S.page, err: String(e) });
    return JSON.stringify({ stop: 'error', err: String(e) });
  }
  const list = src === 'favorite'
    ? ((d && d.aweme_list) || (d && d.collect_list)) || []
    : (d && d.aweme_list) || [];
  const firstRaw = list.length ? (list[0].aweme_info || list[0]) : null;
  const firstId = firstRaw ? String(pick(firstRaw, 'aweme_id', '')) : '';

  // 观看历史：接口**不给逐条观看时间**（条目 149 个字段里只有 create_time 发布时间），
  // 但翻页游标是观看时间轴——实测每页返回的 max_cursor 就是本页最后一条的观看时间（毫秒），
  // 且逐页递减（10-17 20:26 → 10-09 13:34 → 10-06 18:42 → 10-01 10:19）。
  // 所以用「上一页游标 ~ 本页游标」这个区间，按顺序给每条补一个观看时间。
  // 精度是页内几分钟到几小时，用来算深夜占比、时间跨度完全够。
  // 不补的话：所有浏览记录时间都是空 → 时间范围筛选对浏览完全失效（选 7 天和全部一样）。
  if (src === 'history' && list.length) {
    const maxC = num(d && d.max_cursor);
    if (maxC > 1e12 && !itemTs(list[0])) {
      const prevMs = (S.cursor && S.cursor > 1e12) ? S.cursor : Date.now();
      const span = Math.max(60000, prevMs - maxC);   // 至少 1 分钟，防止除零/反向
      const n = list.length;
      list.forEach((it, i) => {
        // i=0 是最新的一条，紧挨着 prevMs；最后一条最接近 maxC
        const t = prevMs - span * (i + 0.5) / n;
        it.watch_time = Math.floor(t / 1000);
      });
    }
  }

  // 点赞列表：接口不给「点赞时间」，但翻页游标就是点赞时间轴（毫秒）——实测第 1 页
  // 游标≈当前时刻、逐页平滑递减，而同页视频的 create_time 是乱序（9月/10月混排），
  // 证明排序依据是点赞时间而非发布时间。所以和观看历史用同一套区间插值补时间。
  // 精度：一页 20 条摊在一个游标区间内（通常几分钟~几小时），算时段/跨度足够；
  // 报告里会标注「点赞时间为按游标推算的近似值」，不假装是精确时间。
  if (src === 'liked' && list.length) {
    const maxC = num(d && d.max_cursor);
    if (maxC > 1e12 && !itemTs(list[0])) {
      const prevMs = (S.cursor && S.cursor > 1e12) ? S.cursor : Date.now();
      const span = Math.max(60000, prevMs - maxC);
      const n = list.length;
      list.forEach((it, i) => {
        const t = prevMs - span * (i + 0.5) / n;
        it.like_time = Math.floor(t / 1000);
      });
    }
  }

  // 时间范围对三类都生效，但三类能用的时间字段不一样（实测结论）：
  //  · 观看历史：按游标补出观看时间 → 按「你看的那天」筛；
  //  · 点赞：按游标补出点赞时间 → 按「你点赞的那天」筛；
  //  · 收藏：接口已废（listcollection 返回 Unsupported path），只留兜底，按发布时间筛。
  const cutoff = S.cutoff || 0;
  const byPublish = (src === 'favorite');       // 只有收藏退化为按发布时间
  const pubTs = (it) => {
    const aw = (it && it.aweme_info) ? it.aweme_info : (it || {});
    let ts = Number(pick(aw, 'create_time', 0)) || Number(pick(it, 'create_time', 0)) || 0;
    if (ts > 1e12) ts = Math.floor(ts / 1000);
    return ts;
  };

  let kept = [], pageMinTs = Infinity, pageMaxTs = 0, timedN = 0;
  for (const it of list) {
    const ts = byPublish ? pubTs(it) : itemTs(it);
    if (ts) {
      timedN++;
      if (ts < pageMinTs) pageMinTs = ts;
      if (ts > pageMaxTs) pageMaxTs = ts;
      if (cutoff && ts < cutoff) continue;      // 超出所选范围，丢掉
    }
    kept.push(it);                              // 拿不到时间的不能瞎猜，先留着
  }

  // 停止条件的判定顺序与旧版单脚本一致：
  // dup（翻页参数不对接口会反复给第一页）→ empty → end → cutoff → no_cursor。
  let stop = '', dropPage = false;
  if (firstId && firstId === S.lastFirstId) stop = 'dup';
  else if (!list.length) stop = 'empty';
  else if (!d || !d.has_more) stop = 'end';
  else if (cutoff && timedN && pageMaxTs < cutoff) {
    // 这一页最"新"的条目都比截止时间老，说明已经翻过了头：整页不收并停止
    stop = 'cutoff'; dropPage = true;
  }
  else if (cutoff && timedN && pageMinTs < cutoff) stop = 'cutoff';

  // 翻页游标字段：观看历史与点赞接口实测都回 max_cursor（点赞不回 cursor），
  // 收藏接口两种都见过，所以几个都读一遍做兼容，谁有值用谁。
  const nextCursor = num(d && d.max_cursor) || num(d && d.cursor);
  if (!stop && (!nextCursor || nextCursor === S.cursor)) stop = 'no_cursor';

  // dup/error 这两页的数据不可信不收；整页出界（dropPage）也不收；其余（含 end/cutoff/no_cursor）都收
  if (stop === 'dup' || stop === 'error' || dropPage) {
    kept = [];                                  // 没收进去就别报数，进度和统计才准
  } else {
    window.__MW_RAW[src] = window.__MW_RAW[src].concat(kept);
  }
  window.__MW_RAW.diag.push({ label: src, page: S.page, cursor: S.cursor,
    next: nextCursor, keys: d ? Object.keys(d).slice(0, 12) : undefined,
    got: list.length, kept: kept.length, more: d && d.has_more,
    code: d && d.status_code, msg: d && d.status_msg,
    dup: Boolean(firstId && firstId === S.lastFirstId),
    raw: d && d.__raw ? String(d.__raw).slice(0, 260) : undefined });

  return JSON.stringify({ stop: stop, firstId: firstId, nextCursor: nextCursor,
                          got: list.length, kept: kept.length,
                          pageMinTs: isFinite(pageMinTs) ? pageMinTs : 0 });
})()
"""

_FINALIZE_JS = r"""
(() => {
  const RAW = window.__MW_RAW || { history: [], liked: [], favorite: [], diag: [] };
  const META = __META__;
  const pick = (o, path, dflt) => {
    let v = o;
    for (const k of path.split('.')) { if (v == null) break; v = v[k]; }
    return (v === undefined || v === null || v === '') ? dflt : v;
  };
  const conv = (it, source) => {
    const aw = (it && it.aweme_info) ? it.aweme_info : (it || {});
    const st = aw.statistics || {};
    const topics = [];
    for (const t of (aw.text_extra || aw.tag_list || [])) {
      const n = t && (t.hashtag_name || t.tag_name || t.tagName);
      if (n) topics.push(String(n).replace(/^#/, ''));
    }
    // 行为时间：观看历史/点赞都在拉页阶段按游标补好了（watch_time / like_time），
    // 接口自带的 watch_time/view_time 有就用。绝不拿 create_time（发布时间）冒充。
    let ts = Number(pick(it, 'watch_time', 0)) || Number(pick(it, 'view_time', 0)) ||
             Number(pick(it, 'last_view_time', 0)) || Number(pick(it, 'update_time', 0)) ||
             Number(pick(it, 'like_time', 0));
    if (ts > 1e12) ts = Math.floor(ts / 1000);
    // 时长：抖音 aweme 的 video.duration 是**毫秒**，直接当秒用会得到 141067 秒这种数
    const durRaw = Number(pick(aw, 'video.duration', 0)) || Number(pick(aw, 'duration', 0)) || 0;
    const dur = durRaw > 1000 ? Math.round(durRaw / 1000) : Math.round(durRaw);
    const id = String(pick(aw, 'aweme_id', ''));
    const wc = pick(it, 'watch_completed', null);
    return {
      id, videoId: id,
      title: String(pick(aw, 'desc', '') || '').trim() || '未命名视频',
      author: String(pick(aw, 'author.nickname', '') || ''),
      authorId: String(pick(aw, 'author.sec_uid', '') || ''),
      url: id ? 'https://www.douyin.com/video/' + id : '',
      occurredAt: ts ? new Date(ts * 1000).toISOString() : '',
      durationSeconds: dur > 0 ? dur : 0,
      watchCompleted: (wc === null || wc === undefined) ? null : Number(wc),
      topics: topics,
      stats: { play: Number(st.play_count || 0), digg: Number(st.digg_count || 0),
               comment: Number(st.comment_count || 0), share: Number(st.share_count || 0),
               collect: Number(st.collect_count || 0) },
      source: source,
    };
  };

  const out = { schemaVersion: 2, source: 'minibuddy-live',
                exportedAt: new Date().toISOString(),
                records: { watch_history: [], liked_videos: [], favorite_videos: [] } };
  const seen = {};
  const add = (key, source, list) => {
    for (const it of (list || [])) {
      const r = conv(it, source);
      if (!r.videoId) continue;
      const k = source + ':' + r.videoId;
      if (seen[k]) continue;
      seen[k] = 1;
      out.records[key].push(r);
    }
  };
  add('watch_history', 'history', RAW.history);
  add('liked_videos', 'like', RAW.liked);
  add('favorite_videos', 'favorite', RAW.favorite);
  out.counts = { history: out.records.watch_history.length,
                 liked: out.records.liked_videos.length,
                 favorite: out.records.favorite_videos.length };
  out.diag = RAW.diag;
  out.profileProbe = META.probe;
  out.secUid = META.secUid;
  out.sampleKeys = RAW.history.length ? Object.keys(RAW.history[0]) : [];
  out.sampleItem = RAW.history.length ? JSON.stringify(RAW.history[0]).slice(0, 900) : '';

  // 一条都没采到：先分清「真没登录」还是「登录了但接口没给数据」
  if (!out.counts.history && !out.counts.liked && !out.counts.favorite) {
    const dbg = { meFound: META.meFound, secUidFound: Boolean(META.secUid),
                  hasLoginEntry: META.hasLoginEntry, probe: META.probe,
                  href: location.href, diag: RAW.diag };
    if (!META.meFound && !META.secUid) {
      if (META.hasLoginEntry) {
        return JSON.stringify({ need_login: true, url: location.href,
                                probe: META.probe, hasLoginEntry: META.hasLoginEntry });
      }
      return JSON.stringify({ collect_empty: true, url: location.href, dbg });
    }
    return JSON.stringify({ collect_empty: true, url: location.href, dbg });
  }
  const res = JSON.stringify(out);
  try { delete window.__MW_RAW; } catch (e) { window.__MW_RAW = undefined; }
  return res;
})()
"""


# ---------------------------------------------------------------- 会话
def _pick_douyin_target(client):
    targets = client.call("Target.getTargets").get("targetInfos", [])
    pages = [t for t in targets if t.get("type") == "page"]
    for t in pages:
        if "douyin.com" in (t.get("url") or ""):
            return t
    return None


# 采集跑在用户自己的浏览器里，结束后要主动把视线送回产品页面，
# 否则用户会停在抖音页，不知道已经采完了。
_APP_PAGE_HINTS = ("127.0.0.1:8000", "localhost:8000", "127.0.0.1:5000")


def _is_app_url(url):
    """是不是本产品的页面。端口换成 8011/8020 之类也要认出来，所以按 host 判。"""
    if not url:
        return False
    if url.startswith("file://"):
        return "index.html" in url and "minibuddy" in url
    if any(h in url for h in _APP_PAGE_HINTS):
        return True
    return (url.startswith("http://127.0.0.1:") or url.startswith("http://localhost:")
            or url.startswith("http://[::1]:"))


def _focus_app_page(client):
    """把浏览器切回本产品页面。成功返回 True。

    只动「已经是产品页」的标签页——用户自己开着的抖音/B站页一律不导航、不关闭。
    """
    try:
        targets = client.call("Target.getTargets", timeout=10).get("targetInfos", [])
    except Exception:
        return False
    pages = [t for t in targets if t.get("type") == "page"]
    app_tabs = [t for t in pages if _is_app_url(t.get("url") or "")]
    for tab in app_tabs:
        sid = None
        try:
            sid = client.call("Target.attachToTarget",
                              {"targetId": tab["targetId"], "flatten": True},
                              timeout=10)["sessionId"]
            client.call("Page.bringToFront", {}, sid, timeout=10)
            return True
        except Exception:
            continue
        finally:
            if sid:
                try:
                    client.call("Target.detachFromTarget", {"sessionId": sid}, timeout=8)
                except Exception:
                    pass
    return False


def _show_tab(client, session):
    """把某个标签页切到前台。

    只有「必须用户亲自操作」（比如扫码登录）时才调——采集过程一律在后台跑，
    不抢用户正在看的页面。
    """
    try:
        client.call("Page.bringToFront", {}, session, timeout=10)
        return True
    except Exception:
        return False


def focus_app(port=8000):
    """对外接口：采集结束后由后端调用，把用户浏览器切回本产品页。

    返回 (ok, detail)。连不上浏览器时静默失败——采集本身已经成功了，
    不能因为「切不回来」把结果也一起丢掉。
    """
    client, b, ep, err, info = get_client(None)
    if err:
        return False, err
    try:
        ok = _focus_app_page(client)
    except Exception as ex:
        return False, str(ex)[:120]
    if ok:
        return True, "已切回本产品页面"
    # 一条标签页都没有：开一个新的，别让用户对着抖音页发呆
    try:
        client.call("Target.createTarget", {"url": "http://127.0.0.1:%d/" % int(port or 8000)})
        return True, "已重新打开本产品页面"
    except Exception as ex:
        return False, str(ex)[:120]


# ---------------------------------------------------------------- 连接复用
# Chromium 每建立一条新的调试连接，浏览器都会弹一次「允许远程调试」提示。
# 如果每次接口调用都新连一条，用户就会被弹窗淹没；所以进程内只保留一条连接，
# 所有请求共用，只有真正断线时才重建。
_SESSION = {"client": None, "url": "", "lock": threading.Lock()}

# 一条 CDP 连接同一时刻只能跑一个请求：连点按钮 / 前端重发会让两个采集共用同一条
# socket，第二个必然报 WinError 10038（在非套接字上操作）或「连接已关闭」。
# 用一把采集锁把并发请求排队，而不是让它们互相踩。
_COLLECT_LOCK = threading.Lock()

# 这些错误说明「连接坏了」而不是「数据/权限不对」，值得丢掉连接重连一次再试
_CONN_ERR_HINTS = (
    "10038", "10054", "10053", "10060", "非套接字", "连接已关闭",
    "broken pipe", "connection aborted", "connection reset", "connectionrefused",
    "websocket", "handshake", "connection is closed", "socket",
)


def drop_session():
    """丢弃当前连接（断线或状态不可信时调用）。"""
    with _SESSION["lock"]:
        client = _SESSION.get("client")
        _SESSION["client"] = None
        _SESSION["url"] = ""
    if client:
        try:
            client.close()
        except Exception:
            pass


# ---------------------------------------------------------------- 采集进度
# 采集要十几秒到一分钟，界面靠轮询这个状态给用户画进度条。
# B站 Cookie 方式的翻页（app.py）也写同一个状态，前端只认这一个接口。
_PROGRESS = {"pct": 0, "stage": "", "detail": "", "ts": 0.0, "active": False,
             "started": 0.0, "platform": ""}   # started 给前端算「预计还需多久」
_PROGRESS_LOCK = threading.Lock()


def set_platform(name):
    """标记这一轮采集是哪个平台（douyin / bilibili）。

    前端要靠它决定失败时给什么出口：抖音没有「示例数据」这条路，
    只有「去 IE 登录」和「重试」—— 拿示例数据顶替，出的报告和用户无关。
    """
    with _PROGRESS_LOCK:
        _PROGRESS["platform"] = str(name or "")


def set_progress(pct, stage, detail=""):
    with _PROGRESS_LOCK:
        now = time.time()
        # 只有「上一轮已经结束（active=False）」才重置起点，
        # 否则同一轮里每次调用都会把起点推到当下，预计剩余时间永远是 0。
        started = now if not _PROGRESS.get("active") else (_PROGRESS.get("started") or now)
        _PROGRESS.update({"pct": max(0, min(100, int(pct))), "stage": stage,
                          "detail": detail, "ts": now, "active": True,
                          "started": started})


def finish_progress(ok=True, detail=""):
    with _PROGRESS_LOCK:
        _PROGRESS.update({"pct": 100 if ok else _PROGRESS.get("pct", 0),
                          "stage": "done" if ok else "error",
                          "detail": detail, "ts": time.time(),
                          "active": False})


def get_progress():
    with _PROGRESS_LOCK:
        d = dict(_PROGRESS)
    st = d.get("started") or 0
    d["elapsed"] = round(time.time() - st, 1) if st else 0
    return d


# ---------------------------------------------------------------- 取消采集
# 抖音点赞翻几百上千页要几分钟。以前只有「等」和「关窗口」两个选择，
# 关窗口等于中断进程、已采的数据全丢。这里给一个协作式的取消标志：
# 翻页循环每轮看一眼，收到取消就带着已采到的数据收尾（不丢已采部分）。
_CANCEL = threading.Event()


def request_cancel():
    """前端点「取消采集」时调用。只置标志，不杀线程。"""
    _CANCEL.set()
    return True


def clear_cancel():
    """每次真正开始采集前清一次，避免上一次的取消影响这一次。"""
    _CANCEL.clear()


def is_cancelled():
    return _CANCEL.is_set()


def _pick_endpoint(browser_id=None):
    """挑选一个已开启调试的浏览器，返回 (browser, endpoint, error, info)。"""
    browsers = find_browsers()
    if not browsers:
        return None, None, "没找到 Edge 或 Chrome", {"browsers": browsers}
    ready = [b for b in browsers if b["debugging"]]
    if browser_id:
        ready = [b for b in ready if b["id"] == browser_id] or ready
    if not ready:
        return None, None, ("还没允许远程调试。请在浏览器里打开 "
                            "edge://inspect/#remote-debugging 并勾选「允许远程调试」"), \
               {"browsers": browsers, "need_debugging": True}
    for b in ready:
        ep = read_endpoint(b["dir"])
        if ep:
            return b, ep, None, {}
    return None, None, "调试端口已失效，请在浏览器里重新勾选「允许远程调试」", {"browsers": browsers}


def get_client(browser_id=None):
    """拿到可用的 CDP 连接（能复用就复用）。返回 (client, browser, endpoint, error, info)。"""
    b, ep, err, info = _pick_endpoint(browser_id)
    if err:
        return None, None, None, err, info

    with _SESSION["lock"]:
        client = _SESSION.get("client")
        if client and _SESSION.get("url") == ep["url"]:
            try:
                client.call("Browser.getVersion", timeout=6)     # 轻量探活
                return client, b, ep, None, info
            except Exception:
                try:
                    client.close()
                except Exception:
                    pass
                _SESSION["client"] = None
                _SESSION["url"] = ""
        try:
            client = cdp.CDP(ep["url"])
        except Exception as e:
            return None, None, None, (
                "浏览器结束了这次调试会话（后端重启、浏览器关闭或手动取消都会这样）。"
                "请打开 edge://inspect/#remote-debugging 重新勾选「允许远程调试」，"
                "再点一次「抖音」。原始错误：%s" % e), info
        _SESSION["client"] = client
        _SESSION["url"] = ep["url"]
        return client, b, ep, None, info


def _diag_summary(diag):
    """把逐页诊断压缩成「每个列表为什么停」。用于判断是平台到底了还是我们没抓全。"""
    out = {}
    for x in diag or []:
        if isinstance(x, dict) and x.get("stop"):
            out[str(x.get("label"))] = {"stop": x["stop"], "total": x.get("total", 0)}
    return out


def collect(browser_id=None, open_if_missing=True, days=0):
    """连接用户浏览器并采集（对外入口：串行执行 + 连接失效自动重连重试）。

    浏览器那条调试连接会被 Edge 在闲置/切页/内存回收时悄悄关掉，此时旧 socket
    还握在手里，第一次调用必然报 WinError 10038 或「连接已关闭」。以前这种错误
    直接抛给界面，用户看到的就是「失败 → 弹授权引导」的循环。现在先丢掉坏连接、
    重连一次再试，绝大多数情况用户完全无感。
    """
    if not _COLLECT_LOCK.acquire(timeout=300):
        return None, "上一次采集还在进行，请等它结束（或几秒后再点一次）", {"busy": True}
    clear_cancel()          # 每次新采集从干净状态开始，别被上一次的取消影响
    try:
        last = (None, "", {})
        for attempt in (1, 2):
            payload, err, info = _collect_once(browser_id, open_if_missing, days)
            if not err:
                return payload, None, info
            last = (payload, err, info)
            if _CANCEL.is_set():
                break       # 用户主动取消，不必再重连重试
            low = str(err).lower()
            if attempt == 1 and any(h in low for h in _CONN_ERR_HINTS):
                print(f"[抖音·实时] 连接已失效（{err}），丢弃连接重连后重试")
                drop_session()
                time.sleep(0.8)
                continue
            break
        return last
    finally:
        _COLLECT_LOCK.release()


def _collect_once(browser_id=None, open_if_missing=True, days=0):
    """连接用户浏览器并采集。返回 (payload, error, info)。

    payload 是归一化后的记录（结构与文件导入一致），可直接喂给 _ingest。
    days>0 时只采最近 N 天的观看历史（按时间倒序提前终止翻页）。
    全程复用同一条 CDP 连接，用完只 detach 会话、不关连接——关掉再连会再弹一次授权。
    """
    client, b, ep, err, info = get_client(browser_id)
    if err:
        return None, err, info

    try:
        days_i = int(days or 0)
    except (TypeError, ValueError):
        days_i = 0
    cutoff_ts = int(time.time()) - days_i * 86400 if days_i > 0 else 0

    t_collect0 = time.time()
    session = None
    created_tid = None          # 由我们新开的抖音标签页，采完要关掉
    keep_open = False           # 需要用户继续在抖音页操作（登录）时不关
    dropped = False             # 连接已丢弃时不要再碰它
    try:
        set_progress(3, "connect", "正在连接 %s…" % b["label"])
        target = _pick_douyin_target(client)
        if not target and not open_if_missing:
            finish_progress(False, "浏览器里没有打开抖音页面")
            return None, "浏览器里没有打开抖音页面", {"browser": b["label"]}
        if not target:
            # 新开的抖音标签页会到前台（用户能看到它在干活），采完立刻切回产品页
            created = client.call("Target.createTarget", {"url": _DOUYIN_HOME})
            tid = created["targetId"]
            created_tid = tid
            session = client.call("Target.attachToTarget",
                                  {"targetId": tid, "flatten": True})["sessionId"]
            client.call("Page.enable", {}, session)
            # 等首屏与风控组件跑完
            set_progress(6, "connect", "已打开抖音页面，等它加载…")
            for _ in range(15):
                time.sleep(0.4)
                try:
                    href = client.eval("location.href", session)
                except Exception:
                    continue
                if href and "douyin.com" in href:
                    break
            time.sleep(1.2)
        else:
            session = client.call("Target.attachToTarget",
                                  {"targetId": target["targetId"],
                                   "flatten": True})["sessionId"]
            client.call("Page.enable", {}, session)
            # 不 bringToFront：用户自己开着的抖音标签页，采集时也不把视线抢过去
        set_progress(9, "connect", "已连上抖音页面")

        # —— 阶段一：身份探测（登录判定 + sec_uid）——
        # 这一步必须在标签页还醒着的时候做：页面刚加载完或标签页被浏览器节流时，
        # 一次 Runtime.evaluate 可能 30 秒都等不到结果（用户看到的就是 timeout）。
        # 所以：先等页面 readyState 完成，超时就把标签页唤醒重试一次，再继续。
        set_progress(11, "identity", "正在确认登录状态…")
        try:
            for _ in range(12):
                if client.eval("document.readyState", session, timeout=5) == "complete":
                    break
                time.sleep(0.8)
        except Exception:
            pass

        meta = None
        for attempt in (1, 2):
            try:
                meta = json.loads(client.eval(_META_JS, session, await_promise=True, timeout=45))
                break
            except TimeoutError as te:
                if attempt == 2:
                    raise
                print(f"[抖音·实时] 身份探测超时，唤醒标签页后重试：{te}")
                set_progress(12, "identity", "页面响应慢，正在重试一次…")
                _show_tab(client, session)      # 可见标签页的脚本不会被节流
                time.sleep(1.2)

        sec_uid = meta.get("secUid") or ""
        me_found = bool(meta.get("meFound"))
        has_login_entry = bool(meta.get("hasLoginEntry"))
        if not me_found and not sec_uid and has_login_entry:
            keep_open = True      # 只有这种情况才把抖音推到前台：需要用户扫码
            _show_tab(client, session)
            finish_progress(False, "抖音还没登录，请在打开的页面里扫码")
            print(f"[抖音·实时] 判定未登录：probe={str(meta.get('probe'))[:200]} "
                  f"hasLoginEntry={has_login_entry}")
            return None, "浏览器里的抖音还没登录，请在打开的页面里登录后重试", \
                   {"browser": b["label"], "need_login": True}

        # 登录状态已经确认（该看的都看完了），现在把视线送回产品页：
        # 剩下的逐页拉取在这个后台标签页里跑，用户不用盯着抖音。
        if _focus_app_page(client):
            set_progress(13, "identity", "已切回本页，正在后台读取抖音数据…")

        # —— 阶段二：逐页拉取三个列表（每页更新一次进度）——
        # exp_pages 是给进度条用的预期页数（history 实测只放行约 490 条≈25 页，
        # liked 每页约 19 条）。翻超了进度就停在段尾等收尾，不会倒退。
        #
        # liked 页数上限必须跟着用户选的范围走：每页约 19 条、重度用户一天点 200 个赞
        # ≈ 11 页/天（实测 7 天 = 1413 条 / 76 页）。固定 300 页只装得下约 5700 条，
        # 总点赞 5 万量级的账号选 30 天就会撞上限被截断（30 天约 320 页）。
        # 现在按天给 35 页（≈3 倍余量）：7 天 305 页、30 天 1110 页。
        # 封顶 1500 页 ≈ 2.8 万条 ≈ 近 5 个月——5 万条点赞全部翻完要 2500 页，
        # 纯逐页翻 15 分钟以上，对茧房判断也没有增量信息，所以到顶就停并明确提示。
        # 选了范围时真正的刹车是 cutoff（翻到 N 天前就停），页数只是保险丝。
        liked_pages = max(120, min(1500, days_i * 35 + 60)) if days_i > 0 else 1500
        liked_exp = max(76, days_i * 12) if days_i > 0 else 600
        client.eval("window.__MW_RAW = undefined; 'ok'", session)
        SOURCES = [
            # (源, 页数上限, 进度条预期页数, 进度起点, 进度终点, 时间预算秒)
            ("history", 120, 25, 13, 55, 300),
            ("liked", liked_pages, liked_exp, 55, 76, 900),
            ("favorite", 30, 25, 76, 79, 300),
        ]
        labels = {"history": "观看历史", "liked": "喜欢的视频", "favorite": "收藏"}
        diag_summary = []
        for src, max_pages, exp_pages, p0, p1, budget in SOURCES:
            if src == "liked" and not sec_uid:
                continue
            # 用户点了「取消采集」：剩下的源整段跳过，已采的部分照常入库
            if _CANCEL.is_set():
                diag_summary.append({"label": src, "stop": "cancelled", "total": 0, "pages": 0})
                print(f"[抖音·实时] {labels[src]}：用户取消，未开始读取")
                break
            t_src = time.time()
            cursor, last_first, page, kept_total = 0, "", 0, 0
            stop_reason = "max_pages"
            while page < max_pages:
                # 取消要在一页之内响应：点赞翻一页约 0.3s，用户点了取消不该再等几分钟
                if _CANCEL.is_set():
                    stop_reason = "cancelled"
                    print(f"[抖音·实时] {labels[src]}：用户取消，按已取 {kept_total} 条收尾")
                    break
                # 时间预算兜底：点赞翻上千页要几分钟，万一接口异常一直给新游标，
                # 不能让用户干等。超时就带着已拿到的数据收尾。
                if time.time() - t_src > budget:
                    stop_reason = "time_budget"
                    print(f"[抖音·实时] {labels[src]}：超过 {budget}s 预算，按已取 {kept_total} 条收尾")
                    break
                state = {"source": src, "cursor": cursor, "lastFirstId": last_first,
                         "cutoff": cutoff_ts, "secUid": sec_uid, "page": page}
                js = _PAGE_JS.replace("__STATE__", json.dumps(state), 1)
                r = json.loads(client.eval(js, session, await_promise=True, timeout=30))
                page += 1
                stop = r.get("stop") or ""
                if stop == "error":
                    stop_reason = "error"
                    break
                if stop == "dup":
                    stop_reason = "dup"
                    break
                last_first = r.get("firstId") or last_first
                kept_total += int(r.get("kept") or 0)
                frac = min(1.0, page / float(exp_pages))
                set_progress(p0 + (p1 - p0) * frac, src,
                             "正在读取%s：%d 页 / 约 %d 条" % (labels[src], page, kept_total))
                if stop:
                    stop_reason = stop
                    break
                cursor = int(r.get("nextCursor") or 0)
                time.sleep(0.12)   # 礼仪间隔：0.26s 太保守，0.12s 实测不触发风控
            used = round(time.time() - t_src, 1)
            diag_summary.append({"label": src, "stop": stop_reason, "total": kept_total,
                                 "pages": page, "sec": used})
            print(f"[抖音·实时] {labels[src]}：{kept_total} 条 / {page} 页 / {used}s / stop={stop_reason}")
            # 撞上限要明说：否则用户以为「最近 90 天」只有这么多，其实是没翻到底。
            tip = ""
            if stop_reason in ("max_pages", "time_budget"):
                tip = "（已到本次翻页上限 %d 页，更早的记录未采集）" % page
            set_progress(p1, src, "%s读取完成：%d 条%s" % (labels[src], kept_total, tip))

        # —— 阶段三：转换 / 去重 / 无数据时的登录判定 ——
        set_progress(82, "convert", "正在整理与去重…")
        meta_json = json.dumps({"meFound": me_found, "secUid": sec_uid,
                                "hasLoginEntry": has_login_entry,
                                "probe": meta.get("probe", "")}, ensure_ascii=False)
        finalize_js = _FINALIZE_JS.replace("__META__", meta_json, 1)
        try:
            raw = client.eval(finalize_js, session, await_promise=True, timeout=90)
        except TimeoutError as te:
            # 后台标签页被节流时这一步也可能超时：唤醒重来一次（读操作，重复跑无副作用）
            print(f"[抖音·实时] 收尾整理超时，唤醒标签页后重试：{te}")
            set_progress(83, "convert", "页面响应慢，正在重试收尾…")
            _show_tab(client, session)
            time.sleep(1.2)
            raw = client.eval(finalize_js, session, await_promise=True, timeout=90)
        data = json.loads(raw) if isinstance(raw, str) else (raw or {})

        if data.get("need_login"):
            keep_open = True      # 只有这种情况才把抖音推到前台：需要用户扫码
            _show_tab(client, session)
            finish_progress(False, "抖音还没登录，请在打开的页面里扫码")
            print(f"[抖音·实时] 判定未登录：probe={str(data.get('probe'))[:200]} "
                  f"hasLoginEntry={data.get('hasLoginEntry')}")
            return None, "浏览器里的抖音还没登录，请在打开的页面里登录后重试", \
                   {"browser": b["label"], "need_login": True,
                    "url": data.get("url", "")}

        if data.get("collect_empty"):
            dbg = data.get("dbg") or {}
            finish_progress(False, "已确认登录但接口一条记录都没返回")
            print(f"[抖音·实时] 已确认登录但采到 0 条（接口/风控问题）："
                  f"{json.dumps(dbg, ensure_ascii=False)[:600]}")
            return None, ("抖音确认你已登录，但接口一条记录都没返回——多半是风控临时拦了接口。"
                          "可以先在抖音页随便刷几个视频再回来重试；还不行就改用「导入记录」。"), \
                   {"browser": b["label"], "collect_empty": True, "dbg": dbg}

        # 把逐页诊断合并进 data（接口/页面结构与旧版单脚本保持一致）
        data["diag"] = list(data.get("diag") or []) + diag_summary

        counts = data.get("counts") or {}
        total = sum(int(counts.get(k) or 0) for k in counts)
        if not total:
            finish_progress(False, "接口没有返回记录")
            return None, ("接口没有返回记录。可能账号里没有观看历史，"
                          "或页面被风控，可改用「导入记录」"), \
                   {"browser": b["label"], "counts": counts}
        set_progress(90, "ingest", "共 %d 条，正在入库…" % total)
        # 收藏接口被抖音改过路径时会返回 "Unsupported path(Janus)"
        # —— 这不是「你没收藏」，要如实告诉用户，别让 0 条被当成空收藏夹。
        fav_broken = any(
            str(x.get("label")) == "favorite" and "Unsupported" in str(x.get("raw") or "")
            for x in (data.get("diag") or [])
        )
        return data, None, {"browser": b["label"], "counts": counts, "port": ep["port"],
                            "days": days_i, "cutoff": cutoff_ts,
                            "favorite_unsupported": fav_broken,
                            # 用户中途点了取消：数据是「已采到的部分」，前端要照实说明
                            "cancelled": _CANCEL.is_set(),
                            "elapsed": round(time.time() - t_collect0, 1),
                            "diag": data.get("diag"), "profile": data.get("profileProbe"),
                            "stop": _diag_summary(data.get("diag")),
                            "sampleKeys": data.get("sampleKeys"),
                            "sampleItem": data.get("sampleItem"),
                            "secUid": data.get("secUid", "")}
    except Exception as e:
        dropped = True
        drop_session()          # 连接状态已不可信，丢掉，下次重连
        finish_progress(False, str(e)[:120])
        return None, "%s 采集出错：%s" % (b["label"], e), {"browser": b["label"]}
    finally:
        if session and not dropped:
            try:
                client.eval("window.__MW_RAW = undefined", session)
            except Exception:
                pass
        if session:
            try:
                client.call("Target.detachFromTarget", {"sessionId": session}, timeout=15)
            except Exception:
                pass
        # 采完立刻把浏览器还回产品页：自己开的抖音标签页顺手关掉，
        # 用户原本就有的页面一律不关，只把视线切回产品页。
        # 出错（dropped）也要切——采集失败更不能把人扔在抖音页上。
        # 只有 keep_open（需要用户扫码登录）才让人留在抖音页。
        if not keep_open:
            if created_tid and not dropped:
                try:
                    client.call("Target.closeTarget", {"targetId": created_tid},
                                timeout=10)
                except Exception:
                    pass
            try:
                _focus_app_page(client)
            except Exception:
                pass
