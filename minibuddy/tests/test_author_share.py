# -*- coding: utf-8 -*-
"""固化：作者集中度图里极小占比不再印成刺眼的「0%」。"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# make_visuals 用相对导入（from .make_chart import DIMS），按包导入
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
from minibuddy.tools.make_visuals import _share_pct, author_bars  # noqa: E402

PASS = [0]
FAIL = []


def check(name, cond, detail=""):
    if cond:
        PASS[0] += 1
        print("  ✓ " + name)
    else:
        FAIL.append(name)
        print("  ✗ " + name + (" | " + str(detail) if detail else ""))


check("0 显示 0%", _share_pct(0) == "0%")
check("0.1% 显示 <1%", _share_pct(0.001) == "&lt;1%")
check("0.9% 显示 <1%", _share_pct(0.009) == "&lt;1%")
check("1% 显示 1%", _share_pct(0.01) == "1%")
check("50% 显示 50%", _share_pct(0.5) == "50%")
check("100% 显示 100%", _share_pct(1) == "100%")

# 复现真实问题：1459 条 / 1257 位作者，前三位各 1~2 条
ev = {
    "total": 1459,
    "author_count": 1257,
    "top3_author_ratio": 0.006,
    "top_authors": [["郑州欢迎你", 2, 0.0014], ["观察员27号", 2, 0.0014], ["冷冰冰", 1, 0.0007]],
}
svg, cap = author_bars(ev)
texts = " ".join(re.findall(r"<text[^>]*>(.*?)</text>", svg))
check("分散数据下文本不再出现 0%", "0%" not in texts, texts)
check("极小占比显示 <1%", "&lt;1%" in texts)
check("说明换成「极度分散」口径", "不到 5%" in cap and "没有人能代表你的口味" in cap, cap)

# 正常的集中场景保持原措辞
ev2 = {
    "total": 180,
    "author_count": 6,
    "top3_author_ratio": 0.72,
    "top_authors": [["A", 80, 0.444], ["B", 35, 0.194], ["C", 15, 0.083]],
}
svg2, cap2 = author_bars(ev2)
texts2 = " ".join(re.findall(r"<text[^>]*>(.*?)</text>", svg2))
check("集中场景仍显示 72%", "72%" in texts2)
check("集中场景说明不变", "换一个人试一次" in cap2, cap2)
check("集中场景不出现 <1%", "&lt;1%" not in texts2)

print("\n结果：%d 通过 / %d 失败" % (PASS[0], len(FAIL)))
sys.exit(1 if FAIL else 0)
