# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------
# -*- coding: utf-8 -*-
"""时间范围筛选的离线验证（不需要浏览器、不碰真接口）。

为什么单独测这个：抖音「点赞 / 收藏」列表接口**不返回点赞时间**，
只有翻页游标是毫秒时间戳。所以时间筛选对这两类是这么实现的：
    游标已经跨到截止时间之前 → 这一页整页作废并停止翻页。
这类逻辑用眼睛看代码很容易漏，跑一遍最省事。

跑法：python test_range_filter.py   （需要 node，纯前端环境没有就自动跳过）
"""
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, _MB)
import douyin_live as dl

if not shutil.which("node"):
    print("跳过：本机没有 node（这个测试用 node 跑页面脚本）")
    sys.exit(0)

# 用真实时钟而非写死时间戳：被测的补时间逻辑用 Date.now()，
# 写死值会随时间推移和真实时钟越差越远，变成定时炸弹（2026-11-29 修）。
NOW = int(time.time())
CUT = NOW - 30 * 86400           # 「近 30 天」的截止点
fails = []


def run_page(state, resp):
    """把 _PAGE_JS 放进一个假环境里执行，返回它吐出的 JSON。"""
    js = dl._PAGE_JS.replace("__STATE__", json.dumps(state))
    harness = r"""
    globalThis.window = {};
    globalThis.document = { documentElement: { innerHTML: '' } };
    const RESP = %s;
    globalThis.fetch = async () => ({ text: async () => JSON.stringify(RESP) });
    (async () => {
      const out = await %s;
      const raw = (globalThis.window.__MW_RAW || {});
      const ts = (raw.history || []).map(x => x.watch_time || 0);
      console.log(JSON.stringify({ page: JSON.parse(out), raw_ts: ts }));
    })().catch(e => { console.error('ERR', e && e.message); process.exit(3); });
    """ % (json.dumps(resp, ensure_ascii=False), js)
    p = subprocess.run(["node", "-e", harness], capture_output=True, text=True, timeout=30)
    if p.returncode != 0:
        print("  node 执行失败:", p.stderr[-400:])
        return None
    got = json.loads(p.stdout.strip())
    out = got["page"]
    out["raw_ts"] = got.get("raw_ts") or []
    return out


def item(aweme_id, watch_time=0, create_time=1700000000):
    return {"aweme_id": aweme_id, "watch_time": watch_time, "create_time": create_time,
            "aweme_info": {"aweme_id": aweme_id, "desc": "t" + aweme_id,
                           "create_time": create_time, "author": {"nickname": "a"},
                           "video": {"duration": 1000}}}


def check(name, cond, extra=""):
    print(("  ✓ " if cond else "  ✗ ") + name + (("  " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def state(src, cursor=0, cutoff=CUT, page=0):
    return {"source": src, "cursor": cursor, "cutoff": cutoff, "page": page,
            "secUid": "MS4wxxx", "lastFirstId": ""}


print("时间范围筛选 · 离线验证")
print("-" * 46)

print("1) 历史：条目自带观看时间，超出范围的逐条剔除")
r = run_page(state("history"), {
    "aweme_list": [item("1", NOW - 3600), item("2", CUT - 5 * 86400)],
    "has_more": 1, "max_cursor": (CUT - 10 * 86400) * 1000})
check("只留 1 条", r and r["kept"] == 1, r)

print("2) 点赞：没有点赞时间，按游标补时间——全页都太老 → 整页不收并停")
# 实现用毫秒游标补点赞时间（绝不拿 create_time 冒充），测试要按同一口径构造：
# 给合法的毫秒游标，且上一页游标与本页游标都早于 CUT，补出的时间自然全不收。
r = run_page(state("liked", page=3, cursor=(CUT - 10 * 86400) * 1000), {
    "aweme_list": [item("3", create_time=CUT - 86400),
                   item("4", create_time=CUT - 30 * 86400)],
    "has_more": 1, "max_cursor": (CUT - 20 * 86400) * 1000})
check("整页不收", r and r["kept"] == 0, r)
check("停止原因是 cutoff", r and r["stop"] == "cutoff", r and r["stop"])

print("3) 点赞：游标时间在范围内 → 照常收、继续翻")
r = run_page(state("liked", cursor=(NOW + 3600) * 1000), {
    "aweme_list": [item("5", create_time=NOW - 3600),
                   item("6", create_time=NOW - 2 * 86400)],
    "has_more": 1, "max_cursor": (NOW - 86400) * 1000})
check("两条都收", r and r["kept"] == 2, r)
check("不提前停止", r and r["stop"] == "", r and r["stop"])

print("4) 收藏：同样按视频发布时间筛")
r = run_page(state("favorite", page=2), {
    "aweme_list": [item("7", create_time=CUT - 10 * 86400)],
    "has_more": 1, "cursor": 1000})
check("整页不收", r and r["kept"] == 0, r)
check("停止原因是 cutoff", r and r["stop"] == "cutoff", r and r["stop"])

print("5) 选「全部历史」（cutoff=0）：行为与改动前一致")
r = run_page(state("liked", cutoff=0), {
    "aweme_list": [item("8")], "has_more": 1, "max_cursor": 1000})
check("照收", r and r["kept"] == 1, r)
check("不会因时间提前停", r and r["stop"] != "cutoff", r and r["stop"])


print("6) 历史：接口不给逐条时间 → 用翻页游标补出观看时间（全部历史时）")
# 显式给上一页游标，补时间完全由游标区间决定，不再依赖真实 Date.now()
r = run_page(state("history", cursor=NOW * 1000, cutoff=0), {
    "aweme_list": [item("a", create_time=1600000000), item("b", create_time=1600000000),
                   item("c", create_time=1600000000)],
    "has_more": 1, "max_cursor": (NOW - 10 * 86400) * 1000})
ts = r.get("raw_ts") or []
print("   补出的时间戳:", ts)
check("三条都补到了时间", len(ts) == 3 and all(t > 0 for t in ts), ts)
check("时间递减（新的在前）", len(ts) == 3 and ts[0] > ts[1] > ts[2], ts)
check("最新那条在最近几天内、且早于当前时刻", bool(ts) and NOW - 3 * 86400 < ts[0] < NOW, ts[:1])

print("7) 补了时间之后，浏览记录也能被「近 3 天」筛掉")
r = run_page(state("history", cursor=NOW * 1000, cutoff=NOW - 3 * 86400), {
    "aweme_list": [item("a", create_time=1600000000), item("b", create_time=1600000000),
                   item("c", create_time=1600000000)],
    "has_more": 1, "max_cursor": (NOW - 10 * 86400) * 1000})
print("   保留条数:", r and r["kept"], "| 停止原因:", r and r["stop"])
check("只留最近那条", r and r["kept"] == 1, r)
check("因时间范围停止", r and r["stop"] == "cutoff", r and r["stop"])

print()
if fails:
    print("失败：%s" % fails)
    sys.exit(1)
print("全部通过：时间范围对 浏览 / 点赞 / 收藏 都生效，「全部历史」不受影响")
