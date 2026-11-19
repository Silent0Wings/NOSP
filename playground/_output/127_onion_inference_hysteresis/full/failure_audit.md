# Failure audit (automatic first pass): 127_onion_inference_hysteresis (full)

Verdict: **INCOMPLETE** (None / None)  
Detail: degenerate envelopes, timing not run: node_100|T100k_3|1337 DEGENERATE_NEVER_REUSES; node_100|T100k_3|2024 DEGENERATE_NEVER_REUSES; node_100|T100k_3|7 DEGENERATE_NEVER_REUSES; node_100|T100k_1|7 DEGENERATE_NEVER_REUSES; node_100|T100k_2|1337 DEGENERATE_NEVER_REUSES; node_100|T100k_2|2024 DEGENERATE_NEVER_REUSES; node_100|T100k_2|7 DEGENERATE_NEVER_REUSES; node_100|T250k_3|1337 DEGENERATE_NEVER_REUSES; node_100|T250k_3|2024 DEGENERATE_NEVER_REUSES; node_100|T250k_3|7 DEGENERATE_NEVER_REUSES; node_100|T250k_2|1337 DEGENERATE_NEVER_REUSES; node_100|T250k_2|2024 DEGENERATE_NEVER_REUSES; node_100|T

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 0.2 | 0.0 % | build / structure / search |
| paths | 1.7 | 0.1 % | other |
| reference | 1045.1 | 63.1 % | other |
| calibrate | 610.1 | 36.8 % | training |

| category | seconds | share |
|---|---:|---:|
| other | 1046.8 | 63.2 % |
| training | 610.1 | 36.8 % |
| build / structure / search | 0.2 | 0.0 % |
| data / inputs | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- **degenerate** (training_data): the network's output does not depend on the view (degenerate): training or labels

First guess of the cause (not a decision): training_data

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
