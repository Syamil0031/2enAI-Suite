import os
import re
import time
import html
from datetime import datetime
from typing import List, Dict, Any, Optional

from transcript_parsers import escape_xml as _raw_escape_xml

_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_LATEX_INLINE_RE = re.compile(r'\$(?!\d+(?:[.,]\d+)?\s)([^$\n]{1,60}?)(?<!\s)\$')


def sanitize_xml_text(val: Any) -> str:
    """Coerce arbitrary values to str, strip inline LaTeX $...$ wrappers, and strip XML-illegal ASCII control characters."""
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


def escape_xml(val: Any) -> str:
    """Safe wrapper around transcript_parsers.escape_xml for both Python and Rust PyO3 modes."""
    return _raw_escape_xml(sanitize_xml_text(val))

from dialogue_pronouns import SPK_PREFIX_PAT, clean_speaker_prefix
from doc_text_utils import (
    clean_doc_action_deadline,
    clean_doc_action_task,
    clean_doc_decision_text,
    clean_doc_subpoint_text,
    dedup_doc_heading,
)

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether, PageBreak
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfgen import canvas

class NumberedCanvas(canvas.Canvas):
    """Two-pass canvas to dynamically compute and render total page count in the footer."""
    header_title = "MINIT MESYUARAT"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_page_decorations(self, total_pages: int):
        self.saveState()
        self.setFont("Helvetica", 7.5)
        self.setFillColor(colors.HexColor("#64748B"))
        
        # Header (Right-aligned on all pages) - dynamically reflects document title
        hdr = (getattr(self, "header_title", None) or "MINIT MESYUARAT").upper().strip()
        hdr = dedup_doc_heading(hdr)
        if len(hdr) > 42:
            hdr = hdr[:39] + "..."
        self.drawRightString(550, 810, f"{hdr}  |  DRAF MINIT")

        # Footer (Right-aligned on all pages)
        self.drawRightString(550, 26, f"Draf berdasarkan transkrip  •  Muka surat {self._pageNumber}")
        self.restoreState()


def make_numbered_canvas(header_title: str):
    """Creates a thread-safe NumberedCanvas class isolated to one document build."""
    safe_title = (header_title or "MINIT MESYUARAT").strip()

    class DocumentNumberedCanvas(NumberedCanvas):
        header_title = safe_title

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.header_title = safe_title

    return DocumentNumberedCanvas


