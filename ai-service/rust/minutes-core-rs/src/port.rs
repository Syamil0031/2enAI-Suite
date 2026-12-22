//! The Rust port of `minutes_core.py`.
//!
//! 100% safe Rust (`#![forbid(unsafe_code)]`) with zero `unwrap`/`expect`/`panic!` in runtime paths.
//! Verified against Python's `minutes_core.py` via `rust-anything diff` and `rust-anything gate`.

#![forbid(unsafe_code)]

use std::collections::{HashMap, HashSet};
use std::sync::LazyLock;

use fancy_regex::Regex as FancyRegex;
use regex::{Captures, Regex};
use serde_json::{Value, json};

type ReSlot = LazyLock<Result<Regex, regex::Error>>;
type FancySlot = LazyLock<Result<FancyRegex, String>>;
type TypoRule = (Regex, Option<&'static str>, &'static str);

fn make_fre(pat: &str) -> Result<FancyRegex, String> {
    FancyRegex::new(pat).map_err(|e| format!("RuntimeError: {e}"))
}

fn re(slot: &'static ReSlot) -> Result<&'static Regex, String> {
    slot.as_ref().map_err(|e| format!("RuntimeError: {e}"))
}

fn fre(slot: &'static FancySlot) -> Result<&'static FancyRegex, String> {
    slot.as_ref().map_err(Clone::clone)
}

/// Python-compatible whitespace predicate (includes ASCII control separators 0x1c..=0x1f).
fn is_py_space(c: char) -> bool {
    c.is_whitespace() || matches!(c, '\u{001c}'..='\u{001f}')
}

fn py_strip(s: &str) -> &str {
    s.trim_matches(is_py_space)
}

fn py_split_ws(s: &str) -> Vec<&str> {
    s.split(is_py_space).filter(|p| !p.is_empty()).collect()
}

/// Python-compatible `str.splitlines()` (splits on `\r\n`, `\n`, `\r`, `\x0b`, `\x0c`,
/// `\x1c`, `\x1d`, `\x1e`, `\x85`, `\u{2028}`, `\u{2029}`).
fn py_splitlines(s: &str) -> Vec<&str> {
    let mut out = Vec::new();
    let bytes = s.as_bytes();
    let mut start = 0usize;
    let mut i = 0usize;
    while i < bytes.len() {
        let ch = s[i..].chars().next();
        let Some(c) = ch else {
            break;
        };
        let len = c.len_utf8();
        let is_brk = matches!(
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
        );
        if is_brk {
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

/// Collapse runs of Python whitespace to a single ASCII space and strip ends.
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

/// Python-like `str.isupper()`: has at least one cased char and all cased chars are uppercase.
fn py_isupper(s: &str) -> bool {
    let mut has_cased = false;
    for c in s.chars() {
        if c.is_lowercase() {
            return false;
        }
        if c.is_uppercase() {
            has_cased = true;
        }
    }
    has_cased
}

fn case_preserve(word: &str, replacement: &str) -> String {
    if py_isupper(word) && word.chars().count() > 1 {
        replacement.to_uppercase()
    } else if word.chars().next().is_some_and(char::is_uppercase) {
        capitalize_first(replacement)
    } else {
        replacement.to_string()
    }
}

/// Port of `extract_explicit_speakers` (`minutes_core.py:12`).
pub fn extract_explicit_speakers(transcript: String) -> Result<Vec<String>, String> {
    static IGNORED: &[&str] = &[
        "webvtt",
        "note",
        "title",
        "date",
        "time",
        "agenda",
        "topic",
        "http",
        "https",
        "tarikh",
        "masa",
        "tempat",
        "fokus",
        "tajuk",
        "tindakan",
        "keputusan",
        "penutup",
        "transcript",
        "audio",
        "summary",
    ];
    static RE_COLON: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"^[\s\x1c-\x1f]*([A-Z][A-Za-z0-9.'\-\(\)&/]*(?:[\s\x1c-\x1f]+[A-Za-z0-9.'\-\(\)&/]+){0,15})[\s\x1c-\x1f]*:[\s\x1c-\x1f]+[^\s\x1c-\x1f]",
        )
    });
    static RE_VTT: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"<[\s\x1c-\x1f]*v(?:\.[\w\-]+)?[\s\x1c-\x1f]+([A-Z][A-Za-z0-9.'\-\(\)&/]*(?:[\s\x1c-\x1f]+[A-Za-z0-9.'\-\(\)&/]+){0,15})[\s\x1c-\x1f]*>",
        )
    });
    static RE_DIGIT_START: ReSlot = LazyLock::new(|| Regex::new(r"^\d"));

    let pat_colon = re(&RE_COLON)?;
    let pat_vtt = re(&RE_VTT)?;
    let pat_digit = re(&RE_DIGIT_START)?;

    let mut speakers = Vec::new();
    let mut seen_lower = HashSet::new();

    for line in py_splitlines(&transcript) {
        let cap = pat_colon.captures(line).or_else(|| pat_vtt.captures(line));
        let Some(m) = cap else {
            continue;
        };
        let Some(g1) = m.get(1) else {
            continue;
        };
        let candidate = collapse_ws(g1.as_str());
        let low = candidate.to_lowercase();
        let char_len = candidate.chars().count();
        if IGNORED.contains(&low.as_str()) || !(2..=120).contains(&char_len) {
            continue;
        }
        if pat_digit.is_match(&candidate) {
            continue;
        }
        if seen_lower.insert(low) {
            speakers.push(candidate);
        }
    }
    Ok(speakers)
}

/// Port of `parse_transcript_turns` (`minutes_core.py:42`).
pub fn parse_transcript_turns(transcript: String) -> Result<Vec<serde_json::Value>, String> {
    static RE_VTT_TURN: FancySlot = LazyLock::new(|| {
        make_fre(
            r"<[\s\x1c-\x1f]*v[\s\x1c-\x1f]+([^>]+)[\s\x1c-\x1f]*>([\s\S]*?)(?=(?:<[\s\x1c-\x1f]*v|\z))",
        )
    });
    static RE_TS: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"\d{2}:\d{2}:\d{2}\.\d{3}[\s\x1c-\x1f]*-->[\s\x1c-\x1f]*\d{2}:\d{2}:\d{2}\.\d{3}",
        )
    });
    static RE_COLON_TURN: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?m)^[\s\x1c-\x1f]*([A-Z][A-Za-z0-9.'\-\(\)&/]*(?:[\s\x1c-\x1f]+[A-Za-z0-9.'\-\(\)&/]+){0,15})[\s\x1c-\x1f]*:[\s\x1c-\x1f]*(.*)$",
        )
    });

    let turn_pat = fre(&RE_VTT_TURN)?;
    let ts_pat = re(&RE_TS)?;
    let colon_pat = re(&RE_COLON_TURN)?;

    let mut turns = Vec::new();
    for cap_res in turn_pat.captures_iter(&transcript) {
        let cap = cap_res.map_err(|e| format!("RuntimeError: {e}"))?;
        let spk = cap
            .get(1)
            .map(|m| py_strip(m.as_str()).to_string())
            .unwrap_or_default();
        let raw_utt = cap.get(2).map(|m| m.as_str()).unwrap_or_default();
        let utt_ws = collapse_ws(raw_utt);
        let utt = py_strip(&ts_pat.replace_all(&utt_ws, "")).to_string();
        turns.push(json!({"$tuple": [spk, utt]}));
    }

    if turns.is_empty() {
        // Match Python `re.MULTILINE` line semantics cleanly by scanning raw `\n`-delimited lines
        // while preserving `\s` matching across lines identical to Python's `re.MULTILINE`.
        for cap in colon_pat.captures_iter(&transcript) {
            let spk = cap
                .get(1)
                .map(|m| py_strip(m.as_str()).to_string())
                .unwrap_or_default();
            let utt = cap
                .get(2)
                .map(|m| py_strip(m.as_str()).to_string())
                .unwrap_or_default();
            turns.push(json!({"$tuple": [spk, utt]}));
        }
    }
    Ok(turns)
}

/// Port of `mask_non_deadline_temporal_tokens` (`minutes_core.py:90`).
pub fn mask_non_deadline_temporal_tokens(text: String) -> Result<String, String> {
    if text.is_empty() {
        return Ok(String::new());
    }
    static RE_DAY: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(?:syif(?:\s+rintis)?|projek\s+rintis|rintis|sokongan(?:\s+sembang\s+langsung)?|cuti\s+gantian|giliran(?:\s+syif(?:\s+rintis)?)?|bertugas(?:\s+pada)?)\s+(?:pada\s+)?(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)(?:\s+atau\s+(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|sabtu|ahad))?\b",
        )
    });
    static RE_STATUS: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(?:setakat\s+(?:hari|pagi|petang|malam)\s+ini|setakat\s+ini|selamat\s+(?:pagi|petang|tengah\s+hari|malam)|hari\s+ini\s+(?:kita|saya|kami)|mesyuarat\s+hari\s+ini|sesi\s+hari\s+ini|tujuan\s+mesyuarat\s+(?:hari\s+ini\s+)?adalah|(?:tugasan|pelan\s+tindakan|langkah\s+seterusnya|tindakan\s+susulan)\s+minggu\s+ini|sasaran\s+utama\s+(?:kita\s+)?bulan\s+ini|pagi\s+tadi|petang\s+tadi|malam\s+tadi|\btadi\b|minggu\s+(?:lepas|lalu)|bulan\s+(?:lepas|lalu)|tahun\s+(?:lepas|lalu)|sebelum\s+ini)\b",
        )
    });

    let r1 = re(&RE_DAY)?;
    let r2 = re(&RE_STATUS)?;
    let step1 = r1.replace_all(&text, " ");
    let step2 = r2.replace_all(&step1, " ");
    Ok(step2.into_owned())
}

