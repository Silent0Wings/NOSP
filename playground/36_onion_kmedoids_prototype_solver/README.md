# 36_onion_kmedoids_prototype_solver

**Status: declared, flow written, NOT RUN.**

Smoke runs (`run_all.bat --quick`) prove the wiring only (PLAYGROUND_RULES rule 5). No number in this folder is a result yet.

- **Idea:** a variant of [idea 32](../32_onion_knn_prototype_solver/README.md). Idea 32 keeps as many anchors as its lossless rule needs. This one clusters the anchors' measured cost vectors with k-medoids at a fixed budget K, then answers queries with the same plane cache: a hit reuses a plane with no inference, a miss falls through to ONNX.
- **Plan:** [`.ignore/implementation/plan_onion_kmedoids_prototype_solver.md`](../../.ignore/implementation/plan_onion_kmedoids_prototype_solver.md)
- **Rules:** [`../PLAYGROUND_RULES.md`](../PLAYGROUND_RULES.md)
- **Idea 32 stays intact.** Its `calibrate_hit.py` and `nosp_knn_prototype` are called, never edited. Engine code is linked through `nosp_core`, and `spatial::KMedoids` is idea 26's.

---

## How it clusters

1. **Dissimilarity:** `d(i, s) = 1 - clamp(rho_s(winner_i), 0, 1)`, how much anchor s loses by using anchor i's plane, read from measured cost vectors.
2. **k-medoids:** `spatial::KMedoids` with K clusters. It is deterministic, so there are no order seeds.
3. **Pose routing:** a query has a pose and no cost vector, and one cluster can be scattered across pose space. Each cluster is split into pose-connected components (8 nearest poses).
4. **Prototypes:** one real anchor per component, the one whose plane loses least over that component. The prototype count is therefore at least K, and it is reported per K.

The output is a standard `.nospknn`, so the hit rule and calibration match idea 32 bit for bit.

K is chosen per unit on the calibration fold: the highest feasible hit rate, ties fewer prototypes, then smaller K. If nothing is feasible, the smallest K is carried forward; its rule accepts nothing, so the unit fails on hit rate.

---

## Gate (declared before any result)

Declared in `scripts/run_flow.py` as `GATE` and `GATE_SPEC`:

> for every seed x split of the multi-shell dataset, the k-medoids prototype solver's hits keep rho >= 0.97 on >= 97 % of non-flat held-out views with a non-flat hit rate >= 35 %, and on the scripted paths it skips >= 10 pp more inferences than the radius-map gate at equal or better % frames with rho >= 0.97

This is idea 32's gate without the lossless criterion, which a fixed K cannot promise. A test pins that difference.

| Metric | Criterion | Source |
|---|---|---|
| `precision_nonflat` | `>= 0.97` | `knn_proto` arm, `heldout_summary.csv`, measured live on the real mesh |
| `hit_rate_nonflat` | `>= 0.35` | `knn_proto` arm: accepted non-flat / all non-flat test views |
| `path_skip_gain_pp` | `>= 10.0` | minimum over the four paths of `100 * (skip_rate[knn_proto] - skip_rate[radius_map])` |
| `path_pct_pass_ok` | `>= 1` | **every** path: `pct_frames_pass[knn_proto] >= pct_frames_pass[radius_map]` |

`every` over 3 seeds x 2 splits = 6 units in full, 1 seed x 2 splits = 2 units in quick. A missing `nosp_validity_heatmap.exe` ends INCOMPLETE. Owner confirmed both strict readings for this idea (2026-11-02): the path criteria must hold on every path, and the paths run for every unit. They remain open on idea 32.

**Reported, not gated:** training-anchor coverage, prototype count per K, and idea 32's condensed set on the same splits as a reference arm (calibrate and heldout only).

---

## Stages

| # | Stage | What it does |
|---|---|---|
| 01 | `dataset` | Same cache, seeds and split definitions as idea 32 |
| 02 | `cluster` | `nosp_onion_kmedoids` per K (full 8, 16, 32, 64; quick 8, 16), plus `nosp_knn_prototype condense` for the reference arm |
| 03 | `calibrate` | `nosp_knn_prototype signals --fold calib` and idea 32's `calibrate_hit.py` per K and for the reference. K is chosen here |
| 04 | `heldout_cpp` | `nosp_knn_prototype heldout` at the chosen K and for the reference |
| 05 | `paths` | Radius map, then `nosp_knn_prototype paths` per unit at the chosen K |
| 06 | `gate` | The one deciding stage. Writes `06_gate/reports/kmedoids_prototype_summary.md` |

---

## How to run

```bat
playground\36_onion_kmedoids_prototype_solver\run_all.bat --quick    rem smoke run: wiring only, never a verdict
playground\36_onion_kmedoids_prototype_solver\run_all.bat --list     rem stages and resume status
playground\36_onion_kmedoids_prototype_solver\run_all.bat            rem full run
```

Requires `build\bin\nosp_onion_kmedoids.exe` and `build\bin\nosp_knn_prototype.exe`. Tests: `ctest -L onionkm`.

---

## Results

None yet.
