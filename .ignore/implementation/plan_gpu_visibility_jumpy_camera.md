# Plan: idea 163, GPU visibility with a jumpy camera (measurement only)

Folder: `playground/163_gpu_visibility_jumpy_camera/`. Parent: idea 149 (a child, not a root). Family: culling.
Pre-check it follows: `.ignore/audit/precheck_149_jumpy_camera_2026-11-18.md` (its id 162 is taken: this idea is 163).
Built 2026-11-18 by a build worker. CODED, NOT RUN: no flow run, no timed run, no training.

## 1. What it is

Idea 149's cached variants (V2 onion cache, V3 cell table of 64 slots) win on smooth camera paths. This measurement asks how
their gain against the plain whole-mesh draw shrinks as the camera turns faster and jumps. Arms, as in 149: the whole mesh,
the live culls (run twice for the A/A control), V2 and V3. Network: idea 149's trained weights, read only, FP32, in the
compute shader.

Settings (speed in degrees per frame about the view's up axis through the rig; jump = a seeded random direction at the view's
distance every N frames):

| setting | speed deg/frame | jump every N frames |
|---|---:|---|
| s0.125_nNone | 0.125 | none |
| s0.5_nNone | 0.5 | none |
| s2_nNone | 2 | none |
| s0.125_n16 | 0.125 | 16 |
| s0.5_n16 | 0.5 | 16 |
| s0.125_n4 | 0.125 | 4 |

Views: idea 96's nine merged meshes (T100k_1..3, T250k_1..3, T500k_1..3) and the 108 held-out far cap views of each (idea 101,
the views ideas 125 and 145 use). Each view walks 64 frames, cold then warm (the same 64 frames with the cache kept).

## 2. Verdict: MEASUREMENT ONLY

Owner decision of 2026-11-18 (owner_decisions items 138 and 139): no pass or fail. The config and README say so. The gate
that `verdict.json` carries is the usability of the timing, as idea 156 does it: for every size tier, the pooled A/A control
(live timed twice, in shuffled rounds) is within 0.25 % of 1 with a 95 % half-width of at most 0.5 %, and every row is present.
A FAIL there means a tier's timing is not trustworthy. It never says that a cache is slower or faster. PROPOSED for the
owner's confirmation; the 0.25 % and 0.5 % limits are the ones idea 149 uses.

## 3. Baselines and counted cost

- Baseline 1: the whole-mesh draw (one draw, hardware back-face culling). Gains are against it.
- Baseline 2: the live GPU culls (per part, the same pass as 149), with the A/A copy.
- Counted, inside the frame time: the network runs, the cache lookups and upkeep, the pyramid of the live arms, the GL submit
  and the host decision (idea 145's rule: max(GPU, host submit) + host decide, the same for every arm).
- Timing: GPU timer queries over 64-frame cycles (the "fast" setting of 149), 5 warm-up rounds, 20 timed rounds, shuffled
  arm order per round, the same for every arm.

## 4. The four failure sources (pre-check)

1. Does the model fit the data? The network is 149's; this idea trains nothing. Its answers are checked in 149's own guard
   (the shader against torch). Under jumps the network is asked for positions it did not train on. Its wrong-hidden count
   is reported as holes, never as a criterion.
2. Are the data dense and good enough? The views are 149's held-out far cap views (108 per mesh), not training views.
   The jump paths are synthetic by definition (constant turn plus random jumps), and that is stated in the README and in
   every table.
3. Is the inference format fast? One network run is a compute pass on the GPU, about 27 us (the pre-check's fit), almost the
   same on every mesh size. That is the cost that makes V2 and V3 lose under jumps. It is measured here, not assumed.
4. CPU inference for GPU work? None. Every network run is in `cull.comp` on the GPU, weights in a storage buffer. The host
   does decisions only (cell test, ball test, program choice), and those are counted. `cpu_network_work` is empty.

## 5. Room to win (pre-check numbers, tier mean of 3 meshes, gain against the whole mesh)

| setting | V2 T100k / T250k / T500k | V3 T100k / T250k / T500k |
|---|---|---|
| s0.125_nNone | +30.8 / +34.0 / +44.8 % | +41.6 / +41.7 / +50.3 % |
| s0.5_nNone | -9.4 / +12.7 / +31.4 % | +24.1 / +33.7 / +45.2 % |
| s2_nNone | -145.6 / -59.4 / -14.1 % | -51.8 / -5.2 / +20.6 % |
| s0.125_n16 | +19.5 / +28.0 / +41.1 % | +28.6 / +35.6 / +46.5 % |
| s0.5_n16 | -32.7 / +0.4 / +23.6 % | +2.5 / +23.6 / +38.9 % |
| s0.125_n4 | -17.2 / +8.6 / +28.8 % | -11.5 / +16.7 / +34.5 % |

Break-even, network runs per frame (per mesh): V2 0.145 to 0.621, V3 0.154 to 0.648. The pre-check's numbers are
simulations and a fitted cost model, not timings; the measured numbers replace them in gate_summary.md, beside them.

## 6. Build and flow

- Tool: a copy of idea 149's tool source (`cpp/src`, `shaders`, `CMakeLists.txt`) with one added option, `--path-file` (a
  per-frame eye file), plus `--dump-path` (writes 149's triangle path as a path file, then stops, no timing). Internal headers
  keep 149's names. Binary `nosp_x163_gpu_visibility.exe` in `build-variants/x163/`. Pinned sha256 in the config; idea 149's
  tool is pinned too (`97aff228...`) and called only read-only by the same-as-149 check.
- Same-as-149 check (`scripts/same_as_149_check.py`): on T100k_1, two views, 149's own triangle path: idea 149's tool, this
  tool's triangle path, and this tool reading the dumped path must give equal counts (net runs, pyramid builds, audited frames,
  kept, visible and hole counts for live, V2 and V3).
- Stages: source, tool, paths, estimate, timing, score, summary.
- Seeds: the teleport draws are seeded (SHA-256 counter draws: seed, view, setting, jump number). Sweeps without jumps are one
  path, run once. Seeds 1337, 2024, 7 for the jump settings if the full-run estimate of the three is 3 hours or less, else 1337.
- Estimate: the quick run measures the per-frame time and the tool's start-up; the full run is estimated from them, stops with
  a loud message when seed 1337 alone is over 3 hours, and says it is a lower bound (larger meshes draw longer).
- Quick: T100k_1, 6 views, settings s0.125_nNone and s0.5_n16, seed 1337, 1 warm-up and 3 timed rounds.
- Network weights: 149's `05_export/<mesh>/seed1337_all.x149net` for each mesh, read only, sha256 pinned.

## 7. Outputs

Per setting and tier: gain of V2 and V3 against the whole mesh with the 95 % bootstrap range over views (2000 resamples,
counter-based draws), the pre-check's number beside it; hit rate and network runs per frame; the break-even runs per frame per
mesh (fit over all settings) and the break-even speed with no jumps (interpolated); p50 / p95 / p99 of the host decision and
frame time; holes (reported only); the spread over the other seeds.

## 8. Not done

No flow run, no timing, no training, no catalog or todo edit (the main session merges those). The flow's timing and scoring
stages are coded and reviewed by reading, not executed. The verdict's usability gate is not confirmed by the owner.

## Execution log

- 2026-11-19 (tools/runq/record_verdict.py): full run PASS 3/3: aa_abs_error 0.0014 at T100k, 0.0012 at T250k, 0.000438 at T500k. Hardware record VALID. owner_decisions item 147.
