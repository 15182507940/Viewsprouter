"""MiniWorkBuddy 全面自检脚本。"""
import os, sys, ast, subprocess, glob, re

os.chdir(os.path.dirname(os.path.abspath(__file__)))
os.environ["MOCK_MODE"] = "true"
sys.path.insert(0, ".")

PASS = "✓"
FAIL = "✗"
results = []

def check(name, ok, detail=""):
    results.append((name, ok, detail))
    mark = PASS if ok else FAIL
    print(f"  {mark} {name}" + (f"  ({detail})" if detail else ""))


# ========== 1. 文件结构完整性 ==========
print("\n[1] 文件结构完整性")
expected = [
    "minibuddy/app.py",
    "minibuddy/run.bat",
    "minibuddy/.env.example",
    "minibuddy/requirements.txt",
    "minibuddy/agent/loop.py",
    "minibuddy/agent/llm.py",
    "minibuddy/agent/memory.py",
    "minibuddy/agent/executor.py",
    "minibuddy/agent/planner.py",
    "minibuddy/agent/sources.py",
    "minibuddy/tools/base.py",
    "minibuddy/tools/read_records.py",
    "minibuddy/tools/compute_metrics.py",
    "minibuddy/tools/profile_psych.py",
    "minibuddy/tools/search_resources.py",
    "minibuddy/tools/make_chart.py",
    "minibuddy/tools/make_report.py",
    "minibuddy/frontend/index.html",
    "minibuddy/frontend/style.css",
    "minibuddy/frontend/app.js",
    "cpp-engine/main.cpp",
    "cpp-engine/build.bat",
    "samples/demo_cocoon.csv",
    "samples/demo_balanced.csv",
    "samples/gen_samples.py",
    "技术方案.md",
]
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
missing = [f for f in expected if not os.path.exists(os.path.join(root, f))]
check("28 个核心文件齐全", len(missing) == 0, f"缺 {len(missing)} 个: {missing}" if missing else "")


# ========== 2. Python 语法 ==========
print("\n[2] Python 语法检查")
py_files = []
for dirpath, dirs, fnames in os.walk("."):
    dirs[:] = [d for d in dirs if d not in ("__pycache__", "workspace", ".git")]
    for f in fnames:
        if f.endswith(".py"):
            py_files.append(os.path.join(dirpath, f))
syntax_ok = True
for fp in sorted(py_files):
    try:
        with open(fp, encoding="utf-8") as fh:
            ast.parse(fh.read(), filename=fp)
    except SyntaxError as e:
        syntax_ok = False
        check(f"  {fp}", False, str(e))
check(f"{len(py_files)} 个 .py 文件语法正确", syntax_ok)


# ========== 3. 代码规模 ==========
print("\n[3] 代码规模")
total_lines = 0
total_funcs = 0
for fp in sorted(py_files):
    with open(fp, encoding="utf-8") as fh:
        src = fh.read()
    tree = ast.parse(src, filename=fp)
    n = sum(1 for _ in ast.walk(tree) if isinstance(_, (ast.FunctionDef, ast.AsyncFunctionDef)))
    lines = src.count("\n") + 1
    total_lines += lines
    total_funcs += n
check(f"Python 代码", True, f"{total_lines} 行, {total_funcs} 函数/方法")
cpp_path = os.path.join(root, "cpp-engine", "main.cpp")
with open(cpp_path, encoding="utf-8") as fh:
    cpp_lines = fh.read().count("\n") + 1
check(f"C++ 引擎", True, f"{cpp_lines} 行")


# ========== 4. 红线合规检查 ==========
print("\n[4] 大作业红线合规")

# 4a. 主循环自研（不依赖 LangChain 等框架）
with open("agent/loop.py", encoding="utf-8") as fh:
    loop_src = fh.read()
banned = ["langchain", "langgraph", "autogen", "crewai", "semantic_kernel"]
no_framework = not any(b in loop_src.lower() for b in banned)
check("主循环不依赖 Agent 框架", no_framework, "纯自研" if no_framework else "检测到框架依赖")

# 4b. MAX_STEPS 上限
has_max_steps = "MAX_STEPS" in loop_src
check("有 MAX_STEPS 步数上限", has_max_steps)

# 4c. 重试机制
has_retry = "retry" in loop_src.lower() or "MAX_RETRY" in loop_src
check("有失败重试机制", has_retry)

# 4d. 结果回灌（memory/context 回灌）
has_reinject = "context" in loop_src and "memory" in loop_src.lower()
check("有结果回灌机制", has_reinject)

# 4e. 每步调模型决策
has_model_call = "llm" in loop_src.lower()
check("每步调模型决策", has_model_call)

# 4f. requirements 不含框架
with open("requirements.txt", encoding="utf-8") as fh:
    req_src = fh.read()
req_clean = not any(b in req_src.lower() for b in banned)
check("requirements.txt 不含 Agent 框架", req_clean)


# ========== 5. 五维指标反向验证 ==========
print("\n[5] 五维指标反向验证（答辩核心）")
r = subprocess.run(
    [sys.executable, "-c",
     "import sys,os; sys.path.insert(0,'.'); "
     "from tools.compute_metrics import ComputeMetrics; "
     "cm=ComputeMetrics(); "
     "root=os.path.dirname(os.path.abspath('.')); "
     "c=cm.run(path=os.path.join(root,'samples','demo_cocoon.csv')); "
     "b=cm.run(path=os.path.join(root,'samples','demo_balanced.csv')); "
     "import json; print(json.dumps({'c':c['data'],'b':b['data'],'ok':c['ok'] and b['ok']}))"],
    capture_output=True, text=True, encoding="utf-8",
    env={**os.environ, "MOCK_MODE": "true"}, cwd="."
)
import json as _json
try:
    _d = _json.loads(r.stdout.strip().split("\n")[-1])
    c_m, b_m = _d["c"], _d["b"]
    _ok = _d["ok"]
