"""运行期路径垫片：同一套代码，既能跑源码树，也能跑 PyInstaller 冻结包。

设计要点
--------
1. 冻结包里 ``__file__`` 指向 PYZ 内的虚拟路径，不能再靠 ``dirname(__file__)``
   推目录；所有只读资源统一从 ``sys._MEIPASS`` 推。
2. 只读资源（前端 / 种子 / 引擎 / 图标）放在 exe 同级目录，布局镜像源码树：
       Viewsprouter.exe
       minibuddy/frontend/...      静态页面
       minibuddy/workspace/*.json  离线种子
       cpp-engine/engine.exe       指标引擎
       assets/icon/...             图标
3. 可写数据（日志、抓取缓存、推荐记忆）放用户目录
   ``%LOCALAPPDATA%\\Viewsprouter\\exe\\``，绝不写 exe 所在目录——
   解到 Program Files / 只读 U 盘也能跑。
4. 钥匙仍然是 ``%APPDATA%\\Viewsprouter\\key.env``，由 app.py 自己读，
   本模块不碰、不复制、不打包。
"""
import io
import os
import sys
import shutil
import tempfile

FROZEN = bool(getattr(sys, "frozen", False))
_BUNDLE = getattr(sys, "_MEIPASS", "") or ""
_SRC_MB = os.path.dirname(os.path.abspath(__file__))          # 源码树：minibuddy/

HERE = os.path.join(_BUNDLE, "minibuddy") if FROZEN else _SRC_MB
ROOT = _BUNDLE if FROZEN else os.path.dirname(_SRC_MB)
FRONTEND = os.environ.get("VIEWSPROUTER_FRONTEND") or os.path.join(HERE, "frontend")
RES_WS = os.path.join(HERE, "workspace")                      # 只读种子区
ENGINE = os.environ.get("VIEWSPROUTER_ENGINE") or os.path.join(ROOT, "cpp-engine", "engine.exe")
ASSET_ICON = os.path.join(ROOT, "assets", "icon", "icon-N17.ico")
TOOLS_MANIFEST = os.path.join(ROOT, "tools_modules.json")

_USER_BASE = (os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
              or tempfile.gettempdir())
USER_DIR = os.path.join(_USER_BASE, "Viewsprouter", "exe")
USER_WS = os.path.join(USER_DIR, "workspace")                 # 可写缓存区
PLUGIN_DIR = os.path.join(USER_WS, "plugins")                 # 外部插件目录（现场演示用）
LOG_DIR = os.path.join(USER_DIR, "logs")
LOG_FILE = os.path.join(LOG_DIR, "backend.log")
EXE_PATH = sys.executable if FROZEN else ""

# 源码树里也用同一套默认值，保持行为与冻结包一致
def default_workspace():
    """工具模块没被注入 workspace 时的兜底目录。"""
    return USER_WS if FROZEN else RES_WS


# ---------------------------------------------------------------------------
# 会话工作区（采集/导入的 CSV、生成的报告、历次档案）
#
# 2026-11-25：原来放 tempfile.gettempdir()，但 %TEMP% 会被系统清理工具、
# 磁盘清理、重启策略顺手删掉，用户的报告和档案说没就没。改到
# %LOCALAPPDATA%\Viewsprouter\workspace（与钥匙文件同级，不随包分发），
# 并在首次启动时把旧位置的数据搬一次过来，老用户升级后数据不丢。
#
# 可用环境变量 MINIBUDDY_WORKSPACE 覆盖（测试和便携场景用）。
# ---------------------------------------------------------------------------
LEGACY_WS = os.path.join(tempfile.gettempdir(), "minibuddy-workspace")
_MIGRATE_MARK = ".migrated-from-temp"


def workspace_root():
    """会话工作区的绝对路径（不保证已存在）。"""
    env = (os.environ.get("MINIBUDDY_WORKSPACE") or "").strip()
    if env:
        return os.path.abspath(env)
    base = (os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or "")
    if not base:
        # 极端环境（无用户目录）才退回 temp，至少能跑。
        return LEGACY_WS
    return os.path.join(base, "Viewsprouter", "workspace")


