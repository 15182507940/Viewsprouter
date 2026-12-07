"""回归：两条「永远 0%、界面像卡死」的成因都得堵住。

背景（12-08 实测）：桌面上那一版 exe 点「发送」后进度条永远 0%、只显示
「任务已提交，等第一步结果…」。后端日志里其实有异常，但前端收不到任何事件：

    Exception in thread Thread-182:
    ... File "agent\\llm.py", line 46, in __init__
    TypeError: __init__() got an unexpected keyword argument 'proxies'

两件事必须同时成立才不会「假卡死」，各测一条：

[1] 建客户端这一步要能自愈：openai<1.36 内部会调 httpx.Client(proxies=...)，
    而 httpx>=0.28 删了这个参数。这里用假的 OpenAI 复现同样的 TypeError，
    断言 LLM 会自己造 httpx.Client 传进去，而不是把异常抛出去。
[2] run_agent 必须兜底：前置步骤（建 LLM / 装配工具）抛错时，
    后台线程要往队列里推一个 failed 事件，让界面当场说明原因。
[3] 启动自检（probe_llm）必须是真构造，不能只看有没有钥匙。
[4] 连接类失败要自动改走 IPv4：12-08 又碰到一版「发送即失败」，日志里是
    APIConnectionError('Connection error.')，真实原因是 api.deepseek.com 的
    IPv6 线路 TLS 握手一律 EOF（TCP 通、握手断），curl 因为有 happy-eyeballs
    自动落回 IPv4 才连得上。超时则不算连接错，不许拿换线路去掩盖。
"""
import os
import queue
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("MOCK_MODE", "true")

import agent.llm as llm_mod  # noqa: E402


