# Audit: status of the failure-breakdown standard (2026-11-20, read-only)

Scope: the seven open sub-tasks of todo `failure-breakdown-standard` (`.ignore/todo/todo.md:372-379`) and plan `.ignore/implementation/plan_failure_breakdown_standard.md`. Nothing was changed except this file.

## 1. phase-timing-contract

1. **Asks for:** one `phases.csv` per mesh, seed, arm and event, timed in a profile pass after the gated rounds, with the CPU phase sum within 5 % of the gated total.
2. **Exists:**
   - `playground/_shared/phase_timing.py` (247 lines). Schema and 5 % tolerance at lines 36 and 41. `PhaseTimer` at line 50, `make_row` at 97, `write_csv` at 124, `consistency` at 175.
   - Added in commit 98f1f298, 2026-11-15.
   - Tests: `tests/lint/test_failure_breakdown_helpers.py` (37 pass).
   - Used by idea 139 (`playground/139_instance_culling_table/scripts/run_flow.py:54`, `:414-421`) and idea 140 (`playground/140_tiled_light_lists_counted/scripts/counted_core.py:41`, `run_flow.py:705`, `:768`). Both write real `phases.csv` files under `playground/_output/139_*/full/04_timing/` and `playground/_output/140_*/full/10_score/`.
3. **Missing against the plan:**
   - Plan section 3 wants `tools/bench/run_measured.py` to attach `phases.csv` to the hardware record. Not found in my search.
   - The header-only stamp helper under `include/nosp/benchmark/` was not checked.
   - The baseline accounting check (plan 2.1, last bullet) is not enforced by any code I found.
   - Ideas 100, 126, 127 and 130-132 write their own breakdown text instead.
4. **Without shared code:** nothing more can be built here. The file already sits in `_shared`. What is left is the owner's acceptance (see Q2).
5. **Status: PARTLY.** The helper exists and two flows use it. Owner acceptance is unclear: the todo still says "owner's OK", but commit 98f1f298 was titled "shared failure-breakdown helpers" under the owner's 2026-11-15 answers.

## 2. optimal-form-checklist

1. **Asks for:** the 11-point review (plan 2.2) answered with file:line in each plan before a full run.
2. **Exists:** the 11 points only, inside the plan file (`plan_failure_breakdown_standard.md`, section 2.2). No template under `.ignore/implementation/`. Nobody uses it.
3. **Missing:** a checklist file, and its line in the pre-build checklist (`.ignore/context/resume_2026-11-15.md`, which mentions the standard at line 42). The checklist line was not verified.
4. **Without shared code:** yes. Create one template file under `.ignore/implementation/` (about 60 lines). Add one line to the pre-build checklist.
5. **Status: NOT STARTED.**

## 3. fail-breakdown-section

1. **Asks for:** every FAIL or BLOCKED summary carries a breakdown section, and an integrity check runs beside `check_verdict_is_legitimate`.
2. **Exists:**
   - `playground/_shared/failure_breakdown.py` (129 lines). `needs_section` at line 64, `check_section` at 68, `check_summary` at 88, `build_section` at 97. Added 98f1f298, 2026-11-15.
   - Tests: the lint file above (37 pass).
   - No flow imports it. Ideas 126 (`run_flow.py:683-687`) and 127 (`run_flow.py:653`) write their own "## Failure breakdown" headings.
   - `playground/_shared/integrity.py:326` has `check_verdict_is_legitimate`. The `RUNNERS` table (about line 523) has seven checks. None checks the breakdown.
   - `tools/runq/failure_audit.py` prints `breakdown.json` first (lines 172-219). That is a different file.
3. **Missing:** the check is not registered in `integrity.py`. The flows do not call `build_section`.
4. **Without shared code:** a read-only checker in `tools/runq/` can run `check_summary` over every FAIL or BLOCKED `gate_summary.md` (about 40 lines). The integrity registration itself needs a shared patch.
5. **Status: PARTLY.** The helper exists and is tested. It is not wired in.

## 4. guard-report

1. **Asks for:** every guard checks every mesh and seed, writes `guard_report.json`, then stops once. Guards run before timed stages.
2. **Exists:**
   - `tools/runq/guard_report.py` (107 lines). `GuardReport` at line 51, with `collect` and `finish`. Latest commit 0da8070ba.
   - Tests: `tools/runq/tests/test_guard_report.py` (in the 246 run-queue tests, all pass).
   - Used by ideas 166 (`scripts/run_flow.py:36-44`, adds `tools/runq` to the path), 167 (`:56`) and 168 (`:58`). Other grep hits only mention the file name.
   - Idea 100 runs its early guards before the draw (`playground/100_occlusion_node_pruning/scripts/run_flow.py:486`, stage list at `:836`).
   - Ideas 109 and 121 still stop at the first failing unit (per the patch README).
   - The shared copy is NOT in `_shared`. The prepared patch `.ignore/patches/guard_report_2026-11-19/` is not applied (`ls` confirmed no file).
3. **Missing:** ideas 109 and 121 use the old first-failure guards. The shared copy is optional.
4. **Without shared code:** yes, already done. The helper is outside `_shared`, so no hash changes. Converting 109 and 121 needs the owner, because those ideas are not ours to edit.
5. **Status: DONE OUTSIDE SHARED CODE** (`tools/runq/guard_report.py`). Ideas 109 and 121 are not converted.

