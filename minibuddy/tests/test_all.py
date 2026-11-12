"""MiniWorkBuddy 全量测试入口：依次跑 主循环 → 工具链 → 后端路由 → 时间范围筛选。"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import os, sys, subprocess

os.chdir(os.path.dirname(os.path.abspath(__file__)))
os.environ["MOCK_MODE"] = "true"

tests = [
    ("test_loop_mock.py", "主循环三红线验证"),
    ("test_tools.py", "工具链全链路验证"),
    ("test_backend.py", "后端路由 + SSE 双样例验证"),
    ("test_chat.py", "对话端点 /api/chat 验证"),
    ("test_range_filter.py", "时间范围筛选（浏览/点赞/收藏）"),
    ("test_span.py", "时间跨度口径（1 天不能显示成 2 天）"),
]

all_ok = True
for script, label in tests:
    print(f"\n{'='*50}")
    print(f"  {label}")
    print(f"{'='*50}")
    r = subprocess.run([sys.executable, script], capture_output=True, text=True, encoding="utf-8", env={**os.environ, "MOCK_MODE": "true"})
    print(r.stdout)
    if r.returncode != 0:
        print(r.stderr)
        print(f"[X] {label} 失败")
        all_ok = False
    else:
        print(f"[√] {label} 通过")

print(f"\n{'='*50}")
if all_ok:
    print("  全量测试通过 ✓")
else:
    print("  存在失败项 ✗")
print(f"{'='*50}")
sys.exit(0 if all_ok else 1)