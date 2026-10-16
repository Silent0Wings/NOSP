# Implementation Plan: Example Review Viewer (one entry point to run, inspect and keep/omit every example)

**Feature Name:** `example-review-viewer`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation* → **D. Pipeline runners and visual demos**, mirrored in `.ignore/todo/todo_raylib_integration.md`
**Depends on (all landed):** `examples-category-folders` (the manifest), `example-step-player-framework` (`--verify`, `--smoke`, `--snapshot-dir`, snapshot JSON), the playground pipeline engine (`playground/_shared/pipeline.py`, `PLAYGROUND_RULES.md`)
**Relates to:** `scripts-modular-folder-restructure` (the entry wrapper may later move to `scripts/dashboard/`); the existing launcher `scripts/dashboard_server.ps1` + `scripts/dashboard.html` (left untouched by this plan; Stage 4 Item 4 decides whether it retires)

**User decisions (2026-10-09):**
1. **Scope:** cover **both** families of runnable examples, the 30 step-player examples in `build/examples/examples_manifest.json` and the 17 playground ideas `playground/NN_*/`, through pluggable **source adapters**.
2. **Form:** a **Python stdlib local web app** (no new dependencies) serving one HTML page.
3. **Decisions:** each keep/omit is **tied to the run that was reviewed**. A newer run or build marks it **stale, re-review** without discarding it.

**Target Files (all new unless marked):**
- `scripts/viewer.bat`: **the single entry point**. It goes in `scripts/` and not the repo root, per `.agents/AGENTS.md` "no loose files at the root" and `root-directory-hygiene-cleanup`.
- `tools/viewer/server.py`: HTTP server, routes, security, startup and shutdown
- `tools/viewer/jobs.py`: serial job queue, subprocess management, log ring buffer, cancel and kill
- `tools/viewer/decisions.py`: the keep/omit store
- `tools/viewer/decisions.json`: committed review record, created on first decision
- `tools/viewer/interpret.py`: normalized status → headline sentence and colour class
- `tools/viewer/sources/__init__.py`: adapter contract (dataclasses + `Source` protocol) and auto-registry
- `tools/viewer/sources/step_examples.py`: step-player manifest adapter
- `tools/viewer/sources/playground.py`: playground idea adapter
- `tools/viewer/static/index.html`: single-page UI (inline JS/CSS, no CDN)
- `tools/viewer/README.md`
- `tests/viewer/test_viewer_sources.py`, `tests/viewer/test_viewer_decisions.py`, `tests/viewer/test_viewer_security.py`, `tests/viewer/test_viewer_interpret.py`, plus `tests/viewer/fixtures/**` (a tiny manifest, verdict/state files, stage dirs holding a 1×1 PNG)
- `CMakeLists.txt` (**modified**): register `viewer_unit` and `viewer_server_contract` CTests (label `lint`), next to `examples_manifest_lint` / `dashboard_launcher` (lines ~1411–1441)
- `playground/README.md`, `scripts/README.md` (**modified**, one paragraph each): link to the viewer

**Architectural References:**
- `.ignore/architectural_solution.md` §4 *Directory Structure & Responsibilities* (demos as standalone executables; offline tooling outside `src/`) and §3.5 *Raylib Rendering & Submission Pipeline* (what the step-player examples draw).
- `.ignore/todo/todo.md` §I *Examples: categorized, delay-stepped pipeline snapshots*: "so the user can examine it and confirm that the implementation behaves correctly". This viewer is where that examination and its accept/reject outcome are recorded.
- `playground/PLAYGROUND_RULES.md` rules 2, 3, 5, 6: exit codes, `verdict.json` schema, quick runs are never a verdict, compare.
- `cmake/NospExamples.cmake` header: the frozen manifest schema. `include/nosp/render/example/ExampleShell.hpp`: the frozen example CLI contract.
- `.agents/AGENTS.md`: directory roles (`tools/` for offline tooling, `build/` as the canonical build tree, no root files).

---

## 1. Problem Statement & Scope

### 1.1 Problem
NOSP has two families of runnable, visually judgeable examples. Each decides "good vs bad" in its own way:

