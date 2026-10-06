# Implementation Plan: Scripts Modular Folder Restructure

**Feature Name:** `scripts-modular-folder-restructure`
**Plan Status:** 🟡 Planned
**Target Files:**
- `scripts/` (23 loose files at its root today; new subfolders `scripts/build/`, `scripts/setup/`, `scripts/run/`, `scripts/dashboard/`, `scripts/ml/`)
- `scripts/README.md` (full directory index)
- `scripts/*.bat`, `scripts/*.ps1` (thin root delegation wrappers for every moved entry point)
- `README.md` (root — must keep resolving via the root wrappers; no edit expected)
**Architectural References:**
- Backlog entry: `scripts-modular-folder-restructure` in `.ignore/todo/todo.md` (line 155)
- `.ignore/scripts/README.md` (existing conventions for tooling directories)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`scripts/` holds 23 loose files at one flat level: build/clean/setup/run/train `.bat` + `.ps1` pairs, a dashboard cluster (`dashboard.hta`, `dashboard.bat`, `dashboard.ps1`, `dasjboard.bat`, `dasjboard.ps1` — the typo pair is real — `dashboard_server.ps1`, `dashboard.html`), `verify_pose_import.py`, `generate_test_meshes.py`, `play_sound.bat`, and `README.md`. Nothing signals which scripts build, which set up the toolchain, which run things, and which drive the ML pipeline; `scripts/README.md` documents a flat Quick Reference table only.

### 1.2 Scope
- Move scripts into five domain subfolders: `build/`, `setup/`, `run/`, `dashboard/`, `ml/` exactly as the entry's Proposed Subdirectory Layout lists.
- Fix intra-script path assumptions after each move.
- Provide thin delegation wrappers at `scripts/` root so existing invocations (`.\scripts\build.ps1`, `scripts\run_app.bat`, and the root `README.md` examples) keep working.
- Rewrite `scripts/README.md` as a complete directory index.

### 1.3 Non-Goals
- No script behavior changes (renames, flag changes, typo renames of `dasjboard.*` beyond moving them as-is).
- No changes to `.ignore/scripts/` tooling, no CI wiring (none exists), no production code.
- `scripts/play_sound.bat` and `scripts/generate_test_meshes.py` stay at the `scripts/` root (scoped assumption: they are outside the entry's proposed layout and are referenced by path from `.agents/plan_prompt.md` and the `mesh-asset-pipeline` tracker record).

## 2. Architectural Principles & Golden Rules
- **Group by operational domain:** one folder per job (lifecycle, environment, execution, GUI, ML).
- **Compatibility wrappers, not forks:** root wrappers forward with `%*`/`$args`; zero logic duplication.
- **Move-then-fix, one domain per step:** each sub-task lands as an independently verifiable move.
- **Reference hygiene:** after the move, every documented invocation path resolves; never write a path that does not exist.

## 3. Already-Implemented / Baseline State
- Full current inventory verified at `scripts/` root: `build.bat/ps1`, `clean.bat/ps1`, `setup_dependencies.bat/ps1`, `run_app.bat/ps1`, `run_benchmarks.bat/ps1`, `train_models.bat/ps1`, `dashboard.hta`, `dashboard.bat/ps1`, `dasjboard.bat/ps1`, `dashboard_server.ps1`, `dashboard.html`, `verify_pose_import.py`, `generate_test_meshes.py`, `play_sound.bat`, `README.md`.
- None of the five proposed subfolders exists yet.
- `scripts/README.md` Quick Reference table lists six entry points by root path (`.\scripts\run_app.ps1` etc.).
- Root `README.md` documents `scripts\setup_dependencies.bat`, `scripts\build.bat`, `scripts\run_app.bat`, `scripts\run_benchmarks.bat` — these are exactly the paths the wrappers must preserve.
- `scripts/dashboard_server.ps1` resolves its HTML via `Join-Path $PSScriptRoot "dashboard.html"` — script-relative, so moving both files together into `scripts/dashboard/` keeps it working.
- No `.github/` CI workflows reference `scripts/` (verified — only developer habits and docs do).

## 4. Staged Implementation Breakdown

### Stage 1: Pre-Move Audit & Destination Table
- **Stage 1, Item 1:** Build the complete file → destination table for all 23 root files: the entry's five folder lists plus the explicit stay-at-root list (`play_sound.bat`, `generate_test_meshes.py`, `README.md`).
- **Stage 1, Item 2:** Grep every script for internal path assumptions (`$PSScriptRoot` uses, sibling calls such as `run_app` invoking `build`, relative `..\` paths) and mark each hit for a Stage 2 path fix.
- **Stage 1, Item 3:** Grep docs for `scripts\` / `scripts/` invocations (root `README.md`, `.agents/plan_prompt.md`, tracker records) and classify each: wrapper-preserved or stay-at-root.

### Stage 2: Domain Moves With Path Fixes
- **Stage 2, Item 1 (`build-lifecycle-scripts`):** Move `build.bat`, `build.ps1`, `clean.bat`, `clean.ps1` into `scripts/build/` and adjust their internal paths (`build-lifecycle-scripts`).
- **Stage 2, Item 2 (`environment-setup-scripts`):** Move `setup_dependencies.bat`, `setup_dependencies.ps1` into `scripts/setup/` (`environment-setup-scripts`).
- **Stage 2, Item 3 (`application-runner-scripts`):** Move `run_app.*`, `run_benchmarks.*` into `scripts/run/` and re-point any cross-script calls (`application-runner-scripts`).
- **Stage 2, Item 4 (`demonstrator-dashboard-scripts`):** Move `dashboard.html`, `dashboard.hta`, `dashboard.bat`, `dashboard.ps1`, `dasjboard.bat`, `dasjboard.ps1`, `dashboard_server.ps1` together into `scripts/dashboard/` so `$PSScriptRoot` resolution keeps working (`demonstrator-dashboard-scripts`).
- **Stage 2, Item 5 (`ml-training-scripts`):** Move `train_models.*` and `verify_pose_import.py` into `scripts/ml/`, fixing any relative paths into `tools/training/` (`ml-training-scripts`).

### Stage 3: Wrappers, Index & Verification
- **Stage 3, Item 1 (`scripts-index-documentation`):** Add a thin delegation wrapper at `scripts/` root for every moved entry point (same filename, forwards to the subfolder with all arguments); each wrapper resolves its target relative to `%~dp0` / `$PSScriptRoot` (`scripts-index-documentation`).
- **Stage 3, Item 2:** Rewrite `scripts/README.md` as a directory index: one section per subfolder, wrapper policy, and the stay-at-root scripts with their reasons.
- **Stage 3, Item 3:** Verification pass — from the repository root, invoke every entry point (each root wrapper and each real script) far enough to prove path resolution (usage/help output or dry run); confirm `scripts/dashboard_server.ps1` still finds `dashboard.html`; run `node .ignore/scripts/check-orphan-references.js` (must report 0).

## 5. Definite Acceptance Criteria
1. All 23 files are either inside one of the five subfolders or on the documented stay-at-root list (its `Done when`, part 1).
2. Every root wrapper forwards correctly — invoking `scripts/build.ps1`-style root paths reaches the moved script with arguments intact (part 2).
3. Every script executes cleanly from the repository root: usage/help or dry-run output, no path errors (part 3).
4. `scripts/README.md` lists every file with its folder and purpose; the root `README.md` examples still work unchanged.
5. `check-orphan-references.js` reports 0; no script content changed beyond path adjustments.
