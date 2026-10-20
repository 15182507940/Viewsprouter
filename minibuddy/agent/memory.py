"""多轮记忆：保留上下文历史，供下一步决策回灌。"""


class Memory:
    def __init__(self):
        self.messages = []

    def add_system(self, text):
        self.messages.append({"role": "system", "content": text})

    def add_user(self, text):
        self.messages.append({"role": "user", "content": text})

    def add_assistant(self, text, tool_call=None):
        m = {"role": "assistant", "content": text}
        if tool_call:
            m["tool_call"] = tool_call
        self.messages.append(m)

    def add_tool_result(self, tool_name, summary, data):
        """把工具真实结果回灌进上下文（★ 红线：结果回灌）。"""
        self.messages.append({
            "role": "tool",
            "name": tool_name,
            "content": f"工具 {tool_name} 返回：{summary}\n数据：{data}",
        })

    def add_error(self, tool_name, error):
        """工具失败时把错误信息回灌给模型（★ 红线：失败重试）。"""
        self.messages.append({
            "role": "tool",
            "name": tool_name,
            "content": f"工具 {tool_name} 执行失败：{error}。请修正参数重试。",
        })

    def get(self):
        return self.messages

    def recent_summary(self, n=2):
        return "\n".join(str(m.get("content", ""))[:80] for m in self.messages[-n:])