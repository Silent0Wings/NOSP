# Plan: adaptive onion (spheres sized and counted by local fault density) - pre-check

Todo: `adaptive-onion-fault-density` (owner, 2026-11-18). Status: PRE-CHECK ONLY. Nothing built, nothing run, no network
evaluated. Numbers come from the stored arrays of idea 131's quick run (`playground/_output/131_onion_anchor_gating/quick/`)
and winner 125's stored full run (read only). The owner sees this before any build.

## 1. The idea in plain words

Today (idea 131) the onion is a fixed set of 192 anchors with measured validity zones. Each zone is probed by rays, capped at
0.5 R0, and each direction takes the worst of 40 probes. The owner's variant: where the stored answer changes fast (a complex
area), use smaller spheres and more of them; where the answer is stable, one large sphere. Spheres are placed by measurement
(split where the fault rate is high, grow or merge where it is stable), not on a fixed lattice.

## 2. Pre-check data and method

- Held-out data: 2 camera paths x 60 frames per network (120 frames), the every-frame reference answers, and 131's envelopes.
  The probe samples were NOT stored, so the quantile rule (item 4) cannot be computed from stored data.
- Reproduced 131's rule from the stored envelopes (its replay_decisions): hit rate 40.8 % (classifier), 4.2 % (occlusion),
  0 % (tiled); wrong answers among hits 0 % at every tolerance. Matches the recorded 41 / 4 / 0 %. VERIFIED.
- Camera step on the held paths: median 0.132 R0 per frame. VERIFIED (matches the recorded 0.13).
- Tolerance is a share of answer cells. Classifier (1 cell): any change counts at every tolerance. Occlusion (29 cells): one
  cell is 3.4 %, so 0.1 % to 2 % all mean "any change"; 5 % allows one cell. Tiled (32,768 cells): the tolerances are real.

### Table 1. Local fault structure (the ideal sphere radius field)

Forward distance = how far the camera moves from a frame before its answer differs by more than the tolerance (in R0; frames
in brackets). "Censored" = no failure before the path ends (the distance to the path end is used). Sphere radius = distance
to the nearest held frame whose answer differs (either direction).

| network | tolerance | forward R0 p10 / median / p90 | frames (median) | censored | sphere R0 p10 / median / p90 |
|---|---|---|---|---|---|
| classifier_56 | any (exact to 5 %) | 0.30 / 1.02 / 3.10 | 13 | 67 of 120 | 0.32 / 1.67 / 3.41 |
| occlusion_100 | exact to 2 % | 0.12 / 0.28 / 0.64 | 2 | 4 of 120 | 0.10 / 0.18 / 0.42 |
| occlusion_100 | 5 % | 0.25 / 0.58 / 0.93 | 4 | 13 of 120 | 0.25 / 0.45 / 0.71 |
| tiled_106 | exact, 0.1 % | 0.05 / 0.13 / 0.21 | 1 | 2 of 120 | 0.05 / 0.13 / 0.20 |
| tiled_106 | 0.5 % | 0.18 / 0.27 / 0.39 | 2 | 4 of 120 | 0.17 / 0.23 / 0.34 |
| tiled_106 | 1 % | 0.33 / 0.47 / 0.65 | 4 | 9 of 120 | 0.33 / 0.42 / 0.62 |
| tiled_106 | 2 % | 0.58 / 0.87 / 1.19 | 7 | 15 of 120 | 0.69 / 0.83 / 1.17 |
| tiled_106 | 5 % | 0.60 / 1.79 / 2.08 | 17 | 53 of 120 | 1.48 / 1.86 / 2.09 |

Reading: the radius field varies by a factor of 10 to 30 across frames, so the owner's premise (small spheres where the answer
is complex, large where it is stable) holds in the data. VERIFIED on 120 frames only.

### Table 2. Greedy adaptive cover (in-path, uncapped)

