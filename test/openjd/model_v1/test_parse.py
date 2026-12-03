# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.

from enum import Enum
import json
from typing import Any, Optional, Type, Union

import pytest

from openjd.model._v1 import (
    CallerLimits,
    decode_environment_template,
    decode_environment_template_str,
    decode_job_template,
    decode_job_template_str,
)
from openjd.model._v1.types import (
    DocumentType,
)
from openjd.model._v1.errors import (
    DecodeValidationError,
    ModelValidationError,
)
from openjd.model._v1.template import JobTemplate, EnvironmentTemplate


class TestDecodeJobTemplate:
    @pytest.mark.parametrize(
        "template",
        [
            pytest.param({"notspecversion": "badvalue"}, id="missing specificationVersion field"),
            pytest.param({"specificationVersion": "badvalue"}, id="unknown version"),
            pytest.param(
                {"specificationVersion": "environment-2023-09"}, id="not a job template version"
            ),
        ],
    )
    def test_fail_cases(self, template: dict[str, Any]) -> None:
        # THEN
        with pytest.raises(DecodeValidationError):
            decode_job_template(template=template)

    @pytest.mark.parametrize(
        "template,expected_class",
        [
            pytest.param(
                {
                    "specificationVersion": "jobtemplate-2023-09",
                    "name": "name",
                    "steps": [
                        {"name": "step", "script": {"actions": {"onRun": {"command": "do thing"}}}}
                    ],
                },
                JobTemplate,
                id="2023-09",
            ),
        ],
    )
    def test_success(
        self,
        template: dict[str, Any],
        expected_class: Union[Type[JobTemplate], Type[EnvironmentTemplate]],
    ) -> None:
        # WHEN
        result = decode_job_template(template=template)

        # THEN
        assert isinstance(result, expected_class)

    def test_empty_steps_raises_model_validation_error(self) -> None:
        # ``steps: []`` is structurally well-formed (parses cleanly) but
        # fails the model-level invariant that a job template must have
        # at least one step. This is a model-validation concern, not a
        # decode-validation concern, so v1 raises
        # ``ModelValidationError`` rather than ``DecodeValidationError``
        # (v0 raised the latter, which v1 deliberately corrects —
        # ``DecodeValidationError`` is reserved for parse-stage failures
        # like unknown specificationVersion or malformed YAML/JSON).
        # The divergence is documented in
        # ``specs/python-model-interface.md`` under "Exceptions".
        template = {
            "specificationVersion": "jobtemplate-2023-09",
            "name": "T",
            "steps": [],
        }
        with pytest.raises(ModelValidationError) as exc_info:
            decode_job_template(template=template)
        # Pin the message body (per the AGENTS.md "Test Quality Standard":
        # exception class + message body, not just class).
        assert str(exc_info.value) == (
            "1 validation error for JobTemplate\n" "JobTemplate: must have at least one step."
        )


class TestDecodeEnvironmentTemplate:
    @pytest.mark.parametrize(
        "template",
        [
            pytest.param({"notspecversion": "badvalue"}, id="missing specificationVersion field"),
            pytest.param({"specificationVersion": "badvalue"}, id="unknown version"),
            pytest.param(
                {"specificationVersion": "jobtemplate-2023-09"},
                id="not an environment template version",
            ),
        ],
    )
    def test_fail_cases(self, template: dict[str, Any]) -> None:
        # THEN
        with pytest.raises(DecodeValidationError):
            decode_environment_template(template=template)

    @pytest.mark.parametrize(
        "template,expected_class",
        [
            pytest.param(
                {
                    "specificationVersion": "environment-2023-09",
                    "environment": {
                        "name": "FooEnv",
                        "description": "A description",
                        "script": {
                            "actions": {"onEnter": {"command": "echo", "args": ["Hello", "World"]}}
                        },
                    },
                },
                EnvironmentTemplate,
                id="2023-09",
            ),
        ],
    )
    def test_success(
        self,
        template: dict[str, Any],
        expected_class: Union[Type[JobTemplate], Type[EnvironmentTemplate]],
    ) -> None:
        # WHEN
        result = decode_environment_template(template=template)

        # THEN
        assert isinstance(result, expected_class)


class MockExtensionName(str, Enum):
    """A mock enum with only SUPPORTED_NAME for testing."""

    SUPPORTED_NAME = "SUPPORTED_NAME"


class MockExtensionNameWithTwoNames(str, Enum):
    """A mock enum with only SUPPORTED_NAME for testing."""

    SUPPORTED_NAME = "SUPPORTED_NAME"
    ANOTHER_SUPPORTED_NAME = "ANOTHER_SUPPORTED_NAME"


@pytest.mark.parametrize(
    "template,template_type,decode_function",
    [
        pytest.param(
            {
                "name": "DemoJob",
                "specificationVersion": "jobtemplate-2023-09",
                "parameterDefinitions": [{"name": "Foo", "type": "FLOAT", "default": "12"}],
                "steps": [
                    {
                        "name": "DemoStep",
                        "script": {"actions": {"onRun": {"command": "echo"}}},
                    }
                ],
            },
            "JobTemplate",
            decode_job_template,
            id="job template",
        ),
        pytest.param(
            {
                "specificationVersion": "environment-2023-09",
                "environment": {
                    "name": "FooEnv",
                    "description": "A description",
                    "script": {"actions": {"onEnter": {"command": "echo"}}},
                },
            },
            "EnvironmentTemplate",
            decode_environment_template,
            id="environment template",
        ),
    ],
)
def test_template_extensions_list(template, template_type, decode_function) -> None:
    # Confirm the template doesn't include extensions yet and can be decoded
    assert "extensions" not in template
    decode_function(template=template)

    # When a known extension name is in the supported list, it's accepted
    template["extensions"] = ["TASK_CHUNKING"]
    decode_function(template=template, supported_extensions=["TASK_CHUNKING"])

    # If provided, the extensions list cannot be empty
    template["extensions"] = []
    with pytest.raises(ValueError) as excinfo:
        decode_function(template=template, supported_extensions=["TASK_CHUNKING"])
    assert "if provided, must be a non-empty list" in str(excinfo.value)

    # Extension not in supported_extensions is rejected
    template["extensions"] = ["TASK_CHUNKING"]
    with pytest.raises(ValueError) as excinfo:
        decode_function(template=template)
    assert "Unsupported extension names: TASK_CHUNKING" in str(excinfo.value)

    # Extension names cannot be repeated
    template["extensions"] = ["TASK_CHUNKING", "TASK_CHUNKING"]
    with pytest.raises(ValueError) as excinfo:
        decode_function(template=template, supported_extensions=["TASK_CHUNKING"])
        assert "Duplicate values for extension name are not allowed." in str(excinfo.value)

        # When the request list includes an unsupported extension name
        template["extensions"] = ["SUPPORTED_NAME"]
        with pytest.raises(ValueError) as excinfo:
            decode_function(template=template, supported_extensions=["UNSUPPORTED_NAME"])
        assert (
            f"1 validation errors for {template_type}\nextensions:\n\tUnsupported extension names: SUPPORTED_NAME"
            in str(excinfo.value)
        )

    # Unknown extension name is rejected even if in supported_extensions
    template["extensions"] = ["UNSUPPORTED_NAME"]
    with pytest.raises(ValueError) as excinfo:
        decode_function(template=template, supported_extensions=["UNSUPPORTED_NAME"])
    assert "Unsupported extension names: UNSUPPORTED_NAME" in str(excinfo.value)

    # Multiple known extensions can be enabled simultaneously
    template["extensions"] = ["TASK_CHUNKING", "EXPR"]
    decode_function(template=template, supported_extensions=["TASK_CHUNKING", "EXPR"])


class TestLetIdentifierLengthCap(object):
    """A ``let`` binding's ``<UserIdentifier>`` is capped at 512 characters
    (Template Schemas §3.6.1). Enforced by openjd-model 0.6.0 (openjd-rs#358);
    before that a 513-character name was accepted here. The v0 side has its own
    coverage in ``test/openjd/model_v0/v2023_09/test_let_bindings.py``; this is the
    v1 path, which had none.

    The cap is flat, not the §7.1 ``<Identifier>`` cap of 64 rising to 512 with
    ``FEATURE_BUNDLE_1``. The 512-character accept with ``EXPR`` alone is what makes
    the difference observable, and is why the fix upstream did not reuse
    ``EffectiveLimits::max_identifier_len``.
    """

    @staticmethod
    def _template(name: str, extensions: list[str]) -> dict[str, Any]:
        return {
            "specificationVersion": "jobtemplate-2023-09",
            "name": "T",
            "extensions": extensions,
            "steps": [
                {
                    "name": "Step1",
                    "let": [f"{name} = 42"],
                    "script": {"actions": {"onRun": {"command": "echo", "args": ["hi"]}}},
                }
            ],
        }

    @pytest.mark.parametrize(
        "extensions",
        [
            pytest.param(["EXPR"], id="EXPR only"),
            pytest.param(["EXPR", "FEATURE_BUNDLE_1"], id="with FEATURE_BUNDLE_1"),
        ],
    )
    def test_512_characters_is_accepted(self, extensions: list[str]) -> None:
        """Both extension sets accept the boundary. Without ``FEATURE_BUNDLE_1`` the
        §7.1 cap would be 64, so this is the case that pins the cap as flat."""
        template = self._template("a" * 512, extensions)
        assert decode_job_template(template=template, supported_extensions=extensions)

    @pytest.mark.parametrize(
        "extensions",
        [
            pytest.param(["EXPR"], id="EXPR only"),
            pytest.param(["EXPR", "FEATURE_BUNDLE_1"], id="with FEATURE_BUNDLE_1"),
        ],
    )
    def test_513_characters_is_rejected(self, extensions: list[str]) -> None:
        template = self._template("a" * 513, extensions)
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=template, supported_extensions=extensions)
        message = str(excinfo.value)
        assert "steps[0] -> let[0]" in message
        assert "exceeds 512 characters" in message

    def test_a_short_name_is_unaffected(self) -> None:
        """Control. 65 characters is over the §7.1 cap of 64 and under §3.6.1's, so it
        must be accepted -- a regression to the wrong constant would reject it."""
        template = self._template("a" * 65, ["EXPR"])
        assert decode_job_template(template=template, supported_extensions=["EXPR"])