| Family | Discovery | How it runs | How it validates | What you see |
|---|---|---|---|---|
| **Step-player examples** (30 rows; 13 with `verify:true`) | `build/examples/examples_manifest.json` (schema `nosp.examples.manifest` v1) | `<exe> --verify[-all-levels]` (headless), `<exe> --smoke N --snapshot-dir D` (windowed, writes the final-state PNG + JSON), plain launch (interactive) | Live tri-state invariants (`InvariantPanel`). `--verify` prints `VERIFY OK (...)` (exit 0) or `FAIL invariant '<name>' at level L step k: <detail>` … `VERIFY FAILED` (exit 1); exits 2/3 are mesh/flag errors | Raylib window; snapshot `<id>_step<k>.png` + `.json` (`nosp.example.snapshot` v1: stage, function, narration[], invariants[{name, status pass/fail/n/a, detail, step}]) |
| **Playground ideas** (17) | `playground/NN_*/run_all.bat` | `run_all.bat [--quick]` → `pipeline.Pipeline` | Gate declared before results. `_output/<idea>/<mode>/verdict.json` (PASS/FAIL/INCOMPLETE/NOT_IMPLEMENTED/ERROR, gate, passed/total, key_metrics, detail, report); exit 0/4/3/1/2 | Numbered stage folders with `*.png` plots (e.g. idea 10's `03_plots/`), `*.md` reports, `*.csv`, `*.log`; `state.json` with per-stage seconds and metrics |

Nothing shows the visuals and the validation outcome side by side today, and nothing records the user's accept/reject:
- `scripts/dashboard_server.ps1` only launches step-player examples. It shows no verify result and no snapshot.
- `playground/_shared/compare_all.py` prints a text table of verdicts. It shows no plots and no stage evidence.

The user wants one global viewer to serve as the main testing and filtering layer. They watch each solution, then **keep** or **omit** it.

### 1.2 Scope
- One command, `scripts\viewer.bat`, starts a localhost server and opens the browser.
- The viewer **discovers** every example from every registered source on each list request, so a rebuild or a new folder appears without a restart.
- It **runs** examples: verify, snapshot and open-live for step examples; load, quick and full for playground ideas. Each run goes through a serial job queue with a live log stream and cancellation.
- It **shows** each result as visuals plus interpretation:
  - visuals: snapshot PNG, stage plot gallery;
  - interpretation: a good/bad headline with the *why*, a checks table, the gate, metrics, the stage timeline, narration and markdown reports.
- It **records** keep/omit + note per example in `tools/viewer/decisions.json`, fingerprinted to the reviewed run, with stale detection and md/csv export.
- **Extensibility:**
  - New step example: `nosp_add_example(...)` → reconfigure. No viewer edit.
  - New playground idea: a new `NN_*` folder. No viewer edit.
  - New family of examples: one new file `tools/viewer/sources/<name>.py`. No core edit.

### 1.3 Non-Goals
- No change to any example, to `ExampleShell`, to the manifest schema, to `pipeline.py` or to any `run_all.bat`. The viewer is a **pure consumer** of existing contracts.
- No new verdict logic. The viewer never decides good/bad itself. It **reports** the example's own validation: invariants, gate verdict, exit code.
- No embedding of the raylib window in the browser. "Open live" launches the real window, and the browser shows the snapshot PNG.
- No remote or multi-user access. The server binds to `127.0.0.1` only.
- No third-party Python packages, web frameworks or CDN scripts.

---

## 2. Architectural Principles & Golden Rules

1. **Consumer, not judge.**
   - Each result shown is a reading of an artifact the example wrote (verify log, snapshot JSON, `verdict.json`, `state.json`) or of a process exit code.
   - A run that ended without its artifact is shown as `error`, never `good`. This is the same rule as PLAYGROUND_RULES rule 2: exit 0 is not "it ran".
   - A playground `quick` verdict is labelled "smoke, not a verdict" (rule 5).
2. **One adapter per source, isolated.**
   - The core (`server.py`, `jobs.py`, `decisions.py`, `index.html`) never names a specific source, executable or file layout.
   - Everything source-specific lives in `sources/<name>.py` behind the `Source` protocol (Stage 1 Item 2).
   - A source that throws during discovery is shown as a red source header with the exception text. The other sources still load.
3. **Single source of truth for discovery.**
   - Step examples come only from manifest rows. An executable path is always `<build>/<row.rel_path>`, never probed or guessed. This copies `dashboard_server.ps1`'s rule.
   - Playground ideas come only from the `compare_all.py` rule: directories under `playground/` whose names start with two digits.
4. **Security parity with `dashboard_server.ps1`** (audit_20261006-182259 B5):
   - bind to `127.0.0.1`;
   - every state-changing route is `POST` with header `X-NOSP-Viewer: 1`;
   - a present `Origin` must equal this server's origin;
   - no CORS headers are ever sent;
   - a run request names `{key, action}` only, with the key resolving through discovery and the action from that item's `actions()`;
   - argv comes only from the adapter, never from the client;
   - `/file` serves only paths whose `resolve()` lies under an allowlisted root (`playground/_output/`, `build/viewer_runs/`, `playground/NN_*/README.md`).
5. **No leftover processes.**
   - Every child starts with `CREATE_NEW_PROCESS_GROUP`.
   - Cancel, Ctrl+C and `atexit` all run `taskkill /T /F /PID <pid>`.
   - "Open live" windows are the exception: they are detached on purpose and listed in the UI so they can be closed.
   - This follows the project memory rule: kill leftover child processes.
6. **No long runs without asking.**
   - Opening the viewer runs nothing. Playground items load their existing verdicts.
   - Full playground runs always require an explicit confirm that shows an estimate (the sum of `state.json` stage seconds).
   - "Run all" exists only for cheap actions (step `verify`).
   - Jobs run **serially**, so GPU windows and heavy flows never overlap.
7. **Deterministic, atomic persistence.**
   - `decisions.json` is written via temp file + `os.replace` under a lock.
   - Keys are sorted with a 2-space indent, so diffs stay reviewable in git.
8. **Stdlib only, Python ≥ 3.10.**
   - The viewer prefers the training venv interpreter (`tools/training/.venv/Scripts/python.exe`, the same one `env.bat` uses) and falls back to `py -3`.
   - The viewer itself imports only the stdlib. The flows it launches still need the venv and the build, and they report exit 2 if either is missing. The viewer shows that as "environment missing".
9. **UTF-8 everywhere.** Jobs inherit `PYTHONIOENCODING=utf-8` and `PYTHONUTF8=1` (see `playground/_shared/env.bat` for why). Logs are decoded with `errors="replace"`.

*(The C++ golden rules in `plan_prompt.md`, such as zero allocation in render loops, RAII for raylib resources, `BruteForceIndex` parity and `nosp::*` namespaces, do not apply. This feature adds no C++ and touches no render or query loop.)*

---

## 3. Already-Implemented / Baseline State (verified 2026-10-09)

| Asset | State | Reused how |
|---|---|---|
| `build/examples/examples_manifest.json` | 30 rows, 7 categories; fields `target, exe, rel_path, category, folder, title, summary, keys, order, example_id, smoke, verify` | Step adapter's only discovery input |
| `ExampleShell` CLI (`include/nosp/render/example/ExampleShell.hpp:7-28`) | `--smoke N`, `--verify`, `--verify-all-levels`, `--delay-ms`, `--step-level`, `--start-step`, `--seed`, `--snapshot-dir D`, `--mesh`; exits 0 ok, 1 verify failed, 2 mesh, 3 flag | Step adapter argv |
| Verify printer (`src/render/example/ExampleShell.cpp:333-450`) | Lines `verify <id>: level L '<name>', S steps x I invariants`, `  <step> <invariant> ok\|RED\|n/a <detail>`, `FAIL invariant …`, `WARN invariant … not applicable`, `VERIFY OK (S steps, C checks: P pass, 0 red, A n/a, L level(s))` / `VERIFY FAILED: …` | Parsed into `checks[]` + headline |
| Snapshot JSON (`ExampleShell.cpp:95-157`) | `nosp.example.snapshot` v1, deterministic; PNG only when a window exists | Narration + invariant detail + image |
| `playground/PLAYGROUND_RULES.md` + `_shared/flow_common.write_verdict` | verdict.json schema and exit codes; outputs under `_output/<idea>/<mode>/NN_<stage>/` | Playground adapter |
| `_shared/pipeline.py` `state.json` | `{fingerprint, stages: {name: {outputs, seconds, metrics}}}` | Timeline + full-run estimate |
| `_shared/compare_all.py` | `ideas()`, verdict paths, exit-code vs verdict mismatch check | Logic mirrored in the playground adapter (imported if import is side-effect free, otherwise copied with a reference comment) |
| `scripts/dashboard_server.ps1` | Manifest-driven launcher with hardened `/launch` | Security model copied; file left untouched |
| `tests/lint/test_dashboard_launcher.py` | Starts a real server on a free port and probes the contract | Pattern for `viewer_server_contract` |
| `tools/training/.venv` | Python 3.12.10; has matplotlib, numpy, jinja2, pyyaml; **no** markdown/flask | Confirms the stdlib-only choice; markdown rendered by a small built-in converter |

Gaps this plan closes:
- no verify results or snapshots are visible anywhere;
- playground plots and verdicts are never shown together;
- no accept/reject record exists;
- no single entry point covers both families.

---

## 4. Staged Implementation Breakdown

### Stage 1: Contracts & data structures

**Stage 1, Item 1: Entry point `scripts/viewer.bat`.**
```bat
@echo off
rem NOSP Review Viewer: run, inspect and keep/omit every example (tools\viewer\README.md).
rem   scripts\viewer.bat                 http://127.0.0.1:8130, opens the browser
rem   scripts\viewer.bat --port N        another port
rem   scripts\viewer.bat --no-browser    server only (automated checks)
setlocal
for %%I in ("%~dp0..") do set "NOSP_ROOT=%%~fI"
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"
set "VIEWER_PY=%NOSP_ROOT%\tools\training\.venv\Scripts\python.exe"
if exist "%VIEWER_PY%" (
    "%VIEWER_PY%" "%NOSP_ROOT%\tools\viewer\server.py" %*
) else (
    py -3 "%NOSP_ROOT%\tools\viewer\server.py" %*
)
exit /b %errorlevel%
```
Exit codes:
- 0: clean shutdown;
- 1: port in use, or startup error (the message names the port and `--port`);
- 2: no Python interpreter found.

**Stage 1, Item 2: Adapter contract `tools/viewer/sources/__init__.py`.**
```python
Status = Literal["good", "bad", "incomplete", "error", "not_run"]
CheckStatus = Literal["pass", "fail", "n/a"]

@dataclass(frozen=True)
class Item:
    key: str            # "<source.id>:<stable id>", e.g. "step:nosp_ex_mesh_asset", "playground:03_camera_frame_split_family"
    title: str
    group: str          # category label / "Playground"
    summary: str
    order: int
    meta: dict          # adapter-private (manifest row, idea path)

@dataclass(frozen=True)
class Action:
    id: str             # "verify" | "snapshot" | "open_live" | "load" | "run_quick" | "run_full" | ...
    label: str
    queued: bool = True           # False → detached (open_live)
    needs_confirm: bool = False
    est_seconds: float | None = None

@dataclass(frozen=True)
class JobSpec:
    argv: list[str]; cwd: Path; out_dir: Path; log_name: str
    env: dict[str, str] = field(default_factory=dict)

@dataclass
class Check:    name: str; status: CheckStatus; detail: str = ""; where: str = ""   # "level 0 step 12"
@dataclass
class Visual:   path: Path; caption: str; group: str = ""                            # group = stage folder
@dataclass
class Report:   path: Path; title: str
@dataclass
class StageRow: name: str; seconds: float | None; done: bool

@dataclass
class Result:
    status: Status
    headline: str                       # one interpretive sentence (interpret.py)
    why: str                            # first failing check / verdict detail / "every invariant held"
    checks: list[Check]
    metrics: dict[str, float | str]
    gate: str | None
    visuals: list[Visual]
    narration: list[str]
    reports: list[Report]
    timeline: list[StageRow]
    logs: list[Path]
    ran_utc: str | None
    variant: str | None                 # e.g. "full" / "quick (smoke, not a verdict)"

class Source(Protocol):
    id: str
    label: str
    def discover(self) -> list[Item]: ...
    def actions(self, item: Item) -> list[Action]: ...
    def command(self, item: Item, action: str) -> JobSpec: ...
    def collect(self, item: Item) -> Result: ...
    def fingerprint(self, item: Item) -> str | None: ...   # None = nothing reviewed-able exists yet
    def allowed_roots(self) -> list[Path]: ...             # roots /file may serve for this source

def load_all(repo: Path) -> list[Source]:
    """Import every sources/*.py (except __init__) and call its make_source(repo). A module that
    raises becomes a BrokenSource(id=<module>, error=<traceback>) so the UI shows it."""
```
Adding a family means adding one module that exposes `make_source(repo) -> Source`.

**Stage 1, Item 3: `decisions.json` schema.**
```json
{
  "schema": "nosp.viewer.decisions",
  "version": 1,
  "decisions": {
    "step:nosp_ex_mesh_asset": {
      "decision": "keep",
      "note": "orbit relaxes evenly; all invariants green",
      "fingerprint": "exe:1728480000:812544|verify:1728483000",
      "status_seen": "good",
      "reviewed_utc": "2026-10-09T15:00:00+00:00"
    }
  }
}
```
- `decision` is `keep` or `omit`; clearing a decision deletes the key.
- `stale` is computed and never stored: `fingerprint(item) != stored.fingerprint`.
- An entry whose key no longer resolves through discovery is kept and listed under "orphaned decisions" in the UI. It is never silently deleted.

**Stage 1, Item 4: HTTP API.**

| Method | Route | Body / query | Returns |
|---|---|---|---|
| GET | `/` | – | `static/index.html` |
| GET | `/api/sources` | – | `[{id, label, error?}]` |
| GET | `/api/items` | – | `[{key, title, group, summary, order, status, decision, stale, actions[]}]` (status from `collect()`; per-item errors become `error` rows) |
| GET | `/api/items/<key>` | – | full `Result` + decision record |
| GET | `/file` | `?path=<abs or repo-rel>` | bytes with content type from the extension; 403 outside the allowed roots, 404 if missing |
| POST | `/api/run` | `{key, action}` | `{job_id}`, or for `open_live` `{pid}`; 400 for an unknown action, 404 for an unknown key, 409 if `needs_confirm` and no `"confirm": true` |
| GET | `/api/jobs` | – | queue: `[{id, key, action, state, started, exit_code}]` |
| GET | `/api/jobs/<id>/stream` | – | `text/event-stream`: `log` lines, then one `done {exit_code, state}` |
| POST | `/api/jobs/<id>/cancel` | – | `{state}` |
| POST | `/api/decisions` | `{key, decision: "keep"\|"omit"\|null, note}` | the stored record; the server fills `fingerprint`, `status_seen` and `reviewed_utc` itself and ignores client-sent values |
| GET | `/api/decisions/export` | `?fmt=md\|csv` | summary table (key, title, decision, stale, status_seen, note, reviewed_utc) |

Every POST requires the `X-NOSP-Viewer: 1` header and the same-origin check (Golden Rule 4).

### Stage 2: Core implementation

**Stage 2, Item 1: `server.py`.**
- **CLI:** `--port` (default 8130; 8123 belongs to the old dashboard), `--no-browser`. The host is hard-coded to `127.0.0.1`.
- **Server:** `ThreadingHTTPServer` with one `BaseHTTPRequestHandler` subclass and a route table. JSON is encoded with `default=str` for `Path`.
- **Startup:** load sources, then `decisions.Store`, then `jobs.JobQueue`. Register `atexit(queue.kill_all)` and a SIGINT → shutdown hook. Open the browser unless `--no-browser`. Print one line: `NOSP viewer on http://127.0.0.1:<port>/ (sources: step=30, playground=17)`.
- **`/file` guard:**
  ```python
  p = (REPO / q).resolve() if not Path(q).is_absolute() else Path(q).resolve()
  if not any(p.is_relative_to(r.resolve()) for r in roots): 403
  ```
  Symlinks are resolved before the check.

**Stage 2, Item 2: `sources/step_examples.py`.**
- **`discover()`:** read the manifest on every call. If it is missing or invalid, raise `SourceUnavailable("examples_manifest.json not found … configure: cmake --preset release")`. One `Item` per row, with `group = row.category` and `order = row.order`.
- **`actions()`:**
  - `verify` if `row.verify`;
  - `snapshot` if `row.verify`. The 13 `verify:true` rows are exactly the ExampleShell examples, including the framework self-test, which has no `example_id`. Legacy demos lack `--snapshot-dir`;
  - `smoke` if `row.smoke and not row.verify`;
  - always `open_live` (detached).
- **`command()`:** cwd is the repo root, which `add_test(... WORKING_DIRECTORY ${CMAKE_SOURCE_DIR})` uses too, so relative asset paths such as `external/3d/bunny.obj.txt` resolve.
  - `verify` → `[exe, "--verify-all-levels"]`, logged to `build/viewer_runs/<target>/verify.log`.
  - `snapshot` → `[exe, "--smoke", str(step_count), "--snapshot-dir", out_dir]`. `step_count` comes from the last verify log's header (level 0 `S steps`), or 120 when none exists.
  - `smoke` → `[exe, "--smoke", "30"]`, which must print `SMOKE OK` (the documented contract).
  - `open_live` → `[exe]`.
- **`collect()`:**
  - **Status:**
    - `good`: the verify log ends in `VERIFY OK` with exit 0 recorded in `verify.exit`;
    - `bad`: `VERIFY FAILED` with exit 1;
    - `error`: exit 2 or 3, or a log with no final line;
    - `not_run`: no log yet.
    - Legacy rows: `good` only if smoke exited 0 **and** printed `SMOKE OK`, and the headline says "unverified: no invariants, judge visually".
  - **checks:** one row per (invariant, level), aggregated over steps. `fail` if any step is RED (`where` = the first failing step), else `pass` if any step passed, else `n/a`. The detail is the first RED detail.
  - **visuals:** the newest `*_step*.png` in `out_dir`.
  - **narration:** from the matching snapshot JSON.
  - **metrics:** steps, checks, pass, red, n/a, levels, parsed from the `VERIFY OK/FAILED` line.
- **`fingerprint()`:** `exe:<mtime_ns>:<size>|verify:<mtime_ns of verify.log or 0>`.

**Stage 2, Item 3: `sources/playground.py`.**
- **`discover()`:** `ideas()` rule. The title comes from the README's first `#` heading, or the folder name.
- **`actions()`:**
  - `load` (no-op refresh);
  - `run_quick`;
  - `run_full` with `needs_confirm=True` and `est_seconds = sum(state.stages[*].seconds)` from `full/state.json`, or `None` labelled "unknown, can be ~1 h". Unknown is never shown as 0.
- **`command()`:** `["cmd", "/c", str(idea/"run_all.bat"), *(["--quick"] if quick else [])]`, cwd the idea dir. The log goes to `build/viewer_runs/playground/<idea>/<mode>.log` because `run_all.bat` already writes its own per-stage logs.
- **`collect()`:** prefer `full/verdict.json`, and fall back to `quick/` with `variant = "quick (smoke, not a verdict)"`.
  - **Status mapping:** PASS → good, FAIL → bad, INCOMPLETE/NOT_IMPLEMENTED → incomplete, ERROR → error, no file → not_run.
  - **Mismatch:** if the last viewer job's exit code disagrees with `verdict.exit_code` for the mode it wrote, add a `fail` check `exit code mismatch: bat N != verdict M`, the same check `compare_all.py` makes.
  - **Other fields:**
    - `gate`, `metrics = key_metrics`, `why = detail`;
    - `checks`: one row `gate: passed/total` when `total` is set, plus one row per stage from `state.json`: pass if recorded, n/a if not reached;
    - `timeline` from `state.json`;
    - `visuals`: every `NN_*/**/*.png`, grouped by stage dir, sorted;
    - `reports`: `verdict.report` resolved against `<mode>/` first, then every `NN_*/*.md`;
    - `logs`: `NN_*/*.log`.
- **`fingerprint()`:** `<mode>:<finished_utc>:<exit_code>` of the verdict shown.

**Stage 2, Item 4: `jobs.py`.**
- **Worker:** one thread consuming a `queue.Queue`.
- **Spawn:** `Popen(argv, cwd, env={**os.environ, **UTF8_ENV, **spec.env}, stdout=PIPE, stderr=STDOUT, creationflags=CREATE_NEW_PROCESS_GROUP)`.
- **Logging:** each line is appended to a `deque(maxlen=5000)`, to the log file and to SSE subscribers.
- **Finish:** write `<log>.exit` holding the exit code, so `collect()` reads the exit status without the server's memory and it survives a restart.
- **Cancel:** `taskkill /T /F /PID`, state `cancelled`, exit file `cancelled`.
- **`kill_all()`:** cancels the running job and drops queued ones. Detached `open_live` PIDs are tracked separately, listed in `/api/jobs` as `live`, and closable via cancel.

**Stage 2, Item 5: `decisions.py`.**
- `Store(path)`: `load()` (a missing file means an empty store; invalid JSON raises a startup error naming the file and never overwrites it), `get(key)`, `set(key, decision, note, fingerprint, status_seen)`, `clear(key)`, `export(fmt, items)`.
- A `threading.Lock` guards writes, which go through temp file + `os.replace`.

**Stage 2, Item 6: `interpret.py`.**
- Headline templates:
  - `good`/step: "GOOD: {checks} checks, 0 red across {levels} level(s)."
  - `bad`/step: "BAD: '{name}' red at {where}: {detail}"
  - `good`/playground: "PASS: {gate}"
  - `bad`/playground: "FAIL: {detail}"
  - `incomplete`: "INCOMPLETE: {detail}"
  - `error`: "ERROR: {detail or 'no result artifact was written'}"
  - `not_run`: "Not run yet: press {default action}."
- Output: headline, why and colour token. This is the only place wording lives, so both adapters read the same way.

**Stage 2, Item 7: `static/index.html`.**
- **Layout:** a two-pane page (list | detail) with CSS colour tokens on `:root`, a dark theme under `prefers-color-scheme`, and the `nosp-theme` localStorage key shared with the old dashboard (try/catch wrapped).
- **List:** grouped by source then group. Each row shows a status chip and a decision chip (keep / omit / **stale** / unreviewed). Filters: all, unreviewed, stale, bad/error, kept, omitted. Text search.
- **Detail, top to bottom:**
  1. Title and summary.
  2. Interpretation banner (headline + why).
  3. Visuals gallery grouped by stage, with a click-to-zoom lightbox.
  4. Narration ("what you are seeing").
  5. Checks table (fail rows first).
  6. Gate and metrics.
  7. Timeline bar.
  8. Reports, rendered by a ~80-line markdown subset converter (headings, tables, lists, code, bold), HTML-escaped first.
  9. Logs.
  10. Live job log over SSE.
- **Action bar:** generated from `actions[]`. A confirm dialog shows the estimate. Keep/Omit/Clear buttons, a note field, plus "stale since you reviewed: status was X".
- **Keys:** ↑/↓ items, `K` keep, `O` omit, `N` note, `R` default action, `Esc` close lightbox.
- **Refresh:** after a job's `done` event, re-fetch that item.

### Stage 3: Verification

**Stage 3, Item 1: Unit tests (`tests/viewer/`, stdlib `unittest`, no build or venv required).**
- `test_viewer_sources.py`, using fixtures:
  - The manifest fixture gives N items, keys `step:<target>`, and correct actions per `verify` / `smoke`.
  - Verify-log fixtures for OK, FAILED (two invariants, one RED at step 12), WARN-only and truncated (no final line) map to good / bad (`where == "level 0 step 12"`) / good-with-n/a / error.
  - A legacy smoke log without `SMOKE OK` gives `error`, not `good`.
  - Playground fixtures:
    - PASS full → good;
    - FAIL full with `GateFailed` detail → bad, with the headline containing the detail;
    - quick-only → variant labelled smoke;
    - NOT_IMPLEMENTED → incomplete;
    - no verdict → not_run;
    - a stage dir with PNGs → visuals grouped by stage;
    - a verdict/bat mismatch → a `fail` check.
  - A broken adapter module gives a `BrokenSource` while the others still load.
  - A new adapter dropped into a temp `sources/` dir is auto-registered with no core change (the extensibility claim).
- `test_viewer_decisions.py`: round-trip; atomic write (the temp file is never left behind; a simulated crash between write and replace leaves the old file intact); stale when the fingerprint changes; clear removes the key; an orphaned key is preserved; invalid JSON raises and does not overwrite.
- `test_viewer_interpret.py`: every status × source has a non-empty headline, and `good` is never produced from a missing artifact.
- `test_viewer_security.py` (pure function tests of the guard and header checks):
  - `/file` with `..\..\Windows\win.ini`, an absolute `C:\Windows\win.ini`, a symlink pointing outside a root and a URL-encoded traversal all give 403;
  - a missing header gives 403;
  - a foreign `Origin` gives 403;
  - an unknown key gives 404;
  - an unknown action gives 400;
  - a client-supplied `argv` field is ignored.

**Stage 3, Item 2: Server contract test `tests/viewer/test_viewer_server_contract.py`** (pattern: `tests/lint/test_dashboard_launcher.py`).
- Start `server.py --no-browser --port <free>` against a **fixture repo root** passed via `--repo` (a hidden test-only flag), so no real executable runs.
- Then check:
  - `GET /api/items` lists the fixture items;
  - POST without the header gives 403;
  - `POST /api/run` on a fixture "example" whose `exe` is a tiny `.bat` printing a canned `VERIFY OK` line ends `done` with exit 0, and the item flips to `good`;
  - `run_full` without confirm gives 409;
  - a cancel on a fixture job that sleeps leaves no surviving child PID (checked via `tasklist /FI "PID eq …"`);
  - server shutdown leaves no child.

**Stage 3, Item 3: CTest registration (`CMakeLists.txt`).**
- `viewer_unit` runs `python -m unittest discover -s tests/viewer -p "test_viewer_*.py"` (excluding the contract test), labelled `lint` with `TIMEOUT 60`.
- `viewer_server_contract` is `WIN32` only, labelled `lint` with `TIMEOUT 120`.
- Both use `${Python3_EXECUTABLE}`, as `examples_manifest_lint` does.

**Stage 3, Item 4: Manual end-to-end acceptance on the real tree.** The evidence table is appended to this plan when executed.
1. `scripts\viewer.bat`: the browser opens and the list shows 30 step rows and 17 playground rows. Idea 01 shows **FAIL** with detail "every seed x split must clear pooled eta >= 0.85 …", 03 shows **PASS** 6/6, 02 shows FAIL "stopped early …", and 12–17 show NOT_IMPLEMENTED/incomplete. These match the current `verdict.json` files.
2. `verify` on `nosp_example_framework_selftest`: the job log streams and the item turns **good**. The check counts equal the numbers in the `VERIFY OK (…)` line printed by a direct run of the same command.
3. `snapshot` on E01 (`nosp_ex_mesh_asset`): a PNG appears in the gallery, and the narration and invariants match the snapshot JSON.
4. Idea 10: the `03_plots` gallery shows every `gradient_*` / `margin_*` PNG grouped under `03_plots`, the gate text is verbatim and the timeline lists 4 stages.
5. Press `K` on E01 and `O` on idea 01, then reload: both persist in `tools/viewer/decisions.json`. Touch E01's exe (or rebuild it): E01 shows **stale**.
6. "Run all verify" queues 13 jobs that run serially, and every result matches `ctest -R "^verify_"` pass/fail per target.
7. Start `run_quick` on idea 01, then cancel. Start another, then Ctrl+C the server. `tasklist | findstr /I "nosp_ python"` shows no viewer-spawned child.
8. `ctest -L lint` passes, including the existing `examples_manifest_lint` and `dashboard_launcher`. The viewer is read-only on the manifest and the old dashboard.

### Stage 4: Docs & follow-through

- **Stage 4, Item 1:** `tools/viewer/README.md`: usage, the adapter how-to (a minimal 30-line example source), the decision file semantics and the security notes.
- **Stage 4, Item 2:** one paragraph each in `playground/README.md` (next to `compare_all.bat`) and `scripts/README.md`.
- **Stage 4, Item 3 (optional, after acceptance):** quartile snapshot gallery for step examples (`--start-step k --smoke 1` at 0/25/50/75/100 %), plus optional per-item `viewer.json` hints (preferred visuals, custom headline), read by both adapters if present and never required.
- **Stage 4, Item 4 (decision for the user, not executed here):** whether `scripts/dashboard*` retires in favour of the viewer. It is coordinated with `scripts-modular-folder-restructure`.

---

## 5. Ordered TODO checklist (small, checkable)

**M0: Skeleton and entry point**
- [ ] 1. Create `tools/viewer/{sources,static}/` and `tests/viewer/fixtures/` (Stage 1 Item 1).
- [ ] 2. Write `scripts/viewer.bat` (Stage 1 Item 1).
- [ ] 3. `server.py`: CLI, `/` serving a placeholder page, browser open, clean Ctrl+C (Stage 2 Item 1).
- [ ] 4. Security helpers: header check, origin check, `/file` root guard, plus `test_viewer_security.py` (Stage 3 Item 1).

**M1: Contract and discovery**
- [ ] 5. `sources/__init__.py`: dataclasses, `Source` protocol, `load_all`, `BrokenSource` (Stage 1 Item 2).
- [ ] 6. `step_examples.discover/actions` and manifest fixture tests (Stage 2 Item 2).
- [ ] 7. `playground.discover/actions` and fixture tests (Stage 2 Item 3).
- [ ] 8. `GET /api/sources`, `/api/items`, `/api/items/<key>` (Stage 1 Item 4).

**M2: Reading results (no runs yet)**
- [ ] 9. `interpret.py` and its tests (Stage 2 Item 6).
- [ ] 10. `playground.collect/fingerprint`: verdicts, state, stage visuals/reports/logs (Stage 2 Item 3).
- [ ] 11. `step_examples.collect/fingerprint`: verify-log parser, snapshot JSON/PNG (Stage 2 Item 2).
- [ ] 12. All source and interpret unit tests green (Stage 3 Item 1).

**M3: Jobs**
- [ ] 13. `jobs.py`: queue, Popen, log ring, `.exit` files (Stage 2 Item 4).
- [ ] 14. `POST /api/run`, `GET /api/jobs`, the SSE stream, cancel (Stage 1 Item 4).
- [ ] 15. Step `verify`/`snapshot`/`smoke`/`open_live` commands (Stage 2 Item 2).
- [ ] 16. Playground `run_quick`, plus `run_full` with confirm and estimate (Stage 2 Item 3).
- [ ] 17. `kill_all` on cancel, Ctrl+C and atexit; contract test for no leftover PIDs (Stage 3 Item 2).
- [ ] 18. "Run all verify" (UI-only batching of `verify` actions).

**M4: Decisions**
- [ ] 19. `decisions.py` store and its tests (Stage 2 Item 5).
- [ ] 20. `POST /api/decisions`, `GET /api/decisions/export` (Stage 1 Item 4).
- [ ] 21. Stale and orphaned computation in `/api/items`.

**M5: UI**
- [ ] 22. List pane with chips, filters and search.
- [ ] 23. Detail pane: banner, checks, gate/metrics, timeline.
- [ ] 24. Visuals gallery, lightbox, narration.
- [ ] 25. Markdown subset renderer for reports; log viewer.
- [ ] 26. Action bar, confirm dialog, keep/omit/clear and note, keyboard shortcuts.
- [ ] 27. Live job log over SSE, with auto-refresh on `done`.

**M6: Verification and docs**
- [ ] 28. CTest `viewer_unit` + `viewer_server_contract` (Stage 3 Item 3).
- [ ] 29. Manual acceptance steps 1–8 with the evidence table appended here (Stage 3 Item 4).
- [ ] 30. README + links (Stage 4 Items 1–2).
- [ ] 31. Optional extras (Stage 4 Item 3); the retirement decision (Stage 4 Item 4).

---

## 6. File layout

```
scripts/
  viewer.bat                        ← THE single entry point
tools/viewer/
  README.md
  server.py                         routes, security, startup/shutdown
  jobs.py                           serial queue, subprocess, logs, cancel/kill
  decisions.py                      decisions.json store
  decisions.json                    committed review record (created on first decision)
  interpret.py                      status → headline / why / colour
  sources/
    __init__.py                     contract + auto-registry (make_source(repo) per module)
    step_examples.py                build/examples/examples_manifest.json
    playground.py                   playground/NN_*/ + _output/<idea>/<mode>/
  static/
    index.html                      single-page UI, inline JS/CSS, no CDN
tests/viewer/
  fixtures/                         manifest, verify logs, verdict/state files, stage dirs
  test_viewer_sources.py  test_viewer_decisions.py  test_viewer_interpret.py
  test_viewer_security.py  test_viewer_server_contract.py
build/viewer_runs/                  generated (build tree, not committed)
  <target>/verify.log(.exit)  smoke.log(.exit)  <id>_step<k>.png/.json
  playground/<idea>/<mode>.log(.exit)
```

`server.py` startup outline:
```python
def main(argv=None) -> int:
    a = parse_args(argv)                                   # --port 8130, --no-browser, (--repo, test only)
    repo = a.repo or Path(__file__).resolve().parents[2]
    registry = sources.load_all(repo)
    store = decisions.Store(Path(__file__).with_name("decisions.json"))
    queue = jobs.JobQueue(repo / "build" / "viewer_runs")
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(repo, registry, store, queue))
    except OSError as e:
        print(f"port {a.port} unavailable ({e}); try --port N", file=sys.stderr); return 1
    atexit.register(queue.kill_all)
    print(f"NOSP viewer on http://127.0.0.1:{a.port}/ ({summary(registry)})")
    if not a.no_browser: webbrowser.open(f"http://127.0.0.1:{a.port}/")
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
    finally: queue.kill_all(); srv.server_close()
    return 0
```

---

## 7. Definite Acceptance Criteria

1. **Single entry point:** `scripts\viewer.bat` starts the viewer with no arguments and needs no package installs. `py -3 -c "import tools.viewer.server"` needs nothing beyond the stdlib (checked by grepping imports in `viewer_unit`).
2. **Coverage:** `/api/items` returns exactly one item per manifest row (30 today) plus one per `playground/NN_*` folder (17 today). The counts are derived, never hard-coded, and a test asserts derived = discovered.
3. **Truthful status:** for every playground item, the viewer status equals the mapping of its `verdict.json`, 17/17 on the real tree. For every `verify:true` step example, the viewer status after "Run all verify" equals the `ctest -R ^verify_<target>$` outcome, 13/13. Zero items show `good` without a result artifact (unit-tested).
4. **Interpretation present:** every item with status ≠ `not_run` shows a non-empty headline and why. Every `bad` item names its first failing invariant + location, or its verdict detail.
5. **Decisions:** keep/omit/clear survive a server restart. A fingerprint change shows `stale` on 100 % of the fixture cases. A simulated crash never leaves a truncated or corrupt `decisions.json`.
6. **Extensibility:** a new adapter file in `sources/` appears in `/api/sources` with no edit to any other viewer file (unit-tested). A new manifest row or `NN_*` folder appears on the next `/api/items` call with no restart.
7. **Safety:** all `test_viewer_security.py` cases pass. 0 viewer-spawned processes remain after cancel or after Ctrl+C (contract test plus manual step 7). No full playground run starts without a confirm (409 contract test).
8. **No regressions:** `ctest -L lint` passes, including `examples_manifest_lint`, `examples_manifest_deterministic` and `dashboard_launcher`. `git diff` shows no change under `src/`, `include/`, `playground/_shared/`, any `run_all.bat` or `scripts/dashboard*`.

## Execution log 2026-10-15
M0-M5 implemented as specified (files in §6); fixtures are built programmatically by `tests/viewer/_fixture.py` instead of committed files.

| Acceptance step | Evidence |
|---|---|
| 1 counts / statuses | measured on the real tree: 30 step + 17 playground; playground status == verdict mapping 17/17 (browser view not checked by the agent) |
| 2 verify parity | selftest via the viewer: good, 140 checks, 28 steps, 2 levels == the direct `--verify-all-levels` run |
| 3 snapshot | not run (opens a window; owner) |
| 4 idea 10 gallery | not run (idea 10 has no current plots on disk) |
| 5 keep/omit + stale | contract test (API): decision stored with the server fingerprint, stale after the exe changes |
| 6 run all verify vs ctest | open |
| 7 no leftover children | contract test: cancel kills the child (no PING.EXE left) |
| 8 lint green | `ctest -L lint` 18/18 |
