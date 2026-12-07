"""make_report：拼装单文件 HTML 检测报告（内联 CSS+SVG，离线可看）。

这一版的结构调整，是为了解决「报告读完像一堆数据堆砌」的反馈：
- 新增「你到底看了什么」：把真实标题、最密集的一段、刷得最狠的一天摆出来，
  让用户先认出自己，再看结论——否则后面所有百分比都没有落点。
- 心理画像升级成「茧型诊断卡」：先给一个能记住的名字，再分四段说清
  最反直觉的发现 / 代价 / 自述与数据的差 / 今晚第一步。
- 破壁方案拆成：4 条动作 → 1 个检查点 → 3 条判断内容的判据 → 配套资源。
  「判据」是产品真正教给用户的东西，所以单独成块。
"""
import os
import re
import json
import time
import datetime
from urllib.parse import quote
from .base import Tool
from .make_chart import radar_svg, health_values, DIMS
from . import evidence as ev_mod
from . import bubble_map as B
from . import cocoon_progress as CP
from .make_visuals import (TOKENS, icon, viz_section, poster_html,
                           norm_plan, norm_lines)

# 资源池的距离筛选：报告是落盘的静态 HTML，筛选只用内联脚本改 hidden，
# 不依赖接口、不依赖刷新。页尾模板是 f-string，脚本必须放在常量里。
# 资源反馈：报告同源挂在 /api/artifact/ 下，fetch 相对路径即可命中后端；
# 直接双击本地 html 打开时接口不存在，脚本安静退出、按钮隐藏，不留死按钮。
FEEDBACK_JS = """
(function(){
  var boxes = document.querySelectorAll(".fb[data-key]");
  if (!boxes.length) return;
  // 会话 id 从当前地址反查：报告卡片下方有历史入口，但更稳的是从
  // 打开报告的父页面 message；取不到时用 default（老行为，不会报错）。
  var sid = "";
  try {
    var m = location.search.match(/[?&]session_id=([^&]+)/);
    if (m) sid = decodeURIComponent(m[1]);
  } catch(e){}
  var api = (location.origin || "") + "/api/resource-feedback";
  function paint(){
    fetch(api + "?session_id=" + encodeURIComponent(sid), {cache:"no-store"})
      .then(function(r){ return r.json(); })
      .then(function(d){
        var votes = (d && d.votes) || {};
        boxes.forEach(function(b){
          var k = b.getAttribute("data-key");
          var v = votes[k] || "";
          b.querySelectorAll("button").forEach(function(btn){
            btn.classList.toggle("on", btn.getAttribute("data-v") === v);
          });
          var li = b.closest(".pool-li");
          if (li) li.classList.toggle("fb-down", v === "down");
        });
      }).catch(function(){ /* 本地打开/离线：保持按钮可用但不上色 */ });
  }
  boxes.forEach(function(b){
    b.querySelectorAll("button").forEach(function(btn){
      btn.addEventListener("click", function(e){
        e.preventDefault(); e.stopPropagation();
        var k = b.getAttribute("data-key"), v = btn.getAttribute("data-v");
        fetch(api, {method:"POST", headers:{"Content-Type":"application/json"},
          body:JSON.stringify({key:k, vote:v, session_id:sid})})
          .then(function(r){ return r.json(); })
          .then(function(){ paint(); })
          .catch(function(){ /* 离线时点一下也给出视觉反馈 */ btn.classList.toggle("on"); });
      });
    });
  });
  paint();
})();
"""

ZONE_JS = """
(function(){
  var bar = document.getElementById("zone-filter");
  if (!bar) return;
  var btns = bar.querySelectorAll("button[data-z]");
  var groups = Array.prototype.slice.call(document.querySelectorAll(".br-tree .br-g"));
  function apply(z){
    Array.prototype.forEach.call(btns, function(b){
      b.classList.toggle("on", b.getAttribute("data-z") === z);
    });
    groups.forEach(function(g){
      var nodes = Array.prototype.slice.call(g.querySelectorAll(".br-node"));
      var shown = 0;
      nodes.forEach(function(n){
        var ok = (z === "all") || (n.getAttribute("data-zone") === z);
        n.hidden = !ok;
        if (ok) shown++;
      });
      g.hidden = (shown === 0);
      if (shown && z !== "all") g.setAttribute("open", "");
    });
  }
  Array.prototype.forEach.call(btns, function(b){
    b.addEventListener("click", function(){ apply(b.getAttribute("data-z")); });
  });
})();
"""

# 卡片动效脚本（3D 倾斜透视 + 松手弹簧回正）。
# 2026-11-15：用户反馈「反光太夸张」，去掉跟手的径向光晕 / 斜向白刃，
# 只保留倾斜与回正；按下浮起、投影、按钮微互动等其它动效照旧。
# 必须是普通字符串：页尾模板是 f-string，脚本里的花括号不能直接写进去。
# 物理：拖动时指数平滑跟手；松手后欠阻尼弹簧（K=180 / C=12，ζ≈0.45）
# 回到原位，带一次轻微回弹——「松手带 spring 阻尼回正」就是这段积分。
FX_JS = """
(function(){
"use strict";
if (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) return;
// 报告里所有「一块一块」的东西都上：资源卡、簇卡、收藏夹、资源池、
// 方法卡、技术注、自述、深色结论、热点块、资源舱，以及资源池树枝的
// 大类卡 / 关键词卡 / 来源说明块 / 茧房地图 / 破茧起点卡。漏了 .br-g /
// .br-node 就是「资源池的 card 上没动效」——之前资源池改成分支版面后
// 新加的这两个类没进选择器。嵌套时 closest() 只命中最近的一个。
var SEL = ".res-card,.cl-card,.favbox,.pool-g,.method,.tech-note,.self-note,"
        + ".insight,.hot,.slot-box,.br-g,.br-node,.res-src,.bm,.start-card";
var MAX = 8, K = 180, C = 12;            // 最大倾角 / 弹簧刚度 / 阻尼系数
var map = new Map();
function init(el){
  var s = map.get(el);
  if (!s){
    el.classList.add("fx");
    // 大类树枝展开后有几百像素高，满 8° 会让整屏内容跟着晃；单独减到 45%。
    // 关键词卡、资源卡等常规卡片保持原幅度不变。
    s = {el:el, rx:0, ry:0, vx:0, vy:0,
         tx:0, ty:0, hold:false, raf:0,
         k:el.classList.contains("br-g") ? 0.45 : 1};
    map.set(el, s);
  }
  return s;
}
function paint(s){
  var e = s.el.style;
  e.setProperty("--rx", s.rx.toFixed(2) + "deg");
  e.setProperty("--ry", s.ry.toFixed(2) + "deg");
  // 反光层已移除：只写倾角，卡片上不会有任何亮斑或光刃。
}
function loop(s){
  if (s.raf) return;
  var last = performance.now();
  function step(now){
    var dt = Math.min(.032, (now - last) / 1e3); last = now;
    if (s.hold){                       // 按住/悬停：平滑跟手
      var a = 1 - Math.exp(-dt * 20);
      s.rx += (s.tx - s.rx) * a;  s.ry += (s.ty - s.ry) * a;
    } else {                           // 松手：弹簧阻尼积分回正（欠阻尼 → 有回弹）
      s.vx  += (-K * s.rx - C * s.vx) * dt;  s.rx += s.vx * dt;
      s.vy  += (-K * s.ry - C * s.vy) * dt;  s.ry += s.vy * dt;
    }
    paint(s);
    var settled = !s.hold &&
      Math.abs(s.rx) < .02 && Math.abs(s.ry) < .02 &&
      Math.abs(s.vx) < .05 && Math.abs(s.vy) < .05;
    if (settled){
      s.rx = s.ry = 0; s.vx = s.vy = 0;
      paint(s); s.raf = 0; return;
    }
    s.raf = requestAnimationFrame(step);
  }
  s.raf = requestAnimationFrame(step);
}
function pick(t){
  var el = t && t.closest ? t.closest(SEL) : null;
  return el ? init(el) : null;
}
function aim(s, e){
  var r = s.el.getBoundingClientRect();
  var px = (e.clientX - r.left) / r.width, py = (e.clientY - r.top) / r.height;
  var m = MAX * s.k;
  s.tx = Math.max(-m, Math.min(m, (0.5 - py) * 2 * m));
  s.ty = Math.max(-m, Math.min(m, (px - 0.5) * 2 * m));
}
function release(s){
  if (!s) return;
  s.hold = false; s.tx = 0; s.ty = 0;
  s.el.classList.remove("on");
  loop(s);
}
document.addEventListener("pointerdown", function(e){
  var s = pick(e.target); if (!s) return;
  s.hold = true;
  aim(s, e);
  s.el.classList.add("on"); paint(s); loop(s);
}, {passive:true});
document.addEventListener("pointermove", function(e){
  var s = pick(e.target); if (!s) return;
  if (e.pointerType === "touch" && !s.hold) return;   // 触摸必须按住才动，不干扰滚动
  var r = s.el.getBoundingClientRect();
  var px = (e.clientX - r.left) / r.width, py = (e.clientY - r.top) / r.height;
  if (px < -.25 || px > 1.25 || py < -.25 || py > 1.25) return;
  s.hold = true;
  aim(s, e);
  s.el.classList.add("on"); paint(s); loop(s);
}, {passive:true});
document.addEventListener("pointerup",     function(e){ release(pick(e.target)); }, {passive:true});
document.addEventListener("pointercancel", function(e){ release(pick(e.target)); }, {passive:true});
// 静态报告里卡片是现成的，载入即挂类；不挂的话第一次触碰才有反应，
// 用户第一眼看上去就是「没有任何效果」。
var allCards = document.querySelectorAll(SEL);
for (var ci = 0; ci < allCards.length; ci++) init(allCards[ci]);
document.addEventListener("pointerout", function(e){   // 鼠标划出卡片 → 弹回
  if (e.pointerType === "touch") return;
  var s = pick(e.target); if (!s) return;
  var to = e.relatedTarget;
  if (!to || !s.el.contains(to)) release(s);
}, {passive:true});
})();
"""

# 报告头「生成海报」用：优先弹独立窗口（可拖到第二块屏 / 直接 Ctrl+P）；
# 浏览器拦弹窗时 a[target=_blank] 兜底，保证按钮永远点得开。
POSTER_JS = """
function openPoster(a){
  var w = window.open(a.href, 'viewsprouter-poster',
                      'popup=yes,width=860,height=1180,left=100,top=40');
  if (w) { w.focus(); return false; }
  return true;
}
"""

# 【2026-12-05】七大板块分界 + 阅读定位：
# 不碰 HTML 里七个 <h4> 的文本和标签——进度卡/时间轴靠精确字符串注入、
# 评审靠 <h4> 正则抓章节名，动它们会断链。改为纯 CSS/JS 在浏览器端增强：
#   ① 给每个章节标题套一层带序号徽标+分隔线的章节条；
#   ② 顶部生成固定导航（第 N 节·共 M 节），滚动时当前章节自动滚到导航正中，点击平滑跳转；
#   ③ 全部标注 no-print，打印/PDF 时导航隐藏，章节条退化为普通加粗标题。
SECTION_CSS = """
/* —— 章节分界与阅读定位（JS 动态加 .sec-head / .sec-nav）—— */
.sec-head{display:flex;align-items:center;gap:12px;position:relative;
  margin:38px 0 18px;padding:13px 16px 13px 0;border-top:1px solid var(--line)}
.sec-head:first-of-type{border-top:0}
.sec-no{flex:0 0 auto;display:inline-flex;align-items:center;justify-content:center;
  min-width:40px;height:40px;padding:0 9px;border-radius:11px;
  background:linear-gradient(135deg,var(--teal),var(--teal-ink));
  color:#fff;font-size:15px;font-weight:800;letter-spacing:.5px;
  box-shadow:0 4px 12px rgba(15,143,126,.18)}
.sec-no small{display:block;font-size:9px;font-weight:600;opacity:.85;letter-spacing:1px}
.sec-title{flex:1 1 auto;font-size:var(--fs-h2);font-weight:700;color:var(--body-strong);
  line-height:1.35;margin:0}
.sec-of{flex:0 0 auto;font-size:11px;color:var(--muted);font-variant-numeric:tabular-nums;
  white-space:nowrap}
.sec-head h4{margin:0;padding:0;border:0;font-size:inherit;font-weight:inherit;color:inherit}
.sec-nav{position:sticky;top:0;z-index:60;display:flex;align-items:center;gap:6px;
  margin:-8px 0 14px;padding:9px 10px;border:1px solid var(--line);
  border-radius:12px;background:rgba(255,255,255,.94);backdrop-filter:blur(8px);
  box-shadow:0 6px 20px rgba(15,23,42,.06);overflow-x:auto;scrollbar-width:none}
.sec-nav::-webkit-scrollbar{display:none}
.sec-nav-tag{flex:0 0 auto;font-size:10px;font-weight:700;color:var(--muted);
  letter-spacing:.6px;padding-right:6px;border-right:1px solid var(--line);margin-right:2px}
.sec-nav a{flex:0 0 auto;font-size:12px;color:var(--muted);text-decoration:none;
  padding:6px 11px;border-radius:8px;white-space:nowrap;transition:.15s}
.sec-nav a:hover{background:#f1f5f9;color:var(--ink)}
.sec-nav a.on{background:var(--teal-ink);color:#fff;font-weight:700}
/* 左右留白：让第一/最后一节也能滚到导航正中间 */
.sec-nav-pad{flex:0 0 auto;pointer-events:none}
/* 点击目录跳转时，标题不被 sticky 导航盖住 */
.sec-head h4{scroll-margin-top:96px}
@media print{.sec-nav{display:none!important}.sec-head{margin:14px 0 8px;padding:6px 0;border-top:1px solid #ddd}
  .sec-no{background:#eee;color:#111;box-shadow:none;min-width:30px;height:30px;font-size:12px}
  .sec-of{display:none}}
@media(max-width:640px){.sec-head{gap:9px}.sec-no{min-width:34px;height:34px;font-size:13px}
  .sec-title{font-size:16px}.sec-of{display:none}}
"""

SECTION_JS = r"""
(function(){
  var sheet = document.querySelector('.sheet');
  if(!sheet) return;
  // 章节标题 = 直接位于 .sheet 下的 h4，文本以「一、二、…」开头
  var heads = [];
  Array.prototype.forEach.call(sheet.children, function(el){
    if(el.tagName !== 'H4') return;
    var t = (el.textContent||'').trim();
    if(!/^[一二三四五六七八九十]+、/.test(t)) return;
    heads.push(el);
  });
  if(!heads.length) return;
  var total = heads.length;
  var zh = ['一','二','三','四','五','六','七','八','九','十'];
  // ① 给每个标题套章节条
  heads.forEach(function(h,i){
    var full = (h.textContent||'').trim();
    var m = full.match(/^[一二三四五六七八九十]+、(.*)$/);
    var rest = m ? m[1] : full;
    h.setAttribute('id','sec-'+(i+1));
    // 保留 core-tag 等内联标签：把「序号、」从第一个文本节点里剥掉
    var inner = h.innerHTML;
    inner = inner.replace(/^[一二三四五六七八九十]+、\s*/, '');
    var wrap = document.createElement('div');
    wrap.className = 'sec-head no-print';
    wrap.innerHTML = '<span class="sec-no"><small>SECTION</small>'+(zh[i]||(i+1))+'</span>'
      + '<h4 id="sec-'+(i+1)+'">'+inner+'</h4>'
      + '<span class="sec-of">第 '+(i+1)+' / '+total+' 节</span>';
    h.parentNode.replaceChild(wrap, h);
  });
  // ② 顶部导航（左右留白让首尾章节也能滚到正中间）
  var nav = document.createElement('nav');
  nav.className = 'sec-nav no-print';
  nav.innerHTML = '<span class="sec-nav-tag">目录</span>'
    + '<span class="sec-nav-pad"></span>'
    + heads.map(function(h,i){
        var title = (h.textContent||'').trim().replace(/^[一二三四五六七八九十]+、\s*/,'')
                     .replace(/核心$/,'').slice(0,10);
        return '<a href="#sec-'+(i+1)+'" data-sec="'+(i+1)+'">'+(zh[i]||(i+1))+'·'+title+'</a>';
      }).join('')
    + '<span class="sec-nav-pad"></span>';
  sheet.insertBefore(nav, sheet.firstChild);
  // ③ 自动追踪：当前章节始终滚到导航正中间
  var links = nav.querySelectorAll('a');
  var pads = nav.querySelectorAll('.sec-nav-pad');
  var tag = nav.querySelector('.sec-nav-tag');
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var cur = -1;
  function sizePads(){
    var w = nav.clientWidth;
    if(!w || !links.length) return;
    var firstW = links[0].offsetWidth;
    var lastW = links[links.length-1].offsetWidth;
    var tagW = tag ? tag.offsetWidth : 0;
    pads[0].style.width = Math.max(0, Math.round((w-firstW)/2 - tagW - 16)) + 'px';
    pads[1].style.width = Math.max(0, Math.round((w-lastW)/2 - 16)) + 'px';
  }
  function center(n, instant){
    var a = links[n-1];
    if(!a) return;
    var lr = a.getBoundingClientRect(), nr = nav.getBoundingClientRect();
    var delta = (lr.left + lr.width/2) - (nr.left + nr.width/2);
    if(Math.abs(delta) < 2) return;
    var max = Math.max(0, nav.scrollWidth - nav.clientWidth);
    var left = Math.max(0, Math.min(max, nav.scrollLeft + delta));
    try { nav.scrollTo({left:left, behavior:(instant||reduce) ? 'auto' : 'smooth'}); }
    catch(e) { nav.scrollLeft = left; }
  }
  Array.prototype.forEach.call(links, function(a){
    a.addEventListener('click', function(e){
      e.preventDefault();
      var n = parseInt(a.getAttribute('data-sec'), 10);
      var el = document.getElementById('sec-'+n);
      if(el) el.scrollIntoView({behavior: reduce ? 'auto' : 'smooth', block:'start'});
      center(n, false);
    });
  });
  function sync(instant){
    var next = 1, y = window.scrollY + 130;
    for(var i=1;i<=total;i++){
      var el = document.getElementById('sec-'+i);
      if(el && el.getBoundingClientRect().top + window.scrollY <= y) next = i;
    }
    if(next === cur) return;
    cur = next;
    Array.prototype.forEach.call(links, function(a){
      a.classList.toggle('on', a.getAttribute('data-sec') === String(cur));
    });
    center(cur, !!instant);
  }
  window.addEventListener('scroll', function(){ sync(false); }, {passive:true});
  window.addEventListener('resize', function(){ sizePads(); center(cur, true); });
  sizePads();
  sync(true);
})();
"""


