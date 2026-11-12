"""evidence：从真实观看记录里抽取「可引用的证据」。

用途：心理画像与破壁方案必须能说出具体的视频标题、作者、时段、连续动作，
否则就会退化成模板。这里把这些事实一次性算好，供两个工具引用。

原则：只统计，不推断；统计不出来的字段留空，不做猜测。

两层证据：
1. 结构层（占比/分布/分位）——回答「你的信息结构长什么样」
2. 内容层（真实标题/最密集的半小时/标题高频词）——回答「你到底看了什么」
   第二层是报告不显得「数据堆砌」的关键：用户必须能认出自己看过的东西。
"""
import csv
import os
import re
import collections

TITLE_LIMIT = 40
WINDOW_MIN = 45          # 「最密集时间窗」的窗口宽度（分钟）
MIN_STREAK = 3           # 连续同一作者/同一品类多少条才算「刷进去了」

# 标题高频词里要剔掉的词。
# 只放「结构性词」——出现在任何标题里都不说明内容主题的（合集、第几集、分钟、完整版…）。
# 不要放「搞笑」「测评」「现场」这类内容词：它们本身就是主题信号，
# 一旦当成停用词，会把「萌宠搞笑」这种好词整段杀掉，只剩「萌宠搞」这种断片。
_STOP = {
    "合集", "系列", "第一", "第二", "第三", "一个", "这个", "那个",
    "什么", "怎么", "如何", "我的", "我们", "你们", "他们", "自己", "视频", "教程",
    "分钟", "小时", "必看", "推荐", "完整", "整版", "高清", "最新", "更新", "中文",
    "字幕", "解说", "全集", "上集", "下集", "第集", "版本", "实录",
    "小时超", "超长", "纯享", "合辑", "原版", "完整版", "第一集", "最后一集",
}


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


def _lcs(a, b):
    """最长公共子串长度：用来判断两个候选词是不是同一个词的切片。"""
    if not a or not b:
        return 0
    best = 0
    prev = [0] * (len(b) + 1)
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        for j in range(1, len(b) + 1):
            if a[i - 1] == b[j - 1]:
                cur[j] = prev[j - 1] + 1
                if cur[j] > best:
                    best = cur[j]
        prev = cur
    return best


def _title_keywords(titles, topn=8):
    """中文标题高频词：不用分词器，靠 2~4 字 gram + 停用词 + 重叠抑制。

    为什么要它：光说「知识占 43%」用户毫无感觉；说出「你标题里反复出现
    二战/考研/逆袭」他立刻就懂了——这是内容层证据里最省事的一种。

    为什么要重叠抑制：纯 2-gram 会把「爆笑瞬间」切成「爆笑/笑瞬/瞬间」三个词，
    输出一排切片等于没说。这里先让长词优先，再丢掉与已选词大面积重合的候选。
    """
    cnt = collections.Counter()
    for t in titles:
        # 只留中文和字母数字，避免标点切出无意义的 gram
        s = re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", " ", t or "")
        for seg in s.split():
            seg = seg.strip()
            if len(seg) < 2:
                continue
            for L in (4, 3, 2):
                for i in range(len(seg) - L + 1):
                    g = seg[i:i + L]
                    if not re.match(r"^[\u4e00-\u9fa5]+$", g):
                        continue
                    if g in _STOP:
                        continue
                    cnt[g] += 1
            if re.match(r"[A-Za-z]{3,}$", seg):
                cnt[seg.lower()] += 1
    # 阈值随样本量走：小样本不强求高频，大样本要求出现 3 次以上才有意义
    floor = 3 if len(titles) >= 60 else 2
    cand = [(w, c) for w, c in cnt.most_common(200) if c >= floor]
    # 长词优先：同频次下 4 字词比 2 字词更能说明主题
    cand.sort(key=lambda x: (-x[1], -len(x[0])))
    picked = []
    for w, c in cand:
        drop = False
        for i, (p, pc) in enumerate(picked):
            # ① 新词是已选词的延长，且频次够高 → 用更具体的换掉更笼统的
            #    （「考研」86 次、「考研政治」45 次，应该显示后者）
            if p in w and len(w) > len(p) and c >= pc * 0.5:
                picked[i] = (w, c)
                drop = True
                break
            # ② 两个二字词共用一半的字，基本是同一个词被切了两刀（英语/语一）→ 丢掉低频那个
            if len(w) == 2 and len(p) == 2 and _lcs(w, p) >= 1 and c <= pc * 1.05:
                drop = True
                break
            # ③ 与已选词大面积为同一片段
            if _lcs(w, p) >= min(len(w), len(p)) * 0.6:
                drop = True
                break
        if not drop:
            picked.append((w, c))
            if len(picked) >= topn:
                break
    picked.sort(key=lambda x: -x[1])
    return [[w, c] for w, c in picked]


