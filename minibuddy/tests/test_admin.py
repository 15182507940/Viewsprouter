"""本地管理页（/admin）端到端验证：总览 / 删除报告 / 删除会话 / 删除缓存 / 日志。

背景：单机软件没有账号体系，「后台管理」= 管理本机 WORKSPACE 里的东西。
接口全在 /api/admin/ 下，未解锁时被 _lock_gate 403（本测试在 MOCK 模式下跑，
门禁自动放行）。
运行：python test_admin.py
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
import time
import tempfile

HERE = _MB
sys.path.insert(0, HERE)
os.chdir(HERE)
os.environ["MOCK_MODE"] = "true"

import app as A

WS = tempfile.mkdtemp(prefix="minibuddy-admin-")
A.WORKSPACE = WS
c = A.app.test_client()

PASS, FAIL = 0, 0


def check(name, cond, extra=""):
    global PASS, FAIL
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f"  —— {extra}" if extra and not cond else ""))
    if cond:
        PASS += 1
    else:
        FAIL += 1


RID = "20261125-120000-abcd"
RID2 = "20261125-130000-ef01"
os.makedirs(os.path.join(WS, "sessions", "s20261125-test"), exist_ok=True)
with open(os.path.join(WS, RID + ".html"), "w", encoding="utf-8") as f:
    f.write("<h1>报告A</h1>")
with open(os.path.join(WS, RID + "-poster.html"), "w", encoding="utf-8") as f:
    f.write("<h1>海报A</h1>")
with open(os.path.join(WS, RID + ".json"), "w", encoding="utf-8") as f:
    json.dump({"score": 47, "grade": "亚健康", "session_id": "s20261125-test"}, f, ensure_ascii=False)
with open(os.path.join(WS, RID2 + ".html"), "w", encoding="utf-8") as f:
    f.write("<h1>报告B</h1>")
with open(os.path.join(WS, "sessions", "s20261125-test", "bilibili_records.csv"), "w", encoding="utf-8") as f:
    f.write("title,platform\n测试,抖音\n")
with open(os.path.join(WS, "hunt_seen.json"), "w", encoding="utf-8") as f:
    json.dump({}, f)

# 同一秒写入会让 mtime 打平、排序不稳定：显式把报告 B 的时间往后推 10 秒
_t = time.time() - 60
for fn, off in ((RID + ".html", 0), (RID + ".json", 0), (RID2 + ".html", 10)):
    os.utime(os.path.join(WS, fn), (_t + off, _t + off))

print("[1] 管理页可访问")
r = c.get("/admin")
check("/admin 返回 200 且是 HTML", r.status_code == 200 and b"admin" in r.data.lower()
      and "本地管理页".encode("utf-8") in r.data, r.status_code)

print("\n[2] 总览：三张清单齐全")
d = c.get("/api/admin/overview").get_json()
rids = [x["rid"] for x in d["reports"]]
check("报告清单含两份", set(rids) == {RID, RID2}, rids)
check("报告按时间倒序", rids == [RID2, RID], rids)
_by = {x["rid"]: x for x in d["reports"]}
check("报告 A 带评分与所属会话",
      _by[RID]["score"] == 47 and _by[RID]["session_id"] == "s20261125-test", _by.get(RID))
sids = [x["sid"] for x in d["sessions"]]
check("会话清单含测试会话", "s20261125-test" in sids, sids)
check("会话文件数 = 1", d["sessions"][0]["files"] == 1, d["sessions"])
names = [x["name"] for x in d["cache"]]
check("缓存清单有 hunt_seen.json", "hunt_seen.json" in names, names)
check("缓存清单不含报告 html", RID + ".html" not in names, names)
check("报告元数据不混进缓存区", RID + ".json" not in names, names)
check("工作区占用 > 0", d["workspace_size"] > 0, d["workspace_size"])

print("\n[3] 删除报告：主文件/海报/元数据一起没")
d = c.post("/api/admin/delete", json={"kind": "report", "id": RID}).get_json()
check("删除成功且 3 个文件", d["ok"] and len(d["removed"]) == 3, d)
check("文件确实没了", not os.path.exists(os.path.join(WS, RID + ".html"))
      and not os.path.exists(os.path.join(WS, RID + "-poster.html"))
      and not os.path.exists(os.path.join(WS, RID + ".json")))
d = c.post("/api/admin/delete", json={"kind": "report", "id": "../etc/passwd"}).get_json()
check("路径穿越被拦", d.get("ok") is False, d)

print("\n[4] 删除会话数据：目录清掉、内存表摘除")
A.SAMPLE_BY_SID["s20261125-test"] = {"bilibili": os.path.join(WS, "sessions", "s20261125-test", "bilibili_records.csv")}
d = c.post("/api/admin/delete", json={"kind": "session", "id": "s20261125-test"}).get_json()
check("会话删除成功", d["ok"] and d["removed"], d)
check("目录已不存在", not os.path.isdir(os.path.join(WS, "sessions", "s20261125-test")))
check("内存数据源表已摘除", "s20261125-test" not in A.SAMPLE_BY_SID)

print("\n[5] 删除缓存：只允许 WORKSPACE 根里的文件名")
d = c.post("/api/admin/delete", json={"kind": "cache", "id": "hunt_seen.json"}).get_json()
check("缓存删除成功", d["ok"] and d["removed"] == ["hunt_seen.json"], d)
d = c.post("/api/admin/delete", json={"kind": "cache", "id": "..\\evil.txt"}).get_json()
check("缓存路径穿越被拦（没有真删外面文件）", d.get("ok") is True and not d.get("removed"), d)

print("\n[6] 未知类型 / 日志接口")
r = c.post("/api/admin/delete", json={"kind": "bogus", "id": "x"})
check("未知类型 400", r.status_code == 400, r.status_code)
d = c.get("/api/admin/log?lines=50").get_json()
check("日志接口不炸（可能没日志文件）", d.get("ok") in (True, False) and "path" in d, d)

print("\n" + "=" * 60)
if FAIL:
    print(f"❌ {FAIL} 项失败")
    sys.exit(1)
print(f"管理页全链路通过：{PASS} PASS / 0 FAIL")
