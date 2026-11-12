/* background.js — 协调：接收 content.js 数据 → 发后端 → 跳回
 * 关键改动：B站标签页里的 content script 不存在时（扩展刚更新、页面没刷新），
 * 用 chrome.scripting 注入后再触发采集，避免「点了没反应」。
 */
const BACKENDS = ["http://127.0.0.1:8000", "http://localhost:8000"];
let BACKEND = BACKENDS[0];
const BILI_AUTO_URL = "https://www.bilibili.com/?minibuddy=auto";
let logs = [];

function log(msg) {
  logs.push(new Date().toLocaleTimeString() + " " + msg);
  chrome.storage.local.set({ biliLogs: logs });
}

/* 上传数据：依次试 127.0.0.1 / localhost，并把「网络不通」和「HTTP 报错」区分开 */
async function postToBackend(payload) {
  let lastErr = "";
  for (const base of BACKENDS) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 12000);
    try {
      const resp = await fetch(base + "/api/bilibili-data", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: ctrl.signal,
      });
      clearTimeout(timer);
      const text = await resp.text();
      let j = null;
      try {
        j = JSON.parse(text);
      } catch (e) {
        return { ok: false, error: `后端返回非 JSON（HTTP ${resp.status}）：${(text || "空响应").slice(0, 150)}` };
      }
      if (!resp.ok) {
        return { ok: false, error: `HTTP ${resp.status}：${(j && j.error) || text.slice(0, 150)}` };
      }
      BACKEND = base;
      return { ok: true, data: j };
    } catch (e) {
      clearTimeout(timer);
      lastErr = `${base} → ${e.name}: ${e.message}`;
      log("上传尝试失败: " + lastErr);
    }
  }
  return { ok: false, error: "连不上本地后端（" + lastErr + "）。请确认 run.bat 窗口还开着，且地址栏是 127.0.0.1:8000" };
}

/* 给 B站标签页发指令；content script 不在就注入后重试一次。days：采集时间范围天数（0=全部） */
function triggerCollect(tabId, days) {
  chrome.tabs.sendMessage(tabId, { type: "START_COLLECT", days: days || 0 }, function () {
    if (!chrome.runtime.lastError) return;
    log("页面里没有采集脚本（可能扩展刚更新），正在注入…");
    chrome.scripting.executeScript({ target: { tabId: tabId }, files: ["content.js"] }, function () {
      if (chrome.runtime.lastError) {
        log("注入失败: " + chrome.runtime.lastError.message + "（请刷新B站页面后重试）");
        chrome.storage.local.set({ biliStatus: "error", biliError: "页面未就绪，请刷新B站页面" });
        return;
      }
      setTimeout(function () {
        chrome.tabs.sendMessage(tabId, { type: "START_COLLECT", days: days || 0 }, function () {
          if (chrome.runtime.lastError) log("重试发送失败: " + chrome.runtime.lastError.message);
        });
      }, 600);
    });
  });
}

/* 回到 MiniWorkBuddy：优先复用已打开的本站标签页，没有就新开 */
function jumpBack(query, biliTabId, closeBiliTab) {
  const url = BACKEND + "/?" + query;
  if (closeBiliTab && biliTabId) {
    chrome.tabs.remove(biliTabId).catch(function () {});
  }
  chrome.tabs.query({ url: BACKEND + "/*" }, function (tabs) {
    if (tabs && tabs.length) {
      chrome.tabs.update(tabs[0].id, { url: url, active: true });
      try { chrome.windows.update(tabs[0].windowId, { focused: true }); } catch (e) {}
      log("已切回 MiniWorkBuddy 标签页");
    } else {
      chrome.tabs.create({ url: url });
      log("已打开 MiniWorkBuddy");
    }
  });
}

/* ---------- 兜底驱动：后台主动把采集拉起来 ----------
   以前完全依赖「URL 带 minibuddy 参数 + content script 自动启动」，
   只要 SPA 刷新冲掉脚本、或脚本没注入，页面就静默什么都不发生。
   这里改成：B站页面一加载完，后台自己往那个标签页发 START_COLLECT；
   没人接就手动注入 content.js 再发一次。 */
