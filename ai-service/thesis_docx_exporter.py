"""
Formal Academic Thesis-Format Word (.docx) Exporter (Phase 4 / Task 5).

Produces A4 academic thesis documents with:
  - Binding margins: Left 4.0 cm, Top/Right/Bottom 2.5 cm
  - Typography: Times New Roman 12pt, 1.5 line spacing, justified, #000000
  - Centered figure embedding (<= 14.5 cm) with caption BELOW (Rajah X.Y / Figure X.Y)
  - Academic data tables with caption ABOVE (Jadual X.Y / Table X.Y), w:tblHeader, w:cantSplit
  - Optional hybrid PDF conversion via template_renderer.convert_docx_to_pdf_hybrid()
"""

from __future__ import annotations

import logging
import os
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from pydantic import BaseModel, ConfigDict, Field, field_validator

from drawio_engine import build_data_table_from_spec, load_recent_diagrams
from template_renderer import convert_docx_to_pdf_hybrid

logger = logging.getLogger("2enai.thesis_docx_exporter")

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DOCS_DIR = BASE_DIR / "generated_docs"
DEFAULT_PDFS_DIR = BASE_DIR / "generated_pdfs"
DEFAULT_DOCS_DIR.mkdir(parents=True, exist_ok=True)
DEFAULT_PDFS_DIR.mkdir(parents=True, exist_ok=True)


class ThesisSectionSpec(BaseModel):
    model_config = ConfigDict(extra="ignore")
    heading: str = Field(default="Bahagian", description="Section heading (e.g., 'Reka Bentuk Kes Penggunaan')")
    description: str = Field(default="", description="Structured prose description for this section")
    diagram_png_path: Optional[str] = Field(default=None, description="Path to rendered diagram PNG")
    figure_title: Optional[str] = Field(default=None, description="Caption title for the figure")
    table_title: Optional[str] = Field(default=None, description="Caption title for the data table")
    table_headers: List[str] = Field(default_factory=list, description="Column headers for the data table")
    table_rows: List[List[str]] = Field(default_factory=list, description="Rows for the data table")


class ThesisDocumentRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    document_title: str = Field(
        default="REKA BENTUK DAN SENI BINA SISTEM",
        description="Chapter or document title",
    )
    chapter_number: int = Field(default=3, ge=1, le=20, description="Chapter number (e.g., 3 -> BAB 3, 3.1, Rajah 3.1)")
    language: str = Field(default="ms", description="'ms' (default) or 'en'")
    introduction: Optional[str] = Field(default=None, description="Optional chapter introduction paragraph")
    diagram_ids: Optional[List[str]] = Field(default=None, description="Optional list of diagram IDs to auto-embed")
    sections: List[Any] = Field(default_factory=list)
    convert_to_pdf: bool = Field(default=True, description="Also convert .docx to .pdf via hybrid converter")

    @field_validator("chapter_number", mode="before")
    @classmethod
    def _coerce_chapter_number(cls, v: Any) -> int:
        if v is None or v == "":
            return 3
        try:
            m = re.search(r"\d+", str(v))
            val = int(m.group(0)) if m else int(v)
            return max(1, min(20, val))
        except Exception:
            return 3


def _normalize_raw_section(raw: Any, fallback_idx: int) -> ThesisSectionSpec:
    """Defensively normalize loose LLM section dicts (title->heading, content/text->description, etc.)."""
    if isinstance(raw, ThesisSectionSpec):
        return raw
    if not isinstance(raw, dict):
        return ThesisSectionSpec(heading=f"Bahagian {fallback_idx}", description=str(raw or ""))
    heading = str(raw.get("heading") or raw.get("title") or raw.get("name") or f"Bahagian {fallback_idx}").strip()
    description = str(raw.get("description") or raw.get("content") or raw.get("text") or raw.get("summary") or "").strip()
    png_path = raw.get("diagram_png_path") or raw.get("png_path") or raw.get("image_path")
    figure_title = raw.get("figure_title") or raw.get("caption")
    table_title = raw.get("table_title")
    table_headers = raw.get("table_headers") if isinstance(raw.get("table_headers"), list) else []
    table_rows = raw.get("table_rows") if isinstance(raw.get("table_rows"), list) else (
        raw.get("table") if isinstance(raw.get("table"), list) else []
    )
    return ThesisSectionSpec(
        heading=heading,
        description=description,
        diagram_png_path=str(png_path) if png_path else None,
        figure_title=str(figure_title) if figure_title else None,
        table_title=str(table_title) if table_title else None,
        table_headers=[str(h) for h in table_headers],
        table_rows=[[str(c) for c in row] for row in table_rows if isinstance(row, list)],
    )


