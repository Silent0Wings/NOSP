# Implementation Plan: Plan Backfill For New Entries

**Feature Name:** `plan-backfill-for-new-entries`
**Plan Status:** 🟡 Planned
**Target Files:**
- `.ignore/implementation/` (new `plan_<name>.md` files for unplanned entries)
- `.ignore/todo/todo.md` (replace `plan: _pending_` with real links)
**Architectural References:**
- Backlog entry: `plan-backfill-for-new-entries` in `.ignore/todo/todo.md` (line 1332)
- `.ignore/WORKFLOW_PROMPTS.md` §1 "Feature Planning Prompt Template (Plan Prompt)" (line 6 — the mandated plan shape, Stage/Item numbering at line 25, link format at line 28)
- `.agents/plan_prompt.md` STEP 1 and STEP 2 (plan sections and backlog link syntax)

---

## 1. Problem Statement & Scope

### 1.1 Problem
25 open top-level entries still carry `plan: _pending_`; 21 of them sit in Phases 0–4, where unplanned work blocks the milestone order — Phase 0 entries (`cmake-target-architecture`, `core-geometry-math`, and the rest) block everything downstream, and critical-path entries were started without plans. Two CLOSED entries (`oriented-coordinate-transform`, `offline-headroom-evaluator`) also still say `_pending_`, and one closed critical-path entry (`dataset-schema-contract`) has no plan clause at all.

