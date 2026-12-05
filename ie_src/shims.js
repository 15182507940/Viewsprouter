/* ==========================================================================
   IE11 补丁层（只补 core-js 不管的那几个 DOM 接口）
   目标机器只有 IE11，所以这一份必须自己写，不能指望 core-js。
   ========================================================================== */

/* 1) Element.closest / matches —— IE11 完全没有，app.js 里用了 16 处 */
(function () {
  if (!Element.prototype.matches) {
    Element.prototype.matches =
      Element.prototype.msMatchesSelector || Element.prototype.webkitMatchesSelector;
  }
  if (!Element.prototype.closest) {
    Element.prototype.closest = function (sel) {
      var el = this;
      while (el && el.nodeType === 1) {
        if (el.matches(sel)) return el;
        el = el.parentElement || el.parentNode;
      }
      return null;
    };
  }
})();

/* 2) Element.remove / append / prepend / replaceChildren —— IE11 全都没有 */
(function () {
  if (!Element.prototype.remove) {
    Element.prototype.remove = function () {
      if (this.parentNode) this.parentNode.removeChild(this);
    };
  }
  function toNode(n) {
    return typeof n === "string" ? document.createTextNode(n) : n;
  }
  if (!Element.prototype.append) {
    Element.prototype.append = function () {
      for (var i = 0; i < arguments.length; i++) this.appendChild(toNode(arguments[i]));
    };
  }
  if (!Element.prototype.prepend) {
    Element.prototype.prepend = function () {
      var first = this.firstChild;
      for (var i = 0; i < arguments.length; i++) {
        this.insertBefore(toNode(arguments[i]), first);
      }
    };
  }
  if (!Element.prototype.replaceChildren) {
    Element.prototype.replaceChildren = function () {
      while (this.firstChild) this.removeChild(this.firstChild);
      this.append.apply(this, arguments);
    };
  }
  if (typeof DocumentFragment !== "undefined" && !DocumentFragment.prototype.append) {
    DocumentFragment.prototype.append = Element.prototype.append;
    DocumentFragment.prototype.replaceChildren = Element.prototype.replaceChildren;
  }
})();

/* 2b) classList.toggle(x, force) —— IE11 不认第二个参数，
       会把 toggle("x", true) 当成"翻转"，该亮的地方反而灭掉 */
(function () {
  if (typeof DOMTokenList === "undefined") return;
  var ok = true;
  try {
    var d = document.createElement("div");
    d.classList.toggle("t", true);
    ok = d.classList.contains("t");
  } catch (e) {
    ok = false;
  }
  if (ok) return;
  var native = DOMTokenList.prototype.toggle;
  DOMTokenList.prototype.toggle = function (c, force) {
    if (force === undefined) {
      if (arguments.length < 2) return native.call(this, c);
      force = !!force;
    }
    if (force) {
      this.add(c);
      return true;
    }
    this.remove(c);
    return false;
  };
})();

/* 2c) style.setProperty 写 CSS 变量 —— IE11 没有自定义属性，
       这个调用在部分 IE11 上会直接抛 Invalid argument。
       拖动改宽度那几处一旦抛错，后面的逻辑（松手、存盘）就全断了，
       这里统一吞掉：IE 上就是"这个宽度变量没生效"，不该连累别的行为。 */
(function () {
  if (typeof CSSStyleDeclaration === "undefined") return;
  var raw = CSSStyleDeclaration.prototype.setProperty;
  if (!raw) return;
  CSSStyleDeclaration.prototype.setProperty = function (name, value, prio) {
    try {
      return raw.call(this, name, value, prio);
    } catch (e) {
      return undefined;
    }
  };
})();

/* 3) SVG 元素的 classList —— IE11 的 SVGElement 没有 classList，
      界面上有图标型 SVG，一处报错就会打断整段渲染流程 */
