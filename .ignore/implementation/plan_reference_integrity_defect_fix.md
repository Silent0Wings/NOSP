# Implementation Plan: Tracker Reference-Integrity Defect Fix (3 Open Findings)

**Feature Name:** `reference-integrity-defect-fix`
**Plan Status:** 🟡 Planned
**Target Files:**
- `.ignore/todo/todo.md` (entry: `offline-headroom-evaluator`, entry: `interactive-viewer-templates`)
- `.ignore/todo/*.md` (any sub-category mirror carrying the same dead links)
- `.ignore/implementation/` (one orphaned evaluator-demo plan + this plan)
- `.ignore/scripts/check-orphan-references.js`, `.ignore/scripts/check-orphaned-plans.js` (read-only checkers)
**Architectural References:**
- Backlog entry: `reference-integrity-defect-fix` in `.ignore/todo/todo.md`
- Plan Prompt STEP 2 (traceability): `.agents/plan_prompt.md`
- Validation routine this entry feeds: `tracker-validation-routine`

---

## 1. Problem Statement & Scope

### 1.1 Problem
The tracker's two integrity scripts currently report three concrete defects: two dead plan links (one behind `offline-headroom-evaluator`, one behind `interactive-viewer-templates` — the referenced plan files do not exist), and one orphaned implementation plan for the evaluator demo that no backlog entry owns. Dead links and ownerless plans erode the one property the backlog is built on: every plan is reachable from an entry and every entry points at a real plan.

### 1.2 Scope
- Repair or remove the two dead plan links.
- Adopt the orphaned evaluator-demo plan into its owning entry, or retire it.
- Re-run both checkers until they are clean.

### 1.3 Non-Goals
- No new plan content beyond adopting/retiring the existing orphan.
- No grading, ticking, or rewording of unrelated entries.
- No checker-script changes — if a checker is wrong, that is a new entry, not a fix here.
- Planning mode: no writes outside `.ignore/implementation/plan_*.md` and `.ignore/todo/*.md`.

## 2. Architectural Principles & Golden Rules
- **Paths are live references:** never write a path into a tracker line or plan file before the target exists — the reference checker would count the fix attempt itself as a fresh defect (entry's own Note).
- **Evidence over guessing:** offending paths are obtained by running the scripts, never recalled from memory.
- **Minimal edits:** touch only the link fragment of a line; preserve title, grades, targets, and sub-tasks byte-for-byte.
- **English only** for all edits.

## 3. Already-Implemented / Baseline State
- `.ignore/scripts/check-orphan-references.js` and `.ignore/scripts/check-orphaned-plans.js` exist and run under `node`.
- Current known findings: 2 broken plan references + 1 orphaned plan (the entry deliberately does not spell out paths).
- `plan_no_alloc_harness_odr_guard.md` shows the healthy link format: a plan linked from its backlog entry with `(Stage 1, Item 1)` anchor.

## 4. Staged Implementation Breakdown

### Stage 1: Evidence Gathering (Read-Only)
- **Stage 1, Item 1:** Run `node .ignore/scripts/check-orphan-references.js` and capture the two offending link locations (file:line) and the missing target paths (`fix-broken-plan-references` discovery half).
- **Stage 1, Item 2:** Run `node .ignore/scripts/check-orphaned-plans.js` and capture the orphaned plan path (`adopt-orphaned-evaluator-demo-plan` discovery half).
- **Stage 1, Item 3:** For each dead link, decide the disposition: **repoint** (a real plan covers the entry — verify by opening it) or **drop** (set `plan: _pending_` or remove the fragment, matching the file's local style). For the orphan: find the entry it was written for (title match inside the plan header) and **link** it, or **retire** the file if no entry wants it.

### Stage 2: The Fixes
- **Stage 2, Item 1:** Apply both link fixes in `todo.md` and in any sub-category mirror carrying the same dead fragment (mirrors must stay identical).
- **Stage 2, Item 2:** Adopt or retire the orphaned plan: adoption = append `— plan: .ignore/implementation/<plan>.md (Stage 1, Item 1)` to the owning entry; retirement = delete the plan file (execution phase only — planning mode records the decision here).
- **Stage 2, Item 3:** Record the disposition of each of the three defects in this plan's Execution Status (what was found, what was chosen, why).

### Stage 3: Verification (`verify-against-validation-routine`)
- **Stage 3, Item 1:** `node .ignore/scripts/check-orphan-references.js` → 0 missing/broken target references.
- **Stage 3, Item 2:** `node .ignore/scripts/check-orphaned-plans.js` → 0 orphaned plans.
- **Stage 3, Item 3:** `node .ignore/scripts/todo-entries.mjs both --stats` sanity snapshot — plan counts moved only in the intended direction.
- **Stage 3, Item 4:** Grep both checker outputs for regressions: no *new* broken path was introduced by the edits themselves.

## 5. Definite Acceptance Criteria
1. `check-orphan-references.js` reports 0 missing/broken target references.
2. `check-orphaned-plans.js` reports 0 orphaned plans.
3. Both checkers are re-run *after* the edits (Stage 3), not just trusted from Stage 1.
4. Each of the three defects has a written disposition in this plan's Execution Status.
5. No entry line changes except plan-link fragments; mirrored copies of an edited entry stay identical.
