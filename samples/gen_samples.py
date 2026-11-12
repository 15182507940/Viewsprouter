"""生成两份对比样例观看记录 CSV（各 180 条，9 列）。

茧房型：娱乐 80%+游戏 15%+科技 5%、深夜过半、收藏多看完少、标题模板少(作者集中)
均衡型：6 品类均衡、时段分散、收藏少看完多、标题模板多(作者分散)

CSV 字段：title,platform,category,duration_sec,watched_sec,watched_at,liked,saved,finished
作者维度用 title 的 '#' 前缀（系列名）近似，无需单独列。
"""
import csv, random, os

random.seed(42)
N = 180
FIELDS = ["title", "platform", "category", "duration_sec", "watched_sec",
          "watched_at", "liked", "saved", "finished"]

COCOON_CATS = [("娱乐", 80), ("游戏", 15), ("科技", 5)]
BALANCED_CATS = [("科技", 24), ("知识", 21), ("纪录", 18), ("生活", 16), ("娱乐", 12), ("游戏", 9)]

COCOON_TITLES = {
    "娱乐": ["爆笑瞬间合集", "综艺名场面", "搞笑宠物日常"],
    "游戏": ["高能操作集锦", "新游首发试玩"],
    "科技": ["硬核科技科普"],
    "知识": ["认知科学公开课", "经济学原理"],
    "生活": ["效率工具分享", "运动健身指南"],
    "纪录": ["地球脉动精选", "宇宙奥秘探索"],
}
BALANCED_TITLES = {
    "科技": ["AI 前沿解读", "硬核科技科普", "编程实战技巧", "数码产品评测", "行业趋势分析", "算法图解", "芯片原理", "开源项目拆解"],
    "知识": ["认知科学公开课", "经济学原理", "历史冷知识", "哲学思辨入门", "学习方法论", "逻辑学基础", "心理学导论", "社会学概论"],
    "生活": ["效率工具分享", "运动健身指南", "美食简单做", "收纳整理术", "时间管理法", "睡眠改善", "理财入门", "手冲咖啡"],
    "娱乐": ["爆笑瞬间合集", "综艺名场面", "明星八卦速递", "搞笑宠物日常", "网红挑战赛", "影视混剪", "音乐现场", "脱口秀精选"],
    "游戏": ["高能操作集锦", "新游首发试玩", "电竞比赛精彩", "游戏通关攻略", "联机欢乐时刻", "独立游戏推荐", "游戏设计谈", "速通挑战"],
    "纪录": ["地球脉动精选", "人类简史导读", "宇宙奥秘探索", "文明进程纪录", "自然奇观", "深海探秘", "考古发现", "工业纪录"],
}
PLATFORMS = ["B站", "抖音", "小红书", "YouTube"]


def pick_cat(cats):
    r = random.random() * 100
    acc = 0
    for c, p in cats:
        acc += p
        if r <= acc:
            return c
    return cats[-1][0]


def gen_time(night_bias):
    if night_bias:
        if random.random() < 0.6:
            hour = random.choice([22, 23, 0, 1])
        else:
            hour = random.randint(8, 21)
    else:
        hour = random.randint(12, 23)
    day = random.randint(1, 28)
    return f"2026-09-{day:02d} {hour:02d}:{random.randint(0,59):02d}:{random.randint(0,59):02d}"


def gen_row(cats, titles, night_bias, finish_rate, save_bias):
    cat = pick_cat(cats)
    base = random.choice(titles[cat])
    title = f"{base}#{random.randint(1,99)}"
    dur = random.choice([60, 90, 120, 180, 300, 600, 900])
    finished = 1 if random.random() < finish_rate else 0
    watched = dur if finished else random.randint(10, max(11, int(dur * 0.6)))
    saved = 1 if random.random() < save_bias else 0
    liked = 1 if random.random() < (0.4 if saved else 0.2) else 0
    return {
        "title": title, "platform": random.choice(PLATFORMS), "category": cat,
        "duration_sec": dur, "watched_sec": watched, "watched_at": gen_time(night_bias),
        "liked": liked, "saved": saved, "finished": finished,
    }


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    cocoon = [gen_row(COCOON_CATS, COCOON_TITLES, True, 0.30, 0.80) for _ in range(N)]
    balanced = [gen_row(BALANCED_CATS, BALANCED_TITLES, False, 0.75, 0.15) for _ in range(N)]
    write_csv(os.path.join(here, "demo_cocoon.csv"), cocoon)
    write_csv(os.path.join(here, "demo_balanced.csv"), balanced)
    print(f"已生成 demo_cocoon.csv ({N} 条) 和 demo_balanced.csv ({N} 条)")


if __name__ == "__main__":
    main()