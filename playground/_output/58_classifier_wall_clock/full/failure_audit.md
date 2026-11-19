# Failure audit (automatic first pass): 58_classifier_wall_clock (full)

Verdict: **FAIL** (0 / 3)  
Detail: every seed must satisfy ratio_vs_sah < 1 and ratio_vs_sah_ci_upper < 1 and ratio_vs_constant_ci_upper < 1: 0/3 pass; wall-clock classifier / SAH: 1337 0.9993; 7 0.9943; 42 1.0046. Owner's outcome for FAIL: the classifier line closes; idea 56 stays a proxy-only PASS. Gate, timing and outcomes declared by the owner on 2026-11-06 (owner_decisions.md, 'Owner decisions, round 2' items 1-2 and 'round 4' item 3), before any code or run

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| inputs | 1.0 | 0.2 % | data / inputs |
| inference | 0.4 | 0.1 % | inference (untimed) |
| timing | 474.5 | 99.7 % | timed work (draw / traversal / decision) |
| summary | 0.2 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 474.5 | 99.7 % |
| data / inputs | 1.0 | 0.2 % |
| inference (untimed) | 0.4 | 0.1 % |
| scoring / report | 0.2 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
