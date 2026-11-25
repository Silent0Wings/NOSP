# Idea 177: axis-split Model 1 tested on views close to the trained ones

Variant of idea 22 (`22_axis_split_model1_hdc_4bands_8seeds`, FAIL 5/8). Plan:
`.ignore/implementation/plan_177_axis_split_near_view_holdout.md`.

**Status: BUILT 2026-11-24, NOT RUN.** No quick run, no full run, no data collected, nothing trained. The runs wait
for the owner's OK (commands below).

## The question

Train Model 1 (the per-view root split) on many views. Test it on views that are close to the trained ones but were
never trained, sorted by their angle to the nearest trained view. Say up to which angle the model still works.

Idea 22 failed on a cap of directions 6 to 44 degrees away from any trained one (an extrapolation test), and two of
its three failing seeds had stopped training at epoch 1 and epoch 11. On directions about 6 degrees from a trained
one it passed 8/8. This idea measures that near region on purpose, with the early stop fixed.

## Gate (CONFIRMED by the owner, 2026-11-24, option 1)

For every one of the 8 seeds (1337, 2024, 7, 11, 23, 42, 99, 314), on `high_depth_complexity`, on the near views:

- eta >= 0.85 (eta = share of the oracle's gain over SAH that the model keeps, pooled),
- and the upper end of the 95 % range of model / best fixed plane < 1,
- and the upper end of the 95 % range of model / SAH < 1.

Near views = test views whose direction is closer than 6 degrees to the nearest trained direction (the bands 0-3 and
3-6 degrees, pooled). The 95 % range is a bootstrap over whole directions (idea 56's method).

Reported only, never gated: the far bands (6-15 and over 15 degrees), the old cap (y > 0.7), the nearest-trained-view
lookup, the best fixed plane, the fixed-epochs arm, bunny and dragon_res3. Wrongly hidden parts do not apply here
(nothing is culled); if a later step culls, they are reported only.

The gate is written in `configs/gate.yaml`; the enforced values are in `configs/near_view.json` and
`scripts/run_flow.py`. A test keeps the copies equal.

## How it works

One dense lattice per mesh holds everything: 4000 directions x 6 distances = 24,000 views, 64 x 64 rays.

| stage | what it does |
|---|---|
| 1 dataset | `nosp_datagen`, one collection, shared cache |
| 2 split | geometry only (the collector's pose dump, no cost): about 1000 evenly spread directions minus six 20-degree holes are trained; every other direction gets its angle d to the nearest trained one and a band; 10 % of the near ones are validation and are never tested |
| 3 headroom | `nosp_headroom_audit` + the label grid: oracle against the best fixed plane per band. Under 1 % in the near bands: FAIL before training (nothing to learn) |
| 4 train | 8 seeds, **GPU only**. Idea 22's model and loss. Early stop: at least 60 epochs, signal = mean of the last 5 validation values, patience 30, at most 200. Beside it: the weights after 200 epochs with no selection. Exported to ONNX |
| 5 predict | the exported graphs' picks on the scored test views (at most 300 directions per band), plus the picks of the best fixed plane and of the nearest-trained-view lookup |
| 6 score | `nosp_pred_eval` rebuilds and traces every pick; SAH on the same views and rays |
| 7 infer_time | inference time on the processor, one view per call, run alone |
| 8 summary | one table with the bands as columns, the sentence "works up to N degrees", the gate decision |

## Where training and inference run

- **Training: GPU only** (RTX 3080 Laptop). `scripts/train_near_view.py` takes its device from
  `playground/_shared/gpu_train.py` and refuses anything but CUDA; it also refuses `NOSP_ALLOW_CPU_TRAIN`. There is no
  CPU fallback: the trainer exits 7 and the flow ends **ERROR**, nothing trained. Estimate: 1 to 2 minutes per seed,
  about 15 minutes for 8 seeds. A 3-epoch smoke on a tiny synthetic tensor ran on `cuda` in the unit tests.
- **Inference: processor** (ONNX Runtime, one thread, one view per call). The answer is one split plane for the CPU
  tree builder and the network is small (about 0.14 million weights), so it runs where its answer is used. Declared in
  `configs/near_view.json` (`cpu_network_work`). Estimate: under 0.05 ms per view; the flow measures the median and
  the 99th percentile over 10,000 calls per seed. The measured time includes the Python call.
- No speed claim is made (cost counts only, like idea 56). A later timing idea must add the inference time.

## Run commands (owner-run; they wait for the owner's OK)

Run from the repository root. Each command is wrapped with a time limit (about twice the estimate) and a stall check;
exit 124 means the run was stopped by one of them. Inside the flow every tool call has its own limit and stall check
too (`configs/near_view.json`, `limits_s`), and long quiet tools print a line every minute.

**1. Quick run** (wiring only, never a result). About 4 minutes; limit 8 minutes; stall 5 minutes.

```
tools\training\.venv\Scripts\python.exe playground\177_axis_split_near_view_holdout\scripts\watched_run.py 480 300 playground\_output\177_axis_split_near_view_holdout\quick_run.log cmd /c playground\177_axis_split_near_view_holdout\run_all.bat --quick
```

240 directions x 6 distances, 16 x 16 rays, 2 seeds, 3 epochs. Its summary ends with a full-run estimate from its own
measured rates. If that estimate is over 6 hours: stop and ask the owner.

**2. Full run, gated mesh** (`high_depth_complexity`). About 2 hours (collection 30 min, training 15 min, scoring 60
to 75 min); limit 4 hours; stall 15 minutes.

```
tools\training\.venv\Scripts\python.exe playground\177_axis_split_near_view_holdout\scripts\watched_run.py 14400 900 playground\_output\177_axis_split_near_view_holdout\full_run.log cmd /c playground\177_axis_split_near_view_holdout\run_all.bat
```

With the run queue instead: a queue-file line `177_axis_split_near_view_holdout --estimate-min 120` for
`tools\runq\lanes.py` (it stops the run at 150 % of the estimate).

**3. Reported-only meshes** (second queue line; no gate, no verdict; cannot change the result of 2). About 4 to 6
hours for both; limit 12 hours each; stall 15 minutes. The dragon's collection time is not known: a 200-direction
collection is timed first and the driver stops (exit 5) if the whole one would pass its limit.

```
tools\training\.venv\Scripts\python.exe playground\177_axis_split_near_view_holdout\scripts\watched_run.py 43200 900 playground\_output\177_axis_split_near_view_holdout\mesh_bunny.log tools\training\.venv\Scripts\python.exe playground\177_axis_split_near_view_holdout\scripts\run_mesh_report.py --mesh bunny
tools\training\.venv\Scripts\python.exe playground\177_axis_split_near_view_holdout\scripts\watched_run.py 43200 900 playground\_output\177_axis_split_near_view_holdout\mesh_dragon_res3.log tools\training\.venv\Scripts\python.exe playground\177_axis_split_near_view_holdout\scripts\run_mesh_report.py --mesh dragon_res3
```

Exit codes of `run_all.bat`: 0 PASS, 4 FAIL, 3 INCOMPLETE, 1 ERROR, 2 environment missing.
Outputs: `playground/_output/177_axis_split_near_view_holdout/<quick|full>/`; reported meshes under `meshes/<mesh>/`.

## Tests

```
tools\training\.venv\Scripts\python.exe -B -m pytest playground\177_axis_split_near_view_holdout\tests -p no:cacheprovider
```

106 small tests, about 25 seconds, one after the other (some wait on time limits, two use the GPU for seconds): split
geometry, early-stop rule, band maths, gate maths, device refusal, time limit and stall check, stage wiring with
stand-in tools. They run no flow, collect nothing and train nothing beyond the 3-epoch GPU smoke.

## Files

- `run_all.bat`, `configs/gate.yaml`, `configs/near_view.json`, `configs/model1_near_view.yaml`
- `scripts/run_flow.py` (pipeline, gate), `scripts/near_view_stages.py` (the stages),
  `scripts/near_view_split.py` (geometry only), `scripts/train_near_view.py` (GPU training, early stop),
  `scripts/band_score.py` (pooled ratios, eta, bootstrap), `scripts/knn_lookup.py` (lookup and fixed-plane picks),
  `scripts/infer_time.py` (CPU picks and timing), `scripts/watched_run.py` (time limit and stall check),
  `scripts/run_mesh_report.py` (reported-only meshes)
- `tests/`

## What differs from the plan

1. **Band 0-3 degrees is empty by geometry.** The collector's 4000-direction lattice has its closest neighbours 3.08
   degrees apart (pose dump, checked), so no test direction is under 3 degrees from a trained one. With the plan's
   numbers the test directions fall: 0-3: 0, 3-6: 2332, 6-15: 492, over 15: 95 (most near ones sit at 3.1 to 3.5
   degrees). The plan refused any band under 300 directions, which would have stopped every run. Built instead: the
   refusal covers the near views together (at least 300 directions) and the bands 3-6 and 6-15; the bands 0-3 and
   over 15 are reported with their counts. The gate is unchanged (it reads the near views pooled). Band edges are in
   `configs/near_view.json` if the owner wants other sub-bands (for example 3-3.5 and 3.5-6).
2. **Training spacing is about 5.1 degrees** (median, measured on the dump), not about 6: the 1000 directions are
   picked from the lattice in farthest-point order. The gate's near limit stays 6 degrees, as confirmed.
3. **The trainer is the idea's own loop** (the plan's named risk). It calls the shared network
   (`Model1ResMLP`) and the shared objective (`composite_model1_loss`, idea 22's expected-cost configuration)
   directly. It does not import `nosp_train.model1`, `experiment` or `model1_cli`, because the integrity check
   rejects a flow that imports them (random draws outside its baseline). Three thin pieces are written out and
   pinned to the originals by tests: config reading, the split-mode label, the ONNX export contract.
4. **One training run gives both arms.** Every seed trains 200 epochs; the early-stop arm is the snapshot it would
   have stopped with, the fixed arm is the last epoch. The fixed arm is scored on the near views only.
5. **Fewer scored views than the plan's upper figure**: 300 + 300 + 95 directions x 6 distances = 4,170 views per
   seed, not 7,200 (follows from point 1).
6. **Added**: `scripts/watched_run.py` (every command needs a time limit and a stall check; the shared runner has
   neither), `scripts/near_view_stages.py` and `scripts/run_mesh_report.py`. Scoring is cut into chunks of 600 views
   because `nosp_pred_eval` prints nothing until it ends.
7. **Not done here (outside this folder)**: the idea is not yet in `doc/ideas/catalog.json` or the lineage graph
   (rule 12); `tests/lint/test_ideas_docs.py` fails until the main session adds it.
