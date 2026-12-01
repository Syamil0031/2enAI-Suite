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
    static RE_DBL_VERB: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:mengongsikan|menyediakan|menghantar|menyiapkan|melaksanakan|menjalankan)\s+((?:menyediakan|menyiapkan|menghantar|menyerahkan|melengkapkan|mengemas\s+kini|memuktamadkan|melaksanakan|menjalankan|menerbitkan|mengedarkan)\b)",
        )
    });
    static RE_OLEH: FancySlot = LazyLock::new(|| {
        make_fre(
            r"(?i)[\s,]+(?:oleh\s+[A-Za-z\u{0130}\u{0131}\s()]+?(?=\s+(?:menjelang|pada|sebelum|hari|dalam|untuk)\b|$)|oleh$)",
        )
    });
    static RE_DL_TAIL: FancySlot = LazyLock::new(|| {
        make_fre(
            r"(?i)[\s,]+(?:dalam\s+mesyuarat\s+[a-z\u{0130}\u{0131}]+|selewat-lewatnya|menjelang|pada|sebelum)\s+(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|jumat|sabtu|ahad|hari\s+ini|esok)(?:\s+(?:pagi|tengah\s+hari|petang|malam|ini|depan|hadapan))?(?=\s*[.,;!?]|$)",
        )
    });
    static RE_PREP_TAIL: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)[\s,]+(?:selewat-lewatnya|menjelang|pada|sebelum|untuk|iaitu|bagi|secara|yang|dan|atau|serta|dengan|dalam|di|ke|dari|daripada|oleh|kepada)$",
        )
    });

    let mut s = py_strip(&fre(&RE_ACTOR)?.replace(&tindakan, "")).to_string();
    s = py_strip(
        &re(&RE_DBL_VERB)?.replace(&s, |caps: &regex::Captures<'_>| {
            capitalize_first(caps.get(1).map(|m| m.as_str()).unwrap_or_default())
        }),
    )
    .to_string();
    s = py_strip(&fre(&RE_OLEH)?.replace_all(&s, "")).to_string();
    s = py_strip(&fre(&RE_DL_TAIL)?.replace_all(&s, "")).to_string();
    let prep_re = re(&RE_PREP_TAIL)?;
    while prep_re.is_match(&s) {
        let next = py_strip(&prep_re.replace_all(&s, "")).to_string();
        if next == s {
            break;
        }
        s = next;
    }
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
    let s = py_strip(&s);
    if s.chars().count() > 45 || s.split_whitespace().count() > 7 {
        return Ok("Tidak dinyatakan".to_string());
    }
    Ok(s.to_string())
}

fn strip_list_numbering(s: &str, section_prefix: Option<&str>) -> Result<String, String> {
    static RE_DECIMAL_UNIT: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(?i)^(?:tan|kg|g|mg|liter|l|ml|meter|m|cm|mm|km|juta|ribu|bilion|peratus|%|tiket|orang|unit|ringgit|rm|jam|minit|hari|minggu|bulan|tahun|kw|kwh|mw|gb|tb|mb)\b",
        )
    });
    static RE_MULTI_MARK: ReSlot = LazyLock::new(|| Regex::new(r"^\s*\d+(?:\.\d+)+[.)]\s+"));
    static RE_SINGLE_MARK: ReSlot = LazyLock::new(|| Regex::new(r"^\s*\d+[.)]\s+"));

    let trimmed = py_strip(s);
    // 1. Unambiguous multi-level list marker ending in '.' or ')' followed by whitespace (e.g. "3.1. ", "3.1) ")
    let after_multi = re(&RE_MULTI_MARK)?.replace(trimmed, "");
    if after_multi.len() != trimmed.len() {
        return Ok(py_strip(&after_multi).to_string());
    }

    // 2. Section-specific prefix without trailing dot/paren (e.g. "3.1 - ..." or "3.1 Meluluskan...")
    if let Some(prefix) = section_prefix
        && let Some(rest) = trimmed.strip_prefix(prefix)
        && let Some(first_ch) = rest.chars().next()
    {
        if first_ch == '.' || first_ch == ')' {
            let after_punct = &rest[first_ch.len_utf8()..];
            if after_punct.starts_with(is_py_space) {
                return Ok(py_strip(after_punct).to_string());
            }
        } else if is_py_space(first_ch) {
            let after_ws = py_strip(rest);
            if after_ws.starts_with(['-', '–', '—', '•', '*'])
                || !re(&RE_DECIMAL_UNIT)?.is_match(after_ws)
            {
                return Ok(after_ws.to_string());
            }
        }
    }

    // 3. Single-level list marker requiring whitespace after '.' or ')' (e.g. "1. ", "2) ")
    let after_single = re(&RE_SINGLE_MARK)?.replace(trimmed, "");
    Ok(py_strip(&after_single).to_string())
}

fn ensure_trailing_period(s: &str) -> String {
    let trimmed = py_strip(s);
    if trimmed.is_empty() {
        return String::new();
    }
    if trimmed.ends_with(['.', '?', '!']) {
        trimmed.to_string()
    } else {
        format!("{trimmed}.")
    }
}

/// Cleans Section 2 discussion subpoint text for PDF/DOCX rendering,
/// ensuring safe list-prefix stripping and an automatic trailing period.
pub fn clean_doc_subpoint_text(raw_sub: String, num_prefix: String) -> Result<String, String> {
    let prefix = py_strip(&num_prefix);
    let prefix_opt = if prefix.is_empty() { None } else { Some(prefix) };
    let mut clean_sub = strip_list_numbering(&raw_sub, prefix_opt)?;
    clean_sub = dp::clean_speaker_prefix(clean_sub)?;
    clean_sub = py_strip(clean_sub.trim_start_matches(['*', '-', '•', ' '])).to_string();
    if !clean_sub.is_empty() {
        clean_sub = capitalize_first(&clean_sub);
        clean_sub = ensure_trailing_period(&clean_sub);
    }
    Ok(clean_sub)
}

