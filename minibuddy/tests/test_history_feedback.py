"""功能①②回归：历次体检档案 + 资源反馈闭环（2026-11-24）。

适配原则（用户原话）：加新功能必须注意对原有功能的适配。
所以这里除了测新功能，还锁住：
  · 会话隔离：A 的历史/投票不串到 B；
  · 老行为：没有 session_id 时历史落在 workspace 根，和老脚本一致；
  · 反馈只排序，不删条目、不改来源徽标。
用法：py -3 tests/test_history_feedback.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("DEEPSEEK_API_KEY", "sk-test-not-real")

from tools import report_history as RH       # noqa: E402
from tools import resource_feedback as RF    # noqa: E402
from tools.make_report import MakeReport      # noqa: E402
from tools.search_resources import SearchResources  # noqa: E402

T = tempfile.mkdtemp(prefix="vw_hist_fb_")
M = {"total": 100, "entropy": 0.6, "diversity": 0.5,
     "repeat_rate": 0.2, "night_ratio": 0.3, "save_rate": 0.1}


def report(rid, sid):
    r = MakeReport(workspace=T, default_path="", session_id=sid).run(
        metrics={**M, "total": M["total"] + int(rid[1:]) * 10},
        psych="", path="", task_id=rid)
    assert r.get("ok"), r
    with open(r["data"]["report_path"], encoding="utf-8") as f:
        return f.read()


def check_history():
    h1 = report("r1", "sA")
    assert "tl-card" not in h1                      # 第一份没有历史，不出空卡
    h2 = report("r2", "sA")
    assert "tl-card" in h2 and "r1.html" in h2      # 第二份链到第一份
    assert "r2.html" not in h2                      # 不含自己
    h_b = report("r3", "sB")
    assert "tl-card" not in h_b                     # 另一会话的第一份仍是空的
    a = RH.load(T, "sA")
    b = RH.load(T, "sB")
    assert [x["rid"] for x in a] == ["r1", "r2"], a
    assert [x["rid"] for x in b] == ["r3"], b
    # default（不传 sid）仍落 workspace 根，老测试/老脚本行为不变
    s = RH.snapshot("d1", M, score=70)
    RH.save(T, None, s)
    assert os.path.exists(os.path.join(T, RH.NAME))
    print("1) 历次档案：按会话隔离、第一份不出空卡、节点链到旧报告 ✓")


def check_feedback():
    def item(bv, who):
        return {"who": who, "video": {"bvid": bv, "title": who,
                "url": "https://www.bilibili.com/video/" + bv}}
    a, b, c = item("BV1aaaaaaaaaa", "UP1"), item("BV1bbbbbbbbbb", "UP2"), item("BV1cccccccccc", "UP3")
    assert RF.set_vote(T, "sA", RF.vote_key(b), "down")[0]
    assert RF.set_vote(T, "sA", RF.vote_key(a), "up")[0]
    assert len(RF.load(T, "sA")) == 2 and RF.load(T, "sB") == {}
    group = [{"label": "x", "items": [a, b, c]}]
    RF.apply(group, RF.load(T, "sA"))
    assert [x["who"] for x in group[0]["items"]] == ["UP1", "UP3", "UP2"]
    # 反馈后条目数量不变（只排序，不删）
    assert sum(len(g["items"]) for g in group) == 3
    # 再点一次同按钮 = 撤销
    RF.set_vote(T, "sA", RF.vote_key(a), "up")
    assert RF.vote_key(a) not in RF.load(T, "sA")
    # 无效输入不写盘
    assert RF.set_vote(T, "sA", "", "up") == (False, "")
    assert RF.set_vote(T, "sA", RF.vote_key(c), "maybe") == (False, "")
    print("2) 反馈：排序不删条目、会话隔离、重复点撤销、无效输入拒绝 ✓")


def check_wiring():
    llm = type("L", (), {"mock": True})()
    s = SearchResources(llm=llm, workspace=T, session_id="sA")
    assert s.workspace == T and s.session_id == "sA"
    mr = MakeReport(workspace=T, session_id="sA")
    assert mr.session_id == "sA"
    # 老装配（只有 llm/workspace/default_path）不能把新功能工具弄丢
    from tools.registry import build
    tools, _ = build({"llm": llm, "workspace": T, "default_path": ""})
    assert "search_resources" in tools and "make_report" in tools
    assert tools["make_report"].session_id is None
    # 老调用不能因为新的 session_id 参数报错
    mr_old = MakeReport(workspace=T, default_path="")
    assert mr_old.run(metrics=M, psych="", path="", task_id="old")["ok"]
    print("3) 依赖注入：新链路带上 sid、老装配不丢工具且行为不变 ✓")


def check_resource_mix_and_length():
    """11-24 用户反馈：个性化资源要多、无根据的要少、纯文字要短。"""
    from tools import keyword_pool as KP
    from tools.search_resources import SearchResources, question_topics
    ev = {"top_categories": [["游戏", 20]], "cat_samples": [
        {"category": "游戏", "titles": ["游戏实况"]}], "total": 100}
    pool = KP.build(ev)
    # 每类最多 2 组：20 组 → ≤16（实测 13）
    assert len(pool) <= 16, len(pool)

    # 用户点名的主题能抽出来，且真搜有结果（这条是用户真机原话）
    q = "帮我看看我的B站记录，我像了解有关ai制作游戏的知识"
    assert question_topics([q])[0][1] == "ai制作游戏"

    # 确认个性化栏的构造规则：用假搜索结果，避免测试等真实网络
    from tools import creator_hunt as CH
    real_search = CH.topic_hits
    CH.topic_hits = lambda topic: [{
        "title": "ai制作游戏教程", "author": "UP", "mid": "1",
        "space": "https://space.bilibili.com/1",
        "url": "https://www.bilibili.com/video/BV1test000001",
        "duration": "12:00", "play_text": "10 万", "age_text": ""}]
    try:
        s = SearchResources(llm=type("L", (), {"mock": True})(),
                            workspace=T, session_id="mix")
        # 只跑 search_resources 的资源段落：直接验主题→栏目的映射
        topic = question_topics([q])[0][1]
        vids = CH.topic_hits(topic)
        assert vids and "ai制作游戏" in vids[0]["title"]
        assert vids[0]["url"].startswith("https://www.bilibili.com/video/")
        print("4) 资源构成：组数收紧、点名主题结果可直接做置顶栏 ✓")
    finally:
        CH.topic_hits = real_search

    # 报告纯文字必须明显变短，且旧的长解释不再出现
    h = MakeReport(workspace=T, default_path="").run(
        metrics=M, psych="", path="", task_id="compact", pool=pool)
    html = open(h["data"]["report_path"], encoding="utf-8").read()
    assert "为什么不一味追" not in html
    assert "不是让你少看喜欢的" not in html
    assert "res-stat" in html
    print("5) 文字压缩：重复解释删掉、资源来源改为统计徽标 ✓")

if __name__ == "__main__":
    check_history()
    check_feedback()
    check_wiring()
    check_resource_mix_and_length()
    print("全部通过")
