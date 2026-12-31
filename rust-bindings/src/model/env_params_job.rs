// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: Apache-2.0

//! Job-side types of the `ENV_PARAMS` extension (RFC 0010), and the
//! entry points that check a Job Template against attached Environment
//! Templates.
//!
//! Wrap `openjd_model::job::{Document, EnvironmentRef,
//! EnvironmentParameterValues, StepEnvironmentStatuses,
//! StepEnvironmentStatus, SupersedingEnvironment, OptionalEntryNotFound,
//! EnvironmentStatus, EnvironmentScope, DiscardedHostRequirement,
//! HostRequirementKind}`, `openjd_model::job::is_environment_parameter_symbol`
//! and `openjd_model::{check_environment_templates,
//! known_environment_statuses}`.

use pyo3::prelude::*;
use pyo3::types::{PyDict, PyTuple, PyType};
#[cfg(feature = "stub-gen")]
use pyo3_stub_gen::derive::*;

use openjd_model::job::{Document, EnvironmentParameterValues, EnvironmentRef};
use openjd_model::template::EnvironmentTemplate;
use openjd_model::AttachedEnvironmentTemplate;

use super::errors::model_err_to_py;
use super::profile::PyValidationContext;
use super::template::{PyEnvironmentTemplate, PyJobTemplate};
use crate::expr::PySerializedSymbolTable;

// ── Document ──

/// The document of a submission that declares something: the Job Template,
/// or the Environment Template attached at ``index``, with the ``label``
/// the caller gave it. Mirrors the two variants of ``openjd_model::job::Document``:
/// ``Document.job_template()`` and ``Document.environment_template(index=..., label=...)``
/// build them, and ``index`` and ``label`` are ``None`` for the Job Template.
/// Two are equal only when kind, ``index`` and ``label`` all are. Not to be
/// confused with ``DocumentType``, which is a template's text format.
#[cfg_attr(feature = "stub-gen", gen_stub_pyclass(module = "openjd._openjd_rs"))]
#[pyclass(
    module = "openjd.model._v1.job",
    name = "Document",
    frozen,
    eq,
    ord,
    hash,
    from_py_object
)]
#[derive(Clone, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub(crate) struct PyDocument {
    pub(crate) inner: Document,
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PyDocument {
    /// The Job Template.
    #[staticmethod]
    fn job_template() -> Self {
        Self {
            inner: Document::JobTemplate,
        }
    }

    /// The Environment Template attached at ``index``.
    #[staticmethod]
    #[pyo3(signature = (*, index, label=None))]
    fn environment_template(index: usize, label: Option<&str>) -> Self {
        Self {
            inner: Document::EnvironmentTemplate {
                index,
                label: label.map(str::to_owned),
            },
        }
    }

    /// The attachment index, or ``None`` for the Job Template.
    #[getter]
    fn index(&self) -> Option<usize> {
        match &self.inner {
            Document::EnvironmentTemplate { index, .. } => Some(*index),
            Document::JobTemplate => None,
        }
    }

    /// The attachment label, or ``None``.
    #[getter]
    fn label(&self) -> Option<&str> {
        match &self.inner {
            Document::EnvironmentTemplate { label, .. } => label.as_deref(),
            Document::JobTemplate => None,
        }
    }

    fn __str__(&self) -> String {
        self.inner.to_string()
    }

    fn __repr__(&self) -> String {
        match &self.inner {
            Document::EnvironmentTemplate { index, label } => match label {
                Some(l) => format!("Document.environment_template(index={index}, label={l:?})"),
                None => format!("Document.environment_template(index={index})"),
            },
            Document::JobTemplate => "Document.job_template()".to_string(),
        }
    }

    /// Pickle support — round-trips through the static constructors, the
    /// keyword-only ``environment_template`` through ``_reconstruct_kwargs``.
    #[allow(clippy::type_complexity)] // pickle reducer tuple shape is by design
    fn __reduce__<'py>(&self, py: Python<'py>) -> PyResult<(Bound<'py, PyAny>, Py<PyTuple>)> {
        let cls = py.get_type::<Self>();
        match &self.inner {
            Document::EnvironmentTemplate { index, label } => {
                let helper = py
                    .import("openjd._openjd_rs")?
                    .getattr("_reconstruct_kwargs")?;
                let kwargs = PyDict::new(py);
                kwargs.set_item("index", *index)?;
                kwargs.set_item("label", label.clone())?;
                let args = PyTuple::new(
                    py,
                    [cls.getattr("environment_template")?, kwargs.into_any()],
                )?;
                Ok((helper, args.unbind()))
            }
            Document::JobTemplate => {
                Ok((cls.getattr("job_template")?, PyTuple::empty(py).unbind()))
            }
        }
    }
}

// ── EnvironmentRef ──

