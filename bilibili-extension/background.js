/* background.js — Service Worker：直接调B站API获取数据（避免CORS） */
const BACKEND = "http://127.0.0.1:8000";
const HEADERS = { "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36" };

let logs = [];
function log(msg) { logs.push(new Date().toLocaleTimeString() + " " + msg); chrome.storage.local.set({ biliLogs: logs }); }

const BILI_API = {
  nav: "https://api.bilibili.com/x/web-interface/nav",
  history: "https://api.bilibili.com/x/web-interface/history/cursor?ps=50&pn=",
  historyNew: "https://api.bilibili.com/x/web-interface/history/arc/search?ps=50&pn=",
  favList: "https://api.bilibili.com/x/v3/fav/folder/created/list-all",
  favItems: "https://api.bilibili.com/x/v3/fav/resource/list?media_id=",
};

async function biliFetch(url) {
  const r = await fetch(url, { credentials: "include", headers: HEADERS });
  return r.json();
}

async function checkLogin() {
  try {
    const j = await biliFetch(BILI_API.nav);
    return { loggedIn: j.code === 0 && j.data && j.data.isLogin, username: (j.data && j.data.uname) || "" };
  } catch {
    return { loggedIn: false, username: "" };
  }
}

async function fetchHistory() {
  const records = [];
  for (let pn = 1; pn <= 5; pn++) {
    try {
      let j = await biliFetch(BILI_API.history + pn);
      let archives = j.data && j.data.archives;
      if (!archives) {
        j = await biliFetch(BILI_API.historyNew + pn);
        archives = j.data && j.data.list;
      }
      if (j.code !== 0 || !archives || !archives.length) break;
      for (const a of archives) {
        records.push({
          title: a.title || "", bvid: a.bvid || "", tid: a.tid || 0, tname: a.tname || "",
          duration: a.duration || 0, view: a.view || 0, pubdate: a.pubdate || 0,
          progress: a.progress || 0, cover: a.cover || "", up: (a.owner && a.owner.name) || "",
        });
      }
      const cursor = j.data && j.data.cursor;
      if (cursor && cursor.is_end) break;
    } catch (e) { break; }
  }
  return records;
}

async function fetchFavorites() {
  const items = [];
  try {
    const j = await biliFetch(BILI_API.favList);
    if (j.code !== 0 || !j.data || !j.data.list || !j.data.list.length) return items;
    for (const folder of j.data.list.slice(0, 3)) {
      try {
        const j2 = await biliFetch(BILI_API.favItems + folder.id + "&ps=50&pn=1");
        if (j2.code !== 0 || !j2.data || !j2.data.medias) continue;
        for (const m of j2.data.medias) {
          items.push({
            title: m.title || "", bvid: m.bvid || "", upper: (m.upper && m.upper.name) || "",
            fav_time: m.fav_time || 0, duration: m.duration || 0, tid: m.tid || 0, tname: m.tname || "",
          });
        }
      } catch {}
    }
  } catch {}
  return items;
}

async function collectData(tabId) {
  logs = []; log("开始采集...");
  chrome.storage.local.set({ biliStatus: "collecting" });
  const { loggedIn, username } = await checkLogin();
  log("登录检查: " + (loggedIn ? "已登录 " + username : "未登录"));
  if (!loggedIn) {
    chrome.storage.local.set({ biliStatus: "need_login" });
    if (tabId) chrome.tabs.sendMessage(tabId, { type: "SHOW_TIP", text: "请先登录B站！登录后再点插件图标采集。" }).catch(() => {});
    return;
  }
  chrome.storage.local.set({ biliStatus: "collecting", biliUser: username });
  const history = await fetchHistory();
  log("浏览记录: " + history.length + " 条");
  const favorites = await fetchFavorites();
  log("收藏夹: " + favorites.length + " 条");
  const data = {
    source: "bilibili", collected_at: new Date().toISOString(),
    history, favorites,
    stats: { history_count: history.length, fav_count: favorites.length },
  };
  log("数据准备完成，发送到后端...");
  chrome.storage.local.set({ biliStatus: "done", biliData: data });

  try {
    const resp = await fetch(BACKEND + "/api/bilibili-data", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    log("后端响应: " + resp.status);
  } catch (e) {
    log("后端连接失败: " + e);
    chrome.storage.local.set({ biliStatus: "error", biliError: "后端连接失败: " + String(e) });
    return;
  }

  log("跳回 MiniWorkBuddy...");
  chrome.tabs.create({ url: BACKEND + "/?bili_ready=1" });
  if (tabId) chrome.tabs.remove(tabId).catch(() => {});
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.type === "START_FROM_POPUP") {
    chrome.tabs.query({ url: "*://*.bilibili.com/*" }, (tabs) => {
      if (tabs.length > 0) collectData(tabs[0].id);
      else chrome.tabs.create({ url: "https://www.bilibili.com" }, (tab) => {
        chrome.storage.local.set({ biliStatus: "need_login", biliPending: true });
      });
    });
    sendResponse({ ok: true });
  }
  if (msg.type === "GET_STATUS") {
    chrome.storage.local.get(["biliLogin", "biliUser", "biliStatus", "biliData", "biliPending"], (s) => {
      sendResponse(s);
    });
    return true;
  }
  if (msg.type === "PAGE_READY") {
    chrome.storage.local.get(["biliPending"], (s) => {
      if (s.biliPending) {
        chrome.storage.local.remove("biliPending");
        collectData(sender.tab.id);
      }
    });
    sendResponse({ ok: true });
  }
});