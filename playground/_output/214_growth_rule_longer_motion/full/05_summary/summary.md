# 214_growth_rule_longer_motion - summary (full run)

gate: Idea 214 validity gate (measurement only). Validity: on every mesh and motion kind of the run, the pinned tool, trees and groups tables are unchanged, and each timed file has the header and the row count the design states. The time, SAH, rebuild and phase numbers are reported and never decide the verdict; a failed A/A control ends the run INCOMPLETE.

MEASUREMENT ONLY. PASS means the measurement is valid, never that a rule is faster, lighter or better in quality (decided by a stand-in reader in the owner's absence, 2026-11-27).

Decision: PASS (every run must satisfy pins_match == 1 and rows_complete == 1: 1/1 pass).

This is a measurement. The numbers below are reported and never decide; PASS means the measurement is valid.

Meshes: 12 of idea 205's test meshes (F1_T100k_1, F1_T100k_2, F1_T100k_3, F2_T100k_1, F2_T100k_2, F2_T100k_3, F3_T100k_1, F3_T100k_2, F3_T100k_3, F4_T100k_1, F4_T100k_2, F4_T100k_3), read by idea 205's gate before; paths: 8 seeded paths per mesh and kind; frames: 400 (bins use 1-based frame numbers; the tool's frame column is 0-based). Arms: the engine rule (baseline), growth:2.5 (idea 205's tau, frozen), never rebuilding (always_refit) and interval:8 (reported only).

## Motion kind: drift

Group boxes move away and never return: the moving slab is translated along its own direction at winner 205's first-frame speed (shift x scene size x 2 pi / 32 frames, the same for every frame count), so the displacement grows linearly: about 7.9 scene sizes over 400 frames.

### SAH sum against the engine rule, per frame bin (pooled over meshes and paths)

| frames (1-based) | growth / engine | never rebuilding / engine | interval 8 / engine | rebuilt subtrees per frame: engine | growth | never rebuilding |
|---|---:|---:|---:|---:|---:|---:|
| 1-32 (32 frames) | 1.1844 | 1.5237 | 0.9939 | 0.0824 | 0.5199 | 0.0000 |
| 33-100 (68 frames) | 1.1665 | 6.1739 | 0.9856 | 0.0395 | 0.1474 | 0.0000 |
| 101-200 (100 frames) | 1.0471 | 17.7498 | 1.0018 | 0.0242 | 0.0310 | 0.0000 |
| 201-400 (200 frames) | 0.9999 | 30.8115 | 1.0000 | 0.0221 | 0.0159 | 0.0000 |
| all | 1.0263 | 25.8324 | 0.9990 | 0.0304 | 0.0823 | 0.0000 |

Never rebuilding: SAH ratio 1.5237 in bin 1-32 and 30.8115 in bin 201-400, so it keeps rising over the run. The growth rule is within 5 % in bins: 101-200, 201-400; above it in bins: 1-32, 33-100.

### Update time against the engine rule (pooled over meshes and paths; 95 % range by bootstrap over whole paths)

| arm | time / engine | 95 % range |
|---|---:|---:|
| growth | 0.7398 | 0.7290 to 0.7505 (bootstrap over 8 paths) |
| always_refit | 0.4928 | 0.4765 to 0.5055 (bootstrap over 8 paths) |
| interval_8 | 2.1195 | 2.0423 to 2.1956 (bootstrap over 8 paths) |

A/A control (engine rule timed twice): ratio 1.0066, half-width 0.0107 (limits 1.5 %; bootstrap over 8 paths).

Per mesh, growth / engine time and never rebuilding / engine time: F1_T100k_1 0.7223 and 0.4990; F1_T100k_2 0.7095 and 0.4729; F1_T100k_3 0.7820 and 0.5074; F2_T100k_1 0.7223 and 0.4998; F2_T100k_2 0.7574 and 0.4977; F2_T100k_3 0.7277 and 0.4602; F3_T100k_1 0.7246 and 0.5159; F3_T100k_2 0.7414 and 0.4868; F3_T100k_3 0.8012 and 0.5291; F4_T100k_1 0.7173 and 0.4959; F4_T100k_2 0.7423 and 0.4439; F4_T100k_3 0.8074 and 0.5203

Time per frame, microseconds (whole-path blocks divided by K times frames): baseline 30.2368, growth 22.3681, always_refit 14.9021

### Time by part per frame (profile pass, microseconds and share of the frame)

| arm | the refit | the SAH sum | the feature build | the network inference | the root choice | the subtree rebuilds | the second refit | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 15.78 us (52 %) | 2.62 us (9 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 11.38 us (38 %) | 0.32 us (1 %) | 0.02 us (0 %) | 30.13 us |
| growth | 13.27 us (65 %) | 0.09 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.05 us (0 %) | 6.16 us (30 %) | 0.81 us (4 %) | 0.03 us (0 %) | 20.40 us |

The largest part of the engine rule's frame is the refit (15.78 us, 52 % of the frame). The largest part of the growth rule's frame is the refit (13.27 us, 65 % of the frame).

a model, not a measurement: the rule pays when the traversal time per frame is below 299.4 us (7.9 us saved per frame, divided by the tree's SAH excess of 2.6 %).

## Motion kind: growing

Idea 205's sine motion repeated in 32-frame cycles (as idea 205; the last cycle may be partial). The amplitude grows linearly per full cycle from 1x (first cycle) to 3x (last full cycle; a partial cycle keeps that amplitude). Every cycle starts and ends at the input boxes.

### SAH sum against the engine rule, per frame bin (pooled over meshes and paths)

| frames (1-based) | growth / engine | never rebuilding / engine | interval 8 / engine | rebuilt subtrees per frame: engine | growth | never rebuilding |
|---|---:|---:|---:|---:|---:|---:|
| 1-32 (32 frames) | 1.0526 | 1.0947 | 0.9987 | 0.0579 | 0.2018 | 0.0000 |
| 33-100 (68 frames) | 1.0360 | 1.1270 | 0.9988 | 0.0415 | 0.0455 | 0.0000 |
| 101-200 (100 frames) | 1.0492 | 1.2597 | 1.0272 | 0.0480 | 0.0395 | 0.0000 |
| 201-400 (200 frames) | 1.0592 | 1.5601 | 1.0618 | 0.0402 | 0.0228 | 0.0000 |
| all | 1.0526 | 1.3853 | 1.0389 | 0.0438 | 0.0451 | 0.0000 |
### Per cycle (growing kind: cycles of the config's cycle_frames; the last one may be partial)

| cycle | frames (1-based) | amplitude | growth / engine SAH | never rebuilding / engine SAH | rebuilt per frame: engine | growth | never rebuilding |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | 1-32 (32 frames) | 1.00x | 1.0526 | 1.0947 | 0.0579 | 0.2018 | 0.0000 |
| 2 | 33-64 (32 frames) | 1.18x | 1.0418 | 1.1183 | 0.0378 | 0.0482 | 0.0000 |
| 3 | 65-96 (32 frames) | 1.36x | 1.0426 | 1.1563 | 0.0433 | 0.0485 | 0.0000 |
| 4 | 97-128 (32 frames) | 1.55x | 1.0491 | 1.2049 | 0.0465 | 0.0469 | 0.0000 |
| 5 | 129-160 (32 frames) | 1.73x | 1.0499 | 1.2520 | 0.0443 | 0.0413 | 0.0000 |
| 6 | 161-192 (32 frames) | 1.91x | 1.0461 | 1.2983 | 0.0472 | 0.0322 | 0.0000 |
| 7 | 193-224 (32 frames) | 2.09x | 1.0496 | 1.3606 | 0.0475 | 0.0322 | 0.0000 |
| 8 | 225-256 (32 frames) | 2.27x | 1.0502 | 1.4199 | 0.0443 | 0.0244 | 0.0000 |
| 9 | 257-288 (32 frames) | 2.45x | 1.0584 | 1.4900 | 0.0456 | 0.0221 | 0.0000 |
| 10 | 289-320 (32 frames) | 2.64x | 1.0617 | 1.5590 | 0.0394 | 0.0260 | 0.0000 |
| 11 | 321-352 (32 frames) | 2.82x | 1.0589 | 1.6276 | 0.0387 | 0.0199 | 0.0000 |
| 12 | 353-384 (32 frames) | 3.00x | 1.0627 | 1.7084 | 0.0348 | 0.0192 | 0.0000 |
| 13 | 385-400 (16 frames) | 3.00x | 1.0612 | 1.7623 | 0.0397 | 0.0026 | 0.0000 |


Never rebuilding: SAH ratio 1.0947 in bin 1-32 and 1.5601 in bin 201-400, so it keeps rising over the run. The growth rule is within 5 % in bins: 33-100, 101-200; above it in bins: 1-32, 201-400.

### Update time against the engine rule (pooled over meshes and paths; 95 % range by bootstrap over whole paths)

| arm | time / engine | 95 % range |
|---|---:|---:|
| growth | 0.4449 | 0.3363 to 0.5716 (bootstrap over 8 paths) |
| always_refit | 0.3910 | 0.2979 to 0.4957 (bootstrap over 8 paths) |
| interval_8 | 1.8494 | 1.3889 to 2.3672 (bootstrap over 8 paths) |

A/A control (engine rule timed twice): ratio 1.0061, half-width 0.0077 (limits 1.5 %; bootstrap over 8 paths).

Per mesh, growth / engine time and never rebuilding / engine time: F1_T100k_1 0.5704 and 0.5050; F1_T100k_2 0.3095 and 0.2690; F1_T100k_3 0.5177 and 0.4289; F2_T100k_1 0.4185 and 0.3674; F2_T100k_2 0.3729 and 0.3264; F2_T100k_3 0.4192 and 0.3670; F3_T100k_1 0.6459 and 0.5917; F3_T100k_2 0.5523 and 0.4685; F3_T100k_3 0.6194 and 0.5581; F4_T100k_1 0.3805 and 0.3448; F4_T100k_2 0.3270 and 0.2646; F4_T100k_3 0.7720 and 0.7359

Time per frame, microseconds (whole-path blocks divided by K times frames): baseline 38.6020, growth 17.1733, always_refit 15.0919

### Time by part per frame (profile pass, microseconds and share of the frame)

| arm | the refit | the SAH sum | the feature build | the network inference | the root choice | the subtree rebuilds | the second refit | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 15.83 us (44 %) | 2.63 us (7 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 17.42 us (48 %) | 0.44 us (1 %) | 0.02 us (0 %) | 36.34 us |
| growth | 13.41 us (88 %) | 0.09 us (1 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.05 us (0 %) | 1.33 us (9 %) | 0.38 us (2 %) | 0.03 us (0 %) | 15.28 us |

The largest part of the engine rule's frame is the subtree rebuilds (17.42 us, 48 % of the frame). The largest part of the growth rule's frame is the refit (13.41 us, 88 % of the frame).

a model, not a measurement: the rule pays when the traversal time per frame is below 407.3 us (21.4 us saved per frame, divided by the tree's SAH excess of 5.3 %).

## Notes from the scores

- none

## Elapsed time per stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.0 |
| motion | 14.6 |
| timing | 460.9 |
| score | 1.0 |

## Not measured

- Ray traversal: no rays are cast, so the traversal time per frame is not known; the model line is the only statement about it.
- Triangles: the group boxes are cubes of side sqrt(area) around idea 79's centroid (idea 118's stand-in), not the triangle boxes.
- Time per frame by bin: the timed blocks cover whole paths, so the time is reported per path and run only.
- Network inference: none in this idea (the tool's trees only).

## What this does not say

- The motion is synthetic (idea 118's construction); the drift kind has translation only, no turn.
- The threshold is idea 205's tau 2.5, not tuned for longer motion.
- At 3x the turn reaches about 1.8 radians (0.6 times 3) at the peak of the last full cycle; box growth from turning does not scale linearly with the amplitude.
- A quick run uses 2 meshes, 64 frames and 2 paths; never a result.