class TestDecodeJobTemplateStr:
    """``decode_job_template_str`` wrapper: parses YAML or JSON
    directly, no intermediate dict. The wrapper lives on
    ``openjd.model._v1`` (re-exported); the underlying Rust function
    is in ``openjd._openjd_rs``."""

    _VALID_YAML = """
specificationVersion: jobtemplate-2023-09
name: SimpleJob
steps:
  - name: Step1
    script:
      actions:
        onRun:
          command: echo
          args: ["hello"]
"""
    _VALID_JSON = json.dumps(
        {
            "specificationVersion": "jobtemplate-2023-09",
            "name": "JsonJob",
            "steps": [
                {
                    "name": "Step1",
                    "script": {"actions": {"onRun": {"command": "echo", "args": ["hi"]}}},
                }
            ],
        }
    )

    def test_yaml_default(self) -> None:
        t = decode_job_template_str(self._VALID_YAML)
        assert isinstance(t, JobTemplate)
        assert t.name == "SimpleJob"

    def test_yaml_explicit(self) -> None:
        t = decode_job_template_str(self._VALID_YAML, DocumentType.YAML)
        assert t.name == "SimpleJob"

    def test_json_explicit(self) -> None:
        t = decode_job_template_str(self._VALID_JSON, DocumentType.JSON)
        assert t.name == "JsonJob"

    def test_json_via_yaml_default(self) -> None:
        # YAML is a JSON superset; JSON parses fine under the YAML
        # default. Pin that.
        t = decode_job_template_str(self._VALID_JSON)
        assert t.name == "JsonJob"

    def test_supported_extensions_forwarded(self) -> None:
        # Template requests EXPR; supported_extensions allowlist must
        # include it for decoding to succeed.
        with_ext = """
specificationVersion: jobtemplate-2023-09
name: ExprJob
extensions: ["EXPR"]
steps:
  - name: S
    script:
      actions:
        onRun: {command: echo, args: ["hi"]}
"""
        # Allowed.
        t = decode_job_template_str(with_ext, supported_extensions=["EXPR"])
        assert t.name == "ExprJob"
        # Rejected with empty allowlist.
        with pytest.raises(ModelValidationError, match="Unsupported extension"):
            decode_job_template_str(with_ext)

    def test_invalid_yaml_raises(self) -> None:
        with pytest.raises(DecodeValidationError):
            decode_job_template_str("specificationVersion: nope")

    @pytest.mark.parametrize("scalar", ["tRUE", "fALSE", "nULL"])
    def test_mixed_case_bool_and_null_spellings_are_strings(self, scalar: str) -> None:
        """YAML 1.2 Core reads only ``true``/``True``/``TRUE`` (and the same for
        ``false`` and ``null``) as booleans and null. With serde-saphyr 2.1,
        which Cargo.lock resolves since the move to openjd-model 0.15.0
        (openjd-rs adopted it in #487), other spellings are strings, as they
        are in the pure-Python reference. Before, with serde-saphyr 1.2,
        ``tRUE`` was a boolean and ``nULL`` was null."""
        t = decode_job_template_str(
            "specificationVersion: jobtemplate-2023-09\n"
            "name: T\n"
            "parameterDefinitions:\n"
            f"- {{name: P, type: STRING, default: {scalar}}}\n"
            "steps:\n"
            "- name: S\n"
            "  script: {actions: {onRun: {command: echo}}}\n"
        )
        assert t.parameter_definitions is not None
        assert t.parameter_definitions[0].default == scalar

    @pytest.mark.parametrize(
        "ptype, scalar, expected",
        [
            pytest.param("FLOAT", "!!float 1.5", 1.5, id="float"),
            pytest.param("INT", "!!int 3", 3, id="int"),
        ],
    )
    def test_a_core_tagged_scalar_decodes(self, ptype: str, scalar: str, expected: Any) -> None:
        """With serde-saphyr 2.1 a YAML 1.2 Core tag on a scalar is read as its
        type. Before, with serde-saphyr 1.2, the decode failed with
        ``cannot deserialize tagged scalar into string``."""
        t = decode_job_template_str(
            "specificationVersion: jobtemplate-2023-09\n"
            "name: T\n"
            "parameterDefinitions:\n"
            f"- {{name: P, type: {ptype}, default: {scalar}}}\n"
            "steps:\n"
            "- name: S\n"
            "  script: {actions: {onRun: {command: echo}}}\n"
        )
        assert t.parameter_definitions is not None
        assert t.parameter_definitions[0].default == expected


class TestDecodeEnvironmentTemplateStr:
    """``decode_environment_template_str`` wrapper: parses YAML or
    JSON directly. Mirrors ``decode_job_template_str`` for environment
    templates."""

    _VALID_YAML = """
specificationVersion: environment-2023-09
environment:
  name: PythonVenv
  script:
    actions:
      onEnter: {command: python, args: ["-m", "venv", ".venv"]}
      onExit:  {command: rm, args: ["-rf", ".venv"]}
"""
    _VALID_JSON = json.dumps(
        {
            "specificationVersion": "environment-2023-09",
            "environment": {
                "name": "Env1",
                "script": {"actions": {"onEnter": {"command": "echo", "args": ["enter"]}}},
            },
        }
    )

    def test_yaml_default(self) -> None:
        e = decode_environment_template_str(self._VALID_YAML)
        assert isinstance(e, EnvironmentTemplate)
        assert e.environment.name == "PythonVenv"

    def test_json_explicit(self) -> None:
        e = decode_environment_template_str(self._VALID_JSON, DocumentType.JSON)
        assert e.environment.name == "Env1"

    def test_invalid_yaml_raises(self) -> None:
        with pytest.raises(DecodeValidationError):
            decode_environment_template_str(": not a mapping")


class TestStepEnvironmentNameScope(object):
    """A Step Environment's ``name`` is scoped to the Step that defines it (Template
    Schemas §3 StepTemplate, §4 Environment): unique within that Step's list, and
    distinct from every Job Environment. Different Steps may reuse a name.

    openjd-model 0.7.1 (openjd-rs#381) relaxed an over-strict check that held every
    environment name in the template in one set, so the second Step to declare
    ``StepEnv`` was rejected. The v0 path always accepted this; this is the v1 path,
    which had no coverage.

    The error-text assertions below pin the v1 wording as it stands. It differs from
    v0 on purpose-of-record, not by design: v0 reports the step-vs-job rule as
    ``Name X must differ from the names of Environments defined at the root of the
    template.`` at ``step[i] -> stepEnvironments[j] -> name``, while v1 reports both
    the per-Step and the step-vs-job rule as ``duplicate environment name: 'X'`` at
    ``steps[i] -> stepEnvironments[j]``. Aligning the two is an openjd-rs concern;
    these assertions only guard against the relaxation dropping a rule.
    """

    @staticmethod
    def _environment(name: str) -> dict[str, Any]:
        return {
            "name": name,
            "script": {"actions": {"onEnter": {"command": "echo", "args": [name]}}},
        }

    @classmethod
    def _step(cls, name: str, environment_names: list[str]) -> dict[str, Any]:
        return {
            "name": name,
            "stepEnvironments": [cls._environment(n) for n in environment_names],
            "script": {"actions": {"onRun": {"command": "echo", "args": [name]}}},
        }

    @classmethod
    def _template(cls, steps: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "specificationVersion": "jobtemplate-2023-09",
            "name": "T",
            "jobEnvironments": [cls._environment("JobEnv")],
            "steps": steps,
        }

    def test_same_name_across_steps_is_accepted(self) -> None:
        """Four Steps each declare ``StepEnv``. Only one Step's environments are ever
        active in a Session, so these names never collide."""
        template = self._template([self._step(f"Step{i}", ["StepEnv"]) for i in range(4)])
        job_template = decode_job_template(template=template, supported_extensions=[])
        names = [[e.name for e in (s.step_environments or [])] for s in job_template.steps]
        assert names == [["StepEnv"]] * 4

    def test_duplicate_within_one_step_is_rejected(self) -> None:
        """Control for §3 rule 1: the per-Step uniqueness check must survive the relaxation."""
        template = self._template(
            [self._step("Step0", ["StepEnv"]), self._step("Step1", ["StepEnv", "StepEnv"])]
        )
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=template, supported_extensions=[])
        message = str(excinfo.value)
        assert "steps[1] -> stepEnvironments[1]" in message
        assert "duplicate environment name: 'StepEnv'" in message

    def test_step_env_named_like_job_env_is_rejected(self) -> None:
        """Control for §3 rule 2: a Step Environment may not reuse a Job Environment name."""
        template = self._template(
            [self._step("Step0", ["StepEnv"]), self._step("Step1", ["JobEnv"])]
        )
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=template, supported_extensions=[])
        message = str(excinfo.value)
        assert "steps[1] -> stepEnvironments[0]" in message
        assert "duplicate environment name: 'JobEnv'" in message

    def test_duplicate_job_env_names_is_rejected(self) -> None:
        """Control for §4 uniqueness within ``jobEnvironments``. The relaxation split one
        template-wide set into a job set plus a per-Step set; this pins the job set."""
        template = self._template([self._step("Step0", ["StepEnv"])])
        template["jobEnvironments"] = [self._environment("JobEnv"), self._environment("JobEnv")]
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=template, supported_extensions=[])
        message = str(excinfo.value)
        assert "jobEnvironments[1]" in message
        assert "duplicate environment name: 'JobEnv'" in message

    def test_max_env_count_counts_repeated_names_separately(self) -> None:
        """``max_env_count`` bounds the number of environments, not the number of distinct
        names. Four Steps each declaring ``StepEnv`` plus ``JobEnv`` is 5 environments
        under 2 names, so a limit of 4 must reject; counting distinct names would not."""
        template = self._template([self._step(f"Step{i}", ["StepEnv"]) for i in range(4)])
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(
                template=template,
                supported_extensions=[],
                caller_limits=CallerLimits(max_env_count=4),
            )
        assert "total environments (5) exceeds caller limit of 4" in str(excinfo.value)


def _one_step_template(**overrides: Any) -> dict[str, Any]:
    """Minimal 2023-09 job template with one echo step; ``overrides`` replace
    top-level fields."""
    template: dict[str, Any] = {
        "specificationVersion": "jobtemplate-2023-09",
        "name": "T",
        "steps": [{"name": "S", "script": {"actions": {"onRun": {"command": "echo"}}}}],
    }
    template.update(overrides)
    return template