/// Port of `clean_common_bm_typos` (`minutes_core.py:138`).
pub fn clean_common_bm_typos(mut text: String) -> Result<String, String> {
    static RULES: LazyLock<Result<Vec<TypoRule>, regex::Error>> = LazyLock::new(|| {
        let specs: &[(&str, Option<&str>, &str)] = &[
            (r"(?i)\bmenyehatkan\s+pasti\b", None, "menyahkenal pasti"),
            (r"(?i)\bmelengkapui\b", None, "melengkapkan"),
            (r"(?i)\bhari\s+sabat\b", Some("hari Sabtu"), ""),
            (r"(?i)\bgiliran\s+syaf\b", None, "giliran syif"),
            (r"(?i)\bsumber\s+daya\b", None, "sumber"),
            (r"(?i)\bpenuuan\b", None, "penuaan"),
            (r"(?i)\bperbandian\b", None, "perbandingan"),
            (r"(?i)\bdaripadan\b", None, "daripada"),
            (
                r"(?i)\btemplat\s+pelaporan\s+insiden\s+kepada\s+72\s+jam\b",
                None,
                "templat pelaporan insiden 72 jam",
            ),
            (r"(?i)\bsasiran\b", None, "sasaran"),
            (r"(?i)\brintes\b", None, "rintis"),
            (r"(?i)\bkesilanan\b", None, "kesilapan"),
            (r"(?i)\bpengebilangan\b", None, "pengebilan"),
            (r"(?i)\bpembina\s+membuat\b", None, "membina"),
            (r"(?i)\bmenentukannya\b", None, "menentukan"),
            (r"(?i)\bsibiran\b", None, "siber"),
            (r"(?i)\bsibar\b", None, "siber"),
            (r"(?i)\bmulau\b", None, "mulai"),
            (r"(?i)\bkebutuhan\b", None, "keperluan"),
            (r"(?i)\bpemintaan\b", None, "permintaan"),
            (r"(?i)\bpembungkasan\b", None, "pembungkusan"),
            (r"(?i)\bmenguatkuasak\b", None, "menguatkuasakan"),
            (r"(?i)\bmengmuktamadkan\b", None, "memuktamadkan"),
            (r"(?i)\bmemulai\b", None, "memulakan"),
            (r"(?i)\buntuk\s+menyebabkan\b", None, "supaya"),
            (r"(?i)^pengemas\s+kini\b", None, "pengemaskinian"),
            (r"(?i)\bdilaksana\b", None, "dilaksanakan"),
            (r"(?i)\bdikirimkan\b", None, "dihantarkan"),
            (r"(?i)\bdikirim\b", None, "dihantar"),
            (r"(?i)\bminat\s+mesyuarat\b", None, "minit mesyuarat"),
            (r"(?i)\bresmi\b", None, "rasmi"),
            (r"(?i)\bkebijakan\b", None, "dasar"),
            (r"(?i)\btata\s+letak\b", None, "susun atur"),
            (r"(?i)\bdisederhanakan\b", None, "dipermudah"),
            (r"(?i)\bmenyederhanakan\b", None, "mempermudah"),
            (r"(?i)\bdiperkirakan\b", None, "dijangkakan"),
            (r"(?i)\bmengperbetulkan\b", None, "memperbetulkan"),
            (r"(?i)\bsedikan\b", None, "sediakan"),
            (r"(?i)\bdimahami\b", None, "difahami"),
            (r"(?i)\bdipuktamadkan\b", None, "dimuktamadkan"),
        ];
        let mut out = Vec::with_capacity(specs.len());
        for &(pat, literal, cp) in specs {
            out.push((Regex::new(pat)?, literal, cp));
        }
        Ok(out)
    });
    static RE_ACRONYM: ReSlot =
        LazyLock::new(|| Regex::new(r"\b([A-Z]{2,6})[\s\x1c-\x1f]*\([A-Za-z\s\x1c-\x1f]{3,35}\)"));
    static RE_DOUBLE_VERB: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\bmengongsikan\s+((?:menyediakan|menyiapkan|menghantar|menyerahkan|melengkapkan|mengemas\s+kini|memuktamadkan|melaksanakan|menjalankan|menerbitkan|mengedarkan)\b)",
        )
    });
    static RE_KESETUJUAN: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\bkesetujuan\b"));
    static RE_PUKUL_CLOCK: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\b(pukul)(\s+\d{1,2}(?:[.:]\d{2})?\b)"));

    static RE_LATEX_INLINE: FancySlot = LazyLock::new(|| {
        make_fre(r"\\?\${1,2}\s*(?!\d+(?:[.,]\d+)?(?:\s|$))([^$\n]{1,60}?)\s*\\?\${1,2}")
    });
    static RE_LATEX_PAREN: ReSlot = LazyLock::new(|| Regex::new(r"\\\(\s*([^()\n]{1,40}?)\s*\\\)"));
    if text.contains('$') || text.contains(r"\(") {
        let r_inline = fre(&RE_LATEX_INLINE)?;
        text = r_inline
            .replace_all(&text, |caps: &fancy_regex::Captures<'_>| {
                caps.get(1)
                    .map(|m| py_strip(m.as_str()).replace(r"\%", "%"))
                    .unwrap_or_default()
            })
            .into_owned();
        text = re(&RE_LATEX_PAREN)?
            .replace_all(&text, |caps: &Captures<'_>| {
                caps.get(1)
                    .map(|m| py_strip(m.as_str()).replace(r"\%", "%"))
                    .unwrap_or_default()
            })
            .into_owned();
    }
    let rules = RULES.as_ref().map_err(|e| format!("RuntimeError: {e}"))?;
    for (pat, literal, cp) in rules {
        if let Some(lit) = literal {
            text = pat.replace_all(&text, *lit).into_owned();
        } else {
            let target = *cp;
            text = pat
                .replace_all(&text, |caps: &Captures<'_>| {
                    let matched = caps.get(0).map(|m| m.as_str()).unwrap_or_default();
                    case_preserve(matched, target)
                })
                .into_owned();
        }
    }
    text = re(&RE_KESETUJUAN)?
        .replace_all(&text, |caps: &Captures<'_>| {
            let matched = caps.get(0).map(|m| m.as_str()).unwrap_or_default();
            if matched.chars().next().is_some_and(char::is_uppercase) {
                "Persetujuan"
            } else {
                "persetujuan"
            }
        })
        .into_owned();
    text = re(&RE_DOUBLE_VERB)?
        .replace_all(&text, |caps: &Captures<'_>| {
            let matched = caps.get(0).map(|m| m.as_str()).unwrap_or_default();
            let second = caps.get(1).map(|m| m.as_str()).unwrap_or_default();
            case_preserve(matched, second)
        })
        .into_owned();
    text = re(&RE_PUKUL_CLOCK)?
        .replace_all(&text, |caps: &Captures<'_>| {
            let word = caps.get(1).map(|m| m.as_str()).unwrap_or_default();
            let tail = caps.get(2).map(|m| m.as_str()).unwrap_or_default();
            format!("{}{}", case_preserve(word, "jam"), tail)
        })
        .into_owned();
    let acr = re(&RE_ACRONYM)?;
    text = acr.replace_all(&text, "$1").into_owned();
    Ok(text)
}

