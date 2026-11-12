"""compute_metrics：调 C++ 引擎计算五维信息营养指标。覆盖「算数据」类。

引擎不存在时返回友好提示，不崩。
"""
import os
import json
import subprocess
from .base import Tool


class ComputeMetrics(Tool):
    name = "compute_metrics"
    display_name = "计算五维指标"
    category = "分析"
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
            import datetime as _dt
            with open(path, encoding="utf-8-sig") as fh:
                rows = list(_csv.DictReader(fh))
            metrics["platforms"] = sorted({(r.get("platform") or "").strip() for r in rows} - {""})

            # 数据构成：按来源（观看历史 / 点赞 / 收藏）分别统计条数与真实覆盖天数。
            # 报告必须能解释「选了 30 天，观看记录为什么只覆盖 1 天」——各平台保留窗口
            # 不一样（抖音观看历史接口只给最近约 500 条），不写清楚就会被当成数据造假。
            stats = {}
            for r in rows:
                src = (r.get("source") or "").strip() or "history"
                d = stats.setdefault(src, {"n": 0, "dates": [], "times": []})
                d["n"] += 1
                wt = (r.get("watched_at") or "").strip()
                day = wt[:10]
                if len(day) == 10 and day[4] == "-":
                    d["dates"].append(day)
                if len(wt) >= 19:
                    d["times"].append(wt)
            comp = []
            for src in ("history", "like", "favorite"):
                if src not in stats:
                    continue
                d = stats[src]
                ds = sorted(d["dates"])
                span = 0
                # 与 app._span_text / C++ 引擎同口径：首末时刻的真实间隔，向上取整
                ts_all = sorted(d.get("times") or [])
                if len(ts_all) >= 2:
                    try:
                        t1 = _dt.datetime.strptime(ts_all[0], "%Y-%m-%d %H:%M:%S")
                        t2 = _dt.datetime.strptime(ts_all[-1], "%Y-%m-%d %H:%M:%S")
                        secs = max(0, int((t2 - t1).total_seconds()))
                        span = max(1, (secs + 86399) // 86400)
                    except ValueError:
                        span = 0
                elif ds:
                    span = 1
                comp.append({"source": src, "n": d["n"],
                             "first": ds[0] if ds else "", "last": ds[-1] if ds else "",
                             "days": span})
            # 其它来源（B站插件导入等）统一挂在 history 名下，别丢
            for src, d in stats.items():
                if src in ("history", "like", "favorite"):
                    continue
                ds = sorted(d["dates"])
                comp.append({"source": src, "n": d["n"],
                             "first": ds[0] if ds else "", "last": ds[-1] if ds else "",
                             "days": 0})
            metrics["source_stats"] = comp
        except Exception:
            metrics["platforms"] = metrics.get("platforms") or []
            metrics["source_stats"] = []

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