"""生成两份对比样例观看记录 CSV（各 180 条，14 列）。

茧房型：娱乐 80%+游戏 15%+科技 5%、深夜过半、收藏多看完少、标题模板少(作者集中)
均衡型：6 品类均衡、时段分散、收藏少看完多、标题模板多(作者分散)

为什么带 author 列：
早先的样例没有作者，报告里就会印出「0 位创作者」，而且「你到底看了什么」
这一块无从写起——新用户点开样例第一眼看到的就是残废报告。
现在每条记录都有作者，样例跑出来就是完整形态。
"""
import csv, random, os

random.seed(42)
N = 180
FIELDS = ["title", "platform", "category", "duration_sec", "watched_sec",
          "watched_at", "liked", "saved", "finished", "author",
          "author_mid", "device", "videos", "source"]

COCOON_CATS = [("娱乐", 80), ("游戏", 15), ("科技", 5)]
BALANCED_CATS = [("科技", 24), ("知识", 21), ("纪录", 18), ("生活", 16), ("娱乐", 12), ("游戏", 9)]

# (标题, 作者)
COCOON_TITLES = {
    "娱乐": [("爆笑瞬间", "沙雕图鉴"), ("综艺现场", "综艺切片站"), ("萌宠搞笑", "猫狗双全")],
    "游戏": [("高能操作", "手残玩家自救"), ("新游试玩", "独立游戏老王")],
    "科技": [("硬核科技", "硬核科技观察")],
    "知识": [("认知科学", "思维实验室"), ("经济学课", "读书区阿冉")],
    "生活": [("效率工具", "效率工具控"), ("健身指南", "健身课代表")],
    "纪录": [("地球脉动", "纪录片搬运工"), ("宇宙探索", "天文小张")],
}
BALANCED_TITLES = {
    "科技": [("AI 前沿", "AI 观察员"), ("硬核科技", "硬核科技观察"), ("编程实战", "码农老陈"),
             ("数码评测", "数码测评局"), ("行业趋势", "产业笔记"), ("算法图解", "算法小课堂"),
             ("芯片原理", "半导体科普"), ("开源拆解", "开源观察")],
    "知识": [("认知科学", "思维实验室"), ("经济学课", "读书区阿冉"), ("历史冷知识", "历史边角料"),
             ("哲学入门", "哲学十日谈"), ("学习方法", "学习研究所"), ("逻辑学基础", "逻辑小站"),
             ("心理学导论", "心理笔记"), ("社会学概论", "社会学观察")],
    "生活": [("效率工具", "效率工具控"), ("健身指南", "健身课代表"), ("美食简单做", "干饭人小陈"),
             ("收纳整理", "整理师小林"), ("时间管理", "时间管理所"), ("睡眠改善", "睡眠研究所"),
             ("理财入门", "理财小白课"), ("手冲咖啡", "咖啡因摄入者")],
    "娱乐": [("爆笑瞬间", "沙雕图鉴"), ("综艺现场", "综艺切片站"), ("明星八卦", "瓜田观察"),
             ("萌宠搞笑", "猫狗双全"), ("网红挑战", "挑战现场"), ("影视混剪", "混剪工作室"),
             ("音乐现场", "现场收音"), ("脱口秀精选", "脱口秀片段")],
    "游戏": [("高能操作", "手残玩家自救"), ("新游试玩", "独立游戏老王"), ("电竞比赛", "电竞回放"),
             ("通关攻略", "攻略组老李"), ("联机欢乐", "开黑日常"), ("独立游戏", "独立游戏老王"),
             ("游戏设计", "游戏设计笔记"), ("速通挑战", "速通玩家")],
    "纪录": [("地球脉动", "纪录片搬运工"), ("人类简史", "读书区阿冉"), ("宇宙探索", "天文小张"),
             ("文明进程", "文明观察"), ("自然奇观", "自然纪录"), ("深海探秘", "海洋笔记"),
             ("考古发现", "考古现场"), ("工业纪录", "工业视角")],
}
# 样例统一用 B站：混平台会让报告按抖音口径解释（「抖音历史只给 500 条」），
# 但数据里还夹着小红书/YouTube，读起来自相矛盾。
PLATFORMS = ["B站"]

# 标题后缀：让每条标题都不一样，同时保留能看出主题的主干。
# 不加「#95」这种编号——纯编号会被高频词算法切成「间合」这类无意义碎片。
SUFFIX = {
    "娱乐": ["期末周的室友", "我妈以为我在学习", "笑到打鸣", "宿舍名场面", "这波操作我服",
             "沙雕网友图鉴", "笑不活了", "同事发来的", "半夜笑出声", "经典回放"],
    "游戏": ["这操作谁顶得住", "首发实测", "三分钟看懂机制", "我玩了三小时", "新手别踩这个坑",
             "隐藏结局", "联机翻车", "版本更新实测", "这关卡卡了我一周", "速通实录"],
    "科技": ["原来是这样", "拆开看看", "这技术怎么实现的", "行业里没人明说", "一次讲清",
             "从零开始", "背后的原理", "实测数据", "十年演进", "外行也能听懂"],
    "知识": ["第一章", "换个角度讲", "这门课的第一节", "十分钟入门", "老师说重点在这",
             "读完了才懂", "从头捋一遍", "概念拆解", "案例分析", "常见误区"],
    "生活": ["一个人也能做", "宿舍版", "十分钟搞定", "省钱做法", "第一次尝试",
             "坚持了两周", "新手友好", "不用买设备", "懒人版", "实测有用"],
    "纪录": ["第一集", "雨林篇", "深海篇", "这组镜头太难得", "跟着镜头看",
             "三十年记录", "未公开片段", "航拍视角", "从卫星上看", "现场实录"],
}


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


