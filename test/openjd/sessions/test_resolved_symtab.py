# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Which symbol table an environment's actions resolve against when the caller
gives no ``resolved_symtab``, through openjd-sessions 0.12.1.

openjd-rs#632 changed both calls:

- ``exit_environment`` with no ``resolved_symtab`` resolves ``onExit`` against
  the table the environment was entered with. Before, it built a table from
  the session's job parameter values, so an exit after an enter with an
  explicit table saw different values, or failed when the session had no
  value for the parameter.
- ``enter_environment`` with no ``resolved_symtab`` resolves an ``Environment``
  from ``create_job`` against the environment's own table, so ``Job.Name``
  works in its ``variables``, ``onEnter`` and ``onExit``. Before, the enter
  failed with ``Undefined variable: 'Job.Name'``. An ``Environment`` from
  ``create_environment`` has no table of its own, so it still resolves
  against the job parameter values.

What ``exit_environment`` does with a ``resolved_symtab`` it can't use is in
``test_failed_actions.py``.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

import pytest

from openjd._openjd_rs import (
    ActionState,
    SerializedSymbolTable,
    Session,
    SessionState,
    SymbolTable,
    create_environment,
    create_job,
    decode_environment_template,
    decode_job_template,
    preprocess_job_parameters,
)


def _writer(out: Path, *fields: str) -> dict[str, Any]:
    """An action that appends ``fields``, joined by ``|``, as a line of ``out``."""
    code = "import sys; open(sys.argv[1], 'a').write('|'.join(sys.argv[2:]) + '\\n')"
    return {"command": sys.executable, "args": ["-c", code, str(out), *fields]}


def _settle(session: Session) -> None:
    deadline = time.monotonic() + 30
    while session.state == SessionState.RUNNING and time.monotonic() < deadline:
        time.sleep(0.05)
    assert session.state != SessionState.RUNNING, "action did not finish within 30s"


def _assert_succeeded(session: Session) -> None:
    status = session.action_status
    assert status is not None
    assert (status.state, status.fail_message) == (ActionState.SUCCESS, None)


def _param_x_environment(out: Path) -> Any:
    return create_environment(
        decode_environment_template(
            template={
                "specificationVersion": "environment-2023-09",
                "parameterDefinitions": [{"name": "X", "type": "STRING"}],
                "environment": {
                    "name": "E",
                    "script": {
                        "actions": {
                            "onEnter": _writer(out, "enter", "{{Param.X}}"),
                            "onExit": _writer(out, "exit", "{{Param.X}}"),
                        }
                    },
                },
            }
        )
    )


@pytest.mark.parametrize(
    "job_parameter_values",
    [
        pytest.param({"X": {"type": "STRING", "value": "from-session"}}, id="session has X"),
        pytest.param({}, id="session lacks X"),
    ],
)
def test_exit_without_a_table_uses_the_enter_time_table(
    tmp_path: Path, job_parameter_values: dict[str, Any]
) -> None:
    """Before openjd-rs#632 the exit read ``from-session`` when the session
    had a value for ``X``, and failed with ``Failed to resolve argument:
    Undefined variable: 'Param.X'.`` when it had none."""
    out = tmp_path / "out.txt"
    table = SymbolTable()
    table["Param.X"] = "from-table"
    session = Session(
        session_id="s",
        job_parameter_values=job_parameter_values,
        session_root_directory=str(tmp_path),
    )
    try:
        identifier = session.enter_environment(
            environment=_param_x_environment(out),
            resolved_symtab=SerializedSymbolTable.from_symtab(table),
        )
        _settle(session)
        _assert_succeeded(session)
        session.exit_environment(identifier=identifier)
        _settle(session)
        _assert_succeeded(session)
        assert out.read_text() == "enter|from-table\nexit|from-table\n"
    finally:
        session.cleanup()


def test_a_job_environment_entered_without_a_table_resolves_job_name(tmp_path: Path) -> None:
    out = tmp_path / "out.txt"
    job_template = decode_job_template(
        supported_extensions=["EXPR"],
        template={
            "specificationVersion": "jobtemplate-2023-09",
            "name": "TJ",
            "extensions": ["EXPR"],
            "parameterDefinitions": [{"name": "P", "type": "STRING", "default": "pv"}],
            "jobEnvironments": [
                {
                    "name": "JE",
                    "variables": {"V": "{{Job.Name}}"},
                    "script": {
                        "actions": {
                            "onEnter": _writer(out, "enter", "{{Job.Name}}", "{{Param.P}}"),
                            "onExit": _writer(out, "exit", "{{Job.Name}}", "{{Param.P}}"),
                        }
                    },
                }
            ],
            "steps": [{"name": "S", "script": {"actions": {"onRun": {"command": "true"}}}}],
        },
    )
    job_environments = create_job(
        job_template=job_template, job_parameter_values={}
    ).job_environments
    assert job_environments is not None
    environment = job_environments[0]
    session = Session(
        session_id="s",
        job_parameter_values={"P": {"type": "STRING", "value": "pv"}},
        session_root_directory=str(tmp_path),
    )
    try:
        identifier = session.enter_environment(environment=environment)
        _settle(session)
        _assert_succeeded(session)
        session.exit_environment(identifier=identifier)
        _settle(session)
        _assert_succeeded(session)
        assert out.read_text() == "enter|TJ|pv\nexit|TJ|pv\n"
    finally:
        session.cleanup()


