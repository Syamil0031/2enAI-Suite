//! The Rust port of `doc_text_utils.py`.
//!
//! 100% safe Rust (`#![forbid(unsafe_code)]`), reusing `plaud_shared::dialogue_pronouns`.

#![forbid(unsafe_code)]

use std::sync::LazyLock;

use fancy_regex::Regex as FancyRegex;
use plaud_shared::dialogue_pronouns as dp;
use regex::Regex;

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

/// Port of `dedup_doc_heading` (`doc_text_utils.py:11`).
pub fn dedup_doc_heading(text: String) -> Result<String, String> {
    if text.is_empty() {
        return Ok(String::new());
    }
    fn is_py_word_char(c: char) -> bool {
        c.is_alphanumeric() || c == '_'
    }
    fn py_simple_lower(s: &str) -> String {
        s.chars()
            .map(|c| match c {
                '\u{212A}' => 'k',
                _ => c.to_lowercase().next().unwrap_or(c),
            })
            .collect()
    }

    let chars: Vec<(usize, char)> = text.char_indices().collect();
    let n = chars.len();
    let mut out = String::with_capacity(text.len());
    let mut i = 0usize;

    while i < n {
        let (byte_pos, ch) = chars[i];
        let at_boundary = i == 0 || !is_py_word_char(chars[i - 1].1);
        if at_boundary && ch.is_ascii_alphanumeric() {
            let mut j = i;
            while j < n && chars[j].1.is_ascii_alphanumeric() {
                j += 1;
            }
            let word_end_byte = if j < n { chars[j].0 } else { text.len() };
            let word = &text[byte_pos..word_end_byte];
            let word_lower = py_simple_lower(word);
            let word_char_len = j - i;

            let mut end_idx = j;
            let mut cursor = j;
            loop {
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
                    text.len()
                };
                let cand = &text[cand_start..cand_end];
                let after_boundary = ws_end + word_char_len == n
                    || !is_py_word_char(chars[ws_end + word_char_len].1);
                if after_boundary && py_simple_lower(cand) == word_lower {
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

    Ok(out)
}

/// Port of `clean_doc_action_task` (`doc_text_utils.py:18`).
pub fn clean_doc_action_task(tindakan: String) -> Result<String, String> {
    static RE_ACTOR: FancySlot = LazyLock::new(|| {
        make_fre(
            r"(?i)^(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+)?[A-Za-z\u{0130}\u{0131}]+(?:\s+[A-Za-z\u{0130}\u{0131}]+){0,2}(?:\s*\([^)]*\))?\s+akan\s+(?!di[a-z]{3,}\b|siap\b|selesai\b)",
        )
    });
    static RE_OLEH: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)[\s,]+oleh\s+[A-Za-z\u{0130}\u{0131}\s()]+?(?:menjelang|pada|sebelum|hari|dalam|untuk|$)[^\n]*$",
        )
    });
    static RE_DL_TAIL: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)[\s,]+(?:dalam\s+mesyuarat\s+[a-z\u{0130}\u{0131}]+|selewat-lewatnya|menjelang|pada|sebelum)\s+(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|jumat|sabtu|ahad|hari\s+ini|esok)[^\n]*$",
        )
    });
    static RE_PREP_TAIL: ReSlot = LazyLock::new(|| {
        Regex::new(r"(?i)[\s,]+(?:selewat-lewatnya|menjelang|pada|sebelum|untuk|iaitu|bagi)$")
    });

    let mut s = py_strip(&fre(&RE_ACTOR)?.replace(&tindakan, "")).to_string();
    s = py_strip(&re(&RE_OLEH)?.replace_all(&s, "")).to_string();
    s = py_strip(&re(&RE_DL_TAIL)?.replace_all(&s, "")).to_string();
    s = py_strip(&re(&RE_PREP_TAIL)?.replace_all(&s, "")).to_string();
    s = s.trim_end_matches(['.', ',', ';', ' ']).to_string();
    if !s.is_empty() {
        s = capitalize_first(&s);
    }
    Ok(s)
}

/// Port of `clean_doc_action_deadline` (`doc_text_utils.py:53`).
pub fn clean_doc_action_deadline(sasaran: String) -> Result<String, String> {
    static RE_JUMAT: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\bjumat\b"));
    static RE_SAKSIRAN: ReSlot = LazyLock::new(|| Regex::new(r"(?i)\b(?:hari\s+)?saksiran\b"));

    let s = re(&RE_JUMAT)?.replace_all(&sasaran, "Jumaat");
    let s = re(&RE_SAKSIRAN)?.replace_all(&s, "Segera / TBD");
    Ok(s.into_owned())
}

/// Port of `clean_doc_decision_text` (`doc_text_utils.py:60`).
pub fn clean_doc_decision_text(raw_dec: String, dec_idx: i64) -> Result<String, String> {
    static RE_JSON_HEAD: ReSlot = LazyLock::new(|| Regex::new(r#"^\{['"][^'"]+['"]\s*:\s*['"]?"#));

    let mut clean_dec = py_strip(&re(&RE_JSON_HEAD)?.replace(py_strip(&raw_dec), ""))
        .trim_end_matches(['\'', '"', '}', ' '])
        .to_string();
    let prefix = format!("3.{dec_idx}");
    if let Some(rest) = clean_dec.strip_prefix(&prefix) {
        clean_dec = py_strip(rest).to_string();
    }
    clean_dec = dp::clean_speaker_prefix(clean_dec)?;
    clean_dec = py_strip(clean_dec.trim_start_matches(['*', '-', '•', ' '])).to_string();
    if !clean_dec.is_empty() {
        clean_dec = capitalize_first(&clean_dec);
    }
    Ok(clean_dec)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_doc_utils() {
        assert_eq!(
            dedup_doc_heading("MESYUARAT MESYUARAT AUDIT".into()).unwrap_or_default(),
            "MESYUARAT AUDIT"
        );
        assert_eq!(
            clean_doc_action_deadline("Hari jumat".into()).unwrap_or_default(),
            "Hari Jumaat"
        );
        assert_eq!(
            clean_doc_decision_text("3.1 - Meluluskan bajet".into(), 1).unwrap_or_default(),
            "Meluluskan bajet"
        );
    }
}
