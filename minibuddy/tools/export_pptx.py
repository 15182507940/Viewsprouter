"""export_pptx：生成基础 PPT（.pptx），零第三方依赖。

为什么手写：分发包要「拷过去双击就能跑」，多一个 pip 依赖就多一类装不上的故障。
一个 .pptx 就是个 zip，里面这些部件必须互相关联，少一环 PowerPoint 就提示"需要修复"：

    [Content_Types].xml
    _rels/.rels
    docProps/core.xml
    ppt/presentation.xml          ← 幻灯片清单 + 16:9 尺寸
    ppt/_rels/presentation.xml.rels
    ppt/slideMasters/slideMaster1.xml (+rels)   ← 母版，必须挂 theme 和 layout
    ppt/slideLayouts/slideLayout1.xml (+rels)   ← 版式，必须挂回母版
    ppt/slides/slideN.xml (+rels)               ← 每页一张，必须挂 layout
    ppt/theme/theme1.xml                        ← 配色 + 字体方案
    ppt/presProps.xml / viewProps.xml / tableStyles.xml

能做的基础版式（够做一份答辩摘要）：
    · 封面：色条 + 大标题 + 副标题 + 生成信息
    · 要点页：标题 + 分隔线 + 项目符号（超过 6 条自动分页，标题带"（续）"）
    · 表格页：标题 + 表格（表头填主题色、隔行浅灰，单元格文字自动换行）

明确不做（保持边界清晰）：母版设计感、图片、图表、动画、SmartArt。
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

# ---------- 版面常量（EMU：1 英寸 = 914400） ----------
SLIDE_W = 12192000          # 16:9
SLIDE_H = 6858000
MARGIN_X = 838200
CONTENT_W = SLIDE_W - MARGIN_X * 2
TITLE_Y = 640080
TITLE_H = 1005840
BODY_Y = 1828800
BODY_H = 4023360
MAX_SLIDES = 20
BULLETS_PER_SLIDE = 6

DEFAULT_COLOR = "0E7C66"    # 产品主色（绿）
INK = "1F2A28"              # 正文深色
INK_SOFT = "5B6B67"         # 次要文字
LINE = "D8E3DF"

_NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
       'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')

_GRP = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')


def _esc(s):
    return (str(s if s is not None else "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _color(val, default=DEFAULT_COLOR):
    """把 #0E7C66 / 0E7C66 规范成 6 位大写十六进制；不合法就退回默认色。"""
    v = (val or "").strip().lstrip("#")
    return v.upper() if re.fullmatch(r"[0-9A-Fa-f]{6}", v) else default


def _run(text, sz=2000, bold=False, color=INK, font="微软雅黑"):
    return (f'<a:r><a:rPr lang="zh-CN" sz="{int(sz)}"' + (' b="1"' if bold else "") + ' dirty="0">'
            f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
            f'<a:latin typeface="{font}"/><a:ea typeface="{font}"/></a:rPr>'
            f'<a:t>{_esc(text)}</a:t></a:r>')


def _para(runs, bullet=False, algn="l", lnspc=None, space_before=0):
    ppr = f'<a:pPr algn="{algn}"'
    ppr += ' marL="285750" indent="-285750"' if bullet else ""
    ppr += ">"
    if lnspc:
        ppr += f'<a:lnSpc><a:spcPct val="{int(lnspc)}"/></a:lnSpc>'
    if space_before:
        ppr += f'<a:spcBef><a:spcPts val="{int(space_before)}"/></a:spcBef>'
    if bullet:
        ppr += '<a:buFont typeface="Arial"/><a:buChar char="•"/>'
    ppr += "</a:pPr>"
    body = runs if isinstance(runs, str) else "".join(runs)
    return f"<a:p>{ppr}{body}</a:p>"


