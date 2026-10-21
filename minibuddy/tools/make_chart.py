"""make_chart：生成六维健康分雷达图 SVG（内联，不依赖网络）。覆盖「出成品」类。"""
import math
from .base import Tool

DIMS = ["视野广度", "内容多样", "作者多元", "时段健康", "学习完成", "收藏克制"]


def health_values(metrics):
    m = metrics
    return [
        m.get("entropy", 0),
        m.get("diversity", 0),
        1 - m.get("repeat_rate", 0),
        1 - m.get("night_ratio", 0),
        m.get("finish_rate", 0),
        1 - m.get("save_watch_gap", 0),
    ]


class MakeChart(Tool):
    name = "make_chart"
    description = "把六维信息营养指标可视化为 SVG 雷达图"
    parameters = {
        "metrics": {"type": "object", "description": "六维指标 dict"},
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
    vb_w = size
    vb_h = size + 36
    R = size * 0.335
    cx = vb_w / 2
    cy = vb_h / 2 - 4
    n = 6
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
        parts.append(f'<text x="{lx}" y="{ly}" font-size="9.5" fill="#6b7280" text-anchor="{anchor}" dominant-baseline="middle">{DIMS[i]}</text>')
    data_pts = " ".join(f"{cx+(pts[i][0]-cx)*vals[i]*0.94},{cy+(pts[i][1]-cy)*vals[i]*0.94}" for i in range(n))
    parts.append(f'<polygon points="{data_pts}" fill="{fill_soft}" stroke="{fill}" stroke-width="2"/>')
    parts.append("</svg>")
    return "".join(parts)