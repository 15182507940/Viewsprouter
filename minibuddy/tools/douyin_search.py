"""douyin_search：拿用户给的兴趣词，在抖音站内搜索页取公开视频结果。

设计红线（与 douyin_login.py / douyin_console.js 完全一致）：
  · 不实现、不伪造 a_bogus / X-Bogus 等任何签名；搜索请求由抖音页面自己发出，
    我们只 hook 页面已经收到的响应 / 读页面已经渲染出来的卡片。
  · 不读用户自己的观看历史 / 点赞 / 收藏 / 关注，也不碰 cookie 的值。
  · 后端直接 GET douyin.com/search/<词> 只会拿到反爬 JS 壳（实测 200 / 0 条视频），
    所以这一步只能发生在本机浏览器里的抖音页面上下文。

自启浏览器（2026-11-14）：不再要求用户手动开 edge://inspect。软件会自己拉起
一个**独立 profile** 的 Chrome/Edge，profile 放在本机 %LOCALAPPDATA% 下，
不随工程、不随 exe 分发；首次在弹出来的窗口里扫码登录一次，之后长期复用。
用户已经开了允许远程调试的浏览器时优先复用，不会重复弹窗。
没找到浏览器 / 没登录 / 页面没出结果，一律快速返回空 + 原因，**绝不编内容**，
也不影响 B 站资源池。

产出与 creator_hunt 的 pool row 同形，额外带 platform="抖音" / dy=True，
报告里按来源标「抖音·站内搜索」。
"""
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request

MAX_WORDS = 6          # 一次检测最多搜 6 个词（按 8 大类各取一个，来源更宽）
FIRST_WAIT = 3.0       # 搜索页首屏渲染
SCROLL_WAIT = 1.2      # 滚一屏触发下一批
MAX_ITEMS = 12         # 总共最多收 12 条候选，交给下游按关键词再筛
PER_WORD = 6           # 每词候选上限：宁可多收候选，也不硬凑低质内容

# 2026-11-15：用户反馈「抖音资源低质量、分类杂乱」。实测报告里健身词下
# 混进《第五人格》整活、20 秒碎片、2260 赞的路人视频——根因是搜索页 hook
# 会把「相关推荐 / 猜你喜欢」一起收进来，而旧版只挡带货词、只要 500 赞。
MIN_SEC = 45           # 短于 45 秒的口播碎片不收
MIN_DIGG = 1500        # 点赞下限（原 500）
MIN_COLLECT = 300      # 收藏下限（原 100）
MAX_TAGS = 6           # 抖音标题普遍带话题，只拦极端堆砌，不误杀正常教学片

# 抖音短视频的垃圾内容，和 B 站那套不是一回事（B 站拦实况/开箱/考点，
# 抖音拦带货/短剧/引流）。宁可少收也不让「穿搭」栏里出现卖课广告。
_BAD_TITLE = (
    "直播回放", "小黄车", "橱窗", "下单", "领券", "团购", "优惠券", "包邮",
    "抽奖", "私信", "加微", "关注我", "点个关注", "同款", "链接在",
    "短剧", "全集", "第1集", "第一集", "广告", "招商", "加盟", "招代理",
    # 搜索页「相关推荐」里最常见的整活 / 游戏实况 / 蹭词内容
    "猎奇", "整活", "恶搞", "鬼畜", "混剪", "名场面", "高燃", "挑战",
    "排到", "排位", "人榜", "牵制", "追光逐梦", "互阴", "戏哥", "切片",
    "录屏", "实况", "试玩", "整点活", "多离谱", "卡点", "BGM", "背景音乐",
    "交友", "白嫖", "军粮", "名侦探", "未解之谜",
    # 游戏对战实况 / 抽卡片段：标题带游戏名，但只是打一局的录屏
    "开局", "对面：", "掉血", "连招", "上分", "对局", "抽卡", "氪金",
    "秒了", "打爆", "实战解说",
)
_BAD_AUTHOR = ("官方旗舰店", "专卖店", "好物推荐", "带货", "福利官",
               "短剧", "影视剪辑", "素材号")

