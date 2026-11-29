# -*- coding: utf-8 -*-
"""Viewsprouter 一键可复现构建：干净仓库 → 可运行包。

用法（在仓库根目录）：
    py -3.14 build.py            # 完整构建
    py -3.14 build.py --check    # 只检查前置条件（不装依赖、不打包）

产出：
    _exe_build/out/Viewsprouter/Viewsprouter.exe   ← 目录版，整个文件夹分发
    _exe_build/BUILD-INFO.txt                      ← 版本 / commit / 时间 / 依赖指纹

为什么需要这一层：
    仓库里已有 build_exe.py，但它默认依赖本机状态：
      ① 依赖装在 _exe_build/.venv（被 gitignore，干净仓库没有）
      ② 末尾强制把产物同步到「副本根目录」（干净 clone 没有这个概念）
    本脚本补齐这两步，并在最后写 BUILD-INFO.txt，让产物能反查来源。

复现要点：
    1. 依赖走 minibuddy/requirements.lock.txt（精确版本），不读宽松的 requirements.txt
    2. engine.exe 不在仓库里，缺失或源码更新时自动用 g++ 静态编译
    3. 样例 CSV 缺失时自动生成
    4. 构建环境隔离在 _exe_build/.venv，不污染系统 Python
    5. VP_BUILD_CLEAN=1 让打包脚本跳过「同步到副本根目录」
    6. 产物带 BUILD-INFO.txt，记录 commit / 构建时间 / 依赖版本

前置条件：
    - Python 3.14（py -3.14 可用）
    - g++（MinGW，已在 PATH，用于静态编译 C++ 引擎）
    - 网络（首次构建下载依赖与 PyInstaller；可走系统代理）
"""
import os
import sys
import time
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXE_BUILD = HERE / "_exe_build"
VENV = EXE_BUILD / ".venv"
VENV_PY = VENV / "Scripts" / "python.exe"
MB = HERE / "minibuddy"
LOCK = MB / "requirements.lock.txt"
ENGINE_SRC = HERE / "cpp-engine" / "main.cpp"
ENGINE = HERE / "cpp-engine" / "engine.exe"
SAMPLE = HERE / "samples" / "demo_cocoon.csv"
SAMPLE_GEN = HERE / "samples" / "gen_samples.py"
TARGET = EXE_BUILD / "out" / "Viewsprouter" / "Viewsprouter.exe"
BUILD_INFO = EXE_BUILD / "BUILD-INFO.txt"


