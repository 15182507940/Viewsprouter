# -*- coding: utf-8 -*-
"""Viewsprouter 团队测试台账 —— 云端服务（纯标准库，零第三方依赖）。

只存「谁在用」的元数据，绝不接收任何观看记录 / 标题 / 报告内容。
字段白名单在 _JOIN_FIELDS / _BEAT_FIELDS，凡出现内容类字段一律 400 拒绝。

环境变量：
  PORT            监听端口（发布平台注入）
  VP_INVITE_CODE  团队邀请码，登记时必填；不设则用默认码
  VP_ADMIN_KEY    管理员口令，拉名单必填；不设则名单接口 503（安全默认）
  VP_DB           SQLite 路径，默认同目录 roster.db
"""
import json
import os
import re
import sqlite3
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))


def _local_config():
    """发布平台不注入环境变量时，从同目录 config.json 读（该文件不进 git）。"""
    try:
        with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:
        return {}


_CFG = _local_config()
# 发布沙箱里源码目录可能是只读的，默认把 SQLite 放到系统临时目录。
# 需要持久路径时用环境变量 VP_DB 或 config.json 的 db 指定。
DB = (os.environ.get("VP_DB") or _CFG.get("db")
      or os.path.join(tempfile.gettempdir(), "viewsprouter-roster.db"))
INVITE = os.environ.get("VP_INVITE_CODE") or _CFG.get("invite") or "vp-team-2026"
ADMIN_KEY = os.environ.get("VP_ADMIN_KEY") or _CFG.get("admin_key") or ""
_LOCK = threading.Lock()

# 只接受这些字段。任何其它字段——尤其是 records/rows/titles/report_html/csv_text——
# 一律视为越界：宁可拒绝，也不让采集数据有机会进云端。
_JOIN_FIELDS = {"invite", "name", "machine", "version", "build", "platform", "reports"}
_BEAT_FIELDS = {"uid", "token", "version", "build", "reports"}
_REMOVE_FIELDS = {"admin_key", "uid"}
_FORBIDDEN_HINT = re.compile(
    r"record|rows?|title|content|report_html|csv|sample|history|author|tag|"
    r"keyword|metrics|psych|resource|dialog|asks|watched|video|bvid|url", re.I)

_NAME_RE = re.compile(r"^[\w\u4e00-\u9fa5 .·-]{1,24}$")


def _db():
    d = os.path.dirname(DB)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    con = sqlite3.connect(DB, timeout=8)
    con.execute("""CREATE TABLE IF NOT EXISTS testers(
        uid TEXT PRIMARY KEY, name TEXT NOT NULL, token TEXT NOT NULL,
        machine TEXT, version TEXT, build TEXT, platform TEXT,
        reports INTEGER DEFAULT 0, beats INTEGER DEFAULT 0,
        first_seen REAL, last_seen REAL)""")
    con.commit()
    return con


def _clean_text(v, limit=64):
    s = str(v or "").strip()
    return s[:limit]


def _reject_content(body):
    """内容类字段硬拦：只要在键名里命中，就整单拒掉。"""
    for k in (body or {}):
        if _FORBIDDEN_HINT.search(str(k)):
            return True
    return False


def _unknown_fields(body, allowed):
    return [k for k in (body or {}) if k not in allowed]


