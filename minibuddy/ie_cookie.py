"""从 IE 的 cookie 库里取登录态 —— 解决「这台机器只有 IE」的问题。

原先的采集思路是：用 CDP 连上一个 Chromium 系浏览器，在 bilibili 页面里
`fetch` 历史接口，靠同源策略让浏览器自动带上登录 cookie。这条路依赖 CDP，
而 IE 根本不支持 CDP，所以只有 IE 的机器上永远采不到。

但「缺少 CDP」不等于「拿不到登录态」：用户在 IE 里登录 B站 之后，SESSDATA
就落在 IE 自己的 cookie 存储里。我们把它读出来，直接在 Python 侧带 cookie
请求接口即可 —— 全流程不需要任何浏览器自动化。

IE cookie 的两种存法（都得管，否则换台机器就失灵）：
  1. Win7 / IE9-11：每个域名一个文本文件，放在
     %APPDATA%\\Microsoft\\Windows\\Cookies[\\Low]\\，文件里第一行是域名，
     中间一行是 `*`，之后每行 `name=value`。
  2. 敏感 cookie（SESSDATA 通常是 HttpOnly）值会被 DPAPI 加密，落盘时前面
     带不可打印字节。同用户进程可以调 crypt32.CryptUnprotectData 解开，
     不需要密码、不需要管理员权限。

只做读取，不改动任何 cookie 文件；读不到就老实返回空，不猜。
"""
import ctypes
import os
import re
import sys
from ctypes import wintypes


# --------------------------------------------------------------------------
# DPAPI：解 IE 加密 cookie。用 ctypes 直接调 crypt32，不引入 pywin32
# --------------------------------------------------------------------------
class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD),
                ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi_decrypt(data):
    """解一段 DPAPI blob；不是合法 blob 就返回 None（调用方会当明文处理）。"""
    if not data or len(data) < 32:
        return None
    try:
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
    except Exception:
        return None

    blob_in = _BLOB(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)),
                                           ctypes.POINTER(ctypes.c_char)))
    blob_out = _BLOB()
    ok = crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None,
                                    0x1, ctypes.byref(blob_out))
    if not ok:
        return None
    try:
        raw = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)
    return raw


# DPAPI 的 provider GUID 固定是 DF9D8CD0-1501-11D1-8C7A-00C04FC297EB，
# 在 blob 里表现为这段字节序列。用它定位加密数据的真实起点。
_GUID_MARK = b"\xd0\x8c\x9d\xdf\x01\x15\xd1\x11\x8c\x7a\x00\xc0\x4f\xc2\x97\xeb"


def _decode_value(raw):
    """把 cookie 的原始字节还原成字符串：能解 DPAPI 就解，否则按 UTF-8/GBK 读。"""
    if not raw:
        return ""
    # 最常见的形态：明文，直接可读
    try:
        text = raw.decode("utf-8")
        if text.isprintable():
            return text
    except UnicodeDecodeError:
        pass

    # 加密形态：找 GUID 标记，往前对齐到 4 字节版本头，整段解
    pos = raw.find(_GUID_MARK)
    if pos >= 4:
        start = pos - 4                       # 版本头 0x01 0x00 0x00 0x00
        out = _dpapi_decrypt(raw[start:])
        if out:
            try:
                return out.decode("utf-8").strip("\x00")
            except UnicodeDecodeError:
                return out.decode("gbk", "ignore").strip("\x00")
    # 兜底：从头解一次（少数版本没有那 4 字节头）
    out = _dpapi_decrypt(raw)
    if out:
        try:
            return out.decode("utf-8").strip("\x00")
        except UnicodeDecodeError:
            return out.decode("gbk", "ignore").strip("\x00")

    return raw.decode("gbk", "ignore").strip("\x00")


