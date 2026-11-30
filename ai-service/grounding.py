"""
Anti-hallucination grounding module inspired by Tacet.
Provides:
- Line-indexed transcript builder (`index_transcript_lines`)
- Deterministic quote, number, and deadline validator (`ground_minutes_output`)
- Loopback-only Ollama host validator (`validate_ollama_host`)
- Shared explicit no-action meeting detector (`is_no_action_meeting`)
"""

import logging
import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse

logger = logging.getLogger("plaud-ai-service")

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}

_VTT_TIME_PAT = re.compile(
    r'(\d{2}:)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(\d{2}:)?(\d{2}):(\d{2})[.,](\d{3})'
)
_V_TAG_PAT = re.compile(r'^<v(?:\.[\w\-]+)?\s+([^>]+)>(.*)')
_SPK_COLON_PAT = re.compile(r'^([A-Z][a-zA-Z0-9\s.\'\-()&/]{1,65}):(?!\d{2}\b)\s*(.+)$')

_NO_ACTION_PAT = re.compile(
    r'\b(?:tiada\s+(?:sebarang\s+)?(?:tugasan|tindakan(?:\s+susulan)?)(?:\s+baharu)?\s+(?:akan\s+)?(?:diagihkan|ditetapkan|direkodkan|diberikan)|'
    r'sesi\s+(?:hari\s+ini\s+)?hanyalah\s+perkongsian)\b',
    re.IGNORECASE,
)

_DEADLINE_STOPWORDS: Set[str] = {
    "pada", "menjelang", "sebelum", "selepas", "hingga", "sehingga", "untuk",
    "dalam", "hari", "ini", "depan", "hadapan", "berikutnya", "akan", "datang",
    "yang", "dan", "atau", "di", "ke", "dari", "daripada", "oleh", "segera",
    "tidak", "dinyatakan", "dengan", "jelas", "transkrip", "nanti", "waktu",
    "pukul", "jam", "tarikh", "sasaran", "status", "minggu", "bulan", "tahun",
}

_DAY_MONTH_KEYWORDS: Set[str] = {
    "isnin", "selasa", "rabu", "khamis", "jumaat", "sabtu", "ahad",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "januari", "februari", "mac", "april", "mei", "jun", "julai", "ogos",
    "september", "oktober", "november", "disember",
    "january", "february", "march", "may", "june", "july", "august",
    "october", "december",
    "esok", "lusa", "petang", "pagi", "malam", "tengah", "hujung", "akhir", "awal",
    "q1", "q2", "q3", "q4", "suku",
}


def validate_ollama_host(url: str, allow_non_loopback: Optional[bool] = None) -> str:
    """
    Enforce loopback-only validation (127.0.0.1, localhost, ::1) on OLLAMA_HOST / OLLAMA_BASE_URL
    unless explicitly overridden by OLLAMA_ALLOW_NON_LOOPBACK=1/true/yes.
    """
    raw = (url or "").strip()
    if not raw:
        raw = "http://127.0.0.1:11434"
    if "://" not in raw:
        raw = f"http://{raw}"

    parsed = urlparse(raw)
    hostname = (parsed.hostname or "").strip().lower()

    if allow_non_loopback is None:
        env_override = (os.getenv("OLLAMA_ALLOW_NON_LOOPBACK", "") or "").strip().lower()
        allow_non_loopback = env_override in {"1", "true", "yes", "on"}

    if not allow_non_loopback and hostname not in _LOOPBACK_HOSTS:
        raise ValueError(
            f"OLLAMA_HOST '{raw}' points to non-loopback host '{hostname}'. "
            "Only loopback hosts (127.0.0.1, localhost, ::1) are allowed unless "
            "OLLAMA_ALLOW_NON_LOOPBACK=true is explicitly set."
        )
    return raw.rstrip("/")


def is_no_action_meeting(transcript: str) -> bool:
    """Return True if the transcript explicitly states no new action items will be assigned."""
    return bool(_NO_ACTION_PAT.search((transcript or "").lower()))


