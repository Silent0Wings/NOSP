# Idea 116 - a collision broad phase with learned pair pruning per region

**Status:** PLANNED, implementation only; gate proposed; not built, not run.

The gate in the plan is PROPOSED by the main session on 2026-11-13 and must be confirmed by the owner (multiple choice) before any build of the tool's data or any run. The card, the verdict and the backlog entry are not written yet; the main session adds them (`doc/ideas/catalog.json`, `.ignore/todo/todo.md`, then the generator).

Plan: `.ignore/implementation/plan_broadphase_pair_pruning.md` (section 2 holds the proposed gate, verbatim here under "Gate").

## What it asks

Sort-and-sweep, the usual engine broad phase, tests every body against its neighbours in sorted order each frame. Most bodies in a frame never touch most others. Does a small network, trained on the recent motion of the bodies in each region of a tree built once over the mesh, cut the candidate pairs and the CPU time per frame, while missing few overlapping pairs? Per size tier, on idea 96's 9 merged meshes, on held-out synthetic body motion.

## How

- Idea 96's flow is loaded by path for the meshes and tiers; idea 100's `node_core.py` is loaded by path for `build_tree` (the tree over idea 79's groups, cut at depth 6 into regions).
- Scenes are `split_motion` (fixed seeds 20261116 to 20261118): bodies pulled towards three drifting attractors, reflected at the mesh's root box.
- The network is logistic regression in numpy, trained on the train scenes. Its features for frame t come from frames t-1 and t-2 only. The threshold keeps missed overlapping pairs at or below 0.1 % on the calib scenes.
- `cpp/` builds `build-variants/x116/bin/nosp_x116_broadphase_pair_pruning.exe`: a CPU-only tool (no GPU, no engine library). It times sort-and-sweep over all bodies (`sap`, plus `sap_b` for the A/A control) and the learned pass (region lookup, then sort-and-sweep over the kept bodies), 5 warm-up and 20 timed rounds, with a seeded arm order per round.
- The gate divides the learned pass's CPU time per frame by sort-and-sweep's, pooled per tier with idea 93's `pooled_core`, and reads the pooled A/A control before it.

## Gate (PROPOSED; from the plan)

for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on held-out body motion (16 test scenes of 100 frames, 512 bodies each, split seed of the test split), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled CPU time per frame of the learned broad phase (per body the region of its centre in the mesh's tree cut, the keep table of the region network at its threshold, then sort-and-sweep over the bodies in kept regions) / the pooled CPU time per frame of sort-and-sweep over all bodies, the same boxes < 1, and the upper end of its 95 % bootstrap CI over whole test scenes (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (sort-and-sweep over all bodies timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the timing host's CPU is not the one named in configs/broadphase_pair_pruning.json, the verdict is INCOMPLETE, recorded BLOCKED. Missed overlapping pairs (correctness) are reported only.

## Files

- `scripts/run_flow.py` - the flow (source, tool, tree, motion, train, tau, timing, score, summary).
- `scripts/broadphase_pair_pruning_core.py` - the gate sentence, its `GateSpec`, the scenes, the regions, the network, the threshold and the file formats.
- `configs/broadphase_pair_pruning.json` - the settings and the pins (empty until the build and review).
- `cpp/` - the tool's sources, `CMakeLists.txt` and `build_tool.bat`.
- `tests/test_broadphase_pair_pruning.py` - the gate, the regions, the scenes, the network, the threshold and the CSV checks. They run no binaries.
- `run_all.bat` - the entry point.

## Run

Not run. When the owner has confirmed the gate and the main session has built and pinned the tool:

    playground\116_broadphase_pair_pruning\cpp\build_tool.bat
    playground\116_broadphase_pair_pruning\run_all.bat --quick
    playground\116_broadphase_pair_pruning\run_all.bat

## Open items (main session)

- Group table of idea 79 per mesh (`group_table` in `run_flow.py`, `groups_file` in the config).
- The laptop's CPU name (`cpu_required`) and the power-state check (the TODO in `cpp/CMakeLists.txt`).
- Source pins and the tool's sha256; the verdict and the backlog entry.
