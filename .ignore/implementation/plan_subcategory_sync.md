# Implementation Plan: Sub-Category Backlog Sync (Master ↔ `todo_*.md` Mirrors)

**Feature Name:** `subcategory-sync`
**Plan Status:** 🟡 Planned
**Target Files:**
- `.ignore/todo/todo.md` (master tracker — Sub-Category Index, Phase 0 block)
- `.ignore/todo/todo_foundations.md` (new sub-category file, Phase 0)
- `.ignore/todo/todo_raylib_integration.md` (misplaced `scripts-specialization-scaffolding` entry)
- `.ignore/todo/todo_spatial_splitting.md`, `.ignore/todo/todo_models_ml.md`, `.ignore/todo/todo_benchmarking.md`, `.ignore/todo/todo_camera_rig.md` (mirror targets)
**Architectural References:**
- Backlog entry: `subcategory-sync` in `.ignore/todo/todo.md`
- Plan Prompt STEP 2 (backlog linking & traceability): `.agents/plan_prompt.md`
- Backlog query tool: `.ignore/scripts/todo-entries.mjs`

---

## 1. Problem Statement & Scope

### 1.1 Problem
Every top-level entry in the master tracker `.ignore/todo/todo.md` must be mirrored into exactly one domain sub-category file, and the Sub-Category Index above the tracker must list every file that exists. Today the mapping is inconsistent: some entries live only in the master, `scripts-specialization-scaffolding` sits in `todo_raylib_integration.md` although it belongs to Phase 0 foundations, and a Phase 0 sub-category file (`todo_foundations.md`) does not exist yet. A reader querying one sub-category file gets an incomplete picture of that domain, and `todo-entries.mjs` reports drift between `byFile` counts and the true backlog.

### 1.2 Scope
- Assign every top-level master entry to exactly one sub-category file.
- Create `todo_foundations.md`, move the misplaced scaffolding entry, update the Sub-Category Index.
- Reconcile mirrored duplicates so a title appears once per file it is mirrored in (master + one sub-category), never in two sub-category files.

### 1.3 Non-Goals
- No grading, no checkbox ticking, no plan-link rewriting beyond what this entry's own plan link requires.
- No changes to `.ignore/scripts/` tooling.
- No production code (`src/`, `include/nosp/`, `tests/`, `CMakeLists.txt`) — planning mode.

## 2. Architectural Principles & Golden Rules
- **Single source of truth:** `todo.md` is the master; sub-category files are mirrors, never competing authorities.
- **One home per entry:** exactly one sub-category file per top-level entry (Plan Prompt STEP 2 backlog list).
- **English only:** all tracker edits authored in English (Plan Prompt LANGUAGE DIRECTIVE).
- **Reference hygiene:** never write a non-existent path into a tracker line — the reference checker counts it as a broken reference.
- **Read-only tooling:** `todo-entries.mjs` reports; it never writes.

## 3. Already-Implemented / Baseline State
- `.ignore/scripts/todo-entries.mjs open --stats` gives live `byFile` counts (baseline: todo.md 67, todo_spatial_splitting 14, todo_models_ml 7, todo_raylib_integration 5 unplanned-Low entries) — re-run for the full baseline before editing.
- Mirroring convention already exists in practice (`view-aligned-depth-slicing`, `view-aligned-depth-training` are mirrored master ↔ sub-category with identical plan links).
- `todo_foundations.md` does not exist; the Sub-Category Index in `todo.md` does not list it.

## 4. Staged Implementation Breakdown

### Stage 1: Inventory & Category Assignment
- **Stage 1, Item 1:** Snapshot the backlog: `node .ignore/scripts/todo-entries.mjs both --stats > .ignore/todo/_sync_baseline.json` (scratch, delete after the pass).
- **Stage 1, Item 2:** Produce the full top-level entry list (`--top`) with `file` + `title`, and mark each entry: (a) already correctly mirrored, (b) master-only, (c) sub-category-only, (d) in the wrong sub-category (`assign-categories` sub-task).
- **Stage 1, Item 3:** Define the Phase 0 → `todo_foundations.md` mapping table and record it in the plan's Execution Status when run.

### Stage 2: File Moves, Creation & Index Update
- **Stage 2, Item 1:** Create `.ignore/todo/todo_foundations.md` with the file header/section style used by the existing sub-category files (`move-scaffolding-entry` prerequisite).
- **Stage 2, Item 2:** Move `scripts-specialization-scaffolding` from `todo_raylib_integration.md` to `todo_foundations.md`, preserving its full body and its plan link byte-for-byte (`move-scaffolding-entry`).
- **Stage 2, Item 3:** Mirror all Phase 0 🆕 master entries into `todo_foundations.md`, and mirror every remaining master-only entry into its assigned sub-category file (`index-update` prerequisite).
- **Stage 2, Item 4:** Add `todo_foundations.md` to the Sub-Category Index above the tracker (`index-update`).

### Stage 3: Verification
- **Stage 3, Item 1:** `node .ignore/scripts/todo-entries.mjs both --top` — every top-level title appears in master `todo.md` plus exactly one sub-category file (duplicate-title count per title ≤ 2, and the second occurrence never in two different `todo_*.md` files).
- **Stage 3, Item 2:** `node .ignore/scripts/check-orphan-references.js` and `node .ignore/scripts/check-orphaned-plans.js` both report 0 (moves must not strand links).
- **Stage 3, Item 3:** `node .ignore/scripts/todo-entries.mjs both --stats` — `byFile` sums match the entry census; record the snapshot.

## 5. Definite Acceptance Criteria
1. Every top-level entry in `todo.md` appears in exactly one `todo_*.md` sub-category file (`Done when` of the backlog entry).
2. `todo_foundations.md` exists and is listed in the Sub-Category Index.
3. `scripts-specialization-scaffolding` no longer appears in `todo_raylib_integration.md`.
4. Both reference-integrity scripts report 0 problems after the move.
5. No entry body, grade, status checkbox, or plan link is altered other than by the moves themselves.
