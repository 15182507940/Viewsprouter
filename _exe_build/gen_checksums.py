# -*- coding: utf-8 -*-
"""分发包 SHA256 校验和：生成与验证。

用法（在仓库根目录执行）：
    py -3.14 _exe_build/gen_checksums.py            # 生成/更新产物目录里的 SHA256SUMS.txt
    py -3.14 _exe_build/gen_checksums.py verify     # 验证产物是否被改动

可指定其它产物目录：
    py -3.14 _exe_build/gen_checksums.py --dir path/to/Viewsprouter verify

设计要点：
  - 只包含产物目录内的文件，不含目录项，不含校验和文件自身；
  - 路径统一用 / 分隔，避免 Windows / POSIX 差异；
  - 按路径排序，输出稳定可复现；
  - 只用 Python 标准库，不依赖安装任何第三方包。
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_DIR = HERE / "out" / "Viewsprouter"
SUMS_NAME = "SHA256SUMS.txt"
CHUNK = 1024 * 1024


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            block = f.read(CHUNK)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def collect(root: Path) -> dict[str, str]:
    """返回 {相对路径(/分隔): sha256}，排除校验和文件自身。"""
    result: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.name == SUMS_NAME:
            continue
        rel = p.relative_to(root).as_posix()
        result[rel] = sha256_of(p)
    return result


def render(sums: dict[str, str]) -> str:
    lines = ["# Viewsprouter 分发包 SHA256 校验和",
             "# 由 _exe_build/gen_checksums.py 生成；用 `py -3.14 _exe_build/gen_checksums.py verify` 验证",
             "#"]
    for rel in sorted(sums):
        lines.append(f"{sums[rel]}  {rel}")
    return "\n".join(lines) + "\n"


def parse(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "  " not in line:
            continue
        digest, rel = line.split("  ", 1)
        if len(digest) == 64:
            result[rel.strip()] = digest.lower()
    return result


def generate(root: Path) -> int:
    if not root.is_dir():
        print(f"[X] 产物目录不存在：{root}")
        return 2
    sums = collect(root)
    out = root / SUMS_NAME
    out.write_text(render(sums), encoding="utf-8")
    total = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    print(f"[√] 已生成 {out}")
    print(f"    文件数 {len(sums)}，总大小 {total / 1024 / 1024:.1f} MB")
    return 0


def verify(root: Path) -> int:
    out = root / SUMS_NAME
    if not out.is_file():
        print(f"[X] 找不到 {out}；先运行 gen_checksums.py 生成")
        return 2
    expected = parse(out.read_text(encoding="utf-8"))
    if not expected:
        print(f"[X] {out} 里没有可解析的校验和条目")
        return 2
    actual = collect(root)

    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    changed = sorted(k for k in set(expected) & set(actual) if expected[k] != actual[k])

    for k in missing:
        print(f"[X] 缺失：{k}")
    for k in changed:
        print(f"[X] 改动：{k}")
    for k in extra:
        print(f"[!] 新增（不在清单内）：{k}")

    if missing or changed or extra:
        print(f"[X] 校验失败：缺失 {len(missing)} / 改动 {len(changed)} / 新增 {len(extra)}")
        return 1
    print(f"[√] 校验通过：{len(expected)} 个文件全部一致")
    return 0


def main(argv: list[str]) -> int:
    args = list(argv)
    root = DEFAULT_DIR
    if "--dir" in args:
        i = args.index("--dir")
        if i + 1 >= len(args):
            print("[X] --dir 缺少路径参数")
            return 2
        root = Path(args[i + 1]).resolve()
        del args[i:i + 2]
    mode = "verify" if "verify" in args else "gen"
    return verify(root) if mode == "verify" else generate(root)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
