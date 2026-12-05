/* motion.js —— 站点的手感层：按下去的弹簧、跟手的高光、点击的涟漪。

   为什么单独一个文件：style.css 管静态观感（颜色、间距、圆角），
   这里只管「按下去有没有回执」。以后调手感只改这一处，不用翻两千行样式。

   规则：
   - 只增强，不改变任何按钮的行为与布局；拿不到元素就静默跳过。
   - 一切都可以被「减少动态效果」关掉。
   - 深色按钮用白光，浅色按钮用品牌青绿——白光照白底等于没画。
*/
(function () {
  "use strict";

  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  // 注意：.range-row 不进来。它自己用 transform: scale(--k) 做「离中间越远越小」，
  // 被这里的 transform 覆盖就会整列等大，滚轮就废了。
  var SEL = 'button, [role="button"], .check-row, .source-item';
  // 纯文字链接不加投影，否则一行小字飘起来像错位
  var QUIET = /(^|\s)(link-btn|guide-skip|guide-x|dy-alt-toggle|res-alt-a)(\s|$)/;

  function lum(el) {
    var bg = "";
    try { bg = getComputedStyle(el).backgroundColor || ""; } catch (e) { return 1; }
    var m = bg.match(/\d+(\.\d+)?/g);
    if (!m || m.length < 3) return 1;
    return (+m[0] * 0.299 + +m[1] * 0.587 + +m[2] * 0.114) / 255;
  }

  function decorate(el) {
    if (!el || el.__mi || el.disabled) return;
    el.__mi = true;
    el.classList.add("mi");
    if (QUIET.test(el.className || "")) el.classList.add("mi-quiet");
    // 底色偏深才用白光；浅底交给 CSS 里的青绿光
    if (lum(el) < 0.62) el.classList.add("mi-light");
  }

  function decorateCards(root) {
    var list = (root || document).querySelectorAll(".step-card, .modal, .cprog, .msg");
    for (var i = 0; i < list.length; i++) {
      if (list[i].__glow) continue;
      list[i].__glow = true;
      list[i].classList.add("glow");
    }
  }

  function ripple(el, x, y) {
    if (reduce) return;
    var r = el.getBoundingClientRect();
    var d = Math.max(r.width, r.height) * 2.1;
    var s = document.createElement("span");
    s.className = "mi-ripple";
    s.style.width = s.style.height = d + "px";
    s.style.left = (x - r.left - d / 2) + "px";
    s.style.top = (y - r.top - d / 2) + "px";
    el.appendChild(s);
    setTimeout(function () { if (s.parentNode) s.parentNode.removeChild(s); }, 640);
  }

  function find(t) {
    return t && t.closest ? t.closest(SEL) : null;
  }

  document.addEventListener("pointermove", function (e) {
    var el = find(e.target);
    if (!el) return;
    decorate(el);
    var r = el.getBoundingClientRect();
    el.style.setProperty("--mx", ((e.clientX - r.left) / r.width * 100).toFixed(1) + "%");
    el.style.setProperty("--my-x", ((e.clientY - r.top) / r.height * 100).toFixed(1) + "%");
  }, { passive: true });

  // 卡片上只跟手出一团光：步骤卡、弹窗、进度条、气泡。
  // 不做倾斜——手机上一倾斜，滚动时整屏都在晃。
  document.addEventListener("pointermove", function (e) {
    var el = e.target && e.target.closest ? e.target.closest(".glow") : null;
    if (!el) return;
    var r = el.getBoundingClientRect();
    el.style.setProperty("--gx", ((e.clientX - r.left) / r.width * 100).toFixed(1) + "%");
    el.style.setProperty("--gy", ((e.clientY - r.top) / r.height * 100).toFixed(1) + "%");
    el.classList.add("on");
  }, { passive: true });

  document.addEventListener("pointerout", function (e) {
    var el = e.target && e.target.closest ? e.target.closest(".glow") : null;
    if (!el) return;
    var to = e.relatedTarget;
    if (!to || !el.contains(to)) el.classList.remove("on");
  }, { passive: true });

  document.addEventListener("pointerdown", function (e) {
    var el = find(e.target);
    if (!el || el.disabled) return;
    decorate(el);
    el.classList.add("press");
    ripple(el, e.clientX, e.clientY);
  }, { passive: true });

  function unpress() {
    var list = document.querySelectorAll(".mi.press");
    for (var i = 0; i < list.length; i++) list[i].classList.remove("press");
  }
  document.addEventListener("pointerup", unpress, { passive: true });
  document.addEventListener("pointercancel", unpress, { passive: true });
  window.addEventListener("blur", unpress);

  // 运行中才出现的元素（步骤卡、弹窗、进度条、聊天气泡）一样要挂
  function scan(root) {
    decorateCards(root);
    var list = (root || document).querySelectorAll(SEL);
    for (var i = 0; i < list.length; i++) decorate(list[i]);
  }
  scan(document);
  if (window.MutationObserver) {
    new MutationObserver(function (ms) {
      for (var i = 0; i < ms.length; i++) {
        var added = ms[i].addedNodes;
        for (var j = 0; j < added.length; j++) {
          if (added[j].nodeType === 1) scan(added[j]);
        }
      }
    }).observe(document.body, { childList: true, subtree: true });
  }
})();
