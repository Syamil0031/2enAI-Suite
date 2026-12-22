"""
Pure deterministic core text/transcript processing helpers extracted from ai-service/main.py
as Wave 0 for incremental Rust migration via rust-anything (PyO3 bridge).

Every function here is 100% topic-agnostic, stateless, and free of FastAPI/Whisper/Ollama dependencies.
"""

import re
from typing import Dict, List, Optional, Tuple


def extract_explicit_speakers(transcript: str) -> List[str]:
    """Detects explicit 'Speaker Name: utterance' or '<v Speaker Name>' labels from structured transcripts."""
    ignored_prefixes = {
        "webvtt", "note", "title", "date", "time", "agenda", "topic",
        "http", "https", "tarikh", "masa", "tempat", "fokus", "tajuk",
        "tindakan", "keputusan", "penutup", "transcript", "audio", "summary",
    }
    speakers: List[str] = []
    seen_lower = set()
    pattern_colon = re.compile(r'^\s*([A-Z][A-Za-z0-9.\'\-\(\)&/]*(?:\s+[A-Za-z0-9.\'\-\(\)&/]+){0,15})\s*:\s+\S')
    pattern_vtt = re.compile(r'<\s*v(?:\.[\w\-]+)?\s+([A-Z][A-Za-z0-9.\'\-\(\)&/]*(?:\s+[A-Za-z0-9.\'\-\(\)&/]+){0,15})\s*>')

    for line in transcript.splitlines():
        m = pattern_colon.match(line) or pattern_vtt.search(line)
        if not m:
            continue
        candidate = re.sub(r'\s+', ' ', m.group(1)).strip()
        low = candidate.lower()
        if low in ignored_prefixes or len(candidate) < 2 or len(candidate) > 120:
            continue
        # Reject lines that look like timestamps or numbered items
        if re.match(r'^\d', candidate):
            continue
        if low not in seen_lower:
            seen_lower.add(low)
            speakers.append(candidate)

    return speakers


def parse_transcript_turns(transcript: str) -> List[Tuple[str, str]]:
    """Extracts speaker turns as (speaker_name, utterance) tuples from WebVTT or colon transcripts."""
    turns: List[Tuple[str, str]] = []
    turn_pat = re.compile(r'<\s*v\s+([^>]+)\s*>([\s\S]*?)(?=(?:<\s*v|\Z))')
    for m in turn_pat.finditer(transcript):
        spk = m.group(1).strip()
        utt = re.sub(r'\s+', ' ', m.group(2)).strip()
        utt = re.sub(r'\d{2}:\d{2}:\d{2}\.\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}\.\d{3}', '', utt).strip()
        turns.append((spk, utt))

    if not turns:
        colon_pat = re.compile(r'^\s*([A-Z][A-Za-z0-9.\'\-\(\)&/]*(?:\s+[A-Za-z0-9.\'\-\(\)&/]+){0,15})\s*:\s*(.*)$', re.MULTILINE)
        for m in colon_pat.finditer(transcript):
            spk = m.group(1).strip()
            utt = m.group(2).strip()
            turns.append((spk, utt))
    return turns


_NON_DL_DAY_MASK = re.compile(
    r'\b(?:syif(?:\s+rintis)?|projek\s+rintis|rintis|sokongan(?:\s+sembang\s+langsung)?|cuti\s+gantian|giliran(?:\s+syif(?:\s+rintis)?)?|bertugas(?:\s+pada)?)\s+(?:pada\s+)?(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)(?:\s+atau\s+(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|sabtu|ahad))?\b',
    re.IGNORECASE,
)

_STATUS_PAST_TEMPORAL_MASK = re.compile(
    r'\b(?:'
    r'setakat\s+(?:hari|pagi|petang|malam)\s+ini'
    r'|setakat\s+ini'
    r'|selamat\s+(?:pagi|petang|tengah\s+hari|malam)'
    r'|hari\s+ini\s+(?:kita|saya|kami)'
    r'|mesyuarat\s+hari\s+ini'
    r'|sesi\s+hari\s+ini'
    r'|tujuan\s+mesyuarat\s+(?:hari\s+ini\s+)?adalah'
    r'|(?:tugasan|pelan\s+tindakan|langkah\s+seterusnya|tindakan\s+susulan)\s+minggu\s+ini'
    r'|sasaran\s+utama\s+(?:kita\s+)?bulan\s+ini'
    r'|pagi\s+tadi'
    r'|petang\s+tadi'
    r'|malam\s+tadi'
    r'|\btadi\b'
    r'|minggu\s+(?:lepas|lalu)'
    r'|bulan\s+(?:lepas|lalu)'
    r'|tahun\s+(?:lepas|lalu)'
    r'|sebelum\s+ini'
    r')\b',
    re.IGNORECASE,
)


def mask_non_deadline_temporal_tokens(text: str) -> str:
    """Masks out shifts, past status, and non-deadline temporal phrases so they are never parsed as future deadlines."""
    if not text:
        return ""
    text = _NON_DL_DAY_MASK.sub(' ', text)
    text = _STATUS_PAST_TEMPORAL_MASK.sub(' ', text)
    return text


def _case_preserve_repl(replacement: str):
    """Returns a regex replacement function that preserves leading uppercase or all-caps."""
    def _repl(m: re.Match) -> str:
        word = m.group(0)
        if word.isupper() and len(word) > 1:
            return replacement.upper()
        if word and word[0].isupper():
            return replacement[0].upper() + replacement[1:]
        return replacement
    return _repl


