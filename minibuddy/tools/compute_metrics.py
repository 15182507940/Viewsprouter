"""compute_metrics：调 C++ 引擎计算五维信息营养指标。覆盖「算数据」类。

引擎不存在时返回友好提示，不崩。
"""
import os
import json
import math
import subprocess
from .base import Tool


def _category_keywords():
    """六类关键词表（与抖音导入共用同一份，避免两套标准打架）。"""
    try:
        from ..douyin_import import CATEGORY_KEYWORDS
    except Exception:
        try:
            from douyin_import import CATEGORY_KEYWORDS      # 被当独立脚本加载
        except Exception:
            CATEGORY_KEYWORDS = {}
    pairs = []
    for cat, words in (CATEGORY_KEYWORDS or {}).items():
        for w in words:
            if w:
                pairs.append((str(w).lower(), cat))
    pairs.sort(key=lambda x: -len(x[0]))                     # 「猫和老鼠」先于「猫」
    return pairs


def _fold_categories(rows, metrics):
    """把「碎标签品类」归并成可读的少数几类，并重算熵/多样性。

    背景：抖音采集允许把话题标签兜底写进 category（用户 2026-11-16 要求
    「尽量不要出现『其他』，视频也是有标签的」）。1800 条能出现 470+ 个品类，
    其中 400 多个只出现 1 次——图表里就是几百根 0.06% 的细条，品类分布彻底
    失去意义，熵和多样性也被长尾抬高。
    做法：① 能对上六类关键词的归回六类；② 其余标签保留有量的头部；
    ③ 长尾并入「其他」；④ 用归并后的分布覆盖 category_dist 并重算两项指标。
    """
    pairs = _category_keywords()
    watch = [r for r in rows
             if (r.get("source") or "").strip() not in ("fav", "favorite", "like")]
    if not watch:
        return metrics

    def to_cat(row):
        text = ((row.get("category") or "") + " " + (row.get("title") or "")).lower()
        for w, cat in pairs:
            if w in text:
                return cat
        lab = (row.get("category") or "").strip().lstrip("#").strip()
        return lab if lab and len(lab) <= 12 else "其他"

    counts = {}
    for r in watch:
        c = to_cat(r)
        counts[c] = counts.get(c, 0) + 1
    total = sum(counts.values())
    if not total:
        return metrics

    base = {"生活", "知识", "游戏", "娱乐", "科技", "纪录", "其他"}
    merged = {}
    for c, n in counts.items():
        keep = c in base or n >= 15 or (n / total) >= 0.012
        key = c if keep else "其他"
        merged[key] = merged.get(key, 0) + n

    dist = {k: round(v / total, 4) for k, v in sorted(merged.items(), key=lambda kv: -kv[1])}
    metrics["category_dist"] = dist
    metrics["cat_counts"] = dict(merged)          # 条数版，给 read_records 等工具用
    metrics["cat_raw_kinds"] = len(counts)         # 归并前的原始标签数（诊断用）
    entropy = 0.0
    for p in dist.values():
        if p > 0:
            entropy -= p * math.log(p)
    if len(dist) > 1:
        entropy /= math.log(float(len(dist)))
    metrics["entropy"] = round(entropy, 4)
    metrics["diversity"] = round(1.0 - sum(p * p for p in dist.values()), 4)
    metrics["cat_kinds"] = len(dist)
    return metrics