/// A Job Environment named by its document and name.
#[cfg_attr(feature = "stub-gen", gen_stub_pyclass(module = "openjd._openjd_rs"))]
#[pyclass(
    module = "openjd.model._v1.job",
    name = "EnvironmentRef",
    frozen,
    eq,
    hash,
    from_py_object
)]
#[derive(Clone, PartialEq, Eq, Hash)]
pub(crate) struct PyEnvironmentRef {
    pub(crate) inner: EnvironmentRef,
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PyEnvironmentRef {
    #[new]
    #[pyo3(signature = (*, document, environment))]
    fn new(document: &PyDocument, environment: String) -> Self {
        Self {
            inner: EnvironmentRef {
                document: document.inner.clone(),
                environment,
            },
        }
    }

    /// The document that defines the Environment.
    #[getter]
    fn document(&self) -> PyDocument {
        PyDocument {
            inner: self.inner.document.clone(),
        }
    }

    /// The Environment's name, unique within ``document``.
    #[getter]
    fn environment(&self) -> &str {
        &self.inner.environment
    }

    fn __repr__(&self) -> String {
        format!(
            "EnvironmentRef(document={}, environment={:?})",
            PyDocument {
                inner: self.inner.document.clone()
            }
            .__repr__(),
            self.inner.environment
        )
    }

    /// Pickle support — round-trips through ``__init__``.
    #[allow(clippy::type_complexity)] // pickle reducer tuple shape is by design
    fn __reduce__<'py>(&self, py: Python<'py>) -> PyResult<(Bound<'py, PyAny>, Py<PyTuple>)> {
        let helper = py
            .import("openjd._openjd_rs")?
            .getattr("_reconstruct_kwargs")?;
        let kwargs = PyDict::new(py);
        kwargs.set_item("document", self.document())?;
        kwargs.set_item("environment", &self.inner.environment)?;
        let args = PyTuple::new(py, [py.get_type::<Self>().into_any(), kwargs.into_any()])?;
        Ok((helper, args.unbind()))
    }
}

// ── EnvironmentParameterValues ──

/// The effective ENV_PARAMS values one Step supplies to one Environment.
///
/// ``values`` holds one entry per parameter, keyed by the bare parameter
/// name and typed with the parameter's own expression type (``path``,
/// ``list[path]``, ``int``, ...). PATH values are not path-mapped; a
/// RANGE_EXPR value is in canonical form. A Session takes them in the
/// symbol table it enters the Environment with: pass
/// ``environment_symbol_table(base=...)`` as
/// ``Session.enter_environment(resolved_symtab=...)``.
#[cfg_attr(feature = "stub-gen", gen_stub_pyclass(module = "openjd._openjd_rs"))]
#[pyclass(
    module = "openjd.model._v1.job",
    name = "EnvironmentParameterValues",
    frozen,
    eq,
    hash,
    from_py_object
)]
#[derive(Clone, PartialEq, Eq, Hash)]
pub(crate) struct PyEnvironmentParameterValues {
    pub(crate) inner: EnvironmentParameterValues,
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PyEnvironmentParameterValues {
    /// All three are required, as openjd-model's fields are: an Environment
    /// name is unique only within its ``document``.
    #[new]
    #[pyo3(signature = (*, document, environment, values))]
    fn new(document: &PyDocument, environment: String, values: &PySerializedSymbolTable) -> Self {
        Self {
            inner: EnvironmentParameterValues {
                document: document.inner.clone(),
                environment,
                values: values.inner.clone(),
            },
        }
    }

    /// The document that defines the Environment the values are for.
    #[getter]
    fn document(&self) -> PyDocument {
        PyDocument {
            inner: self.inner.document.clone(),
        }
    }

    /// The name of the Environment the values are for, unique within
    /// ``document``.
    #[getter]
    fn environment(&self) -> &str {
        &self.inner.environment
    }

    /// The values, one entry per parameter keyed by its bare name and typed
    /// with the parameter's expression type. PATH values are not
    /// path-mapped.
    #[getter]
    fn values(&self) -> PySerializedSymbolTable {
        PySerializedSymbolTable {
            inner: self.inner.values.clone(),
        }
    }

    /// Template Schemas §3.2.2 equality of the values: the same type and
    /// string form for each, so a FLOAT by the text it was written with
    /// (``3.10`` is not ``3.1``), a STRING by code points, and a RANGE_EXPR
    /// by the integers it denotes. Document and Environment name are not
    /// compared.
    fn values_equal(&self, other: &PyEnvironmentParameterValues) -> bool {
        self.inner.values_equal(&other.inner)
    }

    /// The symbol table a Session enters the Environment with (Template Schemas
    /// §4.5): ``base`` without its ``Env.Param.*`` and ``Env.RawParam.*``
    /// entries, plus ``Env.RawParam.<name>`` for every value and
    /// ``Env.Param.<name>`` for every value that is not a PATH or
    /// LIST[PATH], the whole symbol table sorted by name. A PATH value is a
    /// ``string`` and a LIST[PATH] value a ``list[string]``, under
    /// ``Env.RawParam`` only; the Session binds their ``Env.Param``,
    /// path-mapped with its rules.
    ///
    /// ``base`` is required: the rest of the Environment's symbol table,
    /// normally its own ``resolved_symtab``, which holds the symbols that
    /// ``Environment.resolved_symtab`` lists (the ones the Environment
    /// references, with the ``RawParam.*`` in place of the ``Param.*`` of a
    /// PATH parameter). The Session builds none of them itself.
    ///
    /// Raises ``ValueError`` when ``values`` does not read, ``base`` is not a
    /// JSON array, or the result has more than the symbol table entry cap.
    #[pyo3(signature = (*, base))]
    fn environment_symbol_table(
        &self,
        base: &PySerializedSymbolTable,
    ) -> PyResult<PySerializedSymbolTable> {
        self.inner
            .environment_symbol_table(&base.inner)
            .map(|inner| PySerializedSymbolTable { inner })
            .map_err(|e| pyo3::exceptions::PyValueError::new_err(e.to_string()))
    }

    /// The JSON transport form, ``{"document": {...}, "environment": ...,
    /// "values": [...]}``.
    fn to_json_str(&self) -> PyResult<String> {
        serde_json::to_string(&self.inner).map_err(|e| {
            pyo3::exceptions::PyValueError::new_err(format!(
                "Failed to serialize EnvironmentParameterValues: {e}"
            ))
        })
    }

    /// Inverse of ``to_json_str``. Raises ``ValueError`` on malformed text.
    #[classmethod]
    fn from_json_str(_cls: &Bound<'_, PyType>, json: &str) -> PyResult<Self> {
        serde_json::from_str(json)
            .map(|inner| Self { inner })
            .map_err(|e| {
                pyo3::exceptions::PyValueError::new_err(format!(
                    "Failed to parse EnvironmentParameterValues JSON: {e}"
                ))
            })
    }

    fn __repr__(&self) -> String {
        format!(
            "EnvironmentParameterValues(document={}, environment={:?})",
            PyDocument {
                inner: self.inner.document.clone()
            }
            .__repr__(),
            self.inner.environment
        )
    }

    #[allow(clippy::type_complexity)] // pickle reducer tuple shape is by design
    fn __reduce__<'py>(&self, py: Python<'py>) -> PyResult<(Bound<'py, PyAny>, Py<PyTuple>)> {
        let json = self.to_json_str()?;
        let from_json = py.get_type::<Self>().getattr("from_json_str")?;
        let args = PyTuple::new(py, [json])?;
        Ok((from_json, args.unbind()))
    }
}

