"""evidence：从真实观看记录里抽取「可引用的证据」。

用途：心理画像与破壁方案必须能说出具体的 UP 主、视频标题、分区、时段，
否则就会退化成模板。这里把这些事实一次性算好，供两个工具引用。

原则：只统计，不推断；统计不出来的字段留空，不做猜测。
"""
import csv
import os
import collections

TITLE_LIMIT = 40


def _int(v, default=0):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def load_rows(path):
    if not path or not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
    except Exception:
        return []


def build(path, metrics=None, limit=5):
    """返回可直接放进提示词的证据 dict；无数据时返回 {}。"""
    rows = load_rows(path)
    if not rows:
        return {}
    m = metrics or {}
    n = len(rows)

    cats = collections.Counter((r.get("category") or "其他").strip() for r in rows)
    authors = collections.Counter(
        (r.get("author") or "").strip() for r in rows if (r.get("author") or "").strip()
    )
    hours = collections.Counter()
    for r in rows:
        wt = (r.get("watched_at") or "")
        if len(wt) >= 13 and wt[11:13].isdigit():
            hours[int(wt[11:13])] += 1

    finished_titles, saved_titles, near_titles = [], [], []
    short_cnt, watched_sum, watched_cnt = 0, 0, 0
    for r in rows:
        d = _int(r.get("duration_sec"))
        w = _int(r.get("watched_sec"))
        title = (r.get("title") or "").strip()[:TITLE_LIMIT]
        if d and d < 60:
            short_cnt += 1
        if w > 0:
            watched_sum += w
            watched_cnt += 1
        if r.get("finished") == "1" and title:
            finished_titles.append(title)
        elif d >= 60 and w > 0 and title and w < d * 0.95:
            near_titles.append((round(w / d, 2), title))
        if r.get("saved") == "1" and title:
            saved_titles.append(title)
    near_titles.sort(reverse=True)

    night = sorted(((c, h) for h, c in hours.items() if h in (22, 23, 0, 1, 2)), reverse=True)

    devices = collections.Counter()
    for r in rows:
        dv = _int(r.get("device"))
        name = {1: "手机", 3: "手机", 5: "手机", 7: "手机",
                2: "网页", 4: "平板", 6: "平板", 33: "TV"}.get(dv)
        if name:
            devices[name] += 1

    return {
        "total": n,
        "category_count": len(cats),
        "top_categories": [[k, round(v / n, 3)] for k, v in cats.most_common(limit)],
        "author_count": len(authors),
        "top_authors": [[k, v, round(v / n, 3)] for k, v in authors.most_common(limit)],
        "night_count": sum(c for c, _ in night),
        "night_peak_hour": (f"{night[0][1]:02d}点" if night else ""),
        "night_peak_count": (night[0][0] if night else 0),
        "hour_counts": dict(sorted(hours.items())),
        "finish_rate": m.get("finish_rate", 0),
        "finish_known": m.get("finish_known", n),
        "finished_titles": finished_titles[:3],
        "near_finished": [[t, r] for r, t in near_titles[:3]],
        "saved_titles": saved_titles[:3],
        "short_video_ratio": round(short_cnt / n, 3),
        "avg_watched_sec": round(watched_sum / watched_cnt, 1) if watched_cnt else 0,
        "days_span": m.get("days_span", 0),
        "device_dist": {k: round(v / n, 3) for k, v in devices.most_common()},
    }


def to_prompt(ev):
    """把证据压成一段中文事实清单，直接塞进提示词。"""
    if not ev:
        return "（没有可用的原始记录，只能基于六维指标作答）"
    lines = [
        f"- 记录总数：{ev['total']} 条；覆盖 {ev['category_count']} 个分区、{ev['author_count']} 位 UP 主"
        + (f"；时间跨度 {ev['days_span']} 天" if ev.get("days_span") else ""),
        "- 观看最多的分区：" + "、".join(f"{k} {v*100:.0f}%" for k, v in ev["top_categories"]),
        "- 观看最多的 UP 主：" + "、".join(f"{k}（{c} 条）" for k, c, _ in ev["top_authors"]),
    ]
    if ev.get("device_dist"):
        lines.append("- 观看设备：" + "、".join(f"{k} {v*100:.0f}%" for k, v in ev["device_dist"].items()))
    if ev["night_count"]:
        lines.append(f"- 深夜（22:00–02:00）共 {ev['night_count']} 条，最集中在 {ev['night_peak_hour']}"
                     f"（{ev['night_peak_count']} 条）")
    if ev["finish_known"]:
        lines.append(f"- 可判定完播的 {ev['finish_known']} 条里，完整看完的只有 "
                     f"{len(ev['finished_titles'])} 条示例：{'、'.join(ev['finished_titles']) or '无'}")
    if ev["near_finished"]:
        lines.append("- 差一点看完的：" + "、".join(f"《{t}》{r*100:.0f}%" for t, r in ev["near_finished"]))
    if ev["saved_titles"]:
        lines.append("- 收藏过的：" + "、".join(f"《{t}》" for t in ev["saved_titles"]))
    lines.append(f"- 60 秒以内短视频占 {ev['short_video_ratio']*100:.0f}%；有点击记录的平均观看 {ev['avg_watched_sec']} 秒")
    return "\n".join(lines)
