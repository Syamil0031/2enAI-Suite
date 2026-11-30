"""
Pure deterministic hot-loop helpers extracted from normalize_sv_minutes_pipeline() in ai-service/main.py
as Wave 2 for rust-anything (PyO3 bridge).
"""

import re
from typing import List, Optional, Tuple

from minutes_core import (
    _DEDUP_FUNCTION_WORDS,
    clean_common_bm_typos,
    contains_leaked_placeholder,
    format_deadline_text,
    is_question_or_transition_sentence,
    mask_non_deadline_temporal_tokens,
    split_sentences,
)
from topic_actions import (
    _CASUAL_ACTION_VERB_PAT,
    detect_delegated_target,
    resolve_named_assignee_in_text,
)


TOPIC_STOPWORDS = {
    "dan", "atau", "untuk", "bagi", "dalam", "yang", "dengan", "pada", "dari", "daripada",
    "oleh", "serta", "ke", "di", "ini", "itu", "akan", "telah", "perlu", "pasaran", "sistem",
    "proses", "pelan", "program", "penyediaan", "pelaksanaan", "keperluan", "kebutuhan",
    "semakan", "mesyuarat", "pengurusan", "permintaan", "pemintaan", "indonesia", "thailand",
    "thai", "tempatan", "serantau", "meminta", "mengadakan", "memaparkan", "menyatakan", "juga",
}

COMMON_ACTION_STOPWORDS = {
    'akan', 'saya', 'kami', 'pula', 'juga', 'dan', 'yang', 'untuk',
    'pada', 'hari', 'ini', 'segera', 'menjelang', 'selewat-lewatnya',
    'oleh', 'iaitu', 'bagi', 'atau', 'dalam', 'di', 'ke', 'dengan',
    'pejabat', 'mesyuarat', 'perkara', 'semua', 'pihak', 'sesi', 'tuan',
    'puan', 'encik', 'cik', 'beliau', 'mereka', 'kita',
}

DL_PAT = re.compile(
    r'\b(?:'
    r'(?:(?:pada|menjelang|selewat-lewatnya|sebelum|by)\s+)?(?:hari\s+)?'
    r'(?:isnin|selasa|rabu|khamis|jumaat|jumat|sabtu|ahad|'
    r'esok(?:\s+(?:pagi|tengah\s+hari|petang|malam))?|lusa(?:\s+(?:pagi|tengah\s+hari|petang|malam))?|'
    r'minggu\s+pertama\s+bulan\s+(?:hadapan|depan)|'
    r'akhir\s+bulan(?:\s+(?:hadapan|depan|ini|ni))?|'
    r'hujung\s+(?:bulan|minggu)(?:\s+(?:ini|ni|depan|hadapan))?|'
    r'minggu\s+(?:depan|hadapan)|'
    r'bulan\s+(?:depan|hadapan)|'
    r'(?:\d+|satu|dua|tiga|empat|lima|enam)\s+(?:hari|minggu|bulan)\s+lagi)'
    r'(?:\s+(?:minggu\s+)?(?:depan|hadapan|berikutnya)|(?:\s+(?:pagi|tengah\s+hari|petang|malam))|\s+(?:ini|ni))?'
    r'|'
    r'(?:(?:pada|menjelang|selewat-lewatnya|sebelum|by)\s+)?\d{1,2}\s+(?:januari|februari|mac|april|mei|jun|julai|ogos|september|oktober|november|disember)(?:\s+\d{4})?'
    r'|'
    r'(?:(?:sejurus|selepas)\s+[^.,;\n]{3,40}?\s+(?:selesai|siap|tamat))'
    r'|'
    r'(?:(?:pada|menjelang|selewat-lewatnya|sebelum|dalam)\s+(?:minggu\s+ini|bulan\s+ini))'
    r'|'
    r'(?:(?:by|before|on)\s+)?(?:tomorrow(?:\s+(?:morning|afternoon|evening))?|next\s+(?:week|month)|end\s+of\s+(?:the\s+)?(?:week|month))'
    r'|'
    r'(?:(?:menjelang|sebelum|selewat-lewatnya|pada)\s+)?(?:jam|pukul)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam)(?:\s+(?:hari\s+)?ini)?'
    r'|'
    r'(?:(?:menjelang|sebelum|selewat-lewatnya|pada)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam)(?:\s+(?:hari\s+)?ini)?)'
    r'|'
    r'(?:(?:by|before|at)\s+)?\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)(?:\s+(?:today|hari\s+ini))?'
    r'|'
    r'(?:(?:menjelang|sebelum|selewat-lewatnya|pada)\s+)?(?:petang\s+ini|malam\s+ini|tengah\s+hari\s+ini)'
    r'|'
    r'(?:(?:menjelang|sebelum|selewat-lewatnya|pada)\s+hari\s+ini(?:\s+(?:pagi|tengah\s+hari|petang|malam))?)'
    r'|'
    r'(?:\bakan\s+(?:siap|selesai|diterbitkan|dihantar|dilengkapkan|dikongsikan|disiapkan|diserahkan)\s+(?:pada\s+)?hari\s+ini(?:\s+(?:pagi|tengah\s+hari|petang|malam))?)'
    r'|'
    r'(?:hari\s+ini(?=\s*[.,;!?]|$))'
    r')\b',
    re.IGNORECASE,
)


