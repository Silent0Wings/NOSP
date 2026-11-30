# 214_growth_rule_longer_motion - summary (quick run)

gate: Idea 214 validity gate (measurement only). Validity: on every mesh and motion kind of the run, the pinned tool, trees and groups tables are unchanged, and each timed file has the header and the row count the design states. The time, SAH, rebuild and phase numbers are reported and never decide the verdict; a failed A/A control ends the run INCOMPLETE.

MEASUREMENT ONLY. PASS means the measurement is valid, never that a rule is faster, lighter or better in quality (decided by a stand-in reader in the owner's absence, 2026-11-27).

Decision: PASS (every run must satisfy pins_match == 1 and rows_complete == 1: 1/1 pass).

This is a measurement. The numbers below are reported and never decide; PASS means the measurement is valid.

Meshes: 2 of idea 205's test meshes (F1_T100k_1, F1_T100k_2), read by idea 205's gate before; paths: 2 seeded paths per mesh and kind; frames: 64 (bins use 1-based frame numbers; the tool's frame column is 0-based). Arms: the engine rule (baseline), growth:2.5 (idea 205's tau, frozen), never rebuilding (always_refit) and interval:8 (reported only).

## Motion kind: drift

Group boxes move away and never return: the moving slab is translated along its own direction at winner 205's first-frame speed (shift x scene size x 2 pi / 32 frames, the same for every frame count), so the displacement grows linearly: about 7.9 scene sizes over 400 frames.

### SAH sum against the engine rule, per frame bin (pooled over meshes and paths)

| frames (1-based) | growth / engine | never rebuilding / engine | interval 8 / engine | rebuilt subtrees per frame: engine | growth | never rebuilding |
|---|---:|---:|---:|---:|---:|---:|
| 1-32 (32 frames) | 1.2400 | 1.6921 | 0.9903 | 0.1016 | 0.5859 | 0.0000 |
| 33-100 (32 frames) | 1.1161 | 4.5614 | 0.9807 | 0.0703 | 0.3516 | 0.0000 |
| 101-200 (0 frames) | n/a | n/a | n/a | n/a | n/a | n/a |
| 201-400 (0 frames) | n/a | n/a | n/a | n/a | n/a | n/a |
| all | 1.1690 | 3.3364 | 0.9848 | 0.0859 | 0.4688 | 0.0000 |

Never rebuilding: SAH ratio 1.6921 in bin 1-32 and 4.5614 in bin 33-100, so it keeps rising over the run. The growth rule is within 5 % in bins: none; above it in bins: 1-32, 33-100.

### Update time against the engine rule (pooled over meshes and paths; 95 % range by bootstrap over whole paths)

| arm | time / engine | 95 % range |
|---|---:|---:|
| growth | 0.6853 | 0.6666 to 0.7037 (bootstrap over 2 paths) |
| always_refit | 0.1906 | 0.1828 to 0.1982 (bootstrap over 2 paths) |
| interval_8 | 1.3121 | 1.2934 to 1.3311 (bootstrap over 2 paths) |

A/A control (engine rule timed twice): ratio 1.0066, half-width 0.0079 (limits 1.5 %; bootstrap over 2 paths).

Per mesh, growth / engine time and never rebuilding / engine time: F1_T100k_1 0.7742 and 0.2059; F1_T100k_2 0.6168 and 0.1788

Time per frame, microseconds (whole-path blocks divided by K times frames): baseline 55.9335, growth 38.3311, always_refit 10.6586

### Time by part per frame (profile pass, microseconds and share of the frame)

| arm | the refit | the SAH sum | the feature build | the network inference | the root choice | the subtree rebuilds | the second refit | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 12.69 us (22 %) | 2.91 us (5 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 41.04 us (71 %) | 1.02 us (2 %) | 0.03 us (0 %) | 57.69 us |
| growth | 11.20 us (29 %) | 0.10 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.07 us (0 %) | 23.16 us (60 %) | 4.12 us (11 %) | 0.03 us (0 %) | 38.68 us |

The largest part of the engine rule's frame is the subtree rebuilds (41.04 us, 71 % of the frame). The largest part of the growth rule's frame is the subtree rebuilds (23.16 us, 60 % of the frame).

a model, not a measurement: the rule pays when the traversal time per frame is below 104.1 us (17.6 us saved per frame, divided by the tree's SAH excess of 16.9 %).

## Motion kind: growing

Idea 205's sine motion repeated in 32-frame cycles (as idea 205; the last cycle may be partial). The amplitude grows linearly per full cycle from 1x (first cycle) to 3x (last full cycle; a partial cycle keeps that amplitude). Every cycle starts and ends at the input boxes.

### SAH sum against the engine rule, per frame bin (pooled over meshes and paths)

| frames (1-based) | growth / engine | never rebuilding / engine | interval 8 / engine | rebuilt subtrees per frame: engine | growth | never rebuilding |
|---|---:|---:|---:|---:|---:|---:|
| 1-32 (32 frames) | 1.0384 | 1.1129 | 0.9911 | 0.0625 | 0.2266 | 0.0000 |
| 33-100 (32 frames) | 1.0785 | 2.0228 | 1.1412 | 0.1250 | 0.4141 | 0.0000 |
| 101-200 (0 frames) | n/a | n/a | n/a | n/a | n/a | n/a |
| 201-400 (0 frames) | n/a | n/a | n/a | n/a | n/a | n/a |
| all | 1.0604 | 1.6120 | 1.0734 | 0.0938 | 0.3203 | 0.0000 |
### Per cycle (growing kind: cycles of the config's cycle_frames; the last one may be partial)

| cycle | frames (1-based) | amplitude | growth / engine SAH | never rebuilding / engine SAH | rebuilt per frame: engine | growth | never rebuilding |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | 1-32 (32 frames) | 1.00x | 1.0384 | 1.1129 | 0.0625 | 0.2266 | 0.0000 |
| 2 | 33-64 (32 frames) | 3.00x | 1.0785 | 2.0228 | 0.1250 | 0.4141 | 0.0000 |


Never rebuilding: SAH ratio 1.1129 in bin 1-32 and 2.0228 in bin 33-100, so it keeps rising over the run. The growth rule is within 5 % in bins: 1-32; above it in bins: 33-100.

### Update time against the engine rule (pooled over meshes and paths; 95 % range by bootstrap over whole paths)

| arm | time / engine | 95 % range |
|---|---:|---:|
| growth | 0.3792 | 0.3358 to 0.4231 (bootstrap over 2 paths) |
| always_refit | 0.1678 | 0.1624 to 0.1731 (bootstrap over 2 paths) |
| interval_8 | 1.1787 | 1.1578 to 1.1999 (bootstrap over 2 paths) |

A/A control (engine rule timed twice): ratio 0.9961, half-width 0.0120 (limits 1.5 %; bootstrap over 2 paths).

Per mesh, growth / engine time and never rebuilding / engine time: F1_T100k_1 0.5954 and 0.2603; F1_T100k_2 0.2833 and 0.1268

Time per frame, microseconds (whole-path blocks divided by K times frames): baseline 62.0012, growth 23.5119, always_refit 10.4041

### Time by part per frame (profile pass, microseconds and share of the frame)

| arm | the refit | the SAH sum | the feature build | the network inference | the root choice | the subtree rebuilds | the second refit | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 15.57 us (23 %) | 3.09 us (5 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 46.88 us (70 %) | 1.19 us (2 %) | 0.03 us (0 %) | 66.76 us |
| growth | 11.22 us (46 %) | 0.10 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.06 us (0 %) | 10.63 us (43 %) | 2.48 us (10 %) | 0.03 us (0 %) | 24.52 us |

The largest part of the engine rule's frame is the subtree rebuilds (46.88 us, 70 % of the frame). The largest part of the growth rule's frame is the refit (11.22 us, 46 % of the frame).

a model, not a measurement: the rule pays when the traversal time per frame is below 637.0 us (38.5 us saved per frame, divided by the tree's SAH excess of 6.0 %).

## Notes from the scores

- none

## Elapsed time per stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.0 |
| motion | 0.1 |
| timing | 7.5 |
| score | 0.0 |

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