/// Port of `format_deadline_text` (`minutes_core.py:145`).
pub fn format_deadline_text(dl: String) -> Result<String, String> {
    if dl.is_empty() {
        return Ok(String::new());
    }
    static RE_JUMAT: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\bjumat\b"));
    static RE_JUGA: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\bjuga\b"));
    static RE_SAKSIRAN: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\b(?:hari\s+)?saksiran\b"));
    static RE_CAL: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(\d{1,2})\s+(januari|februari|mac|april|mei|jun|julai|ogos|september|oktober|november|disember)(?:\s+(\d{4}))?\b",
        )
    });
    static RE_REL_LAG: ReSlot = LazyLock::new(|| {
        Regex::new(r"\b((?:\d+|satu|dua|tiga|empat|lima|enam)\s+(?:hari|minggu|bulan)\s+lagi)\b")
    });
    static RE_SEJURUS: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)\b((?:sejurus|selepas)\s+[^.,;\n]{3,40}?\s+(?:selesai|siap|tamat))\b")
    });
    static RE_SEBELUM_PREFIX: ReSlot = LazyLock::new(|| Regex::new(r"(?i)^sebelum\s+(?:hari\s+)?"));
    static RE_WEEKDAY: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\b(?:isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)\b"));
    static RE_WEEKDAY_PREFIX: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)^(?:selewat-lewatnya|menjelang|pada|sebelum|by)\s+(?:hari\s+)?")
    });
    static RE_HARI_PREFIX: ReSlot = LazyLock::new(|| Regex::new(r"(?i)^hari\s+"));
    static RE_DAYS: LazyLock<Result<Vec<(&'static str, Regex)>, regex::Error>> =
        LazyLock::new(|| {
            let days = [
                "Isnin", "Selasa", "Rabu", "Khamis", "Jumaat", "Sabtu", "Ahad",
            ];
            days.iter()
                .map(|&d| Ok((d, Regex::new(&format!(r"(?i)\b{d}\b"))?)))
                .collect()
        });
    static RE_LUSA: ReSlot = LazyLock::new(|| Regex::new(r"\blusa\b"));
    static RE_ESOK: ReSlot = LazyLock::new(|| Regex::new(r"\besok\b"));
    static RE_MY_CLK_CHECK: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"\b(?:jam|pukul)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam)\b",
        )
    });
    static RE_MY_CLK: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b((?:jam|pukul)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam))(?:\s+(hari\s+ini|ini))?\b",
        )
    });
    static RE_BARE_CLK_CHECK: ReSlot = LazyLock::new(|| {
        Regex::new(r"\b\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam)\b")
    });
    static RE_BARE_CLK: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(?:(sebelum|menjelang|selewat-lewatnya|pada)\s+)?(\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam))(?:\s+(hari\s+ini|ini))?\b",
        )
    });
    static RE_EN_CLK_CHECK: ReSlot =
        LazyLock::new(|| Regex::new(r"\b\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)\b"));
    static RE_EN_CLK: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\b(\d{1,2}(?::\d{2})?)\s*(a\.?m\.?|p\.?m\.?)\b"));

    let mut s = py_strip(&dl).to_string();
    s = re(&RE_JUMAT)?.replace_all(&s, "Jumaat").into_owned();
    s = py_strip(&re(&RE_JUGA)?.replace_all(&s, "")).to_string();
    s = py_strip(&re(&RE_SAKSIRAN)?.replace_all(&s, "")).to_string();
    let low = s.to_lowercase();

    let fixed_phrases = [
        (
            "minggu pertama bulan hadapan",
            "Minggu pertama bulan hadapan",
        ),
        ("minggu pertama bulan depan", "Minggu pertama bulan hadapan"),
        ("akhir bulan hadapan", "Akhir bulan hadapan"),
        ("akhir bulan depan", "Akhir bulan hadapan"),
        ("akhir bulan ini", "Akhir bulan ini"),
        ("hujung bulan hadapan", "Hujung bulan hadapan"),
        ("hujung bulan depan", "Hujung bulan depan"),
        ("hujung bulan ini", "Hujung bulan ini"),
        ("hujung minggu hadapan", "Hujung minggu hadapan"),
        ("hujung minggu depan", "Hujung minggu depan"),
        ("hujung minggu ini", "Hujung minggu ini"),
        ("hujung minggu ni", "Hujung minggu ini"),
        ("akhir bulan", "Akhir bulan"),
        ("hujung bulan", "Hujung bulan"),
        ("hujung minggu", "Hujung minggu"),
    ];
    for (needle, res) in fixed_phrases {
        if low.contains(needle) {
            return Ok(res.to_string());
        }
    }

    if let Some(m_cal) = re(&RE_CAL)?.captures(&s) {
        let day_num = m_cal.get(1).map(|m| m.as_str()).unwrap_or("");
        let mon_raw = m_cal.get(2).map(|m| m.as_str()).unwrap_or("");
        let mon_cap = capitalize_first(&mon_raw.to_lowercase());
        let yr_part = m_cal
            .get(3)
            .map(|m| format!(" {}", m.as_str()))
            .unwrap_or_default();
        return Ok(format!("{day_num} {mon_cap}{yr_part}"));
    }
    if let Some(m_rel) = re(&RE_REL_LAG)?.captures(&low) {
        let rel_s = py_strip(m_rel.get(1).map(|m| m.as_str()).unwrap_or(""));
        return Ok(capitalize_first(rel_s));
    }
    if let Some(m_sej) = re(&RE_SEJURUS)?.captures(&s) {
        let sej_s = collapse_ws(m_sej.get(1).map(|m| m.as_str()).unwrap_or(""));
        return Ok(capitalize_first(&sej_s));
    }

    if re(&RE_WEEKDAY)?.is_match(&s) {
        if re(&RE_SEBELUM_PREFIX)?.is_match(&s) {
            s = re(&RE_SEBELUM_PREFIX)?.replace(&s, "Sebelum ").into_owned();
        } else {
            s = re(&RE_WEEKDAY_PREFIX)?.replace(&s, "Hari ").into_owned();
            s = re(&RE_HARI_PREFIX)?.replace(&s, "Hari ").into_owned();
            if !s.to_lowercase().starts_with("hari ") {
                s = format!("Hari {s}");
            }
        }
        let day_res = RE_DAYS.as_ref().map_err(|e| format!("RuntimeError: {e}"))?;
        for (d_name, d_re) in day_res {
            s = d_re.replace_all(&s, *d_name).into_owned();
        }
    } else if low.contains("minggu hadapan") {
        s = "Minggu hadapan".to_string();
    } else if low.contains("minggu depan") {
        s = "Minggu depan".to_string();
    } else if low.contains("bulan hadapan") {
        s = "Bulan hadapan".to_string();
    } else if low.contains("bulan depan") {
        s = "Bulan depan".to_string();
    } else if re(&RE_LUSA)?.is_match(&low) {
        s = if low.contains("pagi") {
            "Lusa pagi"
        } else if low.contains("tengah hari") {
            "Lusa tengah hari"
        } else if low.contains("petang") {
            "Lusa petang"
        } else {
            "Lusa"
        }
        .to_string();
    } else if re(&RE_ESOK)?.is_match(&low) {
        s = if low.contains("pagi") {
            "Esok pagi"
        } else if low.contains("tengah hari") {
            "Esok tengah hari"
        } else if low.contains("petang") {
            "Esok petang"
        } else {
            "Esok"
        }
        .to_string();
    } else if re(&RE_MY_CLK_CHECK)?.is_match(&low) {
        if let Some(m) = re(&RE_MY_CLK)?.captures(&s) {
            let clk_part = lower_first(&collapse_ws(m.get(1).map(|x| x.as_str()).unwrap_or("")));
            let tail_part = py_strip(m.get(2).map(|x| x.as_str()).unwrap_or("")).to_lowercase();
            if tail_part == "hari ini" || low.contains("hari ini") {
                s = format!("Hari ini, {clk_part}");
            } else if tail_part == "ini" {
                s = format!("{} ini", capitalize_first(&clk_part));
            } else {
                s = capitalize_first(&clk_part);
            }
        }
    } else if re(&RE_BARE_CLK_CHECK)?.is_match(&low) {
        if let Some(m) = re(&RE_BARE_CLK)?.captures(&s) {
            let prep = py_strip(m.get(1).map(|x| x.as_str()).unwrap_or("")).to_lowercase();
            let clk_num = collapse_ws(m.get(2).map(|x| x.as_str()).unwrap_or("")).to_lowercase();
            let tail_part = py_strip(m.get(3).map(|x| x.as_str()).unwrap_or("")).to_lowercase();
            let suf = if tail_part == "ini" { " ini" } else { "" };
            if tail_part == "hari ini" || low.contains("hari ini") {
                s = format!("Hari ini, jam {clk_num}");
            } else if prep == "sebelum" {
                s = format!("Sebelum {clk_num}{suf}");
            } else {
                s = format!("Jam {clk_num}{suf}");
            }
        }
    } else if re(&RE_EN_CLK_CHECK)?.is_match(&low) {
        if let Some(m) = re(&RE_EN_CLK)?.captures(&s) {
            let num = m.get(1).map(|x| x.as_str()).unwrap_or("");
            let ampm = m
                .get(2)
                .map(|x| x.as_str().replace('.', "").to_uppercase())
                .unwrap_or_default();
            s = format!("{num} {ampm}");
            if low.contains("hari ini") {
                s = format!("Hari ini, {s}");
            }
        }
    } else if low.contains("petang ini") {
        s = "Petang ini".to_string();
    } else if low.contains("malam ini") {
        s = "Malam ini".to_string();
    } else if low.contains("tengah hari ini") {
        s = "Tengah hari ini".to_string();
    } else if low.contains("hari ini") {
        s = "Hari ini".to_string();
    } else if low.contains("minggu ini") {
        s = "Minggu ini".to_string();
    } else if low.contains("bulan ini") {
        s = "Bulan ini".to_string();
    } else if low.contains("next week") {
        s = "Next week".to_string();
    } else if low.contains("next month") {
        s = "Next month".to_string();
    } else if low.contains("tomorrow") {
        s = "Tomorrow".to_string();
    } else if low.contains("end of the week") || low.contains("end of week") {
        s = "End of week".to_string();
    } else if low.contains("end of the month") || low.contains("end of month") {
        s = "End of month".to_string();
    }

    Ok(collapse_ws(&s))
}

/// Port of `normalize_duration_words` (`minutes_core.py:264`).
pub fn normalize_duration_words(text: String, transcript_lower: String) -> Result<String, String> {
    static RE_DIGITS: ReSlot = LazyLock::new(|| Regex::new(r"\b(\d+)\s*minit\b"));
    static NUM_MAP: &[(&str, i64)] = &[
        ("dua puluh empat", 24),
        ("dua puluh lima", 25),
        ("dua puluh satu", 21),
        ("dua puluh tiga", 23),
        ("empat puluh lima", 45),
        ("sembilan belas", 19),
        ("dua puluh dua", 22),
        ("empat puluh", 40),
        ("empat belas", 14),
        ("lapan belas", 18),
        ("tujuh belas", 17),
        ("enam puluh", 60),
        ("lima belas", 15),
        ("tiga belas", 13),
        ("tiga puluh", 30),
        ("enam belas", 16),
        ("dua belas", 12),
        ("dua puluh", 20),
        ("sembilan", 9),
        ("sepuluh", 10),
        ("sebelas", 11),
        ("empat", 4),
        ("lapan", 8),
        ("tujuh", 7),
        ("enam", 6),
        ("lima", 5),
        ("satu", 1),
        ("tiga", 3),
        ("dua", 2),
    ];
    static RE_JAM: ReSlot = LazyLock::new(|| {
        let alt = NUM_MAP
            .iter()
            .map(|(k, _)| regex::escape(k))
            .collect::<Vec<_>>()
            .join("|");
        Regex::new(&format!(r"(?i)\b({alt})\s+jam\s+({alt})\s+minit\b"))
    });
    static RE_MIN: ReSlot = LazyLock::new(|| {
        let alt = NUM_MAP
            .iter()
            .map(|(k, _)| regex::escape(k))
            .collect::<Vec<_>>()
            .join("|");
        Regex::new(&format!(r"(?i)\b({alt})\s+minit\b"))
    });

    let lookup = |s: &str| -> i64 {
        let low = s.to_lowercase();
        NUM_MAP
            .iter()
            .find(|(k, _)| *k == low)
            .map(|(_, v)| *v)
            .unwrap_or(0)
    };

    let digit_durations: HashSet<String> = re(&RE_DIGITS)?
        .captures_iter(&transcript_lower)
        .filter_map(|c| c.get(1).map(|m| m.as_str().to_string()))
        .collect();
    if digit_durations.is_empty() {
        return Ok(text);
    }

    let step1 = re(&RE_JAM)?.replace_all(&text, |caps: &Captures<'_>| {
        let h = caps.get(1).map(|m| lookup(m.as_str())).unwrap_or(0);
        let mn = caps.get(2).map(|m| lookup(m.as_str())).unwrap_or(0);
        let total = (h * 60 + mn).to_string();
        if digit_durations.contains(&total) {
            format!("{total} minit")
        } else {
            caps.get(0).map(|m| m.as_str()).unwrap_or("").to_string()
        }
    });

    let step2 = re(&RE_MIN)?.replace_all(&step1, |caps: &Captures<'_>| {
        let val = caps
            .get(1)
            .map(|m| lookup(m.as_str()))
            .unwrap_or(0)
            .to_string();
        if digit_durations.contains(&val) {
            format!("{val} minit")
        } else {
            caps.get(0).map(|m| m.as_str()).unwrap_or("").to_string()
        }
    });

    Ok(step2.into_owned())
}

