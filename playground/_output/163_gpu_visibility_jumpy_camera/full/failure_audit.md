# Failure audit (automatic first pass): 163_gpu_visibility_jumpy_camera (full)

Verdict: **PASS** (3 / 3)  
Detail: every size tier must satisfy aa_abs_error <= 0.0025 and aa_halfwidth <= 0.005 and rows_missing == 0: 3/3 pass; MEASUREMENT ONLY, no pass or fail (owner, multiple choice, 2026-11-18, owner_decisions items 138 and 139). The decision below is the usability of the timing (A/A control, every row present), never a verdict on a cache.

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.1 | 0.0 % | data / inputs |
| tool | 6.4 | 0.1 % | build / structure / search |
| paths | 20.9 | 0.2 % | other |
| estimate | 0.0 | 0.0 % | other |
| timing | 11515.1 | 99.7 % | timed work (draw / traversal / decision) |
| score | 3.1 | 0.0 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 11515.1 | 99.7 % |
| other | 20.9 | 0.2 % |
| build / structure / search | 6.4 | 0.1 % |
| scoring / report | 3.1 | 0.0 % |
| data / inputs | 0.1 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
