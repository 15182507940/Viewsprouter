"""二次确认（危险操作）验证。

覆盖：
  1. 工具自己声明「覆盖已有文件」时才要求确认，新文件不打扰
  2. 检测流程的确认通道：Agent 挂起 → 前端 /api/confirm 回答 → 继续或取消
  3. 超时未回答按「取消」处理，不会把主循环卡死
  4. 对话里的危险操作走两段式：先返回 need_confirm，确认后再执行
运行：python test_confirm.py
"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import os
import sys
import json
import time
import uuid
import tempfile
import threading

HERE = _MB
sys.path.insert(0, HERE)
os.chdir(HERE)
os.environ["MOCK_MODE"] = "true"

import app as A

WS = tempfile.mkdtemp(prefix="minibuddy-confirm-")
A.WORKSPACE = WS
c = A.app.test_client()

print("[1] 新文件不打扰，已存在才要求确认")
from tools.office import WriteDocument, CreateSummary
from agent.executor import Executor

wd = WriteDocument(workspace=WS)
assert wd.confirm_message({"filename": "计划.md"}) is None, "文件不存在时不该打扰用户"
with open(os.path.join(WS, "计划.md"), "w", encoding="utf-8") as f:
    f.write("# 旧内容")
msg = wd.confirm_message({"filename": "计划.md"})
print("   已存在时的提示:", msg)
assert msg and "覆盖" in msg

print("\n[2] Executor 在用户拒绝时不执行")
exe = Executor({"write_document": wd})
r = exe.run("write_document", {"filename": "计划.md", "content": "新内容"}, on_confirm=lambda m: False)
print("   拒绝后:", r["ok"], r["summary"][:40])
assert r["ok"] is False and "取消" in r["summary"]
assert open(os.path.join(WS, "计划.md"), encoding="utf-8").read() == "# 旧内容", "拒绝后文件不能被改"
r = exe.run("write_document", {"filename": "计划.md", "content": "新内容"}, on_confirm=lambda m: True)
print("   同意后:", r["ok"], r["summary"][:30])
assert r["ok"] is True
assert open(os.path.join(WS, "计划.md"), encoding="utf-8").read() == "新内容"

print("\n[3] 检测流程确认通道：挂起等待 + /api/confirm 回答")
holder = {}
def wait_thread():
    holder["result"] = A._ask_confirm("要覆盖已有报告吗？", notify=lambda cid, m: holder.update(cid=cid))
t = threading.Thread(target=wait_thread)
t.start()
for _ in range(50):
    if "cid" in holder:
        break
    time.sleep(0.05)
assert "cid" in holder, "应当推送确认请求"
r = c.post("/api/confirm", json={"id": holder["cid"], "allow": True})
print("   回答结果:", r.get_json())
t.join(5)
print("   Agent 收到:", holder.get("result"))
assert holder.get("result") is True, "同意后应返回 True"

print("\n[4] 超时按取消处理（不卡死主循环）")
t0 = time.time()
res = A._ask_confirm("没人回答的确认", notify=lambda cid, m: None, timeout=0.5)
print(f"   返回 {res}，耗时 {time.time()-t0:.1f}s")
assert res is False and time.time() - t0 < 3

print("\n[5] 对话里的危险操作：两段式确认")
cid = uuid.uuid4().hex[:8]
A.CHAT_PENDING[cid] = {"tool": wd, "args": {"filename": "计划.md", "content": "会话里覆盖的内容"}}
r = c.post("/api/chat/confirm", json={"id": cid, "allow": False})
print("   取消:", r.get_json()["reply"])
assert open(os.path.join(WS, "计划.md"), encoding="utf-8").read() == "新内容", "取消后不该改文件"

cid = uuid.uuid4().hex[:8]
A.CHAT_PENDING[cid] = {"tool": wd, "args": {"filename": "计划.md", "content": "会话里覆盖的内容"}}
r = c.post("/api/chat/confirm", json={"id": cid, "allow": True})
j = r.get_json()
print("   同意:", j["reply"], j["files"])
assert "会话里覆盖的内容" == open(os.path.join(WS, "计划.md"), encoding="utf-8").read()
assert j["files"] and j["files"][0]["filename"] == "计划.md"

print("\n[6] 过期/伪造的确认 ID 不会被执行")
r = c.post("/api/chat/confirm", json={"id": "deadbeef", "allow": True})
print("   伪造ID:", r.get_json()["reply"])
assert "过期" in r.get_json()["reply"]
r = c.post("/api/confirm", json={"id": "deadbeef", "allow": True})
assert r.get_json()["ok"] is False

print("\n" + "=" * 60)
print("全部通过：二次确认在检测流程与对话中都真实生效，拒绝/超时不会误执行")
