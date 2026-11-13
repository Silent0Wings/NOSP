# Idea 104 - a learned draw order for early depth rejection

**Status:** PLANNED, implementation only; gate proposed, not confirmed; not built, not run.

Plan: `.ignore/implementation/plan_occlusion_draw_order.md` (planned 2026-11-13; "no running, just coding").

## What it asks

With the depth test on, pixels behind what is already drawn are rejected before shading. Drawing the biggest occluders first rejects the most. Does a network that reads the camera position and ranks idea 100's tree nodes by how much they hide give a faster draw order than plain front-to-back order of the node boxes' nearest points? Per size tier, on idea 96's 9 merged meshes, with idea 89's held-out far cap views.

## How

- Idea 96's and idea 95's runs are read, not re-run: the merged meshes, poses, direction ids and groups (pinned in `configs/draw_order.json`).
- The tree and the camera features are idea 100's `node_core.py`, loaded by path.
- Labels: the tool's `--mode labels` gives per training pose the final visible pixels of each tree node's groups (plan section 3).
- Orders: `scripts/order_core.py` gives `order_groups` (the network's scores, children by descending score) and `front_to_back` (children by ascending distance to the node box's nearest point).
- Draw: the tool's `--mode draw` with `--order NAME=PATH` for `front_to_back`, `front_to_back_b` (the same order, a second upload, for the A/A control) and `learned_seedS`; N = 512 draws per timer query, a fixed-cost fragment shader of 64 dependent steps.
- The gate divides the learned order's pooled GPU time by the front-to-back order's, per tier, with idea 93's pooled median and joint CI.

## Stages

`source`, `tool`, `tree`, `labels`, `train`, `orders`, `draw`, `score`, `summary` (`scripts/run_flow.py`).

## Open items (not yet done)

- `train`: the MSE network on log1p(pixels) is not written. Idea 100's `train_nodes.py` is BCE on visibility labels and is not reused. The stage ends INCOMPLETE with a `TODO(main session)` marker.
- The label file name (`*_node_pixels.f32`), the output name `score` of the ONNX graph, the `--shader-steps` flag and the `--mode labels` flags are taken from the plan's text and must match the C++ tool.
- The order seed (20261104), the network settings (taken from idea 100's trainer) and the draw's N = 512 are not fixed by the plan; the main session confirms them.
- Empty pins and an empty `tool_sha256` end any run INCOMPLETE until filled.

## Gate (proposed, verbatim from plan section 2; not confirmed by the owner)

for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU time (N = 512 draws per timer query) of drawing all of the mesh's groups in the network's node order / in front-to-back order of the node boxes' nearest points, with a fragment shader of fixed cost (64 dependent arithmetic steps per pixel, so rejected pixels matter), < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (front-to-back drawn from two uploads) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. Overdraw is reported.

## Files

- `scripts/order_core.py` - the gate sentence, its GateSpec and the pure order rules. No import of another idea.
- `scripts/run_flow.py` - the flow (stage list above).
- `configs/draw_order.json` - the settings and the pins (empty until filled).
- `tests/test_draw_order.py` - the gate, the order rules, the config and the stage list. They run no binary and import no torch.
- `run_all.bat` - the entry point.
- `cpp/` - the draw tool (written by a separate worker; not built).

## Run (not yet)

    playground\104_occlusion_draw_order\cpp\build_tool.bat
    playground\104_occlusion_draw_order\run_all.bat --quick
