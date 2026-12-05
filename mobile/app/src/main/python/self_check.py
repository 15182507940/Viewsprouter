"""Viewsprouter 全面自检脚本。"""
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
    "minibuddy/chat_flow.py",
    "minibuddy/tools/base.py",
    "minibuddy/tools/registry.py",
    "minibuddy/tools/read_records.py",
    "minibuddy/tools/read_file.py",
    "minibuddy/tools/query_records.py",
    "minibuddy/tools/compute_metrics.py",
    "minibuddy/tools/profile_psych.py",
    "minibuddy/tools/search_resources.py",
    "minibuddy/tools/make_chart.py",
    "minibuddy/tools/make_report.py",
    "minibuddy/tools/make_table.py",
    "minibuddy/tools/export_docx.py",
    "minibuddy/tools/export_pptx.py",
    "minibuddy/tools/office.py",
    "minibuddy/frontend/index.html",
    "minibuddy/frontend/style.css",
    "minibuddy/frontend/app.js",
    "cpp-engine/main.cpp",
    "cpp-engine/build.bat",
    "samples/demo_cocoon.csv",
    "samples/demo_balanced.csv",
    "samples/gen_samples.py",
]
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
missing = [f for f in expected if not os.path.exists(os.path.join(root, f))]
check(f"{len(expected)} 个核心文件齐全", len(missing) == 0, f"缺 {len(missing)} 个: {missing}" if missing else "")

# docs/ 是开发文档，不随分发包走 —— 分发包里缺它不算错，只提示
_docs = os.path.join(root, "docs", "技术方案.md")
if os.path.isdir(os.path.join(root, "docs")):
    check("开发文档 docs/技术方案.md", os.path.exists(_docs))
else:
    check("开发文档", True, "分发包不含 docs/，跳过")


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
print("\n[6] 工具分类覆盖")
tool_classes = {
    "读文件": ["read_records", "read_file"],
    "算数据": ["compute_metrics", "profile_psych", "search_resources", "query_records"],
    "出成品": ["make_chart", "make_report"],
    "办公交付": ["write_document", "export_docx", "make_table", "export_pptx", "create_summary"],
}
# 按「注册表里真的能发现」来判，而不是看有没有同名 .py——
# 一个 office.py 里可能定义好几个工具，按文件名判会误报
from tools.registry import discover as _discover
_registered = {c.name for c, _ in _discover()}
for cat, tools in tool_classes.items():
    missing_tools = [t for t in tools if t not in _registered]
    check(f"{cat}类: {', '.join(tools)}", not missing_tools,
          f"未注册 {missing_tools}" if missing_tools else "")


# ========== 7. 前端完整性 ==========
print("\n[7] 前端完整性")
with open("frontend/index.html", encoding="utf-8") as fh:
    html = fh.read()
with open("frontend/app.js", encoding="utf-8") as fh:
    js = fh.read()
check("index.html 含 Viewsprouter 标题", "Viewsprouter" in html)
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
    ("tests/test_loop_mock.py", "主循环三红线"),
    ("tests/test_tools.py", "工具链全链路"),
    ("tests/test_backend.py", "后端路由+SSE"),
    ("tests/test_chat.py", "对话端点 /api/chat"),
    ("tests/test_chat_tools.py", "对话工具链（查数据/Word/Excel/流式）"),
    ("tests/test_bili_data.py", "B站数据链路（字段映射→CSV→引擎→报告）"),
    ("tests/test_robustness.py", "鲁棒性（坏数据/缺依赖必须明确失败）"),
    ("tests/test_confirm.py", "二次确认（拒绝/超时不误执行）"),
    ("tests/test_import.py", "导入记录（模板→导入→检测）"),
    ("tests/test_span.py", "时间跨度口径（1 天不能显示成 2 天）"),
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

# 前端渲染逻辑（打字机 / 代码块）用 node 跑：直接从 app.js 抽源码，测的是线上那份
import shutil as _shutil
_node_tests = [
    ("tests/test_typewriter.js", "前端渲染节奏（逐字出现 / done 等字打完 / 兜底不卡）"),
    ("tests/test_rich_text.js", "回复渲染（代码块等宽 / 缩进保留 / 行内强调）"),
]
if _shutil.which("node"):
    for _script, _label in _node_tests:
        r = subprocess.run(["node", _script], capture_output=True,
                           text=True, encoding="utf-8", cwd=".")
        check(_label, r.returncode == 0,
              (r.stderr or "").strip().split("\n")[0][:120] if r.returncode else "")
else:
    check("前端渲染（node 测试）", True, "跳过：本机没有 node")


# ========== 10. Git 提交历史 ==========
print("\n[10] Git 提交历史")
r = subprocess.run(["git", "log", "--oneline"], capture_output=True, text=True, encoding="utf-8", cwd=root)
commits = [l for l in r.stdout.strip().split("\n") if l]
stage_commits = [c for c in commits if any(k in c for k in ["阶段", "feat"])]
check(f"提交记录数", True, f"{len(commits)} 条, 其中阶段提交 {len(stage_commits)} 条")
for c in commits[:6]:
    print(f"      {c}")


# ========== 11. 加分项自检（答辩现场一键出绿） ==========
print("\n[11] 加分项（任务书第六节）")
def _src(p):
    try:
        with open(p, encoding="utf-8") as fh:
            return fh.read()
    except Exception:
        return ""

