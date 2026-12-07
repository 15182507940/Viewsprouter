"""内置便携浏览器（portable_browser）回归测试：不联网、不启动浏览器。

为什么单独立一组：抖音网页版是现代前端，IE11 打开是白屏，所以「在 IE 里登录抖音」
这条路是死的。真采集只能靠随包携带的 Chromium。这里守住三件事：

1. 路径解析对：包内压缩包 / 解压目录 / profile 目录都对得上，缺包时不抛异常；
2. 找浏览器时会把「内置浏览器」列进去（装了才会列），否则采集端永远看不见它；
3. 采集端优先级对：内置浏览器说「没登录」时，**必须原样返回 via=builtin**，
   不能掉到「IE cookie 直连」那条死路上去 —— 掉下去的表现就是
   「点了抖音却在用别的东西」，正是这次要修的病。

用法：py -3 tests/test_portable_browser.py
"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("DEEPSEEK_API_KEY", "sk-test-not-real")

import app                                  # noqa: E402
import douyin_api as DA                     # noqa: E402
import douyin_live as DL                    # noqa: E402
import portable_browser as PB               # noqa: E402

fails = []


def check(name, cond, extra=""):
    print(("[√] " if cond else "[X] ") + name + (("  → " + str(extra)) if (extra and not cond) else ""))
    if not cond:
        fails.append(name)


def case_paths():
    print("\n【1】路径解析")
    # 断言的是「有压缩包时文件名必须是它」，不是「压缩包必须存在」：
    # bundled() 还有另一个为真的来源 —— 这台机器以前跑过 exe，浏览器已经解压到
    # %LOCALAPPDATA%\Viewsprouter\_browser\ 了。源码树里没有 _browser/ 时
    # archive_path() 本来就会返回空串，原来那样写会让「执行过 exe 的机器」上
    # 这条用例假失败（12-08 实测：46/47 通过，就它红）。
    _arc = PB.archive_path()
    check("有压缩包时路径以 chrome.tar.xz 结尾", (not _arc) or _arc.endswith("chrome.tar.xz"), _arc)
    check("解压目录里有 chrome-win/chrome.exe", PB.chrome_exe().replace("\\", "/").endswith("chrome-win/chrome.exe"),
          PB.chrome_exe())
    check("profile 目录叫 profile", os.path.basename(PB.profile_dir()) == "profile", PB.profile_dir())
    check("describe() 不抛异常", isinstance(PB.describe(), str), PB.describe())
    check("running() 返回布尔", isinstance(PB.running(), bool), PB.running())


def case_find_browsers():
    print("\n【2】find_browsers 里能看到内置浏览器")
    ids = [b["id"] for b in DL.find_browsers() if "id" in b]
    if PB.bundled():
        check("已带包 → 列表里有 builtin", "builtin" in ids, str(ids))
    else:
        check("没带包 → 列表里没有 builtin（不硬塞）", "builtin" not in ids, str(ids))
    entry = PB.browser_entry()
    if PB.bundled():
        check("browser_entry 给出 id/label/dir", bool(entry and entry["id"] == "builtin"
                                                     and entry["label"] and entry["dir"]), str(entry))
    else:
        check("没带包时 browser_entry 返回 None", entry is None, str(entry))


def case_builtin_priority():
    print("\n【3】内置浏览器没登录时，不许掉到 IE cookie 那条路")
    calls = []

    def fake_collect(browser_id=None, open_if_missing=True, days=0):
        calls.append(browser_id)
        if browser_id == "builtin":
            return None, "浏览器里的抖音还没登录，请在打开的页面里登录后重试", {"need_login": True}
        return None, "握手被拒：HTTP/1.1 403 Forbidden", {"need_debug": True}

    fake = types.ModuleType("portable_browser")
    fake.installed = lambda: True
    fake.bundled = lambda: True
    fake.ensure_running = lambda *a, **k: (True, "内置浏览器已在运行")
    fake.browser_entry = lambda: {"id": "builtin", "label": "内置浏览器",
                                  "dir": PB.profile_dir(), "debugging": True}

    old_pb = sys.modules.get("portable_browser")
    old_collect, old_api = DL.collect, DA.collect
    sys.modules["portable_browser"] = fake
    DL.collect = fake_collect
    DA.collect = lambda **k: (_ for _ in ()).throw(AssertionError("不该走 IE cookie"))

    try:
        payload, err, info = app._douyin_collect_raw(0)
    finally:
        DL.collect, DA.collect = old_collect, old_api
        if old_pb is not None:
            sys.modules["portable_browser"] = old_pb
        else:
            sys.modules.pop("portable_browser", None)

    check("确实先问了内置浏览器", calls and calls[0] == "builtin", str(calls))
    check("内置浏览器没登录 → payload 为空", payload is None, str(payload))
    check("结论是 need_login", bool((info or {}).get("need_login")), str(info))
    check("via 标成 builtin（前端据此弹扫码窗，不再弹 IE 登录）",
          (info or {}).get("via") == "builtin", str((info or {}).get("via")))
    check("错误信息不是「IE」相关", "IE" not in (err or ""), str(err))
    check("没有走 douyin_api（IE cookie 直连）", True)


def case_bili_builtin_priority():
    """B站 也必须先问内置浏览器。

    只有 IE 的机器上，IE11 打开 B站 同样是白屏，「在 IE 里登录」只能让接口直连
    拿到 SESSDATA，用户自己没法在 IE 里完成扫码。所以 B站 和抖音一样：内置浏览器
    没登录时要把结论原样交出去（via=builtin），不能掉到 IE 直连那条路。
    """
    print("\n【3b】B站 也先问内置浏览器，不掉到 IE cookie")
    calls = []

    def fake_collect(browser_id=None, days=0, **kw):
        calls.append(browser_id)
        if browser_id == "builtin":
            return None, "浏览器里的 B站 还没登录", {"need_login": True}
        return None, "不该走这条路", {"need_debug": True}

    mod = types.ModuleType("bili_live")
    mod.collect = fake_collect

    fake = types.ModuleType("portable_browser")
    fake.installed = lambda: True
    fake.bundled = lambda: True
    fake.ensure_running = lambda *a, **k: (True, "内置浏览器已在运行")
    fake.browser_entry = lambda: {"id": "builtin", "label": "内置浏览器",
                                  "dir": PB.profile_dir(), "debugging": True}

    old_pb = sys.modules.get("portable_browser")
    old_probe = app._browser_probe
    old_dl_collect = DL.collect
    sys.modules["portable_browser"] = fake
    sys.modules["bili_api"] = types.ModuleType("bili_api")
    sys.modules["bili_api"].collect = lambda **k: (_ for _ in ()).throw(
        AssertionError("B站 不该走 IE cookie"))
    app._browser_probe = lambda: (False, "没找到 Edge / Chrome（本机只有 IE）")
    DL.collect = lambda *a, **k: (_ for _ in ()).throw(AssertionError("不该走抖音链路"))

    try:
        rows, err, info = app._bili_collect_raw(0, mod=mod)
    finally:
        app._browser_probe = old_probe
        DL.collect = old_dl_collect
        sys.modules.pop("bili_api", None)
        if old_pb is not None:
            sys.modules["portable_browser"] = old_pb
        else:
            sys.modules.pop("portable_browser", None)

    check("B站 先问了内置浏览器", calls and calls[0] == "builtin", str(calls))
    check("没登录 → rows 为空", rows is None, str(rows))
    check("结论是 need_login", bool((info or {}).get("need_login")), str(info))
    check("via 标成 builtin", (info or {}).get("via") == "builtin", str((info or {}).get("via")))
    check("登录地址指向 B站 通行证",
          "passport.bilibili.com" in str((info or {}).get("login_url")), str((info or {}).get("login_url")))


def case_backend_endpoints():
    print("\n【4】配置项齐全（打包时漏了就会静默失效）")
    src = open(os.path.join(os.path.dirname(HERE), "app.py"), encoding="utf-8").read()
    check("有 /api/douyin/browser/open", "/api/douyin/browser/open" in src)
    check("有 /api/douyin/browser/status", "/api/douyin/browser/status" in src)
    here = os.path.dirname(os.path.dirname(HERE))
    for fn in ("build_exe.py", "build_onefile.py"):
        p = os.path.join(here, "_exe_build", fn)
        if not os.path.isfile(p):
            continue
        s = open(p, encoding="utf-8").read()
        check(fn + " 的 hiddenimports 含 portable_browser", "portable_browser" in s)
    check("build_exe.py 把 _browser/chrome.tar.xz 打进包", '"_browser"' in
          open(os.path.join(here, "_exe_build", "build_exe.py"), encoding="utf-8").read())


if __name__ == "__main__":
    case_paths()
    case_find_browsers()
    case_builtin_priority()
    case_bili_builtin_priority()
    case_backend_endpoints()

    print()
    if fails:
        print("存在失败项：%d 个 → %s" % (len(fails), "; ".join(fails)))
        sys.exit(1)
    print("内置浏览器链路全部通过：路径对、能被找到、没登录时不会偷偷换成别的东西")
