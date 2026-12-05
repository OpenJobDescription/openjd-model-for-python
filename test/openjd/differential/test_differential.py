# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""v0-vs-v1 differential tests.

* Every template of the specification corpus and of a fixed-seed generated
  set runs through both implementations; a difference that is not a known
  class (known_differences.yaml) fails.
* A known class that no longer occurs fails too, so the file shrinks as the
  implementations converge.
* A planted change in v1 is caught (the differential guards itself).

The corpus tests need an openjd-specifications checkout
(``OPENJD_SPECIFICATIONS_DIR`` or a sibling directory) and are skipped
without one. The Hypothesis test is opt-in (``-m fuzz``).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import openjd.model._v1 as v1

from . import _corpus, _generate, _harness, _known

GENERATED_SEED = 1
GENERATED_COUNT = 1500

KNOWN = _known.load()
_SPEC_DIR = _corpus.specifications_dir()
SPEC = _SPEC_DIR if _SPEC_DIR is not None else Path("openjd-specifications")
needs_spec = pytest.mark.skipif(_SPEC_DIR is None, reason="no openjd-specifications checkout")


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
def test_corpus_has_no_new_differences() -> None:
    new, _ = _new(_corpus.spec_cases(SPEC))
    assert not new, f"{len(new)} new v0/v1 difference(s):\n{_report(new)}"


def test_generated_set_has_no_new_differences() -> None:
    new, _ = _new(_generate.cases(GENERATED_COUNT, GENERATED_SEED))
    assert not new, f"{len(new)} new v0/v1 difference(s):\n{_report(new)}"


@needs_spec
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


@pytest.mark.xfail(
    strict=True, reason="v1 refuses an empty Python list for a LIST parameter; v0 accepts it"
)
def test_v1_accepts_an_empty_list_value() -> None:
    doc = {
        "specificationVersion": "jobtemplate-2023-09",
        "extensions": ["EXPR"],
        "name": "J",
        "parameterDefinitions": [{"name": "L", "type": "LIST[STRING]"}],
        "steps": [{"name": "S", "script": {"actions": {"onRun": {"command": "echo"}}}}],
    }
    t = v1.decode_job_template(doc, supported_extensions=["EXPR"])
    values = v1.preprocess_job_parameters(
        job_template=t,
        job_parameter_values={"L": []},
        job_template_dir=Path("/tmp"),
        current_working_dir=Path("/tmp"),
    )
    assert str(values["L"].value) == "[]"
