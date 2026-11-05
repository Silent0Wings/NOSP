# 43_recursive_node_wise_rollback - gate summary (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v24_r16_seed1337_fixed.nospds`  
seeds: [1337, 7]  
held-out views: 6, tree levels: 3  
gate: for every seed: pooled learned-rollback cost / pooled no-rollback cost at depth 3 on the held-out views <= 0.99  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 0/2 seeds pass**

| seed | learned / no rollback (GATE) | oracle / no rollback | internal nodes | oracle fired | head fired | both fired | views changed (oracle / learned) | degenerate views (no rollback / oracle / learned) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1337 | 0.99144 | 0.98439 | 14 | 6 | 11 | 5 | 3 / 3 | 3 / 4 / 3 |
| 7 | 0.99665 | 0.97868 | 8 | 6 | 8 | 6 | 2 / 2 | 4 / 5 / 6 |

Only learned / no rollback decides. The oracle traces every collapse on the rays it is scored on, so it is offline only and cannot lose. A collapse hands the subtree to SAH; it does not make a leaf of the node. A view is degenerate when a split was refused or it has none left: SAH from that node down.
