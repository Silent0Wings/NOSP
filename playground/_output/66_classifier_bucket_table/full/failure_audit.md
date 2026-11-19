# Failure audit (automatic first pass): 66_classifier_bucket_table (full)

Verdict: **FAIL** (2 / 3)  
Detail: every mesh must satisfy ratio_vs_sah < 1 and ratio_vs_sah_ci_upper < 1: 2/3 pass; table / SAH worst seed per mesh: bunny 0.99894; dragon_res4 0.97217; dragon_res3 0.98995; Gate fixed in .ignore/implementation/plan_merge_ideas_66_70.md, section 66, before any run

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| dataset | 0.0 | 0.0 % | data / inputs |
| prepare | 0.2 | 0.0 % | other |
| train | 124.9 | 17.3 % | training |
| picks | 1.6 | 0.2 % | other |
| tables | 0.1 | 0.0 % | build / structure / search |
| score | 594.1 | 82.4 % | scoring / report |
| summary | 0.3 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| scoring / report | 594.4 | 82.4 % |
| training | 124.9 | 17.3 % |
| other | 1.8 | 0.2 % |
| build / structure / search | 0.1 | 0.0 % |
| data / inputs | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- **seeds_identical** (harness_bug): 6 metric(s) are identical across every seed (e.g. `empty_cells_bunny_cap_holdout`): the seed may not reach the method (or the method has no randomness; then it is fine)

First guess of the cause (not a decision): harness_bug

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
