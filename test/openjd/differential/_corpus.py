# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Load differential cases from an openjd-specifications checkout.

Sources:

* ``samples/v2023-09/{job_templates,env_templates}`` -- the published samples;
* ``conformance-tests/<rev>/<ext>/{job_templates,env_templates}`` -- valid and
  ``.invalid`` templates;
* ``conformance-tests/<rev>/<ext>/jobs/*.test.yaml`` -- a template with its own
  job parameter values and environment templates.

The checkout is found through ``OPENJD_SPECIFICATIONS_DIR``, or a sibling
``openjd-specifications`` directory next to this repository.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Iterator, Optional

import yaml

from ._harness import Case

REPO_ROOT = Path(__file__).resolve().parents[3]
_PLATFORM = "windows" if os.name == "nt" else "posix"


def specifications_dir() -> Optional[Path]:
    env = os.environ.get("OPENJD_SPECIFICATIONS_DIR")
    candidates = [Path(env)] if env else []
    candidates.append(REPO_ROOT.parent / "openjd-specifications")
    for c in candidates:
        if (c / "conformance-tests").is_dir():
            return c.resolve()
    return None


def _load(path: Path):
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return json.loads(text)
    return yaml.safe_load(text)


def _templates(root: Path, prefix: str, kind: str) -> Iterator[Case]:
    for path in sorted(root.glob("*")):
        if path.suffix not in (".yaml", ".yml", ".json") or not path.is_file():
            continue
        try:
            doc = _load(path)
        except Exception:  # noqa: BLE001 -- not valid YAML: not a model test
            continue
        expect = (
            "reject" if ".invalid." in path.name else "accept" if "conformance" in prefix else None
        )
        yield Case(
            name=f"{prefix}/{path.name}",
            template=doc,
            template_dir=path.parent,
            kind=kind,
            expect=expect,
        )


def _job_tests(root: Path, prefix: str) -> Iterator[Case]:
    for path in sorted(root.glob("*.test.yaml")):
        try:
            doc = _load(path)
        except Exception:  # noqa: BLE001
            continue
        if not isinstance(doc, dict) or "template" not in doc:
            continue
        run_on = doc.get("runOn")
        if isinstance(run_on, list) and _PLATFORM not in run_on:
            continue  # the test is for another OS; PATH handling depends on it
        params = doc.get("parameters")
        yield Case(
            name=f"{prefix}/{path.name}",
            template=doc["template"],
            environments=list(doc.get("environments") or []),
            parameters=dict(params) if isinstance(params, dict) else None,
            template_dir=path.parent,
            expect="reject-any" if ".invalid." in path.name else "accept",
        )


def spec_cases(spec: Path) -> Iterator[Case]:
    samples = spec / "samples" / "v2023-09"
    yield from _templates(samples / "job_templates", "samples/job_templates", "job")
    yield from _templates(samples / "env_templates", "samples/env_templates", "environment")
    for ext in sorted((spec / "conformance-tests").glob("*/*")):
        if not ext.is_dir():
            continue
        prefix = f"conformance/{ext.parent.name}/{ext.name}"
        yield from _templates(ext / "job_templates", f"{prefix}/job_templates", "job")
        yield from _templates(ext / "env_templates", f"{prefix}/env_templates", "environment")
        yield from _job_tests(ext / "jobs", f"{prefix}/jobs")
