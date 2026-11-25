# Plan: idea 188, a network picker over winner 75's joined trees

Status: PLAN, 2026-11-25. **OWNER'S CHOICE (multiple choice, 2026-11-25): gate A: one-mesh claim (high_depth_complexity) with the no-harm guard on the other eight; dense training views allowed with 188's own copy of 75's tool, the kNN refitted on the same views.** (The line that follows was written before that choice.) Gate NOT decided: the options below wait for the owner's multiple choice. Nothing built, nothing run.

**Stated up front: the gain so far is seen on one small synthetic mesh** (`high_depth_complexity`, 192 triangles). On the
other eight meshes 75's kNN is already within 0.02 to 1.5 points of the oracle.

Numbers marked "read-only pass" come from one numpy pass over 75's stored `joined.npz` files, made while planning.

## 1. The two audit numbers: both confirmed

- **0.944**: `winning_ideas/_output/75_root_split_bvh_index/full/03_score/scores.json`,
  `high_depth_complexity.bar.ratio_vs_sah` = 0.944338. Also `verdict.json` `key_metrics.ratio_vs_sah_high_depth_complexity`.
- **about 0.85**: same file, `high_depth_complexity.arms.ratio_vs_sah["oracle-joined"]` = 0.846421.
- Both are on `cap_holdout`: 216 views, 36 directions, 6 shells.

## 2. How 75's picker works

- Per mesh, 153 axis planes give 153 joined trees. Each is counted on 1440 views (240 directions x 6 shells, 64 x 64 rays).
- The picker is idea 76's `knn_core.fit_predict`. Its key is the unit view direction plus beta x log radius.
- It averages cost / SAH over the k nearest training views, shrinks by lam, and takes the argmin plane.
- k, beta and lam are tuned on an inner cap of the 1224 training views (80 grid points, `configs/root.json` `knn_grid`).
- A rejected pick costs plain bvh-index. Inference, the 153 prebuilt trees and memory are not charged; nothing is timed.

## 3. Headroom per mesh (cap_holdout, ratio to default SAH, from `scores.json`)

| mesh | kNN | oracle | gap (points) |
|---|---:|---:|---:|
| high_depth_complexity | 0.9443 | 0.8464 | 9.8 |
| ellipsoid_cluster | 0.9811 | 0.9660 | 1.5 |
| suzane_lvl_1 | 0.9439 | 0.9301 | 1.4 |
| bunny | 0.9743 | 0.9677 | 0.7 |
| elongated_diagonal | 0.9853 | 0.9795 | 0.6 |
| dragon_res4 | 0.9672 | 0.9614 | 0.6 |
| dragon_res3 | 0.9761 | 0.9700 | 0.6 |
| crytek_sponza | 0.8452 | 0.8422 | 0.3 |
| curved_torus | 0.9530 | 0.9528 | 0.02 |

- An idea with under about 2 % room is not queued. Only `high_depth_complexity` clears that.
- Read-only pass, all 1440 views of that mesh: oracle / plain is 0.919, against 0.832 on the cap. The cap is a lucky region.
- Read-only pass: only 18 planes ever win there. The task on that mesh is a small classification.
- The kNN chose k = 1 on that mesh. The cap is unseen directions, so the miss is thin direction coverage.

## 4. What 188 does

- It replaces the kNN with a learned picker: pose in, one of 153 planes out. Trees, cap views and scoring stay 75's.
- Gate cells are read from 75's stored `joined.npz` (hashes in `MANIFEST.sha256`). 188 traces no cap view itself.
- It imports `root_core.py`, `knn_core.py` and `bar_core.py` by path, pinned by sha256. 75 is never edited.

## 5. Is the data enough for a network

- Per mesh: 1224 training views (204 directions), 216 cap views. Each view has 153 costs.
- The inputs are only 4 numbers (direction, log radius). 204 directions is thin for any model.
- **A small model fits better than a large one.** Planned: a 2 x 64 MLP (about 14k weights), a boosted tree, a linear model
  on spherical harmonics.
- The likely fix is more training directions, not model size. That needs new counted views (owner question).
- If dense views are added, the kNN is refitted on the same dense views. Otherwise the comparison is unfair.

## 6. Stages