class TestEmbeddedFileFilenameIsASinglePathComponent(object):
    """openjd-sessions joins an embedded file's ``filename`` to the session
    directory, so openjd-model requires it to be a plain single path component.
    Template Schemas §6.1.1 only says "characters allowed in filenames on the host
    operating system", so this is the implementation's rule, not a conformance one.
    openjd-model 0.8.0 (openjd-rs#359) rejects ``.``, ``..`` and a null byte; 0.7.1
    only rejected ``/`` and ``\\``. The v0 reference accepts all three, so this pins
    a v1 behaviour v0 does not share.
    """

    @staticmethod
    def _template(filename: str) -> dict[str, Any]:
        return _one_step_template(
            steps=[
                {
                    "name": "S",
                    "script": {
                        "actions": {"onRun": {"command": "echo"}},
                        "embeddedFiles": [
                            {"name": "F", "type": "TEXT", "filename": filename, "data": "x"}
                        ],
                    },
                }
            ]
        )

    @pytest.mark.parametrize(
        "filename, detail",
        [
            pytest.param(".", "must not be '.'.", id="dot"),
            pytest.param("..", "must not be '..'.", id="dot-dot"),
            pytest.param("a\x00b", "must not contain null characters.", id="null byte"),
        ],
    )
    def test_unsafe_filename_is_rejected(self, filename: str, detail: str) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=self._template(filename))
        message = str(excinfo.value)
        assert "steps[0] -> script -> embeddedFiles[0] -> filename" in message
        assert detail in message

    def test_plain_filename_is_accepted(self) -> None:
        """Control: a dotted basename is still a single component."""
        assert decode_job_template(template=self._template("scene.v2.ma"))


class TestResolvedValueConstraintsAtTemplateValidation(object):
    """Constraints the spec places on what a format string resolves to are
    checked at template validation when the value is statically knowable.
    openjd-model 0.8.0 (openjd-rs#383, follow-ups in #397). Each test says what
    0.7.1 did with the same template; two cases below are controls 0.7.1 already
    handled, kept so the checks they exercise cannot regress together.
    """

    def test_job_name_that_resolves_over_128_characters_is_rejected(self) -> None:
        """Template Schemas §1.1.1: the job name resolves to at most 128 characters.
        The expression has no free symbols, so the length is known at validation.
        0.7.1 accepted this template."""
        template = _one_step_template(extensions=["EXPR"], name="{{ 'x' * 129 }}")
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=template, supported_extensions=["EXPR"])
        message = str(excinfo.value)
        assert "name:" in message
        assert "resolves to at least 129 characters, exceeding the maximum of 128." in message

    def test_job_name_that_resolves_to_128_characters_is_accepted(self) -> None:
        """Boundary control."""
        template = _one_step_template(extensions=["EXPR"], name="{{ 'x' * 128 }}")
        assert decode_job_template(template=template, supported_extensions=["EXPR"])

    def test_control_character_in_a_literal_run_of_an_interpolated_name_is_rejected(
        self,
    ) -> None:
        """A literal run appears verbatim in every resolution, so a tab there is a
        certain §1.1.1 violation even though ``Param.S`` is unknown until job
        creation. 0.8.0 checks ``FormatString.literal_segments``; 0.7.1 also
        rejected this, by scanning the raw string, so this is a control."""
        template = _one_step_template(
            extensions=["EXPR"],
            name="a\t-{{ Param.S }}",
            parameterDefinitions=[{"name": "S", "type": "STRING"}],
        )
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=template, supported_extensions=["EXPR"])
        message = str(excinfo.value)
        assert "name:" in message
        assert "contains control characters." in message

    def test_interpolated_name_with_clean_literal_runs_is_accepted(self) -> None:
        """Control: what the expression resolves to is not this check's business."""
        template = _one_step_template(
            extensions=["EXPR"],
            name="a-{{ Param.S }}",
            parameterDefinitions=[{"name": "S", "type": "STRING"}],
        )
        assert decode_job_template(template=template, supported_extensions=["EXPR"])

    @staticmethod
    def _os_family_all_of(values: list[str]) -> dict[str, Any]:
        return _one_step_template(
            extensions=["EXPR"],
            parameterDefinitions=[{"name": "X", "type": "STRING"}],
            steps=[
                {
                    "name": "S",
                    "script": {"actions": {"onRun": {"command": "echo"}}},
                    "hostRequirements": {
                        "attributes": [{"name": "attr.worker.os.family", "allOf": values}]
                    },
                }
            ],
        )

    @pytest.mark.parametrize(
        "values",
        [
            pytest.param(["linux", "windows"], id="two literals"),
            pytest.param(["linux", "{{ Param.X }}-y"], id="literal and multi-segment"),
            pytest.param(["{{ Param.X }}-a", "{{ Param.X }}-b"], id="two multi-segment"),
        ],
    )
    def test_two_certain_allof_values_on_a_single_valued_attribute_are_rejected(
        self, values: list[str]
    ) -> None:
        """A host has one ``attr.worker.os.family`` (Template Schemas §3.3.2), so an
        ``allOf`` with two elements is unsatisfiable. An element is certain to be
        present when it is a literal or has more than one segment: a multi-segment
        format string always concatenates to one string (Expression Language §1.3.2).
        0.7.1 rejected all three shapes too; this is the control for the deferral
        test below."""
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(
                template=self._os_family_all_of(values), supported_extensions=["EXPR"]
            )
        message = str(excinfo.value)
        assert "steps[0] -> hostRequirements -> attributes[0] -> allOf" in message
        assert "single-valued attribute cannot have more than 1 element." in message

    def test_a_whole_field_expression_allof_element_is_deferred_to_job_creation(self) -> None:
        """Only a whole-field single-expression element can resolve to ``null`` and skip
        itself, so its contribution is unknowable at validation. 0.8.0 (openjd-rs#397)
        accepts the template here; 0.7.1 rejected it. Job creation re-checks the
        resolved count, so the constraint is deferred, not dropped."""
        template = self._os_family_all_of(["linux", "{{ Param.X }}"])
        assert decode_job_template(template=template, supported_extensions=["EXPR"])


class TestResolvedValueCapsAtTemplateValidation(object):
    """``max_resolved_arg_len`` and ``max_resolved_data_len`` cap the length of a
    resolved action ``command`` / argv entry (Template Schemas §5.1, §5.2) and of a
    resolved embedded-file ``data`` value (§6.1.2). The spec sets no maximum for
    either and defers to the operating system, so these are caller policy, not
    conformance rules. openjd-model 0.8.0 had no such fields — a caller could not
    express either cap — so every case here was accepted before the bump
    (openjd-rs#399).

    Validation checks the guaranteed lower bound of every possible resolution: a
    literal is exact, so it is rejected here, while a value that depends on a job
    parameter is only bounded by its literal runs and is deferred to job creation
    (see ``TestResolvedValueCapsAtJobCreation`` in ``test_create_job.py``).
    """

    @staticmethod
    def _template(action: dict[str, Any], embedded: Optional[list[dict[str, Any]]] = None) -> dict:
        script: dict[str, Any] = {"actions": {"onRun": action}}
        if embedded is not None:
            script["embeddedFiles"] = embedded
        return {
            "specificationVersion": "jobtemplate-2023-09",
            "name": "T",
            "steps": [{"name": "S", "script": script}],
        }

    def test_literal_command_over_cap_is_rejected(self) -> None:
        template = self._template({"command": "a" * 20})
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(
                template=template,
                supported_extensions=[],
                caller_limits=CallerLimits(max_resolved_arg_len=5),
            )
        message = str(excinfo.value)
        assert "steps[0] -> script -> actions -> onRun -> command" in message
        assert "is 20 characters, exceeding the maximum of 5" in message

    def test_literal_arg_over_cap_is_rejected(self) -> None:
        """The cap applies per argv entry, not to the ``args`` list as a whole."""
        template = self._template({"command": "echo", "args": ["b" * 20]})
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(
                template=template,
                supported_extensions=[],
                caller_limits=CallerLimits(max_resolved_arg_len=5),
            )
        message = str(excinfo.value)
        assert "steps[0] -> script -> actions -> onRun -> args[0]" in message
        assert "is 20 characters, exceeding the maximum of 5" in message

    def test_command_under_cap_is_accepted(self) -> None:
        """Negative control: the same template passes under a cap it fits."""
        template = self._template({"command": "a" * 20, "args": ["b" * 20]})
        assert decode_job_template(
            template=template,
            supported_extensions=[],
            caller_limits=CallerLimits(max_resolved_arg_len=100),
        )

    def test_a_command_over_1024_characters_decodes(self) -> None:
        """Since openjd-model 0.17.0 (openjd-rs#561) an action ``command`` has no
        length limit of its own, as in v0. Before, a 2000-character command was
        ``command:\\n\\texceeds 1024 characters.`` The caller cap still bounds it."""
        template = self._template({"command": "x" * 2000})
        assert decode_job_template(template=template, supported_extensions=[])
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(
                template=template,
                supported_extensions=[],
                caller_limits=CallerLimits(max_resolved_arg_len=1500),
            )
        assert str(excinfo.value) == (
            "1 validation error for JobTemplate\n"
            "steps[0] -> script -> actions -> onRun -> command:\n"
            "\tis 2000 characters, exceeding the maximum of 1500."
        )

    def test_no_cap_accepts_any_length(self) -> None:
        """Negative control: omitting the cap imposes no limit, which is the only
        behaviour 0.8.0 had."""
        assert decode_job_template(
            template=self._template({"command": "a" * 20}), supported_extensions=[]
        )

    def test_embedded_file_data_over_cap_is_rejected(self) -> None:
        template = self._template(
            {"command": "echo"},
            embedded=[{"name": "F", "type": "TEXT", "data": "d" * 20}],
        )
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(
                template=template,
                supported_extensions=[],
                caller_limits=CallerLimits(max_resolved_data_len=5),
            )
        message = str(excinfo.value)
        assert "steps[0] -> script -> embeddedFiles[0] -> data" in message
        assert "is 20 characters, exceeding the maximum of 5" in message

    def test_embedded_file_data_under_cap_is_accepted(self) -> None:
        """Negative control, and it also pins that the two caps are independent: a
        20-character ``data`` passes while ``max_resolved_arg_len`` is 5."""
        template = self._template(
            {"command": "echo"},
            embedded=[{"name": "F", "type": "TEXT", "data": "d" * 20}],
        )
        assert decode_job_template(
            template=template,
            supported_extensions=[],
            caller_limits=CallerLimits(max_resolved_arg_len=5, max_resolved_data_len=100),
        )


