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
* ``type``: a regular expression on the type (``RANGE_EXPR``, ``CHUNK[INT]``,
  ...) of the job or task parameter value that differs first;
* ``template``: a regular expression on the case template, written as JSON;
* ``task_param``: a regular expression on the definition, written as JSON, of
  the task parameter whose value differs first;
* ``cause``: ``reversed-range``. The task parameter whose value differs first
  has a one-item INT range text with a negative step or descending bounds
  (``10-1:-3``, ``5-1``). Put the values of every such parameter in v0's
  tasks in increasing order: the result must equal v1's, or differ first in
  a way that another class (one with no ``cause``) matches. Any other order
  change (a product ``A * B``, an ascending range, an expression range)
  never matches.

All keys given in a matcher must match. A disagreement that no class matches
is NEW and fails the differential test: either fix the implementation that is
wrong, or add a class with a reason.
"""

from __future__ import annotations

import copy
import fnmatch
import json
import re
from pathlib import Path
from typing import Any, Optional

import yaml

from ._harness import Comparison, Outcome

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


_PATH_TOKEN = re.compile(r"\.([A-Za-z0-9_]+)|\[([0-9]+)\]")


def _value_type(c: Comparison, path: str) -> Optional[str]:
    """The type of the ``[TYPE, value]`` pair whose value ``path`` names."""
    if not path.startswith("$") or not path.endswith("[1]"):
        return None
    node: Any = c.v0.projection
    try:
        for name, index in _PATH_TOKEN.findall(path[1 : path.rindex("[")]):
            node = node[name] if name else node[int(index)]
    except (KeyError, IndexError, TypeError):
        return None
    if isinstance(node, list) and len(node) == 2 and isinstance(node[0], str):
        return node[0]
    return None


def _written_order(text: Any) -> Optional[list[int]]:
    """The values of a one-item INT range text with a negative step or
    descending bounds (``10-1:-3`` or ``5-1``), in written order; None for
    any other range."""
    g = _RANGE_ITEM.match(text) if isinstance(text, str) else None
    if g is None or g.group(2) is None:
        return None
    a, b = int(g.group(1)), int(g.group(2))
    step = int(g.group(3)) if g.group(3) is not None else (-1 if b < a else 1)
    if step >= 0 or b > a or (a - b) // -step > 100_000:
        return None
    return list(range(a, b - 1, step))


def _relabel(c: Comparison) -> Optional[Any]:
    """v0's projection with the values of every task parameter that has a
    reversed range put in increasing order, as v1 iterates them; None when
    the case has no such parameter."""
    steps = c.case.template.get("steps") if isinstance(c.case.template, dict) else None
    projection = copy.deepcopy(c.v0.projection)
    changed = False
    for i, step in enumerate(steps if isinstance(steps, list) else []):
        space = step.get("parameterSpace") if isinstance(step, dict) else None
        defs = space.get("taskParameterDefinitions") if isinstance(space, dict) else None
        for d in defs if isinstance(defs, list) else []:
            written = _written_order(d.get("range")) if isinstance(d, dict) else None
            if written is None or d.get("type") != "INT" or len(set(written)) < 2:
                continue
            relabel = {str(w): str(v) for w, v in zip(written, sorted(written))}
            try:
                lists = projection["steps"][i]["tasks"]
                for key in ("tasks", "first", "last"):
                    for t in lists.get(key, []):
                        t[d["name"]][1] = relabel[t[d["name"]][1]]
            except (AttributeError, KeyError, IndexError, TypeError):
                return None
            changed = True
    return projection if changed else None


def _reversed_range(c: Comparison, s: dict[str, Any], known: dict[str, dict[str, Any]]) -> bool:
    """The ``cause: reversed-range`` check (see the module docstring)."""
    d = _task_param(c, s.get("path", ""))
    if d is None or d.get("type") != "INT" or _written_order(d.get("range")) is None:
        return False
    relabelled = _relabel(c)
    if relabelled is None:
        return False
    rest = Comparison(c.case, Outcome(c.v0.stage, relabelled), c.v1)
    if rest.agree:
        return True
    # Another difference follows: it must be a known class of its own.
    others = {k: v for k, v in known.items() if not _has_cause(v)}
    return classify(rest, others) is not None


def _has_cause(cls: dict[str, Any]) -> bool:
    return any("cause" in m for m in cls.get("match") or [])


def _matches(m: dict[str, Any], c: Comparison, known: dict[str, dict[str, Any]]) -> bool:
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
    if "type" in m:
        t = _value_type(c, s.get("path", ""))
        if t is None or not re.search(m["type"], t):
            return False
    if "task_param" in m:
        d = _task_param(c, s.get("path", ""))
        if d is None or not re.search(m["task_param"], json.dumps(d, default=str, sort_keys=True)):
            return False
    if "cause" in m:
        if m["cause"] != "reversed-range" or not _reversed_range(c, s, known):
            return False
    if "template" in m:
        if not re.search(m["template"], json.dumps(c.case.template, default=str, sort_keys=True)):
            return False
    return True


def classify(c: Comparison, known: dict[str, dict[str, Any]]) -> Optional[str]:
    for name, cls in known.items():
        if any(_matches(m, c, known) for m in cls.get("match") or []):
            return name
    return None
