"""离线验证 bili_live 的「页面是否真的到 B站」判定。

不需要浏览器：用一个假 client 模拟两种真实遇到的情形
  1) 新建的标签页还停在 about:blank（readyState 已经是 complete）
  2) 页面已到 bilibili.com
"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import json
import sys
import time

P = _MB
sys.path.insert(0, P)

import bili_live as bl

fails = []


def check(name, cond, extra=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" → " + str(extra)) if not cond else ""))
    if not cond:
        fails.append(name)


class FakeClient:
    """href 一开始是 about:blank，Page.navigate 之后变成 B站。"""

    def __init__(self, start="about:blank", nav_code=0, nav_delay=0):
        self.href = start
        self.nav_code = nav_code
        self.nav_delay = nav_delay
        self.nav_t = 0
        self.nav_count = 0
        self.evals = []

    def call(self, method, params=None, session=None, timeout=None):
        self.evals.append(method)
        if method == "Page.navigate":
            self.nav_count += 1
            self.nav_t = time.time()
            self.href = "https://www.bilibili.com/"
            return {"frameId": "x"}
        return {}

    def eval(self, js, session=None, await_promise=False, timeout=None):
        if js == "location.href":
            return self.href
        if js == "document.readyState":
            return "complete"          # about:blank 也是 complete（这就是原来的坑）
        if js is bl._NAV_JS:
            if self.nav_delay and time.time() - self.nav_t < self.nav_delay:
                # 页面刚到，cookie 还没被带上 → 返回"未登录"，模拟加载未完成
                return json.dumps({"code": -1, "isLogin": False, "err": "fetch failed"})
            if self.nav_code == -101:
                return json.dumps({"code": -101, "isLogin": False, "uname": ""})
            return json.dumps({"code": 0, "isLogin": True, "uname": "测试用户"})
        raise AssertionError("意外的 eval: " + js[:40])


print("1) 标签页停在 about:blank：必须靠 location.href 判断，并主动导航一次")
c = FakeClient("about:blank")
ok = bl._goto_bili(c, "s1", seconds=6)
check("判定为『已经到 B站』", ok is True)
check("触发过一次 Page.navigate", c.nav_count >= 1, c.nav_count)
check("href 变成 bilibili.com", "bilibili.com" in c.href, c.href)

print("2) 已在 B站 页面：不该再导航")
c2 = FakeClient("https://www.bilibili.com/video/BV1xx")
ok = bl._goto_bili(c2, "s2", seconds=3)
check("直接判定就绪", ok is True)
check("没有多余导航", c2.nav_count == 0, c2.nav_count)

print("3) 一直打不开（about:blank 且浏览器拒绝导航）：应判失败，不误报『未登录』")
c3 = FakeClient("about:blank")
c3.call = lambda method, params=None, session=None, timeout=None: {}   # 导航无效
ok = bl._goto_bili(c3, "s3", seconds=2)
check("返回 False", ok is False, ok)

print("4) 真实未登录（code=-101）：应拿到真答复，不当成请求失败")
c4 = FakeClient("https://www.bilibili.com/", nav_code=-101)
nav, err = bl._nav(c4, "s4")
check("识别为未登录", nav.get("isLogin") is False and nav.get("code") == -101)
check("err 为空（说明是服务器的真答复）", err == "", err)

print("5) 页面刚到、请求还没成功：重试后应拿到已登录")
c5 = FakeClient("https://www.bilibili.com/", nav_delay=1.5)
nav, err = bl._nav(c5, "s5")
check("重试后登录成功", nav.get("isLogin") is True, nav)
check("没有把『请求失败』当成『未登录』", err == "", err)

print()
if fails:
    print("失败 %d 项：%s" % (len(fails), fails))
    sys.exit(1)
print("全部通过")
