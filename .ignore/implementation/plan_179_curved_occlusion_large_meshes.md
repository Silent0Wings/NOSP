# Plan: idea 179, curved occlusion field on large meshes (variant of idea 27)

Date: 2026-11-24. Status: PLAN ONLY. Nothing built, nothing run. Gate PROPOSED, not confirmed.
Folder (to create at build time): `playground/179_curved_occlusion_large_meshes/`. Outputs: `playground/_output/179_curved_occlusion_large_meshes/`.
Tool: `nosp_x179_curved_field`, built into `build-variants/x179/`. Parent: idea 27 (not edited; its FAIL verdict stays).
Plain English. Every time and size below is an estimate until the quick run measures it.

## Goal

Finish what idea 27 never finished: a curved "draw / skip" surface per camera position, built for large meshes, trained on
the GPU, scored on the GPU, and judged on whole frame time. It may fail on small low-occlusion meshes; that is a stated limit.

## What idea 27 really showed (checked in the repo)

- The FAIL is the headroom pre-check only (`full/02_audit/g1c_summary.md`): bunny 6.93 points (needs 10), dragon_res4 21.09
  points (pass). The gate needed every mesh, so one small mesh stopped the run.
- No deployable model in the full run; the frame-time stages never ran; dragon_res1 was never labelled.
- Per-view fits ran on the CPU, one view at a time (`train_svm_surface.py:186-224`, L-BFGS in a Python loop): 514 s for
  dragon_res4 (2048 views, 11,102 triangles). At that rate dragon_res1 would take hours.