class TestEvaluationBudgetsAtTemplateValidation(object):
    """``max_eval_memory_bytes`` and ``max_eval_operations`` are the Expression
    Language spec's memory-bounded-evaluation budgets (§1.3.9, §1.3.10), applied per
    format-string expression. Both have spec-recommended defaults (100 MB, 10
    million) rather than limits, so lowering them is configuration. openjd-model
    0.8.0 exposed no way to lower either (openjd-rs#399); the expression below was
    accepted.
    """

    @staticmethod
    def _template(expression: str) -> dict[str, Any]:
        return {
            "specificationVersion": "jobtemplate-2023-09",
            "name": "T",
            "extensions": ["EXPR"],
            "steps": [
                {
                    "name": "S",
                    "script": {"actions": {"onRun": {"command": "echo", "args": [expression]}}},
                }
            ],
        }

    def test_memory_budget_rejects_a_large_value(self) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(
                template=self._template("{{ 'a' * 100000 }}"),
                supported_extensions=["EXPR"],
                caller_limits=CallerLimits(max_eval_memory_bytes=1024),
            )
        assert "memory usage (100136 bytes) exceeded limit (1024 bytes)" in str(excinfo.value)

    def test_operation_budget_rejects_a_long_evaluation(self) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(
                template=self._template("{{ 'a' * 100000 }}"),
                supported_extensions=["EXPR"],
                caller_limits=CallerLimits(max_eval_operations=5),
            )
        assert "operation count (392) exceeded limit (5)" in str(excinfo.value)

    def test_default_budgets_accept_it(self) -> None:
        """Negative control: the same expression is well within the spec-recommended
        defaults, so omitting the budgets accepts it."""
        assert decode_job_template(
            template=self._template("{{ 'a' * 100000 }}"), supported_extensions=["EXPR"]
        )


class TestEnvironmentTemplateCallerLimits(object):
    """``decode_environment_template`` gained a ``caller_limits`` argument with
    openjd-model 0.9.0 (openjd-rs#399); 0.8.0 took only the extension allowlist, and
    this package's docstrings said environment templates do not accept caller limits.
    The document-shape caps have no environment-template counterpart, but the
    resolved-value caps and evaluation budgets apply to its script the same way.
    """

    _TEMPLATE: dict[str, Any] = {
        "specificationVersion": "environment-2023-09",
        "environment": {
            "name": "E",
            "script": {"actions": {"onEnter": {"command": "e" * 20}}},
        },
    }

    def test_dict_entry_point_applies_the_cap(self) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            decode_environment_template(
                template=self._TEMPLATE,
                supported_extensions=[],
                caller_limits=CallerLimits(max_resolved_arg_len=5),
            )
        message = str(excinfo.value)
        assert "environment -> script -> actions -> onEnter -> command" in message
        assert "is 20 characters, exceeding the maximum of 5" in message

    def test_str_entry_point_applies_the_cap(self) -> None:
        document = json.dumps(self._TEMPLATE)
        with pytest.raises(ModelValidationError) as excinfo:
            decode_environment_template_str(
                document,
                DocumentType.JSON,
                supported_extensions=[],
                caller_limits=CallerLimits(max_resolved_arg_len=5),
            )
        assert "is 20 characters, exceeding the maximum of 5" in str(excinfo.value)

    def test_cap_that_fits_is_accepted(self) -> None:
        """Negative control on both entry points."""
        assert decode_environment_template(
            template=self._TEMPLATE,
            supported_extensions=[],
            caller_limits=CallerLimits(max_resolved_arg_len=100),
        )
        assert decode_environment_template_str(
            json.dumps(self._TEMPLATE), DocumentType.JSON, supported_extensions=[]
        )


class TestMaxTemplateSizeReachesTheParser(object):
    """``max_template_size`` is checked in one place only: the document-string parse
    in ``openjd_model::template::parse::document_string_to_object``, against the
    byte length before parsing.

    This binding's ``parse_string`` helper passed ``CallerLimits::default()`` there,
    so the field was inert on both ``*_str`` entry points even though they accept it
    — a caller asking for a 10-byte ceiling got no ceiling. Found while documenting
    the field, and fixed by passing the caller's own limits. The dict entry points
    are handed an already-parsed mapping and have no document string to measure, so
    they are unaffected either way.
    """

    _JOB = (
        "specificationVersion: jobtemplate-2023-09\n"
        "name: T\n"
        "steps:\n"
        "  - name: S\n"
        "    script:\n"
        "      actions:\n"
        "        onRun:\n"
        "          command: echo\n"
    )
    _ENV = (
        "specificationVersion: environment-2023-09\n"
        "environment:\n"
        "  name: E\n"
        "  script:\n"
        "    actions:\n"
        "      onEnter:\n"
        "        command: echo\n"
    )

    def test_job_template_str_over_the_limit_is_rejected(self) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template_str(
                self._JOB,
                supported_extensions=[],
                caller_limits=CallerLimits(max_template_size=10),
            )
        assert f"Template document size ({len(self._JOB)} bytes) exceeds caller limit of 10" in str(
            excinfo.value
        )

    def test_environment_template_str_over_the_limit_is_rejected(self) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            decode_environment_template_str(
                self._ENV,
                supported_extensions=[],
                caller_limits=CallerLimits(max_template_size=10),
            )
        assert f"Template document size ({len(self._ENV)} bytes) exceeds caller limit of 10" in str(
            excinfo.value
        )

    def test_a_limit_the_document_fits_is_accepted(self) -> None:
        """Negative control: the check is a ceiling, not a rejection of the field."""
        assert decode_job_template_str(
            self._JOB,
            supported_extensions=[],
            caller_limits=CallerLimits(max_template_size=len(self._JOB)),
        )
        assert decode_environment_template_str(
            self._ENV,
            supported_extensions=[],
            caller_limits=CallerLimits(max_template_size=len(self._ENV)),
        )

    def test_the_dict_entry_points_have_nothing_to_measure(self) -> None:
        """The same limit on a dict entry point is inert by construction — there is no
        document string — so the template is accepted. Pins the asymmetry the
        docstrings now state, so a future change that starts re-encoding the dict to
        measure it has to update both."""
        template = {
            "specificationVersion": "jobtemplate-2023-09",
            "name": "T",
            "steps": [{"name": "S", "script": {"actions": {"onRun": {"command": "echo"}}}}],
        }
        assert decode_job_template(
            template=template,
            supported_extensions=[],
            caller_limits=CallerLimits(max_template_size=10),
        )


class TestFormatStringCapabilityNames:
    """A host requirement capability ``name`` is ``@fmtstring`` as of openjd-model
    0.10.0 (openjd-rs#409, tracking openjd-specifications#189). On 0.9.0 every case
    below that decodes now was rejected with
    ``name '{{Param.Attr}}' does not match capability name pattern.`` — the pattern
    was applied to the raw template text.

    Template validation checks a name whose value it already knows: a literal, or a
    format string that is fully static. A name that depends on a job parameter is
    validated as a format string (symbol availability, the 100-character lower
    bound) and has its capability-name constraints checked at job creation instead;
    see ``test_create_job.py::TestFormatStringCapabilityNamesAtJobCreation``.
    """

    _PARAMS = [{"name": "Attr", "type": "STRING"}]

    @staticmethod
    def _template(
        host_requirements: dict[str, Any],
        *,
        parameter_definitions: Optional[list[dict[str, Any]]] = None,
    ) -> dict[str, Any]:
        template: dict[str, Any] = {
            "specificationVersion": "jobtemplate-2023-09",
            "name": "T",
            "steps": [
                {
                    "name": "S",
                    "hostRequirements": host_requirements,
                    "script": {"actions": {"onRun": {"command": "echo"}}},
                }
            ],
        }
        if parameter_definitions is not None:
            template["parameterDefinitions"] = parameter_definitions
        return template

    @pytest.mark.parametrize(
        "host_requirements,expected",
        [
            pytest.param(
                {"amounts": [{"name": "{{Param.Attr}}", "min": "1"}]},
                "{{Param.Attr}}",
                id="amount name",
            ),
            pytest.param(
                {"attributes": [{"name": "{{Param.Attr}}", "anyOf": ["linux"]}]},
                "{{Param.Attr}}",
                id="attribute name",
            ),
        ],
    )
    def test_a_parameter_dependent_name_decodes(
        self, host_requirements: dict[str, Any], expected: str
    ) -> None:
        """The name reaches the decoded template as a ``FormatString`` carrying the raw
        text, matching its ``min`` / ``max`` / ``anyOf`` / ``allOf`` siblings. On 0.9.0
        it was a ``str``."""
        decoded = decode_job_template(
            template=self._template(host_requirements, parameter_definitions=self._PARAMS)
        )
        requirements = decoded.steps[0].host_requirements
        assert requirements is not None
        entries = (
            requirements.amounts if "amounts" in host_requirements else requirements.attributes
        )
        assert entries is not None
        assert entries[0].name.raw() == expected

    @pytest.mark.parametrize(
        "name,expected_message",
        [
            pytest.param(
                "bogus.name",
                "name 'bogus.name' does not match capability name pattern.",
                id="literal, unchanged from 0.9.0",
            ),
            pytest.param(
                "{{ 'bogus.static' }}",
                "name 'bogus.static' does not match capability name pattern.",
                id="fully static, checked on the resolved text",
            ),
            pytest.param(
                "{{ 'amount.worker.made_up' }}",
                "reserved",
                id="fully static, reserved scope",
            ),
        ],
    )
    def test_a_name_whose_value_is_known_is_checked_at_validation(
        self, name: str, expected_message: str
    ) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=self._template({"amounts": [{"name": name, "min": "1"}]}))
        assert expected_message in str(excinfo.value)

    def test_an_undefined_parameter_in_a_name_is_reported_as_an_expression_error(self) -> None:
        """0.9.0 reported this as a capability-name pattern violation, because it never
        parsed the name. It is now an expression error naming the symbol."""
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(
                template=self._template({"amounts": [{"name": "{{Param.Nope}}", "min": "1"}]})
            )
        message = str(excinfo.value)
        assert "Undefined variable: 'Param.Nope'" in message
        assert "amounts[0] -> name" in message


