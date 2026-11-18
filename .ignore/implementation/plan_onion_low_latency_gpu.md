# Plan: idea 158, onion low-latency inference on the GPU

Status: BUILT on 2026-11-18 (build wave, finished by a second worker). Not run. Gate PROPOSED: the owner confirms it before any run; the timed stage is blocked on a triangle-to-group map (section 4).
Folder: `playground/158_onion_low_latency_gpu/`. Tool: `build-variants/x158/`. Todo: `onion-low-latency-inference` and
`live-cache-anchored-onion-variant` (one build serves both). Read and copy only: winner 125
(`winning_ideas/125_occlusion_live_cache_rebuilt/`, never edited) and idea 145. Base: idea 131 (`playground/131_onion_anchor_gating/`).

## 1. What it is

One build, five arms, on one scene per run (a mesh tier, one camera path, one seed):

| Arm | Rule | Network | Draw |
|---|---|---|---|
| `whole` | the whole mesh, hardware back-face culling | none | `glDrawElements` of all triangles |
| `fixed` | one pooled mask from the training labels (the bar to beat) | none per frame (compacted once at setup) | indirect draw of the precompacted list |
| `every` | network on every frame | every frame, GPU | compaction of the kept groups, indirect draw |
| `live` | winner 125's ball cache, same rule (hit = camera inside a stored ball, LRU, miss runs the network and serves its answer in the same frame), re-implemented on the GPU | on misses | compaction, indirect draw |
| `onion` (pf0 / pf1) | idea 131's anchors and envelopes (pre-measured from training poses), with the entry and miss rules below; prefetch off (pf0) or on (pf1) | on misses and on fills | compaction, indirect draw |

