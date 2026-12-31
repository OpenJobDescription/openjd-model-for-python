## 0.16.0 (2026-12-31)

### BREAKING CHANGES
* CallerLimits no longer takes or has accept_unreleased_env_params; passing it raises TypeError. create_job with environment_templates now attaches them to the Job, so Job.job_environments includes the attached Environments, first. openjd.model._v1 is not part of the package's public interface (its name starts with an underscore), so no deprecated alias is kept. ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* openjd.model._v1's Session.enter_environment no longer takes parameters, and Session.environment_parameters is removed. Pass step.environment_parameters_for(...).environment_symbol_table(base=env.resolved_symtab) as resolved_symtab instead. ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* Session.enter_environment and Session.run_task require resolved_symtab, EnvironmentParameterValues.environment_symbol_table requires base, and Step.resolved_symtab and Environment.resolved_symtab are never None. deserialize_step needs resolvedSymTab on the Step and on each Step Environment. ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* beyond ENV_PARAMS, two changes from these crates reach callers whose templates don't use it. merge_job_parameter_definitions names an Environment Template's definition EnvironmentTemplate[i] (or its label) in source and in conflict messages, where it gave "EnvironmentTemplate '<name>'". openjd.expr charges regexes by their estimated cost: every regex function needs memory for one compiled entry (at least 1 MiB), so one under a smaller memory_limit now fails, and operation counts rise (re_search('a' * 500, r'b') is 78 operations, was 7). ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* v1 Session.enter_environment and Session.run_task require resolved_symtab, and run_task raises SessionError when it has an Env.Param.* or Env.RawParam.* entry. A Step's Environment parameter values travel in the Environment's symbol table as Env.RawParam.<name> and Env.Param.<name>, written by EnvironmentParameterValues.environment_symbol_table(base=...). ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))

