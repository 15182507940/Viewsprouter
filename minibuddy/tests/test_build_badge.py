# -*- coding: utf-8 -*-
"""构建版本标记 + 首页禁缓存回归测试。

背景：界面里原本没有任何版本信息，新旧页面长得一模一样；首页 HTML 又没加
no-cache，浏览器一直用缓存的旧页面 —— 用户换了新 exe 也看不到改动，反复
反馈「没改」。这两项就是根因，必须守住。
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["MOCK_MODE"] = "true"
import app as A  # noqa: E402

PASS = [0]
FAIL = []


def check(name, cond, extra=""):
    if cond:
        PASS[0] += 1
        print("  OK  " + name)
    else:
        FAIL.append(name)
        print("  FAIL " + name + "  " + str(extra)[:200])


c = A.app.test_client()

print("\n[1] 首页注入构建版本 + 禁缓存")
r = c.get("/")
h = r.get_data(as_text=True)
check("首页 200", r.status_code == 200, r.status_code)
check("占位符已全部替换", "__BUILD_LABEL__" not in h and "__BUILD_STAMP__" not in h)
check("顶栏有版本徽标", 'id="buildBadge"' in h)
# 构建戳按源码 mtime 生成，改代码后日期会变；断言「任意合法日期」而非写死某天
check("徽标含「构建」二字与日期", "构建" in h and bool(re.search(r"\d{2}-\d{2}", h)),
      [x.strip() for x in h.splitlines() if "构建" in x][:2])
check("首页 no-store", "no-store" in (r.headers.get("Cache-Control") or ""),
      r.headers.get("Cache-Control"))
check("首页 Pragma no-cache", (r.headers.get("Pragma") or "").lower() == "no-cache")
check("静态资源版本号已注入", "?v=20" in h)
check("使用者下拉在首页", "userSelect" in h)
check("本地管理页入口在首页", "本地管理页" in h)

print("\n[2] 管理页同样禁缓存")
r2 = c.get("/admin")
check("管理页 200", r2.status_code == 200, r2.status_code)
check("管理页 no-store", "no-store" in (r2.headers.get("Cache-Control") or ""))

print("\n[3] /api/build-info 自证接口（锁死态也放行）")
r3 = c.get("/api/build-info")
d = r3.get_json() or {}
check("接口 200", r3.status_code == 200, r3.status_code)
check("ok=true", d.get("ok") is True)
check("build 为 14 位时间戳", len(str(d.get("build", ""))) == 14, d.get("build"))
check("有可读构建时间", "2026-" in str(d.get("build_label", "")), d.get("build_label"))
check("功能清单 >= 10 项", len(d.get("features") or []) >= 10, len(d.get("features") or []))
check("清单含使用者管理", any("使用者" in x for x in d.get("features") or []))
check("清单含队友 7 项痕迹", any("心跳" in x for x in d.get("features") or []))

# 模拟无钥匙锁死态：本机可能装了真实钥匙，得把 ai_ready 一起模拟掉，
# 否则 _lock_gate 里 `ai_ready() or MOCK_MODE` 依然放行。
A.MOCK_MODE = False
_orig_ready = A.ai_ready
A.ai_ready = lambda: False
r4 = c.get("/api/build-info")
check("锁死态 build-info 仍 200（可自证）", r4.status_code == 200, r4.status_code)
r5 = c.get("/api/data-status")
check("锁死态普通接口仍 403", r5.status_code == 403, r5.status_code)
A.ai_ready = _orig_ready
A.MOCK_MODE = True

print("\n[4] 冻结包构建戳 = exe 落盘时间，不随启动/解压变化")
import time as _t
_src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "app.py"), encoding="utf-8").read()
check("冻结分支取 sys.executable 的 mtime",
      "getattr(sys, \"frozen\", False)" in _src
      and "os.path.getmtime(sys.executable)" in _src)
# 模拟冻结态：把 exe mtime 钉死成 2026-11-19 11:19:07，
# 反复调用 _frontend_stamp 都必须返回同一值（旧实现会取当前时间）。
_stamp_src = _src.split("def _frontend_stamp():", 1)[1].split("\ndef ", 1)[0]
_exe_ts = _t.mktime(_t.strptime("2026-11-19 11:19:07", "%Y-%m-%d %H:%M:%S"))
_ns = {"sys": type("S", (), {"frozen": True, "executable": "fake.exe"})(),
       "os": type("O", (), {"path": type("P", (), {
           "getmtime": staticmethod(lambda p: _exe_ts),
           "join": staticmethod(lambda *a: "/".join(a)),
           "listdir": staticmethod(lambda d: []),
       })})(),
       "time": _t, "P": type("PP", (), {"FRONTEND": "/none"})()}
exec("def _frontend_stamp():" + _stamp_src, _ns)
s1 = _ns["_frontend_stamp"]()
s2 = _ns["_frontend_stamp"]()
check("冻结态构建戳稳定不随调用变化", s1 == s2, (s1, s2))
check("冻结态构建戳 = exe 落盘时间而非当前时间",
      s1 == _t.strftime("%Y%m%d%H%M%S", _t.localtime(_exe_ts)), s1)

print("\n结果：%d 通过 / %d 失败" % (PASS[0], len(FAIL)))
if FAIL:
    for x in FAIL:
        print("  - " + x)
    sys.exit(1)
print("ALL PASS")
