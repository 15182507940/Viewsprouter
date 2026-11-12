"""B站观看记录采集：直接在你自己的浏览器里取数（不装插件、不要 cookie）。

和 douyin_live.py 是同一套思路，只是目标站点换成 bilibili：

    点采集 → 用 CDP 连上你已登录的浏览器 → 在 bilibili.com 页面里 fetch 历史接口
           → 浏览器自动带上登录态（cookie 全程不出浏览器）→ 回传 JSON → 入库

为什么不用接口直连（Cookie 方式）：那需要用户自己复制 SESSDATA；
这里靠页面同源请求，登录态由浏览器提供，用户只需要"登录过 B站"。

前置条件：浏览器开过「允许远程调试」（edge://inspect），和抖音采集是同一个开关。
"""
import json
import time

import cdp  # noqa: F401  （type 提示用，实际连接走 douyin_live.get_client）
import douyin_live as dl

HOME = "https://www.bilibili.com/"
API = "https://api.bilibili.com/x/web-interface/history/cursor"
PS = 30                      # B站 接口单页上限就是 30
MAX_PAGES = 200              # 保险丝，不是目标
PGC_MAX_PAGES = 20           # 番剧那一支通常很短，别为几条多翻几十页
RETRY = 2                    # 风控(-352/-799)退避重试次数

_NAV_JS = r"""(async () => {
  try {
    const r = await fetch('https://api.bilibili.com/x/web-interface/nav', { credentials: 'include' });
    const j = await r.json();
    return JSON.stringify({
      code: j.code,
      isLogin: !!(j.data && j.data.isLogin),
      uname: (j.data && j.data.uname) || ''
    });
  } catch (e) {
    return JSON.stringify({ code: -1, isLogin: false, err: String(e) });
  }
})()"""

# 翻一页。占位符在 Python 里替换，避免 f-string 和 JS 的花括号打架。
_PAGE_JS = r"""(async () => {
  const BIZ = '__BIZ__', MAX = __MAX__, VIEW = __VIEW__, CUT = __CUT__;
  const u = 'https://api.bilibili.com/x/web-interface/history/cursor'
          + '?max=' + MAX + '&view_at=' + VIEW + '&business=' + BIZ + '&ps=' + __PS__;
  let j = null;
  for (let t = 0; t < 3; t++) {
    try {
      const r = await fetch(u, { credentials: 'include' });
      j = await r.json();
    } catch (e) {
      j = null;
    }
    if (j && (j.code === -352 || j.code === -799)) {          // 风控：退避重试同一页
      await new Promise(s => setTimeout(s, 1200 * (t + 1)));
      continue;
    }
    break;
  }
  if (!j) return JSON.stringify({ code: -1, msg: 'fetch failed', n: 0, rows: [] });

  const list = (j.data && j.data.list) || [];
  const rows = [];
  let oldest = 0, newest = 0, cut = 0, skippedBiz = 0;
  for (const it of list) {
    const h = it.history || {};
    const biz = h.business || 'archive';
    const t = Number(it.view_at) || 0;
    if (!oldest || (t && t < oldest)) oldest = t;
    if (t > newest) newest = t;
    if (biz !== 'archive' && biz !== 'pgc') { skippedBiz++; continue; }
    if (CUT && t && t < CUT) { cut++; continue; }
    rows.push({
      title: it.title || '',
      long_title: it.long_title || '',
      bvid: h.bvid || '',
      business: biz,
      tag_name: it.tag_name || '',
      author: it.author_name || '',
      author_mid: Number(it.author_mid) || 0,
      duration: Number(it.duration) || 0,
      progress: Number(it.progress) || 0,
      view_at: t,
      is_fav: Number(it.is_fav) || 0,
      device: Number(h.dt) || 0,
      videos: Number(it.videos) || 0
    });
  }
  const c = (j.data && j.data.cursor) || {};
  return JSON.stringify({
    code: j.code, msg: j.message || '', n: list.length, rows: rows,
    oldest: oldest, newest: newest, cut: cut, skippedBiz: skippedBiz,
    next_max: Number(c.max) || 0, next_view: Number(c.view_at) || 0
  });
})()"""


def _find_target(client):
    """优先复用已经打开的 B站 标签页，没有就返回 None。"""
    try:
        infos = client.call("Target.getTargets").get("targetInfos", [])
    except Exception:
        return None
    for t in infos:
        if t.get("type") == "page" and "bilibili.com" in (t.get("url") or ""):
            return t
    return None


def _page_js(biz, max_c, view_at, cutoff):
    return (_PAGE_JS.replace("__BIZ__", biz)
                    .replace("__MAX__", str(int(max_c or 0)))
                    .replace("__VIEW__", str(int(view_at or 0)))
                    .replace("__CUT__", str(int(cutoff or 0)))
                    .replace("__PS__", str(PS)))