## 5. no-measurable-difference

1. **Asks for:** an outcome when the confidence range spans 1 inside the A/A half-width. Changes the gate for new ideas only.
2. **Exists:** no code and no owner answer. Searches in `playground/_shared`, `tools/runq` and `tools/bench` for "inconclusive", "tie" or "no measurable" found nothing. The gate operators are at `playground/_shared/gate_spec.py:28`. Verdicts use "upper end below 1" (`.ignore/owner_decisions.md` item 90), so a range that spans 1 is FAIL today.
3. **Missing:** the outcome itself, and the owner's decision on it.
4. **Without shared code:** a new idea can declare its own outcome in its own gate code. A change in `gate_spec.py` or `flow_common.py` needs a shared patch.
5. **Status: WAITS FOR OWNER** (Q4).

## 6. usable-network-list

1. **Asks for:** a published per-mesh-and-seed usable list. Children follow an owner rule for flagged networks.
2. **Exists:** a per-idea rule only. Idea 136 retries a degenerate network with the next seed, at most 3 times (`playground/136_occlusion_node_pruning_cap_usable/scripts/run_flow.py:10-11`, core at `cap_usable_core.py:47`). Owner items 52-57 (`.ignore/owner_decisions.md:974-982`) record the decisions. No shared list file exists (search of `tools` and `_shared` found none).
3. **Missing:** the list file, the reader, and the owner's child rule. Not checked: whether idea 100b exists.
4. **Without shared code:** a reader and writer can go in `tools/runq/`. The child rule is the owner's call.
5. **Status: WAITS FOR OWNER** (Q5).

## 7. fail-cause-field

1. **Asks for:** a `fail_class` field in `doc/ideas/catalog.json`, read by `tools/docs/build_idea_lineage.py`.
2. **Exists:** nothing. `grep -c fail_class doc/ideas/catalog.json` gives 0. The lineage script has no such field.
3. **Missing:** the field, the values, and the script change.
4. **Without shared code:** the script change can be done in `tools/docs/` (about 30 lines). The catalog entries are merged by the main session (brief rule: `doc/ideas/*` is off-limits to workers). Filling the field per idea is a judgment call (Q6).
5. **Status: NOT STARTED.**

## Summary table

| # | Sub-task | Status |
|---|---|---|
| 1 | phase-timing-contract | PARTLY |
| 2 | optimal-form-checklist | NOT STARTED |
| 3 | fail-breakdown-section | PARTLY |
| 4 | guard-report | DONE OUTSIDE SHARED CODE (`tools/runq/guard_report.py`) |
| 5 | no-measurable-difference | WAITS FOR OWNER |
| 6 | usable-network-list | WAITS FOR OWNER |
| 7 | fail-cause-field | NOT STARTED |

## Can be finished now without the owner

- **optimal-form-checklist:** create `.ignore/implementation/template_optimal_form_checklist.md` (about 60 lines) from plan section 2.2. Add one line to the pre-build checklist in `.ignore/context/resume_2026-11-15.md`.
- **fail-breakdown-section (checker only):** create `tools/runq/check_fail_sections.py` (about 40 lines) that calls `playground/_shared/failure_breakdown.check_summary` on each FAIL or BLOCKED `gate_summary.md`. It reads only and writes nothing.
- **fail-cause-field (script part):** edit `tools/docs/build_idea_lineage.py` (about 30 lines) to read `fail_class`. The main session adds the field to the catalog.

## Needs the owner

- **Q1 (guard report location):** A) keep it in `tools/runq/` (recommended; no hash change). B) apply the prepared `_shared` patch (146 verdicts show BROKEN until re-verified). C) decide later.
- **Q2 (phase timing):** A) accept the existing `phase_timing.py` as the shared helper (recommended; used by 139 and 140). B) show it again as a patch first. C) move it to `tools/runq/`.
- **Q3 (FAIL-section check):** A) add it to `integrity.py`, shown first (recommended). B) keep only the checker in `tools/runq/`.
- **Q4 (no-difference outcome):** A) new outcome "no measurable difference" for new ideas only, not FAIL (recommended). B) keep FAIL and add a label only. C) keep as is.
- **Q5 (usable list):** A) each parent writes a per-mesh-and-seed list file; children skip flagged networks unless the owner rules (recommended). B) list only in each idea's own summary.
- **Q6 (fail_class values):** A) reuse the five classes in `failure_breakdown.CLASSES` (recommended). B) add a sixth "unclear" value.

## Not verified

- No flow, training or timed run was started. Only pytest on three test folders and files: 78 tests in four files passed; 246 in `tools/runq/tests` passed.
- `integrity.py` was not run.
- `include/nosp/benchmark/` and `tools/bench/run_measured.py` were not checked for the plan's stamp helper and attachment.
- The pre-build checklist in `resume_2026-11-15.md` was not read in full.
- Whether idea 100b exists was not checked.
- The `guard_report.json` writers in ideas 126, 127, 130 and 131 were not checked against the helper.
- Whether commit 98f1f298's helpers were shown to the owner before commit was not confirmed.
