# 32_onion_knn_prototype_solver

**Status: declared, flow written, NOT RUN; gate pending owner confirmation.**

Smoke runs (`run_all.bat --quick`) prove the wiring only (PLAYGROUND_RULES rule 5). No number in this folder is a result yet.

- **Idea:** condense the training anchors into a small set of outcome-space prototypes (lossless at rho >= 0.97), give each prototype a plane bin, and answer a query from the prototypes with a calibrated hit rule. A hit reuses the plane with no inference; a miss falls through to ONNX.
- **Plan:** [`.ignore/implementation/plan_onion_knn_prototype_solver.md`](../../.ignore/implementation/plan_onion_knn_prototype_solver.md) (family A, lookup; backlog idea 32)
- **Interface spec:** [`.ignore/implementation/idea32_interfaces.md`](../../.ignore/implementation/idea32_interfaces.md) (the frozen `nosp_knn_prototype` CLI, thresholds JSON, `calibrate_hit.py` algorithm, gate)
- **Rules:** [`../PLAYGROUND_RULES.md`](../PLAYGROUND_RULES.md)

---

## Gate (declared before any result)

Declared in `scripts/run_flow.py` as `GATE` and `GATE_SPEC`. The text below is the plan's Stage 0 sentence:

> for every seed x split of the multi-shell dataset, the condensed kNN prototype solver satisfies the lossless invariant on all training anchors, its hits keep rho >= 0.97 on >= 97 % of non-flat held-out views with a non-flat hit rate >= 35 %, and on the scripted paths it skips >= 10 pp more inferences than the radius-map gate at equal or better % frames with rho >= 0.97

Per unit (one seed x one split) the criteria are:

| Metric | Criterion | Source |
|---|---|---|
| `precision_nonflat` | `>= 0.97` | `knn_proto` arm, `heldout_summary.csv`: precision of accepted non-flat test views, measured live on the real mesh |
| `hit_rate_nonflat` | `>= 0.35` | `knn_proto` arm: accepted non-flat / all non-flat test views |
| `invariant_ok` | `>= 1` | condense report at the gate k (5), **every** order seed: every training anchor is still served |
| `path_skip_gain_pp` | `>= 10.0` | minimum over the four paths of `100 * (skip_rate[knn_proto] - skip_rate[radius_map])` |
| `path_pct_pass_ok` | `>= 1` | **every** path: `pct_frames_pass[knn_proto] >= pct_frames_pass[radius_map]` |

`every` over the units: 3 seeds x 2 splits = 6 units in full, 1 seed x 2 splits = 2 units in quick. A full run with fewer measured rows is a FAIL that names the missing rows, never a PASS. `--dataset` in full mode is not a full run: it ends INCOMPLETE (exit 3) before any stage starts.

Flat views (headroom < 0.5 %) are excluded from the precision and hit-rate criteria (plan D5). All-view numbers are reported next to them.

**Missing radius-map baseline is INCOMPLETE.** If `nosp_validity_heatmap.exe` is not built, the flow still measures the paths (without `--radius-map`), writes the report, and ends INCOMPLETE (exit 3). The radius_map arm is the baseline of the path criteria, so it cannot be replaced by a constant or a stand-in.

Owner confirmation is still required before the full run (plan Stage 0 Item 1). Two readings of the path sentence were chosen for the declaration and are open for the owner:

1. "on the scripted paths" is read as **every path** (a strict conjunction across the four paths), not the mean over paths.
2. The path replay runs for **every unit** (each seed x split with its own thresholds), so that the gate is evaluated per unit. Idea 29 ran its paths on the first unit only.

---

## Stages

| # | Stage | What it does |
|---|---|---|
| 01 | `dataset` | Full: `nosp_datagen` with shells `0.4,1,4`, 1000 views, 64 rays, seeds 1337 / 2027 / 4242 (shared cache, same tags as idea 29). Quick: the cached `bunny_v1000_r64_seed1337_fixed.nospds`. `--dataset` overrides. Also writes each unit's `split.csv` (`id,fold`): **interleaved** (seeded permutation, 70 / 15 / 15) and **cap_holdout** (seeded unit axis `a`; test = largest `u.a`, calib = largest `u.(-a)` of the rest). Unit = `seed{s}_{split}`. |
| 02 | `condense` | `nosp_knn_prototype condense --k K --order-seed S` per unit, for every k in `k_values` (full 3, 5, 8; quick 5) and every order seed (full 0-4; quick 0). Reports reduction ratio, unremovable and unserved counts, `invariant_ok`. |
| 03 | `calibrate` | `nosp_knn_prototype signals --fold calib` at the gate k = 5, order seed 0. Then `calibrate_hit.py` (target 0.97, CP 95 %) writes `thresholds.json` (arm `knn_proto`), the precision / hit-rate curve (`curve.csv`, targets 0.90 - 0.99) and the chosen fit's stats. |
| 04 | `heldout_cpp` | `nosp_knn_prototype heldout` per unit: live re-measurement of every test view on the real mesh, arms `knn_proto` (the hit rule), `nearest_proto` (1-NN Voronoi label, always hits) and `constant` (most frequent calib-fold bin). |
| 05 | `paths` | `nosp_validity_heatmap` radius map on the dataset's mesh (anchors 64 / rays 32 full; 4 / 16 quick), when that binary is built. Then `nosp_knn_prototype paths` per unit with `--radius-map` (duration 10 s full, 1 s quick; rays 32 / 16). Arms `every_frame`, `knn_proto`, `constant`, `radius_map`. |
| 06 | `gate` | The one deciding stage. Writes `06_gate/reports/knn_prototype_summary.md` and returns `ctx.decide_gate(GATE_SPEC.evaluate(rows, expected=...))`. Full runs also copy the summary and per-unit CSVs to `.ignore/benchmark_results/onion_knn_prototype_solver/`. Quick runs never publish. |

