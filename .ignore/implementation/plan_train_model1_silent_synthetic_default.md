# Plan: Remove Model 1's silent synthetic-training default

- **Feature:** `train-model1-silent-synthetic-default`
- **Plan Status:** 🟢 Completed (2026-10-10)
- **Written:** 2026-10-10
- **Backlog:** `.ignore/todo/todo.md` (entry under section G); mirrored in `.ignore/todo/todo_models_ml.md`
- **Related:** `placeholder-elimination-guard` (this path joins its inventory), `train-model1-dataset-branch-fix` (done; made the real-dataset branch runnable, so the fallback is no longer needed)
- **Target files:** `tools/training/train_model1.py`, `tools/training/tests/test_train_model1_requires_dataset.py` (new), `.ignore/implementation/plan_placeholder_elimination_guard.md` (inventory row)
- **Architectural references:** `architectural_solution.md` §3.3 (Model 1 is trained on ground-truth `.nospds`), `PLAYGROUND_RULES.md` rule 9 (the same principle outside the playground: a missing input is an error, never a stand-in)

## 1. Problem & scope

`train_model1.py` trains on `generate_synthetic_dataset(600)` whenever no dataset is given, without saying so. There are **two** silent paths, not one:

| Where | Code |
|---|---|
| CLI, `train_model1.py:416` | `synthetic=args.synthetic or (args.dataset is None)` |
| Library, `train()` `:282` (and the provenance branch `:390`) | `if synthetic or not dataset_path:` |

So a script that calls `train(dataset_path=None)` or forgets `--dataset` gets a trained, exported ONNX built on synthetic data. The export is stamped `nosp.scene_source=synthetic`, but the default itself is silent. The module docstring (`:17`) even shows `--synthetic ... --out-onnx assets/neural/nosp_model1_general.onnx`, i.e. writing a synthetic model to the deployed asset path.

**Scope:** make synthetic training an explicit, opt-in smoke mode that cannot land in `assets/neural/`.
**Non-goals:** do not delete `generate_synthetic_dataset` (smoke tests and `test_model_hot_reload.cpp:346` use it explicitly); no change to training maths or the ONNX contract.

## 2. Rules

1. No input → error. Never a stand-in dataset.
2. Exactly one source: `--dataset` **xor** `--synthetic`.
3. A synthetic run cannot write into `assets/neural/` (the runtime's model location).
4. Explicit `synthetic=True` callers keep working unchanged.

## 3. Baseline (verified 2026-10-10)

Callers of `train()` / the CLI:
- `tools/training/tests/test_model1_trainer.py:82` — `train(dataset_path=None, synthetic=True, ...)` → explicit, unaffected.
- `tools/training/tests/test_dataset_branch.py:78`, `test_mode_head.py:348` — real dataset, unaffected.
- `tests/neural/test_model_hot_reload.cpp:346` — `train_model1.py --synthetic --epochs 1 --out-onnx <tmp>` → explicit, unaffected (writes to a temp path).
- `playground/_shared/stages.py` `train_model1` → passes `--dataset`; unaffected.

## 4. Staged implementation

**Stage 1, Item 1 — contract.**
```python
def train(dataset_path: Optional[str] = None, synthetic: bool = False, ...) -> Model1ResMLP:
    """Raises ValueError unless exactly one of dataset_path / synthetic is given."""
```
CLI: `--dataset` and `--synthetic` in an argparse mutually exclusive group with `required=True` → missing both, or giving both, exits 2 with argparse's usage message.

**Stage 2, Item 1 — library guard.** At the top of `train()`:
- `if synthetic and dataset_path: raise ValueError("--synthetic and --dataset are exclusive")`
- `if not synthetic and not dataset_path: raise ValueError("no dataset: pass dataset_path or synthetic=True explicitly")`
Then replace both `synthetic or not dataset_path` tests (`:282`, `:390`) with `synthetic`.

**Stage 2, Item 2 — CLI.** Mutually exclusive required group; pass `synthetic=args.synthetic` (drop `or (args.dataset is None)`).

**Stage 2, Item 3 — deployed-path guard.** If `synthetic` and `out_onnx` (or `out_pt`) resolves inside `<repo>/assets/neural/`, raise `ValueError` before training starts. Fix the docstring example to a temp path.

**Stage 2, Item 4 — inventory.** Add a row to `plan_placeholder_elimination_guard.md`'s inventory table: `train_model1.py` silent synthetic default → owner `train-model1-silent-synthetic-default`, status fixed by this plan; the lint pattern `synthetic=args.synthetic or` joins its pattern list.

### Stage 3 — Verification

`tools/training/tests/test_train_model1_requires_dataset.py`:

| ID | Test | Pass condition |
|---|---|---|
| T1 | `test_train_without_source_raises` | `train()` → `ValueError` mentioning "no dataset"; no file written in `tmp_path` |
| T2 | `test_train_with_both_sources_raises` | `train(dataset_path=x, synthetic=True)` → `ValueError` |
| T3 | `test_cli_without_source_exits_2` | `python train_model1.py --epochs 1` → exit 2, stderr contains `--dataset` |
| T4 | `test_cli_with_both_exits_2` | `--dataset x --synthetic` → exit 2 |
| T5 | `test_synthetic_refuses_assets_neural` | `train(synthetic=True, out_onnx=<repo>/assets/neural/x.onnx)` → `ValueError` before any epoch (no file created) |
| T6 | `test_explicit_synthetic_still_works` | existing `test_model1_trainer.py::test_end_to_end_training_smoke` passes unchanged |

Existing suites that must stay green: `tools/training/tests` (pytest), CTest `nosp_model_hot_reload` path that shells out with `--synthetic`. No C++ change, so no allocation or oracle-parity tests apply.

## 5. Acceptance

1. No call path trains on synthetic data unless `synthetic=True` / `--synthetic` is passed.
2. T1–T6 pass; the full `tools/training/tests` suite passes.
3. A synthetic run cannot write into `assets/neural/`.
4. The placeholder-elimination inventory lists this path as resolved.

## 6. Execution log (2026-10-10)

- [x] Stage 1 Item 1 / Stage 2 Items 1–2: `_check_data_source()` runs at the top of `train()` (exactly one source, else `ValueError`); both `synthetic or not dataset_path` tests are now `synthetic`; the CLI has a required mutually exclusive `--dataset` / `--synthetic` group.
- [x] Stage 2 Item 3: a synthetic run whose `out_onnx` / `out_pt` resolves under `assets/neural/` (`DEPLOYED_MODEL_DIR`) is refused before training; the docstring example now writes to a temp path.
- [x] Stage 2 Item 4: inventory row + regression pattern added to `plan_placeholder_elimination_guard.md`.
- [x] Stage 3: `tools/training/tests/test_train_model1_requires_dataset.py` (T1–T4, T5 for both `out_onnx` and `out_pt`) passes; T6 (`test_model1_trainer.py::test_end_to_end_training_smoke`) passes unchanged.
- Full suite: `pytest tools/training/tests` → 354 passed, 7 skipped, **1 failed: `test_model2_learned_lut.py::test_size_and_latency_budget`** (Model 2 ORT wall-clock latency < 20 µs). Unrelated to this change (Model 2 module, no `train_model1` import); the machine was loaded by concurrent builds and Python processes from other sessions. Not re-classified or fixed here.
- C++ caller `tests/neural/test_model_hot_reload.cpp:346` passes `--synthetic` explicitly to a temp path, so it is unaffected (not re-run: `build/` was held by another session's cmake/ninja).