def test_a_step_environment_needs_the_step_table_for_job_name(tmp_path: Path) -> None:
    """A Step Environment from ``create_job`` has no table of its own (unchanged
    by openjd-rs#632), so entered without one ``Job.Name`` is undefined.
    ``step.resolved_symtab`` resolves it."""
    out = tmp_path / "out.txt"
    job_template = decode_job_template(
        supported_extensions=["EXPR"],
        template={
            "specificationVersion": "jobtemplate-2023-09",
            "name": "TJ",
            "extensions": ["EXPR"],
            "steps": [
                {
                    "name": "S",
                    "stepEnvironments": [
                        {
                            "name": "SE",
                            "script": {
                                "actions": {"onEnter": _writer(out, "enter", "{{Job.Name}}")}
                            },
                        }
                    ],
                    "script": {"actions": {"onRun": {"command": "true"}}},
                }
            ],
        },
    )
    step = create_job(job_template=job_template, job_parameter_values={}).steps[0]
    assert step.step_environments is not None
    environment = step.step_environments[0]
    session = Session(session_id="s", job_parameter_values={}, session_root_directory=str(tmp_path))
    try:
        session.enter_environment(environment=environment)
        _settle(session)
        status = session.action_status
        assert status is not None
        assert (status.state, status.fail_message) == (
            ActionState.FAILED,
            "Failed to resolve argument: Undefined variable: 'Job.Name'.\n  Job.Name\n  ~~~~^~~~",
        )
    finally:
        session.cleanup()
    session = Session(
        session_id="s2", job_parameter_values={}, session_root_directory=str(tmp_path)
    )
    try:
        session.enter_environment(environment=environment, resolved_symtab=step.resolved_symtab)
        _settle(session)
        _assert_succeeded(session)
        assert out.read_text() == "enter|TJ\n"
    finally:
        session.cleanup()


def test_a_standalone_environment_entered_without_a_table_uses_the_job_parameters(
    tmp_path: Path,
) -> None:
    """``create_environment`` builds no table, so the session's job parameter
    values are what the environment sees, on enter and on exit."""
    out = tmp_path / "out.txt"
    session = Session(
        session_id="s",
        job_parameter_values={"X": {"type": "STRING", "value": "from-session"}},
        session_root_directory=str(tmp_path),
    )
    try:
        identifier = session.enter_environment(environment=_param_x_environment(out))
        _settle(session)
        _assert_succeeded(session)
        session.exit_environment(identifier=identifier)
        _settle(session)
        _assert_succeeded(session)
        assert out.read_text() == "enter|from-session\nexit|from-session\n"
    finally:
        session.cleanup()


def test_an_environment_template_wrap_hook_sees_its_own_parameters(tmp_path: Path) -> None:
    """A wrap hook reads its own ``Param.*`` from the wrap Environment's table.
    Since openjd-rs#632 a Job Environment from ``create_job`` is entered with
    its own filtered table, so a wrap Environment with no table of its own
    lost ``Param.Prefix`` and the enter failed with ``Undefined variable:
    'Param.Prefix'``. ``create_environment(..., job_parameter_values=...)``
    gives the wrap Environment the table ``openjd run`` gives it."""
    out = tmp_path / "out.txt"
    env_template = decode_environment_template(
        supported_extensions=["WRAP_ACTIONS", "EXPR"],
        template={
            "specificationVersion": "environment-2023-09",
            "extensions": ["WRAP_ACTIONS", "EXPR"],
            "parameterDefinitions": [{"name": "Prefix", "type": "STRING", "default": "pv"}],
            "environment": {
                "name": "Wrap",
                "script": {
                    "actions": {
                        "onWrapEnvEnter": _writer(out, "wrap", "{{ Param.Prefix }}"),
                        "onWrapTaskRun": {"command": "{{ WrappedAction.Command }}"},
                        "onWrapEnvExit": {"command": "true"},
                    }
                },
            },
        },
    )
    job_template = decode_job_template(
        template={
            "specificationVersion": "jobtemplate-2023-09",
            "name": "J",
            "jobEnvironments": [
                {"name": "Inner", "script": {"actions": {"onEnter": _writer(out, "inner")}}}
            ],
            "steps": [{"name": "S", "script": {"actions": {"onRun": {"command": "true"}}}}],
        }
    )
    values = preprocess_job_parameters(
        job_template=job_template,
        job_parameter_values={},
        environment_templates=[env_template],
        job_template_dir=str(tmp_path),
        current_working_dir=str(tmp_path),
    )
    job = create_job(
        job_template=job_template,
        job_parameter_values=values,
        environment_templates=[env_template],
    )
    assert job.job_environments is not None
    wrap = create_environment(env_template, job_parameter_values=values)
    session = Session(
        session_id="s", job_parameter_values=values, session_root_directory=str(tmp_path)
    )
    try:
        for environment in (wrap, job.job_environments[0]):
            session.enter_environment(environment=environment)
            _settle(session)
            _assert_succeeded(session)
        assert out.read_text() == "wrap|pv\n"
    finally:
        session.cleanup()