class ComputeMetrics(Tool):
    name = "compute_metrics"
    display_name = "计算五维指标"
    category = "分析"
    description = "调用 C++ 引擎计算信息指标（信息熵/多样性/重复率/深夜占比/收藏率），并补算连刷深度"
    parameters = {
        "path": {"type": "string", "description": "CSV 文件路径，传给引擎 stdin"},
    }

    def __init__(self, engine_path=None):
        try:
            import runtime_paths as P
            default_engine = P.ENGINE
        except ImportError:                    # 被当独立脚本加载时的兜底
            here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            default_engine = os.path.join(here, "..", "cpp-engine", "engine.exe")
        self.engine_path = engine_path or default_engine

    @staticmethod
    def _watch_only(path):
        """返回 (送进引擎的 CSV, 被剔掉的收藏条数)。没有收藏时原样返回。

        收藏条目代表「兴趣」，不代表「看」。引擎只在时段和收藏率上排除了它们，
        品类分布 / 熵 / 多样性 / 重复率仍会把它们算进「你在看什么」——
        收藏夹几百条的人会被判成「非常均衡」，报告也会自相矛盾
        （观看记录里 100% 是娱乐，品类分布却写成娱乐 80%）。
        """
        try:
            import csv as _csv
            import tempfile
            with open(path, encoding="utf-8-sig") as fh:
                rows = list(_csv.DictReader(fh))
            if not rows:
                return path, 0
            is_fav = lambda r: (r.get("source") or "").strip() in ("fav", "favorite")  # noqa: E731
            fav = [r for r in rows if is_fav(r)]
            if not fav or len(fav) == len(rows):
                return path, 0
            fd, tmp = tempfile.mkstemp(suffix=".csv", prefix="mw_watch_")
            os.close(fd)
            with open(tmp, "w", newline="", encoding="utf-8-sig") as out:
                w = _csv.DictWriter(out, fieldnames=list(rows[0].keys()))
                w.writeheader()
                for r in rows:
                    if not is_fav(r):
                        w.writerow(r)
            return tmp, len(fav)
        except Exception:
            return path, 0

    def run(self, path="", **_):
        if not os.path.exists(self.engine_path):
            return {"ok": False, "fatal": True, "summary": "引擎未编译，请先运行 cpp-engine/build.bat",
                    "data": {}, "artifacts": []}
        if not path or not os.path.exists(path):
            return {"ok": False, "fatal": True, "summary": f"CSV 不存在：{path}", "data": {}, "artifacts": []}

        # 引擎只在「时段 / 收藏率」上排除了收藏，品类分布、信息熵、多样性、重复率
        # 仍然把收藏条目算进「你在看什么」。收藏夹几百条的人会被算成「非常均衡」，
        # 报告还会自相矛盾：观看记录里 100% 是娱乐，品类分布写成「娱乐 80%」。
        # 所以送进引擎前先剔掉收藏，跑完再把收藏条数补回去（来源统计仍按全量算）。
        feed, fav_n = self._watch_only(path)
        try:
            with open(feed, encoding="utf-8-sig") as f:
                r = subprocess.run(
                    [self.engine_path], stdin=f, capture_output=True,
                    text=True, encoding="utf-8", timeout=10,
                    creationflags=0x08000000 if os.name == "nt" else 0,  # 隐藏黑框
                )
        except subprocess.TimeoutExpired:
            return {"ok": False, "summary": "引擎执行超时(10s)", "data": {}, "artifacts": []}
        finally:
            if feed != path:
                try:
                    os.unlink(feed)
                except OSError:
                    pass
        if r.returncode != 0:
            return {"ok": False, "summary": f"引擎返回错误：{r.stderr[:200]}", "data": {}, "artifacts": []}
        try:
            metrics = json.loads(r.stdout)
        except json.JSONDecodeError as e:
            return {"ok": False, "summary": f"引擎输出非 JSON：{e}", "data": {}, "artifacts": []}
        if "error" in metrics:
            return {"ok": False, "fatal": True, "summary": f"引擎报错：{metrics['error']}", "data": {}, "artifacts": []}
        # 引擎跑的是剔掉收藏后的 CSV，收藏条数在这里补回去——
        # 报告要写「观看 N 条 + 收藏夹 M 条」，M 不能丢
        if fav_n:
            metrics["fav_count"] = fav_n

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
                # 规范标记是 fav（引擎与既有 CSV 都用它）；旧数据里若写成 favorite，
                # 归一化回来，否则会掉进「其它来源」，在报告里印成「fav 42 条，覆盖 0 天」
                if src == "favorite":
                    src = "fav"
                d = stats.setdefault(src, {"n": 0, "dates": [], "times": []})
                d["n"] += 1
                wt = (r.get("watched_at") or "").strip()
                day = wt[:10]
                if len(day) == 10 and day[4] == "-":
                    d["dates"].append(day)
                if len(wt) >= 19:
                    d["times"].append(wt)
            comp = []
            for src in ("history", "like", "fav"):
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
                if src in ("history", "like", "fav"):
                    continue
                ds = sorted(d["dates"])
                comp.append({"source": src, "n": d["n"],
                             "first": ds[0] if ds else "", "last": ds[-1] if ds else "",
                             "days": 0})
            metrics["source_stats"] = comp

            # 连刷深度：记录顺序上连续同一作者的最长一段（只算观看，排除收藏/点赞）。
            # 只依赖 author + 顺序，B站/抖音都有，用来替代读不到的「收藏克制」维度。
            watch_rows = [r for r in rows
                          if (r.get("source") or "").strip() not in ("fav", "favorite", "like")]
            best = cur = 0
            prev = None
            for r in watch_rows:
                a = (r.get("author") or "").strip()
                if a and a == prev:
                    cur += 1
                else:
                    cur, prev = 1, a
                if a and cur > best:
                    best = cur
            metrics["streak_best"] = best

            # 【品类归并】引擎按 CSV 的 category 列原样统计，而抖音采集的历史数据
            # 里这一列大量是话题标签（「迷彩小花」「一人食记」）。不归并的话，
            # 品类分布会出现几百个 0.06% 的细条，图表无法阅读、熵值虚高。
            try:
                metrics = _fold_categories(rows, metrics)
            except Exception:
                pass
        except Exception:
            metrics["platforms"] = metrics.get("platforms") or []
            metrics["source_stats"] = []
            metrics.setdefault("streak_best", 0)

        # 五项指标只依赖 分类/作者/观看时间/是否收藏，这几个字段各平台都能稳定拿到；
        # 完播率因依赖不可靠的观看进度已被移除，不再告警。
        total = metrics.get("total", 0)
        return {
            "ok": True,
            "summary": (f"指标计算完成（熵{metrics.get('entropy',0):.2f} "
                        f"多样{metrics.get('diversity',0):.2f} "
                        f"连刷{metrics.get('streak_best',0)}条，共 {total} 条）"),
            "data": metrics,
            "artifacts": [],
        }