def _wait_ready(client, session, seconds=15):
    """等页面 DOM 就绪。B站 是重 SPA，太早 eval 会拿到空壳。"""
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            st = client.eval("document.readyState", session, timeout=8)
            if st in ("interactive", "complete"):
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def _href(client, session):
    try:
        h = client.eval("location.href", session, timeout=8)
        return h if isinstance(h, str) else ""
    except Exception:
        return ""


def _goto_bili(client, session, seconds=25):
    """确认这个标签页**真的在 bilibili.com 上**（返回 True/False）。

    为什么不能用 document.readyState 判断：新建的标签页在 URL 还没导航时，
    about:blank 的 readyState 就已经是 complete，_wait_ready 会立刻返回。
    此时在 about:blank 上 fetch 属于「不透明来源」，浏览器不带上任何 cookie，
    接口回 -101 —— 界面就报「你没登录」，可用户明明登录着。
    所以必须以 location.href 为准。
    """
    deadline = time.time() + seconds
    tried_nav = False
    while time.time() < deadline:
        h = _href(client, session)
        if "bilibili.com" in h:
            return True
        if not tried_nav and time.time() > deadline - seconds + 3:
            # 3 秒还没到 B站：主动导航一次（后台新建的标签页偶尔不跟随初始 url）
            try:
                client.call("Page.navigate", {"url": HOME}, session, timeout=15)
            except Exception:
                pass
            tried_nav = True
        time.sleep(0.4)
    return "bilibili.com" in _href(client, session)


def _nav(client, session, tries=3):
    """读登录态，返回 (nav, err)。

    err 非空 = 请求根本没成功（页面没到 B站 / 网络 / 被拦），
    这和「确实没登录」（code == -101）必须分开告诉用户，
    否则就会出现「我明明登录了，它说我没登录」。
    """
    last = {}
    for _ in range(tries):
        try:
            raw = client.eval(_NAV_JS, session, await_promise=True, timeout=25)
            last = json.loads(raw) if isinstance(raw, str) else (raw or {})
        except Exception as e:
            last = {"code": -1, "isLogin": False, "err": str(e)[:160]}
        # 0 = 已登录；-101 = 服务器明确说「账号未登录」。两者都是真答复。
        if last.get("isLogin") or last.get("code") in (0, -101):
            return last, ""
        time.sleep(0.8)
    return last, (last.get("err") or "code=%s" % last.get("code"))


def _fetch_section(client, session, biz, cutoff, max_pages, page_base, got_base, on_page=None):
    """固定 business 分区翻到底，返回 (rows, diag, page_count, truncated)。

    固定分区的原因见 content.js 里的注释：跟着接口回的 cursor.business 走，
    翻到几十页会被带进 live 分区，普通视频那一支就断了（只剩最近 7 天）。
    """
    rows, seen, diag = [], set(), []
    max_c, view_at = 0, 0
    empty = 0
    truncated = False

    for page in range(max_pages):
        js = _page_js(biz, max_c, view_at, cutoff)
        try:
            raw = client.eval(js, session, await_promise=True, timeout=90)
            d = json.loads(raw) if isinstance(raw, str) else (raw or {})
        except Exception as e:
            diag.append({"biz": biz, "page": page + 1, "error": str(e)[:120]})
            break

        if d.get("code") != 0 or not d.get("n"):
            diag.append({"biz": biz, "page": page + 1, "code": d.get("code"),
                         "msg": d.get("msg"), "n": 0})
            break

        added = 0
        for it in d.get("rows") or []:
            key = it.get("bvid") or (str(it.get("title")) + "@" + str(it.get("view_at")))
            if key in seen:
                continue
            seen.add(key)
            rows.append(it)
            added += 1

        diag.append({"biz": biz, "page": page + 1, "n": d.get("n"), "added": added,
                     "cut": d.get("cut"), "oldest": d.get("oldest")})

        if on_page:
            on_page(biz, page_base + page + 1, got_base + len(rows))

        # 连续 3 页没有新记录才停（单页空可能只是被风控/整页直播占满）
        if not added:
            empty += 1
            if empty >= 3:
                break
        else:
            empty = 0

        # 列表按时间倒序：本页最旧的记录都早于截止时间，后面只会更旧
        if cutoff and d.get("oldest") and d["oldest"] < cutoff and d.get("cut"):
            break

        nxt_max, nxt_view = d.get("next_max") or 0, d.get("next_view") or 0
        if not nxt_max and not nxt_view:
            break                      # 没有下一页游标
        if page == max_pages - 1:
            truncated = True
            break
        max_c, view_at = nxt_max, nxt_view
        time.sleep(0.12)               # 轻微节流，别把风控惹出来

    return rows, diag, len(diag), truncated