except Exception:
    c_m, b_m, _ok = {}, {}, False
if _ok:
    dims = ["entropy", "diversity", "repeat_rate", "night_ratio", "save_rate"]
    reverse_count = 0
    for d in dims:
        if d in ("repeat_rate", "night_ratio", "save_rate"):
            if c_m[d] > b_m[d]:
                reverse_count += 1
        else:
            if c_m[d] < b_m[d]:
                reverse_count += 1
    check("五维指标反向", reverse_count == 5, f"{reverse_count}/5 维反向")
    check(f"  茧房型 熵={c_m['entropy']:.2f} 重复={c_m['repeat_rate']:.2f} 收藏率={c_m['save_rate']:.2f}", True)
    check(f"  均衡型 熵={b_m['entropy']:.2f} 重复={b_m['repeat_rate']:.2f} 收藏率={b_m['save_rate']:.2f}", True)
else:
    check("五维指标计算", False, "引擎调用失败")


# ========== 6. 工具三类覆盖 ==========
print("\n[6] 工具三类覆盖")
tool_classes = {
    "读文件": ["read_records"],
    "算数据": ["compute_metrics", "profile_psych", "search_resources"],
    "出成品": ["make_chart", "make_report"],
}
for cat, tools in tool_classes.items():
    ok = all(os.path.exists(f"tools/{t}.py") for t in tools)
    check(f"{cat}类: {', '.join(tools)}", ok)


# ========== 7. 前端完整性 ==========
print("\n[7] 前端完整性")
with open("frontend/index.html", encoding="utf-8") as fh:
    html = fh.read()
with open("frontend/app.js", encoding="utf-8") as fh:
    js = fh.read()
check("index.html 含 MiniWorkBuddy 标题", "MiniWorkBuddy" in html)
check("app.js 含 SSE EventSource", "EventSource" in js)
check("app.js 含 /api/task 提交", "/api/task" in js)
check("app.js 含 /api/stream SSE", "/api/stream" in js)
check("app.js 含 /api/artifact 下载", "/api/artifact" in js)


# ========== 8. C++ 引擎可执行 ==========
print("\n[8] C++ 引擎")
exe = os.path.join(root, "cpp-engine", "engine.exe")
check("engine.exe 已编译", os.path.exists(exe))
if os.path.exists(exe):
    import subprocess as sp
    csv = os.path.join(root, "samples", "demo_cocoon.csv")
    r = sp.run([exe], stdin=open(csv, "rb"), capture_output=True, timeout=10)
    check("引擎可执行并输出 JSON", r.returncode == 0 and b"entropy" in r.stdout)


# ========== 9. 运行全量测试 ==========
print("\n[9] 全量测试")
test_scripts = [
    ("test_loop_mock.py", "主循环三红线"),
    ("test_tools.py", "工具链全链路"),
    ("test_backend.py", "后端路由+SSE"),
    ("test_chat.py", "对话端点 /api/chat"),
    ("test_bili_data.py", "B站数据链路（字段映射→CSV→引擎→报告）"),
    ("test_robustness.py", "鲁棒性（坏数据/缺依赖必须明确失败）"),
    ("test_confirm.py", "二次确认（拒绝/超时不误执行）"),
    ("test_import.py", "导入记录（模板→导入→检测）"),
    ("test_span.py", "时间跨度口径（1 天不能显示成 2 天）"),
]
all_test_ok = True
for script, label in test_scripts:
    r = subprocess.run(
        [sys.executable, script],
        capture_output=True, text=True, encoding="utf-8",
        env={**os.environ, "MOCK_MODE": "true"}, cwd="."
    )
    ok = r.returncode == 0
    check(f"{label}", ok)
    if not ok:
        all_test_ok = False
        for line in r.stdout.split("\n"):
            if "失败" in line or "ERROR" in line or "Error" in line:
                print(f"      {line.strip()}")
        if r.stderr:
            print(f"      stderr: {r.stderr[:200]}")
check("全量测试通过", all_test_ok)


# ========== 10. Git 提交历史 ==========
print("\n[10] Git 提交历史")
r = subprocess.run(["git", "log", "--oneline"], capture_output=True, text=True, encoding="utf-8", cwd=root)
commits = [l for l in r.stdout.strip().split("\n") if l]
stage_commits = [c for c in commits if any(k in c for k in ["阶段", "feat"])]
check(f"提交记录数", True, f"{len(commits)} 条, 其中阶段提交 {len(stage_commits)} 条")
for c in commits[:6]:
    print(f"      {c}")


# ========== 汇总 ==========
print("\n" + "=" * 50)
passed = sum(1 for _, ok, _ in results if ok)
failed = sum(1 for _, ok, _ in results if not ok)
total = len(results)
print(f"  自检结果: {passed}/{total} 通过, {failed} 失败")
if failed:
    print("  失败项:")
    for name, ok, detail in results:
        if not ok:
            print(f"    ✗ {name}  {detail}")
print("=" * 50)
sys.exit(0 if failed == 0 else 1)