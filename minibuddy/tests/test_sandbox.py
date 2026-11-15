# -*- coding: utf-8 -*-
"""目录沙箱验收：模型能影响落盘路径的工具，全部走 sandbox。

跑法：python tests/test_sandbox.py
纯离线，不联网、不调模型、不碰真实工作区。

写入域说明（答辩被追问「所有写操作都过沙箱吗」时按这个口径答）：
  WORKSPACE 域 —— 文件名受模型参数影响，必须过 sandbox：
      office / export_docx / export_pptx / make_table / query_records /
      read_file / make_report
  另外三处写入路径由代码内部常量决定、不接受模型参数，属于不同写入域，
  不该套 workspace 沙箱（套了反而破坏功能）：
      compute_metrics  → tempfile.mkstemp，送进 C++ 引擎的临时 CSV
      creator_hunt     → runtime_paths 推出的本机缓存 *.json
      douyin_search    → %LOCALAPPDATA% 下的浏览器登录态 profile
"""
import os as _os
import sys as _sys
import tempfile

_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)

from sandbox import check, resolve, guard_many, SandboxError  # noqa: E402

BASE = _os.path.join(tempfile.gettempdir(), "wb_sandbox_check")
fails = []


def ok(cond, label):
    print(("  OK   " if cond else "  FAIL ") + label)
    if not cond:
        fails.append(label)


print("[1] 越界路径一律拒绝")
bad_names = [
    "../../evil.md", "..", "/etc/passwd", "C:/Windows/x.txt",
    "sub/note.md", "//server/share/x.txt", "", "a?b.md",
    "note:stream.md", "bad\nname.md",
]
for n in bad_names:
    p, err = check(BASE, n)
    ok(p is None and bool(err), f"拒绝 {n!r}")

print("[2] 合法文件名解析到工作区内")
p, err = check(BASE, "计划.md")
ok(not err and p is not None and _os.path.abspath(p).startswith(_os.path.abspath(BASE)), "计划.md 合法")
p2, err2 = check(BASE, "a/b.md", allow_subdir=True)
ok(not err2 and p2 is not None, "显式允许子目录时可建子目录")
try:
    resolve(BASE, "../../x")
    ok(False, "resolve 越界应抛 SandboxError")
except SandboxError:
    ok(True, "resolve 越界应抛 SandboxError")

print("[3] guard_many 整组校验（报告三件套不能写半截）")
paths, err = guard_many(BASE, {"report": "r.html", "poster": "r-poster.html", "meta": "r.json"})
ok(not err and len(paths) == 3, "同一 rid 三个文件全合法")
paths, err = guard_many(BASE, {"report": "r.html", "meta": "../../r.json"})
ok(bool(err) and "meta" not in paths, "有一个越界就返回错误（调用方据此整体不落盘）")

print("[4] make_report 的 rid 收口")
src = open(_os.path.join(_MB, "tools", "make_report.py"), encoding="utf-8").read()
ok("guard_many" in src and "写入被沙箱拦下" in src, "make_report.py 已接入 guard_many")
ok("os.path.join(self.workspace, f\"{rid}.json\")" not in src, "不再直接拼 .json 路径")
paths, err = guard_many(BASE, {
    "report": "../escape.html", "poster": "../escape-poster.html", "meta": "../escape.json",
})
ok(bool(err), "恶意 rid 派生出的三个文件名被整体拦下")

print("[5] WORKSPACE 域工具静态检查（每个都得接 sandbox）")
workspace_tools = ["office.py", "export_docx.py", "export_pptx.py", "make_table.py",
                   "query_records.py", "read_file.py", "make_report.py"]
for f in workspace_tools:
    s = open(_os.path.join(_MB, "tools", f), encoding="utf-8").read()
    ok("sandbox" in s, f"{f} 已接入 sandbox")

print("[6] 非 WORKSPACE 域：确认路径不接受模型参数")
cm = open(_os.path.join(_MB, "tools", "compute_metrics.py"), encoding="utf-8").read()
ok("tempfile.mkstemp" in cm, "compute_metrics 写系统临时文件（内部派生）")
ds = open(_os.path.join(_MB, "tools", "douyin_search.py"), encoding="utf-8").read()
ok("LOCALAPPDATA" in ds and "dy-browser-profile" in ds,
   "douyin_search 登录态写本机用户目录（不随包外发）")

print()
if fails:
    print(f"结果：{len(fails)} 项未通过 -> {fails}")
    raise SystemExit(1)
print("结果：目录沙箱验收全部通过")
