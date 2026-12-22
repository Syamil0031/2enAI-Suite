"""
Strict XML-Preserving Cloning Engine for KRISA .docx documents.

Uses python-docx + lxml.etree + copy.deepcopy so the LLM only supplies text/data
and NEVER touches fonts, sizes, margins, borders, or colors.
"""

from __future__ import annotations

import copy
import re
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches
from docx.table import Table

from build_sample_templates import (
    APPROVED_KRISA_STYLES,
    PROTO_FIGURE_CAPTION,
    PROTO_FIGURE_MARKER,
    PROTO_TABLE_CAPTION,
)
from linter import MANUAL_HEADING_NUMBERING_RE, auto_normalize_dbp

STYLE_ROLE_MAP = {
    "body": "KRISA_Body",
    "bullet": "KRISA_Bullet",
    "note": "KRISA_Note",
}

ALLOWED_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".bmp", ".gif"})

JDN_BOILERPLATE_PREFIXES: Tuple[str, ...] = (
    "seksyen ini adalah ruangan untuk",
    "seksyen ini merupakan ruangan untuk",
    "sub seksyen ini adalah ruangan untuk",
    "sila rujuk kepada",
)

_SKIP_AVAILABLE_SECTIONS = frozenset(
    {
        "kandungan",
        "senarai gambarajah",
        "senarai jadual",
        "lampiran",
        "semakan dan pengesahan dokumen",
        "kawalan dokumen",
        "pindaan dokumen",
        "penerimaan sistem",
    }
)

_CAPTION_TABLE_PREFIX_RE = re.compile(r"^\s*(?:jadual|table)\s*\d+\s*[:\-\.]\s*", re.IGNORECASE)
_CAPTION_FIGURE_PREFIX_RE = re.compile(r"^\s*(?:rajah|figure)\s*\d+\s*[:\-\.]\s*", re.IGNORECASE)
_DESC_COL_KEYWORDS = (
    "keterangan",
    "penerangan",
    "definisi",
    "deskripsi",
    "catatan",
    "ringkasan",
    "description",
    "huraian",
    "ulasan",
    "butiran",
)


def _strip_caption_prefix(caption: str, kind: str = "table") -> str:
    """Strip any leading 'Jadual N:' / 'Table N:' (or 'Rajah N:' / 'Figure N:') prefix."""
    pat = _CAPTION_TABLE_PREFIX_RE if kind == "table" else _CAPTION_FIGURE_PREFIX_RE
    s = str(caption or "").strip()
    while True:
        nxt = pat.sub("", s).strip()
        if nxt == s:
            break
        s = nxt
    return s


def _get_usable_width_dxa(doc: Document) -> int:
    """Compute printable width in twips/dxa from the active section (fallback 9026 dxa for A4)."""
    try:
        sec = doc.sections[0]
        if sec.page_width and sec.left_margin is not None and sec.right_margin is not None:
            w = int((sec.page_width - sec.left_margin - sec.right_margin).twips)
            if w > 2000:
                return w
    except Exception:
        pass
    return 9026


_PPR_ORDER = (
    "pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl",
    "numPr", "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens",
    "kinsoku", "wordWrap", "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN",
    "bidi", "adjustRightInd", "snapToGrid", "spacing", "ind", "contextualSpacing",
    "mirrorIndents", "suppressOverlap", "jc", "textDirection", "textAlignment",
    "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange",
)

_TCPR_ORDER = (
    "cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd",
    "noWrap", "tcMar", "textDirection", "tcFitText", "vAlign", "hideMark",
    "headers", "cellIns", "cellDel", "cellMerge", "tcPrChange",
)

_TBLPR_ORDER = (
    "tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize",
    "tblStyleColBandSize", "tblW", "jc", "tblCellSpacing", "tblInd",
    "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook", "tblCaption",
    "tblDescription", "tblPrChange",
)


def _insert_ooxml_child_ordered(parent, child, order_tuple: Tuple[str, ...]) -> None:
    """Insert `child` into `parent` in valid OOXML schema child order."""
    local_name = child.tag.split("}")[-1]
    target_rank = order_tuple.index(local_name) if local_name in order_tuple else len(order_tuple)
    for idx, existing in enumerate(list(parent)):
        ex_name = existing.tag.split("}")[-1]
        ex_rank = order_tuple.index(ex_name) if ex_name in order_tuple else len(order_tuple)
        if ex_rank > target_rank:
            parent.insert(idx, child)
            return
    parent.append(child)


def _has_protected_xml(p_el) -> bool:
    """Return True if paragraph contains sectPr, drawing, pict, or an explicit page break."""
    if p_el.find(f".//{qn('w:sectPr')}") is not None:
        return True
    if p_el.find(f".//{qn('w:drawing')}") is not None or p_el.find(f".//{qn('w:pict')}") is not None:
        return True
    for br in p_el.findall(f".//{qn('w:br')}"):
        if br.get(qn("w:type")) == "page":
            return True
    return False


def _safe_remove_or_clear_paragraph(body, p_el) -> None:
    """Remove paragraph unless it holds protected XML (sectPr/drawing/page break), in which case clear text runs only."""
    if not _has_protected_xml(p_el):
        if p_el.getparent() is body:
            body.remove(p_el)
        return
    for child in list(p_el):
        if child.tag == qn("w:pPr"):
            continue
        if (
            child.find(f".//{qn('w:drawing')}") is not None
            or child.find(f".//{qn('w:pict')}") is not None
            or any(br.get(qn("w:type")) == "page" for br in child.findall(f".//{qn('w:br')}"))
        ):
            for t_el in list(child.findall(f".//{qn('w:t')}")):
                t_el.text = ""
        else:
            p_el.remove(child)


def _compute_proportional_col_widths(
    headers: List[str],
    rows: List[List[str]],
    usable_width_dxa: int,
) -> List[int]:
    """Compute proportional column widths in dxa summing exactly to usable_width_dxa."""
    n = len(headers)
    if n <= 0:
        return []
    if n == 1:
        return [usable_width_dxa]

    raw_weights: List[float] = []
    longest_words: List[int] = []
    for i, hdr in enumerate(headers):
        hdr_s = str(hdr or "").strip()
        hdr_len = len(hdr_s)
        cell_texts = [str(r[i]).strip() for r in rows if i < len(r) and str(r[i]).strip()]
        cell_lens = [len(t) for t in cell_texts]
        avg_len = (sum(cell_lens) / len(cell_lens)) if cell_lens else float(hdr_len)
        max_len = float(max(cell_lens)) if cell_lens else float(hdr_len)
        all_words = re.findall(r"\S+", " ".join([hdr_s] + cell_texts))
        longest_words.append(max((len(tok) for tok in all_words), default=4))
        w = max(8.0, 0.35 * hdr_len + 0.45 * avg_len + 0.20 * max_len)
        if any(kw in hdr_s.lower() for kw in _DESC_COL_KEYWORDS):
            w = max(w * 1.85, 38.0)
        raw_weights.append(min(w, 95.0))

    total_raw = sum(raw_weights) or float(n)
    fracs = [w / total_raw for w in raw_weights]

    if n == 2:
        min_fracs = [0.24, 0.24]
        max_frac = 0.76
    else:
        min_fracs = []
        for lw in longest_words:
            est_dxa = lw * 120 + 280
            est_frac = min(0.28, est_dxa / float(usable_width_dxa))
            min_fracs.append(max(0.12, est_frac))
        total_min = sum(min_fracs)
        if total_min > 0.85:
            scale = 0.85 / total_min
            min_fracs = [mf * scale for mf in min_fracs]
        max_frac = 0.65

    clamped = [max(min_fracs[i], min(max_frac, fracs[i])) for i in range(n)]
    sum_clamped = sum(clamped) or 1.0
    norm_fracs = [f / sum_clamped for f in clamped]
    # Enforce min_fracs floor after normalization (important for 2-column >= 24% guarantee)
    for i in range(n):
        if norm_fracs[i] < min_fracs[i]:
            deficit = min_fracs[i] - norm_fracs[i]
            norm_fracs[i] = min_fracs[i]
            widest_i = max(range(n), key=lambda k: norm_fracs[k] if k != i else -1.0)
            norm_fracs[widest_i] = max(min_fracs[widest_i], norm_fracs[widest_i] - deficit)

    widths = [max(400, int(round(f * usable_width_dxa))) for f in norm_fracs]
    diff = usable_width_dxa - sum(widths)
    if diff != 0:
        widest_idx = max(range(n), key=lambda k: widths[k])
        widths[widest_idx] += diff
    return widths


