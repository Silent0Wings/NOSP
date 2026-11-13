# Plan: gameplay raycasts that reuse idea 103's subtree skip (idea 115)

**Plan Status:** PLANNED 2026-11-13. Implementation only (owner, 2026-11-13: "no running, just coding"). The gate in section 2 is PROPOSED and must be confirmed by the owner before any run. Backlog: `gameplay-ray-skip` (speculative, not yet added). Folder: `playground/115_gameplay_ray_skip/`.

**Source:** the owner's line of 2026-11-13: "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X", and the ray-tracing ideas of the same request. The assistant's list of 2026-11-13 (`.ignore/ideas_spatial_x_picks_2026-11-13.md`, pick 10) proposed this idea: "Gameplay raycasts, reusing idea 103's subtree skip, cuts query ray cost". Idea 115 is that pick, implemented for the owner's review.

## 1. Why

Gameplay code asks many questions of the mesh each frame: line of sight from a camera or an actor to a target, a hitscan shot, a sound or AI visibility test. Each question is a ray walked through the same BVH as the render. Idea 103 showed that a network reading the camera position can disable the BVH subtrees a camera's primary rays never reach. Gameplay queries start from the same camera positions and aim at points on the mesh, so the same disabled subtrees may cut their walk too. This idea reuses idea 103's trained network and its per-node skip bit, unchanged, and asks whether the skip also cuts the cost of line-of-sight queries.

Unlike idea 103, the queries are not the render's primary rays: each query is a segment from the camera to a target (a fixed, seeded list of points on the mesh), stopped at 99 % of its length, and the answer is whether anything blocks it. A skipped subtree can hide a blocker, so a wrong answer is possible; the answer changes are reported as holes, never gated.

## 2. Gate (PROPOSED; the owner confirms or changes it by multiple choice before any run)

Proposed by the main session on 2026-11-13 in the style of the reference gates; not yet declared by the owner. No run may use it until the owner confirms it.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled single-thread time of 512 gameplay line-of-sight queries per view (a segment from the view's camera to each of 512 seeded targets on the mesh, stopped at 99 % of its length, closest hit through idea 103's BVH8_CPU walk) with idea 103's network's disabled nodes skipped / the same walk with no node skipped (the usual closest-hit BVH walk over the full mesh) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (two copies of the tree, each walked with no node skipped) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes. Line-of-sight answers that change (blocked becomes clear or the reverse) are reported only.