def is_placeholder_or_template(s: str) -> bool:
    """Detects LLM schema template echoes and placeholder phrases."""
    if not s:
        return True
    if contains_leaked_placeholder(s):
        return True
    clean = s.strip()
    low = clean.lower()
    placeholders = [
        "huraian fakta lengkap", "maklum balas, kekangan", "ketetapan atau keputusan konkrit",
        "huraian tugasan atau tindakan", "pihak, jawatan atau bahagian", "tarikh akhir atau status",
        "kenyataan penutup mesyuarat", "tujuan mesyuarat dan kenyataan", "fakta isu teknikal",
        "tajuk topik perbincangan", "keputusan konkrit yang dipersetujui", "tindakan susulan yang perlu",
        "ketetapan atau keputusan", "seni bina yang dipersetujui", "huraian tugas bermula",
        "tajuk agenda utama", "perincian fakta agenda", "hari sasaran", "hari saksiran",
        "sasaran atau status", "sasaran sebenar", "tidak disebutkan", "tidak dinyatakan", "tiada maklumat",
        "1-2 poin pembukaan", "poin pembukaan pengerusi", "tajuk mesyuarat dalam huruf besar",
        "fokus ringkas mesyuarat", "senarai nama penutur yang hadir",
    ]
    return any(p in low for p in placeholders)


