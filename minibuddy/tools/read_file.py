"""read_file：读工作区里的文本文件（模型自己刚写的、用户上传落盘的）。

对话里附件内容会被截断（前 4000 字），长文件就只能靠这个工具分段读。
只认文本类扩展名，二进制直接拒绝并说明原因——不要给模型一段乱码。
"""
import os

from .base import Tool

try:
    from sandbox import resolve as _sandbox_resolve, SandboxError as _SandboxError
except ImportError:
    from ..sandbox import resolve as _sandbox_resolve, SandboxError as _SandboxError

TEXT_EXT = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".log",
            ".html", ".htm", ".xml", ".yml", ".yaml", ".py", ".js", ".css"}

MAX_CHARS = 20000   # 单次返回上限，防止把上下文灌爆
MAX_BYTES = 2 * 1024 * 1024

# 绝对路径读取的黑名单：密钥、系统目录一律不读，避免模型把敏感内容回显到对话里
_BAD_NAMES = ("id_rsa", "id_dsa", ".netrc", ".npmrc", "credentials", "secrets", "shadow")
_BAD_SUFFIX = (".pem", ".key", ".pfx", ".p12", ".keystore")
_BAD_PARTS = ("\\appdata\\", "/appdata/", "\\windows\\", "/windows/",
              "\\program files", "/program files", "/.ssh/", "\\.ssh\\", "/.git/", "\\.git\\")


def _abs_reject(path):
    """绝对路径能不能读：返回拒绝原因，空串表示可以。"""
    low = path.lower()
    base = os.path.basename(low)
    if base.startswith(".env") or base in _BAD_NAMES or low.endswith(_BAD_SUFFIX):
        return "看起来是密钥/环境配置文件"
    if any(p in low for p in _BAD_PARTS):
        return "位于系统或配置目录"
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return "文件超过 2MB"
    except OSError as e:
        return f"无法读取（{e}）"
    return ""


class ReadFile(Tool):
    name = "read_file"
    display_name = "读文件"
    category = "数据"
    needs = ("workspace",)
    description = (
        "读取工作区里的文本文件（txt/md/csv/tsv/json/log/html/py 等），可指定起止行做分段读。"
        "用于查看用户上传的长文件、或复核自己刚生成的文件内容。"
        "不是文本类的文件会被拒绝。"
    )
    parameters = {
        "filename": {"type": "string",
                     "description": "工作区内的文件名（如 笔记.md），或用户明确给出的本地绝对路径"},
        "start_line": {"type": "integer", "description": "从第几行开始（从 1 计，默认 1）"},
        "max_lines": {"type": "integer", "description": "最多读多少行，默认 200，最多 2000"},
    }

    def __init__(self, workspace=None):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.workspace = workspace or os.path.join(here, "workspace")

    def _resolve(self, name):
        """(路径, 错误)。先按工作区相对名解析，再退到绝对路径（带敏感文件黑名单）。"""
        try:
            path = _sandbox_resolve(self.workspace, name)
        except _SandboxError as e:
            raw = name.strip().strip('"').strip("'")
            looks_abs = raw.startswith("/") or (len(raw) > 1 and raw[1] == ":")
            if not looks_abs:
                return None, f"只能读工作区内的文件：{e}"
            path = os.path.abspath(raw)
            if not os.path.exists(path):
                return None, f"文件不存在：{raw}"
            why = _abs_reject(path)
            if why:
                return None, f"这个文件不能读（{why}）：{os.path.basename(path)}"
            return path, ""
        if not os.path.exists(path):
            return None, f"文件不存在：{name.strip()}"
        return path, ""

    def run(self, filename="", start_line=1, max_lines=200, **_):
        name = (filename or "").strip()
        if not name:
            return {"ok": False, "summary": "没给文件名。", "data": {}, "artifacts": []}
        path, err = self._resolve(name)
        if err:
            if "不存在" not in err:
                return {"ok": False, "summary": err, "data": {}, "artifacts": []}
            # 不存在时给一份清单，模型下次就能给出正确文件名（比反复猜更快）
            try:
                files = [f for f in sorted(os.listdir(self.workspace))
                         if f.lower().endswith(tuple(TEXT_EXT))][:20]
            except OSError:
                files = []
            return {"ok": False,
                    "summary": f"{err}。工作区里可读的文件有：{'、'.join(files) if files else '（空）'}",
                    "data": {"available": files}, "artifacts": []}
        ext = os.path.splitext(path)[1].lower()
        if ext not in TEXT_EXT:
            return {"ok": False,
                    "summary": f"「{name}」不是文本类文件（{ext or '无扩展名'}），读不了。",
                    "data": {}, "artifacts": []}
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                lines = f.read().split("\n")
        except Exception as e:
            return {"ok": False, "summary": f"读取失败：{e}", "data": {}, "artifacts": []}

        try:
            start = max(1, int(start_line or 1))
        except (TypeError, ValueError):
            start = 1
        try:
            n = max(1, min(2000, int(max_lines or 200)))
        except (TypeError, ValueError):
            n = 200
        chunk = lines[start - 1:start - 1 + n]
        text = "\n".join(chunk)
        truncated = len(text) > MAX_CHARS
        if truncated:
            text = text[:MAX_CHARS]
        end = start + len(chunk) - 1
        more = "" if end >= len(lines) else f"，还有 {len(lines) - end} 行（可加 start_line={end + 1} 继续读）"
        return {
            "ok": True,
            "summary": f"读取 {name} 第 {start}–{end} 行 / 共 {len(lines)} 行{more}"
                       + ("（单次已截断到 2 万字）" if truncated else ""),
            "data": {"filename": os.path.basename(path), "start_line": start, "end_line": end,
                     "total_lines": len(lines), "content": text, "truncated": truncated},
            "artifacts": [],
        }