_COMMON_BM_TYPOS = (
    (re.compile(r'\bmenyehatkan\s+pasti\b', re.IGNORECASE), _case_preserve_repl('menyahkenal pasti')),
    (re.compile(r'\bmelengkapui\b', re.IGNORECASE), _case_preserve_repl('melengkapkan')),
    (re.compile(r'\bhari\s+sabat\b', re.IGNORECASE), 'hari Sabtu'),
    (re.compile(r'\bgiliran\s+syaf\b', re.IGNORECASE), _case_preserve_repl('giliran syif')),
    (re.compile(r'\bsumber\s+daya\b', re.IGNORECASE), _case_preserve_repl('sumber')),
    (re.compile(r'\bpenuuan\b', re.IGNORECASE), _case_preserve_repl('penuaan')),
    (re.compile(r'\bperbandian\b', re.IGNORECASE), _case_preserve_repl('perbandingan')),
    (re.compile(r'\bdaripadan\b', re.IGNORECASE), _case_preserve_repl('daripada')),
    (re.compile(r'\btemplat\s+pelaporan\s+insiden\s+kepada\s+72\s+jam\b', re.IGNORECASE), _case_preserve_repl('templat pelaporan insiden 72 jam')),
    (re.compile(r'\bsasiran\b', re.IGNORECASE), _case_preserve_repl('sasaran')),
    (re.compile(r'\brintes\b', re.IGNORECASE), _case_preserve_repl('rintis')),
    (re.compile(r'\bkesilanan\b', re.IGNORECASE), _case_preserve_repl('kesilapan')),
    (re.compile(r'\bpengebilangan\b', re.IGNORECASE), _case_preserve_repl('pengebilan')),
    (re.compile(r'\bpembina\s+membuat\b', re.IGNORECASE), _case_preserve_repl('membina')),
    (re.compile(r'\bmenentukannya\b', re.IGNORECASE), _case_preserve_repl('menentukan')),
    (re.compile(r'\bsibiran\b', re.IGNORECASE), _case_preserve_repl('siber')),
    (re.compile(r'\bsibar\b', re.IGNORECASE), _case_preserve_repl('siber')),
    (re.compile(r'\bmulau\b', re.IGNORECASE), _case_preserve_repl('mulai')),
    (re.compile(r'\bkebutuhan\b', re.IGNORECASE), _case_preserve_repl('keperluan')),
    (re.compile(r'\bpemintaan\b', re.IGNORECASE), _case_preserve_repl('permintaan')),
    (re.compile(r'\bpembungkasan\b', re.IGNORECASE), _case_preserve_repl('pembungkusan')),
    (re.compile(r'\bmenguatkuasak\b', re.IGNORECASE), _case_preserve_repl('menguatkuasakan')),
    (re.compile(r'\bmengmuktamadkan\b', re.IGNORECASE), _case_preserve_repl('memuktamadkan')),
    (re.compile(r'\bmemulai\b', re.IGNORECASE), _case_preserve_repl('memulakan')),
    (re.compile(r'\buntuk\s+menyebabkan\b', re.IGNORECASE), _case_preserve_repl('supaya')),
    (re.compile(r'^(pengemas\s+kini)\b', re.IGNORECASE), _case_preserve_repl('pengemaskinian')),
    (re.compile(r'\bdilaksana\b', re.IGNORECASE), _case_preserve_repl('dilaksanakan')),
    (re.compile(r'\bdikirimkan\b', re.IGNORECASE), _case_preserve_repl('dihantarkan')),
    (re.compile(r'\bdikirim\b', re.IGNORECASE), _case_preserve_repl('dihantar')),
    (re.compile(r'\bminat\s+mesyuarat\b', re.IGNORECASE), _case_preserve_repl('minit mesyuarat')),
    (re.compile(r'\bresmi\b', re.IGNORECASE), _case_preserve_repl('rasmi')),
    (re.compile(r'\bkebijakan\b', re.IGNORECASE), _case_preserve_repl('dasar')),
    (re.compile(r'\btata\s+letak\b', re.IGNORECASE), _case_preserve_repl('susun atur')),
    (re.compile(r'\bdisederhanakan\b', re.IGNORECASE), _case_preserve_repl('dipermudah')),
    (re.compile(r'\bmenyederhanakan\b', re.IGNORECASE), _case_preserve_repl('mempermudah')),
    (re.compile(r'\bdiperkirakan\b', re.IGNORECASE), _case_preserve_repl('dijangkakan')),
    (re.compile(r'\bkesetujuan\b', re.IGNORECASE), lambda m: 'Persetujuan' if m.group(0)[0].isupper() else 'persetujuan'),
    (re.compile(r'\bmengperbetulkan\b', re.IGNORECASE), _case_preserve_repl('memperbetulkan')),
    (re.compile(r'\bsedikan\b', re.IGNORECASE), _case_preserve_repl('sediakan')),
    (re.compile(r'\bdimahami\b', re.IGNORECASE), _case_preserve_repl('difahami')),
    (re.compile(r'\bdipuktamadkan\b', re.IGNORECASE), _case_preserve_repl('dimuktamadkan')),
    (re.compile(r'\bpukul(?=\s+\d{1,2}(?:[.:]\d{2})?\b)', re.IGNORECASE), _case_preserve_repl('jam')),
    (
        re.compile(
            r'\bmengongsikan\s+((?:menyediakan|menyiapkan|menghantar|menyerahkan|melengkapkan|mengemas\s+kini|memuktamadkan|melaksanakan|menjalankan|menerbitkan|mengedarkan)\b)',
            re.IGNORECASE,
        ),
        lambda m: _case_preserve_repl(m.group(1))(m),
    ),
    (re.compile(r'\b([A-Z]{2,6})\s*\([A-Za-z\s]{3,35}\)'), r'\1'),
)


_LATEX_INLINE_CORE_RE = re.compile(r'\\?\${1,2}\s*(?!\d+(?:[.,]\d+)?(?:\s|$))([^$\n]{1,60}?)\s*\\?\${1,2}')
_LATEX_PAREN_CORE_RE = re.compile(r'\\\(\s*([^()\n]{1,40}?)\s*\\\)')


def clean_common_bm_typos(text: str) -> str:
    """Normalizes common 3B model Bahasa Melayu typos, garbled phrases, and inline LaTeX wrappers."""
    if "$" in text or r"\(" in text:
        text = _LATEX_INLINE_CORE_RE.sub(lambda m: m.group(1).strip().replace(r"\%", "%"), text)
        text = _LATEX_PAREN_CORE_RE.sub(lambda m: m.group(1).strip().replace(r"\%", "%"), text)
    for pat, repl in _COMMON_BM_TYPOS:
        text = pat.sub(repl, text)
    return text


