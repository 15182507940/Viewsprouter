# -*- coding: utf-8 -*-
"""团队测试台账 · 本机侧云客户端（可选功能）。

设计铁律：
1. **默认关闭**：没配 VP_CLOUD_URL / team_config.json 时所有函数直接返回「未启用」，
   本地单机行为一点不变。断网、超时、云端挂了，一律静默降级，绝不抛异常、
   绝不阻塞检测、绝不把错误弹给用户。
2. **只发元数据**：上报字段写死在白名单里，客户端这边也不会把观看记录拼进请求。
   云端服务端另有字段白名单硬拦，双保险。
3. **口令不落盘**：管理员口令只从本次 HTTP 请求里拿，转发给云端后立即丢弃，
   不写文件、不进日志、不随包。
4. **身份只存本机**：登记得到的 uid/token 存在 WORKSPACE/team_identity.json，
   不进 git、不随 exe 分发（打包脚本不收集 WORKSPACE 运行数据）。
"""
import hashlib
import io
import json
import os
import platform
import threading
from urllib.parse import quote, urlsplit, urlunsplit, parse_qsl, urlencode
import urllib.error
import urllib.request

_TIMEOUT = 2.5
_IDENTITY_FILE = "team_identity.json"

# 云端只接受这些字段；多一个都不发。
_JOIN_KEYS = ("invite", "name", "machine", "version", "build", "platform", "reports")
_BEAT_KEYS = ("uid", "token", "version", "build", "reports")


def _config_dir():
    """冻结包里 __file__ 指向 PYZ 虚拟路径，必须用路径垫片拿到真实的 minibuddy 目录。"""
    try:
        import runtime_paths as P
        return P.HERE
    except Exception:
        return os.path.dirname(os.path.abspath(__file__))


def _config():
    """云端地址与邀请码。优先级：环境变量 > 本机 team_config.json > 未启用。仓库只带 team_config.example.json 示例。"""
    url = (os.environ.get("VP_CLOUD_URL") or "").strip().rstrip("/")
    invite = (os.environ.get("VP_INVITE_CODE") or "").strip()
    sharecode = (os.environ.get("VP_SHARECODE") or "").strip()
    if not url:
        try:
            cfg = os.path.join(_config_dir(), "team_config.json")
            with io.open(cfg, encoding="utf-8") as f:
                d = json.load(f) or {}
            url = str(d.get("url") or "").strip().rstrip("/")
            invite = invite or str(d.get("invite") or "").strip()
            sharecode = sharecode or str(d.get("sharecode") or "").strip()
        except Exception:
            pass
    return {"url": url, "invite": invite, "sharecode": sharecode,
            "enabled": bool(url)}


def _cloud_url(path):
    """给每个云端请求补上发布平台的 sharecode。

    发布网关要求所有请求（含 POST /api/*）都带 ?sharecode=...，裸域名会被 403
    「链接不完整」。这里统一注入，避免每个调用点各写一遍、漏一个就整条链路失效。
    """
    cfg = _config()
    if not cfg["sharecode"]:
        return cfg["url"] + path
    parts = urlsplit(cfg["url"] + path)
    q = dict(parse_qsl(parts.query, keep_blank_values=True))
    q["sharecode"] = cfg["sharecode"]
    return urlunsplit((parts.scheme, parts.netloc, parts.path,
                       urlencode(q), parts.fragment))


def _identity_path(workspace):
    return os.path.join(workspace, _IDENTITY_FILE)


# ---------------------------------------------------------------------------
# 同意状态（11-26）：和 id/token 一起存本机，三态 joined / local / left。
#   joined = 已同意并在上报；local = 选了「仅本机」，永不联网；
#   left   = 曾在测但退出了（云端记录保留，停止心跳 → 看板灰点）。
# 没 consent 字段的老身份按 joined 处理（向后兼容队友旧版）。
# ---------------------------------------------------------------------------
def consent(workspace):
    """返回 'joined' / 'local' / 'left' / ''（未询问）。"""
    ident = _load_identity(workspace)
    if not ident:
        # 本机另有同意标记文件（选「仅本机」时还没有身份）
        try:
            with io.open(os.path.join(workspace, "team_consent.json"), encoding="utf-8") as f:
                return str((json.load(f) or {}).get("state") or "")
        except Exception:
            return ""
    return str(ident.get("consent") or "joined")


def set_consent(workspace, state):
    """写同意状态。仅本机/已退出时写独立文件，不依赖云端身份。"""
    state = str(state or "")
    if state not in ("joined", "local", "left"):
        return False
    ident = _load_identity(workspace)
    try:
        os.makedirs(workspace, exist_ok=True)
        p = os.path.join(workspace, "team_consent.json")
        tmp = p + ".tmp"
        with io.open(tmp, "w", encoding="utf-8") as f:
            json.dump({"state": state}, f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)
        if ident:
            ident["consent"] = state
            _save_identity(workspace, ident)
        return True
    except Exception:
        return False


def needs_prompt(workspace):
    """启动时是否该弹授权框：云端启用 + 还没有任何同意状态。"""
    return bool(_config()["enabled"] and not consent(workspace))


def local_state(workspace):
    """本机侧状态，不联网（给左栏「加入/退出测试」开关用）。"""
    cfg = _config()
    ident = _load_identity(workspace) or {}
    return {
        "enabled": bool(cfg["enabled"]),
        "consent": consent(workspace),
        "registered": bool(ident),
        "name": str(ident.get("name") or ""),
    }


