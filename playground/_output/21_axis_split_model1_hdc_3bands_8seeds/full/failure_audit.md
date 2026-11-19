# Failure audit (automatic first pass): 21_axis_split_model1_hdc_3bands_8seeds (full)

Verdict: **FAIL** (7 / 8)  
Detail: every seed must satisfy interleaved_pass >= 1 and cap_holdout_eta_pooled > 0.514: 7/8 pass; seed 1337: interleaved pass 0, cap eta 0.3892; seed 2024: interleaved pass 1, cap eta 0.7851; seed 7: interleaved pass 1, cap eta 0.6367; seed 11: interleaved pass 1, cap eta 0.8090; seed 23: interleaved pass 1, cap eta 0.8480; seed 42: interleaved pass 1, cap eta 0.7001; seed 99: interleaved pass 1, cap eta 0.6757; seed 314: interleaved pass 1, cap eta 0.7002

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| dataset | 0.0 | 0.0 % | data / inputs |
| audit | 0.3 | 0.0 % | other |
| train | 1098.5 | 82.0 % | training |
| export | 17.1 | 1.3 % | other |
| provenance | 0.0 | 0.0 % | other |
| eval | 1.1 | 0.1 % | other |
| summary | 0.0 | 0.0 % | scoring / report |
| knn_baseline | 1.1 | 0.1 % | other |
| direction_encoding | 222.2 | 16.6 % | other |

| category | seconds | share |
|---|---:|---:|
| training | 1098.5 | 82.0 % |
| other | 241.8 | 18.0 % |
| data / inputs | 0.0 | 0.0 % |
| scoring / report | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
