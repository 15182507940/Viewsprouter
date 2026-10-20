"""read_records：读取观看记录 CSV，校验字段完整性。覆盖「读文件」类。"""
import os
from .base import Tool

REQUIRED_FIELDS = ["title", "platform", "category", "duration_sec",
                   "watched_sec", "watched_at", "liked", "saved", "finished"]


class ReadRecords(Tool):
    name = "read_records"
    description = "读取观看记录 CSV 文件，解析并校验 9 个字段完整性，返回记录列表"
    parameters = {
        "path": {"type": "string", "description": "CSV 文件路径"},
    }

    def run(self, path="", **_):
        if not path:
            return {"ok": False, "summary": "未提供文件路径", "data": {}, "artifacts": []}
        if not os.path.exists(path):
            return {"ok": False, "summary": f"文件不存在：{path}", "data": {}, "artifacts": []}
        import csv
        with open(path, encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        if not rows:
            return {"ok": False, "summary": "CSV 为空，未读到记录", "data": {}, "artifacts": []}
        missing = [fld for fld in REQUIRED_FIELDS if fld not in rows[0]]
        if missing:
            return {"ok": False, "summary": f"缺少字段：{missing}", "data": {"missing": missing}, "artifacts": []}
        cats = {}
        for r in rows:
            cats[r["category"]] = cats.get(r["category"], 0) + 1
        return {
            "ok": True,
            "summary": f"读取 {len(rows)} 条记录，{len(cats)} 个品类，9 字段校验通过",
            "data": {"count": len(rows), "categories": cats, "path": path},
            "artifacts": [],
        }