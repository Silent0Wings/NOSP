# Idea 105 - predictive loading of tree nodes (streaming prefetch)

**Status:** PLANNED, implementation only; gate proposed, not confirmed; not built, not run.

Plan: `.ignore/implementation/plan_occlusion_streaming_prefetch.md` (no gate is declared until the owner confirms it by multiple choice).

## What it asks

A scene bigger than GPU memory keeps only some tree nodes resident and loads the rest when they come into view, which stalls frames. Does a network that reads the camera's position and motion, and loads the nodes it predicts for the next 60 frames, cut the critical-path upload time against load on demand with least-recently-used eviction, under the same GPU budget (25 % of each mesh's node bytes)? Per size tier, on idea 96's 9 merged meshes.

## How

- Idea 96's flow (meshes, inputs), idea 100's flow (its tree over idea 79's groups, its labels tool, its node labels) and idea 99's `split_camera_paths` are loaded by path; nothing of theirs is edited.
- Camera paths: 8 gated paths of 240 frames (seed 20261299) and 8 training paths (seed 20261298).
- Needed nodes per frame: idea 100's tree nodes over the frame's ray-visible groups (its `--mode labels`).
- Network: 5 camera features (idea 100's `camera_features`) plus the camera velocity over the last 4 frames; 8 inputs, one output per node; trained on the training paths, targets "needed within the next 60 frames".
- Simulation (`scripts/prefetch_core.py`, `simulate`): two policies, `lru_demand` and `learned_prefetch` (the highest-probability non-resident nodes, at most 5 % of the budget per frame).
- Timing: idea 105's tool (`build-variants/x105`) replays each schedule on the RTX 3080 and writes per-frame critical and prefetch bytes and times.
- Score: per tier, idea 93's pooled statistic (worst of 3 seeds per mesh, median over meshes, joint bootstrap CI over paths), with the A/A control of load on demand replayed twice.

## Files

- `scripts/prefetch_core.py` - the gate sentence, its `GateSpec`, node bytes, the cache simulation, prefetch selection, targets, features and schedule rows.
- `scripts/run_flow.py` - the flow (source, tool, tree, paths, labels, train, schedule, timing, score, summary).
- `configs/prefetch.json` - the settings and the pins (empty until the main session fills them).
- `cpp/` - the tool's sources and `build_tool.bat` (worker A).
- `tests/test_prefetch.py` - the gate, node bytes, the simulation, targets, features, schedule rows and the stage list. They run no binaries and import no torch.
- `run_all.bat` - the entry point.

## Gate (proposed, verbatim from the plan)

for every size tier of idea 95, on idea 96's 9 merged meshes under a GPU budget of 25 % of each mesh's bytes, on 8 camera paths per mesh of 240 frames (idea 99's split_camera_paths, seed 20261299), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over frames of the measured upload time on the critical path (nodes a frame needs that are not resident) with the network's prefetch (at most 5 % of the budget prefetched per frame) / with load on demand and least-recently-used eviction < 1, and the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the load-on-demand schedule replayed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. A frame's needed nodes are idea 100's tree nodes over its ray-visible groups.

## Run (after the owner confirms the gate and the main session builds and pins)

    playground\105_occlusion_streaming_prefetch\run_all.bat --quick
    playground\105_occlusion_streaming_prefetch\run_all.bat

Tests (pure, no binaries): `python -m unittest discover playground/105_occlusion_streaming_prefetch/tests`