Each sphere is placed at the first uncovered frame; its radius is its own stability radius, bounded by the training extent
(no cap at 0.5 R0). Spheres needed to cover 100 % or 95 % of one 60-frame path, and spheres per R0 of path length
(path 0 / path 1):

| network | tolerance | spheres 100 % | spheres 95 % | spheres per R0 of path |
|---|---|---|---|---|
| classifier_56 | any | 1 / 10 | 1 / 9 | 0.12 / 1.49 |
| occlusion_100 | exact to 2 % | 29 / 24 | 27 / 23 | 3.4 / 3.6 |
| occlusion_100 | 5 % | 14 / 14 | 13 / 13 | 1.6 / 2.1 |
| tiled_106 | exact | 44 / 44 | 41 / 43 | 5.2 / 6.6 |
| tiled_106 | 0.1 % | 43 / 44 | 40 / 43 | 5.1 / 6.6 |
| tiled_106 | 0.5 % | 27 / 19 | 26 / 19 | 3.2 / 2.8 |
| tiled_106 | 1 % | 17 / 12 | 16 / 12 | 2.0 / 1.8 |
| tiled_106 | 2 % | 8 / 7 | 8 / 6 | 0.9 / 1.1 |
| tiled_106 | 5 % | 3 / 4 | 3 / 4 | 0.35 / 0.6 |

### Table 3. Generalisation: spheres built on one part, tested on another

Hit = frame served by a sphere. Wrong = served, and the sphere's answer differs from the frame's by more than the tolerance.

| network | tolerance | path 0 -> path 1: hit / wrong among hits | path 1 -> path 0: hit / wrong among hits | first half -> second half of the same path: hit (path 0 / path 1), wrong among hits |
|---|---|---|---|---|
| classifier_56 | any | 53 % / 47 % | 0 % / none served | 100 % / 0 %; wrong none |
| occlusion_100 | exact to 2 % | 0 % / none | 0 % / none | 0 % / 0 % |
| occlusion_100 | 5 % | 0 % / none | 0 % / none | 10 % / 3 %; wrong 0 % / 0 % |
| tiled_106 | exact to 0.5 % | 0 % / none | 0 % / none | 0 % / 0 % |
| tiled_106 | 1 % | 0 % / none | 0 % / none | 3 % / 7 %; wrong 0 % / 50 % |
| tiled_106 | 2 % | 0 % / none | 0 % / none | 7 % / 13 %; wrong 100 % / 25 % |
| tiled_106 | 5 % | 10 % / 0 % | 0 % / none | 87 % / 40 %; wrong 15 % / 67 % |

Reading: stable in-path regions exist (classifier path 0 is one answer), but a sphere sized on one region does not hold on
another. Uncapped classifier spheres served the other path's frames with the wrong answer 47 % of the time. VERIFIED on the
stored frames; 120 frames is a small sample, so the shares are rough.

### Table 4 (item 3). Idea 131's rule for comparison (fixed anchors, 0.5 R0 cap, worst of 40)

| network | hit rate | wrong among hits (every tolerance) |
|---|---|---|
| classifier_56 | 40.8 % | 0 % |
| occlusion_100 | 4.2 % | 0 % |
| tiled_106 | 0 % | none served |

### Table 5 (item 4). Quantile rule (10th percentile of probes instead of the minimum)

NOT COMPUTED. The stored envelopes hold only the conformal minimum per bin (40 probes, alpha 0.03 gives rank 0). The 40 probe
samples per bin were not stored, and recovering them needs network evaluation, which this pre-check does not do. Needed: a
small export of the 40 probe radii per bin with their answers (owner OK first).

### Table 6 (item 5). Memory per sphere and at the budgets seen

Record per sphere: centre 3 x f32 (12 B) + radius f32 (4 B) + stored answer. Optional 16-bin table: 128 B.

