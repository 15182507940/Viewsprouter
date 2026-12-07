function _typeof(o) { "@babel/helpers - typeof"; return _typeof = "function" == typeof Symbol && "symbol" == typeof Symbol.iterator ? function (o) { return typeof o; } : function (o) { return o && "function" == typeof Symbol && o.constructor === Symbol && o !== Symbol.prototype ? "symbol" : typeof o; }, _typeof(o); }
function _regeneratorValues(e) { if (null != e) { var t = e["function" == typeof Symbol && Symbol.iterator || "@@iterator"], r = 0; if (t) return t.call(e); if ("function" == typeof e.next) return e; if (!isNaN(e.length)) return { next: function next() { return e && r >= e.length && (e = void 0), { value: e && e[r++], done: !e }; } }; } throw new TypeError(_typeof(e) + " is not iterable"); }
function _createForOfIteratorHelper(e, t) { var _n = "undefined" != typeof Symbol && e[Symbol.iterator] || e["@@iterator"]; if (!_n) { if (Array.isArray(e) || (_n = _unsupportedIterableToArray(e)) || t && e && "number" == typeof e.length) { _n && (e = _n); var o = 0, F = function F() {}; return { s: F, n: function n() { return o >= e.length ? { done: !0 } : { done: !1, value: e[o++] }; }, e: function e(r) { throw r; }, f: F }; } throw new TypeError("Invalid attempt to iterate non-iterable instance.\nIn order to be iterable, non-array objects must have a [Symbol.iterator]() method."); } var a, u, i = !0; return { s: function s() { _n = _n.call(e); }, n: function n() { i = !0; var r = _n.next(); return r.done ? { done: !0 } : { value: r.value, done: i = !1 }; }, e: function e(r) { a = !0, u = r; }, f: function f() { try { i || null == _n.return || _n.return(); } finally { if (a) throw u; } } }; }
function _slicedToArray(e, i) { return _iterableToArrayLimit(e, i) || _unsupportedIterableToArray(e, i) || _nonIterableRest(); }
function _nonIterableRest() { throw new TypeError("Invalid attempt to destructure non-iterable instance.\nIn order to be iterable, non-array objects must have a [Symbol.iterator]() method."); }
function _iterableToArrayLimit(r, t) { var e = null == r ? null : "undefined" != typeof Symbol && r[Symbol.iterator] || r["@@iterator"]; if (Array.isArray(r) && (null == e || e === ("undefined" != typeof Symbol && [][Symbol.iterator]) || e === []["@@iterator"])) return r; if (null != e) { var l, n, i, a, u = [], o = !0, f = !1; try { if (i = (e = e.call(r)).next, 0 === t) { if (Object(e) !== e) return; o = !1; } else for (; !(o = (l = i.call(e)).done) && (u.push(l.value), u.length !== t); o = !0); } catch (r) { f = !0, n = r; } finally { try { if (!o && null != e.return && (a = e.return(), Object(a) !== a)) return; } finally { if (f) throw n; } } return u; } }
function _toConsumableArray(t) { var m = _iterableToArray(t); return m === t ? _arrayLikeToArray(t) : m || _unsupportedIterableToArray(t) || _nonIterableSpread(); }
function _nonIterableSpread() { throw new TypeError("Invalid attempt to spread non-iterable instance.\nIn order to be iterable, non-array objects must have a [Symbol.iterator]() method."); }
function _unsupportedIterableToArray(t, e) { if (t) { if ("string" == typeof t) return _arrayLikeToArray(t, e); var o = {}.toString.call(t).slice(8, -1); return "Object" === o && t.constructor && (o = t.constructor.name), "Map" === o || "Set" === o ? Array.from(t) : "Arguments" === o || /^(?:Ui|I)nt(?:8|16|32)(?:Clamped)?Array$/.test(o) ? _arrayLikeToArray(t, e) : void 0; } }
function _iterableToArray(r) { var e = "undefined" != typeof Symbol && r[Symbol.iterator] || r["@@iterator"]; if (Array.isArray(r) && (null == e || e === ("undefined" != typeof Symbol && [][Symbol.iterator]) || e === []["@@iterator"])) return r; if (null != e) { for (var t, o = [], a = e.call(r); !(t = a.next()).done;) o.push(t.value); return o; } }
function _arrayLikeToArray(r, a) { (null == a || a > r.length) && (a = r.length); for (var e = 0, n = Array(a); e < a; e++) n[e] = r[e]; return n; }
function _regenerator() { /*! regenerator-runtime -- Copyright (c) 2014-present, Facebook, Inc. -- license (MIT): https://github.com/babel/babel/blob/main/packages/babel-helpers/LICENSE */ var r, e, o = "function" == typeof Symbol ? Symbol : {}, n = o.iterator || "@@iterator", a = o.toStringTag || "@@toStringTag"; function i(o, n, a, i) { var u = n && n.prototype instanceof Generator ? n : Generator, f = Object.create(u.prototype); return _regeneratorDefine2(f, "_invoke", function (t, o, n) { var a, i, u, f = 0, p = n || [], y = !1, G = { p: 0, n: 0, v: r, a: l, f: l.bind(r, 4), d: function d(t, e) { return a = t, i = 0, u = r, G.n = e, c; } }; function l(t, o) { for (i = t, u = o, e = 0; !y && f && !n && e < p.length; e++) { var n, a = p[e], l = G.p, F = a[2]; t > 3 ? (n = F === o) && (u = a[(i = a[4]) ? 5 : (i = 3, 3)], a[4] = a[5] = r) : a[0] <= l && ((n = t < 2 && l < a[1]) ? (i = 0, G.v = o, G.n = a[1]) : l < F && (n = t < 3 || a[0] > o || o > F) && (a[4] = t, a[5] = o, G.n = F, i = 0)); } if (n || t > 1) return c; throw y = !0, o; } return function (n, p, F) { if (f > 1) throw TypeError("Generator is already running"); for (y && 1 === p && l(p, F), i = p, u = F; (e = i < 2 ? r : u) || !y;) { a || (i ? (i > 1 && (G.n = i < 3 ? -1 : u), l(i, u)) : G.v = u); try { if (f = 2, a) { if (i || (n = "next"), e = a[n]) { if (!(e = e.call(a, u))) throw TypeError("iterator result is not an object"); if (!e.done) return e; u = e.value, i < 2 && (i = 0); } else 1 === i && (e = a.return) && e.call(a), i < 2 && (u = TypeError("The iterator does not provide a '" + n + "' method"), i = 1); a = r; } else if ((e = (y = G.n < 0) ? u : t.call(o, G)) !== c) break; } catch (t) { a = r, i = 1, u = t; } finally { f = 1; } } return { value: e, done: y }; }; }(o, a, i), !0), f; } var c = {}; function Generator() {} function GeneratorFunction() {} function GeneratorFunctionPrototype() {} e = Object.getPrototypeOf; var u = [][n] ? e(e([][n]())) : (_regeneratorDefine2(e = {}, n, function () { return this; }), e), f = GeneratorFunctionPrototype.prototype = Generator.prototype = Object.create(u); function p(r) { return Object.setPrototypeOf ? Object.setPrototypeOf(r, GeneratorFunctionPrototype) : (r.__proto__ = GeneratorFunctionPrototype, _regeneratorDefine2(r, a, "GeneratorFunction")), r.prototype = Object.create(f), r; } return GeneratorFunction.prototype = GeneratorFunctionPrototype, _regeneratorDefine2(f, "constructor", GeneratorFunctionPrototype), _regeneratorDefine2(GeneratorFunctionPrototype, "constructor", GeneratorFunction), GeneratorFunction.displayName = "GeneratorFunction", _regeneratorDefine2(GeneratorFunctionPrototype, a, "GeneratorFunction"), _regeneratorDefine2(f), _regeneratorDefine2(f, a, "Generator"), _regeneratorDefine2(f, n, function () { return this; }), _regeneratorDefine2(f, "toString", function () { return "[object Generator]"; }), (_regenerator = function _regenerator() { return { w: i, m: p }; })(); }
function _regeneratorDefine2(e, r, n, t) { var i = Object.defineProperty; try { i({}, "", {}); } catch (e) { i = 0; } _regeneratorDefine2 = function _regeneratorDefine(e, r, n, t) { function o(r, n) { _regeneratorDefine2(e, r, function (e) { return this._invoke(r, n, e); }); } r ? i ? i(e, r, { value: n, enumerable: !t, configurable: !t, writable: !t }) : e[r] = n : (o("next", 0), o("throw", 1), o("return", 2)); }, _regeneratorDefine2(e, r, n, t); }
function asyncGeneratorStep(n, t, e, r, o, a, c) { try { var i = n[a](c), u = i.value; } catch (n) { return void e(n); } i.done ? t(u) : Promise.resolve(u).then(r, o); }
function _asyncToGenerator(n) { return function () { var t = this, e = arguments; return new Promise(function (r, o) { var a = n.apply(t, e); function _next(n) { asyncGeneratorStep(a, r, o, _next, _throw, "next", n); } function _throw(n) { asyncGeneratorStep(a, r, o, _next, _throw, "throw", n); } _next(void 0); }); }; }
/* Viewsprouter 信息茧房检测 Agent 前端
 * 有后端时用 SSE 接真实主循环；纯前端打开时降级 MOCK。
 */
