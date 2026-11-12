"""query_records：对观看记录做聚合查询，回答「我常看谁 / 深夜看了多少」这类问题。

为什么单独做这个工具：
    以前对话里想回答「我最常看哪个分区」，只能把整条流水线（算指标 → 画像 → 检索 → 报告）
    跑一遍，既慢又贵，还得先有一份报告。
    这个工具只读 CSV、只做聚合，一次调用就能给出可引用的真实数字，不产出文件。

它是只读工具：不写文件（除非显式要求导出 CSV），不覆盖任何东西，对话里可以放心多次调用。
"""
import os
import csv
import datetime
import collections

from .base import Tool

try:
    from sandbox import check as _sandbox_check
except ImportError:                    # 以 minibuddy.tools 包形式导入时
    from ..sandbox import check as _sandbox_check

# 分组维度 → 取值方法
_GROUP_KEYS = ("category", "author", "platform", "source", "hour", "weekday", "month", "date")

_WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

# 导出 CSV 的表头
_CSV_HEAD = ["分组", "条数", "占比", "平均时长(秒)", "总时长(秒)"]


def _parse_dt(s):
    """宽松解析 watched_at：支持 秒/分/日 三种精度，失败返回 None。"""
    s = (s or "").strip()
    if not s:
        return None
    for fmt, cut in (("%Y-%m-%d %H:%M:%S", 19), ("%Y-%m-%d %H:%M", 16), ("%Y-%m-%d", 10)):
        try:
            return datetime.datetime.strptime(s[:cut], fmt)
        except ValueError:
            continue
    return None


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


