# Implementation Plan: Stale Depth-Clamping Wording Correction (Checked Entry vs RESOLVED Spec)

**Feature Name:** `stale-depth-clamping-wording`
**Plan Status:** 🟢 Completed
**Target Files:**
- `.ignore/todo/todo.md` (checked `dynamic-depth-clamping` entry text; entry: `stale-depth-clamping-wording`)
- `.ignore/todo/todo_spatial_splitting.md` (mirrored copy of the same entry, if the mirrored wording carries the stale criterion)
- `.ignore/implementation/plan_hierarchical_split_recursion.md` (only if it repeats the same stale clause — verify, edit only if hit)
**Architectural References:**
- Backlog entry: `stale-depth-clamping-wording` in `.ignore/todo/todo.md`
- RESOLVED spec: `.ignore/todo/ambiguity_hierarchical_recursion.md` ($N_\Delta \le 64$ + footprint clamp, no cost-reduction clause)
- Plan Prompt LANGUAGE DIRECTIVE / STEP 2 (tracker edits in English, traceable wording)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The checked `dynamic-depth-clamping` box in `todo.md` still reads "cost reduction $< 5\%$ or leaf primitives $< 8$", although it was verified against the RESOLVED spec: $N_\Delta \le 64$ plus footprint clamp, with no cost-reduction clause. The Status note documents the divergence, but the literal criterion text misleads a future reader into implementing rules the shipped labeler does not have — and the box is `[x]` while its words were never literally satisfied.

### 1.2 Goals
- The criterion text of the checked entry matches the RESOLVED spec the work was actually verified against.
- No tracker line describes rules the shipped labeler does not implement.

### 1.3 Non-Goals
- No re-opening (`[x]` → `[ ]`) of `dynamic-depth-clamping` — the work is done; only its words are wrong.
- No changes to `HierarchicalLabeler` code or tests.
- The alternative branch (splitting the "< 5% cost reduction" clause into its own genuinely-open entry) is only taken if the clause is genuinely still wanted — Stage 1 decides.

## 2. Architectural Principles & Golden Rules
- **Wording follows the RESOLVED spec** (`ambiguity_hierarchical_recursion.md`), not memory: $N_\Delta \le 64$ + footprint clamp, no cost-reduction clause.
- **Checked entries must be literally true:** a `[x]` box's criterion must be the criterion that was met.
- **Mirrors stay identical:** the sub-category copy of the entry is edited in lockstep with the master.
- **Minimal, surgical edit:** title, targets, grades, and sub-task structure untouched; only the stale clause changes.
- **English only.**

## 3. Already-Implemented / Baseline State
- The `dynamic-depth-clamping` entry is checked `[x]` with the stale criterion text; its Status note already documents the divergence (the "why" of this entry).
- RESOLVED spec lives in `.ignore/todo/ambiguity_hierarchical_recursion.md` ($N_\Delta \le 64$ + footprint clamp).
- Mirrored copy exists in `.ignore/todo/todo_spatial_splitting.md` (line ~118) with slightly reworded prose ("`todo.md`'s checked … box"), so the two copies must be checked for the stale clause separately.
- Pattern precedent: `plan-wording-correction` sub-task in `view-aligned-depth-slicing` corrected spec wording in both plan and backlog in one pass.

## 4. Staged Implementation Breakdown

### Stage 1: Decide Reword vs Defer
- **Stage 1, Item 1 (`reword-or-defer`):** Read the RESOLVED spec section in `ambiguity_hierarchical_recursion.md` and extract the exact shipped criteria ($N_\Delta \le 64$, footprint clamp) — quote them verbatim as the source.
- **Stage 1, Item 2:** Decide: (a) **reword** — replace the stale clause with the shipped criteria (default), or (b) **defer** — if the "< 5% cost reduction" rule is genuinely still desired, split it into its own open entry with `plan: _pending_` and reword the checked box. Record the choice and rationale in this plan's Execution Status.

### Stage 2: The Edit
- **Stage 2, Item 1:** Rewrite the criterion text of the checked `dynamic-depth-clamping` box in `todo.md` to the shipped criteria; keep the box `[x]`.
- **Stage 2, Item 2:** Apply the identical semantic edit to the mirrored copy in `todo_spatial_splitting.md` (its intro clause "… still reads" may need tense adjustment once the text no longer "still reads" it — reword the wrapper prose accordingly).
- **Stage 2, Item 3:** If option (b) was chosen, add the new open entry following the tracker's entry format (title, Difficulty/Effort, targets, sub-tasks).
- **Stage 2, Item 4:** Check `plan_hierarchical_split_recursion.md` for the same stale clause; fix it only if present.

### Stage 3: Verification
- **Stage 3, Item 1:** Grep `.ignore/todo/` for `cost reduction` and the `< 5\%` / `leaf primitives < 8` phrasing — the stale clause appears nowhere as a criterion of a checked entry (a new open entry from option (b) is the only allowed hit).
- **Stage 3, Item 2:** Diff the two mirrored entry lines — same criterion text, box still `[x]`, grades/targets unchanged.
- **Stage 3, Item 3:** Run `node .ignore/scripts/check-orphan-references.js` and `check-orphaned-plans.js` — 0 (this entry must not add reference defects).

## 5. Definite Acceptance Criteria
1. The checked `dynamic-depth-clamping` entry's criterion text states the shipped rules: $N_\Delta \le 64$ + footprint clamp, no cost-reduction clause.
2. The `todo_spatial_splitting.md` mirror carries the corrected text (or wrapper prose that no longer quotes the stale clause).
3. The box remains `[x]`; no grades, titles, or targets change.
4. Grep shows the stale clause no longer presented as any checked entry's criterion.
5. Both integrity checkers report 0 after the edit.
