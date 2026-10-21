/* background.js — 协调：接收content.js数据 → 发后端 → 跳回 */
const BACKEND = "http://127.0.0.1:8000";
let logs = [];

function log(msg) {
  logs.push(new Date().toLocaleTimeString() + " " + msg);
  chrome.storage.local.set({ biliLogs: logs });
}

chrome.runtime.onMessage.addListener(function (msg, sender, sendResponse) {
  if (msg.type === "LOG") {
    log(msg.text);
    sendResponse({ ok: true });
  }

  if (msg.type === "PAGE_READY") {
    log("B站页面已就绪");
    chrome.storage.local.get(["biliPending"], function (s) {
      if (s.biliPending) {
        chrome.storage.local.remove("biliPending");
        chrome.storage.local.set({ biliStatus: "collecting" });
        chrome.tabs.sendMessage(sender.tab.id, { type: "START_COLLECT" });
      }
    });
    sendResponse({ ok: true });
  }

  if (msg.type === "COLLECT_FAILED") {
    log("采集失败: " + msg.text);
    chrome.storage.local.set({ biliStatus: "error", biliError: msg.text });
    sendResponse({ ok: true });
  }

  if (msg.type === "DATA_COLLECTED") {
    log("收到数据: " + msg.data.stats.history_count + " 浏览 + " + msg.data.stats.fav_count + " 收藏");
    chrome.storage.local.set({ biliStatus: "done", biliData: msg.data });
    fetch(BACKEND + "/api/bilibili-data", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(msg.data),
    }).then(function (resp) { return resp.json(); }).then(function (j) {
      log("后端响应: " + JSON.stringify(j));
      if (!j || !j.ok) {
        // 后端没收到有效记录时不要跳回，否则前端会以为数据就绪
        chrome.storage.local.set({ biliStatus: "error", biliError: (j && j.error) || "后端未接收数据" });
        return;
      }
      log("跳回 MiniWorkBuddy...");
      var url = BACKEND + "/?bili_ready=1";
      if (j.count) url += "&n=" + j.count;
      if (j.span) url += "&span=" + encodeURIComponent(j.span);
      chrome.tabs.create({ url: url });
      if (sender.tab) chrome.tabs.remove(sender.tab.id).catch(function () {});
    }).catch(function (e) {
      log("后端连接失败: " + e);
      chrome.storage.local.set({ biliStatus: "error", biliError: String(e) });
    });
    sendResponse({ ok: true });
  }

  if (msg.type === "START_FROM_POPUP") {
    logs = [];
    log("开始采集...");
    chrome.storage.local.set({ biliStatus: "collecting" });
    chrome.tabs.query({ url: "*://*.bilibili.com/*" }, function (tabs) {
      if (tabs.length > 0) {
        log("找到B站标签页，发送采集指令");
        chrome.tabs.sendMessage(tabs[0].id, { type: "START_COLLECT" });
      } else {
        log("未找到B站标签页，正在打开...");
        chrome.tabs.create({ url: "https://www.bilibili.com" });
        chrome.storage.local.set({ biliPending: true });
      }
    });
    sendResponse({ ok: true });
  }

  if (msg.type === "GET_STATUS") {
    chrome.storage.local.get(["biliStatus", "biliData", "biliLogs", "biliError"], function (s) {
      s.biliLogs = logs;
      sendResponse(s);
    });
    return true;
  }
});