def format_deadline_text(dl: str) -> str:
    """Standardizes deadline phrases to formal Malaysian SV corporate style."""
    if not dl:
        return ""
    s = dl.strip()
    s = re.sub(r'\bjumat\b', 'Jumaat', s, flags=re.IGNORECASE)
    s = re.sub(r'\bjuga\b', '', s, flags=re.IGNORECASE).strip()
    s = re.sub(r'\b(?:hari\s+)?saksiran\b', '', s, flags=re.IGNORECASE).strip()
    low = s.lower()

    if 'minggu pertama bulan hadapan' in low or 'minggu pertama bulan depan' in low:
        return 'Minggu pertama bulan hadapan'
    if 'akhir bulan hadapan' in low or 'akhir bulan depan' in low:
        return 'Akhir bulan hadapan'
    if 'akhir bulan ini' in low:
        return 'Akhir bulan ini'
    if 'hujung bulan hadapan' in low:
        return 'Hujung bulan hadapan'
    if 'hujung bulan depan' in low:
        return 'Hujung bulan depan'
    if 'hujung bulan ini' in low:
        return 'Hujung bulan ini'
    if 'hujung minggu hadapan' in low:
        return 'Hujung minggu hadapan'
    if 'hujung minggu depan' in low:
        return 'Hujung minggu depan'
    if 'hujung minggu ini' in low or 'hujung minggu ni' in low:
        return 'Hujung minggu ini'
    if 'akhir bulan' in low:
        return 'Akhir bulan'
    if 'hujung bulan' in low:
        return 'Hujung bulan'
    if 'hujung minggu' in low:
        return 'Hujung minggu'

    m_cal = re.search(
        r'\b(\d{1,2})\s+(januari|februari|mac|april|mei|jun|julai|ogos|september|oktober|november|disember)(?:\s+(\d{4}))?\b',
        s,
        re.IGNORECASE,
    )
    if m_cal:
        day_num = m_cal.group(1)
        mon_cap = m_cal.group(2)[0].upper() + m_cal.group(2)[1:].lower()
        yr_part = f" {m_cal.group(3)}" if m_cal.group(3) else ""
        return f"{day_num} {mon_cap}{yr_part}"
    m_rel_lag = re.search(
        r'\b((?:\d+|satu|dua|tiga|empat|lima|enam)\s+(?:hari|minggu|bulan)\s+lagi)\b',
        low,
    )
    if m_rel_lag:
        rel_s = m_rel_lag.group(1).strip()
        return rel_s[0].upper() + rel_s[1:]
    m_sejurus = re.search(
        r'\b((?:sejurus|selepas)\s+[^.,;\n]{3,40}?\s+(?:selesai|siap|tamat))\b',
        s,
        re.IGNORECASE,
    )
    if m_sejurus:
        sej_s = re.sub(r'\s+', ' ', m_sejurus.group(1)).strip()
        return sej_s[0].upper() + sej_s[1:]

    if re.search(r'\b(?:isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)\b', s, re.IGNORECASE):
        if re.match(r'^sebelum\s+', s, re.IGNORECASE):
            s = re.sub(r'^sebelum\s+(?:hari\s+)?', 'Sebelum ', s, flags=re.IGNORECASE)
        else:
            s = re.sub(r'^(?:selewat-lewatnya|menjelang|pada|sebelum|by)\s+(?:hari\s+)?', 'Hari ', s, flags=re.IGNORECASE)
            s = re.sub(r'^hari\s+', 'Hari ', s, flags=re.IGNORECASE)
            if not s.lower().startswith('hari '):
                s = 'Hari ' + s
        for d_name in ["Isnin", "Selasa", "Rabu", "Khamis", "Jumaat", "Sabtu", "Ahad"]:
            s = re.sub(r'\b' + d_name + r'\b', d_name, s, flags=re.IGNORECASE)
    elif 'minggu hadapan' in low:
        s = 'Minggu hadapan'
    elif 'minggu depan' in low:
        s = 'Minggu depan'
    elif 'bulan hadapan' in low:
        s = 'Bulan hadapan'
    elif 'bulan depan' in low:
        s = 'Bulan depan'
    elif re.search(r'\blusa\b', low):
        s = 'Lusa pagi' if 'pagi' in low else ('Lusa tengah hari' if 'tengah hari' in low else ('Lusa petang' if 'petang' in low else 'Lusa'))
    elif re.search(r'\besok\b', low):
        s = 'Esok pagi' if 'pagi' in low else ('Esok tengah hari' if 'tengah hari' in low else ('Esok petang' if 'petang' in low else 'Esok'))
    elif re.search(r'\b(?:jam|pukul)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam)\b', low):
        m_my_clk = re.search(
            r'\b((?:jam|pukul)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam))(?:\s+(hari\s+ini|ini))?\b',
            s,
            re.IGNORECASE,
        )
        if m_my_clk:
            clk_part = re.sub(r'\s+', ' ', m_my_clk.group(1)).strip()
            clk_part = clk_part[0].lower() + clk_part[1:]
            tail_part = (m_my_clk.group(2) or '').strip().lower()
            if tail_part == 'hari ini' or 'hari ini' in low:
                s = f"Hari ini, {clk_part}"
            elif tail_part == 'ini':
                s = f"{clk_part[0].upper() + clk_part[1:]} ini"
            else:
                s = clk_part[0].upper() + clk_part[1:]
    elif re.search(r'\b\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam)\b', low):
        m_bare_clk = re.search(
            r'\b(?:(sebelum|menjelang|selewat-lewatnya|pada)\s+)?(\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam))(?:\s+(hari\s+ini|ini))?\b',
            s,
            re.IGNORECASE,
        )
        if m_bare_clk:
            prep = (m_bare_clk.group(1) or '').strip().lower()
            clk_num = re.sub(r'\s+', ' ', m_bare_clk.group(2)).strip().lower()
            tail_part = (m_bare_clk.group(3) or '').strip().lower()
            if tail_part == 'hari ini' or 'hari ini' in low:
                s = f"Hari ini, jam {clk_num}"
            elif prep == 'sebelum':
                s = f"Sebelum {clk_num}" + (" ini" if tail_part == "ini" else "")
            else:
                s = f"Jam {clk_num}" + (" ini" if tail_part == "ini" else "")
    elif re.search(r'\b\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)\b', low):
        m_en_clk = re.search(r'\b(\d{1,2}(?::\d{2})?)\s*(a\.?m\.?|p\.?m\.?)\b', s, re.IGNORECASE)
        if m_en_clk:
            ampm = m_en_clk.group(2).replace('.', '').upper()
            s = f"{m_en_clk.group(1)} {ampm}"
            if 'hari ini' in low:
                s = f"Hari ini, {s}"
    elif 'petang ini' in low:
        s = 'Petang ini'
    elif 'malam ini' in low:
        s = 'Malam ini'
    elif 'tengah hari ini' in low:
        s = 'Tengah hari ini'
    elif 'hari ini' in low:
        s = 'Hari ini'
    elif 'minggu ini' in low:
        s = 'Minggu ini'
    elif 'bulan ini' in low:
        s = 'Bulan ini'
    elif 'next week' in low:
        s = 'Next week'
    elif 'next month' in low:
        s = 'Next month'
    elif 'tomorrow' in low:
        s = 'Tomorrow'
    elif 'end of the week' in low or 'end of week' in low:
        s = 'End of week'
    elif 'end of the month' in low or 'end of month' in low:
        s = 'End of month'
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def normalize_duration_words(text: str, transcript_lower: str) -> str:
    """
    Tukar ungkapan durasi dalam bentuk perkataan Melayu kepada digit apabila
    digit tersebut wujud dalam transkrip. Contoh: 'dua jam empat minit' -> '24 minit'.
    """
    digit_durations = set(re.findall(r'\b(\d+)\s*minit\b', transcript_lower))
    if not digit_durations:
        return text

    _NUM = {
        "satu": 1, "dua": 2, "tiga": 3, "empat": 4, "lima": 5,
        "enam": 6, "tujuh": 7, "lapan": 8, "sembilan": 9, "sepuluh": 10,
        "sebelas": 11, "dua belas": 12, "tiga belas": 13, "empat belas": 14,
        "lima belas": 15, "enam belas": 16, "tujuh belas": 17, "lapan belas": 18,
        "sembilan belas": 19, "dua puluh": 20, "dua puluh satu": 21,
        "dua puluh dua": 22, "dua puluh tiga": 23, "dua puluh empat": 24,
        "dua puluh lima": 25, "tiga puluh": 30, "empat puluh": 40,
        "empat puluh lima": 45, "enam puluh": 60,
    }
    num_alt = "(?:" + "|".join(re.escape(k) for k in sorted(_NUM, key=len, reverse=True)) + ")"
    jam_pat = re.compile(r'\b(' + num_alt + r')\s+jam\s+(' + num_alt + r')\s+minit\b', re.IGNORECASE)

    def _replace_jam(m: re.Match) -> str:
        h = _NUM.get(m.group(1).lower(), 0)
        mn = _NUM.get(m.group(2).lower(), 0)
        total = str(h * 60 + mn)
        return f"{total} minit" if total in digit_durations else m.group(0)

    text = jam_pat.sub(_replace_jam, text)

    min_pat = re.compile(r'\b(' + num_alt + r')\s+minit\b', re.IGNORECASE)

    def _replace_min(m: re.Match) -> str:
        val = str(_NUM.get(m.group(1).lower(), 0))
        return f"{val} minit" if val in digit_durations else m.group(0)

    text = min_pat.sub(_replace_min, text)
    return text


