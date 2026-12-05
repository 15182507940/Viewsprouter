"""把 Viewsprouter 打成 Windows 目录版 exe（onedir）。

用法（在副本根目录）：
    _exe_build\\.venv\\Scripts\\python.exe _exe_build\\build_exe.py

产出：
    _exe_build\\out\\Viewsprouter\\Viewsprouter.exe   ← 整个文件夹发给别人

只读取源码树，不修改源码；构建产物全部留在 _exe_build/ 内。
安全红线：.env / key.env / .devmode / workspace 运行缓存 / _bak-* / .venv 一律不进包。
"""
import io
import os
import re
import sys
import json
import shutil
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))          # _exe_build/
ROOT = os.path.dirname(HERE)                                # 包根
MB = os.path.join(ROOT, "minibuddy")
TOOLS = os.path.join(MB, "tools")
VENV_PY = os.path.join(HERE, ".venv", "Scripts", "python.exe")
SPEC = os.path.join(HERE, "Viewsprouter.spec")
# 允许用环境变量换输出目录：旧产物被别的进程占用时，不删不改名，往新目录里打
OUT = os.path.join(HERE, os.environ.get("BUILD_OUT", "out"))
WORK = os.path.join(HERE, os.environ.get("BUILD_WORK", "work"))
MODULES_JSON = os.path.join(HERE, "tools_modules.json")

SKIP_TOOLS = {"__init__", "base", "registry"}


def tool_modules():
    names = []
    for fn in sorted(os.listdir(TOOLS)):
        if not fn.endswith(".py") or fn.startswith("_"):
            continue
        n = fn[:-3]
        if n in SKIP_TOOLS:
            continue
        names.append(n)
    return names


def data_files():
    """(源绝对路径, 包内相对路径)。只挑发布必需的静态资源。"""
    out = []
    frontend = os.path.join(MB, "frontend")
    for fn in sorted(os.listdir(frontend)):
        p = os.path.join(frontend, fn)
        if os.path.isfile(p) and not fn.startswith("."):
            out.append((p, os.path.join("minibuddy", "frontend")))
    # 离线种子：只要 *.seed.json。hunt_cache.json / hunt_seen.json 是本机痕迹，绝不外发。
    ws = os.path.join(MB, "workspace")
    for fn in sorted(os.listdir(ws)):
        if fn.endswith(".seed.json"):
            out.append((os.path.join(ws, fn), os.path.join("minibuddy", "workspace")))
    # 演示样例（纯 CSV，无密钥）
    samples = os.path.join(ROOT, "samples")
    for fn in sorted(os.listdir(samples)):
        if fn.endswith(".csv"):
            out.append((os.path.join(samples, fn), "samples"))
    engine = os.path.join(ROOT, "cpp-engine", "engine.exe")
    if os.path.isfile(engine):
        out.append((engine, "cpp-engine"))
    icon = os.path.join(ROOT, "assets", "icon", "icon-N17.ico")
    if os.path.isfile(icon):
        out.append((icon, os.path.join("assets", "icon")))
    # 随包外部插件（Skill）：打进包内 _bundled_plugins/，
    # 冻结态由 runtime_paths.bootstrap() 铺到用户插件目录再被 registry 发现。
    # 这样「每日一破」在用户机器上仍是外部插件：删掉它，面板里就没了——插件化眼见为实。
    plugins = os.path.join(ROOT, "plugins")
    if os.path.isdir(plugins):
        for fn in sorted(os.listdir(plugins)):
            p = os.path.join(plugins, fn)
            if fn.endswith(".py") and not fn.startswith("_") and os.path.isfile(p):
                out.append((p, os.path.join("_bundled_plugins")))
    out.append((MODULES_JSON, "."))
    # 团队台账配置（可选联网功能）：随包但不启用，发布后由分发者填入云端地址。
    team_cfg = os.path.join(MB, "team_config.json")
    if os.path.isfile(team_cfg):
        out.append((team_cfg, "minibuddy"))
    # Win7 兼容层：Python 3.8 的 ucrtbase.dll 会导入 4 个 Win10 才内置的
    # api-ms-win-* API set。这里把同签名转发 DLL 放进 _MEIPASS 根目录，
    # 目标机就不必预装 Universal CRT / VC++ 运行库。
    # 内置便携浏览器：抖音网页版在 IE11 里打不开（白屏），只有 IE 的机器
    # 靠它真扫码登录、真采集。没这个包时功能自动退化，不影响启动。
    chrome_pack = os.path.join(ROOT, "_browser", "chrome.tar.xz")
    if os.path.isfile(chrome_pack):
        out.append((chrome_pack, "_browser"))
    apisets = os.path.join(HERE, "win7_apisets")
    if os.path.isdir(apisets):
        for fn in sorted(os.listdir(apisets)):
            if fn.lower().endswith(".dll"):
                out.append((os.path.join(apisets, fn), "."))
    return out


