//! The Rust port of `pipeline_helpers.py`.
//!
//! 100% safe Rust (`#![forbid(unsafe_code)]`), reusing `plaud_shared::{minutes_core, topic_actions}` natively.

#![forbid(unsafe_code)]

use std::collections::HashSet;
use std::sync::LazyLock;

use fancy_regex::Regex as FancyRegex;
use plaud_shared::minutes_core as core;
use plaud_shared::topic_actions as ta;
use regex::Regex;
use serde_json::{Value, json};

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

static TOPIC_STOPWORDS: &[&str] = &[
    "dan",
    "atau",
    "untuk",
    "bagi",
    "dalam",
    "yang",
    "dengan",
    "pada",
    "dari",
    "daripada",
    "oleh",
    "serta",
    "ke",
    "di",
    "ini",
    "itu",
    "akan",
    "telah",
    "perlu",
    "pasaran",
    "sistem",
    "proses",
    "pelan",
    "program",
    "penyediaan",
    "pelaksanaan",
    "keperluan",
    "kebutuhan",
    "semakan",
    "mesyuarat",
    "pengurusan",
    "permintaan",
    "pemintaan",
    "indonesia",
    "thailand",
    "thai",
    "tempatan",
    "serantau",
    "meminta",
    "mengadakan",
    "memaparkan",
    "menyatakan",
    "juga",
];

static COMMON_ACTION_STOPWORDS: &[&str] = &[
    "akan",
    "saya",
    "kami",
    "pula",
    "juga",
    "dan",
    "yang",
    "untuk",
    "pada",
    "hari",
    "ini",
    "segera",
    "menjelang",
    "selewat-lewatnya",
    "oleh",
    "iaitu",
    "bagi",
    "atau",
    "dalam",
    "di",
    "ke",
    "dengan",
    "pejabat",
    "mesyuarat",
    "perkara",
    "semua",
    "pihak",
    "sesi",
    "tuan",
    "puan",
    "encik",
    "cik",
    "beliau",
    "mereka",
    "kita",
];

