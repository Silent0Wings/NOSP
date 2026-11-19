# Failure audit (automatic first pass): 120_frustum_early_stop (full)

Verdict: **FAIL** (1 / 3)  
Detail: every tier must satisfy median_ratio_vs_exact < 1 and ci_upper_vs_exact < 1 and median_ratio_vs_hier < 1 and ci_upper_vs_hier < 1: 1/3 pass; REDESIGNED 2026-11-13, owner round 51 item 5 [ambigious] [need revision]; not run, fable re-audit pending (plan_frustum_early_stop.md section 2) (PASS UNEARNED: {"T100k": ["saving"], "T250k": ["saving", "ablation"], "T500k": ["saving"]})

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 0.0 | 0.0 % | build / structure / search |
| tree | 8.7 | 1.0 % | build / structure / search |
| views | 112.6 | 12.8 % | other |
| train | 506.1 | 57.6 % | training |
| probs | 8.3 | 0.9 % | inference (untimed) |
| timing | 242.2 | 27.6 % | timed work (draw / traversal / decision) |
| score | 0.1 | 0.0 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| training | 506.1 | 57.6 % |
| timed work (draw / traversal / decision) | 242.2 | 27.6 % |
| other | 112.6 | 12.8 % |
| build / structure / search | 8.7 | 1.0 % |
| inference (untimed) | 8.3 | 0.9 % |
| scoring / report | 0.1 | 0.0 % |
| data / inputs | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
