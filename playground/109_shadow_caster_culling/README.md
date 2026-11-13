# Idea 109 - shadow-caster culling learned from the light view

**Status:** PLANNED, implementation only; gate proposed; not built, not run. The gate is PROPOSED 2026-11-13 and must be confirmed by the owner before any run.

Plan: `.ignore/implementation/plan_shadow_caster_culling.md`.

## What it asks

A shadow map is drawn from each light's point of view, so every triangle in the light's frustum is drawn into it. The engine's usual cut is a box test against the light's frustum. Does a small network that reads only the light's position, trained on which groups own a shadow texel, cut the triangles drawn into the shadow map more than that test does? Per size tier, on idea 96's 9 merged meshes, with synthetic light poses.

## How

- A tree over idea 79's groups is built once per mesh with idea 100's `build_tree`, loaded by path.
- Synthetic light poses come from `split_light_poses` (fixed seeds). Lights are absent from the meshes, so they are generated here.
- The tool `cpp/` (`build-variants/x109/bin/nosp_x109_shadow_caster_culling.exe`) times the shadow pass per light pose: a depth-only draw of the arm's kept groups into a 1024 x 1024 shadow map, 64 draws per query, 20 timed rounds, idea 80's order rule. Arms: `full`, `full_b` (A/A), `lightfrustum` (the baseline), and one `net` arm per seed.
- The flow (`scripts/run_flow.py`) runs the stages source, tool, tree, poses, labels, train, masks, draw, score and summary. Idea 96's flow and idea 100's `node_core` are loaded by path; nothing of theirs is edited.

## Files

- `scripts/shadow_caster_culling_core.py` - the gate sentence, its `GateSpec`, the synthetic light poses, the light features, the threshold rule and the mask rows. Pure functions.
- `scripts/run_flow.py` - the flow.
- `configs/shadow_caster_culling.json` - the settings, with empty pins, an empty tool hash and an empty network table.
- `cpp/src/nosp_x109_shadow_caster_culling.cpp` - the timing tool (draw mode; labels mode not wired).
- `cpp/CMakeLists.txt`, `cpp/build_tool.bat` - the standalone build. The GPU timer is idea 97's, compiled by path.
- `tests/test_shadow_caster_culling.py` - pure tests: the gate text, the light poses, the features, the threshold on a hand case, the mask rows, the empty pins and the stage list. They run no binaries.
- `run_all.bat` - the entry point (`--quick`, `--list`, `--from`, `--only`).

## Gate (PROPOSED; verbatim from the plan)

for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the held-out light poses (split_light_poses, seed 20261114, distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over light poses of the GPU time of the shadow-map pass drawing the learned kept mesh (its kept tree nodes' groups, from the shadow-caster network at the light pose) / the same pass drawing the light-frustum culled mesh (every group's box tested exactly against the light's view frustum at the pose, the usual engine technique for shadow casters) < 1, and the upper end of its 95 % bootstrap CI over whole light directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (two separate uploads of the full mesh, drawn in the same rounds) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Shadow-map differences (light-visible groups dropped by the network) are reported only.

## Open items (TODO(main session))

- Idea 79's prepare output (groups and the triangle-to-group map) is not read yet (`_groups_for` in `run_flow.py`).
- Idea 96's inputs may not carry `unit_radius` (`_geometry`).
- Idea 100's `train_nodes.py` is not wired; the networks are pinned in the config after training.
- Labels mode needs idea 79's closest-hit code (`RunLabels` in the tool).
- The power check (plan section 4) is not wired in the tool; exit 3 is never returned yet.
- The header keys of the `# key=value` lines must match idea 87's `read_draw_csv` and `header_problems`; not confirmed.
- The tool's pins (`tool_sha256`) and the network table are empty until the build and training are done.
- The mesh loader is raylib's `LoadModel`; the triangle-to-group map must be in the same triangle order.

## Not built, not run

Nothing here has been compiled, tested or run. The gate is PROPOSED and needs the owner's confirmation first.
