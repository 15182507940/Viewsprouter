/* content.js — 在B站页面上下文调API（cookie+Referer自动正确） */
(function () {
  const API = {
    nav: "https://api.bilibili.com/x/web-interface/nav",
    history: "https://api.bilibili.com/x/web-interface/history/cursor?ps=50",
    favList: "https://api.bilibili.com/x/v3/fav/folder/created/list-all",
    favItems: "https://api.bilibili.com/x/v3/fav/resource/list?media_id=",
  };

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

  async function fetchHistory() {
    const records = [];
    let maxCursor = 0;
    for (let i = 0; i < 5; i++) {
      try {
        const r = await fetch(API.history + "&max=" + maxCursor + "&ps=50", { credentials: "include" });
        const j = await r.json();
        chrome.runtime.sendMessage({ type: "LOG", text: "history max=" + maxCursor + " code=" + j.code + " archives=" + (j.data && j.data.archives ? j.data.archives.length : 0) });
        if (j.code !== 0 || !j.data) break;
        const archives = j.data.archives || [];
        if (!archives.length) break;
        for (const a of archives) {
          records.push({
            title: a.title || "", bvid: a.bvid || "", tname: a.tname || "",
            duration: a.duration || 0, progress: a.progress || 0,
            pubdate: a.pubdate || 0, up: (a.owner && a.owner.name) || "",
          });
        }
        const cursor = j.data.cursor || {};
        if (cursor.is_end) break;
        maxCursor = cursor.max || cursor.view_at || 0;
      } catch (e) { chrome.runtime.sendMessage({ type: "LOG", text: "history error: " + e }); break; }
    }
    return records;
  }
        if (j.data.cursor && j.data.cursor.is_end) break;
      } catch (e) { break; }
    }
    return records;
  }

  async function fetchFavorites() {
    const items = [];
    try {
      const r = await fetch(API.favList, { credentials: "include" });
      const j = await r.json();
      if (j.code !== 0 || !j.data || !j.data.list) return items;
      for (const folder of j.data.list.slice(0, 3)) {
        try {
          const r2 = await fetch(API.favItems + folder.id + "&ps=50&pn=1", { credentials: "include" });
          const j2 = await r2.json();
          if (j2.code !== 0 || !j2.data || !j2.data.medias) continue;
          for (const m of j2.data.medias) {
            items.push({
              title: m.title || "", upper: (m.upper && m.upper.name) || "",
              fav_time: m.fav_time || 0, duration: m.duration || 0, tname: m.tname || "",
            });
          }
        } catch (e) {}
      }
    } catch (e) {}
    return items;
  }

  async function collect() {
    const tip = showTip("MiniWorkBuddy 正在检查登录状态...", "#1a73e8");
    const { loggedIn, username, error } = await checkLogin();
    if (!loggedIn) {
      tip.textContent = "未登录B站！请先登录，登录后再点插件图标采集。" + (error ? "(" + error + ")" : "");
      tip.style.background = "#d93025";
      chrome.runtime.sendMessage({ type: "LOG", text: "未登录" });
      setTimeout(function () { tip.remove(); }, 8000);
      return;
    }
    tip.textContent = "已登录：" + username + "，正在采集浏览记录...";
    chrome.runtime.sendMessage({ type: "LOG", text: "已登录: " + username });
    const history = await fetchHistory();
    chrome.runtime.sendMessage({ type: "LOG", text: "浏览记录: " + history.length + " 条" });
    tip.textContent = "浏览记录 " + history.length + " 条，正在获取收藏夹...";
    const favorites = await fetchFavorites();
    chrome.runtime.sendMessage({ type: "LOG", text: "收藏夹: " + favorites.length + " 条" });
    tip.textContent = "采集完成！" + history.length + " 条浏览 + " + favorites.length + " 条收藏，正在发送...";
    const data = {
      source: "bilibili", collected_at: new Date().toISOString(),
      history: history, favorites: favorites,
      stats: { history_count: history.length, fav_count: favorites.length },
    };
    chrome.runtime.sendMessage({ type: "DATA_COLLECTED", data: data });
    setTimeout(function () { tip.remove(); }, 3000);
  }

  chrome.runtime.onMessage.addListener(function (msg, sender, sendResponse) {
    if (msg.type === "START_COLLECT") {
      collect();
      sendResponse({ ok: true });
    }
  });

  chrome.runtime.sendMessage({ type: "PAGE_READY" });
})();