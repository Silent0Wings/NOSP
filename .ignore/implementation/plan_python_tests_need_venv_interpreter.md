# Implementation Plan: Document the Venv Interpreter for Python Tests

**Feature Name:** `python-tests-need-venv-interpreter`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Target Files:**
- `.agents/execute_prompt.md` (Step 3 "Compile & Validate", item 3 — the documented Python verification command)
- A new README file under `tools/training/` — the backlog names it `tools/training/README`, which is verified absent on the tree today and is created by this entry
**Architectural References:**
- Backlog entry: `python-tests-need-venv-interpreter` in `.ignore/todo/todo.md` (line 1502)
- `.agents/AGENTS.md` — "Directory Roles & Boundaries": `tools/training/` is the Python training pipeline whose tests are invoked from the repository root

---

## 1. Problem Statement & Scope

### 1.1 Problem
The documented Python test command fails on the system interpreter. `.agents/execute_prompt.md` Step 3 item 3 tells the reader to run `pytest tools/training/tests/`, but `torch` (and the rest of the ML dependencies) are installed only inside `tools/training/.venv`, so the bare command dies with `ModuleNotFoundError: No module named 'torch'`. Every reader must discover the venv by trial and error before they can verify Python work.

### 1.2 Scope
- Fix the verification directive in `.agents/execute_prompt.md` so it names the interpreter that actually has the dependencies: `tools\training\.venv\Scripts\python.exe -m pytest tools/training/tests/`.
- Create the entry-named README under `tools/training/` documenting the venv location, the working invocation, and the expected baseline result (121 passed, 3 skipped).

### 1.3 Non-Goals
- No dependency pinning or lockfile: no `requirements.txt` exists today and creating one is out of scope.
- No changes to any test file, pytest configuration, or the venv itself.
- No changes to CTest steps 3.1/3.2 (CMake/CTest directives stay as written).

## 2. Architectural Principles & Golden Rules
- **Document what runs:** a directive must be executable verbatim from the repository root on the machine it describes.
- **One canonical invocation:** the venv interpreter path is the single documented way to run the Python suite; no aliasing through `activate` scripts that depend on shell state.
- **English only** for all documentation edits (Plan Prompt LANGUAGE DIRECTIVE).
- **Reference hygiene:** cite only paths that exist; the README is explicitly created by this entry, not claimed as already present.

## 3. Already-Implemented / Baseline State
- `.agents/execute_prompt.md` lines 79-82: "3. For Python ML modules: `pytest tools/training/tests/`" — the broken directive.
- The venv exists: `tools/training/.venv/Scripts/python.exe` is present on the tree, and the backlog records that `tools\training\.venv\Scripts\python.exe -m pytest tools/training/tests/` passes 121 with 3 skipped.
- No README under `tools/training/` exists (verified by directory glob); the root `README.md` mentions Python only as a prerequisite (line 70) and documents no test command.
- The system-interpreter failure mode (`ModuleNotFoundError: No module named 'torch'`) is recorded in the backlog entry and reproduced by running bare `pytest` on a machine without global torch.

## 4. Staged Implementation Breakdown

### Stage 1: Baseline & Content Outline
- **Stage 1, Item 1:** Run `tools\training\.venv\Scripts\python.exe -m pytest tools/training/tests/` from the repository root and record the exact pass/skip counts as the documented baseline (backlog says 121 passed, 3 skipped — re-confirm at execution time).
- **Stage 1, Item 2:** Run bare `pytest tools/training/tests/` to re-confirm the `ModuleNotFoundError` failure mode the directive fix must prevent.
- **Stage 1, Item 3:** Outline the README: purpose of `tools/training/.venv`, the exact working command, the baseline counts, and how to locate the venv interpreter on Windows (`Scripts\python.exe`) — no invented bootstrap steps for dependencies the repo does not manage.

### Stage 2: Documentation Edits
- **Stage 2, Item 1:** `fix-the-directive`: replace the Step 3 item 3 command in `.agents/execute_prompt.md` with the venv-interpreter invocation, keeping the surrounding numbering and code-block style intact.
- **Stage 2, Item 2:** `document-the-venv`: create the README under `tools/training/` with the venv path, the working invocation, the expected baseline (121 passed / 3 skipped), and a one-line note that a bare system-interpreter `pytest` lacks `torch`.

### Stage 3: Verification
- **Stage 3, Item 1:** Execute the newly documented command exactly as written, copied from `.agents/execute_prompt.md`, in a fresh shell at the repository root: it must run green (121 passed, 3 skipped).
- **Stage 3, Item 2:** Execute the README's command the same way and confirm it matches the directive (one canonical invocation, no divergence).
- **Stage 3, Item 3:** `node .ignore/scripts/check-orphan-references.js` reports 0 problems (the README is now a real path any reference may use).

## 5. Definite Acceptance Criteria
1. The documented command in `.agents/execute_prompt.md` runs green on a clean checkout without the reader having to discover the venv — the entry's Done-when, satisfied verbatim by Stage 3, Item 1.
2. The entry's `document-the-venv` sub-task is complete: the README under `tools/training/` names the interpreter, the command, and the expected counts.
3. The entry's `fix-the-directive` sub-task is complete: no bare `pytest tools/training/tests/` remains as a verification step in `.agents/execute_prompt.md`.
4. Both documented commands are byte-identical to each other and to the invocation verified green in Stage 3.
