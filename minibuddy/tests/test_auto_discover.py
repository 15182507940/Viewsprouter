"""自动发现功能的测试（不需要浏览器、不需要网络）。

覆盖：候选目录扫描 / 指纹去重 / 正在写入的文件跳过 / 内容嗅探 / 大小与后缀过滤。
"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import io
import os
import sys
import tempfile
import time

sys.path.insert(0, _MB)

import auto_discover as A
import app as APP

PASS, FAIL = [0], [0]


def check(name, cond, detail=""):
    if cond:
        PASS[0] += 1
        print("  ✓ %s" % name)
    else:
        FAIL[0] += 1
        print("  ✗ %s   %s" % (name, detail))


def main():
    tmp = tempfile.mkdtemp(prefix="mwb_auto_")
    state = os.path.join(tmp, "state.json")

    csv_path = os.path.join(tmp, "观看记录.csv")
    with io.open(csv_path, "w", encoding="utf-8-sig") as f:
        f.write("title,platform,category,duration_sec,watched_sec,watched_at,liked,saved,finished\n")
        for i in range(5):
            f.write("测试视频%d,B站,知识,300,-1,2026-10-0%d 20:00:00,0,0,0\n" % (i, i + 1))

    print("【1】后缀与体积过滤")
    with io.open(os.path.join(tmp, "note.png"), "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + b"0" * 100)
    with io.open(os.path.join(tmp, "empty.json"), "w") as f:
        f.write("")
    names = [x["name"] for x in A.list_files([tmp])]
    check("只收 .json/.csv/.txt", "note.png" not in names, names)
    check("空文件被跳过", "empty.json" not in names, names)
    check("CSV 能列出", "观看记录.csv" in names, names)

    print("\n【2】正在写入的文件先不处理")
    fresh, _ = A.find_new([tmp], state)
    check("刚改过的文件被暂缓", not any(x["name"] == "观看记录.csv" for x in fresh),
          [x["name"] for x in fresh])
    old = time.time() - 60
    os.utime(csv_path, (old, old))
    fresh, _ = A.find_new([tmp], state)
    check("稳定后的文件被纳入", any(x["name"] == "观看记录.csv" for x in fresh),
          [x["name"] for x in fresh])

    print("\n【3】内容嗅探（用真实解析器判断，避免误判）")
    rows, meta = A.probe(csv_path, APP._parse_import)
    check("CSV 被正确解析", rows is not None and len(rows) == 5, len(rows or []))
    bad = os.path.join(tmp, "配置.json")
    with io.open(bad, "w", encoding="utf-8") as f:
        f.write('{"name": "某个配置", "version": 2}')
    old = time.time() - 60
    os.utime(bad, (old, old))
    rows2, _ = A.probe(bad, APP._parse_import)
    check("普通 JSON 不被当成记录", rows2 is None, rows2)

    print("\n【4】过短的文件不自动导入")
    short = os.path.join(tmp, "只有一条.csv")
    with io.open(short, "w", encoding="utf-8-sig") as f:
        f.write("title,platform,category,duration_sec,watched_sec,watched_at,liked,saved,finished\n")
        f.write("唯一一条,B站,知识,300,-1,2026-10-01 20:00:00,0,0,0\n")
    old = time.time() - 60
    os.utime(short, (old, old))
    rows3, _ = A.probe(short, APP._parse_import)
    check("少于 3 条视为无效", rows3 is None, rows3)

    print("\n【5】指纹去重")
    fresh, st = A.find_new([tmp], state)
    target = next((x for x in fresh if x["name"] == "观看记录.csv"), None)
    check("首次能找到目标文件", target is not None)
    A.mark_seen(state, st, target["fingerprint"])
    fresh2, _ = A.find_new([tmp], state)
    check("标记后不再重复出现",
          not any(x["name"] == "观看记录.csv" for x in fresh2),
          [x["name"] for x in fresh2])

    print("\n【6】文件被改动后会重新识别")
    with io.open(csv_path, "a", encoding="utf-8-sig") as f:
        f.write("新增了一条,B站,生活,120,-1,2026-10-09 21:00:00,0,0,0\n")
    old = time.time() - 60
    os.utime(csv_path, (old, old))
    fresh3, _ = A.find_new([tmp], state)
    check("内容变化后重新出现",
          any(x["name"] == "观看记录.csv" for x in fresh3),
          [x["name"] for x in fresh3])

    print("\n" + "=" * 58)
    print("通过 %d 项，失败 %d 项" % (PASS[0], FAIL[0]))
    print("=" * 58)
    return 1 if FAIL[0] else 0


if __name__ == "__main__":
    sys.exit(main())