| network | answer bytes | one sphere | spheres seen for 95 % of one 60-frame path | 512 slots (winner 125's budget) |
|---|---|---|---|---|
| classifier_56 | 1 | 17 B | 1 to 10 | 9 KB |
| occlusion_100 | 29 | 45 B | 13 to 27 (tolerance up to 2 %) | 23 KB |
| tiled_106 | 32,768 | 32.8 KB | 3 to 43 (tolerance 0 to 5 %) | 16.8 MB per net arm |

### Table 7 (item 6). Cost against every-frame evaluation

- Idea 131 CPU lookup: 87 ns (owner brief; not re-measured here).
- Winner 125 (RTX 3080, full run; VERIFIED from its gate summary): CPU lookup 363 to 445 ns; features 303 to 403 ns; network
  (native) about 21 to 27 us per call (the column is "infer ns"; INFERRED to be per miss); mask walk 44 to 390 us; cache work
  (CPU share of the full draw) 4.7 to 7.3 %; full mesh GPU draw 2.6 ms (T100k) to 15.1 ms (T500k).
- Idea 100 (GPU, its gate summary): network-every-frame draw / full 0.50 to 0.60 (worst seed). Different paths from 125, so not
  directly comparable with 125's live arm (0.75 to 0.87 of full on GPU).
- Fixed mask (winner 125's constant arm): 0.10 to 0.25 of the full draw.
- Idea 106 (learned build / exact): 0.38 to 0.41; no per-frame GPU network cost recorded.

Consequence: a hit costs the lookup (under 0.02 % of a full frame). A miss costs the network plus the walk (about 2 to 4 % of a
full frame). The bulk of a mask-serving frame is the GPU draw of the kept cells, which the onion does not change.

## 3. Pre-check verdict per network

| network | verdict | number |
|---|---|---|
| classifier_56 | DOES NOT WORK as an uncapped sphere. The in-path stable region is real, but a sphere sized on one path served the other path's frames wrongly 47 % of the time. The working form is 131's capped rule, which already gives 41 % hits at 0 % wrong. | cross-path 53 % served, 47 % wrong; 131: 41 % at 0 % wrong |
| occlusion_100 | DOES NOT WORK at tolerances up to 2 %. Only 5 % (one cell in 29) gives in-path hits, at 3 to 10 %. | cross-path 0 %; in-path 0 to 10 % |
| tiled_106 | DOES NOT WORK at 0.1 to 2 %. At 5 % in-path hits reach 40 to 87 %, but 15 to 67 % of them are wrong. | cross-path 0 %; at 5 %: in-path 87 % / 40 %, wrong 15 % / 67 % |

No network "works only with a looser tolerance" in an acceptable way: tiled at 5 % is the only looser case, and its wrong share
is too high.

Caveat: 2 paths x 60 frames is a small sample, and cross-path tests are harsh (disjoint regions). The greedy cover uses only the
path frames as evidence. The idea's real test needs probes around each sphere (131's style), which the stored data does not
hold. So this pre-check rules out the path-only version, not the probe-based one.

## 4. Winner 125: what its balls are (read only)

- Radius: NOT measured and NOT adaptive to the answer. The rule is scale x 2 x d x sin(covering / 2) x (1 + margin), where d is
  the camera's distance from the rig; scale 1.0 (live_radius_scale), margin 0.01, covering radius 0.486 rad (idea 79's mesh
  covering radius). The ball grows with distance, never with the fault rate.
- Size (VERIFIED from its stored camera paths, T100k_3): median distance to rig 119 mesh units; ball radius about 0.49 x d,
  median about 59 mesh units (unit radius 3.97).
- Slots: 512 ball slots per net arm, least-recently-used eviction; a hit is a camera inside a closed ball; the lookup tests the
  last ball first.
- Stores per slot: the eye position, the radius, and the kept cells' draw ranges written at the miss (host only; nothing is
  written to the GPU).
