# Chapter 6: Tests and guards, every one of them

Part of the NOSP playground workflow handbook (`doc/workflow/WORKFLOW.md`, sections 4 and 6 are the overview this chapter expands).

Scope of this chapter: every test, lint and guard that decides whether an idea may be built, queued, started, run inside its flow, recorded, graduated or committed. Nothing here runs anything. Each statement comes from a file that was opened for this chapter; the source is given beside it as `path (function)` or `path:line`. Where a message or an output is shown and it is not copied from a captured run, the text says "reconstructed from the code".

---

## 1. Purpose

A flow may only produce a trusted result when several independent checks agree. Some checks stop a bad idea before it wastes hours of GPU time (queue guards). Some check that the flow itself is honest (integrity checks, rule-9 scans). Some check the repository's bookkeeping (todo, queue, idea-graph lints). Some check the code (CTest lints and unit tests). Some guard the owner's rules: no CPU training, no CPU network inference, winners frozen, one verdict per idea, quick run before full run.

The chapter has four jobs: list every check with its exact source, command, failure text and exception route; give the test set a new idea must pass before it may be queued; say in which order the checks run and which may run in parallel; and give one matrix that shows where each check applies.

---

## 2. The map

### 2.1 Where each check lives

```mermaid
flowchart LR
  subgraph Q["Queue (tools/runq)"]
    Q1>"lanes env refusal"]
    Q2>"lanes CPU guard"]
    Q3>"lanes queue parser"]
    Q4>"pins box"]
    Q5>"build box"]
    Q6>"tests box"]
    Q7>"audit pause"]
  end
  subgraph F["Flow (playground)"]
    F1>"run_all.bat integrity static"]
    F2>"flow CPU rule"]
    F3>"resolve_device"]
    F4>"early guards"]
    F5>"tool self-check"]
    F6>"estimate stage"]
  end
  subgraph I["After the run"]
    I1>"integrity full C1 to C7"]
    I2>"verdict record"]
    I3>"graduation check"]
  end
  subgraph L["Repository lints (CTest and by hand)"]
    L1>"rule-9 lint"]
    L2>"CPU network lint"]
    L3>"todo lints"]
    L4>"idea docs and lineage"]
    L5>"winning ideas lint"]
  end
  Q1 --> Q2 --> Q3 --> Q4 --> Q5 --> Q6 --> F1
  F1 --> F2 --> F3 --> F4 --> F5 --> F6
  F6 --> I1 --> I2 --> I3
  I2 --> L1
  L1 --> L2 --> L3 --> L4 --> L5
```

### 2.2 The queue, box by box

```mermaid
flowchart TD
  A["queue file read (lanes.py parse_queue)"] --> B{"NOSP_ALLOW_CPU_TRAIN set?"}
  B -- yes --> R1["REFUSED, exit 2"]
  B -- no --> C{"CPU network scan (cpu_guard)"}
  C -- hits without exemption --> R2["BLOCKED idea, none of its boxes start"]
  C -- clean or exempt --> D["lane B: build, pins, tests, untimed"]
  D -- build, pins or tests fail --> R3["BLOCKED idea, its lane-A runs skipped"]
  D -- all pass --> E["lane A: wait cooldown, AC power, quiet check"]
  E --> F["run_measured.bat idea [--quick]"]
  F -- quick exit 1 or 2 --> R4["quick blocked, full skipped"]
  F -- quick exit 0, 3 or 4 --> G["full run"]
  G --> H["record_verdict.py --dry-run"]
  H --> I["failure_audit.py report"]
  I -- needs agent audit --> J["AUDIT PAUSE until the pending file is deleted"]
```

### 2.3 Inside a flow

```mermaid
flowchart TD
  S0["run_all.bat calls env.bat"] --> S1{"env.bat: venv and build present?"}
  S1 -- no --> X2["exit 2, flow never starts"]
  S1 -- yes --> S2["check_integrity.bat --static --write-verdict"]
  S2 -- BROKEN --> X1["verdict ERROR, exit 1"]
  S2 -- OK or REVIEW --> S3["run_flow.py: refuse_cpu_training_env"]
  S3 --> S4["source stage: pins"]
  S4 --> S5["tool stage: pinned tool, then self-check"]
  S5 --> S6["network stages: resolve_device, cpu_network_guard"]
  S6 --> S7["early guards before the timed draw"]
  S7 --> S8["estimate stage: scaled from quick run, limit 30 min"]
  S8 --> S9["timing, score, summary: GateSpec decides"]
  S9 --> S10["verdict.json written with provenance"]
```

### 2.4 A new idea's test path before it may be queued

```mermaid
flowchart TD
  N1["folder with run_all.bat, scripts, configs, cpp, tests, README"] --> N2["unit tests: pytest on playground/NN/tests"]
  N2 --> N3["tool self-check (tool's own mode)"]
  N3 --> N4["pins: pin_config.py --check per config"]
  N4 --> N5["static integrity: check_integrity.bat NN --static"]
  N5 --> N6["CPU network scan: lanes --plan on a one-line queue"]
  N6 --> N7["quick run (run_all.bat --quick) and audit"]
  N7 --> N8["estimate stage present and within limits"]
  N8 --> N9["catalog entry, README card, lineage, ideas docs"]
  N9 --> N10["may be queued"]
```

### 2.5 Closing checks, in order

```mermaid
flowchart LR
  K1["build_ideas_docs --check"] --> K2["build_idea_lineage --check"]
  K2 --> K3["test_ideas_docs"]
  K3 --> K4["test_idea_lineage"]
  K4 --> K5["test_todo_tick_consistency"]
  K5 --> K6["test_winning_ideas"]
  K6 --> K7["critical-path --check"]
  K7 --> K8["central build and ctest -L lint"]
  K8 --> K9["final plain-language report"]
```

---

## 3. Step by step: the commands

Run commands from the repository root (the folder that holds `CMakeLists.txt`). Use the training venv (`tools\training\.venv\Scripts\python.exe`) where a script imports flows or needs numpy and torch. Use plain `python` only for lints that read text (the CTest runner uses `Python3_EXECUTABLE`; the lint files avoid 3.10-only syntax, see the comment in `tests/lint/test_no_cpu_network_work.py` (write_baseline)).

### 3.1 Before a build starts (new idea, worker or main session)

