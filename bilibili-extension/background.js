/* background.js — 协调：接收 content.js 数据 → 发后端 → 跳回
 * 关键改动：B站标签页里的 content script 不存在时（扩展刚更新、页面没刷新），
 * 用 chrome.scripting 注入后再触发采集，避免「点了没反应」。
 */
const BACKEND = "http://127.0.0.1:8000";
const BILI_AUTO_URL = "https://www.bilibili.com/?minibuddy=auto";
let logs = [];

function log(msg) {
  logs.push(new Date().toLocaleTimeString() + " " + msg);
  chrome.storage.local.set({ biliLogs: logs });
}

/* 给 B站标签页发指令；content script 不在就注入后重试一次 */
function triggerCollect(tabId) {
  chrome.tabs.sendMessage(tabId, { type: "START_COLLECT" }, function () {
    if (!chrome.runtime.lastError) return;
    log("页面里没有采集脚本（可能扩展刚更新），正在注入…");
    chrome.scripting.executeScript({ target: { tabId: tabId }, files: ["content.js"] }, function () {
      if (chrome.runtime.lastError) {
        log("注入失败: " + chrome.runtime.lastError.message + "（请刷新B站页面后重试）");
        chrome.storage.local.set({ biliStatus: "error", biliError: "页面未就绪，请刷新B站页面" });
        return;
      }
      setTimeout(function () {
        chrome.tabs.sendMessage(tabId, { type: "START_COLLECT" }, function () {
          if (chrome.runtime.lastError) log("重试发送失败: " + chrome.runtime.lastError.message);
        });
      }, 600);
    });
  });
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
        triggerCollect(sender.tab.id);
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
      log("后端连接失败: " + e + "（请确认 run.bat 已启动）");
      chrome.storage.local.set({ biliStatus: "error", biliError: "连不上本地后端，请先启动 run.bat" });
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
        triggerCollect(tabs[0].id);
      } else {
        log("没有B站标签页，打开并自动采集");
        chrome.storage.local.set({ biliPending: true });
        chrome.tabs.create({ url: BILI_AUTO_URL });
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