def run(cmd, cwd=None, env=None, label=""):
    """执行命令，失败立刻抛出并带上标签，避免静默跳过。"""
    if label:
        print("  $ " + label, flush=True)
    r = subprocess.run([str(x) for x in cmd], cwd=str(cwd) if cwd else None,
                       env=env, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("命令失败（退出码 %d）：%s" % (r.returncode, " ".join(map(str, cmd))))
    return r


def py314():
    """返回 py -3.14 的命令前缀。"""
    py = shutil.which("py")
    if not py:
        raise RuntimeError("找不到 py 启动器。请安装 Python 3.14（勾选 Add to PATH）。")
    r = subprocess.run([py, "-3.14", "-c", "print('ok')"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("py -3.14 不可用。请安装 Python 3.14。")
    return [py, "-3.14"]


def git_info():
    """返回 (describe, commit)；非 git 环境返回占位符，不打断构建。"""
    def one(args):
        try:
            r = subprocess.run(["git"] + args, cwd=str(HERE),
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace")
            return r.stdout.strip() if r.returncode == 0 else ""
        except Exception:
            return ""
    return (one(["describe", "--tags", "--always", "--dirty"]) or "unknown",
            one(["rev-parse", "HEAD"]) or "unknown")


def check():
    """只检查前置条件，返回通过与否。"""
    ok = True
    try:
        cmd = py314()
        r = subprocess.run(cmd + ["-c", "import sys; print(sys.version.split()[0])"],
                           capture_output=True, text=True)
        print("[OK] Python %s（py -3.14）" % r.stdout.strip())
    except RuntimeError as e:
        print("[缺失]", e)
        ok = False
    gpp = shutil.which("g++")
    print(("[OK] g++ 可用" if gpp else "[缺失] g++ 不在 PATH，无法编译 C++ 引擎"))
    ok = ok and bool(gpp)
    print(("[OK] 依赖锁文件存在" if LOCK.is_file() else "[缺失] " + str(LOCK)))
    ok = ok and LOCK.is_file()
    print(("[OK] C++ 源码存在" if ENGINE_SRC.is_file() else "[缺失] " + str(ENGINE_SRC)))
    ok = ok and ENGINE_SRC.is_file()
    return ok


def build():
    t0 = time.time()
    describe, commit = git_info()
    print("Viewsprouter 可复现构建  %s" % describe)
    print("=" * 60)

    if not check():
        raise RuntimeError("前置条件未满足，构建中止。")

    # 1. 构建环境：隔离 venv + 精确版本依赖
    print("\n[1/6] 准备构建环境")
    if not VENV_PY.is_file():
        print("  创建隔离环境：_exe_build/.venv")
        run(py314() + ["-m", "venv", str(VENV)], label="创建 venv")
    run([VENV_PY, "-m", "pip", "install", "--disable-pip-version-check",
         "-r", str(LOCK), "pyinstaller"], label="安装锁定依赖 + PyInstaller")

    # 2. C++ 引擎：缺失或源码更新时静态编译
    print("\n[2/6] 检查 C++ 引擎")
    stale = (not ENGINE.is_file()) or (ENGINE.stat().st_mtime < ENGINE_SRC.stat().st_mtime)
    if stale:
        run(["g++", "-O2", "-std=c++17", "-static", "-static-libgcc",
             "-static-libstdc++", "main.cpp", "-o", "engine.exe"],
            cwd=ENGINE_SRC.parent, label="静态编译 engine.exe")
    else:
        print("  已存在且比源码新，跳过编译")

    # 3. 演示样例：缺失时生成
    print("\n[3/6] 检查演示样例")
    if not SAMPLE.is_file():
        run([VENV_PY, str(SAMPLE_GEN)], cwd=MB, label="生成样例 CSV")
    else:
        print("  样例 CSV 已存在，跳过生成")

    # 4. 打包：复用现成的 build_exe.py，断开「同步到副本根目录」的本机耦合
    print("\n[4/6] 打包目录版 exe（约 1~3 分钟）")
    env = {**os.environ, "VP_BUILD_CLEAN": "1"}
    run([VENV_PY, str(EXE_BUILD / "build_exe.py")], cwd=HERE, env=env,
        label="build_exe.py")

    # 5. 校验产物
    print("\n[5/6] 校验产物")
    if not TARGET.is_file():
        raise RuntimeError("产物不存在：" + str(TARGET))
    file_count = sum(len(fs) for _, _, fs in os.walk(TARGET.parent))
    size_mb = sum(os.path.getsize(os.path.join(b, f))
                  for b, _, fs in os.walk(TARGET.parent) for f in fs) / 1024 / 1024
    print("  产物：%s" % TARGET)
    print("  文件数 %d，体积 %.1f MB" % (file_count, size_mb))

    # 6. 写构建信息：让产物能反查 commit / 时间 / 依赖
    print("\n[6/6] 写 BUILD-INFO.txt")
    def ver(mod):
        try:
            r = subprocess.run([VENV_PY, "-c",
                                "import importlib.metadata as m; print(m.version('%s'))" % mod],
                               capture_output=True, text=True)
            return r.stdout.strip() or "?"
        except Exception:
            return "?"
    lines = [
        "Viewsprouter 构建信息（由 build.py 自动生成）",
        "=" * 50,
        "版本标签   : %s" % describe,
        "提交哈希   : %s" % commit,
        "构建时间   : %s" % time.strftime("%Y-%m-%d %H:%M:%S %z"),
        "Python     : 3.14 (py -3.14)",
        "PyInstaller: %s" % ver("pyinstaller"),
        "依赖版本   :",
    ]
    for dep in ("flask", "openai", "python-dotenv", "requests"):
        lines.append("  %-16s %s" % (dep, ver(dep)))
    lines += [
        "产物       : _exe_build/out/Viewsprouter/",
        "安全校验   : build_exe.py 已检查（无 .env / key.env / 个人缓存）",
        "复现命令   : py -3.14 build.py",
        "",
    ]
    BUILD_INFO.write_text("\n".join(lines), encoding="utf-8")
    print("  已写入 %s" % BUILD_INFO)

    print("\n" + "=" * 60)
    print("构建完成，用时 %.0f 秒。" % (time.time() - t0))
    print("分发时把整个 _exe_build/out/Viewsprouter/ 文件夹发给对方。")


if __name__ == "__main__":
    try:
        if "--check" in sys.argv[1:]:
            sys.exit(0 if check() else 1)
        build()
    except RuntimeError as e:
        print("\n[失败] %s" % e, file=sys.stderr)
        sys.exit(1)
