from __future__ import annotations

import math
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "documentation" / "Relatorio_Gerencial_QAPP_2026-07-31.docx"
SNAPSHOT_DATE = "31/07/2026"

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CP_NS = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
DC_NS = "http://purl.org/dc/elements/1.1/"
DCTERMS_NS = "http://purl.org/dc/terms/"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"
VT_NS = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"

ET.register_namespace("w", W_NS)
ET.register_namespace("r", R_NS)
ET.register_namespace("cp", CP_NS)
ET.register_namespace("dc", DC_NS)
ET.register_namespace("dcterms", DCTERMS_NS)
ET.register_namespace("xsi", XSI_NS)
ET.register_namespace("vt", VT_NS)


def qn(tag: str) -> str:
    prefix, local = tag.split(":", 1)
    namespace = {"w": W_NS, "r": R_NS}[prefix]
    return f"{{{namespace}}}{local}"


def xml_bytes(root: ET.Element) -> bytes:
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


class DocxBuilder:
    def __init__(self) -> None:
        self.document = ET.Element(qn("w:document"))
        self.body = ET.SubElement(self.document, qn("w:body"))

    @staticmethod
    def _set_cell_margins(tc_pr: ET.Element, top: int = 90, start: int = 110, bottom: int = 90, end: int = 110) -> None:
        margins = ET.SubElement(tc_pr, qn("w:tcMar"))
        for side, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
            ET.SubElement(margins, qn(f"w:{side}"), {qn("w:w"): str(value), qn("w:type"): "dxa"})

    @staticmethod
    def _run(parent: ET.Element, text: str, *, bold: bool = False, italic: bool = False,
             color: str | None = None, size: int | None = None, font: str | None = None,
             all_caps: bool = False, break_before: bool = False) -> ET.Element:
        run = ET.SubElement(parent, qn("w:r"))
        props = ET.SubElement(run, qn("w:rPr"))
        if bold:
            ET.SubElement(props, qn("w:b"))
        if italic:
            ET.SubElement(props, qn("w:i"))
        if color:
            ET.SubElement(props, qn("w:color"), {qn("w:val"): color})
        if size:
            ET.SubElement(props, qn("w:sz"), {qn("w:val"): str(size)})
            ET.SubElement(props, qn("w:szCs"), {qn("w:val"): str(size)})
        if font:
            ET.SubElement(props, qn("w:rFonts"), {
                qn("w:ascii"): font,
                qn("w:hAnsi"): font,
                qn("w:cs"): font,
            })
        if all_caps:
            ET.SubElement(props, qn("w:caps"))
        if break_before:
            ET.SubElement(run, qn("w:br"))
        node = ET.SubElement(run, qn("w:t"))
        if text.startswith(" ") or text.endswith(" "):
            node.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        node.text = text
        return run

    def add_paragraph(
        self,
        text: str = "",
        *,
        style: str | None = None,
        align: str | None = None,
        bold: bool = False,
        italic: bool = False,
        color: str | None = None,
        size: int | None = None,
        font: str | None = None,
        before: int | None = None,
        after: int | None = None,
        line: int | None = None,
        keep_next: bool = False,
        keep_lines: bool = False,
        page_break_before: bool = False,
        left: int | None = None,
        hanging: int | None = None,
        shading: str | None = None,
    ) -> ET.Element:
        paragraph = ET.SubElement(self.body, qn("w:p"))
        props = ET.SubElement(paragraph, qn("w:pPr"))
        if style:
            ET.SubElement(props, qn("w:pStyle"), {qn("w:val"): style})
        if align:
            ET.SubElement(props, qn("w:jc"), {qn("w:val"): align})
        if before is not None or after is not None or line is not None:
            attrs = {}
            if before is not None:
                attrs[qn("w:before")] = str(before)
            if after is not None:
                attrs[qn("w:after")] = str(after)
            if line is not None:
                attrs[qn("w:line")] = str(line)
                attrs[qn("w:lineRule")] = "auto"
            ET.SubElement(props, qn("w:spacing"), attrs)
        if keep_next:
            ET.SubElement(props, qn("w:keepNext"))
        if keep_lines:
            ET.SubElement(props, qn("w:keepLines"))
        if page_break_before:
            ET.SubElement(props, qn("w:pageBreakBefore"))
        if left is not None or hanging is not None:
            attrs = {}
            if left is not None:
                attrs[qn("w:left")] = str(left)
            if hanging is not None:
                attrs[qn("w:hanging")] = str(hanging)
            ET.SubElement(props, qn("w:ind"), attrs)
        if shading:
            ET.SubElement(props, qn("w:shd"), {qn("w:fill"): shading, qn("w:val"): "clear"})
        self._run(paragraph, text, bold=bold, italic=italic, color=color, size=size, font=font)
        return paragraph

    def add_rich_paragraph(self, runs: list[dict], *, style: str | None = None,
                           align: str | None = None, before: int | None = None,
                           after: int | None = None, keep_next: bool = False,
                           left: int | None = None, hanging: int | None = None) -> ET.Element:
        paragraph = ET.SubElement(self.body, qn("w:p"))
        props = ET.SubElement(paragraph, qn("w:pPr"))
        if style:
            ET.SubElement(props, qn("w:pStyle"), {qn("w:val"): style})
        if align:
            ET.SubElement(props, qn("w:jc"), {qn("w:val"): align})
        if before is not None or after is not None:
            attrs = {}
            if before is not None:
                attrs[qn("w:before")] = str(before)
            if after is not None:
                attrs[qn("w:after")] = str(after)
            ET.SubElement(props, qn("w:spacing"), attrs)
        if keep_next:
            ET.SubElement(props, qn("w:keepNext"))
        if left is not None or hanging is not None:
            attrs = {}
            if left is not None:
                attrs[qn("w:left")] = str(left)
            if hanging is not None:
                attrs[qn("w:hanging")] = str(hanging)
            ET.SubElement(props, qn("w:ind"), attrs)
        for run in runs:
            self._run(paragraph, **run)
        return paragraph

    def add_heading(self, text: str, level: int = 1, *, page_break: bool = False) -> ET.Element:
        return self.add_paragraph(
            text,
            style=f"Heading{level}",
            keep_next=True,
            page_break_before=page_break,
        )

    def add_bullet(self, text: str, *, level: int = 0, bold_label: str | None = None) -> None:
        left = 420 + level * 360
        if bold_label and text.startswith(bold_label):
            remainder = text[len(bold_label):]
            self.add_rich_paragraph(
                [
                    {"text": "• ", "bold": True, "color": "007C83"},
                    {"text": bold_label, "bold": True, "color": "17365D"},
                    {"text": remainder},
                ],
                style="BodyText",
                left=left,
                hanging=260,
                after=55,
            )
        else:
            self.add_rich_paragraph(
                [
                    {"text": "• ", "bold": True, "color": "007C83"},
                    {"text": text},
                ],
                style="BodyText",
                left=left,
                hanging=260,
                after=55,
            )

    def add_numbered(self, number: int, text: str, *, bold_label: str | None = None) -> None:
        prefix = f"{number}. "
        runs = [{"text": prefix, "bold": True, "color": "007C83"}]
        if bold_label and text.startswith(bold_label):
            runs.extend([
                {"text": bold_label, "bold": True, "color": "17365D"},
                {"text": text[len(bold_label):]},
            ])
        else:
            runs.append({"text": text})
        self.add_rich_paragraph(runs, style="BodyText", left=420, hanging=260, after=75)

    def add_page_break(self) -> None:
        paragraph = ET.SubElement(self.body, qn("w:p"))
        run = ET.SubElement(paragraph, qn("w:r"))
        ET.SubElement(run, qn("w:br"), {qn("w:type"): "page"})

    def add_table(
        self,
        headers: list[str],
        rows: list[list[str | list[str]]],
        *,
        widths: list[int] | None = None,
        header_fill: str = "17365D",
        first_col_bold: bool = False,
        font_size: int = 17,
        zebra: bool = True,
    ) -> ET.Element:
        table = ET.SubElement(self.body, qn("w:tbl"))
        tbl_pr = ET.SubElement(table, qn("w:tblPr"))
        ET.SubElement(tbl_pr, qn("w:tblW"), {qn("w:w"): "0", qn("w:type"): "auto"})
        ET.SubElement(tbl_pr, qn("w:tblLayout"), {qn("w:type"): "fixed"})
        borders = ET.SubElement(tbl_pr, qn("w:tblBorders"))
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            ET.SubElement(borders, qn(f"w:{edge}"), {
                qn("w:val"): "single",
                qn("w:sz"): "4",
                qn("w:space"): "0",
                qn("w:color"): "B8C6D1",
            })
        ET.SubElement(tbl_pr, qn("w:tblCellMar"))

        if widths:
            grid = ET.SubElement(table, qn("w:tblGrid"))
            for width in widths:
                ET.SubElement(grid, qn("w:gridCol"), {qn("w:w"): str(width)})

        def add_row(values: list[str | list[str]], header: bool, row_index: int) -> None:
            tr = ET.SubElement(table, qn("w:tr"))
            tr_pr = ET.SubElement(tr, qn("w:trPr"))
            if header:
                ET.SubElement(tr_pr, qn("w:tblHeader"))
                ET.SubElement(tr_pr, qn("w:cantSplit"))
            for index, value in enumerate(values):
                tc = ET.SubElement(tr, qn("w:tc"))
                tc_pr = ET.SubElement(tc, qn("w:tcPr"))
                if widths and index < len(widths):
                    ET.SubElement(tc_pr, qn("w:tcW"), {qn("w:w"): str(widths[index]), qn("w:type"): "dxa"})
                fill = header_fill if header else ("F4F7F9" if zebra and row_index % 2 else "FFFFFF")
                ET.SubElement(tc_pr, qn("w:shd"), {qn("w:fill"): fill, qn("w:val"): "clear"})
                ET.SubElement(tc_pr, qn("w:vAlign"), {qn("w:val"): "top"})
                self._set_cell_margins(tc_pr)
                values_to_write = value if isinstance(value, list) else [value]
                for sub_index, paragraph_text in enumerate(values_to_write):
                    paragraph = ET.SubElement(tc, qn("w:p"))
                    p_pr = ET.SubElement(paragraph, qn("w:pPr"))
                    ET.SubElement(p_pr, qn("w:spacing"), {
                        qn("w:before"): "0",
                        qn("w:after"): "45" if len(values_to_write) > 1 else "0",
                        qn("w:line"): "220",
                        qn("w:lineRule"): "auto",
                    })
                    if len(values_to_write) > 1:
                        ET.SubElement(p_pr, qn("w:ind"), {qn("w:left"): "180", qn("w:hanging"): "140"})
                        paragraph_text = f"• {paragraph_text}"
                    self._run(
                        paragraph,
                        str(paragraph_text),
                        bold=header or (first_col_bold and index == 0),
                        color="FFFFFF" if header else ("17365D" if first_col_bold and index == 0 else "263238"),
                        size=font_size,
                    )

        add_row(headers, True, 0)
        for row_index, row in enumerate(rows):
            add_row(row, False, row_index)
        self.add_paragraph("", after=40)
        return table

    def add_callout(self, title: str, body: str, *, kind: str = "info") -> None:
        palette = {
            "info": ("DDEBF7", "17365D", "5B9BD5"),
            "warning": ("FFF2CC", "7F6000", "FFC000"),
            "success": ("E2F0D9", "385723", "70AD47"),
            "risk": ("FCE4D6", "843C0C", "C65911"),
        }
        fill, text_color, accent = palette[kind]
        table = ET.SubElement(self.body, qn("w:tbl"))
        tbl_pr = ET.SubElement(table, qn("w:tblPr"))
        ET.SubElement(tbl_pr, qn("w:tblW"), {qn("w:w"): "100", qn("w:type"): "pct"})
        borders = ET.SubElement(tbl_pr, qn("w:tblBorders"))
        for edge in ("top", "bottom", "right"):
            ET.SubElement(borders, qn(f"w:{edge}"), {qn("w:val"): "nil"})
        ET.SubElement(borders, qn("w:left"), {
            qn("w:val"): "single", qn("w:sz"): "18", qn("w:color"): accent, qn("w:space"): "0"
        })
        tr = ET.SubElement(table, qn("w:tr"))
        ET.SubElement(ET.SubElement(tr, qn("w:trPr")), qn("w:cantSplit"))
        tc = ET.SubElement(tr, qn("w:tc"))
        tc_pr = ET.SubElement(tc, qn("w:tcPr"))
        ET.SubElement(tc_pr, qn("w:shd"), {qn("w:fill"): fill, qn("w:val"): "clear"})
        self._set_cell_margins(tc_pr, top=120, start=170, bottom=120, end=170)
        p1 = ET.SubElement(tc, qn("w:p"))
        p1_pr = ET.SubElement(p1, qn("w:pPr"))
        ET.SubElement(p1_pr, qn("w:spacing"), {qn("w:after"): "60"})
        self._run(p1, title, bold=True, color=text_color, size=19)
        p2 = ET.SubElement(tc, qn("w:p"))
        p2_pr = ET.SubElement(p2, qn("w:pPr"))
        ET.SubElement(p2_pr, qn("w:spacing"), {qn("w:after"): "0", qn("w:line"): "235", qn("w:lineRule"): "auto"})
        self._run(p2, body, color="263238", size=18)
        self.add_paragraph("", after=35)

    def add_metric_grid(self, metrics: list[tuple[str, str]]) -> None:
        rows = []
        for index in range(0, len(metrics), 2):
            pair = metrics[index:index + 2]
            row: list[str] = []
            for label, value in pair:
                row.extend([label, value])
            while len(row) < 4:
                row.extend(["", ""])
            rows.append(row)
        self.add_table(
            ["Indicador", "Resultado", "Indicador", "Resultado"],
            rows,
            widths=[2200, 2600, 2200, 2600],
            first_col_bold=True,
            font_size=18,
            zebra=False,
        )

    def finalize(self) -> bytes:
        sect_pr = ET.SubElement(self.body, qn("w:sectPr"))
        ET.SubElement(sect_pr, qn("w:headerReference"), {qn("w:type"): "default", qn("r:id"): "rId5"})
        ET.SubElement(sect_pr, qn("w:footerReference"), {qn("w:type"): "default", qn("r:id"): "rId6"})
        ET.SubElement(sect_pr, qn("w:titlePg"))
        ET.SubElement(sect_pr, qn("w:pgSz"), {qn("w:w"): "11906", qn("w:h"): "16838"})
        ET.SubElement(sect_pr, qn("w:pgMar"), {
            qn("w:top"): "920",
            qn("w:right"): "980",
            qn("w:bottom"): "960",
            qn("w:left"): "980",
            qn("w:header"): "430",
            qn("w:footer"): "430",
            qn("w:gutter"): "0",
        })
        ET.SubElement(sect_pr, qn("w:cols"), {qn("w:space"): "708"})
        ET.SubElement(sect_pr, qn("w:docGrid"), {qn("w:linePitch"): "360"})
        return xml_bytes(self.document)


