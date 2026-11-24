//! The Rust port of `topic_actions.py`.
//!
//! 100% safe Rust (`#![forbid(unsafe_code)]`), reusing `plaud_shared::{minutes_core, dialogue_pronouns}`.

#![forbid(unsafe_code)]

use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::sync::LazyLock;

use plaud_shared::dialogue_pronouns as dp;
use plaud_shared::minutes_core as core;
use regex::{Captures, Regex};
use serde_json::{Value, json};

type ReSlot = LazyLock<Result<Regex, regex::Error>>;
type QuarterRule = (Regex, &'static str, &'static str);
type DirRule = (&'static str, Regex, Regex);
type NeuRule = (&'static str, Regex);

fn re(slot: &'static ReSlot) -> Result<&'static Regex, String> {
    slot.as_ref().map_err(|e| format!("RuntimeError: {e}"))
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

fn extract_turn_pair(item: &Value) -> Result<(String, String), String> {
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
    let spk = elems[0]
        .as_str()
        .ok_or_else(|| "TypeError: expected str".to_string())?
        .to_string();
    let utt = elems[1]
        .as_str()
        .ok_or_else(|| "TypeError: expected str".to_string())?
        .to_string();
    Ok((spk, utt))
}

/// Port of `strip_ungrounded_status_tags` (`topic_actions.py:27`).
pub fn strip_ungrounded_status_tags(
    bullet: String,
    turns_list: serde_json::Value,
    transcript_low: String,
) -> Result<String, String> {
    static RE_TAG: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\s*\(\s*(diluluskan|disahkan|ditolak|selesai|dipersetujui|muktamad|approved|confirmed|rejected|completed)\s*\)",
        )
    });
    static RE_TOK3: ReSlot = LazyLock::new(|| Regex::new(r"[a-z0-9]{3,}"));
    static RE_SP_PUNCT: ReSlot = LazyLock::new(|| Regex::new(r"\s+([.,;:])"));
    static RE_SP2: ReSlot = LazyLock::new(|| Regex::new(r"\s{2,}"));

    let tag_re = re(&RE_TAG)?;
    if bullet.is_empty() || !bullet.contains('(') || !tag_re.is_match(&bullet) {
        return Ok(bullet);
    }

    let bullet_wo_tags = py_strip(&tag_re.replace_all(&bullet, "")).to_lowercase();
    let tok_re = re(&RE_TOK3)?;
    let bullet_toks: HashSet<&str> = tok_re
        .find_iter(&bullet_wo_tags)
        .map(|m| m.as_str())
        .filter(|t| !DEDUP_FUNCTION_WORDS.contains(t))
        .collect();

    let mut matched_turn_low = String::new();
    let turn_items: Option<&[Value]> = match &turns_list {
        Value::Array(a) => Some(a.as_slice()),
        Value::Object(o) => o.get("$tuple").and_then(Value::as_array).map(Vec::as_slice),
        _ => None,
    };
    if let Some(items) = turn_items
        && !items.is_empty()
        && !bullet_toks.is_empty()
    {
        let mut best_ov = 0usize;
        for item in items {
            let (_, u_t) = extract_turn_pair(item)?;
            let u_low = u_t.to_lowercase();
            let u_toks: HashSet<&str> = tok_re
                .find_iter(&u_low)
                .map(|m| m.as_str())
                .filter(|t| !DEDUP_FUNCTION_WORDS.contains(t))
                .collect();
            let ov = bullet_toks.intersection(&u_toks).count();
            if ov > best_ov {
                best_ov = ov;
                matched_turn_low = u_low;
            }
        }
    }

    let check_text = if !matched_turn_low.is_empty() {
        matched_turn_low.as_str()
    } else {
        transcript_low.as_str()
    };

    let mut cleaned = tag_re
        .replace_all(&bullet, |caps: &Captures<'_>| {
            let tag_word = py_strip(caps.get(1).map(|m| m.as_str()).unwrap_or("")).to_lowercase();
            if !check_text.is_empty()
                && let Ok(word_re) = Regex::new(&format!(r"\b{}\b", regex::escape(&tag_word)))
                && word_re.is_match(check_text)
            {
                return caps.get(0).map(|m| m.as_str()).unwrap_or("").to_string();
            }
            String::new()
        })
        .into_owned();
    cleaned = re(&RE_SP_PUNCT)?.replace_all(&cleaned, "$1").into_owned();
    cleaned = py_strip(&re(&RE_SP2)?.replace_all(&cleaned, " ")).to_string();
    Ok(cleaned)
}

