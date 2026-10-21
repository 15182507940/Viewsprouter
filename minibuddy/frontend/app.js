/* MiniWorkBuddy 信息茧房检测 Agent 前端
 * 有后端时用 SSE 接真实主循环；纯前端打开时降级 MOCK。
 */
(function () {
  "use strict";

  const ONLINE = location.protocol.startsWith("http");
  const API = "";

  /* ================= MOCK 数据（降级用） ================= */
  const SAMPLES = {
    cocoon: {
      label: "demo_cocoon.csv", records: 180,
      userNote: "茧房型 · 娱乐游戏占 78% · 深夜过半",
      metrics: { entropy: 0.52, diversity: 0.30, repeat_rate: 0.83, night_ratio: 0.59, finish_rate: 0.31, save_watch_gap: 0.54 },
      category_dist: { "娱乐": 0.83, "游戏": 0.11, "科技": 0.07 },
      psych: "你的信息摄入正在进入「舒适区坍缩」状态。83% 的观看集中在娱乐类，深夜占比 59%。收藏率远超完播率——收藏带来的「我在进步」即时奖励替代了真实学习，形成「收藏越多→焦虑越重→收藏更多」的闭环。你不是懒，是算法和大脑的奖励机制合谋了。",
      resources: [
        { who: "UP: 硬核科技观察", what: "每周 3 期 · 科技行业拆解", why: "替代 Top3 重复作者" },
        { who: "关键词: 认知科学公开课", what: "每次 ≥25 分钟", why: "深夜时间置换为低刺激学习" },
        { who: "纪录片频道: 地球脉动", what: "每周 2 期", why: "开拓娱乐之外的题材带宽" },
      ],
      plan: [
        "将 22:00–02:00 观看窗口压缩 50%，22:30 设「收工提醒」，替换为 30 分钟纸质阅读。",
        "每周固定 3 个「破壁日」，从娱乐转向科技课/纪录片，每次 ≥25 分钟。",
        "把收藏夹 20% 改造为「本周必看」清单：看完才允许新增收藏。",
        "关注 3–5 位跨领域 UP 主，替代重复作者中的 2 位。",
      ],
      verdict: { score: 32, grade: "信息亚健康", tone: "warn" },
    },
    balanced: {
      label: "demo_balanced.csv", records: 180,
      userNote: "均衡型 · 6 品类均衡 · 时段分散",
      metrics: { entropy: 0.98, diversity: 0.82, repeat_rate: 0.13, night_ratio: 0.16, finish_rate: 0.73, save_watch_gap: 0.0 },
      category_dist: { "科技": 0.24, "知识": 0.22, "纪录": 0.20, "生活": 0.16, "娱乐": 0.10, "游戏": 0.08 },
      psych: "你的信息结构整体健康：品类均衡（信息熵 0.98），注意力质量良好（看完率 73%），深夜占比低，说明观看是主动选择而非被动吞噬。几乎没有「收藏焦虑」——学习转化是真实的。改进空间是适度引入 1-2 个陌生领域。",
      resources: [
        { who: "UP: 沙盘上的战争", what: "每周 1 期 · 历史博弈", why: "开拓 0 接触新领域" },
        { who: "关键词: 哲学入门 15 讲", what: "每次 15 分钟起步", why: "低门槛采样陌生题材" },
        { who: "播客: 半拿铁", what: "通勤时听", why: "碎片时间升级为信息带宽" },
      ],
      plan: [
        "保持现有节奏，每周 1 个晚上改造为「主题学习夜」。",
        "主动采样 1–2 个陌生领域（哲学、天文），每次 15 分钟起步。",
        "把最感兴趣的三位创作者加入「深挖名单」，每周精读 1 期。",
      ],
      verdict: { score: 86, grade: "信息均衡", tone: "good" },
    },
  };

  const $ = (id) => document.getElementById(id);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  const el = {
    chatLog: $("chatLog"), identityInput: $("identityInput"), startBtn: $("startBtn"),
    timeline: $("timeline"), timelineEmpty: $("timelineEmpty"), stepCount: $("stepCount"),
    sendBtn: $("sendBtn"), reportArea: $("reportArea"), downloadBtn: $("downloadBtn"),
    statusText: $("statusText"), statusDot: document.querySelector(".status-dot"),
    modeBadge: $("modeBadge"),
    fileInput: $("fileInput"), uploadBtn: $("uploadBtn"), fileList: $("fileList"), dropZone: $("dropZone"),
  };
  let pendingFiles = [];

  if (ONLINE) {
    el.modeBadge.textContent = "LIVE · 后端连接";
    fetch(API + "/api/task", { method: "OPTIONS" }).catch(() => {});
  } else {
    el.modeBadge.textContent = "MOCK · 纯前端";
  }

  /* ================= 分栏拖拽 ================= */
  const columnsEl = document.querySelector(".columns");
  const DIV_MIN = { left: 230, mid: 280, right: 400 };
  const colState = { c1: 330, c3: null };
  function defaultC3() { return columnsEl ? Math.max(400, Math.round(columnsEl.clientWidth * 0.47)) : 400; }
  function applyCols() {
    if (!columnsEl || columnsEl.clientWidth < 720) return;
    const usable = columnsEl.clientWidth - 16;
    let c1 = colState.c1, c3 = colState.c3 == null ? defaultC3() : colState.c3;
    c1 = Math.min(Math.max(c1, DIV_MIN.left), usable - DIV_MIN.mid - DIV_MIN.right);
    c3 = Math.min(Math.max(c3, DIV_MIN.right), usable - DIV_MIN.mid - c1);
    colState.c1 = c1; colState.c3 = c3;
    columnsEl.style.gridTemplateColumns = `${c1}px 8px minmax(0, 1fr) 8px ${c3}px`;
  }
  document.querySelectorAll(".divider").forEach((div) => {
    let dragging = null;
    div.addEventListener("pointerdown", (e) => {
      if (!columnsEl || columnsEl.clientWidth < 720) return;
      dragging = { edge: div.dataset.edge, startX: e.clientX, c1: colState.c1, c3: colState.c3 == null ? defaultC3() : colState.c3 };
      div.classList.add("dragging"); document.body.classList.add("no-select");
      try { div.setPointerCapture(e.pointerId); } catch (err) {}
      e.preventDefault();
    });
    div.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      const dx = e.clientX - dragging.startX;
      if (dragging.edge === "left") colState.c1 = dragging.c1 + dx;
      else colState.c3 = dragging.c3 - dx;
      applyCols();
    });
    const end = () => { if (!dragging) return; dragging = null; div.classList.remove("dragging"); document.body.classList.remove("no-select"); };
    div.addEventListener("pointerup", end); div.addEventListener("pointercancel", end);
    div.addEventListener("dblclick", () => { colState.c1 = 330; colState.c3 = null; columnsEl.style.gridTemplateColumns = ""; applyCols(); });
  });
  window.addEventListener("resize", applyCols); applyCols();

  let currentSample = "";
  let running = false, analyzed = false, dataReady = false;
  const talkMemory = { lastTopic: "", lastReply: "" };
  let lastReportId = null;
  let chatHistory = [];

  const biliBtn = $("biliBtn"), douyinBtn = $("douyinBtn"), installExtBtn = $("installExtBtn");
  const sampleBtn = $("sampleBtn");

  const SAMPLE_INFO = {
    cocoon: "茧房型 · 180 条 · 娱乐游戏占 83% · 深夜 59%",
    balanced: "均衡型 · 180 条 · 6 分区均衡 · 完播 73%",
  };

  /* 离线演示入口：不联网、不登录，直接用仓库里的样例 CSV 跑完整链路 */
  if (sampleBtn) {
    sampleBtn.addEventListener("click", () => {
      if (!checkPrivacy()) return;
      const cocoon = window.confirm(
        "用内置样例数据演示（不联网、不需要登录B站）：\n\n" +
        "「确定」= 茧房型（娱乐集中 + 深夜刷 + 收藏多看完少）\n" +
        "「取消」= 均衡型（多分区 + 时段分散 + 完播高）"
      );
      currentSample = cocoon ? "cocoon" : "balanced";
      dataReady = true;
      analyzed = false;
      el.startBtn.disabled = false;
      el.statusText.textContent = "样例数据已载入";
      sampleBtn.classList.add("active");
      biliBtn.classList.remove("active");
      douyinBtn.classList.remove("active");
      pushMsg("agent",
        `已载入内置样例：${SAMPLE_INFO[currentSample]}。\n` +
        `这份数据来自仓库 samples/ 目录，用于离线演示和现场兜底。直接点「开始检测」即可。`);
    });
  }

  const PRIVACY_NOTICE =
    "📋 隐私声明与免责条款\n\n" +
    "1. 本工具仅用于分析你本人的信息摄入习惯，不收集、不存储、不传播他人数据。\n" +
    "2. 你的 B站数据仅在本地分析，检测完成后自动删除，不上传到任何第三方服务器。\n" +
    "3. 推荐使用「浏览器插件」方式（数据在本地处理），Cookie 方式需你自行承担风险。\n" +
    "4. 本工具不保存你的登录凭证，分析完毕即丢弃。\n" +
    "5. 你有权随时停止使用并要求删除数据。\n\n" +
    "点击「确定」表示你已阅读并同意以上条款。";

  function checkPrivacy() {
    if (localStorage.getItem("mw_agreed") === "1") return true;
    const ok = confirm(PRIVACY_NOTICE);
    if (ok) localStorage.setItem("mw_agreed", "1");
    return ok;
  }

  biliBtn.addEventListener("click", async () => {
    if (!checkPrivacy()) return;
    currentSample = "bilibili";
    biliBtn.classList.add("active"); douyinBtn.classList.remove("active");
    const method = confirm(
      "选择获取方式：\n\n" +
      "「确定」= 浏览器插件（推荐，更安全）\n" +
      "  数据在浏览器本地处理，不传凭证\n\n" +
      "「取消」= Cookie 方式（快捷，有风险）\n" +
      "  需粘贴 SESSDATA，仅供个人使用"
    );
    if (method) {
      window.open("https://www.bilibili.com/?minibuddy=auto", "_blank");
      pushMsg("agent",
        "已打开 B站，页面会自动开始采集（约 5~15 秒，历史越多越久），采完自动跳回来，不用再点插件图标。\n\n" +
        "如果 B站页面没有任何反应，依次检查：\n" +
        "1️⃣ 是否已登录 B站（未登录会提示登录）\n" +
        "2️⃣ 插件是否装了 1.2 版（点「🔧 安装插件」看步骤）\n" +
        "3️⃣ 关掉旧 B站标签页，重新点本按钮");
      return;
    }
    const sessdata = prompt(
      "⚠️ 仅供个人分析使用，风险自担，用完建议换密码\n\n" +
      "方法A（推荐）：从开发者工具获取\n" +
      "  1. 打开 bilibili.com 并登录\n" +
      "  2. 按 F12 打开开发者工具\n" +
      "  3. 点顶部「应用程序」(Application) 标签\n" +
      "     （看不到就点 >> 展开找）\n" +
      "  4. 左侧：存储 → Cookie → bilibili.com\n" +
      "  5. 找到 SESSDATA 行，双击值复制\n" +
      "  6. 粘贴到下方输入框\n\n" +
      "方法B（备选）：从网络请求获取\n" +
      "  1. F12 →「网络」(Network) 标签\n" +
      "  2. 刷新页面，点任意请求\n" +
      "  3.「标头」→ Request Headers → cookie\n" +
      "  4. 复制整行 cookie 值粘贴到下方\n\n" +
      "粘贴 SESSDATA 值 或 完整 Cookie 均可：",
      ""
    );
    if (!sessdata) return;
    pushMsg("user", "获取B站数据（Cookie方式）");
    const p = pushMsg("agent", "正在获取你的 B站数据...", true);
    try {
      const r = await fetch(API + "/api/bilibili-cookie", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sessdata }),
      });
      if (!r.ok) { p.classList.remove("typing"); p.textContent = "后端错误(" + r.status + ")，请确认已重启 run.bat"; return; }
      const ct = r.headers.get("Content-Type") || "";
      if (!ct.includes("json")) { p.classList.remove("typing"); p.textContent = "后端返回异常，请确认已安装依赖(pip install requests)并重启 run.bat"; return; }
      const d = await r.json();
      p.classList.remove("typing");
      if (d.ok) {
        p.textContent = `获取成功！${d.username || ""}${d.history_count} 条浏览 + ${d.fav_count} 条收藏` +
          (d.span ? `，时间跨度 ${d.span}` : "") +
          `。数据仅用于本地分析，检测完自动删除。现在点「开始检测」🎉`;
        dataReady = true; el.startBtn.disabled = false;
        el.statusText.textContent = "数据就绪";
      } else {
        p.textContent = `获取失败：${d.error}`;
      }
    } catch (e) {
      p.classList.remove("typing");
      p.textContent = `请求失败：${e}`;
    }
    el.chatLog.scrollTop = el.chatLog.scrollHeight;
  });
  douyinBtn.addEventListener("click", () => {
    // 抖音未接入：不改 currentSample，避免下次检测静默拿样例数据分析
    douyinBtn.classList.add("active"); biliBtn.classList.remove("active");
    pushMsg("agent", "抖音数据获取功能开发中，敬请期待！先用「📺 哔哩哔哩」采集数据吧 🎵");
  });
  installExtBtn.addEventListener("click", () => {
    const url = (ONLINE ? API : "") + "/api/extension";
    fetch(url).then((r) => r.blob()).then((blob) => {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "minibuddy-bilibili-extension.zip";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(a.href);
    }).catch(() => {
      window.open(url, "_blank");
    });
    pushMsg("agent",
      "插件 zip 已开始下载！按以下步骤安装：\n\n" +
      "1️⃣ 解压下载的 zip 文件到任意目录\n" +
      "2️⃣ Chrome 地址栏输入 chrome://extensions\n" +
      "3️⃣ 右上角开启「开发者模式」\n" +
      "4️⃣ 点「加载已解压的扩展程序」\n" +
      "5️⃣ 选择刚解压的文件夹\n\n" +
      "安装成功后，点「📺 哔哩哔哩」就能自动采集数据了！🎉\n" +
      "有任何问题随时问我，我一步步教你装！"
    );
  });

  const params = new URLSearchParams(location.search);
  if (params.get("bili_ready") === "1") {
    currentSample = "bilibili";
    dataReady = true;
    el.startBtn.disabled = false;
    biliBtn.classList.add("active");
    const n = params.get("n"), span = params.get("span");
    el.statusText.textContent = "数据就绪";
    pushMsg("agent",
      `B 站数据采集完成！${n ? n + " 条记录" : ""}${span ? "，时间跨度 " + span : ""}。` +
      `「开始检测」已点亮，点它出报告 🎉`);
    history.replaceState(null, "", location.pathname);
  } else if (params.get("bili_ready") === "0") {
    const err = params.get("err") || "未知错误";
    dataReady = false;
    el.startBtn.disabled = true;
    pushMsg("agent",
      "数据采到了，但本地后端没接收：" + err + "\n\n" +
      "检查顺序：① run.bat 是否在运行（8000 端口）② 重启 run.bat 后再点「📺 哔哩哔哩」重试。\n" +
      "也可以直接用 Cookie 方式，只要粘贴 SESSDATA。");
    history.replaceState(null, "", location.pathname);
  }

  /* ================= UI 公共函数 ================= */
  function addStep(name, tool, desc) {
    el.timelineEmpty && el.timelineEmpty.remove();
    const card = document.createElement("div");
    card.className = "step-card";
    card.innerHTML = `<div class="step-node"></div><div class="step-head"><span class="step-name"></span><span class="step-tool"></span><span class="step-state"></span></div><div class="step-desc"></div>`;
    el.timeline.appendChild(card);
    requestAnimationFrame(() => card.classList.add("enter"));
    const set = (cls) => card.classList.remove("step-running", "step-done", "step-error") || card.classList.add(cls);
    const api = {
      setInfo(n, t, d) { card.querySelector(".step-name").textContent = n; card.querySelector(".step-tool").textContent = t; card.querySelector(".step-desc").textContent = d; },
      setState(s, txt) { card.querySelector(".step-state").textContent = txt; set("step-" + s); return card; },
      addData(json, cls) { const d = document.createElement("div"); d.className = "step-data" + (cls ? " " + cls : ""); d.textContent = json; card.appendChild(d); },
    };
    api.setInfo(name, tool, desc);
    return api;
  }

  function pushMsg(who, text, typing) {
    const wrap = document.createElement("div");
    wrap.className = "msg " + who;
    wrap.innerHTML = `<div class="msg-avatar">${who === "user" ? "你" : "BW"}</div><div class="msg-body"><div class="msg-name">${who === "user" ? "你" : "信息茧房检测 Agent"}</div><p></p></div>`;
    const pEl = wrap.querySelector("p");
    pEl.textContent = typing ? "思考中" : text;
    if (typing) pEl.classList.add("typing");
    el.chatLog.appendChild(wrap); el.chatLog.scrollTop = el.chatLog.scrollHeight;
    return pEl;
  }

  /* 统一的二次确认弹窗：返回 Promise<boolean> */
  function askConfirm(message, opts) {
    opts = opts || {};
    return new Promise((resolve) => {
      const mask = $("confirmMask");
      if (!mask) { resolve(window.confirm(message)); return; }
      $("confirmTitle").textContent = opts.title || "需要你确认";
      $("confirmBody").textContent = message;
      $("confirmYes").textContent = opts.yes || "同意";
      $("confirmNo").textContent = opts.no || "取消";
      mask.hidden = false;
      const finish = (v) => {
        mask.hidden = true;
        $("confirmYes").onclick = null;
        $("confirmNo").onclick = null;
        resolve(v);
      };
      $("confirmYes").onclick = () => finish(true);
      $("confirmNo").onclick = () => finish(false);
    });
  }

  function setRunning(state) {
    running = state; el.startBtn.disabled = state;
    el.statusDot.classList.toggle("running", state);
    el.statusText.textContent = state ? "运行中" : "空闲";
  }

  const TOOL_NAMES = {
    read_records: ["读取观看记录", "解析 CSV 并校验字段"],
    compute_metrics: ["计算六维指标", "调 C++ 引擎批量计算"],
    profile_psych: ["心理画像推断", "结合指标与自述推断心理模式"],
    search_resources: ["检索破壁资源", "匹配 UP 主/关键词/时长"],
    make_chart: ["生成雷达图", "六维健康分 SVG"],
    make_report: ["组装报告", "拼装单文件 HTML"],
    finish: ["完成", ""],
  };

  /* ================= LIVE 模式（SSE 接后端） ================= */
  async function runLive() {
    if (running) return;
    if (!dataReady) { pushMsg("agent", "先选一个数据来源：📺 哔哩哔哩（联网采集）、🧪 样例数据（离线演示），然后点「开始检测」。"); return; }
    setRunning(true); analyzed = false; el.sendBtn.disabled = true;
    chatHistory = [];
    const identity = el.identityInput.value.trim() || "匿名用户";
    el.timeline.innerHTML = "";
    el.reportArea.innerHTML = `<div class="report-empty"><div class="empty-line"></div><p>分析进行中，报告即将生成…</p></div>`;
    el.downloadBtn.disabled = true; el.stepCount.textContent = "0 步";
    const SRC_LABEL = { bilibili: "哔哩哔哩（已采集）", cocoon: "内置样例·茧房型", balanced: "内置样例·均衡型" };
    pushMsg("user", `${identity}\n数据源：${SRC_LABEL[currentSample] || currentSample || "未选择"}`);
    pushMsg("agent", "收到，正在自主拆解步骤并调用工具，执行过程实时显示在中间栏。");

    let resp;
    try {
      resp = await fetch(API + "/api/task", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ identity, sample: currentSample }),
      });
    } catch (e) {
      pushMsg("agent", "后端连接失败，切换到 MOCK 模式演示。");
      setRunning(false); runMock(); return;
    }
    if (!resp.ok) { pushMsg("agent", "任务提交失败：" + resp.status); setRunning(false); return; }
    const { task_id } = await resp.json();

    const es = new EventSource(API + "/api/stream/" + task_id);
    let stepCount = 0, t0 = performance.now();

    es.addEventListener("step_end", (ev) => {
      const d = JSON.parse(ev.data);
      stepCount++;
      const [name, desc] = TOOL_NAMES[d.tool] || [d.tool, ""];
      const s = addStep(name, d.tool, desc);
      s.setState("done", d.duration_ms + "ms");
      if (d.args) s.addData("参数 " + d.args, "args");   // 任务书要求：调用了什么
      if (d.summary) s.addData(d.summary);
      el.stepCount.textContent = stepCount + " 步";
    });

    // 危险操作：Agent 停下来等用户点同意/取消
    es.addEventListener("confirm", (ev) => {
      let d = {};
      try { d = JSON.parse(ev.data); } catch (e) {}
      askConfirm(d.message || "Agent 要执行一个可能覆盖数据的操作，是否继续？",
        { title: "执行前确认", yes: "同意，继续", no: "取消" }
      ).then((ok) => {
        fetch(API + "/api/confirm", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id: d.id, allow: ok }),
        }).catch(() => {});
        pushMsg("agent", ok ? "已同意，继续执行。" : "已取消该操作，原文件保持不动。");
      });
    });

    es.addEventListener("done", async (ev) => {
      const d = JSON.parse(ev.data);
      es.close();
      const elapsed = ((performance.now() - t0) / 1000).toFixed(1);
      const foot = document.createElement("div");
      foot.className = "timeline-foot";
      foot.textContent = `✅ 完成：${stepCount} 步 · ${elapsed}s · ${d.summary || ""}`;
      el.timeline.appendChild(foot);
      pushMsg("agent", `检测完成（${stepCount} 步 · ${elapsed}s）。报告已在右侧生成，可下载离线查看。`);
      analyzed = true; el.sendBtn.disabled = false;
      if (d.report_id) {
        lastReportId = d.report_id;
        el.reportArea.innerHTML = `<iframe class="report-iframe" src="${API}/api/artifact/${d.report_id}.html"></iframe>`;
        el.downloadBtn.disabled = false;
      } else {
        el.reportArea.innerHTML = `<div class="report-empty"><p>${d.summary || "完成"}</p></div>`;
      }
      setRunning(false);
      el.identityInput.placeholder = "就报告结果自由提问…";

      if (ONLINE && currentSample === "bilibili") {
        // 危险操作：删除用户原始数据前必须确认
        const del = await askConfirm(
          "检测完成了。\n\n要现在删除本次采集的原始观看记录吗？\n\n" +
          "· 删除：原始 CSV 从本机移除，符合隐私声明\n" +
          "· 保留：留在临时目录，方便马上再跑一次",
          { title: "隐私数据清理", yes: "删除数据", no: "先保留" }
        );
        if (del) {
          await fetch(API + "/api/cleanup", { method: "POST" }).catch(() => {});
          dataReady = false;
          el.startBtn.disabled = true;
          pushMsg("agent", "已删除本次采集的原始数据。想再检测，请重新点「📺 哔哩哔哩」采集。");
        } else {
          pushMsg("agent", "已保留本次数据（仅存在本机临时目录），可以直接再点「开始检测」重跑。");
        }
      } else if (currentSample === "bilibili") {
        dataReady = false;
        el.startBtn.disabled = true;
      } else {
        el.statusText.textContent = "样例数据就绪";
        pushMsg("agent", "这份是内置样例，可以直接再点一次「开始检测」，或改成另一种样例做对比。");
      }
    });

    es.addEventListener("failed", (ev) => {
      es.close();
      let msg = "检测未完成";
      try { msg = JSON.parse(ev.data).message || msg; } catch (e) {}
      pushMsg("agent", "检测终止：" + msg);
      el.reportArea.innerHTML = `<div class="report-empty"><p style="color:#b45309">未生成报告：${msg}</p></div>`;
      el.statusText.textContent = "已终止";
      setRunning(false);
    });

    es.addEventListener("error", () => {
      es.close();
      if (running) { pushMsg("agent", "连接中断，已返回已有结果。"); setRunning(false); }
    });
  }

  /* ================= MOCK 模式（降级） ================= */
  async function runMock() {
    if (running) return;
    setRunning(true); analyzed = false; el.sendBtn.disabled = true;
    chatHistory = [];
    const s = SAMPLES[currentSample || "cocoon"];
    const userText = el.identityInput.value.trim() || "匿名用户";
    el.timeline.innerHTML = "";
    el.reportArea.innerHTML = `<div class="report-empty"><div class="empty-line"></div><p>分析进行中…</p></div>`;
    el.downloadBtn.disabled = true; el.stepCount.textContent = "0 / 0 步";
    pushMsg("user", `${userText}\n数据源：${s.label}（${s.userNote}）`);
    pushMsg("agent", `收到，正在分析「${s.label}」。（MOCK 模式，纯前端演示）`);

    const steps = [];
    const tick = () => { el.stepCount.textContent = `${steps.length} 步`; };
    const step = (n, t, d) => { const c = addStep(n, t, d); steps.push(c); return c; };

    step("任务拆解", "planner", "拆解为可执行子任务"); await sleep(600); steps[steps.length-1].setState("done",""); steps[steps.length-1].addData("→ 读取/算指标/心理画像/破壁/图表/报告"); tick();
    const r = step("读取记录", "read_records", "解析 CSV"); await sleep(500); r.setState("done",""); r.addData(`✓ ${s.records} 条 · 9 字段校验通过`); tick();
    const c = step("计算六维指标", "compute_metrics", "调 C++ 引擎"); await sleep(500); c.setState("done",""); c.addData(JSON.stringify(s.metrics,null,1)); tick();
    const p = step("心理画像", "profile_psych", "推断心理模式"); await sleep(700); p.setState("done",""); p.addData("→ " + s.psych.slice(0,50) + "…"); tick();
    const sr = step("破壁检索", "search_resources", "匹配 UP 主"); await sleep(500); sr.setState("done",""); tick();
    const ch = step("雷达图", "make_chart", "SVG"); await sleep(400); ch.setState("done",""); tick();
    const rp = step("组装报告", "make_report", "HTML"); await sleep(600); rp.setState("done",""); tick();

    const foot = document.createElement("div"); foot.className = "timeline-foot";
    foot.textContent = `✅ 完成：${steps.length} 步 · 报告已生成`;
    el.timeline.appendChild(foot);
    pushMsg("agent", `检测完成。结论「${s.verdict.grade}」，报告在右侧。`);
    analyzed = true; el.sendBtn.disabled = false;
    el.identityInput.placeholder = "就报告结果自由提问…";
    renderMockReport(s); el.downloadBtn.disabled = false;
    setRunning(false);
  }

  /* ================= MOCK 报告渲染 ================= */
  function healthValues(s) {
    const m = s.metrics;
    return [["视野广度",m.entropy],["内容多样",m.diversity],["作者多元",1-m.repeat_rate],["时段健康",1-m.night_ratio],["学习完成",m.finish_rate],["收藏克制",1-m.save_watch_gap]];
  }
  function radarSVG(s, size=236) {
    const R=size*0.335, cx=size/2, cy=(size+34)/2-4, n=6, pts=[];
    for (let i=0;i<n;i++){const a=-Math.PI/2+i*2*Math.PI/n; pts.push([cx+R*Math.cos(a),cy+R*Math.sin(a)]);}
    const good=s.verdict.tone==="good", fill=good?"#34d399":"#f59e0b", fs=good?"rgba(52,211,153,0.28)":"rgba(245,158,11,0.28)";
    let g="",sp="",lb="";
    for (const r of [0.25,0.5,0.75,1]) g+=`<polygon points="${pts.map(([x,y])=>(cx+(x-cx)*r)+","+(cy+(y-cy)*r)).join(" ")}" fill="none" stroke="${good?"#d9e9e0":"#eee0cc"}" stroke-width="1"/>`;
    sp=pts.map(([x,y])=>`<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="${good?"#d9e9e0":"#eee0cc"}" stroke-width="1"/>`).join("");
    lb=healthValues(s).map((h,i)=>{const [x,y]=pts[i],lx=cx+(x-cx)*1.14,ly=cy+(y-cy)*1.14,an=lx<cx-6?"end":lx>cx+6?"start":"middle";return `<text x="${lx}" y="${ly}" font-size="9.5" fill="#6b7280" text-anchor="${an}" dominant-baseline="middle">${h[0]}</text>`;}).join("");
    const dp=healthValues(s).map((h,i)=>{const [x,y]=pts[i];return (cx+(x-cx)*h[1]*0.94)+","+(cy+(y-cy)*h[1]*0.94);}).join(" ");
    return `<svg viewBox="0 0 ${size} ${size+34}" style="width:${size-14}px"><polygon points="${dp}" fill="${fs}" stroke="${fill}" stroke-width="2"/>${g}${sp}${lb}</svg>`;
  }
  function renderMockReport(s) {
    const m=s.metrics, rows=healthValues(s).map(([l,v])=>`<tr><td>${l}</td><td class="bar-cell"><div class="bar ${v>0.5?"":"warn"}"><i style="width:${Math.round(v*100)}%"></i></div></td><td class="num">${Math.round(v*100)}%</td></tr>`).join("");
    const dist=Object.entries(s.category_dist).map(([k,v])=>`${k} ${Math.round(v*100)}%`).join(" · ");
    const plan=s.plan.map(p=>`<li>${p}</li>`).join(""), res=s.resources.map(r=>`<li><b>${r.who}</b>：${r.what} <span style="color:#6b7280">(${r.why})</span></li>`).join("");
    const sheet=document.createElement("div"); sheet.className="report-sheet";
    sheet.innerHTML=`<div class="sheet-head"><h3>信息茧房检测报告</h3><div class="sheet-meta"><span>${s.label}</span><span>${new Date().toLocaleString("zh-CN")}</span></div></div>
      <h4><span class="sec-no">1</span>信息营养雷达图</h4><div class="radar-wrap">${radarSVG(s)}</div>
      <h4><span class="sec-no">2</span>数据画像</h4><table class="metrics">${rows}</table><p style="font-size:11.5px;color:#6b7280;margin-top:8px">品类：${dist}</p><p style="font-size:11.5px;color:#6b7280;margin-top:4px">判定：<b style="color:${s.verdict.tone==="good"?"#059669":"#d97706"}">${s.verdict.grade}</b>（${s.verdict.score}/100）</p>
      <h4><span class="sec-no">3</span>心理画像 <span style="font-size:9.5px;color:#a78bfa;border:1px solid #a78bfa55;border-radius:99em;padding:1px 7px;margin-left:4px">★核心</span></h4><div class="insight"><span class="tag">AI 推断</span>${s.psych}</div>
      <h4><span class="sec-no">4</span>破壁方案</h4><ul class="plan">${plan}</ul><p style="font-size:11px;color:#6b7280;margin:10px 0 4px">配套资源：</p><ul class="plan">${res}</ul>
      <div class="sheet-foot">MiniWorkBuddy · MOCK 演示数据</div>`;
    el.reportArea.innerHTML=""; el.reportArea.appendChild(sheet);
  }
  function downloadMockReport(s) {
    const style=`body{font-family:"PingFang SC","Microsoft YaHei",sans-serif;background:#f3f4f6;margin:0;padding:40px 16px}.sheet{max-width:680px;margin:0 auto;background:#fff;border-radius:12px;padding:36px 40px;box-shadow:0 10px 30px rgba(0,0,0,.08)}h3{margin:0 0 6px;font-size:22px}.meta{font-size:12.5px;color:#6b7280;margin-bottom:20px}h4{font-size:14.5px;margin:22px 0 10px;border-left:3px solid #059669;padding-left:8px}table{width:100%;border-collapse:collapse;font-size:13.5px}td{padding:5px 6px;border-bottom:1px solid #e5e7eb}.bar{height:8px;border-radius:99px;background:#e5e7eb;overflow:hidden}.bar>i{display:block;height:100%;border-radius:99px;background:#059669}.bar.warn>i{background:#d97706}.num{width:60px;text-align:right;font-weight:700}.insight{background:#0f172a;color:#e2e8f0;border-radius:10px;padding:14px 16px;font-size:14px;line-height:1.85}ul.plan{list-style:none;padding:0;margin:0}ul.plan li{padding:7px 0 7px 20px;border-bottom:1px solid #f1f5f9;font-size:14px;line-height:1.6;position:relative}ul.plan li:before{content:"";position:absolute;left:2px;top:13px;width:7px;height:7px;border-radius:50%;background:#059669}.tag{display:inline-block;background:#10b98122;color:#059669;font-size:10.5px;padding:1px 8px;border-radius:99em;margin-right:6px}`;
    const sheet = el.reportArea.querySelector(".report-sheet");
    const html=`<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><title>信息茧房检测报告</title><style>${style}</style></head><body><div class="sheet">${sheet ? sheet.innerHTML : ""}</div></body></html>`;
    const blob=new Blob([html],{type:"text/html;charset=utf-8"}),url=URL.createObjectURL(blob),a=document.createElement("a");
    a.href=url;a.download=`minibuddy-报告-${s.label.replace(".csv","")}.html`;a.click();setTimeout(()=>URL.revokeObjectURL(url),3000);
  }

  /* ================= 下载按钮 ================= */
  el.downloadBtn.addEventListener("click", () => {
    if (ONLINE && lastReportId) {
      const a = document.createElement("a");
      a.href = `${API}/api/artifact/${lastReportId}.html`;
      a.download = `minibuddy-报告-${lastReportId}.html`;
      a.click();
    } else {
      downloadMockReport(SAMPLES[currentSample || "cocoon"]);
    }
  });

  /* ================= 开始检测 ================= */
  el.startBtn.addEventListener("click", () => { if (ONLINE) runLive(); else runMock(); });

  /* ================= 输入框拖拽 + 发送 ================= */
  const inputGrip = document.querySelector(".input-grip");
  let gripDrag = null;
  inputGrip.addEventListener("pointerdown", (e) => {
    gripDrag = { startY: e.clientY, startH: el.identityInput.offsetHeight };
    inputGrip.classList.add("dragging"); document.body.classList.add("no-select");
    try { inputGrip.setPointerCapture(e.pointerId); } catch (err) {}
    e.preventDefault();
  });
  inputGrip.addEventListener("pointermove", (e) => {
    if (!gripDrag) return;
    el.identityInput.style.height = Math.max(58, Math.min(260, gripDrag.startH + gripDrag.startY - e.clientY)) + "px";
  });
  const endGrip = () => { if (!gripDrag) return; gripDrag = null; inputGrip.classList.remove("dragging"); document.body.classList.remove("no-select"); };
  inputGrip.addEventListener("pointerup", endGrip); inputGrip.addEventListener("pointercancel", endGrip);

  el.sendBtn.addEventListener("click", sendFree);
  el.identityInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendFree(); }
  });

  const TEXT_EXTS = ["txt","md","markdown","csv","json","html","htm","xml","py","js","ts","java","c","cpp","h","hpp","css","scss","sql","log","yml","yaml","svg","go","rs","rb","php","sh","bat","ini","toml","vue","jsx","tsx","r","scala","kt","swift","dart","lua","pl","pm","tex","bib","env","gitignore","dockerfile","makefile"];
  function handleFiles(files) {
    for (const f of files) {
      if (f.size > 512 * 1024) { alert(`${f.name} 太大了（>512KB），请选小一点的文件`); continue; }
      const ext = (f.name.split(".").pop() || "").toLowerCase();
      const isText = TEXT_EXTS.includes(ext) || f.type.startsWith("text/") || f.type === "application/json";
      const reader = new FileReader();
      reader.onload = (e) => {
        pendingFiles.push({ filename: f.name, content: e.target.result, isText });
        renderFileList();
      };
      if (isText) reader.readAsText(f);
      else reader.readAsDataURL(f);
    }
  }
  function renderFileList() {
    el.fileList.innerHTML = "";
    pendingFiles.forEach((f, i) => {
      const tag = document.createElement("span");
      tag.className = "file-tag";
      tag.innerHTML = `📎 ${f.filename} <span class="remove" data-i="${i}">✕</span>`;
      el.fileList.appendChild(tag);
    });
    el.fileList.querySelectorAll(".remove").forEach((r) => {
      r.addEventListener("click", () => { pendingFiles.splice(+r.dataset.i, 1); renderFileList(); });
    });
  }
  el.uploadBtn.addEventListener("click", () => el.fileInput.click());
  el.fileInput.addEventListener("change", () => { handleFiles(el.fileInput.files); el.fileInput.value = ""; });
  el.dropZone.addEventListener("dragover", (e) => { e.preventDefault(); el.dropZone.classList.add("dragover"); });
  el.dropZone.addEventListener("dragleave", () => el.dropZone.classList.remove("dragover"));
  el.dropZone.addEventListener("drop", (e) => {
    e.preventDefault(); el.dropZone.classList.remove("dragover");
    if (e.dataTransfer.files.length) handleFiles(e.dataTransfer.files);
  });

  function sendFree() {
    const text = el.identityInput.value.trim();
    if (!text) return;
    el.identityInput.value = "";
    pushMsg("user", text);
    const p = pushMsg("agent", "思考中", true);
    if (ONLINE) {
      chatHistory.push({ role: "user", content: text });
      const attachments = pendingFiles.map((f) => ({ filename: f.filename, content: f.isText ? f.content : "[二进制文件]", isText: f.isText }));
      pendingFiles = []; renderFileList();
      fetch(API + "/api/chat", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: text, report_id: lastReportId || "", history: chatHistory,
          page_state: { sample: currentSample || "cocoon", analyzed: analyzed, identity: el.identityInput.placeholder },
          attachments,
        }),
      })
        .then((r) => r.json())
        .then(async (d) => {
          p.classList.remove("typing");
          let data = d;
          let reply = d.reply || "（无回复）";
          p.textContent = reply;

          // 危险操作：AI 要覆盖已有文件时，先问用户
          if (d.need_confirm) {
            const ok = await askConfirm(d.need_confirm.message,
              { title: "覆盖文件确认", yes: "覆盖", no: "保留原文件" });
            try {
              const r2 = await fetch(API + "/api/chat/confirm", {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ id: d.need_confirm.id, allow: ok }),
              });
              data = await r2.json();
              reply = data.reply || (ok ? "已覆盖。" : "已取消。");
            } catch (e) {
              reply = "确认请求发送失败：" + e;
            }
            p.textContent = reply;
          }

          if (data.files && data.files.length > 0) {
            const fd = document.createElement("div");
            fd.style.cssText = "margin-top:8px;display:flex;flex-wrap:wrap;gap:8px";
            for (const f of data.files) {
              const a = document.createElement("a");
              a.href = (ONLINE ? API : "") + f.url + "?download=1";
              a.textContent = "📄 " + f.filename;
              a.setAttribute("download", f.filename);
              a.style.cssText = "display:inline-block;padding:4px 12px;background:#e8f4f8;border-radius:6px;color:#1a73e8;text-decoration:none;font-size:13px;cursor:pointer";
              fd.appendChild(a);
            }
            p.appendChild(fd);
            const last = data.files[data.files.length - 1];
            el.reportArea.innerHTML = `<iframe class="report-iframe" src="${ONLINE ? API : ""}/api/artifact/${last.filename}"></iframe>`;
          }
          chatHistory.push({ role: "assistant", content: reply });
          el.chatLog.scrollTop = el.chatLog.scrollHeight;
        })
        .catch(() => {
          p.classList.remove("typing");
          p.textContent = agentReply(text);
          el.chatLog.scrollTop = el.chatLog.scrollHeight;
        });
    } else {
      setTimeout(() => {
        p.classList.remove("typing");
        p.textContent = agentReply(text);
        el.chatLog.scrollTop = el.chatLog.scrollHeight;
      }, 600 + Math.random() * 800);
    }
  }

  function pct(v) { return Math.round(v * 100) + "%"; }
  function agentReply(raw) {
    const s = SAMPLES[currentSample || "cocoon"], m = s.metrics, t = raw.trim();
    const has = (...res) => res.some((r) => r.test(t));
    let reply = "";
    if (has(/指标|雷达|六维|得分/)) {
      const dims = healthValues(s).sort((a, b) => a[1] - b[1]);
      reply = `六维里「${dims[0][0]}」(${pct(dims[0][1])}) 是最短板，最强是「${dims[5][0]}」(${pct(dims[5][1])})。判定「${s.verdict.grade}」。`;
    } else if (has(/方案|破壁|怎么改|行动/)) {
      reply = `报告给了 ${s.plan.length} 条动作，性价比最高：「${s.plan[0]}」`;
    } else if (has(/心理|画像|本质/)) {
      reply = s.verdict.tone === "good" ? "你的观看是主动选择，收藏与学习互相印证，属健康循环。" : "你处在「收藏安慰」回路——收藏替代了真实学习，越收藏越焦虑。";
    } else if (has(/数据|样本|分布/)) {
      reply = `本次 ${s.label}，${s.records} 条。品类：${Object.entries(s.category_dist).map(d => d[0] + " " + pct(d[1])).join("、")}。`;
    } else {
      reply = `关于「${t.slice(0, 18)}」，建议从短板入手：${s.plan[0]}`;
    }
    const prev = (has(/刚刚|上面|之前/) && talkMemory.lastTopic) ? `\n（接上次「${talkMemory.lastTopic}」）` : "";
    talkMemory.lastTopic = t.slice(0, 14); talkMemory.lastReply = reply.slice(0, 36);
    return reply + prev;
  }
})();