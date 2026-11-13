# Playground idea 110 - learned batching of tree nodes per camera region

**Status:** PLANNED, implementation only; gate proposed (not yet confirmed by the owner); not built, not run.

Plan: `.ignore/implementation/plan_learned_node_batching.md`. The gate in section 2 of that plan is PROPOSED 2026-11-13 and must be confirmed by the owner (multiple choice) before any run.

## What it asks

Draw calls cost CPU time and state changes. Fixed-depth batching of a spatial tree is the usual engine technique; does a network that reads the camera position and cuts the tree per region draw the same visible groups in fewer or better batches, measured as GPU time on the RTX 3080? Per size tier, on idea 96's 9 merged meshes, on idea 89's held-out far cap views.

## How

- Visibility is idea 100's label set for both arms; the materials are synthetic (`split_materials`, seed 20261110), so a batch never mixes materials.
- Baseline: fixed-depth batches (depth 6, one draw per node and material). Learned: the batching network's per-node probability, walked from the root with tau 0.5, one draw per stop node and material.
- The tool (`cpp/`, target `nosp_x110_learned_node_batching`) reads one int32 batch file per arm and issues one draw per batch. It is not wired yet (see its TODOs).
- Shared basis by path: idea 96's flow (meshes, poses, held-out views), idea 100's `build_tree` and `camera_features`, idea 93's pooled_core, idea 92's write_rows and CSV helpers.

## Files

- `scripts/run_flow.py` - the flow (source, tool, tree, train, batches, timing, score, summary).
- `scripts/learned_node_batching_core.py` - the gate sentence, its GateSpec and the pure batching rules.
- `configs/learned_node_batching.json` - the settings; pins, `tool_sha256`, `groups_file`, `labels_root` and `train_cli` are empty.
- `cpp/` - the tool's sources, CMake and `build_tool.bat`.
- `tests/test_learned_node_batching.py` - pure tests; they run no binaries.
- `run_all.bat` - the entry point.

## Open items (TODO(main session))

- Idea 79's groups file for `read_groups`; idea 100's label folder for `read_visible`; the held-out camera positions key.
- The batching network trainer command (`train_cli`).
- The C++ mesh upload, draw loop, GPU timer and AC-power check.
- Pins and `tool_sha256`, after the source runs are confirmed.

## Gate (proposed, from the plan)

for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU time on the RTX 3080 of the visible groups drawn in the batches of the learned cut (one draw call per batch; the batches are the stop nodes of the walk on the network's per-node batch probabilities from the camera position, split by synthetic material) / the pooled GPU time of the same visible groups drawn in fixed-depth batches (one draw call per tree node at depth 6 and material) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the fixed-depth batches timed twice, from two separate uploads) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image quality and correctness are reported only.
