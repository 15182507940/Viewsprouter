"""工具分发 + 危险操作确认。单次执行，重试由主循环控制。"""


class Executor:
    def __init__(self, tools):
        """tools: {name: tool_instance}，每个 tool 需实现 run(**args) 和 schema()。"""
        self.tools = tools
        # 同一次任务里 search_resources 的附加结果（pool / hot / fresh）。
        # 主循环里 make_report 的参数是模型自己写的，提示词只要求它带
        # resources 和 plan —— 后端算出来的热点和近期上新它不会主动传，
        # 于是报告里「当下热点」「近期上新」两节会整块消失。这里做确定性兜底。
        self._last_resource_data = {}
        # 同一次任务里前端带来的对话上下文（检测前对话往返 + 抽取的诉求清单）。
        # 主循环 run() 会把本次任务的值填进来；make_report 参数是模型自己写的，
        # 它几乎不会主动传 dialog/asks —— 不兜底的话「回应专章」永远空白。
        self._live_dialog = []
        self._live_asks = []
        # 【多智能体·侦察员】本次任务里侦察员挑好的破茧方向。
        # 侦察员在联网找资源之前跑，把方向写进这里；执行 search_resources 时
        # 自动拼进 identity，模型不用手抄——和 dialog/asks 同一套确定性兜底。
        self._live_scout = ""

    def set_live_context(self, dialog=None, asks=None):
        """主循环启动时注入本次任务的对话上下文（确定性兜底的来源）。"""
        self._live_dialog = list(dialog or [])
        self._live_asks = list(asks or [])

    def set_scout(self, verdict):
        """侦察员把方向清单交给执行器（verdict 为 scout.scout 的返回）。"""
        dirs = list((verdict or {}).get("directions") or [])
        self._live_scout = "；".join(str(d).strip()[:16] for d in dirs if str(d).strip())

    def schema(self):
        """生成 OpenAI function calling 工具描述列表。"""
        return [t.schema() for t in self.tools.values()]

    def run(self, name, args, on_confirm=None):
        """单次执行工具。返回 {ok, summary, data, artifacts} 或抛异常。

        危险操作（覆盖已有文件、删除数据等）由工具自己用 confirm_message() 声明，
        这里在执行前问一次用户；用户拒绝则不执行，结果作为失败回灌给模型。
        """
        tool = self.tools.get(name)
        if tool is None:
            return {"ok": False, "summary": f"未知工具 {name}", "data": {}, "artifacts": []}

        args = dict(args or {})
        if name == "search_resources":
            self._last_resource_data = {}
            # 【提问→搜索】用户问的具体东西（「北邮」等）也要真搜一遍，
            # 否则报告的「回应你的问题」只能说「已并入方案」，没有能点开的链接。
            if not args.get("asks") and self._live_asks:
                args["asks"] = self._live_asks
            # 【侦察员→搜索】把侦察方向拼进 identity，模型即使没手抄也能用上。
            # 侦察员说「该往哪破」，搜索工具照这个方向找——两个角色真正接上。
            if self._live_scout:
                hint = "；侦察员建议破茧方向：" + self._live_scout
                ident = str(args.get("identity") or "")
                if "侦察员建议" not in ident:
                    args["identity"] = (ident + hint) if ident else hint.lstrip("；")
        if name == "make_report" and self._last_resource_data:
            for key in ("pool", "hot", "fresh", "question_hits"):
                if not args.get(key) and self._last_resource_data.get(key):
                    args[key] = self._last_resource_data[key]
        # 【对话关联兜底】模型不会主动传 dialog/asks（工具参数表里也标了「可不传」），
        # 这里用本次任务启动时注入的值补齐。
        # 不只是报告的「回应专章」：画像和破壁资源也要看到用户前几轮说了什么，
        # 否则「我想多了解北邮」只在第五节被接住，茧型诊断和方案还是通用模板。
        if name in ("profile_psych", "search_resources", "make_report"):
            if not args.get("dialog") and self._live_dialog:
                args["dialog"] = self._live_dialog
        if name == "make_report" and not args.get("asks") and self._live_asks:
            args["asks"] = self._live_asks

        ask = None
        try:
            ask = tool.confirm_message(args or {})
        except Exception:
            ask = None
        if ask and on_confirm:
            if not on_confirm(ask):
                return {
                    "ok": False,
                    "summary": f"用户取消了这次操作（{ask}），未执行 {name}",
                    "data": {}, "artifacts": [],
                }

        result = tool.run(**args)
        if name == "search_resources" and result.get("ok"):
            self._last_resource_data = dict(result.get("data") or {})
        if not isinstance(result, dict):
            result = {"ok": True, "summary": str(result), "data": {}, "artifacts": []}
        result.setdefault("ok", True)
        result.setdefault("summary", "")
        result.setdefault("data", {})
        result.setdefault("artifacts", [])
        return result
