"""生成两份预览 + 一份分类清单，并做逐条核验（只读代码常量与真实数据）。

用法： python _exe_build/build_preview.py
产物放在副本根目录（分发目录），不写进源码树之外的地方。
"""
import copy
import html
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.dirname(ROOT)                  # Viewsprouter (副本)/
sys.path.insert(0, ROOT)

from minibuddy.tools import creator_hunt as H        # noqa: E402
from minibuddy.tools import interests as I           # noqa: E402
from minibuddy.tools import keyword_pool as K        # noqa: E402
from minibuddy.tools import bubble_map as B          # noqa: E402
from minibuddy.tools.make_report import MakeReport   # noqa: E402

DEMO = os.path.join(ROOT, "minibuddy", "workspace", "demo_cocoon.json")


def load_ev():
    d = json.load(io.open(DEMO, encoding="utf-8"))
    ev = dict(d["evidence"])
    ev["topic_clusters"] = list(ev.get("topic_clusters") or [])
    ev["cat_samples"] = list(ev.get("cat_samples") or [])
    # 模拟一个真有命中词的画像：这几条是检测记录里的真实标题形态
    ev["cat_samples"].append({"cat": "生活", "share": 0.2, "titles": [
        "秋冬通勤穿搭 10 套，显瘦又保暖",
        "羽毛球杀球发力教学，别再用手臂硬抡",
        "原神 4.0 版本剧情梳理",
        "手冲咖啡的萃取比例到底怎么定",
        "烘焙入门：面团为什么发不起来",
    ]})
    return d, ev


def food_heavy_ev(d):
    """造一个「美食看得多」的对照画像，专门验证破茧优先是否真的生效。

    用户原话：「我看了美食比较多，结果你就推一堆美食？」——这条对照
    必须是 8 类里只有美食有命中，才能看出旧口径（熟词优先）与新口径的差别。
    """
    ev = copy.deepcopy(d["evidence"])
    titles = [
        "火锅底料怎么炒才香", "川菜回锅肉的家常做法", "日式拉面汤底熬制",
        "寿司入门：醋饭的温度", "烤肉腌料配方", "芝士焗饭", "披萨面团发酵",
        "汉堡肉饼", "巧克力调温", "意大利面酱汁", "韩式拌饭", "泡菜发酵",
        "素食高汤", "豆腐料理", "天妇罗挂糊",
    ]
    ev["cat_samples"] = [{"cat": "美食", "share": 0.92, "titles": titles}]
    for c in (ev.get("topic_clusters") or []):
        c["titles"] = titles[:3]
    ev["title_keywords"] = [["火锅", 52], ["川菜", 50], ["拉面", 47],
                            ["寿司", 40], ["烤肉", 24]]
    for a in (ev.get("author_focus") or []):
        a["sample"] = titles[0]
    ev["saved_titles"] = []
    ev["fav_unwatched"] = []
    return ev


def render_report(d, ev, pool, name):
    mr = MakeReport()
    h, meta, _poster = mr._build_html(
        d["metrics"], d.get("psych", ""), d.get("resources", []),
        d.get("plan", []), d.get("method", []), d.get("check", ""),
        d.get("identity", ""), ev, pool=pool, hot=d.get("hot", []),
        fresh=d.get("fresh", []), rid="preview-20261114", asks=d.get("asks"),
        dialog=d.get("dialog"))
    p = os.path.join(OUT, name)
    with io.open(p, "w", encoding="utf-8") as f:
        f.write(h)
    # 旧预览文件名用户已经熟悉，一并覆盖，免得点开旧链接又看到上一版的
    # 跨领域方向和伪造的抖音占位条目。
    legacy = {"资源池-关键词分类-断网预览.html": "资源池-断网补位预览.html",
              "资源池-关键词分类-预览.html": "资源池分支版面-预览.html"}.get(name)
    if legacy:
        with io.open(os.path.join(OUT, legacy), "w", encoding="utf-8") as f:
            f.write(h)
    return p, h, meta


def check_pool(pool, label):
    """每一栏的每一条，标题必须真的出现栏名那个词（抖音条目也一视同仁）。"""
    bad, total, ndy = [], 0, 0
    for g in pool:
        w = str(g.get("label") or "")
        for it in g.get("items") or []:
            total += 1
            if it.get("dy"):
                ndy += 1
            t = (it.get("video") or {}).get("title") or ""
            if not K.match(w, t):
                bad.append((w, t[:50]))
    print("  [%s] %d 栏 / %d 条（抖音 %d）/ 不对应 %d" %
          (label, len(pool), total, ndy, len(bad)))
    for x in bad[:5]:
        print("    ! 不对应:", x)
    return bad


