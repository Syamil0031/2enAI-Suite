"""
Post-Generation KRISA Compliance Linter (`validate_krisa_doc`) + Fail-Open RSI Client.

Scans a .docx XML structure and blocks export if any of the 8 compliance rules fail:
  1. Forbidden 'Normal' style on non-empty body paragraphs or table cells.
  2. Direct run-level <w:rPr> overrides (<w:rFonts>, <w:sz>, <w:szCs>, <w:color>).
  3. Invalid style names outside the approved KRISA style whitelist.
  4. Missing captions (table or figure block lacking adjacent KRISA_Caption).
  5. Skipped heading levels (e.g., Heading 1 -> Heading 3 without Heading 2).
  6. Manual heading numbering (e.g., '1. ', '1.1 ', '2.3.1 ', 'Bab 1:').
  7. Unreplaced placeholders ({{...}}, <PLACEHOLDER>, [TODO], [ISI ...], TBD).
  8. Indonesian / non-DBP terminology (fail-open call to rsi-service :8002 + local DBP map).
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import httpx
from docx import Document
from docx.oxml.ns import qn

from build_sample_templates import (
    APPROVED_KRISA_STYLES,
    PROTO_FIGURE_CAPTION,
    PROTO_TABLE_CAPTION,
)

# Direct run formatting tags forbidden outside styles.xml
FORBIDDEN_RUN_OVERRIDE_TAGS = frozenset(
    {
        qn("w:rFonts"),
        qn("w:sz"),
        qn("w:szCs"),
        qn("w:color"),
    }
)

MANUAL_HEADING_NUMBERING_RE = re.compile(
    r"^\s*(?:(?:\d+(?:\.\d+)*[.)]?)\s+|bab\s+\d+\s*[:.-]?\s*)",
    re.IGNORECASE,
)

PLACEHOLDER_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("jinja_placeholder", re.compile(r"\{\{.*?\}\}")),
    ("angle_placeholder", re.compile(r"<\s*PLACEHOLDER\s*>", re.IGNORECASE)),
    ("todo_token", re.compile(r"\[\s*TODO\b[^\]]*\]", re.IGNORECASE)),
    ("isi_token", re.compile(r"\[\s*ISI\b[^\]]*\]", re.IGNORECASE)),
    ("tbd_token", re.compile(r"\bTBD\b")),
)

# Deterministic local Indonesian / non-DBP -> DBP Malaysia terminology map
INDONESIAN_TO_DBP_MAP: Dict[str, str] = {
    "perangkat lunak": "perisian",
    "tahap impak sedang": "tahap impak sederhana",
    "impak sedang": "impak sederhana",
    "kebarangkalian sedang": "kebarangkalian sederhana",
    "peraturan berlaku": "peraturan berkuat kuasa",
    "pihak berwenang": "pihak berkuasa",
    "bertanggung jawab": "bertanggungjawab",
    "pengambilan keputusan": "membuat keputusan",
    "sumber daya": "sumber",
    "alur kerja": "aliran kerja",
    "kerangka waktu": "tempoh masa",
    "resmi": "rasmi",
    "kebijakan": "dasar",
    "kantor": "pejabat",
    "anggaran": "belanjawan",
    "implementasi": "pelaksanaan",
    "informasi": "maklumat",
    "evaluasi": "penilaian",
    "aktivitas": "aktiviti",
    "kualitas": "kualiti",
    "efektif": "berkesan",
    "pengelolaan": "pengurusan",
    "mengelola": "mengurus",
    "perencanaan": "perancangan",
    "peninjauan": "semakan",
    "penerapan": "pelaksanaan",
    "ketersediaan": "kebolehsediaan",
    "berbasis": "berasaskan",
    "dukungan": "sokongan",
    "tampilan": "paparan",
    "kinerja": "prestasi",
    "keamanan": "keselamatan",
    "unduh": "muat turun",
    "unggah": "muat naik",
    "mencakupkan": "merangkumi",
    "mencakup": "merangkumi",
    "kegiatan": "aktiviti",
    "pengawasan": "pemantauan",
    "otomatis": "automatik",
    "diperkirakan": "dianggarkan",
    "perkiraan": "anggaran",
    "pengembangan": "pembangunan",
    "dikembangkan": "dibangunkan",
    "dikerjakan": "dilaksanakan",
    "pengerjaan": "pelaksanaan",
    "dilaksanasakan": "dilaksanakan",
    "keberlanjutan": "kesinambungan",
    "kompnen": "komponen",
    "lainnya": "lain",
    "pengembalian": "pemulangan",
    "perawatan": "penyelenggaraan",
    "arsitektur": "arkitektur",
    "kode": "kod",
    "metode": "kaedah",
    "komentar": "komen",
    "keakuratan": "ketepatan",
    "bagian": "bahagian",
    "kontak": "hubungan",
    "penanganan": "pengendalian",
    "mengevaluasi": "menilai",
    "non-fungsional": "bukan fungsian",
    "komplit": "lengkap",
    "sejalan": "selari",
    "dimulai": "dimulakan",
    "diuktik": "disahkan",
    "keparikan": "keterukan",
    "faktor hambatan": "faktor penghalang",
    "hambatan": "halangan",
}

OFFICIAL_ACRONYM_CORRECTIONS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"\bData\s+Dictionary\s+Standard\s+Approach\b", re.IGNORECASE),
        "Data Dictionary Sektor Awam",
    ),
    (
        re.compile(r"\bSistem\s+Maklumat\s+Rakyat\b", re.IGNORECASE),
        "Human Resource Management Information System (HRMIS)",
    ),
    (
        re.compile(r"\bujian\s+pemboleh\s+ubah\b", re.IGNORECASE),
        "Ujian Penerimaan Sementara",
    ),
    (
        re.compile(r"\bSistem\s+Maklumat\s+Kod(?:e)?\s+Bajet\b", re.IGNORECASE),
        "Integrated Government Financial and Management Accounting System (iGFMAS)",
    ),
)

_DATE_PREPOSITION_RE = re.compile(
    r"\b(di)\s+(\d{1,2}\s+(?:Januari|Februari|Mac|April|Mei|Jun|Julai|Ogos|September|Oktober|November|Disember))\b",
    re.IGNORECASE,
)

_LOCAL_ID_WORD_RE = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in sorted(INDONESIAN_TO_DBP_MAP.keys(), key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
_DUP_DAN_WORD_RE = re.compile(r"\b([A-Za-zÀ-ÿ]{3,})\s+dan\s+\1\b", re.IGNORECASE)
_DUP_CONSEC_WORD_RE = re.compile(r"\b([A-Za-zÀ-ÿ]{2,})\s+\1\b", re.IGNORECASE)

_MALAY_NUM_WORDS: Tuple[Tuple[str, str], ...] = (
    ("empat puluh", "40"),
    ("tiga puluh", "30"),
    ("dua puluh", "20"),
    ("lima puluh", "50"),
    ("lapan belas", "18"),
    ("dua belas", "12"),
    ("sebelas", "11"),
    ("sepuluh", "10"),
    ("sembilan", "9"),
    ("lapan", "8"),
    ("tujuh", "7"),
    ("enam", "6"),
    ("lima", "5"),
    ("empat", "4"),
    ("tiga", "3"),
    ("dua", "2"),
    ("satu", "1"),
)
_CURRENCY_CLAIM_RE = re.compile(
    r"\bRM\s*(\d+(?:[.,]\d+)?)(?:\s*(juta|ribu|bilion|million|k|m))?\b",
    re.IGNORECASE,
)
_HEADCOUNT_CLAIM_RE = re.compile(r"\b(\d+)\s+orang\b", re.IGNORECASE)
_PERCENT_CLAIM_RE = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(%|peratus\b)", re.IGNORECASE)
_DURATION_CLAIM_RE = re.compile(r"\b(\d+)\s+bulan\b", re.IGNORECASE)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_META_SOURCE_LEAK_RE = re.compile(
    r"(?:tidak\s+disebut\s+secara\s+eksplisit|tidak\s+dinyatakan\s+dalam\s+sumber|"
    r"\bdalam\s+sumber\b|\bdalam\s+transkrip\b|\bberdasarkan\s+transkrip\b|"
    r"tidak\s+ditemui\s+dalam\s+lampiran|not\s+mentioned\s+in\s+the\s+source)",
    re.IGNORECASE,
)


def strip_meta_source_lines(text: str) -> str:
    """Drop sentences/bullets that leak meta-references to the prompt/source/transcript."""
    raw = str(text or "").strip()
    if not raw:
        return ""
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(raw) if s.strip()]
    kept = [s for s in sentences if not _META_SOURCE_LEAK_RE.search(s)]
    return " ".join(kept).strip()


def _normalize_source_for_grounding(source_text: str) -> str:
    """Lowercase source and append digit equivalents for Malay number words."""
    s = re.sub(r"\s+", " ", str(source_text or "").lower()).strip()
    extras: List[str] = []
    for word, digit in _MALAY_NUM_WORDS:
        if word in s:
            extras.append(s.replace(word, digit))
    return s + (" " + " ".join(extras) if extras else "")


def check_source_grounding(text: str, source_text: str) -> List[str]:
    """
    Deterministic numeric/currency/headcount grounding check against attached source_text.
    Returns a deduplicated list of concise violation strings (empty if grounded or no source_text).
    """
    if not text or not source_text or not str(source_text).strip():
        return []

    norm_src = _normalize_source_for_grounding(source_text)
    compact_src = re.sub(r"\s+", "", norm_src.replace(",", ""))
    warnings: List[str] = []
    seen: Set[str] = set()

    def _add(msg: str) -> None:
        if msg not in seen:
            seen.add(msg)
            warnings.append(msg)

    # 1. Currency amounts (RM ...)
    for m in _CURRENCY_CLAIM_RE.finditer(text):
        raw = m.group(0).strip()
        num = m.group(1).replace(",", "")
        unit = (m.group(2) or "").lower()
        target_compact = f"rm{num}{unit}"
        if target_compact not in compact_src:
            _add(f"Ungrounded currency '{raw}' not found in attached source")

    # 2. Explicit headcounts (<N> orang)
    for m in _HEADCOUNT_CLAIM_RE.finditer(text):
        raw = m.group(0).strip()
        num = m.group(1)
        if not any(f"{num} {u}" in norm_src for u in ("orang", "ahli", "personel", "kakitangan", "pegawai")):
            _add(f"Ungrounded headcount '{raw}' not found in attached source")

    # 3. Percentages (<N>% / <N> peratus)
    for m in _PERCENT_CLAIM_RE.finditer(text):
        raw = m.group(0).strip()
        num = m.group(1).replace(",", "")
        if f"{num}%" not in compact_src and f"{num} peratus" not in norm_src and f"{num}peratus" not in compact_src:
            _add(f"Ungrounded percentage '{raw}' not found in attached source")

    # 4. Month durations (<N> bulan)
    for m in _DURATION_CLAIM_RE.finditer(text):
        raw = m.group(0).strip()
        num = m.group(1)
        if f"{num} bulan" not in norm_src and f"{num}bulan" not in compact_src:
            _add(f"Ungrounded duration '{raw}' not found in attached source")

    return warnings


def filter_ungrounded_text(text: str, source_text: str) -> Tuple[str, List[str]]:
    """
    Hard deterministic grounding filter: drops any sentence containing ungrounded
    currency, headcount, percentage, or month-duration claims not present in source_text.
    Returns (filtered_text, list_of_dropped_reasons).
    """
    raw = str(text or "").strip()
    if not raw or not source_text or not str(source_text).strip():
        return raw, []

    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(raw) if s.strip()]
    if not sentences:
        return "", []

    kept: List[str] = []
    dropped: List[str] = []
    for sent in sentences:
        violations = check_source_grounding(sent, source_text)
        if violations:
            dropped.extend(violations)
        else:
            kept.append(sent)

    return " ".join(kept).strip(), dropped


def _match_case(source: str, target: str) -> str:
    """Preserve ALL CAPS, Title Case, or lowercase from source onto target."""
    if source.isupper():
        return target.upper()
    if source[:1].isupper():
        return target[:1].upper() + target[1:]
    return target


def normalize_official_acronyms(text: str) -> Tuple[str, List[Dict[str, str]]]:
    """Deterministically fix known mis-expansions of Malaysian government acronyms."""
    if not text or not isinstance(text, str):
        return text or "", []
    fixes: List[Dict[str, str]] = []
    out = text
    for pat, replacement in OFFICIAL_ACRONYM_CORRECTIONS:
        def _repl_acr(match: re.Match[str], _rep: str = replacement) -> str:
            orig = match.group(0)
            fixes.append({"from": orig, "to": _rep})
            return _rep
        out = pat.sub(_repl_acr, out)
    return out, fixes


def auto_normalize_dbp(text: str) -> Tuple[str, List[Dict[str, str]]]:
    """
    Deterministically replace Indonesian / non-DBP terms with official DBP Malaysia equivalents
    using case-preserving word-boundary regexes, fix mis-expanded government acronyms,
    and normalize Malay date prepositions ('di 22 Disember' -> 'pada 22 Disember').
    Returns (normalized_text, list_of_applied_fixes).
    """
    if not text or not isinstance(text, str):
        return text or "", []
    fixes: List[Dict[str, str]] = []

    # 1. Fix known mis-expansions of official Malaysian government acronyms first
    normalized, acr_fixes = normalize_official_acronyms(text)
    fixes.extend(acr_fixes)

    def _repl(match: re.Match[str]) -> str:
        orig = match.group(1)
        replacement = _match_case(orig, INDONESIAN_TO_DBP_MAP[orig.lower()])
        fixes.append({"from": orig, "to": replacement})
        return replacement

    normalized = _LOCAL_ID_WORD_RE.sub(_repl, normalized)

    def _repl_date_prep(match: re.Match[str]) -> str:
        orig_prep = match.group(1)
        date_part = match.group(2)
        new_prep = _match_case(orig_prep, "pada")
        fixes.append({"from": match.group(0), "to": f"{new_prep} {date_part}"})
        return f"{new_prep} {date_part}"

    normalized = _DATE_PREPOSITION_RE.sub(_repl_date_prep, normalized)

    def _repl_dup_dan(match: re.Match[str]) -> str:
        orig = match.group(0)
        word = match.group(1)
        fixes.append({"from": orig, "to": word})
        return word

    def _repl_dup_word(match: re.Match[str]) -> str:
        orig = match.group(0)
        word = match.group(1)
        fixes.append({"from": orig, "to": word})
        return word

    normalized = _DUP_DAN_WORD_RE.sub(_repl_dup_dan, normalized)
    normalized = _DUP_CONSEC_WORD_RE.sub(_repl_dup_word, normalized)
    return normalized, fixes


def _get_p_text(p_el) -> str:
    return "".join(t.text or "" for t in p_el.findall(f".//{qn('w:t')}")).strip()


def _resolve_style_maps(doc: Document) -> Dict[str, str]:
    """Map style_id -> style.name for all styles in the document."""
    return {s.style_id: s.name for s in doc.styles}


def _get_p_style_name(p_el, style_id_to_name: Dict[str, str]) -> str:
    p_pr = p_el.find(qn("w:pPr"))
    if p_pr is None:
        return "Normal"
    p_style = p_pr.find(qn("w:pStyle"))
    if p_style is None:
        return "Normal"
    style_id = p_style.get(qn("w:val")) or ""
    return style_id_to_name.get(style_id, style_id or "Normal")


def _find_prototype_indices(children: List[Any]) -> Set[int]:
    """Identify indices of prototype tables and their prototype captions so working docs can lint cleanly."""
    proto_indices: Set[int] = set()
    for idx, child in enumerate(children):
        if child.tag == qn("w:tbl") and idx + 1 < len(children):
            nxt = children[idx + 1]
            if nxt.tag == qn("w:p") and _get_p_text(nxt) in (PROTO_TABLE_CAPTION, PROTO_FIGURE_CAPTION):
                proto_indices.add(idx)
                proto_indices.add(idx + 1)
    return proto_indices


def _check_run_overrides(p_el, location: str, errors: List[Dict[str, Any]]) -> None:
    for r_el in p_el.findall(qn("w:r")):
        r_pr = r_el.find(qn("w:rPr"))
        if r_pr is None:
            continue
        found_tags: List[str] = []
        for child in r_pr:
            if child.tag in FORBIDDEN_RUN_OVERRIDE_TAGS:
                found_tags.append(child.tag.split("}")[-1])
        if found_tags:
            errors.append(
                {
                    "code": "DIRECT_RUN_OVERRIDE",
                    "location": location,
                    "message": f"Larangan override terus pada run ({', '.join(sorted(set(found_tags)))}) di {location}.",
                }
            )
            return


def _check_placeholders(text: str, location: str, errors: List[Dict[str, Any]]) -> None:
    for token_name, pattern in PLACEHOLDER_PATTERNS:
        match = pattern.search(text)
        if match:
            errors.append(
                {
                    "code": "UNREPLACED_PLACEHOLDER",
                    "location": location,
                    "token": match.group(0),
                    "message": f"Placeholder belum diganti ({match.group(0)}) dikesan di {location} ({token_name}).",
                }
            )


def _check_rsi_and_dbp(
    full_text: str,
    rsi_service_url: str,
    errors: List[Dict[str, Any]],
    warnings: List[Dict[str, Any]],
) -> bool:
    """
    Fail-open check against rsi-service (:8002) + deterministic local DBP/Indonesian check.
    Returns rsi_checked (True if rsi-service responded cleanly, False if offline/unreachable).
    """
    rsi_checked = False
    clean_text = full_text.strip()
    if not clean_text:
        return False

    # 1. Fail-open HTTP call to rsi-service (:8002)
    base_url = (rsi_service_url or "").strip().rstrip("/")
    if base_url:
        try:
            resp = httpx.post(
                f"{base_url}/api/v1/rsi/normalize",
                json={
                    "text": clean_text[:6000],
                    "format": "plain",
                    "profiles": ["global_malay_dialects"],
                    "return_applied": True,
                },
                timeout=2.0,
            )
            if resp.status_code == 200:
                rsi_checked = True
                data = resp.json()
                for rule in data.get("applied_rules") or []:
                    src = rule.get("source_text", "")
                    tgt = rule.get("target_text", "")
                    if src and tgt and src.lower() != tgt.lower():
                        warnings.append(
                            {
                                "code": "RSI_TERMINOLOGY_SUGGESTION",
                                "source": src,
                                "suggested": tgt,
                                "message": f"RSI mencadangkan istilah '{tgt}' bagi menggantikan '{src}'.",
                            }
                        )
        except Exception:
            rsi_checked = False
            warnings.append(
                {
                    "code": "RSI_SERVICE_UNAVAILABLE",
                    "message": f"Perkhidmatan RSI ({base_url}) tidak dapat dicapai; semakan DBP tempatan digunakan (fail-open).",
                }
            )

    # 2. Deterministic local Indonesian / non-DBP check
    seen_terms: Set[str] = set()
    for match in _LOCAL_ID_WORD_RE.finditer(clean_text):
        word = match.group(1).lower()
        if word in seen_terms:
            continue
        seen_terms.add(word)
        dbp_equiv = INDONESIAN_TO_DBP_MAP[word]
        errors.append(
            {
                "code": "NON_DBP_TERMINOLOGY",
                "term": word,
                "suggested": dbp_equiv,
                "message": f"Istilah bukan DBP / Indonesia '{word}' dikesan. Gunakan istilah DBP rasmi: '{dbp_equiv}'.",
            }
        )

    return rsi_checked


def lint_krisa_document(
    docx_path: str | Path,
    rsi_service_url: Optional[str] = None,
    baseline_body_count: int = 0,
    approved_styles: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """
    Run all 8 KRISA compliance checks on a .docx file.
    When `baseline_body_count > 0` (official JDN templates), skips pre-existing
    cover/boilerplate elements and strictly lints all newly added session content.
    Returns {passed: bool, errors: list[dict], warnings: list[dict], rsi_checked: bool}.
    """
    effective_rsi_url = (
        rsi_service_url
        if rsi_service_url is not None
        else os.environ.get("RSI_SERVICE_URL", "http://127.0.0.1:8002")
    )

    doc = Document(str(docx_path))
    style_id_to_name = _resolve_style_maps(doc)
    effective_whitelist = set(APPROVED_KRISA_STYLES)
    if approved_styles:
        effective_whitelist.update(s for s in approved_styles if s != "Normal")

    body = doc.element.body
    children = list(body)
    proto_indices = _find_prototype_indices(children)

    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    collected_texts: List[str] = []

    last_heading_level = 0
    para_idx = 0
    tbl_idx = 0

    def _is_ai_cloned_table(tbl_el) -> bool:
        for p_el in tbl_el.findall(f".//{qn('w:p')}"):
            st = _get_p_style_name(p_el, style_id_to_name)
            if st in ("KRISA_TableHeader", "KRISA_TableText", "KRISA_Body"):
                return True
        return False

    def _next_meaningful_element(start_idx: int):
        for j in range(start_idx + 1, len(children)):
            if j in proto_indices:
                continue
            el = children[j]
            if el.tag == qn("w:sectPr"):
                return None
            if el.tag == qn("w:tbl"):
                return el
            if el.tag == qn("w:p") and _get_p_text(el):
                return el
        return None

    for idx, child in enumerate(children):
        if idx in proto_indices:
            continue
        if baseline_body_count > 0:
            if child.tag == qn("w:p"):
                st_check = _get_p_style_name(child, style_id_to_name)
                if st_check not in effective_whitelist:
                    continue
                # Official JDN templates (e.g. D06) may contain pre-existing Heading 1-3 with direct rPr overrides;
                # AI-added headings via add_styled_heading never emit rPr overrides.
                if st_check in ("Heading 1", "Heading 2", "Heading 3"):
                    has_jdn_rpr = any(
                        r_pr is not None and any(c.tag in FORBIDDEN_RUN_OVERRIDE_TAGS for c in r_pr)
                        for r_pr in (r.find(qn("w:rPr")) for r in child.findall(qn("w:r")))
                    )
                    if has_jdn_rpr:
                        continue
            elif child.tag == qn("w:tbl"):
                if not _is_ai_cloned_table(child):
                    continue
            else:
                continue

        if child.tag == qn("w:p"):
            para_idx += 1
            text = _get_p_text(child)
            loc = f"paragraph[{para_idx}]"
            if not text:
                continue

            collected_texts.append(text)
            style_name = _get_p_style_name(child, style_id_to_name)

            # Rule 1: Forbidden Normal style
            if style_name == "Normal":
                errors.append(
                    {
                        "code": "FORBIDDEN_NORMAL_STYLE",
                        "location": loc,
                        "message": f"Gaya 'Normal' dilarang pada {loc}: '{text[:40]}'.",
                    }
                )
            # Rule 3: Invalid style name
            elif style_name not in effective_whitelist:
                errors.append(
                    {
                        "code": "INVALID_STYLE_NAME",
                        "location": loc,
                        "style": style_name,
                        "message": f"Gaya '{style_name}' tidak termasuk dalam senarai gaya rasmi KRISA di {loc}.",
                    }
                )

            # Rule 2: Direct run overrides
            _check_run_overrides(child, loc, errors)

            # Rule 5 & 6: Heading hierarchy & manual numbering
            if style_name in ("Heading 1", "Heading 2", "Heading 3"):
                level = int(style_name.split()[-1])
                if last_heading_level > 0 and level > last_heading_level + 1:
                    errors.append(
                        {
                            "code": "SKIPPED_HEADING_LEVEL",
                            "location": loc,
                            "from_level": last_heading_level,
                            "to_level": level,
                            "message": f"Tahap tajuk melangkau dari Heading {last_heading_level} terus ke Heading {level} di {loc}.",
                        }
                    )
                last_heading_level = level

                if MANUAL_HEADING_NUMBERING_RE.match(text):
                    errors.append(
                        {
                            "code": "MANUAL_HEADING_NUMBERING",
                            "location": loc,
                            "text": text,
                            "message": f"Penomboran tajuk secara manual dilarang pada {loc}: '{text[:50]}'.",
                        }
                    )

                # Block empty AI-added headings (immediately followed by same/higher heading, LAMPIRAN, or EOF)
                nxt_el = _next_meaningful_element(idx)
                is_empty_heading = False
                if nxt_el is None:
                    is_empty_heading = True
                elif nxt_el.tag == qn("w:p"):
                    nxt_style = _get_p_style_name(nxt_el, style_id_to_name)
                    nxt_text = _get_p_text(nxt_el)
                    if nxt_text.lower() == "lampiran":
                        is_empty_heading = True
                    elif nxt_style in ("Heading 1", "Heading 2", "Heading 3"):
                        nxt_level = int(nxt_style.split()[-1])
                        if nxt_level <= level:
                            is_empty_heading = True
                    elif nxt_style.lower().startswith("style"):
                        is_empty_heading = True
                if is_empty_heading:
                    errors.append(
                        {
                            "code": "empty_heading",
                            "location": loc,
                            "text": text,
                            "message": f"Tajuk kosong tanpa perenggan atau jadual di bawahnya pada {loc}: '{text[:50]}'.",
                        }
                    )

            # Rule 7: Unreplaced placeholders
            _check_placeholders(text, loc, errors)

        elif child.tag == qn("w:tbl"):
            tbl_idx += 1
            tbl_loc = f"table[{tbl_idx}]"

            # Rule 4: Adjacent KRISA_Caption check (immediately before or after)
            has_caption = False
            for adj_idx in (idx - 1, idx + 1):
                if 0 <= adj_idx < len(children):
                    if adj_idx in proto_indices:
                        continue
                    adj = children[adj_idx]
                    if adj.tag == qn("w:p"):
                        adj_style = _get_p_style_name(adj, style_id_to_name)
                        adj_text = _get_p_text(adj)
                        if adj_style == "KRISA_Caption" and (
                            adj_text.startswith("Jadual ") or adj_text.startswith("Rajah ")
                        ):
                            has_caption = True
                            break
            if not has_caption:
                errors.append(
                    {
                        "code": "MISSING_CAPTION",
                        "location": tbl_loc,
                        "message": f"Blok jadual/rajah di {tbl_loc} tiada kapsyen bersebelahan bergaya KRISA_Caption ('Jadual ...' / 'Rajah ...').",
                    }
                )

            # Inspect all cell paragraphs for Rule 1, 2, 3, 7
            for r_i, tr in enumerate(child.findall(qn("w:tr")), start=1):
                for c_i, tc in enumerate(tr.findall(qn("w:tc")), start=1):
                    for p_el in tc.findall(qn("w:p")):
                        c_text = _get_p_text(p_el)
                        cell_loc = f"{tbl_loc}.row[{r_i}].col[{c_i}]"
                        if not c_text:
                            continue
                        collected_texts.append(c_text)
                        c_style = _get_p_style_name(p_el, style_id_to_name)
                        if c_style == "Normal":
                            errors.append(
                                {
                                    "code": "FORBIDDEN_NORMAL_STYLE",
                                    "location": cell_loc,
                                    "message": f"Gaya 'Normal' dilarang dalam sel jadual {cell_loc}.",
                                }
                            )
                        elif c_style not in effective_whitelist:
                            errors.append(
                                {
                                    "code": "INVALID_STYLE_NAME",
                                    "location": cell_loc,
                                    "style": c_style,
                                    "message": f"Gaya '{c_style}' tidak sah dalam sel jadual {cell_loc}.",
                                }
                            )
                        _check_run_overrides(p_el, cell_loc, errors)
                        _check_placeholders(c_text, cell_loc, errors)

    # Rule 8: RSI + local DBP terminology check
    rsi_checked = _check_rsi_and_dbp(
        "\n".join(collected_texts),
        effective_rsi_url,
        errors,
        warnings,
    )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "rsi_checked": rsi_checked,
    }
