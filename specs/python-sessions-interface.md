# Python Sessions Interface — Rust Bindings Plan

Replace the Python `openjd-sessions-for-python` implementation with bindings
to the Rust `openjd-sessions` crate, exposed through the existing
`openjd._openjd_rs` native extension in `openjd-model-for-python`.

## Architecture

```
openjd-model-for-python (Rust extension)
  └── openjd._openjd_rs          ← single .so, already ships expr + model
        ├── expr bindings         ← done
        ├── model bindings        ← done
        └── sessions bindings     ← new: wraps openjd-sessions crate

openjd-sessions-for-python (Python)
  └── openjd.sessions
        └── imports from openjd._openjd_rs (via openjd.model / openjd.expr)
```

Sessions is a dependency of model, so it can import from `openjd._openjd_rs`.
The Rust sessions crate depends on `openjd-expr` and `openjd-model`, which
are already linked into the extension.

## Rust Sessions Crate API

The `openjd-sessions` crate provides:

| Rust type | Description |
|---|---|
| `Session` | Core state machine: enter/exit environments, run tasks, cancel, cleanup |
| `SessionConfig` | Configuration for creating a session |
| `SessionState` | Enum: Ready, Running, Canceling, ReadyEnding, Ended |
| `ActionState` | Enum: Running, Success, Failed, Canceled, Timeout |
| `ActionStatus` | Progress/status/fail message/exit code for current action |
| `ActionResult` | Final result of an action (state, exit code, stdout, stderr) |
| `ActionMessage` | Parsed openjd stdout messages (progress, env, status, fail) |
| `SessionError` | Error enum for all session operations |
| `ScriptRunnerState` | Enum: Ready, Running, Canceling, Canceled, Timeout, Failed, Success |
| `CancelMethod` | Enum: Terminate, NotifyThenTerminate |
| `EmbeddedFiles` | File materialization with scope (Step/Env) |
| `SessionUser` trait | Cross-user execution (PosixSessionUser, WindowsSessionUser) |
| `SubprocessResult` | Exit state + code + stdout from a subprocess |

Key methods on `Session`:
- `with_config(SessionConfig)` — constructor
- `enter_environment(env, resolved_symtab, identifier, os_env_vars)` — async
- `enter_environment_with_output(...)` — the same, also returning the action's stdout;
  not bound: the binding's `enter_environment` returns once the action is running, and
  output reaches Python through `logging` and `action_status`, so it covers both
- `exit_environment(identifier, resolved_symtab, keep_running, os_env_vars)` — async
- `run_task(step_name, script, task_params, resolved_symtab, os_env_vars)` — async
- `run_subprocess(command, args, timeout, os_env_vars, ...)` — async
- `cancel_action(time_limit, mark_failed)`
- `cleanup()`
- `build_symbol_table(task_params, base)` — symbol table construction
- `evaluate_env_vars(extra)` — cumulative env var evaluation
- Properties: `session_id`, `state`, `working_directory`, `files_directory`, `action_status`

## Python Interface

### Enums (from Rust)

```python
class SessionState:
    READY = ...
    RUNNING = ...
    CANCELING = ...
    READY_ENDING = ...
    ENDED = ...

class ActionState:
    RUNNING = ...
    SUCCESS = ...
    FAILED = ...
    CANCELED = ...
    TIMEOUT = ...
```

### Types (from Rust)

```python
class ActionStatus:
    state: ActionState
    progress: Optional[float]
    status_message: Optional[str]
    fail_message: Optional[str]
    exit_code: Optional[int]

class ActionResult:
    state: ActionState
    exit_code: Optional[int]
    stdout: str
```

### Session class (wraps Rust Session)

