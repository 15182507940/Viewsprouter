"""admin_auth：给 /api/admin/* 加一层可选的「接口级鉴权 + token 过期」。

设计原则（2026-11-26）：
1. **默认不启用**：没设 VP_ADMIN_TOKEN 时行为与改动前完全一致——
   队友的 admin.html、现有测试、答辩现场都不受影响。这是「可选启用」，不是强制改造。
2. **启用后每个接口都验**：不是靠前端藏按钮。未带 token / token 过期 / 签名不对 → 401。
3. **token 自包含 + 签名**：格式 `base64(payload).base64(hmac)`，payload 含 uid 和
   签发时间戳；密钥来自 VP_ADMIN_TOKEN（只存服务端，不进前端、不进仓库）。
4. **白名单接口不受影响**：心跳、反馈、构建信息等仍照常放行。

怎么启用（答辩演示时用）：
    set VP_ADMIN_TOKEN=一个只有你知道的随机串
    然后调用 /api/admin/auth/token 拿一个 12 小时有效的 token
    （或直接用 VP_ADMIN_TOKEN 本身当长期口令，两种都认）

为什么这样做：
    「藏按钮」是前端约束，「每个接口验签」才是服务端约束——
    这是成熟后台管理页和标准鉴权的核心区别。
"""
import base64
import hashlib
import hmac
import json
import os
import time

TTL = 12 * 3600          # 签发的 token 12 小时过期
ENV = "VP_ADMIN_TOKEN"


def enabled():
    return bool((os.getenv(ENV) or "").strip())


def _secret():
    return (os.getenv(ENV) or "").strip().encode("utf-8")


def _b64(b):
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _unb64(s):
    s = str(s or "")
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def issue(subject="admin", ttl=TTL):
    """签发一个自包含 token（含签发时间 + HMAC 签名）。"""
    if not enabled():
        return ""
    payload = {"sub": subject, "iat": int(time.time()),
               "exp": int(time.time()) + int(ttl)}
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    sig = hmac.new(_secret(), raw, hashlib.sha256).digest()
    return _b64(raw) + "." + _b64(sig)


def verify(token, now=None):
    """验签 + 过期检查。返回 payload 或 None。"""
    if not enabled():
        return {"sub": "disabled", "iat": 0, "exp": 0}
    t = str(token or "").strip()
    # 直接把 VP_ADMIN_TOKEN 当口令用也认（方便答辩现场，不必先换 token）
    if t and hmac.compare_digest(t, (os.getenv(ENV) or "").strip()):
        return {"sub": "master", "iat": 0, "exp": 0}
    if "." not in t:
        return None
    p, s = t.split(".", 1)
    try:
        raw, sig = _unb64(p), _unb64(s)
    except Exception:
        return None
    expect = hmac.new(_secret(), raw, hashlib.sha256).digest()
    if not hmac.compare_digest(sig, expect):
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        return None
    exp = int(data.get("exp") or 0)
    if exp and exp < int(now or time.time()):
        return None
    return data


def from_request(req):
    """从 Header / query / cookie 里取 token（兼容 iframe 无法设 Header 的场景）。"""
    return (req.headers.get("X-Admin-Token")
            or (req.headers.get("Authorization") or "").replace("Bearer ", "").strip()
            or req.args.get("admin_token")
            or req.cookies.get("vp_admin_token")
            or "")
