# Idea 112 - a material and state sort learned together with the draw order

**Status:** PLANNED, implementation only; gate proposed; not built, not run. The gate is PROPOSED on 2026-11-13 and waits for the owner's confirmation (plan section 2) before any run.

Plan: `.ignore/implementation/plan_state_sort_order.md`.

## What it asks

Does a small network that gives each draw a sort key per camera view cut the GPU time of a view's draw set, against the usual engine order (sort by shader, then texture, front to back within each state)? The draw set is the same for both orders, so only the order and its render-state switches differ. Per size tier (about 100k, 250k and 500k triangles), on idea 96's 9 merged meshes.

## How

- Idea 96's run is read, not re-run: its state file and input meshes and poses are pinned in `configs/state_sort_order.json`.
- Synthetic material and texture ids per group come from a fixed seed (`split_materials`); no other scene data is used.
- Labels: the closest-hit depth of each group on the training poses, turned into an oracle order (a depth window with a state sort inside it).
- Network: an MLP of 3 layers of 128 on 10 features per (view, group), trained per mesh and seed (1337, 2024, 7), exported to ONNX.
- `cpp/` builds `build-variants/x112/bin/nosp_x112_state_sort_order.exe`: idea 97's timer by path, with the arms `statesort`, `statesort_b` (A/A) and `learned:PATH`.
- The gate divides the learned order's pooled GPU time by the state sort's, with idea 93's pooled_core for the per-tier median and joint CI.

## Files

- `scripts/run_flow.py` - the flow (source, tool, labels, train, orders, timing, score, summary).
- `scripts/state_sort_order_core.py` - the gate sentence, its `GateSpec`, the synthetic ids, the baseline and learned orders, the oracle target, the pair features.
- `configs/state_sort_order.json` - the settings and the pins (empty until the build and the owner's confirmation).
- `cpp/` - the tool's sources (`nosp_x112_state_sort_order.cpp`, the pure order header `x112_order.hpp`), `CMakeLists.txt` and `build_tool.bat`.
- `tests/test_state_sort_order.py` - the gate, the config, the orders, the target, the features. They run no binaries.
- `run_all.bat` - the entry point (`--quick`, `--list`, `--from`, `--only`).

## Open items (TODO(main session))

- The draw path and the depth mode of the tool are not wired yet (idea 92's and idea 97's code, to be read by path).
- The per-mesh inputs the flow reads (training and held-out camera positions, unit radius, mesh index, groups of idea 79) are not in idea 96's outputs yet.
- The trainer is to be checked against idea 100's `train_nodes.py`; `F93.mesh_sums` and `G.check_rows` are to be checked for the new arm names.
- The pins and the tool's sha256 are empty; the flow ends INCOMPLETE until they are filled.

## Gate (PROPOSED, from the plan)

for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the synthetic material and texture ids of section 3.2 with idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the mesh's draw set in the learned order (the network's sort key per view, state switches counted, not timed separately) / that of the state sort (the same draw set sorted by shader, then texture, front to back within each state) < 1, the median over the tier's meshes, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed back to back. Per tier, a pooled A/A control (the state sort timed twice, on two separate uploads of the mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image quality and correctness (pixel differences against the state sort) are reported only.

## Run (after the build and the owner's confirmation)

    playground\112_state_sort_order\cpp\build_tool.bat
    playground\112_state_sort_order\run_all.bat --quick
