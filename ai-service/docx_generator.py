import os
import re
from datetime import datetime
from typing import List, Dict, Any, Optional

import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn

# Colors matching ReportLab palette
COLOR_NAVY = RGBColor(26, 54, 93)       # #1A365D
COLOR_SLATE = RGBColor(26, 32, 44)      # #1A202C
COLOR_MUTED = RGBColor(100, 116, 139)   # #64748B
COLOR_BORDER = "CBD5E0"
HEX_HEADER_BG = "EBF3FA"
HEX_WHITE = "FFFFFF"

from dialogue_pronouns import SPK_PREFIX_PAT, clean_speaker_prefix
from doc_text_utils import (
    clean_doc_action_deadline,
    clean_doc_action_task,
    clean_doc_decision_text,
    clean_doc_subpoint_text,
    dedup_doc_heading,
)

_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_LATEX_INLINE_RE = re.compile(r'\$(?!\d+(?:[.,]\d+)?\s)([^$\n]{1,60}?)(?<!\s)\$')


def sanitize_xml_text(val: Any) -> str:
    """Coerce arbitrary values to str, strip inline LaTeX $...$ wrappers, and strip XML-illegal ASCII control characters for python-docx."""
    if val is None:
        return ""
    if isinstance(val, (list, tuple)):
        text = ", ".join(str(x) for x in val if x is not None)
    else:
        text = str(val)
    text = _XML_CTRL_RE.sub("", text)
    if "$" in text:
        text = _LATEX_INLINE_RE.sub(lambda m: m.group(1).replace(r"\%", "%"), text)
    return text

def set_cell_background(cell, hex_color: str):
    """Sets background shading of a docx table cell."""
    tcPr = cell._tc.get_or_add_tcPr()
    # Remove existing shading if any
    for child in list(tcPr):
        if child.tag.endswith('shd'):
            tcPr.remove(child)
    shading_elm = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    tcPr.append(shading_elm)

def set_cell_margins(cell, top=120, bottom=120, left=160, right=160):
    """Sets cell padding (in dxa: 20 dxa = 1 pt)."""
    tcPr = cell._tc.get_or_add_tcPr()
    for child in list(tcPr):
        if child.tag.endswith('tcMar'):
            tcPr.remove(child)
    tcMar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tcPr.append(tcMar)

def set_table_borders(table, color="CBD5E0", sz="4", val="single"):
    """Applies neat subtle borders across all cells in table."""
    tblPr = table._tbl.tblPr
    for child in list(tblPr):
        if child.tag.endswith('tblBorders'):
            tblPr.remove(child)
    tblBorders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:left w:val="none"/>'
        f'  <w:right w:val="none"/>'
        f'  <w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:insideV w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(tblBorders)

def add_page_number_field(run):
    """Inserts a dynamic Word PAGE field into a run."""
    fldSimple = OxmlElement('w:fldSimple')
    fldSimple.set(qn('w:instr'), 'PAGE')
    run._r.append(fldSimple)

