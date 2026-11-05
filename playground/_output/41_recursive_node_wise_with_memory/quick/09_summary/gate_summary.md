# 41_recursive_node_wise_with_memory - gate summary (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v24_r16_seed1337_fixed.nospds`  
seeds: [1337, 7]  
held-out views: 6, tree levels: 3  
gate: for every seed: pooled M2 (parent prediction + geometric residual) cost / pooled M0 (hidden state only) cost at depth 3 on the held-out views <= 0.99  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 0/2 seeds pass**

| seed | M2 / M0 (GATE) | M1 / M0 | M3 / M0 (upper bound) | label tree / M0 | degenerate views M0 / M1 / M2 / M3 |
|---:|---:|---:|---:|---:|---:|
| 1337 | 1.02070 | 1.02166 | 1.05069 | 0.89517 | 3 / 0 / 0 / 0 |
| 7 | 0.99871 | 0.95087 | 1.01344 | 0.87395 | 1 / 0 / 0 / 1 |

Only M2 / M0 decides. The rest is reported. A view is degenerate when at least one of its predicted splits was refused, or it had none: SAH from that node down.
