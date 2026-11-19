# Failure audit (automatic first pass): 166_real_scene_harness (full)

Verdict: **PASS** (3 / 3)  
Detail: every scene size must satisfy aa_abs_error <= 0.0025 and aa_halfwidth <= 0.005 and rows_missing == 0: 3/3 pass; MEASUREMENT ONLY, PROPOSED (not declared; the owner confirms). The decision is the timing's usability (A/A control, every row present), never a verdict on a method. It names the strongest baseline per size.

no breakdown.json (required for new ideas: tools/runq/breakdown.py)
## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.1 | 0.0 % | data / inputs |
| tool | 1.5 | 0.2 % | build / structure / search |
| scene | 0.1 | 0.0 % | data / inputs |
| paths | 175.1 | 23.9 % | other |
| estimate | 0.0 | 0.0 % | other |
| timing | 554.1 | 75.6 % | timed work (draw / traversal / decision) |
| score | 1.7 | 0.2 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 554.1 | 75.6 % |
| other | 175.1 | 23.9 % |
| scoring / report | 1.7 | 0.2 % |
| build / structure / search | 1.5 | 0.2 % |
| data / inputs | 0.2 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
