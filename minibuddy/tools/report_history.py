"""report_history：同一条对话里的历次体检快照，画成可点开的时间轴。

和 cocoon_progress 的区别（两者并存，互不替换）：
  · cocoon_progress 只比「上一份 vs 这一份」，快照写在工作区根，是全局的；
  · report_history 存**这条对话自己的全部历史**，落在 sessions/<sid>/ 下，
    点时间轴节点能打开当时那份报告。新对话开局就是空的，不会看到别人的历史。

为什么不用模型算这条：分数变化/节点链接都是确定性数据，交给模型会飘。
"""
import datetime
import json
import os
import re

MAX = 40
NAME = "report_history.json"
_SID_OK = re.compile(r"[^A-Za-z0-9_-]")


def folder(workspace, session_id=None):
    """历史文件所在目录：与 app.py::session_dir 的 sessions/<sid> 规则一致。

    default 会话留在 workspace 根，保持老脚本/老测试的行为不变。
    """
    sid = _SID_OK.sub("", str(session_id or ""))[:64] or "default"
    return os.path.join(workspace or "", "sessions", sid) if sid != "default" else (workspace or "")


def load(workspace, session_id=None):
    p = os.path.join(folder(workspace, session_id), NAME)
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def save(workspace, session_id, snap):
    """追加一条；同 rid 覆盖（同一份报告重开不产生两个节点）。失败不影响报告。"""
    try:
        d = folder(workspace, session_id)
        os.makedirs(d, exist_ok=True)
        items = [x for x in load(workspace, session_id) if x.get("rid") != snap.get("rid")]
        items.append(snap)
        items = items[-MAX:]
        p = os.path.join(d, NAME)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
        return True
    except (OSError, TypeError, ValueError):
        return False


def snapshot(rid, metrics, grade="", score=0):
    from .make_chart import DIMS, health_values
    vals = health_values(metrics or {})
    return {
        "rid": str(rid or ""),
        "at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "grade": grade or "",
        "score": int(score or 0),
        "total": int((metrics or {}).get("total", 0) or 0),
        "vals": {k: round(float(v), 3) for k, v in zip(DIMS, vals)},
    }


def _esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt.")
            .replace(">", "&gt;").replace('"', "&quot;"))


def timeline_html(items, cur_rid=""):
    """时间轴卡：分数折线 + 每个节点可点开那份报告。

    链接是相对路径 `<rid>.html`：报告经 /api/artifact/ 提供时同目录可直接打开，
    用户把整份报告另存后，旧报告在同目录里也还能点。
    """
    items = [x for x in (items or []) if isinstance(x, dict) and x.get("rid")]
    if not items:
        return ""
    pts, dots, labels = [], [], []
    n = max(1, len(items) - 1)
    W = 560
    for i, it in enumerate(items):
        x = 16 + (W - 32) * i / n
        sc = max(0, min(100, float(it.get("score") or 0)))
        y = 74 - sc * 0.52
        pts.append(f"{x:.1f},{y:.1f}")
        cur = " cur" if it.get("rid") == cur_rid else ""
        dots.append(
            f'<a class="tl-dot{cur}" href="{_esc(it["rid"])}.html" '
            f'title="{_esc(it.get("at",""))} · {_esc(it.get("grade",""))} · {int(sc)} 分" '
            f'style="left:{x/560*100:.2f}%;top:{y/92*100:.2f}%">{int(sc)}</a>')
        labels.append(
            f'<a class="tl-label{cur}" href="{_esc(it["rid"])}.html">'
            f'{_esc(str(it.get("at") or "")[5:])}</a>')
    line = ""
    if len(pts) >= 2:
        line = (f'<polyline points="{" ".join(pts)}" fill="none" '
                'stroke="var(--teal,#0d9488)" stroke-width="2.5" '
                'stroke-linejoin="round"/>')
    first, last = items[0], items[-1]
    delta = int(last.get("score") or 0) - int(first.get("score") or 0)
    trend = (f'比第一次 {"+" if delta > 0 else ""}{delta} 分' if delta else "和第一次持平")
    # 五维变化：只显示变化最大的一个维度，避免把卡片堆成第二张雷达图
    dim = ""
    if len(items) >= 2:
        a, b = (items[0].get("vals") or {}), (items[-1].get("vals") or {})
        ds = [(k, float(b[k]) - float(a[k])) for k in b if k in a]
        if ds:
            k, v = max(ds, key=lambda kv: abs(kv[1]))
            if abs(v) >= 0.01:
                dim = (f'　{_esc(k)} {"+" if v > 0 else ""}{round(v*100)}%')
    return (
        '<div class="tl-card">'
        '<div class="tl-head">历次体检档案'
        f'<span>{len(items)} 份 · {_esc(trend)}{_esc(dim)}</span></div>'
        f'<div class="tl-plot">{line}{"".join(dots)}</div>'
        f'<div class="tl-labels">{"".join(labels)}</div>'
        '<div class="tl-foot">点分数或日期打开当时那份报告；每次检测只记自己这条对话的</div>'
        '</div>')


CSS = """
.tl-card{margin:14px 0 22px;padding:14px 16px 12px;border-radius:12px;
  background:var(--card,#fff);border:1px solid var(--line,#e5e7eb)}
.tl-head{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;
  font-size:13.5px;font-weight:700;color:var(--ink,#1f2937)}
.tl-head span{font-size:11.5px;font-weight:400;color:var(--muted,#7a8699)}
.tl-plot{position:relative;height:92px;margin:10px 0 2px;
  border-bottom:1px solid var(--line,#e5e7eb)}
.tl-plot svg{width:100%;height:100%}
.tl-dot{position:absolute;transform:translate(-50%,-50%);min-width:26px;height:22px;
  padding:0 4px;border-radius:11px;background:#fff;border:2px solid var(--teal,#0d9488);
  color:var(--teal,#0d9488);font-size:11px;font-weight:700;text-decoration:none;
  display:flex;align-items:center;justify-content:center}
.tl-dot.cur{background:var(--teal,#0d9488);color:#fff}
.tl-labels{display:flex;justify-content:space-between;margin-top:5px}
.tl-label{font-size:11px;color:var(--muted,#7a8699);text-decoration:none}
.tl-label.cur{color:var(--teal,#0d9488);font-weight:700}
.tl-foot{font-size:10.5px;color:var(--muted,#7a8699);margin-top:8px}
@media print{.tl-card{break-inside:avoid}}
"""
