# Failure audit (automatic first pass): 124_occlusion_visible_part_lod (quick)

Verdict: **ERROR** (None / None)  
Detail: command failed with exit 2: C:\Users\Gica\Github_Clones\NOSP-\build-variants\x124\bin\nosp_x124_part_lod.exe --self-check

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | - | data / inputs |

| category | seconds | share |
|---|---:|---:|
| data / inputs | 0.0 | - |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