/// Port of `collapse_consecutive_duplicate_words` (`minutes_core.py:304`).
pub fn collapse_consecutive_duplicate_words(text: String) -> Result<String, String> {
    if text.is_empty() {
        return Ok(String::new());
    }
    fn is_py_word_char(c: char) -> bool {
        c.is_alphanumeric() || c == '_'
    }
    fn py_simple_lower(s: &str) -> String {
        s.chars()
            .map(|c| match c {
                '\u{212A}' => 'k', // Kelvin sign lowercases to 'k' in Python
                _ => c.to_lowercase().next().unwrap_or(c),
            })
            .collect()
    }

    let s = collapse_ws(&text);
    let chars: Vec<(usize, char)> = s.char_indices().collect();
    let n = chars.len();
    let mut out = String::with_capacity(s.len());
    let mut i = 0usize;

    while i < n {
        let (byte_pos, ch) = chars[i];
        let at_word_boundary = i == 0 || !is_py_word_char(chars[i - 1].1);
        if at_word_boundary && ch.is_ascii_alphanumeric() {
            let mut j = i;
            while j < n && chars[j].1.is_ascii_alphanumeric() {
                j += 1;
            }
            let word_end_byte = if j < n { chars[j].0 } else { s.len() };
            let word = &s[byte_pos..word_end_byte];
            let word_lower = py_simple_lower(word);
            let word_char_len = j - i;

            // Only treat as a full word if followed by a word boundary when matching duplicates.
            let mut end_idx = j;
            let mut cursor = j;
            loop {
                // Must have at least one space (since `s` is whitespace-collapsed, a single ' ')
                let mut ws_end = cursor;
                while ws_end < n && is_py_space(chars[ws_end].1) {
                    ws_end += 1;
                }
                if ws_end == cursor || ws_end + word_char_len > n {
                    break;
                }
                let cand_start = chars[ws_end].0;
                let cand_end = if ws_end + word_char_len < n {
                    chars[ws_end + word_char_len].0
                } else {
                    s.len()
                };
                let cand = &s[cand_start..cand_end];
                let after_cand_boundary = ws_end + word_char_len == n
                    || !is_py_word_char(chars[ws_end + word_char_len].1);
                if after_cand_boundary && py_simple_lower(cand) == word_lower {
                    end_idx = ws_end + word_char_len;
                    cursor = end_idx;
                } else {
                    break;
                }
            }

            if end_idx > j {
                out.push_str(word);
                i = end_idx;
                continue;
            }
        }
        out.push(ch);
        i += 1;
    }

    Ok(collapse_ws(&out))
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
    "perlu",
    "sekurang-kurangnya",
    "rm",
    "telah",
    "akan",
    "sedang",
    "boleh",
    "hari",
    "mempunyai",
];
static DANGLING_HEADING_QUANTIFIERS: &[&str] = &[
    "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "lapan", "sembilan", "sepuluh",
    "sebelas", "belas", "puluh", "beberapa", "semua", "setiap", "pelbagai",
];
static VALID_NUMBER_PREFIX_NOUNS: &[&str] = &[
    "suku",
    "fasa",
    "tahap",
    "peringkat",
    "versi",
    "skop",
    "iso",
    "pelan",
    "modul",
    "pilihan",
    "tier",
    "level",
    "phase",
    "stage",
    "version",
    "v",
    "bahagian",
    "seksyen",
    "siri",
    "series",
    "bil",
    "bil.",
    "bilangan",
    "kali",
    "ke",
    "no",
    "no.",
    "tahun",
    "sesi",
    "mesyuarat",
    "batch",
    "kohort",
    "gelombang",
];

/// Port of `trim_dangling_heading_tail` (`minutes_core.py:329`).
pub fn trim_dangling_heading_tail(core: String) -> Result<String, String> {
    if core.is_empty() {
        return Ok(String::new());
    }
    static RE_SPAN: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\s+(?:sepanjang|dalam\s+tempoh|bagi\s+tempoh)\s+(?:(?:\d+|satu|dua|tiga|empat|lima|enam|tujuh|lapan|sembilan|sepuluh|sebelas|dua\s+belas|beberapa)\s+)?(?:hari|minggu|bulan|tahun|suku)(?:\s+(?:lepas|lalu|terakhir|terkini|ini|hadapan|depan))?[^\n]*$",
        )
    });
    static RE_ALL_DIGITS: ReSlot = LazyLock::new(|| Regex::new(r"^\d+$"));

    let stripped = re(&RE_SPAN)?.replace(&core, "");
    let s = stripped.trim_matches(|c| matches!(c, ' ' | ',' | '.' | '?' | '!'));
    let mut tokens: Vec<&str> = py_split_ws(s);
    let digit_re = re(&RE_ALL_DIGITS)?;

    while tokens.len() > 2 {
        let last_low = tokens[tokens.len() - 1]
            .to_lowercase()
            .trim_matches(|c| matches!(c, ' ' | ',' | '.' | '?' | '!'))
            .to_string();
        let prev_low = tokens[tokens.len() - 2]
            .to_lowercase()
            .trim_matches(|c| matches!(c, ' ' | ',' | '.' | '?' | '!'))
            .to_string();
        if DANGLING_HEADING_PREPS.contains(&last_low.as_str()) {
            tokens.pop();
            continue;
        }
        if (DANGLING_HEADING_QUANTIFIERS.contains(&last_low.as_str())
            || digit_re.is_match(&last_low))
            && !VALID_NUMBER_PREFIX_NOUNS.contains(&prev_low.as_str())
        {
            tokens.pop();
            continue;
        }
        break;
    }
    Ok(tokens
        .join(" ")
        .trim_matches(|c| matches!(c, ' ' | ',' | '.' | '?' | '!'))
        .to_string())
}

/// Port of `title_case_malay_heading` (`minutes_core.py:358`).
pub fn title_case_malay_heading(raw_h: String) -> Result<String, String> {
    static LOWER_WORDS: &[&str] = &[
        "dan", "atau", "untuk", "bagi", "dalam", "di", "ke", "dari", "daripada", "pada", "serta",
        "dengan", "mengikut",
    ];
    static RE_ACR: ReSlot = LazyLock::new(|| Regex::new(r"^\(?[A-Z]{2,}\)?$"));

    let acr = re(&RE_ACR)?;
    let mut out = Vec::new();
    for (idx, w) in py_split_ws(py_strip(&raw_h)).into_iter().enumerate() {
        let clean_w = py_strip(w);
        if clean_w.is_empty() {
            continue;
        }
        let has_inner_upper = clean_w.chars().skip(1).any(char::is_uppercase);
        if acr.is_match(clean_w) || has_inner_upper {
            out.push(clean_w.to_string());
        } else if idx > 0 && LOWER_WORDS.contains(&clean_w.to_lowercase().as_str()) {
            out.push(clean_w.to_lowercase());
        } else {
            let mut chars = clean_w.chars();
            if let Some(first) = chars.next() {
                let mut formatted = String::with_capacity(clean_w.len());
                formatted.extend(first.to_uppercase());
                formatted.push_str(&chars.as_str().to_lowercase());
                out.push(formatted);
            }
        }
    }
    Ok(out.join(" "))
}