def classify_transcript_turn(utt_text: str, explicit_speakers: List[str]) -> str:
    """Classifies a transcript turn into WRAPUP_TRANSITION, QUESTION, ACTION_*, OPENING_INTRO, or SUBSTANTIVE_DISCUSSION."""
    low_u = utt_text.lower().strip()
    if re.search(
        r'\b(?:mari(?:lah)?\s+(?:kita|syarikat|ahli\s+mesyuarat)\s+(?:mulakan|rumuskan|sahkan|semak|bincangkan)|'
        r'(?:untuk|bagi|sebagai)\s+tindakan\s+susulan|'
        r'tindakan\s+susulan\s+utama|langkah\s+seterusnya\s+minggu\s+ini|semak\s+tindakan\s+susulan|'
        r'terima\s+kasih\s+semua\s+atas|kita\s+jumpa\s+lagi|menamatkan\s+sesi|menangguhkan\s+mesyuarat|'
        r'ucapan\s+terima\s+kasih|sekian\s+terima\s+kasih|tutup\s+mesyuarat)\b',
        low_u,
    ):
        return "WRAPUP_TRANSITION"
    if low_u.endswith("?"):
        return "QUESTION"
    if re.search(
        r'^(?:difahami|baik(?:lah)?)(?:\s+(?:tuan|puan|encik|cik)(?:\s+[a-zA-Z]+)?)?[\s.,!]+(?:kedua-duanya|laporan\s+tersebut|semuanya)\s+akan\b',
        low_u,
    ):
        return "ACTION_PASSIVE_DL"
    if re.search(
        r'\b(?:saya(?:\s+(?:pula|juga|sendiri))?|aku|pihak\s+saya|kami(?:\s+(?:pula|juga))?|pasukan\s+(?:saya|kami))\s+akan\s+(?!di[a-z]{3,}\b|bercuti\b|mengambil\s+cuti\b)[a-zA-Z]{3,}|'
        r'\b(?:saya|aku)(?:\s+(?:pula|juga))?\s+(?:handle|check|fix|hantar|semak|siapkan|update|prepare|send)\s+[a-zA-Z]{2,}',
        low_u,
    ):
        return "ACTION_COMMITMENT"
    if resolve_named_assignee_in_text(utt_text, explicit_speakers) is not None and (
        re.search(r'\bakan\s+[a-zA-Z]{4,}', utt_text, re.IGNORECASE)
        or re.search(r'\b' + _CASUAL_ACTION_VERB_PAT + r'\b', utt_text, re.IGNORECASE)
    ):
        return "ACTION_DELEGATION"
    if re.search(
        r'\bakan\s+(?:dihantar|siap|diterbitkan|diselesaikan|dilengkapkan|disahkan)\s+(?:melalui\s+[^.\n]+?\s+|untuk\s+semakan\s+)?(?:selewat-lewatnya|pada|menjelang|sebelum)\b',
        low_u,
    ):
        return "ACTION_PASSIVE_DL"
    if re.search(
        r'^(?:selamat\s+(?:pagi|petang|tengah\s+hari|malam)|assalamualaikum|salam\s+sejahtera|hai\s+semua)\b',
        low_u,
    ):
        lead_greet_re = re.compile(
            r'^(?:(?:ok(?:ey|ay)?|baik(?:lah)?|alright|so|jadi|bismillah(?:irrahmanirrahim)?|assalamualaikum(?:\s+warahmatullahi\s+wabarakatuh|\s+dan\s+salam\s+sejahtera)?|salam\s+sejahtera|selamat\s+(?:pagi|petang|tengah\s+hari|malam)|good\s+(?:morning|afternoon|evening)|hai|hello)'
            r'(?:\s+(?:semua|guys|team|rakan-rakan|kawan-kawan|ahli\s+mesyuarat|tuan-tuan\s+dan\s+puan-puan|(?:(?:encik|puan|cik|tuan|dr\.?|ir\.?|ts\.?|hj\.?|hjh\.?|prof\.?(?:\s+madya(?:\s+dr\.?)?)?|datuk|dato\'?)\s+)?[A-Z][a-zA-Z]{1,25}(?!\.)))?[\s,.!]+)+',
            re.IGNORECASE,
        )
        pure_welcome_re = re.compile(
            r'^(?:terima\s+kasih\s+(?:semua|kerana\s+(?:menyertai|hadir|meluangkan|mengaturkan))|apa\s+khabar|selamat\s+datang|mari(?:lah)?\s+kita\s+mulakan\s+(?:mesyuarat|sesi)|tujuan\s+(?:mesyuarat|sesi)\s+(?:hari\s+ini\s+)?adalah|sebagai\s+peringatan[\s,]+tujuan\s+(?:mesyuarat|sesi)|saya\s+[A-Z][a-zA-Z]+[\s,]+(?:arkitek|pengurus|ketua|jurutera|pegawai)|turut\s+serta\s+bersama\s+saya)\b',
            re.IGNORECASE,
        )
        rollcall_prep_re = re.compile(
            r'^(?:(?:bagi\s+pihak\s+[^,.\n]+,\s*)?(?:saya|kami|pasukan\s+[a-zA-Z]+)(?:\s+(?:pula|juga))?\s+'
            r'(?:(?:sudah|telah)\s+)?(?:menyediakan|sediakan|menyusun|menyemak|membawa|bawa|menyiapkan|mengumpulkan|bersedia\s+dengan)\s+'
            r'(?:laporan|penyata|senarai|statistik|data|pecahan|analisis|katalog|rangka|kemas\s+kini|garis\s+masa|status\s+terkini|status\s+pemindahan|audit|polisi|klausa|beberapa\s+papan\s+cerita)\b|'
            r'(?:papan\s+pemuka|laporan|prototaip)\s+[^.\n]+?\b(?:sudah|telah)\s+(?:dikemas\s+kini|sedia|siap)\s+untuk\s+(?:semakan|dibentangkan)(?:\s+hari\s+ini)?|'
            r'saya\s+turut\s+serta\s+hari\s+ini\s+untuk\s+menyemak\b)',
            re.IGNORECASE,
        )
        has_concrete_tech_update = bool(re.search(
            r'\b(?:\d+(?:[.,]\d+)?\s*(?:%|peratus|kes\s+ujian|ujian\s+regresi|ms|milisaat|mb|gb|tb)\b|testflight\b|aab\b|android\s+\d+\b|ios\b|tanpa\s+(?:ralat|pepijat)\s+kritikal\b|migrasi\s+pangkalan\s+data\b)',
            low_u,
            re.IGNORECASE,
        ))
        rem = utt_text.strip()
        for _ in range(3):
            nxt = lead_greet_re.sub('', rem).strip()
            if nxt == rem:
                break
            rem = nxt
        rem_sents = split_sentences(rem)
        if (
            len(rem.split()) < 5
            or pure_welcome_re.match(rem)
            or (rollcall_prep_re.match(rem) and not has_concrete_tech_update)
        ):
            return "OPENING_INTRO"
    return "SUBSTANTIVE_DISCUSSION"


