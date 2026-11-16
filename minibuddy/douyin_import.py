"""抖音观看记录导入。

把「抖音数据导出工具」产出的 JSON 归一化成 minibuddy 的 9 列记录行，
与 B 站采集、CSV 导入共用同一套下游指标链路。

兼容三种输入：
1. 第三方导出工具格式  {"schemaVersion":2, "records":{watch_history:[...], liked_videos:[...]}}
2. 官方「导出个人数据」包里的 JSON（字段未知，走通用嗅探）
3. 任意嵌套 JSON —— 递归找「像记录列表」的数组，按字段别名嗅探

设计取舍（重要）：
- 话题标签不做分类直接当 category 会因为 792 个碎标签让信息熵虚高，所以映射到六类；
- 点赞列表默认不纳入：点赞时间与观看时间不是一回事，811 条集中在 3 天会把时段占比拉偏；
- watched_sec 填 -1（抖音不提供观看进度），与 B 站 progress=-1 的语义一致，
  且 C++ 引擎当前不读取该列（main.cpp 中 idx_watched 被 (void) 掉）。
"""

import datetime
import json
import re

# ---------------------------------------------------------------- 分类映射

# 话题/标题关键词 → 六类（与 samples/*.csv 的分类体系保持一致）
CATEGORY_KEYWORDS = {
    "游戏": [
        "我的世界", "minecraft", "荒野乱斗", "皇室战争", "植物大战僵尸", "元气骑士",
        "绝地求生", "和平精英", "王者荣耀", "英雄联盟", "原神", "蛋仔派对", "第五人格",
        "明日方舟", "塞尔达", "迷你世界", "泰拉瑞亚", "地铁跑酷", "光遇", "魔兽", "红警",
        "游戏", "手游", "端游", "电竞", "通关", "攻略", "副本", "上分", "排位", "吃鸡",
        "csgo", "cs2", "iem", "新赛季", "乒乓球", "球技", "闪身步", "mvp", "mc",
    ],
    "科技": [
        "人工智能", "chatgpt", "javascript", "程序员", "大模型", "黑科技", "机器人",
        "科技", "数码", "手机", "电脑", "笔记本", "显卡", "芯片", "编程", "python",
        "java", "代码", "算法", "开源", "软件", "互联网", "硬件", "评测", "开箱",
        "装机", "无人机", "相机", "摄影", "剪辑", "剪映", "修图", "ai",
        "充电宝", "快充", "wifi", "电子产品", "数码产品", "性价比",
    ],
    "知识": [
        "冷知识", "高等数学", "线性代数", "概率论", "四六级", "公开课", "考研", "高考",
        "中考", "知识", "科普", "学习", "英语", "考试", "数学", "高数", "物理", "化学",
        "生物", "历史", "地理", "政治", "语文", "作文", "背诵", "笔记", "自习", "图书馆",
        "答辩", "论文", "大学", "干货", "教学", "教程", "课程", "老师", "讲课", "解题",
        "公式", "单词", "语法", "口语", "雅思", "托福", "实习", "求职", "简历", "面试",
        "军训", "开学", "宿舍", "校园",
        "水课", "外研社", "入党", "求角", "角度计算", "志愿时长", "学霸", "挂科",
        "晋级", "得奖", "练习题", "复习", "专业", "选修",
    ],
    "纪录": [
        "纪录片", "真实事件", "未解之谜", "国家地理", "历史人物", "纪录", "纪实",
        "案件", "悬疑", "推理", "考古", "自然", "宇宙", "天文", "探索", "揭秘", "bbc",
    ],
    "娱乐": [
        "百亿剧好看", "爱情公寓", "隐秘的角落", "火影忍者", "海贼王", "猫和老鼠",
        "声优都是怪物", "表情包", "轻漫计划", "漫剪", "变身奥义", "演技",
        "搞笑", "沙雕", "段子", "喜剧", "综艺", "明星", "八卦", "影视", "电影",
        "电视剧", "动漫", "动画", "漫画", "番剧", "二次元", "鬼畜", "音乐", "歌曲",
        "翻唱", "舞蹈", "唱跳", "颜值", "网红", "直播", "主播", "轻漫", "名柯",
        "手绘", "画画", "头像", "童年", "热门", "上热门",
        "短剧", "追剧", "漫剧", "一口气看完", "剧情", "红果", "完结", "演技",
        "综艺", "脱口秀", "相声", "小品",
    ],
    "生活": [
        "美食", "做饭", "菜谱", "探店", "好吃", "减肥", "健身", "运动", "跑步",
        "瑜伽", "健康", "养生", "睡眠", "旅行", "旅游", "风景", "宠物", "育儿",
        "亲子", "情感", "恋爱", "婚礼", "家居", "装修", "穿搭", "时尚", "美妆",
        "护肤", "手工", "日常", "vlog", "生活", "记录生活",
        "床帘", "寝室", "舍友", "纯牛奶", "拉面", "零食", "好喝", "回购", "到手",
        "宿舍生活", "军训指南",
    ],
}

