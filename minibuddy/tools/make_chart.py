"""make_chart：生成五维健康分雷达图 SVG（内联，不依赖网络）。覆盖「出成品」类。"""
import math
from .base import Tool

DIMS = ["视野广度", "内容多样", "作者多元", "时段健康", "连刷克制"]
# 说明：原「学习完成（完播率）」已删除——B站/抖音的历史接口都不保证给出可靠观看进度，
# 用它判定「看完」会得出全 0% 这类失真结论。
# 2026-11-16 原「收藏克制 = 1 - 收藏率」也已删除：抖音历史根本没有收藏字段，
# save_rate 恒为 0，于是收藏克制恒等于 100%——一个采集不到收藏的人反而拿满分，是假分数。
# 改成「连刷克制」= 1 - 连刷占比，只需要作者字段 + 记录顺序，两种数据源都稳定拿到。
# 雷达图五维统一为「分数越高越健康」，所以这里存的是克制分（越低=被钩得越厉害）。

STREAK_FULL = 8   # 连续刷同一个作者达到 8 条，视为被完全钩住（连刷克制 0 分）


def streak_health(n):
    """把「最长连续同作者条数」翻成 0-1 健康分。
    用绝对条数做饱和归一化，不用「占总数比例」——比例会让样本小的人
    随便连刷 2 条就掉到很低，样本大的反而怎么刷都高分，没法横向比较。
    n<=0 时给 1 分（没数据不扣分），避免把整份报告拖成失衡。
    """
    try:
        n = int(n or 0)
    except (TypeError, ValueError):
        n = 0
    if n <= 0:
        return 1.0
    return round(max(0.0, 1.0 - n / STREAK_FULL), 3)


def health_values(metrics):
    m = metrics
    return [
        m.get("entropy", 0),
        m.get("diversity", 0),
        1 - m.get("repeat_rate", 0),
        1 - m.get("night_ratio", 0),
        streak_health(m.get("streak_best", 0)),
    ]


class MakeChart(Tool):
    name = "make_chart"
    display_name = "雷达图"
    category = "生成"
    description = "把五维信息营养指标可视化为 SVG 雷达图"
    parameters = {
        "metrics": {"type": "object", "description": "五维指标 dict"},
    }

    def run(self, metrics=None, **_):
        metrics = metrics or {}
        svg = radar_svg(metrics)
        return {
            "ok": True,
            "summary": "雷达图 SVG 已生成",
            "data": {"svg": svg, "dims": DIMS, "values": health_values(metrics)},
            "artifacts": [],
        }


def radar_svg(metrics, size=240):
    # 雷达图上的标签只能两个字的宽度：外侧顶点在画布边上，
    # 四字标签会有一半画到 viewBox 外面——之前报告里「时段健康」被裁掉过。
    # 表格和结论里仍然用全名，这里只是一张图。
    short = {"视野广度": "视野", "内容多样": "多样", "作者多元": "作者",
             "时段健康": "时段", "连刷克制": "连刷"}
    vb_w = size
    vb_h = size + 36
    R = size * 0.335
    cx = vb_w / 2
    cy = vb_h / 2 - 4
    n = len(DIMS)
    pts = []
    for i in range(n):
        a = -math.pi / 2 + (i * 2 * math.pi) / n
        pts.append((cx + R * math.cos(a), cy + R * math.sin(a)))

    vals = health_values(metrics)
    avg = sum(vals) / len(vals) if vals else 0
    # 与报告判定保持一致：存在明显短板时不用「健康」配色
    good = avg > 0.6 and min(vals) >= 0.35
    fill = "#34d399" if good else "#f59e0b"
    fill_soft = "rgba(52,211,153,0.28)" if good else "rgba(245,158,11,0.28)"
    grid_color = "#d9e9e0" if good else "#eee0cc"

    parts = [f'<svg viewBox="0 0 {vb_w} {vb_h}" xmlns="http://www.w3.org/2000/svg" style="width:{size-14}px">']
    for ratio in [0.25, 0.5, 0.75, 1]:
        poly = " ".join(f"{cx+(x-cx)*ratio},{cy+(y-cy)*ratio}" for x, y in pts)
        parts.append(f'<polygon points="{poly}" fill="none" stroke="{grid_color}" stroke-width="1"/>')
    for x, y in pts:
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{x}" y2="{y}" stroke="{grid_color}" stroke-width="1"/>')
    for i, (x, y) in enumerate(pts):
        lx = cx + (x - cx) * 1.14
        ly = cy + (y - cy) * 1.14
        anchor = "end" if lx < cx - 6 else ("start" if lx > cx + 6 else "middle")
        parts.append(f'<text x="{lx}" y="{ly}" font-size="9.5" fill="#6b7280" text-anchor="{anchor}" dominant-baseline="middle">{short.get(DIMS[i], DIMS[i])}</text>')
    data_pts = " ".join(f"{cx+(pts[i][0]-cx)*vals[i]*0.94},{cy+(pts[i][1]-cy)*vals[i]*0.94}" for i in range(n))
    parts.append(f'<polygon points="{data_pts}" fill="{fill_soft}" stroke="{fill}" stroke-width="2"/>')
    parts.append("</svg>")
    return "".join(parts)