def migrate_legacy_workspace(dst=None):
    """把旧版 %TEMP%\\minibuddy-workspace 里的数据搬进新目录。

    - 只搬一次：搬完写标记文件，之后不再扫。
    - 只补缺：目标已存在同名文件则跳过，绝不覆盖用户当前数据。
    - 不删源：旧目录留着，用户想清自己清，程序不做破坏性动作。
    返回搬过去的文件数。
    """
    dst = os.path.abspath(dst or workspace_root())
    if os.path.normcase(dst) == os.path.normcase(os.path.abspath(LEGACY_WS)):
        return 0
    marker = os.path.join(dst, _MIGRATE_MARK)
    if os.path.exists(marker):
        return 0
    moved = 0
    if os.path.isdir(LEGACY_WS):
        for root, _dirs, files in os.walk(LEGACY_WS):
            rel = os.path.relpath(root, LEGACY_WS)
            tgt_dir = dst if rel == "." else os.path.join(dst, rel)
            try:
                os.makedirs(tgt_dir, exist_ok=True)
            except OSError:
                continue
            for fn in files:
                src_f = os.path.join(root, fn)
                dst_f = os.path.join(tgt_dir, fn)
                if os.path.exists(dst_f):
                    continue
                try:
                    shutil.copy2(src_f, dst_f)
                    moved += 1
                except OSError:
                    pass
    try:
        os.makedirs(dst, exist_ok=True)
        with io.open(marker, "w", encoding="utf-8") as f:
            f.write("from=%s\nfiles=%d\nat=%s\n" % (
                LEGACY_WS, moved,
                __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    except OSError:
        pass
    return moved


_DEMO_PLUGIN = '''# -*- coding: utf-8 -*-
"""现场演示插件：把文件名末尾的 .txt 去掉，重启 Viewsprouter 即自动生效。"""
from tools.base import Tool


class EchoProbe(Tool):
    name = "echo_probe"
    display_name = "回显探针（外部插件）"
    category = "交互"
    description = "把传入的 text 原样回显，用来验证外部插件是否被自动发现"
    parameters = {"text": {"type": "string", "description": "要回显的文字"}}
    needs = ()

    def run(self, text="", **_):
        return {"ok": True, "summary": "插件回显：" + str(text),
                "data": {"echo": str(text)}, "artifacts": []}
'''


def _bundled_plugin_src(name):
    """读随包打进来的外部插件源码。

    构建脚本把工程根 plugins/ 下每个 .py 复制到包内 ``_bundled_plugins/<name>``，
    冻结态这里读出来铺到用户插件目录。这样「每日一破」在用户机器上也是外部插件，
    现场演示时删掉插件目录里的文件，它就从 Skill 面板消失——插件化眼见为实。
    """
    try:
        p = os.path.join(ROOT, "_bundled_plugins", name)
        with io.open(p, encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


_BUNDLED_PLUGINS = ("daily_break.py",)


class _Tee(io.TextIOBase):
    """同时写到控制台和日志文件；静默模式（stdout 为 None）只写文件。"""

    def __init__(self, *streams):
        self.streams = [s for s in streams if s is not None]

    def write(self, s):
        for st in self.streams:
            try:
                st.write(s)
                st.flush()
            except Exception:
                pass
        return len(s)

    def flush(self):
        for st in self.streams:
            try:
                st.flush()
            except Exception:
                pass

    def fileno(self):
        for st in self.streams:
            try:
                return st.fileno()
            except Exception:
                continue
        raise OSError("no fileno")

    def isatty(self):
        return False


def bootstrap():
    """冻结包启动第一步：建目录、铺种子、把日志落到用户目录。可重复调用。"""
    if not FROZEN:
        return
    for d in (USER_DIR, USER_WS, LOG_DIR, PLUGIN_DIR):
        try:
            os.makedirs(d, exist_ok=True)
        except OSError:
            pass

    # 插件目录里放一份说明和一个「去掉 .txt 就生效」的示例，现场演示不用另外带文件。
    try:
        readme = os.path.join(PLUGIN_DIR, "放插件到这里.txt")
        with io.open(readme, "w", encoding="utf-8") as f:
            f.write(
                "技能插件化演示\n"
                "==============\n"
                "把一个 .py 文件放进本目录，重启 Viewsprouter，它会自动变成一个新工具。\n"
                "同目录的「_示例插件.py.txt」去掉 .txt 后缀即可当场验证。\n\n"
                "插件写法：继承 tools.base.Tool，填 name / display_name / description /\n"
                "parameters，实现 run(self, **args) 返回\n"
                '{\"ok\": True, \"summary\": \"...\", \"data\": {}, \"artifacts\": []}。\n'
                "启动日志会打印「[工具发现] 外部插件：N 个」。\n"
                "删掉这个文件再重启，工具就会消失——不需要改主程序任何一行。\n"
            )
        demo = os.path.join(PLUGIN_DIR, "_示例插件.py.txt")
        if not os.path.exists(demo):
            with io.open(demo, "w", encoding="utf-8") as f:
                f.write(_DEMO_PLUGIN)
        # 随包外部插件（如「每日一破」）：每次启动覆盖，保证升级后同步；
        # 失败也不影响启动——最坏是面板里少一张卡。
        for name in _BUNDLED_PLUGINS:
            src = _bundled_plugin_src(name)
            if not src:
                continue
            try:
                with io.open(os.path.join(PLUGIN_DIR, name), "w", encoding="utf-8") as f:
                    f.write(src)
            except OSError:
                pass
    except OSError:
        pass

    # 种子随版本更新，每次启动覆盖；本机缓存（hunt_cache.json 等）只在缺失时铺一次。
    try:
        if os.path.isdir(RES_WS):
            for fn in os.listdir(RES_WS):
                if not (fn.endswith(".json") or fn.endswith(".csv")):
                    continue
                src, dst = os.path.join(RES_WS, fn), os.path.join(USER_WS, fn)
                if fn.endswith(".seed.json") or not os.path.exists(dst):
                    try:
                        shutil.copy2(src, dst)
                    except OSError:
                        pass
    except OSError:
        pass

    try:
        log = io.open(LOG_FILE, "a", encoding="utf-8", errors="replace", buffering=1)
        log.write("\n===== Viewsprouter exe 启动 %s =====\n" %
                 __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        sys.stdout = _Tee(getattr(sys, "__stdout__", None), log)
        sys.stderr = _Tee(getattr(sys, "__stderr__", None), log)
    except Exception:
        pass

    # 不依赖双击时的工作目录：所有路径都走绝对路径。
    # cwd 统一到「用户目录」而不是包根 —— 单文件版包根是 %TEMP%\\_MEIxxxxx，
    # 若把 cwd 留在那儿，进程退出时 PyInstaller 清理临时目录会被占用而失败。
    try:
        os.chdir(USER_DIR)
    except OSError:
        pass