/// Whether ``name`` starts ``Env.Param.`` or ``Env.RawParam.``: the names
/// ``EnvironmentParameterValues.environment_symbol_table`` writes and a
/// Session takes an Environment's parameter values from.
#[cfg_attr(
    feature = "stub-gen",
    gen_stub_pyfunction(module = "openjd._openjd_rs")
)]
#[pyfunction(name = "is_environment_parameter_symbol")]
#[pyo3(signature = (name))]
pub(crate) fn py_is_environment_parameter_symbol(name: &str) -> bool {
    openjd_model::job::is_environment_parameter_symbol(name)
}

// ── DiscardedHostRequirement ──

/// The kind of a discarded ``hostRequirements`` entry (Template Schemas
/// §3.3): an ``amounts`` entry or an ``attributes`` entry.
#[cfg_attr(
    feature = "stub-gen",
    gen_stub_pyclass_enum(module = "openjd._openjd_rs")
)]
#[pyclass(
    module = "openjd.model._v1.job",
    name = "HostRequirementKind",
    eq,
    eq_int,
    frozen,
    hash,
    from_py_object
)]
#[derive(Clone, Copy, PartialEq, Eq, Hash)]
#[allow(non_camel_case_types, clippy::upper_case_acronyms)]
pub(crate) enum PyHostRequirementKind {
    AMOUNT = 0,
    ATTRIBUTE = 1,
}

impl From<openjd_model::job::HostRequirementKind> for PyHostRequirementKind {
    fn from(v: openjd_model::job::HostRequirementKind) -> Self {
        match v {
            openjd_model::job::HostRequirementKind::Amount => Self::AMOUNT,
            openjd_model::job::HostRequirementKind::Attribute => Self::ATTRIBUTE,
        }
    }
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PyHostRequirementKind {
    /// Variant name as a string (``"AMOUNT"`` or ``"ATTRIBUTE"``).
    #[getter]
    fn name(&self) -> &'static str {
        match self {
            Self::AMOUNT => "AMOUNT",
            Self::ATTRIBUTE => "ATTRIBUTE",
        }
    }

    fn __repr__(&self) -> String {
        format!("HostRequirementKind.{}", self.name())
    }

    /// Pickle support — round-trips through the variant name.
    #[allow(clippy::type_complexity)] // pickle reducer tuple shape is by design
    fn __reduce__<'py>(
        &self,
        py: Python<'py>,
    ) -> PyResult<(
        Bound<'py, PyAny>,
        (Bound<'py, pyo3::types::PyType>, &'static str),
    )> {
        let helper = py
            .import("openjd._openjd_rs")?
            .getattr("_reconstruct_enum")?;
        Ok((helper, (py.get_type::<Self>(), self.name())))
    }
}

