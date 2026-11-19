# Chapter 5: What passes and what fails (gates, verdicts and what counts)

This chapter explains how one finished idea run becomes a verdict, what the verdict words mean, which conditions
decide them, which checks can still take a verdict away after it is written, and what each outcome leads to.
Every statement comes from a file in the repository. Where a rule exists only on paper, the text says so and the
point is repeated under "Open points" at the end.

Short glossary for this chapter:

| Term | Meaning in this chapter |
|---|---|
| Gate | The condition a full run must meet to PASS. Written as a sentence (`Pipeline(gate=...)`) and as a `GateSpec` in code. |
| Verdict | The word in `verdict.json` (PASS, FAIL, INCOMPLETE, NOT_IMPLEMENTED, ERROR). |
| Clean PASS | A PASS that meets every condition of PLAYGROUND_RULES section 11 (defined in rule R18 below). |
| Integrity mark | The result of `playground/_shared/integrity.py` for one idea: OK, REVIEW, BROKEN or N/A per check. |
| Hardware record | `hardware_run.md` next to `verdict.json`: VALID, INVALID or a preflight failure. |
| Unearned | A PASS whose flow also reports an arm at least as fast as the gated arm (the flow writes an UNEARNED mark). |
| PASS by the rule | A PASS that meets the gate as written, but where the reading shows the win is not real (see section 5.4). |
| Room | The most a perfect choice could gain, in %, measured before a run (pre-check). |

---

## 1. Purpose

A run is only useful when its result can be trusted and acted on. This part of the workflow turns the numbers
of one run into one verdict word and one exit code, checks that the verdict was produced by the code that is
on disk now, and sends the result to the next step: graduation, a pause for review, a drop, or a new variant.
The gate is fixed before the run. The decision is made only by shared code. A second, separate checker reads
the verdict afterwards and can mark it as untrusted. The owner can override a mark only through a recorded
decision.

---

## 2. The map

### 2.1 Inside one run: from the launcher to `verdict.json`

```mermaid
flowchart TD
  A["run_all.bat of the idea"] --> B["check_integrity.bat --static --write-verdict"]
  B -->|"BROKEN (C1, C2 or C4)"| E1["verdict.json = ERROR, exit 1; the flow never starts"]
  B -->|"OK or REVIEW"| C["scripts/run_flow.py: Pipeline.main"]
  C --> D["Pipeline.run: stages in order"]
  D --> S["Each stage: resumed or run; outputs into state.json"]
  S --> X{"Stage raises or returns?"}
  X -->|"GateFailed (rule 4 pre-check)"| F1["FAIL, exit 4, detail starts stopped early"]
  X -->|"Incomplete (guard, missing input, not implemented)"| I1["INCOMPLETE, exit 3, detail as written"]
  X -->|"StepFailed (a command exits non-zero)"| E2["ERROR, exit 1, detail FLOW FAILED"]
  X -->|"Returns normally"| Q{"Any stage returned _decision?"}
  Q -->|"no"| E3["ERROR, exit 1: no stage decided a verdict"]
  Q -->|"yes, last one wins"| G["decide_gate(GateSpec.evaluate(rows))"]
  G -->|"PASS"| P["PASS, exit 0"]
  G -->|"FAIL"| F2["FAIL, exit 4"]
  F1 --> W["flow_common.write_verdict: verdict.json with provenance"]
  I1 --> W
  E2 --> W
  E3 --> W
  P --> W
  F2 --> W
  W --> R["run_all.bat returns the same exit code"]
```

Source: `playground/_shared/pipeline.py` (`Pipeline.run`, `Context.decide`, `Context.decide_gate`, `_verdict`),
`playground/_shared/flow_common.py` (`write_verdict`, `VERDICT_EXIT`), `playground/145_table_vs_live_occlusion/run_all.bat`.

### 2.2 After the verdict: records, measurement, audit and the integrity mark

```mermaid
flowchart TD
  V["verdict.json, state.json, provenance"] --> HW["hardware_run.md: VALID, INVALID or PREFLIGHT FAIL"]
  V --> SUM["Gate summary and report (gate_summary.md)"]
  V --> REC["record_verdict.py --dry-run: draft of six bookkeeping entries"]
  V --> FA["failure_audit.py: time split, flags, first guess"]
  FA --> NA{"needs_agent_audit?"}
  NA -->|"no"| CONT["Queue continues"]
  NA -->|"yes"| PAUSE["AUDIT_PENDING.json: lane A waits"]
  PAUSE --> AGENT["Read-only agent audit (not in the queue)"]
  AGENT --> DEL["Main session records cause and decision, deletes the pending file"]
  DEL --> CONT
  V --> INT["Full integrity check: C5, C6, C7 (compare_all.py or manual)"]
  INT --> MARK{"Integrity mark"}
  MARK -->|"OK or REVIEW"| TRUST["Verdict trusted; REVIEW printed only"]
  MARK -->|"BROKEN"| UNT["compare_all shows UNTRUSTED (PASS) or UNTRUSTED (FAIL)"]
```

Source: `tools/runq/lanes.py` (`audit_gate`, `record`, `after`), `tools/runq/failure_audit.py` (`audit`, `write_audit`),
`tools/runq/record_verdict.py`, `playground/_shared/compare_all.py` (`verdict_row`), `playground/_shared/integrity.py`.

**Failure breakdown (`breakdown.json`, owner order 2026-11-15).** Every new idea writes one `breakdown.json` in its run folder through `tools/runq/breakdown.py` (`write_breakdown`): the time budget by category (decision / inference, feature building, search, traversal, draw, fallback, scoring), the gap to the oracle and to the baseline, and the share of views per path. `failure_audit.py` prints its table first and reads a possible gain against the baseline under 2 % as no headroom (a large possible gain that the method fails to realise is not "no headroom"). A run without the file gets one line saying so. Older ideas get the file before their re-run. The helper is standalone; nothing in `playground/_shared/` changed.

### 2.3 Outcome routing: from "run ended" to graduated, at rest, dropped or a variant

```mermaid
flowchart TD
  A["Run ended with a verdict"] --> B{"Verdict word"}
  B -->|"PASS"| C{"Clean? (R18: costs counted, VALID record, integrity not BROKEN, no reported arm faster; sibling winner allowed, section 17)"}
  C -->|"yes"| D["Clean PASS: graduate at once (graduate_if_clean.py --apply); owner told afterwards"]
  C -->|"no"| E["PASS not clean: report to the owner first"]
  E --> F{"Owner decides"}
  F -->|"keep as a record"| G1["Recorded PASS, not graduated"]
  F -->|"graduate with a recorded override"| D
  F -->|"variant instead"| V1["New variant folder"]
  B -->|"FAIL"| H["Failure audit, then read-only agent audit"]
  H --> I{"Agent decision"}
  I -->|"DROP"| J["Dropped: one-line reason in catalog and todo"]
  I -->|"REITERATE"| V1
  I -->|"RE-RUN ONLY"| K["Owner decides the one re-run"]
  B -->|"INCOMPLETE or BLOCKED"| L["Read the named reason; failure audit"]
  L --> M["Fix the named cause, then quick run, then full run"]
  M --> A
  B -->|"ERROR"| N["Read the crash or the integrity reason; fix; re-run"]
  N --> A
  P["Pre-check before any full run"] --> Q{"Room to win under about 2 %?"}
  Q -->|"yes"| R["At rest: not queued, not run"]
  Q -->|"no"| S["Queued: quick run first"]
  S --> A
  V1 --> P
  D --> T["Frozen copy under winning_ideas; changes only by owner yes (R21)"]
```

The "no reported arm faster" part of the clean check reads one standard file, `reported_arms.json`, in the run folder (`full/`). The idea's own flow writes it, or the main session writes it for a run it audited by hand, with `tools/runq/reported_arms.py`. The file names the gated arm and lists each reported arm with its cost ratio against the gated arm (one number, or one per size tier), whether it is a method that could be deployed (an oracle or a best-case label source never blocks), and the winner it belongs to, if any. `graduate_if_clean.py` reads the file: a deployable arm faster than the gated one blocks the graduation, unless its winner is a graduated idea, which is then printed as a note. An invalid file is a failure. Without the file, the checker falls back to the verdict's `unearned` field; with neither, it answers "cannot tell", which is not clean.

Source: `playground/PLAYGROUND_RULES.md` sections 11, 13, 14, 16 and 17; `tools/runq/graduate_if_clean.py`; `.ignore/implementation/failure_audit_flow.md`;
`tools/docs/graduate_idea.py`; `.ignore/owner_decisions.md` items 76, 97, 112, 116, 117, 122.

### 2.4 Anatomy of the gate decision (`GateSpec.evaluate`)

```mermaid
flowchart TD
  R0["Rows: one dict per unit, with a unit name"] --> N1{"Rows at least expected (default min_units)?"}
  N1 -->|"no"| F1["FAIL: only N of M rows measured; an incomplete gate cannot pass"]
  N1 -->|"yes"| N2{"Every required unit measured?"}
  N2 -->|"no"| F2["FAIL: required unit(s) not measured"]
  N2 -->|"yes"| U["Per row: all criteria hold? (missing or NaN fails)"]
  U --> Q{"Quantifier over the non-required rows"}
  Q -->|"every: all pass"| QE["q_ok = passed equals rows"]
  Q -->|"any: at least one"| QA["q_ok = at least 1 passes"]
  Q -->|"at_least N"| QL["q_ok = at least N pass"]
  QE --> RQ{"q_ok and no required unit failed?"}
  QA --> RQ
  QL --> RQ
  RQ -->|"yes"| PASS["PASS: detail states the quantifier, criteria and passed/total"]
  RQ -->|"no"| FAIL["FAIL: same detail; failing units listed"]
```

Source: `playground/_shared/gate_spec.py` (`GateSpec.evaluate`, `Criterion.holds`, `GateSpec.unit_passes`).

---

## 3. Step by step: how a verdict is made

Times are the ones the files record. Where a step has no recorded time, the text says so.

### Step 1. The gate is declared before any result

- Who: the idea's author (main session or worker) writes the gate, and the owner fixes it when the idea depends on
  an owner choice.
- Where: the free-text gate in `scripts/run_flow.py` (`Pipeline(gate=...)`), the `GateSpec` next to it
  (`gate_spec=GateSpec(...)`), and the idea's `README.md` and plan file (`.ignore/implementation/plan_*.md`, section 2).
- Input: the owner's goal, and the plan.
- Output: a fixed gate sentence and a `GateSpec`. A gate that changes after results exist breaks rule R4.
- What can go wrong: the sentence and the spec disagree (C4 BROKEN, section 4.4), the gate is only PROPOSED
  (see step 1 notes below).
- Time: not recorded in files.

PROPOSED or DECLARED. Two states appear in the files:

| State | Where it is written | What the flow does |
|---|---|---|
| DECLARED (idea 149, since 2026-11-18) | `playground/149_gpu_resident_visibility/configs/gpu_resident_visibility.json`, `gate.status` = `"DECLARED"`, `gate.declared` = `true`, `declared_by` = owner | The summary stage decides only when `gate.declared` is true (`playground/149_gpu_resident_visibility/scripts/run_flow.py` line 620). While it is false, the summary raises `Incomplete("the gate is not declared in configs (gate.declared) ...")` (lines 692-693). The gate text was PROPOSED in the chapter's first reading; the config is now DECLARED. |
| PROPOSED (text only) | `playground/131_onion_anchor_gating/configs/onion_anchor.json`, key `declared` starts with "PROPOSED ... the owner confirms before any run" | No flow reads the text. The graduation check reads only a `gate` object or a `gate_status` field, so it does not see this text either. The owner must confirm by hand before a run. |
| DECLARED | `playground/_output/124_occlusion_visible_part_lod/full/verdict.json`, `detail`: "Gate DECLARED 2026-11-14 by the owner" | The text is copied into the verdict and the gate summary. No code reads the word. |
| DECLARED by the main session | `playground/_output/145_table_vs_live_occlusion/full/verdict.json`, `detail`: "Gate declared 2026-11-17 by the main session from the owner's goal ... before any run" | Same as above. The owner did not declare this gate personally in the verdict text. |

Rule 4 and the owner's rule on gates are in `playground/PLAYGROUND_RULES.md` section 4. Who may declare is not written in
the rules file. This is open point O3.

### Step 2. The run starts with the pre-run integrity check (static set)

- Command: `playground/<idea>/run_all.bat [--quick]`. The first lines of the launcher call
  `..\check_integrity.bat "%~dp0." --static --write-verdict [--quick]`
  (`playground/145_table_vs_live_occlusion/run_all.bat`).
- Checker: `playground/_shared/integrity.py`, static set `STATIC = ("no-fake-data", "launcher", "verdict-matches-gate")`
  (C1, C2 and C4 only).
- Output: when any check is BROKEN, `--write-verdict` moves an older `verdict.json` to
  `verdict.superseded-<UTC stamp>.json` and writes `verdict.json` with verdict `ERROR`, exit 1, and detail
  `integrity BROKEN: <check>: <reason>` (`_write_error_verdict`).
