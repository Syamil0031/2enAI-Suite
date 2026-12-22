"""
Pure deterministic topic segmentation, neutral heading derivation, framing sanitization,
assignee resolution, and Section 4 action validation helpers extracted from ai-service/main.py
as Wave 1B for rust-anything.
"""

import re
from typing import Any, Dict, List, Optional, Tuple

from dialogue_pronouns import clean_speaker_prefix
from minutes_core import (
    _DEDUP_FUNCTION_WORDS,
    is_action_placeholder_leak,
    is_invalid_or_bare_action_task,
    split_sentences,
    title_case_malay_heading,
    trim_dangling_heading_tail,
)


_PAREN_STATUS_TAG_PAT = re.compile(
    r'\s*\(\s*(diluluskan|disahkan|ditolak|selesai|dipersetujui|muktamad|approved|confirmed|rejected|completed)\s*\)',
    re.IGNORECASE,
)


def strip_ungrounded_status_tags(
    bullet: str,
    turns_list: List[Tuple[str, str]],
    transcript_low: str = "",
) -> str:
    """
    Strips hallucinated parenthetical status tags like '(diluluskan)', '(disahkan)', '(ditolak)',
    '(selesai)', '(approved)' from Section 2 bullets UNLESS that exact status word appears
    in the matched source transcript turn.
    """
    if not bullet or "(" not in bullet or not _PAREN_STATUS_TAG_PAT.search(bullet):
        return bullet

    bullet_wo_tags = _PAREN_STATUS_TAG_PAT.sub("", bullet).strip()
    bullet_toks = {
        t for t in re.findall(r'[a-z0-9]{3,}', bullet_wo_tags.lower())
        if t not in _DEDUP_FUNCTION_WORDS
    }
    matched_turn_low = ""
    if turns_list and bullet_toks:
        best_ov = 0
        for _, u_t in turns_list:
            u_low = u_t.lower()
            u_toks = set(re.findall(r'[a-z0-9]{3,}', u_low)) - _DEDUP_FUNCTION_WORDS
            ov = len(bullet_toks & u_toks)
            if ov > best_ov:
                best_ov = ov
                matched_turn_low = u_low
    check_text = matched_turn_low if matched_turn_low else (transcript_low or "")

    def _keep_or_strip(m: re.Match) -> str:
        tag_word = m.group(1).strip().lower()
        if check_text and re.search(r'\b' + re.escape(tag_word) + r'\b', check_text):
            return m.group(0)
        return ""

    cleaned = _PAREN_STATUS_TAG_PAT.sub(_keep_or_strip, bullet)
    cleaned = re.sub(r'\s+([.,;:])', r'\1', cleaned)
    cleaned = re.sub(r'\s{2,}', ' ', cleaned).strip()
    return cleaned


def strip_leading_pic_name(task_str: str, assignee: str) -> str:
    """
    If a Section 4 task begins with the assigned PIC's own name (e.g. '<Name> menerbitkan ...'),
    strips the leading name and capitalizes the active verb cleanly.
    """
    if not task_str or not assignee:
        return task_str
    s = task_str.strip()
    if not s or "tidak dinyatakan" in assignee.lower():
        return s
    clean_pic = re.sub(r'\(.*?\)', '', assignee).strip()
    if not clean_pic:
        return s
    honorific_set = {"encik", "puan", "cik", "tuan", "dr", "dr.", "prof", "prof.", "datuk", "dato", "dato'", "tan", "sri"}
    parts = [p for p in clean_pic.split() if p]
    bare_parts = [p for p in parts if p.lower().rstrip('.') not in honorific_set]

    candidates: List[str] = [clean_pic]
    if bare_parts:
        bare_full = " ".join(bare_parts)
        if bare_full.lower() != clean_pic.lower():
            candidates.append(bare_full)
        if len(bare_parts[0]) >= 3 and bare_parts[0].lower() != bare_full.lower():
            candidates.append(bare_parts[0])
    candidates.sort(key=len, reverse=True)

    non_verb_starters = {"dan", "atau", "serta", "dengan", "bersama", "kepada", "daripada", "untuk", "bagi", "di", "ke"}
    for cand in candidates:
        pat = re.compile(
            r'^(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?|datuk|dato\'?|tan\s+sri)\s+)?'
            + re.escape(cand)
            + r'(?:\s*\([^)]*\))?(?:\s+(?:pula|juga|perlu|hendaklah|mesti|akan|kena|tolong|boleh))?[\s,:-]+(.+)$',
            re.IGNORECASE,
        )
        m = pat.match(s)
        if m:
            rem = m.group(1).strip()
            rem_words = rem.split()
            if len(rem_words) >= 2 and rem_words[0].lower() not in non_verb_starters:
                return rem[0].upper() + rem[1:]
    return s