def display_name(workspace, base_name):
    """昵称 + 机器区分码，避免两个「张三」在名单里分不清。

    服务端昵称只收 1-24 位中英文/数字，所以后缀用 4 位十六进制（机器名 hash），
    不含括号/横线，如「张三7F2A」。总长超 24 就截断昵称部分。
    """
    base = str(base_name or "").strip()[:24]
    tag = hashlib.md5(platform.node().encode("utf-8", "replace")).hexdigest()[:4].upper()
    room = 24 - len(tag)
    return (base[:room] + tag) if base else tag


def _load_identity(workspace):
    try:
        with io.open(_identity_path(workspace), encoding="utf-8") as f:
            d = json.load(f) or {}
        if d.get("uid") and d.get("token"):
            return d
    except Exception:
        pass
    return {}


def _save_identity(workspace, d):
    try:
        os.makedirs(workspace, exist_ok=True)
        tmp = _identity_path(workspace) + ".tmp"
        with io.open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        os.replace(tmp, _identity_path(workspace))
    except Exception:
        pass


def _request(url, payload=None, timeout=_TIMEOUT):
    """单次 HTTP。任何失败都返回 None，调用方据此静默降级。"""
    try:
        if payload is None:
            req = urllib.request.Request(url)
        else:
            req = urllib.request.Request(
                url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def _meta(workspace, build="", version=""):
    """组装元数据：绝不含 CSV / 标题 / 报告内容。"""
    reports = 0
    try:
        rd = os.path.join(workspace, "reports")
        if os.path.isdir(rd):
            reports = len([x for x in os.listdir(rd) if x.endswith(".html")])
    except Exception:
        pass
    return {
        "version": str(version or "")[:24],
        "build": str(build or "")[:24],
        "machine": platform.node()[:64],
        "platform": (platform.system() + " " + platform.release())[:24],
        "reports": int(reports),
    }


def status(workspace):
    """台账状态：是否启用、本机是否已登记、云端是否可达。"""
    cfg = _config()
    ident = _load_identity(workspace)
    out = {
        "enabled": cfg["enabled"],
        "registered": bool(ident),
        "consent": consent(workspace),
        "needs_prompt": needs_prompt(workspace),
        "name": ident.get("name", ""),
        "uid": ident.get("uid", ""),
        "cloud_ok": False,
        "privacy": "仅上传昵称/机器名/版本/报告数/最近启动时间；不上传任何观看记录与报告内容",
    }
    if not cfg["enabled"]:
        return out
    # 首次冷启动 TLS 握手偶尔会超过 1.5s，探测给 3s，避免误报「云端不可达」。
    d = _request(_cloud_url("/api/health"), timeout=3.0)
    out["cloud_ok"] = bool(d and d.get("ok"))
    return out


def register(workspace, name, invite="", build="", version=""):
    """登记为测试者。成功返回 {ok, uid, name}，失败返回 {ok:False, msg}。"""
    cfg = _config()
    if not cfg["enabled"]:
        return {"ok": False, "msg": "未配置云端台账（可选功能，本地功能不受影响）"}
    nm = str(name or "").strip()[:24]
    if not nm:
        return {"ok": False, "msg": "请填写昵称"}
    code = str(invite or "").strip() or cfg["invite"]
    if not code:
        return {"ok": False, "msg": "缺少团队邀请码，请向分发者索取"}
    payload = {k: v for k, v in dict(
        invite=code, name=nm, **_meta(workspace, build, version)).items()
        if k in _JOIN_KEYS}
    d = _request(_cloud_url("/api/register"), payload)
    if not d or not d.get("ok"):
        return {"ok": False, "msg": "云端不可达或邀请码不正确（本地功能不受影响）"}
    ident = {"uid": d.get("uid"), "token": d.get("token"),
             "name": nm, "consent": "joined"}
    _save_identity(workspace, ident)
    set_consent(workspace, "joined")
    return {"ok": True, "uid": ident["uid"], "name": nm}


def unregister(workspace):
    """退出台账：本机标记 left + 删云端身份/token；云端名单记录保留。

    不再心跳后，看板 last_seen 停在退出时刻，5 分钟后绿点变灰——
    这就是不改服务端能做到的「已退出标记」，管理员看灰点即可识别。
    """
    set_consent(workspace, "left")
    try:
        os.remove(_identity_path(workspace))
    except Exception:
        pass
    return {"ok": True}


def beat(workspace, build="", version="", async_=True):
    """上报一次在线状态。默认后台线程，绝不阻塞启动/检测。"""
    cfg = _config()
    ident = _load_identity(workspace)
    if not (cfg["enabled"] and ident):
        return {"ok": False, "skipped": True}

    def _do():
        payload = {k: v for k, v in dict(
            uid=ident["uid"], token=ident["token"],
            **_meta(workspace, build, version)).items() if k in _BEAT_KEYS}
        _request(_cloud_url("/api/beat"), payload, timeout=1.5)

    if async_:
        threading.Thread(target=_do, daemon=True).start()
        return {"ok": True, "async": True}
    return _do() or {"ok": True}


def roster(admin_key):
    """管理员拉名单。口令只经本次调用，不落盘、不进日志。"""
    cfg = _config()
    if not cfg["enabled"]:
        return {"ok": False, "msg": "未配置云端台账", "testers": []}
    key = str(admin_key or "").strip()
    if not key:
        return {"ok": False, "msg": "请输入管理员口令", "testers": []}
    from urllib.parse import quote
    d = _request(_cloud_url("/api/roster?key=" + quote(key, safe="")), timeout=3.5)
    if not d:
        return {"ok": False, "msg": "云端不可达", "testers": []}
    if not d.get("ok"):
        return {"ok": False, "msg": d.get("msg") or "读取失败", "testers": []}
    return {"ok": True, "count": d.get("count", 0),
            "testers": d.get("testers") or [], "privacy": "metadata-only"}