(function () {
  if (typeof SVGElement === "undefined" || SVGElement.prototype.classList) return;
  function NodeList(list) {
    this._list = list;
  }
  NodeList.prototype.contains = function (c) {
    return this._list.indexOf(c) >= 0;
  };
  NodeList.prototype.add = function () {
    for (var i = 0; i < arguments.length; i++) {
      if (!this.contains(arguments[i])) this._list.push(arguments[i]);
    }
    this._apply();
  };
  NodeList.prototype.remove = function () {
    for (var i = 0; i < arguments.length; i++) {
      var k = this._list.indexOf(arguments[i]);
      if (k >= 0) this._list.splice(k, 1);
    }
    this._apply();
  };
  NodeList.prototype.toggle = function (c, force) {
    var on = force === undefined ? !this.contains(c) : !!force;
    if (on) this.add(c);
    else this.remove(c);
    return on;
  };
  NodeList.prototype._apply = function () {
    this._el.setAttribute("class", this._list.join(" "));
  };
  Object.defineProperty(SVGElement.prototype, "classList", {
    get: function () {
      var n = new NodeList((this.getAttribute("class") || "").split(/\s+/).filter(Boolean));
      n._el = this;
      return n;
    },
  });
})();

/* 4) EventSource —— IE11 没有。
      改成"轮询版"：接口签名和真 EventSource 一致（addEventListener / close），
      底层按 300~800ms 去拉后端 /api/stream/<id>?poll=1&from=N，
      前端那 11 个 addEventListener 一行都不用改。                          */
(function () {
  if (window.EventSource) return;

  function PollEventSource(url) {
    this._url = url;
    this._handlers = {};
    this._from = 0;
    this._closed = false;
    this._timer = null;
    this._fails = 0;
    this._started = new Date().getTime();
    var self = this;
    // 异步起步，让调用方先把 addEventListener 挂完
    this._timer = setTimeout(function () {
      self._tick();
    }, 0);
  }

  PollEventSource.prototype.addEventListener = function (type, fn) {
    (this._handlers[type] = this._handlers[type] || []).push(fn);
  };

  PollEventSource.prototype.removeEventListener = function (type, fn) {
    var arr = this._handlers[type] || [];
    var i = arr.indexOf(fn);
    if (i >= 0) arr.splice(i, 1);
  };

  PollEventSource.prototype._emit = function (type, payload) {
    var arr = this._handlers[type];
    if (!arr || !arr.length) return;
    var ev;
    try {
      ev = JSON.stringify(payload);
    } catch (e) {
      ev = "{}";
    }
    for (var i = 0; i < arr.length; i++) {
      try {
        arr[i]({ type: type, data: ev });
      } catch (err) {
        // 单个处理器炸了不能拖垮整条流（真 EventSource 也一样）
        if (window.console) console.error("[EventSource shim] handler error", err);
      }
    }
  };

  PollEventSource.prototype.close = function () {
    this._closed = true;
    if (this._timer) clearTimeout(this._timer);
    this._timer = null;
  };

  PollEventSource.prototype._next = function (ms) {
    var self = this;
    if (self._closed) return;
    self._timer = setTimeout(function () {
      self._tick();
    }, ms);
  };

  PollEventSource.prototype._tick = function () {
    var self = this;
    if (self._closed) return;
    var sep = self._url.indexOf("?") >= 0 ? "&" : "?";
    var url = self._url + sep + "poll=1&from=" + self._from + "&_=" + new Date().getTime();

    fetch(url, { cache: "no-store", credentials: "same-origin" })
      .then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      })
      .then(function (d) {
        if (self._closed) return;
        self._fails = 0;
        var items = (d && d.items) || [];
        for (var i = 0; i < items.length; i++) {
          var it = items[i];
          if (typeof it.i === "number") self._from = it.i + 1;
          self._emit(it.event, it.data);
          if (self._closed) return; // done/failed 里已经 close 了
        }
        if (d && d.ended) return; // 这一轮结束了，不再拉
        // 有事件说明还在跑，快一点；空转时慢一点，别把老机器拖死
        self._next(items.length ? 120 : 400);
      })
      .catch(function () {
        if (self._closed) return;
        self._fails++;
        // 后端真的没了才报 error；偶尔一次请求失败（老机器卡一下）继续重试
        if (self._fails >= 6) {
          self._emit("error", { message: "与后端断开" });
          return;
        }
        self._next(500);
      });
  };

  PollEventSource.CONNECTING = 0;
  PollEventSource.OPEN = 1;
  PollEventSource.CLOSED = 2;
  PollEventSource.prototype.CONNECTING = 0;
  PollEventSource.prototype.OPEN = 1;
  PollEventSource.prototype.CLOSED = 2;
  PollEventSource.prototype.readyState = 1;

  window.EventSource = PollEventSource;
})();

