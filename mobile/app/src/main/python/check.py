"""质量总入口：一条命令跑完「语法编译 -> 密钥扫描 -> 全量测试」。

用法：
    py -3.14 check.py            # 完整质量检查
    py -3.14 check.py --quick    # 只做语法 + 密钥，跳过耗时的全量测试

设计原则：
- 不重复造轮子：全量测试直接调 tests/test_all.py（它会自动发现所有用例）。
- 每一关独立记账，最后一起汇总，某关失败不阻断后面关卡的执行。
- 退出码 0 = 全绿，非 0 = 有失败关卡（方便 CI / bat 判断）。
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
os.chdir(HERE)

PY = sys.executable
QUICK = "--quick" in sys.argv
ENV = {**os.environ, "MOCK_MODE": "true", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}

results = []


def banner(title):
    print("\n" + "=" * 60)
    print("  " + title)
    print("=" * 60)


# ---------------------------------------------------------------------------
# 关卡 1：全量语法编译
# ---------------------------------------------------------------------------
def stage_compile():
    banner("[1/3] 语法编译检查")
    rc = subprocess.run(
        [PY, "-m", "compileall", "-q", ".", "-x", r"__pycache__|\.venv|/out/|/work/"],
        cwd=HERE, env=ENV,
    ).returncode
    ok = rc == 0
    print(("[√] 语法编译通过" if ok else "[X] 语法编译失败"))
    results.append(("语法编译", ok))
    return ok


# ---------------------------------------------------------------------------
# 关卡 2：硬编码密钥扫描
# ---------------------------------------------------------------------------
# 只扫源码和文本配置，跳过依赖/构建产物/样例数据/模板文件。
SCAN_EXT = {".py", ".js", ".json", ".bat", ".html", ".ts"}
SKIP_DIRS = {".venv", "__pycache__", "out", "work", "node_modules", ".git"}
SKIP_FILES = {"key.env.example", "requirements.txt", "requirements.lock.txt"}

# 真实密钥的特征：sk- 后跟 16 位以上字母数字；或赋值号后紧跟长串且不像占位符。
PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"(?:api[_-]?key|secret|token)\s*[:=]\s*[\"'][A-Za-z0-9_\-]{20,}[\"']", re.I),
]
PLACEHOLDER = re.compile(r"(your|xxx|placeholder|example|test|dummy|fake|changeme|填入|替换)", re.I)


def stage_secret_scan():
    banner("[2/3] 硬编码密钥扫描")
    hits = []
    scanned = 0
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if fn in SKIP_FILES or os.path.splitext(fn)[1].lower() not in SCAN_EXT:
                continue
            full = os.path.join(dirpath, fn)
            try:
                with open(full, "r", encoding="utf-8", errors="ignore") as f:
                    for lineno, line in enumerate(f, 1):
                        scanned += 1
                        for pat in PATTERNS:
                            m = pat.search(line)
                            if m and not PLACEHOLDER.search(line):
                                rel = os.path.relpath(full, ROOT)
                                hits.append(f"{rel}:{lineno}: {line.strip()[:100]}")
                                break
            except OSError:
                pass
    if hits:
        print(f"[X] 发现 {len(hits)} 处疑似硬编码密钥：")
        for h in hits[:20]:
            print("    " + h)
    else:
        print(f"[√] 未发现硬编码密钥（扫描 {scanned} 行源码）")
    ok = not hits
    results.append(("密钥扫描", ok))
    return ok


# ---------------------------------------------------------------------------
# 关卡 3：全量测试
# ---------------------------------------------------------------------------
def stage_tests():
    if QUICK:
        print("\n[--quick] 跳过全量测试")
        return True
    banner("[3/3] 全量测试（tests/test_all.py 自动发现）")
    rc = subprocess.run([PY, os.path.join("tests", "test_all.py")], cwd=HERE, env=ENV).returncode
    ok = rc == 0
    print(("[√] 全量测试通过" if ok else f"[X] 全量测试失败（退出码 {rc}）"))
    results.append(("全量测试", ok))
    return ok


def main():
    print("Viewsprouter 质量检查" + ("（快速模式）" if QUICK else "（完整）"))
    stage_compile()
    stage_secret_scan()
    stage_tests()

    banner("汇总")
    for name, ok in results:
        print(f"  {'[√]' if ok else '[X]'} {name}")
    all_ok = all(ok for _, ok in results)
    print("\n" + ("  全部通过 ✓" if all_ok else "  存在失败项 ✗"))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
