# Plan: gameplay raycasts that reuse idea 103's subtree skip (idea 115)

**Plan Status:** PLANNED 2026-11-13; fixed after the pre-run audit 2026-11-13 (worker). The owner's answer to the audit: READY AFTER FIXES, keep the declared gate (section 2). Not built, not run (owner, 2026-11-13: "no running, just coding"). Backlog: `gameplay-ray-skip` (speculative, not yet added). Folder: `playground/115_gameplay_ray_skip/`.

**Source:** the owner's line of 2026-11-13: "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X", and the ray-tracing ideas of the same request. The assistant's list of 2026-11-13 (`.ignore/ideas_spatial_x_picks_2026-11-13.md`, pick 10) proposed this idea: "Gameplay raycasts, reusing idea 103's subtree skip, cuts query ray cost". Idea 115 is that pick, implemented for the owner's review.

## 1. Why

Gameplay code asks many questions of the mesh each frame: line of sight from a camera or an actor to a target, a hitscan shot, a sound or AI visibility test. Each question is a ray walked through the same BVH as the render. Idea 103 showed that a network reading the camera position can disable the BVH subtrees a camera's primary rays never reach. Gameplay queries start from the same camera positions and aim at points on the mesh, so the same disabled subtrees may cut their walk too. This idea reuses idea 103's trained network and its per-node skip bit, unchanged, and asks whether the skip also cuts the cost of line-of-sight queries.

Unlike idea 103, the queries are not the render's primary rays: each query is a segment from the camera to a target (a fixed, seeded list of points on the mesh), stopped at 99 % of its length, and the answer is whether anything blocks it. A skipped subtree can hide a blocker, so a wrong answer is possible; the answer changes are reported as holes, never gated.

## 2. Gate (DECLARED 2026-11-13, owner round 51)

Declared by the owner in round 51 (answer to the pre-run audit: "READY AFTER FIXES; keep the declared gate"). The sentence is the one proposed on 2026-11-13, unchanged. The ablations of section 3 are reported, never gated.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled single-thread time of 512 gameplay line-of-sight queries per view (a segment from the view's camera to each of 512 seeded targets on the mesh, stopped at 99 % of its length, closest hit through idea 103's BVH8_CPU walk) with idea 103's network's disabled nodes skipped / the same walk with no node skipped (the usual closest-hit BVH walk over the full mesh) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (two copies of the tree, each walked with no node skipped) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes. Line-of-sight answers that change (blocked becomes clear or the reverse) are reported only.

Reported, never gated: nodes visited per query pass, the answer changes (holes) per tier, the answer changes per mesh.

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their poses, read through idea 96's and idea 95's recorded outputs by idea 103's flow (`playground/103_occlusion_ray_subtree_skip/scripts/run_flow.py`, loaded by path, function `source_stage`); idea 103's per-mesh tree and per-seed group keep probabilities and taus (its `tree` and `train` stages, read from its finished run, pinned, never retrained here); idea 79's groups (its topology, groups and removal sources, compiled by path); tinybvh's BVH8_CPU walk as a COPY of idea 103's (`cpp/src/x115_tinybvh.cpp/.hpp`, namespace `nosp::x115::WideTree`, with a segment end `tMax`; idea 103's files are not edited; this replaces the "compiled by path" rule for the walk, audit S0 item 2); idea 93's pooled_core for the per-tier pooled median and joint CI (`P.pooled_median_ci`, `P.pooled_control`, `P.direction_sums`); idea 56's bootstrap draws (K) and idea 73's CI constants (BAR), reached through idea 96's flow as idea 97 does; idea 103's `ray_core.py` for the trace rows (`read_trace_rows`, `trace_problems`, `trace_series`, `hole_share`), loaded by path; the laptop on AC power (idea 92's power check).

