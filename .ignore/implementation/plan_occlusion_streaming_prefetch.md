# Plan: predictive loading of tree nodes for scenes larger than GPU memory (idea 105)

**Plan Status:** PLANNED 2026-11-13. Implementation only (owner, 2026-11-13: "no running, just coding"). The gate in section 2 was declared by the owner in round 50. Backlog: `occlusion-streaming-prefetch`. Folder: `playground/105_occlusion_streaming_prefetch/`.

**Source:** the owner's request of 2026-11-13: ideas that use spatial-partition data plus views from the camera to optimise X (occlusion queries, level of detail, ray tracing, draw order, streaming); "same flow, new sub agents, wire the new ideas, no running, just coding".

## 1. Why

A scene bigger than GPU memory keeps only some nodes resident and loads the rest when they come into view, which stalls frames. A network that reads the camera's position and motion predicts which nodes will be needed soon, so they are loaded ahead.

## 2. Gate (declared by the owner in the goal of 2026-11-13, round 50, before any run)

Declared word for word by the owner (round 50); first written by the main session.

> for every size tier of idea 95, on idea 96's 9 merged meshes under a GPU budget of 25 % of each mesh's bytes, on 8 camera paths per mesh of 240 frames (idea 99's split_camera_paths, seed 20261299), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over frames of the measured upload time on the critical path (nodes a frame needs that are not resident) with the network's prefetch (at most 5 % of the budget prefetched per frame) / with load on demand and least-recently-used eviction < 1, and the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the load-on-demand schedule replayed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. A frame's needed nodes are idea 100's tree nodes over its ray-visible groups.

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their poses through idea 96's flow, loaded by path as idea 97 does; idea 100's tree over idea 79's groups (`playground/100_occlusion_node_pruning/scripts/node_core.py`: `build_tree`, `node_labels`, `walk`, `camera_features`) and its per-pose ray-visibility labels (its tool's `--mode labels`); idea 93's pooled_core for the per-tier pooled median and joint CI; the RTX 3080 with idea 92's power, renderer and order-rule checks. Holes are reported only.

- Needed sets: per path frame, idea 100's tool `--mode labels` on the path frames (cameras looking at the rig centre), giving (frames, G) visibility; node sets by idea 100's `node_labels`.
- Network: input idea 100's camera_features of the frame plus the camera velocity over the last 4 frames (3 values, unit_radius per frame), output N probabilities that the node is needed within the next 60 frames; trained like idea 100's trainer on paths from the same generator with seed 20261298 (training paths, never the gated ones).
- Simulation (pure, `prefetch_core.py`): `simulate(needed, probs, node_bytes, budget_bytes, prefetch_bytes, policy)` for policies `lru_demand` and `learned_prefetch` (prefetch the highest-probability non-resident nodes up to the per-frame budget, evict least recently used), returning per frame critical bytes, prefetched bytes and resident bytes; deterministic.
- Timing (`nosp_x105_prefetch`): replays each policy's upload schedule (a CSV: frame, path, policy, kind (critical or prefetch), bytes) on the RTX 3080 with glBufferSubData into a ring of buffers of the budget size, glFinish after the critical uploads of a frame, steady_clock; policies `lru_demand`, `lru_demand_b` (A/A), `learned_seedS`; output `PREFIX_frames.csv`: frame, path, policy, critical_bytes, prefetch_bytes, critical_ns, prefetch_ns.
- Flow (`scripts/run_flow.py`): stages `source` (pins), `tool` (pin, `--self-check`), the idea's data stages, `train` where a network is trained (seeds 1337, 2024, 7, idea 100's trainer style), the timing stage, `score` (per tier, idea 93's pooled_core), `summary` (GateSpec decide). Config `configs/prefetch.json` with empty pins. Pure tests only in `tests/`.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/105_occlusion_streaming_prefetch/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x105_prefetch.cpp` (plus any `cpp/src/x105_*.hpp/.cpp` it needs), `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/prefetch_core.py`, `scripts/run_flow.py`, `configs/prefetch.json`, `tests/test_prefetch.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Execution log

2026-11-13: implemented by two haiku workers (C++ and Python); nothing built, run or tested. The main session fixes every TODO(main session) and assumption below before any build (round 50).



2026-11-13: planned; workers started on implementation only (no build, no run, no training).

2026-11-13: CLI alignment by a haiku worker (flow side only; nothing built or run), report verbatim:

> Fixed the flow to match the tool. Nothing was built, run or tested, per the rules.
> 
> **Mismatches fixed**
> - `paths_stage` / `write_poses`: the labels poses CSV was `index,px,py,pz`. The tool's `ReadPosesCsv` needs the 14-column layout with target, up and fovy. `write_poses` now writes it, with target = rig centre, up = (0,1,0), fovy = idea 96's fovy.
> - `timing_stage` and `score_stage`: they read the frames CSV with idea 87's draw reader, which expects different columns. Replaced with a local `read_frames_csv` (`frame,path,policy,critical_bytes,prefetch_bytes,critical_ns,prefetch_ns`).
> - `timing_stage` header check: idea 87's check required `adjacent_same_mesh`, which this tool never writes. Replaced with `frames_header_problems` over the keys it does write.
> - Timing flags were already correct (`--schedule`, `--budget-bytes`, `--warmup`, `--repeats`, `--order-seed`, `--out`). `--repeats` is now cast to int.
> - Labels call flags match the tool. `--fovy` is accepted but unused in labels mode, so I kept it.
> - Schedule header matches `kScheduleHeader`.
> 
> **Wording**: "PROPOSED" and "not yet confirmed" are gone from scripts and the config comment. Gate sentence unchanged. Test updated to the DECLARED text, plus a new `TestToolFormats` class (text checks).
> 
> **Not done**
> - README still says "proposed" (lines 3, 5, 30). It is outside scripts/configs/tests, so I did not edit it.
> - No null or missing config value found; `order_seed` is 20261301, so nothing set to 20261405.
> - TODO left: inner-node bytes in `prefetch_core.node_bytes` (modelling choice, not a flag).
> 
> No tool feature is missing for the flow.
