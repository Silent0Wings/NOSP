# Chapter 4. The kinds of run and the rules around them

This chapter covers every kind of run in the playground workflow, who may start each one, what it may and may not
prove, and the rules that keep timed numbers valid. It also covers the thermal rules, the idle-time rules, the
power rules, and a decision table for "may I do X right now?". The chapter is written so that a reader who has never
seen the repository can run the queue, read the records, and decide what is allowed, using this text alone.

Every statement names its source as `path`, `path:line`, or `path (function or section)`. Where a rule exists only in
the notes folder or only in an owner decision, the source says so. Where two sources disagree, or a rule has no code
behind it, the statement is listed in section 10 (Open points).

Sources used in this chapter, short names:

| Short name | Full path |
|---|---|
| Rules | `playground/PLAYGROUND_RULES.md` |
| Lanes | `tools/runq/lanes.py` |
| Wrapper | `tools/bench/run_measured.py` |
| Preflight | `tools/bench/preflight.py` |
| Thermal | `playground/_shared/thermal.py` |
| Pipeline | `playground/_shared/pipeline.py` |
| Watcher | `.ignore/context/tools/watch_quiet_gpu.ps1` |
| Decisions | `.ignore/owner_decisions.md` (items are cited by number, or by line when the number is local to a round) |
| Todo | `.ignore/todo/todo.md` |
| Queue | `.ignore/todo/queue.md` |
| Agents | `.agents/AGENTS.md`, `.agents/parallel_prompt.md` |
| Notes | the notes folder named in the brief (`MEMORY.md` and its files) |
| Hardware | `.ignore/HARDWARE_ENVIRONMENT_WARNING.md` |
| Machines | `.ignore/benchmark_results/machines.json` |

---

## 1. Purpose

A timed run is the only way this project produces a verdict that a reader can trust. A verdict is only as good as
the machine it ran on, the load that ran beside it, and the heat in the GPU. The rules in this chapter protect those
conditions. They also say which runs are allowed to happen at all, so that the machine is not spent on work that
cannot change a decision. Six kinds of work exist: unit tests and tool self-checks, pre-checks, quick runs, full
(timed) runs, untimed stages inside a flow, and re-runs with resumes. Each has its own rules, and the timed rules
apply to the two kinds that are measured (the quick run and the full run).

---

## 2. The map

### 2.1 The six kinds of work and what each one may prove

```mermaid
flowchart LR
    K1["1 Unit tests and tool self-checks"] --> P1["Proves code works. No numbers used."]
    K2["2 Pre-check"] --> P2["Proves room to win. Not a verdict."]
    K3["3 Quick run"] --> P3["Proves wiring on small inputs. Not a verdict."]
    K4["4 Full timed run"] --> P4["The only source of a verdict."]
    K5["5 Untimed stages in a flow"] --> P5["Prepares inputs. Never timed."]
    K6["6 Re-runs and resumes"] --> P6["Repeats a stage or a run under fixed rules."]
    K3 -.->|"gates the full run"| K4
    K2 -.->|"decides whether a run is queued"| K4
    K5 -.->|"resumed by"| K4
```

Sources: kinds 1 to 6 are defined by `playground/PLAYGROUND_RULES.md` sections 3, 5, 8, 9 and 14 and by
`tools/runq/lanes.py` (lane A and lane B, docstring lines 2 to 36).

### 2.2 The queue: lane A (measured window) and lane B (everything else)

`tools/runq/lanes.py` is a two-lane scheduler. Lane A holds the measured window: one idea at a time, nothing else
heavy beside it. Lane B holds CPU-only boxes (builds, pins, tests, untimed stages), and runs while lane A is idle
or cooling. Source: `tools/runq/lanes.py` (docstring lines 6 to 19).

```mermaid
flowchart TD
    S(["Queue start: CPU network guard runs once for all ideas"]) --> G1["CPU network guard (cpu_guard)"]
    G1 -->|"hit, not exempted"| BL["BLOCKED: none of its boxes start"]
    G1 -->|"clean"| B1["Lane B: build, pins, tests (drain_b)"]
    B1 -->|"any fails"| BL
    B1 --> B2["Lane B: untimed stages, if listed"]
    B2 --> CD["Cooldown (cooldown)"]
    CD -->|"GPU below 47 C, or 50 min since last heavy run"| AC["Wait for AC power (wait_ac)"]
    AC --> QC["Quiet check (quiet, up to 4 tries)"]
    QC --> WIN["Measured window under TIMED_RUN.lock: run_measured.bat"]
    WIN --> HW["Hardware check: an INVALID record writes a flag file"]
    WIN --> REC["Record draft, full runs only (record_verdict.py --dry-run)"]
    REC --> GC["Graduation check after a full PASS (applies only with --auto-graduate)"]
    WIN --> QB{"Quick run and it blocked the idea?"}
    QB -->|"yes"| AUD["failure_audit.py report"]
    REC --> AUD
    AUD --> NA{"needs_agent_audit?"}
    NA -->|"yes, pause on"| PAUSE["Audit pause: wait until AUDIT_PENDING.json is deleted"]
    NA -->|"no"| NEXT(["Next box or next idea"])
    PAUSE --> NEXT
    QB -->|"no"| NEXT
```

Source: `tools/runq/lanes.py` `run()` (lines 969 to 1031), `cooldown()` (696 to 749), `wait_ac()` (751 to 765),
`quiet()` (767 to 781), `record()` (783 to 797), `audit_gate()` (799 to 827).

### 2.3 Inside one measured window

```mermaid
sequenceDiagram
    participant L as lanes.py
    participant W as run_measured.bat and run_measured.py
    participant P as preflight.py
    participant F as Flow (run_all.bat, run_flow.py)
    participant T as Thermal guard
    participant R as Hardware record
    L->>L: cooldown done, AC confirmed, quiet confirmed
    L->>W: start with NOSP_WAIT_COOLDOWN_S and NOSP_WAIT_QUIET_S
    W->>P: preflight P1 to P4 and P6 (before launch)
    P-->>W: PASS, WARN or FAIL per check
    W->>F: run the flow (record-only by default)
    loop every 120 s
        W->>W: foreign CPU load sample and one GPU reading
    end
    F->>T: thermal.between before each stage
    T-->>F: go on, or pause until below 47 C
    F-->>W: exit code (0, 1, 2, 3 or 4)
    W->>W: NVIDIA reading after the run, then one last load sample
    W->>R: write hardware_run.md and hardware_run.json
    W-->>L: exit code of the flow (record-only) or 6 (enforced and invalid)
```

Sources: `tools/bench/run_measured.py` (docstring lines 14 to 66; `main()` lines 592 to 800), `tools/bench/preflight.py`
(P-check list, lines 13 to 34; `check_during()` line 261), `playground/_shared/pipeline.py` (line 480 to 482, the
thermal call before each stage).

### 2.4 Thermal guard states during a run

```mermaid
stateDiagram-v2
    [*] --> Cool
    Cool --> Hot: reading at or above 78 C, or a thermal slowdown bit
    Hot --> Paused: pause_start logged
    Paused --> Paused: poll every 60 s, still hot
    Paused --> Resumed: reading below 47 C and no thermal bit
    Paused --> TimedOut: 14400 s passed
    Resumed --> Cool: pause_end logged, paused time not timed
    TimedOut --> Cool: pause_end logged with timed_out true
    Cool --> [*]: flow ends
```

Source: `playground/_shared/thermal.py` (`Guard.check`, `Guard.hot`, constants lines 39 to 42, bits lines 49 to 50).
The guard is off unless `NOSP_THERMAL_GUARD=1` (`thermal.py` line 213, `enabled()`).

### 2.5 The state of the machine: which state allows what

```mermaid
stateDiagram-v2
    [*] --> NothingRunning
    NothingRunning --> Cooldown: lane A has a box to run
    Cooldown --> AcWait: GPU below 47 C or 50 min passed
    AcWait --> QuietCheck: on AC
    QuietCheck --> Window: quiet, or 4 tries used
    Window --> Cooldown: next lane A box (after a heavy run)
    Window --> AuditPause: full run or blocked quick run needs an agent audit
    AuditPause --> Cooldown: AUDIT_PENDING.json deleted
    Window --> NothingRunning: queue empty
    Cooldown --> NothingRunning: queue empty
```

Sources: `tools/runq/lanes.py` `run()` and `audit_gate()`. The decision table in section 6.2 gives the same states as
a table of allowed actions.

---

## 3. Step by step

Each kind below has the same parts: purpose, when allowed, who starts it, what it may prove and may not prove,
typical duration, what must happen before and after, the steps, what can go wrong, and the rules that apply.

### 3.1 Kind 1: unit tests and tool self-checks

**Purpose.** Show that code, a lint, or a tool does what its tests say. A unit test never produces a result that goes
into a README, a todo entry, or a verdict.

**When allowed.** Any time nothing is being timed. Small tests only: a smoke-sized test, a lint, a single idea's test
folder. Anything that trains, collects data, benchmarks, or times is a run, not a test, and waits for its own kind.
Source: the notes file `build-only-no-heavy-runs.md` (build the whole idea, audit it, run only small or fast unit
tests; smoke-sized CTests are fine). Parallel use: lints, unit tests and bit-exact
checks may run in parallel; CPU-bound and timing-sensitive tests run one at a time (notes file
`parallel-only-invariant-tests.md`).

**Who starts it.** The main session only. Workers may not run builds or tests: `.agents/parallel_prompt.md`
(directive table, line 58: worker sub-agents are "STRICTLY FORBIDDEN from running build scripts or tests"; and the
division of labour, lines 84 to 88). Lane B of the queue also runs tests, but the queue is the main session's tool.

**What it may prove.** That code behaves as its tests say, and that a tool passes its self-check. It may not prove a
speed, a gate decision, or a verdict.

**Typical duration.** Seconds. In a recorded queue pass, a single idea's test box took 5 s (`tools/runq/state/lanes.log`,
line for `tests` of idea 156, 12:45:39). Idea 149 has 34 test functions in `playground/149_gpu_resident_visibility/tests/` (counted 2026-11-19; the README gives no count); idea 146 has 56 now (45 when built, `.ignore/owner_decisions.md` item 119); idea 147 has 20; idea 148 has 19 (item 119).

**Before.** Confirm that no timed window is open: no `WINDOW START` without its `WINDOW END` in `lanes.log`, and no
`run_measured` process (see section 3.7, rule T-06).

**Steps.**

1. Pick the folder: `playground/<idea>/tests`, or the lint under `tests/lint/`, or the tool self-check.
2. Run the test. Lane B form, for one idea:
   `tools/training/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider playground/<idea>/tests`
   with `PYTHONDONTWRITEBYTECODE=1` (`tools/runq/lanes.py` `boxes_for`, lines 336 to 337).
3. Build a tool only through its own script: `playground/<idea>/cpp/build_tool.bat` (lane B `build` box,
   `boxes_for` line 333). The build is skipped when every config's tool exists and its sha256 equals the config's
   pinned `tool_sha256` (`build_skip_reason`, lines 217 to 227).
4. A tool self-check is a stage of the flow: 149's `tool` stage runs "the tool at its pin, then its self-check"
   (`playground/149_gpu_resident_visibility/scripts/run_flow.py`, module docstring, stage list).
5. Skip rule for the tests box: skipped when the hash of `scripts/`, `tests/` and `configs/` equals the hash of the last
   passing pass (`skip_reason`, lines 562 to 566; state file `tools/runq/state/hashes.json`, key `tests`).

