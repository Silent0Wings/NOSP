# Chapter 3: How one run works, from the queue to the verdict files

Status of this chapter: written from the files in the repository as they stood on 2026-11-18. Every statement names its
source as `path`, `path:line` or `path (function)`. Lines of log output and records are copied from the files. Where a
path contained the user's Windows account name, the account part is replaced by `<repo>` or left out. The run queue
(`tools/runq/lanes.py`) was still active when this chapter was first written on 2026-11-18, so nothing here was run, built or timed. The queue reached its last line (`DONE`, 2026-11-19 08:13:57) and is now at rest. On 2026-11-19 every line citation was checked again against the files (`lanes.py` now has 1 082 lines, and many of its line numbers had moved).

---

## 1. Purpose

A run is the full measured work for one playground idea: its build, its tests, its untimed stages, its timed stages
and its verdict. This chapter explains how a run goes from a line in the queue file to a `verdict.json` and a hardware
record on disk. It covers the two lanes of the queue, the wait before a timed window (cooldown, AC power, quiet
machine), the measured wrapper (`tools/bench/run_measured.py`), the shared flow engine (`playground/_shared/pipeline.py`),
the record, audit and graduation steps after a full run, and the files each step leaves behind. The other chapters of this handbook
cover what the ideas measure; this one covers how the machine is run.

---

## 2. The map

### 2.1 The queue as one process (flowchart)

The queue is one Python process. Lane A and lane B are not two threads or two processes. They are two kinds of work
that the same loop interleaves (`tools/runq/lanes.py` module docstring; `Lanes.run`, line 969). Nothing in
`lanes.py` starts a thread (checked: no `threading` import in `tools/runq/lanes.py`).

```mermaid
flowchart TD
  A["Operator starts tools/runq/lanes.py with a queue file"] --> B{"NOSP_ALLOW_CPU_TRAIN set and not 0?"}
  B -->|yes| R2["REFUSED line in lanes.log, exit 2"]
  B -->|no| C["parse_queue: one idea per line, flags, duplicates"]
  C -->|"ValueError"| R3["lanes: message on stdout, exit 2, nothing logged"]
  C --> D["RUN n idea(s) line, then the folder check"]
  D --> E{"playground/IDEA is a folder?"}
  E -->|no| BL1["BLOCKED: no such playground folder"]
  E -->|yes| F["cpu_guard: scanner loaded by path, hits against exemptions"]
  F -->|"hit with no exemption"| BL2["BLOCKED: CPU network work, no box of the idea starts"]
  F -->|"clean or exempted"| G["Per idea, in queue order: drain lane B boxes"]
  G --> H{"idea blocked?"}
  H -->|yes| G2["SKIP A lines for its lane-A boxes"]
  H -->|no| I["Per lane-A box: skip rule, cooldown, lane B meanwhile, AC, quiet, window"]
  I --> J["TIMED_RUN.lock, WINDOW START, START A, run_measured.bat, END A, WINDOW END, lock freed"]
  J --> HW1["hardware_check: HARDWARE VALID, or an INVALID flag; nothing blocked"] --> K{"full box?"}
  K -->|yes| L["record draft (dry run), failure audit, pause if needed, graduate check after a PASS"]
  K -->|no| M{"quick box blocked?"}
  M -->|yes| N["failure audit, pause if needed"]
  M -->|no| I
  L --> I
  N --> I
  G2 --> Z["Leftover lane-B boxes of unblocked ideas, SUMMARY lines, DONE"]
  I --> Z
  Z --> Q1{"any idea blocked?"}
  Q1 -->|yes| EX1["queue exit 1"]
  Q1 -->|no| EX0["queue exit 0"]
```

### 2.2 One idea, the boxes in order (flowchart)

A box is one command or one in-process check (`Box`, `tools/runq/lanes.py` line 271). The order below is the order in
`Lanes.run` (line 969) and `boxes_for` (line 327).

```mermaid
flowchart TD
  S0["Idea in the queue, not blocked"] --> B1["Lane B: build box (only if cpp/build_tool.bat exists and skip rule says build)"]
  B1 --> B2["Lane B: pins box (in process, pin_config rules)"]
  B2 --> B3{"pins clean?"}
  B3 -->|no| BLK["BLOCKED, every lane-A box of the idea is skipped"]
  B3 -->|yes| B4["Lane B: tests box (pytest, skipped when the test hash is unchanged)"]
  B4 --> B5{"tests passed?"}
  B5 -->|no| BLK
  B5 -->|yes| B6["Lane B: untimed boxes (run_flow.py --only STAGE), only with --untimed"]
  B6 --> A1{"quick box: code hash equal to last quick run?"}
  A1 -->|yes| SK["SKIP A line, no cooldown"]
  A1 -->|no| C1["Cooldown loop: GPU below 47 C, or 50 min since the last window, lane B boxes in between"]
  C1 --> C2["drain lane B of this idea"]
  C2 --> C3["wait_ac: wait while on battery"]
  C3 --> C4["quiet check: watch_quiet_gpu.ps1, up to 4 tries of up to 15 min"]
  C4 --> W1["WINDOW START and START A (lane A box)"]
  W1 --> W2["run_measured.bat: preflight, load sampling, thermal env, pin, cmd /c call run_all.bat"]
  W2 --> W3["run_all.bat: env.bat, check_integrity --static, run_flow.py"]
  W3 --> W4["Flow: stages, verdict.json, state.json, exit code"]
  W4 --> W5["END A line, WINDOW END line, lock freed, hardware check, last_heavy_end set"]
  W5 --> P1{"box kind"}
  P1 -->|quick| P2{"exit 0, 3 or 4?"}
  P2 -->|yes| P3["quick hash stored, full box goes next"]
  P2 -->|no| P4["idea blocked, full skipped, failure audit"]
  P1 -->|full| F1["record draft if verdict.json exists, failure audit, pause if needed, graduate check after a PASS"]
```

### 2.3 Who calls whom (sequence)

```mermaid
sequenceDiagram
  participant OP as Operator
  participant Q as lanes.py one process
  participant BX as lane B box
  participant QW as watch_quiet_gpu.ps1
  participant RM as run_measured.bat
  participant RP as run_measured.py
  participant RA as run_all.bat of the idea
  participant IG as check_integrity.bat static
  participant FL as run_flow.py pipeline
  participant FA as failure_audit.py
  participant RV as record_verdict.py dry run
  OP->>Q: lanes.py queue file, optional flags
  Q->>Q: environment refusal, parse, folder check, CPU guard
  loop each idea in queue order
    Q->>BX: build, pins, tests at below normal priority
    Q->>Q: cooldown loop, nvidia-smi every poll interval, lane B between checks
    Q->>Q: wait_ac while on battery
    Q->>QW: up to 4 tries, each up to 15 min
    Q->>RM: idea and optional --quick, with NOSP_WAIT variables
    RM->>RP: --playground idea args
    RP->>RP: preflight, load sampler thread, GPU reader, thermal env, pin
    RP->>RA: cmd /c call run_all.bat
    RA->>IG: --static --write-verdict
    RA->>FL: run_flow.py with the mode
    FL-->>RA: exit code, verdict.json, state.json
    RA-->>RP: exit code
    RP-->>RM: exit code, hardware_run files
    RM-->>Q: exit code
    opt full box
      Q->>RV: --dry-run draft into state records folder
      Q->>FA: write failure_audit files
      opt needs agent audit
        Q->>Q: AUDIT PAUSE until AUDIT_PENDING.json is deleted
      end
    end
  end
```

### 2.4 Stage state inside a flow (state diagram)

```mermaid
stateDiagram-v2
  [*] --> NoRecord
  NoRecord --> Ran: stage runs
  Ran --> Recorded: outputs and hashes written to state.json
  Recorded --> Resumed: same code, or scoped, or cosmetic override
  Recorded --> Dropped: code hash changed and resume hash changed
  Recorded --> Dropped: a recorded binary or dataset changed
  Recorded --> Dropped: parameters, dataset or stage list changed
  Dropped --> Ran: the stage runs again
  Resumed --> Recorded: state.json rewritten on the next run
```

### 2.5 Exit code routing (flowchart)

```mermaid
flowchart LR
  X0["Flow exit 0 PASS"] --> Q0["quick: OK, hash stored. full: nothing blocked"]
  X3["Flow exit 3 INCOMPLETE"] --> Q3["quick: OK, hash stored. full: nothing blocked, audit pauses"]
  X4["Flow exit 4 FAIL"] --> Q4["quick: OK, hash stored. full: nothing blocked, audit pauses"]
  X1["Flow exit 1 ERROR"] --> Q1["quick: idea blocked, full skipped. full: audit pauses, queue goes on"]
  X2["Exit 2 environment missing"] --> Q2["quick: idea blocked. full: audit reads the report, queue goes on"]
```

---

## 3. Step by step

Each step names who acts, the exact command or file, the inputs, the outputs, the usual duration (from the files when
the files say so) and what goes wrong.

### Phase 0: the operator starts the queue

**Who:** the main session (the operator). **Command:** the queue file is a plain text file, one idea per line. The
queue is started with `python tools/runq/lanes.py <queue file> [options]` (module docstring of `tools/runq/lanes.py`).
The owner's session notes give the launch used for the measured runs of 2026-11-17: `--measured-args "--thermal-guard --pin-cores 4,5"`
(`.ignore/context/goal_2026-11-17.md`, line 15). The record of idea 124 shows the effect: `thermal.guard` on with limits
78 and 47, and `child_affinity_mask` `0x30`, which is cores 4 and 5 (see section 9.4).