def action_task_richness_key(task_str: str) -> Tuple[int, int, int, int, int, int]:
    """
    Scores a Section 4 task description so merging a delegation turn + confirmation turn
    always prefers the richer active-voice task over passive, anaphoric, or short fragments.
    """
    low = (task_str or "").strip().lower()
    words = [w for w in re.findall(r'[a-zA-Z0-9]+', low) if len(w) >= 2]
    is_anaphoric = (
        any(k in low for k in ("tersebut", "kedua-duanya", "disahkan melalui"))
        or low.startswith("siap ")
    )
    is_passive = bool(
        re.match(r'^di[a-z]{3,}\b', low)
        or re.search(r'\bakan\s+di[a-z]{3,}\b', low)
        or re.search(r'\bakan\s+(?:siap|selesai)\b', low)
    )
    is_active_verb = bool(re.match(
        r'^(?:me[a-z]{3,}|ber[a-z]{3,}|siapkan|sediakan|hantar|serahkan|kemas\s+kini|draf|laksana|selaras|selaraskan|'
        r'susun|semak|edarkan|lancarkan|lengkapkan|selesaikan|muktamadkan|bentangkan|apply|prepare|send|update|finalize|complete|draft|review|submit|share|coordinate)\b',
        low,
    ))
    is_adequate_len = len(words) >= 4
    return (
        1 if is_adequate_len else 0,
        0 if is_anaphoric else 1,
        0 if is_passive else 1,
        1 if is_active_verb else 0,
        len(words),
        len(task_str or ""),
    )


def validate_raw_action_items(raw_actions: Any) -> Tuple[bool, str]:
    """
    Deterministic guardrail validating extracted Section 4 action items BEFORE rendering.
    """
    if not isinstance(raw_actions, list):
        return (False, "invalid_type")
    if not raw_actions:
        return (True, "empty")

    seen_tasks = set()
    for item in raw_actions:
        if not isinstance(item, dict):
            continue
        t = str(item.get("tindakan") or item.get("task") or "").strip()
        if is_action_placeholder_leak(t):
            return (False, f"placeholder_leak:{t[:40]}")
        if is_invalid_or_bare_action_task(t):
            return (False, f"invalid_or_bare_task:{t[:40]}")
        norm_t = re.sub(r'[^a-z0-9]', '', t.lower())
        if len(norm_t) >= 6:
            if norm_t in seen_tasks:
                return (False, f"duplicate_identical_tasks:{t[:40]}")
            seen_tasks.add(norm_t)
    return (True, "ok")


_CASUAL_ACTION_VERB_PAT = (
    r'(?:'
    r'me(?:m|n|ng|ny|l|r)[a-z]{3,}|'
    r'hantar|semak|siap(?:kan)?|sedia(?:kan)?|kemas\s+kini|baik(?:i|pulih)|buat|urus(?:kan)?|'
    r'selaras(?:kan)?|hubungi|susul(?:i)?|pastikan|kongsi(?:kan)?|edar(?:kan)?|terbit(?:kan)?|'
    r'lancar(?:kan)?|sahkan|bentang(?:kan)?|tulis|rangka|susun|bina|pasang|uji|tukar|'
    r'pindah(?:kan)?|kumpul(?:kan)?|serah(?:kan)?|masuk(?:kan)?|muat\s+naik|tolong\s+[a-z]{3,}|'
    r'check|fix|send|update|prepare|review|deploy|test|verify|confirm|submit|share|draft|'
    r'create|build|push|merge|patch|restart|scale|contact|email|call|schedule|upload|sync|'
    r'clean|finalize|publish|migrate|investigate|debug|monitor|coordinate|follow\s*up|'
    r'track|resolve|complete|deliver|handle|settle'
    r')'
)


