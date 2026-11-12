"""任务拆解：调模型生成步骤概览（仅展示用，不写死执行顺序）。

红线要求：实际执行顺序由主循环每步基于真实结果决策，此处仅给用户一个预期。
"""


def plan(llm, task, identity):
    """返回步骤概览列表（字符串），供前端展示。失败时返回默认概览。"""
    if getattr(llm, "mock", False):
        return ["读取记录", "计算六维指标", "心理画像推断", "破壁资源检索", "生成雷达图", "组装报告"]
    try:
        msg = [
            {"role": "system", "content": "你是信息茧房检测分析师。把用户任务拆成 4-6 个可执行步骤，每步一行，只返回步骤名。"},
            {"role": "user", "content": f"身份：{identity}\n任务：{task}"},
        ]
        resp = llm.chat(msg)
        steps = [s.strip().lstrip("0123456789.-) ") for s in resp["content"].split("\n") if s.strip()]
        return steps or ["读取记录", "计算指标", "心理画像", "破壁检索", "生成报告"]
    except Exception:
        return ["读取记录", "计算指标", "心理画像", "破壁检索", "生成报告"]