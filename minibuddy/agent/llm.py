"""大模型封装（OpenAI 兼容 SDK，默认 DeepSeek）。

只负责发请求收 JSON，不碰编排逻辑。支持 MOCK_MODE 降级跑通流程。
"""
import os
import json

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


class LLM:
    def __init__(self, mock=False, api_key=None, base_url=None, model=None):
        self.mock = mock
        self.model = model or "deepseek-chat"
        if not mock:
            if OpenAI is None:
                raise RuntimeError("openai 包未安装，请 pip install openai 或启用 MOCK_MODE")
            self.client = OpenAI(
                api_key=api_key or os.getenv("DEEPSEEK_API_KEY"),
                base_url=base_url or os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            )
        self._mock_steps = iter([])

    def chat(self, messages, tools=None, temperature=0.3):
        """返回 dict: {content: str, tool_call: {name, args} | None}."""
        if self.mock:
            return self._mock_next()
        resp = self.client.chat.completions.create(
            model=self.model, messages=messages, tools=tools, temperature=temperature,
        )
        msg = resp.choices[0].message
        tc = None
        if msg.tool_calls:
            call = msg.tool_calls[0]
            try:
                args = json.loads(call.function.arguments)
            except (json.JSONDecodeError, TypeError):
                args = {}
            tc = {"name": call.function.name, "args": args}
        return {"content": msg.content or "", "tool_call": tc}

    def set_mock_plan(self, steps):
        """注入 mock 步骤序列：[{thought, tool, args}, ...]。
        最后一个 tool 为 'finish' 时主循环结束。"""
        self._mock_steps = iter(steps)

    def _mock_next(self):
        try:
            s = next(self._mock_steps)
        except StopIteration:
            return {"content": "全部完成", "tool_call": {"name": "finish", "args": {}}}
        return {
            "content": s.get("thought", ""),
            "tool_call": {"name": s["tool"], "args": s.get("args", {})} if s.get("tool") else None,
        }