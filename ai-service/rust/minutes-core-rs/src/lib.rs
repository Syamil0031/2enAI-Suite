//! Python bindings for `minutes_core.py`: generated from the signatures in `port.rs` by rust-anything.
//! Regenerate with `rust-anything refresh` after changing them.

#![allow(clippy::too_many_arguments)]

use pyo3::prelude::*;

pub mod js;
pub mod port;
pub mod pyconv;
pub mod pynum;

#[allow(unused_imports)]
use pynum::Num;

fn error(message: String) -> PyErr {
    use pyo3::exceptions as e;
    /// `Err("Kind: text")` for a `Kind` the match below does not know: a built-in exception's name or
    /// `package.module.Class`, called with the text. None when it names no `Exception` subclass or the
    /// class cannot be made from the text alone (its constructor takes more arguments).
    fn named_error(kind: &str, text: &str) -> Option<PyErr> {
        Python::attach(|py| {
            // Each dotted part must be a Python identifier, by Python's own rules (`str.isidentifier`).
            let identifier = |part: &str| {
                pyo3::types::PyString::new(py, part)
                    .call_method0("isidentifier")
                    .and_then(|ok| ok.extract::<bool>())
                    .unwrap_or(false)
            };
            if !kind.split('.').all(identifier) {
                return None;
            }
            let (module, name) = kind.rsplit_once('.').unwrap_or(("builtins", kind));
            let class = py.import(module).ok()?.getattr(name).ok()?;
            let class = class.cast_into::<pyo3::types::PyType>().ok()?;
            if !class
                .is_subclass_of::<pyo3::exceptions::PyException>()
                .ok()?
            {
                return None;
            }
            let value = class.call1((text,)).ok()?;
            if !value.is_instance(&class).ok()? {
                return None;
            }
            Some(PyErr::from_value(value))
        })
    }
    let (kind, text) = message.split_once(": ").unwrap_or(("", message.as_str()));
    let text = text.to_string();
    match kind {
        "TypeError" => e::PyTypeError::new_err(text),
        "KeyError" => e::PyKeyError::new_err(text),
        "IndexError" => e::PyIndexError::new_err(text),
        "OverflowError" => e::PyOverflowError::new_err(text),
        "ZeroDivisionError" => e::PyZeroDivisionError::new_err(text),
        "AttributeError" => e::PyAttributeError::new_err(text),
        "RuntimeError" => e::PyRuntimeError::new_err(text),
        "NotImplementedError" => e::PyNotImplementedError::new_err(text),
        "LookupError" => e::PyLookupError::new_err(text),
        "ArithmeticError" => e::PyArithmeticError::new_err(text),
        "UnicodeError" => e::PyUnicodeError::new_err(text),
        "ValueError" => e::PyValueError::new_err(text),
        _ => named_error(kind, &text).unwrap_or_else(|| e::PyValueError::new_err(message)),
    }
}

fn extract_explicit_speakers_inner(transcript: String) -> Result<Vec<String>, String> {
    let out = port::extract_explicit_speakers(transcript)?;
    Ok(out)
}

/// `extract_explicit_speakers`.
#[pyfunction]
#[pyo3(name = "extract_explicit_speakers", signature = (transcript))]
fn extract_explicit_speakers(transcript: String) -> PyResult<Vec<String>> {
    extract_explicit_speakers_inner(transcript).map_err(error)
}

fn parse_transcript_turns_inner(transcript: String) -> Result<Vec<serde_json::Value>, String> {
    let out = port::parse_transcript_turns(transcript)?;
    Ok(out)
}

/// `parse_transcript_turns`.
#[pyfunction]
#[pyo3(name = "parse_transcript_turns", signature = (transcript))]
fn parse_transcript_turns(py: Python<'_>, transcript: String) -> PyResult<Py<PyAny>> {
    parse_transcript_turns_inner(transcript)
        .map_err(error)
        .and_then(|v| crate::pyconv::ToPy::to_py(&v, py))
}

fn mask_non_deadline_temporal_tokens_inner(text: String) -> Result<String, String> {
    let out = port::mask_non_deadline_temporal_tokens(text)?;
    Ok(out)
}

