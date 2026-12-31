# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""What job creation does with the ``ENV_PARAMS`` fields (RFC 0010).

``create_job`` attaches the Environment Templates it is given, decides each
Step's Environments (``Step.environment_statuses``) and computes the values
each Step enters them with (``Step.environment_parameters``).
``check_environment_templates`` and ``known_environment_statuses`` look at
the same submission before any Job Parameter value is known.
"""

from __future__ import annotations

import collections.abc
import copy
import json
import operator
import pickle
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterator, Optional

import pytest

import openjd.model._v1

from openjd.model._v1 import (
    CallerLimits,
    ModelProfile,
    check_environment_templates,
    create_job,
    decode_environment_template,
    decode_job_template,
    known_environment_statuses,
    merge_job_parameter_definitions,
    preprocess_job_parameters,
)
from openjd._openjd_rs import deserialize_step
from openjd.model._v1.errors import DecodeValidationError, ModelValidationError
from openjd.model._v1.job import (
    Document,
    EnvironmentParameterValues,
    EnvironmentRef,
    EnvironmentScope,
    EnvironmentStatus,
    HostRequirementKind,
    is_environment_parameter_symbol,
)
from openjd.model._v1.template import AttachedEnvironmentTemplate, TemplateAttributeRequirement
from openjd.model._v1.types import ModelExtension, ValidationContext
from openjd.expr import FormatString, SerializedSymbolTable

_EXTS = ["EXPR", "ENV_PARAMS"]

_ON_RUN = {"actions": {"onRun": {"command": "echo"}}}

_JOB_TEMPLATE: dict[str, Any] = {
    "specificationVersion": "jobtemplate-2023-09",
    "extensions": _EXTS,
    "name": "J",
    "parameterDefinitions": [{"name": "Fast", "type": "BOOL", "default": True}],
    "jobEnvironments": [
        {
            "name": "Lic",
            "activation": "ON_REQUEST",
            "envParameterDefinitions": [
                {"name": "Seats", "type": "INT", "default": 1},
                {"name": "Scale", "type": "FLOAT", "default": "1.50"},
            ],
            "variables": {"S": "{{Env.Param.Seats}}"},
        },
        {"name": "Cache", "enableIf": "Param.Fast", "variables": {"C": "1"}},
    ],
    "steps": [
        {
            "name": "A",
            "dependencies": [{"environment": "Lic", "parameters": {"Seats": 4}}],
            "script": _ON_RUN,
        },
        {
            "name": "B",
            "dependencies": [
                {"environment": "Conda", "required": False},
                {"environment": "Lic"},
            ],
            "script": _ON_RUN,
        },
        {
            "name": "C",
            "dependencies": [{"environment": "Cache", "enableIf": False}],
            "script": _ON_RUN,
        },
    ],
}

_ENV_TEMPLATE: dict[str, Any] = {
    "specificationVersion": "environment-2023-09",
    "extensions": _EXTS,
    "parameterDefinitions": [{"name": "CondaChannel", "type": "STRING", "default": "main"}],
    "environment": {
        "name": "Conda",
        "activation": "ON_REQUEST",
        "envParameterDefinitions": [{"name": "Pkgs", "type": "LIST[STRING]", "default": ["a"]}],
        "variables": {"P": "{{Env.Param.Pkgs[0]}}"},
    },
}


def _job_template(template: dict[str, Any] = _JOB_TEMPLATE) -> Any:
    return decode_job_template(template=template, supported_extensions=_EXTS)


def _env_template(template: dict[str, Any] = _ENV_TEMPLATE) -> Any:
    return decode_environment_template(template=template, supported_extensions=_EXTS)


def _rows(statuses: Any) -> list[tuple[Any, str, Any, Any]]:
    return [(r.document, r.environment, r.scope, r.status) for r in statuses.environments]


_JT = Document.job_template()
_CONDA = Document.environment_template(index=0, label="conda.yaml")


class TestCreateJob:
    def test_attached_environments_come_first(self) -> None:
        job = create_job(
            job_template=_job_template(),
            job_parameter_values={},
            environment_templates=[
                AttachedEnvironmentTemplate(template=_env_template(), label="conda.yaml")
            ],
        )
        assert job.job_environments is not None
        assert [e.name for e in job.job_environments] == ["Conda", "Lic", "Cache"]
        assert job.job_environment_documents == [_CONDA, _JT, _JT]

    def test_each_step_enters_the_environments_its_entries_decide(self) -> None:
        job = create_job(
            job_template=_job_template(),
            job_parameter_values={},
            environment_templates=[
                AttachedEnvironmentTemplate(template=_env_template(), label="conda.yaml")
            ],
        )
        a, b, c = job.steps
        assert job.entered_job_environments(step=a) == [
            EnvironmentRef(document=_JT, environment="Lic"),
            EnvironmentRef(document=_JT, environment="Cache"),
        ]
        assert job.entered_job_environments(step=b) == [
            EnvironmentRef(document=_CONDA, environment="Conda"),
            EnvironmentRef(document=_JT, environment="Lic"),
            EnvironmentRef(document=_JT, environment="Cache"),
        ]
        assert job.entered_job_environments(step=c) == []
        assert c.environment_statuses is not None
        assert _rows(c.environment_statuses) == [
            (_JT, "Cache", EnvironmentScope.JOB, EnvironmentStatus.DECLINED)
        ]
        assert a.enters_job_environment(document=_JT, environment="Lic") is True
        assert c.enters_job_environment(document=_JT, environment="Lic") is False
        assert b.enters_job_environment(document=_CONDA, environment="Conda") is True
        assert b.enters_job_environment(document=_JT, environment="Conda") is False

    def test_an_environment_enable_if_false_disables_it(self) -> None:
        job = create_job(job_template=_job_template(), job_parameter_values={"Fast": False})
        assert job.job_environment_documents is None
        a = job.steps[0]
        assert a.environment_statuses is not None
        assert _rows(a.environment_statuses) == [
            (_JT, "Lic", EnvironmentScope.JOB, EnvironmentStatus.ENTERED),
            (_JT, "Cache", EnvironmentScope.JOB, EnvironmentStatus.DISABLED),
        ]
        assert job.entered_job_environments(step=a) == [
            EnvironmentRef(document=_JT, environment="Lic")
        ]

    def test_each_step_carries_its_effective_values(self) -> None:
        job = create_job(
            job_template=_job_template(),
            job_parameter_values={},
            environment_templates=[
                AttachedEnvironmentTemplate(template=_env_template(), label="conda.yaml")
            ],
        )
        a, b, c = job.steps
        lic_a = a.environment_parameters_for(document=_JT, environment="Lic")
        assert lic_a is not None
        assert json.loads(lic_a.to_json_str()) == {
            "document": {"kind": "JobTemplate"},
            "environment": "Lic",
            "values": [
                {"name": "Scale", "type": "float", "value": "1.50"},
                {"name": "Seats", "type": "int", "value": "4"},
            ],
        }
        assert b.environment_parameters is not None
        assert [(p.document, p.environment) for p in b.environment_parameters] == [
            (_CONDA, "Conda"),
            (_JT, "Lic"),
        ]
        conda = b.environment_parameters_for(document=_CONDA, environment="Conda")
        assert conda is not None
        assert json.loads(conda.to_json_str())["values"] == [
            {"name": "Pkgs", "type": "list[string]", "value": ["a"]}
        ]
        assert b.environment_parameters_for(document=_JT, environment="Conda") is None
        assert c.environment_parameters is None
        assert a.enters_same_job_environments(b) is False
        assert a.environment_parameters_equal(b) is False
        assert a.environment_parameters_equal(a) is True

    def test_steps_with_equal_values_share_their_environments(self) -> None:
        template = copy.deepcopy(_JOB_TEMPLATE)
        template["steps"] = [
            {
                "name": n,
                "dependencies": [{"environment": "Lic", "parameters": {"Scale": scale}}],
                "script": _ON_RUN,
            }
            for n, scale in [("X", "1.50"), ("Y", "1.50"), ("Z", "1.5")]
        ]
        x, y, z = create_job(job_template=_job_template(template), job_parameter_values={}).steps
        assert x.enters_same_job_environments(y) and x.environment_parameters_equal(y)
        # A FLOAT compares by the text it was written with (Template Schemas §3.2.2).
        assert x.enters_same_job_environments(z) and not x.environment_parameters_equal(z)

    def test_an_unlabeled_attachment_is_named_by_its_index(self) -> None:
        job = create_job(
            job_template=_job_template(),
            job_parameter_values={},
            environment_templates=[_env_template()],
        )
        assert job.job_environment_documents == [Document.environment_template(index=0), _JT, _JT]

    def test_a_template_without_env_params_has_no_statuses(self) -> None:
        template = {
            "specificationVersion": "jobtemplate-2023-09",
            "name": "J",
            "jobEnvironments": [{"name": "E", "variables": {"A": "b"}}],
            "steps": [{"name": "S", "script": _ON_RUN}],
        }
        job = create_job(
            job_template=decode_job_template(template=template), job_parameter_values={}
        )
        step = job.steps[0]
        assert step.environment_statuses is None
        assert step.environment_parameters is None
        assert step.discarded_host_requirements == []
        assert step.enters_job_environment(document=_JT, environment="Anything") is True
        assert job.entered_job_environments(step=step) == [
            EnvironmentRef(document=_JT, environment="E")
        ]

    def test_a_host_requirement_that_resolves_to_nothing_is_discarded(self) -> None:
        template = copy.deepcopy(_JOB_TEMPLATE)
        template["steps"] = [
            {
                "name": "S",
                "hostRequirements": {
                    "attributes": [
                        {"name": "attr.worker.os.family", "anyOf": "{{ None }}"},
                        {"name": "attr.custom", "anyOf": ["a"]},
                    ]
                },
                "script": _ON_RUN,
            }
        ]
        step = create_job(job_template=_job_template(template), job_parameter_values={}).steps[0]
        [discarded] = step.discarded_host_requirements
        assert (discarded.environment, discarded.kind, discarded.name) == (
            None,
            HostRequirementKind.ATTRIBUTE,
            "attr.worker.os.family",
        )
        assert repr(discarded) == (
            "DiscardedHostRequirement(environment=None, kind=HostRequirementKind.ATTRIBUTE, "
            'name="attr.worker.os.family")'
        )
        # Hashes, as openjd-model derives Hash for it.
        again = step.discarded_host_requirements[0]
        assert hash(again) == hash(discarded)
        assert {again, discarded} == {discarded}
        assert step.host_requirements is not None
        assert step.host_requirements.attributes is not None
        assert [a.name for a in step.host_requirements.attributes] == ["attr.custom"]

    def test_a_label_that_names_the_job_template_is_refused(self) -> None:
        with pytest.raises(DecodeValidationError) as excinfo:
            create_job(
                job_template=_job_template(),
                job_parameter_values={},
                environment_templates=[
                    AttachedEnvironmentTemplate(template=_env_template(), label="JobTemplate")
                ],
            )
        assert str(excinfo.value) == (
            "The label of attached Environment Template 0 is 'JobTemplate', the name of the "
            "Job Template in error paths."
        )

    @pytest.mark.parametrize(
        "item",
        ["conda.yaml", 1, (None, "x"), ("x",), pytest.param(_job_template(), id="job-template")],
    )
    def test_an_item_of_the_wrong_type_is_refused(self, item: Any) -> None:
        with pytest.raises(TypeError) as excinfo:
            create_job(
                job_template=_job_template(),
                job_parameter_values={},
                environment_templates=[item],
            )
        assert str(excinfo.value) == (
            "each environment_templates item must be an EnvironmentTemplate or an "
            f"AttachedEnvironmentTemplate, got {type(item).__name__}"
        )

    def test_an_error_path_starts_with_the_label(self) -> None:
        env = copy.deepcopy(_ENV_TEMPLATE)
        env["environment"]["envParameterDefinitions"] = [
            {"name": "Pkgs", "type": "LIST[STRING]", "default": "{{ Param.CondaChannel * 2 }}"}
        ]
        with pytest.raises(ModelValidationError) as excinfo:
            create_job(
                job_template=_job_template(),
                job_parameter_values={},
                environment_templates=[
                    AttachedEnvironmentTemplate(template=_env_template(env), label="conda.yaml")
                ],
            )
        assert str(excinfo.value) == (
            "1 validation error for Submission\n"
            "conda.yaml -> environment -> envParameterDefinitions[0] -> default:\n"
            "\tfor Step 'B', which does not supply this parameter: could not be resolved as a "
            "value of type LIST[STRING]: Cannot coerce string to list[string]\n"
            "  Param.CondaChannel * 2\n"
            "  ~~~~~~~~~~~~~~~~~~~^~~"
        )


class TestStatuses:
    def test_a_later_group_member_is_superseded_and_a_step_environment_has_step_scope(
        self,
    ) -> None:
        template = {
            "specificationVersion": "jobtemplate-2023-09",
            "extensions": _EXTS,
            "name": "J",
            "jobEnvironments": [
                {"name": "G1", "exclusiveGroup": "g", "variables": {"A": "1"}},
                {"name": "G2", "exclusiveGroup": "g", "variables": {"A": "2"}},
            ],
            "steps": [
                {
                    "name": "S",
                    "stepEnvironments": [{"name": "SE", "variables": {"B": "1"}}],
                    "script": _ON_RUN,
                }
            ],
        }
        job = create_job(job_template=_job_template(template), job_parameter_values={})
        step = job.steps[0]
        statuses = step.environment_statuses
        assert statuses is not None
        g1, g2, se = statuses.environments
        assert [repr(r) for r in statuses.environments] == [
            (
                'StepEnvironmentStatus(document=Document.job_template(), environment="G1", '
                + 'scope=EnvironmentScope.JOB, status=EnvironmentStatus.ENTERED, exclusive_group="g", '
                + "superseded_by=None)"
            ),
            (
                'StepEnvironmentStatus(document=Document.job_template(), environment="G2", '
                + "scope=EnvironmentScope.JOB, status=EnvironmentStatus.SUPERSEDED, "
                + 'exclusive_group="g", superseded_by=SupersedingEnvironment('
                + 'document=Document.job_template(), environment="G1", scope=EnvironmentScope.JOB))'
            ),
            (
                'StepEnvironmentStatus(document=Document.job_template(), environment="SE", '
                + "scope=EnvironmentScope.STEP, status=EnvironmentStatus.ENTERED, "
                + "exclusive_group=None, superseded_by=None)"
            ),
        ]
        assert g2.superseded_by is not None
        assert (g2.superseded_by.document, g2.superseded_by.environment) == (_JT, "G1")
        assert g2.superseded_by.scope == EnvironmentScope.JOB
        assert (g1.exclusive_group, se.exclusive_group) == ("g", None)
        assert repr(statuses) == (
            "StepEnvironmentStatuses(environments=3, optional_entries_not_found=0)"
        )
        # A Step Environment's row does not make it a Job Environment.
        assert job.entered_job_environments(step=step) == [
            EnvironmentRef(document=_JT, environment="G1")
        ]
        assert step.enters_job_environment(document=_JT, environment="SE") is False

    def test_a_status_a_later_version_wrote_is_unrecognized_and_not_entered(self) -> None:
        step = deserialize_step(
            {
                "name": "S",
                "resolvedSymTab": [],
                "script": _ON_RUN,
                "environmentStatuses": {
                    "environments": [
                        {
                            "document": {"kind": "JobTemplate"},
                            "environment": "X",
                            "scope": "JOB",
                            "status": "A_LATER_STATUS",
                        }
                    ]
                },
            }
        )
        assert step.environment_statuses is not None
        [row] = step.environment_statuses.environments
        assert row.status == EnvironmentStatus.UNRECOGNIZED
        assert step.enters_job_environment(document=_JT, environment="X") is False

    def test_a_decoded_steps_rows_are_read_as_written(self) -> None:
        # entered_job_environments and enters_job_environment read a Step's
        # rows, not the Job: a Step from deserialize_step lists its ENTERED
        # rows of a scope other than STEP in row order, with repeats and
        # names the Job doesn't have.
        template = {
            "specificationVersion": "jobtemplate-2023-09",
            "extensions": _EXTS,
            "name": "J",
            "jobEnvironments": [
                {"name": "A", "variables": {"X": "1"}},
                {"name": "B", "variables": {"X": "2"}},
            ],
            "steps": [{"name": "S", "script": _ON_RUN}],
        }
        job = create_job(job_template=_job_template(template), job_parameter_values={})

        def row(name: str, scope: str = "JOB") -> dict[str, Any]:
            return {
                "document": {"kind": "JobTemplate"},
                "environment": name,
                "scope": scope,
                "status": "ENTERED",
            }

        step = deserialize_step(
            {
                "name": "S",
                "resolvedSymTab": [],
                "script": _ON_RUN,
                "environmentStatuses": {
                    "environments": [row("B"), row("A"), row("B"), row("Nope"), row("SE", "STEP")]
                },
            }
        )
        assert job.entered_job_environments(step=step) == [
            EnvironmentRef(document=_JT, environment=name) for name in ["B", "A", "B", "Nope"]
        ]
        assert step.enters_job_environment(document=_JT, environment="Nope") is True
        assert step.enters_job_environment(document=_JT, environment="SE") is False

    def test_environment_parameters_for_reads_the_steps_values(self) -> None:
        # It reads environment_parameters, not the statuses: a decoded Step
        # with values for E and no row for it gives its values.
        step = deserialize_step(
            {
                "name": "S",
                "resolvedSymTab": [],
                "script": _ON_RUN,
                "environmentParameters": [
                    {
                        "document": {"kind": "JobTemplate"},
                        "environment": "E",
                        "values": [{"name": "M", "type": "string", "value": "fast"}],
                    }
                ],
                "environmentStatuses": {"environments": []},
            }
        )
        assert step.enters_job_environment(document=_JT, environment="E") is False
        values = step.environment_parameters_for(document=_JT, environment="E")
        assert values is not None
        assert (values.document, values.environment) == (_JT, "E")
        assert step.environment_parameters_for(document=_JT, environment="F") is None


class TestParameters:
    def test_preprocess_merges_the_attached_definitions(self, tmp_path: Any) -> None:
        values = preprocess_job_parameters(
            job_template=_job_template(),
            job_parameter_values={},
            environment_templates=[
                AttachedEnvironmentTemplate(template=_env_template(), label="conda.yaml")
            ],
            job_template_dir=tmp_path,
            current_working_dir=tmp_path,
        )
        assert {k: v.value for k, v in values.items()} == {"Fast": "true", "CondaChannel": "main"}

    @pytest.mark.parametrize(
        "function",
        [
            "create_job",
            "preprocess_job_parameters",
            "merge_job_parameter_definitions",
            "check_environment_templates",
        ],
    )
    def test_every_function_refuses_a_duplicate_label(self, function: str, tmp_path: Path) -> None:
        kwargs: dict[str, Any] = {
            "job_template": _job_template(),
            "environment_templates": [
                AttachedEnvironmentTemplate(template=_env_template(), label="conda.yaml"),
                AttachedEnvironmentTemplate(template=_env_template(), label="conda.yaml"),
            ],
        }
        if function in ("create_job", "preprocess_job_parameters"):
            kwargs["job_parameter_values"] = {}
        if function == "preprocess_job_parameters":
            kwargs["job_template_dir"] = tmp_path
            kwargs["current_working_dir"] = tmp_path
        with pytest.raises(DecodeValidationError) as excinfo:
            getattr(openjd.model._v1, function)(**kwargs)
        assert str(excinfo.value) == (
            "The label of attached Environment Template 1 is 'conda.yaml', the label of "
            "attached Environment Template 0."
        )

    def test_known_environment_statuses_raises_nothing_for_a_label_job_creation_refuses(
        self,
    ) -> None:
        # openjd-model's known_environment_statuses returns statuses with no
        # Result, so a label job creation refuses gives statuses too.
        def rows(labels: list[str]) -> list[list[tuple[str, Any]]]:
            statuses = known_environment_statuses(
                job_template=_job_template(),
                environment_templates=[
                    AttachedEnvironmentTemplate(template=_env_template(), label=label)
                    for label in labels
                ],
            )
            return [[(r.environment, r.status) for r in s.environments] for s in statuses]

        refused = rows(["conda.yaml", "conda.yaml"])
        assert len(refused) == 3
        # The same statuses as with labels job creation accepts.
        assert refused == rows(["a.yaml", "b.yaml"])

    def test_merge_names_the_labeled_source(self) -> None:
        merged = merge_job_parameter_definitions(
            job_template=_job_template(),
            environment_templates=[
                AttachedEnvironmentTemplate(template=_env_template(), label="conda.yaml")
            ],
        )
        assert merged == [
            {"name": "CondaChannel", "type": "STRING", "default": "main", "source": "conda.yaml"},
            {"name": "Fast", "type": "BOOL", "default": True, "source": "JobTemplate"},
        ]


class TestCheckEnvironmentTemplates:
    def test_an_optional_entry_that_names_nothing_is_a_warning(self) -> None:
        [warning] = check_environment_templates(job_template=_job_template())
        message = (
            "names Environment 'Conda', which is not a jobEnvironments entry of the Job "
            "Template, and no Environment Template is attached. The entry has 'required: "
            "false', so it has no effect (Template Schemas §3.2.1 item 2)."
        )
        assert (warning.path, warning.message) == (
            "steps[1] -> dependencies[0] -> environment",
            message,
        )
        assert str(warning) == f"steps[1] -> dependencies[0] -> environment: {message}"
        assert warning == check_environment_templates(job_template=_job_template())[0]

    def test_with_the_attachment_there_is_no_warning(self) -> None:
        assert (
            check_environment_templates(
                job_template=_job_template(),
                environment_templates=[
                    AttachedEnvironmentTemplate(template=_env_template(), label="conda.yaml")
                ],
            )
            == []
        )

    def test_a_label_is_checked(self) -> None:
        with pytest.raises(DecodeValidationError) as excinfo:
            check_environment_templates(
                job_template=_job_template(),
                environment_templates=[
                    AttachedEnvironmentTemplate(template=_env_template(), label="JobTemplate")
                ],
            )
        assert str(excinfo.value) == (
            "The label of attached Environment Template 0 is 'JobTemplate', the name of the "
            "Job Template in error paths."
        )

    def test_known_statuses_leave_an_enable_if_on_a_value_not_known(self) -> None:
        statuses = known_environment_statuses(
            job_template=_job_template(), environment_templates=[_env_template()]
        )
        attached = Document.environment_template(index=0)
        assert [_rows(s) for s in statuses] == [
            [
                (_JT, "Lic", EnvironmentScope.JOB, EnvironmentStatus.ENTERED),
                (_JT, "Cache", EnvironmentScope.JOB, EnvironmentStatus.NOT_KNOWN),
            ],
            [
                (attached, "Conda", EnvironmentScope.ATTACHED, EnvironmentStatus.ENTERED),
                (_JT, "Lic", EnvironmentScope.JOB, EnvironmentStatus.ENTERED),
                (_JT, "Cache", EnvironmentScope.JOB, EnvironmentStatus.NOT_KNOWN),
            ],
            [(_JT, "Cache", EnvironmentScope.JOB, EnvironmentStatus.DECLINED)],
        ]

    def test_known_statuses_list_an_optional_entry_that_names_nothing(self) -> None:
        statuses = known_environment_statuses(job_template=_job_template())
        [missing] = statuses[1].optional_entries_not_found
        assert (missing.step_template_dependency_index, missing.environment) == (0, "Conda")


class TestAttachedEnvironmentTemplate:
    def test_fields_and_label_rules(self) -> None:
        attached = AttachedEnvironmentTemplate(template=_env_template(), label="conda.yaml")
        assert attached.label == "conda.yaml"
        assert attached.template.environment.name == "Conda"
        assert AttachedEnvironmentTemplate(template=_env_template()).label is None
        assert repr(attached) == 'AttachedEnvironmentTemplate(label="conda.yaml")'
        assert AttachedEnvironmentTemplate.MAX_LABEL_LEN == 1024
        assert AttachedEnvironmentTemplate.is_valid_label("conda.yaml") is True
        assert AttachedEnvironmentTemplate.is_valid_label("JobTemplate") is False
        assert AttachedEnvironmentTemplate.is_valid_label("x" * 1025) is False


class TestJobSideTypes:
    def test_document(self) -> None:
        assert _JT.index is None and _JT.label is None
        assert (str(_JT), repr(_JT)) == ("JobTemplate", "Document.job_template()")
        assert (_CONDA.index, _CONDA.label) == (0, "conda.yaml")
        assert (str(_CONDA), repr(_CONDA)) == (
            "conda.yaml",
            'Document.environment_template(index=0, label="conda.yaml")',
        )
        unlabeled = Document.environment_template(index=2)
        assert (str(unlabeled), repr(unlabeled)) == (
            "EnvironmentTemplate[2]",
            "Document.environment_template(index=2)",
        )
        assert {_JT, _CONDA, Document.environment_template(index=0, label="conda.yaml")} == {
            _JT,
            _CONDA,
        }
        assert _CONDA != unlabeled

    @pytest.mark.parametrize("document", [_JT, _CONDA, Document.environment_template(index=3)])
    def test_document_pickles(self, document: Document) -> None:
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            assert pickle.loads(pickle.dumps(document, protocol=protocol)) == document

    @pytest.mark.parametrize("label", ["", "é/ü\\\"'\n\t", "x" * 1024])
    def test_a_document_with_any_label_pickles(self, label: str) -> None:
        document = Document.environment_template(index=2**63, label=label)
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            loaded = pickle.loads(pickle.dumps(document, protocol=protocol))
            assert (loaded, loaded.index, loaded.label) == (document, 2**63, label)
        assert copy.deepcopy(document) == document

    def test_environment_ref_pickles(self) -> None:
        ref = EnvironmentRef(document=_CONDA, environment="Conda")
        assert pickle.loads(pickle.dumps(ref)) == ref
        assert repr(ref) == (
            'EnvironmentRef(document=Document.environment_template(index=0, label="conda.yaml"), '
            'environment="Conda")'
        )

    def test_environment_parameter_values_round_trip(self) -> None:
        job = create_job(job_template=_job_template(), job_parameter_values={})
        values = job.steps[0].environment_parameters_for(document=_JT, environment="Lic")
        assert values is not None
        assert (values.document, values.environment) == (_JT, "Lic")
        assert values.values.to_json_str() == json.dumps(
            json.loads(values.to_json_str())["values"], separators=(",", ":")
        )
        again = EnvironmentParameterValues.from_json_str(values.to_json_str())
        assert again == values and again.values_equal(values)
        assert pickle.loads(pickle.dumps(values)) == values
        built = EnvironmentParameterValues(document=_JT, environment="Lic", values=values.values)
        assert built == values
        assert hash(built) == hash(values)
        assert {built, values} == {values}
        assert repr(values) == (
            'EnvironmentParameterValues(document=Document.job_template(), environment="Lic")'
        )

    def test_environment_symbol_table_writes_raw_param_for_every_value(self) -> None:
        # Env.RawParam for every value, Env.Param for every value but a PATH
        # or LIST[PATH], which is a string or list[string] under Env.RawParam
        # only; base's other entries are kept and its Env.* entries replaced.
        values = EnvironmentParameterValues(
            document=_JT,
            environment="E",
            values=SerializedSymbolTable.from_json_str(
                json.dumps(
                    [
                        {"name": "Dir", "type": "path", "value": "/src/a"},
                        {"name": "Dirs", "type": "list[path]", "value": ["/src/b", "c"]},
                        {"name": "Seats", "type": "int", "value": "4"},
                    ]
                )
            ),
        )
        base = SerializedSymbolTable.from_json_str(
            json.dumps(
                [
                    {"name": "Env.Param.Old", "type": "int", "value": "1"},
                    {"name": "Env.RawParam.Old", "type": "int", "value": "1"},
                    {"name": "Job.Name", "type": "string", "value": "J"},
                ]
            )
        )
        expected_values = [
            {"name": "Env.Param.Seats", "type": "int", "value": "4"},
            {"name": "Env.RawParam.Dir", "type": "string", "value": "/src/a"},
            {"name": "Env.RawParam.Dirs", "type": "list[string]", "value": ["/src/b", "c"]},
            {"name": "Env.RawParam.Seats", "type": "int", "value": "4"},
        ]
        assert json.loads(values.environment_symbol_table(base=base).to_json_str()) == [
            *expected_values,
            {"name": "Job.Name", "type": "string", "value": "J"},
        ]
        empty = SerializedSymbolTable.from_json_str("[]")
        assert json.loads(values.environment_symbol_table(base=empty).to_json_str()) == (
            expected_values
        )

    def test_environment_symbol_table_of_a_step_keeps_the_environments_symbol_table(self) -> None:
        job = create_job(job_template=_job_template(), job_parameter_values={})
        assert job.job_environments is not None
        env = job.job_environments[0]
        values = job.steps[0].environment_parameters_for(document=_JT, environment="Lic")
        assert values is not None
        table = values.environment_symbol_table(base=env.resolved_symtab)
        assert json.loads(table.to_json_str()) == sorted(
            [
                *json.loads(env.resolved_symtab.to_json_str()),
                {"name": "Env.Param.Scale", "type": "float", "value": "1.50"},
                {"name": "Env.Param.Seats", "type": "int", "value": "4"},
                {"name": "Env.RawParam.Scale", "type": "float", "value": "1.50"},
                {"name": "Env.RawParam.Seats", "type": "int", "value": "4"},
            ],
            key=lambda entry: entry["name"],
        )

    def test_environment_symbol_table_errors(self) -> None:
        job = create_job(job_template=_job_template(), job_parameter_values={})
        values = job.steps[0].environment_parameters_for(document=_JT, environment="Lic")
        assert values is not None
        with pytest.raises(ValueError) as excinfo:
            values.environment_symbol_table(base=SerializedSymbolTable.from_json_str("{}"))
        assert str(excinfo.value) == "SerializedSymbolTable: expected JSON array"
        unreadable = EnvironmentParameterValues(
            document=_JT,
            environment="Lic",
            values=SerializedSymbolTable.from_json_str('[{"name": "Seats", "value": "1"}]'),
        )
        with pytest.raises(ValueError) as excinfo:
            unreadable.environment_symbol_table(base=SerializedSymbolTable.from_json_str("[]"))
        assert str(excinfo.value) == "SerializedSymbolTable: missing 'type' field"
        over_cap = SerializedSymbolTable.from_json_str(
            json.dumps([{"name": f"A{i}", "type": "int", "value": "1"} for i in range(100_001)])
        )
        with pytest.raises(ValueError) as excinfo:
            values.environment_symbol_table(base=over_cap)
        assert str(excinfo.value) == (
            "SerializedSymbolTable: too many entries (100001); maximum is 100000"
        )
        with pytest.raises(TypeError) as type_error:
            values.environment_symbol_table(None)  # type: ignore[misc, arg-type]
        assert str(type_error.value) == (
            "EnvironmentParameterValues.environment_symbol_table() takes 0 positional "
            "arguments but 1 was given"
        )
        with pytest.raises(TypeError) as type_error:
            values.environment_symbol_table()  # type: ignore[call-arg]
        assert str(type_error.value) == (
            "EnvironmentParameterValues.environment_symbol_table() missing 1 required "
            "keyword argument: 'base'"
        )

    @pytest.mark.parametrize(
        "name, expected",
        [
            ("Env.Param.X", True),
            ("Env.RawParam.X", True),
            ("Env.Param.", True),
            ("Env.Param", False),
            ("Env.Other.X", False),
            ("Param.X", False),
            ("RawParam.X", False),
            ("env.param.X", False),
        ],
    )
    def test_is_environment_parameter_symbol(self, name: str, expected: bool) -> None:
        assert is_environment_parameter_symbol(name) is expected

    def test_environment_parameter_values_needs_its_document(self) -> None:
        # openjd-model's fields are all required: an Environment name is
        # unique only within its document.
        job = create_job(job_template=_job_template(), job_parameter_values={})
        values = job.steps[0].environment_parameters_for(document=_JT, environment="Lic")
        assert values is not None
        with pytest.raises(TypeError) as excinfo:
            EnvironmentParameterValues(environment="Lic", values=values.values)  # type: ignore[call-arg]
        assert str(excinfo.value) == (
            "EnvironmentParameterValues.__new__() missing 1 required keyword argument: 'document'"
        )

    @pytest.mark.parametrize("method", ["enters_job_environment", "environment_parameters_for"])
    def test_step_lookups_need_the_document(self, method: str) -> None:
        job = create_job(job_template=_job_template(), job_parameter_values={})
        with pytest.raises(TypeError) as excinfo:
            getattr(job.steps[0], method)(environment="Lic")
        assert str(excinfo.value) == (
            f"Step.{method}() missing 1 required keyword argument: 'document'"
        )
        with pytest.raises(TypeError) as excinfo:
            getattr(job.steps[0], method)(_JT, "Lic")
        assert str(excinfo.value) == (
            f"Step.{method}() takes 0 positional arguments but 2 were given"
        )

    def test_document_orders_as_openjd_model_does(self) -> None:
        # Document derives Ord: the Job Template, then attachments by index,
        # then by label.
        a0 = Document.environment_template(index=0)
        a0_a = Document.environment_template(index=0, label="a.yaml")
        a0_z = Document.environment_template(index=0, label="z.yaml")
        a1_a = Document.environment_template(index=1, label="a.yaml")
        expected = [_JT, a0, a0_a, a0_z, a1_a]
        assert sorted(reversed(expected)) == expected
        assert _JT < a0 < a0_a < a0_z < a1_a
        assert a1_a >= a0_z and a0_z > a0_a and operator.le(a0, a0)
        with pytest.raises(TypeError) as excinfo:
            operator.lt(_JT, 1)
        assert str(excinfo.value) == (
            "'<' not supported between instances of 'openjd.model._v1.job.Document' and 'int'"
        )

    def test_document_environment_template_is_keyword_only(self) -> None:
        with pytest.raises(TypeError) as excinfo:
            Document.environment_template(0, "a.yaml")  # type: ignore[misc]
        assert str(excinfo.value) == (
            "Document.environment_template() takes 0 positional arguments but 2 were given"
        )

    def test_entered_job_environments_is_keyword_only(self) -> None:
        job = create_job(job_template=_job_template(), job_parameter_values={})
        with pytest.raises(TypeError) as excinfo:
            job.entered_job_environments(job.steps[0])  # type: ignore[misc]
        assert str(excinfo.value) == (
            "Job.entered_job_environments() takes 0 positional arguments but 1 was given"
        )
        with pytest.raises(TypeError) as excinfo:
            job.entered_job_environments()  # type: ignore[call-arg]
        assert str(excinfo.value) == (
            "Job.entered_job_environments() missing 1 required keyword argument: 'step'"
        )

    def test_environment_parameter_values_from_bad_json(self) -> None:
        with pytest.raises(ValueError) as excinfo:
            EnvironmentParameterValues.from_json_str("{}")
        assert str(excinfo.value) == (
            "Failed to parse EnvironmentParameterValues JSON: missing field `document`"
            " at line 1 column 2"
        )

    def test_environment_resolved_symtab(self) -> None:
        template = copy.deepcopy(_JOB_TEMPLATE)
        template["jobEnvironments"][1]["variables"] = {"C": "{{ Job.Name }} {{ Job.EnvNames[0] }}"}
        job = create_job(job_template=_job_template(template), job_parameter_values={})
        assert job.job_environments is not None
        symtab = job.job_environments[1].resolved_symtab
        names = {entry["name"] for entry in json.loads(symtab.to_json_str())}
        assert names == {"Job.Name", "Job.EnvNames"}

    def test_each_resolved_symtab_holds_the_symbols_it_references(self) -> None:
        # The four cases of Step.resolved_symtab: non-PATH Param.* and any
        # RawParam.*; the RawParam.* (not the Param.*) of a referenced PATH
        # parameter; Job.Name and Job.EnvNames; Step.Name and let values.
        # A Step's holds what its Step Environments reference too; an
        # Environment's holds what it references, case 4 only for a Step
        # Environment. Unreferenced symbols (Param.U) are in none.
        template = {
            "specificationVersion": "jobtemplate-2023-09",
            "extensions": _EXTS,
            "name": "J",
            "parameterDefinitions": [
                {"name": name, "type": "STRING", "default": name.lower()}
                for name in ["P", "Q", "R", "S", "U"]
            ]
            + [{"name": "D", "type": "PATH", "default": "d"}],
            "jobEnvironments": [
                {
                    "name": "E",
                    "variables": {"V": "{{Param.S}} {{RawParam.R}} {{Param.D}} {{Job.Name}}"},
                }
            ],
            "steps": [
                {
                    "name": "St",
                    "let": ["y = Param.P", "n = Job.EnvNames"],
                    "stepEnvironments": [
                        {"name": "SE", "variables": {"V": "{{Param.Q}} {{Step.Name}}"}}
                    ],
                    "script": {
                        "actions": {
                            "onRun": {
                                "command": "echo",
                                "args": ["{{y}} {{Param.D}} {{RawParam.R}} {{n[0]}} {{Job.Name}}"],
                            }
                        }
                    },
                }
            ],
        }
        job = create_job(job_template=_job_template(template), job_parameter_values={"D": "/abs/d"})

        def names(symtab: SerializedSymbolTable) -> list[str]:
            return [entry["name"] for entry in json.loads(symtab.to_json_str())]

        [step] = job.steps
        assert names(step.resolved_symtab) == [
            "Job.EnvNames",
            "Job.Name",
            "Param.P",
            "Param.Q",
            "RawParam.D",
            "RawParam.R",
            "Step.Name",
            "n",
            "y",
        ]
        assert job.job_environments is not None
        assert names(job.job_environments[0].resolved_symtab) == [
            "Job.Name",
            "Param.S",
            "RawParam.D",
            "RawParam.R",
        ]
        assert step.step_environments is not None
        assert names(step.step_environments[0].resolved_symtab) == ["Param.Q", "Step.Name"]


class _FormatStrings(collections.abc.Sequence):  # type: ignore[type-arg]
    """A Sequence of ``n`` FormatStrings that is not a list or a tuple."""

    def __init__(self, n: int) -> None:
        self._n = n

    def __len__(self) -> int:
        return self._n

    def __getitem__(self, index: Any) -> Any:
        if not 0 <= index < self._n:
            raise IndexError(index)
        return FormatString("a")


class _GetItemOnly:
    """Defines only __getitem__, which PyO3 reads as a sequence."""

    def __init__(self, stop: int = 2) -> None:
        self._stop = stop

    def __getitem__(self, index: int) -> FormatString:
        if index >= self._stop:
            raise IndexError(index)
        return FormatString("a")


class _GetItemStops:
    """Defines only __getitem__, which raises StopIteration at index 1."""

    def __getitem__(self, index: int) -> FormatString:
        if index == 1:
            raise StopIteration
        return FormatString("a")


class _StoppingIterator:
    """An iterator written as a class, whose __next__ raises StopIteration."""

    def __init__(self) -> None:
        self._given = 0

    def __iter__(self) -> "_StoppingIterator":
        return self

    def __next__(self) -> FormatString:
        if self._given:
            raise StopIteration
        self._given += 1
        return FormatString("a")


class _IteratorList(list):  # type: ignore[type-arg]
    def __iter__(self) -> Any:
        return _StoppingIterator()


class _GeneratorStopsList(list):  # type: ignore[type-arg]
    def __iter__(self) -> Iterator[Any]:
        yield FormatString("a")
        raise StopIteration


class _QualnameRaisesMeta(type):
    def __getattribute__(cls, name: str) -> Any:
        if name == "__qualname__":
            raise ValueError("qualname read")
        return super().__getattribute__(name)


class _QualnameRaises(metaclass=_QualnameRaisesMeta):
    pass


class _CallerTypeErrorList(list):  # type: ignore[type-arg]
    def __iter__(self) -> Iterator[Any]:
        raise TypeError("caller's own TypeError")


class TestAttributeValuesExpression:
    def test_the_list_expression_form_decodes(self) -> None:
        template = copy.deepcopy(_JOB_TEMPLATE)
        template["steps"] = [
            {
                "name": "S",
                "hostRequirements": {
                    "attributes": [{"name": "attr.worker.os.family", "anyOf": "{{ ['linux'] }}"}]
                },
                "script": _ON_RUN,
            }
        ]
        [attr] = _job_template(template).steps[0].host_requirements.attributes
        assert isinstance(attr.any_of, FormatString)
        assert attr.any_of.raw() == "{{ ['linux'] }}"
        assert attr.all_of is None

    def test_either_form_constructs_and_pickles(self) -> None:
        fs = FormatString("{{ ['a'] }}")
        expr = TemplateAttributeRequirement(name=FormatString("attr.x"), any_of=fs)
        listed = TemplateAttributeRequirement(
            name=FormatString("attr.x"), all_of=[FormatString("a")]
        )
        assert isinstance(pickle.loads(pickle.dumps(expr)).any_of, FormatString)
        assert [v.raw() for v in pickle.loads(pickle.dumps(listed)).all_of] == ["a"]

    @pytest.mark.parametrize("field", ["any_of", "all_of"])
    @pytest.mark.parametrize(
        "value, expected",
        [
            pytest.param(FormatString("{{ ['a'] }}"), "{{ ['a'] }}", id="format-string"),
            pytest.param([FormatString("a"), FormatString("b")], ["a", "b"], id="list"),
            pytest.param((FormatString("a"),), ["a"], id="tuple"),
            pytest.param(_FormatStrings(2), ["a", "a"], id="sequence"),
            pytest.param([], [], id="empty-list"),
            pytest.param((), [], id="empty-tuple"),
            pytest.param(_GetItemOnly(), ["a", "a"], id="getitem-only"),
            # An IndexError from __getitem__ ends the sequence, as Python's
            # iteration protocol reads it.
            pytest.param(_GetItemOnly(stop=0), [], id="getitem-index-error-at-0"),
            # So does a StopIteration from such a __getitem__, or from the
            # __next__ of an iterator written as a class.
            pytest.param(_GetItemStops(), ["a"], id="getitem-stop-iteration"),
            pytest.param(_IteratorList(), ["a"], id="iterator-stop-iteration"),
        ],
    )
    def test_each_form_is_accepted(self, field: str, value: object, expected: object) -> None:
        req = TemplateAttributeRequirement(name=FormatString("attr.x"), **{field: value})  # type: ignore[arg-type]
        got = getattr(req, field)
        if isinstance(expected, str):
            assert isinstance(got, FormatString) and got.raw() == expected
        else:
            assert isinstance(got, list) and [v.raw() for v in got] == expected

    @pytest.mark.parametrize("field", ["any_of", "all_of"])
    @pytest.mark.parametrize(
        "value, message",
        [
            pytest.param(
                "linux",
                "any_of and all_of must each be a list of FormatString, or one FormatString "
                "for the <ListExpressionString> form, got str",
                id="str",
            ),
            pytest.param(
                [FormatString("a"), 1, "x"],
                "'int' object is not an instance of 'FormatString'",
                id="first-bad-of-list",
            ),
            pytest.param(
                (FormatString("a"), "x", 1),
                "'str' object is not an instance of 'FormatString'",
                id="first-bad-of-tuple",
            ),
            pytest.param(b"ab", "'int' object is not an instance of 'FormatString'", id="bytes"),
            pytest.param({"a": 1}, "'dict' object is not an instance of 'Sequence'", id="dict"),
            pytest.param(1, "'int' object is not an instance of 'Sequence'", id="int"),
            pytest.param(
                _CallerTypeErrorList([FormatString("a")]), "caller's own TypeError", id="caller"
            ),
            pytest.param(
                _QualnameRaises(),
                "'<failed to extract type name>' object is not an instance of 'Sequence'",
                id="metaclass-error-discarded",
            ),
        ],
    )
    def test_anything_else_is_refused(self, field: str, value: object, message: str) -> None:
        # Refused as PyO3 refuses any list[FormatString] argument, except a
        # str, whose message names both forms; a TypeError the caller's object
        # raises while it is read reaches the caller unchanged.
        with pytest.raises(TypeError) as excinfo:
            TemplateAttributeRequirement(name=FormatString("attr.x"), **{field: value})  # type: ignore[arg-type]
        assert str(excinfo.value) == message

    def test_an_iterable_that_is_not_a_sequence_is_refused_without_reading_it(self) -> None:
        # A generator is not a Sequence, so it is refused without being read;
        # an endless one would otherwise never return.
        read: list[int] = []

        def items() -> Iterator[FormatString]:
            for i in range(3):
                read.append(i)
                yield FormatString("a")

        with pytest.raises(TypeError) as excinfo:
            TemplateAttributeRequirement(name=FormatString("attr.x"), any_of=items())  # type: ignore[arg-type]
        assert str(excinfo.value) == "'generator' object is not an instance of 'Sequence'"
        assert read == []

    def test_an_endless_iterable_is_refused(self) -> None:
        # Run in a subprocess with a deadline: a call that iterated the
        # argument would never return, and ignores SIGINT, which would hang
        # the test run.
        code = (
            "import itertools\n"
            "from openjd.expr import FormatString\n"
            "from openjd.model._v1.template import TemplateAttributeRequirement\n"
            "try:\n"
            "    TemplateAttributeRequirement(name=FormatString('attr.x'), "
            "all_of=itertools.repeat(FormatString('a')))\n"
            "except TypeError as e:\n"
            "    print(e)\n"
        )
        done = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, timeout=20
        )
        assert done.returncode == 0, done.stderr
        assert done.stdout.strip() == "'repeat' object is not an instance of 'Sequence'"

    def test_each_argument_fills_its_own_field(self) -> None:
        req = TemplateAttributeRequirement(
            name=FormatString("attr.x"),
            any_of=[FormatString("a")],
            all_of=FormatString("{{ ['b'] }}"),
        )
        assert isinstance(req.any_of, list)
        assert [v.raw() for v in req.any_of] == ["a"]
        assert isinstance(req.all_of, FormatString)
        assert req.all_of.raw() == "{{ ['b'] }}"


class TestJobSideTypeDetails:
    """Each value, name, repr, hash and pickle of the job-side types."""

    def test_values_equal_compares_the_values_by_type_and_text(self) -> None:
        def values_for(seats: int, scale: str) -> EnvironmentParameterValues:
            template = copy.deepcopy(_JOB_TEMPLATE)
            template["steps"][0]["dependencies"][0]["parameters"] = {
                "Seats": seats,
                "Scale": scale,
            }
            job = create_job(job_template=_job_template(template), job_parameter_values={})
            values = job.steps[0].environment_parameters_for(document=_JT, environment="Lic")
            assert values is not None
            return values

        written = values_for(4, "3.10")
        assert written.values_equal(values_for(4, "3.10")) is True
        # A FLOAT by the text it was written with, an INT by its value.
        assert written.values_equal(values_for(4, "3.1")) is False
        assert written.values_equal(values_for(5, "3.10")) is False
        # Document and Environment name are not compared.
        renamed = EnvironmentParameterValues(
            document=_CONDA, environment="Other", values=written.values
        )
        assert renamed != written
        assert renamed.values_equal(written) is True

        # The same text under another type is a different value.
        def one(type_name: str) -> EnvironmentParameterValues:
            entry = [{"name": "Seats", "type": type_name, "value": "4"}]
            return EnvironmentParameterValues(
                document=_JT,
                environment="Lic",
                values=SerializedSymbolTable.from_json_str(json.dumps(entry)),
            )

        assert one("int").values_equal(one("int")) is True
        assert one("int").values_equal(one("string")) is False

    def test_environment_ref_fields_and_hash(self) -> None:
        ref = EnvironmentRef(document=_CONDA, environment="Conda")
        assert (ref.document, ref.environment) == (_CONDA, "Conda")
        again = EnvironmentRef(document=_CONDA, environment="Conda")
        assert hash(again) == hash(ref)
        assert {again, ref} == {ref}
        assert ref != EnvironmentRef(document=_CONDA, environment="Other")

    def test_an_environments_discarded_host_requirement_names_the_environment(self) -> None:
        template = {
            "specificationVersion": "jobtemplate-2023-09",
            "extensions": _EXTS,
            "name": "J",
            "jobEnvironments": [
                {
                    "name": "G",
                    "hostRequirements": {"attributes": [{"name": "attr.x", "anyOf": "{{ None }}"}]},
                    "variables": {"A": "1"},
                }
            ],
            "steps": [{"name": "S", "script": _ON_RUN}],
        }
        step = create_job(job_template=_job_template(template), job_parameter_values={}).steps[0]
        [discarded] = step.discarded_host_requirements
        assert discarded.environment == EnvironmentRef(document=_JT, environment="G")
        assert (discarded.kind, discarded.name) == (HostRequirementKind.ATTRIBUTE, "attr.x")
        assert repr(discarded) == (
            "DiscardedHostRequirement(environment=EnvironmentRef(document=Document.job_template(), "
            'environment="G"), kind=HostRequirementKind.ATTRIBUTE, name="attr.x")'
        )

    def test_a_discarded_amount_and_an_optional_entry_read_from_json(self) -> None:
        step = deserialize_step(
            {
                "name": "S",
                "resolvedSymTab": [],
                "script": _ON_RUN,
                "discardedHostRequirements": [{"kind": "AMOUNT", "name": "amount.worker.gpu"}],
                "environmentStatuses": {
                    "environments": [],
                    "optionalEntriesNotFound": [
                        {"stepTemplateDependencyIndex": 2, "environment": "X"}
                    ],
                },
            }
        )
        [discarded] = step.discarded_host_requirements
        assert discarded.kind == HostRequirementKind.AMOUNT
        assert discarded.kind.name == "AMOUNT"
        assert repr(discarded) == (
            "DiscardedHostRequirement(environment=None, kind=HostRequirementKind.AMOUNT, "
            'name="amount.worker.gpu")'
        )
        assert step.environment_statuses is not None
        [missing] = step.environment_statuses.optional_entries_not_found
        assert (missing.step_template_dependency_index, missing.environment) == (2, "X")
        assert repr(missing) == (
            'OptionalEntryNotFound(step_template_dependency_index=2, environment="X")'
        )

    def test_status_rows_hash_by_value(self) -> None:
        def statuses() -> Any:
            job = create_job(job_template=_job_template(), job_parameter_values={})
            return job.steps[1].environment_statuses

        first, second = statuses(), statuses()
        assert first is not None and second is not None
        assert hash(first) == hash(second)
        assert {first, second} == {first}
        for a, b in zip(first.environments, second.environments):
            assert hash(a) == hash(b)
            assert {a, b} == {a}
        [missing_a] = first.optional_entries_not_found
        [missing_b] = second.optional_entries_not_found
        assert hash(missing_a) == hash(missing_b)
        assert {missing_a, missing_b} == {missing_a}

    def test_a_superseding_environment_hashes_by_value(self) -> None:
        template = {
            "specificationVersion": "jobtemplate-2023-09",
            "extensions": _EXTS,
            "name": "J",
            "jobEnvironments": [
                {"name": "G1", "exclusiveGroup": "g", "variables": {"A": "1"}},
                {"name": "G2", "exclusiveGroup": "g", "variables": {"A": "2"}},
            ],
            "steps": [{"name": "S", "script": _ON_RUN}],
        }

        def superseding() -> Any:
            job = create_job(job_template=_job_template(template), job_parameter_values={})
            statuses = job.steps[0].environment_statuses
            assert statuses is not None
            return statuses.environments[1].superseded_by

        a, b = superseding(), superseding()
        assert a is not None and hash(a) == hash(b)
        assert {a, b} == {a}

    @pytest.mark.parametrize(
        "value, name",
        [
            *(
                (getattr(EnvironmentStatus, n), n)
                for n in (
                    "ENTERED",
                    "DECLINED",
                    "DISABLED",
                    "SUPERSEDED",
                    "NOT_KNOWN",
                    "UNRECOGNIZED",
                )
            ),
            *((getattr(EnvironmentScope, n), n) for n in ("ATTACHED", "JOB", "STEP")),
            *((getattr(HostRequirementKind, n), n) for n in ("ATTRIBUTE", "AMOUNT")),
        ],
        ids=lambda v: v if isinstance(v, str) else None,
    )
    def test_each_enum_member_has_its_name_repr_and_pickles(self, value: Any, name: str) -> None:
        assert value.name == name
        assert repr(value) == f"{type(value).__name__}.{name}"
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            assert pickle.loads(pickle.dumps(value, protocol=protocol)) == value

    def test_submission_warning_and_unlabeled_attachment_reprs(self) -> None:
        [warning] = check_environment_templates(job_template=_job_template())
        assert '"' not in warning.path + warning.message
        assert repr(warning) == (
            f'SubmissionWarning(path="{warning.path}", message="{warning.message}")'
        )
        assert warning.path == "steps[1] -> dependencies[0] -> environment"
        assert repr(AttachedEnvironmentTemplate(template=_env_template())) == (
            "AttachedEnvironmentTemplate(label=None)"
        )

    def test_the_validation_context_limits_the_checks(self) -> None:
        job_template = _job_template()
        limited = ValidationContext(
            job_template.profile, caller_limits=CallerLimits(max_eval_operations=1)
        )
        assert (
            check_environment_templates(
                job_template=job_template, environment_templates=[_env_template()]
            )
            == []
        )
        with pytest.raises(ModelValidationError) as excinfo:
            check_environment_templates(
                job_template=job_template,
                environment_templates=[_env_template()],
                validation_context=limited,
            )
        assert str(excinfo.value) == (
            "1 validation error for Submission\n"
            "EnvironmentTemplate[0] -> environment -> variables -> P:\n"
            "\tFailed to parse interpolation expression at [0, 21]. "
            "Expression operation count (2) exceeded limit (1)\n"
            "  Env.Param.Pkgs[0]\n"
            "  ~~~~~~~~~~^~~~"
        )

    def test_the_checks_read_only_the_caller_limits_of_the_context(self) -> None:
        # check_environment_templates and known_environment_statuses check
        # the Job Template under its own profile, as openjd-model does, so a
        # context create_job refuses (one without EXPR, which the Job
        # Template declares) is not an error there.
        job_template = _job_template()
        narrower = ValidationContext(
            ModelProfile(
                revision=job_template.profile.revision, extensions=[ModelExtension.ENV_PARAMS]
            )
        )
        with pytest.raises(ModelValidationError) as excinfo:
            create_job(
                job_template=job_template,
                job_parameter_values={},
                environment_templates=[_env_template()],
                validation_context=narrower,
            )
        assert str(excinfo.value) == (
            "create_job requires a context enabling every extension the template declares: "
            "missing EXPR. An application that does not support an extension should reject "
            "the template at decode via its supported-extensions list."
        )
        kwargs: dict[str, Any] = dict(
            job_template=job_template,
            environment_templates=[_env_template()],
        )
        assert check_environment_templates(**kwargs, validation_context=narrower) == []
        assert [
            _rows(s) for s in known_environment_statuses(**kwargs, validation_context=narrower)
        ] == [_rows(s) for s in known_environment_statuses(**kwargs)]

    def test_known_environment_statuses_reads_the_caller_limits(self) -> None:
        # A Step let binding over max_eval_operations leaves the Step no
        # fixed set, so its rows are NOT_KNOWN; with the Job Template's own
        # limits they are ENTERED.
        template: dict[str, Any] = {
            "specificationVersion": "jobtemplate-2023-09",
            "extensions": _EXTS,
            "name": "J",
            "jobEnvironments": [
                {"name": "E", "activation": "ON_REQUEST", "variables": {"A": "1"}},
                {"name": "F", "enableIf": "len(Job.EnvNames) + 1 > 2", "variables": {"A": "1"}},
            ],
            "steps": [
                {
                    "name": "S",
                    "let": ["x = len(Job.EnvNames) + 1 + 2 + 3"],
                    "dependencies": [{"environment": "E", "enableIf": "x > 0"}],
                    "script": _ON_RUN,
                }
            ],
        }
        job_template = _job_template(template)

        def statuses(context: Optional[ValidationContext]) -> list[list[Any]]:
            return [
                [(r.environment, r.status) for r in s.environments]
                for s in known_environment_statuses(
                    job_template=job_template, validation_context=context
                )
            ]

        entered = [[("E", EnvironmentStatus.ENTERED), ("F", EnvironmentStatus.ENTERED)]]
        assert statuses(None) == entered
        limited = ValidationContext(
            job_template.profile, caller_limits=CallerLimits(max_eval_operations=1)
        )
        assert statuses(limited) == [
            [("E", EnvironmentStatus.NOT_KNOWN), ("F", EnvironmentStatus.NOT_KNOWN)]
        ]
        # Without the let, an environment: entry's enableIf over the limit
        # does the same; an Environment's own enableIf over the limit reads
        # ENTERED, and check_environment_templates raises for it.
        template["steps"][0].pop("let")
        template["steps"][0]["dependencies"][0]["enableIf"] = "len(Job.EnvNames) + 1 + 2 + 3 > 0"
        job_template = _job_template(template)
        limited = ValidationContext(
            job_template.profile, caller_limits=CallerLimits(max_eval_operations=1)
        )
        assert statuses(limited) == [
            [("E", EnvironmentStatus.NOT_KNOWN), ("F", EnvironmentStatus.NOT_KNOWN)]
        ]
        template["steps"][0].pop("dependencies")
        job_template = _job_template(template)
        limited = ValidationContext(
            job_template.profile, caller_limits=CallerLimits(max_eval_operations=1)
        )
        assert statuses(limited) == [[("F", EnvironmentStatus.ENTERED)]]
        with pytest.raises(ModelValidationError) as excinfo:
            check_environment_templates(job_template=job_template, validation_context=limited)
        assert str(excinfo.value) == (
            "1 validation error for JobTemplate\njobEnvironments[1] -> enableIf:\n"
            "\tcould not be evaluated: Expression operation count (2) exceeded limit (1). "
            "Evaluated for Step 'S'.\n"
            "  len(Job.EnvNames) + 1 > 2\n"
            "  ^~~~~~~~~~~~~~~~~"
        )

    def test_environment_parameter_values_keeps_each_argument(self) -> None:
        values = SerializedSymbolTable.from_json_str(
            '[{"name":"Pkgs","type":"list[string]","value":["a"]}]'
        )
        built = EnvironmentParameterValues(document=_CONDA, environment="Conda", values=values)
        assert (built.document, built.environment) == (_CONDA, "Conda")
        assert built.values.to_json_str() == values.to_json_str()
        assert built != EnvironmentParameterValues(document=_JT, environment="Conda", values=values)

    def test_a_range_expr_value_compares_by_the_integers_it_denotes(self) -> None:
        def values_of(text: str) -> EnvironmentParameterValues:
            entry = [{"name": "Frames", "type": "range_expr", "value": text}]
            return EnvironmentParameterValues(
                document=_JT,
                environment="E",
                values=SerializedSymbolTable.from_json_str(json.dumps(entry)),
            )

        assert values_of("1-3").values_equal(values_of("3,2,1")) is True
        assert values_of("1-3").values_equal(values_of("1-4")) is False

    def test_discarded_host_requirements_are_in_step_then_environment_order(self) -> None:
        def attributes(*names: str) -> dict[str, Any]:
            return {"attributes": [{"name": n, "anyOf": "{{ None }}"} for n in names]}

        template = {
            "specificationVersion": "jobtemplate-2023-09",
            "extensions": _EXTS,
            "name": "J",
            "jobEnvironments": [
                {"name": "G1", "hostRequirements": attributes("attr.g1"), "variables": {"A": "1"}},
                {
                    "name": "G2",
                    "hostRequirements": attributes("attr.g2a", "attr.g2b"),
                    "variables": {"A": "1"},
                },
            ],
            "steps": [
                {
                    "name": "S",
                    "hostRequirements": attributes("attr.s1", "attr.s2"),
                    "script": _ON_RUN,
                }
            ],
        }
        step = create_job(job_template=_job_template(template), job_parameter_values={}).steps[0]
        assert [
            (None if d.environment is None else d.environment.environment, d.name)
            for d in step.discarded_host_requirements
        ] == [
            (None, "attr.s1"),
            (None, "attr.s2"),
            ("G1", "attr.g1"),
            ("G2", "attr.g2a"),
            ("G2", "attr.g2b"),
        ]

    def test_an_attached_environment_supersedes_with_attached_scope(self) -> None:
        env_template = {
            "specificationVersion": "environment-2023-09",
            "extensions": _EXTS,
            "environment": {"name": "A", "exclusiveGroup": "g", "variables": {"X": "1"}},
        }
        template = {
            "specificationVersion": "jobtemplate-2023-09",
            "extensions": _EXTS,
            "name": "J",
            "jobEnvironments": [{"name": "B", "exclusiveGroup": "g", "variables": {"X": "2"}}],
            "steps": [{"name": "S", "script": _ON_RUN}],
        }
        attached = Document.environment_template(index=0, label="a.yaml")
        job = create_job(
            job_template=_job_template(template),
            job_parameter_values={},
            environment_templates=[
                AttachedEnvironmentTemplate(template=_env_template(env_template), label="a.yaml")
            ],
        )
        statuses = job.steps[0].environment_statuses
        assert statuses is not None
        a, b = statuses.environments
        assert (a.scope, a.status) == (EnvironmentScope.ATTACHED, EnvironmentStatus.ENTERED)
        assert b.status == EnvironmentStatus.SUPERSEDED
        assert b.superseded_by is not None
        assert (b.superseded_by.document, b.superseded_by.environment) == (attached, "A")
        assert b.superseded_by.scope == EnvironmentScope.ATTACHED

    def test_an_attachment_compares_by_identity_and_does_not_pickle(self) -> None:
        attached = AttachedEnvironmentTemplate(template=_env_template(), label="x")
        assert operator.eq(attached, attached)
        assert attached != AttachedEnvironmentTemplate(template=_env_template(), label="x")
        with pytest.raises(TypeError) as excinfo:
            pickle.dumps(attached)
        assert str(excinfo.value) == (
            "cannot pickle 'openjd.model._v1.template.AttachedEnvironmentTemplate' object"
        )

    def test_a_warning_path_names_its_document_when_a_template_is_attached(self) -> None:
        template = copy.deepcopy(_JOB_TEMPLATE)
        template["steps"][1]["dependencies"][0]["environment"] = "Missing"
        [bare] = check_environment_templates(
            job_template=_job_template(template), environment_templates=[]
        )
        assert bare.path == "steps[1] -> dependencies[0] -> environment"
        [attached] = check_environment_templates(
            job_template=_job_template(template),
            environment_templates=[
                AttachedEnvironmentTemplate(template=_env_template(), label="other.yaml")
            ],
        )
        assert attached.path == "JobTemplate -> steps[1] -> dependencies[0] -> environment"
        assert str(attached) == f"{attached.path}: {attached.message}"
        assert attached.message == (
            "names Environment 'Missing', which is not a jobEnvironments entry of the Job "
            "Template, and none of the attached Environment Templates (other.yaml) defines "
            "it. The entry has 'required: false', so it has no effect (Template Schemas "
            "§3.2.1 item 2)."
        )

    def test_a_submission_warning_is_not_hashable(self) -> None:
        [warning] = check_environment_templates(
            job_template=_job_template(), environment_templates=[]
        )
        with pytest.raises(TypeError) as excinfo:
            hash(warning)
        assert str(excinfo.value) == "unhashable type: 'openjd.model._v1.job.SubmissionWarning'"


@pytest.mark.parametrize("where", ["step", "step-environment"])
@pytest.mark.parametrize(
    "value, error",
    [
        pytest.param(None, "missing field `resolvedSymTab`", id="missing"),
        pytest.param(
            "null",
            "invalid type: null, expected a JSON array of symbol table entries for `resolvedSymTab`",
            id="null",
        ),
        pytest.param(
            "{}",
            "invalid type: map, expected a JSON array of symbol table entries for `resolvedSymTab`",
            id="map",
        ),
        pytest.param(
            "5",
            "invalid type: a number, expected a JSON array of symbol table entries for "
            "`resolvedSymTab`",
            id="number",
        ),
        pytest.param(
            '"x"',
            'invalid type: string "x", expected a JSON array of symbol table entries for '
            "`resolvedSymTab`",
            id="string",
        ),
    ],
)
def test_each_resolved_symtab_of_a_step_must_be_a_symbol_table_array(
    where: str, value: Optional[str], error: str
) -> None:
    # deserialize_step refuses a Step, or a Step Environment, whose
    # resolvedSymTab is missing or not a JSON array, naming the field.
    step: dict[str, Any] = {
        "name": "S",
        "resolvedSymTab": [],
        "script": _ON_RUN,
        "stepEnvironments": [{"name": "E", "variables": {"A": "1"}, "resolvedSymTab": []}],
    }
    target = step if where == "step" else step["stepEnvironments"][0]
    del target["resolvedSymTab"]
    if value is not None:
        target["resolvedSymTab"] = json.loads(value)
    with pytest.raises(ValueError) as excinfo:
        deserialize_step(step)
    assert str(excinfo.value).startswith(f"failed to deserialize Step: {error} at line ")


def test_caller_limits_has_no_env_params_opt_in() -> None:
    with pytest.raises(TypeError) as excinfo:
        CallerLimits(accept_unreleased_env_params=True)  # type: ignore[call-arg]
    assert str(excinfo.value) == (
        "CallerLimits.__new__() got an unexpected keyword argument 'accept_unreleased_env_params'"
    )
    assert not hasattr(CallerLimits(), "accept_unreleased_env_params")


class _InterruptingList(list):  # type: ignore[type-arg]
    def __iter__(self) -> Iterator[Any]:
        yield FormatString("a")
        raise KeyboardInterrupt


class _OutOfMemoryList(list):  # type: ignore[type-arg]
    def __iter__(self) -> Iterator[Any]:
        raise MemoryError("iter oom")


class _InterruptingSequence(collections.abc.Sequence):  # type: ignore[type-arg]
    def __len__(self) -> int:
        return 2

    def __getitem__(self, index: Any) -> Any:
        if index == 1:
            raise KeyboardInterrupt
        return FormatString("a")


class _StoppingSequence(collections.abc.Sequence):  # type: ignore[type-arg]
    # collections.abc.Sequence's __iter__ is a generator over __getitem__, so
    # a StopIteration raised here becomes a RuntimeError (PEP 479).
    def __len__(self) -> int:
        return 2

    def __getitem__(self, index: Any) -> Any:
        if index == 1:
            raise StopIteration
        return FormatString("a")


@pytest.mark.parametrize("field", ["any_of", "all_of"])
@pytest.mark.parametrize(
    "value, raised",
    [
        pytest.param(_InterruptingList(), KeyboardInterrupt, id="list-subclass-interrupt"),
        pytest.param(_StoppingSequence(), RuntimeError, id="sequence-stop-iteration"),
        pytest.param(_GeneratorStopsList(), RuntimeError, id="generator-stop-iteration"),
        pytest.param(_OutOfMemoryList(), MemoryError, id="list-subclass-memory-error"),
        pytest.param(_InterruptingSequence(), KeyboardInterrupt, id="sequence-interrupt"),
    ],
)
def test_an_error_reading_the_attribute_values_propagates(
    field: str, value: object, raised: type[BaseException]
) -> None:
    # An error the caller's object raises while its values are read
    # propagates; test_anything_else_is_refused covers the caller's own
    # TypeError, and this test the errors that are not a TypeError.
    with pytest.raises(raised):
        TemplateAttributeRequirement(name=FormatString("attr.x"), **{field: value})  # type: ignore[arg-type]


class _NameRaisesMeta(type):
    @property
    def __name__(cls) -> str:  # type: ignore[override]
        raise ValueError("name read")


class _NameRaises(metaclass=_NameRaisesMeta):
    pass


def test_an_environment_templates_item_is_named_by_its_qualified_name() -> None:
    # The message names the item's type by __qualname__, as PyO3's messages
    # do, not by __name__.
    with pytest.raises(TypeError) as excinfo:
        merge_job_parameter_definitions(
            job_template=_job_template(), environment_templates=[_NameRaises()]  # type: ignore[list-item]
        )
    assert str(excinfo.value) == (
        "each environment_templates item must be an EnvironmentTemplate or an "
        "AttachedEnvironmentTemplate, got _NameRaises"
    )
    # Reading __qualname__ is a getattr on the type, so an error the caller's
    # metaclass raises there propagates in place of the TypeError.
    with pytest.raises(ValueError) as value_error:
        merge_job_parameter_definitions(
            job_template=_job_template(), environment_templates=[_QualnameRaises()]  # type: ignore[list-item]
        )
    assert str(value_error.value) == "qualname read"