def _busiest_window(rows):
    """最密集的一段连续观看：45 分钟内最多刷了多少条、从几点到几点。

    比「深夜 3 条」有力得多——「38 分钟 23 条」是用户自己能回忆起来的画面。
    只对有时间戳的行生效（抖音的点赞时间是推算的，但顺序正确，仍可用）。
    """
    ts = []
    for r in rows:
        wt = (r.get("watched_at") or "").strip()
        if len(wt) >= 16:
            ts.append((wt[:16], r))
    ts.sort(key=lambda x: x[0])
    best = {"start": "", "end": "", "count": 0, "authors": []}
    j = 0
    for i in range(len(ts)):
        if j < i:
            j = i
        # 双指针：窗口右端推进到超出 45 分钟为止
        while j + 1 < len(ts) and _minutes_between(ts[i][0], ts[j + 1][0]) <= WINDOW_MIN:
            j += 1
        n = j - i + 1
        if n > best["count"]:
            seg = ts[i:j + 1]
            au = collections.Counter((r.get("author") or "").strip() for _, r in seg)
            best = {
                "start": ts[i][0], "end": ts[j][0], "count": n,
                "authors": [a for a, c in au.most_common(3) if a],
            }
    return best if best["count"] >= 5 else {}


def _minutes_between(a, b):
    try:
        import datetime as _dt
        t1 = _dt.datetime.strptime(a, "%Y-%m-%d %H:%M")
        t2 = _dt.datetime.strptime(b, "%Y-%m-%d %H:%M")
        return (t2 - t1).total_seconds() / 60
    except Exception:
        return 1e9


_BAD_TAIL = "的了才吧吗呢啊着过就都也还很太更最两周天次个上下里"
_BAD_HEAD = "第这那我你他她它"


def _word_ok(w):
    """簇名必须像个「主题」，不能是口语句子的碎片。

    反例（都在真实样例里出现过）：坚持了两 / 读完了才 / 第 3 集。
    它们的共同点是以虚词或量词收尾——那是标题后缀，不是内容主题。
    一个坏簇名的代价很高：报告会说「你最有分量的一块是『坚持了两』」，直接毁掉可信度。
    """
    if not w or len(w) < 2:
        return False
    if w[-1] in _BAD_TAIL:
        return False
    if w[0] in _BAD_HEAD and len(w) <= 3:
        return False
    return True


def _head_seg(title):
    """取标题的「主干段」：B站标题几乎都用 ｜【】（）—— 分隔，后半段是后缀（「第一集」「十年演进」）。

    为什么要切：后缀会被切成高频词，然后被当成主题——
    报告就会说出「你最有分量的一块是『读完了才懂』」这种句子。
    真实主题在主干里，不在后缀里。
    """
    segs = re.split(r"[|｜·/—\-–—【】\[\]（）()]+", title or "")
    for s in segs:
        s = s.strip()
        if len(s) >= 2:
            return s
    return (title or "").strip()