/// `mask_non_deadline_temporal_tokens`.
#[pyfunction]
#[pyo3(name = "mask_non_deadline_temporal_tokens", signature = (text))]
fn mask_non_deadline_temporal_tokens(text: String) -> PyResult<String> {
    mask_non_deadline_temporal_tokens_inner(text).map_err(error)
}

fn clean_common_bm_typos_inner(text: String) -> Result<String, String> {
    let out = port::clean_common_bm_typos(text)?;
    Ok(out)
}

/// `clean_common_bm_typos`.
#[pyfunction]
#[pyo3(name = "clean_common_bm_typos", signature = (text))]
fn clean_common_bm_typos(text: String) -> PyResult<String> {
    clean_common_bm_typos_inner(text).map_err(error)
}

fn format_deadline_text_inner(dl: String) -> Result<String, String> {
    let out = port::format_deadline_text(dl)?;
    Ok(out)
}

/// `format_deadline_text`.
#[pyfunction]
#[pyo3(name = "format_deadline_text", signature = (dl))]
fn format_deadline_text(dl: String) -> PyResult<String> {
    format_deadline_text_inner(dl).map_err(error)
}

fn normalize_duration_words_inner(
    text: String,
    transcript_lower: String,
) -> Result<String, String> {
    let out = port::normalize_duration_words(text, transcript_lower)?;
    Ok(out)
}

/// `normalize_duration_words`.
#[pyfunction]
#[pyo3(name = "normalize_duration_words", signature = (text, transcript_lower))]
fn normalize_duration_words(text: String, transcript_lower: String) -> PyResult<String> {
    normalize_duration_words_inner(text, transcript_lower).map_err(error)
}

fn collapse_consecutive_duplicate_words_inner(text: String) -> Result<String, String> {
    let out = port::collapse_consecutive_duplicate_words(text)?;
    Ok(out)
}

/// `collapse_consecutive_duplicate_words`.
#[pyfunction]
#[pyo3(name = "collapse_consecutive_duplicate_words", signature = (text))]
fn collapse_consecutive_duplicate_words(text: String) -> PyResult<String> {
    collapse_consecutive_duplicate_words_inner(text).map_err(error)
}

fn trim_dangling_heading_tail_inner(core: String) -> Result<String, String> {
    let out = port::trim_dangling_heading_tail(core)?;
    Ok(out)
}

/// `trim_dangling_heading_tail`.
#[pyfunction]
#[pyo3(name = "trim_dangling_heading_tail", signature = (core))]
fn trim_dangling_heading_tail(core: String) -> PyResult<String> {
    trim_dangling_heading_tail_inner(core).map_err(error)
}

fn title_case_malay_heading_inner(raw_h: String) -> Result<String, String> {
    let out = port::title_case_malay_heading(raw_h)?;
    Ok(out)
}

/// `title_case_malay_heading`.
#[pyfunction]
#[pyo3(name = "title_case_malay_heading", signature = (raw_h))]
fn title_case_malay_heading(raw_h: String) -> PyResult<String> {
    title_case_malay_heading_inner(raw_h).map_err(error)
}

fn normalize_meeting_title_string_inner(
    raw_title: Option<String>,
    prepend_mesyuarat: bool,
) -> Result<String, String> {
    let out = port::normalize_meeting_title_string(raw_title, prepend_mesyuarat)?;
    Ok(out)
}

/// `normalize_meeting_title_string`.
#[pyfunction]
#[pyo3(name = "normalize_meeting_title_string", signature = (raw_title, prepend_mesyuarat=false))]
fn normalize_meeting_title_string(
    raw_title: Option<String>,
    prepend_mesyuarat: bool,
) -> PyResult<String> {
    normalize_meeting_title_string_inner(raw_title, prepend_mesyuarat).map_err(error)
}

fn count_meaningful_title_words_inner(title_str: String) -> Result<i64, String> {
    let out = port::count_meaningful_title_words(title_str)?;
    Ok(out)
}

/// `count_meaningful_title_words`.
#[pyfunction]
#[pyo3(name = "count_meaningful_title_words", signature = (title_str))]
fn count_meaningful_title_words(title_str: String) -> PyResult<i64> {
    count_meaningful_title_words_inner(title_str).map_err(error)
}

