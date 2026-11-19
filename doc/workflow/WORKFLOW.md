# NOSP playground workflow

Status: written 2026-11-18 from `doc/workflow/workflow_graph.json`; parts 11 to 16 added the same day (graph groups G12 to G15); updated 2026-11-19 (graph `as_of` 2026-11-19): part 18 added, diagrams 4a to 4c and the guards map of part 6, part 14, the glossary and the open points brought up to date. Every statement cites the file it comes from. Where the files disagree or say nothing, the point is listed under **Open points** at the end.

What this describes: how one idea goes from a proposal to a graduated winner, a rest, or a drop. It includes the run queue (`tools/runq/lanes.py`), the guards, and the owner decisions.

How to read it:

- Each part has one view of the same graph. Diagrams read left to right (`flowchart LR`) for processes and top to bottom (`flowchart TD`) for structure and swimlanes.
- Shapes: rectangle = activity, diamond = decision, cylinder = artifact (file or folder), double-bordered box = run, `>` flag shape = guard. Arrows labelled with a condition are decision branches. Dotted arrows are loops (a retry or a re-audit).
- Node ids (for example `ACT_BOX_PINS`) are the ids in `workflow_graph.json`, so a reader can look them up.
- The catalog holds 162 ideas, of which 19 are marked graduated (`doc/ideas/catalog.json`, as stated on 2026-11-19).

Contents: 1 Overview, 2 Structure, 3 Data flow, 4 Control flow, 5 Inside one flow, 6 Guards and rules, 7 Roles, 8 Owner decisions, 9 Timeline, 10 Glossary, 11 Temperature and machine-state controls, 12 The audit flow, 13 CPU and GPU checks, 14 How an idea graduates, 15 System requirements checklist, 16 How the owner and the assistant converse, 17 Rules of 2026-11-18, evening, 18 Rules and tools of 2026-11-19, Open points.

---

## 1. Overview: the whole life of an idea

### 1a. The spine, three gates and every exit

This diagram is the source of the overview shown to the owner on 2026-11-18 (third version, after two rounds of
his review). Change it here; any other rendering is drawn from this text.

```mermaid
flowchart TD
  IDEA["Idea<br/>todo and queue entry"] --> PRE["Plan and pre-check<br/>possible gain, CPU or GPU"]
  PRE -->|"gain 2 percent or more"| BUILD["Build<br/>workers in isolated folders"]
  BUILD --> TESTS["Tests and guards<br/>unit tests, integrity, CPU work"]
  TESTS --> QUICK[["Quick run<br/>wiring check, minutes"]]
  QUICK --> QAUD{"Quick audit<br/>one table to the owner"}
  QAUD -->|"owner: go"| FULL[["Full run<br/>timed, quiet, estimate at most 180 min"]]
  FULL --> VERD{"Verdict<br/>recorded, committed"}
  VERD -->|"clean"| GRAD(["Graduate<br/>frozen, feeds new variants"])
  VERD -->|"not clean"| OWN{"Owner decides<br/>accept or reject"}
  VERD -->|"no pass: fail, incomplete or error"| AUD["Audit<br/>cause, then a decision"]
  OWN -->|"accept: graduate it"| GRAD
  OWN -->|"reject"| AUD
  PRE -->|"Gate 1: gain under 2 percent"| REST(["At rest<br/>only the owner revives"])
  QAUD -->|"Gate 2: owner: stop"| REST
  AUD -->|"drop"| REST
  AUD -.->|"re-run: noise, same code"| QUICK
  AUD -.->|"fix in place: bug, no verdict yet"| BUILD
  AUD -.->|"new variant: cause found"| IDEA
  GRAD -.->|"new work on a winner is a variant"| IDEA
  REST -.->|"owner revives"| IDEA
```

Gates: gate 1 is the pre-check (`playground/PLAYGROUND_RULES.md` section 14, last paragraphs: no room, rest);
gate 2 is the audit of the quick run with the owner's go or stop (section 14, "Quick runs first"); gate 3 is the
verdict, and for a pass that is not clean it includes the owner's decision (section 11).

| Term | Meaning | Source |
|---|---|---|
| Possible gain (room to win) | How much faster a perfect version of the idea could be, in %. Under about 2 % the idea rests and is not run. | `playground/PLAYGROUND_RULES.md` section 14; owner_decisions items 114, 124 |
| Integrity | The check that a verdict came from today's code, real data and the declared gate: OK, REVIEW or BROKEN. | `playground/_shared/integrity.py`; rules section 10 |
| Clean pass | A PASS with a valid hardware record, every cost of the method inside the gated time, integrity not BROKEN, and no real reported arm faster than the gated one (a best case does not count; a faster graduated sibling is named). It graduates at once. | rules section 11; part 18; `tools/runq/graduate_if_clean.py` |
| Not clean | A PASS that misses one of those conditions. It goes to the owner before anything else. | rules section 11 |
| No pass | FAIL, INCOMPLETE (also written BLOCKED) or ERROR. It goes to the audit. | `tools/runq/failure_audit.py`; `.ignore/implementation/failure_audit_flow.md` |
| Re-run | The audit found noise or an outside cause; the code is unchanged, so the idea re-enters at the quick run. | failure_audit_flow.md section 2 (RE-RUN ONLY) |
| Fix in place | A bug in an idea that has no full-run verdict yet; it re-enters at build, so its tests run again. | practice of 2026-11-18 (ideas 148, 149, 150, 154, 155, 156) |
| New variant | A changed design, or any new work on a winner: a new idea in its own folder. | rules sections 4 and 13 |
| At rest | Kept in the repository, not queued. Only the owner revives it. | owner_decisions items 124, 125 |

### 1b. Detail: from the owner's request to the queue
One diagram, from proposal to docs. Sources: `playground/PLAYGROUND_RULES.md` (sections 4 to 14), `.agents/parallel_prompt.md`, `.ignore/todo/queue.md`, `tools/runq/lanes.py`.

```mermaid
flowchart LR
  O1["Owner asks; todo entry reserved"] --> O3["Plan with gate fixed; folder, catalog, lineage"]
  O3 --> P1[["Pre-check, untimed"]]
  P1 --> P2{"Room to win 2 percent or more?"}
  P2 -->|no| P3["At rest, not run"]
  P2 -->|yes| P4["Four failure sources answered"]
  P4 --> P5{"Where does each network run? (part 13)"}
  P5 -->|declared| P6{"Owner accepts CPU path?"}
  P5 -->|none| P7
  P6 -->|yes| P7{"Owner confirms gate"}
  P7 --> B1["Workers build inside allow-lists"]
  B1 --> B2["Main session: conformity, build, tests, lints"]
  B2 --> Q1["Queue: CPU guard, pins, tests, cooldown, AC, quiet (part 11)"]
  Q1 --> Q3[["Quick run, lane A"]]
  Q3 --> Q4["Quick audits and one table to the owner"]
  Q4 --> Q5{"Owner approves full runs?"}
  Q5 -->|yes| Q6[["Full run, lane A, --estimate-min at most 180 min"]]
  Q6 --> R1["Verdict, hardware record VALID or INVALID, failure audit (parts 11, 12)"]
  R1 --> R3{"Needs agent audit?"}
  R3 -->|yes| R4["Read-only agent audit, lane A pauses"]
  R3 -->|no| R5{"Verdict and clean check"}
  R4 --> R5
  R5 -->|clean PASS| G1["Graduate at once, owner told after (part 14)"]
  R5 -->|PASS not clean| G4["Report to owner first"]
  R5 -->|FAIL| G2["Drop, reiterate as variant, or owner re-run"]
  R5 -->|INCOMPLETE, ERROR or exit 2| G3["Fix and re-run"]
  G1 --> D1["Docs regenerated, lints, commit check, commit"]
  G2 --> D1
```

| Step | What happens | Who | Source |
|---|---|---|---|
| Proposal | The owner names the work in chat; the main session writes one todo entry with a `**Playground:**` line and reserves it | owner, main session | `.ignore/todo/todo.md` header; `PLAYGROUND_RULES.md` section 7; `.agents/parallel_prompt.md` Phase 1 step 4 |
| Plan and gate | A plan file states the gate before any result | main session | `PLAYGROUND_RULES.md` section 4; `.agents/plan_prompt.md` |
| Folder, catalog, lineage | One folder (`run_all.bat`, `scripts/run_flow.py`, `configs/`); catalog entry when the folder exists; lineage graph rebuilt | main session | `PLAYGROUND_RULES.md` sections 1, 8, 12; `.agents/parallel_prompt.md` (Ideas and Documentation) |
| Pre-check | Room to win in percent, every network stage with device and estimate | main session | `PLAYGROUND_RULES.md` section 14; `playground/149_gpu_resident_visibility/README.md` |
| Four sources | Wrong model, thin data, slow inference format, CPU inference for GPU work: answered in the plan | main session | `.ignore/owner_decisions.md` item 114 |
| Gate and CPU path | Owner confirms or fixes the gate; owner confirms any declared CPU network path | owner | `PLAYGROUND_RULES.md` section 14; 149 `configs/*.json` (`gate.declared`) |
| Build | Workers write files inside their allow-lists; the main session builds, re-pins, tests, lints and syncs the trackers | workers, main session | `.agents/parallel_prompt.md` Phases 2 to 6; `AGENT WORKFLOW RULES` 1 to 9 |
| Queue, lane B | CPU guard, pins, tests, untimed stages (CPU only) | run queue | `tools/runq/lanes.py` `boxes_for`, `cpu_guard`, `check_pins` |
| Window, lane A | Cooldown below 47 C or 50 min, AC power, quiet watcher | run queue | `tools/runq/lanes.py` `cooldown`, `wait_ac`, `quiet` |
| Quick run | Smoke run in the measured window; never a verdict for the README | run queue, flow | `PLAYGROUND_RULES.md` section 5; `lanes.py` `OK_QUICK_EXITS` |
| Quick audit and table | Each quick run audited; one table to the owner before any long run | main session | `.ignore/todo/queue.md` section 1 (ORDER NOW) |
| Full run | Full flow in the measured window; needs owner approval and `--estimate-min N` on its queue line (part 18) | run queue, flow | `lanes.py`; `queue.md` ORDER NOW step 4 |
| Verdict and record | `verdict.json`, draft of six records, then applied by the main session | flow, queue, main session | `PLAYGROUND_RULES.md` section 3; `tools/runq/record_verdict.py` docstring |
| Failure audit | Automatic report in seconds; agent audit when needed | queue, read-only agent | `.ignore/implementation/failure_audit_flow.md` |
| Outcome | Clean PASS graduates; FAIL becomes DROP, REITERATE or RE-RUN ONLY; INCOMPLETE and others are fixed and re-run | main session, owner | `PLAYGROUND_RULES.md` section 11; owner item 122 (i); `failure_audit_flow.md` section 3 |
| Docs | Generated idea cards, index, lineage; lints | main session | `tools/docs/build_ideas_docs.py`; `tools/docs/build_idea_lineage.py` |
| Commit | Commit check before every commit: no timed run in progress, no staged file over 20 MB, no scratch or heavy data, title-only message | main session | part 18; `tools/runq/commit_check.py` |
| Machine state and audit detail | Cooldown, quiet check, AC, load limit and thermal pause decide the window; the audit flow decides what a FAIL leads to; parts 11 to 14 give the numbers and the guards | main session, queue | `tools/runq/lanes.py`; `tools/bench/run_measured.py`; `tools/runq/failure_audit.py`; `tools/docs/graduate_idea.py` |

---

## 2. Structure view: the process by sub-process

Top-down decomposition into eleven sub-processes. The graph's `group` field gives the same split (G1 to G11). Parts 11 to 14 use the groups G12 to G15.

```mermaid
flowchart TD
  SP1["1 Idea intake: todo entry, reservation, variant or root"] --> SP2
  SP2["2 Plan and pre-check: plan, folder, catalog, lineage, pre-check, four sources, gate"] --> SP3
  SP3["3 Build by workers: allow-lists, no builds, conformity audit"] --> SP4
  SP4["4 Central build, test and merge: build, pins, tests, lints, tracker sync"] --> SP5
  SP5["5 Queueing: quick lines first, plan, run"] --> SP6
  SP6["6 Run queue for one idea: guards, boxes, window"] --> SP7
  SP7["7 Run inside one flow: integrity, stages, verdict"] --> SP8
  SP8["8 Recording and audit: draft, apply, failure audit, agent audit"] --> SP9
  SP9["9 Graduation, rest and drop: winners, at rest, drop, variant"] --> SP10
  SP10["10 Documentation and lints: generated docs, lineage, lints, commit"]
  SP11["11 Owner decisions by multiple choice: asked at each open point"] -.-> SP2
  SP11 -.-> SP5
  SP11 -.-> SP6
  SP11 -.-> SP9
```

