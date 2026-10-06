# Implementation Plan: conftest.py Bootstrap for Order-Independent Python Tests

**Feature Name:** `python-tests-order-dependent-import`
**Plan Status:** 🟡 Planned
**Target Files:**
- `tools/training/tests/conftest.py` (new — the single bootstrap point)
- `tools/training/tests/test_view_depth_head.py` (the file that fails standalone)
- `tools/training/tests/` (remaining files carrying private `sys.path` bootstraps)
**Architectural References:**
- Backlog entry: `python-tests-order-dependent-import` in `.ignore/todo/todo.md` (line 1637)
- `.agents/AGENTS.md` — "Directory Roles & Boundaries": `tools/training/` is the Python 3 / PyTorch pipeline; its tests live in `tools/training/tests/`

---

## 1. Problem Statement & Scope

### 1.1 Problem
`tools/training/tests/` has no `conftest.py`, so test files are order-dependent. `pytest tools/training/tests/test_view_depth_head.py` FAILS standalone with `ModuleNotFoundError: No module named 'nosp_schema'` (reproduced 2026-10-06) but passes inside the full suite, because an earlier file — `test_mode_head.py`, which carries its own `sys.path` bootstrap at lines 35-39 — has already inserted `tools/training` into `sys.path`. The suite's green depends on collection order and on which sibling happened to run first.

### 1.2 Scope
- Add a `conftest.py` that performs the `sys.path` insertion once for the whole directory.
- Sweep every file under `tools/training/tests/` for private bootstraps and delete the per-file copies once conftest owns it.

### 1.3 Non-Goals
- No changes to test logic, assertions, fixtures, or dependencies (including the venv situation — see `python-tests-need-venv-interpreter` for the interpreter invocation).
- No `pytest.ini`/`pyproject.toml` configuration and no restructure of the test directory.
- No new tests — this is import plumbing only.

## 2. Architectural Principles & Golden Rules
- **Single source of truth for bootstrap:** one insertion point (conftest) instead of N drifting copies.
- **Every file must stand alone:** `pytest <single-file>` from the repository root is the invariant, not an accident of collection order.
- **Least-change:** conftest mirrors the proven pattern already in `test_mode_head.py` lines 34-39 (`TESTS_DIR`/`TRAINING_DIR`/`REPO_ROOT` insertion) — reuse it, do not invent a new mechanism.
- **English only; reference hygiene** — cite only existing paths.

## 3. Already-Implemented / Baseline State
- No `conftest.py` exists under `tools/training/tests/` (verified: none anywhere outside `.venv` site-packages).
- 14 of the 15 test files carry a private `sys.path` bootstrap: `test_ablations.py`, `test_composite_loss.py`, `test_dataset_branch.py`, `test_dataset_regeneration.py`, `test_experiment_infra.py`, `test_feature_encoder.py`, `test_losses.py`, `test_model1_trainer.py`, `test_model1_generalizer.py`, `test_model2_lut_export.py`, `test_mode_head.py`, `test_onnx_contract.py`, `test_preprocessor.py`, `test_schema.py`.
- `test_view_depth_head.py` is the exception: it imports `nosp_schema` and `nosp_train` (lines 34-35) with NO bootstrap — the standalone failure the entry records.
- The reference pattern exists verbatim in `test_mode_head.py`: computes `TESTS_DIR`/`TRAINING_DIR`/`REPO_ROOT` from `__file__` and inserts `TRAINING_DIR` and `REPO_ROOT` into `sys.path` guarded by membership tests.
- Baseline suite result (venv interpreter): 121 passed, 3 skipped.

## 4. Staged Implementation Breakdown

### Stage 1: Reproduction & Inventory
- **Stage 1, Item 1:** Using the venv interpreter, reproduce the standalone failure: `tools\training\.venv\Scripts\python.exe -m pytest tools/training/tests/test_view_depth_head.py` -> `ModuleNotFoundError: No module named 'nosp_schema'`.
- **Stage 1, Item 2:** Record the inventory above as the sweep checklist: 14 bootstrapped files, noting each file's variant (module-level `if ... not in sys.path` vs inside-a-helper insertion) so none is missed.
- **Stage 1, Item 3:** Run the full suite once for the pre-change baseline (expect 121 passed, 3 skipped).

### Stage 2: conftest Bootstrap & Sweep
- **Stage 2, Item 1:** `add-conftest-bootstrap`: create `tools/training/tests/conftest.py` performing the `test_mode_head.py` pattern — derive `TRAINING_DIR` (= `tools/training`) and `REPO_ROOT` from `__file__`, insert both into `sys.path` if absent. Module level, no fixtures needed.
- **Stage 2, Item 2:** `sweep-remaining-files`: remove the private bootstrap block from each of the 14 files, deleting the now-dead `sys`/`Path` imports that existed only for it, and leave every other line untouched.
- **Stage 2, Item 3:** Grep the directory for remaining `sys.path` insertions — only `conftest.py` may remain.

### Stage 3: Verification
- **Stage 3, Item 1:** `add-conftest-bootstrap` exit gate: `test_view_depth_head.py` passes standalone (Stage 1, Item 1's exact command now green).
- **Stage 3, Item 2:** Per-file sweep proof: run every file in `tools/training/tests/` standalone, one fresh interpreter each — each invocation passes (skips allowed only for the suite's existing 3 environment skips).
- **Stage 3, Item 3:** Full suite via the venv interpreter matches the Stage 1 baseline exactly (121 passed, 3 skipped — no test gained or lost).

## 5. Definite Acceptance Criteria
1. `pytest tools/training/tests/<any-single-file>.py` passes standalone for every file in the directory — the entry's Done-when, measured by the exhaustive Stage 3, Item 2 loop.
2. The entry's `add-conftest-bootstrap` sub-task is complete: `conftest.py` exists and is the only place `sys.path` is mutated.
3. The entry's `sweep-remaining-files` sub-task is complete: grep shows zero per-file bootstraps left in the 14 previously bootstrapped files.
4. The full-suite result is unchanged from baseline (121 passed, 3 skipped) — plumbing changed, behavior did not.
