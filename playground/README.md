# Playground — one folder per idea

Each folder is one end-to-end idea we are testing. Its `run_all.bat` runs the
whole flow A to Z (dataset → audit → train → eval → report) and writes
everything inside that folder.

```
playground/
  _shared/                  env.bat (paths + build/venv checks), flow_common.py (helpers)
  NN_idea_name/
    run_all.bat             A-to-Z entry point
    README.md               idea, status, results
    scripts/run_flow.py     the flow
    configs/                idea-specific configs
    data/  runs/            generated, git-ignored
    reports/                results
```

Prerequisites: a Release build (`build/bin/`) and the training venv
(`tools/training/.venv`). `_shared/env.bat` checks both and exits 2 if missing.

**Rules: [`PLAYGROUND_RULES.md`](PLAYGROUND_RULES.md)** (binding for every folder).
In short, `run_all.bat` returns the decision as its exit code: **0 PASS**,
**4 FAIL**, **3 INCOMPLETE / NOT_IMPLEMENTED**, **1 ERROR**, **2 environment
missing**, and every run writes `_output/<idea>/<mode>/verdict.json`. All generated
outputs live under `playground/_output/<idea_name>/<mode>/` (`full/` or `quick/`) in numbered stage directories.

Compare all ideas: `compare_all.bat` (read verdicts) or
`compare_all.bat --run [--quick]` (run every flow first).

Review every idea's verdict, gate, stage plots and reports in the browser, and record
keep / omit decisions: `scriptsiewer.bat` (see `tools/viewer/README.md`).

Shared engine code (C++ tools, `tools/training/`) is used in place, not
copied into each folder. Idea folders own their scripts, configs, data,
runs and reports.

| Folder | Status | todo.md entry |
|---|---|---|
| `01_axis_split_model1` | **CLOSED** — M2 FAIL, frozen, runnable | `m2-rerun-on-bunny`, `model1-multidistance-accuracy-collapse` |
| `02_view_depth_shift` | **OPEN** — steps 1-2 of 6 | `view-depth-shift-predictor`, `view-depth-camera-to-object-slide` |
| `03_camera_frame_split_family` | open, empty | `camera-frame-split-family` |
| `04_free_oriented_split_family` | open, empty | `free-oriented-split-family` |
| `05_pca_split_family` | open, empty | `pca-split-family` |
| `06_multi_level_mixed_family_labels` | open, empty | `multi-level-mixed-family-labels` |
| `07_asymmetric_split_depth` | open, empty | `asymmetric-split-depth-experiment` |
| `08_depth_and_plane_predictor` | open, empty | `depth-and-plane-predictor` |
| `09_recursive_node_wise_predictor` | **CLOSED** — full run PASS (cost ratio 0.6138, 12/12 held-out, autoregressive eval; model/heuristic 0.972); `depth-latency-budget` sub-task NOT met (p99 988.9 µs) and documented | `recursive-node-wise-predictor` |
| `10_partitioner_gradient_whole_view` | open, empty | `partitioner-gradient-whole-view` |
| `11_partitioner_gradient_mesh_chunks` | open, empty | `partitioner-gradient-mesh-chunks` |
| `12_partitioner_gradient_frustum_cells` | open, empty | `partitioner-gradient-frustum-cells` |
| `13_partitioner_gradient_algorithm_depth` | open, empty | `partitioner-gradient-algorithm-depth` |
| `14_per_view_structure_selection` | IMPLEMENTED 2026-10-16, not yet run | `per-view-structure-selection` |
| `15_model2_learned_lut` | open, empty | `model2-learned-lut` |
| `16_view_conditioned_parameter_predictor` | open, empty | `view-conditioned-parameter-predictor` |
| `17_cross_mesh_generalization` | open, empty | `cross-mesh-generalization` |
| `26_path_segment_swap_scheduler` | **IMPLEMENTED, NOT RUN** (2026-10-16) — tools, Model 5 and flow built and unit-tested; no data collected, no training | `path-segment-swap-scheduler`, `path-segment-swap-scheduler-run` |

Not given folders (infrastructure or reporting, not a testable idea on its
own): `split-family-registry`, `family-comparison-report`, the
inference-cache entries (section K), engine/runtime entries.
