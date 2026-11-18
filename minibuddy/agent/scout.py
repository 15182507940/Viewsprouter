"""资源侦察 Agent（多智能体协作的第二个独立角色）。

设计取舍（与 reviewer.py 对称）
--------------------------------
评审员是**事后检查**：报告出来后换一套 prompt 审一次。
侦察员是**事前决策**：在联网找破茧资源之前，换一套 prompt 想清楚
「这个用户到底该往哪几个方向破」，产出结构化的方向清单。

两个角色都共用主循环的同一个 ``llm`` 客户端，何时切换、结果如何回灌、
是否重做，全部由 loop.py 自己写；不引入任何 Agent 编排框架（任务书红线），
也不新建第二个循环。

侦察员的输出有两条去路：
1. 回灌 Memory —— 让主 Agent（模型）看得见侦察结论，调 search_resources 时
   参照它选方向；
2. 由主循环写进 executor 的 _live_scout —— 执行 search_resources 时自动把
   方向拼进 identity，模型不用手抄（和 dialog/asks 的兜底同一套机制）。

任何失败（超时 / 返回不合法 / 网络断）一律降级：返回空方向，
绝不让这个加分项把整次检测拖挂。
"""
import json
import re

SCOUT_SYSTEM = """你是 Viewsprouter 的独立「资源侦察员」，不写报告，只做一件事：
在读完了用户的观看数据之后、联网找破茧资源之前，判断这个用户**最该往哪 3 个方向破茧**。

你会收到：用户的五维指标、用户自述、以及用户在检测前明确提出的问题/要求。

挑方向的规矩：
1. 方向要具体、可搜到真内容。写「古建筑与斗拱」「疫苗与免疫」「跨海大桥工程」，
   不要写「拓宽视野」「了解世界」这种没有具体内容可找的空话。
2. 至少两个方向要**明显偏离**用户当前的内容盘——破茧的价值就在「没碰过的入口」，
   别把已经看了很多的东西换个说法再推一遍。
3. 有一个方向要贴着用户自述或他提的问题（如果他有明确诉求）。
4. 方向之间彼此拉开，不要三个都是同一大类。

只输出一个 JSON 对象，不要 Markdown 围栏、不要解释文字：
{"directions": ["方向一", "方向二", "方向三"], "why": "一句话说明为什么挑这三个", "avoid": "一句话说明刻意避开了什么"}
directions 固定 3 条，每条不超过 12 个字。"""


def _parse(raw):
    """从模型输出里抠 JSON；带围栏、前后有废话都能容忍。"""
    s = (raw or "").strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.I).strip()
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j <= i:
        raise ValueError("侦察输出里没有 JSON 对象")
    return json.loads(s[i:j + 1])


def scout(llm, identity, metrics=None, asks=None):
    """侦察一次，返回结构化的方向清单。任何异常都降级为「没侦察到」。"""
    m = metrics or {}
    dims = {k: m.get(k) for k in ("entropy", "diversity", "repeat_rate",
                                  "night_ratio", "save_rate", "streak_best", "total")
            if k in m}
    qs = [str(a).strip() for a in (asks or []) if str(a).strip()][:6]
    payload = {
        "metrics": dims,
        "identity": str(identity or "")[:600],
        "user_questions": qs,
    }
    fallback = {
        "directions": [],
        "why": "侦察员未能完成方向判断，本次按原流程找资源，不影响检测",
        "avoid": "",
        "ok": False,
    }
    try:
        resp = llm.chat([
            {"role": "system", "content": SCOUT_SYSTEM},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ], temperature=0.4)
        data = _parse(resp.get("content"))
        dirs = []
        for d in (data.get("directions") or []):
            s = str(d).strip()[:12]
            if s and s not in dirs:
                dirs.append(s)
            if len(dirs) >= 3:
                break
        return {
            "directions": dirs,
            "why": str(data.get("why") or "").strip()[:80],
            "avoid": str(data.get("avoid") or "").strip()[:80],
            "ok": bool(dirs),
        }
    except Exception as e:
        print(f"[侦察员] 方向判断失败，降级跳过：{type(e).__name__}: {e}")
        return fallback
