# 60_rollback_vs_sah - gate summary (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v24_r16_seed1337_fixed.nospds`  
seeds: [1337, 7]  
held-out views: 6, tree levels: 3  
gate: for every seed: pooled learned-rollback cost / pooled SAH cost at depth 3 on the held-out views <= 0.99  
gate declared under owner round 7 (owner_decisions.md, round 7 confirmation-idea gates, item 2).

**Verdict: FAIL - 0/2 seeds pass**

| seed | learned / SAH (GATE) | learned / no rollback | SAH / no rollback (fixed collapse-the-root rule) | oracle / no rollback | internal nodes | oracle fired | head fired | both fired | views changed (oracle / learned) | degenerate views (no rollback / oracle / learned) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1337 | 1.00440 | 0.99144 | 0.98710 | 0.98439 | 14 | 6 | 11 | 5 | 3 / 3 | 3 / 4 / 3 |
| 7 | 1.00000 | 0.99665 | 0.99665 | 0.97868 | 8 | 6 | 8 | 6 | 2 / 2 | 4 / 5 / 6 |

Only learned / SAH decides (SAH as nosp_pred_eval rebuilds it on the same views and rays). learned / no rollback is idea 43's criterion, reported.  The oracle traces every collapse on the rays it is scored on, so it is offline only and cannot lose. A collapse hands the subtree to SAH; it does not make a leaf of the node. A view is degenerate when a split was refused or it has none left: SAH from that node down.
