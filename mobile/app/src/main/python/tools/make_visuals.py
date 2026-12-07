"""报告的视觉层：设计 token、线性图标、4 张数据驱动 SVG、A4 摘要海报。

设计原则（跟答辩口径直接挂钩）：
- 所有图形都是**内联 SVG**，零 CDN、零图片文件、零网络请求，断网与 file:// 照常显示。
- 所有数值都从 evidence / metrics 实时读取，换一份记录重跑，图形一定跟着变，
  不存在「提前内置的固定贴图」。
- 每张图都在 caption 里写清「数据从哪来、怎么算」，答辩被追问能当场答。
- 海报与长报告由同一次调用、同一组数值生成，数字不可能对不上。
"""
import math
import re
from .make_chart import DIMS

# ---------------------------------------------------------------- 设计 token
# 长报告与海报共用这一份。以前几十处硬编码色值改一处漏三处，现在改这里即可。
TOKENS = """
:root{
  --ink:#0f172a; --ink-2:#1e293b; --on-dark:#e2e8f0; --on-dark-2:#f1f5f9;
  --body:#374151; --body-strong:#1f2937; --muted:#4b5563; --muted-2:#6b7280;
  /* 浅底辅助字不能太淡：#94a3b8 在白卡上只有 2.5:1，投影/打印几乎看不见。
     提到 #64748b（约 4.8:1）；深色卡片上另用 --faint-dark 保留原来的亮灰。 */
  --faint:#64748b; --faint-dark:#94a3b8; --line:#e5e7eb; --line-soft:#eef1f4;
  --teal:#0f8f7e; --green:#059669; --mint:#6ee7b7; --amber:#d97706;
  /* 浅底上的绿字必须用更深的墨绿：#0f8f7e 压白卡只有 3.9:1，
     小字会糊成一团（用户实测反馈）；#0b6b5c 约 6.3:1，仍保持绿调。
     --teal 保留给背景/边框/深色卡片，--mint 保留给深色 hero。 */
  --teal-ink:#0b6b5c;
  --amber-ink:#b45309; --bg:#f3f4f6; --card:#fff; --surface:#f8fafc;
  --surface-2:#fcfdfc; --fs-title:22px; --fs-h4:15px; --fs-body:14.5px;
  --fs-small:12.5px; --fs-tiny:11px; --sp:14px; --r:10px; --r-lg:12px;
  --page-pad:40px; --sheet-pad:36px 40px;
  /* ---- 设计规范化层：字阶 / 间距 / 圆角嵌套 / 环境色柔影（长报告+海报共用）---- */
  --fs-hero:34px; --fs-h2:19px; --fs-h3:16px;          /* 标题阶梯，拉开与正文对比 */
  --fs-lead:15px; --fs-label:12px;                      /* 导语 / 标签 */
  --lh-tight:1.35; --lh-body:1.72; --lh-loose:1.85;     /* 行高：标题紧、正文松 */
  --sp-1:4px; --sp-2:8px; --sp-3:12px; --sp-4:16px;     /* 4px 基准间距阶 */
  --sp-5:20px; --sp-6:24px; --sp-8:32px;
  --r-sm:7px; --r-md:10px; --r-lg:14px; --r-xl:18px;    /* 内外圆角协调：外>内 */
  --shadow-1:0 1px 2px rgba(15,23,42,.04),0 2px 6px rgba(15,23,42,.03);
  --shadow-2:0 4px 14px rgba(15,23,42,.06);
  --shadow-3:0 12px 32px rgba(15,23,42,.09);            /* 环境色投影，干净透气 */
}
"""

# SVG 的 fill/stroke 是 XML 属性，部分浏览器不解析属性里的 var(--x)。
# 这里从上面唯一的 TOKENS 里把色值解析出来，输出 SVG 前换成字面色值：
# 既保证 Firefox / 老版本也能显示，又不产生第二份颜色表（改色只改 TOKENS）。
SVG_COLORS = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{3,8})\s*;", TOKENS))


def _svg(s):
    return re.sub(r"var\(--([\w-]+)\)",
                  lambda m: SVG_COLORS.get(m.group(1), "#0f8f7e"), s)

