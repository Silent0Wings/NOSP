# 42_recursive_node_wise_beam_search - gate summary (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v24_r16_seed1337_fixed.nospds`  
seeds: [1337, 7]  
held-out views: 6, tree levels: 2  
gate: for every seed: pooled B1 (beam, k = 3, chosen by measured cost) cost / pooled greedy model cost on the held-out views <= 0.98  
PROVISIONAL: the gate's threshold awaits owner confirmation.

**Verdict: FAIL - 0/2 seeds pass**

| seed | b1_k2 / greedy | b2_k2 / greedy | b1_k3 / greedy (GATE) | b2_k3 / greedy | trees traced per view (k=2 / k=3) | views changed from greedy (b1_k2 / b2_k2 / b1_k3 / b2_k3) | degenerate views (greedy / b1_k2 / b2_k2 / b1_k3 / b2_k3) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1337 | 0.98861 | 1.00000 | 0.98861 | 1.00000 | 4.17 / 13.00 | 3 / 0 / 3 / 0 | 3 / 3 / 3 / 3 / 3 |
| 7 | 0.98818 | 0.99468 | 0.98700 | 0.99468 | 2.50 / 6.00 | 1 / 1 / 1 / 1 | 4 / 4 / 4 / 4 / 4 |

Only b1_k3 decides. B1 traces every candidate on the rays it is scored on, so it is an offline method and contains the greedy tree: it cannot lose, and the gate asks for a margin. A view is degenerate when at least one of its splits was refused, or it had none: SAH from that node down.