fn sanitize_meeting_title_inner(t: Option<String>) -> Result<String, String> {
    let out = port::sanitize_meeting_title(t)?;
    Ok(out)
}

/// `sanitize_meeting_title`.
#[pyfunction]
#[pyo3(name = "sanitize_meeting_title", signature = (t))]
fn sanitize_meeting_title(t: Option<String>) -> PyResult<String> {
    sanitize_meeting_title_inner(t).map_err(error)
}

fn contains_leaked_placeholder_inner(text: String) -> Result<bool, String> {
    let out = port::contains_leaked_placeholder(text)?;
    Ok(out)
}

/// `contains_leaked_placeholder`.
#[pyfunction]
#[pyo3(name = "contains_leaked_placeholder", signature = (text))]
fn contains_leaked_placeholder(text: String) -> PyResult<bool> {
    contains_leaked_placeholder_inner(text).map_err(error)
}

fn fix_numeric_comparator_inversion_inner(
    statement: String,
    turns: Bound<'_, PyAny>,
) -> Result<String, String> {
    let turns: serde_json::Value = crate::pyconv::FromPy::from_py(&turns)?;
    let out = port::fix_numeric_comparator_inversion(statement, turns)?;
    Ok(out)
}

/// `fix_numeric_comparator_inversion`.
#[pyfunction]
#[pyo3(name = "fix_numeric_comparator_inversion", signature = (statement, turns))]
fn fix_numeric_comparator_inversion(
    statement: String,
    turns: Bound<'_, PyAny>,
) -> PyResult<String> {
    fix_numeric_comparator_inversion_inner(statement, turns).map_err(error)
}

fn is_action_placeholder_leak_inner(task_str: String) -> Result<bool, String> {
    let out = port::is_action_placeholder_leak(task_str)?;
    Ok(out)
}

/// `is_action_placeholder_leak`.
#[pyfunction]
#[pyo3(name = "is_action_placeholder_leak", signature = (task_str))]
fn is_action_placeholder_leak(task_str: String) -> PyResult<bool> {
    is_action_placeholder_leak_inner(task_str).map_err(error)
}

fn split_sentences_inner(text: String) -> Result<Vec<String>, String> {
    let out = port::split_sentences(text)?;
    Ok(out)
}

/// `split_sentences`.
#[pyfunction]
#[pyo3(name = "split_sentences", signature = (text))]
fn split_sentences(text: String) -> PyResult<Vec<String>> {
    split_sentences_inner(text).map_err(error)
}

fn is_question_or_transition_sentence_inner(sent: String) -> Result<bool, String> {
    let out = port::is_question_or_transition_sentence(sent)?;
    Ok(out)
}

/// `is_question_or_transition_sentence`.
#[pyfunction]
#[pyo3(name = "is_question_or_transition_sentence", signature = (sent))]
fn is_question_or_transition_sentence(sent: String) -> PyResult<bool> {
    is_question_or_transition_sentence_inner(sent).map_err(error)
}

fn strip_trailing_transition_sentences_inner(text: String) -> Result<String, String> {
    let out = port::strip_trailing_transition_sentences(text)?;
    Ok(out)
}

/// `strip_trailing_transition_sentences`.
#[pyfunction]
#[pyo3(name = "strip_trailing_transition_sentences", signature = (text))]
fn strip_trailing_transition_sentences(text: String) -> PyResult<String> {
    strip_trailing_transition_sentences_inner(text).map_err(error)
}

fn is_invalid_or_bare_action_task_inner(task_str: String) -> Result<bool, String> {
    let out = port::is_invalid_or_bare_action_task(task_str)?;
    Ok(out)
}

/// `is_invalid_or_bare_action_task`.
#[pyfunction]
#[pyo3(name = "is_invalid_or_bare_action_task", signature = (task_str))]
fn is_invalid_or_bare_action_task(task_str: String) -> PyResult<bool> {
    is_invalid_or_bare_action_task_inner(task_str).map_err(error)
}

fn normalize_passive_or_actor_action_task_inner(task: String) -> Result<String, String> {
    let out = port::normalize_passive_or_actor_action_task(task)?;
    Ok(out)
}