def is_heading_echo(topic_text: str, sub_text: str) -> bool:
    """Detects when a Section 2 subpoint merely echoes its topic heading without concrete facts."""
    t_c = clean_common_bm_typos(topic_text).lower()
    s_c = clean_common_bm_typos(sub_text).lower()
    t_w = set(re.findall(r'[a-zA-Z]{3,}', t_c))
    s_w = set(re.findall(r'[a-zA-Z]{3,}', s_c))
    if not t_w or not s_w:
        return False
    has_facts = bool(re.search(r'\b\d+(?:[.,]\d+)?%?\b|\b[A-Z]{2,}\b', sub_text))
    overlap = len(t_w & s_w)
    min_len = min(len(t_w), len(s_w))
    if overlap / len(t_w) >= 0.75:
        if not has_facts or len(s_w - t_w) <= 3:
            return True
    if not has_facts and min_len > 0 and (overlap / min_len >= 0.5 or len(s_w) <= 7):
        t_kw = t_w - TOPIC_STOPWORDS
        s_kw = s_w - TOPIC_STOPWORDS
        if len(s_kw - t_kw) <= 1:
            return True
    return False


def is_pending_contradiction(decision_str: str, transcript_lower: str) -> bool:
    """Returns True if a decision claims approval for an item marked pending-approval in the transcript."""
    dec_low = decision_str.lower()
    if not any(k in dec_low for k in ["kelulusan", "diluluskan", "meluluskan", "keputusan untuk"]):
        return False
    if any(k in dec_low for k in ["menunggu kelulusan", "tertakluk kepada kelulusan", "belum diluluskan", "sementara menunggu"]):
        return False

    stop_words = {
        "kelulusan", "keputusan", "untuk", "pelaksanaan", "persetujuan", "mesyuarat",
        "telah", "akan", "bagi", "dan", "atau", "pada", "yang", "adalah", "ini", "itu", "sistem",
    }
    content_terms = [w for w in re.findall(r'[a-z]{4,}', dec_low) if w not in stop_words]
    if not content_terms:
        return False

    pending_markers = [
        "menunggu kelulusan", "tertakluk kepada kelulusan", "belum diluluskan",
        "sementara menunggu", "cadangan bajet", "permohonan bajet",
    ]
    for term in content_terms:
        for p_marker in pending_markers:
            pat1 = re.compile(re.escape(p_marker) + r'[\s\S]{0,100}' + re.escape(term))
            pat2 = re.compile(re.escape(term) + r'[\s\S]{0,100}' + re.escape(p_marker))
            if pat1.search(transcript_lower) or pat2.search(transcript_lower):
                return True
    return False


