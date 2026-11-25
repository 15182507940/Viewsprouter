"""read_records：读取观看记录 CSV，校验字段完整性。覆盖「读文件」类。"""
import os
from .base import Tool

REQUIRED_FIELDS = ["title", "platform", "category", "duration_sec",
                   "watched_sec", "watched_at", "liked", "saved", "finished"]


class ReadRecords(Tool):
    name = "read_records"
    display_name = "读取观看记录"
    category = "数据"
    needs = ("default_path",)
    description = "读取观看记录 CSV 文件，解析并校验 9 个字段完整性，返回记录列表"
    parameters = {
        "path": {"type": "string", "description": "CSV 文件路径"},
    }

    def __init__(self, default_path=None):
        # 本次任务真实的数据文件。模型给的路径不存在时用它兜底——
        # 否则模型一猜路径（如 workspace/watch_history.csv）就整单 fatal。
        self.default_path = default_path

    def _fallback(self):
        d = self.default_path
        return d if (d and os.path.exists(d)) else ""

    def run(self, path="", **_):
        path = (path or "").strip()
        note = ""
        if not path or not os.path.exists(path):
            fb = self._fallback()
            if fb:
                # 没传路径是正常情况（刚 collect_bilibili 采完，模型只写了个空 path）：
                # 说成「路径不存在」会让看步骤卡的人以为出错了。
                note = ("（用本次数据源读的记录）" if not path
                        else "（模型给的路径 %s 不存在，已改用本次数据源）" % path)
                path = fb
            elif not path:
                return {"ok": False, "fatal": True, "summary": "未提供文件路径",
                        "data": {}, "artifacts": []}
            else:
                return {"ok": False, "fatal": True, "summary": f"文件不存在：{path}",
                        "data": {}, "artifacts": []}
        import csv
        try:
            with open(path, encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
        except Exception as e:
            return {"ok": False, "fatal": True, "summary": f"CSV 读取失败：{e}", "data": {}, "artifacts": []}
        if not rows:
            return {"ok": False, "fatal": True,
                    "summary": "CSV 里没有任何记录（只有表头或空文件）。请换一份有数据的观看记录再试。",
                    "data": {}, "artifacts": []}
        missing = [fld for fld in REQUIRED_FIELDS if fld not in rows[0]]
        if missing:
            return {"ok": False, "fatal": True,
                    "summary": f"CSV 缺少必需字段 {missing}，需要 9 列：{', '.join(REQUIRED_FIELDS)}",
                    "data": {"missing": missing}, "artifacts": []}
        # 品类统计走「归并」口径：抖音采集的 category 列里混着大量话题标签，
        # 原样统计能出 470+ 个「品类」，既让模型看到一堆噪声，也和报告里的
        # 品类分布对不上。归并规则与 compute_metrics 共用同一份实现。
        try:
            from .compute_metrics import _fold_categories
            cats = dict(_fold_categories(rows, {}).get("cat_counts") or {})
        except Exception:
            cats = {}
        if not cats:                                  # 归并不可用时退回原始统计
            for r in rows:
                cats[r["category"]] = cats.get(r["category"], 0) + 1
        return {
            "ok": True,
            "summary": f"读取 {len(rows)} 条记录，{len(cats)} 个品类，9 字段校验通过{note}",
            "data": {"count": len(rows), "categories": cats, "path": path},
            "artifacts": [],
        }