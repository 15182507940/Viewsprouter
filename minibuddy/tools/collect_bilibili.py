"""collect_bilibili：B站观看记录还没在本机时，让 Agent 自己去采一次。

为什么单独做一个工具：采集这条路原来只挂在界面按钮上（`/api/bilibili/live/collect`），
模型的 function calling 列表里根本没有「采集」这个动作。于是对话里说「帮我检测B站数据」时，
模型只能嘴上说「先采集一次」，用户还得自己去找按钮点一下。

采集本身是 CDP 驱动用户自己的浏览器（登录态由浏览器提供，cookie 不出浏览器），
所以真正的实现在 app.py（那里有落盘、入库、进度、样本注册一整套），这里只做薄封装，
通过注入的 collector 回调调用——工具层不 import app，避免循环依赖。

失败时把「该怎么办」写成人话交给模型，而不是抛异常让主循环空转：
  · 没开远程调试 → 用户要勾一次「允许远程调试」
  · 没登录 B站 → 用户要在那个标签页登录
  · 真的没数据   → 建议换时间范围
"""
from .base import Tool


class CollectBilibili(Tool):
    name = "collect_bilibili"
    display_name = "采集B站记录"
    category = "数据"
    needs = ("collector",)
    description = (
        "去用户已登录的浏览器里采集一次 B站观看记录，落成本机 CSV 并返回路径与条数。"
        "当用户要求检测/分析 B站数据、但本机还没有观看记录时，先调它；"
        "采完用返回的 path 调 read_records。整个过程约 30–90 秒，会打开 B站 标签页。"
    )
    parameters = {
        "days": {
            "type": "integer",
            "description": "只采最近多少天的记录；0 或省略 = 全部历史（推荐，样本更全）",
        },
    }

    def __init__(self, collector=None):
        # collector(days:int) -> dict，由 app.py 注入（真正的采集 + 落盘）
        self.collector = collector

    def run(self, days=0, **_):
        if not callable(self.collector):
            return {
                "ok": False,
                "summary": "采集能力没有接入（collector 未注入），这次没法自动采集",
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
            # 把「下一步用户该做什么」写成模型能直接复述的一句话。
            # 注意：只有 IE **不是**障碍 —— 本机只有 IE 时走 cookie 直连，缺的只是「登录过一次」。
            if r.get("need_login") or "登录" in err:
                if r.get("via") == "builtin":
                    # 内置浏览器那条路：页面已经打开，只差用户在里面登录一次
                    hint = ("程序已经把自带的浏览器打开在 B站 页面上了：请用户在那个窗口里"
                            "登录一次（手机扫码或账号密码都行），回来说「登录好了」，再采一次；"
                            "登录态留在本机，之后不用再登，也不需要装任何东西")
                else:
                    hint = ("下一步请用户在界面上点「在 IE 里登录 B站」，用 IE 登录一次后说「登录好了」；"
                            "登录态会自动被取到，不需要装软件、不需要开远程调试")
            elif r.get("need_debug") or "远程调试" in err:
                hint = "下一步需要用户在浏览器里勾一次「允许远程调试」（地址在错误信息里），然后再说一次"
            elif r.get("need_browser"):
                hint = ("本机既没有可自动采集的浏览器，IE 里也还没有 B站 登录态；"
                        "请让用户点「在 IE 里登录 B站」登录一次，或导入一份记录文件")
            elif "0 条" in err or "没采到" in err:
                hint = "这个时间范围内没有观看历史，建议改成全部历史再试"
            else:
                hint = "可以让用户改用界面上的「采集 B站观看记录」按钮手动兜底"
            return {
                "ok": False,
                "summary": f"采集失败：{err}。{hint}",
                "data": {"error": err, "hint": hint, **{k: v for k, v in r.items() if k != "ok"}},
                "artifacts": [],
            }

        n = int(r.get("count") or 0)
        span = r.get("span") or "时间跨度未知"
        path = r.get("path") or ""
        who = r.get("username") or ""
        who_txt = f"，账号 {who}" if who else ""
        return {
            "ok": True,
            "summary": f"采集到 {n} 条 B站观看记录（{span}）{who_txt}，CSV 已就绪",
            "data": {
                "path": path,
                "count": n,
                "span": span,
                "days": r.get("days", days_i),
                "username": who,
                "history_count": r.get("history_count", n),
            },
            "artifacts": [],
        }
