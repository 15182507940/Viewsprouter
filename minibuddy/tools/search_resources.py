"""search_resources：按破壁方向检索 UP 主/关键词/时长建议。覆盖「算数据」类。"""
from .base import Tool


class SearchResources(Tool):
    name = "search_resources"
    description = "根据指标短板方向，推荐具体的 UP 主/关键词/时长方案和本周动作清单"
    parameters = {
        "metrics": {"type": "object", "description": "六维指标"},
        "identity": {"type": "string", "description": "用户身份描述"},
    }

    def run(self, metrics=None, identity="", **_):
        metrics = metrics or {}
        is_cocoon = metrics.get("entropy", 0) < 0.6 or metrics.get("repeat_rate", 0) > 0.5
        resources, plan = self._recommend(metrics, is_cocoon)
        return {
            "ok": True,
            "summary": f"检索到 {len(resources)} 条破壁资源 + {len(plan)} 条动作",
            "data": {"resources": resources, "plan": plan},
            "artifacts": [],
        }

    def _recommend(self, m, is_cocoon):
        if is_cocoon:
            resources = [
                {"who": "UP: 硬核科技观察", "what": "每周 3 期 · 科技行业拆解", "why": "替代 Top3 重复作者中的 1 位"},
                {"who": "关键词: 认知科学公开课", "what": "每次 ≥25 分钟", "why": "把深夜刷视频的时间置换成低刺激学习"},
                {"who": "纪录片频道: 地球脉动", "what": "每周 2 期", "why": "开拓娱乐之外的题材带宽"},
            ]
            plan = [
                "将 22:00–02:00 的观看窗口压缩 50%，每晚 22:30 设「收工提醒」，替换为 30 分钟纸质阅读。",
                "每周固定 3 个「破壁日」，从娱乐类目转向科技课/纪录片，每次 ≥25 分钟。",
                "把收藏夹的 20% 改造为「本周必看」清单：看完才允许新增收藏，每周日晚清理一次。",
                "关注 3–5 位跨领域 UP 主（科技/历史经济向），替代重复作者中的 2 位。",
            ]
        else:
            resources = [
                {"who": "UP: 沙盘上的战争", "what": "每周 1 期 · 历史博弈", "why": "开拓一个 0 接触的新领域"},
                {"who": "关键词: 哲学入门 15 讲", "what": "每次 15 分钟起步", "why": "低门槛采样陌生题材"},
                {"who": "播客: 半拿铁", "what": "通勤时听", "why": "把碎片时间升级为信息带宽"},
            ]
            plan = [
                "保持现有节奏，将每周 1 个晚上改造为「主题学习夜」，集中消化一个方向。",
                "主动采样 1–2 个陌生领域（如哲学、天文），每次 15 分钟起步，不设 KPI。",
                "把最感兴趣的三位创作者加入「深挖名单」，每周精读 1 期长内容。",
            ]
        return resources, plan