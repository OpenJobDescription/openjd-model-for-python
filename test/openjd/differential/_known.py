# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Known v0/v1 differences (``known_differences.yaml``).

Each class has a title, the side that is believed wrong (``v0``, ``v1`` or
``spec`` when the specification does not decide), and matchers. A matcher
has any of:

* ``kind``: ``stage`` (one side accepts), ``reject-stage`` (both reject, at
  different stages), ``value`` or ``task-order`` (same tasks, other order);
* ``case``: an ``fnmatch`` glob on the case name;
* ``stage``: ``"<v0 stage>><v1 stage>"`` for a stage (accept/reject) difference;
* ``path``: a regular expression on the first differing projection path;
* ``v0`` / ``v1``: a regular expression on the error text, or on the
  differing value when that value is a string (a count or a list never
  matches, so a changed task count is never hidden by a spelling class).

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
    return True


def classify(c: Comparison, known: dict[str, dict[str, Any]]) -> Optional[str]:
    for name, cls in known.items():
        if any(_matches(m, c) for m in cls.get("match") or []):
            return name
    return None