static DEDUP_FUNCTION_WORDS: &[&str] = &[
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

static CASUAL_ACTION_VERB_PAT: &str = concat!(
    r"(?:",
    r"me(?:m|n|ng|ny|l|r)[a-z]{3,}|",
    r"hantar|semak|siap(?:kan)?|sedia(?:kan)?|kemas\s+kini|baik(?:i|pulih)|buat|urus(?:kan)?|",
    r"selaras(?:kan)?|hubungi|susul(?:i)?|pastikan|kongsi(?:kan)?|edar(?:kan)?|terbit(?:kan)?|",
    r"lancar(?:kan)?|sahkan|bentang(?:kan)?|tulis|rangka|susun|bina|pasang|uji|tukar|",
    r"pindah(?:kan)?|kumpul(?:kan)?|serah(?:kan)?|masuk(?:kan)?|muat\s+naik|tolong\s+[a-z]{3,}|",
    r"check|fix|send|update|prepare|review|deploy|test|verify|confirm|submit|share|draft|",
    r"create|build|push|merge|patch|restart|scale|contact|email|call|schedule|upload|sync|",
    r"clean|finalize|publish|migrate|investigate|debug|monitor|coordinate|follow\s*up|",
    r"track|resolve|complete|deliver|handle|settle",
    r")"
);

fn unpack_single_turn(item: &Value) -> Result<(Value, Value), String> {
    match item {
        Value::Array(a) => {
            if a.len() != 2 {
                return Err(format!(
                    "ValueError: not enough values to unpack (expected 2, got {})",
                    a.len()
                ));
            }
            Ok((a[0].clone(), a[1].clone()))
        }
        Value::Object(o) => {
            if let Some(t) = o.get("$tuple").and_then(Value::as_array) {
                if t.len() != 2 {
                    return Err(format!(
                        "ValueError: not enough values to unpack (expected 2, got {})",
                        t.len()
                    ));
                }
                Ok((t[0].clone(), t[1].clone()))
            } else {
                let keys: Vec<String> = o.keys().cloned().collect();
                if keys.len() != 2 {
                    return Err(format!(
                        "ValueError: not enough values to unpack (expected 2, got {})",
                        keys.len()
                    ));
                }
                Ok((
                    Value::String(keys[0].clone()),
                    Value::String(keys[1].clone()),
                ))
            }
        }
        Value::String(s) => {
            let chars: Vec<char> = s.chars().collect();
            if chars.len() != 2 {
                return Err(format!(
                    "ValueError: not enough values to unpack (expected 2, got {})",
                    chars.len()
                ));
            }
            Ok((
                Value::String(chars[0].to_string()),
                Value::String(chars[1].to_string()),
            ))
        }
        _ => Err("TypeError: cannot unpack non-iterable object".to_string()),
    }
}

fn raw_turns_vec(turns: &Value) -> Result<Vec<Value>, String> {
    match turns {
        Value::Array(a) => Ok(a.clone()),
        Value::Object(o) => {
            if let Some(t) = o.get("$tuple").and_then(Value::as_array) {
                Ok(t.clone())
            } else {
                Ok(o.keys().map(|k| Value::String(k.clone())).collect())
            }
        }
        Value::String(s) => Ok(s.chars().map(|c| Value::String(c.to_string())).collect()),
        _ => Err("TypeError: object is not iterable".to_string()),
    }
}

fn unpack_turns_iter(turns: &Value) -> Result<Vec<(Value, Value)>, String> {
    let raw_items = raw_turns_vec(turns)?;
    let mut pairs = Vec::with_capacity(raw_items.len());
    for item in &raw_items {
        pairs.push(unpack_single_turn(item)?);
    }
    Ok(pairs)
}

fn require_str(v: &Value) -> Result<&str, String> {
    v.as_str()
        .ok_or_else(|| "AttributeError: object has no attribute 'lower'".to_string())
}

/// Port of `is_placeholder_or_template` (`pipeline_helpers.py:75`).
pub fn is_placeholder_or_template(s: String) -> Result<bool, String> {
    if s.is_empty() {
        return Ok(true);
    }
    if core::contains_leaked_placeholder(s.clone())? {
        return Ok(true);
    }
    static PLACEHOLDERS: &[&str] = &[
        "huraian fakta lengkap",
        "maklum balas, kekangan",
        "ketetapan atau keputusan konkrit",
        "huraian tugasan atau tindakan",
        "pihak, jawatan atau bahagian",
        "tarikh akhir atau status",
        "kenyataan penutup mesyuarat",
        "tujuan mesyuarat dan kenyataan",
        "fakta isu teknikal",
        "tajuk topik perbincangan",
        "keputusan konkrit yang dipersetujui",
        "tindakan susulan yang perlu",
        "ketetapan atau keputusan",
        "seni bina yang dipersetujui",
        "huraian tugas bermula",
        "tajuk agenda utama",
        "perincian fakta agenda",
        "hari sasaran",
        "hari saksiran",
        "sasaran atau status",
        "sasaran sebenar",
        "tidak disebutkan",
        "tidak dinyatakan",
        "tiada maklumat",
        "1-2 poin pembukaan",
        "poin pembukaan pengerusi",
        "tajuk mesyuarat dalam huruf besar",
        "fokus ringkas mesyuarat",
        "senarai nama penutur yang hadir",
    ];
    let low = py_strip(&s).to_lowercase();
    Ok(PLACEHOLDERS.iter().any(|p| low.contains(p)))
}

/// Port of `classify_transcript_turn` (`pipeline_helpers.py:97`).
pub fn classify_transcript_turn(
    utt_text: String,
    explicit_speakers: Vec<String>,
) -> Result<String, String> {
    static RE_WRAP: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"\b(?:mari(?:lah)?\s+(?:kita|syarikat|ahli\s+mesyuarat)\s+(?:mulakan|rumuskan|sahkan|semak|bincangkan)|(?:untuk|bagi|sebagai)\s+tindakan\s+susulan|tindakan\s+susulan\s+utama|langkah\s+seterusnya\s+minggu\s+ini|semak\s+tindakan\s+susulan|terima\s+kasih\s+semua\s+atas|kita\s+jumpa\s+lagi|menamatkan\s+sesi|menangguhkan\s+mesyuarat|ucapan\s+terima\s+kasih|sekian\s+terima\s+kasih|tutup\s+mesyuarat)\b",
        )
    });
    static RE_PASS_ACK: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"^(?:difahami|baik(?:lah)?)(?:\s+(?:tuan|puan|encik|cik)(?:\s+[a-zA-Z]+)?)?[\s.,!]+(?:kedua-duanya|laporan\s+tersebut|semuanya)\s+akan\b",
        )
    });
    static RE_COMMIT: FancySlot = LazyLock::new(|| {
        make_fre(
            r"\b(?:saya(?:\s+(?:pula|juga|sendiri))?|aku|pihak\s+saya|kami(?:\s+(?:pula|juga))?|pasukan\s+(?:saya|kami))\s+akan\s+(?!di[a-z]{3,}\b|bercuti\b|mengambil\s+cuti\b)[a-zA-Z]{3,}|\b(?:saya|aku)(?:\s+(?:pula|juga))?\s+(?:handle|check|fix|hantar|semak|siapkan|update|prepare|send)\s+[a-zA-Z]{2,}",
        )
    });
    static RE_AKAN4: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\bakan\s+[a-zA-Z]{4,}"));
    static RE_CASUAL_VERB: ReSlot =
        LazyLock::new(|| Regex::new(&format!(r"(?i)\b{CASUAL_ACTION_VERB_PAT}\b")));
    static RE_PASS_DL: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"\bakan\s+(?:dihantar|siap|diterbitkan|diselesaikan|dilengkapkan|disahkan)\s+(?:melalui\s+[^.\n]+?\s+|untuk\s+semakan\s+)?(?:selewat-lewatnya|pada|menjelang|sebelum)\b",
        )
    });
    static RE_OPENING: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"^(?:selamat\s+(?:pagi|petang|tengah\s+hari|malam)|assalamualaikum|salam\s+sejahtera|hai\s+semua)\b",
        )
    });
    static RE_LEAD_GREET: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:(?:ok(?:ey|ay)?|baik(?:lah)?|alright|so|jadi|bismillah(?:irrahmanirrahim)?|assalamualaikum(?:\s+warahmatullahi\s+wabarakatuh|\s+dan\s+salam\s+sejahtera)?|salam\s+sejahtera|selamat\s+(?:pagi|petang|tengah\s+hari|malam)|good\s+(?:morning|afternoon|evening)|hai|hello)(?:\s+(?:semua|guys|team|rakan-rakan|kawan-kawan|ahli\s+mesyuarat|tuan-tuan\s+dan\s+puan-puan|(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?|datuk|dato'?)\s+)?[A-Z][a-zA-Z]{1,25}))?[\s,.!]+)+",
        )
    });
    static RE_PURE_WELCOME: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:terima\s+kasih\s+(?:semua|kerana\s+(?:menyertai|hadir|meluangkan|mengaturkan))|apa\s+khabar|selamat\s+datang|mari(?:lah)?\s+kita\s+mulakan\s+(?:mesyuarat|sesi)|tujuan\s+(?:mesyuarat|sesi)\s+(?:hari\s+ini\s+)?adalah|sebagai\s+peringatan[\s,]+tujuan\s+(?:mesyuarat|sesi)|saya\s+[A-Z][a-zA-Z]+[\s,]+(?:arkitek|pengurus|ketua|jurutera|pegawai)|turut\s+serta\s+bersama\s+saya)\b",
        )
    });
    static RE_ROLLCALL_PREP: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:(?:bagi\s+pihak\s+[^,.\n]+,\s*)?(?:saya|kami|pasukan\s+[a-zA-Z]+)(?:\s+(?:pula|juga))?\s+(?:(?:sudah|telah)\s+)?(?:menyediakan|sediakan|menyusun|menyemak|membawa|bawa|menyiapkan|mengumpulkan|bersedia\s+dengan)\s+(?:laporan|penyata|senarai|statistik|data|pecahan|analisis|katalog|rangka|kemas\s+kini|garis\s+masa|status\s+terkini|status\s+pemindahan|audit|polisi|klausa|beberapa\s+papan\s+cerita)\b|(?:papan\s+pemuka|laporan|prototaip)\s+[^.\n]+?\b(?:sudah|telah)\s+(?:dikemas\s+kini|sedia|siap)\s+untuk\s+(?:semakan|dibentangkan)(?:\s+hari\s+ini)?|saya\s+turut\s+serta\s+hari\s+ini\s+untuk\s+menyemak\b)",
        )
    });
    static RE_CONCRETE_TECH: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(?:\d+(?:[.,]\d+)?\s*(?:%|peratus|kes\s+ujian|ujian\s+regresi|ms|milisaat|mb|gb|tb)\b|testflight\b|aab\b|android\s+\d+\b|ios\b|tanpa\s+(?:ralat|pepijat)\s+kritikal\b|migrasi\s+pangkalan\s+data\b)",
        )
    });

    let low_u = py_strip(&utt_text.to_lowercase()).to_string();
    if re(&RE_WRAP)?.is_match(&low_u) {
        return Ok("WRAPUP_TRANSITION".to_string());
    }
    if low_u.ends_with('?') {
        return Ok("QUESTION".to_string());
    }
    if re(&RE_PASS_ACK)?.is_match(&low_u) {
        return Ok("ACTION_PASSIVE_DL".to_string());
    }
    if fre(&RE_COMMIT)?
        .is_match(&low_u)
        .map_err(|e| format!("RuntimeError: {e}"))?
    {
        return Ok("ACTION_COMMITMENT".to_string());
    }
    if ta::resolve_named_assignee_in_text(utt_text.clone(), explicit_speakers, String::new())?
        .is_some()
        && (re(&RE_AKAN4)?.is_match(&utt_text) || re(&RE_CASUAL_VERB)?.is_match(&utt_text))
    {
        return Ok("ACTION_DELEGATION".to_string());
    }
    if re(&RE_PASS_DL)?.is_match(&low_u) {
        return Ok("ACTION_PASSIVE_DL".to_string());
    }
    if re(&RE_OPENING)?.is_match(&low_u) {
        // Strip leading greeting phrase(s) and check if substantive discussion remains;
        // never drop/hide an early technical status report just because it starts with "Selamat pagi".
        let mut rem = py_strip(&utt_text).to_string();
        let lead_re = re(&RE_LEAD_GREET)?;
        for _ in 0..3 {
            let next = py_strip(&lead_re.replace(&rem, "")).to_string();
            if next == rem {
                break;
            }
            rem = next;
        }
        let rem_words = py_split_ws(&rem).len();
        let has_concrete_tech = re(&RE_CONCRETE_TECH)?.is_match(&low_u);
        if rem_words < 5
            || re(&RE_PURE_WELCOME)?.is_match(&rem)
            || (re(&RE_ROLLCALL_PREP)?.is_match(&rem) && !has_concrete_tech)
        {
            return Ok("OPENING_INTRO".to_string());
        }
    }
    Ok("SUBSTANTIVE_DISCUSSION".to_string())
}

