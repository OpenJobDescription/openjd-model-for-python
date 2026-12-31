# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Entering an Environment with a Step's ``ENV_PARAMS`` values (RFC 0010).

The values travel in the symbol table given to ``Session.enter_environment`` as
``resolved_symtab``: ``Env.RawParam.<name>`` for every value and
``Env.Param.<name>`` for every value that is not a PATH or LIST[PATH], as
``EnvironmentParameterValues.environment_symbol_table`` writes them. The
session binds ``Env.Param.<name>`` of a PATH value path-mapped, for the
Environment's own actions only, and keeps the values until it is exited.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Optional

import pytest

from openjd import _openjd_rs
from openjd._openjd_rs import (
    ActionState,
    Document,
    PathFormat,
    PathMappingRule,
    SerializedSymbolTable,
    Session,
    SessionState,
    create_job,
    decode_job_template,
    deserialize_step,
)

# The stub does not declare the exception classes the module registers.
SessionError: type[Exception] = getattr(_openjd_rs, "SessionError")

_EXTS = ["EXPR", "ENV_PARAMS"]
_JT = Document.job_template()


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


def _job(out: Path) -> Any:
    template = {
        "specificationVersion": "jobtemplate-2023-09",
        "extensions": _EXTS,
        "name": "J",
        "jobEnvironments": [
            {
                "name": "Lic",
                "envParameterDefinitions": [
                    {"name": "Seats", "type": "INT", "default": 1},
                    {"name": "Dir", "type": "PATH", "default": "/src/a"},
                    {"name": "Dirs", "type": "LIST[PATH]", "default": ["/src/b", "/elsewhere/c"]},
                ],
                "script": {
                    "actions": {
                        "onEnter": _writer(
                            out,
                            "enter",
                            "{{Env.Param.Seats}}",
                            "{{Env.Param.Dir}}",
                            "{{Env.RawParam.Dir}}",
                            "{{Env.Param.Dirs.join(',')}}",
                            "{{Env.RawParam.Dirs.join(',')}}",
                            "{{Env.RawParam.Seats}}",
                        ),
                        "onExit": _writer(out, "exit", "{{Env.Param.Seats}}"),
                    }
                },
            },
            {
                "name": "Other",
                "script": {"actions": {"onEnter": _writer(out, "other", "{{Job.Name}}")}},
            },
        ],
        "steps": [
            {
                "name": "S",
                "dependencies": [{"environment": "Lic", "parameters": {"Seats": 4}}],
                "script": {"actions": {"onRun": {"command": sys.executable, "args": ["-c", ""]}}},
            }
        ],
    }
    return create_job(
        job_template=decode_job_template(template=template, supported_extensions=_EXTS),
        job_parameter_values={},
    )


def _session(tmp_path: Path) -> Session:
    return Session(
        session_id="s",
        job_parameter_values={},
        session_root_directory=str(tmp_path),
        path_mapping_rules=[
            PathMappingRule(
                source_path_format=PathFormat.POSIX, source_path="/src", destination_path="/dst"
            )
        ],
    )


def _table(entries: list[dict[str, Any]]) -> SerializedSymbolTable:
    return SerializedSymbolTable.from_json_str(json.dumps(entries))


_INVALID = "Environment 'Lic': invalid Environment parameter values: "
_LONG_PATH = "/src/" + "a" * 32_769
# A long symbol is quoted shortened, as openjd-sessions quotes it.
_LONG_NAME = "N" * 120
_SHORT_RAW = ("Env.RawParam." + _LONG_NAME)[:50] + "..." + _LONG_NAME[-50:]


def _raw(name: str, type_: str, value: Any) -> dict[str, Any]:
    return {"name": f"Env.RawParam.{name}", "type": type_, "value": value}


def _param(name: str, type_: str, value: Any) -> dict[str, Any]:
    return {"name": f"Env.Param.{name}", "type": type_, "value": value}


def _entered_table(job: Any, environment: int = 0) -> SerializedSymbolTable:
    """The symbol table the Step enters Job Environment ``environment`` with."""
    env = job.job_environments[environment]
    values = job.steps[0].environment_parameters_for(document=_JT, environment=env.name)
    assert values is not None
    return values.environment_symbol_table(base=env.resolved_symtab)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX source paths map to POSIX paths")