def _build_section_from_diagram_meta(
    meta: Dict[str, Any],
    language: str = "ms",
    custom_description: Optional[str] = None,
) -> ThesisSectionSpec:
    lang = "en" if str(language or "ms").strip().lower().startswith("en") else "ms"
    dtype = str(meta.get("diagram_type") or "").strip().lower()
    title = str(meta.get("title") or "Rajah Sistem").strip()
    headers, rows = build_data_table_from_spec(meta, language=lang)

    if dtype == "usecase":
        heading = "Use Case Design" if lang == "en" else "Reka Bentuk Kes Penggunaan (Use Case)"
        default_desc = (
            f"This section presents the Use Case diagram ({title}) illustrating the primary actors and core system interactions."
            if lang == "en"
            else f"Bahagian ini membentangkan rajah kes penggunaan ({title}) yang menggambarkan interaksi antara aktor utama dan fungsi teras sistem."
        )
        tbl_title = f"Use Case Specification — {title}" if lang == "en" else f"Spesifikasi Kes Penggunaan — {title}"
    elif dtype == "flowchart":
        heading = "Process Flowchart" if lang == "en" else "Carta Alir Proses (Flowchart)"
        default_desc = (
            f"This section details the end-to-end operational logic and decision branches shown in {title}."
            if lang == "en"
            else f"Bahagian ini memperincikan aliran kerja operasi serta cabang keputusan seperti yang digambarkan dalam {title}."
        )
        tbl_title = f"Process Flow Logic — {title}" if lang == "en" else f"Jadual Logik Aliran Proses — {title}"
    else:
        heading = "System Pipeline Architecture" if lang == "en" else "Seni Bina Saluran Paip Sistem (Pipeline)"
        default_desc = (
            f"This section outlines the modular processing pipeline stages, components, and data handoffs for {title}."
            if lang == "en"
            else f"Bahagian ini menerangkan peringkat pemprosesan modular, komponen utama, serta aliran data bagi {title}."
        )
        tbl_title = f"Pipeline Architecture Data — {title}" if lang == "en" else f"Jadual Komponen Saluran Paip — {title}"

    return ThesisSectionSpec(
        heading=heading,
        description=(custom_description or "").strip() or default_desc,
        diagram_png_path=meta.get("png_path"),
        figure_title=title,
        table_title=tbl_title,
        table_headers=headers,
        table_rows=rows,
    )


def _set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    tcPr.append(shd)


