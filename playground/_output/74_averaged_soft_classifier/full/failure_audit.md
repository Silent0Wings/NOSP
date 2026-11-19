# Failure audit (automatic first pass): 74_averaged_soft_classifier (full)

Verdict: **FAIL** (8 / 9)  
Detail: every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and panel_beaten_fraction > 0.5: 8/9 pass; Gate declared before any code or run (.ignore/implementation/plan_enhance_top_ideas.md section 2)

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| build | 2.3 | 0.1 % | build / structure / search |
| measure | 835.8 | 26.6 % | timed work (draw / traversal / decision) |
| train | 2095.6 | 66.7 % | training |
| score | 208.9 | 6.6 % | scoring / report |
| summary | 0.4 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| training | 2095.6 | 66.7 % |
| timed work (draw / traversal / decision) | 835.8 | 26.6 % |
| scoring / report | 209.3 | 6.7 % |
| build / structure / search | 2.3 | 0.1 % |

## Flags (recorded numbers that need a look)

- **seeds_identical** (harness_bug): 5 metric(s) are identical across every seed (e.g. `tau_crytek_sponza`): the seed may not reach the method (or the method has no randomness; then it is fine)

First guess of the cause (not a decision): harness_bug

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