def polish_sec3_tone_and_tense(dec_str: str, turns: List[Tuple[str, str]]) -> str:
    """
    Softens harsh directive wording ('Diperintahkan untuk...' -> 'Diputuskan untuk...')
    and prevents future targets/questions from being misstated as past-tense completions.
    """
    if not dec_str:
        return dec_str
    out = dec_str.strip()
    out = re.sub(r'\b(?:telah\s+)?diperintahkan\s+untuk\b', 'diputuskan untuk', out, flags=re.IGNORECASE)
    out = re.sub(r'\b(?:telah\s+)?diperintahkan\s+(?:supaya|agar)\b', 'ditetapkan supaya', out, flags=re.IGNORECASE)
    out = re.sub(r'^(?:pengerusi|pihak\s+pengurusan|mesyuarat)\s+memerintahkan\s+(?:untuk)\b', 'Diputuskan untuk', out, flags=re.IGNORECASE)
    out = re.sub(r'^(?:pengerusi|pihak\s+pengurusan|mesyuarat)\s+memerintahkan\s+(?:supaya|agar)\b', 'Ditetapkan supaya', out, flags=re.IGNORECASE)

    low_o = out.lower()
    has_future_framing = bool(re.search(r'\b(?:disasarkan|sasaran|menyasarkan|akan|dirancang|dijadualkan|ditetapkan\s+untuk)\b', low_o))
    m_comp = re.search(r'\b(?:telah\s+|sudah\s+)?(selesai|siap|diselesaikan)\s+(pada|menjelang|sebelum)\b', out, re.IGNORECASE)
    if m_comp and not has_future_framing:
        dec_toks = {
            t for t in re.findall(r'[a-z0-9]{4,}', low_o)
            if t not in _DEDUP_FUNCTION_WORDS and t not in {"selesai", "siap", "diselesaikan"}
        }
        target_framed_in_transcript = False
        completed_in_transcript = False
        for _, u_t in turns:
            u_low = u_t.lower()
            u_toks = set(re.findall(r'[a-z0-9]{4,}', u_low))
            if dec_toks and len(dec_toks & u_toks) >= 1:
                if re.search(r'\b(?:sasarkan|menyasarkan|disasarkan|sasaran|bilakah)\b', u_low):
                    target_framed_in_transcript = True
                if re.search(r'\b(?:telah|sudah)\s+(?:selesai|siap|diselesaikan)\b', u_low):
                    completed_in_transcript = True
        if target_framed_in_transcript and not completed_in_transcript:
            out = re.sub(
                r'\b(?:telah\s+|sudah\s+)?(selesai|siap)\s+(pada|menjelang|sebelum)\b',
                r'disasarkan \1 \2',
                out,
                count=1,
                flags=re.IGNORECASE,
            )
            out = re.sub(
                r'\b(?:telah\s+|sudah\s+)?diselesaikan\s+(pada|menjelang|sebelum)\b',
                r'disasarkan untuk diselesaikan \1',
                out,
                count=1,
                flags=re.IGNORECASE,
            )
    if out:
        out = out[0].upper() + out[1:]
    return out


