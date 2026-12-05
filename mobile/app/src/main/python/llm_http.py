# -*- coding: utf-8 -*-
"""手机端大模型客户端：用 requests 直连 OpenAI 兼容接口，替代 openai SDK。

为什么要这一版：openai SDK 依赖 pydantic v2（含 native pydantic-core），在
Chaquo/arm64 上 pip 往往无可用 wheel 而编译失败。这里用 requests 仅发
/chat/completions POST，保持与 agent.llm.LLM 完全一致的构造参数与返回契约：

    LLM(mock=False, api_key=None, base_url=None, model=None)
    .chat(messages, tools=None, temperature=0.3)
        -> {"content": str, "tool_call": {"name", "args"} | None}
    .chat_stream(messages, tools=None, temperature=0.3, on_delta=None)
        -> 同上

chat_stream 在手机端退化为一次性返回（不逐字），契约不变，上层无感。
"""
import json
import os

import requests


class LLM:
    def __init__(self, mock=False, api_key=None, base_url=None, model=None):
        self.mock = mock
        self.model = model or os.getenv("LLM_MODEL") or os.getenv("DEEPSEEK_MODEL") or "deepseek-chat"
        self.api_key = (api_key or os.getenv("DEEPSEEK_API_KEY") or "").strip()
        self.base_url = (base_url or os.getenv("LLM_BASE_URL") or os.getenv("DEEPSEEK_BASE_URL")
                         or "https://api.deepseek.com").rstrip("/")
        self.timeout = 60.0
        self._mock_steps = iter([])

    def _headers(self):
        return {"Authorization": "Bearer " + self.api_key, "Content-Type": "application/json"}

    def _payload(self, messages, tools, temperature, stream):
        p = {"model": self.model, "messages": messages,
             "temperature": temperature, "stream": stream}
        if tools:
            p["tools"] = tools
        return p

    @staticmethod
    def _parse(data):
        choices = data.get("choices") or [{}]
        msg = choices[0].get("message") or {}
        content = msg.get("content") or ""
        tc = None
        calls = msg.get("tool_calls") or []
        if calls:
            fn = calls[0].get("function") or {}
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except (json.JSONDecodeError, TypeError):
                args = {}
            tc = {"name": fn.get("name"), "args": args}
        return {"content": content, "tool_call": tc}

    def chat(self, messages, tools=None, temperature=0.3):
        if self.mock:
            return self._mock_next()
        resp = requests.post(self.base_url + "/chat/completions",
                             headers=self._headers(),
                             json=self._payload(messages, tools, temperature, False),
                             timeout=self.timeout)
        resp.raise_for_status()
        return self._parse(resp.json())

    def chat_stream(self, messages, tools=None, temperature=0.3, on_delta=None):
        res = self.chat(messages, tools=tools, temperature=temperature)
        if on_delta and res.get("content"):
            try:
                on_delta(res["content"])
            except Exception:
                pass
        return res

    def set_mock_plan(self, steps):
        self._mock_steps = iter(steps)

    def _mock_next(self):
        try:
            s = next(self._mock_steps)
        except StopIteration:
            return {"content": "全部完成", "tool_call": {"name": "finish", "args": {}}}
        return {
            "content": s.get("thought", ""),
            "tool_call": ({"name": s["tool"], "args": s.get("args", {})} if s.get("tool") else None),
        }