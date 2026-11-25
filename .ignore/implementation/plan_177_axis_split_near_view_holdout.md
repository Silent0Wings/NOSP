# Plan: idea 177, axis-split Model 1 tested on views close to the trained ones (variant of idea 22)

Folder (to create at build time): `playground/177_axis_split_near_view_holdout/`. Outputs: `playground/_output/177_axis_split_near_view_holdout/`.
Parent: idea 22 (FAIL 5/8, full run 2026-11-05). Ideas 18, 21, 22, 23, 24, 56, 62 are read only; nothing in them is edited.
Status: PLAN ONLY (2026-11-24). No folder, no code, no run. The gate below is PROPOSED; the owner picks it.

## Goal

Train Model 1 (the per-view root split) on many views, then test it on views that are close to the trained ones but never in
the training data, sorted by their angle to the nearest trained view. Say plainly up to which angle the model still works.

## Why idea 22 failed (checked in the records)

- Its failing test was the cap holdout (`tools/training/dataset_preprocessor.py:391-399`, `cap_threshold: 0.7`): 150 of 1000
  directions, none trained, test views 6 to 44 degrees from the nearest trained direction. That is an extrapolation stress test.
- On the interleaved split (every 10th direction held out, about 6 degrees from a trained one) idea 22 passes 8/8 (eta 0.855 to 0.903).
- Failing seeds: 1337 (cap eta 0.289), 7 (-0.028), 23 (0.296). Two of them stopped too early: seed 7 kept epoch 1 of 31, seed 1337
  kept epoch 11 of 41 (`full/03_train/cap_holdout/model1_seed_sweep_1337-8seeds.json`). The stop signal is validation views from
  the trained region, which says nothing about the cap. Seed 23 kept epoch 167, so it is a real miss.
- Training ran on the CPU (`train_cap_holdout.log`: `device=cpu`). The venv has a CUDA torch today (2.8.0+cu126, checked).
- Data: one 192-triangle mesh (`high_depth_complexity`), 1000 directions x 6 distances, 64 x 64 rays.

## What is reused (called, never edited)

- `nosp_datagen` through `_shared/stages.py` `S.datagen()` (lattice by direction count, `--dump-poses` for the geometry).
- `tools/training/dataset_preprocessor.py`: `read_dataset`, `compute_norm_stats`, `compute_unit_directions` (not `make_splits`).
- `tools/training/nosp_train` Model 1: resmlp 128 x 4, 4 Fourier bands, expected-cost loss (idea 22's config values, copied).
- `nosp_pred_eval` (rebuilds and traces every pick; SAH on the same views and rays), `nosp_headroom_audit`.
- `_shared` pipeline, `GateSpec`, `flow_common`. Idea 56's method for the best fixed plane (best constant cell on training
  views) and the paired bootstrap that resamples whole directions; idea 22's `knn_baseline.py` idea (nearest trained view).

## New files (all inside the new idea folder)

- `README.md`, `run_all.bat`, `configs/gate.yaml` (STATUS: PROPOSED), `configs/near_view.json`, `configs/model1_near_view.yaml`.
- `scripts/run_flow.py` (stages and gate), `scripts/near_view_split.py` (geometry only, reads no cost),
  `scripts/train_near_view.py` (GPU training, fixed early stop), `scripts/band_score.py` (pooled ratios, eta, bootstrap per band),
  `scripts/knn_lookup.py` (nearest-trained-view baseline), `scripts/infer_time.py` (CPU inference timing).
- `tests/`: split geometry, early-stop rule, band maths, gate maths, device refusal (about 25 small tests).

## Steps

1. Checks before coding (read only): can `TrainingSession` take the idea's own train / validation / test indices, or must the
   idea's trainer wrap it; does `nosp_pred_eval` accept a test subset of the same dataset file (idea 56 says train and score
   must be one file, so ONE collection holds both).
2. Collection: ONE dense lattice per mesh, 4000 directions x 6 distances = 24,000 views, 64 x 64 rays (lattice spacing about 3.2 degrees).
3. Split by geometry only (`near_view_split.py`, seeded):
   - training directions: about 1000 spread evenly (about 6 degrees apart, as idea 22), minus 6 seeded discs of 20 degrees radius
     (the "far" holes). About 800 directions = 4,800 views.
   - every other direction gets d = its angle to the nearest training direction, and one band: 0-3, 3-6, 6-15, over 15 degrees.
   - validation: 10 % of the non-training directions with d under 6 degrees; never in the test. Test: the rest.
   - the owner's threshold "distance < min distance from trained data" is read as: d below the training set's own spacing
     (median nearest-neighbour angle among training directions, about 6 degrees). So the near bands are 0-3 and 3-6.
   - refusals: a training direction in the test, a band with fewer than 300 directions (thin data), a view used twice.
4. Headroom per band (`nosp_headroom_audit` plus the label grid): oracle against the best fixed plane. Under 1 % in the near
   bands = nothing to learn; the flow stops with FAIL before training.