def _topic_clusters(rows, keywords, topn=4):
    """把「品类」拆成「你反复在看的哪几种东西」。

    为什么需要它：报告说「娱乐占 83%」，用户认不出自己；
    但说「你有 52 条都是同一类：萌宠 + 搞笑，比如《XX》《YY》」，他立刻认账。
    品类是平台给的分区名，主题才是用户脑子里的东西。

    实现不做语义聚类（没模型时靠不住），而是拿标题高频词当锚点：
    一条标题命中最长的那个词，就归到那条簇。这个做法对**模板化内容**
    特别准——而模板化正是信息茧最典型的形态（同一批话术被反复生产）。
    """
    if not rows:
        return []
    words = [w for w, _ in (keywords or []) if _word_ok(w)][:12]
    if not words:
        return []
    buckets = collections.defaultdict(list)
    for r in rows:
        t = (r.get("title") or "").strip()
        if not t:
            continue
        head = _head_seg(t)          # 只在主干里找主题，后缀不算
        hit = ""
        for w in words:              # words 已按频次降序，取命中的最长词
            if w and w in head and len(w) > len(hit):
                hit = w
        if hit:
            buckets[hit].append(r)

    total = len(rows)
    out = []
    for w, group in sorted(buckets.items(), key=lambda kv: -len(kv[1]))[:topn]:
        # 标题原文：优先最近的，且不重复——三条一样的标题等于只给了一条
        group_sorted = sorted(group, key=lambda r: (r.get("watched_at") or ""), reverse=True)
        titles, seen = [], set()
        for r in group_sorted:
            t = (r.get("title") or "").strip()
            if t and t not in seen:
                titles.append(t)
                seen.add(t)
            if len(titles) >= 3:
                break
        au = collections.Counter((r.get("author") or "").strip() for r in group)
        cc = collections.Counter((r.get("category") or "其他").strip() for r in group)
        days = {(r.get("watched_at") or "")[:10] for r in group if (r.get("watched_at") or "")}
        out.append({
            "name": w, "n": len(group), "share": round(len(group) / total, 3),
            "titles": titles,
            "authors": [a for a, _ in au.most_common(3) if a],
            "author_n": len([a for a in au if a]),
            "cats": [k for k, _ in cc.most_common(2)],
            "days": len(days),
        })
    return out