def _apply_full_width_table_geometry(
    tbl_el,
    col_widths: List[int],
    usable_width_dxa: int,
) -> None:
    """Force full-width fixed table layout, exact tblGrid, OOXML-ordered tblPr/tcPr, and cell integrity."""
    tbl_pr = tbl_el.find(qn("w:tblPr"))
    if tbl_pr is None:
        tbl_pr = OxmlElement("w:tblPr")
        tbl_el.insert(0, tbl_pr)

    for tag in ("w:tblW", "w:tblLayout", "w:tblInd", "w:tblCellMar"):
        old = tbl_pr.find(qn(tag))
        if old is not None:
            tbl_pr.remove(old)

    tbl_w = OxmlElement("w:tblW")
    tbl_w.set(qn("w:w"), str(usable_width_dxa))
    tbl_w.set(qn("w:type"), "dxa")
    _insert_ooxml_child_ordered(tbl_pr, tbl_w, _TBLPR_ORDER)

    tbl_ind = OxmlElement("w:tblInd")
    tbl_ind.set(qn("w:w"), "0")
    tbl_ind.set(qn("w:type"), "dxa")
    _insert_ooxml_child_ordered(tbl_pr, tbl_ind, _TBLPR_ORDER)

    tbl_layout = OxmlElement("w:tblLayout")
    tbl_layout.set(qn("w:type"), "fixed")
    _insert_ooxml_child_ordered(tbl_pr, tbl_layout, _TBLPR_ORDER)

    cell_mar = OxmlElement("w:tblCellMar")
    for side, val in (("top", "80"), ("bottom", "80"), ("left", "120"), ("right", "120")):
        m = OxmlElement(f"w:{side}")
        m.set(qn("w:w"), val)
        m.set(qn("w:type"), "dxa")
        cell_mar.append(m)
    _insert_ooxml_child_ordered(tbl_pr, cell_mar, _TBLPR_ORDER)

    # Rebuild tblGrid cleanly
    old_grid = tbl_el.find(qn("w:tblGrid"))
    if old_grid is not None:
        tbl_el.remove(old_grid)
    new_grid = OxmlElement("w:tblGrid")
    for w in col_widths:
        gc = OxmlElement("w:gridCol")
        gc.set(qn("w:w"), str(w))
        new_grid.append(gc)
    tbl_pr.addnext(new_grid)

    # Apply tcW, strip stale gridSpan/vMerge/hMerge, ensure >=1 <w:p> per <w:tc>, header shading (#1F4E79)
    tr_list = tbl_el.findall(qn("w:tr"))
    for r_idx, tr_el in enumerate(tr_list):
        tr_pr = tr_el.find(qn("w:trPr"))
        if tr_pr is None:
            tr_pr = OxmlElement("w:trPr")
            tr_el.insert(0, tr_pr)
        if r_idx == 0:
            if tr_pr.find(qn("w:tblHeader")) is None:
                tr_pr.append(OxmlElement("w:tblHeader"))
        if tr_pr.find(qn("w:cantSplit")) is None:
            tr_pr.append(OxmlElement("w:cantSplit"))

        cells = tr_el.findall(qn("w:tc"))
        for c_idx, tc_el in enumerate(cells):
            tc_pr = tc_el.find(qn("w:tcPr"))
            if tc_pr is None:
                tc_pr = OxmlElement("w:tcPr")
                tc_el.insert(0, tc_pr)
            for stale_tag in ("w:tcW", "w:gridSpan", "w:vMerge", "w:hMerge"):
                old_el = tc_pr.find(qn(stale_tag))
                if old_el is not None:
                    tc_pr.remove(old_el)
            col_w = col_widths[c_idx] if c_idx < len(col_widths) else col_widths[-1]
            tc_w = OxmlElement("w:tcW")
            tc_w.set(qn("w:w"), str(col_w))
            tc_w.set(qn("w:type"), "dxa")
            _insert_ooxml_child_ordered(tc_pr, tc_w, _TCPR_ORDER)

            if r_idx == 0:
                old_shd = tc_pr.find(qn("w:shd"))
                if old_shd is not None:
                    tc_pr.remove(old_shd)
                shd = OxmlElement("w:shd")
                shd.set(qn("w:val"), "clear")
                shd.set(qn("w:color"), "auto")
                shd.set(qn("w:fill"), "1F4E79")
                _insert_ooxml_child_ordered(tc_pr, shd, _TCPR_ORDER)

            # Guarantee every <w:tc> contains at least one <w:p>
            if not tc_el.findall(qn("w:p")):
                tc_el.append(OxmlElement("w:p"))


def _renumber_table_captions(body, style_map: Dict[str, str]) -> int:
    """Renumber all KRISA_Caption 'Jadual N: ...' paragraphs in document order. Returns total count."""
    count = 0
    for child in body:
        if child.tag != qn("w:p"):
            continue
        if _get_p_style_name(child, style_map) != "KRISA_Caption":
            continue
        txt = _get_paragraph_text(child)
        if txt == PROTO_TABLE_CAPTION:
            continue
        if txt.lower().startswith("jadual "):
            count += 1
            clean = _strip_caption_prefix(txt, kind="table")
            new_txt = f"Jadual {count}: {clean}"
            if new_txt != txt:
                _replace_paragraph_text_preserving_format(child, new_txt)
    return count


def _normalize_heading_text(text: str) -> str:
    """Normalize heading text: strip leading/trailing whitespace, tabs, and NBSP, and collapse internal spaces."""
    return re.sub(r"[\s\u00a0]+", " ", str(text or "")).strip()


def _get_paragraph_text(p_el) -> str:
    return "".join(t.text or "" for t in p_el.findall(f".//{qn('w:t')}")).strip()


def _resolve_style_map(doc: Document) -> Dict[str, str]:
    return {s.style_id: s.name for s in doc.styles}


def _get_p_style_name(p_el, style_map: Dict[str, str]) -> str:
    p_pr = p_el.find(qn("w:pPr"))
    if p_pr is None:
        return "Normal"
    p_style = p_pr.find(qn("w:pStyle"))
    if p_style is None:
        return "Normal"
    sid = p_style.get(qn("w:val")) or ""
    return style_map.get(sid, sid or "Normal")


def _is_section_heading_style(style_name: str) -> bool:
    s = str(style_name or "").strip()
    if s in ("Heading 1", "Heading 2", "Heading 3", "Style1", "Style2", "Style4", "Style5", "Style8", "Style9"):
        return True
    sl = s.lower()
    return sl.startswith("heading ") or bool(re.match(r"^style\d+$", sl))


_LP_NON_HEADING_PREFIXES: Tuple[str, ...] = (
    "seksyen ini",
    "sub seksyen ini",
    "perenggan ini",
    "bahagian ini",
    "contoh",
    "sila rujuk",
    "nyatakan",
    "modul ",
    "skala ",
    "risiko ",
    "kekangan adalah",
    "skop ujian adalah",
)

_LP_SENTENCE_WORDS = frozenset(
    {"adalah", "ialah", "merupakan", "menerangkan", "menyatakan", "boleh", "akan", "telah"}
)


