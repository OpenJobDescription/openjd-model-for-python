// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: Apache-2.0

//! Template-time types of the `ENV_PARAMS` extension (RFC 0010).
//!
//! Mirror `openjd_model::template::{EnvironmentActivation, ExprField,
//! EnvironmentParameterDefinition, EnvironmentParameterValue,
//! EnvironmentParameterValueMap}`. openjd-model 0.18.0 decodes these
//! fields but does not yet act on them at job creation, and it marks the
//! extension unstable: decoding accepts a template that lists
//! `ENV_PARAMS` only with `CallerLimits(accept_unreleased_env_params=True)`.
//!
//! `EnvironmentParameterValue` and `EnvironmentParameterValueMap` have no
//! pyclass. A value is an `openjd.expr.FormatString` (a string containing
//! `{{`) or the literal as written (`str`, `int`, `float`, `bool`, `list`,
//! `dict` or `None`), and a map is a `dict[str, value]`.

use std::collections::BTreeMap;

use pyo3::prelude::*;
use pyo3::types::{PyDict, PyStringMethods, PyTuple, PyType};
#[cfg(feature = "stub-gen")]
use pyo3_stub_gen::derive::*;

use openjd_expr::FormatString;
use openjd_model::template::{
    EnvironmentActivation, EnvironmentParameterDefinition, EnvironmentParameterValue,
    EnvironmentParameterValueMap, ExprField,
};

use super::job_param_defs::job_param_def_to_py;
use super::types::PyJobParameterType;
use crate::expr::PyFormatString;

// ── JSON <-> Python ──

/// Convert a Python object to a `serde_json::Value` through `json.dumps`,
/// so the conversion follows the same rules as `decode_job_template` on a
/// `dict`. An object `json.dumps` cannot write raises its `TypeError`;
/// a NaN or infinite float raises `ValueError`, since JSON has neither.
pub(crate) fn py_to_json(obj: &Bound<'_, PyAny>) -> PyResult<serde_json::Value> {
    let json_mod = obj.py().import("json")?;
    let kwargs = PyDict::new(obj.py());
    kwargs.set_item("allow_nan", false)?;
    let text: String = json_mod
        .call_method("dumps", (obj,), Some(&kwargs))?
        .extract()?;
    serde_json::from_str(&text).map_err(|e| pyo3::exceptions::PyValueError::new_err(e.to_string()))
}

/// Convert a `serde_json::Value` to the matching Python object: `None`,
/// `bool`, `int`, `float`, `str`, `list` or `dict`.
pub(crate) fn json_to_py<'py>(
    py: Python<'py>,
    value: &serde_json::Value,
) -> PyResult<Bound<'py, PyAny>> {
    use pyo3::IntoPyObject;
    use serde_json::Value;
    Ok(match value {
        Value::Null => py.None().into_bound(py),
        Value::Bool(b) => b.into_pyobject(py)?.to_owned().into_any(),
        Value::Number(n) => {
            if let Some(i) = n.as_i64() {
                i.into_pyobject(py)?.into_any()
            } else if let Some(u) = n.as_u64() {
                u.into_pyobject(py)?.into_any()
            } else {
                // Without `arbitrary_precision`, every number that is not
                // an i64 or u64 is an f64.
                n.as_f64().unwrap_or(f64::NAN).into_pyobject(py)?.into_any()
            }
        }
        Value::String(s) => s.into_pyobject(py)?.into_any(),
        Value::Array(arr) => {
            let list = pyo3::types::PyList::empty(py);
            for v in arr {
                list.append(json_to_py(py, v)?)?;
            }
            list.into_any()
        }
        Value::Object(obj) => {
            let d = PyDict::new(py);
            for (k, v) in obj {
                d.set_item(k, json_to_py(py, v)?)?;
            }
            d.into_any()
        }
    })
}

// ── EnvironmentParameterValue ──

