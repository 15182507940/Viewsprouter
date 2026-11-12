"""抖音扫码采集（插件协作）测试：状态机 + 入库链路。

不依赖真实抖音登录，模拟插件依次上报：pending → qr → 扫码 → 采集 → 数据。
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
import douyin_plugin as P

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  ✅ " if cond else "  ❌ ") + name + (f"  [{detail}]" if detail and not cond else ""))


def main():
    c = A.app.test_client()

    print("\n[1] 状态机：点抖音 → 等待二维码")
    P.cancel()
    s = P.start()
    check("点抖音后进入 waiting_qr", s["state"] == "waiting_qr", s["state"])
    check("同时标记 pending（供插件查询）", s["pending"] is True)
    check("插件能读到 pending", P.is_pending() is True)

    print("\n[2] 插件上报二维码")
    s = P.set_qr(image="data:image/png;base64,AAAA")
    check("有二维码时进入 qr_ready", s["state"] == "qr_ready", s["state"])
    check("二维码已保存", s["qr"].startswith("data:image"))

    print("\n[3] 读不到二维码时的降级")
    P.cancel()
    P.start()
    s = P.set_qr(fallback=True, text="请直接在抖音页面扫码")
    check("降级为 waiting_scan 而不是报错", s["state"] == "waiting_scan", s["state"])
    check("提示文案透传", "抖音页面" in s["message"], s["message"])

    print("\n[4] 上报进度")
    check("collecting", P.set_status("collecting", "采集中")["state"] == "collecting")
    check("importing", P.set_status("importing", "写入中")["state"] == "importing")
    check("未知阶段忽略", P.set_status("unknown-stage", "x")["state"] == "importing")

    print("\n[5] 接口：collect 走统一入库链路")
    P.cancel()
    P.start()
    sample = os.path.join(os.path.dirname(_MB),
                          "新增工具", "抖音数据_2026-10-22.json")
    if os.path.exists(sample):
        with io.open(sample, encoding="utf-8") as f:
            payload = json.load(f)
        r = c.post("/api/douyin/collect", json=payload).get_json()
        check("collect 成功", r.get("ok") is True, str(r)[:120])
        check("入库条数 > 0", (r.get("count") or 0) > 0, str(r.get("count")))
        check("识别出多个分类", (r.get("categories") or 0) >= 3, str(r.get("categories")))
        st = P.snapshot()
        check("状态变为 ready", st["state"] == "ready", st["state"])
        check("stats 带回前端", (st.get("stats") or {}).get("count") == r.get("count"))
    else:
        print("  （跳过：找不到示例导出文件）")

    print("\n[6] 错误路径")
    P.cancel()
    r = c.post("/api/douyin/collect", json={"records": {}}).get_json()
    check("空数据返回失败而不是 500", r.get("ok") is False, str(r)[:100])
    check("状态标记为 error", P.snapshot()["state"] == "error")

    print("\n[7] pending 过期保护")
    P.cancel()
    check("取消后 pending=False", c.get("/api/douyin/pending").get_json()["pending"] is False)
    check("取消后状态回到 idle", P.snapshot()["state"] == "idle")

    print("\n" + "=" * 56)
    print(f"  通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if FAIL:
        print("  失败项：" + "、".join(FAIL))
    print("=" * 56)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