const _startedTabs = new Set();

function _driveCollect(tabId, days) {
  const send = () => new Promise(function (resolve) {
    try {
      chrome.tabs.sendMessage(tabId, { type: "START_COLLECT", days: days }, function (resp) {
        resolve(!chrome.runtime.lastError && resp && resp.ok);
      });
    } catch (e) { resolve(false); }
  });
  (async function () {
    if (await send()) { log("后台已驱动标签页开始采集"); return; }
    try {
      await chrome.scripting.executeScript({ target: { tabId: tabId }, files: ["content.js"] });
      log("页面里没有采集脚本，已手动注入");
      await new Promise(function (r) { setTimeout(r, 400); });
      const ok = await send();
      log(ok ? "注入后已开始采集" : "注入成功但采集未响应（看页面右上角有没有绿色提示条）");
    } catch (e) {
      log("注入失败：" + (e && e.message));
    }
  })();
}

chrome.tabs.onUpdated.addListener(function (tabId, info, tab) {
  if (!info || info.status !== "complete") return;
  const url = (tab && tab.url) || "";
  if (url.indexOf("bilibili.com") < 0 || url.indexOf("minibuddy") < 0) return;
  if (_startedTabs.has(tabId)) return;
  _startedTabs.add(tabId);
  let days = 30;
  const m = /[?&]days=(\d+)/.exec(url);
  if (m) days = parseInt(m[1], 10);
  log("检测到采集请求（tab " + tabId + "，范围 " + days + " 天）");
  _driveCollect(tabId, days);
});

chrome.tabs.onRemoved.addListener(function (tabId) { _startedTabs.delete(tabId); });