### Calibration (`scripts/calibrate_hit.py`)

- Candidate grids come from the calibration fold's **eligible** rows (non-flat, with a prototype and a plane, no NaN signal): agree = 20 quantiles, margin = `m/k` (at most 6 values, always including 0), dist = 20 quantiles. Candidates are observed values (`method="lower"`).
- A triple is **feasible** when the one-sided Clopper-Pearson 95 % lower bound of non-flat precision (`pass_stored` among accepted non-flat rows) is at least 0.97.
- The choice is the feasible triple with the largest non-flat hit rate. Ties: higher precision, then larger `agree_min`, larger `margin_min`, smaller `dist_max`.
- No feasible triple: `feasible: false`, all thresholds `null`, the arm accepts nothing.
- A signal listed out of `--signals-enabled` is disabled and written as `null`.
- Labels come only from the measured columns `flat_stored` and `pass_stored` (rule 9). Comparisons are float32.
- Fitting uses the calibration fold only; a `test` row in the input is refused.

---

## Outputs

Under `playground/_output/32_onion_knn_prototype_solver/<mode>/`:

```
01_dataset/seed{s}_{split}/split.csv
02_condense/condense_summary.csv, seed{s}_{split}/k{k}_o{seed}/{model.nospknn, condense.json, prototypes.csv}
03_calibrate/seed{s}_{split}/signals_calib.csv, thresholds.json, curve.csv, calibrate_stats.json
04_heldout_cpp/seed{s}_{split}/heldout/heldout_summary.csv (+ heldout.csv, provenance.json)
05_paths/radius_map/map.nospvrm (when built), seed{s}_{split}/paths/summary.csv, frames.csv
06_gate/reports/knn_prototype_summary.md
verdict.json, state.json    (mode root)
```

`verdict.json` holds the gate verdict, the gate rows and the provenance (code hashes, binaries launched, ran vs resumed stages).

---

## Deviations from the plan and the interface spec

- **Condense runs for every k; calibration and gating use k = 5 only.** The reduction table covers k = 3, 5, 8. The hit rule, its thresholds and the gate are at k = 5.
- **Calibration uses the calibration fold only; the test fold gets no signals file.** The test-side numbers come from the live `heldout` run, which re-measures every test view. The conformal check of idea 29 is not repeated here.
- **Precision–hit-rate curve is a calibration-fold frontier.** It is reported and not gated. It gives the trade-off as a set of targets, not a test-side curve.
- **Path replay runs per unit**, not on the first unit only (see the open reading above).
- **Path replay is inside `nosp_knn_prototype paths`**, not `nosp_runtime_replay --predictor knn-proto`. `RuntimeReplay` is a P2 shared file and is not modified (the interface spec, deviation 3).
- **Radius map is optional at the binary level.** When `nosp_validity_heatmap.exe` is not built, the paths run without `--radius-map` and the gate ends INCOMPLETE. This keeps the path table visible without letting a missing baseline pass.
- **The hit rule is `KnnConfidenceGate` in the C++ tool** (interface spec, deviation 2). `calibrate_hit.py` chooses the same triple shape the C++ gate reads, and does not depend on idea 29's code.
- **`calibrate_hit.py` also writes the curve and a stats file**, which the interface spec does not list. They are extra outputs, not inputs to the thresholds.
- **Order seeds are deterministic per toolchain only.** `CondenseOutcome` shuffles with `std::mt19937_64` + `std::shuffle`, and `std::shuffle` is implementation-defined, so a non-zero `--order-seed` keeps different anchors on MSVC and on libstdc++. Seed 0 (identity order) matches everywhere. Compare kept sets across machines only when they used the same toolchain.
- **Condenser phase-1 fallback (k > 1).** A kept anchor can be outvoted by its kept neighbours. When a Hart pass adds nothing while that happens, the next non-kept anchor in order is added, so the lossless invariant always holds (worst case: every anchor is kept).

---

## How to run

```bat
playground\32_onion_knn_prototype_solver\run_all.bat --quick    rem smoke run: wiring only, never a verdict
playground\32_onion_knn_prototype_solver\run_all.bat --list     rem stages and resume status
playground\32_onion_knn_prototype_solver\run_all.bat            rem full run (not yet authorised, see Status)
```

Requires `build\bin\nosp_knn_prototype.exe`. Without it the flow stops INCOMPLETE (exit 3) in stage 01, before any dataset is generated. `build\bin\nosp_validity_heatmap.exe` is optional; without it the gate ends INCOMPLETE (exit 3) in stage 06.

Tests (not run by the flow):

```bat
python -m pytest tests\playground\test_onion_knn_prototype_solver.py
```

---

## Results

None yet. The first full result goes here, with its verdict and `reports/` link, once the owner has confirmed the gate and the run is done on a quiet machine.
