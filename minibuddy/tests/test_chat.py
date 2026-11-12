"""验证 /api/chat 对话端点（MOCK 模式）：检测完成 → 自由提问 → 应答。"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import os, sys, json
os.environ["MOCK_MODE"] = "true"
sys.path.insert(0, _MB)
import app as A

c = A.app.test_client()

r = c.post("/api/task", json={"identity": "大三学生", "sample": "cocoon"})
tid = r.get_json()["task_id"]
r = c.get("/api/stream/" + tid)
report_id = None
for line in r.data.decode("utf-8").split("\n"):
    if line.startswith("data:"):
        d = json.loads(line[5:].strip())
        if "report_id" in d:
            report_id = d["report_id"]
print(f"检测完成，report_id={report_id}")
assert report_id, "应获取 report_id"

questions = [
    "我的六维指标怎么样？",
    "有什么破壁方案？",
    "心理画像是什么意思？",
    "数据样本分布如何？",
    "那我该怎么改？",
]
history = []
for q in questions:
    r = c.post("/api/chat", json={"message": q, "report_id": report_id, "history": history})
    d = r.get_json()
    reply = d.get("reply", "")
    print(f"\n问：{q}")
    print(f"答：{reply[:80]}")
    assert r.status_code == 200 and len(reply) > 0, f"对话应答失败: {q}"
    history.append({"role": "user", "content": q})
    history.append({"role": "assistant", "content": reply})

r = c.post("/api/chat", json={"message": "", "report_id": report_id})
assert r.status_code == 400, "空消息应返回 400"

r = c.post("/api/chat", json={"message": "你好", "report_id": "nonexistent"})
assert r.status_code == 200 and "reply" in r.get_json(), "无报告也应能对话"

r = c.post("/api/chat", json={"message": "随便聊聊", "report_id": ""})
assert r.status_code == 200 and len(r.get_json().get("reply", "")) > 0, "空 report_id 也应能对话"

print("\n=== /api/chat 对话端点验证通过 ===")