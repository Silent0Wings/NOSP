# Failure audit (automatic first pass): 156_structure_walk_time_check (quick)

Verdict: **ERROR** (None / None)  
Detail: command failed with exit 1: C:\Users\Gica\Github_Clones\NOSP-\build-variants\x156\bin\nosp_x156_walk_time.exe selfcheck

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|

| category | seconds | share |
|---|---:|---:|

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