def build_meeting_pdf(
    output_path: str,
    title: str,
    data: Optional[Dict[str, Any]] = None,
    # Legacy fallbacks in case called with positional/keyword args
    executive_summary: Optional[str] = None,
    key_discussion_points: Optional[List[str]] = None,
    decisions_made: Optional[List[str]] = None,
    action_items: Optional[List[Dict[str, Any]]] = None,
    date_str: Optional[str] = None,
    duration_str: Optional[str] = None,
    segments: Optional[List[Dict[str, Any]]] = None
) -> str:
    """
    Renders standard Malaysian corporate/government meeting minutes PDF report
    with exact numbering: 1., 1.1, 2., 2.1, 2.1.1, 3., 3.1, 4. Actions Table, 5. Penutup.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        leftMargin=45,
        rightMargin=45,
        topMargin=45,
        bottomMargin=45
    )
    
    # 595.27 - 90 = 505.27 printable width
    PAGE_WIDTH = 505.0
    
    styles = getSampleStyleSheet()
    
    # Colors
    NAVY = colors.HexColor("#1A365D")
    SLATE_DARK = colors.HexColor("#1A202C")
    MUTED = colors.HexColor("#4A5568")
    BORDER_COLOR = colors.HexColor("#CBD5E0")
    HEADER_BG = colors.HexColor("#EBF3FA")
    
    # Typography
    draf_tag_style = ParagraphStyle(
        'DrafTag',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8.5,
        leading=11,
        textColor=NAVY
    )
    
    main_title_style = ParagraphStyle(
        'MainTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=16,
        leading=20,
        textColor=NAVY
    )
    
    sub_title_style = ParagraphStyle(
        'SubTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=12,
        leading=16,
        textColor=NAVY
    )
    
    meta_label_style = ParagraphStyle(
        'MetaLabel',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8.5,
        leading=11.5,
        textColor=NAVY
    )
    
    meta_val_style = ParagraphStyle(
        'MetaVal',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=11.5,
        textColor=SLATE_DARK
    )
    
    note_style = ParagraphStyle(
        'NoteStyle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=12,
        textColor=SLATE_DARK
    )
    
    section_h1 = ParagraphStyle(
        'SectionH1',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=9.5,
        leading=13.5,
        textColor=NAVY,
        spaceBefore=11,
        spaceAfter=4,
        keepWithNext=True
    )
    
    topic_h2 = ParagraphStyle(
        'TopicH2',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=9,
        leading=13,
        textColor=SLATE_DARK,
        spaceBefore=7,
        spaceAfter=3,
        keepWithNext=True
    )
    
    body_point = ParagraphStyle(
        'BodyPoint',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=12.5,
        textColor=SLATE_DARK,
        spaceAfter=3
    )
    
    table_header_style = ParagraphStyle(
        'TableHeader',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=10.5,
        textColor=NAVY
    )
    
    table_cell_style = ParagraphStyle(
        'TableCell',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=10.5,
        textColor=SLATE_DARK
    )
    
    table_cell_center_bold = ParagraphStyle(
        'TableCellCenterBold',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=10.5,
        alignment=1, # Center
        textColor=SLATE_DARK
    )
    
    closing_check_style = ParagraphStyle(
        'ClosingCheck',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=11.5,
        textColor=MUTED
    )
    
    story = []
    
    # -------------------------------------------------------------------------
    # Parse inputs (rich dict vs legacy fallbacks)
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
            # Split summary into distinct points
            paragraphs = [p.strip() for p in executive_summary.split("\n") if p.strip()]
            ucapan_pengerusi = paragraphs if paragraphs else [executive_summary]
        else:
            ucapan_pengerusi = [
                "Tiada ucapan pengerusi yang jelas direkodkan dalam transkrip audio."
            ]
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
            # Group into 2-3 topics
            chunk_size = max(1, (len(raw_points) + 1) // 2)
            perkara_dibincangkan = [
                {
                    "tajuk": "Perkara Utama Yang Dibincangkan",
                    "subpoints": raw_points[:chunk_size]
                }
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
            
    # Section 3: Status Keputusan / Perakuan
    keputusan_mesyuarat = d.get("keputusan_mesyuarat") or decisions_made or [
        "Tiada keputusan rasmi yang jelas direkodkan dalam transkrip."
    ]
    
    # Section 4: Tindakan Susulan (filter out empty/whitespace-only tasks so no blank ghost row ever renders)
    raw_actions = d.get("tindakan_susulan") or action_items or []
    formatted_actions = []
    for act in raw_actions:
        if not isinstance(act, dict):
            continue
        raw_t = str(act.get("tindakan") or act.get("task") or "").strip()
        if not raw_t:
            continue
        tindakan = clean_doc_action_task(raw_t).strip()
        if not tindakan:
            continue
        bil = f"{len(formatted_actions) + 1:02d}"
        pihak = str(act.get("pihak_berkaitan") or act.get("assignee") or "").strip() or "Tidak dinyatakan"
        sasaran = str(act.get("sasaran_status") or act.get("deadline") or act.get("status") or "").strip() or "Tidak dinyatakan"
        sasaran = clean_doc_action_deadline(sasaran)
        formatted_actions.append({
            "bil": bil,
            "tindakan": tindakan,
            "pihak": pihak,
            "sasaran": sasaran
        })
        
    # Section 5: Penutup & Edaran
    penutup_text = clean_speaker_prefix(str(d.get("penutup") or "Mesyuarat ditangguhkan dengan ucapan terima kasih."))
    
    pengesahan_text = d.get("pengesahan_sebelum_edaran") or (
        "Tarikh, masa, lokasi, jawatan dan senarai kehadiran; nama penuh projek serta singkatan yang disebut; "
        "senarai dokumen wajib; keputusan sebenar dan status tandatangan serta laporan serahan."
    )
    
    # -------------------------------------------------------------------------
    # Render PDF Content
    # -------------------------------------------------------------------------
    
    # 1. Header Title Block
    story.append(Paragraph("DRAF UNTUK PENGESAHAN", draf_tag_style))
    story.append(Spacer(1, 2))
    story.append(Paragraph("MINIT MESYUARAT", main_title_style))
    story.append(Spacer(1, 3))
    story.append(Paragraph(escape_xml(meeting_title), sub_title_style))
    story.append(Spacer(1, 10))
    
    # 2. Metadata Table (125pt, 380pt = 505pt)
    meta_rows = [
        [Paragraph("Tarikh / Masa", meta_label_style), Paragraph(escape_xml(tarikh_masa), meta_val_style)],
        [Paragraph("Tempat / Platform", meta_label_style), Paragraph(escape_xml(tempat_platform), meta_val_style)],
        [Paragraph("Pengerusi / Kehadiran", meta_label_style), Paragraph(escape_xml(pengerusi_kehadiran), meta_val_style)],
        [Paragraph("Fokus mesyuarat", meta_label_style), Paragraph(escape_xml(fokus_mesyuarat), meta_val_style)]
    ]
    meta_table = Table(meta_rows, colWidths=[125, 380])
    meta_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), HEADER_BG),
        ('BACKGROUND', (1, 0), (1, -1), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 4.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4.5),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 9))
    
    # 3. Asas Penyediaan
    story.append(Paragraph(f"<b>Asas penyediaan:</b> {escape_xml(asas_penyediaan)}", note_style))
    story.append(Spacer(1, 10))
    
    # 4. Section 1: Ucapan Pengerusi dan Tujuan Mesyuarat
    story.append(Paragraph("1. UCAPAN PENGERUSI DAN TUJUAN MESYUARAT", section_h1))
    for idx, u_pt in enumerate(ucapan_pengerusi, 1):
        clean_text = u_pt.strip()
        if clean_text.startswith(f"1.{idx}"):
            clean_text = clean_text[len(f"1.{idx}"):].strip()
        story.append(Paragraph(f"<b>1.{idx}</b> {escape_xml(clean_text)}", body_point))
    story.append(Spacer(1, 6))
    
    # 5. Section 2: Perkara-Perkara Dibincangkan
    story.append(Paragraph("2. PERKARA-PERKARA DIBINCANGKAN", section_h1))
    for top_idx, top in enumerate(perkara_dibincangkan, 1):
        tajuk = top.get("tajuk", f"Perkara {top_idx}").strip()
        if tajuk.startswith(f"2.{top_idx}"):
            tajuk = tajuk[len(f"2.{top_idx}"):].strip()
            
        story.append(Paragraph(f"<b>2.{top_idx} {escape_xml(tajuk)}</b>", topic_h2))
        
        subpoints = top.get("subpoints") or []
        for sub_idx, sub in enumerate(subpoints, 1):
            num_prefix = f"2.{top_idx}.{sub_idx}"
            clean_sub = clean_doc_subpoint_text(str(sub), num_prefix)
            if "$" in clean_sub:
                clean_sub = re.sub(r'\\?\${1,2}\s*(?!\d+(?:[.,]\d+)?(?:\s|$))([^$\n]{1,60}?)\s*\\?\${1,2}', lambda m: m.group(1).strip(), clean_sub)
            story.append(Paragraph(f"<b>{num_prefix}</b> {escape_xml(clean_sub)}", body_point))
        story.append(Spacer(1, 4))
        
    story.append(Spacer(1, 4))
    
    # 6. Section 3: Status Keputusan / Perakuan
    story.append(Paragraph("3. STATUS KEPUTUSAN DAN PERAKUAN MESYUARAT", section_h1))
    for dec_idx, dec in enumerate(keputusan_mesyuarat, 1):
        if isinstance(dec, dict):
            clean_dec = " ".join(str(v).strip() for v in dec.values() if v and isinstance(v, str))
        elif isinstance(dec, list):
            clean_dec = " ".join(str(v).strip() for v in dec if v and isinstance(v, str))
        else:
            clean_dec = str(dec).strip()
        clean_dec = clean_doc_decision_text(clean_dec, dec_idx)
        story.append(Paragraph(f"<b>3.{dec_idx}</b> {escape_xml(clean_dec)}", body_point))
    story.append(Spacer(1, 6))
    
    # 7. Section 4: Tindakan Susulan
    story.append(Paragraph("4. TINDAKAN SUSULAN", section_h1))
    if formatted_actions:
        action_table_rows = [
            [
                Paragraph("Bil.", table_header_style),
                Paragraph("Tindakan / Perkara", table_header_style),
                Paragraph("Pihak berkaitan*", table_header_style),
                Paragraph("Sasaran / Status", table_header_style),
            ]
        ]
        
        for act in formatted_actions:
            action_table_rows.append([
                Paragraph(escape_xml(act["bil"]), table_cell_center_bold),
                Paragraph(escape_xml(act["tindakan"]), table_cell_style),
                Paragraph(escape_xml(act["pihak"]), table_cell_style),
                Paragraph(escape_xml(act["sasaran"]), table_cell_style),
            ])
            
        action_table = Table(action_table_rows, colWidths=[30, 235, 125, 115], repeatRows=1, splitByRow=1, splitInRow=0)
        action_style_cmds = [
            ('BACKGROUND', (0, 0), (-1, 0), HEADER_BG),
            ('GRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING', (0, 0), (-1, -1), 4.5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4.5),
            ('LEFTPADDING', (0, 0), (-1, -1), 5),
            ('RIGHTPADDING', (0, 0), (-1, -1), 5),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
        ]
        for row_idx in range(len(action_table_rows)):
            action_style_cmds.append(('NOSPLIT', (0, row_idx), (-1, row_idx)))
        action_table.setStyle(TableStyle(action_style_cmds))
        story.append(action_table)
        story.append(Spacer(1, 4))
        story.append(Paragraph(
            "<i>* Catatan: Pihak bertanggungjawab dinyatakan berdasarkan fungsi yang dibincangkan; nama pegawai, "
            "tarikh akhir sebenar dan status penyelesaian tertakluk kepada pengesahan urus setia.</i>",
            closing_check_style
        ))
    else:
        story.append(Paragraph("<i>Tiada tindakan susulan khusus yang direkodkan dalam transkrip.</i>", body_point))
        
    story.append(Spacer(1, 8))
    
    # 8. Section 5: Penutup (kept together so heading is never orphaned from closing sentence)
    story.append(KeepTogether([
        Paragraph("5. PENUTUP", section_h1),
        Paragraph(escape_xml(penutup_text), body_point),
    ]))
    story.append(Spacer(1, 10))
    # 9. Perkara Untuk Pengesahan Sebelum Edaran Rasmi
    story.append(KeepTogether([
        Paragraph("PERKARA UNTUK PENGESAHAN SEBELUM EDARAN RASMI", section_h1),
        Paragraph(escape_xml(pengesahan_text), closing_check_style),
    ]))
    
    # Build document with isolated title-aware canvas
    effective_title = meeting_title or title or "MINIT MESYUARAT"
    canvas_factory = make_numbered_canvas(effective_title)
    doc.build(story, canvasmaker=canvas_factory)
    return output_path
