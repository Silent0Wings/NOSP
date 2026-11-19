# Plan: idea 158, onion low-latency inference on the GPU

Status: COMPLETE end to end on 2026-11-18 (build wave; second worker built the stages, third worker wired the group map and finished timing, score and summary). NOT RUN: no quick run, no full run, no timed number. Gate DECLARED 2026-11-18 by the owner's standard gate (section 2). The full run is only allowed after a completed quick run (the estimate reads it).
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

## 2. Gate (DECLARED 2026-11-18, the standard gate of the build wave)

The owner's standard gate, declared for 158 by the brief of 2026-11-18 (multiple choice of the owner, 2026-11-18). Text (also
`configs/onion_low_latency.json` `gate.text` and `GATE` in `scripts/onion_lowlat_core.py`):

For every size tier (T100k, T250k, T500k), on idea 96's 9 merged meshes, on one held-out camera path per mesh (winner 125's recorded
path, 0.03 rad per frame, 240 frames), taking each mesh's worst of 3 seeds: the whole frame time of the onion arm (`onion_pf0`;
decision, draw and every other cost inside the timed window) is below EACH of four baselines: the whole mesh, the fixed mask, the
network-every-frame arm, and the live-cache arm. Each comparison: the median over the tier's meshes of the per-mesh ratio < 1, and the
upper end of its 95 % path-bootstrap CI (10000 resamples, seed 20261109) < 1. The A/A control must hold. Holes and answer differences
are reported only.

