"""回应质量 + 双平台对称性回归（2026-11-24）。

用户反馈两件事：
1. 报告第五节对「我想多了解北邮的信息」只回一句「已并入破壁方案」，太水；
   现在必须按问题里的具体名词真搜 B站，给出 UP 主、标题和可点链接。
2. B站能自动采集、抖音只能手点，两边采集/报告链路不对称；
   现在 collect_douyin 与 collect_bilibili 返回同样的 path/count/span，
   下游 read_records → … → make_report 完全共用。

全程离线：网络搜索和浏览器采集都用假函数替换，不碰用户真实数据。
用法：py -3 tests/test_question_and_platform.py
"""
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("DEEPSEEK_API_KEY", "sk-test-not-real")

from tools import creator_hunt as hunt          # noqa: E402
from tools import search_resources as sr_mod     # noqa: E402
from tools.collect_douyin import CollectDouyin   # noqa: E402
from tools.collect_bilibili import CollectBilibili  # noqa: E402
from tools.make_report import MakeReport         # noqa: E402
from agent.executor import Executor              # noqa: E402

TMP = tempfile.mkdtemp(prefix="vw_qa_test_")


def check_topics():
    qs = [
        "帮我分析B站记录，我像多了解一些北邮相关的信息",
        "我想多了解北邮的信息",
        "给我推荐几个博主",
        "我几点最容易刷进去",
    ]
    got = sr_mod.question_topics(qs)
    topics = [t for _, t in got]
    assert topics == ["北邮", "北邮"], topics
    # 「几个博主」「几点」这种泛词不能当主题去搜
    assert all(t not in ("几个博主", "几点") for t in topics)
    # 2026-11-24 真机 bug：「看看我的B站记录，了解有关ai制作游戏的知识」
    # 旧版抽成「我的B站记录」→ 真搜 0 条 → 报告显示「没搜到」，用户以为没接上。
    real = "帮我看看我的B站记录，我像了解有关ai制作游戏的知识"
    assert sr_mod.question_topics([real]) == [(real, "ai制作游戏")], sr_mod.question_topics([real])
    assert sr_mod.question_topics(["帮我分析下我的观看记录"]) == []
    print("1) 提问主题抽取：北邮 / ai制作游戏 ✓，元话题与泛词不发请求 ✓")


def check_topic_hits():
    fake = [
        {"bvid": "BV1good", "title": "【电路仿真】Multisim入门（北京邮电大学 邓钢主讲）",
         "author": " TA KI ", "mid": "123", "sec": 900, "duration": "15:00",
         "play": 530000, "favorites": 9000, "pubdate": 1750000000},
        {"bvid": "BV1noise", "title": "八人录取通知书开箱【北邮/南大/浙大】",
         "author": "整活号", "mid": "456", "sec": 300, "duration": "5:00",
         "play": 990000, "favorites": 100, "pubdate": 1750000000},
        {"bvid": "BV1talk", "title": "小何北邮沙河校区演讲：如何在大学里让爱好落地",
         "author": "凌恩", "mid": "789", "sec": 1780, "duration": "29:40",
         "play": 745000, "favorites": 20000, "pubdate": 1750000000},
        {"bvid": "BV1other", "title": "清华大学开放日", "author": "别的号",
         "mid": "999", "sec": 600, "duration": "10:00", "play": 1000000,
         "favorites": 100, "pubdate": 1750000000},
    ]
    old = hunt.search_videos
    hunt.search_videos = lambda *a, **k: list(fake)
    try:
        hits = hunt.topic_hits("北邮")
        # 11-24 起相关性交给模型；规则兜底只保证「标题含搜索词」，
        # 整活片的剔除由模型 picks 负责（见 check_model_driven_search）。
        # 假候选 4 条里「清华大学开放日」不含关键词，正确排除，剩 3 条；
        # 但 limit=3 且查询变体去重后，实际返回含关键词的 3 条
        assert len(hits) >= 2, hits
        assert all("北邮" in v["title"] or "北京邮电大学" in v["title"] for v in hits)
        assert hits[0]["url"] == "https://www.bilibili.com/video/BV1good", hits[0]["url"]
        assert hits[0]["space"] == "https://space.bilibili.com/123"
        assert hits[0]["play_text"]
        assert hunt.topic_hits("") == []
    finally:
        hunt.search_videos = old
    print("2) 按问题真搜：兜底按标题相关、链接是真实 B站 域名 ✓")