- Launcher exit: `if errorlevel 1 exit /b 1`, so the flow never starts.
- Time: the static set must finish in under 30 s (docstring of `tests/lint/test_playground_integrity.py`, check P1).
- What can go wrong: a BROKEN idea never reaches its gate. A BROKEN check of the full set (C5, C6, C7) is not run here;
  it runs later (step 9).

### Step 3. The flow runs its stages

- Engine: `playground/_shared/pipeline.py`, `Pipeline.run`.
- Each stage is `Stage(name, fn)`; it writes into `_output/<idea>/<mode>/NN_<stage>/` and returns a dict.
- Resume: a stage whose record has the same code (`code_sha256`, flow plus every shared module) or the same
  scoped code (`resume_sha256`, flow plus the shared modules the flow imports) is skipped. A binary rebuilt since
  the record was written forces a re-run (`fc.stale_binaries`). Rule R8 in section 6 explains why.
- Timed stages: the stages named `draw`, `time`, `timing`, `live`, `measure`, `pick` or `lights`, unless the flow
  declares `TIMED_STAGES` (`DEFAULT_TIMED_NAMES` in `pipeline.py`).
- Time: a full run can take hours. Owner rule (section 16 and 17): a full run starts only when its estimate is 3 hours or less, and it is stopped at 150 % of its estimate. A queued re-run that only resumes finished stages re-times nothing: start from the timing stage and check the timing files' dates. Examples from the files: idea 145 finished in 5540 s; idea 122 in 10990 s; idea 124
  spent 9929.7 s in training and 5681.7 s in timed work (`failure_audit.md` tables).

### Step 4. The early guards decide whether the timed work starts

Guards are cheap checks that run on data that already exists. They sit between the untimed and the timed stages.

| Guard | Where | Result when it trips |
|---|---|---|
| Pre-check that the idea has something to learn (rule 4) | e.g. `playground/_shared/family_root.py` `G1_MIN_HEADROOM_PCT = 1.0` and its `reaudit` stage | `GateFailed` -> FAIL, exit 4, detail `stopped early: ...` |
| Network must decide something (degenerate guard) | e.g. `playground/124_occlusion_visible_part_lod/scripts/part_lod_core.py` `network_problems` (share 0.9) and `playground/_shared/early_guards.py` `degenerate_reason` | `Incomplete("BLOCKED: ...")` -> INCOMPLETE, exit 3, before timing |
| Early guards in idea 100 | `playground/100_occlusion_node_pruning/scripts/run_flow.py` line 559 | `Incomplete("BLOCKED (early guards, before any GPU timing): ...")` |
| Missing or unpinned input | e.g. idea 100 line 193, 291, 293 | `Incomplete("not pinned yet ...")` or `Incomplete("... is not built ...")` |
| Tier short of meshes (full mode) | `playground/145_table_vs_live_occlusion/scripts/run_flow.py` line 351-353 | `Incomplete("BLOCKED: tiers short of meshes ...")` at score stage |
| GPU not the required card | `playground/145_table_vs_live_occlusion/scripts/run_flow.py` line 254-256 (`G.renderer_problem`) | `Incomplete("... the GPU must be the RTX 3080")` |
| CPU network work in a new idea | `playground/149_gpu_resident_visibility/scripts/cpu_network_rule.py` (`cpu_network_guard`, `refuse_cpu_inference`) | `Incomplete("BLOCKED: ...")`, exit 3 |

### Step 5. The gate is decided once

- Only one stage may return the decision. The engine uses the last stage output that has `_decision`
  (`pipeline.py`, `decision = outputs.get("_decision", decision)`). Rule R11 says one stage decides; this is not
  checked by code (open point O7).
- The decision comes from `GateSpec.evaluate(rows)` and `ctx.decide_gate(result, report=..., note=...)`
  (`playground/_shared/gate_spec.py`, `playground/_shared/pipeline.py` `Context.decide_gate`).
- The detail text is the result's detail, plus an optional note.
- A stage that calls `ctx.decide(...)` directly is rejected by C4 (section 4.4).

### Step 6. The verdict file is written with provenance

- `flow_common.write_verdict` writes `verdict.json` with these keys: `idea`, `verdict`, `exit_code`, `gate`, `passed`,
  `total`, `key_metrics`, `mode`, `dataset`, `report`, `detail`, `finished_utc`, and `provenance`
  (`playground/_shared/flow_common.py`, lines 50-74).
- `provenance` (`pipeline.py`, `_provenance`) holds: `thermal` (only with the guard on), `flow_sha256`,
  `shared_sha256`, `imported_sha256`, `shared_scoped_sha256`, `shared_modules`, `git_commit`, `git_dirty`,
  `hardware`, `binaries` (every `.exe` the run launched, with sha256, plus datasets), `stages` (ran or resumed),
  `gate_spec` (from `describe_gate`), `units` (`views`, `seeds`), `predictions` (`prediction_provenance`).
- `exit_code` always equals the code of the verdict (`VERDICT_EXIT`).
- With `--only STAGE`, `verdict.json` is not written. The exit code is 0, except 1 when that stage ended `ERROR`
  (`pipeline.py`, `_verdict`).

### Step 7. The hardware record is written beside the verdict (playground runs)

- Launcher: `playground/run_measured.bat <idea> [args]` calls `tools/bench/run_measured.py --playground`.
- Default: record-only. The run's exit code is returned unchanged even when the hardware record is INVALID
  (`run_measured.py` docstring, and `playground/run_measured.bat` comment: "Default is record-only").
- Enforced only with `NOSP_MEASURED_ENFORCE=1` (exit 6 for INVALID, exit 4 for a preflight failure).
- Output: `hardware_run.md` and `hardware_run.json` in `_output/<idea>/<mode>/`, plus markers `.PREFLIGHT_FAILED`,
  `.LOAD_INVALID`, `.LAUNCH_FAILED` when they apply.
- The first line says `# Measured run: VALID` or `# Measured run: INVALID: measured under foreign load` (with
  `; PREFLIGHT FAIL (...), ran anyway` when the preflight failed).

### Step 8. The records are drafted and the failure audit runs

- `tools/runq/lanes.py` runs `record_verdict.py <idea> --dry-run` after each full run. The draft is kept under the
  queue's `records` folder. The main session applies it without `--dry-run` (`lanes.py` `record`).
- `tools/runq/failure_audit.py` writes `failure_audit.md` and `failure_audit.json` (`audit`, `write_audit`).
- `lanes.py` `audit_gate` pauses lane A when `needs_agent_audit` is true and `audit_pause` is on (default on,
  `--no-audit-pause` turns it off). The pause ends when the main session deletes `tools/runq/state/AUDIT_PENDING.json`.

### Step 9. The integrity mark is computed (full set)

- Full set: all seven checks (`CHECKS`, `integrity.py`). Run by `playground/check_integrity.bat` (no flags),
  by `compare_all.py`, or by hand.
- Compare: `playground/_shared/compare_all.py` shows `UNTRUSTED (PASS)` or `UNTRUSTED (FAIL)` for an idea whose
  integrity is BROKEN, and exits 1 while any idea is BROKEN. REVIEW is printed and changes nothing.
- Graduation: `tools/docs/graduate_idea.py` refuses a verdict that is not a full PASS, and a BROKEN integrity mark unless an owner override is given (section 4.5).

### Step 10. Outcome

- The next step depends on the verdict word and the reading (section 5.9, diagram 2.3).
- The owner is told about a PASS that is not clean before anything is graduated (rule R19).

---

## 4. Reference tables

### 4.1 Verdict words and exit codes

| Verdict (verdict.json) | Exit code | Where it is set | Meaning |
|---|---:|---|---|
| PASS | 0 | `flow_common.VERDICT_EXIT["PASS"]`; `ctx.decide_gate` result | The gate was met. Exit 0 means PASS only (`PLAYGROUND_RULES.md` section 2). |
| FAIL | 4 | `VERDICT_EXIT["FAIL"]`; a `GateFailed` raised by a pre-check (`pipeline.py` line 515-517) | The gate was decided and not met, or a pre-check ended the flow (`detail` starts `stopped early:`). |
| INCOMPLETE | 3 | `VERDICT_EXIT["INCOMPLETE"]`; an `Incomplete` raised by a stage (`pipeline.py` line 518-519) | No gate decision. Missing input, guard, not pinned, not built, tiers short, GPU not the required card, or BLOCKED text. |
| NOT_IMPLEMENTED | 3 | `VERDICT_EXIT["NOT_IMPLEMENTED"]`; `playground/_shared/stub_verdict.py` | The idea has no `scripts/run_flow.py` yet. |
| ERROR | 1 | `VERDICT_EXIT["ERROR"]`; `StepFailed` (`pipeline.py` line 520-522); "no stage decided a verdict" (line 527-528); integrity BROKEN before the flow (`integrity._write_error_verdict`) | A step crashed, a command exited non-zero, no decision was returned, or the static integrity check is BROKEN. |
| (env missing) | 2 | `playground/_shared/env.bat` (`exit /b 2` when the venv or build is missing) | The flow never started. No verdict is written (`PLAYGROUND_RULES.md` section 2). |
| BLOCKED | (not a verdict word) | Text: an INCOMPLETE whose `detail` starts with `BLOCKED` (for example `BLOCKED: degenerate (before timing): ...`) | A guard stopped the run before timing. `record_verdict.py` labels it `INCOMPLETE, BLOCKED`. Also a queue state in `lanes.py`, see table 4.10. |
| UNKNOWN | (not a verdict word) | `failure_audit.py` default when `verdict` is missing | Only in the audit. |

Note: `GateSpec.evaluate` itself returns only `PASS` or `FAIL` (`gate_spec.py`, `GateResult.verdict`). A row
count below the expected number returns FAIL, not INCOMPLETE (open point O5).

### 4.2 The parts every gate must have

| Part | What it is | Where it is written | Example (from files) |
|---|---|---|---|
| Measured quantity | The number each unit produces, computed from timed or counted data | `criteria` in `GateSpec`; the `key_metrics` in `verdict.json` | `median_ratio_vs_live`, `ci_upper_vs_live` (idea 145) |
| Baseline | What the number is compared with. Must be strong, timed the same way, on the same device path | `GateSpec.baseline`, `baseline_nested`; the gate sentence | "live GPU occlusion culling ... with hardware back-face culling, whole frame, on the same views, timed in the same rounds" (145 `GateSpec.baseline`) |
| Statistic over meshes or units | How the per-mesh values become one value | The gate sentence; `pooled_median_ci` | Median over the tier's meshes of each mesh's worst seed (`playground/93_pooled_gpu_draw/scripts/pooled_core.py`) |
| Seeds | Each mesh is run with several seeds; the worst seed counts | `min_seeds_full` = 3 default (`GateSpec`); the gate sentence | "taking each mesh's worst of 3 seeds" (145 gate) |
| Units and quantifier | Which units must pass, and how many | `GateSpec.quantifier`, `unit`, `quantifier_phrase` | `quantifier="every"`, `unit="tier"`, phrase "for every size tier" (145) |
| Criteria | The thresholds | `Criterion(metric, op, threshold)` | `median_ratio_vs_live < 1.0` and `ci_upper_vs_live < 1.0` (145) |
| Confidence interval | Bootstrap over whole directions (or paths) | Gate sentence; `split_bootstrap_draws` | 95 % percentile, 10000 resamples, seed 20261109 (section 4.3) |
| Minimum units | Fewer rows than this is never a PASS | `GateSpec.min_units` | 3 tiers (145, 124); 6 rows in the module's own example (`gate_spec.py` docstring) |
| Required units | Units that must pass in any case | `GateSpec.required_units` | Example: "bunny" in older specs (`gate_spec.py` docstring) |
| Quality floor | A minimum quality below which a view counts at the full-mesh time | Gate sentence; code | PSNR 40 dB (124) |
| A/A control | The same arm drawn twice; tests harness noise | Gate sentence; `pooled_control` | Ratio within 0.25 % of 1 and CI half-width at most 0.5 % (145, 124) |
| Network-must-decide guard | The learned path must change something | Gate sentence; guard code | Section 4.3 |
| Room (pre-check) | Most a perfect choice could gain | Pre-check report (for example `playground/149_gpu_resident_visibility/scripts/precheck.py`) | Under about 2 % means no run (PLAYGROUND_RULES section 14) |
| Model provenance | For model-scored gates, the predictions and their model sha256 | `prediction_provenance` (`predict_onnx.py`) | `model_sha256=<hex>` line in predictions CSV |

### 4.3 Constants of the gate statistic (exact values from the code)

