# Failure audit (automatic first pass): 129_hdc_offset_nonparametric (full)

Verdict: **FAIL** (0 / 2)  
Detail: every arm must satisfy interleaved_pass_all_seeds >= 1 and cap_holdout_eta_min_seed > 0.514: 0/2 pass

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| dataset | 0.0 | 0.0 % | data / inputs |
| predict | 31.6 | 92.4 % | inference (untimed) |
| eval | 2.6 | 7.6 % | other |
| gate | 0.0 | 0.0 % | scoring / report |
| resmlp_reference | 0.0 | 0.0 % | other |

| category | seconds | share |
|---|---:|---:|
| inference (untimed) | 31.6 | 92.4 % |
| other | 2.6 | 7.6 % |
| data / inputs | 0.0 | 0.0 % |
| scoring / report | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