/// Port of `normalize_meeting_title_string` (`minutes_core.py:376`).
pub fn normalize_meeting_title_string(
    raw_title: Option<String>,
    prepend_mesyuarat: bool,
) -> Result<String, String> {
    let Some(raw) = raw_title else {
        return Ok(String::new());
    };
    if raw.is_empty() {
        return Ok(String::new());
    }
    static RE_PROMPT_ECHO: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:(?:minit\s+)?mesyuarat\s+profesional\s+malaysia|setiausaha\s+mesyuarat\s+profesional(?:\s+malaysia)?)\s*[-:|–—]\s*",
        )
    });
    static RE_META_PREFIX: FancySlot = LazyLock::new(|| {
        make_fre(
            r"(?i)^(?:ekstrak\s+(?:fakta\s+)?mesyuarat\b\s*[:\-–—]?\s+|(?:sesi\s+mesyuarat|minit\s+mesyuarat)\b\s*[:\-–—]\s*)(?=\S)",
        )
    });
    static RE_PAREN_SEC: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)\s*\(\s*(?:seks(?:i|y|iy)?en|section|bahagian|part)\s*\d+\s*\)")
    });
    static RE_START_KW: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)^(?:mesyuarat|minit|sesi|bengkel)\b"));
    static RE_MESY_MINIT: ReSlot = LazyLock::new(|| Regex::new(r"(?i)^(?:MESYUARAT\s+)+(MINIT\b)"));
    static RE_TRAILING_VERB: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\s+(?:(?:akan|telah|sudah)\s+)?(?:dimulakan|bermula|diadakan|dibuka|ditangguhkan)(?:\s+(?:sekarang|hari\s+ini|pada\s+hari\s+ini|pagi\s+ini|petang\s+ini))?\s*$",
        )
    });

    let mut s = py_strip(&clean_common_bm_typos(raw)?).to_string();
    s = py_strip(&re(&RE_PROMPT_ECHO)?.replace(&s, "")).to_string();
    s = py_strip(&fre(&RE_META_PREFIX)?.replace(&s, "")).to_string();
    s = py_strip(&re(&RE_PAREN_SEC)?.replace_all(&s, "")).to_string();
    s = collapse_consecutive_duplicate_words(s)?;
    if prepend_mesyuarat && !s.is_empty() && !re(&RE_START_KW)?.is_match(&s) {
        s = format!("MESYUARAT {s}");
    }
    s = collapse_consecutive_duplicate_words(s)?;
    s = re(&RE_MESY_MINIT)?.replace(&s, "$1").into_owned();
    s = collapse_consecutive_duplicate_words(s)?;
    s = py_strip(&re(&RE_TRAILING_VERB)?.replace(&s, "")).to_string();
    s = trim_dangling_heading_tail(s)?;
    Ok(py_strip(&s.to_uppercase()).to_string())
}

/// Port of `count_meaningful_title_words` (`minutes_core.py:406`).
pub fn count_meaningful_title_words(title_str: String) -> Result<i64, String> {
    if title_str.is_empty() {
        return Ok(0);
    }
    static STOPWORDS: &[&str] = &[
        "mesyuarat",
        "minit",
        "sesi",
        "bengkel",
        "draf",
        "dan",
        "atau",
        "untuk",
        "bagi",
        "dalam",
        "yang",
        "pada",
        "ke",
        "di",
        "atas",
        "ini",
        "itu",
        "hari",
        "syarikat",
        "kita",
    ];
    static RE_TOK: ReSlot = LazyLock::new(|| Regex::new(r"[A-Za-z0-9]{2,}"));

    let low = title_str.to_lowercase();
    let count = re(&RE_TOK)?
        .find_iter(&low)
        .filter(|m| !STOPWORDS.contains(&m.as_str()))
        .count();
    Ok(count as i64)
}

/// Port of `sanitize_meeting_title` (`minutes_core.py:415`).
pub fn sanitize_meeting_title(t: Option<String>) -> Result<String, String> {
    let Some(raw) = t else {
        return Ok(String::new());
    };
    if raw.is_empty() {
        return Ok(String::new());
    }
    static RE_PAREN_SEC: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)\s*\(\s*(?:SEKS(?:I|Y|IY)?EN|SECTION|BAHAGIAN|PART)\s*\d+\s*\)")
    });
    static RE_LEAD_LEAK: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:(?:SEKS(?:I|Y|IY)?EN|SECTION)\s*\d+\s*[:\-–—]?\s*|PERKARA\s+UTAMA\s+(?:YANG\s+)?(?:PERBINCANGAN|(?:DI)?BINCANGKAN)\s*[:\-–—]?\s*|PERKARA\s+(?:PERBINCANGAN|(?:DI)?BINCANGKAN)\s*[:\-–—]?\s*|TAJUK\s+MESYUARAT\s*[:\-–—]?\s*|EKSTRAK\s+(?:FAKTA\s+)?MESYUARAT\b\s*[:\-–—]?\s+|SESI\s+MESYUARAT\b\s*[:\-–—]\s*|MINIT\s+MESYUARAT\b\s*[:\-–—]\s*)+",
        )
    });
    static RE_MID_LEAK: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)(?:\s*[-–—:|]\s*)(?:SEKS(?:I|Y|IY)?EN|SECTION)\s*\d+\s*:.*$")
    });
    static RE_BANNED: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"\bmeeting\s+ni[h]?\b|\bmesyuarat\s+ni[h]?\b|\bbuat\s+minit\b|\btolong\b|\bsummarize\b|\bringkaskan\b|\bconvert\b|\btukar\b|\btranskrip\b|\btranscript\b|\b\.vtt\b|\b\.mp3\b|\b\.wav\b|\bdraf\s+minit\b|\bminit\s+mesyuarat\b|\btajuk\s+mesyuarat\b|\brecent\b|\blatest\b|\bdefault\b|\bnone\b|\baudio\b|\brapat\s+bah?aru\b|\bnama_peluang\b|\bmeeting\s+utama\b|\bmeeting\b$",
        )
    });
    static RE_SES: ReSlot = LazyLock::new(|| Regex::new(r"\bSES\b"));

    let mut s = collapse_consecutive_duplicate_words(py_strip(&raw).to_string())?;
    s = py_strip(&re(&RE_PAREN_SEC)?.replace_all(&s, "")).to_string();
    s = re(&RE_LEAD_LEAK)?
        .replace(&s, "")
        .trim_matches(|c: char| matches!(c, ' ' | ':' | '-' | '–' | '—'))
        .to_string();
    if let Some(m_mid) = re(&RE_MID_LEAK)?.find(&s) {
        let prefix = s[..m_mid.start()]
            .trim_matches(|c: char| matches!(c, ' ' | ':' | '-' | '–' | '—' | '|'));
        if py_split_ws(prefix).len() >= 3 {
            s = prefix.to_string();
        }
    }
    if s.chars().count() < 4 || s.contains('_') {
        return Ok(String::new());
    }
    let low = s.to_lowercase();
    if re(&RE_BANNED)?.is_match(&low) {
        return Ok(String::new());
    }
    s = re(&RE_SES)?.replace_all(&s, "SESI").into_owned();
    collapse_consecutive_duplicate_words(s)
}

/// Port of `contains_leaked_placeholder` (`minutes_core.py:464`).
pub fn contains_leaked_placeholder(text: String) -> Result<bool, String> {
    if text.is_empty() {
        return Ok(false);
    }
    static RE_VTT_TAG: ReSlot =
        LazyLock::new(|| Regex::new(r"<[\s\x1c-\x1f]*v[\s\x1c-\x1f]+[^>]+>"));
    static RE_LEAK: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)(?:<[\s\x1c-\x1f]*[A-Z0-9_ -]{2,60}[\s\x1c-\x1f]*>|&lt;[\s\x1c-\x1f]*[A-Z0-9_ -]{2,60}[\s\x1c-\x1f]*&gt;|\[[\s\x1c-\x1f]*(?:ISI|MASUKKAN|TULIS|INSERT|TODO|TBD|PLACEHOLDER|CONTOH)\b[^\]]*\])",
        )
    });

    let cleaned = re(&RE_VTT_TAG)?.replace_all(&text, "");
    if re(&RE_LEAK)?.is_match(&cleaned) {
        return Ok(true);
    }
    let s = py_strip(&cleaned);
    Ok((s.starts_with('<') && s.ends_with('>')) || (s.starts_with("&lt;") && s.ends_with("&gt;")))
}

static COMPARATOR_LOW_TERMS: &[&str] = &[
    "ke bawah",
    "di bawah",
    "kurang daripada",
    "kurang dari",
    "tidak melebihi",
    "below",
    "under",
    "less than",
    "at most",
];

fn comparator_polarity(comp_phrase: &str) -> bool {
    let low = collapse_ws(comp_phrase).to_lowercase();
    COMPARATOR_LOW_TERMS.contains(&low.as_str())
}

fn extract_turn_utt(item: &Value) -> Result<&str, String> {
    let pair = if let Some(obj) = item.as_object() {
        obj.get("$tuple").and_then(Value::as_array)
    } else {
        item.as_array()
    };
    let Some(elems) = pair else {
        return Err("TypeError: cannot unpack non-iterable object".to_string());
    };
    if elems.len() != 2 {
        return Err(format!(
            "ValueError: expected 2 values to unpack, got {}",
            elems.len()
        ));
    }
    elems[1]
        .as_str()
        .ok_or_else(|| "TypeError: expected string or bytes-like object".to_string())
}

