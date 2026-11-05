# 43_recursive_node_wise_rollback - pre-check (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v240_r64_seed1337_fixed.nospds`  
training views: 180, depth 3  

| seed | collapses kept / internal nodes tested | firing rate | oracle gain | kept at depth 0 / 1 / 2 |
|---:|---:|---:|---:|---:|
| 1337 | 792 / 1260 | 0.62857 | 0.03219 | 143 / 243 / 406 |
| 7 | 811 / 1255 | 0.64622 | 0.02939 | 136 / 224 / 451 |
| 42 | 869 / 1257 | 0.69133 | 0.03177 | 143 / 238 / 488 |

**Every seed must reach a firing rate of 0.05 and an oracle gain of 0.01.** These trees come from the views their model trained on, and each test retraces the whole view with that subtree handed to SAH.
