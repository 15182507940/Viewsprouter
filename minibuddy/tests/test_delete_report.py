"""历史报告右键删除接口的安全边界（2026-11-24）。

必须守住三条：
1. rid 不合法 → 400，不删任何文件；
2. 不能跨会话删别人的报告 → 403；
3. 只能删自己的三个派生物，CSV / 反馈 / 历次档案一概不碰。
用法：py -3 tests/test_delete_report.py
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("DEEPSEEK_API_KEY", "sk-test-not-real")

import app  # noqa: E402

C = app.app.test_client()
W = app.WORKSPACE
RID_A = "20261124-999901-abcd"
RID_B = "20261124-999902-efgh"


def _make(rid, sid):
    for suf in (".html", "-poster.html", ".json"):
        with open(os.path.join(W, rid + suf), "w", encoding="utf-8") as f:
            f.write("x")
    with open(os.path.join(W, rid + ".json"), "w", encoding="utf-8") as f:
        json.dump({"session_id": sid}, f)


def _alive(rid):
    return [f for f in os.listdir(W) if f.startswith(rid)]


def test():
    _make(RID_A, "sA")
    _make(RID_B, "sB")
    try:
        r = C.delete("/api/report/bad-id?session_id=sA")
        assert r.status_code == 400, r.status_code
        assert _alive(RID_A) and _alive(RID_B)

        r = C.delete(f"/api/report/{RID_A}?session_id=sB")
        assert r.status_code == 403, (r.status_code, r.get_json())
        assert _alive(RID_A)

        r = C.delete(f"/api/report/{RID_A}?session_id=sA")
        assert r.status_code == 200 and r.get_json()["ok"]
        assert set(r.get_json()["removed"]) == {
            RID_A + ".html", RID_A + ".json", RID_A + "-poster.html"}
        assert not _alive(RID_A)
        assert len(_alive(RID_B)) == 3
        print("1) 非法 rid / 跨会话 / 只删自己三件：全过 ✓")
    finally:
        for rid in (RID_A, RID_B):
            for f in _alive(rid):
                try:
                    os.remove(os.path.join(W, f))
                except OSError:
                    pass


if __name__ == "__main__":
    test()
    print("全部通过")