/// Port of `strip_leading_pic_name` (`topic_actions.py:69`).
pub fn strip_leading_pic_name(task_str: String, assignee: String) -> Result<String, String> {
    if task_str.is_empty() || assignee.is_empty() {
        return Ok(task_str);
    }
    static RE_PAREN: ReSlot = LazyLock::new(|| Regex::new(r"\([^\n]*?\)"));
    static HONORIFICS: &[&str] = &[
        "encik", "puan", "cik", "tuan", "dr", "dr.", "prof", "prof.", "datuk", "dato", "dato'",
        "tan", "sri",
    ];
    static NON_VERB: &[&str] = &[
        "dan", "atau", "serta", "dengan", "bersama", "kepada", "daripada", "untuk", "bagi", "di",
        "ke",
    ];

    let s = py_strip(&task_str);
    if s.is_empty() || assignee.to_lowercase().contains("tidak dinyatakan") {
        return Ok(s.to_string());
    }
    let clean_pic = py_strip(&re(&RE_PAREN)?.replace_all(&assignee, "")).to_string();
    if clean_pic.is_empty() {
        return Ok(s.to_string());
    }

    let parts = py_split_ws(&clean_pic);
    let bare_parts: Vec<&str> = parts
        .iter()
        .copied()
        .filter(|p| {
            let trimmed = p.to_lowercase();
            let no_dot = trimmed.trim_end_matches('.');
            !HONORIFICS.contains(&no_dot)
        })
        .collect();

    let mut candidates = vec![clean_pic.clone()];
    if !bare_parts.is_empty() {
        let bare_full = bare_parts.join(" ");
        if bare_full.to_lowercase() != clean_pic.to_lowercase() {
            candidates.push(bare_full.clone());
        }
        if bare_parts[0].chars().count() >= 3
            && bare_parts[0].to_lowercase() != bare_full.to_lowercase()
        {
            candidates.push(bare_parts[0].to_string());
        }
    }
    candidates.sort_by_key(|c| std::cmp::Reverse(c.chars().count()));

    thread_local! {
        static PIC_RE_CACHE: RefCell<HashMap<String, Regex>> = RefCell::new(HashMap::new());
    }
    let s_low = s.to_lowercase();
    for cand in candidates {
        if !s_low.contains(&cand.to_lowercase()) {
            continue;
        }
        let captured = PIC_RE_CACHE.with(|cache| -> Result<Option<String>, String> {
            let mut map = cache.borrow_mut();
            let pat = if let Some(existing) = map.get(&cand) {
                existing
            } else {
                let pat_str = format!(
                    r"(?i)^(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?|datuk|dato'?|tan\s+sri)\s+)?{}(?:\s*\([^)]*\))?(?:\s+(?:pula|juga|perlu|hendaklah|mesti|akan|kena|tolong|boleh))?[\s,:-]+([^\n]+)$",
                    regex::escape(&cand)
                );
                let compiled = Regex::new(&pat_str).map_err(|e| format!("RuntimeError: {e}"))?;
                map.entry(cand.clone()).or_insert(compiled)
            };
            Ok(pat
                .captures(s)
                .and_then(|m| m.get(1).map(|g| py_strip(g.as_str()).to_string())))
        })?;
        if let Some(rem) = captured {
            let rem_words = py_split_ws(&rem);
            if rem_words.len() >= 2 && !NON_VERB.contains(&rem_words[0].to_lowercase().as_str()) {
                return Ok(capitalize_first(&rem));
            }
        }
    }
    Ok(s.to_string())
}

/// Port of `action_task_richness_key` (`topic_actions.py:112`).
pub fn action_task_richness_key(task_str: String) -> Result<serde_json::Value, String> {
    static RE_W: ReSlot = LazyLock::new(|| Regex::new(r"[a-zA-Z0-9]+"));
    static RE_P1: ReSlot = LazyLock::new(|| Regex::new(r"^di[a-z]{3,}\b"));
    static RE_P2: ReSlot = LazyLock::new(|| Regex::new(r"\bakan\s+di[a-z]{3,}\b"));
    static RE_P3: ReSlot = LazyLock::new(|| Regex::new(r"\bakan\s+(?:siap|selesai)\b"));
    static RE_ACTIVE: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"^(?:me[a-z]{3,}|ber[a-z]{3,}|siapkan|sediakan|hantar|serahkan|kemas\s+kini|draf|laksana|selaras|selaraskan|susun|semak|edarkan|lancarkan|lengkapkan|selesaikan|muktamadkan|bentangkan|apply|prepare|send|update|finalize|complete|draft|review|submit|share|coordinate)\b",
        )
    });

    let low = py_strip(&task_str).to_lowercase();
    let words_count = re(&RE_W)?
        .find_iter(&low)
        .filter(|m| m.as_str().chars().count() >= 2)
        .count();
    let is_anaphoric = low.contains("tersebut")
        || low.contains("kedua-duanya")
        || low.contains("disahkan melalui")
        || low.starts_with("siap ");
    let is_passive =
        re(&RE_P1)?.is_match(&low) || re(&RE_P2)?.is_match(&low) || re(&RE_P3)?.is_match(&low);
    let is_active_verb = re(&RE_ACTIVE)?.is_match(&low);
    let is_adequate = words_count >= 4;

    Ok(json!({
        "$tuple": [
            i64::from(is_adequate),
            i64::from(!is_anaphoric),
            i64::from(!is_passive),
            i64::from(is_active_verb),
            words_count as i64,
            task_str.chars().count() as i64,
        ]
    }))
}

fn py_str_val(v: &Value) -> String {
    match v {
        Value::Null => "None".to_string(),
        Value::Bool(true) => "True".to_string(),
        Value::Bool(false) => "False".to_string(),
        Value::String(s) => s.clone(),
        Value::Number(n) => n.to_string(),
        other => other.to_string(),
    }
}