def resolve_named_assignee_in_text(
    text: str,
    explicit_speakers: List[str],
    exclude_speaker: str = "",
) -> Optional[str]:
    """
    Verb-agnostic named-assignee detector: checks if `text` explicitly names a meeting participant
    as the grammatical subject before a future/obligation modal, object of delegation verb,
    or casual Malay/Manglish delegation without 'akan'.
    """
    if not text or not explicit_speakers:
        return None
    excl_clean = re.sub(r'\(.*?\)', '', exclude_speaker or "").strip().lower()
    title_stop = {"encik", "puan", "cik", "tuan", "dr", "prof", "datuk", "dato", "tan", "sri"}

    for full_sp in explicit_speakers:
        full_clean = re.sub(r'\(.*?\)', '', full_sp).strip().lower()
        if not full_clean or full_clean == excl_clean:
            continue
        tokens = [tok for tok in full_clean.split() if len(tok) > 2 and tok not in title_stop]
        for tok in tokens:
            pat_subj = re.compile(
                r'\b(?:encik|puan|cik|tuan|dr\.?|prof\.?)?\s*' + re.escape(tok) +
                r'\s+(?:pula\s+|juga\s+)?(?:akan|perlu|hendaklah|diminta|ditugaskan|will|shall|to)\s+[a-zA-Z]{3,}',
                re.IGNORECASE,
            )
            pat_obj = re.compile(
                r'\b(?:minta|meminta|arahkan|mengarahkan|tugaskan|menugaskan)\s+(?:encik|puan|cik|tuan|dr\.?|prof\.?)?\s*' +
                re.escape(tok) + r'\b',
                re.IGNORECASE,
            )
            pat_casual = re.compile(
                r'(?:^|[.!?;,]\s+|\b(?:dan|lepas\s+tu|then)\s+)'
                r'(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+)?' + re.escape(tok) +
                r'(?:\s*\([^)]*\))?(?:\s+(?:pula|juga|kena|tolong|boleh))?\s+'
                + _CASUAL_ACTION_VERB_PAT + r'\b',
                re.IGNORECASE,
            )
            # Vocative delegation with optional honorific/comma/colon or second-person 'kamu/awak/anda'
            # ('Puan Intan sila rancang...', '[Nama B], sediakan...', 'Baik Jason, kamu ambil tanggungjawab...')
            pat_vocative_comma = re.compile(
                r'\b(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+)?' + re.escape(tok) +
                r'(?:\s*\([^)]*\))?(?:'
                r'\s*[,:]\s*(?:(?:sila|tolong|mohon|please|kindly|ambil\s+tanggungjawab(?:\s+untuk)?|pula|juga|kena|boleh)\s+)?'
                + _CASUAL_ACTION_VERB_PAT + r'\b'
                r'|\s*,?\s*(?:sila|tolong|mohon|please|kindly)\s+[a-zA-Z]{3,}\b'
                r'|\s*,?\s*(?:kamu|awak|anda)\s+(?:ambil\s+tanggungjawab|urus(?:kan)?|sedia(?:kan)?|bangun(?:kan)?|buat|siap(?:kan)?|handle|pegang|kendali(?:kan)?|selaras(?:kan)?|semak|hantar|tulis|rangka)\b'
                r'|\s+ambil\s+tanggungjawab\b'
                r'|\s+pastikan\b)',
                re.IGNORECASE,
            )
            pat_cross_sent = re.compile(
                r'\b(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+)?' + re.escape(tok) +
                r'(?:\s*\([^)]*\))?\s*[.!?]\s*(?:sila|tolong|mohon|pastikan|sediakan|siapkan|hantar|semak|kemas\s+kini|susuli|hubungi|please|kindly|assign)\b',
                re.IGNORECASE,
            )
            if (
                pat_subj.search(text)
                or pat_obj.search(text)
                or pat_casual.search(text)
                or pat_vocative_comma.search(text)
                or pat_cross_sent.search(text)
            ):
                return full_sp
    return None


def detect_delegated_target(utt: str, speaker: str, explicit_speakers: List[str]) -> Optional[str]:
    """
    Detects if an utterance spoken by `speaker` is delegating an action to another participant.
    """
    return resolve_named_assignee_in_text(utt, explicit_speakers, exclude_speaker=speaker)


_DIRECTIONAL_FRAMING_WORDS = (
    "kenaikan", "penurunan", "peningkatan", "kemerosotan",
    "masalah", "kegagalan", "kejayaan", "krisis", "kejatuhan", "kerugian",
)

_NEUTRAL_FRAMING_CANDIDATES = (
    "unjuran", "peruntukan", "pengurusan", "semakan", "status",
    "pelan", "pelaksanaan", "kajian", "analisis", "cadangan", "kedudukan",
)


