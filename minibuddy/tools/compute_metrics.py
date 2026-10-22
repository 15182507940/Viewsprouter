"""compute_metrics：调 C++ 引擎计算五维信息营养指标。覆盖「算数据」类。

引擎不存在时返回友好提示，不崩。
"""
import os
import json
import subprocess
from .base import Tool


class ComputeMetrics(Tool):
    name = "compute_metrics"
    description = "调用 C++ 引擎批量计算信息营养五维指标（信息熵/多样性/重复率/深夜占比/收藏率）"
    parameters = {
        "path": {"type": "string", "description": "CSV 文件路径，传给引擎 stdin"},
    }

    def __init__(self, engine_path=None):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.engine_path = engine_path or os.path.join(here, "..", "cpp-engine", "engine.exe")

    def run(self, path="", **_):
        if not os.path.exists(self.engine_path):
            return {"ok": False, "fatal": True, "summary": "引擎未编译，请先运行 cpp-engine/build.bat",
                    "data": {}, "artifacts": []}
        if not path or not os.path.exists(path):
            return {"ok": False, "fatal": True, "summary": f"CSV 不存在：{path}", "data": {}, "artifacts": []}
        try:
            with open(path, encoding="utf-8-sig") as f:
                r = subprocess.run(
                    [self.engine_path], stdin=f, capture_output=True,
                    text=True, encoding="utf-8", timeout=10,
                )
        except subprocess.TimeoutExpired:
            return {"ok": False, "summary": "引擎执行超时(10s)", "data": {}, "artifacts": []}
        if r.returncode != 0:
            return {"ok": False, "summary": f"引擎返回错误：{r.stderr[:200]}", "data": {}, "artifacts": []}
        try:
            metrics = json.loads(r.stdout)
        except json.JSONDecodeError as e:
            return {"ok": False, "summary": f"引擎输出非 JSON：{e}", "data": {}, "artifacts": []}
        if "error" in metrics:
            return {"ok": False, "fatal": True, "summary": f"引擎报错：{metrics['error']}", "data": {}, "artifacts": []}

        # 引擎不算平台，这里补上：报告要靠它决定说「分区/UP 主」还是「分类/创作者」
        try:
            import csv as _csv
            with open(path, encoding="utf-8-sig") as fh:
                seen = {(row.get("platform") or "").strip() for row in _csv.DictReader(fh)}
            metrics["platforms"] = sorted(p for p in seen if p)
        except Exception:
            metrics["platforms"] = []

        # 五项指标只依赖 分类/作者/观看时间/是否收藏，这几个字段各平台都能稳定拿到；
        # 完播率因依赖不可靠的观看进度已被移除，不再告警。
        total = metrics.get("total", 0)
        return {
            "ok": True,
            "summary": (f"五维指标计算完成（熵{metrics.get('entropy',0):.2f} "
                        f"多样{metrics.get('diversity',0):.2f} "
                        f"收藏率{metrics.get('save_rate',0):.2f}，共 {total} 条）"),
            "data": metrics,
            "artifacts": [],
        }