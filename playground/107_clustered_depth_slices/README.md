# Idea 107 - learned depth slicing of the camera-aligned light clusters

**Status:** PLANNED, implementation only; gate proposed; not built, not run.

The gate in the plan is PROPOSED on 2026-11-13 by the main session and is not yet confirmed by the owner. No run is made until the owner confirms it (`.ignore/implementation/plan_clustered_depth_slices.md`, section 2).

Plan: `.ignore/implementation/plan_clustered_depth_slices.md`.

## What it asks

Clustered shading slices the view in depth, and the usual slicing is fixed and logarithmic. Where the lights sit at other depths, many clusters are empty and some are overfull. Can a small model that reads the camera position pick the slicing per view and cut the CPU time of the binning, against the fixed logarithmic slices, on idea 96's 9 merged meshes and idea 89's held-out far cap views?

## How

- Idea 96's runs are read, not re-run (pins in `configs/clustered_depth_slices.json`; empty until a run is recorded).
- Synthetic scene content, seeded (rule 9): `split_lights` gives 128 lights per mesh around the rig; `split_train_views` gives the training cameras, which are never gate views.
- Labels: for each training view, the grid gamma (0.5 to 2.0) with the fewest light tests. Model: ridge regression of log(gamma) on 5 camera features (the small model; no deep net).
- `cpp/` builds `build-variants/x107/bin/nosp_x107_clustered_depth_slices.exe`: a single-thread CPU timing of the binning for each view and arm, plus the light tests, empty and overfull clusters. A hidden window gives the renderer name for the header.
- The gate: the pooled binning time of the learned slices over the baseline (gamma 1), per tier, with idea 93's pooled statistic and a joint whole-direction CI; a pooled A/A control of the baseline.

## Files

- `scripts/run_flow.py` - the flow (source, tool, data, train, plan, time, score, summary).
- `scripts/clustered_depth_slices_core.py` - the gate sentence, its `GateSpec`, the slices, the cluster counts, the labels, the model and the synthetic content.
- `configs/clustered_depth_slices.json` - the settings, the seeds and the pins.
- `cpp/` - the tool's sources (`src/nosp_x107_clustered_depth_slices.cpp`, `src/x107_binning.hpp/.cpp`), `CMakeLists.txt` and `build_tool.bat`.
- `tests/test_clustered_depth_slices.py` - pure tests: the gate text, the slices, the cluster counts on hand cases, the model and the synthetic content. They run no binary.
- `run_all.bat` - the entry point.

## Gate (PROPOSED, verbatim from the plan)

for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the clustered binning with the learned depth slices / the same pooled sum with the fixed logarithmic slices (gamma 1) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the logarithmic binning timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image quality and correctness are reported only, and so are the light tests, the empty clusters and the overfull clusters.

## Run (after the owner confirms the gate)

    playground\107_clustered_depth_slices\cpp\build_tool.bat
    playground\107_clustered_depth_slices\run_all.bat --quick
    playground\107_clustered_depth_slices\run_all.bat

## Limits

- Only the CPU binning is timed; the shading pass is not, so no frame time is claimed.
- The lights are synthetic; a real scene's light layout is not measured.
- Moving lights and objects are not modelled.

## TODO(main session)

- Pins: `tool_sha256`, idea 96's `state_sha256` and the pins of the files the flow leans on are empty.
- The poses and view-rows formats are read as idea 95's `poses.csv` and idea 92's row file; confirm against a real run.
- The tool's round order is a shuffle with a no-repeat-at-the-boundary check, not idea 80's exact rule; confirm the rule to use.
- The tool's light tests and the Python count use the same definition, but a light exactly on a slice or tile boundary may differ in float precision (reported, not gated).
- The tool file, the CMake target and the `build-variants/x107` path are unbuilt; the first build may need include-path fixes.
