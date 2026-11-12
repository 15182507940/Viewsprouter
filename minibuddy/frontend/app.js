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
      metrics: { entropy: 0.52, diversity: 0.30, repeat_rate: 0.83, night_ratio: 0.59, save_rate: 0.86 },
      category_dist: { "娱乐": 0.83, "游戏": 0.11, "科技": 0.07 },
      psych: "你的信息摄入正在进入「舒适区坍缩」状态。83% 的观看集中在娱乐类，深夜占比 59%。收藏率高达 86%——收藏带来的「我在进步」即时奖励替代了真实学习，形成「收藏越多→焦虑越重→收藏更多」的闭环。你不是懒，是算法和大脑的奖励机制合谋了。",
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
      verdict: { score: 30, grade: "信息亚健康", tone: "warn" },
    },
    balanced: {
      label: "demo_balanced.csv", records: 180,
      userNote: "均衡型 · 6 品类均衡 · 时段分散",
      metrics: { entropy: 0.98, diversity: 0.82, repeat_rate: 0.13, night_ratio: 0.16, save_rate: 0.15 },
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
      verdict: { score: 83, grade: "信息均衡", tone: "good" },
    },
  };

  const $ = (id) => document.getElementById(id);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  const el = {
    chatLog: $("chatLog"), identityInput: $("identityInput"), startBtn: $("startBtn"),
    timeline: $("timeline"), timelineEmpty: $("timelineEmpty"), stepCount: $("stepCount"),
    sendBtn: $("sendBtn"), reportArea: $("reportArea"), downloadBtn: $("downloadBtn"),
    statusText: $("statusText"), statusDot: document.querySelector(".status-dot"),
    modeBadge: $("modeBadge"), startHint: $("startHint"), intakeHint: $("intakeHint"),
    reportCol: $("reportCol"), quickReplies: $("quickReplies"), skipIntake: $("skipIntake"),
    importBtn: $("importBtn"), importInput: $("importInput"), tmplLink: $("tmplLink"),
    fileInput: $("fileInput"), uploadBtn: $("uploadBtn"), fileList: $("fileList"), dropZone: $("dropZone"),
    cprog: $("cprog"), cprogTitle: $("cprogTitle"), cprogPct: $("cprogPct"),
    cprogFill: $("cprogFill"), cprogDetail: $("cprogDetail"),
  };
  let pendingFiles = [];

  if (ONLINE) {
    el.modeBadge.textContent = "LIVE · 后端连接";
    fetch(API + "/api/task", { method: "OPTIONS" }).catch(() => {});
  } else {
    el.modeBadge.textContent = "MOCK · 纯前端";
  }

  /* ================= 阶段控制 =================
     intake  → 对话为主，边聊边了解用户
     running → 执行过程为主，对话缩小
     done    → 报告登场，流程收窄，对话保留
     分栏宽度全部交给 CSS（.app[data-phase]），不再用拖拽改内联样式。
  */
  const appEl = document.querySelector(".app");
  function setPhase(p) {
    if (!appEl) return;
    appEl.setAttribute("data-phase", p);
  }

  /* ================= 拖动调整各框边界 =================
     side / report：左右拖（改 flex-basis）
     timeline：上下拖（改执行过程高度）
     双击任一拖动条复位
  */
  (function initSplitters() {
    const colEl = document.querySelector(".columns");
    const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
    document.querySelectorAll(".gutter, .hsplit").forEach((g) => {
      let drag = null;
      g.addEventListener("pointerdown", (e) => {
        if (!colEl || colEl.clientWidth < 821) return;
        const sideEl = document.querySelector(".side-col");
        const repEl = document.querySelector(".report-col");
        const tlEl = document.querySelector(".timeline-pane");
        drag = {
          edge: g.dataset.edge, x: e.clientX, y: e.clientY,
          side: sideEl.getBoundingClientRect().width,
          report: repEl.getBoundingClientRect().width,
          timeline: tlEl.getBoundingClientRect().height,
          total: colEl.clientWidth,
        };
        g.classList.add("dragging");
        document.body.classList.add("no-select");
        try { g.setPointerCapture(e.pointerId); } catch (err) {}
        e.preventDefault();
      });
      g.addEventListener("pointermove", (e) => {
        if (!drag) return;
        if (drag.edge === "side") {
          const hi = Math.max(240, Math.min(480, drag.total - 480));
          const w = clamp(drag.side + (e.clientX - drag.x), 210, hi);
          appEl.style.setProperty("--side-w", Math.round(w) + "px");
        } else if (drag.edge === "report") {
          const hi = Math.max(320, drag.total - 560);
          const w = clamp(drag.report - (e.clientX - drag.x), 300, hi);
          appEl.style.setProperty("--report-w", Math.round(w) + "px");
        } else {
          const centerH = document.querySelector(".center-col").getBoundingClientRect().height;
          const h = clamp(drag.timeline + (e.clientY - drag.y), 90, Math.max(120, centerH - 170));
          appEl.style.setProperty("--timeline-h", Math.round(h) + "px");
        }
      });
      const end = () => {
        if (!drag) return;
        drag = null;
        g.classList.remove("dragging");
        document.body.classList.remove("no-select");
      };
      g.addEventListener("pointerup", end);
      g.addEventListener("pointercancel", end);
      // 双击复位到该阶段的默认比例
      g.addEventListener("dblclick", () => {
        if (g.dataset.edge === "side") appEl.style.removeProperty("--side-w");
        else if (g.dataset.edge === "report") appEl.style.removeProperty("--report-w");
        else appEl.style.removeProperty("--timeline-h");
      });
    });
  })();

  let currentSample = "";
  let running = false, analyzed = false, dataReady = false;
  let intakeAnswers = [];      // 检测前对话里用户说的现状/目标
  let intakeBusy = false;
  let skippedIntake = false;   // 用户点了「跳过对话」
  const intakeHistory = [];    // 检测前对话（作为上下文给模型）

  /* 开始检测的门槛：数据源就绪 + 至少说了一轮（或主动跳过对话） */
  function updateStartState() {
    const spoke = intakeAnswers.length >= 1 || skippedIntake;
    const ready = dataReady && spoke && !running;
    el.startBtn.disabled = !ready;
    if (el.skipIntake) el.skipIntake.hidden = spoke || running;
    if (!el.startHint) return;
    if (running) el.startHint.textContent = "检测进行中…";
    else if (!dataReady) el.startHint.textContent = spoke
      ? "选一个数据来源就能开始"
      : "先聊聊你的情况，再选数据来源";
    else if (!spoke) el.startHint.textContent = "说一句就好，或者直接跳过";
    else el.startHint.textContent = intakeAnswers.length >= 2 ? "可以开始了" : "可以开始了，也可以再补一句目标";
  }
  const talkMemory = { lastTopic: "", lastReply: "" };
  let lastReportId = null;

  let chatHistory = [];

  const biliBtn = $("biliBtn"), douyinBtn = $("douyinBtn"), installExtBtn = $("installExtBtn");
  const sampleBtn = $("sampleBtn");

  const SAMPLE_INFO = {
    cocoon: "茧房型 · 180 条 · 娱乐游戏占 83% · 深夜 59%",
    balanced: "均衡型 · 180 条 · 6 分区均衡 · 收藏克制",
  };

  /* 离线演示入口：不联网、不登录，直接用仓库里的样例 CSV 跑完整链路 */
  if (sampleBtn) {
    sampleBtn.addEventListener("click", () => {
      if (!checkPrivacy()) return;
      const cocoon = window.confirm(
        "用内置样例数据演示（不联网、不需要登录B站）：\n\n" +
        "「确定」= 茧房型（娱乐集中 + 深夜刷 + 收藏失控）\n" +
        "「取消」= 均衡型（多分区 + 时段分散 + 收藏克制）"
      );
      currentSample = cocoon ? "cocoon" : "balanced";
      dataReady = true;
      analyzed = false;
      updateStartState();
      el.statusText.textContent = "样例数据已载入";
      sampleBtn.classList.add("active");
      biliBtn.classList.remove("active");
      douyinBtn.classList.remove("active");
      pushMsg("agent",
        `已载入内置样例：${SAMPLE_INFO[currentSample]}。\n` +
        `数据来自仓库 samples/ 目录，用于离线演示和现场兜底。` +
        (intakeAnswers.length >= 2 ? "可以直接点「开始检测」了。" : "先在对话里说说你的情况，聊完就能开始。"));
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

  /* ---------- 采集时间范围选择弹窗（B站 / 抖音共用） ---------- */
  const biliMask = $("biliMask"), biliRangeGrid = $("biliRangeGrid");
  const biliGoPlugin = $("biliGoPlugin"), biliGoCookie = $("biliGoCookie"), biliCancel = $("biliCancel");
  const biliGoDy = $("biliGoDy");
  let biliDays = 30;        // 弹窗里当前选中的范围
  let rangeSource = "bili"; // 当前弹窗为谁服务："bili" | "dy"

  function biliDaysLabel() {
    return biliDays > 0 ? "最近 " + biliDays + " 天" : "全部历史";
  }
  function openRangeModal(source) {
    rangeSource = source;
    const isDy = source === "dy";
    $("biliTitle").textContent = isDy ? "采集抖音观看记录" : "采集 B站观看记录";
    $("biliLead").innerHTML = isDy
      ? "先选择要采集<b>多长时间内</b>的记录——浏览按观看时间、点赞按视频发布时间（抖音不提供点赞时间）。范围越小越快。"
      : "先选择要采集<b>多长时间内</b>的记录——范围越小采集越快，历史很多时建议选近 30 天。";
    biliGoPlugin.hidden = isDy;
    biliGoCookie.hidden = isDy;
    biliGoDy.hidden = !isDy;
    biliMask.hidden = false;
    // 每次打开都回到推荐档位，避免上次的选择被忽略
    biliDays = 30;
    biliRangeGrid.querySelectorAll(".range-card").forEach(c =>
      c.classList.toggle("active", c.dataset.days === "30"));
  }
  function closeBiliModal() { biliMask.hidden = true; }

  biliRangeGrid.addEventListener("click", (e) => {
    const card = e.target.closest(".range-card");
    if (!card) return;
    biliDays = parseInt(card.dataset.days, 10) || 0;
    biliRangeGrid.querySelectorAll(".range-card").forEach(c => c.classList.remove("active"));
    card.classList.add("active");
  });
  biliCancel.addEventListener("click", closeBiliModal);
  biliMask.addEventListener("click", (e) => { if (e.target === biliMask) closeBiliModal(); });

  biliGoPlugin.addEventListener("click", async () => {
    closeBiliModal();
    $("biliRangeHint").textContent = "采集" + biliDaysLabel();
    // 先记下「当前入库序号」，再开页面；数据一到手序号就变，前端据此立刻切回来
    let baseSeq = null;
    try { baseSeq = (await fetch(API + "/api/activity", { cache: "no-store" }).then((r) => r.json())).seq; }
    catch (e) { /* 后端不可达就让插件自己跳回 */ }
    const win = window.open("https://www.bilibili.com/?minibuddy=auto&days=" + biliDays, "_blank");
    // 插件每翻一页会把「第几页 / 已采多少条」推给后端，进度条就能真走起来
    biliProgressStop = startProgress(null);
    setTimeout(() => {
      if (CP.polling && CP.last <= 0) {
        cprogWait("正在 B站 采集",
          "插件还没上报进度（旧版插件就是这样），数据采完会自动跳回来…");
      }
    }, 6000);
    watchBiliReturn(win, baseSeq);
    // 别让人干看着 B站页面：3 秒后把你切回本页，采集在那个后台标签页继续跑
    setTimeout(() => { returnToApp(); }, 3000);
    pushMsg("agent",
      "已打开 B站开始采集「" + biliDaysLabel() + "」的记录。\n" +
      "记录少时几秒，上千条要几分钟——**采集在后台继续，我先把页面切回本页**，采完会自动把数据交进来。\n\n" +
      "如果一直没动静，依次检查：\n" +
      "1️⃣ 是否已登录 B站（未登录读不到历史）\n" +
      "2️⃣ 插件是否装了 2.6 版（点「🔧 安装B站采集插件」重装）\n" +
      "3️⃣ 关掉旧的 B站标签页，重新点本按钮");
  });

  /* ---------- 大号进度条（画在「执行过程」框里） ----------
     采集时由后端 /api/collect/progress 给真实百分比（连接→登录→逐页拉取→整理→入库），
     这里每 0.7s 轮询一次推进；检测阶段由 SSE 的步骤数推进。
     对话里只留一行文字，不再把进度条塞进气泡。 */
  const CP = { last: -1, hideTimer: null, polling: false, phaseSwitched: false };

  const CP_STAGE = {
    connect: "正在连接浏览器",
    identity: "正在确认登录状态",
    bili_history: "正在读取B站观看历史",
    bili_fav: "正在读取B站收藏夹",
    convert: "正在整理与去重",
    ingest: "正在写入数据",
  };

  /* 采集发生在「还在地盘页」的阶段，那时执行过程框是收起来的（intake 阶段 display:none），
     大进度条会看不见。所以一开采集就把它展开；采完没在检测的话再收回去。 */
  function cprogRestorePhase() {
    if (!CP.phaseSwitched) return;
    CP.phaseSwitched = false;
    if (running) return;
    setPhase(analyzed ? "done" : "intake");
  }

  function cprogShow(title, detail) {
    if (!el.cprog) return;
    clearTimeout(CP.hideTimer);
    el.cprog.hidden = false;
    el.cprog.classList.remove("is-done", "is-error", "is-wait");
    if (title) el.cprogTitle.textContent = title;
    CP.last = -1;
    el.cprogFill.style.width = "0%";
    el.cprogPct.innerHTML = "0<i>%</i>";
    el.cprogDetail.textContent = detail || "准备中…";
    if (appEl && appEl.getAttribute("data-phase") === "intake") {
      setPhase("running");
      CP.phaseSwitched = true;
    }
  }

  function cprogSet(pct, detail, title) {
    if (!el.cprog || el.cprog.hidden) return;
    el.cprog.classList.remove("is-wait");
    if (title) el.cprogTitle.textContent = title;
    if (typeof pct === "number" && isFinite(pct)) {
      const n = Math.max(0, Math.min(100, Math.round(pct)));
      if (n > CP.last) CP.last = n;          // 只进不退，避免接口抖动时来回跳
      el.cprogFill.style.width = CP.last + "%";
      el.cprogPct.innerHTML = CP.last + "<i>%</i>";
    }
    if (detail) el.cprogDetail.textContent = detail;
  }

  /* 不知道总时长时（例：等用户在自己浏览器里操作）：跑马灯条纹，别假装有百分比 */
  function cprogWait(title, detail) {
    if (!el.cprog) return;
    clearTimeout(CP.hideTimer);
    el.cprog.hidden = false;
    el.cprog.classList.remove("is-done", "is-error");
    el.cprog.classList.add("is-wait");
    if (title) el.cprogTitle.textContent = title;
    el.cprogPct.innerHTML = "…";
    if (detail) el.cprogDetail.textContent = detail;
    if (appEl && appEl.getAttribute("data-phase") === "intake") {
      setPhase("running");
      CP.phaseSwitched = true;
    }
  }

  function cprogDone(title, detail) {
    if (!el.cprog) return;
    el.cprog.hidden = false;
    el.cprog.classList.remove("is-wait", "is-error");
    el.cprog.classList.add("is-done");
    if (title) el.cprogTitle.textContent = title;
    CP.last = 100;
    el.cprogFill.style.width = "100%";
    el.cprogPct.innerHTML = "100<i>%</i>";
    if (detail) el.cprogDetail.textContent = detail;
    clearTimeout(CP.hideTimer);
    CP.hideTimer = setTimeout(() => {
      el.cprog.hidden = true;
      cprogRestorePhase();
    }, 3200);
  }

  function cprogError(title, detail) {
    if (!el.cprog) return;
    el.cprog.hidden = false;
    el.cprog.classList.remove("is-wait", "is-done");
    el.cprog.classList.add("is-error");
    if (title) el.cprogTitle.textContent = title;
    el.cprogPct.innerHTML = "!";
    el.cprogDetail.textContent = detail || "出错了";
    clearTimeout(CP.hideTimer);
    CP.hideTimer = setTimeout(() => {
      el.cprog.hidden = true;
      cprogRestorePhase();
    }, 6000);
  }

  function startProgress(p) {
    if (p) p.classList.remove("typing");
    cprogShow("正在采集", "正在连接浏览器…");
    CP.polling = true;
    let stopped = false;
    const timer = setInterval(async () => {
      if (stopped) return;
      try {
        const d = await fetch(API + "/api/collect/progress", { cache: "no-store" }).then((r) => r.json());
        if (stopped) return;
        if (d.stage === "done") { cprogDone("采集完成", d.detail || ""); return; }
        if (d.stage === "error") { cprogError("采集没成功", d.detail || ""); return; }
        const pct = Math.max(0, Math.min(100, d.pct || 0));
        const title = CP_STAGE[d.stage] || "正在采集";
        // 后面还有「整理入库」两段，别让界面停在 100% 等着
        cprogSet(Math.min(96, pct), d.detail || "", title);
      } catch (e) { /* 轮询失败不打扰采集 */ }
    }, 700);
    return function stopProgress() {
      stopped = true; CP.polling = false;
      clearInterval(timer);
      if (!el.cprog || el.cprog.hidden) return;
      const finished = el.cprog.classList.contains("is-done") || el.cprog.classList.contains("is-error");
      if (!finished) {
        clearTimeout(CP.hideTimer);
        CP.hideTimer = setTimeout(() => {
          el.cprog.hidden = true;
          cprogRestorePhase();
        }, 1500);
      }
    };
  }

  /* ---------- 采完立刻把浏览器还回本页 ----------
     抖音会在你浏览器里另开标签页、B站插件在它自己的标签页里采集。
     跳到那边没问题，但不能把人扔在那儿：活干完（或干不成）马上切回来。 */
  let returningAt = 0;
  async function returnToApp(retry) {
    const now = Date.now();
    if (now - returningAt < 800) return false;    // 防抖：连着调也只跳一次
    returningAt = now;
    try { window.focus(); } catch (e) {}
    if (!ONLINE) return false;
    try {
      const d = await fetch(API + "/api/focus", { method: "POST", cache: "no-store" }).then((r) => r.json());
      if (d && d.ok) return true;
    } catch (e) { /* 下面还有一次兜底 */ }
    // 后端切不回来（浏览器没开调试授权）时，隔一下再用 window.focus 试一次
    if (retry !== false) {
      setTimeout(() => { try { window.focus(); } catch (e) {} }, 500);
    }
    return false;
  }

  /* B站插件那条路：数据是从另一个标签页 POST 给后端的，本页看不到那个请求，
     所以盯住 /api/activity 的序号——序号一变就说明数据到了，立刻切回本页。 */
  let biliWatch = null;
  let biliProgressStop = null;   // B站采集的进度轮询句柄
  function watchBiliReturn(win, baseSeq) {
    if (!ONLINE) return;
    if (biliWatch) { clearInterval(biliWatch); biliWatch = null; }
    let base = (typeof baseSeq === "number") ? baseSeq : null;
    let ticks = 0;
    let biliLateHint = false;      // 「12 秒还没数据」的诊断只提示一次
    // B站历史上千条时要翻几分钟。等待窗口给足 6 分钟，
    // 而且**超时绝不关标签页**——关掉等于把正在跑的采集直接掐死。
    const LIMIT = 240;                       // 240 拍 × 1.5s ≈ 6 分钟
    cprogWait("正在 B站采集", "已打开 B站页面；记录多时要几分钟，采完会自动切回本页…");
    const timer = setInterval(async () => {
      ticks++;
      if (ticks > LIMIT) {
        clearInterval(timer); biliWatch = null;
        if (biliProgressStop) { biliProgressStop(); biliProgressStop = null; }
        // 超时只把你切回本页，标签页留着（可能还在采），别中途掐断
        cprogError("B站采集还没回来", "已等 6 分钟，B站标签页保留着，采完数据仍会进库");
        pushMsg("agent",
          "等了 6 分钟还没收到 B站数据。\n\n" +
          "**那个 B站标签页我没有关**——如果插件还在采，采完数据照样会进库（到时重新点「开始检测」即可）。\n" +
          "如果它明显没动静，看这几项：\n" +
          "1️⃣ B站是否登录（未登录读不到历史）\n" +
          "2️⃣ 插件是否装了 2.6 版（点「🔧 安装B站采集插件」重装）\n" +
          "3️⃣ 点插件图标看它的日志，有没有「风控 -352 / -799」\n\n" +
          "不想折腾就用「用 Cookie 方式」，粘一次 SESSDATA，全程不离开本站。");
        returnToApp();
        return;
      }
      // 12 秒还没收到任何东西 → 大概率不是"慢"，而是插件根本没在那个页面里跑。
      // 最常见：B站开在了没装插件的浏览器里（Edge 和 Chrome 的插件互不通用）。
      if (ticks === 8 && biliLateHint === false) {
        biliLateHint = true;
        pushMsg("agent",
          "B站页面已经打开了，但 12 秒过去还没有任何数据进来。\n\n" +
          "先确认一件事：**那个 B站标签页开在哪个浏览器里？**\n" +
          "Edge 和 Chrome 的扩展是各自独立的——插件装在 Chrome，而系统默认浏览器是 Edge 的话，" +
          "跳过去的页面里就没有插件，表现就是「完全没反应」。\n\n" +
          "请在那个 B站页面里点一下浏览器右上角的插件图标：\n" +
          "· 点不出来 → 这个浏览器没装插件（换浏览器，或按「🔧 安装B站采集插件」装到默认浏览器）\n" +
          "· 点得出来 → 看它的日志，有没有「风控 -352 / -799」或「未登录」\n\n" +
          "我先继续等 6 分钟，数据一到照样会进来。");
      }
      // 之后每 30 秒报一次"还在采"，避免用户以为卡死
      if (ticks > 13 && ticks % 20 === 0) {
        cprogWait("正在 B站采集", `已等 ${Math.round(ticks * 1.5)} 秒，仍在采集（记录多时会慢）…`);
      }
      let d = null;
      try { d = await fetch(API + "/api/activity", { cache: "no-store" }).then((r) => r.json()); }
      catch (e) { return; }
      if (!d) return;
      if (base === null) { base = d.seq; return; }   // 第一拍先对齐基线
      if (d.seq === base) return;
      clearInterval(timer); biliWatch = null;
      if (biliProgressStop) { biliProgressStop(); biliProgressStop = null; }
      cprogDone("B站采集完成", (d.count ? d.count + " 条记录已收到" : "数据已收到") + "，已切回本页");
      // 数据已入库 → 这次是真的可以检测了，别让按钮还是灰的
      currentSample = "bilibili"; dataReady = true; analyzed = false;
      biliBtn.classList.add("active");
      el.statusText.textContent = "数据就绪";
      updateStartState();
      pushMsg("agent", "B站数据已经采到了" + (d.count ? `（${d.count} 条）` : "") +
        "，已切回本页，「开始检测」可以点了。");
      try { if (win && !win.closed) win.close(); } catch (e) {}
      returnToApp();
    }, 1500);
    biliWatch = timer;
  }

  biliGoCookie.addEventListener("click", async () => {
    closeBiliModal();
    $("biliRangeHint").textContent = "采集" + biliDaysLabel();
    const days = biliDays;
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
      "采集范围：" + (days > 0 ? "最近 " + days + " 天" : "全部历史") + "\n\n" +
      "粘贴 SESSDATA 值 或 完整 Cookie 均可：",
      ""
    );
    if (!sessdata) return;
    pushMsg("user", "获取B站数据（Cookie方式）");
    const p = pushMsg("agent", "正在获取你的 B站数据...", true);
    const stopProg = startProgress(p);
    try {
      const r = await fetch(API + "/api/bilibili-cookie", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sessdata, days }),
      });
      if (!r.ok) { p.classList.remove("typing"); p.textContent = "后端错误(" + r.status + ")，请确认已重启 run.bat"; return; }
      const ct = r.headers.get("Content-Type") || "";
      if (!ct.includes("json")) { p.classList.remove("typing"); p.textContent = "后端返回异常，请确认已安装依赖(pip install requests)并重启 run.bat"; return; }
      const d = await r.json();
      p.classList.remove("typing");
      if (d.ok) {
        p.textContent = `获取成功！${d.username || ""}${d.history_count} 条浏览 + ${d.fav_count} 条收藏` +
          (d.span ? `，时间跨度 ${d.span}` : "") +
          (d.truncated ? `\n\n⚠️ 已经翻到接口能给的最深处，更早的记录 B站不再返回。` : "") +
          `\n\n数据仅用于本地分析，检测完自动删除。现在点「开始检测」🎉`;
        dataReady = true; updateStartState();
        el.statusText.textContent = "数据就绪";
        cprogDone("B站数据就绪", `${d.history_count} 条浏览 + ${d.fav_count} 条收藏，可以开始检测了`);
      } else {
        p.textContent = `获取失败：${d.error}`;
        cprogError("B站采集没成功", String(d.error || "").slice(0, 90));
      }
    } catch (e) {
      p.classList.remove("typing");
      p.textContent = `请求失败：${e}`;
      cprogError("B站采集没成功", String(e).slice(0, 90));
    } finally {
      stopProg();
    }
    el.chatLog.scrollTop = el.chatLog.scrollHeight;
  });

  biliBtn.addEventListener("click", () => {
    if (!checkPrivacy()) return;
    currentSample = "bilibili";
    biliBtn.classList.add("active"); douyinBtn.classList.remove("active");
    openRangeModal("bili");
  });
  /* ---------- 抖音扫码采集（浏览器插件协作） ---------- */
  const dyMask = $("dyMask"), dyQr = $("dyQr"), dyQrPh = $("dyQrPh");
  const dyTitle = $("dyTitle"), dySteps = $("dySteps");
  const dyCancel = $("dyCancel"), dyFallback = $("dyFallback");
  const dyAltToggle = $("dyAltToggle"), dyAltBody = $("dyAltBody");
  const dyCopy = $("dyCopy"), dyCopyNote = $("dyCopyNote");
  let dyTimer = null, dyDone = false, dySecs = 0, dyAltOpened = false;

  const DY_TEXT = {
    idle: ["等待开始", ""],
    waiting_qr: ["正在打开抖音…", "① 已打开抖音标签页   ② 等它把二维码传回来"],
    qr_ready: ["请用抖音 App 扫码", "① 已打开抖音   ② 扫码登录   ③ 自动采集"],
    waiting_scan: ["请用抖音 App 扫码登录", "① 已打开抖音   ② 扫码登录   ③ 自动采集"],
    collecting: ["登录成功，正在采集…", "① 已扫码   ② 采集中   ③ 自动导入"],
    importing: ["正在解析并写入…", "① 已扫码   ② 已采集   ③ 写入数据源"],
    ready: ["采集完成", "① 已扫码   ② 已采集   ③ 已就绪"],
    error: ["采集没成功", ""],
  };

  function dyRender(s) {
    const t = DY_TEXT[s.state] || ["处理中…", ""];
    dyTitle.textContent = t[0];
    dySteps.textContent = s.message || t[1];
    if (s.qr && dyQr.getAttribute("src") !== s.qr) {
      dyQr.src = s.qr;
      dyQr.hidden = false;
      dyQrPh.hidden = true;
    }
    if (s.state === "error") {
      dyQr.hidden = true;
      dyQrPh.hidden = false;
      dyQrPh.textContent = s.error || s.message || "未知错误";
      dyFallback.hidden = false;
    }
    // 迟迟等不到二维码：多半是没装采集助手
    if (s.state === "waiting_qr" && dySecs > 22 && dyQr.hidden) {
      dyQrPh.textContent =
        "没有收到抖音的二维码。\n\n" +
        "通常是浏览器里还没装「MiniWorkBuddy 数据采集助手」：\n" +
        "点左栏「安装浏览器插件」→ 解压 → 扩展页加载已解压的文件夹 → 刷新抖音页重试。\n\n" +
        "已经装了就关掉抖音标签页，重新点一次「抖音」。";
      dyFallback.hidden = false;
    }
  }

  function dyClose() {
    if (dyTimer) { clearInterval(dyTimer); dyTimer = null; }
    dyMask.hidden = true;
  }

  async function dyPoll() {
    dySecs += 1.5;
    try {
      const r = await fetch(API + "/api/douyin/login/status");
      const s = await r.json();
      dyRender(s);

      // 10 秒还没二维码 → 插件大概率没装，直接把备用路径摊开
      if (dySecs >= 10 && !s.qr && !dyAltOpened && s.state !== "ready" && s.state !== "error") {
        dyAltOpened = true;
        if (dyAltBody) dyAltBody.hidden = false;
        if (dyAltToggle) dyAltToggle.textContent = "收起";
        if (dyQrPh && !dyQrPh.hidden) {
          dyQrPh.textContent = "还没收到二维码";
        }
        if (dySteps) {
          dySteps.textContent = "插件可能没装或没生效 —— 用下面那条路，不用装任何东西";
        }
      }

      if (s.state === "ready" && !dyDone) {
        dyDone = true;
        if (dyTimer) { clearInterval(dyTimer); dyTimer = null; }
        setTimeout(dyClose, 700);
        applyImported(s.stats || {}, "抖音扫码采集");
      } else if (s.state === "error" && dyTimer) {
        clearInterval(dyTimer);
        dyTimer = null;
      } else if (s.state === "idle" && dyTimer) {
        clearInterval(dyTimer);
        dyTimer = null;
      }
    } catch (e) {
      if (dyTimer) { clearInterval(dyTimer); dyTimer = null; }
      dyRender({ state: "error", error: "无法连接本地服务：" + e });
    }
  }

  /* 主路径：优先连用户自己已登录的浏览器（它有你真实的登录态，抖音不当它是机器人）。
     连不上才退回弹窗里的授权指引 / 粘贴脚本 / 导入文件。 */
  let dyBusy = false;   // 采集进行中，避免连点造成两条采集抢同一条调试连接

  async function douyinStart(days) {
    if (!checkPrivacy()) return;
    if (dyBusy) {
      pushMsg("agent", "上一次采集还在跑，等它结束就好（通常十几秒）。");
      return;
    }
    dyDone = false;
    dySecs = 0;
    dyAltOpened = false;

    let live = null;
    try {
      live = await fetch(API + "/api/douyin/live/status").then((r) => r.json());
    } catch (e) { /* 本地服务异常 → 走兜底弹窗 */ }

    if (live && live.ready) {
      const label = live.ready_label || "浏览器";
      const rangeTxt = days > 0 ? "「最近 " + days + " 天」" : "「全部历史」";
      const p = pushMsg("agent", `正在连接你的 ${label}，读取抖音数据（范围：${rangeTxt}）…\n（抖音标签页一跑起来就会自动切回本页，剩下的读取在后台继续，不用盯着它）`, true);
      let decided = false;
      dyBusy = true;
      const stopProg = startProgress(p);
      try {
        const r = await fetch(API + "/api/douyin/live/collect", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ browser: live.ready_id || "", days }),
        });
        const d = await r.json();
        p.classList.remove("typing");
        if (d.ok) {
          // 把三类来源各自采到多少条摆出来：用户才能确认「时间范围真的生效了」
          const c = d.counts || {};
          const bits = [];
          if (c.history) bits.push(`浏览 ${c.history}`);
          bits.push(c.liked ? `点赞 ${c.liked}` : "点赞 0");
          if (d.favorite_unsupported) {
            bits.push("收藏：接口失效");
          } else {
            bits.push(c.favorite ? `收藏 ${c.favorite}` : "收藏 0");
          }
          const stop = (d.stop || {}).history || {};
          const why = {
            end: "历史记录已翻到接口尽头",
            cutoff: "已到达所选时间范围的边界",
            empty: "翻到空列表",
            dup: "翻页卡在同一页（平台限制）",
            max_pages: "已翻到程序上限",
            no_cursor: "游标不再推进",
            error: "中途请求失败",
          }[stop.stop] || "";
          p.textContent = `已从 ${label} 读到抖音数据（${rangeTxt}）：${bits.join(" · ")}` +
            (why ? `\n${why}` : "") +
            `\n口径：浏览按观看时间；点赞按视频发布时间（抖音不提供点赞时间）；` +
            (d.favorite_unsupported ? `收藏接口已下线，本次为 0` : `收藏按视频发布时间`) +
            (d.favorite_unsupported ? `\n⚠️ 收藏列表的接口已被抖音下线（返回 Unsupported path），这次没采到收藏，不是你没收藏。` : "") +
            `\n正在解析…（浏览器已自动切回本页）`;
          cprogDone("抖音采集完成",
            `${bits.join(" · ")}，耗时 ${d.elapsed ? d.elapsed + "s" : "-"}，已切回本页`);
          returnToApp();
          applyImported(d, "抖音浏览器采集");
          return;
        }
        const emsg = String(d.error || "未知原因");
        if (d.need_login) {
          p.textContent = `抖音还没登录。已经在 ${label} 里打开抖音页面了，登录完再点一次「抖音」就行 —— 之后都不用再登录。`;
          cprogError("抖音还没登录", "在抖音页面扫码登录后，回到本页再点一次「抖音」");
          return;
        }
        // 连接层临时故障（调试连接被浏览器闲置关掉、重连后仍失败）：不弹授权引导，
        // 只让用户再点一次——这类错误重连一次基本就好了，弹引导反而把人吓住。
        // 授权失效：必须让用户重新勾一次「允许远程调试」。
        // 这种错误以前会落到下面「再点一次就好，不用重新授权」的分支里，
        // 结果用户点了好几次都失败，还以为是程序没修好。
        if (/调试会话|403|远程调试|DevToolsActivePort/i.test(emsg)) {
          p.textContent = "浏览器这边的调试授权失效了（后端重启、浏览器重启都会这样，不是数据问题）。\n\n" +
            "恢复只需一次：\n" +
            "① 地址栏输入 edge://inspect/#remote-debugging 回车\n" +
            "② 勾上「允许远程调试」\n" +
            "③ 回来再点一次「抖音」，选好时间范围\n\n" +
            "授权成功后，采集气泡里会写出「浏览 N 条 · 点赞 N 条」，看到数字才算真的采到了。\n\n原始提示：" + emsg;
          cprogError("需要重新授权浏览器", "edge://inspect 勾「允许远程调试」后，再点一次「抖音」");
          return;
        }
        if (/非套接字|连接已关闭|10038|10054|10053|10060|连接断开|socket|handshake|还在进行|超时|timeout/i.test(emsg)) {
          p.textContent = "读取时和浏览器的通信卡住了（多半是抖音页面刚打开还没醒，程序已自动重试过一次）。\n\n" +
            "再点一次「抖音」就好，不用重新授权、也不用换浏览器。\n\n原始提示：" + emsg;
          cprogError("浏览器响应超时", "再点一次「抖音」即可，不用重新授权");
          returnToApp();
          return;
        }
        p.textContent = "自动读取没成功：" + emsg +
          "\n\n下面给你两条备用路径，随便选一条都能拿到数据。";
        cprogError("自动读取没成功", emsg.slice(0, 90));
        returnToApp();
      } catch (e) {
        p.classList.remove("typing");
        p.textContent = "连接浏览器失败：" + e + "\n下面给你备用路径。";
        cprogError("连接浏览器失败", String(e).slice(0, 90));
        returnToApp();
      } finally {
        dyBusy = false;
        stopProg();
      }
      if (!decided) { /* 继续走兜底 */ }
    }

    // 兜底：弹窗给出「一次性授权」和「粘贴脚本」两条路
    dyMask.hidden = false;
    dyQr.hidden = true;
    dyQr.removeAttribute("src");
    dyQrPh.hidden = false;
    dyQrPh.textContent =
      "① 在你已登录抖音的浏览器里打开：\n" +
      "edge://inspect/#remote-debugging\n\n" +
      "② 勾上「允许远程调试」\n\n" +
      "③ 回来再点一次「抖音」";
    dyFallback.hidden = false;
    dyTitle.textContent = live && live.browsers && live.browsers.length
      ? "让你的浏览器允许读取（只需一次）"
      : "先装个浏览器再用";
    dySteps.textContent = "授权后就是全自动，不用扫码、不用选文件";
    if (dyAltBody) dyAltBody.hidden = false;
    if (dyAltToggle) dyAltToggle.textContent = "收起备用方案";
    dyAltOpened = true;

    pushMsg("agent",
      "抖音这条我换了做法：不再让程序另开一个浏览器（那样会被抖音当成机器人，二维码出不来），" +
      "而是直接连接你现在用的浏览器 —— 里面已经是你自己的登录态。\n\n" +
      "需要你做一次授权（仅一次）：\n" +
      "① 浏览器地址栏输入 edge://inspect/#remote-debugging 回车\n" +
      "② 勾上「允许远程调试」\n" +
      "③ 回来再点一次「抖音」\n\n" +
      "之后每次都是点一下就自动读数据。如果不想授权，弹窗下方有「复制采集脚本」，粘一次也行。");
  }

  douyinBtn.addEventListener("click", () => {
    if (!checkPrivacy()) return;
    douyinBtn.classList.add("active"); biliBtn.classList.remove("active");
    openRangeModal("dy");
  });

  biliGoDy.addEventListener("click", () => {
    closeBiliModal();
    const days = biliDays;
    $("dyRangeHint").textContent = "采集" + biliDaysLabel();
    douyinStart(days);
  });

  if (dyCancel) {
    dyCancel.addEventListener("click", () => {
      dyClose();
      fetch(API + "/api/douyin/login/cancel", { method: "POST" }).catch(() => {});
    });
  }
  if (dyFallback) {
    dyFallback.addEventListener("click", () => {
      dyClose();
      pushMsg("agent", "改用手动导入：选一个抖音导出的 .json，或者 9 列 CSV 都行。");
      if (el.importInput) el.importInput.click();
    });
  }

  /* 不装插件的备用路径：把采集脚本复制到剪贴板，用户粘到抖音页控制台 */
  if (dyAltToggle) {
    dyAltToggle.addEventListener("click", () => {
      dyAltBody.hidden = !dyAltBody.hidden;
      dyAltToggle.textContent = dyAltBody.hidden
        ? "没装插件？点这里用另一条路"
        : "收起";
    });
  }
  if (dyCopy) {
    dyCopy.addEventListener("click", async () => {
      const btn = dyCopy;
      const old = btn.textContent;
      btn.disabled = true;
      btn.textContent = "正在准备…";
      try {
        const r = await fetch((ONLINE ? API : "") + "/douyin_console.js", { cache: "no-store" });
        if (!r.ok) throw new Error("HTTP " + r.status);
        // 把弹窗里选的时间范围写进脚本：控制台脚本读 window.__MW_DAYS__
        const text = "window.__MW_DAYS__ = " + biliDays + ";\n" + (await r.text());
        let copied = false;
        try {
          await navigator.clipboard.writeText(text);
          copied = true;
        } catch (e) {
          // 非 https 或没有剪贴板权限 → 退回选中文本让用户手动复制
          const ta = document.createElement("textarea");
          ta.value = text;
          ta.style.cssText = "position:fixed;left:-9999px;top:0";
          document.body.appendChild(ta);
          ta.select();
          copied = document.execCommand("copy");
          ta.remove();
        }
        btn.textContent = copied ? "已复制 ✓" : "复制失败，请手动选中";
        dyCopyNote.textContent = copied
          ? "去抖音页面按 Ctrl+V 回车，二维码会自动回到这个弹窗。"
          : "自动复制被浏览器拦了，请打开 http://127.0.0.1:8000/douyin_console.js 手动全选复制。";
      } catch (e) {
        btn.textContent = "复制失败";
        dyCopyNote.textContent = "拿不到脚本：" + e + "。可以直接打开 http://127.0.0.1:8000/douyin_console.js 复制。";
      }
      setTimeout(() => { btn.disabled = false; btn.textContent = old; }, 2600);
    });
  }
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

  /* ================= 导入任意平台的观看记录 ================= */
  function decodeCsv(buf) {
    // Excel 导出的 CSV 常见 GBK，先按 UTF-8 严格解码，失败再退回 GBK
    try {
      return new TextDecoder("utf-8", { fatal: true }).decode(buf);
    } catch (e) {
      try { return new TextDecoder("gbk").decode(buf); } catch (e2) {
        return new TextDecoder("utf-8").decode(buf);
      }
    }
  }

  function importStats(d) {
    const bits = [`${d.count} 条记录`];
    if (d.span) bits.push(`跨度 ${d.span}`);
    if (d.categories) bits.push(`${d.categories} 个分类`);
    if (d.platforms && d.platforms.length) bits.push(`平台 ${d.platforms.join("/")}`);
    return bits.join(" · ");
  }

  /* 数据就绪后的统一收尾：扫码采集和文件导入共用，保证两条入口体验一致 */
  function applyImported(d, sourceLabel) {
    currentSample = "imported";
    dataReady = true;
    analyzed = false;
    el.statusText.textContent = (sourceLabel || "导入") + "数据就绪";
    [el.biliBtn, el.sampleBtn, el.douyinBtn].forEach((b) => b && b.classList.remove("active"));
    const warn = (d.warnings && d.warnings.length)
      ? "\n\n" + d.warnings.map((w) => "说明：" + w).join("\n")
      : "";
    pushMsg("agent",
      `${sourceLabel || "导入"}成功：${importStats(d)}。` +
      (d.category_preview && d.category_preview.length ? `\n分类：${d.category_preview.join("、")}` : "") +
      warn +
      "\n\n" + (intakeAnswers.length >= 1 || skippedIntake
        ? "「开始检测」已经点亮，点它出报告。"
        : "还差一步：在对话里说一句你的情况（或者点「跳过对话，直接检测」），「开始检测」就亮了。"));
    updateStartState();
  }

  async function uploadImport(file) {
    const p = pushMsg("agent", "正在解析 " + file.name + " …", true);
    try {
      const buf = await file.arrayBuffer();
      const text = decodeCsv(buf);
      const r = await fetch(API + "/api/import-records", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ csv_text: text, filename: file.name }),
      });
      const d = await r.json();
      p.classList.remove("typing");
      if (!d.ok) {
        p.textContent = "导入失败：" + (d.error || "未知错误") +
          "\n\n支持两种文件：\n" +
          "· 抖音导出工具生成的 .json —— 直接选，不用改\n" +
          "· 9 列 CSV：title,platform,category,duration_sec,watched_sec,watched_at,liked,saved,finished" +
          "\n点左边「下载导入模板 CSV」可以拿到一份可直接改的样例。";
        return;
      }
      applyImported(d, "导入");
    } catch (e) {
      p.classList.remove("typing");
      p.textContent = "导入请求失败：" + e;
    }
    el.chatLog.scrollTop = el.chatLog.scrollHeight;
  }

  if (el.importBtn && el.importInput) {
    el.importBtn.addEventListener("click", () => el.importInput.click());
    el.importInput.addEventListener("change", () => {
      const f = el.importInput.files && el.importInput.files[0];
      el.importInput.value = "";
      if (!f) return;
      if (f.size > 8 * 1024 * 1024) { pushMsg("agent", "文件太大了（>8MB），请先精简一下。"); return; }
      uploadImport(f);
    });
  }

  if (el.tmplLink) {
    el.tmplLink.addEventListener("click", () => {
      fetch(API + "/api/import-template").then((r) => r.blob()).then((b) => {
        const a = document.createElement("a");
        a.href = URL.createObjectURL(b);
        a.download = "minibuddy-import-template.csv";
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      }).catch(() => pushMsg("agent", "模板下载失败，请确认后端已启动。"));
    });
  }

  if (el.skipIntake) {
    el.skipIntake.addEventListener("click", () => {
      skippedIntake = true;
      if (el.intakeHint) el.intakeHint.textContent = "已跳过";
      el.quickReplies && (el.quickReplies.innerHTML = "", el.quickReplies.classList.remove("has-items"));
      pushMsg("agent", "好，那就直接看数据。想补充你的情况，随时在对话里说。");
      updateStartState();
    });
  }

  const params = new URLSearchParams(location.search);
  if (params.get("bili_ready") === "1") {
    currentSample = "bilibili";
    dataReady = true;
    updateStartState();
    biliBtn.classList.add("active");
    const n = params.get("n"), span = params.get("span");
    el.statusText.textContent = "数据就绪";
    pushMsg("agent",
      `B 站数据采集完成！${n ? n + " 条记录" : ""}${span ? "，时间跨度 " + span : ""}。` +
      `「开始检测」已点亮，点它出报告 🎉`);
    history.replaceState(null, "", location.pathname);
  } else if (params.get("bili_ready") === "2") {
    // 插件采集中途失败（未登录 / 0 条 / 接口拦了）：插件已把页面切回来，这里把原因说清楚
    const err = params.get("err") || "未知原因";
    dataReady = false;
    el.startBtn.disabled = true;
    pushMsg("agent",
      "B站这次没采到数据：" + err + "\n\n" +
      "最常见的原因是没登录 B站（登录后才能读历史记录）。已经帮你切回本页了，处理完再点一次「📺 哔哩哔哩」。\n" +
      "不想折腾插件的话，用「用 Cookie 方式」粘一次 SESSDATA 也行，全程不离开本站。");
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
    wrap.innerHTML = `<div class="msg-avatar">${who === "user" ? "你" : "BW"}</div><div class="msg-body"><div class="msg-name">${who === "user" ? "你" : "MiniWorkBuddy"}</div><p></p></div>`;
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
    planner: ["任务拆解", "Agent 自主规划步骤概览"],
    read_records: ["读取观看记录", "解析 CSV 并校验字段"],
    compute_metrics: ["计算五维指标", "调 C++ 引擎批量计算"],
    profile_psych: ["心理画像推断", "结合指标与自述推断心理模式"],
    search_resources: ["检索破壁资源", "匹配 UP 主/关键词/时长"],
    make_chart: ["生成雷达图", "五维健康分 SVG"],
    make_report: ["组装报告", "拼装单文件 HTML"],
    write_document: ["生成文档", "落盘文档类成品"],
    create_summary: ["生成摘要", "基于检测结果生成结构化文档"],
    answer_user: ["回复用户", "直接用文字回答，不生成文件"],
    ask_user: ["向用户追问", "缺少关键信息，等待用户确认"],
    finish: ["完成", ""],
  };

  /* 把检测前对话里用户说过的话压成任务原话，交给主循环自行理解 */
  function buildTaskText() {
    const said = intakeHistory.filter((m) => m.role === "user").map((m) => m.content);
    return said.slice(-3).join("；");
  }

  /* 把检测前的对话压成一句「用户自述」，写进报告与画像 */
  function buildIdentity() {
    if (!intakeAnswers.length) return skippedIntake ? "匿名用户（跳过自述）" : "匿名用户";
    const parts = [];
    if (intakeAnswers[0]) parts.push(`现状自评：${intakeAnswers[0]}`);
    if (intakeAnswers[1]) parts.push(`期望目标：${intakeAnswers[1]}`);
    if (intakeAnswers[2]) parts.push(`补充：${intakeAnswers[2]}`);
    return parts.join("；");
  }

  /* ================= LIVE 模式（SSE 接后端） ================= */
  async function runLive() {
    if (running) return;
    if (!dataReady) { pushMsg("agent", "先选一个数据来源（左栏），再点「开始检测」。"); return; }
    setRunning(true); analyzed = false; el.sendBtn.disabled = true;
    setPhase("running");
    chatHistory = [];
    const identity = buildIdentity();
    el.timeline.innerHTML = "";
    el.reportArea.innerHTML = `<div class="report-empty"><div class="empty-line"></div><p>分析进行中，报告即将生成…</p></div>`;
    el.downloadBtn.disabled = true; el.stepCount.textContent = "0 步";
    cprogShow("正在执行任务", "任务已提交，等第一步结果…");
    const SRC_LABEL = { bilibili: "哔哩哔哩（已采集）", imported: "导入的记录", cocoon: "内置样例·茧房型", balanced: "内置样例·均衡型" };
    pushMsg("agent", `开始分析。数据源：${SRC_LABEL[currentSample] || currentSample || "未选择"}。\n执行过程会实时显示在下方。`);
    el.startHint.textContent = "检测进行中…";

    let resp;
    try {
      resp = await fetch(API + "/api/task", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ identity, task: buildTaskText(), sample: currentSample }),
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
      cprogSet(Math.min(93, 8 + stepCount * 14), name + " · " + (d.tool || ""), "正在执行任务");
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
      cprogDone("检测完成", `${stepCount} 步 · ${elapsed}s，报告已生成`);
      analyzed = true; el.sendBtn.disabled = false;
      if (d.report_id) {
        lastReportId = d.report_id;
        el.reportArea.innerHTML = `<iframe class="report-iframe" src="${API}/api/artifact/${d.report_id}.html"></iframe>`;
        el.downloadBtn.disabled = false;
      } else {
        el.reportArea.innerHTML = `<div class="report-empty"><p>${d.summary || "完成"}</p></div>`;
      }
      setRunning(false);
      setPhase("done");
      el.startHint.textContent = "已完成，可以就报告提问";
      el.identityInput.placeholder = "就报告结果自由提问…";

      // 按用户要求：采集来的原始记录默认删掉，不再弹确认框（报告保留）
      if (ONLINE && (currentSample === "bilibili" || currentSample === "imported")) {
        const r = await fetch(API + "/api/cleanup", { method: "POST" })
          .then((x) => x.json()).catch(() => null);
        dataReady = false;
        el.startBtn.disabled = true;
        el.statusText.textContent = "空闲";
        updateStartState();
        const removed = (r && r.removed && r.removed.length) ? r.removed.join("、") : "本次采集的原始记录";
        pushMsg("agent", `已自动删除 ${removed}（报告保留）。要再检测，重新采集一次即可。`);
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
      cprogError("检测未完成", msg);
      el.reportArea.innerHTML = `<div class="report-empty"><p style="color:#c2740a">未生成报告：${msg}</p></div>`;
      el.statusText.textContent = "已终止";
      setRunning(false);
      setPhase("done");
    });

    es.addEventListener("error", () => {
      es.close();
      if (running) { pushMsg("agent", "连接中断，已返回已有结果。"); cprogError("连接中断", "已返回已有结果，可重试"); setRunning(false); }
    });
  }

  /* ================= MOCK 模式（降级） ================= */
  async function runMock() {
    if (running) return;
    setRunning(true); analyzed = false; el.sendBtn.disabled = true;
    setPhase("running");
    chatHistory = [];
    const s = SAMPLES[currentSample || "cocoon"];
    const userText = buildIdentity();
    el.timeline.innerHTML = "";
    el.reportArea.innerHTML = `<div class="report-empty"><div class="empty-line"></div><p>分析进行中…</p></div>`;
    el.downloadBtn.disabled = true; el.stepCount.textContent = "0 / 0 步";
    pushMsg("agent", `开始分析「${s.label}」。（MOCK 模式，纯前端演示）\n用户自述：${userText}`);

    const steps = [];
    const tick = () => { el.stepCount.textContent = `${steps.length} 步`; };
    const step = (n, t, d) => { const c = addStep(n, t, d); steps.push(c); return c; };

    step("任务拆解", "planner", "拆解为可执行子任务"); await sleep(600); steps[steps.length-1].setState("done",""); steps[steps.length-1].addData("→ 读取/算指标/心理画像/破壁/图表/报告"); tick();
    const r = step("读取记录", "read_records", "解析 CSV"); await sleep(500); r.setState("done",""); r.addData(`✓ ${s.records} 条 · 9 字段校验通过`); tick();
    const c = step("计算五维指标", "compute_metrics", "调 C++ 引擎"); await sleep(500); c.setState("done",""); c.addData(JSON.stringify(s.metrics,null,1)); tick();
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
    setPhase("done");
    el.startHint.textContent = "已完成，可以就报告提问";
  }

  /* ================= MOCK 报告渲染 ================= */
  function healthValues(s) {
    const m = s.metrics;
    return [["视野广度",m.entropy],["内容多样",m.diversity],["作者多元",1-m.repeat_rate],["时段健康",1-m.night_ratio],["收藏克制",1-m.save_rate]];
  }
  function radarSVG(s, size=236) {
    const R=size*0.335, cx=size/2, cy=(size+34)/2-4, n=healthValues(s).length, pts=[];
    for (let i=0;i<n;i++){const a=-Math.PI/2+i*2*Math.PI/n; pts.push([cx+R*Math.cos(a),cy+R*Math.sin(a)]);}
    const good=s.verdict.tone==="good", fill=good?"#34d399":"#f59e0b", fs=good?"rgba(52,211,153,0.28)":"rgba(245,158,11,0.28)";
    let g="",sp="",lb="";
    for (const r of [0.25,0.5,0.75,1]) g+=`<polygon points="${pts.map(([x,y])=>(cx+(x-cx)*r)+","+(cy+(y-cy)*r)).join(" ")}" fill="none" stroke="${good?"#d9e9e0":"#eee0cc"}" stroke-width="1"/>`;
    sp=pts.map(([x,y])=>`<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="${good?"#d9e9e0":"#eee0cc"}" stroke-width="1"/>`).join("");
    lb=healthValues(s).map((h,i)=>{const [x,y]=pts[i],lx=cx+(x-cx)*1.14,ly=cy+(y-cy)*1.14,an=lx<cx-6?"end":lx>cx+6?"start":"middle";return `<text x="${lx}" y="${ly}" font-size="9.5" fill="#4b5563" text-anchor="${an}" dominant-baseline="middle">${h[0]}</text>`;}).join("");
    const dp=healthValues(s).map((h,i)=>{const [x,y]=pts[i];return (cx+(x-cx)*h[1]*0.94)+","+(cy+(y-cy)*h[1]*0.94);}).join(" ");
    return `<svg viewBox="0 0 ${size} ${size+34}" style="width:${size-14}px"><polygon points="${dp}" fill="${fs}" stroke="${fill}" stroke-width="2"/>${g}${sp}${lb}</svg>`;
  }
  function renderMockReport(s) {
    const m=s.metrics, rows=healthValues(s).map(([l,v])=>`<tr><td>${l}</td><td class="bar-cell"><div class="bar ${v>0.5?"":"warn"}"><i style="width:${Math.round(v*100)}%"></i></div></td><td class="num">${Math.round(v*100)}%</td></tr>`).join("");
    const dist=Object.entries(s.category_dist).map(([k,v])=>`${k} ${Math.round(v*100)}%`).join(" · ");
    const plan=s.plan.map(p=>`<li>${p}</li>`).join(""), res=s.resources.map(r=>`<li><b>${r.who}</b>：${r.what} <span style="color:#4b5563">(${r.why})</span></li>`).join("");
    const sheet=document.createElement("div"); sheet.className="report-sheet";
    sheet.innerHTML=`<div class="sheet-head"><h3>信息茧房检测报告</h3><div class="sheet-meta"><span>${s.label}</span><span>${new Date().toLocaleString("zh-CN")}</span></div></div>
      <h4><span class="sec-no">1</span>信息营养雷达图</h4><div class="radar-wrap">${radarSVG(s)}</div>
      <h4><span class="sec-no">2</span>数据画像</h4><table class="metrics">${rows}</table><p style="font-size:11.5px;color:#4b5563;margin-top:8px">品类：${dist}</p><p style="font-size:11.5px;color:#4b5563;margin-top:4px">判定：<b style="color:${s.verdict.tone==="good"?"#059669":"#d97706"}">${s.verdict.grade}</b>（${s.verdict.score}/100）</p>
      <h4><span class="sec-no">3</span>心理画像 <span style="font-size:9.5px;color:#6d28d9;border:1px solid #6d28d955;border-radius:99em;padding:1px 7px;margin-left:4px">★核心</span></h4><div class="insight"><span class="tag">AI 推断</span>${s.psych}</div>
      <h4><span class="sec-no">4</span>破壁方案</h4><ul class="plan">${plan}</ul><p style="font-size:11px;color:#4b5563;margin:10px 0 4px">配套资源：</p><ul class="plan">${res}</ul>
      <div class="sheet-foot">MiniWorkBuddy · MOCK 演示数据</div>`;
    el.reportArea.innerHTML=""; el.reportArea.appendChild(sheet);
  }
  function downloadMockReport(s) {
    const style=`body{font-family:"PingFang SC","Microsoft YaHei",sans-serif;background:#f3f4f6;margin:0;padding:40px 16px}.sheet{max-width:680px;margin:0 auto;background:#fff;border-radius:12px;padding:36px 40px;box-shadow:0 10px 30px rgba(0,0,0,.08)}h3{margin:0 0 6px;font-size:22px}.meta{font-size:12.5px;color:#4b5563;margin-bottom:20px}h4{font-size:14.5px;margin:22px 0 10px;border-left:3px solid #059669;padding-left:8px}table{width:100%;border-collapse:collapse;font-size:13.5px}td{padding:5px 6px;border-bottom:1px solid #e5e7eb}.bar{height:8px;border-radius:99px;background:#e5e7eb;overflow:hidden}.bar>i{display:block;height:100%;border-radius:99px;background:#059669}.bar.warn>i{background:#d97706}.num{width:60px;text-align:right;font-weight:700}.insight{background:#0f172a;color:#e2e8f0;border-radius:10px;padding:14px 16px;font-size:14px;line-height:1.85}ul.plan{list-style:none;padding:0;margin:0}ul.plan li{padding:7px 0 7px 20px;border-bottom:1px solid #f1f5f9;font-size:14px;line-height:1.6;position:relative}ul.plan li:before{content:"";position:absolute;left:2px;top:13px;width:7px;height:7px;border-radius:50%;background:#059669}.tag{display:inline-block;background:#10b98133;color:#6ee7b7;font-size:11.5px;padding:1px 8px;border-radius:99em;margin-right:6px}`;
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

  /* ================= 检测前的「了解你」对话 ================= */
  const QUICK = {
    1: ["每天刷两三个小时，刷完就忘", "刷得挺杂，但没留下什么", "主要睡前刷，白天还好"],
    2: ["想少刷一点", "想刷到的东西真能用上", "想少刷又能学到东西"],
  };

  function renderQuick() {
    const box = el.quickReplies;
    if (!box) return;
    const n = intakeAnswers.length;
    const items = n >= 2 ? [] : (QUICK[n + 1] || []);
    box.innerHTML = "";
    items.forEach((t) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "quick-chip";
      b.textContent = t;
      b.addEventListener("click", () => {
        if (intakeBusy) return;
        pushMsg("user", t);
        sendIntake(t);
      });
      box.appendChild(b);
    });
    box.classList.toggle("has-items", items.length > 0);
  }

  const INTAKE = {
    greeting: "开始之前先聊两句，这比数据本身更重要。\n\n你自己怎么评价现在刷视频的状态？比如有没有「刷了两小时，回想起来一片空白」的时候？",
    second: (q) => `「${q}」——这个我记下了。\n\n再问一句（不想答也可以，直接点「开始检测」）：你更想要「少刷一点」，还是「刷到的东西真能用上」？`,
    done: () => "好，你的情况我大概清楚了。\n\n左边挑一个数据来源，点「开始检测」——我会把你的自述和真实记录放在一起看。",
  };

  function quoteOf(text) {
    const t = text.replace(/\s+/g, " ").trim();
    return t.length > 16 ? t.slice(0, 16) + "…" : t;
  }

  async function sendIntake(text) {
    if (intakeBusy) return;
    intakeBusy = true;
    intakeAnswers.push(text);
    intakeHistory.push({ role: "user", content: text });
    const n = intakeAnswers.length;
    if (el.intakeHint) el.intakeHint.textContent = n >= 2 ? "了解完成" : `已了解 ${n}/2`;
    const p = pushMsg("agent", "思考中", true);

    let reply = "";
    if (ONLINE) {
      try {
        const r = await fetch(API + "/api/chat", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            message: text, report_id: "", history: intakeHistory,
            page_state: { stage: "intake", step: n, sample: currentSample, analyzed: false },
          }),
        });
        const d = await r.json();
        reply = (d && d.reply) || "";
      } catch (e) { reply = ""; }
    }
    if (!reply) {
      reply = n === 1 ? INTAKE.second(quoteOf(text)) : INTAKE.done();
    }
    p.classList.remove("typing");
    p.textContent = reply;
    intakeHistory.push({ role: "assistant", content: reply });
    el.chatLog.scrollTop = el.chatLog.scrollHeight;
    intakeBusy = false;
    renderQuick();
    updateStartState();
  }

  function sendFree() {
    const text = el.identityInput.value.trim();
    if (!text) return;
    el.identityInput.value = "";
    // 检测前：这段对话只用于了解用户，不进入报告问答
    if (appEl && appEl.getAttribute("data-phase") === "intake") {
      pushMsg("user", text);
      sendIntake(text);
      return;
    }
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
    if (has(/指标|雷达|五维|得分/)) {
      const dims = healthValues(s).sort((a, b) => a[1] - b[1]);
      reply = `五维里「${dims[0][0]}」(${pct(dims[0][1])}) 是最短板，最强是「${dims[dims.length-1][0]}」(${pct(dims[dims.length-1][1])})。判定「${s.verdict.grade}」。`;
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

  /* ================= 启动 ================= */
  const _q = new URLSearchParams(location.search);
  // 调试用：?phase=running / ?phase=done 可直接预览对应布局
  const _ph = _q.get("phase");
  setPhase(["intake", "running", "done"].includes(_ph) ? _ph : "intake");
  updateStartState();
  if (!_q.get("bili_ready")) {
    // 首屏就把用户拉进对话：先聊现状，再聊目标
    pushMsg("agent", INTAKE.greeting);
  }
  renderQuick();
  el.identityInput.focus();

  // 自动发现：本机已有导出文件就直接拿来用，用户不用选文件、不用点按钮。
  // 只读扫描指定目录，导入过的按指纹记住，不会重复导入。
  if (!_q.get("sample") && !_q.get("demo")) {
    setTimeout(async () => {
      try {
        const d = await fetch(API + "/api/auto-discover", { method: "POST" })
          .then((r) => r.json());
        if (d && d.ok && d.auto) {
          applyImported(d, "自动发现「" + d.file + "」");
        }
      } catch (e) { /* 本机没数据或服务没起，静默跳过 */ }
    }, 1600);
  }
  // 调试/彩排用：?demo=1 直接跑一遍 MOCK 全流程
  if (_q.get("demo") === "1") {
    setTimeout(() => {
      currentSample = _q.get("sample") || "cocoon";
      dataReady = true;
      updateStartState();
      runMock();
    }, 400);
  }
})();