### Features
* support ENV_PARAMS in the Rust-backed v1 bindings (#406) ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* support ENV_PARAMS in the Rust-backed v1 bindings ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* take ENV_PARAMS values in the Session's symbol table ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* require the symbol table to enter an Environment or run a Task ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* refuse Env.* entries in a Task's symbol table ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* take Job.entered_job_environments' step by keyword ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))

### Bug Fixes
* address the second review of the ENV_PARAMS binding fixes ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* match Document's variants by name, and document how the lookups compare documents ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* address the audit of the ENV_PARAMS symbol-table bindings ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* address the audit of the run_task refusal ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* address audit round 1 findings ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* address audit round 2 findings ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* address audit round 3 findings ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* address audit round 4 findings ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* address audit round 5 findings ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* address audit round 1 findings ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* address audit round 2 findings ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* address audit round 3 findings ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* address audit round 4 findings ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* address audit round 5 findings ([`c4ee2b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c4ee2b80a6da8c7f15ca92753ef49f349d89a49d))
* Render BREAKING CHANGES in the changelog from every commit's breaking_descriptions ([`46bb1cb`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/46bb1cbad2db79fb29106354785f4b440929e7f0))


## 0.15.0 (2026-12-03)


### BREAKING CHANGES
* Python 3.10 or later is required (#389) ([`2d8246e`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/2d8246e179deec0031c1374ef6f6aaffe370e02b))
* A path mapping rule whose source path is not absolute raises `ValueError` when applied (`SessionError` in a `Session`), and a path longer than 32,768 bytes matches no rule (#390) ([`32fbcb2`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/32fbcb259d3ed0ca4fccf49c54c8f50ab2998d5b))
* `Session.enter_environment`, `exit_environment`, `run_task` and `run_subprocess` raise `SessionError` for a call the crate refuses, instead of returning (#390) ([`5e56e0e`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/5e56e0ecf1c3cb4b975e57331a9056d542365a23))
* v1 refuses a subscript of an unresolved path, int, float or bool, a number or boolean in a format-string field, and an empty description (#397) ([`e158e1f`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/e158e1fb8549a8b96dec0e8f72be743a447ee958))
* v0 refuses a host-context function such as `apply_path_mapping` in a TEMPLATE-scope let binding (#397) ([`3c127cd`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/3c127cd9e1774c2743356a3ff57083af1aeef49e))
* `round(x, n)` returns an `int` for `n <= 0` (#397) ([`e158e1f`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/e158e1fb8549a8b96dec0e8f72be743a447ee958))

### Features
* Bump the openjd-rs crates: openjd-expr 0.18.1, openjd-model 0.18.0, openjd-sessions 0.12.1 (#390, #397) ([`5c14183`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/5c14183d1193f3ba88c4ea8aab4e35f31c4b84af))
* `create_environment` takes an optional `job_parameter_values`, so a wrap hook in an Environment Template can read its own parameters (#397) ([`376d71f`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/376d71f182d3302a5c0f6efc5f6f7e8f0060534f))

### Bug Fixes
* Cancel straight after an action starts (#390) ([`5a87f2b`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/5a87f2b74683eebd2c0ec53dda59190b95126c08))
* Pickle parameter definitions (#397) ([`8b7a4e8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/8b7a4e826812bb6f01bd68521550c8069cbf72de))
* Check a v0 TEMPLATE-scope expression that reads a let name (#397) ([`bc2a8eb`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/bc2a8eb5ad1727e2edc59ef5d088bf7fedfc6af1))
* forward Rust session log tags to Python log records (#384) ([`ae39080`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/ae39080ebfd071a8cd12f2ec80f3898459523a74))
* update tokio to 1.53.3 for RUSTSEC-2026-0386 (#389) ([`2d8246e`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/2d8246e179deec0031c1374ef6f6aaffe370e02b))


## 0.14.0 (2026-10-15)


### BREAKING CHANGES
* `create_job` raises `ModelValidationError` instead of `ExpressionError` for a let-binding failure, some templates that decoded before are now rejected (`and`/`or` after an unresolved operand, nested lists with mismatched element types, parameter-dependent invalid timeouts), and building from source needs Rust 1.97 (#378) ([`d9322c9`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/d9322c91c90e40d27d0c3bbee0af531e83a67a7b))

### Features
* Bump the openjd-rs crates to the openjd-model 0.13.0 release: openjd-expr 0.12.0, openjd-model 0.13.0, openjd-sessions 0.8.1 (#378) ([`d9322c9`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/d9322c91c90e40d27d0c3bbee0af531e83a67a7b))

### Bug Fixes
* Type field-annotation walkers' model as Any for pydantic 2.14 (#378) ([`d9322c9`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/d9322c91c90e40d27d0c3bbee0af531e83a67a7b))


## 0.13.0 (2026-10-05)


### Features
* Bump openjd-* Rust crates to the openjd-model 0.11.0 release (#375) ([`32fed4b`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/32fed4bfca1e6f057f70da0841fe5534a7e97219))
* Bump openjd-* Rust crates to the openjd-model 0.11.0 release ([`32fed4b`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/32fed4bfca1e6f057f70da0841fe5534a7e97219))



## 0.12.0 (2026-09-28)


### BREAKING CHANGES
* `TemplateAmountRequirement.name` and `TemplateAttributeRequirement.name` in `openjd.model._v1.template` are an `openjd.expr.FormatString` instead of a `str`; read the template text with `.raw()` and construct with `FormatString(...)` (#373) ([`a2b63c1`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/a2b63c1bd65fba4e3a1724addfba726c0bf0f4eb))

### Features
* Bump the openjd-rs crates for their latest fixes: openjd-expr 0.10.0, openjd-model 0.10.0, openjd-sessions 0.7.1 (#373) ([`a2b63c1`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/a2b63c1bd65fba4e3a1724addfba726c0bf0f4eb))
* Allow format strings in host requirement capability names, with the capability-name constraints checked on the resolved name at job creation (openjd-rs#409)

### Bug Fixes
* Report every evaluation error at job creation instead of silently skipping it, so a value-dependent failure such as `{{ 10 // Param.N }}` with `N = 0` fails `create_job` rather than every session that runs the task (openjd-rs#407)
* resolve parameter type names case-insensitively in reference validation (#372) ([`ff0c08c`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/ff0c08cbb3be578085b0ab7015bfecd92ff8157b))
* check resolved host requirement capability names at job creation ([`4d7f9b4`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/4d7f9b4710865e5dc0e844180f6a8ea41024a22c))


## 0.11.14 (2026-09-18)


### Bug Fixes
* Bump the openjd-rs crates for their latest fixes: openjd-expr 0.9.0, openjd-model 0.9.0, openjd-sessions 0.7.0 (#369) ([`39b338e`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/39b338ed961419383613531ec9b8b25c0233aff3))
* apply the template extensions in the job parameter merge (#368) ([`8959e09`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/8959e093319a5b2602584b4eae8e02f5e948059d))
* Allow underscores in a combination expression (#367) ([`f6bf876`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/f6bf876bf6501e44260d532442df9b4717f5c726))


## 0.11.13 (2026-09-16)


### Features
* Expose `FormatString.segment_count` and `FormatString.literal_segments` on `openjd.expr.FormatString` (#365)

### Bug Fixes
* Bump the openjd-rs crates for their latest fixes: openjd-expr 0.8.0, openjd-model 0.8.0, openjd-sessions 0.6.0 (#365) ([`1d0cc51`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/1d0cc512c08f36198d698cb56f371f4ad420fe2f))
* Type-check an `in`/`not in` item against the list's element type, so `'a' in [1, 2]` raises rather than returning False (openjd-rs#396)
* Check resolved-value constraints at template validation, so an over-long interpolated job name or an undeclared parameter in a `chunks` `defaultTaskCount` is rejected at decode (openjd-rs#383)
* Accept a single-valued `allOf` of one literal and one whole-field expression, and re-check the resolved count at job creation (openjd-rs#397)
* Render a NONCONTIGUOUS chunk range as an explicit list to match the v0 reference: `[1, 2, 4, 6]` is `1,2,4,6` (openjd-rs#398)
* Accept `preprocess_job_parameters` output as its own input for a `LIST[PATH]` parameter defaulting to `[]` (openjd-rs#384)
* Reject an embedded filename of `.` or `..`, or one containing a null byte, at template validation (openjd-rs#359)


## 0.11.12 (2026-09-14)



### Bug Fixes
* **deps**: Accept a stepEnvironment name reused across steps on the v1 path (#363) ([`d8174e3`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/d8174e3c3c13346627e1ed43a37e983b21429e29))
* validate instantiated job models with the template's extension context (#362) ([`ebac419`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/ebac4191d0cbabc8747ed004afc92b5ff43e418e))
* **sessions**: Escape strings in the sessions __repr__ output (#361) ([`a3d4f4e`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/a3d4f4e45814520032cc7d3ea8f72260325806db))


## 0.11.11 (2026-09-10)


### Bug Fixes
* Bump the openjd-rs crates for their latest fixes: openjd-expr 0.7.0, openjd-model 0.7.0, openjd-sessions 0.5.7. (#359)


## 0.11.10 (2026-09-09)



### Bug Fixes
* Make task parameter type names case-insensitive under EXPR (#350) ([`546fa3e`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/546fa3e084613b6694406bd0f88103ba8ffb3940))


## 0.11.9 (2026-09-04)


### Bug Fixes
* A `LIST[BOOL]` job parameter now holds real booleans in the created job, so a list item accepts every spelling Template Schemas §2.15 allows for a scalar `BOOL`: the case-insensitive strings `true`/`yes`/`on`/`1` and `false`/`no`/`off`/`0`, and the numbers `0` and `1`. A mixed list such as `["yes", 0, true]` previously failed to validate with `List contains incompatible types`, and a uniform list such as `["yes", "no"]` was accepted as a list of strings and then failed only once a boolean operator touched an element. `["yes", "no"]` now interpolates as `true`/`false`. A decoded template is unchanged and still round-trips the spellings its author wrote. (#352)
* A step's template-scope `let` (Template Schemas §3.6) is resolved once, at job creation, using POSIX path format so a created job does not depend on the host that created it. It is no longer merged into the script's own `let`. The merge left the bindings to be evaluated a second time in the host's format when the session ran, and that second value overwrote the first: on Windows, `startswith(path("/foo/bar"), "/foo")` went from true at job creation to false in the session. This is a breaking change for a consumer that calls `StepTemplate.resolve_syntax_sugar()`: the step's resolved bindings now travel in `create_job_with_symbol_tables(...).step_symbol_tables[step_name]` and must be forwarded to the session that runs the step. A consumer that does not forward them loses step-level bindings silently rather than failing. `openjd-cli` forwards them as of OpenJobDescription/openjd-cli#237. (#341)


## 0.11.8 (2026-09-03)


### Features
* A chunked step parameter space can now be walked at a granularity you choose, instead of only at the chunk size the template declared. Pass `chunks_task_count_override` when constructing `StepParameterSpaceIterator`; it overrides the `defaultTaskCount` of a `CHUNK[INT]` parameter and turns adaptive chunking off. Pass `1` to iterate individual tasks. It is ignored when the space has no chunked parameter, though a non-positive value is still rejected. (#344)

### Bug Fixes
* A float range element keeps the number of decimal places it was written with, so `2.50` in a range list renders as `2.50` rather than `2.5`. Redundant leading zeros are still dropped, and a signed zero renders as the author wrote it. This is the scale-preserving behavior required by Template Schemas §7.5. (#345)
* A `let` binding name longer than 512 characters is now rejected instead of accepted, per Template Schemas §3.6.1. The error names the offending binding with a 32-character prefix and its true length, so it is diagnosable when a template declares many bindings. (#348)


## 0.11.7 (2026-09-01)



### Bug Fixes
* Bound floatstring range element expansion by the field's char cap ([`e7a17b3`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/e7a17b34f261aee0bad6cbfd56e412318ae34935))
* Render floatstring range elements exactly and in plain notation ([`d6d5540`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/d6d554031ec0419b8b7c89573d6f102dfaaa5d93))
* Normalize intstring/floatstring task parameter range elements ([`f5da1b0`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/f5da1b02b4910f38f0b9b9ada87f0c97e15710ca))


## 0.11.6 (2026-08-25)



### Bug Fixes
* Allow an environment to define only onExit ([`5b9c661`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/5b9c661f78e08c066d416b36b005f6c88d5119a4))


## 0.11.5 (2026-08-24)



### Bug Fixes
* bump openjd-rs crate deps to 0.4.0/0.5.2/0.5.2 ([`7222ce3`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/7222ce3d71cd0b84198c6537be419e9329e2d1dd))


## 0.11.4 (2026-08-19)


### Features
* return resolved symbol tables from create_job ([`4d3a732`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/4d3a7320ec08b057d690f14d0d877e132026bae4))
* add SerializedSymbolTable JSON accessors ([`69d996d`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/69d996da52a6330c37b8c227b46c7677b4105893))



## 0.11.3 (2026-08-14)



### Bug Fixes
* bump openjd-rs crate deps to 0.3.0/0.5.0/0.5.0 (#329) ([`60dc6a6`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/60dc6a6a576f8611f954de9b65b951fbc92e4d56))
* do not cap <IntRangeExpr> expansion at the list-form limit ([`3fc3da4`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/3fc3da43da9d8c52c7989e25f787437e2ce6378b))


## 0.11.2 (2026-08-04)



### Bug Fixes
* map WRAP_ACTIONS in the ModelExtension binding (#322) ([`2384490`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/23844909e58b8e878bd02fcaf23ed90b95a35407))


## 0.11.1 (2026-07-24)


### Features
* EXPR and WRAP_ACTIONS v0 model parity via Rust bindings (#318) ([`a2cc32f`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/a2cc32f02853e9b90662a12ca09a5eb7b46431b4))
* enable Claude PR review (#280) ([`9d8f7b8`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/9d8f7b865d254c5174eb3bd490eafb35683e04c1))



## 0.11.0 (2026-07-09)


### Features
* bump openjd crates for EXPR and WRAP_ACTIONS extension support (#306) ([`9995c45`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/9995c453c693e292b9cc8e61e7a8b3cc3fce1d7f))
* Implement WRAP_ACTIONS with EXPR binding to RS (#285) ([`8eae8ae`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/8eae8ae133fe0fd80d616ee698770c137c824cbc))

### Bug Fixes
* resolve recommendations #1-#4 from model-bindings quality report ([`8f1f9f1`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/8f1f9f1c3f5d9d148d4c7398014dd142835e784e))


## 0.10.1 (2026-06-25)

_There are no new changes introduced in this release, it is identical to 0.10.0. This release was made to publish all release artifacts on PyPI and the GitHub releases page that were missed in the 0.10.0 release due to a new build and release process._


## 0.10.0 (2026-06-23)


### Features

* An experimental rust-based implementation of the OpenJD model and expression language are now available as opt-in features, delivering significant performance improvements for template parsing, expression evaluation, and job creation. Consumers can opt into the Rust implementation by importing from `openjd.model._v1` or `openjd.expr` directly, with the `_v1` prefix indicating these APIs are experimental and may evolve. ([`3d853e5`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/3d853e542dbee4e4c707044fc145dad8bcd138b4))
  - `openjd.expr` — New expression language, with `evaluate_expression`, `parse_expression`, path mapping (`PathFormat`, `PathMappingRule`), range expressions, symbol tables, and typed error hierarchy.
  - `openjd.model._v1` — Rust-backed template decoding (`decode_job_template`), job creation (`create_job`), capability validation, and all template/job types.

### Bug Fixes

* make userInterface control field optional for all parameter types ([#278](https://github.com/OpenJobDescription/openjd-model-for-python/pull/278)) ([`5e10e2c`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/5e10e2c036d79bd5a0548600055d33107c0eaa04))
* require attribute and amount names to be unique ([#265](https://github.com/OpenJobDescription/openjd-model-for-python/pull/265)) ([`c5ba60e`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c5ba60e8c85abf1f0c1226df96830c042d5beff5))
* reject control characters in job names ([#263](https://github.com/OpenJobDescription/openjd-model-for-python/pull/263)) ([`0d428c4`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/0d428c4febde028ba49793e75ead12a398205f8d))


## 0.9.1 (2026-02-20)



### Bug Fixes
* reject path separators in embedded filenames (#264) ([`d2ff7e0`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/d2ff7e0967b95dd38522332ad7cbfbf1a49ffe96))
* allow minLength of 0 for strings and paths (#262) ([`96651fa`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/96651fa9eec05d0fa222f0e5bf8b394cd0b2ca34))
* run extensions field validator even when template omits extensions field ([`4c2c253`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/4c2c2535f3202a64adce32028453362ea7afc0d9))


## 0.9.0 (2026-02-02)

### BREAKING CHANGES
* The types of some model class fields are extended from `Optional[int]` to `Optional[int | FormatString]`, so downstream code
  that relies on those types can fail type checking.

### Features
* Implement [FEATURE_BUNDLE_1 RFC 0004](https://github.com/OpenJobDescription/openjd-specifications/blob/mainline/rfcs/0004-enhanced-limits-and-capabilities.md), increasing limits
  for job parameter counts and name lengths, enabling format strings in integer properties, providing control over embedded file line endings, and adding syntax sugar
  to simplify templates that run simple scripts with common interpreters ([`86f79ee`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/86f79ee823ff15f4385b59d3e7b5224241963d50))



## 0.8.7 (2025-12-29)



### Bug Fixes
* fix crash on invalid discriminator in Optional discriminated unions (#256) ([`13e1c79`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/13e1c793f115644fc8df7534b1d6be44724cab99))


## 0.8.6 (2025-12-15)



### Bug Fixes
* handle None value for environment field in EnvironmentTemplate ([`41b2494`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/41b2494d186d7d3c7d5b4d4e67ccd6e0e2a1809e))


## 0.8.5 (2025-10-27)



### Bug Fixes
* Running in Python 3.14 produces a pydantic.v1 warning message. ([`3e9086e`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/3e9086eb6964e893920487d1ad6acd0a53bd88c0))


## 0.8.4 (2025-09-12)



### Bug Fixes
* improve error reporting when allowedValues is set to None (#184) ([`3b9c703`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/3b9c7036654ad724e806d5404701fea7990cc06f))

## 0.8.3 (2025-08-18)


### Features
* Attempting to load use CSafeLoader for faster YAML parsing where available. CSafeLoader can offer 9->11x performance improvements in some cases while still performing the safe loading methods of safe_load (#219) ([`37d3a65`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/37d3a65fe0cfe27473586005f5a22cfc109f891d))

## 0.8.2 (2025-07-08)



### Bug Fixes
* Adding a TypeAdapter cache to fix a performance regression with larger templates. ([`b62a4f1`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/b62a4f133b33bbea13da2f9dbb97e33441ffe8ca))

## 0.8.1 (2025-06-30)


### Features
* Exposing ExtensionName publicy (#200) ([`0a0cb4a`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/0a0cb4acc6d8d70f5419c4f9b49c1a1b56b01b60))

### Bug Fixes
* sdist failed to install (#198) ([`ed30b7f`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/ed30b7f38c8828a6d33969196dc8db7a74894d09))
* EnvironmentActions type was not validated properly (#197) ([`ae69150`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/ae691502f547bd845001c5f10e32175f386cbe96))

## 0.8.0 (2025-05-22)

### BREAKING CHANGES
* Creation of a DynamicConstrainedStr or FormatString now requires a model parsing context, including the Open Job Description revision and any extensions that are enabled. ([`2a8db9d`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/2a8db9d7064715079b3f7160988787c90fa93f0e))
* instantiate_model no longer accepts optional loc and within_field arguments. ([`2a8db9d`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/2a8db9d7064715079b3f7160988787c90fa93f0e))

### Features
* Added extension definition, REDACTED_ENV_VARS, for RFC-0003: Redacted Environment Variables ([`460656a`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/460656aa06d5f9e16b64a8b67f705bc80bdd31dc))


## 0.7.0 (2025-03-03)

### BREAKING CHANGES
* The IntRangeExpr class now normalizes the steps of individual range components like "3-1:-2" to be positive like "1-3:2".

### Features
* Implement 'in' operator and chunksize overide for StepParameterSpaceIterator ([`b33c6cf`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/b33c6cf00422ac8b22b94a7373631cd9f4ae42db))


## 0.6.0 (2025-02-25)

### BREAKING CHANGES

* This release includes a few small changes to the public contract of `IntRangeExpr` and the `StepParameterSpaceIterator`. Review the changes to see if this affects your usage ([`9253018`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/925301888ea997a7f4a0d4aae6638ed49b12a800)).
* Model classes migrated from Pydantic V1 to Pydantic V2, which is not backwards compatible. If you depend on Pydantic V1 APIs, consult this [guide](https://docs.pydantic.dev/latest/migration/) to migrate usage to Pydantic V2.([`0753a1b`](https://github.com/OpenJobDescription/openjd-model-for-python/pull/164/commits/0753a1bfe2ee2306f12af8b914a61116c81c5d4d)).

### Features
* Implement step parameter space iteration for chunks ([`9253018`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/925301888ea997a7f4a0d4aae6638ed49b12a800))
* Implement the task chunking RFC 0001 ([`c51683e`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c51683e5196af68e691a5847c4c55f10490282ad))
* Implement the extensions RFC 0002 ([`cd0e289`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/cd0e2892174b0fbff46e0c7a220f6a3815a973e6))

## 0.5.1 (2024-11-08)




## 0.5.0 (2024-11-05)

### BREAKING CHANGES
* compatibility with pydantic v2 (#148) ([`c359496`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c359496b6485da9cf2793eb9105fe5012e0292cb))


### Bug Fixes
* format string errors no longer embed the entire format string (#135) ([`5872f7c`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/5872f7c6b301fc8f2bcc76412d7964fcf970fca3))

## 0.4.4 (2024-06-24)


### Features
* add merge_job_parameter_definitions to public api (#126) ([`c2c4fae`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c2c4fae39494313a2eb67fd6cb5d2080f2b14b94))


## 0.4.3 (2024-06-11)



### Bug Fixes
* fix lint, Break up long regex over multiple lines (#116) ([`3801c80`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/3801c8034956112954c6f76a6cedf49e6d5a7f31))

## 0.4.2 (2024-03-27)


### Features
* add validation that associative op&#39;s args are equal length (#96) ([`5d3c9bb`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/5d3c9bbd8c9b2e2c1dbc259bbd01f581edf28455))


## 0.4.1 (2024-02-26)



### Bug Fixes
* correct the bad &#39;\Z&#39; escape sequence in a regex (#79) ([`a1cf4b0`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/a1cf4b00f8615592703a90433ef2fc019b421817))
* update homepage url (#76) ([`f33810b`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/f33810bd735844d5539f16670302093682cbf5fa))

## 0.4.0 (2024-02-13)

### BREAKING CHANGES
* public release (#69) ([`14af439`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/14af43964756718dfa1690562adf79d678a3627d))



## 0.3.1 (2024-02-12)



### Bug Fixes
* no longer shortcircuit validation if there are parameter reference errors (#71) ([`d554bfd`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/d554bfd7a5b23ee04ff80b98dd7c1a1cbcfb5590))

## 0.3.0 (2024-02-08)

### BREAKING CHANGES
* redefine model versioning enums (#44) ([`c90352f`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c90352f43e155216cba564872148349066e3b356))

### Features
* suggest template variables when symbol is unknown (#48) ([`435971a`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/435971ac240c5fedf1c24310e9a3f50d487abaf6))
* Extend IntRangeExpression and make it an external interface ([`df7071c`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/df7071c4f81abc579d020ad5ed56a70b4a9d51b1))
* Add topo_sorted() function to the StepDependencyGraph ([`9a49c41`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/9a49c417336b34670e95834630dfbf07956909c7))

### Bug Fixes
* improve validation errors when parameter defs have errors (#47) ([`6ba9a72`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/6ba9a724b35c5cc4bab68a5d2e6f6e69fa3ed85a))
* Support iterating zero-dimensional step parameter spaces ([`c891ee1`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c891ee1d3feed627b707bc42a2628010e61e634c))

## 0.2.0 (2024-01-18)

### BREAKING CHANGES
* Add PATH parameter handling logic to preprocess_job_parameters() (#39) ([`9d8d08c`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/9d8d08c44facc50d68b718c89cb6123b36605345))

### Features
* adds merge_job_parameter_definitions() (#32) ([`ad944eb`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/ad944eb906abd4b6f2ca7f8a12b68f51653eda55))
* adds model_to_object() function (#34) ([`c6d7752`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/c6d7752357a0fb93ea073612c33474d84d37d6c8))
* implement semantics for merging a job parameter&#39;s definitions (#30) ([`9c43b24`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/9c43b241049c16896c1c3bebd30963e62f7f3987))
* add model for EnvironmentTemplate to 2023-09 (#20) ([`454f4f2`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/454f4f25705657a6fd0e65a57f27968ea005cd1b))

### Bug Fixes
* incorrect type for default in JobIntParameterDefinition (#36) ([`cc249b9`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/cc249b90cb743b9ed44daffd74a29e4805c01cee))
* crash when missing hostRequirement name (#35) ([`47a3e60`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/47a3e60d5f51ddfe283a47a5a43f15dc8a4f5587))

## 0.1.2 (2023-10-27)




## 0.1.1 (2023-09-15)

### BREAKING CHANGES
* remove ValidationError and FormatString.validate ([`a145a1b`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/a145a1ba018a3868229f183be8ba38927f6eab0a))

### Features
* improve validation error messaging (#13) ([`bc3497f`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/bc3497f9ff2fb1cbf50e686e05f290092b2cda9d))

### Bug Fixes
* make typed union disciminators function correctly ([`55982f3`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/55982f393e6e12c5b5f78f0ec1f59ce797d29770))

## 0.1.0 (2023-09-12)

### BREAKING CHANGES
* Import from internal repository (#1) ([`cb887a1`](https://github.com/OpenJobDescription/openjd-model-for-python/commit/cb887a16e27352959e2070182c58f3c0610b13fe))