fn is_truthy(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64().is_some_and(|x| x != 0.0),
        Value::String(s) => !s.is_empty(),
        Value::Array(a) => !a.is_empty(),
        Value::Object(o) => !o.is_empty(),
    }
}

/// Port of `validate_raw_action_items` (`topic_actions.py:144`).
pub fn validate_raw_action_items(
    raw_actions: serde_json::Value,
) -> Result<serde_json::Value, String> {
    static RE_NON_ALNUM: ReSlot = LazyLock::new(|| Regex::new(r"[^a-z0-9]"));
    let Value::Array(items) = raw_actions else {
        return Ok(json!({"$tuple": [false, "invalid_type"]}));
    };
    if items.is_empty() {
        return Ok(json!({"$tuple": [true, "empty"]}));
    }

    let re_non = re(&RE_NON_ALNUM)?;
    let mut seen_tasks = HashSet::new();
    for item in items {
        let Some(obj) = item.as_object() else {
            continue;
        };
        if obj.len() == 1
            && obj.keys().next().is_some_and(|k| {
                matches!(
                    k.as_str(),
                    "$tuple" | "$set" | "$bytes" | "$int" | "$float" | "$num" | "$dict"
                )
            })
        {
            continue;
        }
        let chosen = obj
            .get("tindakan")
            .filter(|v| is_truthy(v))
            .or_else(|| obj.get("task").filter(|v| is_truthy(v)));
        let t = chosen
            .map(|v| py_strip(&py_str_val(v)).to_string())
            .unwrap_or_default();
        let t40: String = t.chars().take(40).collect();
        if core::is_action_placeholder_leak(t.clone())? {
            return Ok(json!({"$tuple": [false, format!("placeholder_leak:{t40}")]}));
        }
        if core::is_invalid_or_bare_action_task(t.clone())? {
            return Ok(json!({"$tuple": [false, format!("invalid_or_bare_task:{t40}")]}));
        }
        let low = t.to_lowercase();
        let norm_t = re_non.replace_all(&low, "").into_owned();
        if norm_t.len() >= 6 && !seen_tasks.insert(norm_t) {
            return Ok(json!({"$tuple": [false, format!("duplicate_identical_tasks:{t40}")]}));
        }
    }
    Ok(json!({"$tuple": [true, "ok"]}))
}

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

/// Port of `resolve_named_assignee_in_text` (`topic_actions.py:185`).
pub fn resolve_named_assignee_in_text(
    text: String,
    explicit_speakers: Vec<String>,
    exclude_speaker: String,
) -> Result<Option<String>, String> {
    if text.is_empty() || explicit_speakers.is_empty() {
        return Ok(None);
    }
    static RE_PAREN: ReSlot = LazyLock::new(|| Regex::new(r"\([^\n]*?\)"));
    static TITLE_STOP: &[&str] = &[
        "encik", "puan", "cik", "tuan", "dr", "prof", "datuk", "dato", "tan", "sri",
    ];

    thread_local! {
        static ASSIGNEE_RE_CACHE: RefCell<HashMap<String, (Regex, Regex, Regex)>> =
            RefCell::new(HashMap::new());
    }
    let paren_re = re(&RE_PAREN)?;
    let excl_clean = py_strip(&paren_re.replace_all(&exclude_speaker, "")).to_lowercase();
    let text_low = text.to_lowercase();

    for full_sp in explicit_speakers {
        let full_clean = py_strip(&paren_re.replace_all(&full_sp, "")).to_lowercase();
        if full_clean.is_empty() || full_clean == excl_clean {
            continue;
        }
        for tok in py_split_ws(&full_clean) {
            if tok.chars().count() <= 2 || TITLE_STOP.contains(&tok) {
                continue;
            }
            if !text_low.contains(tok) {
                continue;
            }
            let matched = ASSIGNEE_RE_CACHE.with(|cache| -> Result<bool, String> {
                let mut map = cache.borrow_mut();
                let (pat_subj, pat_obj, pat_casual) = if let Some(entry) = map.get(tok) {
                    entry
                } else {
                    let esc = regex::escape(tok);
                    let s_re = Regex::new(&format!(
                        r"(?i)\b(?:encik|puan|cik|tuan|dr\.?|prof\.?)?\s*{esc}\s+(?:pula\s+|juga\s+)?(?:akan|perlu|hendaklah|diminta|ditugaskan|will|shall|to)\s+[a-zA-Z]{{3,}}"
                    ))
                    .map_err(|e| format!("RuntimeError: {e}"))?;
                    let o_re = Regex::new(&format!(
                        r"(?i)\b(?:minta|meminta|arahkan|mengarahkan|tugaskan|menugaskan)\s+(?:encik|puan|cik|tuan|dr\.?|prof\.?)?\s*{esc}\b"
                    ))
                    .map_err(|e| format!("RuntimeError: {e}"))?;
                    let c_re = Regex::new(&format!(
                        r"(?i)(?:^|[.!?;,]\s+|\b(?:dan|lepas\s+tu|then)\s+)(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+)?{esc}(?:\s*\([^)]*\))?(?:\s+(?:pula|juga|kena|tolong|boleh))?\s+{CASUAL_ACTION_VERB_PAT}\b"
                    ))
                    .map_err(|e| format!("RuntimeError: {e}"))?;
                    map.entry(tok.to_string()).or_insert((s_re, o_re, c_re))
                };
                Ok(pat_subj.is_match(&text)
                    || pat_obj.is_match(&text)
                    || pat_casual.is_match(&text))
            })?;
            if matched {
                return Ok(Some(full_sp));
            }
        }
    }
    Ok(None)
}

