"""cocoon_progress：存每次检测的画像快照，并与上一份可比快照做前后对照。

纯规则计算，不调大模型——「多出几个新入口」这种数字必须每次都算得一样，
不能让模型自由发挥。三种状态：
  baseline  只有一份报告，没有可比的上一份
  compare   有两份，正常对照
  mismatch  有两份但采集天数不同，给出提示而不是硬比
"""
import datetime
import json
import os

SNAP_NAME = "cocoon_timeline.json"
MAX_SNAPS = 40


def _words(ev):
    """从画像里抽「入口词」：主题簇名 + 品类。
    新入口 = 这次有、上次快照里从没出现过的词。用集合而非占比，
    因为占比会被采集天数、平台差异带偏，词的有无才是硬证据。

    2026-11-16：不再收 title_keywords。它是从标题切出的高频片段，
    会混进「就这个第」「格爽」这种碎片，用户看到「多看见了格爽」会一头雾水。
    主题簇名来自标题主干、品类来自分区，都是能读的类目级入口，宁可少报也不报碎片。
    """
    out = set()
    for c in (ev.get("topic_clusters") or [])[:6]:
        n = _clean(c.get("name") if isinstance(c, dict) else c)
        if n:
            out.add(n)
    for c in (ev.get("top_categories") or [])[:8]:
        n = _clean(c[0] if isinstance(c, (list, tuple)) and c else c)
        if n:
            out.add(n)
    return out


def _clean(v):
    """洗成一个能当入口展示的词：纯数字、带方括号、单字都不要。"""
    s = str(v or "").strip()
    if len(s) < 2 or s.isdigit() or "[" in s or "]" in s:
        return ""
    return s


def _days(m, ev):
    """采集跨度：优先用引擎的 days_span，退回 evidence 的。"""
    for src in (m, ev):
        d = src.get("days_span") if src else 0
        try:
            d = int(d or 0)
        except (TypeError, ValueError):
            d = 0
        if d > 0:
            return d
    return 0


def make_snapshot(rid, m, ev, grade="", score=0):
    """生成一条可存的快照。字段保持精简，一份几 KB。"""
    from .make_chart import DIMS, health_values
    vals = health_values(m or {})
    return {
        "rid": rid,
        "at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "days": _days(m, ev),
        "grade": grade,
        "score": score,
        "total": (ev or {}).get("total") or (m or {}).get("total", 0),
        "vals": {name: round(v, 3) for name, v in zip(DIMS, vals)},
        "words": sorted(_words(ev or {})),
        "top_clusters": [c.get("name") for c in (ev or {}).get("topic_clusters", [])[:3] if c.get("name")],
    }


def load(workspace):
    p = os.path.join(workspace or "", SNAP_NAME)
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def save(workspace, snap):
    """追加一条快照；同 rid 覆盖，最多留 MAX_SNAPS 条。失败不影响报告。"""
    try:
        os.makedirs(workspace, exist_ok=True)
        items = [x for x in load(workspace) if x.get("rid") != snap.get("rid")]
        items.append(snap)
        items = items[-MAX_SNAPS:]
        p = os.path.join(workspace, SNAP_NAME)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
        return True
    except (OSError, TypeError, ValueError):
        return False


def compare(workspace, cur, prev=None):
    """把当前快照与上一条快照对照。prev 可显式传入，否则取列表倒数第二条。"""
    items = load(workspace)
    if prev is None:
        prev = items[-1] if items else None
    if not prev:
        return {"state": "baseline", "new_count": 0, "new_words": [],
                "delta": {}, "prev": None, "days_gap": 0}

    cur_words = set(cur.get("words") or [])
    old_words = set(prev.get("words") or [])
    new_words = sorted(cur_words - old_words)
    gone_words = sorted(old_words - cur_words)

    delta = {}
    for k, v in (cur.get("vals") or {}).items():
        if k in (prev.get("vals") or {}):
            delta[k] = round(float(v) - float(prev["vals"][k]), 3)

    d_cur = cur.get("days") or 0
    d_old = prev.get("days") or 0
    gap = abs(d_cur - d_old)
    state = "mismatch" if d_cur and d_old and gap >= 7 else "compare"

    return {
        "state": state,
        "new_count": len(new_words),
        "new_words": new_words[:8],
        "gone_words": gone_words[:4],
        "delta": delta,
        "prev": {"rid": prev.get("rid"), "at": prev.get("at"),
                 "days": d_old, "grade": prev.get("grade", "")},
        "cur_days": d_cur,
        "days_gap": gap,
    }


