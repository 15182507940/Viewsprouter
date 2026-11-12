"""任务拆解：调模型生成步骤概览（仅展示用，不写死执行顺序）。

红线要求：实际执行顺序由主循环每步基于真实结果决策，此处仅给用户一个预期。
"""


def plan(llm, task, identity):
    """返回步骤概览列表（字符串），供前端展示。失败时返回默认概览。"""
    if getattr(llm, "mock", False):
        return ["读取记录", "计算五维指标", "心理画像推断", "破壁资源检索", "生成雷达图", "组装报告"]
    try:
        msg = [
            {"role": "system", "content": (
                "你是通用任务规划助手。根据用户任务给出 3-6 步执行概览，每步一行，只写步骤名。"
                "需要产出文件的任务（数据分析/报告/图表/文档）按数据处理到成品交付的顺序规划；"
                "纯问答类任务直接给「理解需求 → 直接答复用户」即可。不要假设任务一定是某一类。"
            )},
            {"role": "user", "content": f"身份：{identity}\n任务：{task}"},
        ]
        resp = llm.chat(msg)
        steps = [s.strip().lstrip("0123456789.-) ") for s in resp["content"].split("\n") if s.strip()]
        return steps or ["理解需求", "调用工具执行", "交付结果"]
    except Exception:
        return ["读取记录", "计算指标", "心理画像", "破壁检索", "生成报告"]