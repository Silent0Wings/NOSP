# Implementation Plan: Root Directory Hygiene Cleanup

**Feature Name:** `root-directory-hygiene-cleanup`
**Plan Status:** 🟡 Planned
**Target Files:**
- Repository root: `create_correct_onnx.py`, `create_simple_onnx.py`, `create_torch_onnx.py`, `create_valid_onnx.py`, `generate_dummy_onnx.py`, `test_onnx_validation.py`, `Indexicon-Spatial-Library-main.zip`, `Octree-master.zip`, `raylib-master.zip`, `raylib_installer_v600.exe`, `ambiguity_user_task.md`, `monitor_subagents.ps1`, `dashboard.html`
- New destinations: `tools/training/scratch/`, `external/archive/`, `.ignore/todo/ambiguity/`, `scripts/`, `scripts/dashboard/`
**Architectural References:**
- Backlog entry: `root-directory-hygiene-cleanup` in `.ignore/todo/todo.md` (line 175)
- `.agents/AGENTS.md` — "Primary Working Directory Constraints" and "Directory Roles & Boundaries" (the constraint this entry restores)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The repository root carries 13 loose files that violate the AGENTS.md working-directory rules: six exploratory ONNX Python scripts, three vendored library zips plus a Raylib installer executable, a misplaced ambiguity document, a developer utility PowerShell script, and a duplicate `dashboard.html`. They obscure the canonical root files, inflate clones with binaries that `external/setup` should own, and make the sanctioned layout claims in `.agents/AGENTS.md` untrue.

### 1.2 Scope
- Relocate every loose scratch script, vendor zip/installer, and misplaced task doc into its sanctioned domain directory.
- Reconcile two known duplicates (root `ambiguity_user_task.md` vs an existing copy in `.ignore/todo/`; root `dashboard.html` vs `scripts/dashboard.html`).
- Verify the root afterwards contains only canonical files and sanctioned directories.

### 1.3 Non-Goals
- No file deletions except removing confirmed duplicates after a content diff; no source, CMake, or test changes; no git commands.
- Build/output directories at the root (`build*/`, `out/`) are out of scope (scoped assumption: the entry's `Done when` names scratch scripts, zips, and installer executables only).
- The canonical root files `.gitignore`, `CMakeLists.txt`, `README.md`, `REFERENCES.md` are preserved untouched.

## 2. Architectural Principles & Golden Rules
- **One sanctioned home per artifact:** Python scratch → `tools/training/`, third-party binaries → `external/`, docs → `.ignore/`, utilities → `scripts/`.
- **Diff before deduplicating:** never delete a duplicate until its content is compared with the copy that stays.
- **Link integrity first:** verify inbound references before a move, run the reference checkers after.
- **English only; reference hygiene:** never cite a path that does not exist.

## 3. Already-Implemented / Baseline State
- All 13 named loose files verified present at the repository root (all six `create_*`/`generate_dummy`/`test_onnx_validation` scripts, all three zips, `raylib_installer_v600.exe`, `ambiguity_user_task.md`, `monitor_subagents.ps1`, `dashboard.html`).
- Canonical root files verified present: `.gitignore`, `CMakeLists.txt`, `README.md`, `REFERENCES.md`.
- None of the two new binary/scratch destinations exists yet: `tools/training/scratch/`, `external/archive/`.
- `.ignore/todo/ambiguity/` ALREADY exists (it holds five sibling documents such as `ambiguity_oriented_split_strategy.md`), but `ambiguity_user_task.md` is not yet among them — while `.ignore/todo/ambiguity_user_task.md` sits directly in `.ignore/todo/`, a pre-existing copy of the root file (diff required).
- `scripts/dashboard.html` already exists — the root `dashboard.html` is the duplicate the entry calls a redirector; `scripts/dashboard_server.ps1` loads its sibling `dashboard.html`, so the root copy must not silently displace it.
- Grep across `*.md`, `*.ps1`, `*.bat`, `*.txt`, `*.js`, `*.mjs`, `*.hpp`, `*.cpp` finds zero inbound references to `ambiguity_user_task` or `monitor_subagents` — both moves are link-safe today.

## 4. Staged Implementation Breakdown

### Stage 1: Inventory & Duplicate Reconciliation
- **Stage 1, Item 1:** Snapshot the root listing and confirm the 13 loose files plus the four canonical files (`verify-root-sanctioned-files` prerequisite).
- **Stage 1, Item 2:** Content-diff root `ambiguity_user_task.md` against `.ignore/todo/ambiguity_user_task.md`, and root `dashboard.html` against `scripts/dashboard.html`; record which copy is canonical and whether the other is a stale redirector.
- **Stage 1, Item 3:** Re-run the inbound-reference grep for every file about to move; record results as the pre-move baseline.

### Stage 2: Relocations
- **Stage 2, Item 1 (`move-root-onnx-scratch-scripts`):** Create `tools/training/scratch/` and move the six ONNX scripts there (`move-root-onnx-scratch-scripts`).
- **Stage 2, Item 2 (`relocate-downloaded-archives`):** Create `external/archive/` and move the three zips plus `raylib_installer_v600.exe` there — archives live under `external/`, never at the root (`relocate-downloaded-archives`).
- **Stage 2, Item 3 (`relocate-root-ambiguity-doc`):** Place the canonical ambiguity document at `.ignore/todo/ambiguity/ambiguity_user_task.md` (the directory already exists with its five siblings), reconciling the pre-existing `.ignore/todo/ambiguity_user_task.md` copy so exactly one copy remains under `ambiguity/`; verify inbound links (there are none today) (`relocate-root-ambiguity-doc`).
- **Stage 2, Item 4 (`relocate-root-agent-scripts`):** Move `monitor_subagents.ps1` into `scripts/` alongside the other developer PowerShell utilities (`relocate-root-agent-scripts`).
- **Stage 2, Item 5:** Reconcile `dashboard.html`: keep the copy that `scripts/dashboard_server.ps1` loads and route the root duplicate into `scripts/dashboard/` or remove it if the diff shows it is only a redirector (entry's Proposed Categorized Relocations).

### Stage 3: Verification
- **Stage 3, Item 1 (`verify-root-sanctioned-files`):** Fresh root listing — only `.gitignore`, `CMakeLists.txt`, `README.md`, `REFERENCES.md` plus sanctioned directories remain (`verify-root-sanctioned-files`).
- **Stage 3, Item 2:** `node .ignore/scripts/check-orphan-references.js` and `node .ignore/scripts/check-orphaned-plans.js` both report 0 after the moves.
- **Stage 3, Item 3:** Smoke the touched consumers: `scripts/dashboard_server.ps1` still resolves its HTML; the six scratch scripts still run from their new home (path-only change).

## 5. Definite Acceptance Criteria
1. Repository root contains zero loose scratch scripts, zips, or installer executables (its `Done when`).
2. Root contains only the four canonical files plus sanctioned directories; `tools/training/scratch/` and `external/archive/` exist and hold their moved files, and `.ignore/todo/ambiguity/ambiguity_user_task.md` exists as the single canonical copy of the ambiguity document.
3. Exactly one copy of the ambiguity document and one working `dashboard.html` remain; no confirmed duplicate is deleted before a content diff.
4. Both reference-integrity scripts report 0 problems.
5. No production code, CMake, or tracker-entry content changed — moves only.
