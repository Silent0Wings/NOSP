# 38_recursive_node_wise_with_view_selection - gate summary (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v24_r16_seed1337_fixed.nospds`  
seeds: [1337, 7]  
held-out views: 6, tree levels: 3  
gate: for every seed: pooled A1 (select then recurse) cost / pooled A0 (axis-only recursive) cost on the held-out views <= 0.98  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 0/2 seeds pass**

| seed | A1 / A0 (GATE) | A2 / A0 | A1 / A2 (ablation) | best label tree per view / A0 | classifier held-out accuracy | degenerate views A0 / A1 / A2 |
|---:|---:|---:|---:|---:|---:|---:|
| 1337 | 1.00000 | 1.09278 | 0.91509 | 0.91935 | 0.6667 | 6 / 6 / 1 |
| 7 | 1.03068 | 0.98407 | 1.04737 | 0.90471 | 0.8333 | 4 / 4 / 6 |

Only A1 / A0 decides. The rest is reported. A view is degenerate when at least one of its predicted splits was refused, or it had none: SAH from that node down.
