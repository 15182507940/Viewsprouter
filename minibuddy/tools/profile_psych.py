"""profile_psych：结合指标与用户自述推断心理画像（产品灵魂）。覆盖「算数据」类。

有 LLM 时调模型推理；无 LLM 或 MOCK 时基于指标规则生成。
"""
from .base import Tool


class ProfilePsych(Tool):
    name = "profile_psych"
    description = "结合六维指标与用户身份自述，推断消费行为背后的心理模式（产品灵魂）"
    parameters = {
        "metrics": {"type": "object", "description": "六维指标"},
        "identity": {"type": "string", "description": "用户身份描述"},
    }

    def __init__(self, llm=None):
        self.llm = llm

    def run(self, metrics=None, identity="", **_):
        metrics = metrics or {}
        psych = self._infer(metrics, identity)
        return {"ok": True, "summary": "心理画像推断完成", "data": {"psych": psych}, "artifacts": []}

    def _infer(self, m, identity):
        is_cocoon = m.get("entropy", 0) < 0.6 or m.get("repeat_rate", 0) > 0.5
        if self.llm and not getattr(self.llm, "mock", False):
            try:
                msg = [
                    {"role": "system", "content": "你是信息消费心理分析师。基于六维指标，用 2-3 句话解读用户观看行为背后的心理模式。要像人话，不要列要点。"},
                    {"role": "user", "content": f"身份：{identity}\n指标：{m}\n{'当前是茧房型（熵低、重复高）' if is_cocoon else '当前较均衡'}"},
                ]
                resp = self.llm.chat(msg)
                return resp["content"]
            except Exception:
                pass
        return self._rule_based(m, is_cocoon)

    def _rule_based(self, m, is_cocoon):
        if is_cocoon:
            night = m.get("night_ratio", 0)
            gap = m.get("save_watch_gap", 0)
            return (
                f"你的信息摄入正在进入「舒适区坍缩」状态。品类集中度高（信息熵 {m.get('entropy',0):.2f}），"
                f"深夜占比 {night*100:.0f}%。"
                + (f"收藏率远超完播率（差值 {gap*100:.0f}%），收藏带来的「我在进步」即时奖励"
                   "替代了真实学习的迟到回报，形成「收藏越多→焦虑越重→收藏更多」的闭环。" if gap > 0.2 else "")
                + "你不是懒，是算法和大脑的奖励机制合谋了。"
            )
        return (
            f"你的信息结构整体健康：品类分布均衡（信息熵 {m.get('entropy',0):.2f}），"
            f"注意力质量良好（看完率 {m.get('finish_rate',0)*100:.0f}%），"
            "深夜占比低，说明观看行为更多是主动选择而非被动吞噬。"
            "几乎没有「收藏焦虑」——收藏与看完的比例基本一致，学习转化是真实的。"
            "改进空间是适度引入 1-2 个陌生领域，让舒适区之外长出新的链接。"
        )