_KW_CACHE = None


def _kw_table():
    """按关键词长度降序，保证「猫和老鼠」先于「猫」命中。"""
    global _KW_CACHE
    if _KW_CACHE is None:
        items = []
        for cat, words in CATEGORY_KEYWORDS.items():
            for w in words:
                items.append((w.lower(), cat))
        items.sort(key=lambda x: -len(x[0]))
        _KW_CACHE = items
    return _KW_CACHE


# 六类没命中时的标签兜底。用户 2026-11-16 明确要求：「尽量不要出现其他这个类别，
# 视频也是有标签的吧」——话题标签本身就是一种分类，用它比一律记「其他」更看得见
# 「我到底在刷什么」。只收短而干净的中文标签，避免长句 / 时间戳 / 纯英文脏数据
# 当品类（那只是另一种形式的「无法分类」）。
_TOPIC_NOISE = {
    "日常", "生活", "记录生活", "日常记录", "分享", "热门", "推荐", "原创",
    "我的日常", "今天", "这个", "那个", "视频", "日常vlog", "快乐", "搞笑视频",
    "美好生活", "日常分享", "记录", "随手拍",
}


def _clean_topic(t):
    """把话题标签洗成能当品类显示的短中文词；不合格返回空串。"""
    s = str(t or "").strip().lstrip("#").strip()
    s = re.sub(r"\s+", "", s)
    if not (2 <= len(s) <= 10):
        return ""
    if not re.search(r"[\u4e00-\u9fff]", s):
        return ""
    if s.lower() in _TOPIC_NOISE:
        return ""
    return s


def classify(topics, title=""):
    """话题标签 + 标题 → 品类。六类优先；认不出就用干净标签本身，尽量不落「其他」。"""
    parts = [t for t in (topics or []) if isinstance(t, str)]
    text = " ".join(parts) + " " + (title or "")
    text = re.sub(r"[#@]", " ", text).lower()
    for kw, cat in _kw_table():
        if kw in text:
            return cat
    # 标签兜底：按原顺序取第一个干净的中文话题标签当品类。
    for t in parts:
        c = _clean_topic(t)
        if c:
            return c
    return "其他"


# ---------------------------------------------------------------- 时间处理

_CST = datetime.timezone(datetime.timedelta(hours=8))


def to_local_time(value):
    """统一成 'YYYY-MM-DD HH:MM:SS'（北京时间）。

    C++ 引擎按字符串第 11-12 位取小时算深夜占比，所以必须先把 UTC 转成北京时间，
    否则整份数据会偏 8 小时，「深夜刷」这一维会完全失真。
    """
    if value is None or value == "":
        return ""
    # 数字时间戳：秒 / 毫秒 / 微秒 都能认
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.strip().isdigit()):
        try:
            num = float(value)
        except (TypeError, ValueError):
            return ""
        if num <= 0:
            return ""
        while num > 1e11:  # 毫秒/微秒 → 秒
            num /= 1000.0
        try:
            dt = datetime.datetime.fromtimestamp(num, _CST)
        except (OverflowError, OSError, ValueError):
            return ""
        return dt.strftime("%Y-%m-%d %H:%M:%S")

    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.datetime.fromisoformat(text)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                dt = datetime.datetime.strptime(text[:19], fmt)
                break
            except ValueError:
                continue
        else:
            return ""
    if dt.tzinfo is not None:
        dt = dt.astimezone(_CST).replace(tzinfo=None)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------- 字段嗅探

