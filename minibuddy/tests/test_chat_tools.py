"""对话工具链验证：P1（过期指标）、P2（全工具）、P3（聚合查询）、办公工具、P7（流式）。

覆盖：
  1. 工具自动发现：新增的 query_records / make_table / export_docx / read_file 都进清单
  2. query_records：分组统计数字对得上；没时间的维度给得出可操作提示；能导出 CSV
  3. make_table：真 xlsx（zip 结构 + XML 合法 + 数字是数值单元格）、csv 带 BOM
  4. export_docx：真 docx（zip 结构 + 标题 + 表格 + 加粗）
  5. read_file：能读文本、拒二进制、拒密钥文件、找不到时给出可读清单
  6. chat_flow：直接回答 / 查数据 / 导出表格 / 无指标拒绝出报告 / 覆盖确认
  7. /api/chat 与 /api/chat/stream 行为一致，流式真的有 delta 帧
运行：python tests/test_chat_tools.py
"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import os
import sys
import json
import csv
import zipfile
import tempfile
import xml.dom.minidom as minidom

HERE = _MB
sys.path.insert(0, HERE)
os.chdir(HERE)
os.environ["MOCK_MODE"] = "true"

import app as A
import chat_flow
from tools.registry import build as build_tools

WS = tempfile.mkdtemp(prefix="minibuddy-chat-tools-")
A.WORKSPACE = WS
SAMPLE = os.path.abspath(os.path.join(HERE, "..", "samples", "demo_cocoon.csv"))
assert os.path.exists(SAMPLE), f"缺少样例数据：{SAMPLE}"


def deps(default_path=SAMPLE, llm=None):
    return {"llm": llm, "workspace": WS, "default_path": default_path}


print("[1] 工具自动发现")
tools, meta = build_tools(deps())
names = sorted(tools)
must = ["query_records", "make_table", "export_docx", "read_file",
        "read_records", "compute_metrics", "profile_psych", "search_resources",
        "make_chart", "make_report", "write_document", "create_summary",
        "answer_user", "ask_user"]
missing = [m for m in must if m not in names]
print(f"   共 {len(names)} 个：{'、'.join(names)}")
assert not missing, f"缺少工具：{missing}"

print("\n[2] query_records 聚合查询")
q = tools["query_records"]
r = q.run(group_by="category", limit=5)
print("   ", r["summary"])
assert r["ok"], r["summary"]
# 同一份 CSV 用标准库再算一遍，数字必须对得上（不接受"差不多"）
with open(SAMPLE, encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))
manual = {}
for row in rows:
    manual[row["category"]] = manual.get(row["category"], 0) + 1
got = {g["key"]: g["count"] for g in r["data"]["groups"]}
for k, v in manual.items():
    assert got.get(k) == v, f"{k} 条数应为 {v}，实际 {got.get(k)}"
assert r["data"]["matched"] == len(rows), "命中总数应等于 CSV 行数"
print(f"   手工核算一致：{manual}")

r2 = q.run(group_by="hour", limit=3)
print("   按小时:", r2["summary"][:70])
assert r2["ok"] and r2["data"]["group_by"] == "hour"

r3 = q.run(group_by="url")
assert r3["ok"] is False and "不支持" in r3["summary"], "非法维度应明确报错让模型重试"

r4 = q.run(group_by="category", keyword="绝对不存在的关键词")
assert r4["ok"] is False and "没有匹配" in r4["summary"]

r5 = q.run(group_by="category", limit=3, save_csv=True, filename="分区统计导出.csv")
print("   ", r5["summary"][:90])
assert r5["ok"] and r5["data"].get("csv"), "save_csv 应产出文件"
assert os.path.exists(os.path.join(WS, "分区统计导出.csv"))

print("\n[3] make_table：真 Excel / CSV")
t = tools["make_table"]
r = t.run(columns=["分区", "条数", "占比"],
          rows=[["娱乐", 149, "83%"], ["游戏", 19, "11%"]], filename="测试表.xlsx")
assert r["ok"], r["summary"]
path = os.path.join(WS, "测试表.xlsx")
z = zipfile.ZipFile(path)
for member in ("[Content_Types].xml", "_rels/.rels", "xl/workbook.xml",
               "xl/worksheets/sheet1.xml", "xl/styles.xml"):
    assert member in z.namelist(), f"xlsx 缺 {member}"
    minidom.parseString(z.read(member))     # XML 必须合法，否则 Excel 会报"需要修复"
sheet = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
assert "<v>149</v>" in sheet, "数字应写成数值单元格（Excel 里能直接算），不能全是文本"
print(f"   生成 {r['data']['filename']}，{r['data']['rows']} 行 × {r['data']['cols']} 列")

r = t.run(columns=["a", "b"], rows=[[1, 2]], filename="测试表.csv")
raw = open(os.path.join(WS, "测试表.csv"), "rb").read()
assert raw.startswith(b"\xef\xbb\xbf"), "CSV 要带 BOM，否则 Excel 打开中文乱码"

print("\n[4] export_docx：真 Word")
d = tools["export_docx"]
md = "# 观看习惯分析\n\n## 一、概览\n\n- 共 **180** 条\n- 3 个分区\n\n| 分区 | 条数 |\n|---|---|\n| 娱乐 | 149 |\n"
r = d.run(content=md, filename="测试文档.docx")
assert r["ok"], r["summary"]
z = zipfile.ZipFile(os.path.join(WS, "测试文档.docx"))
assert "word/document.xml" in z.namelist()
xml = z.read("word/document.xml").decode("utf-8")
minidom.parseString(xml)
assert "观看习惯分析" in xml and "<w:tbl>" in xml and "<w:b/>" in xml, "标题/表格/加粗都要在"
assert xml.rstrip().endswith("</w:document>"), "document.xml 结构要完整"
print(f"   生成 {r['data']['filename']}，{r['data']['size']} 字节")

print("\n[5] export_pptx：真 PPT（结构完整 + 自动分页）")
p = tools["export_pptx"]
r = p.run(title="检测报告摘要", subtitle="一页看懂",
          slides=[{"title": "数据概览", "bullets": ["1794 条记录", "覆盖 62 天"]},
                  {"title": "五维指标", "table": {"columns": ["指标", "数值"],
                                                  "rows": [["信息熵", "0.52"], ["重复率", "0.83"]]}}],
          filename="测试演示.pptx")
assert r["ok"], r["summary"]
print(f"   生成 {r['data']['filename']}，{r['data']['slides']} 页")
z = zipfile.ZipFile(os.path.join(WS, "测试演示.pptx"))
need = ["[Content_Types].xml", "_rels/.rels", "ppt/presentation.xml",
        "ppt/_rels/presentation.xml.rels", "ppt/slideMasters/slideMaster1.xml",
        "ppt/slideMasters/_rels/slideMaster1.xml.rels",
        "ppt/slideLayouts/slideLayout1.xml", "ppt/theme/theme1.xml"]
for member in need:
    assert member in z.namelist(), f"pptx 缺 {member}（PowerPoint 会提示需要修复）"
for i in (1, 2, 3):
    assert f"ppt/slides/slide{i}.xml" in z.namelist(), f"缺第 {i} 页"
    assert f"ppt/slides/_rels/slide{i}.xml.rels" in z.namelist(), f"第 {i} 页没有 rels"
for member in z.namelist():
    if member.endswith(".xml") or member.endswith(".rels"):
        minidom.parseString(z.read(member))
pres = z.read("ppt/presentation.xml").decode("utf-8")
assert 'cx="12192000"' in pres and 'cy="6858000"' in pres, "应为 16:9 尺寸"
assert pres.count("<p:sldId ") == 3, "presentation.xml 里应有 3 页的引用"

# 一页塞 8 条要点 → 必须自动拆成两页（否则文字会溢出页面）
r2 = p.run(title="长内容", slides=[{"title": "很多要点", "bullets": [f"第{i}条要点" for i in range(1, 9)]}],
           filename="测试分页.pptx")
assert r2["ok"] and r2["data"]["slides"] == 3, f"8 条要点应拆成 2 页（共 3 页），实际 {r2['data']['slides']}"
z2 = zipfile.ZipFile(os.path.join(WS, "测试分页.pptx"))
slide3 = z2.read("ppt/slides/slide3.xml").decode("utf-8")
assert "续" in slide3, "拆出来的第二页标题应带「（续）」"

# 只有封面没有内容页 → 明确拒绝，不生成一份空 PPT
r3 = p.run(title="只有标题", slides=[])
assert r3["ok"] is False and "内容页" in r3["summary"], r3

print("\n[6] read_file：能读、能拒")
rf = tools["read_file"]
r = rf.run(filename="测试表.csv")
assert r["ok"] and "a,b" in r["data"]["content"]
print("   读回:", r["summary"])
r = rf.run(filename="测试文档.docx")
assert r["ok"] is False and "不是文本类文件" in r["summary"], "二进制文档不该硬读成乱码"
# 现造一个假 .env 再试：不能依赖「本机恰好配了密钥」，分发包里是没有 .env 的
_secret_dir = tempfile.mkdtemp(prefix="minibuddy-secret-")
_secret = os.path.join(_secret_dir, ".env")
with open(_secret, "w", encoding="utf-8") as _f:
    _f.write("DEEPSEEK_API_KEY=sk-test-not-real\n")
r = rf.run(filename=_secret)
assert r["ok"] is False and "不能读" in r["summary"], ".env 必须拒读（里面有 API key）"
_idrsa = os.path.join(_secret_dir, "id_rsa")
with open(_idrsa, "w", encoding="utf-8") as _f:
    _f.write("fake-private-key")
r = rf.run(filename=_idrsa)
assert r["ok"] is False and "不能读" in r["summary"], "密钥文件必须拒读"
r = rf.run(filename="根本没有这个文件.md")
assert r["ok"] is False and "可读的文件" in r["summary"], "找不到时要给出可读清单，方便模型改参数"
r = rf.run(filename="../../../etc/passwd")
assert r["ok"] is False, "越界路径必须拒绝"

# 代码文件也能存、也能读回来（用户说「把这段代码存成 utils.py」的场景）
r = tools["write_document"].run(filename="utils.py", content="def f():\n    return 1\n")
assert r["ok"] and os.path.exists(os.path.join(WS, "utils.py")), "代码文件应能落盘"
r = rf.run(filename="utils.py")
assert r["ok"] and "def f()" in r["data"]["content"], "代码文件应能读回"
print("   代码文件落盘并可读回: utils.py")

print("\n[7] chat_flow：对话里真的会调工具")


class FakeLLM:
    """按脚本返回的假模型：用来验证「对话循环」本身，不花 API 费用。"""
    mock = False

    def __init__(self, script):
        self.script = list(script)
        self.seen = []

    def chat_stream(self, messages, tools=None, temperature=0.3, on_delta=None):
        self.seen.append(messages[-1]["content"][:80])
        step = self.script.pop(0) if self.script else {"content": "（没有更多了）", "tool_call": None}
        if on_delta and step.get("content"):
            for ch in step["content"]:
                on_delta(ch)
        return step


def run_chat(script, payload=None, ctx=None, data_path=SAMPLE):
    llm = FakeLLM(script)
    env = {
        "workspace": WS,
        "build_llm": lambda: llm,
        "build_tools": lambda l, default_path=None: build_tools(deps(default_path, l))[0],
        "pending": {},
        "chat_contexts": {"r1": ctx} if ctx else {},
        "mock_reply": lambda m, c: "MOCK",
        "data_path": data_path,
    }
    p = {"message": "hi", "history": [], "page_state": {"sample": "cocoon"},
         "report_id": "r1" if ctx else "", "attachments": []}
    p.update(payload or {})
    return list(chat_flow.events(p, env)), env, llm


# 6a 直接回答（不调工具）
evs, _, _ = run_chat([{"content": "今天想聊点什么？", "tool_call": None}])
assert [e for e, _ in evs].count("tool") == 0, "闲聊不该乱调工具"
assert evs[-1][1]["reply"] == "今天想聊点什么？"
print("   直接回答:", evs[-1][1]["reply"])

# 6b 查数据 → 数字来自真实 CSV
evs, _, _ = run_chat([
    {"content": "", "tool_call": {"name": "query_records", "args": {"group_by": "category", "limit": 3}}},
    {"content": "娱乐最多。", "tool_call": None},
])
tool_ev = [d for e, d in evs if e == "tool"]
assert tool_ev and tool_ev[0]["name"] == "query_records" and tool_ev[0]["ok"]
assert "娱乐" in tool_ev[0]["summary"]
assert evs[-1][1]["reply"] == "娱乐最多。"
print("   工具回灌:", tool_ev[0]["summary"][:60])

# 6c 导出表格 → 落文件并回报给前端
evs, _, _ = run_chat([
    {"content": "", "tool_call": {"name": "make_table", "args": {
        "columns": ["分区", "条数"], "rows": [["娱乐", 149]], "filename": "对话导出.xlsx"}}},
    {"content": "表好了。", "tool_call": None},
])
files = evs[-1][1]["files"]
assert files and files[0]["filename"] == "对话导出.xlsx", files
assert os.path.exists(os.path.join(WS, "对话导出.xlsx"))
print("   产出文件:", files[0]["filename"])

# 6d 没有指标就要报告 → 必须拒绝（不许拿空指标糊一份全 0 的报告）
evs, _, _ = run_chat([
    {"content": "", "tool_call": {"name": "make_report", "args": {}}},
    {"content": "那先算指标。", "tool_call": None},
])
failed = [d for e, d in evs if e == "tool" and not d["ok"]]
assert failed and "还没有算过指标" in failed[0]["summary"], failed
print("   拒绝空报告:", failed[0]["summary"][:40])

# 6e answer_user 直接结束，不进入下一轮
evs, _, llm = run_chat([{"content": "",
                         "tool_call": {"name": "answer_user", "args": {"answer": "这是答案"}}}])
assert evs[-1][1]["reply"] == "这是答案" and len(llm.seen) == 1

# 6f 覆盖已有文件 → 挂起等确认，不偷偷改
evs, env, _ = run_chat([
    {"content": "", "tool_call": {"name": "write_document",
                                  "args": {"filename": "对话导出.xlsx", "content": "x"}}}])
nc = evs[-1][1].get("need_confirm")
assert nc and "覆盖" in nc["message"], evs[-1][1]
assert nc["id"] in env["pending"], "确认请求要登记，供 /api/chat/confirm 回调"
print("   覆盖确认:", nc["message"][:40])

# 6g 有检测结果时，导出摘要能带上真实指标
ctx = {"metrics": {"total": 180, "entropy": 0.5}, "psych": "画像", "resources": [],
       "plan": ["少刷"], "identity": "学生"}
evs, _, _ = run_chat([
    {"content": "", "tool_call": {"name": "create_summary", "args": {"format": "md"}}},
    {"content": "摘要好了。", "tool_call": None},
], ctx=ctx)
assert evs[-1][1]["files"], "应产出摘要文件"

print("\n[8] 两个对话端点 + 流式帧")
c = A.app.test_client()
r = c.post("/api/chat", json={"message": "你好", "report_id": "", "history": []})
assert r.status_code == 200 and r.get_json().get("reply"), "MOCK 下也要能回话"
r = c.post("/api/chat", json={"message": "   "})
assert r.status_code == 400, "空消息应 400"

# 用假模型验证流式真的分帧推 delta（MOCK 模式是一次性返回，测不出流式）
orig_llm, orig_tools = A.build_llm, A.build_tools
A.build_llm = lambda: FakeLLM([{"content": "流式输出测试", "tool_call": None}])
A.build_tools = lambda llm, default_path=None: build_tools(deps(default_path, llm))[0]
try:
    resp = c.post("/api/chat/stream", json={"message": "你好", "report_id": "",
                                            "history": [], "page_state": {"sample": "cocoon"}})
    body = resp.data.decode("utf-8")
finally:
    A.build_llm, A.build_tools = orig_llm, orig_tools

assert resp.status_code == 200 and "text/event-stream" in resp.headers["Content-Type"]
frames = [f for f in body.split("\n\n") if f.strip()]
delta_frames = [f for f in frames if f.startswith("event: delta")]
done_frames = [f for f in frames if f.startswith("event: done")]
print(f"   共 {len(frames)} 帧，其中 delta {len(delta_frames)} 帧")
assert len(delta_frames) >= 5, "流式应该逐字分帧，而不是攒成一大块"
assert done_frames and "流式输出测试" in done_frames[0]
# 拼起来必须和一次性接口的 reply 一致
joined = ""
for f in delta_frames:
    joined += json.loads(f.split("data:", 1)[1].strip()).get("t", "")
assert joined == "流式输出测试", f"delta 拼起来应是完整回复，实际 {joined!r}"

print("\n" + "=" * 60)
print("全部通过：对话已接上全部工具，能查数据、出 Word/Excel，流式分帧正常")
