//! The Rust port of `dialogue_pronouns.py`.
//!
//! 100% safe Rust (`#![forbid(unsafe_code)]`), reusing `minutes_core_rs::port` natively.

#![forbid(unsafe_code)]

use std::sync::LazyLock;

use fancy_regex::Regex as FancyRegex;
use plaud_shared::minutes_core as core;
use regex::{Captures, Regex};
use serde_json::{Map, Value};

type ReSlot = LazyLock<Result<Regex, regex::Error>>;
type FancySlot = LazyLock<Result<FancyRegex, String>>;

fn make_fre(pat: &str) -> Result<FancyRegex, String> {
    FancyRegex::new(pat).map_err(|e| format!("RuntimeError: {e}"))
}

fn re(slot: &'static ReSlot) -> Result<&'static Regex, String> {
    slot.as_ref().map_err(|e| format!("RuntimeError: {e}"))
}

fn fre(slot: &'static FancySlot) -> Result<&'static FancyRegex, String> {
    slot.as_ref().map_err(Clone::clone)
}

fn is_py_space(c: char) -> bool {
    c.is_whitespace() || matches!(c, '\u{001c}'..='\u{001f}')
}

fn py_strip(s: &str) -> &str {
    s.trim_matches(is_py_space)
}

fn py_split_ws(s: &str) -> Vec<&str> {
    s.split(is_py_space).filter(|p| !p.is_empty()).collect()
}

fn py_splitlines(s: &str) -> Vec<&str> {
    let mut out = Vec::new();
    let bytes = s.as_bytes();
    let mut start = 0usize;
    let mut i = 0usize;
    while i < bytes.len() {
        let Some(c) = s[i..].chars().next() else {
            break;
        };
        let len = c.len_utf8();
        if matches!(
            c,
            '\n' | '\r'
                | '\x0b'
                | '\x0c'
                | '\x1c'
                | '\x1d'
                | '\x1e'
                | '\u{0085}'
                | '\u{2028}'
                | '\u{2029}'
        ) {
            out.push(&s[start..i]);
            i += len;
            if c == '\r' && i < bytes.len() && bytes[i] == b'\n' {
                i += 1;
            }
            start = i;
        } else {
            i += len;
        }
    }
    if start < bytes.len() {
        out.push(&s[start..]);
    }
    out
}

fn collapse_ws(s: &str) -> String {
    static RE_WS: ReSlot = LazyLock::new(|| Regex::new(r"[\s\x1c-\x1f]+"));
    let Ok(r) = re(&RE_WS) else {
        return py_strip(s).to_string();
    };
    py_strip(&r.replace_all(s, " ")).to_string()
}

fn capitalize_first(s: &str) -> String {
    let mut chars = s.chars();
    match chars.next() {
        None => String::new(),
        Some(c) => {
            let mut out = String::with_capacity(s.len());
            out.extend(c.to_uppercase());
            out.push_str(chars.as_str());
            out
        }
    }
}

fn lower_first(s: &str) -> String {
    let mut chars = s.chars();
    match chars.next() {
        None => String::new(),
        Some(c) => {
            let mut out = String::with_capacity(s.len());
            out.extend(c.to_lowercase());
            out.push_str(chars.as_str());
            out
        }
    }
}

static DANGLING_HEADING_PREPS: &[&str] = &[
    "sepanjang",
    "dalam",
    "tempoh",
    "pada",
    "bagi",
    "untuk",
    "dengan",
    "kepada",
    "daripada",
    "dari",
    "di",
    "ke",
    "yang",
    "dan",
    "atau",
    "serta",
    "tentang",
    "mengenai",
    "berkenaan",
    "terhadap",
    "oleh",
    "seperti",
    "melalui",
    "secara",
    "antara",
    "tanpa",
    "selama",
];

/// Port of `clean_speaker_prefix` (`dialogue_pronouns.py:26`).
pub fn clean_speaker_prefix(text: String) -> Result<String, String> {
    if text.is_empty() {
        return Ok(String::new());
    }
    static RE_SPK: FancySlot = LazyLock::new(|| {
        make_fre(
            r"(?i)^(?:<v[^>]*>|(?!Ketetapan\b|Keputusan\b|Persetujuan\b|Sasaran\b|Cadangan\b|Nota\b|Perhatian\b|Status\b|Tahap\b|Fasa\b)[A-Z\u{0130}\u{0131}][a-zA-Z\u{0130}\u{0131}\s.'\-()&/]{1,65}:(?!\d{2}\b)\s*|[A-Z\u{0130}\u{0131}][a-zA-Z\u{0130}\u{0131}0-9\s.'\-]{1,35}\([^)]*(?:Manager|Director|Lead|Engineer|Designer|Architect|Strategist|Specialist|Partner|Counsel|Analyst|Marketing|Officer|Ketua|Pengarah|Pengurus|Jurutera|Pengerusi|Setiausaha)[^)]*\)\s+)",
        )
    });
    let replaced = fre(&RE_SPK)?.replace_all(&text, "");
    Ok(py_strip(&replaced).to_string())
}

/// Port of `derive_title_from_transcript` (`dialogue_pronouns.py:33`).
pub fn derive_title_from_transcript(transcript: String) -> Result<String, String> {
    static RE_VTT_STRIP: ReSlot =
        LazyLock::new(|| Regex::new(r"<[\s\x1c-\x1f]*v[\s\x1c-\x1f]+[^>]+>"));
    static RE_M1: FancySlot = LazyLock::new(|| {
        make_fre(
            r"(?i)\b(?:ke|menyertai|menghadiri|adakan|mengadakan|memulakan|membuka|dalam|untuk|bagi)\s+((?:mesyuarat|sesi|bengkel)\s+(?:[a-zA-Z0-9\s/&-]|(?<=\d)\.(?=\d))+?)(?=\s+(?:syarikat|kita|kami|untuk\s+(?:me|ber|di|ke|pe)|pada\s+(?:hari|pagi|petang|bulan|tahun|suku)|yang|membincangkan|berkenaan|hari\s+ini|pagi\s+ini|petang\s+ini)|\.(?!\d)|[,;?!]|$)",
        )
    });
    static RE_M2: FancySlot = LazyLock::new(|| {
        make_fre(
            r"(?i)\b(?:tujuan|agenda|objektif)\s+(?:mesyuarat|sesi)\s+(?:hari\s+ini\s+)?adalah\s+(?:untuk\s+)?(?:menyemak|membincangkan|membincang|menilai|membentangkan|menyelaraskan|merancang|meneliti|mengkaji|memantau)\s+((?:[^.!?\n]|\.(?=\d))+)",
        )
    });
    static RE_M2_DROP_ORG: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\b(?:kita|syarikat|kami)\b"));
    static RE_M2_DROP_LEAD: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)^(?:dapatan|isu|status|pelan)\s+"));
    static RE_M2_KW: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)^(?:mesyuarat|sesi|bengkel|semakan)\b"));
    static RE_M3: FancySlot = LazyLock::new(|| {
        make_fre(
            r"(?i)\b((?:mesyuarat|sesi|bengkel)\s+(?:[a-zA-Z0-9\s/&-]|(?<=\d)\.(?=\d)){6,150}?)(?=\s+(?:syarikat|kita|kami|hari\s+ini|pagi\s+ini|petang\s+ini|adalah|untuk\s+(?:me|ber|di|ke|pe)|yang)|\.(?!\d)|[,;?!]|$)",
        )
    });

    let turns = core::parse_transcript_turns(transcript.clone())?;
    let turn_utts: Vec<String> = turns
        .iter()
        .filter_map(|v| {
            v.as_object()
                .and_then(|o| o.get("$tuple"))
                .and_then(Value::as_array)
                .and_then(|a| a.get(1))
                .and_then(Value::as_str)
                .map(ToString::to_string)
        })
        .collect();

    let opening_text = if !turn_utts.is_empty() {
        turn_utts
            .iter()
            .take(3)
            .cloned()
            .collect::<Vec<_>>()
            .join(" ")
    } else {
        let strip_re = re(&RE_VTT_STRIP)?;
        let lines: Vec<String> = py_splitlines(&transcript)
            .into_iter()
            .filter(|l| {
                !py_strip(l).is_empty()
                    && !l.starts_with("WEBVTT")
                    && !l.starts_with("NOTE")
                    && !l.starts_with("00:")
            })
            .take(10)
            .map(|l| py_strip(&strip_re.replace_all(l, "")).to_string())
            .collect();
        lines.join(" ")
    };

    if let Some(m1) = fre(&RE_M1)?
        .captures(&opening_text)
        .map_err(|e| format!("RuntimeError: {e}"))?
    {
        let raw = m1.get(1).map(|m| m.as_str()).unwrap_or("");
        let mut t = collapse_ws(raw)
            .trim_end_matches([' ', ',', '.', ';', ':', '-'])
            .to_string();
        let words = py_split_ws(&t);
        if words.len() > 16 {
            let mut cut = 16usize;
            if (DANGLING_HEADING_PREPS.contains(&words[cut - 1].to_lowercase().as_str())
                || DANGLING_HEADING_PREPS.contains(&words[cut].to_lowercase().as_str()))
                && words.len() <= 18
            {
                cut = words.len();
            }
            t = core::trim_dangling_heading_tail(words[..cut].join(" "))?;
        }
        if py_split_ws(&t).len() >= 3 {
            return core::normalize_meeting_title_string(Some(t), false);
        }
    }

    if let Some(m2) = fre(&RE_M2)?
        .captures(&opening_text)
        .map_err(|e| format!("RuntimeError: {e}"))?
    {
        let raw = m2.get(1).map(|m| m.as_str()).unwrap_or("");
        let mut core_t = collapse_ws(raw)
            .trim_end_matches([' ', ',', '.', ';', ':', '-'])
            .to_string();
        core_t = re(&RE_M2_DROP_ORG)?.replace_all(&core_t, "").into_owned();
        core_t = collapse_ws(&core_t);
        core_t = py_strip(&re(&RE_M2_DROP_LEAD)?.replace(&core_t, "")).to_string();
        let words = py_split_ws(&core_t);
        if words.len() > 14 {
            let mut cut = 14usize;
            if (DANGLING_HEADING_PREPS.contains(&words[cut - 1].to_lowercase().as_str())
                || DANGLING_HEADING_PREPS.contains(&words[cut].to_lowercase().as_str()))
                && words.len() <= 16
            {
                cut = words.len();
            }
            core_t = core::trim_dangling_heading_tail(words[..cut].join(" "))?;
        }
        if py_split_ws(&core_t).len() >= 2 {
            if re(&RE_M2_KW)?.is_match(&core_t) {
                return core::normalize_meeting_title_string(Some(core_t), true);
            }
            return core::normalize_meeting_title_string(
                Some(format!("MESYUARAT SEMAKAN {core_t}")),
                false,
            );
        }
    }

    let first_utt = turn_utts
        .first()
        .map(String::as_str)
        .unwrap_or(opening_text.as_str());
    if let Some(m3) = fre(&RE_M3)?
        .captures(first_utt)
        .map_err(|e| format!("RuntimeError: {e}"))?
    {
        let raw = m3.get(1).map(|m| m.as_str()).unwrap_or("");
        let t3 = collapse_ws(raw)
            .trim_end_matches([' ', ',', '.', ';', ':', '-'])
            .to_string();
        if py_split_ws(&t3).len() >= 3 {
            return core::normalize_meeting_title_string(Some(t3), false);
        }
    }

    Ok(String::new())
}