def _is_section_heading_paragraph(p_el, style_map: Dict[str, str]) -> bool:
    """
    Detect whether a paragraph element is a real KRISA section heading.
    Handles standard Heading 1-3 / Style1..9 as well as List Paragraph numbered headings
    used by official JDN templates (e.g. ALL-CAPS main headings in D14 and sub-headings like
    'Penetapan Tahap Severity' in D12).
    """
    style_name = _get_p_style_name(p_el, style_map)
    if _is_section_heading_style(style_name):
        return True
    if style_name != "List Paragraph":
        return False

    raw_text = "".join(t.text or "" for t in p_el.findall(f".//{qn('w:t')}"))
    if "\n" in raw_text or "<" in raw_text or ">" in raw_text:
        return False
    norm = _normalize_heading_text(raw_text)
    if not norm or len(norm) < 3 or len(norm) > 80:
        return False
    if norm[-1] in ".:?!":
        return False
    low = norm.lower()
    if any(low.startswith(pref) for pref in _LP_NON_HEADING_PREFIXES):
        return False

    p_pr = p_el.find(qn("w:pPr"))
    has_num_pr = p_pr is not None and p_pr.find(qn("w:numPr")) is not None
    if not has_num_pr:
        return False

    # D14 main headings: numbered ALL-CAPS List Paragraph (e.g. 'UJIAN YANG DIJALANKAN')
    if norm.isupper() and any(ch.isalpha() for ch in norm):
        return True

    # Exclude D10 example bullets ('Nama sistem yang terlibat', or bullets followed by '<Nyatakan...>')
    if low.endswith("yang terlibat"):
        return False
    nxt = p_el.getnext()
    if nxt is not None and nxt.tag == qn("w:p"):
        nxt_low = _get_paragraph_text(nxt).lower()
        if "<nyatakan" in nxt_low or "<isytiharkan" in nxt_low:
            return False

    # D12/D16/D18 numbered sub-headings (e.g. 'Penetapan Tahap Severity', 'Isu-isu FAT yang dilaporkan')
    words = norm.split()
    if 1 <= len(words) <= 5 and not (set(w.lower() for w in words) & _LP_SENTENCE_WORDS):
        if any(w[:1].isupper() for w in words):
            return True

    return False


def _replace_paragraph_text_preserving_format(p_el, new_text: str) -> None:
    """Replace paragraph text while preserving the first run's <w:rPr> formatting."""
    runs = p_el.findall(qn("w:r"))
    saved_rpr = None
    for r in runs:
        rpr = r.find(qn("w:rPr"))
        if rpr is not None:
            saved_rpr = copy.deepcopy(rpr)
            break
    for child in list(p_el):
        if child.tag != qn("w:pPr"):
            p_el.remove(child)
    new_r = OxmlElement("w:r")
    if saved_rpr is not None:
        new_r.append(saved_rpr)
    t_el = OxmlElement("w:t")
    t_el.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t_el.text = str(new_text)
    new_r.append(t_el)
    p_el.append(new_r)


def _set_cell_text_preserving_existing_format(tc_el, new_text: str) -> None:
    """Set text in a cover/control table cell preserving existing <w:pPr> and <w:rPr>."""
    paragraphs = tc_el.findall(qn("w:p"))
    if not paragraphs:
        p_el = OxmlElement("w:p")
        tc_el.append(p_el)
    else:
        p_el = paragraphs[0]
        for extra in paragraphs[1:]:
            tc_el.remove(extra)
    _replace_paragraph_text_preserving_format(p_el, new_text)


def extract_available_sections(doc: Document) -> List[str]:
    """Scan a KRISA template for real section headings that the LLM can target."""
    style_map = _resolve_style_map(doc)
    sections: List[str] = []
    seen = set()
    for child in doc.element.body:
        if child.tag != qn("w:p"):
            continue
        if not _is_section_heading_paragraph(child, style_map):
            continue
        text = _normalize_heading_text(_get_paragraph_text(child))
        if not text:
            continue
        low = text.lower()
        if low in _SKIP_AVAILABLE_SECTIONS or low in seen:
            continue
        seen.add(low)
        sections.append(text)
    return sections


def _split_agency_and_parent(agency_name: str, parent_agency: str = "") -> Tuple[str, str]:
    """
    Split 'Division, Parent Ministry' into (NAMA AGENSI, NAMA AGENSI INDUK)
    so cover metadata does not duplicate both fields when a comma-separated hierarchy is passed.
    """
    clean_agency = str(agency_name or "2en Apps Sdn Bhd").strip() or "2en Apps Sdn Bhd"
    clean_parent = str(parent_agency or "").strip()
    if clean_parent:
        return clean_agency, clean_parent
    if "," in clean_agency:
        left, right = clean_agency.rsplit(",", 1)
        left_s = left.strip()
        right_s = right.strip()
        if left_s and right_s:
            return left_s, right_s
    return clean_agency, clean_agency


def fill_official_cover_and_control(
    doc: Document,
    system_name: str,
    agency_name: str,
    doc_date: str,
    version: str,
    parent_agency: str = "",
) -> None:
    """
    Fill official JDN cover page fields (NAMA SISTEM, cover metadata table)
    and the first empty data row of KAWALAN DOKUMEN in-place, preserving formatting.
    """
    body = doc.element.body
    clean_sys = str(system_name or "").strip()
    sub_agency, main_agency = _split_agency_and_parent(agency_name, parent_agency)
    clean_date = str(doc_date or "").strip()
    clean_ver = str(version or "1.0").strip() or "1.0"

    # 1. Cover page NAMA SISTEM + safely remove parenthetical helper text
    for child in list(body):
        if child.tag != qn("w:p"):
            continue
        txt = _get_paragraph_text(child)
        norm_low = _normalize_heading_text(txt).lower()
        if (
            norm_low == "nama sistem"
            or norm_low.startswith("nama sistem (sertakan nama modul")
        ) and clean_sys:
            _replace_paragraph_text_preserving_format(child, clean_sys)
        elif norm_low.startswith("(sertakan nama modul"):
            _safe_remove_or_clear_paragraph(body, child)

    # 2. Cover metadata table (NAMA AGENSI, NAMA AGENSI INDUK, TARIKH DOKUMEN, VERSI DOKUMEN)
    cover_map = {
        "nama agensi": sub_agency,
        "nama agensi induk": main_agency,
        "tarikh dokumen": clean_date,
        "versi dokumen": clean_ver,
    }
    cover_tbl_el = None
    for tbl in doc.tables:
        matched_cover = False
        for row in tbl.rows:
            if len(row.cells) < 2:
                continue
            label = (row.cells[0].text or "").strip().lower()
            if label in cover_map and cover_map[label]:
                target_tc = row.cells[-1]._tc
                _set_cell_text_preserving_existing_format(target_tc, cover_map[label])
                matched_cover = True
        if matched_cover and cover_tbl_el is None:
            cover_tbl_el = tbl._tbl

    # 2b. Cover page isolation: ensure an explicit page break separates cover table from front-matter
    if cover_tbl_el is not None and cover_tbl_el.getparent() is body:
        children = list(body)
        start_idx = children.index(cover_tbl_el) + 1
        has_explicit_break = False
        first_front_p = None
        for el in children[start_idx:]:
            if el.tag == qn("w:sectPr"):
                break
            if el.tag == qn("w:p"):
                # Check for explicit page break (lastRenderedPageBreak does NOT count)
                if el.find(f".//{qn('w:sectPr')}") is not None:
                    has_explicit_break = True
                for br in el.findall(f".//{qn('w:br')}"):
                    if br.get(qn("w:type")) == "page":
                        has_explicit_break = True
                p_pr = el.find(qn("w:pPr"))
                if p_pr is not None and p_pr.find(qn("w:pageBreakBefore")) is not None:
                    has_explicit_break = True
                if _get_paragraph_text(el):
                    first_front_p = el
                    break
            elif el.tag == qn("w:tbl"):
                break
        if first_front_p is not None and not has_explicit_break:
            p_pr = first_front_p.find(qn("w:pPr"))
            if p_pr is None:
                p_pr = OxmlElement("w:pPr")
                first_front_p.insert(0, p_pr)
            if p_pr.find(qn("w:pageBreakBefore")) is None:
                _insert_ooxml_child_ordered(p_pr, OxmlElement("w:pageBreakBefore"), _PPR_ORDER)

    # 3. Kawalan Dokumen (4-col) / Pindaan Dokumen (5-col in D14 & D16) — mapped by header name
    for tbl in doc.tables:
        if len(tbl.rows) < 2 or len(tbl.columns) < 4:
            continue
        hdr_texts = [_normalize_heading_text(c.text or "").lower() for c in tbl.rows[0].cells]
        if any("versi" in h for h in hdr_texts) and any(
            "pindaan" in h or "perubahan" in h or "tarikh" in h for h in hdr_texts
        ):
            for row in tbl.rows[1:]:
                row_vals = [(c.text or "").strip() for c in row.cells]
                if all(not v for v in row_vals):
                    for idx, hdr in enumerate(hdr_texts[: len(row.cells)]):
                        val = ""
                        if "versi" in hdr:
                            val = clean_ver
                        elif "seksyen" in hdr:
                            val = "Keseluruhan"
                        elif "perubahan" in hdr or "pindaan" in hdr:
                            val = "Penyediaan draf awal dokumen"
                        elif "tarikh" in hdr:
                            val = clean_date
                        elif "penyedia" in hdr or "catatan" in hdr:
                            val = sub_agency
                        if val:
                            _set_cell_text_preserving_existing_format(row.cells[idx]._tc, val)
                    break
            break


