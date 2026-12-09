# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Cross-implementation differential harness: v0 (pure Python) vs v1 (Rust).

Each case is one job template (plus optional environment templates and job
parameter values). The harness runs the case through the same pipeline on both
implementations

    decode -> preprocess_job_parameters -> create_job -> iterate parameter space

and reduces each result to a plain, JSON-serializable *projection*. Two
implementations agree on a case when their projections are equal.

What is compared:

* the stage a case stops at (``decode``, ``preprocess``, ``create_job``,
  ``iterate``, or ``ok``) -- that is, accept/reject agreement;
* on success: resolved job parameters (type and value), each step's name,
  dependencies, resolved action command/args/timeout, embedded files, step
  and job environments, and the task list from the parameter space iterator.

Error *text* is recorded but not compared: the two implementations word their
errors differently on purpose. ``error_text_equal`` reports it as a metric.
"""

from __future__ import annotations

import enum
import json
import math
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

import openjd.model as v0
import openjd.model._v1 as v1

# The task list of a step is compared in full up to this many tasks; past it,
# the count, the first and the last ``TASK_SAMPLE`` tasks are compared.
TASK_LIMIT = 2000
TASK_SAMPLE = 50

MISSING = "<missing>"

STAGES = ("decode", "preprocess", "create_job", "iterate", "ok")

# The template and working directory of a case that has no file, and the
# base of the PATH values the harness picks. v1 requires an absolute path of
# the host ("/tmp" has no drive letter on Windows); the directory need not exist.
HOST_DIR = Path(tempfile.gettempdir()) / "openjd-differential"


@dataclass
class Case:
    """One differential input."""

    name: str
    template: Any
    environments: list[Any] = field(default_factory=list)
    parameters: Optional[dict[str, Any]] = None
    template_dir: Path = HOST_DIR
    kind: str = "job"  # "job" or "environment"
    # What the corpus file says should happen: "accept", "reject" (a template
    # that must fail validation), "reject-any" (a job test that must fail at
    # some point, possibly only when run), or None (no expectation).
    expect: Optional[str] = None


@dataclass
class Outcome:
    stage: str
    projection: Any = None
    error: Optional[str] = None
    error_type: Optional[str] = None


@dataclass
class Comparison:
    case: Case
    v0: Outcome
    v1: Outcome

    @property
    def agree(self) -> bool:
        return self.v0.stage == self.v1.stage and self.v0.projection == self.v1.projection

    @property
    def error_text_equal(self) -> Optional[bool]:
        if self.v0.error is None or self.v1.error is None:
            return None
        return self.v0.error.strip() == self.v1.error.strip()

    def verdict(self) -> Optional[str]:
        """For a stage difference on a case with an expectation: which side
        the corpus agrees with ("v0", "v1"), or None when it cannot tell."""
        if self.v0.stage == self.v1.stage or self.case.expect is None:
            return None
        if (
            self.case.kind == "environment"
            or self.case.expect in ("accept", "reject")
            and ("/job_templates/" in self.case.name or "/env_templates/" in self.case.name)
        ):
            # A template test (``openjd check``) is about validation only.
            ok0, ok1 = self.v0.stage != "decode", self.v1.stage != "decode"
        else:
            ok0, ok1 = self.v0.stage == "ok", self.v1.stage == "ok"
        if self.case.expect == "accept":
            return "v0" if ok0 and not ok1 else "v1" if ok1 and not ok0 else None
        if self.case.expect == "reject":
            return "v0" if not ok0 and ok1 else "v1" if not ok1 and ok0 else None
        # reject-any: the side that already fails is right; the other side
        # may still fail at run time, which this harness does not reach.
        return "v0?" if not ok0 and ok1 else "v1?" if not ok1 and ok0 else None

    def summary(self) -> dict[str, Any]:
        """A short description of where the two sides first differ."""
        if self.v0.stage != self.v1.stage:
            both_reject = "ok" not in (self.v0.stage, self.v1.stage)
            return {
                "kind": "reject-stage" if both_reject else "stage",
                "corpus_agrees_with": self.verdict(),
                "v0": self.v0.stage,
                "v1": self.v1.stage,
                "v0_error": _short(self.v0.error),
                "v1_error": _short(self.v1.error),
            }
        path, a, b = first_difference(self.v0.projection, self.v1.projection)
        order = _task_order_only(self.v0.projection, self.v1.projection, path)
        return {"kind": "task-order" if order else "value", "path": path, "v0": a, "v1": b}


def _task_order_only(a: Any, b: Any, path: str) -> bool:
    """True when the first difference is inside a step's task list and the
    two task lists hold the same tasks in another order."""
    if ".tasks." not in path or not path.startswith("$.steps["):
        return False
    i = int(path[len("$.steps[") : path.index("]")])
    ta, tb = a["steps"][i]["tasks"], b["steps"][i]["tasks"]
    if ta.get("count") != tb.get("count") or "tasks" not in ta or "tasks" not in tb:
        return False
    key = lambda t: json.dumps(t, sort_keys=True)  # noqa: E731
    return sorted(map(key, ta["tasks"])) == sorted(map(key, tb["tasks"]))


def _short(text: Optional[str], limit: int = 240) -> Optional[str]:
    if text is None:
        return None
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def first_difference(a: Any, b: Any, path: str = "$") -> tuple[str, Any, Any]:
    if type(a) is not type(b):
        return path, a, b
    if isinstance(a, dict):
        for key in sorted(set(a) | set(b), key=str):
            if a.get(key, MISSING) != b.get(key, MISSING):
                return first_difference(a.get(key, MISSING), b.get(key, MISSING), f"{path}.{key}")
    elif isinstance(a, list):
        if len(a) != len(b):
            return f"{path}.length", len(a), len(b)
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return first_difference(x, y, f"{path}[{i}]")
    return path, a, b


# ---------------------------------------------------------------------------
# Canonical projection. Both implementations expose the same attribute names
# (v1 offers camelCase aliases), so one projection serves both.
# ---------------------------------------------------------------------------


def type_name(t: Any) -> str:
    if t is None:
        return MISSING
    if hasattr(t, "as_str"):
        return t.as_str()
    if isinstance(t, enum.Enum):
        return str(t.value)
    return str(t).rsplit(".", 1)[-1]


def scalar(x: Any) -> Any:
    if x is None or isinstance(x, (bool, int)):
        return x
    if isinstance(x, float):
        return repr(x) if not math.isfinite(x) else x
    if isinstance(x, enum.Enum) or hasattr(x, "as_str"):
        return type_name(x)
    # str, v1 FormatString, v0 FormatString (a str subclass), Decimal, ...
    return _GENERATED_REF.sub(r"\1_<generated>", str(x))


# A reference to a SimpleAction's generated embedded file, in a format string.
_GENERATED_REF = re.compile(r"(Task\.File\.[A-Za-z0-9_]+?)_(?:[A-Za-z0-9]{6}|script)\b")


def get(obj: Any, *names: str) -> Any:
    for n in names:
        if obj is not None and hasattr(obj, n):
            return getattr(obj, n)
    return MISSING


def _structured(value: Any) -> Any:
    """LIST and BOOL values: v1 returns JSON text, v0 Python objects (and v0
    keeps a LIST[LIST[INT]] row as JSON text). Compare the decoded value.
    Numbers keep their spelling (``2`` and ``2.0`` differ)."""
    if not isinstance(value, (str, list, tuple, bool, int, float, type(None))):
        value = str(value)  # v1 ExprValue: its str() is JSON
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return value
    if isinstance(value, (list, tuple)):
        return [_structured(x) for x in value]
    return scalar(value)


def pvalue(v: Any) -> Any:
    """A typed parameter value -> [TYPE, value]."""
    kind = type_name(get(v, "type"))
    value = get(v, "value")
    if kind.startswith("LIST") or kind == "BOOL":
        value = _structured(value)
    elif isinstance(value, (list, tuple)):
        value = [scalar(x) for x in value]
    else:
        value = scalar(value)
    return [kind, value]


# A SimpleAction's embedded file gets an implementation-chosen name: v0 adds a
# random 6-character suffix, v1 the fixed suffix "_script". Both are allowed.
_GENERATED_FILENAME = re.compile(r"_(?:[A-Za-z0-9]{6}|script)((?:\.[A-Za-z0-9]+)?)$")


def generated_filename(name: Any) -> Any:
    if isinstance(name, str):
        return _GENERATED_FILENAME.sub(r"_<generated>\1", name)
    return name


def action(a: Any) -> Any:
    if a is None or a is MISSING:
        return None
    timeout = get(a, "timeout")
    return {
        "command": scalar(get(a, "command")),
        "args": (
            [scalar(x) for x in (get(a, "args") or [])]
            if get(a, "args") is not MISSING
            else MISSING
        ),
        # v0 holds an int, v1 the template's string; compare the text.
        "timeout": None if timeout in (None, MISSING) else str(scalar(timeout)),
    }


def embedded_files(files: Any) -> Any:
    if not files or files is MISSING:
        return []
    out = []
    for f in files:
        out.append(
            {
                "name": generated_filename(scalar(get(f, "name"))),
                "type": type_name(get(f, "type")),
                "filename": generated_filename(scalar(get(f, "filename"))),
                "runnable": scalar(get(f, "runnable")),
                "data": scalar(get(f, "data")),
            }
        )
    return out


def environment(env: Any) -> Any:
    script = get(env, "script")
    actions = get(script, "actions") if script not in (None, MISSING) else None
    variables = get(env, "variables")
    return {
        "name": scalar(get(env, "name")),
        "variables": (
            {str(k): scalar(v) for k, v in variables.items()}
            if isinstance(variables, dict)
            else scalar(variables) if variables not in (None, MISSING) else None
        ),
        "onEnter": action(get(actions, "onEnter")) if actions not in (None, MISSING) else None,
        "onExit": action(get(actions, "onExit")) if actions not in (None, MISSING) else None,
        "embeddedFiles": (
            embedded_files(get(script, "embeddedFiles")) if script not in (None, MISSING) else []
        ),
    }


def environments(envs: Any) -> Any:
    if not envs or envs is MISSING:
        return []
    return [environment(e) for e in envs]


def tasks(it: Any) -> Any:
    n = len(it)
    if n <= TASK_LIMIT:
        items = list(it)
        return {"count": n, "tasks": [task(t) for t in items]}
    first = [task(it[i]) for i in range(TASK_SAMPLE)]
    last = [task(it[i]) for i in range(n - TASK_SAMPLE, n)]
    return {"count": n, "first": first, "last": last}


def task(t: dict) -> Any:
    return {str(k): pvalue(v) for k, v in sorted(t.items())}


def dependencies(deps: Any) -> Any:
    if not deps or deps is MISSING:
        return []
    return sorted(str(get(d, "dependsOn")) for d in deps)


def step(s: Any, iterator: Callable[[Any], Any]) -> Any:
    script = get(s, "script")
    actions = get(script, "actions")
    space = get(s, "parameterSpace")
    return {
        "name": scalar(get(s, "name")),
        "dependencies": dependencies(get(s, "dependencies")),
        "onRun": action(get(actions, "onRun")),
        "embeddedFiles": embedded_files(get(script, "embeddedFiles")),
        "stepEnvironments": environments(get(s, "stepEnvironments")),
        "tasks": tasks(iterator(space)) if space not in (None, MISSING) else None,
    }


def job(j: Any, iterator: Callable[[Any], Any]) -> Any:
    return {
        "name": scalar(get(j, "name")),
        "parameters": {str(k): pvalue(v) for k, v in sorted((get(j, "parameters") or {}).items())},
        "jobEnvironments": environments(get(j, "jobEnvironments")),
        "steps": [step(s, iterator) for s in get(j, "steps")],
    }


# ---------------------------------------------------------------------------
# The two pipelines.
# ---------------------------------------------------------------------------


def _extensions(doc: Any) -> list[str]:
    if isinstance(doc, dict) and isinstance(doc.get("extensions"), list):
        return [e for e in doc["extensions"] if isinstance(e, str)]
    return []


class Impl:
    name = ""

    def decode_job(self, doc: Any, extensions: list[str]) -> Any:
        raise NotImplementedError

    def decode_env(self, doc: Any, extensions: list[str]) -> Any:
        raise NotImplementedError

    def preprocess(self, t: Any, values: dict, envs: list, template_dir: Path) -> Any:
        raise NotImplementedError

    def create_job(self, t: Any, values: Any, envs: list) -> Any:
        raise NotImplementedError

    def iterator(self, space: Any) -> Any:
        raise NotImplementedError

    def run(self, case: Case) -> Outcome:
        stage = "decode"
        try:
            if case.kind == "environment":
                env = self.decode_env(case.template, _extensions(case.template))
                return Outcome("ok", {"environment": environment(get(env, "environment"))})
            t = self.decode_job(case.template, _extensions(case.template))
            envs = [self.decode_env(e, _extensions(e)) for e in case.environments]
            stage = "preprocess"
            values = self.preprocess(
                t,
                case.parameters if case.parameters is not None else synth_values(case.template),
                envs,
                case.template_dir,
            )
            stage = "create_job"
            j = self.create_job(t, values, envs)
            stage = "iterate"
            projection = job(j, self.iterator)
            return Outcome("ok", projection)
        except Exception as e:  # noqa: BLE001 -- any exception is an outcome
            return Outcome(stage, None, str(e), type(e).__name__)


class V0(Impl):
    name = "v0"

    def decode_job(self, doc, extensions):
        return v0.decode_job_template(template=doc, supported_extensions=extensions)

    def decode_env(self, doc, extensions):
        return v0.decode_environment_template(template=doc, supported_extensions=extensions)

    def preprocess(self, t, values, envs, template_dir):
        return v0.preprocess_job_parameters(
            job_template=t,
            job_parameter_values=values,
            job_template_dir=template_dir,
            current_working_dir=template_dir,
            environment_templates=envs or None,
        )

    def create_job(self, t, values, envs):
        return v0.create_job(
            job_template=t, job_parameter_values=values, environment_templates=envs or None
        )

    def iterator(self, space):
        return v0.StepParameterSpaceIterator(space=space)


class V1(Impl):
    name = "v1"

    def decode_job(self, doc, extensions):
        return v1.decode_job_template(doc, supported_extensions=extensions)

    def decode_env(self, doc, extensions):
        return v1.decode_environment_template(doc, supported_extensions=extensions)

    def preprocess(self, t, values, envs, template_dir):
        return v1.preprocess_job_parameters(
            job_template=t,
            job_parameter_values=values,
            job_template_dir=template_dir,
            current_working_dir=template_dir,
            environment_templates=envs or None,
        )

    def create_job(self, t, values, envs):
        return v1.create_job(
            job_template=t, job_parameter_values=values, environment_templates=envs or None
        )

    def iterator(self, space):
        return v1.job.StepParameterSpaceIterator(space=space)


IMPLS = (V0(), V1())


def compare(case: Case) -> Comparison:
    return Comparison(case, IMPLS[0].run(case), IMPLS[1].run(case))


# ---------------------------------------------------------------------------
# Job parameter values for templates that need them.
# ---------------------------------------------------------------------------


_LIST_VALUES: dict[str, Any] = {
    "LIST[STRING]": ["x"],
    "LIST[PATH]": [str(HOST_DIR / "value")],
    "LIST[INT]": [1],
    "LIST[FLOAT]": [1.5],
    "LIST[BOOL]": [True],
    "LIST[LIST[INT]]": [[1]],
}


def synth_values(doc: Any) -> dict[str, Any]:
    """Pick a value for each job parameter that has no default.

    The value is derived from the template text only, so both implementations
    receive exactly the same input.
    """
    out: dict[str, Any] = {}
    if not isinstance(doc, dict) or not isinstance(doc.get("parameterDefinitions"), list):
        return out
    for p in doc["parameterDefinitions"]:
        if not isinstance(p, dict) or "default" in p or not isinstance(p.get("name"), str):
            continue
        allowed = p.get("allowedValues")
        if isinstance(allowed, list) and allowed:
            out[p["name"]] = allowed[0]
            continue
        kind = p.get("type")
        lo = p.get("minValue")
        if kind == "INT":
            out[p["name"]] = lo if isinstance(lo, int) else 1
        elif kind == "FLOAT":
            out[p["name"]] = lo if isinstance(lo, (int, float)) else 1.5
        elif kind == "STRING":
            min_length = p.get("minLength")
            n = min_length if isinstance(min_length, int) else 1
            out[p["name"]] = "x" * max(n, 1)
        elif kind == "PATH":
            out[p["name"]] = str(HOST_DIR / "value")
        elif kind == "BOOL":
            out[p["name"]] = True
        elif kind == "RANGE_EXPR":
            out[p["name"]] = "1-3"
        elif isinstance(kind, str) and kind.startswith("LIST["):
            out[p["name"]] = _LIST_VALUES.get(kind, [])
    return out


def to_json(c: Comparison) -> str:
    return json.dumps(
        {"case": c.case.name, "agree": c.agree, **({} if c.agree else c.summary())},
        default=str,
        sort_keys=True,
    )
