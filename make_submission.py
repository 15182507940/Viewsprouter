#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成作业提交压缩包（严格按桌面《作业收集通知》的打包规则）。

用法：
    py -3.14 make_submission.py --group 03 --name 图书管理系统
    py -3.14 make_submission.py --group 03 --name 图书管理系统 --dry-run

规则（来自作业收集通知）：
    - 压缩包命名：组号_项目名.zip（例：03_图书管理系统.zip）
    - 邮件主题与压缩包同名
    - 包内只放代码 + 文档，排除：
        * .git / venv / .venv / env / __pycache__ / .idea / .vscode
        * 数据集（samples/*.csv、workspace/*.json）
        * 模型权重（*.pth / *.pt / *.onnx / *.safetensors）
        * 构建产物（_exe_build/out*、work、dist、.venv）
    - 保留：源码 + 运行说明 + 依赖清单 + 技术报告 + C++ 源码与引擎

默认把 cpp-engine/engine.exe 一并打包：README 要求"一键跑起来"，
没装 g++ 的评委无法现场编译，带上 518KB 的引擎可执行文件才能保证演示能跑。
如严格遵守"只提交源码"，加 --no-engine 排除它（但需在说明里写清编译步骤）。
"""

import argparse
import os
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# 这些路径/模式一律不进包（作业通知明令排除 + 构建产物）
EXCLUDE_PARTS = {
    ".git", ".venv", "venv", "env", "__pycache__", ".idea", ".vscode",
    "out", "work", "dist", "logs",
}
EXCLUDE_PREFIXES = (
    "_exe_build/out", "_exe_build/work", "_exe_build/dist", "_exe_build/.venv",
    "minibuddy/workspace/",   # 运行时数据/缓存/种子库，属"数据集"
)
# 作业收集材料不是项目文件：即使将来被误加入 git，也不进提交包
EXCLUDE_NAMES = {
    "docs/大作业任务书-MiniWorkBuddy.md",
    "大作业任务书-MiniWorkBuddy.md",
    "作业要求.png",
}
# 这些本地材料不进 GitHub，但必须进提交包
LOCAL_EXTRA_FILES = ("docs/技术报告.md",)
# samples/ 只排除 CSV 数据文件，保留 gen_samples.py（它是源码，评委可用它重建演示数据）
EXCLUDE_DATA_SUFFIXES = (".csv",)
EXCLUDE_SUFFIXES = (
    ".pyc", ".pyo", ".log", ".tmp", ".bak",
    ".pth", ".pt", ".onnx", ".safetensors",   # 模型权重
)


def tracked_files():
    """用 git 跟踪清单作为白名单，天然排除 .git 和所有被忽略文件。"""
    r = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    )
    return [p.decode("utf-8") for p in r.stdout.split(b"\0") if p]


def should_exclude(rel: str, no_engine: bool) -> bool:
    parts = Path(rel).parts
    if rel in EXCLUDE_NAMES or rel.startswith("作业收集通知"):
        return True
    if any(p in EXCLUDE_PARTS for p in parts):
        return True
    if rel.startswith(EXCLUDE_PREFIXES):
        return True
    if rel.endswith(EXCLUDE_SUFFIXES):
        return True
    if rel.startswith("samples/") and rel.endswith(EXCLUDE_DATA_SUFFIXES):
        return True
    if no_engine and rel == "cpp-engine/engine.exe":
        return True
    return False


def main():
    ap = argparse.ArgumentParser(description="生成作业提交压缩包")
    ap.add_argument("--group", required=True, help="组号，如 03")
    ap.add_argument("--name", required=True, help="项目名，与组队信息表一致")
    ap.add_argument("--no-engine", action="store_true", help="排除 engine.exe（严格只交源码）")
    ap.add_argument("--dry-run", action="store_true", help="只列清单，不生成 zip")
    args = ap.parse_args()

    # 校验命名：组号/项目名不能含路径分隔符
    for label, value in (("组号", args.group), ("项目名", args.name)):
        if "/" in value or "\\" in value or not value.strip():
            print(f"[X] {label} 不合法：{value!r}")
            return 1

    included, excluded = [], []
    for rel in tracked_files():
        (excluded if should_exclude(rel, args.no_engine) else included).append(rel)

    # 本地交付材料：不进 git，但按作业要求进提交包
    added_local = []
    for rel in LOCAL_EXTRA_FILES:
        if rel not in included and (ROOT / rel).is_file():
            included.append(rel)
            added_local.append(rel)
    if added_local:
        print("额外纳入本地材料:", ", ".join(added_local))

    # 必交项检查（任务书第八条）
    required = ["README-运行说明.md", "requirements", "main.cpp", "loop.py", "docs/技术报告.md"]
    missing = [k for k in required if not any(k in f for f in included)]
    if missing:
        print(f"[!] 警告：以下任务书要求的文件可能缺失：{missing}")

    print(f"包内文件 {len(included)} 个，排除 {len(excluded)} 个")
    print("--- 排除清单（抽样）---")
    for f in excluded[:15]:
        print("  -", f)
    if len(excluded) > 15:
        print(f"  ... 另 {len(excluded) - 15} 个")

    if args.dry_run:
        print("--- dry-run，未生成文件 ---")
        return 0

    out = ROOT / f"{args.group}_{args.name}.zip"
    if out.exists():
        print(f"[X] 目标已存在，拒绝覆盖：{out.name}")
        return 1
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for rel in included:
            z.write(ROOT / rel, rel)
    size = out.stat().st_size
    print(f"[√] 已生成 {out.name}（{size / 1024 / 1024:.2f} MB，{len(included)} 文件）")
    print(f"    邮件主题请写：{args.group}_{args.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