def _find_lampiran_el(body):
    """Locate the LAMPIRAN heading paragraph so new content is never inserted after it."""
    for child in body:
        if child.tag == qn("w:p") and _get_paragraph_text(child).lower() == "lampiran":
            return child
    return None


def _find_section_heading_el(body, style_map: Dict[str, str], target_section: str):
    """Fuzzy/case-insensitive match for target_section against document headings."""
    clean = _normalize_heading_text(target_section).lower()
    if not clean:
        return None
    headings: List[Tuple[str, object]] = []
    for child in body:
        if child.tag != qn("w:p"):
            continue
        if not _is_section_heading_paragraph(child, style_map):
            continue
        txt = _normalize_heading_text(_get_paragraph_text(child))
        if txt:
            headings.append((txt.lower(), child))

    # Pass 1: exact match
    for h_low, el in headings:
        if h_low == clean:
            return el
    # Pass 2: substring match
    for h_low, el in headings:
        if clean in h_low or h_low in clean:
            return el
    # Pass 3: token overlap match
    target_tokens = {tok for tok in re.findall(r"[a-z0-9]+", clean) if len(tok) >= 3}
    if target_tokens:
        best_score = 0
        best_el = None
        for h_low, el in headings:
            h_tokens = {tok for tok in re.findall(r"[a-z0-9]+", h_low) if len(tok) >= 3}
            score = len(target_tokens & h_tokens)
            if score > best_score:
                best_score = score
                best_el = el
        if best_score > 0:
            return best_el
    return None


_AI_PARAGRAPH_STYLES = frozenset({"KRISA_Body", "KRISA_Bullet", "KRISA_Note", "KRISA_Caption"})

_PROTECTED_FRONTMATTER_LABELS = frozenset(
    {
        "butiran dokumen",
        "dokumen disediakan oleh",
        "dokumen disemak oleh",
        "dokumen disahkan oleh",
        "semakan dokumen",
        "pengesahan dokumen",
        "semakan dan pengesahan dokumen",
        "kawalan dokumen",
        "pindaan dokumen",
        "kandungan",
        "senarai gambarajah",
        "senarai jadual",
        "definisi dan akronim",
        "sumber rujukan",
    }
)


def _is_section_boundary_paragraph(p_el, style_map: Dict[str, str]) -> bool:
    """Return True if p_el marks the boundary of a section (heading, LAMPIRAN, or front-matter label)."""
    if _is_section_heading_paragraph(p_el, style_map):
        return True
    txt_low = _normalize_heading_text(_get_paragraph_text(p_el)).lower()
    return txt_low == "lampiran" or txt_low in _PROTECTED_FRONTMATTER_LABELS


_PLACEHOLDER_CELL_RE = re.compile(
    r"^(?:\d+[.)]?|[ivxlcdm]+[.)]?|[a-z][.)]|[-–—_.…]+|<[^>]+>|jumlah|peratus|total|%|ya\s*/\s*tidak)$",
    re.IGNORECASE,
)


def _is_empty_placeholder_table(tbl_el, style_map: Dict[str, str]) -> bool:
    """
    Return True if `tbl_el` is a pre-existing empty JDN placeholder table (data rows contain only
    blanks, numbering like '1.'/'2.', or 'Jumlah'/'Peratus' labels with empty value cells).
    Strictly excludes AI-cloned tables and protected cover/signature/control tables.
    """
    if _is_ai_cloned_table_el(tbl_el, style_map) or _is_protected_frontmatter_table(tbl_el):
        return False
    rows = tbl_el.findall(qn("w:tr"))
    if not rows:
        return True
    data_rows = rows[1:] if len(rows) > 1 else rows
    for tr in data_rows:
        cell_texts = [
            _normalize_heading_text("".join(t.text or "" for t in tc.findall(f".//{qn('w:t')}")))
            for tc in tr.findall(qn("w:tc"))
        ]
        for ct in cell_texts:
            if not ct:
                continue
            if not _PLACEHOLDER_CELL_RE.match(ct):
                return False
    return True


def _strip_jdn_boilerplate_under_heading(body, heading_el, style_map: Dict[str, str]) -> int:
    """
    Remove all pre-existing JDN instructional/template paragraphs and empty placeholder tables
    directly under a matched heading (up to the next heading, LAMPIRAN, or sectPr), while
    preserving previously inserted AI content (KRISA_* styles), AI-cloned tables, and
    protected XML/tables (sectPr/drawing/page break, cover/signature/control tables).
    """
    removed = 0
    children = list(body)
    try:
        start_idx = children.index(heading_el) + 1
    except ValueError:
        return 0
    for el in children[start_idx:]:
        if el.tag == qn("w:sectPr"):
            break
        if el.tag == qn("w:tbl"):
            if _is_protected_frontmatter_table(el):
                break
            if _is_empty_placeholder_table(el, style_map):
                if el.getparent() is body:
                    body.remove(el)
                    removed += 1
            continue
        if el.tag == qn("w:p"):
            style_name = _get_p_style_name(el, style_map)
            txt = _normalize_heading_text(_get_paragraph_text(el))
            if _is_section_boundary_paragraph(el, style_map):
                break
            if style_name in _AI_PARAGRAPH_STYLES:
                continue
            if txt:
                _safe_remove_or_clear_paragraph(body, el)
                removed += 1
    return removed


def _find_section_insertion_anchor(body, style_map: Dict[str, str], heading_el):
    """Return the last content element under heading_el (before next heading, protected table, front-matter label, LAMPIRAN, or sectPr)."""
    children = list(body)
    try:
        start_idx = children.index(heading_el) + 1
    except ValueError:
        return heading_el
    anchor = heading_el
    for el in children[start_idx:]:
        if el.tag == qn("w:sectPr"):
            break
        if el.tag == qn("w:p"):
            txt = _normalize_heading_text(_get_paragraph_text(el))
            if _is_section_boundary_paragraph(el, style_map):
                break
            if txt:
                anchor = el
        elif el.tag == qn("w:tbl"):
            if _is_protected_frontmatter_table(el):
                break
            anchor = el
    return anchor


def _make_styled_p_el(doc: Document, text: str, style_name: str):
    """Build a standalone <w:p> element with the given style_name and text."""
    p_el = OxmlElement("w:p")
    p_pr = OxmlElement("w:pPr")
    p_style = OxmlElement("w:pStyle")
    p_style.set(qn("w:val"), _style_id_for_name(doc, style_name))
    p_pr.append(p_style)
    p_el.append(p_pr)
    r_el = OxmlElement("w:r")
    t_el = OxmlElement("w:t")
    t_el.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t_el.text = str(text)
    r_el.append(t_el)
    p_el.append(r_el)
    return p_el