def test_the_values_are_bound_until_the_environment_is_exited(tmp_path: Path) -> None:
    out = tmp_path / "out.txt"
    job = _job(out)
    session = _session(tmp_path)
    try:
        identifier = session.enter_environment(
            environment=job.job_environments[0], resolved_symtab=_entered_table(job)
        )
        _settle(session)
        _assert_succeeded(session)
        session.exit_environment(identifier=identifier)
        _settle(session)
        _assert_succeeded(session)
        # PATH and each LIST[PATH] element are path-mapped in Env.Param and
        # not in Env.RawParam, and onExit sees the values the Environment was
        # entered with.
        assert out.read_text() == (
            "enter|4|/dst/a|/src/a|/dst/b,/elsewhere/c|/src/b,/elsewhere/c|4\nexit|4\n"
        )
    finally:
        session.cleanup()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX source paths map to POSIX paths")
def test_a_symbol_table_with_both_names_for_a_value_is_bound_as_given(tmp_path: Path) -> None:
    # A producer other than environment_symbol_table writes the same form:
    # the session uses Env.Param and Env.RawParam of a non-PATH value as sent,
    # each its own value; it does not derive one from the other.
    out = tmp_path / "out.txt"
    job = _job(out)
    table = _table(
        [
            {"name": "Env.Param.Seats", "type": "int", "value": "7"},
            {"name": "Env.RawParam.Dir", "type": "string", "value": "/src/x"},
            {"name": "Env.RawParam.Dirs", "type": "list[string]", "value": []},
            {"name": "Env.RawParam.Seats", "type": "int", "value": "9"},
        ]
    )
    session = _session(tmp_path)
    try:
        session.enter_environment(environment=job.job_environments[0], resolved_symtab=table)
        _settle(session)
        _assert_succeeded(session)
        assert out.read_text() == "enter|7|/dst/x|/src/x|||9\n"
    finally:
        session.cleanup()


def test_path_values_are_mapped_to_the_hosts_path_format(tmp_path: Path) -> None:
    # The two tests above map to a POSIX destination, so they skip on
    # Windows. Here the destination is in the host's format, as
    # openjd-sessions' own portable tests choose it, so the same mapping of
    # Env.Param and the raw Env.RawParam run on every platform.
    windows = sys.platform == "win32"
    destination = "C:\\dst" if windows else "/dst"
    mapped_a, mapped_b = ("C:\\dst\\a", "C:\\dst\\b") if windows else ("/dst/a", "/dst/b")
    out = tmp_path / "out.txt"
    job = _job(out)
    table = _table(
        [
            {"name": "Env.Param.Seats", "type": "int", "value": "7"},
            {"name": "Env.RawParam.Dir", "type": "string", "value": "/src/a"},
            {"name": "Env.RawParam.Dirs", "type": "list[string]", "value": ["/src/b"]},
            {"name": "Env.RawParam.Seats", "type": "int", "value": "7"},
        ]
    )
    session = Session(
        session_id="s",
        job_parameter_values={},
        session_root_directory=str(tmp_path),
        path_mapping_rules=[
            PathMappingRule(
                source_path_format=PathFormat.POSIX,
                source_path="/src",
                destination_path=destination,
            )
        ],
    )
    try:
        session.enter_environment(environment=job.job_environments[0], resolved_symtab=table)
        _settle(session)
        _assert_succeeded(session)
        assert out.read_text() == f"enter|7|{mapped_a}|/src/a|{mapped_b}|/src/b|7\n"
    finally:
        session.cleanup()


def test_an_environment_without_parameters_enters_with_its_own_symbol_table(tmp_path: Path) -> None:
    out = tmp_path / "out.txt"
    job = _job(out)
    assert job.steps[0].environment_parameters_for(document=_JT, environment="Other") is None
    session = _session(tmp_path)
    try:
        identifier = session.enter_environment(
            environment=job.job_environments[1],
            resolved_symtab=job.job_environments[1].resolved_symtab,
        )
        _settle(session)
        _assert_succeeded(session)
        assert session.environments_entered == [identifier]
        assert out.read_text() == "other|J\n"
    finally:
        session.cleanup()


