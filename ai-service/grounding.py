"""
Anti-hallucination grounding module inspired by Tacet.
Provides:
- Line-indexed transcript builder (`index_transcript_lines`)
- Deterministic quote, number, and deadline validator (`ground_minutes_output`)
- Loopback-only Ollama host validator (`validate_ollama_host`)
- Shared explicit no-action meeting detector (`is_no_action_meeting`)
"""

import datetime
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

_PAST_COMPLETED_PAT = re.compile(
    r'\b(?:sudah|telah)(?:\s+pun)?(?:\s+(?:saya|kami|kita|pasukan|beliau))?\s+(?:'
    r'selesai(?:\s+(?:dijalankan|disediakan|dilaksanakan|disiapkan|dihantar|difailkan|dibuat|disemak|dibayar|ditutup))?|'
    r'meng[a-z]{3,}|mem[a-z]{3,}|men[a-z]{3,}|me[a-z]{3,}|'
    r'ditukar|disiapkan|dihantar|diselesaikan|dilaksanakan|dikemas\s+kini|'
    r'dipasang|dibuat|disemak|dibaiki|diperbetulkan|dibetulkan|difailkan|'
    r'dimuat\s+naik|muat\s+naik|dibayar|ditutup|dilakukan|dijalankan|disediakan|disahkan|berjaya)\b',
    re.IGNORECASE,
)
_PAST_TIME_ANCHOR_PAT = re.compile(
    r'\b(?:minggu\s+(?:lepas|lalu)|bulan\s+(?:lepas|lalu)|tahun\s+(?:lepas|lalu)|'
    r'pagi\s+tadi|petang\s+tadi|malam\s+tadi|semalam|kelmarin|sebentar\s+tadi)\b',
    re.IGNORECASE,
)
_FUTURE_COMMITMENT_PAT = re.compile(
    r'\b(?:akan|perlu|mesti|wajib|hendaklah|boleh\s+siapkan|saya\s+(?:handle|check|fix|hantar|semak|siapkan|update|prepare|send))\b',
    re.IGNORECASE,
)
_UNDECIDED_PIC_PAT = re.compile(
    r'\b(?:belum\s+(?:putuskan|diputuskan|tentukan|ditentukan|pasti|ada\s+pic)(?:\s+lagi)?(?:\s+siapa)?|'
    r'nanti\s+kita\s+tentukan|pic\s+belum\s+(?:ditentukan|diputuskan|ada)|'
    r'akan\s+ditentukan\s+(?:kemudian|nanti))\b',
    re.IGNORECASE,
)
_ADJOURNMENT_PAT = re.compile(
    r'\b(?:(?:mesyuarat|taklimat|sesi)\b[^\n.!?]{0,45}\b(?:ditangguhkan|ditamatkan|tamat|berakhir)\b|'
    r'(?:kita\s+)?tangguhkan\s+(?:mesyuarat|taklimat|sesi)\b)',
    re.IGNORECASE,
)
_SEC3_TRUNCATED_FRAG_PAT = re.compile(
    r'^(?:(?:telah\s+)?diluluskan\b|(?:telah\s+)?(?:dipersetujui|ditetapkan|disahkan)\s+(?:oleh|dan|serta)\b|untuk\s+)',
    re.IGNORECASE,
)
_PAST_CHRONOLOGY_PAT = re.compile(
    r'\bpada\s+(?:jam|pukul)\s+\d{1,2}[.:]\d{2}\b',
    re.IGNORECASE,
)
_CHRONO_FUTURE_CUE_PAT = re.compile(
    r'\b(?:akan|sila|perlu|hendaklah|mesti|dijadualkan|sebelum|menjelang|selewat-lewatnya)\b',
    re.IGNORECASE,
)
_BARE_FLOOR_TASK_PAT = re.compile(
    r'^(?:membentangkan|bentangkan|mengongsikan|kongsikan)\s+(?:slaid|slide|dapatan|skrin|paparan)\b',
    re.IGNORECASE,
)
_TIME_ONLY_DL_PAT = re.compile(
    r'^(?:pada\s+)?(?:jam|pukul)\s+\d{1,2}[.:]\d{2}(?:\s*(?:pagi|tengah\s+hari|petang|malam))?$',
    re.IGNORECASE,
)
_QUESTION_START_PAT = re.compile(
    r'^(?:adakah|apakah|bagaimana|bilakah|siapakah|kenapa|mengapa|bolehkah|sudahkah|macam\s+mana)\b',
    re.IGNORECASE,
)
_5W1H_OPT_STOPWORDS: Set[str] = {
    "untuk", "bagi", "dalam", "pada", "dengan", "melalui", "supaya", "agar",
    "yang", "dan", "atau", "di", "ke", "dari", "daripada", "oleh", "secara",
    "serta", "ini", "itu", "tersebut", "mereka", "kita", "kami", "saya",
    "sistem", "pihak", "pasukan", "sebagai", "kerana", "demi",
}

_DECISION_STEM_PAT = re.compile(
    r'\b(?:'
    r'(?:me|di|ber|ter|pe|ke)?(?:m|n|ng|ny|l|r)?'
    r'(?:lulus|setuju|putus|tetap|tangguh|tunda|wajib|mesti|pastikan|aktif|terus|arah|laksana|naik|sah|muktamad|confirm|defer)'
    r'[a-z]*'
    r'|kuat\s*kuasa[a-z]*'
    r'|masuk\s+(?:phase|fasa)\s+[a-z0-9]+'
    r'|ketetapan|keputusan|kelulusan|persetujuan|upgrade'
    r')\b',
    re.IGNORECASE,
)

_TRAILING_DANGLING_PREP_PAT = re.compile(
    r'(?:\s+(?:pada\s+(?:malam|pagi|petang|hari)|pada|menjelang|sebelum|bermula|di|ke|bagi|untuk|dengan))+\s*[.,;:]?\s*$',
    re.IGNORECASE,
)


def has_decision_stem(text: str) -> bool:
    """Return True if text contains an explicit Malay decision, approval, directive, or policy stem."""
    return bool(_DECISION_STEM_PAT.search(text or ""))


def strip_trailing_dangling_prepositions(text: str) -> str:
    """
    Strip ONLY dangling orphan prepositions/time stubs anchored at the very end of a sentence
    (e.g., 'pada malam', 'pada', 'menjelang', 'sebelum', 'di', 'ke', 'bagi', 'untuk', 'dengan').
    Never touches valid mid-sentence prepositions or numbers (e.g., 'kepada 72 jam').
    """
    s = (text or "").strip()
    if not s:
        return ""
    while True:
        updated = _TRAILING_DANGLING_PREP_PAT.sub("", s).strip(" ,;:")
        if updated == s:
            break
        s = updated
    return s


