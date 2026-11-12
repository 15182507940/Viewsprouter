"""多轮记忆：保留上下文历史，供下一步决策回灌。

消息格式用纯 system/user/assistant，不混入 OpenAI tool 消息格式，
避免 DeepSeek API 对 tool_call_id 等字段的严格校验报错。
工具结果作为 user 消息回灌，用 JSON 序列化方便模型提取参数。
"""
import json


class Memory:
    def __init__(self):
        self.messages = []

    def add_system(self, text):
        self.messages.append({"role": "system", "content": text})

    def add_user(self, text):
        self.messages.append({"role": "user", "content": text})

    def add_assistant(self, text, tool_call=None):
        self.messages.append({"role": "assistant", "content": text or ""})

    def add_tool_result(self, tool_name, summary, data):
        """把工具真实结果回灌进上下文（★ 红线：结果回灌）。"""
        try:
            data_str = json.dumps(data, ensure_ascii=False, default=str)
        except Exception:
            data_str = str(data)
        if len(data_str) > 2000:
            data_str = data_str[:2000] + "...(截断)"
        self.messages.append({
            "role": "user",
            "content": f"[工具 {tool_name} 返回] {summary}\n数据JSON：{data_str}",
        })

    def add_error(self, tool_name, error):
        """工具失败时把错误信息回灌给模型（★ 红线：失败重试）。"""
        self.messages.append({
            "role": "user",
            "content": f"[工具 {tool_name} 执行失败] {error}。请修正参数重试。",
        })

    def get(self):
        return self.messages

    def recent_summary(self, n=2):
        return "\n".join(str(m.get("content", ""))[:80] for m in self.messages[-n:])