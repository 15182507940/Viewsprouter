"""bubble_map：把「他已经在看什么」和「这一轮该给他看什么」分开算。

2026-11-15。用户原话：「为什么我们要信息破茧，而你总是做出更让人
困在茧里面的推荐呢？我看了美食比较多，结果你就推一堆美食？」

根因不是抓不到新内容，是排序口径反了：keyword_pool.cards() 的注释
写的是「熟词优先」，interests.branches() 又把熟词栏排前面、有记录的大类
默认展开。于是记录越偏，资源池越像记录的一面镜子——一个美食看得多的人，
打开资源池先看见三栏美食，破茧产品干的是加固茧房的活。

这一层不新增任何内容源，只做三件事：
  ① 算清 8 大类里哪些是「茧内」（有命中）、哪些是「空白」（0 命中）；
  ② 给每一栏关键词标出与茧的距离与可核验理由：茧内 / 半步 / 茧外；
  ③ 把「茧外优先」作为唯一默认顺序，并挑出 3 个破茧起点。

红线仍然守住：每一栏还是它自己那个词、自己那一类，栏里视频标题仍须
真的出现该词（由 keyword_pool.match 保证）。变的只是顺序和标注，
不换方向、不跨领域、不借别处内容凑数——这正是用户上一轮强调过的
「不要莫名其妙地跨领域」。陌生内容必须由用户看得懂的理由领出来。

数据不足（读不到可识别标题）时一律降级为「未判定」，不硬套茧房结论。
"""
from __future__ import annotations

try:
    from . import interests as I
except ImportError:                                   # 源码树 / 单文件直跑
    try:
        import interests as I                        # type: ignore
    except ImportError:
        import os as _os
        import sys as _sys
        _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
        import interests as I                        # type: ignore


ZONE_LABEL = {
    "outside": "茧外·新入口",
    "edge": "半步·同类新词",
    "inside": "茧内·同温层",
    "unknown": "未判定",
}
ZONE_RANK = {"outside": 0, "edge": 1, "inside": 2, "unknown": 3}
ZONE_ORDER = ("outside", "edge", "inside", "unknown")


def familiar(ev):
    """大类 -> {熟词: 命中次数}。与 keyword_pool.cards() 同口径。"""
    fam = {}
    try:
        p = I.detect(ev or {}, topn=80)
    except Exception:
        return fam
    for t in (p.get("tags") or []):
        gs = t.get("groups") or []
        w = str(t.get("tag") or "").strip()
        if gs and w:
            fam.setdefault(str(gs[0]), {})[w] = int(t.get("n") or 0)
    return fam


def profile(ev):
    """8 大类的命中分布 + 一句能自己核对的茧房结论。

    返回 counts / rows / covered / blank / top_group / top_share /
    narrow（茧房浓度 0-100）/ valid / one_line。
    """
    ev = ev or {}
    counts, rows = {}, []
    try:
        p = I.detect(ev, topn=80)
        for g in (p.get("groups") or []):
            counts[str(g.get("group") or "")] = int(g.get("n") or 0)
    except Exception:
        p = {}
    order = list(I.GROUP_ORDER)
    total = sum(counts.get(g, 0) for g in order)
    for g in order:
        n = counts.get(g, 0)
        rows.append({"group": g, "n": n,
                     "share": round(n / total, 4) if total else 0.0})
    # 按命中数从高到低摆：断崖式落差一眼可见，比按词表顺序更能看出茧的形状。
    rows.sort(key=lambda r: (-r["n"], r["group"]))
    hot = [r for r in rows if r["n"] > 0]
    cold = [r for r in rows if r["n"] == 0]
    top = max(rows, key=lambda r: r["n"]) if total else None
    top_group = top["group"] if top else ""
    top_share = top["share"] if top else 0.0
    covered, blank = len(hot), len(cold)
    # 浓度：头部大类占多少 + 8 类里空了多少。两者都高＝典型的窄而深。
    narrow = int(round(100 * (0.65 * top_share + 0.35 * blank / max(len(rows), 1)))) if total else 0
    valid = bool(total)
    if valid:
        one_line = (
            f'{len(rows)} 个大类里，你的记录只落在 <b>{covered}</b> 类；'
            f'「{top_group}」一类就占了 <b>{top_share * 100:.0f}%</b>，'
            f'另外 <b>{blank}</b> 类一次都没出现。'
            '下面先把没碰过的排前面——不是让你少看喜欢的，'
            '是让你多一个原来没有的入口。')
    else:
        one_line = ('这次没读到能识别的标题，暂时判断不了哪一类是茧内、'
                    '哪一类是茧外；资源池按原来的类目顺序摊开，不硬套结论。')
    return {
        "counts": counts, "rows": rows, "hot": hot, "cold": cold,
        "total": total, "covered": covered, "blank": blank,
        "top_group": top_group, "top_share": top_share,
        "narrow": narrow, "valid": valid, "one_line": one_line,
        "familiar": familiar(ev),
    }


