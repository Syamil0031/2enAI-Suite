"""
Pure deterministic dialogue cleaning, third-person pronoun normalization, title derivation,
and truncated JSON repair helpers extracted from ai-service/main.py as Wave 1A for rust-anything.
"""

import json
import re
from typing import Any, Dict, List

from minutes_core import (
    _DANGLING_HEADING_PREPS,
    clean_common_bm_typos,
    normalize_meeting_title_string,
    parse_transcript_turns,
    split_sentences,
    trim_dangling_heading_tail,
)


SPK_PREFIX_PAT = re.compile(
    r'^(?:<v[^>]*>|(?!Ketetapan\b|Keputusan\b|Persetujuan\b|Sasaran\b|Cadangan\b|Nota\b|Perhatian\b|Status\b|Tahap\b|Fasa\b)[A-Z][a-zA-Z\s.\'\-()&/]{1,65}:(?!\d{2}\b)\s*|[A-Z][a-zA-Z0-9\s.\'\-]{1,35}\([^)]*(?:Manager|Director|Lead|Engineer|Designer|Architect|Strategist|Specialist|Partner|Counsel|Analyst|Marketing|Officer|Ketua|Pengarah|Pengurus|Jurutera|Pengerusi|Setiausaha)[^)]*\)\s+)',
    re.IGNORECASE,
)


def clean_speaker_prefix(text: str) -> str:
    """Strips leading speaker prefixes ('Name: ', '<v Name>', 'Name (Manager) ') from a line."""
    if not text:
        return ""
    return SPK_PREFIX_PAT.sub('', text).strip()


def derive_title_from_transcript(transcript: str) -> str:
    """Extracts official meeting title from chairperson opening statements in transcript."""
    turns = parse_transcript_turns(transcript)
    if turns:
        opening_text = ' '.join(utt for _, utt in turns[:3])
    else:
        lines = [
            re.sub(r'<\s*v\s+[^>]+>', '', l).strip()
            for l in transcript.splitlines()
            if l.strip() and not l.startswith(('WEBVTT', 'NOTE', '00:'))
        ][:10]
        opening_text = ' '.join(lines)

    m1 = re.search(
        r'\b(?:ke|menyertai|menghadiri|adakan|mengadakan|memulakan|membuka|dalam|untuk|bagi)\s+'
        r'((?:mesyuarat|sesi|bengkel)\s+(?:[a-zA-Z0-9\s/&-]|(?<=\d)\.(?=\d))+?)'
        r'(?=\s+(?:syarikat|kita|kami|untuk\s+(?:me|ber|di|ke|pe)|pada\s+(?:hari|pagi|petang|bulan|tahun|suku)|yang|membincangkan|berkenaan|hari\s+ini|pagi\s+ini|petang\s+ini)|\.(?!\d)|[,;?!]|$)',
        opening_text,
        re.IGNORECASE,
    )
    if m1:
        t = re.sub(r'\s+', ' ', m1.group(1).strip()).rstrip(' ,.;:-')
        words = t.split()
        if len(words) > 16:
            cut = 16
            if (words[cut - 1].lower() in _DANGLING_HEADING_PREPS or words[cut].lower() in _DANGLING_HEADING_PREPS) and len(words) <= 18:
                cut = len(words)
            t = trim_dangling_heading_tail(' '.join(words[:cut]))
        if len(t.split()) >= 3:
            return normalize_meeting_title_string(t)

    m2 = re.search(
        r'\b(?:tujuan|agenda|objektif)\s+(?:mesyuarat|sesi)\s+(?:hari\s+ini\s+)?adalah\s+(?:untuk\s+)?'
        r'(?:menyemak|membincangkan|membincang|menilai|membentangkan|menyelaraskan|merancang|meneliti|mengkaji|memantau)\s+((?:[^.!?\n]|\.(?=\d))+)',
        opening_text,
        re.IGNORECASE,
    )
    if m2:
        core = re.sub(r'\s+', ' ', m2.group(1).strip()).rstrip(' ,.;:-')
        core = re.sub(r'\b(?:kita|syarikat|kami)\b', '', core, flags=re.IGNORECASE)
        core = re.sub(r'\s+', ' ', core).strip()
        core = re.sub(r'^(?:dapatan|isu|status|pelan)\s+', '', core, flags=re.IGNORECASE).strip()
        words = core.split()
        if len(words) > 14:
            cut = 14
            if (words[cut - 1].lower() in _DANGLING_HEADING_PREPS or words[cut].lower() in _DANGLING_HEADING_PREPS) and len(words) <= 16:
                cut = len(words)
            core = trim_dangling_heading_tail(' '.join(words[:cut]))
        if len(core.split()) >= 2:
            if re.match(r'^(?:mesyuarat|sesi|bengkel|semakan)\b', core, re.IGNORECASE):
                return normalize_meeting_title_string(core, prepend_mesyuarat=True)
            return normalize_meeting_title_string(f"MESYUARAT SEMAKAN {core}")

    first_utt = turns[0][1] if turns else opening_text
    m3 = re.search(
        r'\b((?:mesyuarat|sesi|bengkel)\s+(?:[a-zA-Z0-9\s/&-]|(?<=\d)\.(?=\d)){6,150}?)'
        r'(?=\s+(?:syarikat|kita|kami|hari\s+ini|pagi\s+ini|petang\s+ini|adalah|untuk\s+(?:me|ber|di|ke|pe)|yang)|\.(?!\d)|[,;?!]|$)',
        first_utt,
        re.IGNORECASE,
    )
    if m3:
        t3 = re.sub(r'\s+', ' ', m3.group(1).strip()).rstrip(' ,.;:-')
        if len(t3.split()) >= 3:
            return normalize_meeting_title_string(t3)

    return ""