def styles_xml() -> bytes:
    styles = ET.Element(qn("w:styles"))
    doc_defaults = ET.SubElement(styles, qn("w:docDefaults"))
    r_pr_default = ET.SubElement(ET.SubElement(doc_defaults, qn("w:rPrDefault")), qn("w:rPr"))
    ET.SubElement(r_pr_default, qn("w:rFonts"), {
        qn("w:ascii"): "Aptos",
        qn("w:hAnsi"): "Aptos",
        qn("w:eastAsia"): "Aptos",
        qn("w:cs"): "Aptos",
    })
    ET.SubElement(r_pr_default, qn("w:sz"), {qn("w:val"): "19"})
    ET.SubElement(r_pr_default, qn("w:szCs"), {qn("w:val"): "19"})
    p_pr_default = ET.SubElement(ET.SubElement(doc_defaults, qn("w:pPrDefault")), qn("w:pPr"))
    ET.SubElement(p_pr_default, qn("w:spacing"), {qn("w:after"): "120", qn("w:line"): "240", qn("w:lineRule"): "auto"})

    def add_style(style_id: str, name: str, *, based_on: str | None = None, next_style: str | None = None,
                  size: int = 19, color: str = "263238", bold: bool = False, italic: bool = False,
                  before: int = 0, after: int = 120, outline: int | None = None,
                  keep_next: bool = False, caps: bool = False, font: str = "Aptos") -> None:
        style = ET.SubElement(styles, qn("w:style"), {qn("w:type"): "paragraph", qn("w:styleId"): style_id})
        ET.SubElement(style, qn("w:name"), {qn("w:val"): name})
        if based_on:
            ET.SubElement(style, qn("w:basedOn"), {qn("w:val"): based_on})
        if next_style:
            ET.SubElement(style, qn("w:next"), {qn("w:val"): next_style})
        if outline is not None:
            ET.SubElement(style, qn("w:qFormat"))
        p_pr = ET.SubElement(style, qn("w:pPr"))
        ET.SubElement(p_pr, qn("w:spacing"), {qn("w:before"): str(before), qn("w:after"): str(after), qn("w:line"): "240", qn("w:lineRule"): "auto"})
        if keep_next:
            ET.SubElement(p_pr, qn("w:keepNext"))
        if outline is not None:
            ET.SubElement(p_pr, qn("w:outlineLvl"), {qn("w:val"): str(outline)})
        r_pr = ET.SubElement(style, qn("w:rPr"))
        ET.SubElement(r_pr, qn("w:rFonts"), {qn("w:ascii"): font, qn("w:hAnsi"): font, qn("w:cs"): font})
        if bold:
            ET.SubElement(r_pr, qn("w:b"))
        if italic:
            ET.SubElement(r_pr, qn("w:i"))
        if caps:
            ET.SubElement(r_pr, qn("w:caps"))
        ET.SubElement(r_pr, qn("w:color"), {qn("w:val"): color})
        ET.SubElement(r_pr, qn("w:sz"), {qn("w:val"): str(size)})
        ET.SubElement(r_pr, qn("w:szCs"), {qn("w:val"): str(size)})

    add_style("Normal", "Normal", size=19, after=110)
    add_style("BodyText", "Corpo do texto", based_on="Normal", size=19, after=110)
    add_style("Title", "Título", based_on="Normal", size=44, color="FFFFFF", bold=True, after=170, keep_next=True)
    add_style("Subtitle", "Subtítulo", based_on="Normal", size=24, color="D9EAF2", after=120, keep_next=True)
    add_style("Heading1", "Título 1", based_on="Normal", next_style="BodyText", size=29, color="17365D", bold=True, before=300, after=130, outline=0, keep_next=True)
    add_style("Heading2", "Título 2", based_on="Normal", next_style="BodyText", size=23, color="007C83", bold=True, before=220, after=100, outline=1, keep_next=True)
    add_style("Heading3", "Título 3", based_on="Normal", next_style="BodyText", size=20, color="17365D", bold=True, before=170, after=80, outline=2, keep_next=True)
    add_style("Small", "Texto pequeno", based_on="Normal", size=16, color="5B6770", after=75)
    add_style("Evidence", "Evidência", based_on="Normal", size=15, color="5B6770", after=55, font="Consolas")
    add_style("Quote", "Citação", based_on="Normal", size=18, color="44546A", italic=True, before=70, after=120)
    return xml_bytes(styles)