def classify_html(pool, ev, seed_stat):
    st = I.stats()
    cards = K.cards(ev, per_group=3)
    prof = B.profile(ev)
    by_word = {g["label"]: g for g in pool if g.get("keyword")}
    fam = {}
    for t in I.detect(ev, topn=80).get("tags") or []:
        gs = t.get("groups") or []
        if gs:
            fam[t["tag"]] = t.get("n") or 0

    e = html.escape
    parts = [
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<title>信息破茧 · 关键词分类清单</title><style>",
        "body{font-family:'PingFang SC','Microsoft YaHei',sans-serif;background:#f6f9f8;",
        "color:#1f2937;margin:0;padding:28px 16px;line-height:1.7}",
        ".wrap{max-width:920px;margin:0 auto;background:#fff;border-radius:14px;",
        "padding:30px 34px;box-shadow:0 8px 30px rgba(15,118,110,.08)}",
        "h1{font-size:25px;margin:0 0 4px;color:#0f766e}",
        ".sub{color:#64748b;font-size:13px;margin-bottom:18px}",
        ".note{background:#f0f9f6;border-left:3px solid #14b8a6;padding:12px 16px;",
        "border-radius:8px;font-size:13px;color:#334155;margin:14px 0 22px}",
        ".stats{display:flex;gap:12px;flex-wrap:wrap;margin:0 0 24px}",
        ".stat{flex:1;min-width:150px;background:#f8faf9;border:1px solid #e2e8f0;",
        "border-radius:10px;padding:12px 14px}",
        ".stat b{display:block;font-size:22px;color:#0f766e}",
        ".stat span{font-size:12px;color:#64748b}",
        "h2{font-size:17px;margin:26px 0 10px;border-left:3px solid #0f766e;padding-left:9px}",
        "table{width:100%;border-collapse:collapse;font-size:12.5px}",
        "td,th{border-bottom:1px solid #eef2f4;padding:8px 9px;text-align:left;vertical-align:top}",
        "th{color:#0f766e;font-weight:700;background:#f8faf9}",
        "details{border:1px solid #e2e8f0;border-radius:10px;margin:0 0 9px;overflow:hidden}",
        "summary{cursor:pointer;padding:10px 14px;font-weight:700;background:#f8faf9;font-size:14px}",
        ".body{padding:12px 14px}",
        ".words{font-size:12px;color:#475569;word-break:break-all;line-height:2}",
        ".kw{display:inline-block;background:#eaf7f3;color:#0f766e;border:1px solid #a7d8cc;",
        "border-radius:99em;padding:2px 9px;margin:0 4px 5px 0;font-size:12px}",
        ".row{font-size:12px;color:#475569;margin:3px 0 8px;padding-left:10px}",
        ".ok{color:#0f766e;font-weight:700}",
        "</style></head><body><div class='wrap'>",
        "<h1>关键词分类清单</h1>",
        "<div class='sub'>信息破茧 · 2026-11-15 更新 · 数据全部从副本内代码常量与真实视频快照读出</div>",
        "<div class='note'><b>本轮口径：资源池不跨领域。</b>"
        "8 大类 → 关键词 → 用这个词在 B 站（和抖音）搜到的真视频；"
        "每一条的标题都必须真的出现栏名那个词（或人工标过的别名）。"
        "不再有「熟词当门牌、里面装社会学 / 战争史」的跨领域方向节点，"
        "也没有「其它跨领域方向」平铺区。2026-11-15 起报告只保留这一张资源池，不再另设跨领域路线。"
        "断网时用随包真实视频快照补齐，不编内容、不画空栏。</div>",
        "<div class='stats'>",
        "<div class='stat'><b>%d</b><span>去重后关键词（8 大类）</span></div>" % st["tags"],
        "<div class='stat'><b>%d</b><span>别名写法（不重复计数）</span></div>" % st["aliases"],
        "<div class='stat'><b>%d</b><span>本轮关键词栏目</span></div>" % len(cards),
        "<div class='stat'><b>%d 词 / %d 条</b><span>随包真实视频快照</span></div>"
        % (seed_stat["words"], seed_stat["videos"]),
        "</div>",
        "<h2>一、本轮修正明细</h2><table><tr><th>类别</th><th>做了什么</th></tr>",
        "<tr><td>不跨领域</td><td>资源池数据层换成 keyword_pool：每栏＝一个用户给的关键词；"
        "删掉树枝里的跨领域方向节点、「跨领域」箭头、下方「其它跨领域方向」平铺区；"
        "树枝只画 8 大类 → 关键词 → 该词的真视频</td></tr>",
        "<tr><td>逐条对应</td><td>标题实词校验（含别名归一化）＋分区白名单/黑名单＋"
        "播放地板＋原创号＋反垃圾/反借题/反串味；搜不到就只留标签，不画空节点、"
        "不写「没抓到合格内容」，也不拿别处的高播放片凑数</td></tr>",
        "<tr><td>必须有内容</td><td>每个大类 3 个关键词栏目；本轮现场按词实抓，"
        "断网/窄词搜空时由随包真实视频快照补位（%d 词 / %d 条真视频，带真 BV 号、播放、收藏）"
        "</td></tr>" % (seed_stat["words"], seed_stat["videos"]),
        "<tr><td>来源多样</td><td>同一批关键词同时搜 B 站与抖音；抖音条目<b>按词挂回</b>"
        "它对应的那一栏，和 B 站条目并列、逐条标「抖音·站内搜索」，不再把不同词的结果"
        "倒进一个「抖音·关键词搜索」大锅。软件自启独立 profile 浏览器，首次登录一次后长期复用</td></tr>",
        "<tr><td>抖音质量</td><td>每条都要复核标题真的出现该词；时长 ≥ 45 秒、点赞 ≥ 1500 "
        "或收藏 ≥ 300，并拦整活 / 猎奇 / 游戏对战实况 / 带货 / 短剧 / 引流 / "
        "平台活动投稿（4 个以上话题标签又没有任何教学解析标记）；"
        "同词多条候选时优先挑教学 / 解析类。对不上词的一律丢掉，不为凑数硬塞</td></tr>",
        "<tr><td>卡片动效</td><td>资源池分支版面的 .br-g / .br-node / .res-src 补进报告动效选择器，"
        "保留跟随触摸位置的 3D 倾斜透视与松手 spring 阻尼回正；"
        "<b>按反馈撤掉夸张的径向反光 / 斜向白刃</b></td></tr>",
        "<tr><td>破茧优先</td><td>2026-11-15：旧口径「熟词优先」会让偏食用户先看见一整片"
        "自己看过的东西，等于加固茧房。现改为每个大类最多 1 个熟词栏，"
        "空白大类排在前、每栏按「茧外 → 半步 → 茧内」排，并加 8 类命中分布图、"
        "3 个破茧起点与按距离筛选。<b>只改顺序与标注，不改任何一栏的词与视频</b></td></tr>",
        "</table>",
        "<h2>二、8 大类 · 关键词栏目与逐条核验</h2>",
    ]
    for g in I.GROUP_ORDER:
        ws = I.GROUPS.get(g, ())
        gcs = [c for c in cards if c["group"] == g]
        rows = []
        for c in gcs:
            w = c["word"]
            items = (by_word.get(w) or {}).get("items") or []
            flag = B.zone(c["word"], g, prof).get("zone_label", "未判定")
            if items:
                lines = "".join(
                    '<div class="row">· %s <span class="ok">✓ 命中「%s」</span></div>'
                    % (e((it.get("video") or {}).get("title") or "")[:70], e(w))
                    for it in items)
            else:
                lines = '<div class="row">（本轮这一词没搜到合格内容，只保留标签，不画空节点）</div>'
            rows.append('<div style="margin:6px 0 12px"><span class="kw">%s · %s</span>%s</div>'
                        % (e(w), flag, lines))
        parts.append(
            "<details open><summary>%s · %d 个关键词 · 本轮 %d 栏</summary><div class='body'>"
            % (e(g), len(ws), len(gcs))
            + "".join(rows)
            + "<div class='words'><b>全部关键词（%d，已去重）</b><br>%s</div></div></details>"
            % (len(ws), e(" · ".join(ws))))
    parts.append("<h2>三、口径说明</h2><div class='note'>"
                 "分类词表仍然完整保留 %d 个词（用户给的那批），只是资源池不再拿它们"
                 "去反查「破茧方向」。2026-11-15 起报告里那条跨领域路线整节已移除，"
                 "资源池就是唯一的内容出口，不会在资源池里悄悄换掉内容。</div>" % st["tags"])
    parts.append("</div></body></html>")
    return "".join(parts)


