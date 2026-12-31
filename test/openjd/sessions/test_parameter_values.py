# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""How a session binds CHUNK[INT] and PATH task parameter values, through
openjd-sessions 0.12.1.

- openjd-rs#638: a CHUNK[INT] task value is bound as a range expression for
  both ``Task.Param`` and ``Task.RawParam``. A string is written in the range
  expression's canonical form, except that ``<N>-<M>`` is kept, and indexing
  and ``max()`` work on it. An int, a list or a string that isn't a range
  fails the task. Before, the value was bound as the string it was given (an
  int as its text), so ``"6,5"`` stayed ``6,5``, ``Task.Param.X[1]`` was
  ``-`` and ``max()`` failed with ``No matching signature for max(string)``.
- openjd-rs#638: a PATH task value given as a path ``ExprValue`` binds
  ``Task.RawParam`` as a string, so string methods such as ``upper()`` work
  on it. Before, ``Task.RawParam`` held the path and ``upper()`` failed with
  ``upper() is not available for path``. The session builds no ``RawParam``
  for a job parameter; ``test_resolved_symtab.py`` covers the one the symbol
  table carries.

A PATH value that isn't a string or a path is in ``test_failed_actions.py``.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

import pytest

from openjd._openjd_rs import (
    ActionState,
    ExprValue,
    RangeExpr,
    Session,
    TaskParameterType,
    TaskParameterValue,
    SessionState,
    deserialize_step,
)
from openjd.expr import SerializedSymbolTable


def _run_task(tmp_path: Path, task_parameter_values: dict[str, Any], *fields: str) -> Any:
    """Run a task that writes ``fields``, joined by ``|``, to a file. Returns
    the action status and the file's text, or ``None`` if the task didn't
    write it."""
    out = tmp_path / "out.txt"
    code = "import sys; open(sys.argv[1], 'w').write('|'.join(sys.argv[2:]))"
    action = {"command": sys.executable, "args": ["-c", code, str(out), *fields]}
    script = deserialize_step(
        {"name": "S", "resolvedSymTab": [], "script": {"actions": {"onRun": action}}}
    ).script
    session = Session(session_id="s", job_parameter_values={}, session_root_directory=str(tmp_path))
    try:
        session.run_task(
            step_script=script,
            task_parameter_values=task_parameter_values,
            resolved_symtab=SerializedSymbolTable.from_json_str("[]"),
        )
        deadline = time.monotonic() + 30
        while session.state == SessionState.RUNNING and time.monotonic() < deadline:
            time.sleep(0.05)
        assert session.state != SessionState.RUNNING, "action did not finish within 30s"
        status = session.action_status
        assert status is not None
        return status, (out.read_text() if out.exists() else None)
    finally:
        session.cleanup()


def _chunk(value: Any) -> dict[str, Any]:
    return {"X": {"type": "CHUNK[INT]", "value": value}}


@pytest.mark.parametrize(
    "value, text",
    [
        pytest.param("1-10", "1-10", id="N-M kept"),
        pytest.param("1-3,5", "1-3,5", id="already canonical"),
        pytest.param("6,5", "5,6", id="sorted"),
        pytest.param("1,2,3", "1-3", id="run joined"),
        pytest.param("1-10:2", "1-9:2", id="step end trimmed"),
        pytest.param(" 5-6 ", "5-6", id="white space"),
        pytest.param("5-6:1", "5,6", id="step one"),
        pytest.param("7", "7", id="single"),
        pytest.param(RangeExpr("1-10"), "1-10", id="RangeExpr"),
        pytest.param("1-2", "1-2", id="string N-M kept"),
        pytest.param(RangeExpr("1-2"), "1,2", id="RangeExpr written as str(RangeExpr)"),
    ],
)
def test_chunk_int_task_value_is_a_range_expr(tmp_path: Path, value: Any, text: str) -> None:
    status, out = _run_task(tmp_path, _chunk(value), "{{Task.Param.X}}", "{{Task.RawParam.X}}")
    assert (status.state, status.fail_message) == (ActionState.SUCCESS, None)
    assert out == f"{text}|{text}"


def test_chunk_int_task_value_can_be_indexed(tmp_path: Path) -> None:
    status, out = _run_task(
        tmp_path,
        _chunk("1-10"),
        "{{ Task.Param.X[1] }}",
        "{{ max(Task.Param.X) }}",
        "{{ len(Task.Param.X) }}",
    )
    assert (status.state, status.fail_message) == (ActionState.SUCCESS, None)
    assert out == "2|10|10"


@pytest.mark.parametrize(
    "value, message",
    [
        pytest.param(
            5,
            "Failed to coerce parameter 'Task.RawParam.X': Cannot coerce int to range_expr",
            id="int",
        ),
        pytest.param(
            [1, 2],
            "Failed to coerce parameter 'Task.RawParam.X': Cannot coerce list[int] to range_expr",
            id="list",
        ),
        pytest.param(
            "abc",
            "Failed to coerce parameter 'Task.RawParam.X': Expected integer in 'abc'",
            id="not a range",
        ),
    ],
)
def test_chunk_int_task_value_must_be_a_range(tmp_path: Path, value: Any, message: str) -> None:
    """Before openjd-rs#638 each of these ran the task."""
    status, out = _run_task(tmp_path, _chunk(value), "{{Task.Param.X}}")
    assert (status.state, status.fail_message) == (ActionState.FAILED, message)
    assert out is None


def test_a_path_task_value_binds_raw_param_as_a_string(tmp_path: Path) -> None:
    status, out = _run_task(
        tmp_path,
        # A one-component relative path renders the same in every path format.
        {"P": {"type": "PATH", "value": ExprValue("ab", type="path")}},
        "{{Task.Param.P}}",
        "{{ Task.RawParam.P.upper() }}",
    )
    assert (status.state, status.fail_message) == (ActionState.SUCCESS, None)
    assert out == "ab|AB"


@pytest.mark.parametrize(
    "text, written",
    [
        pytest.param("1,3,5", "1-5:2", id="stepped run"),
        pytest.param("1-10:2", "1-9:2", id="end trimmed"),
        pytest.param("01-05", "1-5", id="leading zeros"),
        pytest.param("1-5", "1-5", id="N-M kept"),
    ],
)
def test_a_task_parameter_value_for_chunk_int_is_written_in_canonical_form(
    tmp_path: Path, text: str, written: str
) -> None:
    """The form the Deadline Cloud worker agent passes, a ``TaskParameterValue``
    holding the service's text, is bound the same way as the dict form: in
    canonical range form, with a canonical ``<N>-<M>`` kept (openjd-rs#638).
    openjd-sessions 0.10.0 bound the text unchanged, as the pure-Python
    ``openjd.sessions.Session`` still does."""
    value = TaskParameterValue(type=TaskParameterType.CHUNK_INT, value=text)
    status, out = _run_task(tmp_path, {"X": value}, "{{Task.Param.X}}", "{{Task.RawParam.X}}")
    assert (status.state, status.fail_message) == (ActionState.SUCCESS, None)
    assert out == f"{written}|{written}"
