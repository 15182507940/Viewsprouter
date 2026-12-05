"""工具自动发现（技能插件化）。

往 tools/ 目录丢一个 .py 文件、里面写一个继承 Tool 的类，就多一个可用工具——
不需要改 app.py 的注册表，也不需要改主循环或前端。启动时扫一遍目录，按约定装配。

冻结包（exe）里 tools/*.py 被打进 PYZ，磁盘上没有源码目录，所以启动时会
额外扫描「外部插件目录」——把 .py 拷进去、重启 exe，同样会多一个工具。
这就是答辩现场演示「技能插件化」用的入口，目录路径会在启动日志里打印，
也会被 bootstrap() 自动创建并放好说明与示例。

新工具的最小写法（源码树里用相对导入、外部插件用绝对导入都支持）：

    from .base import Tool          # 或 from tools.base import Tool

    class MyTool(Tool):
        name = "my_tool"              # 模型看到的函数名，全局唯一
        display_name = "我的工具"      # 时间线/面板上的中文名
        category = "分析"              # 数据 / 分析 / 生成 / 交互
        description = "一句话说明它做什么，模型据此决定要不要调用"
        parameters = {"path": {"type": "string", "description": "..."}}
        needs = ("workspace",)         # 要注入的依赖，见 DEPS

        def run(self, path="", **_):
            ...

依赖（DEPS）目前支持四项，注册时按需注入：
    llm          模型客户端（需要让模型二次加工的工具）
    workspace    工作区目录（要落文件的工具）
    default_path 本次任务的数据文件（读数据的工具；模型瞎猜路径时兜底）
    collector        B站采集回调（collector(days)->dict）
    douyin_collector 抖音采集回调（同样的签名，B站/抖音走同一形状的自动化链路）
    session_id      当前对话 id（11-24 加：报告历史与资源反馈按对话隔离；不传=default，老行为不变）

发现失败不会让整个程序起不来：单个模块 import 报错只跳过它并打一行日志。
这样答辩现场加一个新工具，最坏情况是「那个工具没出现」，而不是「整个应用白屏」。

整个发现/装配过程用标准库 importlib / pkgutil / inspect 自己写，
没有引入任何 Agent 编排框架（任务书红线）。
"""
import importlib
import importlib.util
import inspect
import os
import sys
import json
import pkgutil

from .base import Tool

# 这两个是框架自身的模块，不是工具
_SKIP = {"base", "registry"}

DEPS = ("llm", "workspace", "default_path", "collector", "douyin_collector",
        "session_id")

# 可选依赖：有就注入，没有也不跳过工具。
# 用来给老工具加新能力而不破坏老脚本 / 测试桩 / 外部插件的旧签名。
OPTIONAL_DEPS = ("session_id", "workspace")

# 子模块里的 __path__ 不可用，扫目录得自己算
_HERE = os.path.dirname(os.path.abspath(__file__))
_PKG = __package__ or "tools"


def _module_names():
    """内置候选模块名。

    PyInstaller 冻结包里 tools/*.py 被打进 PYZ，磁盘上没有源文件，
    ``pkgutil.iter_modules`` 会返回空 —— 那样整个工具层会静默消失。
    所以构建时生成一份 ``tools_modules.json`` 清单随包发出，冻结态改读它；
    源码树仍走目录扫描，保持「丢一个 .py 就多一个工具」的插件特性。
    """
    if getattr(sys, "frozen", False):
        try:
            import runtime_paths as P
            with open(P.TOOLS_MANIFEST, encoding="utf-8") as f:
                names = json.load(f)
            print(f"[工具发现] 冻结包清单：{len(names)} 个模块")
            return names
        except Exception as e:
            print(f"[工具发现] 清单读取失败：{type(e).__name__}: {e}")
            return []
    return [m.name for m in pkgutil.iter_modules([_HERE])
            if m.name not in _SKIP and not m.name.startswith("_")]


def plugin_dirs():
    """外部插件目录（可写、随包外发也认）。

    冻结态：用户可写工作区的 plugins/ 优先，其次 exe 同级的 plugins/。
    源码树：工程根的 plugins/。两处都不存在也不报错，只是没有外部插件。
    """
    try:
        import runtime_paths as P
    except Exception:
        return []
    if getattr(sys, "frozen", False):
        return [os.path.join(P.USER_WS, "plugins"), os.path.join(P.ROOT, "plugins")]
    return [os.path.join(P.ROOT, "plugins")]


def _external_modules(builtin):
    """扫描外部插件目录，返回 [(模块名, 绝对路径)]。

    内置同名一律跳过：绝不让外部文件顶掉 PYZ 里已有的工具实现。
    """
    out, seen = [], set(builtin)
    dirs = plugin_dirs()
    for d in dirs:
        if not os.path.isdir(d):
            continue
        try:
            fns = sorted(os.listdir(d))
        except OSError as e:
            print(f"[工具发现] 插件目录读不了 {d}：{e}")
            continue
        for fn in fns:
            if not fn.endswith(".py") or fn.startswith(("_", ".")):
                continue
            stem = fn[:-3]
            if stem in seen or stem in _SKIP:
                continue
            seen.add(stem)
            out.append((f"{_PKG}.{stem}", os.path.join(d, fn)))
    if out:
        print(f"[工具发现] 外部插件：{len(out)} 个（目录 {'；'.join(dirs)}）")
    return out


def _load_external(modname, path):
    """按文件路径加载一个插件模块，并让它能写 `from .base import Tool`。

    关键是先注册进 sys.modules 再 exec，且把 __package__ 设成 tools —— 这样
    照着内置工具抄的相对导入也能解析，现场拷文件不用改 import 写法。
    """
    spec = importlib.util.spec_from_file_location(modname, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载插件 {path}")
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = _PKG
    sys.modules[modname] = mod
    try:
        spec.loader.exec_module(mod)
    except Exception:
        sys.modules.pop(modname, None)
        raise
    return mod


def _collect(module, label, found):
    """收一个模块里自己定义的 Tool 子类。import 进来的类不算，避免重复登记。"""
    for _, obj in inspect.getmembers(module, inspect.isclass):
        if obj is Tool or not issubclass(obj, Tool):
            continue
        if obj.__module__ != module.__name__:
            continue
        if not getattr(obj, "name", ""):
            continue
        found.append((obj, label))


def discover():
    """扫内置模块 + 外部插件，返回 [(类, 模块名)]。"""
    found = []
    builtin = _module_names()
    for name in builtin:
        try:
            m = importlib.import_module(f"{_PKG}.{name}")
        except Exception as e:
            print(f"[工具发现] 跳过 {name}：{type(e).__name__}: {e}")
            continue
        _collect(m, name, found)
    for modname, path in _external_modules(builtin):
        try:
            m = _load_external(modname, path)
        except Exception as e:
            print(f"[工具发现] 跳过外部插件 {os.path.basename(path)}：{type(e).__name__}: {e}")
            continue
        _collect(m, modname + "@" + os.path.basename(path), found)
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
            kwargs = {k: deps[k] for k in need}
            # 类构造器显式支持的可选依赖：有就给，没有就保持类自己的默认值。
            for k in OPTIONAL_DEPS:
                if k in deps and k not in kwargs:
                    try:
                        import inspect
                        params = inspect.signature(cls.__init__).parameters
                        if k in params:
                            kwargs[k] = deps[k]
                    except (TypeError, ValueError):
                        pass
            inst = cls(**kwargs)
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