/// Port of `fix_numeric_comparator_inversion` (`minutes_core.py:506`).
pub fn fix_numeric_comparator_inversion(
    statement: String,
    turns: serde_json::Value,
) -> Result<String, String> {
    let turn_items: Vec<Value> = match turns {
        Value::Null => return Ok(statement),
        Value::Bool(false) => return Ok(statement),
        Value::String(ref s) if s.is_empty() => return Ok(statement),
        Value::Array(ref a) if a.is_empty() => return Ok(statement),
        Value::Array(a) => a,
        Value::Object(ref o) => {
            if let Some(t) = o.get("$tuple").and_then(Value::as_array) {
                if t.is_empty() {
                    return Ok(statement);
                }
                t.clone()
            } else if o.is_empty() {
                return Ok(statement);
            } else {
                Vec::new()
            }
        }
        _ => Vec::new(),
    };
    if statement.is_empty() {
        return Ok(statement);
    }

    static RE_COMP: ReSlot = LazyLock::new(|| {
        let mut terms = vec![
            "melebihi",
            "lebih daripada",
            "lebih dari",
            "di atas",
            "sekurang-kurangnya",
            "lebih tinggi daripada",
            "above",
            "over",
            "exceeding",
            "more than",
            "at least",
            "ke bawah",
            "di bawah",
            "kurang daripada",
            "kurang dari",
            "tidak melebihi",
            "below",
            "under",
            "less than",
            "at most",
        ];
        terms.sort_by_key(|t| std::cmp::Reverse(t.len()));
        let alts = terms
            .into_iter()
            .map(|t| regex::escape(t).replace(r"\ ", r"\s+"))
            .collect::<Vec<_>>()
            .join("|");
        Regex::new(&format!(
            r"(?i)\b({alts})\s+(\d+(?:[.,]\d+)?)(?:\s*(peratus|%|jam|minit|hari|minggu|bulan|tahun|unit|orang|rm|ringgit|juta|ribu|ms|milisaat|gb|tb))?\b"
        ))
    });

    let pat = re(&RE_COMP)?;
    let matches: Vec<_> = pat.captures_iter(&statement).collect();
    if matches.is_empty() {
        return Ok(statement);
    }

    let mut src_comparators: HashMap<(String, String), Vec<(String, bool)>> = HashMap::new();
    for item in &turn_items {
        let utt = extract_turn_utt(item)?;
        for m_s in pat.captures_iter(utt) {
            let s_comp = py_strip(m_s.get(1).map(|m| m.as_str()).unwrap_or("")).to_string();
            let s_num = py_strip(m_s.get(2).map(|m| m.as_str()).unwrap_or("")).to_string();
            let s_unit = py_strip(m_s.get(3).map(|m| m.as_str()).unwrap_or("")).to_lowercase();
            let s_pol = comparator_polarity(&s_comp);
            src_comparators
                .entry((s_num.clone(), s_unit.clone()))
                .or_default()
                .push((s_comp.clone(), s_pol));
            if !s_unit.is_empty() {
                src_comparators
                    .entry((s_num, String::new()))
                    .or_default()
                    .push((s_comp, s_pol));
            }
        }
    }

    let mut fixed = statement.clone();
    for m in matches.into_iter().rev() {
        let Some(g1) = m.get(1) else {
            continue;
        };
        let comp = py_strip(g1.as_str());
        let num = py_strip(m.get(2).map(|x| x.as_str()).unwrap_or("")).to_string();
        let unit = py_strip(m.get(3).map(|x| x.as_str()).unwrap_or("")).to_lowercase();
        let stmt_pol = comparator_polarity(comp);

        let src_entries = src_comparators
            .get(&(num.clone(), unit))
            .or_else(|| src_comparators.get(&(num, String::new())));
        let Some(entries) = src_entries else {
            continue;
        };
        if entries.iter().any(|(_, pol)| *pol == stmt_pol) {
            continue;
        }
        let raw_src = &entries[0].0;
        let replacement = if comp.chars().next().is_some_and(char::is_uppercase) {
            capitalize_first(raw_src)
        } else {
            raw_src.to_lowercase()
        };
        fixed.replace_range(g1.start()..g1.end(), &replacement);
    }

    Ok(fixed)
}

/// Port of `is_action_placeholder_leak` (`minutes_core.py:579`).
pub fn is_action_placeholder_leak(task_str: String) -> Result<bool, String> {
    static PHRASES: &[&str] = &[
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
    ];
    static META_TOKENS: &[&str] = &[
        "huraian",
        "tugas",
        "tugasan",
        "bermula",
        "kata",
        "kerja",
        "tanpa",
        "nama",
        "tarikh",
        "penutur",
        "sasaran",
        "contoh",
        "placeholder",
        "arahan",
        "format",
        "templat",
    ];
    static RE_ALPHA3: ReSlot = LazyLock::new(|| Regex::new(r"[a-zA-Z]{3,}"));

    if task_str.is_empty() {
        return Ok(true);
    }
    let clean = py_strip(&task_str);
    if clean.is_empty() {
        return Ok(true);
    }
    if (clean.starts_with('<') && clean.ends_with('>'))
        || (clean.starts_with("&lt;") && clean.ends_with("&gt;"))
    {
        return Ok(true);
    }
    let low = clean.to_lowercase();
    if PHRASES.iter().any(|p| low.contains(p)) {
        return Ok(true);
    }
    let tokens: Vec<&str> = re(&RE_ALPHA3)?
        .find_iter(&low)
        .map(|m| m.as_str())
        .collect();
    if tokens.is_empty() {
        return Ok(true);
    }
    let meta_hits = tokens.iter().filter(|t| META_TOKENS.contains(t)).count();
    Ok(meta_hits >= 3 || (tokens.len() >= 2 && (meta_hits as f64) / (tokens.len() as f64) >= 0.5))
}

/// Port of `split_sentences` (`minutes_core.py:707`).
pub fn split_sentences(text: String) -> Result<Vec<String>, String> {
    if text.is_empty() {
        return Ok(Vec::new());
    }
    static RE_NUMDOT: ReSlot = LazyLock::new(|| Regex::new(r"\b(\d+)\.(\d+)\b"));
    static RE_SPLIT: FancySlot = LazyLock::new(|| {
        make_fre(
            r"(?<!\bDr)(?<!\bProf)(?<!\bIr)(?<!\bTs)(?<!\bHj)(?<!\bHjh)(?<!\bEn)(?<!\bPn)(?<!\bTn)(?<!\bMr)(?<!\bMrs)(?<!\bMs)(?<!\d)(?<=[.!?])[\s\x1c-\x1f]+",
        )
    });

    let masked = re(&RE_NUMDOT)?
        .replace_all(py_strip(&text), "${1}\0NUMDOT\0${2}")
        .into_owned();
    let r = fre(&RE_SPLIT)?;
    let mut out = Vec::new();
    let mut last = 0usize;
    for m_res in r.find_iter(&masked) {
        let m = m_res.map_err(|e| format!("RuntimeError: {e}"))?;
        let part = py_strip(&masked[last..m.start()]);
        if !part.is_empty() {
            out.push(part.replace("\0NUMDOT\0", "."));
        }
        last = m.end();
    }
    let tail = py_strip(&masked[last..]);
    if !tail.is_empty() {
        out.push(tail.replace("\0NUMDOT\0", "."));
    }
    Ok(out)
}

/// Port of `is_question_or_transition_sentence` (`minutes_core.py:647`).
pub fn is_question_or_transition_sentence(sent: String) -> Result<bool, String> {
    if sent.is_empty() {
        return Ok(true);
    }
    static RE_TRANS: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"^(?:seterusnya|bagaimana(?:kah)?\s+pula|mari(?:lah)?\s+kita\s+(?:beralih|bincang(?:kan)?|mulakan|lihat|semak|rumuskan|sahkan)|sekarang\s+(?:mari(?:lah)?\s+kita|kita\s+(?:beralih|bincang(?:kan)?|semak|lihat))|beralih\s+kepada|baik(?:lah)?[\s,]+(?:seterusnya|mari(?:lah)?\s+kita\s+(?:beralih|bincang|mulakan|semak|rumuskan|sahkan)|sekarang\s+mari)|moving\s+on\b|next[\s,]+(?:let|how|what))",
        )
    });

    let s = py_strip(&sent);
    if s.ends_with('?') {
        return Ok(true);
    }
    let low = s.to_lowercase();
    Ok(re(&RE_TRANS)?.is_match(&low))
}

/// Port of `strip_trailing_transition_sentences` (`minutes_core.py:667`).
pub fn strip_trailing_transition_sentences(text: String) -> Result<String, String> {
    if text.is_empty() {
        return Ok(String::new());
    }
    static RE_INLINE_TRANS: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)[\s,.]+(?:seterusnya|bagaimana(?:kah)?\s+pula|mari(?:lah)?\s+kita\s+beralih|sekarang\s+mari(?:lah)?\s+kita)\b[^\n]*$",
        )
    });

    let sents = split_sentences(text)?;
    let mut kept = Vec::new();
    for sent in sents {
        if is_question_or_transition_sentence(sent.clone())? {
            if !kept.is_empty() {
                break;
            }
            continue;
        }
        kept.push(sent);
    }
    let joined = py_strip(&kept.join(" ")).to_string();
    let cleaned = re(&RE_INLINE_TRANS)?.replace(&joined, "");
    Ok(py_strip(&cleaned).to_string())
}

/// Port of `is_invalid_or_bare_action_task` (`minutes_core.py:692`).
pub fn is_invalid_or_bare_action_task(task_str: String) -> Result<bool, String> {
    static BARE_FILLER: &[&str] = &[
        "siap",
        "baik",
        "terima kasih",
        "nota diambil",
        "difahami",
        "setuju",
        "faham",
        "dikongsikan",
        "dihantar",
        "disiapkan",
        "diterbitkan",
        "diselesaikan",
        "disahkan",
        "diedarkan",
        "dilancarkan",
        "dilengkapkan",
        "diserahkan",
        "disediakan",
        "dimuktamadkan",
        "dibentangkan",
        "disemak",
        "dimulakan",
        "diselaraskan",
        "dikemukakan",
        "dijalankan",
        "dilaksanakan",
    ];
    static RE_WORD: ReSlot = LazyLock::new(|| Regex::new(r"[A-Za-z0-9\-]+"));
    static RE_BARE_VERB: ReSlot = LazyLock::new(|| Regex::new(r"^(?:di|me)[a-z]{3,}\b"));

    if task_str.is_empty() {
        return Ok(true);
    }
    let clean = py_strip(&task_str).trim_end_matches(['.', ',', ';', ':', '!', '?', ' ']);
    let low = clean.to_lowercase();
    if clean.chars().count() < 10 || BARE_FILLER.contains(&low.as_str()) {
        return Ok(true);
    }
    let word_count = re(&RE_WORD)?.find_iter(clean).count();
    if word_count < 4 {
        return Ok(true);
    }
    if word_count <= 2 && re(&RE_BARE_VERB)?.is_match(&low) {
        return Ok(true);
    }
    Ok(false)
}