def _clear_existing_ai_paragraphs_under_heading(body, heading_el, style_map: Dict[str, str]) -> int:
    """Remove previously inserted AI paragraphs (KRISA_Body/Bullet/Note) under a heading to prevent retry repetition."""
    removed = 0
    children = list(body)
    try:
        start_idx = children.index(heading_el) + 1
    except ValueError:
        return 0
    for el in children[start_idx:]:
        if el.tag == qn("w:sectPr"):
            break
        if el.tag == qn("w:tbl") and _is_protected_frontmatter_table(el):
            break
        if el.tag == qn("w:p"):
            style_name = _get_p_style_name(el, style_map)
            if _is_section_boundary_paragraph(el, style_map):
                break
            if style_name in ("KRISA_Body", "KRISA_Bullet", "KRISA_Note"):
                _safe_remove_or_clear_paragraph(body, el)
                removed += 1
    return removed


def _has_duplicate_paragraph_under_heading(body, heading_el, style_map: Dict[str, str], norm_text: str) -> bool:
    """Check if an identical normalized paragraph already exists directly under heading_el."""
    children = list(body)
    try:
        start_idx = children.index(heading_el) + 1
    except ValueError:
        return False
    for el in children[start_idx:]:
        if el.tag == qn("w:sectPr"):
            break
        if el.tag == qn("w:tbl") and _is_protected_frontmatter_table(el):
            break
        if el.tag == qn("w:p"):
            txt = _normalize_heading_text(_get_paragraph_text(el))
            if _is_section_boundary_paragraph(el, style_map):
                break
            if txt.lower() == norm_text:
                return True
    return False


def clear_section_ai_paragraphs(doc_path: str | Path, target_section: str) -> int:
    """Clear previously inserted AI paragraphs under target_section before replacing section content."""
    if not str(target_section or "").strip():
        return 0
    doc = Document(str(doc_path))
    body = doc.element.body
    style_map = _resolve_style_map(doc)
    heading_el = _find_section_heading_el(body, style_map, target_section)
    if heading_el is None:
        return 0
    removed = _clear_existing_ai_paragraphs_under_heading(body, heading_el, style_map)
    if removed > 0:
        doc.save(str(doc_path))
    return removed


def _insert_elements_in_section(
    doc: Document,
    elements: List[object],
    target_section: str = "",
) -> Optional[str]:
    """
    Insert `elements` in order directly under `target_section` (stripping JDN boilerplate),
    or before LAMPIRAN if target_section is omitted/unmatched, or before sectPr.
    Returns matched section heading text if matched, else None.
    """
    body = doc.element.body
    style_map = _resolve_style_map(doc)
    heading_el = _find_section_heading_el(body, style_map, target_section) if target_section else None

    if heading_el is not None:
        _strip_jdn_boilerplate_under_heading(body, heading_el, style_map)
        anchor = _find_section_insertion_anchor(body, style_map, heading_el)
        for el in elements:
            anchor.addnext(el)
            anchor = el
        return _normalize_heading_text(_get_paragraph_text(heading_el))

    lampiran_el = _find_lampiran_el(body)
    if lampiran_el is not None:
        insert_idx = body.index(lampiran_el)
        for offset, el in enumerate(elements):
            body.insert(insert_idx + offset, el)
        return None

    sect_pr = body.find(qn("w:sectPr"))
    if sect_pr is not None:
        insert_idx = body.index(sect_pr)
        for offset, el in enumerate(elements):
            body.insert(insert_idx + offset, el)
    else:
        for el in elements:
            body.append(el)
    return None


def _find_prototype_block(body, caption_text: str) -> Tuple[Optional[object], Optional[object]]:
    """
    Locate a prototype <w:tbl> immediately followed by a <w:p> whose text
    matches `caption_text` (e.g., 'Jadual 0: Contoh Jadual' or 'Rajah 0: Contoh Rajah').
    """
    children = list(body)
    for idx, child in enumerate(children):
        if child.tag == qn("w:tbl") and idx + 1 < len(children):
            nxt = children[idx + 1]
            if nxt.tag == qn("w:p") and _get_paragraph_text(nxt) == caption_text:
                return child, nxt
    return None, None


def _set_cell_text_preserving_style(tc_el, text: str, style_id: str) -> None:
    """
    Replace text inside a <w:tc> while preserving <w:tcPr> and paragraph <w:pPr>.
    Strips any direct run <w:rPr> overrides so all styling comes strictly from styles.xml.
    """
    paragraphs = tc_el.findall(qn("w:p"))
    if not paragraphs:
        p_el = OxmlElement("w:p")
        tc_el.append(p_el)
    else:
        p_el = paragraphs[0]
        for extra_p in paragraphs[1:]:
            tc_el.remove(extra_p)

    # Ensure pPr has the approved pStyle
    p_pr = p_el.find(qn("w:pPr"))
    if p_pr is None:
        p_pr = OxmlElement("w:pPr")
        p_el.insert(0, p_pr)
    p_style = p_pr.find(qn("w:pStyle"))
    if p_style is None:
        p_style = OxmlElement("w:pStyle")
        p_pr.insert(0, p_style)
    p_style.set(qn("w:val"), style_id)

    # Remove existing runs/content nodes (keep pPr)
    for child in list(p_el):
        if child.tag != qn("w:pPr"):
            p_el.remove(child)

    run = OxmlElement("w:r")
    t_el = OxmlElement("w:t")
    t_el.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t_el.text = str(text if text is not None else "")
    run.append(t_el)
    p_el.append(run)


def _resize_row_cells(tr_el, target_cols: int) -> List[object]:
    """Adjust a <w:tr> to have exactly `target_cols` cells by cloning/trimming <w:tc>."""
    cells = tr_el.findall(qn("w:tc"))
    if not cells:
        raise ValueError("Baris prototaip jadual tidak mengandungi sel <w:tc>.")
    template_tc = cells[-1]
    while len(cells) < target_cols:
        new_tc = copy.deepcopy(template_tc)
        tr_el.append(new_tc)
        cells.append(new_tc)
    while len(cells) > target_cols:
        extra = cells.pop()
        tr_el.remove(extra)
    return cells


def _resize_tbl_grid(tbl_el, target_cols: int) -> None:
    """Keep <w:tblGrid> column count aligned with `target_cols`."""
    tbl_grid = tbl_el.find(qn("w:tblGrid"))
    if tbl_grid is None:
        return
    grid_cols = tbl_grid.findall(qn("w:gridCol"))
    if not grid_cols:
        return
    template_col = grid_cols[-1]
    while len(grid_cols) < target_cols:
        new_col = copy.deepcopy(template_col)
        tbl_grid.append(new_col)
        grid_cols.append(new_col)
    while len(grid_cols) > target_cols:
        extra = grid_cols.pop()
        tbl_grid.remove(extra)


def _style_id_for_name(doc: Document, style_name: str) -> str:
    return doc.styles[style_name].style_id


def find_existing_section_heading(doc_path: str | Path, target_text: str) -> Optional[str]:
    """Return the matched existing section heading text if target_text already exists in doc_path."""
    clean = str(target_text or "").strip()
    if not clean:
        return None
    doc = Document(str(doc_path))
    style_map = _resolve_style_map(doc)
    el = _find_section_heading_el(doc.element.body, style_map, clean)
    return _get_paragraph_text(el) if el is not None else None


