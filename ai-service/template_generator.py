"""
Programmatic Jinja2 .docx Meeting Minutes Template Generator (Phase 3 / Task 3).

Deterministically builds clean, formal, ready-to-use Word (.docx) templates
compatible with docxtpl and template_renderer.py's SVMeetingMinutes mapper.
Zero GPU/LLM calls required.
"""

from __future__ import annotations

import io
import re
from typing import List, Optional, Tuple

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from docxtpl import DocxTemplate
from pydantic import BaseModel, Field

DEFAULT_SECTIONS = [
    "metadata",
    "ucapan_pengerusi",
    "perkara_dibincangkan",
    "keputusan_mesyuarat",
    "tindakan_susulan",
    "penutup",
    "pengesahan",
]


class TemplateGenerateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=160, description="Template display name")
    organization_name: Optional[str] = Field(
        default=None,
        max_length=200,
        description="Optional agency / organization letterhead name",
    )
    language: str = Field(default="ms", description="Template language: 'ms' (default) or 'en'")
    use_case_code: Optional[str] = Field(
        default="meeting_minutes",
        max_length=64,
        description="Optional use case code (e.g. 'ANM_JKP', 'meeting_minutes')",
    )
    include_sections: Optional[List[str]] = Field(
        default=None,
        description=(
            "Optional list of sections to include. Defaults to all: "
            "metadata, ucapan_pengerusi, perkara_dibincangkan, keputusan_mesyuarat, "
            "tindakan_susulan, penutup, pengesahan"
        ),
    )
    custom_metadata_fields: Optional[List[str]] = Field(
        default=None,
        description="Optional extra metadata labels (e.g. ['Bil. Mesyuarat', 'No. Rujukan'])",
    )
    action_table_columns: Optional[List[str]] = Field(
        default=None,
        description="Optional 4 column headers for the action items table",
    )
    accent_color_hex: Optional[str] = Field(
        default="1F3864",
        description="Hex accent color without # (default '1F3864' formal navy)",
    )
    font_name: Optional[str] = Field(
        default="Arial",
        max_length=64,
        description="Base font family (default 'Arial')",
    )


def _to_snake_case_var(label: str) -> str:
    """Convert an arbitrary label like 'Bil. Mesyuarat' into a valid Jinja2 snake_case identifier."""
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", (label or "").strip().lower()).strip("_")
    if not cleaned:
        return "medan_tersuai"
    if cleaned[0].isdigit():
        cleaned = f"f_{cleaned}"
    return cleaned


def _parse_hex_color(hex_str: Optional[str]) -> Tuple[str, RGBColor]:
    """Validate hex color string and return (clean_hex, RGBColor)."""
    raw = (hex_str or "1F3864").strip().lstrip("#").upper()
    if not re.fullmatch(r"[0-9A-F]{6}", raw):
        raw = "1F3864"
    return raw, RGBColor(int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))


def _set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    tcPr.append(shd)


def _set_cell_margins(cell, top=80, bottom=80, left=120, right=120) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _add_page_number_field(paragraph, font_name: str) -> None:
    run = paragraph.add_run()
    run.font.name = font_name
    run.font.size = Pt(8.5)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)


def _add_section_heading(doc: Document, text: str, font_name: str, accent_rgb: RGBColor) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    run.bold = True
    run.font.name = font_name
    run.font.size = Pt(11.5)
    run.font.color.rgb = accent_rgb


