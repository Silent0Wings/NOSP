# Implementation Plan: Pinned, Reproducible Python Training Environment

**Feature Name:** `python-training-environment`
**Plan Status:** 🟢 Completed
**Target Files:**
- `tools/training/pyproject.toml` (planned — does not exist yet)
- `tools/training/requirements.lock` (planned — lock file, does not exist yet)
- `tools/training/nosp_train/` (add the four missing layout modules beside the existing `losses.py` / `train.py`)
- `scripts/train_models.ps1`, `scripts/train_models.bat` (rewire to the real entry points)
- `tools/training/tests/` (smoke test for the 64-record synthetic fixture)
**Architectural References:**
- Backlog entry: `python-training-environment` in `.ignore/todo/todo.md` (Phase 2: Machine Learning & Model Training block)
- `.agents/AGENTS.md` — "Directory Roles & Boundaries" item 2: `tools/training/` is reserved exclusively for Python 3 / PyTorch training scripts

---

## 1. Problem Statement & Scope

### 1.1 Problem
`tools/training/` has no dependency manifest at all: no `pyproject.toml`, no `requirements.txt`, no lock file anywhere in the repository (the only install guidance is an unpinned `pip install torch onnx onnxruntime numpy matplotlib jupyterlab` line in `notebooks/README.md`). The tree runs on an ad-hoc `tools/training/.venv/` whose exact package versions are not recorded, so a fresh clone cannot reproduce the training environment. Additionally, `scripts/train_models.ps1` and `scripts/train_models.bat` gate on `tools\training\export_onnx.py`, which does not exist, so both print "not yet scaffolded" and exit 0 without ever training — the "one script invocation" path is dead today.

### 1.2 Scope
- Pin `torch`, `onnx`, `onnxruntime`, `numpy`, `pytest`, `pyyaml` via `pyproject.toml` plus a lock file (`dependency-pinning`).
- Align `nosp_train/` with the target package layout (`package-layout`).
- Rewire `scripts/train_models.ps1` / `.bat` to create the venv and invoke the real CLIs (`script-wiring`).
- Add a CI-style smoke: `pytest` plus a 1-epoch training run on a 64-record synthetic fixture (`ci-smoke`).

### 1.3 Non-Goals
- No changes to training math, model architectures, or ONNX contracts.
- No CI service configuration (no workflow files exist in the repository; the smoke gate is script-invoked).
- No production C++ (`src/`, `include/nosp/`), no `CMakeLists.txt` changes — planning mode.

## 2. Architectural Principles & Golden Rules
- **Reproducibility over convenience:** the lock file is the source of truth; the venv is disposable and rebuildable from it.
- **Directory boundary:** everything stays under `tools/training/` and `scripts/` per `.agents/AGENTS.md`.
- **Thin CLIs, one package:** existing script names keep working as entry points; shared logic lives in `nosp_train/`.
- **English only** for all manifests, comments, and script output (Plan Prompt LANGUAGE DIRECTIVE).
- **Reference hygiene:** never write a non-existent path into a tracker or doc — the reference checker counts it as broken.

## 3. Already-Implemented / Baseline State
- `tools/training/nosp_train/` is an importable package (`__init__.py`) containing `ablations.py`, `experiment.py`, `loss.py`, `losses.py`, `model1.py`, `model1_architecture.py`, `sweep.py`, `train.py`, `train_model1.py` — of the six target layout modules (`data`, `models`, `losses`, `train`, `export`, `eval`) only `losses` and `train` exist today.
- 15 pytest files already exist under `tools/training/tests/` (losses, composite loss, mode head, preprocessor, schema, ONNX contract, etc.).
- Root scripts present: `dataset_preprocessor.py`, `model1_generalizer.py`, `train_model1.py`, `export_model2_onnx.py`, `quantize_onnx.py`, `export_predictions.py`, `run_ablations.py`, `feature_encoder.py`, `nosp_schema.py`.
- `scripts/train_models.ps1` and `.bat` reference two non-existent files (`export_onnx.py`, `model2_learned_lut.py`) and therefore never run the pipeline.
- A working `tools/training/.venv/` exists but is unpinned and undocumented.

