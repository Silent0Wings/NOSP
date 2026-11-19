# Failure audit (automatic first pass): 155_pooled_mask_vs_whole_mesh (full)

Verdict: **FAIL** (0 / 3)  
Detail: every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1 and median_ratio_vs_fixed_mask < 1 and ci_upper_vs_fixed_mask < 1 and median_ratio_vs_gpu_cull < 1 and ci_upper_vs_gpu_cull < 1: 0/3 pass; DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138): the standard gate. Built 2026-11-18 from the owner's choice 'Yes, pooled-only variant' (owner_decisions item 111). The strongest baseline is the whole mesh or idea 125's fixed mask or the live GPU cull, whichever is fastest: each is gated (plan section 2).

no breakdown.json (required for new ideas: tools/runq/breakdown.py)
## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.2 | 0.0 % | data / inputs |
| tool | 2.5 | 0.0 % | build / structure / search |
| estimate | 0.0 | 0.0 % | other |
| tree | 0.9 | 0.0 % | build / structure / search |
| pool | 14.1 | 0.2 % | other |
| fixed | 0.1 | 0.0 % | other |
| holes | 0.2 | 0.0 % | other |
| paths | 0.3 | 0.0 % | other |
| timing | 5675.6 | 99.7 % | timed work (draw / traversal / decision) |
| score | 1.0 | 0.0 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 5675.6 | 99.7 % |
| other | 14.7 | 0.3 % |
| build / structure / search | 3.4 | 0.1 % |
| scoring / report | 1.0 | 0.0 % |
| data / inputs | 0.2 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