def settings_xml() -> bytes:
    settings = ET.Element(qn("w:settings"))
    ET.SubElement(settings, qn("w:zoom"), {qn("w:percent"): "95"})
    ET.SubElement(settings, qn("w:defaultTabStop"), {qn("w:val"): "720"})
    ET.SubElement(settings, qn("w:characterSpacingControl"), {qn("w:val"): "doNotCompress"})
    ET.SubElement(settings, qn("w:updateFields"), {qn("w:val"): "true"})
    ET.SubElement(settings, qn("w:decimalSymbol"), {qn("w:val"): ","})
    ET.SubElement(settings, qn("w:listSeparator"), {qn("w:val"): ";"})
    return xml_bytes(settings)


def header_xml() -> bytes:
    header = ET.Element(qn("w:hdr"))
    p = ET.SubElement(header, qn("w:p"))
    p_pr = ET.SubElement(p, qn("w:pPr"))
    ET.SubElement(p_pr, qn("w:jc"), {qn("w:val"): "right"})
    borders = ET.SubElement(p_pr, qn("w:pBdr"))
    ET.SubElement(borders, qn("w:bottom"), {qn("w:val"): "single", qn("w:sz"): "8", qn("w:color"): "00A6A6", qn("w:space"): "4"})
    DocxBuilder._run(p, f"QAPP  |  RELATÓRIO GERENCIAL E CONTINUIDADE  |  {SNAPSHOT_DATE}", bold=True, color="17365D", size=14, all_caps=True)
    return xml_bytes(header)


def footer_xml() -> bytes:
    footer = ET.Element(qn("w:ftr"))
    p = ET.SubElement(footer, qn("w:p"))
    p_pr = ET.SubElement(p, qn("w:pPr"))
    ET.SubElement(p_pr, qn("w:jc"), {qn("w:val"): "center"})
    DocxBuilder._run(p, "USO INTERNO  •  QAPP  •  Página ", color="6B7880", size=14)
    field_page = ET.SubElement(p, qn("w:fldSimple"), {qn("w:instr"): " PAGE "})
    DocxBuilder._run(field_page, "1", color="6B7880", size=14)
    DocxBuilder._run(p, " de ", color="6B7880", size=14)
    field_pages = ET.SubElement(p, qn("w:fldSimple"), {qn("w:instr"): " NUMPAGES "})
    DocxBuilder._run(field_pages, "1", color="6B7880", size=14)
    return xml_bytes(footer)


