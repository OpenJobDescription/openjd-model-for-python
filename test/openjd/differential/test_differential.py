# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""v0-vs-v1 differential tests.

* Every template of the specification corpus and of a fixed-seed generated
  set runs through both implementations; a difference that is not a known
  class (known_differences.yaml) fails.
* A known class that no longer occurs fails too, so the file shrinks as the
  implementations converge.
* A planted change in v1 is caught (the differential guards itself).
* Each class matches only the cause it names (the matcher tests below).

The corpus tests need an openjd-specifications checkout
(``OPENJD_SPECIFICATIONS_DIR`` or a sibling directory) and are skipped
without one.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from . import _corpus, _generate, _harness, _known

GENERATED_SEED = 1
GENERATED_COUNT = 1500

KNOWN = _known.load()
_SPEC_DIR = _corpus.specifications_dir()
SPEC = _SPEC_DIR if _SPEC_DIR is not None else Path("openjd-specifications")
needs_spec = pytest.mark.skipif(_SPEC_DIR is None, reason="no openjd-specifications checkout")
# A full corpus run takes longer than the suite's 30 s default.
corpus_timeout = pytest.mark.timeout(600)


def _new(cases) -> tuple[list[_harness.Comparison], set[str]]:
    new, seen = [], set()
    for case in cases:
        c = _harness.compare(case)
        if c.agree:
            continue
        cls = _known.classify(c, KNOWN)
        if cls is None:
            new.append(c)
        else:
            seen.add(cls)
    return new, seen


def _report(new: list[_harness.Comparison]) -> str:
    return "\n".join(_harness.to_json(c) for c in new[:20])


@needs_spec
@corpus_timeout
def test_corpus_has_no_new_differences() -> None:
    new, _ = _new(_corpus.spec_cases(SPEC))
    assert not new, f"{len(new)} new v0/v1 difference(s):\n{_report(new)}"


@pytest.mark.timeout(120)
def test_generated_set_has_no_new_differences() -> None:
    new, _ = _new(_generate.cases(GENERATED_COUNT, GENERATED_SEED))
    assert not new, f"{len(new)} new v0/v1 difference(s):\n{_report(new)}"


@needs_spec
@corpus_timeout
def test_every_known_class_still_occurs() -> None:
    cases = list(_corpus.spec_cases(SPEC)) + list(_generate.cases(GENERATED_COUNT, GENERATED_SEED))
    _, seen = _new(cases)
    stale = sorted(set(KNOWN) - seen)
    assert not stale, f"known classes that no case shows any more (delete them): {stale}"


@pytest.mark.fuzz
@settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.integers(min_value=0, max_value=2**32 - 1))
def test_generated_seed_has_no_new_differences(seed: int) -> None:
    new, _ = _new(_generate.cases(1, seed))
    assert not new, f"replay: run_differential.py --generated 1 --seed {seed}\n{_report(new)}"


@needs_spec
def test_a_planted_change_in_v1_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    """Drop the last task of every step on the v1 side: the differential must
    report it as a NEW difference, not as a known class."""

    real = _harness.V1.iterator

    class DropLast:
        def __init__(self, it):
            self._items = list(it)[:-1]

        def __len__(self):
            return len(self._items)

        def __iter__(self):
            return iter(self._items)

        def __getitem__(self, i):
            return self._items[i]

    monkeypatch.setattr(_harness.V1, "iterator", lambda self, space: DropLast(real(self, space)))
    sample = [
        c
        for c in _corpus.spec_cases(SPEC)
        if "/base/jobs/" in c.name and "parameterSpace" in str(c.template)
    ][:40]
    new, _ = _new(sample)
    assert new, "the planted change went unnoticed"
    assert all(c.summary()["path"].endswith(".tasks.count") for c in new)


# ---------------------------------------------------------------------------
# Each class matches only the cause it names. These build a comparison by
# hand, so they need neither implementation to have the bug.
# ---------------------------------------------------------------------------


