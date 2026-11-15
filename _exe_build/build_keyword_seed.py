"""一次性：为关键词资源池抓一份**真实视频**快照。

只在这里联网跑一次，产物 minibuddy/workspace/keyword_cache.seed.json 随包分发；
软件运行断网时用它补位，绝不生成标题 / 作者 / 链接。
用法： python _exe_build/build_keyword_seed.py
"""
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from minibuddy.tools import creator_hunt as H          # noqa: E402
from minibuddy.tools import interests as I             # noqa: E402
from minibuddy.tools import keyword_pool as K          # noqa: E402

PER_GROUP = 8           # 每大类备 8 个常见词，覆盖默认门牌 + 常出现的熟词
PER_WORD = 4            # 每个词留 4 条真视频，够补 2 条且可跨栏去重

FIELDS = ("title", "author", "mid", "bvid", "sec", "duration", "play", "fav",
          "like", "dm", "fav_rate", "pubdate", "typename", "tag")


def main():
    H.reset()
    fans = H._read_json(H._seed_fans_path())
    try:
        fans.update(H._read_json(H._fans_path()))
    except Exception:
        pass

    words = []
    for g in I.GROUP_ORDER:
        got = []
        for w in I.GROUPS.get(g, ()):
            if w in I._FRAGMENT or len(w) < 2:
                continue
            got.append((w, g))
            if len(got) >= PER_GROUP:
                break
        words.extend(got)
    # 默认门牌（无命中画像时用的那 24 个词）必须都在
    for c in K.cards(None, per_group=3):
        if (c["word"], c["group"]) not in words:
            words.append((c["word"], c["group"]))

    out, empty = {}, []
    for i, (w, g) in enumerate(words):
        raw = []
        try:
            raw = H.search_wide(w, pages=(1,), fresh=False, min_sec=60) or []
        except Exception as e:
            print("  ! %s %s" % (w, type(e).__name__))
        good = [v for v in raw if K._ok(v, w, g)]
        if len(good) < PER_WORD:
            try:
                more = H.search_wide(w, pages=(2,), fresh=False, min_sec=60) or []
            except Exception:
                more = []
            seen = {v.get("bvid") for v in good}
            good += [v for v in more if K._ok(v, w, g) and v.get("bvid") not in seen]
        good.sort(key=lambda v: -K._quality(v, w))
        keep = []
        for v in good[:PER_WORD]:
            x = {k: v.get(k) for k in FIELDS}
            f = fans.get(str(x.get("mid"))) or {}
            x["_fans"] = H._int(f.get("fans") if isinstance(f, dict) else f)
            keep.append(x)
        if not keep:
            empty.append(w)
        else:
            out[w] = keep
        print("[%2d/%d] %-10s %s → %d 条" % (i + 1, len(words), g, w, len(keep)))

    path = K._seed_path()
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    os.replace(tmp, path)
    print("\n写入 %s：%d 个词 / %d 条真视频 / %.1f KB"
          % (path, len(out), sum(len(v) for v in out.values()),
             os.path.getsize(path) / 1024.0))
    print("无结果的词（不编内容，运行时跳过）：", "、".join(empty) or "无")


if __name__ == "__main__":
    main()
