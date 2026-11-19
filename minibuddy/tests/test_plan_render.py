"""破壁方案的渲染回归：模型给「字符串」还是「{action, why}」，都不能打出字典源码。

11-19 用户实拍：报告第六节整段显示成 `{'action': '…', 'why': '…'}`。
根因是模型这次按「动作 + 为什么」给，渲染层只按字符串处理，str(dict) 就成了源码样。
这份测试锁住四件事：
1. norm_plan 认得字符串 / 英文键 / 中文键 / 不认识的键（不能丢条目）；
2. 长报告第六节渲染成「主句 + 依据」两行，页面里没有 {'action' 这类残留；
3. A4 海报同一份数据也不出现字典源码；
4. Word（docx XML）导出同样拆成两句。

用法：py -3 tests/test_plan_render.py
"""
import io
import os
import sys
import json
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("DEEPSEEK_API_KEY", "sk-test-not-real")

from tools.make_visuals import norm_plan            # noqa: E402
from tools.make_report import MakeReport            # noqa: E402
from tools.office import CreateSummary              # noqa: E402

TMP = tempfile.mkdtemp(prefix="vw_plan_test_")

DICT_PLAN = [
    {"action": "今晚 22:00 前，把「日常」分区从首页移除（650 条、36%）",
     "why": "困住你的不是某个 UP 主，是这个类别本身"},
    {"action": "明天同一时段只留游戏区，刷到第 17 条就停手截图",
     "why": "你的最长连刷是 16 条，第 17 条就是那条线"},
    {"action": "看一条 10 分钟以上的长视频，看完再划走",
     "why": "你 10 分钟以上的内容只占 6%"},
    {"action": "这周收藏 5 条真正想回看的",
     "why": "1794 条只收藏了 27 条"},
]
STR_PLAN = ["今晚 22:00 前把「日常」分区从首页移除，先断掉最大的一股",
            "明天同一时段只留游戏区，刷到第 17 条就停手截图",
            "看一条 10 分钟以上的长视频，看完再划走",
            "这周收藏 5 条真正想回看的，别让收藏率停在 2%"]

METRICS = {"total": 1794, "history_count": 1794, "entropy": 0.62, "diversity": 0.83,
           "repeat_rate": 0.08, "night_ratio": 0.13, "save_rate": 0.02,
           "author_count": 819, "days_span": 7, "streak_best": 16,
           "date_first": "2026-11-13", "date_last": "2026-11-19",
           "category_dist": {"日常": 0.36, "游戏": 0.2, "知识": 0.1}}


def check_norm():
    """四种输入都要归一成 action/why，且一条不丢。"""
    assert [p["action"] for p in norm_plan(STR_PLAN)] == STR_PLAN
    got = norm_plan(DICT_PLAN)
    assert len(got) == 4 and got[0]["why"].startswith("困住你的")
    # 中文字段名
    cn = norm_plan([{"动作": "今晚先做这一件", "原因": "数字在这里"}])
    assert cn == [{"action": "今晚先做这一件", "why": "数字在这里"}], cn
    # 完全不认识的键：按顺序兜底，不能整条消失
    odd = norm_plan([{"foo": "做的事", "bar": "为什么"}])
    assert odd and odd[0]["action"] == "做的事" and odd[0]["why"] == "为什么", odd
    # 脏输入不炸
    assert norm_plan([None, "", {}, 3]) == [{"action": "3", "why": ""}]
    print("1) norm_plan 认字符串/英文键/中文键/未知键，空值不产生条目")


def check_report():
    tool = MakeReport(workspace=TMP, default_path="")
    r = tool.run(metrics=METRICS, psych="茧型：信息失衡\n成因：日常区占 36%",
                 plan=DICT_PLAN, method=["看之前先问能不能说出一件事"],
                 check="这周回看「日常」占比有没有降下来", identity="测试",
                 task_id="planrender")
    assert r.get("ok"), r
    html = io.open(os.path.join(TMP, "planrender.html"), encoding="utf-8").read()
    assert "plan-t" in html and "plan-why" in html, "主句/依据两行没渲染出来"
    for bad in ("{'action'", '{"action"', "&#39;action&#39;"):
        assert bad not in html, f"HTML 里仍有字典源码：{bad}"
    assert "困住你的不是某个 UP 主" in html, "依据那句被丢了"
    # 海报同源
    poster = io.open(os.path.join(TMP, "planrender-poster.html"), encoding="utf-8").read()
    assert "{'action'" not in poster and "&#39;action&#39;" not in poster, "海报里仍有字典源码"
    print("2) 长报告第六节 = 主句 + 依据，海报同数据也无字典源码")


def check_docx_xml():
    meta = json.load(io.open(os.path.join(TMP, "planrender.json"), encoding="utf-8"))
    import app
    xml = app._make_report_docx(meta, "planrender")
    assert "{'action'" not in xml and "{&#39;action&#39;" not in xml
    assert "困住你的不是某个 UP 主" in xml, "Word 版把依据丢了"
    print("3) Word 导出把动作与依据拆成两句，没有字典源码")


def check_summary():
    r = CreateSummary(workspace=TMP).run(format="md", metrics=METRICS,
                                         psych="茧型：信息失衡", plan=DICT_PLAN)
    assert r.get("ok"), r
    txt = io.open(os.path.join(TMP, r["data"]["filename"]), encoding="utf-8").read()
    assert "{'action'" not in txt and "困住你的不是某个 UP 主" in txt, txt[:200]
    print("4) 摘要导出同样拆成「动作（依据）」")


if __name__ == "__main__":
    check_norm()
    check_report()
    check_docx_xml()
    check_summary()
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)
    print("\n全部通过：破壁方案不会再显示成字典源码")