def _int_step(range_: Any, combination: Optional[str] = None, other: Any = None) -> Any:
    defs = [{"name": "A", "type": "INT", "range": range_}]
    if other is not None:
        defs.append({"name": "B", "type": "INT", "range": other})
    space: dict[str, Any] = {"taskParameterDefinitions": defs}
    if combination:
        space["combination"] = combination
    return {
        "specificationVersion": "jobtemplate-2023-09",
        "name": "J",
        "steps": [
            {
                "name": "S",
                "parameterSpace": space,
                "script": {"actions": {"onRun": {"command": "echo"}}},
            }
        ],
    }


def _job(tasks: list[dict[str, Any]]) -> Any:
    """A projection with one step. An int task value is an INT, a str a FLOAT."""

    def value(v: Any) -> list[str]:
        return ["INT", str(v)] if isinstance(v, int) else ["FLOAT", v]

    return {
        "name": "J",
        "parameters": {},
        "jobEnvironments": [],
        "steps": [
            {
                "name": "S",
                "tasks": {
                    "count": len(tasks),
                    "tasks": [{k: value(v) for k, v in sorted(t.items())} for t in tasks],
                },
            }
        ],
    }


def _tasks_comparison(template: Any, v0_tasks: list, v1_tasks: list) -> _harness.Comparison:
    return _harness.Comparison(
        _harness.Case(name="hand/tasks", template=template),
        _harness.Outcome("ok", _job(v0_tasks)),
        _harness.Outcome("ok", _job(v1_tasks)),
    )


def _a(values: list[int]) -> list[dict[str, int]]:
    return [{"A": v} for v in values]


def test_range_order_matches_a_negative_step_range_put_in_increasing_order() -> None:
    c = _tasks_comparison(_int_step("10-1:-3"), _a([10, 7, 4, 1]), _a([1, 4, 7, 10]))
    assert c.summary()["kind"] == "task-order"
    assert _known.classify(c, KNOWN) == "range-order"


def test_range_order_matches_inside_a_product() -> None:
    template = _int_step("3-1:-1", "B * A", "1-2")
    v0 = [{"B": b, "A": a} for b in (1, 2) for a in (3, 2, 1)]
    v1 = [{"B": b, "A": a} for b in (1, 2) for a in (1, 2, 3)]
    assert _known.classify(_tasks_comparison(template, v0, v1), KNOWN) == "range-order"


def test_range_order_matches_inside_an_association() -> None:
    """v1 puts A in increasing order before it pairs A with B."""
    template = _int_step("2-0:-2", "(A, B)", "5,6")
    v0 = [{"A": 2, "B": 5}, {"A": 0, "B": 6}]
    v1 = [{"A": 0, "B": 5}, {"A": 2, "B": 6}]
    c = _tasks_comparison(template, v0, v1)
    assert c.summary()["kind"] == "value"
    assert _known.classify(c, KNOWN) == "range-order"


def test_range_order_with_a_second_difference_needs_that_one_known() -> None:
    """After the order, the next difference must be a class of its own: a
    FLOAT spelling is one, an INT that changed is not."""
    template = _int_step("2-1:-1")
    v0 = [{"A": 2, "F": "5E+300"}, {"A": 1, "F": "5E+300"}]
    spelled = [{"A": 1, "F": "5e+300"}, {"A": 2, "F": "5e+300"}]
    changed = [{"A": 1, "F": "5E+300"}, {"A": 3, "F": "5E+300"}]
    assert _known.classify(_tasks_comparison(template, v0, spelled), KNOWN) == "range-order"
    assert _known.classify(_tasks_comparison(template, v0, changed), KNOWN) is None


