# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Seeded generator of job templates for the differential.

Templates are built to be *nearly* valid: most parts are drawn from valid
forms and a few from edge forms (number spellings, non-ASCII lengths,
descending ranges, boundary values, wrong types, NONCONTIGUOUS chunks). The
aim is to reach create_job and the parameter space iterator often, where the
two implementations hold most of their logic, while still exercising
validation.

The generator only uses ``random.Random(seed)``, so a case is replayed from
its seed: ``python scripts/run_differential.py --generated N --seed S``.
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any, Iterator

from ._harness import Case

INT_SPELLINGS: list[Any] = [
    0,
    1,
    -1,
    7,
    100,
    2**31,
    2**53 + 1,
    2**63 - 1,
    -(2**63),
    2**63,
    "5",
    " 7 ",
    "1_000",
    "42.0",
    "0x10",
]
FLOAT_SPELLINGS: list[Any] = [
    0,
    1,
    2,
    -0.0,
    0.5,
    1.5,
    1e3,
    1e20,
    5e300,
    9007199254740993,
    "2",
    "2.0",
    "1e3",
    "-0",
    "nan",
]
STRINGS = ["", "a", "abc", "héllo", "日本語", "😀", "a b", "  pad  ", "{{x}}", "x" * 64, "é" * 33]
PATHS = [
    "/abs/a",
    "rel/a",
    "./a",
    "a/../b",
    "a//b",
    "out/",
    ".",
    "..",
    "s3://bucket/key",
    "C:\\x\\y",
    "",
]


def _int_range(r: random.Random) -> str:
    form = r.randrange(6)
    a, b = r.randint(-20, 20), r.randint(-20, 20)
    lo, hi = min(a, b), max(a, b)
    if form == 0:
        return f"{lo}-{hi}"
    if form == 1:
        return f"{hi}-{lo}"  # descending
    if form == 2:
        return f"{lo}-{hi}:{r.choice([1, 2, 3, 5])}"
    if form == 3:
        return f"{hi}-{lo}:-{r.choice([1, 2, 3])}"  # negative step
    if form == 4:
        vals = sorted(set(r.sample(range(-10, 30), r.randint(1, 6))))
        if r.random() < 0.3:
            r.shuffle(vals)
        return ",".join(str(v) for v in vals)
    return f"{a}" if r.random() < 0.5 else f" {lo} - {hi} "


def _task_param(r: random.Random, name: str) -> dict[str, Any]:
    kind = r.choice(["INT", "INT", "INT", "FLOAT", "STRING", "PATH"])
    rng: Any
    if kind == "INT":
        if r.random() < 0.6:
            rng = _int_range(r)
        else:
            rng = [r.choice(INT_SPELLINGS[:9]) for _ in range(r.randint(1, 4))]
    elif kind == "FLOAT":
        rng = [r.choice(FLOAT_SPELLINGS[:10]) for _ in range(r.randint(1, 4))]
    elif kind == "STRING":
        rng = r.sample(STRINGS[1:9], r.randint(1, 3))
    else:
        rng = r.sample(PATHS[:8], r.randint(1, 3))
    return {"name": name, "type": kind, "range": rng}


def _chunk_param(r: random.Random, name: str) -> dict[str, Any]:
    """A NONCONTIGUOUS CHUNK[INT] parameter over an increasing range."""
    lo = r.randint(-10, 10)
    hi = lo + r.randint(0, 20)
    form = r.randrange(3)
    rng: Any
    if form == 0:
        rng = f"{lo}-{hi}"
    elif form == 1:
        rng = f"{lo}-{hi}:{r.choice([2, 3])}"
    else:
        rng = sorted(set(r.sample(range(lo, hi + 1), min(hi - lo + 1, r.randint(1, 8)))))
    return {
        "name": name,
        "type": "CHUNK[INT]",
        "range": rng,
        "chunks": {
            "defaultTaskCount": r.choice([1, 2, 3, 4, 7]),
            "rangeConstraint": "NONCONTIGUOUS",
        },
    }


def _job_param(r: random.Random, name: str) -> dict[str, Any]:
    kind = r.choice(["INT", "FLOAT", "STRING", "PATH", "STRING", "INT"])
    p: dict[str, Any] = {"name": name, "type": kind}
    if kind == "INT":
        if r.random() < 0.8:
            p["default"] = r.choice(INT_SPELLINGS)
        if r.random() < 0.3:
            p["minValue"] = r.choice([0, 1, -5, "0"])
        if r.random() < 0.3:
            p["maxValue"] = r.choice([10, 2**63 - 1, "100"])
    elif kind == "FLOAT":
        if r.random() < 0.8:
            p["default"] = r.choice(FLOAT_SPELLINGS)
        if r.random() < 0.3:
            p["minValue"] = r.choice([0, 0.5, "0"])
    elif kind == "STRING":
        if r.random() < 0.8:
            p["default"] = r.choice(STRINGS)
        if r.random() < 0.4:
            p["minLength"] = r.choice([0, 1, 3])
        if r.random() < 0.4:
            p["maxLength"] = r.choice([1, 3, 5, 64])
        if r.random() < 0.2:
            p["allowedValues"] = r.sample(STRINGS[1:], 3)
    else:
        if r.random() < 0.8:
            p["default"] = r.choice(PATHS)
        if r.random() < 0.3:
            p["objectType"] = r.choice(["FILE", "DIRECTORY"])
            p["dataFlow"] = r.choice(["IN", "OUT", "INOUT", "NONE"])
    return p


def template(r: random.Random) -> dict[str, Any]:
    params = [_job_param(r, f"P{i}") for i in range(r.randint(0, 4))]
    steps = []
    chunked = False
    for s in range(r.randint(1, 3)):
        tps = [_task_param(r, f"T{i}") for i in range(r.randint(0, 3))]
        step_chunked = r.random() < 0.15
        if step_chunked:
            tps.append(_chunk_param(r, f"T{len(tps)}"))
            chunked = True
        args = [f"{{{{Param.{p['name']}}}}}" for p in params]
        args += [f"{{{{Task.Param.{t['name']}}}}}" for t in tps]
        step: dict[str, Any] = {
            "name": f"S{s}",
            "script": {"actions": {"onRun": {"command": "echo", "args": args or ["x"]}}},
        }
        if tps:
            space: dict[str, Any] = {"taskParameterDefinitions": tps}
            if len(tps) > 1 and not step_chunked and r.random() < 0.5:
                names = [t["name"] for t in tps]
                r.shuffle(names)
                if r.random() < 0.5:
                    space["combination"] = f"({names[0]}, {names[1]})" + "".join(
                        f" * {n}" for n in names[2:]
                    )
                else:
                    space["combination"] = " * ".join(names)
            step["parameterSpace"] = space
        if s and r.random() < 0.4:
            step["dependencies"] = [{"dependsOn": f"S{r.randrange(s)}"}]
        steps.append(step)
    doc: dict[str, Any] = {
        "specificationVersion": "jobtemplate-2023-09",
        "name": r.choice(["J", "Job é", "j" * 64]),
        "steps": steps,
    }
    if chunked:
        doc["extensions"] = ["TASK_CHUNKING"]
    if params:
        doc["parameterDefinitions"] = params
    return doc


def cases(n: int, seed: int) -> Iterator[Case]:
    for i in range(n):
        case_seed = (seed * 1_000_003 + i) % 2**32
        yield Case(
            name=f"generated/{case_seed}",
            template=template(random.Random(case_seed)),
            template_dir=Path("/tmp/openjd-differential"),
        )