SPEC_TEMPLATE = '''# -*- mode: python ; coding: utf-8 -*-
# 由 build_exe.py 生成，请勿手工维护。
import os

PROJECT_ROOT = {root!r}
MB = {mb!r}
DATAS = {datas!r}
HIDDEN = {hidden!r}
EXCLUDES = {excludes!r}
ICON = {icon!r}
ENTRY = {entry!r}

a = Analysis(
    [ENTRY],
    pathex=[PROJECT_ROOT, MB, {here!r}],
    binaries=[],
    datas=DATAS,
    hiddenimports=HIDDEN,
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Viewsprouter',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,                       # 静默启动，日志写用户目录
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='Viewsprouter',
)
'''

START_HERE = """Viewsprouter · 信息破茧  Windows 目录版
=========================================

【怎么启动】
  双击 Viewsprouter.exe。等 1~2 秒会自动打开浏览器（127.0.0.1:8000）。
  启动后没有窗口是正常的：日志写在
      %LOCALAPPDATA%\\Viewsprouter\\exe\\logs\\backend.log
  可双击同目录的「查看日志.bat」直接打开。
  关闭浏览器页面约 3 秒后后端会自动退出。
  若浏览器没自动打开，手动在地址栏输入 127.0.0.1:8000 即可。

  未签名的 exe 可能被 Windows Defender SmartScreen 拦一次：
  弹窗时点「更多信息」→「仍要运行」。这不影响程序本身。
  8000 端口被占用时，可在命令行 set PORT=8011 后再启动 exe。

【对话模式（默认）】
  打开就是一条对话：说一句话，Agent 自己拆步骤、调工具，最后把报告做成一张文件卡。
  界面上没有「开始检测」按钮，也不用去左栏选数据源；一句话发出去就由 Agent 接着跑。
  首次使用若还没有观看记录，对话里会给一张「去采集」卡片，点它采集 B站 / 抖音；
  采集完成后会自动接着你刚才那句继续，不用再说一遍、也不用点任何按钮。
  点文件卡才会从右侧放出报告栏；右栏头部「收起 ›」可随时收回去，
  收起后右边留一条细把手，点一下再放出。刷新页面后文件卡会从本机会话里接回来。
  报告生成后可以直接接着说「换个角度再来一版」或「多给点抖音的资源」，不用从头走一遍。
  右上角「▦ 手动模式」可切回旧三栏（左栏选数据源、点开始检测）；
  在地址后面加 ?mode=classic 也能直接以手动模式打开。
  应用内「? 使用说明」已改为对话模式 5 页；投屏可用 ?guide=1~5 直接翻页。

【第一次使用必须有自己的钥匙】
  本程序不带任何 API key。首次打开会显示锁死提示，点「🔑 钥匙管理」
  填入你自己的 DeepSeek API key 并验证激活即可。
  钥匙保存在本机 %APPDATA%\\Viewsprouter\\key.env，不会随本文件夹外传，
  也不会因为覆盖/换版本而丢失。没有 key 时所有功能都是锁定的，这是设计不是故障。

【不要删的东西】
  _internal\\ 是 Python 运行时和依赖，删了 exe 就打不开；
  minibuddy\\frontend、cpp-engine\\engine.exe、assets\\ 是页面与指标引擎。
  整个文件夹整体复制/压缩分发，别只拿 exe。

【使用者管理 + 本地管理页（后台）】
  主页「当前使用者」下拉可切换使用者：切换后会自动开一条新对话，
  这一轮的报告与采集数据归到所选使用者名下，彼此隔离。
  浏览器地址栏输入 127.0.0.1:8000/admin，或点左栏「🗂 本地管理页」，
  可新建 / 改名 / 删除使用者（删人会连带清掉其名下数据），
  并管理本机的报告档案、每条对话的采集数据、缓存文件、运行日志尾部。
  数据不出本机；软件锁死时本页同样锁定。

【团队测试台账（可选 · 联网）】
  分发给同学测试时：对方打开软件后点主页「☁ 团队登记」，填昵称和团队邀请码；
  你到 /admin 的「团队测试台账」区输入管理员口令，就能看到谁在测、什么版本、
  出了几份报告、最近是否在线。主页「当前使用者」下拉里也会多一个只读分组。
  云端只收昵称/机器名/版本/报告数/在线时间，绝不上传观看记录与报告内容；
  没配云端或断网时本功能自动关闭，本地检测完全不受影响。
  详情见 README「团队测试台账」一节。

【技能插件化（加分项现场演示）】
  把任意 .py 插件放进
      %LOCALAPPDATA%\\Viewsprouter\\exe\\workspace\\plugins\\
  重启本程序，启动日志会打印「[工具发现] 外部插件：N 个」，新工具自动出现在
  模型可用的工具列表里。该目录里已放好「放插件到这里.txt」和「_示例插件.py.txt」，
  把示例文件名末尾的 .txt 去掉即可当场验证；删掉再重启，工具就消失。
  整个过程不需要改主程序、也不需要重装。

【数据源】
  B 站 / 抖音观看记录的读取依赖本机浏览器已登录，并按项目说明开启远程调试；
  这部分登录态不在本包里，对方需要自己的浏览器与账号。
  破茧资源来自 B 站公开搜索实时抓取，报告中已标注来源。

【打包来源】
  本包由 _exe_build\\build_exe.py 从源码树构建，构建脚本和 venv 不在分发目录内。
  不含 .env / key.env / .devmode / 个人缓存 / 备份目录。
"""