### 1.2 Scope
- Draft a `plan_<name>.md` for every open 🆕 entry without a plan, Phase 0 first, then the named critical-path entries, then the remaining Phase 1B–4 backlog — all using `WORKFLOW_PROMPTS.md` §1.
- Relink every `plan: _pending_` to the real `— plan: .ignore/implementation/plan_<name>.md (Stage 1, Item 1)` form.
- Leave Phase 5/6 entries unplanned (the entry's `Done when` explicitly allows them).

### 1.3 Non-Goals
- No code work, no entry grading or checkbox ticking, no sub-category mirroring (`subcategory-sync` owns that), no tracker file renames.
- No plans for entries that already link one; no rewrites of existing plans beyond link fixes.
- The nine plans from the current planning batch are assumed attached by the coordinator; this entry drafts only what is still missing after those links land (scoped assumption).

## 2. Architectural Principles & Golden Rules
- **Plans precede execution:** Phase 0 first, because those entries block everything else (the entry's `phase0-plans` ordering).
- **Reconcile, don't duplicate:** before drafting, check whether an unlinked plan already exists on disk (the orphaned-plan checker is the source of truth).
- **One template, one syntax:** every plan follows `WORKFLOW_PROMPTS.md` §1; every link follows STEP 2 syntax with a real `(Stage 1, Item 1)` anchor.
- **Reference hygiene, English only:** a link may only point at a file that exists when the pass ends.

## 3. Already-Implemented / Baseline State
- `.ignore/implementation/` already holds a large plan corpus (87 `plan_*.md` files at the time of this pass, 9 of them written by the current planning batch — re-count at execution time). Two critical-path plans — `plan_instrumented_traversal_kernel.md` and `plan_split_constrained_bvh_builder.md` — are ALREADY linked from their closed entries, so those `critical-path-plans` sub-tasks are verify-only.
- Open `plan: _pending_` census (verified by grep): Phase 0 — `spec-contract-reconciliation`, `cmake-target-architecture`, `unit-test-framework`, `core-geometry-math`, `shared-frustum-extractor`, `test-scene-generator`, `run-config-and-determinism`, `strict-warning-flags-enforcement`; Phase 1B — `oriented-bsp-builder`; Phase 2 — `python-training-environment`, `recursive-node-wise-predictor`; Phase 3 — `split-temporal-stabilizer`, `prediction-cache`, `nosp-neural-index`, `interactive-app-shell`, `viewpoint-coverage-radar`, `benchmark-scenario-suite`; Phase 4 — `renderdoc-capture-validation`, `ablation-study-matrix`, `performance-acceptance-gate`, `model-hot-reload`. Allowed Phase 5/6 remainder — `online-retraining-trigger`, `tinybvh-backend`, `cross-mesh-generalization`, `plan-backfill-for-new-entries` itself.
- The six Phase 0 entries of the current batch get plans from this planning pass; after their links land, Phase 0 needs only `cmake-target-architecture` and `core-geometry-math`.
- `dataset-schema-contract` is closed with no plan clause; `offline-headroom-evaluator` is closed but still `_pending_` — both are named by `critical-path-plans`; an evaluator-demo plan exists on disk as a possible adoption candidate (confirm via the orphaned-plan checker, which the related `reference-integrity-defect-fix` entry also tracks).
- Known relink candidate: `plan_python_training_environment.md` already exists on disk, yet the `python-training-environment` entry still says `plan: _pending_` (grep confirmed no entry references it) — adopt and relink instead of drafting.
- Tooling verified: `node .ignore/scripts/todo-entries.mjs open --top --plan without` (flags exist: `--plan with|without|any`, `--top`), `check-orphan-references.js`, `check-orphaned-plans.js`.

## 4. Staged Implementation Breakdown

### Stage 1: Inventory & Triage
- **Stage 1, Item 1:** Run `node .ignore/scripts/todo-entries.mjs open --top --plan without`; classify every hit by its `### Phase` heading into Phase 0, 1B, 2, 3, 4, 5, 6 — Phases 5/6 are explicitly out of scope.
- **Stage 1, Item 2:** Run `node .ignore/scripts/check-orphaned-plans.js`; map each orphaned plan to its likely owning entry (at minimum the evaluator-demo plan vs `offline-headroom-evaluator`) — adoption candidates get relinked instead of rewritten.
- **Stage 1, Item 3:** Freeze the worklist in the plan's Execution Status: Phase 0 remainder, critical-path remainder, then the 13 Phase 1B–4 entries, in backlog order.

### Stage 2: Draft The Plans
- **Stage 2, Item 1 (`phase0-plans`):** Draft plans for the remaining Phase 0 🆕 entries first — `cmake-target-architecture` and `core-geometry-math` — since they block the largest downstream surface (`phase0-plans`).
- **Stage 2, Item 2 (`critical-path-plans`):** Verify `instrumented-traversal-kernel` and `split-constrained-bvh-builder` are already linked (no new work); supply the missing `dataset-schema-contract` plan and the `offline-headroom-evaluator` plan (adopt the orphaned evaluator plan if the checker confirms it, else draft fresh, capturing the completed implementation as baseline) (`critical-path-plans`).
- **Stage 2, Item 3:** Draft the remaining Phase 1B–4 plans (`oriented-bsp-builder`, `recursive-node-wise-predictor`, `split-temporal-stabilizer`, `prediction-cache`, `nosp-neural-index`, `interactive-app-shell`, `viewpoint-coverage-radar`, `benchmark-scenario-suite`, `renderdoc-capture-validation`, `ablation-study-matrix`, `performance-acceptance-gate`, `model-hot-reload`) — `python-training-environment` is NOT drafted here because `plan_python_training_environment.md` already exists (adopted and relinked per Stage 1, Item 2 / Stage 3, Item 1) — each new plan with the §1 mandated sections and atomically numbered `Stage N, Item M` steps, anchored on the entry's own Sub-Tasks and `Done when`.

### Stage 3: Relink & Verify
- **Stage 3, Item 1 (`relink-entries`):** For every entry whose plan now exists, replace `plan: _pending_` with `— plan: .ignore/implementation/plan_<name>.md (Stage 1, Item 1)`; for `dataset-schema-contract`, append the missing clause (`relink-entries`).
- **Stage 3, Item 2:** Re-run `node .ignore/scripts/todo-entries.mjs open --top --plan without` — only Phase 5/6 entries may remain (its `Done when`).
- **Stage 3, Item 3:** Run `node .ignore/scripts/check-orphan-references.js` and `node .ignore/scripts/check-orphaned-plans.js` (both must report 0 — no link may point at a non-existent plan, no plan left unowned), and record `todo-entries.mjs both --stats` per `tracker-validation-routine`.

## 5. Definite Acceptance Criteria
1. `node .ignore/scripts/todo-entries.mjs open --top --plan without` returns only Phase 5/6 entries: `online-retraining-trigger`, `tinybvh-backend`, `cross-mesh-generalization`, `plan-backfill-for-new-entries` (its `Done when`).
2. Every open pre-Phase-5 🆕 entry links a plan file that exists, in the STEP 2 link format with a `(Stage 1, Item 1)` anchor.
3. Each of the four `critical-path-plans` sub-tasks is satisfied: two verified already-linked, `dataset-schema-contract` and `offline-headroom-evaluator` carry real plans.
4. Every drafted plan follows `WORKFLOW_PROMPTS.md` §1: metadata block, problem/scope, principles, baseline, staged `Stage N, Item M` breakdown, measurable acceptance criteria, English only.
5. Both integrity scripts report 0 problems after the relink pass.
