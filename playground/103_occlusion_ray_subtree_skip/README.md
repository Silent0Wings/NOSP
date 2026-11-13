# Idea 103 - ray tracing that skips the subtrees the camera's rays will miss

**Status:** PLANNED, implementation only; gate proposed, not confirmed; not built, not run.

**Plan:** `.ignore/implementation/plan_occlusion_ray_subtree_skip.md` (planned 2026-11-13, "no running, just coding"). Backlog: `occlusion-ray-subtree-skip`.

## What it asks

A primary ray walks a fixed BVH from its root. From one camera region many subtrees are never hit. Idea 100's network reads the camera position and gives a keep probability per idea 79 group. The idea switches off the BVH8 nodes whose groups all fall below idea 100's tau, with no rebuild, and asks whether the walk over the kept tree is faster than the same walk with no node skipped, per size tier, on idea 96's 9 merged meshes.

## How

- Idea 96's and idea 95's finished runs are read, not re-run (inputs, check, prepare, costs; pinned in `configs/ray_skip.json`).
- The tree over idea 79's groups, the visibility labels and the network are idea 100's: `node_core.py` and `train_nodes.py` are loaded by path, and idea 100's tool gives the labels (`--mode labels`). Idea 103 trains its own network per seed (1337, 2024, 7).
- `cpp/` builds `build-variants/x103/bin/nosp_x103_ray_skip.exe`: a BVH8_CPU walk (tinybvh) with a per-node disabled bit, and the same walk with an all-zero mask as the baseline, single thread.
- Arms per view: `full`, `full_b` (the A/A pair) and `skip_seed<S>`, one per seed. The probabilities enter as `--probs NAME=PATH` (raw float32, views x groups) and `--tau NAME=X`.
- The gate is the per-tier median over meshes of the worst-seed pooled ratio skip / full, with a joint whole-direction CI from idea 93's `pooled_core`; a pooled A/A control is read before the gate. Holes (rays whose closest hit changes) are reported only.

## Files

- `scripts/run_flow.py` - the flow (source, tool, tree, labels, train, timing, score, summary).
- `scripts/ray_core.py` - the gate sentence, its `GateSpec`, the arm names, the group probabilities, the reference rule of a disabled node, and the trace rows.
- `configs/ray_skip.json` - the settings and the pins (empty: the run ends INCOMPLETE until they are filled).
- `cpp/` - the tool's sources and `build_tool.bat` (written by the C++ worker).
- `tests/test_ray_skip.py` - the gate, the arms, the probabilities, the rule, the trace rows and the stage list. They run no binaries and import no torch.
- `run_all.bat` - the entry point.

## Open points for the owner and the main session

- The gate in the plan (section 2) is PROPOSED. The owner confirms or changes it by multiple choice before any run.
- Not in the plan, chosen here: `order_seed` 20261303, warmup 5, repeats 20, hole budget 0.001 (idea 100's). To confirm.
- The ray grid is set by `--width` and `--height` = 64 on the tool. To confirm with the C++ CLI.

## Gate (verbatim from the plan, proposed)

for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled single-thread time of tracing idea 79's 64 x 64 primary rays of the view through the full mesh's BVH8_CPU (tinybvh, as idea 86) with the network's disabled nodes skipped / the same walk with no node skipped < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (two copies of the tree) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes. Rays whose closest hit changes are reported only (holes).

## Run

    playground\103_occlusion_ray_subtree_skip\cpp\build_tool.bat
    playground\103_occlusion_ray_subtree_skip\run_all.bat --quick