def _hour_slots(rows):
    """「几点在看什么」。深夜占一半的人，问题往往不是内容差，是时段让内容变差。"""
    slots = [("清晨 5–8 点", 5, 8), ("上午 8–12 点", 8, 12), ("午间 12–14 点", 12, 14),
             ("下午 14–18 点", 14, 18), ("晚上 18–22 点", 18, 22), ("深夜 22–2 点", 22, 26)]
    out = []
    for name, h1, h2 in slots:
        mine = []
        for r in rows:
            wt = (r.get("watched_at") or "")
            if len(wt) < 13 or not wt[11:13].isdigit():
                continue
            h = int(wt[11:13])
            if h < 5:
                h += 24
            if h1 <= h < h2:
                mine.append(r)
        if not mine:
            continue
        cc = collections.Counter((r.get("category") or "其他").strip() for r in mine)
        top, cnt = cc.most_common(1)[0]
        out.append({"slot": name, "n": len(mine), "cat": top,
                    "cat_n": cnt, "cat_share": round(cnt / len(mine), 3)})
    return out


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
    long_cnt = 0
    for r in rows:
        d = _int(r.get("duration_sec"))
        w = _int(r.get("watched_sec"))
        title = (r.get("title") or "").strip()[:TITLE_LIMIT]
        if d and d < 60:
            short_cnt += 1
        if d and d >= 600:
            long_cnt += 1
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

    # 连续同一品类：比「同一作者」更隐蔽，很多人不觉得自己在窄化，但品类会连成一片
    cat_streak_name, cat_streak_best, cat_cur, cat_run = "", 0, None, 0
    for r in rows:
        c = (r.get("category") or "").strip()
        if c and c == cat_cur:
            cat_run += 1
        else:
            cat_cur, cat_run = c, 1
        if cat_run > cat_streak_best and cat_cur:
            cat_streak_best, cat_streak_name = cat_run, cat_cur

    # 点赞 vs 收藏的行为差：看了也点了赞但没收藏（或反过来）
    liked_cnt = sum(1 for r in rows if r.get("liked") == "1")
    both_cnt = sum(1 for r in rows if r.get("liked") == "1" and r.get("saved") == "1")

    # 观看时长分位数（B站等有进度的来源）
    watched_list = sorted(_int(r.get("watched_sec")) for r in rows if _int(r.get("watched_sec")) > 0)
    p50 = watched_list[len(watched_list) // 2] if watched_list else 0

    # ---------- 内容层证据（新增） ----------
    # ① 头部品类各带 2 条真实标题：报告里能直接写出「你看了《xxx》」
    #    优先取最近看的——几个月前的标题用户认不出来，等于没引用
    cat_samples = []
    for cat, c in cats.most_common(limit):
        picked = [r for r in rows if (r.get("category") or "其他").strip() == cat]
        picked.sort(key=lambda r: (r.get("watched_at") or ""), reverse=True)
        titles = []
        for r in picked:
            t = (r.get("title") or "").strip()[:TITLE_LIMIT]
            if t and t not in titles:
                titles.append(t)
            if len(titles) >= 2:
                break
        au = collections.Counter((r.get("author") or "").strip() for r in picked)
        cat_samples.append({
            "cat": cat, "n": c, "share": round(c / n, 3),
            "titles": titles,
            "authors": [a for a, _ in au.most_common(2) if a],
        })

    # ② 作者不只给条数，还要给他「担的是哪个品类」——这样才说得出「你的知识区就靠他一个人」
    author_focus = []
    for a, c in authors.most_common(limit + 1):
        mine = [r for r in rows if (r.get("author") or "").strip() == a]
        cc = collections.Counter((r.get("category") or "其他").strip() for r in mine)
        mine_sorted = sorted(mine, key=lambda r: (r.get("watched_at") or ""), reverse=True)
        sample = next(((r.get("title") or "").strip() for r in mine_sorted
                       if (r.get("title") or "").strip()), "")
        author_focus.append({
            "author": a, "count": c, "share": round(c / n, 3),
            "cats": [k for k, _ in cc.most_common(2)],
            "sample": sample,
        })

    # ③ 只出现过一次的作者占比：越高说明越「到处乱逛」，越低说明越「围着几个人转」
    single = sum(1 for _, c in authors.items() if c == 1)
    single_ratio = round(single / len(authors), 3) if authors else 0

    # ④ 刷得最狠的一天
    days = collections.Counter()
    for r in rows:
        d = (r.get("watched_at") or "")[:10]
        if len(d) == 10 and d[4] == "-":
            days[d] += 1
    peak_day = {"date": days.most_common(1)[0][0], "count": days.most_common(1)[0][1]} if days else {}

    # ⑤ 收藏夹里「从来没进过观看记录」的标题：最扎心的一条证据，也最容易做
    fav_titles = [(r.get("title") or "").strip() for r in rows
                  if (r.get("source") or "") == "favorite" and (r.get("title") or "").strip()]
    hist_titles = {(r.get("title") or "").strip() for r in rows
                   if (r.get("source") or "") in ("", "history", "like")}
    unwatched = [t for t in fav_titles if t not in hist_titles]

    # ⑥ 星期分布：周末 vs 工作日的差别，能区分「通勤刷」和「躺床上刷」
    wd = collections.Counter()
    for r in rows:
        d = (r.get("watched_at") or "")[:10]
        if len(d) == 10:
            try:
                import datetime as _dt
                wd["周末" if _dt.date.fromisoformat(d).weekday() >= 5 else "工作日"] += 1
            except Exception:
                pass

    # 收藏率：优先用引擎算出的口径，没有就自己按原始行算——否则 demo 数据会印出「收藏 154 条（占 0%）」
    saved_cnt = sum(1 for r in rows if r.get("saved") == "1")
    save_rate = m.get("save_rate")
    if save_rate is None:
        save_rate = round(saved_cnt / n, 3)

    # ---------- 主题簇：品类之下，你到底在反复看什么 ----------
    titles_all = [(r.get("title") or "").strip() for r in rows if (r.get("title") or "").strip()]
    kw = _title_keywords(titles_all)
    clusters = _topic_clusters(rows, kw, topn=4)
    covered = sum(c["n"] for c in clusters)
    distinct_titles = len(set(titles_all))

    return {
        "total": n,
        "category_count": len(cats),
        "top_categories": [[k, round(v / n, 3)] for k, v in cats.most_common(limit)],
        "author_count": len(authors),
        "top_authors": [[k, v, round(v / n, 3)] for k, v in authors.most_common(limit)],
        # 全量作者名：抓破茧资源时要排除「你已经看过的人」，
        # 只排 top5 会让第 6 位之后的熟面孔被当成新资源推回来
        "authors_all": [k for k, _ in authors.most_common(2000)],
        # 前三位作者的合计占比：衡量「你刷的内容实际由几个人供血」
        "top3_author_ratio": round(sum(c for _, c in authors.most_common(3)) / n, 3),
        "streak_author": streak_author if streak_best >= MIN_STREAK else "",
        "streak_count": streak_best if streak_best >= MIN_STREAK else 0,
        "cat_streak_name": cat_streak_name if cat_streak_best >= 6 else "",
        "cat_streak_count": cat_streak_best if cat_streak_best >= 6 else 0,
        "liked_count": liked_cnt,
        "liked_and_saved": both_cnt,
        "watched_p50_sec": p50,
        "night_count": sum(c for c, _ in night),
        "night_peak_hour": (f"{night[0][1]:02d}:00" if night else ""),
        "night_peak_count": (night[0][0] if night else 0),
        "hour_counts": dict(sorted(hours.items())),
        "save_rate": save_rate,
        "saved_count": saved_cnt,
        "saved_titles": saved_titles[:3],
        "short_video_ratio": round(short_cnt / n, 3),
        "long_form_ratio": round(long_cnt / n, 3),
        "avg_watched_sec": round(watched_sum / watched_cnt, 1) if watched_cnt else 0,
        # 抖音等平台不提供单条观看进度（watched_sec=-1），此时不能把 0 当成「看了 0 秒」
        "watch_progress_available": watched_cnt > 0,
        "platforms": [p for p, c in plats.most_common() if p],
        "days_span": m.get("days_span", 0),
        "device_dist": {k: round(v / n, 3) for k, v in devices.most_common()},
        # ---- 内容层 ----
        "cat_samples": cat_samples,
        "author_focus": author_focus,
        "single_author_ratio": single_ratio,
        "peak_day": peak_day,
        "busiest_window": _busiest_window(rows),
        "fav_unwatched": unwatched[:3],
        "fav_unwatched_count": len(unwatched),
        "weekday_dist": dict(wd),
        "title_keywords": kw,
        # ---- 茧貌层：回答「我到底被困在一个什么样的茧里」 ----
        # 主题簇（你反复在看哪几种东西，带标题原文）/ 时段在吃什么 / 重复度
        "topic_clusters": clusters,
        "cluster_cover": round(covered / n, 3),
        "hour_slots": _hour_slots(rows),
        "distinct_titles": distinct_titles,
        "repeat_ratio": round(1 - distinct_titles / len(titles_all), 3) if titles_all else 0,
    }


def to_prompt(ev):
    """把证据压成一段中文事实清单，直接塞进提示词。

    顺序刻意安排：先「你看了什么」（内容层，模型最容易写出具体句子），
    再「结构如何」（占比层），最后「行为模式」（连续/时段）。
    """
    if not ev:
        return "（没有可用的原始记录，只能基于五项指标作答）"
    # 措辞跟随来源平台：B站说「分区/UP 主」，抖音说「分类/创作者」
    is_douyin = "抖音" in (ev.get("platforms") or [])
    cat_word = "分类" if is_douyin else "分区"
    author_word = "创作者" if is_douyin else "UP 主"
    lines = []
    head = (f"- 记录总数：{ev['total']} 条；覆盖 {ev['category_count']} 个{cat_word}"
            + (f"、{ev['author_count']} 位{author_word}" if ev.get("author_count") else "")
            + (f"；时间跨度 {ev['days_span']} 天" if ev.get("days_span") else ""))
    lines.append(head)

    # 【内容层】真实标题：这是模型写出「具体句子」的唯一来源
    for c in (ev.get("cat_samples") or [])[:3]:
        t = "、".join(f"《{x}》" for x in c.get("titles") or [])
        a = "、".join(c.get("authors") or [])
        seg = f"- 「{c['cat']}」{c['n']} 条（{c['share']*100:.0f}%）"
        if a:
            seg += f"，主要来自 {a}"
        seg += (f"；其中有：{t}" if t else "")
        lines.append(seg)

    if ev.get("title_keywords"):
        lines.append("- 标题里反复出现的词："
                     + "、".join(f"{w}（{c} 次）" for w, c in ev["title_keywords"][:8]))

    # 【茧貌层】主题簇：品类之下「他到底反复在看哪几种东西」。
    # 这一层是画像能写出具体句子的关键——只说「娱乐 83%」模型只能写空话，
    # 给出「萌宠搞笑 52 条，全部来自猫狗双全」它才写得出「同一个人的同一类东西」。
    clusters = ev.get("topic_clusters") or []
    if clusters:
        lines.append(f"- 按标题聚类，他反复在看的其实只有这 {len(clusters)} 类：")
        for c in clusters:
            seg = (f"    · 「{c['name']}」{c['n']} 条（占 {c['share']*100:.0f}%），"
                   f"分布在 {c.get('days', 0)} 天")
            if c.get("author_n"):
                seg += f"，只由 {c['author_n']} 个人供给"
            if c.get("authors"):
                seg += "（" + "、".join(c["authors"][:2]) + "）"
            if c.get("titles"):
                seg += "；原题如：" + "、".join(f"《{t}》" for t in c["titles"][:2])
            lines.append(seg)
        if ev.get("repeat_ratio"):
            lines.append(f"- 去重后只有 {ev['distinct_titles']} 个不同标题，"
                         f"重复观看占 {ev['repeat_ratio']*100:.0f}%")
    slots = ev.get("hour_slots") or []
    if slots:
        lines.append("- 各时段的实际内容："
                     + "；".join(f"{s['slot']} {s['n']} 条（其中{s['cat']} {s['cat_n']} 条）"
                                for s in slots))

    # 【结构层】
    lines.append(f"- 观看最多的{cat_word}："
                 + "、".join(f"{k} {v*100:.0f}%" for k, v in ev["top_categories"]))
    if ev.get("top_authors"):
        lines.append(f"- 观看最多的{author_word}："
                     + "、".join(f"{k}（{c} 条，占 {p*100:.0f}%）" for k, c, p in ev["top_authors"]))
    if ev.get("top3_author_ratio"):
        lines.append(f"- 前三位{author_word}合计贡献了 {ev['top3_author_ratio']*100:.0f}% 的观看")
    if ev.get("single_author_ratio") is not None and ev.get("author_count", 0) >= 10:
        lines.append(f"- 只出现过 1 次的{author_word}占所有{author_word}的 "
                     f"{ev['single_author_ratio']*100:.0f}%（越高说明越到处乱逛，越低说明越围着几个人转）")

    # 【行为层】
    w = ev.get("busiest_window") or {}
    if w:
        lines.append(f"- 最密集的一段：{w['start']} 到 {w['end']}，"
                     f"{w['count']} 条挤在这段时间里"
                     + (f"（主要是 {'、'.join(w['authors'])}）" if w.get("authors") else ""))
    if ev.get("peak_day"):
        lines.append(f"- 刷得最狠的一天：{ev['peak_day']['date']}，{ev['peak_day']['count']} 条")
    if ev.get("streak_count"):
        lines.append(f"- 最长连续刷同一个{author_word}：「{ev['streak_author']}」连续 {ev['streak_count']} 条")
    if ev.get("cat_streak_count"):
        lines.append(f"- 最长连续看同一个{cat_word}：「{ev['cat_streak_name']}」连续 {ev['cat_streak_count']} 条")
    if ev.get("device_dist"):
        lines.append("- 观看设备：" + "、".join(f"{k} {v*100:.0f}%" for k, v in ev["device_dist"].items()))
    if ev.get("weekday_dist") and len(ev["weekday_dist"]) > 1:
        lines.append("- 工作日/周末：" + "、".join(f"{k} {v} 条" for k, v in ev["weekday_dist"].items()))
    if ev["night_count"]:
        lines.append(f"- 深夜（22:00–02:00）共 {ev['night_count']} 条，最集中在 {ev['night_peak_hour']}"
                     f"（{ev['night_peak_count']} 条）")
    if ev.get("saved_count"):
        lines.append(f"- 收藏了 {ev['saved_count']} 条（占 {ev.get('save_rate',0)*100:.0f}%）"
                     + ("，例如：" + "、".join(f"《{t}》" for t in ev["saved_titles"]) if ev["saved_titles"] else ""))
    if ev.get("fav_unwatched_count"):
        lines.append(f"- 收藏夹里有 {ev['fav_unwatched_count']} 条从未出现在观看记录里"
                     + ("（" + "、".join(f"《{t}》" for t in ev["fav_unwatched"]) + "）"
                        if ev.get("fav_unwatched") else ""))
    if ev.get("watch_progress_available"):
        lines.append(f"- 60 秒以内短视频占 {ev['short_video_ratio']*100:.0f}%；"
                     f"10 分钟以上长内容占 {ev.get('long_form_ratio',0)*100:.0f}%；"
                     f"有点击记录的平均观看 {ev['avg_watched_sec']} 秒、中位数 {ev.get('watched_p50_sec',0)} 秒")
    else:
        # 抖音这类来源没有单条观看进度，说「平均 0 秒」会让模型编出「看完就划走」的结论
        lines.append(f"- 60 秒以内短视频占 {ev['short_video_ratio']*100:.0f}%"
                     f"；10 分钟以上长内容占 {ev.get('long_form_ratio',0)*100:.0f}%"
                     "；该数据源不提供单条观看进度，无法判断每条是否看完，"
                     "不要推测观看时长或完播情况")
    return "\n".join(lines)
