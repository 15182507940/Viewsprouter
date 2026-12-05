"""export_docx：把 Markdown 文本导出成真正的 Word 文档（.docx），零第三方依赖。

为什么手写 OOXML 而不装 python-docx：
    分发目标是「拷过去双击就能跑」，多一个 pip 依赖就多一类「别人机器上装不上」的故障。
    一个 .docx 本质就是个 zip：`[Content_Types].xml` + `_rels/.rels` + `word/document.xml`。
    这里只用到这三种文件，Word / WPS / LibreOffice 都能直接打开并继续编辑。

支持的 Markdown 子集（够写报告、笔记、会议纪要）：
    # / ## / ### 标题、- 或 * 无序列表、1. 有序列表、| 表格 |、**加粗**、普通段落
解析失败不抛异常：认不出的行原样当段落输出，宁可样式朴素，也不要「导出失败」。
"""
import os
import re
import io
import zipfile
import datetime

from .base import Tool

try:
    from sandbox import check as _sandbox_check
except ImportError:
    from ..sandbox import check as _sandbox_check

_CT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""

_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

_DOC_HEAD = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
             '<w:body>')
_DOC_TAIL = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
             '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr>'
             '</w:body></w:document>')


def _esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _run(text, bold=False, size=21, color="262626"):
    """一个文本 run。段内的 \\n 用 <w:br/> 表示。"""
    rpr = ('<w:rPr>' + ('<w:b/>' if bold else '') +
           f'<w:sz w:val="{size}"/><w:color w:val="{color}"/></w:rPr>')
    body = ""
    for i, seg in enumerate(str(text).split("\n")):
        if i:
            body += "<w:br/>"
        body += f'<w:t xml:space="preserve">{_esc(seg)}</w:t>'
    return f"<w:r>{rpr}{body}</w:r>"


def _para(runs, before=60, after=60, align=None, indent=0):
    """段落。runs 可以是字符串，也可以是 run 列表。"""
    body = "".join(runs) if isinstance(runs, list) else runs
    ppr = f'<w:pPr><w:spacing w:before="{before}" w:after="{after}"/>'
    if align:
        ppr += f'<w:jc w:val="{align}"/>'
    if indent:
        ppr += f'<w:ind w:left="{indent}"/>'
    ppr += "</w:pPr>"
    return f"<w:p>{ppr}{body}</w:p>"