def clean_spoken_dialogue_for_minutes(text: str) -> str:
    """
    Strips raw conversational acknowledgments, interjections, rhetorical reactions,
    and spoken enumeration openers so formal minutes never read like raw dialogue.
    """
    if not text:
        return ""
    orig_s = text.strip()
    s = orig_s
    for _ in range(3):
        prev = s
        s = re.sub(
            r'^(?:(?:'
            r'cadangan\s+yang\s+(?:(?:sangat|amat)\s+)?(?:bernas|bagus|baik|menarik|tepat)|'
            r'nota\s+diambil|'
            r'(?:sangat|amat)\s+(?:baik|bagus|membantu|jelas|menarik|tepat)|'
            r'(?:saya\s+(?:amat\s+|sangat\s+)?)?setuju|'
            r'selamat\s+(?:pagi|petang|tengah\s+hari|malam)|'
            r'waalaikumussalam(?:\s+warahmatullahi\s+wabarakatuh)?|'
            r'assalamualaikum(?:\s+warahmatullahi\s+wabarakatuh|\s+dan\s+salam\s+sejahtera)?|'
            r'salam\s+sejahtera|good\s+(?:morning|afternoon|evening)|hai|hello|'
            r'sekejap\s+ya|oh\s+(?:kalau\s+macam\s+tu|baik(?:lah)?|ya|okey|okay|macam\s+tu)|oh|'
            r'soalan\s+yang\s+(?:(?:sangat|amat)\s+)?(?:baik|bagus|menarik|tepat)|'
            r'ya\s+betul|'
            r'aduh|alamak|wah|idea\s+mantap|mantap|'
            r'good\s+job(?:\s+(?:everyone|all|team|semua))?|well\s+done(?:\s+(?:everyone|all|team|semua))?|'
            r'thanks\s+(?:sebab|for)\s+(?:join(?:ing)?|coming|attending)|'
            r'difahami|baik(?:lah)?|faham|betul|cemerlang|bagus|cantik|cun|noted|alright|terima\s+kasih'
            r')(?:\s+(?:tuan|puan|encik|cik|dr\.?|ir\.?|ts\.?|hj\.?|hjh\.?|prof\.?(?:\s+madya(?:\s+dr\.?)?)?|datuk|dato\'?|tan\s+sri|semua|guys|team)(?:\s+[A-Z][a-zA-Z.\'\-]+){0,3}|\s+semua|\s+[A-Z][a-zA-Z]{2,20}(?!\.))?[\s.,!]+)+',
            '',
            s,
            flags=re.IGNORECASE,
        ).strip()
        s = re.sub(
            r'^(?:(?:boleh|ya|ok(?:ey|ay)?|tu)(?:\s+(?:tuan|puan|encik|cik|dr\.?|ir\.?|ts\.?|prof\.?|semua)(?:\s+[A-Z][a-zA-Z]+)?)?[.,!]+\s*)+',
            '',
            s,
            flags=re.IGNORECASE,
        ).strip()
        s = re.sub(
            r'^(?:itu\s+satu\s+(?:risiko|isu|cabaran|perkara|langkah)\s+yang\s+perlu\s+[^.!\n]+[.!]\s*|'
            r'idea\s+yang\s+(?:sangat\s+)?(?:bagus|baik|menarik)[^.!\n]*[.!]\s*)',
            '',
            s,
            flags=re.IGNORECASE,
        ).strip()
        s = re.sub(
            r'^(?:pertama|kedua|ketiga|keempat|kelima|seterusnya|selain\s+itu|sebaliknya|namun|secara\s+keseluruhan)[\s,]+',
            '',
            s,
            flags=re.IGNORECASE,
        ).strip()
        if s == prev:
            break
    # Formalize stray casual/Manglish slang tokens if they leaked into minutes bullets
    s = re.sub(r'\bthanks\s+(?:sebab|for)\s+(?:join(?:ing)?|coming|attending)\b[.,!\s]*', '', s, flags=re.IGNORECASE)
    s = re.sub(r'\bgood\s+job(?:\s+(?:everyone|all|team|semua))?\b[.,!\s]*', '', s, flags=re.IGNORECASE)
    s = re.sub(r'\bjugak\b', 'juga', s, flags=re.IGNORECASE)
    s = re.sub(r'\btak\s+([a-zA-Z]{3,})', r'tidak \1', s, flags=re.IGNORECASE)
    s = re.sub(r'\b(petang|pagi|malam|hari|minggu|bulan)\s+ni\b', r'\1 ini', s, flags=re.IGNORECASE)
    s = re.sub(r'\b(benda|isu|kes|perkara|projek|sistem|modul|bahagian|masa|minggu|bulan)\s+tu\b', r'\1 itu', s, flags=re.IGNORECASE)
    s = re.sub(r'\bdah\s+(boleh|siap|selesai|hantar|buat|ada|jalan|naik|masuk|settle|lulus|confirm)\b', r'sudah \1', s, flags=re.IGNORECASE)
    s = re.sub(r'\bbuat\s+(mesyuarat|sesi|bengkel|perbincangan|taklimat|semakan)\b', r'mengadakan \1', s, flags=re.IGNORECASE)
    s = re.sub(r'\bkat\b', 'di', s, flags=re.IGNORECASE)
    s = re.sub(r'\b(?:kau|kamu)\b', 'pasukan', s, flags=re.IGNORECASE)
    s = re.sub(r'\baku\b', 'pasukan', s, flags=re.IGNORECASE)
    # Strip trailing vocative ', ya [Honorific] [Nama]'
    s = re.sub(
        r',?\s+ya\s+(?:(?:tuan|puan|encik|cik|dr\.?|ir\.?|ts\.?|hj\.?|hjh\.?|prof\.?|datuk|dato\'?)\s+)?[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?(?=[.!?]?\s*$)',
        '',
        s,
    )
    s = re.sub(r'\s+', ' ', s).strip()
    if s and (s != orig_s or (orig_s and orig_s[0].isupper())):
        s = re.sub(r'^([^A-Za-z]*)([a-z])', lambda m: m.group(1) + m.group(2).upper(), s, count=1)
    return s