/// The Python form of an `EnvironmentParameterValue`: the `FormatString`,
/// or the literal as written.
pub(crate) fn env_param_value_to_py<'py>(
    py: Python<'py>,
    v: &EnvironmentParameterValue,
) -> PyResult<Bound<'py, PyAny>> {
    match v {
        EnvironmentParameterValue::FormatString(fs) => {
            Bound::new(py, PyFormatString { inner: fs.clone() }).map(Bound::into_any)
        }
        EnvironmentParameterValue::Literal(value) => json_to_py(py, value),
        // `EnvironmentParameterValue` is not `#[non_exhaustive]` today; the
        // arm keeps the binding compiling if it becomes so.
        #[allow(unreachable_patterns)]
        _ => Err(pyo3::exceptions::PyNotImplementedError::new_err(
            "internal error: unknown EnvironmentParameterValue variant",
        )),
    }
}

/// Read an `EnvironmentParameterValue` from Python the way decoding reads
/// one from a template: a `str`, or a `FormatString`'s text, that contains
/// `{{` is a format string (a `str` that does not parse raises
/// `ExpressionError`, as `FormatString(...)` does), and a `str` without `{{`
/// is the literal string. Anything else is a literal, converted to JSON.
pub(crate) fn env_param_value_from_py(
    obj: &Bound<'_, PyAny>,
) -> PyResult<EnvironmentParameterValue> {
    // A `FormatString` is read by its text, as decoding reads a string, so
    // one without `{{` is the literal string.
    let text = match obj.extract::<PyFormatString>() {
        Ok(fs) => Some(fs.inner.raw().to_string()),
        Err(_) => obj.extract::<String>().ok(),
    };
    if let Some(s) = text {
        if s.contains("{{") {
            return FormatString::new(&s)
                .map(EnvironmentParameterValue::FormatString)
                .map_err(crate::expr::errors::expr_err_to_py);
        }
        return Ok(EnvironmentParameterValue::Literal(
            serde_json::Value::String(s),
        ));
    }
    Ok(EnvironmentParameterValue::Literal(py_to_json(obj)?))
}

pub(crate) fn env_param_value_map_to_py<'py>(
    py: Python<'py>,
    m: &EnvironmentParameterValueMap,
) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    for (k, v) in &m.0 {
        d.set_item(k, env_param_value_to_py(py, v)?)?;
    }
    Ok(d)
}

pub(crate) fn env_param_value_map_from_py(
    d: &Bound<'_, PyDict>,
) -> PyResult<EnvironmentParameterValueMap> {
    let mut map = BTreeMap::new();
    // Iterate over a snapshot: converting a value runs `json.dumps`, which
    // can call user code (a dict subclass's `items()`) that changes `d`, and
    // PyO3's live dict iterator panics when the size changes under it.
    for item in d.items().iter() {
        let (k, v): (Bound<'_, PyAny>, Bound<'_, PyAny>) = item.extract()?;
        let key: String = k.extract()?;
        map.insert(key, env_param_value_from_py(&v)?);
    }
    Ok(EnvironmentParameterValueMap(map))
}

// ── EnvironmentActivation ──

/// `ENV_PARAMS`: which Sessions of a Job enter an Environment (Template
/// Schemas §4 item 4). An Environment whose `activation` is absent acts as
/// `BY_DEFAULT` in a document that lists `ENV_PARAMS`.
#[cfg_attr(
    feature = "stub-gen",
    gen_stub_pyclass_enum(module = "openjd._openjd_rs")
)]
#[pyclass(
    module = "openjd.model._v1.template",
    name = "EnvironmentActivation",
    eq,
    hash,
    frozen,
    from_py_object
)]
#[derive(Clone, Copy, PartialEq, Eq, Hash)]
#[allow(non_camel_case_types, clippy::upper_case_acronyms)]
pub(crate) enum PyEnvironmentActivation {
    /// Every Session of the Job enters the Environment.
    ALWAYS = 0,
    /// Every Session enters it, except a Step's that declines it or for
    /// which it is disabled.
    BY_DEFAULT = 1,
    /// Only the Sessions of a Step that requests it enter it.
    ON_REQUEST = 2,
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PyEnvironmentActivation {
    /// The value as a template writes it: `"ALWAYS"`, `"BY_DEFAULT"` or
    /// `"ON_REQUEST"`.
    fn as_str(&self) -> &'static str {
        EnvironmentActivation::from(*self).as_str()
    }

