const statusEl = document.getElementById("status");
const btn = document.getElementById("actionBtn");
const info = document.getElementById("info");

function updateUI(s) {
  const login = s.biliLogin;
  const st = s.biliStatus;
  if (st === "collecting") {
    statusEl.className = "status collecting";
    statusEl.textContent = "采集中，请稍候...";
    btn.disabled = true;
  } else if (st === "done") {
    statusEl.className = "status done";
    const d = s.biliData;
    statusEl.textContent = `完成！${d?.stats?.history_count || 0} 条浏览，${d?.stats?.fav_count || 0} 条收藏`;
    btn.textContent = "重新采集";
    btn.disabled = false;
  } else if (login) {
    statusEl.className = "status done";
    statusEl.textContent = `已登录：${s.biliUser || "B站用户"}`;
    btn.textContent = "开始采集数据";
    btn.disabled = false;
  } else {
    statusEl.className = "status login";
    statusEl.textContent = "未登录B站，请先登录";
    btn.textContent = "打开B站登录";
    btn.disabled = false;
  }
  info.textContent = "流程：打开B站 → 登录 → 自动采集 → 返回MiniWorkBuddy";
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
}, 2000);