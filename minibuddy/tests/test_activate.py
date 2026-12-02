"""验证锁死弹窗「填 key 激活」流程：/api/activate-key 先验证再落盘。

覆盖：
  1. 格式预检：空 key / 占位符 / 形状不对 → 400，且不发起网络验证
  2. 远端验证失败（假 key 被 401 拒）→ 400，绝不写钥匙文件
  3. 验证通过（mock 掉远端 200）→ 写入钥匙文件 + 本进程解锁
  4. 安全性：任何响应都不回显 key 本体

跑法：py -3.14 tests/test_activate.py
安全设计：全程用 tempfile 临时目录模拟钥匙路径，永不接触本机真实钥匙文件；
mock 掉网络层，不真发外网请求，稳定可重复。
"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import os, sys, json, tempfile, shutil
from unittest import mock

sys.path.insert(0, _MB)

# 关键：在 import app 之前，把 APPDATA 指到临时目录，
# 这样 app.py 的 KEY_FILE 一出生就落在临时目录里，真实钥匙文件全程不可见。
_TMPDIR = tempfile.mkdtemp(prefix="vs-activate-test-")
os.environ["APPDATA"] = _TMPDIR

import app as A

# 全量测试入口会临时创建 .devmode 让其它用例离线跑；激活流程本身要验证
# 「真实验证 → 才落盘」这条路径，所以这里显式把本模块的 MOCK 开关关掉。
# 末尾第 6 节再单独 patch 成 True，验证 MOCK 提示分支。
A.MOCK_MODE = False

KEY_PATH = A.KEY_FILE
assert _TMPDIR in KEY_PATH, f"隔离失败：KEY_FILE={KEY_PATH}"

PASS, FAIL = 0, 0


def check(name, cond, extra=""):
    global PASS, FAIL
    tag = "PASS" if cond else "FAIL"
    print(f"[{tag}] {name}" + (f"  —— {extra}" if extra else ""))
    if cond:
        PASS += 1
    else:
        FAIL += 1


def _cleanup():
    try:
        shutil.rmtree(_TMPDIR, ignore_errors=True)
    except Exception:
        pass


import atexit
atexit.register(_cleanup)

c = A.app.test_client()
FAKE = "sk-" + "a" * 30          # 形状合法的假 key（远端会 401）
GOOD = "sk-" + "b" * 30          # mock 验证时用的「好 key」


def key_file_absent():
    return not os.path.isfile(KEY_PATH)


def key_file_contains(k):
    try:
        with open(KEY_PATH, encoding="utf-8") as f:
            return k in f.read()
    except OSError:
        return False


# ---------- 0. 隔离自检 ----------
check("测试隔离：KEY_FILE 在临时目录", _TMPDIR in KEY_PATH)
check("初始状态：无钥匙文件", key_file_absent())

# ---------- 1. 格式预检（不应发起网络请求） ----------
with mock.patch.object(A.requests, "get") as mget:
    r = c.post("/api/activate-key", json={"key": ""})
    d = r.get_json()
    check("空 key → 400", r.status_code == 400 and not d.get("ok"))
    check("空 key 不发起网络验证", mget.call_count == 0)
    check("空 key 不落盘", key_file_absent())

    r = c.post("/api/activate-key", json={"key": "sk-在此填入你的key"})
    check("占位符 key → 400", r.status_code == 400 and not r.get_json().get("ok"))
    check("占位符不发起网络验证", mget.call_count == 0)

    r = c.post("/api/activate-key", json={"key": "hello-world-not-a-key"})
    check("形状不对 → 400", r.status_code == 400 and not r.get_json().get("ok"))
    check("形状不对不发起网络验证", mget.call_count == 0)

# ---------- 2. 远端验证失败：假 key，绝不落盘 ----------
# 2a. mock requests.get 返回 401（不真发外网请求，稳定可重复）
class _Resp401:
    status_code = 401
    def json(self): return {"error": {"message": "Authentication Fails"}}

with mock.patch.dict(os.environ, {"DEEPSEEK_BASE_URL": "https://api.deepseek.com"}):
    with mock.patch.object(A.requests, "get", return_value=_Resp401()) as mget:
        r = c.post("/api/activate-key", json={"key": FAKE})
        d = r.get_json()
        check("无效 key → 400", r.status_code == 400 and not d.get("ok"))
        check("失败信息含 401 提示", "401" in d.get("message", ""))
        check("失败响应不回显 key", FAKE not in json.dumps(d))
        check("失败绝不写钥匙文件", key_file_absent())
        check("失败路径确实调用了远端验证", mget.call_count == 1)

    # 2b. 网络异常也要稳（不能 500 崩掉）
    with mock.patch.object(A.requests, "get", side_effect=A.requests.exceptions.Timeout("t")):
        r = c.post("/api/activate-key", json={"key": FAKE})
        check("验证超时 → 400 且提示可读", r.status_code == 400 and "超时" in r.get_json().get("message", ""))

# ---------- 3. 验证通过：写入 + 解锁 ----------
# 增强验证现在是两步：GET /models + POST /chat/completions（验证模型真能对话），
# 两个都要 mock，否则 POST 会拿假 key 真发外网导致误判失败。
class _Resp200:
    status_code = 200
    def json(self): return {"data": [{"id": "deepseek-chat"}]}

class _Chat200:
    status_code = 200
    def json(self): return {"choices": [{"message": {"content": "hi", "tool_calls": None}}]}

with mock.patch.object(A.requests, "get", return_value=_Resp200()), \
     mock.patch.object(A.requests, "post", return_value=_Chat200()) as mpost:
    r = c.post("/api/activate-key", json={"key": GOOD})
    d = r.get_json()
    check("有效 key → 200 ok", r.status_code == 200 and d.get("ok") and d.get("verified"))
    check("解锁成功 ai_ready=true", d.get("ai_ready") is True)
    check("成功响应不回显 key", GOOD not in json.dumps(d))
    check("激活时确实探测了模型（POST /chat/completions）", mpost.call_count == 1)
    check("钥匙文件已写入", key_file_contains(GOOD))
    check("文件里 key 带引号包裹", 'DEEPSEEK_API_KEY="' in open(KEY_PATH, encoding="utf-8").read())
    check("进程环境已注入，当场解锁", A.ai_ready() is True)

# ---------- 3b. 模型无权限（学校网关 403）→ 激活阶段就拒绝，不落盘 ----------
class _Chat403:
    status_code = 403
    def json(self): return {"error": {"message": "key not allowed to access model"}}

with mock.patch.object(A.requests, "get", return_value=_Resp200()), \
     mock.patch.object(A.requests, "post", return_value=_Chat403()):
    before = open(KEY_PATH, encoding="utf-8").read() if os.path.isfile(KEY_PATH) else None
    r = c.post("/api/activate-key", json={"key": GOOD, "model": "DeepSeek V4 Flash"})
    d = r.get_json()
    check("模型无权访问 → 激活被拒 400", r.status_code == 400 and not d.get("ok"))
    check("失败信息提示换模型", "模型" in d.get("message", "") and "403" in d.get("message", ""))
    check("模型验证失败不改钥匙文件",
          (open(KEY_PATH, encoding="utf-8").read() if os.path.isfile(KEY_PATH) else None) == before)

# ---------- 4. 激活后锁死门全开（抽一个被锁的接口验证） ----------
r = c.post("/api/task", json={"identity": "测试", "sample": "cocoon"})
check("激活后 /api/task 不再 403", r.status_code != 403)

# ---------- 5. 重复激活：第二把 key 覆盖第一把 ----------
with mock.patch.object(A.requests, "get", return_value=_Resp200()), \
     mock.patch.object(A.requests, "post", return_value=_Chat200()):
    r = c.post("/api/activate-key", json={"key": "sk-" + "c" * 30})
    check("重复激活覆盖旧 key", r.status_code == 200 and key_file_contains("sk-" + "c" * 30))

# ---------- 6. MOCK 模式直接说明、不动钥匙 ----------
with mock.patch.object(A, "MOCK_MODE", True):
    r = c.post("/api/activate-key", json={"key": GOOD})
    d = r.get_json()
    check("MOCK 模式返回无需激活", r.status_code == 200 and d.get("ok") and "无需激活" in d.get("message", ""))

print()
print(f"=== 激活流程测试：{PASS} PASS / {FAIL} FAIL ===")
_cleanup()
sys.exit(1 if FAIL else 0)