| Sub-process | Purpose | Main activities and decisions (graph ids) | Guards and rules | Source |
|---|---|---|---|---|
| 1 Idea intake | Turn a request into a todo entry; check winners; root or variant | `ACT_OWNER_PROPOSE`, `ACT_TODO_ENTRY`, `DEC_WINNER_TOUCH`, `DEC_OWNER_WINNER`, `ACT_VARIANT_FOLDER`, `DEC_ROOT_OR_VARIANT` | `RUL_13`, `RUL_12`, `RUL_07`, `RUL_RESERVE`, `RUL_TODO` | `PLAYGROUND_RULES.md` 7, 12, 13; `.ignore/todo/todo.md` header |
| 2 Plan and pre-check | Fix the gate, make the folder, add the catalog entry, measure room, answer four sources, confirm gate and CPU path | `ACT_WRITE_PLAN`, `ACT_FOLDER_CREATE`, `ACT_CATALOG_ENTRY`, `ACT_LINEAGE_WIRE`, `RUN_PRECHECK`, `ACT_NETWORK_STAGE_LIST`, `DEC_ROOM`, `ACT_REST_RECORD`, `ACT_FOUR_SOURCES`, `DEC_CPU_NETWORK`, `DEC_OWNER_CPU_ACCEPT`, `DEC_OWNER_GATE`, `ACT_SET_GATE` | `RUL_04`, `RUL_14D`, `RUL_14E`, `RUL_FOUR`, `RUL_14C` | `PLAYGROUND_RULES.md` 1, 4, 8, 12, 14; owner item 114; `.agents/parallel_prompt.md` |
| 3 Build by workers | Split into disjoint files; workers write; harvest and attribute changes; conformity audit for engine C++ | `ACT_SPLIT_TASKS`, `ACT_WORKER_AUTHOR`, `ACT_HARVEST`, `ACT_CONFORMITY_AUDIT`, `DEC_CONFORM` | `RUL_NO_BUILD`, `RUL_ALLOWLIST`, `RUL_BOUNDED`, `RUL_CONFORM`, `GRD_WORKER_SCOPE`, `GRD_CONFORM` | `.agents/parallel_prompt.md` Phases 1 to 4; AGENT WORKFLOW RULES |
| 4 Central build, test, merge | Build the tool, re-pin, run tests, lint, sync plan and todo | `ACT_CENTRAL_BUILD`, `ACT_REPIN`, `ACT_CENTRAL_TESTS`, `DEC_CENTRAL_GREEN`, `ACT_LINT_SWEEP`, `ACT_MERGE_SYNC` | `RUL_PINS`, `RUL_SINGLE_WRITER`, `GRD_LINTS_TODO`, `GRD_LINTS_IDEAS`, `GRD_LINTS_OTHER`, `GRD_CPU_LINT` | `.agents/parallel_prompt.md` Phases 5 and 6 |
| 5 Queueing | Write quick lines first; plan (dry run); run the queue; table for the owner; full lines after approval | `ACT_QUEUE_WRITE_QUICK`, `ACT_QUEUE_PLAN`, `ACT_QUEUE_RUN`, `ACT_QUEUE_DONE`, `ACT_QUICK_TABLE`, `DEC_OWNER_FULL_RUN`, `ACT_QUEUE_WRITE_FULL` | `RUL_14F`, `RUL_TODO`, `GRD_QUEUE_PARSE`, `GRD_ENV_REFUSAL` | `.ignore/todo/queue.md`; `tools/runq/lanes.py` |
| 6 Run queue, one idea | Guards, build or skip, pins, tests, untimed stages, cooldown, AC, quiet, quick, exit routing | `DEC_CPU_HITS`, `DEC_BUILD_SKIP`, `ACT_BOX_BUILD`, `ACT_BOX_PINS`, `DEC_PINS_OK`, `ACT_BOX_TESTS`, `DEC_TESTS_OK`, `RUN_UNTIMED`, `ACT_COOLDOWN`, `DEC_ON_AC`, `ACT_QUIET_WAIT`, `DEC_QUICK_SKIP`, `RUN_QUICK`, `RUN_FULL`, `DEC_QUICK_EXIT`, `ACT_BLOCK_IDEA` | `GRD_CPU_QUEUE`, `GRD_PINS`, `GRD_COOLDOWN`, `GRD_AC`, `GRD_QUIET`, `GRD_HW_RECORD`, `RUL_THERMAL`, `RUL_PINS` | `tools/runq/lanes.py` |
| 7 Run inside one flow | Launcher, integrity pre-run, stages, verdict.json, exit code | `ACT_FLOW_LAUNCH`, `ACT_INTEGRITY_PRERUN`, `DEC_PRERUN_OK`, the stage activities (section 5), `DEC_CUDA_OK`, `DEC_ESTIMATE_LIMIT`, `DEC_GATE_DECLARED`, `ACT_VERDICT_WRITE`, `DEC_RUN_MODE`, `DEC_VERDICT` | `GRD_INTEGRITY_PRE`, `GRD_RESUME`, `GRD_CUDA`, `GRD_FLOW_CPU`, `GRD_ESTIMATE`, `GRD_NET_HIDES`, `GRD_EARLY`, `GRD_AA`, `GRD_GATESPEC` | `PLAYGROUND_RULES.md` 2, 3, 8, 9, 10, 14 |
| 8 Recording and audit | Draft the six records; apply them; automatic report; pause lane A; read-only agent audit; record cause and decision | `ACT_RECORD_DRAFT`, `ACT_RECORD_APPLY`, `ACT_FAILURE_AUDIT`, `DEC_NEEDS_AUDIT`, `ACT_AUDIT_PAUSE`, `ACT_AGENT_AUDIT`, `ACT_AUDIT_RECORD`, `ACT_RESUME` | `GRD_AUDIT_PAUSE`, `RUL_FAILAUDIT` | `tools/runq/record_verdict.py`; `failure_audit_flow.md` |
| 9 Graduation, rest, drop | Clean PASS graduates; not clean goes to the owner; FAIL outcomes; rest for no room | `DEC_CLEAN`, `ACT_GRADUATE`, `ACT_CATALOG_GRADUATED`, `ACT_TELL_OWNER`, `ACT_REPORT_OWNER_FIRST`, `DEC_FAIL_OUTCOME`, `ACT_DROP_RECORD`, `ACT_REITERATE`, `DEC_OWNER_RERUN`, `ACT_FIX_NONPASS`, `DEC_OWNER_PASS_NOT_CLEAN` | `GRD_GRADUATE`, `RUL_11`, `RUL_13`, `RUL_14E` | `PLAYGROUND_RULES.md` 11, 13, 14; `tools/docs/graduate_idea.py` |
| 10 Documentation and lints | Regenerate cards and index, lineage, lints, compare table, commit | `ACT_BUILD_DOCS`, `ACT_REFRESH_INTEGRITY`, `ACT_COMPARE`, `ACT_COMMIT` | `GRD_INTEGRITY_FULL`, `GRD_LINTS_IDEAS`, `RUL_GENERATED_DOCS`, `RUL_GIT` | `tools/docs/build_ideas_docs.py`; `playground/compare_all.bat` |
| 11 Owner decisions | Multiple-choice questions at each open point; the owner decides | `ACT_ASK_OWNER_MCQ`, `DEC_OWNER_WINNER`, `DEC_OWNER_CPU_ACCEPT`, `DEC_OWNER_GATE`, `DEC_OWNER_CPU_OVERRIDE`, `DEC_OWNER_FULL_RUN`, `DEC_OWNER_REST_DROP`, `DEC_OWNER_RERUN`, `DEC_OWNER_PASS_NOT_CLEAN` | `RUL_MCQ`, `RUL_13` | user memory index (mcq); `PLAYGROUND_RULES.md` 13 |

**The four failure sources** (owner item 114) are a check by hand in the plan. No code in the files read enforces them. The `ml-inference-speed` pass named in the item was not opened for this document.

---

## 3. Data-flow view (SIPOC)

Who supplies, what goes in, what happens, what comes out, who consumes it. The file paths are the ones in the repository.

```mermaid
flowchart LR
  OWN["Owner request"] --> TODO[("todo.md entry")]
  CAT[("catalog.json")] --> LIN[("lineage.json, LINEAGE.md")]
  PLAN[("plan_feature.md")] --> FOLD[("playground idea folder")]
  FOLD --> CFG[("configs with pins")]
  FOLD --> PRE[("precheck/precheck.md")]
  CFG --> TOOL[("build-variants tool .exe")]
  TOOL --> OUT[("_output idea mode stage folders")]
  OUT --> VER[("verdict.json")]
  OUT --> HW[("hardware_run.md and json")]
  OUT --> STA[("state.json")]
  VER --> DRAFT[("tools/runq/state/records")]
  VER --> FAUD[("failure_audit.md and json")]
  FAUD --> PEND[("AUDIT_PENDING.json")]
  DRAFT --> OD[("owner_decisions.md")]
  DRAFT --> TODO
  DRAFT --> CAT
  VER --> WIN[("winning_ideas copy")]
  WIN --> CAT
  CAT --> DOCS[("doc/ideas README and cards")]
  QUE[("queue.md line")] --> RUNQ[("tools/runq/state hashes, lanes.log, boxes")]
```

| Sub-process | Supplier | Input | Process | Output | Consumer |
|---|---|---|---|---|---|
| 1 Intake and plan | Owner (chat) | the request; `.ignore/todo/todo.md` format | write todo entry, plan, folder, catalog entry, lineage rebuild | `.ignore/todo/todo.md` entry; `.ignore/implementation/plan_<feature>.md`; `playground/NN_idea/`; `doc/ideas/catalog.json`; `doc/ideas/lineage.json`, `lineage.puml`, `LINEAGE.md` | workers, queue, docs generator, lints |
| 2 Pre-check | idea folder (`scripts/precheck.py`, `configs/`); recorded records of earlier ideas | configs, recorded inputs | network stage list, room in percent, four-source answers | `playground/NN_idea/precheck/precheck.md`, `precheck.json`; plan answers | owner (gate, CPU path, rest), plan |
| 3 Build | main session (briefs with allow-lists); workers; auditor | plan; file allow-lists | author files, harvest, conformity audit | files under `playground/NN_idea/` (`cpp/`, `scripts/`, `tests/`); engine files under `src/`, `include/nosp/`, `tools/training/`; `configs/*.json` with new pins | central build, queue build box, flow `tool` stage |
| 4 Central test and merge | main session | built tool (`build/bin` or `build-variants/<task>/bin`); test sources | ctest, pytest, idea tests, lints, tracker sync | green results; ticked entry; plan status | queue |
| 5 Queue | main session (queue file); earlier queue state | `.ignore/todo/queue.md` line with its todo id | `lanes.py` parse and plan, then run | `tools/runq/state/lanes.log`, `boxes/`, `hashes.json`, `records/`, `AUDIT_PENDING.json` | main session, owner (one table) |
| 6 Run queue, one idea | configs (`tool_sha256`, pins), GPU reading (`nvidia-smi`), battery reading, quiet watcher | the idea's boxes | guards, skip rules, cooldown, quiet check, runs | box logs in `tools/runq/state/boxes/`; run outputs | flow, record draft, failure audit |
| 7 Flow | idea 101 `state.json` and meshes (149); tool at its pin; CUDA device | config, pins, stage parameters | integrity pre-run, stages, resume check | `playground/_output/<idea>/<mode>/NN_<stage>/`, `state.json` (with provenance), `verdict.json`, `hardware_run.md` and `.json` | record draft, failure audit, graduation, compare |
| 8 Recording and audit | `verdict.json`, `hardware_run.*`, gate summary, `failure_audit.*` | the six record targets; the agent audit note | draft (dry run), apply, agent audit, cause and decision | `.ignore/owner_decisions.md` new item; catalog gate note; todo RESULT line; plan execution log; `failure_audit` cause; handoff tables (outside the repo) | owner, docs, queue (pending file removed) |
| 9 Graduation, rest, drop | PASS `verdict.json`; agent audit recommendation; owner answers | full run folder; evidence text | `graduate_idea.py`; catalog and todo entries | `winning_ideas/<idea>/` with `GRADUATION.md`, `MANIFEST.sha256`; `winning_ideas/_output/<idea>/full/`; `playground/<idea>/GRADUATED.md`; catalog `graduated` field | `test_winning_ideas.py`, docs, owner |
| 10 Docs and lints | catalog, verdicts, `doc/ideas/integrity_snapshot.json` | sources listed | `build_ideas_docs.py`, `build_idea_lineage.py`, tests | `doc/ideas/README.md`, idea cards (between markers), `.agents/AGENTS.md` idea list, lineage graph | readers, lints |

---

## 4. Control-flow view: the run queue step by step

The queue (`tools/runq/lanes.py`) runs lane B (CPU only, any time lane A is idle or cooling) and lane A (the measured window, one idea at a time). For one idea, the order is the one in the diagrams below.

### 4a. One idea: from the CPU guard to the start of its window

```mermaid
flowchart LR
  Q0["Queue line read"] --> C0{"CPU network work with no exemption?"}
  C0 -->|yes| X0["BLOCKED: no box of this idea starts"]
  C0 -->|no| S0{"Build script present and tool sha256 differs from pin?"}
  S0 -->|yes| BB["Build box, lane B, below-normal priority"]
  S0 -->|no| PB["Pins box"]
  BB --> PB
  PB --> P0{"Every pin filled and matching?"}
  P0 -->|no| X0
  P0 -->|yes| TB["Tests box: pytest on the idea tests"]
  TB --> T0{"Tests pass or skipped by hash?"}
  T0 -->|no| X0
  T0 -->|yes| UB[["Untimed stages, lane B, if declared"]]
  UB --> CD["Cooldown: wait for GPU below 47 C, at most 50 min"]
  T0 -->|yes, no untimed stage| RL["Read the estimate: queue line --estimate-min"]
  RL --> RL0{"Full box: estimate present and at most 180 min? A quick box passes"}
  RL0 -->|"no: REFUSE, idea blocked"| X0
  RL0 -->|"yes"| CD
  CD -->|still hot| CD
  CD -->|cool| A0{"On AC power?"}
  A0 -->|battery| AW["Wait for AC, log every 10 min"]
  AW --> A0
  A0 -->|yes| QW["Quiet watcher, up to 4 tries"]
  QW --> Q1{"Quick box and code hash changed, or force?"}
  Q1 -->|yes| QR[["Quick run in lane A window"]]
  Q1 -->|no| FR[["Full run in lane A window"]]
  FR -->|"past 150 percent of the estimate"| OVX["Stopped: stopped-on-overrun, exit 124, not FAIL"]
```

### 4b. After the run: exit codes, records, audit, pause

```mermaid
flowchart LR
  OV{"Full run past 150 percent of its estimate?"} -->|"yes: process tree stopped"| OVX2["Recorded stopped-on-overrun, exit 124; no verdict, no audit, no graduation"]
  OVX2 --> NX
  OV -->|"no"| FL["Flow ends: verdict.json and exit code"]
  FL --> M0{"Mode?"}
  M0 -->|quick| E0{"Exit code"}
  E0 -->|1 or 2| QA["Quick failure audit; idea blocked; full skipped"]
  E0 -->|0, 3 or 4| NB["Full box waits cooldown again"]
  M0 -->|full| V0{"Verdict"}
  V0 --> RD["Record draft, dry run, stored"]
  RD --> FA["Failure audit: seconds, no agent"]
  FA --> N0{"FAIL, INCOMPLETE, BLOCKED, ERROR, UNKNOWN or any flag?"}
  N0 -->|no| NX["Next box or idea"]
  N0 -->|yes| PA["AUDIT_PENDING.json written; lane A waits"]
  PA --> AG["Read-only agent audit (not in the queue)"]
  AG --> AR["Main session records cause and decision; deletes pending file"]
  AR --> NX
  NB --> NX
```

### 4c. Verdict routing after a full run

```mermaid
flowchart LR
  V["Full verdict"] --> P{"PASS?"}
  P -->|yes| CW{"Win under a stated condition?"}
  CW -->|"no, or the condition is written beside every statement"| CL{"Clean? all costs counted, VALID record, integrity not BROKEN, no real arm faster"}
  CW -->|"passes only on part of the gate data"| CR["Conditional result to the owner"]
  CR --> OR
  CL -->|yes| GR["Graduate at once; owner told afterwards"]
  CL -->|no| OR["Report to owner first; owner decides"]
  OR -->|"owner: graduate it"| GR2["Reason recorded in the graduation record; graduate"]
  P -->|no| F{"FAIL?"}
  F -->|yes| AG2["Agent audit names cause and recommends"]
  AG2 --> OUT{"Outcome"}
  OUT -->|DROP| DR["Drop recorded with one-line reason"]
  OUT -->|REITERATE| RE["New variant todo entry, back to intake"]
  OUT -->|RE-RUN ONLY| OW2["Owner's call"]
  F -->|no: INCOMPLETE, NOT_IMPLEMENTED, ERROR| FX["Fix the reason, then re-run"]
```

### Exit codes and what they lead to

| Source | Code or verdict | Meaning | What the queue or main session does | Source |
|---|---|---|---|---|
| run_all.bat | 0 PASS | flow completed and passed its gate | full: record draft, audit, clean check; quick: wiring ok | `PLAYGROUND_RULES.md` section 2; `lanes.py` `OK_QUICK_EXITS` |
| run_all.bat | 4 FAIL | flow completed, failed its gate (valid result) | full: record, audit, agent audit, DROP or REITERATE or RE-RUN ONLY; quick: wiring ok | same |
| run_all.bat | 3 INCOMPLETE or NOT_IMPLEMENTED | no gate decision (for example gate not declared, or a stage not implemented, or a network stage not on CUDA: BLOCKED text) | full: record, audit (INCOMPLETE triggers the agent audit), fix and re-run; quick: wiring ok | `PLAYGROUND_RULES.md` section 2; 149 `configs` (gate.declared); `cpu_network_rule.py` |
| run_all.bat | 1 ERROR | a step crashed, or integrity BROKEN before the flow | full: record, audit, fix; quick: idea blocked, full skipped | `PLAYGROUND_RULES.md` sections 2 and 10; `lanes.py` `OK_QUICK_EXITS` |
| run_all.bat | 2 environment | build or venv missing; nothing written as a verdict | queue: quick blocked; main session fixes the environment | `PLAYGROUND_RULES.md` section 2 |
| lanes.py | exit 2 | queue refused: `NOSP_ALLOW_CPU_TRAIN` set, or a bad queue file | queue does not start | `lanes.py` `env_refusal`, `main` |
| lanes.py | exit 1 | at least one idea blocked (queue summary) | not a verdict code; read the SUMMARY lines | `lanes.py` `run()` end |
| compare_all.bat | exit 1 | any idea reports ERROR (or any idea BROKEN, per the integrity page) | docs and records | `PLAYGROUND_RULES.md` section 6; `compare_all.py` docstring |

