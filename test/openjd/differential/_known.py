# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Known v0/v1 differences (``known_differences.yaml``).

Each class has a title, the side that is believed wrong (``v0``, ``v1``,
``both``, or ``spec`` when the specification does not decide), and matchers.
A matcher has any of:

* ``kind``: ``stage`` (one side accepts), ``reject-stage`` (both reject, at
  different stages), ``value`` or ``task-order`` (same tasks, other order);
* ``case``: an ``fnmatch`` glob on the case name;
* ``stage``: ``"<v0 stage>><v1 stage>"`` for a stage (accept/reject) difference;
* ``path``: a regular expression on the first differing projection path;
* ``v0`` / ``v1``: a regular expression on the error text, or on the
  differing value when that value is a string (a count or a list never
  matches, so a changed task count is never hidden by a spelling class);
* ``values``: ``same`` or ``differ``. Both differing values are integer range
  texts (``5``, ``1-3,7`` or ``1-9:2``), and they list the same integers, or
  not. Any other value never matches;
* ``template``: a regular expression on the case template, written as JSON;
* ``task_param``: a regular expression on the definition, written as JSON, of
  the task parameter whose value differs first.

All keys given in a matcher must match. A disagreement that no class matches
is NEW and fails the differential test: either fix the implementation that is
wrong, or add a class with a reason.
"""

from __future__ import annotations

import fnmatch
import json
import re
from pathlib import Path
from typing import Any, Optional

import yaml

from ._harness import Comparison

KNOWN_FILE = Path(__file__).with_name("known_differences.yaml")


def load(path: Path = KNOWN_FILE) -> dict[str, dict[str, Any]]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {str(k): v for k, v in (doc.get("classes") or {}).items()}


def _text(x: Any) -> str:
    return x if isinstance(x, str) else json.dumps(x, default=str, sort_keys=True)


_RANGE_ITEM = re.compile(r"^\s*(-?[0-9]+)\s*(?:-\s*(-?[0-9]+)\s*(?::\s*(-?[0-9]+)\s*)?)?$")


def _range_values(x: Any) -> Optional[frozenset[int]]:
    """The integers an integer range text lists, or None when it is not one."""
    if not isinstance(x, str):
        return None
    out: set[int] = set()
    for item in x.split(","):
        g = _RANGE_ITEM.match(item)
        if g is None:
            return None
        a = int(g.group(1))
        b = int(g.group(2)) if g.group(2) is not None else a
        step = int(g.group(3)) if g.group(3) is not None else 1
        if step == 0 or (b - a) * step < 0 or abs(b - a) // abs(step) > 100_000:
            return None
        out.update(range(a, b + (1 if step > 0 else -1), step))
    return frozenset(out)


_TASK_VALUE_PATH = re.compile(
    r"^\$\.steps\[([0-9]+)\]\.tasks\.[a-z]+\[[0-9]+\]\.([A-Za-z_][A-Za-z0-9_]*)\["
)


def _task_param(c: Comparison, path: str) -> Optional[dict[str, Any]]:
    """The template's definition of the task parameter that ``path`` names."""
    g = _TASK_VALUE_PATH.match(path)
    steps = c.case.template.get("steps") if isinstance(c.case.template, dict) else None
    if g is None or not isinstance(steps, list) or int(g.group(1)) >= len(steps):
        return None
    step = steps[int(g.group(1))]
    space = step.get("parameterSpace") if isinstance(step, dict) else None
    defs = space.get("taskParameterDefinitions") if isinstance(space, dict) else None
    for d in defs if isinstance(defs, list) else []:
        if isinstance(d, dict) and d.get("name") == g.group(2):
            return d
    return None


def _matches(m: dict[str, Any], c: Comparison) -> bool:
    s = c.summary()
    if "kind" in m and s["kind"] != m["kind"]:
        return False
    if "case" in m and not fnmatch.fnmatch(c.case.name, m["case"]):
        return False
    if "stage" in m:
        if s["kind"] not in ("stage", "reject-stage") or f"{s['v0']}>{s['v1']}" != m["stage"]:
            return False
    if "path" in m:
        if "path" not in s or not re.search(m["path"], s["path"]):
            return False
    for side in ("v0", "v1"):
        if side in m:
            got = s.get(f"{side}_error") if "path" not in s else s.get(side)
            if got is None or ("path" in s and not isinstance(got, str)):
                return False  # value patterns match written values (strings) only
            if not re.search(m[side], _text(got)):
                return False
    if "values" in m:
        a, b = _range_values(s.get("v0")), _range_values(s.get("v1"))
        if "path" not in s or a is None or b is None or (a == b) != (m["values"] == "same"):
            return False
    if "task_param" in m:
        d = _task_param(c, s.get("path", ""))
        if d is None or not re.search(m["task_param"], json.dumps(d, default=str, sort_keys=True)):
            return False
    if "template" in m:
        if not re.search(m["template"], json.dumps(c.case.template, default=str, sort_keys=True)):
            return False
    return True


def classify(c: Comparison, known: dict[str, dict[str, Any]]) -> Optional[str]:
    for name, cls in known.items():
        if any(_matches(m, c) for m in cls.get("match") or []):
            return name
    return None