@pytest.mark.parametrize(
    "range_, v0, v1",
    [
        # an ascending range that v1 reorders
        ("1-3", [1, 2, 3], [3, 2, 1]),
        ("1,2,3", [1, 2, 3], [2, 1, 3]),
        # a negative-step range that v1 orders, but not increasing
        ("3-1:-1", [3, 2, 1], [2, 3, 1]),
    ],
)
def test_range_order_does_not_match_another_order_change(range_: str, v0: list, v1: list) -> None:
    c = _tasks_comparison(_int_step(range_), _a(v0), _a(v1))
    assert c.summary()["kind"] == "task-order"
    assert _known.classify(c, KNOWN) is None


def test_range_order_does_not_match_a_changed_product_order() -> None:
    """A is reversed, but v1 also iterates the product A * B the other way."""
    template = _int_step("2-1:-1", "B * A", "1-2")
    v0 = [{"B": b, "A": a} for b in (1, 2) for a in (2, 1)]
    v1 = [{"B": b, "A": a} for a in (1, 2) for b in (1, 2)]
    c = _tasks_comparison(template, v0, v1)
    assert c.summary()["kind"] == "task-order"
    assert _known.classify(c, KNOWN) is None


def test_range_expr_spelling_does_not_match_other_integers() -> None:
    """v1 iterates "5-1" as 2..6 instead of 1..5: a value difference whose
    texts are integer range texts, but not the same integers."""
    c = _tasks_comparison(_int_step("5-1"), _a([5, 4, 3, 2, 1]), _a([2, 3, 4, 5, 6]))
    assert c.summary() == {
        "kind": "value",
        "path": "$.steps[0].tasks.tasks[0].A[1]",
        "v0": "5",
        "v1": "2",
    }
    assert _known.classify(c, KNOWN) is None


def _parameter_comparison(v0: list[str], v1: list[str]) -> _harness.Comparison:
    return _harness.Comparison(
        _harness.Case(name="hand/parameter", template={}),
        _harness.Outcome("ok", {"parameters": {"F": v0}}),
        _harness.Outcome("ok", {"parameters": {"F": v1}}),
    )


def test_range_expr_spelling_matches_the_same_integers() -> None:
    c = _parameter_comparison(["RANGE_EXPR", "1,3,5,7"], ["RANGE_EXPR", "1-7:2"])
    assert _known.classify(c, KNOWN) == "range-expr-spelling"


@pytest.mark.parametrize(
    "v0, v1",
    [
        (["STRING", "3,1,2"], ["STRING", "1,2,3"]),
        (["INT", " 7"], ["INT", "7"]),
        (["RANGE_EXPR", "1-3"], ["RANGE_EXPR", "1-4"]),
    ],
)
def test_range_expr_spelling_does_not_match_another_value(v0: list[str], v1: list[str]) -> None:
    assert _known.classify(_parameter_comparison(v0, v1), KNOWN) is None


def _stage_comparison(v0: _harness.Outcome, v1: _harness.Outcome) -> _harness.Comparison:
    return _harness.Comparison(_harness.Case(name="hand/stage", template={}), v0, v1)


def test_v0_raw_value_error_matches_its_error() -> None:
    c = _stage_comparison(
        _harness.Outcome("iterate", error="invalid literal for int() with base 10: 'abc'"),
        _harness.Outcome(
            "create_job", error="Task parameter 'X' range[1]: value 'abc' is not an integer"
        ),
    )
    assert _known.classify(c, KNOWN) == "v0-raw-value-error"


@pytest.mark.parametrize(
    "v0, v1",
    [
        # a new v0 iteration bug
        (
            _harness.Outcome("iterate", error="list index out of range"),
            _harness.Outcome("create_job", error="value 'abc' is not an integer"),
        ),
        # v1 accepts what v0 refuses with the bare ValueError
        (
            _harness.Outcome("iterate", error="invalid literal for int() with base 10: 'abc'"),
            _harness.Outcome("ok", {}),
        ),
    ],
)
def test_v0_raw_value_error_does_not_match_another_failure(
    v0: _harness.Outcome, v1: _harness.Outcome
) -> None:
    assert _known.classify(_stage_comparison(v0, v1), KNOWN) is None
