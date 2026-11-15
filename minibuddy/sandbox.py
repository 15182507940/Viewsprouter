"""目录沙箱：模型给出的写文件路径必须落在 workspace 里。

为什么需要：模型（尤其被提示词带偏时）会给出 `../../evil.md`、`C:\\Windows\\x.txt`、
`/etc/passwd` 这类路径。以前的写文件工具只取 `os.path.basename`，等于悄悄改名后落在
workspace 里——界面上显示「成功」，模型却以为写到了别处，下一次还会这么写。

现在的策略是**直接拒绝并说明原因**，让模型自己纠正。这同时把「失败重试」变成了
可以现场演示的能力：给一个越界路径 → 工具报错 → 模型换个合法文件名重试成功。
"""
import os


class SandboxError(Exception):
    """路径越界或非法。"""


def resolve(base, name, allow_subdir=False):
    """把 name 解析成 base 内的绝对路径；越界就抛 SandboxError。

    base 是允许写入的根目录（一般是 workspace），name 是模型给的文件名。
    """
    raw = str(name or "").strip().replace("\\", "/")
    if not raw:
        raise SandboxError("文件名为空")
    if "\x00" in raw:
        raise SandboxError("文件名含非法字符")
    if raw.startswith("//"):
        raise SandboxError(f"不接受网络路径：{raw}")
    if raw.startswith("/") or (len(raw) > 1 and raw[1] == ":"):
        raise SandboxError(f"只接受相对文件名，收到的是绝对路径：{raw}")

    # Windows / POSIX 文件名非法字符。rid 这类由参数拼出来的名字尤其要挡，
    # 否则 open() 会抛 OSError，界面上只显示一句看不懂的「写入失败」。
    if any(ch in raw for ch in '<>:"|?*\r\n\t'):
        raise SandboxError(f"文件名含非法字符：{raw}")

    parts = [p for p in raw.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise SandboxError(f"路径不能跳出工作区：{raw}")
    if not allow_subdir and len(parts) > 1:
        raise SandboxError(f"不允许建子目录，请直接给文件名：{raw}")

    base_abs = os.path.abspath(base)
    target = os.path.abspath(os.path.join(base_abs, *parts))
    if target != base_abs and not target.startswith(base_abs + os.sep):
        raise SandboxError(f"目标不在工作区内：{raw}")
    return target


def check(base, name, allow_subdir=False):
    """不抛异常的版本：返回 (路径, 错误文案)。给人看的提示里带上允许的目录。"""
    try:
        return resolve(base, name, allow_subdir=allow_subdir), ""
    except SandboxError as e:
        return None, f"{e}（只允许写到工作区目录内）"


def guard_many(base, names, allow_subdir=False):
    """一次校验一组同源文件名（例如同一 rid 派生出的 .html / -poster.html / .json）。

    返回 ({"键": 绝对路径}, 错误文案)。只要有一个不合法就整体不落盘，
    避免「长报告写成功了、海报写到别处去」这种半截状态。
    """
    out, errs = {}, []
    for key, name in (names or {}).items():
        try:
            out[key] = resolve(base, name, allow_subdir=allow_subdir)
        except SandboxError as e:
            errs.append(f"{key}: {e}")
    return out, "；".join(errs) + ("（只允许写到工作区目录内）" if errs else "")
