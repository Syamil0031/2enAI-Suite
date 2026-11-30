//! Python bindings for `dialogue_pronouns.py`: generated from the signatures in `port.rs` by rust-anything.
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

fn clean_speaker_prefix_inner(text: String) -> Result<String, String> {
    let out = port::clean_speaker_prefix(text)?;
    Ok(out)
}

/// `clean_speaker_prefix`.
#[pyfunction]
#[pyo3(name = "clean_speaker_prefix", signature = (text))]
fn clean_speaker_prefix(text: String) -> PyResult<String> {
    clean_speaker_prefix_inner(text).map_err(error)
}

fn derive_title_from_transcript_inner(transcript: String) -> Result<String, String> {
    let out = port::derive_title_from_transcript(transcript)?;
    Ok(out)
}

/// `derive_title_from_transcript`.
#[pyfunction]
#[pyo3(name = "derive_title_from_transcript", signature = (transcript))]
fn derive_title_from_transcript(transcript: String) -> PyResult<String> {
    derive_title_from_transcript_inner(transcript).map_err(error)
}

fn clean_spoken_dialogue_for_minutes_inner(text: String) -> Result<String, String> {
    let out = port::clean_spoken_dialogue_for_minutes(text)?;
    Ok(out)
}

/// `clean_spoken_dialogue_for_minutes`.
#[pyfunction]
#[pyo3(name = "clean_spoken_dialogue_for_minutes", signature = (text))]
fn clean_spoken_dialogue_for_minutes(text: String) -> PyResult<String> {
    clean_spoken_dialogue_for_minutes_inner(text).map_err(error)
}

fn clean_third_person_pronouns_inner(text: String) -> Result<String, String> {
    let out = port::clean_third_person_pronouns(text)?;
    Ok(out)
}

/// `clean_third_person_pronouns`.
#[pyfunction]
#[pyo3(name = "clean_third_person_pronouns", signature = (text))]
fn clean_third_person_pronouns(text: String) -> PyResult<String> {
    clean_third_person_pronouns_inner(text).map_err(error)
}

fn convert_to_third_person_minutes_inner(
    text: String,
    chair_title: String,
) -> Result<String, String> {
    let out = port::convert_to_third_person_minutes(text, chair_title)?;
    Ok(out)
}

/// `convert_to_third_person_minutes`.
#[pyfunction]
#[pyo3(name = "convert_to_third_person_minutes", signature = (text, chair_title=String::from("Pengerusi")))]
fn convert_to_third_person_minutes(text: String, chair_title: String) -> PyResult<String> {
    convert_to_third_person_minutes_inner(text, chair_title).map_err(error)
}

fn strip_think_tags_inner(raw: String) -> Result<String, String> {
    let out = port::strip_think_tags(raw)?;
    Ok(out)
}

/// `strip_think_tags`.
#[pyfunction]
#[pyo3(name = "strip_think_tags", signature = (raw))]
fn strip_think_tags(raw: String) -> PyResult<String> {
    strip_think_tags_inner(raw).map_err(error)
}

fn repair_truncated_json_inner(raw: String) -> Result<serde_json::Value, String> {
    let out = port::repair_truncated_json(raw)?;
    Ok(out)
}

/// `repair_truncated_json`.
#[pyfunction]
#[pyo3(name = "repair_truncated_json", signature = (raw))]
fn repair_truncated_json(py: Python<'_>, raw: String) -> PyResult<Py<PyAny>> {
    repair_truncated_json_inner(raw)
        .map_err(error)
        .and_then(|v| crate::pyconv::ToPy::to_py(&v, py))
}

#[pymodule]
#[pyo3(name = "_native")]
fn native_module(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(clean_speaker_prefix, m)?)?;
    m.add_function(wrap_pyfunction!(derive_title_from_transcript, m)?)?;
    m.add_function(wrap_pyfunction!(clean_spoken_dialogue_for_minutes, m)?)?;
    m.add_function(wrap_pyfunction!(clean_third_person_pronouns, m)?)?;
    m.add_function(wrap_pyfunction!(convert_to_third_person_minutes, m)?)?;
    m.add_function(wrap_pyfunction!(strip_think_tags, m)?)?;
    m.add_function(wrap_pyfunction!(repair_truncated_json, m)?)?;
    Ok(())
}