/// Port of `normalize_passive_or_actor_action_task` (`minutes_core.py:711`).
pub fn normalize_passive_or_actor_action_task(task: String) -> Result<String, String> {
    if task.is_empty() {
        return Ok(String::new());
    }
    static PASSIVE_TO_ACTIVE: &[(&str, &str)] = &[
        ("dikongsikan", "Mengongsikan"),
        ("dihantar", "Menghantar"),
        ("disiapkan", "Menyiapkan"),
        ("diterbitkan", "Menerbitkan"),
        ("diserahkan", "Menyerahkan"),
        ("diedarkan", "Mengedarkan"),
        ("dikemas kini", "Mengemas kini"),
        ("dilancarkan", "Melancarkan"),
        ("dilengkapkan", "Melengkapkan"),
        ("diselesaikan", "Menyelesaikan"),
        ("disediakan", "Menyediakan"),
        ("dimuktamadkan", "Memuktamadkan"),
        ("dibentangkan", "Membentangkan"),
        ("disahkan", "Mengesahkan"),
        ("disemak", "Menyemak"),
        ("dimulakan", "Memulakan"),
        ("diselaraskan", "Menyelaraskan"),
        ("dimasukkan", "Memasukkan"),
        ("dikemukakan", "Mengemukakan"),
        ("dijalankan", "Menjalankan"),
        ("dilaksanakan", "Melaksanakan"),
    ];
    static RE_ACK: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:(?:difahami|baik(?:lah)?|faham|setuju|betul|terima\s+kasih)(?:\s+(?:tuan|puan|encik|cik|dr\.?|prof\.?|semua))?(?:\s+[A-Z][a-zA-Z]+)?[\s.,!]+)+",
        )
    });
    static RE_PASSIVE: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)^([^\n]+?)\s+akan\s+(di[a-z]{3,}(?:\s+kini)?)([^\n]*)$"));
    static RE_STATIVE: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\bakan\s+(?:siap|selesai)\b"));
    static RE_ACTOR: FancySlot = LazyLock::new(|| {
        make_fre(
            r"(?i)^(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+)?[A-Za-z]+(?:\s+[A-Za-z]+){0,3}(?:\s*\([^)]*\))?\s+(?:pula\s+|juga\s+)?akan\s+(?!di[a-z]{3,}\b|siap\b|selesai\b)",
        )
    });
    static RE_LEAD_DBL_VERB: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:mengongsikan|menyediakan|menghantar|menyiapkan|melaksanakan|menjalankan)\s+((?:menyediakan|menyiapkan|menghantar|menyerahkan|melengkapkan|mengemas\s+kini|memuktamadkan|melaksanakan|menjalankan|menerbitkan|mengedarkan)\b)",
        )
    });

    let s = py_strip(&re(&RE_ACK)?.replace(py_strip(&task), "")).to_string();

    if let Some(m_pass) = re(&RE_PASSIVE)?.captures(&s) {
        let subj = py_strip(m_pass.get(1).map(|m| m.as_str()).unwrap_or(""))
            .trim_end_matches([',', ';', ' ']);
        let raw_verb = py_strip(m_pass.get(2).map(|m| m.as_str()).unwrap_or(""));
        let p_verb = collapse_ws(raw_verb).to_lowercase();
        let rest = m_pass.get(3).map(|m| m.as_str()).unwrap_or("");
        let subj_low = subj.to_lowercase();
        let is_anaphoric = matches!(
            subj_low.as_str(),
            "ia" | "itu" | "ini" | "tersebut" | "semuanya" | "kedua-duanya"
        ) || subj_low.contains("tersebut")
            || subj_low.contains("kedua-duanya")
            || subj_low.contains("semuanya");

        let active = PASSIVE_TO_ACTIVE
            .iter()
            .find(|(k, _)| *k == p_verb)
            .map(|(_, v)| *v);
        if let Some(active_verb) = active
            && !is_anaphoric
            && py_split_ws(subj).len() >= 2
        {
            let first_two: String = subj.chars().take(2).collect();
            let subj_fmt = if subj.chars().count() > 1 && !py_isupper(&first_two) {
                lower_first(subj)
            } else {
                subj.to_string()
            };
            return Ok(collapse_ws(&format!("{active_verb} {subj_fmt}{rest}")));
        }
        return Ok(collapse_ws(&format!("{subj} akan {raw_verb}{rest}")));
    }

    if re(&RE_STATIVE)?.is_match(&s) {
        return Ok(s);
    }

    let replaced = fre(&RE_ACTOR)?.replace(&s, "");
    let trimmed = py_strip(&replaced).to_string();
    let deduped = re(&RE_LEAD_DBL_VERB)?
        .replace(&trimmed, |caps: &Captures<'_>| {
            capitalize_first(caps.get(1).map(|m| m.as_str()).unwrap_or_default())
        })
        .into_owned();
    Ok(py_strip(&deduped).to_string())
}

/// Port of `is_near_duplicate_text` (`minutes_core.py:770`).
pub fn is_near_duplicate_text(
    candidate: String,
    existing_items: Vec<String>,
    threshold: f64,
) -> Result<bool, String> {
    if candidate.is_empty() || existing_items.is_empty() {
        return Ok(false);
    }
    static FUNC_WORDS: &[&str] = &[
        "pada",
        "menjelang",
        "sebelum",
        "selewat",
        "lewatnya",
        "dalam",
        "untuk",
        "bagi",
        "yang",
        "dan",
        "atau",
        "dengan",
        "dari",
        "daripada",
        "oleh",
        "kepada",
        "di",
        "ke",
        "ini",
        "itu",
        "adalah",
        "ialah",
        "telah",
        "akan",
        "sudah",
        "sedang",
        "juga",
        "serta",
        "bahawa",
        "supaya",
        "agar",
        "secara",
        "ketetapan",
        "dasar",
        "pelaksanaan",
        "persetujuan",
        "diputuskan",
        "ditetapkan",
        "mesyuarat",
        "syarikat",
        "pihak",
        "the",
        "a",
        "an",
        "to",
        "for",
        "of",
        "in",
        "on",
        "at",
        "by",
        "and",
        "or",
        "is",
        "are",
    ];
    static RE_NON_ALNUM: ReSlot = LazyLock::new(|| Regex::new(r"[^a-z0-9]"));
    static RE_NUM: ReSlot = LazyLock::new(|| Regex::new(r"\d+(?:[.,]\d+)?"));
    static RE_TOK: ReSlot = LazyLock::new(|| Regex::new(r"[a-z0-9]+(?:\.[0-9]+)?"));

    let re_non = re(&RE_NON_ALNUM)?;
    let re_num = re(&RE_NUM)?;
    let re_tok = re(&RE_TOK)?;

    let cand_low = candidate.to_lowercase();
    let cand_norm = re_non.replace_all(&cand_low, "");
    let cand_nums: HashSet<&str> = re_num.find_iter(&candidate).map(|m| m.as_str()).collect();
    let cand_toks: HashSet<&str> = re_tok
        .find_iter(&cand_low)
        .map(|m| m.as_str())
        .filter(|t| t.len() >= 2 && !FUNC_WORDS.contains(t))
        .collect();

    for ex in &existing_items {
        if ex.is_empty() {
            continue;
        }
        let ex_low = ex.to_lowercase();
        let ex_norm = re_non.replace_all(&ex_low, "");
        if cand_norm == ex_norm {
            return Ok(true);
        }
        let ex_nums: HashSet<&str> = re_num.find_iter(ex).map(|m| m.as_str()).collect();
        if !cand_nums.is_empty() && !ex_nums.is_empty() && cand_nums != ex_nums {
            continue;
        }
        let ex_toks: HashSet<&str> = re_tok
            .find_iter(&ex_low)
            .map(|m| m.as_str())
            .filter(|t| t.len() >= 2 && !FUNC_WORDS.contains(t))
            .collect();
        if cand_toks.is_empty() || ex_toks.is_empty() {
            continue;
        }
        let min_len = cand_toks.len().min(ex_toks.len());
        let overlap = cand_toks.intersection(&ex_toks).count();
        if min_len >= 3 && (overlap as f64) / (min_len as f64) >= threshold {
            return Ok(true);
        }
    }
    Ok(false)
}

