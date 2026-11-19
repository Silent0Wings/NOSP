# 43_recursive_node_wise_rollback - gate summary (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v240_r64_seed1337_fixed.nospds`  
seeds: [1337, 7, 42]  
held-out views: 60, tree levels: 3  
gate: for every seed: pooled learned-rollback cost / pooled no-rollback cost at depth 3 on the held-out views <= 0.99  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: PASS - 3/3 seeds pass**

| seed | learned / no rollback (GATE) | oracle / no rollback | internal nodes | oracle fired | head fired | both fired | views changed (oracle / learned) | degenerate views (no rollback / oracle / learned) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1337 | 0.97557 | 0.97421 | 418 | 241 | 290 | 200 | 60 / 60 | 2 / 46 / 58 |
| 7 | 0.97659 | 0.97509 | 420 | 244 | 264 | 185 | 60 / 60 | 0 / 40 / 53 |
| 42 | 0.97911 | 0.97679 | 417 | 238 | 288 | 183 | 60 / 60 | 3 / 45 / 51 |

Only learned / no rollback decides. The oracle traces every collapse on the rays it is scored on, so it is offline only and cannot lose. A collapse hands the subtree to SAH; it does not make a leaf of the node. A view is degenerate when a split was refused or it has none left: SAH from that node down.