@pytest.mark.parametrize(
    "value, expected",
    [
        pytest.param({"type": "INT", "value": "05"}, "5|6", id="INT string"),
        pytest.param({"type": "BOOL", "value": "false"}, "false|off", id="BOOL string"),
    ],
)
def test_create_environment_converts_values_to_their_types(
    tmp_path: Path, value: dict[str, Any], expected: str
) -> None:
    """``create_environment(job_parameter_values=...)`` converts each value to
    its declared type, as a Session does for job parameter values. A Session
    does not convert the values of a table an Environment brings, so ``"05"``
    for an INT used to reach the action as the text ``05``, and arithmetic on
    it failed."""
    out = tmp_path / "out.txt"
    ptype = value["type"]
    second = "{{ Param.N + 1 }}" if ptype == "INT" else "{{ 'on' if Param.N else 'off' }}"
    env_template = decode_environment_template(
        supported_extensions=["EXPR"],
        template={
            "specificationVersion": "environment-2023-09",
            "extensions": ["EXPR"],
            "parameterDefinitions": [{"name": "N", "type": ptype}],
            "environment": {
                "name": "E",
                "script": {"actions": {"onEnter": _writer(out, "{{ Param.N }}", second)}},
            },
        },
    )
    environment = create_environment(env_template, job_parameter_values={"N": value})
    # The Session has no job parameter values, so `Param.N` can only come from
    # the table `create_environment` built. Without the keyword this fails
    # with "Undefined variable: 'Param.N'"; without the conversion it writes
    # `05` or fails on the arithmetic or the condition.
    session = Session(session_id="s", job_parameter_values={}, session_root_directory=str(tmp_path))
    try:
        session.enter_environment(environment=environment)
        _settle(session)
        _assert_succeeded(session)
        assert out.read_text() == expected + "\n"
    finally:
        session.cleanup()


def test_create_environment_refuses_a_value_that_does_not_convert() -> None:
    env_template = decode_environment_template(
        template={
            "specificationVersion": "environment-2023-09",
            "parameterDefinitions": [{"name": "N", "type": "INT"}],
            "environment": {"name": "E", "variables": {"V": "{{Param.N}}"}},
        },
    )
    with pytest.raises(ValueError) as excinfo:
        create_environment(
            env_template, job_parameter_values={"N": {"type": "INT", "value": "abc"}}
        )
    assert str(excinfo.value).startswith("Failed to coerce parameter 'Param.N': ")


def test_create_environment_refuses_a_declared_parameter_without_a_value() -> None:
    """The table replaces the session's values, so a declared parameter left
    out of ``job_parameter_values`` would be undefined in the Environment even
    when the Session has it. ``create_environment`` refuses it instead, as
    ``preprocess_job_parameters`` does, defaults included: that ``dict``
    fills them in."""
    env_template = decode_environment_template(
        template={
            "specificationVersion": "environment-2023-09",
            "parameterDefinitions": [
                {"name": "N", "type": "INT"},
                {"name": "D", "type": "STRING", "default": "d"},
                {"name": "A", "type": "PATH"},
            ],
            "environment": {"name": "E", "variables": {"V": "{{Param.N}}"}},
        },
    )
    with pytest.raises(ValueError) as excinfo:
        create_environment(
            env_template,
            job_parameter_values={
                "N": {"type": "INT", "value": "1"},
                "Other": {"type": "INT", "value": "1"},
            },
        )
    assert str(excinfo.value) == "Values missing for required job parameters: A, D"