# 平台活动投稿：标题里挂的是活动话题，本质是营销位不是内容。
_PLATFORM_TAG = ("充能计划", "抖音精选", "我在抖音看动漫", "次元季", "创作灵感")
# 「讲清楚一件事」的标记：4 个以上话题标签、又没一个这类词的，按标题党丢掉。
_GOOD_MARK = ("教程", "教学", "入门", "讲解", "解析", "原理", "为什么",
              "技巧", "科普", "知识", "分析", "攻略", "干货", "实测",
              "测评", "对比", "发展史", "设计", "制作", "训练", "复盘",
              "指南", "拆解", "逻辑", "结构", "面料", "配方", "做法")

# 在页面导航前注入：只读页面自己 fetch / XHR 回来的 JSON。
# 不构造请求、不改请求参数、不碰签名。
_HOOK_JS = r"""
(() => {
  window.__MWS = { items: {} };
  const keep = (txt) => {
    if (!txt || typeof txt !== 'string' || txt.indexOf('aweme_id') < 0) return;
    try {
      const walk = (o, depth) => {
        if (!o || typeof o !== 'object' || depth > 9) return;
        if (Array.isArray(o)) { o.forEach(x => walk(x, depth + 1)); return; }
        const aw = o.aweme_info || (o.aweme_id ? o : null);
        if (aw && aw.aweme_id && String(aw.aweme_id).length > 8) {
          window.__MWS.items[String(aw.aweme_id)] = aw;
        }
        for (const k in o) {
          const v = o[k];
          if (v && typeof v === 'object') walk(v, depth + 1);
        }
      };
      walk(JSON.parse(txt), 0);
    } catch (e) {}
  };
  const of = window.fetch;
  window.fetch = function () {
    const p = of.apply(this, arguments);
    try {
      p.then(r => { try { r.clone().text().then(keep); } catch (e) {} }).catch(() => {});
    } catch (e) {}
    return p;
  };
  const os = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.send = function () {
    try {
      this.addEventListener('load', () => {
        try { keep(this.responseText); } catch (e) {}
      });
    } catch (e) {}
    return os.apply(this, arguments);
  };
})();
"""

# hook 没接住时（页面改版 / 结果走别的通道）退到 DOM 卡片：
# 只取页面上真实存在的视频链接和卡片文字，不猜 id、不编标题。
_DOM_JS = r"""
(() => {
  const out = [], seen = {};
  for (const a of document.querySelectorAll('a[href*="/video/"]')) {
    const m = String(a.getAttribute('href') || '').match(/video\/(\d{8,})/);
    if (!m || seen[m[1]]) continue;
    seen[m[1]] = 1;
    const box = a.closest('li') || (a.parentElement && a.parentElement.parentElement) || a;
    const txt = String(box.innerText || a.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 260);
    out.push({ aweme_id: m[1], desc: txt, _dom: true });
  }
  return JSON.stringify(out.slice(0, 40));
})()
"""

_READ_JS = r"""
JSON.stringify(Object.values(window.__MWS ? window.__MWS.items : {}).slice(0, 60))
"""

# ---------------------------------------------------------------- 自启浏览器
# 登录态绝不写进工程目录 / 随包资源：放在本机用户目录，发版时不带它。
_PORT_RANGE = (9222, 9234)
_PROFILE_DIR = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
    "MiniWorkBuddy", "dy-browser-profile")


def _browser_exe():
    """定位本机 Chrome / Edge 可执行文件，找不到返回空串。"""
    cands = []
    for key in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        base = os.environ.get(key)
        if not base:
            continue
        cands += [
            os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"),
        ]
    import shutil
    for exe in ("msedge.exe", "chrome.exe", "msedge", "chrome"):
        cands.append(shutil.which(exe) or "")
    for p in cands:
        if p and os.path.isfile(p):
            return p
    return ""