def collapse_consecutive_duplicate_words(text: str) -> str:
    """Collapses consecutive duplicate words case-insensitively (e.g. 'MESYUARAT MESYUARAT' -> 'MESYUARAT')."""
    if not text:
        return ""
    s = re.sub(r'\s+', ' ', text).strip()
    s = re.sub(r'\b([A-Za-z0-9]+)(?:\s+\1\b)+', r'\1', s, flags=re.IGNORECASE)
    return re.sub(r'\s+', ' ', s).strip()


_DANGLING_HEADING_PREPS = {
    "sepanjang", "dalam", "tempoh", "pada", "bagi", "untuk", "dengan", "kepada",
    "daripada", "dari", "di", "ke", "yang", "dan", "atau", "serta", "tentang",
    "mengenai", "berkenaan", "terhadap", "oleh", "seperti", "melalui", "secara",
    "antara", "tanpa", "selama", "perlu", "sekurang-kurangnya", "rm",
    "telah", "akan", "sedang", "boleh", "hari", "mempunyai",
}
_DANGLING_HEADING_QUANTIFIERS = {
    "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "lapan", "sembilan",
    "sepuluh", "sebelas", "belas", "puluh", "beberapa", "semua", "setiap", "pelbagai",
}
_VALID_NUMBER_PREFIX_NOUNS = {
    "suku", "fasa", "tahap", "peringkat", "versi", "skop", "iso", "pelan", "modul",
    "pilihan", "tier", "level", "phase", "stage", "version", "v", "bahagian", "seksyen",
    "siri", "series", "bil", "bil.", "bilangan", "kali", "ke", "no", "no.", "tahun",
    "sesi", "mesyuarat", "batch", "kohort", "gelombang",
}


def trim_dangling_heading_tail(core: str) -> str:
    """
    Prevents mid-phrase heading truncation right after a dangling quantifier/number or preposition
    (e.g., '... Sepanjang Enam' -> cleanly trimmed before 'Sepanjang').
    """
    if not core:
        return ""
    s = re.sub(
        r'\s+(?:sepanjang|dalam\s+tempoh|bagi\s+tempoh)\s+'
        r'(?:(?:\d+|satu|dua|tiga|empat|lima|enam|tujuh|lapan|sembilan|sepuluh|sebelas|dua\s+belas|beberapa)\s+)?'
        r'(?:hari|minggu|bulan|tahun|suku)(?:\s+(?:lepas|lalu|terakhir|terkini|ini|hadapan|depan))?.*$',
        '',
        core,
        flags=re.IGNORECASE,
    ).strip(" ,.?!")
    tokens = s.split()
    while len(tokens) > 2:
        last_low = tokens[-1].lower().strip(" ,.?!")
        prev_low = tokens[-2].lower().strip(" ,.?!")
        if last_low in _DANGLING_HEADING_PREPS:
            tokens.pop()
            continue
        if (last_low in _DANGLING_HEADING_QUANTIFIERS or re.fullmatch(r'\d+', last_low)) and prev_low not in _VALID_NUMBER_PREFIX_NOUNS:
            tokens.pop()
            continue
        break
    return " ".join(tokens).strip(" ,.?!")


def title_case_malay_heading(raw_h: str) -> str:
    """Formats a Malay heading cleanly in title case while preserving acronyms and lowercase function words."""
    lower_words = {"dan", "atau", "untuk", "bagi", "dalam", "di", "ke", "dari", "daripada", "pada", "serta", "dengan", "mengikut"}
    words = raw_h.strip().split()
    out: List[str] = []
    for idx, w in enumerate(words):
        clean_w = w.strip()
        if not clean_w:
            continue
        if re.match(r'^\(?[A-Z]{2,}\)?$', clean_w) or any(ch.isupper() for ch in clean_w[1:]):
            out.append(clean_w)
        elif idx > 0 and clean_w.lower() in lower_words:
            out.append(clean_w.lower())
        else:
            out.append(clean_w[0].upper() + clean_w[1:].lower())
    return " ".join(out)


