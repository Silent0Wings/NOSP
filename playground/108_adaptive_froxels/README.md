# Idea 108 - adaptive froxel resolution per region from the camera position

**Status:** PLANNED, implementation only; gate proposed; not built, not run. The gate is PROPOSED 2026-11-13 by the main session and waits for the owner's confirmation (plan section 2).

Plan: `.ignore/implementation/plan_adaptive_froxels.md`.

## What it asks

Fog and volumetric light are computed in a froxel grid (screen x and y, view depth z). The usual engine technique uses one resolution for the whole frustum. Does a network that reads the camera position, choosing one of three x-y resolutions per region of the scene, cut the cost of the froxel fog pass against the fixed 160 x 90 x 64 grid, on idea 96's 9 merged meshes, per size tier?

Regions are the nodes at depth 4 of idea 100's tree over idea 79's groups. The lights, fog volumes and camera paths are synthetic and seeded (`split_*` in `scripts/adaptive_froxels_core.py`).

## Files

- `scripts/run_flow.py` - the flow (source, tool, scene, regions, labels, train, timing, score, summary). Loads idea 96's flow and idea 100's `node_core.py` by path.
- `scripts/adaptive_froxels_core.py` - the gate sentence, its `GateSpec`, the levels, the regions, the labels, the softmax model, the `split_*` scene content and the timing sums. Numpy only.
- `configs/adaptive_froxels.json` - the grid, the levels, the seeds, the timing recipe and the pins (empty until pinned).
- `cpp/src/nosp_x108_adaptive_froxels.cpp` - the tool: command line, input readers, arm parser, self-check. The froxel passes are TODO(main session).
- `cpp/src/x108_levels.hpp` - the level table (integer, exact).
- `cpp/CMakeLists.txt`, `cpp/build_tool.bat` - the standalone build into `build-variants/x108`. Idea 97's GL timer is compiled by path.
- `tests/test_adaptive_froxels.py` - pure tests only: the gate, levels, regions, labels, model, splits, timing sums and pins. Run: `python -m unittest discover playground/108_adaptive_froxels/tests`.
- `run_all.bat` - the entry point (`--quick`, `--list`, `--from`, `--only`, as the other flows).

## Gate (PROPOSED, verbatim from the plan)

for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the synthetic lights, fog volumes and camera paths of seed 20261108 (idea 108's split_* functions, the same for every mesh), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over whole directions of the GPU time on the RTX 3080 of the froxel fog pass (light injection and integration, N = 64 passes per timer query) with the learned per-region froxel resolution / the same pass on the fixed uniform froxel grid of 160 x 90 x 64 (the usual engine technique) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the fixed grid timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image error against a 320 x 180 x 64 reference grid is reported only.

## Open TODOs (main session, before any build)

- Tool: write the froxel passes (plan 3.4, steps 1 to 5), the timing CSV and the labels output. Until then a run exits 1 with a message.
- Flow: `load_group_centroids` (idea 79's prepare groups file under idea 95's output root) and the pose-file columns `cam_x, cam_y, cam_z` (confirm against idea 95's cost stage).
- Pins: `configs/adaptive_froxels.json` (idea 96's run and code, idea 100's node_core, idea 93's pooled_core) and `tool_sha256` after the build.
- Owner: confirm or change the gate by multiple choice before any run.