def derive_neutral_topic_heading(anchor_utt: str) -> str:
    """
    Derives a neutral, faithful subheading directly from a topic-transition question
    or discourse-shift opener in the transcript, never adding ungrounded directional words.
    """
    if not anchor_utt:
        return ""
    u = clean_speaker_prefix(anchor_utt).strip()

    m_start_topic = re.search(
        r'\b(?:(?:mari(?:lah)?\s+)?kita\s+mulakan\s+dengan\s+(?:gambaran\s+keseluruhan\s+)?|'
        r'(?:sekarang\s+|seterusnya[\s,]+)?(?:mari(?:lah)?\s+)?kita\s+(?:bincang(?:kan)?|lihat|semak|fokus)\s+(?:tentang|mengenai|berkenaan|pada)\s+)'
        r'([^?.\n]+)',
        u,
        re.IGNORECASE,
    )
    m_ked = re.search(r'\bbagaimanakah\s+((?:kedudukan|status|tahap|prestasi)\s+[^?.\n]+)', u, re.IGNORECASE)
    m_suku = re.search(r'\b(suku\s+(?:pertama|kedua|ketiga|keempat|1|2|3|4))\b', u, re.IGNORECASE)
    if m_ked:
        core = m_ked.group(1).strip()
        core = trim_dangling_heading_tail(core)
        core = re.sub(r'\b(?:kita|syarikat|kami|hari\s+ini|sekarang|tadi|nanti)\b', '', core, flags=re.IGNORECASE).strip()
        core = re.sub(r'\s+atau\s+([A-Z]{2,})\b', r' (\1)', core)
        if m_suku and m_suku.group(1).lower() not in core.lower():
            core = f"{core} {m_suku.group(1)}"
        core = trim_dangling_heading_tail(re.sub(r'\s+', ' ', core).strip(" ,.?!"))
        return title_case_malay_heading(core)

    if m_start_topic:
        core = m_start_topic.group(1).strip()
        core = re.sub(r'\s+yang\s+(?:dijalankan|dilaksanakan|disebut|dibincangkan)\s+.*$', '', core, flags=re.IGNORECASE).strip()
        core = trim_dangling_heading_tail(core)
        core = re.sub(r'\b(?:kita|syarikat|kami|tadi|nanti|hari\s+ini|minggu\s+lepas|bulan\s+lalu)\b', '', core, flags=re.IGNORECASE).strip()
        core = re.sub(r'\s+atau\s+([A-Z]{2,})\b', r' (\1)', core)
        core = trim_dangling_heading_tail(re.sub(r'\s+', ' ', core).strip(" ,.?!"))
        if len(core.split()) >= 2:
            return title_case_malay_heading(core)

    m_how = re.search(r'\bbagaimanakah\s+kita\s+boleh\s+(menyusun|mengurus(?:kan)?|menangani|meningkatkan|mengurangkan)\s+([^?.\n]+)', u, re.IGNORECASE)
    if m_how:
        verb_nom = {
            "menyusun": "Penyusunan",
            "mengurus": "Pengurusan",
            "menguruskan": "Pengurusan",
            "menangani": "Penanganan",
            "meningkatkan": "Peningkatan",
            "mengurangkan": "Pengurangan",
        }.get(m_how.group(1).lower(), "Perancangan")
        obj = re.sub(r'\s+tanpa\s+.*$', '', m_how.group(2).strip(), flags=re.IGNORECASE).strip()
        obj = re.sub(r'\b(?:kita|syarikat|kami)\b', '', obj, flags=re.IGNORECASE).strip()
        obj = trim_dangling_heading_tail(re.sub(r'\s+', ' ', obj).strip(" ,.?!"))
        if obj:
            return title_case_malay_heading(f"{verb_nom} {obj}")

    m_cause = re.search(r'\bapakah\s+(?:faktor|punca)\s+utama\s+yang\s+menyebabkan\s+([^?.\n]+)', u, re.IGNORECASE)
    if m_cause:
        core = m_cause.group(1).strip()
        core = re.sub(r'\s+(?:meningkat|menurun|bertambah|berkurang)\s+(?:lebih|kurang)\s+daripada\s+.*$', '', core, flags=re.IGNORECASE).strip()
        core = trim_dangling_heading_tail(re.sub(r'\s+', ' ', core).strip(" ,.?!"))
        if len(core.split()) >= 2:
            return title_case_malay_heading(f"Faktor Utama {core}")

    patterns = [
        re.compile(r'\badakah\s+sebarang\s+(isu\s+berstatus\s+tinggi\s+yang\s+masih\s+terbuka(?:\s+daripada\s+[^?.\n]+)?)', re.IGNORECASE),
        re.compile(r'\bbilakah\s+(?:kita|syarikat)\s+merancang\s+untuk\s+(menghantar\s+binaan\s+akhir(?:\s+ke\s+[^?.\n]+)?)', re.IGNORECASE),
        re.compile(r'\bapakah\s+(?:faktor\s+utama\s+di\s+sebalik|punca\s+utama\s+di\s+sebalik|penemuan\s+utama|jurang\s+utama|isu\s+utama)\s+([^?.\n]+)', re.IGNORECASE),
        re.compile(r'\bbagaimana(?:kah)?\s+pula\s+dengan\s+([^?.\n]+)', re.IGNORECASE),
        re.compile(r'\b(?:akhir\s+sekali|terakhir|agenda\s+terakhir|perkara\s+terakhir)[\s,]+(?:mengenai|tentang|berkenaan(?:\s+dengan)?|berhubung\s+dengan)\s+([^?,.\n]+)', re.IGNORECASE),
        re.compile(r'\blast\s+(?:agenda|topic|item)[\s,:]+([^?,.\n]+)', re.IGNORECASE),
        re.compile(r'^(?:dari\s+segi|berhubung\s+dengan|berkaitan\s+dengan|berkenaan(?:\s+dengan)?|menyentuh\s+tentang|beralih\s+kepada)\s+([^,.\n]{4,75}),', re.IGNORECASE),
    ]
    for pat in patterns:
        m = pat.search(u)
        if m:
            core = m.group(1).strip()
            core = re.sub(r'^menghantar\s+binaan\s+akhir\b', 'Penghantaran Binaan Akhir', core, flags=re.IGNORECASE)
            core = re.sub(r'\s+yang\s+(?:disebut|dikenal\s+pasti|perlu\s+kita\s+tangani).*$', '', core, flags=re.IGNORECASE).strip()
            core = trim_dangling_heading_tail(core)
            core = re.sub(r'\b(?:kita|syarikat|kami|tadi|nanti|hari\s+ini|semalam|pula)\b', '', core, flags=re.IGNORECASE).strip()
            core = re.sub(r'\s+atau\s+([A-Z]{2,})\b', r' (\1)', core)
            core = re.sub(r'\s+untuk\s+(suku\s+(?:pertama|kedua|ketiga|keempat))\b', r' \1', core, flags=re.IGNORECASE)
            core = trim_dangling_heading_tail(re.sub(r'\s+', ' ', core).strip(" ,.?!"))
            if len(core.split()) >= 2:
                return title_case_malay_heading(core)
    if re.search(r'\b(?:testflight|pakej\s+aab|kes\s+ujian\s+regresi|binaan\s+akhir)\b', u, re.IGNORECASE):
        return "Status Kesiapsiagaan Binaan dan Ujian Regresi"
    return ""


