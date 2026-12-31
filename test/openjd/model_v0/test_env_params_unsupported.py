# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""The pure-Python model does not support ``ENV_PARAMS`` (RFC 0010).

Decoding a template that lists it fails with the unsupported-extension
error, also when the caller's ``supported_extensions`` names it. The
Rust-backed ``openjd.model._v1`` supports it; see
``test/openjd/model_v1/test_env_params.py``.
"""

from __future__ import annotations

from typing import Any

import pytest

from openjd.model import (
    DecodeValidationError,
    decode_environment_template,
    decode_job_template,
)
from openjd.model.v2023_09 import ExtensionName
from openjd.model.v2023_09._model import OpenJDModel_v2023_09

_JOB_TEMPLATE: dict[str, Any] = {
    "specificationVersion": "jobtemplate-2023-09",
    "extensions": ["EXPR", "ENV_PARAMS"],
    "name": "J",
    "steps": [{"name": "S", "script": {"actions": {"onRun": {"command": "echo"}}}}],
}

_ENV_TEMPLATE: dict[str, Any] = {
    "specificationVersion": "environment-2023-09",
    "extensions": ["ENV_PARAMS"],
    "environment": {"name": "E", "variables": {"A": "b"}},
}


def test_env_params_is_not_an_extension_name() -> None:
    assert "ENV_PARAMS" not in {e.value for e in ExtensionName}
    assert "ENV_PARAMS" not in OpenJDModel_v2023_09.supported_extension_names()


@pytest.mark.parametrize(
    "supported_extensions",
    [
        ["EXPR", "ENV_PARAMS"],
        list(OpenJDModel_v2023_09.supported_extension_names()) + ["ENV_PARAMS"],
    ],
)
def test_a_job_template_that_lists_env_params_is_rejected(
    supported_extensions: list[str],
) -> None:
    with pytest.raises(DecodeValidationError) as excinfo:
        decode_job_template(template=_JOB_TEMPLATE, supported_extensions=supported_extensions)
    assert str(excinfo.value) == (
        "1 validation errors for JobTemplate\n"
        "extensions:\n\tUnsupported extension names: ENV_PARAMS"
    )


def test_an_environment_template_that_lists_env_params_is_rejected() -> None:
    with pytest.raises(DecodeValidationError) as excinfo:
        decode_environment_template(template=_ENV_TEMPLATE, supported_extensions=["ENV_PARAMS"])
    assert str(excinfo.value) == (
        "1 validation errors for EnvironmentTemplate\n"
        "extensions:\n\tUnsupported extension names: ENV_PARAMS"
    )