def test_exit_ignores_the_values_in_its_own_symbol_table(tmp_path: Path) -> None:
    out = tmp_path / "out.txt"
    job = _job(out)
    session = _session(tmp_path)
    try:
        identifier = session.enter_environment(
            environment=job.job_environments[0], resolved_symtab=_entered_table(job)
        )
        _settle(session)
        _assert_succeeded(session)
        session.exit_environment(
            identifier=identifier,
            resolved_symtab=_table(
                [
                    {"name": "Env.Param.Seats", "type": "int", "value": "99"},
                    {"name": "Env.RawParam.Seats", "type": "int", "value": "99"},
                ]
            ),
        )
        _settle(session)
        _assert_succeeded(session)
        assert out.read_text().splitlines()[-1] == "exit|4"
    finally:
        session.cleanup()


def test_without_values_an_action_that_reads_one_fails(tmp_path: Path) -> None:
    job = _job(tmp_path / "out.txt")
    session = _session(tmp_path)
    try:
        session.enter_environment(
            environment=job.job_environments[0],
            resolved_symtab=job.job_environments[0].resolved_symtab,
        )
        _settle(session)
        status = session.action_status
        assert status is not None
        assert status.state == ActionState.FAILED
        assert status.fail_message == (
            "Failed to resolve argument: Undefined variable: 'Env.Param.Seats'.\n"
            "  Env.Param.Seats\n"
            "  ~~~~~~~~~~^~~~~"
        )
    finally:
        session.cleanup()


def test_the_values_are_not_visible_to_a_task(tmp_path: Path) -> None:
    out = tmp_path / "out.txt"
    job = _job(out)
    step = job.steps[0]
    script = deserialize_step(
        {
            "name": "T",
            "resolvedSymTab": [],
            "script": {"actions": {"onRun": _writer(out, "task", "{{Env.Param.Seats}}")}},
        }
    ).script
    session = _session(tmp_path)
    try:
        session.enter_environment(
            environment=job.job_environments[0], resolved_symtab=_entered_table(job)
        )
        _settle(session)
        _assert_succeeded(session)
        session.run_task(
            step_script=script, task_parameter_values={}, resolved_symtab=step.resolved_symtab
        )
        _settle(session)
        status = session.action_status
        assert status is not None
        assert status.state == ActionState.FAILED
        assert status.fail_message == (
            "Failed to resolve argument: Undefined variable: 'Env.Param.Seats'.\n"
            "  Env.Param.Seats\n"
            "  ~~~~~~~~~~^~~~~"
        )
    finally:
        session.cleanup()


_IN_TASK = "The symbol table for a Task contains the Environment parameter symbol '{}'; " + (
    "a Task's symbol table must not contain Env.Param.* or Env.RawParam.* entries."
)


@pytest.mark.parametrize(
    "entries, symbol",
    [
        pytest.param(None, "Env.Param.Seats", id="an-environments-entered-symbol-table"),
        pytest.param(
            [{"name": "Job.Name", "type": "string", "value": "J"}, _param("Seats", "int", "1")],
            "Env.Param.Seats",
            id="env-param-after-another-entry",
        ),
        pytest.param(
            [_raw("Seats", "int", "1"), _param("Seats", "int", "1")],
            "Env.RawParam.Seats",
            id="the-first-is-named",
        ),
        pytest.param(
            [_raw(_LONG_NAME, "int", "1")],
            _SHORT_RAW,
            id="a-long-symbol-is-shortened",
        ),
    ],
)
def test_a_task_given_environment_parameter_entries_is_refused(
    tmp_path: Path, entries: Optional[list[dict[str, Any]]], symbol: str
) -> None:
    """``run_task`` refuses a symbol table with an ``Env.Param.*`` or
    ``Env.RawParam.*`` entry before the action starts, naming the first one,
    so a caller that reuses an Environment's entered symbol table for a Task
    learns of it instead of running the Task without the values."""
    out = tmp_path / "out.txt"
    job = _job(out)
    table = _entered_table(job) if entries is None else _table(entries)
    script = deserialize_step(
        {
            "name": "T",
            "resolvedSymTab": [],
            "script": {"actions": {"onRun": _writer(out, "task")}},
        }
    ).script
    session = _session(tmp_path)
    try:
        # The same Task runs with a symbol table that has no such entry.
        session.run_task(
            step_script=script,
            task_parameter_values={},
            resolved_symtab=job.steps[0].resolved_symtab,
        )
        _settle(session)
        _assert_succeeded(session)
        before = session.action_status
        with pytest.raises(SessionError) as excinfo:
            session.run_task(step_script=script, task_parameter_values={}, resolved_symtab=table)
        assert str(excinfo.value) == _IN_TASK.format(symbol)
        # Nothing changed: the action did not start and the status is still
        # the previous Task's.
        assert session.state == SessionState.READY
        assert session.action_status == before
        assert out.read_text() == "task\n"
    finally:
        session.cleanup()