---

## 5. Inside one flow: the stages of a typical idea

Example: idea 149 (`playground/149_gpu_resident_visibility/`). Its stages are declared in `scripts/run_flow.py` (`STAGES`). The engine is `playground/_shared/pipeline.py`. Other stage kinds exist in `playground/_shared/stages.py` (`datagen`, `headroom_audit`, `train_model1`, `export_predictions`, `nosp_eval`, `m2_summary`, `run_script`, `not_implemented`).

```mermaid
flowchart LR
  L0["run_all.bat: env, then integrity pre-run"] --> S1["source: pins, read idea 101 meshes, nothing re-run"]
  S1 --> S2["tool: pin and self-check"]
  S2 --> S3[("labels: exact visible parts, GPU")]
  S3 --> S4[("train: all and occ networks, GPU only")]
  S4 --> D1{"Device CUDA, no CPU fallback?"}
  D1 -->|no| B0["BLOCKED: INCOMPLETE, exit 3"]
  D1 -->|yes| S5["export: FP32 weights with sha256"]
  S5 --> S6["guard: logits match torch; network hides 1 to 99 percent"]
  S6 --> S7["estimate: scaled from quick; over 30 min stops full run"]
  S7 --> S8[["timing: whole, live twice, v1 to v4, per seed, lane A"]]
  S8 --> S9["score: A/A control, arms against live and whole mesh, holes reported"]
  S9 --> S10["summary: gate_summary.md; decision by GateSpec"]
  S10 --> D2{"gate.declared true?"}
  D2 -->|no| V0["verdict INCOMPLETE"]
  D2 -->|yes| V1["verdict PASS or FAIL"]
```

| Stage | Consumes | Produces | GPU and CPU rule | Guard | Source |
|---|---|---|---|---|---|
| source | pins; idea 101 `state.json`, meshes, held-out views; idea 95 poses | `01_source` (mesh list, rig, views) | reads only, no compute | pins (`_pin_check`) | `run_flow.py` `source_stage` |
| tool | the tool binary at its pin | `02_tool` self-check | tool self-check | pin | `run_flow.py` `tool_stage` |
| labels | tool, meshes, training cameras, held-out views | exact visible parts per camera | GPU (the tool labels parts) | CUDA rule | `run_flow.py` `labels_stage` |
| train | labels | networks `all` and `occ` per mesh and seed, with device | CUDA only (`gpu_train.py`) | `GRD_CUDA`, `GRD_FLOW_CPU` | `run_flow.py` `train_stage`; `gpu_train.py` |
| export | trained weights | weights in the tool format, with sha256 | FP32 | none | `run_flow.py` `export_stage` |
| guard | exported weights, held-out views, torch sample | logit agreement, hidden share | GPU shader vs torch | hidden share 1 to 99 percent; `GRD_EARLY` | `run_flow.py` `guard_stage`; config `guard` |
| estimate | quick run rates, network rows | time estimate per stage | none | 30 minute limit (`max_network_stage_minutes`) | `run_flow.py` `estimate_stage`; config |
| timing | tool, networks, meshes, seeds | `07_draw` CSVs (whole, live twice, v1 to v4) | timed; lane A window; cooled GPU | hardware record; thermal guard | `run_flow.py` `timing_stage`; `run_measured.bat` |
| score | timing CSVs | `06_score`: A/A control, ratios, bootstrap intervals, holes | none (numbers only) | A/A limits (`aa_ratio_max` 0.0025, `aa_half_width_max` 0.005) | `run_flow.py` `score_stage`; config |
| summary | score output; gate and GateSpec | `NN_summary/gate_summary.md`; decision | none | GateSpec, `gate.declared` | `run_flow.py` `summary_stage`; `gate_spec.py` |
| verdict | stage outputs | `verdict.json`, `state.json` with provenance; exit code | none | `write_verdict` | `playground/_shared/flow_common.py` |

**Resume.** A stage that finished with the same parameters and the same code hash is skipped (`pipeline.py` docstring). Editing any flow code re-runs every stage, except that a shared module the flow does not import no longer forces a re-run ("scoped" resume).

**Pre-run integrity.** Before the first stage, `check_integrity.bat --static --write-verdict` runs C1, C2 and C4 (`run_all.bat` of 149; `integrity.py` docstring). A BROKEN result writes an ERROR verdict and exits 1.

---

## 6. Guards and rules map

Each guard, what it checks, when it fires, what it blocks, and the rule behind it.

Queue side, the guards that stop or pace a run of one idea:

```mermaid
flowchart LR
  G1>"CPU network guard"] --> Q1["queue: idea start"]
  G2>"Training env refusal"] --> Q1
  G3>"Queue parser"] --> Q1
  G4>"Pins"] --> Q2["box: pins and tests"]
  G5>"Build skip by tool sha256"] --> Q2
  G6>"Cooldown 47 C or 50 min"] --> Q3["lane A window"]
  G7>"AC power"] --> Q3
  G8>"Quiet watcher"] --> Q3
  G9>"Hardware record VALID"] --> Q4["quick and full run"]
  G19>"Audit pause"] --> Q5["queue waits"]
  G23>"Estimate present, at most 180 min"] --> Q6["full box: start"]
  G24>"Overrun stop at 150 percent"] --> Q7["full run: stopped, exit 124"]
  G25>"Commit check"] --> Q8["git commit"]
```

Flow side, the guards inside a flow and after it:

```mermaid
flowchart LR
  G10>"Pre-run integrity C1 C2 C4"] --> F1["flow start"]
  G11>"Resume fingerprint"] --> F2["each stage"]
  G12>"CUDA only"] --> F3["train and labels"]
  G13>"Flow CPU block"] --> F3
  G14>"Early guards"] --> F4["guard stage"]
  G15>"Network hides 1 to 99 percent"] --> F4
  G16>"Estimate over 30 min"] --> F5["timing"]
  G17>"A/A control limits"] --> F6["score"]
  G18>"GateSpec"] --> F7["summary"]
  G20>"Graduation check"] --> O1["graduate"]
  G21>"Full integrity"] --> O2["compare and docs"]
  G22>"Backlog and idea lints"] --> O2
  G27>"Quick control limits"] --> F8["summary, or INCOMPLETE"]
  G28>"Guard report: one failure at the end"] --> F4
  G29>"Reported arms check"] --> O1
```


| Guard | Checks | When it fires | What it blocks | Rule (section) | Source |
|---|---|---|---|---|---|
| CPU network guard (queue) | CPU network hits not covered by a `cpu_network_work` exemption | before any box of the idea | every box of that idea (`--allow-cpu-network IDEA` lets one through, logged) | Rule 14 (no CPU training; declared CPU path) | `tools/runq/lanes.py` `cpu_guard`, `cpu_hits` |
| CPU network lint | same scanner, repository-wide | CTest | the lint, not runs | Rule 14 | `tests/lint/test_no_cpu_network_work.py` |
| Training env refusal | `NOSP_ALLOW_CPU_TRAIN` set (not 0, not empty) | queue start; flow start | queue (exit 2); flow (SystemExit) | Rule 14 | `lanes.py` `env_refusal`; `scripts/cpu_network_rule.py` |
| Flow CPU block | network stage not on CUDA, or a CPU fallback | in the train stage | the verdict: INCOMPLETE (BLOCKED), exit 3 | Rule 14 | `scripts/cpu_network_rule.py` `cpu_network_guard` |
| CUDA only | device for training | training and labels | the CPU path (unit tests only, recorded) | Rule 14 | `playground/_shared/gpu_train.py` `resolve_device` |
| Queue parser | duplicate ideas, unknown flags, untimed names that look timed | queue read | the queue (exit 2) | Rule 8 and 14 (quick first) | `lanes.py` `parse_queue`, `TIMED_WORDS` |
| Pins | every config pin filled and matching the file | box pins; flow source and tool stages | the idea's tests and runs (BLOCKED line) | pins rule | `lanes.py` `check_pins`; `.ignore/context/tools/pin_config.py` |
| Build skip | tool sha256 equals the pinned value | build box | skips the build (not a block) | pins rule | `lanes.py` `build_skip_reason` |
| Tests skip by hash | scripts, tests and configs hash | tests box | skips the tests (not a block); a failing test blocks | none (queue behaviour) | `lanes.py` `tests_hash`, `after` |
| Cooldown | GPU below 47 C, or 50 minutes since the last window | before each lane A window | the window (waits); lane B runs meanwhile | thermal rule (`lanes.py` docstring) | `lanes.py` `cooldown`, `Config` |
| AC power | battery reading | before each window | the window (waits) | owner item 82 (cited in `wait_ac` docstring) | `lanes.py` `wait_ac` |
| Quiet watcher | `watch_quiet_gpu.ps1` with flags -Need 6, -Threshold 1.5, -LimitMinutes 15; up to 4 tries | before each window | nothing after the 4th try (runs, marked NOQUIET) | thermal rule | `lanes.py` `quiet`; `.ignore/context/tools/watch_quiet_gpu.ps1` |
| Hardware record | foreign CPU load samples; VALID or INVALID | every measured run | not a block by itself; INVALID makes a PASS not clean | Rule 11 (VALID record); owner item 120 (8 percent) | `playground/run_measured.bat` header; `run_measured.py` (called) |
| Thermal guard (flow) | GPU temperature before a stage | off unless `NOSP_THERMAL_GUARD=1` | pauses the stage while hot; recorded as paused_s | none | `playground/_shared/pipeline.py` docstring |
| Integrity pre-run | C1, C2, C4 in static mode | before each flow | the flow: BROKEN gives ERROR, exit 1 | Rule 10 | `playground/149_gpu_resident_visibility/run_all.bat`; `integrity.py` docstring |
| C1 no fake data | rule-9 patterns in scripts and imported tools | pre-run and full | BROKEN on a new hit | Rule 9 | `integrity.py` C1; `rule9_patterns.py`; `tests/lint/test_playground_rule9.py` |
| C2 launcher | errorlevel in blocks; checker call order; exit code | pre-run and full | BROKEN | Rule 10 | `integrity.py` C2 |
| C3 exit codes | launcher against stub flows | full only | BROKEN | Rule 10 | `integrity.py` C3 |
| C4 verdict matches gate | only GateSpec may decide | pre-run and full | BROKEN (direct decide or GateSpec mismatch) | Rule 8 and 10 | `integrity.py` C4 |
| C5 verdict legitimate | provenance, mode full, no older-code stages, predictions for model-scored gates | full | BROKEN; verdicts before 2026-10-10 BROKEN | Rule 10 | `integrity.py` C5 |
| C6, C7 | triviality, stale stage folders | full | REVIEW only | Rule 10 | `integrity.py` C6, C7 |
| Resume fingerprint | parameters and sha256 of scripts and imported shared modules | each stage | skips a stage only when unchanged | Rule 8 | `pipeline.py` docstring |
| GateSpec | quantifier of the gate sentence | the summary stage | a direct decide (C4) | Rule 8 (declare twice, decide once) | `playground/_shared/gate_spec.py` |
| Early guards | degenerate mask, hole budget, flip floor, tier shortfall | before the timed draw | the run ends INCOMPLETE (BLOCKED) early | Rule 9 | `playground/_shared/early_guards.py` docstring |
| Estimate limit | network stage over about 30 minutes | full run, after estimate | the timed stages (fix first) | Rule 14 | 149 `run_flow.py` estimate stage; config |
| Network must hide something | hidden share between 1 and 99 percent | guard stage | the verdict (flow fails its guard) | owner item 113 (holes not a criterion); config | 149 config `guard` |
| A/A control | pooled A/A ratio and half-width | score stage | the gate (INCOMPLETE if out of limits) | Rule 3 example; config | 149 config `aa_ratio_max`, `aa_half_width_max` |
| Audit pause | `AUDIT_PENDING.json` | after a run that needs the agent audit | lane A (waits until file deleted) | failure audit flow | `lanes.py` `audit_gate`; `failure_audit_flow.md` |
| Graduation check | full PASS and integrity not BROKEN (unless owner override); the clean decision with the arms check (`reported_arms.json`), the gate declared, not yet graduated | graduate tool; `graduate_if_clean.py` | the copy | Rule 11; section 17; part 18 | `tools/docs/graduate_idea.py`; `tools/runq/graduate_if_clean.py` |
| Backlog lints | queue ids, tick, mirror, done-when consistency | lint sweep | the commit of trackers | AGENT WORKFLOW RULE 2 | `tests/lint/test_queue_todo_ids.py`; `test_todo_*.py` |
| Idea graph and docs lints | cards, lineage, winner copies | docs build and lints | the docs commit | Rules 9 (cards), 11, 12 | `tests/lint/test_ideas_docs.py`; `test_idea_lineage.py`; `test_winning_ideas.py` |
| Other repository lints | root allow-list, binary keys, placeholders, wall-clock budgets | lint sweep | the commit | Rule 10 and C++ standards | `tests/lint/test_root_hygiene.py` and others |
| Worker scope | exclusive files, no build, no git | brief and harvest | discards out-of-scope edits | AGENT WORKFLOW RULES 3, 7 | `parallel_prompt.md` Phases 2 and 3 |
| Conformity audit | zero allocation, RAII, oracle parity, boundaries | before any engine compile | REVISE sends work back | engine invariants (`AGENTS.md`) | `parallel_prompt.md` Phase 4 |
| Estimate and 180-minute limit | `--estimate-min N` on the full run's queue line; at most 180 minutes | before the full box starts | the full box (REFUSE, idea blocked) | owner rule, section 17 (Limits) | `tools/runq/lanes.py` `full_allowed`, `refusal_reason` |
| Overrun stop | a full run past 150 percent of its estimate, by its own process tree | while the run is timing | the run: stopped, recorded stopped-on-overrun (exit 124), not FAIL | section 17 (Limits) | `tools/runq/lanes.py` `overrun_due`, `OVERRUN_EXIT` |
| Estimate mismatch | queue figure and the idea's estimate file more than a factor of 2 apart | when the full box is read | nothing: a WARN line only | section 17 (Estimates go into the queue file) | `tools/runq/lanes.py` `estimate_mismatch` |
| Commit check | timed run in progress; staged file over 20 MB; scratch or heavy data staged; message not a title | before each `git commit` | the commit (exit 1, one PROBLEM line each) | `PLAYGROUND_RULES.md` section 15 (commit rules); part 17 item 13 | `tools/runq/commit_check.py` |
| Reported-arms check | a real arm faster than the gated one (not a best case; a graduated sibling named) | graduation check | graduation (a faster real arm); a missing or invalid file is not clean | section 17 (Reported arms, Sibling winner) | `tools/runq/graduate_if_clean.py`, `tools/runq/reported_arms.py` |
| Guard report | every unit of a guard stage checked; one failure at the end | end of a flow's guard stage | the stage (fails once, after the last unit) | section 17 (Reported arms) | `tools/runq/guard_report.py` |
| Quick-run control | a quick run's A/A control against the full-run limits (about 36 views, one real mesh) | quick run summary | the summary: a failed control ends the quick run INCOMPLETE; the main session decides | section 17 (Quick runs have a steady control) | playground/149 `scripts/run_flow.py` (summary stage) |

---

## 7. Roles as swimlanes

Who does what, and who may edit what.