def sanitize_topic_heading_framing(tajuk: str, segment_text: str, transcript_lower: str) -> str:
    """
    Ensures subtopic headings reflect the exact framing in the transcript segment.
    """
    if not tajuk:
        return tajuk
    s = tajuk.strip()
    seg_low = (segment_text or transcript_lower or "").lower()

    quarter_map = [
        (r'\bsuku\s+empat\b', 'suku keempat', 'Suku Keempat'),
        (r'\bsuku\s+tiga\b', 'suku ketiga', 'Suku Ketiga'),
        (r'\bsuku\s+dua\b', 'suku kedua', 'Suku Kedua'),
        (r'\bsuku\s+satu\b', 'suku pertama', 'Suku Pertama'),
    ]
    for pat_q, check_q, repl_q in quarter_map:
        if re.search(pat_q, s, re.IGNORECASE) and check_q in (transcript_lower or seg_low):
            s = re.sub(pat_q, repl_q, s, flags=re.IGNORECASE)

    for d_word in _DIRECTIONAL_FRAMING_WORDS:
        if re.search(r'\b' + re.escape(d_word) + r'\b', s, re.IGNORECASE):
            if not re.search(r'\b' + re.escape(d_word) + r'\b', seg_low):
                best_n_word = ""
                best_pos = 10**9
                for n_word in _NEUTRAL_FRAMING_CANDIDATES:
                    m_nw = re.search(r'\b' + re.escape(n_word) + r'\b', seg_low)
                    if m_nw and m_nw.start() < best_pos:
                        best_pos = m_nw.start()
                        best_n_word = n_word[0].upper() + n_word[1:]
                if best_n_word:
                    s = re.sub(r'\b' + re.escape(d_word) + r'\b', best_n_word, s, count=1, flags=re.IGNORECASE).strip()
                else:
                    s = re.sub(r'^' + re.escape(d_word) + r'\s+', '', s, flags=re.IGNORECASE).strip()
    if s:
        s = s[0].upper() + s[1:]
    return s


