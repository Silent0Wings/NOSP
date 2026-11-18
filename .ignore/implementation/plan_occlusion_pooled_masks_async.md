# Plan: pooled region masks now, the exact mask one frame later (idea 122)

**Plan Status:** REDESIGNED 2026-11-13 after the pre-run audit and its re-audit (owner round 51, items 5 and 6; coordinator's re-audit): the union rule is dropped, the baseline is exact back-face culling at the camera point, and the gate is REDESIGNED, tagged [ambigious] [need revision] for the owner. Not built, not run. Backlog: `occlusion-pooled-masks-async`. Folder: `playground/122_occlusion_pooled_masks_async/`.

**Source:** the owner, 2026-11-13: "pre-infer 100 times from random points, pool them on the CPU; when the GPU needs a mask it first uses the closest pooled mask, and while that frame is working the model infers the current actual mask"; "a new idea related to 99, in its own folder; 99 failed but we iterate over it".

## 1. Why

Idea 99 failed (a frame about 17x the full mesh's draw) because a cache miss stalled the frame for 5-28 ms: idea 79's per-group network, a per-triangle removal mask, an index rebuild and an upload (its read-only review, backlog `live-cache-auditor-fixes`). Here no frame ever waits: the frame draws a pooled mask at once, and the exact mask for the current camera is inferred alongside and used from the next frame.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])

> for every size tier of idea 95, on idea 96's 9 merged meshes, on 8 camera paths per mesh of 240 frames (idea 99's split_camera_paths, seed 20261299), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over frames of the frame time (the larger of the frame's CPU time on the render thread and its GPU draw time, each for one draw of the frame, the inference running on a second thread and never waited for) of the pooled-then-async arm (the pooled mask until its exact mask is ready, then the exact mask alone) / that of exact back-face culling at the camera point, per frame (idea 121's rule, drawn on the same paths and timed in the same rounds) < 1, and the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1; per tier, a pooled A/A control (the back-face arm drawn twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the renderer is not the RTX 3080, or the network decides nothing on any mesh and seed (its exact masks are the same on every frame of that mesh, or keep or drop every cell on every frame, or equal the pooled masks on every frame). Holes are not computed in this design.

No holes are reported: idea 96's state holds no ray-visible mask for these camera paths (checked: no visibility masks in its scripts).

Common rules (owner round 51, item 2): the worst of 3 seeds per mesh, a 95 % bootstrap CI over whole camera paths (10000
resamples, seed 20261109) resampled jointly across the tier's meshes, and a pooled A/A control on the baseline (the
back-face arm drawn twice: half-width at most 0.5 %, ratio within 0.25 % of 1) or INCOMPLETE. The sentence above is the
declared text; `scripts/pooled_core.py` holds the same sentence word for word (GATE) and its tag (DECLARED).