/// Port of `is_heading_echo` (`pipeline_helpers.py:140`).
pub fn is_heading_echo(topic_text: String, sub_text: String) -> Result<bool, String> {
    static RE_W3: ReSlot = LazyLock::new(|| Regex::new(r"[a-zA-Z]{3,}"));
    static RE_FACTS: ReSlot = LazyLock::new(|| Regex::new(r"\b\d+(?:[.,]\d+)?%?\b|\b[A-Z]{2,}\b"));

    let t_c = core::clean_common_bm_typos(topic_text)?.to_lowercase();
    let s_c = core::clean_common_bm_typos(sub_text.clone())?.to_lowercase();
    let w_re = re(&RE_W3)?;
    let t_w: HashSet<&str> = w_re.find_iter(&t_c).map(|m| m.as_str()).collect();
    let s_w: HashSet<&str> = w_re.find_iter(&s_c).map(|m| m.as_str()).collect();
    if t_w.is_empty() || s_w.is_empty() {
        return Ok(false);
    }
    let has_facts = re(&RE_FACTS)?.is_match(&sub_text);
    let overlap = t_w.intersection(&s_w).count();
    let min_len = t_w.len().min(s_w.len());
    if (overlap as f64) / (t_w.len() as f64) >= 0.75
        && (!has_facts || s_w.difference(&t_w).count() <= 3)
    {
        return Ok(true);
    }
    if !has_facts && min_len > 0 && ((overlap as f64) / (min_len as f64) >= 0.5 || s_w.len() <= 7) {
        let extra = s_w
            .iter()
            .filter(|w| !TOPIC_STOPWORDS.contains(*w) && !t_w.contains(*w))
            .count();
        if extra <= 1 {
            return Ok(true);
        }
    }
    Ok(false)
}

