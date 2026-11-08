# 60_rollback_vs_sah - pre-check (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1024_r64_seed1337_fixed.nospds`  
training views: 768, depth 3  

| seed | collapses kept / internal nodes tested | firing rate | oracle gain | kept at depth 0 / 1 / 2 |
|---:|---:|---:|---:|---:|
| 1337 | 3223 / 5360 | 0.60131 | 0.02617 | 627 / 895 / 1701 |
| 7 | 3241 / 5359 | 0.60478 | 0.02466 | 578 / 928 / 1735 |
| 42 | 3397 / 5357 | 0.63412 | 0.02699 | 619 / 938 / 1840 |

**Every seed must reach a firing rate of 0.05 and an oracle gain of 0.01.** These trees come from the views their model trained on, and each test retraces the whole view with that subtree handed to SAH.