/// Port of `clean_spoken_dialogue_for_minutes` (`dialogue_pronouns.py:101`).
pub fn clean_spoken_dialogue_for_minutes(text: String) -> Result<String, String> {
    if text.is_empty() {
        return Ok(String::new());
    }
    static RE_ACK1: FancySlot = LazyLock::new(|| {
        make_fre(
            r"(?i)^(?:(?:cadangan\s+yang\s+(?:(?:sangat|amat)\s+)?(?:bernas|bagus|baik|menarik|tepat)|nota\s+diambil|(?:sangat|amat)\s+(?:baik|bagus|membantu|jelas|menarik|tepat)|(?:saya\s+(?:amat\s+|sangat\s+)?)?setuju|selamat\s+(?:pagi|petang|tengah\s+hari|malam)|waalaikumussalam(?:\s+warahmatullahi\s+wabarakatuh)?|assalamualaikum(?:\s+warahmatullahi\s+wabarakatuh|\s+dan\s+salam\s+sejahtera)?|salam\s+sejahtera|good\s+(?:morning|afternoon|evening)|hai|hello|sekejap\s+ya|oh\s+(?:kalau\s+macam\s+tu|baik(?:lah)?|ya|okey|okay|macam\s+tu)|oh|soalan\s+yang\s+(?:(?:sangat|amat)\s+)?(?:baik|bagus|menarik|tepat)|ya\s+betul|aduh|alamak|wah|idea\s+mantap|mantap|good\s+job(?:\s+(?:everyone|all|team|semua))?|well\s+done(?:\s+(?:everyone|all|team|semua))?|thanks\s+(?:sebab|for)\s+(?:join(?:ing)?|coming|attending)|difahami|baik(?:lah)?|faham|betul|cemerlang|bagus|cantik|cun|noted|alright|terima\s+kasih)(?:\s+(?:tuan|puan|encik|cik|dr\.?|prof\.?(?:\s+madya(?:\s+dr\.?)?)?|ir\.?|ts\.?|hj\.?|hjh\.?|datuk|dato\'?|tan\s+sri|semua|guys|team)(?:\s+[A-Z][a-zA-Z.'\-]+){0,3}|\s+semua|\s+[A-Z][a-zA-Z]{2,20}(?!\.))?[\s.,!]+)+",
        )
    });
    static RE_ACK2: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:(?:boleh|ya|ok(?:ey|ay)?|tu)(?:\s+(?:tuan|puan|encik|cik|dr\.?|prof\.?(?:\s+madya(?:\s+dr\.?)?)?|ir\.?|ts\.?|hj\.?|hjh\.?|datuk|dato\'?|tan\s+sri|semua)(?:\s+[A-Z][a-zA-Z.'\-]+){0,3})?[.,!]+\s*)+",
        )
    });
    static RE_RHET: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:itu\s+satu\s+(?:risiko|isu|cabaran|perkara|langkah)\s+yang\s+perlu\s+[^.!\n]+[.!]\s*|idea\s+yang\s+(?:sangat\s+)?(?:bagus|baik|menarik)[^.!\n]*[.!]\s*)",
        )
    });
    static RE_ENUM: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:pertama|kedua|ketiga|keempat|kelima|seterusnya|selain\s+itu|sebaliknya|namun|secara\s+keseluruhan)[\s,]+",
        )
    });
    static RE_CAP: ReSlot = LazyLock::new(|| Regex::new(r"^([^A-Za-z]*)([a-z])"));
    static RE_SLANG_THANKS: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)\bthanks\s+(?:sebab|for)\s+(?:join(?:ing)?|coming|attending)\b[.,!\s]*")
    });
    static RE_SLANG_GOODJOB: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)\bgood\s+job(?:\s+(?:everyone|all|team|semua))?\b[.,!\s]*")
    });
    static RE_SLANG_JUGAK: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\bjugak\b"));
    static RE_SLANG_TAK: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\btak\s+([a-zA-Z]{3,})"));
    static RE_SLANG_NI: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\b(petang|pagi|malam|hari|minggu|bulan)\s+ni\b"));
    static RE_SLANG_TU: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(benda|isu|kes|perkara|projek|sistem|modul|bahagian|masa|minggu|bulan)\s+tu\b",
        )
    });
    static RE_SLANG_DAH: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\bdah\s+(boleh|siap|selesai|hantar|buat|ada|jalan|naik|masuk|settle|lulus|confirm)\b",
        )
    });
    static RE_SLANG_BUAT: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)\bbuat\s+(mesyuarat|sesi|bengkel|perbincangan|taklimat|semakan)\b")
    });
    static RE_SLANG_KAT: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\bkat\b"));
    static RE_SLANG_KAU: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\b(?:kau|kamu)\b"));
    static RE_SLANG_AKU: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\baku\b"));
    static RE_VOCATIVE_YA: FancySlot = LazyLock::new(|| {
        make_fre(
            r",?\s+ya\s+(?:(?:tuan|puan|encik|cik|dr\.?|ir\.?|ts\.?|hj\.?|hjh\.?|prof\.?|datuk|dato'?)\s+)?[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?(?=[.!?]?\s*$)",
        )
    });

    let orig_s = py_strip(&text);
    let mut s = orig_s.to_string();
    let r1 = fre(&RE_ACK1)?;
    let r2 = re(&RE_ACK2)?;
    let r3 = re(&RE_RHET)?;
    let r4 = re(&RE_ENUM)?;

    for _ in 0..3 {
        let prev = s.clone();
        s = py_strip(&r1.replace_all(&s, "")).to_string();
        s = py_strip(&r2.replace_all(&s, "")).to_string();
        s = py_strip(&r3.replace_all(&s, "")).to_string();
        s = py_strip(&r4.replace_all(&s, "")).to_string();
        if s == prev {
            break;
        }
    }
    s = re(&RE_SLANG_THANKS)?.replace_all(&s, "").into_owned();
    s = re(&RE_SLANG_GOODJOB)?.replace_all(&s, "").into_owned();
    s = re(&RE_SLANG_JUGAK)?.replace_all(&s, "juga").into_owned();
    s = re(&RE_SLANG_TAK)?.replace_all(&s, "tidak $1").into_owned();
    s = re(&RE_SLANG_NI)?.replace_all(&s, "$1 ini").into_owned();
    s = re(&RE_SLANG_TU)?.replace_all(&s, "$1 itu").into_owned();
    s = re(&RE_SLANG_DAH)?.replace_all(&s, "sudah $1").into_owned();
    s = re(&RE_SLANG_BUAT)?
        .replace_all(&s, "mengadakan $1")
        .into_owned();
    s = re(&RE_SLANG_KAT)?.replace_all(&s, "di").into_owned();
    s = re(&RE_SLANG_KAU)?.replace_all(&s, "pasukan").into_owned();
    s = re(&RE_SLANG_AKU)?.replace_all(&s, "pasukan").into_owned();
    s = fre(&RE_VOCATIVE_YA)?.replace_all(&s, "").into_owned();
    s = collapse_ws(&s);
    if !s.is_empty() && (s != orig_s || orig_s.chars().next().is_some_and(char::is_uppercase)) {
        s = re(&RE_CAP)?
            .replace(&s, |caps: &Captures<'_>| {
                let p1 = caps.get(1).map(|m| m.as_str()).unwrap_or("");
                let p2 = caps.get(2).map(|m| m.as_str()).unwrap_or("");
                format!("{p1}{}", p2.to_uppercase())
            })
            .into_owned();
    }
    Ok(s)
}

