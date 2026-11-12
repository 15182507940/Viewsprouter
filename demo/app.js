/* MiniWorkBuddy 信息茧房检测 Agent —— 纯前端模拟 Demo */
(function () {
  "use strict";

  /* ================= 模拟数据（两份对比样例） ================= */
  const SAMPLES = {
    cocoon: {
      label: "demo_cocoon.csv",
      records: 180,
      userNote: "茧房型样本 · 娱乐游戏占 78% · 深夜观看过半",
      metrics: {
        entropy: 0.42, diversity: 0.31, repeat_rate: 0.68,
        night_ratio: 0.52, finish_rate: 0.30, save_watch_gap: 0.71
      },
      category_dist: { "娱乐": 0.46, "游戏": 0.32, "科技": 0.09, "生活": 0.08, "知识": 0.05 },
      psych: "你的信息摄入正在进入“舒适区坍缩”状态。78% 的观看时长集中在娱乐与游戏类目，深夜 22 点后的记录占比过半——这阶段的特征是低认知负荷、高情绪刺激。收藏率高达完播率的近 3 倍：收藏动作本身给了大脑“我在进步”的即时奖励，抵消了真实学习的迟到回报，于是形成“收藏越多 → 焦虑越重 → 收藏更多”的闭环。你不是懒，是算法和你大脑的奖励机制合谋了。",
      resources: [
        { who: "UP: 硬核科技观察", what: "每周 3 期 · 科技行业拆解", why: "替代 Top3 重复作者中的 1 位" },
        { who: "关键词: 认知科学公开课", what: "每次 ≥25 分钟", why: "把深夜刷视频的时间置换成低刺激学习" },
        { who: "纪录片频道: 地球脉动", what: "每周 2 期", why: "开拓娱乐之外的题材带宽" }
      ],
      plan: [
        "将 22:00–02:00 的观看窗口压缩 50%，每晚 22:30 设“收工提醒”，替换为 30 分钟纸质阅读。",
        "每周固定 3 个“破壁日”，从娱乐类目转向科技课 / 纪录片，每次 ≥25 分钟。",
        "把收藏夹的 20% 改造为“本周必看”清单：看完才允许新增收藏，每周日晚清理一次。",
        "关注 3–5 位跨领域 UP 主（科技 / 历史经济向），替代重复作者中的 2 位。"
      ],
      verdict: { score: 32, grade: "信息亚健康", tone: "warn" }
    },
    balanced: {
      label: "demo_balanced.csv",
      records: 180,
      userNote: "均衡型样本 · 品类均衡 · 观看时段分散",
      metrics: {
        entropy: 0.85, diversity: 0.78, repeat_rate: 0.22,
        night_ratio: 0.12, finish_rate: 0.74, save_watch_gap: 0.08
      },
      category_dist: { "科技": 0.24, "知识": 0.21, "纪录": 0.18, "生活": 0.16, "娱乐": 0.12, "游戏": 0.09 },
      psych: "你的信息结构整体健康：品类分布均衡（信息熵 0.85），注意力质量良好（看完率 74%），深夜占比低，说明观看行为更多是主动选择而非被动吞噬。几乎没有“收藏焦虑”——收藏与看完的比例基本一致，学习转化是真实的。唯一的改进空间是内容偏好略微偏保守：可以适度引入 1–2 个陌生领域，让舒适区之外长出新的链接。",
      resources: [
        { who: "UP: 沙盘上的战争", what: "每周 1 期 · 历史博弈", why: "开拓一个 0 接触的新领域" },
        { who: "关键词: 哲学入门 15 讲", what: "每次 15 分钟起步", why: "低门槛采样陌生题材" },
        { who: "播客: 半拿铁", what: "通勤时听", why: "把碎片时间升级为信息带宽" }
      ],
      plan: [
        "保持现有节奏，将每周 1 个晚上改造为“主题学习夜”，集中消化一个方向。",
        "主动采样 1–2 个陌生领域（如哲学、天文），每次 15 分钟起步，不设 KPI。",
        "把最感兴趣的三位创作者加入“深挖名单”，每周精读 1 期长内容。"
      ],
      verdict: { score: 86, grade: "信息均衡", tone: "good" }
    }
  };

  /* ================= 工具函数 ================= */
  const $ = (id) => document.getElementById(id);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  const el = {
    chatLog: $("chatLog"), identityInput: $("identityInput"), startBtn: $("startBtn"),
    timeline: $("timeline"), timelineEmpty: $("timelineEmpty"), stepCount: $("stepCount"),
    sendBtn: $("sendBtn"),
    reportArea: $("reportArea"), downloadBtn: $("downloadBtn"),
    statusText: $("statusText"), statusDot: document.querySelector(".status-dot")
  };

  /* ================= 分栏拖拽调整 ================= */
  const columnsEl = document.querySelector(".columns");
  const DIV_MIN = { left: 230, mid: 280, right: 400 };
  const DIV_GAP = 16;
  const colState = { c1: 330, c3: null };

  function defaultC3() {
    return columnsEl ? Math.max(400, Math.round(columnsEl.clientWidth * 0.47)) : 400;
  }

  function applyCols() {
    if (!columnsEl) return;
    const avail = columnsEl.clientWidth;
    if (avail < 720) return;
    const usable = avail - DIV_GAP;
    let c1 = colState.c1;
    let c3 = colState.c3 == null ? defaultC3() : colState.c3;
    c1 = Math.min(Math.max(c1, DIV_MIN.left), usable - DIV_MIN.mid - DIV_MIN.right);
    c3 = Math.min(Math.max(c3, DIV_MIN.right), usable - DIV_MIN.mid - c1);
    let c2 = usable - c1 - c3;
    if (c2 < DIV_MIN.mid) {
      const drop = DIV_MIN.mid - c2;
      c1 = Math.max(DIV_MIN.left, c1 - drop);
      c3 = Math.max(DIV_MIN.right, usable - DIV_MIN.mid - c1);
    }
    colState.c1 = c1;
    colState.c3 = c3;
    columnsEl.style.gridTemplateColumns = `${c1}px 8px minmax(0, 1fr) 8px ${c3}px`;
  }

  document.querySelectorAll(".divider").forEach((div) => {
    let dragging = null;
    div.addEventListener("pointerdown", (e) => {
      if (!columnsEl || columnsEl.clientWidth < 720) return;
      dragging = {
        edge: div.dataset.edge,
        startX: e.clientX,
        c1: colState.c1,
        c3: colState.c3 == null ? defaultC3() : colState.c3
      };
      div.classList.add("dragging");
      document.body.classList.add("no-select");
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
    const endDrag = () => {
      if (!dragging) return;
      dragging = null;
      div.classList.remove("dragging");
      document.body.classList.remove("no-select");
    };
    div.addEventListener("pointerup", endDrag);
    div.addEventListener("pointercancel", endDrag);
    div.addEventListener("dblclick", () => {
      colState.c1 = 330;
      colState.c3 = null;
      columnsEl.style.gridTemplateColumns = "";
      applyCols();
    });
  });
  window.addEventListener("resize", applyCols);
  applyCols();

  let currentSample = "cocoon";
  let running = false;
  let analyzed = false;
  const talkMemory = { lastTopic: "", lastReply: "" };

  document.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      currentSample = chip.dataset.sample;
    });
  });

  /* ================= 雷达图（六维健康分 SVG） ================= */
  function healthValues(sample) {
    const m = sample.metrics;
    return [
      { label: "视野广度", value: m.entropy },
      { label: "内容多样", value: m.diversity },
      { label: "作者多元", value: 1 - m.repeat_rate },
      { label: "时段健康", value: 1 - m.night_ratio },
      { label: "学习完成", value: m.finish_rate },
      { label: "收藏克制", value: 1 - m.save_watch_gap }
    ];
  }

  function radarSVG(sample, size = 236) {
    const vbW = size, vbH = size + 34, R = size * 0.335;
    const cx = vbW / 2, cy = vbH / 2 - 4;
    const n = 6, pts = [];
    for (let i = 0; i < n; i++) {
      const a = -Math.PI / 2 + (i * 2 * Math.PI) / n;
      pts.push([cx + R * Math.cos(a), cy + R * Math.sin(a)]);
    }
    let grid = "", spokes = "", labels = "", poly = "";
    const good = sample.verdict.tone === "good";
    const fill = good ? "#34d399" : "#f59e0b";
    const fillSoft = good ? "rgba(52,211,153,0.28)" : "rgba(245,158,11,0.28)";

    for (const ratio of [0.25, 0.5, 0.75, 1]) {
      grid += `<polygon points="${pts.map(([x, y]) => {
        return (cx + (x - cx) * ratio) + "," + (cy + (y - cy) * ratio);
      }).join(" ")}" fill="none" stroke="${good ? "#d9e9e0" : "#eee0cc"}" stroke-width="1"/>`;
    }
    spokes = pts.map(([x, y]) => `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="${good ? "#d9e9e0" : "#eee0cc"}" stroke-width="1"/>`).join("");
    labels = healthValues(sample).map((h, i) => {
      const [x, y] = pts[i];
      const lx = cx + (x - cx) * 1.14, ly = cy + (y - cy) * 1.14;
      const anchor = lx < cx - 6 ? "end" : lx > cx + 6 ? "start" : "middle";
      return `<text x="${lx}" y="${ly}" font-size="9.5" fill="#6b7280" text-anchor="${anchor}" dominant-baseline="middle">${h.label}</text>`;
    }).join("");
    const dataPts = healthValues(sample).map((h, i) => {
      const [x, y] = pts[i];
      return (cx + (x - cx) * h.value * 0.94) + "," + (cy + (y - cy) * h.value * 0.94);
    }).join(" ");
    poly = `<polygon points="${dataPts}" fill="${fillSoft}" stroke="${fill}" stroke-width="2"/>`;

    return `<svg viewBox="0 0 ${vbW} ${vbH}" style="width:${size - 14}px;height:${((vbH / vbW) * (size - 14)).toFixed(0)}px">${grid}${spokes}${labels}${poly}</svg>`;
  }

  /* ================= 步骤卡片 ================= */
  function addStep(name, tool, desc) {
    el.timelineEmpty && el.timelineEmpty.remove();
    const card = document.createElement("div");
    card.className = "step-card";
    card.innerHTML = `
      <div class="step-node"></div>
      <div class="step-head">
        <span class="step-name"></span>
        <span class="step-tool"></span>
        <span class="step-state"></span>
      </div>
      <div class="step-desc"></div>`;
    el.timeline.appendChild(card);
    requestAnimationFrame(() => card.classList.add("enter"));

    const set = (cls) => card.classList.remove("step-running", "step-done", "step-error") || card.classList.add(cls);
    const api = {
      setInfo(n, t, d) { card.querySelector(".step-name").textContent = n; card.querySelector(".step-tool").textContent = t; card.querySelector(".step-desc").textContent = d; },
      setState(s, txt) { card.querySelector(".step-state").textContent = txt; set("step-" + s); return card; },
      addData(json) {
        const d = document.createElement("div");
        d.className = "step-data"; d.textContent = json;
        card.appendChild(d);
      },
      addWarn(msg) {
        const w = document.createElement("div");
        w.className = "step-warn";
        w.innerHTML = "⚠ " + msg;
        card.appendChild(w);
      }
    };
    api.setInfo(name, tool, desc);
    return api;
  }

  function pushMsg(who, text, typing) {
    const wrap = document.createElement("div");
    wrap.className = "msg " + who;
    wrap.innerHTML = `
      <div class="msg-avatar">${who === "user" ? "你" : "BW"}</div>
      <div class="msg-body">
        <div class="msg-name">${who === "user" ? "你" : "信息茧房检测 Agent"}</div>
        <p></p>
      </div>`;
    const pEl = wrap.querySelector("p");
    pEl.textContent = typing ? "思考中" : text;
    if (typing) pEl.classList.add("typing");
    el.chatLog.appendChild(wrap);
    el.chatLog.scrollTop = el.chatLog.scrollHeight;
    return pEl;
  }

  function setRunning(state) {
    running = state;
    el.startBtn.disabled = state;
    el.statusDot.classList.toggle("running", state);
    el.statusText.textContent = state ? "运行中" : "空闲";
  }

  /* ================= 主流程 ================= */
  async function runDemo() {
    if (running) return;
    setRunning(true);
    analyzed = false;
    el.sendBtn.disabled = true;
    el.identityInput.placeholder = "分析进行中，稍后可自由提问…";
    const s = SAMPLES[currentSample];
    const userText = el.identityInput.value.trim() || "我是大三计算机专业学生，想学点新技能，也想缓解刷短视频带来的焦虑感。";
    el.timeline.innerHTML = "";
    el.reportArea.innerHTML = `<div class="report-empty"><div class="empty-line"></div><p>分析进行中，报告即将生成…</p></div>`;
    el.downloadBtn.disabled = true;
    el.stepCount.textContent = "0 / 0 步";
    pushMsg("user", `${userText}\n数据源：${s.label}（${s.userNote}）`);
    pushMsg("agent", `收到，正在分析「${s.label}」。我会按以下链路执行：读取记录 → 计算六维指标 → 心理画像 → 破壁资源检索 → 生成报告。`);

    const steps = [];
    const doneStates = [];
    const tick = () => {
      el.stepCount.textContent = `${doneStates.filter(Boolean).length} / ${steps.length} 步`;
    };

    /* 第 1 步：规划 */
    steps.push(addStep("任务拆解", "planner", "根据用户身份与目标，把「分析观看记录」拆解为可执行子任务"));
    await sleep(500); steps[steps.length - 1].setState("running", "thinking…"); await sleep(900);
    steps[steps.length - 1].setState("done", "");
    steps[steps.length - 1].addData("→ 6 个子任务: 读取记录 / 计算指标 / 心理画像 / 破壁检索 / 图表 / 报告");
    doneStates.push(1); tick();

    const s0 = performance.now();

    /* 第 2 步：读取记录 */
    const read = addStep("读取观看记录", "read_records", "解析上传的 CSV，校验字段完整性");
    steps.push(read);
    await sleep(400); read.setState("running", "reading…"); await sleep(800);
    read.setState("done", "");
    read.addData(`✓ ${s.label} · ${s.records} 条记录 · 9 字段校验通过\n  ${s.userNote}`);
    doneStates.push(1); tick();

    /* 第 3 步：计算六维指标（茧房型演示一次“失败重试”） */
    const comp = addStep("计算六维指标", "compute_metrics", "调用 C++ 引擎批量计算信息营养指标");
    steps.push(comp);
    await sleep(400); comp.setState("running", "computing…"); await sleep(900);
    if (currentSample === "cocoon") {
      comp.addWarn("引擎返回 error: division-by-zero @ category_dist → 错误已回灌给模型，正在自行修正参数重试…");
      comp.setState("running", "retrying…");
      await sleep(1100);
    }
    comp.setState("done", "");
    comp.addData(JSON.stringify(s.metrics, null, 1));
    doneStates.push(1); tick();

    /* 第 4 步：心理画像 */
    const psych = addStep("心理画像推断", "profile_psych", "结合指标与用户自述，推断消费行为背后的心理模式");
    steps.push(psych);
    await sleep(400); psych.setState("running", "inferring…"); await sleep(1300);
    psych.setState("done", "");
    psych.addData("→ " + s.psych.slice(0, 64) + "…");
    doneStates.push(1); tick();

    /* 第 5 步：破壁资源检索 */
    const search = addStep("检索破壁资源", "search_resources", "根据破壁方向匹配 UP 主 / 关键词 / 时长建议");
    steps.push(search);
    await sleep(400); search.setState("running", "matching…"); await sleep(1000);
    search.setState("done", "");
    search.addData(s.resources.map((r) => `• ${r.who} — ${r.what}`).join("\n"));
    doneStates.push(1); tick();

    /* 第 6 步：图表 */
    const chart = addStep("生成雷达图", "make_chart", "六维健康分可视化为 SVG 雷达图");
    steps.push(chart);
    await sleep(400); chart.setState("running", "rendering…"); await sleep(700);
    chart.setState("done", "");
    doneStates.push(1); tick();

    /* 第 7 步：报告 */
    const report = addStep("组装报告", "make_report", "将全部结果拼装为单文件 HTML 报告");
    steps.push(report);
    await sleep(400); report.setState("running", "assembling…"); await sleep(1000);

    const elapsed = ((performance.now() - s0) / 1000).toFixed(1);
    report.setState("done", "");
    doneStates.push(1); tick();

    const foot = document.createElement("div");
    foot.className = "timeline-foot";
    foot.textContent = `✅ 全链路完成：${doneStates.length} 步 · 共 ${elapsed}s · 报告已生成，可在右侧预览 / 下载`;
    el.timeline.appendChild(foot);

    const verdict = s.verdict.tone === "good" ? "均衡" : "亚健康";
    pushMsg("agent", `检测完成（${steps.length} 步 · ${elapsed}s）。结论是「${verdict}」，报告已在右侧生成。现在可以就报告结果自由提问了——例如「为什么我的作者多元度低」。`);
    analyzed = true;
    el.sendBtn.disabled = false;
    el.identityInput.placeholder = "就报告结果自由提问，例如：为什么我的重复率这么高？";

    renderReport(s);
    el.downloadBtn.disabled = false;
    setRunning(false);
  }

  /* ================= 报告渲染 ================= */
  function renderReport(s) {
    const sheet = document.createElement("div");
    sheet.className = "report-sheet";
    sheet.innerHTML = reportHTML(s);
    el.reportArea.innerHTML = "";
    el.reportArea.appendChild(sheet);
    el.reportArea.scrollTop = 0;
  }

  function reportHTML(s) {
    const m = s.metrics;
    const rows = [
      ["视野广度（信息熵）", m.entropy, "越高越好", m.entropy > 0.7],
      ["内容多样性", m.diversity, "越高越好", m.diversity > 0.6],
      ["作者多元度", 1 - m.repeat_rate, "越高越好", m.repeat_rate < 0.35],
      ["时段健康度", 1 - m.night_ratio, "越高越好", m.night_ratio < 0.25],
      ["注意力质量", m.finish_rate, "越高越好", m.finish_rate > 0.6],
      ["收藏克制度", 1 - m.save_watch_gap, "越高越好", m.save_watch_gap < 0.25]
    ];
    const verdict = s.verdict;
    const barRows = rows.map(([label, v, note, good]) => `
      <tr>
        <td>${label}</td>
        <td class="bar-cell"><div class="bar ${good ? "" : "warn"}"><i style="width:${Math.round(v * 100)}%"></i></div></td>
        <td class="num">${(v * 100).toFixed(0)}%</td>
      </tr>`).join("");

    const dist = Object.entries(s.category_dist)
      .map(([k, v]) => `${k} ${(v * 100).toFixed(0)}%`)
      .join(" · ");

    const planItems = s.plan.map((p) => `<li>${p}</li>`).join("");
    const resItems = s.resources.map((r) => `<li><b>${r.who}</b>：${r.what} <span style="color:#6b7280">(${r.why})</span></li>`).join("");

    return `
      <div class="sheet-head">
        <h3>信息茧房检测报告</h3>
        <div class="sheet-meta">
          <span>受访人：大三 · 计算机专业</span>
          <span>数据源：${s.label}</span>
          <span>生成时间：${new Date().toLocaleString("zh-CN")}</span>
        </div>
      </div>

      <h4><span class="sec-no">1</span>信息营养雷达图</h4>
      <div class="radar-wrap">${radarSVG(s)}</div>

      <h4><span class="sec-no">2</span>数据画像（客观事实）</h4>
      <table class="metrics">${barRows}</table>
      <p style="font-size:11.5px;color:#6b7280;margin-top:8px">品类分布：${dist}</p>
      <p style="font-size:11.5px;color:#6b7280;margin-top:4px">总体判定：<b style="color:${verdict.tone === "good" ? "#059669" : "#d97706"}">${verdict.grade}</b>（得分 ${verdict.score} / 100）</p>

      <h4><span class="sec-no">3</span>心理画像（Agent 解读）<span style="font-size:9.5px;color:#a78bfa;border:1px solid #a78bfa55;border-radius:99em;padding:1px 7px;margin-left:4px">★核心</span></h4>
      <div class="insight"><span class="tag">AI 推断</span>${s.psych}</div>

      <h4><span class="sec-no">4</span>破壁方案（可直接照做）</h4>
      <ul class="plan">${planItems}</ul>
      <p style="font-size:11px;color:#6b7280;margin:10px 0 4px">配套资源推荐：</p>
      <ul class="plan">${resItems}</ul>

      <div class="sheet-foot">MiniWorkBuddy · 信息茧房检测 Agent · 本报告为演示数据生成的模拟结果</div>`;
  }

  /* ================= 报告下载 ================= */
  function downloadReport(s) {
    const style = `
      body{font-family:"PingFang SC","Microsoft YaHei",sans-serif;background:#f3f4f6;margin:0;padding:40px 16px}
      .sheet{max-width:680px;margin:0 auto;background:#fff;border-radius:12px;padding:36px 40px;box-shadow:0 10px 30px rgba(0,0,0,.08)}
      h3{margin:0 0 6px;font-size:22px}
      .meta{font-size:12.5px;color:#6b7280;margin-bottom:20px}
      h4{font-size:14.5px;margin:22px 0 10px;border-left:3px solid #059669;padding-left:8px}
      table{width:100%;border-collapse:collapse;font-size:13.5px}
      td{padding:5px 6px;border-bottom:1px solid #e5e7eb}
      .bar{height:8px;border-radius:99px;background:#e5e7eb;overflow:hidden}
      .bar>i{display:block;height:100%;border-radius:99px;background:#059669}
      .bar.warn>i{background:#d97706}
      .num{width:60px;text-align:right;font-weight:700;font-variant-numeric:tabular-nums}
      .insight{background:#0f172a;color:#e2e8f0;border-radius:10px;padding:14px 16px;font-size:14px;line-height:1.85}
      ul.plan{list-style:none;padding:0;margin:0}
      ul.plan li{padding:7px 0 7px 20px;border-bottom:1px solid #f1f5f9;font-size:14px;line-height:1.6;position:relative}
      ul.plan li:before{content:"";position:absolute;left:2px;top:13px;width:7px;height:7px;border-radius:50%;background:#059669}
      .tag{display:inline-block;background:#10b98122;color:#059669;font-size:10.5px;padding:1px 8px;border-radius:99em;margin-right:6px}
      .foot{margin-top:22px;padding-top:12px;border-top:1px solid #e5e7eb;font-size:11px;color:#9ca3af}`;

    const html = `<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><title>信息茧房检测报告</title><style>${style}</style></head>
<body>
<div class="sheet">${reportHTML(s).replace(/class="report-sheet/g, "")}<div class="foot">本报告由 MiniWorkBuddy 生成 · ${new Date().toLocaleString("zh-CN")}</div></div>
</body>
</html>`;

    const blob = new Blob([html], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `minibuddy-检测报告-${s.label.replace(".csv", "")}.html`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
  }

  el.startBtn.addEventListener("click", runDemo);
  el.downloadBtn.addEventListener("click", () => downloadReport(SAMPLES[currentSample]));
  el.sendBtn.addEventListener("click", sendFree);
  el.identityInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendFree();
    }
  });

  /* ================= 输入框高度拖拽 ================= */
  const inputGrip = document.querySelector(".input-grip");
  let gripDrag = null;
  inputGrip.addEventListener("pointerdown", (e) => {
    gripDrag = { startY: e.clientY, startH: el.identityInput.offsetHeight };
    inputGrip.classList.add("dragging");
    document.body.classList.add("no-select");
    try { inputGrip.setPointerCapture(e.pointerId); } catch (err) {}
    e.preventDefault();
  });
  inputGrip.addEventListener("pointermove", (e) => {
    if (!gripDrag) return;
    const dy = gripDrag.startY - e.clientY;
    el.identityInput.style.height = Math.max(58, Math.min(260, gripDrag.startH + dy)) + "px";
  });
  const endGrip = () => {
    if (!gripDrag) return;
    gripDrag = null;
    inputGrip.classList.remove("dragging");
    document.body.classList.remove("no-select");
  };
  inputGrip.addEventListener("pointerup", endGrip);
  inputGrip.addEventListener("pointercancel", endGrip);

  /* ================= 自由对话 ================= */
  function sendFree() {
    const text = el.identityInput.value.trim();
    if (!text) return;
    el.identityInput.value = "";
    pushMsg("user", text);
    if (!analyzed) {
      pushMsg("agent", "还没有检测报告可探讨——先点「开始检测」跑一份，之后我们就能就指标、心理画像和破壁方案自由聊了。");
      return;
    }
    const p = pushMsg("agent", "思考中", true);
    setTimeout(() => {
      p.classList.remove("typing");
      p.textContent = agentReply(text);
      el.chatLog.scrollTop = el.chatLog.scrollHeight;
    }, 800 + Math.random() * 900);
  }

  function pct(v) { return Math.round(v * 100) + "%"; }

  function agentReply(raw) {
    const s = SAMPLES[currentSample];
    const m = s.metrics;
    const t = raw.trim();
    const has = (...res) => res.some((r) => r.test(t));
    let reply = "";

    if (has(/感谢|谢谢|明白|好的|不错|ok|懂了/i) && !has(/怎么|为什么|多少|如何/)) {
      reply = "不客气。之后可以随时问：某个指标为什么低、破壁方案怎么落地，或者把另一份样例跑出来对比。";
    } else if (has(/重新|再跑|换|另一|均衡|对比/) && has(/数据|报告|跑|分析/)) {
      reply = "可以重新检测：在左下角切换到另一份样例，再点「开始检测」。两份数据的结论对比，正好证明 Agent 是真实在算，而不是套模板。";
    } else if (has(/雷达|六维|指标|图|得分/)) {
      const dims = [
        ["视野广度", m.entropy], ["内容多样", m.diversity], ["作者多元", 1 - m.repeat_rate],
        ["时段健康", 1 - m.night_ratio], ["学习完成", m.finish_rate], ["收藏克制", 1 - m.save_watch_gap]
      ].sort((a, b) => a[1] - b[1]);
      reply = "六维里「" + dims[0][0] + "」(" + pct(dims[0][1]) + ")是最短板，它把总判定拉到「" + s.verdict.grade + "」；最强的是「" + dims[5][0] + "」(" + pct(dims[5][1]) + ")，说明改变方向是现成的。想让某一项升上来，对应的破壁动作在报告第四部分。";
    } else if (has(/建议|方案|破壁|怎么改|怎么办|行动|如何改/)) {
      reply = "报告给了 " + s.plan.length + " 条可执行动作，性价比最高的是第 1 条：「" + s.plan[0] + "」。你可以把具体动作发给我，我帮你拆成一周内可执行的小任务。";
    } else if (has(/心理|画像|解读|本质|性格/)) {
      reply = "心理画像的核心判断：" + (s.verdict.tone === "good" ? "你的观看是主动选择而非被动吞噬，收藏与学习互相印证，属于健康循环。" : "你处在「收藏安慰」回路里——收藏带来的即时满足替代了真实学习，越收藏越焦虑、越焦虑越收藏。") + " 想打断这个回路，就从把 20% 的收藏改成「本周必看」开始。";
    } else if (has(/数据|样本|多少条|来源|真实|类型|分布/)) {
      reply = "本次用了 " + s.label + "，共 " + s.records + " 条记录。品类分布：" + Object.entries(s.category_dist).map((d) => d[0] + " " + pct(d[1])).join("、") + "。（演示环境为模拟数据，正式版接入用户导出的 CSV。）";
    } else {
      reply = "关于「" + (t.length > 18 ? t.slice(0, 18) + "…" : t) + "」，我的建议是先从报告短板入手：" + s.plan[0] + "。你也可以换个角度问我，比如指标含义、方案优先级，或让我跑另一份数据做对比。";
    }

    const prev = (has(/刚刚|刚才|上面|之前|上文/) && talkMemory.lastTopic)
      ? "\n（结合你上次问的「" + talkMemory.lastTopic + "」：「" + talkMemory.lastReply + "」）"
      : "";
    talkMemory.lastTopic = t.slice(0, 14);
    talkMemory.lastReply = reply.slice(0, 36);
    return reply + prev;
  }

  if (window.__demoSmokeTest) window.__demoSmokeTest({ SAMPLES, radarSVG, reportHTML, addStep, pushMsg });
})();