**Inputs:** queue file; `tools/training/.venv/Scripts/python.exe` (the queue's Python, `VENV_PY`, `tools/runq/lanes.py` line 71).

**Outputs:** `tools/runq/state/lanes.log` (appended), `tools/runq/state/hashes.json`, `tools/runq/state/boxes/`,
`tools/runq/state/records/`, possibly `tools/runq/state/AUDIT_PENDING.json`. Full list in section 5.2.

**Duration:** the queue runs for hours. In the current log, a full run took a median of about 1 900 s, a quick run a
median of about 38 s (section 5.8).

**What can go wrong:** see section 10 for the common mistakes and section 10.1 for stopping a run.

### Phase 1: queue start (`Lanes.run`, `tools/runq/lanes.py` line 969)

1. **Environment refusal.** `env_refusal()` (line 416) reads `NOSP_ALLOW_CPU_TRAIN` from the queue's own environment.
   If it is set, is not empty and is not `0`, the queue logs a `REFUSED:` line and returns 2 (lines 970-973). This is
   an owner rule: no CPU training and no CPU network inference (`playground/PLAYGROUND_RULES.md` section 14).
2. **Log the start.** `RUN n idea(s): <ideas>` (or `PLAN` with `--plan`) (line 974).
3. **Folder check.** Each idea must be a folder `playground/<idea>/` (line 976). A missing folder adds the idea to
   `blocked` and logs `BLOCKED <idea>: no such playground folder`.
4. **CPU guard** (`Lanes.cpu_guard`, line 848). It loads the lint scanner `tests/lint/test_no_cpu_network_work.py`
   by path (`load_cpu_scanner`, line 427). For every idea it asks `cpu_hits` (line 830) for CPU network hits in the
   idea folder, split into open hits and exempted hits. An exemption is a `cpu_network_work` entry in one of the idea's
   `configs/*.json` files (the rule of the lint's docstring, `tests/lint/test_no_cpu_network_work.py` lines 1-25).
   * no hits: `CPU guard <idea>: no CPU network work`;
   * exempted hits: one `CPU EXEMPT <idea>: <file>: <name> exempted: configs/<file>: <why>` line per hit;
   * open hits and no override: `BLOCKED <idea>: CPU network work: <file>: <name>` (at most 10 lines, then
     `... and N more`), then `BLOCKED <idea>: none of its boxes start ...`. The idea goes into `blocked`.
   * `--allow-cpu-network IDEA` (repeatable) turns the open hits into `OWNER OVERRIDE` lines and lets the idea through.
   * A missing or broken scanner blocks every idea (`CPU network scanner unusable`). No override reaches that case.
   * In `--plan` mode the same lines say `WOULD BLOCK`.
5. **Build the box lists.** `boxes_for` (line 327) creates, per idea, the lane-B list (build, pins, tests, untimed)
   and the lane-A list (quick, full). Queue flags change the lists (section 4.2).

### Phase 2: lane B, the CPU work of an idea (`Lanes.drain_b`, `pending_b`, `run_box`)

Lane B is every box except the measured window. It runs CPU work only, at below-normal priority (Windows), and it runs
in the time a lane-A cooldown would otherwise waste.

| Box | Command (exact) | Skip rule (no run when it holds) | Fails when | Source |
|---|---|---|---|---|
| build | `cmd /c playground/<idea>/cpp/build_tool.bat` | no `cpp/build_tool.bat`; or every config that names a `tool` has a file whose sha256 equals its `tool_sha256` pin | exit code not 0 | `build_skip_reason` line 217; `boxes_for` line 333 |
| pins | in process: `pin_problems` on every `configs/*.json` (rules of `.ignore/context/tools/pin_config.py`) | never skipped | any pin empty, stale or missing (the `no rule` cases are not counted) | `check_pins` line 633; `pin_problems` line 253 |
| tests | `python -m pytest -q -p no:cacheprovider playground/<idea>/tests` with `PYTHONDONTWRITEBYTECODE=1` | no `tests/` folder; or the hash of `scripts/`, `tests/`, `configs/` equals the hash of the last passing pass | exit code not 0 | `tests_hash` line 204; `boxes_for` line 336 |
| untimed | `python playground/<idea>/scripts/run_flow.py --only <stage>` with `NOSP_ORT_THREADS=3` | never (it only runs when the queue line names it) | exit code not 0: the later untimed boxes of that idea are dropped | `boxes_for` line 339; `after` line 650 |

The pins box has no subprocess. Its log lines are `START B <idea> pins` and `END B <idea> pins exit=0 seconds=0`.

**When lane B runs (`Lanes.cooldown`, `pending_b`).** Lane B runs in three places: before the lane-A boxes of its own
idea (`drain_b`, lines 983 and 995), during a lane-A cooldown, one box at a time between temperature checks (lines 740-743),
and as leftovers at the end of the queue (lines 1023-1025). A lane-B box
that is running when the cooldown ends finishes first, then the quiet check starts (module docstring, lines 11-12).
`pending_b` (line 671) takes the next box of the queue's first unblocked idea, or, in the first `heavy_slot_s`
(10 min) after a lane-A window, the first heavy box (build or untimed) of any idea (`prefer_heavy`, line 682).

**Priority and build threads.** Every lane-B process starts with the flag `BELOW_NORMAL_PRIORITY_CLASS` (`0x00004000`)
on Windows (`popen_flags`, line 353). A build that starts while lane A is cooling also gets
`CMAKE_BUILD_PARALLEL_LEVEL=2` (`env_for`, line 573; `--cooling-build-jobs`). The log shows both facts on the start line,
for example:

```
2026-11-16T22:23:37 START B 132_bucket_answer_table build (below-normal priority, CMAKE_BUILD_PARALLEL_LEVEL=2 (lane A cooling), heavy, right after a lane-A run)
```

(`tools/runq/state/lanes.log`, line 198.)

### Phase 3: lane A, the measured window of one box (`Lanes.run`, lines 980-1021; steps 1 to 8 below, sub-sections 3.4 to 3.9 after them)

For each queued idea, for each lane-A box (quick first, then full):

1. **Skip rule.** `skip_reason` (line 558). A quick box is skipped when its code hash equals the hash of the last quick
   run that exited 0, 3 or 4 (`code_hash`, line 208; `OK_QUICK_EXITS`, line 84). `--force-quick` turns this off. The line
   `SKIP A <idea> quick: code hash equals the last quick run's` is logged, no cooldown runs.
2. **Cooldown** (`Lanes.cooldown`, line 696). See section 3.4.
3. **Lane B of this idea** (`drain_b`). Normally nothing is left. A pending build, pins or tests box of the same idea
   runs here before lane A can start.
4. **AC power** (`Lanes.wait_ac`, line 751). While `Win32_Battery` `BatteryStatus` is 1 (`System.on_ac`, line 462, treats
   only 1 as on battery), the queue logs `WAIT battery: on battery for N s; a timed run starts only on AC` every 10 min
   and polls every 30 s. `None` (no battery reading) counts as AC. (`tools/bench/preflight.py` line 65, `ON_BATTERY`,
   lists 1, 4 and 5 for the P3 check; the queue's wait uses 1 alone.)
5. **Quiet check** (`Lanes.quiet`, line 767). See section 3.5.
6. **Window.** The queue clears `cool_clock`, logs `WINDOW START <idea> <box> (NOSP_WAIT_COOLDOWN_S=N NOSP_WAIT_QUIET_S=N)`,
   calls `run_box(a, waits=(cool, quiet))` (line 1010). `run_box` logs `START A <idea> <box>`, runs the command through
   `System.run` (heartbeat and stall lines, section 3.6) and logs `END A <idea> <box> exit=N seconds=N`. Then
   `WINDOW END <idea> <box>`. The whole window runs inside `Lanes.timed_window` (line 891): the lock file `tools/runq/state/TIMED_RUN.lock` is taken before `START A` and removed in a `finally`, also after an error (section 3.10). Then `Lanes.hardware_check` (line 916) reads the record of the run (section 3.10).
7. **After the window** (lines 1012-1019). `last_heavy_end` and `cool_clock` are set to now (lane A starts cooling).
   * after a full box: `record(idea)` (the record draft, section 3.7), then `audit_gate(idea, "full")` (section 3.8), then `graduate_check(idea)` (section 3.10);
   * after a quick box that blocked the idea: `audit_gate(idea, "quick")`.
8. **Routing of the exit code** (`Lanes.after`, line 650). Section 6.4 has the table.

### 3.4 The cooldown loop

`Lanes.cooldown` (line 696) waits until the GPU is cool enough to start a timed window. The owner's rule is the
temperature limit: below 47 C (`Config.temp_limit`, `--temp-limit 47`).

* The first run of the queue has a cooldown too (`first_cooldown`, default on; `--no-first-cooldown` turns it off, line 698).
* The cooldown ends at the first of three things (lines 729-739):
  1. the GPU temperature below `temp_limit` (`WAIT cooldown_s=N (GPU 36 C below 47 C)`);
  2. the stable-temperature start, only with `--stable-start` (off by default): below `--stable-max-c` 50 C and a
     least-squares slope within 0.1 C per minute over 5 min (`temp_slope`, line 362);
  3. the deadline: `last_heavy_end + cooldown_max_s` (`--cooldown-max-min 50`), logged as `WAIT cooldown_s=N (max time)`.
* The GPU temperature comes from `System.gpu_temp` (line 447): `nvidia-smi --query-gpu=name,temperature.gpu`, the row of
  `RTX 3080` first. `None` when `nvidia-smi` fails. A `None` reading never ends the cooldown by temperature.
* Each loop logs `cooldown check: GPU <C> C, <min> min left` (plus `, slope` with `--stable-start`).
* Between checks the loop runs one pending lane-B box if there is one (`pending_b(prefer_heavy=in_heavy_slot())`),
  otherwise it sleeps `min(poll_s, time left)`. `poll_s` is 60 s (`--poll-s 60`).
* `in_heavy_slot` (line 587) is true for `heavy_slot_s` (10 min) after the last window ended. In that time build and
  untimed boxes go first.

### 3.5 The quiet check

`Lanes.quiet` (line 767) runs `watch_quiet_gpu.ps1` up to `quiet_tries` = 4 times (`Config`, line 297). Each try is one
call of `System.quiet_wait` (line 473):

```
powershell.exe -NoProfile -ExecutionPolicy Bypass -File <repo>/.ignore/context/tools/watch_quiet_gpu.ps1 -Need 6 -Threshold 1.5 -LimitMinutes 15
```

The watcher (`.ignore/context/tools/watch_quiet_gpu.ps1`, lines 4 and 15-36) samples every 30 s. A sample is quiet when all of these hold:

| Test | Limit | Source |
|---|---|---|
| busy cores, from the CPU-time change of all processes over 30 s | below 1.5 cores (`-Threshold 1.5`) | `watch_quiet_gpu.ps1` line 22-27, 32 |
| RTX 3080 utilisation from `nvidia-smi` | below 5 % (`$GpuMax` default) | line 31 |
| processes named `cl`, `link`, `ninja`, `cmake`, `ctest` or starting with `nosp_` | none | line 29 |

`-Need 6` quiet samples in a row end the watcher with `QUIET after <s>s` and exit 0. The watcher exits 3 with
`LIMIT reached without a quiet window` after `-LimitMinutes 15`. A missing `nvidia-smi` counts as not quiet.

The queue logs each try (`quiet watcher try i`) and the watcher's last line (`quiet watcher exit <code>: <text>`). When a
try succeeds the queue logs `WAIT quiet_s=N (quiet)`. When all four tries fail it logs
`WAIT quiet_s=N (NOQUIET: limit reached 4 times; running anyway)` and starts the window anyway (lines 779-780). The
window is then judged by the load samples only (section 6.3).

Duration in the current log: 53 successful quiet checks. The shortest took 181 s and the longest 546 s
(`QUIET after 546s`); the window's `WAIT quiet_s` value is the same time, rounded (`WAIT quiet_s=547` for the longest).
No `NOQUIET` line is in the log.

### 3.6 The heartbeat and stall lines of a box

`System.run` (line 480) starts the box with `subprocess.Popen`, stdout and stderr both appended to
`tools/runq/state/boxes/<idea>__<box>.txt`, and the creation flags of `popen_flags`. It polls every 5 s. Every
`heartbeat_s` (300 s) it logs `HEARTBEAT <lane> <idea> <box> elapsed N s, output N bytes`. When the output file has not
grown for `stall_s` (1 800 s) it logs `STALL? <lane> <idea> <box>: no new output for N s` and resets its clock, so the
warning repeats every 30 min while the output stays the same. A STALL line does not stop the box. On Ctrl+C the box's
whole process tree is killed with `taskkill /T /F` and the queue re-raises the interrupt (lines 502-504).

### 3.7 The record draft after a full run (`Lanes.record`, line 783)

1. If `playground/_output/<idea>/full/verdict.json` does not exist, the queue logs `RECORD <idea>: no full/verdict.json,
   nothing to draft` and stops here.
2. Otherwise it runs `python tools/runq/record_verdict.py <idea> --dry-run` (captured, UTF-8) and writes its output to
   `tools/runq/state/records/<idea>.txt`.
3. It logs `RECORD <idea>: record_verdict.py --dry-run exit N, draft in <path> (the main session applies it without
   --dry-run and commits)`.

The draft is never applied by the queue. `record_verdict.py` writes six bookkeeping entries in the normal case
(`.ignore/owner_decisions.md`, `doc/ideas/catalog.json`, `.ignore/todo/todo.md`, the idea's plan, two handoff tables),
but only without `--dry-run`. The queue uses `--dry-run` only (line 784). The draft shows each target as `[would add]`
and then the text (section 9.7).

### 3.8 The failure audit and the audit pause (`Lanes.audit_gate`, line 799)

1. **Report.** `failure_audit.write_audit(idea, mode, repo)` (`tools/runq/failure_audit.py`, `write_audit`) reads
   `verdict.json` and `state.json` of the run, and `breakdown.json` when the run folder holds one (`breakdown_of`, line 172), and writes `failure_audit.json` and `failure_audit.md` next to them.
   If the verdict file cannot be read the queue logs `AUDIT <idea> <mode>: no report (<error>)` and returns.
2. **Log.** `AUDIT <idea> <mode>: <verdict>, <N> flag(s), first guess <causes or ->, needs_agent_audit=<True|False>`.
3. **Decision.** `needs_agent_audit` is true when the verdict is `FAIL`, `INCOMPLETE`, `BLOCKED`, `ERROR` or `UNKNOWN`,
   or when any flag exists (`audit()` in `tools/runq/failure_audit.py`). Lane A pauses only when this is true and
   `--no-audit-pause` is not given (`audit_pause`, line 316).
4. **Pause.** The queue writes `tools/runq/state/AUDIT_PENDING.json` with the keys `idea`, `mode`, `verdict`, `flags`
   (a count), `since` (local time), logs `AUDIT PAUSE <idea> <mode>: lane A waits for the agent audit; delete <path> to
   resume`, and loops. Every 30 s it checks whether the file still exists. Every 600 s it logs `AUDIT WAIT <idea>: N s`.
5. **Resume.** When the file is gone the queue logs `AUDIT RESUME <idea> after N s` and sets `cool_clock` to now, so the
   next window cools from there.

Two facts about the pause that the code shows (`audit_gate`, lines 820-827): the wait is a plain sleep inside the one
queue process, so no lane-B box runs while the queue is paused. And nothing reads `AUDIT_PENDING.json` when the queue
starts (checked: only `audit_gate` reads or writes it). A pending file left by a stopped queue does not pause a new one
until a new audit writes it again.

The read-only agent audit that the owner asked for is described in `.ignore/implementation/failure_audit_flow.md`
(sections 2 and 3). The main session writes the cause and the decision and then deletes the file.

### 3.9 The queue end

`Lanes.run` runs the leftover lane-B boxes of unblocked ideas (lines 1023-1025), logs one `SUMMARY blocked <idea>: <why>`
line per blocked idea, one `SUMMARY hardware INVALID` line per INVALID record, logs `DONE` and returns 1 when any idea is blocked, else 0 (lines 1026-1031).

---

### 3.10 The timed-run lock, the hardware check and the graduation check

These three steps were added to the queue on 2026-11-18 (the owner's measured-window guards; `tools/runq/lanes.py` module docstring, lines 38-44).

1. **Timed-run lock** (`Lanes.timed_window`, `tools/runq/lanes.py` lines 891-914; `tools/runq/timed_lock.py`). The queue takes
   `tools/runq/state/TIMED_RUN.lock` for the window and removes it in a `finally`, so an error or a Ctrl+C also removes it. A live
   lock of another process is waited for: the queue logs `WAIT timed lock held by ...` once and checks again every 30 s. A lock
   whose process is gone is replaced and logged as `TIMED LOCK stale lock ignored (pid N is not alive): <idea> <mode>`. The main
   session checks the lock with `timed_lock.py --check` before a commit, a worker launch or a file change.
2. **Hardware check** (`Lanes.hardware_check`, lines 916-940; `hardware_record`, line 384). After each window the queue reads
   `playground/_output/<idea>/<mode>/hardware_run.json`. A record that started at most 60 s before the window, or later, counts. A
   VALID record logs `HARDWARE VALID <idea> <mode>`. An INVALID record logs `HARDWARE INVALID <idea> <mode>: <status>`, writes
   `tools/runq/state/flags/<idea>__<mode>.HARDWARE_INVALID`, and adds a `SUMMARY hardware INVALID` line at the end of the queue.
   A full run with an INVALID record also logs `NOT CLEAN`. Any other status (for example `PREFLIGHT FAIL ..., ran anyway`) logs
   `HARDWARE NOT VALID`. Nothing is deleted, re-run or blocked by this step. A later VALID record of the same mode removes the flag.
3. **Graduation check** (`Lanes.graduate_check`, lines 942-966). After a full run whose `verdict.json` says `PASS`, the queue runs
   `tools/runq/graduate_if_clean.py <idea>`. The script applies the graduation only with `--apply`, which the queue passes only
   under `--auto-graduate`. Exit 0 logs `GRADUATE CHECK <idea>: clean (not applied)`. Exit 4 logs `not clean: <reasons>`. Any other
   exit logs `could not run`. `--plan` logs `WOULD CHECK graduation` instead. The owner's rule for a clean PASS is rule 11 of
   `playground/PLAYGROUND_RULES.md`.

### Phase 4: the measured wrapper, `playground/run_measured.bat` and `tools/bench/run_measured.py`

Lane A never calls `run_all.bat` directly. It calls `cmd /c playground\run_measured.bat <idea> [--quick]` (`boxes_for`, lines 342-349).

**4.1 The batch file** (`playground/run_measured.bat`, 33 lines):

1. `call "%~dp0_shared\env.bat"`; exit with its code if it failed (env missing, exit 2, see section 5.4).
2. `NOSP_IDEA` is the idea folder (relative to the current directory, or under `playground/`).
3. `NOSP_ENFORCE=--enforce` only when the variable `NOSP_MEASURED_ENFORCE` is `1` (gate instead of record).
4. All arguments after the idea are collected in `NOSP_ARGS`.
5. `"%NOSP_PY%" "%NOSP_ROOT%\tools\bench\run_measured.py" %NOSP_ENFORCE% %NOSP_MEASURED_ARGS% --playground "%NOSP_IDEA%" %NOSP_ARGS%`
   and `exit /b %errorlevel%`. `NOSP_MEASURED_ARGS` carries the queue's `--measured-args` (lanes line 345).

**4.2 The wrapper's sequence** (`main`, `tools/bench/run_measured.py` line 592):

| Step | What happens | Source |
|---|---|---|
| a | `--playground` maps the idea to `playground/_output/<idea>/<quick or full>/` and to the command `cmd /c call <idea>/run_all.bat <args>`. `--quick` in the arguments selects quick. | `playground_target`, line 107 |
| b | Record-only is the default for playground runs (`record_only = not args.enforce`, line 652). | line 652 |
| c | Stale marker files and `hardware_run.thermal.jsonl` of this mode are deleted (`PREFLIGHT_FAILED`, `LOAD_INVALID`, `LAUNCH_FAILED`, `thermal.jsonl`). The `hardware_run.json` and `.md` are not deleted; they are replaced at the end. | lines 685-690 |
| d | Preflight: `preflight.collect()` (machine facts through PowerShell) and `preflight.run_checks` (checks P1 to P4, P6). The check list is in section 5.6. Takes about 8 s on the 124 run (`wallclock.preflight`). | lines 698-706 |
| e | A preflight FAIL writes `hardware_run.PREFLIGHT_FAILED`. In record-only mode the run goes on anyway, and the status says `PREFLIGHT FAIL (<checks>), ran anyway`. Only with `--enforce` the command is not started (exit 4, status `NOT RUN`). | lines 716-725 |
| f | The load monitor starts: `preflight.LoadMonitor` with the wrapper's own PID excluded and `--sample-interval` 120 s (default). It takes a sample every 120 s in a thread and one more at the end. | lines 726-745; `LoadMonitor` in `tools/bench/preflight.py` line 199 |
| g | With `--no-gpu-samples` off (the default), every sample also reads the GPU. `GpuReader` tries NVML first (`nvml.dll`, loaded once), then `nvidia-smi` for that reading and after any NVML failure. | lines 729-730; `GpuReader` line 253 |
| h | With `--thermal-guard`, the child's environment gets the thermal variables (section 4.3). | line 733; `thermal_env` line 175 |
| i | With `--pin-cores LIST`, the command runs in a job object with that affinity and HIGH priority; the wrapper moves to the other cores (`launch_pinned`, line 413). If the job priority cannot be set (WinError 1314), only the launched process gets HIGH. | lines 735-751 |
| j | The command runs: `subprocess.call(command, env=env)` (line 747). Its exit code is `rc`. A launch failure sets `launch_error`. | lines 745-753 |
| k | NVIDIA state is read right after the command exits, before the end sample (`nv_after`, line 757). Then `monitor.stop()` (line 758). | lines 757-758 |
| l | Thermal pauses are read from the pause log (`thermal.read_log`), and the counted samples are the samples that do not overlap a pause (`mark_samples`, line 160). | lines 763-764 |
| m | The foreign-load check decides the status (section 6.3). It writes `hardware_run.LOAD_INVALID` when the run is invalid. | lines 779-793 |
| n | The record is written: `hardware_run.md` and `hardware_run.json` (`_write_timed`, line 584), then the wrapper's own write time is added to the JSON. | line 795 |
| o | The wrapper returns: the command's exit code, or 6 (only in enforce mode with an invalid run), 3 (launch failure), 4 (only with enforce and a preflight FAIL). | lines 722, 788, 791-793 |

**4.3 The thermal guard** (`--thermal-guard`, `tools/bench/run_measured.py` lines 53-57 and 175-181; `playground/_shared/thermal.py`).
When it is on, the flow pauses between stages and between meshes while the GPU is at or above the limit or reports
thermal slowdown (`Guard.hot`, `thermal.py` line 160). It resumes below the resume temperature. A pause only happens
between stages or meshes, never inside a timed block (`thermal.py` module docstring, lines 24-25). The constants are in section 5.7.

**4.4 Core pinning** (`--pin-cores LIST`, Windows only). The list is parsed by `parse_cores` (`run_measured.py` line 310):
ranges like `4-5` are allowed, the list may not be empty, may not name a core outside `0..cpu_count-1`, and must leave at
least one core for the wrapper. The affinity mask is the sum of `1 << core`. The record keeps `child_affinity_mask`,
`child_priority`, `wrapper_affinity_mask` and `wrapper_affinity_before` in its `pin` block.

**4.5 Foreign-load sampling.** Foreign load is the CPU load of every process outside the wrapper's own process tree
(`tools/bench/preflight.py` module docstring, P4; `LoadMonitor`, line 199). Each sample lists the top three foreign
processes by share of one core (`_top`, line 257). The sampler is PowerShell by default (`--sampler powershell`, about
2.5 s of one core per sample, `LoadMonitor` docstring) or `tools/bench/load_sampler.py` with `--sampler ctypes`
(`run_measured.py` lines 606-607, 689-692). Each sample's own wall time is recorded as `sample_s`; the first sample of the
124 record took 3.659 s.

**4.6 The hardware record files.** Section 5.5 lists every field of `hardware_run.json`.

---

### Phase 5: the idea's launcher, `playground/<idea>/run_all.bat`

The `run_all.bat` of idea 147 (`playground/147_one_mesh_table_normal_bins/run_all.bat`, 46 lines) shows the pattern all
ideas follow. It is the only entry point (`playground/PLAYGROUND_RULES.md` section 1).

1. `call "%~dp0..\_shared\env.bat"`, exit with its code on error. `env.bat` sets `NOSP_ROOT`, `NOSP_PY`
   (`tools/training/.venv/Scripts/python.exe`), `NOSP_BIN` (`build/bin`), `PYTHONIOENCODING=utf-8`, `PYTHONUTF8=1`.
   It exits 2 when the venv or `build/bin/nosp_datagen.exe` is missing (`playground/_shared/env.bat` lines 20-29).
2. `MODE_ARG=--quick` only when an argument is `--quick` (case-insensitive).
3. `call "%~dp0..\check_integrity.bat" "%~dp0." --static --write-verdict %MODE_ARG%`. The static set is C1, C2 and C4
   (`playground/_shared/integrity.py` line 45). A BROKEN idea writes an `ERROR` verdict and the launcher exits 1
   (`integrity.py` line 557; `run_all.bat` line 27).
4. `"%NOSP_PY%" "%~dp0scripts\run_flow.py" %*` and `exit /b %errorlevel%` (lines 35-37). A missing `scripts/run_flow.py`
   falls back to `_shared/stub_verdict.py` (lines 33-45).

---

### Phase 6: the flow, `playground/_shared/pipeline.py`

Each idea declares a `Pipeline` in `scripts/run_flow.py`. For idea 147 (`playground/147_one_mesh_table_normal_bins/scripts/run_flow.py`
lines 474-488): `PARAMS` has a `common`, a `full` and a `quick` part; `STAGES = [source, tool, masks, timing, score, summary]`;
`Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)`; `PIPE.main()` under `__main__`.

**6.1 The command line** (`Pipeline.main`, `pipeline.py` lines 358-373):

| Flag | Meaning | Source |
|---|---|---|
| `--quick` | smoke run, `mode` quick, never a result | line 361 |
| `--dataset PATH` | use this `.nospds` instead of generating one | line 362 |
| `--from STAGE` | re-run from this stage on (inclusive); earlier stages resume | line 363, 429, 456 |
| `--only STAGE` | run just this stage; `verdict.json` untouched | line 364, 453-454 |
| `--force` | ignore the resume state; re-run everything | line 365, 413 |
| `--list` | print each stage and whether it would resume | line 366, 422-427 |
| `--describe-gate` | print the gate and the timed stages as JSON and exit | line 367-372; used by `run_measured.py describe_flow` (line 484) and by `check_integrity` C4 |

**6.2 The run, in order** (`Pipeline.run`, lines 392-531):

1. The mode is `quick` or `full`. The resolved parameters are `Params.resolve`: `common`, then `full`, then (quick only) `quick` (`pipeline.py` line 104-105).
2. `Context` sets the output root `playground/_output/<idea folder>/<mode>/` (`flow_common.output_root`, line 34) and
   creates it.
3. `code_hashes(idea)` (line 228) computes:
   * `flow_sha256`: every `.py` under the idea's `scripts/` except `__pycache__`;
   * `shared_sha256`: every `playground/_shared/*.py`;
   * `shared_scoped_sha256`: only the `_shared` modules the flow imports (the import graph, `shared_imports`, line 183);
   * `imported_sha256`: the `tools/` modules the flow imports (`import_scan`);
   * `shared_modules`: the names of the scoped modules.
4. Two hashes are formed. `code_sha256` = sha256 of `flow_sha256 + shared_sha256` (line 400). `resume_sha256` =
   sha256 of `flow_sha256 + shared_scoped_sha256` (line 402). Resume uses the second; provenance records the first.
5. `config` = resolved parameters, the dataset override and the stage names. The config fingerprint is its hash (line 411).
6. `state.json` is read. If `--force`, or if the stored config fingerprint differs (or the file is malformed), the state
   becomes empty (`_same_config` line 594; line 413-414). A changed parameter, dataset or stage list therefore re-runs every stage.
7. For each stage, in order (lines 434-514):
   a. `_resume_basis(rec, code_sha, resume_sha, cosmetic)` (line 606) returns `same code` when the record's
      `code_sha256` equals today's; `scoped` when the record's `resume_sha256` equals today's; `cosmetic` when an accepted
      cosmetic override names today's hash, or `NOSP_COSMETIC_CHANGE` is set; otherwise `None`.
      `None` drops the record (and its state entry).
   b. A record whose recorded binary (`binaries`) is missing or has a different sha256 is dropped too
      (`stale_binaries`, `flow_common.py` line 173). The console says `not resumable, binary changed since it ran`.
   c. `run_it` is true for `--only` on that stage; for other stages it is true when there is no record or when
      `--from` reaches this stage.
   d. A stage that does not run restores its outputs (`ctx.out`, metrics, decision) and is logged as `resumed`.
      The console line is `==== [i/n] <stage>: skipped (done, resumed<how>) ====`.
   e. A stage that runs: `thermal.between` (a pause when the guard is on, section 4.3), a banner, the folder
      `NN_<stage>/` (`Context.enter_stage`, line 316), `DoneList.clear` when the guard is off or the run is deliberate,
      then `s.fn(ctx)`. Its returned dict is merged into `ctx.out`.
   f. On success the record is written to `state.json` with `outputs`, `seconds`, `metrics`, `code_sha256`,
      `resume_sha256`, `finished_utc`, `binaries`, and `paused_s` when the guard is on. Records of later stages are
      removed (lines 512-513). The file is rewritten at once (line 514).
8. Exceptions end the flow (lines 515-522):
   * `GateFailed` (raised by a stage) gives verdict `FAIL` with `stopped early: <detail>`;
   * `Incomplete` gives verdict `INCOMPLETE`;
   * `fc.StepFailed` gives verdict `ERROR`, and `FLOW FAILED: <message>` on stderr.
   Any other exception is not caught here (section 12, open point 1).
9. With no decision after the loop the verdict is `ERROR` with `no stage decided a verdict` (line 527-528).
10. `_verdict` (line 557). With `--only` it prints the verdict and returns 1 for `ERROR`, else 0, and writes nothing
    (lines 559-561). Otherwise `flow_common.write_verdict` writes `verdict.json` at the mode root and returns the exit code.

**6.3 Where the exit code comes from.** `flow_common.py` lines 45-47 define `EXIT_PASS = 0`, `EXIT_ERROR = 1`,
`EXIT_ENV = 2`, `EXIT_INCOMPLETE = 3`, `EXIT_FAIL = 4`, and `VERDICT_EXIT` maps `PASS` to 0, `FAIL` to 4, `INCOMPLETE`
and `NOT_IMPLEMENTED` to 3, `ERROR` to 1. `write_verdict` returns that code (line 74), and `Pipeline.main` ends the process
with it (`raise SystemExit(self.run(a))`, line 373). Exit 2 is never written by the engine. It comes from `env.bat` (section 5.4).

**6.4 Provenance block** (`Pipeline._provenance`, line 567). `verdict.json` gets a `provenance` object with the hashes,
the git commit and the dirty flag (`_git_state`, line 281: `git rev-parse HEAD` and `git status --porcelain` on
`playground`, `src`, `include`, `tools`), the hardware (`_hardware`, line 263: `preflight.collect` and `identify`),
the binaries and datasets used (`flow_common.BINARY_LEDGER`), the stage list with `ran` or `resumed`, the gate spec,
the unit counts and the thermal block when the guard is on. The field table is in section 5.9.

**6.5 Stage helpers** (`playground/_shared/flow_common.py`):

* `fc.run(cmd, log=..., ok_codes=(0,))` (line 145). It records the command's `.exe` in the binary ledger (`_record_binary`,
  line 100: only `.exe` files inside the repository, not inside `.venv`), prints `$ <command>`, captures stdout and stderr,
  writes the log, prints the last 15 lines and `-> exit N (Ns)`, and raises `StepFailed` when the code is not in `ok_codes`.
* `fc.ensure_dataset` (line 206). Reuses a dataset whose `.provenance.json` says `"complete": true` and whose
  `.datagen_sha256` stamp equals the current `nosp_datagen.exe` sha256; otherwise it runs `nosp_datagen.exe`. Datasets
  live in `playground/_cache/datasets/` (`stages.py` line 35 `CACHE`).
* `stages.py` and `pipeline.py` `guarded()` helpers. A `ValueError` from a pure rule inside a stage becomes `StepFailed`
  (for example `playground/79_*/scripts/run_flow.py` line 132; idea 95 and its followers re-use it, for example
  `playground/101_occlusion_query_skip/scripts/run_flow.py` line 83).

**6.6 Idea 147's stages** (`playground/147_one_mesh_table_normal_bins/scripts/run_flow.py`).

| Folder | Stage | What it does | Timed | Source |
|---|---|---|---|---|
| `01_source` | source | checks the pins of its config, then reads idea 101 and idea 132 outputs (not re-run); the pin check raises `Incomplete` when a pin is empty and `StepFailed` when a pinned file changed | no | run_flow.py line 157-187 |
| `02_tool` | tool | checks the tool's sha256 against the pin, runs `--self-check` | no | line 190-203 |
| `03_masks` | masks | converts idea 132's bucket masks into keep files | no | line 206-232 |
| `04_timing` | timing | runs the tool in `--mode draw` per mesh, checks header and rows | yes (name `timing` is in the default timed names) | line 235-285 |
| `05_score` | score | pooled A/A control, pooled ratios and their CI per tier; writes `scores.json`; raises `Incomplete("BLOCKED: ...")` when the A/A control fails or a tier is short | no (name not in default list) | line 288-392 |
| `06_summary` | summary | writes `gate_summary.md`, decides through `GATE_SPEC` | no | line 395-471 |

The timed stage list is the default one of `pipeline.py` (`DEFAULT_TIMED_NAMES`, line 66): `draw`, `time`, `timing`,
`live`, `measure`, `pick`, `lights`. Idea 147 declares no `TIMED_STAGES`, so `--describe-gate` reports `timing` alone.
Ideas 148, 153 and 156 declare their own lists (`TIMED_STAGES = ["precheck", "time"]`, and `["measure"]`).

---

### Phase 7: after the verdict (back in the queue)

The queue reads the verdict only through the `audit` and `record` helpers (sections 3.7 and 3.8). It does not read the
verdict to decide anything else except the quick routing of section 6.4.

---

## 4. Environment variables and command templates

### 4.1 The variables the queue sets for each child

`Lanes.env_for` (`tools/runq/lanes.py` lines 573-585) builds the child's environment. The child inherits the queue's
whole environment (`env = dict(os.environ)`, line 574), then:

| Variable | Set for | Value | Source |
|---|---|---|---|
| `NOSP_ROOT` | every box | repository root | line 575 |
| `NOSP_PY` | every box | `tools/training/.venv/Scripts/python.exe` (`Config.python`; the queue has no flag for it) | line 575; `Config.python`, line 301 |
| `PYTHONIOENCODING` | every box | `utf-8` (also for the queue's own captures, `System.capture`, lines 507-513) | line 575, 507-513 |
| `PYTHONUTF8` | every box | `1` | line 576 |
| `NOSP_ORT_THREADS` | removed for lane A (`env.pop`, line 578), set to `3` for untimed boxes | the recorded runs keep the default; untimed stages use 3 threads (`--ort-threads 3`) | line 578; `boxes_for` line 339 |
| `NOSP_WAIT_COOLDOWN_S` | lane A only | seconds of the cooldown that just ended, rounded, for example `0`, `2`, `3002` | lines 579-581 |
| `NOSP_WAIT_QUIET_S` | lane A only | seconds of the quiet check, rounded, for example `182`, `189` | lines 579-581 |
| `CMAKE_BUILD_PARALLEL_LEVEL` | build boxes started while lane A cools | `2` (`--cooling-build-jobs`) | lines 582-583, 595-596 |
| `PYTHONDONTWRITEBYTECODE` | tests box | `1` | `boxes_for` line 336 |
| `NOSP_MEASURED_ARGS` | lane A boxes, only with `--measured-args` | the extra `run_measured` flags, space-separated | `boxes_for` line 345 |

The queue's own environment must not contain `NOSP_ALLOW_CPU_TRAIN` (section 3, phase 1).

Below the queue, these variables are set by the wrappers:

| Variable | Set by | Value | Source |
|---|---|---|---|
| `NOSP_BIN` | `env.bat` | `<repo>/build/bin` | `playground/_shared/env.bat` line 9 |
| `NOSP_IDEA` | `run_measured.bat` | the idea folder | `playground/run_measured.bat` line 16-17 |
| `NOSP_ENFORCE` | `run_measured.bat` | `--enforce` when `NOSP_MEASURED_ENFORCE=1`, else empty | line 18-19 |
| `NOSP_ARGS` | `run_measured.bat` | the arguments after the idea, for example `--quick` | line 21-26 |
| `NOSP_THERMAL_GUARD` | `run_measured.py thermal_env` (with `--thermal-guard`) | `1` | `run_measured.py` line 178; `thermal.py` line 53 |
| `NOSP_THERMAL_LIMIT_C` | same | the limit, `78` by default (`--thermal-limit`) | line 179 |
| `NOSP_THERMAL_RESUME_C` | same | `47` by default (`--thermal-resume`) | line 180 |
| `NOSP_THERMAL_POLL_S` | same | `60` by default (`--thermal-poll`) | line 181 |
| `NOSP_THERMAL_LOG` | same | `<mode dir>/hardware_run.thermal.jsonl` | line 182 |

`NOSP_THERMAL_MAX_WAIT_S` is not set by the wrapper. It keeps its default of 14 400 s (`thermal.DEFAULT_MAX_WAIT_S`,
`thermal.py` line 42; the 124 record shows `max_wait_s` 14400.0).

Other `NOSP_` names the run path reads, and what they do:

| Variable | Read by | Effect | Source |
|---|---|---|---|
| `NOSP_ALLOW_CPU_TRAIN` | queue start; flow entry scripts (`cpu_network_rule.py`) | `1` allows CPU network work in unit tests only; the queue refuses to start with it set | `lanes.py` lines 87, 416-424; rule 14 |
| `NOSP_COSMETIC_CHANGE` | `pipeline.py` `cosmetic_reason` (line 251) | a written reason resumes stages across any code change; bare words like `1` or `yes` are ignored | `pipeline.py` lines 123-125, 251-260 |
| `NOSP_ORT_THREADS` | `_shared/early_guards.py` `ort_threads_from_env` | intra-op threads of untimed ONNX calls; default 1 | `early_guards.py` module docstring |
| `NOSP_MEASURED_ENFORCE` | `run_measured.bat` | `1` turns the playground record into a gate (exit 6 or 4) | `run_measured.bat` lines 6, 19 |
| `NOSP_MEASURED_ARGS` | `run_measured.bat` | extra `run_measured.py` flags | `run_measured.bat` line 28 |

### 4.2 The queue file: flags per line

`parse_queue` (`tools/runq/lanes.py` lines 106-154) reads one idea per line. Text after `#` is a comment. The first token
is the idea folder (a path is reduced to its last name). The idea may appear only once in a file.

| Flag | Effect | Source |
|---|---|---|
| `--no-quick` | no quick box | line 124 |
| `--no-full` | no full box | line 126 |
| `--quick-only` | quick box only (`full = False`, `quick = True`) | lines 128-129 |
| `--no-build` | no build box | line 130 |
| `--no-tests` | no tests box | line 132 |
| `--force-quick` | the quick box runs even when its code hash is unchanged | line 134 |
| `--untimed=a,b` or `--untimed a,b` | untimed lane-B boxes for these stages, in this order; a name that contains one of `draw`, `tim`, `score`, `summary`, `render`, `gpu`, `bench`, `pick` is refused (`TIMED_WORDS`, line 79) | lines 136-147 |

A line with nothing to do is refused (lines 151-152). Any other flag is refused (line 149). A refused queue exits 2 before
any box starts (`main`, lines 1065-1069).

Example line (an illustration of the syntax, not a file from the repository):

```
playground/147_one_mesh_table_normal_bins --quick-only   # quick first, full after the owner's table
```

The queue line for idea 147 in the repository's queue file is shown in section 8.5.

### 4.3 Command templates

```
python tools/runq/lanes.py <queue file> --plan
python tools/runq/lanes.py <queue file> --measured-args "--thermal-guard --pin-cores 4,5"
python tools/runq/lanes.py <queue file> --no-first-cooldown --poll-s 60 --cooldown-max-min 50
python tools/runq/lanes.py <queue file> --allow-cpu-network <IDEA>     # owner override only
python tools/bench/run_measured.py --playground playground/<idea> --quick
python playground/run_measured.bat <idea> --quick
python playground/<idea>/scripts/run_flow.py --quick --list
python playground/<idea>/scripts/run_flow.py --only <stage>
python tools/runq/failure_audit.py <idea> --mode full --print
python tools/runq/record_verdict.py <idea> --dry-run --mode full
```

`--plan` runs no box and logs `WOULD RUN`, `WOULD WAIT`, `WOULD AUDIT` and `WOULD BLOCK` lines. It does not write to
`lanes.log` (`Lanes.log`, line 493).

---

## 5. Reference tables

### 5.1 The queue's command-line flags (`main`, `tools/runq/lanes.py` lines 1034-1078)

| Flag | Default | Effect | Source |
|---|---|---|---|
| `queue` | required | queue file | line 1036 |
| `--plan` | off | print what would run, run nothing | line 1037 |
| `--log PATH` | `tools/runq/state/lanes.log` | log file (its folder holds `boxes/`, `records/`, `flags/`, `AUDIT_PENDING.json`, `TIMED_RUN.lock`) | lines 1038, 1078 |
| `--state PATH` | `tools/runq/state/hashes.json` | hashes of the last passing tests and the last quick run | line 1039 |
| `--temp-limit C` | 47 | cooldown ends below this GPU temperature | line 1040 |
| `--poll-s S` | 60 | seconds between cooldown checks and audit-pause checks (the audit pause checks every 30 s at most) | line 1041 |
| `--cooldown-max-min M` | 50 | deadline of a cooldown, counted from the end of the last window | line 1042 |
| `--no-first-cooldown` | off | the first lane-A run does not wait | line 1043 |
| `--ort-threads N` | 3 | `NOSP_ORT_THREADS` of untimed lane-B stages | line 1044 |
| `--fill-pins` | off | runs `pin_config.py` and writes the configs | line 1045 |
| `--measured-args "..."` | empty | extra `run_measured.py` flags for every lane-A box (`NOSP_MEASURED_ARGS`) | lines 1046-1047 |
| `--normal-priority` | off | lane-B boxes at normal priority | line 1048 |
| `--cooling-build-jobs N` | 2 | `CMAKE_BUILD_PARALLEL_LEVEL` of a build started while lane A cools; 0 means no cap | lines 1049-1050 |
| `--heavy-slot-min M` | 10 | minutes after a window in which heavy lane-B boxes go first | lines 1051-1052 |
| `--stable-start` | off | also ends a cooldown on a flat slope below `--stable-max-c` | lines 1053-1054 |
| `--stable-max-c C` | 50 | with `--stable-start` | line 1055 |
| `--stable-slope C` | 0.1 | with `--stable-start`: the slope limit in C per minute, either sign | line 1056 |
| `--stable-window-min M` | 5 | with `--stable-start` | line 1057 |
| `--no-audit-pause` | off | write the audit report but never pause | lines 1058-1059 |
| `--allow-cpu-network IDEA` | none | let one named idea through the CPU guard, logged as `OWNER OVERRIDE`; repeatable | lines 1060-1061 |
| `--auto-graduate` | off | a clean full-run PASS is graduated by `graduate_if_clean.py --apply`; by default the queue only checks and logs | lines 1062-1063 |

Settings that have no flag (`Config`, lines 287-324):

| Field | Default | Meaning | Source |
|---|---|---|---|
| `quiet_tries` | 4 | quiet-check tries per window | line 297 |
| `heartbeat_s` | 300 | heartbeat interval | line 298 |
| `stall_s` | 1800 | silence before a `STALL?` line | line 299 |
| `audit_beat_s` | 600 | interval of `AUDIT WAIT` lines | line 318 |
| (not a field) `CPU_BLOCK_LINES` | 10 | module constant: `BLOCKED` lines per idea before the count | line 88 |
| `below_normal` | True | lane-B boxes at below-normal priority | line 305 |
| `python` | `tools/training/.venv/Scripts/python.exe` | Python of the queue and of the boxes | lines 71, 301 |
| `cpu_scanner` | `tests/lint/test_no_cpu_network_work.py` | CPU guard scanner | lines 86, 320 |
| `timed_lock` | `tools/runq/state/TIMED_RUN.lock` | lock file of a measured window (section 3.10) | line 323 |
| `auto_graduate` | False | set by `--auto-graduate` (section 3.10) | line 324 |

### 5.2 Files under `tools/runq/state/`

| Path | What it holds | Written by | Read by | Git |
|---|---|---|---|---|
| `lanes.log` | every queue line (section 5.3 lists the types) | `Lanes.log`, lines 537-545 | the main session and watchers (by reading); `failure_audit.py` does not read it | ignored (`tools/runq/state/.gitignore` says `*` and `!.gitignore`) |
| `hashes.json` | `{"quick": {idea: code hash}, "tests": {idea: tests hash}}` | `State.put`, lines 245-250, after a passing tests box or a quick box with exit 0, 3 or 4 | `skip_reason`, lines 558-570 | ignored |
| `boxes/<idea>__<kind>.txt` and `boxes/<idea>__<kind>_<stage>.txt` | every line the box printed (stdout and stderr), appended over all runs of the box; the box name `untimed:stage` becomes `untimed_stage` | `System.run`, lines 483-487 | the main session, by reading | ignored |
| `records/<idea>.txt` | the dry-run draft of `record_verdict.py` (section 9.7) | `Lanes.record`, lines 791-795; overwritten each time | the main session | ignored |
| `AUDIT_PENDING.json` | the pause marker: `idea`, `mode`, `verdict`, `flags` (count), `since` | `audit_gate`, lines 814-818; exists only while lane A waits | the queue (in its wait loop) and the main session (deletes it to resume) | ignored |
| `TIMED_RUN.lock` | the lock of the measured window; exists only while a window runs | `Lanes.timed_window` through `tools/runq/timed_lock.py`, lines 891-914 | the next window (it waits while the lock is live, and replaces a stale one) and `timed_lock.py --check` | ignored |
| `flags/<idea>__<mode>.HARDWARE_INVALID` | the status text of an INVALID hardware record; exists only while that record stays INVALID | `Lanes.hardware_check`, lines 916-940; removed when a later record of the same mode is VALID | the end-of-queue `SUMMARY`; `graduate_if_clean.py` (a flagged full run does not graduate) | ignored |

### 5.3 Every line type of `tools/runq/state/lanes.log`

The log has one line per event, prefixed with the local time with no UTC offset, in the form
`YYYY-MM-DDTHH:MM:SS <text>` (`Lanes.log`, line 538). The times of the hardware records are UTC. Section 12, open point 6,
explains the difference.

Counts below come from the log as it was read for this chapter (1 621 lines, from 2026-11-16 21:26 to the queue's live
entries of 2026-11-18). The rows `TIMED LOCK` to `SUMMARY hardware INVALID` were added on 2026-11-19; their counts are from the log of that day (2 641 lines in all). The queue keeps writing, so a later count is higher; the line types do not change.

| Line type | Exact text pattern | Written in | Count in the log | Real example from the log (paths shortened) |
|---|---|---|---:|---|
| `RUN` | `RUN <n> idea(s): <ideas>` | `Lanes.run`, line 974 | 14 | `2026-11-16T21:26:02 RUN 20 idea(s): 103_occlusion_ray_subtree_skip, 115_gameplay_ray_skip, 121_occlusion_cell_mask_one_mesh, ...` |
| `PLAN` | `PLAN <n> idea(s): ...` | line 974 with `--plan` (not logged to the file) | 0 | (console only) |
| `REFUSED` | `REFUSED: NOSP_ALLOW_CPU_TRAIN=... is set ...` | `env_refusal`, line 416 | 0 | (code only) |
| `SKIP B` | `SKIP B <idea> <box>: <reason>` | `run_box`, line 608 | 115 | `2026-11-16T21:26:02 SKIP B 103_occlusion_ray_subtree_skip build: tool sha256 equals the pinned tool_sha256` |
| `SKIP A` | `SKIP A <idea> <box>: <reason>` | `run`, lines 986 and 991 | 10 | `2026-11-16T23:41:05 SKIP A 103_occlusion_ray_subtree_skip quick: code hash equals the last quick run's` |
| `START B` | `START B <idea> <box>[ (notes)]` | `run_box`, line 619 | 147 | `2026-11-16T22:23:37 START B 132_bucket_answer_table build (below-normal priority, CMAKE_BUILD_PARALLEL_LEVEL=2 (lane A cooling), heavy, right after a lane-A run)` |
| `END B` | `END B <idea> <box> exit=<code> seconds=<s>` | `run_box`, line 629 | 147 | `2026-11-16T21:26:08 END B 115_gameplay_ray_skip tests exit=0 seconds=5` |
| `START A` | `START A <idea> <quick or full>` | `run_box`, line 619 | 53 | `2026-11-16T23:16:45 START A 103_occlusion_ray_subtree_skip quick` |
| `END A` | `END A <idea> <quick or full> exit=<code> seconds=<s>` | `run_box`, line 629 | 49 | `2026-11-16T23:17:00 END A 103_occlusion_ray_subtree_skip quick exit=3 seconds=15` |
| `HEARTBEAT` | `HEARTBEAT A <idea> <box> elapsed <s> s, output <bytes> bytes` | `System.run`, line 498 | 295 | `2026-11-17T00:21:44 HEARTBEAT A 141_selection_calibrated_fallback full elapsed 301 s, output 1326 bytes` |
| `STALL?` | `STALL? A <idea> <box>: no new output for <s> s` | `System.run`, line 500 | 23 | `2026-11-17T08:27:53 STALL? A 132_bucket_answer_table full: no new output for 1803 s` |
| `WARN` | `WARN <idea>: untimed stage <stage> failed (exit <n>); its later untimed stages are dropped and the timed run re-runs them` | `after`, line 612 | 0 | (code only; no untimed boxes in the current log) |
| `PIN` | `PIN <idea> <config> <problem>` | `check_pins`, line 647 | 31 | `2026-11-16T21:26:02 PIN 103_occlusion_ray_subtree_skip ray_skip.json .tool100_sha256: no rule` (an older line, see section 12, open point 9) |
| `BLOCKED` | `BLOCKED <idea>: <box> failed (exit n); its lane-A runs are skipped` | `after`, line 654 | 11 | `2026-11-16T21:26:02 BLOCKED 103_occlusion_ray_subtree_skip: pins failed (exit 1); its lane-A runs are skipped` |
| `BLOCKED` (quick) | `BLOCKED <idea>: quick run exit <n>; its full run is skipped` | `after`, line 668 | 5 | `2026-11-17T02:50:09 BLOCKED 130_view_param_grid_classifier: quick run exit 1; its full run is skipped` |
| `BLOCKED` (folder, CPU) | `BLOCKED <idea>: no such playground folder`; `BLOCKED <idea>: CPU network work: ...`; `BLOCKED <idea>: none of its boxes start ...` | `run`, line 978; `cpu_guard`, lines 881-887 | 0 (code only) | (code only) |
| `CPU guard` | `CPU guard <idea>: no CPU network work` | `cpu_guard`, line 874 | 11 | `2026-11-18T12:22:52 CPU guard 149_gpu_resident_visibility: no CPU network work` |
| `CPU EXEMPT` | `CPU EXEMPT <idea>: <file>: <name> exempted: configs/<config>: <why>` | `cpu_guard`, line 872 | 2 | `2026-11-18T12:22:52 CPU EXEMPT 131_onion_anchor_gating: scripts/onion_host_answers.py: CPUExecutionProvider exempted: configs/onion_anchor.json: ...` (shortened) |
| `CPU GUARD` (malformed) | `CPU GUARD <idea>: malformed exemption ignored: <problem>` | `cpu_hits`, line 837 | 0 | (code only) |
| `OWNER OVERRIDE` | `OWNER OVERRIDE <idea>: CPU network work let through by --allow-cpu-network: <file>: <name>` | `cpu_guard`, lines 878-879 | 0 | (code only) |
| `cooldown check` | `cooldown check: GPU <C> C, <min> min left[, slope <x> C/min]` | `cooldown`, lines 726-728 | 317 | `2026-11-16T21:26:08 cooldown check: GPU 53.0 C, 50.0 min left` |
| `WAIT cooldown_s` | `WAIT cooldown_s=<s> (GPU <C> C below <limit> C)`, or `(max time)`, or `(STABLE START ...)` | `cooldown`, line 748 (reason text, lines 716-730) | 57 (21 of them with `cooldown_s=0`) | `2026-11-16T23:47:04 WAIT cooldown_s=2 (GPU 44 C below 47 C)`; `2026-11-16T23:13:37 WAIT cooldown_s=3002 (max time)` |
| `WAIT cooldown skipped` | `WAIT cooldown skipped (first run, --no-first-cooldown)` | `cooldown`, line 699 | 0 | (code only) |
| `WAIT battery` | `WAIT battery: on battery for <s> s; a timed run starts only on AC` | `wait_ac`, line 761 | 0 | (code only; the rule was written on 2026-11-17, owner item 82) |
| `AC back` | `AC back after <s> s` | `wait_ac`, line 764 | 0 | (code only) |
| `quiet watcher try` | `quiet watcher try <i>` | `quiet`, line 774 | 57 (4 tries have no exit line; 3 of them are followed by a new `RUN` line, see section 8.7) | `2026-11-16T23:13:37 quiet watcher try 1` |
| `quiet watcher exit` | `quiet watcher exit <code>: <last line of the watcher>` | `System.quiet_wait`, line 475 | 53 (all `0: QUIET after <s>s`; no `LIMIT` line) | `2026-11-16T23:16:45 quiet watcher exit 0: QUIET after 188s` |
| `WAIT quiet_s` | `WAIT quiet_s=<s> (quiet)`, or `(NOQUIET: limit reached 4 times; running anyway)` | `quiet`, lines 779-780 | 53 (all `(quiet)`; no `NOQUIET`) | `2026-11-16T23:16:45 WAIT quiet_s=189 (quiet)` |
| `WINDOW START` | `WINDOW START <idea> <box> (NOSP_WAIT_COOLDOWN_S=<s> NOSP_WAIT_QUIET_S=<s>)` | `run`, line 1007 | 53 | `2026-11-16T23:16:45 WINDOW START 103_occlusion_ray_subtree_skip quick (NOSP_WAIT_COOLDOWN_S=3002 NOSP_WAIT_QUIET_S=189)` |
| `WINDOW END` | `WINDOW END <idea> <box>` | `run`, line 1012 | 49 | `2026-11-16T23:17:00 WINDOW END 103_occlusion_ray_subtree_skip quick` |
| `RECORD` | `RECORD <idea>: record_verdict.py --dry-run exit <n>, draft in <path> (the main session applies it without --dry-run and commits)`; or `RECORD <idea>: no full/verdict.json, nothing to draft` | `record`, lines 796, 789 | 19 (18 drafts, 1 `nothing to draft`) | `2026-11-18T03:18:52 RECORD 124_occlusion_visible_part_lod: record_verdict.py --dry-run exit 0, draft in <repo>/tools/runq/state/records/124_occlusion_visible_part_lod.txt (...)` |
| `AUDIT` | `AUDIT <idea> <mode>: <verdict>, <n> flag(s), first guess <causes or ->, needs_agent_audit=<bool>` | `audit_gate`, lines 809-810 | 18 | `2026-11-18T03:18:52 AUDIT 124_occlusion_visible_part_lod full: FAIL, 0 flag(s), first guess other, needs_agent_audit=True` |
| `AUDIT` (no report) | `AUDIT <idea> <mode>: no report (<error>)` | `audit_gate`, line 807 | 0 | (code only) |
| `AUDIT PAUSE` | `AUDIT PAUSE <idea> <mode>: lane A waits for the agent audit; delete <path> to resume` | `audit_gate`, line 819 | 12 | `2026-11-18T03:18:52 AUDIT PAUSE 124_occlusion_visible_part_lod full: lane A waits for the agent audit; delete <repo>/tools/runq/state/AUDIT_PENDING.json to resume` |
| `AUDIT WAIT` | `AUDIT WAIT <idea>: <s> s` (every 600 s) | `audit_gate`, line 825 | 4 | `2026-11-18T03:28:52 AUDIT WAIT 124_occlusion_visible_part_lod: 600 s` |
| `AUDIT RESUME` | `AUDIT RESUME <idea> after <s> s` | `audit_gate`, line 826 | 11 | `2026-11-18T03:43:22 AUDIT RESUME 124_occlusion_visible_part_lod after 1470 s` |
| `SUMMARY` | `SUMMARY blocked <idea>: <why>` | `run`, line 1027 | 3 | `2026-11-17T21:55:52 SUMMARY blocked 124_occlusion_visible_part_lod: quick run exit 1` |
| `DONE` | `DONE` | `run`, line 1030 | 2 | `2026-11-17T13:17:06 DONE` |
| `TIMED LOCK` | `TIMED LOCK stale lock ignored (pid N is not alive): <idea> <mode>` | `Lanes.timed_window`, line 909 | 1 | `2026-11-18T21:59:48 TIMED LOCK stale lock ignored (pid 8456 is not alive): 149_gpu_resident_visibility full` |
| `WAIT timed lock` | `WAIT timed lock held by <owner>; this window starts when it is free` | `Lanes.timed_window`, line 904 | 0 | (code only) |
| `HARDWARE` | `HARDWARE VALID <idea> <mode>`; `HARDWARE NOT VALID <idea> <mode>: <why>`; `HARDWARE INVALID <idea> <mode>: <status>` | `Lanes.hardware_check`, lines 924-934 | 37 (all three forms) | `2026-11-18T23:28:36 HARDWARE INVALID 149_gpu_resident_visibility full: INVALID: measured under foreign load` |
| `NOT CLEAN` | `NOT CLEAN <idea> full: its hardware record is INVALID, so it does not graduate` | `Lanes.hardware_check`, line 940 | 2 | `2026-11-18T23:28:36 NOT CLEAN 149_gpu_resident_visibility full: its hardware record is INVALID, so it does not graduate` |
| `GRADUATE CHECK` | `GRADUATE CHECK <idea>: clean (not applied)`, `... not clean: <reasons>` or `... could not run (exit N): ...` | `Lanes.graduate_check`, lines 942-966 | 9 | `2026-11-18T19:14:02 GRADUATE CHECK 149_gpu_resident_visibility: not clean: arms: cannot tell: the verdict has no 'unearned' field (no flow writes one yet)` |
| `SUMMARY hardware INVALID` | `SUMMARY hardware INVALID <idea> <mode>: <status>` | `Lanes.run`, line 1029 | not counted | `2026-11-18T23:28:40 SUMMARY hardware INVALID 149_gpu_resident_visibility full: INVALID: measured under foreign load` |
| `WOULD ...` | plan-mode lines (`WOULD RUN`, `WOULD WAIT cooldown`, `WOULD WAIT quiet check`, `WOULD AUDIT`, `WOULD RUN R <idea> record`) | `run_box`, `cooldown`, `quiet`, `audit_gate`, `record` | 0 (console only) | (code only) |

Other `START`/`END` details that appear in the log: every lane-B `START` line carries the `below-normal priority` note
(`run_note`, lines 591-599), so `START B <idea> tests (below-normal priority)` is the usual form; `START A <idea> <box>`
has no note; `END B <idea> build exit=0 seconds=5` is a build's end.

The lines of `run_measured.py` (its own preflight table, its load samples and its status) do not go to `lanes.log`.
They go into the record (section 5.5) and into the box file (section 5.2).

### 5.4 Exit codes

| Code | Where it comes from | Meaning | What the queue does | Source |
|---|---|---|---|---|
| 0 | flow (`PASS`) | flow completed and passed its gate | quick: hash stored; full: nothing blocked | `flow_common.py` line 45-46 |
| 1 | flow (`ERROR`, a `StepFailed`, or a `BROKEN` integrity check before the flow) | a step failed; no gate decision | quick: idea blocked and full skipped; full: audit, queue goes on | `pipeline.py` lines 520-522; `run_all.bat` line 27 |
| 2 | `env.bat` (venv or `nosp_datagen.exe` missing); `lanes.py` (refusal or bad queue file) | environment missing / refused | quick: blocked; full: audit reads the report | `playground/_shared/env.bat` lines 20-29; `lanes.py` lines 973, 1069 |
| 3 | flow (`INCOMPLETE` or `NOT_IMPLEMENTED`); `run_measured.py` (bad usage, preflight could not run, command could not be launched) | not implemented or blocked; or wrapper usage error | quick: hash stored (OK), full runs next; full: audit, pause (INCOMPLETE is a pause reason) | `flow_common.py` line 47; `run_measured.py` lines 89-91 |
| 4 | flow (`FAIL`); `run_measured.py` (preflight FAIL, enforce only) | gate failed (a valid result) | quick: hash stored (OK); full: audit, pause | `flow_common.py` line 47 |
| 6 | `run_measured.py` | the run is INVALID under foreign load, enforce mode only | (never in record-only queue runs) | `run_measured.py` lines 67-69, 788 |
| 0 (`--only`) | flow with `--only` | any verdict other than `ERROR` is reported as 0 | the untimed box counts as done | `pipeline.py` lines 559-561 |
| 0 / 1 | `lanes.py` at the end | 1 when any idea is blocked, else 0 | none | `lanes.py` line 1031 |

`integrity.py` exits 0 when no check is BROKEN and 1 otherwise (`check_integrity.bat`, lines 4-7; `integrity.py` line 45).

### 5.5 `hardware_run.json` and `hardware_run.md` (the measured record)

Written by `run_measured.py` (`write_record`, line 504; `_write_timed`, line 584). Top-level fields from the 124 full
record (`playground/_output/124_occlusion_visible_part_lod/full/hardware_run.json`):

| Field | Meaning | Example (124 full) |
|---|---|---|
| `command` | the command as run | `["cmd", "/c", "call", "<repo>\\playground\\124_...\\run_all.bat"]` |
| `started_utc`, `ended_utc`, `duration_s` | the window | `2026-11-18T03:50:25+00:00` to `08:18:50`, `16106` s |
| `record_only` | record-only (playground default) | `true` |
| `load_limit_pct` | the foreign-load limit used | `8.0` |
| `load_sampler` | `powershell` or `ctypes` | `powershell` |
| `facts_before` | the machine facts (CPU, cores, threads, RAM, OS, GPUs, power plan, battery status) | cores 8, threads 16, RAM 31.4 GB, plan `Turbo`, battery status 2 (AC) |
| `checks_before` | list of `[id, status, detail]` for P1 to P4 and P6 | P1 PASS, P2 WARN (hybrid GPU), P3 PASS, P4 PASS (2.7 % against 8 %), P6 PASS |
| `status` | the run's status word (section 6.2) | `INVALID: measured under foreign load` |
| `exit` | the wrapper's exit code | `4` (the command's code, record-only) |
| `command_exit` | the command's own code | `4` |
| `launch_error` | the launch error text, or null | `null` |
| `samples` | every load sample: `label`, `utc`, `foreign_pct`, `top` (three processes), `sample_start_utc`, `sample_end_utc`, `sample_s`, `gpu`, `paused` | 131 samples |
| `sample_errors` | sampling errors | `[]` |
| `check_during` | `[id, status, detail]` for P4 during the run; FAIL when a counted sample is above the limit | `["P4 load (during)", "FAIL", "foreign load during #1 3.7 % / ... (limit 8 %) ..."]` |
| `nvidia_after` | the NVIDIA state right after the command | `pstate` P0, `temp_c` 51, `clock_mhz` 1245 MHz, `event_reasons` 0x1 |
| `check_after` | P6 after the run | PASS |
| `thermal` | the thermal guard block when on: `guard`, `limit_c` 78, `resume_c` 47, `poll_s` 60, `log`, `pauses`, `paused_s`, `samples_paused` | `pauses` empty, `paused_s` 0 |
| `thermal_slowdown_samples` | samples with throttle bits 0x20 or 0x40 (only present when some) | (absent in 124) |
| `pin` | the pinning record: `child_affinity_mask` `0x30`, `child_priority`, `wrapper_affinity_mask` `0xffcf`, `wrapper_affinity_before` `0xffff` | present |
| `launcher_waits` | the queue's `NOSP_WAIT_COOLDOWN_S` and `NOSP_WAIT_QUIET_S` | `cooldown_s` 0.0, `quiet_s` 182.0 |
| `gpu_readings` | the source of the GPU readings and their counts | `{"source": "nvml", "readings": {"nvml": 131, "nvidia-smi": 0, "none": 0}}` |
| `wallclock` | boxes: `preflight`, `command`, `record_write` with start, end and seconds | `command` 16 098.139 s |
| `rerun_of` | only for `--rerun-timed-only` | absent |

The Markdown record (`hardware_run.md`) has these sections in this order: the title with the status, the command line,
the `Before the run` table, `During the run` (the P4 row and the sample table with a GPU column), `GPU readings from`,
`NVIDIA after the run`, the P6 after-run table, `Thermal pauses`, `Pinned`, `Launcher waits before this run`, and the
boxes table. Idea 124's quick record (`playground/_output/124_occlusion_visible_part_lod/quick/hardware_run.md`) has
the title `# Measured run: VALID`.

### 5.6 Preflight checks (`tools/bench/preflight.py`, module docstring)

| Check | What it tests | Result that matters for a run | Source |
|---|---|---|---|
| P1 machine | the CPU is a known machine in `.ignore/benchmark_results/machines.json` | WARN when unknown; FAIL with `--baseline-machine` mismatch | docstring, `identify` line 243 |
| P2 gpu | hybrid machine (more than one GPU) without `--expect-gpu` | WARN (the run wrapper does not pass `--expect-gpu`) | docstring |
| P3 power | on battery (`ON_BATTERY` = 1, 4, 5) | FAIL when on battery | docstring; line 65 |
| P4 load | foreign CPU load above the machine limit | FAIL before the run (recorded, record-only goes on); during the run a FAIL makes the run INVALID | `check_during`, line 261 |
| P5 bottleneck | only with `--report` and `--claim` | not used by the wrapper | docstring |
| P6 thermal | NVIDIA clocks, temperature and event reasons; CPU performance | WARN for an active slowdown reason in a loaded P-state; the SW power cap is not judged at idle | `thermal_check` line 286; `check_after_run` line 308 |

The foreign-load limit (`load_limit`, line 250): `--max-cpu-load` when given; else the machine's `max_cpu_load_pct` in the
registry; else `DEFAULT_MAX_CPU_LOAD` = 8.0 (line 62). The registry has 8 for `amd-5900hs-laptop` and 15 for `intel-155u-laptop`
(`.ignore/benchmark_results/machines.json`). The 124 record shows `load_limit_pct` 8.0 with the note `provisional`.

### 5.7 Thermal guard constants (`playground/_shared/thermal.py`)

| Constant | Value | Env variable | Meaning | Source |
|---|---:|---|---|---|
| `DEFAULT_LIMIT_C` | 78 | `NOSP_THERMAL_LIMIT_C` | pause at or above this GPU temperature (or on thermal slowdown bit 0x20 / 0x40) | lines 39, 54 |
| `DEFAULT_RESUME_C` | 47 | `NOSP_THERMAL_RESUME_C` | resume below this temperature and without thermal slowdown | lines 40, 55, 189 |
| `DEFAULT_POLL_S` | 60 | `NOSP_THERMAL_POLL_S` | seconds between readings while paused | lines 41, 56 |
| `DEFAULT_MAX_WAIT_S` | 14 400 (4 h) | `NOSP_THERMAL_MAX_WAIT_S` | after this the pause ends, recorded `timed_out` | lines 42, 57, 191-193 |
| `ENV_LOG` | path | `NOSP_THERMAL_LOG` | the JSON-lines pause log | lines 58, 232 |
| `THERMAL_BITS` | `0x20` SW thermal slowdown, `0x40` HW thermal slowdown | | | line 49 |
| `OTHER_BITS` | `0x4` SW power cap, `0x8` HW slowdown, `0x80` HW power brake | | | line 50 |

The pause log has two events per pause: `pause_start` (with `id`, `where`, `start_utc`, `limit_c`, `resume_c`,
`temp_start_c`, `reasons_start`, `sm_mhz_start`, `thermal_slowdown_start`) and `pause_end` (with `end_utc`, `seconds`,
`temp_end_c`, `reasons_end`, `readings`, `timed_out`). `read_log` (line 277) joins them by `id`. A pause with no end
keeps `end_utc` null. A load sample whose time window overlaps a pause is marked `paused` and is not counted
(`sample_paused`, line 312).

### 5.8 Duration and exit statistics from `lanes.log` (the current log)

| Box kind | Count | Shortest | Median | Longest | Exit codes seen |
|---|---:|---:|---:|---:|---|
| quick (lane A) | 30 | 15 s | 37.5 s | 2 314 s | 3 (16 times), 4 (5), 1 (5), 0 (4) |
| full (lane A) | 19 | 30 s | 1 898 s | 18 672 s | 4 (6 times), 3 (5), 0 (5), 1 (3) |
| pins (lane B) | 98 | 0 s | 0 s | 1 s | 0 (in-process check) |
| tests (lane B) | 40 | 5 s | 5 s | 15 s | 0 |
| build (lane B) | 9 | 5 s | 5 s | 5 s | 0 |

Cooldown waits (`WAIT cooldown_s`): 57 in the log, median 1 s; 21 of them were 0 s (the GPU was already below 47 C).
Two waits lasted a minute or more; the longest is 3 002 s (`max time`, the 50 min deadline). The quiet check of each
window took 181 s to 546 s (section 3.5).

### 5.9 `verdict.json` field table (idea 124, full run)

Source: `playground/_output/124_occlusion_visible_part_lod/full/verdict.json`. Top-level fields written by
`flow_common.write_verdict` (line 66-72) and `Pipeline._verdict` (lines 562-565).

| Field | Value in the file | Meaning | Source |
|---|---|---|---|
| `idea` | `124_occlusion_visible_part_lod` | the idea folder name | `write_verdict` |
| `verdict` | `FAIL` | `PASS`, `FAIL`, `INCOMPLETE`, `NOT_IMPLEMENTED` or `ERROR` | `VERDICT_EXIT` |
| `exit_code` | `4` | the `run_all.bat` exit code for this verdict | `VERDICT_EXIT` |
| `gate` | long text | the gate, as declared in the idea (fixed before the run) | `Pipeline.gate` |
| `passed` | `1` | units that passed (tiers here) | `decide_gate` |
| `total` | `3` | units evaluated | `decide_gate` |
| `key_metrics` | 13 numbers | per tier medians, CI uppers, A/A ratio and half-width; `estimated_draw_hours` 5.6 | `Pipeline._verdict` (`ctx.metrics`) |
| `mode` | `full` | `full` or `quick` | `Context.mode` |
| `dataset` | `null` | the `.nospds` dataset, when the flow has one | `ctx.out["dataset"]` |
| `report` | `09_summary/gate_summary.md` | the summary file, relative to the mode folder | `decide_gate(report=...)` |
| `detail` | text | the reason line: "every tier must satisfy ... 1/3 pass; Gate DECLARED ..." | `decision["detail"]` |
| `finished_utc` | `2026-11-18T08:18:42+00:00` | when the verdict was written | `write_verdict` line 70 |
| `provenance` | object | the proof block (table below) | `Pipeline._provenance` |

`provenance` (124):

| Key | Value in the file | Meaning |
|---|---|---|
| `thermal` | `limit_c` 78, `resume_c` 47, `poll_s` 60, `max_wait_s` 14400, `checks` 9, `paused_s` 0, `pauses` [] | the guard's state at the end of the run |
| `flow_sha256` | `87a47a51...` | hash of the idea's `scripts/*.py` |
| `shared_sha256` | `cc4dd83c...` | hash of every `_shared/*.py` |
| `imported_sha256` | `{}` | hashes of the `tools/` modules the flow imports (none for 124) |
| `shared_scoped_sha256` | `63ee9d6f...` | hash of the `_shared` modules the flow imports (the resume key) |
| `shared_modules` | 7 names: `flow_common.py`, `gate_spec.py`, `import_scan.py`, `pipeline.py`, `predict_onnx.py`, `stages.py`, `thermal.py` | the scoped modules |
| `git_commit` | `c0a7e390...` | `git rev-parse HEAD` at the end of the run |
| `git_dirty` | `true` | uncommitted changes in `playground`, `src`, `include` or `tools` at that time |
| `hardware` | machine id `amd-5900hs-laptop`, CPU, 8 cores, 16 threads, RAM 31.4, OS, 3 GPUs with drivers, `power_plan` `Turbo`, `battery_status` 2 | the machine (`_hardware`) |
| `binaries` | 3 entries, all `build-variants/x124/bin/nosp_x124_part_lod.exe` with one sha256, stages `tool`, `labels`, `draw` | every `.exe` the flow ran, with its stage |
| `stages` | 9 entries (`source` to `summary`), each `status` `ran`, `code_sha256`, `resume_sha256`, `finished_utc` | which stages ran in this invocation (none resumed) |
| `gate_spec` | `quantifier` every, `unit` tier, two criteria (`median_ratio_vs_distance < 1.0`, `ci_upper_vs_distance < 1.0`), `min_units` 3, `min_views_full` 256, `min_seeds_full` 3, `notes`, `describe` | the declared spec that `check_integrity` C4 reads |
| `units` | `views` null, `seeds` 3 | counts recorded for the integrity check |
| `predictions` | `[]` | per-prediction provenance (for model-scored gates) |

`stages[].status` is `ran` or `resumed`. A resumed stage also has `resume_basis`, `resume_sha256` and, under a cosmetic
override, `cosmetic_reason` (`pipeline.py` lines 469-477).

### 5.10 `state.json` (per mode, idea 124 full)

| Key | Meaning | Source |
|---|---|---|
| `fingerprint` | the older combined fingerprint (params, dataset, stage list, code) | `pipeline.py` line 410, 415 |
| `config_fingerprint` | params, dataset and stage list only; a mismatch resets the state | lines 411, 415; `_same_config` line 600 |
| `stages` | one record per stage: `outputs`, `seconds`, `metrics`, `code_sha256`, `resume_sha256`, `finished_utc`, `binaries`, and `paused_s` with the guard on | lines 502-511 |
| `cosmetic_overrides` | one entry per run that resumed across a change under `NOSP_COSMETIC_CHANGE` (`reason`, `utc`, `code_sha256`, `resume_sha256`, `stages`, `from_code_sha256`) | `_accept_cosmetic`, lines 533-555 |

For idea 124 the file has the keys `fingerprint`, `config_fingerprint` and `stages`, and nine stage records, each with
the eight keys above.

### 5.11 Files under `playground/_output/<idea>/<mode>/`

| Path (relative to the mode folder) | What it is | Written by | Read by |
|---|---|---|---|
| `NN_<stage>/` | one folder per stage: logs (`<name>.log`, `datagen.log`, `audit.log`, `tool.log`, `self_check.log`), reports, CSVs, JSON, and `done_meshes.json` when the thermal guard is on | the stage, `Context.enter_stage` | the stages (on resume), the reader |
| `verdict.json` | the verdict (section 5.9) | `flow_common.write_verdict`, not with `--only` | `lanes.py` (audit and record), `failure_audit.py`, `record_verdict.py`, `check_integrity.bat`, `compare_all` |
| `state.json` | the resume state (section 5.10) | `Pipeline.run` after every stage | the next run of the flow |
| `thermal_pauses.jsonl` | the pause log when the guard is on without `NOSP_THERMAL_LOG` | `thermal.Guard` | `run_measured.py` only when it set the log path (it does, so this file does not normally appear) |
| `hardware_run.json` and `hardware_run.md` | the measured record (section 5.5) | `run_measured.py` | `record_verdict.py` (VALID or INVALID header), the main session |
| `hardware_run.thermal.jsonl` | the pause log of the measured run; deleted at the start of each run | `thermal.Guard` through `NOSP_THERMAL_LOG` | `run_measured.py` at the end |
| `hardware_run.PREFLIGHT_FAILED` | the failed preflight checks, one line; exists only after a preflight FAIL | `run_measured.py` line 720 | the main session; a marker for an exit code that may be lost |
| `hardware_run.LOAD_INVALID` | the list of load samples over the limit (the `P4 load (during)` detail); exists only for an INVALID run | line 781 | the main session |
| `hardware_run.LAUNCH_FAILED` | the launch error; exists only when the command could not start | line 791 | the main session |
| `breakdown.json` | the failure-breakdown table (`tools/runq/breakdown.py`); `failure_audit.py` prints it first when the file exists | `tools/runq/breakdown.py`, called by hand or by a flow; `lanes.py` does not call it | `failure_audit.py` (`breakdown_of`, line 172) |
| `failure_audit.json` and `failure_audit.md` | the automatic report (section 3.8) | `failure_audit.write_audit` (queue, or by hand) | the agent audit, the main session |
| `09_summary/gate_summary.md` (or the flow's own summary) | the human summary named by `verdict.json` `report` | the summary stage | the reader |

The quick mode folder has the same names. A quick run never writes a result that a README may cite (rule 5).

Also outside the mode folders: `playground/_cache/datasets/` holds the shared datasets (`stages.py` line 35), and
`playground/_output/<idea>/quick/` and `full/` are the only places a flow writes results (`PLAYGROUND_RULES.md` section 1).

---

## 6. What passes and what fails

### 6.1 The verdict of a flow

| Verdict | Exit | What the flow decided | Source |
|---|---:|---|---|
| `PASS` | 0 | a stage returned `ctx.decide_gate(result)` with `PASS` | `pipeline.py` `_verdict` path; `stages.py` `m2_summary`; idea 147 `summary_stage` |
| `FAIL` | 4 | a stage decided `FAIL`, or raised `GateFailed` (for example "nothing to learn") | `pipeline.py` line 515-517 |
| `INCOMPLETE` | 3 | a stage raised `Incomplete` (a tool is not built, a pin is empty, a tier is short, a guard blocked the run) | `pipeline.py` line 518-519 |
| `ERROR` | 1 | a `StepFailed` (a command failed, a pin changed, a file is missing), or no stage decided | `pipeline.py` lines 520-522, 527-528 |
| `ERROR` (before the flow) | 1 | `check_integrity --static` found a BROKEN check | `integrity.py` line 557 |
| (no verdict) | 1 | an exception the engine does not catch | section 12, open point 1 |

A word of caution: the flows also write the word `BLOCKED` into their `detail` text (for example idea 147's score stage
raises `Incomplete("BLOCKED: ...")`, `playground/147_one_mesh_table_normal_bins/scripts/run_flow.py` line 389). Such a
`BLOCKED` is a flow outcome with verdict `INCOMPLETE`. The queue's `BLOCKED` lines are a different thing (section 5.3).

### 6.2 The status of a measured record (`run_measured.py` `main`, lines 779-796)

| Status text | When | Exit (record-only) | Marker |
|---|---|---|---|
| `VALID` | no counted load sample above the limit, no preflight FAIL | command's own code | none |
| `PREFLIGHT FAIL (<checks>), ran anyway` | a preflight check FAILed, no load problem | command's own code | `PREFLIGHT_FAILED` |
| `INVALID: measured under foreign load` | a counted load sample above the limit (`check_during` FAIL) | command's own code (exit 6 only when enforced) | `LOAD_INVALID` |
| `INVALID: measured under foreign load; PREFLIGHT FAIL (...), ran anyway` | both | as above | both |
| `NOT MEASURED: command could not be launched (<error>)` | `launch_error` set | 3 | `LAUNCH_FAILED` |
| `NOT RUN (preflight FAIL: ...)` | preflight FAIL and not record-only, not allowed | 4 | `PREFLIGHT_FAILED` |
| (rerun) | a `--rerun-timed-only` record keeps the status of the record it replaced under `rerun_of.status` (line 669) | | |

A `VALID` record can still carry a `THERMAL SLOWDOWN seen` note (`write_record`, lines 514-516). That note does not change
the status. A paused run is not INVALID by itself (line 562-563).

### 6.3 The load rule (the INVALID test)

* Samples are taken every 120 s, plus one more at the end (`LoadMonitor`, `preflight.py` line 199; `run_measured.py`
  `--sample-interval` default 120, line 604).
* A sample overlapping a thermal pause is not counted (`mark_samples`, line 160-172).
* `check_during(counted, limit)` (`preflight.py` line 261): FAIL when the worst counted sample is above the limit. WARN
  when there are no counted samples (no sample at all). Only FAIL makes the run INVALID (`run_measured.py` line 779:
  `invalid = during[1] == "FAIL"`).
* So a single sample above 8 % (on this machine) in the whole command makes the record INVALID. The check covers every
  stage of the command, not only the timed stages (section 12, open point 4).
* In record-only mode the command's own exit code is returned even when INVALID (line 788).
* After every window the queue reads the record again (`Lanes.hardware_check`, section 3.10). An INVALID record writes a flag file and is listed at the end of the queue. It does not block the idea, and nothing is re-run.

### 6.4 What the queue does with a flow exit code

The routing is in `Lanes.after` (line 650) and `Lanes.run` (lines 980-1021). The table is the one in section 2.5 with the
details:

| Exit | Quick box | Full box |
|---|---|---|
| 0 PASS | OK: quick hash stored; the full box runs next | nothing is blocked; the record draft runs; the audit runs; the pause only if the audit needs it (a clean PASS has no flags, so no pause); then the graduation check runs, which only checks unless `--auto-graduate` is given |
| 3 INCOMPLETE | OK: the hash is stored; the full box runs next and takes its own window (in the log, 5 of the 19 full runs ended with exit 3) | nothing is blocked; the audit pauses (INCOMPLETE is a pause reason) |
| 4 FAIL | OK: the hash is stored; the full box runs next | nothing is blocked; the audit pauses |
| 1 ERROR | blocked: `BLOCKED <idea>: quick run exit 1; its full run is skipped`; the audit of the quick run runs; the full box logs `SKIP A ... full: quick run exit 1` | nothing is blocked; the audit pauses (ERROR is a pause reason) |
| 2 env missing, refusal | blocked (exit 2 is not in `OK_QUICK_EXITS`) | nothing is blocked |
| anything else, for example 6 | blocked | nothing is blocked |

The queue exit is 1 only when an idea was blocked (`Lanes.run` line 1031). A full run that ends in ERROR therefore does
not change the queue's exit code. It shows only in `END A ... exit=1`, the `AUDIT ... ERROR` line and, when the audit
needs it, the pause.

### 6.5 What the integrity check decides before a flow

`check_integrity.bat --static --write-verdict` (called from every `run_all.bat`) runs C1 (no fake data, the rule 9
patterns), C2 (the launcher's structure) and C4 (verdicts only through the gate spec). A BROKEN result writes an `ERROR`
verdict and exits 1 (`integrity.py` lines 45-46 and 557). The other checks (C3, C5, C6, C7) are not run before the flow.
They are run by the full check (`check_integrity.bat` with no arguments) and by `compare_all.bat` (rule 10,
`playground/PLAYGROUND_RULES.md` section 10).

### 6.6 Record drafts and the audit

A full box always gets a draft attempt when its `verdict.json` exists (any verdict). A quick box never does.
`failure_audit` needs the audit when the verdict is `FAIL`, `INCOMPLETE`, `BLOCKED`, `ERROR`, `UNKNOWN` or when it has a
flag (section 3.8). A `PASS` with no flags does not pause the queue.

---

## 7. Rules

Numbered. Each rule names its source and how it is enforced: `guard` (the code that stops it), `test` (a unit test,
named), `lint` (a lint, named), or `manual check`.

1. **Run the flow through `run_all.bat`, never through its Python directly, for a recorded result.** Source:
   `playground/PLAYGROUND_RULES.md` section 1. Enforced by: manual check. The queue calls `run_measured.bat`, which calls
   `run_all.bat`. A direct `run_flow.py` call writes no hardware record.
2. **Exit codes: 0 PASS, 4 FAIL, 3 INCOMPLETE or NOT_IMPLEMENTED, 1 ERROR, 2 environment missing.** Source: rule 2 of
   `playground/PLAYGROUND_RULES.md`. Enforced by: `flow_common.VERDICT_EXIT` (`flow_common.py` line 46) and the engine's
   `_verdict`; `check_integrity` C3 (exit codes propagate; the check is not part of the queue).
3. **Every run writes `verdict.json`; quick and full in their own folders.** Source: rule 3 and rule 5. Enforced by:
   `flow_common.write_verdict` and `Pipeline._verdict`; a crash outside the three caught exceptions does not (section 12,
   open point 1).
4. **Quick runs are smoke tests, never a verdict.** Source: rule 5. Enforced by: `"mode": "quick"` in `write_verdict`;
   `check_integrity` C5 (a `full` verdict must be `mode: full`), not run before the flow. Manual check for the README.
5. **Only the full run gets a recorded hardware record that can be cited; quick records are kept as evidence.** Source:
   `playground/run_measured.bat` header (record-only, the record lands next to `verdict.json`). Enforced by: the
   wrapper's `--playground` mode, which records into `<mode>/`.
6. **No timed window on battery.** Source: owner decision item 82 (`.ignore/owner_decisions.md`). Enforced by
   `Lanes.wait_ac` (`tools/runq/lanes.py` line 702) and the P3 check (`preflight.py` docstring).
7. **Quiet before a timed window.** Source: the queue's design (`lanes.py` module docstring, lane A). Enforced by
   `Lanes.quiet` (line 767). It is not a hard gate: after four failed tries the window runs anyway (`NOQUIET`).
8. **Cool before a timed window: below 47 C, or 50 min since the last window.** Source: owner decision item 61 (5).
   Enforced by `Lanes.cooldown` (line 696). The stable-start variant is opt-in (`--stable-start`); the module docstring
   says it is off by default (`tools/runq/lanes.py` lines 25-27).
9. **No measured-window heat from lane B: below-normal priority and a capped build while lane A cools.** Source: owner
   decision item 61 and the module docstring of `lanes.py` (lines 20-24). Enforced by `popen_flags` (line 353; test:
   `test_lane_b_runs_below_normal_priority`) and `env_for` (test: `test_builds_are_capped_only_while_lane_a_cools`).
10. **No CPU training and no CPU network inference.** Source: rule 14 of `playground/PLAYGROUND_RULES.md`; owner items
    123 and 124. Enforced by: the queue's CPU guard (`Lanes.cpu_guard`, line 848; tests `test_cpu_idea_is_blocked_and_no_box_starts`,
    `test_exemption_without_a_reason_does_not_exempt`, `test_missing_scanner_blocks_every_idea_and_no_override_reaches_it`
    in `tools/runq/tests/test_lanes.py`); the environment refusal (`env_refusal`; test `test_env_variable_refuses_to_start`);
    the lint `tests/lint/test_no_cpu_network_work.py`; and the flows' own `cpu_network_rule.py` for ideas 149 and later.
11. **A timed run waits for the GPU to be quiet, not only cool.** Manual check of the four quiet tries; enforced by
    `quiet` (line 767).
12. **Foreign load above the limit makes a measured record INVALID; a sample in a thermal pause does not count.**
    Source: `playground/PLAYGROUND_RULES.md` section 11 (a clean PASS needs a VALID hardware record), section 17 (line 387, foreign tools during a run), and the `run_measured.py` docstring. Enforced by
    `run_measured.main` (lines 762-795) and `check_during`. Tests: `test_heavy_sample_outside_a_pause_is_still_invalid`,
    `test_paused_heavy_sample_is_not_invalid` (`tools/bench/tests/test_run_measured_thermal.py`).
13. **A launch failure is not a valid result.** Source: `run_measured.py` docstring (exit 3, `NOT MEASURED`). Enforced by
    the launch branch (lines 791-793). Tests: `test_launch_failure_is_not_valid` (`tools/bench/tests/test_run_measured_launch.py`).
14. **Resume only with the same code.** Source: `playground/PLAYGROUND_RULES.md` section 8 (resume) and the pipeline
    docstring. Enforced by `_resume_basis` (`pipeline.py` line 606). Tests: `test_identical_code_is_accepted`,
    `test_scoped_resume_with_another_scoped_hash_is_stale` (`tools/bench/tests/test_integrity_scoped.py`);
    `test_unrelated_shared_edit_resumes_imported_edit_reruns` (`tools/bench/tests/test_pipeline_fingerprint.py`).
15. **A cosmetic change may resume stages, but only with a written reason.** Source: `pipeline.py` lines 123-125 and
    the docstring. Enforced by `cosmetic_reason` (line 251; test `test_cosmetic_override_is_recorded_and_needs_a_reason`).
16. **Quick hash skip: an unchanged idea is not run quick twice.** Source: owner decision item 61 (4). Enforced by
    `skip_reason` (line 558; test `test_quick_skipped_on_second_pass_and_tests_cached`).
17. **A failed build, pins or tests block the idea's lane-A runs.** Source: the queue's design (`lanes.py` module docstring).
    Enforced by `after` (lines 652-654; test `test_failed_tests_block_lane_a`).
18. **A failed quick run blocks its full run.** Source: `lanes.py` lines 663-668. Enforced by `after`; test
    `test_failed_quick_skips_full_and_untimed_failure_drops_later_stages`.
19. **Untimed stages must not be timed or GPU stages.** Source: `lanes.py` `TIMED_WORDS` (line 79), refused at queue
    parse (lines 145-147). Enforced by `parse_queue`; test `test_parse_queue_errors`.
20. **After a FAIL, INCOMPLETE, ERROR or a flagged result, the queue pauses for the agent audit.** Source: owner decision
    item 76; `.ignore/implementation/failure_audit_flow.md`. Enforced by `audit_gate` (line 799; tests
    `test_fail_pauses_lane_a_until_the_pending_file_is_deleted`, `test_no_audit_pause_only_writes_the_report`).
21. **The pause is between runs, never during a timed run.** Source: owner decision item 76. Enforced by the
    position of `audit_gate` after `WINDOW END` (lines 1012-1019). Manual check for any later change.
22. **Never record or apply a draft without reading it.** Source: `record_verdict.py` docstring; the queue prints
    `(the main session applies it without --dry-run and commits)`. Enforced by the queue using `--dry-run` only (line 784).
23. **No git, subagents, builds or tests while a timed stage runs.** Source: the notes-folder rule
    `no-git-or-agents-during-timing`. Enforced by manual check only (the notes name the reason: a git or an agent
    process on the machine makes the record INVALID).
24. **Never stop the queue by killing its parent.** Source: the notes-folder rule `never-kill-queue-parent`. Enforced by
    manual check.
25. **Before a new run chain starts, list the old ones.** Source: the notes-folder rule `check-stale-run-chains`.
    Enforced by manual check.
26. **Quick runs of every waiting idea come before any full run, and the owner sees the table first.** Source: section 14
    of `playground/PLAYGROUND_RULES.md` (last paragraph, "Quick runs first"); `.ignore/todo/queue.md` ORDER NOW. Enforced
    by manual check (the queue runs each idea's quick then full in queue order; it does not hold all full runs back).
27. **A new idea's flow ends BLOCKED, not PASS or FAIL, when a network stage is not on CUDA.** Source: section 14. Enforced
    by the flow's `cpu_network_rule.py` (for ideas 149 and later).
28. **Winning ideas are frozen.** Source: rule 13 of `playground/PLAYGROUND_RULES.md`; owner decision item 112. Enforced
    by manual check; the queue has no guard for it.
29. **Graduation of a clean PASS, and the owner is told afterwards.** Source: rule 11; owner decision item 122 (i). Enforced
    by manual check.
30. **Holes are reported, never a pass or fail criterion.** Source: owner decision item 113. Enforced by the gate specs
    (holes are in no criterion). Manual check.
31. **The measured window holds the timed-run lock, and an INVALID hardware record is flagged, never hidden.** Source: the owner's measured-window guards of 2026-11-18 (`tools/runq/lanes.py` module docstring, lines 38-44). Enforced by `Lanes.timed_window` (lines 891-914; `tools/runq/timed_lock.py`; tests in `tools/runq/tests/test_timed_lock.py`) and `Lanes.hardware_check` (lines 916-940), which writes `state/flags/<idea>__<mode>.HARDWARE_INVALID`. A full PASS graduates only when `graduate_if_clean.py` says clean, and by default the queue only checks (`Lanes.graduate_check`, lines 942-966; tests in `tools/runq/tests/test_graduate_if_clean.py`).

---

## 8. Worked examples

### 8.1 A quick run, a full run and a pause (log excerpt, `tools/runq/state/lanes.log`)

Idea 124, the window that produced the FAIL in section 8.4. Lines are copied; the paths are shortened to the idea name.
Lines of the queue's wait before the window come first.

```
2026-11-17T22:47:14 WINDOW END 124_occlusion_visible_part_lod quick
2026-11-17T22:47:14 cooldown check: GPU 37.0 C, 50.0 min left
2026-11-17T22:47:14 WAIT cooldown_s=0 (GPU 37 C below 47 C)
2026-11-17T22:47:15 quiet watcher try 1
2026-11-17T22:50:17 quiet watcher exit 0: QUIET after 181s
2026-11-17T22:50:17 WAIT quiet_s=182 (quiet)
2026-11-17T22:50:17 WINDOW START 124_occlusion_visible_part_lod full (NOSP_WAIT_COOLDOWN_S=0 NOSP_WAIT_QUIET_S=182)
2026-11-17T22:50:17 START A 124_occlusion_visible_part_lod full
2026-11-17T22:55:17 HEARTBEAT A 124_occlusion_visible_part_lod full elapsed 300 s, output 28760 bytes
2026-11-17T23:24:40 STALL? A 124_occlusion_visible_part_lod full: no new output for 1803 s
```

and the end of the same box, with the record, the audit and the pause:

```
2026-11-18T03:18:51 END A 124_occlusion_visible_part_lod full exit=4 seconds=16115
2026-11-18T03:18:51 WINDOW END 124_occlusion_visible_part_lod full
2026-11-18T03:18:52 RECORD 124_occlusion_visible_part_lod: record_verdict.py --dry-run exit 0, draft in <repo>/tools/runq/state/records/124_occlusion_visible_part_lod.txt (the main session applies it without --dry-run and commits)
2026-11-18T03:18:52 AUDIT 124_occlusion_visible_part_lod full: FAIL, 0 flag(s), first guess other, needs_agent_audit=True
2026-11-18T03:18:52 AUDIT PAUSE 124_occlusion_visible_part_lod full: lane A waits for the agent audit; delete <repo>/tools/runq/state/AUDIT_PENDING.json to resume
2026-11-18T03:28:52 AUDIT WAIT 124_occlusion_visible_part_lod: 600 s
2026-11-18T03:43:22 AUDIT RESUME 124_occlusion_visible_part_lod after 1470 s
```

Read it this way. The window started after a 0 s cooldown and a 182 s quiet check. The full run's 16 115 s is the
command's whole time, including the untimed stages. The `STALL?` line is a warning only. The output size stayed at 28 760
bytes from the 300 s heartbeat to about 9 900 s of the run (the heartbeats show this). Those times are 03:55 to 06:35 UTC,
inside the `train` stage (its `finished_utc` in `verdict.json` is 06:40 UTC). The pause ended after 1 470 s, when the
file was deleted.

### 8.2 A quick run that blocks its idea (log excerpt)

The same idea, on 2026-11-17, with its quick run ending in exit 1:

```
2026-11-17T15:59:02 START A 124_occlusion_visible_part_lod quick
2026-11-17T15:59:28 END A 124_occlusion_visible_part_lod quick exit=1 seconds=25
2026-11-17T15:59:28 BLOCKED 124_occlusion_visible_part_lod: quick run exit 1; its full run is skipped
2026-11-17T16:00:58 SKIP A 124_occlusion_visible_part_lod full: quick run exit 1
2026-11-17T21:55:52 SUMMARY blocked 124_occlusion_visible_part_lod: quick run exit 1
```

Its full run did not start. The queue's exit was 1 at the end (`DONE` followed the `SUMMARY` line). The fix is in the idea:
the quick run's own `verdict.json` (if one was written) and its box file under `tools/runq/state/boxes/` show the failure.
A later change to the idea's code gives a new quick hash, and the quick run runs again.

### 8.3 A measured record that is INVALID (excerpt, `playground/_output/124_occlusion_visible_part_lod/full/hardware_run.md`)

```
# Measured run: INVALID: measured under foreign load

- command: `cmd /c call <repo>\playground\124_occlusion_visible_part_lod\run_all.bat`
- started 2026-11-18T03:50:25+00:00, ended 2026-11-18T08:18:50+00:00, 16106 s; command exit code 4
- mode: record-only; wrapper exit code 4
```

and the sample rows that were over the 8 % limit (`hardware_run.json` `samples`; 3 of 131 samples):

```
during #42  2026-11-18T05:16:56Z  17.3 %  top: three foreign processes at 113.5, 105.8 and 26.4 % of a core  GPU 35.0 C  SM 210 MHz  reasons 0x0000000000000001
during #55  2026-11-18T05:43:47Z   8.4 %  GPU 34.0 C  SM 1245 MHz
during #69  2026-11-18T06:12:56Z  16.0 %  GPU 33.0 C  SM 1245 MHz
```

(The process names are in the record; this excerpt gives only the shares.)

Read it this way. The record's status is INVALID because counted samples were above the 8 % limit of this machine
(`load_limit_pct` 8.0). The P6 after-run check was PASS and the thermal guard paused nothing (`paused_s` 0). The flow's
verdict is still written (`verdict.json`, FAIL, exit 4). A FAIL verdict with an INVALID record is a valid FAIL result of
the flow, but the timings of that run may not be cited (rule 12). `owner_decisions.md` item 120 records this run.

The marker file `hardware_run.LOAD_INVALID` in the same folder holds the list of samples over the limit (the first
line begins `foreign load during #1 3.7 % / during #2 3.4 % ...`).

### 8.4 The verdict file (`verdict.json`, idea 124)

The field table is in section 5.9. The key lines are:

```json
{
  "idea": "124_occlusion_visible_part_lod",
  "verdict": "FAIL",
  "exit_code": 4,
  "passed": 1,
  "total": 3,
  "mode": "full",
  "dataset": null,
  "report": "09_summary/gate_summary.md",
  "finished_utc": "2026-11-18T08:18:42+00:00"
}
```

The verdict is written when the flow ends, before the wrapper writes its record. The `finished_utc` (08:18:42) is about
8 s earlier than the record's `ended_utc` (08:18:50), which is the wrapper's end sample.

### 8.5 The queue line and the todo line of idea 147 (the variant of idea 121)

The human queue (`.ignore/todo/queue.md`, line 196) is a checkbox list, not the file `lanes.py` reads (section 4.2 is that
format). Its line for the idea (ticked on 2026-11-19, when the idea graduated):

```
- [x] 147_one_mesh_table_normal_bins (121 fixed), quick then full (1-1.5 h) ==> DONE: PASS 3/3, audited, graduated 2026-11-19
```

The todo entry it points to (`.ignore/todo/todo.md`, line 33, shortened):

```
- [x] 🔥 **HIGH PRIORITY** 🆕 **one-mesh-table-normal-bins** (owner order 2026-11-17, owner_decisions items 115 and 119; idea 147, variant of idea 121 on idea 145's table; plan `plan_one_mesh_table_normal_bins.md`): idea 145's table lookup + per-group normal-bin ranges ...
```

The queue file the lanes queue reads is not a file in the repository (the launch passes its path). The line above is the
human record. The `--quick-only` flag is the form the queue reads (section 4.2). The quick box of 147 is the first thing a run
of it does: `START A 147_one_mesh_table_normal_bins quick`, then `WINDOW START` with the two waits, then the flow.

### 8.6 The record draft (`tools/runq/state/records/124_occlusion_visible_part_lod.txt`, first lines)

```
[would add] <repo>\.ignore\owner_decisions.md
    120. **Result, idea 124 (2026-11-18): FAIL 1/3.** FAIL 2026-11-18 (full run): FAIL, 1/3 tiers pass ...
      Hardware record INVALID: measured under foreign load (load samples #42, 55, 69 over the 8 % limit ...
```

Read it this way: `[would add]` lines are targets; the indented text is the entry. The main session reads it, edits
it if needed, and applies it. The first target is `.ignore/owner_decisions.md`, and the entry it proposes is numbered 120 (the next free item).

### 8.7 A stopped run and what it leaves (the log of 2026-11-17)

The queue was started and stopped several times. `lanes.log` shows the tell-tale: a `quiet watcher try` with no exit line
and then a new `RUN` line:

```
2026-11-17T01:28:37 WAIT cooldown_s=1 (GPU 39 C below 47 C)
2026-11-17T01:28:37 quiet watcher try 1
2026-11-17T02:06:23 RUN 17 idea(s): 144_structure_kmeans_density, 128_direction_keyed_structure_swap, ...
```

The log has no line between the two. The 38 minutes of the gap and the reason for the restart are not in the file.
Section 10.2 says what a stopped run leaves behind.

---

## 9. Checklist

Use this list for one queued idea, from the queue file to the verdict. Tick each line.

**9.1 Before queueing**

- [ ] The idea folder has `run_all.bat`, `scripts/run_flow.py`, `configs/`, and, when it has C++, `cpp/build_tool.bat`.
- [ ] `NOSP_ALLOW_CPU_TRAIN` is not set in the shell that starts the queue (`echo %NOSP_ALLOW_CPU_TRAIN%` shows nothing).
- [ ] The idea has no CPU network work, or each hit has a `cpu_network_work` entry with a reason in a `configs/*.json` file.
- [ ] The config pins are filled and match their files (`pin_config.py`; the queue's pins box checks them).
- [ ] The quick run of the idea is done and audited before any full line (`playground/PLAYGROUND_RULES.md` section 14, last paragraph, "Quick runs first").
- [ ] `python tools/runq/lanes.py <queue file> --plan` prints the expected boxes and no `BLOCKED` or `WOULD BLOCK`.
- [ ] No other queue, no run chain and no `run_measured` process is alive (section 10.1).
- [ ] The laptop is on AC power, with the power plan the registry names.
- [ ] Nothing else heavy runs on the machine; no git or agent work during a timed stage (section 7, rule 23).

**9.2 While the queue runs**

- [ ] `lanes.log` gets a `START` and an `END` line for each box; a `START` without an `END` means the box is still running or was stopped.
- [ ] `cooldown check` lines fall; the `WAIT cooldown_s` line appears before each window.
- [ ] `quiet watcher exit 0: QUIET after ...` appears before each window (or `NOQUIET` is logged).
- [ ] `HEARTBEAT` lines keep coming during a window; `STALL?` lines are read but are not a failure.
- [ ] After each full run: `RECORD` line, `AUDIT` line, and, when there is `AUDIT PAUSE`, the agent audit is done and `AUDIT_PENDING.json` is deleted by the main session.

**9.3 After a full run**

- [ ] `playground/_output/<idea>/full/verdict.json` exists and its `mode` is `full`.
- [ ] `hardware_run.md` says `VALID`. If it says `INVALID`, the run's timings are not cited (rule 12).
- [ ] `failure_audit.md` was read.
- [ ] The `records/<idea>.txt` draft was read, then applied by hand (not by the queue), and committed by the main session.

**9.4 Field check of the record (idea 124, full)**

- [ ] `status`: `INVALID: measured under foreign load` (not VALID).
- [ ] `load_limit_pct`: 8.0.
- [ ] `check_during`: FAIL, with the sample list.
- [ ] `launcher_waits`: `cooldown_s` 0.0, `quiet_s` 182.0.
- [ ] `pin`: `child_affinity_mask` `0x30` (cores 4 and 5).
- [ ] `thermal`: guard on, 78 and 47 C, 0 pauses.

**9.5 Files that must exist after a full run**

- [ ] `verdict.json`, `state.json`, `hardware_run.json`, `hardware_run.md`, `failure_audit.json`, `failure_audit.md`.
- [ ] `NN_<stage>/` folders for each stage the flow ran, with logs.
- [ ] No `hardware_run.LAUNCH_FAILED` unless the command never started.
- [ ] `hardware_run.LOAD_INVALID` exists only for an INVALID run.

**9.6 Before the next lane-A run**

- [ ] The pending audit file is gone (`tools/runq/state/AUDIT_PENDING.json`), or the queue is paused on purpose.
- [ ] The next idea's code hash is compared with the last quick hash (`SKIP A ... code hash equals` tells you).

**9.7 The record draft**

The draft is `tools/runq/state/records/<idea>.txt`. Its lines are `[would add] <target file>` followed by the entry.
The targets are, in order: `.ignore/owner_decisions.md`, `doc/ideas/catalog.json` (the gate note), `.ignore/todo/todo.md`
(the entry's RESULT line), the idea's plan (`Execution log`), `02_VERDICTS.md` (one table row, in both handoff copies) and
`11_STATE_AT_STOP.md` (one note, in both handoff copies) (`record_verdict.py` docstring, lines 6-17).

---

## 10. Common mistakes and their fixes

| Mistake | What happens | Fix | Source |
|---|---|---|---|
| Running git, a subagent, a build or a test during the timed stage | the foreign load sample is above the limit, the record is INVALID | wait for the cooldown; queue the work for after the window; say so before starting | notes-folder rule `no-git-or-agents-during-timing`; record of idea 124 |
| A long untimed stage on the CPU during a window (training, ONNX on CPU) | the run's load sample is over the limit and the CPU work costs the run | move the network work to the GPU (rule 14); the check covers every stage of the command | owner decision items 123 and 124; `run_measured.py` lines 762-763 |
| Killing the queue's parent process | the session that started the queue can die with it | kill only the `lanes.py` process and its tree (section 10.1) | notes-folder rule `never-kill-queue-parent` |
| Starting a second run chain while an old one is alive | two heavy runs at once; both records INVALID (as the notes-folder rule describes) | list the run processes first (section 10.1) | notes-folder rule `check-stale-run-chains` |
| Starting a timed window on battery | the wrapper's P3 check records FAIL, and load samples on battery are not comparable | the queue waits for AC (`WAIT battery`); plug in and start again | owner decision item 82; `lanes.py` `wait_ac` |
| Setting `NOSP_ALLOW_CPU_TRAIN=1` for a real run | the queue refuses to start (exit 2, `REFUSED`) | unset it; use the GPU | `lanes.py` `env_refusal`; rule 14 |
| Expecting a lane-B box to run during the audit pause | nothing runs; the queue waits | the pause is the whole queue; the main session deletes `AUDIT_PENDING.json` | `lanes.py` `audit_gate` |
| Expecting the queue to block a full run after a full ERROR | the full run's ERROR does not block anything; the queue exit stays 0 | read `END A ... exit=1` and the `AUDIT` line | `lanes.py` `after` |
| Editing shared code and expecting old stages to resume | the stages that import the changed module re-run; others resume | a change in an imported `_shared` module re-runs the flow; use `--from` only on purpose | `pipeline.py` `_resume_basis` |
| Changing parameters and expecting resume | the whole state is reset; every stage re-runs | intended; check `config_fingerprint` | `pipeline.py` `_same_config` |
| Using `--only` and reading its exit code as a verdict | an INCOMPLETE or FAIL in `--only` mode returns 0 | read the console line `--only <stage>: INCOMPLETE ...` | `pipeline.py` `_verdict` (open point 2) |
| Citing the timings of an INVALID record | the numbers include foreign load | rerun the timed stages (`run_measured.py --rerun-timed-only`) or wait for a clean run | rule 12; `run_measured.py` `--rerun-timed-only` |
| Forgetting `--measured-args` when starting the queue | no thermal guard and no pinning in the windows | start with `--measured-args "--thermal-guard --pin-cores 4,5"` (the launch used in 2026-11-17) | owner decision item 64 (4); goal file line 15 |
| Using `--untimed` with a stage named `score` or `summary` | the queue refuses the line at parse time (exit 2) | put the stage in the timed window | `lanes.py` `TIMED_WORDS` |
| Reading a `PIN ... no rule` line as a block | the line is from before the fix; the current code does not block on `no rule` | read `pin_problems` (`lanes.py` lines 253-265) | owner notes in `lanes.py` lines 261-263 |
| A quick run that fails for a missing build | the idea is blocked; its full run never starts | build the tool first (the build box does this when it is queued) | `lanes.py` `boxes_for`; `build_skip_reason` |
| Starting a second window while `state/TIMED_RUN.lock` is held by a live run | the second window waits and logs `WAIT timed lock held by ...`; nothing starts beside the first run | wait for the lock to go; do not delete it by hand while its process lives | `lanes.py` `timed_window`; `tools/runq/timed_lock.py` |

### 10.1 Stopping a run safely

1. **Look first.** Read the queue's last lines: `tail` of `tools/runq/state/lanes.log`. A `START` with no `END` is the
   box that is running.
2. **List the processes.** Use the `stop-run-chain` skill (its script is named in the notes-folder rule
   `check-stale-run-chains`; it was not opened for this chapter). The rule in the notes is: select the processes whose
   command line matches `tools/runq/lanes\.py`, and kill those PIDs with `taskkill /T /F`. Re-list afterwards.
3. **Never the parent.** The parent of the `lanes.py` process can be the desktop session's shell. Killing it ends the
   session (notes-folder rule `never-kill-queue-parent`).
4. **Background shells.** A background shell started by the session is not killed by stopping its tool (`TaskStop` does not
   kill child processes, notes-folder rule `check-stale-run-chains`). Use the process list to find them.
5. **Watchers.** The quiet watcher (`watch_quiet_gpu.ps1`) is a child of the queue. The silent watcher of a session is a
   background shell; end it the same way.
6. **Ctrl+C in the queue's own console.** `System.run` kills the box's tree with `taskkill /T /F` and then the queue stops
   with an interrupt (`lanes.py` lines 454-456). This is the only stop that cleans the box up.

### 10.2 What a stopped run leaves behind

| Left behind | Where | Effect on a restart |
|---|---|---|
| `START` line without `END` | `lanes.log` | nothing; the box runs again only if the queue is started again and the skip rules say so |
| the box's partial output | `tools/runq/state/boxes/<idea>__<box>.txt` | appended to on the next run of the box |
| `hashes.json` for the boxes that finished | `tools/runq/state/hashes.json` | a quick run stopped before its end has no new hash; the next start runs it again |
| `hardware_run.json` of the older run, and the `.md` | the mode folder | not replaced until the next run ends; a stale `VALID` or `INVALID` can remain |
| `hardware_run.thermal.jsonl` | the mode folder | deleted when the next run starts |
| stage folders and `state.json` of the flow | `_output/<idea>/<mode>/` | the next run resumes the stages whose records are valid |
| `verdict.json` of the older run | the mode folder | it is not removed; a stopped or crashed run can leave the previous verdict in place (open point 3) |
| `AUDIT_PENDING.json` | `tools/runq/state/` | ignored by a new queue; a new audit overwrites it (section 3.8) |
| `.gitignore` | `tools/runq/state/.gitignore` | the only tracked file of the folder: it holds `*` and `!.gitignore`, so the state is never committed | none (a fixed file) |
| the `run_measured` markers | the mode folder | the stale ones of this mode are deleted at the start of the next run (`run_measured.py` lines 683-687) |

---

## 11. Watching a run without disturbing it

* **Read the log, do not poll with new commands.** The log is plain text. Read its tail: `tail -n 20 tools/runq/state/lanes.log`.
  One read is cheap. Repeated `git status` or repeated builds are not (notes-folder rule `no-git-or-agents-during-timing`).
* **Use one silent watcher, not a stream of messages.** The notes-folder rule `no-git-or-agents-during-timing` describes
  it: one background shell that writes heartbeats to a file and exits only on the run's end, an error, a stall or a
  duplicate GPU process. The queue's own `HEARTBEAT` and `STALL?` lines are the same information.
* **Do not start an agent during a timed stage.** Agents read the disk and burn CPU. The load sampler sees them as
  foreign load, and the record lists them in each sample (section 5.5).
* **The sample table is the truth for load.** Read the `during #n` rows of `hardware_run.md` after the run, not during it.
* **Expect the quiet watcher to be quiet.** While the queue waits for quiet, it prints one heartbeat line every 30 s
  (`watch_quiet_gpu.ps1` line 33); that is the watcher, not the run.
* **Expect long gaps in the log.** A full run writes only `HEARTBEAT` lines (one per 5 min) and `STALL?` lines (one per
  30 min when the output does not grow). Output files of the flow grow when a stage writes them.
* **Plan with the time table.** Section 5.8 gives the usual durations.

---

## 12. Open points

These are points where the files disagree, where the code does not do what a rule says, or where the answer is not in the
files. Each one is a fact the reader should check before relying on the chapter.

1. **An uncaught exception leaves no verdict.** `Pipeline.run` catches only `GateFailed`, `Incomplete` and `fc.StepFailed`
   (`playground/_shared/pipeline.py` lines 515-522). Any other exception (a `KeyError`, an `OSError` outside `fc.run`) ends the
   process with a Python traceback and no `verdict.json`. `playground/PLAYGROUND_RULES.md` section 3 says a crashing stage
   gets an `ERROR` verdict "for free". The code does not do that for every exception. Not verified by a run.
2. **`--only` reports INCOMPLETE and FAIL as exit 0.** `Pipeline._verdict` returns 0 for every verdict except `ERROR` when
   `--only` is set (`pipeline.py` lines 559-561). An untimed box that ends INCOMPLETE is therefore `END B ... exit=0` in
   `lanes.log`, and the queue's `WARN` line (for a non-zero untimed exit) does not appear. The untimed stage's real verdict
   is only on the console.
3. **A stale `verdict.json` is not removed before a run.** No code deletes `verdict.json` (checked: the only deletions are
   the wrapper's markers and its thermal log, `run_measured.py` lines 685-690). One exception: when the static integrity check finds a BROKEN idea, `--write-verdict` renames the old `verdict.json` to `verdict.superseded-<stamp>.json` first (`integrity.py` lines 553-557). A flow that crashes outside the caught
   exceptions (open point 1) leaves the previous verdict. The queue's `RECORD` line then drafts it, and the `AUDIT` line
   reads it.
4. **The load check covers the whole command, not only the timed stages.** `run_measured.py` samples the whole process
   (`monitor.start()` at line 741 and `monitor.stop()` at line 756, around the command). Owner decision item 120 records that the
   INVALID sample of idea 124 came during its untimed `train` stage. Whether an untimed stage should count is a design
   question for the owner; the code counts it.
5. **The default foreign-load limit differs between the docstring and the code.** `tools/bench/preflight.py` module docstring
   (P4) and the `--max-cpu-load` help text (line 483) say 15 %. `DEFAULT_MAX_CPU_LOAD` is 8.0 (line 62). The registry gives
   8 for the AMD laptop and 15 for the Intel laptop. The code uses the registry value, then 8.0 for an unknown machine.
6. **The log's times are local, the record's times are UTC.** `Lanes.log` uses `datetime.fromtimestamp` without an offset
   (`lanes.py` line 489). The records use UTC (`run_measured.py` `_utc`, line 94). Idea 124's window started at `22:50:17` in the log and
   its record starts at `03:50:25+00:00`. From these two lines the local clock is 5 hours behind UTC on the machine that
   wrote the log. This is an inference from two lines. On 2026-11-19 the machine's own clock showed EST (UTC-5) with `date`, which agrees.
7. **Quick runs first is not enforced by the queue.** The rule (section 14 of `PLAYGROUND_RULES.md`, and `queue.md` ORDER
   NOW step 1) asks that every waiting idea's quick run comes before any full run. `lanes.py` runs each idea's quick then
   full in queue order (`Lanes.run`, lines 852-889). The order of the file decides it. Manual check.
8. **Owner decision item 125 is in `owner_decisions.md` now (checked 2026-11-19; the file runs to item 155).** A commit message of the build wave says "owner item
   125 to write". When this chapter was first written, the file ended at item 124.
9. **Old `PIN ... no rule` lines are in the log.** Lines from 2026-11-16 21:26 list `no rule` pins as blocks. The current
   `pin_problems` (`lanes.py` lines 247-251) leaves `no rule` out, with a comment that says why. The log is not
   rewritten, so the reader sees both behaviours.
10. **The word `BLOCKED` has two meanings.** In `lanes.log`, `BLOCKED <idea>` is a queue decision: no more boxes for that
    idea. In a flow's text it is part of an `INCOMPLETE` detail (`Incomplete("BLOCKED: ...")`, idea 147 `score` stage).
    Neither changes the other's exit code.
11. **Exit code 3 is ambiguous at the queue.** `OK_QUICK_EXITS` is `(0, 3, 4)` (`lanes.py` line 70). `run_measured.py`
    also returns 3 for a command that could not be launched (lines 753, 793). A quick box that never started is therefore
    taken as OK and its hash stored. In practice `cmd /c call` always launches, so this is an edge case, not verified.
12. **The `NOSP_THERMAL_LOG` path is the mode folder, but the thermal guard can also write `thermal_pauses.jsonl`.** Only
    when no log path is given (`thermal.guard(default_log=...)`, `pipeline.py` line 480). Under `run_measured.py` the
    path is always given, so this file does not normally appear. Not verified by a run.
13. **Pins and the build are checked by their own rules, not by the queue's skip rule alone.** `build_skip_reason` returns
    "build" when a config names a tool with no pin, or when no config names a tool (`lanes.py` lines 207-213). An idea
    with `cpp/build_tool.bat` and no tool config is rebuilt every time. Intended, but not written down.
14. **The stop script's path (resolved 2026-11-19).** The notes-folder rule names
    `~/.claude/skills/stop-run-chain/stop_run_chain.ps1`. On 2026-11-19 that file exists (with its `SKILL.md`), so the two agree. This chapter still did not run it.
15. **`WAIT battery` and `AC back` have no line in the current log.** The rule is in `lanes.py` (`wait_ac`), and item 82
    says it was built on 2026-11-17, but the log shows no such line. Whether it has ever triggered is not in the files.
16. **The quiet watcher's `$GpuMax` default is 5 %, and the queue does not pass it.** `watch_quiet_gpu.ps1` line 4 sets
    `GpuMax` 5.0 and the queue's call passes only `-Need`, `-Threshold` and `-LimitMinutes` (`lanes.py` lines 474-476).
    The default applies. Stated for completeness.
17. **Quick runs' records are VALID or INVALID too, but nothing reads them.** The 124 quick record is `VALID`. The queue
    does not read it, and the rules say quick results never go into a README. Not an error; a reading note.
18. **Statements from the chapter that were not run.** Nothing in this chapter was executed. The line numbers were read
    from the files as they stood on 2026-11-18 and checked again on 2026-11-19; a later edit can move them. The unit test names are from the test files
    and were not run.
19. **The launch flags of the current queue are known only from a goal file.** `.ignore/context/goal_2026-11-17.md` line 15
    gives the flags used on 2026-11-17. The flags of the queue running on 2026-11-18 are not in a file in the repository.
    The `NOSP_WAIT`, `pin` and `thermal` fields of the records show what was in effect for the 124 run.
20. **`lanes.py` changed after this chapter was first written.** On 2026-11-19 it had 1 082 lines. It added the timed-run lock, the hardware check, the graduation check and the `--auto-graduate` flag (module docstring, lines 38-44; `Lanes.timed_window`, `Lanes.hardware_check`, `Lanes.graduate_check`). Sections 3, 5.1 to 5.3, 6.4 and 7 were updated for them, and every `lanes.py` line number in this chapter was moved to the 2026-11-19 file. A later edit of `lanes.py` moves them again.
