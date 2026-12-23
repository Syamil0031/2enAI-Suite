"""
True PDF Redaction Engine (CPU-only / 0 VRAM) for 2enAI-Suite (Sprint 3).

Uses PyMuPDF (pymupdf / fitz) `page.add_redact_annot(...)` + `page.apply_redactions()`
and `save(..., garbage=4, deflate=True)` so sensitive Malaysian PII and custom
patterns are permanently scrubbed from the PDF text stream (not merely covered
with visual rectangles).
"""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger("2enai.pdf_redactor")

MAX_REDACT_PDF_BYTES = 25 * 1024 * 1024  # 25 MB


class PDFRedactionError(Exception):
    """Raised when input PDF validation or redaction fails."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


_BANK_NAME_KW = (
    r"(?:maybank|cimb|rhb|public\s+bank|hong\s+leong|ambank|bsn|"
    r"bank\s+islam|bank\s+rakyat|ocbc|uob|hsbc|affin|alliance|muamalat|bimb)"
)
_BANK_CONTEXT_KW = rf"(?:akaun|account|acct|bank|{_BANK_NAME_KW})"
_BANK_ACCOUNT_NUM = r"(?:\d{10,16}|\d{4}[-\s]\d{4}[-\s]\d{4,6})"
_MYKAD_RE = re.compile(r"^\d{6}-\d{2}-\d{4}$")
_PHONE_LIKE_RE = re.compile(r"^(?:\+?60|01\d)[-\s.]?\d{7,8}$")

# Built-in Malaysian PII regexes: tuple of (compiled_regex, capture_group_index)
_BUILTIN_PATTERNS: Dict[str, List[Tuple[re.Pattern, int]]] = {
    "mykad_ic": [
        (re.compile(r"\b\d{6}-\d{2}-\d{4}\b"), 0),
        (
            re.compile(
                r"(?i)(?:no\.?\s*kp|mykad|ic(?:\s*no\.?)?|kad\s*pengenalan)\s*[:#-]?\s*(\d{12})\b"
            ),
            1,
        ),
    ],
    "bank_account": [
        # Bank/account keyword BEFORE the account number (same line or adjacent line/header)
        (
            re.compile(
                rf"(?i)\b{_BANK_CONTEXT_KW}\b[\s\S]{{0,80}}?(?<!\d)(?<!\+)({_BANK_ACCOUNT_NUM})(?!\d)"
            ),
            1,
        ),
        # Bank name AFTER the account number (same line or immediately following line, e.g. 114012345678\n(Maybank))
        (
            re.compile(
                rf"(?i)(?<!\d)(?<!\+)({_BANK_ACCOUNT_NUM})(?!\d)[ \t()/:,-]{{0,15}}(?:\r?\n[ \t()/:,-]{{0,15}})?\b{_BANK_NAME_KW}\b"
            ),
            1,
        ),
    ],
    "phone_my": [
        (
            re.compile(
                r"(?<!\w)(?:\+?60[-.\s]?(?:1\d[-.\s]?\d{3,4}[-.\s]?\d{4}|[3-9][-.\s]?\d{3,4}[-.\s]?\d{4})"
                r"|01\d[-.\s]?\d{3,4}[-.\s]?\d{4}|0[3-9][-.\s]?\d{3,4}[-.\s]?\d{4})(?!\w)"
            ),
            0,
        ),
    ],
    "email": [
        # Supports standard emails and line-wrapped emails in narrow table cells (e.g. ahmad@contoh-\nsyarikat.com.my)
        (
            re.compile(
                r"\b[A-Za-z0-9._%+\-]+@(?:[A-Za-z0-9.\-]|(?<=[@.\-])\s*\r?\n\s*)+\.[A-Za-z]{2,}\b"
            ),
            0,
        ),
    ],
    "address_my": [
        (
            re.compile(
                r"(?i)\b(?:No\.?\s*\d+[A-Za-z0-9/-]*|Lot\s*\d+[A-Za-z0-9/-]*|"
                r"Jalan\s+[^\n,]+|Lorong\s+[^\n,]+|Taman\s+[^\n,]+|Persiaran\s+[^\n,]+)"
                r"[^\n]{0,120}?\b\d{5}\b[^\n]{0,40}"
            ),
            0,
        ),
    ],
}


def validate_pdf_bytes(content: bytes) -> None:
    """Strictly validate PDF magic header (%PDF-) and 25MB size cap."""
    if not content:
        raise PDFRedactionError("Fail PDF kosong.", status_code=400)
    if len(content) > MAX_REDACT_PDF_BYTES:
        raise PDFRedactionError(
            f"Saiz fail PDF melebihi had maksimum 25MB ({len(content)} bait).",
            status_code=400,
        )
    if not content[:5].startswith(b"%PDF-"):
        raise PDFRedactionError(
            "Fail yang dimuat naik bukan fail PDF yang sah (tiada pengepala %PDF-).",
            status_code=400,
        )


def _find_matches_for_page(
    page_text: str,
    active_rules: Dict[str, Any],
) -> List[Tuple[str, str]]:
    """
    Return list of (rule_key, matched_text) tuples found in page_text.
    """
    matches: List[Tuple[str, str]] = []
    builtin_cfg = active_rules.get("builtin") if isinstance(active_rules, dict) else {}
    if not isinstance(builtin_cfg, dict):
        builtin_cfg = {}

    for rule_key, pattern_list in _BUILTIN_PATTERNS.items():
        if not builtin_cfg.get(rule_key, False):
            continue
        for pat, grp_idx in pattern_list:
            for m in pat.finditer(page_text):
                val = (m.group(grp_idx) or "").strip()
                if not val:
                    continue
                if rule_key == "bank_account" and (
                    _MYKAD_RE.match(val) or _PHONE_LIKE_RE.match(val)
                ):
                    continue
                matches.append((rule_key, val))

    custom_list = active_rules.get("custom_rules") if isinstance(active_rules, dict) else []
    if isinstance(custom_list, list):
        for cr in custom_list:
            if not isinstance(cr, dict) or not cr.get("enabled", True):
                continue
            pattern_str = str(cr.get("pattern") or "").strip()
            label = str(cr.get("label") or cr.get("id") or "custom").strip()
            if not pattern_str:
                continue
            try:
                if cr.get("is_regex"):
                    compiled = re.compile(pattern_str, re.IGNORECASE)
                else:
                    compiled = re.compile(re.escape(pattern_str), re.IGNORECASE)
            except re.error:
                continue
            for m in compiled.finditer(page_text):
                val = (m.group(0) or "").strip()
                if val:
                    matches.append((f"custom:{label}", val))

    return matches


def redact_pdf_file(
    input_pdf_path: str,
    output_pdf_path: str,
    active_rules: Dict[str, Any],
    scrub_metadata: bool = True,
) -> Dict[str, Any]:
    """
    Permanently redact matched PII and custom patterns from input_pdf_path and write
    scrubbed PDF to output_pdf_path using PyMuPDF (CPU-only, 0 VRAM).

    Returns:
      {
        "total_redactions": int,
        "counts_by_rule": {rule_key: count, ...},
        "pages_affected": [1-based page numbers],
        "verified_text_scrubbed": bool,
      }
    """
    in_path = Path(input_pdf_path)
    if not in_path.is_file():
        raise PDFRedactionError(f"Fail PDF input tidak dijumpai: '{input_pdf_path}'.", status_code=404)

    raw_bytes = in_path.read_bytes()
    validate_pdf_bytes(raw_bytes)

    try:
        import pymupdf as fitz  # type: ignore
    except ImportError:
        import fitz  # type: ignore

    os.makedirs(os.path.dirname(os.path.abspath(output_pdf_path)), exist_ok=True)

    counts_by_rule: Dict[str, int] = {}
    pages_affected: List[int] = []
    redacted_strings: Set[str] = set()
    total_redactions = 0

    try:
        doc = fitz.open(str(in_path))
    except Exception as exc:
        raise PDFRedactionError(f"Gagal membuka fail PDF: {exc}", status_code=400) from exc

    try:
        for page_idx, page in enumerate(doc):
            page_text = page.get_text("text") or ""
            if not page_text.strip():
                continue
            page_matches = _find_matches_for_page(page_text, active_rules)
            if not page_matches:
                continue

            page_had_redaction = False
            seen_rule_text: Set[Tuple[str, str]] = set()
            for rule_key, match_text in page_matches:
                if (rule_key, match_text) in seen_rule_text:
                    continue
                seen_rule_text.add((rule_key, match_text))

                if "\n" in match_text or "\r" in match_text:
                    # Multi-line wrapped match (e.g., wrapped email or address in narrow table cell):
                    # search and redact every non-empty line segment (flags=0 disables dehyphenation
                    # so trailing hyphens like "ahmad.faisal@contoh-" match verbatim).
                    sub_chunks = [c.strip() for c in re.split(r"[\r\n]+", match_text) if c.strip()]
                    quads = []
                    for chunk in sub_chunks:
                        quads.extend(page.search_for(chunk, quads=True, flags=0))
                else:
                    quads = page.search_for(match_text, quads=True, flags=0)
                    if not quads and len(match_text) > 40:
                        # Fallback for long matches (e.g., addresses)
                        sub_chunks = [c.strip() for c in re.split(r",\s*", match_text) if c.strip()]
                        quads = []
                        for chunk in sub_chunks:
                            quads.extend(page.search_for(chunk, quads=True, flags=0))
                if not quads:
                    # Fallback word-by-word for unusual PDF kerning/spacing
                    tokens = [t.strip() for t in match_text.split() if len(t.strip()) >= 3]
                    quads = []
                    for tok in tokens:
                        quads.extend(page.search_for(tok, quads=True, flags=0))

                if quads:
                    for q in quads:
                        page.add_redact_annot(q, fill=(0, 0, 0))
                    counts_by_rule[rule_key] = counts_by_rule.get(rule_key, 0) + 1
                    total_redactions += 1
                    redacted_strings.add(match_text)
                    page_had_redaction = True

            if page_had_redaction:
                page.apply_redactions()
                pages_affected.append(page_idx + 1)

        if scrub_metadata:
            try:
                doc.set_metadata(
                    {
                        "author": "",
                        "title": "",
                        "subject": "",
                        "keywords": "",
                        "creator": "2enAI-Suite Auto-Redact",
                        "producer": "",
                    }
                )
            except Exception:
                pass

        doc.save(str(output_pdf_path), garbage=4, deflate=True)
    finally:
        doc.close()

    # Post-redaction verification: confirm matched strings are permanently absent from text stream
    verified_scrubbed = True
    if redacted_strings:
        try:
            verify_doc = fitz.open(str(output_pdf_path))
            try:
                remaining_text = "\n".join((p.get_text("text") or "") for p in verify_doc)
                remaining_low = remaining_text.lower()
                for s in redacted_strings:
                    parts_to_check = (
                        [c.strip() for c in re.split(r"[\r\n]+", s) if c.strip()]
                        if ("\n" in s or "\r" in s)
                        else [s]
                    )
                    if any(part.lower() in remaining_low for part in parts_to_check):
                        verified_scrubbed = False
                        logger.warning("[PDFRedactor] Verification detected residual string after redaction.")
                        break
            finally:
                verify_doc.close()
        except Exception as exc:
            logger.warning("[PDFRedactor] Post-redaction verification failed: %s", exc)
            verified_scrubbed = False

    return {
        "total_redactions": total_redactions,
        "counts_by_rule": counts_by_rule,
        "pages_affected": pages_affected,
        "verified_text_scrubbed": verified_scrubbed,
    }