Why the baseline changed (coordinator's re-audit, S0-1): against the full mesh the gate passed by construction, since idea 99
measured the live network's GPU time at 0.40 to 0.55 of the full mesh's. The baseline is now exact back-face culling at the
camera point per frame (idea 121's backface_point rule with the ball veto), the owner's choice for ideas 121 and 123, read
here as the baseline for this idea too [ambigious] [need revision].

Network-must-decide guard, per mesh and seed, on the frames that draw an exact mask (mask id at least 0): INCOMPLETE when the
exact mask is the same on every such frame, equals the pooled mask on every such frame, keeps or drops every cell on every
such frame, or no exact mask was ever ready.

Mark, not a gate (idea 104's rule, main-session reading): a PASS is marked UNEARNED in any tier where the budget-matched
distance rule's pooled ratio to the baseline is at or below the gate's. The distance rule keeps the same number of removable
groups as the exact mask of the same frame, the ones nearest the camera by centroid.

Reported, never gated: the memory figure (the arm's resident bytes over the baseline's; the masked arms share the full element
buffer, so it holds by construction); the full mesh against the baseline; the pooled-only and exact-now arms; the share of
frames by source; the age of the exact mask (1 or 0 in practice: the worker finishes within one frame's rounds, so the age
says nothing about latency); the computation time of the exact masks; the per-frame mask id, differing cells and kept cells.
Holes are not computed in this design.

## 3. Design

- **One mesh on the GPU** (idea 121): triangles ordered by idea 79's group (cell), one contiguous index range per cell; a frame
  multi-draws the ranges of the cells marked 1, adjacent ranges merged.
- **The baseline (idea 121's backface_point, ported):** per frame, exact back-face culling at the camera position with the ball
  veto, untimed. The kept triangles' indices are written into a resident index buffer with glBufferSubData before the frame's
  rounds (the index buffer is resident, not reallocated), then drawn in one call. `backface_b` is a second buffer of the same
  content: the A/A control.
- **The pool, precomputed (one per network, seed):** 100 region centres drawn by a fixed seed (`split_pool_centres`, rule 9)
  inside the far shells and the cap, each with a region ball of idea 79's radius at its distance; for each, the cell mask is the
  union of idea 100's walk over 7 camera points spread in the ball (so the mask covers the region, conservatively). Stored on the
  CPU, about 1 KB each. The tool reads one pool per network: `--pool NAME=FILE` with the same NAME as its `--onnx-arm`.
- **The lookup (one rule, the same in `choose_pooled` and `PoolLookup`):** the nearest region whose ball holds the camera; if no
  ball does, the single nearest centre. No union of two regions.
- **Per frame, pooled_async (render thread), never waits:** before the first exact mask of the current path is ready, draw the
  pooled mask of the lookup region. Once the async thread has finished an exact mask, draw that exact mask alone; the latest one
  taken is held until a newer one is ready. An exact mask computed for another path is never used: a path change clears the hold
  (frame 0 of each path uses the pool). [ambigious] [need revision]: the hold rule is a reading of the owner's answer "the async
  exact mask replaces the pooled mask once ready (the pool is only the fallback)". Then hand the current camera to the async thread.
- **Async thread:** idea 100's camera network (5 features, ONNX in C++, bound tensors) plus its walk with its tau, for the frame's
  camera; its result is handed to the next frame through a single-slot handoff (latest wins). It runs during the rounds of every
  arm of the frame, so its CPU load is part of every arm's timing (noted in the summary).
- **Arms, in the tool's unit order:** `full` (reported), `backface` (the baseline), `backface_b` (A/A), then per seed
  `pooled_async_seedS` (gated), `pooled_only_seedS` (reported), `exact_now_seedS` (idea 121's exact mask computed
  synchronously, reported) and `distance_rule_seedS` (an ablation with no network, reported: the non-removable groups plus the
  removable groups nearest the camera by centroid, the same NUMBER of removable groups as exact_now_seedS keeps on that frame).
- **Timing:** CPU per frame is the render thread's decision (lookup or take, copy, ranges, hand-over; the network and the walk for
  exact_now; the ranking for the rule) plus the median submission of ONE draw; GPU is GL_TIME_ELAPSED per draw (64 draws per
  timer query, as idea 99). Frame time is the larger of the two, both for one draw. The back-face culling and the index upload
  are untimed, as idea 121's are. The async thread's busy time is reported.
- **Per-frame record (the guard's inputs, after the timed part):** the mask id (63-bit FNV-1a of the exact mask in use, -1 when
  the frame drew the pool), the cells where that mask differs from the frame's pooled mask, the cells drawn, the age, the
  computation time.
- **Memory (reported only):** `resident_bytes` is the GPU bytes an arm draws from: the shared element buffer for the masked arms,
  the vertex buffer plus its index buffer for the back-face arms. The pools, the centroids and the range tables are CPU bytes.
- **Tool and flow:** the tool's CLI and CSV columns are the flow's (`FRAME_COLUMNS` in `pooled_core.py`; the tests check the
  flags and the header). The flow loads idea 96's flow and idea 100's run by path (as idea 101).
- **Cost (estimate):** 15 timed units per frame (3 fixed, 4 per seed x 3 seeds). The audit's estimate of about 4.7 h scaled to 15
  units is about 5 h for 9 meshes on the RTX 3080 laptop; the untimed culling and uploads add well under a minute per mesh.
  GPU memory: the mesh's vertex buffer and three index buffers, about 20 MB at the largest mesh, far under 6 GB.

## 4. Work split

Haiku workers write the code; nothing is built, run or trained by them. The main session builds, audits, asks the owner to confirm the gate, then runs.

## 5. Execution log

2026-11-13: planned (owner request); supersedes the speculative backlog entry `occlusion-live-cache-rebuilt` for the async part.

2026-11-13: implemented by two haiku workers (C++ and Python); nothing built, run or tested. Reports verbatim:

> Worker B files are written in `playground/122_occlusion_pooled_masks_async/`. Nothing was built, run or tested; the gate sentence was checked against the plan with `cmp` (1137 characters, identical).
> 
> **Files:** `scripts/pooled_core.py`, `scripts/run_flow.py`, `configs/pooled_async.json`, `tests/test_pooled_async.py`, `run_all.bat`, `README.md` (status "PLANNED; gate proposed; not built, not run").
> 
> **Stages:** source, tool, tree, pool, paths, timing, score, summary. Arms: `full`, `full_b`, and per seed `pooled_async`, `pooled_only`, `exact_now`. The gate, DECLARED text and GateSpec (with the 1.10 memory criterion) are as briefed.
> 
> **Assumptions to check:**
> - The tool's CLI, arm and net tokens, and frame CSV columns are guesses, marked TODO(main session) until worker A's C++ exists.
> - `margin` is a clearance above the cap in the direction's y.
> - Region radius is covering radius times distance; `unit_radius` is only validated.
> - Each pool mask is the union of idea 100's walk over 7 points, so it is conservative.
> - Taus come from idea 100's train stage.
> - Degeneracy is judged on one mask id per frame.
> - Pins and `tool_sha256` are empty, so the run ends INCOMPLETE.
> - `doc/ideas/catalog.json` and the trackers are not touched.

> Worker A is done: the C++ for idea 122 is written under `playground/122_occlusion_pooled_masks_async/cpp/`. Nothing was built, compiled or run, and no git was touched.
> 
> **Files**
> - `cpp/src/nosp_x122_pooled_async.cpp` (main tool)
> - `cpp/src/x122_pool.hpp` and `x122_pool.cpp` (tree file, walk, region pool, merge, single-slot handoff)
> - `cpp/src/x122_net.hpp` and `x122_net.cpp` (ONNX runner, async worker thread)
> - `cpp/src/x122_gl.hpp` and `x122_gl.cpp` (copy of idea 121's GL helpers, renamed)
> - `cpp/CMakeLists.txt`, `cpp/build_tool.bat` (output `build-variants/x122`)
> 
> **CLI**
> `nosp_x122_pooled_async --path CSV --target x,y,z --rig x,y,z --fovy F --max-group N --tree FILE --removable FILE --pool FILE --pool-centres FILE --unit-radius X --onnx-arm NAME=ONNX:TAU [more --onnx-arm] --out PREFIX --warmup W --repeats R --draws N --order-seed S [--mesh OBJ] [--width --height] [--no-discrete] [--allow-battery]`. Also `--self-check`.
> 
> **Columns** (`PREFIX_frames.csv`)
> `frame,path,arm,source,cells_drawn,ranges,cpu_ns,gpu_ns_median,gpu_ns_min,async_age_frames,async_busy_ns`. Arms per NAME: `full`, `full_b`, `pooled_async_NAME`, `pooled_only_NAME`, `exact_now_NAME`. Source is `full`, `pooled`, `union` or `exact`.
> 
> **TODOs for the main session**
> - `PoolLookup` uses the single containing or nearest region, as the brief says. The plan may prefer the union of the two nearest.
> - Removable flags come from `--removable`, not from idea 79's group table. The flow must supply them.
> - Holes, shares and gate statistics are not computed here. The flow must derive them.
> - ONNX `Run` allocates inside ONNX Runtime. Note this in the audit.
> - The concurrency path is only self-checked single-threaded. The worker's request lock is held only briefly by the render thread.

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Idea 122 audit (read-only)**
> 
> **S0**
> 1. Union makes the live network pointless, and the guard then always fires. `nosp_x122_pooled_async.cpp:816` draws `pooled | exact`; the drawn set is a superset of `pooled_only`, so `pooled_async` can never beat `pooled_only` and the gate measures the precomputed pool alone. The plan's guard "remove no cell beyond the pooled masks" (`pooled_core.py:237`) is then true by construction → every run INCOMPLETE. Fix: when the exact mask is ready, draw it instead of the pool (pool only as fallback, as the owner's brief says), or define the guard on cells the exact mask *adds* and say so in the plan.
> 2. CPU/GPU units differ 64x. `nosp_x122_pooled_async.cpp:1104` divides GPU by `draws`; `:1098/1120` keeps the submission time of all 64 draws. `max(cpu, gpu)` is then always CPU → the verdict compares glMultiDraw submission cost, not draw time. Fix: `submitNs / a.draws`, or report both per frame.
> 3. Degeneracy guard has no data. The flow reads `mask_id`, `beyond_pool_cells`, `hole_cells`, `inference_ns`, `resident_bytes` (`pooled_core.py:82`, `run_flow.py:171`); the tool writes `cells_drawn,ranges,...,async_age_frames,async_busy_ns` and bytes only in the header (`:1175`). Fix: tool emits a FNV hash of `keep`, the count of `exact & ~pooled` (or `pooled & ~exact` after fix 1), and `resident_bytes`; holes need a ray-visible set the tool does not have (drop or compute in the flow from idea 96's masks).
> 
> **S1**
> 4. CLI mismatch, exit 2 at once. Flow passes `--pool NAME=PATH` per seed, `--net NAME=PATH:TAU`, `--arm ...` (`pooled_core.py:307-330`); tool takes one `--pool FILE`, `--onnx-arm NAME=PATH:TAU`, no `--net`/`--arm`, and requires `--rig` which the flow never sends (`:297`). Also one pool for all seeds while the flow writes one pool per seed. Fix: `--onnx-arm NAME=ONNX:POOL:TAU` (or `--pool NAME=FILE`), add `--rig`, delete `arm_tokens`/`net_tokens`.
> 5. Does not compile: `nosp::x122::RaylibWindow`/`OffscreenTarget` (`:944,949`) are in the file's anonymous namespace, not `nosp::x122`.
> 6. Header check: `header_problems` requires `adjacent_same_mesh`, present, fine; but `check_frames` requires `resident_bytes > 0` per row, absent (see 3).
> 
> **S2**
> 7. Lookup rule differs: Python `choose_pooled` unions the two nearest when outside every ball (`pooled_core.py:188`, summary text `run_flow.py:576`); C++ uses the single nearest (`x122_pool.cpp:198`). Pick one; the plan says nearest.
> 8. Age is always 1: `Decide` posts once per frame and 25 rounds × 11 units pass before the next take, so "never waits" is never stressed and `async_busy_ns` overlaps the full arm's timed submission on a 1-thread ONNX. Report it; do not call it a latency result.
> 9. Plan 3 says "gate: median...worst of 3 seeds" but quick `expected_units=1` with `min_units=3` in GateSpec; fine only if `evaluate(expected=)` overrides, as other ideas.
> 
> **S3**
> 10. Tests pin stale state: `test_nothing_is_pinned_yet`, `test_readme_status` (`tests:240,286`) fail once pinned/built.
> 11. `--target` and `--rig` are both the rig centre; document or drop `--rig`.
> 12. ONNX `Run` allocates (noted by worker); exact_now's `cpu_ns` includes it, which is the intended cost.
> 
> **Checked, no issue:** cost ≈ 2x idea 99 (11 vs 6 units): ~4 h total for 9 meshes; GPU memory ~2x the welded mesh (<50 MB); baseline is the full mesh, fair; no held-out view is used (pool centres and paths are fresh seeds, networks and taus from idea 100's train split); order rule carries `previous` across frames; glFinish per round, no allocation in the loop; gate string matches the plan; stage list complete; resume fingerprint includes pin digests; quick mode uses its own seed list; tree layout matches `query_core.tree_bytes` (4 + 36 N).
> 
> NEEDS REDESIGN (the union rule makes the gated arm a superset of pooled_only, so the "async exact mask" cannot affect the verdict and its guard always blocks; fix 1 is a design decision the owner must take before fixes 2-6 are worth making).

2026-11-13: fixes after the pre-run audit (worker)

- Owner answer (round 51, item 5): the union rule is dropped. The exact mask replaces the pooled mask once it is ready; the pool is only the fallback. Gate rewritten (REDESIGNED, [ambigious] [need revision]); the guard now runs per mesh and seed on the frames that draw an exact mask.
- Audit 2 (CPU and GPU in the same unit): the CPU time is the decision plus the submission of one draw; the GPU time is per draw.
- Audit 3 (guard inputs): the tool writes the mask id (FNV-1a of the exact mask in use), the cells that differ from the frame's pooled mask, the cells drawn and the resident bytes. Holes are dropped: the tool has no ray-visible set, and the gate no longer mentions them.
- Audit 4 (CLI): the flow and the tool agree. One `--pool NAME=FILE` per network (one pool per seed), `--rig` added, `--onnx-arm NAME=ONNX:TAU` replaces `--net`, and the `--arm` tokens are gone (the tool makes the arms from the networks).
- Audit 5 (compile): `RaylibWindow` and `OffscreenTarget` are used unqualified (they live in the file's anonymous namespace).
- Audit 6 (header): the frame CSV carries `resident_bytes` on every row, and the flow checks it.
- Audit 7 (lookup): one rule everywhere, the nearest region whose ball holds the camera, else the single nearest centre; `choose_pooled` no longer returns two regions.
- Audit 8 (age): reported as a fact about this design, not a latency result (flow summary text and plan section 2).
- Audit 9: `evaluate(expected=)` already overrides min_units in the flow; no change.
- Audit 10 (tests): the stale "not pinned yet" and "PLANNED" tests are removed; the tests now check the flow's flags and the tool's CSV header against each other.
- Audit 11: `--target` and `--rig` are both the rig centre, documented in the tool and the flow.
- Audit 12: the ONNX Run allocation is noted in the tool's header (outside the file's control).
- Owner round 51 item 6: a reported distance-rule ablation (no network) is added per network; it is not gated.
- Cost estimate: 14 timed units, about 5 h full run; GPU memory under 50 MB for the mesh copies.
- Still open: the owner reads the gate ([ambigious] [need revision]); the distance rule's threshold and the exact-mask hold rule are assumptions to confirm; the tool is not built, pinned or run.

2026-11-13: re-audit fixes (worker, coordinator's re-audit, code only)

- S0-1 (gate passed by construction): the baseline is exact back-face culling at the camera point per frame (idea 121's rule, ported: untimed culling, indices written with glBufferSubData into a resident index buffer). The gate, the A/A control (backface_b / backface) and the per-tier statistic now use it. The full mesh is reported.
- S1-2 (budget): the distance rule keeps the same number of removable groups as the exact mask of the same frame, ranked by centroid (`DistanceBudgetKeep`, self-checked). `--centroids` is passed (the tree stage writes centroids.bin).
- S1-3 (unearned): a PASS is marked UNEARNED in any tier where the distance rule's ratio is at or below the gate's (`unearned()`, idea 104's rule); a mark, not a criterion.
- S2-4 (memory): the memory criterion is dropped from GATE_SPEC; the memory figure is reported only.
- S2-5 (path change): a mask computed for another path is never used (the tool compares the path of the mask's frame with the current frame), so frame 0 of each path draws the pool.
- S3-7: the summary and the tool's header note that the worker runs during every arm's rounds.
- Units: full, backface, backface_b, then per seed pooled_async, pooled_only, exact_now, distance_rule (15 timed units). The full_b unit is gone (the A/A control is on the baseline).
- Cost: about 5 h full run (audit 4.7 h scaled to 15 units); GPU memory about 20 MB at the largest mesh.
- Still open: the gate reading (baseline and hold rule) for the owner; the tool is not built, pinned or run.

2026-11-13: second re-audit fixes (worker, code only)

- S1 (link): `ParsePool`, `PoolBytes` and `PoolLookup` were defined nowhere after an earlier splice; they are restored in `x122_pool.cpp` (P = centre bytes / 16; masks P x G of 0 and 1; lookup = the nearest centre whose ball holds the camera, else the nearest centre), with a self-check.
- S2 (draw volume): the tool writes `triangles_drawn` (the triangle count `BuildRanges` computes) after `cells_drawn`; the flow reads it and the summary shows the draw volume per arm, relative to the full mesh.
- S2 (holes): not computed. Idea 96's state has no ray-visible masks for these paths.
- S2 (budget timing): the distance rule matches exact_now of the same frame f; the gated arm draws the exact mask of frame f-1 (age 1). Noted in the summary; the rule's budget is not moved.
- S3 (no-draw frames): a frame that draws nothing has cells_drawn 0 and GPU time 0 (valid). The flow checks the two counts agree, never divides by a zero GPU time, and counts no-draw frames per arm. A gated or baseline frame that draws nothing makes the verdict INCOMPLETE.
- README: the rule's threshold is the budget now; the generated card is stale until the docs generator runs (not edited).
- Tests: 57 pure tests pass; the new link check confirms each declared pool function has a definition. Nothing is compiled or run.

2026-11-14 (main session): built into build-variants/x122; three fixes inside the idea: (1) the self-check's PoolBytes expectation was 4 x 4 mask bytes, it is P x G = 4 (the parser was right); (2) the frames CSV wrote each row's source from the unit's last frame (frame 0 read 'exact' with mask id -1); a per-frame source is now stored; (3) `scripts/pooled_core.py` shadowed idea 93's `pooled_core` (idea 93's flow imported this idea's module, so `pooled_control` was missing): renamed to `pooled_async_core.py`. 49 pins filled, --self-check ok, 57 tests pass, rule-9 clean. Quick run (third, never a verdict): every stage ran, 1920 frames x 7 units in 8.6 s; INCOMPLETE on the quick A/A (1.0078, half-width 0.38 %); reported quick figures: (pooled + async) / back-face 9.83, distance rule / back-face 3.30, memory 0.60 (1160-triangle quick mesh: a warning, not a result). Full run next (about 5 h).

2026-11-14: BLOCKED 2026-11-14 (full run, 11585 s): the network-must-decide guard (score stage) ended the run INCOMPLETE: on T100k_1, idea 100's seed-1337 network gives the same exact mask on every frame, the degenerate network that also blocked ideas 103 and 121. The timing ran in full and is reported, never a verdict: pooled (pooled + async) / back-face 1.3419 (CI upper 1.3713) at T100k, 1.1841 (1.2127) at T250k, 1.1239 (1.1404) at T500k, i.e. 12-34 % slower than back-face; the budget-matched distance rule 1.92-2.25; memory 0.60 of the mesh; pooled A/A 0.9999-1.0001, half-width 0.005-0.006 %. Hardware record INVALID only on the end sample taken after the command exited (8.6 %, the desktop app's git); every in-run sample was under the limit. No fix inside the idea short of loosening the guard (round 51 item 9), so BLOCKED [ambigious] [need revision]. Note for a successor: run the guard before the timing (here it costs 3 h).

2026-11-16 (owner goal, owner_decisions items 56-57): now reads idea 136's networks (idea 100's networks with the usable-network rule; T100k_1 seed 1337 is train seed 1340); gate unchanged.
- 2026-11-17 (tools/runq/record_verdict.py): full run FAIL 0/3: median_ratio_vs_backface 1.6292 at T100k, 1.2885 at T250k, 1.1682 at T500k; ci_upper_vs_backface 1.7437 at T100k, 1.3851 at T250k, 1.2006 at T500k; pooled A/A ratio 0.9999-1.0002, half-width 2.86e-05-6.984e-05. Hardware record VALID. owner_decisions item 110.
