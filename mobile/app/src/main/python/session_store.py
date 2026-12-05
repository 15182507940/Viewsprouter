"""跨会话记忆：把「上一轮做了什么、聊到哪」落到本机磁盘。

为什么需要
----------
原实现里 ``chat_contexts`` / ``LAST_RUN`` 都是模块级 dict，对话历史靠前端
每轮重传。进程一退出就全丢，只能叫「会话内多轮」。这里补上持久化：
重启 exe 后，用户接着问「上次那份报告」「那深夜时段怎么改」，后端还能
拿出上次检测的指标与最近 10 轮对话接上。

落盘位置跟其它可写数据一致（runtime_paths.default_workspace()）：
源码树是 minibuddy/workspace，冻结包是 %LOCALAPPDATA%\\Viewsprouter\\exe\\workspace。
**不写 exe 所在目录**（可能是只读 U 盘 / Program Files），**不存任何 API key**、
不存观看记录全文，只存指标摘要、心理画像文本、动作清单和对话文本。

安全与鲁棒：
- 原子写（.tmp + os.replace），写一半断电不会留下坏文件；
- 文件损坏 / 版本不对 / 字段类型异常一律回退成空记忆，绝不让启动崩；
- 上下文最多留 20 份报告、每份对话最多 10 轮，避免无限膨胀；
- 多线程共写有锁（SSE 长连接和对话接口可能同时触发）。
"""
import json
import os
import threading
import time

_LOCK = threading.Lock()
MAX_CONTEXTS = 20
MAX_TURNS = 10
_HISTORIES = {}          # report_id -> [{role, content}, ...]


def _path():
    import runtime_paths as P
    return os.path.join(P.default_workspace(), "session.json")


def _slim_context(ctx):
    """只留对话用得到的字段；dialog 全文太长，截断到最近 6 条。"""
    if not isinstance(ctx, dict):
        return {}
    out = {}
    for k in ("metrics", "psych", "resources", "plan", "check", "method", "identity", "asks"):
        v = ctx.get(k)
        if v is not None:
            out[k] = v
    dlg = ctx.get("dialog") or []
    if isinstance(dlg, list):
        out["dialog"] = [
            {"role": str(d.get("role") or ""), "content": str(d.get("content") or "")[:300]}
            for d in dlg[-6:] if isinstance(d, dict)
        ]
    return out


def _prune(d, limit):
    """dict 按插入顺序只留最近 limit 项。"""
    if not isinstance(d, dict):
        return {}
    keys = list(d.keys())
    return {k: d[k] for k in keys[-limit:]}


def load():
    """启动时调用，返回 {contexts, last_run, histories}。任何异常都回退空记忆。"""
    global _HISTORIES
    empty = {"contexts": {}, "last_run": {"task": "", "summary": ""}, "histories": {}}
    try:
        with open(_path(), encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or data.get("version") != 1:
            return empty
        contexts = _prune(data.get("contexts") or {}, MAX_CONTEXTS)
        contexts = {str(k): _slim_context(v) for k, v in contexts.items()}
        histories = _prune(data.get("histories") or {}, MAX_CONTEXTS)
        histories = {str(k): [x for x in (v if isinstance(v, list) else [])
                              if isinstance(x, dict) and x.get("content")][-MAX_TURNS * 2:]
                     for k, v in histories.items()}
        lr = data.get("last_run") or {}
        last_run = {"task": str(lr.get("task") or ""), "summary": str(lr.get("summary") or "")}
        with _LOCK:
            _HISTORIES = histories
        print(f"[会话] 恢复上次记忆：{len(contexts)} 份报告 / {len(histories)} 段对话")
        return {"contexts": contexts, "last_run": last_run, "histories": histories}
    except FileNotFoundError:
        return empty
    except Exception as e:
        print(f"[会话] 记忆文件不可用，按空记忆启动：{type(e).__name__}: {e}")
        return empty


def save(contexts=None, last_run=None):
    """把当前上下文与对话历史原子落盘。失败只记日志，不影响主流程。"""
    global _HISTORIES
    with _LOCK:
        try:
            data = {
                "version": 1,
                "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "contexts": {str(k): _slim_context(v)
                             for k, v in _prune(contexts or {}, MAX_CONTEXTS).items()},
                "last_run": {"task": str((last_run or {}).get("task") or ""),
                             "summary": str((last_run or {}).get("summary") or "")[:300]},
                "histories": {str(k): list(v)[-MAX_TURNS * 2:]
                              for k, v in _prune(_HISTORIES, MAX_CONTEXTS).items()},
            }
            path = _path()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, default=str)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        except Exception as e:
            print(f"[会话] 记忆落盘失败（不影响本次使用）：{type(e).__name__}: {e}")


