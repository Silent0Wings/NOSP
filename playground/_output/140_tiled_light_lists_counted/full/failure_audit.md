# Failure audit (automatic first pass): 140_tiled_light_lists_counted (full)

Verdict: **PASS** (3 / 3)  
Detail: every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 3/3 pass; COPIED from idea 106 2026-11-16 (owner request: does 106's gate survive with inference counted); the owner's to confirm; the counted line (inference or lookup + learned build vs exact build) is reported beside it, never gated (plan_tiled_light_lists_counted.md section 2)

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.4 | 0.0 % | data / inputs |
| tool | 0.1 | 0.0 % | build / structure / search |
| train | 203.0 | 13.9 % | training |
| export | 2.6 | 0.2 % | other |
| calibrate | 102.3 | 7.0 % | training |
| table | 158.2 | 10.9 % | build / structure / search |
| threads | 12.6 | 0.9 % | other |
| time | 973.9 | 66.9 % | timed work (draw / traversal / decision) |
| verify | 2.5 | 0.2 % | other |
| score | 0.4 | 0.0 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 973.9 | 66.9 % |
| training | 305.3 | 21.0 % |
| build / structure / search | 158.3 | 10.9 % |
| other | 17.7 | 1.2 % |
| data / inputs | 0.4 | 0.0 % |
| scoring / report | 0.4 | 0.0 % |

## Flags (recorded numbers that need a look)

- **counted_loss** (inference): `counted_ratio_fp32_T100k` = 3.3741 (> 1: slower than the baseline once the decision / inference cost is counted)
- **counted_loss** (inference): `counted_ratio_fp16_T100k` = 3.4468 (> 1: slower than the baseline once the decision / inference cost is counted)
- **counted_loss** (inference): `counted_ratio_int8_T100k` = 2.4499 (> 1: slower than the baseline once the decision / inference cost is counted)
- **counted_loss** (inference): `counted_ratio_small_T100k` = 1.0309 (> 1: slower than the baseline once the decision / inference cost is counted)
- **counted_loss** (inference): `counted_ratio_fp32_T250k` = 3.4127 (> 1: slower than the baseline once the decision / inference cost is counted)
- **counted_loss** (inference): `counted_ratio_fp16_T250k` = 3.4769 (> 1: slower than the baseline once the decision / inference cost is counted)
- **counted_loss** (inference): `counted_ratio_int8_T250k` = 2.4674 (> 1: slower than the baseline once the decision / inference cost is counted)
- **counted_loss** (inference): `counted_ratio_small_T250k` = 1.0491 (> 1: slower than the baseline once the decision / inference cost is counted)
- **counted_loss** (inference): `counted_ratio_fp32_T500k` = 3.3541 (> 1: slower than the baseline once the decision / inference cost is counted)
- **counted_loss** (inference): `counted_ratio_fp16_T500k` = 3.4307 (> 1: slower than the baseline once the decision / inference cost is counted)
- **counted_loss** (inference): `counted_ratio_int8_T500k` = 2.4452 (> 1: slower than the baseline once the decision / inference cost is counted)
- **counted_loss** (inference): `counted_ratio_small_T500k` = 1.0542 (> 1: slower than the baseline once the decision / inference cost is counted)

First guess of the cause (not a decision): inference

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