def clean_third_person_pronouns(text: str) -> str:
    """Replaces first-person spoken pronouns ('kita', 'saya', 'kami') with formal third-person corporate phrasing."""
    if not text:
        return ""
    raw_stripped = text.strip()
    started_upper = bool(raw_stripped) and raw_stripped[0].isupper()
    s = clean_spoken_dialogue_for_minutes(text)
    opener_stripped = s.lower() != raw_stripped.lower()
    s = re.sub(
        r'\b(?:baiklah[\s,]+|ok(?:ay)?[\s,]+|jadi[\s,]+|sekarang[\s,]+)?mari(?:lah)?\s+kita\s+',
        '',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r'^(?:saya|kami|pihaknya)\s+(?:juga\s+)?(?:ingin|hendak|mahu|perlu)\s+mengingatkan\s+'
        r'(pasukan|semua(?:\s+(?:staf|kakitangan|ahli|pihak))?|staf|kakitangan|jabatan|bahagian|unit)\s+',
        lambda m: f"{m.group(1)[0].upper() + m.group(1)[1:]} diingatkan ",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r'^(?:saya|kami|pihaknya)\s+(?:juga\s+)?(?:ingin|hendak|mahu|perlu)\s+mengingatkan\s+(?:bahawa\s+)?',
        'Peringatan disampaikan ',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r'^(?:saya|kami|pihaknya)\s+(?:juga\s+)?(?:ingin|hendak|mahu)\s+(?:menekankan|menegaskan)\s+(?:bahawa\s+)?',
        'Ditekankan bahawa ',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r'^(?:saya|kami|pihaknya)\s+(?:juga\s+)?(?:ingin|hendak|mahu)\s+(?:memaklumkan|menyatakan|berkongsi|melaporkan)\s+(?:bahawa\s+)?',
        '',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r'^(?:saya|kami|pihaknya)\s+(?:juga\s+)?(?:ingin|hendak|mahu)\s+(?:mencadangkan|menyarankan)\s+(?:supaya\s+|agar\s+|bahawa\s+)?',
        'Dicadangkan agar ',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r'^(?:saya|kami|pihaknya)\s+(?:telah|sudah)\s+berbincang\s+dengan\s+',
        'Perbincangan telah diadakan dengan ',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r'\b(?:saya|kami|kita)\s+mendapati\s+(?:bahawa\s+)?', '', s, flags=re.IGNORECASE)
    s = re.sub(
        r'\bdan\s+(?:kami|kita)\s+sedang\s+mengkonfigurasi\s+([^.\n]+)',
        r'dan konfigurasi \1 sedang dijalankan',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r'\b(?:kami|kita)\s+sedang\s+', 'pihak syarikat sedang ', s, flags=re.IGNORECASE)
    s = re.sub(r'^kita\s+perlu\s+mengemas\s+kini\b', 'Keperluan mengemas kini', s, flags=re.IGNORECASE)
    s = re.sub(r'\bkita\s+perlu\s+', 'pihak syarikat perlu ', s, flags=re.IGNORECASE)
    s = re.sub(r'\bkita\s+(?:mesti|wajib|hendaklah)\s+mempunyai\b', 'pihak syarikat mesti mempunyai', s, flags=re.IGNORECASE)
    s = re.sub(
        r'^(?:saya|kami|kita)\s+boleh\s+bantu\s+((?:me|ber|di|ter|pe|ke)[a-z]{3,})\b',
        lambda m: f"Pasukan menawarkan untuk membantu {m.group(1).lower()}",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r'^bantu\s+((?:me|ber|di|ter|pe|ke)[a-z]{3,})\b',
        lambda m: f"Pasukan menawarkan untuk membantu {m.group(1).lower()}",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r'^(?:saya|kami|kita)\s+boleh\s+(?:menulis|menyediakan|sediakan|membina|membangunkan)\s+',
        'Penyediaan ',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r'^(?:kami|saya)\s+telah\s+menerima\s+([^.\n]+?)\s+dan\s+mendapati\s+',
        r'Penerimaan \1 mendapati ',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r'\b(artikel(?:\s+panduan)?|panduan|portal|laman(?:\s+web)?|perisian|aplikasi|alat|dokumen|produk|platform|modul|gerbang(?:\s+pembayaran)?(?:\s+serantau)?)\s+kita\b',
        r'\1 sedia ada',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r'\b(gudang(?:\s+utama)?|pejabat(?:\s+utama)?|cawangan|premis|tapak|kilang|pusat\s+data|ibu\s+pejabat|fasiliti|kemudahan|infrastruktur|rangkaian|'
        r'sistem(?:\s+[a-zA-Z]+){0,3}|pangkalan\s+data(?:\s+[a-zA-Z]+){0,2}|kawalan(?:\s+[a-zA-Z]+){0,2})\s+kita\b',
        r'\1 syarikat',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r'\b(pasukan|syarikat|organisasi|jabatan|operasi|agensi|bahagian|unit)\s+(?:kita|saya|kami)\b',
        r'\1',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r'\b(pasukan|syarikat|organisasi|jabatan|operasi|agensi|bahagian|unit)'
        r'((?:\s+(?!akan\b|telah\b|sudah\b|sedang\b|perlu\b|mesti\b|wajib\b|boleh\b|ingin\b|mahu\b|hendak\b|'
        r'mem[a-z]+\b|men[a-z]+\b|meng[a-z]+\b|meny[a-z]+\b|ber[a-z]+\b|di[a-z]+\b|ter[a-z]+\b|'
        r'yang\b|dan\b|atau\b|untuk\b|kepada\b|dengan\b|dari\b|daripada\b)[A-Za-z0-9&-]+){1,4})'
        r'\s+(?:kita|saya|kami)\b',
        r'\1\2',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r'\b(pelanggan|pengguna|klien|rakan\s+kongsi|vendor|pembekal|staf|kakitangan|pekerja)\s+kita\b',
        r'\1 syarikat',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r'\s+kita\s+untuk\b', ' bagi ', s, flags=re.IGNORECASE)
    s = re.sub(r'\bkita\s+boleh\s+kurangkan\b', 'Pengurangan', s, flags=re.IGNORECASE)
    s = re.sub(r'\bkita\s+kemas\s+kini\b', 'panduan dikemas kini', s, flags=re.IGNORECASE)
    s = re.sub(r'\b(?:kita|saya)\s+boleh\s+', '', s, flags=re.IGNORECASE)
    s = re.sub(
        r'\b(objektif|pelan|matlamat|sasaran|strategi|projek|inisiatif|perkhidmatan|bajet|belanjawan|kapasiti|prestasi|reputasi|jenama|pasaran|keuntungan|hasil)\s+kita\b',
        r'\1 syarikat',
        s,
        flags=re.IGNORECASE,
    )
    # Context-aware 'kita' normalization: never blindly map conversational 'kita' to 'syarikat'
    s = re.sub(r'\bkita\s+mulakan\b', 'pasukan memulakan', s, flags=re.IGNORECASE)
    s = re.sub(r'\bkita\s+(?:nak|mahu|hendak)\b', 'pasukan ingin', s, flags=re.IGNORECASE)
    s = re.sub(r'\bkita\s+(?:ber)?jumpa\b', 'pasukan akan berjumpa', s, flags=re.IGNORECASE)
    s = re.sub(
        r'\bkita\s+((?:juga\s+)?(?:merancang|menyasarkan|melancarkan|mempunyai|menggunakan|memerlukan|menerima|mencapai|mengekalkan|melaksanakan|menjalankan|menguatkuasakan)\b)',
        r'syarikat \1',
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r'\bkita\b', 'pasukan', s, flags=re.IGNORECASE)
    s = re.sub(r'\bpihak\s+kami\b', 'pasukan', s, flags=re.IGNORECASE)
    s = re.sub(r'\b(?:saya|kami)\b', 'pasukan', s, flags=re.IGNORECASE)
    s = re.sub(r'^pihaknya\b', 'Pasukan', s, flags=re.IGNORECASE)
    s = re.sub(
        r'^(sedang|telah|akan)\s+((?:me(?:m|n|ng|ny|l|r)?|ber)[a-z]{3,}|kemas\s+kini)\b',
        lambda m: f"Pasukan {m.group(1).lower()} {m.group(2).lower()}",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r'\s+', ' ', s).strip()
    if s and (started_upper or opener_stripped):
        s = s[0].upper() + s[1:]
    return s


