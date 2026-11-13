# Idea 120 - a frustum test that stops early on tree nodes fully inside the view

**Status:** PLANNED, implementation only; gate proposed; not built, not run. The gate in `plan_frustum_early_stop.md` section 2 is PROPOSED 2026-11-13 and must be confirmed by the owner before any run.

Plan: `.ignore/implementation/plan_frustum_early_stop.md`.

## What it asks

Does a learned early stop on the frustum walk of idea 100's tree cut the CPU time of the view test, against the standard hierarchical frustum walk, on idea 96's 9 merged meshes per size tier (about 100k, 250k and 500k triangles)?

## How

- The tree (idea 100's `node_core.build_tree` over idea 79's groups) is built once per mesh. Its boxes are bounded by each group's triangles, so the walk's tests are conservative.
- A network (idea 100's `train_node_net`, 3 seeds) maps the camera features and the look direction to one logit per node: fully inside the view or not, on training views from the mesh's own pose shell.
- The tool (`cpp/`, CPU only) times, per held-out far cap view and arm:
  - `hier`: the baseline, every reached node's box tested against the six planes;
  - `hier_b`: the same walk again (the A/A control);
  - `exact`: the exact early stop, a box fully inside the view accepts its subtree;
  - `net_seedS`: the learned early stop, a node with keep probability at least tau_hi accepts its subtree with no test.
- The gate is the learned walk's pooled CPU time over the baseline's, per tier, with idea 93's joint whole-direction bootstrap CI.
- Correctness is counted and reported, never gated: extra kept groups (overdraw) and missed groups (must be 0 by construction; the flow stops if not).

## Files

- `scripts/run_flow.py` - the flow (source, tool, tree, views, train, probs, timing, score, summary).
- `scripts/frustum_early_stop_core.py` - the gate sentence, its `GateSpec`, the frustum math, the node classes, the reference walk, the threshold rule, the features and the binary writers.
- `cpp/src/nosp_x120_frustum_early_stop.cpp`, `cpp/src/x120_walk.hpp`, `cpp/src/x120_io.hpp`, `cpp/src/x120_io.cpp` - the tool and its walk; `cpp/CMakeLists.txt`, `cpp/build_tool.bat` - the standalone build into `build-variants/x120`.
- `configs/frustum_early_stop.json` - the settings and the pins (all empty).
- `tests/test_frustum_early_stop.py` - the gate, the frustum math, the walk semantics, the threshold, the layouts and the stage list. Pure tests, no binaries.
- `run_all.bat` - the entry point.

## Gate (PROPOSED, verbatim from the plan)

for every size tier of idea 95 (T100k, T250k, T500k) where meshes apply, on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8) with their camera orientations from split_orientations, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the frustum walk with the learned early stop (a node whose keep_prob is at least tau_hi is accepted as fully inside without a box test, and a node whose box is fully inside accepts its subtree) / the same pooled sum for the standard hierarchical frustum walk (every reached node's box tested against the six planes) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the hierarchical walk timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, or if a tier has fewer than 3 meshes, the verdict is INCOMPLETE, recorded BLOCKED. Image quality and correctness (extra kept groups, missed kept groups) are reported only.

## Run

    playground\120_frustum_early_stop\cpp\build_tool.bat
    playground\120_frustum_early_stop\run_all.bat --quick
    playground\120_frustum_early_stop\run_all.bat

Nothing here has been built or run. The first run needs the TODO items in `plan_frustum_early_stop.md` section 5 closed.

## TODO(main session)

- `read_groups` (run_flow.py): idea 79's prepare groups and their triangle bounds from idea 95's `07_prepare/<mesh>/groups.*`.
- `view_cameras` (run_flow.py): confirm the poses file layout (`05_costs/<mesh>/poses.csv`).
- `unit_radius` (config): idea 95's unit radius.
- `train_node_net` (idea 100) asserts 5 features; this idea feeds 8. Generalise the width in idea 100's module or pass it in (not edited here).
- The tool does not check AC power (idea 97 has `PowerStatusWin`); add it or record the host state.
- The order rule (seeded shuffle of arms per view and repeat) is this idea's own; confirm it against idea 80's rule.
- Pins and `tool_sha256` stay empty until each file is read and the tool is built.
