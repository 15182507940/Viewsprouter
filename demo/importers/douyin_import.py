# -*- coding: utf-8 -*-
"""
通用观看记录导入器（自研，无任何第三方采集代码）

职责：把「用户自己导出的文件」解析成统一记录格式，供统计引擎消费。
支持三类输入：
  1. 抖音导出 JSON（schemaVersion 2，records.{watch_history,liked_videos,favorite_videos}）
  2. 任意结构的 JSON —— 字段嗅探，自动找列表、自动映射列名
  3. CSV / TSV —— 表头嗅探

设计原则：
  - 只读本地文件，不发任何网络请求，不碰任何平台接口
  - 认不出的字段跳过，不猜；认得出的按别名表映射
  - 时间在导入阶段统一成 ISO8601 本地时间字符串

用法（命令行）：
    python douyin_import.py 输入文件 [-o 输出.csv] [--part watch_history]
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import sys
from datetime import datetime, timezone, timedelta

CST = timezone(timedelta(hours=8))

# ---------------------------------------------------------------- 字段别名表
# 统一记录格式 -> 可能出现的原始字段名（小写比较，忽略 _ - 空格）
FIELD_ALIASES = {
    "video_id":   ["videoid", "video_id", "awemeid", "aweme_id", "itemid", "作品id", "视频id"],
    "title":      ["title", "desc", "description", "text", "caption", "标题", "视频标题", "作品标题", "内容"],
    "author":     ["author", "authorname", "author_name", "nickname", "nick_name",
                   "creator", "creatorname", "username", "作者", "创作者", "昵称", "up主"],
    "author_id":  ["authorid", "author_id", "secuid", "sec_uid", "uid", "userid", "作者id", "up主id"],
    "url":        ["url", "link", "shareurl", "share_url", "videourl", "video_url", "链接", "视频链接"],
    "occurred_at": ["occurredat", "occurred_at", "createtime", "create_time", "timestamp", "ts",
                    "time", "date", "datetime", "watchtime", "watch_time", "viewtime",
                    "时间", "观看时间", "发布时间", "日期"],
    "duration":   ["duration", "videoduration", "video_duration", "length", "时长", "视频时长"],
    "category":   ["category", "categories", "tag", "tags", "genre", "typename", "分类", "品类", "标签"],
}

# 已知"这是抖音官方/第三方导出结构"的特征
KNOWN_PARTS = {
    "watch_history":   "watch",     # 观看
    "liked_videos":    "like",      # 点赞
    "favorite_videos": "favorite",  # 收藏
    "collect_videos":  "favorite",
    "history":         "watch",
}


def _norm_key(k: str) -> str:
    return re.sub(r"[\s_\-]", "", str(k)).lower()


def _build_reverse_alias() -> dict:
    rev = {}
    for canon, aliases in FIELD_ALIASES.items():
        for a in aliases:
            rev[_norm_key(a)] = canon
    return rev


REV = _build_reverse_alias()


# ---------------------------------------------------------------- 时间归一化
def parse_time(value) -> str | None:
    """把各种时间表示统一成 'YYYY-MM-DD HH:MM:SS'（东八区）"""
    if value in (None, "", 0, "0"):
        return None

    # 时间戳（秒 / 毫秒 / 微秒）
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
        try:
            n = float(value)
            if n > 1e17:
                n /= 1e6          # 微秒
            elif n > 1e14:
                n /= 1e3          # 毫秒
            if n <= 0:
                return None
            return datetime.fromtimestamp(n, CST).strftime("%Y-%m-%d %H:%M:%S")
        except (ValueError, OSError, OverflowError):
            return None

    s = str(value).strip()
    # ISO8601
    iso = s.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=CST)
        return dt.astimezone(CST).strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        pass

    # 常见中文/数字格式
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%Y-%m-%d %H:%M",
                "%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日", "%Y%m%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    return None


# ---------------------------------------------------------------- 记录归一化
def normalize_item(item: dict, default_part: str = "watch") -> dict:
    """把一个原始 dict 映射成统一记录"""
    out = {
        "video_id": "", "title": "", "author": "", "author_id": "",
        "url": "", "occurred_at": "", "duration": 0, "category": "",
        "part": default_part,
    }
    for k, v in item.items():
        canon = REV.get(_norm_key(k))
        if canon is None:
            continue
        if canon == "occurred_at":
            t = parse_time(v)
            if t:
                out["occurred_at"] = t
        elif canon == "duration":
            try:
                out["duration"] = int(float(v))
            except (TypeError, ValueError):
                pass
        else:
            if v is not None and str(v).strip():
                out[canon] = str(v).strip()
    return out


def score_list(records: list) -> int:
    """这个列表像不像'观看记录'？命中的规范字段越多分越高"""
    if not records or not isinstance(records[0], dict):
        return 0
    keys = {_norm_key(k) for k in records[0]}
    return sum(1 for a in REV if a in keys)


def find_record_lists(node, path="") -> list[tuple[str, list]]:
    """递归找所有'像记录列表'的数组，返回 [(路径, 列表)]"""
    found = []
    if isinstance(node, dict):
        for k, v in node.items():
            found.extend(find_record_lists(v, f"{path}.{k}" if path else k))
    elif isinstance(node, list):
        if node and isinstance(node[0], dict) and score_list(node) >= 2:
            found.append((path or "root", node))
    return found


# ---------------------------------------------------------------- 各类输入
def load_json(path: str) -> dict[str, list]:
    with io.open(path, encoding="utf-8-sig") as f:
        data = json.load(f)

    buckets: dict[str, list] = {}

    # 1) 已知结构：records.{watch_history,...}
    if isinstance(data, dict) and isinstance(data.get("records"), dict):
        for part, items in data["records"].items():
            if not isinstance(items, list):
                continue
            key = KNOWN_PARTS.get(part, part)
            buckets.setdefault(key, [])
            buckets[key].extend(normalize_item(i, key) for i in items if isinstance(i, dict))
        if buckets:
            return buckets

    # 2) 顶层直接是列表
    if isinstance(data, list):
        buckets["watch"] = [normalize_item(i, "watch") for i in data if isinstance(i, dict)]
        return buckets

    # 3) 字段嗅探：找最像的那个/那些列表
    candidates = find_record_lists(data)
    if not candidates:
        raise ValueError("JSON 里找不到任何像「记录列表」的数组（需要对象数组且至少命中 2 个已知字段）")
    candidates.sort(key=lambda x: -len(x[1]))
    for name, items in candidates[:3]:
        key = KNOWN_PARTS.get(name, "watch")
        buckets.setdefault(key, [])
        buckets[key].extend(normalize_item(i, key) for i in items)
    return buckets


def load_csv(path: str) -> dict[str, list]:
    with io.open(path, encoding="utf-8-sig", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        delim = "\t" if sample.count("\t") > sample.count(",") else ","
        rows = list(csv.DictReader(f, delimiter=delim))
    if not rows:
        raise ValueError("CSV 没有数据行")
    records = [normalize_item(r, "watch") for r in rows]
    return {"watch": records}


def load(path: str) -> dict[str, list]:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        return load_json(path)
    if ext in (".csv", ".tsv", ".txt"):
        return load_csv(path)
    raise ValueError(f"不支持的文件类型：{ext}（只支持 .json / .csv / .tsv）")


# ---------------------------------------------------------------- 输出
CSV_HEADER = ["part", "video_id", "title", "author", "author_id",
              "url", "occurred_at", "duration", "category"]


def to_csv(buckets: dict[str, list], out_path: str) -> int:
    n = 0
    with io.open(out_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_HEADER, extrasaction="ignore")
        w.writeheader()
        for part in sorted(buckets):
            for r in buckets[part]:
                w.writerow(r)
                n += 1
    return n


def summary(buckets: dict[str, list]) -> str:
    lines = []
    for part in sorted(buckets):
        items = buckets[part]
        times = [i["occurred_at"] for i in items if i["occurred_at"]]
        lines.append(
            f"  {part:<10} {len(items):>5} 条"
            + (f"   时间范围 {min(times)} ~ {max(times)}" if times else "   无有效时间")
        )
    return "\n".join(lines)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    src = sys.argv[1]
    out = None
    if "-o" in sys.argv:
        out = sys.argv[sys.argv.index("-o") + 1]

    buckets = load(src)
    print(f"来源：{src}")
    print(summary(buckets))
    if out:
        n = to_csv(buckets, out)
        print(f"\n已导出 {n} 条 -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
