"""工具分发 + 危险操作确认。单次执行，重试由主循环控制。"""


class Executor:
    def __init__(self, tools):
        """tools: {name: tool_instance}，每个 tool 需实现 run(**args) 和 schema()。"""
        self.tools = tools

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

        result = tool.run(**(args or {}))
        if not isinstance(result, dict):
            result = {"ok": True, "summary": str(result), "data": {}, "artifacts": []}
        result.setdefault("ok", True)
        result.setdefault("summary", "")
        result.setdefault("data", {})
        result.setdefault("artifacts", [])
        return result