def _port_ws(port):
    """端口上真有 CDP 才返回 webSocketDebuggerUrl，否则空串。

    先做一次 socket 连接预检：对全关的端口，urlopen 会各自等满超时
    （实测 12 个端口白等 5.6 秒，正好卡在出报告的主流程上）。
    """
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.05):
            pass
    except Exception:
        return ""
    try:
        url = "http://127.0.0.1:%d/json/version" % port
        with urllib.request.urlopen(url, timeout=0.5) as r:
            d = json.loads(r.read().decode("utf-8", "ignore"))
        return d.get("webSocketDebuggerUrl") or ""
    except Exception:
        return ""


def _idle_port():
    for p in range(*_PORT_RANGE):
        try:
            with socket.create_connection(("127.0.0.1", p), timeout=0.12):
                continue
        except Exception:
            return p
    return 0


def ensure_browser(launch=True):
    """拿到 CDP endpoint（{url: ws://...}），返回 (ep, 说明)。

    顺序：① 复用用户已经允许远程调试的浏览器（douyin_live._pick_endpoint）；
    ② 复用本软件上次拉起、现在还活着的实例；③ 自己拉起一个独立 profile 的
    Chrome/Edge。launch=False 时只做 ①②（给离线回归测试用，不弹窗口）。
    """
    try:
        try:
            import douyin_live as DY
        except ImportError:
            _mb = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if _mb not in sys.path:
                sys.path.insert(0, _mb)
            import douyin_live as DY
        _b, ep, err, _info = DY._pick_endpoint()
        if ep and not err:
            # profile 里残留的 DevToolsActivePort 会指向一个早就关掉的浏览器。
            # 不验证就复用，后面会白等 3 秒握手、还不会走到自启那一步（实测）。
            try:
                _u = urllib.parse.urlparse(ep["url"])
                ws = _port_ws(_u.port or 9222)
                if ws:
                    return {"url": ws}, "复用已开启远程调试的浏览器"
            except Exception:
                pass
    except Exception:
        pass

    for port in range(*_PORT_RANGE):
        ws = _port_ws(port)
        if ws:
            return {"url": ws}, "复用软件已启动的浏览器（端口 %d）" % port

    if not launch:
        return None, "本机没有可用的浏览器调试端口"
    exe = _browser_exe()
    if not exe:
        return None, "没找到 Chrome / Edge，无法自动启动"
    port = _idle_port()
    if not port:
        return None, "没有可用的浏览器调试端口"
    try:
        os.makedirs(_PROFILE_DIR, exist_ok=True)
    except Exception as e:
        return None, "浏览器配置目录建不起来：%s" % type(e).__name__
    args = [
        exe,
        "--remote-debugging-port=%d" % port,
        "--user-data-dir=" + _PROFILE_DIR,
        "--remote-allow-origins=*",
        "--no-first-run",
        "--no-default-browser-check",
        "https://www.douyin.com/",
    ]
    try:
        kw = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if sys.platform == "win32":
            kw["creationflags"] = 0x00000008 | 0x00000200   # 独立进程，不占控制台
        subprocess.Popen(args, **kw)
    except Exception as e:
        return None, "自动启动浏览器失败：%s" % type(e).__name__

    deadline = time.time() + 9.0
    while time.time() < deadline:
        ws = _port_ws(port)
        if ws:
            return {"url": ws}, ("已自动拉起浏览器（端口 %d）；首次请在弹出的窗口里"
                                 "登录一次抖音，之后自动复用" % port)
        time.sleep(0.35)
    return None, "浏览器已启动但调试端口没就绪"


def _wan(n):
    try:
        n = int(n or 0)
    except (TypeError, ValueError):
        return ""
    if n >= 10000:
        return "%.1f万" % (n / 10000.0)
    return str(n)


def _sec(aw):
    """抖音 video.duration 是毫秒，历史接口踩过这个坑（141067 秒）。"""
    d = (aw.get("video") or {}).get("duration") or aw.get("duration") or 0
    try:
        d = int(d)
    except (TypeError, ValueError):
        return 0
    if d > 1000:
        d = d // 1000
    return d if 0 < d <= 7200 else 0