- Why 99.4 % hits: the ball is very large (about half the camera distance to the rig) and the camera moves 0.03 rad per frame,
  about 6 % of the ball radius per frame at the median, so one stored mask stays inside many balls. A hit means "camera inside
  the ball", not "answer still right": holes were NOT measured (gate summary: not a pass or fail criterion). INFERRED: the hit
  rate says nothing about wrong answers.
- Answer change along its paths: not stored per frame in the outputs I checked (run_frames.csv holds timings; its columns were
  not checked). Not measured here.

## 5. The design that would follow (only if a probe-based pre-check passes)

1. Adaptive split-and-merge placement: start from a coarse set of spheres; split where a sphere's stability radius is small or
   the fault rate is high; merge or grow where it is stable. Uncapped probing outward to the first real failure, with a large
   bound (not 0.5 R0).
2. Quantile zone rule, reported beside the strict minimum (the risk level stated; the owner chooses).
3. GPU buffers as in idea 131's run path and idea 158's plan: anchors, zones and stored answers in buffers; a hit reuses the
   stored answer; a miss never blocks the frame (the previous mask is drawn while the entry fills).
4. Prefetch along the camera's last step (158's onion_pf1 rule).
5. Gate: the standard gate (section 6).

## 6. Host answers and the gate

- Host choice: winner 125's cell-mask answer changes slowly in its own paths, so it is the natural host. To test it without
  touching the winner: per-frame every-frame masks along its 8 camera paths (a new network evaluation, owner OK), and for the
  spheres, probe answers around each candidate ball. These are not in the outputs I checked.
- Standard gate (whole frame time below the strongest baseline AND below the plain whole-mesh draw; every mesh size; worst of 3
  seeds; CI upper below 1; every cost counted; holes reported only). Can it fit? Against the fixed mask (0.10 to 0.25 of the
  full draw) it cannot: a mask-serving onion draws at least what a fixed mask draws, so it would need a smaller served mask.
  The 158 plan itself expects a FAIL against the fixed mask.
- Room to win: against 125's live cache, at most its CPU share (4.7 to 7.3 % of a frame); against the fixed mask, none. The
  realistic figure is under 2 % of the frame: rest.

## 7. Recommendation

REST for all three networks now. No host passes the path-only pre-check, and the gate's strongest baseline (the fixed mask) is
out of reach for any mask-serving onion. Only open item: a probe-based pre-check on classifier_56 alone (the owner's approved
merge), which needs network evaluation and owner approval.

## 8. Open questions for the owner

1. Do you want the probe-based pre-check (new network evaluation: probe answers around each sphere) for classifier_56 only?
2. Gate baseline: keep the fixed mask as the strongest baseline (10 to 25 % of a full frame), or accept 125's live cache?
3. The quantile risk level for item 4 (alpha), if the probe-based pre-check goes ahead.
4. Should winner 125's ball rule (a distance-scaled radius with no fault measure) be a question for a separate variant (not an edit)?

## Files used

- Scratch scripts and results: `C:\Users\Gica\AppData\Local\Temp\claude\a6b8ec732ca27106\ee711c67-63be-4980-a173-79cb51cd70d4\scratchpad\adaptive_onion\` (load.py, check131.py, analysis.py, results.json).
- Sources (read only): playground/131_onion_anchor_gating/scripts/onion_anchor_core.py; playground/_output/131_onion_anchor_gating/quick/ (05_envelopes, 06_paths, 07_reference); winning_ideas/125_occlusion_live_cache_rebuilt/ (README, GRADUATION.md, configs, scripts/live_rebuilt_core.py); playground/_output/125_occlusion_live_cache_rebuilt/full/11_summary/gate_summary.md and 07_paths; playground/158_onion_low_latency_gpu/README.md; playground/_output/100_occlusion_node_pruning/full/09_summary/gate_summary.md; playground/_output/106_tiled_light_lists/full/10_summary/gate_summary.md.