- The runtime scoring loop is scalar (`ConditionalSurfaceField.cpp:237-244`): no SIMD, no threads.
- New finding, from the QUICK run only (never a result): the single weight set (258 numbers for all views) fitted badly.
  dragon_res4: skipped share 1.2 % against 25 % for per-view fits and 30 % for a nearest-view stored mask; ROC-AUC 0.72
  (floor 0.90). So "one small formula for every view" is likely the wrong model (owner's failure source 1).
- Correction to the brief: the 514 coefficients need no ONNX call. `CoefficientsFor` (cpp:206-223) computes them in closed
  form from the weights and the eye (256 sin and 256 cos).
- Owner history: decisions 159 and 161 closed idea 27; inbox item `gates-15-and-27` (2026-11-19) rested it because it
  "produces no frame time". Idea 179 is the option (b) of that item: built with a per-frame use of its answer.

## Design

Units: clusters of 64 triangles (idea 27's deploy unit) for everything, the headroom check included.
Model (fixes the "one formula" problem): an ATLAS of per-view weight sets. K anchor views per mesh, each with its own 258
weights (the per-view fit, which is the part that worked). At run time the weights of the 3 nearest anchors are blended for
the camera, then the 514 coefficients follow in closed form. Reported beside it: `one_set` (idea 27's single set) and
`hyper` (a small network, camera to 258 weights), both trained on the GPU.

Per frame (arm `field`):
1. Host: zone test (2 degrees, as winner 160). Inside the zone: draw the stored command list again, no scoring.
2. On leaving the zone: host blends 3 weight sets and computes 514 coefficients (about 1,300 multiply-adds and 256 sin/cos,
   estimate under 3 microseconds), uploads 2 KB.
3. GPU: one compute dispatch scores every unit (2 x D multiply-adds per unit from a stored cos/sin table, FP16) and writes
   one indirect draw command per unit (count 0 when skipped). One `glMultiDrawElementsIndirect`. No read-back.

Where each piece runs, and why:
- Scoring on the GPU, not CPU SIMD. Its answer (which units to draw) is used by the GPU draw. A CPU answer would need an
  upload of the command list every rescoring. The CPU AVX2 scorer exists only as the untimed reference and as a reported arm.
- Coefficients on the CPU: tiny, and the host already holds the camera. The 2 KB upload is counted.
- Fallbacks: no field file, a failed self-check or a camera outside the trained shells: draw the whole mesh (counted as is).

## What is reused

By call, read only (pinned sha256): `build/bin/nosp_svm_surface.exe` for the visibility labels (idea 27 used it: 2048 views
of dragon_res4 in 1.7 s); `external/3d/dragon_res1/2/3/4.obj.txt` and `bunny.obj.txt`; the 9 tier meshes
`playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T{100k,250k,500k}_{1,2,3}.obj`; winner 145's stored tables and
idea 132's bucket answers for those 9 meshes; idea 149's `held_rows.txt` (108 held-out views per tier mesh);
`playground/_shared/gpu_train.py`; `tools/runq`, `pin_config.py`, `integrity.py`.
By copy into the new folder: the field maths of `train_svm_surface.py` (features, phase, sample weights, tau search) rewritten
batched for the GPU; the GL helper files `x149_gl.cpp/.hpp`, `x149_math.hpp` and the indirect-command pattern from idea
174's `cull.comp`; winner 145's table-draw arm (so the table is timed in the same tool, same rounds); gate maths from 174's
`flow_math.py`. Nothing in `src/`, `include/`, `tools/training/`, `_shared`, other ideas or winners is edited.

## New files (all inside `playground/179_curved_occlusion_large_meshes/`)

- `README.md`, `run_all.bat`, `configs/gate.yaml` (status: PROPOSED), `configs/field.yaml`, `configs/pins.json`
- `scripts/run_flow.py`, `scripts/field_core.py` (features, blend, tau, file format), `scripts/field_train_gpu.py`,
  `scripts/stored_mask.py` (nearest-view mask for the dragons, the table stand-in), `scripts/flow_math.py`
- `cpp/CMakeLists.txt`, `cpp/build_tool.bat`, `cpp/src/nosp_x179_curved_field.cpp`, `cpp/shaders/score.comp`, copied GL helpers
- `tests/` (features against idea 27's formulas, blend, tau, GPU scorer against the CPU reference, gate maths, pins, static)

## Meshes

Large set (gated), 12 meshes: dragon_res3 (47,794 triangles), dragon_res2 (202,520), dragon_res1 (871,414), and the 9 tier
meshes T100k / T250k / T500k (3 each). All 14 files exist on disk today.
Small set (reported only, the stated limitation): bunny (4,968), dragon_res4 (11,102).

## Steps

1. Copy and build the skeleton; whole-mesh arm and A/A twin draw correctly; screenshots of each mesh.
2. Labels stage: call the labels tool per mesh. 2048 training views (seeded sphere, 3 distance shells) plus 108 held-out views.
3. Headroom stage (early stop, no timing): per-view curved fit on the GPU against the planar cut and against the
   nearest-view stored mask, at the same hide budget, on held-out views. This is idea 27's G1c, run on large meshes.
4. Atlas training on the GPU: all views of a mesh in batches (tensor views x units x D on CUDA, full-batch optimiser run
   for the whole batch at once). Then `one_set` and `hyper`. Tau chosen on validation views, frozen before held-out views.
5. Tool: load field, build the FP16 cos/sin table once, `score.comp`, zone cache, indirect draw. Self-checks: GPU scores
   equal the CPU reference (tolerance 1e-3, drawn sets equal away from the threshold), drawn-pixel check, teeth test.
6. Arms: `whole`, `whole_b` (A/A), `field` (gated), `field_nocache` (rescoring every frame), `field_cpu` (AVX2 scorer plus
   upload), `table145` (9 tier meshes), `stored_mask` (dragons), `one_set`, `hyper`.
7. Flow, tests, pins, README, integrity static. Then stop: quick and full runs are queued for the owner's OK.

## Data sizes (estimates)

| mesh | units | labels (2048 views) | cos/sin table D=256, FP16 | atlas K=2048 |
|---|---:|---:|---:|---:|
| dragon_res3 | 750 | 1.5 M | 0.8 MB | 2.1 MB |
| T100k | about 1,600 | 3.3 M | 1.6 MB | 2.1 MB |
| dragon_res2 | 3,170 | 6.5 M | 3.2 MB | 2.1 MB |
| T500k | about 7,800 | 16 M | 8 MB | 2.1 MB |
| dragon_res1 | 13,620 | 28 M | 14 MB | 2.1 MB |

Data density check (failure source 2): 2048 views over 3 shells is about one anchor per 8 degrees on each shell,
which is coarse next to a 2-degree zone. Step 3 reports the held-out loss against the distance to the nearest anchor; if it
grows with distance, K rises (4096 or 8192; labels and fits scale with K) before the full run.

## Training and inference: where, and time estimates

| stage | device | estimate |
|---|---|---|
| labels, 14 meshes | GPU raster in the labels tool | 5 to 15 min total (scaled from 1.7 s for dragon_res4) |
| per-view / atlas fits | GPU (CUDA), batched over views | 1 to 5 min per mesh and seed; dragon_res1 the longest |
| `one_set`, `hyper` | GPU | under 2 min per mesh and seed |
| coefficients at run time | CPU (host) | under 3 microseconds, only on leaving a zone |
| scoring at run time | GPU compute | 5 to 60 microseconds per rescoring (table read dominates: 0.8 to 14 MB) |
| scoring, amortised | GPU | about 1/8 of that per frame at 160's path and zone (1 rescoring per 8 frames) |

No CPU training anywhere. No network inference on the CPU in a timed path. For scale: the whole mesh draws in 11 to 62
microseconds on the tier meshes (idea 163's full run), so an uncached rescoring every frame can eat the whole gain. The zone
cache and the D sweep (64, 128, 256) are there for that; `field_nocache` shows the uncached cost openly.

## Quick and full runs (not started; queued for the owner)

- Quick (`run_all.bat --quick`, about 10 to 15 min, timeout 30 min, stall watch 5 min without a new log line):
  dragon_res3 and T100k_1, 256 training views, 12 held-out views, seed 1337, D = 256, all arms, screenshots. Wiring and the
  rates for the full estimate only. Never a verdict.
- Full (`run_all.bat`, rough estimate 2.5 to 3 h: labels 15 min, training about 70 min, timing about 60 min, checks 15 min;
  timeout 2x the quick run's own estimate, stall watch 10 min): 12 large meshes plus the 2 small ones, 3 seeds (1337, 2024,
  7), 108 held-out views per mesh, 5 warm-up and 20 timed rounds, arm order shuffled per round. Stops before timing if the
  quick-run estimate is above 3 h. One 50-minute cooldown after about 2 h of heavy work unless the GPU is below 47 C.
- Screenshots: every arm on every mesh at 3 fixed views, read and confirmed before a result is accepted.

## Proposed gate (PROPOSED; the owner picks one)

Common to every option: whole frame time with every cost inside (zone test, blend, coefficients, upload, scoring, draw);
per mesh the worst of 3 seeds; median over the 108 held-out views below 1 and the 95 % bootstrap upper end below 1;
A/A twin within 0.25 % of 1, half-width at most 0.5 %, else INCOMPLETE; RTX 3080, else INCOMPLETE; holes reported only;
bunny and dragon_res4 reported only as the stated limitation.

- (A) RECOMMENDED: "Two thirds of the large meshes". PASS when `field` is faster than the whole-mesh draw on at least 8 of
  the 12 large meshes. Winner 145's table is reported beside it on the 9 tier meshes, not gated.
- (B) "Simple majority". The same, PASS at 7 of 12.
- (C) "Must also match the table". (A), and on at least 5 of the 9 tier meshes `field` is not slower than `table145`.
- (D) "Measurement only". No pass or fail; the table of gains per mesh.

Why (A): it is the owner's own wording (majority of large meshes) with a margin, and it does not hide the table: the
summary says per mesh whether the field or the table is faster.

## What this must beat, and the honest risk

Winner 145's table already answers "which groups to skip" with a lookup of about 55 nanoseconds and is 15 to 29 % faster
than the whole mesh. A stored nearest-view mask also beat idea 27's field in the quick run. The field cannot win on lookup
cost. It can only earn its place if at least one of these holds, and the summary reports all three:
1. It skips more work than the table at the same or fewer holes (the curve follows the boundary between stored views).
2. It needs clearly less memory or build time than the table for the same frame time.
3. It works where no table exists (the dragons have none today).

## Risks

- Wrong model (source 1): the atlas is per-view fits, the part with measured headroom (21 points on dragon_res4). Still,
  blending 3 anchors may blur the curve. Step 3 measures blended against exact per-view fits before any timing.
- Thin data (source 2): see the density check above.
- Slow inference format (source 3): the 14 MB table read on dragon_res1. Mitigations: zone cache, FP16, D sweep.
- CPU inference for GPU work (source 4): none in the gated arm; `field_cpu` exists to show the cost of doing it wrong.
- Cluster units (64 triangles) give less headroom than idea 27's per-triangle check. The 21-point figure may not carry over.
- The tier meshes are merged meshes; their self-occlusion may be lower than the dragon's.

## What would make me stop early

- Step 3: the per-view curved fit does not beat the planar cut by 10 points on at least 8 of 12 large meshes: no headroom, stop.
- Step 3: the nearest-view stored mask skips as much as the curved fit, at equal holes, on most meshes: the table already
  does this job. Stop and tell the owner (options: rest, or go on as measurement only).
- Step 5: an uncached rescoring costs more than the whole-mesh draw on most meshes even at D = 64, and the zone cache hit
  rate is under 50 %: it cannot win on time, stop.
- Quick run: `field` slower than `whole` on both quick meshes by more than 10 %.

## Build effort

About 2 worker days: GPU trainer and headroom stage (half a day), the tool with the compute scorer, cache and checks (one
day), flow, tests, pins, README (half a day). Then the quick run (15 min) and, on the owner's OK, the full run (about 3 h).
