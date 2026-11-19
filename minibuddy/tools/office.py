"""办公工具：AI 对话中可调用来创建文档、导出报告等实际产出。"""
import os
import json
import datetime
from .base import Tool
from .make_visuals import norm_plan

try:
    from sandbox import check as _sandbox_check
except ImportError:                    # 以 minibuddy.tools 包形式导入时
    from ..sandbox import check as _sandbox_check


class WriteDocument(Tool):
    name = "write_document"
    display_name = "写文档"
    category = "生成"
    needs = ("workspace",)
    description = ("创建文本文档并保存，支持 md/txt/csv/json/html，以及代码文件（py/js/sh/css 等）。"
                   "返回文件名和下载链接。")
    parameters = {
        "filename": {"type": "string", "description": "文件名（含扩展名，如 report.md）"},
        "content": {"type": "string", "description": "文件内容"},
    }

    def __init__(self, workspace=None):
        self.workspace = workspace or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "workspace")

    def confirm_message(self, args):
        """同名文件已存在 → 覆盖前必须让用户确认。"""
        filename = (args or {}).get("filename") or ""
        path, err = _sandbox_check(self.workspace, filename)
        if err or not path:
            return None      # 越界路径由 run() 直接拒绝，不必先问用户「要不要覆盖」
        if os.path.exists(path) and os.path.getsize(path) > 0:
            return f"workspace 里已经有「{os.path.basename(path)}」了，继续会覆盖原文件，是否覆盖？"
        return None

    def run(self, filename="", content="", **_):
        if not filename:
            ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            filename = f"document-{ts}.md"
        # 目录沙箱：只允许写到 workspace 内。越界不静默改名，直接拒绝，
        # 让模型看到原因后自己换成合法文件名（这才是「失败重试」该演示的场景）。
        path, err = _sandbox_check(self.workspace, filename)
        if err:
            return {
                "ok": False,
                "summary": f"写入被沙箱拦下：{err}",
                "data": {"error": "sandbox"},
                "artifacts": [],
            }
        filename = os.path.basename(path)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content or "")
        return {
            "ok": True,
            "summary": f"已创建文档 {filename}（{len(content or '')} 字符）",
            "data": {"filename": filename, "size": len(content or ""), "url": f"/api/artifact/{filename}"},
            "artifacts": [filename],
        }


class CreateSummary(Tool):
    name = "create_summary"
    display_name = "检测摘要"
    category = "生成"
    needs = ("workspace",)
    description = "基于检测报告数据生成结构化摘要文档（Markdown），包含五维指标、心理画像、破壁方案。"
    parameters = {
        "format": {"type": "string", "description": "输出格式：md 或 txt，默认 md"},
    }

    def __init__(self, workspace=None):
        self.workspace = workspace or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "workspace")

    @staticmethod
    def _filename_for(ext):
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        return f"检测摘要-{ts.replace(':', '').replace(' ', '-').replace('-', '')[:8]}.{ext}"

    def confirm_message(self, args):
        """当天的摘要文件已存在 → 覆盖前确认。"""
        ext = "txt" if (args or {}).get("format") == "txt" else "md"
        filename = self._filename_for(ext)
        path = os.path.join(self.workspace, filename)
        if os.path.exists(path) and os.path.getsize(path) > 0:
            return f"今天已经导出过「{filename}」，继续会覆盖它，是否覆盖？"
        return None

    def run(self, format="md", metrics=None, psych="", resources=None, plan=None, identity="", **_):
        metrics = metrics or {}
        resources = resources or []
        plan = plan or []
        # 没有指标就别生成一份全 0 的摘要：宁可明确失败，也不交付假数据
        if not metrics.get("total"):
            return {"ok": False, "summary": "还没有可导出的检测结果，请先完成一次检测（或用 query_records 先查数据）。",
                    "data": {}, "artifacts": []}
        ext = "txt" if format == "txt" else "md"
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

        lines = [
            f"# 信息茧房检测摘要 — {ts}",
            f"\n**用户身份**：{identity}\n",
            "\n## 五维指标\n",
            f"| 指标 | 数值 |",
            f"|------|------|",
            f"| 信息熵 | {metrics.get('entropy', 0):.2f} |",
            f"| 内容多样性 | {metrics.get('diversity', 0):.2f} |",
            f"| 重复率 | {metrics.get('repeat_rate', 0):.2f} |",
            f"| 深夜占比 | {metrics.get('night_ratio', 0):.2f} |",
            f"| 收藏率 | {metrics.get('save_rate', 0):.2f} |",
            f"| 总记录数 | {metrics.get('total', 0)} |",
            "\n## 心理画像\n",
            psych or "（暂无）",
            "\n## 破壁方案\n",
        ]
        for i, p in enumerate(norm_plan(plan), 1):
            lines.append(f"{i}. {p['action']}" + (f"（{p['why']}）" if p["why"] else ""))
        lines.append("\n## 推荐资源\n")
        for r in resources:
            lines.append(f"- **{r.get('who', '')}**：{r.get('what', '')}（{r.get('where', '')}）")

        content = "\n".join(lines)
        filename = self._filename_for(ext)
        path = os.path.join(self.workspace, filename)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return {
            "ok": True,
            "summary": f"已生成检测摘要 {filename}",
            "data": {"filename": filename, "size": len(content), "url": f"/api/artifact/{filename}"},
            "artifacts": [filename],
        }


OFFICE_TOOLS = [WriteDocument, CreateSummary]