def parse_psych(text):
    """把 TYPE: / FINDING: / COST: / MISMATCH: / TURN: 解析成 dict。

    解析不出来（旧格式或规则文案）返回 {}，上层退回整段渲染，不会丢内容。
    """
    out, cur = {}, None
    for line in (text or "").splitlines():
        m = re.match(r"^(TYPE|FINDING|COST|MISMATCH|TURN)\s*[:：]\s*(.*)$", line.strip())
        if m:
            cur = m.group(1)
            out[cur] = m.group(2).strip()
        elif cur and line.strip():
            out[cur] += line.strip()
    return out


def _anchor_sentence(ev):
    """资源池导语：先说清「你的茧有多偏」，再说这一轮为什么把新入口排前面。

    2026-11-15 改。旧版第一句是「从你常看的 X 出发」，等于把用户按回茧里；
    现在同一句话必须同时交代「8 类里空了几类」和「排序为什么反过来」。
    HTML 报告和 Word 导出共用这一句。
    """
    if not ev:
        return ""
    p = B.profile(ev)
    if not p.get("valid"):
        return ("这次没读到能识别的标题，先按 8 大类把词摊开：每栏里的视频标题"
                "都真的出现栏名那个词，不换方向、不借别处的内容凑数。")
    # 2026-11-24 压缩：这句在「数据切片」和「资源池」各出现一次，
    # 原来 5 句 110 字。现在只留数字 + 一条排序理由，细节交给图与栏目标签。
    # 2026-11-25：写明口径。这里是「标题词命中 8 大类」，和上面「分区分布」的
    # 官方分类不同源（一条视频可同时命中多类，所以单类占比能到 50%+，
    # 而分区是单选、最高才十几）。不写清楚会出现「游戏占 53%」与「游戏 10%」并列的矛盾感。
    # 收尾必须跟着 blank 走：8 类全碰过还说「先排没碰过的」会自相矛盾（15:59 实测撞到）。
    _blank = p["blank"]
    if _blank:
        _tail = f"{_blank} 类没碰过 → 下面先排没碰过的。"
    else:
        _tail = f"{len(p['rows'])} 类全都碰过 → 下面从你碰得最少的类排起。"
    return (f'按标题词算（一条视频可命中多类），最重的是「{p["top_group"]}」占 '
            f'{p["top_share"] * 100:.0f}%；{_tail}每栏只放标题真含该词的视频。')


def _branches(ev, pool):
    """资源池的关键词分类分支树：HTML 与 Word 版共用同一份编排。"""
    try:
        from . import interests as _I
    except ImportError:
        try:
            import interests as _I
        except ImportError:
            import sys as _sys, os as _os
            _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
            import interests as _I
    try:
        return _I.branches(ev, pool)
    except Exception:
        return []


