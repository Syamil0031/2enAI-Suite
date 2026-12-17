"""
Deterministic generator for sample KRISA .docx master templates.

Creates valid master templates in krisa-mcp-service/templates/ for:
  - BRS (Spesifikasi Keperluan Bisnes)
  - SRS (Spesifikasi Keperluan Sistem)
  - SDS (Spesifikasi Reka Bentuk Sistem)
  - UAT_FAT (Pelan Ujian Penerimaan Pengguna / Kilang)
  - KERTAS_KERJA (Kertas Kerja Rasmi Kerajaan)

Each template contains:
  - Approved KRISA paragraph styles (styling defined strictly in styles.xml,
    zero direct run overrides).
  - Exactly 1 approved example table (distinct XML borders, #1F4E79 header
    shading, cell margins, w:tblHeader, w:cantSplit) + KRISA_Caption
    "Jadual 0: Contoh Jadual".
  - Exactly 1 approved example figure block (bordered container + KRISA_Caption
    "Rajah 0: Contoh Rajah").
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Tuple

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

KRISA_TEMPLATES: Dict[str, Tuple[str, str]] = {
    "BRS": (
        "KRISA_BRS_Master.docx",
        "Spesifikasi Keperluan Bisnes (BRS) — Standard KRISA",
    ),
    "SRS": (
        "KRISA_SRS_Master.docx",
        "Spesifikasi Keperluan Sistem (SRS) — Standard KRISA",
    ),
    "SDS": (
        "KRISA_SDS_Master.docx",
        "Spesifikasi Reka Bentuk Sistem (SDS) — Standard KRISA",
    ),
    "UAT_FAT": (
        "KRISA_UAT_FAT_Master.docx",
        "Pelan Ujian Penerimaan (UAT / FAT) — Standard KRISA",
    ),
    "KERTAS_KERJA": (
        "KRISA_Kertas_Kerja_Master.docx",
        "Kertas Kerja Rasmi Kerajaan — Standard KRISA",
    ),
}

APPROVED_KRISA_STYLES = frozenset(
    {
        "KRISA_Title",
        "KRISA_Subtitle",
        "KRISA_Body",
        "KRISA_Bullet",
        "KRISA_Note",
        "KRISA_TableText",
        "KRISA_TableHeader",
        "KRISA_Caption",
        "Heading 1",
        "Heading 2",
        "Heading 3",
    }
)

PROTO_TABLE_CAPTION = "Jadual 0: Contoh Jadual"
PROTO_FIGURE_CAPTION = "Rajah 0: Contoh Rajah"
PROTO_FIGURE_MARKER = "[KRISA_PROTOTYPE_FIGURE_SLOT]"


def _ensure_paragraph_style(
    doc: Document,
    name: str,
    font_name: str = "Arial",
    font_size_pt: float = 11.0,
    bold: bool = False,
    italic: bool = False,
    color_hex: str | None = None,
    space_before_pt: float = 0.0,
    space_after_pt: float = 6.0,
    align: WD_ALIGN_PARAGRAPH | None = None,
) -> None:
    styles = doc.styles
    if name in [s.name for s in styles]:
        style = styles[name]
    else:
        style = styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
    style.font.name = font_name
    style.font.size = Pt(font_size_pt)
    style.font.bold = bold
    style.font.italic = italic
    if color_hex:
        style.font.color.rgb = RGBColor.from_string(color_hex)
    pf = style.paragraph_format
    pf.space_before = Pt(space_before_pt)
    pf.space_after = Pt(space_after_pt)
    if align is not None:
        pf.alignment = align


def _configure_krisa_styles(doc: Document) -> None:
    """Define all approved KRISA styles in styles.xml."""
    _ensure_paragraph_style(
        doc,
        "KRISA_Title",
        font_name="Arial",
        font_size_pt=16.0,
        bold=True,
        color_hex="1F4E79",
        space_before_pt=0.0,
        space_after_pt=6.0,
        align=WD_ALIGN_PARAGRAPH.LEFT,
    )
    _ensure_paragraph_style(
        doc,
        "KRISA_Subtitle",
        font_name="Arial",
        font_size_pt=11.0,
        italic=True,
        color_hex="404040",
        space_before_pt=0.0,
        space_after_pt=12.0,
    )
    _ensure_paragraph_style(
        doc,
        "KRISA_Body",
        font_name="Arial",
        font_size_pt=11.0,
        color_hex="1F1F1F",
        space_before_pt=0.0,
        space_after_pt=6.0,
    )
    _ensure_paragraph_style(
        doc,
        "KRISA_Bullet",
        font_name="Arial",
        font_size_pt=11.0,
        color_hex="1F1F1F",
        space_before_pt=0.0,
        space_after_pt=4.0,
    )
    doc.styles["KRISA_Bullet"].paragraph_format.left_indent = Inches(0.25)

    _ensure_paragraph_style(
        doc,
        "KRISA_Note",
        font_name="Arial",
        font_size_pt=10.0,
        italic=True,
        color_hex="333333",
        space_before_pt=4.0,
        space_after_pt=6.0,
    )
    _ensure_paragraph_style(
        doc,
        "KRISA_TableHeader",
        font_name="Arial",
        font_size_pt=10.0,
        bold=True,
        color_hex="FFFFFF",
        space_before_pt=2.0,
        space_after_pt=2.0,
    )
    _ensure_paragraph_style(
        doc,
        "KRISA_TableText",
        font_name="Arial",
        font_size_pt=10.0,
        color_hex="1F1F1F",
        space_before_pt=2.0,
        space_after_pt=2.0,
    )
    _ensure_paragraph_style(
        doc,
        "KRISA_Caption",
        font_name="Arial",
        font_size_pt=9.5,
        bold=True,
        italic=True,
        color_hex="1F4E79",
        space_before_pt=4.0,
        space_after_pt=8.0,
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )

    # Standardize Heading 1..3 in styles.xml
    _ensure_paragraph_style(
        doc,
        "Heading 1",
        font_name="Arial",
        font_size_pt=14.0,
        bold=True,
        color_hex="1F4E79",
        space_before_pt=12.0,
        space_after_pt=6.0,
    )
    _ensure_paragraph_style(
        doc,
        "Heading 2",
        font_name="Arial",
        font_size_pt=12.0,
        bold=True,
        color_hex="2E75B6",
        space_before_pt=10.0,
        space_after_pt=4.0,
    )
    _ensure_paragraph_style(
        doc,
        "Heading 3",
        font_name="Arial",
        font_size_pt=11.0,
        bold=True,
        color_hex="404040",
        space_before_pt=8.0,
        space_after_pt=4.0,
    )


def _set_table_borders(tbl_pr, color: str = "1F4E79", sz: str = "6") -> None:
    borders = parse_xml(
        f"""
        <w:tblBorders {nsdecls("w")}>
            <w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:insideH w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>
            <w:insideV w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>
        </w:tblBorders>
        """
    )
    tbl_pr.append(borders)


def _set_cell_margins(tc_pr, top: int = 80, bottom: int = 80, left: int = 120, right: int = 120) -> None:
    tc_mar = parse_xml(
        f"""
        <w:tcMar {nsdecls("w")}>
            <w:top w:w="{top}" w:type="dxa"/>
            <w:bottom w:w="{bottom}" w:type="dxa"/>
            <w:left w:w="{left}" w:type="dxa"/>
            <w:right w:w="{right}" w:type="dxa"/>
        </w:tcMar>
        """
    )
    tc_pr.append(tc_mar)


def _set_cell_shading(tc_pr, fill_hex: str) -> None:
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{fill_hex}"/>')
    tc_pr.append(shd)


def _add_prototype_table(doc: Document) -> None:
    """Add exactly 1 approved example table + KRISA_Caption."""
    table = doc.add_table(rows=2, cols=3)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_pr = table._tbl.tblPr
    _set_table_borders(tbl_pr, color="1F4E79", sz="6")

    # Header row: w:tblHeader + w:cantSplit + #1F4E79 shading
    hdr_row = table.rows[0]
    hdr_tr_pr = hdr_row._tr.get_or_add_trPr()
    hdr_tr_pr.append(OxmlElement("w:tblHeader"))
    hdr_tr_pr.append(OxmlElement("w:cantSplit"))

    headers = ["Bil.", "Perkara", "Keterangan"]
    for idx, text in enumerate(headers):
        cell = hdr_row.cells[idx]
        tc_pr = cell._tc.get_or_add_tcPr()
        _set_cell_shading(tc_pr, "1F4E79")
        _set_cell_margins(tc_pr)
        p = cell.paragraphs[0]
        p.style = doc.styles["KRISA_TableHeader"]
        p.text = text

    # Data row: w:cantSplit + clean alternating-ready cell margins
    data_row = table.rows[1]
    data_tr_pr = data_row._tr.get_or_add_trPr()
    data_tr_pr.append(OxmlElement("w:cantSplit"))

    sample_vals = ["1", "Contoh Item", "Contoh penerangan sel jadual KRISA"]
    for idx, text in enumerate(sample_vals):
        cell = data_row.cells[idx]
        tc_pr = cell._tc.get_or_add_tcPr()
        _set_cell_shading(tc_pr, "F2F5F9")
        _set_cell_margins(tc_pr)
        p = cell.paragraphs[0]
        p.style = doc.styles["KRISA_TableText"]
        p.text = text

    cap = doc.add_paragraph(PROTO_TABLE_CAPTION)
    cap.style = doc.styles["KRISA_Caption"]


def _add_prototype_figure(doc: Document) -> None:
    """Add exactly 1 approved example figure container block + KRISA_Caption."""
    fig_tbl = doc.add_table(rows=1, cols=1)
    fig_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_pr = fig_tbl._tbl.tblPr
    _set_table_borders(tbl_pr, color="8FAADC", sz="8")

    row = fig_tbl.rows[0]
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))

    cell = row.cells[0]
    tc_pr = cell._tc.get_or_add_tcPr()
    _set_cell_shading(tc_pr, "F8FAFC")
    _set_cell_margins(tc_pr, top=160, bottom=160, left=160, right=160)

    p = cell.paragraphs[0]
    p.style = doc.styles["KRISA_Body"]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.text = PROTO_FIGURE_MARKER

    cap = doc.add_paragraph(PROTO_FIGURE_CAPTION)
    cap.style = doc.styles["KRISA_Caption"]


def build_template_file(template_code: str, output_path: Path) -> Path:
    """Deterministically build a single KRISA master .docx template."""
    _, display_title = KRISA_TEMPLATES[template_code]
    doc = Document()

    # Standard A4 margins (1 inch)
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)

    _configure_krisa_styles(doc)

    # Remove initial empty Normal paragraph if present
    if doc.paragraphs and not doc.paragraphs[0].text.strip():
        p0 = doc.paragraphs[0]._element
        p0.getparent().remove(p0)

    # Prototype blocks (cloned by xml_cloner.py and stripped on final export)
    _add_prototype_table(doc)
    _add_prototype_figure(doc)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    return output_path


def ensure_sample_templates(templates_dir: Path | str | None = None, overwrite: bool = False) -> Dict[str, Path]:
    """Ensure all 5 official KRISA sample master templates exist on disk."""
    base_dir = Path(templates_dir) if templates_dir else (Path(__file__).resolve().parent / "templates")
    base_dir.mkdir(parents=True, exist_ok=True)
    created: Dict[str, Path] = {}
    for code, (filename, _desc) in KRISA_TEMPLATES.items():
        target = base_dir / filename
        if overwrite or not target.is_file():
            build_template_file(code, target)
        created[code] = target
    return created


if __name__ == "__main__":
    paths = ensure_sample_templates(overwrite=False)
    for code, path in paths.items():
        print(f"KRISA template ready: {code} -> {path}")
