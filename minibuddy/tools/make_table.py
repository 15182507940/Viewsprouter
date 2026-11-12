"""make_table：把结构化数据写成表格文件（.xlsx / .csv）。

为什么还要写 xlsx：
    CSV 在 Excel 里打开中文常乱码（除非带 BOM），且分列、数字格式全靠猜；
    真正的 .xlsx 双击就是一张表，答辩时"导出一张表"也更像回事。
    这里不装 openpyxl，手写最小 OOXML（zip + 一个 worksheet），
    纯标准库、零依赖，和 export_docx 一个思路。
"""
import os
import io
import re
import csv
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
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>"""

_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

_WB = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
          xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets><sheet name="{sheet}" sheetId="1" r:id="rId1"/></sheets>
</workbook>"""

_WB_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>"""


def _esc(s):
    return (str(s if s is not None else "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def col_name(idx):
    """0 → A, 25 → Z, 26 → AA。"""
    name = ""
    idx = int(idx)
    while idx >= 0:
        name = chr(65 + idx % 26) + name
        idx = idx // 26 - 1
    return name


def _cell(ref, value):
    """字符串用 inlineStr（不用共享字符串表），数字用数值单元格，Excel 里能直接算。"""
    if isinstance(value, bool):
        value = "是" if value else "否"
    if value is None:
        return ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}"><v>{value}</v></c>'
    s = str(value)
    # 纯数字字符串也写成数值，方便排序求和
    if re.fullmatch(r"-?\d+(\.\d+)?", s.strip()) and s.strip() == s:
        return f'<c r="{ref}"><v>{s}</v></c>'
    return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{_esc(s)}</t></is></c>'


def build_xlsx_bytes(columns, rows, sheet="Sheet1"):
    """最小 xlsx：一行表头 + 数据行，首行加粗并冻结，列宽按内容粗估。"""
    all_rows = [list(columns or [])] + [list(r) for r in (rows or [])]
    ncol = max((len(r) for r in all_rows), default=0)
    xml_rows = []
    for ri, r in enumerate(all_rows, start=1):
        cells = "".join(_cell(f"{col_name(ci)}{ri}", r[ci] if ci < len(r) else "")
                        for ci in range(ncol))
        style = ' s="1"' if ri == 1 else ""
        xml_rows.append(f'<row r="{ri}"{style}>{cells}</row>')

    # 列宽：取该列最长字符串宽度，夹在 8~48 之间（全 0 宽会让用户以为表是空的）
    widths = []
    for ci in range(ncol):
        w = 8
        for r in all_rows[:200]:
            if ci < len(r):
                s = str(r[ci] if r[ci] is not None else "")
                # 中文按 2 个字符宽估算
                w = max(w, sum(2 if ord(ch) > 127 else 1 for ch in s) + 2)
        widths.append(min(48, max(8, w)))
    cols = "".join(f'<col min="{i+1}" max="{i+1}" width="{w}" customWidth="1"/>'
                   for i, w in enumerate(widths))

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        '</sheetView></sheetViews>'
        f'<cols>{cols}</cols>'
        f'<sheetData>{"".join(xml_rows)}</sheetData>'
        '</worksheet>'
    )
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2"><font><sz val="11"/><name val="微软雅黑"/></font>'
        '<font><b/><sz val="11"/><name val="微软雅黑"/></font></fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border/></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
        '</styleSheet>'
    )
    ct = _CT.replace(
        "</Types>",
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>')
    wb_rels = _WB_RELS.replace(
        "</Relationships>",
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", ct)
        zf.writestr("_rels/.rels", _RELS)
        zf.writestr("xl/workbook.xml", _WB.format(sheet=_esc(sheet or "Sheet1")[:31]))
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
        zf.writestr("xl/styles.xml", styles)
    return buf.getvalue()


class MakeTable(Tool):
    name = "make_table"
    display_name = "生成表格"
    category = "生成"
    needs = ("workspace",)
    description = (
        "把结构化数据写成表格文件：columns 是表头数组，rows 是二维数组（每行一个数组）。"
        "默认生成 Excel（.xlsx），也能出 .csv / .md 表格。"
        "适合导出统计结果、清单、对比表等用户要拿去用的东西。"
    )
    parameters = {
        "columns": {"type": "array", "description": "表头，字符串数组，如 [\"分区\",\"条数\"]"},
        "rows": {"type": "array", "description": "数据行，二维数组，如 [[\"知识\",120],[\"游戏\",80]]"},
        "filename": {"type": "string", "description": "文件名，含扩展名；不传自动生成 .xlsx"},
        "format": {"type": "string", "description": "xlsx（默认）/ csv / md；与 filename 扩展名冲突时以 filename 为准"},
        "sheet": {"type": "string", "description": "工作表名，默认 Sheet1"},
        "title": {"type": "string", "description": "可选标题（写进 md 表格上方，xlsx/csv 忽略）"},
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

    def run(self, columns=None, rows=None, filename="", format="", sheet="Sheet1", title="", **_):
        columns = [str(c) for c in (columns or [])]
        rows = [list(r) if isinstance(r, (list, tuple)) else [r] for r in (rows or [])]
        if not columns and not rows:
            return {"ok": False, "summary": "没有可写入的表格数据（columns 和 rows 都是空的）。",
                    "data": {}, "artifacts": []}
        if not columns:
            columns = [f"列{i+1}" for i in range(max(len(r) for r in rows))]
        # 行比表头长时补表头，避免数据被静默截断
        if rows and max(len(r) for r in rows) > len(columns):
            columns += [f"列{i+1}" for i in range(len(columns), max(len(r) for r in rows))]

        fmt = (format or "").strip().lower().lstrip(".")
        if filename:
            ext = os.path.splitext(filename)[1].lower().lstrip(".")
            if ext in ("xlsx", "csv", "md"):
                fmt = ext
        if fmt not in ("xlsx", "csv", "md"):
            fmt = "xlsx"
        if not filename:
            filename = f"表格-{datetime.datetime.now().strftime('%Y%m%d-%H%M')}.{fmt}"
        filename = os.path.basename(filename.strip())
        if not os.path.splitext(filename)[1]:
            filename += "." + fmt

        path, err = _sandbox_check(self.workspace, filename)
        if err:
            return {"ok": False, "summary": f"写入被沙箱拦下：{err}", "data": {"error": "sandbox"},
                    "artifacts": []}
        os.makedirs(self.workspace, exist_ok=True)
        name = os.path.basename(path)

        try:
            if fmt == "xlsx":
                with open(path, "wb") as f:
                    f.write(build_xlsx_bytes(columns, rows, sheet=sheet or "Sheet1"))
            elif fmt == "csv":
                # utf-8-sig：Excel 直接双击打开不乱码
                with open(path, "w", encoding="utf-8-sig", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(columns)
                    w.writerows(rows)
            else:
                lines = []
                if title:
                    lines.append(f"# {title}\n")
                lines.append("| " + " | ".join(columns) + " |")
                lines.append("|" + "|".join(["---"] * len(columns)) + "|")
                for r in rows:
                    cells = [str(r[i]) if i < len(r) else "" for i in range(len(columns))]
                    lines.append("| " + " | ".join(cells) + " |")
                with open(path, "w", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
        except PermissionError:
            return {"ok": False,
                    "summary": f"「{name}」正被其他程序占用（可能在 Excel 里开着），请先关闭再重试。",
                    "data": {}, "artifacts": []}
        except Exception as e:
            return {"ok": False, "summary": f"生成表格失败：{e}", "data": {}, "artifacts": []}

        return {
            "ok": True,
            "summary": f"已生成表格 {name}（{len(rows)} 行 × {len(columns)} 列）",
            "data": {"filename": name, "url": f"/api/artifact/{name}",
                     "rows": len(rows), "cols": len(columns), "format": fmt},
            "artifacts": [name],
        }