def history_for(report_id):
    """取某份报告的持久化对话历史；前端没传 history 时用它兜底。"""
    with _LOCK:
        return [dict(x) for x in _HISTORIES.get(str(report_id or ""), [])]


def append_history(report_id, user_text, reply, contexts=None, last_run=None):
    """记一轮问答并立刻落盘。"""
    rid = str(report_id or "")
    user_text, reply = str(user_text or "").strip(), str(reply or "").strip()
    if not rid or not user_text:
        save(contexts, last_run)
        return
    with _LOCK:
        h = _HISTORIES.setdefault(rid, [])
        h.append({"role": "user", "content": user_text[:1000]})
        h.append({"role": "assistant", "content": reply[:2000]})
        del h[:-MAX_TURNS * 2]
    save(contexts, last_run)


# ---------------------------------------------------------------------------
# 对话模式会话（agent_session.json）
#
# 与上面的「按报告 id 存上下文」并行、互不干扰：这里存的是**一条会话**
# 的消息流与产物卡清单，供「一句话 → 拆步骤 → 调工具 → 出成果」的对话页用。
# 单独一个文件是为了不动 session.json 的 version 结构，老路径零风险。
# 同样：原子写、损坏回退空、不写 exe 目录、不存 key、不存观看记录全文。
# ---------------------------------------------------------------------------
_AGENT_LOCK = threading.Lock()
_AGENT_PATH_CACHE = None
MAX_AGENT_MESSAGES = 40
MAX_AGENT_ARTIFACTS = 12


def _agent_path():
    global _AGENT_PATH_CACHE
    if _AGENT_PATH_CACHE is None:
        import runtime_paths as P
        _AGENT_PATH_CACHE = os.path.join(P.default_workspace(), "agent_session.json")
    return _AGENT_PATH_CACHE


def _empty_agent():
    return {"version": 1, "session_id": "default", "messages": [],
            "artifacts": [], "last_rid": ""}


def load_agent(session_id="default"):
    """读一条会话；任何异常都回退成空会话，绝不让启动崩。"""
    empty = _empty_agent()
    empty["session_id"] = str(session_id or "default")
    try:
        with open(_agent_path(), encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or data.get("version") != 1:
            return empty
        if str(data.get("session_id") or "default") != str(session_id or "default"):
            return empty
        msgs = [m for m in (data.get("messages") or []) if isinstance(m, dict)
                and str(m.get("content") or "").strip()]
        arts = [a for a in (data.get("artifacts") or []) if isinstance(a, dict)]
        return {"version": 1, "session_id": str(session_id or "default"),
                "messages": msgs[-MAX_AGENT_MESSAGES:],
                "artifacts": arts[-MAX_AGENT_ARTIFACTS:],
                "last_rid": str(data.get("last_rid") or "")}
    except FileNotFoundError:
        return empty
    except Exception as e:
        print(f"[会话] 对话会话文件不可用，按空会话启动：{type(e).__name__}: {e}")
        return empty


def _save_agent(d):
    """原子写；失败只记日志，不影响主流程。"""
    with _AGENT_LOCK:
        try:
            path = _agent_path()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, default=str)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        except Exception as e:
            print(f"[会话] 对话会话落盘失败（不影响本次使用）：{type(e).__name__}: {e}")
    return d


def append_agent_message(role, content, session_id="default"):
    """追加一条会话消息（user / agent / card），返回更新后的会话。"""
    d = load_agent(session_id)
    text = str(content or "").strip()
    if not text:
        return d
    d["messages"].append({"role": str(role or "user")[:20],
                          "content": text[:1000],
                          "at": time.strftime("%H:%M")})
    del d["messages"][:-MAX_AGENT_MESSAGES]
    return _save_agent(d)


def add_agent_artifact(artifact, session_id="default"):
    """登记一份产物（报告卡），返回 (会话, 版本号)。"""
    d = load_agent(session_id)
    a = {k: v for k, v in dict(artifact or {}).items()
         if k in ("rid", "title", "subtitle", "url", "word_url", "poster_url", "sections")}
    a["version"] = len(d["artifacts"]) + 1
    a["at"] = time.strftime("%Y-%m-%d %H:%M")
    d["artifacts"].append(a)
    del d["artifacts"][:-MAX_AGENT_ARTIFACTS]
    d["last_rid"] = str(a.get("rid") or d["last_rid"])
    _save_agent(d)
    return d, a["version"]


def clear_agent(session_id="default"):
    """清空一条会话（用户点「新对话」时用）。"""
    d = _empty_agent()
    d["session_id"] = str(session_id or "default")
    return _save_agent(d)