def convert_to_third_person_minutes(text: str, chair_title: str = "Pengerusi") -> str:
    """Converts verbatim chairperson greeting into formal third-person executive minutes style."""
    if not text:
        return ""
    s = text.strip()
    s = clean_speaker_prefix(s)
    for _ in range(4):
        prev_s = s
        s = re.sub(
            r'^(?:(?:'
            r'ok(?:ey|ay)?|baik(?:lah)?|alright|so|jadi|'
            r'bismillah(?:irrahmanirrahim)?|'
            r'assalamualaikum(?:\s+warahmatullahi\s+wabarakatuh|\s+dan\s+(?:salam\s+sejahtera|selamat\s+(?:pagi|petang|tengah\s+hari|malam)))?|'
            r'salam\s+sejahtera|'
            r'selamat\s+(?:pagi|petang|tengah\s+hari|malam)|'
            r'good\s+(?:morning|afternoon|evening)|'
            r'hai|hello'
            r')(?:\s+(?:semua(?:\s+(?:warga\s+kerja|ahli(?:\s+mesyuarat)?|staf|kakitangan|rakan-rakan|hadirin))?|warga\s+kerja|guys|team|rakan-rakan|kawan-kawan|ahli\s+mesyuarat|tuan-tuan\s+dan\s+puan-puan))?[\s,.!]+)+',
            '',
            s,
            flags=re.IGNORECASE,
        ).strip()
        if s == prev_s:
            break

    sents_open = split_sentences(s)
    kept_open: List[str] = []
    for sent_o in sents_open:
        if sent_o.strip().endswith("?"):
            if kept_open:
                break
            continue
        sent_o = re.sub(
            r'[\s,]+(?:encik|puan|cik|tuan|dr\.?|prof\.?)?\s*[A-Z][a-zA-Z]{2,}[\s,]+(?:apa(?:kah)?|macam\s+mana|bagaimana(?:kah)?|boleh(?:kah)?|ada)\b[^.!?\n]*\??\s*$',
            '',
            sent_o,
            flags=re.IGNORECASE,
        ).strip()
        if sent_o:
            kept_open.append(sent_o)
    s = " ".join(kept_open).strip()

    if not s or len(s.split()) < 3:
        return f"{chair_title} memulakan mesyuarat dan mengalu-alukan kehadiran semua ahli."

    m_welcome = re.match(
        r'^(?:dan\s+)?selamat\s+datang\s+kepada\s+(.+?)\s+ke\s+(mesyuarat|sesi|bengkel)\s+(.+)$',
        s,
        re.IGNORECASE,
    )
    if m_welcome:
        guests = clean_common_bm_typos(m_welcome.group(1).strip())
        evt_type = m_welcome.group(2).strip().lower()
        evt_rest = clean_common_bm_typos(m_welcome.group(3).strip().rstrip('.'))
        return f"{chair_title} mengalu-alukan kehadiran {guests} ke {evt_type} {evt_rest}."

    if re.search(r'^terima\s+kasih\s+kerana\s+menyertai\s+', s, re.IGNORECASE):
        s = re.sub(r'^terima\s+kasih\s+kerana\s+menyertai\s+', f'{chair_title} mengalu-alukan kehadiran semua ahli ke ', s, flags=re.IGNORECASE)
    elif re.search(r'^terima\s+kasih\s+semua[\s.,]*', s, re.IGNORECASE):
        s = re.sub(r'^terima\s+kasih\s+semua[\s.,]*', f'{chair_title} merakamkan penghargaan dan ', s, flags=re.IGNORECASE)
    elif re.search(r'^tujuan\s+mesyuarat\s+(?:hari\s+ini\s+)?adalah\s+(?:untuk\s+)?', s, re.IGNORECASE):
        s = re.sub(r'^tujuan\s+mesyuarat\s+(?:hari\s+ini\s+)?adalah\s+(?:untuk\s+)?', f'{chair_title} memaklumkan bahawa tujuan utama mesyuarat adalah untuk ', s, flags=re.IGNORECASE)
    elif not s.lower().startswith('pengerusi'):
        s = f"{chair_title} memulakan mesyuarat dengan memaklumkan bahawa " + s[0].lower() + s[1:]

    s = clean_third_person_pronouns(s)
    s = clean_common_bm_typos(s)
    s = s.strip().rstrip('.,; ')
    if s:
        s = s[0].upper() + s[1:] + '.'
    return s


