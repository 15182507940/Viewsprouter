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

    saved_titles = []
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
        if r.get("saved") == "1" and title:
            saved_titles.append(title)

    night = sorted(((c, h) for h, c in hours.items() if h in (22, 23, 0, 1, 2)), reverse=True)

    plats = collections.Counter((r.get("platform") or "").strip() for r in rows)
    devices = collections.Counter()
    for r in rows:
        dv = _int(r.get("device"))
        name = {1: "手机", 3: "手机", 5: "手机", 7: "手机",
                2: "网页", 4: "平板", 6: "平板", 33: "TV"}.get(dv)
        if name:
            devices[name] += 1

    # 「刷屏」检测：记录顺序上连续同一作者的最长一段
    streak_author, streak_best, streak_cur = "", 0, 0
    cur = None
    for r in rows:
        a = (r.get("author") or "").strip()
        if a and a == cur:
            streak_cur += 1
        else:
            cur, streak_cur = a, 1
        if streak_cur > streak_best and cur:
            streak_best, streak_author = streak_cur, cur

    # 点赞 vs 收藏的行为差：看了也点了赞但没收藏（或反过来）
    liked_cnt = sum(1 for r in rows if r.get("liked") == "1")
    both_cnt = sum(1 for r in rows if r.get("liked") == "1" and r.get("saved") == "1")

    # 观看时长分位数（B站等有进度的来源）
    watched_list = sorted(_int(r.get("watched_sec")) for r in rows if _int(r.get("watched_sec")) > 0)
    p50 = watched_list[len(watched_list) // 2] if watched_list else 0

    return {
        "total": n,
        "category_count": len(cats),
        "top_categories": [[k, round(v / n, 3)] for k, v in cats.most_common(limit)],
        "author_count": len(authors),
        "top_authors": [[k, v, round(v / n, 3)] for k, v in authors.most_common(limit)],
        # 前三位作者的合计占比：衡量「你刷的内容实际由几个人供血」
        "top3_author_ratio": round(sum(c for _, c in authors.most_common(3)) / n, 3),
        "streak_author": streak_author if streak_best >= 3 else "",
        "streak_count": streak_best if streak_best >= 3 else 0,
        "liked_count": liked_cnt,
        "liked_and_saved": both_cnt,
        "watched_p50_sec": p50,
        "night_count": sum(c for c, _ in night),
        "night_peak_hour": (f"{night[0][1]:02d}:00" if night else ""),
        "night_peak_count": (night[0][0] if night else 0),
        "hour_counts": dict(sorted(hours.items())),
        "save_rate": m.get("save_rate", 0),
        "saved_count": sum(1 for r in rows if r.get("saved") == "1"),
        "saved_titles": saved_titles[:3],
        "short_video_ratio": round(short_cnt / n, 3),
        "avg_watched_sec": round(watched_sum / watched_cnt, 1) if watched_cnt else 0,
        # 抖音等平台不提供单条观看进度（watched_sec=-1），此时不能把 0 当成「看了 0 秒」
        "watch_progress_available": watched_cnt > 0,
        "platforms": [p for p, c in plats.most_common() if p],
        "days_span": m.get("days_span", 0),
        "device_dist": {k: round(v / n, 3) for k, v in devices.most_common()},
    }


def to_prompt(ev):
    """把证据压成一段中文事实清单，直接塞进提示词。"""
    if not ev:
        return "（没有可用的原始记录，只能基于五项指标作答）"
    # 措辞跟随来源平台：B站说「分区/UP 主」，抖音说「分类/创作者」
    is_douyin = "抖音" in (ev.get("platforms") or [])
    cat_word = "分类" if is_douyin else "分区"
    author_word = "创作者" if is_douyin else "UP 主"
    lines = [
        f"- 记录总数：{ev['total']} 条；覆盖 {ev['category_count']} 个{cat_word}、{ev['author_count']} 位{author_word}"
        + (f"；时间跨度 {ev['days_span']} 天" if ev.get("days_span") else ""),
        f"- 观看最多的{cat_word}：" + "、".join(f"{k} {v*100:.0f}%" for k, v in ev["top_categories"]),
        f"- 观看最多的{author_word}：" + "、".join(f"{k}（{c} 条，占 {p*100:.0f}%）" for k, c, p in ev["top_authors"]),
    ]
    if ev.get("top3_author_ratio"):
        lines.append(f"- 前三位{author_word}合计贡献了 {ev['top3_author_ratio']*100:.0f}% 的观看"
                     "（衡量内容实际由几个人供血）")
    if ev.get("streak_count"):
        lines.append(f"- 最长连续刷同一个{author_word}：「{ev['streak_author']}」连续 {ev['streak_count']} 条")
    if ev.get("device_dist"):
        lines.append("- 观看设备：" + "、".join(f"{k} {v*100:.0f}%" for k, v in ev["device_dist"].items()))
    if ev["night_count"]:
        lines.append(f"- 深夜（22:00–02:00）共 {ev['night_count']} 条，最集中在 {ev['night_peak_hour']}"
                     f"（{ev['night_peak_count']} 条）")
    if ev.get("saved_count"):
        lines.append(f"- 收藏了 {ev['saved_count']} 条（占 {ev.get('save_rate',0)*100:.0f}%）"
                     + ("，例如：" + "、".join(f"《{t}》" for t in ev["saved_titles"]) if ev["saved_titles"] else ""))
    if ev.get("watch_progress_available"):
        lines.append(f"- 60 秒以内短视频占 {ev['short_video_ratio']*100:.0f}%；"
                     f"有点击记录的平均观看 {ev['avg_watched_sec']} 秒、中位数 {ev.get('watched_p50_sec',0)} 秒")
    else:
        # 抖音这类来源没有单条观看进度，说「平均 0 秒」会让模型编出「看完就划走」的结论
        lines.append(f"- 60 秒以内短视频占 {ev['short_video_ratio']*100:.0f}%"
                     "；该数据源不提供单条观看进度，无法判断每条是否看完，"
                     "不要推测观看时长或完播情况")
    return "\n".join(lines)
