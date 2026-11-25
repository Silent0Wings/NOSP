# Plan: idea 178, path swap re-check with a measured swap cost (re-check of idea 26, no network at first)

Folder (to create at build time): `playground/178_path_swap_recheck/`. Outputs: `playground/_output/178_path_swap_recheck/`.
Parents: idea 26 (FAIL at Gate 1, full run 2026-11-05) and idea 53 (FAIL inherited from 26's record). Both stay untouched,
with their outputs; idea 53 keeps reading idea 26's record.
Status: PLAN ONLY (2026-11-24). No folder, no code, no run. The decision rule below is PROPOSED; the owner picks it.

## Goal

Find out, cheaply and for good, whether swapping trees along a camera path can pay: measure the real swap cost in ms and test
on a big mesh and on paths whose views really differ. Train a predictor only if the measured gain is large.

## What idea 26's record says (checked)

- One run of about 5 minutes: bunny, one path (great circle, 720 frames), 64 segments, 5 trees (`full/verdict.json`).
- The swap price was chosen, not measured: `SwapSchedulerMain.cpp:1134-1137` sets the unit so that lambda 1 prices one load like
  one whole segment of ray work (1,279,573 cost units per ms, `label_summary.json`). A real load took 0.36 ms (`load_times.csv`,
  trees of 97 to 123 KB), while a segment is 11 frames of the path. Ray work was never converted to ms.
- Even with free swaps (lambda 0) the gain over one whole-path tree was 1.72 % (same path) and 0.90 % (perturbed runs). At
  lambda 1 it was -4.60 % and -5.01 %. So on the bunny great circle the upper limit is already under 2 %; no re-run can beat it.
- Never run: the segment sweep (32 / 64 / 128), the alpha sweep, the paths `front_arc` and `revisit` (pose files written, never
  built), any mesh other than the bunny. No network was trained.

## What is reused (called, never edited)

- `build/bin/nosp_swap_scheduler.exe`: `write-path`, `build` (`--mesh PATH --segments --alpha --rays --k`), `label`
  (`--lambda L` takes any multiplier, `--store disk|ram`, `--load-ms`), `gate1`. The exact oracle (`SwapScheduleOracle.hpp`)
  stays as it is: one resident tree, one staging slot, J = ray cost + lambda x load ms.
- Engine headers and library for tree build, bucket read and ray trace (linked read only by the new tool, like idea 176's tool).
- `_shared` pipeline and `flow_common`; `external/3d/dragon_res1.obj.txt` (871,414 triangles) and the bunny.

## New files (all inside the new idea folder)

- `README.md`, `run_all.bat`, `configs/gate.yaml` (STATUS: PROPOSED), `configs/recheck.json` (meshes, paths, sweeps, seeds).
- `cpp/CMakeLists.txt`, `cpp/build_tool.bat`, `cpp/src/nosp_x178_swap_cost.cpp` (built into `build-variants/x178/`): the two
  measurements of step 2.
- `scripts/run_flow.py`, `scripts/make_paths.py` (extra pose files in the tool's CSV format), `scripts/recheck_math.py`
  (unit conversion, pooled gains, bootstrap, the decision line).
- `tests/`: conversion maths, decision rule, path files, record parsing (about 15 small tests).

## Steps (stage 1, no network)

1. Checks before coding (read only): the tool loads `dragon_res1.obj.txt` through `--mesh PATH`; the pose CSV format of
   `write-path`; what `gate1.json` holds per cell.
2. Measure, with `nosp_x178_swap_cost` (CPU, quiet machine, on mains power, 31 repeats, median and 99th percentile):
   - ray work in ms: trace each segment's rays with the resident tree, record wall ms and the cost units the oracle uses, and
     fit "ms per cost unit" per mesh. Report the fit error; if it is over 10 %, report gains in traced ms directly.
   - swap in ms: read + rebuild of one tree from the bucket, warm file cache and cold; and, as a second column, the upload of the
     tree's buffers to the GPU (buffer upload followed by a finish), for the case where the tree is used on the GPU.
   - measured lambda = cost units traced per ms. It goes to `label --lambda` as a multiplier of the tool's unit.
3. Control: re-run the bunny great circle at 64 segments and compare with idea 26's record (free-swap gain 1.72 % / 0.90 %).
   A mismatch stops the run: the tool or the inputs changed.
4. Oracle on dragon_res1, four paths, 64 segments, lambda 0 (the upper limit) and the measured lambda, with perturbed
   held-out runs only (`--runs 0 --val 0 --heldout 32`; no training data is needed):
   - `great_circle` and `revisit` from the tool; `helix` from the tool;
   - two new paths from `make_paths.py` where the views really differ: "skim" (close pass along the surface at 0.4 radius, then
     far away at 8 radius) and "two sides" (stays in front, crosses to the back, returns).
5. Sweeps on dragon_res1: segments 32 and 128 on the great circle and on the best path of step 4; alpha 0.5 and 1.0 on the best path.
6. Decision line (see the proposed rule): gain of the oracle over the whole-path tree and over the best single tree, in %
   and in ms saved per path against total swap ms, per cell, with a 95 % bootstrap range over the held-out runs.

## Data sizes

- Per cell: 720 frames, 64 x 64 rays per frame, 5 trees + the whole-path tree, 1 nominal + 32 perturbed runs.
- Bunny trees are about 100 KB each. Dragon_res1 trees are estimated at 30 to 60 MB each, so a load is estimated at 10 to 40 ms
  (1 to 3 frames at 60 fps): on this mesh the real swap cost matters, which is why it is measured.

## Where things run, with time estimates

- Stage 1 has no network: no training and no inference. Tree builds, traces and the oracle run on the CPU (CPU work, CPU
  answer). The GPU is used only to time the buffer upload.
- Idea 26's record: build 35 s and label 4.6 minutes for the bunny with 106 runs. With 33 runs a bunny cell is about 2 minutes.
- Dragon_res1 (estimate, 125x more triangles): build 6 to 15 minutes and label 5 to 10 minutes per cell at 64 segments; a
  128-segment cell about 3x that. The first dragon cell is timed and the rest is re-estimated before going on.

## Quick and full runs

| | quick (wiring only, never a result) | full |
|---|---|---|
| meshes | bunny; dragon_res4 (11,102 triangles) | bunny (control); dragon_res1 |
| paths | great_circle | 5 paths at 64 segments |
| segments, rays | 16, 16 x 16 | 64 (plus 32 and 128 on two paths), 64 x 64 |
| alpha | 0.75 | 0.75 (plus 0.5 and 1.0 on the best path) |
| held-out runs | 4 | 32 |
| cost measurements | 3 repeats | 31 repeats, quiet machine |
| estimated time | about 4 minutes | about 4 to 5 hours (bunny 15 min, 5 dragon cells 1.5 to 2 h, sweeps 2 to 2.5 h, measurements 10 min) |
| timeout (2x) and stall watch | 8 minutes | 10 hours; stall = no new log line for 30 minutes |

The measurement stage is timing: nothing else runs beside it (no commits, no agents, a silent watcher only), on mains power,
with the cooldown rule. The counting stages are not timing and need no quiet machine. Heavy runs wait for the owner's OK.

## Proposed decision rule (PROPOSED: the owner confirms; multiple choice, recommended first)

"Gain" = pooled cost of the oracle schedule against the one whole-path tree, on the perturbed held-out runs.

1. **(recommended)** CLOSE for good if the free-swap gain (lambda 0, the upper limit) is under 2 % on every dragon_res1 cell.
   OPEN stage 2 only if, at the measured swap cost, some dragon_res1 cell gains at least 5 % over both the whole-path tree and
   the best single tree, with the low end of its 95 % range at least 2 %, and the ms saved exceed the total swap ms. Anything
   between is "at rest": reported, the owner decides.
2. One line at 2 %: a gain of at least 2 % at the measured swap cost on any dragon_res1 cell opens stage 2; otherwise close.
3. Stricter: open stage 2 only if at least 2 of the 5 paths gain 5 % or more at the measured swap cost, counted in traced ms
   (wall clock), not in cost units; otherwise close.

In every option the bunny is a control only, and a close means: the idea rests, ideas 26 and 53 keep their FAIL, no network.

## Stage 2 (only if stage 1 opens it, and only after a second OK from the owner)

- The owner's idea: the future position is predictable, so the next tree can be ready before it is needed. A background thread
  loads the predicted tree into the staging slot; the main thread only activates it at a segment boundary.
- First the cheap arm with no training: straight-line prediction (position + velocity x lead time), nearest segment, its tree.
  Lead time = measured load ms plus a margin. If this arm already reaches the oracle within 1 %, no network is built.
- Network arm (must beat the straight-line arm): a small MLP, input = position, velocity, look direction and the active tree,
  output = one of the 5 trees or "no swap". Data: 512 perturbed runs x 720 frames per path (about 370,000 rows), labels from the
  oracle; held-out runs use separate seeds.
- Training: GPU only, refused otherwise. Estimate: under 5 minutes per seed, 3 seeds.
- Inference: the answer goes to the CPU scheduler, the network is tiny, so it runs on the CPU (ONNX, one call per segment
  boundary, not per frame). Estimate: under 0.05 ms per call; measured, and added to the cost with the swap ms and stall frames.
- Stage 2 gets its own gate proposal when it is opened (against the nominal-schedule lookup, as in idea 26).

## Designed against the owner's four failure sources

- Wrong model for the data: no model until the oracle shows room; then a no-training arm must be beaten first.
- Thin or poor data: stage 1 goes from 1 cell to about 15 (2 meshes, 5 paths, sweeps); stage 2 uses 8x more runs than idea 26 planned.
- Slow inference format and device: ONNX on the CPU for a CPU decision, once per segment, counted in the result.

## Risks

- The path-weighted build may be too slow or too large on 871,414 triangles. Fallback, said plainly in the report:
  dragon_res2 (202,520 triangles).
- "Ms per cost unit" may not be one number (cache effects). Then gains are reported in traced ms, and lambda per mesh.
- The tool allows at most 5 trees; more trees might gain more. Reported as a limit, not tested here.
- The oracle is an upper limit on its own segment grid; a real scheduler can only do worse. A close is therefore safe; an open is not yet a win.
- The new paths are made by this idea; they are fixed in the config before any cost is read.

## Stop early when

- The bunny control does not reproduce idea 26's record: stop, find out why.
- The first dragon_res1 cell takes over 45 minutes: switch to dragon_res2 and tell the owner.
- After the five paths at 64 segments the free-swap gain is under 1 % everywhere: run one 128-segment cell only, then close.
- The measurement repeats disagree by more than 10 % (noisy machine): INCOMPLETE, re-measure later; no decision from noisy numbers.

## Effort

Build: about 1 day (one small C++ tool, the flow, the path script, about 15 tests, README, gate file). Full run: about 4 to 5
hours, no GPU training. Stage 2, if opened: about 1 more day of build and about 1 hour of runs. For the main session: add the
todo entry and the queue line with the same id.
