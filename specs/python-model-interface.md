# Python Model Interface (`openjd.model`)

Rust-backed implementation of the Open Job Description model library.
Handles template parsing, validation, job creation, and task iteration.
No Pydantic dependency.

## Architecture

The `openjd.model._v1` namespace mirrors the underlying
[`openjd-model`][openjd-model] Rust crate's two-layer architecture:

1. **Revision-neutral types** — there is exactly one `JobTemplate`
   pyclass (under `openjd.model._v1.template.JobTemplate`), one
   `EnvironmentTemplate`, one `Action`, one `StepTemplate`, and so
   on. The set of pyclasses does **not** vary by specification
   revision.
2. **Revision-specific validation** — the
   `specificationVersion` field of the decoded template is read at
   parse time and used to dispatch the correct revision's
   validation pass on the parsed structure. The validation pass
   enforces revision-specific constraints (allowed extensions,
   field shapes, value bounds, etc.) but the resulting Python
   objects are the same revision-neutral types regardless of
   revision.

This is a deliberate divergence from the v0 (`openjd.model`)
architecture, which used Pydantic's discriminated-union machinery
to produce per-revision class hierarchies (e.g.
`v2023_09.JobTemplate`, with siblings under
`OpenJDModel_v2023_09`). v0 has ~85 per-revision classes under
`openjd.model.v2023_09`; the v1 surface has none. This is **not**
a regression — it is the v1 architecture by design:

* The Rust crate has no per-revision types either. The revision
  version is just a string field on the parsed template; the
  parsed type is identical regardless of revision.
* Future spec revisions that don't change the Python-level shape
  of decoded objects need *no* new pyclass at all — only a new
  validation arm in
  [`openjd_model::template::validation::validate_job_template`][validate].
* Future revisions that *do* change shape will be addressed when
  they ship; the most likely choice is to extend the existing
  pyclass surface with optional new fields rather than introduce
  parallel revision-typed classes.

If a v0 caller writes `isinstance(t, v2023_09.JobTemplate)`, the
v1 equivalent is `isinstance(t, template.JobTemplate)`. To
discriminate by revision, read
`t.specification_version` (returns a `TemplateSpecificationVersion`
enum value).

[openjd-model]: https://github.com/OpenJobDescription/openjd-rs/tree/main/crates/openjd-model
[validate]: https://github.com/OpenJobDescription/openjd-rs/blob/main/crates/openjd-model/src/template/validation/mod.rs

## Module Layout

The `openjd.model._v1` package is split into four submodules that
mirror the underlying Rust crate's organization. The top-level
`openjd.model._v1` re-exports the *entry points* (decode/create
functions, the `SpecificationRevision` and
`TemplateSpecificationVersion` enums, and the cross-cutting types
`ModelProfile`, `CallerLimits`, `DocumentType`), and the two types the
attached-Environment-Template functions take and return,
`AttachedEnvironmentTemplate` (also in `.template`) and
`SubmissionWarning` (also in `.job`), as openjd-model exports them at its
crate root next to those functions. It **does not** re-export the other
structural pyclasses — those live in their respective submodules.
Examples in this spec import each symbol from its canonical location.

| Submodule | Contents |
|---|---|
| `openjd.model._v1` (top level) | Entry-point functions (`decode_job_template`, `decode_job_template_str`, `decode_environment_template`, `decode_environment_template_str`, `create_job`, `preprocess_job_parameters`, `merge_job_parameter_definitions`, `evaluate_let_bindings`, and for ENV_PARAMS `check_environment_templates` and `known_environment_statuses`), `AttachedEnvironmentTemplate` (also in `.template`) and `SubmissionWarning` (also in `.job`), the `CallerLimits` and `ModelProfile` cross-cutting types, `DocumentType` (also in `.types`), the Rust pyclass enums `SpecificationRevision` and `TemplateSpecificationVersion` (re-exported from `openjd._openjd_rs`; behave like `str`-Enums with lowercase variant names — see their dedicated sections below), and the capability-validation helpers (`validate_amount_capability_name`, `validate_attribute_capability_name`, `standard_amount_capability_names`, `standard_attribute_capability_names`, `standard_attribute_capabilities`). **Explicitly NOT exposed at v1**: the v0 names `ParameterValue`, `ParameterValueType`, `ValueReferenceConstants`, `CancelationMethodTerminate`, `CancelationMethodNotifyThenTerminate`, `CompatibilityError`, `CommandString`, `ArgString`, `EmbeddedFileText`, `EmbeddedFiles`, `StepDependencyGraphNode`, `StepDependencyGraphStepToStepEdge`, `FormatStringError`, `RevisionExtensions`, and the legacy `openjd.expr` re-exports (`SymbolTable`, `FormatString`, `RangeExpr`, `ExpressionError`). Use the canonical locations: `openjd.model._v1.types` (parameter types/values, `JobParameterValue`/`TaskParameterValue`, `JobParameterType`/`TaskParameterType`); `openjd.model._v1.template` / `openjd.model._v1.job` (structural pyclasses, `EmbeddedFile`, `StepDependencyEdge`); `openjd.model._v1.errors` (`DecodeValidationError`, `ModelValidationError`, `UnsupportedSchema`); and `openjd.expr` (expression-layer types). For revision/extensions information, use `ModelProfile.from_strings(revision, extensions)` directly — `RevisionExtensions` was a v0 wrapper that no longer has a v1 counterpart. The `openjd.model._v1.v2023_09` submodule is also gone — it was a v0-shaped per-revision compat shim with no Rust-API counterpart; structural pyclasses live in their canonical submodules (`_v1.template`, `_v1.job`, `_v1.types`, `_v1.errors`) and revision is a property of types, not a namespace. |
| `openjd.model._v1.template` | Template-time pyclasses returned by `decode_*_template`: `JobTemplate`, `EnvironmentTemplate`, `StepTemplate`, `Action`, `EmbeddedFile`, the 12 typed job-parameter-definition variants (`JobStringParameterDefinition`, `JobIntParameterDefinition`, `JobFloatParameterDefinition`, `JobPathParameterDefinition`, `JobBoolParameterDefinition`, `JobRangeExprParameterDefinition`, `JobListStringParameterDefinition`, `JobListPathParameterDefinition`, `JobListIntParameterDefinition`, `JobListFloatParameterDefinition`, `JobListBoolParameterDefinition`, `JobListListIntParameterDefinition`), the typed task-parameter-definition variants, the `*UserInterface` pyclasses, and the ENV_PARAMS template-time types (`AttachedEnvironmentTemplate`, `EnvironmentActivation`, `EnvironmentParameterDefinition`, `ExprField`). |
| `openjd.model._v1.job` | Job-time pyclasses returned by `create_job`: `Job`, `Step`, `StepScript`, `StepActions`, `Action`, `Environment`, `StepParameterSpace`, `StepParameterSpaceIterator`, `StepDependencyGraph`, the typed task-parameter pyclasses, the job-time `EmbeddedFile`, and the ENV_PARAMS job-time types (`Document`, `EnvironmentRef`, `EnvironmentParameterValues`, `StepEnvironmentStatuses`, `StepEnvironmentStatus`, `EnvironmentStatus`, `EnvironmentScope`, `SupersedingEnvironment`, `OptionalEntryNotFound`, `DiscardedHostRequirement`, `HostRequirementKind`, `SubmissionWarning`) and `is_environment_parameter_symbol`. |
| `openjd.model._v1.types` | Cross-cutting types: `JobParameterType`, `JobParameterValue`, `TaskParameterType`, `TaskParameterValue`, `DocumentType`, `ModelProfile`, `ModelExtension`, `SpecificationRevision`, `TemplateSpecificationVersion`, `CallerLimits`, `ValidationContext`. |
| `openjd.model._v1.errors` | Exception classes raised by decode/create paths: `DecodeValidationError`, `ModelValidationError`, `UnsupportedSchema`. |

## Functions

### Decode

> **Implementation note — Python-dict input.** The four
> `decode_*_template{,_str}` functions all share a Python→Rust
> conversion shim. The dict-shaped variants (`decode_job_template`
> / `decode_environment_template`) convert the Python dict to
> `serde_json::Value` via `json.dumps` + `serde_json::from_str`
> before handing off to the upstream Rust validator. This detour
> looks wasteful but the alternatives are not actually faster:
> a `pythonize::depythonize` prototype (against `pyo3 = 0.28`)
> regressed end-to-end decode time by 12% on small templates and
> 5% on medium templates (20 steps × 20 parameter definitions),
> because CPython's C-level `json.dumps` plus
> `serde_json::from_str` together are faster than `pythonize`'s
> PyO3-driven recursive walk. The conversion step is also only
> ~0.6% of end-to-end cost — template validation in
> [`openjd_model::decode_*_template`][openjd-model] dominates —
> so even a notionally faster shim wouldn't be visible to
> callers. As a side effect, both paths reject non-JSON-
> serialisable values (`Decimal`, `Path`, custom objects) with
> the same `unsupported type` error: `pythonize` would not
> have changed that.
>
> If decode performance ever matters for a workload, the
> productive optimisation lives in the upstream Rust validator,
> not in the conversion shim.

#### `decode_job_template`

Decode and validate a job template from a Python dict. Mirrors the
Rust `openjd_model::decode_job_template` signature: takes a list of
extension *strings* as the caller's allowlist, plus optional
`CallerLimits`.

```python
from openjd.model._v1 import decode_job_template

template = decode_job_template(
    template={
        "specificationVersion": "jobtemplate-2023-09",
        "name": "MyRenderJob",
        "extensions": ["EXPR"],
        "parameterDefinitions": [
            {"name": "Frames", "type": "STRING", "default": "1-10"},
        ],
        "steps": [{
            "name": "Render",
            "parameterSpace": {
                "taskParameterDefinitions": [
                    {"name": "Frame", "type": "INT", "range": "{{Param.Frames}}"}
                ]
            },
            "script": {
                "actions": {
                    "onRun": {
                        "command": "render",
                        "args": ["--frame", "{{Task.Param.Frame}}"]
                    }
                }
            }
        }],
    },
    supported_extensions=["EXPR"],
)
template.name        # "MyRenderJob"
template.profile     # ModelProfile from the *template's* declared extensions:
                     # ModelProfile(revision=V2023_09, extensions=[EXPR])
```

Argument semantics (matching the Rust API):

* `supported_extensions` — the caller's *allowlist*. The template's
  `extensions:` field is validated against this list; any name in the
  template that is not both a recognized `ModelExtension` AND in this
  list is rejected with `Unsupported extension names: ...`. Pass
  `None` (the default) for an empty allowlist.
* `caller_limits` — optional `CallerLimits` to tighten spec-defined
  limits (max steps, max envs, max task count, max template size, …),
  to cap resolved argument and embedded-file-data lengths, and to
  lower the per-expression evaluation budgets.

The `ModelProfile` type is used as an *output* of decoding (via
`JobTemplate.profile`) and as an *input* to other functions
(`create_job(validation_context=...)`, `ModelProfile.to_expr_profile(host)`).
It is not an input to `decode_*_template` itself — that function takes
a flat list of strings, mirroring the Rust crate.