def auto_heal_document(doc_path: str | Path, baseline_body_count: int = 0) -> Dict[str, object]:
    """
    Pre-export self-healing pass on AI-added elements:
      1. Prune empty AI-added headings (Heading 1..3 with no content underneath).
      2. Apply deterministic DBP auto-normalization across AI-added paragraphs & cloned tables.
    Never touches pre-existing JDN boilerplate when baseline_body_count > 0.
    """
    doc = Document(str(doc_path))
    body = doc.element.body
    style_map = _resolve_style_map(doc)
    whitelist = set(APPROVED_KRISA_STYLES)
    pruned_headings: List[str] = []
    dbp_fixes: List[Dict[str, str]] = []
    modified = False

    def _is_ai_tbl(tbl_el) -> bool:
        for p_el in tbl_el.findall(f".//{qn('w:p')}"):
            if _get_p_style_name(p_el, style_map) in ("KRISA_TableHeader", "KRISA_TableText", "KRISA_Body"):
                return True
        return False

    # Pass 1: Prune empty AI-added headings (iterate until stable in case of chained empty headings)
    # Never prune headings that have real structural violations (manual numbering or skipped level)
    while True:
        children = list(body)
        removed_any = False
        last_level = 0
        for idx, child in enumerate(children):
            if child.tag != qn("w:p"):
                continue
            st = _get_p_style_name(child, style_map)
            if st not in ("Heading 1", "Heading 2", "Heading 3"):
                continue
            txt = _get_paragraph_text(child)
            if not txt:
                continue
            level = int(st.split()[-1])
            has_structural_violation = bool(MANUAL_HEADING_NUMBERING_RE.match(txt)) or (
                last_level > 0 and level > last_level + 1
            )
            last_level = level
            if has_structural_violation:
                continue
            nxt_el = None
            for j in range(idx + 1, len(children)):
                el = children[j]
                if el.tag == qn("w:sectPr"):
                    break
                if el.tag == qn("w:tbl"):
                    nxt_el = el
                    break
                if el.tag == qn("w:p") and _get_paragraph_text(el):
                    nxt_el = el
                    break
            is_empty = False
            if nxt_el is None:
                is_empty = True
            elif nxt_el.tag == qn("w:p"):
                nxt_st = _get_p_style_name(nxt_el, style_map)
                nxt_txt = _get_paragraph_text(nxt_el)
                if nxt_txt.lower() == "lampiran" or nxt_st.lower().startswith("style"):
                    is_empty = True
                elif nxt_st in ("Heading 1", "Heading 2", "Heading 3") and int(nxt_st.split()[-1]) <= level:
                    is_empty = True
            if is_empty:
                body.remove(child)
                pruned_headings.append(txt)
                removed_any = True
                modified = True
                break
        if not removed_any:
            break

    # Pass 2: DBP auto-normalization on AI-added paragraphs & AI-cloned tables
    for child in list(body):
        if child.tag == qn("w:p"):
            st = _get_p_style_name(child, style_map)
            if baseline_body_count > 0 and st not in whitelist:
                continue
            txt = _get_paragraph_text(child)
            if not txt:
                continue
            norm, fixes = auto_normalize_dbp(txt)
            if fixes and norm != txt:
                _replace_paragraph_text_preserving_format(child, norm)
                dbp_fixes.extend(fixes)
                modified = True
        elif child.tag == qn("w:tbl"):
            if baseline_body_count > 0 and not _is_ai_tbl(child):
                continue
            for p_el in child.findall(f".//{qn('w:p')}"):
                txt = _get_paragraph_text(p_el)
                if not txt:
                    continue
                norm, fixes = auto_normalize_dbp(txt)
                if fixes and norm != txt:
                    _replace_paragraph_text_preserving_format(p_el, norm)
                    dbp_fixes.extend(fixes)
                    modified = True

    if modified:
        doc.save(str(doc_path))
    return {
        "pruned_empty_headings": pruned_headings,
        "dbp_fixes": dbp_fixes,
    }


def add_styled_heading(
    doc_path: str | Path,
    level: int,
    text: str,
    target_section: str = "",
) -> Dict[str, object]:
    """Add a styled Heading 1..3 paragraph to the working KRISA document (in-place if target_section matches)."""
    if level not in (1, 2, 3):
        raise ValueError("Tahap tajuk (level) mestilah 1, 2, atau 3 sahaja.")
    clean_text = str(text or "").strip()
    if not clean_text:
        raise ValueError("Teks tajuk tidak boleh kosong.")
    clean_text, auto_fixes = auto_normalize_dbp(clean_text)

    doc = Document(str(doc_path))
    style_name = f"Heading {level}"
    p_el = _make_styled_p_el(doc, clean_text, style_name)
    matched = _insert_elements_in_section(doc, [p_el], target_section=target_section)
    doc.save(str(doc_path))
    return {
        "style": style_name,
        "level": level,
        "text": clean_text,
        "matched_section": matched,
        "auto_fixes": auto_fixes,
    }


def add_styled_paragraph(
    doc_path: str | Path,
    text: str,
    style_role: str = "body",
    target_section: str = "",
) -> Dict[str, object]:
    """Add a styled KRISA paragraph ('body', 'bullet', or 'note') in-place under target_section."""
    role = str(style_role or "body").strip().lower()
    if role not in STYLE_ROLE_MAP:
        valid = ", ".join(STYLE_ROLE_MAP.keys())
        raise ValueError(f"style_role tidak sah: '{style_role}'. Pilihan sah: {valid}")
    clean_text = str(text or "").strip()
    if not clean_text:
        raise ValueError("Teks perenggan tidak boleh kosong.")
    clean_text, auto_fixes = auto_normalize_dbp(clean_text)

    style_name = STYLE_ROLE_MAP[role]
    doc = Document(str(doc_path))
    body = doc.element.body
    style_map = _resolve_style_map(doc)
    if target_section:
        heading_el = _find_section_heading_el(body, style_map, target_section)
        if heading_el is not None:
            norm_clean = re.sub(r"\s+", " ", clean_text).strip().lower()
            if _has_duplicate_paragraph_under_heading(body, heading_el, style_map, norm_clean):
                return {
                    "added": "paragraph",
                    "skipped_duplicate": True,
                    "style": style_name,
                    "chars": len(clean_text),
                    "matched_section": _normalize_heading_text(_get_paragraph_text(heading_el)),
                    "auto_fixes": auto_fixes,
                }
    p_el = _make_styled_p_el(doc, clean_text, style_name)
    matched = _insert_elements_in_section(doc, [p_el], target_section=target_section)
    doc.save(str(doc_path))
    return {
        "style": style_name,
        "style_role": role,
        "length": len(clean_text),
        "matched_section": matched,
        "auto_fixes": auto_fixes,
    }


def _find_best_data_table(body) -> Optional[object]:
    """
    For official JDN .docx templates (which have no synthetic 'Jadual 0' prototype),
    locate a clean multi-column content table (>=3 cols, >=2 rows) to deepcopy.
    Falls back to any table with >=2 rows if none has >=3 cols.
    """
    fallback = None
    for child in body:
        if child.tag != qn("w:tbl"):
            continue
        rows = child.findall(qn("w:tr"))
        if len(rows) < 2:
            continue
        hdr_cells = rows[0].findall(qn("w:tc"))
        data_cells = rows[1].findall(qn("w:tc"))
        if len(hdr_cells) >= 3 and len(data_cells) >= 3:
            return child
        if fallback is None and hdr_cells and data_cells:
            fallback = child
    return fallback


def _build_default_figure_tbl() -> object:
    """Create a clean bordered 1x1 KRISA figure frame XML when no prototype figure exists."""
    return parse_xml(
        f"""
        <w:tbl {nsdecls("w")}>
            <w:tblPr>
                <w:jc w:val="center"/>
                <w:tblBorders>
                    <w:top w:val="single" w:sz="8" w:space="0" w:color="8FAADC"/>
                    <w:left w:val="single" w:sz="8" w:space="0" w:color="8FAADC"/>
                    <w:bottom w:val="single" w:sz="8" w:space="0" w:color="8FAADC"/>
                    <w:right w:val="single" w:sz="8" w:space="0" w:color="8FAADC"/>
                </w:tblBorders>
            </w:tblPr>
            <w:tblGrid><w:gridCol w:w="8640"/></w:tblGrid>
            <w:tr>
                <w:trPr><w:cantSplit/></w:trPr>
                <w:tc>
                    <w:tcPr>
                        <w:shd w:val="clear" w:color="auto" w:fill="F8FAFC"/>
                        <w:tcMar>
                            <w:top w:w="160" w:type="dxa"/>
                            <w:bottom w:w="160" w:type="dxa"/>
                            <w:left w:w="160" w:type="dxa"/>
                            <w:right w:w="160" w:type="dxa"/>
                        </w:tcMar>
                    </w:tcPr>
                    <w:p><w:r><w:t></w:t></w:r></w:p>
                </w:tc>
            </w:tr>
        </w:tbl>
        """
    )