def index_transcript_lines(transcript: str) -> Tuple[str, Dict[str, Dict[str, Any]]]:
    """
    Prefix every parsed transcript / .vtt turn with a sequential line ID ([L001], [L002], ...)
    and return (indexed_transcript_text, lookup_dict) where:
      lookup_dict[line_id] = {"speaker": str, "text": str, "timestamp": str}
    """
    indexed_lines: Dict[str, Dict[str, Any]] = {}
    formatted_lines: List[str] = []

    raw_lines = (transcript or "").splitlines()
    current_ts = ""
    pending_speaker = ""
    pending_text_parts: List[str] = []
    pending_ts = ""

    def _flush_turn() -> None:
        nonlocal pending_speaker, pending_text_parts, pending_ts
        if not pending_text_parts:
            return
        full_text = re.sub(r'\s+', ' ', ' '.join(pending_text_parts)).strip()
        if not full_text:
            pending_text_parts = []
            return
        line_id = f"L{len(indexed_lines) + 1:03d}"
        indexed_lines[line_id] = {
            "speaker": pending_speaker,
            "text": full_text,
            "timestamp": pending_ts,
        }
        if pending_speaker:
            formatted_lines.append(f"[{line_id}] {pending_speaker}: {full_text}")
        else:
            formatted_lines.append(f"[{line_id}] {full_text}")
        pending_speaker = ""
        pending_text_parts = []
        pending_ts = ""

    for raw in raw_lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("WEBVTT") or stripped.startswith("NOTE"):
            continue
        if stripped.isdigit():
            # VTT cue index number
            continue
        tm = _VTT_TIME_PAT.search(stripped)
        if tm:
            _flush_turn()
            current_ts = stripped.split("-->")[0].strip()
            continue

        vm = _V_TAG_PAT.match(stripped)
        if vm:
            _flush_turn()
            pending_speaker = vm.group(1).strip()
            clean_body = re.sub(r'<[^>]+>', '', vm.group(2)).strip()
            pending_ts = current_ts
            if clean_body:
                pending_text_parts.append(clean_body)
            continue

        clean_line = re.sub(r'<[^>]+>', '', stripped).strip()
        if not clean_line:
            continue

        cm = _SPK_COLON_PAT.match(clean_line)
        if cm:
            _flush_turn()
            pending_speaker = cm.group(1).strip()
            pending_ts = current_ts
            pending_text_parts.append(cm.group(2).strip())
        else:
            if not pending_text_parts:
                pending_ts = current_ts
            pending_text_parts.append(clean_line)

    _flush_turn()

    return "\n".join(formatted_lines), indexed_lines


def _normalize_for_quote_match(text: str) -> str:
    """Lowercase, strip punctuation, and collapse whitespace for deterministic quote verification."""
    t = (text or "").lower()
    t = re.sub(r'[^\w\s]', ' ', t, flags=re.UNICODE)
    return re.sub(r'\s+', ' ', t).strip()


def _quote_matches_line(quote: str, line_text: str) -> bool:
    """
    Verify that `quote` appears in `line_text`.
    First checks normalized substring containment; falls back to >= 0.85 token-overlap
    only for minor punctuation/casing differences.
    """
    norm_q = _normalize_for_quote_match(quote)
    norm_l = _normalize_for_quote_match(line_text)
    if not norm_q or not norm_l:
        return False
    if norm_q in norm_l:
        return True
    q_tokens = norm_q.split()
    if len(q_tokens) < 2:
        return False
    l_token_set = set(norm_l.split())
    matched = sum(1 for tok in q_tokens if tok in l_token_set)
    return (matched / len(q_tokens)) >= 0.85


def _extract_numeric_tokens(text: str) -> Set[str]:
    """
    Extract normalized numeric tokens from text (e.g. '2GB' -> {'2', '2gb'}, 'RM340,000' -> {'340000'}, '12%' -> {'12'}).
    """
    if not text:
        return set()
    tokens: Set[str] = set()
    # Match numbers with optional commas/decimals and optional unit suffix
    for m in re.finditer(r'(?<!\w)(\d+(?:[.,]\d+)*)\s*(%|gb|mb|kb|tb|ms|kg|km|rm|usd)?\b', text, re.IGNORECASE):
        num_raw = m.group(1).replace(",", "")
        unit = (m.group(2) or "").lower()
        if num_raw:
            tokens.add(num_raw)
            if unit:
                tokens.add(f"{num_raw}{unit}")
    return tokens


def _has_hallucinated_numbers(generated_text: str, source_text: str) -> bool:
    """
    Return True if `generated_text` contains any numeric token that does not appear in `source_text`.
    """
    gen_nums = _extract_numeric_tokens(generated_text)
    if not gen_nums:
        return False
    src_nums = _extract_numeric_tokens(source_text)
    # Check each pure numeric core in gen_nums against src_nums
    for tok in gen_nums:
        if tok not in src_nums:
            return True
    return False


def _verify_deadline(deadline: str, cited_line_text: str, chair_deadline: Optional[str]) -> str:
    """
    Verify an action item's deadline against the cited transcript line or the chair's closing recap deadline.
    If not grounded, reset to 'Tidak dinyatakan'.
    """
    dl = (deadline or "").strip()
    if not dl or dl.lower() in {"tidak dinyatakan", "tidak dinyatakan dengan jelas dalam transkrip", "-", "n/a", "tiada"}:
        return "Tidak dinyatakan"

    combined_source = f"{cited_line_text or ''} {chair_deadline or ''}"
    norm_src = _normalize_for_quote_match(combined_source)
    src_tokens = set(norm_src.split())

    # 1. Check numeric tokens in deadline
    if _has_hallucinated_numbers(dl, combined_source):
        return "Tidak dinyatakan"

    # 2. Check meaningful deadline tokens (days, months, time words, etc.)
    norm_dl = _normalize_for_quote_match(dl)
    dl_tokens = [t for t in norm_dl.split() if t not in _DEADLINE_STOPWORDS]
    if not dl_tokens:
        # e.g., "Minggu ini" / "Segera" -> check if full normalized phrase or key word appears
        raw_dl_tokens = norm_dl.split()
        if raw_dl_tokens and all(t in src_tokens for t in raw_dl_tokens):
            return dl
        return "Tidak dinyatakan"

    # Every day/month keyword mentioned in the deadline must exist in source
    for tok in dl_tokens:
        if tok in _DAY_MONTH_KEYWORDS and tok not in src_tokens:
            return "Tidak dinyatakan"

    # At least one meaningful token must match in source
    matched = sum(1 for t in dl_tokens if t in src_tokens)
    if matched == 0 or (matched / len(dl_tokens)) < 0.5:
        return "Tidak dinyatakan"

    return dl


