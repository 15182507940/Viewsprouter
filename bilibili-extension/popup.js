const statusEl = document.getElementById("status");
const btn = document.getElementById("actionBtn");
const info = document.getElementById("info");
const logBox = document.getElementById("logBox");

function updateUI(s) {
  const st = s.biliStatus;
  if (st === "collecting") {
    statusEl.className = "status collecting";
    statusEl.textContent = "采集中，请稍候...";
    btn.disabled = true;
  } else if (st === "uploading") {
    statusEl.className = "status collecting";
    statusEl.textContent = "正在发送给本地后端...";
    btn.disabled = true;
  } else if (st === "done") {
    statusEl.className = "status done";
    const d = s.biliData;
    const hc = (d && d.stats && d.stats.history_count) || 0;
    const fc = (d && d.stats && d.stats.fav_count) || 0;
    statusEl.textContent = "完成！" + hc + " 条浏览，" + fc + " 条收藏";
    btn.textContent = "重新采集";
    btn.disabled = false;
  } else if (st === "need_login") {
    statusEl.className = "status login";
    statusEl.textContent = "请先在B站页面登录，登录后点下方按钮";
    btn.textContent = "开始采集数据";
    btn.disabled = false;
  } else if (st === "error") {
    statusEl.className = "status error";
    statusEl.textContent = "出错：" + (s.biliError || "未知错误");
    btn.textContent = "重试";
    btn.disabled = false;
  } else {
    statusEl.className = "status idle";
    statusEl.textContent = "点击下方按钮开始";
    btn.textContent = "打开B站并采集";
    btn.disabled = false;
  }
  info.textContent = "流程：打开B站 → 登录 → 自动采集 → 返回MiniWorkBuddy";
  const logs = s.biliLogs || [];
  if (logs.length > 0) {
    logBox.style.display = "block";
    logBox.innerHTML = logs.map((l) => l + "<br>").join("");
    logBox.scrollTop = logBox.scrollHeight;
  }
}

chrome.runtime.sendMessage({ type: "GET_STATUS" }, updateUI);

btn.addEventListener("click", () => {
  chrome.runtime.sendMessage({ type: "START_FROM_POPUP" }, () => {
    statusEl.className = "status collecting";
    statusEl.textContent = "正在打开B站并采集...";
    btn.disabled = true;
  });
});

setInterval(() => {
  chrome.runtime.sendMessage({ type: "GET_STATUS" }, updateUI);
}, 1000);