_MALAY_ASR_NORMALIZATIONS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r'\bhari\s+kamis\b', re.IGNORECASE), 'hari Khamis'),
    (re.compile(r'\bkosong\s+p[eo]puluhan\s+(\d+)\b', re.IGNORECASE), r'0.\1'),
    (re.compile(r'\bstaging\s+esoc\b', re.IGNORECASE), 'staging esok'),
    (re.compile(r'\bgerban\s+pembayaran\b', re.IGNORECASE), 'gerbang pembayaran'),
    (re.compile(r'\bidompet\b', re.IGNORECASE), 'e-dompet'),
]


def normalize_malay_asr_transcript(text: str) -> str:
    """
    Lightweight deterministic ASR post-normalizer for raw Whisper audio transcripts ONLY.
    Fixes high-precision Bahasa Melayu Malaysia Whisper mishearings without mutating clean .vtt inputs.
    """
    if not text:
        return ""
    out = str(text)
    for pat, repl in _MALAY_ASR_NORMALIZATIONS:
        out = pat.sub(repl, out)
    return out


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

    # 1b. Reject standalone time-only strings ('Jam 9.14 malam') when source line has no future deadline cue
    if _TIME_ONLY_DL_PAT.match(dl) and not re.search(
        r'\b(?:sebelum|menjelang|selewat-lewatnya|akan|esok|lusa|hari\s+ini|dijadualkan)\b',
        cited_line_text or "",
        re.IGNORECASE,
    ):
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


def _get_adjacent_same_speaker_context(
    line_id: str,
    indexed_lines: Dict[str, Dict[str, Any]],
) -> str:
    """Return text of the cited line plus ±1 adjacent line from the same speaker."""
    entry = indexed_lines.get(line_id)
    if not entry:
        return ""
    speaker = str(entry.get("speaker") or "").strip().lower()
    parts = [str(entry.get("text") or "")]
    m = re.match(r'^L(\d+)$', line_id)
    if m and speaker:
        num = int(m.group(1))
        for adj_num in (num - 1, num + 1):
            if adj_num < 1:
                continue
            adj_id = f"L{adj_num:03d}"
            adj_entry = indexed_lines.get(adj_id)
            if adj_entry and str(adj_entry.get("speaker") or "").strip().lower() == speaker:
                parts.append(str(adj_entry.get("text") or ""))
    return " ".join(p for p in parts if p)


def _parse_calendar_dates_in_text(text: str, default_year: Optional[int] = None) -> List[datetime.date]:
    """Extract all valid calendar dates (DD Month [YYYY] or Month DD[, YYYY]) from text."""
    if not text:
        return []
    out: List[datetime.date] = []
    for m in _GROUNDED_DATE_DM_PAT.finditer(text):
        day_i = int(m.group(1))
        mon_i = _MONTH_TO_NUM.get(m.group(2).lower())
        yr_i = int(m.group(3)) if m.group(3) else default_year
        if mon_i and yr_i:
            try:
                out.append(datetime.date(yr_i, mon_i, day_i))
            except ValueError:
                pass
    for m in _GROUNDED_DATE_MD_PAT.finditer(text):
        mon_i = _MONTH_TO_NUM.get(m.group(1).lower())
        day_i = int(m.group(2))
        yr_i = int(m.group(3)) if m.group(3) else default_year
        if mon_i and yr_i:
            try:
                out.append(datetime.date(yr_i, mon_i, day_i))
            except ValueError:
                pass
    return out


def _extract_meeting_date_from_indexed_lines(indexed_lines: Dict[str, Dict[str, Any]]) -> Optional[datetime.date]:
    """Extract the meeting date from opening turns (L001-L003) if explicitly stated."""
    if not indexed_lines:
        return None
    for lid in ("L001", "L002", "L003"):
        entry = indexed_lines.get(lid)
        if not entry:
            continue
        dates = _parse_calendar_dates_in_text(str(entry.get("text") or ""), default_year=None)
        if dates:
            return dates[0]
    return None


def _is_completed_past_action_or_answered_question(
    quote: str,
    line_id: str,
    indexed_lines: Dict[str, Dict[str, Any]],
) -> bool:
    """
    Reject Section 4 candidates whose cited quote or line describes already-completed past work
    (e.g., 'sudah menukar', 'telah pun selesai dijalankan', 'telah diperbetulkan', 'pagi tadi',
    'bulan lalu', or a date strictly earlier than the meeting date) without a future commitment,
    or is a question (especially one answered in the next turn).
    """
    q = (quote or "").strip()
    if not q:
        return False
    entry = indexed_lines.get(line_id)
    full_line = str(entry.get("text") or "").strip() if entry else ""
    check_text = full_line or q

    # Never reject a turn if it carries an explicit future commitment verb alongside a calendar date >= meeting_date
    # (e.g., 'saya sendiri akan menyediakan Laporan insiden 19 Disember sebelum 24 Disember 2026').
    meeting_date = _extract_meeting_date_from_indexed_lines(indexed_lines)
    cand_dates = _parse_calendar_dates_in_text(check_text, default_year=meeting_date.year if meeting_date else None) if meeting_date else []
    has_future_date_and_verb = bool(
        meeting_date
        and cand_dates
        and any(d >= meeting_date for d in cand_dates)
        and _FUTURE_COMMITMENT_PAT.search(check_text)
    )
    if has_future_date_and_verb:
        return False

    # 1. Completed past action without future commitment (check both quote and full line)
    if _PAST_COMPLETED_PAT.search(q) and not _FUTURE_COMMITMENT_PAT.search(q):
        return True
    if full_line and _PAST_COMPLETED_PAT.search(full_line) and not _FUTURE_COMMITMENT_PAT.search(full_line):
        return True

    # 2. Past-time anchors ('minggu lepas', 'bulan lalu', 'pagi tadi', 'semalam') without future commitment
    if _PAST_TIME_ANCHOR_PAT.search(q) and not _FUTURE_COMMITMENT_PAT.search(q):
        return True
    if full_line and _PAST_TIME_ANCHOR_PAT.search(full_line) and not _FUTURE_COMMITMENT_PAT.search(full_line):
        return True

    # 2b. Past incident chronology ('Pada jam 9.14 malam, sistem pemantauan mengeluarkan amaran...')
    if (_PAST_CHRONOLOGY_PAT.search(q) or (full_line and _PAST_CHRONOLOGY_PAT.search(full_line))) and not _CHRONO_FUTURE_CUE_PAT.search(check_text):
        return True

    # 3. Calendar date strictly earlier than meeting date without future commitment or future target date
    if meeting_date and cand_dates and all(d < meeting_date for d in cand_dates) and not _FUTURE_COMMITMENT_PAT.search(check_text):
        return True

    # 4. Pure question (ends with '?' or starts with interrogative word)
    if q.endswith("?") or _QUESTION_START_PAT.match(q):
        return True
    if full_line and full_line.endswith("?") and not _FUTURE_COMMITMENT_PAT.search(q):
        return True
    return False