/// Checks whether `a` and `b` appear within `max_chars` Unicode characters of each other in `haystack`.
fn within_char_distance(haystack: &str, a: &str, b: &str, max_chars: usize) -> bool {
    let a_positions: Vec<(usize, usize)> = haystack
        .match_indices(a)
        .map(|(start, m)| (start, start + m.len()))
        .collect();
    if a_positions.is_empty() {
        return false;
    }
    let b_positions: Vec<(usize, usize)> = haystack
        .match_indices(b)
        .map(|(start, m)| (start, start + m.len()))
        .collect();
    if b_positions.is_empty() {
        return false;
    }
    for &(a_start, a_end) in &a_positions {
        for &(b_start, b_end) in &b_positions {
            if a_end <= b_start && haystack[a_end..b_start].chars().count() <= max_chars {
                return true;
            }
            if b_end <= a_start && haystack[b_end..a_start].chars().count() <= max_chars {
                return true;
            }
        }
    }
    false
}

/// Port of `is_pending_contradiction` (`pipeline_helpers.py:162`).
pub fn is_pending_contradiction(
    decision_str: String,
    transcript_lower: String,
) -> Result<bool, String> {
    static APPROVAL_KW: &[&str] = &["kelulusan", "diluluskan", "meluluskan", "keputusan untuk"];
    static PENDING_ALLOW: &[&str] = &[
        "menunggu kelulusan",
        "tertakluk kepada kelulusan",
        "belum diluluskan",
        "sementara menunggu",
    ];
    static STOP: &[&str] = &[
        "kelulusan",
        "keputusan",
        "untuk",
        "pelaksanaan",
        "persetujuan",
        "mesyuarat",
        "telah",
        "akan",
        "bagi",
        "dan",
        "atau",
        "pada",
        "yang",
        "adalah",
        "ini",
        "itu",
        "sistem",
    ];
    static PENDING_MARKERS: &[&str] = &[
        "menunggu kelulusan",
        "tertakluk kepada kelulusan",
        "belum diluluskan",
        "sementara menunggu",
        "cadangan bajet",
        "permohonan bajet",
    ];
    static RE_A4: ReSlot = LazyLock::new(|| Regex::new(r"[a-z]{4,}"));

    let dec_low = decision_str.to_lowercase();
    if !APPROVAL_KW.iter().any(|k| dec_low.contains(k)) {
        return Ok(false);
    }
    if PENDING_ALLOW.iter().any(|k| dec_low.contains(k)) {
        return Ok(false);
    }
    let content_terms: Vec<&str> = re(&RE_A4)?
        .find_iter(&dec_low)
        .map(|m| m.as_str())
        .filter(|w| !STOP.contains(w))
        .collect();
    if content_terms.is_empty() {
        return Ok(false);
    }
    for term in content_terms {
        for &marker in PENDING_MARKERS {
            if within_char_distance(&transcript_lower, marker, term, 100) {
                return Ok(true);
            }
        }
    }
    Ok(false)
}

