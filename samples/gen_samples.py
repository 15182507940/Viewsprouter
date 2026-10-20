"""生成两份对比样例观看记录 CSV（各 180 条）。

茧房型：娱乐+游戏占 80%、深夜过半、收藏多看完少、作者集中
均衡型：6 品类均衡、时段分散、收藏少看完多、作者 40+
"""
import csv, random, datetime, os

random.seed(42)
N = 180
FIELDS = ["title", "platform", "category", "duration_sec", "watched_sec",
          "watched_at", "liked", "saved", "finished"]

COCOON_CATS = [("娱乐", 46), ("游戏", 32), ("科技", 9), ("生活", 8), ("知识", 5)]
BALANCED_CATS = [("科技", 24), ("知识", 21), ("纪录", 18), ("生活", 16), ("娱乐", 12), ("游戏", 9)]
COCOON_AUTHORS = ["热门娱乐号A", "游戏达人B", "搞笑合集C", "影视剪辑D"]
BALANCED_AUTHORS = [f"创作者{i:02d}" for i in range(45)]

TITLES = {
    "娱乐": ["爆笑瞬间合集", "综艺名场面", "明星八卦速递", "搞笑宠物日常", "网红挑战赛"],
    "游戏": ["高能操作集锦", "新游首发试玩", "电竞比赛精彩", "游戏通关攻略", "联机欢乐时刻"],
    "科技": ["AI 前沿解读", "硬核科技科普", "编程实战技巧", "数码产品评测", "行业趋势分析"],
    "知识": ["认知科学公开课", "经济学原理", "历史冷知识", "哲学思辨入门", "学习方法论"],
    "生活": ["效率工具分享", "运动健身指南", "美食简单做", "收纳整理术", "时间管理法"],
    "纪录": ["地球脉动精选", "人类简史导读", "宇宙奥秘探索", "文明进程纪录", "自然奇观"],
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


def gen_row(cats, authors, night_bias, finish_rate, save_bias):
    cat = pick_cat(cats)
    author = random.choice(authors)
    title = random.choice(TITLES[cat]) + f"#{random.randint(1,99)}"
    dur = random.choice([60, 90, 120, 180, 300, 600, 900])
    finished = 1 if random.random() < finish_rate else 0
    if finished:
        watched = dur
    else:
        watched = random.randint(10, max(11, int(dur * 0.6)))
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
    cocoon = [gen_row(COCOON_CATS, COCOON_AUTHORS, True, 0.30, 0.55) for _ in range(N)]
    balanced = [gen_row(BALANCED_CATS, BALANCED_AUTHORS, False, 0.75, 0.15) for _ in range(N)]
    p1 = os.path.join(here, "demo_cocoon.csv")
    p2 = os.path.join(here, "demo_balanced.csv")
    write_csv(p1, cocoon)
    write_csv(p2, balanced)
    print(f"已生成 {p1} ({N} 条) 和 {p2} ({N} 条)")


if __name__ == "__main__":
    main()