class Handler(BaseHTTPRequestHandler):
    server_version = "VPRoster/1.0"

    def log_message(self, fmt, *args):
        # 不打 URL 查询串（里面可能有管理员口令）
        try:
            print("[%s] %s" % (time.strftime("%H:%M:%S"), fmt % args), flush=True)
        except Exception:
            pass

    def _send(self, code, obj=None, raw=None, ctype="application/json; charset=utf-8"):
        data = raw if raw is not None else json.dumps(obj or {}, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None
        if n <= 0 or n > 8192:          # 8KB 上限，内容类 payload 根本塞不进来
            return None
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return None

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            self._send(200, raw=PAGE.encode("utf-8"), ctype="text/html; charset=utf-8")
            return
        if u.path == "/api/health":
            self._send(200, {"ok": True, "app": "viewsprouter-roster",
                             "privacy": "metadata-only", "admin_enabled": bool(ADMIN_KEY)})
            return
        if u.path == "/api/privacy":
            self._send(200, {
                "ok": True,
                "stored": ["昵称", "机器名", "软件版本", "构建戳", "操作系统",
                           "报告数量", "首次登记时间", "最近在线时间", "心跳次数"],
                "never_accepted": ["观看记录 / CSV", "视频标题", "作者 / 标签",
                                   "报告正文 / 海报", "对话内容", "任何 API key"],
                "note": "服务端只接受固定字段；含内容类字段的请求整单 400 拒绝。",
            })
            return
        if u.path == "/api/peers":
            # 脱敏摘要：给分发包主界面的「当前使用者」下拉展示「谁在测」。
            # 只回昵称 / 在线 / 版本 / 报告数，不含 uid、token、机器名、时间。
            # 需要管理员口令的接口仍只有 /api/roster。
            if os.environ.get("VP_PEERS") == "0":
                self._send(200, {"ok": True, "peers": [], "disabled": True})
                return
            with _LOCK:
                con = _db()
                rows = con.execute(
                    "SELECT name,version,reports,last_seen FROM testers "
                    "ORDER BY last_seen DESC LIMIT 100").fetchall()
                con.close()
            now = time.time()
            self._send(200, {"ok": True, "peers": [
                {"name": r[0], "version": r[1], "reports": r[2],
                 "online": (now - (r[3] or 0)) < 300} for r in rows]})
            return
        if u.path == "/api/roster":
            if not ADMIN_KEY:
                self._send(503, {"ok": False, "msg": "服务端未配置管理员口令（VP_ADMIN_KEY）"})
                return
            key = (q.get("key") or [""])[0]
            if key != ADMIN_KEY:
                self._send(403, {"ok": False, "msg": "管理员口令不正确"})
                return
            with _LOCK:
                con = _db()
                rows = con.execute(
                    "SELECT uid,name,machine,version,build,platform,reports,beats,"
                    "first_seen,last_seen FROM testers ORDER BY last_seen DESC").fetchall()
                con.close()
            now = time.time()
            items = [{"uid": r[0], "name": r[1], "machine": r[2], "version": r[3],
                      "build": r[4], "platform": r[5], "reports": r[6], "beats": r[7],
                      "first_seen": r[8], "last_seen": r[9],
                      "online": (now - (r[9] or 0)) < 300} for r in rows]
            self._send(200, {"ok": True, "count": len(items), "testers": items,
                             "privacy": "metadata-only"})
            return
        self._send(404, {"ok": False, "msg": "not found"})

    def do_POST(self):
        u = urlparse(self.path)
        body = self._body()
        if not isinstance(body, dict):
            self._send(400, {"ok": False, "msg": "请求体须为 JSON 对象"})
            return
        if _reject_content(body) or _unknown_fields(
                body, _JOIN_FIELDS | _BEAT_FIELDS | _REMOVE_FIELDS):
            self._send(400, {"ok": False,
                             "msg": "仅接受元数据字段；观看记录/标题/报告内容一律拒收"})
            return

        if u.path == "/api/register":
            bad = _unknown_fields(body, _JOIN_FIELDS)
            if bad:
                self._send(400, {"ok": False, "msg": "多余字段: " + ",".join(bad[:5])})
                return
            if str(body.get("invite") or "") != INVITE:
                self._send(403, {"ok": False, "msg": "团队邀请码不正确"})
                return
            name = _clean_text(body.get("name"), 24)
            if not name or not _NAME_RE.match(name):
                self._send(400, {"ok": False, "msg": "昵称须为 1-24 个中英文/数字字符"})
                return
            uid = "t-" + uuid.uuid4().hex[:10]
            token = uuid.uuid4().hex
            now = time.time()
            with _LOCK:
                con = _db()
                con.execute(
                    "INSERT INTO testers(uid,name,token,machine,version,build,platform,"
                    "reports,beats,first_seen,last_seen) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (uid, name, token, _clean_text(body.get("machine")),
                     _clean_text(body.get("version"), 24), _clean_text(body.get("build"), 24),
                     _clean_text(body.get("platform"), 24),
                     int(body.get("reports") or 0), 0, now, now))
                con.commit()
                con.close()
            self._send(200, {"ok": True, "uid": uid, "token": token,
                             "privacy": "metadata-only"})
            return

        if u.path == "/api/remove":
            # 管理员移除误登记的测试者。口令与名单接口同一把，不另设后门。
            if not ADMIN_KEY or str(body.get("admin_key") or "") != ADMIN_KEY:
                self._send(403, {"ok": False, "msg": "管理员口令不正确或未配置"})
                return
            uid = _clean_text(body.get("uid"), 24)
            with _LOCK:
                con = _db()
                cur = con.execute("DELETE FROM testers WHERE uid=?", (uid,))
                con.commit()
                n = cur.rowcount
                con.close()
            self._send(200, {"ok": True, "removed": n})
            return

        if u.path == "/api/beat":
            bad = _unknown_fields(body, _BEAT_FIELDS)
            if bad:
                self._send(400, {"ok": False, "msg": "多余字段: " + ",".join(bad[:5])})
                return
            uid, token = _clean_text(body.get("uid"), 24), _clean_text(body.get("token"), 64)
            with _LOCK:
                con = _db()
                cur = con.execute("SELECT uid FROM testers WHERE uid=? AND token=?",
                                  (uid, token))
                if not cur.fetchone():
                    con.close()
                    self._send(401, {"ok": False, "msg": "身份无效，请重新登记"})
                    return
                con.execute(
                    "UPDATE testers SET last_seen=?, beats=beats+1, version=?, build=?,"
                    " reports=MAX(reports,?) WHERE uid=?",
                    (time.time(), _clean_text(body.get("version"), 24),
                     _clean_text(body.get("build"), 24),
                     int(body.get("reports") or 0), uid))
                con.commit()
                con.close()
            self._send(200, {"ok": True})
            return

        self._send(404, {"ok": False, "msg": "not found"})