def main():
    ok = 0
    fail = 0

    def check(name, cond, extra=""):
        nonlocal ok, fail
        if cond:
            ok += 1
            print("  [ok] %s" % name)
        else:
            fail += 1
            print("  [FAIL] %s %s" % (name, extra))

    print("[1] openai × httpx 版本冲突时降级")
    seen = []

    class FakeOpenAI:
        """冒充老版 openai：不传 http_client 就抛 proxies 的 TypeError。"""

        def __init__(self, **kw):
            seen.append(kw)
            if "http_client" not in kw:
                raise TypeError(
                    "BaseClient.__init__() got an unexpected keyword argument 'proxies'")

    orig_cls = llm_mod._openai_class
    llm_mod._openai_class = lambda: FakeOpenAI
    try:
        llm = llm_mod.LLM(api_key="sk-test", base_url="https://example.gateway/v1")
        check("默认就自带 http_client，根本走不到 proxies 分支",
              len(seen) == 1 and seen[0].get("http_client") is not None, str(len(seen)))
        # 退回系统解析时不传 http_client → 老版 openai 会抛 TypeError，必须自愈
        seen.clear()
        llm._conn_mode = "auto"
        llm.client = llm._build_client()
        check("构造没有把 TypeError 抛出去", True)
        check("第一次走默认构造、第二次补上 http_client", len(seen) == 2, str(len(seen)))
        check("降级时传了 http_client", seen[-1].get("http_client") is not None)
        check("key/base_url 仍然透传",
              seen[-1].get("api_key") == "sk-test"
              and seen[-1].get("base_url") == "https://example.gateway/v1")
        check("第三方网关超时放宽到 240s", llm.timeout == 240.0, str(llm.timeout))

        # 非 proxies 的 TypeError 必须原样抛出，不能拿 http_client 掩盖真 bug
        class BadOpenAI:
            def __init__(self, **kw):
                raise TypeError("unexpected keyword argument 'max_retries'")

        llm_mod._openai_class = lambda: BadOpenAI
        raised = ""
        try:
            llm_mod.LLM(api_key="sk-test", base_url="https://example.gateway/v1")
        except TypeError as e:
            raised = str(e)
        check("其他 TypeError 不被吞掉", "max_retries" in raised, raised)
    finally:
        llm_mod._openai_class = orig_cls

    print("[2] run_agent 前置异常必须推 failed")
    import app as app_mod  # noqa: E402

    orig_impl = app_mod._run_agent_impl

    def boom(*a, **k):
        raise RuntimeError("模拟：建 LLM 时挂掉")

    app_mod._run_agent_impl = boom
    try:
        q = queue.Queue()
        app_mod.run_agent("t-regress", "测试", "", "", q)
        events = []
        while not q.empty():
            events.append(q.get())
        kinds = [e[0] for e in events]
        check("队列里收到了 failed", "failed" in kinds, str(kinds))
        msg = ""
        for kind, payload in events:
            if kind == "failed":
                msg = (payload or {}).get("message", "")
        check("failed 里带异常类型", "RuntimeError" in msg, msg)
        check("failed 里提示可继续", "示例数据" in msg or "截图" in msg, msg)
        check("没有残留 agent 事件", "agent" not in kinds, str(kinds))
    finally:
        app_mod._run_agent_impl = orig_impl

    print("[3] ai_ready 必须是真探针，不能再是「有钥匙就算就绪」")
    orig_mock = app_mod.MOCK_MODE
    orig_key = app_mod.api_key
    orig_build = app_mod.build_llm
    app_mod.MOCK_MODE = False
    app_mod.api_key = lambda: "sk-fake-for-test"
    calls = {"n": 0}

    def bad_build(model=None):
        calls["n"] += 1
        raise TypeError("BaseClient.__init__() got an unexpected keyword argument 'proxies'")

    app_mod.build_llm = bad_build
    try:
        ok1, why1 = app_mod.probe_llm(force=True)
        check("构造失败时 ai_ready 为 False", ok1 is False)
        check("失败原因里带异常类型", "TypeError" in why1, why1)
        check("ai_ready() 读到同一结论", app_mod.ai_ready() is False)
        check("结论有缓存、不重复构造", calls["n"] == 1, str(calls["n"]))
        app_mod.probe_llm(force=True)
        check("force=True 会重测", calls["n"] == 2, str(calls["n"]))

        def good_build(model=None):
            calls["n"] += 1
            return object()

        app_mod.build_llm = good_build
        ok2, why2 = app_mod.probe_llm(force=True)
        check("构造成功后 ai_ready 为 True", ok2 is True and why2 == "", why2)

        app_mod.api_key = lambda: ""
        ok3, why3 = app_mod.probe_llm(force=True)
        check("没钥匙时不再调用 build_llm", ok3 is False and "钥匙" in why3, why3)
    finally:
        app_mod.MOCK_MODE = orig_mock
        app_mod.api_key = orig_key
        app_mod.build_llm = orig_build
        app_mod.probe_llm(force=True)

    print("[4] 线路选择：默认 IPv4，连不上才退回系统解析（12-08 实测 IPv6 TLS 被掐）")

    class ConnErr(Exception):
        pass

    class TimeoutErr(Exception):
        pass

    built_modes = []
    built_clients = []
    calls_list = []
    orig_openai_cls = llm_mod._openai_class
    orig_build_client = llm_mod.LLM._build_client

    def make_completions(ipv4, broken):
        class FakeCompletions:
            def create(self, **kw):
                calls_list.append({"ipv4": ipv4})
                if broken == "timeout":
                    raise TimeoutErr("Request timed out.")
                if broken == "both":
                    raise ConnErr("Connection error.")
                if broken == "ipv4" and ipv4:
                    raise ConnErr("Connection error.")
                return types.SimpleNamespace(choices=[types.SimpleNamespace(
                    message=types.SimpleNamespace(content="收到", tool_calls=None))])
        return FakeCompletions()

    def make_client(ipv4, broken):
        class FakeClient:
            def __init__(self):
                self.chat = types.SimpleNamespace(completions=make_completions(ipv4, broken))

            def close(self):
                self.closed = True
        return FakeClient()

    broken_now = {"mode": "ipv4"}   # 当前「坏掉」的那条线路

    def fake_build_client(self, mode=None):
        mode = mode or self._conn_mode
        ipv4 = (mode == "ipv4")
        built_modes.append(mode)
        c = make_client(ipv4, broken_now["mode"])
        built_clients.append(c)
        return c

    llm_mod._openai_class = lambda: object          # 不真导入 openai
    llm_mod.LLM._build_client = fake_build_client
    try:
        # (a) 默认 IPv4，正常情况下一步到位
        broken_now["mode"] = "none"
        llm_ok = llm_mod.LLM(api_key="sk-test", base_url="https://api.deepseek.com")
        check("初始线路是 IPv4", built_modes == ["ipv4"], str(built_modes))
        before = len(calls_list)
        r0 = llm_ok.chat([{"role": "user", "content": "只回两个字：收到"}])
        check("IPv4 正常时不换线路", built_modes == ["ipv4"], str(built_modes))
        check("IPv4 正常时只调一次", len(calls_list) - before == 1, str(len(calls_list) - before))
        check("正常路径拿到结果", r0.get("content") == "收到", str(r0.get("content"))[:40])

        # (b) IPv4 这条路不通 → 自动退回系统解析（含 IPv6），本次请求仍然成功
        broken_now["mode"] = "ipv4"
        built_modes.clear()
        built_clients.clear()
        calls_list.clear()
        llm2 = llm_mod.LLM(api_key="sk-test", base_url="https://api.deepseek.com")
        r = llm2.chat([{"role": "user", "content": "只回两个字：收到"}])
        check("IPv4 失败后本次请求仍拿到结果", r.get("content") == "收到", str(r.get("content"))[:40])
        check("失败一次后退回系统解析", built_modes == ["ipv4", "auto"], str(built_modes))
        check("旧客户端被关掉", getattr(built_clients[0], "closed", False) is True)
        check("换线路只许发生一次", llm2._conn_switches == 1, str(llm2._conn_switches))

        before = len(calls_list)
        llm2.chat([{"role": "user", "content": "再来一次"}])
        check("第二次请求不再重建客户端", built_modes == ["ipv4", "auto"], str(built_modes))
        check("第二次请求只有 1 次调用", len(calls_list) - before == 1, str(len(calls_list) - before))
        check("第二次调用跑在系统解析客户端上", calls_list[-1]["ipv4"] is False)

        # (c) 两条都坏 → 抛原始错误，不再无限换线路
        broken_now["mode"] = "both"
        built_modes.clear()
        calls_list.clear()
        llm_bad = llm_mod.LLM(api_key="sk-test", base_url="https://api.deepseek.com")
        raised = ""
        try:
            llm_bad.chat([{"role": "user", "content": "x"}])
        except Exception as e:
            raised = str(e)
        check("两条线路都失败时抛出错误", "Connection error." in raised, raised)
        check("只换一次线路就停手", len(built_modes) == 2, str(built_modes))

        # (d) 超时不算连接错：换线路救不了，不许掩盖真正原因
        broken_now["mode"] = "timeout"
        built_modes.clear()
        llm3 = llm_mod.LLM(api_key="sk-test", base_url="https://api.deepseek.com")
        raised = ""
        try:
            llm3.chat([{"role": "user", "content": "x"}])
        except TimeoutErr as e:
            raised = str(e)
        check("超时异常原样抛出", "timed out" in raised, raised)
        check("超时不触发换线路", built_modes == ["ipv4"], str(built_modes))

        check("_is_conn_error 认连接错",
              llm_mod.LLM._is_conn_error(ConnErr("Connection error.")) is True)
        check("_is_conn_error 不认超时",
              llm_mod.LLM._is_conn_error(TimeoutErr("Request timed out.")) is False)

        # (e) 真造两种传输，确认 IPv4 那条的 local_address 确实是 0.0.0.0
        real = llm_ok._http_client(ipv4_only=True)
        pool = getattr(getattr(real, "_transport", None), "_pool", None)
        check("IPv4 传输的 local_address 是 0.0.0.0",
              getattr(pool, "_local_address", "") == "0.0.0.0",
              str(getattr(pool, "_local_address", "<none>")))
        check("client 的 connect 超时压到 8 秒", real.timeout.connect == 8.0, str(real.timeout))
        real.close()
        auto = llm_ok._http_client(ipv4_only=False)
        check("系统解析那条不限地址",
              getattr(getattr(getattr(auto, "_transport", None), "_pool", None),
                      "_local_address", None) in (None, ""))
        auto.close()

        # (f) 请求级超时对象必须带 connect=8，否则 IPv6 卡住会静默等好几分钟
        check("请求级超时的 connect=8", llm_ok._req_timeout.connect == 8.0, str(llm_ok._req_timeout))
        check("请求级超时的 read=整体超时",
              llm_ok._req_timeout.read == llm_ok.timeout, str(llm_ok._req_timeout))
    finally:
        llm_mod._openai_class = orig_openai_cls
        llm_mod.LLM._build_client = orig_build_client

    print("\n结果：%d 通过 / %d 失败" % (ok, fail))
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
