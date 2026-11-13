# Idea 106 - a learned light list per screen tile from the camera position

**Status:** PLANNED, implementation only; gate proposed; not built, not run.

The gate is PROPOSED 2026-11-13 and must be confirmed by the owner before any run (`.ignore/implementation/plan_tiled_light_lists.md`, section 2). Nothing here has been compiled, trained, timed or tested by a run.

## What it asks

Tiled and clustered shading test every light against every screen tile to build per-tile light lists. Can a small network, reading the camera position and the tile's place on screen, say which lights a tile will probably see, so that only those lights are tested exactly against the tile's frustum? Per size tier, on idea 96's 9 merged meshes, measured as CPU time per view of the list build against the exact per-tile frustum test of every light.

## How

- A synthetic light set (fixed seed, shared by all meshes) and synthetic training views (fixed seeds) give the labels: the exact per-tile lists, written by the tool in `--mode labels`.
- One small MLP per seed (torch, CPU) predicts the keep probability of each light for each tile; a threshold tau per seed is calibrated on separate calibration views, dropping at most 0.1 % of the visible pairs.
- The tool (`cpp/`, `build-variants/x106`) times, per held-out view, the exact baseline, its A/A twin, and the learned list per seed. The frusta are built outside the timed part. Round order follows idea 80's rule.
- Idea 93's pooled statistic and joint whole-direction CI decide each tier, with a pooled A/A control of the baseline.

## Files

- `scripts/run_flow.py` - the flow (source, tool, labels, train, calibrate, probs, time, score, summary).
- `scripts/tiled_light_lists_core.py` - the gate sentence, its `GateSpec`, the scene and camera generators, the tile grid, the network features, the threshold rule and a numpy reference of the tile test.
- `cpp/` - the tool (`x106_tiles` culling, the timing and the outputs) and `build_tool.bat`.
- `configs/tiled_light_lists.json` - the settings and the pins (all empty until the main session fills them).
- `tests/test_tiled_light_lists.py` - the gate, the config, the tile grid, the scene generators, the threshold rule and the stage list. They run no binaries.
- `run_all.bat` - the entry point.

## Open items (TODO main session)

- Pins: the tool's sha256 after its build, idea 96's code, config, state and input files.
- Held-out camera rows: convert idea 96's poses at `cap_far_rows` to the camera CSV (`run_flow._held_out_cameras`).
- Scene scale: the lights use a unit region around the origin; confirm the meshes are normalised that way.
- Idea 93's `mesh_sums` and idea 92's `G.net_arm` naming must match the arm names used here (`full`, `full_b`, `net_seedS`).
- Torch is imported in the training stages only; check it is in the flow's Python environment.