/// Port of `clean_doc_decision_text` (`doc_text_utils.py:60`).
pub fn clean_doc_decision_text(raw_dec: String, dec_idx: i64) -> Result<String, String> {
    static RE_JSON_HEAD: ReSlot = LazyLock::new(|| Regex::new(r#"^\{['"][^'"]+['"]\s*:\s*['"]?"#));

    let mut clean_dec = py_strip(&re(&RE_JSON_HEAD)?.replace(py_strip(&raw_dec), ""))
        .trim_end_matches(['\'', '"', '}', ' '])
        .to_string();
    let prefix = format!("3.{dec_idx}");
    clean_dec = strip_list_numbering(&clean_dec, Some(&prefix))?;
    clean_dec = dp::clean_speaker_prefix(clean_dec)?;
    clean_dec = py_strip(clean_dec.trim_start_matches(['*', '-', '•', ' '])).to_string();
    if !clean_dec.is_empty() {
        clean_dec = capitalize_first(&clean_dec);
        clean_dec = ensure_trailing_period(&clean_dec);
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
            "Meluluskan bajet."
        );
    }

    #[test]
    fn test_clean_doc_decision_text_decimal_and_list_numbering() {
        // Decimal numbers at start of sentence must NOT be stripped
        assert_eq!(
            clean_doc_decision_text("1.2 tan sisa elektronik terpakai".into(), 1)
                .unwrap_or_default(),
            "1.2 tan sisa elektronik terpakai."
        );
        assert_eq!(
            clean_doc_decision_text("2.5 juta peruntukan diluluskan".into(), 2)
                .unwrap_or_default(),
            "2.5 juta peruntukan diluluskan."
        );
        assert_eq!(
            clean_doc_decision_text("3.15 tan bahan buangan dikitar semula".into(), 1)
                .unwrap_or_default(),
            "3.15 tan bahan buangan dikitar semula."
        );
        assert_eq!(
            clean_doc_decision_text("3.1 tan sisa elektronik dilupuskan".into(), 1)
                .unwrap_or_default(),
            "3.1 tan sisa elektronik dilupuskan."
        );

        // Single-level list numbering with mandatory whitespace must be stripped
        assert_eq!(
            clean_doc_decision_text("1. Bil elektrik menurun".into(), 1).unwrap_or_default(),
            "Bil elektrik menurun."
        );
        assert_eq!(
            clean_doc_decision_text("2) Cadangan diterima".into(), 2).unwrap_or_default(),
            "Cadangan diterima."
        );

        // Multi-level list numbering must be stripped
        assert_eq!(
            clean_doc_decision_text("3.1. Penderia kehadiran dipasang".into(), 1)
                .unwrap_or_default(),
            "Penderia kehadiran dipasang."
        );
        assert_eq!(
            clean_doc_decision_text("3.1 Meluluskan bajet tahunan".into(), 1).unwrap_or_default(),
            "Meluluskan bajet tahunan."
        );

        // Existing terminal punctuation ('.', '?', '!') must not be duplicated
        assert_eq!(
            clean_doc_decision_text("Pelan rilis telah diluluskan.".into(), 1).unwrap_or_default(),
            "Pelan rilis telah diluluskan."
        );
        assert_eq!(
            clean_doc_decision_text("Adakah tarikh rilis muktamad?".into(), 1).unwrap_or_default(),
            "Adakah tarikh rilis muktamad?"
        );
        assert_eq!(
            clean_doc_decision_text("Keputusan berkuat kuasa serta-merta!".into(), 1)
                .unwrap_or_default(),
            "Keputusan berkuat kuasa serta-merta!"
        );
    }

    #[test]
    fn test_clean_doc_subpoint_text_trailing_period() {
        assert_eq!(
            clean_doc_subpoint_text("2.1.1 Status ujian iOS selesai".into(), "2.1.1".into())
                .unwrap_or_default(),
            "Status ujian iOS selesai."
        );
        assert_eq!(
            clean_doc_subpoint_text("2.1.2 Pelan rilis Android telah disemak.".into(), "2.1.2".into())
                .unwrap_or_default(),
            "Pelan rilis Android telah disemak."
        );
        assert_eq!(
            clean_doc_subpoint_text("Adakah isu log masuk telah diselesaikan?".into(), "2.1.3".into())
                .unwrap_or_default(),
            "Adakah isu log masuk telah diselesaikan?"
        );
        assert_eq!(
            clean_doc_subpoint_text("1.2 tan sisa elektronik direkodkan".into(), "2.1.4".into())
                .unwrap_or_default(),
            "1.2 tan sisa elektronik direkodkan."
        );
        assert_eq!(
            clean_doc_action_task(
                "Mengemas kini borang privasi App Store Connect pada hari ini dan menyediakan nota rilis dwibahasa".into()
            )
            .unwrap_or_default(),
            "Mengemas kini borang privasi App Store Connect pada hari ini dan menyediakan nota rilis dwibahasa"
        );
        assert_eq!(
            clean_doc_action_task(
                "Mengongsikan menyediakan pelan penutupan terperinci berserta tarikh tandatangan sasaran untuk lima kontrak perusahaan terbesar yang".into()
            )
            .unwrap_or_default(),
            "Menyediakan pelan penutupan terperinci berserta tarikh tandatangan sasaran untuk lima kontrak perusahaan terbesar"
        );
    }
}