**What can go wrong.** A failing test blocks every lane-A run of that idea (`after()`, lines 650 to 654: a failed build,
pins or tests box sets `blocked`, and the idea's runs are skipped). A test that writes bytecode or cache files into the
repo is a file change; use `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`.

**Rules that apply.** T-06 (no heavy work during a timed window), I-03 (what the idle window may hold), the build-only
rule (notes `build-only-no-heavy-runs.md`), and rule 9 of `playground/PLAYGROUND_RULES.md` (no fake data in any test
output that reaches a gate).

### 3.2 Kind 2: the pre-check (room to win)

**Purpose.** Answer, before any full run is queued, three questions: is there room to win against the gate, which
stages run a network and how long they take, and which of the four failure sources could sink the idea. A pre-check is
never a verdict. Its numbers are indicative until they are re-measured on a quiet machine.

**The four failure sources (the pre-run check for every learned idea).** Owner decision item 114 (`.ignore/owner_decisions.md`,
item 114): (1) the wrong model for the data, (2) thin or poor training data, (3) a slow inference format (not the
fastest native or quantised form), (4) CPU inference for work that happens on the GPU. The plan of a learned idea must
answer all four before a full run. Enforcement: manual check (todo `shared-headroom-precheck`, named in item 114).
Related rule: `ml-inference-speed` skill (the runtime path gets the skill's pass before a full run; notes file
`inference-check-before-queue.md`).

**Forms a pre-check takes in this repo.**

| Form | Where it lives | What it measures | Example |
|---|---|---|---|
| In-flow headroom audit | `playground/_shared/stages.py` `headroom_audit()` (lines 62 to 78) | runs `nosp_headroom_audit.exe`; exit 5 means "nothing to learn"; with `stop_if_nothing_to_learn` it raises `GateFailed` (FAIL) | parses "oracle gain vs best constant cell" into `audit_oracle_gain_vs_const_pct` |
| Measured pre-check mode of the idea's tool | the tool's `--mode precheck`, driven by `playground/<idea>/scripts/precheck.py` | GPU time per frame with timer queries, several arms, repeated | idea 149: 12 held-out views, 64-frame camera paths out and back, 8 timed rounds after 2 warm-up, 3 repeats |
| Network-stage estimate | the `estimate` stage (idea 149: `run_flow.py` `estimate_stage()`, lines 371 to 422) | network rows, device, minutes per network stage, scaled from the quick run | train rows = parts x fit poses x epochs x seeds x kinds |
| Static scan | `tests/lint/test_no_cpu_network_work.py` and the queue's own guard (`lanes.py` `cpu_guard()`, lines 848 to 887) | CPU network work in the idea's code | blocks the idea before any box starts |
| Read-only audit by a worker | a read-only agent, brief per `.ignore/implementation/failure_audit_flow.md` section 2 | cause of an earlier failure, room, decision | item 117: 14 near-miss audits |

**Idea 149 as the worked form.** `playground/149_gpu_resident_visibility/scripts/precheck.py` runs the tool's
`precheck` mode, on one mesh per tier (T100k, T250k, T500k), three times, with a different arm order each time. It
writes `playground/149_gpu_resident_visibility/precheck/precheck.json` and `precheck.md`. Its docstring says that the
main session re-measures on a quiet machine, and that the numbers "only show the order of magnitude". The recorded
whole run took 80.3 s (`precheck/precheck.md`, last lines). The run was not made through `run_measured.bat`, so it
has no hardware record.

**When allowed.** Any time the main session has the GPU to itself. Source for the general rule: pre-checks are untimed
work in the sense of rule 14 (network rows and time estimate before a run is queued). Source for the GPU timing: the
precheck script measures GPU time, which is timed work. No source says whether a precheck counts as a timed window.
Open point OP-17.

**Who starts it.** The main session. Workers may write the pre-check code, but only the main session runs it
(`.agents/parallel_prompt.md`, lines 84 to 88).

**What it may prove.** The room to win: how much faster than the baseline a frame could be if the learned part were
free. It may show that a method cannot win (no room). It may not prove that a method wins.

**The room threshold.** Rule 14 (`playground/PLAYGROUND_RULES.md`, last section 14 paragraphs): an idea with no room to
win is put to rest, not run. The pre-check states the room in %; under about 2 % it is not queued. No code enforces the
2 %. Enforcement: manual check.

**Typical duration.** 80.3 s for the 149 precheck (three tiers, three repeats). The headroom audit duration is not
recorded in the sources read.

**Before.** Read the idea's plan and `README.md`; check the four failure sources are answered in the plan (item 114).
Check that the CPU guard passes (section 3.7, rule T-04 and CPU rules in section 6.1).

**Steps.**

1. Run the pre-check script or the flow's pre-check stage, once per tier.
2. Read the numbers: room in %, baseline spread, A/A ratio. Room below the baseline spread cannot be decided by the
   measurement (149 `precheck.md`, "How to read it").
3. Write the room, the network stages with rows, device and minutes, and the four answers into the plan and the todo
   entry. The gate is fixed after this, not before (149 `README.md`, Note: the owner declared the gate on 2026-11-18, items 125 and 129).

**What can go wrong.** A pre-check on a busy machine gives noisy numbers. The precheck report says its numbers "only show the order of magnitude" (149 `precheck/precheck.md`). Treat such numbers as a direction only.

**Rules that apply.** Rule 4 of `playground/PLAYGROUND_RULES.md` (the gate is declared before the first full run and does
not move); rule 14 (network stages on the GPU; the estimate; 30-minute warning; the 2 % rest rule); owner items 113 and
114.

### 3.3 Kind 3: the quick run

**Purpose.** A wiring check. Rule 5: `run_all.bat --quick` must work and must write `"mode": "quick"`. Quick runs prove
the wiring. Only full results go into READMEs and into `todo.md` (rule 5, `playground/PLAYGROUND_RULES.md`, lines 68 to 71).

**When allowed.** A quick run is a measured window. It is started by the queue (lane A), so it waits for the cooldown,
AC power and the quiet check, exactly like a full run. Source: `tools/runq/lanes.py` `boxes_for`, line 347 (the quick
box is `Box("A", ..., measured + ["--quick"])`).

**Who starts it.** The main session, through the queue. The quick runs of waiting ideas come before the owner's table, and
the table comes before any full run the owner approves (see the standing order below).

**What it may prove.** Wiring: that the flow runs to its end, that its outputs exist, that its stages run in order.
It also gives rough numbers that the main session may use for the full run's estimate, for CPU network work, for cache
hit rates, and for the room to win. It may not prove a verdict, a speed, or a gate decision.

**What its numbers are good for, and what they are not.**

| Good for | Not good for |
|---|---|
| Wiring errors, missing inputs, crashes | A verdict (rule 5) |
| Time per stage on the small input | A speed claim for the full input |
| The estimate for the full run (149 writes `quick_rates.json`; the estimate stage scales from it, `run_flow.py` `_write_quick_rates()` lines 583 to 599 and `estimate_stage()` lines 371 to 387) | Anything going into a README or `todo.md` (rule 5) |
| CPU network work that the scanner finds | A gate decision |
| Cache hit rates and the room to win, as a first reading | A PASS (a quick PASS is still a quick run) |

A quick run may have an INVALID hardware record and still count as OK for the queue. The record is written, and the
run's exit code is still accepted (section 5.3 explains why).

**The skip rule.** A quick run is skipped when the idea's code hash equals the code hash of its last quick run that
passed. Source: `tools/runq/lanes.py` `skip_reason()` (lines 567 to 569) and `code_hash()` (lines 208 to 214). The hash
covers `scripts/`, `configs/`, `cpp/`, `run_all.bat`, every `playground/_shared/*.py`, and the tool binaries named in the
configs. The flag `--force-quick` on the queue line lifts the skip (`parse_queue`, lines 134 to 135).

**The exit codes that count.** `OK_QUICK_EXITS = (0, 3, 4)` (`tools/runq/lanes.py` line 84): PASS, INCOMPLETE and FAIL
all mean "the wiring ran". Exit 1 (ERROR) and exit 2 (environment missing) do not count. After exit 1 or 2 the idea is
blocked: its full run is skipped and an audit runs (`after()`, lines 663 to 668; `run()`, lines 1020 to 1021).
Caution: exit 3 is also the wrapper's code for a command that could not be launched (`run_measured.py` line 91). The
queue cannot tell the two apart by number, so a quick run that did not launch is counted as "the wiring ran", its code
hash is stored, and the next queue pass skips it. This is open point OP-12.

**The standing order: all quick runs first, then their audit, then one table.** This is a standing order, not yet a
code rule. Sources: `playground/PLAYGROUND_RULES.md` (last paragraph of section 14, "Quick runs first"); the todo entry
`quick-runs-first-then-audit` (`.ignore/todo/todo.md`, line 62); and the queue (`.ignore/todo/queue.md`, section 1,
"ORDER NOW"). The order has four steps:

1. Run the quick run of every waiting idea, one after another.
2. Audit every quick run before any full run: wiring errors, time per stage, the estimate for the full run (network
   rows, device, hours), CPU network work, cache hit rates, the room to win, anything that would waste a long run. The
   audit is done by read-only workers and spot-checked by the main session.
3. Give the owner one table: idea, quick result, estimated full-run time, room, recommendation (run, fix first, rest).
4. Only then the full runs the owner approves, shortest and most promising first.

Enforcement: manual check. `tools/runq/lanes.py` does not enforce it. `run()` works through the queue in order and,
for each idea, runs its quick box and then its full box before it moves to the next idea (lines 980 to 1019). The only
audit that lanes runs after a quick run is the one for a blocked quick run (lines 1020 to 1021). A full run can therefore
start before the quick runs of the other ideas, unless the queue lines are arranged by hand. The queue format rejects
the same idea twice in one file (`parse_queue`, lines 117 to 118), so the order has to be made with quick-only lines
in a separate queue file (`--quick-only`, line 128). Open point OP-02.

**Typical duration.** Seconds to minutes on a small input. Recorded examples: idea 155's quick run ended after 115 s
(`tools/runq/state/lanes.log`, `END A 155_pooled_mask_vs_whole_mesh quick exit=3 seconds=115`); idea 121's quick record
shows `duration_s` 17.17 (`playground/_output/121_occlusion_cell_mask_one_mesh/quick/hardware_run.json`).

**Before.** The same as a full run (section 3.4, "Before"), because the quick run is a window: no other heavy work,
AC power, quiet check, stale-chain check. Consider: a quick run started while another session has a full run open
would be a second heavy job (rule T-06).

**Steps.**

1. Queue the idea with the quick box (default for a queue line; `--no-quick` removes it).
2. Let lanes run the cooldown, the AC check and the quiet check. Do nothing else on the machine during the window
   (section 6.1).
3. Read `playground/_output/<idea>/quick/verdict.json` and `quick/hardware_run.md`. Check the exit code is 0, 3 or 4.
4. Read the failure audit (`quick/failure_audit.md`, if written: only when the quick run blocked the idea, see below).
5. Put the result in the one table for the owner. Do not write it into a README or the todo as a result.

**Where the quick run's own audit goes.** `failure_audit.py` writes `failure_audit.md` and `.json` next to the run's
outputs (`tools/runq/failure_audit.py` docstring, lines 1 to 15). The queue calls it after every full run, and after a
quick run only when the quick run blocked the idea (`lanes.py` `run()`, lines 1018 to 1021). A quick run that exits 3 or 4
therefore gets no automatic audit. Open point OP-22.

**What can go wrong.** Exit 1 (ERROR) blocks the idea. A quick run that uses a hash from an older tool binary is
skipped by the hash rule only when the binary's hash matches; a changed binary re-runs the quick (`code_hash` includes
tool binaries, lines 212 to 213).

**Rules that apply.** Rule 5 (quick is a smoke test, never a verdict), rule 14 (quick first; the estimate needs the
quick run), the standing order above, and the measured-window rules of section 6.

### 3.4 Kind 4: the full (timed) run

**Purpose.** The only source of a verdict (rule 3 and rule 5 of `playground/PLAYGROUND_RULES.md`). A full run writes
`playground/_output/<idea>/full/verdict.json` and its hardware record `full/hardware_run.md` and `full/hardware_run.json`.

**When allowed.** When the idea has a declared gate (rule 4), its quick run has been run and audited (standing order,
section 3.3), its code hash and pins are clean, its network stages are on the GPU and fit the estimate (rule 14),
the main session has the machine to itself, and the owner has approved the run (queue section 1, ORDER NOW, steps 5 and 6).
Winners and graduated ideas are never re-run (rule 13 of `playground/PLAYGROUND_RULES.md`; owner item 112).

**Who starts it.** The main session, through the queue (`lanes.py <queue file>`). Only one queue runs at a time; a
second session may not start a heavy job (section 6.1, rule T-07).

**What it may prove.** The gate, as declared, on the data and seeds declared. It proves a PASS or FAIL when its
integrity check is OK (rule 10) and its hardware record is VALID (for graduation, rule 11). A FAIL, INCOMPLETE or
ERROR is also a result, as long as its exit code is one of the rule 2 codes.

**What it may not prove.** A claim outside its gate. A quiet-machine result when the record says INVALID. A result
where a stage used CPU network work (rule 14; the guard blocks the idea before the run). A result from an
integrity-BROKEN idea (rule 10: `check_integrity.bat --static --write-verdict` runs first and a BROKEN idea ends with
exit 1 and an ERROR verdict).

**Exit codes of a full run.** From rule 2 of `playground/PLAYGROUND_RULES.md`: 0 PASS, 4 FAIL, 3 INCOMPLETE or
NOT_IMPLEMENTED, 1 ERROR, 2 environment missing. The flow writes the verdict itself (`pipeline.py` `_provenance`, line 567 onward; `flow_common.write_verdict`).

**Typical duration.** Hours. Recorded: idea 124's full run ran 16106 s (about 4 h 28 min), `full/hardware_run.json`
key `duration_s`. Queue estimates: idea 146 "quick then full (1-2 h)", idea 147 "1-1.5 h", idea 148 "25-35 min"
(`.ignore/todo/queue.md`, section 4). A full run starts only when its estimate is 3 hours or less, and a run that passes 150 % of its estimate is stopped, recorded and parked (`PLAYGROUND_RULES.md` sections 16 and 17). The older handoff (`.ignore/context/handoff_2026-11-15/05_RULES.md`) said 6 hours; the rules file replaces it. No code enforces either limit (OP-32).

**Before (all must hold).**

| Check | Where it is enforced | Enforcement |
|---|---|---|
| Owner approved this run | queue section 1 (ORDER NOW, steps 5 and 6) | manual check |
| Quick run done and audited | standing order (section 3.3) | manual check |
| Gate declared in the README before the first full run | rule 4 | manual check |
| Integrity OK (not BROKEN) | `run_all.bat` calls `check_integrity.bat --static --write-verdict` first (rule 10) | code (exit 1 when BROKEN) |
| CPU network work absent or exempted | `lanes.py` `cpu_guard()` (lines 848 to 887) | code (BLOCKED lines in `lanes.log`) |
| Pins filled and current | lane B `pins` box, `check_pins()` (lines 633 to 648) | code (PIN lines; blocks the idea) |
| Tests pass | lane B `tests` box | code (blocks the idea) |
| On AC power | `wait_ac()` (lines 751 to 765) before the window; P3 in preflight | code at window start only (OP-25) |
| Plan name matches the machine row | P3 in `preflight.py` (lines 349 to 354) | code (record; ran anyway in record-only) |
| Quiet machine | `quiet()` and `watch_quiet_gpu.ps1` | code (NOQUIET after 4 tries, logged) |
| Cooldown done | `cooldown()` | code (below 47 C or 50 min) |
| No other heavy job; no run chain left over | section 6.1 (T-06, T-07) | manual check |
| Preview server stopped first | `PLAYGROUND_RULES.md` section 15 (timed-run quiet) | manual check |
| No timed-run lock held (`TIMED_RUN.lock`) | `timed_lock.py --check` before a commit or a file change; `lanes.py` `timed_window()` (lines 890 to 914) holds the lock | code |
| Power plan, GPU clocks, driver as the owner set them | section 7 | owner; manual check |

**Steps.**

1. Confirm the table above, in particular the stale-chain check (rule T-07).
2. Let lanes run the cooldown, the AC wait and the quiet check. Do not touch the machine.
3. The window: `playground/run_measured.bat <idea>` runs the flow. It is record-only unless `NOSP_MEASURED_ENFORCE=1`
   is set (`playground/run_measured.bat`, the `NOSP_ENFORCE` line). The wrapper runs preflight P1 to P4 and P6, samples foreign CPU load
   every 120 s, and reads the GPU at each sample (section 5.5).
4. At the end, the wrapper writes `hardware_run.md`, `hardware_run.json` and any marker files (section 4.3).
5. Lanes drafts the bookkeeping entries with `record_verdict.py --dry-run` into `tools/runq/state/records/<idea>.txt`
   (`lanes.py` `record()`, lines 783 to 797). The main session applies the draft without `--dry-run` and commits.
   The draft writes nothing by itself.
6. Lanes runs `failure_audit.py` on the full run and, if the audit says an agent audit is needed, pauses lane A
   (section 3.4.1 below and section 5.6).
7. After a full PASS, lanes runs `tools/runq/graduate_if_clean.py` (`graduate_check()`, lines 942 to 966). It checks and logs only (`GRADUATE CHECK <idea>: clean` or `not clean: <reasons>`). It applies a graduation only when the queue was started with `--auto-graduate`, which the default does not set. A clean PASS with a VALID record graduates at once, as it is, with `tools/docs/graduate_idea.py` (rule 11; owner item 122, standing rule), and the owner is told afterwards.
   standing rule). The owner is told afterwards.

**The measured-window cost rule.** Every cost of the method is inside the gated time. Rule 14 says so for the
run-time path: "every cost of the method is inside the gated time". Owner item 115 gives the failure that this rule
prevents: a baseline whose CPU strip was not timed. Enforcement: manual check on the gate, with the failure audit's
`counted_loss` flag as a second reading (`tools/runq/failure_audit.py` `metric_flags()`, line 126).

**What can go wrong, and the outcome.**

| What happened | What the record shows | What the verdict does |
|---|---|---|
| Foreign load above the limit during the run | `hardware_run.md` "P4 load (during) FAIL"; `LOAD_INVALID` marker | In record-only mode the exit code stays the flow's own, and the record says INVALID. Enforced mode exits 6. |
| Battery during the run | P3 is checked at the start only | Not detected by the code during the run (OP-25) |
| Launch refused (for example a pinning privilege) | `hardware_run.md` "NOT MEASURED: command could not be launched"; `LAUNCH_FAILED` marker; exit 3 | No verdict. The wrapper says so. |
| Preflight fail before launch | `PREFLIGHT_FAILED` marker; in record-only the run goes on, status "PREFLIGHT FAIL (...), ran anyway" | Verdict written; not graduable (needs VALID) |
| Thermal pause | "Thermal pauses" table in the record; `provenance.thermal.paused_s` | Paused time is not timed; a paused run is not INVALID by itself |
| Quiet check gave up | `lanes.log` "NOQUIET: limit reached 4 times; running anyway" | The run goes on; read its record |

