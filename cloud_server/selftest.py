# -*- coding: utf-8 -*-
"""云端台账服务自测：在进程内起服务线程，走真实 HTTP，验证全链路 + 隐私硬拦。

运行： python cloud_server/selftest.py
"""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

_db = os.path.join(tempfile.gettempdir(), "vp-roster-selftest-%d.db" % time.time())
os.environ["VP_DB"] = _db
os.environ["VP_ADMIN_KEY"] = "selftest-admin"
os.environ["VP_INVITE_CODE"] = "selftest-invite"

import server  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

PORT = 8099
BASE = "http://127.0.0.1:%d" % PORT
srv = ThreadingHTTPServer(("127.0.0.1", PORT), server.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(0.3)

PASS, FAIL = [0], []


def check(name, cond, extra=""):
    if cond:
        PASS[0] += 1
        print("  OK  " + name)
    else:
        FAIL.append(name)
        print("  FAIL " + name + "  " + str(extra)[:200])


def req(path, body=None):
    url = BASE + path
    if body is None:
        r = urllib.request.Request(url)
    else:
        r = urllib.request.Request(
            url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=4) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))
    except Exception as e:
        return 0, {"err": str(e)}


print("\n[1] 健康检查与隐私声明")
c, d = req("/api/health")
check("health 200", c == 200, (c, d))
check("声明仅元数据", d.get("privacy") == "metadata-only")
check("管理员口令已启用", d.get("admin_enabled") is True)
c2, p = req("/api/privacy")
check("隐私接口 200", c2 == 200)
check("明确列出拒收项", len(p.get("never_accepted") or []) >= 5)

print("\n[2] 登记（只准元数据）")
good = {"invite": "selftest-invite", "name": "测试同学甲", "machine": "PC-01",
        "version": "1.3", "build": "20261125181232", "platform": "Windows", "reports": 2}
c, reg = req("/api/register", good)
check("登记 200", c == 200, (c, reg))
check("返回 uid/token", bool(reg.get("uid")) and bool(reg.get("token")))

print("\n[3] 隐私硬拦：任何内容类字段整单拒绝")
for evil in ({"invite": "selftest-invite", "name": "坏人",
              "records": [{"title": "我看过的视频"}]},
             {"invite": "selftest-invite", "name": "坏人", "csv_text": "a,b,c"},
             {"invite": "selftest-invite", "name": "坏人", "report_html": "<html>"},
             {"invite": "selftest-invite", "name": "坏人", "author": "某UP主"}):
    c, d = req("/api/register", evil)
    check("拒收 " + [k for k in evil if k not in good][0], c == 400, (c, d))

print("\n[4] 字段白名单 / 邀请码 / 昵称校验")
c, d = req("/api/register", {"invite": "bad", "name": "X"})
check("邀请码错误 403", c == 403, (c, d))
c, d = req("/api/register", {"invite": "selftest-invite", "name": ""})
check("空昵称 400", c == 400, (c, d))
c, d = req("/api/register", dict(good, extra_field="x"))
check("多余字段 400", c == 400, (c, d))

print("\n[5] 心跳上报（报告数只能增不能减）")
c, d = req("/api/beat", {"uid": reg["uid"], "token": reg["token"],
                         "version": "1.3", "build": "20261125181232", "reports": 5})
check("心跳 200", c == 200, (c, d))
c, d = req("/api/beat", {"uid": reg["uid"], "token": "wrong", "reports": 9})
check("假 token 401", c == 401, (c, d))
c, d = req("/api/beat", {"uid": reg["uid"], "token": reg["token"],
                         "name": "夹带字段"})
check("心跳夹带字段 400", c == 400, (c, d))
c, d = req("/api/beat", {"uid": reg["uid"], "token": reg["token"], "reports": 1})
check("低报告数心跳 200（不回退）", c == 200, (c, d))

print("\n[6] 管理员拉名单")
c, d = req("/api/roster?key=selftest-admin")
check("名单 200", c == 200, (c, d))
check("1 位测试者", d.get("count") == 1, d.get("count"))
t = (d.get("testers") or [{}])[0]
check("昵称正确", t.get("name") == "测试同学甲", t.get("name"))
check("报告数停在 5", t.get("reports") == 5, t.get("reports"))
check("心跳累计 2", t.get("beats") == 2, t.get("beats"))
check("在线判定", t.get("online") is True)
check("名单不含 token", "token" not in t)
c, d = req("/api/roster?key=wrong")
check("错口令 403", c == 403, (c, d))

print("\n[6b] 脱敏摘要（给主界面下拉）")
c, d = req("/api/peers")
check("摘要 200", c == 200, (c, d))
check("有测试者", len(d.get("peers") or []) == 1, d)
p = (d.get("peers") or [{}])[0]
check("含昵称与在线", p.get("name") == "测试同学甲" and "online" in p, p)
check("不含 uid/token/机器名", all(k not in p for k in ("uid", "token", "machine")), p)

print("\n[6c] 管理员移除误登记")
c, d = req("/api/remove", {"uid": reg["uid"], "admin_key": "wrong"})
check("错口令不能删", c == 403, (c, d))
c, d = req("/api/remove", {"uid": reg["uid"], "admin_key": "selftest-admin"})
check("正确口令可删", c == 200 and d.get("removed") == 1, (c, d))
c, d = req("/api/roster?key=selftest-admin")
check("名单已清空", d.get("count") == 0, d.get("count"))

print("\n[7] 看板页面")
try:
    with urllib.request.urlopen(BASE + "/", timeout=4) as resp:
        html = resp.read().decode("utf-8")
    check("看板 200", resp.status == 200)
    check("含隐私边界说明", "隐私边界" in html and "拒收" in html)
except Exception as e:
    check("看板 200", False, e)

srv.shutdown()
try:
    os.remove(_db)
except Exception:
    pass
print("\n结果：%d 通过 / %d 失败" % (PASS[0], len(FAIL)))
if FAIL:
    for x in FAIL:
        print("  - " + x)
    sys.exit(1)
print("ALL PASS")