def _normalize_line_id(raw_id: Any) -> str:
    s = str(raw_id or "").strip().upper()
    s = s.strip("[]() ")
    return s


def ground_minutes_output(
    parsed_json: Dict[str, Any],
    indexed_lines: Dict[str, Dict[str, Any]],
    chair_deadline: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Pure deterministic validator that runs BEFORE PDF/DOCX rendering:
    - Drops any Section 3 decision or Section 4 action item whose `line_id` does not exist
      or whose normalized `quote` is not found in that exact transcript line (>= 0.85 token-overlap fallback).
    - Rejects items with hallucinated numbers not present in the cited transcript line.
    - Verifies action item deadlines against the cited line or `chair_deadline`; otherwise resets to 'Tidak dinyatakan'.
    - Strips `line_id` and `quote` before passing data downstream to pdf_generator.py / docx_generator.py.
    """
    if not isinstance(parsed_json, dict):
        return {}

    result = dict(parsed_json)

    # --- Section 3: keputusan_mesyuarat ---
    raw_decisions = result.get("keputusan_mesyuarat")
    if isinstance(raw_decisions, list):
        grounded_decisions: List[str] = []
        for item in raw_decisions:
            if isinstance(item, dict):
                teks = str(item.get("teks") or item.get("keputusan") or item.get("text") or "").strip()
                line_id = _normalize_line_id(item.get("line_id"))
                quote = str(item.get("quote") or "").strip()
                if not teks or not line_id or line_id not in indexed_lines:
                    logger.debug("Grounding dropped decision (invalid line_id=%r): %s", line_id, teks[:80])
                    continue
                line_entry = indexed_lines[line_id]
                line_text = str(line_entry.get("text") or "")
                if not _quote_matches_line(quote, line_text):
                    logger.debug("Grounding dropped decision (quote mismatch on %s): %s", line_id, teks[:80])
                    continue
                if _has_hallucinated_numbers(teks, line_text):
                    logger.debug("Grounding dropped decision (hallucinated number on %s): %s", line_id, teks[:80])
                    continue
                grounded_decisions.append(teks)
            elif isinstance(item, str):
                # Legacy plain-string fallback (only when indexed_lines is empty or mock didn't return dicts)
                if not indexed_lines:
                    cleaned_s = item.strip()
                    if cleaned_s:
                        grounded_decisions.append(cleaned_s)
                else:
                    # In strict line-indexed mode, plain strings without line_id/quote are ungrounded
                    logger.debug("Grounding dropped unindexed plain-string decision: %s", item[:80])
        result["keputusan_mesyuarat"] = grounded_decisions

    # --- Section 4: tindakan_susulan ---
    raw_actions = result.get("tindakan_susulan")
    if isinstance(raw_actions, list):
        grounded_actions: List[Dict[str, str]] = []
        for item in raw_actions:
            if not isinstance(item, dict):
                continue
            tindakan = str(item.get("tindakan") or "").strip()
            pihak = str(item.get("pihak_berkaitan") or "").strip()
            sasaran = str(item.get("sasaran_status") or "").strip()
            if not tindakan:
                continue

            if indexed_lines:
                line_id = _normalize_line_id(item.get("line_id"))
                quote = str(item.get("quote") or "").strip()
                if not line_id or line_id not in indexed_lines:
                    logger.debug("Grounding dropped action (invalid line_id=%r): %s", line_id, tindakan[:80])
                    continue
                line_entry = indexed_lines[line_id]
                line_text = str(line_entry.get("text") or "")
                if not _quote_matches_line(quote, line_text):
                    logger.debug("Grounding dropped action (quote mismatch on %s): %s", line_id, tindakan[:80])
                    continue
                if _has_hallucinated_numbers(tindakan, line_text):
                    logger.debug("Grounding dropped action (hallucinated number on %s): %s", line_id, tindakan[:80])
                    continue
                verified_deadline = _verify_deadline(sasaran, line_text, chair_deadline)
            else:
                verified_deadline = sasaran or "Tidak dinyatakan"

            grounded_actions.append({
                "tindakan": tindakan,
                "pihak_berkaitan": pihak,
                "sasaran_status": verified_deadline,
            })
        result["tindakan_susulan"] = grounded_actions

    return result
