# -*- coding: utf-8 -*-
"""Viewsprouter 环境体检（分发前 / 换机后跑这一条）。

用法：
    python doctor.py          只体检
    python doctor.py --quiet  只输出结论（给 run.bat 用）

为什么需要它：这个产品有 5 处能力「长在本机上」（编译器产物、API 密钥、
浏览器授权、采集插件、Python 环境）。任何一处没跟着走，对应功能就会
在别人电脑上「消失」，而且报错往往看不出根因。体检把这几件事一次问清。
"""
import io
import json
import os
import socket
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ENGINE = os.path.join(ROOT, "cpp-engine", "engine.exe")
SAMPLE = os.path.join(ROOT, "samples", "demo_cocoon.csv")
# 钥匙只在工程目录之外的用户目录里，绝不从工程内 .env 读
ENV_FILE = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                        "Viewsprouter", "key.env")
EXAMPLE_FILE = os.path.join(HERE, "key.env.example")
PORT = int(os.getenv("PORT", "8000"))

OK, WARN, BAD, INFO = "✓", "△", "✗", "·"
rows = []          # (环节, 状态, 说明, 修复建议)
quick = []         # 只有致命项才进这里


def _w(text):
    """中文字符占两格，按显示宽度补空格，保证终端里能对齐。"""
    import unicodedata
    n = 0
    for ch in str(text):
        n += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return str(text) + " " * max(2, 22 - n)


def add(name, state, detail, fix=""):
    rows.append((name, state, detail, fix))
    if state in (BAD, WARN):
        quick.append((name, state, detail, fix))


def check_python():
    v = sys.version_info
    good = v >= (3, 9)
    add("Python 版本", OK if good else BAD, "%d.%d.%d" % v[:3],
        "" if good else "装 Python 3.9+，安装时勾选 Add Python to PATH")
    return good


def check_deps():
    missing = []
    mods = [("flask", "flask"), ("openai", "openai"),
            ("dotenv", "python-dotenv"), ("requests", "requests")]
    for mod, pkg in mods:
        try:
            __import__(mod)
            try:
                from importlib.metadata import version as _v
                ver = _v(pkg)
            except Exception:
                ver = "已安装"
            add("依赖 " + pkg, OK, ver)
        except Exception:
            missing.append(pkg)
            add("依赖 " + pkg, BAD, "未安装", "python -m pip install -r requirements.txt")
    return not missing


def check_engine():
    """引擎在不在、能不能跑、换台电脑还能不能跑。"""
    if not os.path.exists(ENGINE):
        add("C++ 统计引擎", BAD, "engine.exe 不存在",
            "运行 cpp-engine\\build.bat（需要 g++）；或从完整分发包里拿 engine.exe")
        return False

    # 换机可移植性：动态链接会在没装 MinGW 的电脑上直接起不来
    try:
        blob = open(ENGINE, "rb").read()
        dyn = b"libstdc++-6.dll" in blob or b"libgcc_s_seh-1.dll" in blob
    except Exception:
        blob, dyn = b"", False
    size = len(blob) / 1024.0

    if dyn:
        add("C++ 统计引擎", WARN, "engine.exe %.0f KB，依赖 MinGW 运行库" % size,
            "在 cpp-engine 里重新编译：g++ -O2 -std=c++17 -static -static-libgcc "
            "-static-libstdc++ main.cpp -o engine.exe（否则别人电脑上会直接运行失败）")
    else:
        add("C++ 统计引擎", OK, "engine.exe %.0f KB，静态链接，可随包分发" % size)

    # 实跑一次，确认能出 JSON
    if not os.path.exists(SAMPLE):
        return not dyn
    try:
        with open(SAMPLE, "rb") as fh:
            p = subprocess.run([ENGINE], stdin=fh, capture_output=True, timeout=30)
        out = json.loads(p.stdout.decode("utf-8", "ignore") or "{}")
        if out.get("total"):
            add("引擎试运行", OK, "样例 180 条 → 信息熵 %.2f" % out.get("entropy", 0))
            return not dyn
        add("引擎试运行", BAD, "输出为空：%s" % (p.stderr.decode("utf-8", "ignore")[:80]),
            "重新编译 cpp-engine，或改用「导入记录」验证")
        return False
    except Exception as e:
        add("引擎试运行", BAD, "无法执行：%s" % str(e)[:80],
            "多为缺少运行库或被杀毒软件拦截；重新编译为静态版本")
        return False


def check_data():
    need = ["demo_cocoon.csv", "demo_balanced.csv"]
    have = [f for f in need if os.path.exists(os.path.join(ROOT, "samples", f))]
    add("样例数据", OK if len(have) == len(need) else BAD,
        "%d/%d 份" % (len(have), len(need)),
        "" if len(have) == len(need) else "python samples/gen_samples.py 重新生成")
    return len(have) == len(need)


def check_key():
    """有没有大模型钥匙。只显示「有/无」，绝不回显 key 的任何内容。"""
    if os.getenv("DEEPSEEK_API_KEY", "").strip():
        add("大模型钥匙", OK, "已配置（来自环境变量）")
        return True
    if not os.path.exists(ENV_FILE):
        add("大模型钥匙", WARN, "没有钥匙文件（软件会全锁死）",
            r"把 key.env.example 复制到 %APPDATA%\Viewsprouter\key.env 并填入自己的 key")
        return False
    txt = io.open(ENV_FILE, encoding="utf-8", errors="ignore").read()
    key = ""
    for line in txt.splitlines():
        if line.strip().startswith("DEEPSEEK_API_KEY="):
            key = line.split("=", 1)[1].strip()
    if not key or "在此填入" in key or "在此" in key or key.endswith("***"):
        add("大模型钥匙", WARN, "钥匙文件里密钥为空或仍是占位符（软件会全锁死）",
            "填入自己的 DEEPSEEK_API_KEY 后重启；钥匙不要发给任何人")
        return False
    add("大模型钥匙", OK, "已配置（钥匙文件有效，内容不显示）")
    return True


