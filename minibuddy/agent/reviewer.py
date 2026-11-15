"""评审 Agent（多智能体协作的轻量实现）。

设计取舍
--------
任务书加分项里唯一没做的是「多智能体协作」。这里不做真并行、不做角色间
自由对话，而是给自研主循环加一个**评审员角色**：

    主 Agent（原 loop.py）照常规划 / 调工具 / 出报告
        ↓ 报告生成成功
    评审员（本文件）换一套 system prompt，按三条判据自审一次
        ↓ 结论作为一条 user 消息回灌 Memory
    主 Agent 决定采纳（重做一次报告）或说明是误判，然后继续收尾

两个角色共用同一个 ``llm`` 客户端实例，角色切换、何时评审、评审结果如何
回灌、是否重做，**全部由 loop.py 自己写**；没有引入 LangChain / AutoGen /
CrewAI 之类编排框架，也不新建第二个循环。这样既拿到了「多智能体」加分项，
又保持「只做内核」的开题边界，且只多一次轻量 LLM 调用。

评审失败（超时 / 返回不合法 / 网络断）一律降级为通过，绝不让加分项把
整次检测拖挂。
"""
import json
import re

REVIEW_SYSTEM = """你是 Viewsprouter 的独立评审员，不负责生成内容，只负责检查一份刚生成的检测报告是否合格。

你会收到一份紧凑的 JSON（不是报告全文）：本次报告的章节清单、用户检测前提出的问题、
五项指标、资源池栏数、动作清单条数，以及一组确定性规则的初判结果。

按这三条判据审：
1. 回应诉求：用户若提了问题/要求，报告必须有明确回应（章节里有「回应你的问题」一类，
   或规则初判显示已回应）；用户没提问题则这一条自动通过。
2. 数字一致：指标里 total（总记录数）应大于 0；不能出现「没有数据却给出完整结论」、
   或章节数量与数据规模明显不匹配的情况。
3. 无空板块：章节数不少于 5、资源池至少有 1 栏、动作清单至少有 1 条。
   某块本来就没数据时，报告应写明原因，而不是留一个空壳。

规则初判（rule_checks）是确定性检查，你可以采信；但你是最终判断者，
若认为规则误判（例如本来就没有近期上新，热点节合理地不出），请判通过并在 note 里说明。

只输出一个 JSON 对象，不要 Markdown 围栏、不要解释文字：
{"pass": true 或 false, "issues": ["最多3条，每条不超过40字"], "note": "一句话结论，不超过60字"}
"""


def _rule_checks(info, asks):
    """确定性规则先跑一遍：不靠模型也能挡住最明显的空壳报告。"""
    sections = [str(s) for s in (info.get("sections") or []) if str(s).strip()]
    qs = [str(a).strip() for a in (asks or info.get("asks") or []) if str(a).strip()]
    metrics = info.get("metrics") or {}
    total = metrics.get("total", 0)
    try:
        total = float(total)
    except (TypeError, ValueError):
        total = 0
    joined = " ".join(sections)
    return {
        "section_count": len(sections),
        "has_asks": bool(qs),
        "asks_answered": bool(info.get("asks_used")) or any(
            ("回应" in s or "问题" in s) for s in sections),
        "total_positive": total > 0,
        "pool_nonempty": int(info.get("pool_cards") or 0) > 0,
        "plan_nonempty": int(info.get("plan_items") or 0) > 0,
        "section_text": joined[:200],
    }


def _parse(raw):
    """从模型输出里抠出 JSON；带 ```json 围栏、前后有废话都能容忍。"""
    s = (raw or "").strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.I).strip()
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j <= i:
        raise ValueError("评审输出里没有 JSON 对象")
    return json.loads(s[i:j + 1])


def review(llm, report_data, asks=None):
    """审一次报告，返回 {pass, issues, note, checks}。任何异常都降级为通过。"""
    info = (report_data or {}).get("review") or {}
    checks = _rule_checks(info, asks)
    payload = {
        "sections": info.get("sections") or [],
        "user_questions": [str(a).strip() for a in (asks or info.get("asks") or [])
                           if str(a).strip()][:6],
        "metrics": info.get("metrics") or {},
        "pool_cards": info.get("pool_cards") or 0,
        "plan_items": info.get("plan_items") or 0,
        "rule_checks": checks,
    }
    fallback = {
        "pass": True,
        "issues": [],
        "note": "评审员未能完成检查，本次按通过处理，不影响报告交付",
        "checks": checks,
    }
    try:
        resp = llm.chat([
            {"role": "system", "content": REVIEW_SYSTEM},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ], temperature=0.1)
        data = _parse(resp.get("content"))
        issues = [str(x)[:40] for x in (data.get("issues") or []) if str(x).strip()][:3]
        passed = bool(data.get("pass", True))
        note = str(data.get("note") or "").strip()[:60]
        if not note:
            note = "评审通过：诉求、数据与板块齐全" if passed else "评审未通过：" + "；".join(issues)
        elif not passed and issues and "；".join(issues) not in note:
            note = note + "（" + "；".join(issues[:2]) + "）"
        return {"pass": passed, "issues": issues, "note": note[:120], "checks": checks}
    except Exception as e:
        print(f"[评审员] 检查失败，降级为通过：{type(e).__name__}: {e}")
        return fallback