class TestFormatStringCapabilityNameChecksAtValidation:
    """The checks openjd-rs#409 added at template validation for a capability name
    whose value is fully known. None existed on 0.9.0: the pattern was applied to the
    raw text and nothing else about a format-string name was examined.

    Companion to ``TestFormatStringCapabilityNames`` above, which covers the decode
    acceptance and the pattern check, and to
    ``test_create_job.py::TestFormatStringCapabilityNamesAtJobCreation``, which covers
    the same rules on a resolved name.
    """

    @staticmethod
    def _step(host_requirements: dict[str, Any], **extras: Any) -> dict[str, Any]:
        step: dict[str, Any] = {
            "name": "S",
            "hostRequirements": host_requirements,
            "script": {"actions": {"onRun": {"command": "echo"}}},
        }
        step.update(extras)
        return step

    @classmethod
    def _decode(
        cls,
        host_requirements: dict[str, Any],
        *,
        parameter_definitions: Optional[list[dict[str, Any]]] = None,
        extensions: Optional[list[str]] = None,
        **step_extras: Any,
    ) -> Any:
        template: dict[str, Any] = {
            "specificationVersion": "jobtemplate-2023-09",
            "name": "T",
            "steps": [cls._step(host_requirements, **step_extras)],
        }
        if parameter_definitions is not None:
            template["parameterDefinitions"] = parameter_definitions
        if extensions is not None:
            template["extensions"] = extensions
        return decode_job_template(
            template=template, supported_extensions=extensions if extensions else []
        )

    @pytest.mark.parametrize(
        "name,expected_message",
        [
            pytest.param(
                "{{ '' }}",
                "name '' does not match capability name pattern.",
                id="empty",
            ),
            pytest.param(
                "{{ 'amount.custom.' + 'a' * 87 }}",
                "exceeds 100 characters.",
                id="101 characters",
            ),
        ],
    )
    def test_a_fully_static_name_is_length_and_pattern_checked(
        self, name: str, expected_message: str
    ) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            self._decode({"amounts": [{"name": name, "min": "1"}]})
        assert expected_message in str(excinfo.value)

    def test_a_name_built_only_from_let_bindings_with_literal_values_is_static(self) -> None:
        """A ``let`` binding with a literal value makes the name fully known, so it is
        checked at validation rather than deferred. This one is valid, so it decodes and
        keeps its raw text."""
        decoded = self._decode(
            {"amounts": [{"name": "{{ n }}", "min": "1"}]},
            extensions=["EXPR"],
            let=["n = 'amount.custom.x'"],
        )
        requirements = decoded.steps[0].host_requirements
        assert requirements is not None
        amounts = requirements.amounts
        assert amounts is not None
        assert amounts[0].name.raw() == "{{ n }}"

    def test_a_partly_static_name_gets_a_length_lower_bound(self) -> None:
        """The literal runs of a name give a guaranteed minimum resolved length, so a
        name that cannot possibly fit in 100 characters is rejected before its
        parameter is bound. A distinct message from the exact-length one above."""
        with pytest.raises(ModelValidationError) as excinfo:
            self._decode(
                {"amounts": [{"name": "amount.custom." + "a" * 95 + "{{Param.Attr}}", "min": "1"}]},
                parameter_definitions=[{"name": "Attr", "type": "STRING"}],
            )
        assert "resolves to at least 109 characters, exceeding the maximum of 100." in str(
            excinfo.value
        )

    def test_a_static_name_duplicating_a_literal_sibling_is_rejected(self) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            self._decode(
                {
                    "amounts": [
                        {"name": "amount.custom.x", "min": "1"},
                        {"name": "{{ 'amount.custom.x' }}", "min": "1"},
                    ]
                }
            )
        assert "duplicate amount name 'amount.custom.x'." in str(excinfo.value)

    def test_a_duplicate_is_reported_once(self) -> None:
        """Uniqueness is now checked in a pass that also sees literal names, so a
        literal duplicate must not be reported by both the old and the new check."""
        with pytest.raises(ModelValidationError) as excinfo:
            self._decode(
                {
                    "amounts": [
                        {"name": "amount.custom.x", "min": "1"},
                        {"name": "amount.custom.x", "min": "1"},
                    ]
                }
            )
        assert "1 validation error for JobTemplate" in str(excinfo.value)

    @pytest.mark.parametrize(
        "entry,expected_message",
        [
            pytest.param(
                {"name": "{{ 'attr.worker.os.family' }}", "anyOf": ["plan9"]},
                "value 'plan9' is not valid for attr.worker.os.family.",
                id="standard-capability value",
            ),
            pytest.param(
                {"name": "{{ 'attr.worker.os.family' }}", "allOf": ["linux", "macos"]},
                "single-valued attribute cannot have more than 1 element.",
                id="single-valued allOf",
            ),
        ],
    )
    def test_a_static_standard_attribute_name_drives_its_value_checks(
        self, entry: dict[str, Any], expected_message: str
    ) -> None:
        """Resolving the name is what identifies the capability as standard, so the
        value rules attach to the resolved name, not the raw text."""
        with pytest.raises(ModelValidationError) as excinfo:
            self._decode({"attributes": [entry]})
        assert expected_message in str(excinfo.value)

    def test_a_name_using_a_symbol_unavailable_at_job_creation_is_rejected(self) -> None:
        """A name is resolved at job creation, where task parameters are not yet bound,
        so ``Task.Param.*`` is not in scope for it however valid it is elsewhere in the
        step."""
        with pytest.raises(ModelValidationError) as excinfo:
            self._decode(
                {"amounts": [{"name": "{{Task.Param.F}}", "min": "1"}]},
                parameterSpace={
                    "taskParameterDefinitions": [{"name": "F", "type": "STRING", "range": ["a"]}]
                },
            )
        assert "Undefined variable: 'Task.Param.F'" in str(excinfo.value)

    def test_a_parameter_dependent_duplicate_is_deferred_not_rejected(self) -> None:
        """Negative control for the uniqueness check, and the deferral it rests on: two
        names that *may* collide once resolved must still decode, because validation
        cannot know. ``test_create_job.py`` pins that the collision is caught there."""
        assert self._decode(
            {
                "amounts": [
                    {"name": "amount.custom.x", "min": "1"},
                    {"name": "{{Param.Attr}}", "min": "1"},
                ]
            },
            parameter_definitions=[{"name": "Attr", "type": "STRING"}],
        )


_FB1 = ["FEATURE_BUNDLE_1"]
_FB1_EXPR = ["EXPR", "FEATURE_BUNDLE_1"]
_PARAM_N = [{"name": "N", "type": "INT", "default": 1}]


def _undefined(path: str, span: str, name: str) -> str:
    """One undefined-variable diagnostic, with the caret line the binding renders."""
    dot = name.rindex(".")
    caret = "~" * (dot + 1) + "^" + "~" * (len(name) - dot - 2)
    return (
        f"{path}:\n\tFailed to parse interpolation expression at {span}. "
        f"Undefined variable: '{name}'.\n  {name}\n  {caret}"
    )


