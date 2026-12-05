"""把 Viewsprouter 打成「真·单文件」exe（onefile）。

用法（在副本根目录）：
    _exe_build\\.venv\\Scripts\\python.exe _exe_build\\build_onefile.py

产出：
    _exe_build\\dist\\Viewsprouter-单文件版.exe   ← 只发这一个文件

与 build_exe.py（onedir）共用同一份源码、同一套路径垫片和同一份资源清单，
区别只在 spec：把 binaries/datas 一起塞进 EXE，不再生成 _internal 文件夹。
安全红线与目录版一致：.env / key.env / .devmode / 运行缓存 / 备份 / venv 一律不进包。
"""
import io
import os
import sys
import json
import shutil
import subprocess

import build_exe as B            # 复用 tool_modules() / data_files() / check_clean()

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SPEC = os.path.join(HERE, "Viewsprouter-onefile.spec")
OUT = os.path.join(HERE, "out-onefile")
WORK = os.path.join(HERE, "work-onefile")
DIST = os.path.join(HERE, "dist")
FINAL = os.path.join(DIST, "Viewsprouter-单文件版.exe")

ONEFILE_SPEC = '''# -*- mode: python ; coding: utf-8 -*-
# 由 build_onefile.py 生成，请勿手工维护。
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
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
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
'''


def main():
    if not os.path.isfile(B.VENV_PY):
        print("缺少构建环境：", B.VENV_PY)
        return 1

    names = B.tool_modules()
    io.open(B.MODULES_JSON, "w", encoding="utf-8").write(
        json.dumps(names, ensure_ascii=False, indent=2))
    print("[1/5] 工具模块清单：%d 个" % len(names))

    hidden = (["runtime_paths", "app", "cloud_team", "sandbox", "session_store",
               "agent.loop", "agent.reviewer", "tools.base", "tools.registry",
               "tools.cocoon_progress",
               # 采集链路里在函数体内 import，且 exe 里必须能找到（只有 IE 的机器全靠它）
               "bili_api", "bili_live", "douyin_api", "douyin_live", "ie_cookie",
               "portable_browser", "cdp"]
              + ["tools." + n for n in names])
    excludes = ["tkinter", "matplotlib", "numpy", "PIL", "pytest", "IPython",
                "jupyter", "scipy", "pandas", "PyQt5", "PySide2", "wx"]
    icon = os.path.join(ROOT, "assets", "icon", "icon-N17.ico")
    datas = B.data_files()
    # 单文件版同样做一次「资源白名单」自检，杜绝把本机钥匙/缓存塞进 exe
    bad_src = [p for p, _ in datas
               if os.path.basename(p).lower() in
               (".env", "key.env", ".devmode", "hunt_cache.json",
                "hunt_seen.json", "up_fans.json", "douyin_diag.json",
                "session.json", "agent_session.json")]
    if bad_src:
        print("拒绝打包，资源清单含敏感文件：", bad_src)
        return 3

    io.open(SPEC, "w", encoding="utf-8").write(ONEFILE_SPEC.format(
        root=ROOT, mb=B.MB, here=HERE, datas=datas, hidden=hidden,
        excludes=excludes, icon=icon if os.path.isfile(icon) else None,
        entry=os.path.join(HERE, "exe_entry.py")))
    print("[2/5] 已生成 onefile spec，随包资源 %d 项" % len(datas))

    import time
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for d in (OUT, WORK):
        if os.path.isdir(d):
            # 归档而不是批量删除（安全策略 + 便于回滚）
            os.rename(d, d + "-prev-" + stamp)
            print("    旧产物已归档：", d + "-prev-" + stamp)
    cmd = [B.VENV_PY, "-m", "PyInstaller", "--noconfirm", "--clean",
           "--distpath", OUT, "--workpath", WORK, SPEC]
    print("[3/5] 开始打包单文件（约 2~4 分钟）…")
    r = subprocess.run(cmd, cwd=ROOT)
    if r.returncode != 0:
        print("打包失败，PyInstaller 退出码：", r.returncode)
        return r.returncode

    built = os.path.join(OUT, "Viewsprouter.exe")
    if not os.path.isfile(built):
        print("打包结果里找不到 exe：", built)
        return 2
    # 单文件版目录里只应有 exe 本身；多出别的东西说明 COLLECT 没去掉
    leftovers = [f for f in os.listdir(OUT) if f != "Viewsprouter.exe"]
    if leftovers:
        print("警告：输出目录还有其它文件，不是纯单文件：", leftovers[:10])

    os.makedirs(DIST, exist_ok=True)
    shutil.copy2(built, FINAL)
    size = os.path.getsize(FINAL) / 1024 / 1024
    print("[4/5] 单文件成品：", FINAL)
    print("      体积：%.1f MB" % size)
    bad = B.check_clean(OUT)
    print("[5/5] 安全校验：%s" % ("通过，包内无凭据/缓存/备份"
                                if not bad else "发现 %d 项 %s" % (len(bad), bad[:5])))
    if bad:
        return 3
    # 打包成功后立刻同步到副本根目录并校验，确保用户双击的位置就是最新版。
    # 同步失败会让整个打包以非零码退出。
    # 干净构建（build.py 设 VP_BUILD_CLEAN=1）下没有「副本根目录」，跳过同步。
    if os.environ.get("VP_BUILD_CLEAN") != "1":
        try:
            import sync_root
            rc = sync_root.sync_all(verbose=True)
            if rc:
                print("      ⚠️ 同步到根目录失败（见上），本次单文件仅在 dist 里，用户点到的仍是旧版！")
                return rc
        except Exception as e:
            print("      ⚠️ 同步模块调用失败：", e)
            return 4
    else:
        print("      [干净构建] 已跳过同步到副本根目录，产物保留在 dist/ 内")

    # 同步成功后重建「对话区 UI 预览」页，确保用户眼前那页永远跟真实 CSS 同步。
    try:
        import build_ui_preview
        build_ui_preview.build(verbose=True)
    except Exception as e:
        print("      ⚠️ 重建 UI 预览页失败（不影响 exe）：", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
