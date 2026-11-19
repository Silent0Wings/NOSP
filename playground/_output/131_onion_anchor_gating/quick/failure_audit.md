# Failure audit (automatic first pass): 131_onion_anchor_gating (quick)

Verdict: **ERROR** (None / None)  
Detail: integrity BROKEN: verdict-matches-gate: decides with a direct ctx.decide(...) instead of GateSpec.evaluate + ctx.decide_gate

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|

| category | seconds | share |
|---|---:|---:|

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
