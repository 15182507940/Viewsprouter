# -*- coding: utf-8 -*-
"""一键打「能跑的分发包」。

为什么需要它：直接拷目录 / 打 zip 会漏掉三样东西——
  · cpp-engine/engine.exe（.gitignore 里被忽略，但它是核心功能，必须带）
  · samples/（不给样例数据，对方连演示都跑不起来）
而且会误带：.env（你的密钥）、workspace/（你的观看记录）、新增工具/（第三方且含伪造签名）。

用法：
    python build_release.py                # 版本号自动取 v1.0-今天
    python build_release.py --version v1.1 # 手动指定版本（改功能后建议升）
    python build_release.py --keep         # 复用已有 dist 目录（不重新解压）

改完代码之后的标准动作：跑根目录的「发版.bat」，或按顺序
    python minibuddy/doctor.py   →   python build_release.py
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = HERE


def _arg(flag, default=""):
    if flag in sys.argv:
        i = sys.argv.index(flag)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return default


BUILD_TS = time.strftime("%Y-%m-%d %H:%M:%S")
VERSION = _arg("--version", "v1.0-" + time.strftime("%Y%m%d"))
NAME = "MiniWorkBuddy-%s-win64" % VERSION
DIST = os.path.join(ROOT, "dist")
OUT = os.path.join(DIST, NAME)

# 顶层要带过去的东西
INCLUDE = [
    ("minibuddy", "服务主体（Python 内核 + 前端 + 工具）"),
    ("samples", "两份对比样例数据（没有它演示不了）"),
    ("cpp-engine", "C++ 统计引擎（engine.exe 必须一起走）"),
]
# 额外要带的单文件
INCLUDE_FILES = ["README-运行说明.md",
                 os.path.join("assets", "icon", "icon-N17.ico"),
                 # 种子缓存：断网/被墙时也能给出真实搜过的结果（workspace 整体被排除，这里单独收）
                 os.path.join("minibuddy", "workspace", "hunt_cache.seed.json"),
                 # 粉丝量种子：没有它，断网时每条资源都显示不出「粉丝 580 万」这个可信度标签
                 os.path.join("minibuddy", "workspace", "up_fans.seed.json")]

# 绝不能进包
DENY_DIRS = {"__pycache__", "workspace", ".git", ".workbuddy", "dist",
             "新增工具", "demo", ".codeartsdoer"}
DENY_FILES = {".env", ".DS_Store"}
DENY_EXT = {".pyc", ".o", ".obj", ".bak", ".log", ".tmp"}


def skip(name):
    if name in DENY_DIRS or name in DENY_FILES:
        return True
    return os.path.splitext(name)[1].lower() in DENY_EXT


def copy_tree(src, dst):
    shutil.copytree(src, dst, ignore=lambda d, names: [n for n in names if skip(n)])


def check_engine():
    """静态链接才能保证「拷到别人电脑上也能跑」。"""
    exe = os.path.join(OUT, "cpp-engine", "engine.exe")
    if not os.path.exists(exe):
        print("[X] 包里没有 cpp-engine/engine.exe —— 核心功能会缺失")
        print("    先运行 cpp-engine/build.bat 编译（需要 g++）")
        return False
    blob = open(exe, "rb").read()
    if b"libstdc++-6.dll" in blob or b"libgcc_s_seh-1.dll" in blob:
        print("[!] engine.exe 是动态链接（依赖 MinGW 运行库）")
        print("    别人电脑没装 MinGW 就跑不起来，检测会直接失败。")
        print("    请重新编译：g++ -O2 -std=c++17 -static -static-libgcc "
              "-static-libstdc++ main.cpp -o engine.exe")
        return False
    print("[√] engine.exe %.0f KB，静态链接，可跨机器分发" % (len(blob) / 1024.0))
    return True


def write_launcher():
    """顶层放一个「启动.bat」，对方不用知道 python 在哪个子目录里。"""
    bat = ("@echo off\r\n"
           "chcp 65001 >nul\r\n"
           "title MiniWorkBuddy 一键启动\r\n"
           "cd /d \"%~dp0minibuddy\"\r\n"
           "call run.bat\r\n")
    p = os.path.join(OUT, "启动.bat")
    with io.open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(bat)
    return p


def write_silent_launcher():
    """顶层放一个「启动.vbs」：对方双击后全程无黑框。

    注意必须存成 UTF-16 LE + BOM——存成 UTF-8 时脚本宿主按 GBK 解析中文，
    会报「未结束的字符串常量」(800A0409)。
    """
    vbs = ("' MiniWorkBuddy 静默启动：双击后全程无黑框，浏览器自动打开\r\n"
           "Option Explicit\r\n"
           "Dim sh, fso, here, rc, logPath, ask\r\n"
           "Set sh = CreateObject(\"WScript.Shell\")\r\n"
           "Set fso = CreateObject(\"Scripting.FileSystemObject\")\r\n"
           "here = fso.GetParentFolderName(WScript.ScriptFullName)\r\n"
           "sh.CurrentDirectory = here & \"\\minibuddy\"\r\n"
           "rc = sh.Run(\"cmd /c run.bat\", 0, True)\r\n"
           "If rc <> 0 Then\r\n"
           "    logPath = here & \"\\minibuddy\\logs\\backend.log\"\r\n"
           "    ask = MsgBox(\"后端没能启动（退出码 \" & rc & \"）。\" & vbCrLf & vbCrLf & _\r\n"
           "                 \"要现在打开日志看看吗？\" & vbCrLf & logPath, _\r\n"
           "                 4 + 48, \"MiniWorkBuddy 启动失败\")\r\n"
           "    If ask = 6 Then\r\n"
           "        If fso.FileExists(logPath) Then\r\n"
           "            sh.Run \"notepad.exe \"\"\" & logPath & \"\"\"\", 1, False\r\n"
           "        End If\r\n"
           "    End If\r\n"
           "End If\r\n")
    p = os.path.join(OUT, "启动.vbs")
    with io.open(p, "w", encoding="utf-16", newline="") as fh:
        fh.write(vbs)
    return p


def bump_cache_in_release():
    """把包里前端资源版本号改成这次的打包时间。

    前端改完不升 ?v= 的话，对方浏览器会继续用旧缓存，现象是「他说你改的东西没出现」。
    这里只改 dist 里的副本，不动源码 —— 你自己开发时按需手动升。
    """
    p = os.path.join(OUT, "minibuddy", "frontend", "index.html")
    if not os.path.exists(p):
        return ""
    stamp = time.strftime("%Y%m%d%H%M")
    txt = io.open(p, encoding="utf-8").read()
    new, n = re.subn(r"\?v=[0-9A-Za-z_.-]+", "?v=" + stamp, txt)
    if n:
        io.open(p, "w", encoding="utf-8").write(new)
    return stamp


def git_commit():
    """代码版本指纹。有未提交改动时标上 +未提交，免得日后对不上。"""
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                           capture_output=True, timeout=10)
        head = r.stdout.decode("utf-8", "ignore").strip() or "（无提交）"
    except Exception:
        return "（非 git 仓库）"
    try:
        st = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                            capture_output=True, timeout=10)
        if st.stdout.strip():
            head += " +未提交改动"
    except Exception:
        pass
    return head


def write_build_info(stamp):
    """版本指纹：对方报问题时，先让他把这个文件发过来。"""
    exe = os.path.join(OUT, "cpp-engine", "engine.exe")
    size = os.path.getsize(exe) if os.path.exists(exe) else 0
    txt = (
        "MiniWorkBuddy 构建信息\r\n"
        "========================================\r\n"
        "版本号    %s\r\n"
        "构建时间  %s\r\n"
        "代码版本  %s\r\n"
        "前端缓存  ?v=%s\r\n"
        "引擎      engine.exe %.0f KB（静态链接）\r\n"
        "\r\n"
        "这份包由 build_release.py 生成；排查问题请把本文件一起发回。\r\n"
        "源码在哪：向作者索取 git 仓库，不要在这个目录里改代码 —— 改完重新打包才会生效。\r\n"
    ) % (VERSION, BUILD_TS, git_commit(), stamp or "-", size / 1024.0)
    p = os.path.join(OUT, "BUILD-INFO.txt")
    with io.open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(txt)
    return p


def fill_env_template():
    """包里给 .env.example，并把「密钥要自己填」写在明显的位置。"""
    src = os.path.join(OUT, "minibuddy", ".env.example")
    if os.path.exists(src):
        txt = io.open(src, encoding="utf-8").read()
        if "首次运行" not in txt:
            txt = ("# 【首次运行】把本文件复制成 .env，填入你自己的 DEEPSEEK_API_KEY。\n"
                   "# 不填也能跑：run.bat 会自动切到 MOCK 离线演示（报告是模板数据）。\n"
                   "# 密钥不要发给别人，一人一个。\n\n") + txt
            io.open(src, "w", encoding="utf-8").write(txt)


def tree_summary():
    total = 0
    lines = []
    for base, dirs, files in os.walk(OUT):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        size = sum(os.path.getsize(os.path.join(base, f)) for f in files)
        rel = os.path.relpath(base, OUT)
        if rel == ".":
            continue
        if rel.count(os.sep) == 0:
            lines.append("  %-28s %6.1f MB" % (rel + "/", size / 1048576.0))
        total += size
    return lines, total


def main():
    print("打包 %s\n" % NAME)
    if os.path.exists(OUT) and "--keep" not in sys.argv:
        shutil.rmtree(OUT)
    os.makedirs(OUT, exist_ok=True)

    for rel, why in INCLUDE:
        src = os.path.join(ROOT, rel)
        if not os.path.exists(src):
            print("[X] 缺少 %s（%s）" % (rel, why))
            return 1
        dst = os.path.join(OUT, rel)
        if os.path.exists(dst):
            continue
        copy_tree(src, dst)
        print("[√] 已收 %-22s %s" % (rel + "/", why))

    for rel in INCLUDE_FILES:
        src = os.path.join(ROOT, rel)
        if os.path.exists(src):
            os.makedirs(os.path.dirname(os.path.join(OUT, rel)), exist_ok=True)
            shutil.copy2(src, os.path.join(OUT, rel))
            print("[√] 已收 %s" % rel)



    write_launcher()
    write_silent_launcher()
    fill_env_template()
    print("[√] 已生成 启动.vbs（双击即可，全程无黑框）与 启动.bat（调试备用）")

    stamp = bump_cache_in_release()
    if stamp:
        print("[√] 前端缓存号已置为 ?v=%s（对方不会读到旧缓存）" % stamp)
    write_build_info(stamp)
    print("[√] 已写 BUILD-INFO.txt（版本 %s · 提交 %s）" % (VERSION, git_commit()))

    ok = check_engine()

    # 防呆：包里不该出现密钥与用户数据
    leaks = []
    for base, dirs, files in os.walk(OUT):
        for f in files:
            if f == ".env":
                leaks.append(os.path.join(base, f))
    if leaks:
        print("[X] 包里有 .env，可能泄露密钥：%s" % leaks)
        ok = False

    lines, total = tree_summary()
    print("\n内容清单")
    print("-" * 42)
    for ln in lines:
        print(ln)
    print("-" * 42)
    print("  合计 %.1f MB" % (total / 1048576.0))

    # 打 zip
    zpath = os.path.join(DIST, NAME + ".zip")
    if os.path.exists(zpath):
        os.remove(zpath)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
        for base, dirs, files in os.walk(OUT):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for f in files:
                full = os.path.join(base, f)
                zf.write(full, os.path.join(NAME, os.path.relpath(full, OUT)))
    print("\n[√] %s  (%.1f MB)" % (zpath, os.path.getsize(zpath) / 1048576.0))

    # 打完就清掉解包出来的中间目录：dist/ 里只留 zip，避免每次发版都多一份 1MB 的副本。
    # 想保留就加 --keep（例如要进去检查某个文件）。
    if ok and "--keep" not in sys.argv:
        try:
            shutil.rmtree(OUT)
            print("[√] 已清理解包中间目录（dist 只留 zip；要保留请加 --keep）")
        except OSError as e:
            print("[!] 中间目录没删掉（不影响 zip）：%s" % e)

    print("\n发给别人时：让对方解压后双击「启动.vbs」（无黑框），"
          "第一次会装依赖；没有密钥就自动走离线演示。")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