/// Port of `detect_delegated_target` (`topic_actions.py:228`).
pub fn detect_delegated_target(
    utt: String,
    speaker: String,
    explicit_speakers: Vec<String>,
) -> Result<Option<String>, String> {
    resolve_named_assignee_in_text(utt, explicit_speakers, speaker)
}

/// Port of `derive_neutral_topic_heading` (`topic_actions.py:246`).
pub fn derive_neutral_topic_heading(anchor_utt: String) -> Result<String, String> {
    if anchor_utt.is_empty() {
        return Ok(String::new());
    }
    static RE_START_TOPIC: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(?:(?:mari(?:lah)?\s+)?kita\s+mulakan\s+dengan\s+(?:gambaran\s+keseluruhan\s+)?|(?:sekarang\s+|seterusnya[\s,]+)?(?:mari(?:lah)?\s+)?kita\s+(?:bincang(?:kan)?|lihat|semak|fokus)\s+(?:tentang|mengenai|berkenaan|pada)\s+)([^?.\n]+)",
        )
    });
    static RE_KED: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)\bbagaimanakah\s+((?:kedudukan|status|tahap|prestasi)\s+[^?.\n]+)")
    });
    static RE_SUKU: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\b(suku\s+(?:pertama|kedua|ketiga|keempat|1|2|3|4))\b"));
    static RE_DROP_KED: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)\b(?:kita|syarikat|kami|hari\s+ini|sekarang|tadi|nanti)\b")
    });
    static RE_ATAU_ACR: ReSlot = LazyLock::new(|| Regex::new(r"\s+atau\s+([A-Z]{2,})\b"));
    static RE_YANG_RUN: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)\s+yang\s+(?:dijalankan|dilaksanakan|disebut|dibincangkan)\s+[^\n]*$")
    });
    static RE_DROP_START: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(?:kita|syarikat|kami|tadi|nanti|hari\s+ini|minggu\s+lepas|bulan\s+lalu)\b",
        )
    });
    static RE_HOW: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\bbagaimanakah\s+kita\s+boleh\s+(menyusun|mengurus(?:kan)?|menangani|meningkatkan|mengurangkan)\s+([^?.\n]+)",
        )
    });
    static RE_TANPA: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\s+tanpa\s+[^\n]*$"));
    static RE_DROP_ORG: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\b(?:kita|syarikat|kami)\b"));
    static RE_CAUSE: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)\bapakah\s+(?:faktor|punca)\s+utama\s+yang\s+menyebabkan\s+([^?.\n]+)")
    });
    static RE_CAUSE_TAIL: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\s+(?:meningkat|menurun|bertambah|berkurang)\s+(?:lebih|kurang)\s+daripada\s+[^\n]*$",
        )
    });
    static RE_PATS: LazyLock<Result<Vec<Regex>, regex::Error>> = LazyLock::new(|| {
        Ok(vec![
            Regex::new(
                r"(?i)\bapakah\s+(?:faktor\s+utama\s+di\s+sebalik|punca\s+utama\s+di\s+sebalik|penemuan\s+utama|jurang\s+utama|isu\s+utama)\s+([^?.\n]+)",
            )?,
            Regex::new(r"(?i)\bbagaimana(?:kah)?\s+pula\s+dengan\s+([^?.\n]+)")?,
            Regex::new(
                r"(?i)\b(?:akhir\s+sekali|terakhir|agenda\s+terakhir|perkara\s+terakhir)[\s,]+(?:mengenai|tentang|berkenaan(?:\s+dengan)?|berhubung\s+dengan)\s+([^?,.\n]+)",
            )?,
            Regex::new(r"(?i)\blast\s+(?:agenda|topic|item)[\s,:]+([^?,.\n]+)")?,
            Regex::new(
                r"(?i)^(?:dari\s+segi|berhubung\s+dengan|berkaitan\s+dengan|berkenaan(?:\s+dengan)?|menyentuh\s+tentang|beralih\s+kepada)\s+([^,.\n]{4,75}),",
            )?,
        ])
    });
    static RE_YANG_PAT: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)\s+yang\s+(?:disebut|dikenal\s+pasti|perlu\s+kita\s+tangani)[^\n]*$")
    });
    static RE_DROP_PAT: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\b(?:kita|syarikat|kami|tadi|nanti|hari\s+ini|pula)\b"));
    static RE_UNTUK_SUKU: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\s+untuk\s+(suku\s+(?:pertama|kedua|ketiga|keempat))\b"));

    let u = py_strip(&dp::clean_speaker_prefix(anchor_utt)?).to_string();
    let m_start_topic = re(&RE_START_TOPIC)?.captures(&u);
    let m_ked = re(&RE_KED)?.captures(&u);
    let m_suku = re(&RE_SUKU)?.captures(&u);

    if let Some(mk) = m_ked {
        let mut c = py_strip(mk.get(1).map(|m| m.as_str()).unwrap_or("")).to_string();
        c = core::trim_dangling_heading_tail(c)?;
        c = py_strip(&re(&RE_DROP_KED)?.replace_all(&c, "")).to_string();
        c = re(&RE_ATAU_ACR)?.replace_all(&c, " ($1)").into_owned();
        if let Some(ms) = m_suku {
            let suku = ms.get(1).map(|m| m.as_str()).unwrap_or("");
            if !c.to_lowercase().contains(&suku.to_lowercase()) {
                c = format!("{c} {suku}");
            }
        }
        c = core::trim_dangling_heading_tail(
            collapse_ws(&c)
                .trim_matches([' ', ',', '.', '?', '!'])
                .to_string(),
        )?;
        return core::title_case_malay_heading(c);
    }

    if let Some(mst) = m_start_topic {
        let mut c = py_strip(mst.get(1).map(|m| m.as_str()).unwrap_or("")).to_string();
        c = py_strip(&re(&RE_YANG_RUN)?.replace_all(&c, "")).to_string();
        c = core::trim_dangling_heading_tail(c)?;
        c = py_strip(&re(&RE_DROP_START)?.replace_all(&c, "")).to_string();
        c = re(&RE_ATAU_ACR)?.replace_all(&c, " ($1)").into_owned();
        c = core::trim_dangling_heading_tail(
            collapse_ws(&c)
                .trim_matches([' ', ',', '.', '?', '!'])
                .to_string(),
        )?;
        if py_split_ws(&c).len() >= 2 {
            return core::title_case_malay_heading(c);
        }
    }

    if let Some(mh) = re(&RE_HOW)?.captures(&u) {
        let verb_key = mh.get(1).map(|m| m.as_str()).unwrap_or("").to_lowercase();
        let verb_nom = match verb_key.as_str() {
            "menyusun" => "Penyusunan",
            "mengurus" | "menguruskan" => "Pengurusan",
            "menangani" => "Penanganan",
            "meningkatkan" => "Peningkatan",
            "mengurangkan" => "Pengurangan",
            _ => "Perancangan",
        };
        let mut obj = py_strip(mh.get(2).map(|m| m.as_str()).unwrap_or("")).to_string();
        obj = py_strip(&re(&RE_TANPA)?.replace_all(&obj, "")).to_string();
        obj = py_strip(&re(&RE_DROP_ORG)?.replace_all(&obj, "")).to_string();
        obj = core::trim_dangling_heading_tail(
            collapse_ws(&obj)
                .trim_matches([' ', ',', '.', '?', '!'])
                .to_string(),
        )?;
        if !obj.is_empty() {
            return core::title_case_malay_heading(format!("{verb_nom} {obj}"));
        }
    }

    if let Some(mc) = re(&RE_CAUSE)?.captures(&u) {
        let mut c = py_strip(mc.get(1).map(|m| m.as_str()).unwrap_or("")).to_string();
        c = py_strip(&re(&RE_CAUSE_TAIL)?.replace_all(&c, "")).to_string();
        c = core::trim_dangling_heading_tail(
            collapse_ws(&c)
                .trim_matches([' ', ',', '.', '?', '!'])
                .to_string(),
        )?;
        if py_split_ws(&c).len() >= 2 {
            return core::title_case_malay_heading(format!("Faktor Utama {c}"));
        }
    }

    let pats = RE_PATS.as_ref().map_err(|e| format!("RuntimeError: {e}"))?;
    for pat in pats {
        if let Some(m) = pat.captures(&u) {
            let mut c = py_strip(m.get(1).map(|g| g.as_str()).unwrap_or("")).to_string();
            c = py_strip(&re(&RE_YANG_PAT)?.replace_all(&c, "")).to_string();
            c = core::trim_dangling_heading_tail(c)?;
            c = py_strip(&re(&RE_DROP_PAT)?.replace_all(&c, "")).to_string();
            c = re(&RE_ATAU_ACR)?.replace_all(&c, " ($1)").into_owned();
            c = re(&RE_UNTUK_SUKU)?.replace_all(&c, " $1").into_owned();
            c = core::trim_dangling_heading_tail(
                collapse_ws(&c)
                    .trim_matches([' ', ',', '.', '?', '!'])
                    .to_string(),
            )?;
            if py_split_ws(&c).len() >= 2 {
                return core::title_case_malay_heading(c);
            }
        }
    }
    Ok(String::new())
}

