//! Python bindings for `doc_text_utils.py`: generated from the signatures in `port.rs` by rust-anything.
//! Regenerate with `rust-anything refresh` after changing them.

#![allow(clippy::too_many_arguments)]

use pyo3::prelude::*;

pub mod port;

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

fn dedup_doc_heading_inner(text: String) -> Result<String, String> {
    let out = port::dedup_doc_heading(text)?;
    Ok(out)
}

/// `dedup_doc_heading`.
#[pyfunction]
#[pyo3(name = "dedup_doc_heading", signature = (text))]
fn dedup_doc_heading(text: String) -> PyResult<String> {
    dedup_doc_heading_inner(text).map_err(error)
}

fn clean_doc_action_task_inner(tindakan: String) -> Result<String, String> {
    let out = port::clean_doc_action_task(tindakan)?;
    Ok(out)
}

/// `clean_doc_action_task`.
#[pyfunction]
#[pyo3(name = "clean_doc_action_task", signature = (tindakan))]
fn clean_doc_action_task(tindakan: String) -> PyResult<String> {
    clean_doc_action_task_inner(tindakan).map_err(error)
}

fn clean_doc_action_deadline_inner(sasaran: String) -> Result<String, String> {
    let out = port::clean_doc_action_deadline(sasaran)?;
    Ok(out)
}

/// `clean_doc_action_deadline`.
#[pyfunction]
#[pyo3(name = "clean_doc_action_deadline", signature = (sasaran))]
fn clean_doc_action_deadline(sasaran: String) -> PyResult<String> {
    clean_doc_action_deadline_inner(sasaran).map_err(error)
}

fn clean_doc_subpoint_text_inner(raw_sub: String, num_prefix: String) -> Result<String, String> {
    let out = port::clean_doc_subpoint_text(raw_sub, num_prefix)?;
    Ok(out)
}

/// `clean_doc_subpoint_text`.
#[pyfunction]
#[pyo3(name = "clean_doc_subpoint_text", signature = (raw_sub, num_prefix = String::new()))]
fn clean_doc_subpoint_text(raw_sub: String, num_prefix: String) -> PyResult<String> {
    clean_doc_subpoint_text_inner(raw_sub, num_prefix).map_err(error)
}

fn clean_doc_decision_text_inner(raw_dec: String, dec_idx: i64) -> Result<String, String> {
    let out = port::clean_doc_decision_text(raw_dec, dec_idx)?;
    Ok(out)
}

/// `clean_doc_decision_text`.
#[pyfunction]
#[pyo3(name = "clean_doc_decision_text", signature = (raw_dec, dec_idx))]
fn clean_doc_decision_text(raw_dec: String, dec_idx: i64) -> PyResult<String> {
    clean_doc_decision_text_inner(raw_dec, dec_idx).map_err(error)
}

#[pymodule]
#[pyo3(name = "_native")]
fn native_module(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(dedup_doc_heading, m)?)?;
    m.add_function(wrap_pyfunction!(clean_doc_action_task, m)?)?;
    m.add_function(wrap_pyfunction!(clean_doc_action_deadline, m)?)?;
    m.add_function(wrap_pyfunction!(clean_doc_subpoint_text, m)?)?;
    m.add_function(wrap_pyfunction!(clean_doc_decision_text, m)?)?;
    Ok(())
}
