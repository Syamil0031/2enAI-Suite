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
        r'[\s,]+oleh\s+[A-Za-z\s()]+?(?:menjelang|pada|sebelum|hari|dalam|untuk|$).*$',
        '',
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = re.sub(
        r'[\s,]+(?:dalam\s+mesyuarat\s+[a-z]+|selewat-lewatnya|menjelang|pada|sebelum)\s+(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|jumat|sabtu|ahad|hari\s+ini|esok).*$',
        '',
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = re.sub(
        r'[\s,]+(?:selewat-lewatnya|menjelang|pada|sebelum|untuk|iaitu|bagi)$',
        '',
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = s.rstrip('.,; ')
    if s:
        s = s[0].upper() + s[1:]
    return s


def clean_doc_action_deadline(sasaran: str) -> str:
    """Standardizes Section 4 deadline typos ('Jumat' -> 'Jumaat', 'saksiran' -> 'Segera / TBD')."""
    s = re.sub(r'\bjumat\b', 'Jumaat', str(sasaran), flags=re.IGNORECASE)
    s = re.sub(r'\b(?:hari\s+)?saksiran\b', 'Segera / TBD', s, flags=re.IGNORECASE)
    return s


def clean_doc_decision_text(raw_dec: str, dec_idx: int) -> str:
    """Cleans Section 3 decision text for PDF/DOCX rendering."""
    clean_dec = re.sub(r'''^\{['"][^'"]+['"]\s*:\s*['"]?''', '', raw_dec.strip()).strip().rstrip('\'"} ')
    prefix = f"3.{dec_idx}"
    if clean_dec.startswith(prefix):
        clean_dec = clean_dec[len(prefix):].strip()
    clean_dec = clean_speaker_prefix(clean_dec)
    clean_dec = clean_dec.lstrip('*-• ').strip()
    if clean_dec:
        clean_dec = clean_dec[0].upper() + clean_dec[1:]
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
    globals().update({name: getattr(native, name) for name in ["dedup_doc_heading", "clean_doc_action_task", "clean_doc_action_deadline", "clean_doc_decision_text"]})


_rust_anything_doc_text_utils_rs()
del _rust_anything_doc_text_utils_rs
# <<< rust-anything: doc-text-utils-rs
