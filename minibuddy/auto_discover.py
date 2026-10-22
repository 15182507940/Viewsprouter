"""自动发现本机已有的观看记录文件。

目的：让用户「什么都不用做」。
程序在页面打开时扫一遍约定目录，发现可用的导出文件就自动入库，
用户只需要点一下「开始检测」。

安全边界（重要）：
  · 只读。不移动、不重命名、不删除任何文件。
  · 只扫约定目录，不递归、不遍历磁盘。
  · 只接受 .json / .csv / .txt，且大小在 30MB 以内。
  · 内容只在本地解析，不上传。
  · 每个文件用「路径 + 大小 + 修改时间」做指纹，导入过的记下来，不重复导入。
"""
import json
import os
import time

MAX_SIZE = 30 * 1024 * 1024
EXTS = (".json", ".csv", ".txt")
# 文件正在被写入时先跳过，避免读到半个文件
SETTLE_SECONDS = 4


def _fingerprint(path, st):
    return "%s|%d|%d" % (path, st.st_size, int(st.st_mtime))


def _load_state(state_path):
    try:
        with open(state_path, encoding="utf-8") as f:
            data = json.load(f)
        return {"seen": list(data.get("seen") or [])}
    except Exception:
        return {"seen": []}


def _save_state(state_path, state):
    try:
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def list_files(dirs):
    """列出候选目录里的记录类文件（不解析内容）。"""
    out = []
    for d in dirs:
        if not d or not os.path.isdir(d):
            continue
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for name in names:
            if not name.lower().endswith(EXTS):
                continue
            path = os.path.join(d, name)
            try:
                st = os.stat(path)
            except OSError:
                continue
            if st.st_size <= 0 or st.st_size > MAX_SIZE:
                continue
            out.append({
                "path": path,
                "name": name,
                "dir": d,
                "size": st.st_size,
                "mtime": int(st.st_mtime),
                "fingerprint": _fingerprint(path, st),
            })
    out.sort(key=lambda x: -x["mtime"])
    return out


def find_new(dirs, state_path, skip_recent_seconds=SETTLE_SECONDS):
    """挑出「没导入过、且已经写完」的文件，最新的在前。"""
    state = _load_state(state_path)
    seen = set(state["seen"])
    now = time.time()
    result = []
    for item in list_files(dirs):
        if item["fingerprint"] in seen:
            continue
        if now - item["mtime"] < skip_recent_seconds:
            continue        # 可能正在下载/写入
        result.append(item)
    return result, state


def mark_seen(state_path, state, fingerprint):
    """记下已处理过的文件。解析失败也记，避免每次刷新都重试同一个坏文件。"""
    if fingerprint not in state["seen"]:
        state["seen"].append(fingerprint)
        if len(state["seen"]) > 200:
            state["seen"] = state["seen"][-200:]
        _save_state(state_path, state)


def probe(path, parse):
    """用真正的解析器试一次，判断这个文件到底能不能用。

    返回 (rows, meta) 或 (None, None)。
    用同一套解析器做判断，可以避免「文件名像但内容是别的」的误判。
    """
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_SIZE + 1)
        if len(raw) > MAX_SIZE:
            return None, None
        for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            return None, None
        rows, err, meta = parse(text)
        if err or not rows:
            return None, None
        # 少于 3 条的不值得自动导入（大概率是模板或空表）
        if len(rows) < 3:
            return None, None
        return rows, meta
    except Exception:
        return None, None
