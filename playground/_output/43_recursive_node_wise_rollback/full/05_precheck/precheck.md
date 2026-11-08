# 43_recursive_node_wise_rollback - pre-check (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v240_r64_seed1337_fixed.nospds`  
training views: 180, depth 3  

| seed | collapses kept / internal nodes tested | firing rate | oracle gain | kept at depth 0 / 1 / 2 |
|---:|---:|---:|---:|---:|
| 1337 | 759 / 1259 | 0.60286 | 0.02669 | 143 / 218 / 398 |
| 7 | 775 / 1256 | 0.61704 | 0.02473 | 135 / 218 / 422 |
| 42 | 795 / 1254 | 0.63397 | 0.02649 | 144 / 213 / 438 |

**Every seed must reach a firing rate of 0.05 and an oracle gain of 0.01.** These trees come from the views their model trained on, and each test retraces the whole view with that subtree handed to SAH.
