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

    print("\n结果：%d 通过 / %d 失败" % (ok, fail))
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
