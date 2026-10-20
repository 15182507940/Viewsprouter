"""MiniWorkBuddy 后端：Flask 路由层 + SSE 推送。

端点：
  POST /api/task          提交身份+数据源，返回 task_id
  GET  /api/stream/<id>   SSE 推送步骤事件
  GET  /api/artifact/<f>  报告预览/下载
  GET  /                  前端页面

不含业务逻辑，业务在 agent/ + tools/。
"""
import os
import sys
import json
import uuid
import queue
import threading
import datetime
import tempfile

from dotenv import load_dotenv
from flask import Flask, request, jsonify, Response, send_from_directory

load_dotenv()

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from agent.llm import LLM
from agent.executor import Executor
from agent.loop import run as loop_run
from agent.planner import plan
from tools.read_records import ReadRecords
from tools.compute_metrics import ComputeMetrics
from tools.profile_psych import ProfilePsych
from tools.search_resources import SearchResources
from tools.make_chart import MakeChart
from tools.make_report import MakeReport

SAMPLES = {
    "cocoon": os.path.abspath(os.path.join(HERE, "..", "samples", "demo_cocoon.csv")),
    "balanced": os.path.abspath(os.path.join(HERE, "..", "samples", "demo_balanced.csv")),
}
WORKSPACE = os.path.join(tempfile.gettempdir(), "minibuddy-workspace")
os.makedirs(WORKSPACE, exist_ok=True)
MOCK_MODE = os.getenv("MOCK_MODE", "false").lower() == "true"

app = Flask(__name__, static_folder="frontend", static_url_path="")
tasks = {}  # task_id -> queue.Queue


def build_llm():
    if MOCK_MODE or not os.getenv("DEEPSEEK_API_KEY") or os.getenv("DEEPSEEK_API_KEY", "").startswith("sk-在此"):
        return LLM(mock=True)
    return LLM(
        mock=False,
        api_key=os.getenv("DEEPSEEK_API_KEY"),
        base_url=os.getenv("DEEPSEEK_BASE_URL"),
        model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
    )


def build_tools(llm):
    return {
        "read_records": ReadRecords(),
        "compute_metrics": ComputeMetrics(),
        "profile_psych": ProfilePsych(llm=llm),
        "search_resources": SearchResources(),
        "make_chart": MakeChart(),
        "make_report": MakeReport(workspace=WORKSPACE),
    }


def mock_plan(path, identity):
    """MOCK 模式预设步骤序列（验证管道用，不调真模型）。"""
    return [
        {"thought": "先读取观看记录", "tool": "read_records", "args": {"path": path}},
        {"thought": "计算六维指标", "tool": "compute_metrics", "args": {"path": path}},
        {"thought": "推断心理画像", "tool": "profile_psych", "args": {"metrics": "__prev__", "identity": identity}},
        {"thought": "检索破壁资源", "tool": "search_resources", "args": {"metrics": "__prev__", "identity": identity}},
        {"thought": "生成雷达图", "tool": "make_chart", "args": {"metrics": "__prev__"}},
        {"thought": "组装报告", "tool": "make_report", "args": {"metrics": "__prev__", "psych": "__prev__", "resources": "__prev__", "plan": "__prev__", "identity": identity}},
        {"thought": "完成", "tool": "finish"},
    ]


