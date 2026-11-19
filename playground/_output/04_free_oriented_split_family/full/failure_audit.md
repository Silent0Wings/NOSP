# Failure audit (automatic first pass): 04_free_oriented_split_family (full)

Verdict: **FAIL** (None / None)  
Detail: stopped early: G1: mean free-oriented headroom 0.969 % < 1.0 %; nothing to learn

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| dataset | 0.0 | 0.0 % | data / inputs |
| ordering_residual | 29.2 | 99.7 % | other |
| audit | 0.1 | 0.3 % | other |

| category | seconds | share |
|---|---:|---:|
| other | 29.3 | 100.0 % |
| data / inputs | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- **low_headroom** (no_headroom): `g1_mean_headroom_pct` = 0.97 %: even a perfect choice gains little; check it exceeds the gate
- **low_headroom** (no_headroom): `g1_pooled_headroom_pct` = 1.22 %: even a perfect choice gains little; check it exceeds the gate

First guess of the cause (not a decision): no_headroom

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
