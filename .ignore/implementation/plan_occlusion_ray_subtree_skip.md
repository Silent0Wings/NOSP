# Plan: ray tracing that skips subtrees the camera's rays will miss (idea 103)

**Plan Status:** DONE 2026-11-13: BLOCKED (degenerate learned arm on T100k_1; skipping saves nothing). Was PLANNED 2026-11-13. Implementation only (owner, 2026-11-13: "no running, just coding"). The gate in section 2 was declared by the owner in round 50. Backlog: `occlusion-ray-subtree-skip`. Folder: `playground/103_occlusion_ray_subtree_skip/`.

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

2026-11-13 (main session, round 50): built clean (tinybvh's own C4701 warnings only); self-check passes. Fixed before any run: the flow re-labelled and retrained idea 100's network from scratch; it now reads idea 100's labels, networks and taus (round 50: ideas 101-105 reuse idea 100's); a group's keep probability is now the smallest on its path from the root (idea 100's walk drops a whole subtree), not its leaf's alone; the renderer check is dropped (CPU only; the gate names no renderer); pins filled (idea 96, 95 and 100 states, groups.csv, 63 idea 100 files); tests updated (45 pass). Inherited rules that can drop meshes or stop the run: pin mismatches, no AC power, the free-disk limit, a tier with fewer than 3 meshes, a failed A/A, a missing idea 100 network or label file; none enforces holes (changed hits are reported only).

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Audit: idea 103 (ray subtree skip)**
> 
> Wiring checked against idea 100's `run_flow.py` (labels/trained records, `_rel` to its root), `node_core.Tree/build_tree/camera_features`, `train_nodes.predict_keep`, idea 93 `pooled_core`, idea 87 `split_header` (multi-pair lines OK), idea 79 `mesh_args` / `MarkGroupRemoval` (overwrites every entry, so no accumulation across arms), tinybvh `EmitNode` (padded leaf slots repeat the last real prim, so `MarkBlock` is correct). No CLI/format mismatch found; cost is small (~6 single-thread BVH8 builds + ~125 passes of 4096 rays per view, well under 1 h for all 9 meshes); no GPU memory; no leakage (cap views only reach `predict_keep`).
> 
> **S0**
> - `scripts/run_flow.py:486-492` — degenerate-arm detection is text only. A network that drops most of the scene traces almost nothing, PASSes the gate, and the summary merely prints "fewer than half of the full arm's hits kept". Fix: in `score_stage` (after `per_mesh` is built, ~line 413) raise `Incomplete("BLOCKED: degenerate skip arm ...")` when any mesh has `min(hit_share_vs_full) < 0.9` (or `blocks_off` covering the root), the same way the A/A failure blocks. Holes stay reported only; this guards the arm, not the gate.
> 
> **S1**
> - `scripts/run_flow.py:367-369` — any single `walk_mismatches` ray (float-edge hit/miss between the scalar walk and tinybvh's SIMD `Intersect`, relative t tolerance 1e-4) is a `StepFailed` for the whole mesh. Over 108 x 4096 rays per mesh on merged meshes with shared edges this is a plausible run killer. Fix: treat `walk_mismatches / (views*rays) > 1e-4` as the failure, record the count otherwise.
> 
> **S2**
> - `cpp/src/nosp_x103_ray_skip.cpp:599-600` — order rule: each round is an independent shuffle, so the last arm of round r can be first in round r+1 (idea 80's "no arm twice in a row" is not enforced; the comment on line 22 argues a different property). Fix: reshuffle while `order[0] == previousLast`.
> - `cpp/src/nosp_x103_ray_skip.cpp:604` — all arms write `tOut`/`timedPrim` shared buffers; fine for fairness, but `sink` only sums visits; keep as is, note it.
> - `configs/ray_skip.json:9,11-23,38` — `tool100`, `tool100_sha256` (empty), `label_rays`, `hidden`, `learning_rate`, `max_steps`, `patience`, `val_fraction`, `threads`, `hole_budget`, `renderer_required` are unused by the flow; `max_steps` still enters `PARAMS` (`run_flow.py:521,524`) and the resume fingerprint. Remove them, or the `_comment` must say they are inert.
> 
> **S3 (stale text; the tests do not assert it, so nothing fails)**
> - `README.md:37,48,62-66` — "PLANNED ... gate proposed, not confirmed", "Idea 103 trains its own network per seed", "`--width`/`--height`": all false now (network read from idea 100, flags are `--rays`).
> - `run_all.bat:7-9` — "gate proposed", "idea 100's tool (pinned, for the labels)": the flow never runs idea 100's tool.
> - `scripts/run_flow.py:5` — "N = 512 rounds per arm" (it is 20).
> - `configs/ray_skip.json:2` — "_comment" still says "nothing is built or run", "TODO(main session): confirm them" though pins are filled and quick runs happened.
> - `cpp/src/nosp_x103_ray_skip.cpp:22` — comment misdescribes the order rule (see S2).
> - `playground/79_view_culled_imposter_buckets/cpp/src/x79_contract.hpp:121` — doc says "any other entry is left unchanged"; the code in `x79_removal.cpp:84` overwrites. Not idea 103's file, but it is what the tool relies on.
> 
> Gate text in `ray_core.py:37-44` matches plan section 2 verbatim; `GateSpec` consistent; stages complete; quick mode uses `quick_seeds`; no stubs, no TODO(main session) left in code; no Windows macro collisions (tinybvh isolated in one TU).
> 
> READY AFTER FIXES

2026-11-13 (main session, round 51 answers): pre-run audit fixes. S0: the score stage now ends INCOMPLETE ("BLOCKED: degenerate skip arm") when a skip arm removes nothing on a mesh and seed, or keeps fewer than 90 % of the full arm's hits (owner, round 51 item 6). S1: walk_mismatches tolerated up to 1e-4 of the traced rays (float-edge disagreements on shared edges), a missing count is a failure. S2: the timed rounds reshuffle when the first arm would repeat the previous round's last (idea 80's rule across rounds). Rebuilt into build-variants/x103, re-pinned, self-check ok, 45 tests pass. Quick re-run: INCOMPLETE as intended (1 unit); the skip arm removed 8.5 % of the triangles and kept 100 % of the hits, so the guard passes; A/A half-width 1.9 % with 20 code workers running (quick only, never a verdict). Inherited rules that can drop meshes or stop the run: pin mismatches, no AC power, a tier with fewer than 3 meshes, a failed A/A, a missing idea 100 label or network, the walk-parity check, the new degenerate guard; none enforces holes.

2026-11-13, full run: **BLOCKED**. Full run 2026-11-13 INCOMPLETE, recorded BLOCKED (hardware record VALID): the network-must-decide guard fired: on T100k_1 idea 100's seed-1337 network removes nothing (the network idea 100 recorded as keeping every group). No re-run: the networks are idea 100's, so no fix inside this idea can change them. Diagnostic from the same traces (not a verdict): the skip arms removed 25-45 % of the triangles on the other 26 mesh-seeds and kept 100 % of the hits, but per mesh and seed the skip / full trace time was 0.99-1.03 (worst seed per mesh 0.998-1.031): the skipped subtrees are ones the closest-hit walk never entered, so skipping them saves nothing. Per-mesh A/A 0.995-1.015 (T250k_1 1.0149).

2026-11-16 (owner goal, owner_decisions items 56-57): now reads idea 136's networks (idea 100's networks with the usable-network rule; T100k_1 seed 1337 is train seed 1340); gate unchanged.