| stage | data | model | device | estimate | timeout |
|---|---|---|---|---:|---:|
| pins | 75, 76, 73 files and `joined.npz` hashes | none | CPU | 1 min | 5 min |
| parity | stored `joined.npz` | 75's kNN, must give 0.944338 | CPU | 5 min | 15 min |
| precheck | `scores.json` | none; room per mesh | CPU | 1 min | 5 min |
| dense (optional) | new training directions outside the cap | 188's own copy of the tool | CPU | 15 min | 45 min |
| train | training rows only, inner cap for selection | MLP, 3 seeds, 9 meshes, about 4 configs | GPU only | 10 min | 30 min |
| small models | same rows | boosted tree, linear (not networks) | CPU | 3 min | 10 min |
| export | trained weights | ONNX, raw weights, pick table | GPU batch | 2 min | 10 min |
| latency | cap poses, batch 1 | every arm in native code | CPU | 3 min | 10 min |
| score | 75's stored costs | all arms, bootstrap over directions | CPU | 3 min | 10 min |
| summary | scores | GateSpec | CPU | 1 min | 5 min |

- Features: unit direction, log radius, optional low-order harmonics. A second arm adds per-plane features from
  `x75_planes.csv`.
- Target: cost / SAH per plane, rejected cells masked, pick = argmin: the same target the kNN averages.
- Inference: the pick feeds a CPU tree choice, so it runs on the CPU.
- Fast formats measured: ONNX Runtime C++ at batch 1, a native forward as in idea 157, a pick table over direction x shell.
- Reported beside every ratio: p50 and p95 time per pick for every arm, the kNN included, all in native code.

## 7. Arms and baseline

- Baseline of the ratio: default SAH on the same views and rays, as in 75.
- Gated-against arm: 75's kNN (frozen number), and the kNN refitted on 188's data if dense views are used.
- Ceiling: the oracle over joined trees. Floor: plain bvh-index and the best static root.
- New arms: MLP (gated), boosted tree, linear, per-plane scorer, the MLP distilled to a table.

## 8. Proposed gate: options for the owner

- **A (recommended). One-mesh claim with a no-harm guard.** On `high_depth_complexity` cap_holdout, worst of 3 seeds: the
  network's ratio to SAH is below the same-data kNN's, the 95 % paired bootstrap upper end of (network minus kNN) over
  whole directions is below 0, and at least 30 % of the kNN-to-oracle gap is closed (at or below about 0.915). On each of
  the other eight meshes the network is no more than 0.2 points worse than the kNN. Inference cost reported, not gated.
- **B. Every mesh.** On all nine meshes the network beats the kNN with the paired upper end below 0. Six meshes have under
  0.7 points of room, so FAIL is likely.
- **C. Three meshes with room.** As A, pooled over `high_depth_complexity`, `ellipsoid_cluster` and `suzane_lvl_1`, each
  also not worse than the kNN.

## 9. Risks, and what would make a pass unearned

- Dense training directions that fall inside the cap. The cap must stay unseen.
- The network gets dense data and the kNN does not.
- Model or config chosen by looking at cap results. Selection uses the inner cap only.
- Only 36 cap directions: the interval is wide and one region decides the result.
- A pass on option A is a claim about one 192-triangle synthetic mesh. It must be written so.
- The cap has more room than the mesh as a whole (0.832 against 0.919), so the gain will not transfer at that size.
- A best-of-seeds report instead of the worst of 3.
- A ratio shown without its inference cost, or the kNN timed in Python and the network in native code.
- CPU fallback in training: the flow must end BLOCKED.

## 10. Owner questions before any code

1. Dense views: allowed? Proposal: copy `nosp_x75_root_bvh.cpp` into 188, build it as x188, and require equality with
   75's `x75_costs.bin` on the original 1440 poses.
2. Gate: A, B, C or other.
3. Fitting a boosted tree or a linear model on the CPU (not networks): my reading is that the no-CPU-training rule is about
   networks; taken as allowed unless the owner says otherwise.

## 11. Files for `playground/188_root_bvh_network_picker/`

- `README.md`, `run_all.bat`
- `configs/picker.json` (pins, gate, stage timeouts, seeds, model grid)
- `scripts/run_flow.py`, `scripts/picker_core.py`, `scripts/train_picker.py`, `scripts/native_infer.py`, `scripts/precheck.py`
- `cpp/CMakeLists.txt`, `cpp/build_tool.bat`, `cpp/src/nosp_x188_pick.cpp` (latency of every arm; dense counting only if approved)
- `tests/test_picker_core.py`, `tests/test_native_infer.py`

## 12. Tests

- Parity: 75's kNN from stored data gives 0.944338, and the oracle 0.846421, on `high_depth_complexity`.
- No leak: no cap row reaches fit, tuning or model selection; no dense direction lies inside the cap.
- Pins: a changed hash of any 75, 76 or 73 file stops the flow.
- Picks: a rejected pick costs plain bvh-index; ties go to the lowest plane id.
- Formats agree: native, ONNX Runtime and table picks match torch picks on a sample.
- Device: training refuses the CPU; the stage output records the device and the seconds per network.
- Timeouts: each stage stops at its limit and the verdict is INCOMPLETE, never PASS.
- Quick run: three smallest meshes, wiring only, never a verdict.