def clone_and_fill_table(
    doc_path: str | Path,
    caption: str,
    headers: List[str],
    rows: List[List[str]],
    table_number: int = 1,
    target_section: str = "",
) -> Dict[str, object]:
    """
    Deepcopy the template's approved example <w:tbl> XML, populate headers and rows
    strictly using KRISA_TableHeader / KRISA_TableText, and append a KRISA_Caption.
    """
    if not headers or not isinstance(headers, list):
        raise ValueError("headers mestilah senarai tidak kosong.")
    clean_caption = _strip_caption_prefix(caption, kind="table")
    if not clean_caption:
        raise ValueError("caption jadual tidak boleh kosong.")

    auto_fixes: List[Dict[str, str]] = []
    clean_caption, cap_fixes = auto_normalize_dbp(clean_caption)
    auto_fixes.extend(cap_fixes)

    norm_headers: List[str] = []
    for h in headers:
        nh, hf = auto_normalize_dbp(str(h))
        norm_headers.append(nh)
        auto_fixes.extend(hf)

    norm_rows: List[List[str]] = []
    for row_vals in (rows if isinstance(rows, list) else []):
        norm_row: List[str] = []
        for val in row_vals:
            nv, vf = auto_normalize_dbp(str(val))
            norm_row.append(nv)
            auto_fixes.extend(vf)
        norm_rows.append(norm_row)

    doc = Document(str(doc_path))
    body = doc.element.body
    proto_tbl, _proto_cap = _find_prototype_block(body, PROTO_TABLE_CAPTION)
    if proto_tbl is None:
        proto_tbl = _find_best_data_table(body)
    if proto_tbl is None:
        raise RuntimeError("Jadual prototaip KRISA tidak dijumpai dalam templat.")

    cloned_tbl = copy.deepcopy(proto_tbl)
    tr_list = cloned_tbl.findall(qn("w:tr"))
    if len(tr_list) < 2:
        raise RuntimeError("Jadual prototaip KRISA mesti mempunyai sekurang-kurangnya 2 baris (header + data).")

    proto_header_tr = tr_list[0]
    proto_data_tr_template = copy.deepcopy(tr_list[1])

    # Remove all existing data rows from cloned_tbl
    for existing_tr in tr_list[1:]:
        cloned_tbl.remove(existing_tr)

    num_cols = len(headers)
    _resize_tbl_grid(cloned_tbl, num_cols)

    hdr_style_id = _style_id_for_name(doc, "KRISA_TableHeader")
    body_style_id = _style_id_for_name(doc, "KRISA_TableText")

    # Populate header row preserving w:trPr, w:tcPr, shading, borders
    hdr_cells = _resize_row_cells(proto_header_tr, num_cols)
    for idx, hdr_text in enumerate(norm_headers):
        _set_cell_text_preserving_style(hdr_cells[idx], str(hdr_text), hdr_style_id)

    # Clone data row XML template for each row in rows[][]
    safe_rows = norm_rows
    for row_vals in safe_rows:
        new_tr = copy.deepcopy(proto_data_tr_template)
        data_cells = _resize_row_cells(new_tr, num_cols)
        for col_idx in range(num_cols):
            val = row_vals[col_idx] if col_idx < len(row_vals) else ""
            _set_cell_text_preserving_style(data_cells[col_idx], str(val), body_style_id)
        cloned_tbl.append(new_tr)

    # Apply full-width fixed geometry, proportional column widths, and high-contrast #1F4E79 header shading
    usable_width_dxa = _get_usable_width_dxa(doc)
    col_widths = _compute_proportional_col_widths(norm_headers, safe_rows, usable_width_dxa)
    _apply_full_width_table_geometry(cloned_tbl, col_widths, usable_width_dxa)

    # Deduplicate: if an existing cloned table with the same normalized caption exists, replace it in-place
    style_map = _resolve_style_map(doc)
    replaced_existing = False
    matched = None
    body_children = list(body)
    for idx, child in enumerate(body_children):
        if child.tag != qn("w:p"):
            continue
        if _get_p_style_name(child, style_map) != "KRISA_Caption":
            continue
        existing_txt = _get_paragraph_text(child)
        if existing_txt == PROTO_TABLE_CAPTION:
            continue
        if existing_txt.lower().startswith("jadual "):
            existing_clean = _strip_caption_prefix(existing_txt, kind="table")
            if existing_clean.lower() == clean_caption.lower() and idx + 1 < len(body_children):
                nxt = body_children[idx + 1]
                if nxt.tag == qn("w:tbl"):
                    nxt.addnext(cloned_tbl)
                    body.remove(nxt)
                    replaced_existing = True
                    if target_section:
                        h_el = _find_section_heading_el(body, style_map, target_section)
                        matched = _get_paragraph_text(h_el) if h_el is not None else None
                    break

    if not replaced_existing:
        # Malaysian JDN/KRISA standard: table caption goes immediately ABOVE the table
        caption_full = f"Jadual {table_number}: {clean_caption}"
        cap_el = _make_styled_p_el(doc, caption_full, "KRISA_Caption")
        matched = _insert_elements_in_section(doc, [cap_el, cloned_tbl], target_section=target_section)

    total_tables = _renumber_table_captions(body, style_map)
    # Find the final renumbered caption for this table
    final_caption = f"Jadual {total_tables}: {clean_caption}"
    for child in body:
        if child.tag == qn("w:p") and _get_p_style_name(child, style_map) == "KRISA_Caption":
            t = _get_paragraph_text(child)
            if t.lower().startswith("jadual ") and _strip_caption_prefix(t, kind="table").lower() == clean_caption.lower():
                final_caption = t
                break

    doc.save(str(doc_path))
    return {
        "caption": final_caption,
        "columns": num_cols,
        "rows": len(safe_rows),
        "col_widths_dxa": col_widths,
        "usable_width_dxa": usable_width_dxa,
        "replaced_existing": replaced_existing,
        "matched_section": matched,
        "auto_fixes": auto_fixes,
    }


def clone_and_insert_figure(
    doc_path: str | Path,
    caption: str,
    figure_number: int = 1,
    image_path: str = "",
    description: str = "",
    target_section: str = "",
) -> Dict[str, object]:
    """
    Deepcopy the template's approved example figure block XML, insert a validated
    local image (if provided) or a clean description frame, and place Rajah caption below it.
    """
    clean_caption = _strip_caption_prefix(caption, kind="figure")
    if not clean_caption:
        raise ValueError("caption rajah tidak boleh kosong.")

    doc = Document(str(doc_path))
    body = doc.element.body
    proto_fig, _proto_cap = _find_prototype_block(body, PROTO_FIGURE_CAPTION)
    if proto_fig is not None:
        cloned_fig = copy.deepcopy(proto_fig)
    else:
        cloned_fig = _build_default_figure_tbl()

    caption_full = f"Rajah {figure_number}: {clean_caption}"
    cap_el = _make_styled_p_el(doc, caption_full, "KRISA_Caption")
    matched = _insert_elements_in_section(doc, [cloned_fig, cap_el], target_section=target_section)

    # Access the newly inserted table via python-docx Table wrapper so add_picture works cleanly
    inserted_table = Table(cloned_fig, doc)
    cell = inserted_table.rows[0].cells[0]
    p = cell.paragraphs[0]
    p.style = doc.styles["KRISA_Body"]
    p.text = ""

    image_inserted = False
    clean_img = str(image_path or "").strip()
    if clean_img:
        img_p = Path(clean_img).resolve()
        if not img_p.is_file():
            raise FileNotFoundError(f"Fail imej tidak dijumpai: '{clean_img}'")
        if img_p.suffix.lower() not in ALLOWED_IMAGE_EXTS:
            raise ValueError(f"Format imej tidak disokong: '{img_p.suffix}'.")
        run = p.add_run()
        run.add_picture(str(img_p), width=Inches(4.8))
        image_inserted = True
    else:
        desc_text = str(description or "").strip() or f"Ilustrasi: {clean_caption}"
        p.text = desc_text

    doc.save(str(doc_path))
    return {
        "caption": caption_full,
        "image_inserted": image_inserted,
        "matched_section": matched,
    }


_JDN_EXAMPLE_PARA_RE = re.compile(r"^\s*contoh\s+\S+", re.IGNORECASE)
_JDN_SAMPLE_TABLE_MARKERS = (
    "bahagian pengurusan perubahan",
    "kkm",
    "mampu",
)


