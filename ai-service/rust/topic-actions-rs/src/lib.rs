//! Python bindings for `topic_actions.py`: generated from the signatures in `port.rs` by rust-anything.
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

fn strip_ungrounded_status_tags_inner(
    bullet: String,
    turns_list: Bound<'_, PyAny>,
    transcript_low: String,
) -> Result<String, String> {
    let turns_list: serde_json::Value = crate::pyconv::FromPy::from_py(&turns_list)?;
    let out = port::strip_ungrounded_status_tags(bullet, turns_list, transcript_low)?;
    Ok(out)
}

/// `strip_ungrounded_status_tags`.
#[pyfunction]
#[pyo3(name = "strip_ungrounded_status_tags", signature = (bullet, turns_list, transcript_low=String::from("")))]
fn strip_ungrounded_status_tags(
    bullet: String,
    turns_list: Bound<'_, PyAny>,
    transcript_low: String,
) -> PyResult<String> {
    strip_ungrounded_status_tags_inner(bullet, turns_list, transcript_low).map_err(error)
}

fn strip_leading_pic_name_inner(task_str: String, assignee: String) -> Result<String, String> {
    let out = port::strip_leading_pic_name(task_str, assignee)?;
    Ok(out)
}

/// `strip_leading_pic_name`.
#[pyfunction]
#[pyo3(name = "strip_leading_pic_name", signature = (task_str, assignee))]
fn strip_leading_pic_name(task_str: String, assignee: String) -> PyResult<String> {
    strip_leading_pic_name_inner(task_str, assignee).map_err(error)
}

fn action_task_richness_key_inner(task_str: String) -> Result<serde_json::Value, String> {
    let out = port::action_task_richness_key(task_str)?;
    Ok(out)
}

/// `action_task_richness_key`.
#[pyfunction]
#[pyo3(name = "action_task_richness_key", signature = (task_str))]
fn action_task_richness_key(py: Python<'_>, task_str: String) -> PyResult<Py<PyAny>> {
    action_task_richness_key_inner(task_str)
        .map_err(error)
        .and_then(|v| crate::pyconv::ToPy::to_py(&v, py))
}

fn validate_raw_action_items_inner(
    raw_actions: Bound<'_, PyAny>,
) -> Result<serde_json::Value, String> {
    let raw_actions: serde_json::Value = crate::pyconv::FromPy::from_py(&raw_actions)?;
    let out = port::validate_raw_action_items(raw_actions)?;
    Ok(out)
}

/// `validate_raw_action_items`.
#[pyfunction]
#[pyo3(name = "validate_raw_action_items", signature = (raw_actions))]
fn validate_raw_action_items(py: Python<'_>, raw_actions: Bound<'_, PyAny>) -> PyResult<Py<PyAny>> {
    validate_raw_action_items_inner(raw_actions)
        .map_err(error)
        .and_then(|v| crate::pyconv::ToPy::to_py(&v, py))
}

fn resolve_named_assignee_in_text_inner(
    text: String,
    explicit_speakers: Vec<String>,
    exclude_speaker: String,
) -> Result<Option<String>, String> {
    let out = port::resolve_named_assignee_in_text(text, explicit_speakers, exclude_speaker)?;
    Ok(out)
}

/// `resolve_named_assignee_in_text`.
#[pyfunction]
#[pyo3(name = "resolve_named_assignee_in_text", signature = (text, explicit_speakers, exclude_speaker=String::from("")))]
fn resolve_named_assignee_in_text(
    text: String,
    explicit_speakers: Vec<String>,
    exclude_speaker: String,
) -> PyResult<Option<String>> {
    resolve_named_assignee_in_text_inner(text, explicit_speakers, exclude_speaker).map_err(error)
}

fn detect_delegated_target_inner(
    utt: String,
    speaker: String,
    explicit_speakers: Vec<String>,
) -> Result<Option<String>, String> {
    let out = port::detect_delegated_target(utt, speaker, explicit_speakers)?;
    Ok(out)
}

/// `detect_delegated_target`.
#[pyfunction]
#[pyo3(name = "detect_delegated_target", signature = (utt, speaker, explicit_speakers))]
fn detect_delegated_target(
    utt: String,
    speaker: String,
    explicit_speakers: Vec<String>,
) -> PyResult<Option<String>> {
    detect_delegated_target_inner(utt, speaker, explicit_speakers).map_err(error)
}

fn derive_neutral_topic_heading_inner(anchor_utt: String) -> Result<String, String> {
    let out = port::derive_neutral_topic_heading(anchor_utt)?;
    Ok(out)
}

/// `derive_neutral_topic_heading`.
#[pyfunction]
#[pyo3(name = "derive_neutral_topic_heading", signature = (anchor_utt))]
fn derive_neutral_topic_heading(anchor_utt: String) -> PyResult<String> {
    derive_neutral_topic_heading_inner(anchor_utt).map_err(error)
}

