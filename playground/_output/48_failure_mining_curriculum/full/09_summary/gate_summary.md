# 48_failure_mining_curriculum - gate summary (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v240_r64_seed1337_fixed.nospds`  
seeds: [1337, 7, 42]  
held-out views: 60 (worst decile: 6), predicted levels: 2  
training views: 180, folds: 5, weight cap: 3.0  
gate: for every seed: pooled curriculum cost / pooled control cost on the held-out views <= 0.99, and pooled worst-decile curriculum cost / pooled worst-decile control cost <= 0.97  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 0/3 seeds pass**

| seed | curriculum / control (GATE) | worst decile, curriculum / control (GATE) | each arm's own worst decile | views improved | degenerate views (control / curriculum) |
|---:|---:|---:|---:|---:|---:|
| 1337 | 1.00316 | 1.00537 | 1.01084 | 23 / 60 | 0 / 0 |
| 7 | 1.00081 | 1.00251 | 1.00251 | 24 / 60 | 0 / 0 |
| 42 | 0.99999 | 1.00184 | 1.00374 | 26 / 60 | 0 / 0 |

The gate's decile is the control's costliest views. That selection favours the curriculum, because a view is partly in it by the control's bad luck on that view, and the control's bad luck does not repeat. Each arm's own worst decile compares the two tails with no such favour; it is reported and decides nothing. The decile is ranked by absolute cost, as the plan says, not by cost against the label tree.

## Against SAH (reported, not gated)

| seed | curriculum / SAH | control / SAH | worst decile, curriculum / SAH | worst decile, control / SAH |
|---:|---:|---:|---:|---:|
| 1337 | 1.02364 | 1.02041 | 1.01959 | 1.01414 |
| 7 | 1.01825 | 1.01743 | 1.03294 | 1.03036 |
| 42 | 1.02060 | 1.02061 | 1.03070 | 1.02881 |

**The gate does not compare against SAH**, so a PASS with curriculum / SAH above 1.0 means the curriculum beat idea 09's recipe and still cost more than a plain SAH tree. All costs here are nosp_pred_eval's: the predicted levels, then SAH below them. Idea 09's own ratios come from nosp_recursive_eval, which stops at the predicted levels, so they do not compare with these.

## Hardness and weights, on the training views

| seed | hardness min | median | max | weight min | weight max | views at weight 0 | views at the cap |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1337 | 1.0071 | 1.0458 | 1.1169 | 0.158 | 2.590 | 0 | 0 |
| 7 | 1.0000 | 1.0387 | 1.0765 | 0.001 | 1.912 | 0 | 0 |
| 42 | 0.9935 | 1.0403 | 1.0861 | 0.000 | 2.062 | 1 | 0 |

Hardness is the out-of-fold model cost / the label-tree cost, the labels at depth 3 and the model at depth 2, with SAH below both. A weight is in proportion to hardness - 1 and has mean 1. A degenerate view has a refused split, or none: SAH from that node down.