def zone(word, group, prof, fam=None):
    """一栏关键词离茧有多远。理由必须落在本次真实记录的数字上。"""
    prof = prof or {}
    fam = prof.get("familiar") if fam is None else fam
    fam = fam or {}
    w, g = str(word or ""), str(group or "")
    if not prof.get("valid"):
        return {"zone": "unknown", "zone_label": ZONE_LABEL["unknown"],
                "why": "这次没读到可识别的标题，先不判断这一栏是茧内还是茧外。"}
    n = int((fam.get(g) or {}).get(w, 0) or 0)
    if n > 0:
        return {"zone": "inside", "zone_label": ZONE_LABEL["inside"],
                "why": f'你的记录里「{w}」出现 {n} 次。这一栏是同温层，'
                       '想加深可以点，但它不会帮你破茧。'}
    g_n = int(prof.get("counts", {}).get(g, 0) or 0)
    if g_n > 0:
        return {"zone": "edge", "zone_label": ZONE_LABEL["edge"],
                "why": f'「{g}」这类你命中 {g_n} 次，但没碰过「{w}」：'
                       '同一大类里的新词，算往外跨半步。'}
    return {"zone": "outside", "zone_label": ZONE_LABEL["outside"],
            "why": f'「{g}」在你这次记录里 0 次命中，是 8 类里的一片空白；'
                   f'「{w}」是一个原来没有的入口。'}


def annotate(tree, ev=None, prof=None):
    """给树枝的每个关键词节点标距离，并整棵树改成「茧外优先」。

    原地修改并返回 (tree, prof, zone_counts)。树枝数据 HTML / Word 共用，
    所以两边天然同口径。
    """
    prof = prof or profile(ev)
    fam = prof.get("familiar") or {}
    counts = {z: 0 for z in ZONE_ORDER}
    for br in (tree or []):
        g = str(br.get("group") or "")
        cold = int(prof.get("counts", {}).get(g, 0) or 0) == 0 and bool(prof.get("valid"))
        br["bubble"] = {
            "n": int(prof.get("counts", {}).get(g, 0) or 0),
            "cold": cold,
            "share": next((r["share"] for r in prof.get("rows", [])
                           if r["group"] == g), 0.0),
        }
        nodes = br.get("tags") or []
        for t in nodes:
            t.update(zone(t.get("tag"), g, prof, fam))
            counts[t["zone"]] = counts.get(t["zone"], 0) + 1
        nodes.sort(key=lambda t: (ZONE_RANK.get(t.get("zone"), 3),
                                  -(int(t.get("n") or 0)), str(t.get("tag") or "")))
        # 大类的距离 = 它旗下最远的那一栏；空白大类整体算茧外。
        br["zone"] = (min((t.get("zone") for t in nodes),
                          key=lambda z: ZONE_RANK.get(z, 3)) if nodes
                      else ("outside" if cold else "inside"))
        br["zone_label"] = ZONE_LABEL.get(br["zone"], ZONE_LABEL["unknown"])
    # 空白大类排最前，其次按最远的一栏，再按类目名稳定排序。
    (tree or []).sort(key=lambda b: (
        0 if b.get("bubble", {}).get("cold") else 1,
        ZONE_RANK.get(b.get("zone"), 3),
        str(b.get("group") or "")))
    return tree, prof, counts


def starts(tree, n=3):
    """挑 n 个「先走这三步」：优先茧外、每个起点来自不同大类。

    每条都带一条真实视频（标题 + 链接），不是空泛的行动建议。
    """
    cand = []
    for br in (tree or []):
        for t in (br.get("tags") or []):
            z = t.get("zone")
            if z not in ("outside", "edge") or not (t.get("items") or []):
                continue
            cand.append((0 if z == "outside" else 1, br, t))
    cand.sort(key=lambda x: (x[0], str(x[1].get("group") or ""),
                             str(x[2].get("tag") or "")))
    out, used = [], set()
    for _rank, br, t in cand:
        g = str(br.get("group") or "")
        if g in used:
            continue
        it = (t.get("items") or [])[0]
        v = it.get("video") or {}
        out.append({
            "group": g, "word": str(t.get("tag") or ""),
            "zone": t.get("zone"), "zone_label": t.get("zone_label"),
            "why": t.get("why", ""), "title": str(v.get("title") or ""),
            "url": str(v.get("url") or ""),
        })
        used.add(g)
        if len(out) >= n:
            break
    return out


def describe(prof, counts):
    """给资源池导语用的一句对比：把旧口径的问题摊开说清。"""
    p = prof or {}
    if not p.get("valid"):
        return ""
    ins = int((counts or {}).get("inside", 0) or 0)
    out = int((counts or {}).get("outside", 0) or 0)
    edg = int((counts or {}).get("edge", 0) or 0)
    tot = ins + out + edg
    if not tot:
        return ""
    return (f'这一轮 {tot} 栏里，<b>{out}</b> 栏是 8 类里的空白入口、'
            f'<b>{edg}</b> 栏是同类新词、只有 <b>{ins}</b> 栏是你看过的熟词。'
            '旧版按「熟词优先」排，越偏食的人越先看见自己已经看过的东西；'
            '现在把新入口放在最前面。')
