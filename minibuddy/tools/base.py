"""工具基类：统一 schema() 和 run() 接口。"""


class Tool:
    name = ""                 # 模型看到的函数名，全局唯一
    display_name = ""         # 界面上展示的中文名（缺省用 name）
    category = ""             # 数据 / 分析 / 生成 / 交互（缺省「其他」）
    description = ""
    parameters = {}
    needs_confirm = False
    needs = ()                # 要注入的依赖，见 registry.DEPS

    def schema(self):
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {"type": "object", "properties": self.parameters},
            },
        }

    def confirm_message(self, args):
        """需要用户二次确认时返回提示文案（例如「文件已存在，是否覆盖」），否则返回 None。

        由 Executor / 对话循环在执行前调用；返回非空字符串就会先问用户。
        """
        return None

    def run(self, **args):
        raise NotImplementedError