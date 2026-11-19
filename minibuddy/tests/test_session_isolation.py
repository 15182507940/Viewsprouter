"""会话隔离回归：每个对话的数据、报告、上一轮摘要各归各的。

要守住的行为（对应用户诉求「新对话必须重新采集，不能沿用别的对话」）：
1. 采集/导入落在 workspace/sessions/<sid>/ 下，两个会话各一份，互不覆盖；
2. 新会话（没有任何 CSV）跑检测时，任务文本要求模型先调 collect_bilibili；
3. /api/reports?session_id= 只列本会话的报告；别人的报告一条都不出现；
4. 清空只删本会话的东西，另一个会话的数据与报告完好；
5. 「上一轮摘要」按会话分开，新会话不会把上一条对话的结论当自己的前情；
6. default 通道（脚本/老接口）行为不变，不会把既有测试打坏。

用法：py -3 tests/test_session_isolation.py
"""
import io
import json
import os
import queue
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("DEEPSEEK_API_KEY", "sk-test-not-real")

import app                                     # noqa: E402

tmp = tempfile.mkdtemp(prefix="vw_sid_test_")
app.WORKSPACE = tmp
app.SAMPLES.clear()
app.SAMPLE_BY_SID.clear()
for k in ("task", "summary"):
    app.LAST_RUN[k] = ""

A, B = "sTEST-A", "sTEST-B"


def rows(n=4):
    return [{"title": f"v{i}", "platform": "bilibili", "category": "知识",
             "duration_sec": 300, "watched_sec": 200,
             "watched_at": "2026-11-10 21:00:00", "liked": 0, "saved": 0,
             "finished": 1, "author": "u"} for i in range(n)]


def check_storage():
    pa = app._write_bili_csv(rows(), A)
    pb = app._write_bili_csv(rows(7), B)
    assert pa != pb, "两个会话写到了同一个 CSV"
    assert os.path.basename(os.path.dirname(pa)) == A, pa
    assert os.path.basename(os.path.dirname(pb)) == B, pb
    assert app.samples_for(A)["bilibili"] == pa
    assert app.samples_for(B)["bilibili"] == pb
    assert not app.samples_for("sTEST-C"), "没采集过的会话不该有数据源"
    print("1) 采集落盘按会话分目录：" + os.path.relpath(pa, tmp) + " / " + os.path.relpath(pb, tmp))


def check_task_needs_collect():
    runs = []
    app.build_llm = lambda *a, **k: type("F", (), {
        "mock": False, "model": "f",
        "chat": lambda self, m, tools=None, **kw: {"content": "", "tool_call": {"name": "finish", "args": {}}},
    })()
    app.plan = lambda *a, **k: ["步骤1"]

    def fake_loop(**kw):
        runs.append(kw)
        kw["on_done"]("ok", 1)
        return {"summary": "ok", "steps": 1, "report_id": ""}

    app.loop_run = fake_loop
    app.run_agent("t-a", "帮我检测B站数据", "用户", "bilibili", queue.Queue(), 0, [], A, "")
    app.run_agent("t-b", "帮我检测B站数据", "用户", "", queue.Queue(), 0, [], "sTEST-NEW", "")
    a, b = runs[0], runs[1]
    assert "collect_bilibili" not in a["task"], "已有数据的会话不该再被要求采集"
    assert "collect_bilibili" in b["task"], "新会话必须先采集"
    assert "上一轮任务" not in b["task"], "新会话不该看到别的对话的上一轮摘要"
    assert a["executor"].tools["read_records"] is not b["executor"].tools["read_records"]
    print("2) 新会话被要求先采集，已有数据的会话直接分析")


def check_reports():
    def mk(rid, sid):
        io.open(os.path.join(tmp, rid + ".html"), "w", encoding="utf-8").write("<html>x</html>")
        io.open(os.path.join(tmp, rid + ".json"), "w", encoding="utf-8").write(json.dumps({"score": 70}))
        app._tag_report_session(rid, sid)

    mk("20261119-230001", A)
    mk("20261119-230002", B)
    mk("20261119-230003", A)
    # 改造前的老报告（没有 session_id）
    io.open(os.path.join(tmp, "20261119-220000.html"), "w", encoding="utf-8").write("<html>old</html>")
    io.open(os.path.join(tmp, "20261119-220000.json"), "w", encoding="utf-8").write(json.dumps({"score": 60}))

    c = app.app.test_client()
    got_a = sorted(i["rid"] for i in c.get("/api/reports?session_id=" + A).get_json()["items"])
    got_b = sorted(i["rid"] for i in c.get("/api/reports?session_id=" + B).get_json()["items"])
    allit = c.get("/api/reports").get_json()["items"]
    assert got_a == ["20261119-230001", "20261119-230003"], got_a
    assert got_b == ["20261119-230002"], got_b
    assert len(allit) == 4, "不带 session_id 时应保持老行为（列全部）"
    print(f"3) 报告按会话过滤：A={len(got_a)} 份 / B={len(got_b)} 份，老接口仍列全部")


def check_cleanup():
    c = app.app.test_client()
    r = c.post("/api/cleanup", json={"cats": ["records", "reports"], "session_id": A}).get_json()
    assert "bilibili_records.csv" in r["removed"], r
    assert not os.path.exists(os.path.join(tmp, "sessions", A, "bilibili_records.csv"))
    assert os.path.exists(os.path.join(tmp, "sessions", B, "bilibili_records.csv")), "B 的数据被误删"
    assert os.path.exists(os.path.join(tmp, "20261119-230002.html")), "B 的报告被误删"
    assert not os.path.exists(os.path.join(tmp, "20261119-230001.html")), "A 的报告没删掉"
    ds = c.get("/api/data-status?session_id=" + B).get_json()
    assert ds["has"] and ds["reports"] == 1, ds
    print(f"4) 清空只删本会话：删掉 {len(r['removed'])} 项，B 的数据与报告完好")


def check_last_run():
    assert app.last_run_for(A)["summary"] == "ok"
    assert app.last_run_for("sTEST-NEW")["summary"] == "ok"   # 自己刚跑完的
    assert app.last_run_for("sTEST-EMPTY")["summary"] == "", "没跑过的会话不该借到别人的摘要"
    assert app.LAST_RUN["summary"] == "", "default 通道不该被其他会话写入"
    print("5) 上一轮摘要按会话分开，default 通道未被污染")


def check_default_compat():
    p = app._write_bili_csv(rows(2))          # 不传 session_id
    assert os.path.dirname(os.path.abspath(p)) == os.path.abspath(tmp), p
    assert app.SAMPLES["bilibili"] == p
    print("6) 不传会话（脚本/老接口）仍落在工作区根目录，行为不变")


if __name__ == "__main__":
    check_storage()
    check_task_needs_collect()
    check_reports()
    check_cleanup()
    check_last_run()
    check_default_compat()
    shutil.rmtree(tmp, ignore_errors=True)
    print("\n全部通过：每个对话的数据、报告、上一轮记忆都是独立的")