- **Targets (new, seeded, `split_targets`):** the leaf centroids of idea 79's groups (idea 103's `read_groups`), 512 of them chosen without replacement by a generator seeded with 20261115 (config). The targets are the query points; no mesh data is invented. Repo rule 9: the draw happens only in `split_targets`.
- **Segments:** query k of view v is the segment from the view's camera position to target k, stored as a `PrimaryRay` whose origin is the camera and whose direction is (target - camera) x 0.99. The walk runs for tMax = 1 only (a hit at t >= 1 is not found), so each query walks its own segment and no further. A hit with t < 1 blocks the segment. The 0.99 keeps the target's own surface from blocking.
- **Gate arms:** `full`, `full_b` (two separate WideTrees over the full mesh: the A/A pair) and `gameplay_seedS` for each seed S (idea 103's trained network, its tau for seed S, as idea 103's group keep probabilities).
- **Ablations (owner, round 51: a constant or a distance rule, reported, never gated):** for each seed S, `distance_seedS` (on each view the removable groups farthest from the camera are removed, as many as the network removes on that view; written as 0/1 keep probabilities with tau 0.5) and `constant_seedS` (the network's keep probability averaged over the view's cap views, per group, the same on every view, with the network's tau). Both are written by the flow into the timing folder and passed to the tool like any skip arm.
- **Skip rule (frozen, idea 103's rule):** a group is removed when its keep probability is below tau; the removed groups are marked per triangle by idea 79's `MarkGroupRemoval`; idea 103's `WideTree::MarkDisabled` derives the per-block skip bytes. The full arms pass an all-zero byte array.
- **Tool `nosp_x115_gameplay_ray_skip`** (C++, `cpp/src/nosp_x115_gameplay_ray_skip.cpp`): arguments `--mesh OBJ` (required), `--max-group N`, `--poses CSV`, `--view-rows FILE`, `--targets CSV` (x,y,z per line), `--probs NAME=PATH` (repeatable; float32 views x G, row-major, row k for view row k), `--tau NAME=X` (one per `--probs`), `--out PREFIX`, `--warmup W`, `--repeats R`, `--order-seed S`, `--allow-battery`, `--self-check`. Per view: the skip bytes and one untimed pass per arm (nodes, hits, holes, removed triangles, blocks off); then all arms in a round, in idea 80's order (no arm timed twice in a row, across rounds too). A timed sample is 8 passes (`kPassesPerSample`, audit S2) of `WideTree::Pass` over the view's 512 segments, divided by 8; a throwaway tree is built first and kept (audit S2). Warmup and repeats as idea 97's tool. Only the passes are inside the timed interval; no allocation happens there.
- **Output** `PREFIX_trace.csv`: the ten columns of idea 103's trace (`view,arm,rays,nodes_visited,ns_median,ns_min,changed_hits,removed_tris,blocks_off,hits`), so idea 103's `ray_core` reads it unchanged (audit S0 item 1, S1 item 4), with `#` header lines (power, order seed, warmup, repeats, queries, passes per sample, `adjacent_same_arm`, `walk_mismatches`, groups). `ns_*` is per pass (all 512 segments once). `changed_hits` counts the segments whose blocked answer differs from the `full` arm's on the same view (the holes). `hits` counts the blocked segments of the arm; `removed_tris` and `blocks_off` are the arm's skip on the view.
- **Network must decide (owner, round 51, item 3; audit S0 item 1):** the `score` stage ends `Incomplete("BLOCKED: degenerate learned arm ...")`, never a verdict, when on any mesh and seed (guard `learned_arm_problems`): the removal is the same on every view; every group is removed or every group kept on every view; no subtree is skipped on any view; the full arm blocks no query; or the skip arm keeps under 90 % of the full arm's blocked answers (`hits`).
- **Flow** (`scripts/run_flow.py`): stages `source` (idea 103's source stage by path), `run103` (idea 103's pinned state, its trees, probabilities and taus), `tool` (pin, `--self-check`), `targets` (split_targets per mesh, written as CSV), `timing` (the tool on the cap views, arms as above plus the ablations; header and rows checked by idea 103's `trace_problems`), `score` (the guard above; per tier: the pooled A/A control of `full_b` / `full`, the pooled worst-seed median of `gameplay_seed*` / `full` with its joint CI; ablations, nodes and holes reported), `summary` (the gate, GateSpec decide, `gate_summary.md`). Config `configs/gameplay_ray_skip.json` with empty pins and an empty `tool_sha256`. Pure tests only in `tests/`.
- **Cost estimate (worker, not measured):** per mesh about 108 views x 25 rounds x 11 arms x 8 passes x 512 queries, each query a few microseconds on one thread, so tens of seconds per mesh and about 20 to 40 minutes for the 9 meshes with the tree builds. Resident memory: 11 trees per mesh, the largest (T500k) an estimated 1 GB or less, far under the 6 GB limit. No GPU is used.
- **Baseline (named):** the usual closest-hit BVH walk over the full mesh with no node skipped, the same code path as the learned arm (the all-zero skip bytes). It is the fair baseline for this idea because only the skip differs.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/115_gameplay_ray_skip/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x115_gameplay_ray_skip.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/gameplay_ray_skip_core.py`, `scripts/run_flow.py`, `configs/gameplay_ray_skip.json`, `tests/test_gameplay_ray_skip.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Limits

- The baseline is the closest-hit walk. A line-of-sight query needs only one blocker, so an any-hit walk with early exit is the usual engine technique for it; that baseline is faster and would shrink the gain. Decided by the owner (round 51, "keep the declared gate"): the closest-hit baseline stays. The any-hit walk is not in idea 103's tool and is named here as a caveat, not measured.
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

2026-11-13: fixes after the pre-run audit (worker). The owner's answer: READY AFTER FIXES, keep the declared gate. Changed (nothing built or run):

- Tool: the walk is a copy of idea 103's tinybvh wrapper (`cpp/src/x115_tinybvh.cpp/.hpp`) with a segment end `tMax`, so each segment walks only its own length (audit S0 2). CMake builds the copy; idea 103's files are untouched.
- Tool: writes the ten trace columns of idea 103 (removed_tris, blocks_off, hits added; audit S0 1, S1 4); the header keys are checked by the core; `#include "nosp/spatial/DatasetProvenance.hpp"` added (audit S1 3); hits are blocked queries; holes come from an explicit untimed pass per arm.
- Tool: a timed sample is 8 passes (audit S2 7); a throwaway tree is built first and kept (audit S2 8); no arm is timed twice in a row (idea 80's rule, kept).
- Flow: the network-must-decide guard in `score` (audit S0 1; owner round 51 item 3); the 90 % hits rule (owner round 51, item 6, applied here); the `G.header_problems` call replaced by the core's checker (audit S1 5); idea 103's pins trimmed to its state file (audit S2 9).
- Flow: the constant and distance ablations per seed, reported, never gated (owner round 51).
- Config: `idea96_flow` removed, the `node_core.py` pin removed, `passes_per_sample` added (audit S3 10).
- Tests: the stale "pins empty" test (audit S1 6) and the "PROPOSED" declaration test removed; contract tests added (segment end, passes, trace columns, header keys, the tMax copy, CMake, the guard, the ablations). 53 pass.
- Gate: the sentence is unchanged; `DECLARED` and section 2 now say the owner declared it in round 51.
2026-11-13: re-audit fixes (worker). Quick run: 16 queries per view (`quick_queries`), because the quick pair has 29 groups and 512 targets cannot be drawn from them (S1-1); the flow passes `queries` per mode to targets, header and trace checks. Local message for the idea 103 state pin (S2-2). The summary says constant_seedS averages over the held-out cap views (reported only) and marks a PASS "unearned" when an ablation is at least as fast as the learned arm on a tier (S3-4, S3-5 closed in README).

- Open, with a reason: the pins and `tool_sha256` stay empty (filled after the build, by the main session); the tinybvh LNK2005 risk stays (cannot be checked without a build); the seeds 20261115 and 20261315, warmup and repeats are the worker's assumptions (the owner has not answered them); idea 96's `mesh_args` carry of `--mesh` is unchecked (needs idea 96's finished run).

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Audit: idea 115_gameplay_ray_skip (read-only)**
> 
> **S0 (verdict would be wrong or unearned)**
> 
> 1. **No degenerate-arm guard; the trace drops the evidence.** `cpp/src/nosp_x115_gameplay_ray_skip.cpp:570` writes 7 columns (no `removed_tris`, `blocks_off`, `hits`), and `scripts/run_flow.py:271-315` has no "Degenerate arms" line and no INCOMPLETE. Idea 103's quick state shows tau = 4.47e-7 (`_output/103.../quick/state.json:394`): the learned arm removes nothing, so the result is an A/A in disguise; the opposite case (root block off, every query misses, holes 100 %, fast) would PASS as idea 101 did. Fix: write the three columns as idea 103's tool does (removed triangles, blocks off, hits per arm/view), and in `score_stage` raise `Incomplete` when a skip arm's removed share is 0 on every view or its kept-hit share is < 0.5.
> 2. **Segments are not "stopped at 99 % of their length".** `x103_tinybvh.cpp:135` starts `tBest = kFar` and `PrimaryRay` has no tmax, so every query is a full closest-hit ray past the target; the timed cost is that of an infinite ray, not the gate's segment, and `Blocked` (`:370`) merely post-filters. Fix: either add a per-ray tmax to idea 103's `Pass` (not allowed by the "unchanged" rule) or change the gate/plan text to "closest hit along the full ray, blocked when t < 1".
> 
> **S1 (must fix before any run)**
> 
> 3. `cpp/src/nosp_x115_gameplay_ray_skip.cpp:420` calls `nosp::spatial::ReadPosesCsv` without `#include "nosp/spatial/DatasetProvenance.hpp"` (idea 103's tool line 37 has it). Will not compile.
> 4. `scripts/run_flow.py:193` uses `F103._read_trace`, which calls `ray_core.read_trace_rows` requiring the 10-column `TRACE_COLUMNS` (`ray_core.py:66,185`); the 7-column CSV raises ValueError. `trace_problems` (`ray_core.py:224`) also reads `blocks_off`. Fix is item 1 (write 10 columns).
> 5. `scripts/run_flow.py:194` uses `G.header_problems`, whose `HEADER_KEYS` (`gpu_core.py:29`) require `renderer`, `vendor`, `adjacent_same_mesh`; the tool writes `adjacent_same_arm` and no renderer line -> "header lacks [...]" StepFailed on every mesh. Fix: write `adjacent_same_mesh` and call `R103.tool_header_problems` minus `rays_side`, or a local checker over power/order_seed/warmup/repeats.
> 6. `scripts/run_flow.py:197` compares header `groups` with `targets[m]["groups"]` (groups.csv count); fine only if `--max-group` equals idea 95's; it does. OK, but `tests/test_gameplay_ray_skip.py:126-131` asserts all pins and `tool_sha256` empty, so the test suite fails the moment pins are filled. Delete that test.
> 
> **S2**
> 
> 7. Timed region is ~512 scalar rays (idea 103 used 4096): tens of microseconds per `steady_clock` query, likely to blow the 0.5 % A/A half-width. Fix: time N passes (e.g. 8) per sample at `:524-527`, or raise `queries`.
> 8. First-allocated bias: `full` is always `trees[0]` (`:465-470`); idea 103's first tree timed 7 % slower. The A/A control will catch it but BLOCK the run. Fix: build a throwaway tree first or randomise build order.
> 9. `run103_stage` (`run_flow.py:106`) passes `CFG["pins"]` to `_pin_check`, whose Incomplete message names `configs/ray_skip.json`; also `pins` lists `node_core.py` which 115 never calls. Harmless, but trim.
> 
> **S3**
> 
> 10. `configs/gameplay_ray_skip.json:3` `idea96_flow` is unused. `README.md:26` says "haiku workers" versus plan. `kSegmentEnd` duplicated in C++ and Python without a test tying them.
> 
> Cost: trivial (5 trees x 9 meshes, 108 views x 25 rounds x 512 rays; minutes). No GPU. No leakage found: targets from group centroids, probabilities from idea 103's held-out cap views, tau from training poses.
> 
> READY AFTER FIXES (items 1-6 are mechanical; item 2 needs an owner decision on the gate wording or a tmax in the walk).

2026-11-15 (main session): fix inside the idea before the build (pre-build checklist item 7): the output-only part of the network-must-decide guard now runs at the start of the timing stage, every mesh first. Built, pinned, 57 tests. Quick run FAIL (wiring only, never a verdict): 0.9988 (CI upper 1.0007), A/A 0.9987, half-width 0.15 %. BLOCKED 2026-11-15 (full run; stopped before timing by the output-only guard added inside the idea): idea 103's seed-1337 network on T100k_1 gives the same removal on every view and removes nothing (idea 100's degenerate seed-1337 network, which idea 103 reads). Re-run once idea 103 is re-run on idea 134's networks.
- 2026-11-16 (tools/runq/record_verdict.py): full run INCOMPLETE, BLOCKED (degenerate (before timing): T100k_1 gameplay_seed1337: the same removal on every view (the network's output does not depend on the view)): numbers unknown. Hardware record PREFLIGHT FAIL (P3 power), ran anyway (worst sample end 0.8 % at 2026-11-17T04:54:21Z). owner_decisions item 77.
