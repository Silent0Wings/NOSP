# Failure audit (automatic first pass): 162_shadow_caster_table_tuned_baseline (quick)

Verdict: **ERROR** (None / None)  
Detail: command failed with exit 2: C:\Users\Gica\Github_Clones\NOSP-\build-variants\x162\bin\nosp_x162_shadow_table.exe --mode draw --mesh C:\Users\Gica\Github_Clones\NOSP-\playground\_output\95_occlusion_mesh_size_tiers\full\04_merge\T100k_1.obj --group-of C:\Users\Gica\Github_Clones\NOSP-\playground\_output\109_shadow_caster_culling\full\03_tree\T100k_1\groups_group_of.bin --lights C:\Users\Gica\Github_Clones\NOSP-\playground\_output\162_shadow_caster_table_tuned_baseline\quick\01_source\T100k_1\heldout_lights_quick.csv --rig 1.04999995,0.5,0.490914166 --fovy 30.0 --map 1024 --near 0.0610048785 --f

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 0.3 | 6.5 % | build / structure / search |
| room | 2.3 | 50.0 % | other |
| estimate | 0.0 | 0.0 % | other |
| poses | 0.1 | 2.2 % | data / inputs |
| labels | 1.7 | 37.0 % | data / inputs |
| table | 0.2 | 4.3 % | build / structure / search |

| category | seconds | share |
|---|---:|---:|
| other | 2.3 | 50.0 % |
| data / inputs | 1.8 | 39.1 % |
| build / structure / search | 0.5 | 10.9 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
