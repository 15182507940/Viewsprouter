# -*- coding: utf-8 -*-
"""每日一破 + 打卡（外部插件，随包铺到用户插件目录）。

这是一个真正放在「外部插件目录」里的 Skill，不在 tools/ 内置目录：
  · 源码树：工程根 plugins/ 下，被 registry 自动发现；
  · 冻结包：启动时由 runtime_paths.bootstrap() 铺到
    %LOCALAPPDATA%\\Viewsprouter\\exe\\workspace\\plugins\\ 再被发现。
现场演示插件化时，指着这张卡说「它是从插件目录读进来的，删掉就没了」即可。

做什么
------
1. today   —— 从离线种子里按日期挑一条「今天看什么」，同一天结果稳定（换天自动换），
              质量按播放/收藏率/时长硬门槛过滤，不做猎奇标题。
2. checkin —— 打卡今天的推荐，写入用户目录的 daily_break.json（不随包外发），
              算连续天数；同一天重复打卡不会重复计数。
3. status  —— 只看当前进度（连续天数、累计天数、最近打卡日期）。

纯规则、不调大模型——「连续第 7 天」这种数字必须每次算得一样，不能让模型自由发挥。
"""
import datetime
import hashlib
import json
import os
import random

import runtime_paths as P

from tools.base import Tool

_STATE = "daily_break.json"
_MIN_PLAY = 200000        # 入口门槛：低于 20 万播放的不推
_MIN_FAV_RATE = 0.010     # 收藏率 1%
_MIN_SEC = 480            # 8 分钟以上，破茧要看深内容


def _state_path():
    """打卡记录写用户目录，绝不写工程目录（避免随包外发本机痕迹）。"""
    d = getattr(P, "USER_DIR", "") or os.path.dirname(os.path.abspath(__file__))
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass
    return os.path.join(d, _STATE)


def _load_state():
    try:
        with open(_state_path(), encoding="utf-8") as f:
            d = json.load(f) or {}
        if not isinstance(d.get("dates"), list):
            d["dates"] = []
        return d
    except Exception:
        return {"dates": []}


def _save_state(d):
    try:
        with open(_state_path(), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"[每日一破] 打卡写入失败：{type(e).__name__}: {e}")
        return False


def _seed_files():
    """种子可能来自只读区（源码树）或用户缓存区（冻结包），两处都找。"""
    dirs = []
    for key in ("USER_WS", "RES_WS"):
        d = getattr(P, key, "") or ""
        if d and d not in dirs:
            dirs.append(d)
    dirs.append(os.path.dirname(os.path.abspath(__file__)))
    out = []
    for d in dirs:
        for fn in ("hunt_cache.seed.json", "keyword_cache.seed.json", "hunt_cache.json"):
            p = os.path.join(d, fn)
            if os.path.isfile(p) and p not in out:
                out.append(p)
    return out


def _videos():
    """把多种种子结构摊平成视频列表，按 bvid 去重。"""
    seen, out = set(), []
    for path in _seed_files():
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            continue
        buckets = []
        if isinstance(data, dict):
            for v in data.values():
                if isinstance(v, dict) and isinstance(v.get("videos"), list):
                    buckets.append(v["videos"])
                elif isinstance(v, list):
                    buckets.append(v)
        elif isinstance(data, list):
            buckets.append(data)
        for bucket in buckets:
            for v in bucket:
                if not isinstance(v, dict):
                    continue
                bv = str(v.get("bvid") or "").strip()
                if not bv or bv in seen:
                    continue
                seen.add(bv)
                v["bvid"] = bv
                out.append(v)
    return out


def _fav_rate(v):
    try:
        r = float(v.get("fav_rate") or 0)
        if r >= 0.01:
            return r
    except (TypeError, ValueError):
        pass
    try:
        fav, play = float(v.get("fav") or 0), float(v.get("play") or 0)
        return fav / play if play > 0 else 0.0
    except (TypeError, ValueError):
        return 0.0