    /// Variant name, the same as `as_str()`.
    #[getter]
    fn name(&self) -> &'static str {
        self.as_str()
    }

    /// Parse the value as a template writes it (case-sensitive). Returns
    /// `None` for any other string.
    #[staticmethod]
    fn from_str(s: &str) -> Option<PyEnvironmentActivation> {
        match s {
            "ALWAYS" => Some(Self::ALWAYS),
            "BY_DEFAULT" => Some(Self::BY_DEFAULT),
            "ON_REQUEST" => Some(Self::ON_REQUEST),
            _ => None,
        }
    }

    fn __repr__(&self) -> String {
        format!("EnvironmentActivation.{}", self.as_str())
    }

    fn __str__(&self) -> &'static str {
        self.as_str()
    }

    #[allow(clippy::type_complexity)]
    fn __reduce__<'py>(
        &self,
        py: Python<'py>,
    ) -> PyResult<(Bound<'py, PyAny>, (Bound<'py, PyType>, &'static str))> {
        let helper = py
            .import("openjd._openjd_rs")?
            .getattr("_reconstruct_enum")?;
        Ok((helper, (py.get_type::<Self>(), self.name())))
    }
}

impl From<PyEnvironmentActivation> for EnvironmentActivation {
    fn from(a: PyEnvironmentActivation) -> Self {
        match a {
            PyEnvironmentActivation::ALWAYS => Self::Always,
            PyEnvironmentActivation::BY_DEFAULT => Self::ByDefault,
            PyEnvironmentActivation::ON_REQUEST => Self::OnRequest,
        }
    }
}

impl From<EnvironmentActivation> for PyEnvironmentActivation {
    fn from(a: EnvironmentActivation) -> Self {
        match a {
            EnvironmentActivation::Always => Self::ALWAYS,
            EnvironmentActivation::ByDefault => Self::BY_DEFAULT,
            EnvironmentActivation::OnRequest => Self::ON_REQUEST,
        }
    }
}

// ── ExprField ──

/// The value of an expression field (Template Schemas §7.6), as written,
/// such as an `enableIf`.
///
/// `ExprField(value)` takes the value as a template writes it: a `bool`,
/// `int` or `float` scalar, a `str`, which is always the source of one
/// expression without `{{ }}` (`"true"` is the expression `true`, not the
/// boolean), or `None` for a present `null`. An absent field is `None` in
/// the getter that holds an `ExprField`, never `ExprField(None)`.
#[cfg_attr(feature = "stub-gen", gen_stub_pyclass(module = "openjd._openjd_rs"))]
#[pyclass(
    module = "openjd.model._v1.template",
    name = "ExprField",
    frozen,
    from_py_object
)]
#[derive(Clone)]
pub(crate) struct PyExprField {
    pub(crate) inner: ExprField,
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PyExprField {
    #[new]
    fn new(value: &Bound<'_, PyAny>) -> PyResult<Self> {
        use pyo3::types::{PyBool, PyFloat, PyInt, PyString};
        let inner = if value.is_none() {
            ExprField::Null
        } else if value.is_instance_of::<PyBool>() {
            ExprField::Bool(value.extract()?)
        } else if value.is_instance_of::<PyInt>() {
            // As decoding reads a template number: an i64 is `Int`, one
            // above i64::MAX that fits u64 is refused, and any other is read
            // as the nearest float, as JSON number parsing reads it.
            if let Ok(i) = value.extract::<i64>() {
                ExprField::Int(i)
            } else if value.extract::<u64>().is_ok() {
                return Err(pyo3::exceptions::PyOverflowError::new_err(
                    "an ExprField integer from 2**63 to 2**64 - 1 is refused, as \
                     decoding refuses it",
                ));
            } else {
                // `int.__float__`, not the subclass's own `__float__`, so a
                // subclass cannot turn the value into NaN or infinity.
                let f: f64 = value
                    .py()
                    .get_type::<PyInt>()
                    .call_method1("__float__", (value,))?
                    .extract()?;
                ExprField::Float(f)
            }
        } else if value.is_instance_of::<PyFloat>() {
            let f: f64 = value.extract()?;
            if !f.is_finite() {
                return Err(pyo3::exceptions::PyValueError::new_err(
                    "an ExprField float must be finite",
                ));
            }
            ExprField::Float(f)
        } else if value.is_instance_of::<PyString>() {
            ExprField::Expression(value.extract()?)
        } else {
            return Err(pyo3::exceptions::PyTypeError::new_err(format!(
                "ExprField() takes a bool, int, float, str or None, not {}",
                value.get_type().name()?
            )));
        };
        Ok(Self { inner })
    }

    /// The value as written: a `bool`, `int` or `float` scalar, the
    /// expression source as a `str`, or `None` for a present `null`.
    #[getter]
    fn value<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        use pyo3::IntoPyObject;
        Ok(match &self.inner {
            ExprField::Bool(b) => b.into_pyobject(py)?.to_owned().into_any(),
            ExprField::Int(i) => i.into_pyobject(py)?.into_any(),
            ExprField::Float(f) => f.into_pyobject(py)?.into_any(),
            ExprField::Expression(s) => s.into_pyobject(py)?.into_any(),
            ExprField::Null => py.None().into_bound(py),
            #[allow(unreachable_patterns)]
            _ => {
                return Err(pyo3::exceptions::PyNotImplementedError::new_err(
                    "internal error: unknown ExprField variant",
                ))
            }
        })
    }

