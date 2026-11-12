"""make_report：拼装单文件 HTML 检测报告（内联 CSS+SVG，离线可看）。覆盖「出成品」类。"""
import os
import json
import time
import datetime
from .base import Tool
from .make_chart import radar_svg, health_values, DIMS


class MakeReport(Tool):
    name = "make_report"
    display_name = "检测报告"
    category = "生成"
    needs = ("workspace",)
    description = "把指标/心理画像/破壁方案拼装为单文件 HTML 检测报告，落盘到 workspace"
    parameters = {
        "metrics": {"type": "object", "description": "五维指标"},
        "psych": {"type": "string", "description": "心理画像文本"},
        "resources": {"type": "array", "description": "破壁资源列表"},
        "plan": {"type": "array", "description": "本周动作清单"},
        "identity": {"type": "string", "description": "用户身份"},
    }

    def __init__(self, workspace=None):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.workspace = workspace or os.path.join(here, "workspace")

    def run(self, metrics=None, psych="", resources=None, plan=None, identity="", task_id="", **_):
        metrics = metrics or {}
        resources = resources or []
        plan = plan or []
        html, meta = self._build_html(metrics, psych, resources, plan, identity)
        os.makedirs(self.workspace, exist_ok=True)
        rid = task_id or datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        path = os.path.join(self.workspace, f"{rid}.html")
        tmp = path + ".tmp"
        last_err = None
        for _ in range(5):
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(html)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, path)
                # 同步落一份结构化数据，供 Word 版导出（/api/report/<rid>.docx）使用
                meta.update({"identity": identity, "metrics": metrics,
                             "psych": psych, "resources": resources, "plan": plan})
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
            "summary": f"报告已生成：{path}",
            "data": {"report_path": path, "report_id": rid},
            "artifacts": [path],
        }

    def _build_html(self, m, psych, resources, plan, identity):
        vals = health_values(m)
        avg = sum(vals) / len(vals) if vals else 0

        # 判定用「短板优先」：任一维度崩掉就不能叫均衡（避免均值掩盖单项塌陷）
        worst_i = min(range(len(vals)), key=lambda i: vals[i]) if vals else 0
        worst = vals[worst_i] if vals else 0
        # 得分 = 均值×0.7 + 最短板×0.3，避免单项崩掉时「74分却判失衡」的自相矛盾
        score = round((avg * 0.7 + worst * 0.3) * 100)
        if worst < 0.15:
            grade = "信息失衡"
        elif worst < 0.35 or avg < 0.6:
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

        # 时间口径 + 数据构成要写清楚，否则「选了 30 天，观看记录怎么只有 1 天」没法解释：
        # 各平台保留窗口不同（抖音观看历史接口只回最近约 500 条），这不是我们的 bug。
        SRC_NAME = {"history": "观看历史", "like": "点赞", "favorite": "收藏"}
        comp_items = []
        for d in (m.get("source_stats") or []):
            nm = SRC_NAME.get(d.get("source"), d.get("source") or "记录")
            # 纯文本（不带标签）：这段同时给 HTML 和 Word 用，Word 里不能有 <b>
            seg = f"{nm} {d.get('n', 0)} 条"
            if d.get("days"):
                seg += f"，覆盖 {d['days']} 天（{d.get('first', '')} ~ {d.get('last', '')}）"
            comp_items.append(seg)

        cal_items = []
        if comp_items:
            cal_items.append("这次一共拿到这些记录——" + "；".join(comp_items) + "。")
        if "抖音" in _plats:
            cal_items.append("抖音的观看历史只给最近 500 条左右，你刷得勤的话，500 条也就一天多。"
                             "所以选 30 天，观看记录也不会变多，真正把时间拉长的是点赞。")
            cal_items.append("抖音没给每一条点赞的具体时间，只有翻页的先后顺序，"
                             "时间是按这个顺序推算的，差个几分钟到几十分钟，看整体趋势够用。"
                             "同一个视频你既刷到又点过赞，会算成两行。")
            cal_items.append("收藏的时间抖音也没给，所以收藏不算进时段统计。")
        else:
            cal_items.append("时间用的是平台自己记的，没有推算。")

        cal_html = ('<div class="self-note"><b>数据构成与采集口径</b><ul>'
                    + "".join(f"<li>{x}</li>" for x in cal_items) + "</ul></div>")

        device_dist = m.get("device_dist") or {}
        device_line = ""
        if device_dist:
            device_line = ("<p style=\"font-size:12.5px;color:#4b5563;margin-top:4px\">观看设备："
                           + " · ".join(f"{k} {v*100:.0f}%" for k, v in device_dist.items()) + "</p>")

        rows = ""
        for i, label in enumerate(DIMS):
            v = vals[i]
            good = v > 0.5
            tag = ('<span class="worst">最短板</span>' if i == worst_i and worst < 0.35 else "")
            rows += (
                f'<tr><td>{label}{tag}</td>'
                f'<td class="bar-cell"><div class="bar{" warn" if not good else ""}">'
                f'<i style="width:{round(v*100)}%"></i></div></td>'
                f'<td class="num">{round(v*100)}%</td></tr>'
            )

        plan_items = "".join(f"<li>{p}</li>" for p in plan)
        res_items = "".join(
            f"<li><b>{r.get('who','')}</b>：{r.get('what','')} "
            f'<span style="color:#4b5563">({r.get("why","")})</span></li>'
            for r in resources
        )

        meta = {"score": score, "grade": grade, "worst_dim": DIMS[worst_i],
                "worst_val": round(worst, 3), "avg": round(avg, 3),
                "cat_dist": cat_dist, "dist_str": dist_str, "src_line": src_line,
                # Word 版导出（app.py 的 _make_report_docx）靠这两项补同样的段落
                "cal_items": cal_items, "source_stats": m.get("source_stats") or []}

        style = """
        body{font-family:"PingFang SC","Microsoft YaHei",sans-serif;background:#f3f4f6;margin:0;padding:40px 16px}
        .sheet{max-width:680px;margin:0 auto;background:#fff;border-radius:12px;padding:36px 40px;box-shadow:0 10px 30px rgba(0,0,0,.08)}
        h3{margin:0 0 6px;font-size:22px} .meta{font-size:12.5px;color:#4b5563;margin-bottom:20px}
        h4{font-size:15px;margin:22px 0 10px;border-left:3px solid #059669;padding-left:8px}
        table{width:100%;border-collapse:collapse;font-size:14px}
        td{padding:6px 6px;border-bottom:1px solid #e5e7eb}
        .bar-cell{width:38%} .bar{height:8px;border-radius:99px;background:#e5e7eb;overflow:hidden}
        .bar>i{display:block;height:100%;border-radius:99px;background:#059669}
        .bar.warn>i{background:#d97706}
        .num{width:60px;text-align:right;font-weight:700;font-variant-numeric:tabular-nums}
        .worst{display:inline-block;margin-left:6px;font-size:10px;color:#b45309;background:#fef3c7;border-radius:99em;padding:1px 7px;font-weight:400}
        .src{font-size:12px;color:#5f6773;margin-top:10px}
        .self-note{margin:10px 0 4px;padding:10px 12px;background:#f6f8fb;border:1px solid #e4e8ef;border-left:3px solid #0f8f7e;border-radius:8px}
        .self-note b{font-size:12px;color:#1f2937}
        .self-note ul{margin:6px 0 0;padding-left:16px}
        .self-note li{font-size:12.5px;color:#4b5563;line-height:1.7}
        .insight{background:#0f172a;color:#e2e8f0;border-radius:10px;padding:14px 16px;font-size:14.5px;line-height:1.85}
        .tag{display:inline-block;background:#10b98133;color:#6ee7b7;font-size:11.5px;padding:1px 8px;border-radius:99em;margin-right:6px}
        ul.plan{list-style:none;padding:0;margin:0}
        ul.plan li{padding:8px 0 8px 20px;border-bottom:1px solid #f1f5f9;font-size:14.5px;line-height:1.6;position:relative}
        ul.plan li:before{content:"";position:absolute;left:2px;top:14px;width:7px;height:7px;border-radius:50%;background:#059669}
        .foot{margin-top:22px;padding-top:12px;border-top:1px solid #e5e7eb;font-size:11.5px;color:#5f6773}
        .radar{display:flex;justify-content:center;margin:8px 0}"""

        ident_parts = [x.strip() for x in (identity or "").split("；") if x.strip()]
        has_self = any(("自评" in x or "目标" in x) for x in ident_parts)
        if has_self:
            self_html = ('<div class="self-note"><b>你的自述</b><ul>'
                         + "".join(f"<li>{x}</li>" for x in ident_parts) + "</ul></div>")
            ident_show = "本人"
        else:
            self_html = ""
            ident_show = identity or "匿名"

        return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8"><title>信息茧房检测报告</title><style>{style}</style></head>