**3.4.1 The record draft and the audit pause.** After every full run, lanes drafts the record entries (dry run) and
runs `failure_audit.py`. The audit writes `failure_audit.md` and `failure_audit.json` in the run's folder. If the report
says `needs_agent_audit` (FAIL, INCOMPLETE, BLOCKED, ERROR, UNKNOWN, or any flag), lanes writes
`tools/runq/state/AUDIT_PENDING.json` and waits. Lane A does not start another window until the main session deletes that
file. Section 5.6 has the full rules.

**Run limits and the overrun stop (added 2026-11-19).** A full run is timed only inside its limits. Before its cooldown the queue reads the line's `--estimate-min` (chapter 02): a missing or over-limit estimate refuses the run and blocks the idea. While the run is timing, the queue stops it at `--overrun-factor` (default 1.5) times the estimate, by taskkill of its own process tree, and records it as stopped on overrun (exit 124). That is not a FAIL: the half-written files get no verdict record, no audit and no graduation. The two checks apply to full boxes; `--no-run-limits` turns them off and is for the owner's own runs. The overrun stop was tested on a test process only (`WORKFLOW.md` open point 36). Sources: `tools/runq/lanes.py` (`full_allowed`, `overrun_due`, `OVERRUN_EXIT`); `playground/PLAYGROUND_RULES.md` section 17 (Limits). Graph: `GRD_RUN_LIMIT`, `GRD_OVERRUN_STOP`, `ACT_OVERRUN_STOP`.

### 3.5 Kind 5: untimed stages inside a flow

**Purpose.** Prepare everything a timed stage needs: source data, tool builds, labels, training, exports, guards,
envelopes, masks, trees. Untimed stages are never timed, but they are not free: they can use the GPU or the CPU for
hours. Rule 14 governs them.

**What is untimed.** Every stage whose name is not in the timed-name list. The list of the pipeline is
`DEFAULT_TIMED_NAMES = ("draw", "time", "timing", "live", "measure", "pick", "lights")`
(`playground/_shared/pipeline.py` line 66). A flow may declare its own list (`TIMED_STAGES`). The queue uses a
different list to refuse untimed boxes: `TIMED_WORDS = ("draw", "tim", "score", "summary", "render", "gpu", "bench",
"pick")` (`tools/runq/lanes.py` line 79). The two lists are not reconciled (open point OP-04).

**Who starts it.** Lane B runs untimed stages during the cooldown, with `run_flow.py --only <stage>` and
`NOSP_ORT_THREADS=3` (`lanes.py` `boxes_for`, lines 338 to 340; `--ort-threads` default 3, line 1044). The main session
may also run an untimed stage by hand with `--only` (developer mode; `verdict.json` is left untouched; rule 8 of
`PLAYGROUND_RULES.md`).

**Rules for the GPU and the CPU (rule 14, and owner items 123 and 124).**

- Training runs on the GPU through `playground/_shared/gpu_train.py` `resolve_device()`: CUDA, or a loud error. The CPU
  is allowed only with `NOSP_ALLOW_CPU_TRAIN=1`, which is for unit tests and is recorded (`gpu_train.py`, module
  docstring and `resolve_device`).
- Build-time inference over many poses runs on the GPU in large batches, and its answers are checked equal to the CPU
  path's on a sample (rule 14).
- Before a full run, each stage that runs a network is listed with network rows (poses x rows per pose x meshes x seeds),
  device, and a time estimate scaled from the quick run. A stage over about 30 minutes is fixed before the run, not after
  (rule 14, "Before a full run is queued").
- The device, the GPU name and the seconds per network are written to the stage's output (rule 14).
- Network work that is CPU-bound by design (tree building, ray walks, structure choice) is declared in the idea's config
  as `cpu_network_work` with `where` and `why`, and in the README, and the owner confirms it (rule 14; the guard reads it,
  `tests/lint/test_no_cpu_network_work.py`, module docstring).
- The 30-minute warning in code. Idea 149's flow has `max_network_stage_minutes` set to 30
  (`playground/149_gpu_resident_visibility/configs/gpu_resident_visibility.json` line 93). Its `estimate` stage raises
  `Incomplete` when the train or guard estimate is above it (`run_flow.py` lines 421 to 422). The estimate also refuses
  to run without a quick run to scale from (lines 386 to 387). Other ideas do not have this stage; for them the 30-minute rule is
  manual.

**The estimate stage, step by step (idea 149 as the form).**

| Field | Formula in `run_flow.py` `estimate_stage()` | Source of the rate |
|---|---|---|
| train, network rows | parts x fit poses x epochs x seeds x kinds; fit = round(train poses x (1 - held fraction)) | config `train` block |
| train, minutes | rows x `train_s_per_row` / 60 | `quick_rates.json`, from the quick run |
| guard, minutes | networks x seeds x kinds x `guard_s_per_network` / 60 | `quick_rates.json` |
| timing, minutes (a lower bound) | (frames x arms x rounds x 2 passes x frames per path + networks x tool start) / 60 | `timing_s_per_frame`, `tool_start_s` |

**Lane B runs, the failure rule.** If an untimed box fails, lanes drops that idea's later untimed boxes, and the timed
run re-runs those stages (`after()`, lines 657 to 662). The log line says so (`WARN ... untimed stage ... failed`).

**Resume.** A timed run resumes an untimed stage only when it has the same parameters and the same code (rule 8). An
edit to any code the flow runs makes the stage run again (section 3.6).

**Duration and cost.** Untimed stages are often the longest part of a flow. Recorded in the sources: the pipeline's
share of stage time was measured over 122 full runs as 45 % timed draw or timing, 29 % training, 22 % build, source and
other, 3 % labels, masks and trees, under 1 % score and bootstrap (owner item 62, `.ignore/owner_decisions.md`). Two
recorded cases motivate the GPU rule: an untimed envelopes stage that ran about 6.8 billion network rows on the CPU
for about 5 h 10 min before it was stopped (owner item 123), and a training run of 27 networks on the CPU that took
about 2 h 45 min (notes file `inference-check-before-queue.md`). Both are recorded as the reason for the rule. They
are not a judgement on any person.

**What untimed stages may and may not prove.** They prove that inputs were built and that a network answers. They do
not prove a time. Their outputs are inputs to the timed stages.

**Rules that apply.** Rule 14 (GPU for every network stage, timed or not; the estimate; the 30-minute rule; the device
record), the CPU network guard (section 6.1), and the lane B rules (section 4.6).

**Known inconsistency.** The lanes docstring says untimed boxes "must not use the GPU" (`tools/runq/lanes.py` lines 18
and 19). The code checks stage names only, and it does not check the device. A training stage named `train` passes the
name check, because `train` is not a timed word. The docstring and the rule 14 GPU training disagree. Open point OP-03.

### 3.6 Kind 6: re-runs and resumes

**Purpose.** Repeat a stage, a flow, or a timed measurement under fixed rules, without changing the result by hand.

**Automatic resume (rule 8 of `playground/PLAYGROUND_RULES.md`; `pipeline.py` module docstring).**

- A stage that finished in an earlier run with the same parameters and the same code is skipped. The code is the sha256
  of the idea's `scripts/` and of the `_shared/*.py` modules the flow imports. The state is
  `playground/_output/<idea>/<mode>/state.json`.
- An edit to a `_shared` module that the flow does not import does not force a re-run. The stage is resumed with
  `resume_basis "scoped"` (pipeline docstring, 2026-11-16 note).
- `NOSP_COSMETIC_CHANGE="<reason>"` resumes stages across any code change. The reason must not be one of `1`, `0`, `true`,
  `false`, `yes`, `no`, `on`, `off`, `y`, `n` (`pipeline.py` lines 124 and 125). The reason, the old and new hashes and the
  stages are recorded in `state.json` ("cosmetic_overrides") and in provenance.
- With the thermal guard on, a stage that was interrupted resumes its finished meshes from `done_meshes.json`
  (`thermal.DoneList`). The list is cleared when the guard is off, or when a stage is re-run on purpose.

**Flags (rule 8).** `--quick`, `--dataset P`, `--from STAGE` (re-run from this stage on), `--only STAGE` (run one
stage; `verdict.json` untouched), `--force` (ignore the resume state), `--list` (stages and their resume status),
`--describe-gate`. Source: `pipeline.py` argparse block, lines 361 to 367 and onward.

**Re-run policy (owner decisions and the earlier handoff; not in code).**

| Result | Re-run allowed? | Source |
|---|---|---|
| PASS | No. Final. | `.ignore/context/handoff_2026-11-15/05_RULES.md` ("PASS or FAIL is final"); `.ignore/owner_decisions.md` line 894 |
| FAIL | No. Final. Its record can be INVALID and the verdict stands, with the record named. | same; line 894 |
| INCOMPLETE or ERROR | Once, after a fix inside the idea. Then BLOCKED. | `05_RULES.md`; `.ignore/owner_decisions.md` line 770 and line 802 |
| Hardware record INVALID | Timed-only re-run allowed (see below); the owner may order quiet re-runs | `run_measured.py` `rerun_allowed()` (lines 455 to 462); owner_decisions line 894 |
| Winner (graduated or recorded win) | Never, without the owner's multiple-choice answer | rule 13; owner item 112 |

No code counts re-runs. Enforcement: manual check.

**Timed-only re-run of an INVALID record.** `run_measured.py --playground <idea> --rerun-timed-only`:

1. Refuses unless the existing record of that mode says `INVALID` (`rerun_allowed`, lines 455 to 462). A VALID record is
   not replaced.
2. Asks the flow for its first timed stage (`describe_flow`, line 484; `--describe-gate` JSON).
3. Runs the flow with `--from <first timed stage>` and drops any caller `--from`, `--only` or `--force` (`rerun_arguments`,
   lines 465 to 481). The untimed stages before it resume.
4. Replaces the record and keeps the old status under `rerun_of` (`main()`, lines 654 to 672 and 714 to 715; record text line 519
   "timed-only re-run ... replacing the record").

**Quick re-runs.** A quick run is skipped when the code hash is unchanged (section 3.3). `--force-quick` lifts the skip.

**Re-runs of the queue itself.** The queue has no retry. A blocked idea stays blocked until the main session changes the
queue. A failed lane-A window is not retried by lanes (`run()`).

**Stale run chains before any re-run.** Before a re-run is launched, list the run chains and stop only those this session
started (rule T-07).

**Rules that apply.** Rule 8 and rule 13 of `PLAYGROUND_RULES.md`; the re-run policy above; rule T-07; the notes file
`check-stale-run-chains.md`.

### 3.7 The timed-run rules, in full

These rules apply to every window: a quick run and a full run alike. Each rule has a number, its source, and how it is
enforced.

**T-01. Nothing else heavy runs on the machine during a window.**
Source: `.agents/AGENTS.md`, Shell Rules, line 285 ("Only one thing runs during timing work"); notes `no-git-or-agents-during-timing.md`.
Enforcement: manual check. Lanes itself runs one box at a time (`run()` is sequential).

**T-02. No session turns, no commits, no workers or agents, and no file changes in the repo, while a window is timing.**
Source: notes `no-git-or-agents-during-timing.md`; `.ignore/context/handoff_2026-11-15/05_RULES.md` (line 8 of that file:
"NO turns, commits, file changes in the repo, or agents"); `.ignore/context/resume_2026-11-15.md` (line 55).
Enforcement: manual check. A silent watcher is the only process that may run (T-09).

**The reasons, from the records.** A commit on this large repo drives `git` to about 110 % of a core. A read-only agent
ran at 10 % to 60 % of a core. The desktop app refreshes git status and diff after the session's turns, and the refresh
is heavy while a run rewrites large tracked output files. Each of these shows as foreign load, and a record goes INVALID
(notes `no-git-or-agents-during-timing.md`; `.ignore/context/handoff_2026-11-15/05_RULES.md`, "112 and 116 records went
INVALID from it"). In the record of idea 124's full run, sample #42 shows `git` at 105.8 % of a core and AUEPMaster (an ASUS utility, not the Claude app) at 113.5 % of a core; the sample's foreign load was 17.3 % against the 8 % limit
(`playground/_output/124_occlusion_visible_part_lod/full/hardware_run.md`, "During the run").

**The exception in rule 15.** Section 15 of `playground/PLAYGROUND_RULES.md` ("Timed-run quiet", 2026-11-18) allows small edits to the todo and queue files, with no git command, while a run is timing. The notes (`todo-and-queue-files.md`: "never during a timed run") and the handoff rules (`05_RULES.md`, line 8: no file changes at all) say otherwise. This chapter follows the rules file in the repository. The conflict is open point OP-01.

**T-03. The foreign-load limit is 8 % on this laptop.**
Sources: `.ignore/benchmark_results/machines.json` (the AMD row, `max_cpu_load_pct` 8, `power_plan` "Turbo");
`tools/bench/preflight.py` line 62 (`DEFAULT_MAX_CPU_LOAD = 8.0`, used when the machine is unknown; the intel row has 15);
`preflight.py` `load_limit()` (lines 250 to 258).
What "foreign" means: every process outside the wrapper's own process tree (`preflight.py` `sample_load`, lines 157 to 163;
the P4 description, lines 21 to 24). The number is a share of all logical CPUs, not of one core. The per-process list
is in "% of a core".
How it is sampled: every 120 s (`run_measured.py` line 606, `--sample-interval` default), plus one more sample when the command
exits (docstring line 17 to 18). Each sample spends about 2.5 s of one core in PowerShell, excluded from the measurement but
real work (`preflight.py` `LoadMonitor`, docstring; `.ignore/HARDWARE_ENVIRONMENT_WARNING.md`, line 38).
What one sample does: `check_during()` (lines 261 to 269) returns FAIL if any counted sample is above the limit, and the
run is INVALID (`run_measured.py` lines 779 and 787). Samples taken during a thermal pause are recorded but do not count.
Recorded values: the 124 full run's samples were 0.1 % to 8.4 % in most of its 131 samples, with spikes of 16 % and 17.3 %
(the record's "During the run" table). The record's own sample list shows processes named `claude` as the top foreign
processes in most early samples.
Enforcement: code. Record-only in `run_measured.bat` by default, so an INVALID record does not change the exit code. In
enforced mode (`NOSP_MEASURED_ENFORCE=1`, `run_measured.bat` lines 18 to 19) the wrapper exits 6 (`EXIT_LOAD_INVALID`).

**T-04. Preflight before the window.**
Checks P1 (machine), P2 (GPU), P3 (AC and plan), P4 (foreign load before the run), P6 (thermal and clocks), recorded in
`hardware_run.md` "Before the run" (`preflight.py` docstring lines 13 to 34; `run_checks()` lines 314 onward). P5 is only
for a bench report and does not apply to playground runs.
Enforcement: code. A FAIL writes the marker `PREFLIGHT_FAILED`, and in record-only the run goes on (`run_measured.py`
lines 719 to 725). A FAIL in enforced mode stops before launch (exit 4).

**T-05. AC power, always.**
Source: `lanes.py` `wait_ac()` (lines 751 to 765; owner item 82). The queue reads `Win32_Battery` `BatteryStatus` through
`System.on_ac()` (lines 462 to 471), which counts only the value 1 as battery; `BatteryStatus` 2 means AC. Preflight P3
counts 1, 4 and 5 as battery (`preflight.py` `ON_BATTERY`, line 65). The two lists differ (OP-34). The queue logs every
10 min while it waits (`wait_ac`, line 761).
Enforcement: code, at the start of the window. During the window the battery is not checked again (OP-25).

**T-06. Before a run, nothing else is open.**
Source: notes `build-only-no-heavy-runs.md`, `check-stale-run-chains.md`; `.agents/AGENTS.md` line 285. Enforcement: manual check,
using the stale-chain list in T-07.

**T-07. Stale run chains are listed and cleared before any launch.**
Source: notes `check-stale-run-chains.md`: before launching any run chain, list processes whose command line matches
`retime`, `timed_gpu`, `watch_quiet_gpu` or `run_measured` (PowerShell `Get-CimInstance Win32_Process`); if any belong to an
earlier session, ask the owner before stopping them. The skill `stop-run-chain` lists chains (`-Filter`, without `-Kill`) and
ends whole trees. TaskStop leaves child processes running.
Recorded case: two old chains launched the same re-time after one cooldown and timed together. The notes say such duplicate runs make the records INVALID; both chains were killed (notes, same file).
Enforcement: manual check. Lanes does not look for other chains.

**T-08. Only one session runs heavy jobs.**
Source: `.agents/parallel_prompt.md` lines 84 to 88 and 320 to 325 (only the main session builds, runs CTest, collects data,
trains or benchmarks; one at a time); `.agents/AGENTS.md` line 285. Enforcement: manual check.

**T-09. The watcher is silent during a window.**
Source: notes `no-git-or-agents-during-timing.md` (use a silent watcher: one background shell that writes heartbeats to a file
and exits only on run end, error, stall or a duplicate GPU process; not a Monitor that emits a line per mesh).
The repo's example, `.ignore/context/tools/watch_silent.sh`, writes a heartbeat every 10 min, never queries the GPU, and exits
on the run's `EXIT` line, on a `Traceback` or `StepFailed`, on a stall (log unchanged for 60 min inside a run), or on the
done marker. It has a hard-coded scratchpad path from an earlier session (OP-16).
Enforcement: manual check.

**T-10. Never kill the queue's parent.**
Source: notes `never-kill-queue-parent.md`. Stop the queue by killing only the `tools/runq/lanes.py` process itself, with
`taskkill /T /F` on its PID. Never the parent or the grandparent. Recorded case: the parent of the queue's root had been
the session's own shell host, and killing it ended the session twice (notes, same file).
The queue's own stop: on Ctrl+C, `System.run()` kills the child tree with `taskkill /T /F` (`tools/runq/lanes.py` lines 502 to
504).
Enforcement: manual check.