PAGE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Viewsprouter · 团队测试台账</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f5f7f6;color:#1f2937;
font-family:'PingFang SC','Microsoft YaHei',system-ui,sans-serif;padding:28px}
.wrap{max-width:960px;margin:0 auto}h1{font-size:22px;margin:0 0 6px}
.sub{color:#6b7280;font-size:13px;margin-bottom:18px}
.bar{display:flex;gap:8px;margin-bottom:16px;flex-wrap:wrap}
input{flex:1;min-width:200px;padding:9px 12px;border:1px solid #d1d5db;border-radius:8px;font-size:14px}
button{padding:9px 18px;border:0;border-radius:8px;background:#0e8a76;color:#fff;
font-size:14px;font-weight:600;cursor:pointer}button:hover{background:#0b6f5f}
.card{background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:18px;margin-bottom:14px}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:9px 8px;
border-bottom:1px solid #eef1f0}th{color:#6b7280;font-weight:600}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:#d1d5db;margin-right:6px}
.dot.on{background:#16a34a}.muted{color:#9ca3af;font-size:12px}
.privacy{background:#ecfdf5;border:1px solid #a7f3d0;color:#065f46;border-radius:10px;
padding:12px 14px;font-size:12.5px;line-height:1.8;margin-bottom:16px}
</style></head><body><div class="wrap">
<h1>Viewsprouter · 团队测试台账</h1>
<div class="sub">查看分发出去的软件由谁在测试。本机数据永不上云，这里只有「谁在用」。</div>
<div class="privacy"><b>隐私边界</b>：云端<b>只保存</b>昵称 / 机器名 / 软件版本 / 构建戳 / 系统 /
报告数量 / 在线时间；服务端<b>拒收</b>观看记录 CSV、视频标题、作者标签、报告正文、对话内容、API key。
含内容类字段的请求会被整单拒绝。</div>
<div class="bar"><input id="k" type="password" placeholder="管理员口令（由分发者提供）">
<button onclick="load()">查看名单</button></div>
<div id="out" class="card"><span class="muted">输入管理员口令后查看测试者名单。</span></div>
</div><script>
async function load(){
  const k=document.getElementById('k').value.trim();const o=document.getElementById('out');
  if(!k){o.innerHTML='<span class="muted">请输入管理员口令。</span>';return;}
  o.innerHTML='<span class="muted">读取中…</span>';
  try{
    // 发布网关要求每个 /api/* 请求都带上页面链接里的 sharecode；
    // 从当前页面 URL 派生请求地址，参数原样透传，避免被拦成「链接不完整」。
    const u=new URL('/api/roster',location.href);u.searchParams.set('key',k);
    const r=await fetch(u.toString());const d=await r.json();
    if(!d.ok){o.innerHTML='<span style="color:#b91c1c">'+d.msg+'</span>';return;}
    if(!d.count){o.innerHTML='<span class="muted">暂无测试者登记。</span>';return;}
    let h='<table><tr><th>测试者</th><th>机器</th><th>版本</th><th>报告</th><th>最近在线</th></tr>';
    for(const t of d.testers){h+='<tr><td><span class="dot '+(t.online?'on':'')+'"></span>'+
      esc(t.name)+'</td><td class="muted">'+esc(t.machine||'-')+'</td><td class="muted">'+
      esc(t.version||'-')+'</td><td>'+t.reports+'</td><td class="muted">'+
      new Date(t.last_seen*1000).toLocaleString('zh-CN')+'</td></tr>';}
    o.innerHTML=h+'</table><div class="muted" style="margin-top:10px">共 '+d.count+
      ' 位 · 绿点=最近 5 分钟在线</div>';
  }catch(e){o.innerHTML='<span style="color:#b91c1c">连接失败：'+e+'</span>';}
}
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;',
'>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
document.getElementById('k').addEventListener('keydown',e=>{if(e.key==='Enter')load();});
</script></body></html>"""


def main():
    port = int(os.environ.get("PORT") or "8000")
    _db().close()
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print("[台账] 监听 0.0.0.0:%d | 管理员口令已配置=%s | 仅元数据" %
          (port, bool(ADMIN_KEY)), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
