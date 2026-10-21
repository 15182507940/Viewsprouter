/* content.js — 在B站页面注入：通知background页面就绪 + 显示提示 */
(function () {
  chrome.runtime.sendMessage({ type: "PAGE_READY" });

  chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
    if (msg.type === "SHOW_TIP") {
      const tip = document.createElement("div");
      tip.style.cssText = "position:fixed;top:20px;right:20px;z-index:999999;background:#d93025;color:#fff;padding:16px 24px;border-radius:12px;font-size:14px;box-shadow:0 4px 20px rgba(0,0,0,.3)";
      tip.textContent = msg.text;
      document.body.appendChild(tip);
      setTimeout(() => tip.remove(), 8000);
    }
    if (msg.type === "SHOW_STATUS") {
      const s = document.createElement("div");
      s.style.cssText = "position:fixed;top:20px;right:20px;z-index:999999;background:#1a73e8;color:#fff;padding:16px 24px;border-radius:12px;font-size:14px;box-shadow:0 4px 20px rgba(0,0,0,.3)";
      s.textContent = msg.text;
      document.body.appendChild(s);
      setTimeout(() => s.remove(), 5000);
    }
    sendResponse({ ok: true });
  });
})();