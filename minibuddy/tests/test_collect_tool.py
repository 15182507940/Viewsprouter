"""collect_bilibili 工具的最小回归：不联网、不开浏览器，只验证「模型能自己采」。

覆盖三件事：
1. 工具被自动发现并装进主循环的 function calling 列表；
2. 采集成功 → 落 CSV → 把新路径回灌给所有读数据工具（否则「采完又读不到」）；
3. 采集失败 → 返回可执行的一句话（勾远程调试 / 去登录），而不是抛异常。

用法：py -3 tests/test_collect_tool.py
"""
import os
import sys
import tempfile
import importlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("DEEPSEEK_API_KEY", "sk-test-not-real")

import app                                    # noqa: E402
from tools.collect_bilibili import CollectBilibili   # noqa: E402

tmp = tempfile.mkdtemp(prefix="vw_collect_test_")
app.WORKSPACE = tmp
app.SAMPLES.clear()

import bili_live                              # noqa: E402
importlib.reload = lambda m: m                # 采集器内部会 reload，这里让它原样返回

ROWS = [{"title": f"视频{i}", "business": "archive", "duration": 300,
         "progress": 120, "tag_name": "知识",
         "view_at": 1763000000 + i * 3600, "is_fav": 0} for i in range(5)]


class FakeTool:
    """只需要有 default_path 属性，就是「读数据的工具」。"""
    default_path = ""


def check_registered():
    tools = app.build_tools(None, default_path="", collector=lambda days=0: {"ok": False})
    assert "collect_bilibili" in tools, "采集工具没有被自动发现"
    schema = tools["collect_bilibili"].schema()
    assert schema["function"]["name"] == "collect_bilibili"
    assert "days" in schema["function"]["parameters"]["properties"]
    print(f"1) 工具已装配：{tools['collect_bilibili'].display_name}，参数 {list(schema['function']['parameters']['properties'])}")


def check_success():
    bili_live.collect = lambda browser_id=None, days=0, **kw: (ROWS, None, {"uname": "测试号", "days": days})
    tools = {"read_records": FakeTool(), "compute_metrics": FakeTool()}
    c = app._make_agent_collector({"tools": tools})
    r = CollectBilibili(collector=c).run(days=0)
    assert r["ok"], r
    path = r["data"]["path"]
    assert os.path.exists(path) and os.path.getsize(path) > 0, "CSV 没落盘"
    assert r["data"]["count"] == 5, r["data"]
    assert all(t.default_path == path for t in tools.values()), "新路径没回灌给读数据的工具"
    assert app.SAMPLES.get("bilibili") == path, "没注册成可用数据源"
    print(f"2) 采集成功：{r['summary']}")
    print(f"   回灌路径 → {len(tools)} 个工具")


def check_failure():
    bili_live.collect = lambda browser_id=None, days=0, **kw: (
        None, "还没允许远程调试。请在浏览器里打开 edge://inspect/#remote-debugging", {"need_debug": True})
    c = app._make_agent_collector({"tools": {}})
    r = CollectBilibili(collector=c).run()
    assert not r["ok"], "失败必须如实返回"
    s = r["summary"]
    assert "远程调试" in s and "勾一次" in s, s
    print(f"3) 失败可执行：{s[:56]}…")

    # 未登录 / 空数据两种错误也要各给一句对应的下一步
    for err, info, word in (("你还没登录 B站", {"need_login": True}, "登录"),
                            ("这次没采到记录", {}, "时间范围")):
        bili_live.collect = lambda browser_id=None, days=0, _i=info, _e=err, **kw: (None, _e, _i)
        s2 = CollectBilibili(collector=c).run()["summary"]
        assert word in s2, s2
    print("   未登录 / 空数据两种失败也有对应指引")


def check_no_collector():
    r = CollectBilibili(collector=None).run()
    assert not r["ok"] and "未注入" in r["summary"], r
    print("4) 没注入采集能力时如实报错，不抛异常")


if __name__ == "__main__":
    check_registered()
    check_success()
    check_failure()
    check_no_collector()
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    print("\n全部通过：模型能自己把 B站 数据采回来，采完读得到、失败说得清")
