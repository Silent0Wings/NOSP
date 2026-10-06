# Implementation Plan: Session Scratch & Build-Tree Cleanup (Root Hygiene)

**Feature Name:** `session-scratch-and-build-tree-cleanup`
**Plan Status:** 🟡 Planned
**Target Files:**
- `.ignore/models_ml.txt` (misplaced report — relocate, never delete)
- `.ignore/implementation/` (relocation destination)
- Root build trees: session-created `build-metric/`, `build-w1-bridge/`, `build-w1-datagen/`; audited `build-bench/`, `build-guardtest/`, `build-tracy/`, `build_bench/`, `build_meshtest/`, `build_test/` (keep only script-referenced trees; root `build/` is the scripts' tree and stays)
**Architectural References:**
- Backlog entry: `session-scratch-and-build-tree-cleanup` in `.ignore/todo/todo.md`
- `.agents/AGENTS.md` §Directory Roles (`.ignore/` reserved for `.ignore/todo/`, `.ignore/implementation/`, `.ignore/benchmark_results/`, `.ignore/WORKFLOW_PROMPTS.md`, `.ignore/architectural_solution.md`; build artifacts are not repo-root citizens)

## 1. Problem Statement & Scope

### 1.1 Problem
Two 2026-10-06 sessions left debris. `.ignore/models_ml.txt` (11 KB) sits at the `.ignore/` root although AGENTS.md reserves that root for the documented subdirectories and files; it holds the *only* self-contained record of three completed entries' commands and verification (`model2-lut-view-depth-output`, `train-model1-dataset-branch-fix`, `regenerate-dataset-schema-v2` plus an addendum), so it may be relocated but never deleted unreferenced. At the repository root, session-created build trees `build-metric/`, `build-w1-bridge/`, and `build-w1-datagen/` are referenced by no script or document, and six older extras (`build-bench/`, `build-guardtest/`, `build-tracy/`, `build_bench/`, `build_meshtest/`, `build_test/`) have never been audited against the scripts; `build-metric/` in particular holds a full CMake tree that will go stale against the shared `build/`. The originating session's deletions were permission-gated repeatedly, which is why this is recorded as backlog rather than done.

### 1.2 Scope
- Relocate `models_ml.txt` into `.ignore/implementation/` with its contents byte-identical (entry sub-task `adopt-or-relocate-models-ml-report`).
- Remove the three session build trees; audit the six extras and keep only trees the scripts configure (entry sub-task `remove-session-build-trees`).
- Prove the Done-when: root carries only script-used build trees; every file under `.ignore/` is documented.

### 1.3 Non-Goals
- The stray probe file tracked by entry `agent-stray-probe-file` is excluded — that entry owns it; untouched here.
- Root `output.txt` / loose root artifacts belong to `repo-root-artifact-cleanup`; the scratch dataset inside `build/` belongs to `stray-build-artefact-cleanup` — both out of scope.
- No `.gitignore` edits, no CMake/build-system changes, no files created outside the listed moves.

## 2. Architectural Principles & Golden Rules
- **Exact paths only:** every removal names one literal path — no globs over build trees (deletion-gate precedent from the originating session).
- **Evidence is relocated, not destroyed:** `models_ml.txt` moves intact; its new location is recorded in this plan (and echoed into the entry note when executed) so the reference stays live.
- **Scripts decide what stays:** a build tree survives only if a script or document names it (current evidence: all scripts use the root `build/` tree).
- **Reference hygiene:** after the move, both reference-integrity scripts must report 0 — a move must not strand a link.
- **Documented means named:** a file under `.ignore/` is legitimate if AGENTS.md or a backlog/spec citation names it (scoped interpretation of the Done-when — see Non-Goals/Assumptions).

## 3. Already-Implemented / Baseline State
- `.ignore/` root files: `architectural_solution.md`, `design_intent.md`, `models_ml.txt`, `nosp_architecture_model_view.md`, `WORKFLOW_PROMPTS.md`. AGENTS.md names `architectural_solution.md`, `WORKFLOW_PROMPTS.md`, and `design_intent.md`; backlog spec lines name `nosp_architecture_model_view.md`; **`models_ml.txt` is named by no document** (repo-wide grep: zero references besides this entry) — it is the single offender.
- `.ignore/models_ml.txt` exists (the relocation source); `.ignore/implementation/` exists (the destination).
- Root build-tree census (directories matching `build*`): `build`, `build-bench`, `build-guardtest`, `build-metric`, `build-tracy`, `build-w1-bridge`, `build-w1-datagen`, `build_bench`, `build_meshtest`, `build_test`.
- Reference sweep result: grep over `scripts/`, `.agents/`, and all `*.md` finds no reference to any of the nine non-root trees; `scripts/build.ps1` configures `cmake -B build`, `scripts/run_benchmarks.ps1` targets the root `build/` tree — only `build/` is script-owned. Prior audits corroborate the extras as untracked hygiene issues (`audits/audit_20261006-012557_Git_Status_Conformity.md`).
- `build/` also contains internal scratch subdirectories (`agent_a2`, `agent_b1`, `integrate`) — inside the script-owned tree, not this entry's scope.

## 4. Staged Implementation Breakdown

### Stage 1: Inventory & Reference Sweep
- **Stage 1, Item 1:** Re-run the reference sweep at execution time: for each of the nine non-root trees, grep `scripts/`, `.agents/`, `.ignore/` (including `.ignore/WORKFLOW_PROMPTS.md` and `.ignore/todo/`), and `audits/` for the tree name; record a keep/remove decision table with the matching line (or "no references") in this plan's Execution Status.
- **Stage 1, Item 2:** Classify every file at the `.ignore/` root against AGENTS.md's reserved list plus backlog spec citations; confirm `models_ml.txt` is the only undocumented file.
- **Stage 1, Item 3:** Confirm scope fences: the probe file and root `output.txt` are excluded (owned by other entries); note the deletion-gate risk — exact-path deletes may require operator approval at execution.

### Stage 2: Relocate & Remove
- **Stage 2, Item 1 (`adopt-or-relocate-models-ml-report`):** Move `.ignore/models_ml.txt` to `.ignore/implementation/models_ml.txt` by exact path, byte-identical (verify by size/hash before and after); record the new location in this plan's Execution Status — the content is the only record of those three sessions' verification and must not be edited or dropped.
- **Stage 2, Item 2 (`remove-session-build-trees`):** Delete the three session-created trees by exact path: `build-metric/`, `build-w1-bridge/`, `build-w1-datagen/` (zero references per Stage 1; `build-metric`'s stale CMake tree is the stated hazard).
- **Stage 2, Item 3 (`remove-session-build-trees`, audit half):** For `build-bench/`, `build-guardtest/`, `build-tracy/`, `build_bench/`, `build_meshtest/`, `build_test/`: remove every tree Stage 1 found unreferenced (current sweep: all six); if execution-time evidence names one in a documented workflow, keep exactly that one and record the citation.

### Stage 3: Verification
- **Stage 3, Item 1:** Root listing: the only build tree remaining is `build/` (or a documented exception recorded from Stage 2, Item 3) — matches the Done-when's first half.
- **Stage 3, Item 2:** `.ignore/` root listing: `models_ml.txt` gone; every remaining root file is named by AGENTS.md or a backlog/spec citation (Done-when's second half, per the scoped interpretation).
- **Stage 3, Item 3:** `node .ignore/scripts/check-orphan-references.js` and `node .ignore/scripts/check-orphaned-plans.js` both report 0 — the relocated report strands no reference; spot-check that `tests`/build still work by running `scripts/build.ps1` (the surviving tree) to a green configure+build.

## 5. Definite Acceptance Criteria
1. Repository root carries only build trees the scripts use (entry Done-when): exactly `build/` remains among `build*` directories, unless a documented keep-decision is recorded in Stage 1's table.
2. `models_ml.txt`'s contents exist byte-identical at `.ignore/implementation/models_ml.txt`, its new location recorded in this plan; nothing under `.ignore/` was deleted.
3. Every file under `.ignore/` is either inside a documented subdirectory (`.ignore/todo/`, `.ignore/implementation/`, `.ignore/benchmark_results/`, `.ignore/context/`, `.ignore/scripts/`, `.ignore/training_runs/`, topic folders) or is itself named by a repository document (entry Done-when).
4. Both reference-integrity scripts report 0; `scripts/build.ps1` still builds green after the removals.
5. No path outside the Target Files list is created, edited, or removed — exact-path operations only.