def _inline_runs(text, size=21, color="262626", base_bold=False):
    """把 **加粗** / `代码` 拆成多个 run，尽量保留强调。"""
    out = []
    for i, seg in enumerate(re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", str(text))):
        if not seg:
            continue
        if seg.startswith("**") and seg.endswith("**") and len(seg) > 4:
            out.append(_run(seg[2:-2], bold=True, size=size, color=color))
        elif seg.startswith("`") and seg.endswith("`") and len(seg) > 2:
            out.append(_run(seg[1:-1], bold=True, size=size - 1, color="B45309"))
        else:
            out.append(_run(seg, bold=base_bold, size=size, color=color))
    return out or [_run("", size=size)]


def _table(rows):
    """Markdown 表格 → Word 表格（等宽列，带细边框）。"""
    if not rows:
        return ""
    ncol = max(len(r) for r in rows)
    tbl_w = 9000
    col_w = max(800, tbl_w // max(1, ncol))
    grid = "".join(f'<w:gridCol w:w="{col_w}"/>' for _ in range(ncol))
    bd = ('<w:tblBorders>'
          + "".join(f'<w:{side} w:val="single" w:sz="4" w:color="D9D9D9"/>'
                    for side in ("top", "left", "bottom", "right", "insideH", "insideV"))
          + "</w:tblBorders>")
    body = ""
    for ri, r in enumerate(rows):
        cells = ""
        for ci in range(ncol):
            txt = r[ci] if ci < len(r) else ""
            cells += ('<w:tc><w:tcPr>'
                      f'<w:tcW w:w="{col_w}" w:type="dxa"/>'
                      '<w:shd w:val="clear" w:fill="{}"/>'.format("F3F4F6" if ri == 0 else "FFFFFF")
                      + '</w:tcPr>'
                      + _para(_inline_runs(txt, size=19, base_bold=(ri == 0)), before=20, after=20)
                      + "</w:tc>")
        body += f"<w:tr>{cells}</w:tr>"
    return (f'<w:tbl><w:tblPr><w:tblW w:w="{tbl_w}" w:type="dxa"/>{bd}</w:tblPr>'
            f"<w:tblGrid>{grid}</w:tblGrid>{body}</w:tbl>")


def md_to_docx_xml(md):
    """Markdown → word/document.xml 内容。逐步扫行，遇到表格就整块吃掉。"""
    lines = (md or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    parts = []
    i = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()

        # 表格：连续的 | 开头行
        if s.startswith("|") and s.count("|") >= 2:
            block = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                raw = lines[i].strip()
                # 跳过 |---|---| 这种分隔行
                if not re.fullmatch(r"\|[\s:|-]+\|?", raw):
                    cells = [c.strip() for c in raw.strip("|").split("|")]
                    block.append(cells)
                i += 1
            if block:
                parts.append(_table(block))
                parts.append(_para([_run("")], before=0, after=40))
            continue

        # 标题
        m = re.match(r"^(#{1,4})\s+(.*)$", s)
        if m:
            lvl = len(m.group(1))
            size = {1: 36, 2: 30, 3: 26, 4: 23}.get(lvl, 22)
            parts.append(_para(_inline_runs(m.group(2), size=size, color="111827", base_bold=True),
                               before=240 if lvl == 1 else 180, after=100,
                               align="center" if lvl == 1 else None))
            i += 1
            continue

        # 分隔线
        if re.fullmatch(r"[-*_]{3,}", s):
            parts.append(_para([_run("─" * 30, color="D1D5DB", size=18)], before=80, after=80))
            i += 1
            continue

        # 无序列表
        m = re.match(r"^[-*+]\s+(.*)$", s)
        if m:
            parts.append(_para([_run("· ", size=21, color="059669")]
                               + _inline_runs(m.group(1)), before=20, after=20, indent=280))
            i += 1
            continue

        # 有序列表：保留序号，缩进
        m = re.match(r"^(\d+[.)])\s+(.*)$", s)
        if m:
            parts.append(_para([_run(m.group(1) + " ", size=21, color="059669", bold=True)]
                               + _inline_runs(m.group(2)), before=20, after=20, indent=280))
            i += 1
            continue

        # 引用
        if s.startswith(">"):
            parts.append(_para(_inline_runs(s.lstrip("> ").strip(), size=20, color="6B7280"),
                               before=40, after=40, indent=400))
            i += 1
            continue

        # 空行
        if not s:
            parts.append(_para([_run("")], before=0, after=0))
            i += 1
            continue

        # 普通段落
        parts.append(_para(_inline_runs(s)))
        i += 1

    return _DOC_HEAD + "".join(parts) + _DOC_TAIL


def build_docx_bytes(md):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _CT)
        zf.writestr("_rels/.rels", _RELS)
        zf.writestr("word/document.xml", md_to_docx_xml(md))
    return buf.getvalue()


class ExportDocx(Tool):
    name = "export_docx"
    display_name = "导出 Word"
    category = "生成"
    needs = ("workspace",)
    description = (
        "把一段 Markdown 文本导出成 Word 文档（.docx），用户能直接用 Word/WPS 打开编辑。"
        "支持标题、列表、表格、加粗。适合交付报告、总结、纪要、方案等正式文件。"
        "content 传完整 Markdown 正文，不要传文件路径。"
    )
    parameters = {
        "content": {"type": "string", "description": "文档正文（Markdown 格式）"},
        "filename": {"type": "string", "description": "文件名，含 .docx，如 观看习惯分析.docx"},
        "title": {"type": "string", "description": "文档标题（可选，会作为一级标题放在最前）"},
    }

    def __init__(self, workspace=None):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.workspace = workspace or os.path.join(here, "workspace")

    def confirm_message(self, args):
        fname = (args or {}).get("filename") or ""
        if not fname:
            return None
        path, err = _sandbox_check(self.workspace, fname)
        if err or not path:
            return None
        if os.path.exists(path) and os.path.getsize(path) > 0:
            return f"workspace 里已经有「{os.path.basename(path)}」了，继续会覆盖它，是否覆盖？"
        return None

    def run(self, content="", filename="", title="", **_):
        if not (content or "").strip():
            return {"ok": False, "summary": "正文是空的，没有可导出的内容。", "data": {}, "artifacts": []}
        if not filename:
            filename = f"文档-{datetime.datetime.now().strftime('%Y%m%d-%H%M')}.docx"
        filename = os.path.basename(filename.strip())
        if not filename.lower().endswith(".docx"):
            filename += ".docx"
        path, err = _sandbox_check(self.workspace, filename)
        if err:
            return {"ok": False, "summary": f"写入被沙箱拦下：{err}", "data": {"error": "sandbox"},
                    "artifacts": []}
        md = (content or "").strip()
        if title and not md.lstrip().startswith("#"):
            md = f"# {title}\n\n{md}"
        try:
            data = build_docx_bytes(md)
            os.makedirs(self.workspace, exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
        except Exception as e:
            return {"ok": False, "summary": f"生成 Word 失败：{e}", "data": {}, "artifacts": []}
        name = os.path.basename(path)
        return {
            "ok": True,
            "summary": f"已生成 Word 文档 {name}（{len(md)} 字符）",
            "data": {"filename": name, "size": len(data), "url": f"/api/artifact/{name}"},
            "artifacts": [name],
        }