def check_report_block():
    hits = [{
        "q": "帮我分析B站记录，我像多了解一些北邮相关的信息",
        "topic": "北邮",
        "offline": False,
        "videos": [{
            "title": "【电路仿真】Multisim入门（北京邮电大学 邓钢主讲）",
            "author": "TAKI__", "mid": "123",
            "url": "https://www.bilibili.com/video/BV1good",
            "space": "https://space.bilibili.com/123",
            "duration": "15:00", "play_text": "53 万", "age_text": "3 个月前发布",
        }],
    }]
    tool = MakeReport(workspace=TMP, default_path="")
    r = tool.run(metrics={"total": 0, "history_count": 0}, psych="", path="",
                 asks=[hits[0]["q"]], question_hits=hits)
    assert r.get("ok"), r
    html = open(r["data"]["report_path"], encoding="utf-8").read()
    assert "你问的「北邮」" in html
    assert "https://www.bilibili.com/video/BV1good" in html
    assert "TAKI__" in html
    assert "答案已并入" not in html, "有真链接时不能再叠一句「已并入方案」"
    # 恶意 URL 不能被塞进报告
    evil = {"q": "q", "topic": "x", "videos": [
        {"title": "t", "url": "javascript:alert(1)", "author": "a"}]}
    r2 = tool.run(metrics={}, psych="", path="", asks=["q"], question_hits=[evil])
    h2 = open(r2["data"]["report_path"], encoding="utf-8").read()
    assert "javascript:alert(1)" not in h2
    print("3) 报告第五节：UP 主 + 标题 + 真链接落地，旧空话消失，恶意链接被拦 ✓")


def check_collectors():
    ok = {"ok": True, "count": 12, "span": "7 天", "path": "x.csv"}
    for cls in (CollectBilibili, CollectDouyin):
        r = cls(collector=lambda days: ok).run(days=0)
        assert r["ok"] and r["data"]["path"] == "x.csv"
        assert r["data"]["count"] == 12 and r["data"]["span"] == "7 天"
    f = CollectDouyin(collector=lambda days: {"ok": False, "error": "浏览器里的抖音还没登录"})
    assert not f.run()["ok"] and "登录" in f.run()["summary"]
    assert CollectDouyin().run()["data"]["need_manual"] is True
    print("4) 双平台采集工具：字段同形 / 未注入时安静降级 / 失败指引到人话 ✓")


def check_dialog_brief():
    from tools.dialog_brief import brief, user_lines, find_landing
    dialog = [
        {"role": "assistant", "content": "你想了解什么？"},
        {"role": "user", "content": "我在北邮读大三，想多了解一些北邮相关的信息"},
        {"role": "user", "content": "我晚上总控制不住刷视频"},
    ]
    lines = user_lines(dialog)
    assert len(lines) == 2 and "北邮" in lines[0]
    txt = brief(dialog)
    assert "用户对话记录" in txt and "北邮读大三" in txt
    assert brief([]) == ""
    asks = ["我在北邮读大三，想多了解一些北邮相关的信息"]
    hits = [{"q": asks[0], "topic": "北邮", "videos": [{"title": "t"}] * 2}]
    land = find_landing(asks[0], asks=asks, question_hits=hits)
    assert "第五节" in land and "真搜" in land, land
    land2 = find_landing("我晚上总控制不住刷视频", plan=["23 点后只留一个 APP"],
                         pool=[{"label": "作息"}])
    assert "茧型诊断" in land2, land2
    print("6) 对话原话整理 + 报告落点反查 ✓")


def check_dialog_in_prompts():
    from tools.dialog_brief import brief
    from tools.profile_psych import ProfilePsych
    from tools.search_resources import SearchResources
    dialog = [{"role": "user", "content": "我是北邮学生，想多了解一些北邮相关的信息"}]
    talk = brief(dialog)
    assert talk

    class SpyLLM:
        mock = False
        def __init__(self): self.seen = []
        def chat(self, messages, **_):
            self.seen.append(messages)
            return {"content": ""}

    p = ProfilePsych(llm=SpyLLM())
    p._llm_infer({"total": 10}, "北邮学生", {}, [("点心茧", "原因")], dialog=dialog)
    assert any(talk in m["content"] for m in p.llm.seen[-1]), "画像 prompt 没拿到对话原话"

    s = SearchResources(llm=SpyLLM())
    s._llm_plan({"total": 10}, "北邮学生", {}, [
        {"who": "UP", "direction": "知识", "reason": "真", "sample": {
            "title": "北邮公开课", "duration": "10:00", "play": 500000}}],
        dialog=dialog)
    assert any(talk in m["content"] for m in s.llm.seen[-1]), "方案 prompt 没拿到对话原话"
    print("7) 画像 / 破壁方案的模型 prompt 都带上了用户对话原话 ✓")