def find_true_speaker_for_task(
    task_text: str,
    fallback_spk: str,
    raw_task_uncleaned: str,
    turns: List[Tuple[str, str]],
    explicit_speakers: List[str],
) -> str:
    """Resolves the true accountable PIC for a Section 4 task from explicit delegation or lexical turn overlap."""
    named_direct = resolve_named_assignee_in_text(raw_task_uncleaned or task_text, explicit_speakers)
    if named_direct:
        return named_direct

    task_terms = {
        t for t in re.findall(r'[a-zA-Z_][a-zA-Z0-9_/.-]{3,}', task_text.lower())
        if t not in COMMON_ACTION_STOPWORDS
    }
    if not task_terms:
        return fallback_spk

    best_spk = fallback_spk
    best_overlap = 0
    best_turn_delegated_to: Optional[str] = None

    fallback_clean = re.sub(r'\(.*?\)', '', fallback_spk).strip().lower()
    fallback_tokens = {p for p in fallback_clean.split() if len(p) > 2 and p not in ['encik', 'puan', 'cik', 'tuan']}
    fallback_overlap = 0
    for spk, utt in turns:
        spk_clean = re.sub(r'\(.*?\)', '', spk).strip().lower()
        if any(tok in spk_clean for tok in fallback_tokens):
            delegated_to = detect_delegated_target(utt, spk, explicit_speakers)
            if delegated_to is not None:
                continue
            utt_terms = set(re.findall(r'[a-zA-Z_][a-zA-Z0-9_/.-]{3,}', utt.lower())) - COMMON_ACTION_STOPWORDS
            fallback_overlap = max(fallback_overlap, len(task_terms & utt_terms))

    for spk, utt in turns:
        utt_terms = set(re.findall(r'[a-zA-Z_][a-zA-Z0-9_/.-]{3,}', utt.lower())) - COMMON_ACTION_STOPWORDS
        overlap = len(task_terms & utt_terms)
        if overlap > best_overlap:
            delegated_to = detect_delegated_target(utt, spk, explicit_speakers)
            target_spk = delegated_to or spk
            best_overlap = overlap
            best_spk = target_spk
            best_turn_delegated_to = delegated_to

    threshold = 2 if len(task_terms) >= 2 else 1
    if best_overlap >= threshold and best_turn_delegated_to is not None:
        return best_turn_delegated_to
    if best_overlap >= threshold and best_overlap > fallback_overlap:
        return best_spk
    return fallback_spk


