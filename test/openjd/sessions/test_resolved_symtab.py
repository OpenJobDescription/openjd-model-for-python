# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Which symbol table an environment's actions resolve against.

- ``enter_environment`` and ``run_task`` take the action's full symbol table
  (``resolved_symtab``, required). The session builds no ``Param.*`` or
  ``RawParam.*`` from its job parameter values, except the path-mapped
  ``Param.*`` of PATH and LIST[PATH] parameters. Every ``Environment`` from
  ``create_job``, a Step Environment's included, carries its own symbol table;
  one from ``create_environment`` without job parameter values carries an
  empty one.
- ``exit_environment`` with no ``resolved_symtab`` resolves ``onExit`` against
  the symbol table the environment was entered with.

What ``exit_environment`` does with a ``resolved_symtab`` it can't use is in
``test_failed_actions.py``.
"""

from __future__ import annotations

import json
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
    deserialize_step,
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


def test_a_job_environment_entered_with_its_own_symbol_table_resolves_job_name(
    tmp_path: Path,
) -> None:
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
        identifier = session.enter_environment(
            environment=environment, resolved_symtab=environment.resolved_symtab
        )
        _settle(session)
        _assert_succeeded(session)
        session.exit_environment(identifier=identifier)
        _settle(session)
        _assert_succeeded(session)
        assert out.read_text() == "enter|TJ|pv\nexit|TJ|pv\n"
    finally:
        session.cleanup()


def test_a_step_environment_carries_its_own_symbol_table(tmp_path: Path) -> None:
    """A Step Environment from ``create_job`` carries the symbols of its Step's
    scope that it reads, so entered with its own symbol table ``Job.Name``
    resolves, as it does with ``step.resolved_symtab``."""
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
        session.enter_environment(
            environment=environment, resolved_symtab=environment.resolved_symtab
        )
        _settle(session)
        _assert_succeeded(session)
        assert out.read_text() == "enter|TJ\n"
    finally:
        session.cleanup()
    out.unlink()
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


def test_a_standalone_environment_without_job_parameter_values_has_no_job_symbols(
    tmp_path: Path,
) -> None:
    """``create_environment`` without ``job_parameter_values`` gives an empty
    symbol table, and the session builds no ``Param.*`` from its own job
    parameter values, so ``Param.X`` is undefined even though the session has
    a value for it."""
    out = tmp_path / "out.txt"
    session = Session(
        session_id="s",
        job_parameter_values={"X": {"type": "STRING", "value": "from-session"}},
        session_root_directory=str(tmp_path),
    )
    try:
        environment = _param_x_environment(out)
        assert environment.resolved_symtab.to_json_str() == "[]"
        session.enter_environment(
            environment=environment, resolved_symtab=environment.resolved_symtab
        )
        _settle(session)
        status = session.action_status
        assert status is not None
        assert (status.state, status.fail_message) == (
            ActionState.FAILED,
            "Failed to resolve argument: Undefined variable: 'Param.X'.\n  Param.X\n  ~~~~~~^",
        )
    finally:
        session.cleanup()


@pytest.mark.parametrize("from_create_job", [True, False])
def test_an_environment_template_wrap_hook_sees_its_own_parameters(
    tmp_path: Path, from_create_job: bool
) -> None:
    """A wrap hook reads its own ``Param.*`` from the wrap Environment's symbol
    table. A Job Environment from ``create_job`` is entered with its own
    filtered symbol table (openjd-rs#632), so a wrap Environment whose own
    symbol table is empty (``create_environment`` without
    ``job_parameter_values``) has no ``Param.Prefix``.
    ``create_environment(..., job_parameter_values=...)`` gives the wrap
    Environment the symbol table ``openjd run`` gives it, and ``create_job``
    attaches the Environment Template (openjd-rs#680), so
    ``job.job_environments`` starts with the wrap Environment and its own
    symbol table."""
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
    assert [e.name for e in job.job_environments] == ["Wrap", "Inner"]
    wrap = (
        job.job_environments[0]
        if from_create_job
        else create_environment(env_template, job_parameter_values=values)
    )
    session = Session(
        session_id="s", job_parameter_values=values, session_root_directory=str(tmp_path)
    )
    try:
        for environment in (wrap, job.job_environments[1]):
            session.enter_environment(
                environment=environment, resolved_symtab=environment.resolved_symtab
            )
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
        session.enter_environment(
            environment=environment, resolved_symtab=environment.resolved_symtab
        )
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


def test_enter_environment_and_run_task_require_a_symbol_table(tmp_path: Path) -> None:
    """``resolved_symtab`` is a required keyword argument of both calls."""
    environment = _param_x_environment(tmp_path / "out.txt")
    session = Session(session_id="s", job_parameter_values={}, session_root_directory=str(tmp_path))
    try:
        with pytest.raises(TypeError) as excinfo:
            session.enter_environment(environment=environment)  # type: ignore[call-arg]
        assert str(excinfo.value) == (
            "Session.enter_environment() missing 1 required keyword argument: 'resolved_symtab'"
        )
        step = deserialize_step(
            {
                "name": "S",
                "resolvedSymTab": [],
                "script": {"actions": {"onRun": {"command": "true"}}},
            }
        )
        with pytest.raises(TypeError) as excinfo:
            session.run_task(step_script=step.script)  # type: ignore[call-arg]
        assert str(excinfo.value) == (
            "Session.run_task() missing 1 required keyword argument: 'resolved_symtab'"
        )
    finally:
        session.cleanup()


@pytest.mark.parametrize(
    "value, error",
    [
        (None, "missing field `resolvedSymTab`"),
        (
            "null",
            "invalid type: null, expected a JSON array of symbol table entries for `resolvedSymTab`",
        ),
    ],
)
def test_a_step_without_a_symbol_table_array_does_not_deserialize(value: Any, error: str) -> None:
    """A Step's ``resolvedSymTab`` must be a JSON array: ``deserialize_step``
    refuses a Step without it, or with it ``null``, naming the field."""
    step: dict[str, Any] = {"name": "S", "script": {"actions": {"onRun": {"command": "true"}}}}
    if value is not None:
        step["resolvedSymTab"] = json.loads(value)
    with pytest.raises(ValueError) as excinfo:
        deserialize_step(step)
    assert str(excinfo.value).startswith(f"failed to deserialize Step: {error} at line ")


def test_a_path_job_parameters_raw_param_comes_from_the_symbol_table(tmp_path: Path) -> None:
    """The Session builds only the path-mapped ``Param.*`` of a PATH job
    parameter; ``RawParam.*`` is the symbol table's, as ``create_job`` writes
    it: a string, so ``RawParam.P.upper()`` works."""
    out = tmp_path / "out.txt"
    job_template = decode_job_template(
        template={
            "specificationVersion": "jobtemplate-2023-09",
            "extensions": ["EXPR"],
            "name": "J",
            "parameterDefinitions": [{"name": "P", "type": "PATH"}],
            "steps": [
                {
                    "name": "S",
                    "script": {
                        "actions": {
                            "onRun": _writer(out, "{{Param.P}}", "{{ RawParam.P.upper() }}")
                        }
                    },
                }
            ],
        },
        supported_extensions=["EXPR"],
    )
    step = create_job(job_template=job_template, job_parameter_values={"P": "/a/b"}).steps[0]
    assert json.loads(step.resolved_symtab.to_json_str()) == [
        {"name": "RawParam.P", "type": "string", "value": "/a/b"}
    ]
    session = Session(
        session_id="s",
        job_parameter_values={"P": {"type": "PATH", "value": "/a/b"}},
        session_root_directory=str(tmp_path),
    )
    try:
        session.run_task(step_script=step.script, resolved_symtab=step.resolved_symtab)
        _settle(session)
        _assert_succeeded(session)
        # Param.P is the path in the host's format; RawParam.P is the value as given.
        mapped = "\\a\\b" if sys.platform == "win32" else "/a/b"
        assert out.read_text() == f"{mapped}|/A/B\n"
        # Without the symbol table's entry, RawParam.P is undefined.
        session.run_task(
            step_script=step.script, resolved_symtab=SerializedSymbolTable.from_json_str("[]")
        )
        _settle(session)
        status = session.action_status
        assert status is not None and status.state == ActionState.FAILED
        assert status.fail_message is not None
        assert "Undefined variable: 'RawParam.P'" in status.fail_message
    finally:
        session.cleanup()
