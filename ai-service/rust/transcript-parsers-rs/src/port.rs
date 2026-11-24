//! The Rust port of `transcript_parsers.py`.
//!
//! 100% safe Rust (`#![forbid(unsafe_code)]`) with zero `unwrap`/`expect`/`panic!`.

#![forbid(unsafe_code)]

use std::collections::HashMap;
use std::sync::LazyLock;

use regex::Regex;
use serde_json::{Value, json};

type ReSlot = LazyLock<Result<Regex, regex::Error>>;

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

fn time_to_sec(h: Option<&str>, m: &str, s: &str, ms: &str) -> Result<f64, String> {
    let hours: f64 = match h {
        Some(hs) => hs
            .trim_end_matches(':')
            .parse::<i64>()
            .map_err(|e| format!("ValueError: {e}"))? as f64,
        None => 0.0,
    };
    let mins: f64 = m.parse::<i64>().map_err(|e| format!("ValueError: {e}"))? as f64;
    let secs: f64 = s.parse::<i64>().map_err(|e| format!("ValueError: {e}"))? as f64;
    let millis: f64 = ms.parse::<i64>().map_err(|e| format!("ValueError: {e}"))? as f64;
    Ok(hours * 3600.0 + mins * 60.0 + secs + millis / 1000.0)
}

/// Port of `parse_vtt` (`transcript_parsers.py:13`).
pub fn parse_vtt(vtt_text: String) -> Result<serde_json::Value, String> {
    static RE_TIME: ReSlot = LazyLock::new(|| {
        Regex::new(
            r"(\d{2}:)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(\d{2}:)?(\d{2}):(\d{2})[.,](\d{3})",
        )
    });
    static RE_VOICE: ReSlot = LazyLock::new(|| Regex::new(r"^<v(?:\.[\w\-]+)?\s+([^>]+)>([^\n]*)"));
    static RE_TAG: ReSlot = LazyLock::new(|| Regex::new(r"<[^>]+>"));

    let time_pat = re(&RE_TIME)?;
    let voice_pat = re(&RE_VOICE)?;
    let tag_pat = re(&RE_TAG)?;

    let mut segments: Vec<Value> = Vec::new();
    let mut text_lines: Vec<String> = Vec::new();
    let mut current_start: Option<f64> = None;
    let mut current_end: Option<f64> = None;
    let mut current_cue_text: Vec<String> = Vec::new();

    for line in py_splitlines(&vtt_text) {
        let stripped = py_strip(line);
        if stripped.is_empty() || stripped.starts_with("WEBVTT") || stripped.starts_with("NOTE") {
            continue;
        }
        if let Some(m) = time_pat.captures(stripped) {
            if !current_cue_text.is_empty()
                && let (Some(st), Some(en)) = (current_start, current_end)
            {
                let seg_text = py_strip(&current_cue_text.join(" ")).to_string();
                if !seg_text.is_empty() {
                    segments.push(json!({"start": st, "end": en, "text": seg_text}));
                    text_lines.push(seg_text);
                }
                current_cue_text.clear();
            }
            current_start = Some(time_to_sec(
                m.get(1).map(|x| x.as_str()),
                m.get(2).map(|x| x.as_str()).unwrap_or("0"),
                m.get(3).map(|x| x.as_str()).unwrap_or("0"),
                m.get(4).map(|x| x.as_str()).unwrap_or("0"),
            )?);
            current_end = Some(time_to_sec(
                m.get(5).map(|x| x.as_str()),
                m.get(6).map(|x| x.as_str()).unwrap_or("0"),
                m.get(7).map(|x| x.as_str()).unwrap_or("0"),
                m.get(8).map(|x| x.as_str()).unwrap_or("0"),
            )?);
        } else if current_start.is_some() {
            let clean_line = if let Some(vm) = voice_pat.captures(stripped) {
                let spk = py_strip(vm.get(1).map(|x| x.as_str()).unwrap_or(""));
                let rest_raw = vm.get(2).map(|x| x.as_str()).unwrap_or("");
                let rest = py_strip(&tag_pat.replace_all(rest_raw, "")).to_string();
                format!("{spk}: {rest}")
            } else {
                tag_pat.replace_all(stripped, "").into_owned()
            };
            current_cue_text.push(clean_line);
        }
    }

    if !current_cue_text.is_empty()
        && let (Some(st), Some(en)) = (current_start, current_end)
    {
        let seg_text = py_strip(&current_cue_text.join(" ")).to_string();
        if !seg_text.is_empty() {
            segments.push(json!({"start": st, "end": en, "text": seg_text}));
            text_lines.push(seg_text);
        }
    }

    Ok(json!({"$tuple": [text_lines.join("\n"), segments]}))
}

fn val_as_f64(v: &Value) -> Result<f64, String> {
    match v {
        Value::Number(n) => n
            .as_f64()
            .ok_or_else(|| "ValueError: invalid float".to_string()),
        Value::String(s) => py_strip(s)
            .parse::<f64>()
            .map_err(|e| format!("ValueError: {e}")),
        Value::Bool(b) => Ok(if *b { 1.0 } else { 0.0 }),
        _ => Err("TypeError: float() argument must be a string or a real number".to_string()),
    }
}