# inline 线性图标：统一 24×24、currentColor 描边。替换报告里的 ★ / 装饰符号。
_ICON_PATHS = {
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
    "layers": '<path d="M12 3 3 8l9 5 9-5-9-5Z"/><path d="m3 13 9 5 9-5M3 17.5l9 5 9-5"/>',
    "bookmark": '<path d="M6 4.5h12v16l-6-4-6 4v-16Z"/>',
    "users": '<circle cx="9" cy="8" r="3.2"/><path d="M3.5 20c0-3.2 2.4-5.2 5.5-5.2s5.5 2 5.5 5.2"/><path d="M16 5.2a3.2 3.2 0 0 1 0 6.1M17 14.9c2.2.5 3.5 2.3 3.5 5.1"/>',
    "star": '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1-5.4-2.9-5.4 2.9 1-6.1L3.2 9.5l6.1-.9L12 3Z"/>',
    "poster": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
    "print": '<path d="M7 9V3h10v6M7 18H5a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2h-2"/><path d="M7 15h10v6H7z"/>',
    "spark": '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M5.6 5.6l2.8 2.8M15.6 15.6l2.8 2.8M18.4 5.6l-2.8 2.8M8.4 15.6l-2.8 2.8"/><circle cx="12" cy="12" r="2.4"/>',
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.4"/>',
    "chat": '<path d="M21 12a8 8 0 0 1-8 8H4l1.6-3.2A8 8 0 1 1 21 12Z"/><path d="M8.5 10.5h7M8.5 13.5h4"/>',
}


def icon(name, size=16):
    d = _ICON_PATHS.get(name, "")
    return (f'<svg class="ico" viewBox="0 0 24 24" width="{size}" height="{size}" '
            'fill="none" stroke="currentColor" stroke-width="1.8" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{d}</svg>')


