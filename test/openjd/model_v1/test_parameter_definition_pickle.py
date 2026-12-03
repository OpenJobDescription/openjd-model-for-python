# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Every ``Job*ParameterDefinition`` and ``EnvironmentParameterDefinition``
pickles through its template form, and so does an Environment that holds
``env_parameter_definitions``."""

from __future__ import annotations

import json
import pickle
from typing import Any

import pytest

from openjd._openjd_rs import (
    CallerLimits,
    EnvironmentParameterDefinition,
    FormatString,
    TemplateEnvironment,
    decode_job_template,
)

_UI = {"label": "L", "groupLabel": "G"}

# Each definition sets every field its type has, so a field that pickle
# drops makes the template form differ from the input.
_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "S",
        "type": "STRING",
        "description": "d",
        "default": "a",
        "allowedValues": ["a", "b"],
        "minLength": 1,
        "maxLength": 5,
        "userInterface": {"control": "DROPDOWN_LIST", **_UI},
    },
    {
        "name": "I",
        "type": "INT",
        "description": "d",
        "default": 2,
        "allowedValues": [1, 2],
        "minValue": 1,
        "maxValue": 5,
        "userInterface": {"control": "DROPDOWN_LIST", **_UI},
    },
    {
        "name": "I2",
        "type": "INT",
        "minValue": 1,
        "userInterface": {"control": "SPIN_BOX", "singleStepDelta": 2, **_UI},
    },
    {
        "name": "F",
        "type": "FLOAT",
        "description": "d",
        "default": "1.50",
        "minValue": "0.50",
        "maxValue": 9.5,
        "userInterface": {"control": "SPIN_BOX", "decimals": 2, "singleStepDelta": "0.25", **_UI},
    },
    {"name": "F2", "type": "FLOAT", "default": 1.0, "allowedValues": ["1.0", 2.5]},
    {
        "name": "P",
        "type": "PATH",
        "description": "d",
        "default": "a/b",
        "minLength": 1,
        "maxLength": 9,
        "objectType": "FILE",
        "dataFlow": "IN",
        "userInterface": {
            "control": "CHOOSE_INPUT_FILE",
            "fileFilters": [{"label": "Images", "patterns": ["*.png"]}],
            "fileFilterDefault": {"label": "All", "patterns": ["*"]},
            **_UI,
        },
    },
    {
        "name": "B",
        "type": "BOOL",
        "description": "d",
        "default": True,
        "userInterface": {"control": "CHECK_BOX", **_UI},
    },
    {
        "name": "R",
        "type": "RANGE_EXPR",
        "description": "d",
        "default": "1-5",
        "minLength": 1,
        "maxLength": 10,
        "userInterface": {"control": "LINE_EDIT", **_UI},
    },
    {
        "name": "LS",
        "type": "LIST[STRING]",
        "description": "d",
        "default": ["a"],
        "minLength": 1,
        "maxLength": 3,
        "item": {"allowedValues": ["a", "b"], "minLength": 1, "maxLength": 2},
        "userInterface": {"control": "LINE_EDIT_LIST", **_UI},
    },
    {
        "name": "LP",
        "type": "LIST[PATH]",
        "description": "d",
        "objectType": "DIRECTORY",
        "dataFlow": "OUT",
        "default": ["a"],
        "minLength": 1,
        "maxLength": 3,
        "item": {"minLength": 1, "maxLength": 9},
        "userInterface": {
            "control": "CHOOSE_DIRECTORY_LIST",
            "fileFilters": [{"label": "All", "patterns": ["*"]}],
            **_UI,
        },
    },
    {
        "name": "LI",
        "type": "LIST[INT]",
        "description": "d",
        "default": [1, 2],
        "minLength": 1,
        "maxLength": 3,
        "item": {"allowedValues": [1, 2, 3], "minValue": 1, "maxValue": 3},
        "userInterface": {"control": "SPIN_BOX_LIST", "singleStepDelta": 1, **_UI},
    },
    {
        "name": "LF",
        "type": "LIST[FLOAT]",
        "description": "d",
        "default": ["1.50", 2.0],
        "minLength": 1,
        "maxLength": 3,
        "item": {"minValue": "0.5", "maxValue": 3.0},
        "userInterface": {
            "control": "SPIN_BOX_LIST",
            "decimals": 1,
            "singleStepDelta": 0.5,
            **_UI,
        },
    },
    {
        "name": "LF2",
        "type": "LIST[FLOAT]",
        "item": {"allowedValues": [1.5, "2.50"]},
    },
    {
        "name": "LB",
        "type": "LIST[BOOL]",
        "description": "d",
        "default": [True, False],
        "minLength": 1,
        "maxLength": 3,
        "userInterface": {"control": "CHECK_BOX_LIST", **_UI},
    },
    {
        "name": "LL",
        "type": "LIST[LIST[INT]]",
        "description": "d",
        "default": [[1, 2]],
        "minLength": 1,
        "maxLength": 3,
        "item": {"minLength": 1, "maxLength": 2, "item": {"minValue": 0, "maxValue": 9}},
        "userInterface": {"control": "HIDDEN", **_UI},
    },
]


def _decoded() -> list[Any]:
    template = {
        "specificationVersion": "jobtemplate-2023-09",
        "extensions": ["EXPR"],
        "name": "J",
        "parameterDefinitions": _DEFINITIONS,
        "steps": [{"name": "S", "script": {"actions": {"onRun": {"command": "true"}}}}],
    }
    definitions = decode_job_template(
        template=template, supported_extensions=["EXPR"]
    ).parameterDefinitions
    assert definitions is not None
    return list(definitions)


def _template_form(obj: Any) -> Any:
    return json.loads(obj.__reduce__()[1][0])


@pytest.mark.parametrize("index", range(len(_DEFINITIONS)), ids=[d["name"] for d in _DEFINITIONS])
def test_a_job_parameter_definition_pickles_with_every_field(index: int) -> None:
    definition = _decoded()[index]
    assert _template_form(definition) == _DEFINITIONS[index]
    loaded = pickle.loads(pickle.dumps(definition))
    assert type(loaded) is type(definition)
    assert _template_form(loaded) == _DEFINITIONS[index]
    assert repr(loaded) == repr(definition)


def test_a_float_default_keeps_its_spelling() -> None:
    loaded = pickle.loads(pickle.dumps(_decoded()[3]))
    assert loaded.default == 1.5
    assert _template_form(loaded)["default"] == "1.50"


@pytest.mark.parametrize(
    "definition",
    [
        pytest.param(
            {"name": "P", "type": "INT", "default": "{{Param.X}}", "minValue": 1}, id="fs"
        ),
        pytest.param({"name": "P", "type": "STRING", "default": "plain"}, id="literal"),
        pytest.param({"name": "P", "type": "LIST[STRING]", "default": ["{{X}}"]}, id="list"),
        pytest.param({"name": "P", "type": "PATH", "allowedValues": ["a", "b"]}, id="no default"),
    ],
)
def test_an_environment_parameter_definition_pickles(definition: dict[str, Any]) -> None:
    d = EnvironmentParameterDefinition(definition)
    loaded = pickle.loads(pickle.dumps(d))
    assert _template_form(loaded) == definition
    assert (loaded.name, loaded.type_name) == (d.name, d.type_name)
    if isinstance(d.default, FormatString):
        assert isinstance(loaded.default, FormatString)
        assert loaded.default.raw() == d.default.raw()
    else:
        assert loaded.default == d.default


def test_an_environment_with_definitions_pickles() -> None:
    env = TemplateEnvironment(
        name="E",
        env_parameter_definitions=[
            EnvironmentParameterDefinition({"name": "P", "type": "INT", "default": 1}),
            EnvironmentParameterDefinition(
                {"name": "Q", "type": "STRING", "default": "{{Param.X}}"}
            ),
        ],
    )
    loaded = pickle.loads(pickle.dumps(env))
    defs = loaded.env_parameter_definitions
    assert defs is not None
    assert [_template_form(d) for d in defs] == [
        {"name": "P", "type": "INT", "default": 1},
        {"name": "Q", "type": "STRING", "default": "{{Param.X}}"},
    ]


def test_a_decoded_job_environment_with_definitions_pickles() -> None:
    template = {
        "specificationVersion": "jobtemplate-2023-09",
        "extensions": ["EXPR", "ENV_PARAMS"],
        "name": "J",
        "jobEnvironments": [
            {
                "name": "E",
                "variables": {"A": "b"},
                "envParameterDefinitions": [{"name": "N", "type": "INT", "default": 2}],
            }
        ],
        "steps": [{"name": "S", "script": {"actions": {"onRun": {"command": "true"}}}}],
    }
    jt = decode_job_template(
        template=template,
        supported_extensions=["EXPR", "ENV_PARAMS"],
        caller_limits=CallerLimits(accept_unreleased_env_params=True),
    )
    assert jt.jobEnvironments is not None
    loaded = pickle.loads(pickle.dumps(jt.jobEnvironments[0]))
    assert loaded.env_parameter_definitions is not None
    assert [_template_form(d) for d in loaded.env_parameter_definitions] == [
        {"name": "N", "type": "INT", "default": 2}
    ]