def build_meeting_docx(
    output_path: str,
    title: str,
    data: Optional[Dict[str, Any]] = None,
    # Fallback parameters
    executive_summary: Optional[str] = None,
    key_discussion_points: Optional[List[str]] = None,
    decisions_made: Optional[List[str]] = None,
    action_items: Optional[List[Dict[str, Any]]] = None,
    date_str: Optional[str] = None,
    duration_str: Optional[str] = None,
) -> str:
    """
    Renders standard Malaysian corporate/government meeting minutes Word (.docx) document
    following the official JPA/MAMPU numbering: 1., 1.1, 2., 2.1, 2.1.1, 3., 3.1, 4. Actions Table, 5. Penutup.
    Fully editable by secretariats.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    
    doc = docx.Document()
    
    # -------------------------------------------------------------------------
    # Page Margins: A4 Standard (0.75 in / ~1.9 cm margins)
    # -------------------------------------------------------------------------
    for section in doc.sections:
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)
        section.page_width = Inches(8.27)   # A4 width
        section.page_height = Inches(11.69) # A4 height

        # Header: Running Right-Aligned Header
        header = section.header
        hp = header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hdr_text = sanitize_xml_text(title or "MINIT MESYUARAT").upper().strip()
        hdr_text = dedup_doc_heading(hdr_text)
        if len(hdr_text) > 42:
            hdr_text = hdr_text[:39] + "..."
        hrun = hp.add_run(f"{hdr_text}  |  DRAF MINIT")
        hrun.font.name = "Arial"
        hrun.font.size = Pt(8)
        hrun.font.color.rgb = COLOR_MUTED

        # Footer: Running Right-Aligned Footer
        footer = section.footer
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        frun1 = fp.add_run("Draf berdasarkan transkrip  •  Muka surat ")
        frun1.font.name = "Arial"
        frun1.font.size = Pt(8)
        frun1.font.color.rgb = COLOR_MUTED
        
        frun2 = fp.add_run()
        frun2.font.name = "Arial"
        frun2.font.size = Pt(8)
        frun2.font.color.rgb = COLOR_MUTED
        add_page_number_field(frun2)

    # -------------------------------------------------------------------------
    # Parse & Normalize Data
    # -------------------------------------------------------------------------
    d = data or {}
    meeting_title = (d.get("title") or title or "SEMAKAN KEMAJUAN PROJEK DAN PERBINCANGAN").strip().upper()
    meeting_title = dedup_doc_heading(meeting_title)
    metadata = d.get("metadata") or {}
    tarikh_masa = metadata.get("tarikh_masa") or date_str or "Tidak dinyatakan dengan jelas dalam transkrip"
    tempat_platform = metadata.get("tempat_platform") or "Tidak dinyatakan dengan jelas dalam transkrip"
    pengerusi_kehadiran = metadata.get("pengerusi_kehadiran") or "Untuk pengesahan urus setia berdasarkan rekod kehadiran rasmi"
    fokus_mesyuarat = metadata.get("fokus_mesyuarat") or duration_str or "Kemajuan perbincangan, ketetapan serahan dan perancangan tindakan susulan"

    raw_asas = d.get("asas_penyediaan") or (
        "Ringkasan berstruktur daripada transkrip rakaman. Istilah atau singkatan yang tidak jelas "
        "serta tarikh dan pemilik tindakan yang belum dapat disahkan hendaklah disemak sebelum minit disahkan."
    )
    if raw_asas.lower().startswith("asas penyediaan:"):
        asas_penyediaan = raw_asas[len("asas penyediaan:"):].strip()
    else:
        asas_penyediaan = raw_asas.strip()

    # Section 1: Ucapan Pengerusi
    ucapan_pengerusi = d.get("ucapan_pengerusi") or []
    if not ucapan_pengerusi:
        if executive_summary:
            ucapan_pengerusi = [p.strip() for p in executive_summary.split("\n") if p.strip()]
        else:
            ucapan_pengerusi = ["Tiada ucapan pengerusi yang jelas direkodkan dalam transkrip audio."]
    cleaned_ucapan = []
    for u in ucapan_pengerusi:
        c = clean_speaker_prefix(str(u).strip())
        cleaned_ucapan.append(c)
    ucapan_pengerusi = cleaned_ucapan

    # Section 2: Perkara-perkara Dibincangkan
    perkara_dibincangkan = d.get("perkara_dibincangkan") or []
    if not perkara_dibincangkan:
        raw_points = key_discussion_points or []
        if raw_points:
            chunk_size = max(1, (len(raw_points) + 1) // 2)
            perkara_dibincangkan = [
                {"tajuk": "Perkara Utama Yang Dibincangkan", "subpoints": raw_points[:chunk_size]}
            ]
            if len(raw_points) > chunk_size:
                perkara_dibincangkan.append({
                    "tajuk": "Perincian Teknikal dan Operasi",
                    "subpoints": raw_points[chunk_size:]
                })
        else:
            perkara_dibincangkan = [
                {
                    "tajuk": "Tiada Perkara Spesifik Direkodkan",
                    "subpoints": ["Tiada perkara perbincangan yang jelas dapat dikenal pasti daripada transkrip audio yang diberikan."]
                }
            ]

    # Section 3: Status Keputusan
    keputusan_mesyuarat = d.get("keputusan_mesyuarat") or decisions_made or [
        "Tiada keputusan rasmi yang jelas direkodkan dalam transkrip."
    ]

    # Section 4: Tindakan Susulan
    raw_actions = d.get("tindakan_susulan") or action_items or []
    formatted_actions = []
    for idx, act in enumerate(raw_actions, 1):
        bil = str(act.get("bil") or f"{idx:02d}")
        tindakan = act.get("tindakan") or act.get("task") or "Tindakan susulan yang telah dipersetujui"
        tindakan = clean_doc_action_task(str(tindakan))
        pihak = act.get("pihak_berkaitan") or act.get("assignee") or "Pihak berkaitan / Urus setia"
        sasaran = act.get("sasaran_status") or act.get("deadline") or act.get("status") or "Segera / TBD"
        sasaran = clean_doc_action_deadline(str(sasaran))
        formatted_actions.append({"bil": bil, "tindakan": tindakan, "pihak": pihak, "sasaran": sasaran})

    # Section 5: Penutup & Edaran
    penutup_text = clean_speaker_prefix(sanitize_xml_text(d.get("penutup") or "Mesyuarat ditangguhkan dengan ucapan terima kasih."))
    pengesahan_text = sanitize_xml_text(d.get("pengesahan_sebelum_edaran") or (
        "Tarikh, masa, lokasi, jawatan dan senarai kehadiran; nama penuh projek serta singkatan yang disebut; "
        "senarai dokumen wajib; keputusan sebenar dan status tandatangan serta laporan serahan."
    ))

    # Strip XML-illegal control characters across all rendered text fields
    meeting_title = sanitize_xml_text(meeting_title)
    tarikh_masa = sanitize_xml_text(tarikh_masa)
    tempat_platform = sanitize_xml_text(tempat_platform)
    pengerusi_kehadiran = sanitize_xml_text(pengerusi_kehadiran)
    fokus_mesyuarat = sanitize_xml_text(fokus_mesyuarat)
    asas_penyediaan = sanitize_xml_text(asas_penyediaan)
    ucapan_pengerusi = [sanitize_xml_text(u) for u in ucapan_pengerusi]
    perkara_dibincangkan = [
        {
            "tajuk": sanitize_xml_text(tp.get("tajuk", "") if isinstance(tp, dict) else tp),
            "subpoints": [
                sanitize_xml_text(sp)
                for sp in (
                    (tp.get("subpoints") or [])
                    if isinstance(tp, dict) and isinstance(tp.get("subpoints"), list)
                    else ([tp.get("subpoints")] if isinstance(tp, dict) and tp.get("subpoints") else [])
                )
            ],
        }
        for tp in perkara_dibincangkan
    ]
    keputusan_mesyuarat = [sanitize_xml_text(dec) for dec in keputusan_mesyuarat]
    formatted_actions = [
        {
            "bil": sanitize_xml_text(a["bil"]),
            "tindakan": sanitize_xml_text(a["tindakan"]),
            "pihak": sanitize_xml_text(a["pihak"]),
            "sasaran": sanitize_xml_text(a["sasaran"]),
        }
        for a in formatted_actions
    ]

    # -------------------------------------------------------------------------
    # Render Document Content
    # -------------------------------------------------------------------------
    
    # 1. Header Title Block
    p_tag = doc.add_paragraph()
    p_tag.paragraph_format.space_before = Pt(0)
    p_tag.paragraph_format.space_after = Pt(2)
    r_tag = p_tag.add_run("DRAF UNTUK PENGESAHAN")
    r_tag.font.name = "Arial"
    r_tag.font.size = Pt(9)
    r_tag.font.bold = True
    r_tag.font.color.rgb = COLOR_NAVY

    p_minit = doc.add_paragraph()
    p_minit.paragraph_format.space_before = Pt(0)
    p_minit.paragraph_format.space_after = Pt(2)
    r_minit = p_minit.add_run("MINIT MESYUARAT")
    r_minit.font.name = "Arial"
    r_minit.font.size = Pt(16)
    r_minit.font.bold = True
    r_minit.font.color.rgb = COLOR_NAVY

    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_before = Pt(0)
    p_title.paragraph_format.space_after = Pt(12)
    r_title = p_title.add_run(meeting_title)
    r_title.font.name = "Arial"
    r_title.font.size = Pt(12)
    r_title.font.bold = True
    r_title.font.color.rgb = COLOR_NAVY

    # 2. Metadata Table (2 columns: Label [1.7 in], Value [5.0 in])
    meta_rows = [
        ("Tarikh / Masa", tarikh_masa),
        ("Tempat / Platform", tempat_platform),
        ("Pengerusi / Kehadiran", pengerusi_kehadiran),
        ("Fokus mesyuarat", fokus_mesyuarat)
    ]
    meta_tbl = doc.add_table(rows=len(meta_rows), cols=2)
    meta_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(meta_tbl, color=COLOR_BORDER, sz="4")

    for i, (k, v) in enumerate(meta_rows):
        row = meta_tbl.rows[i]
        
        # Label Cell
        c0 = row.cells[0]
        c0.width = Inches(1.8)
        set_cell_background(c0, HEX_HEADER_BG)
        set_cell_margins(c0, top=100, bottom=100, left=140, right=140)
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_before = Pt(0)
        p0.paragraph_format.space_after = Pt(0)
        r0 = p0.add_run(k)
        r0.font.name = "Arial"
        r0.font.size = Pt(8.5)
        r0.font.bold = True
        r0.font.color.rgb = COLOR_NAVY

        # Value Cell
        c1 = row.cells[1]
        c1.width = Inches(4.9)
        set_cell_background(c1, HEX_WHITE)
        set_cell_margins(c1, top=100, bottom=100, left=140, right=140)
        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_before = Pt(0)
        p1.paragraph_format.space_after = Pt(0)
        r1 = p1.add_run(v)
        r1.font.name = "Arial"
        r1.font.size = Pt(8.5)
        r1.font.color.rgb = COLOR_SLATE

    # Spacer
    p_sp1 = doc.add_paragraph()
    p_sp1.paragraph_format.space_before = Pt(6)
    p_sp1.paragraph_format.space_after = Pt(4)
    r_sp1 = p_sp1.add_run("Asas penyediaan: ")
    r_sp1.font.name = "Arial"
    r_sp1.font.size = Pt(8.5)
    r_sp1.font.bold = True
    r_sp2 = p_sp1.add_run(asas_penyediaan)
    r_sp2.font.name = "Arial"
    r_sp2.font.size = Pt(8.5)
    r_sp2.font.color.rgb = COLOR_SLATE

    # 3. Section 1: Ucapan Pengerusi dan Tujuan Mesyuarat
    p_sec1 = doc.add_paragraph()
    p_sec1.paragraph_format.space_before = Pt(12)
    p_sec1.paragraph_format.space_after = Pt(4)
    r_sec1 = p_sec1.add_run("1. UCAPAN PENGERUSI DAN TUJUAN MESYUARAT")
    r_sec1.font.name = "Arial"
    r_sec1.font.size = Pt(10)
    r_sec1.font.bold = True
    r_sec1.font.color.rgb = COLOR_NAVY

    for idx, u_pt in enumerate(ucapan_pengerusi, 1):
        clean_text = u_pt.strip()
        if clean_text.startswith(f"1.{idx}"):
            clean_text = clean_text[len(f"1.{idx}"):].strip()
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(3)
        r_num = p.add_run(f"1.{idx} ")
        r_num.font.name = "Arial"
        r_num.font.size = Pt(9)
        r_num.font.bold = True
        r_body = p.add_run(clean_text)
        r_body.font.name = "Arial"
        r_body.font.size = Pt(9)
        r_body.font.color.rgb = COLOR_SLATE

    # 4. Section 2: Perkara-perkara Dibincangkan
    p_sec2 = doc.add_paragraph()
    p_sec2.paragraph_format.space_before = Pt(12)
    p_sec2.paragraph_format.space_after = Pt(4)
    r_sec2 = p_sec2.add_run("2. PERKARA-PERKARA DIBINCANGKAN")
    r_sec2.font.name = "Arial"
    r_sec2.font.size = Pt(10)
    r_sec2.font.bold = True
    r_sec2.font.color.rgb = COLOR_NAVY

    for top_idx, top in enumerate(perkara_dibincangkan, 1):
        tajuk = top.get("tajuk", f"Perkara {top_idx}").strip()
        if tajuk.startswith(f"2.{top_idx}"):
            tajuk = tajuk[len(f"2.{top_idx}"):].strip()
            
        p_top = doc.add_paragraph()
        p_top.paragraph_format.space_before = Pt(6)
        p_top.paragraph_format.space_after = Pt(2)
        r_top = p_top.add_run(f"2.{top_idx} {tajuk}")
        r_top.font.name = "Arial"
        r_top.font.size = Pt(9.5)
        r_top.font.bold = True
        r_top.font.color.rgb = COLOR_SLATE

        subpoints = top.get("subpoints") or []
        for sub_idx, sub in enumerate(subpoints, 1):
            num_prefix = f"2.{top_idx}.{sub_idx}"
            clean_sub = clean_doc_subpoint_text(str(sub), num_prefix)
            if "$" in clean_sub:
                clean_sub = re.sub(r'\\?\${1,2}\s*(?!\d+(?:[.,]\d+)?(?:\s|$))([^$\n]{1,60}?)\s*\\?\${1,2}', lambda m: m.group(1).strip(), clean_sub)
            p_sub = doc.add_paragraph()
            p_sub.paragraph_format.space_before = Pt(2)
            p_sub.paragraph_format.space_after = Pt(2)
            p_sub.paragraph_format.left_indent = Inches(0.25)
            r_snum = p_sub.add_run(f"{num_prefix} ")
            r_snum.font.name = "Arial"
            r_snum.font.size = Pt(9)
            r_snum.font.bold = True
            r_sbody = p_sub.add_run(clean_sub)
            r_sbody.font.name = "Arial"
            r_sbody.font.size = Pt(9)
            r_sbody.font.color.rgb = COLOR_SLATE

    # 5. Section 3: Status Keputusan / Perakuan
    p_sec3 = doc.add_paragraph()
    p_sec3.paragraph_format.space_before = Pt(12)
    p_sec3.paragraph_format.space_after = Pt(4)
    r_sec3 = p_sec3.add_run("3. STATUS KEPUTUSAN DAN PERAKUAN MESYUARAT")
    r_sec3.font.name = "Arial"
    r_sec3.font.size = Pt(10)
    r_sec3.font.bold = True
    r_sec3.font.color.rgb = COLOR_NAVY

    for dec_idx, dec in enumerate(keputusan_mesyuarat, 1):
        if isinstance(dec, dict):
            clean_dec = " ".join(str(v).strip() for v in dec.values() if v and isinstance(v, str))
        elif isinstance(dec, list):
            clean_dec = " ".join(str(v).strip() for v in dec if v and isinstance(v, str))
        else:
            clean_dec = str(dec).strip()
        clean_dec = clean_doc_decision_text(clean_dec, dec_idx)
        p_dec = doc.add_paragraph()
        p_dec.paragraph_format.space_before = Pt(2)
        p_dec.paragraph_format.space_after = Pt(3)
        r_dnum = p_dec.add_run(f"3.{dec_idx} ")
        r_dnum.font.name = "Arial"
        r_dnum.font.size = Pt(9)
        r_dnum.font.bold = True
        r_dbody = p_dec.add_run(clean_dec)
        r_dbody.font.name = "Arial"
        r_dbody.font.size = Pt(9)
        r_dbody.font.color.rgb = COLOR_SLATE

    # 6. Section 4: Tindakan Susulan (Table)
    p_sec4 = doc.add_paragraph()
    p_sec4.paragraph_format.space_before = Pt(12)
    p_sec4.paragraph_format.space_after = Pt(4)
    r_sec4 = p_sec4.add_run("4. TINDAKAN SUSULAN")
    r_sec4.font.name = "Arial"
    r_sec4.font.size = Pt(10)
    r_sec4.font.bold = True
    r_sec4.font.color.rgb = COLOR_NAVY

    if formatted_actions:
        # Col widths: 0.4 in (Bil), 3.2 in (Tindakan), 1.7 in (Pihak), 1.4 in (Sasaran) -> 6.7 in
        act_tbl = doc.add_table(rows=len(formatted_actions) + 1, cols=4)
        act_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        set_table_borders(act_tbl, color=COLOR_BORDER, sz="4")

        headers = ["Bil.", "Tindakan / Perkara", "Pihak berkaitan*", "Sasaran / Status"]
        widths = [Inches(0.4), Inches(3.2), Inches(1.6), Inches(1.5)]

        # Header Row
        hdr_row = act_tbl.rows[0]
        # Repeat header on new pages
        hdr_tr = hdr_row._tr.get_or_add_trPr()
        hdr_tr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))

        for ci, h_title in enumerate(headers):
            cell = hdr_row.cells[ci]
            cell.width = widths[ci]
            set_cell_background(cell, HEX_HEADER_BG)
            set_cell_margins(cell, top=100, bottom=100, left=100, right=100)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            if ci == 0:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(h_title)
            r.font.name = "Arial"
            r.font.size = Pt(8.5)
            r.font.bold = True
            r.font.color.rgb = COLOR_NAVY

        # Data Rows
        for ri, act in enumerate(formatted_actions, 1):
            row = act_tbl.rows[ri]
            vals = [act["bil"], act["tindakan"], act["pihak"], act["sasaran"]]
            for ci, val in enumerate(vals):
                cell = row.cells[ci]
                cell.width = widths[ci]
                set_cell_background(cell, HEX_WHITE)
                set_cell_margins(cell, top=100, bottom=100, left=100, right=100)
                p = cell.paragraphs[0]
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                if ci == 0:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r = p.add_run(val)
                r.font.name = "Arial"
                r.font.size = Pt(8.5)
                if ci == 0:
                    r.font.bold = True
                r.font.color.rgb = COLOR_SLATE

        # Footnote
        p_fn = doc.add_paragraph()
        p_fn.paragraph_format.space_before = Pt(4)
        p_fn.paragraph_format.space_after = Pt(8)
        r_fn = p_fn.add_run(
            "* Catatan: Pihak bertanggungjawab dinyatakan berdasarkan fungsi yang dibincangkan; nama pegawai, "
            "tarikh akhir sebenar dan status penyelesaian tertakluk kepada pengesahan urus setia."
        )
        r_fn.font.name = "Arial"
        r_fn.font.size = Pt(8)
        r_fn.font.italic = True
        r_fn.font.color.rgb = COLOR_MUTED
    else:
        p_noact = doc.add_paragraph()
        p_noact.paragraph_format.space_before = Pt(2)
        p_noact.paragraph_format.space_after = Pt(6)
        r_noact = p_noact.add_run("Tiada tindakan susulan khusus yang direkodkan dalam transkrip.")
        r_noact.font.name = "Arial"
        r_noact.font.size = Pt(9)
        r_noact.font.italic = True
        r_noact.font.color.rgb = COLOR_MUTED

    # 7. Section 5: Penutup
    p_sec5 = doc.add_paragraph()
    p_sec5.paragraph_format.space_before = Pt(10)
    p_sec5.paragraph_format.space_after = Pt(4)
    p_sec5.paragraph_format.keep_with_next = True
    r_sec5 = p_sec5.add_run("5. PENUTUP")
    r_sec5.font.name = "Arial"
    r_sec5.font.size = Pt(10)
    r_sec5.font.bold = True
    r_sec5.font.color.rgb = COLOR_NAVY

    p_penutup = doc.add_paragraph()
    p_penutup.paragraph_format.space_before = Pt(2)
    p_penutup.paragraph_format.space_after = Pt(12)
    r_pen = p_penutup.add_run(penutup_text)
    r_pen.font.name = "Arial"
    r_pen.font.size = Pt(9)
    r_pen.font.color.rgb = COLOR_SLATE

    # 8. Perkara Untuk Pengesahan Sebelum Edaran Rasmi
    p_conf_h = doc.add_paragraph()
    p_conf_h.paragraph_format.space_before = Pt(12)
    p_conf_h.paragraph_format.space_after = Pt(2)
    r_ch = p_conf_h.add_run("PERKARA UNTUK PENGESAHAN SEBELUM EDARAN RASMI")
    r_ch.font.name = "Arial"
    r_ch.font.size = Pt(9)
    r_ch.font.bold = True
    r_ch.font.color.rgb = COLOR_NAVY

    p_conf_b = doc.add_paragraph()
    p_conf_b.paragraph_format.space_before = Pt(2)
    p_conf_b.paragraph_format.space_after = Pt(10)
    r_cb = p_conf_b.add_run(pengesahan_text)
    r_cb.font.name = "Arial"
    r_cb.font.size = Pt(8)
    r_cb.font.color.rgb = COLOR_MUTED

    doc.save(output_path)
    return output_path