def _ground_optional_5w1h_field(value: str, context_text: str) -> str:
    """
    Deterministically verify an optional 5W1H field (where, how, why) against the cited line
    and ±1 adjacent line from the same speaker. Returns "" if ungrounded.
    """
    val = (value or "").strip()
    if not val or val.lower() in {"tidak dinyatakan", "-", "n/a", "tiada", "none"}:
        return ""
    if _has_hallucinated_numbers(val, context_text):
        return ""
    norm_val = _normalize_for_quote_match(val)
    norm_ctx = _normalize_for_quote_match(context_text)
    if not norm_val or not norm_ctx:
        return ""
    if norm_val in norm_ctx:
        return val
    val_tokens = [t for t in norm_val.split() if len(t) >= 3 and t not in _5W1H_OPT_STOPWORDS]
    if not val_tokens:
        return ""
    ctx_tokens = set(norm_ctx.split())
    matched = sum(1 for t in val_tokens if t in ctx_tokens)
    if matched >= 1 and (matched / len(val_tokens)) >= 0.5:
        return val
    return ""


def compose_5w1h_action_sentence(
    what: str,
    where: str = "",
    how: str = "",
    why: str = "",
) -> str:
    """
    Compose 5W1H fields (what + grounded where/how/why) into one clean, formal Malay sentence
    suitable for the existing 4-column PDF/DOCX layout ('Tindakan / Perkara').
    """
    base = (what or "").strip().rstrip(".,; ")
    if not base:
        return ""
    base_norm = _normalize_for_quote_match(base)

    def _already_in_base(fragment: str) -> bool:
        frag_norm = _normalize_for_quote_match(fragment)
        if not frag_norm:
            return True
        if frag_norm in base_norm:
            return True
        f_toks = [t for t in frag_norm.split() if len(t) >= 3 and t not in _5W1H_OPT_STOPWORDS]
        if not f_toks:
            return True
        b_set = set(base_norm.split())
        return (sum(1 for t in f_toks if t in b_set) / len(f_toks)) >= 0.75

    parts = [base]
    w_where = (where or "").strip().rstrip(".,; ")
    if w_where and not _already_in_base(w_where):
        if re.match(r'^(?:di|dalam|pada)\b', w_where, re.IGNORECASE):
            parts.append(w_where)
        else:
            parts.append(f"di {w_where}")

    w_how = (how or "").strip().rstrip(".,; ")
    if w_how and not _already_in_base(w_how):
        if re.match(r'^(?:melalui|dengan|menggunakan|bersama|secara)\b', w_how, re.IGNORECASE):
            parts.append(w_how)
        else:
            parts.append(f"melalui {w_how}")

    w_why = (why or "").strip().rstrip(".,; ")
    if w_why and not _already_in_base(w_why):
        if re.match(r'^(?:untuk|bagi|supaya|agar|demi)\b', w_why, re.IGNORECASE):
            parts.append(w_why)
        else:
            parts.append(f"bagi {w_why}")

    composed = re.sub(r'\s+', ' ', ' '.join(parts)).strip()
    return strip_trailing_dangling_prepositions(composed)


def build_5w1h_verification_reminder(actions: List[Any]) -> str:
    """
    Inspect grounded action items; if any item has 'Tidak dinyatakan' for owner (who)
    or deadline (when), return a concise Malay reminder listing those item numbers.
    """
    missing_who: List[str] = []
    missing_when: List[str] = []
    for idx, act in enumerate(actions or [], start=1):
        if isinstance(act, dict):
            bil = str(act.get("bil") or f"{idx:02d}")
            who = str(act.get("pihak_berkaitan") or "").strip()
            when = str(act.get("sasaran_status") or "").strip()
        else:
            bil = str(getattr(act, "bil", None) or f"{idx:02d}")
            who = str(getattr(act, "pihak_berkaitan", "") or "").strip()
            when = str(getattr(act, "sasaran_status", "") or "").strip()

        if not who or "tidak dinyatakan" in who.lower():
            missing_who.append(f"Bil. {bil}")
        if not when or "tidak dinyatakan" in when.lower():
            missing_when.append(f"Bil. {bil}")

    clauses: List[str] = []
    if missing_who:
        clauses.append(f"pemilik tindakan ({', '.join(missing_who)})")
    if missing_when:
        clauses.append(f"tarikh sasaran ({', '.join(missing_when)})")
    if not clauses:
        return ""
    return f"Semakan 5W1H: Sila sahkan {' serta '.join(clauses)} sebelum edaran rasmi."


_PURE_REQUEST_NEED_PAT = re.compile(
    r'\b(?:aku|saya|kami|i|we)\s+(?:perlukan|perlu\s+ada|need|require|minta\s+bantuan)\b',
    re.IGNORECASE,
)
_SELF_DELIVERY_COMMIT_PAT = re.compile(
    r'\b(?:aku|saya|kami|i|we)\s+(?:akan|will|shall|boleh\s+bantu)\s+[a-zA-Z]{2,}',
    re.IGNORECASE,
)


_INSTITUTIONAL_ENTITY_RULES: List[Tuple[re.Pattern, Tuple[str, ...], str]] = [
    (re.compile(r'\bkerajaan\b', re.IGNORECASE), ("kerajaan", "government", "govt"), "pihak berkenaan"),
    (re.compile(r'\bkementerian\b', re.IGNORECASE), ("kementerian", "ministry"), "pihak berkenaan"),
    (re.compile(r'\bpihak\s+berkuasa\b', re.IGNORECASE), ("pihak berkuasa", "authority", "authorities", "regulator"), "pihak berkenaan"),
    (re.compile(r'\bparlimen\b', re.IGNORECASE), ("parlimen", "parliament"), "pihak berkenaan"),
]

_EN_TO_BM_MONTH = {
    "january": "Januari", "february": "Februari", "march": "Mac", "april": "April",
    "may": "Mei", "june": "Jun", "july": "Julai", "august": "Ogos",
    "september": "September", "october": "Oktober", "november": "November", "december": "Disember",
    "januari": "Januari", "februari": "Februari", "mac": "Mac", "mei": "Mei",
    "jun": "Jun", "julai": "Julai", "ogos": "Ogos", "oktober": "Oktober", "disember": "Disember",
}