/// `normalize_passive_or_actor_action_task`.
#[pyfunction]
#[pyo3(name = "normalize_passive_or_actor_action_task", signature = (task))]
fn normalize_passive_or_actor_action_task(task: String) -> PyResult<String> {
    normalize_passive_or_actor_action_task_inner(task).map_err(error)
}

fn is_near_duplicate_text_inner(
    candidate: String,
    existing_items: Vec<String>,
    threshold: f64,
) -> Result<bool, String> {
    let out = port::is_near_duplicate_text(candidate, existing_items, threshold)?;
    Ok(out)
}

/// `is_near_duplicate_text`.
#[pyfunction]
#[pyo3(name = "is_near_duplicate_text", signature = (candidate, existing_items, threshold=0.75))]
fn is_near_duplicate_text(
    candidate: String,
    existing_items: Vec<String>,
    threshold: f64,
) -> PyResult<bool> {
    is_near_duplicate_text_inner(candidate, existing_items, threshold).map_err(error)
}

fn find_ungrounded_quantitative_or_entity_tokens_inner(
    generated_text: String,
    transcript: String,
    explicit_speakers: Vec<String>,
) -> Result<Vec<String>, String> {
    let out = port::find_ungrounded_quantitative_or_entity_tokens(
        generated_text,
        transcript,
        explicit_speakers,
    )?;
    Ok(out)
}

/// `find_ungrounded_quantitative_or_entity_tokens`.
#[pyfunction]
#[pyo3(
    name = "find_ungrounded_quantitative_or_entity_tokens",
    signature = (generated_text, transcript, explicit_speakers)
)]
fn find_ungrounded_quantitative_or_entity_tokens(
    generated_text: String,
    transcript: String,
    explicit_speakers: Vec<String>,
) -> PyResult<Vec<String>> {
    find_ungrounded_quantitative_or_entity_tokens_inner(
        generated_text,
        transcript,
        explicit_speakers,
    )
    .map_err(error)
}

#[pymodule]
#[pyo3(name = "_native")]
fn native_module(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(extract_explicit_speakers, m)?)?;
    m.add_function(wrap_pyfunction!(parse_transcript_turns, m)?)?;
    m.add_function(wrap_pyfunction!(mask_non_deadline_temporal_tokens, m)?)?;
    m.add_function(wrap_pyfunction!(clean_common_bm_typos, m)?)?;
    m.add_function(wrap_pyfunction!(format_deadline_text, m)?)?;
    m.add_function(wrap_pyfunction!(normalize_duration_words, m)?)?;
    m.add_function(wrap_pyfunction!(collapse_consecutive_duplicate_words, m)?)?;
    m.add_function(wrap_pyfunction!(trim_dangling_heading_tail, m)?)?;
    m.add_function(wrap_pyfunction!(title_case_malay_heading, m)?)?;
    m.add_function(wrap_pyfunction!(normalize_meeting_title_string, m)?)?;
    m.add_function(wrap_pyfunction!(count_meaningful_title_words, m)?)?;
    m.add_function(wrap_pyfunction!(sanitize_meeting_title, m)?)?;
    m.add_function(wrap_pyfunction!(contains_leaked_placeholder, m)?)?;
    m.add_function(wrap_pyfunction!(fix_numeric_comparator_inversion, m)?)?;
    m.add_function(wrap_pyfunction!(is_action_placeholder_leak, m)?)?;
    m.add_function(wrap_pyfunction!(split_sentences, m)?)?;
    m.add_function(wrap_pyfunction!(is_question_or_transition_sentence, m)?)?;
    m.add_function(wrap_pyfunction!(strip_trailing_transition_sentences, m)?)?;
    m.add_function(wrap_pyfunction!(is_invalid_or_bare_action_task, m)?)?;
    m.add_function(wrap_pyfunction!(normalize_passive_or_actor_action_task, m)?)?;
    m.add_function(wrap_pyfunction!(is_near_duplicate_text, m)?)?;
    m.add_function(wrap_pyfunction!(
        find_ungrounded_quantitative_or_entity_tokens,
        m
    )?)?;
    Ok(())
}
