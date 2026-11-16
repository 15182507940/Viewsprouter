# -*- coding: utf-8 -*-
"""
打包产物 → 副本根目录 同步 + MD5 校验。

被 build_exe.py / build_onefile.py 在打包成功的最后一步自动调用，
确保「重打包」和「用户双击的位置变成最新版」是同一个动作，不会漏同步。

也可单独运行做补同步/体检：
    .venv\\Scripts\\python.exe sync_root.py

设计原则（针对历史上漏同步、被文件占用静默失败的坑）：
- 每条复制独立 try，失败不影响其它项，但最后统一报错并返回非零；
- 用「先写临时文件再 os.replace」原子替换，避免写一半；
- 目标被占用（exe 正开着）会明确提示关窗口，绝不静默跳过；
- 逐文件 MD5 校验，源和目标不一致就算失败。
"""
import os
import sys
import shutil
import hashlib

HERE = os.path.dirname(os.path.abspath(__file__))          # _exe_build
PROJ = os.path.dirname(HERE)                               # 信息破茧（工程根）
ROOT = os.path.dirname(PROJ)                               # 副本根目录（用户双击 exe 处）

DIR_SRC = os.path.join(HERE, "out", "Viewsprouter")        # 目录版产物
ONE_SRC = os.path.join(HERE, "dist", "Viewsprouter-单文件版.exe")  # 单文件版产物

# 目录版要同步的顶层项（exe + 内嵌资源目录）——这两项是必需的
DIR_ITEMS = ["Viewsprouter.exe", "_internal"]
# 可选说明文件：源里有就同步，没有就跳过（不是每次打包都生成）
DIR_OPTIONAL = ["START-HERE.txt", "查看日志.bat"]


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sync_one(src, dst, errors, rel):
    """复制单个文件（原子替换）+ MD5 校验。失败写进 errors。"""
    if not os.path.isfile(src):
        errors.append("源缺失: " + rel)
        return False
    try:
        tmp = dst + ".syncing"
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)          # 目标被占用时这里会抛异常
    except PermissionError:
        errors.append("目标被占用，请先关闭正在运行的 Viewsprouter 窗口: " + rel)
        return False
    except Exception as e:
        errors.append("复制失败 %s: %s" % (rel, e))
        return False
    try:
        if md5(src) != md5(dst):
            errors.append("MD5 不一致: " + rel)
            return False
    except Exception as e:
        errors.append("校验失败 %s: %s" % (rel, e))
        return False
    return True


def _sync_tree(src_dir, dst_dir, errors, prefix):
    """同步整个目录：逐文件覆盖 + 逐文件 MD5 校验。不删除目标多余文件。"""
    if not os.path.isdir(src_dir):
        errors.append("源目录缺失: " + prefix)
        return 0
    ok = 0
    for base, _dirs, files in os.walk(src_dir):
        for f in files:
            s = os.path.join(base, f)
            rel = os.path.relpath(s, src_dir)
            d = os.path.join(dst_dir, rel)
            try:
                os.makedirs(os.path.dirname(d), exist_ok=True)
            except Exception:
                pass
            if _sync_one(s, d, errors, prefix + "/" + rel.replace("\\", "/")):
                ok += 1
    return ok


def sync_all(verbose=True):
    """把两版产物同步到副本根目录。返回 0=全部成功，1=有失败。"""
    errors = []
    count = 0

    if verbose:
        print("[同步] 目标目录：", ROOT)

    # 目录版
    if os.path.isdir(DIR_SRC):
        for item in DIR_ITEMS:
            s = os.path.join(DIR_SRC, item)
            d = os.path.join(ROOT, item)
            if os.path.isdir(s):
                count += _sync_tree(s, d, errors, "目录版/" + item)
            else:
                if _sync_one(s, d, errors, "目录版/" + item):
                    count += 1
        # 可选说明文件：只在源存在时同步，缺失不算失败
        for item in DIR_OPTIONAL:
            s = os.path.join(DIR_SRC, item)
            if os.path.isfile(s):
                if _sync_one(s, os.path.join(ROOT, item), errors, "目录版/" + item):
                    count += 1
    else:
        errors.append("目录版产物不存在: " + DIR_SRC)

    # 单文件版
    if os.path.isfile(ONE_SRC):
        if _sync_one(ONE_SRC, os.path.join(ROOT, "Viewsprouter-单文件版.exe"),
                     errors, "单文件版/Viewsprouter-单文件版.exe"):
            count += 1
    else:
        errors.append("单文件版产物不存在: " + ONE_SRC)

    if errors:
        if verbose:
            print("[同步] ✗ 失败 %d 项：" % len(errors))
            for e in errors[:20]:
                print("        -", e)
            if any("被占用" in e for e in errors):
                print("[同步] 请先关闭所有正在运行的 Viewsprouter 窗口，再重跑本脚本。")
        return 1
    if verbose:
        print("[同步] ✓ 两版已同步到根目录并逐文件 MD5 校验通过（%d 个文件）" % count)
        print("[同步]   现在双击根目录的 Viewsprouter.exe 或 Viewsprouter-单文件版.exe 即为最新版。")
    return 0


if __name__ == "__main__":
    sys.exit(sync_all(verbose=True))
