"""工具基类：统一 schema() 和 run() 接口。"""


class Tool:
    name = ""
    description = ""
    parameters = {}
    needs_confirm = False

    def schema(self):
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {"type": "object", "properties": self.parameters},
            },
        }

    def run(self, **args):
        raise NotImplementedError