/// A host requirement that resolved to nothing for a Step and was
/// discarded (``ENV_PARAMS``, Template Schemas §3.3): an amount whose
/// ``min`` and ``max`` both resolved to ``null``, or an attribute whose
/// ``anyOf`` and ``allOf``, each written as one expression, resolved to
/// ``null``. For display.
#[cfg_attr(feature = "stub-gen", gen_stub_pyclass(module = "openjd._openjd_rs"))]
#[pyclass(
    module = "openjd.model._v1.job",
    name = "DiscardedHostRequirement",
    frozen,
    eq,
    hash,
    from_py_object
)]
#[derive(Clone, PartialEq, Eq, Hash)]
pub(crate) struct PyDiscardedHostRequirement {
    pub(crate) inner: openjd_model::job::DiscardedHostRequirement,
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PyDiscardedHostRequirement {
    /// The Environment whose ``hostRequirements`` held it, or ``None`` for
    /// the Step's own.
    #[getter]
    fn environment(&self) -> Option<PyEnvironmentRef> {
        self.inner
            .environment
            .as_ref()
            .map(|e| PyEnvironmentRef { inner: e.clone() })
    }

    /// Whether it was an amount or an attribute requirement.
    #[getter]
    fn kind(&self) -> PyHostRequirementKind {
        self.inner.kind.into()
    }

    /// Its resolved capability name.
    #[getter]
    fn name(&self) -> String {
        self.inner.name.clone()
    }

    fn __repr__(&self) -> String {
        let env = match &self.inner.environment {
            Some(e) => PyEnvironmentRef { inner: e.clone() }.__repr__(),
            None => "None".to_string(),
        };
        format!(
            "DiscardedHostRequirement(environment={env}, kind={}, name={:?})",
            PyHostRequirementKind::from(self.inner.kind).__repr__(),
            self.inner.name
        )
    }
}

// ── Environment statuses ──

/// Whether one Step's Sessions enter an Environment they considered, and if
/// not, which decision of Template Schemas §7.4.1 left it out.
#[cfg_attr(
    feature = "stub-gen",
    gen_stub_pyclass_enum(module = "openjd._openjd_rs")
)]
#[pyclass(
    module = "openjd.model._v1.job",
    name = "EnvironmentStatus",
    eq,
    eq_int,
    frozen,
    hash,
    from_py_object
)]
#[derive(Clone, Copy, PartialEq, Eq, Hash)]
#[allow(non_camel_case_types, clippy::upper_case_acronyms)]
pub(crate) enum PyEnvironmentStatus {
    /// The Step's Sessions enter it. For a status whose ``scope`` is not
    /// ``STEP``, the only one whose Environment is entered.
    ENTERED = 0,
    /// A ``BY_DEFAULT`` Environment that a disabled ``environment:`` entry
    /// of the Step declines (§3.2 item 3.2). Its ``enableIf`` is not
    /// evaluated for the Step.
    DECLINED = 1,
    /// Its own ``enableIf`` (§4 item 6) is false for the Step.
    DISABLED = 2,
    /// An earlier Environment of its ``exclusiveGroup`` remains in the
    /// Step's set (§4 item 7); ``superseded_by`` names it.
    SUPERSEDED = 3,
    /// Only from ``known_environment_statuses``, before the Job is
    /// created: which status it has, or for an ``ON_REQUEST`` one whether
    /// the Step considers it at all, depends on an ``enableIf`` that is not
    /// known before then, or the Step has an error in its ``let`` bindings
    /// or its ``environment:`` entries (for example one over the caller
    /// limits), so it has no fixed set.
    NOT_KNOWN = 4,
    /// A status this version does not know, read from JSON a later version
    /// wrote. The Environment is not entered.
    UNRECOGNIZED = 5,
}

impl From<openjd_model::job::EnvironmentStatus> for PyEnvironmentStatus {
    fn from(v: openjd_model::job::EnvironmentStatus) -> Self {
        match v {
            openjd_model::job::EnvironmentStatus::Entered => Self::ENTERED,
            openjd_model::job::EnvironmentStatus::Declined => Self::DECLINED,
            openjd_model::job::EnvironmentStatus::Disabled => Self::DISABLED,
            openjd_model::job::EnvironmentStatus::Superseded => Self::SUPERSEDED,
            openjd_model::job::EnvironmentStatus::NotKnown => Self::NOT_KNOWN,
            // `EnvironmentStatus` is `#[non_exhaustive]`. Upstream reads a
            // status it does not know as `Unrecognized`, which means the
            // Environment is not entered, and so does this arm for a
            // variant added after these bindings were written.
            _ => Self::UNRECOGNIZED,
        }
    }
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PyEnvironmentStatus {
    /// Variant name as a string (``"ENTERED"``, ``"DECLINED"``,
    /// ``"DISABLED"``, ``"SUPERSEDED"``, ``"NOT_KNOWN"`` or
    /// ``"UNRECOGNIZED"``).
    #[getter]
    fn name(&self) -> &'static str {
        match self {
            Self::ENTERED => "ENTERED",
            Self::DECLINED => "DECLINED",
            Self::DISABLED => "DISABLED",
            Self::SUPERSEDED => "SUPERSEDED",
            Self::NOT_KNOWN => "NOT_KNOWN",
            Self::UNRECOGNIZED => "UNRECOGNIZED",
        }
    }

    fn __repr__(&self) -> String {
        format!("EnvironmentStatus.{}", self.name())
    }

    /// Pickle support — round-trips through the variant name.
    #[allow(clippy::type_complexity)] // pickle reducer tuple shape is by design
    fn __reduce__<'py>(
        &self,
        py: Python<'py>,
    ) -> PyResult<(
        Bound<'py, PyAny>,
        (Bound<'py, pyo3::types::PyType>, &'static str),
    )> {
        let helper = py
            .import("openjd._openjd_rs")?
            .getattr("_reconstruct_enum")?;
        Ok((helper, (py.get_type::<Self>(), self.name())))
    }
}

/// Where an Environment of a Job comes from: the three parts of the Job's
/// Environment order (Template Schemas §1.1 item 7).
#[cfg_attr(
    feature = "stub-gen",
    gen_stub_pyclass_enum(module = "openjd._openjd_rs")
)]
#[pyclass(
    module = "openjd.model._v1.job",
    name = "EnvironmentScope",
    eq,
    eq_int,
    frozen,
    hash,
    from_py_object
)]
#[derive(Clone, Copy, PartialEq, Eq, Hash)]
#[allow(non_camel_case_types, clippy::upper_case_acronyms)]
pub(crate) enum PyEnvironmentScope {
    /// An attached Environment Template's ``environment``.
    ATTACHED = 0,
    /// A ``jobEnvironments`` entry of the Job Template.
    JOB = 1,
    /// A ``stepEnvironments`` entry of the Step.
    STEP = 2,
}