def test_the_values_are_not_visible_to_another_environment(tmp_path: Path) -> None:
    job = _job(tmp_path / "out.txt")
    session = _session(tmp_path)
    try:
        session.enter_environment(
            environment=job.job_environments[0], resolved_symtab=_entered_table(job)
        )
        _settle(session)
        _assert_succeeded(session)
        # Template validation refuses this Environment, so build it the way a
        # worker decodes one the service sends.
        reader_environments = deserialize_step(
            {
                "name": "Placeholder",
                "resolvedSymTab": [],
                "script": {"actions": {"onRun": {"command": sys.executable}}},
                "stepEnvironments": [
                    {
                        "name": "Reader",
                        "resolvedSymTab": [],
                        "script": {
                            "actions": {
                                "onEnter": _writer(tmp_path / "out.txt", "r", "{{Env.Param.Seats}}")
                            }
                        },
                    }
                ],
            }
        ).step_environments
        assert reader_environments is not None
        session.enter_environment(
            environment=reader_environments[0],
            resolved_symtab=reader_environments[0].resolved_symtab,
        )
        _settle(session)
        status = session.action_status
        assert status is not None
        assert status.state == ActionState.FAILED
        assert status.fail_message == (
            "Failed to resolve argument: Undefined variable: 'Env.Param.Seats'.\n"
            "  Env.Param.Seats\n"
            "  ~~~~~~~~~~^~~~~"
        )
    finally:
        session.cleanup()


@pytest.mark.parametrize(
    "entries, message",
    [
        pytest.param(
            [_raw("Seats", "int", "1"), _raw("Seats", "int", "2"), _param("Seats", "int", "1")],
            _INVALID + "'Env.RawParam.Seats' appears more than once.",
            id="repeated",
        ),
        pytest.param(
            [_param("Seats", "int", "1")],
            _INVALID + "'Env.Param.Seats' has no 'Env.RawParam.Seats'.",
            id="param-without-raw",
        ),
        pytest.param(
            [_raw("Seats", "int", "1")],
            _INVALID
            + "'Env.RawParam.Seats' has type 'int' and there is no 'Env.Param.Seats'; only a PATH "
            "value (a string) or a LIST[PATH] value (a list[string]) is sent without its "
            "Env.Param name.",
            id="non-path-raw-only",
        ),
        pytest.param(
            [_raw("Dir", "string", "/src/a"), _param("Dir", "path", "/dst/a")],
            _INVALID
            + "'Env.Param.Dir' has type 'path'; a PATH or LIST[PATH] value is sent only as "
            "'Env.RawParam.Dir', a string or a list[string], and the Session path-maps it.",
            id="param-typed-path",
        ),
        pytest.param(
            [_raw("Dirs", "list[string]", ["/src/a"]), _param("Dirs", "list[path]", ["/dst/a"])],
            _INVALID
            + "'Env.Param.Dirs' has type 'list[path]'; a PATH or LIST[PATH] value is sent only as "
            "'Env.RawParam.Dirs', a string or a list[string], and the Session path-maps it.",
            id="param-typed-list-path",
        ),
        pytest.param(
            [_raw("Dir", "path", "/src/a")],
            _INVALID + "'Env.RawParam.Dir' has type 'path'; a PATH value is sent as a string and a "
            "LIST[PATH] value as a list[string].",
            id="raw-typed-path",
        ),
        pytest.param(
            [_raw("Seats", "string", "1"), _param("Seats", "int", "1")],
            _INVALID
            + "'Env.Param.Seats' has type 'int' and 'Env.RawParam.Seats' type 'string'; they must "
            "be the same.",
            id="types-differ",
        ),
        pytest.param(
            [_raw("A.B", "int", "1"), _param("A.B", "int", "1")],
            _INVALID
            + "'Env.RawParam.A.B': 'A.B' is not a parameter name; a parameter name is a letter or "
            "'_' followed by letters, digits, or '_'.",
            id="dotted-name",
        ),
        pytest.param(
            [{"name": "Env.RawParam.Seats", "type": "int"}, _param("Seats", "int", "1")],
            _INVALID + "'Env.RawParam.Seats' has no 'value'.",
            id="no-value",
        ),
        pytest.param(
            [_raw("Seats", "nulltype", None), _param("Seats", "nulltype", None)],
            _INVALID
            + "'Env.RawParam.Seats': type 'nulltype' is not the type of an Environment parameter.",
            id="not-an-environment-parameter-type",
        ),
        pytest.param(
            [_raw("Dir", "string", _LONG_PATH)],
            "Failed to apply path mapping to Env.Param.Dir: the path is 32774 bytes long, more "
            "than the limit of 32768 bytes",
            id="path-too-long",
        ),
        pytest.param(
            [_raw("Dirs", "list[string]", ["/src/a", _LONG_PATH])],
            "Failed to apply path mapping to Env.Param.Dirs: the path is 32774 bytes long, more "
            "than the limit of 32768 bytes",
            id="list-path-element-too-long",
        ),
        pytest.param(
            [_raw(_LONG_NAME, "int", "1"), _raw(_LONG_NAME, "int", "2")],
            _INVALID + f"'{_SHORT_RAW}' appears more than once.",
            id="long-name-shortened",
        ),
    ],
)
def test_entries_that_cannot_be_bound_are_refused(
    tmp_path: Path, entries: list[dict[str, Any]], message: str
) -> None:
    # openjd-sessions checks the form of the entries, not the values against
    # the parameter definitions, and refuses before anything is recorded.
    job = _job(tmp_path / "out.txt")
    session = _session(tmp_path)
    try:
        with pytest.raises(SessionError) as excinfo:
            session.enter_environment(
                environment=job.job_environments[0], resolved_symtab=_table(entries)
            )
        assert str(excinfo.value) == message
        assert session.environments_entered == []
        assert session.state == SessionState.READY
    finally:
        session.cleanup()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX source paths map to POSIX paths")
