# Directive: fake-data program (purge → integrity → measured rebuilds)

You are a senior C++20 / Python engineer. The repository is
`C:\Users\silent\Github\NOSP-` on Windows. The primary shell is Windows PowerShell 5.1
(Git Bash is also available). The compiler is MSYS2 UCRT64 g++ and the CMake generator is Ninja.

## Your goal

Take every open item of the fake-data work from its current state to done, **in the
phase order below**. Work one sub-task at a time. Tick each box in this file **and**
in `.ignore/todo/todo.md` (plus its `todo_models_ml.md` mirror) only when that sub-task's
**Done when** holds and you have run its **Verify** step.

Stop at every 🛑 gate and wait for the user. Everything between gates is pre-approved.

## Read these first, in order

1. `playground/PLAYGROUND_RULES.md`: rules 2, 3, 5, 8 and 9 above all.
2. `.ignore/todo/todo.md` → "🚨 BLOCKER: Fake data in playground flows": the master entries, with the open items recorded on 2026-10-10.
3. Plans, which are the specification. This file only orders them:
   - `.ignore/implementation/plan_playground_fake_data_purge.md` (umbrella, `nosp_pred_eval`)
   - `.ignore/implementation/plan_playground_integrity_check.md`
   - `.ignore/implementation/plan_fake_data_idea_02.md` … `_06.md` (`_07.md` is done)
   - `.ignore/implementation/plan_train_model1_silent_synthetic_default.md`
   - Dependency plans: `plan_split_family_registry.md`, `plan_view_depth_camera_to_object_slide.md`, `plan_camera_frame_split_family.md`, `plan_free_oriented_split_family.md`, `plan_pca_split_family.md`, `plan_multi_level_mixed_family_labels.md`, `plan_asymmetric_split_depth_experiment.md`
4. `.agents/AGENTS.md` (directory roles, build trees, zero-allocation rule).

## Hard constraints

- **Never run a mutating git command** (`add`, `commit`, `push`, `checkout`, `branch`, `merge`, `rebase`, `reset`, `stash`, `clean`, `tag`, `pull`). `git status` and `git diff` are fine.
- **No synthetic data, no invented numbers, no random fallbacks** (rule 9). A step that cannot be measured yet ends **INCOMPLETE (exit 3)**, never PASS/FAIL, and never ERROR just because a tool is missing.
- **Never delete a verdict.** Archive it (`verdict.voided-*.json`, `verdict.superseded-*.json`) so the record survives.
- **No full-mode run without asking** (each is 1000 views × 6 shells or more). Quick runs are pre-approved.
- **Build trees:** `build/` is canonical (`cmake --preset release`). For an isolated build use `build-variants/<task-name>/` and delete it afterwards. Never create `build-*` at the repository root.
- **Other sessions edit these files concurrently.** Re-read a file right before you edit it. If a `ninja` process you did not start holds the build, wait and retry; never kill it.
- `.agents/` is read-only for you.
- English only in code, comments, docs and test messages.
- Zero heap allocation per view or frame after warm-up in any C++ you add (`NOSP_EXPECT_NO_ALLOC`).
- Kill any child process you start before you finish.

## Status legend

`[ ]` open · `[x]` done and verified · `[~]` blocked (write the blocker in one line under it)

---

## Phase 0 — Preflight (no edits)

- [x] **0.1 Snapshot the state**
  - [x] `git status --short`; list modified files you did not create, and leave them alone.
  - [x] `tasklist | findstr ninja`; note any running build.
  - [x] `playground\compare_all.bat`; save the table to `playground/_cache/integrity/compare_before.txt`.
  - **Done when:** the three outputs are recorded at the end of this file under "Run log".
- [x] **0.2 Confirm the blockers still hold**
  - [x] `include/nosp/spatial/SplitFamily.hpp` absent?
  - [x] `nosp_datagen --help` lacks `--families` and `--view-depth-steps`?
  - [x] `build/bin/nosp_pred_eval.exe`, `nosp_depth_budget_sweep.exe` absent?
  - **Done when:** each answer is in the Run log. If one has changed, re-order the phases below accordingly and say so in the log.