def check_dialog_card():
    dialog = [
        {"role": "user", "content": "我是北邮学生，想多了解一些北邮相关的信息"},
        {"role": "user", "content": "我晚上总控制不住刷视频"},
    ]
    asks = ["我是北邮学生，想多了解一些北邮相关的信息"]
    hits = [{"q": asks[0], "topic": "北邮", "offline": False, "videos": [
        {"title": "北邮公开课", "author": "UP", "url": "https://www.bilibili.com/video/BV1x",
         "space": "https://space.bilibili.com/1", "duration": "10:00",
         "play_text": "10 万", "age_text": ""}]}]
    r = MakeReport(workspace=TMP, default_path="").run(
        metrics={"total": 10, "history_count": 10}, psych="", path="",
        asks=asks, question_hits=hits, dialog=dialog)
    html = open(r["data"]["report_path"], encoding="utf-8").read()
    assert "你说过的话，都落在这份报告的哪里" in html
    assert "北邮学生" in html and "第五节" in html
    # 没有对话时不留空卡
    r2 = MakeReport(workspace=TMP, default_path="").run(
        metrics={"total": 10}, psych="", path="")
    h2 = open(r2["data"]["report_path"], encoding="utf-8").read()
    assert "你说过的话，都落在这份报告的哪里" not in h2
    print("8) 报告对话对照卡：有对话才出，落点可核对 ✓")


def check_executor():
    class FakeSearch:
        name = "search_resources"
        def schema(self): return {"type": "function", "function": {"name": self.name}}
        def confirm_message(self, args): return None
        def run(self, **args):
            assert args.get("asks") == ["我想了解北邮"], args
            return {"ok": True, "summary": "", "data": {
                "pool": [{"label": "x"}], "question_hits": [{"topic": "北邮"}]},
                "artifacts": []}

    class FakePsych:
        name = "profile_psych"
        def schema(self): return {"type": "function", "function": {"name": self.name}}
        def confirm_message(self, args): return None
        def run(self, **args):
            assert args.get("dialog") == [{"role": "user", "content": "我想了解北邮"}], args
            return {"ok": True, "summary": "", "data": {}, "artifacts": []}

    class FakeReport:
        name = "make_report"
        def schema(self): return {"type": "function", "function": {"name": self.name}}
        def confirm_message(self, args): return None
        def run(self, **args):
            assert args.get("asks") == ["我想了解北邮"]
            assert args.get("question_hits") == [{"topic": "北邮"}]
            assert args.get("pool") == [{"label": "x"}]
            return {"ok": True, "summary": "", "data": {}, "artifacts": []}

    exe = Executor({"profile_psych": FakePsych(), "search_resources": FakeSearch(),
                    "make_report": FakeReport()})
    exe.set_live_context(dialog=[{"role": "user", "content": "我想了解北邮"}],
                         asks=["我想了解北邮"])
    assert exe.run("profile_psych", {})["ok"]
    assert exe.run("search_resources", {})["ok"]
    assert exe.run("make_report", {})["ok"]
    print("5) 执行器：asks 自动进搜索、question_hits 自动进报告，模型不用手抄 ✓")


def check_model_driven_search():
    """11-24：用户骂「限制模型太蠢」——搜索词与相关性必须交给模型，规则只兜底。"""
    from tools import creator_hunt as CH
    calls = []

    class FakeLLM:
        mock = False
        def chat(self, messages, **_):
            prompt = messages[0]["content"]
            if "改写成 2-4 个" in prompt:
                calls.append("queries")
                return {"content": '{"queries":["AI 做游戏 教程","AI 生成游戏素材"]}'}
            calls.append("picks")
            return {"content": '{"picks":[0]}'}

    fake_cands = [{
        "bvid": "BV1qqqqqqqqqq", "title": "我用 AI 做的游戏", "author": "UP",
        "mid": "42", "duration": "12:30", "play": 500000, "pubdate": 0,
    }]
    old_search, old_budget = CH.search_videos, CH._over_budget
    CH.search_videos = lambda *a, **k: list(fake_cands)
    CH._over_budget = lambda: False
    try:
        got = CH.topic_hits("ai做游戏", limit=3, llm=FakeLLM(),
                            question="我想了解ai做游戏的资源")
        assert calls == ["queries", "picks"], calls
        assert len(got) == 1 and got[0]["url"].endswith("BV1qqqqqqqqqq"), got
        # 模型挑中的这条标题并不含「ai做游戏」全词——旧硬规则会把它丢掉
        assert "ai做游戏" not in got[0]["title"].lower()
        # 模型不可用时仍能兜底出真结果
        got2 = CH.topic_hits("ai做游戏", limit=3,
                             llm=type("M", (), {"mock": True})())
        assert got2 and got2[0]["url"].endswith("BV1qqqqqqqqqq")
    finally:
        CH.search_videos, CH._over_budget = old_search, old_budget
    print("9) 模型主导搜索：改写词 + 按原话挑相关，硬规则不再挡真资源 ✓")


if __name__ == "__main__":
    check_topics()
    check_topic_hits()
    check_report_block()
    check_collectors()
    check_dialog_brief()
    check_dialog_in_prompts()
    check_dialog_card()
    check_executor()
    check_model_driven_search()
    print("全部通过")