def _set_row_cant_split(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def _set_row_tbl_header(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def _add_page_number(paragraph) -> None:
    run = paragraph.add_run()
    run.font.name = "Times New Roman"
    run.font.size = Pt(10)
    run.font.color.rgb = RGBColor(0x00, 0x00, 0x00)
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


def _add_body_paragraph(doc: Document, text: str) -> None:
    for block in str(text or "").split("\n"):
        cleaned = block.strip()
        if not cleaned:
            continue
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.space_after = Pt(6)
        r = p.add_run(cleaned)
        r.font.name = "Times New Roman"
        r.font.size = Pt(12)
        r.font.color.rgb = RGBColor(0x00, 0x00, 0x00)


def export_thesis_docx(
    req: ThesisDocumentRequest | Dict[str, Any],
    docs_dir: Optional[str] = None,
    pdfs_dir: Optional[str] = None,
    diagrams_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a formal thesis-format Word (.docx) document and optionally convert to PDF."""
    spec = req if isinstance(req, ThesisDocumentRequest) else ThesisDocumentRequest(**req)
    lang = "en" if str(spec.language or "ms").strip().lower().startswith("en") else "ms"
    out_docs = Path(docs_dir) if docs_dir else DEFAULT_DOCS_DIR
    out_pdfs = Path(pdfs_dir) if pdfs_dir else DEFAULT_PDFS_DIR
    out_docs.mkdir(parents=True, exist_ok=True)
    out_pdfs.mkdir(parents=True, exist_ok=True)

    # Normalize sections defensively and auto-assemble diagrams + tables if omitted
    normalized_sections = [_normalize_raw_section(s, idx) for idx, s in enumerate(spec.sections or [], start=1)]
    has_embedded_diagrams = any(s.diagram_png_path and os.path.isfile(s.diagram_png_path) for s in normalized_sections)
    diagrams_included: List[Dict[str, Any]] = []

    if not normalized_sections or not has_embedded_diagrams:
        recent_metas = load_recent_diagrams(diagram_ids=spec.diagram_ids, output_dir=diagrams_dir)
        if recent_metas:
            auto_sections: List[ThesisSectionSpec] = []
            # Preserve any user-provided prose sections that don't duplicate diagram types
            for idx, meta in enumerate(recent_metas):
                extra_desc = normalized_sections[idx].description if idx < len(normalized_sections) else None
                auto_sections.append(_build_section_from_diagram_meta(meta, language=lang, custom_description=extra_desc))
                diagrams_included.append(
                    {
                        "diagram_id": meta.get("diagram_id"),
                        "diagram_type": meta.get("diagram_type"),
                        "title": meta.get("title"),
                        "drawio_filename": meta.get("drawio_filename"),
                        "png_filename": meta.get("png_filename"),
                    }
                )
            # Append any extra prose sections beyond the auto-assembled diagram sections
            if len(normalized_sections) > len(recent_metas):
                auto_sections.extend(normalized_sections[len(recent_metas):])
            normalized_sections = auto_sections

    doc = Document()

    # A4 page setup with academic binding margins
    for section in doc.sections:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.left_margin = Cm(4.0)
        section.top_margin = Cm(2.5)
        section.right_margin = Cm(2.5)
        section.bottom_margin = Cm(2.5)
        ftr_p = section.footer.paragraphs[0]
        ftr_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _add_page_number(ftr_p)

    # Normal style defaults
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal.font.color.rgb = RGBColor(0x00, 0x00, 0x00)

    # Chapter Title Block
    chap_label = f"CHAPTER {spec.chapter_number}" if lang == "en" else f"BAB {spec.chapter_number}"
    p_chap = doc.add_paragraph()
    p_chap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_chap.paragraph_format.space_after = Pt(4)
    p_chap.paragraph_format.keep_with_next = True
    r_chap = p_chap.add_run(chap_label)
    r_chap.bold = True
    r_chap.font.name = "Times New Roman"
    r_chap.font.size = Pt(14)
    r_chap.font.color.rgb = RGBColor(0x00, 0x00, 0x00)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_after = Pt(16)
    p_title.paragraph_format.keep_with_next = True
    r_title = p_title.add_run(spec.document_title.strip().upper())
    r_title.bold = True
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(14)
    r_title.font.color.rgb = RGBColor(0x00, 0x00, 0x00)

    if spec.introduction:
        _add_body_paragraph(doc, spec.introduction)

    fig_idx = 0
    tbl_idx = 0
    fig_prefix = "Figure" if lang == "en" else "Rajah"
    tbl_prefix = "Table" if lang == "en" else "Jadual"

    for s_idx, sec in enumerate(normalized_sections, start=1):
        # Section heading (e.g., 3.1 Reka Bentuk Kes Penggunaan)
        p_h = doc.add_paragraph()
        p_h.paragraph_format.space_before = Pt(14)
        p_h.paragraph_format.space_after = Pt(6)
        p_h.paragraph_format.keep_with_next = True
        r_h = p_h.add_run(f"{spec.chapter_number}.{s_idx}  {sec.heading.strip()}")
        r_h.bold = True
        r_h.font.name = "Times New Roman"
        r_h.font.size = Pt(12)
        r_h.font.color.rgb = RGBColor(0x00, 0x00, 0x00)

        if sec.description:
            _add_body_paragraph(doc, sec.description)

        # Embedded Diagram PNG + Figure Caption BELOW
        if sec.diagram_png_path and os.path.isfile(sec.diagram_png_path):
            fig_idx += 1
            p_img = doc.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.paragraph_format.space_before = Pt(6)
            p_img.paragraph_format.space_after = Pt(4)
            p_img.paragraph_format.keep_with_next = True
            p_img.add_run().add_picture(sec.diagram_png_path, width=Cm(14.0))

            p_cap = doc.add_paragraph()
            p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_cap.paragraph_format.space_after = Pt(12)
            r_cap_pre = p_cap.add_run(f"{fig_prefix} {spec.chapter_number}.{fig_idx}: ")
            r_cap_pre.bold = True
            r_cap_pre.font.name = "Times New Roman"
            r_cap_pre.font.size = Pt(11)
            r_cap_txt = p_cap.add_run(sec.figure_title or sec.heading)
            r_cap_txt.font.name = "Times New Roman"
            r_cap_txt.font.size = Pt(11)

        # Table Caption ABOVE + Structured Academic Data Table
        if sec.table_headers:
            tbl_idx += 1
            p_tcap = doc.add_paragraph()
            p_tcap.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p_tcap.paragraph_format.space_before = Pt(8)
            p_tcap.paragraph_format.space_after = Pt(4)
            p_tcap.paragraph_format.keep_with_next = True
            r_tpre = p_tcap.add_run(f"{tbl_prefix} {spec.chapter_number}.{tbl_idx}: ")
            r_tpre.bold = True
            r_tpre.font.name = "Times New Roman"
            r_tpre.font.size = Pt(11)
            r_ttxt = p_tcap.add_run(sec.table_title or sec.heading)
            r_ttxt.font.name = "Times New Roman"
            r_ttxt.font.size = Pt(11)

            ncols = len(sec.table_headers)
            table = doc.add_table(rows=1 + len(sec.table_rows), cols=ncols)
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            table.style = "Table Grid"

            # Header row
            hdr_row = table.rows[0]
            _set_row_tbl_header(hdr_row)
            _set_row_cant_split(hdr_row)
            for c_idx, h_text in enumerate(sec.table_headers):
                cell = hdr_row.cells[c_idx]
                _set_cell_shading(cell, "E2E8F0")
                cp = cell.paragraphs[0]
                cp.paragraph_format.line_spacing = 1.15
                cr = cp.add_run(str(h_text))
                cr.bold = True
                cr.font.name = "Times New Roman"
                cr.font.size = Pt(10.5)
                cr.font.color.rgb = RGBColor(0x00, 0x00, 0x00)

            # Data rows
            for r_idx, r_vals in enumerate(sec.table_rows, start=1):
                row = table.rows[r_idx]
                _set_row_cant_split(row)
                for c_idx in range(ncols):
                    val = str(r_vals[c_idx]) if c_idx < len(r_vals) else ""
                    cp = row.cells[c_idx].paragraphs[0]
                    cp.paragraph_format.line_spacing = 1.15
                    cr = cp.add_run(val)
                    cr.font.name = "Times New Roman"
                    cr.font.size = Pt(10.5)
                    cr.font.color.rgb = RGBColor(0x00, 0x00, 0x00)

    slug = re.sub(r"[^A-Za-z0-9]+", "_", spec.document_title.strip()).strip("_")[:40] or "thesis_doc"
    uid = uuid.uuid4().hex[:8]
    docx_filename = f"THESIS_BAB{spec.chapter_number}_{slug}_{uid}.docx"
    pdf_filename = f"THESIS_BAB{spec.chapter_number}_{slug}_{uid}.pdf"
    docx_path = str(out_docs / docx_filename)
    pdf_path = str(out_pdfs / pdf_filename)

    doc.save(docx_path)
    logger.info("Thesis Word document saved: %s", docx_path)

    pdf_converted_path: Optional[str] = None
    pdf_backend = "skipped"
    if spec.convert_to_pdf:
        pdf_converted_path, pdf_backend = convert_docx_to_pdf_hybrid(docx_path, pdf_path)

    return {
        "success": True,
        "docx_filename": docx_filename,
        "docx_path": docx_path,
        "pdf_filename": pdf_filename if pdf_converted_path else None,
        "pdf_path": pdf_converted_path,
        "pdf_backend": pdf_backend,
        "figures_count": fig_idx,
        "tables_count": tbl_idx,
        "diagrams_included": diagrams_included,
    }
