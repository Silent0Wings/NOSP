# Plan: ray tracing that skips subtrees the camera's rays will miss (idea 103)

**Plan Status:** PLANNED 2026-11-13. Implementation only (owner, 2026-11-13: "no running, just coding"). The gate in section 2 was declared by the owner in round 50. Backlog: `occlusion-ray-subtree-skip`. Folder: `playground/103_occlusion_ray_subtree_skip/`.

**Source:** the owner's request of 2026-11-13: ideas that use spatial-partition data plus views from the camera to optimise X (occlusion queries, level of detail, ray tracing, draw order, streaming); "same flow, new sub agents, wire the new ideas, no running, just coding".

## 1. Why

A primary ray walks a fixed BVH from its root. From one camera region many subtrees are never hit. A network that reads the camera position disables those subtrees in the fixed tree (no rebuild, unlike idea 91, which rebuilt a tree over the kept triangles), so the walk skips them.

## 2. Gate (declared by the owner in the goal of 2026-11-13, round 50, before any run)

Declared word for word by the owner (round 50); first written by the main session.

> for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled single-thread time of tracing idea 79's 64 x 64 primary rays of the view through the full mesh's BVH8_CPU (tinybvh, as idea 86) with the network's disabled nodes skipped / the same walk with no node skipped < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (two copies of the tree) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes. Rays whose closest hit changes are reported only (holes).

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their poses through idea 96's flow, loaded by path as idea 97 does; idea 100's tree over idea 79's groups (`playground/100_occlusion_node_pruning/scripts/node_core.py`: `build_tree`, `node_labels`, `walk`, `camera_features`) and its per-pose ray-visibility labels (its tool's `--mode labels`); idea 93's pooled_core for the per-tier pooled median and joint CI; the RTX 3080 with idea 92's power, renderer and order-rule checks. Holes are reported only.

- Tree: tinybvh's BVH8_CPU over the full mesh, built once per mesh (as idea 86's `x86_tinybvh.cpp`, compiled by path). A BVH8 node is disabled when every triangle under it lies in an idea 79 group whose keep_prob (idea 100's network, per view, from the flow) is below idea 100's tau; the triangle-to-group-to-node map is computed once in the tool.
- Walk: worker A writes `x103_traverse.cpp`, a scalar closest-hit walk over tinybvh's BVH8_CPU node layout (read the node struct in external/tinybvh/tiny_bvh.h) that tests a per-node disabled bit before descending; the baseline uses the same walk with an all-zero mask, so both arms share one code path.
- Tool `nosp_x103_ray_skip`: per view, rays from idea 79's ray grid (the pose camera, 64 x 64); arms `full`, `full_b`, `skip_seedS`; group probabilities per view as (views, G) float32 files (`--probs NAME=PATH`) and taus (`--tau NAME=X`); idea 80's order rule, warmup and repeats; output `PREFIX_trace.csv`: view, arm, rays, nodes_visited, ns_median, ns_min, changed_hits.
- Flow (`scripts/run_flow.py`): stages `source` (pins), `tool` (pin, `--self-check`), the idea's data stages, `train` where a network is trained (seeds 1337, 2024, 7, idea 100's trainer style), the timing stage, `score` (per tier, idea 93's pooled_core), `summary` (GateSpec decide). Config `configs/ray_skip.json` with empty pins. Pure tests only in `tests/`.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/103_occlusion_ray_subtree_skip/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x103_ray_skip.cpp` (plus any `cpp/src/x103_*.hpp/.cpp` it needs), `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/ray_core.py`, `scripts/run_flow.py`, `configs/ray_skip.json`, `tests/test_ray_skip.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Execution log

2026-11-13: implemented by two haiku workers (C++ and Python); nothing built, run or tested. The main session fixes every TODO(main session) and assumption below before any build (round 50).

Worker report (verbatim):

> Worker A is done: the C++ tool for idea 103 is written. Nothing was built, compiled or run.
> 
> **Files** (all under `playground/103_occlusion_ray_subtree_skip/cpp/`):
> - `src/nosp_x103_ray_skip.cpp`
> - `src/x103_tinybvh.hpp` and `src/x103_tinybvh.cpp`. The walk is in the `.cpp` rather than a separate `x103_traverse.cpp`, because it reads tinybvh's node structs and only that translation unit includes `tiny_bvh.h`.
> - `CMakeLists.txt`, `build_tool.bat`
> 
> **CLI flags:** `--self-check`; `--mesh OBJ` (required, no bunny default); `--max-group N`; `--poses CSV`; `--view-rows FILE`; `--rays R` (16..128); `--fovy F`; `--warmup W`; `--repeats R2` (at least 1); `--order-seed S`; `--out PREFIX`; `--probs NAME=PATH` (repeatable, float32 views x G in [0,1]); `--tau NAME=X` (repeatable, one per `--probs`); `--allow-battery`.
> 
> **Output:** `PREFIX_trace.csv`, with `#` header lines. Columns: `view,arm,rays,nodes_visited,ns_median,ns_min,changed_hits`. Arms are `full`, `full_b`, then the `--probs` names. `ns_*` is per pass, meaning all rays of the view once.
> 
> **Exit codes:** 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power.
> 
> **Choices to confirm:**
> - No GPU, so no GL timer, renderer line or discrete-GPU exports.
> - Each arm has its own tree.
> - Only removable groups are removed, matching idea 79's `MarkGroupRemoval`.
> - Back-face culling is not applied, since the plan does not mention it.
> 
> **TODO(main session):**
> - Confirm the back-face question above.
> - Watch for LNK2005 against `nosp_core.lib`'s tinybvh, as idea 86 flagged.

2026-11-13: planned; workers started on implementation only (no build, no run, no training).

2026-11-13: CLI alignment by a haiku worker (flow side only; nothing built or run), report verbatim:

> Idea 103's flow now passes only flags the tool accepts. Nothing was built, run or tested, and the C++ tool, README and run_all.bat were not touched.
> 
> **Mismatches fixed**
> - `run_flow.py` timing stage: `G.tool_arguments` passed `--target`, `--shell-distances`, `--directions`, `--margin`, `--width`, `--height` and `--arm`. Replaced by `Q.timing_arguments` (in `ray_core.py`), which emits `--max-group`, `--poses`, `--view-rows`, `--rays 64` (was width/height), `--fovy`, `--warmup`, `--repeats`, `--order-seed`, `--out`, `--probs NAME=PATH`, `--tau NAME=X`, and `--allow-battery` only when the config allows it.
> - Header check: `G.header_problems` required `renderer`, `vendor` and `adjacent_same_mesh`, which the tool never writes. Replaced by `Q.tool_header_problems`, which checks the keys the tool does write.
> - Idea 100's labels call: all flags accepted, and `_visible.bin` / `_rows.txt` match its output.
> - "PROPOSED" / "not yet confirmed" removed from `ray_core.py`, `run_flow.py` and the config comment. Tests updated and new ones added, including a check that every flag the flow passes is in the tool's `kValueFlags`.
> 
> **Unresolved**
> - The tool writes no `renderer` line, so the RTX 3080 check always returns INCOMPLETE. This needs a tool change or an owner decision.
> - `README.md` and `run_all.bat` still say PROPOSED and `--width`/`--height`. They are outside the three folders I was allowed to edit.
> 
> **TODO**
> - `order_seed` is 20261303, not null, so I left it alone.
> - `run_flow.py` docstring still says "N = 512 rounds" (repeats is 20).