def _txbox(sp_id, x, y, cx, cy, paragraphs, anchor="t", name="文本"):
    """文本框。para 列表直接塞进 txBody。"""
    return ('<p:sp><p:nvSpPr>'
            f'<p:cNvPr id="{sp_id}" name="{name}"/><p:cNvSpPr txBox="1"/><p:nvPr/>'
            '</p:nvSpPr><p:spPr>'
            f'<a:xfrm><a:off x="{int(x)}" y="{int(y)}"/><a:ext cx="{int(cx)}" cy="{int(cy)}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/>'
            '</p:spPr><p:txBody>'
            f'<a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="{anchor}">'
            '<a:normAutofit/></a:bodyPr><a:lstStyle/>'
            + "".join(paragraphs) +
            '</p:txBody></p:sp>')


def _rect(sp_id, x, y, cx, cy, color):
    return ('<p:sp><p:nvSpPr>'
            f'<p:cNvPr id="{sp_id}" name="色块"/><p:cNvSpPr/><p:nvPr/>'
            '</p:nvSpPr><p:spPr>'
            f'<a:xfrm><a:off x="{int(x)}" y="{int(y)}"/><a:ext cx="{int(cx)}" cy="{int(cy)}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill><a:ln><a:noFill/></a:ln>'
            '</p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody></p:sp>')


def _cell(text, w, header=False, color=DEFAULT_COLOR, sz=1400):
    fill = color if header else "FFFFFF"
    txt = "FFFFFF" if header else INK
    return ('<a:tc>'
            f'<a:txBody><a:bodyPr/><a:lstStyle/>'
            + _para(_run(text, sz=sz, bold=header, color=txt), algn="l")
            + '</a:txBody>'
            f'<a:tcPr marL="91440" marR="91440" marT="45720" marB="45720" anchor="ctr">'
            f'<a:lnL w="6350"><a:solidFill><a:srgbClr val="{LINE}"/></a:solidFill></a:lnL>'
            f'<a:lnR w="6350"><a:solidFill><a:srgbClr val="{LINE}"/></a:solidFill></a:lnR>'
            f'<a:lnT w="6350"><a:solidFill><a:srgbClr val="{LINE}"/></a:solidFill></a:lnT>'
            f'<a:lnB w="6350"><a:solidFill><a:srgbClr val="{LINE}"/></a:solidFill></a:lnB>'
            f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>'
            '</a:tcPr></a:tc>')


def _table(sp_id, x, y, cx, columns, rows, color=DEFAULT_COLOR, sz=1500):
    """表格：手动填色（不依赖 tableStyles，避免样式 ID 对不上时被 Office 判为损坏）。"""
    ncol = max(1, len(columns))
    col_w = int(cx / ncol)
    row_h = 370840

    grid = "".join(f'<a:gridCol w="{col_w}"/>' for _ in range(ncol))
    trs = ""
    head = "".join(_cell(c, col_w, header=True, color=color, sz=sz) for c in columns)
    trs += f'<a:tr h="{row_h + 91440}">{head}</a:tr>'
    for ri, row in enumerate(rows):
        cells = ""
        for ci in range(ncol):
            v = row[ci] if ci < len(row) else ""
            cells += _cell(v, col_w, header=False, color=color, sz=sz)
        trs += f'<a:tr h="{row_h}">{cells}</a:tr>'

    total_h = (row_h + 91440) + row_h * len(rows)
    return ('<p:graphicFrame><p:nvGraphicFramePr>'
            f'<p:cNvPr id="{sp_id}" name="表格"/><p:cNvGraphicFramePr/><p:nvPr/>'
            '</p:nvGraphicFramePr>'
            f'<p:xfrm><a:off x="{int(x)}" y="{int(y)}"/><a:ext cx="{int(cx)}" cy="{int(total_h)}"/></p:xfrm>'
            '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
            '<a:tbl><a:tblPr firstRow="1" bandRow="1"/>'
            f'<a:tblGrid>{grid}</a:tblGrid>{trs}'
            '</a:tbl></a:graphicData></a:graphic></p:graphicFrame>')