def _is_ai_cloned_table_el(tbl_el, style_map: Dict[str, str]) -> bool:
    for p_el in tbl_el.findall(f".//{qn('w:p')}"):
        st = _get_p_style_name(p_el, style_map)
        if st in ("KRISA_TableHeader", "KRISA_TableText"):
            return True
    return False


def _is_protected_frontmatter_table(tbl_el) -> bool:
    """Return True for cover metadata, Semakan/Pengesahan, Kawalan/Pindaan Dokumen, and signature tables."""
    txt = " ".join(
        (t.text or "") for t in tbl_el.findall(f".//{qn('w:t')}")
    ).lower()
    return any(
        kw in txt
        for kw in (
            "nama agensi",
            "tarikh dokumen",
            "disediakan oleh",
            "disemak oleh",
            "disahkan oleh",
            "dokumen disemak",
            "dokumen disahkan",
            "semakan dokumen",
            "pengesahan dokumen",
            "kawalan dokumen",
            "ringkasan pindaan",
            "senarai perubahan",
            "pindaan dokumen",
            "no. versi",
            "tandatangan",
            "penerimaan sistem",
        )
    )


def strip_prototype_blocks(doc_path: str | Path, output_path: Optional[str | Path] = None) -> Path:
    """
    Strip the master template's example table/figure prototypes and leftover JDN
    'Contoh ...' example tables (e.g. KKM / MAMPU sample tables) before final export.
    """
    doc = Document(str(doc_path))
    body = doc.element.body
    style_map = _resolve_style_map(doc)

    for proto_caption in (PROTO_TABLE_CAPTION, PROTO_FIGURE_CAPTION):
        proto_tbl, proto_cap = _find_prototype_block(body, proto_caption)
        if proto_tbl is not None and proto_tbl.getparent() is not None:
            proto_tbl.getparent().remove(proto_tbl)
        if proto_cap is not None and proto_cap.getparent() is not None:
            proto_cap.getparent().remove(proto_cap)

    # Safety cleanup if prototype figure marker somehow remained
    for p in list(doc.paragraphs):
        if PROTO_FIGURE_MARKER in (p.text or ""):
            p._element.getparent().remove(p._element)

    # Strip leftover official JDN 'Contoh ...' example paragraphs and their adjacent non-AI example tables
    children = list(body)
    to_remove_tbls = set()
    to_remove_paras = []
    for idx, el in enumerate(children):
        if el.tag == qn("w:p"):
            st = _get_p_style_name(el, style_map)
            if st in ("KRISA_Body", "KRISA_Bullet", "KRISA_Note", "KRISA_Caption"):
                continue
            txt = _get_paragraph_text(el)
            if txt and _JDN_EXAMPLE_PARA_RE.match(txt) and len(txt) <= 120:
                # Look ahead past empty paragraphs for an immediately following JDN example table
                next_tbl = None
                for nxt in children[idx + 1 :]:
                    if nxt.tag == qn("w:tbl"):
                        if not _is_ai_cloned_table_el(nxt, style_map) and not _is_protected_frontmatter_table(nxt):
                            next_tbl = nxt
                        break
                    if nxt.tag == qn("w:p"):
                        if _get_paragraph_text(nxt):
                            break
                        continue
                    break
                if next_tbl is not None:
                    to_remove_paras.append(el)
                    to_remove_tbls.add(next_tbl)
        elif el.tag == qn("w:tbl"):
            if not _is_ai_cloned_table_el(el, style_map) and not _is_protected_frontmatter_table(el):
                tbl_txt = " ".join((t.text or "") for t in el.findall(f".//{qn('w:t')}")).lower()
                if any(m in tbl_txt for m in _JDN_SAMPLE_TABLE_MARKERS):
                    to_remove_tbls.add(el)

    for p_el in to_remove_paras:
        _safe_remove_or_clear_paragraph(body, p_el)
    for tbl_el in to_remove_tbls:
        if tbl_el.getparent() is body:
            body.remove(tbl_el)

    dest = Path(output_path) if output_path else Path(doc_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(dest))
    return dest


def verify_docx_xml_integrity(
    doc_path: str | Path,
    is_official: bool = False,
    auto_repair: bool = True,
) -> List[str]:
    """
    Fast pre-export OOXML structural integrity self-check:
      1. Valid ZIP archive with word/document.xml and opens cleanly in python-docx.
      2. Zero empty <w:tc> cells (auto-repaired if auto_repair=True).
      3. Every AI-cloned table has len(tblGrid/gridCol) == len(row/tc) and tblW == sum(gridCol).
      4. Zero orphaned 'NAMA SISTEM' cover placeholders on official JDN templates.
    Returns list of error messages (empty list == 100% healthy).
    """
    p = Path(doc_path)
    errors: List[str] = []
    if not p.is_file() or not zipfile.is_zipfile(str(p)):
        return [f"Fail '{p.name}' bukan arkib ZIP/.docx yang sah."]
    try:
        with zipfile.ZipFile(str(p), "r") as zf:
            if "word/document.xml" not in zf.namelist():
                return [f"Arkib '{p.name}' tidak mengandungi word/document.xml."]
    except Exception as exc:
        return [f"Gagal membuka arkib ZIP '{p.name}': {exc}"]

    try:
        doc = Document(str(p))
    except Exception as exc:
        return [f"python-docx gagal membuka '{p.name}': {exc}"]

    body = doc.element.body
    style_map = _resolve_style_map(doc)
    repaired = False

    # Check 2: Zero empty <w:tc> cells
    for tc_el in body.findall(f".//{qn('w:tc')}"):
        if not tc_el.findall(qn("w:p")):
            if auto_repair:
                tc_el.append(OxmlElement("w:p"))
                repaired = True
            else:
                errors.append("Sel jadual <w:tc> kosong tanpa <w:p> dikesan.")

    # Check 3: AI-cloned table gridCol == row tc count and tblW == sum(gridCol)
    for t_idx, tbl_el in enumerate(body.findall(qn("w:tbl")), start=1):
        is_ai_tbl = any(
            _get_p_style_name(p_el, style_map) in ("KRISA_TableHeader", "KRISA_TableText")
            for p_el in tbl_el.findall(f".//{qn('w:p')}")
        )
        if not is_ai_tbl:
            continue
        tbl_grid = tbl_el.find(qn("w:tblGrid"))
        grid_cols = tbl_grid.findall(qn("w:gridCol")) if tbl_grid is not None else []
        col_count = len(grid_cols)
        if col_count == 0:
            errors.append(f"Jadual AI #{t_idx} tidak mempunyai <w:gridCol>.")
            continue
        grid_sum = sum(int(gc.get(qn("w:w")) or 0) for gc in grid_cols)
        tbl_pr = tbl_el.find(qn("w:tblPr"))
        tbl_w_el = tbl_pr.find(qn("w:tblW")) if tbl_pr is not None else None
        tbl_w_val = int(tbl_w_el.get(qn("w:w")) or 0) if tbl_w_el is not None else 0
        if tbl_w_val != grid_sum:
            errors.append(f"Jadual AI #{t_idx}: tblW ({tbl_w_val}) != jumlah gridCol ({grid_sum}).")
        for r_idx, tr_el in enumerate(tbl_el.findall(qn("w:tr")), start=1):
            tc_count = len(tr_el.findall(qn("w:tc")))
            if tc_count != col_count:
                errors.append(f"Jadual AI #{t_idx} baris {r_idx}: {tc_count} sel != {col_count} gridCol.")

    # Check 4: Zero orphaned NAMA SISTEM on official cover pages
    if is_official:
        for p_el in body.findall(qn("w:p"))[:20]:
            norm_p = _normalize_heading_text(_get_paragraph_text(p_el)).lower()
            if norm_p == "nama sistem" or norm_p.startswith("nama sistem (sertakan nama modul"):
                errors.append("Placeholder muka hadapan 'NAMA SISTEM' belum diganti.")
                break

    if repaired:
        doc.save(str(p))
    return errors