(function () {
  "use strict";

  var ONLINE = location.protocol.startsWith("http");
  var API = "";
  var $ = function $(id) {
    return document.getElementById(id);
  };
  var sleep = function sleep(ms) {
    return new Promise(function (r) {
      return setTimeout(r, ms);
    });
  };

  /* ================= IE11 上保命的请求函数 =================
     为什么单独写一个：IE11 没有 fetch，全靠补丁层的 whatwg-fetch。
     补丁这一步一旦没加载成功（打包顺序、缓存、任何一处早期脚本报错），
     fetch 就是 undefined —— 请求根本发不出去，界面只会停在「0%」，
     而且报错被 async 吞掉，看上去像程序死了。这里用 IE 原生就有的
     XMLHttpRequest 直接发，不依赖任何 polyfill：只要页面能打开就发得出去。
     统一返回 { ok, status, data }，调用方不用再碰 Promise 细节。 */
  function httpJSON(method, url, body, timeoutMs) {
    return new Promise(function (resolve, reject) {
      var xhr;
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
        xhr.timeout = timeoutMs || 45000; // IE11 支持 xhr.timeout
      } catch (e) {/* 老 IE 不支持也不致命，下面的 onerror 还会兜 */}
      var done = function done() {
        if (xhr.readyState !== 4) return;
        var data = null;
        try {
          data = xhr.responseText ? JSON.parse(xhr.responseText) : null;
        } catch (e) {
          data = null;
        }
        // 4xx/5xx 也 resolve：调用方需要读后端写的 message，而不是只看到「网络错误」
        resolve({
          ok: xhr.status >= 200 && xhr.status < 300,
          status: xhr.status,
          data: data
        });
      };
      xhr.onreadystatechange = done;
      xhr.onerror = function () {
        return reject(new Error("网络请求失败（后端没起来或端口被占）"));
      };
      xhr.ontimeout = function () {
        return reject(new Error("请求超时"));
      };
      try {
        xhr.send(body === undefined || body === null ? null : JSON.stringify(body));
      } catch (e) {
        reject(e);
      }
    });
  }
  window.__vpHttpJSON = httpJSON; // 出错横幅/手动排查时可以用

  /* ================= 多服务商选择 =================
     底层是 OpenAI 兼容协议，DeepSeek / 北邮校内网关 / 任意自定义地址都能接。
     预设与后端 app.py 的 LLM_PROVIDERS 一致；启动后异步拉 /api/llm-providers
     覆盖，避免以后加服务商要改两处。 */
  var PROVIDER_PRESETS = {
    // models 里必须是 /chat/completions 认的模型 ID（网关按 ID 鉴权）。
    // 北邮网关键的是 deepseek-v4-flash，界面显示友好名、提交仍用 ID。
    deepseek: {
      label: "DeepSeek 官方",
      models: ["deepseek-chat", "deepseek-reasoner"],
      model_labels: {}
    },
    bupt: {
      label: "北邮 AI 网关（校内）",
      models: ["deepseek-v4-flash"],
      model_labels: {
        "deepseek-v4-flash": "DeepSeek V4 Flash（推荐）"
      }
    },
    custom: {
      label: "自定义（OpenAI 兼容）",
      models: [],
      model_labels: {}
    }
  };
  var providerPresets = PROVIDER_PRESETS;
  fetch(API + "/api/llm-providers", {
    cache: "no-store"
  }).then(function (r) {
    return r.json();
  }).then(function (d) {
    if (!d || !d.ok || !Array.isArray(d.providers)) return;
    var map = {};
    d.providers.forEach(function (p) {
      map[p.id] = {
        label: p.label,
        models: p.models || [],
        base: p.base,
        model_labels: p.model_labels || {}
      };
    });
    if (d.custom_label) map.custom = {
      label: d.custom_label,
      models: [],
      model_labels: {}
    };
    providerPresets = map;
    document.querySelectorAll(".provider-select").forEach(function (sel) {
      return paintModels(sel);
    });
  }).catch(function () {});
  function paintModels(selectEl) {
    if (!selectEl) return;
    var pid = selectEl.value;
    var box = selectEl.closest(".provider-box") || selectEl.parentElement;
    var modelSel = box && box.querySelector(".model-select");
    var customWrap = box && box.querySelector(".custom-fields");
    if (customWrap) customWrap.hidden = pid !== "custom";
    if (!modelSel) return;
    var preset = providerPresets[pid] || {};
    var list = preset.models || [];
    var labels = preset.model_labels || {};
    modelSel.innerHTML = "";
    if (list.length) {
      list.forEach(function (m) {
        var o = document.createElement("option");
        o.value = m;
        o.textContent = labels[m] || m; // 显示友好名，提交用真实 ID
        modelSel.appendChild(o);
      });
      modelSel.hidden = false;
      if (customWrap) {
        var mi = customWrap.querySelector(".custom-model");
        if (mi) mi.hidden = true;
      }
    } else {
      modelSel.hidden = true;
      if (customWrap) {
        var _mi = customWrap.querySelector(".custom-model");
        if (_mi) _mi.hidden = false;
      }
    }
  }
  function collectProvider(prefix) {
    var psel = $(prefix + "ProviderSelect");
    var pid = psel ? psel.value : "deepseek";
    var box = psel ? psel.closest(".provider-box") || psel.parentElement : null;
    var modelSel = box && box.querySelector(".model-select");
    var customWrap = box && box.querySelector(".custom-fields");
    var model = modelSel && !modelSel.hidden ? modelSel.value : "";
    var base = "";
    if (pid === "custom" && customWrap) {
      var bu = customWrap.querySelector(".custom-base");
      var cm = customWrap.querySelector(".custom-model");
      base = bu ? bu.value.trim() : "";
      model = cm ? cm.value.trim() : "";
    }
    return {
      provider: pid,
      base_url: base,
      model: model
    };
  }
  document.querySelectorAll(".provider-select").forEach(function (sel) {
    sel.addEventListener("change", function () {
      return paintModels(sel);
    });
    paintModels(sel);
  });

  /* 「📂 钥匙」可见反馈。
     os.startfile 打开的 Explorer 常被浏览器盖住（后台 pythonw 不抢焦点），
     而原实现成功时零提示、失败只写 btn.title（要悬停才看得见），
     用户点完毫无变化就会以为「按钮打不开」。这里无论成败都给一条带路径的浮层。 */
  function showKeyToast(ok, path, msg) {
    var old = document.getElementById("keyToast");
    if (old) old.remove();
    var fallback = "%APPDATA%\\Viewsprouter";
    var box = document.createElement("div");
    box.id = "keyToast";
    box.className = "key-toast" + (ok ? "" : " err");
    var head = document.createElement("div");
    head.className = "key-toast-h";
    var title = document.createElement("span");
    title.textContent = ok ? "已在本机打开钥匙目录" : "没能自动打开";
    var close = document.createElement("button");
    close.type = "button";
    close.className = "key-toast-x";
    close.setAttribute("aria-label", "关闭");
    close.textContent = "×";
    close.onclick = function () {
      return box.remove();
    };
    head.appendChild(title);
    head.appendChild(close);
    var tip = document.createElement("div");
    tip.className = "key-toast-p";
    tip.textContent = ok ? "窗口可能被浏览器挡住了，看一眼任务栏的资源管理器图标；也可以按 Win + R 粘贴下面路径回车。" : (msg || "连不上后端") + " 可以按 Win + R 粘贴下面路径回车手动打开。";
    var row = document.createElement("div");
    row.className = "key-toast-row";
    var inp = document.createElement("input");
    inp.className = "key-toast-path";
    inp.readOnly = true;
    inp.value = path || fallback;
    var cp = document.createElement("button");
    cp.type = "button";
    cp.className = "key-toast-cp";
    cp.textContent = "复制路径";
    cp.onclick = function () {
      inp.select();
      try {
        document.execCommand("copy");
      } catch (e) {/* 旧接口失败走 clipboard */}
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(inp.value).catch(function () {});
      }
      cp.textContent = "已复制";
      setTimeout(function () {
        cp.textContent = "复制路径";
      }, 1600);
    };
    row.appendChild(inp);
    row.appendChild(cp);
    box.appendChild(head);
    box.appendChild(tip);
    box.appendChild(row);
    document.body.appendChild(box);
    setTimeout(function () {
      if (box.parentNode) box.remove();
    }, 12000);
  }

  /* ================= 钥匙管理面板 =================
     点左栏「API 钥匙」打开软件内的页面：看当前钥匙（脱敏）、换钥匙、重新检测。
     不再把用户丢进资源管理器；那个降级成面板里的一个次要按钮。
     后端 /api/key-info 只回脱敏串与路径，页面永远拿不到完整 key。 */
  var keyPanel = function () {
    var panel = $("keyPanel");
    var noop = {
      open: function open() {},
      close: function close() {},
      refresh: function refresh() {}
    };
    if (!panel) return noop;
    var state = $("keyState"),
      stateTitle = $("keyStateTitle"),
      stateSub = $("keyStateSub");
    var masked = $("keyMasked"),
      source = $("keySource"),
      pathEl = $("keyPath");
    var providerEl = $("keyProvider"),
      modelEl = $("keyModel");
    var input = $("keyNewInput"),
      saveBtn = $("keySaveBtn"),
      saveMsg = $("keySaveMsg");
    var toggleBtn = $("keyToggleShow");
    var currentPath = "";
    function setMsg(text, ok) {
      saveMsg.textContent = text || "";
      saveMsg.className = "key-msg" + (ok ? " ok" : "");
    }
    function refresh() {
      return _refresh.apply(this, arguments);
    }
    function _refresh() {
      _refresh = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee4() {
        var r, d, curSel, cbox, ms, ready, r2, d2, _ready, _t4, _t5;
        return _regenerator().w(function (_context4) {
          while (1) switch (_context4.p = _context4.n) {
            case 0:
              _context4.p = 0;
              _context4.n = 1;
              return fetch(API + "/api/key-info", {
                cache: "no-store"
              });
            case 1:
              r = _context4.v;
              _context4.n = 2;
              return r.json();
            case 2:
              d = _context4.v;
              if (!(!d || !d.ok)) {
                _context4.n = 3;
                break;
              }
              throw new Error("bad response");
            case 3:
              currentPath = d.key_path || d.key_path_hint || "";
              masked.textContent = d.masked || "未配置";
              source.textContent = d.source || "—";
              pathEl.textContent = currentPath || "—";
              if (providerEl) providerEl.textContent = d.provider_label || "—";
              if (modelEl) modelEl.textContent = d.model || "—";
              // 让下拉反映当前生效的服务商/模型（只显示，不覆盖用户正在输入的新 key）
              curSel = $("keyProviderSelect");
              if (curSel && d.provider) {
                curSel.value = d.provider;
                paintModels(curSel);
                cbox = curSel.closest(".provider-box") || curSel.parentElement;
                ms = cbox && cbox.querySelector(".model-select");
                if (ms && d.model && _toConsumableArray(ms.options).some(function (o) {
                  return o.value === d.model;
                })) ms.value = d.model;
              }
              ready = !!d.ai_ready;
              state.classList.toggle("is-off", !ready);
              stateTitle.textContent = d.mock ? "本地演示模式（无需钥匙）" : ready ? "已接入，功能可用" : "还没有钥匙，功能已锁定";
              stateSub.textContent = ready ? "钥匙只保存在这台电脑，页面上不会显示完整内容" : "在下面选服务商、粘贴 API key 即可激活";
              _context4.n = 9;
              break;
            case 4:
              _context4.p = 4;
              _t4 = _context4.v;
              _context4.p = 5;
              _context4.n = 6;
              return fetch(API + "/api/ai-status", {
                cache: "no-store"
              });
            case 6:
              r2 = _context4.v;
              _context4.n = 7;
              return r2.json();
            case 7:
              d2 = _context4.v;
              _ready = !!(d2 && d2.ai_ready);
              state.classList.toggle("is-off", !_ready);
              stateTitle.textContent = _ready ? "已接入，功能可用" : "还没有钥匙，功能已锁定";
              stateSub.textContent = "重启一次软件后，这里会显示脱敏钥匙与存放路径";
              masked.textContent = "重启后可见";
              source.textContent = "本机钥匙文件";
              pathEl.textContent = d2 && d2.key_path_hint || "%APPDATA%\\Viewsprouter\\key.env";
              currentPath = pathEl.textContent;
              _context4.n = 9;
              break;
            case 8:
              _context4.p = 8;
              _t5 = _context4.v;
              state.classList.add("is-off");
              stateTitle.textContent = "连不上本机服务";
              stateSub.textContent = "请确认软件是由 启动.vbs / 启动.bat 打开的";
              masked.textContent = "—";
              source.textContent = "—";
              pathEl.textContent = "%APPDATA%\\Viewsprouter\\key.env";
              currentPath = pathEl.textContent;
            case 9:
              return _context4.a(2);
          }
        }, _callee4, null, [[5, 8], [0, 4]]);
      }));
      return _refresh.apply(this, arguments);
    }
    function open() {
      panel.hidden = false;
      setMsg("");
      input.value = "";
      input.type = "password";
      toggleBtn.textContent = "显示";
      refresh();
    }
    function close() {
      panel.hidden = true;
    }
    panel.addEventListener("click", function (e) {
      if (e.target && e.target.hasAttribute && e.target.hasAttribute("data-key-close")) close();
    });
    document.addEventListener("keydown", function (e) {
      if (!panel.hidden && e.key === "Escape") {
        e.preventDefault();
        close();
      }
    });
    $("keyRefreshBtn").addEventListener("click", refresh);
    toggleBtn.addEventListener("click", function () {
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      toggleBtn.textContent = show ? "隐藏" : "显示";
    });
    function save() {
      return _save.apply(this, arguments);
    }
    function _save() {
      _save = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee5() {
        var key, r, d, _t6;
        return _regenerator().w(function (_context5) {
          while (1) switch (_context5.p = _context5.n) {
            case 0:
              key = input.value.trim();
              if (key) {
                _context5.n = 1;
                break;
              }
              setMsg("请先粘贴新的 API key");
              input.focus();
              return _context5.a(2);
            case 1:
              saveBtn.disabled = true;
              setMsg("正在向所选服务商验证…（几秒钟）");
              _context5.p = 2;
              _context5.n = 3;
              return fetch(API + "/api/activate-key", {
                method: "POST",
                headers: {
                  "Content-Type": "application/json"
                },
                body: JSON.stringify(Object.assign({
                  key: key
                }, collectProvider("key")))
              });
            case 3:
              r = _context5.v;
              _context5.n = 4;
              return r.json().catch(function () {
                return null;
              });
            case 4:
              d = _context5.v;
              if (!(r.ok && d && d.ok && d.ai_ready)) {
                _context5.n = 6;
                break;
              }
              setMsg("验证通过，已保存并生效", true);
              input.value = "";
              _context5.n = 5;
              return refresh();
            case 5:
              // 原本是锁死页时，刷新整页让启动检查重新判定并解锁
              if ($("aiLockOverlay")) setTimeout(function () {
                return location.reload();
              }, 900);
              _context5.n = 7;
              break;
            case 6:
              setMsg(d && d.message || "验证未通过，原有钥匙未改动");
            case 7:
              _context5.n = 9;
              break;
            case 8:
              _context5.p = 8;
              _t6 = _context5.v;
              setMsg("连不上本机服务，请确认软件正常启动");
            case 9:
              _context5.p = 9;
              saveBtn.disabled = false;
              return _context5.f(9);
            case 10:
              return _context5.a(2);
          }
        }, _callee5, null, [[2, 8, 9, 10]]);
      }));
      return _save.apply(this, arguments);
    }
    saveBtn.addEventListener("click", save);
    input.addEventListener("keydown", function (e) {
      if (e.key === "Enter") {
        e.preventDefault();
        e.stopPropagation();
        save();
      }
    });
    $("keyReloadBtn").addEventListener("click", /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee() {
      var r, d, _t;
      return _regenerator().w(function (_context) {
        while (1) switch (_context.p = _context.n) {
          case 0:
            setMsg("正在重新检测本机钥匙文件…");
            _context.p = 1;
            _context.n = 2;
            return fetch(API + "/api/reload-key", {
              method: "POST"
            });
          case 2:
            r = _context.v;
            _context.n = 3;
            return r.json().catch(function () {
              return null;
            });
          case 3:
            d = _context.v;
            setMsg(d && d.message || "检测完成", !!(d && d.ai_ready));
            _context.n = 4;
            return refresh();
          case 4:
            if (d && d.ai_ready && $("aiLockOverlay")) setTimeout(function () {
              return location.reload();
            }, 900);
            _context.n = 6;
            break;
          case 5:
            _context.p = 5;
            _t = _context.v;
            setMsg("连不上本机服务");
          case 6:
            return _context.a(2);
        }
      }, _callee, null, [[1, 5]]);
    })));
    $("keyOpenFolderBtn").addEventListener("click", /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee2() {
      var fallback, r, d, _t2;
      return _regenerator().w(function (_context2) {
        while (1) switch (_context2.p = _context2.n) {
          case 0:
            fallback = "%APPDATA%\\Viewsprouter";
            _context2.p = 1;
            _context2.n = 2;
            return fetch(API + "/api/open-key-folder", {
              method: "POST"
            });
          case 2:
            r = _context2.v;
            _context2.n = 3;
            return r.json().catch(function () {
              return null;
            });
          case 3:
            d = _context2.v;
            showKeyToast(!!(d && d.ok), d && d.path || currentPath || fallback, d && d.message || "");
            _context2.n = 5;
            break;
          case 4:
            _context2.p = 4;
            _t2 = _context2.v;
            showKeyToast(false, currentPath || fallback, "连不上后端");
          case 5:
            return _context2.a(2);
        }
      }, _callee2, null, [[1, 4]]);
    })));
    $("keyCopyPathBtn").addEventListener("click", function (e) {
      var text = currentPath || pathEl.textContent;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).catch(function () {});
      }
      var b = e.currentTarget,
        old = b.textContent;
      b.textContent = "已复制";
      setTimeout(function () {
        b.textContent = old;
      }, 1600);
    });
    $("keyClearBtn").addEventListener("click", /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee3() {
      var r, d, _t3;
      return _regenerator().w(function (_context3) {
        while (1) switch (_context3.p = _context3.n) {
          case 0:
            if (window.confirm("确定移除这台电脑上的 API 钥匙吗？移除后会回到启动检查页，需要重新填钥匙。")) {
              _context3.n = 1;
              break;
            }
            return _context3.a(2);
          case 1:
            _context3.p = 1;
            _context3.n = 2;
            return fetch(API + "/api/clear-key", {
              method: "POST"
            });
          case 2:
            r = _context3.v;
            _context3.n = 3;
            return r.json().catch(function () {
              return null;
            });
          case 3:
            d = _context3.v;
            if (!(!r.ok || !d || !d.ok)) {
              _context3.n = 4;
              break;
            }
            setMsg(d && d.message || "移除失败：后端未更新，请重启软件后重试");
            return _context3.a(2);
          case 4:
            setMsg(d.message || "已移除", true);
            _context3.n = 5;
            return refresh();
          case 5:
            setTimeout(function () {
              return location.reload();
            }, 900);
            _context3.n = 7;
            break;
          case 6:
            _context3.p = 6;
            _t3 = _context3.v;
            setMsg("连不上本机服务");
          case 7:
            return _context3.a(2);
        }
      }, _callee3, null, [[1, 6]]);
    })));

    // 投屏 / 直达：地址后加 #key 即可直接打开面板
    if (location.hash === "#key") open();
    window.addEventListener("hashchange", function () {
      if (location.hash === "#key") open();
    });
    return {
      open: open,
      close: close,
      refresh: refresh
    };
  }();

  /* ================= Skill 插件库面板 =================
     左栏「能力 → Skill 插件库」进入。清单来自 /api/skills：
     分类筛选 / 搜索 / 开关 / 重新扫描 / 试一下 / 插件目录。
     开关写用户目录状态文件，下次对话生效——面板上明确说明，不骗用户「立即」。 */
  var skillPanel = function () {
    var panel = $("skillPanel");
    var noop = {
      open: function open() {},
      close: function close() {},
      isOpen: function isOpen() {
        return false;
      }
    };
    if (!panel) return noop;
    var grid = $("skGrid"),
      empty = $("skEmpty"),
      countEl = $("skCount");
    var search = $("skSearch"),
      dirEl = $("skPluginDir");
    var items = [],
      cat = "全部",
      kw = "";
    var CAT_ICON = {
      "数据": "数",
      "分析": "析",
      "生成": "成",
      "交互": "互",
      "其他": "技"
    };
    var CAT_COLOR = {
      "数据": ["#e6f1fb", "#185fa5"],
      "分析": ["#eeedfe", "#534ab7"],
      "生成": ["#e1f5ee", "#0f6e56"],
      "交互": ["#faeeda", "#854f0b"],
      "其他": ["#f1efE8", "#5f5e5a"]
    };
    function esc(s) {
      return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
        return {
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;"
        }[c];
      });
    }
    function render() {
      if (!grid) return;
      var q = kw.trim().toLowerCase();
      var show = items.filter(function (x) {
        if (cat !== "全部" && x.category !== cat) return false;
        if (!q) return true;
        return ((x.display_name || "") + " " + (x.name || "") + " " + (x.description || "")).toLowerCase().indexOf(q) >= 0;
      });
      if (empty) empty.hidden = show.length > 0;
      grid.innerHTML = show.map(function (x) {
        var col = CAT_COLOR[x.category] || CAT_COLOR["其他"];
        var tags = ['<span class="sk-chip">' + esc(x.category) + "</span>", x.core ? '<span class="sk-chip core">核心 · 锁定</span>' : "", x.external ? '<span class="sk-chip ext">外部插件</span>' : "", x.enabled ? "" : '<span class="sk-chip off">已关闭</span>'].filter(Boolean).join("");
        var canTry = x.name !== "make_report";
        return '<div class="sk-card-item' + (x.enabled ? "" : " is-off") + '">' + '<div class="sk-ci-top">' + '<span class="sk-ci-icon" style="background:' + col[0] + ';color:' + col[1] + '">' + esc(CAT_ICON[x.category] || "技") + "</span>" + '<span class="sk-ci-name" title="' + esc(x.name) + '">' + esc(x.display_name) + "</span>" + '<button type="button" class="sk-switch' + (x.enabled ? " on" : "") + '"' + (x.core ? " disabled" : "") + ' data-sk-name="' + esc(x.name) + '"' + ' data-sk-en="' + (x.enabled ? "1" : "0") + '"' + ' title="' + (x.core ? "核心技能不可关闭" : x.enabled ? "点击关闭" : "点击启用") + '">' + "<i></i></button>" + "</div>" + '<p class="sk-ci-desc">' + esc(x.description) + "</p>" + '<div class="sk-ci-tags">' + tags + (canTry ? '<button type="button" class="sk-ci-try" data-sk-try="' + esc(x.name) + '">试一下</button>' : "") + "</div>" + "</div>";
      }).join("");
      if (countEl) {
        var on = items.filter(function (x) {
          return x.enabled;
        }).length;
        countEl.textContent = "共 " + items.length + " 个技能 · 已启用 " + on + " 个";
      }
    }
    function load(_x) {
      return _load.apply(this, arguments);
    }
    function _load() {
      _load = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee7(url) {
        var r, d, _t9;
        return _regenerator().w(function (_context7) {
          while (1) switch (_context7.p = _context7.n) {
            case 0:
              _context7.p = 0;
              _context7.n = 1;
              return fetch(url, {
                cache: "no-store"
              });
            case 1:
              r = _context7.v;
              _context7.n = 2;
              return r.json();
            case 2:
              d = _context7.v;
              if (!(!d || !d.ok)) {
                _context7.n = 3;
                break;
              }
              throw new Error("bad response");
            case 3:
              items = d.items || [];
              if (dirEl) dirEl.textContent = d.plugin_dir || "—";
              render();
              _context7.n = 5;
              break;
            case 4:
              _context7.p = 4;
              _t9 = _context7.v;
              if (countEl) countEl.textContent = "读不到技能清单，请重启软件后重试";
            case 5:
              return _context7.a(2);
          }
        }, _callee7, null, [[0, 4]]);
      }));
      return _load.apply(this, arguments);
    }
    function refresh() {
      load(API + "/api/skills");
    }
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
      } catch (e) {/* 忽略 */}
    }
    function isOpen() {
      return !panel.hidden;
    }
    panel.addEventListener("click", /*#__PURE__*/function () {
      var _ref4 = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee6(e) {
        var t, sw, name, enable, r, d, hit, btn, tryBtn, _name, _hit, args, _r, _d, _t7, _t8;
        return _regenerator().w(function (_context6) {
          while (1) switch (_context6.p = _context6.n) {
            case 0:
              t = e.target;
              if (t) {
                _context6.n = 1;
                break;
              }
              return _context6.a(2);
            case 1:
              if (!(t.hasAttribute && t.hasAttribute("data-sk-close"))) {
                _context6.n = 2;
                break;
              }
              close();
              return _context6.a(2);
            case 2:
              if (!(t.classList && t.classList.contains("sk-tab"))) {
                _context6.n = 3;
                break;
              }
              cat = t.getAttribute("data-cat") || "全部";
              Array.prototype.forEach.call(panel.querySelectorAll(".sk-tab"), function (b) {
                return b.classList.toggle("on", b === t);
              });
              render();
              return _context6.a(2);
            case 3:
              // 开关
              sw = t.closest ? t.closest(".sk-switch") : null;
              if (!(sw && !sw.disabled)) {
                _context6.n = 10;
                break;
              }
              sw.disabled = true;
              name = sw.getAttribute("data-sk-name");
              enable = sw.getAttribute("data-sk-en") !== "1";
              _context6.p = 4;
              _context6.n = 5;
              return fetch(API + "/api/skills/toggle", {
                method: "POST",
                headers: {
                  "Content-Type": "application/json"
                },
                body: JSON.stringify({
                  name: name,
                  enabled: enable
                })
              });
            case 5:
              r = _context6.v;
              _context6.n = 6;
              return r.json();
            case 6:
              d = _context6.v;
              if (d.ok) {
                _context6.n = 7;
                break;
              }
              throw new Error(d.error || "操作失败");
            case 7:
              hit = items.filter(function (x) {
                return x.name === name;
              })[0];
              if (hit) hit.enabled = enable;
              render();
              _context6.n = 9;
              break;
            case 8:
              _context6.p = 8;
              _t7 = _context6.v;
              sw.disabled = false;
              if (countEl) countEl.textContent = "开关失败：" + (_t7.message || "请重试");
            case 9:
              return _context6.a(2);
            case 10:
              if (!(t.closest && t.closest("#skRescan"))) {
                _context6.n = 12;
                break;
              }
              btn = t.closest("#skRescan");
              btn.disabled = true;
              btn.textContent = "扫描中…";
              _context6.n = 11;
              return load(API + "/api/skills/rescan");
            case 11:
              btn.disabled = false;
              btn.textContent = "↻ 重新扫描";
              return _context6.a(2);
            case 12:
              // 试一下
              tryBtn = t.closest ? t.closest("[data-sk-try]") : null;
              if (!tryBtn) {
                _context6.n = 18;
                break;
              }
              _name = tryBtn.getAttribute("data-sk-try");
              _hit = items.filter(function (x) {
                return x.name === _name;
              })[0] || {};
              args = {};
              (_hit.parameters || []).forEach(function (p) {
                // 只给「今日一破」这类零/少参数技能自动填值；其余留空由工具兜底
                if (p === "mode") args[p] = "today";
              });
              tryBtn.disabled = true;
              _context6.p = 13;
              _context6.n = 14;
              return fetch(API + "/api/skills/try", {
                method: "POST",
                headers: {
                  "Content-Type": "application/json"
                },
                body: JSON.stringify({
                  name: _name,
                  args: args
                })
              });
            case 14:
              _r = _context6.v;
              _context6.n = 15;
              return _r.json();
            case 15:
              _d = _context6.v;
              if (typeof pushMsg === "function") {
                pushMsg("agent", (_d.ok ? "🧩 " : "⚠️ ") + (_d.summary || _d.error || "试跑结束"));
              }
              _context6.n = 17;
              break;
            case 16:
              _context6.p = 16;
              _t8 = _context6.v;
              if (typeof pushMsg === "function") pushMsg("agent", "⚠️ 试跑失败：" + (_t8.message || ""));
            case 17:
              tryBtn.disabled = false;
              return _context6.a(2);
            case 18:
              return _context6.a(2);
          }
        }, _callee6, null, [[13, 16], [4, 8]]);
      }));
      return function (_x2) {
        return _ref4.apply(this, arguments);
      };
    }());
    if (search) search.addEventListener("input", function () {
      kw = search.value || "";
      render();
    });
    var howBtn = $("skHow"),
      howBox = $("skHowBox");
    if (howBtn && howBox) howBtn.addEventListener("click", function () {
      howBox.open = !howBox.open;
    });
    document.addEventListener("keydown", function (e) {
      if (isOpen() && e.key === "Escape") {
        e.preventDefault();
        close();
      }
    });
    return {
      open: open,
      close: close,
      isOpen: isOpen,
      refresh: refresh
    };
  }();
  window.__vwSkillOpen = function () {
    skillPanel.open();
  };
  window.__vwSkillClose = function () {
    skillPanel.close();
  };
  window.__vwSkillIsOpen = function () {
    return skillPanel.isOpen();
  };

  /* ================= 多智能体协作面板 =================
     左栏「能力 → 多智能体协作」进入。四个角色（拆解/侦察/执行/评审）接力，
     SSE 的 role 事件驱动状态卡（待命→进行中→已完成）与交接卡列表。
     数据只存在本页内存：刷新即清空，这是过程展示，不是历史库。 */
  var agentPanel = function () {
    var panel = $("agentsPanel");
    var noop = {
      open: function open() {},
      close: function close() {},
      isOpen: function isOpen() {
        return false;
      },
      onEvent: function onEvent() {},
      reset: function reset() {}
    };
    if (!panel) return noop;
    var detail = $("agDetail"),
      countEl = $("agCount");
    var ROLES = {
      planner: {
        label: "拆解员",
        desc: "把一句话拆成可执行的步骤"
      },
      scout: {
        label: "侦察员",
        desc: "看真实指标，决定该往哪几个方向破茧"
      },
      executor: {
        label: "执行员",
        desc: "逐步调用工具，把真实结果回灌上下文"
      },
      reviewer: {
        label: "评审员",
        desc: "报告出来后按三条判据自审一次"
      }
    };
    var selected = "planner";
    var states = {
      planner: "idle",
      scout: "idle",
      executor: "idle",
      reviewer: "idle"
    };
    var handoffs = [];
    function esc(s) {
      return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
        return {
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;"
        }[c];
      });
    }
    function paintStates() {
      Object.keys(ROLES).forEach(function (r) {
        var node = panel.querySelector('[data-ag-state="' + r + '"]');
        if (!node) return;
        var st = states[r];
        node.textContent = st === "running" ? "进行中" : st === "done" ? "已完成" : "待命";
        node.className = "ag-state" + (st === "idle" ? "" : " " + st);
      });
      Array.prototype.forEach.call(panel.querySelectorAll(".ag-role"), function (b) {
        return b.classList.toggle("on", b.getAttribute("data-ag-role") === selected);
      });
    }
    function paintDetail() {
      if (!detail) return;
      var mine = handoffs.filter(function (h) {
        return h.role === selected;
      });
      if (!mine.length) {
        detail.innerHTML = '<div class="ag-empty">' + esc(ROLES[selected].desc) + '<br><span style="font-size:11px;color:#cbd5e1">这一轮还没有它的交接记录</span></div>';
        return;
      }
      detail.innerHTML = mine.map(function (h) {
        var tag = h.ok === true ? '<span class="ag-tag ok">通过</span>' : h.ok === false ? '<span class="ag-tag no">未通过</span>' : "";
        var lines = (h.lines || []).map(function (x) {
          return "<li>" + esc(x) + "</li>";
        }).join("");
        return '<div class="ag-handoff ' + esc(h.role) + '">' + '<div class="ag-hd-top"><span class="ag-hd-role">' + esc(ROLES[h.role].label) + ' 交接</span>' + (h.model ? '<span class="ag-hd-model">' + esc(h.model) + '</span>' : "") + (h.ms ? '<span class="ag-hd-time">' + h.ms + 'ms</span>' : "") + tag + '<span class="ag-hd-time">' + esc(h.time || "") + "</span></div>" + (h.note ? '<p class="ag-hd-note">' + esc(h.note) + "</p>" : "") + (lines ? '<ul class="ag-hd-list">' + lines + "</ul>" : "") + "</div>";
      }).join("");
      detail.scrollTop = detail.scrollHeight;
    }
    function paint() {
      paintStates();
      paintDetail();
    }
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
      var changed = false;
      Object.keys(states).forEach(function (r) {
        if (states[r] === "running") {
          states[r] = "done";
          changed = true;
        }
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
        ok: typeof payload.ok === "boolean" ? payload.ok : typeof payload.pass === "boolean" ? payload.pass : null,
        ms: payload.elapsed_ms || 0,
        model: payload.model || "",
        time: new Date().toLocaleTimeString("zh-CN", {
          hour: "2-digit",
          minute: "2-digit"
        })
      });
      if (countEl) {
        var models = [];
        handoffs.forEach(function (h) {
          if (h.model && models.indexOf(h.model) < 0) models.push(h.model);
        });
        countEl.textContent = "已记录 " + handoffs.length + " 次交接 · 一把 key " + (models.length ? "· " + models.length + " 个模型（" + models.join(" / ") + "）" : "· 顺序协作") + " · 评审失败自动放行";
      }
      selected = role; // 谁刚交接完，详情就切到谁——跟着流水线走
      paint();
    }
    function onEvent(d) {
      if (!d || !d.role) return;
      if (d.phase === "start") markRunning(d.role);else if (d.phase === "done") addHandoff(d.role, d);
    }
    function reset() {
      states = {
        planner: "idle",
        scout: "idle",
        executor: "idle",
        reviewer: "idle"
      };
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
    function isOpen() {
      return !panel.hidden;
    }
    panel.addEventListener("click", function (e) {
      var t = e.target;
      if (!t) return;
      if (t.closest("[data-ag-close]")) {
        close();
        return;
      }
      var rb = t.closest ? t.closest(".ag-role") : null;
      if (rb) {
        selected = rb.getAttribute("data-ag-role") || "planner";
        paint();
        return;
      }
      if (t.closest && t.closest("#agReset")) {
        reset();
        return;
      }
    });
    document.addEventListener("keydown", function (e) {
      if (isOpen() && e.key === "Escape") {
        e.preventDefault();
        close();
      }
    });
    return {
      open: open,
      close: close,
      isOpen: isOpen,
      onEvent: onEvent,
      reset: reset,
      finish: finish
    };
  }();
  window.__vwAgentsOpen = function () {
    agentPanel.open();
  };
  window.__vwAgentsClose = function () {
    agentPanel.close();
  };
  window.__vwAgentsIsOpen = function () {
    agentPanel.isOpen();
  };
  window.__vwAgentEvent = function (d) {
    agentPanel.onEvent(d);
  };
  window.__vwAgentsFinish = function () {
    agentPanel.finish();
  };
  var el = {
    chatLog: $("chatLog"),
    identityInput: $("identityInput"),
    startBtn: $("startBtn"),
    timeline: $("timeline"),
    timelineEmpty: $("timelineEmpty"),
    stepCount: $("stepCount"),
    sendBtn: $("sendBtn"),
    reportArea: $("reportArea"),
    downloadBtn: $("downloadBtn"),
    downloadWordBtn: $("downloadWordBtn"),
    expandReportBtn: $("expandReportBtn"),
    openReportBtn: $("openReportBtn"),
    reportPick: $("reportPick"),
    clearDataBtn: $("clearDataBtn"),
    statusText: $("statusText"),
    statusDot: document.querySelector(".status-dot"),
    modeBadge: $("modeBadge"),
    startHint: $("startHint"),
    intakeHint: $("intakeHint"),
    reportCol: $("reportCol"),
    quickReplies: $("quickReplies"),
    skipIntake: $("skipIntake"),
    fileInput: $("fileInput"),
    uploadBtn: $("uploadBtn"),
    fileList: $("fileList"),
    dropZone: $("dropZone"),
    cprog: $("cprog"),
    cprogTitle: $("cprogTitle"),
    cprogPct: $("cprogPct"),
    cprogFill: $("cprogFill"),
    cprogDetail: $("cprogDetail"),
    cprogCancelBtn: $("cprogCancelBtn"),
    cprogRetryBtn: $("cprogRetryBtn"),
    cprogDemoBtn: $("cprogDemoBtn"),
    keyFolderBtn: $("keyFolderBtn"),
    historyBtn: $("historyBtn"),
    historyMenu: $("historyMenu"),
    historyList: $("historyList"),
    historyCount: $("historyCount"),
    historyRefreshBtn: $("historyRefreshBtn")
  };
  var pendingFiles = [];
  if (ONLINE) {
    el.modeBadge.textContent = "已连接";
    fetch(API + "/api/task", {
      method: "OPTIONS"
    }).catch(function () {});
    // 关闭浏览器 → 后端退出（2026-11-17 重做，治「刷新就断连」）：
    // 加载即报到 + 每 4 秒心跳（都带 ts）；卸载时 sendBeacon 报 shutdown。
    // 后端只认「更新的 ts」，所以刷新时旧页面迟到的 shutdown 会被忽略 → 不再误杀服务。
    var _alivePing = function _alivePing() {
      fetch(API + "/api/alive?ts=" + Date.now(), {
        method: "POST",
        keepalive: true
      }).catch(function () {});
    };
    _alivePing();
    setInterval(_alivePing, 4000);
    // 页面从后台切回时立刻补一次心跳：浏览器会把后台标签页的 setInterval
    // 节流甚至冻结，回到前台先报一声，后端就能马上确认「页面还活着」。
    document.addEventListener("visibilitychange", function () {
      if (document.visibilityState === "visible") _alivePing();
    });
    window.addEventListener("pagehide", function () {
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
    var overlay = $("aiLockOverlay");
    var appEl = document.querySelector(".app");
    if (!overlay) return;
    var unlocked = false;

    // 解锁动作：解锁成功（启动检查通过 / 填 key 激活成功）共用这一段
    var unlockUi = function unlockUi() {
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
    var lockNow = function lockNow() {
      if (appEl) {
        appEl.setAttribute("inert", ""); // 整块界面不可聚焦、不可点击
        appEl.setAttribute("aria-hidden", "true");
        appEl.style.pointerEvents = "none";
        appEl.style.userSelect = "none";
      }
      if (el.modeBadge) el.modeBadge.textContent = "未接入 API";
      // 遮罩本身没有任何关闭入口；这里再挡掉 ESC / 回车 / 空格，避免误以为能关。
      // 例外：事件源在激活表单里（输入框/按钮）要放行，否则回车提交会被这里拦死。
      window.addEventListener("keydown", function (e) {
        if (unlocked) return;
        var t = e.target;
        // 钥匙管理面板打开时，回车提交 / Esc 关闭不能被启动检查拦掉
        var inKeyPanel = !!(t && t.closest && t.closest("#keyPanel"));
        var inForm = inKeyPanel || !!(t && (t.id === "aiKeyInput" || t.id === "aiKeySubmit" || t.id === "aiKeyOpenFolder" || t.id === "aiKeyReload"));
        if (!inForm && (e.key === "Escape" || e.key === "Enter" || e.key === " ")) {
          e.preventDefault();
          e.stopPropagation();
        }
      }, true);
    };
    lockNow();

    // 防 F12 手动删遮罩：被移走就立刻放回去（后端仍独立锁着，双保险）
    try {
      new MutationObserver(function () {
        if (!unlocked && overlay.parentNode !== document.body) {
          document.body.insertBefore(overlay, document.body.firstChild);
        }
      }).observe(document.body, {
        childList: true
      });
    } catch (e) {/* 老浏览器不支持就只靠后端拦截 */}
    if (!ONLINE) return; // file:// 直接打开也保持锁死

    /* ---- 弹窗内「↻ 我已放好，重新检测」：手放 key.env 后无重启解锁 ---- */
    var reloadBtn = $("aiKeyReload"),
      reloadMsg = $("aiKeyReloadMsg");
    if (reloadBtn) {
      reloadBtn.addEventListener("click", /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee8() {
        var r, d, _t0;
        return _regenerator().w(function (_context8) {
          while (1) switch (_context8.p = _context8.n) {
            case 0:
              reloadBtn.disabled = true;
              if (reloadMsg) {
                reloadMsg.textContent = "正在重新检测…";
                reloadMsg.style.color = "#9ca3af";
              }
              _context8.p = 1;
              _context8.n = 2;
              return fetch(API + "/api/reload-key", {
                method: "POST"
              });
            case 2:
              r = _context8.v;
              _context8.n = 3;
              return r.json().catch(function () {
                return null;
              });
            case 3:
              d = _context8.v;
              if (!(d && d.ok && d.ai_ready)) {
                _context8.n = 4;
                break;
              }
              if (reloadMsg) {
                reloadMsg.textContent = "检测到钥匙";
                reloadMsg.style.color = "#0f8f7e";
              }
              unlockUi();
              return _context8.a(2);
            case 4:
              if (reloadMsg) {
                reloadMsg.textContent = d && d.message || "没检测到有效钥匙";
                reloadMsg.style.color = "#b45309";
              }
              _context8.n = 6;
              break;
            case 5:
              _context8.p = 5;
              _t0 = _context8.v;
              if (reloadMsg) {
                reloadMsg.textContent = "连不上本机服务，请确认由 启动.bat 打开";
                reloadMsg.style.color = "#b45309";
              }
            case 6:
              reloadBtn.disabled = false; // 失败才恢复按钮；成功已整页解锁
            case 7:
              return _context8.a(2);
          }
        }, _callee8, null, [[1, 5]]);
      })));
    }

    /* ---- 弹窗内「🔑 钥匙管理」：锁死态也要能在软件里换 key ----
       旧实现在这里调了 setMsg，但那个函数定义在下面的 if 块里、作用域够不着，
       一走失败分支就抛 ReferenceError，表现就是「点了没反应」。整段去掉。 */
    var openFolderBtn = $("aiKeyOpenFolder");
    if (openFolderBtn) {
      openFolderBtn.addEventListener("click", function () {
        return keyPanel.open();
      });
    }

    /* ---- 弹窗内「填 key 激活」：先验证再解锁，失败留在锁死页 ---- */
    var keyInput = $("aiKeyInput"),
      keyBtn = $("aiKeySubmit"),
      keyMsg = $("aiKeyMsg");
    if (keyInput && keyBtn && keyMsg) {
      var setMsg = function setMsg(text, isErr) {
        keyMsg.textContent = text || "";
        keyMsg.style.color = isErr === false ? "#0f8f7e" : "#b45309";
      };
      var submit = /*#__PURE__*/function () {
        var _submit = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee9() {
          var key, r, d, _t1;
          return _regenerator().w(function (_context9) {
            while (1) switch (_context9.p = _context9.n) {
              case 0:
                key = keyInput.value.trim();
                if (key) {
                  _context9.n = 1;
                  break;
                }
                setMsg("请先粘贴你的 API key");
                keyInput.focus();
                return _context9.a(2);
              case 1:
                keyBtn.disabled = true;
                keyInput.disabled = true;
                setMsg("正在向所选服务商验证…（几秒钟）");
                _context9.p = 2;
                _context9.n = 3;
                return fetch(API + "/api/activate-key", {
                  method: "POST",
                  headers: {
                    "Content-Type": "application/json"
                  },
                  body: JSON.stringify(Object.assign({
                    key: key
                  }, collectProvider("ai")))
                });
              case 3:
                r = _context9.v;
                _context9.n = 4;
                return r.json().catch(function () {
                  return null;
                });
              case 4:
                d = _context9.v;
                if (r.ok && d && d.ok && d.ai_ready) {
                  setMsg("验证通过，已解锁", false);
                  unlockUi(); // 与启动检查同一套解锁动作
                } else if (d && d.ok && !d.ai_ready) {
                  // 极少见：写盘成功但本进程没读到，重启兜底
                  setMsg("已保存钥匙，请关闭本软件后重新打开", false);
                } else {
                  setMsg(d && d.message || "验证未通过，请检查 key 后重试");
                }
                _context9.n = 6;
                break;
              case 5:
                _context9.p = 5;
                _t1 = _context9.v;
                setMsg("网络错误：连不上本机验证服务，请确认软件由 启动.bat/启动.vbs 打开");
              case 6:
                _context9.p = 6;
                keyBtn.disabled = false;
                keyInput.disabled = false;
                return _context9.f(6);
              case 7:
                return _context9.a(2);
            }
          }, _callee9, null, [[2, 5, 6, 7]]);
        }));
        function submit() {
          return _submit.apply(this, arguments);
        }
        return submit;
      }();
      keyBtn.addEventListener("click", submit);
      keyInput.addEventListener("keydown", function (e) {
        if (e.key === "Enter") {
          e.preventDefault();
          e.stopPropagation();
          submit();
        }
      });
    }
    fetch(API + "/api/ai-status", {
      cache: "no-store"
    }).then(function (r) {
      return r.json();
    }).then(function (d) {
      if (!d || !d.ai_ready) return; // 没钥匙：什么都不做，遮罩留着（弹窗内可激活）
      unlockUi();
    }).catch(function () {}); // 后端没连上：同样保持锁死
  })();

  /* ================= 钥匙管理入口 =================
     左栏底部「API 钥匙」点击时，会触发隐藏的 #keyFolderBtn 打开软件内面板：
     看当前钥匙、换 key、重新检测。不再只开一个常被浏览器盖住的资源管理器窗口。 */
  if (el.keyFolderBtn) {
    el.keyFolderBtn.addEventListener("click", function () {
      return keyPanel.open();
    });
  }

  /* ================= 桌面快捷方式（只留左栏底部一个入口）=================
     2026-11-19：顶栏那个「桌面图标」按钮删掉了。同一件事两个入口，
     顶栏那个还把钥匙/使用说明挤到一边；左下角 rail 已经有一个，留它。
     不放在启动时弹窗问（会跟自动打开的浏览器抢焦点，也打断静默启动）。
     状态三种：没建 → “添加桌面快捷方式”；文件夹被改名/移动过 → “修复…”；
     指向当前这份 → “✓ 桌面快捷方式”（点一下可重建）。 */
  function initDeskBtn() {
    var btn = $("railDeskBtn");
    if (!btn) return;
    var span = btn.querySelector("span");
    var mode = "missing";

    /* 三种状态都常驻显示，不隐藏：悄悄消失会让用户以为根本没这个功能。 */
    var setText = function setText(label, title) {
      if (span) span.textContent = label;
      if (title) btn.title = title;
    };
    var paint = function paint(state, busy) {
      if (busy) {
        btn.disabled = true;
        setText(busy);
        return;
      }
      mode = state;
      btn.disabled = false;
      if (state === "ok") {
        setText("✓ 桌面快捷方式", "桌面上已经有快捷方式了；点一下可以重建（比如文件夹又改名了）");
      } else if (state === "stale") {
        setText("修复桌面快捷方式", "文件夹位置变过了，点一下把快捷方式指到当前位置");
      } else {
        setText("添加桌面快捷方式", "在桌面创建一个打开本产品的快捷方式");
      }
    };
    var refresh = function refresh() {
      fetch(API + "/api/shortcut").then(function (r) {
        return r.json();
      }).then(function (d) {
        return paint(d && d.state ? d.state : "missing");
      }).catch(function () {
        return setText("添加桌面快捷方式", "暂时读不到快捷方式状态，点一下仍可尝试创建");
      });
    };
    btn.addEventListener("click", function () {
      if (btn.disabled) return;
      paint(mode, "创建中…");
      fetch(API + "/api/shortcut", {
        method: "POST"
      }).then(function (r) {
        return r.json();
      }).then(function (d) {
        if (d && d.ok) {
          setText("已放到桌面 ✓");
          setTimeout(function () {
            return paint("ok");
          }, 2200);
        } else {
          setText("创建失败", d && d.error || "创建失败，可能是权限或系统策略限制");
          setTimeout(function () {
            return paint(mode);
          }, 2400);
        }
      }).catch(function () {
        setText("创建失败");
        setTimeout(function () {
          return paint(mode);
        }, 2400);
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
  var appEl = document.querySelector(".app");
  function exitReportFocus() {
    if (!appEl || !appEl.classList.contains("report-focus")) return;
    appEl.classList.remove("report-focus");
    if (el.expandReportBtn) el.expandReportBtn.textContent = "放大";
  }
  function setPhase(p) {
    if (!appEl) return;
    appEl.setAttribute("data-phase", p);
    if (p !== "done") exitReportFocus(); // 重新开跑时退出「只看报告」，否则左右栏被藏着
  }

  /* ================= 对话模式：一条会话 + 可收放报告抽屉 =================
     不重写三栏，只加一层壳：data-agent="on" 时左栏与执行过程栏收起、对话占满；
     报告栏由 data-drawer 控制，只有点对话里的产物卡才放出，可随时收起。
     ?mode=classic 或左栏底部「手动模式」可退回旧三栏，出问题随时能演示原路径。 */
  var _modeQ = new URLSearchParams(location.search).get("mode");
  var agentMode = _modeQ === "classic" ? false : _modeQ === "agent" ? true : function () {
    try {
      return localStorage.getItem("vw_agent_mode") !== "classic";
    } catch (e) {
      return true;
    }
  }();
  /* 每条对话一个 session id：采集的数据、生成的报告、聊天记录都挂在这个 id 下。
     以前写死成 "default"，所有对话共用一份数据、一条会话记录 —— 点「新对话」
     只是清掉了气泡，数据和报告还在原地，说一句就直接沿用，看起来像「串台」。
     现在：
       · 存在 localStorage，刷新页面能接回当前这条对话（数据、消息都还在）；
       · 点「＋ 新对话」换一个新 id，新 id 没有任何数据和报告 → 必须重新采集。 */
  var AGENT_SID_KEY = "vw_agent_sid";
  function _newAgentSid() {
    var d = new Date(),
      p = function p(n) {
        return String(n).padStart(2, "0");
      };
    return "s" + d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + "-" + p(d.getHours()) + p(d.getMinutes()) + p(d.getSeconds()) + "-" + Math.random().toString(36).slice(2, 6);
  }
  var agentSessionId = function () {
    var s = "";
    try {
      s = localStorage.getItem(AGENT_SID_KEY) || "";
    } catch (e) {}
    // "default" 是旧版本写死的 id，不认；格式不对（被人手改过）也换新的
    if (s === "default" || !/^[0-9A-Za-z_\-]{4,64}$/.test(s)) {
      s = _newAgentSid();
      try {
        localStorage.setItem(AGENT_SID_KEY, s);
      } catch (e) {}
    }
    return s;
  }();
  function _rotateAgentSid() {
    agentSessionId = _newAgentSid();
    try {
      localStorage.setItem(AGENT_SID_KEY, agentSessionId);
    } catch (e) {}
    return agentSessionId;
  }
  /* 会话 id 拼进 URL：/api/reports 等接口靠它只返回本对话的东西 */
  function withSid(url) {
    var sep = url.indexOf("?") >= 0 ? "&" : "?";
    return url + sep + "session_id=" + encodeURIComponent(agentSessionId);
  }
  /* 当前使用者 uid：报告与采集数据按它归属，管理页按人分账。启动时从服务端读 active。 */
  var currentUid = "";
  var agentHistory = [];
  var currentTaskText = "";

  /* ================= 对话模式专用对话逻辑 =================
     这套界面上没有「开始检测」按钮、左栏也被收起，所以旧三栏那套
     「了解你两轮 → 点开始检测 → 看右栏」的话术一句都不能漏进来。
     对话模式下 Agent 会说的话全部集中在这里，改稿只需改这一处。 */
  var AGENT_TALK = {
    greeting: "你好，我是 Viewsprouter。说一句你想看什么就行——比如「帮我看看最近是不是一直在刷美食，想换点别的」。\n\n" + "我会自己拆成几步、逐步调工具，最后把报告做成一张文件卡交给你。这里没有「开始检测」按钮，也不用你去找。",
    needData: function needData(t) {
      return "\u6536\u5230\u300C".concat(t, "\u300D\u3002\u4E0D\u8FC7\u672C\u673A\u8FD8\u6CA1\u6709\u89C2\u770B\u8BB0\u5F55\uFF0C\u6211\u5148\u7B49\u4F60\u91C7\u96C6\u4E00\u6B21 B\u7AD9\u6216\u6296\u97F3\u3002\n\n") + "采集一结束，我会自动接着这句话往下跑，不用你再说一遍、也不用点任何按钮。";
    },
    actionTitle: "先采集一次观看记录",
    actionSub: "采集完我会自动接着你刚才那句继续，不用再说一遍、也不用点按钮。",
    collected: "采集完成，数据已经在本机了。我接着你刚才那句继续：先拆步骤，再一步步读记录、算指标、出报告。",
    imported: "记录已导入。我接着你刚才那句继续分析，结果会以文件卡的形式出现在这条对话里。",
    resumed: function resumed(t) {
      return "\u6570\u636E\u5230\u4F4D\u3002\u63A5\u7740\u4F60\u521A\u624D\u7684\u300C".concat(t, "\u300D\uFF0C\u6211\u5F00\u59CB\u8DD1\u4E86\u3002");
    },
    running: "收到。我先看这一步要拆成哪几件事，再一步步调工具，过程和结果都贴在这条对话里。",
    noData: "还没有观看记录。先在下面这张卡里采集一次，采完我会自动接着刚才那句继续，不用点「开始检测」。",
    restorePending: "上次那轮还在后台跑，我在这儿等它落地；报告生成后会自动以文件卡接回这条对话，不用重新发起，也不用点任何按钮。",
    disconnected: "连接中断了，但后台还在跑这一轮；报告落盘后会自动以文件卡接回这条对话，不用重新发起。若反复中断，退出后重新双击打开软件即可。",
    backendDown: "后端连不上，这一句没有真正开跑，也没有生成新报告。\n\n" + "· 常见原因：那个黑色控制台窗口被关掉了\n" + "· 处理：把软件退出后重新双击打开一次，然后直接在这条对话里再说一句就好。\n\n" + "我不会用演示数据顶替你采集的记录。",
    backendDownShort: "后端没连上，这一句没能执行。重新打开软件后在这条对话里再说一次就好，不用找按钮。",
    taskRejected: function taskRejected(s) {
      return "\u4EFB\u52A1\u6CA1\u63D0\u4EA4\u4E0A\u53BB\uFF08HTTP ".concat(s, "\uFF09\u3002\u8FD9\u4E00\u8F6E\u6CA1\u6709\u4EA7\u51FA\uFF0C\u76F4\u63A5\u5728\u5BF9\u8BDD\u91CC\u518D\u8BF4\u4E00\u53E5\u91CD\u8BD5\u5373\u53EF\u3002");
    },
    done: function done(n, s) {
      return "\u505A\u5B8C\u4E86\uFF08".concat(n, " \u6B65 \xB7 ").concat(s, "s\uFF09\u3002\u62A5\u544A\u5728\u4E0B\u9762\u7684\u6587\u4EF6\u5361\u91CC\uFF0C\u70B9\u5F00\u5C31\u4ECE\u53F3\u4FA7\u653E\u51FA\u9884\u89C8\uFF1B") + "想改就接着说「换个角度再来一版」「多给点抖音的资源」。";
    },
    modeOn: "已切到对话模式：直接说一句话，我来拆步骤、调工具，把报告做成文件卡给你。",
    modeOff: "已切回手动模式：左栏选数据源、点「开始检测」，报告仍在右栏。",
    newSession: "新对话已开始。这条对话不沿用上一个对话采集的数据和报告——" + "说一句你想看什么，我会先重新采集一次观看记录，再基于它出报告。",
    busy: "上一轮还在执行，等它跑完再发下一句。",
    busyNew: "还在执行，等这一轮跑完再开新对话。",
    hintIdle: "一句话，它自己拆步骤、调工具、出成果",
    hintRunning: "正在执行，步骤会实时贴进对话",
    hintDone: "已完成，可继续对话",
    placeholder: "说一句话，比如：帮我看看最近是不是一直在刷美食…",
    placeholderDone: "接着说，比如「多给点抖音的资源」「换个角度再来一版」…"
  };

  /* 采集/导入完成后自动续跑用户那句话：对话模式不该让用户再点一次「继续」。
     pendingAgentTask 只在「说了话但还没数据」这段窗口里存在。 */
  var pendingAgentTask = "";
  function queueAgentTask(t) {
    pendingAgentTask = String(t || "").trim();
    currentTaskText = pendingAgentTask;
  }
  function resumeAgentTask() {
    return _resumeAgentTask.apply(this, arguments);
  }
  function _resumeAgentTask() {
    _resumeAgentTask = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee29() {
      var t;
      return _regenerator().w(function (_context29) {
        while (1) switch (_context29.n) {
          case 0:
            if (!(!agentMode || !pendingAgentTask || !dataReady || running)) {
              _context29.n = 1;
              break;
            }
            return _context29.a(2, false);
          case 1:
            t = pendingAgentTask;
            pendingAgentTask = "";
            currentTaskText = t;
            pushMsg("agent", AGENT_TALK.resumed(t));
            _context29.n = 2;
            return runLive();
          case 2:
            return _context29.a(2, true);
        }
      }, _callee29);
    }));
    return _resumeAgentTask.apply(this, arguments);
  }
  function afterDataReady() {
    if (agentMode && pendingAgentTask) setTimeout(function () {
      return resumeAgentTask();
    }, 650);
  }
  function setDrawer(open, rid) {
    if (!appEl) return;
    appEl.setAttribute("data-drawer", open ? "open" : "closed");
    var h = $("drawerHandle");
    if (h) h.hidden = open || !agentMode || !lastReportId;
    if (rid) {
      var n = $("drawerHandleName");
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
    var b = $("modeToggleBtn");
    if (b) {
      b.textContent = agentMode ? "▦ 手动模式" : "◧ 对话模式";
      b.title = agentMode ? "切回旧三栏手动模式" : "切到对话模式：一句话交给 Agent";
    }
    // 左栏底部的同名入口：按钮文字显示「点一下会切到哪个模式」，跟着状态走。
    // 当前对话模式 → 显示「手动模式」；已切到手动模式 → 显示「对话模式」。
    var railModeBtn = document.querySelector('[data-rail="mode"]');
    if (railModeBtn) {
      var icon = railModeBtn.querySelector("i");
      var label = railModeBtn.querySelector("span");
      if (icon) icon.textContent = agentMode ? "▦" : "◧";
      if (label) label.textContent = agentMode ? "手动模式" : "对话模式";
      railModeBtn.title = agentMode ? "切到旧三栏手动模式" : "切到对话模式：一句话交给 Agent";
    }
    var ns = $("newSessionBtn");
    if (ns) ns.hidden = !agentMode;
    if (el.intakeHint) el.intakeHint.textContent = agentMode ? AGENT_TALK.hintIdle : "了解你现在的状态和目标";
    if (el.identityInput) el.identityInput.placeholder = agentMode ? AGENT_TALK.placeholder : "说说你的情况，或者随时提问…也可以让我导出 Word / Excel";
    if (el.startHint && agentMode) el.startHint.textContent = analyzed ? AGENT_TALK.hintDone : AGENT_TALK.hintIdle;
    // 对话模式下报告栏默认收起：不再沿用可能已被污染的旧 data-drawer 值
    // （手动模式会写死 "open"，切回对话时若照读就会把报告栏撑开）。
    // 需要看报告时点对话里的产物卡，由 openDrawer() 打开。
    if (agentMode) setDrawer(false, lastReportId || "");else {
      appEl.setAttribute("data-drawer", "open");
      var h = $("drawerHandle");
      if (h) h.hidden = true;
    }
    try {
      localStorage.setItem("vw_agent_mode", agentMode ? "agent" : "classic");
    } catch (e) {/* 无痕模式忽略 */}
  }

  /* 对话流里的卡片（计划 / 步骤 / 产物 / 动作），全部用 DOM API 拼，不拼 HTML 字符串 */
  function _acNode(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = String(text);
    return n;
  }
  function _acHead(badge, title, sub) {
    var h = _acNode("div", "ac-head");
    h.appendChild(_acNode("span", "ac-badge", badge));
    h.appendChild(_acNode("span", "ac-title", title));
    if (sub) h.appendChild(_acNode("span", "ac-sub", sub));
    return h;
  }
  function pushCard(kind, p, noScroll) {
    p = p || {};
    var card = _acNode("div", "agent-card ac-" + kind);
    if (kind === "plan") {
      card.appendChild(_acHead("计划", "这一步我打算这么做", (p.steps || []).length + " 步"));
      var ol = _acNode("ol", "ac-list");
      (p.steps || []).slice(0, 6).forEach(function (s) {
        return ol.appendChild(_acNode("li", "", s));
      });
      card.appendChild(ol);
      card.appendChild(_acNode("div", "ac-foot", "实际顺序由每一步的真实结果决定，不是写死的流程"));
    } else if (kind === "artifact") {
      var row = _acNode("div", "ac-row");
      row.appendChild(_acNode("div", "ac-file", "HTML"));
      var main = _acNode("div", "ac-row-main");
      main.appendChild(_acNode("div", "ac-title", p.title || "信息茧房检测报告"));
      main.appendChild(_acNode("div", "ac-sub", p.subtitle || "点击预览"));
      row.appendChild(main);
      card.appendChild(row);
      var acts = _acNode("div", "ac-actions");
      var open = _acNode("button", "ac-btn", "打开预览 →");
      open.type = "button";
      open.onclick = function (e) {
        e.stopPropagation();
        openDrawer(p.rid);
      };
      acts.appendChild(open);
      if (p.word_url) {
        var w = _acNode("a", "ac-btn", "下载 Word");
        w.href = p.word_url;
        w.setAttribute("download", "");
        w.style.textDecoration = "none";
        w.onclick = function (e) {
          e.stopPropagation();
          if (navigator.msSaveOrOpenBlob) {
            // IE11：href+download 不会存文件
            e.preventDefault();
            saveUrl(p.word_url, String(p.rid || "信息茧房报告") + ".docx");
          }
        };
        acts.appendChild(w);
      }
      if (p.version) acts.appendChild(_acNode("span", "ac-badge", "v" + p.version));
      card.appendChild(acts);
      card.title = "点开右侧报告栏预览 " + (p.rid || "");
      card.onclick = function () {
        return openDrawer(p.rid);
      };
    } else if (kind === "action") {
      card.appendChild(_acHead("需要你", p.title || AGENT_TALK.actionTitle, ""));
      card.appendChild(_acNode("div", "ac-foot", p.subtitle || AGENT_TALK.actionSub));
      var _acts = _acNode("div", "ac-actions");
      [["采集 B站观看记录", "biliBtn"], ["采集抖音观看记录", "douyinBtn"]].forEach(function (pair) {
        var btn = _acNode("button", "ac-btn", pair[0]);
        btn.type = "button";
        btn.onclick = function () {
          var t = $(pair[1]);
          if (t) t.click();
        };
        _acts.appendChild(btn);
      });
      // 采集完成一般会自动续跑；这张按钮只是手动兜底，绝不重复发一句用户气泡
      var go = _acNode("button", "ac-btn", "我已采集，立即继续 →");
      go.type = "button";
      go.onclick = /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee0() {
        var ok;
        return _regenerator().w(function (_context0) {
          while (1) switch (_context0.n) {
            case 0:
              _context0.n = 1;
              return resumeAgentTask();
            case 1:
              ok = _context0.v;
              if (!ok) pushMsg("agent", dataReady ? "这一句已经在跑了（或已完成）。想再看点别的，直接说一句新的就行。" : "还没有采集到记录，先点上面的采集按钮，采完我会自动接着跑。");
            case 2:
              return _context0.a(2);
          }
        }, _callee0);
      }));
      _acts.appendChild(go);
      card.appendChild(_acts);
    }
    el.chatLog.appendChild(card);
    if (!noScroll) el.chatLog.scrollTop = el.chatLog.scrollHeight;
    return card;
  }
  function stepHost() {
    return agentMode ? el.chatLog : el.timeline;
  }
  function pushStep(p) {
    p = p || {};
    var d = document.createElement("details");
    d.className = "agent-step";
    var s = document.createElement("summary");
    s.appendChild(_acNode("span", "st-ok", "✓ "));
    s.appendChild(document.createTextNode((p.name || p.tool || "步骤") + " "));
    s.appendChild(_acNode("span", "st-meta", (p.tool ? "· " + p.tool : "") + (p.ms != null ? " · " + p.ms + "ms" : "")));
    d.appendChild(s);
    d.appendChild(_acNode("div", "st-detail", [p.desc, p.summary].filter(Boolean).join("\n") || "（无明细）"));
    el.chatLog.appendChild(d);
    el.chatLog.scrollTop = el.chatLog.scrollHeight;
    return d;
  }
  {
    var mb = $("modeToggleBtn");
    if (mb) mb.addEventListener("click", function () {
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
    var dc = $("drawerCloseBtn");
    if (dc) dc.addEventListener("click", closeDrawer);
    var dh = $("drawerHandle");
    if (dh) dh.addEventListener("click", function () {
      return openDrawer(lastReportId || "");
    });
    var ns = $("newSessionBtn");
    if (ns) ns.addEventListener("click", /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee1() {
      var prevSid, _t10;
      return _regenerator().w(function (_context1) {
        while (1) switch (_context1.p = _context1.n) {
          case 0:
            if (!running) {
              _context1.n = 1;
              break;
            }
            pushMsg("agent", AGENT_TALK.busyNew);
            return _context1.a(2);
          case 1:
            agentHistory = [];
            currentTaskText = "";
            pendingAgentTask = "";
            el.chatLog.innerHTML = "";
            closeDrawer();
            /* 【会话隔离】换一个新的 session id，再清空它自己的会话记录。
               换 id 是关键：新 id 在服务端没有任何采集数据、没有任何报告，
               所以这一轮必须先采集一次，不可能沿用上一个对话的东西。
               旧会话的数据与报告留在磁盘上不动（不因为点了「新对话」就把素材删掉）。 */
            prevSid = agentSessionId;
            _rotateAgentSid();
            if (!ONLINE) {
              _context1.n = 5;
              break;
            }
            _context1.p = 2;
            _context1.n = 3;
            return fetch(API + "/api/agent/session", {
              method: "POST",
              headers: {
                "Content-Type": "application/json"
              },
              body: JSON.stringify({
                session_id: agentSessionId,
                clear: true
              })
            });
          case 3:
            _context1.n = 5;
            break;
          case 4:
            _context1.p = 4;
            _t10 = _context1.v;
          case 5:
            /* 界面上的「这一轮」状态全部归零：数据未就绪、数据源清空、报告清空。
               少了这几行就会出现「新对话第一句直接出了份报告」——用的是上一个对话采的数据。 */
            dataReady = false;
            currentSample = "";
            analyzed = false;
            lastReportId = null;
            try {
              localStorage.removeItem("mw_last_report");
            } catch (e) {}
            [el.biliBtn, el.douyinBtn].forEach(function (b) {
              if (b) b.classList.remove("active");
            });
            if (el.reportArea) {
              el.reportArea.innerHTML = '<div class="report-empty"><div class="empty-line"></div><p>报告生成后会显示在这里</p></div>';
            }
            [el.downloadBtn, el.downloadWordBtn, el.expandReportBtn, el.openReportBtn].forEach(function (b) {
              if (b) b.disabled = true;
            });
            if (el.reportPick) {
              el.reportPick.innerHTML = "";
              el.reportPick.hidden = true;
            }
            if (el.stepCount) el.stepCount.textContent = "等待任务…";
            if (el.cprog) el.cprog.hidden = true;
            if (typeof updateStartState === "function") updateStartState();
            pushMsg("agent", AGENT_TALK.newSession);
            console.log("[Viewsprouter] 新对话：" + prevSid + " → " + agentSessionId);
            if (el.intakeHint) el.intakeHint.textContent = AGENT_TALK.hintIdle;
          case 6:
            return _context1.a(2);
        }
      }, _callee1, null, [[2, 4]]);
    })));
  }

  /* ================= 两个交互小工具 =================
     ① 完成反馈按钮：收缩 → 打勾 → 迸开（照参考片的编排）
        · 按下后药丸宽度收成和高度一样、圆角 50%，按钮自己变成一个圆
        · 圆里先转一圈细环表示「在忙」，完成时环换成对勾，一笔画出来
        · 紧接着一圈小粒子沿圆周迸开，然后展开回原来的文字
     宽度收缩会把右边几个按钮一起拽过来，所以先插一个等宽空位把位置占住。 */
  var FB_TICK = '<svg class="fb-tick" viewBox="0 0 24 24" aria-hidden="true">' + '<path d="M5.6 12.7 L9.9 16.9 L18.4 7.7"/></svg>';
  function btnPending(btn) {
    if (!btn || btn.dataset.fbbusy) return null;
    btn.dataset.fbbusy = "1";
    var reduce = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    var label = btn.textContent.trim();
    var w0 = btn.offsetWidth,
      h0 = btn.offsetHeight;
    if (!w0 || !h0) {
      delete btn.dataset.fbbusy;
      return null;
    } // 还没布局出来，别硬来

    // 圆直径：跟着按钮行高走，略大一点才有「浮出来」的重量感，但不至于压住分隔线
    var d = Math.max(30, Math.round(h0 * 1.12));
    var dots = "";
    for (var i = 0; i < 10; i++) {
      dots += '<i class="fb-dot" style="--a:' + i * 36 + 'deg;--i:' + i + ";--h:" + Math.round(d / 2 + 4) + 'px"></i>';
    }
    btn.innerHTML = '<span class="fb-label">' + label + "</span>" + '<span class="fb-orb" style="--d:' + d + 'px">' + '<span class="fb-ring"></span>' + FB_TICK + dots + "</span>";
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
      btn.classList.add("fb-ok"); // 环 → 勾（勾自己描出来）
      if (!reduce) setTimeout(function () {
        btn.classList.add("fb-burst");
      }, 110);
      setTimeout(restore, (hold || 1200) + (reduce ? 0 : 180));
      if (doneText) btn.title = doneText;
    };
  }

  /* ⑥ 圆形扩散转场：从触发点漫开一层淡色，界面切换正好发生在被盖住的那一瞬间。
     半径现算（点到四角最远的那个角），不能用百分比——长页面盖不住。 */
  function circleReveal(x, y, fn) {
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) {
      fn();
      return;
    }
    var veil = document.createElement("div");
    veil.className = "circle-veil";
    var r = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    veil.style.setProperty("--cx", x + "px");
    veil.style.setProperty("--cy", y + "px");
    veil.style.setProperty("--r", r + "px");
    document.body.appendChild(veil);
    requestAnimationFrame(function () {
      veil.classList.add("grow");
    });
    var fired = false;
    var once = function once() {
      if (!fired) {
        fired = true;
        fn();
      }
    };
    setTimeout(once, 160);
    setTimeout(function () {
      veil.classList.add("fade");
    }, 300);
    setTimeout(function () {
      once();
      veil.remove();
    }, 560);
  }

  /* ================= 版面自由支配 =================
     三条边界（左栏宽 / 报告宽 / 执行过程高）都能拖、能键盘调、能双击复位；
     结果存 localStorage，刷新后保持。另有 4 套预设、左栏收起、恢复默认。
     窄屏竖排时左右边界没有意义，只保留上下那条。 */
  (function initLayout() {
    var KEY = "mw_layout_v1";
    var colEl = document.querySelector(".columns");
    var app = appEl;
    if (!app || !colEl) return;
    var clamp = function clamp(v, lo, hi) {
      return Math.min(Math.max(v, lo), hi);
    };
    var PRESETS = {
      default: {},
      chat: {
        "--side-w": "232px",
        "--report-w": "34%",
        "--timeline-h": "130px"
      },
      report: {
        "--side-w": "220px",
        "--report-w": "62%",
        "--timeline-h": "170px"
      },
      equal: {
        "--side-w": "258px",
        "--report-w": "42%",
        "--timeline-h": "220px"
      }
    };
    var VARS = ["--side-w", "--report-w", "--timeline-h"];
    function readSaved() {
      try {
        return JSON.parse(localStorage.getItem(KEY) || "{}") || {};
      } catch (e) {
        return {};
      }
    }
    function save(s) {
      try {
        localStorage.setItem(KEY, JSON.stringify(s));
      } catch (e) {/* 无痕模式忽略 */}
    }
    function applyVars(vars) {
      VARS.forEach(function (k) {
        if (vars && vars[k]) app.style.setProperty(k, vars[k]);else app.style.removeProperty(k);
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
      var s = readSaved();
      s.vars = s.vars || {};
      s.vars[k] = v;
      s.preset = "custom"; // 手动调过就不再高亮任何预设
      save(s);
    }
    function resetKey(k) {
      app.style.removeProperty(k);
      var s = readSaved();
      if (s.vars) delete s.vars[k];
      s.preset = "custom";
      save(s);
    }

    /* ---- 拖动时的实时尺寸气泡 ---- */
    var tip = document.createElement("div");
    tip.className = "split-tip";
    tip.hidden = true;
    document.body.appendChild(tip);
    function showTip(e, text) {
      tip.textContent = text;
      tip.hidden = false;
      tip.style.left = e.clientX + 14 + "px";
      tip.style.top = e.clientY - 30 + "px";
    }
    function hideTip() {
      tip.hidden = true;
    }
    document.querySelectorAll(".gutter, .hsplit").forEach(function (g) {
      var edge = g.dataset.edge;
      var key = edge === "side" ? "--side-w" : edge === "report" ? "--report-w" : "--timeline-h";
      var isNarrow = function isNarrow() {
        return window.innerWidth <= 820;
      }; // 与 CSS @media 820px 对齐
      var drag = null;
      g.addEventListener("pointerdown", function (e) {
        if (isNarrow() && edge !== "timeline") return;
        var sideEl = document.querySelector(".side-col");
        var repEl = document.querySelector(".report-col");
        var tlEl = document.querySelector(".timeline-pane");
        if (!sideEl || !repEl || !tlEl) return;
        drag = {
          x: e.clientX,
          y: e.clientY,
          side: sideEl.getBoundingClientRect().width,
          report: repEl.getBoundingClientRect().width,
          timeline: tlEl.getBoundingClientRect().height,
          total: colEl.clientWidth
        };
        g.classList.add("dragging");
        document.body.classList.add("no-select");
        try {
          g.focus();
        } catch (err) {}
        try {
          g.setPointerCapture(e.pointerId);
        } catch (err) {}
        e.preventDefault();
      });
      g.addEventListener("pointermove", function (e) {
        if (!drag) return;
        if (edge === "side") {
          var hi = Math.max(240, Math.min(480, drag.total - 480));
          var w = Math.round(clamp(drag.side + (e.clientX - drag.x), 210, hi));
          app.style.setProperty("--side-w", w + "px");
          showTip(e, "左栏 " + w + "px");
        } else if (edge === "report") {
          var _hi = Math.max(320, drag.total - 560);
          var _w = Math.round(clamp(drag.report - (e.clientX - drag.x), 300, _hi));
          app.style.setProperty("--report-w", _w + "px");
          showTip(e, "报告 " + _w + "px · " + Math.round(_w / drag.total * 100) + "%");
        } else {
          var centerEl = document.querySelector(".center-col");
          var centerH = centerEl ? centerEl.getBoundingClientRect().height : 600;
          var h = Math.round(clamp(drag.timeline + (e.clientY - drag.y), 90, Math.max(120, centerH - 170)));
          app.style.setProperty("--timeline-h", h + "px");
          showTip(e, "执行过程 " + h + "px");
        }
      });
      var end = function end() {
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
      g.addEventListener("dblclick", function () {
        return resetKey(key);
      });

      // 键盘：方向键 = 移动这条分割条；Shift 加速 50px；Home 复位
      g.addEventListener("keydown", function (e) {
        if (e.key === "Home") {
          resetKey(key);
          e.preventDefault();
          return;
        }
        var horizontal = edge !== "timeline";
        var isInc = horizontal ? e.key === "ArrowRight" : e.key === "ArrowDown";
        var isDec = horizontal ? e.key === "ArrowLeft" : e.key === "ArrowUp";
        if (!isInc && !isDec) return;
        var sel = edge === "side" ? ".side-col" : edge === "report" ? ".report-col" : ".timeline-pane";
        var node = document.querySelector(sel);
        if (!node) return;
        var cur = horizontal ? node.getBoundingClientRect().width : node.getBoundingClientRect().height;
        var step = e.shiftKey ? 50 : 20;
        // 报告栏的分割条在它左边：往右移 = 报告变窄，所以方向要反过来
        var d = (isInc ? step : -step) * (edge === "report" ? -1 : 1);
        var v = Math.round(clamp(cur + d, horizontal ? 210 : 90, horizontal ? 900 : 700));
        var val = v + "px";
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
    var g = $("railGutter");
    if (!g || !appEl) return;
    var KEY = "mw_rail_w";
    var DEF = 214;
    var clamp = function clamp(v, lo, hi) {
      return Math.min(Math.max(v, lo), hi);
    };
    var root = document.documentElement;
    var apply = function apply(w) {
      root.style.setProperty("--rail-w", w + "px");
      if (g) g.style.left = w + "px";
    };
    try {
      var saved = parseInt(localStorage.getItem(KEY) || "", 10);
      if (saved >= 180 && saved <= 420) apply(saved);
    } catch (e) {}
    var drag = null;
    g.addEventListener("pointerdown", function (e) {
      if (window.innerWidth <= 900) return; // 窄屏 rail 收成 64px 图标栏，不参与拖动
      drag = {
        x: e.clientX,
        w: parseInt(getComputedStyle(root).getPropertyValue("--rail-w"), 10) || DEF
      };
      g.classList.add("dragging");
      document.body.classList.add("no-select");
      try {
        g.setPointerCapture(e.pointerId);
      } catch (err) {}
      e.preventDefault();
    });
    g.addEventListener("pointermove", function (e) {
      if (!drag) return;
      apply(clamp(drag.w + (e.clientX - drag.x), 180, 420));
    });
    var end = function end() {
      if (!drag) return;
      drag = null;
      g.classList.remove("dragging");
      document.body.classList.remove("no-select");
      try {
        localStorage.setItem(KEY, String(parseInt(getComputedStyle(root).getPropertyValue("--rail-w"), 10) || DEF));
      } catch (e) {}
    };
    g.addEventListener("pointerup", end);
    g.addEventListener("pointercancel", end);
    g.addEventListener("dblclick", function () {
      apply(DEF);
      try {
        localStorage.removeItem(KEY);
      } catch (e) {}
    });
    g.addEventListener("keydown", function (e) {
      var cur = parseInt(getComputedStyle(root).getPropertyValue("--rail-w"), 10) || DEF;
      if (e.key === "Home") {
        apply(DEF);
        try {
          localStorage.removeItem(KEY);
        } catch (er) {}
        e.preventDefault();
        return;
      }
      var step = e.shiftKey ? 50 : 10;
      var next = cur;
      if (e.key === "ArrowRight") next = cur + step;else if (e.key === "ArrowLeft") next = cur - step;else return;
      apply(clamp(next, 180, 420));
      try {
        localStorage.setItem(KEY, String(clamp(next, 180, 420)));
      } catch (er) {}
      e.preventDefault();
    });
  })();
  var currentSample = "";
  var running = false,
    analyzed = false,
    dataReady = false;
  var intakeAnswers = []; // 检测前对话里用户说的现状/目标
  var intakeBusy = false;
  var skippedIntake = false; // 用户点了「跳过对话」
  var intakeHistory = []; // 检测前对话（作为上下文给模型）

  /* 开始检测的唯一门槛：有新数据、且当前没在跑。
     自述（检测前对话）是加分项，不是通行证——用户已经采到 1785 条记录，
     却因为「还没说一句」把按钮灰着、还提示「说一句就好」，只会让人以为坏了。
     报告本来就基于真实记录生成，说了自述只是让 identity 更贴合一点。 */
  function updateStartState() {
    var spoke = intakeAnswers.length >= 1 || skippedIntake;
    var ready = dataReady && !running;
    el.startBtn.disabled = !ready;
    // 「跳过对话」本来就是为绕过旧门槛存在的，门槛去掉后不再需要；
    // 留着反而让人以为「不点它就不能开始」。
    if (el.skipIntake) el.skipIntake.hidden = true;
    if (!el.startHint) return;
    if (agentMode) {
      el.startHint.textContent = running ? AGENT_TALK.hintRunning : analyzed ? AGENT_TALK.hintDone : AGENT_TALK.hintIdle;
      return;
    }
    if (running) el.startHint.textContent = "检测进行中…";else if (!dataReady) el.startHint.textContent = "先选一个数据来源（采集），再开始检测";else if (!spoke) el.startHint.textContent = "可以开始了；想让结论更贴合，也可以先说一句你的情况";else el.startHint.textContent = "可以开始了";
  }
  var talkMemory = {
    lastTopic: "",
    lastReply: ""
  };
  var lastReportId = null;
  // 上次数据究竟怎么来的（抖音浏览器采集 / 扫码 / 用户导入）。
  // 后端统一按 imported 入库，前端如果只写「导入的记录」，用户会以为他传了个 CSV。
  var lastImportedLabel = "";
  var chatHistory = [];
  var biliBtn = $("biliBtn"),
    douyinBtn = $("douyinBtn");
  var PRIVACY_NOTICE = "📋 隐私声明与免责条款\n\n" + "1. 本工具仅用于分析你本人的信息摄入习惯，不收集、不存储、不传播他人数据。\n" + "2. 采集到的数据只在你自己电脑上分析；出报告后自动删除原始记录，只保留报告，不上传到任何第三方服务器。\n" + "3. 推荐使用「浏览器插件」方式（数据在本地处理），Cookie 方式需你自行承担风险。\n" + "4. 本工具不保存你的登录凭证，分析完毕即丢弃。\n" + "5. 你有权随时停止使用并要求删除数据。\n\n" + "点击「确定」表示你已阅读并同意以上条款。";
  function checkPrivacy() {
    if (localStorage.getItem("mw_agreed") === "1") return true;
    var ok = confirm(PRIVACY_NOTICE);
    if (ok) localStorage.setItem("mw_agreed", "1");
    return ok;
  }

  /* ---------- 采集时间范围选择弹窗（B站 / 抖音共用） ---------- */
  var biliMask = $("biliMask"),
    biliRangeGrid = $("biliRangeGrid");
  var biliGoLive = $("biliGoLive"),
    biliCancel = $("biliCancel");
  var biliGoDy = $("biliGoDy");
  var biliDays = 0; // 弹窗里当前选中的范围（0 = 全部历史）
  var rangeSource = "bili"; // 当前弹窗为谁服务："bili" | "dy"

  function biliDaysLabel() {
    return biliDays > 0 ? "最近 " + biliDays + " 天" : "全部历史";
  }
  function openRangeModal(source) {
    rangeSource = source;
    var isDy = source === "dy";
    $("biliTitle").textContent = isDy ? "采集抖音观看记录" : "采集 B站观看记录";
    $("biliLead").innerHTML = "先选择要采集<b>多长时间内</b>的记录——范围越小，采集越快。";
    // 这里原本有一段「平台只保留约 N 条 / 更早的记录很稀疏」的实测说明。
    // 那属于实现细节，摆在使用流程里只会干扰操作，已移除。
    var limEl = $("biliLimit");
    if (limEl) {
      limEl.innerHTML = "";
      limEl.hidden = true;
    }
    biliGoLive.hidden = isDy;
    biliGoDy.hidden = !isDy;
    biliMask.hidden = false;
    // 每次打开都回到默认档（全部历史），避免上次的选择被忽略
    biliDays = 0;
    biliRangeGrid.querySelectorAll(".range-row").forEach(function (c) {
      return c.classList.toggle("active", c.dataset.days === "0");
    });
    syncRangeNow(false);
    // 弹窗刚取消 hidden 时还量不到高度，等一帧再把推荐档滚到正中间
    setTimeout(function () {
      centerRangeRow(biliRangeGrid.querySelector(".range-row.active"), false);
      syncWheel();
    }, 60);
  }
  function closeBiliModal() {
    biliMask.hidden = true;
  }

  /* ⑤ 惯性滚轮：滑到哪一格就选哪一格。
     上下两格的缩放/透明度由「离中心多远」算出来（--k 从 0 到 1），
     只写 CSS 变量不动布局；中央胶囊是独立的一层，滚动时它是不动的，
     所以看起来像数字在胶囊里翻，而不是胶囊跟着走。 */
  var RANGE_HINT = {
    1: "只看最近一天",
    3: "最近三天",
    7: "近 7 天",
    30: "最近一个月",
    90: "最近三个月",
    0: "默认 · 不按时间裁剪"
  };
  function rangeTitle() {
    return biliDays > 0 ? "近 " + biliDays + " 天" : "全部历史";
  }
  function syncRangeNow(pulse) {
    var v = $("rangeNowValue"),
      h = $("rangeNowHint");
    if (!v) return;
    v.textContent = rangeTitle();
    if (h) h.textContent = RANGE_HINT[biliDays] || "";
    if (pulse) {
      v.classList.remove("tick-in");
      void v.offsetWidth; // 强制重排，动画才能重播
      v.classList.add("tick-in");
    }
  }
  function rangeRows() {
    return Array.prototype.slice.call(biliRangeGrid.querySelectorAll(".range-row"));
  }
  function centerRangeRow(row, smooth) {
    if (!row) return;
    var top = Math.max(0, row.offsetTop - (biliRangeGrid.clientHeight - row.offsetHeight) / 2);
    // IE11 没有 Element.scrollTo、更不认 {behavior:"smooth"} 这种对象参数，直接赋值 scrollTop
    if ("scrollBehavior" in document.documentElement.style && biliRangeGrid.scrollTo) {
      biliRangeGrid.scrollTo({
        top: top,
        behavior: smooth ? "smooth" : "auto"
      });
    } else {
      biliRangeGrid.scrollTop = top;
    }
  }
  var rangeTick = 0;
  function syncWheel() {
    var rows = rangeRows();
    if (!rows.length) return;
    var box = biliRangeGrid.getBoundingClientRect();
    if (!box.height) return; // 弹窗还没显示，量不到高度
    var mid = box.top + box.height / 2;
    var best = null,
      bestD = Infinity;
    rows.forEach(function (r) {
      var b = r.getBoundingClientRect();
      var d = Math.abs(b.top + b.height / 2 - mid);
      var k = Math.max(0, 1 - d / (b.height * 1.9));
      r.style.setProperty("--k", k.toFixed(3));
      if (d < bestD) {
        bestD = d;
        best = r;
      }
    });
    // 只有真正落到某一格上才改选中，滚动途中不来回跳
    if (best && bestD < 12) {
      var d = parseInt(best.dataset.days, 10) || 0;
      if (d !== biliDays) {
        biliDays = d;
        rows.forEach(function (r) {
          r.classList.toggle("active", r === best);
        });
        syncRangeNow(true);
      }
    }
  }
  var rangeSettleT = 0;
  biliRangeGrid.addEventListener("scroll", function () {
    if (rangeTick) return;
    rangeTick = requestAnimationFrame(function () {
      rangeTick = 0;
      syncWheel();
    });
    // 惯性停下来之后再确认一次，免得高速滑过时来回切档
    clearTimeout(rangeSettleT);
    rangeSettleT = setTimeout(syncWheel, 140);
  }, {
    passive: true
  });

  // 鼠标滚轮：一次只走一档 + 节流，避免原生惯性一次滚过两三格（用户反馈"太灵敏"）。
  // 阻止默认滚动，按 deltaY 方向取当前项的相邻行，直接 click（click 里已处理数据 + 居中）。
  var wheelLockT = 0;
  biliRangeGrid.addEventListener("wheel", function (e) {
    e.preventDefault();
    var rows = rangeRows();
    if (!rows.length) return;
    var dir = e.deltaY > 0 ? 1 : -1;
    var now = Date.now();
    if (now < wheelLockT) return; // 节流窗口内的连续滚动丢弃
    var i = rows.findIndex(function (r) {
      return r.classList.contains("active");
    });
    if (i < 0) i = 0;
    var next = Math.min(rows.length - 1, Math.max(0, i + dir));
    if (next === i) return; // 到顶/到底不动
    wheelLockT = now + 260;
    rows[next].click();
  }, {
    passive: false
  });
  biliRangeGrid.addEventListener("click", function (e) {
    var row = e.target.closest(".range-row");
    if (!row) return;
    biliDays = parseInt(row.dataset.days, 10) || 0;
    rangeRows().forEach(function (r) {
      r.classList.toggle("active", r === row);
    });
    syncRangeNow(true);
    centerRangeRow(row, true); // 点一下先滚到正中间，跟滚轮手感一致
  });
  // 键盘也能滚：上下键换一档，回车交给默认的按钮行为
  biliRangeGrid.addEventListener("keydown", function (e) {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    var rows = rangeRows();
    var i = rows.findIndex(function (r) {
      return r.classList.contains("active");
    });
    i = Math.min(rows.length - 1, Math.max(0, i + (e.key === "ArrowDown" ? 1 : -1)));
    e.preventDefault();
    rows[i].focus();
    rows[i].click();
  });
  biliCancel.addEventListener("click", closeBiliModal);
  biliMask.addEventListener("click", function (e) {
    if (e.target === biliMask) closeBiliModal();
  });

  /* 主路径：CDP 直采。不装插件、不粘 cookie，只要求浏览器登录过 B站 + 开过「允许远程调试」。 */
  biliGoLive.addEventListener("click", /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee10() {
    var days, p, stopProg, r, d, got, _t11;
    return _regenerator().w(function (_context10) {
      while (1) switch (_context10.p = _context10.n) {
        case 0:
          closeBiliModal();
          days = biliDays;
          _context10.n = 1;
          return discardPreviousData();
        case 1:
          pushMsg("user", "采集 B站「" + biliDaysLabel() + "」的观看记录");
          p = pushMsg("agent", "正在连接浏览器…", true);
          stopProg = startProgress(p);
          _context10.p = 2;
          _context10.n = 3;
          return fetch(API + "/api/bilibili/live/collect", {
            method: "POST",
            headers: {
              "Content-Type": "application/json"
            },
            body: JSON.stringify({
              days: days,
              session_id: agentSessionId
            })
          });
        case 3:
          r = _context10.v;
          _context10.n = 4;
          return r.json();
        case 4:
          d = _context10.v;
          p.classList.remove("typing");
          if (stopProg) stopProg();
          if (!d.ok) {
            _context10.n = 5;
            break;
          }
          dataReady = true;
          analyzed = false; // 新的一轮采集，别把上一份报告的「已分析」留着
          updateStartState();
          el.statusText.textContent = "数据就绪";
          got = "\u91C7\u96C6\u5B8C\u6210\uFF1A".concat(d.count, " \u6761") + (d.span ? "\uFF08".concat(d.span, "\uFF09") : "") + "。";
          p.textContent = agentMode ? got + "\n\n" + AGENT_TALK.collected : got + "\n\n点「开始检测」出报告。";
          cprogDone("B站采集完成", "".concat(d.count, " \u6761") + (d.span ? " \xB7 ".concat(d.span) : ""));
          if (agentMode) {
            // 对话模式：自动接着用户刚才那句任务跑，不再让用户找按钮
            afterDataReady();
          } else {
            pushMsg("agent", el.startBtn.disabled ? "采集完成，数据已存在本机；准备好后点「开始检测」。" : "「开始检测」已点亮，点它出报告 🎉");
          }
          return _context10.a(2);
        case 5:
          if (!d.need_login) {
            _context10.n = 7;
            break;
          }
          if (!(d.via === "builtin")) {
            _context10.n = 6;
            break;
          }
          // 内置浏览器没登录：窗口已经停在 B站 登录页，让它到最前，用户登录完再来一次。
          p.textContent = "B站 还没在程序自带的浏览器里登录。\n\n" + "我已经把那个浏览器窗口打开了（停在 B站 页面）——在里面用手机扫码或账号密码登录一次，" + "然后回来再点「开始采集」。登录态留在本机，之后不用再登。\n\n" + "这个浏览器是程序自带的，不用安装、不改系统设置，也不会动你平时用的 IE。";
          cprogError("等待登录 B站", "在内置浏览器窗口里登录后，再点一次「开始采集」");
          httpJSON("POST", API + "/api/douyin/browser/open", {
            platform: "bilibili"
          }, 180000).catch(function () {});
          return _context10.a(2);
        case 6:
          p.textContent = "浏览器里的 B站 还没登录。\n\n" + "我已经把那个 B站 标签页留在前台了（没有关掉），你在里面登录一次，" + "然后回到本页再点「开始采集」——之后就不用再登录了。\n\n" + "如果那个页面明明显示已登录，说明调试连到的是浏览器的另一个用户配置：" + "在同一个浏览器窗口里登录一次即可。\n" + "（页面：" + (d.url || "?") + " · 返回码 " + (d.nav_code != null ? d.nav_code : "?") + "）";
          cprogError("需要先登录 B站", "在打开的 B站 页面登录后重试");
          return _context10.a(2);
        case 7:
          if (!d.need_navigate) {
            _context10.n = 8;
            break;
          }
          p.textContent = "没能打开 B站 页面。\n\n" + "最可能是浏览器把新标签页拦了——看一下地址栏右边有没有「弹出式窗口已阻止」，" + "点允许后重试。\n\n地址：" + (d.url || "空白页");
          cprogError("B站页面没打开", "允许弹出窗口后重试");
          return _context10.a(2);
        case 8:
          if (!d.need_retry) {
            _context10.n = 9;
            break;
          }
          p.textContent = "已经打开 B站 页面，但读取登录状态没成功（页面可能还在加载）。\n\n" + "等页面加载出来后，再点一次「开始采集」。";
          cprogError("B站页面还没准备好", "再点一次「开始采集」");
          return _context10.a(2);
        case 9:
          if (!d.need_debug) {
            _context10.n = 10;
            break;
          }
          p.textContent = "浏览器还没允许调试连接。\n\n" + "① 新标签打开 edge://inspect/#remote-debugging\n" + "② 勾上「允许远程调试」\n" + "③ 回来再点一次「开始采集」\n\n" + "（浏览器如果这时弹出一个要求授权的浮窗，点「允许」即可；只需一次。）\n" + "原始提示：" + (d.error || "");
          cprogError("需要授权浏览器", "勾「允许远程调试」后重试");
          return _context10.a(2);
        case 10:
          p.textContent = "采集失败：" + (d.error || "未知原因");
          cprogError("B站采集失败", String(d.error || "").slice(0, 80));
          _context10.n = 12;
          break;
        case 11:
          _context10.p = 11;
          _t11 = _context10.v;
          p.classList.remove("typing");
          if (stopProg) stopProg();
          p.textContent = "连不上后端（" + (_t11 && _t11.message ? _t11.message : _t11) + "）。请确认启动窗口还在。";
          cprogError("连不上后端", "重新启动一次服务再试");
        case 12:
          return _context10.a(2);
      }
    }, _callee10, null, [[2, 11]]);
  })));

  /* ---------- 大号进度条（画在「执行过程」框里） ----------
     采集时由后端 /api/collect/progress 给真实百分比（连接→登录→逐页拉取→整理→入库），
     这里每 0.7s 轮询一次推进；检测阶段由 SSE 的步骤数推进。
     对话里只留一行文字，不再把进度条塞进气泡。 */
  var CP = {
    last: -1,
    hideTimer: null,
    polling: false,
    phaseSwitched: false,
    retryFn: null
  };

  /* 进度条右下角的两个按钮：采集中的「取消」、失败后的「重试」。
     单独抽出来是因为四个状态函数（show/set/wait/done/error）都要管它们的显隐。 */
  function cprogActions(opts) {
    opts = opts || {};
    var cancel = !!opts.cancel;
    CP.cancelling = false; // 每次重置状态都从「没在取消」开始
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
  var CP_STAGE = {
    connect: "正在连接浏览器",
    identity: "正在确认登录状态",
    bili_history: "正在读取B站观看历史",
    bili_fav: "正在读取B站收藏夹",
    convert: "正在整理与去重",
    ingest: "正在写入数据"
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
    cprogActions(opts); // 采集中才显示「取消」；普通任务不显示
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
      var n = Math.max(0, Math.min(100, Math.round(pct)));
      if (n > CP.last) CP.last = n; // 只进不退，避免接口抖动时来回跳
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
    CP.hideTimer = setTimeout(function () {
      el.cprog.hidden = true;
      cprogRestorePhase();
    }, 3200);
  }
  function cprogError(title, detail, opts) {
    if (!el.cprog) return;
    el.cprog.hidden = false;
    el.cprog.classList.remove("is-wait", "is-done");
    el.cprog.classList.add("is-error");
    cprogActions({
      retry: (opts || {}).retry,
      demo: (opts || {}).demo
    });
    if (title) el.cprogTitle.textContent = title;
    el.cprogPct.innerHTML = "!";
    el.cprogDetail.textContent = detail || "出错了";
    clearTimeout(CP.hideTimer);
    // 带「重试」或「示例数据」时多留一会儿，6 秒关掉用户根本来不及点
    var wait = opts && (typeof opts.retry === "function" || opts.demo) ? 60000 : 6000;
    CP.hideTimer = setTimeout(function () {
      el.cprog.hidden = true;
      cprogRestorePhase();
    }, wait);
  }

  /* 「取消采集」：抖音翻上千页要好几分钟，以前只能等或关窗口（关窗口已采的数据全丢）。
     现在点了就把标志传到后端，翻页循环下一轮停，已采部分照常入库。 */
  if (el.cprogCancelBtn) {
    el.cprogCancelBtn.addEventListener("click", /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee11() {
      var _t12;
      return _regenerator().w(function (_context11) {
        while (1) switch (_context11.p = _context11.n) {
          case 0:
            el.cprogCancelBtn.disabled = true;
            el.cprogCancelBtn.textContent = "取消中…";
            CP.cancelling = true;
            _context11.p = 1;
            _context11.n = 2;
            return fetch(API + "/api/collect/cancel", {
              method: "POST"
            });
          case 2:
            if (el.cprogDetail) {
              el.cprogDetail.textContent = "正在停止：当前这页读完就收尾，已采到的数据会保留…";
            }
            _context11.n = 4;
            break;
          case 3:
            _context11.p = 3;
            _t12 = _context11.v;
            el.cprogCancelBtn.disabled = false;
            el.cprogCancelBtn.textContent = "取消采集";
          case 4:
            return _context11.a(2);
        }
      }, _callee11, null, [[1, 3]]);
    })));
  }

  /* 「用示例数据继续」：采集不可用时的出口，见 loadDemoData */
  if (el.cprogDemoBtn) {
    el.cprogDemoBtn.addEventListener("click", function () {
      el.cprogDemoBtn.hidden = true;
      loadDemoData("cocoon");
    });
  }

  /* 「重试」：失败时不用退回数据源重新选一遍，原参数重跑一次 */
  if (el.cprogRetryBtn) {
    el.cprogRetryBtn.addEventListener("click", function () {
      var fn = CP.retryFn;
      CP.retryFn = null;
      el.cprogRetryBtn.hidden = true;
      if (typeof fn === "function") fn();
    });
  }

  /* 采集要跑多久：以前进度条只报百分比，抖音 30 天要翻好几分钟，
     用户只能盯着一个不动的数字干等。这里用「已用时间 / 已完成比例」外推剩余。 */
  function fmtDur(sec) {
    sec = Math.max(0, Math.round(Number(sec) || 0));
    var m = Math.floor(sec / 60),
      s = sec % 60;
    return m ? "".concat(m, " \u5206 ").concat(s, " \u79D2") : "".concat(s, " \u79D2");
  }
  function startProgress(p, opts) {
    if (p) p.classList.remove("typing");
    cprogShow("正在采集", "正在连接浏览器…", opts);
    CP.polling = true;
    var stopped = false;
    var timer = setInterval(/*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee12() {
      var d, pct, title, used, eta, tail, shown, _t13;
      return _regenerator().w(function (_context12) {
        while (1) switch (_context12.p = _context12.n) {
          case 0:
            if (!stopped) {
              _context12.n = 1;
              break;
            }
            return _context12.a(2);
          case 1:
            _context12.p = 1;
            _context12.n = 2;
            return fetch(API + "/api/collect/progress", {
              cache: "no-store"
            }).then(function (r) {
              return r.json();
            });
          case 2:
            d = _context12.v;
            if (!stopped) {
              _context12.n = 3;
              break;
            }
            return _context12.a(2);
          case 3:
            if (!(d.stage === "done")) {
              _context12.n = 4;
              break;
            }
            cprogDone("采集完成", d.detail || "");
            return _context12.a(2);
          case 4:
            if (!(d.stage === "error")) {
              _context12.n = 5;
              break;
            }
            cprogError("采集没成功", d.detail || "");
            return _context12.a(2);
          case 5:
            pct = Math.max(0, Math.min(100, d.pct || 0));
            title = CP_STAGE[d.stage] || "正在采集"; // 剩余时间只在进度真正推进后才有参考意义：pct 太小时外推会给出荒谬的大数字
            used = Number(d.elapsed || 0);
            eta = pct >= 5 && pct < 99 && used > 3 ? Math.round(used * (100 - pct) / pct) : 0;
            tail = used > 1 ? " \xB7 \u5DF2\u7528 ".concat(fmtDur(used)).concat(eta > 0 ? "，预计还需 " + fmtDur(eta) : "") : ""; // 后面还有「整理入库」两段，别让界面停在 100% 等着
            shown = CP.cancelling ? "正在停止，当前这页读完就收尾…" : d.detail || "";
            cprogSet(Math.min(96, pct), shown + tail, CP.cancelling ? "正在停止采集" : title);
            _context12.n = 7;
            break;
          case 6:
            _context12.p = 6;
            _t13 = _context12.v;
          case 7:
            return _context12.a(2);
        }
      }, _callee12, null, [[1, 6]]);
    })), 700);
    return function stopProgress() {
      stopped = true;
      CP.polling = false;
      clearInterval(timer);
      if (!el.cprog || el.cprog.hidden) return;
      var finished = el.cprog.classList.contains("is-done") || el.cprog.classList.contains("is-error");
      if (!finished) {
        clearTimeout(CP.hideTimer);
        CP.hideTimer = setTimeout(function () {
          el.cprog.hidden = true;
          cprogRestorePhase();
        }, 1500);
      }
    };
  }

  /* ---------- 采完立刻把浏览器还回本页 ----------
     抖音会在你浏览器里另开标签页、B站插件在它自己的标签页里采集。
     跳到那边没问题，但不能把人扔在那儿：活干完（或干不成）马上切回来。 */
  var returningAt = 0;
  function returnToApp(_x3) {
    return _returnToApp.apply(this, arguments);
  }
  function _returnToApp() {
    _returnToApp = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee30(retry) {
      var now, d, _t36;
      return _regenerator().w(function (_context30) {
        while (1) switch (_context30.p = _context30.n) {
          case 0:
            now = Date.now();
            if (!(now - returningAt < 800)) {
              _context30.n = 1;
              break;
            }
            return _context30.a(2, false);
          case 1:
            // 防抖：连着调也只跳一次
            returningAt = now;
            try {
              window.focus();
            } catch (e) {}
            if (ONLINE) {
              _context30.n = 2;
              break;
            }
            return _context30.a(2, false);
          case 2:
            _context30.p = 2;
            _context30.n = 3;
            return fetch(API + "/api/focus", {
              method: "POST",
              cache: "no-store"
            }).then(function (r) {
              return r.json();
            });
          case 3:
            d = _context30.v;
            if (!(d && d.ok)) {
              _context30.n = 4;
              break;
            }
            return _context30.a(2, true);
          case 4:
            _context30.n = 6;
            break;
          case 5:
            _context30.p = 5;
            _t36 = _context30.v;
          case 6:
            // 后端切不回来（浏览器没开调试授权）时，隔一下再用 window.focus 试一次
            if (retry !== false) {
              setTimeout(function () {
                try {
                  window.focus();
                } catch (e) {}
              }, 500);
            }
            return _context30.a(2, false);
        }
      }, _callee30, null, [[2, 5]]);
    }));
    return _returnToApp.apply(this, arguments);
  }
  biliBtn.addEventListener("click", function () {
    if (!checkPrivacy()) return;
    currentSample = "bilibili";
    biliBtn.classList.add("active");
    douyinBtn.classList.remove("active");
    openRangeModal("bili");
  });
  /* ---------- 抖音扫码采集（浏览器插件协作） ---------- */
  var dyMask = $("dyMask"),
    dyQr = $("dyQr"),
    dyQrPh = $("dyQrPh");
  var dyTitle = $("dyTitle"),
    dySteps = $("dySteps");
  var dyCancel = $("dyCancel");
  var dyLoginGo = $("dyLoginGo");
  var dyAltToggle = $("dyAltToggle"),
    dyAltBody = $("dyAltBody");
  var dyCopy = $("dyCopy"),
    dyCopyNote = $("dyCopyNote");
  var dyTimer = null,
    dyDone = false,
    dySecs = 0,
    dyAltOpened = false;
  var DY_TEXT = {
    idle: ["等待开始", ""],
    waiting_qr: ["正在打开抖音…", "① 已打开抖音标签页   ② 等它把二维码传回来"],
    qr_ready: ["请用抖音 App 扫码", "① 已打开抖音   ② 扫码登录   ③ 自动采集"],
    waiting_scan: ["请用抖音 App 扫码登录", "① 已打开抖音   ② 扫码登录   ③ 自动采集"],
    collecting: ["登录成功，正在采集…", "① 已扫码   ② 采集中   ③ 自动导入"],
    importing: ["正在解析并写入…", "① 已扫码   ② 已采集   ③ 写入数据源"],
    ready: ["采集完成", "① 已扫码   ② 已采集   ③ 已就绪"],
    error: ["采集没成功", ""]
  };
  function dyRender(s) {
    var t = DY_TEXT[s.state] || ["处理中…", ""];
    dyTitle.textContent = t[0];
    dySteps.textContent = s.message || t[1];
    if (dyLoginGo) {
      dyLoginGo.hidden = true;
      dyLoginGo.onclick = null;
    }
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
      dyQrPh.textContent = "没有收到抖音的二维码。\n\n" + "通常是浏览器里还没装「Viewsprouter 数据采集助手」：\n" + "安装浏览器插件（解压后在扩展页加载已解压的文件夹）→ 刷新抖音页重试。\n\n" + "已经装了就关掉抖音标签页，重新点一次「抖音」。";
    }
  }
  function dyClose() {
    if (dyTimer) {
      clearInterval(dyTimer);
      dyTimer = null;
    }
    try {
      dyStopWatch();
    } catch (e) {}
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
    dyQrPh.textContent = "① 点下面的按钮，我会在 IE 里打开抖音\n" + "② 用你的账号登录（扫码或密码都行）\n" + "③ 回来点「我登录好了」，马上开始采集";
    dyTitle.textContent = "先登录抖音（只需一次）";
    dySteps.textContent = reason || "登录态会留在 IE 自己那里，之后每次点一下就自动读取；不装任何东西、不开远程调试、不用换浏览器。";
    if (dyAltBody) dyAltBody.hidden = false;
    if (dyAltToggle) dyAltToggle.textContent = "收起备用方案";
    if (!dyLoginGo) return;
    dyLoginGo.hidden = false;
    dyLoginGo.disabled = false;
    dyLoginGo.textContent = "在 IE 里打开抖音登录";
    dyLoginGo.onclick = /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee13() {
      var r, d, _t14;
      return _regenerator().w(function (_context13) {
        while (1) switch (_context13.p = _context13.n) {
          case 0:
            dyLoginGo.disabled = true;
            dyLoginGo.textContent = "正在打开 IE…";
            _context13.p = 1;
            _context13.n = 2;
            return httpJSON("POST", API + "/api/ie-login/open", {
              session_id: agentSessionId,
              platform: "douyin"
            }, 15000);
          case 2:
            r = _context13.v;
            d = r && r.data || {};
            if (!(!r || !r.ok || !d.ok)) {
              _context13.n = 3;
              break;
            }
            throw new Error(d.error || "打开 IE 失败");
          case 3:
            pushMsg("agent", "已经在 IE 里打开了抖音。\n用你的账号登录（扫码或密码都行），" + "登录后能看到自己的头像/昵称就说明好了，然后回到这里点「我登录好了，开始采集」。\n" + "登录态会留在 IE 自己那里，我只是读一下，不会上传、不碰密码。");
            dyQrPh.textContent = "① 已在 IE 里打开抖音\n② 用你的账号登录（扫码或密码都行）\n③ 回到这里点下面的按钮";
            dySteps.textContent = "登录成功后不用刷新本页，直接点下面这个按钮就行";
            dyLoginGo.disabled = false;
            dyLoginGo.textContent = "我登录好了，开始采集 →";
            dyLoginGo.onclick = function () {
              dyConfirmLogin(days);
            };
            _context13.n = 5;
            break;
          case 4:
            _context13.p = 4;
            _t14 = _context13.v;
            dyLoginGo.disabled = false;
            dyLoginGo.textContent = "在 IE 里打开抖音登录";
            dySteps.textContent = "没能自动打开 IE：" + (_t14 && _t14.message ? _t14.message : _t14) + " —— 手动打开 IE 访问 douyin.com 登录一次，回来点这个按钮也一样。";
          case 5:
            return _context13.a(2);
        }
      }, _callee13, null, [[1, 4]]);
    }));
  }
  function dyConfirmLogin(_x4) {
    return _dyConfirmLogin.apply(this, arguments);
  }
  function _dyConfirmLogin() {
    _dyConfirmLogin = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee31(days) {
      var r, d, _t37;
      return _regenerator().w(function (_context31) {
        while (1) switch (_context31.p = _context31.n) {
          case 0:
            if (dyLoginGo) {
              _context31.n = 1;
              break;
            }
            return _context31.a(2);
          case 1:
            dyLoginGo.disabled = true;
            dyLoginGo.textContent = "正在确认登录态…";
            _context31.p = 2;
            _context31.n = 3;
            return httpJSON("GET", API + "/api/ie-login/check?platform=douyin", null, 15000);
          case 3:
            r = _context31.v;
            d = r && r.data || {};
            if (!(d.ok && d.logged_in)) {
              _context31.n = 4;
              break;
            }
            dyClose();
            removeDataCard();
            pushMsg("agent", "登录态拿到了（读到 " + ((d.names || []).join("、") || "sessionid") + "），现在开始采集你的抖音记录。");
            setTimeout(function () {
              douyinStart(days || 0);
            }, 200);
            return _context31.a(2);
          case 4:
            dyLoginGo.disabled = false;
            dyLoginGo.textContent = "我登录好了，再确认一次 →";
            dyLoginGo.onclick = function () {
              dyConfirmLogin(days);
            };
            dySteps.textContent = "还没在 IE 的 cookie 里读到抖音登录态。\n" + "确认那一步真的登录成功了（页面上能看到自己的头像/昵称），深色模式下 IE 有时会拦住第三方 cookie ——" + "把这一个标签页关掉，再点上面的按钮重开一次试试。";
            _context31.n = 6;
            break;
          case 5:
            _context31.p = 5;
            _t37 = _context31.v;
            dyLoginGo.disabled = false;
            dyLoginGo.textContent = "我登录好了，再确认一次 →";
            dyLoginGo.onclick = function () {
              dyConfirmLogin(days);
            };
            dySteps.textContent = "确认登录态失败：" + (_t37 && _t37.message ? _t37.message : _t37) + "（确认软件还在运行，那个黑色窗口别关）";
          case 6:
            return _context31.a(2);
        }
      }, _callee31, null, [[2, 5]]);
    }));
    return _dyConfirmLogin.apply(this, arguments);
  }
  /* ── 内置浏览器（随包带的 Chromium）这条路 ─────────────────────────
     抖音网页版是现代前端，IE11 打开是白屏 —— 在 IE 里永远登不上。
     所以「只有 IE」的机器上，程序自己带一个浏览器：点「抖音」就把它拉起来，
     手机扫一下窗口里的二维码，扫完这边自动接着采。
     浏览器和登录态都留在本机，下次不用再扫。全程不碰示例数据。 */
  var dyWatchTimer = null;
  function dyStopWatch() {
    if (dyWatchTimer) {
      clearInterval(dyWatchTimer);
      dyWatchTimer = null;
    }
  }
  function dyBundledStatus() {
    return _dyBundledStatus.apply(this, arguments);
  }
  function _dyBundledStatus() {
    _dyBundledStatus = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee32() {
      var r, _t38;
      return _regenerator().w(function (_context32) {
        while (1) switch (_context32.p = _context32.n) {
          case 0:
            _context32.p = 0;
            _context32.n = 1;
            return httpJSON("GET", API + "/api/douyin/browser/status", null, 15000);
          case 1:
            r = _context32.v;
            return _context32.a(2, r && r.data || null);
          case 2:
            _context32.p = 2;
            _t38 = _context32.v;
            return _context32.a(2, null);
        }
      }, _callee32, null, [[0, 2]]);
    }));
    return _dyBundledStatus.apply(this, arguments);
  }
  function dyScanPanel(ph) {
    dyMask.hidden = false;
    dyQr.hidden = true;
    dyQr.removeAttribute("src");
    dyQrPh.hidden = false;
    dyQrPh.textContent = ph || "① 已经为你打开抖音（在另一个窗口里）\n② 点窗口右上角的「登录」，用手机抖音扫码\n③ 扫完这里会自动开始采集";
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
  function dyOpenBundled(_x5) {
    return _dyOpenBundled.apply(this, arguments);
  }
  function _dyOpenBundled() {
    _dyOpenBundled = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee34(days) {
      var r, d, _t39;
      return _regenerator().w(function (_context34) {
        while (1) switch (_context34.p = _context34.n) {
          case 0:
            dyStopWatch();
            dyScanPanel();
            r = null;
            _context34.p = 1;
            _context34.n = 2;
            return httpJSON("POST", API + "/api/douyin/browser/open", {
              days: days || 0
            }, 180000);
          case 2:
            r = _context34.v;
            _context34.n = 4;
            break;
          case 3:
            _context34.p = 3;
            _t39 = _context34.v;
            r = {
              ok: false,
              data: {
                error: _t39 && _t39.message || String(_t39)
              }
            };
          case 4:
            d = r && r.data || {};
            if (!(!r || !r.ok || !d.ok)) {
              _context34.n = 5;
              break;
            }
            dyQrPh.textContent = "内置浏览器没能启动：" + (d.error || "未知原因") + "\n\n点下面的按钮再试一次；实在起不来就导入你自己的记录文件。";
            dySteps.textContent = "这里不会拿示例数据顶替 —— 那份数据跟你的账号无关。";
            if (dyLoginGo) {
              dyLoginGo.disabled = false;
              dyLoginGo.textContent = "重试打开内置浏览器";
              dyLoginGo.onclick = function () {
                dyOpenBundled(days);
              };
            }
            return _context34.a(2, false);
          case 5:
            if (!d.logged_in) {
              _context34.n = 6;
              break;
            }
            dyClose();
            return _context34.a(2, true);
          case 6:
            dyQrPh.textContent = "① 抖音已经在另一个窗口里打开了\n② 点窗口右上角的「登录」，用手机抖音扫码\n③ 扫完这里会自动开始采集";
            dyTitle.textContent = "用手机抖音扫码登录";
            dySteps.textContent = "扫完不用点任何按钮，这边会自动接上。";
            if (dyLoginGo) {
              dyLoginGo.hidden = true;
            }
            dyStopWatch();
            dyWatchTimer = setInterval(/*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee33() {
              var s;
              return _regenerator().w(function (_context33) {
                while (1) switch (_context33.n) {
                  case 0:
                    _context33.n = 1;
                    return dyBundledStatus();
                  case 1:
                    s = _context33.v;
                    if (s && s.logged_in) {
                      dyStopWatch();
                      dyClose();
                      removeDataCard();
                      pushMsg("agent", "扫码登录成功，开始读取你的抖音观看记录…");
                      setTimeout(function () {
                        douyinStart(days || 0);
                      }, 200);
                    }
                  case 2:
                    return _context33.a(2);
                }
              }, _callee33);
            })), 2500);
            return _context34.a(2, false);
        }
      }, _callee34, null, [[1, 3]]);
    }));
    return _dyOpenBundled.apply(this, arguments);
  }
  function dyPoll() {
    return _dyPoll.apply(this, arguments);
  }
  function _dyPoll() {
    _dyPoll = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee35() {
      var r, s, _t40;
      return _regenerator().w(function (_context35) {
        while (1) switch (_context35.p = _context35.n) {
          case 0:
            dySecs += 1.5;
            _context35.p = 1;
            _context35.n = 2;
            return fetch(API + "/api/douyin/login/status");
          case 2:
            r = _context35.v;
            _context35.n = 3;
            return r.json();
          case 3:
            s = _context35.v;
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
              if (dyTimer) {
                clearInterval(dyTimer);
                dyTimer = null;
              }
              setTimeout(dyClose, 700);
              applyImported(s.stats || {}, "抖音扫码采集");
            } else if (s.state === "error" && dyTimer) {
              clearInterval(dyTimer);
              dyTimer = null;
            } else if (s.state === "idle" && dyTimer) {
              clearInterval(dyTimer);
              dyTimer = null;
            }
            _context35.n = 5;
            break;
          case 4:
            _context35.p = 4;
            _t40 = _context35.v;
            if (dyTimer) {
              clearInterval(dyTimer);
              dyTimer = null;
            }
            dyRender({
              state: "error",
              error: "无法连接本地服务：" + _t40
            });
          case 5:
            return _context35.a(2);
        }
      }, _callee35, null, [[1, 4]]);
    }));
    return _dyPoll.apply(this, arguments);
  }
  /* 主路径：优先连用户自己已登录的浏览器（它有你真实的登录态，抖音不当它是机器人）。
     连不上才退回弹窗里的授权指引 / 粘贴脚本 / 导入文件。 */
  var dyBusy = false; // 采集进行中，避免连点造成两条采集抢同一条调试连接
  function douyinStart(_x6) {
    return _douyinStart.apply(this, arguments);
  }
  function _douyinStart() {
    _douyinStart = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee36(days) {
      var live, st, hasBuiltin, logged, lr, ld, label, rangeTxt, p, decided, stopProg, r, d, c, bits, emsg, _t41, _t42, _t43;
      return _regenerator().w(function (_context36) {
        while (1) switch (_context36.p = _context36.n) {
          case 0:
            if (checkPrivacy()) {
              _context36.n = 1;
              break;
            }
            return _context36.a(2);
          case 1:
            if (!dyBusy) {
              _context36.n = 2;
              break;
            }
            pushMsg("agent", "上一次采集还在跑，等它结束就好（通常十几秒）。");
            return _context36.a(2);
          case 2:
            dyDone = false;
            dySecs = 0;
            dyAltOpened = false;
            live = null;
            _context36.p = 3;
            _context36.n = 4;
            return fetch(API + "/api/douyin/live/status").then(function (r) {
              return r.json();
            });
          case 4:
            live = _context36.v;
            _context36.n = 6;
            break;
          case 5:
            _context36.p = 5;
            _t41 = _context36.v;
          case 6:
            _context36.n = 7;
            return dyBundledStatus();
          case 7:
            st = _context36.v;
            hasBuiltin = !!(st && st.bundled);
            if (!(hasBuiltin && !st.logged_in)) {
              _context36.n = 8;
              break;
            }
            pushMsg("agent", "抖音的观看历史必须登录后才能读。\n" + "这台机器只有 IE，而抖音网页版在 IE 里打不开（白屏），" + "所以我把程序自带的浏览器拉起来 —— 不用你装任何东西，" + "用手机抖音扫一下窗口里的二维码，扫完这里会自动接着采集。");
            dyOpenBundled(days);
            return _context36.a(2);
          case 8:
            if (!(!hasBuiltin && !(live && live.ready))) {
              _context36.n = 13;
              break;
            }
            logged = null;
            _context36.p = 9;
            _context36.n = 10;
            return httpJSON("GET", API + "/api/ie-login/check?platform=douyin", null, 12000);
          case 10:
            lr = _context36.v;
            ld = lr && lr.data || {};
            if (ld.ok) logged = !!ld.logged_in;
            _context36.n = 12;
            break;
          case 11:
            _context36.p = 11;
            _t42 = _context36.v;
            logged = null;
          case 12:
            if (!(logged === false)) {
              _context36.n = 13;
              break;
            }
            pushMsg("agent", "抖音的观看历史必须先登录才能读。\n" + "这台机器只有 IE 也没问题 —— 走法是这样：我在 IE 里打开抖音，你登录一次，" + "我直接读 IE 里的登录态去取数据，不装任何东西、不开远程调试。\n" + "（不会拿内置示例数据顶替你的记录：那份数据和你无关，出了报告也是假的。）");
            dyShowLogin("还没在 IE 里读到抖音登录态。登录一次就好，之后不用再登录。", days);
            return _context36.a(2);
          case 13:
            if (!live) {
              _context36.n = 26;
              break;
            }
            label = live.ready_label || (live.browsers && live.browsers.length ? "浏览器" : "IE");
            rangeTxt = days > 0 ? "「最近 " + days + " 天」" : "「全部历史」";
            p = pushMsg("agent", live.ready ? live.ready_id === "builtin" ? "\u6B63\u5728\u7528\u5185\u7F6E\u6D4F\u89C8\u5668\u8BFB\u53D6\u6296\u97F3\u6570\u636E\uFF08\u8303\u56F4\uFF1A".concat(rangeTxt, "\uFF09\u2026\n\u6D4F\u89C8\u5668\u7A97\u53E3\u53EF\u4EE5\u6700\u5C0F\u5316\uFF0C\u8BFB\u53D6\u5728\u540E\u53F0\u7EE7\u7EED\uFF0C\u4E0D\u7528\u76EF\u7740\u5B83") : "\u6B63\u5728\u8FDE\u63A5\u4F60\u7684 ".concat(label, "\uFF0C\u8BFB\u53D6\u6296\u97F3\u6570\u636E\uFF08\u8303\u56F4\uFF1A").concat(rangeTxt, "\uFF09\u2026\n\uFF08\u6296\u97F3\u6807\u7B7E\u9875\u4E00\u8DD1\u8D77\u6765\u5C31\u4F1A\u81EA\u52A8\u5207\u56DE\u672C\u9875\uFF0C\u5269\u4E0B\u7684\u8BFB\u53D6\u5728\u540E\u53F0\u7EE7\u7EED\uFF0C\u4E0D\u7528\u76EF\u7740\u5B83\uFF09") : "\u672C\u673A\u6CA1\u6709\u53EF\u9A71\u52A8\u7684\u6D4F\u89C8\u5668\uFF0C\u6B63\u5728\u51C6\u5907\u5185\u7F6E\u6D4F\u89C8\u5668\uFF08\u8303\u56F4\uFF1A".concat(rangeTxt, "\uFF09\u2026\n\u7B2C\u4E00\u6B21\u4F1A\u89E3\u538B\u7EA6 80MB\uFF0C\u51E0\u5341\u79D2\u5C31\u597D"), true);
            decided = false;
            dyBusy = true;
            stopProg = startProgress(p, {
              cancel: true
            }); // 采集中显示「取消采集」
            _context36.p = 14;
            _context36.n = 15;
            return fetch(API + "/api/douyin/live/collect", {
              method: "POST",
              headers: {
                "Content-Type": "application/json"
              },
              body: JSON.stringify({
                browser: live.ready_id || "",
                days: days
              })
            });
          case 15:
            r = _context36.v;
            _context36.n = 16;
            return r.json();
          case 16:
            d = _context36.v;
            p.classList.remove("typing");
            if (!d.ok) {
              _context36.n = 18;
              break;
            }
            // 把三类来源各自采到多少条摆出来：用户才能确认「时间范围真的生效了」
            c = d.counts || {};
            bits = [];
            if (c.history) bits.push("\u6D4F\u89C8 ".concat(c.history));
            bits.push(c.liked ? "\u70B9\u8D5E ".concat(c.liked) : "点赞 0");
            if (d.favorite_unsupported) {
              bits.push("收藏 0");
            } else {
              bits.push(c.favorite ? "\u6536\u85CF ".concat(c.favorite) : "收藏 0");
            }
            if (!d.cancelled) {
              _context36.n = 17;
              break;
            }
            // 中途取消：已经翻到的部分照常入库，别让用户以为白等了
            p.classList.remove("typing");
            p.textContent = "\u5DF2\u53D6\u6D88\u91C7\u96C6\uFF0C\u4FDD\u7559\u5DF2\u8BFB\u5230\u7684\u90E8\u5206\uFF1A".concat(bits.join(" · "), "\u3002\n") + "想要完整范围可以重新采一次（换更小的范围会快很多）。";
            cprogDone("已取消采集", "".concat(bits.join(" · "), "\uFF0C\u5DF2\u91C7\u5230\u7684\u6570\u636E\u5DF2\u4FDD\u7559"));
            returnToApp();
            applyImported(d, "抖音浏览器采集");
            return _context36.a(2);
          case 17:
            // 只报结果和下一步；翻页停止原因、时间口径这些实现细节不往界面上堆
            p.textContent = "\u5DF2\u8BFB\u5230\u6296\u97F3\u6570\u636E\uFF08".concat(rangeTxt, "\uFF09\uFF1A").concat(bits.join(" · "), "\u3002") + (d.favorite_unsupported ? "\n收藏这次没采集到，其余数据不受影响。" : "") + "\n\u6B63\u5728\u89E3\u6790\u2026\uFF08\u6D4F\u89C8\u5668\u5DF2\u81EA\u52A8\u5207\u56DE\u672C\u9875\uFF09";
            cprogDone("抖音采集完成", "".concat(bits.join(" · "), "\uFF0C\u8017\u65F6 ").concat(d.elapsed ? d.elapsed + "s" : "-", "\uFF0C\u5DF2\u5207\u56DE\u672C\u9875"));
            returnToApp();
            applyImported(d, "抖音浏览器采集");
            return _context36.a(2);
          case 18:
            emsg = String(d.error || "未知原因");
            if (!d.need_login) {
              _context36.n = 20;
              break;
            }
            if (!(d.via === "builtin")) {
              _context36.n = 19;
              break;
            }
            // 内置浏览器还没登录：直接把扫码窗口摆出来，扫完自动接着采。
            p.textContent = "抖音还没登录。我已经把内置浏览器打开了 —— " + "用手机抖音扫一下窗口里的二维码，扫完这里会自动开始采集。";
            cprogError("等待扫码登录", "手机抖音扫窗口里的二维码，扫完会自动继续");
            dyOpenBundled(days);
            return _context36.a(2);
          case 19:
            // 登录是唯一硬前置：直接把「在 IE 里登录抖音」的入口摆出来（不自动开窗口，
            // 由用户点一下按钮再跳转），采到真数据之前绝不降级成示例数据。
            p.textContent = d.via === "ie_cookie" ? "抖音还没登录。这台机器只有 IE 也照样能采 —— 点下面弹窗里的按钮，" + "我在 IE 里打开抖音，你登录一次（扫码或密码都行），回来确认一下就开始采集。" : "\u6296\u97F3\u8FD8\u6CA1\u767B\u5F55\u3002\u70B9\u4E0B\u9762\u5F39\u7A97\u91CC\u7684\u6309\u94AE\uFF0C\u5728 IE \u91CC\u767B\u5F55\u4E00\u6B21\uFF0C\u4E4B\u540E\u90FD\u4E0D\u7528\u518D\u767B\u5F55\u3002";
            cprogError("抖音还没登录", "点弹窗里的按钮，在 IE 里登录抖音后再继续");
            dyShowLogin(emsg, days);
            return _context36.a(2);
          case 20:
            if (!/调试会话|403|远程调试|DevToolsActivePort/i.test(emsg)) {
              _context36.n = 21;
              break;
            }
            p.textContent = "浏览器这边的调试授权失效了（后端重启、浏览器重启都会这样，不是数据问题）。\n\n" + "恢复只需一次：\n" + "① 地址栏输入 edge://inspect/#remote-debugging 回车\n" + "② 勾上「允许远程调试」\n" + "③ 回来再点一次「抖音」，选好时间范围\n\n" + "授权成功后，采集气泡里会写出「浏览 N 条 · 点赞 N 条」，看到数字才算真的采到了。\n\n原始提示：" + emsg;
            cprogError("需要重新授权浏览器", "edge://inspect 勾「允许远程调试」后，再点一次「抖音」");
            return _context36.a(2);
          case 21:
            if (!/非套接字|连接已关闭|10038|10054|10053|10060|连接断开|socket|handshake|还在进行|超时|timeout/i.test(emsg)) {
              _context36.n = 22;
              break;
            }
            p.textContent = "读取时和浏览器的通信卡住了（多半是抖音页面刚打开还没醒，程序已自动重试过一次）。\n\n" + "再点一次「抖音」就好，不用重新授权、也不用换浏览器。\n\n原始提示：" + emsg;
            cprogError("浏览器响应超时", "再点「重试」即可，不用重新授权", {
              retry: function retry() {
                return douyinStart(days);
              }
            });
            returnToApp();
            return _context36.a(2);
          case 22:
            p.textContent = "自动读取没成功：" + emsg + "\n\n下面给你两条备用路径，随便选一条都能拿到数据。";
            cprogError("自动读取没成功", emsg.slice(0, 90), {
              retry: function retry() {
                return douyinStart(days);
              }
            });
            returnToApp();
            _context36.n = 24;
            break;
          case 23:
            _context36.p = 23;
            _t43 = _context36.v;
            p.classList.remove("typing");
            p.textContent = "连接浏览器失败：" + _t43 + "\n下面给你备用路径。";
            cprogError("连接浏览器失败", String(_t43).slice(0, 90), {
              retry: function retry() {
                return douyinStart(days);
              }
            });
            returnToApp();
          case 24:
            _context36.p = 24;
            dyBusy = false;
            stopProg();
            return _context36.f(24);
          case 25:
            if (!decided) {/* 继续走兜底 */}
          case 26:
            // 走到这里只有一个原因：连 /api/douyin/live/status 都拿不到，采集根本没发出去。
            // 出口仍然只有「登录」—— 绝不摆「用示例数据」，那份数据和用户账号无关。
            dyShowLogin("这次采集没启动起来（读不到浏览器状态）。先重试一次；也可以在 IE 里登录一次抖音，我直接读登录态取数据。", days);
            pushMsg("agent", "这次采集没启动起来（读不到浏览器状态，多半是后端刚好在忙）。\n" + "点弹窗里的按钮重试；或者直接在 IE 里登录一次抖音 —— 登录后我读 IE 的登录态去取数据，不装任何东西。");
          case 27:
            return _context36.a(2);
        }
      }, _callee36, null, [[14, 23, 24, 25], [9, 11], [3, 5]]);
    }));
    return _douyinStart.apply(this, arguments);
  }
  douyinBtn.addEventListener("click", function () {
    if (!checkPrivacy()) return;
    douyinBtn.classList.add("active");
    biliBtn.classList.remove("active");
    openRangeModal("dy");
  });
  biliGoDy.addEventListener("click", /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee14() {
    var days;
    return _regenerator().w(function (_context14) {
      while (1) switch (_context14.n) {
        case 0:
          closeBiliModal();
          _context14.n = 1;
          return discardPreviousData();
        case 1:
          days = biliDays;
          $("dyRangeHint").textContent = "采集" + biliDaysLabel();
          douyinStart(days);
        case 2:
          return _context14.a(2);
      }
    }, _callee14);
  })));
  if (dyCancel) {
    dyCancel.addEventListener("click", function () {
      dyClose();
      fetch(API + "/api/douyin/login/cancel", {
        method: "POST"
      }).catch(function () {});
    });
  }

  /* 不装插件的备用路径：把采集脚本复制到剪贴板，用户粘到抖音页控制台 */
  if (dyAltToggle) {
    dyAltToggle.addEventListener("click", function () {
      dyAltBody.hidden = !dyAltBody.hidden;
      dyAltToggle.textContent = dyAltBody.hidden ? "没装插件？点这里用另一条路" : "收起";
    });
  }
  if (dyCopy) {
    dyCopy.addEventListener("click", /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee15() {
      var btn, old, r, text, copied, ta, _t15, _t16, _t17, _t18;
      return _regenerator().w(function (_context15) {
        while (1) switch (_context15.p = _context15.n) {
          case 0:
            btn = dyCopy;
            old = btn.textContent;
            btn.disabled = true;
            btn.textContent = "正在准备…";
            _context15.p = 1;
            _context15.n = 2;
            return fetch((ONLINE ? API : "") + "/douyin_console.js", {
              cache: "no-store"
            });
          case 2:
            r = _context15.v;
            if (r.ok) {
              _context15.n = 3;
              break;
            }
            throw new Error("HTTP " + r.status);
          case 3:
            _t15 = "window.__MW_DAYS__ = " + biliDays + ";\n";
            _context15.n = 4;
            return r.text();
          case 4:
            _t16 = _context15.v;
            text = _t15 + _t16;
            copied = false;
            _context15.p = 5;
            _context15.n = 6;
            return navigator.clipboard.writeText(text);
          case 6:
            copied = true;
            _context15.n = 8;
            break;
          case 7:
            _context15.p = 7;
            _t17 = _context15.v;
            // 非 https 或没有剪贴板权限 → 退回选中文本让用户手动复制
            ta = document.createElement("textarea");
            ta.value = text;
            ta.style.cssText = "position:fixed;left:-9999px;top:0";
            document.body.appendChild(ta);
            ta.select();
            copied = document.execCommand("copy");
            ta.remove();
          case 8:
            btn.textContent = copied ? "已复制 ✓" : "复制失败，请手动选中";
            dyCopyNote.textContent = copied ? "去抖音页面按 Ctrl+V 回车，二维码会自动回到这个弹窗。" : "自动复制被浏览器拦了，请打开 http://127.0.0.1:8000/douyin_console.js 手动全选复制。";
            _context15.n = 10;
            break;
          case 9:
            _context15.p = 9;
            _t18 = _context15.v;
            btn.textContent = "复制失败";
            dyCopyNote.textContent = "拿不到脚本：" + _t18 + "。可以直接打开 http://127.0.0.1:8000/douyin_console.js 复制。";
          case 10:
            setTimeout(function () {
              btn.disabled = false;
              btn.textContent = old;
            }, 2600);
          case 11:
            return _context15.a(2);
        }
      }, _callee15, null, [[5, 7], [1, 9]]);
    })));
  }
  /* ================= 导入任意平台的观看记录 ================= */
  function importStats(d) {
    var bits = ["".concat(d.count, " \u6761\u8BB0\u5F55")];
    if (d.span) bits.push("\u8DE8\u5EA6 ".concat(d.span));
    if (d.categories) bits.push("".concat(d.categories, " \u4E2A\u5206\u7C7B"));
    if (d.platforms && d.platforms.length) bits.push("\u5E73\u53F0 ".concat(d.platforms.join("/")));
    return bits.join(" · ");
  }

  /* 数据就绪后的统一收尾：扫码采集和文件导入共用，保证两条入口体验一致 */
  function applyImported(d, sourceLabel) {
    currentSample = "imported";
    lastImportedLabel = sourceLabel || "导入的记录";
    dataReady = true;
    analyzed = false;
    el.statusText.textContent = (sourceLabel || "导入") + "数据就绪";
    [el.biliBtn, el.douyinBtn].forEach(function (b) {
      return b && b.classList.remove("active");
    });
    var warn = d.warnings && d.warnings.length ? "\n\n" + d.warnings.map(function (w) {
      return "说明：" + w;
    }).join("\n") : "";
    pushMsg("agent", "".concat(sourceLabel || "导入", "\u6210\u529F\uFF1A").concat(importStats(d), "\u3002") + (d.category_preview && d.category_preview.length ? "\n\u5206\u7C7B\uFF1A".concat(d.category_preview.join("、")) : "") + warn + (agentMode ? "\n\n" + AGENT_TALK.imported : "\n\n点「开始检测」出报告；想让结论更贴合你，也可以先在对话里说一句现在的状态。"));
    updateStartState();
    afterDataReady(); // 对话模式：导完记录自动接着刚才那句跑（手动模式内部直接 return）
  }
  if (el.skipIntake) {
    el.skipIntake.addEventListener("click", function () {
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
    var card = document.createElement("div");
    card.className = "step-card";
    card.innerHTML = "<div class=\"step-node\"></div><div class=\"step-head\"><span class=\"step-name\"></span><span class=\"step-tool\"></span><span class=\"step-state\"></span></div><div class=\"step-desc\"></div>";
    el.timeline.appendChild(card);
    requestAnimationFrame(function () {
      return card.classList.add("enter");
    });
    var set = function set(cls) {
      return card.classList.remove("step-running", "step-done", "step-error") || card.classList.add(cls);
    };
    var api = {
      setInfo: function setInfo(n, t, d) {
        card.querySelector(".step-name").textContent = n;
        card.querySelector(".step-tool").textContent = t;
        card.querySelector(".step-desc").textContent = d;
      },
      setState: function setState(s, txt) {
        card.querySelector(".step-state").textContent = txt;
        set("step-" + s);
        return card;
      },
      addData: function addData(json, cls) {
        var d = document.createElement("div");
        d.className = "step-data" + (cls ? " " + cls : "");
        d.textContent = json;
        card.appendChild(d);
      }
    };
    api.setInfo(name, tool, desc);
    return api;
  }
  function pushMsg(who, text, typing) {
    var wrap = document.createElement("div");
    wrap.className = "msg " + who;
    wrap.innerHTML = "<div class=\"msg-avatar\">".concat(who === "user" ? "你" : "BW", "</div><div class=\"msg-body\"><div class=\"msg-name\">").concat(who === "user" ? "你" : "Viewsprouter", "</div><p></p></div>");
    var pEl = wrap.querySelector("p");
    pEl.textContent = typing ? "思考中" : text;
    if (typing) pEl.classList.add("typing");
    el.chatLog.appendChild(wrap);
    el.chatLog.scrollTop = el.chatLog.scrollHeight;
    return pEl;
  }

  /* 统一的二次确认弹窗：返回 Promise<boolean> */
  function askConfirm(message, opts) {
    opts = opts || {};
    return new Promise(function (resolve) {
      var mask = $("confirmMask");
      if (!mask) {
        resolve(window.confirm(message));
        return;
      }
      $("confirmTitle").textContent = opts.title || "需要你确认";
      $("confirmBody").textContent = message;
      $("confirmYes").textContent = opts.yes || "同意";
      $("confirmNo").textContent = opts.no || "取消";
      mask.hidden = false;
      var finish = function finish(v) {
        mask.hidden = true;
        $("confirmYes").onclick = null;
        $("confirmNo").onclick = null;
        resolve(v);
      };
      $("confirmYes").onclick = function () {
        return finish(true);
      };
      $("confirmNo").onclick = function () {
        return finish(false);
      };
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
  var TOOL_NAMES = {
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
    finish: ["完成", ""]
  };

  /* 把检测前对话里用户说过的话压成任务原话，交给主循环自行理解 */
  /* 对话模式：一句话直接进主循环，不再先「了解你」问诊、再另起一个任务 */
  /* 「抖音采集 / 采集B站」是明确动作：即使本机已有别的平台数据，也要重新采指定平台。
     普通提到平台名（如「多给点抖音的资源」）不算，避免把追问误判成重新采集。 */
  var COLLECT_INTENT = /(采集|收集|抓取|抓|读取)(?:一下|一次|一遍)?\s*(抖音|douyin|b站|哔哩哔哩|bilibili)|(抖音|douyin|b站|哔哩哔哩|bilibili)\s*(采集|收集|抓取|抓|读取)/i;
  function collectTargetOf(text) {
    var m = String(text || "").match(COLLECT_INTENT);
    if (!m) return "";
    return /抖音|douyin/i.test(m[0]) ? "douyin" : "bilibili";
  }
  function agentSend(_x7) {
    return _agentSend.apply(this, arguments);
  }
  function _agentSend() {
    _agentSend = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee37(text) {
      var forcePlatform, brief, NEW_ANALYSIS, isFollowup;
      return _regenerator().w(function (_context37) {
        while (1) switch (_context37.n) {
          case 0:
            pushMsg("user", text);
            agentHistory.push({
              role: "user",
              content: text
            });
            currentTaskText = text;
            if (!running) {
              _context37.n = 1;
              break;
            }
            pushMsg("agent", AGENT_TALK.busy);
            return _context37.a(2);
          case 1:
            forcePlatform = collectTargetOf(text);
            if (forcePlatform) {
              // 不让上一轮的平台/数据状态继续冒充这一轮的数据源
              currentSample = forcePlatform;
              dataReady = false;
              lastImportedLabel = "";
              [el.biliBtn, el.douyinBtn].forEach(function (b) {
                if (b) b.classList.remove("active");
              });
            }
            if (dataReady) {
              _context37.n = 4;
              break;
            }
            // 以前这里直接 return，把话说成「我先等你采一次」再挂一张按钮卡——
            // 结果是模型压根没收到这句话，用户还得自己手点。
            // 现在放开：允许没有数据就提交，主循环会先调 collect_bilibili 自己采。
            // 采集失败时后端会回一条失败步骤，这里再补一张手动卡兜底（手动模式也还在）。
            pendingAgentTask = "";
            if (!agentMode) {
              _context37.n = 3;
              break;
            }
            // 兜底：万一自动采集失败，用户点下面那张手动卡采完后，还能接着这句续跑
            queueAgentTask(text);
            _context37.n = 2;
            return runLive(false, true);
          case 2:
            return _context37.a(2);
          case 3:
            queueAgentTask(text);
            brief = text.length > 24 ? text.slice(0, 24) + "…" : text;
            pushMsg("agent", AGENT_TALK.needData(brief));
            pushCard("action", {});
            return _context37.a(2);
          case 4:
            pendingAgentTask = "";
            // 有报告、且这句话不是「重新检测/换一批」时，按报告追问处理：
            // 后端会基于那份报告的真实数据回答，而不是重跑一遍检测。
            NEW_ANALYSIS = /重新检测|重新分析|再检测|再分析|再出一份|再生成一份|重新生成|换一批|换一组|重做|从头|重新来/;
            isFollowup = !!(lastReportId && !NEW_ANALYSIS.test(text));
            _context37.n = 5;
            return runLive(isFollowup);
          case 5:
            return _context37.a(2);
        }
      }, _callee37);
    }));
    return _agentSend.apply(this, arguments);
  }
  function buildTaskText() {
    if (agentMode && currentTaskText) return currentTaskText;
    var said = intakeHistory.filter(function (m) {
      return m.role === "user";
    }).map(function (m) {
      return m.content;
    });
    return said.slice(-3).join("；");
  }

  /* 把检测前的对话压成一句「用户自述」，写进报告与画像 */
  function buildIdentity() {
    if (agentMode) {
      var said = agentHistory.filter(function (m) {
        return m.role === "user";
      }).map(function (m) {
        return m.content;
      });
      return said.length ? "用户自述：" + said.slice(-3).join("；") : "匿名用户";
    }
    if (!intakeAnswers.length) return skippedIntake ? "匿名用户（跳过自述）" : "匿名用户";
    var parts = [];
    if (intakeAnswers[0]) parts.push("\u73B0\u72B6\u81EA\u8BC4\uFF1A".concat(intakeAnswers[0]));
    if (intakeAnswers[1]) parts.push("\u671F\u671B\u76EE\u6807\uFF1A".concat(intakeAnswers[1]));
    if (intakeAnswers[2]) parts.push("\u8865\u5145\uFF1A".concat(intakeAnswers[2]));
    return parts.join("；");
  }

  /* ============ 长任务兜底：报告落盘后自动接回 ============
     search_resources 这一步要联网抓十几个方向，期间后端不推任何 step 事件，
     进度条停在 64% 看着像死机；用户一刷新，SSE 断了，界面回到起点，
     但后台线程其实还在跑，报告仍会生成。这里做两件事：
       ① 等待期间持续更新文案与百分比，让人知道没死、别刷新
       ② 报告一旦落盘（/api/reports 查到新文件）就自动接回显示，刷新也不白跑 */
  var reportWatchTimer = null;
  function stopReportWatch() {
    if (reportWatchTimer) {
      clearInterval(reportWatchTimer);
      reportWatchTimer = null;
    }
  }
  function clearPendingTask() {
    try {
      sessionStorage.removeItem("mb_pending");
    } catch (e) {}
  }
  function startReportWatch(startedAt, recovering) {
    stopReportWatch();
    var ticks = 0;
    var tick = /*#__PURE__*/function () {
      var _tick = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee16() {
        var sec, onHunt, d, fresh, h, _t19;
        return _regenerator().w(function (_context16) {
          while (1) switch (_context16.p = _context16.n) {
            case 0:
              ticks++;
              sec = ticks * 5; // 前四步由 step_end 自己报进度；从第五步（联网抓资源）起才接管文案
              onHunt = recovering || parseInt(el.stepCount.textContent, 10) >= 4;
              if (el.cprog && !el.cprog.hidden && onHunt && !el.cprog.classList.contains("is-error")) {
                cprogSet(Math.min(88, 64 + Math.floor(sec / 3)), recovering ? "\u4E0A\u6B21\u68C0\u6D4B\u8FD8\u5728\u540E\u53F0\u8DD1 \xB7 \u5DF2\u7B49\u5F85 ".concat(sec, " \u79D2\uFF0C\u62A5\u544A\u51FA\u6765\u4F1A\u81EA\u52A8\u663E\u793A") : "\u6B63\u5728\u8054\u7F51\u6293\u7834\u8327\u8D44\u6E90 \xB7 \u5DF2\u7B49\u5F85 ".concat(sec, " \u79D2\uFF08\u7EA6 1\u20132 \u5206\u949F\uFF0C\u8BF7\u52FF\u5237\u65B0\uFF09"), recovering ? "正在接回上次的检测" : "正在执行任务");
              }
              if (!(ticks > 120)) {
                _context16.n = 1;
                break;
              }
              stopReportWatch();
              clearPendingTask();
              return _context16.a(2);
            case 1:
              _context16.p = 1;
              _context16.n = 2;
              return fetch(withSid(API + "/api/reports"), {
                cache: "no-store"
              }).then(function (r) {
                return r.json();
              });
            case 2:
              d = _context16.v;
              fresh = (d && d.items || []).find(function (x) {
                return (x.mtime || 0) >= startedAt;
              });
              if (!(!fresh || !fresh.rid)) {
                _context16.n = 3;
                break;
              }
              return _context16.a(2);
            case 3:
              stopReportWatch();
              clearPendingTask();
              // SSE 还连着就等 done 事件按原流程收尾；只有断线/刷新才由这里接回
              if (!(!recovering || lastReportId === fresh.rid)) {
                _context16.n = 4;
                break;
              }
              return _context16.a(2);
            case 4:
              if (agentMode) {
                lastReportId = fresh.rid;
                openDrawer(fresh.rid); // 接回的报告同样自动打开
              } else {
                showReport(fresh.rid);
              }
              loadReportHistory(fresh.rid);
              cprogDone("检测完成", "报告已生成，已自动接回显示");
              pushMsg("agent", agentMode ? "上次的检测已经跑完，报告已自动打开，卡片贴在对话最下面。" : "上次的检测已经跑完，报告已自动接回显示。");
              // 产物卡最后贴，保证排在对话流最下面
              if (agentMode) {
                pushCard("artifact", {
                  rid: fresh.rid,
                  title: "信息茧房检测报告",
                  subtitle: "已自动接回 · 点击查看",
                  word_url: "/api/report/" + fresh.rid + ".docx"
                });
                h = $("drawerHandle");
                if (h) h.hidden = true;
              }
              analyzed = true;
              if (el.sendBtn) el.sendBtn.disabled = false;
              setRunning(false);
              setPhase("done");
              el.startHint.textContent = "已完成，可以就报告提问";
              _context16.n = 6;
              break;
            case 5:
              _context16.p = 5;
              _t19 = _context16.v;
            case 6:
              return _context16.a(2);
          }
        }, _callee16, null, [[1, 5]]);
      }));
      function tick() {
        return _tick.apply(this, arguments);
      }
      return tick;
    }();
    reportWatchTimer = setInterval(tick, 5000);
    tick();
  }
  function restorePendingReport() {
    if (!ONLINE) return;
    var p = null;
    try {
      p = JSON.parse(sessionStorage.getItem("mb_pending") || "null");
    } catch (e) {
      return;
    }
    if (!p || !p.startedAt) return;
    if (Date.now() / 1000 - p.startedAt > 15 * 60) {
      clearPendingTask();
      return;
    }
    cprogShow("正在接回上次的检测", agentMode ? "报告会以文件卡接回，不用重新发起" : "报告生成后会自动显示，请勿重复点「开始检测」");
    pushMsg("agent", agentMode ? AGENT_TALK.restorePending : "检测到上次未完成的检测：后台仍在跑，报告生成后会自动接回显示，不用重新点开始。");
    startReportWatch(p.startedAt, true);
  }

  /* ================= LIVE 模式（SSE 接后端） ================= */
  var currentRunIsFollowup = false;
  /* allowNoData：对话模式下本机还没观看记录也允许提交——主循环会先调
     collect_bilibili 自己采一次。手动模式不传，仍然走「先选数据源」的老路。 */
  /* ================= 数据来源兜底：内置示例数据 =================
     为什么要有这条路：自动采集要靠 CDP 驱动用户自己的 Edge/Chrome。
     机器上只有 IE（或没开远程调试）时，采集永远成功不了——以前的表现就是
     进度条停在 0%、对话停在「我先自己去采一次」，验收现场直接卡死。
     这里给一个一键入口：把安装包里的示例数据入库，走和「导入 CSV」完全相同的
     后端链路（_ingest），之后的检测/报告和真实数据一模一样。
     界面上明确写「示例数据」，不冒充用户本人的观看记录。 */
  var demoLoading = false;
  var mirrorStopFn = null; // runLive 里那个「停进度镜像」的函数，兜底面板要能叫停它
  var activeStream = null; // 当前事件流（IE11 下是轮询版），兜底时要能关掉

  function showDataFallback(reason, plat) {
    stopMirrorSafe();
    // 这一轮其实已经没救了（采集根本起不来），把运行态收干净，
    // 否则后面的示例数据传进来会因为 running=true 被 runLive 直接挡回。
    try {
      if (activeStream && typeof activeStream.close === "function") activeStream.close();
    } catch (e) {}
    activeStream = null;
    try {
      clearPendingTask();
    } catch (e) {}
    try {
      stopReportWatch();
    } catch (e) {}
    setRunning(false);
    setPhase("intake");
    cprogActions({});
    var isDy = plat === "douyin";
    // 抖音不给「示例数据」这个出口：那份数据和用户账号无关，拿它出报告等于骗人。
    cprogError("这次采集没成功", reason || "采集没有开始，换一条路也能出报告", isDy ? {
      retry: function retry() {
        return douyinStart(0);
      }
    } : {
      retry: function retry() {
        return runLive(false);
      },
      demo: true
    });
    pushDataCard(reason, plat);
    el.startHint.textContent = isDy ? "在 IE 里登录抖音，然后重试" : "可以登录 IE / 用示例数据 / 导入文件";
  }

  /* 进度条下面再放一张卡：三个出口都写成按钮，用户不用去左栏找 */
  function removeDataCard() {
    var c = document.querySelector("[data-vp-datacard]");
    if (c && c.parentNode) c.parentNode.removeChild(c);
  }

  /* 只是「提醒可以换条路」，不终止当前任务：模型慢的时候可能马上就好了 */
  function armDataFallback(reason, plat) {
    if (dataReady) return;
    var isDy = plat === "douyin";
    pushDataCard(reason, plat);
    if (el.cprog && !el.cprog.hidden) {
      cprogActions(isDy ? {
        cancel: true
      } : {
        cancel: true,
        demo: true
      });
      if (el.cprogDetail) {
        el.cprogDetail.textContent = isDy ? "还没开始采集：可以继续等，也可以点右下角「取消」后去 IE 里登录抖音" : "还没开始采集：可以继续等，也可以点右下角「用示例数据继续」";
      }
    }
  }

  /* ── 「只有 IE」这条路的正解 ─────────────────────────────────────────
     采集不需要浏览器自动化：IE 里登录过 B站/抖音，SESSDATA / sessionid 就落在 IE
     自己的 cookie 库里，后端读出来直接请求接口即可。所以这里只做两件事：
       ① 用 IE 打开登录页；② 用户登录完点确认，后端读 cookie 验证。
     全程不装软件、不开远程调试、不用换浏览器。 */
  var ieLoginReady = false; // IE cookie 库里是否已有 B站 登录态
  function beginIeLogin(_x8, _x9) {
    return _beginIeLogin.apply(this, arguments);
  }
  function _beginIeLogin() {
    _beginIeLogin = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee38(btn, plat) {
      var isDy, who, home, r, d, _t44;
      return _regenerator().w(function (_context38) {
        while (1) switch (_context38.p = _context38.n) {
          case 0:
            isDy = plat === "douyin";
            who = isDy ? "抖音" : "B站";
            home = isDy ? "douyin.com" : "passport.bilibili.com";
            btn.disabled = true;
            btn.textContent = "正在打开 IE…";
            _context38.p = 1;
            _context38.n = 2;
            return httpJSON("POST", API + "/api/ie-login/open", {
              session_id: agentSessionId,
              platform: isDy ? "douyin" : "bilibili"
            }, 15000);
          case 2:
            r = _context38.v;
            d = r && r.data || {};
            if (!(!r || !r.ok || !d.ok)) {
              _context38.n = 3;
              break;
            }
            throw new Error(d.error || "打开 IE 失败");
          case 3:
            pushMsg("agent", "已经在 IE 里打开了" + who + "。\n" + "用你的账号登录（扫码或密码都行），登录后能看到自己的头像/昵称就说明好了，" + "然后回到这里点「我登录好了，开始采集」。\n" + "登录态会留在 IE 自己那里，我只是读一下，不会上传、不碰密码。");
            btn.disabled = false;
            btn.textContent = "我登录好了，开始采集 →";
            btn.onclick = function () {
              return confirmIeLogin(btn, plat);
            };
            _context38.n = 5;
            break;
          case 4:
            _context38.p = 4;
            _t44 = _context38.v;
            btn.disabled = false;
            btn.textContent = "在 IE 里登录" + who + "（只需一次）";
            pushMsg("agent", "没能自动打开 IE：" + (_t44 && _t44.message ? _t44.message : _t44) + "\n手动打开 IE 访问 " + home + " 登录一次，回来再点这个按钮就行。");
          case 5:
            return _context38.a(2);
        }
      }, _callee38, null, [[1, 4]]);
    }));
    return _beginIeLogin.apply(this, arguments);
  }
  function confirmIeLogin(_x0, _x1) {
    return _confirmIeLogin.apply(this, arguments);
  }
  function _confirmIeLogin() {
    _confirmIeLogin = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee39(btn, plat) {
      var isDy, who, r, d, _t45;
      return _regenerator().w(function (_context39) {
        while (1) switch (_context39.p = _context39.n) {
          case 0:
            isDy = plat === "douyin";
            who = isDy ? "抖音" : "B站";
            btn.disabled = true;
            btn.textContent = "正在确认登录态…";
            _context39.p = 1;
            _context39.n = 2;
            return httpJSON("GET", withSid(API + "/api/ie-login/check" + (isDy ? "?platform=douyin" : "")), null, 15000);
          case 2:
            r = _context39.v;
            d = r && r.data || {};
            if (!(d.ok && d.logged_in)) {
              _context39.n = 4;
              break;
            }
            if (!isDy) {
              _context39.n = 3;
              break;
            }
            removeDataCard();
            cprogDone("已取到 IE 登录态", "开始采集抖音记录…");
            pushMsg("agent", "登录态拿到了（读到 " + ((d.names || []).join("、") || "sessionid") + "），现在开始采集你的抖音记录。");
            setTimeout(function () {
              if (!dyBusy) douyinStart(0);
            }, 300);
            return _context39.a(2);
          case 3:
            ieLoginReady = true;
            removeDataCard();
            cprogDone("已取到 IE 登录态", "开始采集 B站 观看记录…");
            pushMsg("agent", "登录态拿到了（读到 " + ((d.names || []).join("、") || "SESSDATA") + "），现在开始采集你的观看记录。");
            setTimeout(function () {
              if (!running) runLive(false);
            }, 300);
            return _context39.a(2);
          case 4:
            btn.disabled = false;
            btn.textContent = "我登录好了，开始采集 →";
            pushMsg("agent", "还没读到登录态。按顺序确认三件事：\n" + "1）登录是在 **IE** 里做的（不是别的浏览器）；\n" + "2）登录后页面上能看到你的头像或昵称；\n" + "3）再点一次这个按钮。\n" + "如果还是不行，点「导入我的记录文件」也一样能出报告。");
            _context39.n = 6;
            break;
          case 5:
            _context39.p = 5;
            _t45 = _context39.v;
            btn.disabled = false;
            btn.textContent = "我登录好了，开始采集 →";
            pushMsg("agent", "检查登录态失败：" + (_t45 && _t45.message ? _t45.message : _t45) + "\n确认软件还在运行（那个黑色窗口别关）。");
          case 6:
            return _context39.a(2);
        }
      }, _callee39, null, [[1, 5]]);
    }));
    return _confirmIeLogin.apply(this, arguments);
  }
  function pushDataCard(reason, plat) {
    if (document.querySelector("[data-vp-datacard]")) return; // 只放一张，别刷屏
    var isDy = plat === "douyin";
    var who = isDy ? "抖音" : "B站";
    var ready = isDy ? false : ieLoginReady;
    var card = _acNode("div", "agent-card ac-action");
    card.setAttribute("data-vp-datacard", "1");
    card.appendChild(_acHead("需要数据", ready ? "已读到 IE 里的 " + who + " 登录态" : "用 IE 登录一次，就能采真实数据", ""));
    var why = _acNode("div", "ac-foot", (reason ? reason + " " : "") + (isDy ? "抖音只能走真实登录：在 IE 里登录一次，登录态就存在 IE 自己那儿，" + "读出来直接请求接口——不装软件、不开远程调试、不用换浏览器。" + "（这里不放示例数据：那份数据和你的账号无关，出了报告也是假的。）" : ready ? "点下面的按钮直接开始采集；也可以换成示例数据或你自己的记录文件：" : "只有 IE 也照样能采：在 IE 里登录过" + who + "，登录态就存在 IE 自己那儿，" + "读出来直接请求接口——不装软件、不开远程调试、不用换浏览器。"));
    card.appendChild(why);
    var acts = _acNode("div", "ac-actions");
    var ie = _acNode("button", "ac-btn", ready ? "用这份登录态开始采集 →" : "在 IE 里登录" + who + "（只需一次）");
    ie.type = "button";
    if (ready) {
      ie.onclick = function () {
        removeDataCard();
        runLive(false);
      };
    } else {
      ie.onclick = function () {
        return beginIeLogin(ie, isDy ? "douyin" : "bilibili");
      };
    }
    acts.appendChild(ie);
    if (!isDy) {
      var demo = _acNode("button", "ac-btn", "用内置示例数据继续 →");
      demo.type = "button";
      demo.onclick = function () {
        loadDemoData("cocoon");
      };
      acts.appendChild(demo);
    }
    var imp = _acNode("button", "ac-btn", "导入我的记录文件");
    imp.type = "button";
    imp.onclick = function () {
      if (el.fileInput) el.fileInput.click();
    };
    acts.appendChild(imp);
    var retry = _acNode("button", "ac-btn", "再试一次采集");
    retry.type = "button";
    retry.onclick = function () {
      var c = document.querySelector("[data-vp-datacard]");
      if (c && c.parentNode) c.parentNode.removeChild(c);
      if (isDy) {
        douyinStart(0);
      } else {
        runLive(false);
      }
    };
    acts.appendChild(retry);
    card.appendChild(acts);
    el.chatLog.appendChild(card);
    el.chatLog.scrollTop = el.chatLog.scrollHeight;
  }
  function stopMirrorSafe() {
    if (typeof mirrorStopFn === "function") {
      try {
        mirrorStopFn();
      } catch (e) {}
      mirrorStopFn = null;
    }
  }
  function loadDemoData(_x10) {
    return _loadDemoData.apply(this, arguments);
  }
  function _loadDemoData() {
    _loadDemoData = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee40(kind) {
      var btns, r, d, msg, _t46;
      return _regenerator().w(function (_context40) {
        while (1) switch (_context40.p = _context40.n) {
          case 0:
            if (!demoLoading) {
              _context40.n = 1;
              break;
            }
            return _context40.a(2, false);
          case 1:
            demoLoading = true;
            btns = document.querySelectorAll("[data-vp-datacard] .ac-btn, #cprogDemoBtn");
            Array.prototype.forEach.call(btns, function (b) {
              b.disabled = true;
            });
            _context40.p = 2;
            _context40.n = 3;
            return httpJSON("POST", API + "/api/demo/load", {
              session_id: agentSessionId,
              kind: kind || "cocoon"
            }, 30000);
          case 3:
            r = _context40.v;
            d = r && r.data || {};
            if (!(!r || !r.ok || !d.ok)) {
              _context40.n = 4;
              break;
            }
            msg = d && (d.error || d.message) || "\u793A\u4F8B\u6570\u636E\u8F7D\u5165\u5931\u8D25\uFF08HTTP ".concat(r ? r.status : "?", "\uFF09");
            pushMsg("agent", "示例数据没载进来：" + msg + "\n可以改用「导入我的记录文件」。");
            Array.prototype.forEach.call(document.querySelectorAll("[data-vp-datacard] .ac-btn, #cprogDemoBtn"), function (b) {
              b.disabled = false;
            });
            return _context40.a(2, false);
          case 4:
            dataReady = true;
            currentSample = d.sample || "imported";
            lastImportedLabel = "内置示例数据（" + (d.count || 0) + " 条）";
            removeDataCard();
            updateStartState();
            cprogDone("示例数据已就绪", "\u5DF2\u8F7D\u5165 ".concat(d.count || 0, " \u6761\uFF08").concat(d.label || "内置示例", "\uFF09\uFF0C\u63A5\u7740\u5F00\u59CB\u5206\u6790"));
            pushMsg("agent", "\u597D\uFF0C\u5148\u4E0D\u7528\u6D4F\u89C8\u5668\u4E86\u2014\u2014\u5DF2\u8F7D\u5165\u5185\u7F6E\u793A\u4F8B\u6570\u636E\uFF1A".concat(d.count || 0, " \u6761").concat(d.span ? "，跨度 " + d.span : "", "\u3002") + "\n\u8FD9\u6279\u6570\u636E\u662F\u968F\u5B89\u88C5\u5305\u4E00\u8D77\u53D1\u7684\u6F14\u793A\u6837\u672C\uFF08\u4E0D\u662F\u4ECE\u4F60\u8D26\u53F7\u91C7\u7684\uFF09\uFF0C\u7528\u6765\u628A\u68C0\u6D4B\u548C\u62A5\u544A\u8DD1\u901A\uFF1B" + "\u771F\u5B9E\u6570\u636E\u53EF\u4EE5\u5728\u5DE6\u680F\u300C\u5BFC\u5165\u8BB0\u5F55\u300D\u91CC\u6362\u6210\u4F60\u81EA\u5DF1\u7684 CSV\u3002\n\u73B0\u5728\u5F00\u59CB\u5206\u6790\u3002");
            setTimeout(function () {
              if (!running) runLive(false);
            }, 600);
            return _context40.a(2, true);
          case 5:
            _context40.p = 5;
            _t46 = _context40.v;
            pushMsg("agent", "示例数据载入失败：" + (_t46 && _t46.message ? _t46.message : _t46) + "\n确认软件还在运行（那个黑色窗口别关），再试一次。");
            Array.prototype.forEach.call(document.querySelectorAll("[data-vp-datacard] .ac-btn, #cprogDemoBtn"), function (b) {
              b.disabled = false;
            });
            return _context40.a(2, false);
          case 6:
            _context40.p = 6;
            demoLoading = false;
            return _context40.f(6);
          case 7:
            return _context40.a(2);
        }
      }, _callee40, null, [[2, 5, 6, 7]]);
    }));
    return _loadDemoData.apply(this, arguments);
  }
  function runLive(_x11, _x12) {
    return _runLive.apply(this, arguments);
  }
  function _runLive() {
    _runLive = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee44(isFollowup, allowNoData) {
      var identity, mirrorTimer, stopMirror, willCollect, stallTicks, stallShown, SRC_LABEL, srcTxt, resp, _sub, _yield$resp$json, task_id, startedAt, es, stepCount, t0, lastArtifactRid, pendingArtifact, _t48;
      return _regenerator().w(function (_context44) {
        while (1) switch (_context44.p = _context44.n) {
          case 0:
            if (!running) {
              _context44.n = 1;
              break;
            }
            return _context44.a(2);
          case 1:
            currentRunIsFollowup = !!isFollowup;
            stopReportWatch();
            clearPendingTask(); // 用户主动重开：取消上一次的「自动接回」
            if (!(!dataReady && !allowNoData)) {
              _context44.n = 2;
              break;
            }
            pushMsg("agent", agentMode ? AGENT_TALK.noData : "先选一个数据来源（左栏），再点「开始检测」。");
            return _context44.a(2);
          case 2:
            setRunning(true);
            analyzed = false;
            el.sendBtn.disabled = true;
            setPhase("running");
            if (!isFollowup) chatHistory = [];
            identity = buildIdentity();
            if (!agentMode) el.timeline.innerHTML = "";
            // 追问不生成新报告，别把右栏现有报告清成「分析进行中」，也别禁用下载按钮
            if (!isFollowup) {
              el.reportArea.innerHTML = "<div class=\"report-empty\"><div class=\"empty-line\"></div><p>".concat(agentMode ? "处理中…" : "分析进行中，报告即将生成…", "</p></div>");
              el.downloadBtn.disabled = true;
              if (el.downloadWordBtn) el.downloadWordBtn.disabled = true;
              [el.expandReportBtn, el.openReportBtn].forEach(function (b) {
                if (b) b.disabled = true;
              });
            }
            el.stepCount.textContent = "0 步";
            /* 对话模式下「没数据就开跑」时，模型正在后台采集（30–90 秒）。
               这段时间没有任何步骤事件，界面只有「运行中」——像卡住了。
               这里把 /api/collect/progress 的真实阶段镜像到进度条上（连浏览器→确认登录→逐页拉取→入库），
               采到数据（collect 步骤结束）就停；顺便把「取消采集」放出来，长任务得能叫停。 */
            mirrorTimer = null;
            stopMirror = function stopMirror() {
              if (mirrorTimer) {
                clearInterval(mirrorTimer);
                mirrorTimer = null;
              }
            };
            mirrorStopFn = stopMirror; // 兜底面板（showDataFallback）要能从外面叫停
            willCollect = !dataReady && agentMode;
            if (willCollect) {
              cprogShow("正在准备采集", "正在连上你的浏览器，采一次观看记录…", {
                cancel: true
              });
              /* 采集进度镜像 + 卡住兜底。
                 以前这里是「静默等」：模型在想第一步、或者采集压根没启动，界面就永远停在 0%，
                 用户只能判断成「卡死了」。现在做三件事：
                   ① 每 900ms 用原生 XHR 取真实阶段（不走 fetch，IE11 上更稳）；
                   ② 阶段为空时把「已等 N 秒」写出来，让等待可见；
                   ③ 超过 30 秒还没有任何阶段，直接给出「用内置示例数据 / 导入 / 重试」三个出口。 */
              stallTicks = 0;
              stallShown = false;
              mirrorTimer = setInterval(/*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee41() {
                var waited, r, d, pct, t, _t47;
                return _regenerator().w(function (_context41) {
                  while (1) switch (_context41.p = _context41.n) {
                    case 0:
                      if (!dataReady) {
                        _context41.n = 1;
                        break;
                      }
                      stopMirror();
                      return _context41.a(2);
                    case 1:
                      stallTicks++;
                      waited = Math.round(stallTicks * 900 / 1000);
                      _context41.p = 2;
                      _context41.n = 3;
                      return httpJSON("GET", API + "/api/collect/progress", null, 8000);
                    case 3:
                      r = _context41.v;
                      d = r && r.data || null;
                      if (!(d && d.stage === "error")) {
                        _context41.n = 4;
                        break;
                      }
                      // 后端明确判定采集做不成（例如本机只有 IE）：立刻停表，把出口摆出来
                      stopMirror();
                      showDataFallback(d.detail || "自动采集这台机器上用不了", d.platform || "");
                      return _context41.a(2);
                    case 4:
                      if (!(d && d.stage)) {
                        _context41.n = 5;
                        break;
                      }
                      stallTicks = 0;
                      removeDataCard(); // 真跑起来了就把「要不要换示例数据」那张卡撤掉
                      pct = Math.max(0, Math.min(100, d.pct || 0));
                      t = CP_STAGE[d.stage] || "正在采集观看记录";
                      cprogSet(pct, t + (d.detail ? " · " + d.detail : ""), "正在采集观看记录");
                      return _context41.a(2);
                    case 5:
                      // 阶段还是空的：模型正在想第一步，或者采集没有真正启动。
                      // 注意这里只「提示」不「终止」：模型慢的时候后面还会正常跑起来，
                      // 一旦有了真实阶段，上面的分支会把这张卡撤掉。
                      if (waited >= 30 && !stallShown) {
                        stallShown = true;
                        armDataFallback("模型还没开始采集（已等 " + waited + " 秒）。想马上出报告，可以点下面的按钮换一条路。", d && d.platform || "");
                      } else if (waited >= 6) {
                        cprogSet(2, "正在准备：模型在判断这一步怎么拆…已等 " + waited + " 秒", "正在准备采集");
                      }
                      _context41.n = 7;
                      break;
                    case 6:
                      _context41.p = 6;
                      _t47 = _context41.v;
                      // 后端没应答（服务被关/端口被占）也要给出出口，不能干等
                      if (waited >= 20 && !stallShown) {
                        stallShown = true;
                        stopMirror();
                        showDataFallback("连不上后端，采集进度读不到");
                      }
                    case 7:
                      return _context41.a(2);
                  }
                }, _callee41, null, [[2, 6]]);
              })), 900);
            } else {
              cprogShow("正在执行任务", "任务已提交，等第一步结果…");
            }
            SRC_LABEL = {
              bilibili: "哔哩哔哩（已采集）",
              douyin: "抖音（已采集）",
              imported: lastImportedLabel || "导入的记录"
            }; // 追问不再弹「开始分析/准备检测」那套话——后端会推一句「我来看一下那份报告」。
            if (!isFollowup) {
              srcTxt = dataReady ? "\u6570\u636E\u6E90\uFF1A".concat(SRC_LABEL[currentSample] || currentSample || "未选择", "\u3002") : "本机还没有观看记录，我先自己去采一次。";
              pushMsg("agent", agentMode ? "".concat(AGENT_TALK.running, "\n").concat(srcTxt) : "\u5F00\u59CB\u5206\u6790\u3002".concat(srcTxt, "\n\u6267\u884C\u8FC7\u7A0B\u4F1A\u5B9E\u65F6\u663E\u793A\u5728\u4E0B\u65B9\u3002"));
            }
            el.startHint.textContent = isFollowup ? "正在按报告内容回答…" : agentMode ? AGENT_TALK.hintRunning : "检测进行中…";
            _context44.p = 3;
            _context44.n = 4;
            return httpJSON("POST", API + "/api/task", {
              identity: identity,
              task: buildTaskText(),
              sample: currentSample,
              // 没数据也允许后端跑：模型会先调 collect_bilibili 采回来
              allow_collect: !!allowNoData || agentMode && !dataReady,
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
              report_id: lastReportId || ""
            }, 30000);
          case 4:
            _sub = _context44.v;
            resp = {
              status: _sub.status,
              ok: _sub.ok,
              json: function () {
                var _json = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee42() {
                  return _regenerator().w(function (_context42) {
                    while (1) switch (_context42.n) {
                      case 0:
                        return _context42.a(2, _sub.data);
                    }
                  }, _callee42);
                }));
                function json() {
                  return _json.apply(this, arguments);
                }
                return json;
              }()
            };
            _context44.n = 8;
            break;
          case 5:
            _context44.p = 5;
            _t48 = _context44.v;
            setRunning(false);
            // 关键：用户已经采集了真实数据时，绝不能悄悄拿「写死的演示数据」顶上去。
            // 那样右栏会渲染出一份每次都一模一样的报告，看起来像「缓存」或「筛选没生效」，
            // 实际是后端根本没连上 —— 这一条坑过很多次。
            if (!agentMode) {
              _context44.n = 6;
              break;
            }
            // 对话模式：没有按钮可点，指引必须落在「重新打开软件 + 再说一句」
            cprogError("后端没连上，这一句没有执行", "重新打开软件后在这条对话里再说一次");
            el.reportArea.innerHTML = '<div class="report-empty"><p><b>后端没连上，这一轮没有生成新报告。</b><br>' + '右侧若还显示报告，那是上一次的结果。</p></div>';
            el.downloadBtn.disabled = true;
            if (el.downloadWordBtn) el.downloadWordBtn.disabled = true;
            el.startHint.textContent = "后端未连接";
            pushMsg("agent", AGENT_TALK.backendDown);
            return _context44.a(2);
          case 6:
            if (!(currentSample === "bilibili" || currentSample === "imported")) {
              _context44.n = 7;
              break;
            }
            cprogError("后端没连上，报告没有更新", "双击 minibuddy\\run.bat 重新启动后端，再点一次「开始检测」");
            el.reportArea.innerHTML = '<div class="report-empty"><p><b>后端没连上，这次没有生成新报告。</b><br>' + '右栏现在显示的是上一次的结果，不是这次的数据。</p></div>';
            el.downloadBtn.disabled = true;
            if (el.downloadWordBtn) el.downloadWordBtn.disabled = true;
            el.startHint.textContent = "后端未连接";
            pushMsg("agent", "后端连不上，所以这次**没有**重新分析，右栏还是上一次的报告。\n\n" + "· 常见原因：那个黑色控制台窗口被关掉了\n" + "· 处理：双击 `启动.bat`（或 `minibuddy\\run.bat`）重新起服务，再点「开始检测」\n\n" + "我不会用演示数据顶替你采集的记录 —— 那样出来的报告跟你的数据无关。");
            return _context44.a(2);
          case 7:
            pushMsg("agent", "后端没连上，无法开始检测。请先启动后端（双击 启动.bat）。");
            return _context44.a(2);
          case 8:
            if (resp.ok) {
              _context44.n = 9;
              break;
            }
            setRunning(false);
            pushMsg("agent", agentMode ? AGENT_TALK.taskRejected(resp.status) : "任务提交失败（HTTP " + resp.status + "）。这份报告没有更新，右栏是上一次的结果。");
            return _context44.a(2);
          case 9:
            _context44.n = 10;
            return resp.json();
          case 10:
            _yield$resp$json = _context44.v;
            task_id = _yield$resp$json.task_id;
            startedAt = Math.floor(Date.now() / 1000) - 2;
            try {
              sessionStorage.setItem("mb_pending", JSON.stringify({
                task_id: task_id,
                startedAt: startedAt
              }));
            } catch (e) {}
            startReportWatch(startedAt, false); // 长步骤的进度文案 + 刷新后接回的依据
            es = new EventSource(API + "/api/stream/" + task_id);
            activeStream = es;
            stepCount = 0, t0 = performance.now();
            lastArtifactRid = ""; // 产物卡留到 done 事件、这一轮所有对话文字都推完后再贴，保证它永远排在对话流最下面。
            pendingArtifact = null;
            es.addEventListener("step_end", function (ev) {
              var d = JSON.parse(ev.data);
              stepCount++;
              var _ref25 = TOOL_NAMES[d.tool] || [d.tool, ""],
                _ref26 = _slicedToArray(_ref25, 2),
                name = _ref26[0],
                desc = _ref26[1];
              /* 采集步骤的特殊处理：这一步成功后本机就有数据了，页面状态必须跟着变，
                 否则「开始检测」还灰着、cprog 也以为没数据；失败则挂一张手动兜底卡。 */
              if (d.tool === "collect_bilibili" || d.tool === "collect_douyin") {
                stopMirror();
                cprogActions({}); // 采集结束，收起「取消采集」
                if (d.ok) {
                  dataReady = true;
                  currentSample = d.tool === "collect_douyin" ? "douyin" : "bilibili";
                  pendingAgentTask = ""; // 自动采集已经成功并接着跑了，别让后续手动采集再触发一遍续跑
                  updateStartState();
                } else if (agentMode) {
                  // 采集失败分三种，处理方式不同：
                  //   ① 缺登录态 —— 用户在 IE 里登录一次就能补上，直接给登录入口，别降级成示例数据；
                  //   ② 本机确实没有可驱动的浏览器且 IE 也没登录 —— 走兜底卡；
                  //   ③ 其它（没这页数据等）—— 给手动采集卡。
                  var why = String(d.summary || "");
                  if (d.need_login || /登录|need_login/.test(why)) {
                    ieLoginReady = false;
                    removeDataCard(); // 换一份带「去登录」的卡，不能沿用旧的
                    pushDataCard(why, d.tool === "collect_douyin" ? "douyin" : "bilibili");
                  } else if (/没找到 Edge|没有可自动采集|无法自动采集|远程调试|浏览器探测失败/.test(why)) {
                    showDataFallback(why, d.tool === "collect_douyin" ? "douyin" : "");
                  } else if (d.tool === "collect_douyin") {
                    // 抖音任何失败都不降级到示例数据：只留「登录一次」和「重试」。
                    pushDataCard(why, "douyin");
                  } else {
                    pushCard("action", {
                      title: "自动采集没成功，可以手动采一次",
                      subtitle: (d.summary || "") + " 点下面的按钮采一次，采完直接说「继续」。"
                    });
                  }
                }
              }
              if (agentMode) {
                // 追问不展示执行步骤卡（只有一步 answer_user，展示出来反而像又跑了一遍检测）
                if (!currentRunIsFollowup && d.tool !== "planner") {
                  pushStep({
                    name: name,
                    tool: d.tool,
                    desc: d.args ? "参数 " + d.args : desc,
                    summary: d.summary,
                    ms: d.duration_ms
                  });
                }
              } else {
                var s = addStep(name, d.tool, desc);
                s.setState("done", d.duration_ms + "ms");
                if (d.args) s.addData("参数 " + d.args, "args"); // 任务书要求：调用了什么
                if (d.summary) s.addData(d.summary);
              }
              el.stepCount.textContent = stepCount + " 步";
              cprogSet(Math.min(93, 8 + stepCount * 14), name + " · " + (d.tool || ""), "正在执行任务");
            });

            /* 拆步骤：planner 给的步骤概览长成一张计划卡（仅展示，不锁定执行顺序） */
            es.addEventListener("plan", function (ev) {
              if (!agentMode || currentRunIsFollowup) return;
              var d = {};
              try {
                d = JSON.parse(ev.data);
              } catch (e) {
                return;
              }
              if (d.steps && d.steps.length) pushCard("plan", d);
            });

            /* 报告一落盘就自己打开右栏；产物卡本身留到 done 事件最后再贴，
               这样它一定排在这轮所有对话文字的最下面，不会被「检测完成」等消息挤到中间。 */
            es.addEventListener("artifact", function (ev) {
              var d = {};
              try {
                d = JSON.parse(ev.data);
              } catch (e) {
                return;
              }
              if (!d.rid) return;
              lastArtifactRid = d.rid;
              lastReportId = d.rid;
              pendingArtifact = d;
              openDrawer(d.rid); // 报告生成后自动打开，不用用户再点产物卡
              // 破茧进度：和上一份报告对照的一句话。前端只负责显示后端算好的句子，不在这里算数。
              if (agentMode && d.progress && d.progress.state) {
                var talk = {
                  baseline: "这是你的第一份基线，下次检测后能看到茧房前后对照。",
                  mismatch: "这次和上次采集范围差得多，数字只能粗看，报告里标了。"
                }[d.progress.state];
                var line = talk || (d.progress.new_count ? "\u8FD9\u6B21\u6BD4\u4E0A\u6B21\u591A\u4E86 ".concat(d.progress.new_count, " \u4E2A\u539F\u6765\u6CA1\u6709\u7684\u5165\u53E3\uFF1A") + (d.progress.new_words || []).slice(0, 4).join("、") + "。" : "这次没出现新入口，报告里有对照细节，下一步可以挑个没碰过的方向。");
                pushMsg("agent", line);
              }
            });

            // 后端提示（如时间范围无法裁剪、数据源无观看时间等）
            es.addEventListener("agent", function (ev) {
              try {
                var d = JSON.parse(ev.data);
                if (d.message) pushMsg("agent", d.message);
              } catch (e) {}
            });

            // 失败重试：中间态也要看得见（任务书「执行过程可见」+ 加分项「失败重试」）
            es.addEventListener("retry", function (ev) {
              var d = {};
              try {
                d = JSON.parse(ev.data);
              } catch (e) {}
              var note = document.createElement("div");
              note.className = "retry-note " + (d.phase || "failed");
              var label = d.phase === "recovered" ? "✓ 重试后成功" : d.phase === "redo" ? "↻ 已修正参数，再试一次" : "⚠ 第 " + (d.attempt || 1) + " 次尝试失败";
              note.textContent = label + (d.message ? " · " + d.message : "");
              stepHost().appendChild(note);
              stepHost().scrollTop = stepHost().scrollHeight;
              if (d.phase === "failed") {
                pushMsg("agent", "\u5DE5\u5177 ".concat(d.tool || "", " \u6267\u884C\u5931\u8D25\uFF1A").concat(d.message || "", "\u3002\u9519\u8BEF\u5DF2\u56DE\u704C\u7ED9\u6A21\u578B\uFF0C\u5B83\u4F1A\u81EA\u5DF1\u4FEE\u53C2\u6570\u518D\u8BD5\u4E00\u6B21\u3002"));
              }
            });

            // 多智能体协作：独立评审员对刚生成的报告做一次自审
            es.addEventListener("review", function (ev) {
              var d = {};
              try {
                d = JSON.parse(ev.data);
              } catch (e) {}
              var note = document.createElement("div");
              note.className = "review-note " + (d.pass ? "pass" : "reject");
              note.textContent = (d.pass ? "✓ 评审员：通过" : "↺ 评审员：打回重做") + (d.note ? " · " + d.note : "");
              stepHost().appendChild(note);
              stepHost().scrollTop = stepHost().scrollHeight;
              if (!d.pass && (d.issues || []).length) {
                pushMsg("agent", "评审意见：" + d.issues.join("；"));
              }
            });

            // 多智能体协作：统一角色交接事件（侦察员/评审员的 start/done 两帧）
            // 送进协作面板驱动状态卡；同时在时间线留一条简短的角色痕迹。
            es.addEventListener("role", function (ev) {
              var d = {};
              try {
                d = JSON.parse(ev.data);
              } catch (e) {
                return;
              }
              if (typeof window.__vwAgentEvent === "function") window.__vwAgentEvent(d);
              if (d.phase !== "done" || !d.role) return;
              var LABEL = {
                scout: "侦察员",
                reviewer: "评审员"
              };
              var brief = d.why || d.note || (d.directions || []).join("、") || "";
              var line = document.createElement("div");
              line.className = "role-note " + d.role;
              line.textContent = "◇ " + (LABEL[d.role] || d.role) + "已交接" + (brief ? " · " + String(brief).slice(0, 70) : "");
              stepHost().appendChild(line);
              stepHost().scrollTop = stepHost().scrollHeight;
            });

            // 危险操作：Agent 停下来等用户点同意/取消
            es.addEventListener("confirm", function (ev) {
              var d = {};
              try {
                d = JSON.parse(ev.data);
              } catch (e) {}
              askConfirm(d.message || "Agent 要执行一个可能覆盖数据的操作，是否继续？", {
                title: "执行前确认",
                yes: "同意，继续",
                no: "取消"
              }).then(function (ok) {
                fetch(API + "/api/confirm", {
                  method: "POST",
                  headers: {
                    "Content-Type": "application/json"
                  },
                  body: JSON.stringify({
                    id: d.id,
                    allow: ok
                  })
                }).catch(function () {});
                pushMsg("agent", ok ? "已同意，继续执行。" : "已取消该操作，原文件保持不动。");
              });
            });
            es.addEventListener("done", /*#__PURE__*/function () {
              var _ref27 = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee43(ev) {
                var d, elapsed, foot, h;
                return _regenerator().w(function (_context43) {
                  while (1) switch (_context43.n) {
                    case 0:
                      stopReportWatch();
                      clearPendingTask();
                      stopMirror();
                      if (typeof window.__vwAgentsFinish === "function") window.__vwAgentsFinish();
                      d = JSON.parse(ev.data);
                      es.close();
                      elapsed = ((performance.now() - t0) / 1000).toFixed(1); // 报告追问：答案已由 agent 事件推成对话气泡，这里只做收尾。
                      // 不弹「检测完成」、不动报告区、不重置输入框提示——否则会把刚回答完的
                      // 对话又变回「等你说一句开始」的样子，看起来像没答上。
                      if (!d.chat_answer) {
                        _context43.n = 1;
                        break;
                      }
                      setRunning(false);
                      el.sendBtn.disabled = false;
                      cprogDone("已回答", "\u7528\u4E86 ".concat(elapsed, "s"));
                      return _context43.a(2);
                    case 1:
                      foot = document.createElement("div");
                      foot.className = "timeline-foot";
                      foot.textContent = "\u2705 \u5B8C\u6210\uFF1A".concat(stepCount, " \u6B65 \xB7 ").concat(elapsed, "s \xB7 ").concat(d.summary || "");
                      stepHost().appendChild(foot);
                      pushMsg("agent", agentMode ? AGENT_TALK.done(stepCount, elapsed) : "\u68C0\u6D4B\u5B8C\u6210\uFF08".concat(stepCount, " \u6B65 \xB7 ").concat(elapsed, "s\uFF09\u3002\u62A5\u544A\u5DF2\u5728\u53F3\u4FA7\u751F\u6210\uFF0C\u53EF\u4E0B\u8F7D\u79BB\u7EBF\u67E5\u770B\u3002"));
                      cprogDone("检测完成", "".concat(stepCount, " \u6B65 \xB7 ").concat(elapsed, "s\uFF0C\u62A5\u544A\u5DF2\u751F\u6210"));
                      analyzed = true;
                      el.sendBtn.disabled = false;
                      if (d.report_id) {
                        loadReportHistory(d.report_id); // 顺手刷新「历史报告」下拉，方便和上一份对比
                        if (agentMode) {
                          // 老后端没推 artifact 事件时补一张，并同样自动打开右栏
                          if (!pendingArtifact || pendingArtifact.rid !== d.report_id) {
                            pendingArtifact = {
                              rid: d.report_id,
                              title: "信息茧房检测报告",
                              subtitle: "7 节 · 点击预览",
                              word_url: "/api/report/" + d.report_id + ".docx"
                            };
                            openDrawer(d.report_id);
                          }
                          // 【产物卡放最后】所有对话文字都推完后再贴卡，保证它是这一轮最后一张。
                          pushCard("artifact", pendingArtifact);
                          h = $("drawerHandle");
                          if (h) h.hidden = true;
                        } else {
                          showReport(d.report_id);
                        }
                      } else {
                        el.reportArea.innerHTML = "<div class=\"report-empty\"><p>".concat(d.summary || "完成", "</p></div>");
                      }
                      setRunning(false);
                      setPhase("done");
                      el.startHint.textContent = agentMode ? AGENT_TALK.hintDone : "已完成，可以就报告提问";
                      el.identityInput.placeholder = agentMode ? AGENT_TALK.placeholderDone : "就报告结果自由提问…";
                      if (el.intakeHint && agentMode) el.intakeHint.textContent = AGENT_TALK.hintDone;

                      // 【一次采集 → 一份报告 → 立刻清场】（用户 10-27 定）
                      // 原始记录只服务这一次分析：报告一出来就删掉，按钮全部回到初始态。
                      // 为什么必须「立刻删 + 复位」：数据留着会先弹一次「覆盖上次数据」的确认框，
                      // 而且上一轮残留的 dataReady / active / 进度条会把下一次采集卡住——
                      // 表现就是「再点采集，好像什么都没采到」。
                      // 对话模式下不清场：追问改稿还要用这一次的原始数据，删了下一轮就没得分析。
                      // 旧三栏手动模式仍保持「一次采集 → 一份报告 → 立刻清场」的既有规则。
                      if (!(ONLINE && !agentMode && (currentSample === "bilibili" || currentSample === "imported"))) {
                        _context43.n = 2;
                        break;
                      }
                      _context43.n = 2;
                      return autoCleanupAfterReport();
                    case 2:
                      return _context43.a(2);
                  }
                }, _callee43);
              }));
              return function (_x22) {
                return _ref27.apply(this, arguments);
              };
            }());
            es.addEventListener("failed", function (ev) {
              stopReportWatch();
              clearPendingTask();
              stopMirror();
              if (typeof window.__vwAgentsFinish === "function") window.__vwAgentsFinish();
              es.close();
              var msg = "检测未完成";
              try {
                msg = JSON.parse(ev.data).message || msg;
              } catch (e) {}
              pushMsg("agent", "检测终止：" + msg);
              // 还没拿到数据就失败：大概率是「这台机器采不了」或前置步骤出错，
              // 把「换示例数据」的出口一起给出来，别让用户只看到一句报错。
              var noDataYet = !dataReady && agentMode;
              cprogError("检测未完成", msg, {
                retry: function retry() {
                  return runLive();
                },
                demo: noDataYet
              });
              if (noDataYet) pushDataCard(msg);
              el.reportArea.innerHTML = "<div class=\"report-empty\"><p style=\"color:#c2740a\">\u672A\u751F\u6210\u62A5\u544A\uFF1A".concat(msg, "</p></div>");
              el.statusText.textContent = "已终止";
              setRunning(false);
              setPhase("done");
            });
            es.addEventListener("error", function () {
              es.close();
              // 连接断了也把还亮着的角色收敛，避免协作面板永久停在「进行中」
              if (typeof window.__vwAgentsFinish === "function") window.__vwAgentsFinish();
              // 后端任务线程不会随 SSE 断掉：切成「自动接回」模式，报告落盘后照样显示
              stopReportWatch();
              startReportWatch(startedAt, true);
              if (running) {
                pushMsg("agent", agentMode ? AGENT_TALK.disconnected : "连接中断，但后台仍在跑这次检测；报告生成后会自动显示，不用重新点开始。若反复中断，可双击 minibuddy\\启动.vbs 重启服务。");
                cprogError("连接中断", "后台仍在生成报告，出来会自动接回显示", {
                  retry: function retry() {
                    return runLive();
                  }
                });
                setRunning(false);
              }
            });
          case 11:
            return _context44.a(2);
        }
      }, _callee44, null, [[3, 5]]);
    }));
    return _runLive.apply(this, arguments);
  }
  /* ================= 下载按钮 ================= */
  /* 报告文件名别用时间戳 id（20261026-131615.html）——发给老师看着像临时文件 */
  function reportFileBase(rid) {
    var m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/.exec(String(rid || ""));
    return m ? "\u4FE1\u606F\u8327\u623F\u62A5\u544A-".concat(m[1], "-").concat(m[2], "-").concat(m[3], "-").concat(m[4]).concat(m[5]) : "\u4FE1\u606F\u8327\u623F\u62A5\u544A-".concat(rid || "未命名");
  }

  /* 统一的「把地址存成文件」：现代浏览器走 a[download]，
     IE11 不认 a[download]（会直接把 html 打开、把 docx 变成下载页），改走 msSaveOrOpenBlob。 */
  function saveUrl(url, filename) {
    if (navigator.msSaveOrOpenBlob) {
      fetch(url, {
        credentials: "same-origin"
      }).then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.blob();
      }).then(function (b) {
        navigator.msSaveOrOpenBlob(b, filename);
      }).catch(function () {
        return window.open(url, "_blank");
      });
      return;
    }
    var a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () {
      if (a.parentNode) a.parentNode.removeChild(a);
    }, 0);
  }
  el.downloadBtn.addEventListener("click", function () {
    var done = btnPending(el.downloadBtn);
    if (!done) return; // 上一次还在走，别重复下载
    if (ONLINE && lastReportId) {
      saveUrl("".concat(API, "/api/artifact/").concat(lastReportId, ".html"), "".concat(reportFileBase(lastReportId), ".html"));
    } else {
      pushMsg("agent", "没有可下载的报告：请先连接后端并完成一次检测。");
    }
    setTimeout(function () {
      return done("已下载 ✓");
    }, 420);
  });

  /* 报告太小看不全：放大（收起左右两栏）或在新标签页打开 */
  if (el.expandReportBtn) {
    el.expandReportBtn.addEventListener("click", function () {
      var on = appEl.classList.toggle("report-focus");
      el.expandReportBtn.textContent = on ? "退出放大" : "放大";
    });
  }
  if (el.openReportBtn) {
    el.openReportBtn.addEventListener("click", function () {
      if (ONLINE && lastReportId) window.open("".concat(API, "/api/artifact/").concat(lastReportId, ".html"), "viewsprouter-report", "popup=yes,width=1100,height=820,left=120,top=60");else pushMsg("agent", "没有可打开的报告：请先连接后端并完成一次检测。");
    });
  }

  /* 把某份报告显示到右栏：检测完成、历史下拉、刷新后恢复都走这一条路，
     免得三处各写一遍 innerHTML 和按钮启用逻辑。 */
  function showReport(rid) {
    if (!rid) return;
    lastReportId = rid;
    el.reportArea.innerHTML = "<iframe class=\"report-iframe\" src=\"".concat(API, "/api/artifact/").concat(rid, ".html\"></iframe>");
    [el.downloadBtn, el.downloadWordBtn, el.expandReportBtn, el.openReportBtn].forEach(function (b) {
      if (b) b.disabled = false;
    });
    // 「当前是哪份报告」以前只在内存里，刷新页面就丢、右栏变空白。
    // 记到 localStorage，重新加载后能自己回到上次那份（答辩投屏时不会突然空一片）。
    try {
      localStorage.setItem("mw_last_report", rid);
    } catch (e) {/* 无痕模式忽略 */}
  }

  /* 历史报告：workspace 里的报告都还在，只是以前界面上没有稳定入口。
     左栏历史会话列表和右栏下拉共用这一份列表；打开面板 / 启动时都会刷新。 */
  var historyItems = [];
  function renderHistoryList(items, currentRid) {
    historyItems = Array.isArray(items) ? items : [];
    if (!el.historyList) return;
    el.historyList.dataset.loaded = "1";
    el.historyList.innerHTML = "";
    if (!historyItems.length) {
      var empty = document.createElement("div");
      empty.className = "history-empty";
      empty.textContent = "还没有历史报告，先跑一次检测吧";
      el.historyList.appendChild(empty);
      if (el.historyCount) el.historyCount.textContent = "";
      return;
    }
    historyItems.forEach(function (it) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "history-item";
      if (it.rid === currentRid) b.classList.add("active");
      b.dataset.rid = it.rid || "";
      var when = document.createElement("b");
      when.textContent = String(it.label || "");
      var rid = document.createElement("span");
      rid.textContent = String(it.rid || "");
      b.append(when, rid);
      if (it.grade) {
        var g = document.createElement("em");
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
    var now = new Date();
    var start = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime() / 1000;
    if (mtimeSec >= start) return "今天";
    if (mtimeSec >= start - 86400) return "昨天";
    if (mtimeSec >= start - 7 * 86400) return "近 7 天";
    return "更早";
  }
  function renderRailSessions(items, currentRid) {
    var box = $("railSessions");
    if (!box) return;
    box.innerHTML = "";
    var list = Array.isArray(items) ? items : [];
    if (!list.length) {
      box.innerHTML = '<div class="rail-sessions-empty">还没有历史对话，跑一次检测就会出现在这里</div>';
      return;
    }
    var groups = [["今天", []], ["昨天", []], ["近 7 天", []], ["更早", []]];
    list.forEach(function (it) {
      var g = _railDayGroup(Number(it.mtime) || 0);
      var bucket = groups.find(function (x) {
        return x[0] === g;
      }) || groups[3];
      bucket[1].push(it);
    });
    groups.forEach(function (_ref12) {
      var _ref13 = _slicedToArray(_ref12, 2),
        name = _ref13[0],
        arr = _ref13[1];
      if (!arr.length) return;
      var wrap = document.createElement("div");
      wrap.className = "rail-group";
      var lab = document.createElement("div");
      lab.className = "rail-group-label";
      lab.textContent = name;
      wrap.appendChild(lab);
      arr.forEach(function (it) {
        var b = document.createElement("button");
        b.type = "button";
        b.className = "rail-conv" + (it.rid === currentRid ? " on" : "");
        b.dataset.rid = it.rid || "";
        var title = document.createElement("span");
        title.className = "rail-conv-title";
        var src = String(it.src || "").trim();
        title.textContent = src ? src.length > 26 ? src.slice(0, 26) + "…" : src : "信息茧检测 · " + String(it.rid || "").slice(-6);
        b.appendChild(title);
        if (it.grade) {
          var gr = document.createElement("em");
          gr.className = "rail-conv-grade";
          gr.textContent = String(it.grade);
          b.appendChild(gr);
        }
        var tm = document.createElement("span");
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
  var ctxTargetRid = "";
  var ctxMenu = null;
  function ensureCtxMenu() {
    if (ctxMenu) return ctxMenu;
    ctxMenu = document.createElement("div");
    ctxMenu.className = "report-ctx-menu";
    ctxMenu.hidden = true;
    var del = document.createElement("button");
    del.type = "button";
    del.className = "report-ctx-del";
    del.textContent = "删除这条记录";
    del.addEventListener("click", /*#__PURE__*/function () {
      var _ref14 = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee17(e) {
        var rid, r, d, _t20;
        return _regenerator().w(function (_context17) {
          while (1) switch (_context17.p = _context17.n) {
            case 0:
              e.stopPropagation();
              rid = ctxTargetRid;
              ctxMenu.hidden = true;
              if (!(!rid || !ONLINE)) {
                _context17.n = 1;
                break;
              }
              return _context17.a(2);
            case 1:
              if (window.confirm("删除这份报告？删掉后无法恢复。")) {
                _context17.n = 2;
                break;
              }
              return _context17.a(2);
            case 2:
              _context17.p = 2;
              _context17.n = 3;
              return fetch(API + "/api/report/" + encodeURIComponent(rid) + (agentSessionId ? "?session_id=" + encodeURIComponent(agentSessionId) : ""), {
                method: "DELETE"
              });
            case 3:
              r = _context17.v;
              _context17.n = 4;
              return r.json();
            case 4:
              d = _context17.v;
              if (!(!r.ok || !d.ok)) {
                _context17.n = 5;
                break;
              }
              throw new Error(d && d.error || "删除失败");
            case 5:
              // 删的是当前正在看的报告 → 清空右栏，别留一个加载不出来的 iframe
              if (rid === lastReportId) {
                lastReportId = "";
                try {
                  localStorage.removeItem("mw_last_report");
                } catch (_) {}
                if (el.reportArea) el.reportArea.innerHTML = "";
                [el.downloadBtn, el.downloadWordBtn, el.expandReportBtn, el.openReportBtn].forEach(function (b) {
                  if (b) b.disabled = true;
                });
              }
              pushMsg("agent", "已删除报告 " + rid + "。");
              _context17.n = 6;
              return loadReportHistory(lastReportId || "");
            case 6:
              _context17.n = 8;
              break;
            case 7:
              _context17.p = 7;
              _t20 = _context17.v;
              pushMsg("agent", "删除失败：" + (_t20 && _t20.message ? _t20.message : _t20));
            case 8:
              return _context17.a(2);
          }
        }, _callee17, null, [[2, 7]]);
      }));
      return function (_x13) {
        return _ref14.apply(this, arguments);
      };
    }());
    ctxMenu.appendChild(del);
    document.body.appendChild(ctxMenu);
    document.addEventListener("click", function () {
      ctxMenu.hidden = true;
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") ctxMenu.hidden = true;
    });
    window.addEventListener("resize", function () {
      ctxMenu.hidden = true;
    });
    return ctxMenu;
  }
  function bindReportContextMenu(container, selector) {
    if (!container || container.dataset.ctxBound) return;
    container.dataset.ctxBound = "1";
    container.addEventListener("contextmenu", function (e) {
      var item = e.target.closest(selector);
      if (!item || !ONLINE) return;
      var rid = item.dataset.rid || "";
      if (!rid) return;
      e.preventDefault();
      ctxTargetRid = rid;
      var m = ensureCtxMenu();
      m.hidden = false;
      // 贴着鼠标放，但不越出窗口
      var pad = 8;
      var w = m.offsetWidth || 140,
        h = m.offsetHeight || 40;
      m.style.left = Math.min(e.clientX + 4, window.innerWidth - w - pad) + "px";
      m.style.top = Math.min(e.clientY + 4, window.innerHeight - h - pad) + "px";
    });
  }
  function loadReportHistory(_x14) {
    return _loadReportHistory.apply(this, arguments);
  }
  function _loadReportHistory() {
    _loadReportHistory = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee45(currentRid) {
      var url, d, items, _t49;
      return _regenerator().w(function (_context45) {
        while (1) switch (_context45.p = _context45.n) {
          case 0:
            if (ONLINE) {
              _context45.n = 1;
              break;
            }
            return _context45.a(2);
          case 1:
            _context45.p = 1;
            /* 对话模式只列这条对话自己生成的报告（会话隔离）；
               手动模式是旧三栏工作台，保留完整历史，答辩翻旧素材不会受影响。 */
            url = agentMode ? withSid(API + "/api/reports") : API + "/api/reports";
            _context45.n = 2;
            return fetch(url, {
              cache: "no-store"
            }).then(function (r) {
              return r.json();
            });
          case 2:
            d = _context45.v;
            items = d.items || [];
            renderHistoryList(items, currentRid);
            renderRailSessions(items, currentRid);
            if (el.reportPick) {
              _context45.n = 3;
              break;
            }
            return _context45.a(2);
          case 3:
            el.reportPick.innerHTML = "";
            if (!(items.length <= 1)) {
              _context45.n = 4;
              break;
            }
            el.reportPick.hidden = true;
            return _context45.a(2);
          case 4:
            items.forEach(function (it) {
              var o = document.createElement("option");
              o.value = it.rid;
              o.textContent = "".concat(it.label).concat(it.grade ? " · " + it.grade : "");
              if (it.rid === currentRid) o.selected = true;
              el.reportPick.appendChild(o);
            });
            el.reportPick.hidden = false;
            _context45.n = 6;
            break;
          case 5:
            _context45.p = 5;
            _t49 = _context45.v;
            // 网络抖动时保留上一次的列表，只在从没加载成功过时给一句提示
            if (el.historyList && !el.historyList.dataset.loaded) {
              el.historyList.innerHTML = '<div class="history-empty">读取失败，点刷新重试</div>';
            }
          case 6:
            return _context45.a(2);
        }
      }, _callee45, null, [[1, 5]]);
    }));
    return _loadReportHistory.apply(this, arguments);
  }
  if (el.reportPick) {
    el.reportPick.addEventListener("change", function () {
      var rid = el.reportPick.value;
      if (!rid || !ONLINE) return;
      openDrawer(rid); // 对话模式下顺手把收起的报告抽屉放出来
    });
  }
  function closeHistoryMenu() {
    if (!el.historyMenu || !el.historyBtn) return;
    el.historyMenu.hidden = true;
    el.historyBtn.setAttribute("aria-expanded", "false");
  }
  if (el.historyBtn && el.historyMenu) {
    el.historyBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      var open = el.historyMenu.hidden;
      el.historyMenu.hidden = !open;
      el.historyBtn.setAttribute("aria-expanded", String(open));
      if (open) loadReportHistory(lastReportId || "");
    });
    document.addEventListener("click", function (e) {
      if (!el.historyMenu.contains(e.target) && e.target !== el.historyBtn) closeHistoryMenu();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeHistoryMenu();
    });
  }
  if (el.historyList) {
    el.historyList.addEventListener("click", function (e) {
      var item = e.target.closest(".history-item");
      if (!item || !ONLINE) return;
      var rid = item.dataset.rid;
      if (!rid) return;
      openDrawer(rid); // showReport + 放出右栏；手动模式下只负责显示
      closeHistoryMenu();
    });
  }
  if (el.historyRefreshBtn) {
    el.historyRefreshBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      loadReportHistory(lastReportId || "");
    });
  }

  /* 采集前先问一句：本机还留着上次的数据，这次采集会覆盖它 */
  /* 报告出来之后的清场：删原始记录（报告不删），界面回到「还没采集」的初始状态。
     只清数据和按钮，不动右侧报告，也不动已经聊过的对话——那个是上下文，不是脏状态。 */
  function autoCleanupAfterReport() {
    return _autoCleanupAfterReport.apply(this, arguments);
  }
  function _autoCleanupAfterReport() {
    _autoCleanupAfterReport = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee46() {
      var removed, r, _t50;
      return _regenerator().w(function (_context46) {
        while (1) switch (_context46.p = _context46.n) {
          case 0:
            removed = [];
            _context46.p = 1;
            _context46.n = 2;
            return fetch(API + "/api/cleanup", {
              method: "POST",
              headers: {
                "Content-Type": "application/json"
              },
              body: JSON.stringify({
                cats: ["records", "derived"],
                session_id: agentSessionId
              })
            }).then(function (x) {
              return x.json();
            });
          case 2:
            r = _context46.v;
            removed = r && r.removed || [];
            _context46.n = 4;
            break;
          case 3:
            _context46.p = 3;
            _t50 = _context46.v;
          case 4:
            currentSample = "";
            dataReady = false;
            [el.biliBtn, el.douyinBtn].forEach(function (b) {
              if (b) b.classList.remove("active");
            });
            updateStartState(); // 开始检测会重新变灰，等下一次采集
            el.statusText.textContent = "空闲";
            el.stepCount.textContent = "等待任务…";
            if (el.cprog) el.cprog.hidden = true;
            el.identityInput.placeholder = "可以继续追问这份报告，也可以重新采集做下一份";
            pushMsg("agent", (removed.length ? "已删除本次的原始记录：" + removed.join("、") + "。" : "本次的原始记录已清理。") + "报告保留在右侧，可以下载或继续追问。\n\n" + "要换时间范围再测一次，直接再点「📺 哔哩哔哩」采集就行——按钮和数据都已经回到初始状态。");
          case 5:
            return _context46.a(2);
        }
      }, _callee46, null, [[1, 3]]);
    }));
    return _autoCleanupAfterReport.apply(this, arguments);
  }
  /* 开始新采集前，把上一次留下的原始记录清掉。
     为什么不再弹确认框：按现在的策略「一次采集 → 一份报告 → 立刻清场」，
     上一次的原始记录本来就没有保留价值（报告已经落盘了）。留着它只会在每次采集前
     弹一次「会覆盖 1276 条记录吗」，让人以为自己点错了什么。
     只删 records/derived，报告一份不动。 */
  function discardPreviousData() {
    return _discardPreviousData.apply(this, arguments);
  }
  function _discardPreviousData() {
    _discardPreviousData = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee47() {
      var s, n, _t51, _t52;
      return _regenerator().w(function (_context47) {
        while (1) switch (_context47.p = _context47.n) {
          case 0:
            if (ONLINE) {
              _context47.n = 1;
              break;
            }
            return _context47.a(2);
          case 1:
            s = null;
            _context47.p = 2;
            _context47.n = 3;
            return fetch(withSid(API + "/api/data-status"), {
              cache: "no-store"
            }).then(function (r) {
              return r.json();
            });
          case 3:
            s = _context47.v;
            _context47.n = 5;
            break;
          case 4:
            _context47.p = 4;
            _t51 = _context47.v;
            return _context47.a(2);
          case 5:
            if (!(!s || !s.has)) {
              _context47.n = 6;
              break;
            }
            return _context47.a(2);
          case 6:
            n = Object.values(s.rows || {}).reduce(function (a, b) {
              return a + (Number(b) || 0);
            }, 0);
            if (n) {
              _context47.n = 7;
              break;
            }
            return _context47.a(2);
          case 7:
            _context47.p = 7;
            _context47.n = 8;
            return fetch(API + "/api/cleanup", {
              method: "POST",
              headers: {
                "Content-Type": "application/json"
              },
              body: JSON.stringify({
                cats: ["records", "derived"],
                session_id: agentSessionId
              })
            });
          case 8:
            _context47.n = 10;
            break;
          case 9:
            _context47.p = 9;
            _t52 = _context47.v;
            return _context47.a(2);
          case 10:
            pushMsg("agent", "\u5F00\u59CB\u65B0\u7684\u91C7\u96C6\u524D\uFF0C\u5DF2\u81EA\u52A8\u6E05\u6389\u4E0A\u4E00\u6B21\u7559\u4E0B\u7684 ".concat(n, " \u6761\u539F\u59CB\u8BB0\u5F55\uFF08\u5386\u53F2\u62A5\u544A\u90FD\u8FD8\u5728\uFF09\u3002"));
            // 记录已经清掉了，界面状态必须跟着回落：否则「开始检测」还亮着，
            // 一点就提交一个没有数据的任务，看起来像「用了上次的数据」。
            dataReady = false;
            updateStartState();
          case 11:
            return _context47.a(2);
        }
      }, _callee47, null, [[7, 9], [2, 4]]);
    }));
    return _discardPreviousData.apply(this, arguments);
  }
  /* 手动清空：数据现在默认留着，得有个地方能删干净。
     删什么交给用户自己勾（②勾选联动）：父级「全部删除」与三个子项双向联动，
     部分选中时父级显示半选（indeterminate 只能用 JS 设）。 */
  var cleanMask = $("cleanMask");
  var cleanStat = null; // /api/data-status 的结果：各类别到底有多少东西
  function cleanInputs() {
    return Array.prototype.slice.call(document.querySelectorAll("#cleanKids input[data-cat]"));
  }
  /* 数字跳变：勾一下就从 0 数到 3，比直接换字更容易被注意到 */
  function countUp(el, to) {
    var from = parseInt(String(el.textContent).replace(/[^\d]/g, ""), 10) || 0;
    if (from === to) return;
    var t0 = performance.now(),
      dur = 260;
    (function step(t) {
      var k = Math.min(1, (t - t0) / dur);
      var v = Math.round(from + (to - from) * (1 - Math.pow(1 - k, 3)));
      el.textContent = v;
      if (k < 1) requestAnimationFrame(step);
    })(t0);
  }
  function syncClean() {
    var kids = cleanInputs();
    var all = $("cleanAll");
    var on = kids.filter(function (k) {
      return k.checked;
    }).length;
    if (all) {
      all.checked = on === kids.length;
      all.indeterminate = on > 0 && on < kids.length;
    }

    // 第二、三处联动：汇总数字重算 + 按钮抬头变危险色
    var sel = {};
    kids.forEach(function (k) {
      if (k.checked) sel[k.dataset.cat] = 1;
    });
    var hasReports = !!sel.reports;
    var nEl = $("cleanSumN"),
      dEl = $("cleanSumDetail"),
      sum = $("cleanSum");
    if (nEl) countUp(nEl, on);
    if (dEl) {
      var bits = [];
      if (sel.records) {
        var rows = cleanStat && cleanStat.rows ? Object.keys(cleanStat.rows).reduce(function (a, f) {
          return a + (cleanStat.rows[f] || 0);
        }, 0) : 0;
        bits.push(cleanStat ? "原始记录 " + rows.toLocaleString("zh-CN") + " 条" : "原始记录");
      }
      if (sel.derived) bits.push(cleanStat ? "裁剪副本 " + (cleanStat.derived || 0) + " 个" : "裁剪副本");
      if (sel.reports) bits.push(cleanStat ? "报告 " + (cleanStat.reports || 0) + " 份" : "报告");
      dEl.textContent = bits.join(" · ");
    }
    if (sum) sum.classList.toggle("risky", hasReports);
    var yes = $("cleanYes");
    if (yes) {
      yes.disabled = on === 0; // 一个都不勾就别让点
      yes.textContent = on === 0 ? "删除" : hasReports ? "删除 " + on + " 类（含报告）" : "删除 " + on + " 类";
    }
  }
  function flashCleanRow(input) {
    var row = input.closest(".check-row");
    if (!row) return;
    row.classList.remove("flash");
    void row.offsetWidth; // 强制重排，动画才能重播
    row.classList.add("flash");
  }
  if (el.clearDataBtn && cleanMask) {
    el.clearDataBtn.addEventListener("click", function () {
      if (!ONLINE) {
        pushMsg("agent", "离线演示模式没有本机数据要清。");
        return;
      }
      cleanInputs().forEach(function (k) {
        k.checked = k.dataset.cat !== "reports";
      });
      cleanStat = null;
      syncClean();
      cleanMask.hidden = false;
      // 各类别到底有多少条/份，拿到了再补进汇总（拿不到就只显示类别名）
      fetch(withSid(API + "/api/data-status"), {
        cache: "no-store"
      }).then(function (r) {
        return r.json();
      }).then(function (d) {
        cleanStat = d;
        syncClean();
      }).catch(function () {/* 后端不可达时保持简版 */});
    });
    var cleanAll = $("cleanAll");
    if (cleanAll) {
      cleanAll.addEventListener("change", function () {
        cleanInputs().forEach(function (k) {
          if (k.checked !== cleanAll.checked) {
            k.checked = cleanAll.checked;
            flashCleanRow(k); // 闪一下，让用户看见是父级改的
          }
        });
        syncClean();
      });
    }
    cleanInputs().forEach(function (k) {
      k.addEventListener("change", syncClean);
    });
    $("cleanNo").addEventListener("click", function () {
      cleanMask.hidden = true;
    });
    cleanMask.addEventListener("click", function (e) {
      if (e.target === cleanMask) cleanMask.hidden = true;
    });
    $("cleanYes").addEventListener("click", /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee18() {
      var cats, yes, done, r, removed, _t21;
      return _regenerator().w(function (_context18) {
        while (1) switch (_context18.p = _context18.n) {
          case 0:
            cats = cleanInputs().filter(function (k) {
              return k.checked;
            }).map(function (k) {
              return k.dataset.cat;
            });
            if (cats.length) {
              _context18.n = 1;
              break;
            }
            return _context18.a(2);
          case 1:
            yes = $("cleanYes");
            done = btnPending(yes);
            if (done) {
              _context18.n = 2;
              break;
            }
            return _context18.a(2);
          case 2:
            _context18.p = 2;
            _context18.n = 3;
            return fetch(API + "/api/cleanup", {
              method: "POST",
              headers: {
                "Content-Type": "application/json"
              },
              body: JSON.stringify({
                cats: cats,
                session_id: agentSessionId
              })
            }).then(function (x) {
              return x.json();
            });
          case 3:
            r = _context18.v;
            done("已删除 ✓", 700);
            setTimeout(function () {
              cleanMask.hidden = true;
            }, 480);
            removed = r.removed || [];
            dataReady = false;
            if (currentSample === "bilibili" || currentSample === "imported") currentSample = "";
            [el.biliBtn, el.douyinBtn].forEach(function (b) {
              if (b) b.classList.remove("active");
            });
            updateStartState();
            el.statusText.textContent = "数据已清空";
            if (cats.indexOf("reports") >= 0) {
              lastReportId = null;
              el.reportArea.innerHTML = '<div class="report-empty"><div class="empty-line"></div><p>报告生成后会显示在这里</p></div>';
              [el.downloadBtn, el.downloadWordBtn, el.expandReportBtn, el.openReportBtn].forEach(function (b) {
                if (b) b.disabled = true;
              });
              if (el.reportPick) {
                el.reportPick.innerHTML = "";
                el.reportPick.hidden = true;
              }
              try {
                localStorage.removeItem("mw_last_report");
              } catch (e) {/* 无痕模式忽略 */}
            }
            pushMsg("agent", removed.length ? "已删除本机数据：" + removed.join("、") + "。" + (cats.indexOf("reports") >= 0 ? "报告也一起删了，右栏已清空。" : "报告仍然保留，需要再检测就重新采集一次。") : "本机没有可删除的数据。");
            _context18.n = 5;
            break;
          case 4:
            _context18.p = 4;
            _t21 = _context18.v;
            done("删除失败", 1400);
            pushMsg("agent", "清空失败：" + (_t21 && _t21.message ? _t21.message : _t21));
          case 5:
            return _context18.a(2);
        }
      }, _callee18, null, [[2, 4]]);
    })));
  }

  /* 下载 Word 版：真 .docx，WPS/Word 可直接打开编辑（用于粘进大作业文档） */
  if (el.downloadWordBtn) el.downloadWordBtn.addEventListener("click", /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee19() {
    var done, r, ct, msg, blob, url, a, _t22, _t23, _t24;
    return _regenerator().w(function (_context19) {
      while (1) switch (_context19.p = _context19.n) {
        case 0:
          if (lastReportId) {
            _context19.n = 1;
            break;
          }
          pushMsg("agent", "还没有报告 ID，先跑一次检测。");
          return _context19.a(2);
        case 1:
          done = btnPending(el.downloadWordBtn); // 生成 docx 要一两秒，必须给反馈
          if (done) {
            _context19.n = 2;
            break;
          }
          return _context19.a(2);
        case 2:
          _context19.p = 2;
          _context19.n = 3;
          return fetch("".concat(API, "/api/report/").concat(lastReportId, ".docx"));
        case 3:
          r = _context19.v;
          ct = r.headers.get("content-type") || "";
          if (!(!r.ok || ct.includes("application/json"))) {
            _context19.n = 9;
            break;
          }
          msg = "Word 版生成失败。";
          _context19.p = 4;
          _context19.n = 5;
          return r.json();
        case 5:
          _t22 = _context19.v.error;
          if (_t22) {
            _context19.n = 6;
            break;
          }
          _t22 = msg;
        case 6:
          msg = _t22;
          _context19.n = 8;
          break;
        case 7:
          _context19.p = 7;
          _t23 = _context19.v;
        case 8:
          done("生成失败", 1400);
          pushMsg("agent", msg);
          return _context19.a(2);
        case 9:
          _context19.n = 10;
          return r.blob();
        case 10:
          blob = _context19.v;
          if (!navigator.msSaveOrOpenBlob) {
            _context19.n = 11;
            break;
          }
          navigator.msSaveOrOpenBlob(blob, "".concat(reportFileBase(lastReportId), ".docx"));
          done("已生成 ✓");
          return _context19.a(2);
        case 11:
          url = URL.createObjectURL(blob);
          a = document.createElement("a");
          a.href = url;
          a.download = "".concat(reportFileBase(lastReportId), ".docx");
          a.click();
          setTimeout(function () {
            return URL.revokeObjectURL(url);
          }, 3000);
          done("已生成 ✓");
          _context19.n = 13;
          break;
        case 12:
          _context19.p = 12;
          _t24 = _context19.v;
          done("生成失败", 1400);
          pushMsg("agent", "Word 版下载失败：" + _t24.message);
        case 13:
          return _context19.a(2);
      }
    }, _callee19, null, [[4, 7], [2, 12]]);
  })));

  /* ================= 开始检测 ================= */
  /* ⑥ 从这里扩散出去：点下去的位置当圆心，界面切换正好被那层淡色盖住，
     看到的是「我点的地方长出了下一屏」，而不是画面硬切一下。
     扩散有 160ms 的延迟，这期间再点一次会起两个任务，所以加一道时间锁。 */
  var startLock = 0;
  el.startBtn.addEventListener("click", function () {
    var now = Date.now();
    if (now - startLock < 800) return;
    startLock = now;
    var r = el.startBtn.getBoundingClientRect();
    circleReveal(r.left + r.width / 2, r.top + r.height / 2, function () {
      if (ONLINE) runLive();else pushMsg("agent", "离线模式无法检测，请先启动后端（双击 启动.bat）。");
    });
  });

  /* ================= 输入框拖拽 + 发送 ================= */
  var inputGrip = document.querySelector(".input-grip");
  var gripDrag = null;
  inputGrip.addEventListener("pointerdown", function (e) {
    gripDrag = {
      startY: e.clientY,
      startH: el.identityInput.offsetHeight
    };
    inputGrip.classList.add("dragging");
    document.body.classList.add("no-select");
    try {
      inputGrip.setPointerCapture(e.pointerId);
    } catch (err) {}
    e.preventDefault();
  });
  inputGrip.addEventListener("pointermove", function (e) {
    if (!gripDrag) return;
    el.identityInput.style.height = Math.max(58, Math.min(260, gripDrag.startH + gripDrag.startY - e.clientY)) + "px";
  });
  var endGrip = function endGrip() {
    if (!gripDrag) return;
    gripDrag = null;
    inputGrip.classList.remove("dragging");
    document.body.classList.remove("no-select");
  };
  inputGrip.addEventListener("pointerup", endGrip);
  inputGrip.addEventListener("pointercancel", endGrip);
  el.sendBtn.addEventListener("click", sendFree);
  el.identityInput.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendFree();
    }
  });
  var TEXT_EXTS = ["txt", "md", "markdown", "csv", "json", "html", "htm", "xml", "py", "js", "ts", "java", "c", "cpp", "h", "hpp", "css", "scss", "sql", "log", "yml", "yaml", "svg", "go", "rs", "rb", "php", "sh", "bat", "ini", "toml", "vue", "jsx", "tsx", "r", "scala", "kt", "swift", "dart", "lua", "pl", "pm", "tex", "bib", "env", "gitignore", "dockerfile", "makefile"];
  function handleFiles(files) {
    var _iterator = _createForOfIteratorHelper(files),
      _step;
    try {
      var _loop = function _loop() {
        var f = _step.value;
        if (f.size > 512 * 1024) {
          alert("".concat(f.name, " \u592A\u5927\u4E86\uFF08>512KB\uFF09\uFF0C\u8BF7\u9009\u5C0F\u4E00\u70B9\u7684\u6587\u4EF6"));
          return 1; // continue
        }
        var ext = (f.name.split(".").pop() || "").toLowerCase();
        var isText = TEXT_EXTS.includes(ext) || f.type.startsWith("text/") || f.type === "application/json";
        var reader = new FileReader();
        reader.onload = function (e) {
          pendingFiles.push({
            filename: f.name,
            content: e.target.result,
            isText: isText
          });
          renderFileList();
        };
        if (isText) reader.readAsText(f);else reader.readAsDataURL(f);
      };
      for (_iterator.s(); !(_step = _iterator.n()).done;) {
        if (_loop()) continue;
      }
    } catch (err) {
      _iterator.e(err);
    } finally {
      _iterator.f();
    }
  }
  function renderFileList() {
    el.fileList.innerHTML = "";
    pendingFiles.forEach(function (f, i) {
      var tag = document.createElement("span");
      tag.className = "file-tag";
      tag.innerHTML = "\uD83D\uDCCE ".concat(f.filename, " <span class=\"remove\" data-i=\"").concat(i, "\">\u2715</span>");
      el.fileList.appendChild(tag);
    });
    el.fileList.querySelectorAll(".remove").forEach(function (r) {
      r.addEventListener("click", function () {
        pendingFiles.splice(+r.dataset.i, 1);
        renderFileList();
      });
    });
  }
  el.uploadBtn.addEventListener("click", function () {
    return el.fileInput.click();
  });
  el.fileInput.addEventListener("change", function () {
    handleFiles(el.fileInput.files);
    el.fileInput.value = "";
  });
  el.dropZone.addEventListener("dragover", function (e) {
    e.preventDefault();
    el.dropZone.classList.add("dragover");
  });
  el.dropZone.addEventListener("dragleave", function () {
    return el.dropZone.classList.remove("dragover");
  });
  el.dropZone.addEventListener("drop", function (e) {
    e.preventDefault();
    el.dropZone.classList.remove("dragover");
    if (e.dataTransfer.files.length) handleFiles(e.dataTransfer.files);
  });

  /* ================= 检测前的「了解你」对话 ================= */
  var QUICK = {
    1: ["每天刷两三个小时，刷完就忘", "刷得挺杂，但没留下什么", "主要睡前刷，白天还好"],
    2: ["想少刷一点", "想刷到的东西真能用上", "想少刷又能学到东西"]
  };

  /* 对话模式下快捷芯片换成「一句话」示例，点击直接进主循环；
     手动模式仍用原来的「了解你」两轮问诊短语。 */
  /* 首屏示例句不再写死三条。36 句覆盖「我到底在看什么 / 时段习惯 / 作者内容 /
     想改变什么 / 破茧行动 / 资源博主 / 报告数据 / 说不清的困惑」八个方面；
     每次只露三条，点「↻ 换一批」翻下三条。36 正好 12 批，一轮之内不重样，
     轮完重新洗牌再换一轮，这样每次打开看到的三条也不一定相同。 */
  var AGENT_QUICK_POOL = [/* 我到底在看什么 */
  "分析一下我的信息茧房，出一份报告", "我是不是只盯着一类内容刷？帮我看清楚到底在刷什么", "我的兴趣圈子是不是太窄了，和别人比差在哪", "帮我看看我一直在重复看哪些话题", "我的内容盘子长什么样，能不能画出来给我看", "我想知道算法到底给我贴了什么标签", /* 时段与习惯 */
  "我几点最容易刷进去？是不是总在深夜停不下来", "我一天里哪个时段刷得最凶，有什么规律吗", "我是不是连着刷同一个人就停不下来", "刷完经常一片空白，我到底把时间花哪了", "工作日和周末我的刷法有什么不一样", /* 作者与内容 */
  "我是不是老在看同几个博主，换都换不掉", "我关注的人是不是越来越像，帮我数数", "我看的视频是不是都太短了，从来不点长的", "哪些内容我总是点开又很快划走", /* 想改变什么 */
  "我想少刷一点，但总是控制不住，能帮我吗", "我想刷到的东西真能用上，不是纯消磨时间", "我想把视野打开一点，不知道从哪开始", "我想戒掉睡前刷视频的习惯", "我想知道怎么刷才不算浪费时间", /* 破茧行动 */
  "帮我看看最近是不是一直在刷美食，想换点别的", "给我设计一条破茧路线，一步一步来", "我现在最该跳出来看的是哪个领域", "给我推荐几个我从没看过但可能喜欢的方向", "帮我找点茧外的新入口，别还是老几样", "从明天开始我具体该做哪三件事", "有没有那种一看就想点开的长视频推荐", /* 资源与博主 */
  "给我推几个高质量博主，别是那种标题党", "我想看点有深度的长片，你帮我挑", "有没有跨领域的好内容，我想换换口味", "帮我找些冷门但真有料的账号", /* 报告与数据 */
  "这次和上次的报告比，我有没有进步", "我的「连刷克制」分怎么算的，为什么这么低", "把报告导出成 Word，我要存档", /* 说不清的困惑 */
  "感觉自己被算法困住了，能帮我逃出来吗", "我说不清哪里不对，就是觉得刷得越来越没意思"];
  var quickOrder = null; // 洗牌后的示例句顺序
  var quickCursor = 0; // 当前从哪一条开始露三条
  function shuffledQuick() {
    var a = AGENT_QUICK_POOL.slice();
    for (var i = a.length - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1));
      var tmp = a[i];
      a[i] = a[j];
      a[j] = tmp;
    }
    return a;
  }
  function renderQuick() {
    var box = el.quickReplies;
    if (!box) return;
    var n = intakeAnswers.length;
    var items = agentMode ? [] : n >= 2 ? [] : QUICK[n + 1] || [];
    if (agentMode) {
      if (!quickOrder) quickOrder = shuffledQuick();
      for (var i = 0; i < 3; i++) {
        items.push(quickOrder[(quickCursor + i) % quickOrder.length]);
      }
    }
    box.innerHTML = "";
    items.forEach(function (t) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "quick-chip";
      b.textContent = t;
      b.addEventListener("click", function () {
        if (agentMode) {
          agentSend(t);
          return;
        }
        if (intakeBusy) return;
        pushMsg("user", t);
        sendIntake(t);
      });
      box.appendChild(b);
    });
    if (agentMode) {
      var more = document.createElement("button");
      more.type = "button";
      more.className = "quick-chip quick-refresh";
      more.textContent = "↻ 换一批";
      more.title = "换三个问题看看：一共 36 句，覆盖茧房、习惯、破茧、资源等好多方面";
      more.addEventListener("click", function () {
        quickCursor = (quickCursor + 3) % quickOrder.length;
        if (quickCursor === 0) quickOrder = shuffledQuick();
        renderQuick();
      });
      box.appendChild(more);
    }
    box.classList.toggle("has-items", items.length > 0);
  }
  var INTAKE = {
    greeting: "开始之前先聊两句，这比数据本身更重要。\n\n你自己怎么评价现在刷视频的状态？比如有没有「刷了两小时，回想起来一片空白」的时候？",
    second: function second(q) {
      return "\u300C".concat(q, "\u300D\u2014\u2014\u8FD9\u4E2A\u6211\u8BB0\u4E0B\u4E86\u3002\n\n\u518D\u95EE\u4E00\u53E5\uFF08\u4E0D\u60F3\u7B54\u4E5F\u53EF\u4EE5\uFF0C\u76F4\u63A5\u70B9\u300C\u5F00\u59CB\u68C0\u6D4B\u300D\uFF09\uFF1A\u4F60\u66F4\u60F3\u8981\u300C\u5C11\u5237\u4E00\u70B9\u300D\uFF0C\u8FD8\u662F\u300C\u5237\u5230\u7684\u4E1C\u897F\u771F\u80FD\u7528\u4E0A\u300D\uFF1F");
    },
    done: function done() {
      return "好，你的情况我大概清楚了。\n\n左边挑一个数据来源，点「开始检测」——我会把你的自述和真实记录放在一起看。";
    }
  };
  function quoteOf(text) {
    var t = text.replace(/\s+/g, " ").trim();
    return t.length > 16 ? t.slice(0, 16) + "…" : t;
  }
  function sendIntake(_x15) {
    return _sendIntake.apply(this, arguments);
  }
  function _sendIntake() {
    _sendIntake = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee48(text) {
      var n, p, tw, reply, d, _t53;
      return _regenerator().w(function (_context48) {
        while (1) switch (_context48.p = _context48.n) {
          case 0:
            if (!intakeBusy) {
              _context48.n = 1;
              break;
            }
            return _context48.a(2);
          case 1:
            intakeBusy = true;
            intakeAnswers.push(text);
            intakeHistory.push({
              role: "user",
              content: text
            });
            n = intakeAnswers.length;
            if (el.intakeHint) el.intakeHint.textContent = n >= 2 ? "了解完成" : "\u5DF2\u4E86\u89E3 ".concat(n, "/2");
            // 说完这一句就该点亮「开始检测」：以前只在函数末尾刷新状态，
            // 要等模型流式回复跑完（几十秒甚至超时）才亮，用户看到的就是
            // 「我明明说话了，按钮还是灰的」。按钮状态不该被网络快慢绑架。
            updateStartState();
            p = pushMsg("agent", "思考中", true);
            _context48.p = 2;
            tw = makeTypewriter(p, el.chatLog, function (t, streaming) {
              return renderRich(p, t, streaming);
            });
            reply = "";
            if (!ONLINE) {
              _context48.n = 7;
              break;
            }
            _context48.p = 3;
            _context48.n = 4;
            return chatStream({
              message: text,
              report_id: "",
              history: intakeHistory,
              session_id: agentSessionId,
              page_state: {
                stage: "intake",
                step: n,
                sample: currentSample,
                analyzed: false
              }
            }, function (t) {
              if (p.classList.contains("typing")) {
                p.classList.remove("typing");
                p.classList.add("streaming");
                p.textContent = "";
              }
              tw.push(t);
            }, null);
          case 4:
            d = _context48.v;
            _context48.n = 5;
            return tw.flush();
          case 5:
            reply = d && d.reply || "";
            _context48.n = 7;
            break;
          case 6:
            _context48.p = 6;
            _t53 = _context48.v;
            reply = "";
          case 7:
            if (!reply) {
              tw.finishNow();
              reply = n === 1 ? INTAKE.second(quoteOf(text)) : INTAKE.done();
            }
            p.classList.remove("typing", "streaming");
            renderRich(p, reply, false);
            intakeHistory.push({
              role: "assistant",
              content: reply
            });
            el.chatLog.scrollTop = el.chatLog.scrollHeight;
          case 8:
            _context48.p = 8;
            // 打字机 / 渲染 / 网络任何一处抛错都要放锁并刷新状态，
            // 否则 intakeBusy 永远为 true，后面每一句都被 if (intakeBusy) return 静默吞掉。
            intakeBusy = false;
            renderQuick();
            updateStartState();
            return _context48.f(8);
          case 9:
            return _context48.a(2);
        }
      }, _callee48, null, [[3, 6], [2,, 8, 9]]);
    }));
    return _sendIntake.apply(this, arguments);
  }
  /* IE11 兜底：没有 ReadableStream / TextDecoder，读不了流。
     改走 /api/chat（一次性返回，后端和流式版共用同一套逻辑），
     拿到整段再交给打字机慢慢打，观感差别只是"等一会儿然后一次性出现"。 */
  function chatStreamFallback(_x16, _x17) {
    return _chatStreamFallback.apply(this, arguments);
  }
  function _chatStreamFallback() {
    _chatStreamFallback = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee49(payload, onDelta) {
      var r, d, reply;
      return _regenerator().w(function (_context49) {
        while (1) switch (_context49.n) {
          case 0:
            console.log("[Viewsprouter] → POST /api/chat（IE 非流式兜底）");
            _context49.n = 1;
            return fetch(API + "/api/chat", {
              method: "POST",
              headers: {
                "Content-Type": "application/json"
              },
              body: JSON.stringify(payload)
            });
          case 1:
            r = _context49.v;
            if (r.ok) {
              _context49.n = 2;
              break;
            }
            throw new Error("HTTP " + r.status);
          case 2:
            _context49.n = 3;
            return r.json();
          case 3:
            d = _context49.v;
            if (!(d && d.error)) {
              _context49.n = 4;
              break;
            }
            throw new Error(d.reply || "对话失败");
          case 4:
            reply = d && d.reply || "";
            if (reply && onDelta) onDelta(reply);
            return _context49.a(2, {
              reply: reply,
              files: d && d.files || [],
              need_confirm: d && d.need_confirm || null
            });
        }
      }, _callee49);
    }));
    return _chatStreamFallback.apply(this, arguments);
  }
  /* 流式对话：逐帧读 SSE，边收边渲染。
     不用 EventSource：它只能 GET，发不了消息体；这里用 fetch + ReadableStream 手动解帧。 */
  function chatStream(_x18, _x19, _x20) {
    return _chatStream.apply(this, arguments);
  }
  function _chatStream() {
    _chatStream = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee50(payload, onDelta, onTool) {
      var r, reader, dec, buf, out, _yield$reader$read, value, done, idx, _loop2, _ret;
      return _regenerator().w(function (_context51) {
        while (1) switch (_context51.n) {
          case 0:
            if (!(!window.ReadableStream || !window.TextDecoder)) {
              _context51.n = 2;
              break;
            }
            _context51.n = 1;
            return chatStreamFallback(payload, onDelta);
          case 1:
            return _context51.a(2, _context51.v);
          case 2:
            console.log("[Viewsprouter] → POST /api/chat/stream（流式）");
            _context51.n = 3;
            return fetch(API + "/api/chat/stream", {
              method: "POST",
              headers: {
                "Content-Type": "application/json"
              },
              body: JSON.stringify(payload)
            });
          case 3:
            r = _context51.v;
            if (!(!r.ok || !r.body)) {
              _context51.n = 4;
              break;
            }
            throw new Error("HTTP " + r.status);
          case 4:
            reader = r.body.getReader();
            dec = new TextDecoder("utf-8");
            buf = "";
            out = {
              reply: "",
              files: [],
              need_confirm: null
            };
          case 5:
            if (!true) {
              _context51.n = 12;
              break;
            }
            _context51.n = 6;
            return reader.read();
          case 6:
            _yield$reader$read = _context51.v;
            value = _yield$reader$read.value;
            done = _yield$reader$read.done;
            if (!done) {
              _context51.n = 7;
              break;
            }
            return _context51.a(3, 12);
          case 7:
            buf += dec.decode(value, {
              stream: true
            });
            idx = void 0;
            _loop2 = /*#__PURE__*/_regenerator().m(function _loop2() {
              var frame, ev, data, d, _t54;
              return _regenerator().w(function (_context50) {
                while (1) switch (_context50.p = _context50.n) {
                  case 0:
                    frame = buf.slice(0, idx);
                    buf = buf.slice(idx + 2);
                    ev = "message", data = "";
                    frame.split("\n").forEach(function (line) {
                      if (line.startsWith("event:")) ev = line.slice(6).trim();else if (line.startsWith("data:")) data += line.slice(5).trim();
                    });
                    if (data) {
                      _context50.n = 1;
                      break;
                    }
                    return _context50.a(2, 0);
                  case 1:
                    d = null;
                    _context50.p = 2;
                    d = JSON.parse(data);
                    _context50.n = 4;
                    break;
                  case 3:
                    _context50.p = 3;
                    _t54 = _context50.v;
                    return _context50.a(2, 0);
                  case 4:
                    if (!(ev === "delta")) {
                      _context50.n = 5;
                      break;
                    }
                    out.reply += d.t || "";
                    if (onDelta) onDelta(d.t || "");
                    _context50.n = 8;
                    break;
                  case 5:
                    if (!(ev === "tool")) {
                      _context50.n = 6;
                      break;
                    }
                    if (onTool) onTool(d);
                    _context50.n = 8;
                    break;
                  case 6:
                    if (!(ev === "done")) {
                      _context50.n = 7;
                      break;
                    }
                    out.reply = d.reply || out.reply;
                    out.files = d.files || [];
                    out.need_confirm = d.need_confirm || null;
                    _context50.n = 8;
                    break;
                  case 7:
                    if (!(ev === "error")) {
                      _context50.n = 8;
                      break;
                    }
                    throw new Error(d.message || "对话失败");
                  case 8:
                    return _context50.a(2);
                }
              }, _loop2, null, [[2, 3]]);
            });
          case 8:
            if (!((idx = buf.indexOf("\n\n")) >= 0)) {
              _context51.n = 11;
              break;
            }
            return _context51.d(_regeneratorValues(_loop2()), 9);
          case 9:
            _ret = _context51.v;
            if (!(_ret === 0)) {
              _context51.n = 10;
              break;
            }
            return _context51.a(3, 8);
          case 10:
            _context51.n = 8;
            break;
          case 11:
            _context51.n = 5;
            break;
          case 12:
            return _context51.a(2, out);
        }
      }, _callee50);
    }));
    return _chatStream.apply(this, arguments);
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
    var re = /(\*\*[^*\n]+\*\*|__[^_\n]+__|~~[^~\n]+~~|`[^`\n]+`|\*[^*\n]+\*|\[[^\]\n]+\]\([^)\s]+\))/g;
    var last = 0;
    var m;
    var put = function put(s) {
      // 走到这里的都是没被上面规则认领的普通文字：星星月亮一律抹掉
      var clean = s.replace(/\*/g, "");
      if (clean) el.appendChild(document.createTextNode(clean));
    };
    while ((m = re.exec(text)) !== null) {
      if (m.index > last) put(text.slice(last, m.index));
      var tok = m[0];
      if (tok.startsWith("**") || tok.startsWith("__")) {
        var b = document.createElement("b");
        b.textContent = tok.slice(2, -2);
        el.appendChild(b);
      } else if (tok.startsWith("~~")) {
        var s = document.createElement("s");
        s.textContent = tok.slice(2, -2);
        el.appendChild(s);
      } else if (tok.startsWith("`")) {
        var c = document.createElement("code");
        c.className = "inline";
        c.textContent = tok.slice(1, -1);
        el.appendChild(c);
      } else if (tok.startsWith("[")) {
        var mm = tok.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
        var a = document.createElement("a");
        a.className = "md-a";
        a.textContent = mm && mm[1] || tok;
        a.href = mm && mm[2] || "#";
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        el.appendChild(a);
      } else {
        var i = document.createElement("i");
        i.textContent = tok.slice(1, -1);
        el.appendChild(i);
      }
      last = m.index + tok.length;
    }
    if (last < text.length) put(text.slice(last));
  }
  function buildMdTable(rows) {
    var wrap = document.createElement("span");
    wrap.className = "md-tablewrap";
    var tb = document.createElement("table");
    tb.className = "md-table";
    var headDone = false;
    rows.forEach(function (r, idx) {
      if (/^\s*\|[\s:|-]+\|\s*$/.test(r)) {
        headDone = true;
        return;
      } // |---|:--| 分隔行不显示
      var cells = r.trim().replace(/^\|/, "").replace(/\|$/, "").split("|");
      var tr = document.createElement("tr");
      cells.forEach(function (c) {
        var cell = document.createElement(idx === 0 && !headDone ? "th" : "td");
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
    if (streaming) text = text.replace(/[*_~`]+$/, ""); // 末尾半截标记先抹掉，别闪星号
    var lines = text.split("\n");
    var i = 0;
    while (i < lines.length) {
      var line = lines[i].replace(/\s+$/, "");
      if (/^\s*\|.*\|\s*$/.test(line)) {
        var rows = [];
        while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) {
          rows.push(lines[i]);
          i++;
        }
        frag.appendChild(buildMdTable(rows));
        continue;
      }
      if (/^\s*([-*_])\s*\1\s*\1[\s\-*_]*$/.test(line)) {
        var hr = document.createElement("span");
        hr.className = "md-hr";
        frag.appendChild(hr);
        i++;
        continue;
      }
      var h = line.match(/^\s{0,3}(#{1,6})\s+(.*)$/);
      if (h) {
        var _d2 = document.createElement("span");
        _d2.className = "md-h" + (h[1].length <= 2 ? " md-h1" : "");
        inlineInto(_d2, h[2].replace(/\s*#+\s*$/, ""));
        frag.appendChild(_d2);
        i++;
        continue;
      }
      var li = line.match(/^\s*[-*•]\s+(.*)$/);
      if (li) {
        var _d3 = document.createElement("span");
        _d3.className = "md-li";
        var dot = document.createElement("span");
        dot.className = "md-dot";
        dot.textContent = "•";
        var s = document.createElement("span");
        s.className = "md-lt";
        inlineInto(s, li[1]);
        _d3.appendChild(dot);
        _d3.appendChild(s);
        frag.appendChild(_d3);
        i++;
        continue;
      }
      var ol = line.match(/^\s*(\d{1,2})[.)]\s+(.*)$/);
      if (ol) {
        var _d4 = document.createElement("span");
        _d4.className = "md-li";
        var _dot = document.createElement("span");
        _dot.className = "md-dot md-num";
        _dot.textContent = ol[1] + ".";
        var _s = document.createElement("span");
        _s.className = "md-lt";
        inlineInto(_s, ol[2]);
        _d4.appendChild(_dot);
        _d4.appendChild(_s);
        frag.appendChild(_d4);
        i++;
        continue;
      }
      var q = line.match(/^\s*>\s?(.*)$/);
      if (q) {
        var _d5 = document.createElement("span");
        _d5.className = "md-q";
        inlineInto(_d5, q[1]);
        frag.appendChild(_d5);
        i++;
        continue;
      }
      if (!line.trim()) {
        var g = document.createElement("span");
        g.className = "md-gap";
        frag.appendChild(g);
        i++;
        continue;
      }
      var d = document.createElement("span");
      d.className = "md-p";
      inlineInto(d, line);
      frag.appendChild(d);
      i++;
    }
  }

  /* 太长的回复默认折起来：用户抱怨「看不下去」时，先给他一个能一眼扫完的高度 */
  function maybeFold(pEl) {
    var host = pEl.parentElement;
    if (!host) return;
    var old = host.querySelector(".md-more");
    if (old) old.remove();
    pEl.classList.remove("folded");
    if (pEl.scrollHeight < 520) return;
    pEl.classList.add("folded");
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "md-more";
    btn.textContent = "展开全文";
    btn.addEventListener("click", function () {
      var folded = pEl.classList.toggle("folded");
      btn.textContent = folded ? "展开全文" : "收起";
    });
    host.insertBefore(btn, pEl.nextSibling);
  }
  function renderRich(pEl, raw, streaming) {
    var text = raw || "";
    var frag = document.createDocumentFragment();
    // 按 ``` 切分：偶数段是普通文本，奇数段是代码块
    var parts = text.split("```");
    parts.forEach(function (seg, i) {
      if (i % 2 === 0) {
        appendPlain(frag, seg, streaming);
        return;
      }
      var closed = i < parts.length - 1; // 后面还有 ``` 才算写完
      if (!closed) {
        // 还没收尾：先当普通文本显示，避免代码块边打边跳
        appendPlain(frag, "```" + seg, streaming);
        return;
      }
      // 第一行通常是语言标识（python / js …），不显示
      var body = seg.replace(/^[a-zA-Z0-9_+#-]*\r?\n/, "");
      var code = document.createElement("code");
      code.className = "codeblock";
      code.textContent = body.replace(/\n$/, "");
      if (!streaming) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "code-copy";
        btn.textContent = "复制";
        btn.addEventListener("click", function () {
          var done = function done() {
            btn.textContent = "已复制";
            setTimeout(function () {
              return btn.textContent = "复制";
            }, 1200);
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
      var caret = document.createElement("span");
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
    var q = []; // 待显示的字符队列（按码点拆，避免把 emoji 拆坏）
    var timer = null;
    var drained = null; // 队列排空后要执行的回调（收尾等待用）
    var shown = ""; // 已经显示出去的文本

    // 节奏：常态约 30~75 字/秒（明显能看见一个字一个字往外冒），
    // 只有积压特别多时才加速，免得长回复要等半天
    var tickMs = function tickMs(n) {
      return n < 40 ? 32 : n < 120 ? 26 : n < 300 ? 20 : 14;
    };
    var perTick = function perTick(n) {
      return n < 40 ? 1 : n < 120 ? 2 : n < 300 ? 3 : 6;
    };
    var _step2 = function step() {
      if (!q.length) {
        timer = null;
        if (drained) {
          var f = drained;
          drained = null;
          f();
        }
        return;
      }
      shown += q.splice(0, perTick(q.length)).join("");
      if (render) render(shown, true);else pEl.textContent = shown;
      if (scrollEl) scrollEl.scrollTop = scrollEl.scrollHeight;
      timer = setTimeout(_step2, tickMs(q.length));
    };
    return {
      text: function text() {
        return shown;
      },
      push: function push(text) {
        if (!text) return;
        // 用 apply 而不是展开运算符：转成 ES5 后展开会引入 Babel 辅助函数，
        // 而 tests/test_typewriter.js 是把这个函数单独抽出来跑的
        q.push.apply(q, Array.from(text));
        if (!timer) timer = setTimeout(_step2, 0);
      },
      /* 队列排空后再 resolve：done 帧到了也要等字打完，否则会瞬间补全、前功尽弃 */flush: function flush() {
        return new Promise(function (resolve) {
          if (!q.length && !timer) return resolve();
          drained = resolve;
        });
      },
      /* 出错/兜底时立即放完，别让半截文字卡住 */finishNow: function finishNow() {
        q.length = 0;
        if (timer) {
          clearTimeout(timer);
          timer = null;
        }
        if (drained) {
          var f = drained;
          drained = null;
          f();
        }
      }
    };
  }
  function sendFree() {
    var text = el.identityInput.value.trim();
    if (!text) return;
    el.identityInput.value = "";
    // 对话模式：这一句就是任务本身，直接交给主循环拆步骤、调工具、出成果
    if (agentMode) {
      agentSend(text);
      return;
    }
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
    var p = pushMsg("agent", "思考中", true);
    if (!ONLINE) {
      p.classList.remove("typing");
      p.textContent = "离线模式无法对话，请先启动后端（双击 启动.bat）。";
      el.chatLog.scrollTop = el.chatLog.scrollHeight;
      return;
    }
    chatHistory.push({
      role: "user",
      content: text
    });
    var attachments = pendingFiles.map(function (f) {
      return {
        filename: f.filename,
        content: f.isText ? f.content : "[二进制文件]",
        isText: f.isText
      };
    });
    pendingFiles = [];
    renderFileList();
    var payload = {
      message: text,
      report_id: lastReportId || "",
      history: chatHistory,
      session_id: agentSessionId,
      page_state: {
        sample: currentSample || "",
        analyzed: analyzed
      },
      attachments: attachments
    };

    // 工具调用的痕迹挂在气泡下方（一句话说清「刚才查了什么」），不打断正文
    var toolBox = null;
    var onTool = function onTool(d) {
      if (!toolBox) {
        toolBox = document.createElement("div");
        toolBox.className = "ai-tools";
        (p.parentElement || p).appendChild(toolBox);
      }
      var chip = document.createElement("span");
      chip.className = "ai-tool" + (d.ok ? "" : " fail");
      var secs = d.duration_ms ? (d.duration_ms / 1000).toFixed(1) + "s" : "";
      chip.textContent = (d.ok ? "✓ " : "✕ ") + (d.display || d.name) + (secs ? " · " + secs : "");
      chip.title = d.summary || "";
      toolBox.appendChild(chip);
      el.chatLog.scrollTop = el.chatLog.scrollHeight;
    };
    var tw = makeTypewriter(p, el.chatLog, function (t, streaming) {
      return renderRich(p, t, streaming);
    });
    chatStream(payload, function (t) {
      if (p.classList.contains("typing")) {
        p.classList.remove("typing");
        p.classList.add("streaming");
        p.textContent = "";
      }
      tw.push(t);
    }, onTool).then(/*#__PURE__*/function () {
      var _ref17 = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee20(data) {
        var reply, ok, r2, d2, fd, _iterator2, _step3, f, a, last, _t25;
        return _regenerator().w(function (_context20) {
          while (1) switch (_context20.p = _context20.n) {
            case 0:
              _context20.n = 1;
              return tw.flush();
            case 1:
              // 字打完再定稿，否则 done 一到就瞬间补全
              p.classList.remove("typing", "streaming");
              reply = data.reply || "（无回复）";
              renderRich(p, reply, false);

              // 危险操作：AI 要覆盖已有文件时，先问用户
              if (!data.need_confirm) {
                _context20.n = 8;
                break;
              }
              _context20.n = 2;
              return askConfirm(data.need_confirm.message, {
                title: "覆盖文件确认",
                yes: "覆盖",
                no: "保留原文件"
              });
            case 2:
              ok = _context20.v;
              _context20.p = 3;
              _context20.n = 4;
              return fetch(API + "/api/chat/confirm", {
                method: "POST",
                headers: {
                  "Content-Type": "application/json"
                },
                body: JSON.stringify({
                  id: data.need_confirm.id,
                  allow: ok
                })
              });
            case 4:
              r2 = _context20.v;
              _context20.n = 5;
              return r2.json();
            case 5:
              d2 = _context20.v;
              reply = d2.reply || (ok ? "已覆盖。" : "已取消。");
              if (d2.files) data.files = d2.files;
              _context20.n = 7;
              break;
            case 6:
              _context20.p = 6;
              _t25 = _context20.v;
              reply = "确认请求发送失败：" + _t25;
            case 7:
              renderRich(p, reply, false);
            case 8:
              if (data.files && data.files.length > 0) {
                fd = document.createElement("div");
                fd.style.cssText = "margin-top:8px;display:flex;flex-wrap:wrap;gap:8px";
                _iterator2 = _createForOfIteratorHelper(data.files);
                try {
                  for (_iterator2.s(); !(_step3 = _iterator2.n()).done;) {
                    f = _step3.value;
                    a = document.createElement("a");
                    a.href = (ONLINE ? API : "") + f.url + "?download=1";
                    a.textContent = "📄 " + f.filename;
                    a.setAttribute("download", f.filename);
                    a.style.cssText = "display:inline-block;padding:4px 12px;background:#e8f4f8;border-radius:6px;color:#1a73e8;text-decoration:none;font-size:13px;cursor:pointer";
                    fd.appendChild(a);
                  }
                } catch (err) {
                  _iterator2.e(err);
                } finally {
                  _iterator2.f();
                }
                p.appendChild(fd);
                last = data.files[data.files.length - 1]; // 只有 HTML 才适合内嵌预览；Word/Excel 只能下载
                if (/\.html?$/i.test(last.filename)) {
                  el.reportArea.innerHTML = "<iframe class=\"report-iframe\" src=\"".concat(ONLINE ? API : "", "/api/artifact/").concat(last.filename, "\"></iframe>");
                }
              }
              chatHistory.push({
                role: "assistant",
                content: reply
              });
              el.chatLog.scrollTop = el.chatLog.scrollHeight;
            case 9:
              return _context20.a(2);
          }
        }, _callee20, null, [[3, 6]]);
      }));
      return function (_x21) {
        return _ref17.apply(this, arguments);
      };
    }()).catch(function (e) {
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
    var home = $("home");
    if (!home) return;
    var closed = false;

    // 调试 / 直达参数下不挡首页（?phase= / ?guide= 要直接看到对应界面）
    var q0 = new URLSearchParams(location.search);
    if (q0.get("phase") || q0.get("guide") || q0.get("mode") === "classic") {
      home.hidden = true;
      closed = true;
    }
    function markRail(name) {
      Array.prototype.forEach.call(document.querySelectorAll(".rail-item"), function (b) {
        b.classList.toggle("on", b.getAttribute("data-rail") === name);
      });
    }
    function closeHome() {
      if (closed) return;
      closed = true;
      if (window.__vwPush) window.__vwPush("work"); // 进入工作台 → 记一条历史（供返回箭头回首页）
      home.classList.add("is-leaving");
      setTimeout(function () {
        home.hidden = true;
      }, 300);
      // 关掉后把焦点交回工作台输入框
      setTimeout(function () {
        if (el.identityInput) el.identityInput.focus();
      }, 320);
    }
    function replaySprout() {
      // 重播绿芽破土：容器上浮淡入 + 茎顶出 + 两叶依次舒展
      // 关键：动画挂在内层 .sp-arc/.sp-stem/.sp-leaf-l/.sp-leaf-r 上（带 both 会停在终态），
      // 必须一并重置，否则点「功能首页」回来只会看到长好的绿芽，不会重新出土。
      var logo = $("homeLogo");
      if (!logo) return;
      var nodes = [logo].concat(Array.prototype.slice.call(logo.querySelectorAll(".sp-arc, .sp-stem, .sp-leaf-l, .sp-leaf-r")));
      nodes.forEach(function (n) {
        n.style.animation = "none";
      });
      void logo.offsetWidth; // 强制重排：让 none 生效到整棵子树
      nodes.forEach(function (n) {
        n.style.animation = "";
      }); // 恢复 → CSS 动画从头播
    }
    function openHome() {
      // 回到简洁首页：清掉淡出态并重新触发出场动画
      home.hidden = false;
      home.classList.remove("is-leaving");
      closed = false;
      replaySprout();
      markRail("home");
      if (window.__vwPush && !window.__vwPopNav) window.__vwPush("home"); // 主动回首页记历史；popstate 恢复不重复记
      setTimeout(function () {
        var hi = $("homeInput");
        if (hi) hi.focus();
      }, 60);
    }
    window.__vwCloseHome = closeHome; // 供工作台内部在需要时主动收起首页
    window.__vwOpenHome = openHome; // 供左栏 / 品牌入口回首页

    function runTask(text) {
      var t = String(text || "").trim();
      if (!t) return;
      closeHome();
      // 略等淡出，再送进 Agent 主循环（用户看到的是"首页淡出 → 对话里出现这句"）
      setTimeout(function () {
        if (agentMode) agentSend(t);else {
          if (el.identityInput) el.identityInput.value = t;
          sendFree();
        }
      }, 240);
    }
    var hInput = $("homeInput");
    var hSend = $("homeSendBtn");
    if (hSend) hSend.addEventListener("click", function () {
      return runTask(hInput && hInput.value);
    });
    if (hInput) hInput.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        runTask(hInput.value);
      }
    });
    if ($("homeUploadBtn")) $("homeUploadBtn").addEventListener("click", function () {
      closeHome();
      setTimeout(function () {
        if (el.fileInput) el.fileInput.click();
      }, 300);
    });
    if ($("homeSkip")) $("homeSkip").addEventListener("click", closeHome);
    var ENTRY_TASKS = {
      detect: "帮我看看最近是不是一直在刷同一类内容，我想知道自己的信息茧长什么样",
      route: "给我一份能真正换换口味的破茧路线，最好是具体能看到的内容"
    };
    /* 首页功能卡（检测信息茧 / 破茧路线）：先走「新对话」那条完整路径，再把预设问题
       填进输入框，不自动发送。这样进到的页面和点「新对话」一模一样——新会话 id、
       不沿用上一条对话的数据和报告、对话流清空；用户按回车或点发送才开跑。
       之前这里直接 runTask()，会拿旧会话的数据立刻跑起来，页面状态与新对话对不上。 */
    function runFreshEntry(text) {
      var t = String(text || "").trim();
      if (!t) return;
      closeHome();
      setTimeout(function () {
        var ns = $("newSessionBtn");
        if (ns && !ns.hidden) ns.click(); // 与左栏「＋ 新对话」同一个处理器，不另写一套重置
        markRail("home");
        setTimeout(function () {
          if (el.identityInput) {
            el.identityInput.value = t;
            el.identityInput.focus();
          }
        }, 150);
      }, 300);
    }
    Array.prototype.forEach.call(document.querySelectorAll(".home-entry"), function (card) {
      card.addEventListener("click", function () {
        var go = card.getAttribute("data-go");
        if (go === "detect" || go === "route") {
          runFreshEntry(ENTRY_TASKS[go]);
          return;
        }
        if (go === "history") {
          closeHome();
          markRail("history");
          setTimeout(function () {
            if (el.historyBtn) el.historyBtn.click();
          }, 300);
          return;
        }
        if (go === "upload") {
          closeHome();
          markRail("upload");
          setTimeout(function () {
            // 手动模式左栏有 B站/抖音；对话模式也应能采集：提示一句并打开文件选择
            pushMsg("agent", "想从本机文件导入观看记录，直接把 CSV 拖进来或点下面的 📎；要连 B站/抖音采集，切到「手动模式」后在左栏选数据源。");
            if (el.fileInput) el.fileInput.click();
          }, 300);
          return;
        }
      });
    });
    if ($("homeKeyBtn")) $("homeKeyBtn").addEventListener("click", function () {
      if (el.keyFolderBtn) el.keyFolderBtn.click();
    });
    if ($("homeGuideBtn")) $("homeGuideBtn").addEventListener("click", function () {
      var g = $("guideOpen");
      if (g) g.click();
    });

    /* ---- 常驻左栏（对话产品形态）---- */
    if ($("railBrand")) $("railBrand").addEventListener("click", openHome);
    if ($("railNew")) $("railNew").addEventListener("click", function () {
      closeHome();
      setTimeout(function () {
        var ns = $("newSessionBtn");
        if (ns) ns.click();
      }, 300);
      markRail("home");
    });

    // 点历史会话 → 关首页、打开对应报告、高亮当前项
    var sessionsBox = $("railSessions");
    if (sessionsBox) {
      sessionsBox.addEventListener("click", function (e) {
        var conv = e.target.closest(".rail-conv");
        if (!conv) return;
        var rid = conv.getAttribute("data-rid");
        if (!rid) return;
        closeHome();
        Array.prototype.forEach.call(sessionsBox.querySelectorAll(".rail-conv"), function (c) {
          return c.classList.remove("on");
        });
        conv.classList.add("on");
        setTimeout(function () {
          if (typeof openDrawer === "function") openDrawer(rid);
        }, 260);
      });
    }
    // 搜索历史对话：按标题/时间过滤已渲染的会话项
    var railSearch = $("railSearch");
    if (railSearch) railSearch.addEventListener("input", function () {
      var kw = String(railSearch.value || "").trim().toLowerCase();
      Array.prototype.forEach.call(document.querySelectorAll(".rail-conv"), function (c) {
        var hit = !kw || (c.textContent || "").toLowerCase().indexOf(kw) >= 0;
        c.style.display = hit ? "" : "none";
      });
      Array.prototype.forEach.call(document.querySelectorAll(".rail-group"), function (g) {
        var any = Array.prototype.some.call(g.querySelectorAll(".rail-conv"), function (c) {
          return c.style.display !== "none";
        });
        g.style.display = any ? "" : "none";
      });
    });
    Array.prototype.forEach.call(document.querySelectorAll(".rail-item"), function (b) {
      b.addEventListener("click", function () {
        var go = b.getAttribute("data-rail");
        if (go === "home") {
          openHome();
          return;
        }
        if (go === "key") {
          if (el.keyFolderBtn) el.keyFolderBtn.click();
          return;
        }
        if (go === "guide") {
          var g = $("guideOpen");
          if (g) g.click();
          return;
        }
        if (go === "mode") {
          var m = $("modeToggleBtn");
          if (m) m.click();
          return;
        }
        // 桌面快捷方式：按钮自己的点击处理在 initDeskBtn 里，这里直接返回。
        // 以前转发到顶栏的 #deskBtn.click()——顶栏按钮 11-19 删了，
        // 若还转发给同一个元素会自己点自己、无限递归。
        if (go === "desk") return;
        if (go === "skill") {
          skillPanel.open();
          return;
        }
        if (go === "agents") {
          closeHome();
          agentPanel.open();
          return;
        }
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
    if (!window.history || !window.history.pushState) return; // 老浏览器降级：无路由，功能照常

    var home = $("home");
    // 初始视图：agent 模式下首页可见就是 home，否则 work
    var initial = home && !home.hidden ? "home" : "work";
    try {
      history.replaceState({
        vw: initial,
        rid: ""
      }, "", location.href);
    } catch (e) {/* file:// 等场景忽略 */}
    window.__vwPopNav = false;
    window.__vwPush = function (view, rid) {
      if (window.__vwPopNav) return; // popstate 恢复时不再压栈
      try {
        var st = {
          vw: view,
          rid: rid || ""
        };
        var cur = history.state;
        if (cur && cur.vw === view && cur.rid === st.rid) return; // 同一视图不重复压
        history.pushState(st, "", location.href);
      } catch (e) {/* 忽略 */}
    };
    function restore(st) {
      var v = st && st.vw;
      // 报告抽屉 / Skill 面板 / 协作面板都是叠在视图上的浮层：返回时先收浮层，
      // 不再让浏览器后退一步就退出整个页面。
      if (v !== "skill" && typeof window.__vwSkillIsOpen === "function" && window.__vwSkillIsOpen() && typeof window.__vwSkillClose === "function") {
        window.__vwSkillClose();
      }
      if (v !== "agents" && typeof window.__vwAgentsIsOpen === "function" && window.__vwAgentsIsOpen() && typeof window.__vwAgentsClose === "function") {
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
          if (typeof closeDrawer === "function") closeDrawer({
            silent: true
          });
          if (typeof window.__vwOpenHome === "function") window.__vwOpenHome();
        } else if (v === "report") {
          if (typeof window.__vwCloseHome === "function") window.__vwCloseHome();
          if (st.rid && typeof openDrawer === "function") openDrawer(st.rid);
        } else {
          // work
          if (typeof window.__vwCloseHome === "function") window.__vwCloseHome();
          // 【用户要求】问了几句话后回到工作台，不再把开着的报告关掉。
          if (typeof closeDrawer === "function") closeDrawer({
            silent: true
          });
        }
      } finally {
        // 让本轮的 setTimeout（如 closeHome 的 300ms 淡出）跑完前保持抑制，下一帧再放开
        setTimeout(function () {
          window.__vwPopNav = false;
        }, 60);
      }
    }
    window.addEventListener("popstate", function (e) {
      restore(e.state || {
        vw: "work"
      });
    });
  })();

  /* ================= 启动 ================= */
  var _q = new URLSearchParams(location.search);
  // 调试用：?phase=running / ?phase=done 可直接预览对应布局
  var _ph = _q.get("phase");
  setPhase(["intake", "running", "done"].includes(_ph) ? _ph : "intake");
  applyMode();
  updateStartState();

  /* 新对话没数据、但本机根目录还留着上次导入/采集的记录时，明确提示并沿用：
     否则用户「刚导入几千条，一开新对话就只剩 2 条」，会以为数据丢了（11-25 反馈）。 */
  if (ONLINE) {
    fetch(withSid(API + "/api/data-status"), {
      cache: "no-store"
    }).then(function (r) {
      return r.json();
    }).then(function (s) {
      if (dataReady || running) return;
      var sh = s && s.shared;
      if (!sh || !sh.has) return;
      currentSample = sh.sample || "imported";
      lastImportedLabel = "上次导入的记录";
      dataReady = true;
      pushMsg("agent", "\u68C0\u6D4B\u5230\u4F60\u4E4B\u524D\u5BFC\u5165/\u91C7\u96C6\u8FC7 ".concat(sh.rows, " \u6761\u8BB0\u5F55\uFF0C\u5DF2\u81EA\u52A8\u6CBF\u7528\uFF1B\u60F3\u91CD\u65B0\u91C7\u96C6\u5C31\u70B9\u5DE6\u680F\u5BF9\u5E94\u7684\u91C7\u96C6\u6309\u94AE\u3002"));
      updateStartState();
    }).catch(function () {});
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
  var GUIDE_KEY = "mw_guide_seen_v2"; // 换 key：改版后的说明至少自动出现一次
  /* 对话模式（默认）：5 页，全程不出现「开始检测」按钮 */
  var GUIDE_STEPS_AGENT = [{
    icon: "💬",
    title: "一句话就够了",
    key: "这里<b>没有「开始检测」按钮</b>——把想看的事说一句就行。",
    points: ["比如「帮我看看最近是不是一直在刷美食，想换点别的」", "我会先给一张计划卡，说清打算分几步", "采集、检测、出报告都在同一条对话里接着做，不用换页面"],
    tip: "不想打字就点输入框上方的示例句，点一下直接开跑；想换话题点「↻ 换一批」，36 句轮着出。"
  }, {
    icon: "⚙️",
    title: "我会自己拆步骤、调工具",
    key: "<b>计划 → 工具 → 结果回灌</b>，每一步都在这条对话里看得见。",
    points: ["计划卡：这一步打算做哪几件事（实际顺序由每步的真实结果决定）", "步骤行：调了哪个工具、耗时多少、返回了什么，点开能看明细", "失败会自动重试、必要时请你二次确认，不会假装成功"]
  }, {
    icon: "📄",
    title: "报告是一张文件卡",
    key: "<b>点卡片才从右侧放出报告</b>，右栏可收起、可再放出。",
    points: ["报告生成后出现在对话里，不会自动占满屏幕", "点「打开预览 →」右侧滑出；头部「收起 ›」收回，右边留一条细把手", "卡片上可直接下载 Word；往期报告从左栏的历史会话列表随时翻回"]
  }, {
    icon: "📥",
    title: "数据从哪来 · 钥匙",
    key: "首次要你自己的 <b>API key</b>（DeepSeek / 学校网关都行）和一次观看记录采集。",
    points: ["没 key 会锁死：点左栏底部「API 钥匙」填自己的 key，真实验证后激活", "说了第一句后，我会给一张「去采集」卡：B站 / 抖音点一下即可", "采集完成会自动接着刚才那句跑，不用再说一遍、也不用点按钮", "B站 / 抖音需浏览器已登录，并允许一次远程调试 <code>edge://inspect</code>"]
  }, {
    icon: "🔁",
    title: "接着聊 · 留了退路",
    key: "出完报告还能在<b>同一条会话</b>里改，不用从头再来。",
    points: ["「换个角度再来一版」→ 新报告标 v2，报告下拉可切回旧版对比", "「多给点抖音的资源」「把第二节换个说法」都能接着说", "左栏顶部「＋ 新对话」清空会话；左栏底部「手动模式」或 <code>?mode=classic</code> 切回旧三栏（那里才用「开始检测」）"],
    tip: "投屏演示用 <code>?guide=1~5</code> 直接翻页；左栏底部「使用说明」随时重看。"
  }];
  /* 手动模式（旧三栏）：保留原来的 4 页，退回旧界面时说明才不会对不上 */
  var GUIDE_STEPS_CLASSIC = [{
    icon: "🎯",
    title: "它是干什么的",
    key: "看清<b>你每天在被什么内容喂</b>，然后告诉你怎么破。",
    points: ["读你的 B站 / 抖音观看记录", "出一份 HTML 报告：看什么 · 几点看 · 重复多少", "附一份破壁清单：接下来该看点别的什么"]
  }, {
    icon: "⚡",
    title: "三步就出报告",
    key: "<b>选数据源 → 点开始检测 → 看右栏报告</b>",
    points: ["左栏选一个数据源", "点「开始检测」（先说一句自己的情况，报告会更贴合）", "十几秒后，右栏出报告"]
  }, {
    icon: "📥",
    title: "数据从哪来",
    key: "点一下就行，<b>不用装插件，也不用自己导出文件</b>。",
    points: ["B站 / 抖音：点它 → 选范围 → 开始采集", "首次要在 <code>edge://inspect</code> 勾一次「允许远程调试」", "点「哔哩哔哩」或「抖音」开始采集"]
  }, {
    icon: "📊",
    title: "报告怎么看",
    key: "先看第一行：<b>这次分析的是哪段数据</b>（多少条、几天）。",
    points: ["五个数字：杂不杂 · 多不多 · 重不重复 · 几点刷 · 存不存", "再往下：品类分布、时段分布", "最有用的是破壁清单和 7 天建议", "还想问，直接在左栏问它"]
  }];
  function guideSteps() {
    return agentMode ? GUIDE_STEPS_AGENT : GUIDE_STEPS_CLASSIC;
  }
  var guideIdx = 0;
  var guideMask = $("guideMask");
  function guidePaint() {
    var steps = guideSteps();
    if (guideIdx >= steps.length) guideIdx = 0;
    var st = steps[guideIdx];
    $("guideStepNo").textContent = guideIdx + 1 + " / " + steps.length;
    $("guideBody").innerHTML = '<div class="guide-head">' + '<span class="guide-ico">' + st.icon + "</span>" + '<h3 class="guide-h">' + st.title + "</h3>" + "</div>" + (st.key ? '<p class="guide-key">' + st.key + "</p>" : "") + '<ul class="guide-list">' + st.points.map(function (t) {
      return "<li>" + t + "</li>";
    }).join("") + "</ul>" + (st.tip ? '<p class="guide-tip">' + st.tip + "</p>" : "");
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
    setTimeout(function () {
      try {
        $("guideNext").focus();
      } catch (e) {}
    }, 40);
  }
  function closeGuide() {
    guideMask.hidden = true;
    // 关过一次就不再自动弹；想再看走左栏底部「使用说明」
    try {
      localStorage.setItem(GUIDE_KEY, "1");
    } catch (e) {}
  }
  if (guideMask) {
    $("guideOpen").addEventListener("click", openGuide);
    $("guideClose").addEventListener("click", closeGuide);
    $("guideSkip").addEventListener("click", closeGuide); // 跳过 = 关掉并记住，不再自动弹
    $("guidePrev").addEventListener("click", function () {
      if (guideIdx > 0) {
        guideIdx--;
        guidePaint();
      }
    });
    $("guideNext").addEventListener("click", function () {
      if (guideIdx < guideSteps().length - 1) {
        guideIdx++;
        guidePaint();
      } else closeGuide();
    });
    // 点遮罩关掉（和别处弹窗一致）
    guideMask.addEventListener("click", function (e) {
      if (e.target === guideMask) closeGuide();
    });
    document.addEventListener("keydown", function (e) {
      if (guideMask.hidden) return;
      if (e.key === "Escape") {
        closeGuide();
        return;
      }
      if (e.key === "ArrowRight" && guideIdx < guideSteps().length - 1) {
        guideIdx++;
        guidePaint();
      }
      if (e.key === "ArrowLeft" && guideIdx > 0) {
        guideIdx--;
        guidePaint();
      }
    });

    // ?guide=3 直接翻到第 3 页（投屏演示、截图用；不影响正常流程）
    var guideWant = parseInt(_q.get("guide") || "0", 10);
    if (guideWant >= 1 && guideWant <= guideSteps().length) {
      setTimeout(function () {
        openGuide();
        guideIdx = guideWant - 1;
        guidePaint();
      }, 200);
    } else {
      // 首次进入自动展示（投屏/回看报告的链接不打扰）
      var guideSeen = null;
      try {
        guideSeen = localStorage.getItem(GUIDE_KEY);
      } catch (e) {}
      if (!guideSeen && _q.get("last") !== "1") {
        setTimeout(openGuide, 500);
      }
    }
  }

  /* 刷新后回到上次那份报告。
     以前「当前报告」只存在内存变量里，一刷新右栏就是空白，看起来像报告丢了，
     答辩投屏时得当场去点下拉。这里从 localStorage 取回来，并确认文件还在。 */
  (function () {
    var _restoreLastReport = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee21() {
      var rid, url, d, alive, _t26, _t27;
      return _regenerator().w(function (_context21) {
        while (1) switch (_context21.p = _context21.n) {
          case 0:
            if (ONLINE) {
              _context21.n = 1;
              break;
            }
            return _context21.a(2);
          case 1:
            if (!(_q.get("last") !== "1")) {
              _context21.n = 2;
              break;
            }
            return _context21.a(2);
          case 2:
            rid = null;
            _context21.p = 3;
            rid = localStorage.getItem("mw_last_report");
            _context21.n = 5;
            break;
          case 4:
            _context21.p = 4;
            _t26 = _context21.v;
            return _context21.a(2);
          case 5:
            if (rid) {
              _context21.n = 6;
              break;
            }
            return _context21.a(2);
          case 6:
            _context21.p = 6;
            // ?last=1 是手动模式的「取回上次那份」，用全量列表；
            // 对话模式才按会话过滤（新对话不该把别的对话的报告当自己的）。
            url = agentMode ? withSid(API + "/api/reports") : API + "/api/reports";
            _context21.n = 7;
            return fetch(url, {
              cache: "no-store"
            }).then(function (r) {
              return r.json();
            });
          case 7:
            d = _context21.v;
            alive = (d.items || []).some(function (it) {
              return it.rid === rid;
            });
            if (alive) {
              _context21.n = 8;
              break;
            }
            // 文件被清掉了，别留一个永远加载不出来的 iframe
            try {
              localStorage.removeItem("mw_last_report");
            } catch (e) {}
            return _context21.a(2);
          case 8:
            showReport(rid);
            loadReportHistory(rid);
            setPhase("done"); // 不置 done 的话右栏是隐藏的，恢复了也看不见
            el.statusText.textContent = "已恢复上次报告";
            _context21.n = 10;
            break;
          case 9:
            _context21.p = 9;
            _t27 = _context21.v;
          case 10:
            return _context21.a(2);
        }
      }, _callee21, null, [[6, 9], [3, 4]]);
    }));
    function restoreLastReport() {
      return _restoreLastReport.apply(this, arguments);
    }
    return restoreLastReport;
  })()();

  // 刷新后若上次检测还没结束，自动等报告落盘并接回显示
  restorePendingReport();

  /* ================= 当前使用者（本地档案） =================
     单机没有联网账号，「用户」是本机使用者档案。切换后开一条新会话，
     保证这一轮采集的报告不会混到上一位使用者名下。 */
  function _userEsc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
      }[c];
    });
  }
  function loadUsers() {
    return _loadUsers.apply(this, arguments);
  }
  function _loadUsers() {
    _loadUsers = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee51() {
      var sel, r, d, list, html, peers, cur, _t55;
      return _regenerator().w(function (_context52) {
        while (1) switch (_context52.p = _context52.n) {
          case 0:
            sel = $("userSelect");
            if (sel) {
              _context52.n = 1;
              break;
            }
            return _context52.a(2);
          case 1:
            _context52.p = 1;
            _context52.n = 2;
            return fetch(API + "/api/users", {
              cache: "no-store"
            });
          case 2:
            r = _context52.v;
            if (r.ok) {
              _context52.n = 3;
              break;
            }
            return _context52.a(2);
          case 3:
            _context52.n = 4;
            return r.json();
          case 4:
            d = _context52.v;
            if (d.ok) {
              _context52.n = 5;
              break;
            }
            return _context52.a(2);
          case 5:
            list = d.users || [];
            currentUid = d.active || "";
            html = list.map(function (u) {
              return "<option value=\"".concat(_userEsc(u.uid), "\">").concat(_userEsc(u.name || u.uid), "</option>");
            }).join(""); // 云端测试者：只读分组，让分发者在下拉里看到「谁在测」。
            // 不能切换（切换只影响本机数据归属），所以 option 禁用并标注来源。
            peers = d.peers || [];
            if (peers.length) {
              html += "<optgroup label=\"\u56E2\u961F\u6D4B\u8BD5\u8005 \xB7 \u4E91\u7AEF\uFF08\u53EA\u8BFB\uFF09\">" + peers.map(function (p) {
                return "<option value=\"__cloud__\" disabled>".concat(p.online ? "● " : "○ ") + "".concat(_userEsc(p.name)).concat(p.version ? " · " + _userEsc(p.version) : "") + " \xB7 ".concat(p.reports, " \u4EFD</option>");
              }).join("") + "</optgroup>";
            }
            sel.innerHTML = html;
            sel.value = currentUid;
            cur = list.find(function (u) {
              return u.uid === currentUid;
            });
            sel.title = "当前使用者：" + (cur ? cur.name : "—") + "（切换后会开启新对话）" + (peers.length ? "\uFF1B\u4E91\u7AEF\u53E6\u6709 ".concat(peers.length, " \u4F4D\u6D4B\u8BD5\u8005\uFF0C\u4EC5\u5C55\u793A\u4E0D\u53EF\u5207\u6362") : "");
            // 团队登记入口已移到左栏「团队台账」页；工作台只保留使用者下拉。
            _context52.n = 7;
            break;
          case 6:
            _context52.p = 6;
            _t55 = _context52.v;
          case 7:
            return _context52.a(2);
        }
      }, _callee51, null, [[1, 6]]);
    }));
    return _loadUsers.apply(this, arguments);
  }
  (function bindUserSelect() {
    var sel = $("userSelect");
    if (!sel) return;
    sel.addEventListener("change", /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee22() {
      var uid, name, r, d, _ns, _t28;
      return _regenerator().w(function (_context22) {
        while (1) switch (_context22.p = _context22.n) {
          case 0:
            uid = sel.value;
            name = sel.options[sel.selectedIndex] ? sel.options[sel.selectedIndex].text : uid;
            _context22.p = 1;
            _context22.n = 2;
            return fetch(API + "/api/admin/users", {
              method: "POST",
              headers: {
                "Content-Type": "application/json"
              },
              body: JSON.stringify({
                action: "switch",
                uid: uid
              })
            });
          case 2:
            r = _context22.v;
            _context22.n = 3;
            return r.json();
          case 3:
            d = _context22.v;
            if (d.ok) {
              _context22.n = 4;
              break;
            }
            console.warn("[Viewsprouter] 切换使用者失败：", d.error);
            return _context22.a(2);
          case 4:
            currentUid = uid;
            // 换一条新会话：这一轮的数据归新使用者，不沿用上一位的采集记录
            _ns = $("newSessionBtn");
            if (_ns) _ns.click();else _rotateAgentSid();
            if (el.statusText) el.statusText.textContent = "当前使用者：" + name;
            console.log("[Viewsprouter] 使用者 → " + name + " (" + uid + ")");
            _context22.n = 6;
            break;
          case 5:
            _context22.p = 5;
            _t28 = _context22.v;
            console.warn("[Viewsprouter] 切换使用者失败：", _t28);
          case 6:
            return _context22.a(2);
        }
      }, _callee22, null, [[1, 5]]);
    })));
    // 从管理页切回来时刷新下拉（那边可能新建 / 删除了使用者）
    window.addEventListener("focus", loadUsers);
    loadUsers();
  })();

  /* 测试授权弹窗（11-26）：启动检查 + 台账页点「加入测试」共用同一弹窗。
     选「仅在本机使用」→ POST local，永不联网也不再弹；
     填昵称点「加入测试反馈」→ 昵称当 ID（后端自动加机器编号），POST register。
     退出走 /api/team/consent state=left：删本机身份、停心跳，看板绿点变灰。 */
  (function bindConsent() {
    var mask = $("consentMask");
    if (!mask) return;
    var nameEl = $("consentName"),
      msgEl = $("consentMsg"),
      goBtn = $("consentGo"),
      localBtn = $("consentLocal"),
      closeBtn = $("consentClose");
    var IDLE = "加入测试反馈";
    var say = function say(text, kind) {
      msgEl.textContent = text || "";
      if (text) msgEl.dataset.kind = kind || "error";else delete msgEl.dataset.kind;
    };
    var reset = function reset() {
      goBtn.disabled = false;
      goBtn.textContent = IDLE;
    };
    var show = function show(on) {
      mask.hidden = !on;
      if (on) {
        say("");
        reset();
        // 打开就把光标放进昵称框，别让人到处找
        setTimeout(function () {
          if (!mask.hidden) nameEl.focus();
        }, 60);
      }
    };
    window.__vwConsent = show; // 台账页「加入测试」也调它

    var join = /*#__PURE__*/function () {
      var _join = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee23() {
        var name, d, _t29;
        return _regenerator().w(function (_context23) {
          while (1) switch (_context23.p = _context23.n) {
            case 0:
              if (!goBtn.disabled) {
                _context23.n = 1;
                break;
              }
              return _context23.a(2);
            case 1:
              name = nameEl.value.trim();
              if (name) {
                _context23.n = 2;
                break;
              }
              say("先填一个昵称，方便在名单里认出你");
              nameEl.focus();
              return _context23.a(2);
            case 2:
              goBtn.disabled = true;
              goBtn.textContent = "加入中…";
              say("正在连接云端名单…", "busy");
              _context23.p = 3;
              _context23.n = 4;
              return fetch(API + "/api/team/register", {
                method: "POST",
                headers: {
                  "Content-Type": "application/json"
                },
                body: JSON.stringify({
                  name: name
                }) // 邀请码由后端从配置自动带
              }).then(function (r) {
                return r.json();
              });
            case 4:
              d = _context23.v;
              if (d.ok) {
                _context23.n = 5;
                break;
              }
              say(d.msg || "加入失败，本地功能不受影响");
              reset();
              return _context23.a(2);
            case 5:
              nameEl.value = "";
              show(false);
              pushMsg("agent", "已加入测试反馈，显示昵称：" + (d.name || name));
              if (typeof loadUsers === "function") loadUsers();
              if (window.__vwRailTeamRefresh) window.__vwRailTeamRefresh();
              _context23.n = 7;
              break;
            case 6:
              _context23.p = 6;
              _t29 = _context23.v;
              say("云端不可达，稍后再试；本地功能不受影响");
              reset();
            case 7:
              return _context23.a(2);
          }
        }, _callee23, null, [[3, 6]]);
      }));
      function join() {
        return _join.apply(this, arguments);
      }
      return join;
    }();
    goBtn.addEventListener("click", join);
    // 回车直接提交，别让人去够按钮
    nameEl.addEventListener("keydown", function (e) {
      if (e.key === "Enter") {
        e.preventDefault();
        join();
      }
    });
    if (closeBtn) closeBtn.addEventListener("click", function () {
      return show(false);
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && !mask.hidden) show(false);
    });
    localBtn.addEventListener("click", /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee24() {
      var _t30;
      return _regenerator().w(function (_context24) {
        while (1) switch (_context24.p = _context24.n) {
          case 0:
            _context24.p = 0;
            _context24.n = 1;
            return fetch(API + "/api/team/consent", {
              method: "POST",
              headers: {
                "Content-Type": "application/json"
              },
              body: JSON.stringify({
                state: "local"
              })
            });
          case 1:
            _context24.n = 3;
            break;
          case 2:
            _context24.p = 2;
            _t30 = _context24.v;
          case 3:
            show(false);
            if (window.__vwRailTeamRefresh) window.__vwRailTeamRefresh();
          case 4:
            return _context24.a(2);
        }
      }, _callee24, null, [[0, 2]]);
    })));
    mask.addEventListener("click", function (e) {
      if (e.target === mask) show(false);
    });

    // 启动检查：云端启用且没问过 → 弹窗。延迟 1.2s 让首页先出现，别挡第一屏。
    setTimeout(/*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee25() {
      var d, _t31;
      return _regenerator().w(function (_context25) {
        while (1) switch (_context25.p = _context25.n) {
          case 0:
            _context25.p = 0;
            _context25.n = 1;
            return fetch(API + "/api/team/consent", {
              cache: "no-store"
            }).then(function (r) {
              return r.json();
            });
          case 1:
            d = _context25.v;
            if (d && d.needs_prompt) show(true);
            _context25.n = 3;
            break;
          case 2:
            _context25.p = 2;
            _t31 = _context25.v;
          case 3:
            return _context25.a(2);
        }
      }, _callee25, null, [[0, 2]]);
    })), 1200);
  })();

  /* 左栏「团队台账」上方那个按钮：和旁边几个入口同一套 rail-item 样式，
     只是点了不跳页——未加入时点开昵称弹窗，在测时点它退出。
     状态从 /api/team/consent 读（只读本机，不联网）。 */
  (function bindRailTeam() {
    var btn = $("railTeamBtn");
    if (!btn) return;
    var label = btn.querySelector("span");
    var state = {
      enabled: false,
      consent: "",
      name: ""
    };
    var paint = function paint() {
      if (!state.enabled) {
        btn.hidden = true;
        return;
      } // 没配云端 = 纯本地，不显示
      btn.hidden = false;
      var joined = state.consent === "joined";
      if (label) label.textContent = joined ? "退出测试" : "加入测试";
      btn.title = joined ? "退出测试反馈" + (state.name ? "（当前身份：" + state.name + "）" : "") + "：停止上报，名单上标记为已退出" : "加入测试反馈：只上报昵称/版本/报告数，不上传任何内容";
    };
    var refresh = /*#__PURE__*/function () {
      var _refresh2 = _asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee26() {
        var d, _t32;
        return _regenerator().w(function (_context26) {
          while (1) switch (_context26.p = _context26.n) {
            case 0:
              _context26.p = 0;
              _context26.n = 1;
              return fetch(API + "/api/team/consent", {
                cache: "no-store"
              }).then(function (r) {
                return r.json();
              });
            case 1:
              d = _context26.v;
              if (!(!d || !d.ok)) {
                _context26.n = 2;
                break;
              }
              return _context26.a(2);
            case 2:
              state = {
                enabled: !!d.enabled,
                consent: d.consent || "",
                name: d.name || ""
              };
              paint();
              _context26.n = 4;
              break;
            case 3:
              _context26.p = 3;
              _t32 = _context26.v;
            case 4:
              return _context26.a(2);
          }
        }, _callee26, null, [[0, 3]]);
      }));
      function refresh() {
        return _refresh2.apply(this, arguments);
      }
      return refresh;
    }();
    window.__vwRailTeamRefresh = refresh; // 弹窗里加入成功后回调它

    btn.addEventListener("click", /*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee27() {
      var ok, _t33, _t34;
      return _regenerator().w(function (_context27) {
        while (1) switch (_context27.p = _context27.n) {
          case 0:
            if (!(state.consent !== "joined")) {
              _context27.n = 1;
              break;
            }
            if (typeof window.__vwConsent === "function") window.__vwConsent(true);
            return _context27.a(2);
          case 1:
            if (!(typeof askConfirm === "function")) {
              _context27.n = 3;
              break;
            }
            _context27.n = 2;
            return askConfirm("退出后停止上报，管理员名单上会把你标记为已退出。本机报告与数据不受影响。", {
              title: "退出测试反馈？",
              yes: "退出测试",
              no: "继续参与"
            });
          case 2:
            _t33 = _context27.v;
            _context27.n = 4;
            break;
          case 3:
            _t33 = window.confirm("退出测试反馈？");
          case 4:
            ok = _t33;
            if (ok) {
              _context27.n = 5;
              break;
            }
            return _context27.a(2);
          case 5:
            btn.disabled = true;
            _context27.p = 6;
            _context27.n = 7;
            return fetch(API + "/api/team/consent", {
              method: "POST",
              headers: {
                "Content-Type": "application/json"
              },
              body: JSON.stringify({
                state: "left"
              })
            }).then(function (r) {
              return r.json();
            });
          case 7:
            pushMsg("agent", "已退出测试反馈，名单上会标记为已退出。");
            _context27.n = 9;
            break;
          case 8:
            _context27.p = 8;
            _t34 = _context27.v;
            pushMsg("agent", "退出失败：云端不可达，稍后再试；本机功能不受影响。");
          case 9:
            btn.disabled = false;
            refresh();
          case 10:
            return _context27.a(2);
        }
      }, _callee27, null, [[6, 8]]);
    })));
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
    var once = false;
    try {
      once = sessionStorage.getItem("vp_env_checked") === "1";
    } catch (e) {}
    if (once) return;
    setTimeout(/*#__PURE__*/_asyncToGenerator(/*#__PURE__*/_regenerator().m(function _callee28() {
      var r, d, hasBili, hasDy, who, _t35;
      return _regenerator().w(function (_context28) {
        while (1) switch (_context28.p = _context28.n) {
          case 0:
            _context28.p = 0;
            _context28.n = 1;
            return httpJSON("GET", withSid(API + "/api/env-check"), null, 8000);
          case 1:
            r = _context28.v;
            d = r && r.data || {};
            if (d.ok) {
              _context28.n = 2;
              break;
            }
            return _context28.a(2);
          case 2:
            try {
              sessionStorage.setItem("vp_env_checked", "1");
            } catch (e) {}
            if (!d.has_data) {
              _context28.n = 3;
              break;
            }
            return _context28.a(2);
          case 3:
            if (!d.has_chromium) {
              _context28.n = 4;
              break;
            }
            return _context28.a(2);
          case 4:
            // 有能驱动的浏览器：走老路，不打扰
            hasBili = !!d.ie_login, hasDy = !!d.douyin_login;
            if (!(hasBili || hasDy)) {
              _context28.n = 5;
              break;
            }
            // 只有 IE，但登录态已经在了 —— 这是能采的，别吓唬用户
            ieLoginReady = hasBili;
            who = [hasBili ? "B站" : "", hasDy ? "抖音" : ""].filter(Boolean).join(" / ");
            pushMsg("agent", "这台机器上没有 Edge / Chrome，不过没关系：**我在 IE 里读到了你的 " + who + " 登录态**，可以直接采真实观看记录，不需要装任何东西。\n直接点「开始检测」就行。");
            return _context28.a(2);
          case 5:
            if (d.demo_available) {
              _context28.n = 6;
              break;
            }
            return _context28.a(2);
          case 6:
            pushMsg("agent", "这台机器上只有 IE。**这不影响采集**——采集不需要浏览器自动化，" + "只要你在 IE 里登录过一次 B站 或抖音，我就能读到登录态去取观看记录。\n" + "点下面的「在 IE 里登录 B站」，登录完回来说一声就行。\n" + "不想登录也可以：点「用内置示例数据继续」先把整条流程跑通，" + "或者「导入我的记录文件」换成你自己的数据。");
            pushDataCard(d.browser_reason);
            _context28.n = 8;
            break;
          case 7:
            _context28.p = 7;
            _t35 = _context28.v;
          case 8:
            return _context28.a(2);
        }
      }, _callee28, null, [[0, 7]]);
    })), 1200);
  })();
})();