def _footer(page, total, color=DEFAULT_COLOR):
    return _txbox(90, SLIDE_W - MARGIN_X - 1371600, SLIDE_H - 548640, 1371600, 274320,
                  [_para(_run(f"{page} / {total}", sz=1000, color=INK_SOFT), algn="r")],
                  name="页码")


def _slide_xml(shapes):
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:sld {_NS}><p:cSld><p:spTree>{_GRP}{"".join(shapes)}</p:spTree></p:cSld>'
            '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')


def _title_shape(title, color):
    """页面标题 + 一条细分隔线，所有内容页共用。"""
    shapes = [_txbox(2, MARGIN_X, TITLE_Y, CONTENT_W, TITLE_H,
                     [_para(_run(title, sz=3000, bold=True, color=INK))], name="标题")]
    shapes.append(_rect(3, MARGIN_X, TITLE_Y + TITLE_H - 63500, 640080, 50800, color))
    return shapes


def cover_slide(title, subtitle, color, date_text):
    shapes = [_rect(2, 0, 0, SLIDE_W, 228600, color),
              _rect(3, MARGIN_X, 2651760, 914400, 76200, color),
              _txbox(4, MARGIN_X, 2834640, CONTENT_W, 1371600,
                     [_para(_run(title, sz=4400, bold=True, color=INK))], name="主标题")]
    if subtitle:
        shapes.append(_txbox(5, MARGIN_X, 4206240, CONTENT_W, 1005840,
                             [_para(_run(subtitle, sz=1800, color=INK_SOFT), lnspc=130000)],
                             name="副标题"))
    shapes.append(_txbox(6, MARGIN_X, SLIDE_H - 731520, CONTENT_W, 274320,
                         [_para(_run(date_text, sz=1000, color=INK_SOFT))], name="页脚"))
    return _slide_xml(shapes)


def bullets_slide(title, bullets, page, total, color):
    shapes = _title_shape(title, color)
    # 条数少就放大字号，别让三条要点孤零零占半个屏（投影时也更清楚）
    sz = 2800 if len(bullets) <= 3 else 2200 if len(bullets) <= 5 else 1900
    paras = [_para(_run(b, sz=sz, color=INK), bullet=True, lnspc=135000, space_before=800)
             for b in bullets]
    shapes.append(_txbox(4, MARGIN_X, BODY_Y, CONTENT_W, BODY_H, paras, name="正文"))
    shapes.append(_footer(page, total, color))
    return _slide_xml(shapes)


def table_slide(title, columns, rows, page, total, color):
    shapes = _title_shape(title, color)
    # 行少时字号放大，同样是为了别让表格只占半屏
    sz = 1700 if len(rows) <= 4 else 1500 if len(rows) <= 7 else 1300
    shapes.append(_table(4, MARGIN_X, BODY_Y, CONTENT_W, columns, rows, color, sz=sz))
    shapes.append(_footer(page, total, color))
    return _slide_xml(shapes)


# ---------- 包内固定部件 ----------

