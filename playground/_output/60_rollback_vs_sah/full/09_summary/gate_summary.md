# 60_rollback_vs_sah - gate summary (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1024_r64_seed1337_fixed.nospds`  
seeds: [1337, 7, 42]  
held-out views: 256, tree levels: 3  
gate: for every seed: pooled learned-rollback cost / pooled SAH cost at depth 3 on the held-out views <= 0.99  
gate declared under owner round 7 (owner_decisions.md, round 7 confirmation-idea gates, item 2).

**Verdict: FAIL - 0/3 seeds pass**

| seed | learned / SAH (GATE) | learned / no rollback | SAH / no rollback (fixed collapse-the-root rule) | oracle / no rollback | internal nodes | oracle fired | head fired | both fired | views changed (oracle / learned) | degenerate views (no rollback / oracle / learned) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1337 | 1.00000 | 0.97502 | 0.97502 | 0.97397 | 1787 | 1072 | 1244 | 882 | 256 / 256 | 5 / 201 / 256 |
| 7 | 0.99969 | 0.97662 | 0.97692 | 0.97543 | 1787 | 1040 | 1249 | 863 | 256 / 256 | 5 / 189 / 237 |
| 42 | 0.99986 | 0.97326 | 0.97339 | 0.97218 | 1786 | 1126 | 1398 | 997 | 256 / 256 | 6 / 202 / 242 |

Only learned / SAH decides (SAH as nosp_pred_eval rebuilds it on the same views and rays). learned / no rollback is idea 43's criterion, reported.  The oracle traces every collapse on the rays it is scored on, so it is offline only and cannot lose. A collapse hands the subtree to SAH; it does not make a leaf of the node. A view is degenerate when a split was refused or it has none left: SAH from that node down.
