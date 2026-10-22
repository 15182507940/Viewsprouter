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
    return out


def read_endpoint(profile_dir):
    """读 profile 下的 DevToolsActivePort，返回 {'url','port'} 或 None。"""
    path = os.path.join(profile_dir, "DevToolsActivePort")
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.read().strip().splitlines()
        port = int(lines[0].strip())
        route = lines[1].strip() if len(lines) > 1 else ""
    except Exception:
        return None
    if not (0 < port < 65536) or not route.startswith("/devtools/browser"):
        return None
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/json/version" % port, timeout=2) as r:
            info = json.loads(r.read().decode())
    except Exception:
        return None       # 文件是上次的残留，端口已经不在了
    return {"url": "ws://127.0.0.1:%d%s" % (port, route),
            "port": port, "browser": info.get("Browser", "")}


# ---------------------------------------------------------------- 页面内脚本
# 在抖音页面主世界执行：签名由页面自己的 SDK 负责，这里只调它自己的接口。
_COLLECT_JS = r"""
(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const api = async (u) => {
    const r = await fetch(u, { credentials: 'include' });
    const t = await r.text();
    try { return JSON.parse(t); } catch (e) { return { __raw: String(t).slice(0, 120) }; }
  };
  const num = v => (typeof v === 'number' && isFinite(v)) ? v : 0;

  let me = null;
  try {
    const j = await api('https://www.douyin.com/aweme/v1/web/user/profile/self/?');
    if (j && j.user && j.user.sec_uid) me = j.user;
  } catch (e) {}
  if (!me) return JSON.stringify({ need_login: true, url: location.href });

  const pages = async (makeUrl, pickList, pickCursor, maxPages, label) => {
    let out = [], cursor = 0;
    for (let p = 0; p < maxPages; p++) {
      let d;
      try { d = await api(makeUrl(cursor)); } catch (e) { break; }
      const list = pickList(d) || [];
      out = out.concat(list);
      if (!list.length || !d || !d.has_more) break;
      const next = pickCursor(d);
      if (!next || next === cursor) break;
      cursor = next;
      await sleep(380);
    }
    return out;
  };

  const history = await pages(
    c => 'https://www.douyin.com/aweme/v1/web/history/read/?count=20&cursor=' + c,
    d => d && d.aweme_list,
    d => num(d.max_cursor) || num(d.cursor),
    12);

  const liked = await pages(
    c => 'https://www-hj.douyin.com/aweme/v1/web/aweme/favorite/?sec_user_id=' +
         encodeURIComponent(me.sec_uid) + '&count=18&max_cursor=' + c +
         '&min_cursor=0&publish_video_strategy_type=2',
    d => d && d.aweme_list,
    d => num(d.max_cursor),
    12);

  const favorite = await pages(
    c => 'https://www-hj.douyin.com/aweme/v1/web/aweme/listcollection/?count=10&cursor=' + c,
    d => (d && d.aweme_list) || (d && d.collect_list),
    d => num(d.cursor) || num(d.max_cursor),
    8);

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
    let ts = Number(pick(it, 'watch_time', 0)) || Number(pick(it, 'view_time', 0)) ||
             Number(pick(it, 'last_view_time', 0)) || Number(pick(aw, 'create_time', 0));
    if (ts > 1e12) ts = Math.floor(ts / 1000);
    const dur = Math.round(Number(pick(aw, 'video.duration', 0)) || Number(pick(aw, 'duration', 0)) / 1000);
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
  add('watch_history', 'history', history);
  add('liked_videos', 'like', liked);
  add('favorite_videos', 'favorite', favorite);
  out.counts = { history: out.records.watch_history.length,
                 liked: out.records.liked_videos.length,
                 favorite: out.records.favorite_videos.length };
  return JSON.stringify(out);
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


def collect(browser_id=None, open_if_missing=True):
    """连接用户浏览器并采集。返回 (payload, error, info)。

    payload 是归一化后的记录（结构与文件导入一致），可直接喂给 _ingest。
    """
    browsers = find_browsers()
    if not browsers:
        return None, "没找到 Edge 或 Chrome", {}

    ready = [b for b in browsers if b["debugging"]]
    if browser_id:
        ready = [b for b in ready if b["id"] == browser_id] or ready
    if not ready:
        return None, ("还没允许远程调试。请在浏览器里打开 "
                      "edge://inspect/#remote-debugging 并勾选「允许远程调试」"), \
               {"browsers": browsers, "need_debugging": True}

    last_err = ""
    for b in ready:
        ep = read_endpoint(b["dir"])
        if not ep:
            continue
        try:
            client = cdp.CDP(ep["url"])
        except Exception as e:
            last_err = "连接失败：%s" % e
            continue

        try:
            target = _pick_douyin_target(client)
            if not target and not open_if_missing:
                return None, "浏览器里没有打开抖音页面", {"browser": b["label"]}
            if not target:
                created = client.call("Target.createTarget", {"url": _DOUYIN_HOME})
                tid = created["targetId"]
                session = client.call("Target.attachToTarget",
                                      {"targetId": tid, "flatten": True})["sessionId"]
                client.call("Page.enable", {}, session)
                # 等首屏与风控组件跑完
                import time as _t
                for _ in range(20):
                    _t.sleep(0.7)
                    try:
                        href = client.eval("location.href", session)
                    except Exception:
                        continue
                    if href and "douyin.com" in href:
                        break
                _t.sleep(3)
            else:
                session = client.call("Target.attachToTarget",
                                      {"targetId": target["targetId"],
                                       "flatten": True})["sessionId"]
                client.call("Page.enable", {}, session)
                try:
                    client.call("Page.bringToFront", {}, session)
                except Exception:
                    pass

            raw = client.eval(_COLLECT_JS, session, await_promise=True, timeout=180)
            data = json.loads(raw) if isinstance(raw, str) else (raw or {})

            if data.get("need_login"):
                return None, "浏览器里的抖音还没登录，请在打开的页面里登录后重试", \
                       {"browser": b["label"], "need_login": True,
                        "url": data.get("url", "")}

            counts = data.get("counts") or {}
            total = sum(int(counts.get(k) or 0) for k in counts)
            if not total:
                return None, ("接口没有返回记录。可能账号里没有观看历史，"
                              "或页面被风控，可改用「导入记录」"), \
                       {"browser": b["label"], "counts": counts}
            return data, None, {"browser": b["label"], "counts": counts, "port": ep["port"]}
        except Exception as e:
            last_err = "%s 采集出错：%s" % (b["label"], e)
        finally:
            try:
                client.close()
            except Exception:
                pass

    return None, last_err or "连接浏览器失败", {"browsers": browsers}