<body><div class="sheet">
<h3>信息茧房检测报告</h3>
<div class="meta">受访人：{ident_show} ｜ 生成时间：{datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}</div>
{self_html}

<h4>一、信息营养雷达图</h4>
<div class="radar">{radar_svg(m)}</div>

<h4>二、数据画像（客观事实）</h4>
<table>{rows}</table>
<p style="font-size:12.5px;color:#4b5563;margin-top:8px">品类分布：{dist_str}</p>
{device_line}
<p style="font-size:12.5px;color:#4b5563;margin-top:4px">总体判定：<b style="color:{"#059669" if is_good else "#d97706"}">{grade}</b>（得分 {score} / 100）</p>
<p style="font-size:12.5px;color:{"#d97706" if worst < 0.35 else "#4b5563"};margin-top:4px">最短板：<b>{DIMS[worst_i]} {round(worst*100)}%</b>{'　判定按短板优先，单项过低时不做「均衡」结论' if worst < 0.35 else ''}</p>
<p class="src">{src_line}</p>
{cal_html}

<h4>三、心理画像（Agent 解读）<span style="font-size:10px;color:#6d28d9;border:1px solid #6d28d955;border-radius:99em;padding:1px 7px;margin-left:4px">★核心</span></h4>
<div class="insight"><span class="tag">AI 推断</span>{psych}</div>

<h4>四、破壁方案（可直接照做）</h4>
<ul class="plan">{plan_items}</ul>
<p style="font-size:12px;color:#4b5563;margin:10px 0 4px">配套资源推荐：</p>
<ul class="plan">{res_items}</ul>

<div class="foot">MiniWorkBuddy · 信息茧房检测 Agent · 本报告由 Agent 自主拆解步骤、调用工具生成</div>
</div></body></html>""", meta