def _mmss(aw):
    d = _sec(aw)
    return "%d:%02d" % (d // 60, d % 60) if d else ""


def _ok(title, aw):
    """抖音站内结果的粗筛：标题干净、有长度、有人验证过。

    标题是否真的命中搜索词由 search_resources 用 keyword_pool.match 复核——
    hook 会连「相关推荐」一起收进来，光看搜索词是不够的。
    """
    if not title or len(title) < 8:
        return False
    if any(b in title for b in _BAD_TITLE):
        return False
    if any(b in title for b in _PLATFORM_TAG):
        return False
    if title.count("#") > MAX_TAGS:
        return False
    if title.count("#") >= 4 and not any(m in title for m in _GOOD_MARK):
        return False
    author = str((aw.get("author") or {}).get("nickname") or "")
    if any(b in author for b in _BAD_AUTHOR):
        return False
    if aw.get("_dom"):
        return True                      # DOM 卡片没有统计字段，只过标题关
    st = aw.get("statistics") or {}
    digg = int(st.get("digg_count") or 0)
    collect = int(st.get("collect_count") or 0)
    # 抖音搜索结果 statistics.play_count 常常是 0，不能拿播放量当门槛。
    # 用点赞 / 收藏数挡掉没人验证过的内容。
    if not (digg >= MIN_DIGG or collect >= MIN_COLLECT):
        return False
    sec = _sec(aw)
    if sec and sec < MIN_SEC:            # 拿不到时长的 DOM 卡片不误杀
        return False
    return True


def _row(aw, kw):
    aid = str(aw.get("aweme_id") or "")
    if not aid or not aid.isdigit():
        return None
    title = str(aw.get("desc") or "").strip()
    if aw.get("_dom"):
        # 卡片文字一般是「标题 作者 点赞数」，首段当标题，去掉尾部数字串
        title = re.sub(r"\s*\d+(\.\d+)?[万亿]?\s*$", "", title).strip()
    if not _ok(title, aw):
        return None
    st = aw.get("statistics") or {}
    au = aw.get("author") or {}
    sec = str(au.get("sec_uid") or "")
    play = int(st.get("play_count") or 0)
    fav = int(st.get("collect_count") or 0)
    url = "https://www.douyin.com/video/" + aid
    bits = []
    if _mmss(aw):
        bits.append(_mmss(aw))
    if st.get("digg_count"):
        bits.append("%s赞" % _wan(st.get("digg_count")))
    if fav:
        bits.append("%s收藏" % _wan(fav))
    return {
        "who": str(au.get("nickname") or "") or "抖音创作者",
        "mid": sec,
        "space": ("https://www.douyin.com/user/" + sec) if sec else url,
        "fans_text": "", "proof": "", "seed": False,
        "platform": "抖音", "dy": True, "kw": kw,
        "video": {
            "title": title, "url": url, "duration": _mmss(aw),
            "play_text": _wan(play) if play else "",
            "fav_text": _wan(fav) if fav else "",
            "fav_rate": round(fav / play, 4) if play else 0.0,
            "bvid": aid, "extra": " · ".join(bits),
        },
    }


def _one(client, kw):
    """在一个后台标签页里搜一个词，返回 (rows, reason)。"""
    tid = sid = None
    try:
        r = client.call("Target.createTarget",
                        {"url": "about:blank", "background": True}, timeout=12)
        tid = r.get("targetId")
        if not tid:
            return [], "浏览器没开出新标签页"
        sid = client.call("Target.attachToTarget",
                          {"targetId": tid, "flatten": True}, timeout=12).get("sessionId")
        client.call("Page.enable", {}, sid, timeout=10)
        client.call("Page.addScriptToEvaluateOnNewDocument",
                    {"source": _HOOK_JS}, sid, timeout=10)
        url = "https://www.douyin.com/search/" + urllib.parse.quote(str(kw))
        client.call("Page.navigate", {"url": url}, sid, timeout=15)
        time.sleep(FIRST_WAIT)
        try:
            client.eval("window.scrollTo(0, document.body.scrollHeight); 'ok'", sid, timeout=10)
            time.sleep(SCROLL_WAIT)
        except Exception:
            pass
        raw = client.eval(_READ_JS, sid, timeout=15)
        items = json.loads(raw) if isinstance(raw, str) and raw.strip().startswith("[") else []
        if not items:
            raw2 = client.eval(_DOM_JS, sid, timeout=15)
            items = json.loads(raw2) if isinstance(raw2, str) and raw2.strip().startswith("[") else []
        rows = []
        for aw in items:
            if not isinstance(aw, dict):
                continue
            row = _row(aw, kw)
            if row:
                rows.append(row)
            if len(rows) >= PER_WORD:
                break
        reason = "" if rows else "抖音搜索页没返回可用结果（可能未登录或页面改版）"
        return rows, reason
    except Exception as e:
        return [], "%s: %s" % (type(e).__name__, str(e)[:120])
    finally:
        if tid:
            try:
                client.call("Target.closeTarget", {"targetId": tid}, timeout=10)
            except Exception:
                pass
        if sid:
            try:
                client.call("Target.detachFromTarget", {"sessionId": sid}, timeout=8)
            except Exception:
                pass


def collect(words, limit=MAX_ITEMS, launch=True):
    """按关键词在抖音站内搜。返回 (rows, diag)。

    launch=False 只复用已有浏览器、绝不弹窗口（离线回归用）。
    任何一步失败都只返回原因，不抛异常、不编内容，主流程照常出 B 站资源池。
    """
    words = [str(w).strip() for w in (words or []) if str(w).strip()]
    if not words:
        return [], {"tried": 0, "reason": "没有可用的关键词", "browser": ""}
    # 不走 DY.get_client()：它的握手是 4/8/12/16 秒阶梯重试，浏览器没开时
    # 会白等 40 秒，正好卡在生成报告的主流程上（实测 40.1s）。
    # ensure_browser 先做毫秒级端口预检，需要时自己拉起浏览器，再 3 秒单次握手。
    try:
        ep, how = ensure_browser(launch=launch)
    except Exception as e:
        return [], {"tried": 0, "reason": "浏览器预检失败：%s" % type(e).__name__,
                    "browser": "error"}
    if not ep:
        return [], {"tried": 0, "reason": how, "browser": "unavailable"}
    # 端口都连不上就别等 WebSocket 握手了（浏览器关了但 profile 还在的常见情况）
    try:
        _u = urllib.parse.urlparse(ep["url"])
        with socket.create_connection((_u.hostname, _u.port or 9222), timeout=0.5):
            pass
    except Exception:
        return [], {"tried": 0, "reason": "浏览器调试端口连不上", "browser": how}
    try:
        try:
            import cdp
        except ImportError:
            _mb = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if _mb not in sys.path:
                sys.path.insert(0, _mb)
            import cdp
        client = cdp.CDP(ep["url"], timeout=3)
        client.call("Browser.getVersion", timeout=3)
    except Exception as e:
        return [], {"tried": 0, "reason": "浏览器调试端口没响应（%s）" % type(e).__name__,
                    "browser": how}

    rows, seen, reasons = [], set(), []
    tried = 0
    deadline = time.time() + 34.0      # 6 个词，整段抖音搜索最多占 34 秒
    try:
        for kw in words[:MAX_WORDS]:
            if time.time() > deadline:
                reasons.append("搜索超时，提前收工")
                break
            tried += 1
            got, why = _one(client, kw)
            if why:
                reasons.append("%s：%s" % (kw, why))
            for r in got:
                key = (r.get("video") or {}).get("bvid") or ""
                if key and key not in seen:
                    seen.add(key)
                    rows.append(r)
                if len(rows) >= limit:
                    break
            if len(rows) >= limit:
                break
    finally:
        try:
            client.close()             # 这条连接是我们自己开的，不与采集会话共用
        except Exception:
            pass
    why = "" if rows else "；".join(reasons[:2])
    if not rows and "首次" in how:
        why = (why + "；" if why else "") + "首次使用请在弹出的浏览器窗口里登录一次抖音"
    diag = {"tried": tried, "got": len(rows), "browser": how, "reason": why}
    return rows, diag
