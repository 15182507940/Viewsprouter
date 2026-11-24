"""collect_douyin：抖音观看记录没在本机时，让 Agent 自己采一次。

补这一块的原因：collect_bilibili 已经能让「帮我检测 B站数据」自动采集，
但同样一句话换成抖音，模型手上没有采集工具，只能把活推回给用户。
两个平台必须从「采集 → 入库 → 报告」走同一形状的路，不能一边自动一边手动。

采集实现与界面「采集抖音观看记录」按钮完全共用 douyin_live.collect()
（CDP 只读用户自己浏览器里的数据、签名由页面自己补），真正的落盘在 app.py。
这里只做薄封装，通过注入的 collector 回调调用，不 import app，避免循环依赖。
"""
from .base import Tool


class CollectDouyin(Tool):
    name = "collect_douyin"
    display_name = "采集抖音记录"
    category = "数据"
    needs = ("collector",)
    description = (
        "去用户已登录的浏览器里采集一次抖音观看记录（含点赞），落成本机 CSV 并返回路径与条数。"
        "当用户要求检测/分析抖音数据、但本机还没有观看记录时，先调它；"
        "采完用返回的 path 调 read_records。整个过程约 30–180 秒，会打开抖音标签页。"
    )
    parameters = {
        "days": {
            "type": "integer",
            "description": "只采最近多少天的记录；0 或省略 = 能采到的全部历史（推荐）",
        },
    }

    def __init__(self, collector=None):
        self.collector = collector

    def run(self, days=0, **_):
        if not callable(self.collector):
            return {
                "ok": False,
                "summary": "抖音采集能力没有接入（collector 未注入），这次没法自动采集",
                "data": {"need_manual": True},
                "artifacts": [],
            }
        try:
            days_i = int(days or 0)
        except (TypeError, ValueError):
            days_i = 0
        if days_i < 0:
            days_i = 0

        try:
            r = self.collector(days_i) or {}
        except Exception as e:
            return {
                "ok": False,
                "summary": f"采集过程抛错：{type(e).__name__}: {e}",
                "data": {"need_manual": True},
                "artifacts": [],
            }

        if not r.get("ok"):
            err = str(r.get("error") or "采集失败")
            low = err.lower()
            if "调试" in err or "devtools" in low:
                hint = "下一步需要用户在浏览器的 edge://inspect 页面勾一次「允许远程调试」（地址在错误信息里），然后再说一次"
            elif "登录" in err:
                hint = "下一步需要用户先在打开的抖音标签页里登录一次，然后再说一次"
            elif "0 条" in err or "没采到" in err:
                hint = "这个时间范围内没有观看历史，建议改成全部历史再试"
            else:
                hint = "可以让用户改用界面上的「采集抖音观看记录」按钮手动兜底"
            return {
                "ok": False,
                "summary": f"采集失败：{err}。{hint}",
                "data": {"error": err, "hint": hint, **{k: v for k, v in r.items() if k != "ok"}},
                "artifacts": [],
            }

        n = int(r.get("count") or 0)
        span = r.get("span") or "时间跨度未知"
        return {
            "ok": True,
            "summary": f"采集到 {n} 条抖音记录（{span}），CSV 已就绪",
            "data": {
                "path": r.get("path") or "",
                "count": n,
                "span": span,
                "days": r.get("days", days_i),
                "platform": "抖音",
                "history_count": r.get("history_count", n),
            },
            "artifacts": [],
        }