/// Port of `sanitize_topic_heading_framing` (`topic_actions.py:330`).
pub fn sanitize_topic_heading_framing(
    tajuk: String,
    segment_text: String,
    transcript_lower: String,
) -> Result<String, String> {
    if tajuk.is_empty() {
        return Ok(tajuk);
    }
    static DIRECTIONAL: &[&str] = &[
        "kenaikan",
        "penurunan",
        "peningkatan",
        "kemerosotan",
        "masalah",
        "kegagalan",
        "kejayaan",
        "krisis",
        "kejatuhan",
        "kerugian",
    ];
    static NEUTRAL: &[&str] = &[
        "unjuran",
        "peruntukan",
        "pengurusan",
        "semakan",
        "status",
        "pelan",
        "pelaksanaan",
        "kajian",
        "analisis",
        "cadangan",
        "kedudukan",
    ];
    static QUARTERS: LazyLock<Result<Vec<QuarterRule>, regex::Error>> = LazyLock::new(|| {
        Ok(vec![
            (
                Regex::new(r"(?i)\bsuku\s+empat\b")?,
                "suku keempat",
                "Suku Keempat",
            ),
            (
                Regex::new(r"(?i)\bsuku\s+tiga\b")?,
                "suku ketiga",
                "Suku Ketiga",
            ),
            (
                Regex::new(r"(?i)\bsuku\s+dua\b")?,
                "suku kedua",
                "Suku Kedua",
            ),
            (
                Regex::new(r"(?i)\bsuku\s+satu\b")?,
                "suku pertama",
                "Suku Pertama",
            ),
        ])
    });

    let mut s = py_strip(&tajuk).to_string();
    let seg_low = if !segment_text.is_empty() {
        segment_text.to_lowercase()
    } else {
        transcript_lower.to_lowercase()
    };
    let check_q_src = if !transcript_lower.is_empty() {
        transcript_lower.as_str()
    } else {
        seg_low.as_str()
    };

    for (pat_q, check_q, repl_q) in QUARTERS
        .as_ref()
        .map_err(|e| format!("RuntimeError: {e}"))?
    {
        if pat_q.is_match(&s) && check_q_src.contains(check_q) {
            s = pat_q.replace_all(&s, *repl_q).into_owned();
        }
    }

    static DIR_RES: LazyLock<Result<Vec<DirRule>, regex::Error>> = LazyLock::new(|| {
        DIRECTIONAL
            .iter()
            .map(|&w| {
                let esc = regex::escape(w);
                Ok((
                    w,
                    Regex::new(&format!(r"(?i)\b{esc}\b"))?,
                    Regex::new(&format!(r"(?i)^{esc}\s+"))?,
                ))
            })
            .collect()
    });
    static NEU_RES: LazyLock<Result<Vec<NeuRule>, regex::Error>> = LazyLock::new(|| {
        NEUTRAL
            .iter()
            .map(|&w| Ok((w, Regex::new(&format!(r"\b{}\b", regex::escape(w)))?)))
            .collect()
    });

    let dir_res = DIR_RES.as_ref().map_err(|e| format!("RuntimeError: {e}"))?;
    let neu_res = NEU_RES.as_ref().map_err(|e| format!("RuntimeError: {e}"))?;
    for (_, d_re, lead_re) in dir_res {
        if d_re.is_match(&s) && !d_re.is_match(&seg_low) {
            let mut best_n = String::new();
            let mut best_pos = usize::MAX;
            for (n_word, n_re) in neu_res {
                if let Some(m_nw) = n_re.find(&seg_low)
                    && m_nw.start() < best_pos
                {
                    best_pos = m_nw.start();
                    best_n = capitalize_first(n_word);
                }
            }
            if !best_n.is_empty() {
                s = py_strip(&d_re.replace(&s, regex::NoExpand(&best_n))).to_string();
            } else {
                s = py_strip(&lead_re.replace_all(&s, "")).to_string();
            }
        }
    }
    if !s.is_empty() {
        s = capitalize_first(&s);
    }
    Ok(s)
}