def main():
    d, ev = load_ev()
    seed_stat = K.stats()

    # ① 断网路径：只用随包真实视频快照
    H._OFFLINE["down"] = True
    H.reset()
    offline = K.build(ev)
    bad1 = check_pool(offline, "断网补位")
    p1, h1, _ = render_report(d, ev, offline, "资源池-关键词分类-断网预览.html")

    # ② 联网路径：本轮现场按词实抓
    H._OFFLINE["down"] = False
    H.reset()
    live = K.build(ev)
    bad2 = check_pool(live, "本轮实抓")
    p2, h2, _ = render_report(d, ev, live, "资源池-关键词分类-预览.html")

    # ③ 分类清单
    p3 = os.path.join(OUT, "分类清单-20261114.html")
    with io.open(p3, "w", encoding="utf-8") as f:
        f.write(classify_html(live, ev, seed_stat))

    # ④ 美食偏食对照：用户问「我看了美食比较多，结果你就推一堆美食？」
    #    这份预览专门验证新口径在这个最极端的画像上到底改没改。
    food_ev = food_heavy_ev(d)
    H._OFFLINE["down"] = True
    H.reset()
    food_pool = K.build(food_ev)
    bad3 = check_pool(food_pool, "美食偏食对照")
    p4, h4, food_meta = render_report(
        d, food_ev, food_pool, "破茧优先-美食型对照预览.html")
    food_prof = B.profile(food_ev)
    food_tree = I.branches(food_ev, food_pool)
    print("\n[美食偏食画像] 覆盖 %d/8 类 / 空白 %d 类 / 头部占比 %.0f%% / 浓度 %d"
          % (food_prof["covered"], food_prof["blank"],
             food_prof["top_share"] * 100, food_prof["narrow"]))
    print("  大类顺序：%s" % " → ".join(b["group"] for b in food_tree))
    print("  破茧起点：%s" % "、".join(
        "%s/%s" % (s["group"], s["word"]) for s in B.starts(food_tree)))

    tree = I.branches(ev, live)
    print("\n树枝：%d 根 / 有内容的关键词节点 %d / 方向节点 %d" %
          (len(tree), sum(1 for b in tree for t in b["tags"] if t["items"]),
           sum(len(b.get("dirs") or []) for b in tree)))
    for b in tree:
        print("  %-6s %d 栏 / %d 条" %
              (b["group"], len(b["tags"]),
               sum(len(t["items"]) for t in b["tags"])))

    for name, h in (("断网预览", h1), ("联网预览", h2)):
        sel = "var SEL = " in h and ".br-node" in h and ".br-g" in h
        print("\n[%s] FX 选择器含树枝卡=%s / 反光层=%d / 抖音大锅=%d / "
              "跨领域字样=%d / 没抓到合格内容=%d / 空节点=%d / "
              "spring=%s / 倾斜变量=%d" %
              (name, sel, h.count(".fx::after"),
               h.count("同一批词，抖音站内也搜了一遍"), h.count("跨领域"),
               h.count("没抓到合格内容"), h.count("br-empty"),
               "K = 180, C = 12" in h, h.count("--rx")))
    print("\n不对应条目：断网 %d / 联网 %d / 美食对照 %d"
          % (len(bad1), len(bad2), len(bad3)))
    print("产物：\n  %s\n  %s\n  %s\n  %s" % (p1, p2, p3, p4))
    assert not bad1 and not bad2 and not bad3, "存在标题与关键词不对应的条目"
    assert all(not (b.get("dirs") or []) for b in tree), "树枝里还有跨领域方向节点"
    for h in (h1, h2, h4):
        assert ".fx::after" not in h and "--gx" not in h, "卡片反光层还在"
        assert "同一批词，抖音站内也搜了一遍" not in h, "抖音大杂烩块还在"
        assert "K = 180, C = 12" in h and "--rx" in h, "倾斜或 spring 回正被误删"
        # 破茧优先层：地图 / 三步 / 距离徽标 / 筛选脚本，四样缺一不可
        assert "先看清你的茧有多大" in h, "茧房地图没渲染"
        assert "先走这三步" in h and h.count("start-card z-") >= 3, "破茧起点不足 3 条"
        assert 'id="zone-filter"' in h and "data-zone=" in h, "距离筛选没渲染"
        assert "getElementById(\"zone-filter\")" in h, "筛选脚本没内联进报告"
        assert "从你常看的「" not in h, "导语还在把用户按回茧里"

    # 美食偏食用户：8 类里只有美食有命中，熟词栏最多 1 个/类，
    # 且美食绝不能排在最前面——这正是用户这次提的问题。
    assert food_prof["valid"] and food_prof["covered"] == 1, "对照画像不够偏食"
    assert food_prof["top_group"] == "美食", "对照画像的头部类不对"
    fam_per_group = {}
    for c in K.cards(food_ev, per_group=3):
        if c["hit"]:
            fam_per_group[c["group"]] = fam_per_group.get(c["group"], 0) + 1
    assert all(n <= K.FAMILIAR_CAP for n in fam_per_group.values()), "熟词栏超过上限"
    first3 = [b["group"] for b in food_tree[:3]]
    assert "美食" not in first3, "偏食用户的美食大类仍排在最前"
    assert all((b.get("bubble") or {}).get("cold") for b in food_tree[:3]), \
        "最前的三类不是空白大类"
    assert all(s["zone"] in ("outside", "edge")
               for s in B.starts(food_tree)), "破茧起点落回了茧内"
    print("  美食对照：熟词栏 %s / 最前三类 %s / 破茧起点全部在茧外或半步"
          % (fam_per_group, " → ".join(first3)))
    print("\nVERIFY OK")


if __name__ == "__main__":
    main()