```mermaid
flowchart TD
  subgraph OWNER["Owner"]
    o1["Decides gate, winner changes, CPU path, rest or drop, full runs"]
  end
  subgraph MAIN["Main session"]
    m1["Plans, writes todo, plan, catalog, configs"]
    m2["Builds, runs ctest and pytest, re-pins"]
    m3["Writes queue lines, reads the table"]
    m4["Applies records, writes docs, commits"]
  end
  subgraph WORK["Workers"]
    w1["Write files inside the allow-list only"]
  end
  subgraph AUD["Auditors"]
    a1["Read only: conformity audit, agent audit"]
  end
  subgraph QUE["Run queue"]
    q1["Guards, cooldown, quiet check, runs boxes"]
    q2["Writes state folder and AUDIT_PENDING"]
  end
  subgraph FLO["Flow"]
    f1["Integrity pre-run, stages, verdict.json"]
  end
  o1 --> m3
  m1 --> w1
  w1 --> m2
  m2 --> m3
  m3 --> q1
  q1 --> f1
  f1 --> q2
  q2 --> a1
  a1 --> m4
  m4 --> o1
```

| Role | Does | May edit | May not |
|---|---|---|---|
| Owner | decides; answers multiple-choice questions | nothing in the repository; decisions are recorded by the main session | (none in the rules) |
| Main session | plans, builds, tests, runs the queue, applies records, commits | trackers (todo, plans, benchmark notes), `catalog.json`, configs and pins, shared code, idea folders, `CMakeLists.txt`, `CMakePresets.json` | nothing forbidden for it; but winners are frozen without a yes (Rule 13) |
| Workers | write code, tests and configs inside their brief | only the files named in the brief (exclusive allow-list) | build, test, run, git writes; edit trackers, catalog, shared engine files not in their list; stop and report instead |
| Auditors | read code and records; write a report | nothing | edit, build or run |
| Run queue | run boxes, write `tools/runq/state/`, pause lane A | state folder and logs; the flow writes its own `_output` folder | edit code or trackers; decide a verdict; start a blocked idea's boxes |
| Flow | run stages, write `_output/<idea>/<mode>/` and verdict | its own output folder and cache | edit its code; decide with `ctx.decide` directly (C4) |
| Winners | (not a role) | nothing, unless the owner answers yes | any change, rebuild, re-pin or re-run of a winner's code, config or record (Rule 13) |

**During a timed run** no commits, sub-agents or session turns start (user memory index entry `no-git-or-agents-during-timing`). The memory file itself was not opened for this document.

---

## 8. Decision points for the owner

Which decisions are his, how they are asked, and what happens with no answer.

```mermaid
flowchart LR
  A1["Winner touched?"] --> D1{{"Owner: yes, no, variant, other"}}
  A2["Declared CPU network path?"] --> D2{{"Owner: accept, or move to GPU"}}
  A3["Pre-check numbers in"] --> D3{{"Owner: confirm or fix gate"}}
  A4["Quick table ready"] --> D4{{"Owner: approve full runs, or hold"}}
  A5["Idea with no room or a weak result"] --> D5{{"Owner: rest, drop, or hold"}}
  A6["PASS that is not clean"] --> D6{{"Owner: graduate or keep in playground"}}
  A7["Agent audit says RE-RUN ONLY"] --> D7{{"Owner: re-run or record"}}
  A8["Queue CPU guard blocks an idea"] --> D8{{"Owner: allow one idea, logged"}}
```

| Decision | Graph id | When it is asked | How it is asked | No answer means | Source |
|---|---|---|---|---|---|
| Change a winning idea | `DEC_OWNER_WINNER` | any work touching a winner or a recorded win | "Are you sure you want to change winning idea <id>?" with [yes] [no] [create a variant winning idea instead] [other] | not a yes: nothing changes | `PLAYGROUND_RULES.md` 13 |
| Accept a declared CPU path | `DEC_OWNER_CPU_ACCEPT` | before the build, when a stage runs a network on the CPU | multiple choice (accept, or move the path to the GPU) | the path is not accepted (the rule says the owner confirms); the code does not check the confirmation | `PLAYGROUND_RULES.md` 14; `queue.md` (idea 157 accepted 2026-11-18) |
| Confirm or fix the gate | `DEC_OWNER_GATE` | after the pre-check, before the build | multiple choice or free text | the gate stays PROPOSED, and a run ends INCOMPLETE | 149 README (Gate section); config `gate.declared` |
| Let one idea through the CPU guard | `DEC_OWNER_CPU_OVERRIDE` | when the queue blocks an idea for CPU network work | the flag `--allow-cpu-network IDEA`, logged as OWNER OVERRIDE | the idea stays blocked | `lanes.py` `cpu_guard` |
| Approve full runs | `DEC_OWNER_FULL_RUN` | after the one table from the quick runs | the table; the owner approves or holds | no queue line is written; no code gate | `queue.md` ORDER NOW step 4 |
| Rest, drop, or hold | `DEC_OWNER_REST_DROP` | after the table or when room is under 2 percent | multiple choice (the queue shows AT REST lines as examples) | the idea is held; the no-room rule still stops it | `queue.md` section 1; owner item 124 (b) |
| Graduate a PASS that is not clean | `DEC_OWNER_PASS_NOT_CLEAN` | after the report of the reasons | multiple choice | not graduated (the report is first, by rule) | `PLAYGROUND_RULES.md` 11; owner item 122 (i) |
| Re-run after FAIL | `DEC_OWNER_RERUN` | when the audit says RE-RUN ONLY | the owner's call | recorded as it stands | owner item 86 |

The default when the owner does not answer is the recommended option, as the user's memory index says (`mcq-for-open-questions`). The exception is a winner: no answer is not a yes (`PLAYGROUND_RULES.md` 13; owner item 116, where "no preference" was once taken as a recommendation and later confirmed by the owner).

---

## 9. Timeline view of a typical idea

Rough durations, only where the files give them. A dash means the files give no duration.

```mermaid
flowchart LR
  T1["Pre-check: about 80 s on a busy machine (149 indicative)"] --> T2["Quick run: smoke, duration not stated"]
  T2 --> T3["Quick audit and table: minutes to hours of main-session work"]
  T3 --> T4["Full run: hours (132 re-run estimate 4 to 4.5 h; 131 untimed stage 5 h 10 min before stop)"]
  T4 --> T5["Failure audit: seconds"]
  T5 --> T6["Agent audit: waits for the agent; no duration stated"]
  T6 --> T7["Docs and lints: minutes (full integrity refresh takes minutes)"]
```

| Item | Duration | Source |
|---|---|---|
| Pre-check of 149 | 80 s (busy machine, indicative) | `playground/149_gpu_resident_visibility/README.md` |
| Quick run | not stated; by design it is a smoke run (one mesh, one seed, 6 views for 149) | `PLAYGROUND_RULES.md` 5; 149 README |
| Full run, typical | hours; 132's re-run estimated at about 4 to 4.5 h of machine time | `.ignore/owner_decisions.md` item 86 |
| Full run, bad case | 131 stopped after 5 h 10 min in one untimed stage, about 16 h left | owner item 123 |
| CPU training estimate (124) | about 2 h 45 min for 27 networks (the reason for the GPU rule) | `.ignore/todo/todo.md` (precheck-covers-preparation-stages) |
| Dataset generation (full, shared cache) | about 16 min each | `playground/_shared/stages.py` docstring |
| Cooldown before a window | up to 50 min; GPU read every 60 s; target below 47 C | `lanes.py` Config, `cooldown` |
| Heavy lane-B slot after a window | first 10 min | `lanes.py` `heavy_slot_s` |
| Quiet watcher | up to 4 tries, each up to 15 min | `lanes.py` `quiet`; `watch_quiet_gpu.ps1` call |
| AC wait | polled every 30 s; log every 10 min | `lanes.py` `wait_ac` |
| Audit pause | until the main session deletes the file; log every 10 min | `lanes.py` `audit_gate` (`audit_beat_s` 600) |
| Failure audit | seconds, no agent | `failure_audit_flow.md` section 1 |
| Agent audit | read-only, under 400 words; duration not stated | `failure_audit_flow.md` section 2 |
| Heartbeat and stall warning | heartbeat every 5 min; stall warning after 30 min without output | `lanes.py` Config |
| Full integrity refresh | minutes | `tools/docs/build_ideas_docs.py` docstring |
| Network stage limit | 30 min, fixed before the run | `PLAYGROUND_RULES.md` 14; 149 config |

---

## 10. Glossary

| Term | Meaning | Source |
|---|---|---|
| Idea | one experiment: its playground folder plus the project code it uses, plan, backlog entry and documentation | `.agents/AGENTS.md` (What Idea Means) |
| Gate | the sentence that decides PASS or FAIL, fixed before results; declared twice (text and GateSpec) | Rules 4 and 8 |
| Tier | a size class of meshes (for example T100k, T250k, T500k); "every tier" is a quantifier of a gate | 149 README (gate) |
| Arm | one variant timed inside one tool against the same baseline (for example v1 to v4, live, whole) | 149 README (arms) |
| Baseline (live) | the reference method timed in the same rounds (for example the live GPU culls) | 149 README |
| Pre-check | an untimed check before a full run: room, network stages, headroom; never a verdict | `PLAYGROUND_RULES.md` 14; 149 `precheck/` |
| Room to win | the gap in percent between the baseline and the best possible result | `PLAYGROUND_RULES.md` 14 |
| At rest | an idea kept out of the queue (no room, or owner decision); not run and not dropped | `queue.md` (AT REST lines) |
| Drop | an idea closed with a one-line reason | `failure_audit_flow.md` section 3 |
| Variant | a new idea folder that names its parent; the way to improve a winner | Rules 12 and 13 |
| Parent and root | a variant's first named earlier idea; a root names none | Rule 12 |
| Winner | an idea recorded as a win (for example 125, 145) | Rule 13 |
| Graduated | a winner copied to `winning_ideas/`, frozen, with a manifest | Rule 11 |
| Clean pass | a full PASS with every cost counted, a VALID record, integrity not BROKEN, no real reported arm faster than the gated one (a best case does not count; a graduated sibling is named) | Rule 11; section 17 |
| Frozen | not edited, rebuilt, re-pinned or re-run without the owner's yes | Rule 13 |
| Pins | sha256 values in a config for each input file and the tool; checked before runs | `pin_config.py` docstring |
| A/A control | the baseline run twice, to show the measurement noise; its ratio and half-width have limits | 149 config (`aa_*`); `PLAYGROUND_RULES.md` 3 |
| Lane A | the measured window: one idea at a time, cooled, quiet, on AC | `lanes.py` docstring |
| Lane B | CPU-only work that may run while lane A cools (builds, pins, tests, untimed stages) | `lanes.py` docstring |
| Box | one job of the queue (build, pins, tests, untimed, quick, full, record) | `lanes.py` `Box` |
| Hardware record | `hardware_run.md` and `.json`: VALID or INVALID, with load samples and marker files | `run_measured.bat` header |
| INVALID record | a measured run with foreign load above the limit; not clean | owner item 120 |
| Integrity states | OK, BROKEN (blocks the verdict), REVIEW (needs a look, changes nothing), N/A | `integrity.py` docstring |
| UNTRUSTED | a PASS or FAIL shown with a BROKEN integrity mark | `compare_all.py` docstring |
| BLOCKED | three meanings: a queue block (the idea is skipped); a flow INCOMPLETE with BLOCKED text; an audit trigger word | see Open points |
| Verdict | `verdict.json`: PASS, FAIL, INCOMPLETE, NOT_IMPLEMENTED or ERROR, with exit code | Rules 2 and 3 |
| Quick and full | mode of a run; a quick run proves wiring, a full run is the only one for READMEs and todo | Rule 5 |
| Resume | a finished stage is skipped when parameters and code hash match | Rule 8 |
| Provenance | code hashes, binaries, stages run and resumed, recorded in the verdict | `pipeline.py` docstring |
| Stage | one step of a flow; a stage that is not implemented is declared and ends INCOMPLETE | Rule 8 |
| Timed stage | a stage that times something; runs only in lane A | `pipeline.py` `DEFAULT_TIMED_NAMES` |
| Untimed stage | a CPU-only stage that lane B may run before the window | `lanes.py` `boxes_for` |
| Early guard | a cheap untimed check before timing | `early_guards.py` docstring |
| Network rows | number of network evaluations of a stage: poses x rows per pose x meshes x seeds | Rule 14 |
| CPU network path, `cpu_network_work` | a declared CPU network stage with where and why, confirmed by the owner | Rule 14 |
| Owner override | the owner's `--allow-cpu-network IDEA`, logged | `lanes.py` |
| Pending audit | `AUDIT_PENDING.json`: lane A waits until the main session deletes it | `failure_audit_flow.md` |
| needs_agent_audit | true for FAIL, INCOMPLETE, BLOCKED, ERROR, UNKNOWN or any flag | `failure_audit.py` |
| Cause vocabulary | inference, search, traversal, complexity, training_data, gate_baseline, harness_bug, no_headroom, external, other | `failure_audit.py` CAUSES |
| DROP, REITERATE, RE-RUN ONLY | the three outcomes of a FAIL audit | `failure_audit_flow.md` section 2 |
| Holes | parts wrongly hidden by a method; reported, never a criterion | owner item 113 |
| Reservation tag | `[currently being worked on , avoid edits ]` on a todo entry in progress | `parallel_prompt.md` Phase 1 |
| Current marker | `[->current<-]` in the queue, showing where the session is | `queue.md` header |
| Allow-list | the exact files a worker may write | AGENT WORKFLOW RULES 3 and 7 |
| Cooldown | waiting until the GPU is below 47 C (or 50 min) before a window | `lanes.py` `cooldown` |
| Quiet watcher | the check that the GPU has no foreign load | `watch_quiet_gpu.ps1` |
| NOQUIET | a window that ran after 4 quiet tries failed | `lanes.py` `quiet` |
| Code hash, tests hash | hashes that let a quick run or a test pass be skipped | `lanes.py` `code_hash`, `tests_hash` |
| Catalog | `doc/ideas/catalog.json`, the hand-written source of the idea docs | `build_ideas_docs.py` docstring |
| Idea card | the generated block between markers at the top of an idea README | `.agents/AGENTS.md` role 9 |
| Estimate line | the `--estimate-min N` on a full run's queue line: the only figure that lets it start (at most 180 minutes) and sets its 150 percent stop | `tools/runq/lanes.py` docstring; part 18 |
| Overrun stop, stopped on overrun | a full run stopped at 150 percent of its estimate, recorded as stopped-on-overrun (exit 124), never as FAIL | `tools/runq/lanes.py` `OVERRUN_EXIT`; part 18 |
| Commit check | `tools/runq/commit_check.py`, run before each commit: no timed run, no staged file over 20 MB, no scratch or heavy data, title only | `commit_check.py` docstring; part 18 |
| Reported arms | `reported_arms.json`: the gated arm and every other arm timed on the gate's views, with its cost and whether it is a real method | `tools/runq/reported_arms.py` docstring; part 18 |
| Breakdown | `breakdown.json`: where the time went, the gap to the best case and to the baseline, and the share of views per path; "no headroom" means a possible gain under 2 percent | `tools/runq/breakdown.py` docstring; part 18 |
| Guard report | `guard_report.json`: the result of every unit of a guard stage; the stage fails once, after the last unit | `tools/runq/guard_report.py` docstring; part 18 |
| Conditional win | a win that holds under a stated condition; it counts when the condition is written beside every statement of it, and never replaces a declared gate | owner, 2026-11-19 (owner_decisions item 167); part 18 |
| Quick control | the A/A control of a quick run (about 36 views on one real mesh), held to the same limits as a full run | section 17; part 18 |

---

## 11. Temperature and machine-state controls

Controls that decide when a measured window may start, what pauses a run, and what makes its numbers VALID or INVALID. Graph ids are `G12` nodes plus the existing `GRD_COOLDOWN`, `GRD_QUIET`, `GRD_AC`, `GRD_HW_RECORD`, `RUL_THERMAL`, `RUL_HW_RECORD`.

