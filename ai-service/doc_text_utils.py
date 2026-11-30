"""
Pure deterministic document rendering text sanitizers shared between pdf_generator.py and docx_generator.py,
extracted as Wave 3 for rust-anything (PyO3 bridge).
"""

import re

from dialogue_pronouns import clean_speaker_prefix


def dedup_doc_heading(text: str) -> str:
    """Collapses consecutive duplicate words in document titles and running headers."""
    if not text:
        return ""
    return re.sub(r'\b([A-Za-z0-9]+)(?:\s+\1\b)+', r'\1', text, flags=re.IGNORECASE)


def clean_doc_action_task(tindakan: str) -> str:
    """
    Normalizes Section 4 action task text for PDF/DOCX tables while protecting passive
    'akan di...' and stative 'akan siap/selesai' clauses from truncation.
    """
    s = re.sub(
        r'^(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+)?[A-Za-z]+(?:\s+[A-Za-z]+){0,2}(?:\s*\([^)]*\))?\s+akan\s+(?!di[a-z]{3,}\b|siap\b|selesai\b)',
        '',
        str(tindakan),
        flags=re.IGNORECASE,
    ).strip()
    s = re.sub(
        r'^(?:mengongsikan|menyediakan|menghantar|menyiapkan|melaksanakan|menjalankan)\s+((?:menyediakan|menyiapkan|menghantar|menyerahkan|melengkapkan|mengemas\s+kini|memuktamadkan|melaksanakan|menjalankan|menerbitkan|mengedarkan)\b)',
        lambda m: m.group(1)[0].upper() + m.group(1)[1:],
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = re.sub(
        r'[\s,]+(?:oleh\s+[A-Za-z\s()]+?(?=\s+(?:menjelang|pada|sebelum|hari|dalam|untuk)\b|$)|oleh$)',
        '',
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = re.sub(
        r'[\s,]+(?:dalam\s+mesyuarat\s+[a-z]+|selewat-lewatnya|menjelang|pada|sebelum)\s+(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|jumat|sabtu|ahad|hari\s+ini|esok)(?:\s+(?:pagi|tengah\s+hari|petang|malam|ini|depan|hadapan))?(?=\s*[.,;!?]|$)',
        '',
        s,
        flags=re.IGNORECASE,
    ).strip()
    _dangling_tail = re.compile(
        r'[\s,]+(?:selewat-lewatnya|menjelang|pada|sebelum|untuk|iaitu|bagi|secara|yang|dan|atau|serta|dengan|dalam|di|ke|dari|daripada|oleh|kepada)$',
        re.IGNORECASE,
    )
    while _dangling_tail.search(s):
        s = _dangling_tail.sub('', s).strip()
    s = s.rstrip('.,; ')
    if s:
        s = s[0].upper() + s[1:]
    return s


def clean_doc_action_deadline(sasaran: str) -> str:
    """Standardizes Section 4 deadline typos and prevents full action sentences from overflowing the deadline column."""
    s = re.sub(r'\bjumat\b', 'Jumaat', str(sasaran or "").strip(), flags=re.IGNORECASE)
    s = re.sub(r'\b(?:hari\s+)?saksiran\b', 'Segera / TBD', s, flags=re.IGNORECASE)
    if len(s) > 45 or len(s.split()) > 7:
        return "Tidak dinyatakan"
    return s


_DECIMAL_UNIT_RE = re.compile(
    r'^(?:tan|kg|g|mg|liter|l|ml|meter|m|cm|mm|km|juta|ribu|bilion|peratus|%|tiket|orang|unit|ringgit|rm|jam|minit|hari|minggu|bulan|tahun|kw|kwh|mw|gb|tb|mb)\b',
    re.IGNORECASE,
)
_MULTI_LIST_MARK_RE = re.compile(r'^\s*\d+(?:\.\d+)+[.)]\s+')
_SINGLE_LIST_MARK_RE = re.compile(r'^\s*\d+[.)]\s+')


def _strip_list_numbering(text: str, section_prefix: str = None) -> str:
    trimmed = text.strip()
    after_multi = _MULTI_LIST_MARK_RE.sub('', trimmed)
    if len(after_multi) != len(trimmed):
        return after_multi.strip()
    if section_prefix and trimmed.startswith(section_prefix):
        rest = trimmed[len(section_prefix):]
        if rest:
            first_ch = rest[0]
            if first_ch in '.)':
                after_punct = rest[1:]
                if after_punct and after_punct[0].isspace():
                    return after_punct.strip()
            elif first_ch.isspace():
                after_ws = rest.strip()
                if after_ws.startswith(('-', '–', '—', '•', '*')) or not _DECIMAL_UNIT_RE.match(after_ws):
                    return after_ws
    return _SINGLE_LIST_MARK_RE.sub('', trimmed).strip()


def _ensure_trailing_period(text: str) -> str:
    trimmed = text.strip()
    if not trimmed:
        return ""
    if trimmed[-1] in '.?!':
        return trimmed
    return f"{trimmed}."


def clean_doc_subpoint_text(raw_sub: str, num_prefix: str = "") -> str:
    """Cleans Section 2 subpoint text for PDF/DOCX rendering with automatic trailing period."""
    prefix = num_prefix.strip() or None
    clean_sub = _strip_list_numbering(str(raw_sub), prefix)
    clean_sub = clean_speaker_prefix(clean_sub)
    clean_sub = clean_sub.lstrip('*-• ').strip()
    if clean_sub:
        clean_sub = clean_sub[0].upper() + clean_sub[1:]
        clean_sub = _ensure_trailing_period(clean_sub)
    return clean_sub


def clean_doc_decision_text(raw_dec: str, dec_idx: int) -> str:
    """Cleans Section 3 decision text for PDF/DOCX rendering."""
    clean_dec = re.sub(r'''^\{['"][^'"]+['"]\s*:\s*['"]?''', '', raw_dec.strip()).strip().rstrip('\'"} ')
    prefix = f"3.{dec_idx}"
    clean_dec = _strip_list_numbering(clean_dec, prefix)
    clean_dec = clean_speaker_prefix(clean_dec)
    clean_dec = clean_dec.lstrip('*-• ').strip()
    if clean_dec:
        clean_dec = clean_dec[0].upper() + clean_dec[1:]
        clean_dec = _ensure_trailing_period(clean_dec)
    return clean_dec
# >>> rust-anything: doc-text-utils-rs is on. `rust-anything disable ./rust/doc-text-utils-rs` removes this block.
def _rust_anything_doc_text_utils_rs():
    import importlib, os, sys
    mode = os.environ.get("RUST_ANYTHING_MODE")
    if mode == "old" or os.environ.get("RUST_ANYTHING_UNIT_DOC_TEXT_UTILS") == "original":
        return
    at = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "./rust/doc-text-utils-rs/python"))
    sys.path.insert(0, at)
    try:
        native = importlib.import_module("doc_text_utils_rs")
    except ImportError:
        if mode == "new":
            raise
        return
    finally:
        sys.path.remove(at)
    globals().update({
        name: getattr(native, name)
        for name in ["dedup_doc_heading", "clean_doc_action_task", "clean_doc_action_deadline", "clean_doc_subpoint_text", "clean_doc_decision_text"]
        if hasattr(native, name)
    })


_rust_anything_doc_text_utils_rs()
del _rust_anything_doc_text_utils_rs
# <<< rust-anything: doc-text-utils-rs
