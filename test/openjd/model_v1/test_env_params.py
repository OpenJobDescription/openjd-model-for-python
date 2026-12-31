# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""The ``ENV_PARAMS`` template fields (RFC 0010, openjd-rs#641).

openjd-model decodes the new Environment fields
(``envParameterDefinitions``, ``activation``, ``hostRequirements``,
``enableIf``, ``exclusiveGroup``) and the new ``<StepDependency>`` forms
(``step:``, ``environment:`` with ``required``, ``enableIf`` and
``parameters``). Decoding accepts a template that lists ``ENV_PARAMS``
when ``supported_extensions`` names it. What job creation does with the
fields is tested in ``test_env_params_job.py``.
"""

from __future__ import annotations

import copy
import pickle
from typing import Any
from unittest import mock

import pytest

from openjd.expr import ExpressionError, FormatString
from openjd.model._v1 import (
    CallerLimits,
    create_job,
    decode_environment_template,
    decode_job_template,
)
from openjd.model._v1.errors import DecodeValidationError, ModelValidationError
from openjd.model._v1.template import (
    Action,
    EnvironmentActions,
    EnvironmentActivation,
    EnvironmentParameterDefinition,
    EnvironmentScript,
    ExprField,
    HostRequirements,
    JobIntParameterDefinition,
    JobStringParameterDefinition,
    StepDependency,
    TemplateEnvironment,
)
from openjd.model._v1.types import JobParameterType, ModelExtension

_EXTS = ["EXPR", "ENV_PARAMS"]

_ENV: dict[str, Any] = {
    "name": "Lic",
    "activation": "ON_REQUEST",
    "exclusiveGroup": "licenses",
    "enableIf": "Param.Seats > 0",
    "envParameterDefinitions": [
        {"name": "Seats", "type": "INT", "default": "{{Param.Seats}}", "minValue": 1},
        {"name": "Mode", "type": "STRING", "default": "fast"},
        {"name": "Tags", "type": "LIST[STRING]", "default": ["a", "b"]},
    ],
    "hostRequirements": {"amounts": [{"name": "amount.worker.vcpu", "min": 2}]},
    "variables": {"A": "b"},
}

_TEMPLATE: dict[str, Any] = {
    "specificationVersion": "jobtemplate-2023-09",
    "extensions": _EXTS,
    "name": "T",
    "parameterDefinitions": [{"name": "Seats", "type": "INT", "default": 3}],
    "jobEnvironments": [_ENV],
    "steps": [
        {"name": "A", "script": {"actions": {"onRun": {"command": "echo"}}}},
        {
            "name": "S",
            "dependencies": [
                {
                    "environment": "Lic",
                    "required": True,
                    "enableIf": True,
                    "parameters": {"Seats": "{{Param.Seats}}", "Mode": "slow"},
                },
                {"step": "A"},
            ],
            "script": {"actions": {"onRun": {"command": "echo"}}},
        },
    ],
}


def _decode(template: dict[str, Any] = _TEMPLATE, **kwargs: Any) -> Any:
    return decode_job_template(template=template, supported_extensions=_EXTS, **kwargs)


class TestSupportedExtension:
    def test_the_allowlist_must_name_env_params(self) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=_TEMPLATE, supported_extensions=["EXPR"])
        assert str(excinfo.value) == (
            "1 validation error for JobTemplate\n"
            "extensions:\n\tUnsupported extension names: ENV_PARAMS"
        )

    def test_without_an_allowlist_env_params_is_unsupported(self) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=_TEMPLATE)
        assert str(excinfo.value) == (
            "1 validation error for JobTemplate\n"
            "extensions:\n\tUnsupported extension names: ENV_PARAMS, EXPR"
        )

    def test_the_profile_lists_env_params(self) -> None:
        jt = _decode()
        assert jt.profile.has_extension(ModelExtension.ENV_PARAMS)
        assert jt.profile.has_extension(ModelExtension.EXPR)

    def test_every_extension_is_an_allowlist_that_names_env_params(self) -> None:
        names = [e.as_str() for e in ModelExtension.ALL]
        assert "ENV_PARAMS" in names
        assert _decode().profile.has_extension(ModelExtension.ENV_PARAMS)
        jt = decode_job_template(template=_TEMPLATE, supported_extensions=names)
        assert jt.profile.has_extension(ModelExtension.ENV_PARAMS)

    def test_a_field_without_env_params_is_rejected(self) -> None:
        template = copy.deepcopy(_TEMPLATE)
        template["extensions"] = ["EXPR"]
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=template, supported_extensions=["EXPR"])
        assert str(excinfo.value) == (
            "7 validation errors for JobTemplate\n"
            "jobEnvironments[0] -> enableIf:\n"
            "\tenableIf on an Environment requires the ENV_PARAMS extension.\n"
            "jobEnvironments[0] -> activation:\n"
            "\tactivation on an Environment requires the ENV_PARAMS extension.\n"
            "jobEnvironments[0] -> hostRequirements:\n"
            "\thostRequirements on an Environment requires the ENV_PARAMS extension.\n"
            "jobEnvironments[0] -> exclusiveGroup:\n"
            "\texclusiveGroup on an Environment requires the ENV_PARAMS extension.\n"
            "jobEnvironments[0] -> envParameterDefinitions:\n"
            "\tenvParameterDefinitions on an Environment requires the ENV_PARAMS extension.\n"
            "steps[1] -> dependencies[0]:\n"
            "\tthe 'environment' form of a dependency requires the ENV_PARAMS extension.\n"
            "steps[1] -> dependencies[1]:\n"
            "\tthe 'step' form of a dependency requires the ENV_PARAMS extension."
        )


class TestWithoutTheExtension:
    """In a template that does not list ENV_PARAMS, an ENV_PARAMS key used to fail
    at decode with ``DecodeValidationError`` (an unknown field, or for ``[{}]`` a
    missing ``dependsOn``). Since openjd-model 0.18.0 (openjd-rs#641) the entry
    decodes and template validation raises ``ModelValidationError`` at the key,
    which ``except DecodeValidationError`` does not catch."""

    @staticmethod
    def _template(**fields: Any) -> dict[str, Any]:
        echo = {"script": {"actions": {"onRun": {"command": "echo"}}}}
        return {
            "specificationVersion": "jobtemplate-2023-09",
            "name": "T",
            "steps": [dict(echo, name="A"), dict(echo, name="S", **fields.pop("step", {}))],
            **fields,
        }

    @pytest.mark.parametrize(
        "dependencies, where, message",
        [
            ([{}], "steps[1] -> dependencies[0]", "must have 'dependsOn'."),
            (
                [{"dependsOn": "A", "required": True}],
                "steps[1] -> dependencies[0] -> required",
                (
                    "'required' is permitted only with 'environment', which requires the "
                    + "ENV_PARAMS extension."
                ),
            ),
            (
                [{"step": "A"}],
                "steps[1] -> dependencies[0]",
                "the 'step' form of a dependency requires the ENV_PARAMS extension.",
            ),
            (
                [{"environment": "E"}],
                "steps[1] -> dependencies[0]",
                "the 'environment' form of a dependency requires the ENV_PARAMS extension.",
            ),
        ],
    )
    def test_a_dependency(self, dependencies: list, where: str, message: str) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=self._template(step={"dependencies": dependencies}))
        assert str(excinfo.value) == (f"1 validation error for JobTemplate\n{where}:\n\t{message}")

    def test_an_environment_field(self) -> None:
        template = self._template(
            jobEnvironments=[{"name": "E", "activation": "ALWAYS", "variables": {"A": "b"}}]
        )
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=template)
        assert str(excinfo.value) == (
            "1 validation error for JobTemplate\njobEnvironments[0] -> activation:\n"
            "\tactivation on an Environment requires the ENV_PARAMS extension."
        )

    def test_an_environment_template_field(self) -> None:
        et = {
            "specificationVersion": "environment-2023-09",
            "environment": {"name": "E", "exclusiveGroup": "g", "variables": {"A": "b"}},
        }
        with pytest.raises(ModelValidationError) as excinfo:
            decode_environment_template(template=et)
        assert str(excinfo.value) == (
            "1 validation error for EnvironmentTemplate\nenvironment -> exclusiveGroup:\n"
            "\texclusiveGroup on an Environment requires the ENV_PARAMS extension."
        )

    def test_an_unknown_field_lists_the_env_params_keys(self) -> None:
        template = self._template(
            jobEnvironments=[{"name": "E", "bogus": 1, "variables": {"A": "b"}}]
        )
        with pytest.raises(DecodeValidationError) as excinfo:
            decode_job_template(template=template)
        assert str(excinfo.value) == (
            "'jobtemplate-2023-09' failed checks: jobEnvironments[0] -> bogus: "
            "unknown field `bogus`, expected one of `name`, `description`, "
            "`envParameterDefinitions`, `activation`, `hostRequirements`, `enableIf`, "
            "`exclusiveGroup`, `script`, `variables`"
        )


class TestEnvironmentFields:
    def test_decoded_fields(self) -> None:
        env = _decode().job_environments[0]
        assert env.activation is EnvironmentActivation.ON_REQUEST
        assert env.effective_activation is EnvironmentActivation.ON_REQUEST
        assert env.exclusive_group == env.exclusiveGroup == "licenses"
        assert env.enable_if == env.enableIf == ExprField("Param.Seats > 0")
        assert env.enable_if.kind == "expression"
        assert env.enable_if.as_bool() is None
        amounts = env.host_requirements.amounts
        assert [a.name.raw() for a in amounts] == ["amount.worker.vcpu"]
        assert env.hostRequirements.amounts[0].min.raw() == "2"

    def test_definitions_keep_default_out_of_the_job_parameter(self) -> None:
        seats, mode, tags = _decode().job_environments[0].env_parameter_definitions
        assert (seats.name, seats.type, seats.type_name) == ("Seats", JobParameterType.INT, "INT")
        assert isinstance(seats.definition, JobIntParameterDefinition)
        assert seats.definition.default is None
        assert seats.definition.min_value == 1
        assert isinstance(seats.default, FormatString)
        assert seats.default.raw() == "{{Param.Seats}}"
        assert isinstance(mode.definition, JobStringParameterDefinition)
        assert mode.default == "fast"
        assert tags.type_name == "LIST[STRING]"
        assert tags.default == ["a", "b"]

    def test_absent_fields_are_none_and_activation_defaults_to_by_default(self) -> None:
        template = copy.deepcopy(_TEMPLATE)
        template["jobEnvironments"] = [{"name": "E", "variables": {"A": "b"}}]
        template["steps"] = [_TEMPLATE["steps"][0]]
        env = _decode(template).job_environments[0]
        assert env.activation is None
        assert env.effective_activation is EnvironmentActivation.BY_DEFAULT
        assert env.env_parameter_definitions is None
        assert env.host_requirements is None
        assert env.enable_if is None
        assert env.exclusive_group is None

    def test_a_present_null_enable_if_is_rejected(self) -> None:
        # ``enableIf`` is a ``bool`` expression field, which takes no
        # ``null`` (Template Schemas §7.6); ``ExprField(None)`` itself is
        # still the null form.
        assert ExprField(None).kind == "null"
        et = {
            "specificationVersion": "environment-2023-09",
            "extensions": _EXTS,
            "environment": {"name": "E", "enableIf": None, "variables": {"A": "b"}},
        }
        with pytest.raises(ModelValidationError) as excinfo:
            decode_environment_template(template=et, supported_extensions=_EXTS)
        assert str(excinfo.value) == (
            "1 validation error for EnvironmentTemplate\n"
            "environment -> enableIf:\n"
            "\tmust not be null: an expression field of type bool takes a boolean scalar "
            "or a string holding one expression (Template Schemas §7.6)."
        )

    def test_job_creation_keeps_only_the_step_entries_as_dependencies(self) -> None:
        job = create_job(job_template=_decode(), job_parameter_values={})
        # The job-time step dependency keeps the Step entries only; the
        # `environment:` entry decides the Step's Environments instead.
        assert [(s.name, s.dependencies) for s in job.steps][0] == ("A", None)
        deps = job.steps[1].dependencies
        assert deps is not None and [d.depends_on for d in deps] == ["A"]


class TestStepDependency:
    def test_decoded_environment_entry(self) -> None:
        dep, step_dep = _decode().steps[1].dependencies
        assert dep.environment == dep.environment_name() == "Lic"
        assert dep.depends_on is None and dep.step is None and dep.step_name() is None
        assert dep.required is True and dep.is_required() is True
        assert dep.enable_if == ExprField(True)
        params = dep.parameters
        assert list(params) == ["Mode", "Seats"]  # byte-wise key order
        assert params["Mode"] == "slow"
        assert isinstance(params["Seats"], FormatString)
        assert params["Seats"].raw() == "{{Param.Seats}}"
        assert step_dep.step == step_dep.step_name() == "A"
        assert step_dep.depends_on is None and step_dep.environment_name() is None
        assert step_dep.is_required() is True

    def test_construct_and_pickle(self) -> None:
        dep = StepDependency(
            environment="Lic",
            required=True,
            enable_if=ExprField("Param.X"),
            parameters={"A": "{{Param.A}}", "B": 7, "C": [1, 2], "D": None},
        )
        loaded = pickle.loads(pickle.dumps(dep))
        assert loaded == dep
        assert loaded.environment == "Lic"
        assert loaded.required is True
        assert loaded.enable_if == ExprField("Param.X")
        p = loaded.parameters
        assert p["A"].raw() == "{{Param.A}}"
        assert (p["B"], p["C"], p["D"]) == (7, [1, 2], None)
        assert repr(dep) == (
            'StepDependency(environment="Lic", required=True, enableIf=..., parameters=...)'
        )

    def test_a_format_string_without_braces_is_the_literal_string(self) -> None:
        """Read by its text, as decoding reads ``"plain"``."""
        dep = StepDependency(environment="E", parameters={"P": FormatString("plain")})
        params = dep.parameters
        assert params is not None
        assert params["P"] == "plain" and type(params["P"]) is str
        with_braces = StepDependency(environment="E", parameters={"P": FormatString("{{X}}")})
        assert isinstance((with_braces.parameters or {})["P"], FormatString)

    def test_equality_compares_every_field_and_is_unhashable(self) -> None:
        a = StepDependency(depends_on="A")
        assert a == StepDependency(depends_on="A")
        assert a != StepDependency(step="A")
        assert StepDependency(environment="E", parameters={"P": 1}) != StepDependency(
            environment="E", parameters={"P": 2}
        )
        with pytest.raises(TypeError) as excinfo:
            hash(a)
        assert str(excinfo.value) == (
            "unhashable type: 'openjd.model._v1.template.TemplateStepDependency'"
        )

    @pytest.mark.parametrize(
        "dep",
        [
            StepDependency(step="A"),
            StepDependency(depends_on="A"),
            StepDependency(environment="E", required=False),
            StepDependency(environment="E", enable_if=ExprField(None), parameters={}),
        ],
    )
    def test_every_form_pickles(self, dep: StepDependency) -> None:
        assert pickle.loads(pickle.dumps(dep)) == dep

    def test_required_is_none_when_absent(self) -> None:
        dep = StepDependency(environment="E")
        assert dep.required is None and dep.is_required() is True

    def test_a_parameters_dict_changed_while_converting_does_not_panic(self) -> None:
        """Converting a value runs ``json.dumps``, which calls a dict subclass's
        ``items()``. One that changes the outer dict used to raise PyO3's
        ``PanicException`` ("dictionary changed size during iteration"), and one
        that swapped a key kept the new key and lost the old one. The binding
        reads a snapshot of the dict, as decoding a template does."""
        outer: dict[str, Any] = {}

        class Mutating(dict):
            def items(self):  # type: ignore[override]
                outer.pop("B", None)
                outer["C"] = 3
                return super().items()

        outer["A"] = Mutating(x=1)
        outer["B"] = 2
        dep = StepDependency(environment="E", parameters=outer)
        assert dep.parameters == {"A": {"x": 1}, "B": 2}

    def test_a_str_with_braces_must_parse(self) -> None:
        with pytest.raises(ExpressionError) as excinfo:
            StepDependency(environment="E", parameters={"A": "a{{b"})
        assert str(excinfo.value) == (
            "Failed to parse interpolation expression at [1, 4]. Reason: Braces mismatch.\n"
            "  a{{b\n"
            "   ^~"
        )

    def test_an_entry_with_two_forms_builds_and_names_neither(self) -> None:
        dep = StepDependency(depends_on="A", environment="E")
        assert dep.step_name() is None and dep.environment_name() is None

    def test_depends_on_keyword_still_works(self) -> None:
        dep = StepDependency(depends_on="A")
        assert dep.depends_on == dep.dependsOn == dep.step_name() == "A"
        assert repr(dep) == 'StepDependency(dependsOn="A")'


class TestExprField:
    @pytest.mark.parametrize(
        "value, kind",
        [(True, "bool"), (3, "int"), (1.5, "float"), ("true", "expression"), (None, "null")],
    )
    def test_kinds_and_round_trip(self, value: Any, kind: str) -> None:
        f = ExprField(value)
        assert f.kind == kind
        assert f.value == value and type(f.value) is type(value)
        assert pickle.loads(pickle.dumps(f)) == f
        assert hash(f) == hash(ExprField(value))

    def test_a_string_is_never_a_scalar(self) -> None:
        assert ExprField("true").as_bool() is None
        assert ExprField(True).as_bool() is True
        assert ExprField(True) != ExprField(1)
        assert ExprField(0.0) != ExprField(-0.0)

    @pytest.mark.parametrize("value", [[1], {"a": 1}, b"x"])
    def test_other_types_are_refused(self, value: Any) -> None:
        with pytest.raises(TypeError) as excinfo:
            ExprField(value)
        assert str(excinfo.value) == (
            f"ExprField() takes a bool, int, float, str or None, not {type(value).__name__}"
        )

    @pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
    def test_a_non_finite_float_is_refused(self, value: str) -> None:
        with pytest.raises(ValueError) as excinfo:
            ExprField(float(value))
        assert str(excinfo.value) == "an ExprField float must be finite"

    @pytest.mark.parametrize("value", [2**63, 2**64 - 1])
    def test_an_int_that_decoding_refuses_is_refused(self, value: int) -> None:
        with pytest.raises(OverflowError) as excinfo:
            ExprField(value)
        assert str(excinfo.value) == (
            "an ExprField integer from 2**63 to 2**64 - 1 is refused, as decoding refuses it"
        )

    @pytest.mark.parametrize("value", [2**64, 2**70, -(2**63) - 1])
    def test_an_int_outside_u64_and_i64_is_read_as_a_float(self, value: int) -> None:
        """As decoding reads such a number: JSON number parsing gives a float."""
        assert ExprField(value) == ExprField(float(value))
        assert ExprField(value).kind == "float"
        et = {
            "specificationVersion": "environment-2023-09",
            "extensions": _EXTS,
            "environment": {"name": "E", "enableIf": value, "variables": {"A": "b"}},
        }
        # Decoding reads the same float, which a ``bool`` field refuses.
        with pytest.raises(ModelValidationError) as excinfo:
            decode_environment_template(template=et, supported_extensions=_EXTS)
        assert str(excinfo.value) == (
            "1 validation error for EnvironmentTemplate\n"
            "environment -> enableIf:\n"
            f"\tthe float scalar {repr(float(value)).replace('e+', 'e')} does not fit "
            "type bool: an expression "
            "field of type bool takes a boolean scalar or a string holding one expression "
            "(Template Schemas §7.6)."
        )

    def test_an_int_subclass_cannot_make_a_non_finite_float(self) -> None:
        """An int outside the i64 and u64 ranges is read as a float with
        ``int.__float__``, so a subclass's own ``__float__`` cannot build an
        ``ExprField(nan)`` that then fails to unpickle."""

        class NanInt(int):
            def __float__(self) -> float:
                return float("nan")

        field = ExprField(NanInt(2**70))
        assert field == ExprField(float(2**70))
        assert pickle.loads(pickle.dumps(field)) == field

    def test_an_int_too_large_for_a_float_raises_overflow_error(self) -> None:
        with pytest.raises(OverflowError) as excinfo:
            ExprField(10**400)
        assert str(excinfo.value) == "int too large to convert to float"

    def test_eq_defers_to_the_other_operand(self) -> None:
        assert ExprField(1) == mock.ANY
        assert [ExprField(1)] == [mock.ANY]
        assert ExprField(1) != "1"

    @pytest.mark.parametrize("value", ["\x01", "\u2028", "a'b\"c", 1.5, -0.0, True, None])
    def test_repr_evaluates_back(self, value: Any) -> None:
        f = ExprField(value)
        assert eval(repr(f)) == f


class TestEnvironmentActivation:
    @pytest.mark.parametrize("name", ["ALWAYS", "BY_DEFAULT", "ON_REQUEST"])
    def test_from_str_and_as_str(self, name: str) -> None:
        a = EnvironmentActivation.from_str(name)
        assert a is getattr(EnvironmentActivation, name)
        assert a.as_str() == a.name == str(a) == name

    def test_from_str_is_case_sensitive(self) -> None:
        assert EnvironmentActivation.from_str("always") is None

    def test_members_are_not_ints(self) -> None:
        assert EnvironmentActivation.ALWAYS != 0
        assert len({EnvironmentActivation.ALWAYS, EnvironmentActivation.ALWAYS}) == 1


class TestEnvironmentParameterDefinition:
    def test_construct_from_a_dict(self) -> None:
        d = EnvironmentParameterDefinition({"name": "P", "type": "PATH", "default": "/a"})
        assert (d.name, d.type_name, d.default) == ("P", "PATH", "/a")
        assert d.definition.default is None

    def test_a_format_string_default_is_read_by_its_text(self) -> None:
        """The ``default`` getter returns a FormatString; the constructor takes one."""
        d = EnvironmentParameterDefinition(
            {"name": "P", "type": "INT", "default": FormatString("{{Param.X}}")}
        )
        assert isinstance(d.default, FormatString) and d.default.raw() == "{{Param.X}}"
        again = EnvironmentParameterDefinition({"name": "P", "type": "INT", "default": d.default})
        assert isinstance(again.default, FormatString)

    def test_an_explicit_null_default_is_no_default(self) -> None:
        d = EnvironmentParameterDefinition({"name": "P", "type": "INT", "default": None})
        assert d.default is None

    def test_a_definition_that_does_not_decode_raises(self) -> None:
        with pytest.raises(DecodeValidationError) as excinfo:
            EnvironmentParameterDefinition({"name": "P", "type": "NOPE"})
        assert str(excinfo.value) == "unknown parameter type: 'NOPE'"

    def test_it_pickles(self) -> None:
        d = EnvironmentParameterDefinition({"name": "P", "type": "INT", "default": 2})
        loaded = pickle.loads(pickle.dumps(d))
        assert (loaded.name, loaded.type_name, loaded.default) == ("P", "INT", 2)


class TestTemplateEnvironmentConstructor:
    def test_every_field_and_pickle(self) -> None:
        env = TemplateEnvironment(
            name="E",
            description="d",
            activation=EnvironmentActivation.ALWAYS,
            host_requirements=HostRequirements(),
            enable_if=ExprField(False),
            exclusive_group="g",
            variables={"A": FormatString("b")},
            script=EnvironmentScript(
                actions=EnvironmentActions(on_enter=Action(command=FormatString("echo")))
            ),
        )
        loaded = pickle.loads(pickle.dumps(env))
        assert (loaded.name, loaded.description) == ("E", "d")
        assert {k: v.raw() for k, v in (loaded.variables or {}).items()} == {"A": "b"}
        assert loaded.script is not None
        on_enter = loaded.script.actions.on_enter
        assert on_enter is not None and on_enter.command.raw() == "echo"
        assert loaded.activation is EnvironmentActivation.ALWAYS
        assert loaded.enable_if == ExprField(False)
        assert loaded.exclusive_group == "g"
        assert loaded.host_requirements is not None

    def test_with_definitions_it_builds_and_pickles(self) -> None:
        env = TemplateEnvironment(
            name="E",
            env_parameter_definitions=[
                EnvironmentParameterDefinition({"name": "P", "type": "INT", "default": 1})
            ],
        )
        defs = env.env_parameter_definitions
        assert defs is not None and defs[0].default == 1
        loaded = pickle.loads(pickle.dumps(env)).env_parameter_definitions
        assert loaded is not None and [(d.name, d.default) for d in loaded] == [("P", 1)]

    def test_an_empty_definitions_list_pickles_as_an_empty_list(self) -> None:
        env = pickle.loads(
            pickle.dumps(TemplateEnvironment(name="E", env_parameter_definitions=[]))
        )
        assert env.env_parameter_definitions == []

    @pytest.mark.parametrize(
        "description, message",
        [
            ("", "Description should have at least 1 character"),
            ("a\x01b", "Description contains control characters"),
            ("x" * 2049, "Description exceeds 2048 characters"),
        ],
    )
    def test_description_is_checked(self, description: str, message: str) -> None:
        with pytest.raises(DecodeValidationError) as excinfo:
            TemplateEnvironment(name="E", description=description)
        assert str(excinfo.value) == message

    def test_newline_tab_and_carriage_return_are_allowed(self) -> None:
        assert TemplateEnvironment(name="E", description="a\n\t\rb").description == "a\n\t\rb"


class TestMaxStepEnvironmentEntries:
    def test_cap_is_checked_at_decode(self) -> None:
        limits = CallerLimits(max_step_environment_entries=0)
        with pytest.raises(ModelValidationError) as excinfo:
            _decode(caller_limits=limits)
        assert str(excinfo.value) == (
            "1 validation error for JobTemplate\n"
            "steps[1] -> dependencies:\n"
            "\texceeds caller limit of 0 'environment' entries (1 entries)."
        )

    def test_step_entries_do_not_count(self) -> None:
        limits = CallerLimits(max_step_environment_entries=1)
        _decode(caller_limits=limits)
