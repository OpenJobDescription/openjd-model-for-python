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
from openjd.expr import SerializedSymbolTable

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
    script = deserialize_step(
        {"name": "S", "resolvedSymTab": [], "script": {"actions": {"onRun": action}}}
    ).script
    session = Session(
        session_id="s",
        job_parameter_values={"P": {"type": "LIST[PATH]", "value": ExprValue("ab", type="path")}},
        session_root_directory=str(tmp_path),
    )
    try:
        session.run_task(
            step_script=script, resolved_symtab=SerializedSymbolTable.from_json_str("[]")
        )
        deadline = time.monotonic() + 30
        while session.state == SessionState.RUNNING and time.monotonic() < deadline:
            time.sleep(0.05)
        status = session.action_status
        assert status is not None
        assert (status.state, status.fail_message) == (ActionState.SUCCESS, None)
        assert out.read_text() == "ab"
    finally:
        session.cleanup()
