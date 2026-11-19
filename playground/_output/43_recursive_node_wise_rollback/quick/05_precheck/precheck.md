# 43_recursive_node_wise_rollback - pre-check (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v24_r16_seed1337_fixed.nospds`  
training views: 18, depth 3  

| seed | collapses kept / internal nodes tested | firing rate | oracle gain | kept at depth 0 / 1 / 2 |
|---:|---:|---:|---:|---:|
| 1337 | 7 / 14 | 0.50000 | 0.00235 | 0 / 2 / 5 |
| 7 | 36 / 51 | 0.70588 | 0.04182 | 11 / 14 / 11 |

**Every seed must reach a firing rate of 0.05 and an oracle gain of 0.01.** These trees come from the views their model trained on, and each test retraces the whole view with that subtree handed to SAH.