impl TryFrom<openjd_model::job::EnvironmentScope> for PyEnvironmentScope {
    type Error = PyErr;

    fn try_from(v: openjd_model::job::EnvironmentScope) -> PyResult<Self> {
        match v {
            openjd_model::job::EnvironmentScope::Attached => Ok(Self::ATTACHED),
            openjd_model::job::EnvironmentScope::Job => Ok(Self::JOB),
            openjd_model::job::EnvironmentScope::Step => Ok(Self::STEP),
            // `EnvironmentScope` is `#[non_exhaustive]`, and no scope can
            // stand in for one these bindings do not know.
            _ => Err(pyo3::exceptions::PyNotImplementedError::new_err(
                "internal error: unknown EnvironmentScope variant",
            )),
        }
    }
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PyEnvironmentScope {
    /// Variant name as a string (``"ATTACHED"``, ``"JOB"`` or ``"STEP"``).
    #[getter]
    fn name(&self) -> &'static str {
        match self {
            Self::ATTACHED => "ATTACHED",
            Self::JOB => "JOB",
            Self::STEP => "STEP",
        }
    }

    fn __repr__(&self) -> String {
        format!("EnvironmentScope.{}", self.name())
    }

    /// Pickle support — round-trips through the variant name.
    #[allow(clippy::type_complexity)] // pickle reducer tuple shape is by design
    fn __reduce__<'py>(
        &self,
        py: Python<'py>,
    ) -> PyResult<(
        Bound<'py, PyAny>,
        (Bound<'py, pyo3::types::PyType>, &'static str),
    )> {
        let helper = py
            .import("openjd._openjd_rs")?
            .getattr("_reconstruct_enum")?;
        Ok((helper, (py.get_type::<Self>(), self.name())))
    }
}