def normalize_meeting_title_string(raw_title: Optional[str], prepend_mesyuarat: bool = False) -> str:
    """
    Normalizes a meeting title: collapses consecutive duplicate words, cleans BM typos,
    uppercases, and NEVER prepends 'MESYUARAT' or 'MINIT' if already present at the start.
    """
    if not raw_title:
        return ""
    s = clean_common_bm_typos(str(raw_title)).strip()
    s = re.sub(
        r'^(?:(?:minit\s+)?mesyuarat\s+profesional\s+malaysia|setiausaha\s+mesyuarat\s+profesional(?:\s+malaysia)?)\s*[-:|–—]\s*',
        '',
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = re.sub(
        r'^(?:ekstrak\s+(?:fakta\s+)?mesyuarat\b\s*[:\-–—]?\s+|(?:sesi\s+mesyuarat|minit\s+mesyuarat)\b\s*[:\-–—]\s*)(?=\S)',
        '',
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = re.sub(
        r'\s*\(\s*(?:seks(?:i|y|iy)?en|section|bahagian|part)\s*\d+\s*\)',
        '',
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = collapse_consecutive_duplicate_words(s)
    if prepend_mesyuarat and s and not re.match(r'^(?:mesyuarat|minit|sesi|bengkel)\b', s, re.IGNORECASE):
        s = f"MESYUARAT {s}"
    s = collapse_consecutive_duplicate_words(s)
    s = re.sub(r'^(?:MESYUARAT\s+)+(MINIT\b)', r'\1', s, flags=re.IGNORECASE)
    s = re.sub(
        r'\s+(?:(?:akan|telah|sudah)\s+)?(?:dimulakan|bermula|diadakan|dibuka|ditangguhkan)(?:\s+(?:sekarang|hari\s+ini|pada\s+hari\s+ini|pagi\s+ini|petang\s+ini))?\s*$',
        '',
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = collapse_consecutive_duplicate_words(s)
    s = trim_dangling_heading_tail(s)
    return s.upper().strip()


_TITLE_GENERIC_STOPWORDS = {
    "mesyuarat", "minit", "sesi", "bengkel", "draf", "dan", "atau", "untuk", "bagi",
    "dalam", "yang", "pada", "ke", "di", "atas", "ini", "itu", "hari", "syarikat", "kita",
}


def count_meaningful_title_words(title_str: str) -> int:
    """Counts meaningful content words remaining after removing 'MESYUARAT', 'MINIT', and function words."""
    if not title_str:
        return 0
    tokens = re.findall(r'[A-Za-z0-9]{2,}', title_str.lower())
    meaningful = [w for w in tokens if w not in _TITLE_GENERIC_STOPWORDS]
    return len(meaningful)


def sanitize_meeting_title(t: Optional[str]) -> str:
    """Sanitizes raw meeting titles, rejecting chat prompts, conversational noise, and generic placeholders."""
    if not t:
        return ""
    s = collapse_consecutive_duplicate_words(t.strip())
    # 1. Leading leak: strip 'SEKSYEN 2:' / 'SEKSIYEN 2:' / 'SECTION 2:' / 'PERKARA UTAMA PERBINCANGAN:' / 'EKSTRAK FAKTA MESYUARAT:' prefix, keeping title after it
    s = re.sub(
        r'\s*\(\s*(?:SEKS(?:I|Y|IY)?EN|SECTION|BAHAGIAN|PART)\s*\d+\s*\)',
        '',
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = re.sub(
        r'^(?:(?:SEKS(?:I|Y|IY)?EN|SECTION)\s*\d+\s*[:\-–—]?\s*|PERKARA\s+UTAMA\s+(?:YANG\s+)?(?:PERBINCANGAN|(?:DI)?BINCANGKAN)\s*[:\-–—]?\s*|'
        r'PERKARA\s+(?:PERBINCANGAN|(?:DI)?BINCANGKAN)\s*[:\-–—]?\s*|TAJUK\s+MESYUARAT\s*[:\-–—]?\s*|'
        r'EKSTRAK\s+(?:FAKTA\s+)?MESYUARAT\b\s*[:\-–—]?\s+|SESI\s+MESYUARAT\b\s*[:\-–—]\s*|MINIT\s+MESYUARAT\b\s*[:\-–—]\s*)+',
        '',
        s,
        flags=re.IGNORECASE,
    ).strip(" :-–—")
    # 2. Mid-title leak: truncate ' - SEKSYEN 2: ...' if preceded by at least 3 valid words
    m_mid = re.search(r'(?:\s*[-–—:|]\s*)(?:SEKS(?:I|Y|IY)?EN|SECTION)\s*\d+\s*:.*$', s, flags=re.IGNORECASE)
    if m_mid:
        prefix = s[:m_mid.start()].strip(" :-–—|")
        if len(prefix.split()) >= 3:
            s = prefix
    if len(s) < 4 or "_" in s:
        return ""
    banned_patterns = [
        r'\bmeeting\s+ni[h]?\b',
        r'\bmesyuarat\s+ni[h]?\b',
        r'\bbuat\s+minit\b',
        r'\btolong\b',
        r'\bsummarize\b',
        r'\bringkaskan\b',
        r'\bconvert\b',
        r'\btukar\b',
        r'\btranskrip\b',
        r'\btranscript\b',
        r'\b\.vtt\b',
        r'\b\.mp3\b',
        r'\b\.wav\b',
        r'\bdraf\s+minit\b',
        r'\bminit\s+mesyuarat\b',
        r'\btajuk\s+mesyuarat\b',
        r'\brecent\b',
        r'\blatest\b',
        r'\bdefault\b',
        r'\bnone\b',
        r'\baudio\b',
        r'\brapat\s+bah?aru\b',
        r'\bnama_peluang\b',
        r'\bmeeting\s+utama\b',
        r'\bmeeting\b$',
    ]
    low = s.lower()
    if any(re.search(pat, low) for pat in banned_patterns):
        return ""
    s = re.sub(r'\bSES\b', 'SESI', s)
    return collapse_consecutive_duplicate_words(s)


_GLOBAL_LEAKED_PLACEHOLDER_PAT = re.compile(
    r'(?:<\s*[A-Z0-9_ -]{2,60}\s*>|'
    r'&lt;\s*[A-Z0-9_ -]{2,60}\s*&gt;|'
    r'\[\s*(?:ISI|MASUKKAN|TULIS|INSERT|TODO|TBD|PLACEHOLDER|CONTOH)\b[^\]]*\])',
    re.IGNORECASE,
)


def contains_leaked_placeholder(text: str) -> bool:
    """
    Global deterministic detector for leaked prompt placeholder tokens such as
    <TARIKH_ATAU_TIDAK_DINYATAKAN>, <TAJUK_TOPIK_NEUTRAL>, &lt;...&gt;, or [ISI DI SINI].
    Note: ignores WebVTT speaker tags (<v Name>) if any appear.
    """
    if not text or not isinstance(text, str):
        return False
    cleaned = re.sub(r'<\s*v\s+[^>]+>', '', text)
    if _GLOBAL_LEAKED_PLACEHOLDER_PAT.search(cleaned):
        return True
    s = cleaned.strip()
    if (s.startswith("<") and s.endswith(">")) or (s.startswith("&lt;") and s.endswith("&gt;")):
        return True
    return False


_COMPARATOR_HIGH_TERMS = (
    "melebihi", "lebih daripada", "lebih dari", "di atas", "sekurang-kurangnya",
    "lebih tinggi daripada", "above", "over", "exceeding", "more than", "at least",
)
_COMPARATOR_LOW_TERMS = (
    "ke bawah", "di bawah", "kurang daripada", "kurang dari", "tidak melebihi",
    "below", "under", "less than", "at most",
)
_ALL_COMPARATOR_ALTS = "|".join(
    re.escape(t).replace(r'\ ', r'\s+')
    for t in sorted(_COMPARATOR_HIGH_TERMS + _COMPARATOR_LOW_TERMS, key=len, reverse=True)
)
_NUMERIC_COMPARATOR_PAT = re.compile(
    r'\b(' + _ALL_COMPARATOR_ALTS + r')\s+(\d+(?:[.,]\d+)?)(?:\s*(peratus|%|jam|minit|hari|minggu|bulan|tahun|unit|orang|rm|ringgit|juta|ribu|ms|milisaat|gb|tb))?\b',
    re.IGNORECASE,
)


def _comparator_polarity(comp_phrase: str) -> str:
    low = re.sub(r'\s+', ' ', comp_phrase.strip().lower())
    if low in _COMPARATOR_LOW_TERMS:
        return "LOW"
    return "HIGH"


def fix_numeric_comparator_inversion(statement: str, turns: List[Tuple[str, str]]) -> str:
    """
    Verifies that every numeric threshold/comparator pair in `statement` (e.g. 'melebihi 4 jam' vs 'ke bawah 4 jam')
    matches a compatible comparator polarity for that same number in the source transcript turns.
    """
    if not statement or not turns:
        return statement
    matches = list(_NUMERIC_COMPARATOR_PAT.finditer(statement))
    if not matches:
        return statement

    src_comparators: Dict[Tuple[str, str], List[Tuple[str, str]]] = {}
    for _, utt in turns:
        for m_s in _NUMERIC_COMPARATOR_PAT.finditer(utt):
            s_comp = m_s.group(1).strip()
            s_num = m_s.group(2).strip()
            s_unit = (m_s.group(3) or "").strip().lower()
            s_pol = _comparator_polarity(s_comp)
            src_comparators.setdefault((s_num, s_unit), []).append((s_comp, s_pol))
            if s_unit:
                src_comparators.setdefault((s_num, ""), []).append((s_comp, s_pol))

    fixed = statement
    for m in reversed(matches):
        comp = m.group(1).strip()
        num = m.group(2).strip()
        unit = (m.group(3) or "").strip().lower()
        stmt_pol = _comparator_polarity(comp)

        src_entries = src_comparators.get((num, unit)) or src_comparators.get((num, ""))
        if not src_entries:
            continue
        has_compatible = any(pol == stmt_pol for _, pol in src_entries)
        if not has_compatible:
            src_comp = src_entries[0][0]
            if comp and comp[0].isupper():
                src_comp = src_comp[0].upper() + src_comp[1:]
            else:
                src_comp = src_comp.lower()
            fixed = fixed[:m.start(1)] + src_comp + fixed[m.end(1):]
    return fixed


_ACTION_PLACEHOLDER_PHRASES = (
    "huraian tugas",
    "huraian tugasan",
    "bermula kata kerja",
    "tanpa nama",
    "tanpa tarikh",
    "isi di sini",
    "verb phrase",
    "action item",
    "task description",
    "tindakan susulan yang perlu",
    "nama penutur",
    "nama pelaksana",
    "hari sasaran",
    "hari saksiran",
    "placeholder",
    "contoh tugas",
    "contoh tindakan",
    "<verb",
    "<task",
    "<action",
)

_ACTION_META_TOKENS = {
    "huraian", "tugas", "tugasan", "bermula", "kata", "kerja",
    "tanpa", "nama", "tarikh", "penutur", "sasaran", "contoh",
    "placeholder", "arahan", "format", "templat",
}


def is_action_placeholder_leak(task_str: str) -> bool:
    """
    Detects if an extracted Section 4 task string is a prompt instruction echo,
    schema placeholder, or template string rather than a real action item.
    """
    if not task_str or not isinstance(task_str, str):
        return True
    clean = task_str.strip()
    if not clean:
        return True
    if (clean.startswith("<") and clean.endswith(">")) or (clean.startswith("&lt;") and clean.endswith("&gt;")):
        return True
    low = clean.lower()
    if any(p in low for p in _ACTION_PLACEHOLDER_PHRASES):
        return True
    tokens = re.findall(r'[a-zA-Z]{3,}', low)
    if not tokens:
        return True
    meta_hits = sum(1 for t in tokens if t in _ACTION_META_TOKENS)
    if meta_hits >= 3 or (len(tokens) >= 2 and meta_hits / len(tokens) >= 0.5):
        return True
    return False


_BARE_ACTION_FILLER = {
    "siap", "baik", "terima kasih", "nota diambil", "difahami", "setuju", "faham",
    "dikongsikan", "dihantar", "disiapkan", "diterbitkan", "diselesaikan",
    "disahkan", "diedarkan", "dilancarkan", "dilengkapkan", "diserahkan",
    "disediakan", "dimuktamadkan", "dibentangkan", "disemak", "dimulakan",
    "diselaraskan", "dikemukakan", "dijalankan", "dilaksanakan",
}

_PASSIVE_TO_ACTIVE_BM_VERBS = {
    "dikongsikan": "Mengongsikan",
    "dihantar": "Menghantar",
    "disiapkan": "Menyiapkan",
    "diterbitkan": "Menerbitkan",
    "diserahkan": "Menyerahkan",
    "diedarkan": "Mengedarkan",
    "dikemas kini": "Mengemas kini",
    "dilancarkan": "Melancarkan",
    "dilengkapkan": "Melengkapkan",
    "diselesaikan": "Menyelesaikan",
    "disediakan": "Menyediakan",
    "dimuktamadkan": "Memuktamadkan",
    "dibentangkan": "Membentangkan",
    "disahkan": "Mengesahkan",
    "disemak": "Menyemak",
    "dimulakan": "Memulakan",
    "diselaraskan": "Menyelaraskan",
    "dimasukkan": "Memasukkan",
    "dikemukakan": "Mengemukakan",
    "dijalankan": "Menjalankan",
    "dilaksanakan": "Melaksanakan",
}


def split_sentences(text: str) -> List[str]:
    """Splits text into sentences while preserving honorific abbreviations (Dr., Prof., En., etc.) and numeric/time dots (8.00, RM 0.50, 99.9)."""
    if not text:
        return []
    masked = re.sub(r'\b(\d+)\.(\d+)\b', lambda m: f"{m.group(1)}\x00NUMDOT\x00{m.group(2)}", text.strip())
    parts = re.split(
        r'(?<!\bDr)(?<!\bProf)(?<!\bIr)(?<!\bTs)(?<!\bHj)(?<!\bHjh)(?<!\bEn)(?<!\bPn)(?<!\bTn)(?<!\bMr)(?<!\bMrs)(?<!\bMs)(?<!\d)(?<=[.!?])\s+',
        masked,
    )
    return [p.replace('\x00NUMDOT\x00', '.').strip() for p in parts if p and p.strip()]


def is_question_or_transition_sentence(sent: str) -> bool:
    """Returns True if a sentence is a question or an agenda/topic-transition prompt."""
    if not sent:
        return True
    s = sent.strip()
    low = s.lower()
    if s.endswith("?"):
        return True
    if re.match(
        r'^(?:seterusnya|bagaimana(?:kah)?\s+pula|mari(?:lah)?\s+kita\s+(?:beralih|bincang(?:kan)?|mulakan|lihat|semak|rumuskan|sahkan)|'
        r'sekarang\s+(?:mari(?:lah)?\s+kita|kita\s+(?:beralih|bincang(?:kan)?|semak|lihat))|'
        r'beralih\s+kepada|'
        r'baik(?:lah)?[\s,]+(?:seterusnya|mari(?:lah)?\s+kita\s+(?:beralih|bincang|mulakan|semak|rumuskan|sahkan)|sekarang\s+mari)|'
        r'moving\s+on\b|next[\s,]+(?:let|how|what))',
        low,
    ):
        return True
    return False


def strip_trailing_transition_sentences(text: str) -> str:
    """
    Splits multi-sentence action text at sentence boundaries, keeps ONLY commitment/action sentence(s),
    and strips trailing questions (?) or topic-transition sentences ('Seterusnya,', 'Bagaimana pula', etc.).
    """
    if not text:
        return ""
    sents = split_sentences(text)
    kept: List[str] = []
    for sent in sents:
        if is_question_or_transition_sentence(sent):
            if kept:
                break
            continue
        kept.append(sent)
    joined = " ".join(kept).strip()
    joined = re.sub(
        r'[\s,.]+(?:seterusnya|bagaimana(?:kah)?\s+pula|mari(?:lah)?\s+kita\s+beralih|sekarang\s+mari(?:lah)?\s+kita)\b.*$',
        '',
        joined,
        flags=re.IGNORECASE,
    ).strip()
    return joined


def is_invalid_or_bare_action_task(task_str: str) -> bool:
    """
    Deterministic Section 4 task validator:
    Rejects any task string with < 4 words, < 10 chars, or consisting solely of a bare verb / conversational filler.
    """
    if not task_str or not isinstance(task_str, str):
        return True
    clean = task_str.strip().rstrip('.,;:!? ')
    low = clean.lower()
    if len(clean) < 10 or low in _BARE_ACTION_FILLER:
        return True
    words = [w for w in re.findall(r'[A-Za-z0-9\-]+', clean) if len(w) >= 1]
    if len(words) < 4:
        return True
    if len(words) <= 2 and re.match(r'^(?:di|me)[a-z]{3,}\b', low):
        return True
    return False


def normalize_passive_or_actor_action_task(task: str) -> str:
    """
    Cleans leading conversational acknowledgments and actor prefixes ('[Name] akan <active_verb> ...')
    WITHOUT ever blindly slicing passive 'akan di...' or stative 'akan siap/selesai' clauses after 'akan'.
    """
    if not task:
        return ""
    s = task.strip()
    s = re.sub(
        r'^(?:(?:difahami|baik(?:lah)?|faham|setuju|betul|terima\s+kasih)'
        r'(?:\s+(?:tuan|puan|encik|cik|dr\.?|prof\.?|semua))?'
        r'(?:\s+[A-Z][a-zA-Z]+)?[\s.,!]+)+',
        '',
        s,
        flags=re.IGNORECASE,
    ).strip()

    m_pass = re.match(
        r'^(.+?)\s+akan\s+(di[a-z]{3,}(?:\s+kini)?)(.*)$',
        s,
        re.IGNORECASE,
    )
    if m_pass:
        subj = m_pass.group(1).strip().rstrip(',; ')
        p_verb = re.sub(r'\s+', ' ', m_pass.group(2).strip().lower())
        rest = m_pass.group(3) or ""
        subj_low = subj.lower()
        is_anaphoric_subj = (
            subj_low in {"ia", "itu", "ini", "tersebut", "semuanya", "kedua-duanya"}
            or any(k in subj_low for k in ("tersebut", "kedua-duanya", "semuanya"))
        )
        active_verb = _PASSIVE_TO_ACTIVE_BM_VERBS.get(p_verb)
        if active_verb and not is_anaphoric_subj and len(subj.split()) >= 2:
            subj_fmt = subj[0].lower() + subj[1:] if len(subj) > 1 and not subj[:2].isupper() else subj
            return re.sub(r'\s+', ' ', f"{active_verb} {subj_fmt}{rest}").strip()
        return re.sub(r'\s+', ' ', f"{subj} akan {m_pass.group(2).strip()}{rest}").strip()

    if re.search(r'\bakan\s+(?:siap|selesai)\b', s, re.IGNORECASE):
        return s

    s = re.sub(
        r'^(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+)?[A-Za-z]+(?:\s+[A-Za-z]+){0,3}(?:\s*\([^)]*\))?\s+(?:pula\s+|juga\s+)?akan\s+(?!di[a-z]{3,}\b|siap\b|selesai\b)',
        '',
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = re.sub(
        r'^(?:mengongsikan|menyediakan|menghantar|menyiapkan|melaksanakan|menjalankan)\s+((?:menyediakan|menyiapkan|menghantar|menyerahkan|melengkapkan|mengemas\s+kini|memuktamadkan|melaksanakan|menjalankan|menerbitkan|mengedarkan)\b)',
        lambda m: m.group(1)[0].upper() + m.group(1)[1:],
        s,
        flags=re.IGNORECASE,
    ).strip()
    return s


_DEDUP_FUNCTION_WORDS = {
    "pada", "menjelang", "sebelum", "selewat", "lewatnya", "dalam", "untuk", "bagi",
    "yang", "dan", "atau", "dengan", "dari", "daripada", "oleh", "kepada", "di", "ke",
    "ini", "itu", "adalah", "ialah", "telah", "akan", "sudah", "sedang", "juga", "serta",
    "bahawa", "supaya", "agar", "secara", "ketetapan", "dasar", "pelaksanaan",
    "persetujuan", "diputuskan", "ditetapkan", "mesyuarat", "syarikat", "pihak",
    "the", "a", "an", "to", "for", "of", "in", "on", "at", "by", "and", "or", "is", "are",
}


def is_near_duplicate_text(candidate: str, existing_items: List[str], threshold: float = 0.75) -> bool:
    """
    Lightweight, topic-agnostic token-overlap deduplicator for Section 2 bullets and Section 3 decisions.
    """
    if not candidate or not existing_items:
        return False
    cand_norm = re.sub(r'[^a-z0-9]', '', candidate.lower())
    cand_nums = set(re.findall(r'\d+(?:[.,]\d+)?', candidate))
    cand_toks = {
        t for t in re.findall(r'[a-z0-9]+(?:\.[0-9]+)?', candidate.lower())
        if len(t) >= 2 and t not in _DEDUP_FUNCTION_WORDS
    }
    for ex in existing_items:
        if not ex:
            continue
        ex_norm = re.sub(r'[^a-z0-9]', '', ex.lower())
        if cand_norm == ex_norm:
            return True
        ex_nums = set(re.findall(r'\d+(?:[.,]\d+)?', ex))
        if cand_nums and ex_nums and cand_nums != ex_nums:
            continue
        ex_toks = {
            t for t in re.findall(r'[a-z0-9]+(?:\.[0-9]+)?', ex.lower())
            if len(t) >= 2 and t not in _DEDUP_FUNCTION_WORDS
        }
        if not cand_toks or not ex_toks:
            continue
        min_len = min(len(cand_toks), len(ex_toks))
        overlap = len(cand_toks & ex_toks)
        if min_len >= 3 and (overlap / min_len) >= threshold:
            return True
    return False


_MALAY_NUM_WORDS_MAP = {
    "satu": "1", "dua": "2", "tiga": "3", "empat": "4", "lima": "5",
    "enam": "6", "tujuh": "7", "lapan": "8", "sembilan": "9", "sepuluh": "10",
    "sebelas": "11", "dua belas": "12", "tiga belas": "13", "empat belas": "14",
    "lima belas": "15", "enam belas": "16", "tujuh belas": "17", "lapan belas": "18",
    "sembilan belas": "19", "dua puluh": "20", "tiga puluh": "30",
    "empat puluh": "40", "empat puluh lima": "45", "lima puluh": "50",
    "enam puluh": "60", "tujuh puluh": "70", "lapan puluh": "80",
    "sembilan puluh": "90", "seratus": "100",
}


def find_ungrounded_quantitative_or_entity_tokens(
    generated_text: str,
    transcript: str,
    explicit_speakers: List[str],
) -> List[str]:
    """
    Lightweight programmatic grounding safeguard:
    Checks that extracted currencies (RM...), percentages, numbers (>= 2 digits or decimals),
    and speaker/actor names in `generated_text` actually exist in `transcript`.
    Returns a list of warning strings for any ungrounded values detected.
    """
    if not generated_text or not transcript:
        return []
    warnings: List[str] = []
    tr_low = transcript.lower()
    tr_digits = {re.sub(r'[,]', '', m) for m in re.findall(r'\b\d+(?:[.,]\d+)?\b', tr_low)}
    for word_phrase, digit_eq in _MALAY_NUM_WORDS_MAP.items():
        if re.search(r'\b' + re.escape(word_phrase) + r'\b', tr_low):
            tr_digits.add(digit_eq)

    # 1. Check currencies (RM...)
    for m_rm in re.finditer(r'\brm\s*(\d+(?:[.,]\d+)?(?:\s*(?:juta|ribu|bilion))?)\b', generated_text, re.IGNORECASE):
        full_rm = re.sub(r'\s+', ' ', m_rm.group(0).strip())
        num_part = re.sub(r'[,]', '', re.findall(r'\d+(?:[.,]\d+)?', m_rm.group(1))[0])
        if num_part not in tr_digits and full_rm.lower() not in tr_low:
            warnings.append(f"ungrounded_currency:{full_rm}")

    # 2. Check percentages
    for m_pct in re.finditer(r'\b(\d+(?:[.,]\d+)?)\s*(?:%|peratus)\b', generated_text, re.IGNORECASE):
        num_p = re.sub(r'[,]', '', m_pct.group(1))
        if num_p not in tr_digits:
            warnings.append(f"ungrounded_percentage:{m_pct.group(0).strip()}")

    # 3. Check standalone numbers (exclude single-digit section/list indices like 1, 2, 3, 01, 02 and standard 72-hour / 256-bit boilerplate only if absent)
    for m_num in re.finditer(r'(?<![.\d])\b(\d{2,}(?:[.,]\d+)?|\d+[.,]\d+)\b(?![.\d])', generated_text):
        raw_n = m_num.group(1)
        if re.fullmatch(r'0\d', raw_n):
            continue
        clean_n = re.sub(r'[,]', '', raw_n)
        if clean_n not in tr_digits and raw_n not in tr_low:
            warnings.append(f"ungrounded_number:{raw_n}")

    # 4. Check explicit speaker / actor attributions ("oleh <Actor>")
    honorifics = {"encik", "puan", "cik", "tuan", "dr", "prof", "datuk", "dato", "tan", "sri"}
    known_spk_tokens = set()
    for sp in explicit_speakers:
        clean_s = re.sub(r'\(.*?\)', '', sp).strip().lower()
        for tok in clean_s.split():
            if len(tok) > 2 and tok.rstrip('.') not in honorifics:
                known_spk_tokens.add(tok)

    for m_act in re.finditer(
        r'\boleh\s+((?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+[A-Z][a-zA-Z]+|\bpihak\s+pembekal\b|\bunit\s+[a-zA-Z]+(?:\s+[a-zA-Z]+)?)',
        generated_text,
        re.IGNORECASE,
    ):
        actor = m_act.group(1).strip()
        actor_low = actor.lower()
        if actor_low.startswith(("pihak pembekal", "unit ")):
            if actor_low not in tr_low:
                warnings.append(f"ungrounded_actor:{actor}")
        else:
            toks = [t.lower().rstrip('.') for t in actor.split() if len(t) > 2 and t.lower().rstrip('.') not in honorifics]
            if toks and not any(t in tr_low or t in known_spk_tokens for t in toks):
                warnings.append(f"ungrounded_speaker:{actor}")

    return warnings
# >>> rust-anything: minutes-core-rs is on. `rust-anything disable ./rust/minutes-core-rs` removes this block.
def _rust_anything_minutes_core_rs():
    import importlib, os, sys
    mode = os.environ.get("RUST_ANYTHING_MODE")
    if mode == "old" or os.environ.get("RUST_ANYTHING_UNIT_MINUTES_CORE") == "original":
        return
    at = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "./rust/minutes-core-rs/python"))
    sys.path.insert(0, at)
    try:
        native = importlib.import_module("minutes_core_rs")
    except ImportError:
        if mode == "new":
            raise
        return
    finally:
        sys.path.remove(at)
    globals().update({name: getattr(native, name) for name in ["extract_explicit_speakers", "parse_transcript_turns", "mask_non_deadline_temporal_tokens", "clean_common_bm_typos", "format_deadline_text", "normalize_duration_words", "collapse_consecutive_duplicate_words", "trim_dangling_heading_tail", "title_case_malay_heading", "normalize_meeting_title_string", "count_meaningful_title_words", "sanitize_meeting_title", "contains_leaked_placeholder", "fix_numeric_comparator_inversion", "is_action_placeholder_leak", "split_sentences", "is_question_or_transition_sentence", "strip_trailing_transition_sentences", "is_invalid_or_bare_action_task", "normalize_passive_or_actor_action_task", "is_near_duplicate_text", "find_ungrounded_quantitative_or_entity_tokens"] if hasattr(native, name)})


_rust_anything_minutes_core_rs()
del _rust_anything_minutes_core_rs
# <<< rust-anything: minutes-core-rs