/// Port of `find_ungrounded_quantitative_or_entity_tokens` (`minutes_core.py:831`).
pub fn find_ungrounded_quantitative_or_entity_tokens(
    generated_text: String,
    transcript: String,
    explicit_speakers: Vec<String>,
) -> Result<Vec<String>, String> {
    if generated_text.is_empty() || transcript.is_empty() {
        return Ok(Vec::new());
    }
    static MALAY_NUM_WORDS: &[(&str, &str)] = &[
        ("satu", "1"),
        ("dua", "2"),
        ("tiga", "3"),
        ("empat", "4"),
        ("lima", "5"),
        ("enam", "6"),
        ("tujuh", "7"),
        ("lapan", "8"),
        ("sembilan", "9"),
        ("sepuluh", "10"),
        ("sebelas", "11"),
        ("dua belas", "12"),
        ("tiga belas", "13"),
        ("empat belas", "14"),
        ("lima belas", "15"),
        ("enam belas", "16"),
        ("tujuh belas", "17"),
        ("lapan belas", "18"),
        ("sembilan belas", "19"),
        ("dua puluh", "20"),
        ("tiga puluh", "30"),
        ("empat puluh", "40"),
        ("empat puluh lima", "45"),
        ("lima puluh", "50"),
        ("enam puluh", "60"),
        ("tujuh puluh", "70"),
        ("lapan puluh", "80"),
        ("sembilan puluh", "90"),
        ("seratus", "100"),
    ];
    static RE_TR_DIGITS: ReSlot = LazyLock::new(|| Regex::new(r"\b\d+(?:[.,]\d+)?\b"));
    static RE_RM: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\brm\s*(\d+(?:[.,]\d+)?(?:\s*(?:juta|ribu|bilion))?)\b"));
    static RE_PCT: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\b(\d+(?:[.,]\d+)?)\s*(?:%|peratus)\b"));
    static RE_STANDALONE_NUM: FancySlot =
        LazyLock::new(|| make_fre(r"(?<![.\d])\b(\d{2,}(?:[.,]\d+)?|\d+[.,]\d+)\b(?![.\d])"));
    static RE_ZERO_PAD: ReSlot = LazyLock::new(|| Regex::new(r"^0\d$"));
    static RE_PAREN: ReSlot = LazyLock::new(|| Regex::new(r"\([^\n]*?\)"));
    static RE_ACTOR_OLEH: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\boleh\s+((?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+[A-Z][a-zA-Z]+|pihak\s+pembekal\b|unit\s+[a-zA-Z]+(?:\s+[a-zA-Z]+)?)",
        )
    });
    static HONORIFICS: &[&str] = &[
        "encik", "puan", "cik", "tuan", "dr", "prof", "datuk", "dato", "tan", "sri",
    ];

    let mut warnings = Vec::new();
    let tr_low = transcript.to_lowercase();
    let digit_re = re(&RE_TR_DIGITS)?;
    let mut tr_digits: HashSet<String> = digit_re
        .find_iter(&tr_low)
        .map(|m| m.as_str().replace(',', ""))
        .collect();

    static RE_MALAY_NUM_WORDS: LazyLock<Result<Vec<(Regex, &'static str)>, regex::Error>> =
        LazyLock::new(|| {
            MALAY_NUM_WORDS
                .iter()
                .map(|&(w, d)| Ok((Regex::new(&format!(r"\b{}\b", regex::escape(w)))?, d)))
                .collect()
        });
    let num_word_res = RE_MALAY_NUM_WORDS
        .as_ref()
        .map_err(|e| format!("RuntimeError: {e}"))?;
    for (w_re, digit_eq) in num_word_res {
        if w_re.is_match(&tr_low) {
            tr_digits.insert((*digit_eq).to_string());
        }
    }

    // 1. Check currencies (RM...)
    for caps in re(&RE_RM)?.captures_iter(&generated_text) {
        let full_rm = collapse_ws(caps.get(0).map(|m| m.as_str()).unwrap_or(""));
        let g1 = caps.get(1).map(|m| m.as_str()).unwrap_or("");
        if let Some(num_m) = digit_re.find(g1) {
            let num_part = num_m.as_str().replace(',', "");
            if !tr_digits.contains(&num_part) && !tr_low.contains(&full_rm.to_lowercase()) {
                warnings.push(format!("ungrounded_currency:{full_rm}"));
            }
        }
    }

    // 2. Check percentages
    for caps in re(&RE_PCT)?.captures_iter(&generated_text) {
        let full_pct = py_strip(caps.get(0).map(|m| m.as_str()).unwrap_or(""));
        let num_p = caps
            .get(1)
            .map(|m| m.as_str().replace(',', ""))
            .unwrap_or_default();
        if !num_p.is_empty() && !tr_digits.contains(&num_p) {
            warnings.push(format!("ungrounded_percentage:{full_pct}"));
        }
    }

    // 3. Check standalone numbers (>= 2 digits or decimals)
    let zero_pad_re = re(&RE_ZERO_PAD)?;
    for cap_res in fre(&RE_STANDALONE_NUM)?.captures_iter(&generated_text) {
        let caps = cap_res.map_err(|e| format!("RuntimeError: {e}"))?;
        let raw_n = caps.get(1).map(|m| m.as_str()).unwrap_or("");
        if raw_n.is_empty() || zero_pad_re.is_match(raw_n) {
            continue;
        }
        let clean_n = raw_n.replace(',', "");
        if !tr_digits.contains(&clean_n) && !tr_low.contains(raw_n) {
            warnings.push(format!("ungrounded_number:{raw_n}"));
        }
    }

    // 4. Check explicit speaker / actor attributions ("oleh <Actor>")
    let paren_re = re(&RE_PAREN)?;
    let mut known_spk_tokens = HashSet::new();
    for sp in &explicit_speakers {
        let clean_s = py_strip(&paren_re.replace_all(sp, "")).to_lowercase();
        for tok in py_split_ws(&clean_s) {
            let clean_t = tok.trim_end_matches('.');
            if clean_t.chars().count() > 2 && !HONORIFICS.contains(&clean_t) {
                known_spk_tokens.insert(clean_t.to_string());
            }
        }
    }

    for caps in re(&RE_ACTOR_OLEH)?.captures_iter(&generated_text) {
        let actor = py_strip(caps.get(1).map(|m| m.as_str()).unwrap_or("")).to_string();
        let actor_low = actor.to_lowercase();
        if actor_low.starts_with("pihak pembekal") || actor_low.starts_with("unit ") {
            if !tr_low.contains(&actor_low) {
                warnings.push(format!("ungrounded_actor:{actor}"));
            }
        } else {
            let toks: Vec<String> = py_split_ws(&actor_low)
                .into_iter()
                .map(|t| t.trim_end_matches('.').to_string())
                .filter(|t| t.chars().count() > 2 && !HONORIFICS.contains(&t.as_str()))
                .collect();
            if !toks.is_empty()
                && !toks
                    .iter()
                    .any(|t| tr_low.contains(t.as_str()) || known_spk_tokens.contains(t))
            {
                warnings.push(format!("ungrounded_speaker:{actor}"));
            }
        }
    }

    Ok(warnings)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_speakers_and_turns() {
        let vtt = "<v Dr. Zulkifli>Selamat pagi.\n<v Prof. Aminah>Baik Tuan.";
        let spk = extract_explicit_speakers(vtt.to_string()).unwrap_or_default();
        assert_eq!(spk, vec!["Dr. Zulkifli", "Prof. Aminah"]);
        let turns = parse_transcript_turns(vtt.to_string()).unwrap_or_default();
        assert_eq!(turns.len(), 2);
    }

    #[test]
    fn test_title_and_deadline() {
        assert_eq!(
            normalize_meeting_title_string(Some("MESYUARAT MESYUARAT Audit".to_string()), true)
                .unwrap_or_default(),
            "MESYUARAT AUDIT"
        );
        assert_eq!(
            format_deadline_text("sebelum hari jumat".to_string()).unwrap_or_default(),
            "Sebelum Jumaat"
        );
    }

    #[test]
    fn test_passive_action_and_near_dup() {
        assert_eq!(
            normalize_passive_or_actor_action_task(
                "Baik Puan, laporan audit akan dikongsikan esok".to_string()
            )
            .unwrap_or_default(),
            "Mengongsikan laporan audit esok"
        );
        assert!(
            is_near_duplicate_text(
                "Menghantar laporan kewangan sebelum Jumaat".to_string(),
                vec!["Menghantar laporan kewangan menjelang Jumaat".to_string()],
                0.75,
            )
            .unwrap_or(false)
        );
        assert_eq!(
            clean_common_bm_typos(
                "Pengemas kini maklumat privasi telah dilaksana semalam.".to_string()
            )
            .unwrap_or_default(),
            "Pengemaskinian maklumat privasi telah dilaksanakan semalam."
        );
        assert_eq!(
            clean_common_bm_typos(
                "Mengongsikan menyediakan pelan dan mengmuktamadkan jadual.".to_string()
            )
            .unwrap_or_default(),
            "Menyediakan pelan dan memuktamadkan jadual."
        );
    }

    #[test]
    fn test_grounding_safeguard_detects_ungrounded_numbers_and_actors() {
        let transcript = "Dr. Hakimah: Bil elektrik menurun 14 peratus dan 1.2 tan sisa elektronik dihantar dengan kos RM15,000.";
        let speakers = vec!["Dr. Hakimah".to_string(), "Faizal".to_string()];

        // Grounded output -> 0 warnings
        let grounded = "Bil elektrik menurun 14 peratus dan 1.2 tan sisa elektronik dihantar dengan kos RM15,000 oleh Faizal.";
        let w_ok = find_ungrounded_quantitative_or_entity_tokens(
            grounded.to_string(),
            transcript.to_string(),
            speakers.clone(),
        )
        .unwrap_or_default();
        assert!(w_ok.is_empty(), "Expected no warnings, got: {w_ok:?}");

        // Hallucinated currency, percentage, number, and actor -> warnings emitted
        let hallucinated = "Penilaian dilaksanakan oleh pihak pembekal dan unit pengurusan kenderaan dengan kos RM99,000 (75 peratus, 450 unit) oleh Encik Halim.";
        let w_bad = find_ungrounded_quantitative_or_entity_tokens(
            hallucinated.to_string(),
            transcript.to_string(),
            speakers,
        )
        .unwrap_or_default();
        assert!(
            w_bad
                .iter()
                .any(|w| w.starts_with("ungrounded_currency:RM99,000"))
        );
        assert!(
            w_bad
                .iter()
                .any(|w| w.starts_with("ungrounded_percentage:75 peratus"))
        );
        assert!(w_bad.iter().any(|w| w.starts_with("ungrounded_number:450")));
        assert!(
            w_bad
                .iter()
                .any(|w| w.starts_with("ungrounded_actor:pihak pembekal"))
        );
        assert!(
            w_bad
                .iter()
                .any(|w| w.starts_with("ungrounded_speaker:Encik Halim"))
        );
    }
}