def check_port():
    ready = False
    s = socket.socket()
    s.settimeout(0.5)
    try:
        ready = s.connect_ex(("127.0.0.1", PORT)) == 0
    finally:
        s.close()
    if ready:
        add("端口 %d" % PORT, INFO, "已在监听（可能已经启动过）")
    else:
        add("端口 %d" % PORT, OK, "空闲")
    return True


def check_bili_live():
    """B站采集已改为「直接连你已登录的浏览器」：不再需要装插件。"""
    p = os.path.join(ROOT, "minibuddy", "bili_live.py")
    if not os.path.exists(p):
        add("B站采集", FAIL, "bili_live.py 缺失", "分发包漏文件了，重新打一次")
        return False
    add("B站采集", INFO, "直连浏览器取数（需在 edge://inspect 勾一次「允许远程调试」）")
    return True


def check_douyin():
    add("抖音实时采集", INFO,
        "依赖本机 Edge/Chrome 的「允许远程调试」授权，按机器生效，无法随包分发",
        "对方要么自己授权一次，要么走「导入记录 / 样例数据」")
    return True


def check_office():
    """Word / Excel / PPT 导出是不是真的能用：内存里各生成一份，校验是合法 zip 且含关键部件。

    这一行以前直接照抄了 core 的结论——那不叫检查，绿了也可能是坏的导出。
    现在真跑一次生成（不落盘、不占工作区），坏没坏当场看得出来。
    """
    import io
    import zipfile
    try:
        pkg = os.path.join(ROOT, "minibuddy")
        if pkg not in sys.path:
            sys.path.insert(0, pkg)
        from tools.export_docx import build_docx_bytes
        from tools.make_table import build_xlsx_bytes
        from tools.export_pptx import build_pptx_bytes, cover_slide

        doc = zipfile.ZipFile(io.BytesIO(build_docx_bytes("# 体检\n\n- 一行正文\n")))
        if "word/document.xml" not in doc.namelist():
            raise RuntimeError("docx 缺 word/document.xml")
        book = zipfile.ZipFile(io.BytesIO(build_xlsx_bytes(["列"], [["值"]])))
        if "xl/worksheets/sheet1.xml" not in book.namelist():
            raise RuntimeError("xlsx 缺 xl/worksheets/sheet1.xml")
        slide = cover_slide("体检", "副标题", "0E7C66", "测试")
        deck = zipfile.ZipFile(io.BytesIO(build_pptx_bytes([("cover", slide)], title="体检")))
        if "ppt/presentation.xml" not in deck.namelist():
            raise RuntimeError("pptx 缺 ppt/presentation.xml")
    except Exception as e:
        add("Word/Excel/PPT 导出", FAIL, "生成失败：%s: %s" % (type(e).__name__, e),
            "确认 tools/ 下 export_docx.py、make_table.py、export_pptx.py 随包发出")
        return False
    add("Word/Excel/PPT 导出", OK, "docx / xlsx / pptx 均能生成（内存自测，不落盘）")
    return True


def main():
    quiet = "--quiet" in sys.argv
    if not quiet:
        print("Viewsprouter 环境体检\n" + "=" * 54)

    core = all([check_python(), check_deps(), check_engine(), check_data()])
    smart = check_key()
    check_port()
    check_bili_live()
    check_douyin()
    office = check_office()

    if not quiet:
        print("\n逐项结果\n" + "-" * 54)
        for name, state, detail, fix in rows:
            print("  %s %s%s" % (state, _w(name), detail))
            if fix:
                print("    %s→ %s" % (" " * 18, fix))

    # ---- 功能可用性矩阵：把「缺什么」翻译成「哪个功能没了」 ----
    print("\n功能可用性\n" + "-" * 54)
    matrix = [
        ("核心检测（读记录→五维指标→雷达图→报告）", core and smart),
        ("智能分析（心理画像 / 破壁建议 / 对话追问）", core and smart),
        ("Word/Excel/PPT 导出", office and smart),
        ("B站采集", None),
        ("抖音实时采集", None),
    ]
    for name, ok in matrix:
        mark = OK if ok else (WARN if ok is None else BAD)
        tail = "" if ok is not None else "需本机环境配合（见上）"
        print("  %s %s%s" % (mark, _w(name), tail))

    print()
    if not core:
        print("结论：核心链路跑不通 —— 上面标 ✗ 的项必须修完。")
        return 1
    if not smart:
        print("结论：没有钥匙，软件打开后所有功能锁定（弹窗不可关闭、不能出报告）。")
        print(r"      按 key.env.example 说明把钥匙放到 %APPDATA%\Viewsprouter\key.env 后重启。")
        print("      发干净包给别人时这是正常状态，不是故障。")
        return 0
    print("结论：AI 已就绪，本机功能齐全。")
    print("      注意：钥匙在本机 %APPDATA%\\Viewsprouter\\key.env，不随源码发出去。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
