# Failure audit (automatic first pass): 130_view_param_grid_classifier (quick)

Verdict: **ERROR** (None / None)  
Detail: build-variants/x130/bin/nosp_x130_infer.exe is 69a409deef9a49a93e15d8a2508b45df57187526bbb19f3f0eb7ec07092672e4, pinned 9c8dc9dcc25dd1bd4c4a44c03647e940f4d278d92d2acab60ca82f85ac1bca35

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|

| category | seconds | share |
|---|---:|---:|

## Flags (recorded numbers that need a look)

- **pins** (harness_bug): the run stopped on pins: a provenance problem, not a result

First guess of the cause (not a decision): harness_bug

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
