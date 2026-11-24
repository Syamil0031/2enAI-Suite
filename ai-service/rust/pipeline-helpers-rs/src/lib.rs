//! Python bindings for `pipeline_helpers.py`: generated from the signatures in `port.rs` by rust-anything.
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

fn is_placeholder_or_template_inner(s: String) -> Result<bool, String> {
    let out = port::is_placeholder_or_template(s)?;
    Ok(out)
}

/// `is_placeholder_or_template`.
#[pyfunction]
#[pyo3(name = "is_placeholder_or_template", signature = (s))]
fn is_placeholder_or_template(s: String) -> PyResult<bool> {
    is_placeholder_or_template_inner(s).map_err(error)
}

fn classify_transcript_turn_inner(
    utt_text: String,
    explicit_speakers: Vec<String>,
) -> Result<String, String> {
    let out = port::classify_transcript_turn(utt_text, explicit_speakers)?;
    Ok(out)
}

/// `classify_transcript_turn`.
#[pyfunction]
#[pyo3(name = "classify_transcript_turn", signature = (utt_text, explicit_speakers))]
fn classify_transcript_turn(utt_text: String, explicit_speakers: Vec<String>) -> PyResult<String> {
    classify_transcript_turn_inner(utt_text, explicit_speakers).map_err(error)
}

fn is_heading_echo_inner(topic_text: String, sub_text: String) -> Result<bool, String> {
    let out = port::is_heading_echo(topic_text, sub_text)?;
    Ok(out)
}

/// `is_heading_echo`.
#[pyfunction]
#[pyo3(name = "is_heading_echo", signature = (topic_text, sub_text))]
fn is_heading_echo(topic_text: String, sub_text: String) -> PyResult<bool> {
    is_heading_echo_inner(topic_text, sub_text).map_err(error)
}

fn is_pending_contradiction_inner(
    decision_str: String,
    transcript_lower: String,
) -> Result<bool, String> {
    let out = port::is_pending_contradiction(decision_str, transcript_lower)?;
    Ok(out)
}

/// `is_pending_contradiction`.
#[pyfunction]
#[pyo3(name = "is_pending_contradiction", signature = (decision_str, transcript_lower))]
fn is_pending_contradiction(decision_str: String, transcript_lower: String) -> PyResult<bool> {
    is_pending_contradiction_inner(decision_str, transcript_lower).map_err(error)
}

fn polish_sec3_tone_and_tense_inner(
    dec_str: String,
    turns: Bound<'_, PyAny>,
) -> Result<String, String> {
    let turns: serde_json::Value = crate::pyconv::FromPy::from_py(&turns)?;
    let out = port::polish_sec3_tone_and_tense(dec_str, turns)?;
    Ok(out)
}

/// `polish_sec3_tone_and_tense`.
#[pyfunction]
#[pyo3(name = "polish_sec3_tone_and_tense", signature = (dec_str, turns))]
fn polish_sec3_tone_and_tense(dec_str: String, turns: Bound<'_, PyAny>) -> PyResult<String> {
    polish_sec3_tone_and_tense_inner(dec_str, turns).map_err(error)
}

fn find_true_speaker_for_task_inner(
    task_text: String,
    fallback_spk: String,
    raw_task_uncleaned: String,
    turns: Bound<'_, PyAny>,
    explicit_speakers: Vec<String>,
) -> Result<String, String> {
    let turns: serde_json::Value = crate::pyconv::FromPy::from_py(&turns)?;
    let out = port::find_true_speaker_for_task(
        task_text,
        fallback_spk,
        raw_task_uncleaned,
        turns,
        explicit_speakers,
    )?;
    Ok(out)
}

/// `find_true_speaker_for_task`.
#[pyfunction]
#[pyo3(name = "find_true_speaker_for_task", signature = (task_text, fallback_spk, raw_task_uncleaned, turns, explicit_speakers))]
fn find_true_speaker_for_task(
    task_text: String,
    fallback_spk: String,
    raw_task_uncleaned: String,
    turns: Bound<'_, PyAny>,
    explicit_speakers: Vec<String>,
) -> PyResult<String> {
    find_true_speaker_for_task_inner(
        task_text,
        fallback_spk,
        raw_task_uncleaned,
        turns,
        explicit_speakers,
    )
    .map_err(error)
}

fn grounded_deadline_for_task_inner(
    task_text: String,
    assignee: String,
    turns: Bound<'_, PyAny>,
    explicit_speakers: Vec<String>,
    closing_recap_start_idx: i64,
) -> Result<serde_json::Value, String> {
    let turns: serde_json::Value = crate::pyconv::FromPy::from_py(&turns)?;
    let out = port::grounded_deadline_for_task(
        task_text,
        assignee,
        turns,
        explicit_speakers,
        closing_recap_start_idx,
    )?;
    Ok(out)
}

/// `grounded_deadline_for_task`.
#[pyfunction]
#[pyo3(name = "grounded_deadline_for_task", signature = (task_text, assignee, turns, explicit_speakers, closing_recap_start_idx))]
fn grounded_deadline_for_task(
    py: Python<'_>,
    task_text: String,
    assignee: String,
    turns: Bound<'_, PyAny>,
    explicit_speakers: Vec<String>,
    closing_recap_start_idx: i64,
) -> PyResult<Py<PyAny>> {
    grounded_deadline_for_task_inner(
        task_text,
        assignee,
        turns,
        explicit_speakers,
        closing_recap_start_idx,
    )
    .map_err(error)
    .and_then(|v| crate::pyconv::ToPy::to_py(&v, py))
}

#[pymodule]
#[pyo3(name = "_native")]
fn native_module(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(is_placeholder_or_template, m)?)?;
    m.add_function(wrap_pyfunction!(classify_transcript_turn, m)?)?;
    m.add_function(wrap_pyfunction!(is_heading_echo, m)?)?;
    m.add_function(wrap_pyfunction!(is_pending_contradiction, m)?)?;
    m.add_function(wrap_pyfunction!(polish_sec3_tone_and_tense, m)?)?;
    m.add_function(wrap_pyfunction!(find_true_speaker_for_task, m)?)?;
    m.add_function(wrap_pyfunction!(grounded_deadline_for_task, m)?)?;
    Ok(())
}