TITLE_KEYS = ["title", "视频标题", "作品标题", "desc", "名称", "标题"]
AUTHOR_KEYS = ["author", "作者", "nickname", "作者昵称", "up主", "creator"]
TIME_KEYS = ["occurredAt", "watched_at", "观看时间", "时间", "date", "create_time",
             "view_at", "timestamp", "lastViewTime"]
DURATION_KEYS = ["durationSeconds", "duration", "时长", "视频时长", "duration_sec"]
TOPIC_KEYS = ["topics", "话题", "tags", "tag_name", "hashtags"]


def _first_value(obj, keys):
    for k in keys:
        if k in obj and obj[k] not in (None, "", []):
            return obj[k]
    # 大小写不敏感兜底
    low = {str(k).lower(): v for k, v in obj.items()}
    for k in keys:
        v = low.get(k.lower())
        if v not in (None, "", []):
            return v
    return None


def _scalar(value):
    """只取标量，避免把 {"url_list":[...]} 这类对象塞进 CSV。"""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        for item in value:
            got = _scalar(item)
            if got:
                return got
        return ""
    if isinstance(value, dict):
        for key in ("url_list", "name", "text", "title", "value"):
            if key in value:
                got = _scalar(value[key])
                if got:
                    return got
        return ""
    return ""


def _to_int(value, default=0):
    try:
        return int(float(str(value).strip() or default))
    except (TypeError, ValueError):
        return default


def _to_topics(value):
    if isinstance(value, list):
        return [t for t in (_scalar(v) for v in value) if t]
    if isinstance(value, str):
        return [t.strip() for t in re.split(r"[,，\s]+", value) if t.strip()]
    return []


# ---------------------------------------------------------------- 记录构造

def _build_row(item, platform, source, saved, liked, finished_key=None):
    """把一条原始记录转成 9 列 + author + source。"""
    title = _scalar(_first_value(item, TITLE_KEYS))
    if not title:
        return None
    topics = _to_topics(_first_value(item, TOPIC_KEYS))
    author = _scalar(_first_value(item, AUTHOR_KEYS)) or "未知"
    when = to_local_time(_first_value(item, TIME_KEYS))
    duration = _to_int(_first_value(item, DURATION_KEYS))

    if finished_key and finished_key in item:
        finished = 1 if item[finished_key] is True else 0
    elif "finished" in item or "watchCompleted" in item:
        finished = 1 if (item.get("finished") or item.get("watchCompleted")) is True else 0
    else:
        finished = 0

    return {
        "title": title,
        "platform": platform,
        "category": classify(topics, title),
        "duration_sec": duration,
        "watched_sec": -1,          # 抖音不提供观看进度，语义同 B 站 progress=-1
        "watched_at": when,
        "liked": liked,
        "saved": saved,
        "finished": finished,
        "author": author,
        "source": source,
    }


# 第三方工具 records 下的三个分区 → (source, saved, liked)
PART_MAP = {
    "watch_history": ("history", 0, 0),
    "liked_videos": ("like", 0, 1),
    # fav 是引擎契约（source != "fav" 即视为观看历史），不要改成 favorite
    "favorite_videos": ("fav", 1, 0),
}


def _looks_like_records(value):
    return (isinstance(value, list) and len(value) >= 1
            and isinstance(value[0], dict)
            and _first_value(value[0], TITLE_KEYS) is not None)