def talk(cmp):
    """给对话里那一句话。不用模型，避免说法飘。"""
    st = cmp.get("state")
    if st == "baseline":
        return "这是你的第一份基线，下次检测后就能看到茧房前后对照。"
    n = cmp.get("new_count", 0)
    if st == "mismatch":
        return (f"这次采了 {cmp.get('cur_days')} 天、上次 {cmp['prev'].get('days')} 天，"
                f"范围不同只能粗略看：出现 {n} 个上次没有的入口。")
    if n <= 0:
        return "这次没有出现新的入口，看看下面的对照细节，下一步可以挑一个没碰过的方向。"
    words = "、".join(cmp.get("new_words") or [])[:40]
    return f"这次比上次多了 {n} 个原来没有的入口：{words}。"


def card_html(cmp):
    """报告里的对照卡。红=上次、绿=这次新增；复用报告现有配色变量。"""
    if not cmp:
        return ""
    st = cmp.get("state")
    if st == "baseline":
        return ('<div class="progress-card baseline">'
                '<div class="pc-kicker">破茧进度</div>'
                '<div class="pc-big">这是你的第一份基线</div>'
                '<div class="pc-sub">下次再检测一次，就能看到茧房前后对照——'
                '多了几个原来没有的入口。</div></div>')

    n = cmp.get("new_count", 0)
    prev = cmp.get("prev") or {}
    if st == "mismatch":
        tip = (f"上次采了 {prev.get('days', 0)} 天、这次 {cmp.get('cur_days', 0)} 天，"
               "范围差太多，下面的数字只能粗略参考。")
    else:
        tip = f"对照 {prev.get('at') or '上次'} 那份（{prev.get('rid', '')}）"

    words = cmp.get("new_words") or []
    chips = "".join(f'<span class="pc-chip">{_esc(w)}</span>' for w in words) or \
            '<span class="pc-none">这次没有新入口</span>'

    # 只挑变化最大的两个维度写出来，别把五个维度全堆上
    ds = sorted((cmp.get("delta") or {}).items(), key=lambda kv: abs(kv[1]), reverse=True)[:2]
    dline = "　".join(
        f'{_esc(k)} {"+" if v > 0 else ""}{round(v*100)}%'
        for k, v in ds if abs(v) >= 0.01
    )
    return ('<div class="progress-card">'
            '<div class="pc-kicker">破茧进度 · 和上次对照</div>'
            f'<div class="pc-big">多看见了 <b>{n}</b> 个新入口</div>'
            f'<div class="pc-chips">{chips}</div>'
            f'<div class="pc-sub">{_esc(tip)}</div>'
            + (f'<div class="pc-delta">{_esc(dline)}</div>' if dline else '')
            + '</div>')


def _esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


PROGRESS_CSS = """
.progress-card{margin:18px 0;padding:18px 20px;border-radius:12px;
  background:var(--card,#fff);border:1px solid var(--line,#e5e7eb)}
.progress-card.baseline{background:#f8fafc}
.pc-kicker{font-size:12px;letter-spacing:.08em;color:var(--muted,#64748b)}
.pc-big{font-size:22px;font-weight:600;color:#0f6e56;margin:8px 0 12px}
.pc-big b{font-size:28px}
.progress-card.baseline .pc-big{color:#334155;font-size:19px}
.pc-chips{display:flex;flex-wrap:wrap;gap:6px;margin:4px 0 10px}
.pc-chip{display:inline-block;padding:3px 10px;border-radius:999px;font-size:12px;
  background:#e1f5ee;color:#085041}
.pc-none{font-size:12px;color:var(--muted,#64748b)}
.pc-sub{font-size:12.5px;color:var(--muted,#64748b)}
.pc-delta{font-size:12.5px;color:#334155;margin-top:6px}
@media print{.progress-card{break-inside:avoid}}
"""
