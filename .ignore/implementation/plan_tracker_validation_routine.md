# Implementation Plan: Tracker Validation Routine (Post-Edit Integrity Checks)

**Feature Name:** `tracker-validation-routine`
**Plan Status:** 🟡 Planned
**Target Files:**
- `.ignore/scripts/check-orphan-references.js` (run, read-only)
- `.ignore/scripts/check-orphaned-plans.js` (run, read-only)
- `.ignore/scripts/todo-entries.mjs` (run, read-only)
- `.ignore/WORKFLOW_PROMPTS.md` / `.agents/` (where the routine gets documented — pick one home during Stage 1)
- `.ignore/todo/todo.md` (entry: `tracker-validation-routine`)
**Architectural References:**
- Backlog entry: `tracker-validation-routine` in `.ignore/todo/todo.md`
- Plan Prompt STEP 2 (backlog linking & traceability): `.agents/plan_prompt.md`
- Companion entry: `reference-integrity-defect-fix` (clears the defects this routine detects)

---

## 1. Problem Statement & Scope

### 1.1 Problem
Tracker edits (grading, planning, mirroring, ticking) happen constantly, but nothing forces the two integrity scripts to run afterwards. Broken plan links and orphaned plans therefore accumulate silently until someone happens to run the checkers. This entry makes the check a defined, repeatable routine with a recorded baseline: run both checkers plus a stats snapshot after every tracker edit, and only call the edit done when both are clean.

### 1.2 Scope
- Define the routine (three commands, what "clean" means, where the stats snapshot is recorded).
- Run it once against the current tracker to establish the baseline.
- Document it where the next agent will find it before editing `.ignore/todo/`.

### 1.3 Non-Goals
- Fixing defects the routine finds is `reference-integrity-defect-fix`'s job, not this one — this entry only detects and reports.
- No CI/automation wiring, no new scripts, no pre-commit hooks (that would be a separate entry).
- Planning mode: no writes outside `.ignore/implementation/plan_*.md` and `.ignore/todo/*.md`.

## 2. Architectural Principles & Golden Rules
- **Read-only tooling:** all three scripts report; the routine itself mutates nothing.
- **Fail closed:** a non-zero exit or any reported defect blocks the "edit is done" claim.
- **Recorded evidence:** the stats snapshot is captured, not paraphrased (`stats-snapshot` sub-task).
- **English only**; paths written into docs must exist (reference-checker hygiene).

## 3. Already-Implemented / Baseline State
- All three scripts exist and run under `node` from the repo root:
  - `node .ignore/scripts/check-orphan-references.js`
  - `node .ignore/scripts/check-orphaned-plans.js`
  - `node .ignore/scripts/todo-entries.mjs both --stats`
- Current tracker state: the two checkers report the three known defects owned by `reference-integrity-defect-fix` — so the *first green baseline* is only reachable after that entry lands (or the routine records "known findings" until then).

## 4. Staged Implementation Breakdown

### Stage 1: Define the Routine
- **Stage 1, Item 1:** Write the routine as a short checklist (English): after ANY edit to `.ignore/todo/*.md` or `.ignore/implementation/*.md`, run the three commands in order; require both checkers clean and capture the `--stats` block (`orphan-reference-check`, `orphan-plan-check`, `stats-snapshot` sub-tasks).
- **Stage 1, Item 2:** Choose and record the documentation home — a section in `.ignore/WORKFLOW_PROMPTS.md` (workflow-adjacent, next to the Plan Prompt) or a pointer comment block; prefer the location an agent already reads before tracker edits, and state the choice in this plan's Execution Status.
- **Stage 1, Item 3:** State the escalation rule: if a checker reports a defect, open/attach a backlog entry (the `reference-integrity-defect-fix` pattern) rather than editing around it.

### Stage 2: Baseline Run
- **Stage 2, Item 1:** Run both checkers on the current tracker; capture verbatim output as the baseline (expected: the three known findings, or 0/0 if that entry already landed).
- **Stage 2, Item 2:** Run `todo-entries.mjs both --stats` and record the snapshot (open/closed, with/without plan, byDifficulty, byFile) alongside the baseline.

### Stage 3: Verification (`verify-against-validation-routine`)
- **Stage 3, Item 1:** Make a harmless no-op class edit (e.g. re-saving a file with identical content) and re-run the routine — both checkers must reproduce the baseline exactly, proving the commands are stable and idempotent.
- **Stage 3, Item 2:** Confirm a third party can execute the documented routine verbatim (commands copy-paste clean from the doc, correct working directory stated).
- **Stage 3, Item 3:** When `reference-integrity-defect-fix` completes, re-run and confirm `Done when`: both checks clean on the current tracker.

## 5. Definite Acceptance Criteria
1. The routine is documented with the exact three commands and the definition of "clean".
2. A baseline stats snapshot exists with recorded open/closed/plan counts.
3. Re-running the routine on an unchanged tracker reproduces the same result (stable, no false drift).
4. `Done when` holds: `check-orphan-references.js` and `check-orphaned-plans.js` both report 0 on the current tracker (after `reference-integrity-defect-fix` clears the three known findings).
5. No checker script, backlog grade, or checkbox is modified by this entry.