| Name | Value | File and line |
|---|---|---|
| CI level | 0.95 | `playground/73_direction_distance_table/scripts/bar_core.py` line 64 (`CI_LEVEL`), read by idea 145 through idea 101's flow (`BAR`) |
| CI resamples | 10000 | `bar_core.py` line 62 (`CI_RESAMPLES`) |
| CI seed | 20261109 | `bar_core.py` line 63 (`CI_SEED`); default in `playground/111_instance_culling/scripts/instance_culling_core.py` line 302 |
| Bootstrap draws | `default_rng(seed).integers(0, directions, size=(resamples, directions))` | `instance_culling_core.py` line 302-307 (`split_bootstrap_draws`) |
| Statistic over meshes | median over meshes of each mesh's worst seed ratio | `playground/93_pooled_gpu_draw/scripts/pooled_core.py` `pooled_median_ci` (lines 75-106) |
| CI method | percentile: lower and upper at `tail = 100 (1 - level) / 2` | `pooled_core.py` `_percentile_ci` (lines 69-72) |
| A/A ratio limit | 0.0025 (|median - 1| must not exceed it) | `playground/145_table_vs_live_occlusion/configs/table_vs_live.json` line 23 (`aa_ratio_max`) |
| A/A half-width limit | 0.005 | same file, line 22 (`aa_half_width_max`) |
| A/A control rule | `fails` when |median - 1| > ratio_max or half-width > half_width_max, or a value is not finite | `pooled_core.py` `pooled_control` (lines 107-115) |
| Tiers | T100k, T250k, T500k: 3 meshes each in full mode | Idea 95 tiers, idea 96 meshes; `playground/145_table_vs_live_occlusion/scripts/run_flow.py` line 351 (`Z.MESHES_PER_TIER`); the tier list is `T.UNITS_EXPECTED` = 3 |
| Views and seeds for a non-trivial verdict | `min_views_full` = 256, `min_seeds_full` = 3 (defaults of `GateSpec`) | `playground/_shared/gate_spec.py` (`GateSpec` fields) |
| Degenerate share | 0.9 (more than 90 % of views) | `playground/124_occlusion_visible_part_lod/scripts/part_lod_core.py` line 72 (`DEGENERATE_SHARE`) |
| Top mask share | 0.9 | `playground/_shared/early_guards.py` line 45 (`TOP_MASK_SHARE_MAX`) |
| PSNR floor | 40.0 dB | `part_lod_core.py` line 70 (`PSNR_MIN_DB`); `psnr_floor_rows` in the same file |
| Levels of the network | 4 levels; level 3 = dropped | `part_lod_core.py` lines 67-69 |
| Learned-level class weights | clipped to [1, 20] | `part_lod_core.py` line 71 (`CLASS_WEIGHT_MAX`) |
| G1 headroom floor (idea family) | 1.0 % mean headroom over SAH | `playground/_shared/family_root.py` line 46 (`G1_MIN_HEADROOM_PCT`) |
| Headroom floor for the failure audit | oracle, headroom or ceiling gain below 2.0 % is flagged | `tools/runq/failure_audit.py` line 48 (`NO_HEADROOM_PCT`), used in `metric_flags` section 6 |
| Hole budget (idea 100 family) | 0.1 % (the owner's example in the record) | `.ignore/owner_decisions.md` line 866 (the idea 100 caveat of round 50; the number is not in item 109); code: `early_guards.hole_budget_problem` (factor and slack are parameters) |
| Room threshold for "no run" | about 2 % | `playground/PLAYGROUND_RULES.md` section 14, last paragraphs (rule on paper; see O8) |
| Thermal guard limit and resume | 78 C pause, 47 C resume (guard is off unless `NOSP_THERMAL_GUARD=1`) | `tools/bench/run_measured.py` docstring; `playground/_shared/pipeline.py` `_provenance` writes the block |

What the A/A control can and cannot show. The A/A draws the same thing twice (two uploads of the whole mesh in idea 145; the same arm twice in idea 132). It measures harness noise and drift between rounds. It cannot show a bias between the two arms, and it cannot show that the task metric itself is measured correctly. Idea 132 put its A/A on a side measurement (the network's decision time), so its A/A failed for a reason outside the task metric (section 7, example 5).

Camera-path gates. Idea 122 resamples the 8 camera path ids jointly across the tier's meshes, not view directions (`playground/_output/122_occlusion_pooled_masks_async/full/08_summary/gate_summary.md`, the CI line). The same rule (10000 resamples, seed 20261109) applies, with paths as the units.

### 4.4 Integrity checks (`playground/_shared/integrity.py`)

Each check returns OK, BROKEN, REVIEW or N/A with a reason and a file:line. A raised exception inside a check is
BROKEN with `cannot verify` (fail closed, `check_idea`).

| Check | Runs in | BROKEN when | REVIEW when | OK when | Source |
|---|---|---|---|---|---|
| C1 no-fake-data | static, full | Any rule-9 pattern in `scripts/*.py` (all seven, including `decorative-training`, see R13); a new hit in an imported `tools/` module not in the baseline; a syntax error (cannot verify) | Grandfathered hit in an imported module listed in `tests/lint/rule9_imported_baseline.txt` | No hit | `check_no_fake_data` lines 130-157 |
| C2 launcher | static, full | `%errorlevel%` inside a `( )` block; no call to `check_integrity.bat`; the call comes after the flow; the flow line is not followed by `exit /b %errorlevel%` | none | All four conditions hold | `check_launcher` lines 165-197 |
| C3 exit-code-propagates | full only | A stub flow exits 0, 1, 3 or 4 and the launcher returns something else; no flow file gives a code other than 3 | none | Stub results match | `check_exit_code_propagates` lines 207-241 (runs in `playground/_cache/integrity`) |
| C4 verdict-matches-gate | static, full | A direct `.decide(` call anywhere in the flow or the shared stages; a flow that decides a gate without a `GateSpec`; a spec quantifier that contradicts the quoted gate sentence; `--describe-gate` fails | none | Decisions only through `decide_gate` or `m2_summary`; spec consistent | `check_verdict_matches_gate` lines 272-306; `gate_spec.spec_consistency_errors` |
| C5 verdict-is-legitimate | full only | See the list in table 4.4a | See table 4.4a | See table 4.4a | `check_verdict_is_legitimate` lines 326-407 |
| C6 verdict-is-not-trivial | full only | never BROKEN | Baseline not declared; baseline nested in the model's choices; views below `min_views_full` (only when `units.views` is an integer); seeds below `min_seeds_full` (only when an integer) | Thresholds met | `check_verdict_is_not_trivial` lines 473-496 |
| C7 stage-dirs-match-flow | full only | never BROKEN | A folder under `_output/<idea>/<mode>/` matches no stage of the current flow | No stale folder | `check_stage_dirs_match_flow` lines 500-517 |

#### 4.4a C5 in detail (verdict-is-legitimate)

In the order the code checks them:

| # | Condition | Result | Source line |
|---|---|---|---|
| 1 | No `full/verdict.json`, but a `verdict.voided-*.json` exists | N/A, "VOID (fake data, rule 9)" | `_full_verdict` line 319-320 |
| 2 | No `full/verdict.json`, but a quick one exists | N/A, "quick only (rule 5: never a result)" | line 321-322 |
| 3 | `verdict` is not PASS or FAIL (INCOMPLETE, ERROR, NOT_IMPLEMENTED) | N/A, "no gate decision" | line 331-332 |
| 4 | `mode` is not `full` | BROKEN | line 333-335 |
| 5 | No `provenance` block (verdict written before 2026-10-10) | BROKEN, "cannot verify: no provenance" | line 337-340 |
| 6 | `flow_sha256` or `shared_sha256` differs from today | BROKEN, "verdict came from older code" | line 342-345 |
| 7 | `imported_sha256` recorded and differs from today's tools modules | BROKEN, lists the changed modules | line 350-360 |
| 8 | `imported_sha256` missing (old verdict) | REVIEW note only | line 351-353 |
| 9 | A stage resumed from older code (not scoped, not cosmetic) | BROKEN, "resumed from older code" | `classify_stages` lines 410-438 |
| 10 | A stage resumed under `NOSP_COSMETIC_CHANGE` | REVIEW, with the reason; the owner decides | line 365-368 |
| 11 | A stage resumed as "scoped" (only shared modules the flow does not import changed) | OK with note | line 369-370 |
| 12 | A dataset is gone, changed, or made by a rebuilt generator | BROKEN | `_dataset_problem` lines 441-458 |
| 13 | A dataset has no `.datagen_sha256` stamp | REVIEW | `_legit_ok` lines 461-470 |
| 14 | A binary is gone | BROKEN, "binary ... is gone" | line 380-382 |
| 15 | A binary was rebuilt after the run (sha256 differs) | BROKEN, "was rebuilt after the run" | line 383-385 |
| 16 | No GateSpec recorded | BROKEN, "no GateSpec recorded" | line 386-389 |
| 17 | Early FAIL from a pre-check (verdict FAIL, no total, detail starts `stopped early`) | OK with note "early FAIL from a pre-check (rule 4)" | line 393-395 |
| 18 | `total` below the spec's `min_units` | BROKEN, "N unit rows < required M" | line 398-400 |
| 19 | Model-scored spec with no predictions, or a prediction without `model_sha256` | BROKEN, "model-scored gate, but no predictions with a model_sha256 were recorded" | line 401-406 |
| 20 | Everything above passes | OK (or REVIEW for datasets without a stamp, cosmetic stages, missing import record) | `_legit_ok` |

Check 19 is the one that marks most current PASS and FAIL verdicts (section 7, examples 1, 2, 7 and 8).

### 4.5 Integrity status words and what each allows

| Status | Summary text | Pre-run (`run_all.bat`) | `compare_all.py` | `graduate_idea.py` |
|---|---|---|---|---|
| OK | `OK` | Flow runs | Verdict shown as is | Allowed |
| REVIEW | `REVIEW: <check>: <reason>` | Flow runs (`--write-verdict` only writes on BROKEN) | Printed, changes nothing | Allowed (the tool refuses only BROKEN) |
| BROKEN | `BROKEN: <check>: <reason>` | Flow never starts (static set only): ERROR verdict, exit 1 | `UNTRUSTED (PASS)` or `UNTRUSTED (FAIL)`; exit 1 | Refused unless `--owner-override "<reason>"` is given |
| N/A | `N/A` in the check list | Not a status of the summary | Not shown | Not a block |

Sources: `integrity.summarize` (BROKEN is reported before REVIEW); `playground/_shared/compare_all.py` lines 44-54 and
106; `tools/docs/graduate_idea.py` lines 89-91 (`if summary.startswith("BROKEN") and not owner_override: raise`).

### 4.6 Hardware checks and records (`tools/bench/preflight.py`, `tools/bench/run_measured.py`)

| Check | What it measures | Result FAIL when | Source |
|---|---|---|---|
| P1 machine | CPU is a known row of `.ignore/benchmark_results/machines.json` | With `--baseline-machine`, the machine is not that row. Unknown machine is WARN | `preflight.py` `run_checks` |
| P2 gpu | GPU naming | With `--expect-gpu`, the renderer does not contain the text. Hybrid machine without it is WARN | `preflight.py` `run_checks` |
| P3 power | Battery and power plan | On battery (BatteryStatus 1), or the plan differs from the row's `power_plan` | `preflight.py`; lanes `wait_ac` waits on battery |
| P4 load (before) | Foreign CPU load over 2 s | Above the row's `max_cpu_load_pct` | `preflight.py` `run_checks` |
| P4 load (during) | Foreign CPU load in each sample | Any sample above the limit makes the run INVALID | `preflight.check_during` lines 261-269 |
| P6 thermal | NVIDIA clocks and slowdown bits, CPU performance | Active slowdown reason (WARN, not FAIL); SW power cap is not judged at idle | `preflight.py` lines 29-35 |

Load limit: `max_cpu_load_pct` of the matching row. The laptop row for the AMD 5900HS has 8 (`machines.json` line 47).
The other laptop row has 15 (line 20). The code default `DEFAULT_MAX_CPU_LOAD` is 8.0 (`preflight.py` line 62).
The preflight docstring still says 15 % (open point O9). The Intel 155U laptop row (line 20) is out of use. GitHub Desktop and OneDrive can make a hardware record INVALID (rules section 17).

| Record file | Written when | Meaning |
|---|---|---|
| `hardware_run.md` / `.json` | Every `--playground` run | The record. First line `# Measured run: VALID` or `INVALID ...` |
| `NAME.PREFLIGHT_FAILED` | A preflight check FAILs | Marker; with record-only the run still starts |
| `NAME.LOAD_INVALID` | A load sample is over the limit | Marker; the run's numbers are INVALID |
| `NAME.LAUNCH_FAILED` | The command could not start | NOT MEASURED; exit 3 |

Exit codes of `run_measured.py`: the command's own code on a clean run or with `--record-only`; 4 preflight FAIL
(nothing launched, not in record-only); 6 measured under foreign load (not in record-only); 3 bad usage, preflight
could not run, or launch failed.

Other records in the same run: `thermal` (limit 78, resume 47, paused time), `gpu_readings` (NVML or nvidia-smi).
A thermal slowdown sample marks the record but does not make it INVALID (`run_measured.py` docstring).

### 4.7 Rule-9 (no fake data) patterns (`playground/_shared/rule9_patterns.py`)

Seven rule names are defined in `RULES`. Six of them run per file in `check_file`; `decorative-training` runs in
`decorative_check`.

| Rule | What it catches | Code | Evidence cited in the module |
|---|---|---|---|
| random-in-eval | A call to `np.random.*`, `numpy.random.*`, `random.*` or `torch.rand*` outside a function whose name starts with `train` or `split` | `_is_random_call`, `_Walker.visit_Call` | Module docstring cites the 2026-10-09 review |
| oracle-plus-noise | `X + (Y - X) * expr` where X and Y are an oracle-like name and a SAH-like name (`opt`, `oracle`, `best` / `sah`) | `_is_oracle_plus_noise` | rule 9 text (`PLAYGROUND_RULES.md`) |
| constant-added-to-measured | A constant (non-epsilon float, or `np.where` with constant branches) added to a name containing `headroom`, `cost`, `gain` or `vh` | `_is_constant_added`, `_MEASURED` | rule 9 "invented costs" |
| formula-label | Assignment to a name containing `label`, `target` or `budget` from a clip of an expression with `radius` or `dist` | `_is_pose_clip`, `visit_Assign` | rule 9 "formula labels" |
| clip-to-oracle | `np.minimum(sah, np.maximum(opt, ...))` in either nesting | `_is_clip_to_oracle` | rule 9 |
| random-fallback | `except ImportError:` whose body calls a random function or `np.full`; or `if TORCH_AVAILABLE ... else` with such a call | `visit_ExceptHandler`, `visit_If` | rule 9 "random fallbacks" |
| decorative-training (warning in the lint, BROKEN in integrity; see O1) | A `train*` function that returns keys no file in the set reads | `decorative_check` | rule 9 "decorative training" |

Epsilon constants (`_EPSILON = 1e-6`) are excluded from constant-added. The only allowlist is the seeded fixture
(`rule9_patterns.py` docstring: "Suppression: none").

### 4.8 Failure audit: flags, causes and the first guess (`tools/runq/failure_audit.py`)

Cause vocabulary (`CAUSES`): `inference`, `search`, `traversal`, `complexity`, `training_data`, `gate_baseline`,
`harness_bug`, `no_headroom`, `external`, `other`.

| Flag kind | Trigger (code) | Default cause | Text |
|---|---|---|---|
| path_share | A key `share_*` is 0 % and names a learned path, or any `share_*` is 100 % | harness_bug | a path never or always used |
| zero_threshold | A key matching `threshold`, `_deg`, `angle`, `margin` or `radius` equals 0 | harness_bug | a zero threshold |
| seeds_identical | Metrics with a seed tag have the same value on every seed | harness_bug | seeds may not reach the method |
| count_vs_time | `counted_ratio_*` with `table` or `baked` above 1 | gate_baseline | the near-free table path is slower in the time reading |
| counted_loss | `counted_ratio_*` above 1 (no table flag) | inference | slower once decision or inference cost is counted |
| decision_heavy | `decision_share*` above 0.05 | inference | decision costs over 5 % of the work it saves |
| low_headroom | `oracle_gain_pct`, `headroom_pct` or `ceiling_gain_pct` below 2.0 (`NO_HEADROOM_PCT`, line 48) | no_headroom | even a perfect choice gains little |
| degenerate | Detail matches "degenerate", "same removal on every view", "keeps every group", "does not depend on the view" | training_data | network output does not depend on the view |
| pins | Detail matches "pinned", "pins are empty" or "not pinned" | harness_bug | a provenance stop, not a result |

First guess: the causes of all flags in order, or `other` for a FAIL with no flags (`first_guess`). The guess is
never a decision. `needs_agent_audit` is true for verdicts FAIL, INCOMPLETE, BLOCKED, ERROR, UNKNOWN, or when any flag
exists. (`BLOCKED` is not a verdict word, so only INCOMPLETE and the flags do this in practice; open point O12.)

Read-only agent audit (`.ignore/implementation/failure_audit_flow.md` section 2): cause from the code and the numbers;
estimate whether the gate could pass with the cause fixed; decision DROP, REITERATE or RE-RUN ONLY. Under 400 words.

The main session records the cause and decision in the catalog note and the todo entry, then deletes the pending file
(`failure_audit_flow.md` section 3).

### 4.9 Failure breakdown section (FAIL and BLOCKED summaries)

Required by `playground/_shared/failure_breakdown.py` (`NEEDS_SECTION = ("FAIL", "BLOCKED")`).

| Field label (bullet) | What it holds |
|---|---|
| Phase split | The formula line and a per-phase table (ns and %) |
| Dominant phase | One sentence |
| Class | Starts with one of: `idea`, `model degenerate`, `implementation overhead`, `measurement`, `gate rule` |
| Break-even | What must be true for the idea to win |
| Oracle headroom | The best possible gain |
| Tested in the claimed form | Yes or no, with what was tested |
| Successor or close | The next idea or the closing decision |

`check_summary` returns the missing or empty fields. It is not called by `integrity.py` (open point O4).
No current file under `playground/_output/*/full/` contains the heading `## Failure breakdown` (search of 2026-11-18).

### 4.10 Queue states that stop an idea (`tools/runq/lanes.py`)

| Queue state | Set in | Reason text (examples) | Effect |
|---|---|---|---|
| BLOCKED (build, pins or tests failed) | `after()` | `build failed (exit N)`, `pins failed`, `tests failed` | Its lane-A runs are skipped |
| BLOCKED (quick run not 0, 3 or 4) | `after()` (`OK_QUICK_EXITS = (0, 3, 4)`) | `quick run exit 1` | The full run is skipped; the quick failure is audited |
| BLOCKED (no folder) | `run()` | `no such playground folder` | Nothing runs |
| BLOCKED (pins) | `check_pins` | `pin is empty` or `pin is stale` per config | Blocks the idea's boxes |
| BLOCKED (CPU network work) | `cpu_guard` | `CPU network work (N hit(s); first FILE: PATTERN)` | None of its boxes start, unless the owner's `--allow-cpu-network` is given |
| BLOCKED (scanner unusable) | `cpu_guard` | `CPU network scanner unusable` | Every idea in the queue |
| Refused (env) | `env_refusal` | `NOSP_ALLOW_CPU_TRAIN` set and not `0` | Whole queue refused, exit 2 |

Why a stale pin blocks: a pin is the sha256 of a file the flow runs (a tool binary, a config, a state file). A stale pin means the file on disk is not the one the config was written for. The queue refuses to start the idea's boxes (`lanes.py` `check_pins`, `pin_problems`), so no verdict is written from an unknown binary. The pin tool is `.ignore/context/tools/pin_config.py`: it fills empty pins and refreshes 64-hex pins. Its `tool_sha256` takes the `tool` path at the top level of the config, and a sibling `tool` must be used first (owner item 81). Pins that the helper cannot map are logged as warnings, not blocks (`lanes.py` comment, 2026-11-16).

### 4.11 Files produced by each outcome

| File | Written by | Outcome that writes it | Holds |
|---|---|---|---|
| `_output/<idea>/<mode>/verdict.json` | `flow_common.write_verdict` | Every verdict except `--only` | Verdict, exit code, gate, passed, total, key metrics, detail, provenance |
| `_output/<idea>/<mode>/state.json` | `pipeline.py` | Every stage run | Per stage: outputs, seconds, code and resume hashes, binaries, paused time |
| `_output/<idea>/<mode>/hardware_run.md` / `.json` | `run_measured.py` | Every playground run | VALID or INVALID, load samples, checks |
| `_output/<idea>/<mode>/failure_audit.md` / `.json` | `failure_audit.py` | Every full run (queue) and blocked quick run | Time split, flags, first guess |
| `_output/<idea>/<mode>/verdict.superseded-<stamp>.json` | `integrity._write_error_verdict` | A static BROKEN before a run | The verdict replaced |
| `_output/<idea>/<mode>/verdict.voided-*.json` | by hand (rule 9 void) | Void verdict (fake data) | The withdrawn verdict |
| `winning_ideas/<idea>/GRADUATION.md` | `graduate_idea.py` | Graduation | Verdict, integrity at graduation, owner override, evidence |
| `winning_ideas/<idea>/MANIFEST.sha256` | `graduate_idea.py` | Graduation | sha256 of every copied file |
| `playground/<idea>/GRADUATED.md` | `graduate_idea.py` | Graduation | Pointer to the frozen copy |
| `tools/runq/state/AUDIT_PENDING.json` | `lanes.py` `audit_gate` | Audit needed | Pause marker; deleted by the main session |

### 4.12 The other exit codes that appear around a verdict

| Tool | Code | Meaning |
|---|---:|---|
| `playground/check_integrity.bat` (`integrity.py`) | 0 | No idea BROKEN |
| same | 1 | At least one idea BROKEN |
| `playground/_shared/compare_all.py` | 1 | Any idea ERROR, BROKEN, or a `run_all.bat` exit that differs from the verdict |
| `tools/runq/lanes.py` | 0 | Queue ended with no blocked idea |
| same | 1 | At least one idea blocked (read the SUMMARY lines) |
| same | 2 | Queue refused (CPU training env, bad queue file) |
| `tools/runq/record_verdict.py` | 0 | Drafted (or dry run) |
| same | 2 | No `verdict.json` for the idea |
| `tools/runq/failure_audit.py` | 0 | Records readable (flags are data) |
| same | 2 | Records not readable |
| `tools/bench/run_measured.py` | 4, 6, 3 | See table 4.6 |

---

## 5. What passes and what fails: the exact conditions

### 5.1 PASS and FAIL from the gate

A full run gets PASS only when all of these hold (`GateSpec.evaluate`, `gate_spec.py`):

1. The number of rows is at least `expected` (default `min_units`). Otherwise the result is FAIL with the reason
   "an incomplete gate cannot pass" (see O5).
2. Every name in `required_units` appears among the rows.
3. The quantifier holds over the rows that are not required units:
   - `every`: every such row passes all criteria;
   - `any`: at least one such row passes;
   - `at_least N`: at least N rows pass.
4. No required unit fails.

A row passes when every criterion holds. A criterion is `metric op threshold`. A missing metric, a NaN, or a
non-numeric value never satisfies a criterion. A boolean counts as 1 or 0 (`Criterion.value`, `Criterion.holds`).

Example, idea 145 (`playground/_output/145_table_vs_live_occlusion/full/verdict.json`): quantifier `every`, unit
`tier`, criteria `median_ratio_vs_live < 1.0` and `ci_upper_vs_live < 1.0`, three tiers. PASS 3/3.

### 5.2 The guards that come before the decision (INCOMPLETE, not FAIL)

A run that cannot be decided never gets FAIL. These conditions give INCOMPLETE (exit 3), and most of them are
checked before timing so the run stops early:

- a stage that is not implemented (`S.not_implemented`, `Incomplete`);
- the network decides nothing (degenerate guard, section 4.3), before timing;
- a required input is missing or not pinned, or the tool is not built;
- a tier has fewer meshes than required (full mode);
- the GPU is not the required card (for example the RTX 3080);
- an A/A control fails (idea 145 raises `Incomplete("BLOCKED: ...")` after the score stage has computed every tier).
  Note: this check runs after the timed work, so a failed A/A costs the whole timing (see the lesson in
  owner_decisions item 86 and worked example 5).
- a timed value is missing or outside its harness limit (idea 132 raised INCOMPLETE on the A/A of its own
  decision-time measurement).

### 5.3 Pre-check FAIL (rule 4)

A stage may end the flow with `GateFailed`. The engine writes FAIL, exit 4, `detail = "stopped early: " + detail`
(`pipeline.py` line 515-517). The integrity check accepts this only when there are no rows and the detail starts
with `stopped early` (C5 check 17). Example: idea 04's full verdict (`playground/_output/04_free_oriented_split_family/full/verdict.json`):
`FAIL 4 | stopped early: G1: mean free-oriented headroom 0.969 % < 1.0 %; nothing to learn`.

### 5.4 PASS categories: clean, not clean, unearned, and PASS by the rule

These four words are used in the files. The first two are rule text. The last two are how readings are recorded.

**Clean PASS** (PLAYGROUND_RULES section 11, owner item 122(i)). All of the following:

- a full run with PASS (not quick);
- every cost of the method inside the gated time (inference, lookup, cache upkeep, hand-off, draw). Section 5.5 defines cost;
- a `hardware_run.md` that says VALID;
- integrity not BROKEN (REVIEW is allowed by the rule text; see O2);
- no reported arm that is faster than the gated arm.

Holes are not part of this test. The owner rule in owner_decisions item 113 says holes are a reported number,
not a criterion (see also rule R41).

**PASS that is not clean** (owner item 122(i)). Reported to the owner first. The three named causes:

1. the hardware record is INVALID (or a preflight FAIL ran anyway);
2. the integrity mark is BROKEN;
3. a reported arm is faster than the gated arm ("unearned").

Item 3 is written by the code of some flows as an UNEARNED mark (item 2 is computed by integrity.py):

- idea 125 `scripts/run_flow.py` line 727-732: "UNEARNED (verdict kept): ... the constant mask ... is at least as fast as the live arm";
- idea 122 `scripts/run_flow.py` line 568-572: "UNEARNED PASS: the distance rule is at least as fast as the network";
- the mark does not change the verdict. It is a note. The lineage builder reads the word "unearned" and shows the idea
  as "PASS (unearned)" (`tools/docs/build_idea_lineage.py` lines 72-73).

**Sibling winner (section 17).** A full-run PASS whose only faster reported arm is another variant of the same family that is itself a winner graduates at once; the owner is told afterwards. A faster arm that is not a winner still goes to the owner first.

**Measurements and standard gate (section 16 and 17).** A measurement idea (for example idea 149's jumpy-camera test) has no PASS or FAIL. New ideas born from the owner's answers of 2026-11-18 use the standard gate without asking again, once the pre-check shows room and the quick run is audited. A tuned method is tuned on views that are not the gate's held-out views, and its settings are frozen before the verdict.

**PASS by the rule, not a win.** Written after the run by the main session or an agent. The gate is met as written,
but the reading says the win is not real. The reasons in the files:

- the gate counts operations, and the inference or lookup cost is left out (owner item 97, idea 140);
- the learned part earns nothing; a table filled from geometry does the same (owner item 96, idea 139);
- the baseline is weak; the whole mesh with back-face culling is also faster (owner item 91, idea 145, before item 104);
- the network's per-view decision earns nothing (idea 125, owner item 102).

The owner's rule on holes (item 113) removed holes as a reason for this mark.

**Conditional wins and graduation on the owner's decision (added 2026-11-19).** A win that holds under a stated condition counts as a win when the condition is written beside every statement of it (owner, item 167). It never replaces a declared gate. A variant that passes only on part of the gate's data (for example one path set) is reported to the owner as a conditional result. A PASS that is not clean goes to the owner. If he says "graduate it", the graduation record states why the pass was not clean before the copy is made; ideas 147, 160, 164 and 165 are the recorded cases. The faster-arm question is read from `reported_arms.json` by `tools/runq/graduate_if_clean.py`: a faster real arm sends the pass to the owner, a faster best case does not block, and a faster graduated sibling of the same family is named and does not block. Sources: `playground/PLAYGROUND_RULES.md` section 17; `.ignore/owner_decisions.md` items 159 (c), 164, 165, 167. Graph: `DEC_CONDITIONAL`, `DEC_ARMS_FASTER`, `ACT_GRAD_REASON`.

### 5.5 What counts as a cost

The files name these costs. A gate that leaves one out is "not clean" (rule R18):

| Cost | Example in files | Source |
|---|---|---|
| Inference (learned network evaluation) | idea 124: CPU level network 0.79 ms per view against 0.14 ms full draw, not inside the gate | owner item 121 |
| Lookup (table read, cache lookup) | idea 145: the lookup time recorded by idea 132 is added to the table frame cost; about 55 ns per frame | `playground/145_table_vs_live_occlusion/scripts/table_live_core.py` gate text; owner item 86 |
| Cache upkeep | idea 125: cache lookup, features, inference, mask walk, upload on camera paths | owner item 102 |
| Hand-off (between threads or devices) | idea 122: request hand-off takes a mutex and wakes a worker inside the timed region | owner item 111 |
| Decision (choosing the path) | idea 139: table features and lookup, about 14.5 ns inside the timed pass | owner item 96 |
| Draw (GPU and CPU per draw) | idea 145: frame cost is max(GPU time, CPU time) per draw, every draw starts with a depth clear | `table_live_core.py` gate text |
| Build of a learned structure | idea 140: "learned build" counted over the exact build | owner item 97 |

### 5.6 Counted operations versus measured time

- A counted gate compares operation counts (for example, "nodes visited" or "groups drawn") instead of measured time.
  Owner decisions item 97 and item 117 (idea 65) record that counted gates let a win disappear once cost is priced.
- Example from the files (idea 140, `playground/_output/140_tiled_light_lists_counted/full/verdict.json`): the copied
  gate ratio is 0.3860 / 0.3986 / 0.4026, so the learned arm is 61.4 % / 60.1 % / 59.7 % faster than the full build.
  Counted with the learned build (fp32), the arm is 3.37 times the exact build at T100k, that is 237 % slower
  (owner item 97). The table arm, once counted, is 7.1 % / 3.0 % / 7.2 % faster, with CI upper 0.984 / 1.013 / 0.980.
- Owner item 80 asks for the real walk time to be measured before the structure ideas are decided. The records of
  ideas 141, 142 and 144 show the near-free table path slower in measured walk time (owner item 76), so the counted
  reading and the time reading disagree.

The failure audit flags these two forms as `counted_loss` and `count_vs_time` (table 4.8).

### 5.7 Baseline rules

From section 14 (last paragraphs) and from the owner items 98, 99 and 115 (the strength part is owner text, not rule text):

1. The baseline must be strong: the best that is fair for the gate. A baseline that removes its own work outside the
   timed region is not fair. Example: idea 121 used a CPU strip that was untimed. Owner item 115 says the strip
   must be counted, and the flow was marked as a baseline problem.
2. The baseline is timed the same way as the method (same rounds, same timer, same views).
3. Both sides use the same device path. A CPU baseline with a GPU method is not a fair pair.
4. The gate sentence and `GateSpec.baseline` must name the baseline in words. C6 flags an undeclared baseline and a
   baseline nested in the model's choices (`baseline_nested`) as REVIEW.

Note: the rule "strong and timed the same way" is text only. C6 checks that a baseline is declared, not that it is strong (O11).

### 5.8 Room to win and the "no room: rest" rule

- The pre-check states the room in %: the gain a perfect choice would give (oracle headroom).
- PLAYGROUND_RULES section 14: under about 2 % the idea is not queued, it rests.
- Owner item 124(b) shows the rule in use: ideas 120 and 102 had no room even with free inference and were parked
  (`.ignore/parked/2026-11-18/`); idea 128 was put at rest (pre-check: no room on 2 of 3 meshes).
- Code: no check finds the 2 % number before a run. The only numeric room floor in code is G1 at 1.0 % in idea families
  (`family_root.py` line 46). The failure audit's `no_headroom` flag uses 2.0 % (`NO_HEADROOM_PCT`; open point O8).
- The "room" can also be measured after the run: the failure audit reads `oracle_gain_pct`, `headroom_pct` or
  `ceiling_gain_pct`. Below 2.0 % it flags `no_headroom`.

### 5.9 What happens after each outcome

| Outcome | Automatic next step | Manual next step | Source |
|---|---|---|---|
| Clean PASS | Record draft (`record_verdict.py --dry-run`), failure audit (no pause for PASS with no flags) | `tools/runq/graduate_if_clean.py` decides (the queue runs it after each full PASS). For a new idea whose gate is declared by the owner or is the standard gate (section 16), the main session graduates at once with `graduate_idea.py` (`--apply` or `--auto-graduate`) and tells the owner afterwards; adds `graduated` to `doc/ideas/catalog.json` | rule R19; owner item 122(i) |
| PASS not clean | Same as clean | Reported to the owner before any graduation; owner may graduate with `--owner-override` (as for 125 and 145) | rule R19; owner items 116, 122(i) |
| FAIL | Failure audit; pause for the agent audit when flags or FAIL | Read-only agent audit; main session records DROP, REITERATE or RE-RUN ONLY | owner item 76; `failure_audit_flow.md` |
| FAIL, DROP | Queue continues after the pending file is deleted | Catalog note and todo line with a one-line reason | `failure_audit_flow.md` section 3 |
| FAIL, REITERATE | Queue continues | A new variant folder (new idea number) with the named change; new pre-check, gate fixed before run | rule R18; `PLAYGROUND_RULES.md` section 12 |
| FAIL, RE-RUN ONLY | Queue continues | Owner decides the single re-run (only when outside factors spoiled the run) | owner items 82, 86 |
| INCOMPLETE or BLOCKED | Failure audit; agent audit for INCOMPLETE | Fix the named cause; quick run; full run | section 5.2; owner items 77, 85, 92 |
| ERROR | Quick ERROR blocks the full run; full ERROR audited | Read the crash or integrity reason; fix; re-run | `lanes.py` `after`; owner item 100, 103, 105 |
| NOT_IMPLEMENTED | none | Write the flow or keep as declared stubs | `stub_verdict.py` |
| Pre-check: no room | Not queued | At rest; parked if the variants were built | owner item 124(b) |

Frozen without graduation (section 17): ideas 23, 24, 98, 100 and 108 are treated as winners (no edit, rebuild, re-pin or re-run) until the owner reviews each. Winners as of 2026-11-19 are 09, 14, 47, 56, 59, 61, 62, 75, 81, 125, 145, 146, 147, 149, 157, 160 and 162 (`winning_ideas/`). Idea 165 passed 3/3 on 2026-11-19 and waits for the owner.

---

## 6. Rules

Each rule lists its source and how it is enforced. "Test" names a test function or a lint file. "Code" names the
function that enforces it at run time. "Manual check" means no code enforces it.

| # | Rule (in short) | Source | Enforced by |
|---|---|---|---|
| R1 | Exit 0 means PASS only. Exit codes: 0 PASS, 4 FAIL, 3 INCOMPLETE or NOT_IMPLEMENTED, 1 ERROR, 2 environment missing. | `PLAYGROUND_RULES.md` section 2 | Code: `flow_common.VERDICT_EXIT`; C2 and C3 for the launcher (`check_launcher`, `check_exit_code_propagates`) |
| R2 | Every run writes `verdict.json` for exits 0, 1, 3 and 4. | section 3 | Code: `flow_common.write_verdict`, `pipeline._verdict` |
| R3 | `verdict.json` has `idea`, `verdict`, `exit_code`, `gate`, `passed`, `total`, `key_metrics`, `mode`, `dataset`, `report`, `detail`, `finished_utc`. | section 3 | Code: `write_verdict` |
| R4 | The gate is fixed in the README before the first full run and does not move to fit the result. A pre-check may end the flow with FAIL when there is nothing to learn. | section 4 | Manual check (the README date and the plan section). Code: `GateFailed`. Flows 149 and 158 read `gate.declared` (both `true` now) |
| R5 | `--quick` is a smoke test, never a verdict. Quick runs write `mode: quick`. | section 5 | C5 check 2 (quick only is N/A); `lanes.py` `OK_QUICK_EXITS`; test `tools/runq/tests/test_lanes.py::test_failed_quick_skips_full_and_untimed_failure_drops_later_stages` |
| R6 | Results in READMEs and `todo.md` are full-mode only. | section 5 | Manual check |
| R7 | Compare reads each idea's full and quick verdict. Exit 1 on ERROR. | section 6 | `playground/_shared/compare_all.py` |
| R8 | Resume only with the same code and parameters. Edited code re-runs every stage; a rebuilt binary forces a re-run. | section 8 | Code: `pipeline.run`, `_resume_basis`, `fc.stale_binaries`; C5 checks 6 to 15 |
| R9 | Declare the gate twice: as the sentence and as `GateSpec`, with the quantifier phrase quoted verbatim. | section 8 | C4 (`check_verdict_matches_gate`); `gate_spec.spec_consistency_errors`; fixtures `any_vs_every`, `direct_decide` in `tests/lint/fixtures/integrity/` |
| R10 | Only `ctx.decide_gate(GATE_SPEC.evaluate(rows))` decides. A direct `ctx.decide(...)` is rejected. | section 8 | C4; test `tests/lint/test_playground_integrity.py::test_integrity_selftests` |
| R11 | Exactly one stage decides; a stage may raise `GateFailed` (FAIL) or `Incomplete` (INCOMPLETE). | section 8 | Manual check (grep for `_decision`). Code: last `_decision` wins (`pipeline.run`) |
| R12 | Unimplemented steps are declared as `S.not_implemented` and end INCOMPLETE. | section 8 | Code: `stages.not_implemented` |
| R13 | No fake data: no invented costs, no simulated model output, no formula labels, no random fallbacks, no decorative training. | section 9 | C1 (`check_no_fake_data`); test `tests/lint/test_playground_rule9.py::test_rule9`; fixture `decorative`, `noise_cost` |
| R14 | A flow with fake data is void: its verdict is marked `verdict.voided-*.json` and noted in its README and todo. | section 9 | Manual check (C5 check 1 reads the mark) |
| R15 | A verdict counts only with integrity OK. A BROKEN idea is stopped before its flow (static set). | section 10 | Code: `run_all.bat` calls the checker; `integrity._write_error_verdict`. Compare: `compare_all.py` |
| R16 | A verdict written before 2026-10-10 has no provenance and is BROKEN until re-run. | section 10 | C5 check 5 |
| R17 | Every executable a flow runs is a verdict input (binary ledger). A rebuilt binary makes its verdict BROKEN. | section 10 | Code: `fc._record_binary`, C5 check 15; manual check for test executables |
| R18 | Clean PASS: full run, every cost counted, VALID hardware, integrity not BROKEN, no reported arm faster. Holes are not a criterion (owner item 113). | section 11; owner items 113, 122(i) | Partly code: `tools/runq/graduate_if_clean.py` checks verdict, hardware record, integrity, the `unearned` field and the gate declaration. The cost reading is manual. `graduate_idea.py` itself checks only the verdict word and BROKEN |
| R19 | A clean PASS is graduated at once, as it is; the owner is told afterwards. A PASS that is not clean is reported to the owner first. | section 11; owner item 122(i) | Partly code: `lanes.graduate_check` runs `graduate_if_clean.py` after each full PASS and applies only with `--auto-graduate`; the main session tells the owner |
| R20 | A graduated idea is frozen. Anything further is a new variant in its own folder. | section 11, section 13 | Test `tests/lint/test_winning_ideas.py` (manifest) |
| R21 | Winning ideas are frozen: no edit, rebuild, re-pin or re-run without the owner's answer to a multiple-choice question. "No answer" is not a yes. | section 13; owner item 112 | Manual check. Written into `.agents/AGENTS.md` and the todo and queue files |
| R22 | Ideas must be wired into the lineage graph before the folder is committed. | section 12 | Test `tests/lint/test_idea_lineage.py` |
| R23 | Network work runs on the GPU in every stage, timed or not. Training uses `resolve_device()`; the CPU needs `NOSP_ALLOW_CPU_TRAIN=1` and is recorded. | section 14; owner items 123, 124 | Test `tests/lint/test_no_cpu_network_work.py::test_torch_training_needs_resolve_device`; queue refusal `lanes.env_refusal`; `gpu_train.resolve_device` |
| R24 | A CPU network path must be declared in the idea's config as `cpu_network_work` with a reason, and the owner confirms it. | section 14 last paragraphs | Test `test_no_new_cpu_network_work`, `test_exemptions_are_well_formed`, `test_baseline_only_shrinks`; queue `lanes.cpu_guard` |
| R25 | A new idea's network stage not on CUDA ends BLOCKED, never PASS or FAIL. | section 14 | Code: `playground/149_gpu_resident_visibility/scripts/cpu_network_rule.py` (raises `Incomplete`, exit 3) |
| R26 | Both sides of a gate use the same device path; every cost of the method is inside the gated time. | section 14 last paragraphs | Manual check |
| R27 | Pre-check before a full run: list every network stage, its device, rows, time estimate; a stage over about 30 min is fixed before the run. | section 14 | Manual check (no code finds the 30 min limit; grep of `tools/runq` and `playground/_shared` found only the 1800 s stall timeout of `lanes.py`, line 299) |
| R28 | No full run before the quick run has been run and audited: wiring, time per stage, estimate, CPU network work, cache hit rates, room. | section 14 | Manual check (queue order only; the audit runs after a quick run only when it blocks) |
| R29 | Under about 2 % room: the idea rests and is not run. | section 14 | Manual check |
| R30 | After a FAIL, INCOMPLETE, BLOCKED, ERROR, UNKNOWN or any flag the queue pauses for the agent audit. | owner item 76; `failure_audit_flow.md` | Code: `lanes.audit_gate`, `failure_audit.audit` (`needs_agent_audit`); tests `test_plain_fail_needs_the_agent_audit`, `test_error_needs_the_agent_audit` in `tools/runq/tests/test_failure_audit.py` |
| R31 | Each FAIL and BLOCKED summary carries the seven-field failure breakdown. | owner item 87; `plan_failure_breakdown_standard.md` | Partly: helper `playground/_shared/failure_breakdown.py`, tests `tests/lint/test_failure_breakdown_helpers.py`. Not called by integrity (O4). Manual check otherwise |
| R32 | The pins of every config must be filled and current before a run. | `tools/runq/lanes.py` `pin_problems`; owner items 81, 100 | Code: `lanes.check_pins` (a stale or empty pin BLOCKS the idea's boxes) |
| R33 | A measured run is recorded with the hardware check. Playground default is record-only; a timing idea can be enforced with `NOSP_MEASURED_ENFORCE=1`. | `tools/bench/run_measured.py` docstring; `playground/run_measured.bat` | Code: `run_measured.py` main |
| R34 | An INVALID timed run is re-run only for its timed stages (`--rerun-timed-only`), and only when the last record is INVALID. | `run_measured.py` docstring | Code: function `rerun_allowed` |
| R35 | A queued measured window does not start on battery. | owner item 82 | Code: `lanes.wait_ac`; preflight P3 |
| R36 | Foreign load over the machine's limit makes the timed numbers INVALID. | `preflight.py` P4; `machines.json` | Code: `preflight.check_during`, `run_measured.py` |
| R37 | Model-scored gates must record predictions with a model sha256. | `integrity.py` C5 check 19 | Code: C5 |
| R38 | Predictions must be the trained model's own, not an oracle plus noise. | rule 9 | C1 |
| R39 | An A/A control must sit within 0.25 % of 1 with CI half-width at most 0.5 %, per tier. | gate sentences of 145 and 124 | Code: `pooled_control` and the score stage (145) |
| R40 | The A/A must use the task metric, not a side measurement. | owner item 86 (lesson) | Manual check |
| R41 | Holes and groups drawn are reported and are not a criterion. | owner item 113 | Manual check (gate tables list them as "reported only") |
| R42 | Do not quote or run a CPU baseline against a GPU method, or the reverse. | section 14 | Manual check |
| R43 | A rule-9 hit in a tools module the flow imports is BROKEN unless its line is in the baseline file. | `tests/lint/rule9_imported_baseline.txt`; C1 | Code: `_imported_rule9`; test `test_playground_rule9.py` |
| R44 | Graduation of a verdict with BROKEN integrity needs the owner's recorded override. | owner items 116; `graduate_idea.py` `--owner-override` | Code: `graduate()` refuses BROKEN unless `owner_override` |
| R45 | A quick run is not a verdict. A quick ERROR blocks the idea's full run. | `lanes.py` `OK_QUICK_EXITS` | Code |
| R46 | `record_verdict.py` never runs git. It drafts entries and the main session applies them. | `tools/runq/record_verdict.py` docstring | Code (no git call); tests `tools/runq/tests/test_record_verdict.py` |

---

## 7. Worked examples (real files, numbers in %)

Each example gives the path, the verdict, the numbers, and what the files say happened next. Where a value is
computed from a recorded ratio, the computation is shown.

### Example 1. A clean-looking PASS with a hole in the integrity mark (idea 145)

- Files: `playground/_output/145_table_vs_live_occlusion/full/verdict.json`, `hardware_run.md`,
  `playground/145_table_vs_live_occlusion/...`, `winning_ideas/145_table_vs_live_occlusion/GRADUATION.md`.
- Verdict: PASS 3/3, exit 0. Gate: "for every size tier ...", criteria `median_ratio_vs_live < 1` and
  `ci_upper_vs_live < 1`.
- Numbers (from `key_metrics`):

| Tier | Median ratio | Faster than live (1 - ratio) | CI upper | Faster at upper bound | A/A ratio (off 1) | A/A half-width (limit 0.5 %) |
|---|---:|---:|---:|---:|---:|---:|
| T100k | 0.010543 | 98.9 % | 0.011101 | 98.9 % | 0.99993 (0.0066 %) | 0.0067 % |
| T250k | 0.010170 | 99.0 % | 0.010709 | 98.9 % | 1.00006 (0.0058 %) | 0.012 % |
| T500k | 0.009726 | 99.0 % | 0.010277 | 99.0 % | 0.99983 (0.017 %) | 0.066 % |

  The table is 17.9 % / 15.5 % / 28.6 % faster than the whole mesh with back-face culling only (owner item 91,
  as recorded by the main session). Its CI upper is 0.826 / 0.852 / 0.721.
- Integrity: C5 BROKEN. Reason: "model-scored gate, but no predictions with a model_sha256 were recorded"
  (`provenance.gate_spec.model_scored` is true, `provenance.predictions` is empty). Checked read-only on 2026-11-18.
- C6 REVIEW: "0 views < 256" (`provenance.units.views` is 0).
- Hardware: VALID (`hardware_run.md`, first line `# Measured run: VALID`), power AC, load 0 % to 2.3 %.
- Holes: 0 to 1.3 visible groups missing per view (of 1372 to 6889 groups). Owner item 104 accepted them.
- Outcome: graduated with `--owner-override` (`GRADUATION.md`: "Owner override: graduated although integrity is BROKEN").
  Owner item 116 records the override and that the owner confirmed it afterwards.
- Lesson: a clean verdict on hardware and costs can still carry a BROKEN mark from bookkeeping. The override is written
  into the graduation record. The table is built ahead of time from a network's answers (owner item 122(m)); the gate is flagged `model_scored`, but no predictions are recorded.

### Example 2. A FAIL 1/3 with an INVALID hardware record (idea 124)

- Files: `playground/_output/124_occlusion_visible_part_lod/full/verdict.json`, `09_summary/gate_summary.md`,
  `failure_audit.md`, `hardware_run.md`.
- Verdict: FAIL 1/3, exit 4. Gate: every tier must satisfy `median_ratio_vs_distance < 1` and `ci_upper_vs_distance < 1`.
- Numbers:

| Tier | Learned / distance (median) | Faster (-) or slower (+) than distance | CI upper | Verdict for tier |
|---|---:|---|---:|---|
| T100k | 0.8071 | 19.3 % faster | 0.8649 | pass (13.5 % faster at upper bound) |
| T250k | 1.0065 | 0.65 % slower | 1.0326 | fail (3.3 % slower at upper bound) |
| T500k | 1.0948 | 9.5 % slower | 1.1014 | fail (10.1 % slower at upper bound) |

  Learned over the constant map at T100k: 0.6219, so the learned arm is 37.8 % faster than the constant map.
- A/A: 0.99997 / 1.00029 / 1.00022 (limit 0.25 %); half-widths 0.035 % / 0.071 % / 0.044 % (limit 0.5 %). The A/A passed.
- Hardware: INVALID. The record says the load samples #42, #55 and #69 were over the 8 % limit (8.4 % to 17.3 %), during
  the train stage. Owner item 120. The timed draws were not affected (owner item 121).
- Floored views (below 40 dB, charged the full mesh's time): T100k 6.2 % / 21.9 % / 78.2 % per mesh; T250k 51.4 % to 71.3 %;
  T500k 50.0 % to 66.7 %.
- Cost: the network is 0.79 ms per view on the CPU against 0.14 ms for a full draw; it is not inside the gate.
- Failure audit: `needs_agent_audit` yes; no flags; first guess "other". The auto guess does not name the cause.
- Agent audit (owner item 121): cause training_data. Decision: REITERATE only as a new variant, waiting for the owner.
- Total time from the audit: about 16070 s (4.5 h; 9929.7 s is 61.8 % of it): training 9929.7 s, timed draw 5681.7 s.
- Lesson: a FAIL can be valid even when the hardware record is INVALID for a stage that is not timed. The record and the
  verdict are separate fields.

### Example 3. A FAIL with a reported arm faster than the gated arm (idea 122)

- Files: `playground/_output/122_occlusion_pooled_masks_async/full/verdict.json`, `08_summary/gate_summary.md`,
  `failure_audit.md`, `hardware_run.md` (VALID).
- Verdict: FAIL 0/3, exit 4. Gate: every tier satisfies `median_ratio_vs_backface < 1` and `ci_upper_vs_backface < 1`.
- Gated arm (pooled then async, over back-face culling):

| Tier | Gated ratio | CI upper | Reported "pooled only" ratio | Pooled only faster than gated by |
|---|---:|---:|---:|---:|
| T100k | 1.6292 (62.9 % slower) | 1.7437 | 1.2054 (20.5 % slower) | 26.0 % (1.2054 / 1.6292 = 0.740) |
| T250k | 1.2885 (28.9 % slower) | 1.3851 | 1.2517 (25.2 % slower) | 2.9 % (1.2517 / 1.2885 = 0.971) |
| T500k | 1.1682 (16.8 % slower) | 1.2006 | 1.1867 (18.7 % slower) | not faster (the gated arm is 1.6 % faster) |

  Note: the "pooled only" column is the one in `gate_summary.md` "Per tier, reported with the gate". The gated values are
  the medians of the gate table. The two columns use the same reference (back-face culling).
- A/A: 1.0002 / 0.9999 / 1.0000 (half-widths 0.006 %, 0.007 %, 0.003 %). Passed.
- No UNEARNED mark: the distance rule is slower than the network at every tier (`gate_summary.md` table
  "distance rule at least as fast (UNEARNED mark)": no). The mark only applies to PASS.
- Failure audit: no flags; first guess "other"; needs the agent audit.
- Agent audit (owner item 111): cause gate_baseline, then no_headroom. Async hand-off costs (about 1 % of frames take
  100 to 1000 us); on T100k_1 the network removes almost nothing (92500 of 92507 triangles drawn). Decision: DROP against
  this gate. Owner item 122(b) allowed a variant: "the pooled mask alone, gated on the whole mesh" (built as idea 155, owner item 124(f)).
- Lesson: a FAIL does not stop the reading of a faster arm. The faster arm is evidence for a new variant, not a PASS.

### Example 4. INCOMPLETE because the network decides nothing (idea 115)

- Files: `playground/_output/115_gameplay_ray_skip/full/verdict.json`, `hardware_run.md`, owner item 77 and item 80.
- Verdict: INCOMPLETE, exit 3. Detail: `BLOCKED: degenerate (before timing): T100k_1 gameplay_seed1337: the same removal on
  every view (the network's output does not depend on the view); T100k_1 gameplay_seed1337: keeps every group on every view
  (removes nothing)`.
- Numbers: "unknown" (no timing ran). Hardware: PREFLIGHT FAIL (P3 power), ran anyway (record-only default).
- Failure audit: the agent audit is needed (INCOMPLETE). The auto flags are not read for this example.
- Agent audit (owner items 80 and 77): the skip removes groups, but nodes visited fall only 0.02 % to 0.08 %; cause no_headroom; DROP.
- Lesson: a BLOCKED INCOMPLETE is decided before timing, and the guard puts the reason in the detail text. The agent
  decision on record is no headroom, not the training-data reading of the auto guess.

### Example 5. INCOMPLETE on an A/A control of the harness (idea 132)

- Files: `playground/_output/132_bucket_answer_table/full/verdict.json`, `hardware_run.md` (VALID), owner item 85, item 86.
- Verdict: INCOMPLETE, exit 3. Detail: `timed metrics missing or out of limits: idea100/T100k_1/seed1337: A/A ratio 0.98833
  outside 1 +- 0.0025; idea100/T100k_1/seed2024: A/A ratio 1.00288; idea100/T100k_2/seed2024: A/A ratio 1.00525;
  idea100/T100k_2/seed7: A/A ratio 1.00580; ...`.
- Size of the misses: 0.98833 is 1.17 % from 1; 1.00288 is 0.29 %; 1.00525 is 0.53 %; 1.00580 is 0.58 %. The limit is 0.25 %.
- Audit (owner item 86): the A/A was put on the network's CPU decision time, whose rounds spread 33 % to 56 %. 32 of 57 units
  missed it. Cause harness_bug; the idea itself would DROP (decision cost about 55 ns per frame against 147 us for the network).
  No re-run: a fixed A/A would only turn the INCOMPLETE into a FAIL.
- Lesson: an A/A on a side measurement can block a gate that the task metric would pass. Put the A/A on the task metric.

### Example 6. PASS by the rule that is not a win (idea 140)

- Files: `playground/_output/140_tiled_light_lists_counted/full/verdict.json` (PASS 3/3, exit 0), `11_summary/gate_summary.md`,
  owner items 95 and 97.
- Gate ratios: 0.3860 / 0.3986 / 0.4026 (the learned arm is 61.4 % / 60.1 % / 59.7 % faster than the exact build). CI upper
  0.3869 / 0.3998 / 0.4038.
- Integrity: C5 OK (108 predictions recorded). Hardware: VALID.
- The gate was copied from idea 106. It leaves the inference out.
- Counted reading (owner item 97): fp32 learned build 3.37 times the exact build (237 % slower); fp16 about 3.45; int8 about
  2.45; a small network 1.03 / 1.05 / 1.05 (3 % to 5 % slower); the table 0.929 / 0.970 / 0.928 (7.1 % / 3.0 % / 7.2 %
  faster), CI upper 0.984 / 1.013 / 0.980. The table serves only 5 % to 18 % of the held-out views.
- Audit: 12 counted-loss flags; cause inference, with gate_baseline underneath; decision DROP; "PASS by the rule, not a win".
- Lesson: a PASS verdict and a DROP decision can both be right. The gate passed, the reading closed the idea.

### Example 7. A PASS marked UNEARNED (idea 125)

- Files: `playground/_output/125_occlusion_live_cache_rebuilt/full/verdict.json` (PASS 3/3), owner items 101, 102, 115, 116.
- Gate ratios vs the whole mesh: 0.8431 / 0.8708 / 0.7471, so 15.7 % / 12.9 % / 25.3 % faster. CI upper 0.8588 / 0.8843 / 0.7580.
- Detail: `... UNEARNED (verdict kept): T100k: the constant mask (0.2473 of the full draw) is at least as fast as the live arm (0.8431); ...`.
  The constant mask is 24.7 % of the full draw; the live arm is 84.3 % of it. So the network's per-view decision earns nothing here.
- Integrity: C5 BROKEN (no predictions with `model_sha256`). Hardware: VALID.
- Outcome: graduated with the owner's override (item 116). The owner confirmed afterwards. Item 115 had decided "graduate" before.
- Lesson: the UNEARNED mark is a note; the verdict stays PASS. It still needs the owner's read before graduation.

### Example 8. A FAIL whose detail text carries a PASS mark (idea 109)

- Files: `playground/_output/109_shadow_caster_culling/full/verdict.json` (FAIL 0/3, exit 4); owner items 108, 109, 115.
- Gate ratios vs light frustum: 1.3346 (33.5 % slower) / 0.9884 (1.2 % faster) / 1.1852 (18.5 % slower). CI upper 1.3898 / 1.0224 / 1.2424.
- Detail text (verdict): "... 0/3 pass; Gate REDESIGNED ... UNEARNED PASS, recorded with the verdict kept: T100k: the constant
  ablation (0.9776) is at least as fast as the network (1.3346) ...". The text is from an earlier run. The summary stage was
  re-run after a crash fix (owner item 109), and the word "UNEARNED PASS" was left in the detail of a FAIL.
- Integrity: C5 BROKEN (no predictions). The lineage builder maps only PASS plus "unearned" (FAIL is not affected).
- Owner item 115 changed the decision: fix and re-run as a new variant.
- Lesson: a re-run of one stage can leave the older text in the verdict. Read the detail and the stage summary together.

### Example 9. A pre-check FAIL with no timing (idea 04)

- Files: `playground/_output/04_free_oriented_split_family/full/verdict.json` (FAIL, exit 4, no passed or total).
- Detail: `stopped early: G1: mean free-oriented headroom 0.969 % < 1.0 %; nothing to learn`.
- Integrity: C5 check 17 applies (early FAIL). The rows check does not apply.
- Owner item 117: DROP (no headroom); the agent audit found the oracle room below the 1 % floor. The owner's list of
  near misses includes this idea.
- Lesson: a pre-check FAIL is a real FAIL with exit 4, and it costs seconds, not hours.

---

## 8. Checklist

Use this list for one idea, from a finished run to its outcome.

1. [ ] Confirm the gate is in the README and the plan (section 2) and was fixed before the first full run (R4).
2. [ ] Confirm the gate is DECLARED. If the config has `gate.declared` = `false`, or its text says PROPOSED (idea 131), the owner has not
       declared it yet; no full run.
3. [ ] Confirm `Pipeline(gate=...)` and `GateSpec` agree: the quantifier phrase is copied verbatim from the gate sentence (R9).
4. [ ] Confirm every criterion and unit count matches the sentence (min_units, tiers, seeds, mesh count).
5. [ ] Confirm the baseline is named in the sentence and `GateSpec.baseline`, is timed the same way, and uses the same device path (R26).
6. [ ] Confirm every cost of the method is inside the timed or counted line: inference, lookup, cache upkeep, hand-off, decision, draw (section 5.5).
7. [ ] Confirm every learned network runs on the GPU or has a declared `cpu_network_work` reason (R23, R24).
8. [ ] Confirm the pins are filled and current (`lanes` check_pins; R32).
9. [ ] Run the pre-run integrity check (static set). It must not be BROKEN.
10. [ ] Run a quick run and read its failure audit. It must not be ERROR (R45, R28).
11. [ ] Read the pre-check room in %. Under about 2 %: at rest, do not run (R29).
12. [ ] Run the full run on AC power with the hardware record (R35, R33). Use `NOSP_MEASURED_ENFORCE=1` only for a timing-only idea you have decided to enforce.
13. [ ] Read `verdict.json`: `mode` is `full`, `provenance` is present, `exit_code` matches the launcher.
14. [ ] Read `hardware_run.md`: the first line says VALID. If INVALID, mark the verdict not clean.
15. [ ] Read `failure_audit.md`: needs yes means the agent audit comes next (R30).
16. [ ] Run the full integrity check and read C5, C6 and C7. BROKEN means UNTRUSTED.
17. [ ] For a PASS: check the reported arms (any arm at least as fast as the gated arm?) and whether the win is real (section 5.4).
18. [ ] For a PASS that is clean and whose integrity is not BROKEN: check with `graduate_if_clean.py <idea>`, then graduate with `graduate_idea.py --evidence "..."`, then add `graduated` in `doc/ideas/catalog.json`, regenerate the docs, and tell the owner.
19. [ ] For a PASS that is not clean: report to the owner first.
20. [ ] For a FAIL: read the agent audit and record DROP, REITERATE (new variant folder) or RE-RUN ONLY in the catalog note and the todo entry. Delete the pending file.
21. [ ] For INCOMPLETE or BLOCKED: fix the named reason (section 9), quick run, full run.
22. [ ] For ERROR: read the crash text, or the integrity reason in `detail`; fix; re-run.
23. [ ] Never edit a winner or re-run it without the owner's yes (R21). Between a full run and the owner's decision on it, the idea's code, config and tool are not edited.
24. [ ] Apply the record draft (`record_verdict.py` without `--dry-run`) and commit with the title it prints (R46).

---

## 9. Common mistakes and their fix

| Mistake | What the files record | Fix |
|---|---|---|
| Gate sentence and spec disagree on the unit or quantifier | C4 BROKEN; fixtures `any_vs_every` in `tests/lint/fixtures/integrity/` | Copy the quantifier phrase verbatim; set the spec's quantifier to match the sentence |
| Direct `ctx.decide(...)` in a stage | C4 BROKEN (fixture `direct_decide`) | Use `ctx.decide_gate(GATE_SPEC.evaluate(rows))` |
| A function named `decide` that is not a verdict | Idea 131's quick run ended ERROR from a false alarm (owner item 103). The reuse test was named `decide`; renamed to `reuse_decision` | Rename the function; the check matches any call named `decide` |
| `%errorlevel%` inside a `( )` block in the launcher | C2 BROKEN (fixture `block_errorlevel`); the expansion returns 0 on FAIL | Use the `goto` form shown in `playground/145_table_vs_live_occlusion/run_all.bat` |
| Pin helper filled the wrong `tool_sha256` | Owner item 81: idea 130's quick run ERROR; the queue check passed the same wrong value | Fix the helper (a `tool_sha256` takes its sibling `tool` first); re-pin the one line |
| Pin file empty or stale | Queue BLOCKED; owner item 81 and item 100 (re-pinned after a self-check fix) | Run the pin tool; re-run after the tool is rebuilt |
| Wrong test data inside a tool self-check | Owner item 100: idea 124's quick run ERROR on a self-check whose data was wrong | Fix the test data, rebuild, re-pin; the run logic is not changed |
| Wiring bugs between flow and tool | Owner item 105: idea 126 quick run had three bugs (bucket file layout, per-frame means parsed as integers, a 0 ns GPU time refused) | Make the flow and the tool agree; re-pin the config |
| An old verdict left after a stage crash | Owner item 109: a summary crash left the older verdict in place; the summary stage was re-run | After any stage fix, re-run from that stage (`--from`), then confirm `verdict.json` time and provenance |
| A/A on a side measurement, not the task metric | Owner item 86: idea 132 INCOMPLETE on a decision-time A/A with 33 % to 56 % spread | Put the A/A on the task metric with enough rounds |
| Counted gate instead of measured time | Owner items 97 and 117: idea 65's counted bunny pass is 18 % slower when priced with measured times | Measure the time, or count every cost including inference |
| Inference on the CPU from Python | Owner item 117: ideas 120 and 102 lose to their own CPU ONNX inference from Python, 5 to 40 times the work they save | Move the network to the GPU or a native path; declare any CPU path |
| Gate that tests a learned path that never fires | Failure audit `path_share` flag (`harness_bug`); owner item 76 | Check the routing rule; the flag is the first signal |
| First guess taken as the decision | `failure_audit.py` says it never decides; the read-only agent audit does (owner item 76) | Read the flag against the code before a DROP or REITERATE |
| Quick run used as a result | Rule R5 (PLAYGROUND_RULES section 5) | Only full runs go into READMEs and todo entries |
| Editing a winner | Rule R21; owner item 112 | Create a variant folder; ask the owner with the four-option question |
| "No preference" taken as a yes | Owner item 116 (lesson recorded): a no-preference answer is not a yes for anything touching a winner | Wait for an explicit yes |
| Verdict from an earlier code | C5 check 6 BROKEN (`flow_sha256` differs) | Re-run the full flow |
| Binary rebuilt after the run | C5 check 15 BROKEN ("binary ... was rebuilt after the run") | Re-run the full flow |
| Pass with no catalog or todo entry | Owner item 96: workers did not add catalog entries for 139 and 140; the lineage graph was stale (owner item 106) | Add the catalog entry and the todo tick; rebuild the lineage |
| Graph shows a PASS from an invalid run | Owner item 106: idea 142's PASS was shown from its verdict file, but the run was not valid (owner item 75) | Read the integrity mark, not only the verdict word |
| Verdict and todo disagree | Owner item 118 (finding a): ideas 23 and 24 verdicts show PASS while the todo lines still say FAIL; owner item 122(c): the verdict files stand | Make the todo tick match the verdict; the verdict stands unless re-run |

---

## 10. Symptom, verdict and next step

| Symptom (what you see) | Verdict and exit code | Next step |
|---|---|---|
| The launcher prints an integrity BROKEN line before any stage | ERROR, 1 (`verdict.superseded-*.json` kept) | Fix the named check: C1 pattern, C2 launcher, or C4 decide call; re-run |
| `stopped early: G1 ...` | FAIL, 4 | Pre-check: nothing to learn. Read the audit; DROP or variant |
| `BLOCKED: degenerate (before timing): ...` | INCOMPLETE, 3 | Fix the network's training data or labels; quick run; full run |
| `BLOCKED (early guards, before any GPU timing): ...` | INCOMPLETE, 3 | Fix the named guard |
| `not pinned yet ...` or `tool_sha256 is empty ...` | INCOMPLETE, 3 | Pin the config; re-run |
| `... is not built; build it with ...` | INCOMPLETE, 3 | Build the tool; pin it; re-run |
| `tiers short of meshes ...` | INCOMPLETE, 3 | Restore the missing meshes (idea 96 and idea 95 outputs) |
| `the GPU must be the RTX 3080` | INCOMPLETE, 3 | Run on the registered machine with the registered GPU |
| `BLOCKED: A/A ...` or `pooled A/A control failed ...` | INCOMPLETE, 3 (after timing) | Fix the harness noise on the task metric; re-run |
| `timed metrics missing or out of limits: ...` | INCOMPLETE, 3 | Same as A/A: read which unit; fix the harness |
| `the gate is not declared in configs (gate.declared)` | INCOMPLETE, 3 (summary stage) | Owner declares the gate; then set `gate.declared`; the summary of a DECLARED gate decides (idea 149 is DECLARED now) |
| `only N/M rows measured; an incomplete gate cannot pass` | FAIL, 4 (from `GateSpec.evaluate`) | Check why rows are missing; a flow should stop earlier with INCOMPLETE (O5) |
| `required unit(s) not measured` | FAIL, 4 | Measure the required unit |
| `every ... must satisfy ...: N/M pass` with some units failing | FAIL, 4 | Failure audit; agent audit; DROP, REITERATE or RE-RUN ONLY |
| PASS 3/3, hardware INVALID | PASS, 0 (not clean) | Report to the owner first; do not graduate without the owner |
| PASS, detail says `UNEARNED` | PASS, 0 (unearned) | Report; the reported arm is faster than the gated one |
| PASS, integrity C5 BROKEN (no predictions) | PASS, 0 (UNTRUSTED in compare) | Graduate only with the owner's override; or re-run with predictions recorded |
| PASS, but the counted cost loses | PASS, 0 (PASS by the rule) | Agent audit; DROP is the usual decision |
| FAIL, failure audit "first guess other" | FAIL, 4 | Still needs the agent audit (FAIL always needs it) |
| FAIL, hardware INVALID | FAIL, 4 (valid decision; record says INVALID) | Note in the catalog; a timed-only re-run is allowed for an INVALID record |
| `NOT_IMPLEMENTED` (no `run_flow.py`) | NOT_IMPLEMENTED, 3 | Write the flow or keep as a stub |
| `ERROR` with `FLOW FAILED` | ERROR, 1 | Read the stderr; fix the step; re-run |
| `ERROR` with `no stage decided a verdict` | ERROR, 1 | A stage must return `ctx.decide_gate(...)` |
| Quick run ERROR | (quick) ERROR, 1 | The queue blocks the full run; fix and re-run quick |
| Quick run PASS | (quick) PASS, 0 | Not a result (R5); queue the full run |
| Queue says `BLOCKED: CPU network work` | (no verdict) | Declare `cpu_network_work` with a reason, or move the network to the GPU |
| Queue says `BLOCKED: pin is stale` | (no verdict) | Re-pin the config |
| Queue pauses with AUDIT PAUSE | (no verdict yet) | Read the audit; record; delete `AUDIT_PENDING.json` |
| `compare_all` shows `UNTRUSTED (FAIL)` | FAIL, 4 (not trusted) | Integrity BROKEN; read C5 reason; re-run or override |
| C7 REVIEW: stale stage folder | none | Delete the old folder by hand |
| C6 REVIEW: views below 256 | none | Check the view count recorded in `units` |
| C5 REVIEW: cosmetic override | none | The owner decides whether the cosmetic change may pass |
| Winner needed a change | none | Ask the owner; variant folder otherwise |

---

## 11. Open points

These are places where the files disagree, where a rule has no code, or where a number was found but not confirmed.

| # | Point | Evidence | What to do |
|---|---|---|---|
| O1 | `decorative-training` is a warning in the lint test but BROKEN in the integrity check (C1). | `playground/_shared/rule9_patterns.py` `WARNING_RULES`; `tests/lint/test_playground_rule9.py` header ("warning only"); `integrity.check_no_fake_data` adds decorative hits to `found`; `PLAYGROUND_RULES.md` section 10 table says C1 BROKEN includes "a trained model whose outputs nothing reads". | Decide which one is the rule and align the other. |
| O2 | The clean-PASS rule allows integrity REVIEW (it says "integrity not BROKEN"), but the owner's wording in item 122(i) says "integrity mark" (any mark). | `playground/PLAYGROUND_RULES.md` section 11; owner_decisions item 122(i). | Confirm which the owner means. |
| O3 | Who may declare a gate. Some gates are declared by the owner (124 "DECLARED ... by the owner"), some by the main session (145 "declared 2026-11-17 by the main session"). Rule 4 does not name the declarer. | `playground/_output/124.../verdict.json`; `playground/_output/145.../verdict.json`; `playground/PLAYGROUND_RULES.md` section 4. | Write the declarer into rule 4 or into the gate config. |
| O4 | The failure-breakdown section is required for FAIL and BLOCKED, but no current summary has it (0 files under `_output/*/full/`), and `integrity.py` does not call `check_summary`. The docstring of `failure_breakdown.py` says "to be called ... by the owner's later edit". | `playground/_shared/failure_breakdown.py` docstring; search of `playground/_output/*/full` on 2026-11-18. | Owner's edit: wire `check_summary` into the integrity checks, or accept it as manual. |
| O5 | `GateSpec.evaluate` returns FAIL (not INCOMPLETE) when rows are fewer than expected. The rule says an incomplete gate is INCOMPLETE. | `playground/_shared/gate_spec.py` `evaluate` lines "need_rows"; `PLAYGROUND_RULES.md` section 2 (INCOMPLETE meaning). | Flows must check counts first (idea 145 does). Decide if `evaluate` should return INCOMPLETE. |
| O6 | The static pre-run check does not include C5, C6 or C7. A verdict from older code is only found later (compare or manual). | `integrity.STATIC = ("no-fake-data", "launcher", "verdict-matches-gate")`. | Keep as is, or add C5 to the pre-run set. |
| O7 | "Exactly one stage decides" is not checked by code. The engine uses the last `_decision` it finds. | `pipeline.run` line `decision = outputs.get("_decision", decision)`; rule 8 text. | Add a count check in C4 or the engine. |
| O8 | The "about 2 % room, do not run" rule has no pre-run code. The failure audit applies 2.0 % after a run (`NO_HEADROOM_PCT`); G1 in idea families uses 1.0 %. | `PLAYGROUND_RULES.md` section 14; `family_root.py` line 46; `failure_audit.py` `metric_flags` section 6. | Owner decision on one number, then one code path. |
| O9 | The P4 default load limit: the preflight docstring says 15 %, the code default is 8.0, and the machine rows are 8 (AMD laptop) and 15 (Intel laptop). | `tools/bench/preflight.py` docstring line 21-23 and line 62; `.ignore/benchmark_results/machines.json` lines 20 and 47. | Fix the docstring to name the machine row as the source. |
| O10 | A `model_scored` gate with no predictions is BROKEN. Many table and culling gates (124, 122, 125, 139, 145) carry `model_scored = true` although no learned model is evaluated at run time. | `integrity.py` C5 check 19; the spec values in each verdict's `provenance.gate_spec`; owner item 116 (bookkeeping gap). | Set `model_scored` only where a model's predictions are scored, or record the predictions. |
| O11 | A `model_sha256` can be a label such as `best-constant:<arm>:<threshold>`. C5 checks only that the field is truthy. | `playground/_shared/family_root.py` line 388; `integrity.py` line 403. | Require a file hash or a registered label. |
| O12 | `BLOCKED` is not a verdict word, but `failure_audit.py` lists it in `needs_agent_audit`. | `tools/runq/failure_audit.py` line 199; `PLAYGROUND_RULES.md` section 2 (verdict list). | Remove it, or document the detail-prefix use. |
| O13 | `tools/runq/graduate_if_clean.py` decides a clean PASS, and `lanes.graduate_check` runs it after each full PASS (it applies only with `--auto-graduate`). Its `arms` check reads a verdict field `unearned` that no flow writes, so every PASS reads "cannot tell" and is not clean; the UNEARNED mark is only text in `detail`. The cost reading is manual. | `tools/runq/graduate_if_clean.py` `check_arms`; `tools/runq/lanes.py` `graduate_check`; `tools/docs/build_idea_lineage.py` lines 70-73. | Write the `unearned` field in a shared helper (O14), or let the check read the detail text; the owner decides which. |
| O14 | The `UNEARNED` mark is written by each flow's own code, not by a shared check. Some flows have it, others do not. | Files listed in section 5.4 (125, 122, 109 and others). | Move the mark to a shared helper if it is a rule. |
| O15 | Idea 109's FAIL verdict still carries the text "UNEARNED PASS" in its detail. | `playground/_output/109_shadow_caster_culling/full/verdict.json` detail. | Re-write the summary (owner decision) or leave a note. |
| O16 | Idea 145's C6 REVIEW (0 views) is caused by `units.views` = 0 in provenance, which comes from `ctx.p.get("views")`. Other verdicts show `views: null`, so C6 skips them. | `pipeline.py` `_provenance` line 588; verdict files of 145 (0) and 124 / 122 / 125 (null). | Record the real view count in every flow. |
| O17 | The GateSpec `required_units` edge: with quantifier `every` and every row a required unit, the rest is empty and the quantifier passes; the decision then rests on the required units only. | `gate_spec.py` `evaluate`: `q_ok = rest_passed == len(rest)`. | Keep in mind when writing a spec; not seen in a real verdict. |
| O18 | Rule R27 (30 min per network stage) and R28 (quick audited before full) have no code. | `PLAYGROUND_RULES.md` section 14; grep of `tools/runq` and `playground/_shared`. | Manual check, or a code guard. |
| O19 | A machine that is not a row of `machines.json` gets the code default limit (8.0) and a P1 WARN; the default is not the same as the registry row of the other laptop (15). The limit is therefore a per-machine setting, and an unlisted machine has no reviewed limit. | `tools/bench/preflight.py` `load_limit`, `DEFAULT_MAX_CPU_LOAD`, P1 in `run_checks`; `.ignore/benchmark_results/machines.json` lines 20 and 47. | Owner decision: register a machine before citing its numbers (the registry comment says so). |
| O20 | Lane B measured-window results and "record-only" default: a playground run with INVALID hardware keeps its own exit code. The queue therefore can record a FAIL that was measured under load. | `tools/bench/run_measured.py` docstring; `playground/run_measured.bat`. | Owner decision: enforce for timing ideas (`NOSP_MEASURED_ENFORCE=1`). |
| O21 | Owner items 116 and 122 say a decision with "no preference" is not a yes; the graduation tool accepts an override string with no check that the owner gave it. | `tools/docs/graduate_idea.py` `--owner-override` (a free-text reason); owner items 116, 122. | Manual check: keep the owner's answer with the record. |

Not verified in this chapter:

- The integrity result of every idea (only the examples listed in section 7 were read, with `check_verdict_is_legitimate` and
  `check_verdict_is_not_trivial`, on 2026-11-18; C1, C2, C4, C3 and C7 were not run on them).
- The tests named in section 6 were not run.
- The text of `plan_*.md` files named in gate notes was not read.
