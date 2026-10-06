# Implementation Plan: Headroom Ceiling Pre-Check and Baseline Rows

**Feature Name:** `headroom-ceiling-precheck`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry A3
**Closes:** `offline-headroom-evaluator` → `baseline-rows` (open since the entry was ticked)
**Depends on:** `bunny-ground-truth-dataset`, `dataset-fingerprint-chain`; consumes per-family vectors from `split-family-registry` once that lands (axis-only until then)
**Target Files:**
- `src/tools/HeadroomAudit.cpp` (new `nosp_headroom_audit` executable), `CMakeLists.txt`
- `src/spatial/HeadroomEvaluator.cpp`, `include/nosp/spatial/HeadroomEvaluator.hpp` (baseline rows in `nosp_eval`)
- `tests/spatial/test_headroom_audit.cpp` (new), `tests/spatial/test_headroom_evaluator.cpp`

---

## 1. Problem Statement & Scope

### 1.1 Problem
The project trained, exported, quantized and gated a model before anyone measured whether the labels contained anything worth learning. On the synthetic dataset:

| | Model 1 | const (X, 0.50) | random | oracle |
|---|---:|---:|---:|---:|
| interleaved C/C_SAH | 1.06083 | 1.00179 | 1.06503 | 0.99720 |
| cap-holdout C/C_SAH | 1.06420 | 1.00000 | 1.08061 | 0.99995 |

These numbers come from ad-hoc scripts in `build/` (`m2_rescope_metrics.py`, `m2_cost_surface.py`), not from any pipeline stage. The oracle ceiling was 0.28%, and **0 of 153 fixed cells beat SAH on average**. A one-command audit would have shown this on day one.

`nosp_eval` also never implemented `baseline-rows` (`todo.md` `offline-headroom-evaluator`: "**NOT DONE.** No baseline rows are emitted").

### 1.2 Scope
`nosp_headroom_audit --dataset X [--family axis|view_depth|camera_frame|free|pca|all] [--min-oracle-headroom-pct 1.0]` reads only the dataset (no model) and writes a markdown + CSV report:
- per family: oracle C/C_SAH mean, median, p10, p90; % of views where the oracle beats SAH by ≥ 1%;
- **best constant cell** (argmin over cells of the mean cost ratio) and its ratio;
- **random** baseline (seeded, valid cells only), **median-split**, **PCA-split** (when the family vector exists);
- near-tie fraction, `+inf` fraction per cell;
- **verdict**: `LEARNABLE` if the oracle beats both SAH and the best constant cell by ≥ `--min-oracle-headroom-pct` on the mean; otherwise `NOTHING TO LEARN` (exit code 5).

`nosp_eval` gains the same baseline rows beside the model row, on the same held-out views, so every gate report shows Model vs const vs random vs oracle vs SAH.

### 1.3 Non-Goals
- No model training or inference.
- No re-scoring with fresh BVH builds (the cost vectors are already exact measurements).

## 2. Golden Rules
1. **Measure the ceiling before the climb.** The pipeline orchestrator (`pipeline-runner-orchestrator`) runs this stage before `train` and stops on exit 5 unless `--force-train` is given. If forced, the train stage manifest carries `"headroom_verdict": "NOTHING TO LEARN (forced)"`.
2. **The constant baseline is the bar, not SAH.** A model that does not beat the best constant cell has learned nothing view-dependent, whatever its SAH number.
3. **`+inf` candidates are excluded from every argmin**, and they count against a model only if it predicts one (as `nosp_eval` already does).
4. **Deterministic.** The random baseline uses a fixed, recorded seed.

## 3. Baseline State (verified 2026-10-06)
- `HeadroomEvaluator` computes the efficiency ratio η with an SAH denominator and the grid optimum (`m2_gate_*.md` "Run Parameters"), and looks up `axis*51 + round(offset*50)`.
- The 153-cost vector and `sahCost` per record are already in the dataset, so every baseline is a pure function of the file.
- The Python analysis scripts in `build/m2_*.py` hold the exact formulas used for the table above. Port the formulas and cross-check against those numbers (see the HTP row `D`).

## 4. Implementation Stages
1. A library function `AuditHeadroom(const DatasetView&, const AuditConfig&) -> AuditReport` in `HeadroomEvaluator.cpp` (pure; no I/O).
2. The `nosp_headroom_audit` CLI wraps it, writes `<out>.md` and `<out>.csv`, and sets the exit code from the verdict.
3. `nosp_eval`: compute baseline rows for the matched held-out view set; add a "Baselines (same views)" table; add a verdict line "Model vs best-constant: BETTER/WORSE by x%".
4. Once `split-family-registry` lands: iterate families from the `.nospfam` sidecar; until then `--family axis` only, and `all` errors with "family sidecar absent".

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_headroom_audit.cpp :: constant_cell_argmin` | hand-built 4-view × 153-cell fixture with known means → the chosen cell and its ratio match to 1e-6 |
| U | `... :: inf_cells_excluded` | a cell that is `+inf` on one view is never chosen as best constant |
| U | `... :: oracle_is_lower_bound` | for every view, the oracle ≤ every baseline and ≤ SAH-relative cost of any finite cell |
| N | `... :: flat_surface_says_nothing_to_learn` | fixture with identical cost vectors across views (oracle == best constant) → verdict `NOTHING TO LEARN`, exit 5 |
| N | `... :: sah_already_optimal_says_nothing_to_learn` | fixture with oracle == SAH (±0.1%) → exit 5 |
| I | `... :: learnable_fixture_passes` | fixture where the per-view best cell rotates across views with 10% headroom → `LEARNABLE`, exit 0 |
| D | `... :: reproduces_m2_rescope_numbers` | on `m1_dataset_5000.nospds` (if present): const (X, 0.50) interleaved ratio = 1.00179 ± 1e-5 and oracle = 0.99720 ± 1e-5 (the published numbers) → proves the port is faithful |
| D | `... :: random_baseline_seeded` | two runs → identical random row |
| G | `test_headroom_evaluator.cpp :: eval_report_has_baseline_rows` | every `nosp_eval` report contains const, random and oracle rows, and the model's η is shown beside them |
| G | `... :: model_below_constant_is_flagged` | predictions equal to random → the report line says `WORSE than best constant` |
| E | `.ignore/benchmark_results/headroom_audit_bunny.md` | an audit of the bunny dataset, with the command line |

## 6. Risks & Mitigations
- **The bunny may also say NOTHING TO LEARN.** Then that is the finding, recorded honestly, and the project pivots to the families or levels that the audit shows as learnable (this is why the audit iterates families).

## 7. Verification Commands
```
ctest --test-dir build -C Release -R "headroom" --output-on-failure
build\bin\nosp_headroom_audit.exe --dataset .ignore\benchmark_results\bunny_dataset_5000.nospds --out .ignore\benchmark_results\headroom_audit_bunny
```

## 8. Done When
- `nosp_headroom_audit` exists, reproduces the published synthetic numbers, and has been run on the bunny dataset with its verdict recorded.
- `nosp_eval` reports carry baseline rows (this closes `baseline-rows`).
- The orchestrator refuses to train on a `NOTHING TO LEARN` dataset without an explicit, recorded override.
