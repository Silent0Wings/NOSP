# Plan: the occlusion mesh with live inference and an onion cache (idea 99)

**Plan Status:** DONE 2026-11-13: FAIL (owner round 50). Was PLANNED 2026-11-13. Implementation only (owner, 2026-11-13: "pure implementation", no build or run); queued after ideas 97 and 98. The gate in section 2 was declared by the owner in round 50. Backlog: `occlusion-live-onion-cache`. Folder: `playground/99_occlusion_live_onion_cache/`.

**Source:** the owner's question of 2026-11-13: "can we use the onion solution + buckets to reduce the overhead of the inference of the model? ... the camera moves freely and a model live occludes and strips the model before it reaches the GPU".

## 1. Why

Ideas 96 and 97 bake the network's answer for 96 fixed view balls (idea 79's bucket) offline: no inference at draw time, a pick of about 0.2 microseconds per view. That needs every view ball decided in advance, and a camera between balls gets the nearest ball's answer. This idea runs idea 79's trained network live, for a ball around the moving camera, and keeps the answers in an onion cache (idea 69's idea: reuse a stored answer for nearby views, compute otherwise), so inference runs only on a cache miss. The question: does the live, cached network kept mesh still draw a frame cheaper than the full mesh, with the CPU work of the misses (features, inference, index build, upload) counted?

## 2. Gate (declared by the owner in the goal of 2026-11-13, round 50, before any run)

Declared word for word by the owner (round 50); first written by the main session.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes with idea 95's trained networks (3 seeds), on 8 camera paths per mesh of 240 frames each (seed 20261299, frames inside idea 89's far shells and cap), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over frames of (CPU time of the frame's cache lookup, and on a miss its features, inference, index build and index upload + the GPU draw time of the frame's live network kept mesh) / the pooled sum of the full mesh's GPU draw time < 1, and the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (two separate uploads of the full mesh, the same statistic) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported only.

Reported, never gated: the hit rate; the mean CPU cost of a miss and of a hit; the live arm against idea 96's precomputed arm (pick + draw, idea 97's figure) and against the live exact back-face arm; the kept triangles; the holes of the live arm on the path frames (idea 79's measure, if wired).

## 3. Design (frozen interfaces for the workers)

### 3.1 The live ball and the network input

- For a camera at position `p`, the live ball is centre `p`, radius `r_live = live_radius_scale * |p - rig_centre| * sin(covering_angle)`, with `covering_angle` idea 79's topology covering radius (`topology.json` `covering_radius_rad`) and `live_radius_scale` = 1.0 (config). So the live ball has the size of idea 79's own entry balls at that distance.
- Features: idea 79's `bucket_core.features` for ONE ball (E = 1), column for column (FEATURE_DIM = 10, the order of `bucket_core.features`: margin, depth / unit, lateral / unit, dot(d, normal), cone, log1p(area / mean area), triangles / MAX_GROUP, log(dist / unit), radius / dist, d.y), float32, computed in C++ in `x99_features.cpp`. `unit_radius` is idea 79's prepare `unit_radius`.
- Inference: the seed's ONNX model (`visibility_seed<S>.onnx`, input "features" (batch, 10), output "visible_prob" (batch,)) over the G groups, through onnxruntime (already linked by nosp_core), one session per seed created at start (RAII), pre-allocated tensors.
- Removal: the same rule idea 79's train stage uses to turn probabilities into its group mask (the threshold `tau` of the seed, from idea 95's train record), then idea 79's `MarkBackfaceRemoval` for the live ball, `AddGroupRemoval`, `ApplyBallVeto`, exactly as `BuildPlan` in idea 92's tool does for a bucket entry. The worker reads the rule from `playground/79_view_culled_imposter_buckets/scripts/run_flow.py` (train stage) and `train_masks.py` and writes it down in the C++ comment.

### 3.2 The onion cache