class QueryRecords(Tool):
    name = "query_records"
    display_name = "查观看记录"
    category = "数据"
    needs = ("workspace", "default_path")
    description = (
        "对观看记录做聚合统计（只读，不出报告）：按 分区/作者/平台/来源/小时/星期/月份/日期 分组，"
        "统计条数、占比、平均时长、总时长；可加关键词过滤和最近 N 天。"
        "回答「我最常看哪个分区」「哪些 UP 主看得最多」「我几点刷得最多」这类问题用它，"
        "不要为了一个统计数字去跑整条报告流水线。"
    )
    parameters = {
        "group_by": {"type": "string",
                     "description": "分组维度：category(分区) / author(作者) / platform(平台) / "
                                    "source(来源:history/like/favorite) / hour(小时) / weekday(星期) / "
                                    "month(月份) / date(日期)，默认 category"},
        "source": {"type": "string",
                   "description": "只看某个来源：history(观看历史) / like(点赞) / favorite(收藏) / all(全部，默认)"},
        "keyword": {"type": "string", "description": "标题或作者包含该关键词才统计，留空不过滤"},
        "days": {"type": "integer", "description": "只看最近 N 天，0 或不传表示全部"},
        "order": {"type": "string",
                  "description": "排序依据：count(条数，默认) / total_duration(总时长) / avg_duration(平均时长)"},
        "limit": {"type": "integer", "description": "返回前 N 组，默认 10，最多 50"},
        "path": {"type": "string", "description": "CSV 路径，通常不传（自动用本次数据源）"},
        "save_csv": {"type": "boolean", "description": "是否把结果导出成 CSV 表格文件（默认否）"},
        "filename": {"type": "string", "description": "导出 CSV 时的文件名，如 分区统计.csv"},
    }

    def __init__(self, workspace=None, default_path=None):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.workspace = workspace or os.path.join(here, "workspace")
        self.default_path = default_path

    # ---------- 读数据 ----------
    def _resolve(self, path):
        cands = []
        if path:
            cands.append(path)
        if self.default_path:
            cands.append(self.default_path)
        for p in cands:
            if p and os.path.exists(p):
                return p
        return ""

    def _load(self, path):
        with open(path, encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))

    # ---------- 分组 ----------
    def _key_of(self, row, group_by):
        """返回 (分组标签, 是否命中时间字段)。时间类维度没有时间戳时返回 (None, False)。"""
        if group_by in ("category", "author", "platform", "source"):
            return ((row.get(group_by) or "").strip() or "未知"), True
        dt = _parse_dt(row.get("watched_at"))
        if dt is None:
            return None, False
        if group_by == "hour":
            return f"{dt.hour:02d}:00", True
        if group_by == "weekday":
            return _WEEKDAY_CN[dt.weekday()], True
        if group_by == "month":
            return dt.strftime("%Y-%m"), True
        if group_by == "date":
            return dt.strftime("%Y-%m-%d"), True
        return None, False

    def run(self, group_by="category", source="all", keyword="", days=0, order="count",
            limit=10, path="", save_csv=False, filename="", **_):
        group_by = (group_by or "category").strip().lower()
        if group_by not in _GROUP_KEYS:
            return {"ok": False,
                    "summary": f"不支持的分组维度「{group_by}」，可用：{'、'.join(_GROUP_KEYS)}",
                    "data": {"allowed": list(_GROUP_KEYS)}, "artifacts": []}
        order = (order or "count").strip().lower()
        if order not in ("count", "total_duration", "avg_duration"):
            order = "count"
        try:
            limit = max(1, min(50, int(limit or 10)))
        except (TypeError, ValueError):
            limit = 10
        try:
            days = max(0, int(days or 0))
        except (TypeError, ValueError):
            days = 0
        source = (source or "all").strip().lower()
        kw = (keyword or "").strip().lower()

        p = self._resolve((path or "").strip())
        if not p:
            return {"ok": False, "fatal": True,
                    "summary": "还没有可查询的观看记录，请先采集或导入数据。",
                    "data": {}, "artifacts": []}
        try:
            rows = self._load(p)
        except Exception as e:
            return {"ok": False, "fatal": True, "summary": f"读取记录失败：{e}", "data": {}, "artifacts": []}
        if not rows:
            return {"ok": False, "fatal": True, "summary": "记录文件是空的（只有表头）。",
                    "data": {}, "artifacts": []}

        cutoff = None
        if days:
            cutoff = datetime.datetime.now() - datetime.timedelta(days=days)

        stat = collections.defaultdict(lambda: {"count": 0, "dur": 0.0})
        used = 0
        skipped_time = 0
        for r in rows:
            if source != "all" and (r.get("source") or "history").strip().lower() != source:
                continue
            if kw:
                blob = ((r.get("title") or "") + " " + (r.get("author") or "")).lower()
                if kw not in blob:
                    continue
            if cutoff is not None:
                dt = _parse_dt(r.get("watched_at"))
                if dt is None or dt < cutoff:
                    continue
            key, timed = self._key_of(r, group_by)
            if key is None:
                skipped_time += 1
                continue
            d = stat[key]
            d["count"] += 1
            d["dur"] += max(0.0, _num(r.get("duration_sec")))
            used += 1

        if not used:
            hint = ""
            if group_by in ("hour", "weekday", "month", "date"):
                hint = "（该维度需要观看时间，而这份数据没有时间字段，可以换成 category/author/platform）"
            return {"ok": False,
                    "summary": f"按当前条件没有匹配到记录{hint}",
                    "data": {"total_rows": len(rows)}, "artifacts": []}

        groups = []
        for k, d in stat.items():
            n = d["count"]
            groups.append({
                "key": k, "count": n,
                "share": round(n / used, 4),
                "avg_duration": round(d["dur"] / n, 1),
                "total_duration": round(d["dur"], 1),
            })
        groups.sort(key=lambda g: (-g[order], g["key"]))
        top = groups[:limit]

        dim_cn = {"category": "分区", "author": "作者", "platform": "平台", "source": "来源",
                  "hour": "小时", "weekday": "星期", "month": "月份", "date": "日期"}[group_by]
        head = "、".join(f"{g['key']} {g['count']}条({g['share']*100:.0f}%)" for g in top[:5])
        scope = f"最近{days}天" if days else "全部"
        summary = (f"按{dim_cn}统计（{scope}，命中 {used} 条，共 {len(groups)} 组）：{head}"
                   + ("…" if len(groups) > 5 else ""))
        if skipped_time:
            summary += f"；另有 {skipped_time} 条缺时间未计入"

        data = {
            "group_by": group_by, "group_label": dim_cn, "source": source, "keyword": keyword,
            "days": days, "order": order, "matched": used, "group_count": len(groups),
            "groups": top, "path": p,
        }
        artifacts = []

        if save_csv:
            fname = (filename or f"查询-{dim_cn}统计-{datetime.datetime.now().strftime('%Y%m%d-%H%M')}.csv").strip()
            if not fname.lower().endswith(".csv"):
                fname += ".csv"
            out, err = _sandbox_check(self.workspace, fname)
            if err:
                data["csv_error"] = err
                summary += f"（导出被拦下：{err}）"
            else:
                try:
                    os.makedirs(self.workspace, exist_ok=True)
                    with open(out, "w", encoding="utf-8-sig", newline="") as fh:
                        w = csv.writer(fh)
                        w.writerow([dim_cn] + _CSV_HEAD[1:])
                        for g in groups:
                            w.writerow([g["key"], g["count"], f"{g['share']*100:.1f}%",
                                        g["avg_duration"], g["total_duration"]])
                    name = os.path.basename(out)
                    data["csv"] = {"filename": name, "url": f"/api/artifact/{name}", "rows": len(groups)}
                    artifacts.append(name)
                    summary += f"；已导出表格 {name}"
                except Exception as e:
                    data["csv_error"] = str(e)
                    summary += f"（导出失败：{e}）"

        return {"ok": True, "summary": summary, "data": data, "artifacts": artifacts}
