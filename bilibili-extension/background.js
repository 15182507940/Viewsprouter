/* background.js — Service Worker：协调 B站数据采集流程 */
const BACKEND = "http://127.0.0.1:8000";
let collecting = false;
let collectedData = null;

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.type === "LOGIN_STATUS") {
    chrome.storage.local.set({ biliLogin: msg.loggedIn, biliUser: msg.username || "" });
    if (msg.loggedIn && collecting) {
      chrome.tabs.sendMessage(sender.tab.id, { type: "START_COLLECT" });
    }
    sendResponse({ ok: true });
  }

  if (msg.type === "DATA_COLLECTED") {
    collectedData = msg.data;
    chrome.storage.local.set({ biliData: msg.data, biliStatus: "done" });
    chrome.notifications.create({
      type: "basic", iconUrl: "icon.png", silent: true,
      title: "MiniWorkBuddy", message: `B站数据获取完成！${msg.data.history.length} 条浏览记录，${msg.data.favorites.length} 条收藏。正在返回...`,
    });
    fetch(BACKEND + "/api/bilibili-data", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(msg.data),
    }).then(() => {
      chrome.tabs.create({ url: BACKEND + "/?bili_ready=1" });
      if (sender.tab) chrome.tabs.remove(sender.tab.id);
    }).catch((e) => {
      chrome.storage.local.set({ biliStatus: "error", biliError: String(e) });
    });
    collecting = false;
    sendResponse({ ok: true });
  }

  if (msg.type === "START_FROM_POPUP") {
    collecting = true;
    chrome.storage.local.set({ biliStatus: "collecting" });
    chrome.tabs.query({ url: "*://*.bilibili.com/*" }, (tabs) => {
      if (tabs.length > 0) {
        chrome.tabs.sendMessage(tabs[0].id, { type: "START_COLLECT" });
      } else {
        chrome.tabs.create({ url: "https://www.bilibili.com" });
      }
    });
    sendResponse({ ok: true });
  }

  if (msg.type === "GET_STATUS") {
    chrome.storage.local.get(["biliLogin", "biliUser", "biliStatus", "biliData"], (s) => {
      sendResponse(s);
    });
    return true;
  }
});