_CAL_DATE_EN_FIRST_PAT = re.compile(
    r'\b(January|February|March|April|May|June|July|August|September|October|November|December)'
    r'\s+(\d{1,2})(?:st|nd|rd|th)?(?:,\s*(\d{4}))?\b',
    re.IGNORECASE,
)
_CAL_DATE_DAY_FIRST_PAT = re.compile(
    r'\b(\d{1,2})(?:st|nd|rd|th)?\s+'
    r'(Januari|Februari|Mac|April|Mei|Jun|Julai|Ogos|September|Oktober|November|Disember|'
    r'January|February|March|April|May|June|July|August|September|October|November|December)'
    r'(?:\s+(\d{4}))?\b',
    re.IGNORECASE,
)

_FLOOR_HANDOFF_PAT = re.compile(
    r'\b(?:sila\s+(?:bentang(?:kan)?|kongsikan|mulakan\s+pembentangan|teruskan\s+pembentangan)|'
    r'boleh\s+(?:bentang(?:kan)?|kongsikan)\s+sekarang|'
    r'bentang(?:kan)?\s+(?:slaid|slide|paparan|skrin|laporan)[^.!?\n]{0,40}\bsekarang|'
    r'kongsikan\s+[^.!?\n]{0,40}\b(?:di\s+skrin|pada\s+skrin|skrin|sekarang)|'
    r'boleh\s+(?:share|kongsi(?:kan)?)\s+(?:skrin|screen|slaid|slide)|'
    r'dipersilakan\s+(?:untuk\s+)?(?:membentang(?:kan)?|berkongsi)|'
    r'over\s+to\s+you|the\s+floor\s+is\s+yours)\b',
    re.IGNORECASE,
)


_WEEKDAY_INFO: Dict[str, Tuple[int, str, str]] = {
    "isnin": (0, "isnin", "monday"),
    "monday": (0, "isnin", "monday"),
    "selasa": (1, "selasa", "tuesday"),
    "tuesday": (1, "selasa", "tuesday"),
    "rabu": (2, "rabu", "wednesday"),
    "wednesday": (2, "rabu", "wednesday"),
    "khamis": (3, "khamis", "thursday"),
    "thursday": (3, "khamis", "thursday"),
    "jumaat": (4, "jumaat", "friday"),
    "friday": (4, "jumaat", "friday"),
    "sabtu": (5, "sabtu", "saturday"),
    "saturday": (5, "sabtu", "saturday"),
    "ahad": (6, "ahad", "sunday"),
    "sunday": (6, "ahad", "sunday"),
}

_MONTH_TO_NUM: Dict[str, int] = {
    "januari": 1, "january": 1,
    "februari": 2, "february": 2,
    "mac": 3, "march": 3,
    "april": 4,
    "mei": 5, "may": 5,
    "jun": 6, "june": 6,
    "julai": 7, "july": 7,
    "ogos": 8, "august": 8,
    "september": 9,
    "oktober": 10, "october": 10,
    "november": 11,
    "disember": 12, "december": 12,
}

_WEEKDAY_DATE_PAT = re.compile(
    r'\b(pada\s+)?(?:hari\s+)?'
    r'(Isnin|Selasa|Rabu|Khamis|Jumaat|Sabtu|Ahad|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)'
    r'(?:,\s*|\s*&\s*|\s+)(\d{1,2})\s+([A-Za-z]+)(?:\s+(\d{4}))?\b',
    re.IGNORECASE,
)

_AGENDA_PURPOSE_PAT = re.compile(
    r'\b(?:agenda\s+utama|tujuan\s+mesyuarat|objektif\s+utama|'
    r'dipanggil\s+khusus\s+untuk\s+membincangkan|main\s+objective\s+is|'
    r'purpose\s+of\s+(?:this|today(?:\'s)?)\s+meeting)\b',
    re.IGNORECASE,
)

_EXPLICIT_RESOLUTION_MARKER_PAT = re.compile(
    r'\b(?:mesyuarat\s+bersetuju|jawatankuasa\s+bersetuju|sebulat\s+suara\s+bersetuju|'
    r'diluluskan|ditetapkan|dipersetujui|disahkan|diputuskan|confirm\s+masuk)\b',
    re.IGNORECASE,
)


def sanitize_ungrounded_weekdays(text: str, transcript_text: str) -> str:
    """
    Strip fabricated or calendar-contradicting weekday prefixes before calendar dates
    (e.g., 'pada hari Isnin, 23 Disember 2026' -> 'pada 23 Disember 2026') while
    preserving valid grounded weekdays.
    """
    if not text:
        return ""
    tr_low = (transcript_text or "").lower()

    def _repl(m: re.Match) -> str:
        pada_prefix = m.group(1) or ""
        wd_raw = m.group(2)
        day_str = m.group(3)
        month_str = m.group(4)
        year_str = m.group(5) or ""

        month_num = _MONTH_TO_NUM.get(month_str.lower())
        if not month_num:
            return m.group(0)

        wd_info = _WEEKDAY_INFO.get(wd_raw.lower())
        if not wd_info:
            return m.group(0)
        stated_wd_num, bm_wd, en_wd = wd_info

        # Condition 1: Neither BM nor EN weekday appears in the source transcript
        weekday_in_transcript = bool(
            re.search(r'\b' + bm_wd + r'\b', tr_low) or re.search(r'\b' + en_wd + r'\b', tr_low)
        )

        # Condition 2: 4-digit year present and actual calendar weekday contradicts stated weekday
        calendar_contradicts = False
        if year_str:
            try:
                actual_wd = datetime.date(int(year_str), month_num, int(day_str)).weekday()
                if actual_wd != stated_wd_num:
                    calendar_contradicts = True
            except ValueError:
                calendar_contradicts = True

        if (not weekday_in_transcript) or calendar_contradicts:
            date_part = f"{day_str} {month_str}" + (f" {year_str}" if year_str else "")
            return f"{pada_prefix}{date_part}"
        return m.group(0)

    return _WEEKDAY_DATE_PAT.sub(_repl, str(text))


_GROUNDED_DATE_DM_PAT = re.compile(
    r"\b(\d{1,2})\s+(Januari|Februari|Mac|April|Mei|Jun|Julai|Ogos|September|Oktober|November|Disember|"
    r"January|February|March|April|May|June|July|August|September|October|November|December)"
    r"(?:\s+(\d{4}))?\b",
    re.IGNORECASE,
)