def grounded_deadline_for_task(
    task_text: str,
    assignee: str,
    turns: List[Tuple[str, str]],
    explicit_speakers: List[str],
    closing_recap_start_idx: int,
) -> Tuple[str, bool]:
    """
    Scopes deadline extraction strictly to the matched task/turn cluster (source turn + immediate
    confirmation/delegation pair) so deadlines never bleed across unrelated tasks.
    """
    generic_action_terms = {
        "menghantar", "menyediakan", "menyemak", "menyiapkan", "memastikan", "melengkapkan",
        "mengemas", "membuat", "menjalankan", "melaksanakan", "mengedarkan", "memulakan",
        "laporan", "dokumen", "sistem", "pasukan", "projek", "semakan", "tugasan",
        "tindakan", "perkara", "maklumat", "update", "status", "check", "send", "prepare", "review",
    }
    clean_assignee = re.sub(r'\(.*?\)', '', assignee).strip().lower()
    assignee_tokens = {
        p for p in clean_assignee.split()
        if len(p) > 2 and p not in ['encik', 'puan', 'cik', 'tuan']
    }
    task_terms = {
        t for t in re.findall(r'[a-zA-Z_][a-zA-Z0-9_/.-]{3,}', task_text.lower())
        if t not in COMMON_ACTION_STOPWORDS
    }
    if not task_terms or not turns:
        return ('', False)
    specific_task_terms = task_terms - generic_action_terms

    best_idx = None
    best_ov = 0
    best_spec_ov = 0
    best_rank = (-1, -1, -1, -1)
    for idx_t, (spk, utt) in enumerate(turns):
        spk_clean = re.sub(r'\(.*?\)', '', spk).strip().lower()
        delegated_to = detect_delegated_target(utt, spk, explicit_speakers)
        is_assignee_own_turn = any(tok in spk_clean for tok in assignee_tokens) and (delegated_to is None)
        is_delegated_to_assignee = (
            (delegated_to is not None and any(tok in delegated_to.lower() for tok in assignee_tokens))
            or any(tok in utt.lower() for tok in assignee_tokens)
        )
        if not (is_assignee_own_turn or is_delegated_to_assignee):
            continue
        utt_terms = set(re.findall(r'[a-zA-Z_][a-zA-Z0-9_/.-]{3,}', utt.lower())) - COMMON_ACTION_STOPWORDS
        ov = len(task_terms & utt_terms)
        spec_ov = len(specific_task_terms & utt_terms) if specific_task_terms else ov
        is_recap_or_action = 1 if (
            idx_t >= closing_recap_start_idx
            or classify_transcript_turn(utt, explicit_speakers) in ("ACTION_COMMITMENT", "ACTION_DELEGATION", "ACTION_PASSIVE_DL")
        ) else 0
        rank = (spec_ov, ov, is_recap_or_action, idx_t)
        if ov > 0 and rank > best_rank:
            best_rank = rank
            best_ov = ov
            best_spec_ov = spec_ov
            best_idx = idx_t

    threshold = 2 if len(task_terms) >= 2 else 1
    if best_idx is None or best_ov < threshold:
        return ('', False)
    if specific_task_terms and best_spec_ov < 1:
        return ('', False)
    if len(task_terms) >= 4 and specific_task_terms and best_spec_ov < 2 and (best_ov / len(task_terms)) < 0.35:
        return ('', False)

    cluster_utts = [turns[best_idx][1]]
    b_spk, b_utt = turns[best_idx]
    b_del = detect_delegated_target(b_utt, b_spk, explicit_speakers)
    if b_del is not None and (best_idx + 1) < len(turns):
        n_spk, n_utt = turns[best_idx + 1]
        if any(tok in n_spk.lower() for tok in assignee_tokens):
            cluster_utts = [n_utt, b_utt]
    elif best_idx > 0:
        p_spk, p_utt = turns[best_idx - 1]
        p_del = detect_delegated_target(p_utt, p_spk, explicit_speakers)
        if p_del is not None and any(tok in p_del.lower() for tok in assignee_tokens):
            cluster_utts.append(p_utt)

    best_dl = ""
    for c_utt in cluster_utts:
        c_sents = [s_c for s_c in split_sentences(c_utt) if not is_question_or_transition_sentence(s_c)]
        if not c_sents:
            c_sents = [c_utt]
        sent_scores = []
        for s_c in c_sents:
            s_terms = set(re.findall(r'[a-zA-Z_][a-zA-Z0-9_/.-]{3,}', s_c.lower())) - COMMON_ACTION_STOPWORDS
            s_ov = len(s_terms & task_terms)
            s_spec = len(s_terms & specific_task_terms) if specific_task_terms else s_ov
            sent_scores.append((s_spec, s_ov, s_c))
        max_pair = max((sc[0], sc[1]) for sc in sent_scores) if sent_scores else (0, 0)
        if max_pair[1] > 0:
            target_sents = [sc[2] for sc in sent_scores if (sc[0], sc[1]) == max_pair]
        elif c_utt != b_utt and len(c_sents) == 1:
            target_sents = c_sents
        else:
            target_sents = []
        for s_c in target_sents:
            dm = DL_PAT.search(mask_non_deadline_temporal_tokens(s_c))
            if dm:
                cand_d = format_deadline_text(dm.group(0))
                if len(cand_d) > len(best_dl):
                    best_dl = cand_d
    return (best_dl, True)
# >>> rust-anything: pipeline-helpers-rs is on. `rust-anything disable ./rust/pipeline-helpers-rs` removes this block.
def _rust_anything_pipeline_helpers_rs():
    import importlib, os, sys
    mode = os.environ.get("RUST_ANYTHING_MODE")
    if mode == "old" or os.environ.get("RUST_ANYTHING_UNIT_PIPELINE_HELPERS") == "original":
        return
    at = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "./rust/pipeline-helpers-rs/python"))
    sys.path.insert(0, at)
    try:
        native = importlib.import_module("pipeline_helpers_rs")
    except ImportError:
        if mode == "new":
            raise
        return
    finally:
        sys.path.remove(at)
    globals().update({name: getattr(native, name) for name in ["is_placeholder_or_template", "classify_transcript_turn", "is_heading_echo", "is_pending_contradiction", "polish_sec3_tone_and_tense", "find_true_speaker_for_task", "grounded_deadline_for_task"]})


_rust_anything_pipeline_helpers_rs()
del _rust_anything_pipeline_helpers_rs
# <<< rust-anything: pipeline-helpers-rs
