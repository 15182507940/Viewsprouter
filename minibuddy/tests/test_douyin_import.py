"""抖音 JSON 导入专项测试。

覆盖：
1. 第三方导出工具格式（records.watch_history / liked_videos / favorite_videos）
2. 未知结构 JSON —— 递归嗅探 + 字段别名
3. 时间处理：UTC→北京时间、秒/毫秒时间戳
4. 分类映射：话题关键词 + 作者兜底
5. 错误输入：坏 JSON / 空文件 / 无记录
6. 接口端到端：导入后能跑完整 6 步检测并出报告
"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import io
import json
import os
import sys

sys.path.insert(0, _MB)

import app as A
import douyin_import as D

FAILS = []


def check(name, cond, detail=""):
    print(("  ✅ " if cond else "  ❌ ") + name + (("  → " + str(detail)) if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def sample_tool_json():
    """模拟第三方工具导出：schemaVersion 2 + records 三块。"""
    return {
        "schemaVersion": 2,
        "source": "collector",
        "exportedAt": "2026-10-22T06:17:13.411Z",
        "records": {
            "watch_history": [
                {"id": "watch_history:1", "title": "高数之易 #数学题能有多难",
                 "author": "顾城钰", "occurredAt": "2026-10-21T02:38:47.000Z",
                 "url": "https://www.douyin.com/video/1", "videoId": "1",
                 "durationSeconds": 120, "topics": ["高数", "数学"],
                 "watchCompleted": True},
                {"id": "watch_history:2", "title": "荒野乱斗集结令",
                 "author": "荒野乱斗超新星", "occurredAt": "2026-10-20T15:00:00.000Z",
                 "url": "https://www.douyin.com/video/2", "videoId": "2",
                 "durationSeconds": 45, "topics": ["荒野乱斗"], "watchCompleted": False},
                {"id": "watch_history:3", "title": "深夜食堂探店",
                 "author": "吃货小王", "occurredAt": "2026-10-19T14:30:00.000Z",
                 "url": "https://www.douyin.com/video/3", "videoId": "3",
                 "durationSeconds": 300, "topics": ["美食"], "watchCompleted": None},
            ],
            "liked_videos": [
                {"id": "liked:1", "title": "搞笑合集", "author": "段子手",
                 "occurredAt": "2026-09-29T08:00:00.000Z", "topics": ["搞笑"]},
            ],
            "favorite_videos": [
                {"id": "fav:1", "title": "线性代数入门", "author": "数学小助手",
                 "occurredAt": None, "topics": ["线性代数"]},
            ],
        },
    }


print("=" * 60)
print("[1] 第三方工具格式 —— 字段映射")
rows, meta = D.parse(json.loads(json.dumps(sample_tool_json())))
check("解析出 3 条观看 + 1 条收藏（点赞默认跳过）", len(rows) == 4, len(rows))
check("点赞被跳过并记录原因", meta["skipped"].get("liked_videos") == 1, meta["skipped"])
check("warnings 说明了点赞为何不纳入", any("liked_videos" in w for w in meta["warnings"]))

r0 = rows[0]
check("title 正确", r0["title"].startswith("高数之易"), r0["title"])
check("author 正确", r0["author"] == "顾城钰", r0["author"])
check("platform 固定为 抖音", r0["platform"] == "抖音", r0["platform"])
check("duration_sec 取自 durationSeconds", r0["duration_sec"] == 120, r0["duration_sec"])
check("watched_sec 填 -1（抖音无进度）", r0["watched_sec"] == -1, r0["watched_sec"])
check("finished 取自 watchCompleted=True", r0["finished"] == 1, r0["finished"])

print("\n[2] 时间：UTC → 北京时间（差 +8 小时）")
# 2026-10-21T02:38:47Z → 北京时间 10:38:47
check("UTC 02:38 转成 10:38", r0["watched_at"] == "2026-10-21 10:38:47", r0["watched_at"])
# 15:00Z 应落到次日 23:00
check("UTC 15:00 跨日到 23:00", rows[1]["watched_at"] == "2026-10-20 23:00:00", rows[1]["watched_at"])
check("秒级时间戳可解析", D.to_local_time(1761000000) == "2025-10-21 06:40:00", D.to_local_time(1761000000))
check("毫秒级时间戳可解析", D.to_local_time(1761000000000) == "2025-10-21 06:40:00", D.to_local_time(1761000000000))
check("空时间返回空串", D.to_local_time(None) == "")

print("\n[3] 分类映射")
check("「高数」→ 知识", r0["category"] == "知识", r0["category"])
check("「荒野乱斗」→ 游戏", rows[1]["category"] == "游戏", rows[1]["category"])
check("「美食」→ 生活", rows[2]["category"] == "生活", rows[2]["category"])
check("「线性代数」→ 知识", rows[3]["category"] == "知识", rows[3]["category"])
check("长词优先：「猫和老鼠」不被「猫」抢走",
      D.classify(["猫和老鼠"]) == "娱乐", D.classify(["猫和老鼠"]))
check("认不出来 → 其他", D.classify(["qwertyuiop"]) == "其他")

print("\n[4] 作者兜底：同作者未分类记录按众数回填")
data = {"records": {"watch_history": [
    {"title": "python 练习题", "author": "某UP", "occurredAt": "2026-10-01T02:00:00Z"},
    {"title": "qwertyuiop", "author": "某UP", "occurredAt": "2026-10-02T02:00:00Z"},
]}}
rows2, meta2 = D.parse(data)
check("第二条被回填成科技", rows2[1]["category"] == "科技", rows2[1]["category"])
check("meta 记录回填条数", meta2.get("filled_by_author") == 1, meta2.get("filled_by_author"))

print("\n[5] 未知结构 JSON —— 递归嗅探 + 中文表头")
weird = {"status": 0, "data": {"list": [
    {"作品id": "9", "视频标题": "手冲咖啡入门", "作者": "咖啡研究所",
     "观看时间": 1761000000, "时长": 42},
    {"作品id": "10", "视频标题": "高等数学速成", "作者": "数学小助手",
     "观看时间": 1761003600, "时长": 180},
]}}
rows3, meta3 = D.parse(weird)
check("嗅探到 2 条", len(rows3) == 2, len(rows3))
check("中文表头「视频标题」被识别", rows3[0]["title"] == "手冲咖啡入门", rows3[0]["title"])
check("中文表头「作者」被识别", rows3[0]["author"] == "咖啡研究所", rows3[0]["author"])
check("中文表头「时长」被识别", rows3[0]["duration_sec"] == 42, rows3[0]["duration_sec"])
check("时间戳被转成北京时间", len(rows3[0]["watched_at"]) == 19, rows3[0]["watched_at"])

print("\n[6] 错误输入")
rows4, meta4 = D.parse_text("{不是合法 JSON")
check("坏 JSON 报错", not rows4 and "JSON" in meta4.get("error", ""), meta4.get("error"))
rows5, meta5 = D.parse_text("")
check("空文件报错", not rows5 and "空" in meta5.get("error", ""), meta5.get("error"))
rows6, meta6 = D.parse_text('{"foo": {"bar": 1}}')
check("没有记录列表时报错", not rows6 and "记录" in meta6.get("error", ""), meta6.get("error"))

print("\n[7] 接口端到端：导入 → 6 步检测 → 出报告")
# 历史说明：/api/import-records 路由已随「Agent 化首页」改版移除，现在的导入
# 链路是 附件 → chat_flow → _ingest。这里直接打 _ingest，验证后半段链路。
c = A.app.test_client()
d, err, _stats = A._ingest(json.dumps(sample_tool_json(), ensure_ascii=False),
                           "抖音数据_test.json")
check("导入返回 ok", bool(d) and d.get("ok") is True, d or err)
# 采集链路 include_liked=True（11 月修的：点赞必须进分析），所以是 3 浏览+1 点赞+1 收藏=5
check("5 条记录入库（浏览+点赞+收藏）", bool(d) and d.get("count") == 5, (d or {}).get("count"))
check("平台识别为抖音", bool(d) and d.get("platforms") == ["抖音"], (d or {}).get("platforms"))
check("点赞纳入分析（warnings 不再说『未纳入』）",
      isinstance(d.get("warnings") if d else None, list)
      and not any("未纳入" in str(w) for w in (d.get("warnings") or [])),
      (d or {}).get("warnings"))

r = c.post("/api/task", json={"identity": "现状自评：刷完就忘；期望目标：想看点有用的",
                              "sample": "imported"})
check("任务创建成功", r.status_code == 200, r.status_code)
tid = r.get_json()["task_id"]
events, tools, rid = [], [], None
for line in c.get("/api/stream/" + tid).data.decode("utf-8").split("\n"):
    if line.startswith("event:"):
        events.append(line.split(":", 1)[1].strip())
    elif line.startswith("data:"):
        j = json.loads(line[5:].strip())
        if j.get("tool"):
            tools.append(j["tool"])
        if j.get("report_id"):
            rid = j["report_id"]
check("流程跑到 done", "done" in events, events[-3:])
# 不断言「恰好 7 步」：MOCK 模型偶尔会多调一次 make_report（测试稳定的历史遗留），
# 但报告照样生成、流程照样 done。真正要保证的是 6 个必要工具都出现过。
_necessary = {"read_records", "compute_metrics", "profile_psych",
              "search_resources", "make_chart", "make_report"}
check("6 个必要工具全部执行", _necessary.issubset(set(tools)), tools)
check("报告文件已生成", bool(rid) and os.path.exists(os.path.join(A.WORKSPACE, rid + ".html")), rid)
if rid:
    html = io.open(os.path.join(A.WORKSPACE, rid + ".html"), encoding="utf-8").read()
    check("报告里出现平台名「抖音」", "抖音" in html)

print("\n" + "=" * 60)
if FAILS:
    print(f"❌ {len(FAILS)} 项失败：")
    for name in FAILS:
        print("   -", name)
    sys.exit(1)
print("全部通过：格式映射 / 时间换算 / 分类兜底 / 嗅探 / 错误处理 / 端到端检测")
