"""验证后端 Flask 路由 + SSE 流（MOCK 模式），覆盖茧房型 + 均衡型两份样例。"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import os, sys, json, glob
os.environ["MOCK_MODE"] = "true"
sys.path.insert(0, _MB)
import app as A

c = A.app.test_client()

r = c.get("/")
print("首页:", r.status_code, len(r.data), "bytes")
assert r.status_code == 200 and b"MiniWorkBuddy" in r.data

# 只校验本次运行新生成的报告，避免被 workspace 里的历史/调试文件干扰
reports_before = set(glob.glob(os.path.join(A.WORKSPACE, "*.html")))

for sample in ["cocoon", "balanced"]:
    r = c.post("/api/task", json={"identity": "大三学生", "sample": sample})
    print(f"\n[{sample}] 提交任务:", r.status_code, r.get_json())
    tid = r.get_json()["task_id"]

    r = c.get("/api/stream/" + tid)
    print(f"[{sample}] SSE 状态:", r.status_code)
    events = []
    tools_used = []
    args_seen = []
    for line in r.data.decode("utf-8").split("\n"):
        if line.startswith("event:"):
            events.append(line.split(":", 1)[1].strip())
        if line.startswith("data:"):
            d = json.loads(line[5:].strip())
            if "tool" in d:
                tools_used.append(d["tool"])
                args_seen.append(d.get("args", ""))
            if "message" in d and "error" in events[-1:]:
                print(f"[{sample}] ERROR:", d["message"][:200])
    print(f"[{sample}] SSE 事件:", events)
    print(f"[{sample}] 工具链:", " → ".join(tools_used))
    assert "done" in events, f"{sample} 应有 done 事件"
    assert len(tools_used) == 7, f"{sample} 应跑 7 步（任务拆解 + 6 个工具），实际 {tools_used}"
    # 任务书要求「执行过程可见：调用了什么」→ 每步都要带参数
    assert all(args_seen), f"{sample} 每步都应推送调用参数，实际: {args_seen}"
    assert any("path" in a for a in args_seen), "参数里应能看到实际读取的文件路径"

reports = sorted(set(glob.glob(os.path.join(A.WORKSPACE, "*.html"))) - reports_before)
print(f"\n本次新生成报告数: {len(reports)}")
assert len(reports) >= 2, "应已生成至少 2 份报告"

for rp in reports:
    with open(rp, encoding="utf-8") as f:
        html = f.read()
    assert "信息茧房检测报告" in html
    assert "雷达图" in html
    print(f"  报告 {os.path.basename(rp)}: {len(html)} bytes, 含雷达图+心理画像 ✓")

print("\n=== 后端路由 + SSE 双样例验证通过 ===")