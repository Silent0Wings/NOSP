# Idea 118 - a learned refit-or-rebuild decision per tree node in moving scenes

**Status:** PLANNED, implementation only; gate proposed; not built, not run. The gate is PROPOSED (plan section 2) and the owner has not confirmed it, so no run here is a verdict. The pick itself is not yet confirmed by the owner (`.ignore/ideas_spatial_x_picks_2026-11-13.md`, item 13).

**Plan:** `.ignore/implementation/plan_refit_or_rebuild.md` (sections 2 and 3 are frozen; section 5 is the execution log).

## What it asks

A tree over moving groups must be updated every frame. Refitting the boxes is cheap but loosens them; rebuilding is tight but costly. The usual engine rule refits every frame and rebuilds the whole tree when the SAH sum has grown past 1.2 times its value after the last rebuild. This idea trains a small logistic network on node features from the frame history (size, depth, SAH growth, centre motion, frame count) to predict whether a node's refit is good enough. Nodes the network marks are rebuilt; the rest are only refit. Per size tier, on idea 96's 9 merged meshes, the CPU time of the learned update is compared with the usual rule, with a pooled A/A control and a joint whole-path bootstrap CI.

## How

- The tree is idea 100's `build_tree` over the groups of idea 95's prepare stage (loaded by path). Group boxes are cubes of side sqrt(area) around each centroid (stand-in; the table has no triangle boxes).
- Motion is synthetic and seeded: `split_motion_paths` (24 paths of 32 frames per mesh: 12 training, 4 calibration, 8 held out and timed).
- `cpp/` builds `build-variants/x118/bin/nosp_x118_refit_or_rebuild.exe`: a standalone CPU timer (steady_clock, single thread) with the arms `baseline`, `baseline_b` (A/A) and `learned:PROBS:TAU`. No GL and no engine library.
- The flow stages are source, tool, tree, motion, train, timing, score and summary. The GPU name is recorded by nvidia-smi as the hardware record.

## Files

- `scripts/refit_or_rebuild_core.py` - the gate sentence, its `GateSpec`, the refit and SAH terms, the per-path tables and features, the logistic network, the threshold rule, the learned rebuild roots, the seeded motion paths. numpy only.
- `scripts/run_flow.py` - the flow (source, tool, tree, motion, train, timing, score, summary). Loads idea 96's and idea 100's flows by path.
- `configs/refit_or_rebuild.json` - the settings, the recipe and the pins (empty until the files are final).
- `cpp/src/nosp_x118_refit_or_rebuild.cpp`, `cpp/src/x118_tree.hpp`, `cpp/src/x118_tree.cpp` - the tool.
- `cpp/CMakeLists.txt`, `cpp/build_tool.bat` - the build (MSVC, Ninja, Release).
- `tests/test_refit_or_rebuild.py` - pure tests: the gate, the tree, the network and threshold on hand cases, the motion paths, the config, the stage list and rule 9. They run no binaries.
- `run_all.bat` - the entry point (`--quick`, `--list`, `--from`, `--only`).

## Gate (PROPOSED, verbatim from the plan)

for every size tier of idea 95 (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on idea 96's 9 merged meshes, on 8 held-out deterministic moving-object motion paths per mesh (32 frames each: paths 16 to 23 of split_motion_paths, the 12 training and 4 calibration paths excluded), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over paths and frames of the CPU time per frame of the learned refit-or-rebuild update (refit every node's box, then rebuild the subtrees below the network's top-most nodes whose refit-ok probability is below tau) / the same pooled sum of the baseline update (refit every frame, rebuild the whole tree when its SAH sum has grown past 1.2 times its value after the last rebuild) < 1, and the upper end of its 95 % bootstrap CI over whole motion paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Both updates are timed single-thread by idea 118's tool (build-variants/x118). Per tier, a pooled A/A control (the baseline timed twice, baseline_b / baseline) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the GPU named by nvidia-smi is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Tree quality (the SAH sum against a fresh rebuild) and the correctness checks are reported only.

## Run

    playground\118_refit_or_rebuild\cpp\build_tool.bat
    playground\118_refit_or_rebuild\run_all.bat --quick
    playground\118_refit_or_rebuild\run_all.bat

Not run yet. The main session builds, fixes the TODOs in the plan, pins the files and asks the owner to confirm the gate first.