_GROUNDED_DATE_MD_PAT = re.compile(
    r"\b(Januari|Februari|Mac|April|Mei|Jun|Julai|Ogos|September|Oktober|November|Disember|"
    r"January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?\b",
    re.IGNORECASE,
)


def sanitize_ungrounded_dates(text: str, transcript_text: str, replace_with: str = "") -> str:
    """
    Strip or replace calendar dates ('DD Month [YYYY]') that do not appear in the
    source transcript (matching both 'DD Month' and 'Month DD' in BM/EN).
    """
    if not text:
        return ""
    tr = transcript_text or ""
    grounded_dm: Set[Tuple[int, int]] = set()
    for m in _GROUNDED_DATE_DM_PAT.finditer(tr):
        m_num = _MONTH_TO_NUM.get(m.group(2).lower())
        if m_num:
            grounded_dm.add((int(m.group(1)), m_num))
    for m in _GROUNDED_DATE_MD_PAT.finditer(tr):
        m_num = _MONTH_TO_NUM.get(m.group(1).lower())
        if m_num:
            grounded_dm.add((int(m.group(2)), m_num))

    def _repl(m: re.Match) -> str:
        day_i = int(m.group(1))
        m_num = _MONTH_TO_NUM.get(m.group(2).lower())
        if m_num and (day_i, m_num) in grounded_dm:
            return m.group(0)
        return replace_with

    cleaned = _GROUNDED_DATE_DM_PAT.sub(_repl, str(text))
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,;:-")
    if replace_with and not cleaned:
        return replace_with
    return cleaned


_PIC_REASSIGN_PATTERNS = [
    # "serahkan tugas PIC [audit] kepada Puan Nadia" / "hand over to ..." / "reassign to ..."
    re.compile(
        r"(?:serahkan\s+(?:tugas\s+)?(?:pic|tanggungjawab)?(?:\s+[a-zA-Z0-9\-]+){0,3}\s*kepada|"
        r"tukar\s+pic(?:\s+daripada\s+[^,.]+?)?\s+kepada|gantikan\s+dengan|dilantik\s+sebagai\s+pic\s+baharu|"
        r"ambil\s+alih\s+(?:tugas\s+)?daripada|reassign(?:ed)?\s+(?:pic\s+)?to|"
        r"hand(?:ed)?\s+over\s+(?:to|pic\s+to)|take\s+over\s+from)",
        re.IGNORECASE,
    ),
]

_HONORIFIC_NAME_RE = re.compile(
    r"\b((?:Dato'?|Datin|Tan Sri|Dr\.?|Prof\.?|Tuan|Puan|Encik|Cik|Mr\.?|Mrs\.?|Ms\.?)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b"
)


def filter_superseded_pic_actions(actions: List[Any], transcript_text: str) -> List[Any]:
    """
    Deterministically drop action rows assigned to a PIC who was explicitly
    superseded/reassigned later in the transcript (BM & EN), provided the new
    PIC already has an action row in `actions`, or reassign if no separate row exists yet.
    """
    if not actions or not transcript_text:
        return actions

    lines = [ln.strip() for ln in transcript_text.splitlines() if ln.strip()]
    superseded_names: Set[str] = set()
    new_pic_names: Set[str] = set()

    for ln in lines:
        if not any(p.search(ln) for p in _PIC_REASSIGN_PATTERNS):
            continue
        low = ln.lower()
        # Speaker at start of line ("Encik Faizal: ... serahkan tugas PIC kepada Puan Nadia")
        spk_m = re.match(r"^([^:]{2,50}):\s*(.*)$", ln)
        speaker_raw = spk_m.group(1).strip() if spk_m else ""
        body = spk_m.group(2) if spk_m else ln

        # Extract named individuals in body
        names_in_body = [m.group(1).strip() for m in _HONORIFIC_NAME_RE.finditer(body)]

        # Case 1: Speaker hands over to someone else ("saya setuju ... serahkan tugas PIC kepada Puan Nadia")
        if speaker_raw and any(k in low for k in ("serahkan", "hand over", "handed over", "reassign")):
            superseded_names.add(re.sub(r"\([^)]*\)", "", speaker_raw).strip().lower())
            for nm in names_in_body:
                if nm.lower() not in speaker_raw.lower():
                    new_pic_names.add(nm.lower())

        # Case 1b: "tukar PIC kepada X" / "gantikan dengan X"
        to_m = re.search(
            r"(?i:tukar\s+pic\s+(?:daripada\s+[^,.]+?\s+)?kepada|gantikan\s+dengan|serahkan\s+(?:tugas\s+)?(?:pic|tanggungjawab)?(?:\s+[a-zA-Z0-9\-]+){0,3}\s*kepada)\s+"
            r"((?:Dato'?|Datin|Tan\s+Sri|Dr\.?|Prof\.?|Tuan|Puan|Encik|Cik|Mr\.?|Mrs\.?|Ms\.?)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
            body,
        )
        if to_m:
            new_pic_names.add(to_m.group(1).strip().lower())
            if speaker_raw and to_m.group(1).strip().lower() not in speaker_raw.lower() and "daripada" not in low:
                superseded_names.add(re.sub(r"\([^)]*\)", "", speaker_raw).strip().lower())

        # Case 2: "ambil alih daripada X" / "take over from X" / "tukar PIC daripada X"
        from_m = re.search(r"(?:daripada|from)\s+((?:Dato'?|Datin|Tan\s+Sri|Dr\.?|Prof\.?|Tuan|Puan|Encik|Cik|Mr\.?|Mrs\.?|Ms\.?)\s+[A-Z][a-z]+)", body, re.IGNORECASE)
        if from_m:
            superseded_names.add(from_m.group(1).strip().lower())

        # Case 3: "X dilantik sebagai PIC baharu"
        new_m = re.search(r"((?:Dato'?|Datin|Tan\s+Sri|Dr\.?|Prof\.?|Tuan|Puan|Encik|Cik|Mr\.?|Mrs\.?|Ms\.?)\s+[A-Z][a-z]+)\s+dilantik\s+sebagai\s+pic\s+baharu", body, re.IGNORECASE)
        if new_m:
            new_pic_names.add(new_m.group(1).strip().lower())

    if not superseded_names or not new_pic_names:
        return actions

    # Check if at least one action row already belongs to a new PIC
    def _get_pic(a: Any) -> str:
        return str(a.get("pihak_berkaitan", "") if isinstance(a, dict) else getattr(a, "pihak_berkaitan", "")).strip().lower()

    has_new_pic_row = any(
        any(np in _get_pic(a) or np.split()[-1] in _get_pic(a) for np in new_pic_names)
        for a in actions
    )
    primary_new_pic = sorted(new_pic_names)[0].title()

    filtered = []
    for a in actions:
        pic_l = _get_pic(a)
        is_superseded = any(
            sp in pic_l or (len(sp.split()[-1]) >= 3 and sp.split()[-1] in pic_l)
            for sp in superseded_names
        )
        is_new = any(
            np in pic_l or (len(np.split()[-1]) >= 3 and np.split()[-1] in pic_l)
            for np in new_pic_names
        )
        if is_superseded and not is_new:
            if has_new_pic_row:
                continue
            # Reassign to the new PIC if no separate row exists for them yet
            if isinstance(a, dict):
                a["pihak_berkaitan"] = primary_new_pic
            else:
                setattr(a, "pihak_berkaitan", primary_new_pic)
        elif is_superseded and is_new:
            # Strip superseded PIC from combined assignee string
            if isinstance(a, dict):
                a["pihak_berkaitan"] = primary_new_pic
            else:
                setattr(a, "pihak_berkaitan", primary_new_pic)
        filtered.append(a)

    return filtered or actions


