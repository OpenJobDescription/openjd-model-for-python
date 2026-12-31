# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Verify every Rust-backed PyO3 class advertises the module where it is
conceptually exposed (e.g. `openjd.expr.FormatString`,
`openjd.model._v1.job.Job`, `openjd.sessions._v1.Session`) rather than
the default `builtins`.

The module string is compiled into the class by the `#[pyclass(module = ...)]`
attribute on the Rust side, and surfaces via:

* ``cls.__module__``
* ``repr(cls)``            (`<class 'openjd.model._v1.job.Job'>`)
* ``pickle`` / error messages (`TypeError: cannot create 'openjd.model._v1.job.X'`)

A class reporting `builtins` is a bug — it breaks pickling, makes error
messages unhelpful, and fools tools (Sphinx, IDEs) into looking for the
type in the wrong place.
"""

from __future__ import annotations

import importlib

import pytest

from openjd import _openjd_rs

# Canonical module for each Rust-backed class. The left-hand column is the
# class name as exported from `openjd._openjd_rs`; the right-hand column is
# the module that class's `__module__` should report.
#
# Most classes report their public-facing module (e.g. ``openjd.model._v1``)
# so that ``repr`` and pickle produce friendly names. ``SpecificationRevision``
# and ``TemplateSpecificationVersion`` are exceptions: the ``_v1`` wrapper
# module shadows them with Python ``Enum`` shims of the same name (for
# backwards-compat with consumers that rely on ``str``-Enum semantics),
# so the Rust pyclasses report ``openjd._openjd_rs`` to keep pickle
# resolution unambiguous. The Python Enum shims pickle independently
# under ``openjd.model._v1`` via Python's standard Enum support.
EXPECTED_MODULES: dict[str, str] = {
    # openjd.expr
    "EvalResult": "openjd.expr",
    "ExprExtension": "openjd.expr",
    "ExprProfile": "openjd.expr",
    "ExprRevision": "openjd.expr",
    "ExprType": "openjd.expr",
    "ExprValue": "openjd.expr",
    "FormatString": "openjd.expr",
    "HostContext": "openjd.expr",
    "ParsedExpression": "openjd.expr",
    "PathFormat": "openjd.expr",
    "PathMappingRule": "openjd.expr",
    "RangeExpr": "openjd.expr",
    "IntRange": "openjd.expr",
    "SerializedSymbolTable": "openjd.expr",
    "SymbolTable": "openjd.expr",
    "TypeCode": "openjd.expr",
    # openjd.model._v1.template
    "EnvironmentTemplate": "openjd.model._v1.template",
    "JobBoolParameterDefinition": "openjd.model._v1.template",
    "JobFloatParameterDefinition": "openjd.model._v1.template",
    "JobIntParameterDefinition": "openjd.model._v1.template",
    "JobListBoolParameterDefinition": "openjd.model._v1.template",
    "JobListFloatParameterDefinition": "openjd.model._v1.template",
    "JobListIntParameterDefinition": "openjd.model._v1.template",
    "JobListListIntParameterDefinition": "openjd.model._v1.template",
    "JobListPathParameterDefinition": "openjd.model._v1.template",
    "JobListStringParameterDefinition": "openjd.model._v1.template",
    "JobPathParameterDefinition": "openjd.model._v1.template",
    "JobRangeExprParameterDefinition": "openjd.model._v1.template",
    "JobStringParameterDefinition": "openjd.model._v1.template",
    "JobTemplate": "openjd.model._v1.template",
    "SimpleAction": "openjd.model._v1.template",
    "StepTemplate": "openjd.model._v1.template",
    # StepParameterSpaceDefinition + 5 typed task-parameter
    # definitions (mirror `template::TaskParameterDefinition` enum)
    # and the chunks payload `ChunksDefinition`.
    "StepParameterSpaceDefinition": "openjd.model._v1.template",
    "ChunksDefinition": "openjd.model._v1.template",
    "IntTaskParameterDefinition": "openjd.model._v1.template",
    "FloatTaskParameterDefinition": "openjd.model._v1.template",
    "StringTaskParameterDefinition": "openjd.model._v1.template",
    "PathTaskParameterDefinition": "openjd.model._v1.template",
    "ChunkIntTaskParameterDefinition": "openjd.model._v1.template",
    # userInterface pyclasses (mirror `template::*UserInterface` Rust
    # struct types) and FileFilter.
    "FileFilter": "openjd.model._v1.template",
    "StringUserInterface": "openjd.model._v1.template",
    "IntUserInterface": "openjd.model._v1.template",
    "FloatUserInterface": "openjd.model._v1.template",
    "PathUserInterface": "openjd.model._v1.template",
    "BoolUserInterface": "openjd.model._v1.template",
    "RangeExprUserInterface": "openjd.model._v1.template",
    "ListSimpleUserInterface": "openjd.model._v1.template",
    "ListPathUserInterface": "openjd.model._v1.template",
    "ListIntUserInterface": "openjd.model._v1.template",
    "ListFloatUserInterface": "openjd.model._v1.template",
    "HiddenOnlyUserInterface": "openjd.model._v1.template",
    "TemplateAction": "openjd.model._v1.template",
    "TemplateAmountRequirement": "openjd.model._v1.template",
    "TemplateAttributeRequirement": "openjd.model._v1.template",
    "TemplateCancelationMode": "openjd.model._v1.template",
    "TemplateEmbeddedFile": "openjd.model._v1.template",
    "TemplateEnvironment": "openjd.model._v1.template",
    "TemplateEnvironmentActions": "openjd.model._v1.template",
    "TemplateEnvironmentScript": "openjd.model._v1.template",
    "TemplateHostRequirements": "openjd.model._v1.template",
    "TemplateStepActions": "openjd.model._v1.template",
    "TemplateStepDependency": "openjd.model._v1.template",
    "TemplateStepScript": "openjd.model._v1.template",
    # ENV_PARAMS extension types (openjd-rs#641)
    "EnvironmentActivation": "openjd.model._v1.template",
    "EnvironmentParameterDefinition": "openjd.model._v1.template",
    "ExprField": "openjd.model._v1.template",
    # openjd.model._v1.job
    "Action": "openjd.model._v1.job",
    "AmountRequirement": "openjd.model._v1.job",
    "AttributeRequirement": "openjd.model._v1.job",
    "CancelationMode": "openjd.model._v1.job",
    "ChunkIntTaskParameter": "openjd.model._v1.job",
    "EmbeddedFile": "openjd.model._v1.job",
    "Environment": "openjd.model._v1.job",
    "EnvironmentActions": "openjd.model._v1.job",
    "EnvironmentScript": "openjd.model._v1.job",
    "FloatTaskParameter": "openjd.model._v1.job",
    "HostRequirements": "openjd.model._v1.job",
    "IntTaskParameter": "openjd.model._v1.job",
    "Job": "openjd.model._v1.job",
    # ENV_PARAMS job-side types
    "SubmissionWarning": "openjd.model._v1.job",
    "AttachedEnvironmentTemplate": "openjd.model._v1.template",
    "DiscardedHostRequirement": "openjd.model._v1.job",
    "Document": "openjd.model._v1.job",
    "EnvironmentParameterValues": "openjd.model._v1.job",
    "EnvironmentRef": "openjd.model._v1.job",
    "EnvironmentScope": "openjd.model._v1.job",
    "EnvironmentStatus": "openjd.model._v1.job",
    "HostRequirementKind": "openjd.model._v1.job",
    "OptionalEntryNotFound": "openjd.model._v1.job",
    "StepEnvironmentStatus": "openjd.model._v1.job",
    "StepEnvironmentStatuses": "openjd.model._v1.job",
    "SupersedingEnvironment": "openjd.model._v1.job",
    "JobParameter": "openjd.model._v1.job",
    "PathTaskParameter": "openjd.model._v1.job",
    "Step": "openjd.model._v1.job",
    "StepActions": "openjd.model._v1.job",
    "StepDependency": "openjd.model._v1.job",
    "StepDependencyEdge": "openjd.model._v1.job",
    "StepDependencyGraph": "openjd.model._v1.job",
    "StepDependencyNode": "openjd.model._v1.job",
    "StepParameterSpace": "openjd.model._v1.job",
    "StepParameterSpaceIterator": "openjd.model._v1.job",
    "StepScript": "openjd.model._v1.job",
    "StringTaskParameter": "openjd.model._v1.job",
    "TaskChunksDefinition": "openjd.model._v1.job",
    # openjd.model._v1.types
    "CallerLimits": "openjd.model._v1.types",
    "DocumentType": "openjd.model._v1.types",
    "JobParameterType": "openjd.model._v1.types",
    "JobParameterValue": "openjd.model._v1.types",
    "ModelExtension": "openjd.model._v1.types",
    "ModelProfile": "openjd.model._v1.types",
    "TaskParameterType": "openjd.model._v1.types",
    "TaskParameterValue": "openjd.model._v1.types",
    "ValidationContext": "openjd.model._v1.types",
    # Cross-component (low-level pyclasses; the v1 wrapper module shadows
    # them with Python str-Enum shims of the same name).
    "SpecificationRevision": "openjd._openjd_rs",
    "TemplateSpecificationVersion": "openjd._openjd_rs",
    # openjd.sessions._v1
    "ActionResult": "openjd.sessions._v1",
    "ActionState": "openjd.sessions._v1",
    "ActionStatus": "openjd.sessions._v1",
    "PosixSessionUser": "openjd.sessions._v1",
    "ScriptRunnerState": "openjd.sessions._v1",
    "Session": "openjd.sessions._v1",
    "SessionState": "openjd.sessions._v1",
    "WindowsSessionUser": "openjd.sessions._v1",
}


# Exception classes created via PyO3's create_exception! macro. That macro
# cannot accept a dotted Python module path (it uses stringify! on the
# identifier), so the user-facing module and name are fixed up from the Rust
# `_openjd_rs` module init via `setattr` on the type. These tests verify the
# fixup ran successfully, and that every consumer-facing exception has its
# module / name set correctly.
EXPECTED_EXCEPTION_MODULES: dict[str, str] = {
    # openjd.expr
    "ExpressionError": "openjd.expr",
    "ExpressionTypeError": "openjd.expr",
    "FormatStringValidationError": "openjd.expr",
    "RangeExprError": "openjd.expr",
    # openjd.model._v1.errors
    "DecodeValidationError": "openjd.model._v1.errors",
    "ModelValidationError": "openjd.model._v1.errors",
    "UnsupportedSchema": "openjd.model._v1.errors",
    # openjd.sessions._v1
    "SessionError": "openjd.sessions._v1",
    "BadCredentialsException": "openjd.sessions._v1",
}


class TestPyClassModules:
    """Every Rust-backed class reports the correct __module__."""

    # ── pyclass (struct/enum) tests ──

    @pytest.mark.parametrize(
        ("class_name", "expected_module"),
        sorted(EXPECTED_MODULES.items()),
        ids=lambda v: v,
    )
    def test_class_module_attribute(self, class_name: str, expected_module: str) -> None:
        # GIVEN a pyclass exported from the openjd._openjd_rs native module
        cls = getattr(_openjd_rs, class_name)
        # THEN it should report the user-facing module where it is conceptually
        # exposed, NOT the PyO3 default of 'builtins'.
        assert cls.__module__ == expected_module, (
            f"{class_name}.__module__ = {cls.__module__!r}, expected {expected_module!r}. "
            f"Add `module = {expected_module!r}` to the `#[pyclass(...)]` attribute in Rust."
        )

    @pytest.mark.parametrize(
        ("class_name", "expected_module"),
        sorted(EXPECTED_MODULES.items()),
        ids=lambda v: v,
    )
    def test_class_repr_contains_module(self, class_name: str, expected_module: str) -> None:
        # GIVEN a pyclass exported from the openjd._openjd_rs native module
        cls = getattr(_openjd_rs, class_name)
        # THEN its type repr should embed the user-facing module path, so that
        # Python error messages and `repr(cls)` show the class by its
        # conceptually-correct dotted name.
        expected_fqn = f"{expected_module}.{class_name}"
        assert expected_fqn in repr(
            cls
        ), f"repr({class_name}) = {repr(cls)!r}, expected to contain {expected_fqn!r}"

    # ── exception class tests ──
    #
    # Exception classes are created by PyO3's `create_exception!` macro, which
    # cannot accept a dotted module path (it stringifies an identifier). The
    # fix is applied in the `_openjd_rs` Rust module init, which sets
    # `__module__`, `__name__`, and `__qualname__` on each exception type
    # immediately after creating it. The tests below verify that fix-up runs
    # at extension-module load time (no Python package import is required).

    @pytest.mark.parametrize(
        ("class_name", "expected_module"),
        sorted(EXPECTED_EXCEPTION_MODULES.items()),
        ids=lambda v: v,
    )
    def test_exception_module_attribute(self, class_name: str, expected_module: str) -> None:
        # GIVEN an exception class created via PyO3's create_exception! macro
        cls = getattr(_openjd_rs, class_name)
        # THEN the `_openjd_rs` Rust module init should have fixed its
        # __module__ to the canonical user-facing module.
        assert cls.__module__ == expected_module, (
            f"{class_name}.__module__ = {cls.__module__!r}, expected {expected_module!r}. "
            f"The Rust `_openjd_rs` module init should call "
            f"`register_renamed_exception` with module={expected_module!r}."
        )

    @pytest.mark.parametrize(
        ("class_name", "expected_module"),
        sorted(EXPECTED_EXCEPTION_MODULES.items()),
        ids=lambda v: v,
    )
    def test_exception_name_attribute(self, class_name: str, expected_module: str) -> None:
        # GIVEN an exception class created via PyO3's create_exception! macro.
        # The macro bakes a `Py` prefix into the class's __name__, e.g.
        # `PyDecodeValidationError`. The Rust module init's
        # `register_renamed_exception` helper strips it so tracebacks show
        # `openjd.model._v1.errors.DecodeValidationError: ...` rather than
        # `_openjd_rs.PyDecodeValidationError: ...`.
        cls = getattr(_openjd_rs, class_name)
        # THEN __name__ should match the user-facing class name (no Py prefix)
        assert cls.__name__ == class_name, (
            f"{class_name}.__name__ = {cls.__name__!r}, expected {class_name!r}. "
            f"The Rust `register_renamed_exception` helper should set "
            f"__name__ to {class_name!r}."
        )
        # AND __qualname__ should agree with __name__.
        assert (
            cls.__qualname__ == class_name
        ), f"{class_name}.__qualname__ = {cls.__qualname__!r}, expected {class_name!r}"

    @pytest.mark.parametrize(
        ("class_name", "expected_module"),
        sorted(EXPECTED_EXCEPTION_MODULES.items()),
        ids=lambda v: v,
    )
    def test_exception_traceback_shows_module(self, class_name: str, expected_module: str) -> None:
        # GIVEN an exception class from the openjd._openjd_rs native module
        cls = getattr(_openjd_rs, class_name)
        # WHEN the exception is raised and formatted via repr(type(exc))
        try:
            raise cls("test message")
        except BaseException as e:
            rendered = repr(type(e))
        # THEN the rendered form includes the user-facing dotted name, so the
        # exception is identifiable in error logs and tracebacks.
        expected_fqn = f"{expected_module}.{class_name}"
        assert (
            expected_fqn in rendered
        ), f"repr(type({class_name}(...))) = {rendered!r}, expected to contain {expected_fqn!r}"

    # ── regression guards ──

    @pytest.mark.parametrize(
        ("class_name", "expected_module"),
        sorted(
            (name, module)
            for name, module in EXPECTED_MODULES.items()
            # openjd-sessions-for-python's `openjd.sessions._v1` wraps some of
            # these classes (`Session`) in its own; its tests check its exports.
            if not module.startswith("openjd.sessions.")
        ),
        ids=lambda v: v,
    )
    def test_class_is_importable_from_its_module(
        self, class_name: str, expected_module: str
    ) -> None:
        # GIVEN a pyclass of this repository's wrapper modules that reports
        # `expected_module`
        module = importlib.import_module(expected_module)
        # THEN that module exports it under its name, so the wrapper's
        # re-export and the module the class reports agree (the interface
        # spec names that module, and pickle looks the class up there).
        assert getattr(module, class_name, None) is getattr(_openjd_rs, class_name), (
            f"{expected_module} does not export {class_name}; add it to the wrapper's "
            "imports and __all__."
        )
        assert class_name in getattr(module, "__all__", (class_name,))

    def test_no_pyclass_reports_builtins(self) -> None:
        """Regression guard: catch any new pyclass added without `module = ...`.

        Any class reachable from `openjd._openjd_rs` whose `__module__` is
        'builtins' is almost certainly missing its `module = "..."` attribute
        on the Rust side. If a new pyclass legitimately belongs in `builtins`,
        add it to an allowlist here — but that's very unlikely.
        """
        # GIVEN every class-valued attribute exported from openjd._openjd_rs
        offenders: list[str] = []
        for name in dir(_openjd_rs):
            if name.startswith("_"):
                continue
            obj = getattr(_openjd_rs, name)
            if not isinstance(obj, type):
                continue
            if getattr(obj, "__module__", None) == "builtins":
                offenders.append(name)

        # THEN none of them should still report 'builtins'
        assert not offenders, (
            "The following Rust-backed classes still report __module__='builtins'. "
            'Add `module = "openjd.X"` to their `#[pyclass(...)]` attributes:\n  '
            + "\n  ".join(offenders)
        )

    def test_every_rust_class_is_covered(self) -> None:
        """Regression guard: every Rust-backed class is listed in one of the
        EXPECTED_* mappings.

        Without this check, someone could add a new pyclass (with module set
        to any value) and `test_no_pyclass_reports_builtins` would pass
        silently even if the module string were wrong.
        """
        # Load packages so the exception fixup has run — exception classes
        # otherwise still show `_openjd_rs` as their module and would be
        # misclassified by this scan.
        import openjd.expr  # noqa: F401
        import openjd.model._v1  # noqa: F401

        try:
            import openjd.sessions._v1  # noqa: F401
        except ImportError:
            pass

        # GIVEN every class-valued attribute exported from openjd._openjd_rs
        # whose __module__ starts with "openjd." (i.e. our classes, not
        # re-exported stdlib types).
        discovered: set[str] = set()
        for name in dir(_openjd_rs):
            if name.startswith("_"):
                continue
            obj = getattr(_openjd_rs, name)
            if not isinstance(obj, type):
                continue
            mod = getattr(obj, "__module__", "")
            if mod.startswith("openjd."):
                discovered.add(name)

        covered = set(EXPECTED_MODULES) | set(EXPECTED_EXCEPTION_MODULES)
        # THEN every discovered class must be in one of the EXPECTED_* maps.
        missing = discovered - covered
        assert not missing, (
            "New Rust-backed classes discovered that are not listed in "
            "EXPECTED_MODULES or EXPECTED_EXCEPTION_MODULES:\n  "
            + "\n  ".join(sorted(missing))
            + "\nAdd them (with their canonical module) so their __module__ "
            "attribute is covered by regression tests."
        )

    def test_expected_mappings_have_no_stale_entries(self) -> None:
        """EXPECTED_* mappings shouldn't reference classes that no longer exist."""
        # GIVEN the set of classes documented in both mappings
        all_expected = {**EXPECTED_MODULES, **EXPECTED_EXCEPTION_MODULES}
        stale = [name for name in all_expected if not hasattr(_openjd_rs, name)]
        # THEN every one should still be present on the PyO3 module.
        assert not stale, (
            "EXPECTED_MODULES / EXPECTED_EXCEPTION_MODULES reference classes "
            "that no longer exist on openjd._openjd_rs:\n  " + "\n  ".join(stale)
        )

    def test_expected_mappings_do_not_overlap(self) -> None:
        """EXPECTED_MODULES and EXPECTED_EXCEPTION_MODULES must be disjoint."""
        overlap = set(EXPECTED_MODULES) & set(EXPECTED_EXCEPTION_MODULES)
        assert not overlap, (
            "A class name appears in both EXPECTED_MODULES (pyclasses) and "
            "EXPECTED_EXCEPTION_MODULES (exceptions). Each class is one or "
            "the other:\n  " + "\n  ".join(sorted(overlap))
        )


@pytest.mark.parametrize(
    "name, submodule",
    [("AttachedEnvironmentTemplate", "template"), ("SubmissionWarning", "job")],
)
def test_attachment_types_are_also_at_the_top_level(name: str, submodule: str) -> None:
    """openjd-model exports both at its crate root, next to the functions that
    take and return them, so ``openjd.model._v1`` re-exports them as well."""
    import openjd.model._v1 as v1

    assert name in v1.__all__
    assert getattr(v1, name) is getattr(
        importlib.import_module(f"openjd.model._v1.{submodule}"), name
    )


@pytest.mark.parametrize(
    "name, module",
    [
        ("check_environment_templates", "openjd.model._v1"),
        ("known_environment_statuses", "openjd.model._v1"),
        ("is_environment_parameter_symbol", "openjd.model._v1.job"),
    ],
)
def test_env_params_function_is_exported_by_its_module(name: str, module: str) -> None:
    """The interface spec's Module Layout names the module of each ENV_PARAMS
    function; that module exports it, in its ``__all__``."""
    exporting = importlib.import_module(module)
    assert getattr(exporting, name) is getattr(_openjd_rs, name)
    assert name in exporting.__all__