def _find_record_lists(node, depth=0, path=""):
    """递归找「像记录列表」的数组，用于未知结构的通用兜底。"""
    found = []
    if depth > 6:
        return found
    if isinstance(node, dict):
        for key, value in node.items():
            found.extend(_find_record_lists(value, depth + 1, f"{path}.{key}"))
    elif isinstance(node, list):
        if _looks_like_records(node):
            found.append((path, node))
        else:
            for index, value in enumerate(node[:3]):
                found.extend(_find_record_lists(value, depth + 1, f"{path}[{index}]"))
    return found


def parse(obj, include_liked=False, platform="抖音"):
    """解析 JSON（已 load 成对象）。

    返回 (rows, meta)。rows 为空时 meta["error"] 说明原因。
    """
    rows, meta = [], {
        "platform": platform,
        "parts": {},
        "skipped": {},
        "unknown_category": 0,
        "warnings": [],
    }

    records = obj.get("records") if isinstance(obj, dict) else None
    if isinstance(records, dict) and records:
        # 1) 第三方导出工具格式
        for part, items in records.items():
            if not isinstance(items, list) or not items:
                continue
            if part == "liked_videos" and not include_liked:
                meta["skipped"][part] = len(items)
                continue
            source, saved, liked = PART_MAP.get(part, ("history", 0, 0))
            got = 0
            for item in items:
                if not isinstance(item, dict):
                    continue
                row = _build_row(item, platform, source, saved, liked)
                if row:
                    rows.append(row)
                    got += 1
            meta["parts"][part] = got
    else:
        # 2) 未知结构：递归嗅探
        lists = _find_record_lists(obj)
        if not lists:
            meta["error"] = ("没找到可识别的记录列表。需要含 title/视频标题 等字段的记录数组，"
                             "或第三方工具导出的 records.watch_history 结构。")
            return [], meta
        for path, items in lists:
            got = 0
            for item in items:
                row = _build_row(item, platform, "history", 0, 0)
                if row:
                    rows.append(row)
                    got += 1
            if got:
                meta["parts"][path or "(root)"] = got

    if not rows:
        meta["error"] = "识别到记录列表，但没有任何一条含标题的记录。"
        return [], meta

    # 去重：同一视频在同一秒内的重复记录只留一条
    seen, unique = set(), []
    for row in rows:
        key = (row["title"], row["watched_at"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)

    # 第二轮：作者兜底。同一个创作者的内容通常垂直，用该作者已确定分类的众数
    # 回填认不出来的那些，比一律记「其他」更接近真实兴趣分布。
    author_votes = {}
    for row in unique:
        if row["category"] != "其他" and row["author"] != "未知":
            author_votes.setdefault(row["author"], {})
            votes = author_votes[row["author"]]
            votes[row["category"]] = votes.get(row["category"], 0) + 1
    filled = 0
    for row in unique:
        if row["category"] == "其他" and row["author"] in author_votes:
            votes = author_votes[row["author"]]
            row["category"] = max(votes.items(), key=lambda kv: kv[1])[0]
            filled += 1
    meta["filled_by_author"] = filled
    meta["unknown_category"] = sum(1 for r in unique if r["category"] == "其他")
    if meta["skipped"]:
        for part, count in meta["skipped"].items():
            meta["warnings"].append(
                f"{part} 的 {count} 条记录未纳入：点赞/收藏时间与观看时间含义不同，"
                f"混入会把时段分布带偏。需要的话可单独分析。"
            )
    if meta["unknown_category"]:
        pct = meta["unknown_category"] * 100 // max(1, len(unique))
        meta["warnings"].append(
            f"有 {meta['unknown_category']} 条（{pct}%）话题无法归类，已记为「其他」。"
            f"这部分占比过高会让多样性指标偏乐观。"
        )
    return unique, meta


def parse_text(text, include_liked=False, platform="抖音"):
    """从文本解析（供 app.py 直接调用）。"""
    text = (text or "").lstrip("\ufeff").strip()
    if not text:
        return [], {"error": "文件是空的"}
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        return [], {"error": f"不是合法 JSON：{exc}"}
    return parse(obj, include_liked=include_liked, platform=platform)