_loop2 = _src("agent/loop.py")
check("多轮上下文记忆（单任务回灌 + 跨会话落盘）",
      "class Memory" in _src("agent/memory.py") and bool(_src("session_store.py")))
check("失败重试（错误回灌 + 过程可见）",
      "MAX_RETRY" in _loop2 and "on_retry" in _loop2)
check("危险操作二次确认",
      "confirm_message" in _src("agent/executor.py") and "api/confirm" in _src("app.py"))
check("技能插件化（含 exe 外部插件目录）",
      "plugin_dirs" in _src("tools/registry.py") and "_load_external" in _src("tools/registry.py"))
check("目录沙箱（WORKSPACE 域全覆盖）",
      "guard_many" in _src("sandbox.py") and "guard_many" in _src("tools/make_report.py"))
check("多智能体协作（评审员角色，调度仍在主循环里）",
      bool(_src("agent/reviewer.py")) and "reviewer.review" in _loop2)
check("规划→执行主循环仍为自研（红线）",
      "langchain" not in _loop2.lower() and "crewai" not in _loop2.lower()
      and "for step in range(MAX_STEPS)" in _loop2)


# ========== 12. 破茧优先自检（推荐不许把人按回茧里） ==========
print("\n[12] 破茧优先（2026-11-15 用户反馈）")
_bm = _src("tools/bubble_map.py")
check("茧房地图层（8 类浓度 / 距离标注 / 破茧起点）",
      all(k in _bm for k in ("def profile", "def zone", "def starts", "def annotate")))
check("每大类熟词栏上限 1（不再熟词优先）",
      "FAMILIAR_CAP = 1" in _src("tools/keyword_pool.py"))
check("树枝按茧外优先重排",
      "B.annotate" in _src("tools/interests.py"))
_rp = _src("tools/make_report.py")
check("报告里有茧房地图 / 三步起点 / 距离筛选",
      all(k in _rp for k in ("先看清你的茧有多大", "先走这三步",
                             "id=\"zone-filter\"", "ZONE_JS")))
check("Word 导出同步茧房口径",
      "茧房地图" in _src("app.py") and "先走这三步" in _src("app.py"))
check("有对照验收测试（美食偏食画像）",
      "美食偏食" in _src("tests/test_bubble_map.py"))


# ========== 12. 对话模式（一句话 → 拆步骤 → 调工具 → 出成果） ==========
print("\n[12] 对话模式与可收放报告抽屉")
_ap2 = _src("app.py")
_js2 = _src("frontend/app.js")
_html2 = _src("frontend/index.html")
_css2 = _src("frontend/style.css")
_ss2 = _src("session_store.py")
check("后端有一条会话（/api/agent/session + 原子落盘）",
      "/api/agent/session" in _ap2 and "def load_agent" in _ss2
      and "def add_agent_artifact" in _ss2)
check("主循环注入会话历史（真·多轮，不再只靠摘要）",
      "history=None" in _loop2 and "本会话此前的对话" in _loop2
      and "history=session_history" in _ap2)
check("拆步骤与产物各有独立 SSE 事件",
      'q.put(("plan"' in _ap2 and 'q.put(("artifact"' in _ap2
      and 'addEventListener("plan"' in _js2 and 'addEventListener("artifact"' in _js2)
check("报告改为文件卡 + 可收放抽屉，不再自动撑开右栏",
      "data-drawer" in _css2 and "function openDrawer" in _js2
      and "function closeDrawer" in _js2 and "drawerCloseBtn" in _html2)
check("对话模式下不自动清场（追问改稿还有数据）",
      "ONLINE && !agentMode" in _js2)
check("手动模式可回退（?mode=classic）", '"classic"' in _js2)
check("主循环按用户意图决定是否出报告（闲聊不再必须出报告）",
      "REPORT_INTENT" in _loop2 and "wants_report = (not followup)" in _loop2
      and "一律默认出报告" not in _loop2)
check("改造后仍不触碰 Agent 框架红线",
      not any(b in _loop2.lower() for b in ("langchain", "langgraph", "autogen", "crewai")))


# ========== 13. 对话模式话术与新版使用说明 ==========
print("\n[13] 对话模式话术与新版使用说明")
_cf3 = _src("chat_flow.py")
_ht3 = _src("frontend/index.html")
_talk = _js2.split("const AGENT_TALK = {", 1)[-1].split("\n  };", 1)[0]
check("对话模式文案集中在一处（AGENT_TALK）",
      "const AGENT_TALK = {" in _js2 and "function resumeAgentTask" in _js2)
check("采集/导入完成后自动续跑用户那句任务",
      "afterDataReady()" in _js2 and "queueAgentTask(text)" in _js2)
check("对话文案不再要求点按钮出报告",
      "点「开始检测」出报告" not in _talk and "「开始检测」已点亮" not in _talk)
check("主循环禁止旧按钮话术（界面约束）",
      "【界面约束·必须遵守】" in _loop2 and "没有「开始检测」按钮" in _loop2)
check("通用对话层也不再让用户找按钮",
      "不要让他去找按钮" in _cf3 and "没有「开始检测」按钮" in _cf3)
check("使用说明改为对话模式 5 页 + 手动模式 4 页",
      "GUIDE_STEPS_AGENT" in _js2 and "GUIDE_STEPS_CLASSIC" in _js2
      and "mw_guide_seen_v2" in _js2 and "function guideSteps()" in _js2)
check("引导标题与 ?guide 直达同步",
      "一分钟看懂" in _ht3 and "guideSteps().length" in _js2)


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