struct Seg {
    start_turn: usize,
    anchor_utt: String,
    derived_heading: String,
    turns: Vec<(String, String)>,
    all_turns: Vec<(String, String)>,
}

/// Port of `segment_transcript_into_topics` (`topic_actions.py:368`).
pub fn segment_transcript_into_topics(
    turns: serde_json::Value,
    allow_fallback_chunking: bool,
) -> Result<Vec<serde_json::Value>, String> {
    let items: Vec<Value> = match turns {
        Value::Array(a) => a,
        Value::Object(o) => {
            if let Some(t) = o.get("$tuple").and_then(Value::as_array) {
                t.clone()
            } else if o.len() < 4 {
                return Ok(Vec::new());
            } else {
                return Err("ValueError: cannot unpack dict keys".to_string());
            }
        }
        Value::String(s) => {
            if s.chars().count() < 4 {
                return Ok(Vec::new());
            }
            return Err("ValueError: not enough values to unpack".to_string());
        }
        Value::Null => return Err("TypeError: object of type 'NoneType' has no len()".to_string()),
        Value::Bool(_) => return Err("TypeError: object of type 'bool' has no len()".to_string()),
        Value::Number(_) => return Err("TypeError: object of type 'int' has no len()".to_string()),
    };
    if items.len() < 4 {
        return Ok(Vec::new());
    }

    static RE_TRANS_Q: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(?:(?:mari(?:lah)?\s+)?kita\s+mulakan\s+dengan|(?:sekarang\s+|seterusnya[\s,]+)?(?:mari(?:lah)?\s+)?kita\s+(?:bincang(?:kan)?|lihat|semak|fokus)\s+(?:tentang|mengenai|berkenaan|pada)|bagaimana(?:kah)?\s+pula\s+dengan|(?:akhir\s+sekali|terakhir|agenda\s+terakhir|perkara\s+terakhir)[\s,]+(?:mengenai|tentang|berkenaan(?:\s+dengan)?|berhubung\s+dengan|kita\s+(?:bincang(?:kan)?|lihat|semak))|last\s+(?:agenda|topic|item)[\s,:]+|apakah\s+(?:faktor\s+utama\s+(?:di\s+sebalik|yang\s+menyebabkan)|punca\s+utama\s+(?:di\s+sebalik|yang\s+menyebabkan)|penemuan\s+utama|jurang\s+utama|isu\s+utama)|bagaimanakah\s+(?:kedudukan|status|tahap|prestasi|kita\s+boleh\s+(?:menyusun|mengurus(?:kan)?|menangani))|beralih\s+kepada|seterusnya[\s,]+(?:mari\s+kita|kita\s+bincangkan))\b",
        )
    });
    static RE_PURE_OPENER: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(?:(?:mari(?:lah)?\s+)?kita\s+mulakan\s+dengan|(?:sekarang\s+|seterusnya[\s,]+)?(?:mari(?:lah)?\s+)?kita\s+(?:bincang(?:kan)?|lihat|semak|fokus)\s+(?:tentang|mengenai|berkenaan|pada)|(?:akhir\s+sekali|terakhir|agenda\s+terakhir|perkara\s+terakhir)[\s,]+(?:mengenai|tentang|berkenaan(?:\s+dengan)?|berhubung\s+dengan)|last\s+(?:agenda|topic|item)[\s,:]+)\b",
        )
    });
    static RE_DISC: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:dari\s+segi|berhubung\s+dengan|berkaitan\s+dengan|berkenaan(?:\s+dengan)?|menyentuh\s+tentang|beralih\s+kepada)\s+([^,.\n]{4,75}),",
        )
    });
    static RE_WRAPUP: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)\b(?:mari(?:lah)?\s+(?:kita|syarikat|ahli\s+mesyuarat)\s+(?:rumuskan|sahkan|semak)|(?:rumuskan|sahkan|semak)\s+(?:tugasan|tindakan\s+susulan|pelan\s+tindakan|langkah\s+seterusnya)|(?:untuk|bagi|sebagai)\s+tindakan\s+susulan|tindakan\s+susulan\s+utama|pelan\s+tindakan\s+minggu\s+ini|langkah\s+seterusnya\s+minggu\s+ini|terima\s+kasih\s+semua\s+atas\s+(?:kerjasama|komitmen|dedikasi))\b",
        )
    });
    static RE_GREET: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:selamat\s+(?:pagi|petang|tengah\s+hari|malam)|assalamualaikum|salam\s+sejahtera|hai\s+semua)\b",
        )
    });
    static RE_SHIFT_DROP: ReSlot =
        LazyLock::new(|| Regex::new(r"(?i)\b(?:pula|ini|itu|kita|syarikat)\b"));
    static RE_ALPHA4: ReSlot = LazyLock::new(|| Regex::new(r"[a-zA-Z]{4,}"));
    static RE_NUM: ReSlot = LazyLock::new(|| Regex::new(r"\b\d+(?:[.,]\d+)?\b"));
    static SHIFT_STOP: &[&str] = &[
        "pengurusan",
        "aspek",
        "bahagian",
        "tahap",
        "proses",
        "sistem",
        "pula",
    ];

    let r_trans = re(&RE_TRANS_Q)?;
    let r_opener = re(&RE_PURE_OPENER)?;
    let r_disc = re(&RE_DISC)?;
    let r_wrap = re(&RE_WRAPUP)?;
    let r_greet = re(&RE_GREET)?;
    let r_sdrop = re(&RE_SHIFT_DROP)?;
    let r_alpha4 = re(&RE_ALPHA4)?;
    let r_num = re(&RE_NUM)?;

    let mut segments: Vec<Seg> = Vec::new();
    let mut cur_idx: Option<usize> = None;

    for (idx, raw_item) in items.iter().enumerate() {
        let (spk, utt) = extract_turn_pair(raw_item)?;
        let low_u = py_strip(&utt.to_lowercase()).to_string();
        if idx >= 3 && r_wrap.is_match(&low_u) {
            break;
        }
        if idx == 0
            || (cur_idx.is_none()
                && idx <= 4
                && r_greet.is_match(&low_u)
                && !r_trans.is_match(&low_u))
        {
            continue;
        }

        let is_transition_q = r_trans.is_match(&utt);
        let m_disc = r_disc.captures(&utt);
        let mut is_discourse_shift = false;
        let can_shift =
            cur_idx.is_none() || cur_idx.is_some_and(|ci| segments[ci].turns.len() >= 2);
        if let Some(md) = m_disc
            && can_shift
        {
            let shift_phrase = py_strip(md.get(1).map(|m| m.as_str()).unwrap_or("")).to_lowercase();
            let shift_phrase_clean = py_strip(&r_sdrop.replace_all(&shift_phrase, "")).to_string();
            let shift_words: HashSet<&str> = r_alpha4
                .find_iter(&shift_phrase_clean)
                .map(|m| m.as_str())
                .filter(|w| !SHIFT_STOP.contains(w))
                .collect();
            let existing_seg_text = cur_idx
                .map(|ci| {
                    segments[ci]
                        .all_turns
                        .iter()
                        .map(|(_, u)| u.to_lowercase())
                        .collect::<Vec<_>>()
                        .join(" ")
                })
                .unwrap_or_default();
            let existing_heading_low = cur_idx
                .map(|ci| segments[ci].derived_heading.to_lowercase())
                .unwrap_or_default();
            if shift_words.is_empty() {
                is_discourse_shift = true;
            } else {
                let hits = shift_words
                    .iter()
                    .filter(|w| existing_seg_text.contains(**w))
                    .count();
                let in_heading = shift_words
                    .iter()
                    .any(|w| existing_heading_low.contains(*w));
                let exact_in_seg = py_split_ws(&shift_phrase_clean).len() >= 2
                    && existing_seg_text.contains(&shift_phrase_clean);
                if !in_heading
                    && !exact_in_seg
                    && (hits == 0 || (hits as f64) / (shift_words.len() as f64) < 0.6)
                {
                    is_discourse_shift = true;
                }
            }
        }

        if is_transition_q || is_discourse_shift {
            let derived_h = derive_neutral_topic_heading(utt.clone())?;
            let non_q_count = core::split_sentences(utt.clone())?
                .into_iter()
                .filter(|sp| !py_strip(sp).ends_with('?'))
                .count();
            let is_pure_intro = is_transition_q
                && (low_u.ends_with('?')
                    || (r_opener.is_match(&utt) && !r_num.is_match(&utt) && non_q_count <= 1));
            let next_num = segments.len() + 1;
            let seg = Seg {
                start_turn: idx,
                anchor_utt: utt.clone(),
                derived_heading: if derived_h.is_empty() {
                    format!("Perkara Perbincangan {next_num}")
                } else {
                    derived_h
                },
                turns: if is_pure_intro {
                    Vec::new()
                } else {
                    vec![(spk.clone(), utt.clone())]
                },
                all_turns: vec![(spk, utt)],
            };
            segments.push(seg);
            cur_idx = Some(segments.len() - 1);
        } else if cur_idx.is_none() && !low_u.ends_with('?') {
            let dh = derive_neutral_topic_heading(utt.clone())?;
            let seg = Seg {
                start_turn: idx,
                anchor_utt: utt.clone(),
                derived_heading: if dh.is_empty() {
                    "Perkara Utama Perbincangan".to_string()
                } else {
                    dh
                },
                turns: vec![(spk.clone(), utt.clone())],
                all_turns: vec![(spk, utt)],
            };
            segments.push(seg);
            cur_idx = Some(segments.len() - 1);
        } else if let Some(ci) = cur_idx {
            segments[ci].all_turns.push((spk.clone(), utt.clone()));
            if !low_u.ends_with('?') {
                segments[ci].turns.push((spk, utt));
            }
        }
    }

    let valid: Vec<Seg> = segments
        .into_iter()
        .filter(|s| !s.turns.is_empty())
        .collect();
    if valid.len() < 2 && !(allow_fallback_chunking && !valid.is_empty()) {
        return Ok(Vec::new());
    }

    let out = valid
        .into_iter()
        .enumerate()
        .map(|(i, s)| {
            let seg_text = s
                .all_turns
                .iter()
                .map(|(_, u)| u.as_str())
                .collect::<Vec<_>>()
                .join(" ");
            let turns_json: Vec<Value> = s
                .turns
                .into_iter()
                .map(|(a, b)| json!({"$tuple": [a, b]}))
                .collect();
            let all_turns_json: Vec<Value> = s
                .all_turns
                .into_iter()
                .map(|(a, b)| json!({"$tuple": [a, b]}))
                .collect();
            json!({
                "index": (i + 1) as i64,
                "start_turn": s.start_turn as i64,
                "anchor_utt": s.anchor_utt,
                "derived_heading": s.derived_heading,
                "turns": turns_json,
                "all_turns": all_turns_json,
                "segment_text": seg_text,
            })
        })
        .collect();
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_pic_and_assignee() {
        assert_eq!(
            strip_leading_pic_name(
                "Encik Ali menghantar laporan audit".into(),
                "Encik Ali".into()
            )
            .unwrap_or_default(),
            "Menghantar laporan audit"
        );
        let assigned = resolve_named_assignee_in_text(
            "Minta Prof. Aminah semak kod sebelum Jumaat.".into(),
            vec!["Dr. Zulkifli".into(), "Prof. Aminah".into()],
            "Dr. Zulkifli".into(),
        )
        .unwrap_or(None);
        assert_eq!(assigned.as_deref(), Some("Prof. Aminah"));
    }

    #[test]
    fn test_heading_framing() {
        let h = sanitize_topic_heading_framing(
            "Kenaikan Bajet Suku Empat".into(),
            "semakan peruntukan bajet suku keempat".into(),
            "semakan peruntukan bajet suku keempat".into(),
        )
        .unwrap_or_default();
        assert_eq!(h, "Semakan Bajet Suku Keempat");
    }
}