```python
class Session:
    def __init__(
        self,
        *,
        session_id: str,
        job_parameter_values: dict[str, ParameterValue],
        path_mapping_rules: Optional[list[PathMappingRule]] = None,
        retain_working_dir: bool = False,
        os_env_vars: Optional[dict[str, str]] = None,
        session_root_directory: Optional[Path] = None,
        user: Optional[SessionUser] = None,
        profile: Optional[ModelProfile] = None,
        caller_limits: Optional[CallerLimits] = None,
    ): ...

    # Properties
    session_id: str
    state: SessionState
    working_directory: Path
    files_directory: Path
    action_status: Optional[ActionStatus]
    environments_entered: list[str]

    def extend_path_mapping_rules(self, additional: list[PathMappingRule]) -> None: ...

    # Environment lifecycle (non-blocking — returns once the action is running)
    def enter_environment(
        self,
        *,
        environment: Environment,
        resolved_symtab: SerializedSymbolTable,
        identifier: Optional[str] = None,
        os_env_vars: Optional[dict[str, str]] = None,
    ) -> str: ...

    def exit_environment(
        self,
        *,
        identifier: str,
        resolved_symtab: Optional[SerializedSymbolTable] = None,
        keep_session_running: bool = True,
        os_env_vars: Optional[dict[str, str]] = None,
    ) -> None: ...

    # Task execution (non-blocking — returns once the action is running)
    def run_task(
        self,
        *,
        step_script: StepScript,
        resolved_symtab: SerializedSymbolTable,
        step_name: Optional[str] = None,
        task_parameter_values: Optional[dict] = None,
        os_env_vars: Optional[dict[str, str]] = None,
    ) -> None: ...

    # Subprocess execution (non-blocking — returns once it is running)
    def run_subprocess(
        self,
        *,
        command: str,
        args: Optional[list[str]] = None,
        timeout: Optional[float] = None,
        os_env_vars: Optional[dict[str, str]] = None,
        use_session_env_vars: bool = True,
        log_banner_message: Optional[str] = None,
    ) -> None: ...

    # Control
    def cancel_action(
        self,
        time_limit: Optional[float] = None,
        mark_action_failed: Optional[bool] = None,
    ) -> None: ...

    def clear_ending_only(self) -> None: ...

    def cleanup(self) -> None: ...
```