/* 5) 下载：IE11 不认 a[download] + a.click()，要 msSaveOrOpenBlob */
(function () {
  window.__ieSave = function (url, filename) {
    if (!navigator.msSaveOrOpenBlob) return false;
    fetch(url, { credentials: "same-origin" })
      .then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.blob();
      })
      .then(function (b) {
        navigator.msSaveOrOpenBlob(b, filename);
      })
      .catch(function () {
        window.open(url, "_blank");
      });
    return true;
  };
})();

/* 6) 兜底可见化：IE11 上万一还有没料到的报错，页面底部直接显示原文。
      没有这个，脚本一挂就是"点了没反应"，用户只能截图一张空界面，
      无法定位是哪一行。显示出来至少能截个图把原因带回来。 */
(function () {
  if (typeof console === "undefined") {
    window.console = { log: function () {}, warn: function () {}, error: function () {} };
  } else if (!console.error) {
    console.error = console.log || function () {};
  }

  var shown = false;
  function banner(title, detail) {
    if (shown) return;
    shown = true;
    try {
      var box = document.createElement("div");
      box.setAttribute("data-ie-error", "1");
      var s = box.style;
      s.position = "fixed";
      s.left = "0";
      s.right = "0";
      s.bottom = "0";
      s.zIndex = "2147483647";
      s.background = "#fff5f5";
      s.borderTop = "2px solid #d8453b";
      s.color = "#7a1c16";
      s.font = "12px/1.6 Consolas, 'Microsoft YaHei', monospace";
      s.padding = "10px 14px";
      s.maxHeight = "45vh";
      s.overflow = "auto";
      s.boxShadow = "0 -6px 18px rgba(0,0,0,.12)";
      box.innerHTML = "";
      var h = document.createElement("div");
      h.style.fontWeight = "700";
      h.style.marginBottom = "4px";
      h.appendChild(document.createTextNode("页面脚本报错了（请把这段截图发给开发者）：" + (title || "")));
      var body = document.createElement("div");
      body.appendChild(document.createTextNode(String(detail || "").slice(0, 600)));
      var btn = document.createElement("button");
      btn.type = "button";
      btn.appendChild(document.createTextNode("关闭"));
      btn.style.cssText = "float:right;margin-left:12px;padding:2px 10px;border:1px solid #d8453b;" +
                          "background:#fff;color:#d8453b;border-radius:6px;cursor:pointer;";
      btn.onclick = function () {
        if (box.parentNode) box.parentNode.removeChild(box);
        shown = false;
      };
      h.appendChild(btn);
      box.appendChild(h);
      box.appendChild(body);
      (document.body || document.documentElement).appendChild(box);
    } catch (e) {
      /* 连错误提示都画不出来就彻底没辙了，别在这里再抛 */
    }
  }

  window.onerror = function (msg, url, line, col, err) {
    var where = (url ? String(url).split("/").pop() : "") + (line ? ":" + line : "");
    banner(where, (err && err.stack) || msg);
    // 不 return true：让浏览器自己的报错也照常记录
  };

})();

