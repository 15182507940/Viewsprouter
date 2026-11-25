"""本地使用者（用户）管理端到端验证。

背景：单机软件不做联网账号，「用户」= 本机使用者档案。一台电脑可以有多位使用者，
各自的名字/身份自述，报告与采集数据按 uid 归属并隔离；管理页能增删改切换，
删除使用者时连带清理其名下数据。没有 uid 标记的历史数据一律归默认档案。

运行：python tests/test_users.py
"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import os
import sys
import json
import shutil
import tempfile

os.environ["MOCK_MODE"] = "true"
import app as A

WS = tempfile.mkdtemp(prefix="minibuddy-users-")
A.WORKSPACE = WS                      # 隔离到临时目录，绝不碰真实工作区
c = A.app.test_client()

PASS, FAIL = 0, 0


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  OK  " + name)
    else:
        FAIL += 1
        print("  FAIL  " + name + "  ->  " + str(extra)[:220])


RID_OLD = "20261125-171500"           # 历史报告：没有 uid 标记
RID_NEW = "20261125-171600"           # 新使用者名下
RID_TAG = "20261125-171700"
SID_OLD, SID_NEW = "sTESTA", "sTESTB"


def make_report(rid, uid=None, session="default"):
    meta = {"score": 47, "grade": "轻微偏食", "identity": "大三学生",
            "session_id": session}
    if uid:
        meta["uid"] = uid
    for suffix, text in ((".html", "<html>report</html>"),
                         ("-poster.html", "<html>poster</html>")):
        with open(os.path.join(WS, rid + suffix), "w", encoding="utf-8") as f:
            f.write(text)
    with open(os.path.join(WS, rid + ".json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False)


def make_session(sid, uid=None):
    d = os.path.join(WS, "sessions", sid)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "records.csv"), "w", encoding="utf-8") as f:
        f.write("a,b\n1,2\n")
    if uid:
        with open(os.path.join(d, "user.json"), "w", encoding="utf-8") as f:
            json.dump({"uid": uid}, f)


print("\n[1] 首次访问自动建立默认档案")
d = c.get("/api/users").get_json()
check("接口 ok", d.get("ok") is True, d)
check("当前使用者 = 默认档案", d.get("active") == A.DEFAULT_UID, d.get("active"))
check("默认档案只有一位", len(d.get("users") or []) == 1, d.get("users"))
check("默认档案有名字", d["users"][0].get("name") == "本机使用者", d["users"][0])
check("档案表已落盘", os.path.exists(A._users_file()), A._users_file())

print("\n[2] 新建使用者")
d = c.post("/api/admin/users", json={
    "action": "create", "name": "张三", "identity": "大三学生", "note": "答辩演示"
}).get_json()
UID = d.get("uid") or ""
check("新建成功", d.get("ok") is True, d)
check("uid 形状合法", bool(A._UID_RE.match(UID)), UID)
check("新建后自动切过去", d.get("active") == UID, d.get("active"))
d2 = c.get("/api/admin/users").get_json()
check("档案表共 2 位", len(d2["users"]) == 2, d2["users"])
check("active 标记正确",
      [u["uid"] for u in d2["users"] if u["is_active"]] == [UID], d2["users"])
check("重名/空名被拦",
      c.post("/api/admin/users", json={"action": "create", "name": "  "}).status_code == 400)

print("\n[3] 数据归属：历史数据归默认档案，新数据归张三")
make_report(RID_OLD)                                   # 无 uid 标记 = 历史数据
make_session(SID_OLD)
make_report(RID_NEW, UID, SID_NEW)
make_session(SID_NEW, UID)
ov = c.get("/api/admin/overview").get_json()
by_rid = {x["rid"]: x for x in ov["reports"]}
by_sid = {x["sid"]: x for x in ov["sessions"]}
check("overview 带使用者统计", ov.get("user_count") == 2, ov.get("user_count"))
check("历史报告归默认档案", by_rid[RID_OLD]["uid"] == A.DEFAULT_UID, by_rid.get(RID_OLD))
check("新报告归张三", by_rid[RID_NEW]["uid"] == UID, by_rid.get(RID_NEW))
check("报告显示使用者名", by_rid[RID_NEW]["user_name"] == "张三", by_rid.get(RID_NEW))
check("会话显示使用者名", by_sid[SID_NEW]["user_name"] == "张三", by_sid.get(SID_NEW))
users = {u["uid"]: u for u in ov["users"]}
check("默认档案：1 报告 1 会话",
      users[A.DEFAULT_UID]["reports"] == 1 and users[A.DEFAULT_UID]["sessions"] == 1,
      users[A.DEFAULT_UID])
check("张三：1 报告 1 会话",
      users[UID]["reports"] == 1 and users[UID]["sessions"] == 1, users[UID])
check("默认档案不可删标记", users[A.DEFAULT_UID]["is_default"] is True)

print("\n[4] 切换与改名")
d = c.post("/api/admin/users", json={"action": "switch", "uid": A.DEFAULT_UID}).get_json()
check("切回默认档案", d.get("active") == A.DEFAULT_UID, d)
c.post("/api/admin/users", json={"action": "update", "uid": UID,
                                 "name": "张三(改)", "identity": "研二"})
u = next(x for x in c.get("/api/admin/users").get_json()["users"] if x["uid"] == UID)
check("改名生效", u["name"] == "张三(改)", u)
check("身份自述生效", u["identity"] == "研二", u)

print("\n[5] 删除使用者 = 连带清理其名下数据")
d = c.post("/api/admin/users", json={"action": "delete", "uid": UID}).get_json()
check("删除成功", d.get("ok") is True, d)
check("清理清单含该用户的报告",
      any(RID_NEW in x for x in (d.get("removed") or [])), d.get("removed"))
check("清理清单含该用户的会话",
      any(SID_NEW in x for x in (d.get("removed") or [])), d.get("removed"))
check("张三的报告三个文件都没了",
      all(not os.path.exists(os.path.join(WS, RID_NEW + s))
          for s in (".html", ".json", "-poster.html")))
check("张三的会话目录没了", not os.path.isdir(os.path.join(WS, "sessions", SID_NEW)))
check("默认档案的历史数据没被误删",
      os.path.exists(os.path.join(WS, RID_OLD + ".html"))
      and os.path.isdir(os.path.join(WS, "sessions", SID_OLD)))
check("active 自动落到剩下的档案", d.get("active") == A.DEFAULT_UID, d.get("active"))
check("档案表只剩 1 位", len(c.get("/api/users").get_json()["users"]) == 1)

print("\n[6] 保护：默认档案不可删除")
r = c.post("/api/admin/users", json={"action": "delete", "uid": A.DEFAULT_UID})
check("删除默认档案被拒 400", r.status_code == 400, r.get_json())
check("档案仍在", len(c.get("/api/users").get_json()["users"]) == 1)

print("\n[7] 打标函数")
make_report(RID_TAG)
A._tag_report_user(RID_TAG, UID)
with open(os.path.join(WS, RID_TAG + ".json"), encoding="utf-8") as f:
    meta = json.load(f)
check("报告元数据写入 uid", meta.get("uid") == UID, meta)
A._tag_session_user("sTESTC", UID)
with open(os.path.join(WS, "sessions", "sTESTC", "user.json"), encoding="utf-8") as f:
    check("会话目录写入 uid", json.load(f).get("uid") == UID)

print("\n[8] 钥匙门禁：未解锁时用户接口一律 403")
_orig_mock, _orig_ready = A.MOCK_MODE, A.ai_ready
try:
    A.MOCK_MODE = False
    A.ai_ready = lambda: False
    check("GET /api/users 被锁", c.get("/api/users").status_code == 403)
    check("GET /api/admin/users 被锁", c.get("/api/admin/users").status_code == 403)
    check("POST 建档被锁",
          c.post("/api/admin/users", json={"action": "create", "name": "x"}).status_code == 403)
finally:
    A.MOCK_MODE, A.ai_ready = _orig_mock, _orig_ready
check("恢复后可用", c.get("/api/users").status_code == 200)

print("\n结果：%d 通过 / %d 失败" % (PASS, FAIL))
try:
    shutil.rmtree(WS, ignore_errors=True)
except Exception:
    pass
sys.exit(1 if FAIL else 0)