**The fixed mask is the strongest baseline.** The fixed mask (winner 125's constant mask) is kept as a reported arm and IS the strongest
baseline: it is a faster arm (the recorded fact: it draws 8 to 28 % of the triangles and hides 21 to 84 % of the visible groups, and the
owner does not gate on holes). So by the rule the fixed mask is a faster reported arm and the strongest baseline, and the gate is
declared against it. **A FAIL against the fixed mask is the expected result** unless the served masks shrink (the onion arm draws the
host's answers, which keep 88.6 % of the groups on training poses; the probe kept 87.7 % of the triangles).

Other declared choices (stated, not chosen by the data):
- The gated onion arm is `onion_pf0` (prefetch off). `onion_pf1` is reported and not gated; the gate does not take the better of
  the two (a post-hoc pick). The owner may change this only by a new decision.
- The gate has 8 criteria: median ratio and CI upper end, for each of the four baselines, each < 1; a tier passes when all 8 hold;
  the gate passes when all three tiers pass (GateSpec, `every` size tier, minimum 3 units).
- Quick runs never decide (the summary stage writes the report and stops).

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

## 4. Build and flow (updated 2026-11-18, third worker)

- Tool: `cpp/src/nosp_x158_onion_low_latency.cpp`, built into `build-variants/x158/` by `cpp/build_tool.bat`; not rebuilt in this
  wave (the pinned sha256 still matches; `--self-check` passed in the probe's tool stage). The tool times one frame per window with
  `glFinish`, GPU time by `GL_TIME_ELAPSED`; winner 145's "512 draws per timer query" is NOT implemented here.
- Triangle-to-group map (blocker of the previous wave, now resolved): idea 109's full-run `groups_group_of.bin` per mesh (int32 per
  triangle, idea 79's BuildGroups on idea 95's OBJ). Found by reading the flows of ideas 109, 150, 100, 124, 125, 136: idea 109
  writes it with its groups mode and checks its counts against idea 95's `07_prepare/<mesh>/groups.csv`; idea 150 reads the same
  file. Checked 2026-11-18 on all 9 meshes: counts equal the `triangles` column of groups.csv (ids 0..G-1), and on T100k_1 the
  area-weighted centroids and areas equal groups.csv (max error 3e-5; `cx,cy,cz`, `area`, normals). The tree npz of idea 136 has the
  same group count (`removable` size). Group counts: T100k 1464 / 1902 / 1372; T250k 3315 / 3284 / 3177; T500k 6318 / 6889 / 6308.
  Pinned in the config `pins` (sha256 per map); the source stage checks the pin, the timing stage checks the counts.
- Flow stages (order): `source`, `estimate`, `tool`, `paths`, `reference`, `anchors`, `envelopes`, `timing`, `score`, `summary`.
  - `source`: the pinned state of 136 and 95, the jobs; `--quick` keeps only `quick_meshes` (T100k_1).
  - `estimate`: quick: preliminary, not used. Full: scaled from a COMPLETED quick run (`estimate_from_quick`: the slowest arm's mean
    frame time of the quick mesh, scaled by each tier's largest mesh's triangles); no quick run, no full run. Over 3 h: loud LONG RUN
    banner in the console and in estimate.md; over 6 h: stops.
  - `timing`: the flow-level guard `network_device("timing")` (CUDA, no CPU fallback), the map checks, the tool's time mode per job
    (warm-up 5, 20 rounds as the A/A settings of winner 145; quick and full), the untimed check against `ref.bin`.
  - `score`: the onion arm against each of the four baselines (`vs_whole`, `vs_fixed`, `vs_every`, `vs_live`), the A/A, percentiles,
    hit shares, holes (reported).
  - `summary`: the GateSpec decision (four baselines) and `gate_summary.md`; quick mode writes the report and stops.
- Fixes this wave: the `#` comment line of idea 95's `poses.csv` (the training-pose reader failed on it) is skipped; quick mode meshes;
  the estimate; the four baselines; the gate text.
- Tests: `tests/test_onion_low_latency.py` (23) and `tests/test_flow_stages.py` (24, incl. the wiring test of the tool's time mode,
  the group-map test on the real T100k_1 files, the train-row test on the real `poses.csv`, and the estimate refusal without a quick
  run). 47 passing.
- Wiring probe (2026-11-18, scratchpad, not a benchmark): the flow's stage functions on T100k_1, seed 1337, the first 12 frames of
  path 0, one timed round, no warm-up; the map loads (1,464 groups), every arm draws. Kept share of triangles: whole 100 %, fixed
  26.3 %, every 100 %, live 100 % (hit 11 of 12), onion_pf0 87.7 % (hit 0 of 12; anchor 162 empty on frame 0, then misses; the
  served mask differs from the reference on 2 frames), onion_pf1 87.7 %. The host's answers keep 100 % of the groups on the probe
  frames and on all 240 frames of the path (checked: 1464 of 1464 each frame); on the 1,224 training poses it keeps 88.6 % with
  recall 1.0 on the visible labels, so the tau is conservative as idea 136 designed it. Consequence: the every-frame and live arms
  draw the whole mesh on this path, and the onion arm can beat the whole mesh only by its 12 % hidden share, never the fixed mask
  by draw size. The onion hit rate is the risk (idea 131's narrow envelopes: 0 of 12 frames here).
- Integrity: `playground/_shared/integrity.py --static 158_onion_low_latency_gpu` OK (no-fake-data, launcher, verdict-matches-gate);
  CPU network scanner (`tests/lint/test_no_cpu_network_work.py`) 10 passed; `pin_config.py --check` 0 problems.

## 5. Not done (stated for the owner)

- No quick run, no full run, no timed number, no estimate from a quick run (none exists yet).
- The tool times one frame per window; the 512-draws-per-timer-query setting of winner 145 is not in the tool. The A/A steadiness at
  5 warm-up and 20 rounds is unverified until a quick run.
- The onion arm's hit rate on the recorded paths (probe: 0 of 12 frames) and the envelope width: the open risk.
- The assumptions of the previous wave are now verified against the files (train rows, tree keys, OBJ paths) but the tree decode is
  exercised by the tool's self-check only; the wiring test uses the threshold decode.
- Three meshes per tier: the path bootstrap has three units, so the CI is coarse by construction.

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
- 2026-11-18 (third worker): triangle-to-group map found (idea 109's `groups_group_of.bin`, all 9 meshes, counts and centroids checked
  against idea 95's groups.csv); pinned; timing wired with the map and counts check; quick mode T100k_1, 5 warm-up, 20 rounds; full-run
  estimate from a completed quick run only; `#` comment line in poses.csv skipped; gate DECLARED (standard gate, onion_pf0 against the
  four baselines); score and summary extended (vs every, vs live); quick summary writes no verdict; tests 47 passing; integrity static
  OK; CPU scanner 10 passing; wiring probe (T100k_1, 12 frames, scratchpad) run. No quick run, no full run.