# 深夜连刷状态：真实用户不是均匀地每 4 小时看一条，而是「一个晚上连着刷 5-8 条」。
# 没有这个，「最密集的一段（45 分钟 N 条）」这条最有力的证据在样例里就永远不出现。
# 关键：这里只用已经算出来的随机值做贴合，不额外调 random——多调一次，
# 后面所有行的随机序列都会变，茧房型的熵/收藏率就跑偏了。
_SESSION = {"day": None, "dt": None, "n": 0}


def tighten_night(ts_str):
    """如果上一条也是同一天的深夜记录，把这一条贴近它，形成一段连续观看。"""
    import datetime as _dt
    try:
        t = _dt.datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return ts_str
    if not (t.hour in (22, 23, 0, 1)):
        _SESSION.update(day=None, dt=None, n=0)
        return ts_str
    prev = _SESSION.get("dt")
    if prev and _SESSION["day"] == t.date() and _SESSION["n"] < 7:
        t = prev + _dt.timedelta(minutes=4 + (t.minute % 7))
        _SESSION["n"] += 1
    else:
        _SESSION.update(day=t.date(), n=1)
    _SESSION["dt"] = t
    return t.strftime("%Y-%m-%d %H:%M:%S")


def gen_row(cats, titles, night_bias, finish_rate, save_bias):
    cat = pick_cat(cats)
    base, author = random.choice(titles[cat])
    # 占位消耗：旧版标题是「主干#随机编号」，这里用掉同样一次随机，
    # 保证样例的分类分布/收藏率跟历史版本一致（否则「80% 娱乐」会漂到 75%）。
    random.randint(1, 99)
    dur = random.choice([60, 90, 120, 180, 300, 600, 900])
    finished = 1 if random.random() < finish_rate else 0
    watched = dur if finished else random.randint(10, max(11, int(dur * 0.6)))
    saved = 1 if random.random() < save_bias else 0
    liked = 1 if random.random() < (0.4 if saved else 0.2) else 0
    # 后缀用确定性索引挑，不再多调一次 random——
    # 多一次 random 会顶掉后面所有行的随机序列，茧房型的 80% 娱乐分布会跑掉。
    sfx_list = SUFFIX[cat]
    title = f"{base}｜{sfx_list[(dur + saved * 7 + len(author) * 3 + watched) % len(sfx_list)]}"
    # 设备号同理按作者哈希定，不额外消耗 random
    dev = 1 if (abs(hash(author)) % 10) < 8 else (2 if abs(hash(author)) % 2 else 4)
    return {
        "title": title, "platform": random.choice(PLATFORMS), "category": cat,
        "duration_sec": dur, "watched_sec": watched,
        "watched_at": tighten_night(gen_time(night_bias)) if night_bias else gen_time(night_bias),
        "liked": liked, "saved": saved, "finished": finished,
        "author": author, "author_mid": abs(hash(author)) % 99999,
        "device": dev, "videos": 1, "source": "history",
    }


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def add_binge_sessions(rows, picks=3, size=8):
    """在样例里造几段「一晚连刷」。

    为什么要有：报告里最有说服力的一句是「10-03 凌晨 1:33 到 1:50，17 分钟连刷 5 条」，
    这个数字来自连续观看检测。完全随机撒的时间戳几乎不会凑出这种密度，
    样例跑出来就没有这一段，演示时等于丢掉最有力的证据。

    做法：挑记录最多的几天，把那天整段观看压进 22 点后的半小时里。
    深夜占比会因此略升（白天那几条被挪到夜里），其余指标（熵/多样性/收藏率）不变。
    """
    import datetime as _dt
    by_day = {}
    for i, r in enumerate(rows):
        by_day.setdefault(r["watched_at"][:10], []).append(i)
    groups = sorted(by_day.items(), key=lambda kv: -len(kv[1]))[:picks]
    made = 0
    for day, idxs in groups:
        if len(idxs) < 5:
            continue
        base = _dt.datetime(int(day[:4]), int(day[5:7]), int(day[8:10]), 22, 4, 0)
        for j, i in enumerate(idxs[:size]):
            rows[i]["watched_at"] = (base + _dt.timedelta(minutes=5 * j + 2)).strftime("%Y-%m-%d %H:%M:%S")
        made += 1
    return made


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    cocoon = [gen_row(COCOON_CATS, COCOON_TITLES, True, 0.30, 0.80) for _ in range(N)]
    balanced = [gen_row(BALANCED_CATS, BALANCED_TITLES, False, 0.75, 0.15) for _ in range(N)]
    n_binge = add_binge_sessions(cocoon)
    write_csv(os.path.join(here, "demo_cocoon.csv"), cocoon)
    write_csv(os.path.join(here, "demo_balanced.csv"), balanced)
    print(f"已生成 demo_cocoon.csv ({N} 条，含 {n_binge} 段连刷) 和 demo_balanced.csv ({N} 条)")


if __name__ == "__main__":
    main()