class MakeReport(Tool):
    name = "make_report"
    display_name = "检测报告"
    category = "生成"
    # 老脚本/测试桩只给 workspace+default_path 时也要能装配；
    # session_id 缺失就当 default，行为与改动前一致。
    needs = ("workspace", "default_path")
    description = "把指标/茧型诊断/破壁方案拼装为单文件 HTML 检测报告，落盘到 workspace"
    parameters = {
        "metrics": {"type": "object", "description": "五维指标"},
        "psych": {"type": "string", "description": "心理画像（茧型诊断）文本"},
        "resources": {"type": "array", "description": "破壁素材（供「回应你的问题」与动作清单使用，不是要展示的路线）"},
        "plan": {"type": "array", "description": "本周动作清单，4 条；每项写成字符串，或 {\"action\": 做什么, \"why\": 为什么（带具体数字）}"},
        "method": {"type": "array", "description": "判断一条内容值不值得看的判据"},
        "check": {"type": "string", "description": "这周怎么判断有没有用"},
        "pool": {"type": "array", "description": "资源池（按关键词分类的视频栏，来自 search_resources 的 pool 字段）"},
        "identity": {"type": "string", "description": "用户身份"},
        "asks": {"type": "array", "description": "用户在检测前对话里提出的问题/要求列表（报告会逐条回应）。可不传，后端会自动带上"},
        "question_hits": {"type": "array", "description": "按提问里的具体主题真搜到的视频（search_resources 返回），用于在回应里给出能点开的链接。可不传，后端会自动带上"},
        "path": {"type": "string", "description": "观看记录 CSV 路径，用于生成真实内容清单"},
    }

    def __init__(self, workspace=None, default_path=None, session_id=None):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.workspace = workspace or os.path.join(here, "workspace")
        # 历次体检档案按会话隔离；不传就是 default，老行为不变
        self.session_id = session_id
        # 模型常常只传 metrics/psych 就调 make_report，不传 path。
        # 没有路径就画不出「你到底看了什么」，整份报告会退回成数字罗列，
        # 所以这里用本次任务的数据源兜底。
        self.default_path = default_path

    def run(self, metrics=None, psych="", resources=None, plan=None, method=None,
            check="", identity="", path="", task_id="", pool=None, hot=None,
            fresh=None, asks=None, dialog=None, question_hits=None, **_):
        metrics = metrics or {}
        resources = resources or []
        # 模型两种给法都见过：字符串数组，或 [{"action":…, "why":…}]。
        # 在入口统一，落盘的 meta 也是同一结构，Word 导出跟着一起正确。
        plan = norm_plan(plan)
        method = norm_lines(method)
        path = (path or "").strip()
        if not path or not os.path.exists(path):
            path = self.default_path if (self.default_path and os.path.exists(self.default_path)) else ""
        ev = ev_mod.build(path, metrics) if path else {}
        # rid 要先算：报告头按钮和海报页脚都要写「同一份报告的 id」，不能各算各的时间戳。
        rid = task_id or datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        # 【历次体检档案】先读本会话已有历史（不含本次），渲染进 HTML；
        # 本次快照在报告写完后再追加，顺序反了会把自己也画进去。
        try:
            from . import report_history as RH
            history = RH.load(self.workspace, self.session_id)
        except Exception:
            RH, history = None, []
        html, meta, poster = self._build_html(metrics, psych, resources, plan, method, check,
                                              identity, ev, pool=pool or [], hot=hot or [],
                                              fresh=fresh or [], rid=rid,
                                              asks=asks, dialog=dialog,
                                              question_hits=question_hits,
                                              history=history)
        # 目录沙箱：rid 可由 task_id 参数影响，三个派生文件名必须一起校验。
        # 以前这里直接 os.path.join，模型给个 "../../evil" 之类就会写到工作区外。
        try:
            from sandbox import guard_many as _guard
        except ImportError:
            from ..sandbox import guard_many as _guard
        _paths, _err = _guard(self.workspace, {
            "report": f"{rid}.html", "poster": f"{rid}-poster.html", "meta": f"{rid}.json",
        })
        if _err:
            return {"ok": False, "summary": f"写入被沙箱拦下：{_err}",
                    "data": {"error": "sandbox"}, "artifacts": []}
        os.makedirs(self.workspace, exist_ok=True)
        path_out, poster_out, meta_out = _paths["report"], _paths["poster"], _paths["meta"]

        # 破茧进度：先算对照（读上一份快照），再存本次快照，顺序不能反——
        # 反了就会把「本次」当成上一次，出现自己跟自己比、新入口恒为 0。
        progress = {"state": "baseline", "new_count": 0, "new_words": []}
        try:
            snap = CP.make_snapshot(rid, metrics, ev,
                                    grade=meta.get("grade", ""),
                                    score=meta.get("score", 0))
            progress = CP.compare(self.workspace, snap)
            CP.save(self.workspace, snap)
            # 对照卡插在「一眼看懂」之后：用户第一屏就能看到进度。
            card = CP.card_html(progress)
            anchor2 = "<h4>二、你的五个健康分</h4>"
            if card and anchor2 in html:
                html = html.replace(anchor2, card + "\n" + anchor2, 1)
                html = html.replace("</style>", CP.PROGRESS_CSS + "\n</style>", 1)
        except Exception as e:
            print(f"[破茧进度] 快照/卡片失败（报告本身不受影响）：{e}")

        # 【历次体检档案】时间轴插在「一、一眼看懂」之前，CSS 与本段一起注入。
        # 这里只渲染已有历史（本次还没写进去），和上面的前后对照卡并存、互不替换。
        try:
            from . import report_history as _RH
            tl = _RH.timeline_html(history or [], cur_rid=rid)
            anchor1 = "<h4>一、一眼看懂你的信息健康</h4>"
            if tl and anchor1 in html:
                html = html.replace(anchor1, tl + "\n" + anchor1, 1)
                html = html.replace("</style>", _RH.CSS + "\n</style>", 1)
        except Exception as e:
            print(f"[历次档案] 时间轴渲染失败（报告本身不受影响）：{e}")

        tmp = path_out + ".tmp"
        last_err = None
        for _ in range(5):
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(html)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, path_out)
                # 同步落一份结构化数据，供 Word 版导出（/api/report/<rid>.docx）使用
                meta.update({"identity": identity, "metrics": metrics, "psych": psych,
                             "resources": resources, "plan": plan,
                             "method": method, "check": check,
                             "asks": [str(a) for a in (asks or [])][:6]})
                meta["progress"] = progress
                with open(meta_out, "w", encoding="utf-8") as f:
                    json.dump(meta, f, ensure_ascii=False, indent=1)
                # 报告本体落盘成功后再记历史：失败的报告不进时间轴。
                if RH is not None:
                    RH.save(self.workspace, self.session_id,
                            RH.snapshot(rid, metrics,
                                        grade=meta.get("grade", ""),
                                        score=meta.get("score", 0)))
                last_err = None
                break
            except PermissionError as e:
                last_err = e
                time.sleep(0.3)
            finally:
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
        if last_err:
            raise last_err
        # 摘要海报是附加交付物：写失败只记日志，绝不让整份长报告跟着失败。
        try:
            with open(poster_out, "w", encoding="utf-8") as f:
                f.write(poster)
        except OSError as e:
            print(f"[报告] 摘要海报写入失败（长报告不受影响）：{e}")
            poster_out = ""
        # 给评审 Agent 的紧凑摘要：只给章节名与统计，不给整份 HTML（省 token）。
        import re as _re
        try:
            _secs = [_re.sub(r"<[^>]+>", "", x).strip()
                     for x in _re.findall(r"<h4[^>]*>(.*?)</h4>", html, _re.S)]
            _secs = [s for s in _secs if s][:14]
        except Exception:
            _secs = []
        _mkeys = ("entropy", "diversity", "repeat_rate", "night_ratio", "save_rate", "total")
        review_info = {
            "sections": _secs,
            "asks": [str(a) for a in (asks or [])][:6],
            "asks_used": any("回应" in s for s in _secs),
            "metrics": {k: metrics.get(k) for k in _mkeys},
            "pool_cards": len(pool or []),
            "plan_items": len(plan or []),
        }
        return {
            "ok": True,
            "summary": f"报告已生成：{path_out}",
            "data": {"report_path": path_out, "report_id": rid,
                     "poster_path": poster_out, "review": review_info,
                     "progress": progress,
                     # 随内存交给 app.py 存进报告上下文，供后续追问时注入模型
                     # 注意：本方法里指标变量叫 metrics，不是 m（m 是 _build_html 的参数名）。
                     # 曾被误写成 _chat_brief(ev, m) 导致 make_report 每次抛 NameError，
                     # 表现就是「点检测后一路重试最后失败」——这里必须用 metrics。
                     "chat_brief": _chat_brief(ev, metrics)},
            "artifacts": [path_out],
        }

    # ---------- 回应专章 ----------
    def _asks_html(self, asks, dialog, ev, m, plan, resources, psych_parts,
                   progress=None, question_hits=None):
        """「回应你的问题」：按问题意图从本次真实证据里取数作答。

        旧版只有几条写死的关键词（时间/换/为什么…），用户问「我几点最容易刷进去」
        因为没有「时间」二字就落空，「换都换不掉」的「换」又被误判成要换资源。
        现在按「时段 / 作者 / 连刷 / 内容重复 / 时长 / 指标算法 / 资源 / 对比 / 导出」
        九类意图取数，每条问题可命中多类，最多给三段具体事实。
        """
        asks = [str(a).strip() for a in (asks or []) if str(a).strip()]
        if not asks:
            return "", []
        ev = ev or {}
        total = ev.get("total") or m.get("total") or 0

        def pct(x):
            try:
                return f"{float(x) * 100:.0f}%"
            except Exception:
                return "—"

        clusters = [c for c in (ev.get("topic_clusters") or []) if (c.get("share") or 0) >= 0.05]
        distinct = ev.get("distinct_titles") or 0
        slots = ev.get("hour_slots") or []
        night = sum(s.get("n", 0) for s in slots if s.get("h", 12) >= 23 or s.get("h", 12) < 5)
        night_pct = (night / total * 100) if total else 0
        worst_dim, worst_val = "", 0.0
        try:
            from .make_chart import health_values as _hv, DIMS as _D
            vals = _hv(m)
            if vals:
                wi = min(range(len(vals)), key=lambda i: vals[i])
                worst_dim, worst_val = _D[wi], vals[wi]
        except Exception:
            pass
        # 检测前 AI 说过的话：报告优先兑现这些承诺
        ai_said = "；".join(
            str(d.get("content"))[:120] for d in (dialog or [])
            if isinstance(d, dict) and d.get("role") == "assistant"
        )[:400]
        top_authors = [a for a in (ev.get("top_authors") or []) if a and a[0]][:3]
        streak_author = ev.get("streak_author") or ""
        streak_n = int(ev.get("streak_count") or 0)
        short_r = ev.get("short_video_ratio")
        long_r = ev.get("long_form_ratio")
        p50 = int(ev.get("watched_p50_sec") or 0)
        wd = ev.get("weekday_dist") or {}
        cat_streak = ev.get("cat_streak_name") or ""
        cat_n = int(ev.get("cat_streak_count") or 0)

        def facts(q):
            """按意图从证据层取真实事实；一个问题可命中多类，最多三段。"""
            out = []
            # ① 时段：几点 / 深夜 / 睡前 / 周末 / 时间花哪 / 刷进去
            if any(k in q for k in ("几点", "时段", "深夜", "睡前", "晚上", "时间花",
                                    "哪段时间", "周末", "工作日", "刷进去", "一天里")):
                if slots:
                    big = max(slots, key=lambda s: s.get("n", 0))
                    out.append(
                        f"你刷得最狠的是{big.get('slot', '')}（{big.get('n', 0)} 条，"
                        f"当时主要在看「{_esc(str(big.get('cat', '')))}」）；"
                        f"23 点以后占 {night_pct:.0f}%。")
                if wd and any(k in q for k in ("周末", "工作日")):
                    out.append("按星期看：" + "、".join(
                        f"{k} {v} 条" for k, v in list(wd.items())[:7]) + "。")
            # ② 作者：博主 / 同一个人 / 几个人 / 关注的人
            if any(k in q for k in ("博主", "作者", "同一个人", "几个人", "关注的人",
                                    "同一个号", "老在看", "熟脸", "供血", "账号")):
                if top_authors:
                    out.append("看得多的是" + "、".join(
                        _esc(str(a[0])) for a in top_authors)
                        + f"；前三位合计占 {pct(ev.get('top3_author_ratio'))}。")
                if streak_author and streak_n:
                    out.append(f"其中「{_esc(streak_author)}」最多连着刷了 {streak_n} 条。")
            # ③ 连刷 / 控制不住 / 少刷 / 戒掉
            if any(k in q for k in ("连着刷", "连刷", "控制不住", "少刷", "停不下", "戒掉")):
                if streak_author and streak_n:
                    out.append(f"最长一次是连着看「{_esc(streak_author)}」{streak_n} 条"
                               "——这就是「连刷克制」扣分的地方，方案第 1 条针对它。")
                elif worst_dim and "连刷" in worst_dim:
                    out.append(f"「连刷克制」是本次最短板（{round(worst_val * 100)}%），方案里先改它。")
            # ④ 内容重复 / 圈子窄 / 一类内容 / 话题
            if any(k in q for k in ("重复", "话题", "同类", "一类", "圈子", "一直",
                                    "内容盘", "标签")):
                if clusters and total:
                    top = clusters[0]
                    names = [x for x in (top.get("authors") or []) if x][:2]
                    who = f"（主要是{'、'.join(_esc(str(x)) for x in names)}）" if names else ""
                    out.append(f"{total} 条里「{_esc(str(top.get('name', '')))}」占 "
                               f"{pct(top.get('share'))}（{top.get('n', 0)} 条）{who}；"
                               f"去重后只有 {distinct} 个不同标题。")
                if cat_streak and cat_n:
                    out.append(f"还有一段连着 {cat_n} 条都是「{_esc(cat_streak)}」。")
            # ⑤ 时长：太短 / 长片 / 长视频 / 深度
            if any(k in q for k in ("太短", "长的", "长片", "长视频", "深度", "时长",
                                    "划走", "点开又")):
                if short_r is not None or long_r is not None:
                    out.append(f"短内容占 {pct(short_r)}，长片只占 {pct(long_r)}；"
                               f"单条观看中位数 {p50} 秒。")
            # ⑥ 指标 / 分数 / 怎么算 / 短板 / 茧房
            if any(k in q for k in ("怎么算", "分数", "五维", "短板", "健康", "严重",
                                    "程度", "茧房", "困住", "算法")):
                if worst_dim:
                    out.append(f"五维里最低的是「{_esc(worst_dim)}」"
                               f"（{round(worst_val * 100)}%），是最该先补的一项。")
                if "连刷" in q or "怎么算" in q:
                    out.append("「连刷克制」按最长连续看同一个人的条数算，连到 8 条即 0 分；"
                               f"你这次是 {streak_n} 条。")
            # ⑦ 资源 / 推荐 / 新方向 / 破茧路线 / 具体做什么
            # 「换都换不掉」是在抱怨作者集中，不是要换资源，必须排除。
            if any(k in q for k in ("推荐", "给我推", "找点", "想看", "想换", "换换口味",
                                    "新领域", "新入口", "破茧路线", "从明天", "三件事",
                                    "跳出来", "没看过", "用上", "有用", "消磨", "视野",
                                    "从哪开始", "怎么刷", "浪费")) and "换不掉" not in q:
                out.append("具体看什么直接翻下面的资源池：先看「先走这三步」，"
                           "那三条都落在你这次记录里没出现过的方向；每栏也标了离你的茧有多远。")
                if plan:
                    _p0 = plan[0]
                    _p0 = _p0.get("action") if isinstance(_p0, dict) else _p0
                    out.append("方案第 1 条：" + _esc(str(_p0)[:90]) + "。")
            # ⑧ 前后对比
            if any(k in q for k in ("进步", "上次", "这次比", "对比", "变化")):
                st = (progress or {}).get("state") or ""
                if st == "compare":
                    out.append("报告顶部的「破茧前后对照」卡就是这次和上次的对比，"
                               "新入口看卡片里的类目。")
                elif st == "baseline":
                    out.append("这是第一次检测，还没有可比的上一份；下次检测后会出现对照卡。")
                elif st == "mismatch":
                    out.append("两次检测间隔太短，对照卡会提示只做粗看。")
            # ⑨ 导出 / 存档
            if any(k in q for k in ("导出", "Word", "存档", "下载")):
                out.append("用报告上方的「下载 Word 版」按钮即可导出存档。")
            # 说不清的困惑：接住检测前 AI 说过的承诺
            if not out and any(k in q for k in ("没意思", "不对", "困住", "逃出来",
                                                "一片空白", "白")):
                if ai_said:
                    out.append(f"结合本次数据：{ai_said[:140]}")
                elif clusters and total:
                    out.append(f"这次 {total} 条记录里「{_esc(str(clusters[0].get('name', '')))}」"
                               f"占了 {pct(clusters[0].get('share'))}，"
                               "是不是这一块看腻了，往下看看破壁方案里换换口味的几条。")
            return out[:3]

        # 提问里点名的东西（「北邮」这类）：真搜到的视频要放在回答正文里，
        # 不能只说「看下面的资源池」——用户要的是能点开的链接。
        hits = {}
        hit_list = [h for h in (question_hits or []) if isinstance(h, dict)]
        for h in hit_list:
            if h.get("q"):
                hits[str(h["q"]).strip()] = h

        def _safe_url(u, prefix="https://www.bilibili.com/"):
            u = str(u or "")
            return u if u.startswith(prefix) else ""

        def topic_block(q, idx):
            h = hits.get(q)
            if h is None and idx < len(hit_list):
                h = hit_list[idx]
            if not h:
                return ""
            topic = str(h.get("topic") or "").strip()[:16]
            if not topic:
                return ""
            vids = [v for v in (h.get("videos") or []) if isinstance(v, dict)][:3]
            src = "本轮联网检索" if not h.get("offline") else "随包真视频缓存（本次未联网）"
            search_url = "https://search.bilibili.com/all?keyword=" + quote(topic)
            style = ('margin:6px 0 2px;padding:8px 10px;border-radius:8px;'
                     'background:rgba(13,148,136,.06);font-size:12.5px;line-height:1.65')
            if not vids:
                tried = [str(x) for x in (h.get("tried") or []) if str(x).strip()][:4]
                tried_txt = ("试过：" + "、".join(_esc(x) for x in tried) + "。") if tried else ""
                return (f'<div style="{style}"><b>你问的「{_esc(topic)}」</b>：'
                        f'这次搜到的候选里没有能确认相关的，宁可不列也不编名字。{tried_txt}'
                        f'<a href="{_esc(search_url)}" target="_blank" rel="noopener">'
                        f'打开 B站 搜「{_esc(topic)}」的真实结果 ↗</a></div>')
            lines = []
            for n, v in enumerate(vids, 1):
                url = _safe_url(v.get("url"))
                if not url:
                    continue
                who = str(v.get("author") or "").strip()
                space = _safe_url(v.get("space"), "https://space.bilibili.com/")
                who_html = (f'<a href="{_esc(space)}" target="_blank" rel="noopener">'
                            f'{_esc(who)}</a>' if who and space else _esc(who or "UP 主"))
                meta = " · ".join(x for x in [
                    str(v.get("duration") or ""),
                    str(v.get("play_text") or ""),
                    str(v.get("age_text") or ""),
                ] if x)
                lines.append(
                    f'<div style="margin:2px 0">{n}. '
                    f'<a href="{_esc(url)}" target="_blank" rel="noopener">'
                    f'《{_esc(str(v.get("title") or "")[:48])}》</a>'
                    f'<span style="color:var(--muted,#7a8699)"> — {who_html}'
                    f'{(" · " + _esc(meta)) if meta else ""}</span></div>')
            return (f'<div style="{style}"><b>你问的「{_esc(topic)}」</b>'
                    f'（{_esc(src)}）：这几条是能直接点开的真视频——<br>'
                    + "".join(lines)
                    + f'<a href="{_esc(search_url)}" target="_blank" rel="noopener">'
                      f'在 B站 搜更多「{_esc(topic)}」↗</a></div>')

        items = []
        for i, q in enumerate(asks[:6]):
            extra = topic_block(q, i)
            a_bits = facts(q)
            if not a_bits:
                if extra:
                    # 有真链接就是回答本身，别再叠一句「已并入方案」自相矛盾
                    a_bits = []
                elif ai_said:
                    a_bits = [f"结合本次检测的数据与下方方案：{ai_said[:140]}"]
                else:
                    a_bits = ["答案已并入「破壁方案」与「茧型诊断」两节，往下看对应条目。"]
            lead = f"（来源：你检测前的原话）" if i == 0 else ""
            _qa_items = "".join(f"<p style='margin:0 0 4px'>{x}</p>" for x in a_bits)
            a_html = f'<div class="qa-a">{_qa_items}</div>' if a_bits else ""
            _lead_div = f'<div class="qa-from">{lead}</div>' if lead else ""
            items.append(
                f'<div class="qa"><div class="qa-n">{i + 1}</div><div class="qa-body">'
                f'<div class="qa-q">{_esc(q)}</div>'
                f'{a_html}'
                f'{extra}'
                f'{_lead_div}'
                f"</div></div>")

        head = ('<div class="insight" style="border-left:3px solid var(--teal)">'
                '<b>这一节只回答你在检测前对话里提出的问题</b>——'
                '答案全部来自本次采集的真实记录与检索结果，不掺模板话术。</div>')
        html = (f'<h4><span style="display:inline-flex;align-items:center;gap:6px">'
                f'{icon("chat", 15)}回应你的问题（{len(items)} 条）</span></h4>{head}'
                + "".join(items))
        return html, asks[:6]

    # ---------- 证据段 ----------
    def _evidence_html(self, ev, cat_word):
        """你的茧长什么样：不是「娱乐 83%」，是「这三件事你看了 149 遍」。

        用户的原话是「你只是分析了一下数据，没告诉我具体一直在看哪些内容」。
        所以这一节的地基必须是标题原文：每一条论断下面都得压着几条他自己认得的标题，
        否则又退回成一句正确的废话。
        """
        if not ev:
            return ""
        total = ev.get("total") or 0
        clusters = [c for c in (ev.get("topic_clusters") or []) if c.get("share", 0) >= 0.05]
        rep = ev.get("repeat_ratio") or 0
        distinct = ev.get("distinct_titles") or 0
        span = ev.get("days_span") or 0

        # ① 开头一句：把「重复」这件事变成一个能自己验证的数字
        if distinct and total:
            if rep >= 0.35:
                lead = (f'{total} 条记录，只有 <b>{distinct}</b> 个不同的标题——'
                        f'平均每个标题你看了 <b>{total / distinct:.1f}</b> 遍。')
            else:
                lead = (f'{total} 条记录，覆盖 <b>{distinct}</b> 个不同标题，摊得比较开。'
                        f'下面是它的实际构成。')
        else:
            lead = f'这 {total} 条记录，是下面这些东西拼起来的。'

        # ② 主题簇：每簇给条数、跨度、供给者、三条真实标题
        cards = []
        for i, c in enumerate(clusters[:3], 1):
            au = [a for a in (c.get("authors") or []) if a]
            if len(au) == 1:
                who = f'全部来自同一个人：<b>{_esc(au[0])}</b>'
            elif len(au) == 2:
                who = f'只来自 2 个人：<b>{_esc(au[0])}</b>、<b>{_esc(au[1])}</b>'
            elif au:
                who = (f'来自 {c.get("author_n") or len(au)} 个人，'
                       f'主要是 <b>{_esc(au[0])}</b>、<b>{_esc(au[1])}</b>')
            else:
                who = ""
            days = c.get("days") or 0
            span_txt = (f'{span} 天里有 <b>{days}</b> 天出现' if span and days
                        else f'分布在 <b>{days}</b> 天')
            titles = "".join(f"<li>{_esc(_quote(t))}</li>" for t in (c.get("titles") or [])[:3])
            has_items = bool(c.get("items"))
            # 可点的簇卡用 <a href="#cl-N">，详情页靠 CSS :target 打开：
            # 预览面板 / 内嵌 iframe 常常不执行脚本，脚本方案点了没反应，
            # 纯 CSS 走到哪里都能开。
            cards.append(
                '<a class="cl-card' + (' cl-open" href="#cl-%d"' % i if has_items else '"') + ">"
                f'<div class="cl-h"><span class="cl-no">{i}</span>'
                f'<b class="cl-name">{_esc(c["name"])}</b>'
                f'<span class="cl-n">{c["n"]} 条 · {c["share"] * 100:.0f}%</span>'
                f'<span class="cl-d">{span_txt}</span></div>'
                f'<ul class="cl-t">{titles}</ul>'
                + (f'<div class="cl-a">{who}</div>' if who else "")
                + ('<div class="cl-more">点开看这 %d 条 →</div>' % c["n"] if has_items else "")
                + "</a>"
            )
        cover = sum(c["n"] for c in clusters[:3])

        # ③ 时段：几点在看什么。深夜占一半的人，往往不是内容选错了，是时段决定的
        slots = ev.get("hour_slots") or []
        slot_html = ""
        if slots:
            rows = "".join(
                f'<div class="sl-row"><span class="sl-name">{_esc(s["slot"])}</span>'
                f'<span class="sl-n">{s["n"]} 条</span>'
                f'<span class="sl-c">{_esc(s["cat"])} {s["cat_n"]} 条'
                f'（{s["cat_share"] * 100:.0f}%）</span></div>'
                for s in slots)
            slot_html = ('<div class="slot-box"><div class="slot-h">几点在看什么</div>'
                         + rows + "</div>")
            big = max(slots, key=lambda s: s["n"])
            if big["cat_share"] >= 0.7 and big["n"] >= total * 0.4:
                tail = "基本没换过。" if big["cat_share"] >= 0.85 else "也很少换。"
                slot_html += (f'<p class="cl-note"><b>{_esc(big["slot"])}</b> 是你最重的一段，'
                              f'<b>{big["n"]}</b> 条，其中 <b>{big["cat_n"]}</b> 条是'
                              f'{_esc(big["cat"])}——同一个时段、同一种内容，{tail}</p>')

        # ④ 收口一句：把上面的数字压成一句他没法反驳的话
        close = ""
        if clusters and slots:
            top = clusters[0]
            names = []
            for c in clusters[:3]:
                for a in (c.get("authors") or []):
                    if a and a not in names:
                        names.append(a)
            big = max(slots, key=lambda s: s["n"])
            if cover >= total * 0.5 and rep >= 0.3:
                close = (f'所以你的茧不是「爱看娱乐」这种笼统说法——'
                         f'是 {len(names) or len(clusters)} 个人、{len(clusters[:3])} 种东西，'
                         f'在 <b>{_esc(big["slot"])}</b> 反复出现，占了你这 {total} 条里的 '
                         f'<b>{cover}</b> 条。')
            else:
                close = (f'你的内容不算窄，但偏向很清楚：{_esc(top["name"])}这一类就占了 '
                         f'{top["n"]} 条，而且集中在 <b>{_esc(big["slot"])}</b>。')
        close_html = f'<div class="cl-close">{close}</div>' if close else ""
        no_cluster = ("" if cards else
                      '<p class="cl-note">没有哪一类内容特别集中——下面是各时段的实际构成，'
                      '偏的地方往往在时段，不在题材。</p>')

        return (f'<p class="cl-lead">{lead}</p>'
                + "".join(cards)
                + no_cluster
                + slot_html
                + close_html)

    # ---------- 簇卡详情页：点开一簇，看这一簇的全部记录 ----------
    @staticmethod
    def _cl_modal_html(ev):
        """第三节主题簇卡的「详情页」。

        用户的需求原话：卡片上只放 3 条标题认方向，点开要看他自己看过的
        全部视频。明细不裁不拼——重复看的同一条也照列，因为「看了 N 遍」
        本身就是茧的证据。

        实现用 CSS :target 而不是脚本：簇卡是 <a href="#cl-N">，这里输出
        三个 id=cl-N 的固定层，`:target` 命中哪个就显示哪个。预览面板 /
        内嵌 iframe 经常不执行 JS，脚本方案点了没反应；纯 CSS 到处能开，
        连离线单文件也不需要任何依赖。
        """
        if not ev:
            return ""
        clusters = [c for c in (ev.get("topic_clusters") or [])
                    if c.get("share", 0) >= 0.05 and c.get("items")]
        out = []
        for i, c in enumerate(clusters[:3], 1):
            items = sorted(c["items"], key=lambda x: x.get("d") or "", reverse=True)
            rows = []
            for it in items:
                meta = " · ".join(_esc(x) for x in
                                  (it.get("a"), it.get("d"), it.get("c")) if x)
                rows.append('<li><div class="cl-mt">' + _esc(it.get("t")) + "</div>"
                            + (f'<div class="cl-mm">{meta}</div>' if meta else "")
                            + "</li>")
            stats = (f'{c["n"]} 条观看 · 占 {c["share"] * 100:.0f}%'
                     + (f' · 来自 {c["author_n"]} 个人' if c.get("author_n") else "")
                     + (f' · 分布在 {c["days"]} 天里' if c.get("days") else ""))
            out.append(
                f'<div class="cl-modal" id="cl-{i}">'
                '<a class="cl-mask" href="#_" aria-label="关闭"></a>'
                '<div class="cl-panel">'
                '<div class="cl-mh"><div class="cl-mh-l">'
                f'<div class="cl-mname"><span class="cl-no">{i}</span>'
                f'<b>{_esc(c["name"])}</b></div>'
                f'<div class="cl-mstats">{stats}</div></div>'
                '<a class="cl-x" href="#_" aria-label="关闭">✕</a></div>'
                '<ul class="cl-mlist">' + "".join(rows) + "</ul>"
                "</div></div>")
        return "".join(out)

    # ---------- 收藏夹：他自己写的书单 ----------
    @staticmethod
    def _fav_html(ev):
        """收藏是整份数据里唯一一个「他自己按下的按钮」。

        观看记录里混着算法塞的、深夜滑的、手带过去的；收藏是明确的「这个我要」。
        所以这一块能说一件别的地方说不了的话：**你说过要看，但没看。**
        它比任何「我们觉得你该看什么」都难反驳——素材是他自己挑的。
        """
        fv = (ev or {}).get("fav_layer") or {}
        n = fv.get("n") or 0
        if n < 3:
            return ""
        uw = fv.get("unwatched_n", 0)
        if uw == 0:
            lead = (f'你存了 <b>{n}</b> 条，都看过了——这份收藏夹更像书签，'
                    f'不是「以后要看」的清单。')
        elif uw >= n:
            lead = f'你存了 <b>{n}</b> 条，一条都没进过观看记录。'
        else:
            lead = f'你存了 <b>{n}</b> 条，其中 <b>{uw}</b> 条从没进过观看记录。'
        items = []

        # ① 品类差集：收藏里多、观看里没有的方向——他想要，但没走过去
        for g in (fv.get("cat_gap") or [])[:2]:
            items.append(f'收藏里 <b>{_esc(g[0])}</b> 占 <b>{g[1] * 100:.0f}%</b>，'
                         f'你的观看记录里是 <b>{g[2] * 100:.0f}%</b>')

        # ② 存了却一次没点开的人：这是最便宜的破茧入口，也是这一块最扎的一句
        na = fv.get("new_authors") or []
        if na:
            bits = []
            for a in na[:3]:
                name, mid, title = a[0], a[1], a[2]
                who = (f'<a class="fav-a" href="https://space.bilibili.com/{mid}" '
                       f'target="_blank" rel="noopener">{_esc(name)}</a>' if mid
                       else _esc(name))
                bits.append(f'{who}《{_esc(title)}》')
            more = (f'，还有 {fv["new_author_n"] - 3} 位'
                    if fv.get("new_author_n", 0) > 3 else '')
            items.append(f'存了但一次没点开的人 <b>{fv.get("new_author_n", 0)}</b> 位：'
                         + "、".join(bits) + more)

        # ③ 时长落差：想深看 vs 只看浅的
        fd, hd = fv.get("dur_p50_min") or 0, fv.get("watch_dur_p50_min") or 0
        if fd and hd and fd >= 10 and fd >= hd * 2:
            items.append(f'你收藏的时长中位数是 <b>{fd}</b> 分钟，'
                         f'你实际看的是 <b>{hd}</b> 分钟')

        # ④ 最久没兑现的一条
        od = fv.get("oldest") or {}
        if od.get("days", 0) >= 30 and od.get("title"):
            items.append(f'《{_esc(od["title"])}》是 <b>{od["days"]}</b> 天前存的，'
                         f'一次没打开（{_esc(od.get("author") or "")}）')

        if not items:
            return ""
        lis = "".join(f'<div class="fav-li"><i>·</i><span>{x}</span></div>' for x in items)
        return ('<div class="favbox"><div class="fav-h">你的收藏夹：一份没兑现的书单</div>'
                f'<p class="fav-lead">{lead}它比任何推荐都难反驳——素材是你自己挑的。</p>'
                f'{lis}</div>')

    # ---------- 茧型卡 ----------
    @staticmethod
    def _cocoon_html(psych):
        parts = parse_psych(psych)
        if not parts.get("TYPE"):
            # 非结构化文本（旧格式/规则兜底）：整段呈现，不丢内容
            return f'<div class="insight"><span class="tag">推断</span>{_esc(psych)}</div>', {}
        rows = ""
        for key, label in (("FINDING", "数据里最反常的一条"), ("COST", "它在让你失去什么"),
                           ("MISMATCH", "你说的和数据哪里不一样"), ("TURN", "今晚先做这一件")):
            if parts.get(key):
                rows += (f'<div class="diag-row"><div class="diag-k">{label}</div>'
                         f'<div class="diag-v">{_esc(parts[key])}</div></div>')
        html = (f'<div class="cocoon"><div class="cocoon-type">你的茧型：'
                f'<b>{_esc(parts["TYPE"])}</b></div>{rows}</div>')
        return html, parts

    def _bubble_html(self, prof, counts):
        """「你的茧有多大」：8 大类的真实命中分布，一眼看出偏在哪、空在哪。

        不是平台分区占比，也不是模型估的兴趣——分母是这次读到的真实标题。
        空白类用橙色标出来：它们才是资源池该先给的东西。
        """
        p = prof or {}
        rows = p.get("rows") or []
        # 读不到可识别标题时不画 8 根空条：那会被误读成「你 8 类都没看」，
        # 等于用一张漂亮的图撒谎。改成一句如实说明，不硬套茧房结论。
        if not p.get("valid"):
            return ('<div class="bm fx"><div class="bm-cap">这次没法判断你的茧有多大</div>'
                    f'<p class="bm-line">{p.get("one_line", "")}</p></div>')
        if not rows:
            return ""
        top_share = p.get("top_share") or 0
        max_share = top_share or 1
        bars = []
        for r in rows:
            n = int(r.get("n") or 0)
            share = float(r.get("share") or 0)
            w = round(share / max_share * 100) if share else 0
            state = ('<span class="bm-blank">空白 · 0 次</span>' if n == 0 else
                     f'<span class="bm-n">{n} 次 · {share * 100:.0f}%</span>')
            bars.append(
                '<div class="bm-row">'
                f'<span class="bm-name">{_esc(r["group"])}</span>'
                f'<span class="bm-track"><i class="{"" if n else " zero"}" '
                f'style="width:{w}%"></i></span>{state}</div>')
        nums = (
            f'<div class="bm-num"><b>{p.get("covered", 0)}/8</b><span>踩过的大类</span></div>'
            f'<div class="bm-num"><b>{top_share * 100:.0f}%</b><span>最重一类占比</span></div>'
            f'<div class="bm-num"><b>{p.get("narrow", 0)}</b><span>茧房浓度 0-100</span></div>')
        desc = B.describe(p, counts)
        tail = f'<p class="bm-tail">{desc}</p>' if desc else ""
        return (
            '<div class="bm fx"><div class="bm-cap">先看清你的茧有多大</div>'
            f'<div class="bm-nums">{nums}</div>'
            f'<div class="bm-rows">{"".join(bars)}</div>'
            f'<p class="bm-line">{p.get("one_line", "")}</p>{tail}'
            '<p class="bm-foot">口径：把你这次读到的真实标题逐条比对 8 大类词表，'
            '命中一次记一次；一条标题可能同时命中两类。空白不等于你不感兴趣，'
            '只说明这次记录里它一次都没出现——这正是茧房的形状。</p></div>')

    def _starts_html(self, starts):
        """「先走这三步」：从茧外/半步栏里挑 3 个不同大类的真实入口。"""
        if not starts:
            return ""
        cards = []
        for i, s in enumerate(starts, 1):
            title = _quote(str(s.get("title") or ""))
            url = _esc(str(s.get("url") or "#"))
            word = _esc(str(s.get("word") or ""))
            group = _esc(str(s.get("group") or ""))
            zone = _esc(str(s.get("zone") or "outside"))
            label = _esc(str(s.get("zone_label") or "茧外·新入口"))
            why = _esc(str(s.get("why") or ""))
            cards.append(
                f'<a class="start-card z-{zone}" href="{url}" target="_blank" rel="noopener">'
                f'<span class="start-no">{i}</span>'
                f'<span class="start-h"><b>{word}</b><i>{group}</i>'
                f'<em class="z-badge z-{zone}">{label}</em></span>'
                f'<span class="start-why">{why}</span>'
                f'<span class="start-v">先点开这条 → {_esc(title)}</span></a>')
        return ('<div class="starts"><div class="starts-h">先走这三步'
                '<span>都来自这次记录里没出现过的方向，每条都能点开</span></div>'
                + "".join(cards) + '</div>')

    def _pool_html(self, pool, sec_no="六", anchor_text="", tree=None, bubble=None):
        """资源池：按用户给的关键词摊开的整张地图（不跨领域）。

        路线回答「我先看什么」，池子回答「这些词各自有什么值得看的」。
        2026-11-14 起，每栏＝一个关键词，栏里每一条的标题都必须真的出现
        那个词；不再用熟词当门牌、里面塞破茧方向的学科内容。
        质量线（标题实词 / 分区 / 播放 / 原创 / 反垃圾）由 keyword_pool 统一把。

        2026-11-15 起默认「茧外优先」：bubble 带进 8 类命中分布、每栏距离
        标注和 3 个破茧起点。只改顺序与标注，不改任何一栏的词与视频。
        """
        if not pool:
            return ""
        bubble = bubble or {}
        starts_html = self._starts_html(bubble.get("starts") or [])
        counts = bubble.get("counts") or {}
        zone_bar = ""
        if bubble.get("prof", {}).get("valid") and bubble.get("tree_valid"):
            zone_bar = (
                '<div class="zone-filter" id="zone-filter">'
                '<span>按离茧的距离看：</span>'
                '<button type="button" data-z="all" class="on">全部</button>'
                f'<button type="button" data-z="outside">茧外 {counts.get("outside", 0)}</button>'
                f'<button type="button" data-z="edge">半步 {counts.get("edge", 0)}</button>'
                f'<button type="button" data-z="inside">茧内 {counts.get("inside", 0)}</button>'
                '</div>')
        # 抖音条目由 search_resources 在数据出口统一控制：开关关闭时
        # _no_douyin() 已把抖音栏 / 条目剔干净；开启时这里照原样渲染。
        # 报告层不再二次过滤——否则真抓到的抖音内容会被静默丢掉，
        # 只留下一句「没搜到」，看起来像平台没内容。
        # 「兴趣版图」独立卡已撤：「认出你在看什么」压成这一行导语，
        # 这批词不再只用来描述茧，而是资源池栏目的门牌来源。
        # 句子由 render() 统一算好，HTML 与 Word 版共用同一句。
        anchor_line = ('<p class="res-anchor">' + _esc(anchor_text) + '</p>') if anchor_text else ""
        total = sum(len(g.get("items") or []) for g in pool)
        # 不再因「内容太少」整块隐去资源池：ensure_pool 已经保证每一栏都有
        # 真实视频，宁可少而实，也不能让这一节凭空消失。
        def rows_html(items):
            rows = []
            for it in items or []:
                v = it.get("video") or {}
                meta = []
                if it.get("fans_text"):
                    meta.append(f'{it["fans_text"]}粉')
                if v.get("duration"):
                    meta.append(v["duration"])
                if v.get("play_text"):
                    meta.append(f'{v["play_text"]}播放')
                if v.get("fav_rate"):
                    meta.append(f'收藏率 {v["fav_rate"] * 100:.1f}%')
                # 抖音搜索结果没有 B 站那套播放/收藏率，统计信息由采集器直接拼好；
                # 拿不到的字段一律不显示，不拿别的数字冒充。
                if it.get("dy") and v.get("extra"):
                    meta = [v["extra"]]
                title = v.get("title") or ""
                # 每条都标清出处。用户当面问过「这些内容到底从哪抓的」，
                # 一句「B 站真抓」把现场抓的和随包库混在一起，含糊不得。
                if it.get("personal"):
                    badge = ('<span class="src-tag mine" title="你在这条对话里点名想了解的，'
                             '本轮真去 B站 搜到，标题和链接都可点开核对">你点名的</span>')
                elif it.get("dy"):
                    badge = ('<span class="src-tag dy" title="抖音站内搜索页读到的公开结果，'
                             '不读你的收藏 / 观看历史，也不伪造请求签名">抖音·站内搜索</span>')
                elif it.get("seed"):
                    badge = ('<span class="src-tag lib" title="随包真视频快照，本轮没重抓，'
                             '标题 / BV 号都真实可核对">B站·补位库</span>')
                else:
                    badge = ('<span class="src-tag live" title="本轮 B站 公开搜索现场抓到">'
                             'B站·本轮</span>')
                # 【反馈】按 bvid / URL 生成稳定 key；状态由前端从接口读后上色，
                # 静态 HTML 不写死用户投票（同一份报告可能给多人看）。
                from . import resource_feedback as _RF
                fb_key = _RF.vote_key(it)
                fb = (f'<span class="fb" data-key="{_esc(fb_key)}">'
                      '<button type="button" data-v="up" title="这条对我有用，下次多推">有用</button>'
                      '<button type="button" data-v="down" title="这条对我没用，下次少推">没用</button>'
                      '</span>') if fb_key else ""
                rows.append(
                    '<div class="pool-li">'
                    f'<a class="pool-who" href="{_esc(it.get("space") or v.get("url") or "#")}" '
                    f'target="_blank">{_esc(it.get("who", ""))}</a>' + badge +
                    f'<span class="pool-m">{" · ".join(meta)}</span>' + fb +
                    f'<a class="pool-t" href="{_esc(v.get("url") or "#")}" target="_blank">'
                    f'{_esc(_quote(title))}</a></div>'
                )
            return "".join(rows)

        # 分支版面：8 大类作树干、关键词作标签，每个词下只挂「标题里真有这个词」
        # 的视频。不再画跨领域方向节点，也不再写「→ 社会学」这种箭头。
        # 用 <details> 而不是 JS 弹层——报告是落盘的静态 HTML，也要能打印/转发。
        tree_html = ""
        if tree:
            tblocks = []
            for idx, br in enumerate(tree):
                gname = _esc(str(br.get("group") or ""))
                hit = bool(br.get("hit"))
                cold = bool((br.get("bubble") or {}).get("cold"))
                gzone = _esc(str(br.get("zone") or "unknown"))
                tags = br.get("tags") or []
                sugs = br.get("suggest") or []
                chips = []
                for t in tags:
                    word = _esc(str(t.get("tag") or ""))
                    z = _esc(str(t.get("zone") or "unknown"))
                    fam = bool(t.get("familiar"))
                    cnt = (f'<i>×{t.get("n") or 0}</i>' if fam else "")
                    tip = _esc(str(t.get("why") or "这一栏的视频标题里都真的出现了这个词"))
                    chips.append(
                        f'<span class="br-tag z-{z}" title="{tip}">{word}{cnt}</span>')
                for s in sugs:
                    if isinstance(s, dict):
                        word = str(s.get("word") or "")
                    else:
                        word = str(s)
                    # 虚线词是真能点的站内搜索入口：没抓过内容 ≠ 网上没有视频。
                    href = "https://search.bilibili.com/all?keyword=" + quote(word)
                    chips.append(
                        f'<a class="br-tag new" href="{_esc(href)}" target="_blank" '
                        f'rel="noopener" title="这一类里你还没碰过的词，点开去站内找">'
                        f'{_esc(word)}</a>')
                nodes = []
                n_items = 0
                for t in tags:
                    its = t.get("items") or []
                    if not its:
                        continue
                    n_items += len(its)
                    z = _esc(str(t.get("zone") or "unknown"))
                    zlabel = _esc(str(t.get("zone_label") or "未判定"))
                    why = _esc(str(t.get("why") or ""))
                    nodes.append(
                        f'<div class="br-node" data-zone="{z}"><div class="br-h">'
                        f'<b>{_esc(str(t.get("tag") or ""))}</b>'
                        f'<em class="z-badge z-{z}">{zlabel}</em>'
                        f'<span class="br-arrow">{len(its)} 条 · 按这个词搜到的</span>'
                        f'</div><div class="br-why">{why}</div>'
                        f'<div class="br-rows">{rows_html(its)}</div></div>')
                gn = int((br.get("bubble") or {}).get("n") or br.get("n") or 0)
                state = ('<span class="br-cold">记录里 0 次命中</span>' if cold
                         else f'<span class="br-warm">记录里 {gn} 次命中</span>')
                summ = (f'{state} · {len(nodes)} 个关键词 · {n_items} 条视频')
                # 默认展开排在最前的两类（由 bubble_map 排成空白大类优先），
                # 不再像旧版那样「有记录的大类才展开」——那正是把人按回茧里。
                open_attr = " open" if idx < 2 else ""
                tblocks.append(
                    f'<details class="br-g" data-zone="{gzone}"{open_attr}>'
                    f'<summary class="br-g-h"><span class="br-dot{"" if cold else " off"}"></span>'
                    f'<b>{gname}</b><span class="br-g-m">{summ}</span>'
                    f'<span class="br-caret">⌄</span></summary>'
                    f'<div class="br-g-b"><div class="br-tags">{"".join(chips)}</div>'
                    + "".join(nodes) + '</div></details>')
            tree_html = (
                '<p class="br-lead">把你给的那批词按 8 类摊成树枝，'
                '<b>空白大类排在最前、每一栏也按「茧外 → 半步 → 茧内」排</b>：'
                '橙色是这次记录里 0 次命中的新入口，蓝色是同类里没碰过的新词，'
                '灰色是你已经看过的同温层。每栏都写了一句「为什么算破茧」，'
                '理由只取你这次的真实记录，不靠模型猜。'
                '<b>一个词一栏，栏里每一条视频的标题都真的出现这个词</b>；'
                '不换方向、不串到别的类目、不借别处的内容凑数，'
                '每条后面都标了是「本轮现场抓的」还是「随包库补的位」。</p>'
                '<div class="br-tree">' + "".join(tblocks) + '</div>')

        # 树枝已经把每一栏关键词内容都领走了：有树枝就不再平铺一遍，
        # 免得同一位博主在一份报告里出现两次，也免得平铺区又冒出学科方向名。
        # 只有树枝没生成（异常兜底）时才平铺，且只平铺关键词栏。
        # 抖音不再单独成块（2026-11-15）：每条都按关键词挂进树枝对应的栏里，
        # 和 B 站条目并列、带「抖音·站内搜索」徽标。旧版把各词的结果倒进一个
        # 大锅，健身词下混进《第五人格》整活，用户看到的就是「分类杂乱」。
        flat = [] if tree else [g for g in pool
                                if g.get("keyword") and not g.get("dy")
                                and (g.get("items") or [])]
        blocks = []
        for g in flat:
            blocks.append(
                f'<div class="pool-g"><div class="pool-h">{_esc(g.get("label", ""))}'
                f'<span>{len(g.get("items") or [])} 位</span></div>'
                + rows_html(g.get("items") or []) + "</div>"
            )
        flat_html = ""
        if blocks:
            flat_html = ('<h5 class="res-flat-h">按关键词搜到的内容</h5>'
                         + '<div class="pool">' + "".join(blocks) + "</div>")

        # 「这些内容到底从哪抓的」：摊开写在资源池顶部，而不是塞在页脚。
        # 两个平台各自怎么来、有什么字段、没抓到会怎样，全部照实写。
        words = []
        for br in (tree or []):
            if br.get("hit"):
                for t in (br.get("tags") or [])[:2]:
                    w = str(t.get("tag") or "").strip()
                    if w and w not in words:
                        words.append(w)
            if len(words) >= 4:
                break
        if not words:
            words = [str(g.get("label") or "")[:6] for g in (pool or [])[:2]]
        doors = "".join(
            f'<a class="src-door" href="https://www.douyin.com/search/{quote(w)}" '
            f'target="_blank" rel="noopener">抖音搜「{_esc(w)}」↗</a>'
            for w in words[:4] if w)
        _dy_n = sum(1 for g in (pool or [])
                    for it in (g.get("items") or []) if it.get("dy"))
        if _dy_n:
            _dy_state = f'本轮 <b>{_dy_n} 条</b>，已按词挂进对应栏；标题复核 + 质量过滤后才收。'
        else:
            _dy_state = '本轮没有合格抖音结果（未连上 / 未登录 / 没过复核），只出 B 站，不编内容。'
        src_note = (
            '<div class="res-src"><span class="res-src-b">出处</span>'
            '<span class="res-src-sub">'
            '<b>你点名的</b>＝本轮按你原话真搜；'
            '<b>B站·本轮</b>＝按词现场搜；'
            '<b>B站·补位库</b>＝真视频快照（本轮没重抓，可点开核对）；'
            '<b>抖音</b>：' + _dy_state +
            '</span></div>')
        # 一眼看清「多少条是有根据的」：个性化/本轮实抓 与 补位库分开计数
        _mine = sum(1 for g in (pool or []) for it in (g.get("items") or [])
                    if it.get("personal"))
        _live = sum(1 for g in (pool or []) for it in (g.get("items") or [])
                    if not it.get("seed") and not it.get("dy") and not it.get("personal"))
        _dy_n2 = sum(1 for g in (pool or []) for it in (g.get("items") or []) if it.get("dy"))
        _lib = total - _mine - _live - _dy_n2
        # 只列真正有数的来源：没点名就不显示「你点名 0」这类空标签（11-25 用户反馈：看着乱）
        _stat_parts = []
        if _mine:
            _stat_parts.append(f'<span class="rs mine">你点名 {_mine}</span>')
        if _live:
            _stat_parts.append(f'<span class="rs live">本轮真搜 {_live}</span>')
        if _dy_n2:
            _stat_parts.append(f'<span class="rs dy">抖音 {_dy_n2}</span>')
        if _lib:
            _stat_parts.append(f'<span class="rs lib">补位库 {_lib}</span>')
        stat = (f'<div class="res-stat">' + "".join(_stat_parts) + '</div>') if (total and _stat_parts) else ""
        return (f'<h4>{sec_no}、资源池：{len(pool)} 组关键词，{total} 条</h4>'
                + stat +
                '<p class="res-lead">按关键词分栏，<b>你点名的在最前、没碰过的排前面</b>；'
                '每栏只放标题真含该词的视频，出处标在每条后面。</p>'
                + anchor_line + starts_html + src_note + zone_bar
                + tree_html + flat_html +
                '<p class="res-note">看不进去就换一栏，别因为「已经点开了」就硬看完。</p>')

    def _hot_html(self, hot, sec_no="七"):
        """当下热点：破茧优先，常看作对照。

        热点不是无脑全站榜，也不只是「和你相关」——它分三档：
        ① 帮你破茧（落在你想走的新方向上）排最前，绿色突出；
        ② 你常看的（加深现有茧房）作对照；
        ③ 其余全站热点作时间锚点。每条相关热点带一句「为什么算这一类」。
        """
        if not hot:
            return ""
        break_l = [h for h in hot if h.get("kind") == "破茧"]
        seen_l = [h for h in hot if h.get("kind") == "常看"]
        other_l = [h for h in hot if h.get("kind") not in ("破茧", "常看")]

        def _meta(h):
            bits = []
            if h.get("direction"):
                bits.append(h.get("direction"))
            if h.get("typename"):
                bits.append(h.get("typename"))
            if h.get("age_text"):
                bits.append(h.get("age_text"))
            if h.get("play_text"):
                bits.append(f'{h["play_text"]}播放')
            return " · ".join(x for x in bits if x)

        def _items(lst, cls=""):
            return "".join(
                f'<a class="hot-li {cls}" href="{_esc(h.get("url") or "#")}" target="_blank">'
                f'<span class="hot-rank">{h.get("rank", "")}</span>'
                f'<span class="hot-t">{_esc(_quote(h.get("title", "")))}</span>'
                + (f'<span class="hot-why">{_esc(h.get("why", ""))}</span>' if h.get("why") else "")
                + f'<span class="hot-m">{_meta(h)}</span></a>'
                for h in lst if h.get("title"))

        blocks = ""
        if break_l:
            blocks += ('<p class="res-lead" style="margin-bottom:6px">'
                       '<b>帮你破茧</b>——落在你想走的新方向上，先看这些：</p>'
                       f'<div class="hot">{_items(break_l, "hot-break")}</div>')
        if seen_l:
            blocks += ('<p class="res-lead" style="margin:10px 0 6px">你常看的（作对照）：</p>'
                       f'<div class="hot">{_items(seen_l, "hot-seen")}</div>')
        if other_l:
            blocks += ('<p class="res-lead" style="margin:10px 0 6px">全站今天在看（作对照）：</p>'
                       f'<div class="hot">{_items(other_l)}</div>')
        lead = ('热点不是无脑全站榜，分三档：先看「帮你破茧」的（往新方向走），'
                '再对照「你常看的」和全站。每条都标了发布时间：'
                '写「X 天前」的是这一轮筛出的近期新片，标「常青」的是这个方向'
                '几年攒下来的经典——不把老片冒充今天刚火。')
        return (f'<h4>{sec_no}、当下热点（破茧优先）</h4>'
                f'<p class="res-lead">{lead}</p>{blocks}')

    def _fresh_html(self, fresh):
        """近半年上新：把「时效」摆到用户眼前，而不是藏在老片背后。

        数据来自 search_resources 本轮搜索结果里筛出的近期高质量内容，
        每次跑都不同；一条都没筛到就整块不出现，不拿固定列表充数。
        """
        if not fresh:
            return ""
        ages = [int(f.get("age_days") or 9999) for f in fresh]
        newest = min(ages) if ages else 9999
        items = ""
        for f in fresh:
            meta = " · ".join(x for x in (
                f.get("typename") or "",
                f.get("direction") or "",
                (f.get("play_text") or "") + "播放" if f.get("play_text") else "",
            ) if x)
            items += (
                f'<a class="fresh-li" href="{_esc(f.get("url") or "#")}" '
                f'target="_blank" rel="noopener">'
                f'<span class="fresh-age">{_esc(f.get("age_text") or "")}</span>'
                f'<span class="fresh-t">{_esc(_quote(f.get("title") or ""))}</span>'
                f'<span class="fresh-m">{_esc(meta)}</span></a>'
            )
        lead = (f'<b>{len(fresh)}</b> 条近半年新片 · 最新 <b>{newest} 天前</b> · '
                '播放收藏都过关（区别于资源池按「愿意存下来」挑）')
        return ('<div class="fresh-box">'
                f'<div class="fresh-h">{icon("spark", 15)}近半年上新</div>'
                f'<p class="fresh-lead">{lead}</p>'
                f'<div class="fresh-list">{items}</div>'
                '</div>')

    # 2026-11-15：移除旧版跨领域路线整节。它用的是 creator_hunt 的学科方向词，
    # 与下面按用户关键词分栏的资源池重复；报告现在只留资源池这一个内容出口。
    # 第五节破壁方案仍用同一批真抓数据排动作，数据链路不变。

    def _build_html(self, m, psych, resources, plan, method, check, identity, ev=None,
                    pool=None, hot=None, fresh=None, rid="", asks=None, dialog=None,
                    progress=None, question_hits=None, history=None):
        ev = ev or {}
        pool = pool or []
        hot = hot or []
        fresh = fresh or []
        # 清单类参数先在入口收口：后面 HTML / 海报 / 回应专章都不再各自处理
        plan = norm_plan(plan)
        method = norm_lines(method)
        if not isinstance(check, str):
            check = norm_lines(check if isinstance(check, (list, tuple)) else [check])
            check = "；".join(check)
        vals = health_values(m)
        avg = sum(vals) / len(vals) if vals else 0

        # 判定用「短板优先」：任一维度崩掉就不能叫均衡（避免均值掩盖单项塌陷）
        worst_i = min(range(len(vals)), key=lambda i: vals[i]) if vals else 0
        worst = vals[worst_i] if vals else 0
        # 得分 = 均值×0.7 + 最短板×0.3，避免单项崩掉时「74分却判失衡」的自相矛盾
        score = round((avg * 0.7 + worst * 0.3) * 100)
        # 判定同时看总分和短板：63 分、最短板 57% 这种「处处都差点」的情况，
        # 按均值会判成「均衡」——但深夜占 43%、收藏占 40% 的人看到「均衡」只会觉得报告在骗他
        if worst < 0.15 or score < 45:
            grade = "信息失衡"
        elif worst < 0.55 or score < 78:
            grade = "信息亚健康"
        else:
            grade = "信息均衡"
        is_good = grade == "信息均衡"

        cat_dist = m.get("category_dist", {})
        dist_str = " · ".join(f"{k} {v*100:.0f}%" for k, v in cat_dist.items())
        hist_n = m.get("history_count", m.get("total", 0))
        fav_n = m.get("fav_count", 0)
        # 措辞跟随平台：B站说「分区/UP 主」，抖音说「分类/创作者」
        _plats = " ".join(m.get("platforms") or [])
        cat_word = "分类" if "抖音" in _plats else "分区"
        author_word = "创作者" if "抖音" in _plats else "UP 主"
        src_bits = [f"观看 {hist_n} 条" + (f" + 收藏夹 {fav_n} 条" if fav_n else ""),
                    f"{len(cat_dist)} 个{cat_word}"]
        if m.get("author_count"):
            src_bits.append(f"{m['author_count']} 位{author_word}")
        if m.get("days_span"):
            span = f"{m['days_span']} 天"
            if m.get("date_first") and m.get("date_last"):
                span += f"（{m['date_first']} ~ {m['date_last']}）"
            src_bits.append(span)
        src_line = "数据来源：" + " · ".join(src_bits)

        # 时间口径 + 数据构成要写清楚，否则「选了 30 天，观看记录怎么只有 1 天」没法解释
        # 规范标记是 fav；favorite 保留兼容旧数据（否则来源行会印成「fav 42 条」）
        SRC_NAME = {"history": "观看历史", "like": "点赞", "fav": "收藏", "favorite": "收藏"}
        comp_items = []
        for d in (m.get("source_stats") or []):
            nm = SRC_NAME.get(d.get("source"), d.get("source") or "记录")
            seg = f"{nm} {d.get('n', 0)} 条"
            if d.get("days"):
                seg += f"，覆盖 {d['days']} 天（{d.get('first', '')} ~ {d.get('last', '')}）"
            comp_items.append(seg)

        cal_items = []
        if comp_items:
            cal_items.append("这次一共拿到这些记录——" + "；".join(comp_items) + "。")
        if "抖音" in _plats:
            cal_items.append("抖音只给最近 500 条观看历史，刷得勤一天就刷满，"
                             "所以记录看着「少」不代表你刷得少。")
            cal_items.append("抖音没给每条记录的具体时间，时间是按翻页顺序推算的，会有几分钟误差。")
        else:
            cal_items.append("时间用的是平台自己记的，没有推算。")

        cal_html = ('<div class="tech-note"><b>这份报告的数据</b><ul>'
                    + "".join(f"<li>{x}</li>" for x in cal_items) + "</ul></div>")

        rows = ""
        for i, label in enumerate(DIMS):
            v = vals[i]
            good = v > 0.5
            tag = ('<span class="worst">最短板</span>' if i == worst_i and worst < 0.35 else "")
            rows += (
                f'<tr><td class="dim-name">{label}{tag}'
                f'<div class="dim-talk">{_dim_talk(i, v)}</div></td>'
                f'<td class="bar-cell"><div class="bar{" warn" if not good else ""}">'
                f'<i style="width:{round(v*100)}%"></i></div></td>'
                f'<td class="num">{round(v*100)}%</td></tr>'
            )

        # 茧房地图要在章节编号前算好：它会拼进「你的茧长什么样」那一节，
        # 同时给资源池提供「茧外优先」的距离标注与破茧起点。
        bubble_prof = B.profile(ev)
        _pool_tree = _branches(ev, pool)
        zone_counts = {z: 0 for z in B.ZONE_ORDER}
        for _br in _pool_tree:
            for _t in (_br.get("tags") or []):
                z = _t.get("zone") or "unknown"
                zone_counts[z] = zone_counts.get(z, 0) + 1
        bubble = {
            "prof": bubble_prof, "counts": zone_counts,
            "starts": B.starts(_pool_tree),
            "tree_valid": any((_br.get("zone") or "unknown") != "unknown"
                              for _br in _pool_tree),
        }
        ev_html = (self._bubble_html(bubble_prof, zone_counts)
                   + self._evidence_html(ev, cat_word))
        cl_modal = self._cl_modal_html(ev)
        cocoon_html, psych_parts = self._cocoon_html(psych)
        fav_html = self._fav_html(ev)

        # 动作清单：模型可能给字符串数组，也可能给 [{"action":..,"why":..}]。
        # 不归一会渲染成 {'action': '…'} 这种源码样（11-19 真实出现过）。
        plan_items = "".join(
            f'<li><span class="step">{i+1}</span>'
            f'<div class="plan-t">{_esc(p["action"])}</div>'
            + (f'<div class="plan-why">{_esc(p["why"])}</div>' if p.get("why") else "")
            + "</li>"
            for i, p in enumerate(plan)
        )
        # 【回应专章】用户检测前在对话里提的问题/要求，逐条基于本次真实数据回答。
        # 有对话才出这一节；asks 为空时整块消失，不留空壳。先算出来再决定后续小节编号。
        asks_block, asks_used = self._asks_html(asks, dialog, ev, m, plan, resources,
                                                psych_parts, progress,
                                                question_hits=question_hits)

        # 小节编号：证据段（ev_html）有时出现，回应专章按需出现，后面几节动态顺延，
        # 避免出现「回应你的问题」时后面编号还停在原处、对不上的问题。
        ev_present = bool(ev_html)
        cocoon_no = "四" if ev_present else "三"
        if asks_block:
            asks_no = "五" if ev_present else "四"
            plan_no = "六" if ev_present else "五"
            pool_no = "七" if ev_present else "六"
            hot_no = "八" if ev_present else "七"
        else:
            asks_no = ""
            plan_no = "五" if ev_present else "四"
            pool_no = "六" if ev_present else "五"
            hot_no = "七" if ev_present else "六"
        # 「你的茧有多偏 + 为什么这轮反过来排」压成资源池导语一行
        _anchor_text = _anchor_sentence(ev)
        fresh_block = self._fresh_html(fresh)
        pool_block = self._pool_html(pool, pool_no, _anchor_text, _pool_tree, bubble)
        hot_block = self._hot_html(hot, hot_no)
        check_html = (f'<div class="check"><b>怎么知道这四条有没有用</b><p>{_esc(check)}</p></div>'
                      if check else "")
        method_html = ""
        if method:
            method_html = ('<div class="method"><div class="method-h">判断一条内容值不值得花时间</div>'
                           + "".join(f'<div class="method-i"><span>{i+1}</span>{_esc(x)}</div>'
                                     for i, x in enumerate(method))
                           + "</div>")

        meta = {"score": score, "grade": grade, "worst_dim": DIMS[worst_i],
                "worst_val": round(worst, 3), "avg": round(avg, 3),
                "cat_dist": cat_dist, "dist_str": dist_str, "src_line": src_line,
                # Word 版导出（app.py 的 _make_report_docx）靠这些补同样的段落
                "cal_items": cal_items, "source_stats": m.get("source_stats") or [],
                "psych_parts": psych_parts, "pool": pool, "fresh": fresh,
                "anchor_text": _anchor_text, "pool_tree": _pool_tree,
                "bubble": bubble_prof, "zone_counts": zone_counts,
                "starts": bubble["starts"],
                "evidence": _slim_evidence(ev)}

        style = TOKENS + """
        body{font-family:"PingFang SC","Microsoft YaHei",sans-serif;background:var(--bg);margin:0;padding:var(--page-pad) 16px}
        .sheet{max-width:680px;margin:0 auto;background:var(--card);border-radius:12px;padding:var(--sheet-pad);box-shadow:0 10px 30px rgba(0,0,0,.08)}
        h3{margin:0 0 6px;font-size:var(--fs-title)} .meta{font-size:12.5px;color:var(--muted);margin-bottom:20px}
        h4{font-size:var(--fs-h4);margin:26px 0 10px;border-left:3px solid var(--green);padding-left:8px}
        table{width:100%;border-collapse:collapse;font-size:var(--fs-body)}
        td{padding:7px 4px;border-bottom:1px solid var(--line)}
        td:first-child{white-space:nowrap;padding-right:12px}
        .bar-cell{width:58%} .bar{height:9px;border-radius:99px;background:var(--line);overflow:hidden}
        .bar>i{display:block;height:100%;border-radius:99px;background:var(--green)}
        .bar.warn>i{background:var(--amber)}
        .num{width:54px;text-align:right;font-weight:700;font-variant-numeric:tabular-nums}
        .dim-name{vertical-align:middle;line-height:1.4}
        .dim-talk{font-size:11px;color:var(--muted-2);font-weight:400;margin-top:2px;white-space:normal}
        .worst{display:inline-block;margin-left:6px;font-size:10px;color:var(--amber-ink);background:#fef3c7;border-radius:99em;padding:1px 7px;font-weight:400}
        .src{font-size:12px;color:#5f6773;margin-top:10px}
        .self-note{margin:10px 0 4px;padding:10px 12px;background:#f6f8fb;border:1px solid var(--line-soft);border-left:3px solid var(--teal);border-radius:8px}
        .self-note b{font-size:12px;color:var(--body-strong)}
        .self-note ul{margin:6px 0 0;padding-left:16px}
        .self-note li{font-size:12.5px;color:var(--muted);line-height:1.7}
        .qa{margin:12px 0;display:flex;gap:10px;align-items:flex-start}
        .qa-n{flex:none;width:22px;height:22px;border-radius:50%;background:var(--teal-ink);color:#fff;font-size:12px;font-weight:700;display:flex;align-items:center;justify-content:center;margin-top:2px}
        .qa-body{flex:1;min-width:0}
        .qa-q{font-size:13.5px;font-weight:700;color:var(--ink);line-height:1.5;margin-bottom:6px}
        .qa-a{font-size:13px;color:var(--body);line-height:1.75;padding:9px 12px;background:#f6f8fb;border-left:3px solid var(--teal);border-radius:0 8px 8px 0}
        .qa-a b{color:var(--amber-ink)}
        .qa-from{margin-top:5px;font-size:11px;color:var(--faint)}
        .tech-note{margin:14px 0 4px;padding:8px 12px;background:var(--surface);border:1px solid var(--line-soft);border-radius:8px}
        .tech-note b{font-size:11px;color:var(--faint);font-weight:600}
        .tech-note ul{margin:5px 0 0;padding-left:16px}
        .tech-note li{font-size:11px;color:#64748b;line-height:1.6}
        .insight{background:var(--ink);color:var(--on-dark);border-radius:10px;padding:14px 16px;font-size:14.5px;line-height:1.85}
        /* 资源池导语：认出你看了什么，并说明「熟词门牌 / 陌生内容」 */
        .res-anchor{font-size:12px;color:var(--teal-ink);line-height:1.7;margin:9px 0 0;font-weight:600}
        /* 关键词分类分支：8 大类树干 → 关键词标签 → 方向/博主 */
        .br-lead{font-size:12.5px;color:var(--muted);line-height:1.8;margin:14px 0 10px}
        .br-tree{margin:0 0 18px;border-left:2px solid #dceae5;padding-left:0}
        .br-g{position:relative;margin:0 0 8px 14px;border:1px solid var(--line-soft);border-radius:10px;background:var(--surface-2);overflow:hidden}
        .br-g::before{content:"";position:absolute;left:-15px;top:21px;width:13px;height:1px;background:#c9ded7}
        .br-g-h{list-style:none;display:flex;align-items:center;gap:8px;padding:10px 12px;cursor:pointer;font-size:13.5px;color:var(--ink)}
        .br-g-h::-webkit-details-marker{display:none}
        .br-dot{flex:none;width:8px;height:8px;border-radius:50%;background:var(--teal)}
        .br-dot.off{background:#cbd5e1}
        .br-g-m{margin-left:auto;font-size:11.5px;color:var(--faint);font-weight:400}
        .br-caret{font-size:14px;color:var(--faint);transition:transform .2s}
        details[open] .br-caret{transform:rotate(180deg)}
        .br-g-b{padding:0 12px 12px;border-top:1px solid var(--line-soft)}
        .br-tags{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 12px}
        .br-tag{font-size:11.5px;padding:3px 9px;border-radius:99em;border:1px solid var(--line);color:var(--muted);background:var(--card)}
        .br-tag.hit{border-color:#a7d8cc;background:#eaf7f3;color:#0f766e;font-weight:700}
        .br-tag.hit i{font-style:normal;opacity:.65;margin-left:3px;font-size:10.5px}
        /* 同类里这一轮也搜到内容的词：实线但比熟词浅，与「还没碰过」的虚线词分开 */
        .br-tag.kw{border-color:#d7e6e2;background:#f6fbf9;color:#0f766e;font-weight:600}
        .br-tag.new{border-style:dashed;text-decoration:none;cursor:pointer;transition:background .15s,border-color .15s}
        .br-tag.new:hover{background:#eaf7f3;border-color:#a7d8cc;color:#0f766e}
        .br-tag.new i{font-style:normal;opacity:.7;margin-left:4px;font-size:10.5px;color:var(--teal-ink)}
        .br-node{position:relative;margin:0 0 9px;padding-left:14px;border-left:2px solid #d9e9e4}
        /* 关键词节点就是资源池里的一张 card：给它个面，3D 倾斜才看得出来。
           类名由页尾动效脚本统一挂 .fx，没挂上（减少动态效果）也不影响版面。 */
        .br-node.fx{background:var(--card);border:1px solid var(--line-soft);
          border-left:2px solid #7fd1c2;border-radius:9px;
          padding:8px 10px 8px 12px;margin-bottom:10px}
        .br-node.fx::before{left:-3px;top:17px}
        .br-node::before{content:"";position:absolute;left:-2px;top:11px;width:10px;height:1px;background:#c9ded7}
        .br-h{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap;font-size:12.5px;color:var(--ink)}
        .br-h b{font-size:13px}
        .br-arrow{font-size:11.5px;color:var(--teal-ink)}
        .br-rows{margin-top:5px}
        .br-rows .pool-li{padding:5px 0}
        /* 空枝样式已废弃：树枝只画真有内容的关键词节点。
           抖音站内入口保留，与 B 站用的是同一批关键词。 */
        .src-doors{display:inline-flex;flex-wrap:wrap;gap:6px;margin-top:6px}
        .src-door{font-size:11px;color:var(--teal-ink);text-decoration:none;border:1px dashed var(--line);
                  padding:2px 8px;border-radius:99em;background:var(--card)}
        .src-door:hover{border-color:#a7d8cc;background:#eaf7f3}
        .res-flat-h{font-size:13px;color:var(--ink);margin:18px 0 8px}
        .tag{display:inline-block;background:#e8f5f0;color:#0f766e;font-size:11.5px;padding:1px 8px;border-radius:99em;margin-right:6px}
        ul.plan{list-style:none;padding:0;margin:0}
        ul.plan li{padding:9px 0 9px 26px;border-bottom:1px solid #f1f5f9;font-size:14.5px;line-height:1.65;position:relative}
        ul.plan li .step{position:absolute;left:0;top:11px;width:17px;height:17px;border-radius:50%;background:#e6f4ef;color:var(--teal-ink);font-size:11px;font-weight:700;text-align:center;line-height:17px}
        /* 「做什么」是主句，「为什么」是同一条的依据：主句彩色不动，依据降一级灰。
           两句都不加粗、不加引号，避免一条动作被排成三行大字。 */
        ul.plan li .plan-t{font-size:14.5px;line-height:1.65;color:var(--ink)}
        ul.plan li .plan-why{margin-top:3px;font-size:12.5px;line-height:1.55;color:var(--muted-2)}
        .foot{margin-top:22px;padding-top:12px;border-top:1px solid var(--line);font-size:11.5px;color:#5f6773}
        .radar{display:flex;justify-content:center;margin:8px 0}
        /* 你的茧长什么样：主题簇 + 时段 */
        .cl-lead{font-size:14px;color:var(--body);margin:2px 0 14px;line-height:1.7}
        .cl-lead b{color:var(--amber-ink);font-size:17px;font-variant-numeric:tabular-nums;padding:0 2px}
        .cl-card{border:1px solid var(--line-soft);border-radius:11px;padding:13px 15px 12px;margin-bottom:10px;background:var(--surface-2)}
        .cl-h{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}
        .cl-no{flex:none;width:18px;height:18px;border-radius:50%;background:var(--teal-ink);color:#fff;font-size:11px;font-weight:700;text-align:center;line-height:18px}
        .cl-name{font-size:15.5px;color:var(--ink)}
        .cl-n{font-size:12.5px;color:var(--teal-ink);font-weight:700;font-variant-numeric:tabular-nums}
        .cl-d{font-size:11.5px;color:#64748b}
        .cl-t{list-style:none;margin:8px 0 0;padding:0}
        .cl-t li{font-size:13px;color:var(--body);line-height:1.75;padding:2px 0 2px 11px;position:relative}
        .cl-t li::before{content:"";position:absolute;left:0;top:12px;width:4px;height:4px;border-radius:50%;background:#cbd5e1}
        .cl-a{margin-top:7px;font-size:12px;color:var(--amber-ink);background:#fffbeb;border-radius:6px;padding:5px 9px;display:inline-block}
        .cl-a b{color:#92400e}
        .cl-note{font-size:13px;color:var(--muted);line-height:1.75;margin:10px 0 0}
        .cl-close{margin-top:14px;padding:12px 14px;background:var(--ink);border-radius:10px;color:var(--on-dark);font-size:14px;line-height:1.85}
        .cl-close b{color:var(--mint);font-variant-numeric:tabular-nums}
        .slot-box{border:1px dashed var(--line-soft);border-radius:10px;padding:11px 14px 8px;margin-top:14px;background:#fbfcfe}
        .slot-h{font-size:12px;color:var(--muted-2);margin-bottom:6px}
        .sl-row{display:flex;align-items:baseline;gap:10px;font-size:13px;color:var(--body);padding:3px 0;font-variant-numeric:tabular-nums}
        .sl-name{min-width:92px;color:var(--ink)}
        .sl-n{min-width:52px;font-weight:700;color:var(--teal-ink)}
        .sl-c{color:var(--muted-2)}
        /* 簇卡详情页：卡上 3 条认方向，点开看全部（纯 CSS :target，不依赖脚本） */
        a.cl-card{display:block;text-decoration:none;color:inherit}
        .cl-card.cl-open{cursor:pointer;transition:border-color .18s,box-shadow .18s}
        .cl-card.cl-open:hover{border-color:var(--teal);box-shadow:0 6px 18px rgba(15,143,126,.10)}
        .cl-more{margin-top:9px;font-size:11.5px;color:var(--teal-ink);font-weight:600;letter-spacing:.3px}
        .cl-modal{display:none;position:fixed;inset:0;z-index:60;
          align-items:center;justify-content:center;padding:18px}
        .cl-modal:target{display:flex}
        .cl-mask{position:absolute;inset:0;background:rgba(15,23,42,.46);text-decoration:none}
        .cl-panel{position:relative;background:var(--card);border-radius:14px;max-width:560px;width:100%;
          max-height:82vh;display:flex;flex-direction:column;overflow:hidden;
          box-shadow:0 24px 60px rgba(15,23,42,.35);animation:cl-in .22s ease}
        @keyframes cl-in{from{transform:translateY(14px) scale(.98);opacity:0}to{transform:none;opacity:1}}
        .cl-mh{display:flex;align-items:flex-start;justify-content:space-between;gap:10px;
          padding:15px 18px 12px;border-bottom:1px solid var(--line-soft)}
        .cl-mh-l{min-width:0}
        .cl-mname{font-size:16.5px;color:var(--ink);display:flex;align-items:center;gap:8px}
        .cl-mname b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        .cl-mstats{font-size:12px;color:var(--muted-2);margin-top:5px;font-variant-numeric:tabular-nums}
        .cl-x{flex:none;width:28px;height:28px;border-radius:50%;background:#f1f5f9;
          color:#475569;font-size:13px;cursor:pointer;text-decoration:none;
          display:flex;align-items:center;justify-content:center}
        .cl-x:hover{background:var(--on-dark)}
        .cl-mlist{list-style:none;margin:0;padding:6px 10px 14px;overflow-y:auto;-webkit-overflow-scrolling:touch}
        .cl-mlist li{padding:8px 8px;border-bottom:1px dashed #f1f5f9}
        .cl-mlist li:last-child{border-bottom:none}
        .cl-mt{font-size:13.5px;color:var(--ink);line-height:1.55;word-break:break-all}
        .cl-mm{font-size:11.5px;color:var(--faint);margin-top:3px;font-variant-numeric:tabular-nums}
        /* 开头那一句：整份报告只有这一句必须让人停下来 */
        .cocoon-line{margin:2px 0 18px;padding:15px 18px;border-radius:12px;
          background:linear-gradient(135deg,var(--ink),var(--ink-2));color:var(--on-dark)}
        .cl-cap{font-size:11px;letter-spacing:.6px;color:var(--faint-dark);margin-bottom:6px}
        .cl-big{font-size:16.5px;line-height:1.6;color:#f1f5f9;font-weight:600}
        .cl-big b{color:var(--mint);font-variant-numeric:tabular-nums}
        .cl-sub{margin-top:7px;font-size:12px;color:var(--faint-dark);line-height:1.7}
        /* 旧内容层样式（cat_samples 仍在 Word 与前端里用） */
        .ev-lead{font-size:13px;color:var(--muted);margin:2px 0 10px}
        .ev-row{display:flex;align-items:baseline;gap:8px;padding:7px 0;border-bottom:1px dashed var(--line-soft);font-size:13.5px}
        .ev-cat{font-weight:700;color:var(--ink);min-width:52px}
        .ev-pct{font-variant-numeric:tabular-nums;color:var(--teal-ink);font-weight:700;min-width:42px}
        .ev-t{color:var(--muted);line-height:1.45}
        .ev-list{margin:12px 0 4px;padding-left:18px}
        .ev-list li{font-size:13.5px;color:var(--body);line-height:1.9}
        .ev-kw-label{font-size:12px;color:var(--muted-2);margin:14px 0 6px}
        .chips{display:flex;flex-wrap:wrap;gap:6px}
        .chip{font-size:12px;color:var(--teal-ink);background:#e8f5f0;border-radius:99em;padding:3px 10px}
        /* 茧型卡 */
        .cocoon{background:var(--ink);border-radius:12px;padding:18px 20px 6px;color:var(--on-dark)}
        .cocoon-type{font-size:13px;color:var(--faint-dark);margin-bottom:4px}
        .cocoon-type b{display:inline-block;font-size:21px;color:var(--mint);letter-spacing:.5px;margin-left:2px}
        .diag-row{padding:12px 0;border-top:1px solid var(--ink-2)}
        .diag-k{font-size:11.5px;color:var(--faint-dark);margin-bottom:4px}
        .diag-v{font-size:14.5px;line-height:1.85;color:var(--on-dark)}
        /* 检查点与方法 */
        .check{margin-top:14px;padding:12px 14px;background:#fffbeb;border:1px solid #fde68a;border-radius:10px}
        .check b{font-size:12px;color:#92400e}
        .check p{margin:4px 0 0;font-size:14px;color:#78350f;line-height:1.7}
        .method{margin-top:14px;padding:14px 16px;background:#f6f9f7;border:1px solid var(--line-soft);border-radius:10px}
        .method-h{font-size:12.5px;color:var(--teal-ink);font-weight:700;margin-bottom:8px}
        .method-i{display:flex;gap:8px;font-size:14px;color:var(--body-strong);line-height:1.75;padding:4px 0}
        .method-i span{flex:none;width:16px;height:16px;border-radius:50%;background:var(--teal-ink);color:#fff;font-size:10.5px;text-align:center;line-height:16px;margin-top:5px}
        .favbox{margin-top:14px;padding:16px 18px;background:#fdfaf4;border:1px solid #ecdfc9;border-radius:10px}
        .fav-h{font-size:12.5px;color:#996a12;font-weight:700;margin-bottom:8px}
        .fav-lead{font-size:13px;color:var(--body);line-height:1.75;margin:0 0 8px}
        .fav-li{display:flex;gap:6px;font-size:13px;color:var(--body-strong);line-height:1.7;padding:3px 0}
        .fav-li i{flex:none;color:#b0894a;font-style:normal}
        .fav-a{color:#0f6e56;text-decoration:none;border-bottom:1px dashed #a7d8c8}
        /* ── 茧房地图：8 大类命中分布 / 破茧起点 / 距离徽标 ──
           2026-11-15。橙＝空白新入口，蓝＝同类新词，灰＝同温层。
           颜色只标「离茧多远」，不标内容好坏；报告是浅色打印稿，
           所有前景色都按浅底写，避免深色主题下看不清。 */
        .bm{margin:14px 0 18px;padding:14px 16px;border:1px solid var(--line-soft);
            border-left:3px solid var(--teal);border-radius:0 10px 10px 0;background:var(--surface-2)}
        .bm-cap{font-size:12px;font-weight:700;color:var(--teal-ink);letter-spacing:.04em;margin-bottom:10px}
        .bm-nums{display:flex;gap:22px;flex-wrap:wrap;margin-bottom:12px}
        .bm-num{display:flex;flex-direction:column;gap:2px}
        .bm-num b{font-size:19px;color:var(--ink);font-variant-numeric:tabular-nums;line-height:1.1}
        .bm-num span{font-size:10.5px;color:var(--muted)}
        .bm-row{display:flex;align-items:center;gap:9px;margin:5px 0;font-size:11.5px}
        .bm-name{flex:none;width:68px;color:var(--body-strong)}
        .bm-track{flex:1;height:8px;border-radius:99px;background:var(--line);overflow:hidden}
        .bm-track>i{display:block;height:100%;border-radius:99px;background:#0f766e}
        .bm-track>i.zero{background:transparent}
        .bm-n{flex:none;width:82px;text-align:right;color:var(--muted);font-variant-numeric:tabular-nums}
        .bm-blank{flex:none;width:82px;text-align:right;color:#b45309;font-weight:600}
        .bm-line{font-size:12.5px;color:var(--ink);line-height:1.8;margin:10px 0 0}
        .bm-line b,.bm-tail b{color:var(--teal-ink)}
        .bm-tail{font-size:11.5px;color:var(--muted);line-height:1.7;margin:6px 0 0}
        .bm-foot{font-size:10.5px;color:var(--faint);line-height:1.65;margin:9px 0 0;
                 padding-top:8px;border-top:1px dashed var(--line-soft)}
        .starts{margin:14px 0 16px}
        .starts-h{font-size:13px;font-weight:700;color:var(--ink);margin-bottom:9px}
        .starts-h span{font-weight:400;font-size:11px;color:var(--muted);margin-left:8px}
        .start-card{display:block;position:relative;text-decoration:none;margin:0 0 8px;
                    padding:11px 13px 11px 38px;border:1px solid var(--line-soft);
                    border-radius:9px;background:var(--card);color:var(--body-strong)}
        .start-card:hover{border-color:#0f766e}
        .start-card.z-outside{border-left:3px solid #ea580c;background:#fff8f3}
        .start-card.z-edge{border-left:3px solid #2563eb;background:#f5f8ff}
        .start-card.z-inside{border-left:3px solid #94a3b8}
        .start-no{position:absolute;left:12px;top:11px;width:18px;height:18px;line-height:18px;
                  text-align:center;border-radius:50%;background:#0f766e;color:#fff;font-size:10px;font-weight:700}
        .start-h{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}
        .start-h b{font-size:14px;color:var(--ink)}
        .start-h i{font-size:11px;color:var(--muted);font-style:normal}
        .start-why{display:block;font-size:11.5px;line-height:1.7;color:var(--muted);margin-top:5px}
        .start-v{display:block;font-size:12px;color:#0f766e;margin-top:5px;line-height:1.5}
        .z-badge{font-style:normal;font-size:9.5px;line-height:1.6;padding:1px 7px;
                 border-radius:99em;white-space:nowrap}
        .z-badge.z-outside{background:#ffedd5;color:#9a3412;border:1px solid #fed7aa}
        .z-badge.z-edge{background:#dbeafe;color:#1d4ed8;border:1px solid #bfdbfe}
        .z-badge.z-inside{background:#f1f5f9;color:#526071;border:1px solid #e2e8f0}
        .z-badge.z-unknown{background:#f1f5f9;color:#526071;border:1px solid #e2e8f0}
        .br-tag.z-outside{background:#ffedd5;color:#9a3412;border-color:#fed7aa}
        .br-tag.z-edge{background:#dbeafe;color:#1d4ed8;border-color:#bfdbfe}
        .br-tag.z-inside{background:#f1f5f9;color:#526071;border-color:#e2e8f0}
        .br-why{font-size:10.5px;color:var(--muted);line-height:1.65;margin:2px 0 6px}
        .br-cold{color:#b45309;font-weight:600}
        .br-warm{color:var(--muted)}
        .zone-filter{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin:0 0 11px}
        .zone-filter span{font-size:11px;color:var(--muted);margin-right:2px}
        .zone-filter button{font:inherit;font-size:11px;padding:3px 11px;cursor:pointer;
            border:1px solid var(--line-soft);background:var(--card);color:var(--muted);
            border-radius:99em}
        .zone-filter button:hover{border-color:#0f766e;color:#0f766e}
        .zone-filter button.on{background:#0f766e;border-color:#0f766e;color:#fff}
        /* 资源池：导语、来源标注与条目卡片 */
        .res-lead{font-size:12.5px;color:var(--muted);margin:0 0 14px;line-height:1.75}
        /* 来源标注：「分析哪些记录」和「推荐哪些资源」不是同一个平台，必须写清楚 */
        .res-src{margin:0 0 12px;padding:9px 12px;border-left:3px solid var(--teal);
                 background:var(--surface-2);border-radius:0 8px 8px 0;
                 font-size:12px;color:var(--body-strong);line-height:1.75}
        .res-src b{color:var(--ink)}
        .res-src-b{font-size:10.5px;font-weight:700;color:var(--teal-ink);letter-spacing:.06em;margin-right:8px}
        .res-src-sub{display:block;margin-top:4px;font-size:11px;color:var(--muted);line-height:1.7}
        .res-src-slim{margin:-4px 0 12px;font-size:11px;color:var(--muted);line-height:1.7}
        .res-card{border:1px solid var(--line-soft);border-radius:10px;padding:13px 15px;background:var(--surface-2)}
        .res-h{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}
        .res-tag{font-size:11px;color:var(--teal-ink);background:#e8f5f0;border-radius:99em;padding:2px 9px}
        .res-who{font-size:15.5px;color:var(--ink)}
        .res-fans{font-size:11px;color:var(--teal-ink);background:#e8f5f0;border-radius:99em;padding:1px 8px}
        .res-space{font-size:11.5px;color:var(--teal-ink);text-decoration:none;border-bottom:1px dashed #9fd6c7}
        .res-plat{font-size:11px;color:var(--faint)}
        .res-why{font-size:12.5px;color:var(--muted);line-height:1.7;margin:8px 0 0}
        .res-v{display:block;text-decoration:none;background:var(--card);border:1px solid var(--line-soft);border-radius:8px;padding:9px 11px;margin-top:9px}
        .res-v:hover{border-color:var(--teal)}
        .res-vt{display:block;font-size:13.5px;color:var(--ink);line-height:1.5;padding-right:44px}
        .res-meta{display:block;font-size:11.5px;color:var(--teal-ink);margin-top:4px;font-variant-numeric:tabular-nums}
        .res-open{float:right;font-size:11px;color:var(--faint)}
        .res-note{font-size:11.5px;color:var(--muted-2);margin-top:12px;padding-top:10px;border-top:1px dashed var(--line-soft);line-height:1.75}
        .res-alt{font-size:12px;color:var(--muted);line-height:1.95;margin:14px 0 0}
        .res-alt-a{color:var(--teal-ink);text-decoration:none;border-bottom:1px dashed #9fd6c7}
        /* 资源池：按词分栏的紧凑列表，一眼扫得完 */
        .pool-g{margin-bottom:15px}
        /* ── 卡片动效：3D 倾斜透视 + 松手 spring 回正 ──
           2026-11-15：按用户反馈撤掉「跟手反光 / 斜向白刃」那一层，
           卡片上不再有任何亮斑或光带；倾斜、按下浮起与投影、松手回弹全部保留。
           样式与脚本都在本文件内联，单文件报告离线照常生效。 */
        .fx{position:relative;transform:perspective(750px) rotateX(var(--rx,0deg)) rotateY(var(--ry,0deg)) scale(var(--sc,1));
            will-change:transform;touch-action:pan-y}
        .fx.on{--sc:1.014;z-index:1;
            box-shadow:0 12px 28px rgba(13,148,136,.16),0 2px 6px rgba(15,23,42,.09)}
        .pool-h{font-size:12.5px;font-weight:700;color:var(--ink);border-left:3px solid var(--teal);
          padding-left:7px;margin-bottom:5px;line-height:1.4}
        .pool-h span{font-weight:400;color:var(--faint);font-size:10.5px;margin-left:7px}
        .pool-li{display:flex;align-items:baseline;gap:9px;padding:5px 0 5px 10px;
          border-bottom:1px dashed #f1f5f9;font-size:12.5px}
        .pool-who{color:var(--ink);font-weight:600;text-decoration:none;flex:none;min-width:96px;max-width:130px;
          overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        .pool-who:hover{color:var(--teal-ink)}
        .pool-m{color:var(--teal-ink);font-size:10.5px;flex:none;font-variant-numeric:tabular-nums}
        /* 资源反馈：两个小按钮，不抢标题视觉；离线打开报告时自动隐藏 */
        .fb{display:inline-flex;gap:3px;flex:none;margin-left:auto}
        .fb button{font:inherit;font-size:10px;line-height:1;color:var(--muted,#7a8699);
          background:#fff;border:1px solid var(--line,#e5e7eb);border-radius:9px;
          padding:3px 6px;cursor:pointer}
        .fb button:hover{border-color:var(--teal);color:var(--teal-ink)}
        .fb button.on{background:var(--teal,#0d9488);border-color:var(--teal);color:#fff}
        .pool-li.fb-down{opacity:.5}
        .seed-tag{font-size:9.5px;line-height:1.5;padding:0 5px;border-radius:4px;
                  background:#fff3e0;color:#a16207;border:1px solid #fcd9a4;flex:none;letter-spacing:.02em}
        .src-tag{font-size:9.5px;line-height:1.5;padding:0 5px;border-radius:4px;
                 flex:none;margin-left:6px;white-space:nowrap;letter-spacing:.02em;cursor:help}
        /* 三种来源徽标：B站·本轮 / B站·补位库 / 抖音·站内搜索 */
        .res-stat{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 8px}
        .res-stat .rs{font-size:10.5px;padding:2px 8px;border-radius:99px;border:1px solid var(--line)}
        .rs.mine{background:#0d9488;color:#fff;border-color:#0d9488;font-weight:700}
        .rs.live{background:#e6f4ef;color:#0f766e;border-color:#c7e7dd}
        .rs.dy{background:#eef0ff;color:#4f46e5;border-color:#d5d8ff}
        .rs.lib{background:#fff3e0;color:#a16207;border-color:#fcd9a4}
        .src-tag.mine{background:#0d9488;color:#fff;border:1px solid #0d9488;font-weight:700}
        .src-tag.live{background:#e6f4ef;color:#0f766e;border:1px solid #c7e7dd}
        .src-tag.lib{background:#fff3e0;color:#a16207;border:1px solid #fcd9a4}
        .src-tag.dy{background:#eef0ff;color:#4f46e5;border:1px solid #d5d8ff}
        /* 2026-11-15：抖音条目已按关键词挂进树枝，独立「抖音·关键词搜索」大锅
           连同 .dy-h / .dy-pool 版面一起废弃，不再把不同词的结果混在一起。 */
        .pool-t{color:var(--muted);text-decoration:none;font-size:12px;overflow:hidden;
          text-overflow:ellipsis;white-space:nowrap}
        .pool-t:hover{color:var(--teal-ink)}
        /* 当下热点：全站热门榜，横排标签，一眼扫完 */
        .hot{display:flex;flex-direction:column;gap:6px}
        .hot-li{display:flex;align-items:baseline;gap:9px;padding:7px 10px;text-decoration:none;
          border:1px solid #f1f5f9;border-radius:8px;background:var(--surface);transition:background .15s}
        .hot-li:hover{background:#ecfdf5}
        .hot-rank{flex:none;min-width:20px;text-align:center;font-weight:800;font-size:13px;
          color:var(--teal-ink);font-variant-numeric:tabular-nums}
        .hot-t{color:var(--ink);font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        .hot-m{flex:none;color:var(--faint);font-size:10.5px;font-variant-numeric:tabular-nums}
        .hot-rel{border-color:#0f8f7e55;background:#ecfdf5}
        .hot-rel .hot-t{color:#065f46;font-weight:600}
        .hot-break{border-color:#0f8f7e55;background:#ecfdf5}
        .hot-break .hot-t{color:#065f46;font-weight:600}
        .hot-seen{background:var(--surface)}
        .hot-why{flex:none;color:var(--teal-ink);font-size:10.5px;max-width:150px;
          overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        /* ── P0：Hero 头部 / 线性图标 / 报告头操作 ── */
        .ico{vertical-align:-2px;flex:none;display:inline-block}
        .hero{background:linear-gradient(135deg,var(--ink),var(--ink-2));color:var(--on-dark-2);
          border-radius:var(--r-lg);padding:22px 24px;margin-bottom:18px}
        .hero-kicker{font-size:11px;letter-spacing:1px;color:var(--mint);margin-bottom:8px}
        .hero-main{display:flex;gap:18px;align-items:flex-start;justify-content:space-between}
        .hero-l{flex:1;min-width:0}
        .hero h1{font-size:25px;margin:0 0 8px;line-height:1.3;font-weight:700}
        .hero h1 b{color:var(--mint)}
        .hero-fact{font-size:13.5px;line-height:1.8;color:var(--on-dark)}
        .hero-badges{margin-top:12px;display:flex;flex-wrap:wrap;gap:7px;font-size:11.5px;color:var(--on-dark)}
        .hero-badge{display:inline-flex;align-items:center;gap:5px;border:1px solid rgba(110,231,183,.35);
          border-radius:99em;padding:3px 10px}
        .hero-r{flex:none;text-align:center}
        .hero-score{font-size:44px;font-weight:800;color:var(--mint);line-height:1;font-variant-numeric:tabular-nums}
        .hero-score small{font-size:12px;font-weight:400;color:var(--on-dark)}
        .poster-btn{display:inline-flex;align-items:center;gap:5px;margin-top:12px;background:var(--mint);
          color:var(--ink);text-decoration:none;font-size:12px;font-weight:700;border-radius:99em;padding:6px 12px}
        .poster-btn:hover{background:#fff}
        .core-tag{display:inline-flex;align-items:center;gap:3px;font-size:10px;color:#6d28d9;
          border:1px solid #6d28d955;border-radius:99em;padding:1px 7px;margin-left:4px;vertical-align:middle}
        /* ── P1：四张数据驱动图的图组 ── */
        .viz-title{font-size:var(--fs-h4);margin:24px 0 4px;border-left:3px solid var(--teal);
          padding-left:8px;font-weight:700;color:var(--ink)}
        .viz-note{font-size:11.5px;color:var(--muted-2);line-height:1.7;margin:0 0 12px}
        .viz-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:10px 0 4px}
        .viz-card{border:1px solid var(--line);border-radius:var(--r);background:var(--surface-2);
          padding:11px 12px;break-inside:avoid;page-break-inside:avoid}
        .viz-h{display:flex;align-items:center;gap:6px;font-size:12.5px;font-weight:700;color:var(--ink)}
        .viz-h .ico{color:var(--teal-ink)}
        .viz-svg{margin:6px 0 4px}
        .viz-cap{font-size:11.5px;line-height:1.7;color:var(--body);overflow-wrap:anywhere}
        .viz-src{font-size:10px;color:var(--faint);margin-top:6px;border-top:1px dashed var(--line);padding-top:5px}
        /* ── 时效性：近半年上新块 ── */
        .res-age{font-size:10px;border-radius:99em;padding:1px 7px;font-weight:600}
        .res-age.new{background:#e8f5f0;color:var(--teal-ink)}
        .res-age.old{background:var(--surface);color:var(--faint);border:1px solid var(--line)}
        .res-time{margin-top:6px;font-size:12px;color:var(--muted-2);background:var(--surface);
          border-radius:8px;padding:8px 11px;line-height:1.7}
        .fresh-box{margin:18px 0 4px;padding:14px 16px;border:1px solid var(--line);
          border-left:3px solid var(--teal);border-radius:var(--r);background:var(--surface-2)}
        .fresh-h{display:flex;align-items:center;gap:6px;font-size:13.5px;font-weight:700;color:var(--ink)}
        .fresh-h .ico{color:var(--teal-ink)}
        .fresh-lead{font-size:12.5px;color:var(--muted);line-height:1.75;margin:7px 0 10px}
        .fresh-list{display:flex;flex-direction:column;gap:5px}
        .fresh-li{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 9px;padding:7px 10px;
          text-decoration:none;border:1px solid var(--line-soft);border-radius:8px;background:var(--card)}
        .fresh-li:hover{border-color:var(--teal);background:#ecfdf5}
        .fresh-age{flex:none;min-width:62px;font-size:11px;font-weight:700;color:var(--teal-ink);
          font-variant-numeric:tabular-nums}
        .fresh-t{flex:1;min-width:0;color:var(--ink);font-size:12.5px;overflow-wrap:anywhere}
        .fresh-m{flex:1 1 100%;color:var(--faint);font-size:10.5px;overflow-wrap:anywhere}
        .fresh-note{font-size:11px;color:var(--faint);line-height:1.7;margin:10px 0 0;
          border-top:1px dashed var(--line);padding-top:8px}
        /* ── P0：窄栏响应式。右栏可自由拖窄，报告必须跟着单列，不能横向溢出 ── */
        .sheet,.res-card,.cl-card,.favbox,.viz-card,.hero{overflow-wrap:anywhere}
        @media (max-width:620px){
          body{padding:0;background:var(--card)}
          .sheet{max-width:none;border-radius:0;box-shadow:none;padding:18px 14px}
          .hero{padding:16px 14px}
          .hero-main{flex-direction:column;gap:10px}
          .hero h1{font-size:20px}
          .hero-r{text-align:left;display:flex;align-items:center;gap:12px;flex-wrap:wrap}
          .hero-score{font-size:32px}
          .poster-btn{margin-top:0}
          table{font-size:12.5px;table-layout:fixed}
          td:first-child{white-space:normal;width:38%;padding-right:6px}
          .bar-cell{width:auto} .num{width:40px}
          .viz-grid{grid-template-columns:1fr}
          .cl-card,.res-card,.favbox,.pool-li,.hot-li,.sl-row,.ev-row,.res-h{flex-wrap:wrap}
          .pool-who,.pool-t,.hot-t,.hot-why,.res-vt{max-width:100%;white-space:normal}
          .res-open{float:none}
          .fresh-li{flex-wrap:wrap}
          .fresh-t,.fresh-m{max-width:100%;white-space:normal}
          .cl-panel{max-height:92vh}
        }
        @media (max-width:380px){
          .hero h1{font-size:18px} .viz-card{padding:9px} table{font-size:11.5px}
        }
        /* ── P0：打印 / 存 PDF。A4 分页，章节与图不被腰斩，交互层全部隐藏 ── */
        @page{size:A4;margin:14mm 12mm}
        @media print{
          html,body{background:#fff!important}
          body{padding:0!important;margin:0!important;font-size:11.5pt}
          .sheet{max-width:none!important;margin:0!important;padding:0!important;
            box-shadow:none!important;border-radius:0!important}
          .no-print,.poster-btn,.cl-modal,.cl-mask,.p-tools{display:none!important}
          a{text-decoration:none;color:inherit}
          *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
          .fx{transform:none!important;box-shadow:none!important}
          h4,.viz-title{break-after:avoid;page-break-after:avoid}
          .hero,.radar,.viz-card,table,.cocoon,.cocoon-line,.insight,.res-card,.cl-card,
          .favbox,.method,.check,.self-note,.tech-note,.hot,.pool-g,.cl-close,.slot-box,
          .fresh-box{
            break-inside:avoid;page-break-inside:avoid}
          tr,.fresh-li{break-inside:avoid;page-break-inside:avoid}
          .viz-grid{grid-template-columns:repeat(2,1fr)}
        }
        /* ===== 设计规范化精修层：七条原则（只改视觉属性，不动布局/JS 逻辑）=====
           ①对齐换行 ②权重对比 ③主次分明 ④圆角嵌套 ⑤柔影 ⑥间距统一 ⑦突出展示 */
        body{line-height:var(--lh-body);text-align:left;overflow-wrap:break-word}
        h1,h2,h3,h4{line-height:var(--lh-tight);text-wrap:balance;letter-spacing:.01em;
                     color:var(--ink);font-weight:700}
        p,li{line-height:var(--lh-body)}
        /* ① 标题与正文拉开权重：章节标题更大更重更深 */
        h4{font-size:var(--fs-h2);font-weight:700;color:var(--body-strong);
           margin:var(--sp-6) 0 var(--sp-3);border-left-width:4px;padding-left:var(--sp-3)}
        .meta,.src,.foot,.tech-note li,.qa-from{line-height:var(--lh-body)}
        .sheet{max-width:720px}
        /* ② Hero 视觉升级：渐变柔影 + 大标题 + 大数字更突出 */
        .sheet>.hero,.hero{border-radius:var(--r-xl);box-shadow:var(--shadow-3);
                           padding:var(--sp-6) var(--sp-6)}
        .hero-kicker{font-size:var(--fs-label);letter-spacing:1.4px;text-transform:uppercase}
        /* 封面是深色渐变底，标题必须继承浅色；否则被上面的 h1{color:var(--ink)}
           覆盖成近黑字压深蓝底，完全看不见（用户实测反馈）。 */
        .hero h1{color:var(--on-dark-2);font-size:var(--fs-hero);line-height:var(--lh-tight);letter-spacing:-.01em}
        .hero-fact{font-size:var(--fs-lead)}
        .hero-score{font-size:52px;letter-spacing:-.02em;text-shadow:0 2px 12px rgba(110,231,183,.25)}
        /* ③ 主次分明：英雄区(核心结论)最重，"其他说明/技术注"保持克制 */
        .tech-note,.qa-from,.foot{color:var(--faint)}
        /* ④ 圆角嵌套：外卡片 > 内卡片 > 小标签，逐级协调 */
        .sheet{border-radius:var(--r-xl);box-shadow:var(--shadow-3)}
        .cl-card,.favbox,.check,.method,.insight{border-radius:var(--r-lg)}
        .qa-a,.self-note,.tech-note{border-radius:var(--r-md)}
        .worst,.tag,.br-tag,.src-door{border-radius:99em}
        /* ⑤ 环境色柔影：卡片分层递进，替掉纯黑硬投影 */
        .res-card,.cl-card,.favbox,.viz-card{box-shadow:var(--shadow-1);
                                            border:1px solid var(--line-soft)}
        /* ⑥ 间距统一：卡片内部节奏用统一间距阶 */
        .cl-card,.favbox,.check,.method{padding:var(--sp-4) var(--sp-5)}
        .qa-a{padding:var(--sp-3) var(--sp-4)}
        /* ⑦ 突出展示：簇名/大数字/回答块更醒目，关键结论一眼可见 */
        .cl-name{font-size:var(--fs-h2);font-weight:700;color:var(--body-strong)}
        .cl-n,.num,.bar-cell+.num{font-variant-numeric:tabular-nums;font-weight:700}
        .qa-a{background:#f6f8fb;border-left:3px solid var(--teal)}
        .qa-q{font-size:var(--fs-h3);font-weight:700}
        /* 移动端：缩小字号但保持层级对比，防止大字号撑破窄屏 */
        @media(max-width:640px){
          .hero h1{font-size:26px} .hero-score{font-size:38px}
          h4{font-size:17px} .cl-name{font-size:16px}
        }
        """ + SECTION_CSS

        ident_parts = [x.strip() for x in (identity or "").split("；") if x.strip()]
        has_self = any(("自评" in x or "目标" in x) for x in ident_parts)
        if has_self:
            self_html = ('<div class="self-note"><b>你的自述</b><ul>'
                         + "".join(f"<li>{_esc(x)}</li>" for x in ident_parts) + "</ul></div>")
            ident_show = "本人"
        else:
            self_html = ""
            ident_show = identity or "匿名"

        # 对话记录 → 报告落点：把「个性化」从一句承诺变成可以逐条核对的对照
        from .dialog_brief import user_lines
        dialog_map_html = _dialog_map_html(
            user_lines(dialog, limit=5, width=70), asks=asks,
            hits=question_hits, plan=plan, pool=pool)

        # ── P0 Hero + P1 图组 / 摘要海报 ──
        # 全都用本函数已经算好的 grade/score/vals/ev，不另起一套口径：
        # 海报与长报告数字一致是结构保证，不靠人工核对。
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        type_name = (psych_parts or {}).get("TYPE") or grade
        hero_fact = _hero_fact(ev, psych_parts, vals, worst_i)
        window_badge = _window_badge(m, hist_n)
        viz_html = viz_section(ev)
        poster_link = (
            f'<a class="poster-btn no-print" href="{_esc(rid)}-poster.html" target="_blank" '
            f'rel="noopener" onclick="return openPoster(this)">{icon("poster", 14)}生成一页海报</a>'
            if rid else ""
        )
        hero_html = (
            '<div class="hero"><div class="hero-kicker">VIEWSPROUTER · 信息茧房检测报告</div>'
            '<div class="hero-main"><div class="hero-l">'
            f'<h1>你的茧型：<b>{_esc(type_name)}</b></h1>'
            f'<div class="hero-fact">{_esc(hero_fact)}</div>'
            '<div class="hero-badges">'
            f'<span class="hero-badge">{icon("clock", 12)}{_esc(window_badge)}</span>'
            f'<span class="hero-badge">{icon("spark", 12)}{_esc(grade)} · {score} 分</span>'
            f'<span class="hero-badge">受访人 {_esc(ident_show)} · {now_str}</span>'
            '</div></div><div class="hero-r">'
            f'<div class="hero-score">{score}<small> / 100</small></div>'
            f'{poster_link}</div></div></div>'
        )
        poster = poster_html(
            grade=grade, score=score, vals=vals, worst_i=worst_i,
            worst_talk=_dim_talk(worst_i, worst), psych_parts=psych_parts, ev=ev,
            plan=plan, fact=hero_fact, window=window_badge, ident=ident_show,
            date_str=now_str, src_line=src_line, report_file=f"{rid}.html",
        )
        meta["hero_fact"] = hero_fact
        meta["poster_file"] = f"{rid}-poster.html" if rid else ""

        return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>信息茧房检测报告</title><style>{style}</style></head>
