"""把检测前的对话记录整理成各生成工具能直接用的「硬输入」。

以前对话记录只有两个去处：最后一句被拼进 identity（用户自述），
整段被 make_report 的「回应你的问题」拿去取 assistant 的话。
结果用户在前几轮说的身份、条件、想了解的方向，画像和破壁方案一概看不到。

这个模块只做两件不依赖模型的事：
1. brief()  把用户原话按时间排好，喂给画像 / 资源检索 / 报告的 prompt；
2. user_lines() 给报告的「你说了什么 → 这份报告怎么回应」对照卡取原文。
不总结、不改写、不替用户决定重点 —— 原话本身就是最不容易失真的个性化依据。
"""
import re

# 只用于报告里的落点匹配，避免「我的」「一下」这种碎片被当成关键词
_STOP = {
    "我的", "你的", "这个", "那个", "一下", "一些", "很多", "什么", "怎么", "为什么",
    "可以", "能否", "帮我", "我想", "我们", "自己", "现在", "还是", "就是", "但是",
    "因为", "所以", "而且", "然后", "直接", "已经", "这些", "那些", "一直", "可能",
}


def user_lines(dialog, limit=6, width=90):
    """按时间取用户原话；去重、压空白、截断，不改动措辞。"""
    out = []
    for d in dialog or []:
        if not isinstance(d, dict) or (d.get("role") or "") != "user":
            continue
        t = re.sub(r"\s+", " ", str(d.get("content") or "")).strip()
        if len(t) < 3 or t in out:
            continue
        out.append(t[:width])
        if len(out) >= limit:
            break
    return out


def brief(dialog, limit=6, width=90):
    """给模型看的对话原文块；没有对话时返回空串（不塞占位句）。"""
    lines = user_lines(dialog, limit=limit, width=width)
    if not lines:
        return ""
    return "用户对话记录（按时间，原话）：\n" + "\n".join(
        f"{i + 1}. {line}" for i, line in enumerate(lines))


def find_landing(line, asks=None, question_hits=None, plan=None, pool=None):
    """给一句用户原话找报告里的落点；找不到就如实说「作为画像输入」。

    用「反查」而不是「先抽关键词再搜」：拿原话里 8→3 字的连续片段去比报告里
    已经确定的结构（提问、真搜主题、动作、资源栏），命中哪个就报哪个。
    这样不依赖分词，也不会把用户没说过的词安到他头上。
    """
    asks = [str(a) for a in (asks or [])]
    hits = [h for h in (question_hits or []) if isinstance(h, dict)]
    plan = [str(p) for p in (plan or [])]
    labels = [str(g.get("label") or "") for g in (pool or []) if isinstance(g, dict)]

    # ① 这条就是用户提的问题：第五节逐条回应，可能还带真搜链接
    for i, q in enumerate(asks[:6]):
        if line == q or (len(line) >= 6 and (line in q or q in line)):
            h = hits[i] if i < len(hits) else None
            n = len([v for v in (h or {}).get("videos") or [] if isinstance(v, dict)]) if h else 0
            topic = str((h or {}).get("topic") or "").strip()
            tail = f" · 真搜「{topic}」{n} 条链接" if topic and n else " · 第五节逐条作答"
            return f"第五节「回应你的问题」第 {i + 1} 条{tail}"

    # ② 用原话的连续片段反查：先长后短，命中越具体越优先
    for size in range(min(8, len(line)), 2, -1):
        for start in range(0, len(line) - size + 1):
            frag = line[start:start + size].strip()
            if len(frag) < 3 or frag in _STOP:
                continue
            for i, p in enumerate(plan[:4]):
                if frag in p:
                    return f"破壁方案第 {i + 1} 条"
            for lab in labels:
                if frag in lab:
                    return f"资源池「{lab[:10]}」栏"
            for h in hits:
                if frag == str(h.get("topic") or ""):
                    return f"第五节真搜「{h.get('topic')}」的链接"

    return "茧型诊断的「自述与数据的差」· 画像生成时的输入"
