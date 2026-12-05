# v0 / v1 differential

This package ships two implementations of the same model: `openjd.model`
(v0, pure Python) and `openjd.model._v1` (Rust-backed). This directory runs
the same inputs through both and compares the results.

Each input goes through these steps:
`decode → preprocess_job_parameters → create_job → StepParameterSpaceIterator`.
Each result is reduced to a plain projection:

- the stage the input stops at (accept/reject agreement);
- the resolved job parameters (type and written value);
- for each step: the resolved `onRun` command, args and timeout; the
  embedded files; the step and job environments; and the full task list.

Error text is recorded but not compared.

## Inputs

| Source | Cases |
|---|---|
| `openjd-specifications/samples/v2023-09` | the published samples |
| `openjd-specifications/conformance-tests/*/*/{job_templates,env_templates}` | valid and `.invalid` templates |
| `openjd-specifications/conformance-tests/*/*/jobs/*.test.yaml` | templates with their own parameter values and environments |
| `_generate.py` | seeded, nearly valid templates: number spellings, non-ASCII lengths, descending ranges, edge PATHs, combinations, NONCONTIGUOUS chunks |

The specifications checkout comes from `OPENJD_SPECIFICATIONS_DIR` or from a
sibling `../openjd-specifications`.

## Known differences

`known_differences.yaml` lists each known class. It names the side that the
specification or the conformance corpus says is wrong (or both), and the
matchers for the class.

- A difference that no class matches is NEW, and the tests fail.
- A class that no case shows any more is stale, and the tests fail.
- `test_a_planted_change_in_v1_is_caught` drops one task from each v1 step
  and checks that the differential reports it.

## Running

```bash
# The tests. The Hypothesis seed search is opt-in with -m fuzz.
hatch run test-subset test/openjd/differential
pytest test/openjd/differential -m fuzz --no-cov

# A report, grouped by class. Exit status 1 if there is a NEW difference.
python scripts/run_differential.py --generated 5000 --seed 1
python scripts/run_differential.py --generated 1 --seed <case seed>   # replay one case
```