# --------------------------------------------------------------------------
# 找 cookie 目录：Win7 和 Win8+ 的位置不一样，全都扫一遍
# --------------------------------------------------------------------------
def cookie_dirs():
    out = []
    for env in ("APPDATA", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if not base:
            continue
        for rel in (r"Microsoft\Windows\Cookies",
                    r"Microsoft\Windows\Cookies\Low",
                    r"Microsoft\Windows\INetCookies",
                    r"Microsoft\Windows\INetCookies\Low"):
            p = os.path.join(base, rel)
            if os.path.isdir(p) and p not in out:
                out.append(p)
    return out


def _domain_of_file(path):
    """读文件第一行当地的域名（IE 的文本 cookie 格式就是这样）。"""
    try:
        with open(path, "rb") as f:
            head = f.read(400)
    except OSError:
        return ""
    line = head.split(b"\n", 1)[0]
    return line.decode("latin-1", "ignore").strip().strip(".").lower()


_KV_HEAD = re.compile(rb"\n([\x21-\x3c\x3e-\x7e]+)=")   # 正文里每条 cookie 的起点


def _parse_cookie_file(path):
    """解析一个 IE cookie 文本文件，返回 [(name, value), ...]。"""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return []

    # 用 `*` 分隔「头信息」和「cookie 正文」
    idx = data.find(b"\n*\n")
    if idx < 0:
        idx = data.find(b"\r\n*\r\n")
    if idx < 0:
        return []
    body = data[idx:]
    _nl = body.find(b"\n")
    body = body[_nl + 1:] if _nl >= 0 else b""

    # 正文是若干条 `name=value`。这里**不能**按行切：HttpOnly 的 value 是
    # DPAPI 密文（二进制），里面完全可能夹着 \n 和 =，按行切会把一段值劈成两半，
    # 明文恰好没事、加密必坏。改成按「下一处 `\nname=`」定位值的终点，
    # 值本身原样保留（密文一个字节都不能动）。
    blob = b"\n" + body
    marks = list(_KV_HEAD.finditer(blob))
    out = []
    for i, m in enumerate(marks):
        nm = m.group(1).decode("latin-1")
        if not nm or nm.startswith("*"):
            continue
        start = m.end()
        end = marks[i + 1].start() if i + 1 < len(marks) else len(blob)
        val = _decode_value(blob[start:end].rstrip(b"\r\n"))
        if val:
            out.append((nm, val))
    return out


def load_for(domain, names=None):
    """取某个域名下的 cookie。

    domain 传主域即可（如 "bilibili.com"），子域会自动匹配。
    names 给定时只返回这些键（找不到的键不会出现在结果里）。
    返回 dict；一个都没找到就是空 dict —— 调用方据此判断「没登录」。
    """
    domain = (domain or "").lstrip(".").lower()
    want = set(names or [])
    found = {}

    for folder in cookie_dirs():
        try:
            entries = os.listdir(folder)
        except OSError:
            continue
        for fn in entries:
            if not fn.lower().endswith(".txt"):
                continue
            # 文件名通常是 `user@bilibili[1].txt`，先按名字粗筛省 IO
            low = fn.lower()
            if domain.split(".")[0] not in low and "cookie" not in low:
                continue
            path = os.path.join(folder, fn)
            if not os.path.isfile(path):
                continue
            dom = _domain_of_file(path)
            if dom and domain not in dom:
                continue
            for nm, val in _parse_cookie_file(path):
                if want and nm not in want:
                    continue
                found.setdefault(nm, val)
        # 不提前 break：IE 会把一部分 cookie 放到 `Cookies\Low` / `INetCookies\Low`，
        # 而 SESSDATA / sessionid 这种 HttpOnly 的恰好常在里面。只扫到第一个目录
        # 有东西就停，很容易只拿到 ttwid 之类、拿不到真正的登录票。
    return found


# --------------------------------------------------------------------------
# 对外的两个入口
# --------------------------------------------------------------------------
BILI_COOKIE_NAMES = ("SESSDATA", "bili_jct", "DedeUserID", "buvid3", "buvid4", "sid")


def bili_cookies():
    """返回 IE 里 B站 的登录 cookie；没有 SESSDATA 就返回空 dict。"""
    ck = load_for("bilibili.com", BILI_COOKIE_NAMES)
    if not ck.get("SESSDATA"):
        # 有的机器只存了非必填项，SESSDATA 单独再捞一遍（不限名字）
        ck2 = load_for("bilibili.com")
        for k in BILI_COOKIE_NAMES:
            if not ck.get(k) and ck2.get(k):
                ck[k] = ck2[k]
    return ck if ck.get("SESSDATA") else {}


def has_bili_login():
    return bool(bili_cookies())


def open_ie(url):
    """用 IE 打开一个地址，让用户去登录。返回是否成功发起。"""
    candidates = []
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(env)
        if base:
            candidates.append(os.path.join(base, "Internet Explorer", "iexplore.exe"))
    candidates.append(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                                   "System32", "iexplore.exe"))
    for exe in candidates:
        if os.path.isfile(exe):
            try:
                import subprocess
                subprocess.Popen([exe, url], close_fds=True)
                return True
            except Exception:
                continue
    # 找不到 iexplore 就用系统默认浏览器（这台机器上默认就是 IE）
    try:
        os.startfile(url)               # noqa: S606  Windows 专用
        return True
    except Exception:
        return False


def describe():
    """给日志/诊断用的一行说明：哪个目录、找到几条。"""
    dirs = cookie_dirs()
    ck = bili_cookies()
    return "IE cookie 目录 %d 个：%s；B站 登录态：%s" % (
        len(dirs), "; ".join(dirs) or "(无)",
        ("有（%s）" % "、".join(sorted(ck))) if ck else "无")