def neutralize_ungrounded_institutional_entities(text: str, source_transcript_lower: str) -> str:
    """
    Deterministically neutralize high-risk institutional entities ('kerajaan', 'kementerian',
    'pihak berkuasa', 'parlimen') when no equivalent term exists in the source transcript.
    """
    if not text or not source_transcript_lower:
        return text or ""
    out = str(text)
    for pat, equivalents, replacement in _INSTITUTIONAL_ENTITY_RULES:
        if pat.search(out) and not any(
            re.search(r'\b' + re.escape(eq) + r'\b', source_transcript_lower) for eq in equivalents
        ):
            def _repl(m: re.Match, rep: str = replacement) -> str:
                w = m.group(0)
                if w.isupper() and len(w) > 1:
                    return rep.upper()
                if w and w[0].isupper():
                    return rep[0].upper() + rep[1:]
                return rep
            out = pat.sub(_repl, out)
    return out


def extract_explicit_calendar_date(line_text: str) -> str:
    """Extract an explicit calendar date (e.g. 'December 18, 2026' or '22 Disember') formatted in Malaysian BM."""
    if not line_text:
        return ""
    m_df = _CAL_DATE_DAY_FIRST_PAT.search(line_text)
    if m_df:
        day = m_df.group(1)
        mon = _EN_TO_BM_MONTH.get(m_df.group(2).lower(), m_df.group(2).capitalize())
        yr = f" {m_df.group(3)}" if m_df.group(3) else ""
        return f"{day} {mon}{yr}"
    m_ef = _CAL_DATE_EN_FIRST_PAT.search(line_text)
    if m_ef:
        mon = _EN_TO_BM_MONTH.get(m_ef.group(1).lower(), m_ef.group(1).capitalize())
        day = m_ef.group(2)
        yr = f" {m_ef.group(3)}" if m_ef.group(3) else ""
        return f"{day} {mon}{yr}"
    return ""


def _is_in_meeting_floor_cue(
    line_id: str,
    line_text: str,
    indexed_lines: Dict[str, Dict[str, Any]],
) -> bool:
    """
    Return True if the cited turn is an immediate in-meeting floor handoff
    (e.g. 'sila bentangkan status kewangan semasa', 'bentangkan slaid sekarang', 'kongsikan di skrin')
    fulfilled within the next 1-2 turns or explicitly marked immediate ('sekarang', 'di skrin').
    """
    if not line_text or not _FLOOR_HANDOFF_PAT.search(line_text):
        return False
    # If the floor instruction itself specifies a future calendar date/day deadline, it may be a post-meeting task
    if extract_explicit_calendar_date(line_text):
        return False
    # Immediate live cues ('sekarang', 'di skrin', 'pada skrin', 'share screen', 'sila bentangkan') are always floor handoffs
    if re.search(r'\b(?:sekarang|di\s+skrin|pada\s+skrin|share\s+screen|sila\s+bentang(?:kan)?)\b', line_text, re.IGNORECASE):
        return True
    m = re.match(r'^L(\d+)$', line_id or "")
    if not m:
        return True
    num = int(m.group(1))
    curr_spk = str((indexed_lines.get(line_id) or {}).get("speaker") or "").strip().lower()
    for next_num in (num + 1, num + 2):
        nxt = indexed_lines.get(f"L{next_num:03d}")
        if not nxt:
            continue
        nxt_spk = str(nxt.get("speaker") or "").strip().lower()
        nxt_txt = str(nxt.get("text") or "").strip()
        if nxt_txt and len(nxt_txt.split()) >= 4 and (not curr_spk or nxt_spk != curr_spk):
            return True
    return False


def _is_pure_request_assigned_to_requester(
    line_text: str,
    line_speaker: str,
    who: str,
) -> bool:
    """Return True if the cited line is a pure statement of need/request without self-delivery commitment, wrongly assigned to the requester."""
    if not line_text or not line_speaker or not who:
        return False
    if not _PURE_REQUEST_NEED_PAT.search(line_text):
        return False
    if _SELF_DELIVERY_COMMIT_PAT.search(line_text):
        return False
    spk_clean = re.sub(r'\(.*?\)', '', line_speaker).strip().lower()
    who_clean = re.sub(r'\(.*?\)', '', who).strip().lower()
    if not spk_clean or not who_clean:
        return False
    if spk_clean == who_clean or spk_clean in who_clean or who_clean in spk_clean:
        return True
    title_stop = {"encik", "puan", "cik", "tuan", "dr", "prof", "datuk", "dato", "tan", "sri"}
    spk_toks = {t for t in spk_clean.split() if len(t) >= 3 and t.rstrip(".") not in title_stop}
    who_toks = {t for t in who_clean.split() if len(t) >= 3 and t.rstrip(".") not in title_stop}
    return bool(spk_toks and who_toks and (spk_toks & who_toks))