| Step | Who | Command | Output | Time |
|---|---|---|---|---|
| 1 | main session | Make the folder: `run_all.bat`, `README.md`, `scripts/run_flow.py`, `configs/*.json`, `cpp/`, `tests/` (PLAYGROUND_RULES section 1) | files | minutes |
| 2 | worker | Write code and tests only. No build, no run, no git (`.agents/parallel_prompt.md`, build prohibition and git ban) | edited files | varies |
| 3 | main session | Build the tool: `playground\NN_*\cpp\build_tool.bat` (writes `build-variants\xNN\`) | tool binary | minutes |
| 4 | main session | Unit tests: `tools\training\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider playground\NN_*\tests` | pass or fail | seconds to minutes |
| 5 | main session | Tool self-check: the tool's own mode (see section 4.13) | exit 0 and "self-check ok" | seconds |
| 6 | main session | Fill and check pins: `tools\training\.venv\Scripts\python.exe .ignore\context\tools\pin_config.py playground\NN_*\configs\<cfg>.json --check` | "N pin keys, M changed, K problems" | seconds |
| 7 | main session | Static integrity: `playground\check_integrity.bat NN --static` | per-check lines | seconds |

Step 6 without `--check` writes the pins (only when there are no problems; see `pin_config.py` main).

### 3.2 Before queueing

| Step | Command | Output | Time |
|---|---|---|---|
| 8 | CPU network scan on a one-line queue: put `NN_idea_name` alone in a file `scratch\one.queue` and run `tools\training\.venv\Scripts\python.exe tools\runq\lanes.py scratch\one.queue --plan --log scratch\plan.log` | `CPU guard NN_...: no CPU network work` or `WOULD BLOCK NN_...` lines | seconds |
| 9 | Quick run, first. The quick-first order (PLAYGROUND_RULES section 14, "Quick runs first") | `run_all.bat --quick` writes `_output\NN\quick\verdict.json` | minutes |
| 10 | Audit the quick run: `tools\runq\failure_audit.py` writes the report (`_output\NN\quick\...`) | flags and first-guess cause | seconds |
| 11 | Catalog entry, README card, lineage, ideas docs (section 3.6) | regenerated files | minutes |

Use `scratch\` for scratch files; the scratch folder of a session is the right place (the session notes say so).

### 3.3 At queue start (the queue run itself)

The queue runs the checks in this order (`tools/runq/lanes.py` `main`, `Lanes.run`):

1. `env_refusal()`: refuse with exit 2 when `NOSP_ALLOW_CPU_TRAIN` is set.
2. Parse the queue file (`parse_queue`): duplicate ideas, unknown flags, untimed stage names that look timed, empty items.
3. Missing folder check: `no such playground folder`.
4. `cpu_guard()` for every idea, before any box.
5. For each idea, in queue order: lane B boxes (`build`, `pins`, `tests`, `untimed`), then lane A boxes (`quick`, `full`), with cooldown, AC power and quiet check in front of each lane A box.
6. After each full run: `record_verdict.py <idea> --dry-run`, then `failure_audit.py`, then the audit pause if needed, then `graduate_if_clean.py <idea>` (a check that writes nothing unless the queue runs with `--auto-graduate`).
7. At the end: leftover lane-B boxes run, one line per blocked idea (`SUMMARY blocked`), `DONE`, exit 1 if any idea is blocked, else 0.

Command: `tools\training\.venv\Scripts\python.exe tools\runq\lanes.py <queue file> [--plan] [--log PATH] [--fill-pins] [--allow-cpu-network IDEA] [--no-audit-pause] ...` (flags: `main` in `tools/runq/lanes.py`).

### 3.4 Inside the flow (every run of an idea)

1. `run_all.bat` calls `_shared\env.bat` (exit 2 when the venv or `build\bin\nosp_datagen.exe` is missing; message lines "[playground] training venv not found" or "[playground] build not found").
2. `run_all.bat` calls `playground\check_integrity.bat "%~dp0." --static --write-verdict` (quick mode adds `--quick`). BROKEN gives exit 1 and an ERROR verdict.
3. The launcher runs `scripts\run_flow.py`; the flow's own entry calls `refuse_cpu_training_env()` before any stage, then `PIPE.main()`.
4. Stages run in order. Stage-level guards are listed in section 4.10 and 4.11.
5. The deciding stage calls `ctx.decide_gate(GATE_SPEC.evaluate(rows))` (PLAYGROUND_RULES section 8). The verdict is written with provenance.

### 3.5 After a run

| Step | Command | Output |
|---|---|---|
| 12 | Full integrity: `playground\check_integrity.bat NN` (no `--static`: all seven checks) or `tools\training\.venv\Scripts\python.exe playground\_shared\compare_all.py` | per idea: `OK`, `BROKEN: ...`, `REVIEW: ...` |
| 13 | Verdict record draft: `record_verdict.py <idea> --dry-run` (run by lanes after a full run) | draft in `tools\runq\state\records\` |
| 14 | Failure audit: `tools\runq\failure_audit.py <idea> [full|quick]` | report, `needs_agent_audit` |
| 15 | Clean-PASS check (section 5 rule 11): `tools\training\.venv\Scripts\python.exe tools\runq\graduate_if_clean.py <idea>` (writes nothing; `--apply` graduates a clean PASS). The graduation itself: `tools\training\.venv\Scripts\python.exe tools\docs\graduate_idea.py <idea> --evidence "..."` | `winning_ideas\<idea>\GRADUATION.md` |

### 3.6 Before a commit and at the close

| Step | Command | Source |
|---|---|---|
| 16 | Rebuild the idea cards and index: `tools\training\.venv\Scripts\python.exe -B tools\docs\build_ideas_docs.py` | `tools/docs/build_ideas_docs.py` |
| 17 | Rebuild the lineage: `tools\training\.venv\Scripts\python.exe -B tools\docs\build_idea_lineage.py` | `tools/docs/build_idea_lineage.py` |
| 18 | Stale check of the cards: `... build_ideas_docs.py --check` | exit 1 when stale |
| 19 | Stale check of the lineage: `... build_idea_lineage.py --check` | exit 1 when stale |
| 20 | Central build and CTest lints: `cmake --preset release`, `cmake --build --preset release`, `ctest --test-dir build -C Release -L lint --output-on-failure` (`.agents/parallel_prompt.md` Phase 5) | CTest labels `lint` |
| 21 | Critical-path drift: `node .ignore\scripts\critical-path.mjs --check .ignore\todo\todo.md` (registered only when `node` is found at configure time) | CTest `todo_critical_path_drift_lint` |
| 22 | Timed-run lock check before a commit: `python tools\runq\timed_lock.py --check` (exit 0 when no timed run holds the lock; exit 3 with the lock's content when one does) | `tools/runq/timed_lock.py` |

### 3.7 Parallel or one after another

See section 6.5 for the table of speed classes. Short rule: lints that read files can run in one batch; anything that trains, uses the GPU, times a draw, or launches a server runs alone.

---

## 4. Reference: every test and guard, one card each

Card fields: **Path**, **Protects** (rule and source), **Scans or asserts**, **When and command**, **Failure looks like**, **Fix**, **Exception**, **Known false alarms or old failures**.

### 4.1 Queue guards (`tools/runq/lanes.py`)

#### Q1. Environment refusal (`env_refusal`)
- **Path:** `tools/runq/lanes.py` (`env_refusal`, line 416; constant `ALLOW_CPU_TRAIN_ENV` line 87).
- **Protects:** PLAYGROUND_RULES section 14 and owner item 123 ("no CPU training"). The variable exists for unit tests only.
- **Scans or asserts:** the environment variable `NOSP_ALLOW_CPU_TRAIN`. Refused when it is set, non-empty and not `0`.
- **When and command:** queue start, and also in `--plan` mode (`run()` checks before anything else). Command: `lanes.py <queue> --plan`.
- **Failure looks like:** `REFUSED: NOSP_ALLOW_CPU_TRAIN='1' is set in the environment. That variable exists for unit tests only; the run queue does not start with it (owner rule 2026-11-18: no CPU training, no CPU network inference). Unset it and queue again.` The process exits 2 and no box starts.
- **Fix:** open a new shell without the variable (or `set NOSP_ALLOW_CPU_TRAIN=` in that shell); never run the queue with it.
- **Exception:** none. The queue refuses at start.
- **Known issues:** none recorded.

#### Q2. CPU network guard in the queue (`cpu_guard`, `cpu_hits`, `load_cpu_scanner`)
- **Path:** `tools/runq/lanes.py` (`cpu_guard` line 848, `cpu_hits` line 830, `load_cpu_scanner` line 427, `CPU_SCANNER` line 86, `CPU_BLOCK_LINES` line 88).
- **Protects:** PLAYGROUND_RULES section 14 (CPU network work needs a declared reason; the queue refuses it). Owner item 123 and the todo `queue-refuses-cpu-network-work` (todo.md, line 60).
- **Scans or asserts:** it loads `tests/lint/test_no_cpu_network_work.py` by path and calls the lint's own `scan_idea` (patterns in section 4.4) and `exemptions` / `covers`. An open hit is one that no `cpu_network_work` entry covers. The lint's baseline file is never read here (lanes docstring: "The lint's baseline excuses nothing here").
- **When and command:** queue start, once for all ideas, before any box. Also `--plan`, where it prints `WOULD BLOCK` instead of `BLOCKED`.
- **Failure looks like:** `BLOCKED <idea>: CPU network work: <file>: <pattern>` (up to 10 lines, then `... and N more CPU network hit(s) in <idea>`), then `BLOCKED <idea>: none of its boxes start (exempt a hit in its config with cpu_network_work, or the owner can let it through with --allow-cpu-network)`. The summary line is `SUMMARY blocked <idea>: CPU network work (<n> hit(s); first <file>: <pattern>)`.
- **Fix:** move the network to the GPU (training, build-time inference, run-time inference: PLAYGROUND_RULES section 14), or declare the CPU path in the config (next line).
- **Exception:** a `cpu_network_work` list in one of the idea's `configs/*.json`: `[{"where": "<file, file name, stem, folder, or stage>", "why": "<reason>"}]`. Both `where` and `why` must be non-empty (`exemptions`, `test_no_cpu_network_work.py`). The owner confirms the path (section 14: "the owner confirms it"). Owner override for one run: `lanes.py ... --allow-cpu-network IDEA` (logged as `OWNER OVERRIDE`). The override does not reach a broken scanner.
- **Known issues:** a missing or broken scanner blocks every idea (`CPU network scanner unusable ...: nothing runs without it`). See open point O-2 about the baseline.

#### Q3. Queue parser (`parse_queue`)
- **Path:** `tools/runq/lanes.py` (`parse_queue`, line 106; `TIMED_WORDS` line 79).
- **Protects:** the queue format; section 8 and 14 (lane B never runs timed or GPU stages).
- **Scans or asserts:** `#` starts a comment; the first token is the idea folder (its name after path separators); flags allowed: `--no-quick`, `--no-full`, `--quick-only`, `--no-build`, `--no-tests`, `--force-quick`, `--untimed=a,b` or `--untimed a,b`. An idea may appear once. An untimed stage name containing any of `draw`, `tim`, `score`, `summary`, `render`, `gpu`, `bench`, `pick` is refused. An item must have something to do.
- **When and command:** every queue read (`--plan` too).
- **Failure looks like:** `queue line <n>: <idea> is queued twice`; `queue line <n>: unknown flag '<flag>'`; `queue line <n>: stage(s) [...] look timed or GPU; lane B never runs them`; `queue line <n>: nothing to do for <idea>`. The run prints it and exits 2.
- **Fix:** correct the line; for an untimed stage, rename it or leave it to the timed run.
- **Exception:** none.
- **Known issues:** the `TIMED_WORDS` match is substring-based, so a harmless stage name containing `tim` is refused too (a stricter, deliberate choice in the code).

#### Q4. Pins box (`check_pins`, `pin_problems`)
- **Path:** `tools/runq/lanes.py` (`pin_problems` line 253, `check_pins` line 633, `boxes_for` line 327, `PIN_TOOL` line 72).
- **Protects:** PLAYGROUND_RULES section 10 (every executable a flow runs is a verdict input), and the pin rule that the pin tool documents (`.ignore/context/tools/pin_config.py`, module docstring "resume file section 3").
- **Scans or asserts:** every `configs/*.json` of the idea: every 64-hex sha256 key, its target file, and whether the stored value is empty or stale. The tool's `walk` is imported and run in this process on the config. Entries with no rule (a key that maps to no file) are excluded: they are logged by the idea's own flow, not blocked here (comment at line 247-249: they "wrongly blocked ideas 128, 129, 133, 143, 144").
- **When and command:** lane B box `pins`, at every real queue run (not in `--plan`, where the box only prints `WOULD RUN`). Fill mode: `lanes.py ... --fill-pins` (calls `pin_config.py <config>` for each config).
- **Failure looks like:** `PIN <idea> <config>.json <key path>: pin is empty` or `... pin is stale`, or `PIN <idea> <config>.json <problem>` when the tool itself breaks. The box returns 1 and the idea is `BLOCKED <idea>: pins failed (exit 1)`; its lane-A runs are skipped.
- **Fix:** run the pin tool with `--check` to see the rows (card 5), then fill the pins (`pin_config.py <config>` without `--check`), then queue again. Never edit a pin by hand.
- **Exception:** none in the code. The no-rule rows are not blocking (above).
- **Known issues:** the pin of the sibling `tool` was once filled with the top-level tool's hash (bug, owner item 81; fixed 2026-11-17 by the comment in `pin_config.py` walk: "a nested section's own tool; bug fixed 2026-11-17").

#### Q5. Build box and build skip (`build_skip_reason`)
- **Path:** `tools/runq/lanes.py` (`build_skip_reason` line 217; box built in `boxes_for`).
- **Protects:** a stale tool must not be used; a pinned tool is not rebuilt for nothing.
- **Scans or asserts:** no `cpp\build_tool.bat` → skip. No config tool → build runs. Every config tool with a pin equal to its sha256 → skip ("tool sha256 equals the pinned tool_sha256"). Otherwise the build runs: `cmd /c playground\NN\cpp\build_tool.bat`.
- **When and command:** lane B box `build`, when `item.build` is true (not `--no-build`) and the folder has `cpp`.
- **Failure looks like:** `BLOCKED <idea>: build failed (exit N)` (the box exit code is the build script's).
- **Fix:** read the build log in `tools\runq\state\boxes\<idea>__build.txt` and fix the source or the script. Rebuilding the tool changes its hash: then fill the pins (Q4).
- **Exception:** `--no-build` in the queue line (the build is skipped by the queue, not by the code).
- **Known issues:** a build started while lane A cools gets `CMAKE_BUILD_PARALLEL_LEVEL=2` by default (`--cooling-build-jobs`), which is a heat rule, not a test.

#### Q6. Tests box and hash skip (`tests_hash`, `after`)
- **Path:** `tools/runq/lanes.py` (`tests_hash` line 204; the tests box is built in `boxes_for` (line 327 onward); skip in `skip_reason` line 558).
- **Protects:** the idea's own unit tests pass before any timed run.
- **Scans or asserts:** runs `<VENV_PY> -m pytest -q -p no:cacheprovider playground\NN\tests` with `PYTHONDONTWRITEBYTECODE=1`. Skipped when the folder is missing (`no tests folder`) or when the hash over `scripts/`, `tests/` and `configs/` equals the hash of the last passing pass in `tools\runq\state\hashes.json`.
- **When and command:** lane B box `tests`, unless `--no-tests` in the queue line.
- **Failure looks like:** `BLOCKED <idea>: tests failed (exit N)`; pytest's own failure lines are in `tools\runq\state\boxes\<idea>__tests.txt`.
- **Fix:** fix the test or the code; the hash changes and the tests run again.
- **Exception:** `--no-tests` in the queue line. The hash skip is not an exception: it only re-runs when files change.
- **Known issues:** the state file is written only after a pass (`after`, the `tests` branch).

#### Q7. Untimed stages (`--untimed`)
- **Path:** `tools/runq/lanes.py` (box in `boxes_for`; `after` branch for `untimed`).
- **Protects:** stages that prepare data must not use the GPU or many threads while a timed run waits.
- **Scans or asserts:** runs `<VENV_PY> scripts\run_flow.py --only <stage>` with `NOSP_ORT_THREADS=3` (`--ort-threads`).
- **When and command:** lane B box `untimed:<stage>`, only for stages named in the queue line.
- **Failure looks like:** `WARN <idea>: untimed stage <stage> failed (exit N); its later untimed stages are dropped and the timed run re-runs them`. This does not block the idea.
- **Fix:** fix the stage. The timed run re-runs it.
- **Exception:** the stage name itself (refused when it looks timed, Q3).
- **Known issues:** the owner's rule of 2026-11-18 (item 123) applies to untimed stages too: a network stage on the CPU is refused by the CPU lint and the flow rules, even when untimed. The queue's `untimed` box does not check the network device by itself.

#### Q8. Quick-run gate and code hash (`OK_QUICK_EXITS`, `code_hash`, `after`)
- **Path:** `tools/runq/lanes.py` (`OK_QUICK_EXITS` line 84; `code_hash` line 208; `after` quick branch).
- **Protects:** PLAYGROUND_RULES section 5 (`--quick` is a smoke test, never a verdict) and the owner's "quick runs first" rule (section 14).
- **Scans or asserts:** the quick run is skipped when the code hash (scripts, configs, cpp, run_all.bat, `playground/_shared/*.py`, the config tools' binaries) equals the hash of the last quick run (unless `--force-quick`). After the quick run: exit 0, 3 or 4 is accepted (PASS, INCOMPLETE, FAIL: "the wiring ran"); exit 1 (ERROR) or 2 (environment missing) blocks the idea.
- **When and command:** lane A box `quick`, unless `--no-quick` or `--quick-only` is off; the full run is `--no-full` to skip.
- **Failure looks like:** `BLOCKED <idea>: quick run exit 1; its full run is skipped`, then `audit_gate(idea, "quick")` runs.
- **Fix:** read `tools\runq\state\boxes\<idea>__quick.txt` and the idea's `_output\NN\quick\` records.
- **Exception:** `--force-quick`.
- **Known issues:** the hash includes `run_all.bat` and `playground/_shared/*.py`, so an edit in shared code makes every idea's quick run run again.

#### Q9. Lane-A window: cooldown, AC power, quiet check
- **Path:** `tools/runq/lanes.py` (`cooldown` line 696, `wait_ac` line 751, `quiet` line 767, `quiet_wait` line 473; `QUIET_TOOL` line 73).
- **Protects:** thermal and power conditions for timed runs (owner items 64, 73, 82; `.ignore/context/tools/`).
- **Scans or asserts:** the GPU temperature (nvidia-smi, every `poll_s`) must be below `--temp-limit` (47 C); or `--cooldown-max-min` (50 min) has passed since the last lane-A run. On AC power only: `wait_ac` waits while the battery reports BatteryStatus 1. Quiet check: `watch_quiet_gpu.ps1 -Need 6 -Threshold 1.5 -LimitMinutes 15`, up to 4 tries.
- **When and command:** before each lane-A box (all of them, quick and full). `--plan` skips the waits.
- **Failure looks like:** log lines `WAIT cooldown_s=...`, `quiet watcher try N`, `quiet watcher exit N`; no block: the window runs anyway after the last try (marked `NOQUIET` in the record, per the workflow overview).
- **Fix:** let the machine cool; plug in the laptop; check the fans.
- **Exception:** `--no-first-cooldown` for the first run only; `--stable-start` (opt-in) ends a cooldown when the GPU is below 50 C with a flat slope.
- **Known issues:** the battery run of idea 132 (owner item 82) shows why `wait_ac` exists.

#### Q10. Audit pause (`audit_gate`)
- **Path:** `tools/runq/lanes.py` (`audit_gate` line 799; `Config.audit_pause`, `audit_pending`), `tools/runq/failure_audit.py` (`audit`, `write_audit`, `metric_flags`, `first_guess`).
- **Protects:** owner item 76 (failure audit flow): every FAIL, INCOMPLETE, BLOCKED, ERROR or UNKNOWN result, and any flagged result, gets a first-pass report and, when `needs_agent_audit` is true, a pause of lane A.
- **Scans or asserts:** `failure_audit.py` reads the run's state and verdict and flags, among others: `path_share` (harness_bug), `zero_threshold` (harness_bug), `seeds_identical` (harness_bug), `count_vs_time` (gate_baseline), `counted_loss` (inference), `decision_heavy` (inference), `low_headroom` (no_headroom), `degenerate` (training_data), `pins` (harness_bug). `needs = verdict in (FAIL, INCOMPLETE, BLOCKED, ERROR, UNKNOWN) or any flag`.
- **When and command:** after each full run, and after a quick run that blocked the idea. Pending file: `tools\runq\state\AUDIT_PENDING.json`.
- **Failure looks like:** `AUDIT PAUSE <idea> <mode>: lane A waits for the agent audit; delete <pending> to resume`, logged every 10 min (`audit_beat_s`).
- **Fix:** run the read-only agent audit described in `.ignore/implementation/failure_audit_flow.md`, record its result in the todo, then delete the pending file.
- **Exception:** `--no-audit-pause` writes the report but never pauses.
- **Known issues:** none recorded in the code files read.

#### Q11. Verdict record draft (`record`) and record checks
- **Path:** `tools/runq/lanes.py` (`record` line 783), `tools/runq/record_verdict.py`.
- **Protects:** a verdict reaches the backlog only through the main session's reading (owner item 119 and 124: "drafted by tools/runq/record_verdict.py from the files; the reading is the main session's").
- **Scans or asserts:** runs `record_verdict.py <idea> --dry-run`; writes a draft. No file is changed in the backlog.
- **When and command:** after each full run, when `full/verdict.json` exists.
- **Failure looks like:** `RECORD <idea>: no full/verdict.json, nothing to draft` (no block).
- **Fix:** none needed for a run that has no full verdict.
- **Exception:** none.
- **Known issues:** the draft is only a draft; see section 7 example 3.

**Run limits and the commit check (added 2026-11-19).** Two guards close the gap between the rules and the code. The run limits in `tools/runq/lanes.py` (PLAYGROUND_RULES sections 16 and 17) refuse a full run whose estimate is missing or above `--max-full-min` (default 180 minutes), before any cooldown, with `REFUSE <idea> full: ...` and the idea blocked. The estimate is the queue line's `--estimate-min N` and nothing else; a quick run's estimate file is logged as information only (`ESTIMATE FILE`, tagged "(quick-run figure)" when it is a quick run's own size, and `WARN estimate mismatch` when it is more than a factor of 2 away), so a file alone never allows a run. A quick-only item needs no estimate. While a full run runs, it is stopped at `--overrun-factor` (default 1.5) times its estimate by `taskkill /T /F` on its own process tree, logged as `OVERRUN`, and recorded as stopped on overrun (exit 124), never as FAIL. `--no-run-limits` turns all of this off and is logged loudly; use it only for the owner's own runs. The commit check `tools/runq/commit_check.py`, run before `git commit`, exits 1 with one `PROBLEM` line each for a live timed run, a staged file over `--max-mb` (default 20 MB), a staged scratch path or heavy data type under `playground/_output`, or a commit message (`--message` or `--message-file`) with a body or a `Co-Authored-By` line; exit 2 means git could not be read.

**Standard run files and their helpers (added 2026-11-19).** Three helpers in `tools/runq` are the standard for new ideas, and no shared playground code is used. `breakdown.py` writes `breakdown.json` (time budget, gap to the best case, share of views per path). `guard_report.py` writes `guard_report.json`: every guard unit is checked and the stage fails once, after the last unit. `reported_arms.py` writes `reported_arms.json` (every arm timed on the gate's views), which `graduate_if_clean.py` reads for the faster-arm check. Their tests are in `tools/runq/tests` and run in the CTest set as `runq_tools_tests` (`CMakeLists.txt`, lint label). No existing verdict was changed to add these files. Sources: the three modules' docstrings; `playground/PLAYGROUND_RULES.md` section 17. Graph: `RUL_STD_RUN_FILES`, `GRD_GUARD_REPORT`, `ART_REPORTED_ARMS`.

### 4.2 The pin tool (`.ignore/context/tools/pin_config.py`)

- **Path:** `.ignore/context/tools/pin_config.py` (87 lines; `walk` line 25, `main` line 69).
- **Protects:** the pin rule (resume file section 3): every hash in an idea config must name the file it hashes.
- **Scans or asserts:** a key that is an existing repo file path gets that file's sha256. A key `<x>_state_sha256` (or `state_sha256`) hashes `<root>/state.json`, where the root is `<x>_root` (or `root`). `tool_sha256` hashes the sibling `tool` first (in the same JSON object), else the top-level `tool`. An `<x>_sha256` next to `<x>` (an existing file) hashes that file. A `{ "path": ..., "sha256": ... }` object takes the single sibling that names an existing file (more than one: `ambiguous`). Values must be empty or 64 lowercase hex characters.
- **When and command:** `tools\training\.venv\Scripts\python.exe .ignore\context\tools\pin_config.py playground\NN_*\configs\<cfg>.json --check` (report only) or without `--check` (writes when no problem). The queue calls it through `pin_problems` (in process) and `--fill-pins`.
- **Failure looks like:** `PROBLEM <path>.<key> <reason>` where the reason is `no rule` (no mapping), `missing <target>` (the file does not exist), or `ambiguous: N sibling files`; then `<config>.json: N pin keys, M changed, K problems`. Exit 1 when any problem.
- **Fix:** correct the key name or the file path so the rule maps to a file; or make the file exist.
- **Exception:** none in the tool. The queue treats `no rule` as a warning (Q4).
- **Known issues:** `REPO` is found from the tool's own location (`Path(__file__).resolve().parents[3]`, line 13), so a checkout elsewhere is fine (open point O-3 is closed). Owner item 81 (2026-11-17): the first version filled every `tool_sha256` with the top-level tool's hash; fixed.

### 4.3 The integrity checker (`playground/_shared/integrity.py`) and its launcher

- **Path:** `playground/_shared/integrity.py` (606 lines), launcher `playground/check_integrity.bat`, idea launchers call it: `playground/149_gpu_resident_visibility/run_all.bat` (line "call ... check_integrity.bat ... --static --write-verdict").
- **Protects:** PLAYGROUND_RULES rule 10 ("a verdict counts only with integrity OK"). The flow must not certify itself: the checker lives outside every idea folder.
- **Scans or asserts (checks, list at `CHECKS` line 80):** `no-fake-data` (C1), `launcher` (C2), `exit-code-propagates` (C3), `verdict-matches-gate` (C4), `verdict-is-legitimate` (C5), `verdict-is-not-trivial` (C6), `stage-dirs-match-flow` (C7). The static set (`STATIC`, line 82) is C1, C2 and C4.
- **When and command:** `playground\check_integrity.bat [IDEA ...] [--static] [--json] [--write-verdict] [--quick]`. Without idea names it checks every folder whose first two characters are digits (`ideas()`). An idea name is matched as a prefix (`_resolve`). The launcher forwards `%*` to `integrity.py`. The module docstring says `compare_all.py` calls the checker for the full set; `compare_all.py` imports the module and calls `check_idea` directly (line 74).
- **Outcome:** exit 0 when no idea is BROKEN; exit 1 otherwise. REVIEW does not change the exit code. With `--write-verdict`, a BROKEN idea gets `verdict.json` = ERROR, with `gate` "(not evaluated: integrity check failed)" and `detail` "integrity BROKEN: <check>: <reason>"; an older `verdict.json` is renamed to `verdict.superseded-<UTC>.json`.
- **Output format:** one line per idea `<idea>: <summary>` (summary is `OK`, or `BROKEN: <check>: <reason>` or `REVIEW: ...`, the first BROKEN wins, then the first REVIEW), then one line per check: `    <check, 24 wide> <status>: <reason>  [<file:line>]`.
- **Fix:** each check has its own card below. Never fix an integrity message by editing the checker or the baseline to make it pass; fix the flow or the verdict.
- **Exception:** the rule-9 baseline for imported tools (card 4.8). No other exception file exists.
- **Known issues:** see the cards and open points O-1, O-4, O-5.

#### 4.3.1 C1 no-fake-data (`check_no_fake_data`, line 130)
- **Protects:** rule 9 (fake data is forbidden) and the decorative-training rule.
- **Scans or asserts:** `rule9_patterns.check_files` on the flow's `scripts/*.py` (`_scripts`), plus `decorative_check` over the flow and `_shared/*.py` (kept only when the violation's path is a flow file), plus imported tools (`_imported_rule9`: hits in tools/ modules that the flow imports, transitively, against `tests/lint/rule9_imported_baseline.txt`). Rule names: the seven in `rule9_patterns.RULES`.
- **When and command:** every integrity run (static and full).
- **Failure looks like:** `BROKEN: <rules> (<n> hit(s)): <snippet>` at `<file>:<line>`; for an imported module not in the baseline: `BROKEN: <rule> in an imported tools module, not in the rule-9 baseline (<n> hit(s)): <snippet>`; a grandfathered hit: `REVIEW: <n> grandfathered rule-9 hit(s) in imported tools module(s): ...`; a syntax error: `BROKEN: cannot verify: <msg>`.
- **Fix:** replace the fake pattern: measure the number or declare the step with `S.not_implemented(...)`; see the rule-9 card 4.8 for the patterns.
- **Exception:** imported tools only: a line in `tests/lint/rule9_imported_baseline.txt` (format `path::rule::snippet`). Who grants: the main session with the owner's decision; the lint says a baseline line may only shrink.
- **Known issues:** see open point O-1 (decorative-training is a warning in the lint, BROKEN here).

#### 4.3.2 C2 launcher (`check_launcher`, line 165)
- **Protects:** rule 2 (exit code) and rule 10 (the checker runs before the flow).
- **Scans or asserts** (lines of `run_all.bat` not starting with `rem` or `::`): (a) `%errorlevel%` inside a `( )` block (depth from counting parentheses) → BROKEN; (b) no line matching `check_integrity.bat` → BROKEN; (c) the checker line after the flow line (`scripts\run_flow.py`, not an `if` line) → BROKEN; (d) the flow line not followed by `exit /b %errorlevel%` (the next non-empty line) → BROKEN.
- **When and command:** every integrity run.
- **Failure looks like:** `BROKEN: %errorlevel% inside a ( ) block expands at parse time (returns 0 on FAIL); use the goto :stub form` at `run_all.bat:<line>`; `BROKEN: does not call check_integrity.bat`; `BROKEN: calls check_integrity.bat after the flow`; `BROKEN: the flow line is not followed by 'exit /b %errorlevel%'`; `BROKEN: run_all.bat is missing`.
- **Fix:** copy the layout of `playground/149_gpu_resident_visibility/run_all.bat`: the checker call first, `if not exist "%~dp0scripts\run_flow.py" goto :stub`, the flow line followed by `exit /b %errorlevel%`, and the stub in a `:stub` label.
- **Exception:** none.
- **Known issues:** the check is text-based (line by line), so a launcher that is correct but written in another layout is flagged (intended, conservative).

#### 4.3.3 C3 exit-code-propagates (`check_exit_code_propagates`, line 207)
- **Protects:** rule 2 (the launcher returns the flow's decision: 0, 1, 3, 4 as given; 3 without a flow).
- **Scans or asserts:** copies the idea's launcher into a scratch copy with stub flows (`_STUB_ENV`, `_STUB_FLOW` writes `sys.exit(int(os.environ['NOSP_STUB_EXIT']))`, `_STUB_VERDICT` exits 3), runs it for each exit code and for a missing flow, and compares the returned codes.
- **When and command:** full integrity only (not `--static`).
- **Failure looks like:** `BROKEN: <reason>` from the stub run, or `BROKEN: cannot verify: <exc>`.
- **Fix:** the launcher must end with `exit /b %errorlevel%` after the flow (C2) and must not wrap the call in a `( )` block.
- **Exception:** none.
- **Known issues:** runs a scratch copy: time and disk use are small, but it does run a batch file. It is part of the full check only.

#### 4.3.4 C4 verdict-matches-gate (`check_verdict_matches_gate`, line 272)
- **Protects:** rule 8 ("declare the gate twice, decide once") and rule 10.
- **Scans or asserts:** the AST of the flow's `scripts/*.py` plus `_shared/stages.py` and `_shared/family_root.py`: any call named `decide` (direct `ctx.decide(...)`) → BROKEN. Calls named `decide_gate` or `m2_summary` count as gate decisions. If the flow decides (or uses `m2_summary` / `family_root`), `describe_gate` runs `run_flow.py --describe-gate` (declarations only) and must return a `gate_spec`; the spec must be consistent with the gate sentence (`gate_spec.spec_consistency_errors`).
- **When and command:** every integrity run (static and full). This check runs `--describe-gate` in a subprocess (no stage runs).
- **Failure looks like:** `BROKEN: decides with a direct ctx.decide(...) instead of GateSpec.evaluate + ctx.decide_gate` at `<file>:<line>`; `BROKEN: the flow decides a gate but declares no GateSpec`; `BROKEN: <spec error>`; `BROKEN: cannot verify: --describe-gate exited N: ...`.
- **Fix:** use `ctx.decide_gate(GATE_SPEC.evaluate(rows))`; declare `gate_spec=GateSpec(...)` beside the free-text gate; make the quantifier match the quoted gate sentence (`gate_spec.py`).
- **Exception:** none.
- **Known issues:** a false alarm: any call named `decide` is flagged, even when it is not a verdict. Owner item 103 (2026-11-17): idea 131's reuse test was a function named `decide` (`onion_anchor_core.py:271`, called at :737); renamed to `reuse_decision`; the check then read OK.

#### 4.3.5 C5 verdict-is-legitimate (`check_verdict_is_legitimate`, line 326)
- **Protects:** rule 10: a full verdict counts only when it came from today's code, today's binaries and the declared gate.
- **Scans or asserts, in this order** (reads `_output\<idea>\full\verdict.json`): (1) a verdict that is not PASS or FAIL → N/A; (2) `mode` must be `full`; (3) `provenance` must exist ("cannot verify: no provenance (verdict predates the integrity check); re-run the flow"); (4) `flow_sha256` and `shared_sha256` must equal today's hashes (`code_hashes`); (5) `imported_sha256` (tools/ modules the flow imports) must equal today's, when recorded; missing record → REVIEW note; (6) stages resumed from older code (`classify_stages`): stale → BROKEN; cosmetic (`NOSP_COSMETIC_CHANGE`) → REVIEW note; scoped → OK note; (7) datasets: `_dataset_problem`; (8) each binary in `provenance.binaries`: exists, sha256 unchanged; (9) a `gate_spec` must be recorded; (10) early FAIL from a pre-check (`detail` starts with "stopped early", no total) passes the row rules; (11) `total >= min_units` for each spec; (12) a model-scored gate (`model_scored`) needs `predictions` with a `model_sha256` each.
- **When and command:** full integrity only (after a run; `compare_all.py`; `check_integrity.bat <idea>`).
- **Failure looks like:** `BROKEN: full/verdict.json records mode 'quick'`; `BROKEN: cannot verify: no provenance ...`; `BROKEN: flow_sha256 differs from today's code: the verdict came from older code` (or `shared_sha256 ...`); `BROKEN: imported tools module(s) differ from the verdict's record ...`; `BROKEN: stage(s) [...] resumed from older code`; `BROKEN: binary <path> was rebuilt after the run`; `BROKEN: binary <path> is gone`; `BROKEN: no GateSpec recorded`; `BROKEN: <total> <unit> rows < required <min>`; `BROKEN: model-scored gate, but no predictions with a model_sha256 were recorded (was the trained model actually evaluated?)`.
- **Fix:** re-run the flow after the code change (the verdict is then honest). Do not edit `verdict.json`. A rebuilt binary means a re-run of every idea that records it.
- **Exception:** none in the check. The owner's override is a graduation option only (card 4.12).
- **Known issues:** the model-scored message is a false alarm when the gate is model-scored but the run had no model file to record: owner item 116 (2026-11-17), ideas 125 and 145 graduated with `--owner-override`; open follow-up: record `model_sha256` in the next variants (ideas 146-148), so they graduate without an override.

#### 4.3.6 C6 verdict-is-not-trivial (`check_verdict_is_not_trivial`, line 473)
- **Protects:** a verdict that compares against a weak or nested baseline is not a result. Never BROKEN.
- **Scans or asserts:** each GateSpec: `baseline` must be declared; `baseline_nested` must be false; `units.views >= min_views_full`; `units.seeds >= min_seeds_full`.
- **When and command:** full integrity (after a run).
- **Failure looks like:** `REVIEW: baseline not declared`; `REVIEW: baseline '<b>' is nested in the model's choices`; `REVIEW: <views> views < <min>`; `REVIEW: <n> seed(s) < <min>`; `REVIEW: no GateSpec to judge the baseline by`.
- **Fix:** declare the baseline; run enough views and seeds; or the owner accepts the REVIEW (the verdict stays, the summary says REVIEW).
- **Exception:** the owner's decision (manual). Nothing in code.
- **Known issues:** none recorded.

#### 4.3.7 C7 stage-dirs-match-flow (`check_stage_dirs_match_flow`, line 500)
- **Protects:** stale output of an older flow must not look like a current stage.
- **Scans or asserts:** the stage names of `--describe-gate` give the expected folder names `NN_<name>`; any folder under `_output\<idea>\<mode>\` (full and quick) that matches none is listed.
- **When and command:** full integrity.
- **Failure looks like:** `REVIEW: <n> stage folder(s) match no stage of the current flow (<idea>/<folder>, ...); stale output of an older flow, delete by hand`.
- **Fix:** delete the stale folder by hand (the code says "delete by hand"; nothing deletes it).
- **Exception:** none; REVIEW only.
- **Known issues:** none recorded.

#### 4.3.8 Rule-9 pattern checker (`playground/_shared/rule9_patterns.py`)
- **Path:** `playground/_shared/rule9_patterns.py` (237 lines). Entry points: `check_file` (line 192), `decorative_check` (line 199), `check_files` (line 227), `tree_files` (line 234).
- **Protects:** rule 9 (fake data forbidden). Each rule cites the evidence it would have caught (module docstring: the 2026-10-09 evidence in `todo.md`).
- **Scans or asserts (AST, never regex over source; `RULES` line 20):**
  - `random-in-eval`: a call starting with `np.random.`, `numpy.random.`, `random.` or `torch.rand`, outside a function whose name starts with `train` or `split` (`_TRAIN_OR_SPLIT`).
  - `oracle-plus-noise`: `X + (Y - X) * expr` where `{X, Y}` are an oracle-like name (`opt|oracle|best`) and a SAH-like name (`sah`).
  - `constant-added-to-measured`: a constant (float with absolute value at least 1e-6, or `np.where` with three args where two are constants) added to a name matching `headroom|cost|gain|vh`.
  - `formula-label`: an assignment to a name matching `label|target|budget` whose value is `clip(...)` of a binary expression on `radius|dist`.
  - `random-fallback`: an `except ImportError:` whose body calls a random or `np.full`; or an `if TORCH_AVAILABLE` `else` branch that does so.
  - `clip-to-oracle`: `np.minimum` or `np.maximum` with a SAH-like argument and a nested min/max over an oracle-like argument.
  - `decorative-training` (WARNING_RULES, line 24): a function starting with `train` whose returned dict keys are never read by any file (`ctx.out[...]` or `.get(...)`).
- **When and command:** inside integrity C1 and the CTest `playground_rule9_lint` (card 4.9).
- **Failure looks like:** rule name, count and the first snippet (integrity C1 card).
- **Fix:** measure the value (run the real tool or model), or declare the step not implemented. A random draw belongs in a `train*` or `split*` function only.
- **Exception:** the only allowlist is the seeded fixture (`tests/lint/fixtures/rule9_seeded_violation.py`); imported tools have their baseline (card 4.8).
- **Known issues:** `decorative-training` is in `WARNING_RULES` in the lint but is a BROKEN reason in C1 (open point O-1).

#### 4.3.9 Import resolver (`playground/_shared/import_scan.py`)
- **Path:** `playground/_shared/import_scan.py` (137 lines). `roots` (line 30: the flow's `scripts` dir, `playground/_shared`, `tools/training`, `tools/training/nosp_train`), `imported_modules` (line 85), `imported_hashes` (line 116), `baseline_key` (line 126), `read_baseline` (line 132).
- **Protects:** rule 9 and rule 10 reach tools modules the flow imports (backlog `rule9-lint-scan-imported-modules`).
- **Scans or asserts:** the `import` and `from ... import` statements of the flow scripts, transitively, resolved against the roots (`base.py` or `base/__init__.py`). Pure stdlib (works under CI Python 3.9).
- **When and command:** inside C1, C5 (the sha256 record) and `pipeline.code_hashes`.
- **Failure looks like:** the rule-9 import self-test in the lint: `<probe flow> did not resolve to <target> (resolved N tools module(s))`.
- **Fix:** an import the resolver cannot follow (for example a dynamic import) is not seen; avoid that in flows.
- **Exception:** none.
- **Known issues:** helpers in `playground/_shared` and in `scripts/` are followed but not returned (they are scanned as playground files already).

#### 4.3.10 Early guards (`playground/_shared/early_guards.py`)
- **Path:** `playground/_shared/early_guards.py` (215 lines). Functions: `degenerate_reason` (line 66), `top_mask_share` (line 56), `hole_shares` (line 87), `hole_budget_problem` (line 104), `flip_floor_problem` (line 119), `tier_shortfall_problem` (line 144), `sample_rows` (line 157), `near_threshold_views` (line 167), `batch_mismatch` (line 177), `latency_summary` (line 196), `ort_threads_from_env` (line 206). Constant `TOP_MASK_SHARE_MAX = 0.9` (line 45).
- **Protects:** the run-speed rule recorded on 2026-11-16 (owner decision; cheap checks first): cheap guards run on data the flow already has before the timed draw, so a blocked run ends in seconds.
- **Scans or asserts:** `degenerate_reason`: the drawn mask equals the complement of the removable groups on every view, keeps or drops everything, is the same on every view, or more than 90 % of the views share one mask. `hole_budget_problem`: the pooled hole share above `factor x` budget. `flip_floor_problem`: the pooled share below `floor` or fewer than `view_share_min` views with a non-zero share. `tier_shortfall_problem`: a tier with fewer than `per_tier` meshes. `batch_mismatch`: batched inference answers differ from per-view answers on the sample.
- **When and command:** inside a flow, before the timed draw (for example idea 100's flow, owner item 70).
- **Failure looks like:** the reason text goes into the INCOMPLETE message as `BLOCKED: ...` (the flow ends INCOMPLETE, exit 3).
- **Fix:** the flow's design, not the guard (the guard states a fact about the data).
- **Exception:** a flow constant can make a guard report-only (for example idea 100's `EARLY_BLOCK_DEGENERATE = False`, owner item 71, which keeps idea 100's recorded PASS).
- **Known issues:** the unit tests (card 4.14) load ideas 121's and 114's guard modules by path to check the shared copies decide the same way.

#### 4.3.11 Training device (`playground/_shared/gpu_train.py`, `resolve_device`)
- **Path:** `playground/_shared/gpu_train.py` (342 lines), function `resolve_device` (near the top; the module docstring lists it first).
- **Protects:** PLAYGROUND_RULES section 14 and owner item 123: "no CPU training; train on the GPU".
- **Scans or asserts:** the wanted device is the argument `prefer`, else env `NOSP_TRAIN_DEVICE`, else `cuda`. Allowed values: `cuda` or `cpu` (else ValueError). CUDA wanted and available: returns `{"device": "cuda", ..., "cpu_fallback": False}` and sets `CUBLAS_WORKSPACE_CONFIG=:4096:8` if unset. CUDA wanted but unavailable, or CPU wanted: RuntimeError unless `NOSP_ALLOW_CPU_TRAIN` is exactly `1`; with `1`, returns a CPU record with `cpu_fallback: True`.
- **When and command:** every network stage of a flow (`cpu_network_rule.network_device`), and in `playground/_shared/tests/test_gpu_train.py`.
- **Failure looks like:** RuntimeError: `CUDA is not available to torch <ver> (cuda <ver>); training refuses to run on the CPU. Install the CUDA wheel (or fix the driver), or set NOSP_ALLOW_CPU_TRAIN=1 to allow CPU training (it is recorded in the result).` The flow turns it into `BLOCKED` (card 4.3.12).
- **Fix:** install or repair the CUDA torch build; do not set the variable for a real run.
- **Exception:** `NOSP_ALLOW_CPU_TRAIN=1` (unit tests only; the flow entry and the queue refuse it at start). The record says `cpu_fallback: true`, and `cpu_network_guard` turns that into a block.
- **Known issues:** the environment variable is read in two places; both refuse it for real runs (open point O-7).

#### 4.3.12 Flow CPU rule (`playground/149_gpu_resident_visibility/scripts/cpu_network_rule.py`)
- **Path:** `playground/149_gpu_resident_visibility/scripts/cpu_network_rule.py` (50 lines). Functions: `refuse_cpu_training_env` (flow entry), `cpu_network_guard` (device record), `network_device` (resolves and guards), `refuse_cpu_inference` (a stage whose inference is on the CPU). Constants: `CPU_RULE = "CPU network work is not allowed (owner rule 2026-11-18)"`, `ALLOW_CPU_ENV = "NOSP_ALLOW_CPU_TRAIN"`.
- **Protects:** PLAYGROUND_RULES section 14: a new idea's flow ends BLOCKED, never PASS or FAIL, when a network stage is not on CUDA (the README and rules text; code: `playground/149.../scripts/cpu_network_rule.py`).
- **Scans or asserts:** `refuse_cpu_training_env`: a non-empty `NOSP_ALLOW_CPU_TRAIN` other than `0` raises SystemExit with `refused: NOSP_ALLOW_CPU_TRAIN=<v> is set; CPU network work is not allowed (owner rule 2026-11-18). Unset it; only the unit tests set it.` `cpu_network_guard`: the record must say `device == "cuda"` and `cpu_fallback` false, else `Incomplete`. `network_device`: calls `gpu_train.resolve_device()`; a RuntimeError becomes `Incomplete`; then `cpu_network_guard`.
- **When and command:** `run_flow.py` calls `refuse_cpu_training_env()` at entry (`main`), `network_device("train")` in the train stage, `cpu_network_guard(fit["record"], "train")` for each fit, and `network_device("guard")` in the guard stage (149 `run_flow.py` lines 229, 253, 292, 717).
- **Failure looks like:** the flow prints `BLOCKED: <stage>: CPU network work is not allowed (owner rule 2026-11-18): (device 'cpu', cpu_fallback True)` and exits 3 (INCOMPLETE, from `pipeline.Incomplete`). Not PASS, not FAIL.
- **Fix:** install CUDA torch; check that the network stage runs on CUDA.
- **Exception:** none inside a flow. The owner's exception is a declared CPU path in the config (card 4.1 Q2), and that path does not pass through this guard.
- **Known issues:** rule 14 says "BLOCKED" but the verdict table of rule 2 has no BLOCKED word; the code gives INCOMPLETE (exit 3) with a `BLOCKED:` message (open point O-6).

#### 4.3.13 Tool self-check (the flow's own tool)
- **Paths:** `playground/149_gpu_resident_visibility/cpp/src/nosp_x149_gpu_visibility.cpp` (`RunSelfCheck` near line 1216; mode `selfcheck` at line 1465); `playground/124_occlusion_visible_part_lod/cpp/src/nosp_x124_part_lod.cpp` (flag `--self-check`, line 7 usage, line 278 parse).
- **Protects:** the tool's own maths and its refusal of bad input before the flow trusts its numbers (owner item 100: a wrong self-check blocked a quick run).
- **Scans or asserts:** each tool defines its own checks. Idea 149: the GPU shader against CPU mirrors (`x149_math.hpp`), the weight file round trip (`ParseNet`), and prints `self-check ok (<renderer>, GL <version>)` on success; it prints `self-check FAILED: <what>` on failure. Idea 124: `--self-check` (owner item 100: "a row with one group drawn is accepted" was a bug in the check's own test data).
- **When and command:** idea 149: `build-variants\x149\bin\nosp_x149_gpu_visibility.exe --mode selfcheck` (the flow runs it in the `tool` stage: `fc.run([TOOL, "--mode", "selfcheck"])`, `run_flow.py` line 170). Idea 124: `nosp_x124_part_lod --self-check`.
- **Failure looks like:** exit code 0 with `self-check ok`; for 149, exit 5 means no GL 4.3 context with the indirect count draw (the unit test skips in that case); a failure text `self-check FAILED: ...` on stderr.
- **Fix:** fix the tool and its check data, rebuild, fill the pin (the tool's hash changes, card 4.2 and 4.1 Q4).
- **Exception:** none.
- **Known issues:** a tool's self-check uses its own test data; a wrong test row is a false alarm of the tool, not of the idea (owner item 100).

#### 4.3.14 Estimate stage (149 `estimate_stage`, `run_flow.py` from line 371)
- **Protects:** rule 14 ("a stage over about 30 min is fixed before the run, not after").
- **Scans or asserts:** full run only: reads `_output\149...\quick\quick_rates.json` (the quick run's measured rates), estimates the train, labels, guard and timing minutes, writes `estimate.json`, and raises Incomplete when the train or guard estimate is over `max_network_stage_minutes` (30 in the config). Without the quick rates it raises Incomplete: "no quick run to scale the time estimate from (rule 14): run run_all.bat --quick first".
- **When and command:** inside the full run, after the guard stage.
- **Failure looks like:** `network stage(s) ['train'] are estimated over 30 min; fix before the run (rule 14)` (INCOMPLETE).
- **Fix:** shorten the network (fewer rows, fewer epochs) or split the stage, then re-run the quick run.
- **Exception:** the config value `max_network_stage_minutes` (owner decision, recorded in the config).
- **Known issues:** the timing estimate is a lower bound ("scaled from the quick mesh (the smallest tier); larger tiers draw longer: a lower bound"), so it can pass while the real timing is longer.

#### 4.3.15 Flow-side launcher helpers
- **`_shared/env.bat`** (exit 2 for a missing venv or missing `build\bin\nosp_datagen.exe`; exports `NOSP_ROOT`, `NOSP_PY`, `NOSP_BIN`, UTF-8 environment).
- **`_shared/stub_verdict.py`** (exit 3 with a NOT_IMPLEMENTED verdict; used when an idea folder has no `scripts/run_flow.py`).
- **Protects:** rule 2 and rule 3 (exit codes; `verdict.json` for exits 0, 1, 3, 4).

### 4.4 The CPU network scanner (`tests/lint/test_no_cpu_network_work.py`)

- **Path:** `tests/lint/test_no_cpu_network_work.py` (315 lines). Pytest test count: 10 (`def test_` count). Registered in CTest since 2026-11-18 as `no_cpu_network_work_lint` (`CMakeLists.txt` line 2616, label `lint`, timeout 120 s).
- **Protects:** PLAYGROUND_RULES section 14 ("No CPU training, ever"; owner items 123 and 124), and the 2026-11-18 decision that no CPU inference runs when it is not needed.
- **Scans or asserts** (module docstring; constants at lines 25-42):
  - `scripts/**/*.py`, comment-only lines skipped, `__pycache__` skipped; patterns:
    - `CPUExecutionProvider` (regex `\bCPUExecutionProvider\b`);
    - `InferenceSession` (`\bInferenceSession\b`);
    - `torch.set_num_threads` (`\btorch\s*\.\s*set_num_threads\b`);
    - `torch_backward_no_resolve_device`: the file imports torch (`^\s*(import torch|from torch)`) and contains `.backward(` and the text `resolve_device` does not appear anywhere in it.
  - `cpp/**` C and C++ sources (suffixes `.c .cc .cpp .cxx .h .hh .hpp .hxx .inl`), folders starting with `build` skipped, `//` comment lines skipped; patterns: `Ort::Session` (`\bOrt\s*::\s*Session\b`), `SetIntraOpNumThreads`, `onnxruntime_include` (`^\s*#\s*include\s*[<"][^>"]*onnxruntime`, case-insensitive).
  - Only folders named `NN+_*` under `playground/` (regex `^\d\d+_`); never `_shared`, `_output`, `_cache`, `winning_ideas`.
- **Exemption:** `"cpu_network_work": [{"where": ..., "why": ...}]` in any `configs/*.json`. `where` covers a file if it is the file's path inside the idea, its name, its stem, a folder above it (`cpp/src`), or a stage name that appears as a quoted string in the file. `why` must be non-empty. Declared reasons are printed on every run (`cpu_network_work exemption: <idea> [<where>] <why>`).
- **Ratchet:** `tests/lint/cpu_network_baseline.txt` holds the hits that existed when the lint landed (137 rows, format `idea::file::pattern`, example line `100_occlusion_node_pruning::scripts/run_flow.py::CPUExecutionProvider`). New hits fail. Baseline rows that no longer match fail too (the baseline may only shrink).
- **When and command:** `tools\training\.venv\Scripts\python.exe -m pytest -q tests\lint\test_no_cpu_network_work.py` (or `python tests/lint/test_no_cpu_network_work.py`, which calls pytest). Regenerate the baseline only when the owner says so: `python tests/lint/test_no_cpu_network_work.py --write-baseline`. The queue uses the same scanner (card 4.1 Q2). A new idea is checked with `lanes.py --plan` (section 3.2, step 8).
- **Failure looks like:** `AssertionError: network work on the CPU that is neither in the baseline nor declared (move it to the GPU, or declare "cpu_network_work": [{"where", "why"}] in the idea's config; do not baseline new ones): <idea::file::pattern, ...>`; or `baseline rows that no longer match a hit -- regenerate with `python tests/lint/test_no_cpu_network_work.py --write-baseline`: <rows>`; or `exemptions are malformed`: `<config>: cpu_network_work[i] needs a non-empty "where" and "why"`, `must be a list of {where, why} objects`.
- **Fix:** move the network to the GPU (section 14, three cases); or write the declaration with a true reason and let the owner confirm it; never add a new row to the baseline (the test text says so).
- **Exception:** the config declaration (above) and the baseline for the old hits only.
- **Known issues:** the tests show their own expected values (for example `python_hits("import numpy\nloss.backward()\n") == set()`), so the scanner's behaviour is pinned by 10 small tests.

### 4.5 CTest-registered lints (the `lint` label, `CMakeLists.txt` lines 2290-2610)

All of the following are registered only when `NOSP_BUILD_TESTS` is on and `Python3` is found (CMake block at `CMakeLists.txt`: `if(NOSP_BUILD_TESTS)` near line 2289 and `if(Python3_Interpreter_FOUND)`, to about line 2630). Run them with `ctest --test-dir build -C Release -L lint --output-on-failure`. Test counts are the number of `def test_` in the file (0 means the file is a script with a `main()` and no pytest functions).

| CTest name | File (`tests/lint/`) | Tests | Protects | Notes |
|---|---|---:|---|---|
| `examples_manifest_lint` | `test_examples_manifest.py` | 0 (script) | the examples manifest against the build tree, the CTest list, the dashboard and the README | line 2299; `--ort` / `--no-ort` |
| `playground_rule9_lint` | `test_playground_rule9.py` | 1 | rule 9 over every playground script and `_shared` file, plus imported tools | line 2360; selftest on `fixtures/rule9_seeded_violation.py` (all seven rules must trigger) |
| `root_hygiene_lint` | `test_root_hygiene.py` | 0 (script) | every repository root name is in `root_allowlist.txt` (24 rows) | line 2369 |
| `benchmark_option_lint` | `test_build_entry_points_agree.py` | 7 | `NOSP_BUILD_BENCHMARKS` default ON in every build entry point | line 2378 |
| `todo_tick_consistency_lint` | `test_todo_tick_consistency.py` | 3 | a ticked parent with open sub-tasks | line 2397; baseline 13 rows |
| `view_depth_report_drift_lint` | `tools/docs/build_view_depth_root_plane_report.py --check` (not in the lint folder) | - | the view-depth report is regenerated from its CSV (resource lock `view_depth_evidence`) | line 2405 |
| `todo_mirror_consistency_lint` | `test_todo_mirror_consistency.py` | 3 | the same entry ticked differently in two backlog files | line 2414 |
| `todo_done_when_consistency_lint` | `test_todo_done_when_consistency.py` | 3 | a ticked entry whose own Done-when text says UNMET or NOT MET | line 2423 |
| `integrity_relink_flagged` | `test_integrity_relink_flagged.py` | 1 | a recorded binary rebuilt, deleted or touched (sha256, not mtime) is flagged by C5 | line 2431 |
| `placeholder_guard_lint` and `placeholder_guard_selftest` | `test_no_placeholders.py` | 0 (script) | placeholder identifiers, phrases, silent defaults and the sscanf OBJ parser in `src/ include/ tools/ scripts/`; ONNX provenance stamps | lines 2441-2453; allowlist 6 rows, ONNX 2 rows |
| `audit_citation_lint` | `test_audit_citations.py` | 3 | every file and line cited by an audit report exists | line 2471; baseline 27 rows |
| `one_quaternion_lint` | `test_one_quaternion.py` | 2 | the yaw/pitch and `QuatFromBasis` quaternion code lives in one place | line 2479 |
| `cmake_entry_point_allowlist_lint` | `test_cmake_entry_point_allowlist.py` | 3 | `NOSP_ENTRY_POINT_SOURCES` equals the `main(` files under the core-glob folders | line 2487 |
| `ideas_docs_lint` | `test_ideas_docs.py` | 10 (unittest) | every playground idea listed once; entries complete; abstract at least 150 characters; plans exist; links resolve | line 2495; runs as `unittest` |
| `winning_ideas_lint` | `test_winning_ideas.py` | 8 (unittest) | every frozen copy matches its manifest; catalog and folders agree; graduation tool works on a fake idea | line 2503 |
| `gizmo_role_comments_lint` | `test_gizmo_role_comments.py` | 3 | class comments name the targets that compile them | line 2511 |
| `playground_binary_keys_lint` | `test_playground_binary_keys.py` | 2 | a resumed stage is re-run when its binary is rebuilt; a dataset cache is keyed on the datagen build | line 2519 |
| `render_only_spatial_use_lint` | `test_render_only_spatial_use.py` | 2 | render-only translation units include only header-only spatial types | line 2527 |
| `no_wallclock_budget_lint` | `test_no_wallclock_budget_outside_perf.py` | 4 | no wall-clock budget asserted outside a `g_perf` guard | line 2534 |
| `playground_integrity_selftest` | `test_playground_integrity.py` | 1 | the integrity checker catches its seeded bad flows and passes the good one; idea 01 passes the code checks; ideas 02-07 allowed one known old reason (`KNOWN_OLD_RECORDS`); ideas 13-17 launchers OK; idea 11 GateSpec matches; stale-resume fix | line 2548; RUN_SERIAL, timeout 300 |
| `playground_integrity_selftest_perf` | same file, `--perf` | 1 | the static set over every idea finishes in under 30 s | line 2557; RUN_SERIAL, label `perf` |
| `dashboard_launcher` | `test_dashboard_launcher.py` | 0 (script) | the dashboard server contract and hardening (403 without header, 405 on GET launch, etc.) | line 2567; WIN32 only; starts a server on a free port |
| `examples_real_code_path` | `test_examples_real_code_path.py` | 0 (script) | examples call the real pipeline (no private OBJ parser, no synthetic scene, no re-implemented scorer) | line 2574 |
| `demo_helper_duplication` and `_selftest` | `test_demo_helper_duplication.py` | 0 (script) | no private draw or orbit helpers in `src/**/*Demo.cpp` (allowlist empty) | lines 2581-2590 |
| `overlay_geometry_lint` | `test_overlay_geometry.py` | 0 (script) | a `Draw*` function does not read a shell layout slot (`.sceneRect`, `.topBand`, `.bottomCentre`, `.bottomRight`, `.rightBelowInvariants`) | line 2594 |
| `examples_manifest_deterministic` | `test_manifest_determinism.py` | 0 (script) | the manifest is byte-identical across two configures | line 2602; timeout 600 |
| `datagen_smoke_guard` | `tests/lint/datagen_smoke_guard.cmake` | - | datagen smoke (CMake script) | line 2916 |
| `todo_critical_path_drift_lint` | `.ignore/scripts/critical-path.mjs --check` | - | the generated critical-path block equals the Depends/Blocks data | line 2460; only when `node` is found |
| `failure_breakdown_helpers_lint` | `test_failure_breakdown_helpers.py` | 37 | the failure-breakdown helpers (phase timing, breakdown output) | line 2606; timeout 60 s |
| `queue_todo_ids_lint` | `test_queue_todo_ids.py` | 5 | every `(todo: <id>)` in `queue.md` has a todo entry | line 2611; timeout 60 s |
| `no_cpu_network_work_lint` | `test_no_cpu_network_work.py` | 10 | the CPU network scanner (card 4.4) | line 2616; timeout 120 s |
| `idea_lineage_lint` | `test_idea_lineage.py` | 3 | the lineage graph is up to date; parents are earlier ideas (pytest, repo venv) | line 2622; timeout 120 s |

Card details for the lints that carry workflow rules:

#### 4.5.1 `playground_rule9_lint` (`tests/lint/test_playground_rule9.py`)
- **Protects:** rule 9 for every flow script and every shared helper, and for tools modules the flows import.
- **Scans or asserts:** selftest first: the seeded fixture must trigger all seven rules (`RULES` in `rule9_patterns.py`). Resolver probe: `playground/15_model2_learned_lut/scripts/run_flow.py` must resolve to `tools/training/model2_learned_lut.py`. Then every `playground/*/scripts/*.py` and `playground/_shared/*.py` (`tree_files`) is scanned; violations in playground files fail (warning rules excluded, line 132). Imported tools: a violation not in `rule9_imported_baseline.txt` fails (line 94); a baseline row that no longer occurs fails.
- **Command:** `python tests/lint/test_playground_rule9.py [repo_root] [--write-baseline]` or the CTest name.
- **Failure looks like:** the list of `path:line rule snippet` violations, the probe error, or the missing rules of the selftest.
- **Fix:** card 4.3.8.
- **Exception:** `tests/lint/rule9_imported_baseline.txt` for tools modules only (9 rows; example row: `tools/training/dataset_preprocessor.py::random-in-eval::return np.random.default_rng(self.seed).permutation(n)`). The rows may only shrink.

#### 4.5.2 `todo_tick_consistency_lint` (`tests/lint/test_todo_tick_consistency.py`)
- **Protects:** AGENT WORKFLOW RULE 2 (`.agents/parallel_prompt.md`, "a parent may not be [x] with open sub-tasks").
- **Scans or asserts:** every `.ignore/todo/todo*.md`. A parent line `- [x] ... **name**` (regex `PARENT`) with at least one indented open sub-task `^\s+- \[ \]` before the next top-level `- [` line or heading.
- **Command:** `python -m pytest -q tests/lint/test_todo_tick_consistency.py` or `python tests/lint/test_todo_tick_consistency.py --write-baseline` (owner's rule: baseline only shrinks).
- **Failure looks like:** `new tick violations ...: file::entry` (test_no_new_tick_violations) or `baseline rows that no longer match ...` (test_baseline_only_shrinks).
- **Fix:** untick the parent or close the sub-tasks.
- **Exception:** `tests/lint/todo_tick_baseline.txt` (13 rows; one of them: `todo.md::example-panel-text-fitting`). Only shrinks.
- **Known issues:** `.agents/parallel_prompt.md` line 328 asks for this run after every backlog write.

#### 4.5.3 `todo_mirror_consistency_lint` (`tests/lint/test_todo_mirror_consistency.py`)
- **Protects:** the same entry must carry the same tick state in every backlog file (batch 17 repaired 28 mirrors by hand, per its docstring).
- **Scans or asserts:** entries keyed by their first `` `slug` `` or `**name**` after the checkbox; a key twice in one file is ignored.
- **Command:** the CTest name or `python -m pytest -q tests/lint/test_todo_mirror_consistency.py`.
- **Failure looks like:** a mismatch line `file::key`.
- **Fix:** make both copies the same.
- **Exception:** `tests/lint/todo_mirror_baseline.txt` (1 row; its format is `classify::.ignore/todo/todo.md=open,...`, which does not follow the `file::entry` form the other baselines use; open point O-9).

#### 4.5.4 `todo_done_when_consistency_lint` (`tests/lint/test_todo_done_when_consistency.py`)
- **Protects:** a ticked entry must not say in its own Done-when or Result line that a criterion is unmet (the motivating case is named in its docstring).
- **Scans or asserts:** `.ignore/todo/todo*.md` and `.agents/todo.md`; ticked top-level entries; a line containing "Done when" or "Result" (case-insensitive) and one of `UNMET`, `NOT MET`, `not met`.
- **Command:** the CTest name or `python -m pytest -q tests/lint/test_todo_done_when_consistency.py`.
- **Failure looks like:** the offender `file::entry-key`.
- **Fix:** untick the entry or correct the line.
- **Exception:** `tests/lint/todo_done_when_baseline.txt` (8 rows, shrink only).

#### 4.5.5 `integrity_relink_flagged` (`tests/lint/test_integrity_relink_flagged.py`)
- **Protects:** a verdict whose recorded binary was rebuilt is BROKEN (C5), and deleting it is BROKEN.
- **Scans or asserts:** copies the fixture `tests/lint/fixtures/integrity/good` into a temp directory, writes a fake full verdict with a fake binary, and drives `integrity.check_verdict_is_legitimate` with `integrity.OUTPUT` pointed at the temp tree. Expectations: unchanged → OK; bytes changed → BROKEN "was rebuilt after the run"; deleted → BROKEN "is gone"; only the mtime touched → still OK; `flow_common.stale_binaries` agrees.
- **Command:** the CTest name.
- **Failure looks like:** `expect` messages.
- **Fix:** the integrity code or its fixture; a real verdict is fixed by re-running.
- **Exception:** none. A documented limitation (a verdict with no recorded binary cannot be flagged) is asserted last so a later fix flips it visibly.

#### 4.5.6 `playground_integrity_selftest` and `_perf` (`tests/lint/test_playground_integrity.py`)
- **Protects:** rule 10: the checker itself works.
- **Scans or asserts:** (1) seeded fixture flows under `tests/lint/fixtures/integrity/` (`any_vs_every`, `block_errorlevel`, `decorative`, `direct_decide`, `good`, `noise_cost`, `quick_as_full`, `stale_resume`): each bad one BROKEN by the right check with the right reason, the good one OK on every check; their verdict files are generated into a scratch tree with today's hashes. (2) G2: idea 01's code checks (C1-C4) pass on the real tree (no-fake-data may be REVIEW for the grandfathered import). (3) I1: no idea 02 to 07 shows a trusted PASS or FAIL that the integrity check calls BROKEN, except the one old reason allowed for those six folders (`KNOWN_OLD_RECORDS`, owner item 139) (the test body says "Ideas 02-06 were rebuilt on measured data (2026-10-15/16)"); ideas 13 to 17 have a safe launcher; idea 11's verdict-matches-gate is OK. (4) I2: a toy pipeline resumes unchanged stages and re-runs every stage after a code edit. (5) P1: the static set over every idea finishes in less than 30 s (`perf`).
- **Command:** `tools\training\.venv\Scripts\python.exe tests\lint\test_playground_integrity.py <repo_root>` (the CTest uses the venv when present, card 4.5 notes).
- **Failure looks like:** `FAIL` lines such as `I1: idea 02: a full PASS/FAIL on disk is trusted  [full=PASS, BROKEN: ...]`, or a seeded-case mismatch, or P1 over 30 s.
- **Fix:** I1: re-run the idea so its verdict matches today's code (or fix the checker if it is wrong); P1: run the perf twin alone.
- **Exception:** none.
- **Known issues and old failures:** owner decisions line 305 and line 394: under induced load (all cores busy) `playground_integrity_selftest` timed out; at -j1 it was still failing in that round ("Always failing: playground_integrity_selftest, its _perf twin and x38_flow_py"). The CMake comment (around line 2546) records the fix: `RUN_SERIAL TRUE` and timeout 300, because it takes about 48 s alone. The current state of the saturation issue is not recorded in the files read (open point O-8).

#### 4.5.7 `playground_binary_keys_lint` (`tests/lint/test_playground_binary_keys.py`)
- **Protects:** heuristic-cache-validity audit: a resumed stage is valid only for the binaries it ran; a dataset is valid only for the datagen build that generated it.
- **Scans or asserts:** `test_rebuilt_binary_reruns_resumed_stage`, `test_dataset_cache_keyed_on_datagen_build`. Runs in a temp directory with `fc.REPO`, `fc.BIN`, `fc.OUTPUT` redirected; no real binary runs. The engine is imported from `NOSP_SHARED_DIR` when set (used for a red proof against a read-only copy).
- **Command:** the CTest name.
- **Failure looks like:** the assertion of the failing case.
- **Fix:** the pipeline's resume key or the dataset cache key.
- **Exception:** none.

#### 4.5.8 `winning_ideas_lint` (`tests/lint/test_winning_ideas.py`)
- **Protects:** rule 11 (graduated copies are frozen) and item 112.
- **Scans or asserts:** every copy under `winning_ideas/<idea>/` matches `MANIFEST.sha256` (LF manifest, exact line list); `GRADUATION.md` and `winning_ideas/_output/<idea>/full/verdict.json` exist; the playground source has `GRADUATED.md`; `doc/ideas/catalog.json` `graduated` field equals the folder; no stray output. Graduation tests on a fake idea: a BROKEN integrity needs `--owner-override` (`SystemExit` otherwise; the record must contain "Owner override" and the reason), a skipped output folder is listed in `SKIPPED.sha256` and not copied, copies records and marks.
- **Command:** the CTest name, or `python -m unittest` on the file (its `__main__` block runs unittest).
- **Failure looks like:** the manifest mismatch or the catalog disagreement.
- **Fix:** do not edit a winner. A manifest mismatch means the copy changed: restore it from the record (the owner decides; item 112 and 13).
- **Exception:** none; `--owner-override` is for graduation only (card 4.12).

#### 4.5.9 `ideas_docs_lint` (`tests/lint/test_ideas_docs.py`)
- **Protects:** rule 12 and the idea index: every playground idea listed once; catalog entries complete (family in families, one-line not empty, abstract at least 150 characters, at least one plan, at least one backlog key); plan files exist; links in the index and the cards resolve.
- **Command:** the CTest name or `python tests/lint/test_ideas_docs.py` (unittest `__main__`).
- **Failure looks like:** `AssertionError` with the subtest idea id.
- **Fix:** complete the catalog entry; add the plan file or correct the link.
- **Exception:** none.

#### 4.5.10 `placeholder_guard_lint` (`tests/lint/test_no_placeholders.py`)
- **Protects:** the placeholder ratchet (backlog `placeholder-elimination-guard`).
- **Scans or asserts:** `SCAN_ROOTS = ("src", "include", "tools", "scripts")`; skips `tests`, `external`, `node_modules`, `__pycache__`, `build*` (SKIP_DIR_RE, line 59). Identifiers `StubPredictor`, `SynthesizeData`, `GenerateSyntheticScene`, `BuildSyntheticScene`, `LoadBunnyOrSyntheticScene`, `Dummy`; `dummy_onnx` (case-insensitive); phrases `not yet scaffolded`, `Synthetic Data Mode`, `placeholder`, `TODO: real model`; silent defaults `synthetic=args.synthetic or`, `synthetic or not dataset_path`; the OBJ parser regex `sscanf\s*\([^;]*"%f\s+%f\s+%f` outside `src/render/MeshAsset.cpp`. ONNX provenance: each ONNX under `assets/neural` must carry `nosp.checkpoint_sha256` and `nosp.dataset_sha256` (64-hex).
- **Command:** `python tests/lint/test_no_placeholders.py <repo_root>`; `--selftest` (seeded cases in a temp repo, CTest `placeholder_guard_selftest`).
- **Failure looks like:** `path:line:token` for every hit not covered by the allowlist.
- **Fix:** remove the placeholder or make the token real.
- **Exception:** `tests/lint/placeholder_allowlist.txt`, format `path:token  # owner-entry-id  reason` (6 rows); the reason must be at least 8 characters and the owner id must match `^[a-z0-9]+(-[a-z0-9]+)*$` (`OWNER_RE`, `MIN_REASON_CHARS`); `tests/lint/onnx_provenance_allowlist.txt` (2 rows) for legacy ONNX files.
- **Known issues:** none recorded.

#### 4.5.11 `root_hygiene_lint` (`tests/lint/test_root_hygiene.py`)
- **Protects:** the repository root stays clean (backlog `root-directory-hygiene-cleanup`).
- **Scans or asserts:** the first path component of every file in `git ls-files --cached --others --exclude-standard` must be listed in `tests/lint/root_allowlist.txt` (24 rows); an allowlist row with no such entry fails too. Exit 2 when git is unavailable.
- **Command:** `python tests/lint/test_root_hygiene.py <repo_root>`.
- **Failure looks like:** the new root name is listed.
- **Fix:** move the file into a folder, or add the row to the allowlist with an owner decision.
- **Exception:** `root_allowlist.txt`.
- **Known issues:** the lint runs git (read only).

#### 4.5.12 `examples_manifest_lint`, `examples_manifest_deterministic`, `examples_real_code_path`, `demo_helper_duplication`, `overlay_geometry_lint`, `dashboard_launcher`, `cmake_entry_point_allowlist_lint`, `benchmark_option_lint`, `gizmo_role_comments_lint`, `render_only_spatial_use_lint`, `one_quaternion_lint`, `audit_citation_lint`, `no_wallclock_budget_lint`
These guard the C++ engine and the examples. They are not part of the playground workflow. Their cards are in the table above with the file, the test count and the exception file. Two details matter for a playground worker:
- `no_wallclock_budget_lint` (`test_no_wallclock_budget_outside_perf.py`): a timing assertion (`COMPARISON` regex, `TIME_NAME` for Ms, Us, Micros, Millis, Sec, Seconds suffixes or ms/us/ns/sec prefixes; `RATE_NAME` for Rate, PerSec) must sit under `if (g_perf)`; geometry radii are allowlisted (`ALLOW`, line 29). Failure: a timing assert outside `g_perf`. Fix: wrap it in `if (g_perf)` or use a geometry name.
- `examples_real_code_path` and `overlay_geometry_lint`: their allowlists are empty (`examples_real_code_allowlist.txt`, `demo_helper_allowlist.txt`, 0 rows each).

#### 4.5.13 `datagen_smoke_guard` (`tests/lint/datagen_smoke_guard.cmake`)
- Runs the datagen smoke build in a work directory (CMake script). Protects the datagen tool. Not read in detail for this chapter: see the file.

### 4.6 Lints also run by hand or by the closing list (four are now in CTest)

#### 4.6.1 `test_queue_todo_ids.py`
- **Path:** `tests/lint/test_queue_todo_ids.py` (137 lines). Pytest test count 5. Baseline `tests/lint/queue_todo_ids_baseline.txt` (empty: 0 rows).
- **Protects:** the workflow rule of 2026-11-17 (queue.md header): every task is a full entry in `todo.md` and one line in `queue.md`, with the same id. Check item in queue.md section 2: "workflow lint: every queue id has a todo entry".
- **Scans or asserts:** every `(todo: <id>)` in `.ignore/todo/queue.md` (regex `\(todo:\s*([^)]*)\)`; the first word is the id; `pending` and `...` are placeholders and only counted) must match a `**id**` or `` `id` `` on a list line of `.ignore/todo/todo.md` (`LIST_LINE`, `MARKED`).
- **When and command:** `python -m pytest -q tests/lint/test_queue_todo_ids.py` or `python tests/lint/test_queue_todo_ids.py [--write-baseline]`. Run before a queue start after writing queue.md, and in the closing checks.
- **Failure looks like:** `queue.md::<id>` for a reference with no todo entry (test_no_new_queue_id_without_todo_entry).
- **Fix:** write the todo entry first (same id), then the queue line; or write `(todo: pending)` until the entry exists (queue.md legend).
- **Exception:** the baseline (empty now; may only shrink).
- **Known issues:** in CTest as `queue_todo_ids_lint` since 2026-11-18 (`CMakeLists.txt` line 2611), so the central lint run covers it.

#### 4.6.2 `test_idea_lineage.py`
- **Path:** `tests/lint/test_idea_lineage.py` (39 lines). Test count 3. CTest `idea_lineage_lint` (`CMakeLists.txt` line 2622, run under pytest in the repo venv).
- **Protects:** rule 12 (every idea is a node in the lineage graph; parents are earlier ideas).
- **Scans or asserts:** `test_lineage_files_are_up_to_date` runs `build_idea_lineage.py --check`; `test_every_catalog_idea_is_a_node` (catalog ids are nodes of `doc/ideas/lineage.json`); `test_parents_are_earlier_ideas` (a parent's number is smaller; `parent` is in `parents`).
- **Command:** `python -m pytest -q tests/lint/test_idea_lineage.py`.
- **Failure looks like:** `... -- run tools/docs/build_idea_lineage.py and commit doc/ideas/lineage.* and LINEAGE.md`, or the missing node, or the parent list.
- **Fix:** run `tools\training\.venv\Scripts\python.exe -B tools\docs\build_idea_lineage.py`; check the new node's parent in `lineage.json`; fix the catalog wording if the text rule picked the wrong parent (rule 12), never the generated file.
- **Exception:** none.

#### 4.6.3 `test_failure_breakdown_helpers.py`
- **Path:** `tests/lint/test_failure_breakdown_helpers.py` (327 lines). Test count 37. CTest `failure_breakdown_helpers_lint` (`CMakeLists.txt` line 2606). Run command in its docstring: `PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -p no:cacheprovider tests/lint/test_failure_breakdown_helpers.py`.
- **Protects:** the failure-breakdown standard helpers (`plan_failure_breakdown_standard.md` sections 2.1 and 2.3): `playground/_shared/phase_timing.py` and `failure_breakdown.py`.
- **Scans or asserts:** small in-test fixtures (no build, no idea folder read). Covers the phase timing and the breakdown helper outputs (the 37 functions; read the file for each).
- **Command:** as in the docstring.
- **Failure looks like:** the assertion of the case.
- **Fix:** the helper.
- **Exception:** none.

#### 4.6.4 `test_no_cpu_network_work.py` (CTest `no_cpu_network_work_lint`)
- Card 4.4.

#### 4.6.5 Documentation and graph checks (CLI, not CTest)
- `tools/docs/build_ideas_docs.py --check`: card 4.7.
- `tools/docs/build_idea_lineage.py --check`: card 4.7.
- `doc/ideas/integrity_snapshot.json` is the last integrity check that the cards show (`--refresh-integrity` re-runs `integrity.py` first, minutes long; not part of `--check`).

### 4.7 Generated-file checks (`tools/docs`)

#### 4.7.1 `build_ideas_docs.py --check`
- **Path:** `tools/docs/build_ideas_docs.py` (315 lines; `main` line 275).
- **Protects:** the idea index (`doc/ideas/README.md`), each idea card between markers (`CARD_START` = "<!-- idea-card:start (generated by tools/docs/build_ideas_docs.py; edit doc/ideas/catalog.json) -->", `CARD_END` = "<!-- idea-card:end -->"), and `.agents/AGENTS.md`'s idea-path list.
- **Scans or asserts:** it renders all three outputs in memory from `doc/ideas/catalog.json`, the gate of each idea (imported from its `run_flow.py` in a subprocess), the status and the integrity snapshot; with `--check` it compares bytes and writes nothing. Exit 1 when a generated file differs ("stale: <path>", then "build_ideas_docs: N ideas, K file(s) stale").
- **Command:** `tools\training\.venv\Scripts\python.exe -B tools\docs\build_ideas_docs.py --check` (the venv is needed: it imports the flows). Without `--check`: writes.
- **Failure looks like:** `stale: playground/NN.../README.md`.
- **Fix:** run the same command without `--check`; commit the changed files with the idea. Editing a README outside the markers does not stale anything (module docstring). Editing the card text inside the markers does: change `doc/ideas/catalog.json` instead.
- **Exception:** a catalog entry may set `card_deferred` (skips the card for that idea).
- **Known issues:** `--refresh-integrity` runs the whole integrity check (minutes) first; not in `--check`.

#### 4.7.2 `build_idea_lineage.py --check`
- **Path:** `tools/docs/build_idea_lineage.py` (244 lines; `main` line 225).
- **Protects:** rule 12: `doc/ideas/lineage.json`, `doc/ideas/LINEAGE.md`, `doc/ideas/lineage.puml` equal the rebuild from the catalog (`one_line`, `abstract`, `family`) and each verdict's status.
- **Scans or asserts:** the three files byte for byte. Stdlib only.
- **Command:** `tools\training\.venv\Scripts\python.exe -B tools\docs\build_idea_lineage.py --check`. Without `--check` it writes the three files.
- **Failure looks like:** `build_idea_lineage: stale: lineage.json, LINEAGE.md` (order as in the code).
- **Fix:** run without `--check`; commit the three files with the idea.
- **Exception:** none.

#### 4.7.3 Critical-path drift (`.ignore/scripts/critical-path.mjs --check`)
- **Path:** `.ignore/scripts/critical-path.mjs` (exists); CTest `todo_critical_path_drift_lint` (CMake line 2460).
- **Protects:** the generated critical-path block in `todo.md` (between the critical-path markers) equals what the Depends-on and Blocks data produce (`.agents/parallel_prompt.md` line 330).
- **Command:** `node .ignore\scripts\critical-path.mjs --check .ignore\todo\todo.md`. Regenerate with `node .ignore/scripts/critical-path.mjs emit` and paste between the markers.
- **Failure looks like:** a drift message from the script (not read in detail; see the file).
- **Fix:** emit and paste, then `--check` again.
- **Exception:** none. The CTest is registered only when `node` is found at configure time.

### 4.8 Imported-tools rule-9 baseline (`tests/lint/rule9_imported_baseline.txt`)
- 9 rows, format `path::rule::snippet`, example: `tools/training/dataset_preprocessor.py::random-in-eval::return np.random.default_rng(self.seed).permutation(n)`.
- **Protects:** rule 9 in tools modules that flows import: the hits existed before the rule was extended to imports (backlog `rule9-lint-scan-imported-modules`).
- **Who grants:** a new hit cannot be added (C1 BROKEN, the lint fails). Removing a row is the only change that is expected. Idea 01's imported module is the only one that the integrity self-test expects REVIEW for (`test_playground_integrity.py`, G2).

### 4.9 Unit tests of the playground shared code and the flows

| Folder | Files and test counts | Run command (from the file header or the queue) | Protects |
|---|---|---|---|
| `playground/_shared/tests/` | `test_early_guards.py` 16; `test_gpu_train.py` 15 | `python -m pytest -q playground/_shared/tests/test_early_guards.py`; `PYTHONDONTWRITEBYTECODE=1 tools/training/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider playground/_shared/tests/test_gpu_train.py` | early guards; device choice, numeric flags, device early stop, stacked trainer. The GPU test in `test_gpu_train.py` runs only with CUDA and `NOSP_GPU_TESTS=1` (line 253) |
| `playground/149_gpu_resident_visibility/tests/` | `test_gpu_resident_visibility.py` 34 | `tools\training\.venv\Scripts\python.exe -m pytest playground\149_gpu_resident_visibility\tests -q` (its docstring) | the idea's rules, config pins (19 pins, `test_config_pins_match_the_files`), the tool pin and self-check, the real-mesh round trip, the CPU refusal (`test_flow_refuses_cpu_network_work`) |
| `tools/runq/tests/` | `test_lanes.py` 52; `test_record_verdict.py` 21; `test_failure_audit.py` 7; `test_breakdown_standard.py` 14; `test_graduate_if_clean.py` 22; `test_timed_lock.py` 15; `conftest.py` 0 | `tools\training\.venv\Scripts\python.exe -m pytest -q tools\runq\tests` | lanes: queue parsing, skip rules, lane order, fake system, no subprocess, no GPU. Record: six entry formats, dry run, idempotency. Audit: flags, time split. Breakdown standard, clean-PASS check (`graduate_if_clean.py`), timed-run lock (`timed_lock.py`). |
| `tools/bench/tests/` | 10 test files (the folder has 12 entries: these 10 files, `__pycache__` and `data`) (`test_collect_gate_inputs.py` 3, `test_gradient_level_robustness.py` 4, `test_integrity_scoped.py` 11, `test_pipeline_fingerprint.py` 8, `test_preflight_p6.py` 13, `test_run_measured_launch.py` 3, `test_run_measured_nvml.py` 7, `test_run_measured_thermal.py` 18, `test_thermal_guard.py` 15, `test_view_depth_ab_report.py` 7) | `python -m pytest tools/bench/tests` (`tools/bench/pytest.ini` sets `testpaths = tests`) | the measured-run wrapper, the thermal guard, the scoped integrity C5 and the fingerprint scoping of the pipeline |
| `tools/training/tests/` | 47 entries (conftest.py included); the largest file is `test_hier_schema.py` (101 tests) | `tools\training\.venv\Scripts\python.exe -m pytest tools\training\tests` (parallel_prompt Phase 5 item 5) | trainers, schemas, ONNX export parity and contract, losses, splits, the playground ONNX stages (`test_playground_predict_onnx.py`) |
| `tools/gate_v2/tests/` | `test_backtest.py` 48 | `python -m pytest tools/gate_v2/tests` | gate v2 back-test on SYNTHETIC data only |
| `tools/pipeline/tests/` | `test_camera_dim_sweep.py` 6, `test_orchestrator.py` 8, `test_e2e.py` 0 | `python -m pytest tools/pipeline/tests` | approval gate of the dim sweep; runner orchestrator; e2e is a placeholder (0 tests) |
| `tests/playground/` | `test_knn_active_labelling.py` 27; `test_onion_knn_prototype_solver.py` 29 | `python -m pytest tests/playground` | units of ideas 30 and 32 |
| `tests/tools/` | `test_plot_path_tree.py` (0 `def test_`), `test_structsel_rays_header.py` (0), `test_tune_recursive_predictor.py` (0) | `python -m pytest tests/tools` (scripts with checks inside; count shows the file has no pytest functions) | plot path tree; ray count in the sidecar header; the tuner never reads a gate view |
| `tests/viewer/` | `viewer_unit` and `viewer_server_contract` (CTest, `unittest`) | CTest `viewer_unit` (line 2350ff) | viewer sources, decisions, interpretation, security, server contract (WIN32) |

Counts marked by "about" were not counted one by one in this chapter; the number of files is exact. Re-count with `grep -c "def test_" <file>` before relying on a count.

### 4.10 Flow-level guard cards for the idea that is the concrete example (149)

The idea-149 flow is the reference: its `run_flow.py` declares the stages and the guards. Its values (from `configs/gpu_resident_visibility.json`):
- `gate`: `status` DECLARED, `declared` true (declared 2026-11-18 by the owner, multiple choice; `selection` best, variants v1 to v4). The summary decides through `GateSpec`.
- `max_network_stage_minutes`: 30.
- `guard`: `min_hidden_share` 0.01, `max_hidden_share` 0.99 (the network must hide something on the held-out views, but not everything), `roundtrip_poses` 8, `roundtrip_tolerance` 0.001.
- `aa_ratio_max` 0.0025 and `aa_half_width_max` 0.005 (the A/A control limits of the score stage).
- `allow_battery` false; `min_free_gb` 5; `renderer_required` "RTX 3080".
- `quick_seeds` [1337]; `seeds` [1337, 2024, 7]; `quick_views` 0 (as the config records it).
- `pins`: 19 keys (`test_config_pins_match_the_files` asserts the count), `tool`: `build-variants/x149/bin/nosp_x149_gpu_visibility.exe`, `tool_sha256`: `97aff2287767b6e3cdeaeebb37418b5d21a40a45abb4bc8af21a62dae67c3c6c`.
- `precheck`: meshes `T100k_1`, `T250k_1`, `T500k_1`; 12 views; 64 frames; warmup 2; repeats 8; order seeds 1, 2, 3.

Stage cards for 149 (`scripts/run_flow.py`, stage list in its docstring):
- `source`: the pins (`_pin_check`, line 105) then the recorded inputs of idea 101 and idea 95 read, not re-run. Fails with `StepFailed` on a pin that is not the file's sha256.
- `tool`: the pinned tool (`CFG["tool_sha256"]` empty → Incomplete "tool_sha256 is empty; pin ..."; mismatch → StepFailed "... is <hash>, pinned <hash>") and the self-check `--mode selfcheck` (log `self_check.log`).
- `labels`, `train`, `export`, `guard`: network stages. `network_device(...)` and `cpu_network_guard(...)` (card 4.3.12). `guard` checks the shader logits against torch on a sample.
- `estimate`: card 4.3.14.
- `timing`, `score`, `summary`: the timing and the A/A gate are not read in detail here; the summary writes `gate_summary.md` and decides through `GateSpec` now that the gate is declared.
- The stage pins and the sha256 of the tool are in the flow's `common` params (`pinned_sha256`, line 700).

### 4.11 The rule 14 network-stage checks (summary across flows)

- Shared helper: `gpu_train.resolve_device` (card 4.3.11).
- Per-flow CPU rule: `cpu_network_rule.py` (card 4.3.12) in ideas 149 and later.
- Queue CPU guard: card 4.1 Q2.
- Lint CPU scanner: card 4.4.
- Run-time inference placement: PLAYGROUND_RULES section 14 (rule text, no code check). The rule is checked by hand: the owner's global rule, "inference runs where its answer is used". The main session records both numbers when in doubt.

### 4.12 Graduation and the owner override

#### G0. Clean-PASS check (`tools/runq/graduate_if_clean.py`)
- **Path:** `tools/runq/graduate_if_clean.py` (run by the queue after every full PASS: `GRADUATE CHECK <idea>` lines).
- **Protects:** PLAYGROUND_RULES section 11 and owner item 122 (i): a clean full PASS graduates at once and the owner is told afterwards; a PASS that is not clean is reported first.
- **Scans or asserts:** the full run's files: `verdict.json` says PASS with mode full; `hardware_run.json` status VALID and no `HARDWARE_INVALID` flag; integrity not BROKEN (REVIEW is a note); no reported arm faster than the gated one (the verdict's `unearned` field is empty; a missing field is "cannot tell", which is not clean); gate declared; not graduated yet.
- **When and command:** `python tools/runq/graduate_if_clean.py <idea>` writes nothing; `--apply` graduates a clean idea. The queue runs the check without applying it unless it was started with `--auto-graduate`.
- **Failure looks like:** the queue logs `GRADUATE CHECK <idea>: not clean: <FAIL reasons>` for exit 4; any other exit is "could not run".
- **Fix:** the FAIL reasons it prints. **Exception:** none; a not-clean PASS goes to the owner.

#### G1. Graduation integrity check (`tools/docs/graduate_idea.py`)
- **Path:** `tools/docs/graduate_idea.py` (171 lines; `integrity_summary` line 61; `graduate` around line 74-90; CLI flags around line 159-165).
- **Protects:** rule 11: only a clean full PASS graduates (the integrity must not be BROKEN).
- **Scans or asserts:** runs `playground/_shared/integrity.py <idea> --json` in a subprocess; if the summary starts with BROKEN and no `--owner-override` is given, it exits with `<idea>: integrity is BROKEN: ...; re-run before graduating`.
- **Command:** `tools\training\.venv\Scripts\python.exe tools\docs\graduate_idea.py <idea> --evidence "..." [--owner-override "reason"] [--skip-output NAME ...]`.
- **Failure looks like:** the SystemExit text above.
- **Fix:** re-run the idea (the verdict must come from today's code) or wait for the owner's decision.
- **Exception:** `--owner-override "<reason>"`: writes `- **Owner override:** graduated although integrity is BROKEN: <reason>` into `GRADUATION.md`. Used for ideas 125 and 145 on 2026-11-17 (owner item 116): the owner had given no preference, so the recommended option was taken, and the owner confirmed the graduation afterwards. A graduation by hand needs the owner's yes in chat (rule 13: a non-answer is not a yes). A clean PASS needs no yes: it graduates at once and the owner is told afterwards (PR 11; owner item 122 (i)).
- **`--skip-output`:** lists the named folder in `SKIPPED.sha256` and does not copy it (used for idea 125's 81 weight files, 396 MB, item 116).

#### G2. Compare and the integrity column (`playground/_shared/compare_all.py`)
- **Path:** `playground/_shared/compare_all.py` (110 lines). Imports `integrity` and shows the integrity column per idea. A PASS or FAIL with BROKEN integrity is printed as `UNTRUSTED (PASS)` or `UNTRUSTED (FAIL)` and counted as UNTRUSTED. Exit 1 while any idea is BROKEN (rule 10 in PLAYGROUND_RULES).
- **Command:** `tools\training\.venv\Scripts\python.exe playground\_shared\compare_all.py` (rule 6 names a `compare_all.bat` wrapper; no such file is in the repository, see the findings outside the chapter).

### 4.13 Central tests (the main session) and the worker rule

- **The rule for workers:** no build, no test, no run, no git. Source: `.agents/parallel_prompt.md` lines 64-90 (the race guard): concurrent CMake cache writes corrupt `CMakeCache.txt` and Ninja databases; PDB and OBJ locks crash MSVC; multiple test runs create GPU contention and invalid timings. Workers edit only their own files (exclusive file ownership).
- **Shared tree:** AGENTS rule ("Parallel editors share one tree and own disjoint files; a git worktree is used only when the owner asks for one", `.agents/AGENTS.md` line 278). Heavy work uses `build-variants\<task>\` (AGENT WORKFLOW RULE 1).
- **Central pass (Phase 5, main session only):** `cmake --preset release`, `cmake --build --preset release`, `ctest --test-dir build -C Release --output-on-failure`; the debug pass when guards or asserts changed (`ctest --test-dir build-variants/debug -j 8 -LE "gui|perf|pipeline"`); the Python pass `tools\training\.venv\Scripts\python.exe -m pytest tools/training/tests/`. Source: `.agents/parallel_prompt.md` lines 266-300.
- **Idea-level central pass (used in the build wave, owner item 119):** the main session runs each idea's own tests (`pytest playground\NN\tests`), the static integrity and the tool build, after the worker reports. Example in item 119: "146: 45 tests pass, integrity OK; 147: 20 tests pass, tool self-check ok (about 42 % of a test sphere's triangles skipped, all truly back-facing), integrity OK; 148: 19 tests pass, integrity OK."
- **Why workers do not build in shared folders:** the race guard above; plus the one-thing-at-a-time rule for timing (AGENTS: "Only one thing runs during timing work", owner 2026-11-05).

### 4.14 Idea-side unit tests (the rule of a new idea, see section 5)

- Each idea has `playground/NN_*/tests/` (149 has one file). The queue's `tests` box runs it (card 4.1 Q6).
- The owner's build rule of 2026-11-17: "build only, no flow run, no training, no timing" for new builds (owner item 119).

### 4.15 Helpers that are not tests but decide

- `playground/_shared/flow_common.py` (`write_verdict`, `run`, `sha256_file`, `stale_binaries`): the verdict writer and the stage runner. Its `write_verdict` is called by `integrity._write_error_verdict` and by `stub_verdict.py`.
- `playground/_shared/pipeline.py`: the stage engine (`Pipeline`, `Stage`, `Incomplete`, `GateFailed`, `code_hashes`, `--describe-gate`, `--list`, `--only`, `--from`, `--force`). The resume key hashes the flow's `scripts/` and the shared modules it imports (owner item 70; test `tools/bench/tests/test_pipeline_fingerprint.py`). A stage whose key changed is re-run.
- `playground/_shared/thermal.py` (owner decision 61): the thermal pause and resume (test `tools/bench/tests/test_thermal_guard.py`).
- `playground/_shared/gate_spec.py`: `GateSpec` and `spec_consistency_errors` (used by C4).
- `playground/_shared/stages.py` and `family_root.py`: shared stages (`m2_summary` is a gate decision in C4's list).
- `playground/_shared/predict_onnx.py` and `playground/_shared/phase_timing.py`, `failure_breakdown.py`: helpers; the breakdown helpers have their tests (card 4.6.3).

---

## 5. Rules, and how each is enforced

Source legend: PR = `playground/PLAYGROUND_RULES.md` section; OD = `.ignore/owner_decisions.md` item; AG = `.agents/AGENTS.md` or `.agents/parallel_prompt.md`. "Manual" means no code checks it.

| No. | Rule | Source | Enforced by |
|---|---|---|---|
| 1 | One folder per idea, `run_all.bat` the only entry point | PR 1 | Manual (folder shape); C2 checks the launcher |
| 2 | `run_all.bat` returns the decision as exit code: 0 PASS, 4 FAIL, 3 INCOMPLETE or NOT_IMPLEMENTED, 1 ERROR, 2 environment missing | PR 2 | C2 launcher, C3 exit-code-propagates (full), `env.bat` (exit 2), `stub_verdict.py` (exit 3) |
| 3 | Every run writes `verdict.json`, with the keys of the example (`idea`, `verdict`, `exit_code`, `gate`, `passed`, `total`, `key_metrics`, `mode`, `dataset`, `report`, `detail`, `finished_utc`) | PR 3 | `flow_common.write_verdict` (pipeline); C5 needs `provenance`; the lanes read `exit_code` |
| 4 | The gate is fixed in the README before the first full run; a pre-check may end FAIL early | PR 4 | Manual (README text); C5 accepts the early FAIL with `detail` "stopped early" |
| 5 | `--quick` is a smoke test, never a verdict; quick writes `"mode": "quick"` | PR 5 | C5 BROKEN when a full verdict has mode other than full; lanes never count a quick as a result |
| 6 | `compare_all` shows all verdicts; exit 1 on ERROR | PR 6 | `compare_all.py` (card G2) |
| 7 | Backlog link `**Playground:**` in each todo entry | PR 7 | Manual |
| 8 | Build flows on the shared pipeline; declare the gate twice, decide once; one stage decides | PR 8 | C4 verdict-matches-gate (direct `decide` and GateSpec consistency) |
| 9 | Fake data is forbidden (invented costs, simulated output, formula labels, random fallbacks, decorative training) | PR 9 | C1 no-fake-data; `playground_rule9_lint`; `rule9_patterns.py`; `import_scan.py` |
| 10 | A verdict counts only with integrity OK | PR 10 | C1 to C7; `check_integrity.bat`; lanes BLOCKED on a broken pre-run check (through the launcher) |
| 11 | Winners graduate to `winning_ideas/` when a full PASS is clean; a clean PASS is graduated at once; the owner is told afterwards | PR 11; OD 122 (i) | G1 graduation check; `winning_ideas_lint` |
| 12 | Every idea is a node in the lineage graph; a variant names its parent in the first words of its one-line description | PR 12 | `test_idea_lineage.py` (CTest `idea_lineage_lint`); `build_idea_lineage.py --check` (closing); `ideas_docs_lint` |
| 13 | Winning ideas are frozen; change only on the owner's multiple-choice yes ("No answer is NOT a yes") | PR 13; OD 112 | `winning_ideas_lint` (copies); manual for the rest; AG repeats it |
| 14 | Network work runs on the GPU; training on the GPU; a CPU path only with a declared reason, confirmed by the owner; pre-check lists every network stage with an estimate; stage over about 30 min fixed first | PR 14; OD 123, 124 | `lanes` CPU guard and env refusal (Q1, Q2); `test_no_cpu_network_work.py`; `resolve_device`; `cpu_network_rule.py`; the estimate stage (4.3.14); `no_room` rule is manual |
| 15 | An idea with no room to win (under about 2 %) is not run | PR 14 (end) | Manual (the pre-check states the room) |
| 16 | Quick runs first: every quick run done and audited before any full run; one table to the owner | PR 14 (end) | Lanes runs quick then full per idea; the order across ideas is manual |
| 17 | Failure audit flow: an automatic report; FAIL, INCOMPLETE or flagged pauses lane A for an agent audit | OD 76, 80, 117; `.ignore/implementation/failure_audit_flow.md` | `failure_audit.py`; `lanes` audit pause (Q10) |
| 18 | Four failure sources for every learned idea (wrong model, thin data, slow inference format, CPU inference for GPU work), answered in the plan before a full run | OD 114 | Manual; the pre-check item in the todo |
| 19 | Holes are not a pass or fail criterion | OD 113 | Manual; the gate code (for 125 and 145 the holes are reported) |
| 20 | Every number in a verdict is measured; no hard-coded costs | PR 9 | C1 patterns; manual for the rest |
| 21 | Verdicts from before 2026-10-10 have no provenance and are BROKEN until re-run | PR 10 | C5 "no provenance" |
| 22 | Every executable a flow runs is a verdict input (a CTest binary too) | PR 10 | C5 binaries list; `playground_binary_keys_lint` for resume |
| 23 | Commit title only, no co-author line (memory rule) | memory note `commit-title-only` | Manual |
| 24 | Parallel workers: no build, no test, no run, no git | AG (`parallel_prompt.md` race guard) | Manual (the prompt) |
| 25 | One todo entry and one queue line per task, same id | queue.md header (owner 2026-11-17) | `test_queue_todo_ids.py` (CTest `queue_todo_ids_lint`) |
| 26 | Backlog ticks: no parent ticked with open sub-tasks; mirrors agree; a ticked entry does not say UNMET | AG rule 2 | `todo_tick`, `todo_mirror`, `todo_done_when` lints (CTest) |
| 27 | A winner is never edited, rebuilt or re-run (item 112, rule 13) | OD 112 | `winning_ideas_lint` (copies only); manual for the source |
| 28 | Pins: every config hash equals its file; the tool hash equals the pinned value | pin rule (`pin_config.py` docstring, resume file section 3) | Q4 pins box; Q5 build skip; source stage in the flow; B1 pin tool |
| 29 | A new idea's flow is scanned for CPU network work before it is queued | OD 123, queue.md | Q2 at `--plan` (manual step 8) |
| 30 | The owner's ASUS mode and cooling rules (Manual mode fixed during a queue, quiet check, 47 C) | OD 73, 74; `lanes.py` docstring | Q9 cooldown, quiet check; mode itself manual |
| 31 | Only one thing runs during timing work | OD (2026-11-05); AG | Lanes (one lane A window at a time); manual for other work |
| 32 | Hardware record must be VALID for a clean result | PR 11; OD 120 | `run_measured.py` writes it; `record_verdict` reads it; an INVALID record makes a PASS not clean (manual reading) |

---

## 6. What passes and what fails

### 6.1 Pass and fail conditions by check

| Check | Passes when | Fails when | Next step |
|---|---|---|---|
| Env refusal (Q1) | variable empty or `0` | variable set to anything else | the queue stops (exit 2); unset and queue again |
| Queue CPU guard (Q2) | no open hits (or every hit is covered by a declaration) | an open hit | none of the idea's boxes start; decide: move to GPU or declare |
| Queue parser (Q3) | every line valid | duplicate, unknown flag, timed untimed stage, empty item | queue exits 2 before any box |
| Pins box (Q4) | every config pin non-empty, matching, no problems | empty, stale, or the tool breaks | idea BLOCKED; fill pins, queue again |
| Build (Q5) | build script exit 0, or skipped by the pinned hash | non-zero exit | idea BLOCKED |
| Tests (Q6) | pytest exit 0, or skipped by unchanged hash | non-zero | idea BLOCKED |
| Untimed (Q7) | stage exit 0 | non-zero | WARN; later untimed stages dropped |
| Quick (Q8) | exit 0, 3 or 4 | exit 1 or 2 | quick blocked; full skipped; audit |
| Audit pause (Q10) | `needs_agent_audit` false | FAIL, INCOMPLETE, BLOCKED, ERROR, UNKNOWN or any flag | lane A waits for the pending file to be deleted |
| Integrity static (C1, C2, C4) | no BROKEN | any BROKEN | `verdict.json` ERROR, exit 1; the flow never starts |
| Integrity full (C1 to C7) | no BROKEN (REVIEW allowed) | any BROKEN | compare shows UNTRUSTED; graduation refused |
| CPU network lint (4.4) | no new hit, no stale baseline row | new hit without declaration; baseline row gone | CTest fails |
| rule-9 lint (4.5.1) | no playground violation; no new imported hit; selftest sees seven rules | any | CTest fails |
| Flow CPU rule (4.3.12) | device cuda and no CPU fallback | CPU or fallback | flow INCOMPLETE (exit 3) with `BLOCKED:` message |
| resolve_device (4.3.11) | CUDA available | CUDA missing and `NOSP_ALLOW_CPU_TRAIN` not `1` | RuntimeError; flow INCOMPLETE through the rule |
| Estimate (4.3.14) | train and guard estimates at or under 30 min | over 30 min, or no quick rates | INCOMPLETE; fix before the run |
| Tool self-check (4.3.13) | exit 0 and `self-check ok` | `self-check FAILED` or non-zero | the flow stage fails; fix the tool |
| Early guards (4.3.10) | data pass | reason text | INCOMPLETE `BLOCKED: ...` |
| Doc generation check (4.7) | files equal the rebuild | stale file | regenerate and commit |
| Lineage check (4.7.2) | files equal the rebuild | stale file | regenerate and commit |
| Todo lints (4.5.2 to 4.5.4) | no new violation, no stale baseline row | any | fix the backlog |
| `playground_integrity_selftest` (4.5.6) | every seeded case as expected, I1, I2, P1 | any | fix the checker or re-run the idea |

### 6.2 The verdict word and the exit code

Source: `playground/PLAYGROUND_RULES.md` section 2 (table), and `integrity.py` (exit 1 on BROKEN), `pipeline.Incomplete` (exit 3). The lanes treat exit codes as in card Q8. Full table of the exits of `run_all.bat`: 0 PASS, 4 FAIL, 3 INCOMPLETE or NOT_IMPLEMENTED, 1 ERROR (includes the BROKEN pre-run check), 2 environment missing (`env.bat`).

### 6.3 What each outcome leads to

- A BROKEN pre-run check: the verdict becomes ERROR, the flow does not run, the lanes count the quick or full run as exit 1 and block the idea (Q8).
- An INCOMPLETE: no gate decision; the lanes accept a quick INCOMPLETE (exit 3) as "the wiring ran"; a full INCOMPLETE pauses lane A for the audit (Q10).
- A FAIL: a valid result; it pauses for the audit (Q10); the owner decides DROP, REITERATE or RE-RUN ONLY (OD 76).
- A clean PASS: graduates at once with the G1 tool, and the owner is told afterwards (PR 11; OD 122).
- A PASS that is not clean (INVALID hardware record, integrity mark, a reported arm faster than the gated one): reported to the owner first (OD 122 (i)). A pass whose only faster reported arm is a sibling that is itself a winner graduates at once (owner item 138, idea 160).

### 6.4 Known false alarms and old failures (recorded)

| Item | What happened | Where recorded | Status in the files read |
|---|---|---|---|
| Model-scored gate without `model_sha256` (C5) | Ideas 125 and 145 marked BROKEN after graduation; a bookkeeping gap, not a wrong result | OD 116 (2026-11-17) | Graduated with `--owner-override`; the next variants (146-148) to record `model_sha256` |
| `verdict-matches-gate` flags a function named `decide` (C4) | Idea 131's quick run ERROR | OD 103 (2026-11-17); fixed by renaming to `reuse_decision` | Closed |
| Wrong self-check data in idea 124's tool | Quick run ERROR | OD 100 (2026-11-17) | Fixed in the tool's test data |
| Pin helper filled every `tool_sha256` with the top tool's hash (idea 130) | Quick run ERROR (queue's pin check) | OD 81 (2026-11-17) | Fixed in `pin_config.py` walk (comment "bug fixed 2026-11-17") |
| Pin rule "no rule" blocked ideas 128, 129, 133, 143, 144 | Wrong blocks | `tools/runq/lanes.py` comment, lines 261-263 (main session, 2026-11-16) | Now a warning, not a block |
| Idea 131 untimed CPU inference not caught | An untimed stage ran network inference on the CPU for hours; the flow rule covered timed runs only | OD 123 | Rule 14 extended to preparation stages; the GPU fix is staged |
| Hardware record INVALID (foreign load above 8 %) | Idea 124 full run | OD 120 | Record INVALID; not a guard block by itself |
| Hardware record INVALID from sync apps | OneDrive's sync service used about 130 % of a core at the end of two quick runs; idea 163's record was INVALID because of the OneDrive sync at the end of its run (2026-11-19) | `.ignore/todo/queue.md` section 1 (the run block notes; the same notes name GitHub Desktop) | Not a guard; the record is INVALID and the run is not clean. Keep sync apps quiet during timed runs |
| `playground_integrity_selftest` under induced load | Timed out with all cores busy; failing at -j1 in the same round | OD lines 305 and 394 (2026-11-05 and 2026-11-06 rounds) | Set to `RUN_SERIAL` with timeout 300 (CMake comment); current state not recorded (O-8) |
| Ideas 02-07 integrity self-test against older shared code | The verdict-is-legitimate check reports BROKEN: their full verdicts were made from older shared code (the lint's own comment) | `tests/lint/test_playground_integrity.py` `KNOWN_OLD_RECORDS` (owner decision of 2026-11-18, owner item 139) | Allowed for those six folders only, for the one reason "shared_sha256 differs from today's code"; not re-run (O-10) |
| Idea 131 quick run ERROR "integrity false alarm" (queue.md section 4) | Same as the `decide` item | OD 103 | Closed |

---

## 7. Worked examples (from real files)

### Example 1: a real todo line that a lint checks

`.ignore/todo/queue.md` line 144 (checked by `tests/lint/test_queue_todo_ids.py`):

```
- [x] workflow lint: every queue id has a todo entry (`tests/lint/test_queue_todo_ids.py`)
```

The lint reads `(todo: <id>)` references in queue.md and the bold or back-quoted ids on list lines of todo.md. This line has no `(todo: ...)` reference, so the lint does not read it as a queue reference; it is a completed item that names the lint. The lint would fail if a line such as `- [ ] new work (todo: some-new-id)` were added without a todo entry named `some-new-id`.

### Example 2: a real lanes log excerpt (guards at work)

`tools/runq/state/lanes.log`, lines 1515 to 1522 (five guards, then the exemption of idea 131, shown as written; lines 1523 to 1526 are four more "no CPU network work" guard lines, not shown):

```
2026-11-18T12:22:52 CPU guard 150_shadow_caster_gpu_network: no CPU network work
2026-11-18T12:22:52 CPU guard 154_part_lod_margin_gpu: no CPU network work
2026-11-18T12:22:52 CPU guard 155_pooled_mask_vs_whole_mesh: no CPU network work
2026-11-18T12:22:52 CPU guard 156_structure_walk_time_check: no CPU network work
2026-11-18T12:22:52 CPU guard 157_grid_classifier_offset_bins: no CPU network work
2026-11-18T12:22:52 CPU EXEMPT 131_onion_anchor_gating: scripts/onion_host_answers.py: CPUExecutionProvider exempted: configs/onion_anchor.json: Untimed sampled equality report only: cpu_sample_check runs cpu_sample_poses (64) he
2026-11-18T12:22:52 CPU EXEMPT 131_onion_anchor_gating: scripts/onion_host_answers.py: InferenceSession exempted: configs/onion_anchor.json: Untimed sampled equality report only: cpu_sample_check runs cpu_sample_poses (64) he
2026-11-18T12:22:52 CPU guard 131_onion_anchor_gating: no CPU network work
```

Reading: idea 131 has two CPU hits in `scripts/onion_host_answers.py`, both covered by the declaration in `configs/onion_anchor.json` (the reason is cut at 200 characters in the log; the full text is in the config). The other ideas have no hit.

### Example 3: a real verdict (a FAIL that the rules treat as a valid result)

`playground/_output/124_occlusion_visible_part_lod/full/verdict.json`, first fields:

```json
{
  "idea": "124_occlusion_visible_part_lod",
  "verdict": "FAIL",
  "exit_code": 4,
  "gate": "for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out cap views at all of idea 95's distance shells, ...",
```

Reading: `exit_code` 4 is a valid FAIL (rule 2). The verdict is only a result if C5 finds no BROKEN (it has provenance; the integrity status is in the idea's card). The owner recorded the outcome as "FAIL 1/3" (OD 120) and the audit cause "training_data" (OD 121). The hardware record was INVALID (OD 120), which the rules do not count as clean for a PASS; for a FAIL the record is noted, not used to block.

### Example 4: a real pin row and the pin tool's output form (reconstructed from the code)

Config `playground/149_gpu_resident_visibility/configs/gpu_resident_visibility.json` has a `pins` object of 19 keys, for example:

```
"playground/_output/101_occlusion_query_skip/full/state.json": "ca363b69540045804be3affd7cf604a3ff5219650c450bb6e1a988ca085161ae"
```

The pin tool (`.ignore/context/tools/pin_config.py`) rewrites a value only when the key names an existing file. A stale value makes the walk report `ok` with a new value, and `--check` prints `N pin keys, M changed, K problems`. An empty value followed by a missing file prints `PROBLEM <path> missing <target>` (reconstructed from the code, not captured).

### Example 5: an integrity output for idea 149 (reconstructed from the code, not captured)

The static run for idea 149 would print one summary line and one line per static check (C1, C2, C4 are the static set; the flow declares a GateSpec, so C4 reads `describe-gate`):

```
149_gpu_resident_visibility: OK
    no-fake-data            OK
    launcher                OK
    verdict-matches-gate    OK
```

If the flow were missing its `check_integrity.bat` call, the summary would read `149_gpu_resident_visibility: BROKEN: launcher: does not call check_integrity.bat` and the line for launcher would carry `[playground/149_gpu_resident_visibility/run_all.bat]`. The exact check order is `CHECKS` (line 80), and the output loop is in `integrity.main`. A real run was not made for this chapter (no runs allowed in the research task).

### Example 6: a real CPU-lint baseline row

`tests/lint/cpu_network_baseline.txt`, row for idea 100 (an old hit that the ratchet keeps until the idea is fixed or exempted):

```
100_occlusion_node_pruning::scripts/run_flow.py::CPUExecutionProvider
```

Reading: the lint's own test `test_no_new_cpu_network_work` accepts this row (it is in the baseline). The queue does not read the baseline: if idea 100 were queued with no declaration, the queue would BLOCK it (card Q2). This is the difference that open point O-2 describes.

---

## 8. Checklist

Use it for a new idea before it is queued.

- [ ] Folder shape: `run_all.bat`, `README.md`, `scripts/run_flow.py`, `configs/`, `cpp/` (if a tool), `tests/` (PR 1).
- [ ] Launcher: checker call before the flow line; `exit /b %errorlevel%` after the flow; no `%errorlevel%` inside a block; stub label (C2).
- [ ] `run_flow.py` declares the gate with `gate_spec=GateSpec(...)` and decides only with `ctx.decide_gate` (C4).
- [ ] No direct call named `decide` anywhere in `scripts/` (C4 false alarm risk; rename a helper if needed).
- [ ] The network stages call `resolve_device` (training) and `cpu_network_guard` (flow CPU rule), and the entry calls `refuse_cpu_training_env()`.
- [ ] No `InferenceSession`, `CPUExecutionProvider`, `Ort::Session`, `SetIntraOpNumThreads`, `onnxruntime` include, `torch.set_num_threads`, or `.backward()` without `resolve_device` in the idea's own code, or each one has a `cpu_network_work` declaration with a reason.
- [ ] Unit tests in `playground/NN_*/tests/` pass: `tools\training\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider playground\NN_*\tests`.
- [ ] Tool built, with its self-check run: `--mode selfcheck` (149) or `--self-check` (124), exit 0 and `self-check ok` (or the tool's own word).
- [ ] Pins filled: `tools\training\.venv\Scripts\python.exe .ignore\context\tools\pin_config.py playground\NN_*\configs\<cfg>.json --check` prints 0 problems.
- [ ] Static integrity: `playground\check_integrity.bat NN --static` prints OK for every check (exit 0).
- [ ] CPU scan: a one-line queue file with `NN_...` run through `lanes.py --plan` prints `CPU guard NN_...: no CPU network work` (or a declared exemption line).
- [ ] Quick run done with `run_all.bat --quick` (writes `_output\NN\quick\verdict.json`, `"mode": "quick"`), then audited.
- [ ] Estimate: the quick run exists, so the full run's estimate stage can scale from `quick_rates.json`; every network stage is under the config's `max_network_stage_minutes`.
- [ ] Catalog entry in `doc/ideas/catalog.json` (one line, abstract at least 150 characters, family, plans, backlog key); parent named in the first words of the one-line description for a variant.
- [ ] `build_idea_lineage.py` run; `lineage.json`, `LINEAGE.md`, `lineage.puml` committed with the idea.
- [ ] `build_ideas_docs.py` run; the card between the markers exists in `README.md`.
- [ ] Todo entry and queue line with the same id (`test_queue_todo_ids.py` by hand).
- [ ] Queue (only after the owner's table of quick results): `lanes.py <queue> --plan` shows the boxes and no `BLOCKED`.
- [ ] After the full run: `check_integrity.bat NN` shows no BROKEN; the verdict is recorded by the main session from `record_verdict.py` draft; the failure audit has been read.
- [ ] Clean PASS only: graduate with `graduate_idea.py` (refused when BROKEN unless the owner says so in chat).

---

## 9. Common mistakes and their fix (from the files)

| Mistake | What the files record | Fix |
|---|---|---|
| A quick run was taken as a result | Rule 5; the lanes accept quick exit 3 or 4 only as "the wiring ran" | Only a full verdict counts; quick output stays in `quick/` |
| Verdict edited by hand | Rule 10 and C5: a verdict with changed hashes is BROKEN | Re-run the flow; never edit `verdict.json` |
| Pins filled by hand or with the wrong tool | OD 81 (idea 130): every `tool_sha256` filled with the top tool's hash | Use `pin_config.py` only; check with `--check` first |
| A rebuilt tool without a new pin | C5 "binary ... was rebuilt after the run"; queue `build` skip uses the pin | Fill the pin after the build, re-run the quick run (code hash changes) |
| `%errorlevel%` inside a block in `run_all.bat` | C2 BROKEN: returns 0 on FAIL | Use the `goto :stub` form as in 149's `run_all.bat` |
| A direct `ctx.decide(...)` | C4 BROKEN; rule 8 | `ctx.decide_gate(GATE_SPEC.evaluate(rows))` |
| A helper named `decide` that is not a verdict | OD 103 (idea 131) C4 false alarm | Rename the helper (`reuse_decision`) |
| Fake costs or random fallbacks | Rule 9 (C1, rule-9 lint) | Measure, or declare `S.not_implemented(...)` |
| A network stage on the CPU for training | Rule 14; OD 123 | Run on CUDA; `resolve_device` |
| `NOSP_ALLOW_CPU_TRAIN` set in a real queue | Queue refusal (Q1) and flow refusal | Unset it; only the unit tests set it |
| A CPU inference left in an untimed stage | OD 123 (idea 131, about 6.8 billion rows on the CPU; stopped after 5 h 10 min) | The CPU lint and the flow rule catch the code; check untimed stages by hand too |
| Baseline row added for a new hit | Lint text: "do not baseline new ones" | Declare the path in the config with a reason, or move to GPU |
| A baseline row removed by a fix but not removed from the file | Ratchet: a row that no longer matches fails | Remove the row (the file may only shrink) |
| Winner edited or re-run | Rule 13; OD 112; item 116 (a non-answer is not a yes) | Create a variant folder; ask the owner in chat |
| Graduation with a BROKEN integrity | G1 refuses; OD 116 needed `--owner-override` | Re-run; or the owner's yes in chat, then `--owner-override` with the reason |
| `playground_integrity_selftest` run in parallel with the perf-sensitive tests | CMake comment (RUN_SERIAL), OD lines 305, 394 | Run it alone; `RUN_SERIAL TRUE` is set |
| Todo tick with open sub-tasks | AG rule 2 and `todo_tick_consistency_lint` | Untick, or close the sub-tasks |
| Queue line for an idea without its todo entry | `test_queue_todo_ids.py` | Write the todo entry with the same id first |
| A workers' build in a shared folder | `.agents/parallel_prompt.md` race guard | Workers write files only; the main session builds |
| Pin error on a sibling `tool` in a nested config section | `pin_config.py` walk comment (fixed 2026-11-17) | Current tool fixes it; check with `--check` |
| Cards edited by hand inside markers | `build_ideas_docs.py` docstring: "generated part only" | Edit `doc/ideas/catalog.json`, rebuild |

---

## 10. Open points

These are places where the code, the rules and the notes disagree, or where a rule has no code behind it. Each has been seen in a file; none was reproduced by running a check (no runs were allowed).

- **O-1. `decorative-training` is a warning in the rule-9 lint but BROKEN in integrity C1.** `playground/_shared/integrity.py` lines 137-145 add every `decorative_check` hit to `found` and return BROKEN when `found` is not empty. `tests/lint/test_playground_rule9.py` lines 132-133 exclude `WARNING_RULES` (which contains `decorative-training`, `playground/_shared/rule9_patterns.py` line 24) from the playground failures. The rule text (PLAYGROUND_RULES section 10 table: "any rule-9 pattern in scripts/*.py ... including a trained model whose outputs nothing reads") is closer to the integrity code. Owner decision needed.
- **O-2. The queue ignores the CPU lint baseline.** `tools/runq/lanes.py` docstring says the lint's baseline "excuses nothing here", so an idea that is in `cpu_network_baseline.txt` (for example `100_occlusion_node_pruning`) is BLOCKED by the queue unless it declares its hits. The lint itself accepts it. Intended by the code; the owner should know that old ideas cannot be re-queued without a declaration (and PLAYGROUND_RULES section 14 says the old ideas "stay as they are... cannot be re-run until moved to the GPU", todo `queue-refuses-cpu-network-work`).
- **O-3. The pin tool's root path (closed on re-check).** `.ignore/context/tools/pin_config.py` sets `REPO` from its own location (`Path(__file__).resolve().parents[3]`, line 13), as `lanes.py` does, so a checkout elsewhere pins its own files. An earlier draft of this chapter called the path hard-coded; that was wrong.
- **O-4. Two layers for the training environment variable.** `playground/_shared/gpu_train.py` `resolve_device` accepts `NOSP_ALLOW_CPU_TRAIN=1` (CPU allowed, recorded), and `playground/149.../scripts/cpu_network_rule.py` refuses any non-zero value at flow entry. Both are consistent for flows. The unit tests rely on the first layer; nothing checks the second for a non-149 flow that does not import `cpu_network_rule.py` (older flows do not call `refuse_cpu_training_env`; only the queue refuses it for them). Checked on 2026-11-19: 9 of the 160 flow `run_flow.py` files call `refuse_cpu_training_env`; the other 151 do not, so for them only the queue refuses the variable.
- **O-5. C1's imported-module baseline is matched by a text key.** `import_scan.baseline_key` (line 126) builds the key from the rule and the source snippet. Editing a grandfathered line changes its key, so it becomes a new hit (BROKEN). Intended, but it means a formatting change to an old tools line can break an idea. Not tested in the files read.
- **O-6. "BLOCKED" is not a verdict word.** PLAYGROUND_RULES section 14 says a flow "ends BLOCKED, never PASS or FAIL". Section 2 has no BLOCKED verdict; the code raises `Incomplete` (exit 3, verdict INCOMPLETE) with a message that starts with `BLOCKED:`. The queue's own word `BLOCKED` is for an idea in the queue (a different thing). Decide the wording.
- **O-7. The training-device rule has two sources for the variable.** See O-4. Also `resolve_device` uses the exact string `1` (`os.environ.get(ALLOW_CPU_ENV, "").strip() == "1"`), while the queue and the flow rule treat any non-zero value as a refusal. A value such as `2` is refused by the queue, allowed by `resolve_device` only when it is exactly `1`, so `2` is refused by `resolve_device` (RuntimeError) but refused by the queue too. Consistent in effect; written differently.
- **O-8. The integrity self-test under load.** OD lines 305 and 394 record it timing out under induced load. The CMake comment records `RUN_SERIAL TRUE` and timeout 300. The files read do not show a later test of the fix under load. Re-test once the queue is idle (not during a timed run).
- **O-9. `tests/lint/todo_mirror_baseline.txt` row format.** Its single row is `classify::.ignore/todo/todo.md=open,.ignore/todo/todo_benchmarking.md=x,.ignore/todo/todo_raylib_integration.md=open`, which is not the `file::entry` format of the other todo baselines and does not look like an entry key. Check that the lint's `baseline_rows` reads it as intended.
- **O-10. Ideas 02-07 and the I1 self-test.** Since 2026-11-18 `tests/lint/test_playground_integrity.py` allows exactly one BROKEN reason for ideas 02-07 (`KNOWN_OLD_RECORDS`; the test's comment cites owner item 139): "shared_sha256 differs from today's code", check `verdict-is-legitimate`. The main session's review note of 2026-11-18 at the end of this chapter recorded six BROKEN cases that day; with the allowance the self-test is expected to pass. Not run for this review (about 4 minutes). The main session should run it once when the queue is idle.
- **O-11. Lints outside CTest.** Most files in the unit-test folders (`playground/_shared/tests`, `tools/bench/tests`, `tools/training/tests`, `tools/gate_v2/tests`, `tools/pipeline/tests`, `tests/playground`, `tests/tools`) are not registered in CTest; a few are (for example `tools/pipeline/tests/test_orchestrator.py`, `tools/bench/tests/test_run_measured_launch.py`). `tools/runq/tests/` is not registered at all. The four lints `test_no_cpu_network_work.py`, `test_queue_todo_ids.py`, `test_idea_lineage.py` and `test_failure_breakdown_helpers.py` were registered on 2026-11-18 (`CMakeLists.txt` lines 2606 to 2622). Rules 12 and 14 name `tests/lint/...` files as if they ran in CI; the closing list in `queue.md` section 6 names lints by file name only. Decide whether the unit-test folders join CTest.
- **O-12. Closing list names test files by file name.** `queue.md` section 6 names `test_ideas_docs`, `test_idea_lineage`, `test_todo_tick_consistency`, `test_winning_ideas` without a path or a command. This chapter gives the commands (section 3.6). Keep the two in step.
- **O-13. `critical-path --check` depends on `node`.** The CTest is registered only when `node` is found at configure time (CMake line 2459). A machine without `node` skips it silently; the closing check then has to be run by hand.
- **O-14. The `decide` name rule is broad.** C4 flags any call named `decide` (card 4.3.4). Owner item 103 shows a false alarm. A narrower rule (a call on a `ctx` object) would avoid it; the owner decides.
- **O-15. Model-scored gate and graduation.** C5 needs `model_sha256` on predictions for a model-scored gate. Ideas 125 and 145 lack it (OD 116). Ideas 146-148 are asked to record it (OD 116 "Open"); confirm when they run.
- **O-16. Timing estimate is a lower bound.** The estimate stage for idea 149 scales timing from the smallest tier (card 4.3.14). A longer tier can exceed the estimate without a warning.
- **O-17. Early guard EARLY_BLOCK_DEGENERATE is report-only in idea 100.** OD 71 (2026-11-16): blocking "would turn idea 100's recorded PASS into BLOCKED". This is a choice recorded by the owner, not a bug; kept here so a reader knows a guard can be report-only.
- **O-18. The queue's `TIMED_WORDS` match is substring-based.** Card Q3: a harmless name containing `tim` is refused. Intended (strict), but a reader might not expect it.
- **O-19. `run_measured` and the queue's measured arguments.** `lanes.py` passes `--measured-args` to `run_measured.bat` (owner item 64). The guards inside `run_measured.py` (hardware record, thermal guard, nvml) are not covered by a card in this chapter beyond the unit-test folder `tools/bench/tests/`. A separate chapter should cover the measured window.
- **O-20. Matrix marks from code and rules.** The matrix in section 11 combines what the code does (X) with what the rules require and the main session does by hand (H). An H is a rule without code, not a claim that a check was run.

---

## 11. Matrix: every guard and test against the moment it applies

Columns: **IB** idea build (before any run, after the worker's files exist); **BQ** before queueing (`--plan`, scans); **QS** queue start (lane B and lane A boxes); **IF** inside the flow (every run); **AR** after the run (full or quick, verdict, audit, graduation); **BC** before a commit (CTest `lint` label or a by-hand lint); **CL** closing checks (the list in section 3.6, central pass).

Marks: **X** the code or the rule places the check there; **H** by hand, as the rules or the notes say; **-** does not apply.

| # | Guard or test | Path (short) | IB | BQ | QS | IF | AR | BC | CL |
|---|---|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| 1 | Env refusal `NOSP_ALLOW_CPU_TRAIN` (queue) | `tools/runq/lanes.py` | - | X | X | - | - | - | - |
| 2 | Queue CPU network guard | `tools/runq/lanes.py` | - | X | X | - | - | - | - |
| 3 | Queue parser | `tools/runq/lanes.py` | - | X | X | - | - | - | - |
| 4 | Pins box | `lanes.py` + `pin_config.py` | H | X | X | X | - | - | - |
| 5 | pin_config.py `--check` (manual) | `.ignore/context/tools/pin_config.py` | X | X | - | - | - | - | - |
| 6 | Build box and build skip | `lanes.py` | H | - | X | - | - | - | - |
| 7 | Tests box (idea's pytest) | `lanes.py`, `playground/NN/tests` | X | - | X | - | - | H | - |
| 8 | Untimed box | `lanes.py` | - | - | X | - | - | - | - |
| 9 | Quick-run gate and code hash | `lanes.py` | - | - | X | - | X | - | - |
| 10 | Cooldown, AC power, quiet check | `lanes.py` | - | - | X | - | - | - | - |
| 11 | Audit pause | `lanes.py`, `failure_audit.py` | - | - | - | - | X | - | - |
| 12 | Verdict record draft | `tools/runq/record_verdict.py` | - | - | - | - | X | - | - |
| 13 | Integrity static: run_all.bat pre-run | `playground/check_integrity.bat --static` | H | - | - | X | - | - | - |
| 14 | C1 no-fake-data | `integrity.py`, `rule9_patterns.py`, `import_scan.py` | X | - | - | X | X | X | X |
| 15 | C2 launcher | `integrity.py` | X | - | - | X | X | - | X |
| 16 | C3 exit-code-propagates | `integrity.py` | - | - | - | - | X | - | X |
| 17 | C4 verdict-matches-gate | `integrity.py` | X | - | - | X | X | - | X |
| 18 | C5 verdict-is-legitimate | `integrity.py` | - | - | - | - | X | - | X |
| 19 | C6 verdict-is-not-trivial | `integrity.py` | - | - | - | - | X | - | X |
| 20 | C7 stage-dirs-match-flow | `integrity.py` | - | - | - | - | X | - | X |
| 21 | Full integrity per idea (`check_integrity.bat NN`) | `playground/check_integrity.bat` | - | - | - | - | X | - | X |
| 22 | compare_all (integrity column) | `playground/_shared/compare_all.py` | - | - | - | - | X | - | X |
| 23 | Flow CPU rule (`cpu_network_rule.py`) | `playground/149.../scripts/cpu_network_rule.py` | H | - | - | X | - | - | - |
| 24 | `refuse_cpu_training_env` at flow entry | same file | H | - | - | X | - | - | - |
| 25 | `resolve_device` (training device) | `playground/_shared/gpu_train.py` | H | - | - | X | - | - | - |
| 26 | Early guards | `playground/_shared/early_guards.py` | H | - | - | X | - | - | - |
| 27 | Estimate stage | idea's `run_flow.py` | - | - | - | X | - | - | - |
| 28 | Tool self-check (flow stage) | the idea's tool | X | - | - | X | - | - | - |
| 29 | Tool self-check (by hand) | the idea's tool | X | - | - | - | - | - | - |
| 30 | Source stage pins (flow) | idea's `run_flow.py` | - | - | - | X | - | - | - |
| 31 | Resume fingerprint (pipeline) | `playground/_shared/pipeline.py` | - | - | - | X | - | H | - |
| 32 | `env.bat` (exit 2) | `playground/_shared/env.bat` | - | - | - | X | - | - | - |
| 33 | `stub_verdict.py` (exit 3) | `playground/_shared/stub_verdict.py` | - | - | - | X | - | - | - |
| 34 | Graduation integrity check | `tools/docs/graduate_idea.py` | - | - | - | - | X | H | - |
| 35 | CPU network scanner (lint) | `tests/lint/test_no_cpu_network_work.py` | H | X | X | - | - | X | X |
| 36 | rule-9 lint (`playground_rule9_lint`) | `tests/lint/test_playground_rule9.py` | H | - | - | - | - | X | X |
| 37 | Integrity self-test (`playground_integrity_selftest`) | `tests/lint/test_playground_integrity.py` | - | - | - | - | - | X | X |
| 38 | Integrity self-test perf twin | same file, `--perf` | - | - | - | - | - | X | X |
| 39 | Integrity relink flagged | `tests/lint/test_integrity_relink_flagged.py` | - | - | - | - | - | X | X |
| 40 | Playground binary keys | `tests/lint/test_playground_binary_keys.py` | - | - | - | - | - | X | X |
| 41 | Todo tick consistency | `tests/lint/test_todo_tick_consistency.py` | - | - | - | - | - | X | X |
| 42 | Todo mirror consistency | `tests/lint/test_todo_mirror_consistency.py` | - | - | - | - | - | X | X |
| 43 | Todo done-when consistency | `tests/lint/test_todo_done_when_consistency.py` | - | - | - | - | - | X | X |
| 44 | Queue todo ids | `tests/lint/test_queue_todo_ids.py` | - | X | - | - | - | X | X |
| 45 | Ideas docs lint | `tests/lint/test_ideas_docs.py` | H | - | - | - | - | X | X |
| 46 | Idea lineage lint | `tests/lint/test_idea_lineage.py` | H | - | - | - | - | X | X |
| 47 | Winning ideas lint | `tests/lint/test_winning_ideas.py` | - | - | - | - | - | X | X |
| 48 | build_ideas_docs `--check` | `tools/docs/build_ideas_docs.py` | H | - | - | - | - | H | X |
| 49 | build_idea_lineage `--check` | `tools/docs/build_idea_lineage.py` | H | - | - | - | - | H | X |
| 50 | critical-path `--check` | `.ignore/scripts/critical-path.mjs` | - | - | - | - | - | X | X |
| 51 | Failure breakdown helpers | `tests/lint/test_failure_breakdown_helpers.py` | H | - | - | - | - | X | X |
| 52 | Placeholder guard and selftest | `tests/lint/test_no_placeholders.py` | - | - | - | - | - | X | X |
| 53 | Root hygiene | `tests/lint/test_root_hygiene.py` | - | - | - | - | - | X | X |
| 54 | Benchmark option agreement | `tests/lint/test_build_entry_points_agree.py` | - | - | - | - | - | X | X |
| 55 | CMake entry point allowlist | `tests/lint/test_cmake_entry_point_allowlist.py` | - | - | - | - | - | X | X |
| 56 | Audit citations | `tests/lint/test_audit_citations.py` | - | - | - | - | - | X | X |
| 57 | One quaternion | `tests/lint/test_one_quaternion.py` | - | - | - | - | - | X | X |
| 58 | Gizmo role comments | `tests/lint/test_gizmo_role_comments.py` | - | - | - | - | - | X | X |
| 59 | Render-only spatial use | `tests/lint/test_render_only_spatial_use.py` | - | - | - | - | - | X | X |
| 60 | No wall-clock budget outside perf | `tests/lint/test_no_wallclock_budget_outside_perf.py` | - | - | - | - | - | X | X |
| 61 | Overlay geometry | `tests/lint/test_overlay_geometry.py` | - | - | - | - | - | X | X |
| 62 | Demo helper duplication (+ selftest) | `tests/lint/test_demo_helper_duplication.py` | - | - | - | - | - | X | X |
| 63 | Examples real code path | `tests/lint/test_examples_real_code_path.py` | - | - | - | - | - | X | X |
| 64 | Examples manifest and determinism | `tests/lint/test_examples_manifest.py`, `test_manifest_determinism.py` | - | - | - | - | - | X | X |
| 65 | Dashboard launcher (WIN32) | `tests/lint/test_dashboard_launcher.py` | - | - | - | - | - | X | X |
| 66 | Datagen smoke guard | `tests/lint/datagen_smoke_guard.cmake` | - | - | - | - | - | X | X |
| 67 | Unit tests: idea's own folder | `playground/NN/tests` | X | - | X | - | - | H | - |
| 68 | Unit tests: `playground/_shared/tests` | early guards, gpu train | H | - | - | - | - | H | H |
| 69 | Unit tests: `tools/runq/tests` | lanes, record, audit | H | - | - | - | - | H | H |
| 70 | Unit tests: `tools/bench/tests` | measured runs, thermal, integrity C5 scoped | H | - | - | - | - | H | H |
| 71 | Unit tests: `tools/training/tests` | trainers, schemas, ONNX | H | - | - | - | - | H | X |
| 72 | Unit tests: `tools/gate_v2/tests`, `tools/pipeline/tests` | gate v2, pipeline | - | - | - | - | - | H | H |
| 73 | Unit tests: `tests/playground`, `tests/tools` | ideas 30, 32; tools | - | - | - | - | - | H | H |
| 74 | Viewer unit and server contract | CTest `viewer_unit` | - | - | - | - | - | X | X |
| 75 | Central CTest pass (`ctest -L lint`, Release, debug) | `.agents/parallel_prompt.md` Phase 5 | - | - | - | - | - | X | X |

Reading the matrix: row 13 is the same check as rows 14, 15 and 17 (the static set), shown once as a launcher step. Rows 21 and 22 are the full check, in two forms. A row marked H in BC is a check the rules expect a person to run before a commit but that is not registered in CTest (see O-11).

---

## 12. Required test set of a new idea (before it may be queued), with commands

| # | Test | Command | Pass | Stop if |
|---|---|---|---|---|
| 1 | Unit tests on small data | `tools\training\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider playground\NN_idea\tests` | exit 0 | any failure (queue's tests box repeats it) |
| 2 | Tool self-check | `build-variants\xNN\bin\<tool>.exe --mode selfcheck` (or the tool's own flag, from the tool's header comment) | exit 0 and the self-check ok word | any `FAILED` |
| 3 | Static integrity | `playground\check_integrity.bat NN --static` | every line OK; exit 0 | BROKEN (launcher, rule-9, or GateSpec) |
| 4 | Pins clean | `tools\training\.venv\Scripts\python.exe .ignore\context\tools\pin_config.py playground\NN_idea\configs\<cfg>.json --check` | "0 problems" | any `PROBLEM` |
| 5 | CPU-work scan clean | `tools\training\.venv\Scripts\python.exe tools\runq\lanes.py scratch\one.queue --plan --log scratch\plan.log` (queue file with the idea alone) | `CPU guard NN_...: no CPU network work`, or an exemption line | `WOULD BLOCK` |
| 6 | Estimate stage | `run_all.bat --quick` first (writes `quick_rates.json`); the full run's estimate stage then runs (`run_all.bat --list` shows it) | estimate within the config limit | `estimated over N min` |
| 7 | README card | `tools\training\.venv\Scripts\python.exe -B tools\docs\build_ideas_docs.py` then `... --check` | exit 0 | stale |
| 8 | Lineage | `tools\training\.venv\Scripts\python.exe -B tools\docs\build_idea_lineage.py` then `... --check` | exit 0 | stale |
| 9 | Declared gate | `run_all.bat --describe-gate` (declarations only, no stage runs) | gate and GateSpec printed | no GateSpec |

Note on row 5: `lanes.py --plan` prints `WOULD RUN` lines and runs nothing, and it reports the CPU guard before any box. The queue file must contain only the new idea. Keep the scratch file in a scratch folder.

Note on row 6: the estimate stage is part of the full run, so this row is checked by reading the flow's `--list` output and the quick run's rates, not by a separate command.

---

## 13. Test speed classes: parallel or one after another

Rule: a test that is deterministic and does not depend on speed may run in parallel. A test that trains, uses the GPU, times a draw, depends on the machine's load, starts a server, or builds CMake runs alone (memory rule: "Parallel only invariant tests"; `RUN_SERIAL` in CMake for the integrity self-test; `.agents/AGENTS.md`: "Only one thing runs during timing work").

| Class | Tests | Why | How to run |
|---|---|---|---|
| Parallel, speed-invariant (file or AST scans, pure logic) | `tests/lint/` scans: `test_no_cpu_network_work`, `test_playground_rule9`, `test_todo_tick_consistency`, `test_todo_mirror_consistency`, `test_todo_done_when_consistency`, `test_queue_todo_ids`, `test_audit_citations`, `test_one_quaternion`, `test_cmake_entry_point_allowlist`, `test_gizmo_role_comments`, `test_render_only_spatial_use`, `test_playground_binary_keys` (temp dirs), `test_integrity_relink_flagged` (temp dirs), `test_winning_ideas`, `test_ideas_docs`, `test_idea_lineage`, `test_root_hygiene`, `test_no_placeholders`, `test_build_entry_points_agree`, `test_no_wallclock_budget_outside_perf`, `test_overlay_geometry`, `test_demo_helper_duplication`, `test_examples_real_code_path`, `test_failure_breakdown_helpers`; `tools/runq/tests` (fake system, no subprocess); `playground/_shared/tests/test_early_guards.py` (numpy only); `tools/pipeline/tests`; `tests/tools` | deterministic; no GPU, no timing | one batch, `pytest -q` per folder, in any order |
| One after another, CPU-bound (torch on the CPU, larger fits) | `tools/training/tests` (torch), `tests/playground` (knn and onion solver), `tools/gate_v2/tests` (synthetic but large) | CPU load would slow other tests; keeps the machine cool | one folder at a time |
| One after another, GPU-bound | `playground/_shared/tests/test_gpu_train.py` (the GPU test, `NOSP_GPU_TESTS=1`), `playground/149.../tests` (tool self-check with GL, real-mesh round trip), `tools/bench/tests` where NVML and thermal readings are used | the card must be free; a GL context | alone, with no timed run active |
| One after another, timing-bound | `playground_integrity_selftest` and `_perf` (RUN_SERIAL; `perf` label; under 30 s budget), `tools/bench/tests/test_run_measured_*.py`, `test_thermal_guard.py` (readings) | load from other tests changes the time | alone (`RUN_SERIAL TRUE`) |
| One after another, machine-bound (server, CMake configures, git) | `dashboard_launcher` (starts a server), `examples_manifest_deterministic` (configures CMake twice, 600 s timeout), `root_hygiene_lint` (git), `datagen_smoke_guard` (builds data) | ports, build trees, git locks | alone |

Note: `tools/bench/tests` and `tools/training/tests` are not marked in their headers as GPU or timing; the class above is the reading of the file headers and the notes. Check a file's header before putting it in a parallel batch.

---

## 14. The closing checks in order, with commands

Source: `.ignore/todo/queue.md` section 6 (the closing checks, all passed on 2026-11-19 10:20: build_ideas_docs --check, build_idea_lineage --check, test_ideas_docs, test_idea_lineage, test_todo_tick_consistency, test_winning_ideas, critical-path --check; and the final plain-language report), plus the central pass (`.agents/parallel_prompt.md` Phase 5).

1. `tools\training\.venv\Scripts\python.exe -B tools\docs\build_ideas_docs.py --check`
   - Pass: `build_ideas_docs: N ideas, 0 file(s) stale`, exit 0.
   - Fail: `stale: <path>`, exit 1. Fix: regenerate (without `--check`), commit with the idea.
2. `tools\training\.venv\Scripts\python.exe -B tools\docs\build_idea_lineage.py --check`
   - Pass: `build_idea_lineage: up to date`, exit 0.
   - Fail: `build_idea_lineage: stale: <files>`, exit 1. Fix: regenerate, check the new node's parent in `lineage.json`.
3. `python -m pytest -q tests\lint\test_ideas_docs.py`
   - Pass: all subtests pass. Fail: the idea's catalog entry is incomplete or a link is dead.
4. `python -m pytest -q tests\lint\test_idea_lineage.py`
   - Pass: three tests pass. Fail: stale graph, missing node, or a parent that is not earlier.
5. `python -m pytest -q tests\lint\test_todo_tick_consistency.py`
   - Pass: no new violation and no stale baseline row. Fail: an entry ticked with open sub-tasks.
6. `python -m pytest -q tests\lint\test_winning_ideas.py`
   - Pass: 8 tests pass. Fail: a winner's copy changed, or the catalog and the folders disagree.
7. `node .ignore\scripts\critical-path.mjs --check .ignore\todo\todo.md`
   - Pass: exit 0. Fail: the generated block differs; `emit` and paste it between the markers.
8. Central build and lint, main session only, one at a time:
   - `cmake --preset release`, `cmake --build --preset release`
   - `ctest --test-dir build -C Release -L lint --output-on-failure`
   - Debug pass when guards or asserts changed: `cmake --preset debug`, `cmake --build --preset debug`, `ctest --test-dir build-variants/debug -j 8 -LE "gui|perf|pipeline" --output-on-failure`
   - Python pass for the training code: `tools\training\.venv\Scripts\python.exe -m pytest tools/training/tests/`
9. `final plain-language report` (queue.md section 6): a plain summary for the owner; no code check.

Before step 1, the queue's own lints (`test_queue_todo_ids.py`) and the integrity static check of every idea that changed (`check_integrity.bat NN --static`) are the usual companions; the lint is in CTest as `queue_todo_ids_lint`; the integrity check is by hand. Neither is in the queue.md closing list (open point O-12).

---

## 15. Notes on what was not verified

- No command in this chapter was run. Outputs in example 4 and example 5 are reconstructed from the code and say so.
- Test counts are `def test_` occurrences in each file, as the brief asked. The lint files with 0 are scripts with `main()`; their checks are inside `main` and not counted.
- The CTest registration list was read from `CMakeLists.txt` (about lines 2289-2630 and 2916). A configure with `NOSP_BUILD_TESTS` off registers none of them.
- Speed classes (section 13) come from file headers and the notes, not from timing.
- The worked example of a FAIL verdict (example 3) reads the verdict's head only; the gate text is long and was cut.

---

## 16. Test counts per lint file (exact, `def test_` occurrences)

| File | `def test_` | Registered in CTest |
|---|---:|:-:|
| `test_audit_citations.py` | 3 | yes |
| `test_build_entry_points_agree.py` | 7 | yes |
| `test_cmake_entry_point_allowlist.py` | 3 | yes |
| `test_dashboard_launcher.py` | 0 (script) | yes (WIN32) |
| `test_demo_helper_duplication.py` | 0 (script) | yes (plus selftest) |
| `test_examples_manifest.py` | 0 (script) | yes |
| `test_examples_real_code_path.py` | 0 (script) | yes |
| `test_failure_breakdown_helpers.py` | 37 | yes |
| `test_gizmo_role_comments.py` | 3 | yes |
| `test_idea_lineage.py` | 3 | yes |
| `test_ideas_docs.py` | 10 (unittest) | yes |
| `test_integrity_relink_flagged.py` | 1 | yes |
| `test_manifest_determinism.py` | 0 (script) | yes |
| `test_no_cpu_network_work.py` | 10 | yes |
| `test_no_placeholders.py` | 0 (script) | yes (plus selftest) |
| `test_no_wallclock_budget_outside_perf.py` | 4 | yes |
| `test_one_quaternion.py` | 2 | yes |
| `test_overlay_geometry.py` | 0 (script) | yes |
| `test_playground_binary_keys.py` | 2 | yes |
| `test_playground_integrity.py` | 1 | yes (plus perf) |
| `test_playground_rule9.py` | 1 | yes (plus selftest in its own main) |
| `test_queue_todo_ids.py` | 5 | yes |
| `test_render_only_spatial_use.py` | 2 | yes |
| `test_root_hygiene.py` | 0 (script) | yes |
| `test_todo_done_when_consistency.py` | 3 | yes |
| `test_todo_mirror_consistency.py` | 3 | yes |
| `test_todo_tick_consistency.py` | 3 | yes |
| `test_winning_ideas.py` | 8 (unittest) | yes |
| **Total in `tests/lint/*.py`** | **111** | all 29 files are registered in CTest (the 0-count ones are scripts with `main()`) |

Other counts used in this chapter: `playground/149_gpu_resident_visibility/tests/test_gpu_resident_visibility.py` 34; `playground/_shared/tests/test_early_guards.py` 16; `playground/_shared/tests/test_gpu_train.py` 15; `tools/runq/tests/test_lanes.py` 52; `tools/runq/tests/test_record_verdict.py` 21; `tools/runq/tests/test_failure_audit.py` 7.

Note on the total: 111 is the sum of the `def test_` column in this table.

---

## 17. Glossary of terms used in this chapter

- **Box**: one step of the queue for one idea (build, pins, tests, untimed, quick, full, record). Source: `tools/runq/lanes.py` `Box`.
- **Lane A**: the measured window; one idea at a time; timed runs only. **Lane B**: everything else, CPU only, run while lane A cools.
- **Declared CPU path**: a `cpu_network_work` entry in a config, with a reason, confirmed by the owner.
- **Exemption**: the same as a declared CPU path, for the CPU lint.
- **Baseline**: a file of old hits that a ratchet lint accepts; it may only shrink.
- **Pin**: a sha256 stored in a config next to the file it hashes; `pin_config.py` fills and checks it.
- **Provenance**: the record inside `verdict.json` of the code, binaries and stages the verdict came from.
- **Static set**: the integrity checks run before every flow: C1, C2, C4.
- **Owner override**: an explicit option that lets the owner's decision pass a guard for one run or one graduation, logged with the reason.

## Review notes by the main session (2026-11-18)

- `tests/lint/test_playground_integrity.py::test_integrity_selftests` FAILS today (seen on 2026-11-18): 6 cases,
  ideas 02 to 07: "a full PASS/FAIL on disk is trusted" reports BROKEN, `verdict-is-legitimate: shared_sha256
  differs from today's code: the verdict came from older code`. It is an old state, not caused by the work of
  that day, and it is not among the closing checks. It takes about 4 minutes to run. Superseded on 2026-11-19: the `KNOWN_OLD_RECORDS` allowance covers these six folders (O-10).
- The quick-run pass of 2026-11-18 added two guard lessons: a tool must pin to a core inside the process's
  allowed set (the queue restricts runs to two cores), and a GPU tool must export the two discrete-GPU hints or
  Windows may give it the integrated GPU; a flow's renderer check catches the second, nothing catches the first
  before the run.
