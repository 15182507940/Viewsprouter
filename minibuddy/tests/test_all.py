"""Viewsprouter 全量测试入口：自动扫描目录下所有 test_*.py / test_*.js。

以前这里硬编码 6 个脚本，后来新增的应用层测试从来没被跑到过——
入口绿着，不代表代码是好的。现在新增测试文件只要符合命名就会自动纳入。
"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import glob, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
ENV = {**os.environ, "MOCK_MODE": "true", "PYTHONIOENCODING": "utf-8"}

# 自动发现：新增测试文件不需要再改这里（test_all 自己不能跑自己）
py_tests = sorted(os.path.basename(p) for p in glob.glob(os.path.join(HERE, "test_*.py"))
                  if os.path.basename(p) != "test_all.py")
js_tests = sorted(os.path.basename(p) for p in glob.glob(os.path.join(HERE, "test_*.js")))

tests = [(sys.executable, name) for name in py_tests]
if shutil.which("node"):
    tests += [("node", name) for name in js_tests]
elif js_tests:
    print(f"[!] 没找到 node，跳过 {len(js_tests)} 个 JS 测试：{', '.join(js_tests)}")

print(f"共发现 {len(tests)} 个测试（Python {len(py_tests)} · JS {len(js_tests) if shutil.which('node') else 0}）")

all_ok = True
for exe, script in tests:
    print(f"\n{'='*50}")
    print(f"  {script}")
    print(f"{'='*50}")
    # 输出写临时文件而不是 PIPE：有些测试会起子线程/子进程，
    # 用 PIPE 时父进程会卡在等管道关闭上（明明子进程早跑完了）。
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as buf:
        try:
            rc = subprocess.run([exe, script], stdout=buf, stderr=subprocess.STDOUT,
                                text=True, env=ENV, timeout=300).returncode
        except subprocess.TimeoutExpired:
            print(f"[X] {script} 超时（300 秒）")
            all_ok = False
            continue
        buf.seek(0)
        out = buf.read()
    if out:
        print(out.rstrip())
    if rc != 0:
        print(f"[X] {script} 失败（退出码 {rc}）")
        all_ok = False
    else:
        print(f"[√] {script} 通过")

print(f"\n{'='*50}")
if all_ok:
    print(f"  全量测试通过 ✓（{len(tests)} 个）")
else:
    print("  存在失败项 ✗")
print(f"{'='*50}")
sys.exit(0 if all_ok else 1)