def strip_think_tags(raw: str) -> str:
    """Strips Qwen 3 <think>...</think> reasoning blocks (including unclosed trailing blocks) and trims whitespace."""
    if not raw or not isinstance(raw, str):
        return ""
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<think>.*$", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    return cleaned.strip()


def repair_truncated_json(raw: str) -> Dict[str, Any]:
    """Repairs truncated or fence-wrapped JSON strings caused by token limits or markdown formatting."""
    if not raw or not isinstance(raw, str):
        return {}
    if len(raw) > 50000:
        raw = raw[:50000]
    s = strip_think_tags(raw)
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*```$", "", s)
    s = s.strip()

    try:
        res = json.loads(s)
        if isinstance(res, dict):
            return res
        return {}
    except Exception:
        pass

    in_str = False
    escape = False
    last_good_pos = 0
    for i, ch in enumerate(s):
        if ch == '\\' and in_str:
            escape = not escape
        elif ch == '"' and not escape:
            in_str = not in_str
            if not in_str:
                last_good_pos = i
        else:
            escape = False

    if in_str:
        s += '"'

    s = re.sub(r'[,:\s]+$', '', s)

    open_brackets: List[str] = []
    in_str = False
    escape = False
    for ch in s:
        if ch == '\\' and in_str:
            escape = not escape
        elif ch == '"' and not escape:
            in_str = not in_str
        elif not in_str:
            if ch in '{[':
                open_brackets.append(ch)
            elif ch == '}' and open_brackets and open_brackets[-1] == '{':
                open_brackets.pop()
            elif ch == ']' and open_brackets and open_brackets[-1] == '[':
                open_brackets.pop()
        else:
            escape = False

    for b in reversed(open_brackets):
        if b == '{':
            s += '}'
        elif b == '[':
            s += ']'

    try:
        res = json.loads(s)
        if isinstance(res, dict):
            return res
        return {}
    except Exception:
        pass

    try:
        cut = s[:last_good_pos + 1]
        cut = re.sub(r'[,:\s]+$', '', cut)
        obs: List[str] = []
        for ch in cut:
            if ch in '{[':
                obs.append(ch)
            elif ch == '}' and obs and obs[-1] == '{':
                obs.pop()
            elif ch == ']' and obs and obs[-1] == '[':
                obs.pop()
        for b in reversed(obs):
            if b == '{':
                cut += '}'
            elif b == '[':
                cut += ']'
        res = json.loads(cut)
        if isinstance(res, dict):
            return res
        return {}
    except Exception:
        return {}
# >>> rust-anything: dialogue-pronouns-rs is on. `rust-anything disable ./rust/dialogue-pronouns-rs` removes this block.
def _rust_anything_dialogue_pronouns_rs():
    import importlib, os, sys
    mode = os.environ.get("RUST_ANYTHING_MODE")
    if mode == "old" or os.environ.get("RUST_ANYTHING_UNIT_DIALOGUE_PRONOUNS") == "original":
        return
    at = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "./rust/dialogue-pronouns-rs/python"))
    sys.path.insert(0, at)
    try:
        native = importlib.import_module("dialogue_pronouns_rs")
    except ImportError:
        if mode == "new":
            raise
        return
    finally:
        sys.path.remove(at)
    globals().update({name: getattr(native, name) for name in ["clean_speaker_prefix", "derive_title_from_transcript", "clean_spoken_dialogue_for_minutes", "clean_third_person_pronouns", "convert_to_third_person_minutes", "strip_think_tags", "repair_truncated_json"]})


_rust_anything_dialogue_pronouns_rs()
del _rust_anything_dialogue_pronouns_rs
# <<< rust-anything: dialogue-pronouns-rs