_THEME = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="MiniWorkBuddy">
<a:themeElements>
<a:clrScheme name="MiniWorkBuddy">
<a:dk1><a:srgbClr val="1F2A28"/></a:dk1>
<a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
<a:dk2><a:srgbClr val="354744"/></a:dk2>
<a:lt2><a:srgbClr val="F2F7F5"/></a:lt2>
<a:accent1><a:srgbClr val="{color}"/></a:accent1>
<a:accent2><a:srgbClr val="2F9E86"/></a:accent2>
<a:accent3><a:srgbClr val="7FB8A8"/></a:accent3>
<a:accent4><a:srgbClr val="D98C4A"/></a:accent4>
<a:accent5><a:srgbClr val="8A7FB8"/></a:accent5>
<a:accent6><a:srgbClr val="C25B5B"/></a:accent6>
<a:hlink><a:srgbClr val="1A73E8"/></a:hlink>
<a:folHlink><a:srgbClr val="7B4FA8"/></a:folHlink>
</a:clrScheme>
<a:fontScheme name="MiniWorkBuddy">
<a:majorFont><a:latin typeface="微软雅黑"/><a:ea typeface="微软雅黑"/><a:cs typeface=""/>
<a:font script="Hans" typeface="微软雅黑"/></a:majorFont>
<a:minorFont><a:latin typeface="微软雅黑"/><a:ea typeface="微软雅黑"/><a:cs typeface=""/>
<a:font script="Hans" typeface="微软雅黑"/></a:minorFont>
</a:fontScheme>
<a:fmtScheme name="MiniWorkBuddy">
<a:fillStyleLst>
<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
<a:solidFill><a:schemeClr val="phClr"><a:tint val="50000"/></a:schemeClr></a:solidFill>
<a:solidFill><a:schemeClr val="phClr"><a:shade val="50000"/></a:schemeClr></a:solidFill>
</a:fillStyleLst>
<a:lnStyleLst>
<a:ln w="6350" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>
<a:ln w="12700" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>
<a:ln w="19050" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>
</a:lnStyleLst>
<a:effectStyleLst>
<a:effectStyle><a:effectLst/></a:effectStyle>
<a:effectStyle><a:effectLst/></a:effectStyle>
<a:effectStyle><a:effectLst/></a:effectStyle>
</a:effectStyleLst>
<a:bgFillStyleLst>
<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
<a:solidFill><a:schemeClr val="phClr"><a:tint val="95000"/></a:schemeClr></a:solidFill>
<a:solidFill><a:schemeClr val="phClr"><a:shade val="90000"/></a:schemeClr></a:solidFill>
</a:bgFillStyleLst>
</a:fmtScheme>
</a:themeElements>
</a:theme>"""

_MASTER = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster {ns}><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>
<p:spTree>{grp}</p:spTree></p:cSld>
<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2"
accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>
<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>
<p:txStyles><p:titleStyle><a:lvl1pPr algn="l"><a:defRPr sz="3000" b="1"/></a:lvl1pPr></p:titleStyle>
<p:bodyStyle><a:lvl1pPr marL="285750" indent="-285750"><a:defRPr sz="2000"/></a:lvl1pPr></p:bodyStyle>
<p:otherStyle><a:lvl1pPr algn="l"><a:defRPr sz="1800"/></a:lvl1pPr></p:otherStyle></p:txStyles>
</p:sldMaster>"""

_LAYOUT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout {ns} type="blank" preserve="1"><p:cSld name="空白"><p:spTree>{grp}</p:spTree></p:cSld>
<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>"""

_RELS_PKG = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
</Relationships>"""

_CORE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
 xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<dc:title>{title}</dc:title><dc:creator>MiniWorkBuddy</dc:creator>
