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
from .base import Tool
from .make_chart import radar_svg, health_values, DIMS
from . import evidence as ev_mod

# 卡片流光脚本（跟手高光 + 松手弹簧回正）。
# 必须是普通字符串：页尾模板是 f-string，脚本里的花括号不能直接写进去。
# 物理：拖动时指数平滑跟手；松手后欠阻尼弹簧（K=180 / C=12，ζ≈0.45）
# 回到原位，带一次轻微回弹——「松手带 spring 阻尼回正」就是这段积分。
FX_JS = """
(function(){
"use strict";
if (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) return;
// 报告里所有「一块一块」的东西都上：资源卡、簇卡、收藏夹、资源池、
// 方法卡、技术注、自述、深色结论、热点块、资源舱。嵌套的小块（.res-v）不加，
// 否则一层卡片套一层光，看起来像糊了。
var SEL = ".res-card,.cl-card,.favbox,.pool-g,.method,.tech-note,.self-note,"
        + ".insight,.hot,.slot-box";
var MAX = 8, K = 180, C = 12;            // 最大倾角 / 弹簧刚度 / 阻尼系数
var map = new Map();
function init(el){
  var s = map.get(el);
  if (!s){
    el.classList.add("fx");
    s = {el:el, rx:0, ry:0, vx:0, vy:0, gx:50, gy:50, gvx:0, gvy:0,
         tx:0, ty:0, tgx:50, tgy:50, hold:false, raf:0};
    map.set(el, s);
  }
  return s;
}
function paint(s){
  var e = s.el.style;
  e.setProperty("--rx", s.rx.toFixed(2) + "deg");
  e.setProperty("--ry", s.ry.toFixed(2) + "deg");
  e.setProperty("--gx", s.gx.toFixed(1) + "%");
  e.setProperty("--gy", s.gy.toFixed(1) + "%");
  // 流光的斜向光带始终垂直于「光源→手指」方向：像玻璃面上那道反射
  e.setProperty("--sa", (Math.atan2(s.gy - 50, s.gx - 50) * 180 / Math.PI + 90).toFixed(0) + "deg");
}
function loop(s){
  if (s.raf) return;
  var last = performance.now();
  function step(now){
    var dt = Math.min(.032, (now - last) / 1e3); last = now;
    if (s.hold){                       // 按住/悬停：平滑跟手
      var a = 1 - Math.exp(-dt * 20);
      s.rx += (s.tx - s.rx) * a;  s.ry += (s.ty - s.ry) * a;
      s.gx += (s.tgx - s.gx) * a; s.gy += (s.tgy - s.gy) * a;
    } else {                           // 松手：弹簧阻尼积分回正（欠阻尼 → 有回弹）
      s.vx  += (-K * s.rx      - C * s.vx)  * dt;  s.rx += s.vx  * dt;
      s.vy  += (-K * s.ry      - C * s.vy)  * dt;  s.ry += s.vy  * dt;
      s.gvx += (-K * (s.gx-50) - C * s.gvx) * dt;  s.gx += s.gvx * dt;
      s.gvy += (-K * (s.gy-50) - C * s.gvy) * dt;  s.gy += s.gvy * dt;
    }
    paint(s);
    var settled = !s.hold &&
      Math.abs(s.rx) < .02 && Math.abs(s.ry) < .02 &&
      Math.abs(s.vx) < .05 && Math.abs(s.vy) < .05 &&
      Math.abs(s.gx - 50) < .1 && Math.abs(s.gy - 50) < .1;
    if (settled){
      s.rx = s.ry = 0; s.gx = s.gy = 50;
      s.vx = s.vy = s.gvx = s.gvy = 0;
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
  s.tgx = Math.max(-20, Math.min(120, px * 100));
  s.tgy = Math.max(-20, Math.min(120, py * 100));
  s.tx = Math.max(-MAX, Math.min(MAX, (0.5 - py) * 2 * MAX));
  s.ty = Math.max(-MAX, Math.min(MAX, (px - 0.5) * 2 * MAX));
}
function release(s){
  if (!s) return;
  s.hold = false; s.tx = 0; s.ty = 0; s.tgx = 50; s.tgy = 50;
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


class MakeReport(Tool):
    name = "make_report"
    display_name = "检测报告"
    category = "生成"
    needs = ("workspace", "default_path")
    description = "把指标/茧型诊断/破壁方案拼装为单文件 HTML 检测报告，落盘到 workspace"
    parameters = {
        "metrics": {"type": "object", "description": "五维指标"},
        "psych": {"type": "string", "description": "心理画像（茧型诊断）文本"},
        "resources": {"type": "array", "description": "破壁资源列表"},
        "plan": {"type": "array", "description": "本周动作清单"},
        "method": {"type": "array", "description": "判断一条内容值不值得看的判据"},
        "check": {"type": "string", "description": "这周怎么判断有没有用"},
        "pool": {"type": "array", "description": "资源池（按领域分组的博主列表，来自 search_resources 的 pool 字段）"},
        "identity": {"type": "string", "description": "用户身份"},
        "path": {"type": "string", "description": "观看记录 CSV 路径，用于生成真实内容清单"},
    }

    def __init__(self, workspace=None, default_path=None):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.workspace = workspace or os.path.join(here, "workspace")
        # 模型常常只传 metrics/psych 就调 make_report，不传 path。
        # 没有路径就画不出「你到底看了什么」，整份报告会退回成数字罗列，
        # 所以这里用本次任务的数据源兜底。
        self.default_path = default_path

    def run(self, metrics=None, psych="", resources=None, plan=None, method=None,
            check="", identity="", path="", task_id="", pool=None, hot=None, **_):
        metrics = metrics or {}
        resources = resources or []
        plan = plan or []
        method = method or []
        path = (path or "").strip()
        if not path or not os.path.exists(path):
            path = self.default_path if (self.default_path and os.path.exists(self.default_path)) else ""
        ev = ev_mod.build(path, metrics) if path else {}
        html, meta = self._build_html(metrics, psych, resources, plan, method, check, identity, ev,
                                      pool=pool or [], hot=hot or [])
        os.makedirs(self.workspace, exist_ok=True)
        rid = task_id or datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        path_out = os.path.join(self.workspace, f"{rid}.html")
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
                             "method": method, "check": check})
                with open(os.path.join(self.workspace, f"{rid}.json"), "w", encoding="utf-8") as f:
                    json.dump(meta, f, ensure_ascii=False, indent=1)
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
        return {
            "ok": True,
            "summary": f"报告已生成：{path_out}",
            "data": {"report_path": path_out, "report_id": rid},
            "artifacts": [path_out],
        }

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

    def _pool_html(self, pool, sec_no="七"):
        """资源池：一条路之外的整张地图。

        路线回答「我先看什么」，池子回答「还有谁值得看」。
        没有池子，用户会觉得「你就给我五个人」；池子不做质量线，
        又会堆成一堆「百万播放的猎奇片」——所以这里每一条都过了同一套筛子。
        """
        if not pool:
            return ""
        total = sum(len(g.get("items") or []) for g in pool)
        if total < 6:
            return ""
        blocks = []
        for g in pool:
            rows = []
            for it in g.get("items") or []:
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
                title = v.get("title") or ""
                rows.append(
                    '<div class="pool-li">'
                    f'<a class="pool-who" href="{_esc(it.get("space") or v.get("url") or "#")}" '
                    f'target="_blank">{_esc(it.get("who", ""))}</a>'
                    f'<span class="pool-m">{" · ".join(meta)}</span>'
                    f'<a class="pool-t" href="{_esc(v.get("url") or "#")}" target="_blank">'
                    f'{_esc(_quote(title))}</a></div>'
                )
            blocks.append(
                f'<div class="pool-g"><div class="pool-h">{_esc(g.get("label", ""))}'
                f'<span>{len(g.get("items") or [])} 位</span></div>'
                + "".join(rows) + "</div>"
            )
        return (f'<h4>{sec_no}、资源池：{len(pool)} 个领域，{total} 位</h4>'
                '<p class="res-lead">上面那条路是「先看什么」，这里是一张地图——'
                '哪一栏顺眼就从哪一栏开始，不必按顺序。每一条都过了同一套筛子：'
                '30 万播放以上、收藏率 ≥1%、原创号、非时评非搬运、非猎奇。'
                '每栏 1 位标杆 + 1-2 位腰部，不全是你在首页见过的那几个。</p>'
                '<div class="pool">' + "".join(blocks) + "</div>"
                '<p class="res-note">池子里的每一位都只放了一条代表作。'
                '看得进去，再去他主页翻同系列；看不进去，换下一位——'
                '别因为「已经点开了」就硬看完。</p>')

    def _hot_html(self, hot, sec_no="八"):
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
                '再对照「你常看的」和全站。它同时是个时间戳——上面这条路'
                '是今天联网现搜的，不是旧列表。')
        return (f'<h4>{sec_no}、当下热点（破茧优先）</h4>'
                f'<p class="res-lead">{lead}</p>{blocks}')

    def _resources_html(self, resources, sec_no="六", plats="", dist=""):
        """破茧路线：五站，从用户现在的位置往外走。

        为什么不做成「推荐清单」
        ------------------------
        清单的问题是：五条并列，用户不知道先看哪个，也不知道看完去哪。
        所以这里按台阶排——第一站门槛最低（不换形式只换内容），
        第二站同领域加深，第三站之后才换领域。坡度是显式的：
        每站标了编号、作用、以及「为什么这一站排在这」。

        每一条都是 Agent 现场搜回来的：博主、视频、粉丝数、播放量、
        收藏率全部来自 B 站接口，点标题直接能打开——用户可以当场验证。
        """
        if not resources:
            return ""
        real = [r for r in resources if r.get("real") and not r.get("alt")]
        alts = [r for r in resources if r.get("real") and r.get("alt")]
        if not real:
            items = "".join(
                f'<li><b>{_esc(r.get("who", ""))}</b>：{_esc(r.get("what", ""))} '
                f'<span style="color:#4b5563">（{_esc(r.get("why", ""))}）</span></li>'
                for r in resources)
            return (f'<h4>{sec_no}、破茧路线</h4>'
                    '<p class="res-lead">这次没连上外网，下面是去哪儿找的指引，不是具体链接。</p>'
                    f'<ul class="plan">{items}</ul>')

        # 每站的作用来自规划层（directions 里的 aim / step_label），这里只留兜底。
        # 以前在这两个字典里写死，规划层改了站名报告不跟着变——
        # 第二站换成「看深一层」之后，报告还印着「把这件事讲透」。
        aim = {
            1: "门槛最低：不换你爱看的形式，只换内容",
            2: "同一类东西里更硬的一端：长片、讲原理，不是盘点",
            3: "换的不再是题材，是解释世界的方式",
            4: "你从没碰过的方向，多开一扇窗",
            5: "万一前几站不合口味，从这里拐",
        }
        head = {
            1: "先看点好看的", 2: "看深一层", 3: "换一副眼镜",
            4: "再开一扇门", 5: "顺手多带一个",
        }

        stops, last = [], None
        for _i, r in enumerate(sorted(real, key=lambda x: x.get("step") or 9), 1):
            v = r.get("video") or {}
            step = r.get("step") or 0
            space = r.get("space") or ""
            title = v.get("title") or r.get("what") or ""
            title_html = title if ("《" in title) else f"《{title}》"
            meta_bits = []
            if v.get("fresh"):
                meta_bits.append('近日发布')
            if v.get("duration"):
                meta_bits.append(f'时长 {v["duration"]}')
            if v.get("play_text"):
                meta_bits.append(f'{v["play_text"]}播放')
            if v.get("fav_text"):
                rate = v.get("fav_rate") or 0
                meta_bits.append(f'收藏 {v["fav_text"]}' + (f'（{rate * 100:.1f}%）' if rate else ""))
            fans = r.get("fans_text") or ""
            space_html = (f'<a class="res-space" href="{_esc(space)}" target="_blank">主页 ↗</a>'
                          if space else "")
            # 序号按实际排位给：某一站真的一个人都没捞到时，不会出现「1 3 4 5」的空号
            no = _i
            # 数据优先：规划层给了 aim / step_label 就用它的，字典只是兜底
            aim_txt = r.get("aim") or aim.get(step, "")
            _lab = (r.get("step_label") or "").split("·")[-1].strip()
            if r.get("tip"):
                aim_txt = (aim_txt + "；" if aim_txt else "") + r["tip"]
            stops.append(
                '<li class="route-stop">'
                f'<div class="route-h"><span class="route-no">{no}</span>'
                f'<span class="route-name">{_esc(_lab or head.get(step, r.get("tag") or "要看的人"))}</span></div>'
                f'<div class="route-aim">{_esc(aim_txt)}</div>'
                '<div class="res-card">'
                f'<div class="res-h"><b class="res-who">{_esc(r.get("who", ""))}</b>'
                + (f'<span class="res-fans">粉丝 {_esc(fans)}</span>' if fans else "")
                + f'{space_html}</div>'
                f'<a class="res-v" href="{_esc(v.get("url", ""))}" target="_blank">'
                f'<span class="res-open">打开 ↗</span><span class="res-vt">{_esc(title_html)}</span>'
                f'<span class="res-meta">{" · ".join(meta_bits)}</span></a>'
                f'<div class="res-why">{_esc(r.get("why", ""))}</div>'
                '</div></li>'
            )
            last = step

        alt_html = ""
        if alts:
            chips = " · ".join(
                f'<a class="res-alt-a" href="{_esc((a.get("video") or {}).get("url", ""))}" '
                f'target="_blank">{_esc(a.get("who", ""))}</a>'
                for a in alts)
            alt_html = (f'<p class="res-alt"><b>不合口味就换</b>：这一轮一共捞到 '
                        f'{len(real) + len(alts)} 位，下面这些也过了一遍同样的筛子'
                        f'（百万播放、收藏率达标、原创号），点名字直接看他那条。<br>{chips}</p>')

        # 路线的总述：把「哪几个领域」摊开，让他一眼看到自己原来只有一种内容。
        # 这句比任何形容词都更能说明「破茧」在做什么——不是戒娱乐，是多几个入口。
        doms = []
        for r in real:
            d = (r.get("direction") or "").replace("·进深", "").strip()
            if d and d not in doms:
                doms.append(d)
        lead = ('下面不是「推荐清单」，是一条路：从你现在看得进去的东西出发，'
                '一站一站往外走。每一条都标了粉丝数和收藏率——'
                '收藏率就是「看完的人愿不愿意存下来」，低于 1% 的已经筛掉了。')
        if dist and len(doms) >= 3:
            lead = (f'你的内容盘是「{_esc(dist)}」。这条路是 '
                    f'<b>{" → ".join(_esc(d) for d in doms)}</b>：'
                    f'第一站用你熟悉的形式装新内容，越往后越陌生。'
                    f'走完这一遍，你手机里会多出 {len(doms)} 个原来没有的入口——'
                    f'不是让你戒掉娱乐，是让推荐页不再只有一种东西。')
        # 三种来源的导语必须分开：缓存也是真数据，但不能说成「现场搜的」。
        kind = (real[0].get("cache_kind") or "live") if real else "live"
        if kind == "offline":
            lead = ('这次没连上外网，下面是之前搜到并缓存的结果——链接仍然是真的，'
                    '点开能验证。想拿最新的一批，联网后再跑一次。')
        elif kind == "cache":
            lead = ('这次走的是本地缓存（同一批关键词 7 天内不重复请求）——'
                    '链接、时长、播放量都是上次真抓到的，点开能验证。')
        if "抖音" in (plats or "") and kind == "live":
            lead = ('你的记录来自抖音，抖音给不了 15 分钟以上的完整内容，'
                    '所以这条路是 Agent 去 B站 现场搜的——点标题直接打开，能验证。')
        return (f'<h4>{sec_no}、破茧路线：{len(real)} 站，从你现在的位置往外走</h4>'
                f'<p class="res-lead">{lead}</p>'
                f'<ol class="route">{"".join(stops)}</ol>'
                + alt_html
                + '<p class="res-note">看之前先想一句：这条能让你说出什么原来不知道的事。'
                  '说不出来，就关掉，别为了「完成任务」把它看完。</p>')

    def _build_html(self, m, psych, resources, plan, method, check, identity, ev=None, pool=None, hot=None):
        ev = ev or {}
        pool = pool or []
        hot = hot or []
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

        ev_html = self._evidence_html(ev, cat_word)
        cl_modal = self._cl_modal_html(ev)
        cocoon_html, psych_parts = self._cocoon_html(psych)
        fav_html = self._fav_html(ev)

        plan_items = "".join(
            f'<li><span class="step">{i+1}</span>{_esc(p)}</li>'
            for i, p in enumerate(plan)
        )
        res_block = self._resources_html(resources, '六' if ev_html else '五', _plats, dist_str)
        pool_block = self._pool_html(pool, '七' if ev_html else '六')
        hot_block = self._hot_html(hot, '八' if ev_html else '七')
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
                "psych_parts": psych_parts, "pool": pool,
                "evidence": _slim_evidence(ev)}

        style = """
        body{font-family:"PingFang SC","Microsoft YaHei",sans-serif;background:#f3f4f6;margin:0;padding:40px 16px}
        .sheet{max-width:680px;margin:0 auto;background:#fff;border-radius:12px;padding:36px 40px;box-shadow:0 10px 30px rgba(0,0,0,.08)}
        h3{margin:0 0 6px;font-size:22px} .meta{font-size:12.5px;color:#4b5563;margin-bottom:20px}
        h4{font-size:15px;margin:26px 0 10px;border-left:3px solid #059669;padding-left:8px}
        table{width:100%;border-collapse:collapse;font-size:14.5px}
        td{padding:7px 4px;border-bottom:1px solid #e5e7eb}
        td:first-child{white-space:nowrap;padding-right:12px}
        .bar-cell{width:58%} .bar{height:9px;border-radius:99px;background:#e5e7eb;overflow:hidden}
        .bar>i{display:block;height:100%;border-radius:99px;background:#059669}
        .bar.warn>i{background:#d97706}
        .num{width:54px;text-align:right;font-weight:700;font-variant-numeric:tabular-nums}
        .dim-name{vertical-align:middle;line-height:1.4}
        .dim-talk{font-size:11px;color:#6b7280;font-weight:400;margin-top:2px;white-space:normal}
        .worst{display:inline-block;margin-left:6px;font-size:10px;color:#b45309;background:#fef3c7;border-radius:99em;padding:1px 7px;font-weight:400}
        .src{font-size:12px;color:#5f6773;margin-top:10px}
        .self-note{margin:10px 0 4px;padding:10px 12px;background:#f6f8fb;border:1px solid #e4e8ef;border-left:3px solid #0f8f7e;border-radius:8px}
        .self-note b{font-size:12px;color:#1f2937}
        .self-note ul{margin:6px 0 0;padding-left:16px}
        .self-note li{font-size:12.5px;color:#4b5563;line-height:1.7}
        .tech-note{margin:14px 0 4px;padding:8px 12px;background:#f8fafc;border:1px solid #eef2f7;border-radius:8px}
        .tech-note b{font-size:11px;color:#94a3b8;font-weight:600}
        .tech-note ul{margin:5px 0 0;padding-left:16px}
        .tech-note li{font-size:11px;color:#9aa4b2;line-height:1.6}
        .insight{background:#0f172a;color:#e2e8f0;border-radius:10px;padding:14px 16px;font-size:14.5px;line-height:1.85}
        .tag{display:inline-block;background:#10b98133;color:#6ee7b7;font-size:11.5px;padding:1px 8px;border-radius:99em;margin-right:6px}
        ul.plan{list-style:none;padding:0;margin:0}
        ul.plan li{padding:9px 0 9px 26px;border-bottom:1px solid #f1f5f9;font-size:14.5px;line-height:1.65;position:relative}
        ul.plan li .step{position:absolute;left:0;top:11px;width:17px;height:17px;border-radius:50%;background:#e6f4ef;color:#0f8f7e;font-size:11px;font-weight:700;text-align:center;line-height:17px}
        .foot{margin-top:22px;padding-top:12px;border-top:1px solid #e5e7eb;font-size:11.5px;color:#5f6773}
        .radar{display:flex;justify-content:center;margin:8px 0}
        /* 你的茧长什么样：主题簇 + 时段 */
        .cl-lead{font-size:14px;color:#374151;margin:2px 0 14px;line-height:1.7}
        .cl-lead b{color:#b45309;font-size:17px;font-variant-numeric:tabular-nums;padding:0 2px}
        .cl-card{border:1px solid #e8ecf1;border-radius:11px;padding:13px 15px 12px;margin-bottom:10px;background:#fcfdfc}
        .cl-h{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}
        .cl-no{flex:none;width:18px;height:18px;border-radius:50%;background:#0f8f7e;color:#fff;font-size:11px;font-weight:700;text-align:center;line-height:18px}
        .cl-name{font-size:15.5px;color:#0f172a}
        .cl-n{font-size:12.5px;color:#0f8f7e;font-weight:700;font-variant-numeric:tabular-nums}
        .cl-d{font-size:11.5px;color:#8a94a3}
        .cl-t{list-style:none;margin:8px 0 0;padding:0}
        .cl-t li{font-size:13px;color:#374151;line-height:1.75;padding:2px 0 2px 11px;position:relative}
        .cl-t li::before{content:"";position:absolute;left:0;top:12px;width:4px;height:4px;border-radius:50%;background:#cbd5e1}
        .cl-a{margin-top:7px;font-size:12px;color:#b45309;background:#fffbeb;border-radius:6px;padding:5px 9px;display:inline-block}
        .cl-a b{color:#92400e}
        .cl-note{font-size:13px;color:#4b5563;line-height:1.75;margin:10px 0 0}
        .cl-close{margin-top:14px;padding:12px 14px;background:#0f172a;border-radius:10px;color:#e2e8f0;font-size:14px;line-height:1.85}
        .cl-close b{color:#6ee7b7;font-variant-numeric:tabular-nums}
        .slot-box{border:1px dashed #dbe3ec;border-radius:10px;padding:11px 14px 8px;margin-top:14px;background:#fbfcfe}
        .slot-h{font-size:12px;color:#6b7280;margin-bottom:6px}
        .sl-row{display:flex;align-items:baseline;gap:10px;font-size:13px;color:#374151;padding:3px 0;font-variant-numeric:tabular-nums}
        .sl-name{min-width:92px;color:#0f172a}
        .sl-n{min-width:52px;font-weight:700;color:#0f8f7e}
        .sl-c{color:#6b7280}
        /* 簇卡详情页：卡上 3 条认方向，点开看全部（纯 CSS :target，不依赖脚本） */
        a.cl-card{display:block;text-decoration:none;color:inherit}
        .cl-card.cl-open{cursor:pointer;transition:border-color .18s,box-shadow .18s}
        .cl-card.cl-open:hover{border-color:#0f8f7e;box-shadow:0 6px 18px rgba(15,143,126,.10)}
        .cl-more{margin-top:9px;font-size:11.5px;color:#0f8f7e;font-weight:600;letter-spacing:.3px}
        .cl-modal{display:none;position:fixed;inset:0;z-index:60;
          align-items:center;justify-content:center;padding:18px}
        .cl-modal:target{display:flex}
        .cl-mask{position:absolute;inset:0;background:rgba(15,23,42,.46);text-decoration:none}
        .cl-panel{position:relative;background:#fff;border-radius:14px;max-width:560px;width:100%;
          max-height:82vh;display:flex;flex-direction:column;overflow:hidden;
          box-shadow:0 24px 60px rgba(15,23,42,.35);animation:cl-in .22s ease}
        @keyframes cl-in{from{transform:translateY(14px) scale(.98);opacity:0}to{transform:none;opacity:1}}
        .cl-mh{display:flex;align-items:flex-start;justify-content:space-between;gap:10px;
          padding:15px 18px 12px;border-bottom:1px solid #eef1f4}
        .cl-mh-l{min-width:0}
        .cl-mname{font-size:16.5px;color:#0f172a;display:flex;align-items:center;gap:8px}
        .cl-mname b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        .cl-mstats{font-size:12px;color:#6b7280;margin-top:5px;font-variant-numeric:tabular-nums}
        .cl-x{flex:none;width:28px;height:28px;border-radius:50%;background:#f1f5f9;
          color:#475569;font-size:13px;cursor:pointer;text-decoration:none;
          display:flex;align-items:center;justify-content:center}
        .cl-x:hover{background:#e2e8f0}
        .cl-mlist{list-style:none;margin:0;padding:6px 10px 14px;overflow-y:auto;-webkit-overflow-scrolling:touch}
        .cl-mlist li{padding:8px 8px;border-bottom:1px dashed #f1f5f9}
        .cl-mlist li:last-child{border-bottom:none}
        .cl-mt{font-size:13.5px;color:#0f172a;line-height:1.55;word-break:break-all}
        .cl-mm{font-size:11.5px;color:#94a3b8;margin-top:3px;font-variant-numeric:tabular-nums}
        /* 开头那一句：整份报告只有这一句必须让人停下来 */
        .cocoon-line{margin:2px 0 18px;padding:15px 18px;border-radius:12px;
          background:linear-gradient(135deg,#0f172a,#1e293b);color:#e2e8f0}
        .cl-cap{font-size:11px;letter-spacing:.6px;color:#94a3b8;margin-bottom:6px}
        .cl-big{font-size:16.5px;line-height:1.6;color:#f1f5f9;font-weight:600}
        .cl-big b{color:#6ee7b7;font-variant-numeric:tabular-nums}
        .cl-sub{margin-top:7px;font-size:12px;color:#94a3b8;line-height:1.7}
        /* 旧内容层样式（cat_samples 仍在 Word 与前端里用） */
        .ev-lead{font-size:13px;color:#4b5563;margin:2px 0 10px}
        .ev-row{display:flex;align-items:baseline;gap:8px;padding:7px 0;border-bottom:1px dashed #eef1f4;font-size:13.5px}
        .ev-cat{font-weight:700;color:#0f172a;min-width:52px}
        .ev-pct{font-variant-numeric:tabular-nums;color:#0f8f7e;font-weight:700;min-width:42px}
        .ev-t{color:#4b5563;line-height:1.45}
        .ev-list{margin:12px 0 4px;padding-left:18px}
        .ev-list li{font-size:13.5px;color:#374151;line-height:1.9}
        .ev-kw-label{font-size:12px;color:#6b7280;margin:14px 0 6px}
        .chips{display:flex;flex-wrap:wrap;gap:6px}
        .chip{font-size:12px;color:#0f8f7e;background:#e8f5f0;border-radius:99em;padding:3px 10px}
        /* 茧型卡 */
        .cocoon{background:#0f172a;border-radius:12px;padding:18px 20px 6px;color:#e2e8f0}
        .cocoon-type{font-size:13px;color:#94a3b8;margin-bottom:4px}
        .cocoon-type b{display:inline-block;font-size:21px;color:#6ee7b7;letter-spacing:.5px;margin-left:2px}
        .diag-row{padding:12px 0;border-top:1px solid #1e293b}
        .diag-k{font-size:11.5px;color:#94a3b8;margin-bottom:4px}
        .diag-v{font-size:14.5px;line-height:1.85;color:#e2e8f0}
        /* 检查点与方法 */
        .check{margin-top:14px;padding:12px 14px;background:#fffbeb;border:1px solid #fde68a;border-radius:10px}
        .check b{font-size:12px;color:#92400e}
        .check p{margin:4px 0 0;font-size:14px;color:#78350f;line-height:1.7}
        .method{margin-top:14px;padding:14px 16px;background:#f6f9f7;border:1px solid #dbeee6;border-radius:10px}
        .method-h{font-size:12.5px;color:#0f8f7e;font-weight:700;margin-bottom:8px}
        .method-i{display:flex;gap:8px;font-size:14px;color:#1f2937;line-height:1.75;padding:4px 0}
        .method-i span{flex:none;width:16px;height:16px;border-radius:50%;background:#0f8f7e;color:#fff;font-size:10.5px;text-align:center;line-height:16px;margin-top:5px}
        .favbox{margin-top:14px;padding:16px 18px;background:#fdfaf4;border:1px solid #ecdfc9;border-radius:10px}
        .fav-h{font-size:12.5px;color:#996a12;font-weight:700;margin-bottom:8px}
        .fav-lead{font-size:13px;color:#374151;line-height:1.75;margin:0 0 8px}
        .fav-li{display:flex;gap:6px;font-size:13px;color:#1f2937;line-height:1.7;padding:3px 0}
        .fav-li i{flex:none;color:#b0894a;font-style:normal}
        .fav-a{color:#0f6e56;text-decoration:none;border-bottom:1px dashed #a7d8c8}
        /* 破茧路线：真实抓来的博主与视频，按台阶排成一条路 */
        .res-lead{font-size:12.5px;color:#4b5563;margin:0 0 14px;line-height:1.75}
        .res-card{border:1px solid #e4e8ef;border-radius:10px;padding:13px 15px;background:#fcfdfc}
        .res-h{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}
        .res-tag{font-size:11px;color:#0f8f7e;background:#e8f5f0;border-radius:99em;padding:2px 9px}
        .res-who{font-size:15.5px;color:#0f172a}
        .res-fans{font-size:11px;color:#0f8f7e;background:#e8f5f0;border-radius:99em;padding:1px 8px}
        .res-space{font-size:11.5px;color:#0f8f7e;text-decoration:none;border-bottom:1px dashed #9fd6c7}
        .res-plat{font-size:11px;color:#94a3b8}
        .res-why{font-size:12.5px;color:#4b5563;line-height:1.7;margin:8px 0 0}
        .res-v{display:block;text-decoration:none;background:#fff;border:1px solid #edf1f4;border-radius:8px;padding:9px 11px;margin-top:9px}
        .res-v:hover{border-color:#0f8f7e}
        .res-vt{display:block;font-size:13.5px;color:#0f172a;line-height:1.5;padding-right:44px}
        .res-meta{display:block;font-size:11.5px;color:#0f8f7e;margin-top:4px;font-variant-numeric:tabular-nums}
        .res-open{float:right;font-size:11px;color:#94a3b8}
        .res-note{font-size:11.5px;color:#6b7280;margin-top:12px;padding-top:10px;border-top:1px dashed #e4e8ef;line-height:1.75}
        .res-alt{font-size:12px;color:#4b5563;line-height:1.95;margin:14px 0 0}
        .res-alt-a{color:#0f8f7e;text-decoration:none;border-bottom:1px dashed #9fd6c7}
        /* 路线：竖线串起五个台阶，坡度要一眼看得出来 */
        ol.route{list-style:none;margin:0;padding:0}
        .route-stop{position:relative;padding:0 0 16px 26px}
        .route-stop:not(:last-child)::before{content:"";position:absolute;left:8px;top:20px;bottom:-2px;width:2px;border-radius:1px;background:#dbe3ea}
        .route-h{display:flex;align-items:center;gap:8px;margin-bottom:3px}
        .route-no{position:absolute;left:0;top:0;width:17px;height:17px;line-height:17px;text-align:center;border-radius:50%;font-size:10.5px;font-weight:600;color:#fff;background:#0f8f7e}
        .route-name{font-size:13px;color:#0f172a;font-weight:600}
        .route-aim{font-size:11.5px;color:#94a3b8;margin:0 0 8px;line-height:1.5}
        /* 资源池：一条路之外的地图，紧凑列表，一眼扫得完 */
        .pool-g{margin-bottom:15px}
        /* ── 卡片流光：高光跟手走，松手弹簧回正 ──
           类名由页尾脚本统一加到 .res-card/.cl-card/.favbox/.pool-g 上，
           样式与脚本都在本文件内联，单文件报告离线照常生效。
           浅色卡片上白光是看不见的，所以光晕用品牌青绿 + 斜向白刃扫过文字才有「反射」感。 */
        .fx{position:relative;transform:perspective(750px) rotateX(var(--rx,0deg)) rotateY(var(--ry,0deg)) scale(var(--sc,1));
            will-change:transform;touch-action:pan-y}
        .fx::after{content:"";position:absolute;inset:-1px;border-radius:inherit;pointer-events:none;
            opacity:var(--go,0);transition:opacity .3s;
            background:
              radial-gradient(190px circle at var(--gx,50%) var(--gy,50%),
                rgba(20,184,166,.24),rgba(20,184,166,.08) 40%,rgba(20,184,166,0) 66%),
              linear-gradient(var(--sa,115deg),
                rgba(255,255,255,0) 36%,rgba(255,255,255,.85) 50%,rgba(255,255,255,0) 64%)}
        .fx.on{--go:1;--sc:1.014;z-index:1;
            box-shadow:0 12px 28px rgba(13,148,136,.22),0 2px 6px rgba(15,23,42,.10),
                       inset 0 0 0 1px #5eead4}
        .pool-h{font-size:12.5px;font-weight:700;color:#0f172a;border-left:3px solid #0f8f7e;
          padding-left:7px;margin-bottom:5px;line-height:1.4}
        .pool-h span{font-weight:400;color:#94a3b8;font-size:10.5px;margin-left:7px}
        .pool-li{display:flex;align-items:baseline;gap:9px;padding:5px 0 5px 10px;
          border-bottom:1px dashed #f1f5f9;font-size:12.5px}
        .pool-who{color:#0f172a;font-weight:600;text-decoration:none;flex:none;min-width:96px;max-width:130px;
          overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        .pool-who:hover{color:#0f8f7e}
        .pool-m{color:#0f8f7e;font-size:10.5px;flex:none;font-variant-numeric:tabular-nums}
        .pool-t{color:#4b5563;text-decoration:none;font-size:12px;overflow:hidden;
          text-overflow:ellipsis;white-space:nowrap}
        .pool-t:hover{color:#0f8f7e}
        /* 当下热点：全站热门榜，横排标签，一眼扫完 */
        .hot{display:flex;flex-direction:column;gap:6px}
        .hot-li{display:flex;align-items:baseline;gap:9px;padding:7px 10px;text-decoration:none;
          border:1px solid #f1f5f9;border-radius:8px;background:#f8fafc;transition:background .15s}
        .hot-li:hover{background:#ecfdf5}
        .hot-rank{flex:none;min-width:20px;text-align:center;font-weight:800;font-size:13px;
          color:#0f8f7e;font-variant-numeric:tabular-nums}
        .hot-t{color:#0f172a;font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        .hot-m{flex:none;color:#94a3b8;font-size:10.5px;font-variant-numeric:tabular-nums}
        .hot-rel{border-color:#0f8f7e55;background:#ecfdf5}
        .hot-rel .hot-t{color:#065f46;font-weight:600}
        .hot-break{border-color:#0f8f7e55;background:#ecfdf5}
        .hot-break .hot-t{color:#065f46;font-weight:600}
        .hot-seen{background:#f8fafc}
        .hot-why{flex:none;color:#0f8f7e;font-size:10.5px;max-width:150px;
          overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        """

        ident_parts = [x.strip() for x in (identity or "").split("；") if x.strip()]
        has_self = any(("自评" in x or "目标" in x) for x in ident_parts)
        if has_self:
            self_html = ('<div class="self-note"><b>你的自述</b><ul>'
                         + "".join(f"<li>{_esc(x)}</li>" for x in ident_parts) + "</ul></div>")
            ident_show = "本人"
        else:
            self_html = ""
            ident_show = identity or "匿名"

        return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8"><title>信息茧房检测报告</title><style>{style}</style></head>
<body><div class="sheet">
<h3>信息茧房检测报告</h3>
<div class="meta">受访人：{_esc(ident_show)} ｜ 生成时间：{datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}</div>
{_cocoon_line(ev)}
{self_html}

<h4>一、一眼看懂你的信息健康</h4>
<div class="radar">{radar_svg(m)}</div>

<h4>二、你的五个健康分</h4>
<table>{rows}</table>
<p style="font-size:12.5px;color:#4b5563;margin-top:8px">品类分布：{_esc(dist_str)}</p>
<p style="font-size:12.5px;color:#4b5563;margin-top:4px">结论：<b style="color:{"#059669" if is_good else "#d97706"}">{grade}</b>（{score} 分 / 100）</p>
<p style="font-size:12.5px;color:{"#d97706" if worst < 0.35 else "#4b5563"};margin-top:4px">最拖后腿的一项：<b>{DIMS[worst_i]} {round(worst*100)}%</b>{'　先补这一项' if worst < 0.35 else ''}</p>
<p class="src">{_esc(src_line)}</p>

{'<h4>三、你的茧长什么样</h4>' + ev_html if ev_html else ''}

<h4>{'四' if ev_html else '三'}、茧型诊断<span style="font-size:10px;color:#6d28d9;border:1px solid #6d28d955;border-radius:99em;padding:1px 7px;margin-left:4px">★核心</span></h4>
{cocoon_html}
{fav_html}

<h4>{'五' if ev_html else '四'}、破壁方案（可直接照做）</h4>
<ul class="plan">{plan_items}</ul>
{check_html}
{method_html}

{res_block}
{pool_block}
{hot_block}

{cal_html}

<div class="foot">Viewsprouter · 信息破茧检测报告 · 由 Agent 结合你的观看记录与当下热点自动生成</div>
</div>
{cl_modal}
<script>{FX_JS}</script>
</body></html>""", meta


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
    # 收藏克制
    return ("收藏基本不落灰" if v >= 0.7 else
            "收藏了一些没再看" if v >= 0.4 else
            "收藏一大堆却从没再看")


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
