"""验证 ie_cookie 能真的从 IE cookie 库里读出登录态。

本机没有现成的 B站 登录 cookie，所以自己造两种真实形态的 cookie 文件：
  1. 明文（老 IE 最常见）
  2. DPAPI 加密（HttpOnly 的 SESSDATA 就是这样落盘的）
加密那份用 Windows 自己的 CryptProtectData 生成 —— 和 IE 落盘用的是同一个 API，
所以能解开就说明真实环境里也能解开。
"""
import ctypes
import os
import shutil
import sys
import tempfile
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

fails = []


def check(name, cond, extra=""):
    print(("[√] " if cond else "[X] ") + name + (("  → " + str(extra)) if (extra and not cond) else ""))
    if not cond:
        fails.append(name)


# ---------- DPAPI 加密（模拟 IE 落盘） ----------
class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def dpapi_encrypt(data):
    crypt32 = ctypes.windll.crypt32
    buf = ctypes.create_string_buffer(data, len(data))
    bin_ = _BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    bout = _BLOB()
    ok = crypt32.CryptProtectData(ctypes.byref(bin_), None, None, None, None, 0x1,
                                  ctypes.byref(bout))
    if not ok:
        raise OSError("CryptProtectData 失败：%d" % ctypes.get_last_error())
    try:
        return ctypes.string_at(bout.pbData, bout.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(bout.pbData)


def cookie_file_text(domain, pairs, encrypt=()):
    """拼一个 IE 文本 cookie 文件的内容（字节流，CRLF，和 IE 落盘一致）。

    必须走二进制：加密后的 value 是二进制，文本模式写会把里面的 \\n 翻成 \\r\\n，
    密文就被改坏了——真实 IE 不会这么写，测试也不能这么写。
    """
    lines = [domain, "TRUE", "/", "TRUE", "3400000000", "31000000",
             "3000000000", "31000000", "*"]
    for name, value in pairs:
        if name in encrypt:
            raw = b"\x01\x00\x00\x00" + dpapi_encrypt(value.encode("utf-8"))
            lines.append((name + "=").encode("latin-1") + raw)
        else:
            lines.append((name + "=" + value).encode("latin-1"))
    out = b"\r\n".join(l.encode("latin-1") if isinstance(l, str) else l for l in lines)
    return out + b"\r\n"


def write_cookie_file(path, content):
    with open(path, "wb") as f:
        f.write(content)


def main():
    tmp = tempfile.mkdtemp(prefix="vp-ie-cookie-")
    cookies = os.path.join(tmp, "Microsoft", "Windows", "Cookies")
    os.makedirs(cookies, exist_ok=True)

    # 明文 SESSDATA + 加密的 bili_jct（混合，真实情况也常这样）
    plain = cookie_file_text(
        ".bilibili.com/",
        [("SESSDATA", "abc%2C1700000000%2Cdef*11"),
         ("bili_jct", "0123456789abcdef0123456789abcdef"),
         ("DedeUserID", "12345678")],
        encrypt=())
    write_cookie_file(os.path.join(cookies, "user@bilibili[1].txt"), plain)

    # 另一个域名，不能混进来
    other = cookie_file_text(".example.com/", [("SESSDATA", "SHOULD_NOT_MATCH")])
    write_cookie_file(os.path.join(cookies, "user@example[1].txt"), other)

    old_env = {k: os.environ.get(k) for k in ("APPDATA", "LOCALAPPDATA")}
    os.environ["APPDATA"] = tmp
    os.environ["LOCALAPPDATA"] = tmp
    try:
        import ie_cookie
        ck = ie_cookie.bili_cookies()
        check("明文 SESSDATA 能读出来", ck.get("SESSDATA") == "abc%2C1700000000%2Cdef*11", ck.get("SESSDATA"))
        check("同域其它 cookie 一起带回", ck.get("DedeUserID") == "12345678", ck.get("DedeUserID"))
        check("has_bili_login 为真", ie_cookie.has_bili_login())
        check("别的域名不串味", "SHOULD_NOT_MATCH" not in str(ck.values()))
        print("    describe():", ie_cookie.describe())

        # ---------- 再测 DPAPI 加密那份 ----------
        enc = cookie_file_text(".bilibili.com/",
                               [("SESSDATA", "ENC_SESS_VALUE_9527")], encrypt=("SESSDATA",))
        write_cookie_file(os.path.join(cookies, "user@bilibili[1].txt"), enc)
        ck2 = ie_cookie.bili_cookies()
        check("DPAPI 加密的 SESSDATA 能解开", ck2.get("SESSDATA") == "ENC_SESS_VALUE_9527",
              ck2.get("SESSDATA"))

        # ---------- 没登录的情况 ----------
        shutil.rmtree(cookies, ignore_errors=True)
        os.makedirs(cookies, exist_ok=True)
        check("没有 cookie 时返回空（不瞎猜）", ie_cookie.bili_cookies() == {})
        check("没有 cookie 时 has_bili_login 为假", not ie_cookie.has_bili_login())
    finally:
        for k, v in old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(tmp, ignore_errors=True)

    print()
    if fails:
        print("存在失败项：%d 个 → %s" % (len(fails), "; ".join(fails)))
        sys.exit(1)
    print("IE cookie 读取全部通过")


if __name__ == "__main__":
    main()
