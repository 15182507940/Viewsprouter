/* Viewsprouter 信息茧房检测 Agent 前端
 * 有后端时用 SSE 接真实主循环；纯前端打开时降级 MOCK。
 */
(function () {
  "use strict";

  const ONLINE = location.protocol.startsWith("http");
  const API = "";

  const $ = (id) => document.getElementById(id);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  /* ================= IE11 上保命的请求函数 =================
     为什么单独写一个：IE11 没有 fetch，全靠补丁层的 whatwg-fetch。
     补丁这一步一旦没加载成功（打包顺序、缓存、任何一处早期脚本报错），
     fetch 就是 undefined —— 请求根本发不出去，界面只会停在「0%」，
     而且报错被 async 吞掉，看上去像程序死了。这里用 IE 原生就有的
     XMLHttpRequest 直接发，不依赖任何 polyfill：只要页面能打开就发得出去。
     统一返回 { ok, status, data }，调用方不用再碰 Promise 细节。 */
  function httpJSON(method, url, body, timeoutMs) {
    return new Promise((resolve, reject) => {
      let xhr;
      try {
        xhr = new XMLHttpRequest();
      } catch (e) {
        reject(new Error("浏览器不支持 XMLHttpRequest"));
        return;
      }
      xhr.open(method, url, true);
      if (body !== undefined && body !== null) {
        xhr.setRequestHeader("Content-Type", "application/json");
      }
      xhr.setRequestHeader("Cache-Control", "no-cache");
      try {
        xhr.timeout = timeoutMs || 45000;   // IE11 支持 xhr.timeout
      } catch (e) { /* 老 IE 不支持也不致命，下面的 onerror 还会兜 */ }
      const done = () => {
        if (xhr.readyState !== 4) return;
        let data = null;
        try {
          data = xhr.responseText ? JSON.parse(xhr.responseText) : null;
        } catch (e) { data = null; }
        // 4xx/5xx 也 resolve：调用方需要读后端写的 message，而不是只看到「网络错误」
        resolve({ ok: xhr.status >= 200 && xhr.status < 300, status: xhr.status, data });
      };
      xhr.onreadystatechange = done;
      xhr.onerror = () => reject(new Error("网络请求失败（后端没起来或端口被占）"));
      xhr.ontimeout = () => reject(new Error("请求超时"));
      try {
        xhr.send(body === undefined || body === null ? null : JSON.stringify(body));
      } catch (e) {
        reject(e);
      }
    });
  }
  window.__vpHttpJSON = httpJSON;   // 出错横幅/手动排查时可以用

  /* ================= 多服务商选择 =================
     底层是 OpenAI 兼容协议，DeepSeek / 北邮校内网关 / 任意自定义地址都能接。
     预设与后端 app.py 的 LLM_PROVIDERS 一致；启动后异步拉 /api/llm-providers
     覆盖，避免以后加服务商要改两处。 */
  const PROVIDER_PRESETS = {
    // models 里必须是 /chat/completions 认的模型 ID（网关按 ID 鉴权）。
    // 北邮网关键的是 deepseek-v4-flash，界面显示友好名、提交仍用 ID。
    deepseek: { label: "DeepSeek 官方", models: ["deepseek-chat", "deepseek-reasoner"], model_labels: {} },
    bupt: { label: "北邮 AI 网关（校内）", models: ["deepseek-v4-flash"],
            model_labels: { "deepseek-v4-flash": "DeepSeek V4 Flash（推荐）" } },
    custom: { label: "自定义（OpenAI 兼容）", models: [], model_labels: {} },
  };
  let providerPresets = PROVIDER_PRESETS;
  fetch(API + "/api/llm-providers", { cache: "no-store" })
    .then((r) => r.json())
    .then((d) => {
      if (!d || !d.ok || !Array.isArray(d.providers)) return;
      const map = {};
      d.providers.forEach((p) => {
        map[p.id] = { label: p.label, models: p.models || [], base: p.base,
                      model_labels: p.model_labels || {} };
      });
      if (d.custom_label) map.custom = { label: d.custom_label, models: [], model_labels: {} };
      providerPresets = map;
      document.querySelectorAll(".provider-select").forEach((sel) => paintModels(sel));
    })
    .catch(() => {});

  function paintModels(selectEl) {
    if (!selectEl) return;
    const pid = selectEl.value;
    const box = selectEl.closest(".provider-box") || selectEl.parentElement;
    const modelSel = box && box.querySelector(".model-select");
    const customWrap = box && box.querySelector(".custom-fields");
    if (customWrap) customWrap.hidden = pid !== "custom";
    if (!modelSel) return;
    const preset = providerPresets[pid] || {};
    const list = preset.models || [];
    const labels = preset.model_labels || {};
    modelSel.innerHTML = "";
    if (list.length) {
      list.forEach((m) => {
        const o = document.createElement("option");
        o.value = m; o.textContent = labels[m] || m;  // 显示友好名，提交用真实 ID
        modelSel.appendChild(o);
      });
      modelSel.hidden = false;
      if (customWrap) {
        const mi = customWrap.querySelector(".custom-model");
        if (mi) mi.hidden = true;
      }
    } else {
      modelSel.hidden = true;
      if (customWrap) {
        const mi = customWrap.querySelector(".custom-model");
        if (mi) mi.hidden = false;
      }
    }
  }

  function collectProvider(prefix) {
    const psel = $(prefix + "ProviderSelect");
    const pid = psel ? psel.value : "deepseek";
    const box = psel ? (psel.closest(".provider-box") || psel.parentElement) : null;
    const modelSel = box && box.querySelector(".model-select");
    const customWrap = box && box.querySelector(".custom-fields");
    let model = modelSel && !modelSel.hidden ? modelSel.value : "";
    let base = "";
    if (pid === "custom" && customWrap) {
      const bu = customWrap.querySelector(".custom-base");
      const cm = customWrap.querySelector(".custom-model");
      base = bu ? bu.value.trim() : "";
      model = cm ? cm.value.trim() : "";
    }
    return { provider: pid, base_url: base, model: model };
  }

  document.querySelectorAll(".provider-select").forEach((sel) => {
    sel.addEventListener("change", () => paintModels(sel));
    paintModels(sel);
  });

  /* 「📂 钥匙」可见反馈。
     os.startfile 打开的 Explorer 常被浏览器盖住（后台 pythonw 不抢焦点），
     而原实现成功时零提示、失败只写 btn.title（要悬停才看得见），
     用户点完毫无变化就会以为「按钮打不开」。这里无论成败都给一条带路径的浮层。 */
  function showKeyToast(ok, path, msg) {
    const old = document.getElementById("keyToast");
    if (old) old.remove();
    const fallback = "%APPDATA%\\Viewsprouter";
    const box = document.createElement("div");
    box.id = "keyToast";
    box.className = "key-toast" + (ok ? "" : " err");

    const head = document.createElement("div");
    head.className = "key-toast-h";
    const title = document.createElement("span");
    title.textContent = ok ? "已在本机打开钥匙目录" : "没能自动打开";
    const close = document.createElement("button");
    close.type = "button";
    close.className = "key-toast-x";
    close.setAttribute("aria-label", "关闭");
    close.textContent = "×";
    close.onclick = () => box.remove();
    head.appendChild(title);
    head.appendChild(close);

    const tip = document.createElement("div");
    tip.className = "key-toast-p";
    tip.textContent = ok
      ? "窗口可能被浏览器挡住了，看一眼任务栏的资源管理器图标；也可以按 Win + R 粘贴下面路径回车。"
      : (msg || "连不上后端") + " 可以按 Win + R 粘贴下面路径回车手动打开。";

    const row = document.createElement("div");
    row.className = "key-toast-row";
    const inp = document.createElement("input");
    inp.className = "key-toast-path";
    inp.readOnly = true;
    inp.value = path || fallback;
    const cp = document.createElement("button");
    cp.type = "button";
    cp.className = "key-toast-cp";
    cp.textContent = "复制路径";
    cp.onclick = () => {
      inp.select();
      try { document.execCommand("copy"); } catch (e) { /* 旧接口失败走 clipboard */ }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(inp.value).catch(() => {});
      }
      cp.textContent = "已复制";
      setTimeout(() => { cp.textContent = "复制路径"; }, 1600);
    };
    row.appendChild(inp);
    row.appendChild(cp);

    box.appendChild(head);
    box.appendChild(tip);
    box.appendChild(row);
    document.body.appendChild(box);
    setTimeout(() => { if (box.parentNode) box.remove(); }, 12000);
  }

  /* ================= 钥匙管理面板 =================
     点左栏「API 钥匙」打开软件内的页面：看当前钥匙（脱敏）、换钥匙、重新检测。
     不再把用户丢进资源管理器；那个降级成面板里的一个次要按钮。
     后端 /api/key-info 只回脱敏串与路径，页面永远拿不到完整 key。 */
  const keyPanel = (function () {
    const panel = $("keyPanel");
    const noop = { open: function () {}, close: function () {}, refresh: function () {} };
    if (!panel) return noop;

    const state = $("keyState"), stateTitle = $("keyStateTitle"), stateSub = $("keyStateSub");
    const masked = $("keyMasked"), source = $("keySource"), pathEl = $("keyPath");
    const providerEl = $("keyProvider"), modelEl = $("keyModel");
    const input = $("keyNewInput"), saveBtn = $("keySaveBtn"), saveMsg = $("keySaveMsg");
    const toggleBtn = $("keyToggleShow");
    let currentPath = "";

    function setMsg(text, ok) {
      saveMsg.textContent = text || "";
      saveMsg.className = "key-msg" + (ok ? " ok" : "");
    }

    async function refresh() {
      try {
        const r = await fetch(API + "/api/key-info", { cache: "no-store" });
        const d = await r.json();
        if (!d || !d.ok) throw new Error("bad response");
        currentPath = d.key_path || d.key_path_hint || "";
        masked.textContent = d.masked || "未配置";
        source.textContent = d.source || "—";
        pathEl.textContent = currentPath || "—";
        if (providerEl) providerEl.textContent = d.provider_label || "—";
        if (modelEl) modelEl.textContent = d.model || "—";
        // 让下拉反映当前生效的服务商/模型（只显示，不覆盖用户正在输入的新 key）
        const curSel = $("keyProviderSelect");
        if (curSel && d.provider) {
          curSel.value = d.provider;
          paintModels(curSel);
          const cbox = curSel.closest(".provider-box") || curSel.parentElement;
          const ms = cbox && cbox.querySelector(".model-select");
          if (ms && d.model && [...ms.options].some((o) => o.value === d.model)) ms.value = d.model;
        }
        const ready = !!d.ai_ready;
        state.classList.toggle("is-off", !ready);
        stateTitle.textContent = d.mock ? "本地演示模式（无需钥匙）"
          : (ready ? "已接入，功能可用" : "还没有钥匙，功能已锁定");
        stateSub.textContent = ready
          ? "钥匙只保存在这台电脑，页面上不会显示完整内容"
          : "在下面选服务商、粘贴 API key 即可激活";
      } catch (e) {
        // 后端还是旧进程时没有 /api/key-info：退到老接口 /api/ai-status，
        // 至少把「有没有钥匙」显示出来，并提示重启一次才能看脱敏信息。
        try {
          const r2 = await fetch(API + "/api/ai-status", { cache: "no-store" });
          const d2 = await r2.json();
          const ready = !!(d2 && d2.ai_ready);
          state.classList.toggle("is-off", !ready);
          stateTitle.textContent = ready ? "已接入，功能可用" : "还没有钥匙，功能已锁定";
          stateSub.textContent = "重启一次软件后，这里会显示脱敏钥匙与存放路径";
          masked.textContent = "重启后可见";
          source.textContent = "本机钥匙文件";
          pathEl.textContent = (d2 && d2.key_path_hint) || "%APPDATA%\\Viewsprouter\\key.env";
          currentPath = pathEl.textContent;
        } catch (e2) {
          state.classList.add("is-off");
          stateTitle.textContent = "连不上本机服务";
          stateSub.textContent = "请确认软件是由 启动.vbs / 启动.bat 打开的";
          masked.textContent = "—";
          source.textContent = "—";
          pathEl.textContent = "%APPDATA%\\Viewsprouter\\key.env";
          currentPath = pathEl.textContent;
        }
      }
    }

    function open() {
      panel.hidden = false;
      setMsg("");
      input.value = "";
      input.type = "password";
      toggleBtn.textContent = "显示";
      refresh();
    }
    function close() { panel.hidden = true; }

    panel.addEventListener("click", (e) => {
      if (e.target && e.target.hasAttribute && e.target.hasAttribute("data-key-close")) close();
    });
    document.addEventListener("keydown", (e) => {
      if (!panel.hidden && e.key === "Escape") { e.preventDefault(); close(); }
    });
    $("keyRefreshBtn").addEventListener("click", refresh);
    toggleBtn.addEventListener("click", () => {
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      toggleBtn.textContent = show ? "隐藏" : "显示";
    });

    async function save() {
      const key = input.value.trim();
      if (!key) { setMsg("请先粘贴新的 API key"); input.focus(); return; }
      saveBtn.disabled = true;
      setMsg("正在向所选服务商验证…（几秒钟）");
      try {
        const r = await fetch(API + "/api/activate-key", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify(Object.assign({ key }, collectProvider("key"))),
        });
        const d = await r.json().catch(() => null);
        if (r.ok && d && d.ok && d.ai_ready) {
          setMsg("验证通过，已保存并生效", true);
          input.value = "";
          await refresh();
          // 原本是锁死页时，刷新整页让启动检查重新判定并解锁
          if ($("aiLockOverlay")) setTimeout(() => location.reload(), 900);
        } else {
          setMsg((d && d.message) || "验证未通过，原有钥匙未改动");
        }
      } catch (e) {
        setMsg("连不上本机服务，请确认软件正常启动");
      } finally {
        saveBtn.disabled = false;
      }
    }
    saveBtn.addEventListener("click", save);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); save(); }
    });

    $("keyReloadBtn").addEventListener("click", async () => {
      setMsg("正在重新检测本机钥匙文件…");
      try {
        const r = await fetch(API + "/api/reload-key", { method: "POST" });
        const d = await r.json().catch(() => null);
        setMsg((d && d.message) || "检测完成", !!(d && d.ai_ready));
        await refresh();
        if (d && d.ai_ready && $("aiLockOverlay")) setTimeout(() => location.reload(), 900);
      } catch (e) { setMsg("连不上本机服务"); }
    });

    $("keyOpenFolderBtn").addEventListener("click", async () => {
      const fallback = "%APPDATA%\\Viewsprouter";
      try {
        const r = await fetch(API + "/api/open-key-folder", { method: "POST" });
        const d = await r.json().catch(() => null);
        showKeyToast(!!(d && d.ok), (d && d.path) || currentPath || fallback,
                     (d && d.message) || "");
      } catch (e) { showKeyToast(false, currentPath || fallback, "连不上后端"); }
    });

    $("keyCopyPathBtn").addEventListener("click", (e) => {
      const text = currentPath || pathEl.textContent;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).catch(() => {});
      }
      const b = e.currentTarget, old = b.textContent;
      b.textContent = "已复制";
      setTimeout(() => { b.textContent = old; }, 1600);
    });

    $("keyClearBtn").addEventListener("click", async () => {
      if (!window.confirm("确定移除这台电脑上的 API 钥匙吗？移除后会回到启动检查页，需要重新填钥匙。")) return;
      try {
        const r = await fetch(API + "/api/clear-key", { method: "POST" });
        const d = await r.json().catch(() => null);
        if (!r.ok || !d || !d.ok) {
          setMsg((d && d.message) || "移除失败：后端未更新，请重启软件后重试");
          return;
        }
        setMsg(d.message || "已移除", true);
        await refresh();
        setTimeout(() => location.reload(), 900);
      } catch (e) { setMsg("连不上本机服务"); }
    });

    // 投屏 / 直达：地址后加 #key 即可直接打开面板
    if (location.hash === "#key") open();
    window.addEventListener("hashchange", () => { if (location.hash === "#key") open(); });

    return { open: open, close: close, refresh: refresh };
  })();

  /* ================= Skill 插件库面板 =================
     左栏「能力 → Skill 插件库」进入。清单来自 /api/skills：
     分类筛选 / 搜索 / 开关 / 重新扫描 / 试一下 / 插件目录。
     开关写用户目录状态文件，下次对话生效——面板上明确说明，不骗用户「立即」。 */
  const skillPanel = (function () {
    const panel = $("skillPanel");
    const noop = { open: function () {}, close: function () {}, isOpen: function () { return false; } };
    if (!panel) return noop;

    const grid = $("skGrid"), empty = $("skEmpty"), countEl = $("skCount");
    const search = $("skSearch"), dirEl = $("skPluginDir");
    let items = [], cat = "全部", kw = "";

    const CAT_ICON = { "数据": "数", "分析": "析", "生成": "成", "交互": "互", "其他": "技" };
    const CAT_COLOR = {
      "数据": ["#e6f1fb", "#185fa5"], "分析": ["#eeedfe", "#534ab7"],
      "生成": ["#e1f5ee", "#0f6e56"], "交互": ["#faeeda", "#854f0b"],
      "其他": ["#f1efE8", "#5f5e5a"],
    };

    function esc(s) {
      return String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
        ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    }

    function render() {
      if (!grid) return;
      const q = kw.trim().toLowerCase();
      const show = items.filter((x) => {
        if (cat !== "全部" && x.category !== cat) return false;
        if (!q) return true;
        return ((x.display_name || "") + " " + (x.name || "") + " " + (x.description || ""))
          .toLowerCase().indexOf(q) >= 0;
      });
      if (empty) empty.hidden = show.length > 0;
      grid.innerHTML = show.map((x) => {
        const col = CAT_COLOR[x.category] || CAT_COLOR["其他"];
        const tags = [
          '<span class="sk-chip">' + esc(x.category) + "</span>",
          x.core ? '<span class="sk-chip core">核心 · 锁定</span>' : "",
          x.external ? '<span class="sk-chip ext">外部插件</span>' : "",
          x.enabled ? "" : '<span class="sk-chip off">已关闭</span>',
        ].filter(Boolean).join("");
        const canTry = x.name !== "make_report";
        return '<div class="sk-card-item' + (x.enabled ? "" : " is-off") + '">' +
          '<div class="sk-ci-top">' +
            '<span class="sk-ci-icon" style="background:' + col[0] + ';color:' + col[1] + '">' +
              esc(CAT_ICON[x.category] || "技") + "</span>" +
            '<span class="sk-ci-name" title="' + esc(x.name) + '">' + esc(x.display_name) + "</span>" +
            '<button type="button" class="sk-switch' + (x.enabled ? " on" : "") + '"' +
              (x.core ? " disabled" : "") + ' data-sk-name="' + esc(x.name) + '"' +
              ' data-sk-en="' + (x.enabled ? "1" : "0") + '"' +
              ' title="' + (x.core ? "核心技能不可关闭" : (x.enabled ? "点击关闭" : "点击启用")) + '">' +
              "<i></i></button>" +
          "</div>" +
          '<p class="sk-ci-desc">' + esc(x.description) + "</p>" +
          '<div class="sk-ci-tags">' + tags +
            (canTry ? '<button type="button" class="sk-ci-try" data-sk-try="' + esc(x.name) +
              '">试一下</button>' : "") +
          "</div>" +
        "</div>";
      }).join("");
      if (countEl) {
        const on = items.filter((x) => x.enabled).length;
        countEl.textContent = "共 " + items.length + " 个技能 · 已启用 " + on + " 个";
      }
    }

    async function load(url) {
      try {
        const r = await fetch(url, { cache: "no-store" });
        const d = await r.json();
        if (!d || !d.ok) throw new Error("bad response");
        items = d.items || [];
        if (dirEl) dirEl.textContent = d.plugin_dir || "—";
        render();
      } catch (e) {
        if (countEl) countEl.textContent = "读不到技能清单，请重启软件后重试";
      }
    }
    function refresh() { load(API + "/api/skills"); }

    function open() {
      panel.hidden = false;
      if (window.__vwPush && !window.__vwPopNav) window.__vwPush("skill");
      refresh();
    }
    function close() {
      panel.hidden = true;
      // 点 × / 遮罩关闭时，如果 history 还停在 skill，退一步回到下面的视图，
      // 否则下次按浏览器返回会莫名其妙把面板又弹出来。
      try {
        if (window.history && history.state && history.state.vw === "skill") history.back();
      } catch (e) { /* 忽略 */ }
    }
    function isOpen() { return !panel.hidden; }

    panel.addEventListener("click", async (e) => {
      const t = e.target;
      if (!t) return;
      if (t.hasAttribute && t.hasAttribute("data-sk-close")) { close(); return; }

      // 分类 tab
      if (t.classList && t.classList.contains("sk-tab")) {
        cat = t.getAttribute("data-cat") || "全部";
        Array.prototype.forEach.call(panel.querySelectorAll(".sk-tab"), (b) =>
          b.classList.toggle("on", b === t));
        render();
        return;
      }
      // 开关
      const sw = t.closest ? t.closest(".sk-switch") : null;
      if (sw && !sw.disabled) {
        sw.disabled = true;
        const name = sw.getAttribute("data-sk-name");
        const enable = sw.getAttribute("data-sk-en") !== "1";
        try {
          const r = await fetch(API + "/api/skills/toggle", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name: name, enabled: enable }),
          });
          const d = await r.json();
          if (!d.ok) throw new Error(d.error || "操作失败");
          const hit = items.filter((x) => x.name === name)[0];
          if (hit) hit.enabled = enable;
          render();
        } catch (err) {
          sw.disabled = false;
          if (countEl) countEl.textContent = "开关失败：" + (err.message || "请重试");
        }
        return;
      }
      // 重新扫描
      if (t.closest && t.closest("#skRescan")) {
        const btn = t.closest("#skRescan");
        btn.disabled = true; btn.textContent = "扫描中…";
        await load(API + "/api/skills/rescan");
        btn.disabled = false; btn.textContent = "↻ 重新扫描";
        return;
      }
      // 试一下
      const tryBtn = t.closest ? t.closest("[data-sk-try]") : null;
      if (tryBtn) {
        const name = tryBtn.getAttribute("data-sk-try");
        const hit = items.filter((x) => x.name === name)[0] || {};
        const args = {};
        (hit.parameters || []).forEach((p) => {
          // 只给「今日一破」这类零/少参数技能自动填值；其余留空由工具兜底
          if (p === "mode") args[p] = "today";
        });
        tryBtn.disabled = true;
        try {
          const r = await fetch(API + "/api/skills/try", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name: name, args: args }),
          });
          const d = await r.json();
          if (typeof pushMsg === "function") {
            pushMsg("agent", (d.ok ? "🧩 " : "⚠️ ") + (d.summary || d.error || "试跑结束"));
          }
        } catch (err) {
          if (typeof pushMsg === "function") pushMsg("agent", "⚠️ 试跑失败：" + (err.message || ""));
        }
        tryBtn.disabled = false;
        return;
      }
    });

    if (search) search.addEventListener("input", () => { kw = search.value || ""; render(); });
    const howBtn = $("skHow"), howBox = $("skHowBox");
    if (howBtn && howBox) howBtn.addEventListener("click", () => {
      howBox.open = !howBox.open;
    });
    document.addEventListener("keydown", (e) => {
      if (isOpen() && e.key === "Escape") { e.preventDefault(); close(); }
    });

    return { open: open, close: close, isOpen: isOpen, refresh: refresh };
  })();
  window.__vwSkillOpen = function () { skillPanel.open(); };
  window.__vwSkillClose = function () { skillPanel.close(); };
  window.__vwSkillIsOpen = function () { return skillPanel.isOpen(); };

  /* ================= 多智能体协作面板 =================
     左栏「能力 → 多智能体协作」进入。四个角色（拆解/侦察/执行/评审）接力，
     SSE 的 role 事件驱动状态卡（待命→进行中→已完成）与交接卡列表。
     数据只存在本页内存：刷新即清空，这是过程展示，不是历史库。 */
  const agentPanel = (function () {
    const panel = $("agentsPanel");
    const noop = { open: function () {}, close: function () {}, isOpen: function () { return false; },
                   onEvent: function () {}, reset: function () {} };
    if (!panel) return noop;

    const detail = $("agDetail"), countEl = $("agCount");
    const ROLES = {
      planner: { label: "拆解员", desc: "把一句话拆成可执行的步骤" },
      scout:   { label: "侦察员", desc: "看真实指标，决定该往哪几个方向破茧" },
      executor:{ label: "执行员", desc: "逐步调用工具，把真实结果回灌上下文" },
      reviewer:{ label: "评审员", desc: "报告出来后按三条判据自审一次" },
    };
    let selected = "planner";
    let states = { planner: "idle", scout: "idle", executor: "idle", reviewer: "idle" };
    let handoffs = [];

    function esc(s) {
      return String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
        ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    }

    function paintStates() {
      Object.keys(ROLES).forEach((r) => {
        const node = panel.querySelector('[data-ag-state="' + r + '"]');
        if (!node) return;
        const st = states[r];
        node.textContent = st === "running" ? "进行中" : st === "done" ? "已完成" : "待命";
        node.className = "ag-state" + (st === "idle" ? "" : " " + st);
      });
      Array.prototype.forEach.call(panel.querySelectorAll(".ag-role"), (b) =>
        b.classList.toggle("on", b.getAttribute("data-ag-role") === selected));
    }

    function paintDetail() {
      if (!detail) return;
      const mine = handoffs.filter((h) => h.role === selected);
      if (!mine.length) {
        detail.innerHTML = '<div class="ag-empty">' + esc(ROLES[selected].desc)
          + '<br><span style="font-size:11px;color:#cbd5e1">这一轮还没有它的交接记录</span></div>';
        return;
      }
      detail.innerHTML = mine.map((h) => {
        const tag = h.ok === true ? '<span class="ag-tag ok">通过</span>'
          : h.ok === false ? '<span class="ag-tag no">未通过</span>' : "";
        const lines = (h.lines || []).map((x) => "<li>" + esc(x) + "</li>").join("");
        return '<div class="ag-handoff ' + esc(h.role) + '">' +
          '<div class="ag-hd-top"><span class="ag-hd-role">' + esc(ROLES[h.role].label) + ' 交接</span>' +
          (h.model ? '<span class="ag-hd-model">' + esc(h.model) + '</span>' : "") +
          (h.ms ? '<span class="ag-hd-time">' + h.ms + 'ms</span>' : "") + tag
          + '<span class="ag-hd-time">' + esc(h.time || "") + "</span></div>" +
          (h.note ? '<p class="ag-hd-note">' + esc(h.note) + "</p>" : "") +
          (lines ? '<ul class="ag-hd-list">' + lines + "</ul>" : "") +
          "</div>";
      }).join("");
      detail.scrollTop = detail.scrollHeight;
    }

    function paint() { paintStates(); paintDetail(); }

    function markRunning(role) {
      if (!(role in states)) return;
      states[role] = "running";
      // 后端只推 scout/reviewer 两种角色事件，拆解员/执行员没有独立的 start/done。
      // 这里按流水线顺序推断，但绝不把任何角色留在「进行中」：
      // 侦察员开工 = 拆解已完成、执行员接手；其余收尾由 finish() 统一收敛。
      if (role === "scout") {
        if (states.planner === "idle") states.planner = "done";
        if (states.executor === "idle") states.executor = "running";
      }
      paint();
    }

    // 任务结束（done/failed/error）时把所有还亮着的角色收敛掉，
    // 避免「执行员」这类没有独立完成事件的角色永远停在「进行中」。
    // 已经在手的交接记录保留，只改状态标签。
    function finish() {
      let changed = false;
      Object.keys(states).forEach((r) => {
        if (states[r] === "running") { states[r] = "done"; changed = true; }
      });
      if (changed) paint();
    }

    function addHandoff(role, payload) {
      if (!(role in states)) return;
      states[role] = "done";
      handoffs.push({
        role: role,
        note: payload.note || payload.why || "",
        lines: payload.directions || payload.issues || [],
        ok: typeof payload.ok === "boolean" ? payload.ok
          : (typeof payload.pass === "boolean" ? payload.pass : null),
        ms: payload.elapsed_ms || 0,
        model: payload.model || "",
        time: new Date().toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" }),
      });
      if (countEl) {
        const models = [];
        handoffs.forEach((h) => { if (h.model && models.indexOf(h.model) < 0) models.push(h.model); });
        countEl.textContent = "已记录 " + handoffs.length + " 次交接 · 一把 key "
          + (models.length ? "· " + models.length + " 个模型（" + models.join(" / ") + "）" : "· 顺序协作")
          + " · 评审失败自动放行";
      }
      selected = role;   // 谁刚交接完，详情就切到谁——跟着流水线走
      paint();
    }

    function onEvent(d) {
      if (!d || !d.role) return;
      if (d.phase === "start") markRunning(d.role);
      else if (d.phase === "done") addHandoff(d.role, d);
    }

    function reset() {
      states = { planner: "idle", scout: "idle", executor: "idle", reviewer: "idle" };
      handoffs = [];
      selected = "planner";
      if (countEl) countEl.textContent = "共用一把 key · 顺序协作 · 评审失败自动放行";
      paint();
    }

    function open() {
      panel.hidden = false;
      if (window.__vwPush && !window.__vwPopNav) window.__vwPush("agents");
      paint();
    }
    function close() {
      panel.hidden = true;
      try {
        if (window.history && history.state && history.state.vw === "agents") history.back();
      } catch (e) {}
    }
    function isOpen() { return !panel.hidden; }

    panel.addEventListener("click", (e) => {
      const t = e.target;
      if (!t) return;
      if (t.closest("[data-ag-close]")) { close(); return; }
      const rb = t.closest ? t.closest(".ag-role") : null;
      if (rb) { selected = rb.getAttribute("data-ag-role") || "planner"; paint(); return; }
      if (t.closest && t.closest("#agReset")) { reset(); return; }
    });
    document.addEventListener("keydown", (e) => {
      if (isOpen() && e.key === "Escape") { e.preventDefault(); close(); }
    });

    return { open: open, close: close, isOpen: isOpen, onEvent: onEvent, reset: reset, finish: finish };
  })();
  window.__vwAgentsOpen = function () { agentPanel.open(); };
  window.__vwAgentsClose = function () { agentPanel.close(); };
  window.__vwAgentsIsOpen = function () { agentPanel.isOpen(); };
  window.__vwAgentEvent = function (d) { agentPanel.onEvent(d); };
  window.__vwAgentsFinish = function () { agentPanel.finish(); };

  const el = {
    chatLog: $("chatLog"), identityInput: $("identityInput"), startBtn: $("startBtn"),
    timeline: $("timeline"), timelineEmpty: $("timelineEmpty"), stepCount: $("stepCount"),
    sendBtn: $("sendBtn"), reportArea: $("reportArea"), downloadBtn: $("downloadBtn"),
    downloadWordBtn: $("downloadWordBtn"),
    expandReportBtn: $("expandReportBtn"), openReportBtn: $("openReportBtn"),
    reportPick: $("reportPick"), clearDataBtn: $("clearDataBtn"),
    statusText: $("statusText"), statusDot: document.querySelector(".status-dot"),
    modeBadge: $("modeBadge"), startHint: $("startHint"), intakeHint: $("intakeHint"),
    reportCol: $("reportCol"), quickReplies: $("quickReplies"), skipIntake: $("skipIntake"),
    fileInput: $("fileInput"), uploadBtn: $("uploadBtn"), fileList: $("fileList"), dropZone: $("dropZone"),
    cprog: $("cprog"), cprogTitle: $("cprogTitle"), cprogPct: $("cprogPct"),
    cprogFill: $("cprogFill"), cprogDetail: $("cprogDetail"),
    cprogCancelBtn: $("cprogCancelBtn"), cprogRetryBtn: $("cprogRetryBtn"),
    cprogDemoBtn: $("cprogDemoBtn"),
    keyFolderBtn: $("keyFolderBtn"),
    historyBtn: $("historyBtn"), historyMenu: $("historyMenu"),
    historyList: $("historyList"), historyCount: $("historyCount"),
    historyRefreshBtn: $("historyRefreshBtn"),
  };
  let pendingFiles = [];

  if (ONLINE) {
    el.modeBadge.textContent = "已连接";
    fetch(API + "/api/task", { method: "OPTIONS" }).catch(() => {});
    // 关闭浏览器 → 后端退出（2026-11-17 重做，治「刷新就断连」）：
    // 加载即报到 + 每 4 秒心跳（都带 ts）；卸载时 sendBeacon 报 shutdown。
    // 后端只认「更新的 ts」，所以刷新时旧页面迟到的 shutdown 会被忽略 → 不再误杀服务。
    const _alivePing = () => {
      fetch(API + "/api/alive?ts=" + Date.now(), { method: "POST", keepalive: true }).catch(() => {});
    };
    _alivePing();
    setInterval(_alivePing, 4000);
    // 页面从后台切回时立刻补一次心跳：浏览器会把后台标签页的 setInterval
    // 节流甚至冻结，回到前台先报一声，后端就能马上确认「页面还活着」。
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") _alivePing();
    });
    window.addEventListener("pagehide", () => {
      navigator.sendBeacon(API + "/api/shutdown?ts=" + Date.now());
    });
    initDeskBtn();
  } else {
    el.modeBadge.textContent = "离线预览";
  }

  /* ================= 启动钥匙检查：没有 API 就全锁死 =================
     遮罩在 index.html 里默认可见（不依赖本文件是否加载成功）。这里只在
     后端 /api/ai-status 明确返回 ai_ready=true 时才解锁，任何异常都保持锁死。
     锁死页里也可以直接填 key：走 /api/activate-key 先验证后解锁。
     后端 before_request 另有一道独立拦截，删掉 DOM 也调不动 /api/*。 */
  (function initAiGate() {
    const overlay = $("aiLockOverlay");
    const appEl = document.querySelector(".app");
    if (!overlay) return;
    let unlocked = false;

    // 解锁动作：解锁成功（启动检查通过 / 填 key 激活成功）共用这一段
    const unlockUi = () => {
      unlocked = true;
      if (el.modeBadge) el.modeBadge.textContent = "已连接";
      if (appEl) {
        appEl.removeAttribute("inert");
        appEl.removeAttribute("aria-hidden");
        appEl.style.pointerEvents = "";
        appEl.style.userSelect = "";
      }
      overlay.remove();
    };

    const lockNow = () => {
      if (appEl) {
        appEl.setAttribute("inert", "");           // 整块界面不可聚焦、不可点击
        appEl.setAttribute("aria-hidden", "true");
        appEl.style.pointerEvents = "none";
        appEl.style.userSelect = "none";
      }
      if (el.modeBadge) el.modeBadge.textContent = "未接入 API";
      // 遮罩本身没有任何关闭入口；这里再挡掉 ESC / 回车 / 空格，避免误以为能关。
      // 例外：事件源在激活表单里（输入框/按钮）要放行，否则回车提交会被这里拦死。
      window.addEventListener("keydown", (e) => {
        if (unlocked) return;
        const t = e.target;
        // 钥匙管理面板打开时，回车提交 / Esc 关闭不能被启动检查拦掉
        const inKeyPanel = !!(t && t.closest && t.closest("#keyPanel"));
        const inForm = inKeyPanel || !!(t && (t.id === "aiKeyInput" || t.id === "aiKeySubmit" ||
                                t.id === "aiKeyOpenFolder" || t.id === "aiKeyReload"));
        if (!inForm && (e.key === "Escape" || e.key === "Enter" || e.key === " ")) {
          e.preventDefault();
          e.stopPropagation();
        }
      }, true);
    };
    lockNow();

    // 防 F12 手动删遮罩：被移走就立刻放回去（后端仍独立锁着，双保险）
    try {
      new MutationObserver(() => {
        if (!unlocked && overlay.parentNode !== document.body) {
          document.body.insertBefore(overlay, document.body.firstChild);
        }
      }).observe(document.body, { childList: true });
    } catch (e) { /* 老浏览器不支持就只靠后端拦截 */ }

    if (!ONLINE) return;                 // file:// 直接打开也保持锁死

    /* ---- 弹窗内「↻ 我已放好，重新检测」：手放 key.env 后无重启解锁 ---- */
    const reloadBtn = $("aiKeyReload"), reloadMsg = $("aiKeyReloadMsg");
    if (reloadBtn) {
      reloadBtn.addEventListener("click", async () => {
        reloadBtn.disabled = true;
        if (reloadMsg) { reloadMsg.textContent = "正在重新检测…"; reloadMsg.style.color = "#9ca3af"; }
        try {
          const r = await fetch(API + "/api/reload-key", { method: "POST" });
          const d = await r.json().catch(() => null);
          if (d && d.ok && d.ai_ready) {
            if (reloadMsg) { reloadMsg.textContent = "检测到钥匙"; reloadMsg.style.color = "#0f8f7e"; }
            unlockUi();
            return;
          }
          if (reloadMsg) { reloadMsg.textContent = (d && d.message) || "没检测到有效钥匙"; reloadMsg.style.color = "#b45309"; }
        } catch (e) {
          if (reloadMsg) { reloadMsg.textContent = "连不上本机服务，请确认由 启动.bat 打开"; reloadMsg.style.color = "#b45309"; }
        }
        reloadBtn.disabled = false;      // 失败才恢复按钮；成功已整页解锁
      });
    }

    /* ---- 弹窗内「🔑 钥匙管理」：锁死态也要能在软件里换 key ----
       旧实现在这里调了 setMsg，但那个函数定义在下面的 if 块里、作用域够不着，
       一走失败分支就抛 ReferenceError，表现就是「点了没反应」。整段去掉。 */
    const openFolderBtn = $("aiKeyOpenFolder");
    if (openFolderBtn) {
      openFolderBtn.addEventListener("click", () => keyPanel.open());
    }

    /* ---- 弹窗内「填 key 激活」：先验证再解锁，失败留在锁死页 ---- */
    const keyInput = $("aiKeyInput"), keyBtn = $("aiKeySubmit"), keyMsg = $("aiKeyMsg");
    if (keyInput && keyBtn && keyMsg) {
      const setMsg = (text, isErr) => {
        keyMsg.textContent = text || "";
        keyMsg.style.color = isErr === false ? "#0f8f7e" : "#b45309";
      };
      const submit = async () => {
        const key = keyInput.value.trim();
        if (!key) { setMsg("请先粘贴你的 API key"); keyInput.focus(); return; }
        keyBtn.disabled = true;
        keyInput.disabled = true;
        setMsg("正在向所选服务商验证…（几秒钟）");
        try {
          const r = await fetch(API + "/api/activate-key", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(Object.assign({ key }, collectProvider("ai"))),
          });
          const d = await r.json().catch(() => null);
          if (r.ok && d && d.ok && d.ai_ready) {
            setMsg("验证通过，已解锁", false);
            unlockUi();                     // 与启动检查同一套解锁动作
          } else if (d && d.ok && !d.ai_ready) {
            // 极少见：写盘成功但本进程没读到，重启兜底
            setMsg("已保存钥匙，请关闭本软件后重新打开", false);
          } else {
            setMsg((d && d.message) || "验证未通过，请检查 key 后重试");
          }
        } catch (e) {
          setMsg("网络错误：连不上本机验证服务，请确认软件由 启动.bat/启动.vbs 打开");
        } finally {
          keyBtn.disabled = false;
          keyInput.disabled = false;
        }
      };
      keyBtn.addEventListener("click", submit);
      keyInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); submit(); }
      });
    }

    fetch(API + "/api/ai-status", { cache: "no-store" })
      .then((r) => r.json())
      .then((d) => {
        if (!d || !d.ai_ready) return;  // 没钥匙：什么都不做，遮罩留着（弹窗内可激活）
        unlockUi();
      })
      .catch(() => {});                // 后端没连上：同样保持锁死
  })();

  /* ================= 钥匙管理入口 =================
     左栏底部「API 钥匙」点击时，会触发隐藏的 #keyFolderBtn 打开软件内面板：
     看当前钥匙、换 key、重新检测。不再只开一个常被浏览器盖住的资源管理器窗口。 */
  if (el.keyFolderBtn) {
    el.keyFolderBtn.addEventListener("click", () => keyPanel.open());
  }

  /* ================= 桌面快捷方式（只留左栏底部一个入口）=================
     2026-11-19：顶栏那个「桌面图标」按钮删掉了。同一件事两个入口，
     顶栏那个还把钥匙/使用说明挤到一边；左下角 rail 已经有一个，留它。
     不放在启动时弹窗问（会跟自动打开的浏览器抢焦点，也打断静默启动）。
     状态三种：没建 → “添加桌面快捷方式”；文件夹被改名/移动过 → “修复…”；
     指向当前这份 → “✓ 桌面快捷方式”（点一下可重建）。 */
  function initDeskBtn() {
    const btn = $("railDeskBtn");
    if (!btn) return;
    const span = btn.querySelector("span");
    let mode = "missing";

    /* 三种状态都常驻显示，不隐藏：悄悄消失会让用户以为根本没这个功能。 */
    const setText = (label, title) => {
      if (span) span.textContent = label;
      if (title) btn.title = title;
    };
    const paint = (state, busy) => {
      if (busy) {
        btn.disabled = true;
        setText(busy);
        return;
      }
      mode = state;
      btn.disabled = false;
      if (state === "ok") {
        setText("✓ 桌面快捷方式",
                "桌面上已经有快捷方式了；点一下可以重建（比如文件夹又改名了）");
      } else if (state === "stale") {
        setText("修复桌面快捷方式",
                "文件夹位置变过了，点一下把快捷方式指到当前位置");
      } else {
        setText("添加桌面快捷方式", "在桌面创建一个打开本产品的快捷方式");
      }
    };

    const refresh = () => {
      fetch(API + "/api/shortcut")
        .then((r) => r.json())
        .then((d) => paint(d && d.state ? d.state : "missing"))
        .catch(() => setText("添加桌面快捷方式",
                             "暂时读不到快捷方式状态，点一下仍可尝试创建"));
    };

    btn.addEventListener("click", () => {
      if (btn.disabled) return;
      paint(mode, "创建中…");
      fetch(API + "/api/shortcut", { method: "POST" })
        .then((r) => r.json())
        .then((d) => {
          if (d && d.ok) {
            setText("已放到桌面 ✓");
            setTimeout(() => paint("ok"), 2200);
          } else {
            setText("创建失败", (d && d.error) || "创建失败，可能是权限或系统策略限制");
            setTimeout(() => paint(mode), 2400);
          }
        })
        .catch(() => {
          setText("创建失败");
          setTimeout(() => paint(mode), 2400);
        });
    });

    refresh();
  }

  /* ================= 阶段控制 =================
     intake  → 对话为主，边聊边了解用户
     running → 执行过程为主，对话缩小
     done    → 报告登场，流程收窄，对话保留
     分栏宽度全部交给 CSS（.app[data-phase]），不再用拖拽改内联样式。
  */
  const appEl = document.querySelector(".app");
  function exitReportFocus() {
    if (!appEl || !appEl.classList.contains("report-focus")) return;
    appEl.classList.remove("report-focus");
    if (el.expandReportBtn) el.expandReportBtn.textContent = "放大";
  }
  function setPhase(p) {
    if (!appEl) return;
    appEl.setAttribute("data-phase", p);
    if (p !== "done") exitReportFocus();   // 重新开跑时退出「只看报告」，否则左右栏被藏着
  }

  /* ================= 对话模式：一条会话 + 可收放报告抽屉 =================
     不重写三栏，只加一层壳：data-agent="on" 时左栏与执行过程栏收起、对话占满；
     报告栏由 data-drawer 控制，只有点对话里的产物卡才放出，可随时收起。
     ?mode=classic 或左栏底部「手动模式」可退回旧三栏，出问题随时能演示原路径。 */
  const _modeQ = new URLSearchParams(location.search).get("mode");
  let agentMode = _modeQ === "classic" ? false
    : _modeQ === "agent" ? true
      : (function () {
        try { return localStorage.getItem("vw_agent_mode") !== "classic"; }
        catch (e) { return true; }
      })();
  /* 每条对话一个 session id：采集的数据、生成的报告、聊天记录都挂在这个 id 下。
     以前写死成 "default"，所有对话共用一份数据、一条会话记录 —— 点「新对话」
     只是清掉了气泡，数据和报告还在原地，说一句就直接沿用，看起来像「串台」。
     现在：
       · 存在 localStorage，刷新页面能接回当前这条对话（数据、消息都还在）；
       · 点「＋ 新对话」换一个新 id，新 id 没有任何数据和报告 → 必须重新采集。 */
  const AGENT_SID_KEY = "vw_agent_sid";
  function _newAgentSid() {
    const d = new Date(), p = (n) => String(n).padStart(2, "0");
    return "s" + d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate())
      + "-" + p(d.getHours()) + p(d.getMinutes()) + p(d.getSeconds())
      + "-" + Math.random().toString(36).slice(2, 6);
  }
  let agentSessionId = (function () {
    let s = "";
    try { s = localStorage.getItem(AGENT_SID_KEY) || ""; } catch (e) { }
    // "default" 是旧版本写死的 id，不认；格式不对（被人手改过）也换新的
    if (s === "default" || !/^[0-9A-Za-z_\-]{4,64}$/.test(s)) {
      s = _newAgentSid();
      try { localStorage.setItem(AGENT_SID_KEY, s); } catch (e) { }
    }
    return s;
  })();
  function _rotateAgentSid() {
    agentSessionId = _newAgentSid();
    try { localStorage.setItem(AGENT_SID_KEY, agentSessionId); } catch (e) { }
    return agentSessionId;
  }
  /* 会话 id 拼进 URL：/api/reports 等接口靠它只返回本对话的东西 */
  function withSid(url) {
    const sep = url.indexOf("?") >= 0 ? "&" : "?";
    return url + sep + "session_id=" + encodeURIComponent(agentSessionId);
  }
  /* 当前使用者 uid：报告与采集数据按它归属，管理页按人分账。启动时从服务端读 active。 */
  let currentUid = "";
  let agentHistory = [];
  let currentTaskText = "";

  /* ================= 对话模式专用对话逻辑 =================
     这套界面上没有「开始检测」按钮、左栏也被收起，所以旧三栏那套
     「了解你两轮 → 点开始检测 → 看右栏」的话术一句都不能漏进来。
     对话模式下 Agent 会说的话全部集中在这里，改稿只需改这一处。 */
  const AGENT_TALK = {
    greeting:
      "你好，我是 Viewsprouter。说一句你想看什么就行——比如「帮我看看最近是不是一直在刷美食，想换点别的」。\n\n" +
      "我会自己拆成几步、逐步调工具，最后把报告做成一张文件卡交给你。这里没有「开始检测」按钮，也不用你去找。",
    needData: (t) =>
      `收到「${t}」。不过本机还没有观看记录，我先等你采集一次 B站或抖音。\n\n` +
      "采集一结束，我会自动接着这句话往下跑，不用你再说一遍、也不用点任何按钮。",
    actionTitle: "先采集一次观看记录",
    actionSub: "采集完我会自动接着你刚才那句继续，不用再说一遍、也不用点按钮。",
    collected: "采集完成，数据已经在本机了。我接着你刚才那句继续：先拆步骤，再一步步读记录、算指标、出报告。",
    imported: "记录已导入。我接着你刚才那句继续分析，结果会以文件卡的形式出现在这条对话里。",
    resumed: (t) => `数据到位。接着你刚才的「${t}」，我开始跑了。`,
    running: "收到。我先看这一步要拆成哪几件事，再一步步调工具，过程和结果都贴在这条对话里。",
    noData: "还没有观看记录。先在下面这张卡里采集一次，采完我会自动接着刚才那句继续，不用点「开始检测」。",
    restorePending: "上次那轮还在后台跑，我在这儿等它落地；报告生成后会自动以文件卡接回这条对话，不用重新发起，也不用点任何按钮。",
    disconnected: "连接中断了，但后台还在跑这一轮；报告落盘后会自动以文件卡接回这条对话，不用重新发起。若反复中断，退出后重新双击打开软件即可。",
    backendDown:
      "后端连不上，这一句没有真正开跑，也没有生成新报告。\n\n" +
      "· 常见原因：那个黑色控制台窗口被关掉了\n" +
      "· 处理：把软件退出后重新双击打开一次，然后直接在这条对话里再说一句就好。\n\n" +
      "我不会用演示数据顶替你采集的记录。",
    backendDownShort: "后端没连上，这一句没能执行。重新打开软件后在这条对话里再说一次就好，不用找按钮。",
    taskRejected: (s) => `任务没提交上去（HTTP ${s}）。这一轮没有产出，直接在对话里再说一句重试即可。`,
    done: (n, s) =>
      `做完了（${n} 步 · ${s}s）。报告在下面的文件卡里，点开就从右侧放出预览；` +
      "想改就接着说「换个角度再来一版」「多给点抖音的资源」。",
    modeOn: "已切到对话模式：直接说一句话，我来拆步骤、调工具，把报告做成文件卡给你。",
    modeOff: "已切回手动模式：左栏选数据源、点「开始检测」，报告仍在右栏。",
    newSession: "新对话已开始。这条对话不沿用上一个对话采集的数据和报告——"
      + "说一句你想看什么，我会先重新采集一次观看记录，再基于它出报告。",
    busy: "上一轮还在执行，等它跑完再发下一句。",
    busyNew: "还在执行，等这一轮跑完再开新对话。",
    hintIdle: "一句话，它自己拆步骤、调工具、出成果",
    hintRunning: "正在执行，步骤会实时贴进对话",
    hintDone: "已完成，可继续对话",
    placeholder: "说一句话，比如：帮我看看最近是不是一直在刷美食…",
    placeholderDone: "接着说，比如「多给点抖音的资源」「换个角度再来一版」…",
  };

  /* 采集/导入完成后自动续跑用户那句话：对话模式不该让用户再点一次「继续」。
     pendingAgentTask 只在「说了话但还没数据」这段窗口里存在。 */
  let pendingAgentTask = "";
  function queueAgentTask(t) {
    pendingAgentTask = String(t || "").trim();
    currentTaskText = pendingAgentTask;
  }
  async function resumeAgentTask() {
    if (!agentMode || !pendingAgentTask || !dataReady || running) return false;
    const t = pendingAgentTask;
    pendingAgentTask = "";
    currentTaskText = t;
    pushMsg("agent", AGENT_TALK.resumed(t));
    await runLive();
    return true;
  }
  function afterDataReady() {
    if (agentMode && pendingAgentTask) setTimeout(() => resumeAgentTask(), 650);
  }

  function setDrawer(open, rid) {
    if (!appEl) return;
    appEl.setAttribute("data-drawer", open ? "open" : "closed");
    const h = $("drawerHandle");
    if (h) h.hidden = open || !agentMode || !lastReportId;
    if (rid) {
      const n = $("drawerHandleName");
      if (n) n.textContent = "· " + String(rid).slice(0, 10);
    }
    if (open) exitReportFocus();
  }
  function openDrawer(rid) {
    if (rid) showReport(rid);
    if (agentMode) setDrawer(true, rid);
    if (rid && window.__vwPush && !window.__vwPopNav) window.__vwPush("report", rid);
  }
  function closeDrawer(opts) {
    // 【用户要求】浏览器返回/前进（popstate）只是切视图，绝不能把用户开着的报告收起。
    // 只有明确点「收起」或「新对话」才真正关闭；silent 是 popstate 专用的「别动抽屉」。
    if (opts && opts.silent) return;
    if (agentMode) setDrawer(false);
    if (window.__vwPush && !window.__vwPopNav) window.__vwPush("work");
  }

  function applyMode() {
    if (!appEl) return;
    appEl.setAttribute("data-agent", agentMode ? "on" : "off");
    const b = $("modeToggleBtn");
    if (b) {
      b.textContent = agentMode ? "▦ 手动模式" : "◧ 对话模式";
      b.title = agentMode ? "切回旧三栏手动模式" : "切到对话模式：一句话交给 Agent";
    }
    // 左栏底部的同名入口：按钮文字显示「点一下会切到哪个模式」，跟着状态走。
    // 当前对话模式 → 显示「手动模式」；已切到手动模式 → 显示「对话模式」。
    const railModeBtn = document.querySelector('[data-rail="mode"]');
    if (railModeBtn) {
      const icon = railModeBtn.querySelector("i");
      const label = railModeBtn.querySelector("span");
      if (icon) icon.textContent = agentMode ? "▦" : "◧";
      if (label) label.textContent = agentMode ? "手动模式" : "对话模式";
      railModeBtn.title = agentMode ? "切到旧三栏手动模式" : "切到对话模式：一句话交给 Agent";
    }
    const ns = $("newSessionBtn");
    if (ns) ns.hidden = !agentMode;
    if (el.intakeHint) el.intakeHint.textContent = agentMode
      ? AGENT_TALK.hintIdle : "了解你现在的状态和目标";
    if (el.identityInput) el.identityInput.placeholder = agentMode
      ? AGENT_TALK.placeholder
      : "说说你的情况，或者随时提问…也可以让我导出 Word / Excel";
    if (el.startHint && agentMode) el.startHint.textContent = analyzed ? AGENT_TALK.hintDone : AGENT_TALK.hintIdle;
    // 对话模式下报告栏默认收起：不再沿用可能已被污染的旧 data-drawer 值
    // （手动模式会写死 "open"，切回对话时若照读就会把报告栏撑开）。
    // 需要看报告时点对话里的产物卡，由 openDrawer() 打开。
    if (agentMode) setDrawer(false, lastReportId || "");
    else {
      appEl.setAttribute("data-drawer", "open");
      const h = $("drawerHandle"); if (h) h.hidden = true;
    }
    try { localStorage.setItem("vw_agent_mode", agentMode ? "agent" : "classic"); }
    catch (e) { /* 无痕模式忽略 */ }
  }

  /* 对话流里的卡片（计划 / 步骤 / 产物 / 动作），全部用 DOM API 拼，不拼 HTML 字符串 */
  function _acNode(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = String(text);
    return n;
  }
  function _acHead(badge, title, sub) {
    const h = _acNode("div", "ac-head");
    h.appendChild(_acNode("span", "ac-badge", badge));
    h.appendChild(_acNode("span", "ac-title", title));
    if (sub) h.appendChild(_acNode("span", "ac-sub", sub));
    return h;
  }
  function pushCard(kind, p, noScroll) {
    p = p || {};
    const card = _acNode("div", "agent-card ac-" + kind);
    if (kind === "plan") {
      card.appendChild(_acHead("计划", "这一步我打算这么做", (p.steps || []).length + " 步"));
      const ol = _acNode("ol", "ac-list");
      (p.steps || []).slice(0, 6).forEach((s) => ol.appendChild(_acNode("li", "", s)));
      card.appendChild(ol);
      card.appendChild(_acNode("div", "ac-foot", "实际顺序由每一步的真实结果决定，不是写死的流程"));
    } else if (kind === "artifact") {
      const row = _acNode("div", "ac-row");
      row.appendChild(_acNode("div", "ac-file", "HTML"));
      const main = _acNode("div", "ac-row-main");
      main.appendChild(_acNode("div", "ac-title", p.title || "信息茧房检测报告"));
      main.appendChild(_acNode("div", "ac-sub", p.subtitle || "点击预览"));
      row.appendChild(main);
      card.appendChild(row);
      const acts = _acNode("div", "ac-actions");
      const open = _acNode("button", "ac-btn", "打开预览 →");
      open.type = "button";
      open.onclick = (e) => { e.stopPropagation(); openDrawer(p.rid); };
      acts.appendChild(open);
      if (p.word_url) {
        const w = _acNode("a", "ac-btn", "下载 Word");
        w.href = p.word_url;
        w.setAttribute("download", "");
        w.style.textDecoration = "none";
        w.onclick = (e) => {
          e.stopPropagation();
          if (navigator.msSaveOrOpenBlob) {   // IE11：href+download 不会存文件
            e.preventDefault();
            saveUrl(p.word_url, (String(p.rid || "信息茧房报告")) + ".docx");
          }
        };
        acts.appendChild(w);
      }
      if (p.version) acts.appendChild(_acNode("span", "ac-badge", "v" + p.version));
      card.appendChild(acts);
      card.title = "点开右侧报告栏预览 " + (p.rid || "");
      card.onclick = () => openDrawer(p.rid);
    } else if (kind === "action") {
      card.appendChild(_acHead("需要你", p.title || AGENT_TALK.actionTitle, ""));
      card.appendChild(_acNode("div", "ac-foot", p.subtitle || AGENT_TALK.actionSub));
      const acts = _acNode("div", "ac-actions");
      [["采集 B站观看记录", "biliBtn"], ["采集抖音观看记录", "douyinBtn"]].forEach((pair) => {
        const btn = _acNode("button", "ac-btn", pair[0]);
        btn.type = "button";
        btn.onclick = () => { const t = $(pair[1]); if (t) t.click(); };
        acts.appendChild(btn);
      });
      // 采集完成一般会自动续跑；这张按钮只是手动兜底，绝不重复发一句用户气泡
      const go = _acNode("button", "ac-btn", "我已采集，立即继续 →");
      go.type = "button";
      go.onclick = async () => {
        const ok = await resumeAgentTask();
        if (!ok) pushMsg("agent", dataReady
          ? "这一句已经在跑了（或已完成）。想再看点别的，直接说一句新的就行。"
          : "还没有采集到记录，先点上面的采集按钮，采完我会自动接着跑。");
      };
      acts.appendChild(go);
      card.appendChild(acts);
    }
    el.chatLog.appendChild(card);
    if (!noScroll) el.chatLog.scrollTop = el.chatLog.scrollHeight;
    return card;
  }
  function stepHost() { return agentMode ? el.chatLog : el.timeline; }

  function pushStep(p) {
    p = p || {};
    const d = document.createElement("details");
    d.className = "agent-step";
    const s = document.createElement("summary");
    s.appendChild(_acNode("span", "st-ok", "✓ "));
    s.appendChild(document.createTextNode((p.name || p.tool || "步骤") + " "));
    s.appendChild(_acNode("span", "st-meta",
      (p.tool ? "· " + p.tool : "") + (p.ms != null ? " · " + p.ms + "ms" : "")));
    d.appendChild(s);
    d.appendChild(_acNode("div", "st-detail",
      [p.desc, p.summary].filter(Boolean).join("\n") || "（无明细）"));
    el.chatLog.appendChild(d);
    el.chatLog.scrollTop = el.chatLog.scrollHeight;
    return d;
  }

  {
    const mb = $("modeToggleBtn");
    if (mb) mb.addEventListener("click", () => {
      agentMode = !agentMode;
      applyMode();
      pushMsg("agent", agentMode ? AGENT_TALK.modeOn : AGENT_TALK.modeOff);
      renderQuick();
      // 切到手动模式时，若首次访问自动弹的「使用说明」遮罩还开着，先关掉它。
      // 之前这里是 guidePaint()（只重绘、保持遮罩打开），遮罩盖住工作台，
      // 导致「第一次点手动模式看着没跳转、关掉引导后第二次才正常」。
      // closeGuide() 会关遮罩并记住「已看过」，之后不再自动弹。
      if (!agentMode && guideMask && !guideMask.hidden && typeof closeGuide === "function") closeGuide();
      // 切到手动模式时自动离开首页遮罩、进入工作台：
      // 否则首页盖在上面，三栏切换看不到效果（用户在首页点「手动模式」会以为没反应）。
      // __vwCloseHome 是「进入工作台」按钮用的同一函数，含视图历史记录与焦点交回。
      if (!agentMode && typeof window.__vwCloseHome === "function") window.__vwCloseHome();
    });
    const dc = $("drawerCloseBtn");
    if (dc) dc.addEventListener("click", closeDrawer);
    const dh = $("drawerHandle");
    if (dh) dh.addEventListener("click", () => openDrawer(lastReportId || ""));
    const ns = $("newSessionBtn");
    if (ns) ns.addEventListener("click", async () => {
      if (running) { pushMsg("agent", AGENT_TALK.busyNew); return; }
      agentHistory = []; currentTaskText = ""; pendingAgentTask = "";
      el.chatLog.innerHTML = "";
      closeDrawer();
      /* 【会话隔离】换一个新的 session id，再清空它自己的会话记录。
         换 id 是关键：新 id 在服务端没有任何采集数据、没有任何报告，
         所以这一轮必须先采集一次，不可能沿用上一个对话的东西。
         旧会话的数据与报告留在磁盘上不动（不因为点了「新对话」就把素材删掉）。 */
      const prevSid = agentSessionId;
      _rotateAgentSid();
      if (ONLINE) {
        try {
          await fetch(API + "/api/agent/session", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ session_id: agentSessionId, clear: true }),
          });
        } catch (e) { /* 清会话失败不挡界面 */ }
      }
      /* 界面上的「这一轮」状态全部归零：数据未就绪、数据源清空、报告清空。
         少了这几行就会出现「新对话第一句直接出了份报告」——用的是上一个对话采的数据。 */
      dataReady = false;
      currentSample = "";
      analyzed = false;
      lastReportId = null;
      try { localStorage.removeItem("mw_last_report"); } catch (e) { }
      [el.biliBtn, el.douyinBtn].forEach(function (b) { if (b) b.classList.remove("active"); });
      if (el.reportArea) {
        el.reportArea.innerHTML =
          '<div class="report-empty"><div class="empty-line"></div><p>报告生成后会显示在这里</p></div>';
      }
      [el.downloadBtn, el.downloadWordBtn, el.expandReportBtn, el.openReportBtn]
        .forEach(function (b) { if (b) b.disabled = true; });
      if (el.reportPick) { el.reportPick.innerHTML = ""; el.reportPick.hidden = true; }
      if (el.stepCount) el.stepCount.textContent = "等待任务…";
      if (el.cprog) el.cprog.hidden = true;
      if (typeof updateStartState === "function") updateStartState();
      pushMsg("agent", AGENT_TALK.newSession);
      console.log("[Viewsprouter] 新对话：" + prevSid + " → " + agentSessionId);
      if (el.intakeHint) el.intakeHint.textContent = AGENT_TALK.hintIdle;
    });
  }

  /* ================= 两个交互小工具 =================
     ① 完成反馈按钮：收缩 → 打勾 → 迸开（照参考片的编排）
        · 按下后药丸宽度收成和高度一样、圆角 50%，按钮自己变成一个圆
        · 圆里先转一圈细环表示「在忙」，完成时环换成对勾，一笔画出来
        · 紧接着一圈小粒子沿圆周迸开，然后展开回原来的文字
     宽度收缩会把右边几个按钮一起拽过来，所以先插一个等宽空位把位置占住。 */
  var FB_TICK = '<svg class="fb-tick" viewBox="0 0 24 24" aria-hidden="true">'
    + '<path d="M5.6 12.7 L9.9 16.9 L18.4 7.7"/></svg>';

  function btnPending(btn) {
    if (!btn || btn.dataset.fbbusy) return null;
    btn.dataset.fbbusy = "1";
    var reduce = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    var label = btn.textContent.trim();
    var w0 = btn.offsetWidth, h0 = btn.offsetHeight;
    if (!w0 || !h0) { delete btn.dataset.fbbusy; return null; }   // 还没布局出来，别硬来

    // 圆直径：跟着按钮行高走，略大一点才有「浮出来」的重量感，但不至于压住分隔线
    var d = Math.max(30, Math.round(h0 * 1.12));
    var dots = "";
    for (var i = 0; i < 10; i++) {
      dots += '<i class="fb-dot" style="--a:' + (i * 36) + 'deg;--i:' + i
        + ";--h:" + Math.round(d / 2 + 4) + 'px"></i>';
    }
    btn.innerHTML = '<span class="fb-label">' + label + "</span>"
      + '<span class="fb-orb" style="--d:' + d + 'px">'
      + '<span class="fb-ring"></span>' + FB_TICK + dots + "</span>";
    btn.classList.add("fb-morph");
    btn.setAttribute("aria-busy", "true");
    btn.title = label;

    var restored = false;
    function restore() {
      if (restored) return;
      restored = true;
      btn.classList.remove("fb-morph", "fb-ok", "fb-burst");
      btn.removeAttribute("aria-busy");
      setTimeout(function () {
        btn.textContent = label;
        delete btn.dataset.fbbusy;
      }, reduce ? 0 : 180);
    }

    return function done(doneText, hold) {
      btn.classList.add("fb-ok");                       // 环 → 勾（勾自己描出来）
      if (!reduce) setTimeout(function () { btn.classList.add("fb-burst"); }, 110);
      setTimeout(restore, (hold || 1200) + (reduce ? 0 : 180));
      if (doneText) btn.title = doneText;
    };
  }

  /* ⑥ 圆形扩散转场：从触发点漫开一层淡色，界面切换正好发生在被盖住的那一瞬间。
     半径现算（点到四角最远的那个角），不能用百分比——长页面盖不住。 */
  function circleReveal(x, y, fn) {
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) { fn(); return; }
    var veil = document.createElement("div");
    veil.className = "circle-veil";
    var r = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    veil.style.setProperty("--cx", x + "px");
    veil.style.setProperty("--cy", y + "px");
    veil.style.setProperty("--r", r + "px");
    document.body.appendChild(veil);
    requestAnimationFrame(function () { veil.classList.add("grow"); });
    var fired = false;
    var once = function () { if (!fired) { fired = true; fn(); } };
    setTimeout(once, 160);
    setTimeout(function () { veil.classList.add("fade"); }, 300);
    setTimeout(function () { once(); veil.remove(); }, 560);
  }


  /* ================= 版面自由支配 =================
     三条边界（左栏宽 / 报告宽 / 执行过程高）都能拖、能键盘调、能双击复位；
     结果存 localStorage，刷新后保持。另有 4 套预设、左栏收起、恢复默认。
     窄屏竖排时左右边界没有意义，只保留上下那条。 */
  (function initLayout() {
    const KEY = "mw_layout_v1";
    const colEl = document.querySelector(".columns");
    const app = appEl;
    if (!app || !colEl) return;
    const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);

    const PRESETS = {
      default: {},
      chat:   { "--side-w": "232px", "--report-w": "34%", "--timeline-h": "130px" },
      report: { "--side-w": "220px", "--report-w": "62%", "--timeline-h": "170px" },
      equal:  { "--side-w": "258px", "--report-w": "42%", "--timeline-h": "220px" },
    };
    const VARS = ["--side-w", "--report-w", "--timeline-h"];

    function readSaved() {
      try { return JSON.parse(localStorage.getItem(KEY) || "{}") || {}; }
      catch (e) { return {}; }
    }
    function save(s) {
      try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* 无痕模式忽略 */ }
    }
    function applyVars(vars) {
      VARS.forEach((k) => {
        if (vars && vars[k]) app.style.setProperty(k, vars[k]);
        else app.style.removeProperty(k);
      });
    }
    function applyState(s) {
      applyVars(s.vars || {});
      app.classList.toggle("side-collapsed", !!s.sideCollapsed);
    }
    // 启动时先把上次调好的版面恢复回来
    applyState(readSaved());

    function setVar(k, v) {
      v = (v || "").trim();
      if (!v) return;
      const s = readSaved();
      s.vars = s.vars || {};
      s.vars[k] = v;
      s.preset = "custom";           // 手动调过就不再高亮任何预设
      save(s);
    }
    function resetKey(k) {
      app.style.removeProperty(k);
      const s = readSaved();
      if (s.vars) delete s.vars[k];
      s.preset = "custom";
      save(s);
    }

    /* ---- 拖动时的实时尺寸气泡 ---- */
    const tip = document.createElement("div");
    tip.className = "split-tip";
    tip.hidden = true;
    document.body.appendChild(tip);
    function showTip(e, text) {
      tip.textContent = text;
      tip.hidden = false;
      tip.style.left = (e.clientX + 14) + "px";
      tip.style.top = (e.clientY - 30) + "px";
    }
    function hideTip() { tip.hidden = true; }

    document.querySelectorAll(".gutter, .hsplit").forEach((g) => {
      const edge = g.dataset.edge;
      const key = edge === "side" ? "--side-w" : edge === "report" ? "--report-w" : "--timeline-h";
      const isNarrow = () => window.innerWidth <= 820;   // 与 CSS @media 820px 对齐
      let drag = null;

      g.addEventListener("pointerdown", (e) => {
        if (isNarrow() && edge !== "timeline") return;
        const sideEl = document.querySelector(".side-col");
        const repEl = document.querySelector(".report-col");
        const tlEl = document.querySelector(".timeline-pane");
        if (!sideEl || !repEl || !tlEl) return;
        drag = {
          x: e.clientX, y: e.clientY,
          side: sideEl.getBoundingClientRect().width,
          report: repEl.getBoundingClientRect().width,
          timeline: tlEl.getBoundingClientRect().height,
          total: colEl.clientWidth,
        };
        g.classList.add("dragging");
        document.body.classList.add("no-select");
        try { g.focus(); } catch (err) {}
        try { g.setPointerCapture(e.pointerId); } catch (err) {}
        e.preventDefault();
      });

      g.addEventListener("pointermove", (e) => {
        if (!drag) return;
        if (edge === "side") {
          const hi = Math.max(240, Math.min(480, drag.total - 480));
          const w = Math.round(clamp(drag.side + (e.clientX - drag.x), 210, hi));
          app.style.setProperty("--side-w", w + "px");
          showTip(e, "左栏 " + w + "px");
        } else if (edge === "report") {
          const hi = Math.max(320, drag.total - 560);
          const w = Math.round(clamp(drag.report - (e.clientX - drag.x), 300, hi));
          app.style.setProperty("--report-w", w + "px");
          showTip(e, "报告 " + w + "px · " + Math.round(w / drag.total * 100) + "%");
        } else {
          const centerEl = document.querySelector(".center-col");
          const centerH = centerEl ? centerEl.getBoundingClientRect().height : 600;
          const h = Math.round(clamp(drag.timeline + (e.clientY - drag.y), 90,
                                    Math.max(120, centerH - 170)));
          app.style.setProperty("--timeline-h", h + "px");
          showTip(e, "执行过程 " + h + "px");
        }
      });

      const end = () => {
        if (!drag) return;
        // 落定才写盘，拖动过程中不碰 localStorage
        setVar(key, app.style.getPropertyValue(key));
        drag = null;
        g.classList.remove("dragging");
        document.body.classList.remove("no-select");
        hideTip();
      };
      g.addEventListener("pointerup", end);
      g.addEventListener("pointercancel", end);

      g.addEventListener("dblclick", () => resetKey(key));

      // 键盘：方向键 = 移动这条分割条；Shift 加速 50px；Home 复位
      g.addEventListener("keydown", (e) => {
        if (e.key === "Home") { resetKey(key); e.preventDefault(); return; }
        const horizontal = edge !== "timeline";
        const isInc = horizontal ? e.key === "ArrowRight" : e.key === "ArrowDown";
        const isDec = horizontal ? e.key === "ArrowLeft" : e.key === "ArrowUp";
        if (!isInc && !isDec) return;
        const sel = edge === "side" ? ".side-col"
                  : edge === "report" ? ".report-col" : ".timeline-pane";
        const node = document.querySelector(sel);
        if (!node) return;
        const cur = horizontal ? node.getBoundingClientRect().width
                               : node.getBoundingClientRect().height;
        const step = e.shiftKey ? 50 : 20;
        // 报告栏的分割条在它左边：往右移 = 报告变窄，所以方向要反过来
        const d = (isInc ? step : -step) * (edge === "report" ? -1 : 1);
        const v = Math.round(clamp(cur + d, horizontal ? 210 : 90, horizontal ? 900 : 700));
        const val = v + "px";
        app.style.setProperty(key, val);
        setVar(key, val);
        e.preventDefault();
      });
    });

  })();

  /* ---- 对话模式：左侧历史栏宽度可拖（rail 是 fixed 定位，独立于 .columns 那套）----
     变量用 :root 的 --rail-w，同时驱动 rail 宽度与 .app 的 padding-left；
     落定才写 localStorage，刷新后保持；双击 / Home 复位到 214px。 */
  (function initRailResize() {
    const g = $("railGutter");
    if (!g || !appEl) return;
    const KEY = "mw_rail_w";
    const DEF = 214;
    const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
    const root = document.documentElement;
    const apply = (w) => {
      root.style.setProperty("--rail-w", w + "px");
      if (g) g.style.left = w + "px";
    };
    try {
      const saved = parseInt(localStorage.getItem(KEY) || "", 10);
      if (saved >= 180 && saved <= 420) apply(saved);
    } catch (e) {}
    let drag = null;
    g.addEventListener("pointerdown", (e) => {
      if (window.innerWidth <= 900) return;   // 窄屏 rail 收成 64px 图标栏，不参与拖动
      drag = { x: e.clientX, w: parseInt(getComputedStyle(root).getPropertyValue("--rail-w"), 10) || DEF };
      g.classList.add("dragging");
      document.body.classList.add("no-select");
      try { g.setPointerCapture(e.pointerId); } catch (err) {}
      e.preventDefault();
    });
    g.addEventListener("pointermove", (e) => {
      if (!drag) return;
      apply(clamp(drag.w + (e.clientX - drag.x), 180, 420));
    });
    const end = () => {
      if (!drag) return;
      drag = null;
      g.classList.remove("dragging");
      document.body.classList.remove("no-select");
      try { localStorage.setItem(KEY, String(parseInt(getComputedStyle(root).getPropertyValue("--rail-w"), 10) || DEF)); } catch (e) {}
    };
    g.addEventListener("pointerup", end);
    g.addEventListener("pointercancel", end);
    g.addEventListener("dblclick", () => {
      apply(DEF);
      try { localStorage.removeItem(KEY); } catch (e) {}
    });
    g.addEventListener("keydown", (e) => {
      const cur = parseInt(getComputedStyle(root).getPropertyValue("--rail-w"), 10) || DEF;
      if (e.key === "Home") { apply(DEF); try { localStorage.removeItem(KEY); } catch (er) {} e.preventDefault(); return; }
      const step = e.shiftKey ? 50 : 10;
      let next = cur;
      if (e.key === "ArrowRight") next = cur + step;
      else if (e.key === "ArrowLeft") next = cur - step;
      else return;
      apply(clamp(next, 180, 420));
      try { localStorage.setItem(KEY, String(clamp(next, 180, 420))); } catch (er) {}
      e.preventDefault();
    });
  })();

  let currentSample = "";
  let running = false, analyzed = false, dataReady = false;
  let intakeAnswers = [];      // 检测前对话里用户说的现状/目标
  let intakeBusy = false;
  let skippedIntake = false;   // 用户点了「跳过对话」
  const intakeHistory = [];    // 检测前对话（作为上下文给模型）

  /* 开始检测的唯一门槛：有新数据、且当前没在跑。
     自述（检测前对话）是加分项，不是通行证——用户已经采到 1785 条记录，
     却因为「还没说一句」把按钮灰着、还提示「说一句就好」，只会让人以为坏了。
     报告本来就基于真实记录生成，说了自述只是让 identity 更贴合一点。 */
  function updateStartState() {
    const spoke = intakeAnswers.length >= 1 || skippedIntake;
    const ready = dataReady && !running;
    el.startBtn.disabled = !ready;
    // 「跳过对话」本来就是为绕过旧门槛存在的，门槛去掉后不再需要；
    // 留着反而让人以为「不点它就不能开始」。
    if (el.skipIntake) el.skipIntake.hidden = true;
    if (!el.startHint) return;
    if (agentMode) {
      el.startHint.textContent = running ? AGENT_TALK.hintRunning
        : analyzed ? AGENT_TALK.hintDone : AGENT_TALK.hintIdle;
      return;
    }
    if (running) el.startHint.textContent = "检测进行中…";
    else if (!dataReady) el.startHint.textContent = "先选一个数据来源（采集），再开始检测";
    else if (!spoke) el.startHint.textContent = "可以开始了；想让结论更贴合，也可以先说一句你的情况";
    else el.startHint.textContent = "可以开始了";
  }
  const talkMemory = { lastTopic: "", lastReply: "" };
  let lastReportId = null;
  // 上次数据究竟怎么来的（抖音浏览器采集 / 扫码 / 用户导入）。
  // 后端统一按 imported 入库，前端如果只写「导入的记录」，用户会以为他传了个 CSV。
  let lastImportedLabel = "";

  let chatHistory = [];

  const biliBtn = $("biliBtn"), douyinBtn = $("douyinBtn");

  const PRIVACY_NOTICE =
    "📋 隐私声明与免责条款\n\n" +
    "1. 本工具仅用于分析你本人的信息摄入习惯，不收集、不存储、不传播他人数据。\n" +
    "2. 采集到的数据只在你自己电脑上分析；出报告后自动删除原始记录，只保留报告，不上传到任何第三方服务器。\n" +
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
  const biliGoLive = $("biliGoLive"), biliCancel = $("biliCancel");
  const biliGoDy = $("biliGoDy");
  let biliDays = 0;         // 弹窗里当前选中的范围（0 = 全部历史）
  let rangeSource = "bili"; // 当前弹窗为谁服务："bili" | "dy"

  function biliDaysLabel() {
    return biliDays > 0 ? "最近 " + biliDays + " 天" : "全部历史";
  }
  function openRangeModal(source) {
    rangeSource = source;
    const isDy = source === "dy";
    $("biliTitle").textContent = isDy ? "采集抖音观看记录" : "采集 B站观看记录";
    $("biliLead").innerHTML = "先选择要采集<b>多长时间内</b>的记录——范围越小，采集越快。";
    // 这里原本有一段「平台只保留约 N 条 / 更早的记录很稀疏」的实测说明。
    // 那属于实现细节，摆在使用流程里只会干扰操作，已移除。
    const limEl = $("biliLimit");
    if (limEl) { limEl.innerHTML = ""; limEl.hidden = true; }
    biliGoLive.hidden = isDy;
    biliGoDy.hidden = !isDy;
    biliMask.hidden = false;
    // 每次打开都回到默认档（全部历史），避免上次的选择被忽略
    biliDays = 0;
    biliRangeGrid.querySelectorAll(".range-row").forEach(c =>
      c.classList.toggle("active", c.dataset.days === "0"));
    syncRangeNow(false);
    // 弹窗刚取消 hidden 时还量不到高度，等一帧再把推荐档滚到正中间
    setTimeout(function () {
      centerRangeRow(biliRangeGrid.querySelector(".range-row.active"), false);
      syncWheel();
    }, 60);
  }
  function closeBiliModal() { biliMask.hidden = true; }

  /* ⑤ 惯性滚轮：滑到哪一格就选哪一格。
     上下两格的缩放/透明度由「离中心多远」算出来（--k 从 0 到 1），
     只写 CSS 变量不动布局；中央胶囊是独立的一层，滚动时它是不动的，
     所以看起来像数字在胶囊里翻，而不是胶囊跟着走。 */
  const RANGE_HINT = {
    1: "只看最近一天",
    3: "最近三天",
    7: "近 7 天",
    30: "最近一个月",
    90: "最近三个月",
    0: "默认 · 不按时间裁剪",
  };

  function rangeTitle() {
    return biliDays > 0 ? "近 " + biliDays + " 天" : "全部历史";
  }
  function syncRangeNow(pulse) {
    const v = $("rangeNowValue"), h = $("rangeNowHint");
    if (!v) return;
    v.textContent = rangeTitle();
    if (h) h.textContent = RANGE_HINT[biliDays] || "";
    if (pulse) {
      v.classList.remove("tick-in");
      void v.offsetWidth;                 // 强制重排，动画才能重播
      v.classList.add("tick-in");
    }
  }
  function rangeRows() {
    return Array.prototype.slice.call(biliRangeGrid.querySelectorAll(".range-row"));
  }
  function centerRangeRow(row, smooth) {
    if (!row) return;
    const top = Math.max(0, row.offsetTop - (biliRangeGrid.clientHeight - row.offsetHeight) / 2);
    // IE11 没有 Element.scrollTo、更不认 {behavior:"smooth"} 这种对象参数，直接赋值 scrollTop
    if ("scrollBehavior" in document.documentElement.style && biliRangeGrid.scrollTo) {
      biliRangeGrid.scrollTo({ top: top, behavior: smooth ? "smooth" : "auto" });
    } else {
      biliRangeGrid.scrollTop = top;
    }
  }
  let rangeTick = 0;
  function syncWheel() {
    const rows = rangeRows();
    if (!rows.length) return;
    const box = biliRangeGrid.getBoundingClientRect();
    if (!box.height) return;                      // 弹窗还没显示，量不到高度
    const mid = box.top + box.height / 2;
    let best = null, bestD = Infinity;
    rows.forEach(function (r) {
      const b = r.getBoundingClientRect();
      const d = Math.abs(b.top + b.height / 2 - mid);
      const k = Math.max(0, 1 - d / (b.height * 1.9));
      r.style.setProperty("--k", k.toFixed(3));
      if (d < bestD) { bestD = d; best = r; }
    });
    // 只有真正落到某一格上才改选中，滚动途中不来回跳
    if (best && bestD < 12) {
      const d = parseInt(best.dataset.days, 10) || 0;
      if (d !== biliDays) {
        biliDays = d;
        rows.forEach(function (r) { r.classList.toggle("active", r === best); });
        syncRangeNow(true);
      }
    }
  }
  let rangeSettleT = 0;
  biliRangeGrid.addEventListener("scroll", function () {
    if (rangeTick) return;
    rangeTick = requestAnimationFrame(function () { rangeTick = 0; syncWheel(); });
    // 惯性停下来之后再确认一次，免得高速滑过时来回切档
    clearTimeout(rangeSettleT);
    rangeSettleT = setTimeout(syncWheel, 140);
  }, { passive: true });

  // 鼠标滚轮：一次只走一档 + 节流，避免原生惯性一次滚过两三格（用户反馈"太灵敏"）。
  // 阻止默认滚动，按 deltaY 方向取当前项的相邻行，直接 click（click 里已处理数据 + 居中）。
  let wheelLockT = 0;
  biliRangeGrid.addEventListener("wheel", function (e) {
    e.preventDefault();
    const rows = rangeRows();
    if (!rows.length) return;
    const dir = e.deltaY > 0 ? 1 : -1;
    const now = Date.now();
    if (now < wheelLockT) return;                 // 节流窗口内的连续滚动丢弃
    let i = rows.findIndex(function (r) { return r.classList.contains("active"); });
    if (i < 0) i = 0;
    const next = Math.min(rows.length - 1, Math.max(0, i + dir));
    if (next === i) return;                        // 到顶/到底不动
    wheelLockT = now + 260;
    rows[next].click();
  }, { passive: false });

  biliRangeGrid.addEventListener("click", (e) => {
    const row = e.target.closest(".range-row");
    if (!row) return;
    biliDays = parseInt(row.dataset.days, 10) || 0;
    rangeRows().forEach(function (r) { r.classList.toggle("active", r === row); });
    syncRangeNow(true);
    centerRangeRow(row, true);           // 点一下先滚到正中间，跟滚轮手感一致
  });
  // 键盘也能滚：上下键换一档，回车交给默认的按钮行为
  biliRangeGrid.addEventListener("keydown", function (e) {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const rows = rangeRows();
    let i = rows.findIndex(function (r) { return r.classList.contains("active"); });
    i = Math.min(rows.length - 1, Math.max(0, i + (e.key === "ArrowDown" ? 1 : -1)));
    e.preventDefault();
    rows[i].focus();
    rows[i].click();
  });
  biliCancel.addEventListener("click", closeBiliModal);
  biliMask.addEventListener("click", (e) => { if (e.target === biliMask) closeBiliModal(); });

  /* 主路径：CDP 直采。不装插件、不粘 cookie，只要求浏览器登录过 B站 + 开过「允许远程调试」。 */
  biliGoLive.addEventListener("click", async () => {
    closeBiliModal();
    const days = biliDays;
    await discardPreviousData();
    pushMsg("user", "采集 B站「" + biliDaysLabel() + "」的观看记录");
    const p = pushMsg("agent", "正在连接浏览器…", true);
    const stopProg = startProgress(p);
    try {
      const r = await fetch(API + "/api/bilibili/live/collect", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ days: days, session_id: agentSessionId }),
      });
      const d = await r.json();
      p.classList.remove("typing");
      if (stopProg) stopProg();

      if (d.ok) {
        dataReady = true;
        analyzed = false;          // 新的一轮采集，别把上一份报告的「已分析」留着
        updateStartState();
        el.statusText.textContent = "数据就绪";
        const got = `采集完成：${d.count} 条` + (d.span ? `（${d.span}）` : "") + "。";
        p.textContent = agentMode
          ? got + "\n\n" + AGENT_TALK.collected
          : got + "\n\n点「开始检测」出报告。";
        cprogDone("B站采集完成", `${d.count} 条` + (d.span ? ` · ${d.span}` : ""));
        if (agentMode) {
          // 对话模式：自动接着用户刚才那句任务跑，不再让用户找按钮
          afterDataReady();
        } else {
          pushMsg("agent", el.startBtn.disabled
            ? "采集完成，数据已存在本机；准备好后点「开始检测」。"
            : "「开始检测」已点亮，点它出报告 🎉");
        }
        return;
      }
      if (d.need_login) {
        if (d.via === "builtin") {
          // 内置浏览器没登录：窗口已经停在 B站 登录页，让它到最前，用户登录完再来一次。
          p.textContent = "B站 还没在程序自带的浏览器里登录。\n\n" +
            "我已经把那个浏览器窗口打开了（停在 B站 页面）——在里面用手机扫码或账号密码登录一次，" +
            "然后回来再点「开始采集」。登录态留在本机，之后不用再登。\n\n" +
            "这个浏览器是程序自带的，不用安装、不改系统设置，也不会动你平时用的 IE。";
          cprogError("等待登录 B站", "在内置浏览器窗口里登录后，再点一次「开始采集」");
          httpJSON("POST", API + "/api/douyin/browser/open",
            { platform: "bilibili" }, 180000).catch(function () {});
          return;
        }
        p.textContent = "浏览器里的 B站 还没登录。\n\n" +
          "我已经把那个 B站 标签页留在前台了（没有关掉），你在里面登录一次，" +
          "然后回到本页再点「开始采集」——之后就不用再登录了。\n\n" +
          "如果那个页面明明显示已登录，说明调试连到的是浏览器的另一个用户配置：" +
          "在同一个浏览器窗口里登录一次即可。\n" +
          "（页面：" + (d.url || "?") + " · 返回码 " + (d.nav_code != null ? d.nav_code : "?") + "）";
        cprogError("需要先登录 B站", "在打开的 B站 页面登录后重试");
        return;
      }
      if (d.need_navigate) {
        p.textContent = "没能打开 B站 页面。\n\n" +
          "最可能是浏览器把新标签页拦了——看一下地址栏右边有没有「弹出式窗口已阻止」，" +
          "点允许后重试。\n\n地址：" + (d.url || "空白页");
        cprogError("B站页面没打开", "允许弹出窗口后重试");
        return;
      }
      if (d.need_retry) {
        p.textContent = "已经打开 B站 页面，但读取登录状态没成功（页面可能还在加载）。\n\n" +
          "等页面加载出来后，再点一次「开始采集」。";
        cprogError("B站页面还没准备好", "再点一次「开始采集」");
        return;
      }
      if (d.need_debug) {
        p.textContent = "浏览器还没允许调试连接。\n\n" +
          "① 新标签打开 edge://inspect/#remote-debugging\n" +
          "② 勾上「允许远程调试」\n" +
          "③ 回来再点一次「开始采集」\n\n" +
          "（浏览器如果这时弹出一个要求授权的浮窗，点「允许」即可；只需一次。）\n" +
          "原始提示：" + (d.error || "");
        cprogError("需要授权浏览器", "勾「允许远程调试」后重试");
        return;
      }
      p.textContent = "采集失败：" + (d.error || "未知原因");
      cprogError("B站采集失败", String(d.error || "").slice(0, 80));
    } catch (e) {
      p.classList.remove("typing");
      if (stopProg) stopProg();
      p.textContent = "连不上后端（" + (e && e.message ? e.message : e) + "）。请确认启动窗口还在。";
      cprogError("连不上后端", "重新启动一次服务再试");
    }
  });

  /* ---------- 大号进度条（画在「执行过程」框里） ----------
     采集时由后端 /api/collect/progress 给真实百分比（连接→登录→逐页拉取→整理→入库），
     这里每 0.7s 轮询一次推进；检测阶段由 SSE 的步骤数推进。
     对话里只留一行文字，不再把进度条塞进气泡。 */
  const CP = { last: -1, hideTimer: null, polling: false, phaseSwitched: false, retryFn: null };

  /* 进度条右下角的两个按钮：采集中的「取消」、失败后的「重试」。
     单独抽出来是因为四个状态函数（show/set/wait/done/error）都要管它们的显隐。 */
  function cprogActions(opts) {
    opts = opts || {};
    const cancel = !!opts.cancel;
    CP.cancelling = false;       // 每次重置状态都从「没在取消」开始
    if (el.cprogCancelBtn) {
      el.cprogCancelBtn.hidden = !cancel;
      el.cprogCancelBtn.disabled = false;
      el.cprogCancelBtn.textContent = "取消采集";
    }
    if (el.cprogRetryBtn) {
      el.cprogRetryBtn.hidden = !opts.retry;
      el.cprogRetryBtn.disabled = false;
      el.cprogRetryBtn.textContent = "重试";
    }
    // 「用示例数据继续」：只有采集这条路走不通时才出现（只有 IE 的机器就是这样）
    if (el.cprogDemoBtn) {
      el.cprogDemoBtn.hidden = !opts.demo;
      el.cprogDemoBtn.disabled = false;
    }
    CP.retryFn = typeof opts.retry === "function" ? opts.retry : null;
  }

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

  function cprogShow(title, detail, opts) {
    if (!el.cprog) return;
    clearTimeout(CP.hideTimer);
    el.cprog.hidden = false;
    el.cprog.classList.remove("is-done", "is-error", "is-wait");
    cprogActions(opts);          // 采集中才显示「取消」；普通任务不显示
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
  function cprogWait(title, detail, opts) {
    if (!el.cprog) return;
    clearTimeout(CP.hideTimer);
    el.cprog.hidden = false;
    el.cprog.classList.remove("is-done", "is-error");
    el.cprog.classList.add("is-wait");
    cprogActions(opts);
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
    cprogActions({});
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

  function cprogError(title, detail, opts) {
    if (!el.cprog) return;
    el.cprog.hidden = false;
    el.cprog.classList.remove("is-wait", "is-done");
    el.cprog.classList.add("is-error");
    cprogActions({ retry: (opts || {}).retry, demo: (opts || {}).demo });
    if (title) el.cprogTitle.textContent = title;
    el.cprogPct.innerHTML = "!";
    el.cprogDetail.textContent = detail || "出错了";
    clearTimeout(CP.hideTimer);
    // 带「重试」或「示例数据」时多留一会儿，6 秒关掉用户根本来不及点
    const wait = (opts && (typeof opts.retry === "function" || opts.demo)) ? 60000 : 6000;
    CP.hideTimer = setTimeout(() => {
      el.cprog.hidden = true;
      cprogRestorePhase();
    }, wait);
  }

  /* 「取消采集」：抖音翻上千页要好几分钟，以前只能等或关窗口（关窗口已采的数据全丢）。
     现在点了就把标志传到后端，翻页循环下一轮停，已采部分照常入库。 */
  if (el.cprogCancelBtn) {
    el.cprogCancelBtn.addEventListener("click", async () => {
      el.cprogCancelBtn.disabled = true;
      el.cprogCancelBtn.textContent = "取消中…";
      CP.cancelling = true;
      try {
        await fetch(API + "/api/collect/cancel", { method: "POST" });
        if (el.cprogDetail) {
          el.cprogDetail.textContent = "正在停止：当前这页读完就收尾，已采到的数据会保留…";
        }
      } catch (e) {
        el.cprogCancelBtn.disabled = false;
        el.cprogCancelBtn.textContent = "取消采集";
      }
    });
  }

  /* 「用示例数据继续」：采集不可用时的出口，见 loadDemoData */
  if (el.cprogDemoBtn) {
    el.cprogDemoBtn.addEventListener("click", () => {
      el.cprogDemoBtn.hidden = true;
      loadDemoData("cocoon");
    });
  }

  /* 「重试」：失败时不用退回数据源重新选一遍，原参数重跑一次 */
  if (el.cprogRetryBtn) {
    el.cprogRetryBtn.addEventListener("click", () => {
      const fn = CP.retryFn;
      CP.retryFn = null;
      el.cprogRetryBtn.hidden = true;
      if (typeof fn === "function") fn();
    });
  }

  /* 采集要跑多久：以前进度条只报百分比，抖音 30 天要翻好几分钟，
     用户只能盯着一个不动的数字干等。这里用「已用时间 / 已完成比例」外推剩余。 */
  function fmtDur(sec) {
    sec = Math.max(0, Math.round(Number(sec) || 0));
    const m = Math.floor(sec / 60), s = sec % 60;
    return m ? `${m} 分 ${s} 秒` : `${s} 秒`;
  }

  function startProgress(p, opts) {
    if (p) p.classList.remove("typing");
    cprogShow("正在采集", "正在连接浏览器…", opts);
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
        // 剩余时间只在进度真正推进后才有参考意义：pct 太小时外推会给出荒谬的大数字
        const used = Number(d.elapsed || 0);
        const eta = (pct >= 5 && pct < 99 && used > 3) ? Math.round(used * (100 - pct) / pct) : 0;
        const tail = used > 1
          ? ` · 已用 ${fmtDur(used)}${eta > 0 ? "，预计还需 " + fmtDur(eta) : ""}`
          : "";
        // 后面还有「整理入库」两段，别让界面停在 100% 等着
        const shown = CP.cancelling ? "正在停止，当前这页读完就收尾…" : (d.detail || "");
        cprogSet(Math.min(96, pct), shown + tail, CP.cancelling ? "正在停止采集" : title);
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

  biliBtn.addEventListener("click", () => {
    if (!checkPrivacy()) return;
    currentSample = "bilibili";
    biliBtn.classList.add("active"); douyinBtn.classList.remove("active");
    openRangeModal("bili");
  });
  /* ---------- 抖音扫码采集（浏览器插件协作） ---------- */
  const dyMask = $("dyMask"), dyQr = $("dyQr"), dyQrPh = $("dyQrPh");
  const dyTitle = $("dyTitle"), dySteps = $("dySteps");
  const dyCancel = $("dyCancel");
  const dyLoginGo = $("dyLoginGo");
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
    if (dyLoginGo) { dyLoginGo.hidden = true; dyLoginGo.onclick = null; }
    if (s.qr && dyQr.getAttribute("src") !== s.qr) {
      dyQr.src = s.qr;
      dyQr.hidden = false;
      dyQrPh.hidden = true;
    }
    if (s.state === "error") {
      dyQr.hidden = true;
      dyQrPh.hidden = false;
      dyQrPh.textContent = s.error || s.message || "未知错误";
    }
    // 迟迟等不到二维码：多半是没装采集助手
    if (s.state === "waiting_qr" && dySecs > 22 && dyQr.hidden) {
      dyQrPh.textContent =
        "没有收到抖音的二维码。\n\n" +
        "通常是浏览器里还没装「Viewsprouter 数据采集助手」：\n" +
        "安装浏览器插件（解压后在扩展页加载已解压的文件夹）→ 刷新抖音页重试。\n\n" +
        "已经装了就关掉抖音标签页，重新点一次「抖音」。";
    }
  }

  function dyClose() {
    if (dyTimer) { clearInterval(dyTimer); dyTimer = null; }
    try { dyStopWatch(); } catch (e) {}
    dyMask.hidden = true;
  }

  /* ── 抖音登录入口（「只有 IE」这条路的正解） ─────────────────────────
     抖音的观看历史接口必须先有登录态。只有 IE 的机器上，登录态只能来自 IE
     自己的 cookie 库，所以这里的做法和 B站 完全一致：
       ① 点按钮 → 用 IE 打开抖音；② 用户登录一次；③ 回来点「我登录好了」，
          后端读 cookie 验证通过就直接开始采集。
     关键：没登录时**不再跑一遍注定失败的采集，也绝不退回内置示例数据** ——
     示例数据和用户的抖音账号无关，拿它出报告等于骗人。 */
  function dyShowLogin(reason, days) {
    dyMask.hidden = false;
    dyQr.hidden = true;
    dyQr.removeAttribute("src");
    dyQrPh.hidden = false;
    dyQrPh.textContent =
      "① 点下面的按钮，我会在 IE 里打开抖音\n" +
      "② 用你的账号登录（扫码或密码都行）\n" +
      "③ 回来点「我登录好了」，马上开始采集";
    dyTitle.textContent = "先登录抖音（只需一次）";
    dySteps.textContent = reason ||
      "登录态会留在 IE 自己那里，之后每次点一下就自动读取；不装任何东西、不开远程调试、不用换浏览器。";
    if (dyAltBody) dyAltBody.hidden = false;
    if (dyAltToggle) dyAltToggle.textContent = "收起备用方案";
    if (!dyLoginGo) return;

    dyLoginGo.hidden = false;
    dyLoginGo.disabled = false;
    dyLoginGo.textContent = "在 IE 里打开抖音登录";
    dyLoginGo.onclick = async function () {
      dyLoginGo.disabled = true;
      dyLoginGo.textContent = "正在打开 IE…";
      try {
        const r = await httpJSON("POST", API + "/api/ie-login/open",
          { session_id: agentSessionId, platform: "douyin" }, 15000);
        const d = (r && r.data) || {};
        if (!r || !r.ok || !d.ok) throw new Error(d.error || "打开 IE 失败");
        pushMsg("agent",
          "已经在 IE 里打开了抖音。\n用你的账号登录（扫码或密码都行），" +
          "登录后能看到自己的头像/昵称就说明好了，然后回到这里点「我登录好了，开始采集」。\n" +
          "登录态会留在 IE 自己那里，我只是读一下，不会上传、不碰密码。");
        dyQrPh.textContent =
          "① 已在 IE 里打开抖音\n② 用你的账号登录（扫码或密码都行）\n③ 回到这里点下面的按钮";
        dySteps.textContent = "登录成功后不用刷新本页，直接点下面这个按钮就行";
        dyLoginGo.disabled = false;
        dyLoginGo.textContent = "我登录好了，开始采集 →";
        dyLoginGo.onclick = function () { dyConfirmLogin(days); };
      } catch (e) {
        dyLoginGo.disabled = false;
        dyLoginGo.textContent = "在 IE 里打开抖音登录";
        dySteps.textContent = "没能自动打开 IE：" + (e && e.message ? e.message : e) +
          " —— 手动打开 IE 访问 douyin.com 登录一次，回来点这个按钮也一样。";
      }
    };
  }

  async function dyConfirmLogin(days) {
    if (!dyLoginGo) return;
    dyLoginGo.disabled = true;
    dyLoginGo.textContent = "正在确认登录态…";
    try {
      const r = await httpJSON("GET", API + "/api/ie-login/check?platform=douyin", null, 15000);
      const d = (r && r.data) || {};
      if (d.ok && d.logged_in) {
        dyClose();
        removeDataCard();
        pushMsg("agent", "登录态拿到了（读到 " + ((d.names || []).join("、") || "sessionid") +
          "），现在开始采集你的抖音记录。");
        setTimeout(function () { douyinStart(days || 0); }, 200);
        return;
      }
      dyLoginGo.disabled = false;
      dyLoginGo.textContent = "我登录好了，再确认一次 →";
      dyLoginGo.onclick = function () { dyConfirmLogin(days); };
      dySteps.textContent = "还没在 IE 的 cookie 里读到抖音登录态。\n" +
        "确认那一步真的登录成功了（页面上能看到自己的头像/昵称），深色模式下 IE 有时会拦住第三方 cookie ——" +
        "把这一个标签页关掉，再点上面的按钮重开一次试试。";
    } catch (e) {
      dyLoginGo.disabled = false;
      dyLoginGo.textContent = "我登录好了，再确认一次 →";
      dyLoginGo.onclick = function () { dyConfirmLogin(days); };
      dySteps.textContent = "确认登录态失败：" + (e && e.message ? e.message : e) +
        "（确认软件还在运行，那个黑色窗口别关）";
    }
  }

  /* ── 内置浏览器（随包带的 Chromium）这条路 ─────────────────────────
     抖音网页版是现代前端，IE11 打开是白屏 —— 在 IE 里永远登不上。
     所以「只有 IE」的机器上，程序自己带一个浏览器：点「抖音」就把它拉起来，
     手机扫一下窗口里的二维码，扫完这边自动接着采。
     浏览器和登录态都留在本机，下次不用再扫。全程不碰示例数据。 */
  let dyWatchTimer = null;

  function dyStopWatch() {
    if (dyWatchTimer) { clearInterval(dyWatchTimer); dyWatchTimer = null; }
  }

  async function dyBundledStatus() {
    try {
      const r = await httpJSON("GET", API + "/api/douyin/browser/status", null, 15000);
      return (r && r.data) || null;
    } catch (e) { return null; }
  }

  function dyScanPanel(ph) {
    dyMask.hidden = false;
    dyQr.hidden = true;
    dyQr.removeAttribute("src");
    dyQrPh.hidden = false;
    dyQrPh.textContent = ph ||
      "① 已经为你打开抖音（在另一个窗口里）\n② 点窗口右上角的「登录」，用手机抖音扫码\n③ 扫完这里会自动开始采集";
    dyTitle.textContent = "用手机抖音扫码登录";
    dySteps.textContent = "浏览器是程序自带的，不用安装、不用改任何设置；登录态留在本机，下次不用再扫。";
    if (dyAltToggle) dyAltToggle.textContent = "遇到问题？";
    if (dyAltBody) dyAltBody.hidden = true;
    if (dyLoginGo) {
      dyLoginGo.hidden = false;
      dyLoginGo.disabled = true;
      dyLoginGo.textContent = "正在准备浏览器…";
    }
  }

  async function dyOpenBundled(days) {
    dyStopWatch();
    dyScanPanel();
    let r = null;
    try {
      r = await httpJSON("POST", API + "/api/douyin/browser/open",
        { days: days || 0 }, 180000);      // 首次要解压约 80MB，给足时间
    } catch (e) {
      r = { ok: false, data: { error: (e && e.message) || String(e) } };
    }
    const d = (r && r.data) || {};
    if (!r || !r.ok || !d.ok) {
      dyQrPh.textContent = "内置浏览器没能启动：" + (d.error || "未知原因") +
        "\n\n点下面的按钮再试一次；实在起不来就导入你自己的记录文件。";
      dySteps.textContent = "这里不会拿示例数据顶替 —— 那份数据跟你的账号无关。";
      if (dyLoginGo) {
        dyLoginGo.disabled = false;
        dyLoginGo.textContent = "重试打开内置浏览器";
        dyLoginGo.onclick = function () { dyOpenBundled(days); };
      }
      return false;
    }
    if (d.logged_in) {
      dyClose();
      return true;
    }
    dyQrPh.textContent =
      "① 抖音已经在另一个窗口里打开了\n② 点窗口右上角的「登录」，用手机抖音扫码\n③ 扫完这里会自动开始采集";
    dyTitle.textContent = "用手机抖音扫码登录";
    dySteps.textContent = "扫完不用点任何按钮，这边会自动接上。";
    if (dyLoginGo) { dyLoginGo.hidden = true; }
    dyStopWatch();
    dyWatchTimer = setInterval(async function () {
      const s = await dyBundledStatus();
      if (s && s.logged_in) {
        dyStopWatch();
        dyClose();
        removeDataCard();
        pushMsg("agent", "扫码登录成功，开始读取你的抖音观看记录…");
        setTimeout(function () { douyinStart(days || 0); }, 200);
      }
    }, 2500);
    return false;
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

    /* 抖音的观看历史必须先登录。而抖音网页版是现代前端，IE11 打开是白屏 ——
       「在 IE 里登录」对抖音是死路。所以走随包携带的浏览器：
       拉起来 → 手机扫码 → 这边自动开始采集。没登录态就绝不往下采，也不许用示例数据。 */
    {
      const st = await dyBundledStatus();
      const hasBuiltin = !!(st && st.bundled);
      if (hasBuiltin && !st.logged_in) {
        pushMsg("agent",
          "抖音的观看历史必须登录后才能读。\n" +
          "这台机器只有 IE，而抖音网页版在 IE 里打不开（白屏），" +
          "所以我把程序自带的浏览器拉起来 —— 不用你装任何东西，" +
          "用手机抖音扫一下窗口里的二维码，扫完这里会自动接着采集。");
        dyOpenBundled(days);
        return;
      }
      if (!hasBuiltin && !(live && live.ready)) {
        let logged = null;
        try {
          const lr = await httpJSON("GET", API + "/api/ie-login/check?platform=douyin", null, 12000);
          const ld = (lr && lr.data) || {};
          if (ld.ok) logged = !!ld.logged_in;
        } catch (e) { logged = null; }
        if (logged === false) {
          pushMsg("agent",
            "抖音的观看历史必须先登录才能读。\n" +
            "这台机器只有 IE 也没问题 —— 走法是这样：我在 IE 里打开抖音，你登录一次，" +
            "我直接读 IE 里的登录态去取数据，不装任何东西、不开远程调试。\n" +
            "（不会拿内置示例数据顶替你的记录：那份数据和你无关，出了报告也是假的。）");
          dyShowLogin("还没在 IE 里读到抖音登录态。登录一次就好，之后不用再登录。", days);
          return;
        }
      }
    }

    // 没有可驱动的浏览器也要试着采：后端有「IE 登录态直连」这条路，
    // 只有 IE 的机器把 sessionid 从 IE 的 cookie 库里读出来就能直接请求接口。
    // 只有连 /api/douyin/live/status 都拿不到时才走弹窗兜底。
    if (live) {
      const label = live.ready_label ||
        ((live.browsers && live.browsers.length) ? "浏览器" : "IE");
      const rangeTxt = days > 0 ? "「最近 " + days + " 天」" : "「全部历史」";
      const p = pushMsg("agent", live.ready
        ? (live.ready_id === "builtin"
            ? `正在用内置浏览器读取抖音数据（范围：${rangeTxt}）…\n浏览器窗口可以最小化，读取在后台继续，不用盯着它`
            : `正在连接你的 ${label}，读取抖音数据（范围：${rangeTxt}）…\n（抖音标签页一跑起来就会自动切回本页，剩下的读取在后台继续，不用盯着它）`)
        : `本机没有可驱动的浏览器，正在准备内置浏览器（范围：${rangeTxt}）…\n第一次会解压约 80MB，几十秒就好`, true);
      let decided = false;
      dyBusy = true;
      const stopProg = startProgress(p, { cancel: true });   // 采集中显示「取消采集」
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
            bits.push("收藏 0");
          } else {
            bits.push(c.favorite ? `收藏 ${c.favorite}` : "收藏 0");
          }
          if (d.cancelled) {
            // 中途取消：已经翻到的部分照常入库，别让用户以为白等了
            p.classList.remove("typing");
            p.textContent = `已取消采集，保留已读到的部分：${bits.join(" · ")}。\n` +
              "想要完整范围可以重新采一次（换更小的范围会快很多）。";
            cprogDone("已取消采集", `${bits.join(" · ")}，已采到的数据已保留`);
            returnToApp();
            applyImported(d, "抖音浏览器采集");
            return;
          }
          // 只报结果和下一步；翻页停止原因、时间口径这些实现细节不往界面上堆
          p.textContent = `已读到抖音数据（${rangeTxt}）：${bits.join(" · ")}。` +
            (d.favorite_unsupported ? "\n收藏这次没采集到，其余数据不受影响。" : "") +
            `\n正在解析…（浏览器已自动切回本页）`;
          cprogDone("抖音采集完成",
            `${bits.join(" · ")}，耗时 ${d.elapsed ? d.elapsed + "s" : "-"}，已切回本页`);
          returnToApp();
          applyImported(d, "抖音浏览器采集");
          return;
        }
        const emsg = String(d.error || "未知原因");
        if (d.need_login) {
          if (d.via === "builtin") {
            // 内置浏览器还没登录：直接把扫码窗口摆出来，扫完自动接着采。
            p.textContent = "抖音还没登录。我已经把内置浏览器打开了 —— " +
              "用手机抖音扫一下窗口里的二维码，扫完这里会自动开始采集。";
            cprogError("等待扫码登录", "手机抖音扫窗口里的二维码，扫完会自动继续");
            dyOpenBundled(days);
            return;
          }
          // 登录是唯一硬前置：直接把「在 IE 里登录抖音」的入口摆出来（不自动开窗口，
          // 由用户点一下按钮再跳转），采到真数据之前绝不降级成示例数据。
          p.textContent = d.via === "ie_cookie"
            ? "抖音还没登录。这台机器只有 IE 也照样能采 —— 点下面弹窗里的按钮，" +
              "我在 IE 里打开抖音，你登录一次（扫码或密码都行），回来确认一下就开始采集。"
            : `抖音还没登录。点下面弹窗里的按钮，在 IE 里登录一次，之后都不用再登录。`;
          cprogError("抖音还没登录", "点弹窗里的按钮，在 IE 里登录抖音后再继续");
          dyShowLogin(emsg, days);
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
          cprogError("浏览器响应超时", "再点「重试」即可，不用重新授权",
            { retry: () => douyinStart(days) });
          returnToApp();
          return;
        }
        p.textContent = "自动读取没成功：" + emsg +
          "\n\n下面给你两条备用路径，随便选一条都能拿到数据。";
        cprogError("自动读取没成功", emsg.slice(0, 90), { retry: () => douyinStart(days) });
        returnToApp();
      } catch (e) {
        p.classList.remove("typing");
        p.textContent = "连接浏览器失败：" + e + "\n下面给你备用路径。";
        cprogError("连接浏览器失败", String(e).slice(0, 90), { retry: () => douyinStart(days) });
        returnToApp();
      } finally {
        dyBusy = false;
        stopProg();
      }
      if (!decided) { /* 继续走兜底 */ }
    }

    // 走到这里只有一个原因：连 /api/douyin/live/status 都拿不到，采集根本没发出去。
    // 出口仍然只有「登录」—— 绝不摆「用示例数据」，那份数据和用户账号无关。
    dyShowLogin("这次采集没启动起来（读不到浏览器状态）。先重试一次；也可以在 IE 里登录一次抖音，我直接读登录态取数据。", days);
    pushMsg("agent",
      "这次采集没启动起来（读不到浏览器状态，多半是后端刚好在忙）。\n" +
      "点弹窗里的按钮重试；或者直接在 IE 里登录一次抖音 —— 登录后我读 IE 的登录态去取数据，不装任何东西。");
  }

  douyinBtn.addEventListener("click", () => {
    if (!checkPrivacy()) return;
    douyinBtn.classList.add("active"); biliBtn.classList.remove("active");
    openRangeModal("dy");
  });

  biliGoDy.addEventListener("click", async () => {
    closeBiliModal();
    await discardPreviousData();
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
  /* ================= 导入任意平台的观看记录 ================= */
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
    lastImportedLabel = sourceLabel || "导入的记录";
    dataReady = true;
    analyzed = false;
    el.statusText.textContent = (sourceLabel || "导入") + "数据就绪";
    [el.biliBtn, el.douyinBtn].forEach((b) => b && b.classList.remove("active"));
    const warn = (d.warnings && d.warnings.length)
      ? "\n\n" + d.warnings.map((w) => "说明：" + w).join("\n")
      : "";
    pushMsg("agent",
      `${sourceLabel || "导入"}成功：${importStats(d)}。` +
      (d.category_preview && d.category_preview.length ? `\n分类：${d.category_preview.join("、")}` : "") +
      warn +
      (agentMode
        ? "\n\n" + AGENT_TALK.imported
        : "\n\n点「开始检测」出报告；想让结论更贴合你，也可以先在对话里说一句现在的状态。"));
    updateStartState();
    afterDataReady();   // 对话模式：导完记录自动接着刚才那句跑（手动模式内部直接 return）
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
    wrap.innerHTML = `<div class="msg-avatar">${who === "user" ? "你" : "BW"}</div><div class="msg-body"><div class="msg-name">${who === "user" ? "你" : "Viewsprouter"}</div><p></p></div>`;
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
    running = state;
    el.statusDot.classList.toggle("running", state);
    el.statusText.textContent = state ? "运行中" : "空闲";
    // 按钮只交给 updateStartState 这一个真源决定。以前直接写
    // disabled = state，检测失败或连接中断时会无条件点亮按钮，
    // 可那一刻可能压根没有新数据，点了就白跑一趟。
    updateStartState();
  }

  const TOOL_NAMES = {
    planner: ["任务拆解", "Agent 自主规划步骤概览"],
    collect_bilibili: ["采集B站记录", "先连上浏览器把观看记录采回来"],
    read_records: ["读取观看记录", "解析 CSV 并校验字段"],
    compute_metrics: ["计算五维指标", "调 C++ 引擎批量计算"],
    profile_psych: ["茧型诊断", "判定茧型并给出四段可核对的诊断"],
    search_resources: ["网上找博主", "按缺的方向搜真实 UP 主与视频"],
    make_chart: ["生成雷达图", "五维健康分 SVG"],
    make_report: ["组装报告", "拼装单文件 HTML"],
    write_document: ["生成文档", "落盘文档类成品"],
    create_summary: ["生成摘要", "基于检测结果生成结构化文档"],
    export_docx: ["导出 Word", "Markdown → .docx"],
    export_pptx: ["导出 PPT", "封面 + 要点 + 表格 → .pptx"],
    make_table: ["生成表格", "结构化数据 → Excel / CSV"],
    query_records: ["查询记录", "按分区/作者/时段做聚合统计"],
    read_file: ["读文件", "读取工作区里的文本文件"],
    answer_user: ["回复用户", "直接用文字回答，不生成文件"],
    ask_user: ["向用户追问", "缺少关键信息，等待用户确认"],
    finish: ["完成", ""],
  };

  /* 把检测前对话里用户说过的话压成任务原话，交给主循环自行理解 */
  /* 对话模式：一句话直接进主循环，不再先「了解你」问诊、再另起一个任务 */
  /* 「抖音采集 / 采集B站」是明确动作：即使本机已有别的平台数据，也要重新采指定平台。
     普通提到平台名（如「多给点抖音的资源」）不算，避免把追问误判成重新采集。 */
  const COLLECT_INTENT = /(采集|收集|抓取|抓|读取)(?:一下|一次|一遍)?\s*(抖音|douyin|b站|哔哩哔哩|bilibili)|(抖音|douyin|b站|哔哩哔哩|bilibili)\s*(采集|收集|抓取|抓|读取)/i;
  function collectTargetOf(text) {
    const m = String(text || "").match(COLLECT_INTENT);
    if (!m) return "";
    return /抖音|douyin/i.test(m[0]) ? "douyin" : "bilibili";
  }

  async function agentSend(text) {
    pushMsg("user", text);
    agentHistory.push({ role: "user", content: text });
    currentTaskText = text;
    if (running) { pushMsg("agent", AGENT_TALK.busy); return; }
    const forcePlatform = collectTargetOf(text);
    if (forcePlatform) {
      // 不让上一轮的平台/数据状态继续冒充这一轮的数据源
      currentSample = forcePlatform;
      dataReady = false;
      lastImportedLabel = "";
      [el.biliBtn, el.douyinBtn].forEach(function (b) { if (b) b.classList.remove("active"); });
    }
    if (!dataReady) {
      // 以前这里直接 return，把话说成「我先等你采一次」再挂一张按钮卡——
      // 结果是模型压根没收到这句话，用户还得自己手点。
      // 现在放开：允许没有数据就提交，主循环会先调 collect_bilibili 自己采。
      // 采集失败时后端会回一条失败步骤，这里再补一张手动卡兜底（手动模式也还在）。
      pendingAgentTask = "";
      if (agentMode) {
        // 兜底：万一自动采集失败，用户点下面那张手动卡采完后，还能接着这句续跑
        queueAgentTask(text);
        await runLive(false, true);
        return;
      }
      queueAgentTask(text);
      const brief = text.length > 24 ? text.slice(0, 24) + "…" : text;
      pushMsg("agent", AGENT_TALK.needData(brief));
      pushCard("action", {});
      return;
    }
    pendingAgentTask = "";
    // 有报告、且这句话不是「重新检测/换一批」时，按报告追问处理：
    // 后端会基于那份报告的真实数据回答，而不是重跑一遍检测。
    const NEW_ANALYSIS = /重新检测|重新分析|再检测|再分析|再出一份|再生成一份|重新生成|换一批|换一组|重做|从头|重新来/;
    const isFollowup = !!(lastReportId && !NEW_ANALYSIS.test(text));
    await runLive(isFollowup);
  }

  function buildTaskText() {
    if (agentMode && currentTaskText) return currentTaskText;
    const said = intakeHistory.filter((m) => m.role === "user").map((m) => m.content);
    return said.slice(-3).join("；");
  }

  /* 把检测前的对话压成一句「用户自述」，写进报告与画像 */
  function buildIdentity() {
    if (agentMode) {
      const said = agentHistory.filter((m) => m.role === "user").map((m) => m.content);
      return said.length ? "用户自述：" + said.slice(-3).join("；") : "匿名用户";
    }
    if (!intakeAnswers.length) return skippedIntake ? "匿名用户（跳过自述）" : "匿名用户";
    const parts = [];
    if (intakeAnswers[0]) parts.push(`现状自评：${intakeAnswers[0]}`);
    if (intakeAnswers[1]) parts.push(`期望目标：${intakeAnswers[1]}`);
    if (intakeAnswers[2]) parts.push(`补充：${intakeAnswers[2]}`);
    return parts.join("；");
  }

  /* ============ 长任务兜底：报告落盘后自动接回 ============
     search_resources 这一步要联网抓十几个方向，期间后端不推任何 step 事件，
     进度条停在 64% 看着像死机；用户一刷新，SSE 断了，界面回到起点，
     但后台线程其实还在跑，报告仍会生成。这里做两件事：
       ① 等待期间持续更新文案与百分比，让人知道没死、别刷新
       ② 报告一旦落盘（/api/reports 查到新文件）就自动接回显示，刷新也不白跑 */
  let reportWatchTimer = null;

  function stopReportWatch() {
    if (reportWatchTimer) { clearInterval(reportWatchTimer); reportWatchTimer = null; }
  }

  function clearPendingTask() {
    try { sessionStorage.removeItem("mb_pending"); } catch (e) {}
  }

  function startReportWatch(startedAt, recovering) {
    stopReportWatch();
    let ticks = 0;
    const tick = async () => {
      ticks++;
      const sec = ticks * 5;
      // 前四步由 step_end 自己报进度；从第五步（联网抓资源）起才接管文案
      const onHunt = recovering || parseInt(el.stepCount.textContent, 10) >= 4;
      if (el.cprog && !el.cprog.hidden && onHunt && !el.cprog.classList.contains("is-error")) {
        cprogSet(Math.min(88, 64 + Math.floor(sec / 3)),
                 recovering
                   ? `上次检测还在后台跑 · 已等待 ${sec} 秒，报告出来会自动显示`
                   : `正在联网抓破茧资源 · 已等待 ${sec} 秒（约 1–2 分钟，请勿刷新）`,
                 recovering ? "正在接回上次的检测" : "正在执行任务");
      }
      if (ticks > 120) { stopReportWatch(); clearPendingTask(); return; }  // 最多守 10 分钟
      try {
        const d = await fetch(withSid(API + "/api/reports"), { cache: "no-store" }).then((r) => r.json());
        const fresh = ((d && d.items) || []).find((x) => (x.mtime || 0) >= startedAt);
        if (!fresh || !fresh.rid) return;
        stopReportWatch();
        clearPendingTask();
        // SSE 还连着就等 done 事件按原流程收尾；只有断线/刷新才由这里接回
        if (!recovering || lastReportId === fresh.rid) return;
        if (agentMode) {
          lastReportId = fresh.rid;
          openDrawer(fresh.rid);   // 接回的报告同样自动打开
        } else {
          showReport(fresh.rid);
        }
        loadReportHistory(fresh.rid);
        cprogDone("检测完成", "报告已生成，已自动接回显示");
        pushMsg("agent", agentMode
          ? "上次的检测已经跑完，报告已自动打开，卡片贴在对话最下面。"
          : "上次的检测已经跑完，报告已自动接回显示。");
        // 产物卡最后贴，保证排在对话流最下面
        if (agentMode) {
          pushCard("artifact", {
            rid: fresh.rid, title: "信息茧房检测报告",
            subtitle: "已自动接回 · 点击查看",
            word_url: "/api/report/" + fresh.rid + ".docx",
          });
          const h = $("drawerHandle"); if (h) h.hidden = true;
        }
        analyzed = true;
        if (el.sendBtn) el.sendBtn.disabled = false;
        setRunning(false);
        setPhase("done");
        el.startHint.textContent = "已完成，可以就报告提问";
      } catch (e) { /* 后端忙，下一拍再试 */ }
    };
    reportWatchTimer = setInterval(tick, 5000);
    tick();
  }

  function restorePendingReport() {
    if (!ONLINE) return;
    let p = null;
    try { p = JSON.parse(sessionStorage.getItem("mb_pending") || "null"); } catch (e) { return; }
    if (!p || !p.startedAt) return;
    if (Date.now() / 1000 - p.startedAt > 15 * 60) { clearPendingTask(); return; }
    cprogShow("正在接回上次的检测", agentMode
      ? "报告会以文件卡接回，不用重新发起" : "报告生成后会自动显示，请勿重复点「开始检测」");
    pushMsg("agent", agentMode ? AGENT_TALK.restorePending
      : "检测到上次未完成的检测：后台仍在跑，报告生成后会自动接回显示，不用重新点开始。");
    startReportWatch(p.startedAt, true);
  }

  /* ================= LIVE 模式（SSE 接后端） ================= */
  let currentRunIsFollowup = false;
  /* allowNoData：对话模式下本机还没观看记录也允许提交——主循环会先调
     collect_bilibili 自己采一次。手动模式不传，仍然走「先选数据源」的老路。 */
  /* ================= 数据来源兜底：内置示例数据 =================
     为什么要有这条路：自动采集要靠 CDP 驱动用户自己的 Edge/Chrome。
     机器上只有 IE（或没开远程调试）时，采集永远成功不了——以前的表现就是
     进度条停在 0%、对话停在「我先自己去采一次」，验收现场直接卡死。
     这里给一个一键入口：把安装包里的示例数据入库，走和「导入 CSV」完全相同的
     后端链路（_ingest），之后的检测/报告和真实数据一模一样。
     界面上明确写「示例数据」，不冒充用户本人的观看记录。 */
  let demoLoading = false;
  let mirrorStopFn = null;      // runLive 里那个「停进度镜像」的函数，兜底面板要能叫停它
  let activeStream = null;      // 当前事件流（IE11 下是轮询版），兜底时要能关掉

  function showDataFallback(reason, plat) {
    stopMirrorSafe();
    // 这一轮其实已经没救了（采集根本起不来），把运行态收干净，
    // 否则后面的示例数据传进来会因为 running=true 被 runLive 直接挡回。
    try {
      if (activeStream && typeof activeStream.close === "function") activeStream.close();
    } catch (e) {}
    activeStream = null;
    try { clearPendingTask(); } catch (e) {}
    try { stopReportWatch(); } catch (e) {}
    setRunning(false);
    setPhase("intake");
    cprogActions({});
    const isDy = plat === "douyin";
    // 抖音不给「示例数据」这个出口：那份数据和用户账号无关，拿它出报告等于骗人。
    cprogError("这次采集没成功", reason || "采集没有开始，换一条路也能出报告",
      isDy ? { retry: () => douyinStart(0) }
           : { retry: () => runLive(false), demo: true });
    pushDataCard(reason, plat);
    el.startHint.textContent = isDy ? "在 IE 里登录抖音，然后重试"
      : "可以登录 IE / 用示例数据 / 导入文件";
  }

  /* 进度条下面再放一张卡：三个出口都写成按钮，用户不用去左栏找 */
  function removeDataCard() {
    const c = document.querySelector("[data-vp-datacard]");
    if (c && c.parentNode) c.parentNode.removeChild(c);
  }

  /* 只是「提醒可以换条路」，不终止当前任务：模型慢的时候可能马上就好了 */
  function armDataFallback(reason, plat) {
    if (dataReady) return;
    const isDy = plat === "douyin";
    pushDataCard(reason, plat);
    if (el.cprog && !el.cprog.hidden) {
      cprogActions(isDy ? { cancel: true } : { cancel: true, demo: true });
      if (el.cprogDetail) {
        el.cprogDetail.textContent = isDy
          ? "还没开始采集：可以继续等，也可以点右下角「取消」后去 IE 里登录抖音"
          : "还没开始采集：可以继续等，也可以点右下角「用示例数据继续」";
      }
    }
  }

  /* ── 「只有 IE」这条路的正解 ─────────────────────────────────────────
     采集不需要浏览器自动化：IE 里登录过 B站/抖音，SESSDATA / sessionid 就落在 IE
     自己的 cookie 库里，后端读出来直接请求接口即可。所以这里只做两件事：
       ① 用 IE 打开登录页；② 用户登录完点确认，后端读 cookie 验证。
     全程不装软件、不开远程调试、不用换浏览器。 */
  let ieLoginReady = false;      // IE cookie 库里是否已有 B站 登录态

  async function beginIeLogin(btn, plat) {
    const isDy = plat === "douyin";
    const who = isDy ? "抖音" : "B站";
    const home = isDy ? "douyin.com" : "passport.bilibili.com";
    btn.disabled = true;
    btn.textContent = "正在打开 IE…";
    try {
      const r = await httpJSON("POST", API + "/api/ie-login/open",
        { session_id: agentSessionId, platform: isDy ? "douyin" : "bilibili" }, 15000);
      const d = (r && r.data) || {};
      if (!r || !r.ok || !d.ok) throw new Error(d.error || "打开 IE 失败");
      pushMsg("agent",
        "已经在 IE 里打开了" + who + "。\n" +
        "用你的账号登录（扫码或密码都行），登录后能看到自己的头像/昵称就说明好了，" +
        "然后回到这里点「我登录好了，开始采集」。\n" +
        "登录态会留在 IE 自己那里，我只是读一下，不会上传、不碰密码。");
      btn.disabled = false;
      btn.textContent = "我登录好了，开始采集 →";
      btn.onclick = () => confirmIeLogin(btn, plat);
    } catch (e) {
      btn.disabled = false;
      btn.textContent = "在 IE 里登录" + who + "（只需一次）";
      pushMsg("agent", "没能自动打开 IE：" + (e && e.message ? e.message : e) +
        "\n手动打开 IE 访问 " + home + " 登录一次，回来再点这个按钮就行。");
    }
  }

  async function confirmIeLogin(btn, plat) {
    const isDy = plat === "douyin";
    const who = isDy ? "抖音" : "B站";
    btn.disabled = true;
    btn.textContent = "正在确认登录态…";
    try {
      const r = await httpJSON("GET", withSid(API + "/api/ie-login/check" +
        (isDy ? "?platform=douyin" : "")), null, 15000);
      const d = (r && r.data) || {};
      if (d.ok && d.logged_in) {
        if (isDy) {
          removeDataCard();
          cprogDone("已取到 IE 登录态", "开始采集抖音记录…");
          pushMsg("agent", "登录态拿到了（读到 " + ((d.names || []).join("、") || "sessionid") +
            "），现在开始采集你的抖音记录。");
          setTimeout(() => { if (!dyBusy) douyinStart(0); }, 300);
          return;
        }
        ieLoginReady = true;
        removeDataCard();
        cprogDone("已取到 IE 登录态", "开始采集 B站 观看记录…");
        pushMsg("agent", "登录态拿到了（读到 " + ((d.names || []).join("、") || "SESSDATA") +
          "），现在开始采集你的观看记录。");
        setTimeout(() => { if (!running) runLive(false); }, 300);
        return;
      }
      btn.disabled = false;
      btn.textContent = "我登录好了，开始采集 →";
      pushMsg("agent",
        "还没读到登录态。按顺序确认三件事：\n" +
        "1）登录是在 **IE** 里做的（不是别的浏览器）；\n" +
        "2）登录后页面上能看到你的头像或昵称；\n" +
        "3）再点一次这个按钮。\n" +
        "如果还是不行，点「导入我的记录文件」也一样能出报告。");
    } catch (e) {
      btn.disabled = false;
      btn.textContent = "我登录好了，开始采集 →";
      pushMsg("agent", "检查登录态失败：" + (e && e.message ? e.message : e) +
        "\n确认软件还在运行（那个黑色窗口别关）。");
    }
  }

  function pushDataCard(reason, plat) {
    if (document.querySelector("[data-vp-datacard]")) return;   // 只放一张，别刷屏
    const isDy = plat === "douyin";
    const who = isDy ? "抖音" : "B站";
    const ready = isDy ? false : ieLoginReady;
    const card = _acNode("div", "agent-card ac-action");
    card.setAttribute("data-vp-datacard", "1");
    card.appendChild(_acHead("需要数据",
      ready ? "已读到 IE 里的 " + who + " 登录态" : "用 IE 登录一次，就能采真实数据", ""));
    const why = _acNode("div", "ac-foot",
      (reason ? reason + " " : "") +
      (isDy
        ? "抖音只能走真实登录：在 IE 里登录一次，登录态就存在 IE 自己那儿，" +
          "读出来直接请求接口——不装软件、不开远程调试、不用换浏览器。" +
          "（这里不放示例数据：那份数据和你的账号无关，出了报告也是假的。）"
        : ready
          ? "点下面的按钮直接开始采集；也可以换成示例数据或你自己的记录文件："
          : "只有 IE 也照样能采：在 IE 里登录过" + who + "，登录态就存在 IE 自己那儿，" +
            "读出来直接请求接口——不装软件、不开远程调试、不用换浏览器。") );
    card.appendChild(why);
    const acts = _acNode("div", "ac-actions");

    const ie = _acNode("button", "ac-btn",
      ready ? "用这份登录态开始采集 →" : "在 IE 里登录" + who + "（只需一次）");
    ie.type = "button";
    if (ready) {
      ie.onclick = () => { removeDataCard(); runLive(false); };
    } else {
      ie.onclick = () => beginIeLogin(ie, isDy ? "douyin" : "bilibili");
    }
    acts.appendChild(ie);

    if (!isDy) {
      const demo = _acNode("button", "ac-btn", "用内置示例数据继续 →");
      demo.type = "button";
      demo.onclick = () => { loadDemoData("cocoon"); };
      acts.appendChild(demo);
    }

    const imp = _acNode("button", "ac-btn", "导入我的记录文件");
    imp.type = "button";
    imp.onclick = () => { if (el.fileInput) el.fileInput.click(); };
    acts.appendChild(imp);

    const retry = _acNode("button", "ac-btn", "再试一次采集");
    retry.type = "button";
    retry.onclick = () => {
      const c = document.querySelector("[data-vp-datacard]");
      if (c && c.parentNode) c.parentNode.removeChild(c);
      if (isDy) { douyinStart(0); } else { runLive(false); }
    };
    acts.appendChild(retry);

    card.appendChild(acts);
    el.chatLog.appendChild(card);
    el.chatLog.scrollTop = el.chatLog.scrollHeight;
  }

  function stopMirrorSafe() {
    if (typeof mirrorStopFn === "function") {
      try { mirrorStopFn(); } catch (e) {}
      mirrorStopFn = null;
    }
  }

  async function loadDemoData(kind) {
    if (demoLoading) return false;
    demoLoading = true;
    const btns = document.querySelectorAll("[data-vp-datacard] .ac-btn, #cprogDemoBtn");
    Array.prototype.forEach.call(btns, (b) => { b.disabled = true; });
    try {
      const r = await httpJSON("POST", API + "/api/demo/load",
        { session_id: agentSessionId, kind: kind || "cocoon" }, 30000);
      const d = (r && r.data) || {};
      if (!r || !r.ok || !d.ok) {
        const msg = (d && (d.error || d.message)) || (`示例数据载入失败（HTTP ${r ? r.status : "?"}）`);
        pushMsg("agent", "示例数据没载进来：" + msg + "\n可以改用「导入我的记录文件」。");
        Array.prototype.forEach.call(document.querySelectorAll("[data-vp-datacard] .ac-btn, #cprogDemoBtn"),
          (b) => { b.disabled = false; });
        return false;
      }
      dataReady = true;
      currentSample = d.sample || "imported";
      lastImportedLabel = "内置示例数据（" + (d.count || 0) + " 条）";
      removeDataCard();
      updateStartState();
      cprogDone("示例数据已就绪", `已载入 ${d.count || 0} 条（${d.label || "内置示例"}），接着开始分析`);
      pushMsg("agent",
        `好，先不用浏览器了——已载入内置示例数据：${d.count || 0} 条${d.span ? "，跨度 " + d.span : ""}。` +
        `\n这批数据是随安装包一起发的演示样本（不是从你账号采的），用来把检测和报告跑通；` +
        `真实数据可以在左栏「导入记录」里换成你自己的 CSV。\n现在开始分析。`);
      setTimeout(() => { if (!running) runLive(false); }, 600);
      return true;
    } catch (e) {
      pushMsg("agent", "示例数据载入失败：" + (e && e.message ? e.message : e) +
        "\n确认软件还在运行（那个黑色窗口别关），再试一次。");
      Array.prototype.forEach.call(document.querySelectorAll("[data-vp-datacard] .ac-btn, #cprogDemoBtn"),
        (b) => { b.disabled = false; });
      return false;
    } finally {
      demoLoading = false;
    }
  }

  async function runLive(isFollowup, allowNoData) {
    if (running) return;
    currentRunIsFollowup = !!isFollowup;
    stopReportWatch();
    clearPendingTask();          // 用户主动重开：取消上一次的「自动接回」
    if (!dataReady && !allowNoData) {
      pushMsg("agent", agentMode ? AGENT_TALK.noData
        : "先选一个数据来源（左栏），再点「开始检测」。");
      return;
    }
    setRunning(true); analyzed = false; el.sendBtn.disabled = true;
    setPhase("running");
    if (!isFollowup) chatHistory = [];
    const identity = buildIdentity();
    if (!agentMode) el.timeline.innerHTML = "";
    // 追问不生成新报告，别把右栏现有报告清成「分析进行中」，也别禁用下载按钮
    if (!isFollowup) {
      el.reportArea.innerHTML = `<div class="report-empty"><div class="empty-line"></div><p>${agentMode ? "处理中…" : "分析进行中，报告即将生成…"}</p></div>`;
      el.downloadBtn.disabled = true;
      if (el.downloadWordBtn) el.downloadWordBtn.disabled = true;
      [el.expandReportBtn, el.openReportBtn].forEach((b) => { if (b) b.disabled = true; });
    }
    el.stepCount.textContent = "0 步";
    /* 对话模式下「没数据就开跑」时，模型正在后台采集（30–90 秒）。
       这段时间没有任何步骤事件，界面只有「运行中」——像卡住了。
       这里把 /api/collect/progress 的真实阶段镜像到进度条上（连浏览器→确认登录→逐页拉取→入库），
       采到数据（collect 步骤结束）就停；顺便把「取消采集」放出来，长任务得能叫停。 */
    let mirrorTimer = null;
    const stopMirror = () => { if (mirrorTimer) { clearInterval(mirrorTimer); mirrorTimer = null; } };
    mirrorStopFn = stopMirror;      // 兜底面板（showDataFallback）要能从外面叫停
    const willCollect = !dataReady && agentMode;
    if (willCollect) {
      cprogShow("正在准备采集", "正在连上你的浏览器，采一次观看记录…", { cancel: true });
      /* 采集进度镜像 + 卡住兜底。
         以前这里是「静默等」：模型在想第一步、或者采集压根没启动，界面就永远停在 0%，
         用户只能判断成「卡死了」。现在做三件事：
           ① 每 900ms 用原生 XHR 取真实阶段（不走 fetch，IE11 上更稳）；
           ② 阶段为空时把「已等 N 秒」写出来，让等待可见；
           ③ 超过 30 秒还没有任何阶段，直接给出「用内置示例数据 / 导入 / 重试」三个出口。 */
      let stallTicks = 0;
      let stallShown = false;
      mirrorTimer = setInterval(async () => {
        if (dataReady) { stopMirror(); return; }
        stallTicks++;
        const waited = Math.round((stallTicks * 900) / 1000);
        try {
          const r = await httpJSON("GET", API + "/api/collect/progress", null, 8000);
          const d = (r && r.data) || null;
          if (d && d.stage === "error") {
            // 后端明确判定采集做不成（例如本机只有 IE）：立刻停表，把出口摆出来
            stopMirror();
            showDataFallback(d.detail || "自动采集这台机器上用不了", d.platform || "");
            return;
          }
          if (d && d.stage) {
            stallTicks = 0;
            removeDataCard();          // 真跑起来了就把「要不要换示例数据」那张卡撤掉
            const pct = Math.max(0, Math.min(100, d.pct || 0));
            const t = CP_STAGE[d.stage] || "正在采集观看记录";
            cprogSet(pct, t + (d.detail ? " · " + d.detail : ""), "正在采集观看记录");
            return;
          }
          // 阶段还是空的：模型正在想第一步，或者采集没有真正启动。
          // 注意这里只「提示」不「终止」：模型慢的时候后面还会正常跑起来，
          // 一旦有了真实阶段，上面的分支会把这张卡撤掉。
          if (waited >= 30 && !stallShown) {
            stallShown = true;
            armDataFallback("模型还没开始采集（已等 " + waited + " 秒）。想马上出报告，可以点下面的按钮换一条路。",
              (d && d.platform) || "");
          } else if (waited >= 6) {
            cprogSet(2, "正在准备：模型在判断这一步怎么拆…已等 " + waited + " 秒", "正在准备采集");
          }
        } catch (e) {
          // 后端没应答（服务被关/端口被占）也要给出出口，不能干等
          if (waited >= 20 && !stallShown) {
            stallShown = true;
            stopMirror();
            showDataFallback("连不上后端，采集进度读不到");
          }
        }
      }, 900);
    } else {
      cprogShow("正在执行任务", "任务已提交，等第一步结果…");
    }
    const SRC_LABEL = {
      bilibili: "哔哩哔哩（已采集）",
      douyin: "抖音（已采集）",
      imported: lastImportedLabel || "导入的记录",
    };
    // 追问不再弹「开始分析/准备检测」那套话——后端会推一句「我来看一下那份报告」。
    if (!isFollowup) {
      const srcTxt = dataReady
        ? `数据源：${SRC_LABEL[currentSample] || currentSample || "未选择"}。`
        : "本机还没有观看记录，我先自己去采一次。";
      pushMsg("agent", agentMode
        ? `${AGENT_TALK.running}\n${srcTxt}`
        : `开始分析。${srcTxt}\n执行过程会实时显示在下方。`);
    }
    el.startHint.textContent = isFollowup ? "正在按报告内容回答…"
      : (agentMode ? AGENT_TALK.hintRunning : "检测进行中…");

    let resp;
    try {
      // 用原生 XHR 提交（不依赖补丁层的 fetch）：IE11 上这是唯一必须成功的请求。
      // 后面的代码照旧用 resp.status / resp.json()，所以这里包一层同形状的对象。
      const _sub = await httpJSON("POST", API + "/api/task", {
        identity, task: buildTaskText(), sample: currentSample,
        // 没数据也允许后端跑：模型会先调 collect_bilibili 采回来
        allow_collect: !!allowNoData || (agentMode && !dataReady),
        // 检测前对话的完整往返（含 AI 回复）：报告要逐条回应这里提出的问题和要求。
        // 以前只发 buildTaskText() 拼的最后 3 句用户原话，多轮上下文和 AI 的
        // 追问澄清全丢——这就是「报告跟我的对话基本没关联」的根因之一。
        dialog: (agentMode ? agentHistory : intakeHistory).slice(-16),
        // 检测阶段也要遵守用户在弹窗里选的时间范围（样例数据不适用）
        days: biliDays,
        session_id: agentSessionId,
        // 当前使用者：报告与采集数据按 uid 归属，管理页按人分账
        uid: currentUid,
        // 当前报告的 rid：追问时后端据此取那份报告的真实数据注入主循环，
        // 让「我的茧型为什么这样」这类问题能基于报告回答，而不是重跑检测。
        report_id: lastReportId || "",
      }, 30000);
      resp = { status: _sub.status, ok: _sub.ok, json: async () => _sub.data };
    } catch (e) {
      setRunning(false);
      // 关键：用户已经采集了真实数据时，绝不能悄悄拿「写死的演示数据」顶上去。
      // 那样右栏会渲染出一份每次都一模一样的报告，看起来像「缓存」或「筛选没生效」，
      // 实际是后端根本没连上 —— 这一条坑过很多次。
      if (agentMode) {
        // 对话模式：没有按钮可点，指引必须落在「重新打开软件 + 再说一句」
        cprogError("后端没连上，这一句没有执行", "重新打开软件后在这条对话里再说一次");
        el.reportArea.innerHTML =
          '<div class="report-empty"><p><b>后端没连上，这一轮没有生成新报告。</b><br>' +
          '右侧若还显示报告，那是上一次的结果。</p></div>';
        el.downloadBtn.disabled = true;
        if (el.downloadWordBtn) el.downloadWordBtn.disabled = true;
        el.startHint.textContent = "后端未连接";
        pushMsg("agent", AGENT_TALK.backendDown);
        return;
      }
      if (currentSample === "bilibili" || currentSample === "imported") {
        cprogError("后端没连上，报告没有更新",
          "双击 minibuddy\\run.bat 重新启动后端，再点一次「开始检测」");
        el.reportArea.innerHTML =
          '<div class="report-empty"><p><b>后端没连上，这次没有生成新报告。</b><br>' +
          '右栏现在显示的是上一次的结果，不是这次的数据。</p></div>';
        el.downloadBtn.disabled = true;
        if (el.downloadWordBtn) el.downloadWordBtn.disabled = true;
        el.startHint.textContent = "后端未连接";
        pushMsg("agent",
          "后端连不上，所以这次**没有**重新分析，右栏还是上一次的报告。\n\n" +
          "· 常见原因：那个黑色控制台窗口被关掉了\n" +
          "· 处理：双击 `启动.bat`（或 `minibuddy\\run.bat`）重新起服务，再点「开始检测」\n\n" +
          "我不会用演示数据顶替你采集的记录 —— 那样出来的报告跟你的数据无关。");
        return;
      }
      pushMsg("agent", "后端没连上，无法开始检测。请先启动后端（双击 启动.bat）。");
      return;
    }
    if (!resp.ok) {
      setRunning(false);
      pushMsg("agent", agentMode ? AGENT_TALK.taskRejected(resp.status)
        : "任务提交失败（HTTP " + resp.status + "）。这份报告没有更新，右栏是上一次的结果。");
      return;
    }
    const { task_id } = await resp.json();
    const startedAt = Math.floor(Date.now() / 1000) - 2;
    try { sessionStorage.setItem("mb_pending", JSON.stringify({ task_id, startedAt })); } catch (e) {}
    startReportWatch(startedAt, false);   // 长步骤的进度文案 + 刷新后接回的依据

    const es = new EventSource(API + "/api/stream/" + task_id);
    activeStream = es;
    let stepCount = 0, t0 = performance.now();
    let lastArtifactRid = "";
    // 产物卡留到 done 事件、这一轮所有对话文字都推完后再贴，保证它永远排在对话流最下面。
    let pendingArtifact = null;

    es.addEventListener("step_end", (ev) => {
      const d = JSON.parse(ev.data);
      stepCount++;
      const [name, desc] = TOOL_NAMES[d.tool] || [d.tool, ""];
      /* 采集步骤的特殊处理：这一步成功后本机就有数据了，页面状态必须跟着变，
         否则「开始检测」还灰着、cprog 也以为没数据；失败则挂一张手动兜底卡。 */
      if (d.tool === "collect_bilibili" || d.tool === "collect_douyin") {
        stopMirror();
        cprogActions({});          // 采集结束，收起「取消采集」
        if (d.ok) {
          dataReady = true;
          currentSample = d.tool === "collect_douyin" ? "douyin" : "bilibili";
          pendingAgentTask = "";     // 自动采集已经成功并接着跑了，别让后续手动采集再触发一遍续跑
          updateStartState();
        } else if (agentMode) {
          // 采集失败分三种，处理方式不同：
          //   ① 缺登录态 —— 用户在 IE 里登录一次就能补上，直接给登录入口，别降级成示例数据；
          //   ② 本机确实没有可驱动的浏览器且 IE 也没登录 —— 走兜底卡；
          //   ③ 其它（没这页数据等）—— 给手动采集卡。
          const why = String(d.summary || "");
          if (d.need_login || /登录|need_login/.test(why)) {
            ieLoginReady = false;
            removeDataCard();          // 换一份带「去登录」的卡，不能沿用旧的
            pushDataCard(why, d.tool === "collect_douyin" ? "douyin" : "bilibili");
          } else if (/没找到 Edge|没有可自动采集|无法自动采集|远程调试|浏览器探测失败/.test(why)) {
            showDataFallback(why, d.tool === "collect_douyin" ? "douyin" : "");
          } else if (d.tool === "collect_douyin") {
            // 抖音任何失败都不降级到示例数据：只留「登录一次」和「重试」。
            pushDataCard(why, "douyin");
          } else {
            pushCard("action", { title: "自动采集没成功，可以手动采一次",
                                 subtitle: (d.summary || "") + " 点下面的按钮采一次，采完直接说「继续」。" });
          }
        }
      }
      if (agentMode) {
        // 追问不展示执行步骤卡（只有一步 answer_user，展示出来反而像又跑了一遍检测）
        if (!currentRunIsFollowup && d.tool !== "planner") {
          pushStep({ name: name, tool: d.tool,
                     desc: d.args ? "参数 " + d.args : desc,
                     summary: d.summary, ms: d.duration_ms });
        }
      } else {
        const s = addStep(name, d.tool, desc);
        s.setState("done", d.duration_ms + "ms");
        if (d.args) s.addData("参数 " + d.args, "args");   // 任务书要求：调用了什么
        if (d.summary) s.addData(d.summary);
      }
      el.stepCount.textContent = stepCount + " 步";
      cprogSet(Math.min(93, 8 + stepCount * 14), name + " · " + (d.tool || ""), "正在执行任务");
    });

    /* 拆步骤：planner 给的步骤概览长成一张计划卡（仅展示，不锁定执行顺序） */
    es.addEventListener("plan", (ev) => {
      if (!agentMode || currentRunIsFollowup) return;
      let d = {};
      try { d = JSON.parse(ev.data); } catch (e) { return; }
      if (d.steps && d.steps.length) pushCard("plan", d);
    });

    /* 报告一落盘就自己打开右栏；产物卡本身留到 done 事件最后再贴，
       这样它一定排在这轮所有对话文字的最下面，不会被「检测完成」等消息挤到中间。 */
    es.addEventListener("artifact", (ev) => {
      let d = {};
      try { d = JSON.parse(ev.data); } catch (e) { return; }
      if (!d.rid) return;
      lastArtifactRid = d.rid;
      lastReportId = d.rid;
      pendingArtifact = d;
      openDrawer(d.rid);   // 报告生成后自动打开，不用用户再点产物卡
      // 破茧进度：和上一份报告对照的一句话。前端只负责显示后端算好的句子，不在这里算数。
      if (agentMode && d.progress && d.progress.state) {
        const talk = {
          baseline: "这是你的第一份基线，下次检测后能看到茧房前后对照。",
          mismatch: "这次和上次采集范围差得多，数字只能粗看，报告里标了。",
        }[d.progress.state];
        const line = talk || (d.progress.new_count
          ? `这次比上次多了 ${d.progress.new_count} 个原来没有的入口：`
            + (d.progress.new_words || []).slice(0, 4).join("、") + "。"
          : "这次没出现新入口，报告里有对照细节，下一步可以挑个没碰过的方向。");
        pushMsg("agent", line);
      }
    });

    // 后端提示（如时间范围无法裁剪、数据源无观看时间等）
    es.addEventListener("agent", (ev) => {
      try {
        const d = JSON.parse(ev.data);
        if (d.message) pushMsg("agent", d.message);
      } catch (e) {}
    });

    // 失败重试：中间态也要看得见（任务书「执行过程可见」+ 加分项「失败重试」）
    es.addEventListener("retry", (ev) => {
      let d = {};
      try { d = JSON.parse(ev.data); } catch (e) {}
      const note = document.createElement("div");
      note.className = "retry-note " + (d.phase || "failed");
      const label = d.phase === "recovered" ? "✓ 重试后成功"
        : d.phase === "redo" ? "↻ 已修正参数，再试一次"
        : "⚠ 第 " + (d.attempt || 1) + " 次尝试失败";
      note.textContent = label + (d.message ? " · " + d.message : "");
      stepHost().appendChild(note);
      stepHost().scrollTop = stepHost().scrollHeight;
      if (d.phase === "failed") {
        pushMsg("agent", `工具 ${d.tool || ""} 执行失败：${d.message || ""}。错误已回灌给模型，它会自己修参数再试一次。`);
      }
    });

    // 多智能体协作：独立评审员对刚生成的报告做一次自审
    es.addEventListener("review", (ev) => {
      let d = {};
      try { d = JSON.parse(ev.data); } catch (e) {}
      const note = document.createElement("div");
      note.className = "review-note " + (d.pass ? "pass" : "reject");
      note.textContent = (d.pass ? "✓ 评审员：通过" : "↺ 评审员：打回重做")
        + (d.note ? " · " + d.note : "");
      stepHost().appendChild(note);
      stepHost().scrollTop = stepHost().scrollHeight;
      if (!d.pass && (d.issues || []).length) {
        pushMsg("agent", "评审意见：" + d.issues.join("；"));
      }
    });

    // 多智能体协作：统一角色交接事件（侦察员/评审员的 start/done 两帧）
    // 送进协作面板驱动状态卡；同时在时间线留一条简短的角色痕迹。
    es.addEventListener("role", (ev) => {
      let d = {};
      try { d = JSON.parse(ev.data); } catch (e) { return; }
      if (typeof window.__vwAgentEvent === "function") window.__vwAgentEvent(d);
      if (d.phase !== "done" || !d.role) return;
      const LABEL = { scout: "侦察员", reviewer: "评审员" };
      const brief = d.why || d.note || (d.directions || []).join("、") || "";
      const line = document.createElement("div");
      line.className = "role-note " + d.role;
      line.textContent = "◇ " + (LABEL[d.role] || d.role) + "已交接"
        + (brief ? " · " + String(brief).slice(0, 70) : "");
      stepHost().appendChild(line);
      stepHost().scrollTop = stepHost().scrollHeight;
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
      stopReportWatch();
      clearPendingTask();
      stopMirror();
      if (typeof window.__vwAgentsFinish === "function") window.__vwAgentsFinish();
      const d = JSON.parse(ev.data);
      es.close();
      const elapsed = ((performance.now() - t0) / 1000).toFixed(1);

      // 报告追问：答案已由 agent 事件推成对话气泡，这里只做收尾。
      // 不弹「检测完成」、不动报告区、不重置输入框提示——否则会把刚回答完的
      // 对话又变回「等你说一句开始」的样子，看起来像没答上。
      if (d.chat_answer) {
        setRunning(false);
        el.sendBtn.disabled = false;
        cprogDone("已回答", `用了 ${elapsed}s`);
        return;
      }

      const foot = document.createElement("div");
      foot.className = "timeline-foot";
      foot.textContent = `✅ 完成：${stepCount} 步 · ${elapsed}s · ${d.summary || ""}`;
      stepHost().appendChild(foot);
      pushMsg("agent", agentMode
        ? AGENT_TALK.done(stepCount, elapsed)
        : `检测完成（${stepCount} 步 · ${elapsed}s）。报告已在右侧生成，可下载离线查看。`);
      cprogDone("检测完成", `${stepCount} 步 · ${elapsed}s，报告已生成`);
      analyzed = true; el.sendBtn.disabled = false;
      if (d.report_id) {
        loadReportHistory(d.report_id);   // 顺手刷新「历史报告」下拉，方便和上一份对比
        if (agentMode) {
          // 老后端没推 artifact 事件时补一张，并同样自动打开右栏
          if (!pendingArtifact || pendingArtifact.rid !== d.report_id) {
            pendingArtifact = {
              rid: d.report_id, title: "信息茧房检测报告",
              subtitle: "7 节 · 点击预览",
              word_url: "/api/report/" + d.report_id + ".docx",
            };
            openDrawer(d.report_id);
          }
          // 【产物卡放最后】所有对话文字都推完后再贴卡，保证它是这一轮最后一张。
          pushCard("artifact", pendingArtifact);
          const h = $("drawerHandle"); if (h) h.hidden = true;
        } else {
          showReport(d.report_id);
        }
      } else {
        el.reportArea.innerHTML = `<div class="report-empty"><p>${d.summary || "完成"}</p></div>`;
      }
      setRunning(false);
      setPhase("done");
      el.startHint.textContent = agentMode ? AGENT_TALK.hintDone : "已完成，可以就报告提问";
      el.identityInput.placeholder = agentMode
        ? AGENT_TALK.placeholderDone
        : "就报告结果自由提问…";
      if (el.intakeHint && agentMode) el.intakeHint.textContent = AGENT_TALK.hintDone;

      // 【一次采集 → 一份报告 → 立刻清场】（用户 10-27 定）
      // 原始记录只服务这一次分析：报告一出来就删掉，按钮全部回到初始态。
      // 为什么必须「立刻删 + 复位」：数据留着会先弹一次「覆盖上次数据」的确认框，
      // 而且上一轮残留的 dataReady / active / 进度条会把下一次采集卡住——
      // 表现就是「再点采集，好像什么都没采到」。
      // 对话模式下不清场：追问改稿还要用这一次的原始数据，删了下一轮就没得分析。
      // 旧三栏手动模式仍保持「一次采集 → 一份报告 → 立刻清场」的既有规则。
      if (ONLINE && !agentMode && (currentSample === "bilibili" || currentSample === "imported")) {
        await autoCleanupAfterReport();
      }
    });

    es.addEventListener("failed", (ev) => {
      stopReportWatch();
      clearPendingTask();
      stopMirror();
      if (typeof window.__vwAgentsFinish === "function") window.__vwAgentsFinish();
      es.close();
      let msg = "检测未完成";
      try { msg = JSON.parse(ev.data).message || msg; } catch (e) {}
      pushMsg("agent", "检测终止：" + msg);
      // 还没拿到数据就失败：大概率是「这台机器采不了」或前置步骤出错，
      // 把「换示例数据」的出口一起给出来，别让用户只看到一句报错。
      const noDataYet = !dataReady && agentMode;
      cprogError("检测未完成", msg, { retry: () => runLive(), demo: noDataYet });
      if (noDataYet) pushDataCard(msg);
      el.reportArea.innerHTML = `<div class="report-empty"><p style="color:#c2740a">未生成报告：${msg}</p></div>`;
      el.statusText.textContent = "已终止";
      setRunning(false);
      setPhase("done");
    });

    es.addEventListener("error", () => {
      es.close();
      // 连接断了也把还亮着的角色收敛，避免协作面板永久停在「进行中」
      if (typeof window.__vwAgentsFinish === "function") window.__vwAgentsFinish();
      // 后端任务线程不会随 SSE 断掉：切成「自动接回」模式，报告落盘后照样显示
      stopReportWatch();
      startReportWatch(startedAt, true);
      if (running) {
        pushMsg("agent", agentMode ? AGENT_TALK.disconnected
          : "连接中断，但后台仍在跑这次检测；报告生成后会自动显示，不用重新点开始。若反复中断，可双击 minibuddy\\启动.vbs 重启服务。");
        cprogError("连接中断", "后台仍在生成报告，出来会自动接回显示", { retry: () => runLive() });
        setRunning(false);
      }
    });
  }

  /* ================= 下载按钮 ================= */
  /* 报告文件名别用时间戳 id（20261026-131615.html）——发给老师看着像临时文件 */
  function reportFileBase(rid) {
    const m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/.exec(String(rid || ""));
    return m ? `信息茧房报告-${m[1]}-${m[2]}-${m[3]}-${m[4]}${m[5]}` : `信息茧房报告-${rid || "未命名"}`;
  }

  /* 统一的「把地址存成文件」：现代浏览器走 a[download]，
     IE11 不认 a[download]（会直接把 html 打开、把 docx 变成下载页），改走 msSaveOrOpenBlob。 */
  function saveUrl(url, filename) {
    if (navigator.msSaveOrOpenBlob) {
      fetch(url, { credentials: "same-origin" })
        .then((r) => {
          if (!r.ok) throw new Error("HTTP " + r.status);
          return r.blob();
        })
        .then((b) => { navigator.msSaveOrOpenBlob(b, filename); })
        .catch(() => window.open(url, "_blank"));
      return;
    }
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { if (a.parentNode) a.parentNode.removeChild(a); }, 0);
  }

  el.downloadBtn.addEventListener("click", () => {
    const done = btnPending(el.downloadBtn);
    if (!done) return;                       // 上一次还在走，别重复下载
    if (ONLINE && lastReportId) {
      saveUrl(`${API}/api/artifact/${lastReportId}.html`, `${reportFileBase(lastReportId)}.html`);
    } else {
      pushMsg("agent", "没有可下载的报告：请先连接后端并完成一次检测。");
    }
    setTimeout(() => done("已下载 ✓"), 420);
  });

  /* 报告太小看不全：放大（收起左右两栏）或在新标签页打开 */
  if (el.expandReportBtn) {
    el.expandReportBtn.addEventListener("click", () => {
      const on = appEl.classList.toggle("report-focus");
      el.expandReportBtn.textContent = on ? "退出放大" : "放大";
    });
  }
  if (el.openReportBtn) {
    el.openReportBtn.addEventListener("click", () => {
      if (ONLINE && lastReportId)
        window.open(`${API}/api/artifact/${lastReportId}.html`, "viewsprouter-report",
                    "popup=yes,width=1100,height=820,left=120,top=60");
      else pushMsg("agent", "没有可打开的报告：请先连接后端并完成一次检测。");
    });
  }

  /* 把某份报告显示到右栏：检测完成、历史下拉、刷新后恢复都走这一条路，
     免得三处各写一遍 innerHTML 和按钮启用逻辑。 */
  function showReport(rid) {
    if (!rid) return;
    lastReportId = rid;
    el.reportArea.innerHTML =
      `<iframe class="report-iframe" src="${API}/api/artifact/${rid}.html"></iframe>`;
    [el.downloadBtn, el.downloadWordBtn, el.expandReportBtn, el.openReportBtn]
      .forEach((b) => { if (b) b.disabled = false; });
    // 「当前是哪份报告」以前只在内存里，刷新页面就丢、右栏变空白。
    // 记到 localStorage，重新加载后能自己回到上次那份（答辩投屏时不会突然空一片）。
    try { localStorage.setItem("mw_last_report", rid); } catch (e) { /* 无痕模式忽略 */ }
  }

  /* 历史报告：workspace 里的报告都还在，只是以前界面上没有稳定入口。
     左栏历史会话列表和右栏下拉共用这一份列表；打开面板 / 启动时都会刷新。 */
  let historyItems = [];

  function renderHistoryList(items, currentRid) {
    historyItems = Array.isArray(items) ? items : [];
    if (!el.historyList) return;
    el.historyList.dataset.loaded = "1";
    el.historyList.innerHTML = "";
    if (!historyItems.length) {
      const empty = document.createElement("div");
      empty.className = "history-empty";
      empty.textContent = "还没有历史报告，先跑一次检测吧";
      el.historyList.appendChild(empty);
      if (el.historyCount) el.historyCount.textContent = "";
      return;
    }
    historyItems.forEach((it) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "history-item";
      if (it.rid === currentRid) b.classList.add("active");
      b.dataset.rid = it.rid || "";
      const when = document.createElement("b");
      when.textContent = String(it.label || "");
      const rid = document.createElement("span");
      rid.textContent = String(it.rid || "");
      b.append(when, rid);
      if (it.grade) {
        const g = document.createElement("em");
        g.textContent = String(it.grade);
        b.appendChild(g);
      }
      el.historyList.appendChild(b);
    });
    if (el.historyCount) el.historyCount.textContent = "共 " + historyItems.length + " 份";
    bindReportContextMenu(el.historyList, ".history-item");
  }

  // 左栏历史会话列表：把 /api/reports 的条目按今天/昨天/近7天/更早分组渲染。
  // 标题优先用 src（数据源描述），没有则用短 rid；label 作时间，grade 作徽章。
  function _railDayGroup(mtimeSec) {
    const now = new Date();
    const start = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime() / 1000;
    if (mtimeSec >= start) return "今天";
    if (mtimeSec >= start - 86400) return "昨天";
    if (mtimeSec >= start - 7 * 86400) return "近 7 天";
    return "更早";
  }
  function renderRailSessions(items, currentRid) {
    const box = $("railSessions");
    if (!box) return;
    box.innerHTML = "";
    const list = Array.isArray(items) ? items : [];
    if (!list.length) {
      box.innerHTML = '<div class="rail-sessions-empty">还没有历史对话，跑一次检测就会出现在这里</div>';
      return;
    }
    const groups = [["今天", []], ["昨天", []], ["近 7 天", []], ["更早", []]];
    list.forEach((it) => {
      const g = _railDayGroup(Number(it.mtime) || 0);
      const bucket = groups.find((x) => x[0] === g) || groups[3];
      bucket[1].push(it);
    });
    groups.forEach(([name, arr]) => {
      if (!arr.length) return;
      const wrap = document.createElement("div");
      wrap.className = "rail-group";
      const lab = document.createElement("div");
      lab.className = "rail-group-label";
      lab.textContent = name;
      wrap.appendChild(lab);
      arr.forEach((it) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "rail-conv" + (it.rid === currentRid ? " on" : "");
        b.dataset.rid = it.rid || "";
        const title = document.createElement("span");
        title.className = "rail-conv-title";
        const src = String(it.src || "").trim();
        title.textContent = src ? (src.length > 26 ? src.slice(0, 26) + "…" : src)
                                : ("信息茧检测 · " + String(it.rid || "").slice(-6));
        b.appendChild(title);
        if (it.grade) {
          const gr = document.createElement("em");
          gr.className = "rail-conv-grade";
          gr.textContent = String(it.grade);
          b.appendChild(gr);
        }
        const tm = document.createElement("span");
        tm.className = "rail-conv-time";
        tm.textContent = String(it.label || "");
        b.appendChild(tm);
        wrap.appendChild(b);
      });
      box.appendChild(wrap);
    });
    bindReportContextMenu(box, ".rail-conv");
  }

  /* 历史条目右键菜单：删除单份报告。
     两处列表（左栏 railSessions / 手动模式 historyList）共用同一个菜单，
     只创建一个 DOM，跟随鼠标定位；点别的处或按 Esc 收起。 */
  let ctxTargetRid = "";
  let ctxMenu = null;
  function ensureCtxMenu() {
    if (ctxMenu) return ctxMenu;
    ctxMenu = document.createElement("div");
    ctxMenu.className = "report-ctx-menu";
    ctxMenu.hidden = true;
    const del = document.createElement("button");
    del.type = "button";
    del.className = "report-ctx-del";
    del.textContent = "删除这条记录";
    del.addEventListener("click", async (e) => {
      e.stopPropagation();
      const rid = ctxTargetRid;
      ctxMenu.hidden = true;
      if (!rid || !ONLINE) return;
      if (!window.confirm("删除这份报告？删掉后无法恢复。")) return;
      try {
        const r = await fetch(API + "/api/report/" + encodeURIComponent(rid) +
                              (agentSessionId ? "?session_id=" + encodeURIComponent(agentSessionId) : ""),
                              { method: "DELETE" });
        const d = await r.json();
        if (!r.ok || !d.ok) throw new Error((d && d.error) || "删除失败");
        // 删的是当前正在看的报告 → 清空右栏，别留一个加载不出来的 iframe
        if (rid === lastReportId) {
          lastReportId = "";
          try { localStorage.removeItem("mw_last_report"); } catch (_) {}
          if (el.reportArea) el.reportArea.innerHTML = "";
          [el.downloadBtn, el.downloadWordBtn, el.expandReportBtn, el.openReportBtn]
            .forEach((b) => { if (b) b.disabled = true; });
        }
        pushMsg("agent", "已删除报告 " + rid + "。");
        await loadReportHistory(lastReportId || "");
      } catch (err) {
        pushMsg("agent", "删除失败：" + (err && err.message ? err.message : err));
      }
    });
    ctxMenu.appendChild(del);
    document.body.appendChild(ctxMenu);
    document.addEventListener("click", () => { ctxMenu.hidden = true; });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") ctxMenu.hidden = true; });
    window.addEventListener("resize", () => { ctxMenu.hidden = true; });
    return ctxMenu;
  }
  function bindReportContextMenu(container, selector) {
    if (!container || container.dataset.ctxBound) return;
    container.dataset.ctxBound = "1";
    container.addEventListener("contextmenu", (e) => {
      const item = e.target.closest(selector);
      if (!item || !ONLINE) return;
      const rid = item.dataset.rid || "";
      if (!rid) return;
      e.preventDefault();
      ctxTargetRid = rid;
      const m = ensureCtxMenu();
      m.hidden = false;
      // 贴着鼠标放，但不越出窗口
      const pad = 8;
      const w = m.offsetWidth || 140, h = m.offsetHeight || 40;
      m.style.left = Math.min(e.clientX + 4, window.innerWidth - w - pad) + "px";
      m.style.top = Math.min(e.clientY + 4, window.innerHeight - h - pad) + "px";
    });
  }

  async function loadReportHistory(currentRid) {
    if (!ONLINE) return;
    try {
      /* 对话模式只列这条对话自己生成的报告（会话隔离）；
         手动模式是旧三栏工作台，保留完整历史，答辩翻旧素材不会受影响。 */
      const url = agentMode ? withSid(API + "/api/reports") : API + "/api/reports";
      const d = await fetch(url, { cache: "no-store" }).then((r) => r.json());
      const items = d.items || [];
      renderHistoryList(items, currentRid);
      renderRailSessions(items, currentRid);
      if (!el.reportPick) return;
      el.reportPick.innerHTML = "";
      if (items.length <= 1) { el.reportPick.hidden = true; return; }
      items.forEach((it) => {
        const o = document.createElement("option");
        o.value = it.rid;
        o.textContent = `${it.label}${it.grade ? " · " + it.grade : ""}`;
        if (it.rid === currentRid) o.selected = true;
        el.reportPick.appendChild(o);
      });
      el.reportPick.hidden = false;
    } catch (e) {
      // 网络抖动时保留上一次的列表，只在从没加载成功过时给一句提示
      if (el.historyList && !el.historyList.dataset.loaded) {
        el.historyList.innerHTML = '<div class="history-empty">读取失败，点刷新重试</div>';
      }
    }
  }

  if (el.reportPick) {
    el.reportPick.addEventListener("change", () => {
      const rid = el.reportPick.value;
      if (!rid || !ONLINE) return;
      openDrawer(rid);   // 对话模式下顺手把收起的报告抽屉放出来
    });
  }

  function closeHistoryMenu() {
    if (!el.historyMenu || !el.historyBtn) return;
    el.historyMenu.hidden = true;
    el.historyBtn.setAttribute("aria-expanded", "false");
  }
  if (el.historyBtn && el.historyMenu) {
    el.historyBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const open = el.historyMenu.hidden;
      el.historyMenu.hidden = !open;
      el.historyBtn.setAttribute("aria-expanded", String(open));
      if (open) loadReportHistory(lastReportId || "");
    });
    document.addEventListener("click", (e) => {
      if (!el.historyMenu.contains(e.target) && e.target !== el.historyBtn) closeHistoryMenu();
    });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeHistoryMenu(); });
  }
  if (el.historyList) {
    el.historyList.addEventListener("click", (e) => {
      const item = e.target.closest(".history-item");
      if (!item || !ONLINE) return;
      const rid = item.dataset.rid;
      if (!rid) return;
      openDrawer(rid);   // showReport + 放出右栏；手动模式下只负责显示
      closeHistoryMenu();
    });
  }
  if (el.historyRefreshBtn) {
    el.historyRefreshBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      loadReportHistory(lastReportId || "");
    });
  }

  /* 采集前先问一句：本机还留着上次的数据，这次采集会覆盖它 */
  /* 报告出来之后的清场：删原始记录（报告不删），界面回到「还没采集」的初始状态。
     只清数据和按钮，不动右侧报告，也不动已经聊过的对话——那个是上下文，不是脏状态。 */
  async function autoCleanupAfterReport() {
    let removed = [];
    try {
      const r = await fetch(API + "/api/cleanup", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cats: ["records", "derived"], session_id: agentSessionId }),
      }).then(function (x) { return x.json(); });
      removed = (r && r.removed) || [];
    } catch (e) { /* 删不掉也要复位界面，否则下一次采集照样被卡住 */ }

    currentSample = "";
    dataReady = false;
    [el.biliBtn, el.douyinBtn].forEach(function (b) {
      if (b) b.classList.remove("active");
    });
    updateStartState();                       // 开始检测会重新变灰，等下一次采集
    el.statusText.textContent = "空闲";
    el.stepCount.textContent = "等待任务…";
    if (el.cprog) el.cprog.hidden = true;
    el.identityInput.placeholder = "可以继续追问这份报告，也可以重新采集做下一份";

    pushMsg("agent",
      (removed.length ? "已删除本次的原始记录：" + removed.join("、") + "。" : "本次的原始记录已清理。") +
      "报告保留在右侧，可以下载或继续追问。\n\n" +
      "要换时间范围再测一次，直接再点「📺 哔哩哔哩」采集就行——按钮和数据都已经回到初始状态。");
  }

  /* 开始新采集前，把上一次留下的原始记录清掉。
     为什么不再弹确认框：按现在的策略「一次采集 → 一份报告 → 立刻清场」，
     上一次的原始记录本来就没有保留价值（报告已经落盘了）。留着它只会在每次采集前
     弹一次「会覆盖 1276 条记录吗」，让人以为自己点错了什么。
     只删 records/derived，报告一份不动。 */
  async function discardPreviousData() {
    if (!ONLINE) return;
    let s = null;
    try {
      s = await fetch(withSid(API + "/api/data-status"), { cache: "no-store" }).then((r) => r.json());
    } catch (e) { return; }
    if (!s || !s.has) return;
    const n = Object.values(s.rows || {}).reduce(function (a, b) { return a + (Number(b) || 0); }, 0);
    if (!n) return;
    try {
      await fetch(API + "/api/cleanup", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cats: ["records", "derived"], session_id: agentSessionId }),
      });
    } catch (e) { return; }
    pushMsg("agent", `开始新的采集前，已自动清掉上一次留下的 ${n} 条原始记录（历史报告都还在）。`);
    // 记录已经清掉了，界面状态必须跟着回落：否则「开始检测」还亮着，
    // 一点就提交一个没有数据的任务，看起来像「用了上次的数据」。
    dataReady = false;
    updateStartState();
  }

  /* 手动清空：数据现在默认留着，得有个地方能删干净。
     删什么交给用户自己勾（②勾选联动）：父级「全部删除」与三个子项双向联动，
     部分选中时父级显示半选（indeterminate 只能用 JS 设）。 */
  const cleanMask = $("cleanMask");
  let cleanStat = null;        // /api/data-status 的结果：各类别到底有多少东西
  function cleanInputs() {
    return Array.prototype.slice.call(document.querySelectorAll("#cleanKids input[data-cat]"));
  }
  /* 数字跳变：勾一下就从 0 数到 3，比直接换字更容易被注意到 */
  function countUp(el, to) {
    const from = parseInt(String(el.textContent).replace(/[^\d]/g, ""), 10) || 0;
    if (from === to) return;
    const t0 = performance.now(), dur = 260;
    (function step(t) {
      const k = Math.min(1, (t - t0) / dur);
      const v = Math.round(from + (to - from) * (1 - Math.pow(1 - k, 3)));
      el.textContent = v;
      if (k < 1) requestAnimationFrame(step);
    })(t0);
  }
  function syncClean() {
    const kids = cleanInputs();
    const all = $("cleanAll");
    const on = kids.filter(function (k) { return k.checked; }).length;
    if (all) {
      all.checked = on === kids.length;
      all.indeterminate = on > 0 && on < kids.length;
    }

    // 第二、三处联动：汇总数字重算 + 按钮抬头变危险色
    const sel = {};
    kids.forEach(function (k) { if (k.checked) sel[k.dataset.cat] = 1; });
    const hasReports = !!sel.reports;
    const nEl = $("cleanSumN"), dEl = $("cleanSumDetail"), sum = $("cleanSum");
    if (nEl) countUp(nEl, on);
    if (dEl) {
      const bits = [];
      if (sel.records) {
        const rows = cleanStat && cleanStat.rows
          ? Object.keys(cleanStat.rows).reduce(function (a, f) { return a + (cleanStat.rows[f] || 0); }, 0)
          : 0;
        bits.push(cleanStat ? "原始记录 " + rows.toLocaleString("zh-CN") + " 条" : "原始记录");
      }
      if (sel.derived) bits.push(cleanStat ? "裁剪副本 " + (cleanStat.derived || 0) + " 个" : "裁剪副本");
      if (sel.reports) bits.push(cleanStat ? "报告 " + (cleanStat.reports || 0) + " 份" : "报告");
      dEl.textContent = bits.join(" · ");
    }
    if (sum) sum.classList.toggle("risky", hasReports);

    const yes = $("cleanYes");
    if (yes) {
      yes.disabled = on === 0;      // 一个都不勾就别让点
      yes.textContent = on === 0
        ? "删除"
        : (hasReports ? "删除 " + on + " 类（含报告）" : "删除 " + on + " 类");
    }
  }
  function flashCleanRow(input) {
    const row = input.closest(".check-row");
    if (!row) return;
    row.classList.remove("flash");
    void row.offsetWidth;                  // 强制重排，动画才能重播
    row.classList.add("flash");
  }
  if (el.clearDataBtn && cleanMask) {
    el.clearDataBtn.addEventListener("click", function () {
      if (!ONLINE) { pushMsg("agent", "离线演示模式没有本机数据要清。"); return; }
      cleanInputs().forEach(function (k) { k.checked = k.dataset.cat !== "reports"; });
      cleanStat = null;
      syncClean();
      cleanMask.hidden = false;
      // 各类别到底有多少条/份，拿到了再补进汇总（拿不到就只显示类别名）
      fetch(withSid(API + "/api/data-status"), { cache: "no-store" })
        .then(function (r) { return r.json(); })
        .then(function (d) { cleanStat = d; syncClean(); })
        .catch(function () { /* 后端不可达时保持简版 */ });
    });

    const cleanAll = $("cleanAll");
    if (cleanAll) {
      cleanAll.addEventListener("change", function () {
        cleanInputs().forEach(function (k) {
          if (k.checked !== cleanAll.checked) {
            k.checked = cleanAll.checked;
            flashCleanRow(k);              // 闪一下，让用户看见是父级改的
          }
        });
        syncClean();
      });
    }
    cleanInputs().forEach(function (k) { k.addEventListener("change", syncClean); });
    $("cleanNo").addEventListener("click", function () { cleanMask.hidden = true; });
    cleanMask.addEventListener("click", function (e) { if (e.target === cleanMask) cleanMask.hidden = true; });

    $("cleanYes").addEventListener("click", async function () {
      const cats = cleanInputs().filter(function (k) { return k.checked; })
        .map(function (k) { return k.dataset.cat; });
      if (!cats.length) return;
      const yes = $("cleanYes");
      const done = btnPending(yes);
      if (!done) return;
      try {
        const r = await fetch(API + "/api/cleanup", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ cats: cats, session_id: agentSessionId }),
        }).then(function (x) { return x.json(); });
        done("已删除 ✓", 700);
        setTimeout(function () { cleanMask.hidden = true; }, 480);
        const removed = r.removed || [];
        dataReady = false;
        if (currentSample === "bilibili" || currentSample === "imported") currentSample = "";
        [el.biliBtn, el.douyinBtn].forEach(function (b) { if (b) b.classList.remove("active"); });
        updateStartState();
        el.statusText.textContent = "数据已清空";
        if (cats.indexOf("reports") >= 0) {
          lastReportId = null;
          el.reportArea.innerHTML =
            '<div class="report-empty"><div class="empty-line"></div><p>报告生成后会显示在这里</p></div>';
          [el.downloadBtn, el.downloadWordBtn, el.expandReportBtn, el.openReportBtn]
            .forEach(function (b) { if (b) b.disabled = true; });
          if (el.reportPick) { el.reportPick.innerHTML = ""; el.reportPick.hidden = true; }
          try { localStorage.removeItem("mw_last_report"); } catch (e) { /* 无痕模式忽略 */ }
        }
        pushMsg("agent", removed.length
          ? "已删除本机数据：" + removed.join("、") + "。" +
            (cats.indexOf("reports") >= 0
              ? "报告也一起删了，右栏已清空。"
              : "报告仍然保留，需要再检测就重新采集一次。")
          : "本机没有可删除的数据。");
      } catch (e) {
        done("删除失败", 1400);
        pushMsg("agent", "清空失败：" + (e && e.message ? e.message : e));
      }
    });
  }

  /* 下载 Word 版：真 .docx，WPS/Word 可直接打开编辑（用于粘进大作业文档） */
  if (el.downloadWordBtn) el.downloadWordBtn.addEventListener("click", async () => {
    if (!lastReportId) { pushMsg("agent", "还没有报告 ID，先跑一次检测。"); return; }
    const done = btnPending(el.downloadWordBtn);   // 生成 docx 要一两秒，必须给反馈
    if (!done) return;
    try {
      const r = await fetch(`${API}/api/report/${lastReportId}.docx`);
      const ct = r.headers.get("content-type") || "";
      if (!r.ok || ct.includes("application/json")) {
        let msg = "Word 版生成失败。";
        try { msg = (await r.json()).error || msg; } catch (e) {}
        done("生成失败", 1400);
        pushMsg("agent", msg);
        return;
      }
      const blob = await r.blob();
      if (navigator.msSaveOrOpenBlob) {
        navigator.msSaveOrOpenBlob(blob, `${reportFileBase(lastReportId)}.docx`);
        done("已生成 ✓");
        return;
      }
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${reportFileBase(lastReportId)}.docx`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 3000);
      done("已生成 ✓");
    } catch (e) {
      done("生成失败", 1400);
      pushMsg("agent", "Word 版下载失败：" + e.message);
    }
  });

  /* ================= 开始检测 ================= */
  /* ⑥ 从这里扩散出去：点下去的位置当圆心，界面切换正好被那层淡色盖住，
     看到的是「我点的地方长出了下一屏」，而不是画面硬切一下。
     扩散有 160ms 的延迟，这期间再点一次会起两个任务，所以加一道时间锁。 */
  let startLock = 0;
  el.startBtn.addEventListener("click", () => {
    const now = Date.now();
    if (now - startLock < 800) return;
    startLock = now;
    const r = el.startBtn.getBoundingClientRect();
    circleReveal(r.left + r.width / 2, r.top + r.height / 2, () => {
      if (ONLINE) runLive(); else pushMsg("agent", "离线模式无法检测，请先启动后端（双击 启动.bat）。");
    });
  });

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

  /* 对话模式下快捷芯片换成「一句话」示例，点击直接进主循环；
     手动模式仍用原来的「了解你」两轮问诊短语。 */
  /* 首屏示例句不再写死三条。36 句覆盖「我到底在看什么 / 时段习惯 / 作者内容 /
     想改变什么 / 破茧行动 / 资源博主 / 报告数据 / 说不清的困惑」八个方面；
     每次只露三条，点「↻ 换一批」翻下三条。36 正好 12 批，一轮之内不重样，
     轮完重新洗牌再换一轮，这样每次打开看到的三条也不一定相同。 */
  const AGENT_QUICK_POOL = [
    /* 我到底在看什么 */
    "分析一下我的信息茧房，出一份报告",
    "我是不是只盯着一类内容刷？帮我看清楚到底在刷什么",
    "我的兴趣圈子是不是太窄了，和别人比差在哪",
    "帮我看看我一直在重复看哪些话题",
    "我的内容盘子长什么样，能不能画出来给我看",
    "我想知道算法到底给我贴了什么标签",
    /* 时段与习惯 */
    "我几点最容易刷进去？是不是总在深夜停不下来",
    "我一天里哪个时段刷得最凶，有什么规律吗",
    "我是不是连着刷同一个人就停不下来",
    "刷完经常一片空白，我到底把时间花哪了",
    "工作日和周末我的刷法有什么不一样",
    /* 作者与内容 */
    "我是不是老在看同几个博主，换都换不掉",
    "我关注的人是不是越来越像，帮我数数",
    "我看的视频是不是都太短了，从来不点长的",
    "哪些内容我总是点开又很快划走",
    /* 想改变什么 */
    "我想少刷一点，但总是控制不住，能帮我吗",
    "我想刷到的东西真能用上，不是纯消磨时间",
    "我想把视野打开一点，不知道从哪开始",
    "我想戒掉睡前刷视频的习惯",
    "我想知道怎么刷才不算浪费时间",
    /* 破茧行动 */
    "帮我看看最近是不是一直在刷美食，想换点别的",
    "给我设计一条破茧路线，一步一步来",
    "我现在最该跳出来看的是哪个领域",
    "给我推荐几个我从没看过但可能喜欢的方向",
    "帮我找点茧外的新入口，别还是老几样",
    "从明天开始我具体该做哪三件事",
    "有没有那种一看就想点开的长视频推荐",
    /* 资源与博主 */
    "给我推几个高质量博主，别是那种标题党",
    "我想看点有深度的长片，你帮我挑",
    "有没有跨领域的好内容，我想换换口味",
    "帮我找些冷门但真有料的账号",
    /* 报告与数据 */
    "这次和上次的报告比，我有没有进步",
    "我的「连刷克制」分怎么算的，为什么这么低",
    "把报告导出成 Word，我要存档",
    /* 说不清的困惑 */
    "感觉自己被算法困住了，能帮我逃出来吗",
    "我说不清哪里不对，就是觉得刷得越来越没意思",
  ];
  let quickOrder = null;   // 洗牌后的示例句顺序
  let quickCursor = 0;     // 当前从哪一条开始露三条
  function shuffledQuick() {
    const a = AGENT_QUICK_POOL.slice();
    for (let i = a.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      const tmp = a[i]; a[i] = a[j]; a[j] = tmp;
    }
    return a;
  }
  function renderQuick() {
    const box = el.quickReplies;
    if (!box) return;
    const n = intakeAnswers.length;
    const items = agentMode ? [] : (n >= 2 ? [] : (QUICK[n + 1] || []));
    if (agentMode) {
      if (!quickOrder) quickOrder = shuffledQuick();
      for (let i = 0; i < 3; i++) {
        items.push(quickOrder[(quickCursor + i) % quickOrder.length]);
      }
    }
    box.innerHTML = "";
    items.forEach((t) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "quick-chip";
      b.textContent = t;
      b.addEventListener("click", () => {
        if (agentMode) { agentSend(t); return; }
        if (intakeBusy) return;
        pushMsg("user", t);
        sendIntake(t);
      });
      box.appendChild(b);
    });
    if (agentMode) {
      const more = document.createElement("button");
      more.type = "button";
      more.className = "quick-chip quick-refresh";
      more.textContent = "↻ 换一批";
      more.title = "换三个问题看看：一共 36 句，覆盖茧房、习惯、破茧、资源等好多方面";
      more.addEventListener("click", () => {
        quickCursor = (quickCursor + 3) % quickOrder.length;
        if (quickCursor === 0) quickOrder = shuffledQuick();
        renderQuick();
      });
      box.appendChild(more);
    }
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
    // 说完这一句就该点亮「开始检测」：以前只在函数末尾刷新状态，
    // 要等模型流式回复跑完（几十秒甚至超时）才亮，用户看到的就是
    // 「我明明说话了，按钮还是灰的」。按钮状态不该被网络快慢绑架。
    updateStartState();
    const p = pushMsg("agent", "思考中", true);

    try {
      const tw = makeTypewriter(p, el.chatLog, (t, streaming) => renderRich(p, t, streaming));
      let reply = "";
      if (ONLINE) {
        try {
          // 了解阶段也走流式：用户打开页面第一眼看到的就是这里，
          // 这段不流式的话，他眼里的「优化」等于没发生过。
          const d = await chatStream({
            message: text, report_id: "", history: intakeHistory,
            session_id: agentSessionId,
            page_state: { stage: "intake", step: n, sample: currentSample, analyzed: false },
          }, (t) => {
            if (p.classList.contains("typing")) {
              p.classList.remove("typing");
              p.classList.add("streaming");
              p.textContent = "";
            }
            tw.push(t);
          }, null);
          await tw.flush();
          reply = (d && d.reply) || "";
        } catch (e) { reply = ""; }
      }
      if (!reply) {
        tw.finishNow();
        reply = n === 1 ? INTAKE.second(quoteOf(text)) : INTAKE.done();
      }
      p.classList.remove("typing", "streaming");
      renderRich(p, reply, false);
      intakeHistory.push({ role: "assistant", content: reply });
      el.chatLog.scrollTop = el.chatLog.scrollHeight;
    } finally {
      // 打字机 / 渲染 / 网络任何一处抛错都要放锁并刷新状态，
      // 否则 intakeBusy 永远为 true，后面每一句都被 if (intakeBusy) return 静默吞掉。
      intakeBusy = false;
      renderQuick();
      updateStartState();
    }
  }

  /* IE11 兜底：没有 ReadableStream / TextDecoder，读不了流。
     改走 /api/chat（一次性返回，后端和流式版共用同一套逻辑），
     拿到整段再交给打字机慢慢打，观感差别只是"等一会儿然后一次性出现"。 */
  async function chatStreamFallback(payload, onDelta) {
    console.log("[Viewsprouter] → POST /api/chat（IE 非流式兜底）");
    const r = await fetch(API + "/api/chat", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const d = await r.json();
    if (d && d.error) throw new Error(d.reply || "对话失败");
    const reply = (d && d.reply) || "";
    if (reply && onDelta) onDelta(reply);
    return { reply: reply, files: (d && d.files) || [], need_confirm: (d && d.need_confirm) || null };
  }

  /* 流式对话：逐帧读 SSE，边收边渲染。
     不用 EventSource：它只能 GET，发不了消息体；这里用 fetch + ReadableStream 手动解帧。 */
  async function chatStream(payload, onDelta, onTool) {
    if (!window.ReadableStream || !window.TextDecoder) {
      return await chatStreamFallback(payload, onDelta);
    }
    console.log("[Viewsprouter] → POST /api/chat/stream（流式）");
    const r = await fetch(API + "/api/chat/stream", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!r.ok || !r.body) throw new Error("HTTP " + r.status);
    const reader = r.body.getReader();
    const dec = new TextDecoder("utf-8");
    let buf = "";
    const out = { reply: "", files: [], need_confirm: null };
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let idx;
      while ((idx = buf.indexOf("\n\n")) >= 0) {
        const frame = buf.slice(0, idx);
        buf = buf.slice(idx + 2);
        let ev = "message", data = "";
        frame.split("\n").forEach((line) => {
          if (line.startsWith("event:")) ev = line.slice(6).trim();
          else if (line.startsWith("data:")) data += line.slice(5).trim();
        });
        if (!data) continue;
        let d = null;
        try { d = JSON.parse(data); } catch (e) { continue; }
        if (ev === "delta") {
          out.reply += d.t || "";
          if (onDelta) onDelta(d.t || "");
        } else if (ev === "tool") {
          if (onTool) onTool(d);
        } else if (ev === "done") {
          out.reply = d.reply || out.reply;
          out.files = d.files || [];
          out.need_confirm = d.need_confirm || null;
        } else if (ev === "error") {
          throw new Error(d.message || "对话失败");
        }
      }
    }
    return out;
  }

  /* ---------- 回复文本渲染 ----------
     AI 会写代码，但以前整段塞在 <p> 里：三反引号照抄、正文字体导致缩进对不齐，
     根本没法抄。这里把 ``` 代码块单独渲染成等宽块（带复制按钮）。
     Markdown 只认最常用的一小撮（标题 / 列表 / 引用 / 表格 / 加粗 / 斜体 / 行内代码 / 链接），
     认完剩下的孤立星号一律清掉——模型偶尔用 `*重点*` 或拿 `*` 当项目符号，
     不处理就会在正文里冒出一堆莫名其妙的 *，这是用户最直接的观感问题。
     全部走 textContent / createTextNode，不拼 HTML 字符串，避免注入。 */

  /* 行内：把 **粗** `code` *斜* ~~删~~ [文字](链接) 切成 DOM 片段 */
  function inlineInto(el, text) {
    if (!text) return;
    const re = /(\*\*[^*\n]+\*\*|__[^_\n]+__|~~[^~\n]+~~|`[^`\n]+`|\*[^*\n]+\*|\[[^\]\n]+\]\([^)\s]+\))/g;
    let last = 0;
    let m;
    const put = (s) => {
      // 走到这里的都是没被上面规则认领的普通文字：星星月亮一律抹掉
      const clean = s.replace(/\*/g, "");
      if (clean) el.appendChild(document.createTextNode(clean));
    };
    while ((m = re.exec(text)) !== null) {
      if (m.index > last) put(text.slice(last, m.index));
      const tok = m[0];
      if (tok.startsWith("**") || tok.startsWith("__")) {
        const b = document.createElement("b");
        b.textContent = tok.slice(2, -2);
        el.appendChild(b);
      } else if (tok.startsWith("~~")) {
        const s = document.createElement("s");
        s.textContent = tok.slice(2, -2);
        el.appendChild(s);
      } else if (tok.startsWith("`")) {
        const c = document.createElement("code");
        c.className = "inline";
        c.textContent = tok.slice(1, -1);
        el.appendChild(c);
      } else if (tok.startsWith("[")) {
        const mm = tok.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
        const a = document.createElement("a");
        a.className = "md-a";
        a.textContent = (mm && mm[1]) || tok;
        a.href = (mm && mm[2]) || "#";
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        el.appendChild(a);
      } else {
        const i = document.createElement("i");
        i.textContent = tok.slice(1, -1);
        el.appendChild(i);
      }
      last = m.index + tok.length;
    }
    if (last < text.length) put(text.slice(last));
  }

  function buildMdTable(rows) {
    const wrap = document.createElement("span");
    wrap.className = "md-tablewrap";
    const tb = document.createElement("table");
    tb.className = "md-table";
    let headDone = false;
    rows.forEach((r, idx) => {
      if (/^\s*\|[\s:|-]+\|\s*$/.test(r)) { headDone = true; return; }  // |---|:--| 分隔行不显示
      const cells = r.trim().replace(/^\|/, "").replace(/\|$/, "").split("|");
      const tr = document.createElement("tr");
      cells.forEach((c) => {
        const cell = document.createElement(idx === 0 && !headDone ? "th" : "td");
        inlineInto(cell, c.trim());
        tr.appendChild(cell);
      });
      tb.appendChild(tr);
    });
    wrap.appendChild(tb);
    return wrap;
  }

  /* 块级：按行识别标题 / 列表 / 引用 / 表格 / 分隔线，其余按段落。
     块元素统一用 span + display:block —— <p> 里塞 div/table 属于非法结构，
     换个浏览器就可能被拆开，span 最稳。 */
  function appendPlain(frag, text, streaming) {
    if (!text) return;
    if (streaming) text = text.replace(/[*_~`]+$/, "");   // 末尾半截标记先抹掉，别闪星号
    const lines = text.split("\n");
    let i = 0;
    while (i < lines.length) {
      const line = lines[i].replace(/\s+$/, "");
      if (/^\s*\|.*\|\s*$/.test(line)) {
        const rows = [];
        while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) { rows.push(lines[i]); i++; }
        frag.appendChild(buildMdTable(rows));
        continue;
      }
      if (/^\s*([-*_])\s*\1\s*\1[\s\-*_]*$/.test(line)) {
        const hr = document.createElement("span"); hr.className = "md-hr"; frag.appendChild(hr); i++; continue;
      }
      const h = line.match(/^\s{0,3}(#{1,6})\s+(.*)$/);
      if (h) {
        const d = document.createElement("span");
        d.className = "md-h" + (h[1].length <= 2 ? " md-h1" : "");
        inlineInto(d, h[2].replace(/\s*#+\s*$/, ""));
        frag.appendChild(d); i++; continue;
      }
      const li = line.match(/^\s*[-*•]\s+(.*)$/);
      if (li) {
        const d = document.createElement("span"); d.className = "md-li";
        const dot = document.createElement("span"); dot.className = "md-dot"; dot.textContent = "•";
        const s = document.createElement("span"); s.className = "md-lt";
        inlineInto(s, li[1]);
        d.appendChild(dot); d.appendChild(s); frag.appendChild(d); i++; continue;
      }
      const ol = line.match(/^\s*(\d{1,2})[.)]\s+(.*)$/);
      if (ol) {
        const d = document.createElement("span"); d.className = "md-li";
        const dot = document.createElement("span"); dot.className = "md-dot md-num"; dot.textContent = ol[1] + ".";
        const s = document.createElement("span"); s.className = "md-lt";
        inlineInto(s, ol[2]);
        d.appendChild(dot); d.appendChild(s); frag.appendChild(d); i++; continue;
      }
      const q = line.match(/^\s*>\s?(.*)$/);
      if (q) {
        const d = document.createElement("span"); d.className = "md-q"; inlineInto(d, q[1]);
        frag.appendChild(d); i++; continue;
      }
      if (!line.trim()) {
        const g = document.createElement("span"); g.className = "md-gap"; frag.appendChild(g); i++; continue;
      }
      const d = document.createElement("span"); d.className = "md-p";
      inlineInto(d, line);
      frag.appendChild(d); i++;
    }
  }

  /* 太长的回复默认折起来：用户抱怨「看不下去」时，先给他一个能一眼扫完的高度 */
  function maybeFold(pEl) {
    const host = pEl.parentElement;
    if (!host) return;
    const old = host.querySelector(".md-more");
    if (old) old.remove();
    pEl.classList.remove("folded");
    if (pEl.scrollHeight < 520) return;
    pEl.classList.add("folded");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "md-more";
    btn.textContent = "展开全文";
    btn.addEventListener("click", () => {
      const folded = pEl.classList.toggle("folded");
      btn.textContent = folded ? "展开全文" : "收起";
    });
    host.insertBefore(btn, pEl.nextSibling);
  }

  function renderRich(pEl, raw, streaming) {
    const text = raw || "";
    const frag = document.createDocumentFragment();
    // 按 ``` 切分：偶数段是普通文本，奇数段是代码块
    const parts = text.split("```");
    parts.forEach((seg, i) => {
      if (i % 2 === 0) {
        appendPlain(frag, seg, streaming);
        return;
      }
      const closed = i < parts.length - 1;   // 后面还有 ``` 才算写完
      if (!closed) {
        // 还没收尾：先当普通文本显示，避免代码块边打边跳
        appendPlain(frag, "```" + seg, streaming);
        return;
      }
      // 第一行通常是语言标识（python / js …），不显示
      const body = seg.replace(/^[a-zA-Z0-9_+#-]*\r?\n/, "");
      const code = document.createElement("code");
      code.className = "codeblock";
      code.textContent = body.replace(/\n$/, "");
      if (!streaming) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "code-copy";
        btn.textContent = "复制";
        btn.addEventListener("click", () => {
          const done = () => {
            btn.textContent = "已复制";
            setTimeout(() => (btn.textContent = "复制"), 1200);
          };
          if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(code.textContent).then(done, done);
          } else {
            done();
          }
        });
        code.appendChild(btn);
      }
      frag.appendChild(code);
    });
    if (streaming) {
      const caret = document.createElement("span");
      caret.className = "caret";
      caret.textContent = "▍";
      frag.appendChild(caret);
    }
    pEl.replaceChildren(frag);
    if (!streaming) maybeFold(pEl);
  }

  /* 打字机：把流式送来的字先排队，再按固定节奏往气泡里放。
     为什么需要它：模型的 chunk 大小不固定，一次可能送来一整句。
     直接 textContent += t 会「唰」地整段出现——那才是"看着不像流式"的真正原因，
     跟后端是不是流式没关系。这里把节奏控制权拿回前端：
     积压越多放得越快，既明显又不拖沓（40 字/秒左右，接近人说话的观感）。
     render 回调：每输出一批就重新渲染整段（含代码块），而不是简单 += 纯文本。 */
  function makeTypewriter(pEl, scrollEl, render) {
    const q = [];          // 待显示的字符队列（按码点拆，避免把 emoji 拆坏）
    let timer = null;
    let drained = null;    // 队列排空后要执行的回调（收尾等待用）
    let shown = "";        // 已经显示出去的文本

    // 节奏：常态约 30~75 字/秒（明显能看见一个字一个字往外冒），
    // 只有积压特别多时才加速，免得长回复要等半天
    const tickMs = (n) => (n < 40 ? 32 : n < 120 ? 26 : n < 300 ? 20 : 14);
    const perTick = (n) => (n < 40 ? 1 : n < 120 ? 2 : n < 300 ? 3 : 6);

    const step = () => {
      if (!q.length) {
        timer = null;
        if (drained) { const f = drained; drained = null; f(); }
        return;
      }
      shown += q.splice(0, perTick(q.length)).join("");
      if (render) render(shown, true);
      else pEl.textContent = shown;
      if (scrollEl) scrollEl.scrollTop = scrollEl.scrollHeight;
      timer = setTimeout(step, tickMs(q.length));
    };

    return {
      text() { return shown; },
      push(text) {
        if (!text) return;
        // 用 apply 而不是展开运算符：转成 ES5 后展开会引入 Babel 辅助函数，
        // 而 tests/test_typewriter.js 是把这个函数单独抽出来跑的
        q.push.apply(q, Array.from(text));
        if (!timer) timer = setTimeout(step, 0);
      },
      /* 队列排空后再 resolve：done 帧到了也要等字打完，否则会瞬间补全、前功尽弃 */
      flush() {
        return new Promise((resolve) => {
          if (!q.length && !timer) return resolve();
          drained = resolve;
        });
      },
      /* 出错/兜底时立即放完，别让半截文字卡住 */
      finishNow() {
        q.length = 0;
        if (timer) { clearTimeout(timer); timer = null; }
        if (drained) { const f = drained; drained = null; f(); }
      },
    };
  }

  function sendFree() {
    const text = el.identityInput.value.trim();
    if (!text) return;
    el.identityInput.value = "";
    // 对话模式：这一句就是任务本身，直接交给主循环拆步骤、调工具、出成果
    if (agentMode) { agentSend(text); return; }
    // 检测前的「了解你」对话不能靠 data-phase 判断：
    // 报告生成后、或者刷新页面恢复上次报告时，phase 会被置成 "done"，
    // 而重新采集并不会把它改回 "intake"。于是第二轮采集之后，用户说的
    // 每句话都被当成「报告追问」，不进 intakeAnswers，spoke 永远 false，
    // 「开始检测」就一直灰着——这正是「采集好了、对话了、按钮还是不亮」的根因。
    // 真正可靠的信号只有两个：这次有新数据、且当前没在跑检测。
    if (dataReady && !running) {
      pushMsg("user", text);
      sendIntake(text);
      return;
    }
    pushMsg("user", text);
    const p = pushMsg("agent", "思考中", true);
    if (!ONLINE) {
      p.classList.remove("typing");
      p.textContent = "离线模式无法对话，请先启动后端（双击 启动.bat）。";
      el.chatLog.scrollTop = el.chatLog.scrollHeight;
      return;
    }
    chatHistory.push({ role: "user", content: text });
    const attachments = pendingFiles.map((f) => ({ filename: f.filename, content: f.isText ? f.content : "[二进制文件]", isText: f.isText }));
    pendingFiles = []; renderFileList();
    const payload = {
      message: text, report_id: lastReportId || "", history: chatHistory,
      session_id: agentSessionId,
      page_state: { sample: currentSample || "", analyzed: analyzed },
      attachments,
    };

    // 工具调用的痕迹挂在气泡下方（一句话说清「刚才查了什么」），不打断正文
    let toolBox = null;
    const onTool = (d) => {
      if (!toolBox) {
        toolBox = document.createElement("div");
        toolBox.className = "ai-tools";
        (p.parentElement || p).appendChild(toolBox);
      }
      const chip = document.createElement("span");
      chip.className = "ai-tool" + (d.ok ? "" : " fail");
      const secs = d.duration_ms ? (d.duration_ms / 1000).toFixed(1) + "s" : "";
      chip.textContent = (d.ok ? "✓ " : "✕ ") + (d.display || d.name) + (secs ? " · " + secs : "");
      chip.title = d.summary || "";
      toolBox.appendChild(chip);
      el.chatLog.scrollTop = el.chatLog.scrollHeight;
    };

    const tw = makeTypewriter(p, el.chatLog, (t, streaming) => renderRich(p, t, streaming));
    chatStream(payload, (t) => {
      if (p.classList.contains("typing")) {
        p.classList.remove("typing");
        p.classList.add("streaming");
        p.textContent = "";
      }
      tw.push(t);
    }, onTool)
      .then(async (data) => {
        await tw.flush();                 // 字打完再定稿，否则 done 一到就瞬间补全
        p.classList.remove("typing", "streaming");
        let reply = data.reply || "（无回复）";
        renderRich(p, reply, false);

        // 危险操作：AI 要覆盖已有文件时，先问用户
        if (data.need_confirm) {
          const ok = await askConfirm(data.need_confirm.message,
            { title: "覆盖文件确认", yes: "覆盖", no: "保留原文件" });
          try {
            const r2 = await fetch(API + "/api/chat/confirm", {
              method: "POST", headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ id: data.need_confirm.id, allow: ok }),
            });
            const d2 = await r2.json();
            reply = d2.reply || (ok ? "已覆盖。" : "已取消。");
            if (d2.files) data.files = d2.files;
          } catch (e) {
            reply = "确认请求发送失败：" + e;
          }
          renderRich(p, reply, false);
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
          // 只有 HTML 才适合内嵌预览；Word/Excel 只能下载
          if (/\.html?$/i.test(last.filename)) {
            el.reportArea.innerHTML = `<iframe class="report-iframe" src="${ONLINE ? API : ""}/api/artifact/${last.filename}"></iframe>`;
          }
        }
        chatHistory.push({ role: "assistant", content: reply });
        el.chatLog.scrollTop = el.chatLog.scrollHeight;
      })
      .catch((e) => {
        tw.finishNow();
        p.classList.remove("typing", "streaming");
        p.textContent = "对话暂时连不上（" + (e && e.message ? e.message : e) + "），稍后再试一次。";
        el.chatLog.scrollTop = el.chatLog.scrollHeight;
      });
  }

  /* ================= 欢迎首页（Agent 形态）=================
     一打开是干净首页：产品图标出场 → 一句话输入框 → 功能入口依次淡入。
     点入口 / 发一句话后淡出，露出后面的工作台。所有动作都复用已有能力，
     不重写流程：一句话走 agentSend，历史走历史菜单，采集走 B站/抖音入口。 */
  (function initHome() {
    const home = $("home");
    if (!home) return;
    let closed = false;

    // 调试 / 直达参数下不挡首页（?phase= / ?guide= 要直接看到对应界面）
    const q0 = new URLSearchParams(location.search);
    if (q0.get("phase") || q0.get("guide") || q0.get("mode") === "classic") {
      home.hidden = true; closed = true;
    }

    function markRail(name) {
      Array.prototype.forEach.call(document.querySelectorAll(".rail-item"), (b) => {
        b.classList.toggle("on", b.getAttribute("data-rail") === name);
      });
    }

    function closeHome() {
      if (closed) return;
      closed = true;
      if (window.__vwPush) window.__vwPush("work");   // 进入工作台 → 记一条历史（供返回箭头回首页）
      home.classList.add("is-leaving");
      setTimeout(() => { home.hidden = true; }, 300);
      // 关掉后把焦点交回工作台输入框
      setTimeout(() => { if (el.identityInput) el.identityInput.focus(); }, 320);
    }
    function replaySprout() {
      // 重播绿芽破土：容器上浮淡入 + 茎顶出 + 两叶依次舒展
      // 关键：动画挂在内层 .sp-arc/.sp-stem/.sp-leaf-l/.sp-leaf-r 上（带 both 会停在终态），
      // 必须一并重置，否则点「功能首页」回来只会看到长好的绿芽，不会重新出土。
      const logo = $("homeLogo");
      if (!logo) return;
      const nodes = [logo].concat(
        Array.prototype.slice.call(logo.querySelectorAll(".sp-arc, .sp-stem, .sp-leaf-l, .sp-leaf-r"))
      );
      nodes.forEach((n) => { n.style.animation = "none"; });
      void logo.offsetWidth;                 // 强制重排：让 none 生效到整棵子树
      nodes.forEach((n) => { n.style.animation = ""; });  // 恢复 → CSS 动画从头播
    }
    function openHome() {
      // 回到简洁首页：清掉淡出态并重新触发出场动画
      home.hidden = false;
      home.classList.remove("is-leaving");
      closed = false;
      replaySprout();
      markRail("home");
      if (window.__vwPush && !window.__vwPopNav) window.__vwPush("home");  // 主动回首页记历史；popstate 恢复不重复记
      setTimeout(() => { const hi = $("homeInput"); if (hi) hi.focus(); }, 60);
    }
    window.__vwCloseHome = closeHome;   // 供工作台内部在需要时主动收起首页
    window.__vwOpenHome = openHome;     // 供左栏 / 品牌入口回首页

    function runTask(text) {
      const t = String(text || "").trim();
      if (!t) return;
      closeHome();
      // 略等淡出，再送进 Agent 主循环（用户看到的是"首页淡出 → 对话里出现这句"）
      setTimeout(() => {
        if (agentMode) agentSend(t);
        else {
          if (el.identityInput) el.identityInput.value = t;
          sendFree();
        }
      }, 240);
    }

    const hInput = $("homeInput");
    const hSend = $("homeSendBtn");
    if (hSend) hSend.addEventListener("click", () => runTask(hInput && hInput.value));
    if (hInput) hInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); runTask(hInput.value); }
    });
    if ($("homeUploadBtn")) $("homeUploadBtn").addEventListener("click", () => {
      closeHome();
      setTimeout(() => { if (el.fileInput) el.fileInput.click(); }, 300);
    });
    if ($("homeSkip")) $("homeSkip").addEventListener("click", closeHome);

    const ENTRY_TASKS = {
      detect: "帮我看看最近是不是一直在刷同一类内容，我想知道自己的信息茧长什么样",
      route:  "给我一份能真正换换口味的破茧路线，最好是具体能看到的内容",
    };
    /* 首页功能卡（检测信息茧 / 破茧路线）：先走「新对话」那条完整路径，再把预设问题
       填进输入框，不自动发送。这样进到的页面和点「新对话」一模一样——新会话 id、
       不沿用上一条对话的数据和报告、对话流清空；用户按回车或点发送才开跑。
       之前这里直接 runTask()，会拿旧会话的数据立刻跑起来，页面状态与新对话对不上。 */
    function runFreshEntry(text) {
      const t = String(text || "").trim();
      if (!t) return;
      closeHome();
      setTimeout(() => {
        const ns = $("newSessionBtn");
        if (ns && !ns.hidden) ns.click();   // 与左栏「＋ 新对话」同一个处理器，不另写一套重置
        markRail("home");
        setTimeout(() => {
          if (el.identityInput) {
            el.identityInput.value = t;
            el.identityInput.focus();
          }
        }, 150);
      }, 300);
    }
    Array.prototype.forEach.call(document.querySelectorAll(".home-entry"), (card) => {
      card.addEventListener("click", () => {
        const go = card.getAttribute("data-go");
        if (go === "detect" || go === "route") { runFreshEntry(ENTRY_TASKS[go]); return; }
        if (go === "history") {
          closeHome(); markRail("history");
          setTimeout(() => { if (el.historyBtn) el.historyBtn.click(); }, 300);
          return;
        }
        if (go === "upload") {
          closeHome(); markRail("upload");
          setTimeout(() => {
            // 手动模式左栏有 B站/抖音；对话模式也应能采集：提示一句并打开文件选择
            pushMsg("agent", "想从本机文件导入观看记录，直接把 CSV 拖进来或点下面的 📎；要连 B站/抖音采集，切到「手动模式」后在左栏选数据源。");
            if (el.fileInput) el.fileInput.click();
          }, 300);
          return;
        }
      });
    });

    if ($("homeKeyBtn")) $("homeKeyBtn").addEventListener("click", () => {
      if (el.keyFolderBtn) el.keyFolderBtn.click();
    });
    if ($("homeGuideBtn")) $("homeGuideBtn").addEventListener("click", () => {
      const g = $("guideOpen"); if (g) g.click();
    });

    /* ---- 常驻左栏（对话产品形态）---- */
    if ($("railBrand")) $("railBrand").addEventListener("click", openHome);
    if ($("railNew")) $("railNew").addEventListener("click", () => {
      closeHome();
      setTimeout(() => { const ns = $("newSessionBtn"); if (ns) ns.click(); }, 300);
      markRail("home");
    });

    // 点历史会话 → 关首页、打开对应报告、高亮当前项
    const sessionsBox = $("railSessions");
    if (sessionsBox) {
      sessionsBox.addEventListener("click", (e) => {
        const conv = e.target.closest(".rail-conv");
        if (!conv) return;
        const rid = conv.getAttribute("data-rid");
        if (!rid) return;
        closeHome();
        Array.prototype.forEach.call(sessionsBox.querySelectorAll(".rail-conv"), (c) => c.classList.remove("on"));
        conv.classList.add("on");
        setTimeout(() => { if (typeof openDrawer === "function") openDrawer(rid); }, 260);
      });
    }
    // 搜索历史对话：按标题/时间过滤已渲染的会话项
    const railSearch = $("railSearch");
    if (railSearch) railSearch.addEventListener("input", () => {
      const kw = String(railSearch.value || "").trim().toLowerCase();
      Array.prototype.forEach.call(document.querySelectorAll(".rail-conv"), (c) => {
        const hit = !kw || (c.textContent || "").toLowerCase().indexOf(kw) >= 0;
        c.style.display = hit ? "" : "none";
      });
      Array.prototype.forEach.call(document.querySelectorAll(".rail-group"), (g) => {
        const any = Array.prototype.some.call(g.querySelectorAll(".rail-conv"), (c) => c.style.display !== "none");
        g.style.display = any ? "" : "none";
      });
    });

    Array.prototype.forEach.call(document.querySelectorAll(".rail-item"), (b) => {
      b.addEventListener("click", () => {
        const go = b.getAttribute("data-rail");
        if (go === "home") { openHome(); return; }
        if (go === "key") { if (el.keyFolderBtn) el.keyFolderBtn.click(); return; }
        if (go === "guide") { const g = $("guideOpen"); if (g) g.click(); return; }
        if (go === "mode") { const m = $("modeToggleBtn"); if (m) m.click(); return; }
        // 桌面快捷方式：按钮自己的点击处理在 initDeskBtn 里，这里直接返回。
        // 以前转发到顶栏的 #deskBtn.click()——顶栏按钮 11-19 删了，
        // 若还转发给同一个元素会自己点自己、无限递归。
        if (go === "desk") return;
        if (go === "skill") { skillPanel.open(); return; }
        if (go === "agents") { closeHome(); agentPanel.open(); return; }
        // 本地管理页拆成三个独立页面，各自一个路由
        if (go === "admin-data" || go === "admin-users" || go === "admin-team") {
          window.open("/" + go, "_blank");
          return;
        }
      });
    });
  })();

  /* ================= 视图历史路由（返回/前进箭头，2026-11-17）=================
     问题：以前首页→工作台→报告都用 CSS 显隐，不改 URL，浏览器 history 只有一条，
     点「返回」直接退出整个页面。这里用 history.state 记录三个视图：
       home  = 欢迎首页   work = 对话工作台   report = 报告抽屉(+rid)
     主动导航调 __vwPush 压栈；浏览器返回/前进触发 popstate 恢复视图（用 __vwPopNav 抑制重复压栈）。
     用 history.state 而非 hash 字符串，避免和已有的 #key 钥匙直达逻辑冲突。 */
  (function initViewRouter() {
    if (!window.history || !window.history.pushState) return;  // 老浏览器降级：无路由，功能照常

    const home = $("home");
    // 初始视图：agent 模式下首页可见就是 home，否则 work
    const initial = (home && !home.hidden) ? "home" : "work";
    try {
      history.replaceState({ vw: initial, rid: "" }, "", location.href);
    } catch (e) { /* file:// 等场景忽略 */ }

    window.__vwPopNav = false;
    window.__vwPush = function (view, rid) {
      if (window.__vwPopNav) return;                 // popstate 恢复时不再压栈
      try {
        const st = { vw: view, rid: rid || "" };
        const cur = history.state;
        if (cur && cur.vw === view && cur.rid === st.rid) return;  // 同一视图不重复压
        history.pushState(st, "", location.href);
      } catch (e) { /* 忽略 */ }
    };

    function restore(st) {
      const v = st && st.vw;
      // 报告抽屉 / Skill 面板 / 协作面板都是叠在视图上的浮层：返回时先收浮层，
      // 不再让浏览器后退一步就退出整个页面。
      if (v !== "skill" && typeof window.__vwSkillIsOpen === "function"
          && window.__vwSkillIsOpen() && typeof window.__vwSkillClose === "function") {
        window.__vwSkillClose();
      }
      if (v !== "agents" && typeof window.__vwAgentsIsOpen === "function"
          && window.__vwAgentsIsOpen() && typeof window.__vwAgentsClose === "function") {
        window.__vwAgentsClose();
      }
      window.__vwPopNav = true;
      try {
        if (v === "skill") {
          // 浏览器「前进」回到面板：重新打开（open 内部因 __vwPopNav 抑制不会重复压栈）
          if (typeof window.__vwSkillOpen === "function") window.__vwSkillOpen();
        } else if (v === "agents") {
          if (typeof window.__vwAgentsOpen === "function") window.__vwAgentsOpen();
        } else if (v === "home") {
          // 回首页不收报告：用户开着的那份要一直留着（silent 只切视图、不动抽屉）
          if (typeof closeDrawer === "function") closeDrawer({ silent: true });
          if (typeof window.__vwOpenHome === "function") window.__vwOpenHome();
        } else if (v === "report") {
          if (typeof window.__vwCloseHome === "function") window.__vwCloseHome();
          if (st.rid && typeof openDrawer === "function") openDrawer(st.rid);
        } else {  // work
          if (typeof window.__vwCloseHome === "function") window.__vwCloseHome();
          // 【用户要求】问了几句话后回到工作台，不再把开着的报告关掉。
          if (typeof closeDrawer === "function") closeDrawer({ silent: true });
        }
      } finally {
        // 让本轮的 setTimeout（如 closeHome 的 300ms 淡出）跑完前保持抑制，下一帧再放开
        setTimeout(() => { window.__vwPopNav = false; }, 60);
      }
    }

    window.addEventListener("popstate", function (e) {
      restore(e.state || { vw: "work" });
    });
  })();

  /* ================= 启动 ================= */
  const _q = new URLSearchParams(location.search);
  // 调试用：?phase=running / ?phase=done 可直接预览对应布局
  const _ph = _q.get("phase");
  setPhase(["intake", "running", "done"].includes(_ph) ? _ph : "intake");
  applyMode();
  updateStartState();

  /* 新对话没数据、但本机根目录还留着上次导入/采集的记录时，明确提示并沿用：
     否则用户「刚导入几千条，一开新对话就只剩 2 条」，会以为数据丢了（11-25 反馈）。 */
  if (ONLINE) {
    fetch(withSid(API + "/api/data-status"), { cache: "no-store" })
      .then((r) => r.json())
      .then((s) => {
        if (dataReady || running) return;
        const sh = s && s.shared;
        if (!sh || !sh.has) return;
        currentSample = sh.sample || "imported";
        lastImportedLabel = "上次导入的记录";
        dataReady = true;
        pushMsg("agent", `检测到你之前导入/采集过 ${sh.rows} 条记录，已自动沿用；想重新采集就点左栏对应的采集按钮。`);
        updateStartState();
      })
      .catch(() => {});
  }

  /* 不再在对话里推送往期报告卡：历史报告统一从左栏的历史会话列表进入，
     刷新后对话首屏保持干净，只有本轮真正新生成的报告才会推产物卡。 */
  // 刻意不在启动时读 /api/data-status，也不自动导入本机残留文件：
  // 上一版这么做过，结果后端留着上次采集的 1785 条旧记录，
  // 用户刚打开页面、什么都没采，按钮就亮了，还可能拿旧数据出报告。
  // 规则改成硬性的：dataReady 只能由用户**这一次**主动采集/导入置 true。
  // 采集前的 discardPreviousData() 会先把旧记录清掉，所以本次检测不会混进旧数据。
  // 对话模式首屏就是「一句话」入口；手动模式保留原来的「先聊现状，再聊目标」
  pushMsg("agent", agentMode ? AGENT_TALK.greeting : INTAKE.greeting);
  renderQuick();
  // 首页盖着时不抢焦点，否则光标落在被遮住的工作台输入框里
  if (!document.getElementById("home") || document.getElementById("home").hidden) {
    el.identityInput.focus();
  } else if (document.getElementById("homeInput")) {
    document.getElementById("homeInput").focus();
  }

  /* 历史记录入口：启动就拉一次，不必等跑完检测才出现 */
  if (ONLINE) loadReportHistory(lastReportId || "");

  /* ================= 新手引导（使用说明） =================
     默认对话模式：讲清「说一句话 → 计划卡 → 步骤行 → 文件卡 → 右栏收放 → 追问改稿」，
     不再提「选数据源 / 点开始检测 / 看右栏」那套旧三栏操作。
     手动模式仍显示原来的 4 页；关掉后不再自动弹，左栏底部「使用说明」可重开。
     没做成"贴一屏长文"：那种没人读；也没做成悬浮气泡引导：三栏都能拖拽，
     气泡对准的元素一动就跑偏。 */
  const GUIDE_KEY = "mw_guide_seen_v2";   // 换 key：改版后的说明至少自动出现一次
  /* 对话模式（默认）：5 页，全程不出现「开始检测」按钮 */
  const GUIDE_STEPS_AGENT = [
    {
      icon: "💬",
      title: "一句话就够了",
      key: "这里<b>没有「开始检测」按钮</b>——把想看的事说一句就行。",
      points: [
        "比如「帮我看看最近是不是一直在刷美食，想换点别的」",
        "我会先给一张计划卡，说清打算分几步",
        "采集、检测、出报告都在同一条对话里接着做，不用换页面",
      ],
      tip: "不想打字就点输入框上方的示例句，点一下直接开跑；想换话题点「↻ 换一批」，36 句轮着出。",
    },
    {
      icon: "⚙️",
      title: "我会自己拆步骤、调工具",
      key: "<b>计划 → 工具 → 结果回灌</b>，每一步都在这条对话里看得见。",
      points: [
        "计划卡：这一步打算做哪几件事（实际顺序由每步的真实结果决定）",
        "步骤行：调了哪个工具、耗时多少、返回了什么，点开能看明细",
        "失败会自动重试、必要时请你二次确认，不会假装成功",
      ],
    },
    {
      icon: "📄",
      title: "报告是一张文件卡",
      key: "<b>点卡片才从右侧放出报告</b>，右栏可收起、可再放出。",
      points: [
        "报告生成后出现在对话里，不会自动占满屏幕",
        "点「打开预览 →」右侧滑出；头部「收起 ›」收回，右边留一条细把手",
        "卡片上可直接下载 Word；往期报告从左栏的历史会话列表随时翻回",
      ],
    },
    {
      icon: "📥",
      title: "数据从哪来 · 钥匙",
      key: "首次要你自己的 <b>API key</b>（DeepSeek / 学校网关都行）和一次观看记录采集。",
      points: [
        "没 key 会锁死：点左栏底部「API 钥匙」填自己的 key，真实验证后激活",
        "说了第一句后，我会给一张「去采集」卡：B站 / 抖音点一下即可",
        "采集完成会自动接着刚才那句跑，不用再说一遍、也不用点按钮",
        "B站 / 抖音需浏览器已登录，并允许一次远程调试 <code>edge://inspect</code>",
      ],
    },
    {
      icon: "🔁",
      title: "接着聊 · 留了退路",
      key: "出完报告还能在<b>同一条会话</b>里改，不用从头再来。",
      points: [
        "「换个角度再来一版」→ 新报告标 v2，报告下拉可切回旧版对比",
        "「多给点抖音的资源」「把第二节换个说法」都能接着说",
        "左栏顶部「＋ 新对话」清空会话；左栏底部「手动模式」或 <code>?mode=classic</code> 切回旧三栏（那里才用「开始检测」）",
      ],
      tip: "投屏演示用 <code>?guide=1~5</code> 直接翻页；左栏底部「使用说明」随时重看。",
    },
  ];
  /* 手动模式（旧三栏）：保留原来的 4 页，退回旧界面时说明才不会对不上 */
  const GUIDE_STEPS_CLASSIC = [
    {
      icon: "🎯",
      title: "它是干什么的",
      key: "看清<b>你每天在被什么内容喂</b>，然后告诉你怎么破。",
      points: [
        "读你的 B站 / 抖音观看记录",
        "出一份 HTML 报告：看什么 · 几点看 · 重复多少",
        "附一份破壁清单：接下来该看点别的什么",
      ],
    },
    {
      icon: "⚡",
      title: "三步就出报告",
      key: "<b>选数据源 → 点开始检测 → 看右栏报告</b>",
      points: [
        "左栏选一个数据源",
        "点「开始检测」（先说一句自己的情况，报告会更贴合）",
        "十几秒后，右栏出报告",
      ],
    },
    {
      icon: "📥",
      title: "数据从哪来",
      key: "点一下就行，<b>不用装插件，也不用自己导出文件</b>。",
      points: [
        "B站 / 抖音：点它 → 选范围 → 开始采集",
        "首次要在 <code>edge://inspect</code> 勾一次「允许远程调试」",
        "点「哔哩哔哩」或「抖音」开始采集",
      ],
    },
    {
      icon: "📊",
      title: "报告怎么看",
      key: "先看第一行：<b>这次分析的是哪段数据</b>（多少条、几天）。",
      points: [
        "五个数字：杂不杂 · 多不多 · 重不重复 · 几点刷 · 存不存",
        "再往下：品类分布、时段分布",
        "最有用的是破壁清单和 7 天建议",
        "还想问，直接在左栏问它",
      ],
    },
  ];
  function guideSteps() { return agentMode ? GUIDE_STEPS_AGENT : GUIDE_STEPS_CLASSIC; }

  let guideIdx = 0;
  const guideMask = $("guideMask");

  function guidePaint() {
    const steps = guideSteps();
    if (guideIdx >= steps.length) guideIdx = 0;
    const st = steps[guideIdx];
    $("guideStepNo").textContent = (guideIdx + 1) + " / " + steps.length;
    $("guideBody").innerHTML =
      '<div class="guide-head">' +
        '<span class="guide-ico">' + st.icon + "</span>" +
        '<h3 class="guide-h">' + st.title + "</h3>" +
      "</div>" +
      (st.key ? '<p class="guide-key">' + st.key + "</p>" : "") +
      '<ul class="guide-list">' + st.points.map(function (t) { return "<li>" + t + "</li>"; }).join("") + "</ul>" +
      (st.tip ? '<p class="guide-tip">' + st.tip + "</p>" : "");
    $("guideBody").scrollTop = 0;
    $("guideDots").innerHTML = steps.map(function (_, i) {
      return '<i class="' + (i === guideIdx ? "on" : "") + '"></i>';
    }).join("");
    $("guidePrev").style.visibility = guideIdx === 0 ? "hidden" : "visible";
    $("guideNext").textContent = guideIdx === steps.length - 1 ? "开始使用" : "下一步";
  }

  function openGuide() {
    guideIdx = 0;
    guidePaint();
    guideMask.hidden = false;
    setTimeout(function () { try { $("guideNext").focus(); } catch (e) {} }, 40);
  }

  function closeGuide() {
    guideMask.hidden = true;
    // 关过一次就不再自动弹；想再看走左栏底部「使用说明」
    try { localStorage.setItem(GUIDE_KEY, "1"); } catch (e) {}
  }

  if (guideMask) {
    $("guideOpen").addEventListener("click", openGuide);
    $("guideClose").addEventListener("click", closeGuide);
    $("guideSkip").addEventListener("click", closeGuide);   // 跳过 = 关掉并记住，不再自动弹
    $("guidePrev").addEventListener("click", function () {
      if (guideIdx > 0) { guideIdx--; guidePaint(); }
    });
    $("guideNext").addEventListener("click", function () {
      if (guideIdx < guideSteps().length - 1) { guideIdx++; guidePaint(); }
      else closeGuide();
    });
    // 点遮罩关掉（和别处弹窗一致）
    guideMask.addEventListener("click", function (e) {
      if (e.target === guideMask) closeGuide();
    });
    document.addEventListener("keydown", function (e) {
      if (guideMask.hidden) return;
      if (e.key === "Escape") { closeGuide(); return; }
      if (e.key === "ArrowRight" && guideIdx < guideSteps().length - 1) { guideIdx++; guidePaint(); }
      if (e.key === "ArrowLeft" && guideIdx > 0) { guideIdx--; guidePaint(); }
    });

    // ?guide=3 直接翻到第 3 页（投屏演示、截图用；不影响正常流程）
    const guideWant = parseInt(_q.get("guide") || "0", 10);
    if (guideWant >= 1 && guideWant <= guideSteps().length) {
      setTimeout(function () { openGuide(); guideIdx = guideWant - 1; guidePaint(); }, 200);
    } else {
      // 首次进入自动展示（投屏/回看报告的链接不打扰）
      let guideSeen = null;
      try { guideSeen = localStorage.getItem(GUIDE_KEY); } catch (e) {}
      if (!guideSeen && _q.get("last") !== "1") {
        setTimeout(openGuide, 500);
      }
    }
  }


  /* 刷新后回到上次那份报告。
     以前「当前报告」只存在内存变量里，一刷新右栏就是空白，看起来像报告丢了，
     答辩投屏时得当场去点下拉。这里从 localStorage 取回来，并确认文件还在。 */
  (async function restoreLastReport() {
    if (!ONLINE) return;
    // 默认**不**自动恢复：一进页面右栏就摆着一份旧报告，谁都会以为「我刚刚跑过一遍」，
    // 也和「报告出来就清场、按钮复位」的策略冲突（进去应该是一个干净的初始态）。
    // 要投屏对比、或者想接着看上那份，用 ?last=1 显式取回；平时也能从右栏的报告下拉里选。
    if (_q.get("last") !== "1") return;
    let rid = null;
    try { rid = localStorage.getItem("mw_last_report"); } catch (e) { return; }
    if (!rid) return;
    try {
      // ?last=1 是手动模式的「取回上次那份」，用全量列表；
      // 对话模式才按会话过滤（新对话不该把别的对话的报告当自己的）。
      const url = agentMode ? withSid(API + "/api/reports") : API + "/api/reports";
      const d = await fetch(url, { cache: "no-store" }).then((r) => r.json());
      const alive = (d.items || []).some((it) => it.rid === rid);
      if (!alive) {                       // 文件被清掉了，别留一个永远加载不出来的 iframe
        try { localStorage.removeItem("mw_last_report"); } catch (e) {}
        return;
      }
      showReport(rid);
      loadReportHistory(rid);
      setPhase("done");                   // 不置 done 的话右栏是隐藏的，恢复了也看不见
      el.statusText.textContent = "已恢复上次报告";
    } catch (e) { /* 拉不到就安静跳过，不影响正常检测 */ }
  })();

  // 刷新后若上次检测还没结束，自动等报告落盘并接回显示
  restorePendingReport();

  /* ================= 当前使用者（本地档案） =================
     单机没有联网账号，「用户」是本机使用者档案。切换后开一条新会话，
     保证这一轮采集的报告不会混到上一位使用者名下。 */
  function _userEsc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g,
      c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  }

  async function loadUsers() {
    const sel = $("userSelect");
    if (!sel) return;
    try {
      const r = await fetch(API + "/api/users", { cache: "no-store" });
      if (!r.ok) return;                    // 未解锁时 403：安静跳过
      const d = await r.json();
      if (!d.ok) return;
      const list = d.users || [];
      currentUid = d.active || "";
      let html = list.map(u =>
        `<option value="${_userEsc(u.uid)}">${_userEsc(u.name || u.uid)}</option>`).join("");
      // 云端测试者：只读分组，让分发者在下拉里看到「谁在测」。
      // 不能切换（切换只影响本机数据归属），所以 option 禁用并标注来源。
      const peers = d.peers || [];
      if (peers.length) {
        html += `<optgroup label="团队测试者 · 云端（只读）">` + peers.map(p =>
          `<option value="__cloud__" disabled>${p.online ? "● " : "○ "}` +
          `${_userEsc(p.name)}${p.version ? " · " + _userEsc(p.version) : ""}` +
          ` · ${p.reports} 份</option>`).join("") + `</optgroup>`;
      }
      sel.innerHTML = html;
      sel.value = currentUid;
      const cur = list.find(u => u.uid === currentUid);
      sel.title = "当前使用者：" + (cur ? cur.name : "—") + "（切换后会开启新对话）" +
        (peers.length ? `；云端另有 ${peers.length} 位测试者，仅展示不可切换` : "");
      // 团队登记入口已移到左栏「团队台账」页；工作台只保留使用者下拉。
    } catch (e) { /* 拿不到就保持默认，不挡主流程 */ }
  }

  (function bindUserSelect() {
    const sel = $("userSelect");
    if (!sel) return;
    sel.addEventListener("change", async () => {
      const uid = sel.value;
      const name = sel.options[sel.selectedIndex] ? sel.options[sel.selectedIndex].text : uid;
      try {
        const r = await fetch(API + "/api/admin/users", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "switch", uid }),
        });
        const d = await r.json();
        if (!d.ok) { console.warn("[Viewsprouter] 切换使用者失败：", d.error); return; }
        currentUid = uid;
        // 换一条新会话：这一轮的数据归新使用者，不沿用上一位的采集记录
        const ns = $("newSessionBtn");
        if (ns) ns.click(); else _rotateAgentSid();
        if (el.statusText) el.statusText.textContent = "当前使用者：" + name;
        console.log("[Viewsprouter] 使用者 → " + name + " (" + uid + ")");
      } catch (e) { console.warn("[Viewsprouter] 切换使用者失败：", e); }
    });
    // 从管理页切回来时刷新下拉（那边可能新建 / 删除了使用者）
    window.addEventListener("focus", loadUsers);
    loadUsers();
  })();

  /* 测试授权弹窗（11-26）：启动检查 + 台账页点「加入测试」共用同一弹窗。
     选「仅在本机使用」→ POST local，永不联网也不再弹；
     填昵称点「加入测试反馈」→ 昵称当 ID（后端自动加机器编号），POST register。
     退出走 /api/team/consent state=left：删本机身份、停心跳，看板绿点变灰。 */
  (function bindConsent(){
    const mask = $("consentMask");
    if (!mask) return;
    const nameEl = $("consentName"), msgEl = $("consentMsg"),
          goBtn = $("consentGo"), localBtn = $("consentLocal"),
          closeBtn = $("consentClose");
    const IDLE = "加入测试反馈";
    const say = (text, kind) => {
      msgEl.textContent = text || "";
      if (text) msgEl.dataset.kind = kind || "error";
      else delete msgEl.dataset.kind;
    };
    const reset = () => { goBtn.disabled = false; goBtn.textContent = IDLE; };
    const show = (on) => {
      mask.hidden = !on;
      if (on) {
        say(""); reset();
        // 打开就把光标放进昵称框，别让人到处找
        setTimeout(() => { if (!mask.hidden) nameEl.focus(); }, 60);
      }
    };
    window.__vwConsent = show;   // 台账页「加入测试」也调它

    const join = async () => {
      if (goBtn.disabled) return;
      const name = nameEl.value.trim();
      if (!name) { say("先填一个昵称，方便在名单里认出你"); nameEl.focus(); return; }
      goBtn.disabled = true;
      goBtn.textContent = "加入中…";
      say("正在连接云端名单…", "busy");
      try {
        const d = await fetch(API + "/api/team/register", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({ name }),   // 邀请码由后端从配置自动带
        }).then(r => r.json());
        if (!d.ok) { say(d.msg || "加入失败，本地功能不受影响"); reset(); return; }
        nameEl.value = "";
        show(false);
        pushMsg("agent", "已加入测试反馈，显示昵称：" + (d.name || name));
        if (typeof loadUsers === "function") loadUsers();
        if (window.__vwRailTeamRefresh) window.__vwRailTeamRefresh();
      } catch (e) {
        say("云端不可达，稍后再试；本地功能不受影响");
        reset();
      }
    };

    goBtn.addEventListener("click", join);
    // 回车直接提交，别让人去够按钮
    nameEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); join(); }
    });
    if (closeBtn) closeBtn.addEventListener("click", () => show(false));
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !mask.hidden) show(false);
    });

    localBtn.addEventListener("click", async () => {
      try {
        await fetch(API + "/api/team/consent", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({ state: "local" }),
        });
      } catch (e) {}
      show(false);
      if (window.__vwRailTeamRefresh) window.__vwRailTeamRefresh();
    });

    mask.addEventListener("click", (e) => { if (e.target === mask) show(false); });

    // 启动检查：云端启用且没问过 → 弹窗。延迟 1.2s 让首页先出现，别挡第一屏。
    setTimeout(async () => {
      try {
        const d = await fetch(API + "/api/team/consent", {cache:"no-store"}).then(r => r.json());
        if (d && d.needs_prompt) show(true);
      } catch (e) { /* 云端不可达不弹窗、不打扰 */ }
    }, 1200);
  })();

  /* 左栏「团队台账」上方那个按钮：和旁边几个入口同一套 rail-item 样式，
     只是点了不跳页——未加入时点开昵称弹窗，在测时点它退出。
     状态从 /api/team/consent 读（只读本机，不联网）。 */
  (function bindRailTeam(){
    const btn = $("railTeamBtn");
    if (!btn) return;
    const label = btn.querySelector("span");
    let state = { enabled: false, consent: "", name: "" };

    const paint = () => {
      if (!state.enabled) { btn.hidden = true; return; }   // 没配云端 = 纯本地，不显示
      btn.hidden = false;
      const joined = state.consent === "joined";
      if (label) label.textContent = joined ? "退出测试" : "加入测试";
      btn.title = joined
        ? "退出测试反馈" + (state.name ? "（当前身份：" + state.name + "）" : "")
          + "：停止上报，名单上标记为已退出"
        : "加入测试反馈：只上报昵称/版本/报告数，不上传任何内容";
    };

    const refresh = async () => {
      try {
        const d = await fetch(API + "/api/team/consent", {cache: "no-store"}).then(r => r.json());
        if (!d || !d.ok) return;
        state = { enabled: !!d.enabled, consent: d.consent || "", name: d.name || "" };
        paint();
      } catch (e) { /* 后端没起来就不显示这个按钮 */ }
    };
    window.__vwRailTeamRefresh = refresh;   // 弹窗里加入成功后回调它

    btn.addEventListener("click", async () => {
      if (state.consent !== "joined") {
        if (typeof window.__vwConsent === "function") window.__vwConsent(true);
        return;
      }
      const ok = typeof askConfirm === "function"
        ? await askConfirm("退出后停止上报，管理员名单上会把你标记为已退出。本机报告与数据不受影响。",
                           {title: "退出测试反馈？", yes: "退出测试", no: "继续参与"})
        : window.confirm("退出测试反馈？");
      if (!ok) return;
      btn.disabled = true;
      try {
        await fetch(API + "/api/team/consent", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({ state: "left" }),
        }).then(r => r.json());
        pushMsg("agent", "已退出测试反馈，名单上会标记为已退出。");
      } catch (e) {
        pushMsg("agent", "退出失败：云端不可达，稍后再试；本机功能不受影响。");
      }
      btn.disabled = false;
      refresh();
    });

    refresh();
  })();

  // 启动时不再自动跑 /api/auto-discover。它会扫描项目目录和「下载」文件夹，
  // 把以前导出的 CSV 自动导入并点亮「开始检测」——等于用旧数据代替了本次采集。
  // 后端接口保留（手动导入仍可用），但绝不在用户没操作时替他做决定。
  // 要导入文件：把文件拖到对话区，或走左栏的数据源入口。

  /* 开机自检：这台机器上采集该怎么走？
     三种情况，说的话完全不同，不能一句「采不了」糊过去：
       · 有 Chromium 浏览器 → 什么都不用说；
       · 只有 IE，但 IE 里已登录 B站 → 可以直接采，只是提一句「点开始检测就行」；
       · 只有 IE，还没登录 → 把「在 IE 里登录一次」摆到最显眼的位置。 */
  (function bootEnvCheck() {
    if (!ONLINE) return;
    let once = false;
    try { once = sessionStorage.getItem("vp_env_checked") === "1"; } catch (e) {}
    if (once) return;
    setTimeout(async () => {
      try {
        const r = await httpJSON("GET", withSid(API + "/api/env-check"), null, 8000);
        const d = (r && r.data) || {};
        if (!d.ok) return;
        try { sessionStorage.setItem("vp_env_checked", "1"); } catch (e) {}
        if (d.has_data) return;                       // 已经有数据了，不必打扰

        if (d.has_chromium) return;                   // 有能驱动的浏览器：走老路，不打扰

        const hasBili = !!d.ie_login, hasDy = !!d.douyin_login;
        if (hasBili || hasDy) {
          // 只有 IE，但登录态已经在了 —— 这是能采的，别吓唬用户
          ieLoginReady = hasBili;
          const who = [hasBili ? "B站" : "", hasDy ? "抖音" : ""].filter(Boolean).join(" / ");
          pushMsg("agent",
            "这台机器上没有 Edge / Chrome，不过没关系：**我在 IE 里读到了你的 " + who +
            " 登录态**，可以直接采真实观看记录，不需要装任何东西。\n直接点「开始检测」就行。");
          return;
        }

        if (!d.demo_available) return;
        pushMsg("agent",
          "这台机器上只有 IE。**这不影响采集**——采集不需要浏览器自动化，" +
          "只要你在 IE 里登录过一次 B站 或抖音，我就能读到登录态去取观看记录。\n" +
          "点下面的「在 IE 里登录 B站」，登录完回来说一声就行。\n" +
          "不想登录也可以：点「用内置示例数据继续」先把整条流程跑通，" +
          "或者「导入我的记录文件」换成你自己的数据。");
        pushDataCard(d.browser_reason);
      } catch (e) { /* 后端没起来：留给点「开始检测」时的报错，这里不添噪音 */ }
    }, 1200);
  })();

})();