def ground_minutes_output(
    parsed_json: Dict[str, Any],
    indexed_lines: Dict[str, Dict[str, Any]],
    chair_deadline: Optional[str] = None,
    stats_out: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    """
    Pure deterministic validator that runs BEFORE PDF/DOCX rendering:
    - Drops any Section 3 decision or Section 4 action item whose `line_id` does not exist
      or whose normalized `quote` is not found in that exact transcript line (>= 0.85 token-overlap fallback).
    - Rejects items with hallucinated numbers not present in the cited transcript line.
    - Verifies action item deadlines against the cited line or `chair_deadline`; otherwise resets to 'Tidak dinyatakan'.
    - Strips `line_id` and `quote` before passing data downstream to pdf_generator.py / docx_generator.py.
    - Optionally populates `stats_out` in-place with rejection counts for RSI telemetry.
    """
    if not isinstance(parsed_json, dict):
        return {}

    counts: Dict[str, int] = {
        "rejected_numbers": 0,
        "rejected_past_work": 0,
        "rejected_ungrounded_quotes": 0,
        "rejected_deadlines": 0,
        "rejected_non_decision": 0,
    }

    result = dict(parsed_json)
    full_source_lower = " ".join(
        str((v or {}).get("text") or "") for v in (indexed_lines or {}).values()
    ).lower()

    # --- Section 2: neutralize ungrounded institutional entities ---
    raw_perkara = result.get("perkara_dibincangkan")
    if isinstance(raw_perkara, list) and full_source_lower:
        clean_perkara = []
        for tp in raw_perkara:
            if isinstance(tp, dict):
                tp_copy = dict(tp)
                if isinstance(tp_copy.get("tajuk"), str):
                    tp_copy["tajuk"] = neutralize_ungrounded_institutional_entities(tp_copy["tajuk"], full_source_lower)
                if isinstance(tp_copy.get("subpoints"), list):
                    tp_copy["subpoints"] = [
                        neutralize_ungrounded_institutional_entities(sp, full_source_lower) if isinstance(sp, str) else sp
                        for sp in tp_copy["subpoints"]
                    ]
                clean_perkara.append(tp_copy)
            else:
                clean_perkara.append(tp)
        result["perkara_dibincangkan"] = clean_perkara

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
                    counts["rejected_ungrounded_quotes"] += 1
                    logger.debug("Grounding dropped decision (invalid line_id=%r): %s", line_id, teks[:80])
                    continue
                line_entry = indexed_lines[line_id]
                line_text = str(line_entry.get("text") or "")
                if not _quote_matches_line(quote, line_text):
                    counts["rejected_ungrounded_quotes"] += 1
                    logger.debug("Grounding dropped decision (quote mismatch on %s): %s", line_id, teks[:80])
                    continue
                if _has_hallucinated_numbers(teks, line_text):
                    counts["rejected_numbers"] += 1
                    logger.debug("Grounding dropped decision (hallucinated number on %s): %s", line_id, teks[:80])
                    continue
                if _ADJOURNMENT_PAT.search(teks) or _ADJOURNMENT_PAT.search(line_text):
                    counts["rejected_non_decision"] += 1
                    logger.debug("Grounding dropped adjournment line from Section 3 on %s: %s", line_id, teks[:80])
                    continue
                if _SEC3_TRUNCATED_FRAG_PAT.match(teks) or re.search(r'\bRM\s*\.?$', teks, re.IGNORECASE):
                    counts["rejected_non_decision"] += 1
                    logger.debug("Grounding dropped truncated mid-clause Section 3 fragment on %s: %s", line_id, teks[:80])
                    continue
                if not (has_decision_stem(teks) or has_decision_stem(line_text)):
                    counts["rejected_non_decision"] += 1
                    logger.debug("Grounding dropped non-decision status/metric on %s: %s", line_id, teks[:80])
                    continue
                is_agenda_purpose = bool(
                    _AGENDA_PURPOSE_PAT.search(line_text)
                    or _AGENDA_PURPOSE_PAT.search(quote)
                    or (line_id in {"L001", "L002", "L003"} and _AGENDA_PURPOSE_PAT.search(teks))
                )
                if is_agenda_purpose and not _EXPLICIT_RESOLUTION_MARKER_PAT.search(line_text):
                    counts["rejected_non_decision"] += 1
                    logger.debug("Grounding dropped opening agenda/purpose statement on %s: %s", line_id, teks[:80])
                    continue
                if full_source_lower:
                    teks = neutralize_ungrounded_institutional_entities(teks, full_source_lower)
                grounded_decisions.append(teks)
            elif isinstance(item, str):
                # Legacy plain-string fallback (only when indexed_lines is empty or mock didn't return dicts)
                if not indexed_lines:
                    cleaned_s = item.strip()
                    if cleaned_s:
                        grounded_decisions.append(cleaned_s)
                else:
                    # In strict line-indexed mode, plain strings without line_id/quote are ungrounded
                    counts["rejected_ungrounded_quotes"] += 1
                    logger.debug("Grounding dropped unindexed plain-string decision: %s", item[:80])
        result["keputusan_mesyuarat"] = grounded_decisions

    # --- Section 4: tindakan_susulan (5W1H + legacy compatible) ---
    raw_actions = result.get("tindakan_susulan")
    if isinstance(raw_actions, list):
        grounded_actions: List[Dict[str, str]] = []
        for item in raw_actions:
            if not isinstance(item, dict):
                continue
            what = str(item.get("what") or item.get("tindakan") or "").strip()
            who = str(item.get("who") or item.get("pihak_berkaitan") or "").strip() or "Tidak dinyatakan"
            when = str(item.get("when") or item.get("sasaran_status") or "").strip()
            where = str(item.get("where") or "").strip()
            how = str(item.get("how") or "").strip()
            why = str(item.get("why") or "").strip()
            if not what:
                continue

            if indexed_lines:
                line_id = _normalize_line_id(item.get("line_id"))
                quote = str(item.get("quote") or "").strip()
                if not line_id or line_id not in indexed_lines:
                    counts["rejected_ungrounded_quotes"] += 1
                    logger.debug("Grounding dropped action (invalid line_id=%r): %s", line_id, what[:80])
                    continue
                line_entry = indexed_lines[line_id]
                line_text = str(line_entry.get("text") or "")
                if not _quote_matches_line(quote, line_text):
                    counts["rejected_ungrounded_quotes"] += 1
                    logger.debug("Grounding dropped action (quote mismatch on %s): %s", line_id, what[:80])
                    continue
                if _is_completed_past_action_or_answered_question(quote, line_id, indexed_lines):
                    counts["rejected_past_work"] += 1
                    logger.debug("Grounding dropped past/question action on %s: %s", line_id, what[:80])
                    continue
                if _is_pure_request_assigned_to_requester(line_text, str(line_entry.get("speaker") or ""), who):
                    counts["rejected_past_work"] += 1
                    logger.debug("Grounding dropped pure need/request assigned to requester on %s: %s", line_id, what[:80])
                    continue
                if _is_in_meeting_floor_cue(line_id, line_text, indexed_lines):
                    counts["rejected_past_work"] += 1
                    logger.debug("Grounding dropped in-meeting floor handoff cue on %s: %s", line_id, what[:80])
                    continue
                if _has_hallucinated_numbers(what, line_text):
                    counts["rejected_numbers"] += 1
                    logger.debug("Grounding dropped action (hallucinated number on %s): %s", line_id, what[:80])
                    continue
                adj_context = _get_adjacent_same_speaker_context(line_id, indexed_lines)
                line_spk_raw = str(line_entry.get("speaker") or "").strip()
                line_spk_clean = re.sub(r'\(.*?\)', '', line_spk_raw).strip()
                line_spk_low = line_spk_clean.lower()
                # Unassigned PIC protection: if the cited line or adjacent turn explicitly states owner is undecided, force 'Tidak dinyatakan'
                if _UNDECIDED_PIC_PAT.search(line_text) or _UNDECIDED_PIC_PAT.search(adj_context):
                    who = "Tidak dinyatakan"
                else:
                    # Delegation accuracy: match comma-optional '[Nama B] [,] sila/tolong/mohon/pastikan/ambil tanggungjawab'
                    # or 'serahkan ... kepada [Nama B]' / 'tukar PIC kepada [Nama B]' against known attendees.
                    m_del_to = re.search(
                        r'(?i:(?:saya\s+)?serahkan\s+(?:tugas\s+)?(?:pic\s+)?(?:\w+\s+){0,2}kepada|(?:kita\s+)?tukar\s+pic\s+kepada)\s+'
                        r'((?:Dato\'?|Datin|Tan\s+Sri|Dr\.?|Prof\.?|Tuan|Puan|Encik|Cik|Mr\.?|Mrs\.?|Ms\.?)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)',
                        line_text,
                    )
                    if not m_del_to:
                        m_del_to = re.search(
                            r'\b((?:Dato\'?|Datin|Tan\s+Sri|Dr\.?|Prof\.?|Tuan|Puan|Encik|Cik|Mr\.?|Mrs\.?|Ms\.?)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s*,?\s*'
                            r'(?i:sila|tolong|mohon|pastikan|ambil\s+tanggungjawab|(?:kamu|awak|anda)\s+(?:ambil\s+tanggungjawab|urus(?:kan)?|sedia(?:kan)?|bangun(?:kan)?|buat|siap(?:kan)?|handle|pegang|kendali(?:kan)?|selaras(?:kan)?|semak|hantar|tulis|rangka))\b',
                            line_text,
                        )
                    if m_del_to:
                        del_person = m_del_to.group(1).strip()
                        if del_person.lower() not in line_spk_low:
                            who = del_person
                    else:
                        # Also match bare first-name delegation ('Farah sila edarkan...', 'Jason, kamu ambil tanggungjawab...') against known speakers
                        known_spks = {
                            str((v or {}).get("speaker") or "").strip()
                            for v in indexed_lines.values()
                            if (v or {}).get("speaker")
                        }
                        title_stop_g = {"encik", "puan", "cik", "tuan", "dr", "prof", "datuk", "dato", "tan", "sri"}
                        for k_spk in known_spks:
                            k_clean = re.sub(r'\(.*?\)', '', k_spk).strip()
                            if not k_clean or k_clean.lower() == line_spk_low:
                                continue
                            k_toks = [t for t in k_clean.split() if len(t) >= 3 and t.lower().rstrip('.') not in title_stop_g]
                            for k_tok in k_toks:
                                if re.search(
                                    r'\b(?:(?:Encik|Puan|Cik|Tuan|Dr\.?|Prof\.?)\s+)?' + re.escape(k_tok) +
                                    r'\s*,?\s*(?:sila|tolong|mohon|pastikan|ambil\s+tanggungjawab|(?:kamu|awak|anda)\s+(?:ambil\s+tanggungjawab|urus(?:kan)?|sedia(?:kan)?|bangun(?:kan)?|buat|siap(?:kan)?|handle|pegang|kendali(?:kan)?|selaras(?:kan)?|semak|hantar|tulis|rangka))\b',
                                    line_text,
                                    re.IGNORECASE,
                                ):
                                    who = k_spk
                                    break
                            else:
                                continue
                            break
                grounded_where = _ground_optional_5w1h_field(where, adj_context)
                grounded_how = _ground_optional_5w1h_field(how, adj_context)
                grounded_why = _ground_optional_5w1h_field(why, adj_context)
                composed_tindakan = compose_5w1h_action_sentence(what, grounded_where, grounded_how, grounded_why)
                # Speaker-accurate 'saya' replacement in Section 4 using the actual speaker of the cited [L###] line
                if line_spk_clean and re.search(r'\bsaya\b', composed_tindakan, re.IGNORECASE):
                    composed_tindakan = re.sub(
                        r'\b(kepada|daripada|dengan|untuk)\s+saya\b',
                        rf'\1 {line_spk_clean}',
                        composed_tindakan,
                        flags=re.IGNORECASE,
                    )
                verified_deadline = _verify_deadline(when, line_text, chair_deadline)
                if verified_deadline == "Tidak dinyatakan":
                    backfilled_cal = extract_explicit_calendar_date(line_text)
                    if backfilled_cal:
                        # Only backfill if date is not strictly earlier than meeting date
                        m_dt = _extract_meeting_date_from_indexed_lines(indexed_lines)
                        bf_dates = _parse_calendar_dates_in_text(backfilled_cal, default_year=m_dt.year if m_dt else None)
                        if not (m_dt and bf_dates and bf_dates[0] < m_dt):
                            verified_deadline = backfilled_cal
                if verified_deadline != "Tidak dinyatakan":
                    verified_deadline = sanitize_ungrounded_weekdays(verified_deadline, full_source_lower)
                # Reject bare floor-handoff tasks ('Bentangkan slaid...', 'Kongsikan dapatan...') when no future target date exists
                if _BARE_FLOOR_TASK_PAT.match(composed_tindakan) and verified_deadline == "Tidak dinyatakan":
                    counts["rejected_past_work"] += 1
                    logger.debug("Grounding dropped bare floor-handoff task on %s: %s", line_id, composed_tindakan[:80])
                    continue
                if (
                    when
                    and when.lower() not in {"tidak dinyatakan", "-", "n/a", "tiada", "none"}
                    and verified_deadline == "Tidak dinyatakan"
                ):
                    counts["rejected_deadlines"] += 1
            else:
                composed_tindakan = compose_5w1h_action_sentence(what, where, how, why)
                verified_deadline = when or "Tidak dinyatakan"

            grounded_actions.append({
                "tindakan": composed_tindakan,
                "pihak_berkaitan": who,
                "sasaran_status": verified_deadline,
            })
        result["tindakan_susulan"] = grounded_actions

    if isinstance(stats_out, dict):
        for k, v in counts.items():
            stats_out[k] = int(stats_out.get(k, 0)) + v

    return result