- A cell is (shell, direction): `shell = floor(log(|p - rig| / unit_radius) / log(shell_ratio))`, `direction` = the nearest of `cache_directions` Fibonacci directions (idea 79's `FibonacciDirection`) to `unit(p - rig)`. Config: `shell_ratio` 1.25, `cache_directions` 256.
- A hit: the cell holds an answer computed for a camera within `reuse_angle` (config 0.5 x the cell's angular spacing) and the same shell: its index range is drawn as is. Otherwise a miss: compute (3.1), build the kept index list, upload it into a pre-allocated index buffer slot, store it in the cell (LRU over `cache_slots` = 512 slots; an evicted cell's slot is reused).
- Geometry: the full mesh's vertex buffer is uploaded ONCE (indexed, shared by every arm); each kept mesh is an index list into it (`glBufferSubData` into its slot), so a miss uploads indices only (4 bytes x 3 x kept triangles), not vertices.

### 3.3 The tool (`build-variants/x99/bin/nosp_x99_live_cache.exe`)

- A copy of idea 97's tool (`playground/97_occlusion_pick_cost/cpp/`), with idea 79's bucket sources compiled by path. CLI: idea 92's geometry arguments, `--path CSV` (frame, path id, x, y, z: camera positions; the camera looks at the rig centre with the poses' fovy), `--net-arm NAME=ONNX:TAU` per seed, `--arm NAME=backface_live`, cache settings, `--warmup W --repeats R --order-seed S`, `--out PREFIX`.
- Per frame and arm: CPU steady_clock around the frame's cache work (lookup, and on a miss features + inference + removal + index build + upload), GPU GL_TIME_ELAPSED around one draw of the arm's index range (repeated R times per frame in idea 80's order rule, the median kept). The full arms (full, full_b) draw the whole index list, with no cache work.
- Output `PREFIX_frames.csv`: frame, path, arm, hit (0/1), kept_triangles, cpu_ns, gpu_ns_median, gpu_ns_min; the header as idea 97's (renderer, power, seeds, cache settings).
- Zero allocation inside the frame loop (parallel_prompt invariant 1): scratch features, tensors, masks and index lists are reserved at start.
- `--self-check`: the feature port against a fixed small case (values written by hand in the test from `bucket_core.features` on a tiny ball and two groups; the worker computes them by reading the formula, the main session verifies later with Python), the cache cell function, LRU eviction, the order rule.

### 3.4 The flow (`scripts/run_flow.py`) and pure rules (`scripts/live_core.py`)

- `live_core.py`: the gate sentence (section 2, once confirmed), its GateSpec (per tier, like idea 97's), `split_camera_paths(rig, distances, cap_min_y, fovy, seed, paths=8, frames=240)` (rule 9: random draws only in split* functions) giving smooth paths (a random walk on the sphere and in distance, inside the far shells and the cap), and the composite sums.
- `run_flow.py`: loads idea 96's flow by path (as idea 97 does), stages `source` (pins of idea 96's and idea 95's runs: meshes, ONNX models, taus, topology), `tool`, `paths`, `live` (the tool per mesh), `score` (idea 93's pooled_core over paths instead of directions), `summary`.
- `configs/live_cache.json`: the settings above, pins (empty until the main session fills them).
- `tests/test_live_cache.py`: pure tests (gate, paths stay inside the shells and the cap, cell function, composite), no binary.

## 4. Work split (pure implementation; no worker builds, runs, tests or uses git)

| Worker | Files (only these) |
|---|---|
| A: features and cache (C++) | `cpp/src/x99_features.hpp`, `cpp/src/x99_features.cpp`, `cpp/src/x99_onion.hpp`, `cpp/src/x99_onion.cpp` |
| B: the tool (C++) | `cpp/src/nosp_x99_live_cache.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat`, `cpp/src/x99_gl.hpp`, `cpp/src/x99_gl.cpp` (B uses A's headers as specified in 3.1-3.2) |
| C: Python | `scripts/live_core.py`, `scripts/run_flow.py`, `configs/live_cache.json`, `tests/test_live_cache.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate, and only then runs.

## 5. Limits

- The live ball reuses networks trained on idea 79's bucket balls; a camera far from any trained ball is outside the training distribution (reported through the holes).
- One laptop GPU; the paths are synthetic.

## 6. Execution log

2026-11-13: audit (fable, read-only): no S0. S1 fixed: (1) one draw per GPU timer query, too short to time (ideas 87 and 92): each query now holds draws = 64 draws of the arm's range, divided back per draw; (2) a hit's CPU time included an idle glFinish: only a miss waits for its upload; (3) the tool's header lacked reuse_angle_scale and began with a bare word the reader drops: the cache settings are now plain key=value pairs. S2 fixed: (4) a hit is now the exactness condition (the camera inside the stored ball, same cell), not the reuse angle (the angle is only recorded); (5) the live ball uses idea 79's radius 2 d sin(c/2)(1 + margin). Noted, not changed: idea 79's ApplyBallVeto allocates once per miss inside the timed window (another idea's code); the expected result leans toward FAIL when misses are frequent (a miss is milliseconds against a draw of tens of microseconds).

2026-11-13 (main session, round 50): fixed before any run: the tool built clean after one fix (an unqualified GlFinish); the cache work is now timed to completion (a glFinish drains queued draws before the clock and another ends it); index slots per live arm are sized per mesh so all live arms' pools fit index_pool_gb 3.0 (512 slots up to 86k triangles, 296 at 211k, 142 at 440k); the feature port matches idea 79's bucket_core.features on a two-group case; pins filled (idea 95's state and 27 ONNX models); unit tests pass. Inherited rules that can drop meshes or stop the run: pin mismatches (StepFailed), no AC power, the renderer not the RTX 3080, under the free-disk limit, a tier with fewer than 3 meshes, a failed A/A, a seed without tau (idea 95's calibration), the VRAM bound (all INCOMPLETE): kept; none enforces holes (idea 89's demotion is not read here).

2026-11-13: implemented by three haiku workers (A: features and cache, B: the tool, C: the Python side); nothing built, run or tested. Open for the main session before any build: (1) reconcile the tool's CLI (worker B) with the flow's (worker C: --net-arm NAME=ONNX:TAU split on the last colon, the cache flags) and worker A's OnionCache constructor types (uint32 arguments); (2) GPU memory: worker B sizes each live arm's index pool as cache-slots x 3T x 4 bytes, about 600 MB per arm at 100k triangles and 3 GB at 500k, so cache_slots must shrink (or slots must hold kept-size ranges) to stay under the 6 GB limit; (3) upload CPU time is measured as submitted, not completed (a glFinish or fence may be needed); (4) the removal rule is confirmed as idea 79's mask_from_probs (probability below tau is removed); (5) holes on path frames are not wired.

2026-11-13: planned; workers started on implementation only (no build, no run).

2026-11-14: Re-time 2026-11-14 (owner, multiple choice: re-time the INVALID runs): the live stage re-run on a quiet machine, hardware record VALID: FAIL again, pooled (CPU + live net GPU) / full GPU 17.64 (CI upper 21.40) at T100k, 16.89 (20.66) at T250k, 17.45 (21.03) at T500k; pooled A/A 1.0000-1.0001, half-width 0.005-0.006 %. The VALID record replaces the INVALID one.