/// One Environment a Step's Sessions considered, and whether they enter it.
#[cfg_attr(feature = "stub-gen", gen_stub_pyclass(module = "openjd._openjd_rs"))]
#[pyclass(
    module = "openjd.model._v1.job",
    name = "StepEnvironmentStatus",
    frozen,
    eq,
    hash,
    from_py_object
)]
#[derive(Clone, PartialEq, Eq, Hash)]
pub(crate) struct PyStepEnvironmentStatus {
    pub(crate) inner: openjd_model::job::StepEnvironmentStatus,
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PyStepEnvironmentStatus {
    /// The document that declares it: an Environment Template for an
    /// attached one, else the Job Template.
    #[getter]
    fn document(&self) -> PyDocument {
        PyDocument {
            inner: self.inner.document.clone(),
        }
    }

    /// The Environment's ``name``.
    #[getter]
    fn environment(&self) -> &str {
        &self.inner.environment
    }

    /// Its part of the Job's Environment order. ``ATTACHED`` exactly when
    /// ``document`` is an Environment Template.
    #[getter]
    fn scope(&self) -> PyResult<PyEnvironmentScope> {
        self.inner.scope.try_into()
    }

    /// Whether the Step's Sessions enter it, or why not.
    #[getter]
    fn status(&self) -> PyEnvironmentStatus {
        self.inner.status.into()
    }

    /// The Environment's ``exclusiveGroup``, whatever its ``status``;
    /// ``None`` for one without, which includes every Step Environment.
    #[getter]
    fn exclusive_group(&self) -> Option<&str> {
        self.inner.exclusive_group.as_deref()
    }

    /// For a ``SUPERSEDED`` one, the member of its ``exclusiveGroup`` the
    /// Step's Sessions enter: the earliest in the Job's Environment order
    /// that remains in the Step's set. ``None`` for every other ``status``.
    #[getter]
    fn superseded_by(&self) -> Option<PySupersedingEnvironment> {
        self.inner
            .superseded_by
            .as_ref()
            .map(|w| PySupersedingEnvironment { inner: w.clone() })
    }

    fn __repr__(&self) -> PyResult<String> {
        Ok(format!(
            "StepEnvironmentStatus(document={}, environment={:?}, scope={}, status={}, \
             exclusive_group={}, superseded_by={})",
            PyDocument {
                inner: self.inner.document.clone()
            }
            .__repr__(),
            self.inner.environment,
            self.scope()?.__repr__(),
            self.status().__repr__(),
            self.inner
                .exclusive_group
                .as_ref()
                .map_or_else(|| "None".to_string(), |g| format!("{g:?}")),
            match &self.inner.superseded_by {
                Some(w) => PySupersedingEnvironment { inner: w.clone() }.__repr__()?,
                None => "None".to_string(),
            },
        ))
    }
}

/// The Environment that superseded another for a Step
/// (``StepEnvironmentStatus.superseded_by``): an attached Environment or a
/// ``jobEnvironments`` entry, since a Step Environment has no
/// ``exclusiveGroup``. ``document``, ``environment`` and ``scope`` are those
/// of the winner's own status, so it can be matched on the same three
/// fields, also when an attached Environment and a ``jobEnvironments`` entry
/// share a name.
#[cfg_attr(feature = "stub-gen", gen_stub_pyclass(module = "openjd._openjd_rs"))]
#[pyclass(
    module = "openjd.model._v1.job",
    name = "SupersedingEnvironment",
    frozen,
    eq,
    hash,
    from_py_object
)]
#[derive(Clone, PartialEq, Eq, Hash)]
pub(crate) struct PySupersedingEnvironment {
    pub(crate) inner: openjd_model::job::SupersedingEnvironment,
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PySupersedingEnvironment {
    /// The document that declares it, as in
    /// ``StepEnvironmentStatus.document``.
    #[getter]
    fn document(&self) -> PyDocument {
        PyDocument {
            inner: self.inner.document.clone(),
        }
    }

    /// The Environment's ``name``.
    #[getter]
    fn environment(&self) -> &str {
        &self.inner.environment
    }

    /// Its part of the Job's Environment order: ``ATTACHED`` or ``JOB``.
    #[getter]
    fn scope(&self) -> PyResult<PyEnvironmentScope> {
        self.inner.scope.try_into()
    }

    fn __repr__(&self) -> PyResult<String> {
        Ok(format!(
            "SupersedingEnvironment(document={}, environment={:?}, scope={})",
            PyDocument {
                inner: self.inner.document.clone()
            }
            .__repr__(),
            self.inner.environment,
            self.scope()?.__repr__(),
        ))
    }
}

/// An enabled ``environment:`` entry with ``required: false`` that resolved
/// to no Environment (Template Schemas §3.2.1 item 2), so it has no effect.
#[cfg_attr(feature = "stub-gen", gen_stub_pyclass(module = "openjd._openjd_rs"))]
#[pyclass(
    module = "openjd.model._v1.job",
    name = "OptionalEntryNotFound",
    frozen,
    eq,
    hash,
    from_py_object
)]
#[derive(Clone, PartialEq, Eq, Hash)]
pub(crate) struct PyOptionalEntryNotFound {
    pub(crate) inner: openjd_model::job::OptionalEntryNotFound,
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PyOptionalEntryNotFound {
    /// The entry's 0-based index in the Step template's ``dependencies``
    /// (the Job Template path ``steps[i] -> dependencies[j]``).
    /// ``Step.dependencies`` keeps only the Step's ``step:`` entries, so this
    /// is not an index into that list.
    #[getter]
    fn step_template_dependency_index(&self) -> usize {
        self.inner.step_template_dependency_index
    }

    /// The Environment name the entry gives.
    #[getter]
    fn environment(&self) -> &str {
        &self.inner.environment
    }

    fn __repr__(&self) -> String {
        format!(
            "OptionalEntryNotFound(step_template_dependency_index={}, environment={:?})",
            self.inner.step_template_dependency_index, self.inner.environment
        )
    }
}

/// Every Environment one Step considered, with whether its Sessions enter
/// it, and its optional entries that named nothing.
///
/// A Step considers every ``ALWAYS`` and ``BY_DEFAULT`` Environment, every
/// ``ON_REQUEST`` one an enabled ``environment:`` entry of the Step
/// requests, and each of its Step Environments. An ``ON_REQUEST``
/// Environment the Step does not request is not listed.
#[cfg_attr(feature = "stub-gen", gen_stub_pyclass(module = "openjd._openjd_rs"))]
#[pyclass(
    module = "openjd.model._v1.job",
    name = "StepEnvironmentStatuses",
    frozen,
    eq,
    hash,
    from_py_object
)]
#[derive(Clone, PartialEq, Eq, Hash)]
pub(crate) struct PyStepEnvironmentStatuses {
    pub(crate) inner: openjd_model::job::StepEnvironmentStatuses,
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PyStepEnvironmentStatuses {
    /// The considered Environments in the Job's Environment order: attached
    /// ones in attachment order, then the Job Template's
    /// ``jobEnvironments``, then the Step's ``stepEnvironments``. The
    /// ``ENTERED`` ones whose ``scope`` is not ``STEP``, in this order, are
    /// the Environments of the Job the Step's Sessions enter.
    #[getter]
    fn environments(&self) -> Vec<PyStepEnvironmentStatus> {
        self.inner
            .environments
            .iter()
            .map(|e| PyStepEnvironmentStatus { inner: e.clone() })
            .collect()
    }

    /// The Step's enabled ``required: false`` entries that named no
    /// Environment, in the Step template's ``dependencies`` order.
    #[getter]
    fn optional_entries_not_found(&self) -> Vec<PyOptionalEntryNotFound> {
        self.inner
            .optional_entries_not_found
            .iter()
            .map(|n| PyOptionalEntryNotFound { inner: n.clone() })
            .collect()
    }

    fn __repr__(&self) -> String {
        format!(
            "StepEnvironmentStatuses(environments={}, optional_entries_not_found={})",
            self.inner.environments.len(),
            self.inner.optional_entries_not_found.len()
        )
    }
}

// ── Attachments ──

/// One Environment Template attached to a submission, with an optional
/// ``label`` naming the document in messages in place of
/// ``EnvironmentTemplate[i]`` (typically the file the template was read
/// from). Mirrors ``openjd_model::AttachedEnvironmentTemplate``. Wherever an
/// attachment is taken, a bare ``EnvironmentTemplate`` is the same as
/// ``AttachedEnvironmentTemplate(template=template)``.
#[cfg_attr(feature = "stub-gen", gen_stub_pyclass(module = "openjd._openjd_rs"))]
#[pyclass(
    module = "openjd.model._v1.template",
    name = "AttachedEnvironmentTemplate",
    frozen,
    from_py_object
)]
#[derive(Clone)]
pub(crate) struct PyAttachedEnvironmentTemplate {
    template: EnvironmentTemplate,
    label: Option<String>,
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PyAttachedEnvironmentTemplate {
    #[new]
    #[pyo3(signature = (*, template, label=None))]
    fn new(template: &PyEnvironmentTemplate, label: Option<String>) -> Self {
        Self {
            template: template.inner.clone(),
            label,
        }
    }

    /// The longest label, in bytes, that job creation accepts.
    #[classattr]
    const MAX_LABEL_LEN: usize = AttachedEnvironmentTemplate::MAX_LABEL_LEN;

    /// Whether job creation accepts ``label`` on its own: every label rule
    /// except the two that compare it with the other attachments.
    #[staticmethod]
    fn is_valid_label(label: &str) -> bool {
        AttachedEnvironmentTemplate::is_valid_label(label)
    }

    /// The attached Environment Template.
    #[getter]
    fn template(&self) -> PyEnvironmentTemplate {
        PyEnvironmentTemplate {
            inner: self.template.clone(),
        }
    }

    /// The attachment's label, which names it in error paths and in its
    /// ``Document``, or ``None`` for an attachment named by its position
    /// (``EnvironmentTemplate[i]``).
    #[getter]
    fn label(&self) -> Option<&str> {
        self.label.as_deref()
    }

    fn __repr__(&self) -> String {
        match &self.label {
            Some(l) => format!("AttachedEnvironmentTemplate(label={l:?})"),
            None => "AttachedEnvironmentTemplate(label=None)".to_string(),
        }
    }
}

/// One item of an ``environment_templates`` argument: an
/// ``AttachedEnvironmentTemplate``, or an ``EnvironmentTemplate`` attached
/// without a label.
pub(crate) struct PyAttachedEnvironmentTemplateArg(PyAttachedEnvironmentTemplate);

impl<'a, 'py> FromPyObject<'a, 'py> for PyAttachedEnvironmentTemplateArg {
    type Error = PyErr;

