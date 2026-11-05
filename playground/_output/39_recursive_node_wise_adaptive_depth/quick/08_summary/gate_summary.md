# 39_recursive_node_wise_adaptive_depth - gate summary (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v24_r16_seed1337_fixed.nospds`  
seeds: [1337, 7]  
held-out views: 6, node caps: [7, 15], levels up to 4  
gate: for every seed: pooled adaptive-depth cost / pooled fixed-depth cost at equal total node count on the held-out views <= 0.98  
The gate reads the cap of 15 nodes. PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 0/2 seeds pass**

| seed | node cap | adaptive / fixed | best label shape per view / fixed | mean splits fixed / adaptive | views past depth 3 | whole-BVH nodes adaptive / fixed | refused splits fixed / adaptive |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1337 | 7 | 1.01421 | 0.92362 | 0.00 / 1.17 | 0 | 1.00286 | 0 / 0 |
| 1337 | 15 (GATE) | 1.02264 | 0.90076 | 0.00 / 2.50 | 2 | 1.00439 | 0 / 0 |
| 7 | 7 | 1.02474 | 0.92315 | 0.83 / 2.50 | 0 | 1.00305 | 0 / 0 |
| 7 | 15 (GATE) | 1.04107 | 0.88641 | 1.67 / 5.50 | 3 | 1.00703 | 0 / 0 |

Only the gate row decides; the rest is reported. A cap counts the nodes of the predicted tree. Below it both arms build with SAH, and that is what the whole-BVH column measures.
