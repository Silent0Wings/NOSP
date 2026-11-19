# 122_occlusion_pooled_masks_async - gate summary (full run)

gate: for every size tier of idea 95, on idea 96's 9 merged meshes, on 8 camera paths per mesh of 240 frames (idea 99's split_camera_paths, seed 20261299), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over frames of the frame time (the larger of the frame's CPU time on the render thread and its GPU draw time, each for one draw of the frame, the inference running on a second thread and never waited for) of the pooled-then-async arm (the pooled mask until its exact mask is ready, then the exact mask alone) / that of exact back-face culling at the camera point, per frame (idea 121's rule, drawn on the same paths and timed in the same rounds) < 1, and the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1; per tier, a pooled A/A control (the back-face arm drawn twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the renderer is not the RTX 3080, or the network decides nothing on any mesh and seed (its exact masks are the same on every frame of that mesh, or keep or drop every cell on every frame, or equal the pooled masks on every frame). Holes are not computed in this design.

REDESIGNED 2026-11-13, owner round 51 items 5 and 6 (main-session reading); [ambigious] [need revision] (plan_occlusion_pooled_masks_async.md section 2).

Decision: FAIL, 0/3 tiers pass (every tier must satisfy median_ratio_vs_backface < 1 and ci_upper_vs_backface < 1: 0/3 pass).

| tier | meshes | (pooled + async) / back-face, pooled, worst seed | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 1.6292 | 1.5768 | 1.7437 | 1.0002 | 0.006 % | fail |
| T250k | 3 | 1.2885 | 1.2430 | 1.3851 | 0.9999 | 0.007 % | fail |
| T500k | 3 | 1.1682 | 1.1392 | 1.2006 | 1.0000 | 0.003 % | fail |

CI: 95 % percentile bootstrap, the 8 camera path ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Paths: seed 20261299, 240 frames each; order seed 20261322, 64 draws per timer query.

## Per tier, reported with the gate (never gated)

| tier | full / back-face | pooled only / back-face | exact now / back-face | distance rule / back-face | distance rule at least as fast (UNEARNED mark) | memory worst (async / back-face, reported) |
|---|---:|---:|---:|---:|---|---:|
| T100k | 1.4006 | 1.2054 | 37.8587 | 2.4430 | no | 0.6015 |
| T250k | 1.4467 | 1.2517 | 29.8650 | 1.9866 | no | 0.6015 |
| T500k | 1.4428 | 1.1867 | 26.7265 | 1.6953 | no | 0.6009 |

## Draw volume per arm (triangles drawn per frame, mean over frames, relative to the full mesh; mean over the tier's meshes)

| arm | T100k | T250k | T500k |
|---|---:|---:|---:|
| full | 1.0000 | 1.0000 | 1.0000 |
| backface | 0.6036 | 0.5540 | 0.6083 |
| backface_b | 0.6036 | 0.5540 | 0.6083 |
| pooled_async_seed1337 | 0.6923 | 0.7786 | 0.7079 |
| pooled_only_seed1337 | 0.7389 | 0.8396 | 0.7444 |
| exact_now_seed1337 | 0.6920 | 0.7783 | 0.7077 |
| distance_rule_seed1337 | 0.6921 | 0.7772 | 0.7073 |
| pooled_async_seed2024 | 0.6884 | 0.7753 | 0.6975 |
| pooled_only_seed2024 | 0.7355 | 0.8408 | 0.7357 |
| exact_now_seed2024 | 0.6882 | 0.7750 | 0.6973 |
| distance_rule_seed2024 | 0.6882 | 0.7740 | 0.6969 |
| pooled_async_seed7 | 0.7077 | 0.7767 | 0.6716 |
| pooled_only_seed7 | 0.7578 | 0.8403 | 0.7199 |
| exact_now_seed7 | 0.7075 | 0.7764 | 0.6715 |
| distance_rule_seed7 | 0.7068 | 0.7754 | 0.6710 |

Frames that draw nothing, summed over the run: none.


## Per mesh and seed (reported, never gated)

| mesh | tier | triangles | memory ratio (async, per seed) | frames by source, async (pooled / exact) | exact-mask age, mean / max | inference us, async (mean) | degeneracy |
|---|---|---:|---|---|---|---:|---|
| T100k_3 | T100k | 86431 | 0.6015; 0.6015; 0.6015 | 8 / 1912; 8 / 1912; 8 / 1912 | 1.0000 / 1; 1.0000 / 1; 1.0000 / 1 | 245.7, 244.4, 319.3 | none; none; none |
| T100k_1 | T100k | 92507 | 0.6006; 0.6006; 0.6006 | 8 / 1912; 8 / 1912; 8 / 1912 | 1.0000 / 1; 1.0000 / 1; 1.0000 / 1 | 269.0, 263.7, 341.3 | none; none; none |
| T100k_2 | T100k | 120414 | 0.6005; 0.6005; 0.6005 | 8 / 1912; 8 / 1912; 8 / 1912 | 1.0000 / 1; 1.0000 / 1; 1.0000 / 1 | 348.9, 321.5, 428.3 | none; none; none |
| T250k_3 | T250k | 202027 | 0.6015; 0.6015; 0.6015 | 8 / 1912; 8 / 1912; 8 / 1912 | 1.0000 / 1; 1.0000 / 1; 1.0000 / 1 | 513.2, 510.0, 658.1 | none; none; none |
| T250k_2 | T250k | 208739 | 0.6004; 0.6004; 0.6004 | 8 / 1912; 8 / 1912; 8 / 1912 | 1.0000 / 1; 1.0000 / 1; 1.0000 / 1 | 506.4, 498.5, 599.3 | none; none; none |
| T250k_1 | T250k | 210815 | 0.6003; 0.6003; 0.6003 | 8 / 1912; 8 / 1912; 8 / 1912 | 1.0000 / 1; 1.0000 / 1; 1.0000 / 1 | 512.3, 510.5, 598.9 | none; none; none |
| T500k_3 | T500k | 402375 | 0.6009; 0.6009; 0.6009 | 8 / 1912; 8 / 1912; 8 / 1912 | 1.0000 / 1; 1.0000 / 1; 1.0000 / 1 | 980.8, 889.0, 1070.1 | none; none; none |
| T500k_1 | T500k | 403068 | 0.6008; 0.6008; 0.6008 | 8 / 1912; 8 / 1912; 8 / 1912 | 1.0000 / 1; 1.0000 / 1; 1.0000 / 1 | 960.5, 883.0, 1045.0 | none; none; none |
| T500k_2 | T500k | 439678 | 0.6007; 0.6007; 0.6007 | 8 / 1912; 8 / 1912; 8 / 1912 | 1.0000 / 1; 1.0000 / 1; 1.0000 / 1 | 1045.6, 989.0, 1169.3 | none; none; none |

## What this does not say

- The frame time takes the larger of the render thread's CPU time and the GPU draw time, as if the inference thread cost nothing else. The async worker of each network runs during the rounds of every arm, so its CPU load is inside every arm's timing; memory and cache traffic are not measured.
- The baseline culls by the camera point with the ball veto (idea 121's rule); the masked arms cull by group masks. The comparison is the owner's rule, not a like-for-like cull.
- The paths are synthetic; the bootstrap resamples only 8 of them, so the CI is wide by construction.
- A pooled mask covers its region only conservatively. A camera outside every pooled ball uses the single nearest region. Until the first exact mask of a path is ready the pool is drawn; after that the exact mask alone is drawn; a mask computed for another path is never used.
- The exact mask is one frame old in practice (the worker finishes within one frame's rounds): the age column says so, and the timings say nothing about latency under a slower network. Holes are not computed in this design: idea 96's state holds no ray-visible mask for these camera paths (its run_flow records no visibility per camera), so holes cannot be measured here.
- Budget timing: the distance rule keeps the same number of removable groups as exact_now of the SAME frame f, but the gated arm draws the exact mask computed for frame f-1 (age 1). The rule's budget is matched to the network's kept count, not to the mask the gated arm draws on that frame.
- The distance rule keeps the same number of removable groups as the exact mask of the frame, ranked by group centroid. It is reported, never gated; its PASS mark (UNEARNED) is a mark.
- The pool uses idea 100's networks, which were trained on idea 79's bucket balls; a camera far from every trained ball is outside their training range.
- One laptop and GPU model (RTX 3080 Laptop).
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
