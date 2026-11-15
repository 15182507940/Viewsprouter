"""破茧优先层验收：只改顺序与标注，绝不改内容。

跑法（本项目的测试是纯脚本，import 即执行）：
    python minibuddy/tests/test_bubble_map.py

用户 2026-11-15 提的问题：「我看了美食比较多，结果你就推一堆美食？」
这份测试用「8 类里只有美食有命中」的极端画像，钉死修复后的行为。
"""
import copy
import io
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
MB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if MB not in sys.path:
    sys.path.insert(0, MB)

from tools import interests as I          # noqa: E402
from tools import keyword_pool as K       # noqa: E402
from tools import bubble_map as B         # noqa: E402

DEMO = os.path.join(MB, "workspace", "demo_cocoon.json")
FOOD_TITLES = [
    "火锅底料怎么炒才香", "川菜回锅肉的家常做法", "日式拉面汤底熬制",
    "寿司入门：醋饭的温度", "烤肉腌料配方", "芝士焗饭", "披萨面团发酵",
    "汉堡肉饼", "巧克力调温", "意大利面酱汁", "韩式拌饭", "泡菜发酵",
    "素食高汤", "豆腐料理", "天妇罗挂糊",
]

ok = [True]


def check(cond, name):
    ok[0] &= bool(cond)
    print(("  OK   " if cond else "  FAIL ") + name)


def base_ev():
    with io.open(DEMO, encoding="utf-8") as f:
        return json.load(f)["evidence"]


def food_ev():
    ev = copy.deepcopy(base_ev())
    ev["cat_samples"] = [{"cat": "美食", "share": 0.92,
                          "titles": list(FOOD_TITLES)}]
    for c in (ev.get("topic_clusters") or []):
        c["titles"] = FOOD_TITLES[:3]
    ev["title_keywords"] = [["火锅", 52], ["川菜", 50], ["拉面", 47],
                            ["寿司", 40], ["烤肉", 24]]
    for a in (ev.get("author_focus") or []):
        a["sample"] = FOOD_TITLES[0]
    ev["saved_titles"], ev["fav_unwatched"] = [], []
    return ev


print("=== 1. 数据不足时降级，不硬套茧房结论 ===")
empty = B.profile({})
check(not empty["valid"], "空证据 valid=False")
check(empty["narrow"] == 0 and empty["blank"] == 8, "浓度=0、8 类全空")
z = B.zone("火锅", "美食", empty)
check(z["zone"] == "unknown", "关键词标成「未判定」")
check("先不判断" in z["why"], "理由说明为什么不下结论")
check(B.annotate([{"group": "美食", "tags": [], "suggest": []}],
                 prof=empty)[1]["valid"] is False, "整棵树也能安全降级")

print("\n=== 2. 美食偏食画像：茧房形状算得对 ===")
ev = food_ev()
p = B.profile(ev)
check(p["valid"], "有效画像")
check(p["covered"] == 1 and p["blank"] == 7, "8 类里只踩过 1 类")
check(p["top_group"] == "美食" and p["top_share"] == 1.0, "头部类与占比正确")
check(p["narrow"] >= 90, "浓度高（%d）" % p["narrow"])
check("美食" in (p["familiar"] or {}), "熟词落在美食类")
check("火锅" in p["familiar"]["美食"], "火锅确实被识别成看过的词")

print("\n=== 3. 熟词栏上限：每个大类最多 1 个 ===")
cs = K.cards(ev, per_group=3)
per = {}
for c in cs:
    if c["hit"]:
        per[c["group"]] = per.get(c["group"], 0) + 1
check(len(cs) == 24, "仍是 8 类 × 3 栏（%d 栏）" % len(cs))
check(all(n <= K.FAMILIAR_CAP for n in per.values()),
      "每类熟词栏 ≤ %d（实际 %s）" % (K.FAMILIAR_CAP, per))
check(per.get("美食") == 1, "美食只留 1 栏熟词")

print("\n=== 4. 排序：空白大类在前，节点茧外→半步→茧内 ===")
tree_payload = [{"group": c["group"], "keyword": True,
                 "label": c["word"],
                 "items": [{"video": {"url": "u", "title": c["word"] + " 教程"}}]}
                for c in cs]
before = sorted((g["group"], g["label"],
                 tuple((it["video"]["title"] for it in g["items"])))
                for g in tree_payload)
tree = I.branches(ev, tree_payload)
after = sorted((b["group"], t["tag"],
                tuple((it["video"]["title"] for it in t["items"])))
               for b in tree for t in b["tags"])
check(before == after, "重排没有换掉任何一栏的词或视频（内容零改动）")
check(all(b.get("bubble", {}).get("cold") for b in tree[:7]),
      "前 7 根都是记录里 0 次命中的空白大类")
check(tree[-1]["group"] == "美食", "美食大类排到最后")
ranks = {"outside": 0, "edge": 1, "inside": 2, "unknown": 3}
check(all(ranks[t["zone"]] <= ranks[t2["zone"]]
          for b in tree for t, t2 in zip(b["tags"], b["tags"][1:])),
      "每根树枝内部按距茧由远及近排")
check(all(t.get("why") for b in tree for t in b["tags"]),
      "每一栏都写了「为什么算破茧」")
check(all("0 次命中" in t["why"] for b in tree[:7] for t in b["tags"]),
      "理由里带真实记录的数字，不是空话")

print("\n=== 5. 破茧起点：3 条、不同大类、都能点开 ===")
starts = B.starts(tree)
check(len(starts) == 3, "恰好 3 条（%d）" % len(starts))
check(len({s["group"] for s in starts}) == 3, "来自 3 个不同大类")
check(all(s["zone"] in ("outside", "edge") for s in starts), "没有落回茧内")
check(all(s["url"] and s["title"] for s in starts), "每条都带真实视频标题与链接")

print("\n=== 6. 真实资源池：标题命中率仍然 100% ===")
pool = K.build(ev)
bad = [(g["label"], (it.get("video") or {}).get("title", ""))
       for g in pool for it in (g.get("items") or [])
       if not K.match(g["label"], (it.get("video") or {}).get("title", ""))]
check(not bad, "%d 栏 / %d 条，标题不对应 %d" %
      (len(pool), sum(len(g.get("items") or []) for g in pool), len(bad)))
check(all(g.get("keyword") and not g.get("dy") for g in pool),
      "没有混进旧的方向栏或抖音大锅")

print("\n=== 7. 导语把旧口径的问题说清 ===")
desc = B.describe(p, {"outside": 15, "edge": 8, "inside": 1})
check("熟词优先" in desc and "新入口" in desc, "导语交代旧排序为什么错")

print("\n%s（%s）" % ("ALL PASS" if ok[0] else "SOME FAILED",
                    "破茧优先层验收"))
if not ok[0]:
    sys.exit(1)