chrome.runtime.onMessage.addListener(function (msg, sender, sendResponse) {
  /* 抖音：content script 把主世界的数据转发到本地后端
   * 放在 background 发请求，才不受抖音页面的跨域策略限制。 */
  if (msg.type === "mw-douyin-post") {
    const body = msg.body || {};
    (async function () {
      let lastErr = "本地服务未启动";
      for (const base of BACKENDS) {
        try {
          const r = await fetch(base + msg.path, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          });
          const j = await r.json();
          BACKEND = base;
          sendResponse({ ok: true, data: j });
          return;
        } catch (e) {
          lastErr = String(e);
        }
      }
      sendResponse({ ok: false, error: lastErr });
    })();
    return true;   // 异步响应
  }

  /* 抖音：把主世界脚本注入到页面（world:MAIN）
   * 必须走 MAIN 世界，隔离世界里的 fetch 不会被抖音安全 SDK 接管，拿不到签名。 */
  if (msg.type === "mw-inject-main-world") {
    const tabId = sender.tab && sender.tab.id;
    if (!tabId) {
      sendResponse({ ok: false, error: "no tab" });
      return true;
    }
    chrome.scripting.executeScript(
      { target: { tabId: tabId }, world: "MAIN", files: [msg.file || "douyin_main.js"] },
      function () {
        if (chrome.runtime.lastError) {
          sendResponse({ ok: false, error: chrome.runtime.lastError.message });
        } else {
          sendResponse({ ok: true });
        }
      }
    );
    return true;   // 异步响应
  }

  if (msg.type === "LOG") {
    log(msg.text);
    sendResponse({ ok: true });
  }

  if (msg.type === "PAGE_READY") {
    log("B站页面已就绪");
    chrome.storage.local.get(["biliPending", "biliDays"], function (s) {
      if (s.biliPending) {
        chrome.storage.local.remove("biliPending");
        chrome.storage.local.set({ biliStatus: "collecting" });
        triggerCollect(sender.tab.id, s.biliDays);
      }
    });
    sendResponse({ ok: true });
  }

  if (msg.type === "COLLECT_FAILED") {
    log("采集失败: " + msg.text);
    chrome.storage.local.set({ biliStatus: "error", biliError: msg.text });
    // 采集失败也要把人送回去，不能把用户扔在 B站 页上。
    // bili_ready=2 表示「采集中途失败」，产品页会显示具体原因。
    jumpBack("bili_ready=2&err=" + encodeURIComponent(msg.text || "未知原因"),
             sender.tab ? sender.tab.id : null, false);
    sendResponse({ ok: true });
    return true;
  }

  if (msg.type === "DATA_COLLECTED") {
    const hc = (msg.data.stats && msg.data.stats.history_count) || 0;
    const fc = (msg.data.stats && msg.data.stats.fav_count) || 0;
    log("收到数据: " + hc + " 浏览 + " + fc + " 收藏，开始上传后端");
    chrome.storage.local.set({ biliStatus: "uploading", biliData: msg.data });
    const biliTabId = sender.tab ? sender.tab.id : null;

    postToBackend(msg.data).then(function (res) {
      if (!res.ok) {
        log("上传失败: " + res.error);
        chrome.storage.local.set({ biliStatus: "error", biliError: res.error });
        sendResponse({ ok: false, error: res.error });
        jumpBack("bili_ready=0&err=" + encodeURIComponent(res.error), biliTabId, false);
        return;
      }
      const j = res.data;
      log("后端响应: " + JSON.stringify(j).slice(0, 200));
      if (!j || !j.ok) {
        const err = (j && j.error) || "后端未接收数据";
        chrome.storage.local.set({ biliStatus: "error", biliError: err });
        sendResponse({ ok: false, error: err });
        jumpBack("bili_ready=0&err=" + encodeURIComponent(err), biliTabId, false);
        return;
      }
      chrome.storage.local.set({ biliStatus: "done" });
      var q = "bili_ready=1";
      if (j.count) q += "&n=" + j.count;
      if (j.span) q += "&span=" + encodeURIComponent(j.span);
      sendResponse({ ok: true, count: j.count, span: j.span || "" });
      jumpBack(q, biliTabId, true);
    });
    return true;   // 异步响应：等后端结果再回给 content.js
  }

  /* B站 采集进度：只用于页面进度条，丢了也不影响数据 */
  if (msg.type === "MW_BILI_PROGRESS") {
    try {
      fetch(BACKEND + "/api/bili-progress", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(msg.payload || {}),
      }).catch(function () {});
    } catch (e) {}
    sendResponse({ ok: true });
    return true;
  }

  if (msg.type === "HEALTH_CHECK") {
    (async function () {
      const lines = ["插件版本 " + chrome.runtime.getManifest().version];
      const granted = await new Promise((r) => {
        try {
          chrome.permissions.contains({ origins: ["http://127.0.0.1:8000/*"] }, (ok) => r(!!ok));
        } catch (e) { r(false); }
      });
      lines.push("host 权限(127.0.0.1:8000)：" + (granted ? "已授予" : "未授予 ← 这就是连不上的原因"));
      for (const base of BACKENDS) {
        try {
          const r = await fetch(base + "/api/privacy", { method: "GET", cache: "no-store" });
          const t = await r.text();
          lines.push(`${base} → HTTP ${r.status}  ${(t || "").slice(0, 50)}`);
        } catch (e) {
          lines.push(`${base} → 失败 ${e.name}: ${e.message}`);
        }
      }
      lines.push("提示：浏览器里能打开 http://127.0.0.1:8000 不代表插件能连，扩展要单独授权");
      sendResponse({ ok: true, text: lines.join("\n") });
    })();
    return true;
  }

  if (msg.type === "START_FROM_POPUP") {
    logs = [];
    log("开始采集...");
    chrome.storage.local.set({ biliStatus: "collecting" });
    chrome.storage.local.get(["biliDays"], function (s) {
      var days = (s && s.biliDays) || 0;
      log("采集范围：" + (days > 0 ? "最近 " + days + " 天" : "全部历史"));
      chrome.tabs.query({ url: "*://*.bilibili.com/*" }, function (tabs) {
        if (tabs.length > 0) {
          log("找到B站标签页，发送采集指令");
          triggerCollect(tabs[0].id, days);
        } else {
          log("没有B站标签页，打开并自动采集");
          chrome.storage.local.set({ biliPending: true });
          chrome.tabs.create({ url: BILI_AUTO_URL + "&days=" + days });
        }
      });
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