class TestSimpleActionValidation:
    """openjd-model 0.11.0 (openjd-rs#419) validates a ``bash`` / ``python`` / ``cmd`` /
    ``powershell`` / ``node`` step at decode, through the same checks as the
    ``StepScript`` it desugars to, and reports errors at the authored path
    (``steps[0] -> bash -> args[1]``) rather than the desugared one.

    On 0.10.0 most rejections here decoded successfully and surfaced only at
    ``create_job``, at the desugared path ``steps[0] -> script -> ...`` with argument
    indices shifted by the synthesized script-file argument. Empty ``script``,
    ``args: []``, ``timeout: 0``, ``let`` or a complex expression without EXPR, control
    characters, and undefined variables in ``timeout`` / ``cancelation`` were never
    rejected. ``let`` duplicates and comprehension shadowing were rejected at
    ``steps[0][2]`` / ``steps[0]``, two simple actions with one error rather than three,
    and a non-ASCII step name raised ``PanicException`` at decode. Sugar beside
    ``script`` is the one case 0.10.0 already reported identically.

    Expectations are copied from upstream ``tests/test_simple_action_validation.rs``.
    v0 (``openjd.model.decode_job_template``) rejects every rejected case here too, and
    at the same field path in all but six; it words every message differently.
    """

    @staticmethod
    def _template(
        steps: list[dict[str, Any]],
        extensions: list[str],
        params: Optional[list[dict[str, Any]]] = None,
    ) -> dict[str, Any]:
        template: dict[str, Any] = {
            "specificationVersion": "jobtemplate-2023-09",
            "extensions": extensions,
            "name": "Test",
            "steps": steps,
        }
        if params:
            template["parameterDefinitions"] = params
        return template

    @pytest.mark.parametrize(
        "step,extensions,params,expected",
        [
            pytest.param(
                {"bash": {"script": "echo {{Param.Nope}}"}},
                _FB1,
                None,
                _undefined("steps[0] -> bash -> script", "[5, 19]", "Param.Nope"),
                id="script undefined variable",
            ),
            pytest.param(
                {"bash": {"script": "echo", "args": ["ok", "{{Param.Nope}}"]}},
                _FB1,
                None,
                _undefined("steps[0] -> bash -> args[1]", "[0, 14]", "Param.Nope"),
                id="bash args[1] not shifted by the synthesized file argument",
            ),
            pytest.param(
                {"cmd": {"script": "echo", "args": ["{{Param.Nope}}"]}},
                _FB1,
                None,
                _undefined("steps[0] -> cmd -> args[0]", "[0, 14]", "Param.Nope"),
                id="cmd args[0]",
            ),
            pytest.param(
                {"powershell": {"script": "echo", "args": ["{{Param.Nope}}"]}},
                _FB1,
                None,
                _undefined("steps[0] -> powershell -> args[0]", "[0, 14]", "Param.Nope"),
                id="powershell args[0] not shifted by its two synthesized arguments",
            ),
            pytest.param(
                {"node": {"script": "x", "args": ["a", "b", "{{Param.Nope}}"]}},
                _FB1,
                None,
                _undefined("steps[0] -> node -> args[2]", "[0, 14]", "Param.Nope"),
                id="node args[2]",
            ),
            pytest.param(
                {
                    "python": {
                        "script": "print(1)",
                        "timeout": "{{Param.T}}",
                        "cancelation": {
                            "mode": "NOTIFY_THEN_TERMINATE",
                            "notifyPeriodInSeconds": "{{Param.N}}",
                        },
                    }
                },
                _FB1,
                None,
                "2 validation errors for JobTemplate\n"
                + _undefined("steps[0] -> python -> timeout", "[0, 11]", "Param.T")
                + "\n"
                + _undefined("steps[0] -> python -> cancelation", "[0, 11]", "Param.N"),
                id="timeout and notifyPeriodInSeconds",
            ),
            pytest.param(
                {"node": {"script": "x", "timeout": "{{Session.WorkingDirectory}}"}},
                _FB1,
                None,
                _undefined("steps[0] -> node -> timeout", "[0, 28]", "Session.WorkingDirectory"),
                id="timeout cannot see session scope",
            ),
            pytest.param(
                {"bash": {"let": ["x = 1"], "script": "echo"}},
                _FB1,
                None,
                "steps[0] -> bash -> let:\n\t'let' requires the EXPR extension.",
                id="let without EXPR",
            ),
            pytest.param(
                {"bash": {"let": ["x = 1", "y = 2", "x = 3"], "script": "echo"}},
                _FB1_EXPR,
                None,
                "steps[0] -> bash -> let[2]:\n\tduplicate name 'x'.",
                id="duplicate let name",
            ),
            pytest.param(
                {
                    "bash": {
                        "let": ["x = 1"],
                        "script": "echo {{ [x for x in [1, 2]] }}",
                        "args": ["{{ [x for x in [1, 2]] }}"],
                    }
                },
                _FB1_EXPR,
                None,
                "2 validation errors for JobTemplate\n"
                "steps[0] -> bash -> args[0]:\n\tList comprehension variable 'x' shadows a let binding\n"
                "steps[0] -> bash -> script:\n\tList comprehension variable 'x' shadows a let binding",
                id="comprehension shadows let",
            ),
            pytest.param(
                {"bash": {"script": "echo", "args": ["{{Param.N + 1}}"]}},
                _FB1,
                _PARAM_N,
                "steps[0] -> bash -> args[0]:\n\tcomplex expressions require the EXPR extension.",
                id="complex expression without EXPR",
            ),
            pytest.param(
                {"python": {"script": "x", "args": ["{{Task.File.Other}}"]}},
                _FB1,
                None,
                "2 validation errors for JobTemplate\n"
                "steps[0] -> python:\n\treferences undefined embedded file 'Other'.\n"
                + _undefined("steps[0] -> python -> args[0]", "[0, 19]", "Task.File.Other"),
                id="undefined embedded file",
            ),
            pytest.param(
                {"script": {"actions": {"onRun": {"command": "echo"}}}, "node": {"script": "x"}},
                _FB1,
                None,
                "steps[0] -> node:\n\tcannot have both 'node' and 'script'.",
                id="sugar and script together",
            ),
            pytest.param(
                {"bash": {"script": "{{Param.A}}"}, "python": {"script": "{{Param.B}}"}},
                _FB1,
                None,
                "3 validation errors for JobTemplate\n"
                "steps[0]:\n\tcannot have more than one simple action field.\n"
                + _undefined("steps[0] -> python -> script", "[0, 11]", "Param.B")
                + "\n"
                + _undefined("steps[0] -> bash -> script", "[0, 11]", "Param.A"),
                id="two simple actions are each still validated",
            ),
            pytest.param(
                {"bash": {"script": ""}},
                _FB1,
                None,
                "steps[0] -> bash -> script:\n\tmust not be empty.",
                id="empty script",
            ),
            pytest.param(
                {"bash": {"script": "echo", "args": []}},
                _FB1,
                None,
                "steps[0] -> bash -> args:\n\tif provided, must not be empty.",
                id="empty args",
            ),
            pytest.param(
                {
                    "bash": {
                        "script": "echo",
                        "timeout": 0,
                        "cancelation": {
                            "mode": "NOTIFY_THEN_TERMINATE",
                            "notifyPeriodInSeconds": 700,
                        },
                    }
                },
                _FB1,
                None,
                "2 validation errors for JobTemplate\n"
                "steps[0] -> bash:\n\tnotifyPeriodInSeconds must not exceed 600.\n"
                "steps[0] -> bash:\n\ttimeout must be > 0.",
                id="timeout 0 and notify period 700",
            ),
            pytest.param(
                {"powershell": {"script": "echo", "args": ["fine", "bad\u0007"]}},
                _FB1,
                None,
                "steps[0] -> powershell -> args[1]:\n\tcontains control characters.",
                id="control character in an argument",
            ),
        ],
    )
    def test_rejected_at_the_authored_path(
        self,
        step: dict[str, Any],
        extensions: list[str],
        params: Optional[list[dict[str, Any]]],
        expected: str,
    ) -> None:
        template = self._template([{"name": "S", **step}], extensions, params)
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=template, supported_extensions=_FB1_EXPR)
        if not expected.startswith(("2 ", "3 ")):
            expected = "1 validation error for JobTemplate\n" + expected
        assert str(excinfo.value) == expected

    @pytest.mark.parametrize(
        "step,extensions,limits,expected",
        [
            pytest.param(
                {"bash": {"script": "A" * 500}},
                _FB1,
                CallerLimits(max_resolved_data_len=100),
                "steps[0] -> bash -> script:\n\tis 500 characters, exceeding the maximum of 100.",
                id="literal script over the data cap",
            ),
            pytest.param(
                {"bash": {"script": "{{Session.WorkingDirectory}}/{{ 'A' * 200 }}"}},
                _FB1_EXPR,
                CallerLimits(max_resolved_data_len=100),
                "steps[0] -> bash -> script:\n\t"
                "resolves to at least 201 characters, exceeding the maximum of 100.",
                id="script lower bound over the data cap",
            ),
            pytest.param(
                {"cmd": {"script": "echo", "args": ["short", "B" * 300]}},
                _FB1,
                CallerLimits(max_resolved_arg_len=100),
                "steps[0] -> cmd -> args[1]:\n\tis 300 characters, exceeding the maximum of 100.",
                id="literal argument over the arg cap",
            ),
        ],
    )
    def test_caller_limits_apply_at_the_authored_path(
        self,
        step: dict[str, Any],
        extensions: list[str],
        limits: CallerLimits,
        expected: str,
    ) -> None:
        """On 0.10.0 these decoded, and ``create_job`` reported them at
        ``steps[0] -> script -> embeddedFiles[0] -> data`` / ``... -> onRun -> args[3]``."""
        template = self._template([{"name": "S", **step}], extensions)
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(
                template=template, supported_extensions=_FB1_EXPR, caller_limits=limits
            )
        assert str(excinfo.value) == "1 validation error for JobTemplate\n" + expected

    def test_a_malformed_script_fails_to_parse(self) -> None:
        """The script is now a ``FormatString``, so unbalanced braces fail while parsing
        the document. On 0.10.0 the template decoded and ``create_job`` raised.
        Since openjd-model 0.18.0 (openjd-rs#634) the message names the field."""
        template = self._template([{"name": "S", "bash": {"script": "echo {{ "}}], _FB1)
        with pytest.raises(DecodeValidationError) as excinfo:
            decode_job_template(template=template, supported_extensions=_FB1_EXPR)
        assert str(excinfo.value) == (
            "'jobtemplate-2023-09' failed checks: steps[0] -> bash -> script: "
            "Failed to parse interpolation expression "
            "at [5, 8]. Reason: Braces mismatch.\n  echo {{ \n       ^~"
        )

    def test_well_formed_simple_actions_pass(self) -> None:
        """Control: every kind, with ``let``, args, timeout and cancelation in use."""
        steps = [
            {
                "name": "A",
                "bash": {
                    "let": ["x = Param.N * 2"],
                    "script": "echo {{x}} {{Session.WorkingDirectory}}",
                    "args": ["{{Param.N}}"],
                    "timeout": "{{Param.N}}",
                },
            },
            {"name": "B", "cmd": {"script": "echo %1", "args": ["{{Param.N}}"]}},
            {
                "name": "C",
                "powershell": {"script": "Write-Host $args", "args": ["-x", "{{Param.N}}"]},
            },
            {
                "name": "D",
                "python": {
                    "script": "print({{Param.N}})",
                    "cancelation": {
                        "mode": "NOTIFY_THEN_TERMINATE",
                        "notifyPeriodInSeconds": "{{Param.N}}",
                    },
                },
            },
            {"name": "E", "node": {"script": "console.log({{Param.N}})"}},
        ]
        decoded = decode_job_template(
            template=self._template(steps, _FB1_EXPR, _PARAM_N), supported_extensions=_FB1_EXPR
        )
        assert [s.name for s in decoded.steps] == ["A", "B", "C", "D", "E"]

    def test_sugar_may_reference_its_own_generated_file(self) -> None:
        """Control: ``Task.File.<sanitized step name>_script`` is defined for the sugar's
        own fields. v0 rejects all three references (pre-existing divergence)."""
        step = {
            "name": "My Step",
            "bash": {
                "let": ["here = Task.File.My_Step_script"],
                "script": "echo {{here}} {{Task.File.My_Step_script.name}}",
                "args": ["{{Task.File.My_Step_script}}"],
            },
        }
        decoded = decode_job_template(
            template=self._template([step], _FB1_EXPR), supported_extensions=_FB1_EXPR
        )
        assert decoded.steps[0].bash is not None

    def test_non_ascii_step_names_desugar(self) -> None:
        """The generated file name keeps ASCII alphanumerics only, so ``²x`` becomes
        ``_x_script`` and ``١`` becomes ``__script``. On 0.10.0 this raised
        ``PanicException`` at decode."""
        steps = [
            {"name": "²x", "bash": {"script": "echo"}},
            {"name": "a½", "python": {"script": "x"}},
            {"name": "١", "node": {"script": "x", "args": ["{{Task.File.__script}}"]}},
        ]
        decoded = decode_job_template(
            template=self._template(steps, _FB1), supported_extensions=_FB1_EXPR
        )
        assert [s.name for s in decoded.steps] == ["²x", "a½", "١"]

    def test_synthesized_file_argument_is_not_measured_against_the_arg_cap(self) -> None:
        """Control: ``powershell`` synthesizes ``-File {{Task.File.S_script}}``, longer
        than a 10-character arg cap. Only authored arguments are measured."""
        template = self._template([{"name": "S", "powershell": {"script": "echo"}}], _FB1)
        assert decode_job_template(
            template=template,
            supported_extensions=_FB1_EXPR,
            caller_limits=CallerLimits(max_resolved_arg_len=10),
        )


class TestComprehensionShadowingInStepScripts:
    """A list comprehension variable must not shadow a step script's ``let`` binding.
    openjd-model 0.11.0 (openjd-rs#419) extends the check from the action's ``command``
    and ``args`` to the script's authored ``embeddedFiles[].data``.

    On 0.10.0 the ``data`` case decoded; ``command`` and ``args`` were already rejected
    with the same text and are controls.

    v0 (``openjd.model.decode_job_template``) rejects all three at the same field path,
    with different wording, and accepts the control.
    """

    _SHADOW = "{{ [x for x in [1, 2]] }}"

    @staticmethod
    def _decode(script: dict[str, Any]) -> JobTemplate:
        template = {
            "specificationVersion": "jobtemplate-2023-09",
            "extensions": ["EXPR"],
            "name": "T",
            "steps": [{"name": "S", "script": {"let": ["x = 1"], **script}}],
        }
        return decode_job_template(template=template, supported_extensions=["EXPR"])

    @pytest.mark.parametrize(
        "script,path",
        [
            pytest.param(
                {
                    "embeddedFiles": [{"name": "F", "type": "TEXT", "data": _SHADOW}],
                    "actions": {"onRun": {"command": "echo"}},
                },
                "steps[0] -> script -> embeddedFiles[0] -> data",
                id="embedded file data",
            ),
            pytest.param(
                {"actions": {"onRun": {"command": _SHADOW}}},
                "steps[0] -> script -> actions -> onRun -> command",
                id="command",
            ),
            pytest.param(
                {"actions": {"onRun": {"command": "echo", "args": [_SHADOW]}}},
                "steps[0] -> script -> actions -> onRun -> args[0]",
                id="args",
            ),
        ],
    )
    def test_shadowing_a_let_binding_is_rejected(self, script: dict[str, Any], path: str) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            self._decode(script)
        assert str(excinfo.value) == (
            f"1 validation error for JobTemplate\n{path}:\n"
            "\tList comprehension variable 'x' shadows a let binding"
        )

    def test_a_comprehension_over_a_fresh_name_in_data_decodes(self) -> None:
        """Control: the check rejects only names a ``let`` binds."""
        decoded = self._decode(
            {
                "embeddedFiles": [
                    {"name": "F", "type": "TEXT", "data": "{{ [y for y in [1, 2]] }}"}
                ],
                "actions": {"onRun": {"command": "echo"}},
            }
        )
        assert decoded.steps[0].name == "S"


