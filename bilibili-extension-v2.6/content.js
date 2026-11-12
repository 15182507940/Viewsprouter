/* content.js — 在B站页面上下文调API（cookie+Referer自动正确）
 * 官方接口规范：/x/web-interface/history/cursor?max=&view_at=&ps=30
 *   data.list[]                        历史记录数组（不是 archives）
 *   data.cursor{max,view_at,business}  下一页游标（没有 is_end）
 *   item.tag_name     子分区名         item.author_name  UP主
 *   item.view_at      查看时间戳       item.progress 观看进度(秒)  item.duration 总时长
 *   item.is_fav       是否收藏         item.history.business/bvid
 */
(function () {
  const API = {
    nav: "https://api.bilibili.com/x/web-interface/nav",
    history: "https://api.bilibili.com/x/web-interface/history/cursor",
    favList: "https://api.bilibili.com/x/v3/fav/folder/created/list-all",
    favItems: "https://api.bilibili.com/x/v3/fav/resource/list?media_id=",
  };
  const PS = 30;         // B站上限 30，传 50 会 -400
  const MAX_PAGES = 200;  // 保险丝，不是目标：翻到没有下一页为止（原来 60 页会被截断）
  const PAGE_DELAY = 70;  // 每页之间稍等（150ms 太保守，实测 70ms 没触发风控）
  const KEEP_BIZ = ["archive", "pgc"];  // 只留稿件视频与剧集，直播/专栏没有时长

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  let historyDiag = [];   // fetchHistory 的逐页诊断，供 collect 一起回传

  /* 把进度推给本地后端，页面上的进度条才能真的走。
     走 background 转发，避免从 bilibili.com 直接请求 127.0.0.1 的跨域限制。 */
  function reportProgress(phase, page, got) {
    try {
      chrome.runtime.sendMessage({ type: "MW_BILI_PROGRESS",
        payload: { phase: phase, page: page, got: got } });
    } catch (e) {}
  }

  function log(t) {
    try { chrome.runtime.sendMessage({ type: "LOG", text: t }); } catch (e) {}
  }

  function showTip(text, color) {
    const d = document.createElement("div");
    d.style.cssText = "position:fixed;top:20px;right:20px;z-index:999999;background:" + (color || "#1a73e8") + ";color:#fff;padding:16px 24px;border-radius:12px;font-size:14px;box-shadow:0 4px 20px rgba(0,0,0,.3);max-width:360px";
    d.textContent = text;
    document.body.appendChild(d);
    return d;
  }

  async function checkLogin() {
    try {
      const r = await fetch(API.nav, { credentials: "include" });
      const j = await r.json();
      return { loggedIn: j.code === 0 && j.data && j.data.isLogin, username: (j.data && j.data.uname) || "" };
    } catch (e) {
      return { loggedIn: false, username: "", error: String(e) };
    }
  }

  /* 单条历史记录归一化，字段名全部按官方文档 */
  function normItem(it) {
    const h = it.history || {};
    return {
      title: it.title || "",
      long_title: it.long_title || "",
      bvid: h.bvid || "",
      business: h.business || "archive",
      category: it.tag_name || "",
      author: it.author_name || "",
      author_mid: it.author_mid || 0,
      duration: Number(it.duration) || 0,
      progress: Number(it.progress) || 0,
      view_at: Number(it.view_at) || 0,
      is_fav: Number(it.is_fav) || 0,
      device: Number(h.dt) || 0,     // 1/3/5/7 手机端, 2 web, 4/6 pad, 33 TV
      videos: Number(it.videos) || 0, // 分P数
    };
  }

  async function fetchHistory(cutoffTs) {
    const records = [];
    const seen = new Set();
    const state = { truncated: false };
    let max = 0, viewAt = 0, business = "";
    let lastCode = null, lastMsg = "";
    let emptyPages = 0;      // 连续「没有新记录」的页数
    const diag = [];         // 逐页诊断，随数据一起回传，便于定位丢在哪一页

    for (let page = 0; page < MAX_PAGES; page++) {
      let url = API.history + "?max=" + max + "&view_at=" + viewAt + "&ps=" + PS;
      if (business) url += "&business=" + encodeURIComponent(business);

      const c0 = { max: max, view_at: viewAt, business: business };
      let j = null, retry = 0;
      while (retry <= 2) {
        try {
          const r = await fetch(url, { credentials: "include" });
          j = await r.json();
        } catch (e) {
          log("history 请求异常: " + e);
          j = null;
          break;
        }
        // -352 风控 / -799 太频繁：退避后重试同一页，别把已经翻到的整段丢掉
        if (j && (j.code === -352 || j.code === -799) && retry < 2) {
          retry++;
          log("触发风控 code=" + j.code + "，等 " + (1500 * retry) + "ms 重试第" + (page + 1) + "页");
          await sleep(1500 * retry);
          continue;
        }
        break;
      }
      if (!j) break;
      lastCode = j.code;
      lastMsg = j.message || "";

      // 官方字段是 list；archives 是旧版猜测，留作兜底
      const list = (j.data && j.data.list) || (j.data && j.data.archives) || [];
      log("history 第" + (page + 1) + "页 code=" + j.code + " 条数=" + list.length);
      if (j.code !== 0 || !list.length) break;

      let added = 0, skippedBiz = 0, skippedCut = 0, dup = 0;
      let pageOldest = Infinity;   // 本页所有记录（含被范围过滤掉的）中最旧的查看时间
      let pageNewest = 0;
      for (const it of list) {
        const n = normItem(it);
        if (n.business && KEEP_BIZ.indexOf(n.business) === -1) { skippedBiz++; continue; }
        if (!n.title) { skippedBiz++; continue; }
        if (n.view_at && n.view_at < pageOldest) pageOldest = n.view_at;
        if (n.view_at && n.view_at > pageNewest) pageNewest = n.view_at;
        if (cutoffTs && n.view_at && n.view_at < cutoffTs) { skippedCut++; continue; }
        const key = n.bvid || (n.title + "@" + n.view_at);
        if (seen.has(key)) { dup++; continue; }
        seen.add(key);
        records.push(n);
        added++;
      }
      diag.push({
        page: page + 1, got: list.length, added: added,
        skippedBiz: skippedBiz, skippedCut: skippedCut, dup: dup,
        business: business || "(空)",
        oldest: pageOldest === Infinity ? 0 : pageOldest,
        newest: pageNewest || 0,
        cursor: c0
      });
      // 原来这里写的是 if (!added) break;
      // B站 偶尔会甩一整页重复/直播，added=0 就把后面更早的历史全丢了
      //（症状：某几天完全没记录，7 天和 30 天拿到的数据几乎一样）。
      // 改成：连续 3 页都没有新记录才停。
      if (!added) {
        emptyPages++;
        log("第 " + (page + 1) + " 页没有新记录（重复 " + dup + " / 直播专栏 " + skippedBiz +
            " / 超范围 " + skippedCut + "），继续翻页…（连续空页 " + emptyPages + "/3）");
        if (emptyPages >= 3) { log("连续 3 页没有新记录，停止翻页"); break; }
      } else {
        emptyPages = 0;
      }
      // 提前终止：历史按时间倒序返回，本页最旧的记录（含被过滤的）已越过范围，下一页只会更旧
      if (cutoffTs && pageOldest < cutoffTs) {
        log("已到达所选时间范围边界，提前结束翻页");
        break;
      }

      reportProgress("history", page + 1, records.length);
      const c = j.data.cursor || {};
      if (!c.max && !c.view_at) break;   // 没有下一页游标，结束
      if (page === MAX_PAGES - 1) { state.truncated = true; break; }  // 撞到保险丝，后面还有
      max = Number(c.max) || 0;
      viewAt = Number(c.view_at) || 0;
      business = c.business || "";
      if (page % 10 === 9) log("已翻 " + (page + 1) + " 页，累计 " + records.length + " 条，继续…");
      await sleep(PAGE_DELAY);
    }

    if (!records.length) {
      log("history 最终 0 条；最后 code=" + lastCode + " message=" + lastMsg +
          "（-101 未登录 / -400 参数错误 / -352 风控）");
    } else {
      log("history 结束：" + records.length + " 条" + (state.truncated ? "（撞到页数上限，可能还有更早的）" : "（已翻到尽头）"));
    }
    records.truncated = state.truncated;
    historyDiag = diag;
    return records;
  }

  /* 收藏夹：所有文件夹 + 逐页翻到底（原来只取前 3 个夹的第一页，最多 60 条） */
  async function fetchFavorites(cutoffTs) {
    const items = [];
    const PER_FOLDER = 300;
    const CONCURRENCY = 3;      // 多个收藏夹并行翻页：串行时每个夹都干等
    try {
      const r = await fetch(API.favList, { credentials: "include" });
      const j = await r.json();
      if (j.code !== 0 || !j.data || !j.data.list) return items;
      const folders = j.data.list;
      log("收藏夹数量: " + folders.length);

      async function oneFolder(folder) {
        const got = [];
        let pn = 1;
        while (pn <= Math.ceil(PER_FOLDER / 20)) {
          let medias = null;
          try {
            const r2 = await fetch(API.favItems + folder.id + "&ps=20&pn=" + pn + "&order=mtime", { credentials: "include" });
            const j2 = await r2.json();
            if (j2.code === 0 && j2.data && j2.data.medias && j2.data.medias.length) {
              medias = j2.data.medias;
            }
          } catch (e) {}
          if (!medias) break;
          let pageOldest = Infinity;
          for (const m of medias) {
            const ft = Number(m.fav_time) || 0;
            if (ft && ft < pageOldest) pageOldest = ft;
            if (cutoffTs && ft && ft < cutoffTs) continue;
            got.push({
              title: m.title || "",
              bvid: m.bvid || "",
              category: m.tname || "",
              author: (m.upper && m.upper.name) || "",
              author_mid: (m.upper && m.upper.mid) || 0,
              fav_time: ft,
              duration: Number(m.duration) || 0,
              folder: folder.title || "",
            });
          }
          // 收藏夹按收藏时间倒序：本页最旧的都已超出范围 → 后面只会更旧，直接停
          if (cutoffTs && pageOldest !== Infinity && pageOldest < cutoffTs) break;
          pn++;
          await sleep(80);
        }
        if (got.length) log("收藏夹「" + folder.title + "」" + got.length + " 条");
        reportProgress("favorite", ++favDone, items.length + got.length);
        return got;
      }

      // 并发池：同时最多 CONCURRENCY 个收藏夹
      let idx = 0, favDone = 0;
      const worker = async () => {
        while (idx < folders.length) {
          const folder = folders[idx++];
          const got = await oneFolder(folder);
          for (const it of got) items.push(it);
        }
      };
      await Promise.all(Array.from({ length: Math.min(CONCURRENCY, folders.length) || 1 }, worker));
    } catch (e) {}
    log("收藏夹合计: " + items.length + " 条");
    return items;
  }

  async function collect(days) {
    // 5 秒内重复触发（URL 自动启动 + 后台主动驱动）只跑一次
    const nowMs = Date.now();
    if (window.__mwLastStart && nowMs - window.__mwLastStart < 5000) {
      log("刚刚已启动过采集，忽略重复触发");
      return;
    }
    window.__mwLastStart = nowMs;
    days = Number(days) || 0;
    const cutoffTs = days > 0 ? Math.floor(Date.now() / 1000) - days * 86400 : 0;
    const rangeTxt = days > 0 ? "最近 " + days + " 天" : "全部历史";
    const tip = showTip("MiniWorkBuddy 正在检查登录状态...（范围：" + rangeTxt + "）", "#1a73e8");
    const { loggedIn, username, error } = await checkLogin();
    if (!loggedIn) {
      tip.textContent = "还没登录B站。请先登录，登录后刷新本页会自动重新采集。" + (error ? "(" + error + ")" : "");
      tip.style.background = "#d93025";
      log("未登录，等待用户登录");
      setTimeout(function () { tip.remove(); }, 10000);
      chrome.runtime.sendMessage({ type: "COLLECT_FAILED", text: "未登录B站" });
      return;
    }
    tip.textContent = "已登录：" + username + "，正在采集浏览记录...";
    log("已登录: " + username);

    const history = await fetchHistory(cutoffTs);
    const times = history.map((r) => r.view_at).filter((t) => t > 0);
    let spanTxt = "";
    if (times.length) {
      const fmt = (t) => new Date(t * 1000).toLocaleDateString("zh-CN");
      spanTxt = fmt(Math.min(...times)) + " ~ " + fmt(Math.max(...times));
    }
    log("浏览记录: " + history.length + " 条" + (spanTxt ? "（" + spanTxt + "）" : ""));

    if (!history.length) {
      tip.textContent = "未采集到浏览记录（0 条）。可能原因：B站未登录 / 历史记录为空 / 接口风控，详情看插件弹窗日志。";
      tip.style.background = "#d93025";
      setTimeout(function () { tip.remove(); }, 10000);
      chrome.runtime.sendMessage({ type: "COLLECT_FAILED", text: "history 0 条" });
      return;
    }

    tip.textContent = "浏览记录 " + history.length + " 条，正在获取收藏夹...";
    const favorites = await fetchFavorites(cutoffTs);
    log("收藏夹: " + favorites.length + " 条");
    tip.textContent = "采集完成：" + history.length + " 条浏览 + " + favorites.length + " 条收藏" +
      (spanTxt ? "（" + spanTxt + "）" : "") + "，正在发送给 MiniWorkBuddy...";

    const data = {
      diag: historyDiag,
      source: "bilibili", collected_at: new Date().toISOString(),
      history: history, favorites: favorites,
      truncated: !!history.truncated,
      stats: { history_count: history.length, fav_count: favorites.length, span: spanTxt },
    };

    // 等后端回执：成功才标记完成并等跳转；失败就把原因直接显示在B站页面上
    let settled = false;
    const fail = function (msgText) {
      if (settled) return;
      settled = true;
      tip.style.background = "#d93025";
      tip.textContent = "发送失败：" + msgText + "\n（数据已采到，问题出在和本地后端的连接/接收）";
      log("发送失败: " + msgText);
      setTimeout(function () { tip.remove(); }, 20000);
      chrome.runtime.sendMessage({ type: "COLLECT_FAILED", text: msgText });
    };

    const timer = setTimeout(function () {
      fail("等待后端响应超时（15 秒）——请确认 run.bat 已启动，且端口是 8000");
    }, 15000);

    chrome.runtime.sendMessage({ type: "DATA_COLLECTED", data: data }, function (res) {
      clearTimeout(timer);
      if (chrome.runtime.lastError || !res) {
        fail("扩展后台无响应，请到 chrome://extensions 重新加载插件后重试");
        return;
      }
      if (!res.ok) {
        fail(res.error || "后端没有接收数据");
        return;
      }
      settled = true;
      try { sessionStorage.setItem("mw_auto_done", "1"); } catch (e) {}
      tip.style.background = "#188038";
      tip.textContent = "成功！已接收 " + (res.count || history.length) + " 条记录" +
        (res.span ? "（" + res.span + "）" : "") + "，正在跳回 MiniWorkBuddy...";
    });
  }

  chrome.runtime.onMessage.addListener(function (msg, sender, sendResponse) {
    if (msg.type === "START_COLLECT") {
      collect(msg.days);
      sendResponse({ ok: true });
    }
    if (msg.type === "PING") {
      sendResponse({ ok: true, auto: true });
    }
  });

  chrome.runtime.sendMessage({ type: "PAGE_READY" });

  /* 注入成功就在右上角亮一下：这是判断「插件到底有没有在这个页面里运行」的唯一可靠信号。
     如果这个条子都没出现，说明插件没装/没启用/被禁用了，跟后端没关系。 */
  try {
    const v = (chrome.runtime.getManifest && chrome.runtime.getManifest().version) || "?";
    const boot = showTip("MiniWorkBuddy 插件已就绪 v" + v + "（" +
                         (location.search.indexOf("minibuddy") >= 0 ? "准备采集" : "点插件图标可采集") + "）",
                         "#0f9d58");
    setTimeout(function () { try { boot.remove(); } catch (e) {} }, 2600);
  } catch (e) {}

  /* 自动采集：从 MiniWorkBuddy 点「哔哩哔哩 → 插件方式」跳过来时带 ?minibuddy=auto&days=N，
     进来就自己采集，不需要用户再去点浏览器右上角的插件图标。
     时间范围 days 从 URL 读取（7/30/90/0=全部），没有参数时默认最近 30 天。
     用 sessionStorage 打标记：采成功后刷新页面不会重复采集；未登录失败则不标记，登录后刷新可自动重试。 */
  try {
    if ((location.search || "").indexOf("minibuddy") >= 0 && sessionStorage.getItem("mw_auto_done") !== "1") {
      var autoDays = parseInt(new URLSearchParams(location.search).get("days"), 10);
      if (isNaN(autoDays)) autoDays = 30;   // 没带参数按最近 30 天，避免全量采集太慢
      log("检测到自动采集参数（范围：" + (autoDays > 0 ? "最近 " + autoDays + " 天" : "全部") + "），1.2 秒后开始");
      setTimeout(function () { collect(autoDays); }, 1200);
    }
  } catch (e) {}
})();