/// Port of `polish_sec3_tone_and_tense` (`pipeline_helpers.py:191`).
pub fn polish_sec3_tone_and_tense(
    dec_str: String,
    turns: serde_json::Value,
) -> Result<String, String> {
    if dec_str.is_empty() {
        return Ok(dec_str);
    }
    static RE_DIP1: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\b(?:telah\s+)?diperintahkan\s+untuk\b"));
    static RE_DIP2: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\b(?:telah\s+)?diperintahkan\s+(?:supaya|agar)\b"));
    static RE_MEM1: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)^(?:pengerusi|pihak\s+pengurusan|mesyuarat)\s+memerintahkan\s+(?:untuk)\b")
    });
    static RE_MEM2: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:pengerusi|pihak\s+pengurusan|mesyuarat)\s+memerintahkan\s+(?:supaya|agar)\b",
        )
    });
    static RE_FUTURE: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"\b(?:disasarkan|sasaran|menyasarkan|akan|dirancang|dijadualkan|ditetapkan\s+untuk)\b",
        )
    });
    static RE_COMP: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(?:telah\s+|sudah\s+)?(selesai|siap|diselesaikan)\s+(pada|menjelang|sebelum)\b",
        )
    });
    static RE_TOK4: ReSlot = LazyLock::new(|| Regex::new(r"[a-z0-9]{4,}"));
    static RE_TARGET_TR: ReSlot =
        LazyLock::new(|| Regex::new(r"\b(?:sasarkan|menyasarkan|disasarkan|sasaran|bilakah)\b"));
    static RE_DONE_TR: ReSlot =
        LazyLock::new(|| Regex::new(r"\b(?:telah|sudah)\s+(?:selesai|siap|diselesaikan)\b"));
    static RE_FIX1: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)\b(?:telah\s+|sudah\s+)?(selesai|siap)\s+(pada|menjelang|sebelum)\b")
    });
    static RE_FIX2: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)\b(?:telah\s+|sudah\s+)?diselesaikan\s+(pada|menjelang|sebelum)\b")
    });

    let mut out = py_strip(&dec_str).to_string();
    out = re(&RE_DIP1)?
        .replace_all(&out, "diputuskan untuk")
        .into_owned();
    out = re(&RE_DIP2)?
        .replace_all(&out, "ditetapkan supaya")
        .into_owned();
    out = re(&RE_MEM1)?
        .replace_all(&out, "Diputuskan untuk")
        .into_owned();
    out = re(&RE_MEM2)?
        .replace_all(&out, "Ditetapkan supaya")
        .into_owned();

    let low_o = out.to_lowercase();
    let has_future = re(&RE_FUTURE)?.is_match(&low_o);
    if re(&RE_COMP)?.is_match(&out) && !has_future {
        let tok_re = re(&RE_TOK4)?;
        let dec_toks: HashSet<&str> = tok_re
            .find_iter(&low_o)
            .map(|m| m.as_str())
            .filter(|t| {
                !DEDUP_FUNCTION_WORDS.contains(t)
                    && !matches!(*t, "selesai" | "siap" | "diselesaikan")
            })
            .collect();
        let mut target_framed = false;
        let mut completed_in_tr = false;
        let r_tgt = re(&RE_TARGET_TR)?;
        let r_done = re(&RE_DONE_TR)?;
        for (_, u_val) in unpack_turns_iter(&turns)? {
            let u_low = require_str(&u_val)?.to_lowercase();
            let u_toks: HashSet<&str> = tok_re.find_iter(&u_low).map(|m| m.as_str()).collect();
            if !dec_toks.is_empty() && dec_toks.intersection(&u_toks).next().is_some() {
                if r_tgt.is_match(&u_low) {
                    target_framed = true;
                }
                if r_done.is_match(&u_low) {
                    completed_in_tr = true;
                }
            }
        }
        if target_framed && !completed_in_tr {
            out = re(&RE_FIX1)?.replace(&out, "disasarkan $1 $2").into_owned();
            out = re(&RE_FIX2)?
                .replace(&out, "disasarkan untuk diselesaikan $1")
                .into_owned();
        }
    }
    if !out.is_empty() {
        out = capitalize_first(&out);
    }
    Ok(out)
}

/// Port of `find_true_speaker_for_task` (`pipeline_helpers.py:242`).
pub fn find_true_speaker_for_task(
    task_text: String,
    fallback_spk: String,
    raw_task_uncleaned: String,
    turns: serde_json::Value,
    explicit_speakers: Vec<String>,
) -> Result<String, String> {
    static RE_TERM: ReSlot = LazyLock::new(|| Regex::new(r"[a-zA-Z_][a-zA-Z0-9_/.-]{3,}"));
    static RE_PAREN: ReSlot = LazyLock::new(|| Regex::new(r"\([^\n]*?\)"));

    let probe = if !raw_task_uncleaned.is_empty() {
        raw_task_uncleaned
    } else {
        task_text.clone()
    };
    if let Some(named) =
        ta::resolve_named_assignee_in_text(probe, explicit_speakers.clone(), String::new())?
    {
        return Ok(named);
    }

    let term_re = re(&RE_TERM)?;
    let task_low = task_text.to_lowercase();
    let task_terms: HashSet<&str> = term_re
        .find_iter(&task_low)
        .map(|m| m.as_str())
        .filter(|t| !COMMON_ACTION_STOPWORDS.contains(t))
        .collect();
    if task_terms.is_empty() {
        return Ok(fallback_spk);
    }

    let pairs = unpack_turns_iter(&turns)?;
    let paren_re = re(&RE_PAREN)?;
    let fallback_clean = py_strip(&paren_re.replace_all(&fallback_spk, "")).to_lowercase();
    let fallback_tokens: Vec<&str> = py_split_ws(&fallback_clean)
        .into_iter()
        .filter(|p| p.chars().count() > 2 && !matches!(*p, "encik" | "puan" | "cik" | "tuan"))
        .collect();

    let mut fallback_overlap = 0usize;
    let mut parsed_turns: Vec<(String, String)> = Vec::with_capacity(pairs.len());
    for (spk_v, utt_v) in pairs {
        let spk = require_str(&spk_v)?.to_string();
        let utt = require_str(&utt_v)?.to_string();
        let spk_clean = py_strip(&paren_re.replace_all(&spk, "")).to_lowercase();
        if fallback_tokens.iter().any(|tok| spk_clean.contains(*tok)) {
            let delegated_to =
                ta::detect_delegated_target(utt.clone(), spk.clone(), explicit_speakers.clone())?;
            if delegated_to.is_none() {
                let utt_low = utt.to_lowercase();
                let utt_terms: HashSet<&str> = term_re
                    .find_iter(&utt_low)
                    .map(|m| m.as_str())
                    .filter(|t| !COMMON_ACTION_STOPWORDS.contains(t))
                    .collect();
                fallback_overlap =
                    fallback_overlap.max(task_terms.intersection(&utt_terms).count());
            }
        }
        parsed_turns.push((spk, utt));
    }

    let mut best_spk = fallback_spk.clone();
    let mut best_overlap = 0usize;
    let mut best_turn_delegated_to: Option<String> = None;

    for (spk, utt) in parsed_turns {
        let utt_low = utt.to_lowercase();
        let utt_terms: HashSet<&str> = term_re
            .find_iter(&utt_low)
            .map(|m| m.as_str())
            .filter(|t| !COMMON_ACTION_STOPWORDS.contains(t))
            .collect();
        let overlap = task_terms.intersection(&utt_terms).count();
        if overlap > best_overlap {
            let delegated_to =
                ta::detect_delegated_target(utt, spk.clone(), explicit_speakers.clone())?;
            let target_spk = delegated_to.clone().unwrap_or(spk);
            best_overlap = overlap;
            best_spk = target_spk;
            best_turn_delegated_to = delegated_to;
        }
    }

    let threshold = if task_terms.len() >= 2 { 2 } else { 1 };
    if best_overlap >= threshold
        && let Some(del) = best_turn_delegated_to
    {
        return Ok(del);
    }
    if best_overlap >= threshold && best_overlap > fallback_overlap {
        return Ok(best_spk);
    }
    Ok(fallback_spk)
}

