# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Template-time checks of EXPR expressions that the openjd-rs 0.18 bump changed,
in v0 (``openjd.model``) with the v1 binding's answer beside it.

openjd-expr 0.18.0 (openjd-rs#611) leaves a literal path unresolved under a host
context, because a worker's path format is not known at submission. v0 checked
every symbol-free expression with ``HostContext.unresolved()``, so after that
change it stopped refusing a bad literal path in a TEMPLATE-scope field (job
``name``, a ``timeout``, a range element, a step ``let``): the template decoded and
the error appeared only at job creation, or for a ``timeout`` only at run time. v0
now checks a TEMPLATE-scope field without a host context, as openjd-model does,
and keeps the host context for host-scope fields such as ``args``.
"""

import sys
from typing import Any, Optional

import pytest

from openjd.model import DecodeValidationError, create_job, decode_job_template
from openjd.model._v1 import create_job as create_job_v1
from openjd.model._v1 import decode_job_template as decode_job_template_v1
from openjd.model._v1.errors import ModelValidationError

_EXTS = ["EXPR", "FEATURE_BUNDLE_1"]
_BAD = "int(path('a/b').name)"
_WINDOWS_BAD = "int(path('C:\\\\a\\\\5').name)"


def _template(
    *,
    name: str = "J",
    on_run: Optional[dict[str, Any]] = None,
    parameter_definitions: Optional[list[dict[str, Any]]] = None,
    **step_fields: Any,
) -> dict[str, Any]:
    step: dict[str, Any] = {
        "name": "S",
        "script": {"actions": {"onRun": on_run or {"command": "echo"}}},
    }
    step.update(step_fields)
    return {
        "specificationVersion": "jobtemplate-2023-09",
        "extensions": _EXTS,
        "name": name,
        "parameterDefinitions": parameter_definitions
        or [{"name": "X", "type": "INT", "default": 1}],
        "steps": [step],
    }


def _v0_error(template: dict[str, Any]) -> str:
    with pytest.raises(DecodeValidationError) as excinfo:
        decode_job_template(template=template, supported_extensions=_EXTS)
    return str(excinfo.value)


def _v1_error(template: dict[str, Any]) -> str:
    with pytest.raises(ModelValidationError) as excinfo:
        decode_job_template_v1(template=template, supported_extensions=_EXTS)
    return str(excinfo.value)


def _caret(expr: str) -> str:
    return f"\n  {expr}\n  ^{'~' * (len(expr) - 1)}"


class TestTemplateScopeLiteralPathsAreCheckedAtDecode:
    """``{{ int(path('a/b').name) }}`` can never resolve. v0 refuses it at decode
    again in every TEMPLATE-scope field, as it did with openjd-expr 0.17.0. With
    openjd-expr 0.18.0 and the old check, the name row decoded and ``create_job``
    raised ``Failed to resolve the job's name: ...``, and the timeout row decoded
    and ``create_job`` returned the timeout unresolved. v1 refused each throughout."""

    @pytest.mark.parametrize(
        "template, path, v0_detail, v1_detail",
        [
            pytest.param(
                _template(name="{{ " + _BAD + " }}"),
                "name",
                "Failed to parse interpolation expression at [0, 29]. Cannot convert 'b' to int"
                + _caret(_BAD),
                "Failed to parse interpolation expression at [0, 27]. Cannot convert 'b' to int"
                + _caret(_BAD),
                id="job name",
            ),
            pytest.param(
                _template(on_run={"command": "echo", "timeout": "{{ " + _BAD + " }}"}),
                "steps[0] -> script -> actions -> onRun -> timeout",
                "Failed to parse interpolation expression at [0, 29]. Cannot convert 'b' to int"
                + _caret(_BAD),
                "Failed to parse interpolation expression at [0, 27]. Cannot convert 'b' to int"
                + _caret(_BAD),
                id="timeout",
            ),
            pytest.param(
                _template(let=["y = " + _BAD]),
                "steps[0] -> let[0]",
                "Failed to parse interpolation expression at [0, 27]. Cannot convert 'b' to int"
                + _caret(_BAD),
                "Invalid expression in let binding 'y': Cannot convert 'b' to int\n"
                "  y = int(path('a/b').name)\n"
                "      ^~~~~~~~~~~~~~~~~~~~~",
                id="step let",
            ),
            pytest.param(
                _template(name="{{ " + _BAD + " + Param.X }}"),
                "name",
                "Cannot convert 'b' to int\n"
                "  int(path('a/b').name) + Param.X\n"
                "  ^~~~~~~~~~~~~~~~~~~~~",
                "Failed to parse interpolation expression at [0, 37]. Cannot convert 'b' to int\n"
                "  int(path('a/b').name) + Param.X\n"
                "  ^~~~~~~~~~~~~~~~~~~~~",
                id="job name with a typed symbol",
            ),
        ],
    )
    def test_refused_in_v0_and_v1(
        self, template: dict[str, Any], path: str, v0_detail: str, v1_detail: str
    ) -> None:
        assert _v0_error(template) == (
            f"1 validation errors for JobTemplate\n{path}:\n\t{v0_detail}"
        )
        assert _v1_error(template) == f"1 validation error for JobTemplate\n{path}:\n\t{v1_detail}"

    def test_an_int_range_element_is_refused_in_v0_and_v1(self) -> None:
        """v0 reports the element and the range, as it does for any bad element."""
        template = _template(
            parameterSpace={
                "taskParameterDefinitions": [
                    {"name": "T", "type": "INT", "range": ["{{ " + _BAD + " }}"]}
                ]
            }
        )
        detail = "Cannot convert 'b' to int" + _caret(_BAD)
        path = "steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> range"
        assert _v0_error(template) == (
            "2 validation errors for JobTemplate\n"
            f"{path}[0]:\n\tFailed to parse interpolation expression at [0, 29]. {detail}\n"
            f"{path}:\n\tFailed to parse interpolation expression at [0, 29]. {detail}"
        )
        assert _v1_error(template) == (
            "1 validation error for JobTemplate\n"
            f"{path}[0]:\n\tFailed to parse interpolation expression at [0, 27]. {detail}"
        )

    @pytest.mark.skipif(
        sys.platform == "win32",
        reason="TEMPLATE scope reads a literal path in the submitter's format; "
        "on Windows this path's name is '5'.",
    )
    def test_a_windows_literal_path_in_the_job_name_is_refused_on_posix(self) -> None:
        template = _template(name="{{ " + _WINDOWS_BAD + " }}")
        detail = "Cannot convert 'C:\\a\\5' to int" + _caret(_WINDOWS_BAD)
        assert _v0_error(template) == (
            "1 validation errors for JobTemplate\nname:\n"
            f"\tFailed to parse interpolation expression at [0, 34]. {detail}"
        )
        assert _v1_error(template) == (
            "1 validation error for JobTemplate\nname:\n"
            f"\tFailed to parse interpolation expression at [0, 32]. {detail}"
        )


class TestATemplateScopeExpressionThatReadsALetName:
    """A ``let`` name has no declared type, so v0 used to check an expression that
    reads one by name only, and skipped the TEMPLATE-scope check. The repros below
    decoded in v0 and ``create_job`` left the timeout unresolved, so the error
    came only on the worker. v1 evaluates the ``let`` values and refuses them at
    decode. v0 now checks the expression without a host context, with each
    untyped name as a value of unknown type."""

    @pytest.mark.parametrize(
        "expr, message",
        [
            pytest.param(_BAD + " + n", "Cannot convert 'b' to int", id="int of a path name"),
            pytest.param(
                "path('a/b').parts[5] + n",
                "Index 5 out of bounds for list of length 2",
                id="path parts index",
            ),
            pytest.param(
                "int(with_number('f_#',3)) + n",
                "Cannot convert 'f_3' to int",
                id="int of with_number",
            ),
        ],
    )
    def test_a_timeout_is_refused_in_v0_and_v1(self, expr: str, message: str) -> None:
        template = _template(
            let=["n = 1"], on_run={"command": "echo", "timeout": "{{ " + expr + " }}"}
        )
        v0 = _v0_error(template)
        assert v0.startswith(
            "1 validation errors for JobTemplate\n"
            "steps[0] -> script -> actions -> onRun -> timeout:\n\t"
        )
        assert message in v0
        assert message in _v1_error(template)

    @pytest.mark.parametrize(
        "expr", ["n + 1", "len(n) if n else 0", "path(n).name", "[x for x in n]", "n.upper()"]
    )
    def test_control_an_expression_of_unknown_type_decodes(self, expr: str) -> None:
        """Nothing about an unknown-typed name is assumed, so these decode in a
        TEMPLATE-scope step ``let`` that reads an earlier one."""
        decode_job_template(
            template=_template(let=["n = 'abc'", "m = " + expr]), supported_extensions=_EXTS
        )


class TestATemplateScopeErrorIsReportedOnce:
    """v0's reference check visits a ``cancelation`` value once per union member
    it could be, so a failing expression in ``notifyPeriodInSeconds`` was
    reported twice once this check ran there. It is reported once, as v1 does."""

    def test_notify_period_in_seconds(self) -> None:
        template = _template(
            on_run={
                "command": "echo",
                "cancelation": {
                    "mode": "NOTIFY_THEN_TERMINATE",
                    "notifyPeriodInSeconds": "{{ " + _BAD + " }}",
                },
            }
        )
        assert _v0_error(template) == (
            "1 validation errors for JobTemplate\n"
            "steps[0] -> script -> actions -> onRun -> cancelation -> notifyPeriodInSeconds:\n"
            "\tFailed to parse interpolation expression at [0, 29]. Cannot convert 'b' to int"
            + _caret(_BAD)
        )
        assert _v1_error(template).startswith("1 validation error for JobTemplate\n")

    def test_a_repeated_undefined_name_in_one_field_is_reported_once(self) -> None:
        """The same error twice at one location is reported once, in a template
        without EXPR too. Before, v0 reported ``{{Param.Y}} {{Param.Y}}`` twice;
        v1 reports it once."""
        template = {
            "specificationVersion": "jobtemplate-2023-09",
            "name": "{{Param.Y}} {{Param.Y}}",
            "steps": [{"name": "S", "script": {"actions": {"onRun": {"command": "echo"}}}}],
        }
        with pytest.raises(DecodeValidationError) as excinfo:
            decode_job_template(template=template)
        assert str(excinfo.value).startswith("1 validation errors for JobTemplate\nname:\n")


class TestHostFunctionsInATemplateScopeLet:
    """A step ``let`` is evaluated at job creation, where no host context exists.
    v0 refuses ``apply_path_mapping`` in one at decode, as it does in a
    TEMPLATE-scope field, and as v1 does. Before, v0 decoded it and
    ``create_job`` raised ``Unknown function: 'apply_path_mapping'``. A script
    ``let`` is host scope, and both decode it (control)."""

    _LET = "z = string(apply_path_mapping('/a'))"

    def test_a_step_let_is_refused_in_v0_and_v1(self) -> None:
        template = _template(let=[self._LET])
        assert _v0_error(template) == (
            "1 validation errors for JobTemplate\nsteps[0] -> let[0]:\n"
            "\tThe function 'apply_path_mapping' is only available at runtime "
            "(host context), not at submission time."
        )
        assert _v1_error(template).startswith(
            "1 validation error for JobTemplate\nsteps[0] -> let[0]:\n"
            "\tInvalid expression in let binding 'z': Unknown function: 'apply_path_mapping'"
        )

    @pytest.mark.xfail(
        strict=True,
        raises=DecodeValidationError,
        reason=(
            "v0 refuses a host-context function in a TEMPLATE-scope let by name, "
            "even in a branch a literal condition rules out; v1 folds the "
            "condition first and decodes it. A job name already differed this way."
        ),
    )
    def test_a_dead_branch_decodes_as_in_v1(self) -> None:
        template = _template(let=["z = 'a' if True else string(apply_path_mapping('/a'))"])
        decode_job_template_v1(template=template, supported_extensions=_EXTS)
        decode_job_template(template=template, supported_extensions=_EXTS)

    def test_control_a_script_let_decodes_in_v0_and_v1(self) -> None:
        template = _template()
        template["steps"][0]["script"]["let"] = [self._LET]
        decode_job_template(template=template, supported_extensions=_EXTS)
        decode_job_template_v1(template=template, supported_extensions=_EXTS)


class TestHostScopeLiteralPathsAreLeftUnresolved:
    """In a host-scope field a literal path stays unresolved at decode in v0 and v1
    since openjd-expr 0.18.0 (openjd-rs#611), so it is not read as a POSIX path.
    Before, every row below failed to decode in v0 and v1, with ``Cannot convert
    ... to int`` or ``Index 2 out of bounds``. The first row also shows that the
    TEMPLATE-scope check above does not reach ``args``."""

    @pytest.mark.parametrize(
        "expr",
        [_BAD, _WINDOWS_BAD, "path('C:\\\\a\\\\b').parts[2]"],
    )
    def test_decodes_in_v0_and_v1(self, expr: str) -> None:
        template = _template(on_run={"command": "echo", "args": ["{{ " + expr + " }}"]})
        assert decode_job_template(template=template, supported_extensions=_EXTS)
        assert decode_job_template_v1(template=template, supported_extensions=_EXTS)


class TestSubscriptReceiverIsCheckedByType:
    """Since openjd-expr 0.18.1 (openjd-rs#626) a subscript is checked against its
    receiver's type at decode, in v0 and v1. ``Param.P[0]`` on a PATH parameter
    used to decode in both. For INT, FLOAT and BOOL
    the message was ``No matching signature for __getitem__(int, int)`` (``float``,
    ``bool``)."""

    @pytest.mark.parametrize(
        "ptype, default, type_name",
        [
            pytest.param("INT", 1, "int", id="INT"),
            pytest.param("FLOAT", 1.0, "float", id="FLOAT"),
            pytest.param("BOOL", True, "bool", id="BOOL"),
            pytest.param("PATH", "a", "path", id="PATH"),
        ],
    )
    def test_a_subscript_of_a_scalar_is_refused(
        self, ptype: str, default: Any, type_name: str
    ) -> None:
        template = _template(
            parameter_definitions=[{"name": "P", "type": ptype, "default": default}],
            on_run={"command": "echo", "args": ["{{ Param.P[0] }}"]},
        )
        path = "steps[0] -> script -> actions -> onRun -> args[0]"
        detail = f"Cannot subscript type {type_name}\n  Param.P[0]\n  ~~~~~~~^~~"
        assert _v0_error(template) == f"1 validation errors for JobTemplate\n{path}:\n\t{detail}"
        assert _v1_error(template) == (
            f"1 validation error for JobTemplate\n{path}:\n"
            f"\tFailed to parse interpolation expression at [0, 16]. {detail}"
        )

    def test_control_a_string_subscript_decodes(self) -> None:
        template = _template(
            parameter_definitions=[{"name": "P", "type": "STRING", "default": "a"}],
            on_run={"command": "echo", "args": ["{{ Param.P[0] }}"]},
        )
        assert decode_job_template(template=template, supported_extensions=_EXTS)
        assert decode_job_template_v1(template=template, supported_extensions=_EXTS)


class TestRoundWithNonPositiveDigitsGivesAnInt:
    """Since openjd-expr 0.17.0 (openjd-rs#567) ``round(x, n)`` with ``n <= 0``
    returns an int and every ``round`` rounds the exact value, so a job name built
    from it changes in v0 and v1. Before, the rows below gave ``J2.0``,
    ``J1200.0`` and ``J2.68``."""

    @pytest.mark.parametrize(
        "expr, name",
        [
            pytest.param("round(2.5, 0)", "J2", id="ndigits 0"),
            pytest.param("round(1234.5, -2)", "J1200", id="negative ndigits"),
            pytest.param("repr_py(round(2.675, 2))", "J2.67", id="exact rounding"),
        ],
    )
    def test_the_job_name(self, expr: str, name: str) -> None:
        template = _template(name="J{{ " + expr + " }}")
        v0 = decode_job_template(template=template, supported_extensions=_EXTS)
        assert create_job(job_template=v0, job_parameter_values={}).name == name
        v1 = decode_job_template_v1(template=template, supported_extensions=_EXTS)
        assert create_job_v1(job_template=v1, job_parameter_values={}).name == name