Sources: `tools/runq/lanes.py` (Config, `cooldown`, `wait_ac`, `quiet`, `quiet_wait`, `audit_gate`, `run`; the lane-B heat note in its docstring); `tools/bench/run_measured.py` (docstring, `main`, `write_record`); `playground/run_measured.bat`; `tools/bench/preflight.py` (docstring, `load_limit`, `check_during`, `DEFAULT_MAX_CPU_LOAD`); `playground/_shared/thermal.py`; `.ignore/benchmark_results/machines.json`; `playground/_output/124_occlusion_visible_part_lod/full/verdict.json` (provenance block).

Two levels. The queue decides when a window opens (diagram 11a). Inside a flow, the thermal guard pauses only between stages and meshes (diagram 11b). The measurement itself records what happened and marks the record VALID or INVALID.

```mermaid
flowchart LR
  W1["Lane B boxes run while lane A waits"] --> W2{"GPU below 47 C, or 50 min since the last window?"}
  W2 -->|"no: read every 60 s"| W1
  W2 -->|yes| W3{"On AC power?"}
  W3 -->|"battery: check every 30 s, log every 10 min"| W3
  W3 -->|yes| W4["Quiet watcher, up to 4 tries"]
  W4 -->|"not quiet after 4 tries: NOQUIET, runs anyway"| W5
  W4 -->|quiet| W5[["Preflight P1 to P6"]]
  W5 --> W6{"Preflight FAIL and enforced?"}
  W6 -->|yes| W7["Nothing launched, exit 4"]
  W6 -->|"no: runs, state recorded"| W8[["Command, load sampled every 120 s"]]
  W8 --> W9{"Counted sample above the limit?"}
  W9 -->|yes| W10["Record INVALID, LOAD_INVALID marker"]
  W9 -->|no| W11["Record VALID, exit code kept"]
```

Diagram 11a: the window gate, in `lanes.py` order. Lane B is the CPU-only work that runs while lane A cools.

```mermaid
flowchart LR
  F1["Stage or mesh ends"] --> F2{"GPU at or above 78 C, or a thermal slowdown bit?"}
  F2 -->|no| F3["Next stage or mesh"]
  F2 -->|yes| F4["Pause, poll every 60 s"]
  F4 -->|"below 47 C"| F5["Pause logged, paused_s"]
  F4 -->|"4 hours passed: timed out, run goes on"| F5
  F5 --> F3
  F6["Off unless NOSP_THERMAL_GUARD=1"] -.-> F2
```

Diagram 11b: the thermal guard inside a flow. It runs only when switched on.

### Thresholds and numbers