<body><div class="sheet">
{hero_html}
{_cocoon_line(ev)}
{self_html}
{dialog_map_html}

<h4>一、一眼看懂你的信息健康</h4>
<div class="radar">{radar_svg(m)}</div>

<h4>二、你的五个健康分</h4>
<table>{rows}</table>
<p style="font-size:12.5px;color:var(--muted);margin-top:8px">品类分布：{_esc(dist_str)}</p>
<p style="font-size:12.5px;color:var(--muted);margin-top:4px">结论：<b style="color:{"var(--green)" if is_good else "var(--amber-ink)"}">{grade}</b>（{score} 分 / 100）</p>
<p style="font-size:12.5px;color:{"var(--amber-ink)" if worst < 0.35 else "var(--muted)"};margin-top:4px">最拖后腿的一项：<b>{DIMS[worst_i]} {round(worst*100)}%</b>{'　先补这一项' if worst < 0.35 else ''}</p>
<p class="src">{_esc(src_line)}</p>
{viz_html}

        {'<h4>三、你的茧长什么样</h4>' + ev_html if ev_html else ''}

        <h4>{cocoon_no}、茧型诊断<span class="core-tag">{icon("star", 11)}核心</span></h4>
        {cocoon_html}
        {fav_html}

        {('<h4>' + asks_no + '、回应你的问题</h4>' + asks_block) if asks_block else ''}

        <h4>{plan_no}、破壁方案（可直接照做）</h4>
        <ul class="plan">{plan_items}</ul>
        {check_html}
        {method_html}

        {fresh_block}
        {pool_block}
        {hot_block}