def segment_transcript_into_topics(
    turns: List[Tuple[str, str]],
    allow_fallback_chunking: bool = False,
) -> List[Dict[str, Any]]:
    """
    Chronologically segments a meeting transcript into its natural discussion topics
    based on chairperson transitions, agenda questions, and explicit discourse shifts.
    """
    if len(turns) < 4:
        return []

    transition_q_pat = re.compile(
        r'\b(?:(?:mari(?:lah)?\s+)?kita\s+mulakan\s+dengan|'
        r'(?:sekarang\s+|seterusnya[\s,]+)?(?:mari(?:lah)?\s+)?kita\s+(?:bincang(?:kan)?|lihat|semak|fokus)\s+(?:tentang|mengenai|berkenaan|pada)|'
        r'bagaimana(?:kah)?\s+pula\s+dengan|'
        r'(?:akhir\s+sekali|terakhir|agenda\s+terakhir|perkara\s+terakhir)[\s,]+(?:mengenai|tentang|berkenaan(?:\s+dengan)?|berhubung\s+dengan|kita\s+(?:bincang(?:kan)?|lihat|semak))|'
        r'last\s+(?:agenda|topic|item)[\s,:]+|'
        r'apakah\s+(?:faktor\s+utama\s+(?:di\s+sebalik|yang\s+menyebabkan)|punca\s+utama\s+(?:di\s+sebalik|yang\s+menyebabkan)|penemuan\s+utama|jurang\s+utama|isu\s+utama)|'
        r'adakah\s+sebarang\s+isu\s+berstatus\s+tinggi\s+yang\s+masih\s+terbuka|'
        r'bilakah\s+(?:kita|syarikat)\s+merancang\s+untuk\s+menghantar\s+binaan\s+akhir|'
        r'bagaimanakah\s+(?:kedudukan|status|tahap|prestasi|kita\s+boleh\s+(?:menyusun|mengurus(?:kan)?|menangani))|beralih\s+kepada|'
        r'seterusnya[\s,]+(?:mari\s+kita|kita\s+bincangkan))\b',
        re.IGNORECASE,
    )
    pure_opener_pat = re.compile(
        r'\b(?:(?:mari(?:lah)?\s+)?kita\s+mulakan\s+dengan|'
        r'(?:sekarang\s+|seterusnya[\s,]+)?(?:mari(?:lah)?\s+)?kita\s+(?:bincang(?:kan)?|lihat|semak|fokus)\s+(?:tentang|mengenai|berkenaan|pada)|'
        r'(?:akhir\s+sekali|terakhir|agenda\s+terakhir|perkara\s+terakhir)[\s,]+(?:mengenai|tentang|berkenaan(?:\s+dengan)?|berhubung\s+dengan)|'
        r'last\s+(?:agenda|topic|item)[\s,:]+)\b',
        re.IGNORECASE,
    )
    discourse_shift_pat = re.compile(
        r'^(?:dari\s+segi|berhubung\s+dengan|berkaitan\s+dengan|berkenaan(?:\s+dengan)?|menyentuh\s+tentang|beralih\s+kepada)\s+([^,.\n]{4,75}),',
        re.IGNORECASE,
    )
    wrapup_pat = re.compile(
        r'\b(?:mari(?:lah)?\s+(?:kita|syarikat|ahli\s+mesyuarat)\s+(?:rumuskan|sahkan|semak)|'
        r'(?:rumuskan|sahkan|semak)\s+(?:tugasan|tindakan\s+susulan|pelan\s+tindakan|langkah\s+seterusnya)|'
        r'(?:untuk|bagi|sebagai)\s+tindakan\s+susulan|'
        r'tindakan\s+susulan\s+utama|pelan\s+tindakan\s+minggu\s+ini|langkah\s+seterusnya\s+minggu\s+ini|'
        r'terima\s+kasih\s+semua\s+atas\s+(?:kerjasama|komitmen|dedikasi|persediaan))\b',
        re.IGNORECASE,
    )
    greeting_pat = re.compile(
        r'^(?:selamat\s+(?:pagi|petang|tengah\s+hari|malam)|assalamualaikum|salam\s+sejahtera|hai\s+semua)\b',
        re.IGNORECASE,
    )
    lead_greet_pat = re.compile(
        r'^(?:(?:ok(?:ey|ay)?|baik(?:lah)?|alright|so|jadi|bismillah(?:irrahmanirrahim)?|assalamualaikum(?:\s+warahmatullahi\s+wabarakatuh|\s+dan\s+salam\s+sejahtera)?|salam\s+sejahtera|selamat\s+(?:pagi|petang|tengah\s+hari|malam)|good\s+(?:morning|afternoon|evening)|hai|hello)'
        r'(?:\s+(?:semua|guys|team|rakan-rakan|kawan-kawan|ahli\s+mesyuarat|tuan-tuan\s+dan\s+puan-puan|(?:(?:encik|puan|cik|tuan|dr\.?|ir\.?|ts\.?|hj\.?|hjh\.?|prof\.?(?:\s+madya(?:\s+dr\.?)?)?|datuk|dato\'?)\s+)?[A-Z][a-zA-Z]{1,25}))?[\s,.!]+)+',
        re.IGNORECASE,
    )
    pure_welcome_pat = re.compile(
        r'^(?:terima\s+kasih\s+(?:semua|kerana\s+(?:menyertai|hadir|meluangkan|mengaturkan))|apa\s+khabar|selamat\s+datang|mari(?:lah)?\s+kita\s+mulakan\s+(?:mesyuarat|sesi)|tujuan\s+(?:mesyuarat|sesi)\s+(?:hari\s+ini\s+)?adalah|sebagai\s+peringatan[\s,]+tujuan\s+(?:mesyuarat|sesi)|saya\s+[A-Z][a-zA-Z]+[\s,]+(?:arkitek|pengurus|ketua|jurutera|pegawai)|turut\s+serta\s+bersama\s+saya)\b',
        re.IGNORECASE,
    )
    rollcall_prep_pat = re.compile(
        r'^(?:(?:bagi\s+pihak\s+[^,.\n]+,\s*)?(?:saya|kami|pasukan\s+[a-zA-Z]+)(?:\s+(?:pula|juga))?\s+'
        r'(?:(?:sudah|telah)\s+)?(?:menyediakan|sediakan|menyusun|menyemak|membawa|bawa|menyiapkan|mengumpulkan|bersedia\s+dengan)\s+'
        r'(?:laporan|penyata|senarai|statistik|data|pecahan|analisis|katalog|rangka|kemas\s+kini|garis\s+masa|status\s+terkini|status\s+pemindahan|audit|polisi|klausa|beberapa\s+papan\s+cerita)\b|'
        r'(?:papan\s+pemuka|laporan|prototaip)\s+[^.\n]+?\b(?:sudah|telah)\s+(?:dikemas\s+kini|sedia|siap)\s+untuk\s+(?:semakan|dibentangkan)(?:\s+hari\s+ini)?|'
        r'saya\s+turut\s+serta\s+hari\s+ini\s+untuk\s+menyemak\b)',
        re.IGNORECASE,
    )
    concrete_tech_pat = re.compile(
        r'\b(?:\d+(?:[.,]\d+)?\s*(?:%|peratus|kes\s+ujian|ujian\s+regresi|ms|milisaat|mb|gb|tb)\b|testflight\b|aab\b|android\s+\d+\b|ios\b|tanpa\s+(?:ralat|pepijat)\s+kritikal\b|migrasi\s+pangkalan\s+data\b)',
        re.IGNORECASE,
    )

    segments: List[Dict[str, Any]] = []
    current_seg: Optional[Dict[str, Any]] = None

    for idx, (spk, utt) in enumerate(turns):
        low_u = utt.lower().strip()
        if idx >= 3 and wrapup_pat.search(low_u):
            break
        if idx == 0:
            continue
        if idx <= 4 and greeting_pat.search(low_u) and not transition_q_pat.search(low_u):
            rem = utt.strip()
            for _ in range(3):
                nxt = lead_greet_pat.sub('', rem).strip()
                if nxt == rem:
                    break
                rem = nxt
            has_concrete_tech = bool(concrete_tech_pat.search(low_u))
            if (
                len(rem.split()) < 5
                or pure_welcome_pat.match(rem)
                or (rollcall_prep_pat.match(rem) and not has_concrete_tech)
            ):
                continue
            utt = rem
            low_u = utt.lower().strip()

        is_transition_q = bool(transition_q_pat.search(utt))
        m_disc = discourse_shift_pat.search(utt)
        is_discourse_shift = False
        if m_disc and (current_seg is None or len(current_seg["turns"]) >= 2):
            shift_phrase = m_disc.group(1).lower().strip()
            shift_phrase_clean = re.sub(r'\b(?:pula|ini|itu|kita|syarikat)\b', '', shift_phrase).strip()
            shift_words = {
                w for w in re.findall(r'[a-zA-Z]{4,}', shift_phrase_clean)
                if w not in {"pengurusan", "aspek", "bahagian", "tahap", "proses", "sistem", "pula"}
            }
            existing_seg_text = " ".join(u_prev.lower() for _, u_prev in (current_seg["all_turns"] if current_seg else []))
            existing_heading_low = (current_seg["derived_heading"].lower() if current_seg else "")
            if not shift_words:
                is_discourse_shift = True
            else:
                hits = sum(1 for w in shift_words if w in existing_seg_text)
                in_current_heading = any(w in existing_heading_low for w in shift_words)
                exact_in_seg = (len(shift_phrase_clean.split()) >= 2 and shift_phrase_clean in existing_seg_text)
                if not in_current_heading and not exact_in_seg and (hits == 0 or hits / len(shift_words) < 0.6):
                    is_discourse_shift = True

        if is_transition_q or is_discourse_shift:
            derived_h = derive_neutral_topic_heading(utt)
            non_q_parts = [s_p for s_p in split_sentences(utt) if not s_p.strip().endswith("?")]
            is_pure_agenda_intro = is_transition_q and (
                low_u.endswith("?")
                or (
                    bool(pure_opener_pat.search(utt))
                    and not re.search(r'\b\d+(?:[.,]\d+)?\b', utt)
                    and len(non_q_parts) <= 1
                )
            )
            current_seg = {
                "index": len(segments) + 1,
                "start_turn": idx,
                "anchor_utt": utt,
                "derived_heading": derived_h or f"Perkara Perbincangan {len(segments) + 1}",
                "turns": [] if is_pure_agenda_intro else [(spk, utt)],
                "all_turns": [(spk, utt)],
            }
            segments.append(current_seg)
        else:
            if current_seg is None and not low_u.endswith("?"):
                derived_h = derive_neutral_topic_heading(utt) or "Perkara Utama Perbincangan"
                current_seg = {
                    "index": len(segments) + 1,
                    "start_turn": idx,
                    "anchor_utt": utt,
                    "derived_heading": derived_h,
                    "turns": [(spk, utt)],
                    "all_turns": [(spk, utt)],
                }
                segments.append(current_seg)
            elif current_seg is not None:
                current_seg["all_turns"].append((spk, utt))
                if not low_u.endswith("?"):
                    current_seg["turns"].append((spk, utt))

    valid_segments = [s for s in segments if s["turns"]]
    for i_s, s in enumerate(valid_segments, 1):
        s["index"] = i_s
        s["segment_text"] = " ".join(u for _, u in s["all_turns"])

    if len(valid_segments) >= 2:
        return valid_segments
    if allow_fallback_chunking and valid_segments:
        return valid_segments
    return []


