#!/usr/bin/env python3
# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Run the v0-vs-v1 differential and print a report.

    python scripts/run_differential.py [--spec DIR] [--generated N] [--seed S] [--jsonl OUT]

Cases come from an openjd-specifications checkout (samples and conformance
tests) and, with ``--generated``, from the template generator. Each
disagreement is printed with the first point where the two projections differ,
and grouped by its known-difference class (``known_differences.yaml``) or as
NEW.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test.openjd.differential import _corpus, _generate, _harness, _known  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--spec", type=Path, default=None)
    ap.add_argument("--generated", type=int, default=0, help="number of generated templates")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--jsonl", type=Path, default=None, help="write one line per disagreement")
    ap.add_argument("--show", type=int, default=3, help="examples to print per class")
    args = ap.parse_args()

    if args.spec:
        os.environ["OPENJD_SPECIFICATIONS_DIR"] = str(args.spec)
    spec = _corpus.specifications_dir()
    cases = list(_corpus.spec_cases(spec)) if spec else []
    seed = args.seed if args.seed is not None else random.randrange(1, 2**31)
    if args.generated:
        cases += list(_generate.cases(args.generated, seed))

    known = _known.load()
    start = time.monotonic()
    by_class: dict[str, list] = collections.defaultdict(list)
    n_err_pairs = n_err_text_equal = 0
    for case in cases:
        c = _harness.compare(case)
        if c.error_text_equal is not None:
            n_err_pairs += 1
            n_err_text_equal += int(c.error_text_equal)
        if c.agree:
            continue
        by_class[_known.classify(c, known) or "NEW"].append(c)
    seconds = time.monotonic() - start

    disagree = sum(len(v) for v in by_class.values())
    print(f"spec: {spec}")
    print(f"cases: {len(cases)} ({args.generated} generated, seed {seed}) in {seconds:.1f} s")
    print(f"agree: {len(cases) - disagree}   disagree: {disagree}")
    if n_err_pairs:
        print(f"both rejected: {n_err_pairs}, same error text: {n_err_text_equal}")
    print()
    for cls in sorted(by_class, key=lambda k: (k != "NEW", -len(by_class[k]), k)):
        rows = by_class[cls]
        title = known[cls]["title"] if cls in known else "not in known_differences.yaml"
        print(f"[{cls}] {len(rows)} case(s): {title}")
        for c in rows[: args.show]:
            print(f"    {c.case.name}")
            print(f"        {json.dumps(c.summary(), default=str)[:300]}")
    if args.jsonl:
        with args.jsonl.open("w", encoding="utf-8") as f:
            for cls, rows in sorted(by_class.items()):
                for c in rows:
                    f.write(
                        json.dumps({"class": cls, "case": c.case.name, **c.summary()}, default=str)
                    )
                    f.write("\n")
    return 1 if "NEW" in by_class else 0


if __name__ == "__main__":
    sys.exit(main())