def check_clean(target):
    """分发安全校验：包里不许出现任何凭据或个人运行痕迹。"""
    bad = []
    for base, dirs, files in os.walk(target):
        dirs[:] = [d for d in dirs if not d.startswith("_bak")]
        for fn in files:
            low = fn.lower()
            if (low == ".env" or low.endswith("key.env") or low == ".devmode"
                    or low in ("hunt_cache.json", "hunt_seen.json", "up_fans.json",
                               "douyin_diag.json", "discovered.json", "session.json",
                               "agent_session.json")
                    or low.endswith(".pyc") and "__pycache__" in base):
                bad.append(os.path.join(base, fn))
        for d in list(dirs):
            if d.startswith("_bak") or d == "__pycache__" or d == ".venv":
                bad.append(os.path.join(base, d) + "\\")
    return bad


def main():
    if not os.path.isfile(VENV_PY):
        print("缺少构建环境：", VENV_PY)
        print("请先运行： python -m venv _exe_build\\.venv 并 pip install -r minibuddy\\requirements.txt + pyinstaller")
        return 1

    names = tool_modules()
    io.open(MODULES_JSON, "w", encoding="utf-8").write(json.dumps(names, ensure_ascii=False, indent=2))
    print("[1/5] 工具模块清单：%d 个 → tools_modules.json" % len(names))

    hidden = (["runtime_paths", "app", "cloud_team", "sandbox", "session_store",
               "agent.loop", "agent.reviewer", "agent.scout", "agent.executor",
               "agent.memory", "agent.llm", "tools.base", "tools.registry",
               "tools.cocoon_progress",
               # 采集链路里在函数体内 import，且 exe 里必须能找到（只有 IE 的机器全靠它）
               "bili_api", "bili_live", "douyin_api", "douyin_live", "ie_cookie",
               "portable_browser", "cdp"]
              + ["tools." + n for n in names])
    excludes = ["tkinter", "matplotlib", "numpy", "PIL", "pytest", "IPython",
                "jupyter", "scipy", "pandas", "PyQt5", "PySide2", "wx"]
    icon = os.path.join(ROOT, "assets", "icon", "icon-N17.ico")
    spec_src = SPEC_TEMPLATE.format(
        root=ROOT, mb=MB, here=HERE, datas=data_files(), hidden=hidden,
        excludes=excludes, icon=icon if os.path.isfile(icon) else None,
        entry=os.path.join(HERE, "exe_entry.py"))
    io.open(SPEC, "w", encoding="utf-8").write(spec_src)
    print("[2/5] 已生成 spec：", SPEC)

    if os.path.isdir(OUT):
        # 不批量删除旧产物（安全策略会拦，且留一份便于回滚）：
        # 直接改名归档，让 PyInstaller 往全新的目录里写。
        import time
        prev = OUT + "-prev-" + time.strftime("%Y%m%d-%H%M%S")
        os.rename(OUT, prev)
        print("    旧产物已归档：", prev)
    cmd = [VENV_PY, "-m", "PyInstaller", "--noconfirm", "--clean",
           "--distpath", OUT, "--workpath", WORK, SPEC]
    print("[3/5] 开始打包（约 1~3 分钟）…")
    r = subprocess.run(cmd, cwd=ROOT)
    if r.returncode != 0:
        print("打包失败，PyInstaller 退出码：", r.returncode)
        return r.returncode

    target = os.path.join(OUT, "Viewsprouter")
    if not os.path.isfile(os.path.join(target, "Viewsprouter.exe")):
        print("打包结果里找不到 exe：", target)
        return 2

    io.open(os.path.join(target, "START-HERE.txt"), "w", encoding="utf-8-sig").write(START_HERE)
    io.open(os.path.join(target, "查看日志.bat"), "w", encoding="gbk").write(
        '@echo off\r\nstart "" notepad "%LOCALAPPDATA%\\Viewsprouter\\exe\\logs\\backend.log"\r\n')
    print("[4/5] 已写入 START-HERE.txt / 查看日志.bat")

    bad = check_clean(target)
    size = sum(os.path.getsize(os.path.join(b, f))
               for b, _, fs in os.walk(target) for f in fs)
    print("[5/5] 成品：", target)
    print("      文件数：%d，体积：%.1f MB" % (
        sum(len(fs) for _, _, fs in os.walk(target)), size / 1024 / 1024))
    if bad:
        print("      ⚠️ 安全校验发现 %d 项：" % len(bad))
        for p in bad[:20]:
            print("        ", p)
        return 3
    print("      安全校验通过：无 .env / key.env / .devmode / 个人缓存 / 备份目录")

    # 打包成功后立刻同步到副本根目录并校验，确保用户双击的位置就是最新版。
    # 同步失败会让整个打包以非零码退出，不会被当成成功。
    # 干净构建（build.py 设 VP_BUILD_CLEAN=1）下没有「副本根目录」，跳过同步，
    # 产物保留在 _exe_build/out/ 内即为交付物。
    if os.environ.get("VP_BUILD_CLEAN") != "1":
        try:
            import sync_root
            rc = sync_root.sync_all(verbose=True)
            if rc:
                print("      ⚠️ 同步到根目录失败（见上），本次产物仅在 out 里，用户点到的仍是旧版！")
                return rc
        except Exception as e:
            print("      ⚠️ 同步模块调用失败：", e)
            return 4
    else:
        print("      [干净构建] 已跳过同步到副本根目录，产物保留在 out/ 内")

    # 同步成功后重建「对话区 UI 预览」页，确保用户眼前那页永远跟真实 CSS 同步。
    try:
        import build_ui_preview
        build_ui_preview.build(verbose=True)
    except Exception as e:
        print("      ⚠️ 重建 UI 预览页失败（不影响 exe）：", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