| Control | Value | Constant or flag | Graph id | Source |
|---|---|---|---|---|
| Cooldown end | GPU below 47 C, or 50 min after the last lane-A window ended (whichever comes first) | `Config.temp_limit` 47.0, `cooldown_max_s` 50 x 60 | `GRD_COOLDOWN`, `ACT_COOLDOWN` | `lanes.py` Config, `cooldown()` |
| GPU reading during cooldown | every 60 s | `Config.poll_s` 60.0 | `DEC_COOLDOWN_END` | `lanes.py` Config |
| First cooldown | on, before the first window | `Config.first_cooldown` True | `ACT_COOLDOWN` | `lanes.py` Config |
| Heavy lane-B boxes first | the first 10 min after a window | `Config.heavy_slot_s` 600 | `ACT_LANE_HEAT` | `lanes.py` Config, docstring |
| Builds while lane A cools | 2 parallel jobs | `Config.cooling_build_jobs` 2 | `ACT_LANE_HEAT` | `lanes.py` Config, `env_for` |
| Lane-B priority | below normal on Windows | `Config.below_normal` True, `BELOW_NORMAL_PRIORITY_CLASS` 0x4000 | `ACT_LANE_HEAT` | `lanes.py` `popen_flags` |
| AC power | never start a timed window on battery; check every 30 s; log every 10 min | `wait_ac()` (600 s log beat) | `GRD_AC`, `DEC_ON_AC` | `lanes.py` `wait_ac` |
| Quiet watcher | up to 4 tries; each try runs the watcher with -Need 6, -Threshold 1.5, -LimitMinutes 15; after the 4th try the window runs and is logged NOQUIET | `Config.quiet_tries` 4 | `GRD_QUIET`, `DEC_QUIET_OK` | `lanes.py` `quiet`, `quiet_wait` |
| Audit pause | waits until `AUDIT_PENDING.json` is deleted; no time limit; log every 10 min | `Config.audit_beat_s` 600 | `GRD_AUDIT_PAUSE` | `lanes.py` `audit_gate` |
| Heartbeat | every 5 min while a box runs | `Config.heartbeat_s` 300 | `ACT_HEARTBEAT` | `lanes.py` Config, `run` |
| Stall note | after 30 min with no new output; a note only | `Config.stall_s` 1800 | `ACT_HEARTBEAT` | `lanes.py` Config, `run` |
| Foreign-load sample | every 120 s during the command and once after it; each measured over 2 s | `--sample-interval` 120 | `ACT_LOAD_SAMPLE` | `run_measured.py` docstring; `preflight.py` P4 |
| Load limit | 8 % on the AMD 5900HS registry row (the owner's machine); 15 % on the Intel 155U row; 8.0 in code for an unknown machine | `DEFAULT_MAX_CPU_LOAD` 8.0; `max_cpu_load_pct` in `machines.json`; `--max-cpu-load` | `GRD_LOAD_LIMIT`, `DEC_LOAD_OVER` | `preflight.py`; `.ignore/benchmark_results/machines.json`; `.ignore/owner_decisions.md` item 120 |
| Flow pause, start | GPU at or above 78 C, or throttle bit 0x20 (SW thermal) or 0x40 (HW thermal) | `DEFAULT_LIMIT_C` 78.0; `NOSP_THERMAL_LIMIT_C` | `DEC_GPU_HOT` | `thermal.py` docstring and constants |
| Flow pause, end | GPU below 47 C; polled every 60 s; after 14400 s (4 h) the wait gives up and the run continues, recorded as timed out | `DEFAULT_RESUME_C` 47.0, `DEFAULT_POLL_S` 60.0, `DEFAULT_MAX_WAIT_S` 14400 | `ACT_THERMAL_PAUSE` | `thermal.py` constants and `Guard` docstring |
| Exit codes of the measured wrapper | 3 NOT MEASURED (launch failed); 4 preflight FAIL (enforced only); 6 INVALID (enforced only); otherwise the command's own code | `EXIT_LAUNCH_FAILED`, `EXIT_PREFLIGHT_FAIL`, `EXIT_LOAD_INVALID` | `ACT_NOT_MEASURED`, `DEC_PREFLIGHT_FAIL`, `ACT_RECORD_INVALID` | `run_measured.py` constants and `main` |

### What pauses or delays a run

| Delay | How long | Who waits | Source |
|---|---|---|---|
| Cooldown before a window | until the GPU is below 47 C, or 50 min since the last window | lane A; lane B boxes run meanwhile | `lanes.py` `cooldown` |
| Battery | until AC returns; no limit | lane A; a timed run never starts on battery | `lanes.py` `wait_ac` |
| Quiet watcher | up to 4 tries, each up to 15 min (the watcher's own limit), so up to about one hour in all; then the window runs anyway (NOQUIET) | lane A | `lanes.py` `quiet`; `quiet_wait` |
| Audit pause | until the main session deletes `AUDIT_PENDING.json`; no limit | lane A, between runs only, never inside a timed window | `lanes.py` `audit_gate`; `.ignore/implementation/failure_audit_flow.md` section 1 |
| Thermal pause inside a flow | while the GPU is at or above 78 C, up to 4 h per pause; only when the guard is on | the flow, between stages or meshes; paused time is never timed | `thermal.py`; `run_measured.py` `--thermal-guard` |
| Preflight FAIL | none when it runs anyway; in enforced mode nothing launches | the command is not started | `run_measured.py` `main` |

### What makes a record VALID or INVALID

| Case | Status | Exit code | Clean PASS possible? | Source |
|---|---|---|---|---|
| No counted load sample above the limit, preflight passed, command launched | VALID | the command's own code | yes, if the other clean-pass criteria hold | `run_measured.py` `main` (state = VALID); `PLAYGROUND_RULES.md` section 11 |
| One counted foreign-load sample above the limit | INVALID; `.LOAD_INVALID` written | 6 only in enforced mode; otherwise the command's code | no (rule 11) | `preflight.py` `check_during`; `run_measured.py` `main`; owner item 120 |
| Samples taken during a thermal pause | recorded, not counted | unchanged | not a cause by itself | `run_measured.py` docstring (thermal notes); `mark_samples` |
| GPU thermal slowdown seen in a sample | marked "THERMAL SLOWDOWN seen" in the record | unchanged | not INVALID by itself | `run_measured.py` docstring; `write_record` |
| Preflight FAIL but the run went on (record-only) | state "PREFLIGHT FAIL, ran anyway" (not VALID) | the command's code | no | `run_measured.py` `main` |
| Command could not start | NOT MEASURED; `.LAUNCH_FAILED` | 3 | no | `run_measured.py` `main` |

### What the owner keeps

The power plan, the GPU clocks and the driver versions are read and written into the record, never set by code. `preflight.py` reads the active power plan with `powercfg /getactivescheme` (check P3 fails a mismatch with the registry) and records the GPU clocks and throttle reasons (P6). A search of `tools`, `playground/_shared` and the `.bat` files found no call that sets a plan, a clock or a driver. The verdict of idea 124 records `power_plan` "Turbo" and `battery_status` "2" in its provenance block; `lanes.py` reads 1 as discharging on battery. Graph id `RUL_OWNER_SETTINGS`.

### Notes

- The thermal guard in a flow is off unless `NOSP_THERMAL_GUARD=1` (`thermal.py` `enabled()`). The queue sets `--thermal-guard` only when `--measured-args` names it (`Config.measured_args` is empty by default). Without it, the cooldown before the window is the only heat control.
- A measured run is record-only by default in the playground (`run_measured.py` `main`: `record_only = not args.enforce`). `playground/run_measured.bat` adds `--enforce` only when `NOSP_MEASURED_ENFORCE=1`. An INVALID record therefore does not stop the queue. Open point 27.
- The load limit disagrees between the code default (8.0) and the help text and P4 wording (15 %). Open point 19.

---

## 12. The audit flow, end to end

Every full run gets an automatic first-pass report in seconds. A FAIL, INCOMPLETE, BLOCKED, ERROR, UNKNOWN or flagged result pauses lane A for a read-only agent audit. The main session checks the agent's numbers, records the cause and the decision, and removes the pause. Graph ids: `ACT_FAILURE_AUDIT`, `DEC_NEEDS_AUDIT`, `ACT_AUDIT_PAUSE`, `ACT_AGENT_AUDIT`, `ACT_AUDIT_RECORD`, `DEC_FAIL_OUTCOME`, plus the G13 nodes.

Sources: `.ignore/implementation/failure_audit_flow.md` (sections 1 to 3); `tools/runq/failure_audit.py` (docstring, `CAUSES`, `STAGE_CATEGORIES`, `metric_flags`, `audit`); `tools/runq/lanes.py` (`audit_gate`, `run`); `tools/runq/record_verdict.py` (docstring: the six targets); `.ignore/owner_decisions.md` items 76, 82, 86, 111, 117, 121; `.ignore/audit/`; `playground/PLAYGROUND_RULES.md` section 14 (last paragraphs).

```mermaid
flowchart TD
  A1["Full run, or a quick run that blocks: verdict.json"] --> A2["Record draft: dry run, stored"]
  A2 --> A3["failure_audit.py: time split, flags, first guess"]
  A3 --> A4{"FAIL, INCOMPLETE, BLOCKED, ERROR, UNKNOWN or any flag?"}
  A4 -->|no| A9["Queue goes on"]
  A4 -->|yes| A5["AUDIT_PENDING.json: lane A waits"]
  A5 --> A6["Read-only agent, one per idea, five-step brief"]
  A6 --> A7["Main session spot-checks file, line and numbers"]
  A7 --> A8{"Agent's recommendation, recorded"}
  A8 -->|DROP| B1["One-line reason in catalog and todo"]
  A8 -->|REITERATE| B2["New variant todo entry, back to intake"]
  A8 -->|RE-RUN ONLY| B3["Owner's call"]
  B1 --> A10["Main session deletes the pending file"]
  B2 --> A10
  B3 --> A10
  A10 --> A9
  C1["Quick run audited before any full run (section 14)"] -.-> A2
  C2["Near-miss audits: same brief, past ideas"] -.-> A6
```

### The stages

| Stage | Who | Reads | Writes | Graph id | Source |
|---|---|---|---|---|---|
| Automatic report | queue, no agent | `verdict.json`, `state.json` | `failure_audit.md` and `.json` in the run folder; time by category; flags; first-guess cause; `needs_agent_audit` | `ACT_FAILURE_AUDIT` | `failure_audit.py` docstring and `audit()` |
| Pause | queue | the `needs_agent_audit` flag | `AUDIT_PENDING.json` in `tools/runq/state/`; lane A waits, logging every 10 min | `ACT_AUDIT_PAUSE`, `GRD_AUDIT_PAUSE` | `lanes.py` `audit_gate` |
| Brief | given to the agent by the main session | the failure report | the five steps of the brief | `ART_AUDIT_BRIEF` | `failure_audit_flow.md` section 2 |
| Agent audit | read-only agent, no edits, no runs, no builds | the report, verdict, gate summary, README card, flow, core scripts, C++ tool | a note under 400 words: cause from the vocabulary, file and line, decision | `ACT_AGENT_AUDIT` | `failure_audit_flow.md` section 2 |
| Spot check | main session | the note and the cited lines and numbers | a checked note | `ACT_SPOT_CHECK` | `owner_decisions.md` items 86, 111, 117, 121 |
| Record | main session | the checked note | the cause and the decision in the catalog note and todo; pending file deleted | `ACT_AUDIT_RECORD`, `ACT_RESUME` | `failure_audit_flow.md` section 3 |

### The three decisions

| Decision | Meaning | Where it is written | Example in the owner's items | Graph id |
|---|---|---|---|---|
| DROP | no headroom, or the idea fails even at zero inference or decision cost | a one-line reason in the catalog note and the todo | 122 (`gate_baseline`, then `no_headroom`), item 111; 132, item 86 | `ACT_DROP_RECORD` |
| REITERATE | a bug or a fixable cost, and the estimate reaches the gate; the change is named | a new todo entry and a new variant folder; the winner and the old record stay | 124 was left as FAIL with a variant that waits for the owner, item 121 | `ACT_REITERATE` |
| RE-RUN ONLY | spoiled by something outside the idea | the owner decides whether to re-run | item 82: 132 and 127 were spoiled by running on battery and each gets one re-run | `DEC_OWNER_RERUN` |

### Where each result is written

| Result | File or place | Written by | Source |
|---|---|---|---|
| Report and first guess | `playground/_output/<idea>/<mode>/failure_audit.md` and `.json` | `failure_audit.py` | `failure_audit.py` `write_audit` |
| Pending pause | `tools/runq/state/AUDIT_PENDING.json` | `lanes.py` | `lanes.py` `audit_gate` |
| Six records (owner item, catalog gate note, todo RESULT line, plan execution log, two handoff tables) | `.ignore/owner_decisions.md`, `doc/ideas/catalog.json`, `.ignore/todo/todo.md`, the plan, handoff copies outside the repo | `record_verdict.py` (dry run first; main session applies) | `record_verdict.py` docstring |
| Agent note and spot check | the catalog note and the todo; dated reports in `.ignore/audit/` | main session | `failure_audit_flow.md` section 3; `.ignore/audit/` listing |

### Flags the first pass raises

The flag kinds are `path_share`, `zero_threshold`, `seeds_identical`, `count_vs_time`, `counted_loss`, `decision_heavy` (decision share over 5 %), `low_headroom` (oracle, headroom or ceiling gain under 3 %), `degenerate` and `pins`. Each flag names a first-guess cause from the vocabulary: inference, search, traversal, complexity, training_data, gate_baseline, harness_bug, no_headroom, external, other. Graph id `GRD_AUDIT_FLAGS`. Source: `failure_audit.py` `metric_flags`, `CAUSES`.

### Quick runs, conformity and near misses

- **Quick run before any full run.** The rule is the last paragraph of section 14 of `PLAYGROUND_RULES.md`: no full run before the quick run of that idea has run and been audited; all quick audits come first, then one table goes to the owner. The code runs the quick line before the full line of the same idea. The automatic report runs after a quick run only when that run blocks the idea (`lanes.py` `run`, `after`). The audit of the other quick runs and the table are manual (`ACT_QUICK_TABLE`, open point 25).
- **Conformity audit of freshly built ideas.** A read-only auditor checks the changed C++ against zero allocation, RAII, oracle parity and file boundaries before any compile (`parallel_prompt.md` Phase 4, graph `ACT_CONFORMITY_AUDIT`). The text of Phase 4 says it covers all modified and new files; the graph notes that the audit was used for engine code, and that idea code was checked by the main session in the 2026-11-18 wave. Open point 26.
- **Near-miss audit.** The owner chose, at the end of the 2026-11-17 queue, that past near misses get the same agent audit (`failure_audit_flow.md` section 3). Item 117 records 14 audits, all DROP. Graph id `ACT_NEAR_MISS_AUDIT`.

### Limits

- The pause has no time limit. Lane A waits until the main session deletes the pending file (`audit_gate`). Open point 24.
- The first-pass cause is a guess, never a decision (`failure_audit.py` docstring).
- Nothing in the queue runs the agent. The agent audit is started by the main session.

---

## 13. CPU and GPU checks

Where each network runs is decided by the question its answer serves. Training always runs on the GPU, and no CPU training is ever allowed. Three guards enforce this in code, and a declared CPU path is the only exception the rules allow.

Sources: `playground/PLAYGROUND_RULES.md` section 14, including its last paragraphs; `tests/lint/test_no_cpu_network_work.py` (docstring, `scan_idea`, `exemptions`, `covers`, the baseline tests); `tools/runq/lanes.py` (`cpu_hits`, `cpu_guard` in its docstring, `env_refusal`, `--allow-cpu-network`); `playground/149_gpu_resident_visibility/scripts/cpu_network_rule.py`; `playground/_shared/gpu_train.py` (`resolve_device`).

```mermaid
flowchart TD
  N0["A network stage"] --> N1{"Is its answer used by work on the GPU?"}
  N1 -->|yes| G1["GPU: model on the GPU, answers used there"]
  N1 -->|"no: the work is on the CPU"| N2{"Is the inference live during the run?"}
  N2 -->|yes| G1
  N2 -->|no| N3{"Is it expensive: many rows or a big network?"}
  N3 -->|yes| G1
  N3 -->|no| N4{"GPU inference, wait and hand-off clearly below CPU inference?"}
  N4 -->|yes| G1
  N4 -->|"in doubt"| M1["Measure both paths, record both numbers"]
  M1 -.-> N4
  N4 -->|no| C1["CPU path: declared as cpu_network_work, owner confirms"]
  T1["Training: always CUDA, never CPU"] -.-> G1
```

Diagram 13a: the question "where does this network run?". Source: `PLAYGROUND_RULES.md` section 14 (run-time inference, owner item 124).

```mermaid
flowchart LR
  L1["Lint, CTest: every idea folder scanned"] --> L2{"New hit with no exemption?"}
  L2 -->|yes| L3["Lint fails"]
  L2 -->|no| L4["Lint passes; frozen baseline rows allowed"]
  Q1["Queue: before the first box of an idea"] --> Q2{"Open CPU hit with no exemption?"}
  Q2 -->|yes| Q3["Idea blocked: no box starts"]
  Q2 -->|no| Q4["Boxes run"]
  F1["Flow: start and each network stage"] --> F2{"Network on CUDA, no CPU fallback?"}
  F2 -->|no| F3["BLOCKED: INCOMPLETE, exit 3"]
  F2 -->|yes| F4["Stage runs"]
  E1["NOSP_ALLOW_CPU_TRAIN set and not 0"] -.-> E2["Queue exits 2; flow raises SystemExit"]
```

Diagram 13b: the three guards and the environment refusal, as they fire.

### The guards

| Guard | What it scans or checks | When it fires | What it blocks | How a declared CPU path passes | Graph id | Source |
|---|---|---|---|---|---|---|
| Lint (CTest) | scripts: `CPUExecutionProvider`, `InferenceSession`, `torch.set_num_threads`, a torch `.backward()` without `resolve_device`; C++: `Ort::Session`, `SetIntraOpNumThreads`, `#include <onnxruntime...>` | CTest and the lint sweep | the lint fails on a new hit; a baseline row with no matching hit fails too | a `cpu_network_work` entry in the idea's config, or a hit already frozen in `cpu_network_baseline.txt` (the baseline can only shrink) | `GRD_CPU_LINT`, `GRD_CPU_BASELINE`, `GRD_CPU_EXEMPT`, `ART_CPU_BASELINE` | `tests/lint/test_no_cpu_network_work.py` docstring, `scan_idea`, `exemptions`, `covers`, `test_*` |
| Queue guard | the same scanner, run per idea before any of its boxes; `--plan` shows WOULD BLOCK | before each idea starts; at most 10 BLOCKED lines per run | every box of that idea | an exemption that covers each hit; the baseline does not excuse anything here; `--allow-cpu-network IDEA` lets one idea through and is logged as OWNER OVERRIDE | `GRD_CPU_QUEUE`, `DEC_OWNER_CPU_OVERRIDE` | `tools/runq/lanes.py` docstring and `cpu_hits`, `cpu_guard` |
| Flow guard | `refuse_cpu_training_env` (non-empty `NOSP_ALLOW_CPU_TRAIN` other than 0); `cpu_network_guard` (device must be `cuda`, no CPU fallback); `refuse_cpu_inference` (CPU inference) | at flow start, and inside each stage that trains or infers | the flow: BLOCKED, INCOMPLETE, exit 3; the environment check raises SystemExit | not in the code as written: the functions have no exception for a declaration (open point 21) | `GRD_ENV_REFUSAL`, `GRD_FLOW_CPU`, `GRD_FLOW_CPU_INFER` | `playground/149_gpu_resident_visibility/scripts/cpu_network_rule.py` |
| Training device | `resolve_device`: CUDA, or a RuntimeError; CPU only with `NOSP_ALLOW_CPU_TRAIN=1` and then recorded as a fallback | each training call | CPU training outside the unit tests | not possible | `GRD_CUDA` | `playground/_shared/gpu_train.py` `resolve_device` |
| Queue refusal | `NOSP_ALLOW_CPU_TRAIN` set (not empty, not 0) | queue start | the whole queue: exit 2 | not possible | `GRD_ENV_REFUSAL` | `lanes.py` `env_refusal` |

### Notes on the rules

- The rule says "declared and confirmed by the owner" (`PLAYGROUND_RULES.md` section 14). The queue and the lint both read the declaration. The flow guard in 149 does not, so a declared CPU inference still stops at the flow. Owner item 124 (f) records idea 157 as blocked by its own flow until the owner decides on its CPU path; `queue.md` records that path as accepted the same day. Open point 21.
- Patterns that the lint scans and the queue does not: the lint's baseline excuses old hits, the queue does not (open point 22).
- The inference rule at run time is in `PLAYGROUND_RULES.md` section 14; the training rule is at item 123.

---

## 14. How an idea graduates, step by step

A graduate is a full-run PASS that has been checked and copied, unchanged, into `winning_ideas/`. The copy is frozen. Graph ids: `DEC_CLEAN`, `ACT_GRADUATE`, `ACT_CATALOG_GRADUATED`, `ACT_TELL_OWNER`, `ACT_REPORT_OWNER_FIRST`, `GRD_GRADUATE`, `GRD_WINNER_LINT`, plus the G15 nodes.

Sources: `playground/PLAYGROUND_RULES.md` sections 10, 11, 12, 13; `tools/docs/graduate_idea.py` (docstring, `graduate`, `main`, `manifest_lines`, `write_lf`); `tests/lint/test_winning_ideas.py`; `doc/ideas/catalog.json` (`graduated` key: 19 entries); `winning_ideas/` (19 folders); `winning_ideas/125_occlusion_live_cache_rebuilt/GRADUATION.md`; `.ignore/owner_decisions.md` items 116, 122.

```mermaid
flowchart TD
  G1["Full run finishes: verdict.json"] --> G2{"PASS?"}
  G2 -->|no| G3["Audit outcome: DROP, REITERATE or RE-RUN ONLY (part 12)"]
  G2 -->|yes| G4{"Clean? every cost counted, VALID record, integrity not BROKEN, no real arm faster (reported_arms.json)"}
  G4 -->|no| G5["Report to the owner first; owner decides; graduate it records the reason"]
  G4 -->|yes| G6["graduate_idea.py: eligible, not already graduated"]
  G6 --> G7["Copy folder and full-run output; GRADUATION.md; MANIFEST.sha256; GRADUATED.md marker"]
  G7 --> G8["Catalog: graduated path; docs regenerated"]
  G8 --> G9["Owner told afterwards"]
  G9 -.-> G10["Any later work: new variant folder, winner untouched"]
```

### The steps

| Step | What happens | Who | Graph id | Source |
|---|---|---|---|---|
| 1 | The full run ends; `verdict.json` says PASS, FAIL, INCOMPLETE, NOT_IMPLEMENTED or ERROR | flow | `DEC_VERDICT` | `PLAYGROUND_RULES.md` section 3 |
| 2 | The clean-pass check: every cost counted, VALID hardware record, integrity not BROKEN, no real reported arm faster than the gated one (`reported_arms.json`, section 17) | main session | `DEC_CLEAN`, `DEC_CONDITIONAL`, `ACT_ARMS_CHECK`, `DEC_ARMS_FASTER` | `PLAYGROUND_RULES.md` section 11, 17; part 18 |
| 3 | A clean PASS graduates at once; a PASS that is not clean is reported to the owner first. The owner may say "graduate it"; the record then gives the reason the pass was not clean | main session, owner | `ACT_GRADUATE`, `ACT_REPORT_OWNER_FIRST`, `DEC_OWNER_PASS_NOT_CLEAN`, `ACT_GRAD_REASON` | section 11; owner items 122 (i), 159 (c); part 18 |
| 4 | Evidence text written (`--evidence`, required) | main session | `ACT_GRAD_EVIDENCE` | `graduate_idea.py` `main` |
| 5 | The tool checks: full-run PASS, not already graduated, integrity not BROKEN unless `--owner-override`; it refuses otherwise | tool | `DEC_GRAD_ELIGIBLE`, `DEC_INTEGRITY_GRAD`, `ACT_REFUSE_GRAD` | `graduate_idea.py` `graduate` |
| 6 | Folders named with `--skip-output` are not copied; their hashes go to `SKIPPED.sha256` | tool | `DEC_SKIP_OUTPUT`, `ACT_SKIP_OUTPUT_HASH` | `graduate_idea.py` `graduate` |
| 7 | Copy of the idea folder and of the full-run output; `GRADUATION.md`; `MANIFEST.sha256`; `GRADUATED.md` in the source | tool | `ACT_GRADUATE` | `graduate_idea.py` docstring |
| 8 | The catalog's `graduated` field is set; the docs are regenerated | main session | `ACT_CATALOG_GRADUATED`, `ACT_BUILD_DOCS` | section 11; `build_ideas_docs.py` |
| 9 | The owner is told afterwards | main session | `ACT_TELL_OWNER` | owner item 122 (i); memory note on automatic graduation |

### What the tool writes

| File | Content | Source |
|---|---|---|
| `winning_ideas/<idea>/` | byte copy of `playground/<idea>/` (no `__pycache__`, no `.pyc`) | `graduate_idea.py` `graduate`, `ignore` patterns |
| `winning_ideas/_output/<idea>/full/` | byte copy of the full run, minus any `--skip-output` folder | `graduate_idea.py` `graduate` |
| `GRADUATION.md` | graduation date and commit, verdict and its sha256, integrity at copy time, owner override if any, skipped folders, relations, evidence, gate sentence, detail, and the frozen-record note | `graduate_idea.py` `graduate` |
| `MANIFEST.sha256` | sha256 of every copied file, sha256sum format, LF endings | `manifest_lines`, `write_lf` |
| `SKIPPED.sha256` | hashes of skipped files, with playground paths | `graduate_idea.py` `graduate` |
| `playground/<idea>/GRADUATED.md` | marker with the date, commit, verdict and the link to the copy; the source is otherwise untouched | `graduate_idea.py` `graduate` |

### What "frozen" forbids

Nothing under `winning_ideas/` is edited, rebuilt, re-pinned, or re-run, and its recorded output is not changed. Reading and copying from it are allowed (`PLAYGROUND_RULES.md` section 13). The graduated playground folder stays runnable, and a later re-run there does not change the copy (section 11). Any change needs the owner's answer to "Are you sure you want to change winning idea <id>?" with [yes] [no] [create a variant winning idea instead] [other]. No answer is not a yes (section 13).

### Variants

New work on a winner is a new folder that names its parent in the first words of its one-line description (section 12; `ACT_VARIANT_FOLDER`). The lineage graph is rebuilt before the folder is committed. Example: the owner's order of 2026-11-18 asked for a variant of 125 with the anchored onion of 131 (item 122 (a)); it is built as its own folder.

### Size rule

No file over 100 MB goes into a commit. This is recorded as practice after the 2026-11-15 history clean-up, when six run outputs over 100 MB were removed from the unpushed history and are ignored by `.gitignore` (handoff note `11_STATE_AT_STOP.md`). Since 2026-11-19 the commit check refuses a staged file over 20 MB before every commit (part 18); the 100 MB host limit itself has no lint. Graph id `RUL_SIZE_100`. Open point 29.

### Current winners

The 19 folders in `winning_ideas/` are 09, 14, 47, 56, 59, 61, 62, 75, 81, 125, 145, 146, 147, 149, 157, 160, 162, 164 and 165, with names as in the folder listing (19 winners as of 2026-11-19; idea 165 graduated on the owner's decision, 164 likewise, 166 is a measurement and not a winner). The catalog holds 162 ideas, 19 of them graduated; the lint `test_winning_ideas.py` checks that the two lists agree. Ideas 23, 24, 98, 100 and 108 are frozen without being graduated (owner, 2026-11-18). Ideas 155, 159 and 124 and 154 are at rest (2026-11-19), as are 15, 27, 63 and the impostor idea.

---

## 15. System requirements: one checklist

Everything an idea, a run and a commit must satisfy, grouped in the order the work happens. "Enforced by" names the guard that checks the requirement, or the words **manual check** when no code enforces it. Graph ids are in the last column.

```mermaid
flowchart LR
  S1["Idea folder and plan with gate"] --> S2["Pre-check: room, four sources, network stages"]
  S2 --> S3["Gate declared before any run"]
  S3 --> S4["Build: no fake data, pins, tests"]
  S4 --> S5["Queue: CPU guard, pins, quick first, owner approval"]
  S5 --> S6["Run: integrity, every cost in the gate, baseline, holes reported"]
  S6 --> S7["Verdict and records; VALID record"]
  S7 --> S8["Docs, idea graph, todo and queue share one id"]
  S8 --> S9["Commit: title only, no file over 100 MB, never during a timed run"]
```

| # | Requirement | Source (file, section) | Enforced by | Graph id |
|---|---|---|---|---|
| 1 | One folder per idea: `run_all.bat`, `scripts/run_flow.py`, `configs/`, README | `PLAYGROUND_RULES.md` section 1 | manual check; the launcher form is checked by C2 | `RUL_01` |
| 2 | Plan written with the gate before any result; the catalog entry is added when the folder exists | `PLAYGROUND_RULES.md` section 4; `.agents/plan_prompt.md` | manual check | `RUL_04`, `RUL_PLAN` |
| 3 | Pre-check: room to win (under about 2 % means rest); the four failure sources answered in the plan | `PLAYGROUND_RULES.md` section 14; owner item 114 | manual check (the four sources); none for the 2 % in the queue | `RUL_14E`, `RUL_FOUR` |
| 4 | Every network stage listed with rows, device and an estimate before a full run | section 14; owner item 124 | manual check; 149's `precheck.py` does it for 149 only | `RUL_14D` |
| 5 | Gate declared before a run; a gate not declared ends the run INCOMPLETE | sections 4 and 8; 149 `gate.declared` | integrity C4 and the summary stage | `GRD_GATESPEC`, `DEC_GATE_DECLARED` |
| 6 | No fake data: every number measured | section 9 | integrity C1 (BROKEN on a new hit) | `RUL_09`, `GRD_INTEGRITY_C1` |
| 7 | Integrity OK before a verdict; BROKEN ends the flow with ERROR, exit 1 | section 10 | `check_integrity --static` before each flow; C2, C4 | `RUL_10`, `GRD_INTEGRITY_PRE` |
| 8 | Pins: every input and the tool pinned by sha256; empty, stale or missing pins block | `pin_config.py` docstring | queue pins box; flow source and tool stages | `RUL_PINS`, `GRD_PINS` |
| 9 | Tests green: ctest, pytest and the idea's own tests, in the main session | `.agents/parallel_prompt.md` Phase 5 | queue tests box blocks an idea when a test fails; central runs are a manual check | `RQ_TESTS` |
| 10 | Estimate stage: a network stage over about 30 min stops a full run before timing | section 14; 149 config `max_network_stage_minutes` 30 | estimate stage in 149 only | `GRD_ESTIMATE` |
| 11 | Network device rules: training on CUDA only; CPU path declared and confirmed; inference where its answer is used | section 14 | queue guard, lint, flow guard (see part 13) | `RUL_14A`, `RUL_14B`, `RUL_14C`, `GRD_CPU_QUEUE`, `GRD_CPU_LINT` |
| 12 | Every cost of the method inside the gated time | section 14; section 11 (every cost counted) | manual check | `RQ_COSTS` |
| 13 | Strong baseline: declared, and not trivial | section 10 (verdict-is-not-trivial) | integrity C6 gives REVIEW only; no rule text beyond it | `RQ_BASELINE`, `GRD_INTEGRITY_C67` |
| 14 | Holes are reported as numbers and are never a pass or fail criterion | owner item 113 | manual check; the gate uses time only | `RUL_HOLES` |
| 15 | Quick run before any full run, with its audit; one table to the owner before long runs | section 14 (last paragraphs); `.ignore/todo/queue.md` ORDER NOW | queue order runs quick first per idea; the audit and the table are a manual check | `RUL_14F`, `ACT_QUICK_TABLE` |
| 16 | Full runs start only after owner approval; the queue line is the record | `.ignore/todo/queue.md` ORDER NOW step 4 | manual check; `lanes.py` runs any full line in the queue | `DEC_OWNER_FULL_RUN` |
| 17 | A verdict on every run; exit codes carry the decision | sections 2 and 3 | flow writes `verdict.json`; C2, C3 | `RUL_02`, `RUL_03` |
| 18 | Records applied by the main session: six entries, dry run first | `record_verdict.py` docstring | manual check; the tool is idempotent | `ACT_RECORD_APPLY` |
| 19 | Docs and idea graph: card, catalog entry, lineage node, parent in the first words | section 12; `.agents/AGENTS.md` role 9 | `test_ideas_docs`, `test_idea_lineage` | `RUL_12`, `GRD_LINTS_IDEAS` |
| 20 | Todo and queue entries share one id | `queue.md` header; memory note on todo and queue files | `test_queue_todo_ids` and the todo lints | `RUL_TODO`, `GRD_LINTS_TODO` |
| 21 | Commits: title only, no attribution line; agents never run git writes | memory note on commit titles; `.agents/parallel_prompt.md` git ban | manual check | `RQ_COMMIT_TITLE`, `RUL_GIT` |
| 22 | No commit, agent or file change while a timed run is timing | memory note on timing; `.ignore/context/goal_2026-11-17.md` rules line | manual check; the queue does not look for git or agents | `RUL_TIMING_QUIET` |
| 23 | No file over 100 MB in a commit | handoff `11_STATE_AT_STOP.md` (Push line) | manual check; no lint | `RUL_SIZE_100` |
| 24 | Push after each verdict | not found in the files read | not written anywhere in the files read (open point 30) | none |

---

## 16. How the owner and the assistant converse

Working rules for the conversation and for the workers around it. Paraphrased; the source of each rule is given by file, not by quotation. These rules say what to do and why it helps.

Sources: `.agents/AGENTS.md`; `.ignore/owner_decisions.md` (rule items 76, 82, 86, 112, 113, 114, 116, 122 to 124; results are not repeated here); the assistant's standing memory notes (index and listed files, kept outside the repository). Graph ids are the Rule nodes named in the table.

```mermaid
flowchart TD
  R1["Owner request in chat"] --> R2["Todo entry and queue line with one id, in the same turn"]
  R2 --> R3{"Touches a winner?"}
  R3 -->|yes| R4["Multiple choice; no answer is not a yes"]
  R3 -->|no| R5{"Open question?"}
  R5 -->|yes| R6["Multiple choice, recommended option first; no answer = recommended"]
  R5 -->|no| R7["Work: own folder, marks on entries, workers within budget"]
  R6 --> R7
  R7 --> R8{"A timed run is running?"}
  R8 -->|yes| R9["No commits, agents or file changes, except the todo and queue files"]
  R8 -->|no| R10["Short plain reply with simple percentages"]
  R9 --> R10
```

| Rule | Why it helps | Source | Graph id |
|---|---|---|---|
| Short, plain replies: lead with the answer, simple percentages, no ratios or confidence intervals, no fixed report format unless asked | the answer is read fast; detail stays in the files | memory note on plain replies | none (a reply habit) |
| Open questions go as multiple choice, the recommended option first; with no answer, the recommended option is taken | decisions keep moving without a stop | memory note on multiple choice; `PLAYGROUND_RULES.md` section 13 | `RUL_MCQ`, `ACT_ASK_OWNER_MCQ` |
| Exception for winners: no answer is not a yes; only an explicit yes changes a winner | a winner is a frozen record | `PLAYGROUND_RULES.md` section 13; memory note on winners; `AGENTS.md` (Winning Ideas Are Frozen) | `RUL_13`, `DEC_OWNER_WINNER` |
| What the owner says goes into the todo entry and the queue line, with one id, at the same time | nothing said is lost after a restart or a pause | memory note on todo and queue files; `queue.md` header | `RUL_TODO` |
| A task in progress carries the reservation tag; other sessions skip it | two sessions do not edit one entry | memory note on in-progress markers; `parallel_prompt.md` Phase 1 step 4 | `RUL_RESERVE` |
| Side benefits get a star line on the entry and a row in the findings file; they never change a gate or verdict | a gain outside the target stays visible | memory note on side benefits | `RUL_SIDE_BENEFIT` |
| New ideas live in their own folder; other ideas, engine and shared code are called, not edited | a change to shared code stales other verdicts | memory note on isolated ideas; `AGENTS.md` (What Idea Means) | `RUL_ISOLATE` |
| Workers: a round budget, a file list, no builds in shared folders, background shells closed, at most 50 running at once | keeps the machine free for runs and the workspace clean | owner item 124 (d); memory notes on the sub-agent cap, on shells and on builds | `RUL_WORKERS` |
| During a timed run: no commits, no agents, no builds; a silent watcher instead of a Monitor | the hardware record stays VALID | memory note on timing; `goal_2026-11-17.md` rules line | `RUL_TIMING_QUIET` |
| Every background run has a heartbeat, elapsed time and a stall check; the watch is re-armed when it expires | nothing waits silently | memory note on time checks; `lanes.py` Config | `RUL_TIME_CHECKS` |
| 50 min idle after heavy work, earlier when the GPU is below 47 C | throttling spoils timings | memory note on thermal cooldown; `lanes.py` Config | `RUL_THERMAL` |
| A clean PASS graduates at once, unchanged; the owner is told afterwards; a PASS that is not clean is reported first | fewer questions about clear results | owner item 122 (i); `PLAYGROUND_RULES.md` section 11; memory note | `RUL_11`, `ACT_TELL_OWNER` |
| Holes are never a criterion; they are reported as a number | the owner has ruled on it | owner item 113; memory note on holes | `RUL_HOLES` |
| The owner keeps: power plan and driver settings, deploys and logins, changes to winners, gate confirmation | these are the owner's decisions | owner item 122 (g); `PLAYGROUND_RULES.md` section 13; `preflight.py` (read only) | `RUL_OWNER_KEEPS`, `RUL_OWNER_SETTINGS` |
| Results are reported as they are: what was not run or not verified is said | the owner can rely on the report | practice in owner items 120 to 124, which state the record status; no written rule found | none (open point 33) |

---

## 17. Rules of 2026-11-18, evening

The owner answered about thirty multiple-choice questions in one evening (owner_decisions items 138 to 140;
`playground/PLAYGROUND_RULES.md` section 17). What changes in how we work:

1. **Order.** Records and docs first, whenever no run is timing. Then read-only audits and pre-checks. Then builds, only where a
   pre-check shows room. Then quick runs, each audited. Then the full runs in one quiet block. Then a page per new winner.
2. **Graduation.** A clean pass graduates at once. A pass whose only faster arm is a sibling winner also graduates. Any other pass
   that is not clean goes to the inbox.
3. **Frozen.** Everything under `winning_ideas/`, and ideas 23, 24, 98, 100, 108. New work on them is a new variant in a new folder.
4. **Gates.** New ideas born from that evening's answers carry the standard gate. A measurement has no pass or fail.
5. **Tuning.** Separate tuning views; settings frozen before the verdict; target is the whole frame time.
6. **Limits.** 3 hours per full run, stopped at 150 % of the estimate. 50 small workers a day, 20 at once, none during a run.
7. **A commit while a run is timing.** Not done. If the owner orders a commit then, the run is stopped first (only the queue's own
   process tree), the commit and push are made, and the run starts again from the beginning.
8. **Stopping.** Only when every queue item is run, at rest, or waiting for the owner.
9. **Worker budget.** 50 small workers a day is a guide; the owner allowed going over it (2026-11-18). Still none during a run, 20 at once.
10. **Other machines.** The Intel 155U laptop is out (too slow); nothing is planned on it.
11. **A re-run that resumes is not a re-run.** A flow resumes stages that already finished; a queued "re-run" then lasts seconds and re-times nothing, and the queue marks its hardware record valid. To time again, start the flow from its timing stage (`--from timing`) and check that the timing files carry the new time (idea 149, 2026-11-19).
12. **Estimates.** A full run's time estimate comes from a completed run of the same code at full settings where one exists; a quick run's rate is start-up dominated and can be 2 to 10 times off in either direction (ideas 157, 163, 165, 2026-11-19). An estimate must count every timed arm, protocol and seed.
13. **Before a commit.** Check the size of every staged file, not after staging but before the commit; worker scratch folders under `.ignore/audit/scratch_*` are ignored by git. Check the timed-run lock. A text put into a graduation record is checked against the gate summary before the commit.
14. **Other programs.** GitHub Desktop and OneDrive's sync made hardware records invalid three times in one night. The session does not change the owner's programs; it says so in the inbox, and a pass on an invalid record goes to the owner.
15. **The chapters were fact-checked.** On 2026-11-19 ten workers reviewed the ten chapters line by line against the repository (about 2,900 statements checked, about 700 corrections, mostly stale line numbers and counts; about 150 statements could not be verified and are listed per chapter). Reports: `.ignore/audit/chapter_review_NN_2026-11-19.md`. Mermaid blocks were read for syntax, not rendered.
16. **Conditional wins.** A win under a stated condition counts as a win when the condition is written beside it (owner, 2026-11-19). It never replaces a declared gate; a result that passes only on part of the gate's data goes to the owner as a conditional result.

## 18. Rules and tools of 2026-11-19

The owner's answers and the work of 2026-11-19 (owner_decisions items 155 to 167; `playground/PLAYGROUND_RULES.md` section 17, last bullets). Graph ids are given where the graph has them.

1. **Run limits.** A full run starts only when its queue line carries `--estimate-min N`, written by the main session. The run queue refuses a full run with no estimate, or with one over 180 minutes; the idea is blocked. At 150 percent of the estimate the run is stopped and recorded as stopped-on-overrun (exit 124), never as FAIL. The idea's own estimate file is only logged beside the queue figure, with a warning when the two differ by more than a factor of 2. Graph: `DEC_RUN_LIMIT_ESTIMATE`, `GRD_RUN_LIMIT`, `GRD_OVERRUN_STOP`, `ACT_OVERRUN_STOP`, `ART_QUEUE_LINE`. Source: `tools/runq/lanes.py`.
2. **Quick runs have a steady control.** A quick run times about 36 views on one real mesh, held to the same control limits as a full run. It always writes its measured rate and the full-run estimate when its timing stage has finished. A full run refuses to start only when there is no measured rate; the estimate stage of idea 149 then stops with INCOMPLETE. A quick run whose control failed ends INCOMPLETE and the main session decides. Graph: `DEC_QUICK_CONTROL`, `GRD_QUICK_CONTROL`, `ACT_QUICK_RATE`, `DEC_MEASURED_RATE`, `RUL_QUICK_STEADY`.
3. **Commit check.** Before every commit the main session runs `tools/runq/commit_check.py`: no timed run in progress, no staged file over 20 MB, no scratch folder or heavy data type staged, and a title-only message with no Co-Authored-By line. A failed check stops the commit. Graph: `GRD_COMMIT_CHECK`.
4. **Standard run files for new ideas.** A new idea's flow writes `breakdown.json` (where the time went, the gap to the best case, the share of views per path; the failure audit prints it first, and "no headroom" means a possible gain under 2 percent), `guard_report.json` (every guard unit is checked and the stage fails once, at the end) and `reported_arms.json` (every arm timed on the gate's views). The helpers are in `tools/runq`; no shared playground code is used. Graph: `RUL_STD_RUN_FILES`, `ART_BREAKDOWN`, `ART_GUARD_REPORT`, `ART_REPORTED_ARMS`, `GRD_GUARD_REPORT`.
5. **The graduation check decides the faster-arm question from files.** `tools/runq/graduate_if_clean.py` reads `reported_arms.json`: a faster real arm blocks; a faster best case does not; a faster arm that is a graduated sibling of the same family does not block and is named in a NOTE. A gate flag at the top level of a config counts as declared. A missing file gives "cannot tell", which is not clean. Graph: `ACT_ARMS_CHECK`, `DEC_ARMS_FASTER`, `GRD_REPORTED_ARMS`.
6. **Shared code goes through a patch.** A change to `playground/_shared` is prepared as a patch with tests under `.ignore/patches/` and shown to the owner, one change at a time, before it is applied. Adding any file to that folder changes the all-shared hash, which marks every recorded verdict as coming from older code. Helpers go into `tools/runq` where possible. Graph: `RUL_SHARED_PATCH`, `DEC_SHARED_CHANGE`, `DEC_OWNER_SHARED`, `ACT_SHARED_APPLY`.
7. **A conditional win is a win.** (Owner, 2026-11-19: "conditional win is still a wining edge case in my book".) A win under a stated condition counts as a win when the condition is written beside every statement of it. It never replaces a declared gate. A variant that passes only on part of the gate's data (for example one path set) goes to the owner as a conditional result. Graph: `DEC_CONDITIONAL`, `ACT_CONDITIONAL_RESULT`, `RUL_CONDITIONAL_WIN`.
8. **Graduation on the owner's decision.** A PASS that is not clean (a faster sibling that is not a graduated winner, a disturbed load sample, a mark such as UNEARNED) goes to the owner first. If he says "graduate it", the graduation record states why the pass was not clean before the copy is made. The recorded cases are ideas 147, 160, 164 and 165. Graph: `DEC_OWNER_PASS_NOT_CLEAN`, `ACT_GRAD_REASON`, `RUL_GRAD_OWNER`.
9. **A resume is not a re-run; a verdict's code stays as it ran.** To time an idea again, the flow starts from its timing stage and the timing files must carry the new time. Between a full run and the owner's decision on it, the idea's code, config and tool are not edited, not even to fix its estimate stage. Graph: `RUL_RESUME_NOT_RERUN`, `RUL_CODE_AS_RAN`.
10. **Views and load.** On the 9 merged meshes a verdict rests on 108 held-out views per mesh (972 in all); that is the accepted standard, and a new idea declares it in its gate (the default of 256 in `playground/_shared/gate_spec.py` is not used by new gates). The load rule stays strict: one load sample over the limit makes the hardware record invalid. Graph: `RUL_VIEWS_108`, `RUL_LOAD_STRICT`.
11. **Views of the real scene test.** Idea 166 is a shared harness. It measures the baselines of a real scene at three sizes (about 1, 4 and 16 million triangles; copies are instances with shared geometry; the gate's camera is a walk-through mix) and names the strongest baseline at each size. Then one variant per winner group is judged against it, in the order caches, stored tables, shadow tables, build-time winners. The 3-hour limit stays. Graph: `RUN_SCENE_HARNESS`, `RUL_SCENE_TEST`.
12. **Facts as of 2026-11-19.** Nineteen winners are in `winning_ideas/` (09, 14, 47, 56, 59, 61, 62, 75, 81, 125, 145, 146, 147, 149, 157, 160, 162, 164, 165). Frozen without graduation: 23, 24, 98, 100 and 108. At rest since 2026-11-19: 155, 159, the level-of-detail line (124 and 154 with 159), 15, 27, 63 and the impostor idea. The catalog holds 162 ideas, 19 graduated. The run-queue tools have 246 tests, registered in the test set as `runq_tools_tests` in `CMakeLists.txt`; the lint folder has 111 tests (figures from the main session's closing checks).

## Open points

Where the files disagree, are silent, or only the instructions say so. Nothing here was resolved by guessing.

1. **SETTLED 2026-11-19 in part: the arms question is read from `reported_arms.json` (part 18, item 5); the `unearned` field is only the fallback without that file.** **Automatic graduation is coded but cannot yet say "clean" (updated 2026-11-19).** `tools/runq/graduate_if_clean.py` exists and `lanes.py` runs it after every full run (it applies a graduation only with `--auto-graduate`). Its "no faster reported arm" check reads a verdict field `unearned` that no flow writes, so it answered "cannot tell" in every check logged; all graduations of 2026-11-18 and 2026-11-19 were checked by hand by the main session. Fixing it cleanly needs the shared pipeline to write that field: with the owner. Earlier text follows. **Automatic graduation is not coded.** Rule 11 and owner item 122 (i) say a clean PASS graduates at once. `tools/runq/lanes.py` never graduates. `tools/docs/graduate_idea.py` checks only a full PASS and integrity not BROKEN; it does not check the clean criteria. The main session applies the rule by hand.
2. **Quick audits are not all automatic.** `lanes.py` runs the failure audit on a quick run only when that run blocks the idea. The owner's order (audit every quick run, one table) is main-session work (`queue.md` ORDER NOW).
3. **"All quick runs first" cannot be written in one queue file.** `parse_queue` refuses an idea listed twice, and `run()` runs quick then full per idea in file order. The order probably needs two queue files. This was read from the code, not run.
4. **SETTLED 2026-11-19 in part: `failure_audit.py` reads "no headroom" from a possible gain under 2 percent (owner item 155; breakdown standard, part 18 item 4); the 3 percent flag for small headroom stays.** **Two room thresholds.** Rule 14 says "under about 2 percent" means rest. `failure_audit_flow.md` section 1 and `failure_audit.py` flag "small headroom (oracle gain under 3 percent)". No code found applies the 2 percent at queue time.
5. **"BLOCKED" has three meanings.** It is a queue block in `lanes.py`; it is an INCOMPLETE message in `cpu_network_rule.py` and `early_guards.py` (the verdict is INCOMPLETE, exit 3); and it is one of the words that trigger an agent audit in `failure_audit.py`. Rule 14 says a flow "ends BLOCKED", but the verdict list in Rule 3 has no BLOCKED value. `failure_breakdown.py` also expects a BLOCKED summary.
6. **The four failure sources are a manual check.** Owner item 114 says no learned idea gets a full run until they are answered in the plan. No code found enforces this.
7. **The network-stage pre-check is per idea.** Rule 14 and item 124 ask for a pre-check of every network stage, with rows, device and an estimate, before any full run. `149/scripts/precheck.py` does this for idea 149. No generic checker was found in the files read.
8. **The 30-minute limit is in one config.** It is `max_network_stage_minutes` in idea 149's config. Rule 14 states the limit generally; the files read do not show shared stages applying it.
9. **SETTLED 2026-11-19 in part: the queue refuses a full run without `--estimate-min` and over 180 minutes (part 18, item 1); the approval itself is still the queue line.** **Full-run approval is not checked by code.** `lanes.py` runs any queued full line. The approval exists only as the queue line written by the main session after the owner's answer.
10. **The owner's CPU-path confirmation is not checked by code.** The queue accepts any `cpu_network_work` exemption that covers the hit. The owner's confirmation (Rule 14) is not recorded in a field the code reads.
11. **No rule says what a missing gate answer means.** The gate stays PROPOSED, so a run ends INCOMPLETE (149). That follows from `gate.declared` but no written rule states it.
12. **Two timed-name lists.** `lanes.py` `TIMED_WORDS` (draw, tim, score, summary, render, gpu, bench, pick) and `pipeline.py` `DEFAULT_TIMED_NAMES` (draw, time, timing, live, measure, pick, lights) serve different purposes and are not reconciled.
13. **Cooldown schedule differs from the user's memory note.** The memory index entry `thermal-cooldown` says 50 minutes idle after each about 2 hours of heavy work. `lanes.py` cools before every lane A window (first cooldown on by default, 50 minutes at most, below 47 C). The code is the schedule that runs. The memory file itself was not opened.
14. **C5 and graduated copies.** Owner item 116 records that two winners were graduated with an owner override because their model-scored gates had no recorded predictions (`verdict-is-legitimate`). Newer variants are asked to record `model_sha256`.
15. **Handoff tables are outside the repository.** `record_verdict.py` writes `02_VERDICTS.md` and `11_STATE_AT_STOP.md` to a folder under the user's `.claude` directory. That folder may not exist on another machine.
16. **Actor list.** The brief named five actors. The graph adds `Flow` (the launcher and pipeline), because stages run inside `run_all.bat`, not in the queue.
17. **Quick skip by hash.** A quick run is skipped when the code hash matches the last quick run. A skipped quick run therefore reuses an older record. Rule 14 asks that each quick run be run and audited; the skip is not mentioned there.
18. **Not verified in the first pass.** The first pass wrote parts 1 to 10 without the sources of parts 11 to 16. Those sources were read later the same day, except: `playground/_shared/gate_spec.py`; `scripts/precheck.py` and `visibility_core.py` of idea 149; the `ml-inference-speed` skill; the body of `tools/runq/record_verdict.py` beyond its docstring; the bodies of the lint tests beyond their docstrings and test names. The graph was not run, and no command ran beyond reads and the JSON checks.

19. **Load limit: FIXED 2026-11-19 (help text now says 8 %).** Earlier text: **Load limit: the code default and the help text disagree.** `tools/bench/preflight.py` sets `DEFAULT_MAX_CPU_LOAD = 8.0`; its `--max-cpu-load` help text and its P4 docstring say 15 % (provisional). The registry gives 15 for the Intel 155U row and 8 for the AMD 5900HS row. Owner item 120 uses 8 %.
20. **Cooldown poll.** The memory note on the thermal cooldown says the launcher reads the temperature when the cooldown starts and then every 10 minutes. `lanes.py` reads every 60 s (`Config.poll_s` 60). The code is the schedule that runs. The note's "50 min after each 2 h of heavy work" is open point 13.
21. **A declared CPU path does not pass the flow guard.** Section 14 accepts a declared CPU path once the owner confirms it. In `playground/149_gpu_resident_visibility/scripts/cpu_network_rule.py`, `refuse_cpu_inference()` has no exception for a declaration, and `cpu_network_guard()` requires `cuda` with no fallback. The queue and the lint do accept a declaration.
22. **The lint baseline and the queue guard differ on purpose.** The lint lets frozen baseline hits pass. The queue guard blocks every hit without an exemption and never reads the baseline; its docstring says so. A passing CTest run therefore does not mean the queue will run the idea.
23. **PARTLY SETTLED 2026-11-19: the commit check refuses a commit while a timed run is live (part 18, item 3). Git processes and agent sessions are still not checked by code.** **No code guard for git or agents during a timed run.** `lanes.py` has no check for git processes or agent sessions; the quiet watcher reads GPU load only. The rule is a manual check (memory note on timing; `.ignore/context/goal_2026-11-17.md` rules line).
24. **The audit pause has no time limit.** `lanes.py` `audit_gate` waits while `AUDIT_PENDING.json` exists and logs every 600 s. If the file is not removed, lane A waits.
25. **The quick-run audit before a full run is not enforced.** Section 14 requires it. The queue runs the quick line, then the full line, per idea in file order, and audits a quick run automatically only when it blocks the idea. The audit of the other quick runs and the table are main-session work with no check.
26. **Scope of the conformity audit.** `.agents/parallel_prompt.md` Phase 4 says the auditor inspects all modified and newly created files. The graph's activity note says it is for production engine code, and that idea code was checked by the main session in the 2026-11-18 wave. The scope needs one answer.
27. **An INVALID record stops nothing.** Section 11 says an INVALID record cannot be a clean PASS. But `run_measured.py` in record-only mode (the playground default) returns the command's exit code, and `run_measured.bat` enforces only when `NOSP_MEASURED_ENFORCE=1` is set. Nothing in the queue reads the record's status.
28. **The flow thermal guard is off in an ordinary run.** It runs only with `NOSP_THERMAL_GUARD=1` (`thermal.py` `enabled()`). The queue adds `--thermal-guard` only through `--measured-args`, which is empty by default. The cooldown before a window is then the only heat control.
29. **PARTLY SETTLED 2026-11-19: the commit check refuses a staged file over 20 MB (`tools/runq/commit_check.py`). The 100 MB host limit still has no check.** **The 100 MB rule is practice without a check.** The 2026-11-15 handoff records the clean-up. No written rule, lint or guard was found in the files read.
30. **SETTLED 2026-11-19: `PLAYGROUND_RULES.md` section 15 states "commit and push after each recorded verdict and after each merged build wave".** **"Push after each verdict" was not found.** Pushes appear in older owner items and in the 2026-11-15 handoff, but no file read states a rule to push after each verdict.
31. **SETTLED 2026-11-19: `PLAYGROUND_RULES.md` section 15 ("Stop means stop") states it.** **The "owner says stop" rule was not found.** No file read says that a stop ends all work and that the owner's question is answered first. It is not in the rules, the owner items or the memory notes read.
32. **SETTLED 2026-11-19: `PLAYGROUND_RULES.md` section 15 ("Strong baseline") states it; the integrity check C6 still gives REVIEW only.** **"Strong baseline" has no rule text.** The only written check is integrity C6, which gives REVIEW, never BROKEN.
33. **"Report results faithfully" has no written rule.** Owner items 120 to 124 state the record status. No file read sets a rule about reporting what was not run.
34. **SETTLED 2026-11-19: `PLAYGROUND_RULES.md` section 15 lists the power plan, GPU clocks and driver settings among the owner's own.** **Ownership of the power plan and driver settings is not written.** The code reads and records them (`preflight.py`). No file read says the owner changes them. Only the read-only behaviour is verifiable.
35. **Two winners carry BROKEN integrity.** Ideas 125 and 145 were graduated with an owner override (item 116). Section 11 says a clean PASS needs integrity not BROKEN, and the tool accepts the override. Each `GRADUATION.md` records the mark.
36. **The overrun stop was tested on a test process only.** The run-limit code (`tools/runq/lanes.py`, `overrun_due`, `taskkill /T /F` of the box's own tree) was exercised on a test process. No full run has yet been stopped at 150 percent in the real queue. Not verified on a timed run.
37. **Scene harness: the pyramid arm's object count.** In idea 166 the depth-pyramid arm reports the same "objects drawn" count as the per-object frustum arm at every scene size (10, 40 and 160 objects). Either whole-object occlusion almost never triggers in this layout, or the column reports the frustum-kept count and not what the GPU drew. NOT VERIFIED which. The pyramid arm also reads back to the CPU (item 165), and the summary gives no table per path set (walk-through, slow, fast, in place). Both to check before the arm is called useless or a winner is judged in the scene.
38. **Scene harness: the estimate.** The main session wrote 100 minutes for idea 166; the run took 13 minutes, and the flow's own projection (9.8 minutes) was right. The main session's scaling assumed run time grows with the triangles, which is wrong here (item 167 (b)). A scaling rule for scene tests is not written.
39. **guard_report.json has no reader yet.** `tools/runq/guard_report.py` writes it. No file read in `tools/runq` reads it: `failure_audit.py` reads `breakdown.json`, and `graduate_if_clean.py` reads `reported_arms.json`. The brief for the standard files named the failure audit and the graduation check as its readers; the code does not do that yet.
40. **Two estimates for a full run.** The queue line's `--estimate-min` decides the run limits (`lanes.py`). The flow's own estimate stage (idea 149, `run_flow.py`) refuses without a completed quick run and scales its time from `quick_rates.json`. The two are separate checks; their agreement is not verified in any run.
41. **Standard files only for new ideas.** `breakdown.json`, `guard_report.json` and `reported_arms.json` are required for new ideas (section 17, part 18 item 4). Winners and frozen ideas do not get them, and no existing verdict is re-run to add them.
42. **The 108-view standard is not checked by code.** The accepted standard is written in section 17 and in `RUL_VIEWS_108`; `gate_spec.py` still defaults to 256. Whether a new gate declares 108 is a matter of its config, not of a check.
43. **Run-queue test counts differ by source.** Item 155 says 140 run-queue tests, item 157 says 175, and the figure used in part 18 (246) comes from the main session's closing checks. The three counts were taken on different days; the tests were not counted in writing this part.
44. **Conditional wins have no written record format.** Section 17 and part 18 item 7 say the condition is written beside every statement of the win. No file or lint checks that it is there.
45. **Diagrams read for syntax, not rendered.** The Mermaid blocks of this document, including the new ones of 4a to 4c and the guards map, were checked by reading brackets and quotes; they were not rendered (owner items 156 (a) and the chapter review).