Reported, never gated: nodes visited per query pass, the answer changes (holes) per tier, the answer changes per mesh.

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their poses, read through idea 96's and idea 95's recorded outputs by idea 103's flow (`playground/103_occlusion_ray_subtree_skip/scripts/run_flow.py`, loaded by path, function `source_stage`); idea 103's per-mesh tree and per-seed group keep probabilities and taus (its `tree` and `train` stages, read from its finished run, pinned, never retrained here); idea 79's groups (its topology, groups and removal sources, compiled by path); idea 103's `x103_tinybvh.cpp` (tinybvh's BVH8_CPU, compiled by path, `nosp::x103::WideTree`); idea 93's pooled_core for the per-tier pooled median and joint CI (`P.pooled_median_ci`, `P.pooled_control`, `P.direction_sums`); idea 56's bootstrap draws (K) and idea 73's CI constants (BAR), reached through idea 96's flow as idea 97 does; idea 103's `ray_core.py` for the trace rows (`read_trace_rows`, `trace_problems`, `trace_series`, `hole_share`), loaded by path; the laptop on AC power (idea 92's power check).

- **Targets (new, seeded, `split_targets`):** the leaf centroids of idea 79's groups (idea 103's `read_groups`), 512 of them chosen without replacement by a generator seeded with 20261115 (config). The targets are the query points; no mesh data is invented. Repo rule 9: the draw happens only in `split_targets`.
- **Segments:** query k of view v is the segment from the view's camera position to target k, stored as a `PrimaryRay` whose origin is the camera and whose direction is (target - camera) x 0.99. A hit with t < 1 blocks the segment. The 0.99 keeps the target's own surface from blocking.
- **Gate arms:** `full`, `full_b` (two separate WideTrees over the full mesh: the A/A pair) and `gameplay_seedS` for each seed S (idea 103's trained network, its tau for seed S, as idea 103's group keep probabilities).
- **Skip rule (frozen, idea 103's rule):** a group is removed when its keep probability is below tau; the removed groups are marked per triangle by idea 79's `MarkGroupRemoval`; idea 103's `WideTree::MarkDisabled` derives the per-block skip bytes. The full arms pass an all-zero byte array.
- **Tool `nosp_x115_gameplay_ray_skip`** (C++, `cpp/src/nosp_x115_gameplay_ray_skip.cpp`): arguments `--mesh OBJ` (required), `--max-group N`, `--poses CSV`, `--view-rows FILE`, `--targets CSV` (x,y,z per line), `--probs NAME=PATH` (repeatable; float32 views x G, row-major, row k for view row k), `--tau NAME=X` (one per `--probs`), `--out PREFIX`, `--warmup W`, `--repeats R`, `--order-seed S`, `--allow-battery`, `--self-check`. Per view: all arms in a round, in idea 80's order (no arm timed twice in a row, across rounds too); each arm's pass is timed with `steady_clock` around `WideTree::Pass` over the view's 512 segments; warmup and repeats as idea 97's tool.
- **Output** `PREFIX_trace.csv`: the columns of idea 103's trace (`view,arm,rays,nodes_visited,ns_median,ns_min,changed_hits`), with `#` header lines. `ns_*` is per pass (all 512 segments once). `changed_hits` counts the segments whose blocked answer differs from the `full` arm's on the same view (the holes).
- **Flow** (`scripts/run_flow.py`): stages `source` (idea 103's source stage by path), `tool` (pin, `--self-check`), `targets` (split_targets per mesh, written as CSV), `timing` (the tool on the cap views, arms as above; header and rows checked by idea 103's `trace_problems`), `score` (per tier: the pooled A/A control of `full_b` / `full`, the pooled worst-seed median of `gameplay_seed*` / `full` with its joint CI; nodes and holes reported), `summary` (the gate, GateSpec decide, `gate_summary.md`). Config `configs/gameplay_ray_skip.json` with empty pins and an empty `tool_sha256`. Pure tests only in `tests/`.
- **Baseline (named):** the usual closest-hit BVH walk over the full mesh with no node skipped, the same code path as the learned arm (the all-zero skip bytes). It is the fair baseline for this idea because only the skip differs.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/115_gameplay_ray_skip/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x115_gameplay_ray_skip.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/gameplay_ray_skip_core.py`, `scripts/run_flow.py`, `configs/gameplay_ray_skip.json`, `tests/test_gameplay_ray_skip.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Limits

- The baseline is the closest-hit walk. A line-of-sight query needs only one blocker, so an any-hit walk with early exit is the usual engine technique for it; that baseline is faster and would shrink the gain. TODO(main session): the owner decides between the closest-hit baseline (this plan) and an any-hit baseline before the gate is confirmed. The any-hit walk is not in idea 103's tool.
- The skip is idea 103's network trained on render primary rays from the camera. Gameplay segments from the same camera may hit different groups, so the skip can hide a blocker: the answer changes are reported, not gated, and a real game would need a correctness bound before use.
- Targets are seeded points on the mesh, not real gameplay positions. Timing is single-thread CPU on the laptop; no GPU is used, so the renderer check of idea 92 does not apply.
- The network sees only the camera position, so a moving target or a changed mesh needs new training (idea 103's stages).

## 6. Execution log

2026-11-13: planned and implemented (C++ tool, Python flow and core, tests, README) on the owner's implementation-only instruction; nothing built, run, trained or tested. The main session fixes every TODO(main session) before any build.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Files written (nothing built or run):
> 
> - `C:/Users/Gica/Github_Clones/NOSP-/.ignore/implementation/plan_gameplay_ray_skip.md`
> - `C:/Users/Gica/Github_Clones/NOSP-/playground/115_gameplay_ray_skip/` with `cpp/src/nosp_x115_gameplay_ray_skip.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat`, `scripts/gameplay_ray_skip_core.py`, `scripts/run_flow.py`, `configs/gameplay_ray_skip.json`, `tests/test_gameplay_ray_skip.py`, `run_all.bat`, `README.md`
> 
> Gate (PROPOSED): per tier, worst of 3 seeds, pooled median of idea 103's skip walk over the full closest-hit walk < 1, with 95 % CI upper < 1; A/A half-width ≤ 0.5 %; holes reported only.
> 
> TODO(main session):
> - Choose the baseline: closest-hit (as written) or any-hit, the usual line-of-sight technique.
> - Confirm idea 103's run root and its `tree`/`train` state layout, which the flow reads.
> - Confirm idea 96's `mesh_args` carries `--mesh`.
> - Confirm seeds 20261115 (targets) and 20261315 (order), plus warmup and repeats.
> - Fill the pins and `tool_sha256`, and check the tinybvh LNK2005 risk.