def test_values_are_not_checked_against_the_definitions(tmp_path: Path) -> None:
    # A STRING for an INT definition, and values for an Environment that
    # declares no parameters, are entered as given: openjd-sessions does not
    # check values against the definitions, and job creation computes them.
    out = tmp_path / "out.txt"
    job = _job(out)
    cases = [
        (
            0,
            [
                _raw("Seats", "string", "many"),
                _param("Seats", "string", "many"),
                _raw("Dir", "string", "/src/a"),
                _raw("Dirs", "list[string]", ["/src/b"]),
            ],
        ),
        (
            1,
            [
                _raw("X", "int", "1"),
                _param("X", "int", "1"),
                {"name": "Job.Name", "type": "string", "value": "J"},
            ],
        ),
    ]
    for environment, entries in cases:
        env = job.job_environments[environment]
        session_root = tmp_path / env.name
        session_root.mkdir()
        session = _session(session_root)
        try:
            session.enter_environment(environment=env, resolved_symtab=_table(entries))
            _settle(session)
            _assert_succeeded(session)
        finally:
            session.cleanup()
    # Mapped to the POSIX destination, so the test skips on Windows, as
    # test_the_values_are_bound_until_the_environment_is_exited does;
    # test_path_values_are_mapped_to_the_hosts_path_format maps on every
    # platform.
    assert out.read_text() == "enter|many|/dst/a|/src/a|/dst/b|/src/b|many\nother|J\n"


def test_enter_environment_takes_no_parameters_argument(tmp_path: Path) -> None:
    job = _job(tmp_path / "out.txt")
    values = job.steps[0].environment_parameters_for(document=_JT, environment="Lic")
    session = _session(tmp_path)
    try:
        with pytest.raises(TypeError) as excinfo:
            session.enter_environment(  # type: ignore[call-arg]
                environment=job.job_environments[0],
                resolved_symtab=job.job_environments[0].resolved_symtab,
                parameters=values,
            )
        assert str(excinfo.value) == (
            "Session.enter_environment() got an unexpected keyword argument 'parameters'"
        )
        assert not hasattr(session, "environment_parameters")
        assert session.environments_entered == []
    finally:
        session.cleanup()