def generate_template_docx_bytes(spec: TemplateGenerateRequest) -> Tuple[bytes, List[str]]:
    """
    Build a polished, docxtpl-compatible Jinja2 .docx template from TemplateGenerateRequest.
    Validates the output by loading it with docxtpl.DocxTemplate and extracting variables.
    Returns (docx_bytes, sorted_fields_schema).
    """
    lang = "en" if str(spec.language or "ms").strip().lower().startswith("en") else "ms"
    accent_hex, accent_rgb = _parse_hex_color(spec.accent_color_hex)
    font_name = (spec.font_name or "Arial").strip() or "Arial"
    sections = spec.include_sections if spec.include_sections else list(DEFAULT_SECTIONS)
    sections_set = {str(s).strip().lower() for s in sections}

    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.85)
        section.bottom_margin = Inches(0.85)
        section.left_margin = Inches(0.85)
        section.right_margin = Inches(0.85)

        # Header
        hdr = section.header
        hp = hdr.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hrun = hp.add_run(spec.organization_name or spec.name)
        hrun.font.name = font_name
        hrun.font.size = Pt(8.5)
        hrun.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

        # Footer with page number
        ftr = section.footer
        fp = ftr.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        frun = fp.add_run(f"{spec.name}  |  {'Page ' if lang == 'en' else 'Muka Surat '}")
        frun.font.name = font_name
        frun.font.size = Pt(8.5)
        frun.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
        _add_page_number_field(fp, font_name)

    # Base Normal style
    normal_style = doc.styles["Normal"]
    normal_style.font.name = font_name
    normal_style.font.size = Pt(10)

    # Formal Title Block
    if spec.organization_name:
        org_p = doc.add_paragraph()
        org_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        org_p.paragraph_format.space_after = Pt(2)
        org_r = org_p.add_run(spec.organization_name.strip().upper())
        org_r.bold = True
        org_r.font.name = font_name
        org_r.font.size = Pt(11)
        org_r.font.color.rgb = accent_rgb

    banner_p = doc.add_paragraph()
    banner_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    banner_p.paragraph_format.space_after = Pt(4)
    banner_r = banner_p.add_run("MEETING MINUTES" if lang == "en" else "MINIT MESYUARAT")
    banner_r.bold = True
    banner_r.font.name = font_name
    banner_r.font.size = Pt(14)
    banner_r.font.color.rgb = accent_rgb

    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_p.paragraph_format.space_after = Pt(10)
    title_r = title_p.add_run("{{ tajuk_mesyuarat }}")
    title_r.bold = True
    title_r.font.name = font_name
    title_r.font.size = Pt(12)

    # 0. Metadata Table
    if "metadata" in sections_set:
        meta_rows = (
            [
                ("Date", "{{ tarikh }}"),
                ("Time", "{{ masa }}"),
                ("Venue / Platform", "{{ tempat }}"),
                ("Chairperson", "{{ pengerusi }}"),
                ("Attendance", "{{ kehadiran }}"),
                ("Meeting Focus", "{{ fokus_mesyuarat }}"),
            ]
            if lang == "en"
            else [
                ("Tarikh", "{{ tarikh }}"),
                ("Masa", "{{ masa }}"),
                ("Tempat / Platform", "{{ tempat }}"),
                ("Pengerusi", "{{ pengerusi }}"),
                ("Kehadiran", "{{ kehadiran }}"),
                ("Fokus Mesyuarat", "{{ fokus_mesyuarat }}"),
            ]
        )
        for custom_label in spec.custom_metadata_fields or []:
            lbl = str(custom_label or "").strip()
            if lbl:
                meta_rows.append((lbl, f"{{{{ {_to_snake_case_var(lbl)} }}}}"))

        tbl = doc.add_table(rows=len(meta_rows), cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.style = "Table Grid"
        for idx, (k, v) in enumerate(meta_rows):
            row_cells = tbl.rows[idx].cells
            row_cells[0].width = Inches(2.0)
            row_cells[1].width = Inches(4.8)
            _set_cell_shading(row_cells[0], "F1F5F9")
            _set_cell_margins(row_cells[0])
            _set_cell_margins(row_cells[1])
            p0 = row_cells[0].paragraphs[0]
            r0 = p0.add_run(k)
            r0.bold = True
            r0.font.name = font_name
            r0.font.size = Pt(9.5)
            p1 = row_cells[1].paragraphs[0]
            r1 = p1.add_run(v)
            r1.font.name = font_name
            r1.font.size = Pt(9.5)

    sec_num = 1

    # 1. Chairperson's Remarks
    if "ucapan_pengerusi" in sections_set:
        heading = (
            f"{sec_num}. CHAIRPERSON'S OPENING REMARKS"
            if lang == "en"
            else f"{sec_num}. UCAPAN ALUAN PENGERUSI"
        )
        _add_section_heading(doc, heading, font_name, accent_rgb)
        doc.add_paragraph("{%p for item in ucapan_pengerusi %}")
        p_item = doc.add_paragraph("• {{ item }}")
        p_item.paragraph_format.left_indent = Inches(0.25)
        doc.add_paragraph("{%p endfor %}")
        sec_num += 1

    # 2. Matters Discussed
    if "perkara_dibincangkan" in sections_set:
        heading = (
            f"{sec_num}. MATTERS DISCUSSED"
            if lang == "en"
            else f"{sec_num}. PERKARA-PERKARA YANG DIBINCANGKAN"
        )
        _add_section_heading(doc, heading, font_name, accent_rgb)
        doc.add_paragraph("{%p for topic in perkara_dibincangkan %}")
        p_topic = doc.add_paragraph()
        p_topic.paragraph_format.space_before = Pt(4)
        rt = p_topic.add_run("{{ loop.index }}. {{ topic.tajuk }}")
        rt.bold = True
        rt.font.name = font_name
        rt.font.size = Pt(10)
        doc.add_paragraph("{%p for sp in topic.subpoints %}")
        p_sp = doc.add_paragraph("– {{ sp }}")
        p_sp.paragraph_format.left_indent = Inches(0.35)
        doc.add_paragraph("{%p endfor %}")
        doc.add_paragraph("{%p endfor %}")
        sec_num += 1

    # 3. Decisions Made
    if "keputusan_mesyuarat" in sections_set:
        heading = (
            f"{sec_num}. DECISIONS MADE"
            if lang == "en"
            else f"{sec_num}. KEPUTUSAN MESYUARAT"
        )
        _add_section_heading(doc, heading, font_name, accent_rgb)
        doc.add_paragraph("{%p for dec in keputusan_mesyuarat %}")
        p_dec = doc.add_paragraph("{{ loop.index }}. {{ dec }}")
        p_dec.paragraph_format.left_indent = Inches(0.25)
        doc.add_paragraph("{%p endfor %}")
        sec_num += 1

    # 4. Action Items Table
    if "tindakan_susulan" in sections_set:
        heading = (
            f"{sec_num}. ACTION ITEMS & FOLLOW-UP"
            if lang == "en"
            else f"{sec_num}. TINDAKAN SUSULAN"
        )
        _add_section_heading(doc, heading, font_name, accent_rgb)
        default_cols = (
            ["No.", "Action Item", "Owner / Assignee", "Target / Status"]
            if lang == "en"
            else ["Bil.", "Tindakan / Perkara", "Pihak Berkaitan", "Sasaran / Status"]
        )
        cols = list(spec.action_table_columns or default_cols)[:4]
        while len(cols) < 4:
            cols.append(default_cols[len(cols)])

        act_tbl = doc.add_table(rows=4, cols=4)
        act_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        act_tbl.style = "Table Grid"
        col_widths = [Inches(0.6), Inches(3.1), Inches(1.6), Inches(1.5)]

        # Header row
        for c_idx, col_title in enumerate(cols):
            cell = act_tbl.rows[0].cells[c_idx]
            cell.width = col_widths[c_idx]
            _set_cell_shading(cell, accent_hex)
            _set_cell_margins(cell)
            p = cell.paragraphs[0]
            r = p.add_run(str(col_title))
            r.bold = True
            r.font.name = font_name
            r.font.size = Pt(9.5)
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

        # Jinja2 table row loop start
        act_tbl.rows[1].cells[0].paragraphs[0].add_run("{%tr for item in tindakan_susulan %}")

        # Data row
        row_vars = ["{{ item.bil }}", "{{ item.tindakan }}", "{{ item.pihak_berkaitan }}", "{{ item.sasaran_status }}"]
        for c_idx, var_expr in enumerate(row_vars):
            cell = act_tbl.rows[2].cells[c_idx]
            cell.width = col_widths[c_idx]
            _set_cell_margins(cell)
            p = cell.paragraphs[0]
            r = p.add_run(var_expr)
            r.font.name = font_name
            r.font.size = Pt(9.5)

        # Jinja2 table row loop end
        act_tbl.rows[3].cells[0].paragraphs[0].add_run("{%tr endfor %}")
        sec_num += 1

    # 5. Adjournment / Closing
    if "penutup" in sections_set:
        heading = (
            f"{sec_num}. ADJOURNMENT / CLOSING"
            if lang == "en"
            else f"{sec_num}. PENUTUP"
        )
        _add_section_heading(doc, heading, font_name, accent_rgb)
        doc.add_paragraph("{{ penutup }}")
        sec_num += 1

    # 6. Signature / Verification Block
    if "pengesahan" in sections_set:
        p_space = doc.add_paragraph()
        p_space.paragraph_format.space_before = Pt(14)
        sig_tbl = doc.add_table(rows=2, cols=2)
        sig_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        sig_tbl.style = "Table Grid"
        left_title = "Prepared by:" if lang == "en" else "Disediakan oleh:"
        right_title = "Verified / Approved by:" if lang == "en" else "Disahkan oleh:"
        for c_idx, title_txt in enumerate((left_title, right_title)):
            c = sig_tbl.rows[0].cells[c_idx]
            c.width = Inches(3.4)
            _set_cell_shading(c, "F8FAFC")
            _set_cell_margins(c)
            r = c.paragraphs[0].add_run(title_txt)
            r.bold = True
            r.font.name = font_name
            r.font.size = Pt(9.5)
        sig_tbl.rows[1].cells[0].paragraphs[0].add_run(
            "\n\n______________________________\n"
            + ("Secretariat / Date: {{ tarikh_jana }}" if lang == "en" else "Urus Setia / Tarikh: {{ tarikh_jana }}")
        )
        sig_tbl.rows[1].cells[1].paragraphs[0].add_run(
            "\n\n______________________________\n"
            + ("Chairperson: {{ pengerusi }}" if lang == "en" else "Pengerusi: {{ pengerusi }}")
        )

    buf = io.BytesIO()
    doc.save(buf)
    docx_bytes = buf.getvalue()

    # Validate generated .docx with docxtpl to guarantee zero Jinja2 syntax errors
    tpl = DocxTemplate(io.BytesIO(docx_bytes))
    undeclared = sorted(str(v) for v in tpl.get_undeclared_template_variables() if v)
    return docx_bytes, undeclared
