"""通用对话工具：让 Agent 具备「不生成文件也能回应」的能力。

answer_user：直接用文字回答用户（终端工具，主循环调用后即结束）。
ask_user：   缺少关键信息时向用户追问（复用危险操作确认弹窗，是/否式澄清）。

这两个工具是「通用智能体」的关键拼图：没有它们，Agent 只有一条路——
硬套检测流水线；有了它们，提问、闲聊、追问、信息不足都有了出路。

两个类都继承 Tool，才能被 registry 自动发现（以前是自己实现 schema 的裸类）。
"""
from .base import Tool


class AnswerUser(Tool):
    name = "answer_user"
    display_name = "直接回答"
    category = "交互"
    description = (
        "当你可以直接用一段文字回答用户、不需要调用其他工具或生成文件时使用。"
        "适用于：闲聊、概念提问、追问之前的结果、或者任务本身不需要产出文件。"
    )

    def __init__(self):
        self._params = {
            "type": "object",
            "properties": {
                "answer": {"type": "string", "description": "给用户的完整回答文本"},
            },
            "required": ["answer"],
        }

    def schema(self):
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self._params,
            },
        }

    def confirm_message(self, args):
        return None  # 不需要确认

    def run(self, answer=""):
        return {
            "ok": True,
            "summary": answer or "（空回复）",
            "data": {"answer": answer},
            "artifacts": [],
        }


class AskUser(Tool):
    name = "ask_user"
    display_name = "向用户追问"
    category = "交互"
    description = (
        "当你缺少关键信息、无法继续执行时，向用户提出一个是/否式的确认问题。"
        "用户点「同意」代表肯定，点「取消」代表否定，结果会回灌给你继续决策。"
    )

    def __init__(self):
        self._params = {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "要问用户的问题（是/否式）"},
            },
            "required": ["question"],
        }

    def schema(self):
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self._params,
            },
        }

    def confirm_message(self, args):
        # 弹窗内容就是问题本身；用户点同意=肯定，取消=否定
        return (args or {}).get("question") or "需要你的确认，是否继续？"

    def run(self, question=""):
        # 走到这里说明用户已点「同意」；点取消时 executor 直接返回失败回灌给模型
        return {
            "ok": True,
            "summary": f"用户对「{question}」的回答是：是",
            "data": {"answered": True, "answer": "是"},
            "artifacts": [],
        }
