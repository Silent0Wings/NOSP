# NOSP Machine Learning Pipeline & Training

## Python Environment & Dependencies
All Python machine learning and training scripts require PyTorch, ONNX, and related dependencies installed in the dedicated virtual environment located at:
`tools/training/.venv/`

The system Python interpreter does not have `torch` installed globally; running bare `pytest` will fail with `ModuleNotFoundError: No module named 'torch'`.

## Running Tests
Run the test suite from the repository root using the virtual environment interpreter:

```powershell
tools\training\.venv\Scripts\python.exe -m pytest tools/training/tests/
```

The venv is Python 3.9.13. Exact package versions are pinned in `tools/training/requirements.lock`, and version ranges are in `pyproject.toml`.

Last recorded baseline: 121 passed, 3 skipped. The suite has grown since (see `tests/`), so this count is stale. It was not re-measured on 2026-11-09. Treat a run with no failures as the baseline and note the new count.

## Layout

| Path | Content |
|---|---|
| `nosp_train/` | Shared library: models, losses, data, export, sweeps, experiment helpers. |
| `nosp_*_schema.py`, `nosp_hier_features.py` | Python readers for the C++ dataset formats (flat, family, depth-plane, gradient, hierarchical, structure). |
| `train_model1.py`, `model1_generalizer.py`, `model1_tune.py`, `model1_cost_gate.py` | Model 1 training, tuning and cost gate. |
| `train_model3.py`, `train_model4.py`, `train_model5.py`, `model3_depth_plane.py`, `predict_model3.py` | Models 3, 4 and 5. |
| `model2_learned_lut.py`, `model2_path_memorization.py` | Model 2 look-up-table experiments. |
| `train_recursive_predictor.py`, `eval_recursive_predictor.py`, `tune_recursive_predictor.py` | Recursive node-wise predictor (ideas 09 and 59). |
| `train_algo_depth.py`, `train_splat_cutoff.py`, `train_svm_surface.py`, `view_parameter_predictor.py` | Other predictors used by playground ideas. |
| `export_*.py`, `quantize_onnx.py`, `onnx_provenance.py`, `onnx_validation.py`, `make_ort_reference.py` | ONNX export, quantisation, provenance and checks. |
| `export_predictions.py` | Predictions of a trained run, for `nosp_eval`. |
| `make_*_fixture.py`, `make_pose7_parity_fixture.py` | Test fixtures, such as `make_bound_run_fixture.py` (the E09 demo run, see `scripts/README.md`). |
| `plot_*.py`, `cost_vector_degeneracy_report.py`, `mode_label_balance.py`, `run_ablations.py`, `inject_model1_regression.py` | Plots, reports and ablations. |
| `configs/` | YAML configs for Model 1 and the sweep grid. |
| `runs/`, `scratch/` | Generated output. |
| `tests/` | pytest suite. |