def _echo_step(on_run: Optional[dict[str, Any]] = None, **fields: Any) -> dict[str, Any]:
    """A step named ``S`` whose ``onRun`` is ``on_run`` (``echo a`` by default),
    with ``fields`` added to the step."""
    step: dict[str, Any] = {
        "name": "S",
        "script": {"actions": {"onRun": on_run or {"command": "echo", "args": ["a"]}}},
    }
    step.update(fields)
    return step


_FAILED_CHECKS = "'jobtemplate-2023-09' failed checks: "


class TestFormatStringFieldsRefuseNumbers:
    """Since openjd-model 0.17.0 (openjd-rs#633) a number or boolean in a field that
    takes a format string is a decode error, as it is in v0 (``String required``).
    Before, v1 converted it to text, so ``args: [5]`` decoded as ``"5"``. On
    openjd-model 0.16.0 every row here decoded except the host requirements, which
    changed exception class: an attribute value ``5`` was ``ModelValidationError
    ... value '5' contains invalid characters.``, and an amount or attribute
    ``name: 5`` was ``ModelValidationError ... name '5' does not match capability
    name pattern.``

    A STRING or PATH range list is located at its task parameter definition, not at
    the element, because that definition is read as a whole."""

    @pytest.mark.parametrize(
        "template, message",
        [
            pytest.param(
                _one_step_template(name=123),
                "name: invalid type: integer `123`, expected a string",
                id="job name integer",
            ),
            pytest.param(
                _one_step_template(name=True),
                "name: invalid type: boolean `true`, expected a string",
                id="job name boolean",
            ),
            pytest.param(
                _one_step_template(steps=[_echo_step({"command": "echo", "args": [5]})]),
                "steps[0] -> script -> actions -> onRun -> args[0]: "
                "invalid type: integer `5`, expected a string",
                id="args integer",
            ),
            pytest.param(
                _one_step_template(steps=[_echo_step({"command": "echo", "args": [1.5]})]),
                "steps[0] -> script -> actions -> onRun -> args[0]: "
                "invalid type: floating point `1.5`, expected a string",
                id="args float",
            ),
            pytest.param(
                _one_step_template(steps=[_echo_step({"command": 5})]),
                "steps[0] -> script -> actions -> onRun -> command: "
                "invalid type: integer `5`, expected a string",
                id="command",
            ),
            pytest.param(
                _one_step_template(jobEnvironments=[{"name": "E", "variables": {"K": True}}]),
                "jobEnvironments[0] -> variables -> K: "
                "invalid type: boolean `true`, expected a string",
                id="environment variable",
            ),
            pytest.param(
                _one_step_template(
                    steps=[
                        {
                            "name": "S",
                            "script": {
                                "actions": {"onRun": {"command": "echo"}},
                                "embeddedFiles": [{"name": "f", "type": "TEXT", "data": 5}],
                            },
                        }
                    ]
                ),
                "steps[0] -> script -> embeddedFiles[0] -> data: "
                "invalid type: integer `5`, expected a string",
                id="embedded file data",
            ),
            pytest.param(
                _one_step_template(
                    steps=[
                        _echo_step(
                            parameterSpace={
                                "taskParameterDefinitions": [
                                    {"name": "P", "type": "STRING", "range": [1, 2]}
                                ]
                            }
                        )
                    ]
                ),
                "steps[0] -> parameterSpace -> taskParameterDefinitions[0]: "
                "invalid type: integer `1`, expected a string",
                id="STRING range element",
            ),
            pytest.param(
                _one_step_template(
                    steps=[
                        _echo_step(
                            hostRequirements={
                                "attributes": [{"name": "attr.custom.x", "anyOf": [5]}]
                            }
                        )
                    ]
                ),
                "steps[0] -> hostRequirements -> attributes[0] -> anyOf[0]: "
                "invalid type: integer `5`, expected a string",
                id="attribute value",
            ),
            pytest.param(
                _one_step_template(
                    steps=[
                        _echo_step(hostRequirements={"attributes": [{"name": 5, "anyOf": ["a"]}]})
                    ]
                ),
                "steps[0] -> hostRequirements -> attributes[0] -> name: "
                "invalid type: integer `5`, expected a string",
                id="attribute name",
            ),
            pytest.param(
                _one_step_template(
                    steps=[_echo_step(hostRequirements={"amounts": [{"name": 5, "min": 1}]})]
                ),
                "steps[0] -> hostRequirements -> amounts[0] -> name: "
                "invalid type: integer `5`, expected a string",
                id="amount name",
            ),
            pytest.param(
                _one_step_template(
                    extensions=["FEATURE_BUNDLE_1"],
                    steps=[{"name": "S", "bash": {"script": 5}}],
                ),
                "steps[0] -> bash -> script: invalid type: integer `5`, expected a string",
                id="SimpleAction script",
            ),
        ],
    )
    def test_a_number_or_boolean_is_refused(self, template: dict[str, Any], message: str) -> None:
        with pytest.raises(DecodeValidationError) as excinfo:
            decode_job_template(template=template, supported_extensions=["FEATURE_BUNDLE_1"])
        assert str(excinfo.value) == _FAILED_CHECKS + message

    def test_an_environment_template_variable_is_refused(self) -> None:
        with pytest.raises(DecodeValidationError) as excinfo:
            decode_environment_template(
                template={
                    "specificationVersion": "environment-2023-09",
                    "environment": {"name": "E", "variables": {"K": 5}},
                }
            )
        assert str(excinfo.value) == (
            "'environment-2023-09' failed checks: environment -> variables -> K: "
            "invalid type: integer `5`, expected a string"
        )

    @pytest.mark.parametrize(
        "step",
        [
            pytest.param(_echo_step({"command": "echo", "timeout": 5}), id="timeout"),
            pytest.param(
                _echo_step(hostRequirements={"amounts": [{"name": "amount.custom.x", "min": 1}]}),
                id="amount min",
            ),
        ],
    )
    def test_control_numeric_fields_still_take_numbers(self, step: dict[str, Any]) -> None:
        assert decode_job_template(template=_one_step_template(steps=[step]))


class TestYamlCoreSchemaInFormatStringFields:
    """``decode_job_template_str`` reads YAML with the YAML 1.2 Core schema, and v0
    reads it as YAML 1.1. With openjd-model 0.17.0 (openjd-rs#633) refusing numbers in
    format-string fields, ``1e3`` and ``0o17`` are numbers here and refused, where v0
    keeps them as the strings ``"1e3"`` and ``"0o17"``. Before, v1 converted them to
    ``"1000"`` and ``"15"``. In the other direction, ``yes``, ``.inf``, a timestamp
    and a base-60 integer are strings here and ``String required`` in v0, before and
    after."""

    @staticmethod
    def _args(value: str) -> str:
        return (
            "specificationVersion: jobtemplate-2023-09\n"
            "name: J\n"
            "steps:\n"
            "- name: S\n"
            "  script:\n"
            "    actions:\n"
            "      onRun:\n"
            "        command: echo\n"
            f"        args: [{value}]\n"
        )

    @pytest.mark.parametrize(
        "value, message",
        [
            pytest.param("1e3", "invalid type: floating point `1000.0`, expected a string"),
            pytest.param("0o17", "invalid type: integer `15`, expected a string"),
            pytest.param("1_000", "invalid type: integer `1000`, expected a string"),
        ],
    )
    def test_a_yaml_1_2_number_is_refused(self, value: str, message: str) -> None:
        with pytest.raises(DecodeValidationError) as excinfo:
            decode_job_template_str(self._args(value))
        assert str(excinfo.value) == (
            _FAILED_CHECKS + "steps[0] -> script -> actions -> onRun -> args[0]: " + message
        )

    @pytest.mark.parametrize("value", ["yes", ".inf", "2001-12-14", "1:30"])
    def test_a_yaml_1_1_only_scalar_is_a_string(self, value: str) -> None:
        t = decode_job_template_str(self._args(value))
        assert t.steps[0].script is not None
        on_run = t.steps[0].script.actions.on_run
        assert on_run.args is not None
        assert [str(a) for a in on_run.args] == [value]


