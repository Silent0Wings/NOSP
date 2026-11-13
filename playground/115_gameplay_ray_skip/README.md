# Idea 115 - gameplay raycasts that reuse idea 103's subtree skip

**Status:** PLANNED, implementation only; gate proposed; not built, not run.

Plan: `.ignore/implementation/plan_gameplay_ray_skip.md` (section 2 holds the PROPOSED gate, not yet confirmed by the owner).

## What it asks

Gameplay code asks the mesh many questions per frame: line of sight from a camera to a target, a hitscan shot, a visibility test. Each question walks a BVH. Idea 103 disables the BVH subtrees that a camera's primary rays never reach, using a network that reads the camera position. This idea reuses idea 103's trained network and its skip, unchanged, on line-of-sight queries: 512 segments per view, from the camera to seeded points on the mesh, stopped at 99 % of their length. The question is whether the skip cuts the query cost, measured single-thread on the CPU against the same closest-hit walk with no node skipped. Answers that change (blocked becomes clear or the reverse) are reported as holes, never gated.

## Files

- `cpp/src/nosp_x115_gameplay_ray_skip.cpp`: the timing tool (`--self-check`, the run). It compiles idea 103's `x103_tinybvh.cpp` and idea 79's topology, groups and removal by path.
- `cpp/CMakeLists.txt`, `cpp/build_tool.bat`: standalone build into `build-variants/x115`.
- `scripts/gameplay_ray_skip_core.py`: the gate, the arms, `split_targets` (the only random draw, seeded) and the removal rule.
- `scripts/run_flow.py`: stages `source` (idea 103's source stage, by path), `run103`, `tool`, `targets`, `timing`, `score`, `summary`.
- `configs/gameplay_ray_skip.json`: empty pins and an empty `tool_sha256`, so the run stops INCOMPLETE until they are filled.
- `tests/test_gameplay_ray_skip.py`: pure tests (no binaries, no flow run).
- `run_all.bat`: the integrity check, then the flow.

## Before any run

1. The owner confirms the gate (multiple choice) and the baseline (closest-hit walk, or an any-hit walk as the usual engine technique for line of sight; see the plan's section 5).
2. Idea 103's full run must finish first (its `state.json` with `tree` and `train` stages is pinned here).
3. Fill the pins and `tool_sha256`, after building the tool with `cpp/build_tool.bat`.
4. Plug the laptop in. The tool refuses to time on battery unless `--allow-battery` is given.

TODO(main session): confirm the seeds (targets 20261115, order 20261315), warmup and repeats, and that idea 96's `mesh_args` carry `--mesh <OBJ>` as idea 97's tool expects.
