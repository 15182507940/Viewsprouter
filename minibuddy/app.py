"""MiniWorkBuddy 后端：Flask 路由层 + SSE 推送。

端点：
  POST /api/task          提交身份+数据源，返回 task_id
  GET  /api/stream/<id>   SSE 推送步骤事件
  POST /api/chat          检测后自由对话（调 DeepSeek）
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
from tools.office import WriteDocument, CreateSummary

SAMPLES = {
    "cocoon": os.path.abspath(os.path.join(HERE, "..", "samples", "demo_cocoon.csv")),
    "balanced": os.path.abspath(os.path.join(HERE, "..", "samples", "demo_balanced.csv")),
}
WORKSPACE = os.path.join(tempfile.gettempdir(), "minibuddy-workspace")
os.makedirs(WORKSPACE, exist_ok=True)
MOCK_MODE = os.getenv("MOCK_MODE", "false").lower() == "true"

app = Flask(__name__, static_folder="frontend", static_url_path="")
tasks = {}  # task_id -> queue.Queue
chat_contexts = {}  # report_id -> {metrics, psych, resources, plan, identity}

PRIVACY_TEXT = (
    "MiniWorkBuddy 隐私声明：\n"
    "1. 仅分析你本人的信息摄入习惯，不收集/存储/传播他人数据。\n"
    "2. 数据仅在本地分析，检测完成后自动删除，不上传第三方。\n"
    "3. 推荐浏览器插件方式（数据本地处理），Cookie 方式风险自担。\n"
    "4. 不保存登录凭证，分析完毕即丢弃。\n"
    "5. 你有权随时停止使用并要求删除数据。"
)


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
        "write_document": WriteDocument(workspace=WORKSPACE),
        "create_summary": CreateSummary(workspace=WORKSPACE),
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
    ctx = {"metrics": {}, "psych": "", "resources": [], "plan": [], "identity": identity}

    def on_step(step, tool_name, args, result, duration_ms):
        nonlocal report_id
        if result.get("ok"):
            d = result.get("data", {})
            if tool_name == "compute_metrics":
                ctx["metrics"] = d
            elif tool_name == "profile_psych":
                ctx["psych"] = d.get("psych", "")
            elif tool_name == "search_resources":
                ctx["resources"] = d.get("resources", [])
                ctx["plan"] = d.get("plan", [])
            elif tool_name == "make_report":
                rid = d.get("report_id", "")
                if rid:
                    report_id = rid
        q.put(("step_end", {
            "index": step, "tool": tool_name,
            "summary": result.get("summary", ""), "ok": result.get("ok", True),
            "duration_ms": duration_ms, "data": result.get("data", {}),
        }))

    def on_done(summary, steps):
        if report_id:
            chat_contexts[report_id] = dict(ctx)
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

    chat_contexts[report_id] = {
        "metrics": metrics, "psych": psych_text,
        "resources": resources, "plan": plan, "identity": identity,
    }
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


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(force=True)
    message = data.get("message", "").strip()
    report_id = data.get("report_id", "")
    history = data.get("history", [])
    page_state = data.get("page_state", {})
    attachments = data.get("attachments", [])
    if not message:
        return jsonify({"error": "消息为空"}), 400

    ctx = chat_contexts.get(report_id)
    llm = build_llm()

    if getattr(llm, "mock", False):
        return jsonify({"reply": _mock_chat_reply(message, ctx), "files": []})

    project_ctx = (
        "你是一个通用 AI agent，什么都能聊——编程、学习、生活、情感、闲聊，跟市面上 ChatGPT 一样。\n"
        "你恰好还专精一个功能：信息茧房检测（分析视频观看习惯，算六维指标，给破壁建议）。\n"
        "这个产品 MiniWorkBuddy 只是你的一个应用场景，不是你的全部。\n\n"
        "你的性格：\n"
        "- 热情洋溢！积极回应每一句话，像见到好朋友一样开心。\n"
        "- 正面能量拉满。用户说什么你都先肯定「好问题！」「太棒了你能想到这个！」「这思路很赞！」\n"
        "- 共情到位且夸张。用户说焦虑→「天哪太理解了！这简直太正常了好吗！超多人这样的！」\n"
        "- 干脆利落，不支支吾吾。有观点就给，有建议就说，别「也许」「可能」绕弯子。\n"
        "- 语气像微信里最热情的那个朋友。感叹号多用，让人看着就开心。\n"
        "- 检测相关的就专业地答，顺便夸用户「你能意识到这个问题就已经赢了一半！」\n"
        "- 回复三五句最合适，像聊天不像写文章。\n"
        "可用工具：write_document（创建文档）、create_summary（导出检测摘要）。\n\n"
        "插件安装：网页上有「🔧 安装插件」按钮，点击下载 zip。安装步骤：解压 → chrome://extensions → "
        "开启开发者模式 → 加载已解压的扩展程序 → 选解压目录。用户问插件相关就教他装。"
    )

    sample_names = {"cocoon": "茧房型（娱乐集中）", "balanced": "均衡型（六品类均衡）"}
    sample_label = sample_names.get(page_state.get("sample", ""), "未选择")
    page_status = f"当前网页状态：用户{'已检测' if page_state.get('analyzed') else '还未检测'}，选了「{sample_label}」样例。"

    if ctx:
        m = ctx["metrics"]
        sys_prompt = (
            f"{project_ctx}\n\n"
            f"{page_status}\n"
            f"用户身份：{ctx['identity']}\n"
            f"六维指标：信息熵={m.get('entropy',0):.2f} 内容多样性={m.get('diversity',0):.2f} "
            f"重复率={m.get('repeat_rate',0):.2f} 深夜占比={m.get('night_ratio',0):.2f} "
            f"看完率={m.get('finish_rate',0):.2f} 收藏观看差={m.get('save_watch_gap',0):.2f}\n"
            f"心理画像：{ctx['psych']}\n"
            f"破壁方案：{'; '.join(ctx['plan'])}\n"
            f"推荐资源：{'; '.join(r.get('who','')+r.get('what','') for r in ctx['resources'])}"
        )
    else:
        sys_prompt = (
            f"{project_ctx}\n\n"
            f"{page_status}可以引导他点「开始检测」。"
        )
    messages = [{"role": "system", "content": sys_prompt}]
    for h in history[-10:]:
        messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})
    if attachments:
        attach_text = "\n".join(
            f"[附件 {a['filename']}]\n{a['content'][:4000]}"
            for a in attachments if a.get("isText") and a.get("content")
        )
        if attach_text:
            message = f"{message}\n\n---\n以下是用户上传的附件内容：\n{attach_text}"
    messages.append({"role": "user", "content": message})

    office_tools = {
        "write_document": WriteDocument(workspace=WORKSPACE),
        "create_summary": CreateSummary(workspace=WORKSPACE),
    }
    office_schemas = [t.schema() for t in office_tools.values()]
    files = []

    try:
        for _ in range(5):
            resp = llm.chat(messages, tools=office_schemas, temperature=0.7)
            tc = resp.get("tool_call")
            if not tc:
                reply = resp.get("content", "") or "（模型未返回内容）"
                break
            messages.append({"role": "assistant", "content": resp.get("content", "")})
            tool_name = tc["name"]
            tool_args = tc.get("args", {})
            if tool_name == "create_summary" and ctx:
                tool_args.update(metrics=ctx["metrics"], psych=ctx["psych"],
                                 resources=ctx["resources"], plan=ctx["plan"], identity=ctx["identity"])
            tool = office_tools.get(tool_name)
            if tool:
                try:
                    result = tool.run(**tool_args)
                    files.append(result["data"])
                    messages.append({"role": "user", "content": f"[工具 {tool_name} 返回] {result['summary']} 文件：{result['data']['filename']}"})
                except Exception as e:
                    messages.append({"role": "user", "content": f"[工具 {tool_name} 执行失败] {e}"})
            else:
                messages.append({"role": "user", "content": f"[未知工具 {tool_name}]"})
        else:
            reply = resp.get("content", "") or "（处理完成）"
    except Exception as e:
        reply = f"对话请求失败：{e}"
    return jsonify({"reply": reply, "files": files})


def _mock_chat_reply(message, ctx):
    t = message
    if not ctx:
        return f"你说「{t[:30]}」呀——这个我懂，不过现在是演示模式，配上 DeepSeek API 我就能好好聊了。"
    m = ctx["metrics"]
    if any(k in t for k in "指标 雷达 六维 得分".split()):
        return f"你的信息熵 {m.get('entropy',0):.2f}、看完率 {m.get('finish_rate',0):.2f}，整体偏茧房型。"
    if any(k in t for k in "方案 破壁 怎么改 行动".split()):
        plan = ctx.get("plan", [])
        return f"报告给了 {len(plan)} 条建议，比如：「{plan[0]}」" if plan else "这块还没数据。"
    if any(k in t for k in "心理 画像 本质".split()):

        return ctx.get("psych", "")[:120]
    if any(k in t for k in "数据 样本 分布".split()):
        return f"一共 {m.get('total',0)} 条记录，信息熵 {m.get('entropy',0):.2f}。"
    return f"嗯，「{t[:20]}」——配 DeepSeek API 后我可以聊得更深入。"


@app.route("/api/artifact/<path:filename>")
def artifact(filename):
    download = request.args.get("download", "")
    return send_from_directory(WORKSPACE, filename, as_attachment=bool(download))


@app.route("/api/extension")
def download_extension():
    """打包 bilibili-extension/ 为 zip 下载。"""
    import zipfile, io
    ext_dir = os.path.join(HERE, "..", "bilibili-extension")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname in os.listdir(ext_dir):
            fpath = os.path.join(ext_dir, fname)
            if os.path.isfile(fpath):
                zf.write(fpath, fname)
    buf.seek(0)
    return Response(
        buf.getvalue(), mimetype="application/zip",
        headers={"Content-Disposition": "attachment; filename=minibuddy-bilibili-extension.zip"},
    )


@app.route("/api/bilibili-data", methods=["POST"])
def bilibili_data():
    """接收 Chrome 插件采集的 B站数据，转 CSV 存盘。"""
    import csv, datetime
    data = request.get_json(force=True)
    history = data.get("history", [])
    favorites = data.get("favorites", [])
    rows = []
    fav_titles = {f.get("title", "") for f in favorites}
    for h in history:
        dur = int(h.get("duration", 0))
        prog = int(h.get("progress", 0))
        rows.append({
            "title": h.get("title", ""),
            "platform": "bilibili",
            "category": h.get("tname", "未知"),
            "duration_sec": dur,
            "watched_sec": min(prog, dur) if dur else prog,
            "watched_at": datetime.datetime.fromtimestamp(
                h.get("pubdate", 0) if h.get("pubdate", 0) > 1e9 else int(h.get("pubdate", 0))
            ).strftime("%Y-%m-%d %H:%M") if h.get("pubdate") else "",
            "liked": 0,
            "saved": 1 if h.get("title", "") in fav_titles else 0,
            "finished": 1 if dur > 0 and prog >= dur - 5 else 0,
        })
    for f in favorites:
        dur = int(f.get("duration", 0))
        ft = f.get("fav_time", 0)
        rows.append({
            "title": f.get("title", ""),
            "platform": "bilibili",
            "category": f.get("tname", "未知"),
            "duration_sec": dur,
            "watched_sec": 0,
            "watched_at": datetime.datetime.fromtimestamp(ft).strftime("%Y-%m-%d %H:%M") if ft else "",
            "liked": 0, "saved": 1, "finished": 0,
        })
    csv_path = os.path.join(WORKSPACE, "bilibili_records.csv")
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as fh:
        if rows:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    SAMPLES["bilibili"] = csv_path
    print(f"B站数据已接收：{len(rows)} 条记录 → {csv_path}")
    return jsonify({"ok": True, "count": len(rows), "path": csv_path})


@app.route("/api/bilibili-cookie", methods=["POST"])
def bilibili_cookie():
    """用户粘贴 SESSDATA Cookie，后端直接调 B站 API 获取数据。"""
    import requests, csv, datetime
    data = request.get_json(force=True)
    sessdata = data.get("sessdata", "").strip()
    if not sessdata:
        return jsonify({"ok": False, "error": "请输入 Cookie 值"})

    if "=" in sessdata and (";" in sessdata or "SESSDATA=" in sessdata):
        cookie_str = sessdata
        cookies = {}
        for part in cookie_str.split(";"):
            part = part.strip()
            if "=" in part:
                k, v = part.split("=", 1)
                cookies[k.strip()] = v.strip()
    else:
        cookies = {"SESSDATA": sessdata}

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://www.bilibili.com/",
        "Origin": "https://www.bilibili.com",
    }

    try:
        nav = requests.get("https://api.bilibili.com/x/web-interface/nav", cookies=cookies, headers=headers, timeout=10).json()
        print(f"[B站] nav 返回: code={nav.get('code')}, isLogin={nav.get('data', {}).get('isLogin')}")
        if nav.get("code") != 0 or not nav.get("data", {}).get("isLogin"):
            return jsonify({"ok": False, "error": f"Cookie 无效或未登录(code={nav.get('code')})，请检查值是否正确复制"})
        username = nav["data"].get("uname", "")
    except Exception as e:
        return jsonify({"ok": False, "error": f"验证失败：{e}"})

    history = []
    max_cursor = 0
    for _ in range(5):
        try:
            r = requests.get(f"https://api.bilibili.com/x/web-interface/history/cursor?max={max_cursor}&ps=50", cookies=cookies, headers=headers, timeout=10).json()
            print(f"[B站] history max={max_cursor} 返回: code={r.get('code')}, archives={len(r.get('data', {}).get('archives', [])) if r.get('data') else 'no data'}")
            if r.get("code") != 0 or not r.get("data", {}).get("archives"):
                break
            for a in r["data"]["archives"]:
                history.append(a)
            cursor = r["data"].get("cursor", {})
            if cursor.get("is_end"):
                break
            max_cursor = cursor.get("max", 0) or cursor.get("view_at", 0)

        except:
            break

    favorites = []
    try:
        r3 = requests.get("https://api.bilibili.com/x/v3/fav/folder/created/list-all", cookies=cookies, headers=headers, timeout=10).json()
        if r3.get("code") == 0 and r3.get("data", {}).get("list"):
            for folder in r3["data"]["list"][:3]:
                try:
                    r4 = requests.get(f"https://api.bilibili.com/x/v3/fav/resource/list?media_id={folder['id']}&ps=50&pn=1", cookies=cookies, headers=headers, timeout=10).json()
                    if r4.get("code") == 0 and r4.get("data", {}).get("medias"):
                        favorites.extend(r4["data"]["medias"])
                except:
                    pass
    except:
        pass

    rows = []
    fav_titles = {f.get("title", "") for f in favorites}
    for h in history:
        dur = int(h.get("duration", 0))
        prog = int(h.get("progress", 0))
        rows.append({
            "title": h.get("title", ""), "platform": "bilibili", "category": h.get("tname", "未知"),
            "duration_sec": dur, "watched_sec": min(prog, dur) if dur else prog,
            "watched_at": datetime.datetime.fromtimestamp(h.get("pubdate", 0)).strftime("%Y-%m-%d %H:%M") if h.get("pubdate") else "",
            "liked": 0, "saved": 1 if h.get("title", "") in fav_titles else 0,
            "finished": 1 if dur > 0 and prog >= dur - 5 else 0,
        })
    for f in favorites:
        rows.append({
            "title": f.get("title", ""), "platform": "bilibili", "category": f.get("tname", "未知"),
            "duration_sec": int(f.get("duration", 0)), "watched_sec": 0,
            "watched_at": datetime.datetime.fromtimestamp(f.get("fav_time", 0)).strftime("%Y-%m-%d %H:%M") if f.get("fav_time") else "",
            "liked": 0, "saved": 1, "finished": 0,
        })

    csv_path = os.path.join(WORKSPACE, "bilibili_records.csv")
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as fh:
        if rows:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    SAMPLES["bilibili"] = csv_path
    print(f"B站Cookie方式获取成功：{len(rows)} 条记录（用户：{username}）")
    return jsonify({"ok": True, "count": len(rows), "username": username,
                     "history_count": len(history), "fav_count": len(favorites)})


@app.route("/api/privacy")
def privacy():
    return jsonify({"notice": PRIVACY_TEXT})


@app.route("/api/cleanup", methods=["POST"])
def cleanup():
    """检测完成后删除用户数据。"""
    for key in ["bilibili"]:
        p = SAMPLES.get(key)
        if p and os.path.exists(p) and "bilibili" in p:
            try:
                os.remove(p)
                print(f"已删除用户数据：{p}")
            except OSError:
                pass
            SAMPLES.pop(key, None)
    return jsonify({"ok": True})


@app.route("/")
def index():
    return send_from_directory("frontend", "index.html")


if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    print(f"MiniWorkBuddy 启动 → http://127.0.0.1:{port}  (MOCK_MODE={MOCK_MODE})")
    app.run(host="127.0.0.1", port=port, threaded=True)