fn sanitize_topic_heading_framing_inner(
    tajuk: String,
    segment_text: String,
    transcript_lower: String,
) -> Result<String, String> {
    let out = port::sanitize_topic_heading_framing(tajuk, segment_text, transcript_lower)?;
    Ok(out)
}

/// `sanitize_topic_heading_framing`.
#[pyfunction]
#[pyo3(name = "sanitize_topic_heading_framing", signature = (tajuk, segment_text, transcript_lower))]
fn sanitize_topic_heading_framing(
    tajuk: String,
    segment_text: String,
    transcript_lower: String,
) -> PyResult<String> {
    sanitize_topic_heading_framing_inner(tajuk, segment_text, transcript_lower).map_err(error)
}

fn segment_transcript_into_topics_inner(
    turns: Bound<'_, PyAny>,
    allow_fallback_chunking: bool,
) -> Result<Vec<serde_json::Value>, String> {
    let turns: serde_json::Value = crate::pyconv::FromPy::from_py(&turns)?;
    let out = port::segment_transcript_into_topics(turns, allow_fallback_chunking)?;
    Ok(out)
}

/// `segment_transcript_into_topics`.
#[pyfunction]
#[pyo3(name = "segment_transcript_into_topics", signature = (turns, allow_fallback_chunking=false))]
fn segment_transcript_into_topics(
    py: Python<'_>,
    turns: Bound<'_, PyAny>,
    allow_fallback_chunking: bool,
) -> PyResult<Py<PyAny>> {
    segment_transcript_into_topics_inner(turns, allow_fallback_chunking)
        .map_err(error)
        .and_then(|v| crate::pyconv::ToPy::to_py(&v, py))
}

fn deduplicate_same_owner_action_rows_inner(
    rows: Bound<'_, PyAny>,
) -> Result<Vec<serde_json::Value>, String> {
    let rows: serde_json::Value = crate::pyconv::FromPy::from_py(&rows)?;
    let out = port::deduplicate_same_owner_action_rows(rows)?;
    Ok(out)
}

/// `deduplicate_same_owner_action_rows`.
#[pyfunction]
#[pyo3(name = "deduplicate_same_owner_action_rows", signature = (rows))]
fn deduplicate_same_owner_action_rows(
    py: Python<'_>,
    rows: Bound<'_, PyAny>,
) -> PyResult<Py<PyAny>> {
    deduplicate_same_owner_action_rows_inner(rows)
        .map_err(error)
        .and_then(|v| crate::pyconv::ToPy::to_py(&v, py))
}

fn deduplicate_sec2_cross_subtopics_inner(
    topics: Bound<'_, PyAny>,
    threshold: f64,
) -> Result<Vec<serde_json::Value>, String> {
    let topics: serde_json::Value = crate::pyconv::FromPy::from_py(&topics)?;
    let out = port::deduplicate_sec2_cross_subtopics(topics, threshold)?;
    Ok(out)
}

/// `deduplicate_sec2_cross_subtopics`.
#[pyfunction]
#[pyo3(name = "deduplicate_sec2_cross_subtopics", signature = (topics, threshold=0.72))]
fn deduplicate_sec2_cross_subtopics(
    py: Python<'_>,
    topics: Bound<'_, PyAny>,
    threshold: f64,
) -> PyResult<Py<PyAny>> {
    deduplicate_sec2_cross_subtopics_inner(topics, threshold)
        .map_err(error)
        .and_then(|v| crate::pyconv::ToPy::to_py(&v, py))
}

#[pymodule]
#[pyo3(name = "_native")]
fn native_module(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(strip_ungrounded_status_tags, m)?)?;
    m.add_function(wrap_pyfunction!(strip_leading_pic_name, m)?)?;
    m.add_function(wrap_pyfunction!(action_task_richness_key, m)?)?;
    m.add_function(wrap_pyfunction!(validate_raw_action_items, m)?)?;
    m.add_function(wrap_pyfunction!(resolve_named_assignee_in_text, m)?)?;
    m.add_function(wrap_pyfunction!(detect_delegated_target, m)?)?;
    m.add_function(wrap_pyfunction!(derive_neutral_topic_heading, m)?)?;
    m.add_function(wrap_pyfunction!(sanitize_topic_heading_framing, m)?)?;
    m.add_function(wrap_pyfunction!(segment_transcript_into_topics, m)?)?;
    m.add_function(wrap_pyfunction!(deduplicate_same_owner_action_rows, m)?)?;
    m.add_function(wrap_pyfunction!(deduplicate_sec2_cross_subtopics, m)?)?;
    Ok(())
}