## 4. Staged Implementation Breakdown

### Stage 1: Dependency Pinning
- **Stage 1, Item 1:** Inventory imports across `tools/training/*.py`, `tools/training/nosp_train/`, and `tools/training/tests/`; record the exact proven versions of `torch`, `onnx`, `onnxruntime`, `numpy`, `pytest`, `pyyaml` from the current venv.
- **Stage 1, Item 2:** Write `tools/training/pyproject.toml`: project metadata, pinned `dependencies`, and `[tool.pytest.ini_options]` pointing at `tools/training/tests/` (`dependency-pinning`).
- **Stage 1, Item 3:** Generate `tools/training/requirements.lock` from the proven versions (`pip freeze` of the working venv) and document the refresh procedure in a `pyproject.toml` comment (`dependency-pinning`).
- **Stage 1, Item 4:** Rebuild the venv purely from `pyproject.toml` + lock in a scratch location and run `python -m pytest tools/training/tests` to prove the pins are sufficient (`dependency-pinning`).

### Stage 2: Package Layout & Script Wiring
- **Stage 2, Item 1:** Add `nosp_train/data.py`, `nosp_train/models.py`, `nosp_train/export.py`, `nosp_train/eval.py` as façade modules re-exporting the existing implementations (`dataset_preprocessor`/`nosp_schema` surface, `model1`/`model1_architecture`, export helpers, evaluation helpers). Scoped assumption: façade-first, no physical file moves — 15 test modules import the current module names, and moving files is out of scope for a Low-difficulty entry (`package-layout`).
- **Stage 2, Item 2:** Keep every existing root script name as a thin CLI entry point; no renames (`package-layout`, `script-wiring`).
- **Stage 2, Item 3:** Rewire `scripts/train_models.ps1`: create `tools/training/.venv` from `pyproject.toml` + lock when missing, activate it, then invoke the real entry points (`dataset_preprocessor.py`, `train_model1.py`, `export_model2_onnx.py`), dropping the `export_onnx.py` early-exit gate (`script-wiring`).
- **Stage 2, Item 4:** Mirror the same wiring in `scripts/train_models.bat` (delegate to the `.ps1` or duplicate the steps verbatim) (`script-wiring`).

### Stage 3: Smoke Verification
- **Stage 3, Item 1:** Add a 64-record synthetic fixture path for smoke training (parameterize the existing synthetic generator down from its current 600 records, or add a fixture writer in `tools/training/tests/`) and cover it with a pytest smoke that runs 1 epoch end-to-end (`ci-smoke`).
- **Stage 3, Item 2:** Run the full `python -m pytest tools/training/tests` inside the rebuilt venv; all 15 existing files plus the new smoke pass (`ci-smoke`).
- **Stage 3, Item 3:** Execute the one-invocation gate: a single `scripts/train_models.ps1` run from a checkout with no venv bootstraps the environment and completes the fixture training with exit code 0.

## 5. Definite Acceptance Criteria
1. `tools/training/pyproject.toml` + `tools/training/requirements.lock` pin `torch`, `onnx`, `onnxruntime`, `numpy`, `pytest`, `pyyaml`, and a venv rebuilt from them passes the whole pytest suite (`dependency-pinning`, `ci-smoke`).
2. `nosp_train/` contains all six layout modules (`data`, `models`, `losses`, `train`, `export`, `eval`), and all existing script names still work as CLI entry points (`package-layout`).
3. `scripts/train_models.ps1` and `scripts/train_models.bat` no longer reference `export_onnx.py` / `model2_learned_lut.py` and create the venv themselves (`script-wiring`).
4. Exit gate for the entry's `Done when`: from a fresh checkout, one script invocation trains on a 64-record synthetic fixture for 1 epoch with `pytest` green and exit code 0.
5. Zero changes to production C++, `CMakeLists.txt`, or `.ignore/todo/*.md` by this plan's execution beyond the entry's own plan link.
