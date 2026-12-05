"""audit_log：操作审计的「哈希链」——改任何一条记录都能被检测出来。

原理（答辩讲这个）：
    日志1: {act, time, prev_hash:"0"}
    日志2: {act, time, prev_hash:sha256(日志1)}
    日志3: {act, time, prev_hash:sha256(日志2)}
校验时从头重算：任何一条被改动（哪怕一个字），后面所有哈希都对不上。

为什么不是普通日志：普通日志被改了你不知道；哈希链让篡改「可被发现」。
代码只有几十行，用的是标准库 hashlib，不引入任何依赖。

写入失败一律静默（审计不能影响主流程）；文件存 WORKSPACE/audit_chain.json，
与其它用户数据一样在用户目录、不进 git。
"""
import datetime
import hashlib
import json
import os

NAME = "audit_chain.json"
MAX = 500
GENESIS = "0" * 64


def _path(workspace):
    return os.path.join(workspace or "", NAME)


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load(workspace):
    try:
        with open(_path(workspace), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def record(workspace, action, detail="", actor="local"):
    """追加一条审计记录；prev_hash 接上一条的 hash。"""
    try:
        items = load(workspace)
        # 接上一条的 hash，形成链
        prev = items[-1].get("hash") if items and isinstance(items[-1], dict) else GENESIS
        if not prev:
            prev = GENESIS
        entry = {
            "n": len(items) + 1,
            "at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "act": str(action or "")[:80],
            "detail": str(detail or "")[:200],
            "actor": str(actor or "local")[:40],
            "prev_hash": prev,
        }
        # hash 覆盖记录内容 + 前一条 hash，改任何一个字段都会断链
        entry["hash"] = _digest(json.dumps(entry, sort_keys=True, ensure_ascii=False))
        items.append(entry)
        items = items[-MAX:]
        p = _path(workspace)
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
        return entry
    except Exception:
        return None


def verify(workspace):
    """从头重算哈希链。返回 {ok, count, broken_at}。"""
    items = load(workspace)
    if not items:
        return {"ok": True, "count": 0, "broken_at": 0, "note": "暂无审计记录"}
    prev = GENESIS
    for i, e in enumerate(items):
        if not isinstance(e, dict):
            return {"ok": False, "count": len(items), "broken_at": i + 1}
        if str(e.get("prev_hash") or "") != prev:
            return {"ok": False, "count": len(items), "broken_at": i + 1}
        h = e.get("hash")
        clone = {k: v for k, v in e.items() if k != "hash"}
        if _digest(json.dumps(clone, sort_keys=True, ensure_ascii=False)) != h:
            return {"ok": False, "count": len(items), "broken_at": i + 1}
        prev = h
    return {"ok": True, "count": len(items), "broken_at": 0}


def recent(workspace, limit=30):
    return list(reversed(load(workspace)))[:limit]