    fn extract(obj: Borrowed<'a, 'py, PyAny>) -> PyResult<Self> {
        if let Ok(a) = obj.extract::<PyAttachedEnvironmentTemplate>() {
            return Ok(Self(a));
        }
        if let Ok(t) = obj.extract::<PyEnvironmentTemplate>() {
            return Ok(Self(PyAttachedEnvironmentTemplate {
                template: t.inner,
                label: None,
            }));
        }
        Err(pyo3::exceptions::PyTypeError::new_err(format!(
            "each environment_templates item must be an EnvironmentTemplate or an \
             AttachedEnvironmentTemplate, got {}",
            // The item's type by `__qualname__`, as PyO3's own messages name
            // it. Under abi3-py310 that is a getattr on the type, so a
            // metaclass `__getattribute__` runs here; an error it raises
            // propagates in place of this TypeError. (PyO3's own messages,
            // for the `environment_templates` argument as a whole, discard
            // such an error instead.)
            obj.get_type().qualname()?
        )))
    }
}

#[cfg(feature = "stub-gen")]
impl pyo3_stub_gen::PyStubType for PyAttachedEnvironmentTemplateArg {
    fn type_output() -> pyo3_stub_gen::TypeInfo {
        PyEnvironmentTemplate::type_output() | PyAttachedEnvironmentTemplate::type_output()
    }
}

/// The owned attachments of an ``environment_templates`` argument, in
/// order. ``None`` is no attachment.
pub(crate) fn extract_attachments(
    environment_templates: Option<Vec<PyAttachedEnvironmentTemplateArg>>,
) -> Vec<PyAttachedEnvironmentTemplateArg> {
    environment_templates.unwrap_or_default()
}

/// The borrowed `AttachedEnvironmentTemplate`s openjd-model takes.
pub(crate) fn attached_refs(
    owned: &[PyAttachedEnvironmentTemplateArg],
) -> Vec<AttachedEnvironmentTemplate<'_>> {
    owned
        .iter()
        .map(|PyAttachedEnvironmentTemplateArg(a)| {
            let attached = AttachedEnvironmentTemplate::new(&a.template);
            match &a.label {
                Some(label) => attached.with_label(label),
                None => attached,
            }
        })
        .collect()
}

// ── SubmissionWarning ──

/// A condition of a submission that does not reject it but that its author
/// should hear about, which ``check_environment_templates`` reports.
/// Mirrors ``openjd_model::SubmissionWarning``; ``str()`` is
/// ``"<path>: <message>"``, as an error is written.
#[cfg_attr(feature = "stub-gen", gen_stub_pyclass(module = "openjd._openjd_rs"))]
#[pyclass(
    module = "openjd.model._v1.job",
    name = "SubmissionWarning",
    frozen,
    eq,
    from_py_object
)]
#[derive(Clone, PartialEq)]
pub(crate) struct PySubmissionWarning {
    inner: openjd_model::SubmissionWarning,
}

#[cfg_attr(feature = "stub-gen", gen_stub_pymethods)]
#[pymethods]
impl PySubmissionWarning {
    /// Where the condition is, written as an error path is
    /// (``steps[1] -> dependencies[0] -> environment``). When an Environment
    /// Template is attached, the path names its document first
    /// (``JobTemplate -> steps[1] -> ...``, or an attachment's label or
    /// ``EnvironmentTemplate[i]``), as job creation's error paths do.
    #[getter]
    fn path(&self) -> String {
        // openjd-model writes a SubmissionWarning as `"{path}: {message}"`
        // (`impl Display for SubmissionWarning` in
        // `job/create_job/environment_templates.rs`) and keeps its path
        // joiner `pub(crate)`, so the path is the text before that suffix.
        // `test_an_optional_entry_that_names_nothing_is_a_warning` pins
        // `path` and `str()` together.
        let text = self.inner.to_string();
        let suffix = format!(": {}", self.inner.message);
        text.strip_suffix(&suffix).unwrap_or(&text).to_string()
    }

