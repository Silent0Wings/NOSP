# Failure audit (automatic first pass): 126_free_view_predictive_masks (quick)

Verdict: **ERROR** (None / None)  
Detail: command failed with exit 2: C:\Users\Gica\Github_Clones\NOSP-\build-variants\x126\bin\nosp_x126_free_view.exe --mesh C:\Users\Gica\Github_Clones\NOSP-\playground\_output\95_occlusion_mesh_size_tiers\quick\04_merge\quick_pair.obj --mode time --groups C:\Users\Gica\Github_Clones\NOSP-\playground\_output\95_occlusion_mesh_size_tiers\quick\07_prepare\quick_pair\groups.csv --tree C:\Users\Gica\Github_Clones\NOSP-\playground\_output\126_free_view_predictive_masks\quick\03_tree\quick_pair\tree.csv --tri-order C:\Users\Gica\Github_Clones\NOSP-\playground\_output\126_free_view_predictive_masks\quick\03

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 0.1 | 1.9 % | build / structure / search |
| tree | 0.1 | 1.9 % | build / structure / search |
| poses | 0.0 | 0.0 % | data / inputs |
| labels | 1.8 | 34.0 % | data / inputs |
| buckets | 0.0 | 0.0 % | other |
| train | 3.3 | 62.3 % | training |
| guard | 0.0 | 0.0 % | other |
| estimate | 0.0 | 0.0 % | other |

| category | seconds | share |
|---|---:|---:|
| training | 3.3 | 62.3 % |
| data / inputs | 1.8 | 34.0 % |
| build / structure / search | 0.2 | 3.8 % |
| other | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