def _stem_malay_token(tok: str) -> str:
    t = tok.lower()
    for pref in ("meng", "meny", "mem", "men", "me", "ber", "di", "ter", "pe", "ke"):
        if t.startswith(pref) and len(t) - len(pref) >= 4:
            t = t[len(pref):]
            break
    for suf in ("kan", "nya", "an", "i"):
        if t.endswith(suf) and len(t) - len(suf) >= 4:
            t = t[:-len(suf)]
            break
    return t


def _normalized_content_stems(text: str) -> set:
    return {
        _stem_malay_token(t)
        for t in re.findall(r'[a-z0-9]+(?:\.[0-9]+)?', (text or "").lower())
        if len(t) >= 2 and t not in _DEDUP_FUNCTION_WORDS
    }


def _is_concrete_deadline(dl: str) -> bool:
    low = (dl or "").strip().lower()
    return bool(low) and ("tidak dinyatakan" not in low) and ("tbd" not in low)


def deduplicate_same_owner_action_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Same-owner subset deduplication for Section 4 action items.
    Drops redundant subset rows when >= 70% of the shorter task's normalized content tokens
    are contained in a longer task for the same owner, keeping the fuller description & concrete deadline.
    """
    if not isinstance(rows, list):
        return []
    kept: List[Dict[str, Any]] = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        tindakan = str(item.get("tindakan") or "").strip()
        pihak = str(item.get("pihak_berkaitan") or "").strip()
        sasaran = str(item.get("sasaran_status") or "Tidak dinyatakan").strip()
        if not tindakan:
            continue
        owner_norm = re.sub(r'\([^\n]*?\)', '', pihak).strip().lower()
        stems = _normalized_content_stems(tindakan)
        concrete_dl = _is_concrete_deadline(sasaran)
        merged = False
        for prev in kept:
            if prev["owner_norm"] != owner_norm or not owner_norm:
                continue
            min_len = min(len(stems), len(prev["stems"]))
            if min_len == 0:
                continue
            overlap = len(stems & prev["stems"])
            if (overlap / min_len) >= 0.70:
                merged = True
                if len(stems) > len(prev["stems"]) or (
                    len(stems) == len(prev["stems"]) and len(tindakan) > len(prev["tindakan"])
                ):
                    prev["tindakan"] = tindakan
                    prev["stems"] = stems
                if concrete_dl and (not prev["concrete_dl"] or len(sasaran) > len(prev["sasaran_status"])):
                    prev["sasaran_status"] = sasaran
                    prev["concrete_dl"] = True
                break
        if not merged:
            kept.append({
                "owner_norm": owner_norm,
                "tindakan": tindakan,
                "pihak_berkaitan": pihak,
                "sasaran_status": sasaran,
                "stems": stems,
                "concrete_dl": concrete_dl,
            })
    return [
        {
            "bil": f"{i:02d}",
            "tindakan": r["tindakan"],
            "pihak_berkaitan": r["pihak_berkaitan"],
            "sasaran_status": r["sasaran_status"],
        }
        for i, r in enumerate(kept, 1)
    ]


def deduplicate_sec2_cross_subtopics(
    topics: List[Dict[str, Any]],
    threshold: float = 0.72,
) -> List[Dict[str, Any]]:
    """
    Cross-subtopic deduplication for Section 2 (`perkara_dibincangkan`).
    Keeps duplicate statements only under the subtopic whose heading has highest token relevance.
    """
    from minutes_core import is_near_duplicate_text

    if not isinstance(topics, list):
        return []
    parsed = []
    for item in topics:
        if not isinstance(item, dict):
            continue
        tajuk = str(item.get("tajuk") or "").strip()
        subs = [str(s).strip() for s in (item.get("subpoints") or []) if str(s).strip()]
        parsed.append((tajuk, _normalized_content_stems(tajuk), subs))

    kept_bullets = []
    drop_flags = [[False] * len(subs) for _, _, subs in parsed]
    for t_idx, (_, t_stems, subs) in enumerate(parsed):
        for s_idx, sub in enumerate(subs):
            s_stems = _normalized_content_stems(sub)
            rel = len(s_stems & t_stems)
            matched_prev = None
            for k_i, (_, _, prev_text, prev_stems, _) in enumerate(kept_bullets):
                min_l = min(len(s_stems), len(prev_stems))
                stem_dup = min_l >= 3 and (len(s_stems & prev_stems) / min_l) >= threshold
                if is_near_duplicate_text(sub, [prev_text], threshold) or stem_dup:
                    matched_prev = k_i
                    break
            if matched_prev is not None:
                prev_t, prev_s, _, _, prev_rel = kept_bullets[matched_prev]
                if rel > prev_rel:
                    drop_flags[prev_t][prev_s] = True
                    kept_bullets[matched_prev] = (t_idx, s_idx, sub, s_stems, rel)
                else:
                    drop_flags[t_idx][s_idx] = True
            else:
                kept_bullets.append((t_idx, s_idx, sub, s_stems, rel))

    out = []
    for t_idx, (tajuk, _, subs) in enumerate(parsed):
        filtered = [s for s_idx, s in enumerate(subs) if not drop_flags[t_idx][s_idx]]
        if filtered:
            out.append({"tajuk": tajuk, "subpoints": filtered})
    return out
# >>> rust-anything: topic-actions-rs is on. `rust-anything disable ./rust/topic-actions-rs` removes this block.
def _rust_anything_topic_actions_rs():
    import importlib, os, sys
    mode = os.environ.get("RUST_ANYTHING_MODE")
    if mode == "old" or os.environ.get("RUST_ANYTHING_UNIT_TOPIC_ACTIONS") == "original":
        return
    at = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "./rust/topic-actions-rs/python"))
    sys.path.insert(0, at)
    try:
        native = importlib.import_module("topic_actions_rs")
    except ImportError:
        if mode == "new":
            raise
        return
    finally:
        sys.path.remove(at)
    globals().update({name: getattr(native, name) for name in ["strip_ungrounded_status_tags", "strip_leading_pic_name", "action_task_richness_key", "validate_raw_action_items", "resolve_named_assignee_in_text", "detect_delegated_target", "derive_neutral_topic_heading", "sanitize_topic_heading_framing", "segment_transcript_into_topics", "deduplicate_same_owner_action_rows", "deduplicate_sec2_cross_subtopics"] if hasattr(native, name)})


_rust_anything_topic_actions_rs()
del _rust_anything_topic_actions_rs
# <<< rust-anything: topic-actions-rs