    /// Which form the value has: `"bool"`, `"int"`, `"float"`,
    /// `"expression"` or `"null"`.
    #[getter]
    fn kind(&self) -> &'static str {
        match &self.inner {
            ExprField::Bool(_) => "bool",
            ExprField::Int(_) => "int",
            ExprField::Float(_) => "float",
            ExprField::Expression(_) => "expression",
            ExprField::Null => "null",
            #[allow(unreachable_patterns)]
            _ => "unknown",
        }
    }

    /// The boolean scalar, or `None` for any other value, an expression
    /// included (even a constant one such as `"true"`).
    fn as_bool(&self) -> Option<bool> {
        self.inner.as_bool()
    }

    fn __eq__(&self, other: PyRef<'_, Self>) -> bool {
        other.inner == self.inner
    }

    fn __hash__(&self) -> u64 {
        use std::hash::{Hash, Hasher};
        let mut h = std::collections::hash_map::DefaultHasher::new();
        match &self.inner {
            ExprField::Bool(b) => (0u8, *b).hash(&mut h),
            ExprField::Int(i) => (1u8, *i).hash(&mut h),
            ExprField::Float(f) => (2u8, f.to_bits()).hash(&mut h),
            ExprField::Expression(s) => (3u8, s).hash(&mut h),
            ExprField::Null => 4u8.hash(&mut h),
            #[allow(unreachable_patterns)]
            _ => 5u8.hash(&mut h),
        }
        h.finish()
    }

    /// `ExprField(<value>)`, with the value as Python's `repr` writes it,
    /// so the text evaluates back to an equal `ExprField`.
    fn __repr__(&self, py: Python<'_>) -> PyResult<String> {
        let value = self.value(py)?;
        Ok(format!("ExprField({})", value.repr()?.to_cow()?))
    }

    #[allow(clippy::type_complexity)]
    fn __reduce__<'py>(
        &self,
        py: Python<'py>,
    ) -> PyResult<(Bound<'py, PyType>, Bound<'py, PyTuple>)> {
        Ok((py.get_type::<Self>(), PyTuple::new(py, [self.value(py)?])?))
    }
}

// ── EnvironmentParameterDefinition ──

