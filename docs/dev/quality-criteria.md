# openjd-model-for-python Quality Criteria

The single source of truth for what "good" means in this repository and for
what counts as evidence that a piece of work meets that bar. Two skills apply
it:

| Skill | Applies the criteria to |
|-------|-------------------------|
| [`eval-bindings`](../../skills/eval-bindings/SKILL.md) | A whole binding component (`expr`, `model` or `sessions`), to produce a quality report |
| [`implement-change`](../../skills/implement-change/SKILL.md) | One change and its blast radius, in the audit step of its audit/fix loop |

Change a criterion here, not in either skill. The skills define *scope* and
*procedure*. This file defines *criteria*, *evidence*, *labels*, and
*severity*. A skill MAY narrow which criteria it applies. It MUST NOT redefine
any of them. Where a skill, `AGENTS.md` or `DEVELOPMENT.md` summarizes a
criterion and the summary disagrees with this file, this file wins and the
summary should be fixed.

MUST, SHOULD, and MAY are used in the RFC 2119 sense.

## 1. The artifacts

This repository holds two implementations of the same specifications:

- the **pure-Python reference** (v0): `openjd.model` and its alias
  `openjd.model.v0`, under `src/openjd/model/`, built on Pydantic, with its
  tests in `test/openjd/model_v0/`; and