/// Port of `clean_third_person_pronouns` (`dialogue_pronouns.py:150`).
pub fn clean_third_person_pronouns(text: String) -> Result<String, String> {
    if text.is_empty() {
        return Ok(String::new());
    }
    static RE_MARI: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(?:baiklah[\s,]+|ok(?:ay)?[\s,]+|jadi[\s,]+|sekarang[\s,]+)?mari(?:lah)?\s+kita\s+",
        )
    });
    static RE_REMIND_TARGET: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:saya|kami|pihaknya)\s+(?:juga\s+)?(?:ingin|hendak|mahu|perlu)\s+mengingatkan\s+(pasukan|semua(?:\s+(?:staf|kakitangan|ahli|pihak))?|staf|kakitangan|jabatan|bahagian|unit)\s+",
        )
    });
    static RE_REMIND: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:saya|kami|pihaknya)\s+(?:juga\s+)?(?:ingin|hendak|mahu|perlu)\s+mengingatkan\s+(?:bahawa\s+)?",
        )
    });
    static RE_EMPH: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:saya|kami|pihaknya)\s+(?:juga\s+)?(?:ingin|hendak|mahu)\s+(?:menekankan|menegaskan)\s+(?:bahawa\s+)?",
        )
    });
    static RE_INFORM: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:saya|kami|pihaknya)\s+(?:juga\s+)?(?:ingin|hendak|mahu)\s+(?:memaklumkan|menyatakan|berkongsi|melaporkan)\s+(?:bahawa\s+)?",
        )
    });
    static RE_SUGGEST: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:saya|kami|pihaknya)\s+(?:juga\s+)?(?:ingin|hendak|mahu)\s+(?:mencadangkan|menyarankan)\s+(?:supaya\s+|agar\s+|bahawa\s+)?",
        )
    });
    static RE_DISCUSS: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)^(?:saya|kami|pihaknya)\s+(?:telah|sudah)\s+berbincang\s+dengan\s+")
    });
    static RE_FOUND: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\b(?:saya|kami|kita)\s+mendapati\s+(?:bahawa\s+)?"));
    static RE_CONFIG: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)\bdan\s+(?:kami|kita)\s+sedang\s+mengkonfigurasi\s+([^.\n]+)")
    });
    static RE_SEDANG: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\b(?:kami|kita)\s+sedang\s+"));
    static RE_NEED_UPD: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)^kita\s+perlu\s+mengemas\s+kini\b"));
    static RE_NEED: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\bkita\s+perlu\s+"));
    static RE_MUST: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\bkita\s+(?:mesti|wajib|hendaklah)\s+mempunyai\b"));
    static RE_BOLEH_BANTU: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:saya|kami|kita)\s+boleh\s+bantu\s+((?:me|ber|di|ter|pe|ke)[a-z]{3,})\b",
        )
    });
    static RE_BARE_BANTU: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)^bantu\s+((?:me|ber|di|ter|pe|ke)[a-z]{3,})\b"));
    static RE_HEADLESS_AUX: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(sedang|telah|akan)\s+((?:me(?:m|n|ng|ny|l|r)?|ber)[a-z]{3,}|kemas\s+kini)\b",
        )
    });
    static RE_PREP: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:saya|kami|kita)\s+boleh\s+(?:menulis|menyediakan|sediakan|membina|membangunkan)\s+",
        )
    });
    static RE_RECV: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)^(?:kami|saya)\s+telah\s+menerima\s+([^.\n]+?)\s+dan\s+mendapati\s+")
    });
    static RE_DIGITAL: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(artikel(?:\s+panduan)?|panduan|portal|laman(?:\s+web)?|perisian|aplikasi|alat|dokumen|produk|platform|modul|gerbang(?:\s+pembayaran)?(?:\s+serantau)?)\s+kita\b",
        )
    });
    static RE_ASSETS: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(gudang(?:\s+utama)?|pejabat(?:\s+utama)?|cawangan|premis|tapak|kilang|pusat\s+data|ibu\s+pejabat|fasiliti|kemudahan|infrastruktur|rangkaian|sistem(?:\s+[a-zA-Z]+){0,3}|pangkalan\s+data(?:\s+[a-zA-Z]+){0,2}|kawalan(?:\s+[a-zA-Z]+){0,2})\s+kita\b",
        )
    });
    static RE_ORG: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(pasukan|syarikat|organisasi|jabatan|operasi|agensi|bahagian|unit)\s+(?:kita|saya|kami)\b",
        )
    });
    static RE_ORG_MOD: FancySlot = LazyLock::new(|| {
        make_fre(
            r"(?i)\b(pasukan|syarikat|organisasi|jabatan|operasi|agensi|bahagian|unit)((?:\s+(?!akan\b|telah\b|sudah\b|sedang\b|perlu\b|mesti\b|wajib\b|boleh\b|ingin\b|mahu\b|hendak\b|mem[a-z]+\b|men[a-z]+\b|meng[a-z]+\b|meny[a-z]+\b|ber[a-z]+\b|di[a-z]+\b|ter[a-z]+\b|yang\b|dan\b|atau\b|untuk\b|kepada\b|dengan\b|dari\b|daripada\b)[A-Za-z0-9&-]+){1,4})\s+(?:kita|saya|kami)\b",
        )
    });
    static RE_PEOPLE: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(pelanggan|pengguna|klien|rakan\s+kongsi|vendor|pembekal|staf|kakitangan|pekerja)\s+kita\b",
        )
    });
    static RE_KITA_UNTUK: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\s+kita\s+untuk\b"));
    static RE_KITA_KURANG: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\bkita\s+boleh\s+kurangkan\b"));
    static RE_KITA_KEMAS: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\bkita\s+kemas\s+kini\b"));
    static RE_BOLEH: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\b(?:kita|saya)\s+boleh\s+"));
    static RE_STRAT: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(objektif|pelan|matlamat|sasaran|strategi|projek|inisiatif|perkhidmatan|bajet|belanjawan|kapasiti|prestasi|reputasi|jenama|pasaran|keuntungan|hasil)\s+kita\b",
        )
    });
    static RE_KITA_MULAKAN: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\bkita\s+mulakan\b"));
    static RE_KITA_NAK: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\bkita\s+(?:nak|mahu|hendak)\b"));
    static RE_KITA_JUMPA: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\bkita\s+(?:ber)?jumpa\b"));
    static RE_KITA_CORP_VERB: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\bkita\s+((?:juga\s+)?(?:merancang|menyasarkan|melancarkan|mempunyai|menggunakan|memerlukan|menerima|mencapai|mengekalkan|melaksanakan|menjalankan|menguatkuasakan)\b)",
        )
    });
    static RE_KITA: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\bkita\b"));
    static RE_PIHAK_KAMI: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\bpihak\s+kami\b"));
    static RE_SAYA_KAMI: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\b(?:saya|kami)\b"));
    static RE_PIHAKNYA: ReSlot = LazyLock::new(|| Regex::new(r"(?i)^pihaknya\b"));

    let raw_stripped = py_strip(&text);
    let started_upper = raw_stripped.chars().next().is_some_and(char::is_uppercase);
    let mut s = clean_spoken_dialogue_for_minutes(text.clone())?;
    let opener_stripped = s.to_lowercase() != raw_stripped.to_lowercase();

    s = re(&RE_MARI)?.replace_all(&s, "").into_owned();
    s = re(&RE_REMIND_TARGET)?
        .replace_all(&s, |caps: &Captures<'_>| {
            let target = caps.get(1).map(|m| m.as_str()).unwrap_or("");
            format!("{} diingatkan ", capitalize_first(target))
        })
        .into_owned();
    s = re(&RE_REMIND)?
        .replace_all(&s, "Peringatan disampaikan ")
        .into_owned();
    s = re(&RE_EMPH)?
        .replace_all(&s, "Ditekankan bahawa ")
        .into_owned();
    s = re(&RE_INFORM)?.replace_all(&s, "").into_owned();
    s = re(&RE_SUGGEST)?
        .replace_all(&s, "Dicadangkan agar ")
        .into_owned();
    s = re(&RE_DISCUSS)?
        .replace_all(&s, "Perbincangan telah diadakan dengan ")
        .into_owned();
    s = re(&RE_FOUND)?.replace_all(&s, "").into_owned();
    s = re(&RE_CONFIG)?
        .replace_all(&s, "dan konfigurasi $1 sedang dijalankan")
        .into_owned();
    s = re(&RE_SEDANG)?
        .replace_all(&s, "pihak syarikat sedang ")
        .into_owned();
    s = re(&RE_NEED_UPD)?
        .replace_all(&s, "Keperluan mengemas kini")
        .into_owned();
    s = re(&RE_NEED)?
        .replace_all(&s, "pihak syarikat perlu ")
        .into_owned();
    s = re(&RE_MUST)?
        .replace_all(&s, "pihak syarikat mesti mempunyai")
        .into_owned();
    s = re(&RE_BOLEH_BANTU)?
        .replace_all(&s, |caps: &Captures<'_>| {
            let v = caps.get(1).map(|m| m.as_str()).unwrap_or("").to_lowercase();
            format!("Pasukan menawarkan untuk membantu {v}")
        })
        .into_owned();
    s = re(&RE_BARE_BANTU)?
        .replace_all(&s, |caps: &Captures<'_>| {
            let v = caps.get(1).map(|m| m.as_str()).unwrap_or("").to_lowercase();
            format!("Pasukan menawarkan untuk membantu {v}")
        })
        .into_owned();
    s = re(&RE_PREP)?.replace_all(&s, "Penyediaan ").into_owned();
    s = re(&RE_RECV)?
        .replace_all(&s, "Penerimaan $1 mendapati ")
        .into_owned();
    s = re(&RE_DIGITAL)?
        .replace_all(&s, "$1 sedia ada")
        .into_owned();
    s = re(&RE_ASSETS)?.replace_all(&s, "$1 syarikat").into_owned();
    s = re(&RE_ORG)?.replace_all(&s, "$1").into_owned();
    s = fre(&RE_ORG_MOD)?.replace_all(&s, "$1$2").into_owned();
    s = re(&RE_PEOPLE)?.replace_all(&s, "$1 syarikat").into_owned();
    s = re(&RE_KITA_UNTUK)?.replace_all(&s, " bagi ").into_owned();
    s = re(&RE_KITA_KURANG)?
        .replace_all(&s, "Pengurangan")
        .into_owned();
    s = re(&RE_KITA_KEMAS)?
        .replace_all(&s, "panduan dikemas kini")
        .into_owned();
    s = re(&RE_BOLEH)?.replace_all(&s, "").into_owned();
    s = re(&RE_STRAT)?.replace_all(&s, "$1 syarikat").into_owned();
    s = re(&RE_KITA_MULAKAN)?
        .replace_all(&s, "pasukan memulakan")
        .into_owned();
    s = re(&RE_KITA_NAK)?
        .replace_all(&s, "pasukan ingin")
        .into_owned();
    s = re(&RE_KITA_JUMPA)?
        .replace_all(&s, "pasukan akan berjumpa")
        .into_owned();
    s = re(&RE_KITA_CORP_VERB)?
        .replace_all(&s, "syarikat $1")
        .into_owned();
    s = re(&RE_KITA)?.replace_all(&s, "pasukan").into_owned();
    s = re(&RE_PIHAK_KAMI)?.replace_all(&s, "pasukan").into_owned();
    s = re(&RE_SAYA_KAMI)?.replace_all(&s, "pasukan").into_owned();
    s = re(&RE_PIHAKNYA)?.replace_all(&s, "Pasukan").into_owned();
    s = re(&RE_HEADLESS_AUX)?
        .replace(&s, |caps: &Captures<'_>| {
            let aux = caps.get(1).map(|m| m.as_str()).unwrap_or("").to_lowercase();
            let verb = caps.get(2).map(|m| m.as_str()).unwrap_or("").to_lowercase();
            format!("Pasukan {aux} {verb}")
        })
        .into_owned();
    s = collapse_ws(&s);
    if !s.is_empty() && (started_upper || opener_stripped) {
        s = capitalize_first(&s);
    }
    Ok(s)
}