<cp:lastModifiedBy>MiniWorkBuddy</cp:lastModifiedBy>
<dcterms:created xsi:type="dcterms:W3CDTF">{ts}</dcterms:created>
<dcterms:modified xsi:type="dcterms:W3CDTF">{ts}</dcterms:modified>
</cp:coreProperties>"""

_PRES_PROPS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<p:presentationPr xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
               'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
               'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"/>')

_VIEW_PROPS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<p:viewPr xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
               'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
               'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
               '<p:normalViewPr><p:restoredLeft sz="15620"/><p:restoredTop sz="94660"/></p:normalViewPr>'
               '<p:gridSpacing cx="76200" cy="76200"/></p:viewPr>')

_TABLE_STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<a:tblStyleLst xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                 'def="{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"/>')


def _content_types(n_slides):
    slides = "".join(
        f'<Override PartName="/ppt/slides/slide{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        for i in range(1, n_slides + 1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
            '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
            '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
            + slides +
            '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
            '<Override PartName="/ppt/presProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presProps+xml"/>'
            '<Override PartName="/ppt/viewProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.viewProps+xml"/>'
            '<Override PartName="/ppt/tableStyles.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.tableStyles+xml"/>'
            '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
            '</Types>')


def _presentation(n_slides):
    ids = "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 1}"/>' for i in range(1, n_slides + 1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:presentation {_NS} saveSubsetFonts="1">'
            '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            f'<p:sldIdLst>{ids}</p:sldIdLst>'
            f'<p:sldSz cx="{SLIDE_W}" cy="{SLIDE_H}"/><p:notesSz cx="6858000" cy="9144000"/>'
            '</p:presentation>')


def _presentation_rels(n_slides):
    rels = ['<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>']
    for i in range(1, n_slides + 1):
        rels.append(f'<Relationship Id="rId{i + 1}" '
                    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" '
                    f'Target="slides/slide{i}.xml"/>')
    base = n_slides + 1
    rels.append(f'<Relationship Id="rId{base + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>')
    rels.append(f'<Relationship Id="rId{base + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/presProps" Target="presProps.xml"/>')
    rels.append(f'<Relationship Id="rId{base + 3}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/viewProps" Target="viewProps.xml"/>')
    rels.append(f'<Relationship Id="rId{base + 4}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/tableStyles" Target="tableStyles.xml"/>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(rels) + "</Relationships>")


def build_pptx_bytes(pages, title="", color=DEFAULT_COLOR):
    """pages: [(kind, payload)]，kind ∈ cover / bullets / table。

    返回 bytes。调用方负责落盘。
    """
    n = len(pages)
    parts = {}
    parts["[Content_Types].xml"] = _content_types(n)
    parts["_rels/.rels"] = _RELS_PKG
    ts = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")
    parts["docProps/core.xml"] = _CORE.format(title=_esc(title or "MiniWorkBuddy"), ts=ts)
    parts["ppt/presentation.xml"] = _presentation(n)
    parts["ppt/_rels/presentation.xml.rels"] = _presentation_rels(n)
    parts["ppt/presProps.xml"] = _PRES_PROPS
    parts["ppt/viewProps.xml"] = _VIEW_PROPS
    parts["ppt/tableStyles.xml"] = _TABLE_STYLES
    parts["ppt/theme/theme1.xml"] = _THEME.replace("{color}", color)

    parts["ppt/slideMasters/slideMaster1.xml"] = _MASTER.format(ns=_NS, grp=_GRP)
    parts["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
        '</Relationships>')

    parts["ppt/slideLayouts/slideLayout1.xml"] = _LAYOUT.format(ns=_NS, grp=_GRP)
    parts["ppt/slideLayouts/_rels/slideLayout1.xml.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
        '</Relationships>')

    for i, (kind, payload) in enumerate(pages, start=1):
        parts[f"ppt/slides/slide{i}.xml"] = payload
        parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            '</Relationships>')

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in parts.items():
            zf.writestr(name, data)
    return buf.getvalue()


class ExportPptx(Tool):
    name = "export_pptx"
    display_name = "导出 PPT"
    category = "生成"
    needs = ("workspace",)
    description = (
        "把内容做成一份基础 PPT（.pptx）：封面 + 若干要点页 + 可选表格页，16:9。"
        "用 slides 数组描述每一页：标题 + 要点（bullets）+ 可选的表格（table）。"
        "适合把检测结果、方案、周报做成能直接投屏演示的幻灯片。"
        "不支持图片、图表、动画——只做纯文字与表格。"
    )
    parameters = {
        "title": {"type": "string", "description": "封面大标题"},
        "subtitle": {"type": "string", "description": "封面副标题（可选，一句话概括）"},
        "slides": {"type": "array", "description":
                   "内容页数组，每项：{title: 页面标题, bullets: [要点...], "
                   "table: {columns: [列名...], rows: [[单元格...]]}}。"
                   "bullets 超过 6 条会自动分成多页；table 与 bullets 二选一，同页都有时表格优先。"},
        "filename": {"type": "string", "description": "文件名（含 .pptx），不传自动生成"},
        "theme_color": {"type": "string", "description": "主题色，6 位十六进制如 0E7C66（默认产品绿）"},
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

    def run(self, title="", subtitle="", slides=None, filename="", theme_color="", **_):
        slides = [s for s in (slides or []) if isinstance(s, dict)]
        if not title and not slides:
            return {"ok": False, "summary": "没有可做成 PPT 的内容（title 和 slides 都是空的）。",
                    "data": {}, "artifacts": []}
        color = _color(theme_color)
        date_text = "MiniWorkBuddy 生成 · " + datetime.datetime.now().strftime("%Y-%m-%d")

        # 先排好页序，才能把「第 n / 共 m 页」写进每页
        plan = []          # [(kind, payload_builder_input)]
        plan.append(("cover", None))
        for s in slides:
            t = str(s.get("title") or "").strip()
            table = s.get("table") or {}
            cols = [str(c) for c in (table.get("columns") or [])]
            rows = [list(r) if isinstance(r, (list, tuple)) else [r] for r in (table.get("rows") or [])]
            bullets = [str(b).strip() for b in (s.get("bullets") or []) if str(b).strip()]
            if cols and rows:
                plan.append(("table", (t or "数据", cols, rows)))
            elif bullets:
                # 一页最多 6 条，超了拆页，标题带「（续）」
                chunks = [bullets[i:i + BULLETS_PER_SLIDE]
                          for i in range(0, len(bullets), BULLETS_PER_SLIDE)]
                for ci, chunk in enumerate(chunks):
                    label = (t or "要点") + ("（续）" if ci else "")
                    plan.append(("bullets", (label, chunk)))
            elif t:
                plan.append(("bullets", (t, [])))

        if len(plan) > MAX_SLIDES:
            plan = plan[:MAX_SLIDES]
        if len(plan) < 2:
            return {"ok": False,
                    "summary": "PPT 至少要有一页内容页，现在只有封面。请补 slides（标题+要点）。",
                    "data": {}, "artifacts": []}

        total = len(plan)
        pages = []
        for idx, (kind, payload) in enumerate(plan, start=1):
            if kind == "cover":
                pages.append((kind, cover_slide(title or "演示文稿", subtitle, color, date_text)))
            elif kind == "table":
                t, cols, rows = payload
                pages.append((kind, table_slide(t, cols, rows, idx, total, color)))
            else:
                t, bullets = payload
                pages.append((kind, bullets_slide(t, bullets, idx, total, color)))

        if not filename:
            filename = f"演示-{datetime.datetime.now().strftime('%Y%m%d-%H%M')}.pptx"
        filename = os.path.basename(filename.strip())
        if not filename.lower().endswith(".pptx"):
            filename += ".pptx"
        path, err = _sandbox_check(self.workspace, filename)
        if err:
            return {"ok": False, "summary": f"写入被沙箱拦下：{err}", "data": {"error": "sandbox"},
                    "artifacts": []}
        try:
            blob = build_pptx_bytes(pages, title=title, color=color)
            os.makedirs(self.workspace, exist_ok=True)
            with open(path, "wb") as f:
                f.write(blob)
        except Exception as e:
            return {"ok": False, "summary": f"生成 PPT 失败：{e}", "data": {}, "artifacts": []}

        name = os.path.basename(path)
        return {
            "ok": True,
            "summary": f"已生成 PPT {name}（{total} 页：1 封面 + {total - 1} 内容页）",
            "data": {"filename": name, "url": f"/api/artifact/{name}",
                     "slides": total, "size": len(blob), "format": "pptx"},
            "artifacts": [name],
        }
