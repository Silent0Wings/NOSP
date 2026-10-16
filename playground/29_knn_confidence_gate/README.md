# 29_knn_confidence_gate

**Status: flow written, not run: full run pending owner gate confirmation and a quiet machine.**

Smoke runs (`run_all.bat --quick`) prove the wiring only (PLAYGROUND_RULES rule 5). No number in this folder is a result yet.

- **Idea:** kNN as a *validity signal*, not as the planner. Three cheap signals computed from neighbours' measured cost vectors (`s_dist`, `s_margin`, `s_agree`) decide whether a proposed split plane can be accepted or must be re-inferred.
- **Plan:** [`.ignore/implementation/plan_knn_confidence_gate.md`](../../.ignore/implementation/plan_knn_confidence_gate.md) (family C, backlog idea 29)
- **Interface spec:** the frozen `nosp_knn_confidence` CLI, `split.csv` and `thresholds.json` formats (plan section 4 and the orchestrator's interface note)
- **Rules:** [`../PLAYGROUND_RULES.md`](../PLAYGROUND_RULES.md)

---

## Gate (declared before any result)

Declared in `scripts/run_flow.py` as `GATE` and `GATE_SPEC`, verbatim:

> for every seed x split of the multi-shell dataset, the calibrated G1 gate keeps rho >= 0.97 on >= 97 % of accepted non-flat test poses with non-flat coverage >= 35 %, and its coverage is >= 10 pp above the distance-only gate calibrated to the same precision

Per unit (one seed x one split) the criteria are:

| Metric | Criterion | Source |
|---|---|---|
| `precision_nonflat` | `>= 0.97` | G1 arm, `heldout_summary.csv` (precision of accepted non-flat test poses, measured live on the real mesh) |
| `coverage_nonflat` | `>= 0.35` | G1 arm, non-flat coverage |
| `coverage_gain_pp` | `>= 10.0` | `100 * (coverage_nonflat[g1] - coverage_nonflat[distance_only])` |

`every` over the units: 3 seeds x 2 splits = 6 units in full, 1 seed x 2 splits = 2 units in quick. A full run with fewer measured rows is a FAIL that names the missing rows, never a PASS. `--dataset` in full mode is not a full run: it ends INCOMPLETE (exit 3) before any stage starts, because the full gate needs the three multi-shell seed datasets. `--dataset` is a quick/dev override only.

Flat poses (headroom < 0.5 %, `flat_live`) are excluded from the gate's precision and coverage (plan D5). All-pose numbers are reported next to them.

Owner confirmation of these numbers is still required before the full run (plan Stage 0 Item 1).

---

## Stages

| # | Stage | What it does |
|---|---|---|
| 01 | `dataset` | Full: `nosp_datagen` with shells `0.4,1,4`, 1000 views, 64 rays, seeds 1337 / 2027 / 4242 (cache tag `bunny_v1000_r64_seed{s}_shells0.4-1-4`). Quick: the cached single-radius `bunny_v1000_r64_seed1337_fixed.nospds`. `--dataset` overrides. |
| 02 | `split` | Per dataset and split, `split.csv` (`id,fold`). **interleaved**: seeded permutation, 70 / 15 / 15 train / calib / test. **cap_holdout**: `u = normalize(position - AABB centre)`, a seeded random unit axis `a`; test = the 15 % with the largest `u.a`, calib = the 15 % (of the rest) with the largest `u.(-a)`, rest train. Unit = `seed{s}_{split}`. |
| 03 | `signals` | `nosp_knn_confidence signals` for calib and test, for every k in `k_values` (full 3, 5, 8; quick 5). |
| 04 | `calibrate` | `fit_gate.py fit` on calib at the gate k = 5 (`thresholds.json`), and a sweep file per k (reported). `fit_gate.py conformal-check` on pooled calib + test (200 resplits full, 50 quick; reported, not gated). |
| 05 | `heldout_cpp` | `nosp_knn_confidence heldout --thresholds thresholds.json` per unit: live re-measurement of every test pose on the real mesh, every arm (`heldout_summary.csv`). |
| 06 | `paths` | `nosp_validity_heatmap --mesh <dataset mesh_path>` radius map (the dataset's own mesh, absolute path from provenance) (anchors 64 / rays 32 full; 4 / 16 quick), then `nosp_knn_confidence paths` on the first unit's thresholds, with `--radius-map` (duration 10 s full, 1 s quick; rays 32 / 16). Reported, not gated. |
| 07 | `gate` | The one deciding stage. Writes `07_gate/reports/knn_confidence_summary.md` and returns `ctx.decide_gate(GATE_SPEC.evaluate(rows, expected=...))`. |

### Arms

`g1` (all three signals), `distance_only`, `agree_only`, `margin_only`, `agree_margin`, `agree_dist`, `margin_dist`. Each arm is calibrated by the same procedure and reported in the signal ablation.

### Calibration (`scripts/fit_gate.py`)

- Candidate grids come from the calibration fold: agree 20 values, margin 6 values (`m/k`, always including 0), dist 20 values. Candidates are observed values (quantiles with `method="lower"`).
- Each arm searches the grid of its enabled signals. A setting is **feasible** when the one-sided Clopper-Pearson 95 % lower bound of non-flat precision is at least 0.97. The feasible setting with the largest non-flat coverage wins. Ties go to the higher lower bound, then to the stricter thresholds.
- An arm with no feasible setting is `feasible: false` with all thresholds `null`; it accepts nothing.
- Labels come only from the measured columns `flat_stored` and `pass_stored` (rule 9). Comparisons are float32, the precision of the C++ `KnnGateThresholds`.

---

## Outputs

Under `playground/_output/29_knn_confidence_gate/<mode>/`:

```
01_dataset/                 seed{s}/datagen.log
02_split/seed{s}_{split}/split.csv
03_signals/seed{s}_{split}/signals_{calib,test}_k{k}.csv
04_calibrate/seed{s}_{split}/thresholds.json, sweep_k{k}.json, conformal.json
05_heldout_cpp/seed{s}_{split}/heldout/heldout_summary.csv (+ heldout.csv)
06_paths/radius_map/map.nospvrm, 06_paths/paths/summary.csv, frames.csv
07_gate/reports/knn_confidence_summary.md
verdict.json, state.json    (mode root)
```

`verdict.json` holds the gate verdict, the per-unit gate rows and the provenance (code hashes, binaries launched, ran vs resumed stages).

---

## Deviations from the plan

- **Path replay is inside `nosp_knn_confidence paths`, not `nosp_runtime_replay --refit-gate`.** That option does not exist and needs a Model 1 ONNX. The oracle stands in for inference, as in `src/tools/OperationalLayerBenchmark.cpp`. `RuntimeReplay.*` is not modified.
- **Path names** come from `nosp/camera/CameraPathScript.hpp`: `slow_orbit`, `fly_through`, `subpixel_jitter`, `fast_flick`. These are the four plan paths.
- **Index is brute force** at every size (`PoseKnnIndex`). A KD-tree is a follow-up.
- **Retention is against the AXIS-family optimum** (min of the 153-entry cost vector), so stored and live rho mean the same thing on non-flat rows.
- **Flat rows carry no rho in the live output.** `rho_live` (`heldout.csv`) is NaN on flat rows. `rho_stored` (`signals.csv`) is 1 or 0 on flat rows by the flat rule. Calibration filters by `flat_stored`; the gate filters by `flat_live`. The two agree when parity holds (`parity_mismatches` = 0).
- **G2 (hold) path numbers have no calibrated precision claim.** `g2_hold` in the path table reuses the g1 thresholds, which were calibrated on vote planes, not on held planes. `thresholds.json` has no `g2` arm yet, and `fit_gate.py` does not write one. Its numbers are reported, not gated, and make no calibrated precision claim.
- **`--dataset` in full mode is INCOMPLETE, not FAIL.** It is a quick/dev override (see Gate).
- **k sweep is calibration-side only.** Each `sweep_k{k}.json` reports calibration statistics; the k = 5 point is `thresholds.json` itself, not a second fit. Held-out results are reported for the gate k only (plan step 05 runs `heldout` on `thresholds.json`). Running `heldout` per sweep file would add test-side numbers per k; this is not done yet.
- **Parity is reported, not gated.** `heldout` checks that stored cost vectors equal live re-measurement (`parity_mismatches`). The gate uses the live numbers either way; a non-zero count is shown in the report and in `parity_mismatches_g1`.
- **Conformal check is reported, not gated.** The plan's Stage 3 Item 2 (95 % of resplits at precision >= 0.97) is shown in the report; it is not a criterion of `GATE_SPEC`.
- **Comparisons are float32** so a threshold decides the same way in `fit_gate.py` and in the C++ tool.

---

## How to run

```bat
playground\29_knn_confidence_gate\run_all.bat --quick    rem smoke run: wiring only, never a verdict
playground\29_knn_confidence_gate\run_all.bat --list     rem stages and resume status
playground\29_knn_confidence_gate\run_all.bat            rem full run (not yet authorised, see Status)
```

Requires `build\bin\nosp_knn_confidence.exe` and `build\bin\nosp_validity_heatmap.exe`. If either is missing the flow stops INCOMPLETE (exit 3) in stage 01, before any dataset is generated.

Tests (not run by the flow):

```bat
python -m pytest tools\training\tests\test_knn_fit_gate.py
```

---

## Results

None yet. The first full result goes here, with its verdict and `reports/` link, once the owner has confirmed the gate numbers and the run is done on a quiet machine.