/// Port of `parse_json_transcript` (`transcript_parsers.py:62`).
pub fn parse_json_transcript(json_text: String) -> Result<serde_json::Value, String> {
    let data: Value =
        serde_json::from_str(&json_text).map_err(|_| "ValueError: Invalid JSON transcript")?;
    let Some(obj) = data.as_object() else {
        return Err("ValueError: JSON transcript root must be an object".to_string());
    };
    let mut full_text = obj
        .get("text")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .or_else(|| {
            obj.get("transcript")
                .and_then(Value::as_str)
                .filter(|s| !s.is_empty())
        })
        .unwrap_or("")
        .to_string();

    let mut segments: Vec<Value> = Vec::new();
    if let Some(raw_segs) = obj.get("segments") {
        let Some(arr) = raw_segs.as_array() else {
            return Err("TypeError: segments is not iterable".to_string());
        };
        for s in arr {
            let Some(sobj) = s.as_object() else {
                return Err("AttributeError: segment has no attribute 'get'".to_string());
            };
            let start_v = match sobj.get("start").or_else(|| sobj.get("startSeconds")) {
                Some(v) => val_as_f64(v)?,
                None => 0.0,
            };
            let end_v = match sobj.get("end").or_else(|| sobj.get("endSeconds")) {
                Some(v) => val_as_f64(v)?,
                None => 0.0,
            };
            let seg_text = match sobj.get("text") {
                Some(Value::String(st)) => py_strip(st).to_string(),
                None => String::new(),
                _ => return Err("AttributeError: 'text' has no attribute 'strip'".to_string()),
            };
            if !seg_text.is_empty() {
                segments.push(json!({"start": start_v, "end": end_v, "text": seg_text}));
            }
        }
    }

    if full_text.is_empty() && !segments.is_empty() {
        full_text = segments
            .iter()
            .filter_map(|s| s.get("text").and_then(Value::as_str))
            .collect::<Vec<_>>()
            .join("\n");
    }

    Ok(json!({"$tuple": [full_text, segments]}))
}

/// Port of `check_transcript_quality` (`transcript_parsers.py:82`).
pub fn check_transcript_quality(
    transcript_text: Option<String>,
) -> Result<serde_json::Value, String> {
    static RE_SENT_SPLIT: ReSlot = LazyLock::new(|| Regex::new(r"[.!?\u{3002}]+"));

    let raw = transcript_text.unwrap_or_default();
    let clean = py_strip(&raw);
    if clean.is_empty() {
        return Ok(json!({
            "$tuple": [
                400,
                "Kandungan transkrip atau audio kosong. Tiada percakapan dapat diproses."
            ]
        }));
    }

    let words = py_split_ws(clean);
    if words.len() < 15 {
        return Ok(json!({
            "$tuple": [
                422,
                format!(
                    "Transkrip terlalu pendek ({} perkataan). Audio mungkin tidak mengandungi percakapan yang jelas, terlalu bising, atau terlalu singkat untuk dijana minit mesyuarat. Sila cuba audio yang lebih panjang atau lebih jelas.",
                    words.len()
                )
            ]
        }));
    }

    let sentences: Vec<String> = re(&RE_SENT_SPLIT)?
        .split(clean)
        .map(|s| py_strip(s).to_lowercase())
        .filter(|s| s.chars().count() > 10)
        .collect();
    if sentences.len() >= 5 {
        let mut counts: HashMap<&str, usize> = HashMap::new();
        for s in &sentences {
            *counts.entry(s.as_str()).or_insert(0) += 1;
        }
        let most_common = counts.values().copied().max().unwrap_or(0);
        let ratio = (most_common as f64) / (sentences.len() as f64);
        if ratio > 0.4 {
            // Python `:.0%` rounds half-to-even on `ratio * 100.0`
            let pct = (ratio * 100.0).round_ties_even() as i64;
            return Ok(json!({
                "$tuple": [
                    422,
                    format!(
                        "Transkrip didapati mengandungi ayat berulang secara berlebihan ({pct}% pengulangan). Ini lazimnya berlaku apabila audio mengandungi muzik latar, kesunyian panjang, atau bunyi bising tanpa suara manusia. Sila semak kualiti fail audio dan cuba semula."
                    )
                ]
            }));
        }
    }

    Ok(json!({"$tuple": [0, clean]}))
}

/// Port of `escape_xml` (`transcript_parsers.py:113`).
pub fn escape_xml(val: Option<String>) -> Result<String, String> {
    let Some(s) = val else {
        return Ok(String::new());
    };
    let trimmed = py_strip(&s);
    let mut out = String::with_capacity(trimmed.len());
    for ch in trimmed.chars() {
        match ch {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '"' => out.push_str("&quot;"),
            '\'' => out.push_str("&#x27;"),
            _ => out.push(ch),
        }
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_vtt_and_escape() {
        let vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:03.500\n<v Ali>Selamat pagi semua.\n";
        let res = parse_vtt(vtt.into()).unwrap_or(Value::Null);
        assert_eq!(res["$tuple"][0], "Ali: Selamat pagi semua.");
        assert_eq!(
            escape_xml(Some(" A & <B> \"C\" 'D' ".into())).unwrap_or_default(),
            "A &amp; &lt;B&gt; &quot;C&quot; &#x27;D&#x27;"
        );
    }

    #[test]
    fn test_quality_and_json() {
        let q = check_transcript_quality(Some("pendek sahaja".into())).unwrap_or(Value::Null);
        assert_eq!(q["$tuple"][0], 422);
        let j = parse_json_transcript(
            r#"{"segments":[{"start":0,"end":2.5,"text":"Hello world"}]}"#.into(),
        )
        .unwrap_or(Value::Null);
        assert_eq!(j["$tuple"][0], "Hello world");
    }
}