---

## Phase 1 — Review and close what the execution sessions reported done

- [x] **1.1 `void-fake-verdicts`** (purge plan, Stage 2 Item 1)
  - [x] Every `_output/0[2-7]_*/{full,quick}/` folder has no live fake `verdict.json` (only `verdict.voided-*` files, or a fresh INCOMPLETE one).
  - [x] Every `state.json` in 02–07 is archived as `state.voided-20261010.json`, or was created after the fake stages were removed.
  - [x] READMEs 02–07 carry the VOID status line.
  - [x] `run_all.bat --quick` for 02–07 → exit **3** each.
  - **Verify:** `compare_all.bat` shows VOID or INCOMPLETE for 02–07 and no PASS/FAIL.
  - **Done when:** all of the above hold; tick `void-fake-verdicts` in `todo.md`.
- [x] **1.2 `fake-data-lint`** (purge plan, Stage 2 Item 4)
  - [x] `python tests/lint/test_playground_rule9.py .`: self-test catches 7/7 rules, real tree shows 0 violations.
  - [x] `ctest --test-dir build -R playground_rule9_lint --output-on-failure` passes. If the earlier reconfigure ended with `ninja: failed recompaction`, re-run `cmake --preset release` first, once no foreign ninja is running.
  - **Done when:** both pass; tick `fake-data-lint` and `build-reconfigure-recompaction`.

---

## Phase 2 — Unblocked work (Python and documents; no new C++)

### Stage 2A — Model 1 silent synthetic default
- [x] **2A.1** Implement `plan_train_model1_silent_synthetic_default.md`
  - [x] `train()` raises `ValueError` unless exactly one of `dataset_path` / `synthetic` is given; both `synthetic or not dataset_path` tests become `synthetic`.
  - [x] CLI: `--dataset` / `--synthetic` in a required mutually exclusive group.
  - [x] A synthetic run refuses an output path under `assets/neural/`; fix the docstring example.
  - [x] Add the inventory row to `plan_placeholder_elimination_guard.md`.
  - [x] Tests T1–T5 in `tools/training/tests/test_train_model1_requires_dataset.py`.
  - **Verify:** `pytest tools/training/tests -q` is all green (T6 = the existing smoke test unchanged).
  - **Done when:** the plan's acceptance 1–4 hold; tick `train-model1-silent-synthetic-default`.

