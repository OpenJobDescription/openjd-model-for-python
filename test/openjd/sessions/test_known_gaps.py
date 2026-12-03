# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Known gaps in how the sessions binding resolves values.

Each test is a strict xfail. When a gap is fixed, move its test next to the
surface it covers rather than leaving it here.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

from openjd._openjd_rs import ActionState, ExprValue, Session, SessionState, deserialize_step

# ── A PATH job parameter's RawParam is still a path ──
#
# openjd-rs#638 binds ``Task.RawParam.<name>`` of a PATH task value given as
# a path ``ExprValue`` as a string, so ``Task.RawParam.P.upper()`` works
# (``test_parameter_values.py``). The same value for a job parameter still
# binds ``RawParam.<name>`` as a path, so ``RawParam.P.upper()`` fails with
# ``Failed to resolve argument: upper() is not available for path. Available
# for: string``, as it did before openjd-rs#638. Upstream left the job
# parameter case out of scope (openjd-rs#638 audit item A4). A job parameter
# given as a ``str`` binds ``RawParam`` as a string and is not affected.


@pytest.mark.xfail(
    reason="openjd-rs#638 A4: job RawParam of PATH keeps a path value",
    strict=True,
)
def test_a_path_job_value_binds_raw_param_as_a_string(tmp_path: Path) -> None:
    out = tmp_path / "out.txt"
    code = "import sys; open(sys.argv[1], 'w').write('|'.join(sys.argv[2:]))"
    action = {
        "command": sys.executable,
        "args": ["-c", code, str(out), "{{Param.P}}", "{{ RawParam.P.upper() }}"],
    }
    script = deserialize_step({"name": "S", "script": {"actions": {"onRun": action}}}).script
    session = Session(
        session_id="s",
        job_parameter_values={"P": {"type": "PATH", "value": ExprValue("/a/b", type="path")}},
        session_root_directory=str(tmp_path),
    )
    try:
        session.run_task(step_script=script)
        deadline = time.monotonic() + 30
        while session.state == SessionState.RUNNING and time.monotonic() < deadline:
            time.sleep(0.05)
        status = session.action_status
        assert status is not None
        assert (status.state, status.fail_message) == (ActionState.SUCCESS, None)
        assert out.read_text() == "/a/b|/A/B"
    finally:
        session.cleanup()


# ── A single path is accepted for a LIST[PATH] job parameter ──
#
# A path ``ExprValue`` given for a LIST[PATH] job parameter binds ``Param.P``
# as a scalar path, so ``{{ Param.P[0] }}`` fails later with ``Cannot
# subscript type path``. A string ``ExprValue`` for the same parameter is
# refused. Same with openjd-sessions 0.10.0. The coercion is upstream's.


@pytest.mark.xfail(
    reason="openjd-sessions binds a single path for LIST[PATH] as a scalar path",
    strict=True,
)
def test_a_single_path_for_a_list_path_parameter_is_a_one_item_list(tmp_path: Path) -> None:
    out = tmp_path / "out.txt"
    code = "import sys; open(sys.argv[1], 'w').write('|'.join(sys.argv[2:]))"
    action = {"command": sys.executable, "args": ["-c", code, str(out), "{{ Param.P[0] }}"]}
    script = deserialize_step({"name": "S", "script": {"actions": {"onRun": action}}}).script
    session = Session(
        session_id="s",
        job_parameter_values={"P": {"type": "LIST[PATH]", "value": ExprValue("ab", type="path")}},
        session_root_directory=str(tmp_path),
    )
    try:
        session.run_task(step_script=script)
        deadline = time.monotonic() + 30
        while session.state == SessionState.RUNNING and time.monotonic() < deadline:
            time.sleep(0.05)
        status = session.action_status
        assert status is not None
        assert (status.state, status.fail_message) == (ActionState.SUCCESS, None)
        assert out.read_text() == "ab"
    finally:
        session.cleanup()