Only a string is accepted in a format-string field. A number or boolean
raises `DecodeValidationError` (openjd-model 0.17.0, openjd-rs#633):
``'jobtemplate-2023-09' failed checks: steps[0] -> script -> actions -> onRun -> args[0]: invalid type: integer `5`, expected a string``.
v0 raises `String required`.
Before, v1 converted the value to text. A number in an amount or
attribute `name` or an attribute value was a `ModelValidationError`
before and is a `DecodeValidationError` now. `timeout`,
`notifyPeriodInSeconds` and amount `min`/`max` still accept numbers.

Without EXPR, every format-string interpolation must be a bare dotted
name, in every field (openjd-model 0.17.0, openjd-rs#633). Anything else,
a parenthesized name included, raises `ModelValidationError` at the
field with `complex expressions require the EXPR extension.`, and a
range written as one expression raises `A range expression (format string)
requires the EXPR extension.` Before, only `variables`, `command`,
`args` and environment `data` were checked. v0 refuses the same
templates with a parse error, except that when the caller's
`supported_extensions` lists EXPR but the template does not, v0 accepts
the constants `{{ True }}`, `{{ False }}` and `{{ None }}`, and v1 refuses
them.

An action `command` has no length limit of its own since openjd-model
0.17.0 (openjd-rs#561), as in v0. Before, a command over 1024 characters
was refused. `CallerLimits(max_resolved_arg_len=...)` still bounds it.

These `openjd.expr` changes also affect decoding, in v0 and v1 alike. A
literal path in a host-scope field such as `args` is left
unresolved (openjd-expr 0.18.0, openjd-rs#611), so
`{{ int(path('C:\\a\\5').name) }}` decodes there. A TEMPLATE-scope field
(job `name`, a `timeout`, a range element, a step `let`) is checked
without a host context, so `{{ int(path('a/b').name) }}` there still
fails to decode with `Cannot convert 'b' to int`. That includes an expression
that reads a step `let` name: v0 checks it with the name as a value of type
`any`, so `{{ int(path('a/b').name) + n }}` in a `timeout` fails to decode in
both. A host-context function
such as `apply_path_mapping` in a TEMPLATE-scope field or step `let` fails
to decode in both. v0 finds the call by name, so it also refuses one in a
branch that a literal condition rules out, which v1 decodes. A subscript is checked
against its receiver's type (openjd-expr 0.18.1, openjd-rs#626):
`Param.P[0]` on a PATH parameter fails with `Cannot subscript type path`,
and on INT, FLOAT and BOOL the message is `Cannot subscript type int`
(`float`, `bool`). `round(x, n)` with `n <= 0` returns an int and rounds
the exact value (openjd-expr 0.17.0, openjd-rs#567), so a name
`J{{ round(2.5, 0) }}` gives `J2`, where it gave `J2.0`.

#### `decode_job_template_str`

Decode directly from a YAML or JSON string — no intermediate dict.
Convenience wrapper around the dict-shaped entry point above.

```python
from openjd.model._v1 import decode_job_template_str, DocumentType

yaml_str = """
specificationVersion: jobtemplate-2023-09
name: SimpleJob
steps:
  - name: Step1
    script:
      actions:
        onRun:
          command: echo
          args: ["hello"]
"""
template = decode_job_template_str(yaml_str, DocumentType.YAML)
```

The ``format`` argument defaults to ``DocumentType.YAML``, which is
also a superset of JSON, so most callers can omit it. Pass
``DocumentType.JSON`` to force strict JSON parsing — useful when
the source is known to be JSON and the caller wants JSON-only
diagnostics on parse failures.

``decode_job_template_str`` accepts the same ``supported_extensions``
and ``caller_limits`` kwargs as :func:`decode_job_template`.

The YAML is read with the YAML 1.2 Core schema, where v0 reads YAML 1.1.
So `1e3`, `0o17` and `1_000` are numbers and refused in a format-string
field (openjd-model 0.17.0, openjd-rs#633), where v0 reads `1e3` and
`0o17` as strings. In the other direction, `yes`, `no`, `on`, `off`,
`.inf`, timestamps and base-60 integers such as `1:30` are strings here
and `String required` in v0.

#### `decode_environment_template`

Decode and validate an environment template from a Python dict.

```python
from openjd.model._v1 import decode_environment_template

env_template = decode_environment_template(template={
    "specificationVersion": "environment-2023-09",
    "environment": {
        "name": "PythonVenv",
        "script": {
            "actions": {
                "onEnter": {"command": "python", "args": ["-m", "venv", ".venv"]},
                "onExit": {"command": "rm", "args": ["-rf", ".venv"]},
            }
        }
    }
})
```

``decode_environment_template`` accepts ``supported_extensions`` and
``caller_limits`` with the same semantics as
:func:`decode_job_template`. The document-shape caps that only a job
template has (step and task counts) do not apply here; the
resolved-value caps and evaluation budgets do.

#### `decode_environment_template_str`

Decode an environment template directly from a YAML or JSON string.

```python
from openjd.model._v1 import decode_environment_template_str, DocumentType

yaml_str = """
specificationVersion: environment-2023-09
environment:
  name: PythonVenv
  script:
    actions:
      onEnter: {command: python, args: ["-m", "venv", ".venv"]}
      onExit:  {command: rm, args: ["-rf", ".venv"]}
"""
env_template = decode_environment_template_str(yaml_str)
```

Same defaults as :func:`decode_job_template_str`: ``format``
defaults to ``DocumentType.YAML``. Accepts ``supported_extensions``
and ``caller_limits`` on the same terms as
:func:`decode_environment_template`.

### Job Creation

#### `create_job`

Create a fully resolved job from a template and parameter values.

```python
from openjd.model._v1 import decode_job_template, create_job

template = decode_job_template(template={
    "specificationVersion": "jobtemplate-2023-09",
    "name": "{{Param.JobName}}",
    "parameterDefinitions": [
        {"name": "JobName", "type": "STRING"},
    ],
    "steps": [{
        "name": "Render",
        "script": {"actions": {"onRun": {"command": "render"}}}
    }]
})

job = create_job(
    job_template=template,
    job_parameter_values={"JobName": {"type": "STRING", "value": "MyJob"}},
)
job.name                          # "MyJob"
job.steps[0].name                 # "Render"
str(job.steps[0].script.actions.onRun.command)  # "render"
```

`environment_templates` are the Environment Templates the scheduler attaches
to the submission, in the order its Sessions enter them, before the Job
Template's `jobEnvironments` (Template Schemas §3.2.1). The argument takes the same
items in `create_job`, `preprocess_job_parameters`,
`merge_job_parameter_definitions`, `check_environment_templates` and
`known_environment_statuses` (openjd-model 0.19.0, openjd-rs#680): an
`EnvironmentTemplate`, or an `AttachedEnvironmentTemplate` (in
`openjd.model._v1.template`, mirroring openjd-model's
`AttachedEnvironmentTemplate`). A bare `EnvironmentTemplate` is attached
without a label, as openjd-model's `From<&EnvironmentTemplate>` does.

```python
from openjd.model._v1.template import AttachedEnvironmentTemplate

attached = AttachedEnvironmentTemplate(template=conda, label="conda.yaml")  # label optional
attached.template                       # EnvironmentTemplate
attached.label                          # Optional[str]
AttachedEnvironmentTemplate.MAX_LABEL_LEN        # 1024
AttachedEnvironmentTemplate.is_valid_label(s)    # bool
```

An `AttachedEnvironmentTemplate` compares by identity, as `EnvironmentTemplate`
does, and does not pickle.

A `label`, typically the file the template was read from, names the
document in messages and in `Document`, in place of
`EnvironmentTemplate[i]`, so an error path reads
`conda.yaml -> environment -> ...`. `is_valid_label` checks every label rule
except the two that compare it with the other attachments. A label that cannot name its document
unambiguously (empty, over 1024 bytes, not printable, `JobTemplate`, another
attachment's label or positional name, and the other rules of
openjd-model's `AttachedEnvironmentTemplate`) raises `DecodeValidationError`
before any other check: `The label of attached Environment Template 0 is
'JobTemplate', the name of the Job Template in error paths.` Any other item
raises `TypeError`: `each environment_templates item must be an
EnvironmentTemplate or an AttachedEnvironmentTemplate, got str`, which names
the item's type by its `__qualname__` (an error the caller's metaclass raises
when that is read propagates instead).

`create_job` attaches them (openjd-model 0.19.0, openjd-rs#680): the Job's
`job_environments` start with the attached Environments, and
`job_environment_documents` names each entry's document. With `ENV_PARAMS`,
job creation decides each Step's Environments and computes the values it
enters them with (see "ENV_PARAMS at job creation" below). An error in an
attached document is a `ModelValidationError` for `Submission`, with paths
starting with the document's name. v0's `create_job` reads the
Environment Templates only for their Job Parameter definitions, and has no
labels.

#### `preprocess_job_parameters`

Validate and coerce job parameter values. Accepts `str` or `pathlib.Path`
for directory arguments.

PATH and `LIST[PATH]` follow Template Schemas §2.2 and §2.12, element-wise for
lists: a default must be relative and stay inside `job_template_dir`, and is
joined to it. `allow_job_template_dir_walk_up=True` lifts both conditions: an
absolute default is returned as written, and a relative one may escape
`job_template_dir` with `..`. A relative submitted
value is joined to `current_working_dir`. Joined values are lexically
normalized; an absolute submitted value is returned as written. A default's
constraints are checked against the joined value. URI values are refused. Violations raise `DecodeValidationError` (openjd-rs#421).
A `..` that a relative working directory cannot cancel is kept, so
`rel/dir` and `../../../x` give `../x` (openjd-model 0.17.0,
openjd-rs#633). Before, it was dropped. v0 does not normalize.

STRING and PATH `minLength`/`maxLength` count characters (Unicode scalar
values), not bytes, as v0 does (openjd-model 0.17.0, openjd-rs#615).
`-9223372036854775808` is a valid integer in a RANGE_EXPR value or
default, in an INT task parameter range and in a `range_expr()` argument
(openjd-model 0.17.0, openjd-rs#633), as in v0.

The order of the returned `dict` is unspecified: openjd-model returns a
hash map, and the binding keeps its order. v0 returns the merge order.
`create_job` lists `Job.parameters` in a fixed order (see `Job`).

A FLOAT given as a number, as a default, a `LIST[FLOAT]` item or a
value, is written the way Python's `repr(float)` writes it, with zero
always `0.0`: `default: 2` gives `"2.0"`, `1e20` gives `"1e+20"`, and
the tie 1000000000000000.25 gives `"1000000000000000.2"`. A FLOAT given
as a string keeps its spelling (Template Schemas §7.5), and a
`LIST[FLOAT]` value given as JSON text reads each number as the nearest
double. Before openjd-model 0.16.0 (openjd-rs#539), a scalar FLOAT
`default` given as a number kept its own digits (`2`,
`100000000000000000000`), a tie rounded up, and JSON text could read a
double one ULP off. White space around a number in a string value is
ignored, so `" 7 "` is the INT `7` (openjd-rs#530). A `LIST[INT]`,
`LIST[FLOAT]` or `LIST[LIST[INT]]` value given as a Python list of
numeric strings is coerced item by item, the same as the JSON text of
that list, and an item error names its position (`item[1]: ...`); a
`LIST[FLOAT]` default item written as a string keeps its spelling
(openjd-rs#538).

```python
from openjd.model._v1 import decode_job_template, preprocess_job_parameters
from pathlib import Path

template = decode_job_template(template={
    "specificationVersion": "jobtemplate-2023-09",
    "name": "Test",
    "parameterDefinitions": [
        {"name": "Count", "type": "INT", "default": "10"},
    ],
    "steps": [{"name": "S", "script": {"actions": {"onRun": {"command": "echo"}}}}],
})

params = preprocess_job_parameters(
    job_template=template,
    job_parameter_values={"Count": "5"},
    job_template_dir=Path("."),
    current_working_dir=Path("."),
)
# Returns validated parameter dict
```

#### `merge_job_parameter_definitions`

Merge parameter definitions from a job template and a list of
environment templates into a single deduplicated, conflict-checked
list. Used by callers (notably ``openjd-cli``) that need to
present the union of every parameter the user might be asked to
supply across a job and its attached environments.

```python
from openjd.model._v1 import decode_job_template, merge_job_parameter_definitions

template = decode_job_template(template={...})
merged = merge_job_parameter_definitions(job_template=template)
```

**Return shape — `list[dict]`, not typed pyclasses.** Each entry
in the returned list is a plain Python ``dict`` with the
following keys:

* ``name`` (``str``) — the parameter name.
* ``type`` (``str``) — the parameter's spec-form type name
  (``"INT"``, ``"PATH"``, ``"STRING"``, …).
* ``source`` (``str``) — the document the definition came from:
  ``"JobTemplate"``, or the attachment's label, else
  ``"EnvironmentTemplate[i]"`` (openjd-rs#680); a conflict message names
  it the same way.
* ``default`` (present only if the source template provided a
  default) — the default value, in its native Python type
  (``int`` / ``float`` / ``str`` / ``list`` / …) per the
  parameter's type.
* ``description`` (``str``, present only if at least one
  contributing template provided one) — the human-readable
  description copied from the originating template. When more
  than one contributing template defines a description for the
  same parameter, the description from the template walked last
  wins (environment templates are walked in order, then the job
  template), mirroring how ``default`` is tracked.
* ``objectType`` (``str``, present only for ``PATH`` parameters
  with an ``objectType`` declared) — ``"FILE"`` or
  ``"DIRECTORY"``.
* ``dataFlow`` (``str``, present only for ``PATH`` parameters
  with a ``dataFlow`` declared) — ``"NONE"``, ``"IN"``,
  ``"OUT"``, or ``"INOUT"``.

This is a deliberate divergence from the v0 reference, which
returns a ``list[JobParameterDefinition]`` (typed pyclass per
variant). The dict shape is consistent with the binding's other
parameter-shaped outputs (``preprocess_job_parameters`` also
returns a dict-keyed payload) and avoids the cost of
re-materialising 12 typed pyclass variants for what is most
commonly a quick "show the user every parameter and ask for
values" pass. The underlying Rust crate's
``openjd_model::merge_job_parameter_definitions`` returns a
struct with ``source`` / ``name`` / ``param_type`` / ``default`` /
``object_type`` / ``data_flow`` fields; the binding flattens
that struct into the dict above and additionally recovers
``description`` by walking the same template sources the merge
walked (the upstream struct does not carry a description field).

#### `check_environment_templates`

Check a Job Template against the Environment Templates a scheduler would
attach to its submission, before any Job Parameter value is known (Template
Schemas §3.2, last paragraph). It makes `create_job`'s checks with what is
known then (`Job.EnvNames`, `Step.Name` and the Step `let` bindings of them).

```python
from openjd.model._v1 import check_environment_templates

warnings = check_environment_templates(
    job_template=template,
    environment_templates=[AttachedEnvironmentTemplate(template=conda, label="conda.yaml")],
    validation_context=None,  # its caller limits; defaults to the Job Template's own
)
# list[SubmissionWarning]
w = warnings[0]
w.path        # str, as an error path is written: "JobTemplate -> steps[1] -> dependencies[0] -> environment"
w.message     # str
str(w)        # "<path>: <message>"
```

`SubmissionWarning` (in `openjd.model._v1.job`, and at the top level of
`openjd.model._v1` with `AttachedEnvironmentTemplate`, as openjd-model's crate
root exports both) mirrors openjd-model's `SubmissionWarning`; its `path` is
the path joined as error paths are, which names the document first
(`JobTemplate`, or an attachment's label or `EnvironmentTemplate[i]`) when an
Environment Template is attached and not otherwise. Two compare equal when `path` and
`message` are; it is not hashable, as openjd-model derives `Eq` and not
`Hash` for it.

It returns the warnings: an attached Environment that no `environment:`
entry can reach because a `jobEnvironments` or `stepEnvironments` entry has
its name (§3.2.1 items 4 and 5), and an enabled `required: false` entry that
names no Environment (§3.2.1 item 2), for example `steps[1] ->
dependencies[0] -> environment: names Environment 'Conda', which is not a
jobEnvironments entry of the Job Template, and no Environment Template is
attached. The entry has 'required: false', so it has no effect (Template
Schemas §3.2.1 item 2).` Of `validation_context`, only the caller limits
are read: the Job Template is checked under its own profile and each
attachment under its own, as in openjd-model, so a context `create_job`
refuses (one without an extension the Job Template declares) is not an
error here. It raises `ModelValidationError` only for a submission
`create_job`, given the Job Template's own context, rejects for every Job
Parameter value, and `DecodeValidationError` for a label. The check is best
effort, as openjd-model's is: it may report fewer errors than `create_job`
or miss a check `create_job` makes, among them caller limits `create_job`
applies to the whole Job (`max_task_count`, `max_step_script_size`,
`max_environment_size`, `max_resolved_data_len`). A submission that passes
can still be rejected by `create_job`, for a value or an `enableIf` known
only then, or for such a check. v0
has no counterpart.

#### `known_environment_statuses`

What `check_environment_templates` knows of each Step's Environments: for
each Step of the Job Template, index for index, a `StepEnvironmentStatuses`
listing every Environment the Step may consider, with its status where that
is certain and `EnvironmentStatus.NOT_KNOWN` where it depends on a value
known only at job creation, or where the Step has an error that leaves it no
fixed set: a Step `let` binding, or an `environment:` entry's `enableIf`, over
the caller limits. An Environment's own `enableIf` over the caller limits is
not one of these: its row reads `ENTERED`, as openjd-model 0.20.0 gives it,
and `check_environment_templates` raises for it. It takes the same arguments, reading
`validation_context` as `check_environment_templates` does (so its caller
limits can turn a Step's rows `NOT_KNOWN`), and raises nothing
for the submission's content, not even for a label (an item of the wrong type
still raises `TypeError`); call `check_environment_templates` for the errors. v0
has no counterpart.

#### `evaluate_let_bindings`

Evaluate a list of let-binding strings against a symbol table and
return a new symbol table containing both the original input symbols
and the new bound names.

The function lives under ``openjd.model._v1`` rather than
``openjd.expr`` because the binding implementation is in the
``openjd-model`` Rust crate (``openjd_model::evaluate_let_bindings``)
— it raises a model-layer ``ExpressionError`` and is consumed by
the model crate's job-creation runtime (and by the sessions runtime
when a step's ``script.let`` bindings need to be resolved against
the current task-scope symbols before ``Session.run_task``).

```python
from openjd.expr import SymbolTable
from openjd.model._v1 import evaluate_let_bindings

symtab = SymbolTable({"Param.Start": 1, "Param.Count": 10})
resolved = evaluate_let_bindings(
    ["end = Param.Start + Param.Count - 1"],
    symtab,
)
resolved["end"].item()         # 10
resolved["Param.Start"].item() # 1 — input symbols are preserved
```

Each binding is parsed and evaluated in left-to-right order against
the running symbol table, so a later binding may reference names
introduced by earlier ones:

```python
result = evaluate_let_bindings(
    [
        "a = Param.X + 1",
        "b = a * 2",
        "c = a + b",
    ],
    SymbolTable({"Param.X": 10}),
)
result["a"].item(), result["b"].item(), result["c"].item()  # (11, 22, 33)
```

The full signature is
``evaluate_let_bindings(bindings, symtab, *, profile=None,
caller_limits=None) -> SymbolTable``.
``profile`` accepts an [``ExprProfile``][profile] when the caller
needs a non-default revision / extension set or a configured
``HostContext``; omitting it uses the current profile.

``caller_limits`` supplies the evaluation budgets
(``max_eval_memory_bytes``, ``max_eval_operations``). A binding
evaluates a parsed expression directly rather than resolving a format
string, so a caller enforcing those budgets elsewhere has to pass the
same ``CallerLimits`` here for them to bound every evaluation
uniformly. The remaining fields have no meaning for a let binding and
are ignored; omitting the argument uses the spec-recommended
defaults.

[profile]: ./python-expr-interface.md#exprrevision--exprextension--hostcontext--exprprofile

A binding without ``=`` raises ``ExpressionError`` with the
offending text in the message
(``"Missing '=' in let binding: <text>"``); a binding whose
right-hand side fails to parse or evaluate raises
``ExpressionError`` with a diagnostic that names the offending
binding (``"Error evaluating let binding '<name>': ..."``).

### Utility

#### `model_to_object` — v0-only, not implemented in v1

`model_to_object(*, model)` is a pure-Python helper from
`openjd.model` (the v0 / pydantic-based reference) that walks a
`BaseModel.model_dump()` result and converts nested `Decimal`
instances back to strings so the resulting dict is JSON/YAML-
serializable. It is **not** part of the v1 (Rust-backed)
interface — the v1 model pyclasses (`JobTemplate`,
`EnvironmentTemplate`, the various `*ParameterDefinition`s, etc.)
do not have a general "serialize this whole model back to a
JSON-shaped dict" method, and there are no plans to add one.

If specific use cases surface that need similar functionality
(e.g. round-tripping a job template back to YAML for diffing,
or extracting a particular sub-model as a dict), they will be
addressed as targeted helpers on the relevant pyclass(es) — not
as a single `model_to_object` umbrella API. Reach out with the
concrete use case and we'll decide what shape that helper takes.

The v0 module retains `from openjd.model import model_to_object`
unchanged; it works on v0 / pydantic models only, and importing
it through `openjd.model._v1` is intentionally not supported.

### Capability validation

Capability *names* (the string identifiers like `amount.worker.vcpu`
or `attr.worker.os.family`) follow a constrained lexical shape:
optional vendor prefix (`vendor:`), required first segment of
`amount` or `attr`, then one or more dot-separated identifier
segments. The OpenJD specification reserves a small set of
"standard" capabilities under the reserved scopes `worker`, `job`,
`step`, and `task` — only spec-defined capabilities may use those
scopes. Vendor-prefixed names and non-reserved-scope unprefixed
names are accepted unconditionally.

`openjd.model._v1` exposes both the validators and the standard-
capability lookups directly:

```python
from openjd.model._v1 import (
    validate_amount_capability_name,
    validate_attribute_capability_name,
    standard_amount_capability_names,
    standard_attribute_capability_names,
    standard_attribute_capabilities,
)
```

#### `validate_amount_capability_name` / `validate_attribute_capability_name`

```python
validate_amount_capability_name(
    *,
    capability_name: str | FormatString,
    profile: ModelProfile | None = None,
) -> None
```

Returns `None` on success and raises `ValueError` on a malformed
name. Checks (in order):

1. Length must be ≤ 100 characters.
2. Must match the capability-name regex (vendor prefix optional;
   required first segment is `amount.` or `attr.`).
3. Names without a vendor prefix that match a spec-defined
   standard capability (e.g. `amount.worker.vcpu`) are accepted.
4. Names whose second dot-segment is one of the reserved scopes
   (`worker`, `job`, `step`, `task`) are rejected unless they
   appear in (3) — those scopes are reserved for OpenJD-defined
   capabilities.

`profile` defaults to a profile equivalent to `ModelProfile()`.
Pass an explicit profile to validate against a different
revision/extensions combination's standard-capability set.

`capability_name` accepts either a plain `str` or a `FormatString`.
A `FormatString` containing unresolved expressions short-circuits
— validation is deferred to expression-resolution time. A literal
`FormatString` falls through to the same checks as a plain string.

`validate_attribute_capability_name` has the same shape and
semantics, with `attr.` rather than `amount.` as the required
first segment.

#### `standard_amount_capability_names` / `standard_attribute_capability_names`

```python
standard_amount_capability_names(*, profile: ModelProfile | None = None) -> list[str]
standard_attribute_capability_names(*, profile: ModelProfile | None = None) -> list[str]
```

Return the names of the spec-defined amount/attribute capabilities
for the given profile. For example, with `profile=None` (current
default revision):

```python
>>> standard_amount_capability_names()
['amount.worker.vcpu', 'amount.worker.memory', 'amount.worker.gpu',
 'amount.worker.gpu.memory', 'amount.worker.disk.scratch']
>>> standard_attribute_capability_names()
['attr.worker.os.family', 'attr.worker.cpu.arch']
```

#### `standard_attribute_capabilities`

```python
standard_attribute_capabilities(
    *, profile: ModelProfile | None = None
) -> list[tuple[str, list[str]]]
```

Returns the spec-defined attribute capabilities along with each
capability's allowed values:

```python
>>> standard_attribute_capabilities()
[('attr.worker.os.family', ['linux', 'windows', 'macos']),
 ('attr.worker.cpu.arch', ['x86_64', 'arm64'])]
```

There is no equivalent function for amount capabilities — amount
values are unconstrained non-negative numbers, so there is nothing
to enumerate per name.

## Output Types (from Rust)

Both snake_case and camelCase property accessors are provided.
Constructors that take template-shape kwargs (e.g. ``StepActions``,
``EnvironmentActions``, ``StepScript``, ``EnvironmentScript``,
``EmbeddedFile``) accept either the snake-case form or the
camelCase alias used by v0 (Pydantic) and the JSON template
schema. If both flavours of the same field are passed, the
snake-case form wins.

### `Job`

The fully resolved job, produced by `create_job`.

```python
job.name                    # "MyRenderJob"
job.description             # Optional[str]
job.revision                # "2023-09"
job.extensions              # Optional[list[str]], e.g. ["EXPR"]
job.steps                   # list[Step]
job.parameters              # dict[str, JobParameter]
job.job_environments        # Optional[list[Environment]]
job.jobEnvironments         # same (camelCase alias)
# ENV_PARAMS:
job.job_environment_documents          # Optional[list[Document]], index for index
job.entered_job_environments(*, step)  # list[EnvironmentRef]
```

`job_environment_documents` names the document of each `job_environments`
entry: `Document.environment_template(index=i, label=label)` for an attached
Environment, `Document.job_template()` for the Job Template's own. It is
`None` when no Environment Template is attached. `entered_job_environments`
lists the Job Environments `step` enters. When `step.environment_statuses` is
`None` that is every one, in `job_environments` order. Otherwise it is the
`ENTERED` rows of `step.environment_statuses` whose scope is not `STEP`, in
row order, which for a Step from `create_job` is `job_environments` order. The
rows are read as written: a Step from `deserialize_step` is not checked
against `job_environments`, so its rows' order, repeats and names are listed
as they are, as in openjd-model. The Step's own `step_environments` are
entered after them and are not listed.

`job.parameters` lists the parameters of the job template in definition order,
then the other entries, from environment templates, in byte-wise name order
(openjd-model 0.18.0, openjd-rs#639). An environment parameter that the job
template also defines keeps the place it has in the job template. Before, the order changed from one
`create_job` call to the next. v0 gives definition order.

### `Step`

A step within a job.

```python
step = job.steps[0]
step.name                   # "Render"
step.description            # Optional[str]
step.script                 # StepScript
step.parameterSpace         # Optional[StepParameterSpace]
step.stepEnvironments       # Optional[list[Environment]]
step.dependencies           # Optional[list[StepDependency]]
step.host_requirements      # Optional[HostRequirements] (alias: hostRequirements)
step.resolvedBindings       # Optional[list[str]] — let binding strings
step.resolved_symtab        # SerializedSymbolTable — see below
# ENV_PARAMS:
step.environment_parameters         # Optional[list[EnvironmentParameterValues]]
step.environment_statuses           # Optional[StepEnvironmentStatuses]
step.discarded_host_requirements    # list[DiscardedHostRequirement]
step.environment_parameters_for(*, document, environment)  # Optional[EnvironmentParameterValues]
step.enters_job_environment(*, document, environment)      # bool
step.enters_same_job_environments(other)                         # bool
step.environment_parameters_equal(other)                         # bool
```

Both arguments are required, as openjd-model's `(&Document, &str)` are:
Environment names are unique within a document, not across documents. See
"ENV_PARAMS at job creation" below.

`step.resolved_symtab` is the Step's resolved symbol table from job creation,
as openjd-model's `Step::resolved_symtab` writes it: of the symbols below,
those that the `let` bindings and host-side format strings of the Step, its
script and its Step Environments reference, and no others.

1. `Param.<name>` of a Job Parameter that is not a PATH or LIST[PATH], and
   `RawParam.<name>` of any Job Parameter.
2. `RawParam.<name>` of a PATH or LIST[PATH] Job Parameter whose
   `Param.<name>` is referenced; that `Param.<name>` is not in it.
3. `Job.Name`, and with ENV_PARAMS `Job.EnvNames`.
4. `Step.Name` and the Step's `let` values.

Pass it as `Session.run_task`'s required `resolved_symtab` for each of the
Step's Tasks. The Session adds the path-mapped `Param.<name>` of each PATH and
LIST[PATH] Job Parameter, and the `Session.*` and `Task.*` symbols.

`Step` defines `__eq__` and `__hash__` by **name only** — two
``Step`` instances with the same ``name`` compare equal and hash
identically, regardless of script/parameter-space/etc. content.
This matches how `StepDependencyGraph` and the worker agent
identify steps for graph operations and runtime correlation.

### `StepScript`

```python
script = step.script
script.revision             # "2023-09"
script.actions              # StepActions
script.let                  # Optional[list[str]], e.g. ["end = Param.Start + Param.Count - 1"]
script.embeddedFiles        # Optional[list[EmbeddedFile]]
```

### `StepActions` / `Action`

```python
action = step.script.actions.onRun
action.command              # FormatString — resolve at runtime with .resolve(symtab, library)
action.args                 # Optional[list[FormatString]]
action.timeout              # Optional[FormatString] — resolve at runtime to
                            # get the integer-string form, or call .raw()
                            # to read the unresolved template form
action.cancelation          # Optional[CancelationMode]

# At runtime (in sessions):
from openjd.expr import SymbolTable, FunctionLibrary
symtab = SymbolTable({"Param.Frame": 42})
library = FunctionLibrary()
command_str = str(action.command.resolve(symtab, library))
```

### `Environment`

```python
env = job.job_environments[0]
env.name                    # "PythonVenv"
env.description             # Optional[str]
env.script                  # Optional[EnvironmentScript]
env.variables               # Optional[dict[str, str]]
env.resolved_symtab         # SerializedSymbolTable
```

`resolved_symtab` is the Environment's own symbol table from job creation,
as openjd-model's `Environment::resolved_symtab` writes it: of the symbols the
four cases of `step.resolved_symtab` list (see `Step`), those that the
Environment's variables, actions, embedded files and `let` bindings
reference, and no others, so it is empty when it references none. Case 4
(`Step.Name` and the Step's `let` values) applies only to a Step
Environment, whose symbols come from its Step's scope. Pass it as
`Session.enter_environment`'s required `resolved_symtab`. With ENV_PARAMS, an
Environment the Step supplies values to is entered with
`EnvironmentParameterValues.environment_symbol_table(base=env.resolved_symtab)`
instead (see "ENV_PARAMS at job creation"). `deserialize_step` refuses a Step
or Step Environment whose `resolvedSymTab` is missing, `null` or not a JSON
array, naming the field.

### `EnvironmentScript` / `EnvironmentActions`

```python
env.script.actions.onEnter  # Optional[Action]
env.script.actions.onExit   # Optional[Action]
env.script.embeddedFiles    # Optional[list[EmbeddedFile]]
```

### `EmbeddedFile`

```python
ef = step.script.embeddedFiles[0]
ef.name                     # "run.sh"
ef.type                     # "TEXT"
ef.filename                 # Optional[str]
ef.data                     # Optional[str] — file content
ef.runnable                 # Optional[bool] — set the executable bit
                            # when materialising the file
ef.end_of_line              # Optional[str] — "LF" / "CRLF" / "AUTO"
                            # (alias: endOfLine)
```

### `JobParameter`

```python
param = job.parameters["Count"]
param.name                  # "Count"
param.type                  # JobParameterType.INT (enum, not str)
str(param.type)             # "INT"
param.type.as_str()         # "INT"
param.value                 # ExprValue — use .item() to get native value
param.value.item()          # 5
```

`JobParameter.type` returns a :class:`JobParameterType` enum,
mirroring the v0 reference's ``JobParameter.type`` field type and
the underlying Rust ``job::JobParameter.param_type`` field. Like
``TypeCode`` and ``PathFormat``, the enum is a pyo3 enum without a
``str`` mixin, so equality against a string literal returns
``False`` — ``param.type == "INT"`` is **not** the same as
``param.type == JobParameterType.INT``. Compare against the enum
(``param.type is JobParameterType.INT``), or call
``str(param.type)`` / ``param.type.as_str()`` when you need the
spec-form string.

**No ``description`` field.** The v0 reference's
``JobParameter`` carried a ``description: Optional[str]`` field
copied from the parameter definition into the materialised
``JobParameter`` at job-creation time. The Rust crate's
``job::JobParameter`` struct deliberately does **not** carry
``description`` — a job-time parameter is the resolved
``(name, type, value)`` triple, and the description belongs to
the *definition* on the template. Callers that need the
description should read it from the corresponding
``JobParameterDefinition`` on ``JobTemplate.parameter_definitions``
instead. The binding mirrors the Rust struct and intentionally
does not expose ``description``.

### `StepParameterSpace`

```python
space = step.parameterSpace
space.taskParameterDefinitions  # dict[str, IntTaskParameter | FloatTaskParameter |
                                #            StringTaskParameter | PathTaskParameter |
                                #            ChunkIntTaskParameter]
space.combination               # Optional[str]
```

Each value in `taskParameterDefinitions` is one of five typed
pyclasses, mirroring the underlying Rust `TaskParameter` runtime enum
1:1. Discriminate by `isinstance` or by the `type` getter.

### `IntTaskParameter` / `FloatTaskParameter` / `StringTaskParameter` / `PathTaskParameter`

```python
F = step.parameterSpace.taskParameterDefinitions["F"]
isinstance(F, IntTaskParameter)         # True for INT
F.type                                  # TaskParameterType.INT
F.range                                 # list[int] | RangeExpr  (INT only)
                                        # list[float]            (FLOAT)
                                        # list[str]              (STRING / PATH)
```

| Class | `type` | `range` element type |
|---|---|---|
| `IntTaskParameter` | `TaskParameterType.INT` | `list[int]` or `RangeExpr` |
| `FloatTaskParameter` | `TaskParameterType.FLOAT` | `list[float]` |
| `StringTaskParameter` | `TaskParameterType.STRING` | `list[str]` |
| `PathTaskParameter` | `TaskParameterType.PATH` | `list[str]` |

None of these four carry a `chunks` field. Only `ChunkIntTaskParameter`
does, and since openjd-model 0.17.0 (openjd-rs#612) the Rust `Int`
variant has no `chunks` field either: a chunked parameter is `CHUNK[INT]`
and nothing else.

`FloatTaskParameter.range` is numeric, so it does not show the decimal
places a `<floatstring>` range element was written with. A range element
`'2.50'` reports `2.5` here and renders `2.50` as the task parameter
value, which is the form that reaches a command line (Template Schemas
§7.5). Two `FloatTaskParameter`s that compare equal by `range` can
therefore render different task values. Read
`StepParameterSpaceIterator` for the rendered form.

Constructing a space directly follows the same rule as the template: a
range element given as a `str` is a `<floatstring>` and keeps its
spelling, and one given as a `float` is a `<float>` and renders as the
number. `StepParameterSpace(taskParameterDefinitions={"F": {"type":
"FLOAT", "range": ["1.50"]}})` renders `1.50`, and `range=[1.5]` renders
`1.5`. Stripping a redundant leading zero is a `create_job`
normalization rather than part of reading a resolved value, so `'02.50'`
given directly to the constructor keeps its zero where the same element
in a template does not.

### `ChunkIntTaskParameter`

Available only when the `TASK_CHUNKING` extension is enabled.

```python
F = step.parameterSpace.taskParameterDefinitions["F"]
F.type                                  # TaskParameterType.CHUNK_INT
F.range                                 # list[int] | RangeExpr
F.chunks                                # TaskChunksDefinition (always set)
```

### `TaskChunksDefinition`

```python
chunks = chunk_int_param.chunks
chunks.default_task_count               # int
chunks.target_runtime_seconds           # Optional[int]
chunks.range_constraint                 # "CONTIGUOUS" or "NONCONTIGUOUS"
```

`range_constraint` is exposed as a string rather than a separate enum
class because it has only two values; future revisions may promote it
to a typed enum if a third variant is added.

### `StepDependency`

```python
dep = step.dependencies[0]
dep.dependsOn               # "PreviousStep"
```

### `CancelationMode`

```python
cancel = action.cancelation
cancel.mode                 # "TERMINATE" or "NOTIFY_THEN_TERMINATE"
cancel.notify_period_in_seconds  # Optional[int]
```

### `HostRequirements` / `AmountRequirement` / `AttributeRequirement`

Job-time host requirements. Distinct from the template-time
``HostRequirements`` / ``AmountRequirement`` / ``AttributeRequirement``
(see `openjd.model._v1.template`): the template-time variants carry
unresolved ``FormatString`` values for ``name``, ``min`` / ``max`` / ``anyOf``
/ ``allOf``, while these job-time variants carry the post-``create_job``
resolved ``str`` name and the resolved ``f64`` (amounts) and ``str``
(attributes) values.

```python
hr = step.host_requirements        # alias: step.hostRequirements
hr.amounts                         # Optional[list[AmountRequirement]]
hr.attributes                      # Optional[list[AttributeRequirement]]

amount = hr.amounts[0]
amount.name                        # "amount.worker.vcpu"
amount.min                         # Optional[float]
amount.max                         # Optional[float]

attr = hr.attributes[0]
attr.name                          # "attr.worker.os.family"
attr.any_of                        # Optional[list[str]]  (alias: anyOf)
attr.all_of                        # Optional[list[str]]  (alias: allOf)
```

The classes are exposed under ``openjd.model._v1.job``. Use
``isinstance(hr, openjd.model._v1.job.HostRequirements)`` to
discriminate from the template-time class of the same short name.

### ENV_PARAMS at job creation

With `ENV_PARAMS` in the Job Template or an attached Environment Template,
`create_job` decides which Environments each Step's Sessions enter and
computes the values each Step enters them with (Template Schemas §3.2.2,
§7.4.1). The types below are in `openjd.model._v1.job`. All of them are
frozen, compare by value and hash, as openjd-model derives `Eq` and `Hash`
for each; `Document` also orders, as openjd-model's `Ord` does (the Job
Template first, then attachments by index, then label).

```python
step.environment_statuses       # Optional[StepEnvironmentStatuses]
statuses.environments           # list[StepEnvironmentStatus], in the Job's Environment order
statuses.optional_entries_not_found  # list[OptionalEntryNotFound]

row = statuses.environments[0]
row.document                    # Document
row.environment                 # str, the Environment's name
row.scope                       # EnvironmentScope: ATTACHED, JOB or STEP
row.status                      # EnvironmentStatus
row.exclusive_group             # Optional[str]
row.superseded_by               # Optional[SupersedingEnvironment] (document, environment, scope)

missing = statuses.optional_entries_not_found[0]
missing.step_template_dependency_index  # int, index into the Step template's dependencies
missing.environment             # str
```

`environment_statuses` is `None` when no document of the Job lists
`ENV_PARAMS`; every Environment then behaves as `ALWAYS`, and the Step's
Sessions enter every one. `EnvironmentStatus` is `ENTERED`, `DECLINED` (a
`BY_DEFAULT` Environment a disabled `environment:` entry declines), `DISABLED`
(its own `enableIf` is false for the Step), `SUPERSEDED` (an earlier member of
its `exclusiveGroup` stays), `NOT_KNOWN` (only from
`known_environment_statuses`) or `UNRECOGNIZED` (a status a later version
wrote; not entered). For a row whose `scope` is not `STEP`, only `ENTERED`
is entered.

`Document` names the document that declares something: `Document.job_template()`
or `Document.environment_template(*, index, label=None)`, the two variants of
openjd-model's `job::Document`, with the second's fields `index` and `label`
(both `None` for the Job Template). `str(document)` is the name error paths use
(`JobTemplate`, the label, else `EnvironmentTemplate[i]`). Two documents are
equal only when kind, `index` and `label` all are, so pass the lookups a
document job creation recorded (`job.job_environment_documents`,
`job.entered_job_environments(step=step)`, `StepEnvironmentStatus.document`)
rather than building an Environment Template's:
`Document.environment_template(index=0)` without its label finds nothing.
`Document.job_template()` is safe to build.
The two lookups read the Step's own rows and values, not the Job:
`environment_parameters_for` gives `None` for a document and name the Step has
no values for, and `enters_job_environment` is `True` only for one with an
`ENTERED` row whose scope is not `STEP`. So for a Step from `create_job`, a
document or name the Job doesn't have gives `None` and `False`; a Step from
`deserialize_step` gives what its rows say. On a Step whose
`environment_statuses` is `None` (no document of the Job lists ENV_PARAMS),
its Sessions enter every Environment of the Job, so `enters_job_environment`
is `True` for any document and name, as in openjd-model. `EnvironmentRef(*,
document, environment)` names one Environment of the Job; Environment names
are unique within a document, not across documents, so a consumer keys an
Environment on both. Both pickle.

`EnvironmentParameterValues` is one entry of `step.environment_parameters`:

```python
entry = step.environment_parameters_for(document=Document.job_template(), environment="Lic")
entry.document                  # Document
entry.environment               # str
entry.values                    # SerializedSymbolTable, one entry per parameter
entry.values_equal(other)       # Template Schemas §3.2.2 equality of the values
entry.environment_symbol_table(*, base)  # SerializedSymbolTable a Session enters it with
entry.to_json_str()             # {"document": {"kind": "JobTemplate"}, "environment": ..., "values": [...]}
EnvironmentParameterValues.from_json_str(text)
EnvironmentParameterValues(*, document, environment, values)
```

Each entry of `values` has the parameter's own expression type (`int`,
`path`, `list[string]`, ...). A PATH value is unmapped, a FLOAT keeps the
text it was written with (`"1.50"`), and a RANGE_EXPR value is its canonical
form. It pickles through its JSON form; `from_json_str` raises `ValueError`
for text it cannot read.

A Session takes an Environment's values in the symbol table it enters the
Environment with (Template Schemas §4.5), as openjd-model's
`EnvironmentParameterValues::environment_symbol_table` writes it:

```python
table = entry.environment_symbol_table(base=env.resolved_symtab)
session.enter_environment(environment=env, resolved_symtab=table)
is_environment_parameter_symbol("Env.RawParam.Dir")  # True; openjd.model._v1.job
```

The symbol table is `base` without its `Env.Param.*` and `Env.RawParam.*`
entries, plus `Env.RawParam.<name>` for every value and `Env.Param.<name>` for
every value that is not a PATH or LIST[PATH], the whole symbol table sorted by
name. A PATH value is a `string` and a LIST[PATH] value a `list[string]`,
under `Env.RawParam` only, and the Session binds `Env.Param.<name>`
path-mapped with its rules. For an INT `Seats` of 4 and a PATH `Dir` of
`/src/a`, on a `base` holding only `Job.Name`:

```
[{"name": "Env.Param.Seats", "type": "int", "value": "4"},
 {"name": "Env.RawParam.Dir", "type": "string", "value": "/src/a"},
 {"name": "Env.RawParam.Seats", "type": "int", "value": "4"},
 {"name": "Job.Name", "type": "string", "value": "J"}]
```

`base` is required: the rest of the Environment's symbol table, normally its
own `resolved_symtab`, which holds the symbols `Environment.resolved_symtab`
lists (the ones the Environment references, with the `RawParam.*` in place of
the `Param.*` of a PATH parameter); the Session builds none of them. It raises
`ValueError` when `values` does not read, `base` is not a JSON array, or the
result has more entries than the symbol table cap.
`is_environment_parameter_symbol(name)` is whether `name` starts
`Env.Param.` or `Env.RawParam.`, the names the symbol table carries the
values under.

`step.enters_same_job_environments(other)` and
`step.environment_parameters_equal(other)` are the two tests a scheduler
uses before it runs Tasks of two Steps in one Session without exiting and
entering the Job Environments between them. The values compare by type and
string form (Template Schemas §3.2.2), so a FLOAT `1.50` is not `1.5`, except
a RANGE_EXPR, which compares by the integers it denotes, so `1-3` equals
`3,2,1`; `EnvironmentParameterValues.values_equal` compares the same way.

`step.discarded_host_requirements` lists the host requirements that resolved
to nothing for the Step and were discarded (Template Schemas §3.3), each a
`DiscardedHostRequirement` with `environment` (`Optional[EnvironmentRef]`,
`None` for the Step's own), `kind` (`HostRequirementKind.AMOUNT` or
`ATTRIBUTE`) and `name`: the Step's own first, then each entered Job
Environment's, in the Job's Environment order, each in written order with
amounts first.

v0 has none of these: its `Job` and `Step` have no ENV_PARAMS fields.

## Template Types (from Rust, opaque)

Templates are produced by `decode_*` functions and passed to `create_job`.

```python
template = decode_job_template(template={...})
template.name                    # raw format string, e.g. "{{Param.JobName}}"
template.specification_version   # TemplateSpecificationVersion enum
template.specificationVersion    # camelCase alias for specification_version
template.description             # Optional[str]
template.steps                   # list[StepTemplate]
template.job_environments        # Optional[list[Environment]]
template.jobEnvironments         # camelCase alias

env_template = decode_environment_template(template={...})
env_template.environment         # Environment
env_template.specification_version
env_template.specificationVersion
env_template.profile             # ModelProfile: revision + listed extensions,
                                 #   as JobTemplate.profile gives (openjd-model 0.18.0)
```

The structural pyclasses for template-time types live under
``openjd.model._v1.template`` and mirror ``openjd_model::template``
in the Rust crate 1:1.

```python
from openjd.model._v1.template import (
    StepTemplate, Environment, Action,
    EnvironmentScript, EnvironmentActions,
    StepScript, StepActions, EmbeddedFile,
    HostRequirements, AmountRequirement, AttributeRequirement,
    StepDependency, CancelationMode, SimpleAction,
    # ENV_PARAMS (see "ENV_PARAMS" below)
    EnvironmentActivation, EnvironmentParameterDefinition, ExprField,
)
```

The classes whose names collide with their job-time counterparts at
``openjd.model._v1.job`` (``Action``, ``AmountRequirement``,
``AttributeRequirement``, ``CancelationMode``, ``EmbeddedFile``,
``Environment``, ``EnvironmentActions``, ``EnvironmentScript``,
``HostRequirements``, ``StepActions``, ``StepDependency``,
``StepScript``) are exposed under both their short name and a
``Template``-prefixed alias (e.g. ``Action`` and ``TemplateAction``
are the same class). On the job-time side under
``openjd.model._v1.job`` the unprefixed name resolves to a
**different** Rust pyclass — for example, the template-time
``HostRequirements`` carries ``FormatString`` fields while the
job-time ``HostRequirements`` carries the post-``create_job``
resolved ``f64`` / ``str`` values. Use ``isinstance`` checks
against the import path that matches the lifecycle stage you
care about.

### `StepTemplate`

```python
step = job_template.steps[0]
step.name                       # str
step.description                # Optional[str]
step.let_bindings               # Optional[list[str]] (alias: step.let)
step.dependencies               # Optional[list[StepDependency]]
step.step_environments          # Optional[list[Environment]] (alias: stepEnvironments)
step.host_requirements          # Optional[HostRequirements] (alias: hostRequirements)
step.parameter_space            # Optional[StepParameterSpaceDefinition]
                                #   (alias: parameterSpace)
step.script                     # Optional[StepScript]
# SimpleAction sugar (FEATURE_BUNDLE_1):
step.bash                       # Optional[SimpleAction]
step.python                     # Optional[SimpleAction]
step.cmd                        # Optional[SimpleAction]
step.powershell                 # Optional[SimpleAction]
step.node                       # Optional[SimpleAction]
```

### `Environment`

```python
env = job_template.job_environments[0]  # or env_template.environment
env.name                        # str
env.description                 # Optional[str]
env.script                      # Optional[EnvironmentScript]
env.variables                   # Optional[dict[str, FormatString]]
# ENV_PARAMS fields; None when absent (see "ENV_PARAMS" below):
env.env_parameter_definitions   # Optional[list[EnvironmentParameterDefinition]]
                                #   (alias: envParameterDefinitions)
env.activation                  # Optional[EnvironmentActivation], as written
env.effective_activation        # EnvironmentActivation; BY_DEFAULT when absent
env.host_requirements           # Optional[HostRequirements] (alias: hostRequirements)
env.enable_if                   # Optional[ExprField] (alias: enableIf)
env.exclusive_group             # Optional[str] (alias: exclusiveGroup)
```

`Environment(*, name, description=None, script=None, variables=None,
env_parameter_definitions=None, activation=None, host_requirements=None,
enable_if=None, exclusive_group=None)` builds one. `description` is checked as
decoding checks a `<Description>` (Template Schemas §7.2: 1 to 2048 characters,
no control character other than newline, carriage return and tab) and raises
`DecodeValidationError` otherwise. Before openjd-model 0.18.0 the constructor
kept any string. The constructor checks no other field: template validation checks the
ENV_PARAMS fields when the Environment is part of a decoded template. Decoding checks every
`<Description>` the same way, at its path:
`environment -> description: Validation error: Description contains control characters`.
Decoding has refused an empty description in the job, a step, an
environment and a parameter definition since openjd-model 0.17.0
(openjd-rs#633), with `Validation error: Description should have at
least 1 character`. Before, it decoded.

An Environment pickles with every field, `env_parameter_definitions`
included.

### `EnvironmentScript` / `StepScript`

```python
script = step.script  # or env.script
script.actions                  # StepActions or EnvironmentActions
script.let_bindings             # Optional[list[str]] (alias: script.let)
script.embedded_files           # Optional[list[EmbeddedFile]] (alias: embeddedFiles)
```

### `StepActions` / `EnvironmentActions`

```python
script.actions.on_run           # Action  (StepActions; alias: onRun)
script.actions.on_enter         # Optional[Action]  (EnvironmentActions; alias: onEnter)
script.actions.on_exit          # Optional[Action]  (EnvironmentActions; alias: onExit)
```

### `Action`

```python
action = step.script.actions.on_run
action.command                  # FormatString
action.args                     # Optional[list[FormatString]]
action.timeout                  # Optional[FormatString]
action.cancelation              # Optional[CancelationMode]
```

### `CancelationMode`

```python
cm = action.cancelation
cm.mode                         # "TERMINATE" or "NOTIFY_THEN_TERMINATE"
cm.notify_period_in_seconds     # Optional[FormatString] (alias: notifyPeriodInSeconds)
```

### `EmbeddedFile`

```python
ef = step.script.embedded_files[0]
ef.name                         # str
ef.type                         # "TEXT"
ef.filename                     # Optional[str]
ef.data                         # Optional[FormatString]
ef.runnable                     # Optional[bool]
ef.end_of_line                  # Optional["LF" | "CRLF" | "AUTO"] (alias: endOfLine)
```

### `HostRequirements` / `AmountRequirement` / `AttributeRequirement`

```python
hr = step.host_requirements
hr.amounts                      # Optional[list[AmountRequirement]]
hr.attributes                   # Optional[list[AttributeRequirement]]

amt = hr.amounts[0]
amt.name                        # FormatString — raw, may hold expressions
amt.min                         # Optional[FormatString]
amt.max                         # Optional[FormatString]

attr = hr.attributes[0]
attr.name                       # FormatString — raw, may hold expressions
attr.any_of                     # Optional[list[FormatString] | FormatString] (alias: anyOf)
attr.all_of                     # Optional[list[FormatString] | FormatString] (alias: allOf)
```

With ENV_PARAMS, `anyOf` and `allOf` may each be one `{{ }}` expression in
place of the list (the `<ListExpressionString>` form, Template Schemas
§3.3.2), which the getter returns as one `FormatString` (openjd-model
0.19.0, openjd-rs#653). `TemplateAttributeRequirement(any_of=..., all_of=...)`
takes either form: one `FormatString`, or a sequence of them, which the
getter returns as a list. A sequence is what PyO3 reads as one for every
`list[...]` argument, an object CPython's `PySequence_Check` accepts: an
instance of a class written in Python that defines `__getitem__`, other than
a `dict` subclass (a `collections.abc.Sequence`, a `Mapping`, read as its
keys, or a class that defines only `__getitem__`), or a built-in sequence such
as a list, a tuple, `range` or `bytes`, but not a mapping written in C, such
as `types.MappingProxyType`. It is read through its iterator. A `str` raises
`TypeError: any_of and all_of must each be a list of FormatString, or one
FormatString for the <ListExpressionString> form, got str`. Anything else is
refused as PyO3 refuses any `list[FormatString]` argument:

1. An object that is not a sequence (a `dict`, a generator, an int) with
   `TypeError: 'generator' object is not an instance of 'Sequence'`, without
   being read.
2. A sequence with an element that is not a `FormatString` with
   `TypeError: 'int' object is not an instance of 'FormatString'`.
3. An error the caller's sequence raises while it is read propagates
   unchanged (a `TypeError` included), except where Python's iteration
   protocol reads it as the end of the sequence. By where it is raised:
   1. From `__iter__` itself: it propagates.
   2. From the `__next__` of an iterator written as a class: a
      `StopIteration` ends the sequence; any other error propagates.
   3. Inside a generator, an `__iter__` written with `yield` (as
      `collections.abc.Sequence`'s is, which yields `self[i]` until
      `__getitem__` raises `IndexError`): a `StopIteration`, raised by the
      generator or by a `__getitem__` it calls, becomes
      `RuntimeError: generator raised StopIteration` (PEP 479), which
      propagates; any other error propagates, except the `IndexError` that
      ends a `collections.abc.Sequence`.
   4. From `__getitem__` of a class that defines no `__iter__` (Python's
      sequence iterator reads it by index): an `IndexError` or a
      `StopIteration` ends the sequence; any other error propagates.
4. An error from its `__len__` is ignored, as PyO3 ignores it for every list
   argument.
5. An error the caller's metaclass raises while PyO3 reads the refused
   type's `__qualname__` for one of the messages above is discarded, and the
   message names `'<failed to extract type name>'`, as for every list
   argument. (The `environment_templates` message, which the bindings write,
   lets that error propagate instead.)

`name` is `@fmtstring` (§3.3.1, §3.3.2): `"{{Param.FleetAttribute}}"` is a
valid template-time name, and the §3.3.1.1 / §3.3.2.1 capability-name
constraints apply to the *resolved* name. Which stage applies them depends on
when the name's value becomes known:

| Name | Checked at | Applied |
|---|---|---|
| literal | decode | pattern, length, reserved scopes, uniqueness, standard-capability values |
| fully static — `{{ 'attr.custom.x' }}`, or built only from `let` bindings with literal values | decode | the same set, against the resolved text |
| partly static — `"amount.custom.<95 chars>{{Param.X}}"` | decode | the length *lower bound*: `resolves to at least 109 characters, exceeding the maximum of 100.` |
| parameter-dependent | `create_job` | pattern, length, reserved scopes, case-insensitive uniqueness within `amounts` and within `attributes`, and the standard-capability value rules the resolved name selects |

A name is resolved at job creation, so only symbols available there are in
scope for it: `Task.Param.*` in a name is rejected at decode as an undefined
variable even where the same symbol is valid elsewhere in the step.

`name` is an `openjd.expr.FormatString`, like every other FormatString-typed
field on the template types, so reading the template text needs `.raw()` and
constructing one needs `FormatString(...)` rather than a bare `str`. On 0.9.0
it was a `str` in both directions. The job-side `AmountRequirement.name` /
`AttributeRequirement.name` are still `str`: they hold the resolved name.

### `StepDependency`

```python
dep = step.dependencies[0]
dep.depends_on                  # Optional[str], the dependsOn key as written (alias: dependsOn)
# ENV_PARAMS forms; None when absent:
dep.step                        # Optional[str], the `step:` synonym of dependsOn
dep.environment                 # Optional[str]
dep.required                    # Optional[bool], as written
dep.enable_if                   # Optional[ExprField] (alias: enableIf)
dep.parameters                  # Optional[dict[str, FormatString | literal]]
dep.step_name()                 # the Step a well-formed dependsOn/step entry names, else None
dep.environment_name()          # the Environment a well-formed environment entry names, else None
dep.is_required()               # required with its default applied (True)
```

`StepDependency(*, depends_on=None, step=None, environment=None, required=None,
enable_if=None, parameters=None)` builds one. Every key is optional, as in
decoding, so an entry with more than one form or none builds, and template
validation reports it at its path; `step_name()` and `environment_name()`
return `None` for it. `depends_on` was a `str` and a required keyword before
openjd-model 0.18.0 (openjd-rs#641). A template without ENV_PARAMS still
validates only `dependsOn` entries, so a decoded one never has
`depends_on` of `None`.

In a template without ENV_PARAMS, an ENV_PARAMS key on a dependency or an
Environment used to fail at decode with `DecodeValidationError`, as an
unknown field (and `dependencies: [{}]` as a missing `dependsOn`). Since
openjd-model 0.18.0 the entry decodes, and template validation raises
`ModelValidationError` at the key, which `except DecodeValidationError`
does not catch: `steps[1] -> dependencies[0]: the 'step' form of a
dependency requires the ENV_PARAMS extension.`, `jobEnvironments[0] ->
activation: activation on an Environment requires the ENV_PARAMS
extension.`, and `steps[1] -> dependencies[0]: must have 'dependsOn'.` An
unknown key is still a `DecodeValidationError`, and its message lists the
ENV_PARAMS keys among the expected ones.

A `parameters` value is an `openjd.expr.FormatString` when it is a string
containing `{{`, and otherwise the literal as written (`str`, `int`, `float`,
`bool`, `list`, `dict` or `None`). The constructor reads a value by the same
rule, and raises `ExpressionError` for a `str` containing `{{` that does not
parse.
The getter returns a new `dict` with keys in byte-wise order, since the crate
keeps the map sorted. A `StepDependency` pickles with every field.

The job-time `openjd.model._v1.job.StepDependency` has no ENV_PARAMS
field: `create_job` keeps the `dependsOn` and `step` entries, as `depends_on`. The
`environment:` entries decide the Step's Environments instead
(`Step.environment_statuses`).

### ENV_PARAMS

The v1 model supports the RFC 0010 `ENV_PARAMS` extension (openjd-model
0.19.0, openjd-rs#684). Decoding accepts a template that lists it when
`supported_extensions` names `"ENV_PARAMS"`, as for any other extension;
otherwise it raises `ModelValidationError` (`extensions: Unsupported extension
names: ENV_PARAMS`), as openjd-model reports an unsupported extension with its
other validation errors.
A document that lists `ENV_PARAMS` must also list `EXPR`. A field used
without `ENV_PARAMS` is rejected at its path. Template validation checks
the counts, names and constraints of `envParameterDefinitions`, the forms
of each `<StepDependency>`, and the types of expression fields, so a `null`
`enableIf` or one that is not a `bool` is rejected (Template Schemas §7.6).

The v0 (pure-Python) model does not support `ENV_PARAMS`: it is not an
`ExtensionName`, so decoding a template that lists it raises
`DecodeValidationError` (`extensions: Unsupported extension names:
ENV_PARAMS`) even when `supported_extensions` names it. The two raise
different classes for every unsupported extension, so a caller moving from v0
to v1 catches `ModelValidationError` too.

```python
from openjd.model._v1 import decode_job_template
from openjd.model._v1.template import EnvironmentActivation, ExprField
from openjd.model._v1.types import ModelExtension

template = decode_job_template(
    template={...},
    supported_extensions=["EXPR", "ENV_PARAMS"],
)
template.profile.has_extension(ModelExtension.ENV_PARAMS)  # True
```

`EnvironmentActivation` is an enum: `ALWAYS`, `BY_DEFAULT`, `ON_REQUEST`.
`as_str()`, `name` and `str()` give the value as a template writes it, and
`EnvironmentActivation.from_str(s)` parses it case-sensitively (the Python
counterpart of openjd-model's `Deserialize`, which reads the same strings), returning `None`
for any other string. It pickles.

`ExprField(value)` is the value of an expression field (Template Schemas §7.6),
as written. `value` is a `bool`, an `int`, a finite `float` (else
`ValueError`), a `str`, which is always the source of one
expression without `{{ }}` (`"true"` is the expression `true`), or `None` for a
present `null`. Any other type raises `TypeError`. An absent field is `None`
in the getter, never `ExprField(None)`. An `int` is read as decoding reads a
template number: a signed 64-bit value is an `int` field, one from 2^63 to
2^64 - 1 raises `OverflowError`, and any other is read as the nearest float
(`ExprField(2**64).kind == "float"`). An int too large for any float, such
as `10**400`, raises `OverflowError`.

```python
f = env.enable_if
f.value                         # bool | int | float | str | None
f.kind                          # "bool" | "int" | "float" | "expression" | "null"
f.as_bool()                     # the bool scalar, else None (an expression included)
```

`ExprField` compares by value, hashes, and pickles. `ExprField(True) !=
ExprField(1)`, and floats compare by bit pattern, so `ExprField(0.0) !=
ExprField(-0.0)`.

`EnvironmentParameterDefinition` is one `envParameterDefinitions` entry
(Template Schemas §4.5). It has the fields of a Job Parameter definition of the
same `type`, except that `default` may be a format string.

```python
d = env.env_parameter_definitions[0]
d.name                          # str
d.type                          # JobParameterType
d.type_name                     # "INT", "LIST[PATH]", ...
d.definition                    # the matching Job*ParameterDefinition; its default is None
d.default                       # FormatString for a string containing "{{",
                                #   else the literal as written, or None
```

`EnvironmentParameterDefinition(definition: dict)` decodes the template form of
one definition, as decoding does, and raises `DecodeValidationError` for one
that does not decode. An explicit `default: None` means no default. It
pickles, as every `Job*ParameterDefinition` does, through its template form:
the `dict` it decodes from, with a number written as a string (a FLOAT
`default` of `"1.50"`) kept as that string.

`ModelExtension.ENV_PARAMS` names the extension, and `ModelExtension.from_str`
and `ModelProfile.from_strings` parse `"ENV_PARAMS"`. `ModelExtension.ALL`
includes it.

### `SimpleAction` (FEATURE_BUNDLE_1)

```python
sa = step.bash  # or .python, .cmd, .powershell, .node
sa.script                       # FormatString
sa.let_bindings                 # Optional[list[str]] (alias: let)
sa.args                         # Optional[list[FormatString]]
sa.timeout                      # Optional[FormatString]
sa.cancelation                  # Optional[CancelationMode]
```

A `SimpleAction` is validated at decode with the checks of the `StepScript` it
desugars to, and errors name the authored path (`steps[0] -> bash -> args[1]`).
A malformed `script` format string raises `DecodeValidationError` (openjd-rs#419).

### `StepParameterSpaceDefinition` (5 typed task-parameter variants)

`StepTemplate.parameter_space` returns
`Optional[StepParameterSpaceDefinition]`. The `task_parameter_definitions`
list contains one of five typed pyclasses per element, mirroring the
underlying `template::TaskParameterDefinition` enum 1:1:

| Variant | Pyclass | `range` element type |
|---|---|---|
| `INT` | `IntTaskParameterDefinition` | `list[int \| FormatString]` or `FormatString` |
| `FLOAT` | `FloatTaskParameterDefinition` | `list[float \| FormatString]` or `FormatString` |
| `STRING` | `StringTaskParameterDefinition` | `list[FormatString]` or `FormatString` |
| `PATH` | `PathTaskParameterDefinition` | `list[FormatString]` or `FormatString` |
| `CHUNK[INT]` | `ChunkIntTaskParameterDefinition` | `list[int \| FormatString]` or `FormatString` |

Common attributes on every variant:

```python
defs = step.parameter_space.task_parameter_definitions  # list[...]
d = defs[0]
d.type                          # "INT" | "FLOAT" | "STRING" | "PATH" | "CHUNK[INT]"
d.name                          # str — the parameter name
d.range                         # see table above
```

For lists where the element type is `int`/`float`/`FormatString`, the
list-form vs format-string-form is dispatched by the binding: the
`.range` getter returns either a Python list (literal range) or a
`FormatString` (e.g. `"1-10:2"`, possibly carrying a
`{{Param.X}}` interpolation under the EXPR extension). An `INT` or
`CHUNK[INT]` list element is a `FormatString` when it holds an
interpolation, such as `"{{Param.Frame}}"`, and an `int` otherwise
(`"5"` reads as `5`). A `FLOAT` list element is a `float` when the
template wrote a number and a `FormatString` when it wrote a string.
`STRING` and `PATH` elements are always `FormatString` (which may
itself be literal or interpolating).

The `CHUNK[INT]` variant additionally exposes:

```python
chunks = chunk_int_def.chunks   # ChunksDefinition
chunks.default_task_count       # int | FormatString  (alias: defaultTaskCount)
chunks.target_runtime_seconds   # Optional[int | FormatString] (alias: targetRuntimeSeconds)
chunks.range_constraint         # "CONTIGUOUS" or "NONCONTIGUOUS" (alias: rangeConstraint)
```

The combination expression on the parameter space is exposed as a raw
string (no AST):

```python
ps = step.parameter_space
ps.combination                  # Optional[str], e.g. "Param1 * (Param2, Param3)"
```

When the field is absent, `combination` is `None` and the resolver
defaults to a left-to-right product over the
`task_parameter_definitions` list.

### `JobParameterDefinition` (12 typed variants)

`JobTemplate.parameter_definitions` and
`EnvironmentTemplate.parameter_definitions` return
`Optional[list[JobParameterDefinition]]`, where each element is one
of twelve typed pyclasses, mirroring the runtime
`JobParameterDefinition` Rust enum 1:1:

| Variant | Pyclass | `default` type |
|---|---|---|
| `STRING` | `JobStringParameterDefinition` | `Optional[str]` |
| `INT` | `JobIntParameterDefinition` | `Optional[int]` |
| `FLOAT` | `JobFloatParameterDefinition` | `Optional[float]` |
| `PATH` | `JobPathParameterDefinition` | `Optional[str]` |
| `BOOL` (EXPR) | `JobBoolParameterDefinition` | `Optional[bool]` |
| `RANGE_EXPR` (EXPR) | `JobRangeExprParameterDefinition` | `Optional[str]` |
| `LIST[STRING]` (EXPR) | `JobListStringParameterDefinition` | `Optional[list[str]]` |
| `LIST[PATH]` (EXPR) | `JobListPathParameterDefinition` | `Optional[list[str]]` |
| `LIST[INT]` (EXPR) | `JobListIntParameterDefinition` | `Optional[list[int]]` |
| `LIST[FLOAT]` (EXPR) | `JobListFloatParameterDefinition` | `Optional[list[float]]` |
| `LIST[BOOL]` (EXPR) | `JobListBoolParameterDefinition` | `Optional[list[bool]]` |
| `LIST[LIST[INT]]` (EXPR) | `JobListListIntParameterDefinition` | `Optional[list[list[int]]]` |

Common attributes:

```python
d = template.parameter_definitions[0]
d.type                          # JobParameterType enum
d.name                          # str
d.description                   # Optional[str]
d.default                       # see table above
```

Type-specific attributes:

```python
# STRING / PATH variants:
d.allowed_values                # Optional[list[str]] (alias: allowedValues)
d.min_length                    # Optional[int]      (alias: minLength)
d.max_length                    # Optional[int]      (alias: maxLength)
# PATH only:
d.object_type                   # Optional["FILE" | "DIRECTORY"]  (alias: objectType)
d.data_flow                     # Optional["NONE" | "IN" | "OUT" | "INOUT"]  (alias: dataFlow)

# INT / FLOAT variants:
d.allowed_values                # Optional[list[int|float]]
d.min_value                     # Optional[int|float]  (alias: minValue)
d.max_value                     # Optional[int|float]  (alias: maxValue)

# LIST[*] variants (all): min_length / max_length
# LIST[PATH] variant: also object_type / data_flow
# RANGE_EXPR variant: min_length / max_length
# BOOL variant: only the common attributes
```

### `userInterface` types

Each `Job*ParameterDefinition` exposes a `user_interface` getter
(camelCase alias `userInterface`) that returns
`Optional[<TypedUserInterface>]`. The pyclass type returned is
specific to the parameter variant — see the table below. All UI
pyclasses share three common fields: `control: Optional[str]`,
`label: Optional[str]`, `group_label: Optional[str]` (camelCase
alias `groupLabel`).

| Job parameter variant | UI pyclass | Type-specific fields |
|---|---|---|
| `STRING` | `StringUserInterface` | (none) |
| `INT` | `IntUserInterface` | `single_step_delta: Optional[int]` |
| `FLOAT` | `FloatUserInterface` | `decimals: Optional[int]`, `single_step_delta: Optional[float]` |
| `PATH` | `PathUserInterface` | `file_filters: Optional[list[FileFilter]]`, `file_filter_default: Optional[FileFilter]` |
| `BOOL` (EXPR) | `BoolUserInterface` | (none) |
| `RANGE_EXPR` (EXPR) | `RangeExprUserInterface` | (none) |
| `LIST[STRING]`, `LIST[BOOL]` (EXPR) | `ListSimpleUserInterface` | (none) |
| `LIST[PATH]` (EXPR) | `ListPathUserInterface` | `file_filters`, `file_filter_default` (same as `PathUserInterface`) |
| `LIST[INT]` (EXPR) | `ListIntUserInterface` | `single_step_delta: Optional[int]` |
| `LIST[FLOAT]` (EXPR) | `ListFloatUserInterface` | `decimals`, `single_step_delta` (same as `FloatUserInterface`) |
| `LIST[LIST[INT]]` (EXPR) | `HiddenOnlyUserInterface` | (none) |

Multi-word getters have camelCase aliases:
`groupLabel`/`singleStepDelta`/`fileFilters`/`fileFilterDefault`.

Example:

```python
from openjd.model._v1.template import (
    JobIntParameterDefinition, IntUserInterface,
)
d = template.parameter_definitions[0]
if isinstance(d, JobIntParameterDefinition) and d.user_interface is not None:
    ui: IntUserInterface = d.user_interface
    ui.control                  # e.g. "SPIN_BOX" or "DROPDOWN_LIST"
    ui.label                    # Optional[str]
    ui.group_label              # Optional[str] (alias: groupLabel)
    ui.single_step_delta        # Optional[int] (alias: singleStepDelta)
```

The `control` field is preserved as a free-form `Optional[str]`;
the spec defines per-variant validation (e.g. `INT` accepts
`SPIN_BOX`/`DROPDOWN_LIST`/`HIDDEN`, `LIST[INT]` accepts
`SPIN_BOX_LIST`/`HIDDEN`, etc.) that the decoder enforces at
template-decode time.

### `FileFilter`

```python
ff = path_ui.file_filters[0]
ff.label                        # str
ff.patterns                     # list[str], e.g. ["*.png", "*.jpg"]
```

## Iteration Types (from Rust)

### `StepParameterSpaceIterator`

Iterate over task parameter combinations for a step.

```python
from openjd.model._v1.job import StepParameterSpaceIterator

it = StepParameterSpaceIterator(step=job.steps[0])
# or: it = StepParameterSpaceIterator(space=step.parameterSpace)
# or, to walk a chunked space one task at a time:
#     it = StepParameterSpaceIterator(space=..., chunks_task_count_override=1)

len(it)                     # total task count, e.g. 10
it[0]                       # {"Frame": 1}
it[-1]                      # {"Frame": 10}
for params in it:
    print(params["Frame"])  # 1, 2, 3, ...

it.names                    # {"Frame"} — property, not callable
it.chunks_adaptive          # bool
it.chunks_parameter_name    # Optional[str]
it.chunks_default_task_count  # Optional[int]

it.reset_iter()             # rewind to position 0; subsequent
                            # for/next iteration yields the first
                            # combination again
```

`reset_iter()` is useful for callers that want to re-walk the same
parameter space without rebuilding the iterator (the iterator caches
non-trivial state for chunked spaces). Indexing (``it[i]``) is
unaffected by iteration position; ``__contains__`` is also
non-mutating.

`chunks_task_count_override` replaces the `defaultTaskCount` of a
`CHUNK[INT]` parameter and turns adaptive chunking off, so a chunked
space can be walked at a granularity the caller picks. Pass `1` to
iterate individual tasks — a `1-20` range chunked five at a time then
yields `1-1`, `2-2`, … instead of `1-5`, `6-10`, …. It is ignored when
the space has no chunked parameter, matching the pure-Python reference,
although a non-positive value is still rejected in that case.
Iteration observes it, and `len()` counts the overridden granularity.

The rendered form of a chunk depends on `rangeConstraint`, which matters
because these are strings a consumer parses and may feed back through
`__contains__`. A single-task chunk is `"1-1"` under `CONTIGUOUS` and a
bare `"1"` under `NONCONTIGUOUS`. A `NONCONTIGUOUS` chunk is written in
the canonical form of Template Schemas §3.4.1.1.1, so the values
`[1, 2, 4, 6]` render `"1,2-6:2"`. The pure-Python reference renders
`"1,2,4,6"` there.

It is currently the only way to change the chunk size of a *static*
chunked space: the `chunks_default_task_count` setter accepts adaptive
spaces only, and raises `ValueError` otherwise.

Any non-positive value raises `ValueError`, so one `except ValueError`
covers `0` and negatives alike. The Rust layer clamps the override to at
least 1, so 0 would otherwise silently mean 1, and the
`chunks_default_task_count` setter already rejects it. The pure-Python
reference does not validate this argument.

Indexing observes the override. `openjd-model` 0.6.0 gave a `CONTIGUOUS`
chunked space random access, so `it[i]` answers there as it does for a
`NONCONTIGUOUS` one, and reports the overridden granularity rather than
the template's.

One current-implementation limitation remains. An *adaptive* space has no
knowable count until it is walked, so `len(it)` raises `ValueError` and
`it[i]` is refused for every index, negative included. Iteration still
yields, which is what distinguishes an unknown count from an empty space.
Supplying the override makes the space static and lifts both.

That refusal is enforced rather than incidental: `__getitem__` rejects an
adaptive space before it resolves a negative index, because the
arithmetic for a negative index would otherwise run against the length
`__len__` declines to report.

One divergence from the v0 reference here, in the exception *type*. v0
raises a bare `LookupError` for an adaptive `it[i]`; v1 raises
`IndexError`, which is a `LookupError` subclass, so a caller catching
either type is served by both implementations. The messages agree.
Because `IndexError` also means "past the end" in v1, the two conditions
are told apart by the message rather than the type — the adaptive refusal
says `Items cannot be retrieved by index because the parameter space uses
adaptive chunking.` where a real overrun says `index out of range`.

Chunk order and sizes match the v0 reference since openjd-model 0.17.0
(openjd-rs#633). An adaptive `CHUNK[INT]` parameter iterates innermost
in every product, where it used to iterate outermost when written first
in the combination. Static `NONCONTIGUOUS` chunking spreads leftover
values evenly, so `1-10` in chunks of 3 gives `1-3`, `4,5`, `6-8`,
`9,10`, where it gave `1-3`, `4-6`, `7,8`, `9,10`.

Building an iterator over a directly built `StepParameterSpace` with two
`CHUNK[INT]` parameters raises `DecodeValidationError`: `Task parameters
'A' and 'B' are both CHUNK[INT]: only one CHUNK[INT] parameter is
allowed per step.` (openjd-model 0.17.0, openjd-rs#612). Before, it
iterated and used only the chunk settings of the first parameter.

### `StepDependencyGraph`

Step dependency graph for topological ordering.

```python
from openjd.model._v1.job import StepDependencyGraph

graph = StepDependencyGraph(job=job)
graph.topo_sorted()         # [Step(name="Render"), Step(name="Composite")] — dependency order
graph.step_names()          # ["Render", "Composite"]
```

`topo_sorted()` returns the actual ``Step`` pyclass objects (so callers
can read parameters, dependency lists, etc. without re-indexing).
``step_names()`` is a convenience that returns just the names.

## Enums

### `DocumentType` (Rust)

```python
from openjd.model._v1.types import DocumentType
DocumentType.JSON
DocumentType.YAML
```

### `TemplateSpecificationVersion` (Rust pyclass, str-Enum-like)

A Rust pyclass enum exposed at `openjd._openjd_rs` (re-exported from
`openjd.model._v1`). The variant naming and behaviour match the v0
Python `str`-Enum: lowercase variant names, `.value` returns the
spec form, equality with the spec-form string works, and the
constructor accepts either the spec form or the variant name.
The class is *not* a `str` subclass — `isinstance(tsv, str)` is
`False`. For string operations call `str(tsv)` or `tsv.value`.

```python
from openjd.model._v1 import TemplateSpecificationVersion as TSV

TSV.JOBTEMPLATE_v2023_09                # repr: TemplateSpecificationVersion.JOBTEMPLATE_v2023_09
TSV.JOBTEMPLATE_v2023_09.value          # "jobtemplate-2023-09"
TSV.JOBTEMPLATE_v2023_09.name           # "JOBTEMPLATE_v2023_09"
str(TSV.JOBTEMPLATE_v2023_09)           # "jobtemplate-2023-09"
TSV.JOBTEMPLATE_v2023_09 == "jobtemplate-2023-09"  # True
TSV("jobtemplate-2023-09")              # TSV.JOBTEMPLATE_v2023_09
TSV("JOBTEMPLATE_v2023_09")             # TSV.JOBTEMPLATE_v2023_09
TSV.JOBTEMPLATE_v2023_09.is_job_template()       # True
TSV.JOBTEMPLATE_v2023_09.is_environment_template()  # False
```

### `JobParameterType` (Rust)

```python
from openjd.model._v1.types import JobParameterType
JobParameterType.STRING     # STRING, INT, FLOAT, PATH, BOOL, RANGE_EXPR
JobParameterType.LIST_INT   # LIST_STRING, LIST_INT, LIST_FLOAT, LIST_PATH, LIST_BOOL, LIST_LIST_INT
```

### `TaskParameterType` (Rust)

```python
from openjd.model._v1.types import TaskParameterType
TaskParameterType.INT       # INT, FLOAT, STRING, PATH, CHUNK_INT
TaskParameterType.PATH.expr_type()      # ExprType("path"): the type of Task.Param.<name>
TaskParameterType.PATH.raw_expr_type()  # ExprType("string"): the type of Task.RawParam.<name>
```

`expr_type()` and `raw_expr_type()` differ only for `PATH`. `CHUNK_INT` is
`range_expr` for both. Template validation, job creation and the session give
each task parameter symbol the type these two methods return (openjd-model
0.18.0, openjd-rs#638).

### `SpecificationRevision` (Rust pyclass, str-Enum-like)

A Rust pyclass enum exposed at `openjd._openjd_rs` (re-exported from
`openjd.model._v1`). The variant naming and behaviour match the v0
Python `str`-Enum: lowercase variant names, `.value` returns the
spec form, and equality with the spec-form string works. The class
is *not* a `str` subclass — `isinstance(rev, str)` is `False`. For
string operations call `str(rev)` or `rev.value`.

```python
from openjd.model._v1 import SpecificationRevision

SpecificationRevision.v2023_09          # repr: SpecificationRevision.v2023_09
SpecificationRevision.v2023_09.value    # "2023-09"
SpecificationRevision.v2023_09.name     # "v2023_09"
str(SpecificationRevision.v2023_09)     # "2023-09"
SpecificationRevision.v2023_09 == "2023-09"  # True
hash(SpecificationRevision.v2023_09) == hash("2023-09")  # True (set/dict membership works)
```

## Simple Types (Python)

Parameter values are represented by the Rust pyclasses
`JobParameterValue` and `TaskParameterValue` (see `openjd.model._v1.types`).
Both have the same shape: kw-only ``type=`` and ``value=`` constructors,
plus ``__eq__`` / ``__hash__`` / ``__repr__`` / pickle support.

```python
from openjd.model._v1.types import (
    JobParameterType, JobParameterValue,
    TaskParameterType, TaskParameterValue,
)

# A job parameter value with its type
jpv = JobParameterValue(type=JobParameterType.STRING, value="hello")

# A task parameter value (note: only TaskParameterType has CHUNK_INT)
tpv = TaskParameterValue(type=TaskParameterType.INT, value="5")
```

The v0 names ``ParameterValue`` and ``ParameterValueType`` are
**not** part of the v1 API. ``ParameterValueType`` was a bare alias
for ``JobParameterType``, and ``ParameterValue`` was a Python class
with no built-in distinction between job- and task-parameter contexts —
both have been removed in favor of the typed Rust pyclasses above.

## Profile

### `ModelProfile` / `ModelExtension` / `SpecificationRevision` / `CallerLimits` / `ValidationContext`

Profile types that describe what features a template or job uses.
Mirror the equivalent types in the underlying `openjd-model` Rust crate.

`decode_*_template` does **not** take a `ModelProfile` — it takes a
`supported_extensions: list[str]` allowlist (see [Decode](#decode)
above), matching the Rust API. `ModelProfile` is an *output* of
decoding (read it off `JobTemplate.profile`) and an *input* to
`create_job(validation_context=...)` and to the bridge to the
expression engine.

```python
from openjd.model._v1 import (
    ModelProfile, SpecificationRevision,
    CallerLimits,
    decode_job_template, create_job,
)
from openjd.model._v1.types import ModelExtension, ValidationContext

# 1. Decode a template using the string-list allowlist (Rust-aligned).
template = decode_job_template(template={...}, supported_extensions=["EXPR"])

# 2. Read the template's declared profile back out.
profile = template.profile        # ModelProfile(revision=V2023_09, extensions=[EXPR])
profile.revision                  # SpecificationRevision.v2023_09
profile.extensions                # [ModelExtension.EXPR]
profile.has_extension(ModelExtension.EXPR)  # True

# 3. Build it manually if needed (e.g. to enable an extension the template
#    does not declare, or to carry caller limits).
manual = ModelProfile(extensions=[ModelExtension.EXPR, ModelExtension.TASK_CHUNKING])
ModelProfile.from_strings(SpecificationRevision.v2023_09, ["EXPR"])

# 4. Pass to create_job through a ValidationContext, usually to attach
#    caller limits. The context must COVER the template: same revision, and
#    every extension the template declares (enabling more is fine).
limits = CallerLimits(max_step_count=100, max_task_count=10_000)
ctx = ValidationContext(template.profile, caller_limits=limits)
job = create_job(
    job_template=template,
    job_parameter_values={...},
    validation_context=ctx,   # optional; defaults to template.default_validation_context()
)
```

A context that strips an extension the template declares raises
`ModelValidationError`:
`create_job requires a context enabling every extension the template declares:
missing EXPR.` An application that does not support an extension rejects the
template at decode, via `supported_extensions`, rather than at job creation.
Deriving the context from `template.profile` — or omitting it — satisfies the
contract by construction. The context covers the Job Template only: each
attached Environment Template is checked under its own profile with the
context's caller limits, as in openjd-model, so the context need not enable
an extension only an attachment declares.

Because the context contract makes every evaluation error at job creation a
real defect, `create_job` reports them all. A value-dependent failure —
`args: ["{{ 10 // Param.N }}"]` with `N = 0` — fails `create_job` rather than
every session that runs the task. Lowered `max_eval_memory_bytes` /
`max_eval_operations` are enforced inside a conditional whose test only a
worker can resolve, which is the idiomatic construction for one.

Validation outcomes do not depend on the host operating system. Every stage
that evaluates outside host context — template validation and every resolution
`create_job` performs, including its resolved-value re-checks — evaluates
under the POSIX path format, so a PATH value flowing through a `let` binding
into an argument validates identically on Windows and POSIX.

```python
# 5. Bridge to the expression engine.
from openjd.expr import HostContext
expr_profile = profile.to_expr_profile(HostContext.unresolved())
```

`CallerLimits` fields, all optional and all keyword-only:

| Field | Bounds | Enforced |
|---|---|---|
| `max_step_count` | steps in a job template | decode |
| `max_env_count` | job + step environments | decode |
| `max_task_count` | total tasks across all steps | `create_job`, after ranges resolve |
| `max_step_script_size` | JSON-encoded step script, bytes | decode |
| `max_environment_size` | JSON-encoded environment, bytes | decode |
| `max_template_size` | whole document, bytes | the `*_str` entry points, before parsing |
| `max_resolved_arg_len` | each resolved `command` and argv entry, characters (§5.1, §5.2) | decode, `create_job`, session |
| `max_resolved_data_len` | each resolved embedded-file `data`, characters (§6.1.2) | decode, `create_job`, session |
| `max_eval_memory_bytes` | memory per expression evaluation (default 100 MB) | decode, `create_job`, session |
| `max_eval_operations` | operations per expression evaluation (default 10 million) | decode, `create_job`, session |
| `max_step_environment_entries` | `environment:` entries (ENV_PARAMS) in one step's `dependencies`, counted as written | decode |

`max_step_environment_entries` counts every entry with an `environment` key,
disabled and `required: false` ones included; `dependsOn` and `step` entries do
not count. Any value is accepted, including one below the 50 entries Template
Schemas §3 item 4 asks an implementation to allow. It is checked only at
decode, so set it on the limits passed to `decode_*`:
`steps[1] -> dependencies: exceeds caller limit of 0 'environment' entries (1 entries).`
Both fields take part in `==`, `repr` and pickle, as the others do.

`max_template_size` measures a document string, so it applies to
`decode_job_template_str` and `decode_environment_template_str` and has
nothing to measure on the dict entry points, which are handed an
already-parsed mapping.

The last four have no spec-defined maximum to tighten — the two
resolved-value caps stand in for OS limits the spec defers to, and the
two budgets are the Expression Language spec's memory-bounded
evaluation levers, which have recommended defaults rather than limits.
A resolved-value cap is checked three times: at decode against the
guaranteed lower bound of every possible resolution, at `create_job`
with the job parameters bound, and at run time on the final value by a
session the caller passed the same limits to. The session is the
enforcement boundary, since a worker can run a job that never passed
through this process.

`ModelExtension` members:

| Member | String form | Notes |
|---|---|---|
| `TASK_CHUNKING` | `"TASK_CHUNKING"` | RFC 0001 |
| `REDACTED_ENV_VARS` | `"REDACTED_ENV_VARS"` | RFC 0003 |
| `FEATURE_BUNDLE_1` | `"FEATURE_BUNDLE_1"` | RFC 0004 |
| `EXPR` | `"EXPR"` | RFC 0005 |
| `WRAP_ACTIONS` | `"WRAP_ACTIONS"` | RFC 0008 |
| `ENV_PARAMS` | `"ENV_PARAMS"` | RFC 0010; not supported by v0 (see "ENV_PARAMS" above) |

`ModelExtension.ALL` is a tuple of every member, in openjd-model's order
(`ModelExtension::ALL`); pass their names as `supported_extensions` to accept
every extension. v0's `OpenJDModel_v2023_09.supported_extension_names()` is
the same set without `ENV_PARAMS`.

## Names removed from v0

> **Note.** v0 (`openjd.model`) exposed a number of names that are
> deliberately not carried forward into v1: the structural classes
> `CancelationMethodTerminate`, `CancelationMethodNotifyThenTerminate`,
> `CompatibilityError`, `CommandString`, `ArgString`,
> `EmbeddedFileText`, `EmbeddedFiles`, `StepDependencyGraphNode`,
> `StepDependencyGraphStepToStepEdge`, `ValueReferenceConstants`,
> `FormatStringError`, `IntRangeExpr`, the `openjd.expr` re-exports
> `SymbolTable`, `FormatString`, `RangeExpr`, `ExpressionError`,
> and a set of opaque type aliases (`JobParameterValues`,
> `JobParameterInputValues`, `TaskParameterSet`,
> `JobParameterDefinition`, `OpenJDModel`). v0 callers should
> remain on `openjd.model`; v1 callers should import structural
> pyclasses from their canonical submodules (`_v1.template`,
> `_v1.job`, `_v1.types`, `_v1.errors`) and expression-layer types
> from `openjd.expr` directly. Where v0 callers used the opaque
> type aliases, v1 callers should use the concrete typed forms
> instead — e.g. `dict[str, JobParameterValue]` in place of
> `JobParameterValues`, `dict[str, str]` in place of
> `JobParameterInputValues`, `dict[str, TaskParameterValue]` in
> place of `TaskParameterSet`, and the specific concrete pyclass
> (`JobStringParameterDefinition`, `JobIntParameterDefinition`,
> etc.) in place of `JobParameterDefinition`. There is no v1
> equivalent of `OpenJDModel`: `JobTemplate` and
> `EnvironmentTemplate` are independent PyO3 pyclasses with no
> shared base class.

### Behavior change: `RangeExpr` iteration is always ascending

`openjd.expr.RangeExpr` always presents its values as an **increasing
list of integers**, regardless of how the source expression was
written. Iteration, indexing, and `__str__` all operate on the
canonical ascending form; the input's direction is not retained.

```python
from openjd.expr import RangeExpr

r = RangeExpr("-1 - -2 : -1")
list(r)   # [-2, -1]   (ascending)
r[0]      # -2
r[-1]     # -1

r = RangeExpr("10-1:-1")
list(r)   # [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]  (ascending)
```

This differs from the v0 pure-Python reference implementation
(`openjd.model._range_expr.IntRangeExpr`), which preserves the
user-supplied direction so that `IntRangeExpr.from_str("-1 - -2 : -1")`
iterates as `[-1, -2]`. The Rust-backed binding intentionally drops
that direction-preserving behavior because every consumer of
`RangeExpr` in the model layer treats a range as an unordered set of
integers, and the canonical form eliminates a class of edge cases
from indexing and length arithmetic. See
`openjd-rs/specs/expr/range-expr.md` ("Internal Representation") for
the underlying design rationale.

Practical consequences:

- Code that constructs a descending range expression and depends on
  iteration yielding values in descending order must sort the result
  itself, or build the expected ordering from the parsed `(start, end,
  step)` tuples.
- INT and CHUNK[INT] task parameters defined with a descending range
  (e.g. `"10-1:-1"`) iterate frames in ascending order under the Rust
  bindings.
- `__contains__`, `__len__`, and equality (`==`) are unaffected:
  `RangeExpr` equality is set-based.

## Exceptions

```python
from openjd.model._v1 import decode_job_template
from openjd.model._v1.errors import DecodeValidationError, ModelValidationError

# Invalid template — schema-level failure (missing required top-level
# key) raises DecodeValidationError. These are the failures the
# binding can detect before the dict is reshaped into the typed
# model, so they don't need to run through the model validator.
try:
    decode_job_template(template={"bad": "template"})
except DecodeValidationError as e:
    str(e)  # "Template is missing Open Job Description schema version key: specificationVersion"

# Empty steps — model-level structural failure raises
# ModelValidationError. The shape parses successfully but the
# decoded JobTemplate fails the "at least one step" invariant when
# the model validator runs, so the failure surfaces under
# ModelValidationError rather than DecodeValidationError. See the
# divergence note below.
try:
    decode_job_template(template={
        "specificationVersion": "jobtemplate-2023-09",
        "name": "Test",
        "steps": [],
    })
except ModelValidationError as e:
    str(e)  # "1 validation error for JobTemplate\nJobTemplate: must have at least one step."
```

| Exception | Base |
|---|---|
| `DecodeValidationError` | `ValueError` |
| `ModelValidationError` | `ValueError` |
| `UnsupportedSchema` | `ValueError` |
| `ExpressionError` | `ValueError` |

**`DecodeValidationError` vs `ModelValidationError` divergence from v0.**
The v0 (Pydantic) reference raised ``DecodeValidationError`` for *every*
template-decode failure — including model-level structural invariants
like "must have at least one step" — because pydantic's discriminated-
union dispatch ran the field validators inside the decode call. The v1
binding splits the two phases: ``DecodeValidationError`` is raised
strictly for schema-level failures the binding can detect before
constructing the typed model (missing/unknown ``specificationVersion``,
unknown fields under strict mode, a value of the wrong type such as a
number in a format-string field, unparseable JSON/YAML, etc.), and
``ModelValidationError`` is raised for everything caught by the model
validator that runs once the decoded shape is in hand (the at-least-one-
step rule, parameter-definition invariants, step-name uniqueness, etc.).
Both classes inherit ``ValueError``, so callers that catch ``ValueError``
are unaffected — only callers that distinguish between the two classes
need to be aware of the split. The v1 binding **deliberately** does not
remap empty-steps to ``DecodeValidationError`` for v0 byte-parity: the
v1 model validator is the right home for the check (it surfaces with the
same path-prefixed message shape as every other model-level invariant),
and callers wanting to catch every decode-time failure should catch
``ValueError`` or both classes by tuple (``except (DecodeValidationError,
ModelValidationError)``).

**`UnsupportedSchema` constructor divergence from v0.** The v0
reference defines ``UnsupportedSchema(version_str)`` such that
``str(e) == "Unsupported schema version: {version_str}"`` and the
instance carries a private ``_version`` attribute. The v1 binding
treats the constructor argument as the message itself —
``UnsupportedSchema(msg)`` produces ``str(e) == msg`` and no
``_version`` attribute is exposed. The exception class identity
and the ``ValueError`` base are preserved, so any v0 caller that
catches ``UnsupportedSchema`` (or its base) still catches v1's
``UnsupportedSchema``; only callers that introspect the message
or read ``_version`` will see the difference. The Rust
``openjd_model::ModelError::UnsupportedSchema`` already crafts a
human-readable message at the source — re-wrapping it in the
v0 template would be redundant.

**Validation error messages are not byte-identical to v0.** The
v0 reference's ``ModelValidationError`` /
``DecodeValidationError`` messages are derived from Pydantic and
inherit Pydantic's phrasing — including the well-known
pluralisation typo (``"1 validation errors for ..."`` for the
single-error case), template strings like ``"Parameter 'X':
value Y exceeds maximum Z"``, and Pydantic's loc-tuple
formatting for the field path. The v1 binding produces messages
from the Rust crate's own validator, which uses a stricter and
more concise phrasing — correct singular/plural agreement
(``"1 validation error for ..."``), and shorter operator-anchored
phrasings like ``"Value (Y) for parameter X must be at most Z."``.

Match by exception class and the field path inside the message
rather than by literal message bytes. A ``ModelValidationError``, and
every v0 error, puts each path on its own line
(``steps[0] -> script -> actions -> onRun -> command:\\n\\tmust not be empty.``).
A v1 ``DecodeValidationError`` is one line,
``'<version>' failed checks: <path>: <message>`` (openjd-model 0.18.0,
openjd-rs#634). An unknown key's path ends at the key. A missing key's
path ends at its parent, where v0's ends at the key. A parameter
definition or a task parameter definition is located at its list entry,
and a missing top-level key has no path. Downstream tooling that
greps the entire message for v0 wording will need to update its
patterns; tooling that catches the exception class and reads
``e.field`` / ``e.location`` (where exposed) will continue to
work.

openjd-model 0.18.0 (openjd-rs#634) also reports one error for one
mistake: a bad step `let`, an Environment Template with neither `script`
nor `variables`, and a script `let` that shadows a step `let` each give
one error, where they gave two to four.

**Wrap hooks divergence from v0.** The rule that a Session enters at
most one Environment with wrap hooks (RFC 0008) is reported at the Step
since openjd-model 0.18.0 (openjd-rs#634), names the Environments, and
is reported once for Steps that share them:
``steps[0]:\\n\\tthe Sessions of Steps 'S' and 'S2' would enter 2 Environments that define wrap hooks (onWrapEnvEnter, onWrapTaskRun, onWrapEnvExit): 'Outer', 'Inner'. A Session may have at most one Environment defining wrap hooks (RFC 0008).``
v0 keeps the old message at ``jobEnvironments`` (or
``steps[0] -> stepEnvironments``): ``only one environment in the session
stack may define any of onWrapEnvEnter, onWrapTaskRun, onWrapEnvExit
(RFC 0008).``

## Pickle Support

The following value types are pickleable. Pickled state round-trips
through ``pickle.dumps`` / ``pickle.loads`` and compares equal to the
original.

| Type | Reduces through |
|---|---|
| ``DocumentType`` | variant name (``YAML`` / ``JSON``) |
| ``JobParameterType`` | variant name (``INT``, ``LIST_PATH``, …) |
| ``TaskParameterType`` | variant name (``INT``, ``CHUNK_INT``, …) |
| ``ModelExtension`` | variant name (``EXPR``, ``TASK_CHUNKING``, …) |
| ``ModelProfile`` | constructor arguments (``revision``, ``extensions``) |
| ``CallerLimits`` | constructor arguments (eleven optional fields) |
| ``ValidationContext`` | constructor arguments (``profile``, ``caller_limits``) |
| ``JobParameterValue`` | constructor arguments (``type``, ``value``) |
| ``TaskParameterValue`` | constructor arguments (``type``, ``value``) |
| ``IntTaskParameter`` | constructor argument (``range``) |
| ``FloatTaskParameter`` | constructor argument (``range``) |
| ``StringTaskParameter`` | constructor argument (``range``) |
| ``PathTaskParameter`` | constructor argument (``range``) |
| ``ChunkIntTaskParameter`` | constructor arguments (``range``, ``chunks``) |
| ``TaskChunksDefinition`` | constructor arguments (three fields) |
| ``SpecificationRevision`` | variant name (``v2023_09``) |
| ``TemplateSpecificationVersion`` | variant name (``JOBTEMPLATE_v2023_09``, ``ENVIRONMENT_v2023_09``) |
| ``Job*ParameterDefinition`` (all twelve) | template form, as JSON text, through ``_reconstruct_job_parameter_definition`` |
| ``EnvironmentParameterDefinition`` | template form, as JSON text, through ``_reconstruct_environment_parameter_definition`` |
| ``Document`` | static constructor (``job_template()``, ``environment_template(index=..., label=...)``) |
| ``EnvironmentRef`` | constructor arguments (``document``, ``environment``) |
| ``EnvironmentParameterValues`` | JSON text, through ``from_json_str`` |
| ``EnvironmentStatus``, ``EnvironmentScope``, ``HostRequirementKind`` | variant name |
| ``DecodeValidationError``, ``ModelValidationError``, ``UnsupportedSchema`` | standard exception pickle, under their canonical ``openjd.model._v1`` module path |

``SpecificationRevision`` and ``TemplateSpecificationVersion`` are Rust
pyclass enums whose canonical home is ``openjd._openjd_rs``; they are
re-exported from ``openjd.model._v1`` (identity-preserving — there is
exactly one class in each case). Pickled instances round-trip through
the variant name via the module-level ``_reconstruct_enum`` helper.

The decoded model containers (``JobTemplate``, ``EnvironmentTemplate``,
``Job``, ``Step``, etc.), the ENV_PARAMS job-side records
(``StepEnvironmentStatuses``, ``StepEnvironmentStatus``,
``SupersedingEnvironment``, ``OptionalEntryNotFound``,
``DiscardedHostRequirement``, ``SubmissionWarning``,
``AttachedEnvironmentTemplate``), and the live ``StepParameterSpaceIterator`` /
``StepDependencyGraph`` types are **not pickleable**, and there are no
plans to add pickle support to them. The intended round-trip path for a
decoded template is to keep the source document around (or its parsed
``dict``) and re-decode it on the other side; the decoded model object
is not designed to act as a wire format.

If a specific sub-model needs to cross a process boundary or be cached
to disk, the recommendation is to pickle (or otherwise serialise) the
inputs that produced it — the template ``dict`` and the
``job_parameter_values`` for ``Job``, etc. — rather than the model
itself. Targeted helpers will be considered case-by-case if a concrete
serialisation need arises that cannot be met by re-decoding.


## Bindings-internal helpers

The following functions are exposed by the underlying Rust extension
module ``openjd._openjd_rs`` but are **not** re-exported through the
``openjd.model._v1`` wrapper. They exist to support the openjd-sessions
runtime and the Deadline Cloud worker agent's wire-protocol decode
path; ordinary template/job consumers should not need them. They are
"subject to change" — signatures and semantics may evolve as the
runtime layer matures.

### `_openjd_rs.create_environment`

Convert a template-time ``EnvironmentTemplate`` into a job-time
``Environment``. Used by the sessions runtime when a session attaches
an externally-defined environment (queue environment, host
environment) to the job it's about to run.

```python
from openjd._openjd_rs import create_environment

env = create_environment(env_template)  # template-time → job-time
env = create_environment(env_template, job_parameter_values=values)
```

Without `job_parameter_values`, the `Environment`'s `resolved_symtab` is
empty, so it suits only an Environment that reads no job-scope symbol: a
`Session` takes the Environment's full symbol table and builds no `Param.*` or
`RawParam.*` from its own job parameter values. With them (the `dict`
`preprocess_job_parameters` returns, or any form
`Session(job_parameter_values=...)` takes), it gets the filtered symbol table that
`create_job` gives a Job Environment and `openjd run` gives an Environment
Template. A wrap hook (RFC 0008) reads its own `Param.*` from that symbol table
too.

Each value other than PATH and LIST[PATH] is converted to its declared type,
as job creation does, so `{"type": "INT", "value":
"05"}` is the int `5`. A value that does not convert raises `ValueError`
(`Failed to coerce parameter 'Param.N': ...`). PATH and LIST[PATH] values are
left out of the table's `Param.*`, as openjd-model does, and the Session maps
them from its own job parameter values when the Environment is entered. For
every other parameter the table replaces the session's values, so each
parameter the template declares needs a value, and `ValueError` names the
missing ones (`Values missing for required job parameters: A, D`), as
`preprocess_job_parameters` does. A parameter with a default is not filled
in: pass the `dict` `preprocess_job_parameters` returns, which has the
defaults. Give the Session the same values. With different ones, a PATH
parameter's `Param.*` comes from the Session and its `RawParam.*` from the
table.

### `_openjd_rs.deserialize_step`

Reconstruct a job-side ``Step`` from the wire-protocol dict shape
that the Deadline Cloud service's ``GetStepDetails`` /
``BatchGetJobEntity`` API returns in the ``template`` field. The
payload is a serialised ``openjd_model::job::Step`` (i.e. a
*resolved* step, not a template-time ``StepTemplate``).

```python
from openjd._openjd_rs import deserialize_step

step = deserialize_step(step_dict_from_service)
session.run_task(
    step_script=step.script,
    resolved_symtab=step.resolved_symtab,
    task_parameter_values=...,
)
```

The Step, and each of its `stepEnvironments`, must carry `resolvedSymTab` as
a JSON array of symbol table entries, as job creation writes it: a payload
where it is missing, `null` or not an array raises `ValueError`, naming the
field (``failed to deserialize Step: missing field `resolvedSymTab` at line 1
column ...``).
A caller whose payload carries the symbol table apart from the Step, or its
Environments as separate entities, adds `resolvedSymTab` to each dict before
the call. The ENV_PARAMS fields (`environmentStatuses`, `environmentParameters`,
`discardedHostRequirements`) are optional and read as written: they are not
checked against a Job (see `Job.entered_job_environments`).