- the **Rust-backed bindings** (v1): a PyO3 extension, `openjd._openjd_rs`,
  that wraps the openjd-rs crates `openjd-expr`, `openjd-model` and
  `openjd-sessions` and is surfaced as `openjd.expr`, `openjd.model._v1`, and
  `openjd.sessions._v1` (whose wrapper lives in
  [openjd-sessions-for-python](https://github.com/OpenJobDescription/openjd-sessions-for-python)).

v1 is the primary interface. v0 is deprecated: it takes bug fixes but no new
features, and it stays until its consumers have moved to v1 (Q19). Q7 gives
the rule.

Every binding component has these artifacts, which MUST stay aligned. Every
criterion below is about the relationship between them:

1. **Python interface spec** in `specs/python-<component>-interface.md`. It is
   the component's public-API document: what each public symbol is for, its
   signature, its invariants and its error behavior, why the binding differs
   from the reference where it does, and which features are v1-only (Q7).
2. **PyO3 binding source** in `rust-bindings/src/<component>/`, plus its
   registration in `rust-bindings/src/lib.rs`.
3. **Python wrapper module**: `src/openjd/expr/`, `src/openjd/model/_v1/`, or
   openjd-sessions-for-python's `src/openjd/sessions/_v1/`, together with the
   type stub `src/openjd/_openjd_rs.pyi`.
4. **Tests**: `test/openjd/expr/`, `test/openjd/model_v1/` (with
   `test/openjd/model_v0/` for the reference), and
   `test/openjd/sessions/` here plus openjd-sessions-for-python's
   `test/openjd/sessions_v0/` and `sessions_v1/`. Each component's
   `test_known_gaps.py` holds only `xfail` tests (Q4).
5. **The references** the bindings answer to: the pure-Python reference
   (the `eval-bindings` skill's "Pure-Python Reference Branch" table names
   the branch per component) and the Rust crate each component wraps.

The pure-Python reference has no interface spec in this repository. Its
specification is the OpenJD specification itself (Q5), and its public
interface is governed by `DEVELOPMENT.md` "The Package's Public Interface".

## 2. Criteria

Each criterion has a stable ID. Findings MUST cite the ID of the criterion
they fall under, so that reports and audits can be compared over time. The
`eval-bindings` skill's "Five Alignment Criteria", "Isolation Requirement" and
"PyO3-Specific Concerns" are summaries of Q1, Q2, Q7, Q18, Q19 and Q20.

**Q1. Specs describe the code.** The Python interface specs MUST accurately
and completely describe what the bindings and wrapper modules expose and do,
including goals, design rationale, the reason for every difference from the
pure-Python reference, and the features that are v1-only (Q7). Every significant part of the implementation SHOULD
be covered at an appropriate level of abstraction. A spec that describes behavior the code no longer has is a defect, even when
the code is right. Text that describes the pure-Python reference, such as
`README.md` and docstrings in `src/openjd/model/`, MUST describe what it does.

**Q2. Public API.** Each component MUST expose precisely the API its spec
describes and nothing more:

- Every public symbol (class, function, method, exception, constant) that the
  bindings register and the wrapper module re-exports MUST appear in the
  spec, and every symbol the spec lists MUST be importable from the module
  the spec names. There is no generated listing of the public API, so the
  check is by hand: compare the spec with the public names of the module,
  for example
  `python -c "import openjd.expr as m; print(sorted(n for n in dir(m) if not n.startswith('_')))"`.
- Symbols the wrapper re-exports MUST have the names and modules the spec
  promises. A name that must be reachable but is not in the spec carries a
  leading underscore (`AGENTS.md` "Coding Style").
- `src/openjd/_openjd_rs.pyi` MUST match the bindings. It is regenerated
  with `scripts/generate_stubs.sh` whenever a public binding signature
  changes.
- Python signatures follow `DEVELOPMENT.md` "Coding Style Requirements":
  keyword-only arguments for public functions, an underscore prefix for
  private modules and names, and a `Raises:` section for every exception a
  public function raises.
- Every public Python symbol has a docstring, and every `#[pyclass]`,
  `#[pyfunction]` and `#[pymethods]` item has a `///` doc comment, which
  pyo3-stub-gen carries into the stub. `cargo doc -D warnings` runs in CI.

Docstrings and doc comments MUST be accurate. The API SHOULD be ergonomic and
consistent across the components and with the pure-Python reference.

A change to a public symbol of the pure-Python reference is a change to the
package's public interface as `DEVELOPMENT.md` defines it. Only a bug fix
makes one, because new public API goes to `_v1`, never to the reference
(Q7), and it is a breaking change unless it only adds.

**Q3. Code implements the specs.** Code MUST faithfully implement what the
specs say. Error messages MUST be high quality: specific, actionable, located
(a field path such as `steps[0] -> script -> actions -> onRun -> command:`, or
an expression caret), and consistent with the pure-Python reference where one
exists. Exceptions MUST be the classes the spec names. Naming MUST be
consistent within the component and across the components, and names MUST be
clear (Q16).

**Q4. Tests confirm the specs.** Tests MUST confirm that the implementation
does what the specs say. They SHOULD cover both the happy path and edge cases,
and be organized so a reviewer can find the test for a given spec statement.
Tests for decoding, validation or evaluation failures MUST assert the
exception class, the full message, and, for the model, the field path, as
[`AGENTS.md` "Test Quality Standard"](../../AGENTS.md#test-quality-standard)
describes. A behavior counts as tested only if breaking it makes a test fail
(see §3); the coverage gate in `hatch run test` (94%) is a floor, not evidence
that a behavior is tested. `test_known_gaps.py` holds only `xfail` tests that
document a gap. When a gap is resolved, its test moves to the file that
covers that surface, and does not stay in `test_known_gaps.py` as a passing
test. For behavior that differs by platform, the test runs on that platform
(Q17).

**Q5. Conformance to the OpenJD specifications.** Behavior MUST comply with
the formal specifications and conformance tests in
[openjd-specifications](https://github.com/OpenJobDescription/openjd-specifications).
The relevant documents are listed in the `eval-bindings` skill's
"Specification References" table. This holds for the pure-Python reference
and for the bindings alike.

**Q6. Python and Rust practice and performance.** Python code SHOULD be
idiomatic and typed so that `hatch run typing` (mypy) checks it. Rust code in
the bindings MUST prefer `Result` to panicking on input-dependent failures: a
panic reaches Python as `pyo3_runtime.PanicException`, which derives from
`BaseException`, so `except Exception` does not catch it. Arithmetic and
narrowing conversions on a size, count, or index that input can set MUST be
checked, and the conversion from a Python `int` to a Rust integer MUST raise
for a value out of range rather than wrap. Recursion whose depth input can
set MUST be bounded, on both sides of the boundary: a binding that converts a
nested Python list or dict recursively, and Python code that walks a nested
value, both have a depth limit. Algorithms MUST NOT be `O(N²)` when `O(N)` is
readily available. Performance is balanced against readability, not
maximized.

**Q7. Reference parity, one way.** `_v1` is the primary interface, and parity
runs from the pure-Python reference to `_v1` only, so that the reference's
consumers can migrate. The reference never has to catch up with `_v1`.

- For each public function, class, method, and exception in the reference,
  the binding MUST offer a counterpart with a compatible name, signature,
  return type and error behavior, or the spec MUST document the divergence
  as intentional and say why. The reference uses Pydantic in its interface
  and the bindings do not, so some differences are expected; each one is
  documented.
- Every reference test case SHOULD have a counterpart that exercises the
  same behavior through the binding: a test in `test/openjd/model_v0/` has
  one in `test/openjd/model_v1/`, and a test in openjd-sessions-for-python's
  `sessions_v0/` has one in `sessions_v1/`.
- New features go to `_v1` only: spec extensions such as ENV_PARAMS and any
  later RFC extension, new public API, and new options. A change MUST NOT add
  to the reference's public API. The spec lists each such feature as
  v1-only, not as a divergence to justify.
- The reference still takes bug fixes of every kind: crashes, wrong
  acceptance or rejection, wrong results, and wrong error messages. A bug in
  both implementations MUST be fixed in both. A fix goes to `_v1` alone only
  when the reference's behavior is not a bug, and the change says why.

**Q8. Consistency beyond the component.** A change to a concept MUST carry
through everywhere the concept appears: the other components' specs and code,
`README.md`, `AGENTS.md`, `DEVELOPMENT.md`, `CONTRIBUTING.md`, `docs/dev/`,
`skills/`, `reports/`, docstrings, the type stub, and, for `sessions`, the
wrapper and tests in openjd-sessions-for-python. Per-component scans miss this
kind of drift, so it gets its own criterion.

**Q9. Repository conventions.** Work MUST pass every check that CI runs on it.
The workflows under `.github/workflows/` are authoritative for the exact
commands, and the CI Pipeline table in `AGENTS.md` summarizes them:

- **Code Quality** (`code_quality.yml`) runs `hatch run lint` (which is
  `style`, that is `ruff check` and `black --check`, then `typing`, that is
  mypy), `hatch build`, and `hatch run test`, on Linux, macOS and Windows and
  Python 3.10 to 3.14.
- **Rust Quality** (`rust_quality.yml`) runs `cargo fmt --check`,
  `cargo build --all-targets`, `cargo clippy --all-targets -- -D warnings`,
  `cargo test` and `cargo test --doc` against `rust-bindings/` on the same
  three platforms, plus `cargo doc --no-deps` with `RUSTDOCFLAGS=-D warnings`,
  `cargo deny` (licenses, bans, sources, and advisories without
  dev-dependencies), and `scripts/check_third_party_licenses.sh`.

`test/openjd/test_copyright_header.py`, part of `hatch run test`, checks that
source files carry the copyright header described in `AGENTS.md`. Commits use
conventional-commit syntax, which python-semantic-release reads to choose the
next version (`AGENTS.md` "Commit Messages"). The committed root `Cargo.toml`
keeps its `[patch.crates-io]` block commented out, so CI and the published
wheel resolve the `openjd-*` crates from crates.io. Work that resolves a
report item MUST strike that item through in the same change, as described in
`AGENTS.md` "Report-driven development".

**Q10. Text describes the current code.** Specs, docstrings, doc comments, and
code comments, including those in tests, MUST describe the code as it is.
They MUST NOT narrate the change that produced it or the implementation it
replaced, with wording such as "before this change", "previously", "used
to", "no longer", "was changed to", "the old code", or "now X instead of Y".
That history belongs in the commit message and the PR description. In the
tree it means nothing to a reader who never saw the old code. Two kinds of
text remain allowed:

- A regression test MAY state, in the present tense, the failure it guards
  against.
- Rationale MAY explain why the code does not use an alternative design, as
  long as it is stated as a reason for the current code ("X is done this way
  because Y would ...") rather than as a history of it.

The listed words are signals to check, not banned words. "After the session
exits the environment, the variable is no longer set" describes what the code
does at run time, and is fine. So is a comparison with how the pure-Python
reference or the Rust crate behaves. A document whose stated purpose is a
plan or a record of how work was done, such as a quality report, is not a
description of the code and is outside Q10.

For example, a spec that says "(Previously `repr` of a `RangeExpr` showed the
Rust type's name.)" narrates history. As a statement of the current behavior
with its reason, it reads: "`repr` of a `RangeExpr` is `RangeExpr("1-3")`, the
name a caller imports, so that it can be pasted back into Python." In the same
way, a test comment "the pickle used to drop the profile" becomes "a pickle
round trip must keep the profile".

A sentence that says a state cannot occur, or that a check always or never
fires, MUST name the function, test, or measurement that makes it true, so
that a reader can check it against the code.

A Q10 finding is low severity, or medium when a reader could take the past
behavior it describes for the current behavior. A false sentence of the kind
just described is rated by §5 instead, because a reader acts on it.

**Q11. One home per rule.** A semantic rule (a spec constraint, a parse or
coercion rule, a field-path format, a classification, a policy constant)
SHOULD have a single implementation that every path routes through. In the
bindings that home is usually the Rust crate: a binding or wrapper that
re-implements a check the crate already makes is a parallel copy, and copies
drift. When two implementations are genuinely necessary, such as a check
the wrapper must make before it calls into the crate, the copies MUST
cross-reference each other at both sites and MUST be pinned by an
equivalence test that fails when either copy changes alone. A change that
fixes a rule MUST fix every copy of it in this repository and in the
openjd-sessions-for-python wrapper, or route the copies through one
implementation. A fix belongs where the code is on the target branch,
including code that a merged refactor has moved. The pure-Python reference and
the bindings are two
implementations by design (Q19); their agreement falls under Q7, not Q11.
Incidentally similar code that encodes no shared rule is not a Q11 finding.

**Q12. Sibling shapes of a type.** A rule about how a value of one type is
parsed, checked, coerced, typed, rendered, or path-mapped MUST also apply to
the type's sibling shapes, unless the specs say how a shape differs. For a
list, it applies to each element. Tests SHOULD cover each shape. The sibling
shapes are:

- template parameter types `T` and `LIST[T]`, plus `LIST[LIST[INT]]` for
  `INT`;
- expression types `T`, `list[T]`, `list[list[T]]`, the empty
  `list[nulltype]`, `T?`, a union that contains `T` or `list[T]`, and
  `unresolved[T]`, plus `range_expr` for `int`;
- both ends of each implicit coercion the value passes through (2026-02
  Expression Language §1.2.3), such as `path` and `string` or `int` and
  `float`, together with the list form of each coercion;
- each Python representation a caller can pass: `int` and `bool` (a `bool`
  is an `int` in Python), `float` and `decimal.Decimal`, `str` and
  `pathlib.Path`, `PurePosixPath` and `PureWindowsPath`, `list` and `tuple`,
  `dict` and other mappings; and each textual one: a YAML or JSON number and
  a numeric string (`5.0` and `"5.0"`), and a `FLOAT` whose original text is
  kept (`2.50`) as well as one that is computed and rendered again.

Tests SHOULD include these edge values:

| Type | Edge values |
|------|-------------|
| `FLOAT` | `2.50` (text kept), `-0.0`, `1e999`, `inf`, `nan`, and an integral `5.0` given where an `INT` is expected |
| `INT` | `-2**63`, `2**63 - 1`, `2**63`, `+5`, `1_000`, `٣` (U+0663), and `True` given where an `INT` is expected |
| `PATH` | relative, absolute, a URI (`s3://bucket/key`), a trailing separator, a Windows drive path, a UNC path |
| `STRING` | empty, surrounded by white space, non-ASCII, and a lone surrogate (`"\ud800"`), which a Python `str` can hold and a Rust `String` cannot |
| Any list | empty, one element, elements of mixed types |

**Q13. Every source of a value, at every stage.** A rule about a value MUST
hold wherever the value can come from:

- a literal, a format string embedded in a longer string, a whole-field
  `{{ ... }}` expression, a list element, and a fully static expression;
- a job template default, an environment template default, and a submitted
  value, given as text or as a native Python value through the binding;
- a template given as a string (`decode_job_template_str`) and as a dict
  (`decode_job_template`), and the same for environment templates;
- a step written with a SimpleAction such as `bash:`, as well as one written
  with a `<StepScript>` (`script:` with `actions`);
- every field the specification links to the rule, including rarely used
  ones such as `notifyPeriodInSeconds`, environment `onEnter` and `onExit`
  timeouts, and host requirement amounts;
- a value rebuilt from its serialized form, such as an unpickled object or a
  step read back with `deserialize_step`, which MUST apply the checks and
  caps of the constructor the decoder uses.

It MUST also hold at each stage that applies it: template decode,
`preprocess_job_parameters`, `create_job` and `create_environment`, and run
time in a `Session`, in both the reference and the bindings, and at each site
within a stage that evaluates the value, such as every place that evaluates
`let` bindings. Each stage reports a violation with a located message (Q3),
and SHOULD use the message and field path that the other stages use. An
earlier stage MUST NOT reject a template that every later stage accepts, with
one exception: a name that resolves nowhere MUST be reported at template
decode, even in a sub-expression that some runs skip. Whether a name exists
does not depend on any value, so every run that evaluates that
sub-expression fails.

**Q14. Resource limits.** Every value or collection whose size input can set
MUST have a named cap that the code checks before it builds the value, and a
test SHOULD exceed the cap. A cap on each item does not bound their sum or a
queue of them. The crate's caps (such as those in `CallerLimits`) bound what
the crate builds; a binding that builds its own copy of an input first, such
as a Rust value converted from a large or deeply nested Python object, needs
a cap on that conversion too. Where code charges a memory or operation
budget, every path between the charge and its release, early returns and
error paths included, MUST keep, release, or absorb the charge as its sibling
paths do. It MUST NOT turn a budget error into a different error or into
success. A cap on state kept per element (per Task, per Step, per item) MUST
charge each element its measured worst cost in bytes across every path the
state travels (each in-memory copy, pickled or serialized form and output),
not the unit a budget charges, and the change measures that cost before it
chooses the cap (`implement-change` step 7, "Per-element state and its cap").

**Q15. Failures stay visible.** Code MUST NOT discard a failure it cannot
handle, and MUST NOT report success for work that failed. Where code drops a
failure on purpose (`except ...: pass`, a broad `except Exception`, `.ok()`,
`let _ =`, `unwrap_or_default()`, or `|| true` and `2>/dev/null` in a
script), a comment SHOULD say why the failure cannot change the outcome. A
Rust `match` that classifies errors or decides whether to refuse input, such
as the mapping from a crate's error to a Python exception, SHOULD name each
variant of an enum the crate or this repository defines, so that a variant
added later is a compile error rather than a silent default. Python code that
branches on an `Enum` for the same purpose SHOULD end with
`typing.assert_never`, or raise, rather than fall through to a default. A panic on reachable input is a failure the
caller cannot handle (Q6).

**Q16. Names say what they mean.** A name MUST say what its item does or
holds, in the caller's terms, so that a call site reads correctly without the
reader opening the definition. This matters most for public items, and it
applies as well to private items called from other modules, to test names,
and to file and directory names.

- Prefer a longer, explicit name to a short, ambiguous one. A short name is
  best when it is also explicit, usually because its type or module already
  supplies the context.
- A function that converts or reads a value SHOULD name both what it takes
  and what it returns when its arguments do not.
- Use the domain's term rather than a generic one ("job parameter type", not
  "type"). Names MUST NOT rely on a vague modifier (`_as`, `_ex`, `2`), a bare
  preposition (`of_`), an abbreviation the reader would have to look up, or
  an issue number.
- A binding's public Python name matches the reference's name for the same
  thing (Q7). Its Rust identifier is `Py`-prefixed and registered under the
  public name (Q20).
- Siblings share one pattern, and renaming one renames the others.
- A test's name says what the test checks, and changes when that does.

**Q17. Every platform.** Behavior that differs by platform MUST be tested on
every platform that has it, and a test that runs on several platforms MUST
check the same behavior on each, whatever the host's defaults. CI runs the
Python suite on Linux, macOS, and Windows with Python 3.10 to 3.14, and the
Rust checks on the same three platforms, while a local run covers one host
and the Python versions installed on it. CI catches a platform difference
only where a test on that platform exercises it. Behavior differs by platform
when it depends on path formats and separators, line endings, file
permissions and ownership, processes and signals, or code under a platform
check (`sys.platform`, `os.name`, `platform.system()`, or a Rust `#[cfg(..)]`
such as the session user types in `rust-bindings/src/sessions/session_user.rs`).

- Logic that can run on any host MUST be tested in each form it handles, on
  every host: for a path it reads, both POSIX and Windows formats, using
  `PurePosixPath` and `PureWindowsPath` or an explicit path format rather
  than the host's `Path`; for text, both LF and CRLF line ends where it reads
  either.
- Platform-specific logic SHOULD keep only the operating system call behind
  its platform check, and put the decision it makes in a function that takes
  the system's data as input and is tested on every host.
- A test MUST NOT depend on the host in other ways. An expected message is
  built from the value the code reports, not from `str()` of a host `Path`,
  which gives `\` on Windows. A fixture read and matched on `"\n"` must not
  be checked out with CRLF line ends.
- A test that is skipped or weakened on one platform, such as with
  `pytest.mark.skipif(sys.platform == "win32", ...)`, MUST say why.

**Q18. The bindings follow the Rust crate.** The bindings SHOULD be a thin
shim over the crate they wrap. They MUST NOT silently introduce behavior that
contradicts the crate, because the Python contract is meant to be the same as
the Rust contract, and a divergence makes the bindings unreliable for users
porting between Python and Rust. Where the binding must differ (to match the
pure-Python reference, Q7, or for a Python idiom), the spec says so and why.
The PyO3 glue (type conversions, GIL release, exception mapping) SHOULD stay
idiomatic and minimal.

**Q19. `_v1` stands alone.** The Rust-backed surface MUST NOT depend on the
pure-Python reference in any way, because the reference will be removed once
`_v1` is adopted, and anything that delegates to it would break then.
`src/openjd/model/_v1/`, the openjd-sessions-for-python `_v1` wrapper,
`rust-bindings/src/`, and the tests in `test/openjd/model_v1/`,
`test/openjd/expr/` and openjd-sessions-for-python's `sessions_v1/` MUST NOT import from `openjd.model`
(the reference), `openjd.model.v0`, `openjd.model.v2023_09`, or the
reference's internal modules. Behavior the binding needs that exists only in
the reference is re-implemented on the Rust-backed types, never delegated or
re-exported. The `eval-bindings` skill's procedure step 8 gives the `grep`
commands that check this.

**Q20. PyO3 binding conventions.** Code in `rust-bindings/src/` MUST follow
these, because each is a recurring source of drift between the binding and
its crate:

- **Exception registration**: every `create_exception!` exception is
  registered with `register_renamed_exception` in `lib.rs`, so that its
  `__name__`, `__module__` and `__qualname__` are the public ones and the
  `Py`-prefixed identifier does not appear in tracebacks, pickles or tooling.
- **Type conversions**: `IntoPyObject` and `FromPyObject` preserve types
  faithfully: the `int` to `i64` or `u64` boundary, `float` NaN and infinity,
  `pathlib.Path` to `Path` or `PathBuf`, `bytes` and `str`, and ordered and
  unordered collections (Q12).
- **GIL handling**: a long-running Rust call (a session's subprocess wait, a
  large template parse) releases the GIL with `Python::detach`, PyO3's name
  in the version `rust-bindings/Cargo.toml` pins for what releases before
  0.26 call `allow_threads`.
- **Constructor signatures**: `#[pyo3(signature = ...)]`, `text_signature`
  and the spec agree on each `__init__`.
- **`Py<T>` lifetimes**: objects passed across the boundary are not
  reborrowed in ways that raise `BorrowMutError`.
- **ABI3**: `rust-bindings/Cargo.toml` declares `abi3-py310`; the code uses no
  Python C API beyond it.
- **Stub generation**: `src/openjd/_openjd_rs.pyi` matches the bindings
  (Q2).

## 3. Evidence

No claim is accepted on the strength of having been generated. Each kind of
claim needs a specific kind of evidence:

| Claim | Evidence |
|-------|----------|
| "the spec says X" | file and section, in `specs/` or `openjd-specifications` |
| "the code does Y" | `file:line` |
| "behavior is Z" | an executed command and its output |
| "this is a bug" | a test that fails on the code in question |
| "this is untested" | a mutation that survives the test suite, made in an isolated worktree (see §6 "Mutation testing") |
| "the binding and the reference diverge" | the same input run through `_v1` and the reference, with both outputs |
| "the binding and the Rust crate diverge" | the same input run through the binding and the crate (for example the openjd-rs `openjd` CLI at the pinned version), with both outputs |
| "another implementation behaves this way" (a released wheel, openjd-rs, CPython), in a finding or in text a change adds | the input run through that implementation, with its version and output |
| "this is dead code" | a demonstration that it is unreachable |
| "this is fixed" | the test that failed before the fix, now passing |
| "these two paths diverge" | the same input run through both paths, with both outputs |
| "this pair is pinned" | the equivalence test, by name |

The bug, untested, divergence, dead-code, fixed, and other-implementation
claims MUST be established by execution, not by reasoning.

## 4. Finding labels

Every finding carries exactly one label:

- **`CONFIRMED`** means the finding has the evidence §3 requires for its claim,
  and that evidence is attached (the repro and its real output).
- **`PLAUSIBLE`** means the finding is supported by reading but not yet by
  the required evidence. It MUST be presented as unverified.
- **`WITHDRAWN`** means verification refuted the finding. It is removed from
  the output and counted, along with the reason.

Only `CONFIRMED` findings are stated as fact.

## 5. Severity

Every finding carries one severity. Severity describes the finding's
consequence, not the effort needed to fix it.

| Severity | Meaning | Examples |
|----------|---------|----------|
| **high** | Wrong behavior, or a statement people will act on that is false. | Incorrect results, a `PanicException` on reachable input, conformance violations, security issues, a `_v1` import of the reference (Q19), a spec or stub that contradicts the bindings, a spec that contradicts the code in an area other work relies on |
| **medium** | Correct today, but quality has degraded in a way that will cause defects or cost later. | Specified behavior with no test that would catch its breakage, platform-specific behavior with no test on its platform (Q17), misleading or unlocated error messages, inconsistent or ambiguous public naming (Q16), undocumented divergences from the reference or the crate, an exception registered under its `Py`-prefixed name, a rule implemented twice without the cross-references and equivalence pin Q11 requires, avoidable super-linear algorithms on realistic inputs, missing docstrings |
| **low** | Polish. | Wording, internal naming, test organization, minor duplication that encodes no rule, idiomatic rewrites with no behavioral effect |

A report's prioritized recommendations MAY reorder findings by value or
dependency, but MUST NOT change their severity.

## 6. Independent verification

Findings MUST be verified in a pass separate from the one that generated them.
The verifier MUST NOT be given the generator's reasoning, only the claims.

### Verifier capability

Several kinds of claim in §3 can only be established by execution, so a
verifier that cannot execute cannot do its job. It may still read code, but a
read-only verdict is not a verification. Every verifier MUST be able to write
scratch files, build the extension, run tests, and read their output. It
SHOULD use that ability freely: exploratory probe tests are the normal way to
check a claim, not a last resort.

Before doing anything else, each verifier runs a capability probe in the tree
it will test:

1. Build the extension from that tree into its hatch environment:
   `hatch run python scripts/maturin_build.py develop --manifest-path rust-bindings/Cargo.toml`,
   and confirm that it exits 0. Hatch keeps one environment per project
   directory, so a separate worktree gets its own environment and its own
   build.
2. Write a scratch test at `test/openjd/<component>/audit_probe_<id>.py`.
   `<component>` is `expr`, `model_v0`, `model_v1` or `sessions`, the one
   under review, or `expr` when none is involved, and `<id>` is unique to
   this verifier. The test imports one public item of the component and
   asserts on the result.
3. Run `hatch run test-subset test/openjd/<component>/audit_probe_<id>.py`,
   and confirm that the output reports the test as run and passed
   (`1 passed`).
4. Delete the file, and confirm that `git status --short` matches the state
   before step 2.
5. When the change touches `rust-bindings/`, `Cargo.toml` or `Cargo.lock`,
   also run `cargo test --manifest-path rust-bindings/Cargo.toml --doc` and
   confirm that it exits 0. PyO3's build uses the Python interpreter that
   `PYO3_PYTHON` names, or else one it finds (an active virtual environment's,
   or the first `python3` on `PATH`), which must be 3.10 or later, and a test
   binary loads that interpreter's shared library.
   Where the host's own `python3` is older, set `PYO3_PYTHON` to the hatch
   environment's interpreter (`hatch run python -c "import sys; print(sys.executable)"`)
   and add its library directory
   (`python -c "import sysconfig; print(sysconfig.get_config_var('LIBDIR'))"`)
   to `LD_LIBRARY_PATH`.

If any step fails because of the environment rather than a mistake in the
probe, the verifier MUST stop and return the verdict **`ENVIRONMENT FAILURE`**
instead of findings. Environment causes include a missing `hatch`, `cargo` or
`rustc`, a missing Python version, no write access to the tree, a tool
allowlist that denies writing files or running `hatch` or `cargo`, and
dependency downloads that are blocked. The verdict MUST name the step that
failed, the command, its output, and what needs to change in the environment.
The verifier MUST NOT fall back to a read-only review.

Scratch files from the probe and from later exploratory probes are named
`audit_probe_*`. They live under `test/openjd/` or outside the repository
(such as a temp directory), and are removed before the verifier returns.
Report findings by quoting a probe's source and output, not by leaving the
file behind. When a differential probe finds a confirmed high, the
implementer commits it as a standing test from that quoted source
(`implement-change` step 7), and later verifiers run that test rather than
write the comparison again. A verifier that adds cases to it does so in an
`audit_probe_*` copy, and quotes the added cases in its finding.

### Verifier rules

1. When several verifiers run, they MUST get disjoint slices and different
   angles, chosen from: spec fidelity (Q1, Q2, Q8, Q10, Q16), implementation
   correctness (Q3, Q5, Q6, Q11, Q12, Q13, Q14, Q15, Q20), test adequacy by
   mutation (Q4, Q17), and parity with the references (Q7, Q18, Q19).
2. Each verifier MUST be told that it is one of several and will not see the
   others' results, so that it checks rather than defers.
3. Each finding comes back labelled as in §4.
4. A finding that would change a maintainer's decision MUST be settled by
   execution, not by another round of review.

### Mutation testing

A mutation check needs a tree that holds exactly the code under review. The
shared working tree is not one: it may hold uncommitted work, such as a report
being written or failing tests written earlier in the run, and other verifiers
may be writing probes in it. So mutation checks never touch the shared
working tree:

- Do all mutation work in a dedicated worktree of the commit under review,
  next to the repository rather than inside it, for example
  `git worktree add --detach ../mutants-<id> HEAD`, where `<id>` is unique to
  the verifier. Each worktree has its own `target/` directory for the
  extension's Rust build and its own hatch environment, so mutation
  verifiers MAY run in parallel with each other and with other angles, if
  the machine has the disk and CPU. Build the extension in the worktree
  before the first mutation (capability probe step 1). When a check compares
  builds of two commits, confirm that the installed extensions differ (for
  example by the file's hash under the environment's `site-packages`) before
  comparing their output. A worktree adds no commits or branches, so it does
  not count as touching git history. Remove it with
  `git worktree remove --force <path>` before returning.
- The bindings crate has no Rust unit tests (`git grep -n '#\[test\]' rust-bindings`
  finds none): the Python suite is what tests it, so a Rust mutation tool
  such as cargo-mutants, which runs `cargo test`, has nothing that can catch
  its mutants. Rust mutations are therefore made by hand. For Python code,
  when a mutation tool such as mutmut is installed, run it first on the
  Python files of the diff, in the worktree with its own output directory,
  and report the tool, its version and its command; then make by hand only
  the mutations it does not generate. With no tool, make them all by hand. A
  `MISSED` mutation is the evidence for "this is untested".
- The mutations a diff needs are the ones a mutation tool would generate for
  it, plus the ones such tools leave to hand mutation. For each function the
  diff adds or changes, replace its body with a default result (`return None`
  or an empty value of the return type in Python; `Default::default()`,
  `Ok(Default::default())` or an empty value in Rust). At each site in the
  diff's hunks, swap each comparison, arithmetic and boolean operator; delete
  each `not`, `!` and unary minus; delete each `elif` or `else` branch,
  `match` arm, `except` clause, and dict or struct-literal entry; force each
  condition and match guard to true and to false; change each string literal
  and constant a test should pin, such as an error message or a limit; and
  delete each statement whose effect a test should pin, such as a call that
  registers, records, releases or raises.
- Make each mutation in the worktree, one at a time. After a mutation of
  Rust code, rebuild the extension in the worktree
  (`hatch run python scripts/maturin_build.py develop --manifest-path rust-bindings/Cargo.toml`);
  a mutation that no longer builds is unviable. Run the relevant tests
  (`hatch run test-subset <test files>`), and record the outcome: caught (a
  test fails), `MISSED` (every test passes), or unviable. Undo each mutation
  before the next, either with `git -C <worktree> checkout -- <path>` or by
  reverting the edit and confirming with
  `git show HEAD:<path> | diff --strip-trailing-cr - <worktree>/<path>`, and
  rebuild after undoing a Rust mutation. The worktree holds only committed
  content, so both undos are correct there. To check an error-message
  assertion, for example, change the message text and confirm that a test
  fails. Quote each mutation's diff and the test output as evidence.
- A mutation's name is its file and its mutation text (the line before and
  after), not its line number, which a fix can move. Each verifier reports
  every mutation's name, the test command, and its outcome, and lists every
  `MISSED` one, so that a later round can cite and rerun them.
- Each round mutates one diff:
  1. The implementer's pass before the implement commit (`implement-change`
     step 4) uses the whole change's diff.
  2. The first audit round uses the diff since the implementer's pass, from
     the commit the pass names to the head. It first reruns by name the
     pass's `MISSED` mutations and those the pass left untested (below),
     which checks the tests added for them. When the implement commit adds
     only new tests to what the pass mutated, the diff is empty, and the
     reruns are the whole check.
  3. From the second round on, the verifier uses the diff from the commit
     the previous round audited (`<audited>`) to the head.
  4. Round 1 of a rebase audit (below) uses the conflict-resolution diff.

  In items 2 and 3, the diff from `<audited>` to the head is the round's fix
  diff, and the earlier diff is the whole change up to `<audited>`, from
  `git merge-base <audited> <target>`, where `<target>` is the PR's target
  branch. For code the fix diff does not touch, the earlier outcomes (the
  implementer's pass and every earlier round's) carry forward: cite the
  round they come from and quote each `MISSED` mutation.
- The first round mutates the whole change's diff, as the implementer's pass
  does, when no implementer's pass covers the change (`implement-change`
  step 4 did not make one), and in round 1 of a restarted loop
  (`implement-change` step 7), whose auditors do not get earlier mutation
  results.
- A round that uses a fix diff mutates the whole change's diff instead when
  any of these holds:
  - In the first round, the implement commit changes more than new tests
    since the implementer's pass: the pass's diff differs, in code other than
    added tests, from `git diff <base> <implement commit>`, where `<base>` is
    `git merge-base <implement commit> <target>`. The implement commit's body
    says whether they differ (`implement-change` step 4), and the verifier
    checks it.
  - Target commits entered the branch after `<audited>`, by a merge or a
    rebase: `git merge-base HEAD <target>` differs from
    `git merge-base <audited> <target>`.
  - The fix diff changes test code other than by adding new tests: it deletes
    or weakens an existing test, or edits a test helper, a fixture, a
    `conftest.py` or shared test data. The tests that catch the earlier
    diff's mutations are often ones the earlier diff did not touch.
  - The fix diff edits a function outside the earlier diff's hunks that the
    earlier diff's code calls: `git grep -w <name>` in the files the earlier
    diff touched finds it, ignoring its own definition. A fix to a function
    inside the earlier hunks does not require it, and its callers' outcomes
    carry forward as they are.

  From the second round on, the whole-change rerun keeps the round's time
  budget (below). In the first round it is not time-boxed.
- An earlier `MISSED` mutation stays missed until a run shows it caught, so
  each round reruns by name the ones its fix claims to cover. When several
  places have the same mutation text, the rerun makes the mutation at each of
  them, and the earlier miss is settled only if every one is caught or
  unviable. A fix diff that only adds tests selects no new mutations, so the
  reruns are then the whole check. An earlier `MISSED` mutation whose rerun
  did not finish is still `MISSED`: report it as a miss whose fix is not
  verified.
- A round that stops early keeps the outcomes of the mutations it finished,
  and those outcomes are evidence like any other. The mutations it did not
  make or did not finish are untested. An untested mutation is neither
  caught nor `MISSED`. When a stopped round was a whole-change rerun that a
  condition above required, the earlier outcomes do not stand in for its
  untested mutations.
- A rebase audit audits only the move of an audited branch onto a newer base
  (a rebase or merge onto its target, or a rebase onto the branch below it in
  a stack), with its conflict resolutions and any reconciliation commits,
  which are commits added to make the change build or pass on the new base.
  `<previous head>` is the head before the move, `<new base>` the commit it
  now sits on, and `<old base>` the commit the previous head sat on: for a
  move onto the target, `git merge-base <previous head> <new base>`; in a
  stack, the previous head of the branch below. The conflict-resolution diff
  runs from
  `git merge-tree --write-tree --merge-base <old base> <new base> <previous head>`
  to the head, so it holds each resolution and reconciliation commit and
  nothing the merge produced by itself. Round 1 does not mutate the whole
  change or whole conflicted files, and the whole-change conditions above do
  not apply to it: the previous head's outcomes carry forward, on the
  assumption that the new base did not delete or weaken the tests that caught
  them. When it did, restoring the test is a reconciliation commit. Compare
  the round's `MISSED` mutations with those still `MISSED` when the previous
  head's loop ended, by name: one missed there too carries forward, and one
  that was not is new evidence. Its stress probes cover the input boundaries
  the diff touches. Later rounds follow the second-round rules.
- Time budgets. The implementer's pass is not time-boxed, and neither is a
  first round that mutates the whole change's diff, for any of the reasons
  above. In a first round that uses the diff since the implementer's pass,
  each auditor's mutation checks get 30 minutes, and in round 1 of a rebase
  audit they get 20; in both, the stress probes fall outside them. From the
  second round on, each auditor's mutation and stress checks together get 30
  minutes of wall-clock time: its mutations, their rebuilds and test runs,
  and its probes that generate many inputs or large ones. Parallel auditors
  in one round still take about 30 minutes. The first round probes every
  input boundary the scope statement names (`implement-change` step 1); a
  later round probes the boundaries its diff touches and the findings its
  fix claims to fix, or every boundary when it mutates the whole change's
  diff.
- A budgeted round spends its time in this order, and stops when the time
  runs out:
  1. reruns by name of the earlier `MISSED` mutations the fix claims to cover
     (in the first round, every `MISSED` mutation of the implementer's pass)
     and of the mutations an earlier round left untested;
  2. the mutations the round's diff needs, leaving about 10 minutes for
     step 3;
  3. the stress probes an earlier round left undone, then this round's
     stress probes. In a first round and in round 1 of a rebase audit, the
     stress probes fall outside the budget: they run after it, however long
     the mutation checks took.

  A stopped round is a partial result. It is not discarded or rerun with a
  longer limit. The round's untested items are the mutations and stress
  probes not made or not run. The next round starts with them; if none
  follows, the final report and the PR description list them.
- Never use `git clean`, `git stash`, or `git checkout -- <path>` in the
  shared working tree. Uncommitted deliverables (a report being written, probe
  tests, an uncommitted change) live there, and these commands remove them.
