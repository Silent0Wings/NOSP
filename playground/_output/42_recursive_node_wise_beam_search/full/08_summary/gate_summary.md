# 42_recursive_node_wise_beam_search - gate summary (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v240_r64_seed1337_fixed.nospds`  
seeds: [1337, 7, 42]  
held-out views: 60, tree levels: 2  
gate: for every seed: pooled B1 (beam, k = 3, chosen by measured cost) cost / pooled greedy model cost on the held-out views <= 0.98  
PROVISIONAL: the gate's threshold awaits owner confirmation.

**Verdict: FAIL - 0/3 seeds pass**

| seed | b1_k2 / greedy | b2_k2 / greedy | b1_k3 / greedy (GATE) | b2_k3 / greedy | trees traced per view (k=2 / k=3) | views changed from greedy (b1_k2 / b2_k2 / b1_k3 / b2_k3) | degenerate views (greedy / b1_k2 / b2_k2 / b1_k3 / b2_k3) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1337 | 0.98661 | 1.00153 | 0.98476 | 1.00153 | 8.00 / 27.00 | 46 / 9 / 52 / 9 | 0 / 0 / 0 / 0 / 0 |
| 7 | 0.99193 | 1.00111 | 0.99052 | 1.00111 | 8.00 / 27.00 | 49 / 6 / 53 / 6 | 0 / 0 / 0 / 0 / 0 |
| 42 | 0.98958 | 1.00037 | 0.98799 | 1.00037 | 8.00 / 27.00 | 50 / 5 / 53 / 5 | 0 / 0 / 0 / 0 / 0 |

Only b1_k3 decides. B1 traces every candidate on the rays it is scored on, so it is an offline method and contains the greedy tree: it cannot lose, and the gate asks for a margin. A view is degenerate when at least one of its splits was refused, or it had none: SAH from that node down.