/// Port of `convert_to_third_person_minutes` (`dialogue_pronouns.py:279`).
pub fn convert_to_third_person_minutes(
    text: String,
    chair_title: String,
) -> Result<String, String> {
    if text.is_empty() {
        return Ok(String::new());
    }
    static RE_GREET: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:(?:ok(?:ey|ay)?|baik(?:lah)?|alright|so|jadi|bismillah(?:irrahmanirrahim)?|assalamualaikum(?:\s+warahmatullahi\s+wabarakatuh|\s+dan\s+salam\s+sejahtera)?|salam\s+sejahtera|selamat\s+(?:pagi|petang|tengah\s+hari|malam)|good\s+(?:morning|afternoon|evening)|hai|hello)(?:\s+(?:semua|guys|team|rakan-rakan|kawan-kawan|ahli\s+mesyuarat|tuan-tuan\s+dan\s+puan-puan))?[\s,.!]+)+",
        )
    });
    static RE_INLINE_Q: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)[\s,]+(?:encik|puan|cik|tuan|dr\.?|prof\.?)?\s*[A-Z][a-zA-Z]{2,}[\s,]+(?:apa(?:kah)?|macam\s+mana|bagaimana(?:kah)?|boleh(?:kah)?|ada)\b[^.!?\n]*\??\s*$",
        )
    });
    static RE_TK_JOIN: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)^terima\s+kasih\s+kerana\s+menyertai\s+"));
    static RE_TK_ALL: ReSlot = LazyLock::new(|| Regex::new(r"(?i)^terima\s+kasih\s+semua[\s.,]*"));
    static RE_TUJUAN: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)^tujuan\s+mesyuarat\s+(?:hari\s+ini\s+)?adalah\s+(?:untuk\s+)?")
    });

    let mut s = clean_speaker_prefix(py_strip(&text).to_string())?;
    let r_greet = re(&RE_GREET)?;
    for _ in 0..4 {
        let prev = s.clone();
        s = py_strip(&r_greet.replace_all(&s, "")).to_string();
        if s == prev {
            break;
        }
    }

    let sents_open = core::split_sentences(s)?;
    let r_inline_q = re(&RE_INLINE_Q)?;
    let mut kept_open = Vec::new();
    for sent_o in sents_open {
        if py_strip(&sent_o).ends_with('?') {
            if !kept_open.is_empty() {
                break;
            }
            continue;
        }
        let cleaned = py_strip(&r_inline_q.replace_all(&sent_o, "")).to_string();
        if !cleaned.is_empty() {
            kept_open.push(cleaned);
        }
    }
    s = py_strip(&kept_open.join(" ")).to_string();

    static RE_WELCOME: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:dan\s+)?selamat\s+datang\s+kepada\s+(.+?)\s+ke\s+(mesyuarat|sesi|bengkel)\s+(.+)$",
        )
    });

    if s.is_empty() || py_split_ws(&s).len() < 3 {
        return Ok(format!(
            "{chair_title} memulakan mesyuarat dan mengalu-alukan kehadiran semua ahli."
        ));
    }

    if let Some(m_wel) = re(&RE_WELCOME)?.captures(&s) {
        let guests = core::clean_common_bm_typos(
            py_strip(m_wel.get(1).map(|m| m.as_str()).unwrap_or("")).to_string(),
        )?;
        let evt_type = py_strip(m_wel.get(2).map(|m| m.as_str()).unwrap_or("")).to_lowercase();
        let evt_rest = core::clean_common_bm_typos(
            py_strip(m_wel.get(3).map(|m| m.as_str()).unwrap_or(""))
                .trim_end_matches('.')
                .to_string(),
        )?;
        return Ok(format!(
            "{chair_title} mengalu-alukan kehadiran {guests} ke {evt_type} {evt_rest}."
        ));
    }

    if re(&RE_TK_JOIN)?.is_match(&s) {
        let repl = format!("{chair_title} mengalu-alukan kehadiran semua ahli ke ");
        s = re(&RE_TK_JOIN)?
            .replace_all(&s, regex::NoExpand(&repl))
            .into_owned();
    } else if re(&RE_TK_ALL)?.is_match(&s) {
        let repl = format!("{chair_title} merakamkan penghargaan dan ");
        s = re(&RE_TK_ALL)?
            .replace_all(&s, regex::NoExpand(&repl))
            .into_owned();
    } else if re(&RE_TUJUAN)?.is_match(&s) {
        let repl = format!("{chair_title} memaklumkan bahawa tujuan utama mesyuarat adalah untuk ");
        s = re(&RE_TUJUAN)?
            .replace_all(&s, regex::NoExpand(&repl))
            .into_owned();
    } else if !s.to_lowercase().starts_with("pengerusi") {
        s = format!(
            "{chair_title} memulakan mesyuarat dengan memaklumkan bahawa {}",
            lower_first(&s)
        );
    }

    s = clean_third_person_pronouns(s)?;
    s = core::clean_common_bm_typos(s)?;
    s = py_strip(&s)
        .trim_end_matches(['.', ',', ';', ' '])
        .to_string();
    if !s.is_empty() {
        s = format!("{}.", capitalize_first(&s));
    }
    Ok(s)
}

