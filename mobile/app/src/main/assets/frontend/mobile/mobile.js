/* Viewsprouter · 移动端逻辑：对话 / 自动采集 / 动效进度条 / 报告 / 钥匙。 */
(function () {
  "use strict";
  var SESSION = "default";
  var chatEl = document.getElementById("chat");
  var msgEl = document.getElementById("msg");
  var btnSend = document.getElementById("btnSend");
  var busy = false;
  var pendingTask = null;

  function $(id) { return document.getElementById(id); }

  /* ---------- 动效进度条：持续缓动，永不真停 ---------- */
  var prog = { pct: 0, target: 0, cap: 70, active: false, timer: null, label: "" };

  function progRender() {
    var p = Math.min(100, prog.pct);
    $("progressBar").style.width = p.toFixed(1) + "%";
    $("progressText").textContent = Math.round(p) + "%  ·  " + prog.label;
  }
  function progTick() {
    if (!prog.active) return;
    if (prog.pct < prog.cap - 0.3) {
      prog.pct += Math.max(0.12, (prog.target - prog.pct) * 0.055 + 0.07);
      if (prog.pct > prog.cap) prog.pct = prog.cap;
      prog.target = Math.min(prog.cap, prog.target + 0.1);   // 目标持续抬升→一直动
    }
    progRender();
  }
  function progStart(label, cap) {
    prog.label = label; prog.cap = cap;
    $("progressWrap").classList.remove("hidden");
    $("progressBar").classList.remove("done", "error");
    if (prog.pct < 6) prog.pct = 6;
    if (prog.target < prog.pct) prog.target = prog.pct;
    prog.active = true;
    if (!prog.timer) prog.timer = setInterval(progTick, 130);
    progRender();
  }
  function progStage(cap, label) {
    prog.cap = Math.max(prog.cap, cap);
    if (label) prog.label = label;
    if (!prog.active) progStart(label || prog.label, cap);
    progRender();
  }
  function progNudge() { prog.target = Math.min(prog.cap, prog.target + 3); }
  function progFinish() {
    prog.active = false;
    if (prog.timer) { clearInterval(prog.timer); prog.timer = null; }
    prog.pct = 100; progRender();
    $("progressBar").classList.add("done");
    setTimeout(progHide, 900);
  }
  function progFail() {
    prog.active = false;
    if (prog.timer) { clearInterval(prog.timer); prog.timer = null; }
    $("progressBar").classList.add("error");
    setTimeout(progHide, 1300);
  }
  function progHide() {
    $("progressWrap").classList.add("hidden");
    $("progressBar").classList.remove("done", "error");
    prog.pct = 0; prog.target = 0; prog.cap = 70; progRender();
  }

  /* ---------- 基础组件 ---------- */
  function bubble(cls, text, tag) {
    var d = document.createElement("div");
    d.className = "bubble " + cls;
    if (tag) { var t = document.createElement("span"); t.className = "tag"; t.textContent = tag; d.appendChild(t); }
    var span = document.createElement("span");
    span.textContent = text;
    d.appendChild(span);
    chatEl.appendChild(d);
    chatEl.scrollTop = chatEl.scrollHeight;
    return d;
  }
  function fileCard(rid, subtitle) {
    var card = document.createElement("div");
    card.className = "card-file";
    var meta = document.createElement("div");
    meta.className = "meta";
    meta.innerHTML = "<div class='title'>信息茧房检测报告</div><div>" + (subtitle || "") + "</div>";
    var btn = document.createElement("button");
    btn.className = "chip";
    btn.textContent = "查看";
    btn.onclick = function () { openReport(rid); };
    card.appendChild(meta); card.appendChild(btn);
    chatEl.appendChild(card); chatEl.scrollTop = chatEl.scrollHeight;
  }
  function openReport(rid) {
    if (!rid) return;
    $("reportFrame").src = "/api/artifact/" + rid + ".html";
    $("btnWord").href = "/api/report/" + rid + ".docx";
    $("reportOverlay").classList.remove("hidden");
  }
  $("btnCloseReport").onclick = function () {
    $("reportOverlay").classList.add("hidden");
    $("reportFrame").src = "about:blank";
  };
  function setBusy(b) { busy = b; btnSend.disabled = b; }

  /* ---------- 钥匙 ---------- */
  function showLock(show) { $("lock").classList.toggle("hidden", !show); }
  function checkKey() {
    fetch("/api/ai-status", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d.ai_ready) { showLock(false); $("statusDot").className = "dot ok"; }
        else { showLock(true); $("statusDot").className = "dot lock"; }
      })
      .catch(function () { showLock(true); });
  }
  $("provider").onchange = function () {
    $("customFields").classList.toggle("hidden", this.value !== "custom");
  };
  $("btnActivate").onclick = function () {
    var body = {
      provider: $("provider").value, key: $("keyInput").value.trim(),
      base_url: $("baseUrl").value.trim(), model: $("modelName").value.trim()
    };
    $("lockMsg").textContent = "验证中…";
    fetch("/api/activate-key", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
    }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (res) {
        if (res.j.ok) { showLock(false); $("statusDot").className = "dot ok"; bubble("agent", "钥匙已激活，开始使用吧。"); }
        else { $("lockMsg").textContent = res.j.message || "激活失败"; }
      })
      .catch(function () { $("lockMsg").textContent = "网络错误，请重试"; });
  };

  /* ---------- 采集 / 导入 ---------- */
  function bridge() { return window.__vwBridge || null; }
  function doCollect(platform) {
    var b = bridge();
    if (!b || !b.collect) { bubble("fail", "采集需在 App 内进行（当前不是 App 环境）。"); return; }
    var name = (platform === "douyin") ? "抖音" : "B站";
    bubble("step", "正在打开" + name + "，登录后会自动采集（也可手动点「开始采集」）…");
    progStart("正在打开" + name + "，等待登录…", 70);
    b.collect(platform);
  }
  $("btnCollectBili").onclick = function () { doCollect("bilibili"); };
  $("btnCollectDouyin").onclick = function () { doCollect("douyin"); };

  window.onCollectResult = function (ok, count, err) {
    if (ok) {
      var t = pendingTask || "帮我做一次信息茧房体检，并给出报告";
      pendingTask = null;
      bubble("agent", "采集完成，共 " + count + " 条记录。");
      bubble("step", "正在自动分析并生成报告…");
      setBusy(true);
      runTask(t, false);            // 采集成功后自动进入分析，进度条延续到报告
    } else {
      bubble("fail", "采集未成功：" + (err || "未知原因") + "（可重试，或用「导入记录」兜底）");
      pendingTask = null; progFail(); setBusy(false);
    }
  };

  window.onImportText = function (text) {
    fetch("/api/mobile/import-text", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: text, platform: "抖音" })
    }).then(function (r) { return r.json(); })
      .then(function (d) {
        if (d.ok) {
          var t = pendingTask || "帮我做一次信息茧房体检，并给出报告";
          pendingTask = null;
          bubble("agent", "已导入 " + d.count + " 条记录。");
          bubble("step", "正在自动分析并生成报告…");
          setBusy(true);
          runTask(t, false);
        } else { bubble("fail", d.error || "导入失败"); progFail(); setBusy(false); }
      }).catch(function () { progFail(); setBusy(false); });
  };

  $("btnImport").onclick = function () {
    var b = bridge();
    if (!b || !b.pickImportFile) { bubble("fail", "导入需在 App 内进行。"); return; }
    b.pickImportFile();
  };

  /* ---------- 对话 / 检测（无数据自动采集） ---------- */
  function detectPlatform(t) {
    if (/抖音|douyin/i.test(t)) return "douyin";
    if (/b站|bilibili|哔哩/i.test(t)) return "bilibili";
    return null;
  }
  function send() {
    if (busy) return;
    var text = msgEl.value.trim() || "帮我分析我的 B站观看记录，做一次信息茧房体检";
    msgEl.value = "";
    bubble("user", text);
    setBusy(true);
    var p = detectPlatform(text);
    if (p === "douyin") {
      var b = bridge();
      if (b && b.collect) {
        pendingTask = text;                 // 采完自动接着分析
        bubble("step", "检测到你要采集抖音，正在打开抖音…");
        progStart("正在打开抖音，等待登录…", 70);
        b.collect("douyin");
      } else {
        bubble("fail", "采集需在 App 内进行。");
        progFail(); setBusy(false);
      }
      return;
    }
    runTask(text, true);
  }
  function runTask(text, autoCollect) {
    fetch("/api/task", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ task: text, sample: "bilibili", session_id: SESSION, allow_collect: false, dialog: [] })
    }).then(function (r) {
      if (r.status === 400) {
        return r.json().then(function () {
          if (autoCollect && bridge() && bridge().collect) {
            pendingTask = text;
            bubble("step", "还没有观看记录，自动打开采集页（登录后自动采集）…");
            progStart("正在打开 B站，等待登录…", 70);
            bridge().collect("bilibili");
          } else {
            bubble("fail", "还没有观看记录，请先用「采集B站/导入记录」拿到数据再分析。");
            progFail(); setBusy(false);
          }
        });
      }
      return r.json().then(function (d) {
        if (d && d.task_id) { progStage(95, "正在分析并生成报告…"); streamTask(d.task_id); }
        else { bubble("fail", (d && d.error) || ("请求失败（" + r.status + "），请先激活钥匙或稍后重试")); progFail(); setBusy(false); }
      });
    }).catch(function () { progFail(); setBusy(false); });
  }

  function streamTask(taskId) {
    var es = new EventSource("/api/stream/" + taskId);
    es.addEventListener("agent", function (e) {
      var d = JSON.parse(e.data); if (d.message) bubble("agent", d.message);
    });
    es.addEventListener("step_end", function (e) {
      var d = JSON.parse(e.data);
      if (d.tool && d.summary) bubble("step", d.tool + "：" + d.summary);
      progNudge();
    });
    es.addEventListener("artifact", function (e) {
      var d = JSON.parse(e.data); fileCard(d.rid, d.subtitle || "");
    });
    es.addEventListener("done", function (e) {
      var d = JSON.parse(e.data);
      if (d.report_id) {
        fileCard(d.report_id, "点击预览 / 下载 Word");
        progFinish();
      } else if (d.summary && /步数上限|已有产出/.test(d.summary)) {
        // 步数用尽但没走到出报告：明确按“未完成”提示，别假装完成
        bubble("fail", d.summary + "。可能步骤不够或数据/工具有异常，请重试；若反复出现请把这条告诉我。");
        progFail();
      } else if (d.summary) {
        bubble("agent", d.summary);
        progFinish();
      } else {
        progFinish();
      }
      es.close(); setBusy(false);
    });
    es.addEventListener("failed", function (e) {
      var d = JSON.parse(e.data);
      bubble("fail", d.message || "任务失败");
      progFail();
      es.close(); setBusy(false);
    });
    es.onerror = function () { progFail(); es.close(); setBusy(false); };
  }

  btnSend.onclick = send;
  msgEl.addEventListener("keydown", function (e) { if (e.key === "Enter") send(); });

  /* ---------- 启动 ---------- */
  checkKey();
  fetch("/api/reports?session_id=" + SESSION, { cache: "no-store" })
    .then(function (r) { return r.json(); })
    .then(function (d) {
      var items = (d && d.items) || [];
      if (items.length) {
        bubble("agent", "找到 " + items.length + " 份历史报告，最近一份：");
        fileCard(items[0].rid, items[0].label + " · 分数 " + (items[0].score == null ? "-" : items[0].score));
      } else {
        bubble("agent", "欢迎使用 Viewsprouter。直接说「帮我分析」，没有数据会自动打开 B站并在登录后自动采集；也可先「采集B站」或「导入记录」。");
      }
    }).catch(function () {});
})();