def collect(browser_id=None, days=7, max_pages=MAX_PAGES, on_page=None, keep_tab=False):
    """采集 B站 观看记录。

    返回 (history_rows, error, info)。error 非空时 info 里带 need_login / need_debug 之类的标记，
    前端据此决定是"去登录"还是"去开调试授权"。
    """
    client, browser, endpoint, err, info = dl.get_client(browser_id)
    if err:
        # 复用抖音那条连接，报错文案里写的是「再点一次抖音」，换成本页的措辞
        err = str(err).replace("再点一次「抖音」", "再点一次「开始采集」")
        return None, err, {"need_debug": True, **(info or {})}

    days_i = int(days or 0)
    cutoff = int(time.time()) - days_i * 86400 if days_i > 0 else 0

    target = _find_target(client)
    created = False
    if not target:
        try:
            t = client.call("Target.createTarget", {"url": HOME, "background": True})
        except Exception:
            t = client.call("Target.createTarget", {"url": HOME})
        target = {"targetId": t["targetId"], "url": HOME}
        created = True

    session = None
    keep_open = False        # 需要用户动手（登录/页面没开）时，标签页留着不关
    try:
        session = client.call("Target.attachToTarget",
                              {"targetId": target["targetId"], "flatten": True})["sessionId"]
        client.call("Page.enable", {}, session)

        # 和抖音一致：点采集就把 B站 页面推到前台，用户能看见它在干活
        try:
            client.call("Page.bringToFront", {}, session)
        except Exception:
            pass

        label = (browser or {}).get("label") or "浏览器"
        dl.set_progress(6, "connect", f"已连上 {label}，正在打开 B站…")

        if not _goto_bili(client, session):
            href = _href(client, session)
            keep_open = True
            return None, (
                "没能打开 B站 页面（当前地址：%s）。通常是浏览器把新标签页拦掉了——"
                "看一下是不是弹出了「阻止弹出式窗口」的提示，允许后重试。" % (href or "空白页")), {
                "need_navigate": True, "browser": label, "url": href or HOME,
            }

        _wait_ready(client, session, 12)
        dl.set_progress(8, "identity", "正在确认 B站 登录状态…")

        nav, nav_err = _nav(client, session)
        if not nav.get("isLogin"):
            # 页面推到前台了，用户能亲眼看到是「未登录」还是「加载失败」
            keep_open = True
            href = _href(client, session)
            print(f"[B站·直采] 未登录判定：href={href} code={nav.get('code')} "
                  f"uname={nav.get('uname')!r} err={nav_err!r}")
            if nav_err and nav.get("code") != -101:
                # 页面到了 B站，但请求没成功：不要说成「未登录」
                return None, (
                    "已打开 B站 页面，但读取登录状态没成功（%s）。"
                    "页面可能还在加载，或者被扩展拦了请求——再点一次「开始采集」即可。" % nav_err), {
                    "need_retry": True, "browser": label, "url": href,
                }
            return None, "浏览器里的 B站 还没登录，请在打开的页面登录后重试", {
                "need_login": True,
                "browser": label,
                "url": href or HOME,
                "nav_code": nav.get("code"),
            }

        scope = f"最近 {days_i} 天" if days_i else "全部历史"
        print(f"[B站·直采] 登录用户：{nav.get('uname') or '(未知)'}｜范围：{scope}")
        dl.set_progress(10, "identity", f"已登录：{nav.get('uname') or 'B站账号'}")

        # 登录状态确认完毕，把人送回产品页，剩下的翻页在后台标签页里跑
        try:
            dl._focus_app_page(client)
        except Exception:
            pass

        all_rows, diag = [], []
        got_base, page_base = 0, 0

        def _cb(biz, page_no, got):
            # 渐近曲线：B站 不告诉总页数，只保证单调增长、不虚报 100%
            import math
            pct = 10 + 45 * (1 - math.exp(-page_no / 14.0)) if biz == "archive" else 56 + 18 * (1 - math.exp(-page_no / 5.0))
            dl.set_progress(min(78, pct), "bili_history",
                            f"B站{'综合' if biz == 'archive' else '番剧'}：已翻 {page_no} 页 · 已采 {got} 条")

        for biz, cap in (("archive", max_pages), ("pgc", PGC_MAX_PAGES)):
            rows, d, pages, trunc = _fetch_section(
                client, session, biz, cutoff, cap, page_base, got_base,
                on_page=_cb if on_page is None else on_page)
            all_rows.extend(rows)
            diag.extend(d)
            page_base += pages
            got_base += len(rows)
            print(f"[B站·直采] {biz}: {len(rows)} 条 / {pages} 页"
                  + ("（撞到页数上限）" if trunc else ""))

        all_rows.sort(key=lambda r: r.get("view_at") or 0, reverse=True)
        dl.set_progress(88, "convert", f"采到 {len(all_rows)} 条，正在整理…")
        info_out = {"browser": (browser or {}).get("label", ""), "days": days_i,
                    "cutoff": cutoff, "diag": diag, "uname": nav.get("uname", "")}
        return all_rows, None, info_out
    finally:
        # need_login / need_navigate 时**不能关**标签页：用户要在那个页面里登录
        if created and not keep_tab and not keep_open:
            try:
                client.call("Target.closeTarget", {"targetId": target["targetId"]}, timeout=10)
            except Exception:
                pass
        if session:
            try:
                client.call("Target.detachFromTarget", {"sessionId": session}, timeout=8)
            except Exception:
                pass