def run_agent(task_id, identity, sample, q):
    """后台线程：跑主循环，事件推入 queue。"""
    path = SAMPLES.get(sample, SAMPLES["cocoon"])
    llm = build_llm()
    tools = build_tools(llm)
    exe = Executor(tools)

    if getattr(llm, "mock", False):
        try:
            _run_mock_sequential(path, identity, tools, q, task_id)
        except Exception as e:
            q.put(("error", {"message": f"MOCK 路径异常: {e}"}))
        return

    report_id = None

    def on_step(step, tool_name, args, result, duration_ms):
        q.put(("step_end", {
            "index": step, "tool": tool_name,
            "summary": result.get("summary", ""), "ok": result.get("ok", True),
            "duration_ms": duration_ms, "data": result.get("data", {}),
        }))

    def on_done(summary, steps):
        q.put(("done", {"summary": summary, "steps": steps, "report_id": report_id}))

    try:
        result = loop_run(
            task=f"分析观看记录 {path}", identity=identity,
            llm=llm, executor=exe, on_step=on_step, on_done=on_done,
            on_confirm=lambda msg: True,
        )
        for m in reversed(result.get("context", [])):
            d = m.get("content", "")
            if "report_path" in d:
                try:
                    report_id = d.split("report_id")[1].split("'")[1]
                except Exception:
                    pass
                break
    except Exception as e:
        q.put(("error", {"message": str(e)}))


def _run_mock_sequential(path, identity, tools, q, task_id="mock"):
    """MOCK 降级路径：顺序调用工具验证管道（真实模式走 loop.py 主循环）。"""
    import time
    steps = [
        ("read_records", lambda: tools["read_records"].run(path=path)),
        ("compute_metrics", lambda: tools["compute_metrics"].run(path=path)),
    ]
    metrics = {}
    def _psych(): return tools["profile_psych"].run(metrics=metrics, identity=identity)
    def _res(): return tools["search_resources"].run(metrics=metrics, identity=identity)
    def _chart(): return tools["make_chart"].run(metrics=metrics)
    steps.append(("profile_psych", _psych))
    steps.append(("search_resources", _res))
    steps.append(("make_chart", _chart))

    psych_text, resources, plan = "", [], []
    report_id = task_id
    def _report(): return tools["make_report"].run(
        metrics=metrics, psych=psych_text, resources=resources, plan=plan, identity=identity, task_id=task_id)
    steps.append(("make_report", _report))

    for i, (name, fn) in enumerate(steps):
        t0 = time.time()
        result = fn()
        duration_ms = int((time.time() - t0) * 1000)
        if name == "compute_metrics" and result.get("ok"):
            metrics = result["data"]
        if name == "profile_psych" and result.get("ok"):
            psych_text = result["data"]["psych"]
        if name == "search_resources" and result.get("ok"):
            resources = result["data"]["resources"]
            plan = result["data"]["plan"]
        if name == "make_report" and result.get("ok"):
            report_id = result["data"].get("report_id", "mock")
        q.put(("step_end", {
            "index": i, "tool": name, "summary": result.get("summary", ""),
            "ok": result.get("ok", True), "duration_ms": duration_ms, "data": result.get("data", {}),
        }))

    q.put(("done", {"summary": "MOCK 模式完成", "steps": len(steps), "report_id": report_id}))


@app.route("/api/task", methods=["POST"])
def create_task():
    data = request.get_json(force=True)
    identity = data.get("identity", "")
    sample = data.get("sample", "cocoon")
    if sample not in SAMPLES:
        return jsonify({"error": "未知数据源"}), 400
    task_id = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    q = queue.Queue()
    tasks[task_id] = q
    threading.Thread(target=run_agent, args=(task_id, identity, sample, q), daemon=True).start()
    return jsonify({"task_id": task_id})


@app.route("/api/stream/<task_id>")
def stream(task_id):
    def gen():
        q = tasks.get(task_id)
        if not q:
            yield "event: error\ndata: {\"message\":\"task not found\"}\n\n"
            return
        while True:
            try:
                event, payload = q.get(timeout=30)
                yield f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                if event in ("done", "error"):
                    break
            except queue.Empty:
                yield ": keepalive\n\n"
        tasks.pop(task_id, None)
    return Response(gen(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/api/artifact/<path:filename>")
def artifact(filename):
    return send_from_directory(WORKSPACE, filename, as_attachment=False)


@app.route("/")
def index():
    return send_from_directory("frontend", "index.html")


if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    print(f"MiniWorkBuddy 启动 → http://127.0.0.1:{port}  (MOCK_MODE={MOCK_MODE})")
    app.run(host="127.0.0.1", port=port, threaded=True)