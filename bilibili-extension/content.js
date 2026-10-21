/* content.js — 在B站页面注入：检查登录 + 采集数据 */
const API = {
  nav: "https://api.bilibili.com/x/web-interface/nav",
  history: "https://api.bilibili.com/x/web-interface/history/cursor?ps=50&pn=",
  favList: "https://api.bilibili.com/x/v3/fav/folder/created/list-all",
  favItems: "https://api.bilibili.com/x/v3/fav/resource/list?media_id=",
};

async function checkLogin() {
  try {
    const r = await fetch(API.nav, { credentials: "include" });
    const j = await r.json();
    return { loggedIn: j.code === 0 && j.data.isLogin, username: j.data?.uname || "" };
  } catch {
    return { loggedIn: false, username: "" };
  }
}

async function fetchHistory() {
  const records = [];
  for (let pn = 1; pn <= 5; pn++) {
    try {
      const r = await fetch(API.history + pn, { credentials: "include" });
      const j = await r.json();
      if (j.code !== 0 || !j.data?.archives?.length) break;
      for (const a of j.data.archives) {
        records.push({
          title: a.title, bvid: a.bvid, tid: a.tid, tname: a.tname,
          duration: a.duration, view: a.view, pubdate: a.pubdate,
          progress: a.progress, cover: a.cover, up: a.owner?.name,
        });
      }
      if (!j.data.cursor?.is_end) break;
    } catch { break; }
  }
  return records;
}

async function fetchFavorites() {
  const items = [];
  try {
    const r = await fetch(API.favList, { credentials: "include" });
    const j = await r.json();
    if (j.code !== 0 || !j.data?.list?.length) return items;
    for (const folder of j.data.list.slice(0, 3)) {
      try {
        const r2 = await fetch(API.favItems + folder.id + "&ps=50&pn=1", { credentials: "include" });
        const j2 = await r2.json();
        if (j2.code !== 0 || !j2.data?.medias?.length) continue;
        for (const m of j2.data.medias) {
          items.push({
            title: m.title, bvid: m.bvid, upper: m.upper?.name,
            fav_time: m.fav_time, duration: m.duration, tid: m.tid, tname: m.tname,
          });
        }
      } catch {}
    }
  } catch {}
  return items;
}

async function collectAndSend() {
  const status = document.createElement("div");
  status.style.cssText = "position:fixed;top:20px;right:20px;z-index:999999;background:#1a73e8;color:#fff;padding:16px 24px;border-radius:12px;font-size:14px;box-shadow:0 4px 20px rgba(0,0,0,.3)";
  status.textContent = "MiniWorkBuddy 正在采集B站数据...";
  document.body.appendChild(status);

  const history = await fetchHistory();
  status.textContent = `浏览记录 ${history.length} 条，正在获取收藏夹...`;
  const favorites = await fetchFavorites();
  status.textContent = `采集完成！${history.length} 条浏览 + ${favorites.length} 条收藏，正在发送...`;

  const data = {
    source: "bilibili",
    collected_at: new Date().toISOString(),
    history, favorites,
    stats: { history_count: history.length, fav_count: favorites.length },
  };
  chrome.runtime.sendMessage({ type: "DATA_COLLECTED", data });

  setTimeout(() => status.remove(), 3000);
}

(async () => {
  const { loggedIn, username } = await checkLogin();
  chrome.runtime.sendMessage({ type: "LOGIN_STATUS", loggedIn, username });

  chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
    if (msg.type === "START_COLLECT") {
      collectAndSend();
      sendResponse({ ok: true });
    }
  });

  if (new URLSearchParams(location.search).get("minibuddy") === "1") {
    if (loggedIn) collectAndSend();
    else {
      const tip = document.createElement("div");
      tip.style.cssText = "position:fixed;top:20px;right:20px;z-index:999999;background:#d93025;color:#fff;padding:16px 24px;border-radius:12px;font-size:14px";
      tip.textContent = "请先登录B站，登录后点插件图标开始采集";
      document.body.appendChild(tip);
      setTimeout(() => tip.remove(), 8000);
    }
  }
})();