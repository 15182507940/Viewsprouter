"""工具自动发现（技能插件化）。

往 tools/ 目录丢一个 .py 文件、里面写一个继承 Tool 的类，就多一个可用工具——
不需要改 app.py 的注册表，也不需要改主循环或前端。启动时扫一遍目录，按约定装配。

新工具的最小写法：

    from .base import Tool

    class MyTool(Tool):
        name = "my_tool"              # 模型看到的函数名，全局唯一
        display_name = "我的工具"      # 时间线/面板上的中文名
        category = "分析"              # 数据 / 分析 / 生成 / 交互
        description = "一句话说明它做什么，模型据此决定要不要调用"
        parameters = {"path": {"type": "string", "description": "..."}}
        needs = ("workspace",)         # 要注入的依赖，见 DEPS

        def run(self, path="", **_):
            ...

依赖（DEPS）目前支持三项，注册时按需注入：
    llm          模型客户端（需要让模型二次加工的工具）
    workspace    工作区目录（要落文件的工具）
    default_path 本次任务的数据文件（读数据的工具；模型瞎猜路径时兜底）

发现失败不会让整个程序起不来：单个模块 import 报错只跳过它并打一行日志。
这样答辩现场加一个新工具，最坏情况是「那个工具没出现」，而不是「整个应用白屏」。
"""
import importlib
import inspect
import os
import pkgutil

from .base import Tool

# 这两个是框架自身的模块，不是工具
_SKIP = {"base", "registry"}

DEPS = ("llm", "workspace", "default_path")

# 子模块里的 __path__ 不可用，扫目录得自己算
_HERE = os.path.dirname(os.path.abspath(__file__))
_PKG = __package__ or "tools"


def discover():
    """扫 tools/ 下所有模块，返回 [(类, 模块名)]。只收本模块自己定义的 Tool 子类。"""
    found = []
    for mod in pkgutil.iter_modules([_HERE]):
        if mod.name in _SKIP or mod.name.startswith("_"):
            continue
        try:
            m = importlib.import_module(f"{_PKG}.{mod.name}")
        except Exception as e:
            print(f"[工具发现] 跳过 {mod.name}：{type(e).__name__}: {e}")
            continue
        for _, obj in inspect.getmembers(m, inspect.isclass):
            if obj is Tool or not issubclass(obj, Tool):
                continue
            if obj.__module__ != m.__name__:     # 只收本模块定义的，避免 import 进来的重复登记
                continue
            if not getattr(obj, "name", ""):
                continue
            found.append((obj, mod.name))
    return found


def build(deps):
    """按依赖装配所有工具，返回 {name: instance}。

    同名工具只保留第一个，并明确打日志——静默覆盖会让人查半天「为什么我改的没生效」。
    """
    tools, meta = {}, []
    for cls, module in discover():
        need = tuple(getattr(cls, "needs", ()) or ())
        missing = [k for k in need if k not in deps]
        if missing:
            print(f"[工具发现] 跳过 {cls.__name__}（{module}）：缺少依赖 {missing}")
            continue
        try:
            inst = cls(**{k: deps[k] for k in need})
        except Exception as e:
            print(f"[工具发现] 跳过 {cls.__name__}（{module}）：实例化失败 {type(e).__name__}: {e}")
            continue
        if inst.name in tools:
            print(f"[工具发现] 工具名冲突：{inst.name}（{module}）被忽略，保留已注册的那个")
            continue
        tools[inst.name] = inst
        meta.append({
            "name": inst.name,
            "display_name": getattr(inst, "display_name", "") or inst.name,
            "category": getattr(inst, "category", "") or "其他",
            "module": module,
            "confirm": bool(getattr(inst, "needs_confirm", False)),
        })
    return tools, meta


def manifest(tools=None):
    """给前端/答辩演示用的清单：一眼看到「目录里有哪些工具、分别归哪一类」。"""
    if tools is None:
        tools, _ = build({})
    out = []
    for name, inst in tools.items():
        out.append({
            "name": name,
            "display_name": getattr(inst, "display_name", "") or name,
            "category": getattr(inst, "category", "") or "其他",
            "description": getattr(inst, "description", ""),
            "parameters": sorted((getattr(inst, "parameters", {}) or {}).keys()),
        })
    return out
