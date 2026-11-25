"""抖音实时采集的「收尾」行为测试：采完要把浏览器还回产品页。

约束（都是产品体验硬要求）：
  · 采集结束后自动切回产品页面，用户不用手动找回来；
  · 抖音标签页是我们自己开的才关，用户本来开着的绝不能关；
  · 未登录时停在抖音页（用户还要扫码），不许关也不许切走。

不需要真浏览器：用一个假的 CDP 客户端记录调用序列。
"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import json
import os
import sys

sys.path.insert(0, _MB)
import douyin_live as D

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  ✅ " if cond else "  ❌ ") + name + (f"  [{detail}]" if detail and not cond else ""))


APP_URL = "http://127.0.0.1:8000/"
DOUYIN_URL = "https://www.douyin.com/"


class FakeClient:
    """记录调用顺序的假 CDP 客户端。"""

    def __init__(self, pages, collect_result):
        self.pages = list(pages)
        self.collect_result = collect_result
        self.calls = []

    def call(self, method, params=None, session_id=None, timeout=45):
        self.calls.append((method, params or {}, session_id))
        if method == "Target.getTargets":
            return {"targetInfos": list(self.pages)}
        if method == "Target.createTarget":
            self.pages.append({"type": "page", "url": DOUYIN_URL, "targetId": "T_new"})
            return {"targetId": "T_new"}
        if method == "Target.attachToTarget":
            return {"sessionId": "S_" + str(params["targetId"])}
        if method == "Target.closeTarget":
            self.pages = [p for p in self.pages if p["targetId"] != params["targetId"]]
            return {}
        return {}

    def eval(self, expression, session_id=None, await_promise=False, timeout=90):
        if expression == "location.href":
            return DOUYIN_URL
        if expression.strip().startswith("("):
            return self.collect_result
        return "true"

    def close(self):
        pass

    # ---- 断言辅助
    def methods(self):
        return [c[0] for c in self.calls]

    def find(self, method):
        return [c for c in self.calls if c[0] == method]


class FakeTime:
    def sleep(self, _s):
        pass

    def __getattr__(self, name):
        # douyin_live 后来加了耗时统计（t_collect0 = time.time()），
        # 桩没跟上就 AttributeError。其余属性一律透传真 time 模块。
        return getattr(__import__("time"), name)


def patch(client):
    D.time = FakeTime()
    D.get_client = lambda browser_id=None: (
        client, {"id": "edge", "label": "Edge"}, {"url": "ws://127.0.0.1:9222/devtools/browser/x", "port": 9222},
        None, {})


OK_PAYLOAD = json.dumps({
    "records": {"watch_history": [{"id": "1", "title": "t"}], "liked_videos": [], "favorite_videos": []},
    "counts": {"history": 1, "liked": 0, "favorite": 0},
})
NEED_LOGIN_PAYLOAD = json.dumps({"need_login": True, "url": DOUYIN_URL})


def main():
    print("\n[1] 自己新开抖音标签页 → 采完关掉它，并切回产品页")
    c = FakeClient([{"type": "page", "url": APP_URL, "targetId": "APP"}], OK_PAYLOAD)
    patch(c)
    data, err, info = D.collect()
    check("采集成功", err is None and data and info["counts"]["history"] == 1, str(err))
    check("新建了抖音标签页", len(c.find("Target.createTarget")) == 1)
    closed = c.find("Target.closeTarget")
    check("采完关掉自己开的标签页", len(closed) == 1 and closed[0][1]["targetId"] == "T_new",
          str(closed))
    front = c.find("Page.bringToFront")
    # 11 月改版后有两次切回：登录确认后先切一次（后台拉数据不抢视线），
    # 收尾再切一次。断言改成「最后一次切回的是产品页」。
    check("最后切回的是产品页", bool(front) and front[-1][2] == "S_APP", str(front))
    check("没关用户自己的页面", all(x[1].get("targetId") != "APP" for x in closed))
    # 收尾顺序：detach（采数会话）→ 关标签 → 切回产品页。中间那次「后台拉取前
    # 先切回产品页」不参与这条顺序，所以用最后一次 bringToFront 来比。
    _ms = c.methods()
    _i_close = _ms.index("Target.closeTarget")
    _i_front_last = len(_ms) - 1 - _ms[::-1].index("Page.bringToFront")
    _detached_before_close = any(i < _i_close for i, m in enumerate(_ms)
                                 if m == "Target.detachFromTarget")
    check("收尾顺序：先 detach 再关标签再切回",
          _detached_before_close and _i_front_last > _i_close, str(_ms))

    print("\n[2] 复用用户已经开着的抖音页 → 不关，但同样切回产品页")
    c = FakeClient([{"type": "page", "url": APP_URL, "targetId": "APP"},
                    {"type": "page", "url": DOUYIN_URL, "targetId": "T_user"}], OK_PAYLOAD)
    patch(c)
    data, err, _ = D.collect()
    check("采集成功", err is None and data, str(err))
    check("没有新建标签页", not c.find("Target.createTarget"))
    check("没有关任何标签页", not c.find("Target.closeTarget"), str(c.find("Target.closeTarget")))
    check("仍然切回产品页", bool(c.find("Page.bringToFront")) and
          c.find("Page.bringToFront")[-1][2] == "S_APP", str(c.find("Page.bringToFront")))

    print("\n[3] 未登录 → 留着标签页并把抖音推到前台（用户要扫码）")
    c = FakeClient([{"type": "page", "url": APP_URL, "targetId": "APP"}], NEED_LOGIN_PAYLOAD)
    patch(c)
    data, err, info = D.collect()
    check("报未登录", err is not None and info.get("need_login") is True, str(err))
    check("标签页留着（用户要扫码）", not c.find("Target.closeTarget"))
    # 11 月改版：need_login 会 _show_tab 把抖音页推到前台——用户得看得见二维码。
    front = c.find("Page.bringToFront")
    check("抖音页被推到前台（扫码要看得见）",
          bool(front) and front[-1][2] not in ("S_APP", None), str(front))

    print("\n[4] 找不到产品页时也不能报错")
    c = FakeClient([{"type": "page", "url": "https://www.bing.com/", "targetId": "P1"}], OK_PAYLOAD)
    patch(c)
    data, err, _ = D.collect()
    check("采集照样成功", err is None and data, str(err))
    check("没有乱切页面", not c.find("Page.bringToFront"))
    check("自己开的标签页还是关掉了", len(c.find("Target.closeTarget")) == 1)

    print("\n===== 结果：%d 通过，%d 失败 =====" % (len(PASS), len(FAIL)))
    if FAIL:
        print("失败：" + "、".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