/// Port of `grounded_deadline_for_task` (`pipeline_helpers.py:295`).
pub fn grounded_deadline_for_task(
    task_text: String,
    assignee: String,
    turns: serde_json::Value,
    explicit_speakers: Vec<String>,
    closing_recap_start_idx: i64,
) -> Result<serde_json::Value, String> {
    static GENERIC_ACTION_TERMS: &[&str] = &[
        "menghantar",
        "menyediakan",
        "menyemak",
        "menyiapkan",
        "memastikan",
        "melengkapkan",
        "mengemas",
        "membuat",
        "menjalankan",
        "melaksanakan",
        "mengedarkan",
        "memulakan",
        "laporan",
        "dokumen",
        "sistem",
        "pasukan",
        "projek",
        "semakan",
        "tugasan",
        "tindakan",
        "perkara",
        "maklumat",
        "update",
        "status",
        "check",
        "send",
        "prepare",
        "review",
    ];
    static RE_TERM: ReSlot = LazyLock::new(|| Regex::new(r"[a-zA-Z_][a-zA-Z0-9_/.-]{3,}"));
    static RE_PAREN: ReSlot = LazyLock::new(|| Regex::new(r"\([^\n]*?\)"));
    static RE_DL: FancySlot = LazyLock::new(|| {
        make_fre(
            r"(?i)\b(?:(?:(?:pada|menjelang|selewat-lewatnya|sebelum)\s+)?(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|jumat|sabtu|ahad|esok(?:\s+(?:pagi|petang))?|lusa(?:\s+(?:pagi|petang))?|minggu\s+pertama\s+bulan\s+(?:hadapan|depan)|akhir\s+bulan(?:\s+(?:hadapan|depan|ini))?|hujung\s+(?:bulan|minggu)(?:\s+(?:ini|depan|hadapan))?|minggu\s+(?:depan|hadapan)|bulan\s+(?:depan|hadapan))(?:\s+(?:minggu\s+)?(?:depan|hadapan|berikutnya)|(?:\s+(?:pagi|tengah\s+hari|petang|malam))|\s+ini)?|(?:(?:pada|menjelang|selewat-lewatnya|sebelum|dalam)\s+(?:minggu\s+ini|bulan\s+ini))|(?:(?:by|before|on)\s+)?(?:tomorrow(?:\s+(?:morning|afternoon|evening))?|next\s+(?:week|month)|end\s+of\s+(?:the\s+)?(?:week|month))|(?:(?:menjelang|sebelum|selewat-lewatnya|pada)\s+)?(?:jam|pukul)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam)(?:\s+(?:hari\s+)?ini)?|(?:(?:menjelang|sebelum|selewat-lewatnya|pada)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam)(?:\s+(?:hari\s+)?ini)?)|(?:(?:by|before|at)\s+)?\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)(?:\s+(?:today|hari\s+ini))?|(?:(?:menjelang|sebelum|selewat-lewatnya|pada)\s+)?(?:petang\s+ini|malam\s+ini|tengah\s+hari\s+ini)|(?:(?:menjelang|sebelum|selewat-lewatnya|pada)\s+hari\s+ini(?:\s+(?:pagi|tengah\s+hari|petang|malam))?)|(?:\bakan\s+(?:siap|selesai|diterbitkan|dihantar|dilengkapkan|dikongsikan|disiapkan|diserahkan)\s+(?:pada\s+)?hari\s+ini(?:\s+(?:pagi|tengah\s+hari|petang|malam))?)|(?:hari\s+ini(?=\s*[.,;!?]|$)))\b",
        )
    });

    let paren_re = re(&RE_PAREN)?;
    let term_re = re(&RE_TERM)?;
    let clean_assignee = py_strip(&paren_re.replace_all(&assignee, "")).to_lowercase();
    let assignee_tokens: Vec<&str> = py_split_ws(&clean_assignee)
        .into_iter()
        .filter(|p| p.chars().count() > 2 && !matches!(*p, "encik" | "puan" | "cik" | "tuan"))
        .collect();
    let task_low = task_text.to_lowercase();
    let task_terms: HashSet<&str> = term_re
        .find_iter(&task_low)
        .map(|m| m.as_str())
        .filter(|t| !COMMON_ACTION_STOPWORDS.contains(t))
        .collect();

    let turns_is_empty = match &turns {
        Value::Null | Value::Bool(false) => true,
        Value::Number(n) => n.as_f64().is_some_and(|x| x == 0.0),
        Value::String(s) => s.is_empty(),
        Value::Array(a) => a.is_empty(),
        Value::Object(o) => {
            if let Some(t) = o.get("$tuple").and_then(Value::as_array) {
                t.is_empty()
            } else {
                o.is_empty()
            }
        }
        _ => false,
    };
    if task_terms.is_empty() || turns_is_empty {
        return Ok(json!({"$tuple": ["", false]}));
    }

    let specific_task_terms: HashSet<&str> = task_terms
        .iter()
        .copied()
        .filter(|t| !GENERIC_ACTION_TERMS.contains(t))
        .collect();

    let raw_items = raw_turns_vec(&turns)?;
    let mut parsed_turns: Vec<(String, String)> = Vec::with_capacity(raw_items.len());

    let mut best_idx: Option<usize> = None;
    let mut best_ov = 0usize;
    let mut best_spec_ov = 0usize;
    let mut best_rank: (i64, i64, i64, i64) = (-1, -1, -1, -1);

    for (idx_t, raw_item) in raw_items.iter().enumerate() {
        let (spk_v, utt_v) = unpack_single_turn(raw_item)?;
        let spk = spk_v
            .as_str()
            .ok_or_else(|| "TypeError: expected string or bytes-like object".to_string())?
            .to_string();
        let utt = utt_v
            .as_str()
            .ok_or_else(|| "TypeError: 'int' object is not an instance of 'str'".to_string())?
            .to_string();
        parsed_turns.push((spk.clone(), utt.clone()));
        let spk_clean = py_strip(&paren_re.replace_all(&spk, "")).to_lowercase();
        let delegated_to =
            ta::detect_delegated_target(utt.clone(), spk.clone(), explicit_speakers.clone())?;
        let is_own =
            assignee_tokens.iter().any(|tok| spk_clean.contains(*tok)) && delegated_to.is_none();
        let utt_low = utt.to_lowercase();
        let is_del = delegated_to.as_ref().is_some_and(|d| {
            let d_low = d.to_lowercase();
            assignee_tokens.iter().any(|tok| d_low.contains(*tok))
        }) || assignee_tokens.iter().any(|tok| utt_low.contains(*tok));
        if !(is_own || is_del) {
            continue;
        }
        let utt_terms: HashSet<&str> = term_re
            .find_iter(&utt_low)
            .map(|m| m.as_str())
            .filter(|t| !COMMON_ACTION_STOPWORDS.contains(t))
            .collect();
        let ov = task_terms.intersection(&utt_terms).count();
        let spec_ov = if !specific_task_terms.is_empty() {
            specific_task_terms.intersection(&utt_terms).count()
        } else {
            ov
        };
        let is_recap = if (idx_t as i64) >= closing_recap_start_idx {
            1
        } else {
            let cls = classify_transcript_turn(utt.clone(), explicit_speakers.clone())?;
            i64::from(matches!(
                cls.as_str(),
                "ACTION_COMMITMENT" | "ACTION_DELEGATION" | "ACTION_PASSIVE_DL"
            ))
        };
        let rank = (spec_ov as i64, ov as i64, is_recap, idx_t as i64);
        if ov > 0 && rank > best_rank {
            best_rank = rank;
            best_ov = ov;
            best_spec_ov = spec_ov;
            best_idx = Some(idx_t);
        }
    }

    let threshold = if task_terms.len() >= 2 { 2 } else { 1 };
    let Some(b_idx) = best_idx else {
        return Ok(json!({"$tuple": ["", false]}));
    };
    if best_ov < threshold {
        return Ok(json!({"$tuple": ["", false]}));
    }
    if !specific_task_terms.is_empty() && best_spec_ov < 1 {
        return Ok(json!({"$tuple": ["", false]}));
    }
    if task_terms.len() >= 4
        && !specific_task_terms.is_empty()
        && best_spec_ov < 2
        && ((best_ov as f64) / (task_terms.len() as f64)) < 0.35
    {
        return Ok(json!({"$tuple": ["", false]}));
    }

    let (b_spk, b_utt) = &parsed_turns[b_idx];
    let mut cluster_utts: Vec<&str> = vec![b_utt.as_str()];
    let b_del =
        ta::detect_delegated_target(b_utt.clone(), b_spk.clone(), explicit_speakers.clone())?;
    if b_del.is_some() && b_idx + 1 < parsed_turns.len() {
        let (n_spk, n_utt) = &parsed_turns[b_idx + 1];
        let n_low = n_spk.to_lowercase();
        if assignee_tokens.iter().any(|tok| n_low.contains(*tok)) {
            cluster_utts = vec![n_utt.as_str(), b_utt.as_str()];
        }
    } else if b_idx > 0 {
        let (p_spk, p_utt) = &parsed_turns[b_idx - 1];
        let p_del =
            ta::detect_delegated_target(p_utt.clone(), p_spk.clone(), explicit_speakers.clone())?;
        if p_del.as_ref().is_some_and(|d| {
            let d_low = d.to_lowercase();
            assignee_tokens.iter().any(|tok| d_low.contains(*tok))
        }) {
            cluster_utts.push(p_utt.as_str());
        }
    }

    let dl_re = fre(&RE_DL)?;
    let mut best_dl = String::new();
    for c_utt in cluster_utts {
        let mut c_sents = Vec::new();
        for sc in core::split_sentences(c_utt.to_string())? {
            if !core::is_question_or_transition_sentence(sc.clone())? {
                c_sents.push(sc);
            }
        }
        if c_sents.is_empty() {
            c_sents.push(c_utt.to_string());
        }
        let mut sent_scores: Vec<(usize, usize, String)> = Vec::with_capacity(c_sents.len());
        let mut max_pair = (0usize, 0usize);
        for sc in &c_sents {
            let sc_low = sc.to_lowercase();
            let s_terms: HashSet<&str> = term_re
                .find_iter(&sc_low)
                .map(|m| m.as_str())
                .filter(|t| !COMMON_ACTION_STOPWORDS.contains(t))
                .collect();
            let s_ov = s_terms.intersection(&task_terms).count();
            let s_spec = if !specific_task_terms.is_empty() {
                s_terms.intersection(&specific_task_terms).count()
            } else {
                s_ov
            };
            if (s_spec, s_ov) > max_pair {
                max_pair = (s_spec, s_ov);
            }
            sent_scores.push((s_spec, s_ov, sc.clone()));
        }

        let target_sents: Vec<String> = if max_pair.1 > 0 {
            sent_scores
                .into_iter()
                .filter(|(sp, ov, _)| (*sp, *ov) == max_pair)
                .map(|(_, _, sc)| sc)
                .collect()
        } else if c_utt != b_utt.as_str() && c_sents.len() == 1 {
            c_sents
        } else {
            Vec::new()
        };

        for sc in target_sents {
            let masked = core::mask_non_deadline_temporal_tokens(sc)?;
            if let Some(dm) = dl_re
                .find(&masked)
                .map_err(|e| format!("RuntimeError: {e}"))?
            {
                let cand_d = core::format_deadline_text(dm.as_str().to_string())?;
                if cand_d.chars().count() > best_dl.chars().count() {
                    best_dl = cand_d;
                }
            }
        }
    }

    Ok(json!({"$tuple": [best_dl, true]}))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_placeholder_and_echo() {
        assert!(is_placeholder_or_template("<TAJUK_TOPIK>".into()).unwrap_or(false));
        assert!(is_heading_echo("Semakan Bajet".into(), "Semakan bajet".into()).unwrap_or(false));
    }

    #[test]
    fn test_turn_and_pending() {
        let cls = classify_transcript_turn(
            "Saya akan hantar laporan kewangan esok.".into(),
            vec!["Ali".into()],
        )
        .unwrap_or_default();
        assert_eq!(cls, "ACTION_COMMITMENT");
        assert!(
            is_pending_contradiction(
                "Kelulusan pembelian pelayan telah diluluskan.".into(),
                "pembelian pelayan masih menunggu kelulusan lembaga.".into()
            )
            .unwrap_or(false)
        );
    }

    #[test]
    fn test_greeting_with_technical_report_is_substantive() {
        let pure_greet = classify_transcript_turn(
            "Selamat pagi semua, terima kasih kerana menyertai mesyuarat pagi ini.".into(),
            vec!["Pengerusi".into()],
        )
        .unwrap_or_default();
        assert_eq!(pure_greet, "OPENING_INTRO");

        let tech_report = classify_transcript_turn(
            "Selamat pagi semua. Bagi modul iOS versi 3.2, ujian regresi sudah mencapai 98% dan tiada pepijat kritikal.".into(),
            vec!["Nadia".into()],
        )
        .unwrap_or_default();
        assert_eq!(tech_report, "SUBSTANTIVE_DISCUSSION");

        let hai_report = classify_transcript_turn(
            "Hai semua, status pelayan backend stabil dengan masa tindak balas 120ms.".into(),
            vec!["Farid".into()],
        )
        .unwrap_or_default();
        assert_eq!(hai_report, "SUBSTANTIVE_DISCUSSION");

        let rollcall_prep = classify_transcript_turn(
            "Selamat pagi Puan Marina. Saya sudah menyediakan laporan ketersediaan pelayan bagi suku ketiga.".into(),
            vec!["Kamal".into()],
        )
        .unwrap_or_default();
        assert_eq!(rollcall_prep, "OPENING_INTRO");
    }
}