    /// What the condition is.
    #[getter]
    fn message(&self) -> &str {
        &self.inner.message
    }

    fn __str__(&self) -> String {
        self.inner.to_string()
    }

    fn __repr__(&self) -> String {
        format!(
            "SubmissionWarning(path={:?}, message={:?})",
            self.path(),
            self.inner.message
        )
    }
}

/// The caller's ``validation_context``, or the Job Template's own when it
/// gives none: the one default every function that takes a
/// ``validation_context`` applies. ``create_job`` checks the Job Template
/// under all of it and each attachment under the attachment's own profile
/// with its caller limits; ``check_environment_templates`` and
/// ``known_environment_statuses`` read only its caller limits.
pub(crate) fn context_or_default(
    job_template: &PyJobTemplate,
    validation_context: Option<&PyValidationContext>,
) -> openjd_model::types::ValidationContext {
    match validation_context {
        Some(vc) => vc.inner.clone(),
        None => job_template.inner.default_validation_context(),
    }
}

/// Check a Job Template against the Environment Templates a scheduler
/// would attach to its submission, in attachment order, before any Job
/// Parameter value is known (Template Schemas §3.2, last paragraph).
///
/// Items of ``environment_templates`` are an ``EnvironmentTemplate`` or an
/// ``AttachedEnvironmentTemplate``. Of ``validation_context`` (it defaults
/// to the Job Template's own), only the caller limits are read: the Job
/// Template is checked under its own profile and each attachment under its
/// own, as in openjd-model. So a context ``create_job`` refuses, for
/// example one without an extension the Job Template declares, is not an
/// error here.
///
/// The check is best effort, as openjd-model's is. It makes
/// ``create_job``'s checks that need no Job Parameter value, with
/// ``create_job``'s messages and paths, and may make fewer: it may report
/// fewer errors or miss a check ``create_job`` makes, among them caller
/// limits that ``create_job`` applies to the whole Job, such as the task
/// count and the script, Environment and resolved data sizes.
///
/// Returns the ``SubmissionWarning``s: an attached
/// Environment that no ``environment:`` entry can reach because a
/// ``jobEnvironments`` or ``stepEnvironments`` entry has its name, and an
/// enabled ``required: false`` entry that names no Environment. Raises
/// ``ModelValidationError`` only for a submission ``create_job`` rejects
/// for every Job Parameter value (given the Job Template's own context),
/// and ``DecodeValidationError`` for a label that cannot name its
/// document. A submission that passes can still be rejected by
/// ``create_job``.
#[cfg_attr(
    feature = "stub-gen",
    gen_stub_pyfunction(module = "openjd._openjd_rs")
)]
#[pyfunction(name = "check_environment_templates")]
#[pyo3(signature = (*, job_template, environment_templates=None, validation_context=None))]
pub(crate) fn py_check_environment_templates(
    job_template: &PyJobTemplate,
    environment_templates: Option<Vec<PyAttachedEnvironmentTemplateArg>>,
    validation_context: Option<&PyValidationContext>,
) -> PyResult<Vec<PySubmissionWarning>> {
    let owned = extract_attachments(environment_templates);
    let attached = attached_refs(&owned);
    let ctx = context_or_default(job_template, validation_context);
    let warnings = openjd_model::check_environment_templates(&job_template.inner, &attached, &ctx)
        .map_err(model_err_to_py)?;
    Ok(warnings
        .into_iter()
        .map(|inner| PySubmissionWarning { inner })
        .collect())
}

/// What ``check_environment_templates`` knows of each Step's Environments
/// before any Job Parameter value is: for each Step of the Job Template,
/// index for index, every Environment it may consider, with its status
/// where that is certain and ``EnvironmentStatus.NOT_KNOWN`` where it is
/// decided only when the Job is created, or where the Step has an error
/// that leaves it no fixed set: a Step ``let`` binding, or an
/// ``environment:`` entry's ``enableIf``, over the caller limits. An
/// Environment's own ``enableIf`` over the caller limits is not one of
/// these: its row reads ``ENTERED``, as openjd-model 0.20.0 gives it, and
/// ``check_environment_templates`` raises for it. It takes the same arguments,
/// ``validation_context`` read as there (its caller limits only). It raises
/// nothing for the submission's content, not even for a label (an item of
/// the wrong type still raises ``TypeError``): call
/// ``check_environment_templates`` for the errors.
#[cfg_attr(
    feature = "stub-gen",
    gen_stub_pyfunction(module = "openjd._openjd_rs")
)]
#[pyfunction(name = "known_environment_statuses")]
#[pyo3(signature = (*, job_template, environment_templates=None, validation_context=None))]
pub(crate) fn py_known_environment_statuses(
    job_template: &PyJobTemplate,
    environment_templates: Option<Vec<PyAttachedEnvironmentTemplateArg>>,
    validation_context: Option<&PyValidationContext>,
) -> Vec<PyStepEnvironmentStatuses> {
    let owned = extract_attachments(environment_templates);
    let attached = attached_refs(&owned);
    let ctx = context_or_default(job_template, validation_context);
    openjd_model::known_environment_statuses(&job_template.inner, &attached, &ctx)
        .into_iter()
        .map(|inner| PyStepEnvironmentStatuses { inner })
        .collect()
}