5. Training, 8 seeds (1337, 2024, 7, 11, 23, 42, 99, 314), on the GPU. Early stop fixed: at least 60 epochs, the signal is the
   mean of the last 5 validation values, patience 30 on that mean, at most 200 epochs. Reported beside it: fixed 200 epochs with
   no selection (idea 56's way). Which arm is gated is declared before the run (recommended: the smoothed early stop).
6. Export to ONNX, predict on the test views, score with `nosp_pred_eval` (rebuild and trace). At most 300 directions per band
   are scored (seeded draw) = up to 7,200 views per seed.
7. Per seed and band: pooled model / SAH, pooled model / best fixed plane, eta (share of the oracle's gain kept), each with a
   95 % bootstrap range over whole directions. Reported beside: oracle, best fixed plane, nearest-trained-view lookup.
8. Report: one table per mesh, bands as columns, and the sentence "works up to N degrees". Far bands and the old cap (y > 0.7)
   are reported only. Wrongly hidden parts do not apply here (no culling); if a later step culls, they are reported only.

## Meshes

- `high_depth_complexity` (192 triangles): the gated mesh, the same one as idea 22 (measured headroom 3.3 to 3.9 %).
- Bunny (`assets/canonical/bunny.obj.txt`) and `external/3d/dragon_res3.obj.txt` (47,794 triangles): same flow, reported only by
  default, because bunny headroom was only 1.28 % (todo.md:863). Gate option 3 makes them count.

## Where training and inference run, with time estimates

- Training: GPU only (RTX 3080 Laptop). The flow reads the session's device and ends ERROR if it is not `cuda`; no CPU fallback.
  The dataset (4,800 views, 153 costs each) sits on the GPU as tensors. Estimate: about 1 to 2 minutes per seed, 15 minutes for 8 seeds.
- Inference: the answer (one split plane) is used by the CPU tree builder, and the network is small (about 70,000 weights), so it
  runs on the CPU with ONNX Runtime, one view per call. Estimate: under 0.05 ms per view; measured (median and 99th percentile
  over 10,000 calls) and written into the report.
- No speed claim is made here (cost counts only, like idea 56). Any later timing idea must add this inference time.

## Quick and full runs

| | quick (wiring only, never a result) | full |
|---|---|---|
| mesh | high_depth_complexity | high_depth_complexity; then bunny and dragon_res3 as a second queue line |
| directions x distances, rays | 240 x 6, 16 x 16 | 4000 x 6, 64 x 64 |
| seeds, epochs | 2 seeds, 3 epochs | 8 seeds, 60 to 200 epochs |
| scored views per seed | all | at most 300 directions per band |
| estimated time | about 4 minutes | hdc about 2 hours (collection 30 min, training 15 min, scoring 60 to 75 min); bunny + dragon_res3 about 4 to 6 hours more |
| timeout (2x) and stall watch | 8 minutes | 4 hours for hdc; 12 hours for the mesh line; stall = no new log line for 15 minutes |

Estimates come from idea 22's record (1,591 s for 8 seeds with CPU training and 1,500 scored views per seed) and are checked
against the quick run before the full run is queued. Heavy runs wait for the owner's OK. Scoring is CPU and deterministic; no
timing is taken except the inference timing stage, which runs alone.

## Proposed gate (PROPOSED: the owner confirms; multiple choice, recommended first)

"Near views" = test views whose angle to the nearest trained direction is under the training spacing (bands 0-3 and 3-6 degrees, pooled).

1. **(recommended)** For every one of the 8 seeds, on high_depth_complexity, on the near views: eta >= 0.85, and the upper end
   of the 95 % range of model / best fixed plane < 1, and the upper end of the 95 % range of model / SAH < 1. Far bands, bunny
   and dragon reported only.
2. Same three checks, but at least 7 of 8 seeds must pass (one unlucky seed allowed).
3. Option 1 on each near band separately (0-3 and 3-6), and on all three meshes; a mesh whose near-band headroom is under 1 %
   counts as "nothing to learn", not as a fail.

In every option: the far bands (6-15, over 15), the old cap and the nearest-trained-view lookup are reported, never gated.
If the lookup is as good as the network (ranges overlap), the report says so in its first line: then a table, not a network, is enough.

## Designed against the owner's four failure sources

- Wrong model for the data: the lookup of the nearest trained view and the best fixed plane are scored beside the network.
- Thin or poor data: 4x more directions than idea 22, a minimum of 300 directions per band, validation views from the same
  near region as the test, real meshes added.
- Slow inference format: ONNX, single call, timed in the flow.
- CPU inference for GPU work: not the case here (CPU answer for a CPU builder); training is GPU only and refused otherwise.

## Risks

- A 6-degree test is close to interleaved, which idea 22 already passes: a PASS is expected and is modest news. The useful
  output is the curve "quality against angle" and where it breaks.
- The trainer may not accept custom indices; then the idea's own trainer wraps the model and loss (more build work, same result).
- Small batches make GPU training slower per step than the CPU was; accepted (the rule is GPU always).
- Dragon collection time at 4000 directions is not known; the first 200 directions are timed and the rest is extrapolated.
- The gain against SAH on this mesh is a cost count, not wall clock (idea 58 found no wall-clock gain for idea 56).

## Stop early when

- CUDA is not available to the trainer (ERROR, nothing trained).
- A band is thin or a training direction leaks into the test (refused at the split stage).
- Near-band headroom is under 1 % (FAIL, nothing to learn, no training).
- The quick run's timings put the full hdc run over 6 hours: stop and ask the owner.

## Effort

Build: about 1 day (flow, split, trainer wrapper, scoring, about 25 tests, README, gate file). Full run: about 2 hours for the
gated mesh, 4 to 6 hours more for the two real meshes. For the main session: add the todo entry and the queue line with the same id.