`caller_limits` takes the same
[`CallerLimits`](./python-model-interface.md#modelprofile--modelextension--specificationrevision--callerlimits--validationcontext)
a submitting service passes to `decode_job_template` and `create_job`.
The session applies its run-time half — the resolved-value caps and the
per-expression evaluation budgets — to the values it resolves, and
ignores the fields with no run-time meaning. This is the enforcement
boundary for those caps: a worker can run a job that never passed
through the validating process, so a session that is given no limits
enforces nothing beyond the spec.

`path_mapping_rules`, and the rules given to
`extend_path_mapping_rules`, must each have an absolute POSIX or
WINDOWS `source_path`, and no `source_path` or `destination_path`
longer than 32,768 bytes (How Jobs Are Run, "Path Mapping"). A set
with an invalid rule raises `SessionError`, and
`extend_path_mapping_rules` leaves the existing rules unchanged. When
several rules match a path, the one whose source path has the most
names applies, wherever it is in the list, and a WINDOWS rule applies
over a POSIX rule with the same number of names. Between rules for the
same location the last one applies, so a rule added by
`extend_path_mapping_rules` replaces an existing rule for its location.
Rules match paths component by component, as described for
`HostContext.with_rules` in
[python-expr-interface.md](./python-expr-interface.md). A PATH or
LIST[PATH] value longer than 32,768 bytes is an error when the session
resolves it.

`working_directory` is a directory under the session root whose name
is 8 random characters from `[a-z0-9_]`, with no part of the session
ID in it, as the pure-Python reference names it.

A call the openjd-sessions crate refuses raises `SessionError` with the
crate's message, as the Rust method returns `Err`, and changes nothing:
the state, `action_status` (still the previous action's) and
`environments_entered` stay as they were. The crate refuses `run_task`,
`enter_environment` and `run_subprocess` unless the session is `READY`,
`exit_environment` unless it is `READY` or `READY_ENDING`,
`cancel_action` unless an action is running, an unknown, out-of-order or
duplicate environment identifier, a second environment with wrap hooks,
a `run_task` symbol table with an `Env.Param.*` or `Env.RawParam.*`
entry, and a blank `command` or zero `timeout`. A call made while another
action runs gets the crate's `InvalidState` message, such as `Session
must be in READY state, current: RUNNING`; before, it was
`RuntimeError("An action is already running")`, and `SessionError` is a
`RuntimeError`. A `timeout` or `time_limit` that is negative, NaN or
infinite raises `ValueError`.

Once the crate accepts a call, the method returns when its action is
`RUNNING` (or, for an environment with no script, has ended), and
`action_status` describes that action. A `cancel_action` made as soon as
it returns reaches the action, unless the action has already ended, as
one that fails before its subprocess starts can: then it raises the
crate's `InvalidState`. `cancel_action` uses the action's own cancel
method: a TERMINATE action, or one with no `cancelation`, is killed at
once, and a NOTIFY_THEN_TERMINATE action is notified and killed after
its declared period, capped at `time_limit`, so a zero `time_limit`
terminates at once (openjd-rs#563 in openjd-sessions 0.11.1, #575 in 0.12.0). A
cross-user session sends the grace in whole seconds, truncated, so a
grace under 1 s kills at once without the notify signal. The tests run
same-user only and don't exercise the cross-user part. A second
`cancel_action` while the session is `CANCELING` raises the crate's
`InvalidState`; the pure-Python reference accepts it and shortens the
remaining grace period to at most its `time_limit`, which the crate
can't do. If the action hasn't installed its cancel token yet,
`cancel_action` raises `SessionError("Cannot cancel: the action has not
started yet")`, the binding's own message: at once when called from the
action's own thread (a logging handler), and after 20 s otherwise,
typically because the action thread is blocked on a lock the caller
holds. Every error after acceptance, such as a parameter value that
can't be coerced, is reported on `action_status` and doesn't raise, even
when it arrives before the call returns. The crate documents those as
failing the action rather than refusing the call, and the pure-Python
reference reports them the same way.

The crate runs each action on a background thread, and that thread logs
through Python's `logging` (each record needs the GIL and runs the
handlers). An action method waits for the crate to accept or refuse the
call, and `cancel_action` waits for the action's cancel token, so don't
call either while holding a lock that a logging handler takes on another
thread: the action thread would wait for the lock, and the call for the
action thread. The pure-Python reference logs on the caller's thread, so
it has no such restriction. A fix belongs in the crate: report that it
accepted a call, and install the cancel token, before logging.

An action that ends `FAILED`, `CANCELED` or `TIMEOUT` makes the session
ending-only (`READY_ENDING`): `exit_environment` and `cleanup` still
work, and a successful `exit_environment(keep_session_running=True)`
leaves it `READY_ENDING` (openjd-rs#524). `clear_ending_only()` takes it
back to `READY`, keeping the environments entered and the last action's
status; it raises `SessionError` unless the session is `READY_ENDING`.
When `run_task`, `enter_environment` or `exit_environment` fails before
its subprocess starts, for example because a task parameter value can't be
coerced, the action is `FAILED` with the error's message, as in the
pure-Python reference (openjd-rs#532). An environment whose enter fails
this way still counts as entered, and one whose exit fails this way
counts as exited. When `exit_environment` can't build its symbol table
from `resolved_symtab`, it runs `onExit` with the symbol table the environment
was entered with (openjd-rs#536).

`enter_environment` and `run_task` take the action's full symbol table as a
required `resolved_symtab`. The session builds no `Param.*` or `RawParam.*`
from its job parameter values, except the path-mapped `Param.*` of PATH and
LIST[PATH] parameters, so a symbol the action reads that the symbol table
lacks is undefined. Every Environment from `create_job`, a Job Environment
(`job.job_environments`) or a Step Environment (`step.step_environments`),
carries its own symbol table as `resolved_symtab`, so `Job.Name` and a Step's
`let` values work in its `variables`, `onEnter` and `onExit`; a Task runs with
`step.resolved_symtab`. An `Environment` from `create_environment` without
`job_parameter_values` has an empty one, so it suits only an Environment that
reads no job-scope symbol; build one that does with
`create_environment(env_template, job_parameter_values=...)`, which a wrap hook
that reads its own `Param.*` needs too. `exit_environment` with no
`resolved_symtab` resolves `onExit` against the symbol table the environment
was entered with.

ENV_PARAMS values travel in the symbol table given as `resolved_symtab`:
`Env.RawParam.<name>` for every value and `Env.Param.<name>` for every value
that is not a PATH or LIST[PATH], as
`EnvironmentParameterValues.environment_symbol_table(base=...)` writes it for
`step.environment_parameters_for(document=..., environment=...)`. The session
takes those entries out of the symbol table and binds `Env.RawParam.<name>` as
sent, `Env.Param.<name>` as sent when it is sent, and otherwise
`Env.Param.<name>` as the PATH string, or each LIST[PATH] string, path-mapped
with the session's rules. It binds the values it takes at enter for the
Environment's variables, actions, embedded files and its own wrap hooks, and
nothing else, and keeps them until the Environment is exited, so `onExit` sees
them too and ignores those entries of the exit symbol table. No Environment
parameter value is in a Task's scope, so `run_task` raises `SessionError`
(openjd-sessions 0.14.0, openjd-rs#692)
before the action starts, and the session stays `READY`, when its
`resolved_symtab` has an `Env.Param.*` or `Env.RawParam.*` entry, such as an
Environment's symbol table passed in place of `step.resolved_symtab`. The
message names the first such entry, whole when it has at most 100 characters
and otherwise as its first and last 50 characters with `...` between: `The
symbol table for a Task contains the Environment parameter symbol
'Env.RawParam.Seats'; a Task's symbol table must not contain Env.Param.* or
Env.RawParam.* entries.` The session knows
no Environment parameter's type, so a caller that builds the symbol table
itself must send a PATH or LIST[PATH] value under `Env.RawParam` only, since
under both names it is bound unmapped, and any other value under both, since a
STRING or LIST[STRING] under `Env.RawParam` only is path-mapped. Neither
mistake can be detected.

As openjd-sessions does, the session checks the form of those entries but not
the values against the Environment's parameter definitions. It raises
`SessionError` before anything is recorded, and the Environment is not
entered, when they cannot be bound: for example an `Env.RawParam.Seats` sent
twice (`Environment 'Lic': invalid Environment parameter values:
'Env.RawParam.Seats' appears more than once.`), an `Env.Param.<name>` of type
`path` or `list[path]`, which the session must map itself, or an
`Env.Param.<name>` without its `Env.RawParam.<name>`. It also raises when a
PATH value or LIST[PATH] element is longer than path mapping's 32,768-byte
limit. Without the entries, the session binds no `Env.Param.*`, so an action
that reads one fails with `Undefined variable: 'Env.Param.<name>'`. The
pure-Python `openjd.sessions.Session` has no ENV_PARAMS.

A CHUNK[INT] task value must be a `RangeExpr` or a string in
range-expression form. The session binds `Task.Param.<name>` and
`Task.RawParam.<name>` to that range, written in canonical form except
that a string `<N>-<M>` already in canonical form is kept (`"01-05"` is
`1-5`), so `"6,5"` is `5,6` and `Task.Param.X[1]` and
`max(Task.Param.X)` work. A `RangeExpr` is written as `str(RangeExpr)`, so
`RangeExpr("1-2")` binds `1,2`. Any other value, such as `5`, `[1, 2]` or
`"abc"`, fails the task (openjd-rs#638 in openjd-sessions 0.12.1). A
`TaskParameterValue(type=TaskParameterType.CHUNK_INT, value=...)`, the form the
Deadline Cloud worker agent passes, is bound this way too. The pure-Python
`openjd.sessions.Session` binds the text unchanged, so a caller that runs both
writes a non-canonical chunk, such as `1,3,5` (`1-5:2` here), differently in
each. A
PATH task value given as a path `ExprValue` binds
`Task.RawParam.<name>` as a string. The session builds no `RawParam.<name>`
for a job parameter: it comes from the symbol table, where `create_job`
writes a PATH parameter's as a string. A PATH value must be a
string or a path, and a LIST[PATH] value a list of them or a single path
(which binds `Param.<name>` as a scalar path, a strict xfail in
`test_known_gaps.py`). Any other value that converts to an `ExprValue`
fails the action with `Failed to coerce parameter '<symbol>': Cannot
coerce <type> to path`, except for a PATH task parameter given a list or
`None`, which fails with `Failed to coerce parameter
'Task.RawParam.<name>': Cannot coerce <type> to string`, such as
`list[string]` or `nulltype` (openjd-rs#639 in openjd-sessions 0.12.1).
A Python value that does not convert to an `ExprValue`, such as a
`pathlib.Path`, raises `TypeError` from the call, and no action starts. Before, the action ran with an empty path or the value's text.

White space around a number in an INT or FLOAT job or task parameter
value is ignored, so `" 7 "` is `7` and `" 1.50 "` is `1.50`
(openjd-rs#530). On Windows, `cleanup` retries removing a session
directory that is still in use, for up to about 31 s, with the GIL
released (openjd-rs#485).

### SessionUser (stays in Python, passed to Rust)

The `SessionUser` types involve OS-specific credential validation (sudo
checks, Windows logon tokens) that are better kept in Python for now.
The Rust `SessionUser` trait accepts user/group strings — the Python side
validates credentials and passes the identity through.

```python
class PosixSessionUser:
    user: str
    group: str

class WindowsSessionUser:
    user: str
    password: Optional[str]
```

`WindowsSessionUser` raises `RuntimeError("Could not determine the
process user: ...")` if it can't look up the process user, as the
pure-Python reference's `get_process_user()` raises.

A cross-user `Session` raises when it can't resolve the group of its
`user`, or can't give the session directory that group, and never widens
the directory's mode (openjd-rs#603 in openjd-sessions 0.12.0). The
tests run same-user only and don't exercise this.

### Callback interface

The Python callback `Callable[[str, ActionStatus], None]` is invoked from
Rust via PyO3 when action status changes. The Rust `drive_action` loop
sends `ActionMessage` values through a channel; the binding converts them
to `ActionStatus` and calls the Python callback on the main thread.

## Async Strategy

The Rust sessions crate uses `tokio` async for subprocess I/O. The Python
sessions API is **non-blocking**: `run_task()`, `enter_environment()`, and
`exit_environment()` start a subprocess in a background thread and return
immediately. The caller polls `session.action_status` or receives a callback
when the action completes.

Options:

1. **Spawn tokio task, return immediately** — Match the Python API. Each
   `run_task`/`enter_environment` call spawns a tokio task on a background
   runtime. The Python method returns immediately. The callback fires from
   the tokio runtime when the action completes. The caller polls
   `action_status` or waits for the callback.

2. **Block until complete** — Change the Python API to block. Would break
   existing callers (worker agent, CLI) that rely on non-blocking behavior.

**Decision: Option 1 (non-blocking, matching current Python API).** We
maintain a single `tokio::Runtime` on the `PySession` object. Each action
method spawns a task on that runtime and returns immediately. The runtime
thread drives subprocess I/O and calls the Python callback (acquiring the
GIL) when the action finishes or status changes.

```rust
#[pymethods]
impl PySession {
    fn run_task(&mut self, ...) -> PyResult<()> {
        // Spawn on the session's tokio runtime — returns immediately
        let handle = self.runtime.spawn(async move {
            session.run_task(script, task_params, ...).await
        });
        self.action_handle = Some(handle);
        Ok(())
    }

    #[getter]
    fn action_status(&self) -> Option<PyActionStatus> {
        // Read current status from shared state
    }
}
```

The GIL is released during subprocess execution since the tokio runtime
runs on its own thread.

## Incremental Build Plan

### Phase 1: Enums, errors, and simple types

Add to `rust-bindings/src/sessions/` in the model-for-python extension:

- `SessionState` enum
- `ActionState` enum (replaces Python `ActionState(str, Enum)`)
- `ActionStatus` class
- `ActionResult` class
- `SessionError` → Python exception
- `ScriptRunnerState` enum

Wire into `lib.rs` module registration. Update `openjd.sessions._types`
to import from `openjd._openjd_rs` instead of defining locally.

**Test:** Import enums, check values match Python originals.

### Phase 2: Session construction and properties

- `Session.__init__` wrapping `Session::with_config`
- Properties: `session_id`, `state`, `working_directory`, `files_directory`
- `cleanup()` method
- `action_status` property
- `cancel_action()` method

**Test:** Create session, check properties, cleanup.

### Phase 3: Environment lifecycle

- `enter_environment()` — wraps async `Session::enter_environment`
- `exit_environment()` — wraps async `Session::exit_environment`
- Callback plumbing (ActionMessage → ActionStatus → Python callback)
- Env var tracking (openjd_env, openjd_unset_env)

**Test:** Enter/exit environment with onEnter/onExit scripts, verify
env vars are set/unset, callback fires.

### Phase 4: Task execution

- `run_task()` — wraps async `Session::run_task`
- Symbol table construction with path mapping
- Embedded file materialization
- Let binding evaluation
- Action filter (openjd_progress, openjd_status, openjd_fail)

**Test:** Run tasks with parameters, embedded files, let bindings.
Verify action status, progress, stdout capture.

### Phase 5: Subprocess and advanced features

- `run_subprocess()` — for worker agent install/sync operations
- Cancelation with time limits
- Cross-user execution (PosixSessionUser passthrough)
- Redacted environment variables
- `evaluate_env_vars()` for external consumers

**Test:** Run subprocess, cancel mid-execution, cross-user scenarios.

### Phase 6: Python sessions cleanup

- Remove Python runner classes (`_runner_base.py`, `_runner_step_script.py`,
  `_runner_env_script.py`)
- Remove Python embedded files (`_embedded_files.py`)
- Remove Python action filter (`_action_filter.py`)
- Simplify `_session.py` to thin wrapper over Rust `Session`
- Remove subprocess management (`_subprocess.py`)
- Keep `_session_user.py` (credential validation stays in Python)
- Keep `_logging.py` (Python logging integration)

## Dependencies

```toml
# rust-bindings/Cargo.toml additions
openjd-sessions = "0.14.0"
tokio = { version = "1", features = ["rt-multi-thread"] }
uuid = { version = "1", features = ["v4"] }
```

## Logging

The Rust sessions crate uses the `log` crate. We bridge to Python logging:

- Set up a `log` → Python `logging` bridge in the PyO3 module init
- The Rust `session_log!` macro tags messages with three extra attributes:
  - `session_id`: the session correlation identifier, represented as a Python `str`
  - `openjd_log_content`: the `LogContent` bitmask, represented as a decimal Python `str`
  - `openjd_timestamp_usec`: microseconds since the Unix epoch, represented as a decimal Python `str`
- `pyo3-log` stringifies Rust key-values while constructing the Python `LogRecord`.
  The `openjd.sessions._v1` wrapper normalizes the content bitmask to its public
  `LogContent` type and the timestamp to an `int` for consumers.
- Rust records not emitted through `session_log!` may omit some or all of these
  extra attributes.

This preserves the existing log output that the worker agent and CLI parse.

## Compatibility

Internal implementation moves from Python subprocess management to Rust async
subprocess management. The v1 `Session` is two classes: the binding
`openjd._openjd_rs.Session` this spec describes, and openjd-sessions-for-python's
wrapper `openjd.sessions._v1.Session`, which callers use. Against the
pure-Python `openjd.sessions.Session` (v0):

1. Both v1 classes take `profile` (a `ModelProfile`) in the constructor where
   v0 takes `job_name` and `revision_extensions`, and refuse those two with
   `TypeError`.
2. Both v1 `enter_environment`s take no `step_name`.
3. Both v1 `exit_environment`s default `keep_session_running` to `True`, where
   v0 defaults it to `False`, so an exit without it leaves the session `READY`
   rather than `READY_ENDING`.
4. Both v1 `enter_environment` and `run_task` require `resolved_symtab`, the
   action's full symbol table, where v0 takes it as optional (`None` by
   default) and builds the symbol table from the session's
   `job_parameter_values`. The v1 session builds no `Param.*` or `RawParam.*`
   from `job_parameter_values` except the path-mapped `Param.*` of PATH and
   LIST[PATH] parameters, so an Environment Template entered with
   `resolved_symtab=env.resolved_symtab` from `create_environment(...)` without
   `job_parameter_values`, whose `onEnter` reads `{{Param.S}}`, fails the
   action with `Undefined variable: 'Param.S'` where v0 succeeds. Callers pass
   `environment.resolved_symtab` or `step.resolved_symtab` from `create_job`
   (see `enter_environment` and `run_task` above). When the session's
   `job_parameter_values` and the given symbol table both carry a parameter
   `P`, v0 layers the session's value over the symbol table's, and v1 uses
   the symbol table's, except for the one symbol v1 builds:
   1. `Param.P` and `RawParam.P` of a parameter that is not a PATH or
      LIST[PATH]: a job value `fromjob` and a symbol table value `fromtab`
      give the action `fromjob` in v0 and `fromtab` in v1.
   2. `Param.P` of a PATH or LIST[PATH] parameter: both path-map the
      session's value, so a job value `/src/job` with a rule `/src` → `/dst`
      gives `/dst/job` in both.
   3. `RawParam.P` of a PATH or LIST[PATH] parameter: a job value `/src/job`
      and a symbol table value `/src/tab` give `/src/job` in v0 and
      `/src/tab` in v1.
5. v0 binds an `Env.Param.*` or `Env.RawParam.*` entry of a given symbol table
   as an ordinary symbol: unchecked, not path-mapped, in `run_task` as in
   `enter_environment`. v1 binds them only in `enter_environment`, checks
   them, path-maps the PATH ones, and refuses them in `run_task` (see
   `enter_environment` and `run_task` above). So a `run_task` whose symbol
   table has `Env.Param.X` succeeds in v0 and raises `SessionError` (the
   wrapper: `SessionRuntimeError`) in v1, and an `enter_environment` whose
   symbol table has `Env.Param.X` without `Env.RawParam.X` succeeds in v0
   and is refused in v1.
6. `ActionState` becomes a Rust enum (not `str, Enum`) — string comparison
   like `state == "running"` breaks, must use `state == ActionState.RUNNING`.
7. v0's internal submodules `openjd.sessions._runner_base` and
   `openjd.sessions._action_filter` have no v1 counterpart: `ScriptRunnerState`
   (v0's `str` Enum in `_runner_base`) is the binding's enum, exported from
   `openjd.sessions._v1`, and `ActionMonitoringFilter` (in `_action_filter`)
   is not in v1.
8. Both v1 classes take v1's own types: a v0 `PathMappingRule` or
   `PosixSessionUser` raises `TypeError`.
9. The binding alone also takes no `callback` in its constructor and no
   `log_task_banner` in `run_task`, and has no `get_enabled_extensions`. The
   wrapper has every public name the v0 `Session` has, these three included,
   but ignores `log_task_banner` (it logs the Task banner whatever the value)
   and its `get_enabled_extensions()` returns `[]`.

## Pickle Support

Pickle is used by the Deadline Cloud worker-agent IPC layer, so all
value types that flow across that boundary are pickleable. The
``Session`` class itself is not — it owns live OS resources (subprocess,
working directory, file handles) that are not meaningful to serialize.

| Type | Reduces through |
|---|---|
| ``SessionState`` | variant name (``READY``, ``RUNNING``, ``ENDED``, …) |
| ``ActionState`` | variant name (``RUNNING``, ``SUCCESS``, ``FAILED``, …) |
| ``ScriptRunnerState`` | variant name |
| ``ActionStatus`` | private ``_from_state`` classmethod that round-trips ``state``, ``progress``, ``status_message``, ``fail_message``, ``exit_code``, ``started_at``, ``ended_at`` |
| ``ActionResult`` | constructor arguments (``state``, ``exit_code``, ``stdout``) |
| ``PosixSessionUser`` | constructor arguments (``user``, ``group``) |
| ``WindowsSessionUser`` | constructor arguments (``user``, ``password``, ``logon_token``) — see caveats below |
| ``SessionError``, ``BadCredentialsException`` | standard exception pickle, under their canonical ``openjd.sessions._v1`` module path |

``WindowsSessionUser`` pickle caveats:

1. The password is stored plaintext in the pickle output. Avoid pickling
   ``WindowsSessionUser`` to disk or over an untrusted channel. This
   matches the legacy Python ``dataclass`` which also stored ``password``
   as a plain field.
2. ``logon_token`` is a process-local Win32 ``HANDLE``. The integer
   value pickles correctly but does not refer to a valid handle in
   another process; unpickling on a different process will fail at
   ``LogonUser`` validation.
3. Unpickling on a non-Windows host raises ``RuntimeError``, matching
   the construction-time behavior.

``Session`` is intentionally not pickleable — pickling a live session
object would silently produce a stub that cannot run anything. Take a
checkpoint of the inputs (``Session.__init__`` arguments and current
``ActionStatus``) instead.