/// One `ENV_PARAMS` Environment parameter definition (Template Schemas
/// §4.5): the shape of a Job Parameter definition of the same `type`,
/// except that `default` may be a format string.
///
/// `EnvironmentParameterDefinition(definition)` decodes the template form
/// of one definition from a `dict`, as decoding a template does, and
/// raises `DecodeValidationError` for one that does not decode. It checks
/// only the decode; template validation checks the rest.
///
/// It pickles through its template form.
#[cfg_attr(feature = "stub-gen", gen_stub_pyclass(module = "openjd._openjd_rs"))]
#[pyclass(
    module = "openjd.model._v1.template",
    name = "EnvironmentParameterDefinition",
    frozen,
    from_py_object
)]
#[derive(Clone)]
pub(crate) struct PyEnvironmentParameterDefinition {
    pub(crate) inner: EnvironmentParameterDefinition,
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PyEnvironmentParameterDefinition {
    #[new]
    fn new(definition: &Bound<'_, PyDict>) -> PyResult<Self> {
        // A `FormatString` default, as the `default` getter returns one, is
        // read by its text.
        let definition = definition.copy()?;
        if let Some(d) = definition.get_item("default")? {
            if let Ok(fs) = d.extract::<PyFormatString>() {
                definition.set_item("default", fs.inner.raw())?;
            }
        }
        let value = py_to_json(definition.as_any())?;
        let inner: EnvironmentParameterDefinition = serde_json::from_value(value)
            .map_err(|e| super::errors::PyDecodeValidationError::new_err(e.to_string()))?;
        Ok(Self { inner })
    }

    /// The parameter's name.
    #[getter]
    fn name(&self) -> &str {
        self.inner.name()
    }

    /// The parameter's type.
    #[getter]
    fn r#type(&self) -> PyJobParameterType {
        PyJobParameterType::from(self.inner.job_param_type())
    }

    /// The type as the specification spells it (`"STRING"`,
    /// `"LIST[PATH]"`, ...).
    #[getter]
    fn type_name(&self) -> &str {
        self.inner.type_name()
    }

    /// The definition without its `default`, as the matching
    /// `Job*ParameterDefinition`. Its own `default` is always `None`; the
    /// default is `default` here.
    #[getter]
    fn definition<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        job_param_def_to_py(py, &self.inner.definition)
    }

    /// The `default` as written: a `FormatString` for a string containing
    /// `{{`, otherwise the literal (`str`, `int`, `float`, `bool`, `list`
    /// or `dict`), or `None` when there is no default. Template validation
    /// does not check it.
    #[getter]
    fn default<'py>(&self, py: Python<'py>) -> PyResult<Option<Bound<'py, PyAny>>> {
        self.inner
            .default
            .as_ref()
            .map(|v| env_param_value_to_py(py, v))
            .transpose()
    }

    /// Pickle support, through the template form of the definition.
    #[allow(clippy::type_complexity)]
    fn __reduce__<'py>(&self, py: Python<'py>) -> PyResult<(Bound<'py, PyAny>, (String,))> {
        let helper = py
            .import("openjd._openjd_rs")?
            .getattr("_reconstruct_environment_parameter_definition")?;
        Ok((
            helper,
            (super::param_def_json::env_param_def_to_json(&self.inner).to_string(),),
        ))
    }

    fn __repr__(&self) -> String {
        format!(
            "EnvironmentParameterDefinition(name={:?}, type={:?})",
            self.inner.name(),
            self.inner.type_name()
        )
    }
}

/// Pickle helper: decode an `EnvironmentParameterDefinition` from the
/// template form `__reduce__` wrote.
#[cfg_attr(
    feature = "stub-gen",
    gen_stub_pyfunction(module = "openjd._openjd_rs")
)]
#[pyfunction]
pub(crate) fn _reconstruct_environment_parameter_definition(
    json: &str,
) -> PyResult<PyEnvironmentParameterDefinition> {
    let inner: EnvironmentParameterDefinition = serde_json::from_str(json).map_err(|e| {
        pyo3::exceptions::PyValueError::new_err(format!(
            "Failed to unpickle an EnvironmentParameterDefinition: {e}"
        ))
    })?;
    Ok(PyEnvironmentParameterDefinition { inner })
}