def relationships_xml() -> bytes:
    ns = "http://schemas.openxmlformats.org/package/2006/relationships"
    rels = ET.Element("Relationships", xmlns=ns)
    for rel_id, rel_type, target in (
        ("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles", "styles.xml"),
        ("rId2", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings", "settings.xml"),
        ("rId5", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/header", "header1.xml"),
        ("rId6", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer", "footer1.xml"),
    ):
        ET.SubElement(rels, "Relationship", Id=rel_id, Type=rel_type, Target=target)
    return ET.tostring(rels, encoding="utf-8", xml_declaration=True)


def package_relationships_xml() -> bytes:
    ns = "http://schemas.openxmlformats.org/package/2006/relationships"
    rels = ET.Element("Relationships", xmlns=ns)
    ET.SubElement(rels, "Relationship", Id="rId1", Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument", Target="word/document.xml")
    ET.SubElement(rels, "Relationship", Id="rId2", Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties", Target="docProps/core.xml")
    ET.SubElement(rels, "Relationship", Id="rId3", Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties", Target="docProps/app.xml")
    return ET.tostring(rels, encoding="utf-8", xml_declaration=True)


def content_types_xml() -> bytes:
    ns = "http://schemas.openxmlformats.org/package/2006/content-types"
    root = ET.Element("Types", xmlns=ns)
    ET.SubElement(root, "Default", Extension="rels", ContentType="application/vnd.openxmlformats-package.relationships+xml")
    ET.SubElement(root, "Default", Extension="xml", ContentType="application/xml")
    for part, content_type in (
        ("/word/document.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"),
        ("/word/styles.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"),
        ("/word/settings.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"),
        ("/word/header1.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"),
        ("/word/footer1.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"),
        ("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
        ("/docProps/app.xml", "application/vnd.openxmlformats-officedocument.extended-properties+xml"),
    ):
        ET.SubElement(root, "Override", PartName=part, ContentType=content_type)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def core_properties_xml() -> bytes:
    root = ET.Element(f"{{{CP_NS}}}coreProperties")
    ET.SubElement(root, f"{{{DC_NS}}}title").text = "QAPP — Relatório Gerencial, Histórico e Continuidade Operacional"
    ET.SubElement(root, f"{{{DC_NS}}}subject").text = "Consolidação técnica e gerencial do QAPP"
    ET.SubElement(root, f"{{{DC_NS}}}creator").text = "QAPP"
    ET.SubElement(root, f"{{{CP_NS}}}keywords").text = "QAPP; qualidade; continuidade; produtividade; risco operacional"
    ET.SubElement(root, f"{{{DC_NS}}}description").text = "Relatório produzido a partir do workspace, bancos SQLite e logs do QAPP em 31/07/2026."
    created = ET.SubElement(root, f"{{{DCTERMS_NS}}}created", {f"{{{XSI_NS}}}type": "dcterms:W3CDTF"})
    created.text = "2026-07-31T18:00:00Z"
    modified = ET.SubElement(root, f"{{{DCTERMS_NS}}}modified", {f"{{{XSI_NS}}}type": "dcterms:W3CDTF"})
    modified.text = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    ET.SubElement(root, f"{{{CP_NS}}}revision").text = "1"
    return xml_bytes(root)


def app_properties_xml() -> bytes:
    ns = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
    root = ET.Element("Properties", xmlns=ns, **{"xmlns:vt": VT_NS})
    ET.SubElement(root, "Application").text = "QAPP Report Generator"
    ET.SubElement(root, "AppVersion").text = "1.0"
    ET.SubElement(root, "Company").text = ""
    ET.SubElement(root, "DocSecurity").text = "0"
    ET.SubElement(root, "ScaleCrop").text = "false"
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def load_navigation() -> tuple[dict, dict]:
    namespace: dict = {}
    source = (ROOT / "app" / "nav.py").read_text(encoding="utf-8")
    exec(compile(source, "app/nav.py", "exec"), namespace)
    return namespace["SYSTEM_TITLES"], namespace["NAV_CONFIG"]


def fmt_int(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def fmt_float(value: float, digits: int = 1) -> str:
    return f"{value:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def add_cover(doc: DocxBuilder) -> None:
    doc.add_paragraph("", after=780)
    table = ET.SubElement(doc.body, qn("w:tbl"))
    tbl_pr = ET.SubElement(table, qn("w:tblPr"))
    ET.SubElement(tbl_pr, qn("w:tblW"), {qn("w:w"): "100", qn("w:type"): "pct"})
    tr = ET.SubElement(table, qn("w:tr"))
    tr_pr = ET.SubElement(tr, qn("w:trPr"))
    ET.SubElement(tr_pr, qn("w:trHeight"), {qn("w:val"): "3300", qn("w:hRule"): "atLeast"})
    tc = ET.SubElement(tr, qn("w:tc"))
    tc_pr = ET.SubElement(tc, qn("w:tcPr"))
    ET.SubElement(tc_pr, qn("w:shd"), {qn("w:fill"): "17365D", qn("w:val"): "clear"})
    ET.SubElement(tc_pr, qn("w:vAlign"), {qn("w:val"): "center"})
    DocxBuilder._set_cell_margins(tc_pr, top=400, start=460, bottom=400, end=460)
    p0 = ET.SubElement(tc, qn("w:p"))
    p0_pr = ET.SubElement(p0, qn("w:pPr"))
    ET.SubElement(p0_pr, qn("w:spacing"), {qn("w:after"): "130"})
    DocxBuilder._run(p0, "QAPP", bold=True, color="5EE1D3", size=26, all_caps=True)
    p1 = ET.SubElement(tc, qn("w:p"))
    p1_pr = ET.SubElement(p1, qn("w:pPr"))
    ET.SubElement(p1_pr, qn("w:pStyle"), {qn("w:val"): "Title"})
    DocxBuilder._run(p1, "Relatório Gerencial, Histórico de Desenvolvimento e Continuidade Operacional", bold=True, color="FFFFFF", size=44)
    p2 = ET.SubElement(tc, qn("w:p"))
    p2_pr = ET.SubElement(p2, qn("w:pPr"))
    ET.SubElement(p2_pr, qn("w:pStyle"), {qn("w:val"): "Subtitle"})
    DocxBuilder._run(p2, "Escopo consolidado do sistema, uso, evolução, resultados mensuráveis e risco de descontinuidade", color="D9EAF2", size=24)

    doc.add_paragraph("", after=360)
    doc.add_table(
        ["Referência", "Informação"],
        [
            ["Data-base", SNAPSHOT_DATE],
            ["Período técnico evidenciado", "28/10/2025 a 31/07/2026"],
            ["Fonte", "Workspace C:\\QAPP, bancos SQLite ativos, logs e documentação interna"],
            ["Classificação", "Uso interno"],
            ["Versão do relatório", "1.0"],
        ],
        widths=[2400, 7200],
        first_col_bold=True,
        font_size=18,
        zebra=False,
    )
    doc.add_paragraph(
        "Este relatório separa fatos confirmados, inferências técnicas e lacunas documentais. Não substitui termo de abertura, aprovação formal, apontamento de horas ou estudo financeiro auditado.",
        style="Small",
        italic=True,
        align="center",
        before=200,
        after=0,
    )
    doc.add_page_break()


def add_executive_summary(doc: DocxBuilder) -> None:
    doc.add_heading("1. Sumário executivo", 1)
    doc.add_paragraph(
        "O QAPP é uma plataforma web interna que centraliza operações de Qualidade e áreas parceiras. Na data-base analisada, o sistema já apresentava escala operacional relevante, cobertura funcional ampla e dependência material de manutenção técnica contínua.",
        style="BodyText",
    )
    doc.add_metric_grid([
        ("Início técnico considerado", "28/10/2025"),
        ("Usuários cadastrados", "129"),
        ("Sistemas/módulos no menu", "15"),
        ("Páginas de navegação", "92"),
        ("Rotas declaradas", "501"),
        ("URLs únicas", "479"),
        ("Registros técnicos", "804.122"),
        ("Solicitações de suporte", "33"),
        ("Dias com atividade em fontes", "67"),
        ("Proxy técnico de desenvolvimento", "176,4 h"),
        ("Arquivos-fonte analisados", "318"),
        ("Linhas de fonte/documentação", "121.398"),
    ])
    doc.add_callout(
        "Conclusão gerencial",
        "O QAPP deve ser tratado como ativo operacional de criticidade alta. O risco global de continuidade é ALTO/CRÍTICO se a manutenção deixar de existir sem transição, porque o sistema sustenta cadastros, estoques, qualidade, relatórios, acessos e sincronizações, enquanto o workspace não contém histórico Git utilizável e o conhecimento técnico está pouco formalizado.",
        kind="risk",
    )
    doc.add_heading("1.1 Principais conclusões", 2)
    conclusions = [
        "A adoção comprovada alcança 129 usuários: 119 de Qualidade QA, 8 de Logística e 2 de Trim Shop.",
        "As bases efetivamente utilizadas somam 804.122 linhas; 736.909 estão no domínio Banco de Dados, 54.607 no SQE e 3.294 em uma base de Nacionais situada fora do workspace.",
        "O sistema registra 168.740 peças de retrabalho, 99.626 peças inspecionadas e 5.334.156 peças em controles amostrais no período disponível.",
        "Há 33 solicitações estruturadas de suporte de senha, todas tratadas, e 37 pendências operacionais do SQE, das quais 31 estavam fechadas.",
        "Não foi localizado documento formal de solicitação/aprovação do projeto, lista de treinamentos ministrados, controle auditável de horas, changelog ou estudo de ROI.",
        "Os mecanismos de sincronização, deduplicação, validação, sequenciamento, controle de acesso e backups pré-intervenção sustentam ganhos qualitativos de produtividade e redução de risco de erro; o valor monetário realizado não pode ser confirmado sem linha de base.",
    ]
    for item in conclusions:
        doc.add_bullet(item)


def add_scope_method(doc: DocxBuilder) -> None:
    doc.add_heading("2. Escopo, fontes e nível de confiança", 1, page_break=True)
    doc.add_paragraph(
        "A análise foi feita em modo de leitura sobre o snapshot local do QAPP. Nomes, matrículas, endereços de rede e textos livres de solicitações não foram reproduzidos; os resultados de usuários e suporte são apresentados apenas de forma agregada.",
        style="BodyText",
    )
    doc.add_table(
        ["Classificação", "Uso no relatório", "Exemplos"],
        [
            ["Confirmado", "Existe evidência direta no código, banco, log ou arquivo.", "Contagem de usuários, páginas, rotas, tabelas, solicitações e backups."],
            ["Inferido", "Conclusão técnica plausível, explicitamente marcada como inferência.", "Data inicial, processo manual anterior, ganhos qualitativos e horas-proxy."],
            ["Não localizado", "O workspace não contém prova suficiente.", "Aprovação formal do projeto, treinamentos ministrados, horas oficiais e economia em R$."],
        ],
        widths=[1750, 3600, 4250],
        first_col_bold=True,
        font_size=17,
    )
    doc.add_heading("2.1 Fontes analisadas", 2)
    for item in (
        "Código Python/Flask, templates Jinja, JavaScript, CSS, testes e configuração de navegação.",
        "Bancos SQLite atuais em dbfiles/<domínio>/app.db, acessados em modo somente leitura.",
        "README.md, README_tabelas.md, documentação UML e memória técnica interna.",
        "Logs de produção e nomes/datas de backups preservados antes de intervenções.",
        "Arquivos operacionais de instrução e vídeo armazenados no módulo SQE.",
    ):
        doc.add_bullet(item)
    doc.add_callout(
        "Limitação central",
        "A pasta C:\\QAPP\\.git existe, mas está vazia. Não há commits, autores, branches, tags, releases ou mensagens de alteração. Por isso, datas e horas não podem ser tratadas como dados de versionamento auditáveis.",
        kind="warning",
    )


def add_start_and_approval(doc: DocxBuilder) -> None:
    doc.add_heading("3. Data de início do projeto", 1)
    doc.add_table(
        ["Marco", "Data", "Leitura"],
        [
            ["Artefatos visuais de apoio", "23/09/2025", "Primeiras imagens de marcas no diretório; insuficientes, isoladamente, para provar início do desenvolvimento."],
            ["Primeiros artefatos funcionais", "28/10/2025", "Templates operacionais e base local já existentes; marco técnico adotado neste relatório."],
            ["Primeiros módulos Python preservados", "29/10/2025", "Rotas de SQE, Logística, Banco de Dados, FQE, Dashboards e outros módulos."],
            ["Última atividade da data-base", "31/07/2026", "Fontes e bancos modificados no próprio dia da análise."],
        ],
        widths=[2450, 1550, 5600],
        first_col_bold=True,
        font_size=17,
    )
    doc.add_callout(
        "Data considerada: 28/10/2025",
        "É a primeira data em que há evidência funcional consistente. A data real de concepção ou autorização pode ser anterior e deverá ser confirmada com e-mails, tickets, atas, arquivos pessoais ou o repositório original.",
        kind="info",
    )

    doc.add_heading("4. Solicitação ou aprovação da liderança", 1)
    doc.add_paragraph(
        "Não foi localizado, dentro do workspace, termo de abertura, e-mail, ticket, ata, ordem de serviço ou aceite formal autorizando o desenvolvimento do QAPP. A ausência dessa evidência não significa que a aprovação não ocorreu; significa apenas que ela não está preservada na cópia analisada.",
        style="BodyText",
    )
    doc.add_heading("4.1 Evidências de governança operacional", 2)
    for item in (
        "14 contas possuem nível de Liderança ou Alta Liderança (12 + 2).",
        "O modelo de acesso permite que perfis privilegiados aprovem ou tratem solicitações internas de redefinição de senha.",
        "As 33 solicitações estruturadas de senha estavam tratadas na data-base.",
        "Uma planilha de instrução possui campos de aprovação de Engenharia Industrial e responsável da área, mas esses campos estavam sem assinatura/data; não comprova aprovação do projeto.",
    ):
        doc.add_bullet(item)
    doc.add_table(
        ["Campo de formalização", "Situação no workspace", "Ação recomendada"],
        [
            ["Solicitante/patrocinador", "Não localizado", "Identificar liderança demandante e área proprietária."],
            ["Data e escopo aprovados", "Não localizado", "Registrar termo de aceite retroativo com escopo atual."],
            ["Responsável pelo produto", "Não formalizado", "Nomear owner de negócio e substituto."],
            ["Responsável técnico", "Manutenção concentrada", "Formalizar titular, backup e capacidade mínima."],
            ["Critérios de aceite", "Não localizados", "Definir disponibilidade, integridade, segurança e SLA."],
        ],
        widths=[2700, 2750, 4150],
        first_col_bold=True,
        font_size=17,
    )


def add_users(doc: DocxBuilder) -> None:
    doc.add_heading("5. Departamentos e usuários atendidos", 1, page_break=True)
    doc.add_heading("5.1 Usuários comprovados na base", 2)
    doc.add_table(
        ["Setor cadastrado", "Usuários", "% da base"],
        [
            ["Qualidade QA", "119", "92,2%"],
            ["Logística", "8", "6,2%"],
            ["Trim Shop", "2", "1,6%"],
            ["Total", "129", "100,0%"],
        ],
        widths=[5200, 2200, 2200],
        first_col_bold=True,
        font_size=18,
    )
    doc.add_paragraph(
        "Além dos 129 perfis funcionais completos, a tabela de autenticação contém 140 contas. Onze contas administrativas/técnicas não possuem correspondência direta na tabela funcional e, por isso, não foram somadas como usuários atendidos por setor.",
        style="Small",
    )
    doc.add_heading("5.2 Distribuição por nível de acesso", 2)
    doc.add_table(
        ["Nível", "Quantidade", "Nível", "Quantidade"],
        [
            ["Básico", "81", "Avançado", "14"],
            ["Liderança", "12", "Assistência", "9"],
            ["Operação", "8", "Administrador", "2"],
            ["Alta Liderança", "2", "Não informado", "1"],
        ],
        widths=[2600, 2200, 2600, 2200],
        first_col_bold=True,
        font_size=17,
    )
    doc.add_heading("5.3 Áreas cobertas funcionalmente", 2)
    doc.add_paragraph(
        "Além dos três setores comprovados na fotografia atual de usuários, o catálogo e os módulos do QAPP contemplam as seguintes áreas. A presença de módulo não significa, por si só, que exista usuário ativo daquela área na data-base.",
        style="BodyText",
    )
    for area in (
        "Qualidade/SQE e Qualidade QC/SVG",
        "Logística e Logística Internacional",
        "FQE e operações de veículos/peças importadas",
        "Financeiro e custos de não qualidade",
        "Administrativo e gestão de insumos",
        "Body Shop, Paint Shop e Trim Shop",
        "FAI/PDI, Engenharia, Manutenção e Fornecedores",
        "Banco de Dados, Nacionais, Salvage, Small Parts e gestão de usuários",
    ):
        doc.add_bullet(area)
    doc.add_callout(
        "Evidência complementar de uso",
        "O log de servidor contém 38.194 requisições HTTP registradas em linhas de alerta entre 26/06 e 31/07/2026. Esse número não é um contador completo de acessos e endereços de cliente não devem ser confundidos com pessoas, mas confirma operação contínua do sistema.",
        kind="info",
    )


def add_modules(doc: DocxBuilder, system_titles: dict, nav_config: dict) -> None:
    doc.add_heading("6. Módulos e páginas desenvolvidos", 1, page_break=True)
    doc.add_paragraph(
        "A configuração central de navegação contém 15 sistemas, 32 grupos de menu e 92 páginas visíveis. O código possui 501 declarações de rota, correspondendo a 479 URLs únicas, porque APIs, downloads, uploads, consultas e ações auxiliares não aparecem como páginas no menu.",
        style="BodyText",
    )
    overview_rows = []
    for key, sections in nav_config.items():
        pages = sum(len(section.get("items", [])) for section in sections)
        overview_rows.append([system_titles.get(key, key), str(len(sections)), str(pages)])
    doc.add_table(
        ["Sistema/módulo", "Grupos de menu", "Páginas"],
        overview_rows,
        widths=[6000, 1900, 1700],
        first_col_bold=True,
        font_size=17,
    )
    doc.add_heading("6.1 Inventário de páginas por módulo", 2)
    for key, sections in nav_config.items():
        title = system_titles.get(key, key)
        pages = sum(len(section.get("items", [])) for section in sections)
        doc.add_heading(f"{title} — {pages} página(s)", 3)
        if not sections:
            doc.add_bullet("Estrutura de módulo/página inicial existente, sem itens adicionais no menu central analisado.")
            continue
        for section in sections:
            item_names = [str(item.get("text", "")).strip() for item in section.get("items", [])]
            if item_names:
                doc.add_bullet(f"{section.get('title', 'Geral')}: " + "; ".join(item_names) + ".")
    doc.add_heading("6.2 Serviços transversais", 2)
    for item in (
        "Autenticação, sessão, perfil, presença on-line e redefinição de senha.",
        "Controle de acesso por sistema, menu e página, com permissões de visualizar e interagir.",
        "Notificações, dashboards, API de BI, importação/exportação XLSX, ZIP e evidências multimídia.",
        "Persistência SQLite por domínio, inicialização/migração de schema e sincronizações entre bases.",
        "Execução Flask para desenvolvimento, Waitress para produção e instalação offline por wheelhouse.",
    ):
        doc.add_bullet(item)


def add_processes(doc: DocxBuilder) -> None:
    doc.add_heading("7. Processos substituídos ou digitalizados", 1, page_break=True)
    doc.add_paragraph(
        "Não existe inventário formal de processo “antes versus depois”. A tabela abaixo combina substituições explicitamente documentadas com inferências sustentadas pelas funções implementadas. Onde o processo anterior não está documentado, a classificação é indicada como inferência.",
        style="BodyText",
    )
    rows = [
        ["Controle de atividades legado", "Rota/arquivo legado substituído pelo fluxo atual de Controle de Atividades e dashboards.", "Confirmado"],
        ["Exportação CSV legada", "Fluxo de exportação padronizado em XLSX.", "Confirmado"],
        ["Manutenção separada de Master e jobs", "Atualização central da Master com sincronização automática dos jobs de veículos; reconstrução após importação.", "Confirmado"],
        ["Reclamações/BQRs dispersos", "Cadastro por ID, pendências, enviados, cancelamento, evidências, relatórios e histórico em fluxo único.", "Inferido"],
        ["Planilhas de estoque/galpão", "Entradas, coleta, endereçamento, etiquetas, estoque, saídas e retorno com rastreabilidade.", "Inferido"],
        ["Registros manuais de inspeção/retrabalho", "Lançamentos padronizados, takt time, arquivo, amostrais, dashboards e exportação.", "Inferido"],
        ["Pedidos e estoque CBU separados", "Solicitação de peças, pedidos, entrada, saída, movimentação, endereçamento e consulta FQE.", "Inferido"],
        ["Consolidação manual de indicadores", "Dashboards de estoque, atividades, melhorias, relatórios, impacto de manufatura e parada de linha.", "Inferido"],
        ["Suporte de senha informal", "Fila com protocolo, motivo, decisão, link ou reset padrão e registro de tratamento.", "Confirmado no fluxo atual"],
        ["Cálculos financeiros em planilha", "Custos de retrabalho/inspeção, cotação e custom clearance com agrupamento por claim/debit note.", "Inferido"],
    ]
    doc.add_table(
        ["Processo anterior", "Processo no QAPP", "Confiança"],
        rows,
        widths=[2700, 5200, 1600],
        first_col_bold=True,
        font_size=16,
    )


def add_hours(doc: DocxBuilder) -> None:
    doc.add_heading("8. Horas dedicadas ao desenvolvimento", 1)
    doc.add_callout(
        "Horas oficiais: não disponíveis",
        "Não há apontamento de horas, timesheet, changelog ou histórico Git. Portanto, o total efetivamente dedicado não pode ser certificado a partir do workspace.",
        kind="warning",
    )
    doc.add_heading("8.1 Proxy técnico calculado", 2)
    doc.add_table(
        ["Indicador", "Resultado"],
        [
            ["Período observado", "28/10/2025 a 31/07/2026"],
            ["Dias distintos com alteração em fontes", "67"],
            ["Arquivos-fonte considerados", "318"],
            ["Linhas consideradas", "121.398"],
            ["Janela acumulada estimada", "176,4 horas"],
        ],
        widths=[4800, 4800],
        first_col_bold=True,
        font_size=18,
    )
    doc.add_paragraph(
        "Método: para cada data com alteração em arquivos Python, JavaScript, HTML, CSS ou Markdown, foi considerada a janela entre o primeiro e o último horário de modificação, acrescida de um piso de 0,5 hora por data e limitada a 12 horas/dia. Arquivos gerados, minificados, dependências e binários foram excluídos.",
        style="BodyText",
    )
    doc.add_callout(
        "Como interpretar 176,4 h",
        "O valor é um proxy conservador de atividade visível em arquivos, não uma folha de horas. Ele pode subestimar análise, reuniões, testes, suporte, trabalho em um único arquivo e atividades fora do diretório; também pode ser afetado por cópias que preservam data de modificação. Use-o como referência técnica mínima, nunca como valor de faturamento ou folha de pagamento.",
        kind="info",
    )


def add_updates(doc: DocxBuilder) -> None:
    doc.add_heading("9. Correções e atualizações realizadas", 1, page_break=True)
    doc.add_paragraph(
        "Sem Git e sem CHANGELOG, a cronologia abaixo foi reconstruída por backups, versões em assets, logs e datas de modificação. As datas indicam evidência técnica, não necessariamente uma publicação formal.",
        style="BodyText",
    )
    rows = [
        ["Mar–jul/2026", "Fluxo interno de redefinição de senha com aprovação/tratamento e protocolos; 33 solicitações processadas."],
        ["17/06/2026", "Inclusão de instrução de trabalho e vídeo operacional no módulo SQE."],
        ["02/07/2026", "Backup anterior à migração de dados legados Chery no SQE."],
        ["03/07/2026", "Backup anterior à sincronização de atividades e atualização do fluxo de lançamentos."],
        ["16/07/2026", "Backup anterior à deduplicação da base Banco de Dados."],
        ["17/07/2026", "Backup anterior à deduplicação de registros de parada de linha."],
        ["20–24/07/2026", "Evolução de acessos globais, tabelas por modelo, dashboards, temas e acessibilidade."],
        ["28/07/2026", "Ajustes em Job/Master, DMS Fornecedores, entradas de galpão e lista mestra de Logística; correção de identificação SQL para tabelas com hífen após erros observados em log."],
        ["29/07/2026", "Atualizações em dashboards, estoque SQE, custos de retrabalho/inspeção e interface de reclamações."],
        ["31/07/2026", "Atualizações em movimentação/reendereçamento de estoque CBU, custos de custom clearance e saídas do galpão SQE."],
    ]
    doc.add_table(
        ["Data/período", "Correção ou atualização evidenciada"],
        rows,
        widths=[2000, 7600],
        first_col_bold=True,
        font_size=17,
    )
    doc.add_heading("9.1 Controles de qualidade de dados identificados", 2)
    for item in (
        "Deduplicação e índice único no impacto de manufatura.",
        "Bloqueio de lançamentos duplicados em retrabalho e inspeção.",
        "Migração de nomenclatura de setores e backfill de registros legados.",
        "Sequenciamento atômico de identificadores BQR e compatibilidade com rotas antigas.",
        "Sincronização Master → jobs e estoque → movimentações/saídas.",
        "Backups preservados antes de intervenções de migração e deduplicação.",
    ):
        doc.add_bullet(item)


def add_support_training(doc: DocxBuilder) -> None:
    doc.add_heading("10. Mensagens solicitando suporte", 1)
    doc.add_heading("10.1 Suporte técnico estruturado — redefinição de senha", 2)
    doc.add_metric_grid([
        ("Solicitações", "33"),
        ("Solicitantes distintos", "23"),
        ("Período", "17/03 a 25/07/2026"),
        ("Qualidade", "31 solicitações"),
        ("Logística", "2 solicitações"),
        ("Pendentes", "0"),
    ])
    doc.add_table(
        ["Situação final", "Quantidade"],
        [
            ["Concluído", "15"],
            ["Resetado pelo fluxo padrão", "12"],
            ["Link gerado", "6"],
            ["Total", "33"],
        ],
        widths=[6500, 3100],
        first_col_bold=True,
        font_size=18,
    )
    doc.add_paragraph(
        "Todos os 33 registros possuíam motivo preenchido. O conteúdo textual, nomes e matrículas foram omitidos por privacidade. Existem ainda 21 tokens de redefinição gerados na base, que são artefatos do atendimento e não devem ser somados como novas solicitações.",
        style="BodyText",
    )
    doc.add_heading("10.2 Solicitações de correção operacional", 2)
    doc.add_paragraph(
        "A tabela pendencias_sqe contém 37 pendências ligadas ao processo de reclamações: 35 possuem comentário, 31 estavam fechadas e 6 abertas, no intervalo de 11/03 a 30/07/2026. São demandas operacionais, não chamados técnicos do QAPP, mas demonstram que o sistema também organiza correções do processo de negócio.",
        style="BodyText",
    )
    doc.add_callout(
        "Lacuna",
        "Não foram localizados e-mails, tickets de service desk ou exportações de WhatsApp/Teams relativos a suporte técnico. Assim, a demanda real pode ser maior que os 33 registros estruturados.",
        kind="warning",
    )

    doc.add_heading("11. Treinamentos ministrados", 1)
    doc.add_paragraph(
        "Nenhum treinamento formal ministrado pode ser comprovado pelo workspace: não há agenda, lista de presença, ata, gravação de aula, certificado, instrutor, carga horária ou quantidade de turmas/participantes.",
        style="BodyText",
    )
    doc.add_heading("11.1 Materiais de capacitação disponíveis", 2)
    doc.add_table(
        ["Material", "Quantidade", "Data evidenciada", "Observação"],
        [
            ["Instrução de trabalho em planilha", "1", "17/06/2026", "Padroniza etapas, prevenção de danos, inspeção final, rastreabilidade e riscos."],
            ["Vídeo operacional de reparo", "1", "17/06/2026", "Material associado à mesma atividade operacional."],
        ],
        widths=[2800, 1300, 1800, 3700],
        first_col_bold=True,
        font_size=16,
    )
    doc.add_callout(
        "Interpretação correta",
        "A existência de material de instrução comprova suporte à padronização, mas não comprova que um treinamento tenha sido ministrado. Para fins de auditoria, o número de treinamentos comprováveis nesta cópia é zero.",
        kind="info",
    )


def add_records(doc: DocxBuilder) -> None:
    doc.add_heading("12. Quantidade de registros administrados", 1, page_break=True)
    total = 804_122
    domain_counts = [
        ("Banco de Dados", 736_909),
        ("SQE", 54_607),
        ("FQE", 7_086),
        ("Nacionais — base externa ao workspace", 3_294),
        ("Logística", 1_365),
        ("Core/usuários/acessos", 855),
        ("Financeiro", 5),
        ("Body Shop", 1),
        ("Salvage", 0),
    ]
    rows = []
    for name, count in domain_counts:
        percentage = count / total * 100 if total else 0
        rows.append([name, fmt_int(count), f"{fmt_float(percentage, 3)}%"])
    rows.append(["Total geral bruto", fmt_int(total), "100,000%"])
    doc.add_table(
        ["Domínio", "Linhas", "% do total"],
        rows,
        widths=[5400, 2200, 2000],
        first_col_bold=True,
        font_size=18,
    )
    doc.add_callout(
        "Cuidado com o total",
        "804.122 é uma contagem técnica bruta de linhas nas tabelas efetivamente utilizadas. Inclui dados operacionais, catálogos, arquivos, auditoria, tabelas Master/jobs, históricos e possíveis representações duplicadas do mesmo objeto de negócio. Não equivale a 804.122 ocorrências únicas. Desse total, 800.828 linhas estão nos bancos do workspace e 3.294 na base C:\\dbfiles\\nacionais\\app.db usada pelas rotas de Nacionais.",
        kind="warning",
    )
    doc.add_heading("12.1 Principais volumes", 2)
    doc.add_table(
        ["Conjunto", "Volume", "Leitura"],
        [
            ["Dados de impacto de manufatura", "700.058", "Body, FAI, Paint, PDI, FA e estruturas Master/Map."],
            ["Master de peças/jobs", "16.686", "Tabela central, além das tabelas job_* sincronizadas."],
            ["Arquivo de reclamações SQE", "30.526", "Histórico id_ckd_arquivo."],
            ["Reclamações SQE atuais", "2.267", "Registros ativos id_ckd."],
            ["Inspeções", "6.673", "Lançamentos de inspeção."],
            ["Retrabalhos", "5.170", "Lançamentos de retrabalho."],
            ["Amostrais", "1.424", "Atividades de controle amostral."],
            ["Estoque de galpão SQE", "1.850", "Linhas de estoque rastreadas."],
            ["Saídas de galpão SQE", "1.000", "Movimentações de saída."],
            ["Relatórios SQE", "1.864", "Status e acompanhamento."],
            ["IDs de Logística", "590", "Reclamações/identificadores de Logística."],
            ["Usuários", "129", "Perfis operacionais na tabela principal."],
            ["Nacionais", "3.294", "2.799 RNC/AQ, 332 triagens, 162 itens Job Nacionais e 1 auxiliar, na base externa ao workspace."],
        ],
        widths=[3500, 1700, 4400],
        first_col_bold=True,
        font_size=16,
    )
    doc.add_heading("12.2 Arquivos operacionais administrados fora dos bancos", 2)
    doc.add_table(
        ["Local/conjunto", "Volume", "Observação"],
        [
            ["D:\\Evidências\\SQE", "34.938 arquivos / 16,3 GB", "Evidências de reposição, melhoria e subpartes, distribuídas em pastas operacionais."],
            ["D:\\Cadastros\\Componente", "15 arquivos", "Imagens/cadastros de componentes usados pelo fluxo de subpartes."],
            ["Atividades operacionais no workspace", "2 arquivos", "Uma instrução de trabalho e um vídeo operacional."],
        ],
        widths=[3000, 2400, 4200],
        first_col_bold=True,
        font_size=16,
    )


def add_productivity(doc: DocxBuilder) -> None:
    doc.add_heading("13. Ganhos de produtividade, redução de erros e economia", 1)
    doc.add_heading("13.1 Indicadores operacionais atualmente mensuráveis", 2)
    doc.add_table(
        ["Processo", "Registros", "Peças", "Horas calculadas", "Indicador atual"],
        [
            ["Retrabalho", "5.170", "168.740", "9.262,11", "≈ 18,2 peças/h"],
            ["Inspeção", "6.673", "99.626", "1.426,59", "≈ 69,8 peças/h; 7,335% NG"],
            ["Amostrais", "1.424", "5.334.156", "n/d", "2.060 NG; 0,039%"],
        ],
        widths=[1800, 1400, 1900, 2000, 2500],
        first_col_bold=True,
        font_size=16,
    )
    doc.add_paragraph(
        "Os dados acima cobrem 01/04 a 31/07/2026. As horas de retrabalho/inspeção são calculadas pelo próprio modelo de quantidade × tempo cadastrado; são horas operacionais, não horas de desenvolvimento. Os colaboradores distintos por conjunto foram 74 em retrabalho, 71 em inspeção e 59 em amostrais, com sobreposição possível.",
        style="Small",
    )
    doc.add_heading("13.2 Ganhos sustentados por evidência funcional", 2)
    benefits = [
        ["Produtividade", "Centralização, pesquisa, filtros, dashboards e exportações reduzem consolidação manual e tornam volume/peças por hora visíveis.", "Qualitativo; sem tempo antes/depois."],
        ["Redução de retrabalho administrativo", "Sincronização Master → jobs e estoque → movimentações evita recadastro em múltiplas tabelas.", "Qualitativo; automação confirmada."],
        ["Redução de duplicidade", "Deduplicação, índice único e bloqueio de lançamento repetido.", "Mecanismo confirmado; taxa de erro anterior não disponível."],
        ["Rastreabilidade", "IDs sequenciais, usuário, data, status, arquivo, evidências e auditoria.", "Confirmado no schema e nas rotas."],
        ["Padronização", "Instrução de trabalho, formulários, validações e permissões por perfil.", "Confirmado; efeito financeiro não medido."],
        ["Velocidade de suporte", "Fila de senha com decisão rastreável; 33 solicitações tratadas.", "Volume confirmado; SLA não medido."],
    ]
    doc.add_table(
        ["Dimensão", "Mecanismo do QAPP", "Medição disponível"],
        benefits,
        widths=[2000, 4800, 2800],
        first_col_bold=True,
        font_size=16,
    )
    doc.add_heading("13.3 Economia", 2)
    doc.add_callout(
        "Economia monetária realizada: não quantificável com a evidência atual",
        "Não há baseline anterior ao QAPP, tempo médio antes/depois, custo-hora carregado, custo de erro/retrabalho evitado, custo de infraestrutura ou série histórica de incidentes. Atribuir um valor em reais seria especulativo.",
        kind="warning",
    )
    doc.add_paragraph("Modelo recomendado para apuração:", style="BodyText", bold=True, color="17365D")
    doc.add_paragraph(
        "Economia anual = (transações/ano × minutos poupados por transação ÷ 60 × custo-hora carregado) + custo de erros evitados + custo de incidentes evitados − custo anual de operação/manutenção do QAPP.",
        style="Quote",
        left=360,
    )
    doc.add_table(
        ["Dado necessário", "Como coletar"],
        [
            ["Tempo antes/depois por processo", "Cronometrar amostras de reclamação, estoque, inspeção, relatório e suporte."],
            ["Erros/duplicidades antes/depois", "Definir regra de erro e contar ocorrências por mês."],
            ["Custo-hora carregado", "Obter com RH/Controladoria por perfil."],
            ["Custos evitados", "Relacionar falhas, retrabalho, parada e perda de rastreabilidade."],
            ["Custo do QAPP", "Somar desenvolvimento, manutenção, infraestrutura, backup e suporte."],
        ],
        widths=[3800, 5800],
        first_col_bold=True,
        font_size=17,
    )


def add_risks(doc: DocxBuilder) -> None:
    doc.add_heading("14. Riscos operacionais caso a manutenção deixe de existir", 1, page_break=True)
    doc.add_callout(
        "Classificação global: ALTO/CRÍTICO",
        "O sistema pode continuar operando por algum tempo sem alterações, mas qualquer incidente, mudança de modelo, ajuste de permissão, correção de dados ou evolução regulatória/processual passará a depender de conhecimento não transferido. A severidade aumenta porque o QAPP administra dados produtivos e fluxos de várias áreas.",
        kind="risk",
    )
    risk_rows = [
        ["Conhecimento concentrado", "Alta", "Crítico", "Impossibilidade de diagnosticar regras, migrações, integrações e exceções; retorno a controles paralelos."],
        ["Ausência de histórico Git", "Alta", "Crítico", "Sem rastreio de autoria/versão, rollback confiável, comparação de mudanças ou recuperação de código anterior."],
        ["Integridade dos bancos SQLite", "Média", "Alto", "Corrupção, conflito de escrita, divergência entre domínios e perda de sincronização Master/jobs/estoque."],
        ["Caminhos de dados fragmentados", "Alta", "Crítico", "Nacionais resolve para C:\\dbfiles e evidências dependem de D:\\; mudança de máquina/unidade pode ocultar 3.294 linhas e 34.938 arquivos."],
        ["Backup e restauração", "Média", "Crítico", "Existem backups pontuais, mas não foi comprovado processo automatizado, retenção, cópia externa ou teste de restauração."],
        ["Segurança e acessos", "Média", "Alto", "Segredos/credenciais padrão e permissões podem ficar desatualizados; desligamentos e trocas de perfil podem atrasar."],
        ["Disponibilidade do servidor", "Média", "Alto", "Falhas de Windows, Waitress, dependências offline, caminhos locais e monitor de execução podem interromper o acesso."],
        ["Suporte aos usuários", "Alta", "Médio/alto", "Solicitações de senha, cadastros e permissões acumulam; 129 usuários ficam sem ponto técnico de escalonamento."],
        ["Qualidade e relatórios", "Média", "Alto", "Dashboards, relatórios, evidências, etiquetas e exportações deixam de acompanhar mudanças de processo/dados."],
        ["Cobertura de testes", "Alta", "Alto", "Apenas 3 arquivos de teste automatizado cobrem uma aplicação com centenas de rotas; regressões podem passar despercebidas."],
        ["Governança/auditoria", "Alta", "Alto", "Falta de aprovação, horas, treinamento, release notes e ROI dificulta prestação de contas e continuidade formal."],
    ]
    doc.add_table(
        ["Risco", "Probabilidade", "Impacto", "Consequência provável"],
        risk_rows,
        widths=[2400, 1450, 1450, 4300],
        first_col_bold=True,
        font_size=15,
    )
    doc.add_heading("14.1 Efeito por horizonte", 2)
    doc.add_table(
        ["Horizonte", "Efeitos esperados sem mantenedor"],
        [
            ["Imediato", "Sem tratamento de acessos/incidentes, correções de dados e dúvidas operacionais; aumento de controles paralelos."],
            ["1–3 meses", "Modelos, peças, regras, relatórios e permissões divergem da operação; filas e inconsistências crescem."],
            ["3–12 meses", "Risco maior de indisponibilidade prolongada, perda de rastreabilidade, vulnerabilidades e dificuldade de restaurar ou migrar."],
            ["Em incidente crítico", "Tempo de recuperação imprevisível por ausência de histórico Git, runbook, owner formal e restauração comprovada."],
        ],
        widths=[2200, 7400],
        first_col_bold=True,
        font_size=17,
    )


def add_continuity(doc: DocxBuilder) -> None:
    doc.add_heading("15. Plano recomendado de continuidade", 1)
    doc.add_heading("15.1 Ações imediatas — até 5 dias úteis", 2)
    immediate = [
        "Criar ou recuperar o repositório Git original, registrar baseline e proteger branches principais.",
        "Gerar backup íntegro de código, bancos e evidências; copiar para destino corporativo controlado e testar abertura.",
        "Nomear owner de negócio, responsável técnico e pelo menos dois substitutos com tempo formal alocado.",
        "Inventariar e rotacionar segredos, remover credenciais padrão do código e revisar contas privilegiadas.",
        "Congelar mudanças de alto risco até existir rollback e registro de alteração.",
    ]
    for index, item in enumerate(immediate, 1):
        doc.add_numbered(index, item)
    doc.add_heading("15.2 Ações em 30 dias", 2)
    thirty = [
        "Criar runbook de instalação, inicialização, parada, diagnóstico, backup, restauração e incidentes.",
        "Documentar mapa de bancos/tabelas, owners de dados, integrações, caminhos de arquivos e migrações.",
        "Implantar backup automatizado com retenção, cópia externa, verificação e teste mensal de restauração.",
        "Centralizar solicitações de suporte e medir volume, prioridade, tempo de resposta e tempo de solução.",
        "Realizar treinamento formal de operação e manutenção, com lista de presença e material versionado.",
    ]
    for index, item in enumerate(thirty, 1):
        doc.add_numbered(index, item)
    doc.add_heading("15.3 Ações em 60–90 dias", 2)
    later = [
        "Estabelecer pipeline de testes e publicação, ambiente de homologação e checklist de release.",
        "Ampliar testes de fluxos críticos, permissões, importação/exportação, sincronização e recuperação de banco.",
        "Monitorar disponibilidade, erros, fila do servidor, espaço em disco, integridade e crescimento das bases.",
        "Definir indicadores antes/depois para produtividade, erro e custo; publicar ROI com metodologia validada.",
        "Avaliar arquitetura de dados e concorrência conforme volume/criticidade, incluindo migração futura se necessária.",
    ]
    for index, item in enumerate(later, 1):
        doc.add_numbered(index, item)
    doc.add_callout(
        "Critério mínimo de transição",
        "A saída do mantenedor só deve ser considerada segura após: repositório recuperável, backup restaurado em teste, dois substitutos treinados, runbook aprovado, segredos rotacionados, lista de owners e fila de suporte transferida.",
        kind="success",
    )


def add_closing_and_evidence(doc: DocxBuilder) -> None:
    doc.add_heading("16. Conclusão", 1)
    doc.add_paragraph(
        "O QAPP evoluiu, em menos de um ano técnico evidenciado, para uma aplicação interna abrangente, com 92 páginas de navegação, 479 URLs, 129 usuários, 804.122 linhas administradas e 34.938 arquivos de evidência externos. Ele centraliza processos relevantes de qualidade, logística, estoques, reclamações, inspeção, retrabalho, relatórios, acessos e dados de manufatura.",
        style="BodyText",
    )
    doc.add_paragraph(
        "O valor operacional é claro pelo volume e pela amplitude de uso. O valor financeiro e os ganhos antes/depois, contudo, ainda precisam ser medidos. A prioridade gerencial mais importante é reduzir o risco de pessoa-chave: formalizar patrocínio e ownership, recuperar versionamento, testar restauração, documentar operação e capacitar substitutos.",
        style="BodyText",
    )
    doc.add_callout(
        "Decisão recomendada",
        "Manter o QAPP como ativo corporativo com manutenção formal, continuidade planejada e indicadores de benefício. Descontinuar a manutenção sem transição expõe a operação a risco alto de indisponibilidade, inconsistência de dados, perda de rastreabilidade e retorno a controles manuais.",
        kind="success",
    )

    doc.add_heading("Apêndice A — Matriz de evidências", 1, page_break=True)
    evidence_rows = [
        ["Escopo/arquitetura", "README.md; documentation/qapp-uml-sistema.md; memory/agent-memory.md"],
        ["Módulos/páginas", "app/nav.py; templates/; app/routes/"],
        ["Usuários e acessos", "dbfiles/core/app.db: usuarios, usuario_acessos, nivel_acessos; app/routes/usuarios/"],
        ["Suporte", "dbfiles/core/app.db: password_reset_requests, password_resets; templates/forgot.html"],
        ["Pendências operacionais", "dbfiles/sqe/app.db: pendencias_sqe"],
        ["Volumes SQE", "dbfiles/sqe/app.db: tabelas operacionais, reclamações, estoque e relatórios"],
        ["Volumes de manufatura/jobs", "dbfiles/banco_dados/app.db: BD_Impacto_*, Master, job_*, audit_idms_chery"],
        ["FQE/Logística/Financeiro", "dbfiles/fqe/app.db; dbfiles/logistica/app.db; dbfiles/financeiro/app.db"],
        ["Correções/migrações", "Backups datados em dbfiles/sqe e dbfiles/banco_dados/backups; rotas de dedupe/migração/sync"],
        ["Uso produtivo", "logs/err.log, período 26/06–31/07/2026"],
        ["Treinamento/material", "instance/sqe/atividades_operacionais/; sqe_operational_assets"],
        ["Histórico de versão", "C:\\QAPP\\.git vazio; QAPP.rar sem metadados Git"],
    ]
    doc.add_table(
        ["Tema", "Fonte principal"],
        evidence_rows,
        widths=[3100, 6500],
        first_col_bold=True,
        font_size=16,
    )
    doc.add_heading("Apêndice B — Lacunas a validar com a liderança", 1)
    gaps = [
        "Quem solicitou o projeto, quando e com qual problema de negócio?",
        "Quem aprovou desenvolvimento, implantação e uso em produção?",
        "Qual é o owner de negócio e qual área responde pelo orçamento/manutenção?",
        "Quantas horas reais foram dedicadas por pessoa e por fase?",
        "Quais treinamentos ocorreram, com datas, participantes e carga horária?",
        "Qual era o tempo, erro e custo de cada processo antes do QAPP?",
        "Qual SLA de disponibilidade, suporte, backup e recuperação é necessário?",
        "Qual é o plano formal de sucessão e quem são os mantenedores substitutos?",
    ]
    for index, item in enumerate(gaps, 1):
        doc.add_numbered(index, item)
    doc.add_paragraph("Fim do relatório.", style="Small", italic=True, align="center", before=360, after=0)


def build_document() -> bytes:
    system_titles, nav_config = load_navigation()
    doc = DocxBuilder()
    add_cover(doc)
    add_executive_summary(doc)
    add_scope_method(doc)
    add_start_and_approval(doc)
    add_users(doc)
    add_modules(doc, system_titles, nav_config)
    add_processes(doc)
    add_hours(doc)
    add_updates(doc)
    add_support_training(doc)
    add_records(doc)
    add_productivity(doc)
    add_risks(doc)
    add_continuity(doc)
    add_closing_and_evidence(doc)
    return doc.finalize()


def write_docx() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    package_parts = {
        "[Content_Types].xml": content_types_xml(),
        "_rels/.rels": package_relationships_xml(),
        "docProps/core.xml": core_properties_xml(),
        "docProps/app.xml": app_properties_xml(),
        "word/document.xml": build_document(),
        "word/styles.xml": styles_xml(),
        "word/settings.xml": settings_xml(),
        "word/header1.xml": header_xml(),
        "word/footer1.xml": footer_xml(),
        "word/_rels/document.xml.rels": relationships_xml(),
    }
    with zipfile.ZipFile(OUTPUT, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in package_parts.items():
            archive.writestr(name, data)


if __name__ == "__main__":
    write_docx()
    print(OUTPUT)
