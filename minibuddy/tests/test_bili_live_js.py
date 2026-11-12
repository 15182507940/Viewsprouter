"""B站直采页面脚本的离线用例（不需要浏览器、不需要登录）。

做法：把 bili_live._PAGE_JS 里的占位符替换成测试参数，用 node 跑一遍，
把 fetch 换成返回固定 JSON 的假函数，检查它算出来的 rows/cut/next 是否正确。

跑法：python test_bili_live_js.py
"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import json
import os
import subprocess
import sys

HERE = _MB
sys.path.insert(0, HERE)
import bili_live  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else f"  → {detail}"))
    if not ok:
        fails.append(name)


def item(vid, title, view_at, biz="archive", tag="知识"):
    return {
        "title": title, "long_title": "", "tag_name": tag,
        "author_name": "UP" + vid, "author_mid": 1, "duration": 300,
        "progress": 120, "view_at": view_at, "is_fav": 0, "videos": 1,
        "history": {"bvid": "BV" + vid, "business": biz, "dt": 2},
    }


def run_page(js, resp):
    """在 node 里跑这段页面脚本，fetch 返回固定的 resp。"""
    harness = (
        "globalThis.fetch = async () => ({ json: async () => (" + json.dumps(resp, ensure_ascii=False) + ") });\n"
        + js + "\n.then(r => { console.log(r); })\n"
        ".catch(e => { console.error('ERR', e && e.message); process.exit(3); });\n"
    )
    p = subprocess.run(["node", "-e", harness], capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError("node 执行失败: " + (p.stderr or "")[-400:])
    return json.loads(p.stdout.strip())


NOW = 1793000000          # 固定一个"现在"，别依赖真实时间
CUT = NOW - 7 * 86400


print("1) 不做时间过滤：3 条全收")
r = run_page(bili_live._page_js("archive", 0, 0, 0), {
    "code": 0, "data": {
        "list": [item("1", "a", NOW - 100), item("2", "b", NOW - 90000), item("3", "c", NOW - 200000)],
        "cursor": {"max": 111, "view_at": 222},
    }})
check("收 3 条", len(r["rows"]) == 3, r)
check("没有按范围丢弃", r["cut"] == 0, r)
check("带回下一页游标", r["next_max"] == 111 and r["next_view"] == 222, r)
check("保留 business 字段", r["rows"][0]["business"] == "archive", r["rows"][0])

print("2) 7 天范围：只留最近那条，另两条计入 cut")
r = run_page(bili_live._page_js("archive", 0, 0, CUT), {
    "code": 0, "data": {
        "list": [item("1", "a", NOW - 100), item("2", "b", NOW - 9 * 86400), item("3", "c", NOW - 20 * 86400)],
        "cursor": {"max": 111, "view_at": 222},
    }})
check("只收 1 条", len(r["rows"]) == 1, r)
check("7 天外记 2 条", r["cut"] == 2, r)
check("oldest 取到最旧那条", r["oldest"] == NOW - 20 * 86400, r["oldest"])

print("3) 直播/专栏整类跳过（不计入 rows，但计数）")
r = run_page(bili_live._page_js("archive", 0, 0, 0), {
    "code": 0, "data": {
        "list": [item("1", "a", NOW - 100, biz="live"), item("2", "b", NOW - 200)],
        "cursor": {"max": 5, "view_at": 6},
    }})
check("只收 1 条", len(r["rows"]) == 1, r)
check("跳过 1 条", r["skippedBiz"] == 1, r)
check("游标字段照常返回", r["next_max"] == 5, r)

print("4) 接口报错：原样带回 code，rows 为空")
r = run_page(bili_live._page_js("archive", 0, 0, 0), {"code": -101, "message": "账号未登录", "data": {}})
check("rows 为空", r["rows"] == [], r)
check("code 透传", r["code"] == -101, r)
check("msg 透传", "未登录" in (r["msg"] or ""), r)

print()
if fails:
    print("失败 %d 项：%s" % (len(fails), "、".join(fails)))
    sys.exit(1)
print("全部通过")