def _e(s):
    """HTML 转义：标题、作者名、用户原话都可能带尖括号。"""
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _num(x, default=0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def _share_pct(x):
    """占比显示：大于 0 但不足 1% 时写「<1%」，不要写成刺眼的「0%」。

    真实数据里 1459 条 / 1257 位作者时，单个作者只占 0.1%，
    用 {:.0f} 会印成「郑州欢迎你 0%」——看着像算错了，其实是四舍五入吞掉了小数。
    """
    x = _num(x)
    if x <= 0:
        return "0%"
    if x < 0.01:
        return "&lt;1%"
    return f"{x*100:.0f}%"


# ---------------------------------------------------------------- 模型给的清单
# 模型对「动作清单」有两种给法：字符串数组，或 [{"action": …, "why": …}]。
# 中文字段名也见过。两种都得认，否则渲染层会把字典原样打出来。
_ACT_KEYS = ("action", "do", "todo", "task", "title", "text", "step",
             "动作", "做什么", "内容", "标题")
_WHY_KEYS = ("why", "reason", "because", "detail", "note",
             "原因", "为什么", "依据", "理由")


def _pick(d, keys):
    for k in keys:
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def norm_plan(plan):
    """把「破壁方案」统一成 [{"action": 做什么, "why": 为什么}]。

    11-19 用户实拍反馈：报告第六节整段显示成 `{'action': '…', 'why': '…'}`。
    原因是模型这次按「动作 + 为什么」的结构给，而渲染层只按字符串处理。
    统一在这里收口，长报告 / 海报 / Word 导出都吃同一份结构，不会再各修一遍。
    """
    out = []
    for it in (plan or []):
        if isinstance(it, dict):
            act = _pick(it, _ACT_KEYS)
            why = _pick(it, _WHY_KEYS)
            if not act:
                # 字段名完全不认识时，按顺序取值兜底，别让条目凭空消失
                vals = [str(v).strip() for v in it.values() if str(v).strip()]
                act = vals[0] if vals else ""
                why = why or (vals[1] if len(vals) > 1 else "")
        else:
            act, why = str(it or "").strip(), ""
        act = re.sub(r"\s+", " ", act).strip()
        why = re.sub(r"\s+", " ", why).strip()
        if act:
            out.append({"action": act, "why": why})
    return out


def norm_lines(items):
    """字符串清单（判据 / 说明）统一成字符串数组，容忍模型给成对象。"""
    out = []
    for it in (items or []):
        if isinstance(it, dict):
            s = _pick(it, _ACT_KEYS) or "；".join(
                str(v).strip() for v in it.values() if str(v).strip())
        else:
            s = str(it or "")
        s = re.sub(r"\s+", " ", s).strip()
        if s:
            out.append(s)
    return out


# ---------------------------------------------------------------- 图 1：24 小时热力条
def hour_heat(ev):
    """一天里你在什么时候刷。数据来源：每条记录的 watched_at 小时字段。

    算法：按小时把记录分桶，柱子高度 = 该小时条数 / 最大小时条数。
    深夜（22:00–04:59）单独用琥珀色，因为时段健康是五维之一。
    """
    counts = ev.get("hour_counts") or {}
    buckets = []
    for h in range(24):
        n = int(_num(counts.get(h, counts.get(str(h), 0))))
        buckets.append(n)
    total = sum(buckets)
    if not total:
        return "", ""
    peak = max(buckets) or 1
    night = sum(buckets[h] for h in [22, 23, 0, 1, 2, 3, 4])
    top_h = max(range(24), key=lambda h: buckets[h])
    bar_w, gap, base_y, max_h = 10.0, 2.2, 72.0, 52.0
    parts = ['<svg viewBox="0 0 300 96" xmlns="http://www.w3.org/2000/svg" '
             'style="width:100%;height:auto" role="img" aria-label="24 小时观看热力条">']
    for h, n in enumerate(buckets):
        x = 6 + h * (bar_w + gap)
        ht = max(2.0, n / peak * max_h) if n else 2.0
        color = "var(--amber)" if h >= 22 or h < 5 else "var(--teal)"
        opacity = "1" if n else ".18"
        parts.append(f'<rect x="{x:.1f}" y="{base_y-ht:.1f}" width="{bar_w}" '
                     f'height="{ht:.1f}" rx="2" fill="{color}" opacity="{opacity}"/>')
    for h, label in ((0, "0"), (6, "6"), (12, "12"), (18, "18"), (23, "24")):
        x = 6 + h * (bar_w + gap) + bar_w / 2
        parts.append(f'<text x="{x:.1f}" y="86" font-size="9" fill="var(--muted-2)" '
                     f'text-anchor="middle">{label}</text>')
    parts.append('<line x1="6" y1="73" x2="296" y2="73" stroke="var(--line)"/>')
    parts.append('</svg>')
    cap = (f'{top_h:02d}:00 前后最密集（{buckets[top_h]} 条）；'
           f'22 点到凌晨 5 点占 {night/total*100:.0f}%（{night} 条）。'
           '同样的内容放到深夜刷，第二天的状态就不一样。')
    return _svg("".join(parts)), cap


# ---------------------------------------------------------------- 图 2：品类占比环形
def category_donut(ev):
    """品类占比。数据来源：每条记录的 category 字段；算法：该类条数 / 总条数。"""
    cats = [(str(k), _num(v)) for k, v in (ev.get("top_categories") or []) if _num(v) > 0]
    if not cats:
        return "", ""
    cats = cats[:5]
    shown = sum(v for _, v in cats)
    rest = max(0.0, 1 - shown)
    if rest > 0.005:
        # 不叫「其他」：那会让人以为又有一类没法归类。这里是 top5 之外的
        # 零散小类合并，如实叫「其余」即可（用户 2026-11-16 要求别再出现「其他」）。
        cats = cats + [("其余", rest)]
    palette = ["var(--teal)", "var(--green)", "var(--amber)", "var(--ink-2)",
               "var(--faint)", "var(--line)"]
    R, C = 42.0, 2 * math.pi * 42.0
    parts = ['<svg viewBox="0 0 300 120" xmlns="http://www.w3.org/2000/svg" '
             'style="width:100%;height:auto" role="img" aria-label="品类占比环形图">',
             '<g transform="rotate(-90 60 60)">']
    acc = 0.0
    for i, (name, ratio) in enumerate(cats):
        seg = max(0.0, ratio) * C
        parts.append(f'<circle cx="60" cy="60" r="{R}" fill="none" '
                     f'stroke="{palette[i % len(palette)]}" stroke-width="15" '
                     f'stroke-dasharray="{seg-1.6:.2f} {C-seg+1.6:.2f}" '
                     f'stroke-dashoffset="{-acc:.2f}"/>')
        acc += seg
    parts.append('</g>')
    parts.append(f'<text x="60" y="57" font-size="21" font-weight="700" fill="var(--ink)" '
                 f'text-anchor="middle">{cats[0][1]*100:.0f}%</text>')
    parts.append('<text x="60" y="72" font-size="9" fill="var(--muted-2)" '
                 'text-anchor="middle">最大品类</text>')
    for i, (name, ratio) in enumerate(cats[:5]):
        y = 20 + i * 19
        parts.append(f'<rect x="132" y="{y-9}" width="10" height="10" rx="2" '
                     f'fill="{palette[i % len(palette)]}"/>')
        parts.append(f'<text x="148" y="{y}" font-size="10.5" fill="var(--body)">{_e(name[:7])}</text>')
        parts.append(f'<text x="294" y="{y}" font-size="10.5" font-weight="700" '
                     f'fill="var(--muted)" text-anchor="end">{ratio*100:.0f}%</text>')
    parts.append('</svg>')
    top3 = sum(v for _, v in cats[:3])
    cap = (f'最多的「{_e(cats[0][0])}」占 {cats[0][1]*100:.0f}%，'
           f'前三品类合计 {top3*100:.0f}%。'
           + ("品类高度集中，破茧的第一步不是戒掉它，是给另一类留一个固定位置。"
              if top3 >= 0.75 else "品类还算分得开，值得保住这个宽度。"))
    return _svg("".join(parts)), cap


# ---------------------------------------------------------------- 图 3：收藏漏斗
def fav_funnel(ev):
    """收藏兑现率。数据来源：收藏夹条目 vs 观看历史标题比对；
    算法：收藏标题从未出现在观看记录 = 一直没点开。与报告「收藏夹」段同一口径。
    """
    fv = ev.get("fav_layer") or {}
    n = int(_num(fv.get("n", ev.get("saved_count", 0))))
    unwatched = int(_num(fv.get("unwatched_n", ev.get("fav_unwatched_count", 0))))
    if n < 3:
        return "", ""
    unwatched = min(unwatched, n)
    read = n - unwatched
    rows = [("存进收藏夹", n, "var(--ink-2)"),
            ("后来真的看过", read, "var(--teal)"),
            ("一直没点开", unwatched, "var(--amber)")]
    parts = ['<svg viewBox="0 0 300 120" xmlns="http://www.w3.org/2000/svg" '
             'style="width:100%;height:auto" role="img" aria-label="收藏兑现漏斗">']
    for i, (label, val, color) in enumerate(rows):
        y = 14 + i * 36
        w = max(3.0, val / n * 168)
        parts.append(f'<text x="4" y="{y+10}" font-size="10.5" fill="var(--body)">{label}</text>')
        parts.append(f'<rect x="112" y="{y}" width="{w:.1f}" height="17" rx="4" fill="{color}"/>')
        parts.append(f'<text x="294" y="{y+13}" font-size="11" font-weight="700" '
                     f'fill="var(--muted)" text-anchor="end">{val} 条</text>')
    parts.append('</svg>')
    pct = unwatched / n * 100
    cap = (f'你亲手存了 {n} 条，其中 {unwatched} 条（{pct:.0f}%）从没进过观看记录。'
           '这不是算法塞给你的，是你自己挑的清单——也是最便宜的破茧入口。'
           if unwatched else f'你存了 {n} 条，都看过了，收藏夹更像书签而不是欠账。')
    return _svg("".join(parts)), cap


# ---------------------------------------------------------------- 图 4：作者集中度
def author_bars(ev):
    """谁在给你供内容。数据来源：每条记录的 author 字段；
    算法：前 3 位作者条数合计 / 总条数，其余全部归入「其他人」。
    """
    ratio = _num(ev.get("top3_author_ratio", 0))
    authors = ev.get("top_authors") or []
    n_authors = int(_num(ev.get("author_count", 0)))
    if ratio <= 0 and not authors:
        return "", ""
    parts = ['<svg viewBox="0 0 300 120" xmlns="http://www.w3.org/2000/svg" '
             'style="width:100%;height:auto" role="img" aria-label="作者集中度">',
             f'<rect x="4" y="10" width="{292*ratio:.1f}" height="17" rx="4" fill="var(--teal)"/>']
    if ratio < 1:
        parts.append(f'<rect x="{4+292*ratio:.1f}" y="10" width="{292*(1-ratio):.1f}" '
                     'height="17" rx="4" fill="var(--line)"/>')
    parts.append(f'<text x="4" y="41" font-size="10" fill="var(--muted-2)">前 3 位 {_share_pct(ratio)}</text>')
    parts.append(f'<text x="296" y="41" font-size="10" fill="var(--muted-2)" '
                 f'text-anchor="end">其他人 {_share_pct(1-ratio)}</text>')
    for i, a in enumerate(authors[:3]):
        name = _e(str(a[0])[:8])
        r = _num(a[2]) if len(a) > 2 else 0
        y = 58 + i * 21
        parts.append(f'<text x="4" y="{y+9}" font-size="10" fill="var(--body)">{name}</text>')
        parts.append(f'<rect x="96" y="{y}" width="{max(2,180*min(r,1)):.1f}" height="11" rx="3" '
                     'fill="var(--green)" opacity=".75"/>')
        parts.append(f'<text x="296" y="{y+10}" font-size="10" font-weight="700" '
                     f'fill="var(--muted)" text-anchor="end">{_share_pct(r)}</text>')
    parts.append('</svg>')
    # 前 3 位加起来都不到 5% 时，「集中度」这个词就用错了——这是极度分散，
    # 直接说清楚，比印一行「前 3 位 1%」再让用户自己猜靠谱得多。
    if ratio < 0.05 and n_authors >= 20:
        cap = (f'你看过 {n_authors} 位创作者，前 3 位加起来还不到 5%'
               f'——没有人能代表你的口味，你是在一片一片地逛。'
               '这种时候「固定看某几个人」不是问题，问题是没有一条能走深的主线。')
    else:
        cap = (f'前 3 位创作者供了你 {_share_pct(ratio)} 的观看，'
               f'你一共看过 {n_authors} 位。'
               + ("换一个人试一次，比换整个品类容易得多，效果也最直接。"
                  if ratio >= 0.6 else "供血的人不算少，宽度值得保住。"))
    return _svg("".join(parts)), cap


_VIZ = [
    ("clock", "你一天里什么时候在看", "按记录时间逐小时计数 · 深夜段单独标色", hour_heat),
    ("layers", "时间都分给了哪几类", "按 category 字段计数占比 · 最多显示 5 类", category_donut),
    ("bookmark", "存了的东西，后来看了吗", "收藏夹标题与观看历史比对 · 与第四段同口径", fav_funnel),
    ("users", "到底是谁在给你供内容", "按 author 字段计数 · 前 3 位合计占比", author_bars),
]


def viz_section(ev):
    """四张图拼成 2×2 图组；没有证据数据时整段不出现，不画空图充数。"""
    ev = ev or {}
    cards = []
    for ico, title, source, fn in _VIZ:
        try:
            svg, cap = fn(ev)
        except Exception:
            svg, cap = "", ""
        if not svg:
            continue
        cards.append(
            '<div class="viz-card"><div class="viz-h">' + icon(ico, 15)
            + f'<span>{title}</span></div><div class="viz-svg">{svg}</div>'
            + f'<div class="viz-cap">{cap}</div>'
            + f'<div class="viz-src">数据口径：{source}</div></div>'
        )
    if not cards:
        return ""
    return ('<h4 class="viz-title">数据切片：四张图看懂这份记录</h4>'
            '<div class="viz-note">下面每张图都由你这次导入的记录实时算出，换一批记录重跑，'
            '形状和数字都会跟着变；点开长报告看完整解读。</div>'
            + '<div class="viz-grid">' + "".join(cards) + "</div>")


# ---------------------------------------------------------------- A4 摘要海报
POSTER_CSS = """
*{box-sizing:border-box}
body{font-family:"PingFang SC","Microsoft YaHei",sans-serif;margin:0;background:#e9edf2;color:var(--ink)}
.poster{width:210mm;height:297mm;margin:0 auto;background:var(--card);
  padding:15mm 15mm 11mm;display:flex;flex-direction:column;position:relative;
  overflow:hidden;box-shadow:0 12px 40px rgba(15,23,42,.16)}
.p-top{display:flex;justify-content:space-between;align-items:center;
  font-size:10.5px;letter-spacing:.6px;color:var(--muted-2);border-bottom:1px solid var(--line);padding-bottom:7px}
.p-badge{background:var(--surface);border:1px solid var(--line);border-radius:99em;padding:3px 10px;color:var(--teal)}
.p-hero{background:linear-gradient(135deg,var(--ink),var(--ink-2));color:var(--on-dark-2);
  border-radius:var(--r-lg);padding:13mm 12mm;margin-top:9mm;position:relative}
.p-kicker{font-size:11px;color:var(--mint);letter-spacing:1.2px;margin-bottom:5px}
.p-type{font-size:31px;font-weight:800;line-height:1.25;margin:0 0 6px}
.p-fact{font-size:13.5px;line-height:1.85;color:var(--on-dark);margin:0;max-width:118mm}
.p-score{position:absolute;right:12mm;top:12mm;text-align:center}
.p-score b{display:block;font-size:46px;line-height:1;color:var(--mint);font-variant-numeric:tabular-nums}
.p-score span{font-size:10.5px;color:var(--on-dark)}
.p-grade{display:inline-block;margin-top:7px;font-size:11px;border:1px solid rgba(110,231,183,.5);
  color:var(--mint);border-radius:99em;padding:2px 9px}
.p-sec{margin-top:8mm}
.p-h{font-size:12px;font-weight:700;color:var(--teal);letter-spacing:.5px;
  display:flex;align-items:center;gap:6px;margin-bottom:5px}
.p-dims{display:flex;flex-direction:column;gap:5px}
.p-dim{display:flex;align-items:center;gap:8px;font-size:11.5px;color:var(--body)}
.p-dim i{width:56px;font-style:normal;color:var(--muted)}
.p-track{flex:1;height:7px;border-radius:99px;background:var(--line);overflow:hidden}
.p-track em{display:block;height:100%;border-radius:99px;background:var(--teal);font-style:normal}
.p-track em.warn{background:var(--amber)}
.p-dim b{width:34px;text-align:right;font-variant-numeric:tabular-nums;color:var(--ink)}
.p-worst{display:flex;gap:10px;align-items:flex-start;background:#fffbeb;border:1px solid #fde68a;
  border-radius:var(--r);padding:9px 12px;font-size:12px;color:#78350f;line-height:1.7}
.p-worst b{color:var(--amber-ink)}
.p-todo{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px}
.p-todo li{display:flex;gap:9px;align-items:flex-start;font-size:12px;color:var(--body);line-height:1.65}
.p-todo span{flex:none;width:18px;height:18px;border-radius:50%;background:var(--teal);color:#fff;
  font-size:10px;font-weight:700;text-align:center;line-height:18px}
.p-charts{display:flex;gap:10px}
.p-chart{flex:1;min-width:0;border:1px solid var(--line);border-radius:var(--r);
  padding:8px 9px;background:var(--surface)}
.p-chart-t{font-size:10.5px;font-weight:700;color:var(--muted);margin-bottom:4px}
.p-chart svg{display:block}
.p-chart-note{font-size:9.5px;color:var(--faint);margin-top:5px;line-height:1.6}
.p-foot{margin-top:auto;padding-top:8px;border-top:1px solid var(--line);
  font-size:9.5px;color:var(--muted-2);line-height:1.7}
.p-foot b{color:var(--teal)}
.p-tools{position:fixed;right:14px;top:14px;display:flex;gap:8px;z-index:5}
.p-btn{font:inherit;font-size:12px;border:1px solid var(--line);background:#fff;color:var(--teal);
  border-radius:8px;padding:7px 12px;cursor:pointer;box-shadow:0 3px 10px rgba(15,23,42,.1)}
.p-btn:hover{border-color:var(--teal)}
@page{size:A4 portrait;margin:0}
@media print{
  html,body{background:#fff!important;width:210mm;height:297mm;
    margin:0!important;padding:0!important;overflow:hidden!important}
  /* 297mm 正好等于纸高时，Chrome 会因亚像素舍入多吐一张空白页；
     留 0.4mm 余量 + 禁止内部断页，保证 Ctrl+P 永远恰好一页。 */
  .poster{width:210mm;height:296.6mm;margin:0;box-shadow:none;
    break-inside:avoid;page-break-inside:avoid}
  .p-tools{display:none!important}
  *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
}
@media (max-width:760px){
  body{background:#fff}
  .poster{width:100%;height:auto;min-height:100vh;box-shadow:none;padding:18px 16px}
  .p-hero{padding:20px 16px}
  .p-score{position:static;text-align:left;margin-top:10px}
  .p-score b{font-size:34px}
  .p-type{font-size:24px}
  .p-fact{max-width:none}
  .p-charts{flex-direction:column}
  .p-tools{position:static;justify-content:flex-end;margin:10px 0 0}
}
"""


def poster_html(grade="", score=0, vals=None, worst_i=0, worst_talk="",
                psych_parts=None, ev=None, plan=None, fact="", window="",
                ident="匿名", date_str="", src_line="", report_file=""):
    """生成一页 A4 竖版摘要海报（独立 HTML，Ctrl+P 即可存 PDF）。

    数字全部来自长报告 _build_html 的同一组计算结果，不重新算一遍，
    所以「海报与长报告完全一致」是结构保证的，不靠人工核对。
    """
    ev = ev or {}
    psych_parts = psych_parts or {}
    vals = vals or [0] * len(DIMS)
    # 海报只留「做什么」：一页纸放不下「为什么」，那条留给长报告第六节。
    plan = [p["action"] for p in norm_plan(plan)][:3]
    ctype = _e(psych_parts.get("TYPE") or grade or "信息体检")
    fact_show = _e(fact or psych_parts.get("FINDING") or "")
    window = _e(window)
    dim_rows = ""
    for i, label in enumerate(DIMS):
        v = vals[i] if i < len(vals) else 0
        pct = round(v * 100)
        dim_rows += (f'<div class="p-dim"><i>{label}</i>'
                     f'<div class="p-track"><em class="{"warn" if i == worst_i else ""}" '
                     f'style="width:{pct}%"></em></div><b>{pct}%</b></div>')
    worst_label = DIMS[worst_i] if 0 <= worst_i < len(DIMS) else "最短板"
    worst_pct = round((vals[worst_i] if 0 <= worst_i < len(vals) else 0) * 100)
    todo = "".join(f'<li><span>{i+1}</span><div>{_e(p[:78])}</div></li>'
                   for i, p in enumerate(plan)) or '<li><span>1</span><div>今晚先挑一条没看过的品类，看满 10 分钟。</div></li>'
    # 海报下半页原本空着近一半：放两张同一份数据的小图，既是「图文修饰」，
    # 也把「图形随数据变化、不是固定贴图」直接摆到答辩材料上。
    mini = ""
    if ev:
        tiles = []
        for svg, title in ((hour_heat(ev)[0], "一天里什么时候在看"),
                           (category_donut(ev)[0], "时间分给了哪几类")):
            if svg:
                tiles.append(f'<div class="p-chart"><div class="p-chart-t">{title}</div>{svg}</div>')
        if tiles:
            mini = ('<div class="p-sec"><div class="p-h">' + icon("layers", 14)
                    + ' 这份记录的两个切片</div><div class="p-charts">'
                    + "".join(tiles) + '</div><div class="p-chart-note">'
                    '左图按观看时间逐小时计数（深夜段用琥珀色）；右图按分类计数占比。'
                    '两图都由本次记录实时算出，换一批数据形状就会变。</div></div>')
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>信息营养体检 · 一页摘要</title>
<style>{TOKENS}{POSTER_CSS}</style></head>
<body>
<div class="p-tools no-print">
  <button class="p-btn" onclick="window.print()">{icon("print", 13)} 打印 / 存 PDF</button>
</div>
<div class="poster">
  <div class="p-top"><span>VIEWSPROUTER · 信息营养体检</span><span class="p-badge">{window or "本次检测"}</span></div>
  <div class="p-hero">
    <div class="p-kicker">你的茧型</div>
    <h1 class="p-type">{ctype}</h1>
    <p class="p-fact">{fact_show}</p>
    <div class="p-score"><b>{score}</b><span>分 / 100</span><div class="p-grade">{_e(grade)}</div></div>
  </div>

  <div class="p-sec">
    <div class="p-h">{icon("spark", 14)} 五个健康分</div>
    <div class="p-dims">{dim_rows}</div>
  </div>

  <div class="p-sec">
    <div class="p-h">{icon("target", 14)} 最该先补的一项</div>
    <div class="p-worst"><b>{worst_label} {worst_pct}%</b>
      <span>{_e(worst_talk)}。分数是「均值 × 0.7 + 最短板 × 0.3」，任一维塌陷都不会被平均数盖过去。</span></div>
  </div>

  <div class="p-sec">
    <div class="p-h">{icon("poster", 14)} 今晚就能做的三件事</div>
    <ul class="p-todo">{todo}</ul>
  </div>

  {mini}

  <div class="p-foot">
    <b>受访人 {_e(ident)}</b> ｜ 生成于 {_e(date_str)} ｜ {_e(src_line)}<br>
    数据由 Agent 结合你的观看记录与当下热点自动生成；本页是长报告的一页摘要，完整证据与关键词资源池请看 <b>{_e(report_file)}</b>。
  </div>
</div>
</body></html>"""