{cal_html}

<div class="foot">Viewsprouter · 信息破茧检测报告 · 由 Agent 结合你的观看记录与当下热点自动生成</div>
</div>
{cl_modal}
<script>{FX_JS}</script>
<script>{ZONE_JS}</script>
<script>{FEEDBACK_JS}</script>
<script>{POSTER_JS}</script>
<script>{SECTION_JS}</script>
</body></html>""", meta, poster


def _window_badge(m, hist_n):
    """Hero 上的「数据窗口」：把跨度写清楚，避免「选 30 天怎么只有 1 天」的疑问。"""
    bits = []
    if m.get("date_first") and m.get("date_last"):
        bits.append(f'{m["date_first"]} ~ {m["date_last"]}')
    if m.get("days_span"):
        bits.append(f'{m["days_span"]} 天')
    bits.append(f"{hist_n} 条记录")
    return " · ".join(bits)


def _dialog_map_html(lines, asks=None, hits=None, plan=None, pool=None):
    """「你说了什么 → 这份报告怎么回应」对照卡。

    个性化不能只靠第五节回应问题：用户在前几轮说的身份、条件、想了解的方向，
    必须让人一眼看到它们落到了哪一段。落点全部来自报告里已经确定的结构
    （提问 / 真搜链接 / 破壁动作 / 资源栏），不靠模型自称「已考虑你的需求」。
    """
    from .dialog_brief import find_landing
    if not lines:
        return ""
    items = []
    for i, line in enumerate(lines, 1):
        land = find_landing(line, asks=asks, question_hits=hits, plan=plan, pool=pool)
        items.append(
            f'<div style="display:flex;gap:10px;padding:6px 0;'
            f'border-bottom:1px solid rgba(120,130,150,.12)">'
            f'<span style="flex:0 0 20px;height:20px;border-radius:50%;'
            f'background:var(--teal-ink);color:#fff;font-size:11px;line-height:20px;'
            f'text-align:center;font-weight:700">{i}</span>'
            f'<div style="flex:1;min-width:0">'
            f'<div style="font-size:12.5px;color:var(--ink)">{_esc(line)}</div>'
            f'<div style="font-size:11.5px;color:var(--muted,#7a8699);margin-top:2px">'
            f'→ {_esc(land)}</div></div></div>')
    return (
        '<div style="margin:14px 0;padding:12px 14px;border:1px solid rgba(13,148,136,.22);'
        'border-radius:10px;background:rgba(13,148,136,.04)">'
        '<div style="font-size:13px;font-weight:700;color:var(--ink);margin-bottom:6px">'
        '你说过的话，都落在这份报告的哪里</div>'
        + "".join(items)
        + '<div style="font-size:11px;color:var(--muted,#7a8699);margin-top:8px">'
          '下面每一条落点都能在对应章节里核对，不是一句「已考虑你的需求」。</div></div>')


def _hero_fact(ev, psych_parts, vals, worst_i):
    """Hero 那句「最反直觉的事实」。

    优先用模型针对本次数据写的 FINDING；没有就退回证据层里最具体的一条；
    再没有才用最短板。三层都带真实数字，不写「信息结构有待优化」这种空话。
    """
    f = ((psych_parts or {}).get("FINDING") or "").strip()
    if f:
        return f[:110] + ("…" if len(f) > 110 else "")
    ev = ev or {}
    total = ev.get("total") or 0
    clusters = [c for c in (ev.get("topic_clusters") or []) if c.get("share", 0) >= 0.05]
    if total and clusters:
        cover = sum(c["n"] for c in clusters[:3])
        return (f"{total} 条记录里，{cover} 条挤在前三类主题上；"
                f"去重后只有 {ev.get('distinct_titles', 0)} 个不同标题。")
    if total:
        r = ev.get("top3_author_ratio") or 0
        return (f"这 {total} 条里，前 3 位创作者供了 {r*100:.0f}%，"
                f"你一共看过 {ev.get('author_count', 0)} 位。")
    w = vals[worst_i] if 0 <= worst_i < len(vals) else 0
    return (f"五个维度里「{DIMS[worst_i]}」只有 {round(w*100)}%，"
            "是这份报告里最该先补的一项。")


def _cocoon_line(ev):
    """报告开头那一句：整份报告只有这一句必须让人停下来。

    不说「你信息失衡」——那句用户听了一百遍；说「你 180 条里 149 条，是 3 个人做的同一类东西」。
    数字全部来自证据层，没有可推断的地方就不硬写（宁可不出现，也不写空话）。
    """
    if not ev:
        return ""
    clusters = [c for c in (ev.get("topic_clusters") or []) if c.get("share", 0) >= 0.05]
    total = ev.get("total") or 0
    if not total:
        return ""
    slots = ev.get("hour_slots") or []
    slot = max(slots, key=lambda s: s["n"]) if slots else {}

    # 没有集中主题的人（均衡型）不该被硬套一个茧。给他一句中性的实况，
    # 比编一个「你最有分量的一块是 X」可信得多。
    if not clusters:
        cats = ev.get("top_categories") or []
        bits = [f'{len(cats)} 个' + ("分类" if "抖音" in (ev.get("platforms") or []) else "分区"),
                f'{ev.get("author_count") or 0} 个人',
                f'{ev.get("distinct_titles") or 0} 个不同标题']
        big = f'你这 {total} 条摊得开：' + "、".join(bits) + "。"
        sub = ""
        if cats:
            sub = f'最多的一类「{_esc(cats[0][0])}」也只占 {cats[0][1] * 100:.0f}%'
        if slot.get("n"):
            sub += ("　｜　" if sub else "") + f'{_esc(slot["slot"])}最密集，{slot["n"]} 条'
        return ('<div class="cocoon-line"><div class="cl-cap">一句话说清你现在的茧</div>'
                f'<div class="cl-big">{big}</div>'
                + (f'<div class="cl-sub">{sub}</div>' if sub else "") + "</div>")

    cover = sum(c["n"] for c in clusters[:3])
    names = []
    for c in clusters[:3]:
        for a in (c.get("authors") or []):
            if a and a not in names:
                names.append(a)

    if cover >= total * 0.5 and names:
        big = (f'你这 {total} 条里，<b>{cover}</b> 条是 '
               f'<b>{len(names)}</b> 个人做的同一类东西。')
    elif names:
        big = (f'你最有分量的一块是「{_esc(clusters[0]["name"])}」，'
               f'<b>{clusters[0]["n"]}</b> 条，集中在 <b>{len(names)}</b> 个人身上。')
    else:
        return ""
    sub = " · ".join(_esc(c["name"]) for c in clusters[:3])
    if slot.get("n"):
        sub += f'　｜　{_esc(slot["slot"])}最密集，{slot["n"]} 条'
    # 重复率只在「确实是茧」的时候说。均衡型用户的重复率来自样本小，
    # 拿它当证据会把人冤枉成「只重复看几种东西」。
    if cover >= total * 0.5 and ev.get("repeat_ratio"):
        sub += f'　｜　{ev["distinct_titles"]} 个不同标题，重复 {ev["repeat_ratio"] * 100:.0f}%'
    return ('<div class="cocoon-line"><div class="cl-cap">一句话说清你现在的茧</div>'
            f'<div class="cl-big">{big}</div><div class="cl-sub">{sub}</div></div>')


def _dim_talk(i, v):
    """把第 i 个维度的 0-1 分数，翻成一句普通人听得懂、能行动的话。

    报告里的五维分数只有名字 + 百分比，普通用户不知道「视野广度 73%」
    在说什么。这里给每个维度一句人话：既说清它衡量什么，又带这个数字的
    好坏判断。三个档位：≥0.7 好 / 0.4-0.7 一般 / <0.4 差。
    """
    if i == 0:   # 视野广度 = 品类分布均匀度
        return ("品类分得开，不偏科" if v >= 0.7 else
                "还有几个品类占了大头" if v >= 0.4 else
                "八成时间泡在同一个品类里")
    if i == 1:   # 内容多样
        return ("很少反复刷同一批" if v >= 0.7 else
                "有些内容在反复刷" if v >= 0.4 else
                "翻来覆去就那几样")
    if i == 2:   # 作者多元
        return ("不依赖少数几个人" if v >= 0.7 else
                "有点集中在少数人身上" if v >= 0.4 else
                "几乎只盯着个别人")
    if i == 3:   # 时段健康
        return ("基本不在深夜刷" if v >= 0.7 else
                "深夜刷得有点多" if v >= 0.4 else
                "大半夜刷得停不下来")
    # 连刷克制：分数越低 = 连着刷同一个人越久 = 被钩得越深
    return ("很少连着刷同一个人" if v >= 0.7 else
            "有时连着刷一个人刷很久" if v >= 0.4 else
            "一口气能连刷同一个人七八条")


def _esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _quote(title):
    """给标题加书名号，但标题本身带《》时不再套一层（否则出现《《人类简史》精读》）。"""
    t = (title or "").strip()
    return t if ("《" in t or "》" in t) else f"《{t}》"


def _span_minutes(a, b):
    try:
        t1 = datetime.datetime.strptime(a, "%Y-%m-%d %H:%M")
        t2 = datetime.datetime.strptime(b, "%Y-%m-%d %H:%M")
        return int((t2 - t1).total_seconds() // 60)
    except Exception:
        return 0


def _chat_brief(ev, m=None):
    """给「报告追问」用的证据摘要。

    _slim_evidence 是给 Word 版排版的，故意不带作者/时段/时长明细；
    但用户在对话里问「我几点刷得最多」「是不是老看同一个人」时，
    模型必须看得到这些数字才答得出来。这份摘要只随内存上下文走，不落盘。
    """
    if not ev:
        return {}
    slots = sorted(ev.get("hour_slots") or [],
                   key=lambda s: -(s.get("n") or 0))[:4]
    clusters = []
    for c in (ev.get("topic_clusters") or [])[:4]:
        clusters.append({"name": c.get("name"), "share": c.get("share"),
                         "n": c.get("n"), "authors": (c.get("authors") or [])[:2]})
    return {
        "total": ev.get("total") or 0,
        "top_categories": (ev.get("top_categories") or [])[:4],
        "top_authors": (ev.get("top_authors") or [])[:3],
        "top3_author_ratio": ev.get("top3_author_ratio"),
        "streak_author": ev.get("streak_author") or "",
        "streak_count": ev.get("streak_count") or 0,
        "hour_slots": slots,
        "busiest_window": ev.get("busiest_window") or {},
        "weekday_dist": ev.get("weekday_dist") or {},
        "topic_clusters": clusters,
        "repeat_ratio": ev.get("repeat_ratio"),
        "distinct_titles": ev.get("distinct_titles"),
        "short_video_ratio": ev.get("short_video_ratio"),
        "long_form_ratio": ev.get("long_form_ratio"),
        "watched_p50_sec": ev.get("watched_p50_sec"),
        "cat_streak_name": ev.get("cat_streak_name") or "",
        "cat_streak_count": ev.get("cat_streak_count") or 0,
    }


def _slim_evidence(ev):
    """只留 Word 版要用的字段，别把整份证据塞进 meta.json。"""
    if not ev:
        return {}
    w = ev.get("busiest_window") or {}
    return {
        "total": ev.get("total") or 0,
        "days_span": ev.get("days_span") or 0,
        "cat_samples": [{"cat": c["cat"], "share": c["share"], "titles": c.get("titles") or []}
                        for c in (ev.get("cat_samples") or [])[:4]],
        "title_keywords": ev.get("title_keywords") or [],
        "busiest": w,
        "peak_day": ev.get("peak_day") or {},
        "fav_unwatched": ev.get("fav_unwatched") or [],
        "fav_unwatched_count": ev.get("fav_unwatched_count") or 0,
        # 茧貌层：Word 里也要能把「你到底在反复看什么」写出来
        # items（全量明细）只服务 HTML 详情弹层，不进 meta.json
        "topic_clusters": [{k: v for k, v in c.items() if k != "items"}
                           for c in (ev.get("topic_clusters") or [])],
        "hour_slots": ev.get("hour_slots") or [],
        "distinct_titles": ev.get("distinct_titles") or 0,
        "repeat_ratio": ev.get("repeat_ratio") or 0,
        "author_focus": ev.get("author_focus") or [],
    }
