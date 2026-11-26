# -*- coding: utf-8 -*-
"""团队测试台账端到端回归（本机侧 + 云端服务，全在进程内，不发外网）。

覆盖：未启用静默降级 / 登记 / 心跳 / 名单 / 主界面下拉合并 /
      门禁 403 / 隐私字段白名单 / 断网降级 / 口令不落盘。
"""
import json
import os
import sys
import tempfile
import threading
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_MB = os.path.dirname(_HERE)
_ROOT = os.path.dirname(_MB)
sys.path.insert(0, _MB)
sys.path.insert(0, os.path.join(_ROOT, "cloud_server"))

# 用临时工作区，绝不碰真实数据
_WS = os.path.join(tempfile.gettempdir(), "vp-team-test-%d" % time.time())
os.makedirs(_WS, exist_ok=True)
os.environ["MINIBUDDY_WORKSPACE"] = _WS
os.environ["MOCK_MODE"] = "true"
os.environ["VP_DB"] = os.path.join(_WS, "roster.db")
os.environ["VP_ADMIN_KEY"] = "team-admin"
os.environ["VP_INVITE_CODE"] = "team-invite"

import server as S  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

_PORT = 8098
_srv = ThreadingHTTPServer(("127.0.0.1", _PORT), S.Handler)
threading.Thread(target=_srv.serve_forever, daemon=True).start()
time.sleep(0.25)
os.environ["VP_CLOUD_URL"] = "http://127.0.0.1:%d" % _PORT

import app as A  # noqa: E402
import cloud_team as C  # noqa: E402

PASS, FAIL = [0], []


def check(name, cond, extra=""):
    if cond:
        PASS[0] += 1
        print("  OK  " + name)
    else:
        FAIL.append(name)
        print("  FAIL " + name + "  " + str(extra)[:220])


c = A.app.test_client()

print("\n[1] 启用态：状态与登记")
st = c.get("/api/team/status").get_json()
check("云端已启用", st["enabled"] is True, st)
check("云端可达", st["cloud_ok"] is True, st)
check("初始未登记", st["registered"] is False, st)
r = c.post("/api/team/register", json={"name": "测试同学甲", "invite": "team-invite"}).get_json()
check("登记成功", r.get("ok") is True, r)
# 11-26：昵称自动加 4 位机器区分码（如「测试同学甲6974」），
# 避免两个同名测试者在名单里分不清——断言前缀而非全等。
check("返回昵称（带机器码）", str(r.get("name", "")).startswith("测试同学甲")
      and len(r.get("name", "")) <= 24, r)
st2 = c.get("/api/team/status").get_json()
check("登记后状态更新", st2["registered"] is True
      and str(st2.get("name", "")).startswith("测试同学甲"), st2)

print("\n[2] 主界面下拉合并云端测试者（只读）")
u = c.get("/api/users").get_json()
check("cloud_enabled=true", u.get("cloud_enabled") is True, u)
check("peers 含刚登记的人", any(str(p["name"]).startswith("测试同学甲")
                          for p in u.get("peers") or []), u.get("peers"))
check("peers 不含敏感字段", all(
    k not in (u.get("peers") or [{}])[0] for k in ("uid", "token", "machine")), u.get("peers"))
check("本机档案仍在", len(u.get("users") or []) >= 1, u.get("users"))

print("\n[3] 管理员拉名单（口令只在请求里）")
bad = c.post("/api/team/roster", json={"admin_key": "wrong"}).get_json()
check("错口令被拒", bad.get("ok") is False, bad)
good = c.post("/api/team/roster", json={"admin_key": "team-admin"}).get_json()
check("正确口令 200", good.get("ok") is True, good)
check("名单含测试者", good.get("count") >= 1, good)
check("名单不含 token", all("token" not in t for t in good.get("testers") or []))
_idf = os.path.join(A.WORKSPACE, C._IDENTITY_FILE)
ident = json.load(open(_idf, encoding="utf-8"))
check("本机身份存了 uid/token", bool(ident.get("uid") and ident.get("token")))
check("管理员口令未落盘", "team-admin" not in json.dumps(ident))
check("工作区文件无口令", all(
    "team-admin" not in open(os.path.join(A.WORKSPACE, f), encoding="utf-8", errors="replace").read()
    for f in os.listdir(A.WORKSPACE) if os.path.isfile(os.path.join(A.WORKSPACE, f))))

print("\n[4] 心跳与报告数")
c.post("/api/team/beat")
time.sleep(0.4)
g2 = c.post("/api/team/roster", json={"admin_key": "team-admin"}).get_json()
check("心跳记录到云端", (g2["testers"][0].get("beats") or 0) >= 1, g2["testers"][0])

print("\n[5] 隐私：客户端只发白名单字段")
meta = C._meta(A.WORKSPACE, "20261125181232", "1.3")
check("元数据仅 5 项", set(meta) == {"version", "build", "machine", "platform", "reports"}, meta)
check("无观看记录字段", not any(k in meta for k in ("rows", "titles", "records", "csv", "content")))

print("\n[6] 退出台账")
c.post("/api/team/unregister")
check("身份文件已删", not os.path.exists(_idf))
check("状态回到未登记", c.get("/api/team/status").get_json()["registered"] is False)

print("\n[7] 断网静默降级")
os.environ["VP_CLOUD_URL"] = "http://127.0.0.1:1"
st3 = c.get("/api/team/status").get_json()
check("云端不可达但不报错", st3["enabled"] is True and st3["cloud_ok"] is False, st3)
check("下拉仍能返回（peers 空）", c.get("/api/users").get_json().get("peers") == [])
check("名单接口优雅失败", c.post("/api/team/roster", json={"admin_key": "x"}).get_json().get("ok") is False)
os.environ["VP_CLOUD_URL"] = "http://127.0.0.1:%d" % _PORT

print("\n[8] 门禁：未解锁 403")
A.MOCK_MODE = False
_orig = A.ai_ready
A.ai_ready = lambda: False
check("台账状态 403", c.get("/api/team/status").status_code == 403)
check("登记 403", c.post("/api/team/register", json={"name": "X"}).status_code == 403)
check("名单 403", c.post("/api/team/roster", json={"admin_key": "x"}).status_code == 403)
A.ai_ready = _orig
A.MOCK_MODE = True

_srv.shutdown()
print("\n结果：%d 通过 / %d 失败" % (PASS[0], len(FAIL)))
if FAIL:
    for x in FAIL:
        print("  - " + x)
    sys.exit(1)
print("ALL PASS")