**T-11. Launch through the wrapper, never through the flow directly.**
Source: `.ignore/context/handoff_2026-11-15/05_RULES.md` ("Heavy runs one at a time through `playground\run_measured.bat`,
after the quiet watcher, on AC power"). Enforcement: manual check; the queue does it by construction (`boxes_for`, lines 341 to
349).

**T-12. Pinned cores, when the queue asks for them.**
Source: owner item 64 (the flags `--thermal-guard --pin-cores 4,5` on the queue's command line). `run_measured.py` `--pin-cores`
(docstring lines 61 to 62; `launch_pinned`, lines 413 to 450). The child process gets the mask and HIGH priority in a job object.
Where the job cannot get HIGH priority (WinError 1314, no privilege), the pin is kept and only the launched process is HIGH.
The record names both facts (`pin` key; for idea 124 the child mask is `0x30`, cores 4 and 5, and the child priority line
says "HIGH on the launched process only"). Enforcement: code (record).

**T-13. Priority of lane B.**
Lane B boxes run at BELOW_NORMAL priority on Windows (`lanes.py` `popen_flags`, lines 353 to 359; constant line 82). Lane A
keeps its own priority (the pin makes it HIGH). Enforcement: code.

**T-14. The hardware record is the proof of a window.**
A record is written for every window that ran (`run_measured.py` `write_record`, lines 504 to 581). It holds the machine facts
before the run, the checks before and after, every load sample with its GPU reading, the thermal pauses, the pin, the launcher
waits (`NOSP_WAIT_COOLDOWN_S`, `NOSP_WAIT_QUIET_S`) and the wall-clock boxes. A verdict is graduable only when its record is
VALID (rule 11). Enforcement: code and the graduation tool.

### 3.8 Thermal rules

**Th-01. Cooldown before a window.** `cooldown()` (`tools/runq/lanes.py` lines 696 to 749) ends the first of these:

| Ends it | Constant or flag | Value | Source |
|---|---|---|---|
| GPU below the limit | `Config.temp_limit` / `--temp-limit` | 47.0 C | lanes.py line 292; line 1040 |
| Time since the last heavy run's end | `Config.cooldown_max_s` / `--cooldown-max-min` | 50 min (3000 s) | lanes.py line 294; line 1042 |
| Stable temperature (opt-in only) | `--stable-start`: below `--stable-max-c` 50 C with slope within +/- 0.1 C per min over 5 min | off by default | lanes.py lines 309 to 312, 713 to 737 |

The first cooldown of a queue starts at its own start, because no heavy run has ended yet (`deadline` in `cooldown()`, line 702).
`--no-first-cooldown` skips the first cooldown (`cooldown()` lines 698 to 701). The GPU is read every `poll_s` = 60 s
(lanes.py line 293) with `nvidia-smi`, preferring the RTX 3080 row (`System.gpu_temp`, lines 447 to 460).

**Th-02. Lane B runs inside the cooldown, one box at a time.** The cooldown loop runs one lane B box, then reads the
temperature again (`cooldown()`, lines 740 to 743). Lane B is synchronous, so a long box delays the next temperature check
(OP-05).

**Th-03. The heavy slot.** For `heavy_slot_s` = 600 s (lanes.py line 307; `--heavy-slot-min` 10) after a lane A run ends, the
heavy lane B boxes of any idea go first. Heavy boxes are `build` and `untimed` (`HEAVY_KINDS`, line 81). Enforcement: code
(`pending_b(prefer_heavy=...)`, lines 671 to 686).

**Th-04. Cooling builds.** While lane A cools, a build runs with `CMAKE_BUILD_PARALLEL_LEVEL=2` (`cooling_build_jobs`, lanes.py
line 306; `BUILD_JOBS_ENV`, line 83; `env_for`, lines 582 to 583). The cap is removed after the cooldown.

**Th-05. The thermal guard during a run.** Off by default. The wrapper turns it on with `--thermal-guard`
(`run_measured.py` line 613), which sets `NOSP_THERMAL_GUARD=1` and the other `NOSP_THERMAL_*` variables for the command
(`thermal_env`, lines 175 to 181). The values:

| Setting | Flag | Environment variable | Default | Source |
|---|---|---|---|---|
| Pause at or above | `--thermal-limit C` | `NOSP_THERMAL_LIMIT_C` | 78 C | `thermal.py` line 39 |
| Resume below | `--thermal-resume C` | `NOSP_THERMAL_RESUME_C` | 47 C | `thermal.py` line 40 |
| Poll while paused | `--thermal-poll S` | `NOSP_THERMAL_POLL_S` | 60 s | `thermal.py` line 41 |
| Give up waiting | none | `NOSP_THERMAL_MAX_WAIT_S` | 14400 s (4 h) | `thermal.py` line 42 |
| Pause also on | throttle bits 0x20 (SW thermal slowdown) and 0x40 (HW thermal slowdown) | none | always | `thermal.py` lines 49, 51, `Guard.hot` |

A pause starts when a reading is at or above the limit, or shows a thermal bit. It ends when a reading is below the resume
temperature and shows no thermal bit (`Guard.check`). A failed reading never starts a pause, and while paused a failed
reading keeps the pause going. If the maximum wait passes, the pause ends as "timed out" and the flow goes on
(`thermal.py` `Guard.check`).

**Th-06. Where a pause may happen.** Only between stages and between meshes. The pipeline calls `thermal.between` before each
stage (`pipeline.py` lines 480 to 482). A flow may call it between meshes. A pause is never inside a timed block
(`thermal.py` module docstring). Enforcement: code, by where the calls are placed.

**Th-07. Pause accounting.**

- In the verdict: `provenance.thermal` holds `limit_c`, `resume_c`, `poll_s`, `max_wait_s`, `checks`, `paused_s` and the list of
  pauses (`pipeline.py` lines 578 to 580, `Guard.describe`). Recorded in idea 124's verdict: limit 78, resume 47, checks 9,
  paused 0 s.
- In the hardware record: a "Thermal pauses" section, with the pauses table (`run_measured.py` `write_record`, lines 560 to 570),
  and a `(paused, not counted)` mark on each load sample taken in a pause (line 535).
- In the logs: `thermal_pauses.jsonl` in the run's output root (pipeline default, line 480) and `NAME.thermal.jsonl` in the record
  folder (`run_measured.py` line 687, set as `NOSP_THERMAL_LOG`).
- A paused run is not INVALID by itself (`run_measured.py` docstring, lines 55 to 57).

**Th-08. How temperatures are read.**

| Reader | When | How | Source |
|---|---|---|---|
| Cooldown | every 60 s in the cooldown and at its end | `nvidia-smi --query-gpu=name,temperature.gpu`, RTX 3080 row first | `lanes.py` `System.gpu_temp` (lines 447 to 460) |
| Load samples during a window | every 120 s | NVML through `nvml.dll` (ctypes), no process start; nvidia-smi as a fallback | `run_measured.py` `Nvml`, `GpuReader` (lines 192 to 300) |
| Thermal guard | before each stage, and each poll while paused | `thermal.read_gpu()`: `nvidia-smi` with `temperature.gpu`, `clocks_throttle_reasons.active`, `clocks.sm` (fallback `clocks_event_reasons.active`) | `thermal.py` `QUERY_FIELDS` and `FALLBACK_FIELDS` (lines 46 to 47), `read_gpu()` (line 100) |
| After the window | once, right after the command exits, before the last load sample | `preflight.nvidia_state()` | `run_measured.py` line 757 |
| CPU temperature | not readable without administrator rights | record says "CPU temperature unreadable (needs admin)" | 124 `hardware_run.md`, P6 row |

Note the change: the notes file `thermal-cooldown.md` (2026-11-14) says the temperature is read only in idle time and never
during a run. The current code reads the GPU during the window (every load sample, and the thermal guard). The change
follows owner item 61 (2026-11-16). See OP-07.

**Th-09. The 50-minute idle after about two hours of heavy work.** The notes file `thermal-cooldown.md` (2026-11-14) says
"every 2 hours of work need 50 minute of idle", and it says the cooldown is 50 minutes after each heavy run or every two
hours of continuous heavy work. The code has no two-hour count. It runs a cooldown before every lane A box, and that cooldown
ends early below 47 C (Th-01). See OP-09.

**Th-10. Training heats the GPU.** The ml-inference-speed skill reference states "training heats the card; never train during
a timed draw or right before one", and gives the order: train before the cooldown (lane B), then let the GPU cool below 47 C
before the timed window (`.claude/skills/ml-inference-speed/references/pytorch-rtx.md` line 64; the same idea in
`.claude/skills/ml-inference-speed/references/previous-full-version-with-links.md` line 153). Enforcement: the queue's order (lane B before lane A). The queue does not
measure whether training happened in the cooldown.

**Th-11. Reading temperatures by hand.** The `hw-temps` skill reads CPU and GPU temperatures once, live, or as a threshold
check. Use it in idle time only (notes `thermal-cooldown.md`: temperature is read only in idle time, never during a run).

### 3.9 Idle-time rules and watchers

**I-01. While a window is timing, the main session only answers the user and reads the watcher.** Source: notes
`no-git-or-agents-during-timing.md`: "when a timed stage starts (QUIETSTART in the run log), only answer the user and read
monitor events". In the queue, the window starts with the line `WINDOW START` in `tools/runq/state/lanes.log` and ends with
`WINDOW END`. Enforcement: manual check.

**I-02. The idle window between runs.** Source: notes `thermal-cooldown.md` (2026-11-15 owner note: coding tasks, commits and
documentation are allowed during idle; no builds or runs); `.ignore/context/handoff_2026-11-15/05_RULES.md` (coding, commits
and docs allowed in idle, builds and runs not). What the idle window is used for, in the order the sources give:

1. Builds of the next idea's tool (the queue does this in lane B), tests, audits, merges and commits.
2. Page work (for example the Babylon.js pages in `.dsh/artifacts/`, owner item 119).
3. Workers under the parallel directive: they write code in their allow-listed files and do not build, test or run.
   Only the main session builds, tests and runs (`.agents/parallel_prompt.md`, lines 84 to 88 and 320 to 330).
4. Record drafts, the table for the owner, the todo and queue updates.

Open point OP-06: the queue itself builds and runs untimed stages during the cooldown (lane B), while the session notes
say no builds or runs in idle time.

**I-03. Subagents.** At most 50 subagents may run at once (notes `subagent-cap-50.md`; a ceiling, not a target). Read-only
auditors read and do not edit. Coding workers edit their allow-listed files only and never run git, builds, tests or flows
(`.ignore/context/handoff_2026-11-15/05_RULES.md`; `.agents/parallel_prompt.md`, rules 3, 5 and 8 of "AGENT WORKFLOW RULES").
A worker that makes no progress is stopped and re-briefed (rule 5 and rule 8 of the same section).

**I-04. Background shells.** A subagent that starts a background shell must end it before it reports. The main session lists
leftover processes when a subagent is done, and ends only those that are proven to be its own (notes `close-background-shells.md`).

**I-05. Heartbeats, elapsed time and stall detection on every background run.** Source: notes `time-checks-on-runs.md`: every
background run gets elapsed time per run, a regular heartbeat with the current stage and CPU use, and stall detection. The watch
is re-armed whenever it expires and kept for the whole run.

The queue does this by itself:

| Item | Value | Source |
|---|---|---|
| Heartbeat | every 300 s: `HEARTBEAT <lane> <idea> <box> elapsed N s, output N bytes` | `lanes.py` `Config.heartbeat_s` line 298; `System.run` lines 496 to 498 |
| Stall warning | when a box's output has not grown for 1800 s: `STALL? ...` | `Config.stall_s` line 299; lines 499 to 501 |
| Cooldown check | every 60 s: `cooldown check: GPU N C, M min left` | `cooldown()` lines 726 to 728 |
| Audit wait | every 600 s: `AUDIT WAIT <idea>: N s` | `Config.audit_beat_s` line 318; `audit_gate()` lines 822 to 825 |
| Battery wait | every 600 s: `WAIT battery` | `wait_ac()` lines 759 to 761 |

The watcher of the main session (notes `time-checks-on-runs.md`, notes `no-git-or-agents-during-timing.md`): one background
shell, writes heartbeats to a file, exits by itself before its monitor's limit. A monitor script keeps running after the
monitor expires (notes, last modified 2026-11-04), so the script must exit by itself. One writer per state file.

**I-06. Re-arming a watcher.** When a watcher expires, arm a new one in the same way. Do not stop a running window to re-arm.
A watcher that exits on a stall tells the main session that the run is stuck; the main session reads the log before it takes
any action (notes `time-checks-on-runs.md`).

**I-07. Commits.** Title only. No body and no co-author line (notes `commit-title-only.md`; `.ignore/context/handoff_2026-11-15/05_RULES.md`
line 4). The user's own rule takes precedence over the attribution reminder.

**I-08. Queue commits wait for the cooldown.** Source: notes `no-git-or-agents-during-timing.md` ("Queue commits and agent launches
for the 50-minute cooldown after the run").

### 3.10 Power rules

**P-01. The power plan and the mode belong to the owner.** The owner switches the machine's firmware mode, and the main session
checks the plan before each run (owner item 59, `.ignore/owner_decisions.md`). A Manual firmware mode makes Windows report the
plan name "Turbo" (owner item 74). Item 73 fixes the mode for the whole queue: it stays fixed and is never switched mid-queue.
The owner's item 59 also says the owner switches the power plan back before the next timed run when it was changed
(`.ignore/owner_decisions.md` line 745, round 38 item 3, says the same).

**P-02. The expected plan is in the machine's row.** `.ignore/benchmark_results/machines.json`: the AMD laptop row has
`"power_plan": "Turbo"`; the Intel row has `null` (not pinned). Preflight P3 (`preflight.py` lines 349 to 354) FAILs when the
plan differs from the row's plan, and FAILs on battery. Records of earlier queues show the plan name "Performance" (for example
the quick record of idea 103, `power: BatteryStatus 2; plan Performance`); item 74 changed the expected name to "Turbo".

**P-03. AC power is required.** See T-05.

**P-04. GPU clocks, driver settings, the GPU mode.** The workflow reads and records them. It does not change them. The
records hold the driver versions (`hardware_run.md`, "GPUs" row), the NVML SM clock and the throttle reasons per sample, and the
after-run reading (`run_measured.py` line 757). No file read for this chapter says in words "never changed" for GPU
clocks or driver settings. Only the power mode is named as the owner's (P-01). See OP-11.

**P-05. Hybrid laptop, which GPU renders.** The AMD laptop has an integrated Radeon and an RTX 3080 Laptop GPU. OpenGL programs
use the Radeon unless built with `NOSP_DEMO_PREFER_DISCRETE_GPU=ON` or set to high performance in Windows (`machines.json`,
the `note` of the AMD row; `.ignore/HARDWARE_ENVIRONMENT_WARNING.md`, section 1 item 2 and section 2 check 4). Preflight P2 gives WARN for a hybrid machine
without `--expect-gpu` (`preflight.py`, docstring lines 16 to 18). Enforcement: record only.

**P-06. What gets recorded about power.** `verdict.json` `provenance.hardware` holds `power_plan` and `battery_status`
(`pipeline.py` `_hardware`, lines 263 to 278). The hardware record holds the same facts before the run (`facts_before`).

**P-07. The ASUS mode skill.** The environment includes the `asus-mode` skill, which can switch the ASUS firmware mode. The
workflow files do not say whether an agent may use it. Owner items 59 and 73 say the owner switches the mode. Treat the skill
as owner-only until the open point is settled. See OP-11.

---

## 4. Reference tables

### 4.1 Constants of the queue (`tools/runq/lanes.py`)

| Name | Value | Line | Meaning |
|---|---|---:|---|
| `TIMED_WORDS` | draw, tim, score, summary, render, gpu, bench, pick | 79 | a stage name with one of these is refused in lane B |
| `HEAVY_KINDS` | build, untimed | 81 | lane B boxes that go first in the heavy slot |
| `BELOW_NORMAL_PRIORITY_CLASS` | 0x4000 | 82 | lane B priority on Windows |
| `BUILD_JOBS_ENV` | `CMAKE_BUILD_PARALLEL_LEVEL` | 83 | build parallelism while lane A cools |
| `OK_QUICK_EXITS` | (0, 3, 4) | 84 | quick exits that count as "the wiring ran" |
| `SKIP_DIRS` | __pycache__, .pytest_cache, build, out | 85 | not hashed |
| `CPU_SCANNER` | `tests/lint/test_no_cpu_network_work.py` | 86 | the CPU guard's scanner, loaded by path |
| `ALLOW_CPU_TRAIN_ENV` | `NOSP_ALLOW_CPU_TRAIN` | 87 | refuses the queue when set (not empty, not 0) |
| `CPU_BLOCK_LINES` | 10 | 88 | BLOCKED lines per idea before a count |
| `Config.temp_limit` | 47.0 C | 292 | cooldown ends below this |
| `Config.poll_s` | 60.0 s | 293 | cooldown and wait poll |
| `Config.cooldown_max_s` | 50 x 60 s | 294 | cooldown cap since last heavy run |
| `Config.first_cooldown` | True | 295 | first run cools too |
| `Config.ort_threads` | 3 | 296 | `NOSP_ORT_THREADS` for untimed boxes |
| `Config.quiet_tries` | 4 | 297 | quiet check tries before it runs anyway |
| `Config.heartbeat_s` | 300 s | 298 | heartbeat interval |
| `Config.stall_s` | 1800 s | 299 | stall warning after no new output |
| `Config.measured_args` | from `--measured-args` | 303 | extra flags for every window |
| `Config.cooling_build_jobs` | 2 | 306 | build parallelism while cooling (0 = no cap) |
| `Config.heavy_slot_s` | 600 s | 307 | heavy lane B first for this long after a heavy run |
| `Config.stable_start` | False | 309 | opt-in stable-temperature start |
| `Config.stable_max_c` | 50.0 C | 310 | stable start limit |
| `Config.stable_slope_c_per_min` | 0.1 | 311 | stable start slope limit |
| `Config.stable_window_s` | 300 s | 312 | stable start window |
| `Config.audit_pause` | True | 316 | pause lane A for an agent audit |
| `Config.audit_pending` | `tools/runq/state/AUDIT_PENDING.json` | 317 | the pause file |
| `Config.audit_beat_s` | 600 s | 318 | audit wait log interval |
| `Config.allow_cpu_network` | () | 321 | `--allow-cpu-network IDEA` (owner override, logged) |
| `Config.timed_lock` | `tools/runq/state/TIMED_RUN.lock` | 323 | the lock of a measured window (try / finally) |
| `Config.auto_graduate` | False | 324 | apply a clean full-run PASS by itself (`--auto-graduate`); off by default |
| quiet watcher call | `-Need 6 -Threshold 1.5 -LimitMinutes 15` | 474 to 475 | the quiet check's thresholds |

### 4.2 Constants of the wrapper, preflight, and thermal guard

| Name | Value | File and line | Meaning |
|---|---|---|---|
| `EXIT_PREFLIGHT_FAIL` | 4 | `run_measured.py` 89 | nothing launched (enforced mode) |
| `EXIT_LOAD_INVALID` | 6 | `run_measured.py` 90 | measured under foreign load (enforced mode) |
| `EXIT_LAUNCH_FAILED` | 3 | `run_measured.py` 91 | command could not start, or bad usage |
| `--sample-interval` default | 120 s | `run_measured.py` 606 | foreign load and GPU sample interval |
| `--sampler` default | powershell | `run_measured.py` 607 | the other choice is `ctypes` (`load_sampler.py`) |
| `DEFAULT_MAX_CPU_LOAD` | 8.0 % | `preflight.py` 62 | foreign-load limit when the machine is unknown |
| machine row, AMD laptop | `max_cpu_load_pct` 8; `power_plan` Turbo | `machines.json` | the limit and plan of this laptop |
| machine row, Intel laptop | `max_cpu_load_pct` 15; `power_plan` null | `machines.json` | not used on this laptop |
| `ON_BATTERY` | {1, 4, 5} | `preflight.py` 65 | `BatteryStatus` values that mean battery (preflight P3) |
| `DEFAULT_LIMIT_C` | 78.0 C | `thermal.py` 39 | guard pauses at or above |
| `DEFAULT_RESUME_C` | 47.0 C | `thermal.py` 40 | guard resumes below |
| `DEFAULT_POLL_S` | 60.0 s | `thermal.py` 41 | poll while paused |
| `DEFAULT_MAX_WAIT_S` | 4 x 3600 s | `thermal.py` 42 | give-up time for a pause |
| `THERMAL_BITS` | 0x20 SW thermal slowdown; 0x40 HW thermal slowdown | `thermal.py` 49 | pause triggers |
| `OTHER_BITS` | 0x4 SW power cap; 0x8 HW slowdown; 0x80 HW power brake | `thermal.py` 50 | recorded, do not pause |
| `DEFAULT_TIMED_NAMES` | draw, time, timing, live, measure, pick, lights | `pipeline.py` 66 | timed stage names in a flow |
| `ENV_COSMETIC` | `NOSP_COSMETIC_CHANGE` | `pipeline.py` 124 | cosmetic override variable |
| max network stage (idea 149 config) | 30 min | `playground/149_gpu_resident_visibility/configs/gpu_resident_visibility.json` 93 | estimate limit |

### 4.3 Files written by a window

| File | Written by | When | Meaning |
|---|---|---|---|
| `playground/_output/<idea>/<mode>/hardware_run.md` | `run_measured.py` `write_record` | every window that started | the record, read by people |
| `playground/_output/<idea>/<mode>/hardware_run.json` | same | same | the record, with every sample and wall-clock box |
| `hardware_run.PREFLIGHT_FAILED` | `run_measured.py` 720 | a preflight check failed | marker; the run may still have gone on |
| `hardware_run.LOAD_INVALID` | `run_measured.py` 783 | a counted load sample was above the limit | marker; the record says INVALID |
| `hardware_run.LAUNCH_FAILED` | `run_measured.py` 791 | the command could not start | marker; the record says NOT MEASURED |
| `hardware_run.thermal.jsonl` | the guard, through `NOSP_THERMAL_LOG` | a pause started or ended | pause log, read into the record |
| `verdict.json` | the flow (`pipeline.py`) | the flow ends with a verdict | the verdict and its provenance |
| `state.json` | the flow | each stage | resume state |
| `failure_audit.md` and `.json` | `tools/runq/failure_audit.py` | after a full run, or a blocked quick run | the first-pass report |
| `done_meshes.json` | `thermal.DoneList` | a guarded stage, per mesh | finished meshes of a stage |
| `tools/runq/state/lanes.log` | `lanes.py` `log()` | every queue event | the queue's log |
| `tools/runq/state/hashes.json` | `lanes.py` `State` | a passing tests box or a passing quick run | the hashes used to skip work |
| `tools/runq/state/boxes/<idea>__<box>.txt` | `lanes.py` `out_path()` | every box | the box's own output |
| `tools/runq/state/records/<idea>.txt` | `lanes.py` `record()` | after a full run | the record draft (dry run) |
| `tools/runq/state/AUDIT_PENDING.json` | `lanes.py` `audit_gate()` | the audit says an agent audit is needed | the pause file; delete it to resume |
| `tools/runq/state/TIMED_RUN.lock` | `lanes.py` `timed_window()` | at the start of each measured window, removed at its end | a timed run is open; `timed_lock.py --check` reads it |
| `tools/runq/state/flags/<idea>__<mode>.HARDWARE_INVALID` | `lanes.py` `hardware_check()` | the hardware record is INVALID | the full run is not clean for graduation; a later VALID record of that mode clears it |

### 4.4 Log lines the queue writes

| Line | Meaning | Source |
|---|---|---|
| `START A <idea> <box>` / `END A <idea> <box> exit=N seconds=N` | a box began or ended | `run_box()`, lines 619 and 629 |
| `SKIP A <idea> <box>: <reason>` | the box was skipped, with the reason (for example `code hash equals the last quick run's`) | `run_box()`, line 608; `skip_reason()` |
| `WAIT cooldown_s=N (<reason>)` | cooldown ended, with the reason | `cooldown()`, line 748 |
| `WAIT battery: on battery for N s` | the queue waits for AC | `wait_ac()`, line 761 |
| `WAIT quiet_s=N (quiet)` or `(NOQUIET: ...)` | quiet check result | `quiet()`, lines 779 to 780 |
| `WINDOW START <idea> <box> (NOSP_WAIT_COOLDOWN_S=N NOSP_WAIT_QUIET_S=N)` | a window opens | `run()`, line 1007 |
| `WINDOW END <idea> <box>` | a window closed | `run()`, line 1012 |
| `RECORD <idea>: record_verdict.py --dry-run exit N, draft in ...` | the record draft is ready | `record()`, lines 796 to 797 |
| `AUDIT <idea> <mode>: VERDICT, N flag(s), first guess CAUSE, needs_agent_audit=BOOL` | the first-pass audit | `audit_gate()`, lines 809 to 810 |
| `AUDIT PAUSE <idea> <mode>: lane A waits ...` | the pause began | `audit_gate()`, line 819 |
| `AUDIT RESUME <idea> after N s` | the pause ended | `audit_gate()`, line 826 |
| `BLOCKED <idea>: ...` | the idea will not run | `after()`, lines 654 and 668; `cpu_guard()` |
| `CPU guard <idea>: no CPU network work` | the scan is clean | `cpu_guard()`, line 874 |
| `CPU EXEMPT <idea>: ...` | a CPU network hit covered by a `cpu_network_work` exemption | `cpu_guard()`, line 872 |
| `OWNER OVERRIDE <idea>: ...` | a CPU network hit let through by `--allow-cpu-network` | `cpu_guard()`, lines 878 to 879 |
| `HEARTBEAT`, `STALL?` | watch lines | `System.run()`, lines 498 and 500 |
| `SUMMARY blocked <idea>: ...`, then `DONE` | the queue ended | `run()`, lines 1026 to 1030 |
| `HARDWARE VALID`, `HARDWARE NOT VALID`, `HARDWARE INVALID <idea> <mode>: ...` | the hardware record after a window; INVALID also writes the flag file | `hardware_check()`, lines 916 to 938 |
| `WAIT timed lock held by ...`, `TIMED LOCK stale lock ignored` | another measured run holds `TIMED_RUN.lock`, or a stale lock was replaced | `timed_window()`, lines 900 to 909 |
| `GRADUATE CHECK <idea>: clean` / `not clean: <reasons>` / `could not run` | the graduation check after a full PASS (checks only, unless `--auto-graduate`) | `graduate_check()`, lines 956 to 965 |
| `NOT CLEAN <idea> full: ...` | a full run whose hardware record is INVALID is not clean | `hardware_check()`, line 940 |
| `SUMMARY hardware INVALID <idea> <mode>: ...` | listed at the end of the queue | `run()`, line 1029 |

### 4.5 Status words in the hardware record

| Status | Meaning | Written when | Verdict and graduation |
|---|---|---|---|
| `VALID` | no counted load sample above the limit, no launch failure | the run finished | the verdict stands; graduable (rule 11) |
| `INVALID: measured under foreign load` | a counted sample was above the limit | `invalid` in `run_measured.py` 787 | record-only: exit code kept; not graduable |
| `PREFLIGHT FAIL (<checks>), ran anyway` | a preflight check failed and record-only let the run go on | `run_measured.py` 783 | not graduable |
| `NOT RUN (preflight FAIL: ...)` | enforced mode stopped before launch | `run_measured.py` 722 | no verdict |
| `NOT MEASURED: command could not be launched (...)` | the command did not start | `run_measured.py` 792 | no verdict |

### 4.6 Exit codes that matter in this chapter

| Code | Who | Meaning |
|---|---|---|
| 0 | flow | PASS (or the command's own 0) |
| 1 | flow | ERROR; in lanes, blocks a quick run |
| 2 | flow, or `lanes.py` | environment missing; or the queue refused to start (env variable set, or a bad queue file) |
| 3 | flow | INCOMPLETE or NOT_IMPLEMENTED; for `run_measured.py`, a usage error or a launch failure |
| 4 | flow | FAIL; for `run_measured.py`, a preflight FAIL in enforced mode |
| 6 | `run_measured.py` | the run was INVALID under foreign load, in enforced mode |
| 1 | `lanes.py` | the queue ended with a blocked idea (`return 1 if self.blocked`) |

Sources: `PLAYGROUND_RULES.md` section 2; `run_measured.py` lines 67 to 69; `lanes.py` lines 973 and 1031.

### 4.7 Files of the notes and the rules that this chapter cites

| File | What it says, in short |
|---|---|
| `playground/PLAYGROUND_RULES.md` rules 2, 3, 4, 5, 8, 9, 10, 11, 13, 14 | exit codes, verdicts, gate, quick, flow, no fake data, integrity, graduation, winners frozen, GPU for network work |
| `.agents/AGENTS.md` shell rules, line 285 | only one thing during timing; parallel editors own disjoint files |
| `.agents/parallel_prompt.md` | the parallel directive: main session alone builds, tests and runs; worker rules |
| `.ignore/owner_decisions.md` items 11 (line 894), 59, 61, 62, 64, 73, 74, 76, 80, 82, 112 to 124 | the owner's decisions; the rule items |
| `.ignore/todo/todo.md` line 62 | `quick-runs-first-then-audit` |
| `.ignore/todo/queue.md` section 1 | the queue's order, the standing order, the list of waiting ideas |
| `.ignore/implementation/failure_audit_flow.md` | the audit pause flow |
| `.ignore/HARDWARE_ENVIRONMENT_WARNING.md` | why the hardware record exists; the checks; the machines |
| notes folder files | `thermal-cooldown`, `no-git-or-agents-during-timing`, `time-checks-on-runs`, `check-stale-run-chains`, `never-kill-queue-parent`, `build-only-no-heavy-runs`, `local-ci-only`, `close-background-shells`, `parallel-only-invariant-tests`, `subagent-cap-50`, `inference-check-before-queue`, `auto-graduate-clean-pass`, `commit-title-only`, `todo-and-queue-files`, `gpu-inference-rule` (paraphrased in this chapter, not quoted) |

---

## 5. What passes and what fails

### 5.1 Unit tests and self-checks

| Outcome | Meaning | Next step |
|---|---|---|
| Exit 0 | tests pass; the tests hash is stored | lane A may go on |
| Exit non-zero | the idea is blocked (`after()`, lines 650 to 654) | fix inside the idea, then queue again |

### 5.2 Pre-check

| Outcome | Meaning | Next step |
|---|---|---|
| Room well above the baseline spread | the learned part has room | write the four answers, fix the gate, then the quick run |
| Room under about 2 % | no room | put to rest; not queued (rule 14) |
| Room below the baseline spread | cannot be decided | state that in the plan; decide with the owner |
| `GateFailed` from the headroom audit (exit 5 with `stop_if_nothing_to_learn`) | FAIL: nothing to learn | the flow ends; the verdict is FAIL |
| Network stage estimated over 30 min | fix before the run | the estimate stage raises INCOMPLETE; change the stage |

### 5.3 Quick run

| Exit | Hardware record | Queue action | Meaning |
|---|---|---|---|
| 0, 3 or 4 | VALID | next box; state hash stored | the wiring ran; the result is still a quick result |
| 0, 3 or 4 | INVALID | next box; state hash stored | the wiring ran; the record says INVALID, which matters only for the full run |
| 1 | any | idea blocked; full run skipped; audit runs | ERROR |
| 2 | any | idea blocked; full run skipped; audit runs | environment missing |
| not launched | NOT MEASURED | counted as OK (exit 3 is in `OK_QUICK_EXITS`); the code hash is stored and the next pass skips it | a launch failure is not a result, but the queue treats it as one (OP-12) |

The last row follows from `OK_QUICK_EXITS` (line 84). The wrapper's exit 3 and the flow's exit 3 are the same number, so
the queue cannot tell them apart. Read the record's status to tell them apart. Open point OP-12 covers the overlap.

### 5.4 Full run

| Flow exit | Record | Verdict | What the queue does next | What the owner gets |
|---|---|---|---|---|
| 0 PASS | VALID, integrity OK, clean | PASS | record draft; audit only if flagged; graduates at once (rule 11) | told after the graduation |
| 0 PASS | INVALID or flagged | PASS | record draft; audit runs; the PASS is reported first, not graduated (rule 11; owner item 122) | the PASS and its record |
| 4 FAIL | any | FAIL (final) | record draft; audit runs; audit pause if needed | the FAIL, with the audit's cause and decision |
| 3 INCOMPLETE | any | INCOMPLETE | record draft; audit runs; audit pause if needed | one re-run after a fix, then BLOCKED (section 3.6) |
| 1 ERROR | any | ERROR | record draft; audit runs (it needs the agent audit) | re-run once after a fix, then BLOCKED |
| 2 environment missing | any | none | nothing written | fix the environment |
| BROKEN integrity | any | ERROR (`check_integrity.bat`, exit 1) | never reaches the gate | fix the idea; re-run |

### 5.5 A window with a bad record

| Record state | Verdict | Graduation | Source |
|---|---|---|---|
| INVALID, record-only | the flow's verdict stands | no | `run_measured.py` 787 and 788; owner item 11 (line 894) |
| INVALID, enforced | no flow verdict; the wrapper exits 6 | no | `run_measured.py` 788 |
| PREFLIGHT FAIL, ran anyway | the flow's verdict stands | no | `run_measured.py` 783 |
| NOT MEASURED | no verdict | no | `run_measured.py` 792 to 793 |

### 5.6 The audit pause

| Event | Result |
|---|---|
| The audit report says `needs_agent_audit` and the pause is on | `AUDIT_PENDING.json` is written; lane A waits |
| The main session finishes the read-only audit and deletes the file | lane A goes on; `cool_clock` is set, so the next heavy box waits its turn |
| The pause is switched off (`--no-audit-pause`) | the report is written; no pause |
| The report does not need an agent audit | no pause |

Sources: `audit_gate()` (`lanes.py` lines 799 to 827), `failure_audit_flow.md` section 1, owner item 76.

---

## 6. Rules

### 6.1 Rules for every kind of run

Each rule has a number, its source, and how it is enforced (code, a named test, or the words "manual check").

**RUN-01. Quick runs prove the wiring only.** Source: `PLAYGROUND_RULES.md` rule 5. Enforcement: manual check. A quick
result never goes into a README or into `todo.md`.

**RUN-02. Only the full run gives a verdict.** Source: `PLAYGROUND_RULES.md` rules 3 and 5. Enforcement: code (the flow writes
`full/verdict.json` only in full mode, `pipeline.py` `_provenance`, and the wrapper names the record by mode, `run_measured.py`
`playground_target`, line 107).

**RUN-03. Every run writes `verdict.json`.** Source: rule 3. Exit codes 0, 1, 3 and 4 always write it; exit 2 happens before the
flow starts. Enforcement: code (`pipeline.py`, `flow_common.write_verdict`).

**RUN-04. The gate is declared before the first full run and does not move.** Source: rule 4; `PLAYGROUND_RULES.md` section 8
("Declare the gate twice, decide once"). Enforcement: code (`tests/lint` integrity checks; `verdict-matches-gate`, rule 10).

**RUN-05. Integrity first.** `run_all.bat` calls `check_integrity.bat --static --write-verdict` before the flow. A BROKEN
idea ends with exit 1 and an ERROR verdict. Source: rule 10. Enforcement: code, check name `launcher` and `verdict-is-legitimate`
(`_shared/integrity.py`).

**RUN-06. No fake data.** Source: rule 9. Enforcement: code, check `no-fake-data` (rule 9 lint, `playground_rule9_lint` CTest).

**RUN-07. Nothing is timed on the CPU when the CPU is not the work.** Source: rule 14; owner items 123 and 124. Enforcement:
code: `cpu_guard()` in lanes (lines 848 to 887), `tests/lint/test_no_cpu_network_work.py`, the refusal of
`NOSP_ALLOW_CPU_TRAIN` (`env_refusal()`, lines 416 to 424), and `scripts/cpu_network_rule.py` in ideas 149 and later.

**RUN-08. Training on the GPU, always.** Source: rule 14; owner item 123. Enforcement: code (`gpu_train.resolve_device`
raises unless CUDA, or `NOSP_ALLOW_CPU_TRAIN=1` in unit tests).

**RUN-09. Network stages: device, rows and estimate before a full run.** Source: rule 14. Enforcement: code for idea 149 (the
`estimate` stage); manual check for other ideas.

**RUN-10. A stage over about 30 min is fixed before the run.** Source: rule 14. Enforcement: code for idea 149
(`max_network_stage_minutes` 30, `run_flow.py` lines 421 to 422); manual check for other ideas.

**RUN-11. Quick first, then audit, then one table, then full runs the owner approves.** Source: rule 14 (last paragraph);
`.ignore/todo/todo.md` line 62; `.ignore/todo/queue.md` section 1. Enforcement: manual check (OP-02).

**RUN-12. A winner is never re-run, re-built or edited without the owner's answer.** Source: rule 13; owner item 112.
Enforcement: manual check; the lint `tests/lint/test_winning_ideas.py` checks the copy against its manifest.

**RUN-13. A clean full PASS graduates at once, as it is, and the owner is told afterwards.** Source: rule 11; owner item 122 (i).
Enforcement: manual check of "clean" (every cost counted, a VALID record, integrity not BROKEN, no reported arm faster than the
gated one). The tool is `tools/docs/graduate_idea.py`.

**RUN-14. Before a full run is queued, the four failure sources are answered in the plan.** Source: owner item 114. Enforcement:
manual check (todo `shared-headroom-precheck`).

**RUN-15. A learned idea's runtime path gets the inference pass before a full run.** Source: notes `inference-check-before-queue.md`
and `.claude/skills/ml-inference-speed`. Enforcement: manual check.

### 6.2 Rules for timed windows (quick and full)

**T-01 to T-14.** Written out in section 3.7 with their sources and enforcement.

**T-15. Cooling before the window.** Source: section 3.8 (Th-01). Enforcement: code (`cooldown()`).

**T-16. AC power at the start of the window.** Source: section 3.7 (T-05). Enforcement: code at the start.

**T-17. A quiet machine before the window.** Source: `lanes.py` `quiet()`, `watch_quiet_gpu.ps1`. Enforcement: code; a NOQUIET
result runs the window anyway and the log says so.

### 6.3 Thermal rules

**Th-01 to Th-11.** Written out in section 3.8.

### 6.4 Idle-time rules

**I-01 to I-08.** Written out in section 3.9.

### 6.5 Power rules

**P-01 to P-07.** Written out in section 3.10.

### 6.6 Decision table: may I do X right now?

Read the row for the action, then the column for the state. "Yes" means allowed. "No" means not allowed. "Queue only" means
only the queue may do it, in its own box, in its own order. "Owner only" means the owner decides. "Owner approval" means the
main session asks first.

States:

- **Nothing running**: no window open, no box running, no audit pause.
- **Quick run running**: a lane A quick window is open (`WINDOW START` without `WINDOW END` for a quick box).
- **Full run timing**: a lane A full window is open.
- **Cooldown**: lane A is waiting for the GPU to cool, or for the 50-minute cap. Lane B may be running in it.
- **Audit pause**: `AUDIT_PENDING.json` exists and lane A waits.

| Action | Nothing running | Quick run running | Full run timing | Cooldown | Audit pause |
|---|---|---|---|---|---|
| Answer the user, read the queue log or the watcher file | Yes | Yes | Yes | Yes | Yes |
| Read repo files, small reads | Yes | No | No | Yes | Yes |
| Edit a repo file (code, docs, plans) | Yes | No | No | Yes (no builds or runs) | Yes |
| Edit `todo.md` or `queue.md` (small edits, no git: rule 15) | Yes | Small edits only (rule 15, OP-01) | Small edits only (rule 15, OP-01) | Yes | Yes |
| Git commit (title only) | Yes | No | No | Yes | Yes (before the pending file is deleted; recommended) |
| Git status, diff or log loops | Yes, small | No | No | Yes, small | Yes |
| Unit test, one idea folder (seconds) | Yes | No | No | Queue only (lane B) | Yes |
| Build a tool (`build_tool.bat`, cmake, ninja) | Yes | No | No | Queue only (lane B, two jobs) | Yes |
| Run the pre-check (GPU timing) | Not recommended in any state (OP-17); allowed only with no run pending | No | No | No | No |
| Quick run (through the queue) | Yes, after AC, cooldown, quiet, and a stale-chain check | Already running | No | Queue only, after the cooldown | No (queue waits) |
| Full run (through the queue) | Owner approval first; then as for a quick run | No | No | Queue only, after the cooldown | No (queue waits) |
| Read-only audit agent | Yes (within 50) | No | No | Yes | Yes (this is the audit step) |
| Coding worker (edits its allow-list only) | Yes | No | No | Yes | Yes |
| Worker that builds, tests or runs | Main session only | No | No | No | No |
| Silent watcher | Yes | Yes (needed) | Yes (needed) | Yes | Yes |
| Start a run chain without a stale-chain check | No | No | No | No | No |
| Kill a process | Owner approval; only the queue's own PIDs, never its parent | Owner approval | Owner approval | Owner approval | Owner approval |
| Change the power plan, firmware mode, GPU clocks or driver | Owner only | Owner only | Owner only | Owner only | Owner only |
| Edit another idea, the engine, `playground/_shared/`, or a winner | No, without the owner's answer | No | No | No | No |

Sources of each row: sections 3.1 to 3.10 and 6.1 to 6.5 of this chapter. Rows marked "recommended" or "OP" have no
source that states them; they are listed in section 10.

---

## 7. Worked examples

These examples are taken from files in the repository. Each is shortened, and each names its path.

### 7.1 A real todo entry: `quick-runs-first-then-audit`

`.ignore/todo/todo.md`, line 62 (first part, shortened):

```
- [ ] 🔥 **HIGH PRIORITY** 🆕 **quick-runs-first-then-audit** (owner, 2026-11-18: "before running any timed run, run all the quick runs and audit them before we run the full run"): STANDING ORDER: (1) run the QUICK run of every idea that is waiting (149, 150, 154, 155, 156, 157, 131, 146, 147, 148, 129, 123 if cleared), one after another; (2) audit every quick run before any full run: wiring errors, the time per stage, the estimate for the full run (network rows, device, hours), CPU network work, cache hit rates, the room to win against the gate; (3) give the owner one table: idea, quick result, estimated full-run time, room, recommendation (run / fix first / rest); (4) only then the full runs the owner approves, shortest and most promising first.
```

What to learn from it: the order has four steps. The entry is a standing order. The rule itself is in `PLAYGROUND_RULES.md` section 14 (last paragraph). Enforcement is manual (OP-02).

### 7.2 A real queue state: the quick window of idea 155, and the next idea's cooldown

`tools/runq/state/lanes.log`, lines from 2026-11-18 12:43:39 to 12:45:43 (excerpt, shortened):

```
2026-11-18T12:43:39 quiet watcher exit 0: QUIET after 190s
2026-11-18T12:43:39 WAIT quiet_s=191 (quiet)
2026-11-18T12:43:39 WINDOW START 155_pooled_mask_vs_whole_mesh quick (NOSP_WAIT_COOLDOWN_S=1 NOSP_WAIT_QUIET_S=191)
2026-11-18T12:43:39 START A 155_pooled_mask_vs_whole_mesh quick
2026-11-18T12:45:34 END A 155_pooled_mask_vs_whole_mesh quick exit=3 seconds=115
2026-11-18T12:45:34 WINDOW END 155_pooled_mask_vs_whole_mesh quick
2026-11-18T12:45:34 SKIP B 156_structure_walk_time_check build: tool sha256 equals the pinned tool_sha256
2026-11-18T12:45:34 START B 156_structure_walk_time_check pins
2026-11-18T12:45:34 END B 156_structure_walk_time_check pins exit=0 seconds=0
2026-11-18T12:45:34 START B 156_structure_walk_time_check tests (below-normal priority)
2026-11-18T12:45:39 END B 156_structure_walk_time_check tests exit=0 seconds=5
2026-11-18T12:45:40 cooldown check: GPU 40.0 C, 49.9 min left
2026-11-18T12:45:40 WAIT cooldown_s=1 (GPU 40 C below 47 C)
```

What to learn from it: the quick window took 115 s and exited 3 (INCOMPLETE), which counts as a wiring run. The next idea's
build was skipped because its tool's hash matched the pin. Its pins and tests ran in lane B at below-normal priority. The
cooldown ended at once because the GPU read 40 C. The quiet check before the window took 191 s.

### 7.3 A real hardware record: idea 124's full run, measured under foreign load

`playground/_output/124_occlusion_visible_part_lod/full/hardware_run.md` (first lines and the check table, shortened):

```
# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\...\playground\124_occlusion_visible_part_lod\run_all.bat`
- started 2026-11-18T03:50:25+00:00, ended 2026-11-18T08:18:50+00:00, 16106 s; command exit code 4
- mode: record-only; wrapper exit code 4
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 2.7 % (limit 8 %, provisional); ... |
### During the run
| P4 load (during) | FAIL | foreign load during #1 3.7 % / during #2 3.4 % / ... during #42 17.3 % ... worst at during #42: AUEPMaster 113.5 % of a core, git 105.8 % of a core, GitHubDesktop 26.4 % of a core |
```

What to learn from it: the verdict is FAIL (exit 4) and the record is INVALID. Record-only mode kept the flow's exit code.
The worst sample was 17.3 % against the 8 % limit. The processes named in the sample are the cause. The verdict stands with
its record named (owner item 11, `.ignore/owner_decisions.md` line 894). The idea cannot graduate on a FAIL anyway, but a PASS
with this record could not graduate either (rule 11).

### 7.4 A real verdict: idea 124, FAIL with its provenance

`playground/_output/124_occlusion_visible_part_lod/full/verdict.json` (keys and the thermal block, shortened):

```json
{
  "idea": "124_occlusion_visible_part_lod",
  "verdict": "FAIL",
  "exit_code": 4,
  "mode": "full",
  "finished_utc": "2026-11-18T08:18:42+00:00",
  "provenance": {
    "thermal": {"limit_c": 78.0, "resume_c": 47.0, "poll_s": 60.0, "max_wait_s": 14400.0,
                "checks": 9, "paused_s": 0.0, "pauses": []},
    "hardware": {"machine_id": "amd-5900hs-laptop", "power_plan": "Turbo", "battery_status": 2},
    "git_dirty": true
  }
}
```

What to learn from it: `mode` is `full`, so this is a full-run verdict. The thermal block shows the guard was on, with
nine checks and no pauses. The hardware block names the machine and the plan. `git_dirty` is true; the flow records it with the commit
(`_git_state`, `pipeline.py` lines 281 to 293).

### 7.5 A quick record that counts: idea 121, quick exit 3, VALID

`playground/_output/121_occlusion_cell_mask_one_mesh/quick/hardware_run.json` (keys read with a script, shortened):

```
status: VALID
exit: 3
command_exit: 3
check_during: P4 load (during) PASS, foreign load end 0.8 % (limit 8 %)
```

What to learn from it: a quick run can exit 3 (INCOMPLETE) and still be a valid, OK quick run. The queue counts it as OK
(`OK_QUICK_EXITS` contains 3). The verdict is quick, so it is never a result.

### 7.6 A launch that did not measure anything: idea 103, quick, WinError 1314

`playground/_output/103_occlusion_ray_subtree_skip/quick/hardware_run.md` (header, shortened):

```
# Measured run: NOT MEASURED: command could not be launched (cmd: SetInformationJobObject failed: [WinError 1314] A required privilege is not held by the client.)
- command: `cmd /c call ...\103_occlusion_ray_subtree_skip\run_all.bat --quick`
- mode: record-only; wrapper exit code 3
```

What to learn from it: the pinning job could not set the HIGH priority limit. The pin itself was kept (see 124's record,
which says "HIGH on the launched process only"). A launch failure is not a result, and no verdict is written for it. Owner
item 73 and the commit that fixed the job's priority handling record this case. The wrapper's exit 3 is not a flow verdict.

### 7.7 A stale-chain check, by command

The steps of rule T-07 as commands. Read-only list (PowerShell, from the notes file `check-stale-run-chains.md`):

```
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'retime|timed_gpu|watch_quiet_gpu|run_measured|tools/runq/lanes' } | Select-Object ProcessId, Name, CommandLine
```

What to learn from it: the list says which processes exist. Decide with the owner before stopping any process that this
session did not start. The skill `stop-run-chain` lists and stops whole trees.

---

## 8. Checklist

Use this list for every kind of run. Tick each line. If a line cannot be ticked, stop.

**Before any window (quick or full)**

- [ ] The owner has approved this run (full runs), or the queue has it (quick runs).
- [ ] The quick run of this idea is done and audited (full runs; standing order, OP-02).
- [ ] The gate is declared in the idea's README, and it has not moved since (rule 4).
- [ ] Integrity is not BROKEN (`check_integrity.bat --static` passes, or the queue's integrity box does).
- [ ] No CPU network work is left in the idea, or it is declared in a config as `cpu_network_work` and the owner confirmed it.
- [ ] The network stages are on CUDA and the estimate is under the limit (30 min for idea 149; manual for others).
- [ ] The four failure sources are answered in the plan (owner item 114).
- [ ] The idea is not a winner, and it is not a graduated copy (rule 13).
- [ ] The stale-chain list shows nothing from an earlier session (T-07).
- [ ] No other session runs a heavy job (T-08).
- [ ] The machine is on AC power (T-05).
- [ ] The power plan is the one the machine row names (P-02). The owner set it (P-01).
- [ ] The silent watcher is armed (T-09, I-05).
- [ ] The main session has no commits, builds or agents in progress, and no file changes are pending (T-02).
- [ ] The preview server is stopped (`PLAYGROUND_RULES.md` section 15).
- [ ] The timed-run lock is free: `tools/runq/timed_lock.py --check` (the queue holds `TIMED_RUN.lock` during a window).

**During a window**

- [ ] Only answer the user and read the watcher (I-01).
- [ ] No commit, no file change in the repo, no agent (T-02).
- [ ] The heartbeat keeps arriving. If it stops, read the log before acting.
- [ ] The thermal pauses, if any, are logged and counted (Th-07).

**After a window**

- [ ] Read `hardware_run.md`: status VALID or not, the samples, the pauses (section 4.5).
- [ ] Read `verdict.json`: mode, verdict, exit code, provenance (section 7.4).
- [ ] Read `failure_audit.md` if it exists. If the audit pause is on, the read-only audit is done before the file is deleted.
- [ ] The record draft in `tools/runq/state/records/<idea>.txt` is applied by the main session, without `--dry-run`, then committed (title only).
- [ ] A clean PASS with a VALID record graduates at once, as it is (rule 11), and the owner is told afterwards.
- [ ] A PASS that is not clean is reported to the owner first.
- [ ] INCOMPLETE or ERROR: one re-run after a fix, then BLOCKED (section 3.6).
- [ ] Put the quick results into the one table for the owner. Do not write quick results into a README or as a result.

**Pre-check**

- [ ] The room is stated in % in the plan.
- [ ] Under about 2 % room: the idea is put to rest, not queued (rule 14).
- [ ] The pre-check numbers are called indicative, and the main session re-measures on a quiet machine.

**Re-runs**

- [ ] The result is INCOMPLETE or ERROR, not PASS or FAIL.
- [ ] The fix is inside the idea and is logged.
- [ ] The re-run is the one re-run allowed. Count it.
- [ ] For an INVALID record only: use `run_measured.py --rerun-timed-only`, not a full re-run.

---

## 9. Common mistakes and their fix

Each mistake below is taken from a file in the repository (an owner decision, an audit, a fix note, or a record).

| Mistake | What the files record | Fix |
|---|---|---|
| Starting a full run without its quick run | The standing order (`.ignore/todo/todo.md` line 62; `.ignore/todo/queue.md` section 1, ORDER NOW) asks for every quick run and its audit before any full run. | Run the quick run, audit it, then ask for the full run. |
| Treating a quick exit 3 or 4 as a result | Rule 5 (`PLAYGROUND_RULES.md`). | Read it as a wiring result only. Put the result in the table, not the README. |
| Training a network on the CPU | Owner item 123; notes `inference-check-before-queue.md` (training on the CPU for about 2 h 45 min; "no CPU training, ever"). | Train with `gpu_train.resolve_device()` on CUDA. The guard refuses otherwise. |
| An untimed stage running network rows on the CPU for hours | Owner item 123: an envelopes stage ran about 6.8 billion network rows on the CPU for about 5 h 10 min, with the GPU idle. | Estimate every network stage before the run (rule 14). Move it to the GPU. |
| Inference outside the gated time | Owner item 115 and the failure audit's `counted_loss` flag. | Count every cost of the method inside the gated time (rule 14). |
| A foreign process during the window | The 124 record: git at 105.8 % of a core and AUEPMaster (an ASUS utility) at 113.5 % of a core in sample #42; INVALID. | No commits, no agents, no file changes during a window (T-02). Watch the samples. |
| A commit or agent during a window | Notes `no-git-or-agents-during-timing.md` (commits and subagents during a timed stage made records INVALID). | Queue commits and agents for the cooldown. |
| Running on battery | Owner item 82: a full run ran on battery, the battery ran down, and the queue died with it. | AC first. The queue waits (`wait_ac`). |
| A plan name that does not match | Owner item 74: runs carried "PREFLIGHT FAIL (P3 power), ran anyway" because the plan name had changed. | Check the plan before each run (owner item 59). Update the machine row only through the owner. |
| Two run chains at once | Notes `check-stale-run-chains.md`: two stale chains launched the same re-time together; the notes say that makes the records INVALID. | List the chains (T-07) and ask the owner before stopping another session's chain. |
| Killing the queue's parent | Notes `never-kill-queue-parent.md`: this ended the session twice. | Kill only the `lanes.py` PID, with `/T`. |
| Stopping a chain with TaskStop | Notes `check-stale-run-chains.md`: TaskStop leaves the children running. | Use the `stop-run-chain` skill, which ends whole trees. |
| A Monitor that prints a line per mesh | Notes `no-git-or-agents-during-timing.md`: each line wakes the session, which takes a turn during the window. | Use one silent watcher that writes a heartbeat file and exits on the end, an error, or a stall. |
| A watcher that is never re-armed | Notes `time-checks-on-runs.md`: a finished run sat idle for hours because nothing woke the session. | Re-arm the watcher when it expires. The script must exit before the monitor's limit. |
| Editing code after an untimed stage ran | Rule 8: the timed run resumes only when the code is the same. A changed file runs the stage again. | Make every code change before the untimed stages. Re-run them if a change comes after. |
| Assuming `--only` writes a verdict | Rule 8: `--only` leaves `verdict.json` untouched. | Use a full run for a verdict. |
| Editing a winner | Rule 13 and owner item 112 (no answer is not a yes for a winner). Item 116 shows that, when the owner gave no preference, the recommended option was taken for the two graduations. | Ask the owner by multiple choice, and wait for a yes. "No answer" is not a yes. |
| Pinning without the priority privilege | The 103 quick record: WinError 1314; the 124 record: HIGH on the launched process only. | Accept the fallback; read the record's pin line. |
| Assuming a 50-minute idle | The cooldown in code ends below 47 C, and is capped at 50 min (Th-01). | Read the cooldown log lines. Do not assume a fixed idle time. |
| Moving a run's chain of boxes into a different order | `parse_queue` refuses the same idea twice in one file (lines 117 to 118). | Use two queue files, one with quick-only lines, if the order must change. |

---

## 10. Open points

These points are either (a) rules with no code behind them, (b) places where two sources disagree, or (c) questions the
sources do not answer. Each one names the sources, and what would settle it. Nothing in this list has been decided.

| ID | Point | Sources | What would settle it |
|---|---|---|---|
| OP-01 | The timed-run rule has an exception: rule 15 of `PLAYGROUND_RULES.md` (2026-11-18, "Timed-run quiet") allows small edits to the todo and queue files, with no git command, while a run is timing. The notes (`todo-and-queue-files.md`: "never during a timed run") and the handoff rules (`05_RULES.md` line 8: no file changes at all) say otherwise. | `playground/PLAYGROUND_RULES.md` section 15; notes `todo-and-queue-files.md`; `.ignore/context/handoff_2026-11-15/05_RULES.md` line 8; `.ignore/context/resume_2026-11-15.md` line 55 | The owner's answer which of these holds. This chapter follows rule 15, the rules file in the repository. |
| OP-02 | The standing order "quick runs first, audit, one table, then full runs" is not enforced by the queue. `lanes.py` runs each idea's quick and full boxes before the next idea. The queue refuses the same idea twice in one file. The audit runs after a quick run only when it blocked the idea. | `playground/PLAYGROUND_RULES.md` section 14 (last paragraph); `.ignore/todo/todo.md` line 62; `tools/runq/lanes.py` `run()` lines 969 to 1031 (the idea loop at 980), `parse_queue` lines 117 to 118, 1020 to 1021 | A lane-level gate that waits for all quick boxes and their audit before the first full box, or a queue format for it. |
| OP-03 | The lanes docstring says untimed boxes "must not use the GPU". The code checks stage names only. Rule 14 puts GPU training in the untimed stages. A stage named `train` is not refused. | `tools/runq/lanes.py` lines 18 to 19 and `TIMED_WORDS` line 79; `PLAYGROUND_RULES.md` section 14 | Decide which rule holds. Then add a device check, or change the docstring. |
| OP-04 | Two timed-name lists: the queue's `TIMED_WORDS` (draw, tim, score, summary, render, gpu, bench, pick) and the pipeline's `DEFAULT_TIMED_NAMES` (draw, time, timing, live, measure, pick, lights). They serve different purposes and are not reconciled. | `tools/runq/lanes.py` line 79; `playground/_shared/pipeline.py` line 66; `doc/workflow/WORKFLOW.md` (its own list, item 12) | One shared list, or a written reason for each. |
| OP-05 | The cooldown checks the temperature only between lane B boxes. Lane B runs its boxes one after another with no time limit. A long box delays the end of the cooldown. | `tools/runq/lanes.py` `cooldown()` lines 740 to 744; `run_box()` has no timeout | A time limit on lane B boxes during a cooldown, or a note that the delay is accepted. |
| OP-06 | Idle time: the session notes allow no builds and no runs in idle time. The queue builds and runs untimed boxes during the cooldown (lane B). | notes `thermal-cooldown.md` (2026-11-15 note); `.ignore/context/handoff_2026-11-15/05_RULES.md` (cooldown bullet); `tools/runq/lanes.py` lines 11 to 19 | The owner's answer on whether lane B's builds and untimed stages may run during the cooldown. |
| OP-07 | The temperature rule: notes (2026-11-14) say the GPU is read only in idle time, never during a run. The code reads it during the window (every load sample, and the thermal guard). Owner item 61 (2026-11-16) added the reads. | notes `thermal-cooldown.md`; `playground/_shared/thermal.py`; `tools/bench/run_measured.py` lines 184 to 297 and 731; `.ignore/owner_decisions.md` item 61 | Confirm item 61 supersedes the note, and update the note. |
| OP-08 | The cooldown reading interval: the notes (2026-11-14) say every 10 minutes; owner item 61 and the code say every 60 s. | notes `thermal-cooldown.md`; `lanes.py` line 293; owner item 61 | Update the note (the code and item 61 agree). |
| OP-09 | "50 minutes of idle after every two hours of heavy work" (notes `thermal-cooldown.md`). The code has no two-hour count. It runs a cooldown before every lane A box, capped at 50 min since the last heavy run. | notes `thermal-cooldown.md`; `lanes.py` lines 294, 696 to 749 | The owner's answer whether the two-hour rule still applies. |
| OP-10 | Before a run, the preview server is stopped. This is now in `PLAYGROUND_RULES.md` section 15 ("The preview server is stopped first"). It is kept here so that its source is visible. | `playground/PLAYGROUND_RULES.md` section 15 | None: settled by rule 15. The enforcement is a manual check. |
| OP-11 | GPU clocks, driver settings and the mode of the GPU are read and recorded. No source read says in words that the workflow never changes them. Only the power mode is named as the owner's (items 59 and 73). The `asus-mode` skill exists in the environment, and the workflow does not say whether an agent may use it. | `.ignore/owner_decisions.md` items 59, 73, 74; `.ignore/HARDWARE_ENVIRONMENT_WARNING.md`; the skill list | An explicit rule in `.agents/AGENTS.md` or the owner's answer. |
| OP-12 | A wrapper exit 3 (command not launched, or bad usage) and a flow exit 3 (INCOMPLETE) are the same number. `OK_QUICK_EXITS` contains 3, so `after()` stores the quick run's code hash for a quick run that never launched, and the next pass skips it (unless `--force-quick`). The record's status (NOT MEASURED) is the only difference. | `tools/runq/lanes.py` line 84 and `after()` lines 663 to 668; `tools/bench/run_measured.py` lines 91 and 792 to 793; owner item 73 (the 103 launch failure) | Check the record's status before storing the hash, or give a launch failure its own exit code. Until then, a quick run that shows NOT MEASURED must be queued again by hand with `--force-quick`. |
| OP-13 | Foreign load during a run marks the record INVALID, and in record-only mode the flow's verdict stands. Rule 11 requires VALID for graduation, but a FAIL or PASS with an INVALID record is still a verdict. | `run_measured.py` lines 787 and 779; `.ignore/owner_decisions.md` line 894 ("ambigious, need revision"); `PLAYGROUND_RULES.md` rule 11 | A written rule on whether an INVALID record may be re-timed, and whether its verdict counts. |
| OP-14 | Untimed thread count: owner item 61 says untimed stages use 8 threads (`NOSP_ORT_THREADS`). The queue's default is 3. | `.ignore/owner_decisions.md` item 61; `tools/runq/lanes.py` line 296 and line 1044 | The owner's answer, then one value in one place. |
| OP-15 | The queue's input file is a plain text file (format in the `lanes.py` docstring). The notes say it is generated from `queue.md`. No file in `tools/runq/` refers to `queue.md`, so no generator is in the repository. | notes `todo-and-queue-files.md`; `tools/runq/` (no `.py` file mentions `queue.md`) | Add the generator to the repository, or write where the input file is kept. |
| OP-16 | The example silent watcher, `.ignore/context/tools/watch_silent.sh`, has a hard-coded scratchpad path from an earlier session, and it looks for run logs at fixed names. It is not reusable as it stands. | `.ignore/context/tools/watch_silent.sh` line 5 onward | A parameterised version in the repository, or a note that it is an example only. |
| OP-17 | Pre-checks that measure GPU time (for example idea 149's `precheck` mode, 80.3 s) are not run through `run_measured.bat`, and no source says whether they count as timed work. Their numbers have no hardware record. | `playground/149_gpu_resident_visibility/scripts/precheck.py`; `precheck/precheck.md` | A rule for pre-checks: through the wrapper, or never during a window. |
| OP-18 | The 2 % room threshold for a pre-check is in the rule text only. No code enforces it. | `PLAYGROUND_RULES.md` section 14 | A check in the pipeline or the queue, or a manual-check line in the checklist (done here, section 8). |
| OP-19 | The four failure sources (owner item 114) are a manual check. No lint, no code. | `.ignore/owner_decisions.md` item 114; todo `shared-headroom-precheck` | A checklist file that the plan must fill in. |
| OP-20 | The re-run limit (one re-run for INCOMPLETE or ERROR, then BLOCKED) is written in notes, handoffs and owner decisions. No code counts re-runs. The rule is not in `PLAYGROUND_RULES.md`. | `.ignore/context/handoff_2026-11-15/05_RULES.md`; `.ignore/owner_decisions.md` lines 770, 802; `PLAYGROUND_RULES.md` (absent) | A rule line in `PLAYGROUND_RULES.md`, and a counter in the state file if the owner wants one. |
| OP-21 | A thermal pause that reaches its maximum wait (4 h) ends as "timed out" and the run goes on. The rules do not say when a run with a timed-out pause is valid. The record marks the samples with slowdown bits, but not the timed-out pause itself as a validity fact. | `playground/_shared/thermal.py` `Guard.check`; `run_measured.py` lines 762 to 775 | A rule: a timed-out pause makes the record INVALID, or stays a note. |
| OP-22 | The automatic audit runs after every full run, and after a quick run only when it blocked the idea. Owner item 76 says "every idea run gets an automatic first-pass report". The standing order asks for every quick run to be audited. | `tools/runq/lanes.py` lines 1018 to 1021; `.ignore/implementation/failure_audit_flow.md` section 1; owner item 76; `playground/PLAYGROUND_RULES.md` section 14 | Run the audit after every quick run, or name the manual step. |
| OP-23 | The record draft from `record_verdict.py --dry-run` is applied by the main session by hand, and the commit follows. The queue does not check that it was applied. | `tools/runq/lanes.py` `record()` lines 796 to 797 | A check that lists unapplied drafts before the next full run. |
| OP-24 | The queue's quiet check: after four tries (three re-arms, per the unattended rules) the run goes on as "NOQUIET". The record is not marked. The owner's rule says the run goes ahead and the log says so. | `tools/runq/lanes.py` `quiet()` lines 767 to 781; `.ignore/owner_decisions.md` line 802 | Decide whether a NOQUIET run is valid, and whether the record should say so. |
| OP-25 | The battery is checked before the window only. A battery change during the window is not detected by the code. Owner item 82 recorded such a case; the fix was the start-of-window wait. | `tools/runq/lanes.py` `wait_ac()` lines 751 to 765, called once before `quiet()`; `preflight.py` P3 at start only | A battery sample during the run, or a note that the record shows the plan and the battery only at the start. |
| OP-26 | The pinned child gets HIGH priority only on the launched process when the job priority limit is refused (WinError 1314). The record keeps the pin, and the verdict does not say so. | `tools/bench/run_measured.py` `launch_pinned` lines 427 to 436; the 124 record `pin` key | A flag in the verdict's provenance when the fallback was used. |
| OP-27 | The handoff says quick logs are renamed to `.txt` so they do not count as heavy runs. The current queue does not read logs for this. The rule may be out of date. | `.ignore/context/handoff_2026-11-15/05_RULES.md` line 7 (the notes file `thermal-cooldown.md` does not say it) | Confirm and remove the rule, or state where it applies. |
| OP-28 | The queue checks graduation and does not apply it by default: `graduate_check()` runs `graduate_if_clean.py` and logs `GRADUATE CHECK`, and it applies only with `--auto-graduate`. Rule 11 says a clean PASS graduates at once, which the main session does by hand with `tools/docs/graduate_idea.py`. | `tools/runq/lanes.py` `graduate_check()` (lines 942 to 966) and `main()`; `PLAYGROUND_RULES.md` section 11; owner item 122 (i) | The owner's answer whether the queue should apply a clean PASS by default. |
| OP-29 | The notes say the desktop app refreshes git after each turn. The sources do not say whether a read-only `git status` by the session also counts as a load on the record. The rule says "no git commands" for the exception in the brief. | notes `no-git-or-agents-during-timing.md`; `.agents/parallel_prompt.md` line 336 (attributed `git status` after each fan-out) | Decide: no git at all during a window, or only commands that do not write. |
| OP-30 | The project's `.agents/parallel_prompt.md` has old sections (a different harness, other model names, a git ban for workers and a worker model). Some of its rules are still in force (the main session alone builds and runs). Its model names do not match the current workers. | `.agents/parallel_prompt.md` lines 58, 159 to 209 | A cleanup of the directive, with the rules that still hold listed. |
| OP-31 | The preview-server rule (see OP-10) is in rule 15 but not in `.agents/AGENTS.md`. | section 3.7; OP-10 | A line in `.agents/AGENTS.md` if the owner wants the rule where the workers read it. |
| OP-32 | The run-time limit of full runs: `PLAYGROUND_RULES.md` sections 16 and 17 say a full run starts only when its estimate is 3 hours or less, and stops at 150 % of it. The handoff (`.ignore/context/handoff_2026-11-15/05_RULES.md`) said 6 hours. Neither limit is in code, except idea 149's estimate stage (30 min per network stage). | `playground/PLAYGROUND_RULES.md` sections 16 and 17; `.ignore/context/handoff_2026-11-15/05_RULES.md` | A check in the queue or in the estimate stage for the 3-hour and 150 % limits. |
| OP-33 | The thermal guard is on for a run only through the flags on the queue's command line (owner item 64). The repository keeps no file that records which flags a queue used. The record's `thermal` key shows whether the guard ran. | owner item 64; `tools/runq/lanes.py` `--measured-args`; `run_measured.py` `thermal` key | A queue file or a log header with the flags used. |
| OP-34 | Battery values: the queue's `System.on_ac()` treats only `BatteryStatus` 1 as battery. Preflight P3 treats 1, 4 and 5 as battery. A window could start on a battery state that the queue does not see as battery. | `tools/runq/lanes.py` `System.on_ac()` lines 462 to 471; `tools/bench/preflight.py` `ON_BATTERY` line 65 | One list, shared by both, with the reason for each value. |
| OP-35 | In record-only mode (the default of `run_measured.bat`), a failed preflight check does not stop the window. The record says "ran anyway". No code or rule says whether a verdict with that status counts. | `tools/bench/run_measured.py` lines 719 to 725 and 783; `playground/run_measured.bat` | A rule: a verdict with "PREFLIGHT FAIL ... ran anyway" is not graduable (this chapter assumes so, rule 11) and says so in its verdict. |

---

## Appendix: how the sources were read

- All of `playground/PLAYGROUND_RULES.md` (394 lines; sections 1 to 17), including the last paragraphs of section 14 (the quick-run order).
- `tools/runq/lanes.py` (1082 lines), in full. `tools/bench/run_measured.py` (804 lines), in full. `tools/bench/preflight.py`
  (the checks, the constants, the load sampler), in the parts that matter for the window. `playground/_shared/thermal.py`
  (379 lines), in full. `playground/_shared/pipeline.py`, in the parts about timed names, resume, thermal calls and provenance.
- `playground/149_gpu_resident_visibility/` (README, `run_all.bat`, `scripts/run_flow.py` estimate and precheck parts,
  `scripts/precheck.py`, `precheck/precheck.md`, `configs/gpu_resident_visibility.json`) as the concrete example.
- `.ignore/owner_decisions.md`, items 11, 59, 61, 62, 64, 73, 74, 76, 80, 82, 112 to 124 (read by grep and by line).
- `.ignore/todo/todo.md` line 62 and `.ignore/todo/queue.md` sections 1 and 4.
- `.agents/AGENTS.md` (shell rules) and `.agents/parallel_prompt.md` (the directive and the agent workflow rules).
- `.ignore/HARDWARE_ENVIRONMENT_WARNING.md` (checks and machines), `.ignore/benchmark_results/machines.json`.
- `.ignore/context/tools/watch_quiet_gpu.ps1`, `.ignore/context/tools/watch_silent.sh`, `.ignore/implementation/failure_audit_flow.md`,
  `tools/runq/failure_audit.py` (docstring), `tools/runq/record_verdict.py` (docstring).
- `tests/lint/test_no_cpu_network_work.py` (docstring), and the test names of `tools/runq/tests/`, `tools/bench/tests/` and
  `playground/_shared/tests/`.
- The notes folder, the files named in the brief (read in full), and the handoff rules in `.ignore/context/handoff_2026-11-15/`.
- The live queue log, `tools/runq/state/lanes.log`, read only (its last lines at the time of reading). The records of ideas 103,
  121, 122 and 124 under `playground/_output/`, read only.
- No command changed any file. The only file written is this chapter.

---

*End of chapter 4. Open points are in section 10.*
