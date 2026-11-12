/* douyin.js — 抖音页面的 content script（隔离世界）
 *
 * 职责只有两件：
 *   1. 让 background 把 douyin_main.js 注入到**页面主世界**（签名由页面 SDK 负责，见该文件注释）
 *   2. 把主世界发来的二维码 / 采集结果转发到本地后端
 *
 * 本文件不直接调用抖音接口，也不接触任何签名逻辑。
 */
(function () {
  const BACKENDS = ["http://127.0.0.1:8000", "http://localhost:8000"];
  let injected = false;

  function injectMainWorld() {
    if (injected) return;
    injected = true;
    // 优先用 chrome.scripting(world: "MAIN")：不受页面 CSP 限制，且 fetch 能拿到签名
    try {
      chrome.runtime.sendMessage({ type: "mw-inject-main-world", file: "douyin_main.js" }, function (resp) {
        if (chrome.runtime.lastError || !resp || !resp.ok) {
          const s = document.createElement("script");
          s.src = chrome.runtime.getURL("douyin_main.js");
          s.onload = function () { s.remove(); };
          s.onerror = function () { console.warn("[MiniWorkBuddy] 注入主世界脚本失败"); };
          (document.head || document.documentElement).appendChild(s);
        }
      });
    } catch (e) {
      const s = document.createElement("script");
      s.src = chrome.runtime.getURL("douyin_main.js");
      (document.head || document.documentElement).appendChild(s);
    }
  }

  /* 通过 background 转发：content script 的 fetch 受页面跨域限制，
     background 有 host_permissions，能直连 127.0.0.1。 */
  function post(path, body) {
    try {
      chrome.runtime.sendMessage({ type: "mw-douyin-post", path: path, body: body || {} },
        function () { void chrome.runtime.lastError; });
    } catch (e) {
      console.warn("[MiniWorkBuddy] 转发失败", e);
    }
  }

  window.addEventListener("message", function (ev) {
    if (ev.source !== window) return;
    const d = ev.data;
    if (!d || d.__mwDouyin !== true) return;

    if (d.type === "qr") {
      const p = d.data || {};
      if (p.kind === "dataurl" && p.value) {
        post("/api/douyin/qr", { image: p.value });
      } else if (p.kind === "rect") {
        // 读不到 data:image 时（少于 1% 的情况）只能让用户直接在抖音页面扫
        post("/api/douyin/qr", { fallback: true, text: "二维码在抖音页面里，请直接扫码" });
      }
    } else if (d.type === "status") {
      post("/api/douyin/plugin-status", d.data || {});
    } else if (d.type === "error") {
      post("/api/douyin/plugin-status", { stage: "error", text: (d.data || {}).text || "采集失败" });
    } else if (d.type === "records") {
      post("/api/douyin/collect", d.data || {});
    }
  });

  injectMainWorld();
})();