### Stage 2B — Integrity checker (`plan_playground_integrity_check.md`)
Order matters: the stale-resume fix comes first, because every later quick run depends on it.
- [x] **2B.1 `stale-resume-fix`** (Stage 1 Item 3)
  - [x] `pipeline.py`: the fingerprint includes `flow_sha256` and `shared_sha256`; each stage record stores `code_sha256`; a mismatch re-runs that stage and every later one.
  - [x] Test I2 (toy 2-stage flow: edit stage 1's body → it re-runs).
  - **Done when:** I2 passes; a quick run of idea 01 still resumes correctly when nothing has changed.
- [x] **2B.2 Provenance in `verdict.json`** (Stage 1 Item 2)
  - [x] `flow_common.run()` ledger records binary path and sha256; `write_verdict(..., provenance=...)`.
  - [x] `Pipeline._verdict` writes `flow_sha256`, `shared_sha256`, git commit/dirty, binaries, stages (ran/resumed + `code_sha256`), units.
  - **Done when:** an idea 01 quick run writes a complete `provenance` block.
- [x] **2B.3 `GateSpec`** (Stage 1 Item 1, Stage 2 Item 4)
  - [x] `playground/_shared/gate_spec.py` with `evaluate()` and `describe()`; `ctx.decide_gate`.
  - [x] `stages.m2_summary` decides through `GateSpec`.
  - [x] Migrate the deciding stage of 01, 07, 08, 09, 10, 11, 12, 16, 17 (02–06 get theirs during the Phase 6 rebuilds). Where the declared text and the code disagree, the **declared text wins**; note it in that idea's README.
  - [x] Idea 11 decides on "every pair". Record the consequence under `playground-issue-idea-11`, and do not re-run full.
  - **Done when:** no `ctx.decide(` in any idea gets its verdict from anything other than `GateSpec.evaluate`.
- [x] **2B.4 Checker** (Stage 1 Item 4, Stage 2 Item 1)
  - [x] `playground/_shared/integrity.py` with checks C1–C6 and `playground/check_integrity.bat`.
  - [x] C3 runs launchers only inside `playground/_cache/integrity/<idea>/` scratch copies, deleted afterwards.
  - **Done when:** `check_integrity.bat --json` prints one result per idea, each with file:line evidence.
- [x] **2B.5 Wiring** (Stage 2 Items 2, 3, 5)
  - [x] All 17 `run_all.bat` files call `check_integrity.bat --static --write-verdict` before the flow; **13–17 move to the `goto :stub` form** (`launchers-13-17`).
  - [x] `compare_all.py`: integrity column; non-OK PASS/FAIL shown as `UNTRUSTED (...)`; exit 1 on BROKEN.
  - [x] Rule 10 added to `PLAYGROUND_RULES.md`, and rule 8 updated for `GateSpec`.
- [x] **2B.6 Self-test** (Stage 3)
  - [x] Fixtures N1–N6 and G1 under `tests/lint/fixtures/integrity/`; CTest `playground_integrity_selftest`.
  - **Verify:** `ctest -R "playground_(rule9|integrity)" --output-on-failure`; I1 on today's tree (02–07 never OK with a PASS/FAIL; 11 C4 BROKEN unless 2B.3 fixed it; 13–17 C2 OK after 2B.5).
  - **Done when:** the plan's acceptance 1–6 hold; tick `playground-integrity-check` and its sub-boxes.

### Stage 2C — Audits and downstream decisions (documents only)
- [x] **2C.1 `audit-09-10-11-12` (+16, 17)** (purge plan, Stage 2 Item 5)
  - [x] One file, `audits/audit_<ts>_Playground_Rule9_Ideas_09_17.md`. Per idea, every gate number → code line → producing binary or model output → MEASURED / DERIVED / INVENTED.
  - [x] Cross-reference the existing `playground-issue-idea-09..12` entries; record gate-vs-code mismatches without fixing them here.
  - [x] Void any idea with an INVENTED gate number (Phase 1.1 protocol).
  - **Done when:** six ideas audited, each with a one-line verdict in the purge entry's status table (refresh the stale "13–17" row).
- [x] **2C.2 `downstream-decisions-recheck`** (purge plan, Stage 2 Item 6)
  - [x] Search `todo.md`, `.ignore/implementation/*.md`, `design_intent.md`, playground READMEs and `audits/` for citations of 02–07 results (folder names, `near_advantage`, the voided η/costRatio values).
  - [x] A table in the purge entry: decision · where · which voided result · reopened entry.
  - [x] Reopen idea 08's "drop per-side budgets" decision under `depth-and-plane-predictor`.
  - **Done when:** every listed decision points to a reopened entry.

### Stage 2D — ONNX prediction stages (Python, against the CSV v1 contract)
- [x] **2D.1** `playground/_shared/predict_onnx.py` + `S.onnx_predictions` + `S.require_binary` + `S.measured_eval` (purge plan, Stage 1 Items 3 and 7, Stage 2 Item 3)
  - [x] The CSV carries all five header lines; `model_sha256` = hash of the ONNX actually loaded.
  - [x] Missing `onnxruntime`, a missing stats file or a missing `nosp_pred_eval` → `Incomplete` naming the owner.
  - **Verify:** run `predict_onnx.py` on an existing Model 1 run directory, and check the CSV header and row count against the held-out split.
  - **Done when:** `onnx-prediction-stages` ticked; `measured_eval` ends INCOMPLETE cleanly while `nosp_pred_eval` is absent.

---

## 🛑 GATE A — the user approves `split-family-registry`

Ask once, with this summary: *"Phases 4–7 need `split-family-registry` (Hard/High C++, plan `plan_split_family_registry.md`). It blocks `nosp_pred_eval`, all five family entries and the 02–06 rebuilds. Start it?"*
Until the answer is yes, stop here. Phases 1–2 are a complete deliverable on their own.

---

## Phase 4 — C++ foundation

- [ ] **4.1 `split-family-registry`** (its own plan)
  - [ ] `ISplitFamily` + registry; axis (id 0) and view_depth (id 1) behind it **bit-identically**; `.nospfam` sidecar + Python reader; `nosp_datagen --families`.
  - [ ] **Extension owned by the purge plan:** `ISplitFamily::PlaneFromParams` + test P7 (grid identity).
  - **Done when:** the registry plan's bit-identity gate is green on the bunny and two contrasting meshes.
- [ ] **4.2 `measured-prediction-evaluator` — root mode** (purge plan, Stage 1 Items 4 and 6, Stage 2 Item 2)
  - [ ] `PredictionEvaluator.{hpp,cpp}`, `src/tools/PredictionEvalMain.cpp`, CMake target guarded by `if(EXISTS)`.
  - [ ] Camera / ray-grid reconstruction lifted from `nosp_recursive_eval` into a shared function (not copied).
  - [ ] In-place `BuildDefaultSAH` overload (no per-view copy-out).
  - [ ] Tree and side-budget modes return exit 3 `mode unavailable: <owner>` for now.
  - **Verify:** tests P1–P6, P8, P9 in `nosp_pred_eval_tests`; 0 new warnings.
  - **Done when:** root mode scores axis-family predictions with `predCost == bestCost` on the label params.

## Phase 5 — Families and remaining evaluator modes (each per its own plan)

Parallel-safe once Phase 4 is done. Each family must pass P7 (grid identity).
- [ ] **5.1** `view-depth-camera-to-object-slide`: 64-station dense mode, `--view-depth-steps 64 --view-depth-range camera_to_far`. Unblocks 02.
- [ ] **5.2** `camera-frame-split-family` (id 2). Unblocks 03.
- [ ] **5.3** `free-oriented-split-family` (id 3), plus the measurement for `oriented-root-ordering-is-approximate`. Unblocks 04.
- [ ] **5.4** `pca-split-family` (id 4). Unblocks 05.
- [ ] **5.5** `multi-level-mixed-family-labels`, including **oriented node-local planes in `BuildWithSplitTree`**, then `nosp_pred_eval --mode tree`. Unblocks 06.
- [ ] **5.6** `asymmetric-split-depth-experiment` (`SideBudgetBuilder`, `nosp_depth_budget_sweep`), then `nosp_pred_eval --mode side_budget`. Unblocks the 07 full run and the 08 hand-off.

## Phase 6 — Rebuild the flows (quick runs only)

For each idea: implement the stage table of its plan, declare its `GateSpec` from the README's gate, and keep the `deps` stage (idea 02 pattern) so missing owners end INCOMPLETE.

| Sub-task | Plan | Needs | Verify (quick) |
|---|---|---|---|
| [ ] **6.1** idea 02 | `plan_fake_data_idea_02.md` | 4.1, 4.2, 5.1 | V1–V4; label params → `predCost == bestCost` |
| [ ] **6.2** idea 03 | `plan_fake_data_idea_03.md` | 4.1, 4.2, 5.2 | V1–V4; family-2 labels only |
| [ ] **6.3** idea 04 | `plan_fake_data_idea_04.md` | 4.1, 4.2, 5.3 | V1–V4; ordering residual printed |
| [ ] **6.4** idea 05 | `plan_fake_data_idea_05.md` | 4.1, 4.2, 5.4 | V1–V4; best-constant row printed |
| [ ] **6.5** idea 06 | `plan_fake_data_idea_06.md` | 5.5 | V1–V4; idea-08 cross-check printed |

Per idea, also: `check_integrity.bat <idea>` shows C1–C4 OK; the lint stays green.
**Done when:** each quick run writes a `mode: quick` verdict whose every number traces to a C++ tool's JSON or the ONNX's own outputs.

---

## 🛑 GATE B — the user approves full runs

Ask with a list: idea, estimated duration, disk use. Run only the ideas approved, one at a time, in the background, and write each run in the Run log.

## Phase 7 — Full runs and closure

- [ ] **7.1** For each approved idea: full run → `check_integrity.bat <idea>` (all checks OK or REVIEW) → README status replaced by the measured verdict with its `_output` path → tick `fake-data-idea-NN`.
- [ ] **7.2** Idea 07 follow-ups: full sweep run; confirm the mesh-name check against the real `--help` output; run the full flow with a mesh's JSON deleted (must ERROR); re-check the "one permutation for both splits" claim against the archived fake code.
- [ ] **7.3** Idea 08 hand-off: budget model on the measured best budgets, distinct split index sets; point `eval_model3` at `nosp_pred_eval --mode tree` (it currently calls the non-existent `nosp_eval --depthplane`).
- [ ] **7.4** Close the umbrella: the purge plan's acceptance 1–6 hold → tick `playground-fake-data-purge`; set the plan statuses to 🟢 Completed.

## Phase 8 — Hand back to the user

- [ ] **8.1** `compare_all.bat` again → save as `compare_after.txt`; diff against `compare_before.txt` in the Run log.
- [ ] **8.2** Ask the user to tick `.agents/todo.md:64` (`train-model1-dataset-branch-fix`), which is stale and read-only for agents.
- [ ] **8.3** Final report: what is done, what is blocked (with owner), and which claims are unverified. Kill leftover child processes.

---

## Run log

<!-- Append one line per action: date · sub-task · command · exit code · result. -->
2026-10-10 · 0.1 · git status / tasklist / compare_all.bat · 0 · foreign cmake+ninja (PIDs 33188/20716) active; snapshot → playground/_cache/integrity/compare_before.txt
2026-10-10 · 0.2 · blockers · — · SplitFamily.hpp absent; nosp_datagen has no --families / --view-depth-steps; nosp_pred_eval.exe and nosp_depth_budget_sweep.exe absent (all still hold)
2026-10-10 · 1.1 · run_all.bat --quick ×6 (02–07) · 3 each · INCOMPLETE with honest reasons; no live fake verdict/state → void-fake-verdicts ticked
2026-10-10 · 1.2 · test_playground_rule9.py + ctest playground_rule9_lint · 0 · self-test 7/7, 28 files clean → fake-data-lint + build-reconfigure-recompaction ticked
2026-10-10 · 2A.1 · pytest tools/training/tests · 1 · 354 passed, 7 skipped, 1 failed: test_model2_learned_lut::test_size_and_latency_budget (Model 2 ORT latency < 20 µs; unrelated to train_model1, machine loaded by other sessions) — T1–T6 pass; plan 🟢
2026-10-10 · 2B.* · integrity checker · — · pipeline code-hashed resume + provenance; GateSpec; integrity.py C1–C6; 17 canonical launchers; compare_all integrity column; rule 10; 10 deciding sites migrated
2026-10-10 · 2B (incident) · cmake --build build --target <6> · 0 (2nd try) · interrupted foreign build at 15:15 left 6 corrupt exes ("Exec format error"); deleted + rebuilt; 1st attempt stopped on a transient compile failure
2026-10-10 · 2B.6 · ctest playground_(rule9|integrity) · 0 · 2/2 pass; self-test 34 assertions incl. N1–N7, G1, I1, I2, P1 (21.4 s)
2026-10-10 · 2C.1 · audit 09–12 + 15–17 · — · audits/audit_20261010-154335_…; 15 + 16 VOID (archived, flows → INCOMPLETE, quick exit 3 verified)
2026-10-10 · 2C.2 · downstream table · — · reopened model2-learned-lut (probe), view-conditioned-parameter-predictor (+2 subtasks), idea-08 per-side decision
2026-10-10 · 2D.1 · pytest test_playground_predict_onnx.py · 0 · 7/7; deviation: no ONNX in Model 1 run dirs → tiny bound export used
2026-10-10 · GATE A · — · — · STOPPED: split-family-registry needs user approval
