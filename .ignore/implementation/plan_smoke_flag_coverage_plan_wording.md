# Implementation Plan: Make the Example-Demos Plan's Stage-3 Verification Wording Concrete

**Feature Name:** `smoke-flag-coverage-plan-wording`
**Plan Status:** 🟢 Completed (verified: `plan_feature_example_demos.md` Stage 3 Item 3.2 literal command documented and per-target evidence table recorded)
**Target Files:**
- `.ignore/implementation/plan_feature_example_demos.md` (Stage 1 annotation, Stage 1/2 item annotations, Stage 3 Item 3.2)
**Architectural References:**
- Backlog entry: `smoke-flag-coverage-plan-wording` in `.ignore/todo/todo_spatial_splitting.md` (line 232)
- Convention source: closed entry `smoke-flag-coverage-across-demos` in the same file — `--smoke <frames>` printing `SMOKE OK`, as `src/render/ViewpointRadarDemo.cpp` defines it

---

## 1. Problem Statement & Scope

### 1.1 Problem
The Stage-3 verification step of `.ignore/implementation/plan_feature_example_demos.md` claims visual and headless verification of "all 6 targets" but never specifies the invocation, and the demos historically disagreed about the flag. Item 3.2 (lines 91-93) says only "Verify non-crashing initialization and clean RAII shutdown across all 6 targets" — so "verified" means whatever the reader imagines. The Stage-1 header annotation (line 57) reads "✅ Completed (verified 2026-10-05: ... `--smoke` clean-shutdown pass)" without recording the command, and one of the stage-2 demos did not terminate under the flag at least once — the claim was true by luck of implementation rather than by a check anyone could re-run.

### 1.2 Scope
- Edit the plan document only: state the exact headless-verification command in Stage 3 Item 3.2, and record per-target evidence (exit code + `SMOKE OK` line) for all six demo targets against their items.

### 1.3 Non-Goals
- No source-code changes to any `*Demo.cpp` — the `--smoke` convention already exists per the closed `smoke-flag-coverage-across-demos` entry.
- No CMake changes, no new CTest entries (smoke CTest registration was that entry's scope).
- No rewriting of the plan's technical content, acceptance criteria, or completed checkboxes beyond the evidence annotations this entry requires.

## 2. Architectural Principles & Golden Rules
- **A verification claim names its command:** "verified" must mean one reproducible thing — `<target> --smoke 30` -> exit 0 and `SMOKE OK`.
- **Evidence sits beside the claim:** each target's observed exit code and output line is recorded next to the item that asserts it.
- **Documentation edits are English-only and link-safe** — never introduce a path that does not exist (reference checker counts broken paths).
- **Annotate, don't rewrite:** completed work is annotated with evidence, not re-narrated.

## 3. Already-Implemented / Baseline State
- `.ignore/implementation/plan_feature_example_demos.md` line 57: Stage 1 header — "✅ Completed (verified 2026-10-05: all three targets build to `build/examples/`, zero warnings, `--smoke` clean-shutdown pass)" — no command, no per-target results.
- Lines 91-93: Stage 3 Item 3.2 (Visual & Headless Verification) — two bullets, neither naming an invocation nor a results table.
- The six targets: Stage 1 items 1.1-1.3 (`nosp_viewpoint_radar_demo`, `nosp_instanced_renderer_demo`, `nosp_viewer_presets_demo`) and Stage 2 items 2.1-2.3 (`nosp_neural_index_demo`, `nosp_tinybvh_demo`, `nosp_headroom_evaluator_demo`). All six executables are present in `build/examples/` today (verified by directory glob), so evidence can be collected without any code work.
- The convention is settled by the closed `smoke-flag-coverage-across-demos` entry: `--smoke <frames>` -> exit 0 + `SMOKE OK` (defined by `src/render/ViewpointRadarDemo.cpp`), with timeout-bounded CTest entries already registered — this entry only fixes the WORDING of the older plan.

## 4. Staged Implementation Breakdown

### Stage 1: Collect the Evidence
- **Stage 1, Item 1:** For each of the six executables in `build/examples/`, run `<exe> --smoke 30` and record: exit code (must be 0) and the printed `SMOKE OK` line. Capture the verbatim command used (working directory stated) so it is copy-pasteable.
- **Stage 1, Item 2:** Assemble a six-row evidence table (target, command, exit code, output line) to be pasted into the plan document; note any target that deviates (nonzero exit, missing `SMOKE OK`, hang) rather than papering over it.

### Stage 2: Edit the Plan Document
- **Stage 2, Item 1:** `document-smoke-invocation`: extend Stage 3 Item 3.2 in `.ignore/implementation/plan_feature_example_demos.md` with the literal command — `<target> --smoke 30` must exit 0 and print `SMOKE OK` — so headless verification is one reproducible thing for all 6 targets.
- **Stage 2, Item 2:** `record-per-target-evidence`: annotate the Stage-1 header (line 57) with the command it actually used, and add each target's observed exit code and `SMOKE OK` result to its Stage 1 / Stage 2 item, giving stage 1 the same evidence-backed treatment the entry asks for.

### Stage 3: Checkability Review
- **Stage 3, Item 1:** Re-read Item 3.2: it names the exact command and the pass condition (exit 0 + `SMOKE OK`) — a third party can run it without asking what "verified" meant.
- **Stage 3, Item 2:** Confirm all six targets have a recorded verification result (command + exit code + output line) with none left as an unbacked claim.
- **Stage 3, Item 3:** `node .ignore/scripts/check-orphan-references.js` reports 0 (the edit introduced no broken path), and the document remains English-only with checkboxes and completion markers untouched.

## 5. Definite Acceptance Criteria
1. Stage 3 of `.ignore/implementation/plan_feature_example_demos.md` names the command (`<target> --smoke 30` -> exit 0 and `SMOKE OK`) — the entry's `document-smoke-invocation` sub-task and the first clause of its Done-when.
2. Every one of the six targets' verification results (exit code and output line) is recorded against its item — the `record-per-target-evidence` sub-task and the second clause of the Done-when.
3. The Stage-1 "verified" annotation is backed by a re-runnable command, not a bare assertion.
4. No source, build, or checkbox state changes: the entry's diff touches only `.ignore/implementation/plan_feature_example_demos.md`, and the reference checker reports 0 problems.