The network is the host of winner 125 / idea 136 (5 camera features, tree decode with idea 100's tau). The 5 features
(unit direction of camera minus rig, log of distance over unit radius, 1) are computed IN the compute shader from the pose,
so no feature upload is needed per frame.

### 1.1 Onion rule (158)

- Store: per anchor (shells x 32 directions, as 131) an envelope (r*, beta* per 16-bin azimuth, pre-measured on probe rays),
  and a stored answer (the drawn mask at the anchor) with a fill flag. The flow pre-measures the answers of a fraction of the
  anchors at build time, from the TRAINING poses (rule of section 3, brief point 4); the others start empty.
- Frame: lookup of the anchor of the pose (131's `LocateFast`), envelope test (131's `ServesFast`), then
  - kind 0 (hit): the anchor's answer is served (no network);
  - kind 1 (anchor empty): the frame draws the LAST SERVED mask; the network runs at the ANCHOR position on the GPU and
    fills the anchor's row (so a later visit hits);
  - kind 2 (outside the envelope, or no anchor): the frame draws the LAST SERVED mask; the network runs at the POSE into one
    of two fill rows; that row becomes the last served mask at the end of the frame, so the NEXT frame draws it (one-frame
    latency). A miss never waits for the network: no read-back, no CPU step.
- Fallback before any answer: the flow's pooled (fixed) mask.
- Prefetch (pf1): the pose is extrapolated along its last motion (pose + k frames x the last step, k = `prefetch_ahead`);
  if the predicted pose's anchor is empty, the network fills that anchor's row now, so it is ready when the camera arrives.
- Reported: hit share, kind shares, and the hit rate WITH and WITHOUT prefetch on the same path.

### 1.2 Live (winner 125's rule on the GPU)

Ball radius = scale x 2 x distance to rig x sin(covering / 2) x (1 + margin) (idea 99's rule, as 125). Hit = closed ball
test. The hint slot (last hit) is tested first; otherwise the first used slot that holds the point; a miss takes the first
unused slot or the LRU slot, runs the network into it and serves it in the same frame.

### 1.3 Draw and compaction (all compute arms)

Per frame, after the network passes: a compaction pass copies the triangles of every group whose served mask bit is set into a
per-arm index buffer (one atomic counter in the state buffer), a one-thread pass writes `DrawElementsIndirectCommand`
(count = kept indices, reset of the counter), then `glDrawElementsIndirect` with back-face culling on. The fixed arm pays the
compaction once at setup. The whole mesh pays no compaction.

### 1.4 Timing

Every arm: one window per frame (wall clock from `QueryPerformance`-style `steady_clock` around the issued commands and
`glFinish`), GPU time by `GL_TIME_ELAPSED`. Arms interleaved per round by a seeded order. Warm-up frames untimed. Nothing is
read back in a timed window. Verification (untimed, after the timed rounds): state and served mask read per frame; each arm's
served mask compared with the flow's every-frame answers (`--ref`), counted and reported (holes and wrong cells are reported,
never a pass / fail criterion, owner item 113 and the owner's answer of 2026-11-18).

## 2. Gate (PROPOSED, the owner confirms)

For every size tier (T100k, T250k, T500k), on idea 96's 9 merged meshes (3 per tier), on one held-out camera path per mesh at
the 125 gate speed (0.03 rad per frame, 240 frames), taking each mesh's worst of 3 seeds:

- the anchored onion (pf0 and pf1 reported; the gate uses the better of the two, decided before the run and written in the
  config) has a FRAME time (decision + draw, GPU and CPU in the window) whose median ratio to the whole mesh is < 1 AND to the
  fixed mask is < 1, each with the upper end of its 95 % path-bootstrap CI (10000 resamples, seed 20261109) < 1;
- p50, p95 and p99 frame time reported for every arm; the holes and the answer differences are reported only.
- A/A control: two whole-mesh arms; CI half-width at most 0.5 % and ratio within 0.25 % of 1, else INCOMPLETE.
- Unearned mark (kept, as 125): a PASS where the fixed mask is at least as fast as the anchored onion is recorded unearned.

The gate is deliberately strict on the fixed mask: it is the bar named by the owner (idea 125's report).

## 3. Pre-check (owner item 114): the four failure sources and the room to win

**Numbers from the parent records.**

| Source | T100k | T250k | T500k |
|---|---:|---:|---:|
| 125 full run: live cache / whole mesh (frame) | 0.8431 | 0.8708 | 0.7471 |
| 125: GPU-only live draw / whole mesh | 0.7757 | 0.8173 | 0.7046 |
| 125: constant (fixed) mask / whole mesh | 0.2473 | 0.1005 | 0.1959 |
| 125: CPU share of the whole mesh frame | 0.073 | 0.055 | 0.047 |
| 125: cache hit share, 125's paths | 0.994 | 0.994 | 0.994 |
| 131 quick run: hit share on its three hosts | 0.41 / 0.04 / 0.00 | | |

**What these say.**

1. The room to beat is the fixed mask: 0.10 to 0.25 of the whole-mesh frame (not the 13 to 25 % that 125 won). A live arm
   at 0.75 to 0.87 of the whole mesh cannot beat it by overhead: its CPU share is 5 to 7 %.
2. The gap is the DRAW SIZE, not the decision cost. 125's per-pose masks keep most cells (GPU-only live draw 0.70 to 0.82 of
   the whole mesh); the fixed mask keeps far fewer cells (it draws 0.10 to 0.25). Holes come with it and are not a criterion.
   So 158's onion can beat the fixed mask only if its served masks are as small as the fixed mask's, or its frame overhead is
   below the difference (0.1 to 0.2 of the whole-mesh frame, i.e. 0.26 to 0.52 ms at T100k with a 2.6 ms whole frame). Both
   are unknown until a run. This is the main risk and it is stated, not hidden.
3. Hit rate: 125's ball cache hits 99.4 % because its balls are large (radius proportional to the distance to the rig). 131's
   envelopes are narrow (16 bins, measured on probe rays), and its quick run hit only 41 %, 4 % and 0 %. 158 needs a hit rate
   of at least about 95 % on 125's camera paths to keep misses (network passes) rare. The hit rate is reported with and
   without prefetch. A low hit rate (below 90 %) predicts the onion arm will not beat the fixed mask: misses cost a network
   pass each, and the one-frame-late served mask is a larger error at the same time.
4. Prefetch can only lift the hit rate for anchors that start empty. With anchors pre-measured from training poses the entry
   exists and prefetch does nothing; the flow therefore pre-measures a fraction (config `premeasured_share`) and leaves the rest
   to fill on the GPU.

**The four failure sources (owner's rule, `learned-idea-failure-pattern`).**

- Wrong model for the data: the host is 125's network (idea 136's usable retrain). It fits its own training poses; the held-out
  path check is the flow's `reference` stage (not built here).
- Thin or poor data: the anchors are built from training poses (idea 99's paths), not from the test paths.
- Slow inference format: the network runs as GPU compute shaders (weights in a storage buffer, one pass per layer, one row per
  query); no ONNX Runtime and no CPU read-back in the timed path.
- CPU inference for GPU work: none. The lookup, the entry rule, the network, the compaction and the draw are all on the GPU.
  The CPU sets the frame's matrix uniform and dispatches the same commands in every arm (the same for all arms, counted).
  The only CPU inference is the flow's untimed `reference` stage (torch on CUDA, section 14 of the playground rules).

## 4. Build and flow (updated 2026-11-18, second worker)

- Tool: `cpp/src/nosp_x158_onion_low_latency.cpp`, standalone CMake, built by `cpp/build_tool.bat` into `build-variants/x158`.
  Live slot cap raised from 64 to 512 (125's `cache_slots`); `--self-check` OK on the RTX 3080 Laptop GPU. Pin: config
  `tool_sha256` (b4166128...).
- Flow: `scripts/run_flow.py` on the shared pipeline, stages in this order: `source`, `estimate`, `tool`, `paths`, `reference`,
  `anchors`, `envelopes`, `timing`, `score`, `summary`. `paths` moved before `reference` because the reference needs the path.
  - `source`: idea 136's pinned state (network per mesh and seed, tau, labels), idea 95's pinned state (covering radius).
  - `paths`: winner 125's recorded camera path (speed 0.03, path 0) per mesh, read only; the view points at the rig centre.
  - `reference`: the host's every-frame answers on the path, torch on CUDA through idea 131's host loader (`open_host`,
    `occlusion_100`). A sample of 64 poses is also answered on the CPU, reported only, declared in the config as
    `cpu_network_work`.
  - `anchors`: the host's answer at each of the 192 anchors (GPU); a pre-measured share (config 0.5) starts filled, the anchors
    the training poses visit most (`premeasured_filled`); the store file holds those answers.
  - `envelopes`: idea 131's probe rays, marches and conformal bounds, on the GPU (`mismatch_vs`), env.bin in idea 131's layout.
  - `timing`: the tool's time mode per job (all seven arms; `whole_b` is the A/A pair of `whole`); the untimed check against
    `ref.bin`. BLOCKED: the tool needs the triangle-to-group map, which no recorded output holds (idea 79's tool builds the groups
    in memory and writes only groups.csv). Config `tri_group_maps` is empty: the stage ends INCOMPLETE before any run.
  - `score`, `summary`: as section 2; the gate arm is `gate.gate_onion_arm` (empty until the owner picks it before the run); the
    summary is INCOMPLETE until `gate.declared` is true.
- Tests: `tests/test_onion_low_latency.py` (23) and `tests/test_flow_stages.py` (16, incl. one wiring test of the tool's time mode
  on a tiny synthetic scene with its CSV parsed by the flow's code). 39 passing.
- Integrity: the first static check was BROKEN on `no-fake-data: random-in-eval` (the bootstrap draws). Fixed the idea 131 way: the
  draws are in `split_bootstrap_indices` (rule 9 allows `split*`); the CI statistic is computed from them. Not renamed to dodge.

## 5. Not done (stated for the owner)

- No timed run, no flow stage run on real data, no `estimate` run.
- The triangle-to-group map: the timed stage cannot start until idea 79's prepare (or a change to it) exports the per-triangle group
  of each mesh. That is an owner decision (idea 79 is a graduated line of work for other ideas; not edited here).
- The gate is PROPOSED: the owner declares it and picks the onion arm (`onion_pf0` or `onion_pf1`).
- The tree decode is exercised by the tool's self-check only; the wiring test uses the threshold decode.
- Assumptions to confirm on the first run: idea 136's `train_rows.txt` indexes idea 95's `poses.csv` index column; the tree npz
  keys; idea 96's OBJ paths.

## 5a. Previous worker's finding (kept, not re-measured here)

The bar is winner 125's fixed mask at about 25 % / 10 % / 20 % of the whole mesh's time (T100k / T250k / T500k); the live cache is at
84 % / 87 % / 75 %. A FAIL against the fixed mask is expected unless the served masks shrink. The fixed mask hides 21 to 84 % of the
visible groups: holes are reported only, never a criterion.

## 6. Conditional follow-up

If the owner confirms the gate and the group map exists: run `--quick` first (one tier, one seed; never a verdict), then the full
run. If the quick run shows a hit share below 90 % on the held-out paths, the gate is expected to FAIL and the envelope width is the
thing to study next (not the draw).

## 7. Log

- 2026-11-18: plan written; tool built (cpp/build_tool.bat, build-variants/x158), self-check OK; flow with source, estimate and tool
  stages; tests 23 passing; tool sha256 pinned. No run, no timed benchmark, no estimate run.
- 2026-11-18: integrity static check BROKEN on `no-fake-data: random-in-eval` in the path bootstrap. Not renamed to dodge the check;
  the owner decides the allowance.
- 2026-11-18 (second worker): integrity fixed in the idea 131 way (`split_bootstrap_indices`); live cap 64 -> 512 and tool rebuilt;
  all stages written (paths, reference, anchors, envelopes, timing, score, summary); CPU guard copied from 149 and the sampled CPU
  check declared; tests 39 passing (incl. the wiring test). Blocked at timing (group map). No run.