class TestComplexExpressionsNeedExprInEveryFormatString:
    """Since openjd-model 0.17.0 (openjd-rs#633), without EXPR every format-string
    interpolation must be a bare dotted name, in every field, as v0 requires. Before,
    only ``variables``, ``command``/``args`` and environment ``data`` were checked,
    so every row here decoded on openjd-model 0.16.0. A parenthesized name is
    complex too."""

    _P = [{"name": "P", "type": "STRING", "default": "x"}]
    _COMPLEX = "\n\tcomplex expressions require the EXPR extension."

    @pytest.mark.parametrize(
        "template, path",
        [
            pytest.param(
                _one_step_template(name="{{ Param.P + 'a' }}", parameterDefinitions=_P),
                "name:",
                id="job name operator",
            ),
            pytest.param(
                _one_step_template(name="J{{ (Param.P) }}", parameterDefinitions=_P),
                "name:",
                id="job name parenthesized",
            ),
            pytest.param(
                _one_step_template(
                    parameterDefinitions=_P,
                    steps=[
                        _echo_step(
                            parameterSpace={
                                "taskParameterDefinitions": [
                                    {
                                        "name": "T",
                                        "type": "STRING",
                                        "range": ["{{ Param.P.upper() }}"],
                                    }
                                ]
                            }
                        )
                    ],
                ),
                "steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> range[0]:",
                id="range element",
            ),
            pytest.param(
                _one_step_template(
                    parameterDefinitions=_P,
                    steps=[
                        _echo_step(
                            hostRequirements={
                                "attributes": [
                                    {"name": "attr.custom.x", "anyOf": ["{{ Param.P.upper() }}"]}
                                ]
                            }
                        )
                    ],
                ),
                "steps[0] -> hostRequirements -> attributes[0] -> anyOf[0]:",
                id="attribute value",
            ),
            pytest.param(
                _one_step_template(
                    parameterDefinitions=_P,
                    steps=[
                        _echo_step(
                            hostRequirements={
                                "amounts": [{"name": "{{ 'amount.custom.a' }}", "min": 1}]
                            }
                        )
                    ],
                ),
                "steps[0] -> hostRequirements -> amounts[0] -> name:",
                id="amount name",
            ),
            pytest.param(
                _one_step_template(
                    parameterDefinitions=_P,
                    steps=[
                        _echo_step(
                            hostRequirements={
                                "attributes": [{"name": "{{ 'attr.custom.a' }}", "anyOf": ["x"]}]
                            }
                        )
                    ],
                ),
                "steps[0] -> hostRequirements -> attributes[0] -> name:",
                id="attribute name",
            ),
            pytest.param(
                _one_step_template(
                    parameterDefinitions=_P,
                    steps=[
                        {
                            "name": "S",
                            "script": {
                                "actions": {"onRun": {"command": "echo"}},
                                "embeddedFiles": [
                                    {"name": "f", "type": "TEXT", "data": "{{ Param.P * 2 }}"}
                                ],
                            },
                        }
                    ],
                ),
                "steps[0] -> script -> embeddedFiles[0] -> data:",
                id="step embedded file data",
            ),
            pytest.param(
                _one_step_template(
                    extensions=["FEATURE_BUNDLE_1"],
                    parameterDefinitions=[{"name": "N", "type": "INT", "default": 5}],
                    steps=[_echo_step({"command": "echo", "timeout": "{{ Param.N + 1 }}"})],
                ),
                "steps[0] -> script -> actions -> onRun -> timeout:",
                id="timeout",
            ),
        ],
    )
    def test_a_complex_interpolation_is_refused(self, template: dict[str, Any], path: str) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=template, supported_extensions=["FEATURE_BUNDLE_1"])
        assert str(excinfo.value) == "1 validation error for JobTemplate\n" + path + self._COMPLEX

    @pytest.mark.parametrize("ptype", ["STRING", "PATH"])
    def test_a_whole_field_range_expression_is_refused(self, ptype: str) -> None:
        template = _one_step_template(
            parameterDefinitions=self._P,
            steps=[
                _echo_step(
                    parameterSpace={
                        "taskParameterDefinitions": [
                            {"name": "T", "type": ptype, "range": "{{ [Param.P] }}"}
                        ]
                    }
                )
            ],
        )
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=template)
        assert str(excinfo.value) == (
            "1 validation error for JobTemplate\n"
            "steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> range:\n"
            "\tA range expression (format string) requires the EXPR extension."
        )

    def test_control_a_bare_name_decodes(self) -> None:
        template = _one_step_template(name="J{{  Param.P  }}", parameterDefinitions=self._P)
        assert decode_job_template(template=template).name == "J{{  Param.P  }}"


class TestDecodeErrorsNameTheirLocation:
    """Since openjd-model 0.18.0 (openjd-rs#634) a ``DecodeValidationError`` names
    where decoding failed, on one line: ``'<version>' failed checks: <path>:
    <message>``. Before, these rows had no path. An unknown key's path ends at the
    key. A missing key's path ends at its parent, where v0's ends at the key. A
    parameter definition is located at its list entry, because it is read as a
    whole. A missing top-level key has no path."""

    @pytest.mark.parametrize(
        "template, message",
        [
            pytest.param(
                _one_step_template(steps=[_echo_step({"command": "echo", "bogusKey": 1})]),
                "steps[0] -> script -> actions -> onRun -> bogusKey: unknown field `bogusKey`, "
                "expected one of `command`, `args`, `cancelation`, `timeout`",
                id="unknown key",
            ),
            pytest.param(
                _one_step_template(steps=[_echo_step({"args": ["a"]})]),
                "steps[0] -> script -> actions -> onRun: missing field `command`",
                id="missing key",
            ),
            pytest.param(
                _one_step_template(parameterDefinitions=[{"name": "P", "type": "INT", "bogus": 1}]),
                "parameterDefinitions[0]: unknown field `bogus`, expected one of `name`, "
                "`description`, `default`, `allowedValues`, `minValue`, `maxValue`, "
                "`userInterface`",
                id="unknown key in a parameter definition",
            ),
            pytest.param(
                {"specificationVersion": "jobtemplate-2023-09", "name": "J"},
                "missing field `steps`",
                id="missing top-level key",
            ),
        ],
    )
    def test_the_message_starts_with_the_path(self, template: dict[str, Any], message: str) -> None:
        with pytest.raises(DecodeValidationError) as excinfo:
            decode_job_template(template=template)
        assert str(excinfo.value) == _FAILED_CHECKS + message


class TestOneEnvironmentWithWrapHooksPerSession:
    """Since openjd-model 0.18.0 (openjd-rs#634) the rule that a Session enters at
    most one Environment with wrap hooks (RFC 0008) is reported at the Step, names
    the Environments, and is reported once for the Steps that share them. Before,
    and in v0, it was ``jobEnvironments:\\n\\tonly one environment in the session
    stack may define any of onWrapEnvEnter, onWrapTaskRun, onWrapEnvExit (RFC
    0008).`` (``steps[0] -> stepEnvironments`` for a Step Environment)."""

    _EXTS = ["WRAP_ACTIONS", "EXPR"]

    @staticmethod
    def _wrap(name: str) -> dict[str, Any]:
        return {
            "name": name,
            "script": {
                "actions": {
                    "onWrapEnvEnter": {"command": "w"},
                    "onWrapEnvExit": {"command": "w"},
                    "onWrapTaskRun": {"command": "w", "args": ["{{ WrappedAction.Command }}"]},
                }
            },
        }

    def _decode_error(self, template: dict[str, Any]) -> str:
        template["extensions"] = self._EXTS
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(template=template, supported_extensions=self._EXTS)
        return str(excinfo.value)

    def test_two_job_environments_shared_by_two_steps(self) -> None:
        message = self._decode_error(
            _one_step_template(
                jobEnvironments=[self._wrap("Outer"), self._wrap("Inner")],
                steps=[_echo_step(), dict(_echo_step(), name="S2")],
            )
        )
        assert message == (
            "1 validation error for JobTemplate\n"
            "steps[0]:\n"
            "\tthe Sessions of Steps 'S' and 'S2' would enter 2 Environments that define "
            "wrap hooks (onWrapEnvEnter, onWrapTaskRun, onWrapEnvExit): 'Outer', 'Inner'. "
            "A Session may have at most one Environment defining wrap hooks (RFC 0008)."
        )

    def test_with_no_steps_only_the_missing_steps_error_is_reported(self) -> None:
        """The rule is checked per Step, so a template with no Steps gets only the
        no-step error. Before, it also got the wrap-hooks error at
        ``jobEnvironments``."""
        message = self._decode_error(
            _one_step_template(jobEnvironments=[self._wrap("Outer"), self._wrap("Inner")], steps=[])
        )
        assert message == (
            "1 validation error for JobTemplate\nJobTemplate: must have at least one step."
        )

    def test_a_job_environment_and_a_step_environment(self) -> None:
        message = self._decode_error(
            _one_step_template(
                jobEnvironments=[self._wrap("Outer")],
                steps=[_echo_step(stepEnvironments=[self._wrap("Inner")])],
            )
        )
        assert message == (
            "1 validation error for JobTemplate\n"
            "steps[0]:\n"
            "\tits Sessions would enter 2 Environments that define wrap hooks "
            "(onWrapEnvEnter, onWrapTaskRun, onWrapEnvExit): 'Outer', 'Inner' "
            "(stepEnvironments). A Session may have at most one Environment defining "
            "wrap hooks (RFC 0008)."
        )


class TestOneErrorPerCause:
    """Since openjd-model 0.18.0 (openjd-rs#634) one mistake gives one error. Each
    test asserts the whole message, which pins the count. On openjd-model 0.16.0 a
    bad step ``let`` gave 4 errors with ``hostRequirements`` and 3 without, an
    Environment Template with neither ``script`` nor ``variables`` gave the same
    error twice, and a script ``let`` shadowing a step ``let`` also reported a type
    error in a Step Environment that read the outer binding."""

    _RANGE_READS_X = {
        "taskParameterDefinitions": [{"name": "T", "type": "INT", "range": "{{ x }}"}]
    }

    def _decode_error(self, step: dict[str, Any]) -> str:
        with pytest.raises(ModelValidationError) as excinfo:
            decode_job_template(
                template=_one_step_template(extensions=["EXPR"], steps=[step]),
                supported_extensions=["EXPR"],
            )
        return str(excinfo.value)

    def test_a_step_let_that_does_not_parse(self) -> None:
        step = _echo_step(
            {"command": "echo", "args": ["{{ x }}"]},
            let=["x = 1 +"],
            hostRequirements={"amounts": [{"name": "amount.worker.vcpu", "min": 1}]},
            parameterSpace=self._RANGE_READS_X,
        )
        assert self._decode_error(step) == (
            "1 validation error for JobTemplate\n"
            "steps[0] -> let[0]:\n"
            "\tInvalid expression in let binding 'x': Syntax error: Expected an expression\n"
            "  x = 1 +\n"
            "      ^~~"
        )

    def test_a_step_let_that_fails_to_evaluate(self) -> None:
        step = _echo_step(
            {"command": "echo", "args": ["{{ x }}"]},
            let=["x = 1 // 0"],
            parameterSpace=self._RANGE_READS_X,
        )
        assert self._decode_error(step) == (
            "1 validation error for JobTemplate\n"
            "steps[0] -> let[0]:\n"
            "\tInvalid expression in let binding 'x': Division by zero\n"
            "  x = 1 // 0\n"
            "      ~~^~~~"
        )

    def test_a_script_let_shadowing_a_step_let(self) -> None:
        step = {
            "name": "S",
            "let": ["a = 1"],
            "stepEnvironments": [{"name": "SE", "variables": {"V": "{{ a + 1 }}"}}],
            "script": {
                "let": ["a = 'x'"],
                "actions": {"onRun": {"command": "echo", "args": ["{{ a }}"]}},
            },
        }
        assert self._decode_error(step) == (
            "1 validation error for JobTemplate\n"
            "steps[0] -> script -> let[0]:\n"
            "\t'a' shadows enclosing scope."
        )

    def test_an_environment_template_with_neither_script_nor_variables(self) -> None:
        with pytest.raises(ModelValidationError) as excinfo:
            decode_environment_template(
                template={
                    "specificationVersion": "environment-2023-09",
                    "environment": {"name": "E"},
                }
            )
        assert str(excinfo.value) == (
            "1 validation error for EnvironmentTemplate\n"
            "environment:\n"
            "\tmust have at least one of 'script' or 'variables'."
        )
