"""resource_feedback：用户对单条资源的「有用 / 没用」反馈。

设计边界（很重要，别越界）：
1. 反馈只影响**推荐顺序**，不改变候选来源、不删除条目——所有条目仍来自真实搜索。
2. 反馈按会话隔离，存 sessions/<sid>/feedback.json，与采集数据同一套规则。
3. 「没用」的条目仍在池子里（用户可能改主意），只是排到后面并标灰。
4. 文件读写失败一律静默降级成「无反馈」，绝不让报告生成失败。
"""
import json
import os
import re

NAME = "feedback.json"
_SID_OK = re.compile(r"[^A-Za-z0-9_-]")
_GOOD = {"up", "useful", "good", "1", "yes", "有用"}
_BAD = {"down", "useless", "bad", "0", "no", "没用"}


def folder(workspace, session_id=None):
    sid = _SID_OK.sub("", str(session_id or ""))[:64] or "default"
    return os.path.join(workspace or "", "sessions", sid) if sid != "default" else (workspace or "")


def load(workspace, session_id=None):
    p = os.path.join(folder(workspace, session_id), NAME)
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def vote_key(item):
    """一条资源的稳定标识：优先 bvid / 视频 URL，其次 作者+标题。"""
    if not isinstance(item, dict):
        return ""
    v = item.get("video") or {}
    for x in (v.get("bvid"), v.get("url"), item.get("url"), v.get("href")):
        s = str(x or "").strip()
        if s:
            m = re.search(r"(BV[0-9A-Za-z]{10})", s)
            return (m.group(1) if m else s)[:160]
    who = str(item.get("who") or v.get("author") or "").strip()
    title = str(v.get("title") or item.get("title") or "").strip()
    return (who + "|" + title)[:160] if (who or title) else ""


def set_vote(workspace, session_id, key, value):
    """写入一条反馈；key 为空直接拒绝。返回 (ok, 当前状态)。"""
    key = str(key or "").strip()[:160]
    if not key:
        return False, ""
    v = str(value or "").strip().lower()
    if v not in _GOOD and v not in _BAD:
        return False, ""
    state = "up" if v in _GOOD else "down"
    d = load(workspace, session_id)
    # 再点一次同样的按钮 = 撤销，避免用户误点后没法反悔
    if d.get(key) == state:
        d.pop(key, None)
        state = ""
    else:
        d[key] = state
    try:
        base = folder(workspace, session_id)
        os.makedirs(base, exist_ok=True)
        p = os.path.join(base, NAME)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
        return True, state
    except (OSError, TypeError, ValueError):
        return False, ""


def score(item, votes):
    """反馈排序权重：有用 +1，没用 -1，没投过 0。"""
    k = vote_key(item)
    if not k or not votes:
        return 0
    s = votes.get(k)
    return 1 if s == "up" else (-1 if s == "down" else 0)


def apply(groups, votes, enabled=True):
    """对资源池每组条目就地重排：有用靠前、没用靠后，组内保持原顺序。

    只排序，不删条目、不改内容——渲染层照旧把真实来源徽标显示出来。
    """
    if not enabled or not votes:
        return groups
    for g in groups or []:
        items = g.get("items") or []
        if not items:
            continue
        g["items"] = sorted(items, key=lambda it: -score(it, votes))
    return groups