fn parse_json_object(s: &str) -> Option<Value> {
    let val: Value = serde_json::from_str(s).ok()?;
    if val.is_object() { Some(val) } else { None }
}

/// Strips Qwen 3 `<think>...</think>` reasoning blocks (including unclosed trailing `<think>` blocks
/// caused by token truncation) and trims leading/trailing whitespace.
pub fn strip_think_tags(raw: String) -> Result<String, String> {
    if raw.is_empty() {
        return Ok(String::new());
    }
    static RE_THINK_BLOCK: ReSlot = LazyLock::new(|| Regex::new(r"(?is)<think>.*?</think>"));
    static RE_THINK_UNCLOSED: ReSlot = LazyLock::new(|| Regex::new(r"(?is)<think>.*$"));

    let cleaned = re(&RE_THINK_BLOCK)?.replace_all(&raw, "");
    let cleaned = re(&RE_THINK_UNCLOSED)?.replace_all(&cleaned, "");
    Ok(py_strip(&cleaned).to_string())
}

/// Port of `repair_truncated_json` (`dialogue_pronouns.py:341`).
pub fn repair_truncated_json(raw: String) -> Result<Value, String> {
    if raw.is_empty() {
        return Ok(Value::Object(Map::new()));
    }
    static RE_FENCE_START: ReSlot = LazyLock::new(|| Regex::new(r"(?i)^```(?:json)?\s*"));
    static RE_FENCE_END: ReSlot = LazyLock::new(|| Regex::new(r"\s*```$"));
    static RE_TAIL_PUNCT: ReSlot = LazyLock::new(|| Regex::new(r"[,:\s]+$"));

    let bounded: String = if raw.chars().count() > 50_000 {
        raw.chars().take(50_000).collect()
    } else {
        raw
    };
    let mut s = strip_think_tags(bounded)?;
    s = re(&RE_FENCE_START)?.replace(&s, "").into_owned();
    s = re(&RE_FENCE_END)?.replace(&s, "").into_owned();
    s = py_strip(&s).to_string();

    if let Some(obj) = parse_json_object(&s) {
        return Ok(obj);
    }

    let mut in_str = false;
    let mut escape = false;
    let mut last_good_end = 0usize;
    let mut has_any_char = false;
    for (byte_i, ch) in s.char_indices() {
        if !has_any_char {
            last_good_end = byte_i + ch.len_utf8();
            has_any_char = true;
        }
        if ch == '\\' && in_str {
            escape = !escape;
        } else if ch == '"' && !escape {
            in_str = !in_str;
            if !in_str {
                last_good_end = byte_i + ch.len_utf8();
            }
        } else {
            escape = false;
        }
    }

    if in_str {
        s.push('"');
    }

    let r_tail = re(&RE_TAIL_PUNCT)?;
    s = r_tail.replace(&s, "").into_owned();

    let mut open_brackets = Vec::new();
    in_str = false;
    escape = false;
    for ch in s.chars() {
        if ch == '\\' && in_str {
            escape = !escape;
        } else if ch == '"' && !escape {
            in_str = !in_str;
        } else if !in_str {
            if ch == '{' || ch == '[' {
                open_brackets.push(ch);
            } else if (ch == '}' && open_brackets.last() == Some(&'{'))
                || (ch == ']' && open_brackets.last() == Some(&'['))
            {
                open_brackets.pop();
            }
        } else {
            escape = false;
        }
    }

    for b in open_brackets.into_iter().rev() {
        if b == '{' {
            s.push('}');
        } else if b == '[' {
            s.push(']');
        }
    }

    if let Some(obj) = parse_json_object(&s) {
        return Ok(obj);
    }

    let cut_end = last_good_end.min(s.len());
    let mut cut = r_tail.replace(&s[..cut_end], "").into_owned();
    let mut obs = Vec::new();
    for ch in cut.chars() {
        if ch == '{' || ch == '[' {
            obs.push(ch);
        } else if (ch == '}' && obs.last() == Some(&'{')) || (ch == ']' && obs.last() == Some(&'['))
        {
            obs.pop();
        }
    }
    for b in obs.into_iter().rev() {
        if b == '{' {
            cut.push('}');
        } else if b == '[' {
            cut.push(']');
        }
    }

    Ok(parse_json_object(&cut).unwrap_or_else(|| Value::Object(Map::new())))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_clean_dialogue_and_pronouns() {
        assert_eq!(
            clean_spoken_dialogue_for_minutes("Difahami Tuan. Pertama, bajet telah siap.".into())
                .unwrap_or_default(),
            "Bajet telah siap."
        );
        assert_eq!(
            clean_third_person_pronouns(
                "Pasukan pentadbir IT saya sedang kemas kini sistem kita.".into()
            )
            .unwrap_or_default(),
            "Pasukan pentadbir IT sedang kemas kini sistem syarikat."
        );
    }

    #[test]
    fn test_strip_think_tags() {
        assert_eq!(
            strip_think_tags("<think>\nInternal reasoning\n</think>\n  {\"a\": 1}  ".into())
                .unwrap_or_default(),
            "{\"a\": 1}"
        );
        assert_eq!(
            strip_think_tags("<THINK>first</THINK> hello <think>second</think> world ".into())
                .unwrap_or_default(),
            "hello  world"
        );
        assert_eq!(
            strip_think_tags("  {\"ok\": true}\n<think>truncated reasoning...".into())
                .unwrap_or_default(),
            "{\"ok\": true}"
        );
        assert_eq!(
            strip_think_tags("  plain response  ".into()).unwrap_or_default(),
            "plain response"
        );
    }

    #[test]
    fn test_repair_json() {
        let v =
            repair_truncated_json("```json\n{\"a\": 1, \"b\": [1, 2".into()).unwrap_or(Value::Null);
        assert_eq!(v["a"], 1);
        let v2 = repair_truncated_json(
            "<think>Let me analyze the transcript.</think>\n```json\n{\"title\": \"Mesyuarat\"}\n```"
                .into(),
        )
        .unwrap_or(Value::Null);
        assert_eq!(v2["title"], "Mesyuarat");
    }

    #[test]
    fn test_derive_title_preserves_version_numbers() {
        // Direct title utterance (RE_M3)
        let t1 = derive_title_from_transcript(
            "Sesi semakan kesiapsiagaan rilis aplikasi mudah alih versi 3.2 bagi platform iOS dan Android."
                .into(),
        )
        .unwrap_or_default();
        assert_eq!(
            t1,
            "SESI SEMAKAN KESIAPSIAGAAN RILIS APLIKASI MUDAH ALIH VERSI 3.2 BAGI PLATFORM IOS DAN ANDROID"
        );

        // Opening welcome phrase (RE_M1)
        let t2 = derive_title_from_transcript(
            "Pengerusi: Selamat pagi semua, terima kasih kerana menyertai sesi semakan kesiapsiagaan rilis aplikasi mudah alih versi 3.2 bagi platform iOS dan Android."
                .into(),
        )
        .unwrap_or_default();
        assert_eq!(
            t2,
            "SESI SEMAKAN KESIAPSIAGAAN RILIS APLIKASI MUDAH ALIH VERSI 3.2 BAGI PLATFORM IOS DAN ANDROID"
        );

        // Purpose statement with decimal/version number (RE_M2)
        let t3 = derive_title_from_transcript(
            "Pengerusi: Tujuan mesyuarat hari ini adalah untuk menyemak kesiapsiagaan rilis aplikasi mudah alih versi 3.2 bagi platform iOS dan Android."
                .into(),
        )
        .unwrap_or_default();
        assert!(
            t3.contains("3.2"),
            "Expected version 3.2 in title, got: {t3}"
        );
        assert!(
            t3.contains("IOS DAN ANDROID"),
            "Expected full platform tail in title, got: {t3}"
        );

        // v1.5 version format
        let t4 = derive_title_from_transcript(
            "Mesyuarat pelancaran sistem v1.5 dan integrasi API.".into(),
        )
        .unwrap_or_default();
        assert_eq!(t4, "MESYUARAT PELANCARAN SISTEM V1.5 DAN INTEGRASI API");
    }

    #[test]
    fn test_headless_verb_subject_fix() {
        assert_eq!(
            clean_third_person_pronouns("Sedang membina glosari metrik rasmi.".into())
                .unwrap_or_default(),
            "Pasukan sedang membina glosari metrik rasmi."
        );
        assert_eq!(
            clean_third_person_pronouns("Telah menyediakan laporan kewangan suku ketiga.".into())
                .unwrap_or_default(),
            "Pasukan telah menyediakan laporan kewangan suku ketiga."
        );
        assert_eq!(
            clean_third_person_pronouns("Akan menyelaraskan jadual ujian bersama QA.".into())
                .unwrap_or_default(),
            "Pasukan akan menyelaraskan jadual ujian bersama QA."
        );
    }
}