def _pool(topic=""):
    """硬门槛过滤 + 主题实词命中（只看标题，不看 tag）。"""
    key = (topic or "").strip()
    out = []
    for v in _videos():
        try:
            play = float(v.get("play") or 0)
            sec = float(v.get("sec") or 0)
        except (TypeError, ValueError):
            continue
        if play < _MIN_PLAY or sec < _MIN_SEC or _fav_rate(v) < _MIN_FAV_RATE:
            continue
        title = str(v.get("title") or "")
        if not title:
            continue
        if key and key not in title:
            continue
        out.append(v)
    return out


def _today_str():
    return datetime.date.today().isoformat()


def _pick(pool, day, topic=""):
    """按日期做稳定伪随机：同一天同一条，换天自动换——不是每次刷新乱跳。"""
    if not pool:
        return None
    seed = "|".join([day, topic or "", str(len(pool))])
    rnd = random.Random(int(hashlib.md5(seed.encode("utf-8")).hexdigest(), 16))
    return rnd.choice(pool)


def _streak(dates):
    """从今天（或昨天，今天还没打卡时）往前数连续天数。"""
    if not dates:
        return 0
    have = set(str(d) for d in dates)
    cur = datetime.date.today()
    if cur.isoformat() not in have:
        cur -= datetime.timedelta(days=1)
    n = 0
    while cur.isoformat() in have:
        n += 1
        cur -= datetime.timedelta(days=1)
    return n


def _card(v):
    bv = v.get("bvid", "")
    return {
        "title": str(v.get("title") or "")[:120],
        "author": str(v.get("author") or "")[:40],
        "bvid": bv,
        "url": f"https://www.bilibili.com/video/{bv}" if bv else "",
        "duration": str(v.get("duration") or ""),
        "play": int(float(v.get("play") or 0)),
        "fav_rate": round(_fav_rate(v), 4),
    }


class DailyBreak(Tool):
    name = "daily_break"
    display_name = "每日一破"
    category = "交互"
    description = (
        "每天推荐一条「今天看什么」的破茧内容，并可打卡记录连续天数。"
        "用户说「今天看什么」「每日一破」「打卡」「我连续几天了」「换个方向」时调用。"
        "mode=today 出推荐，mode=checkin 打卡今天这条，mode=status 只看进度；"
        "topic 可指定想看的方向（标题里真会出现的实词，如 哲学 / 桥梁 / 疫苗）。"
    )
    parameters = {
        "mode": {"type": "string", "description": "today / checkin / status，默认 today"},
        "topic": {"type": "string", "description": "可选：想看的方向实词"},
    }
    needs = ()

    def run(self, mode="today", topic="", **_):
        mode = (mode or "today").strip().lower()
        st = _load_state()
        dates = sorted(str(d) for d in st.get("dates") if str(d))
        day = _today_str()

        if mode == "status":
            n = _streak(dates)
            last = dates[-1] if dates else "—"
            return {
                "ok": True,
                "summary": f"已连续打卡 {n} 天，累计 {len(dates)} 天，最近一次 {last}。",
                "data": {"streak": n, "total": len(dates), "last": last},
                "artifacts": [],
            }

        pool = _pool(topic)
        if not pool:
            return {
                "ok": False,
                "summary": f"没找到符合质量门槛的「{topic or '破茧'}」内容，换个方向试试。",
                "data": {}, "artifacts": [],
            }
        pick = _pick(pool, day, topic)
        card = _card(pick)

        if mode == "checkin":
            if day not in dates:
                dates.append(day)
                st["dates"] = sorted(dates)
                st["last_topic"] = (topic or "").strip()
                if not _save_state(st):
                    return {"ok": False, "summary": "打卡写入失败，请稍后重试",
                            "data": {}, "artifacts": []}
            n = _streak(dates)
            return {
                "ok": True,
                "summary": f"打卡成功，连续第 {n} 天。今天看：{card['title'][:40]}",
                "data": {"card": card, "streak": n, "total": len(dates), "checked": True},
                "artifacts": [],
            }

        # today：出推荐，同时把当前进度带回去（未打卡时显示昨天的连续天数）
        n = _streak(dates)
        checked = day in dates
        return {
            "ok": True,
            "summary": (f"今日一破：{card['title'][:46]} —— {card['author']}（{card['duration']}）。"
                        f"看完整理一句收获，回来打卡。"),
            "data": {"card": card, "streak": n, "total": len(dates),
                     "checked_today": checked, "pool_size": len(pool)},
            "artifacts": [],
        }
