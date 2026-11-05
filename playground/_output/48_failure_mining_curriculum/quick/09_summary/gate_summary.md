# 48_failure_mining_curriculum - gate summary (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v24_r16_seed1337_fixed.nospds`  
seeds: [1337, 7]  
held-out views: 6 (worst decile: 1), predicted levels: 2  
training views: 18, folds: 5, weight cap: 3.0  
gate: for every seed: pooled curriculum cost / pooled control cost on the held-out views <= 0.99, and pooled worst-decile curriculum cost / pooled worst-decile control cost <= 0.97  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 0/2 seeds pass**

| seed | curriculum / control (GATE) | worst decile, curriculum / control (GATE) | each arm's own worst decile | views improved | degenerate views (control / curriculum) |
|---:|---:|---:|---:|---:|---:|
| 1337 | 0.99733 | 0.98305 | 0.98305 | 2 / 6 | 3 / 3 |
| 7 | 1.00171 | 1.00108 | 1.00108 | 0 / 6 | 4 / 4 |

The gate's decile is the control's costliest views. That selection favours the curriculum, because a view is partly in it by the control's bad luck on that view, and the control's bad luck does not repeat. Each arm's own worst decile compares the two tails with no such favour; it is reported and decides nothing. The decile is ranked by absolute cost, as the plan says, not by cost against the label tree.

## Against SAH (reported, not gated)

| seed | curriculum / SAH | control / SAH | worst decile, curriculum / SAH | worst decile, control / SAH |
|---:|---:|---:|---:|---:|
| 1337 | 1.00691 | 1.00960 | 1.01375 | 1.03123 |
| 7 | 0.99861 | 0.99691 | 1.06705 | 1.06590 |

**The gate does not compare against SAH**, so a PASS with curriculum / SAH above 1.0 means the curriculum beat idea 09's recipe and still cost more than a plain SAH tree. All costs here are nosp_pred_eval's: the predicted levels, then SAH below them. Idea 09's own ratios come from nosp_recursive_eval, which stops at the predicted levels, so they do not compare with these.

## Hardness and weights, on the training views

| seed | hardness min | median | max | weight min | weight max | views at weight 0 | views at the cap |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1337 | 1.0191 | 1.0794 | 1.1223 | 0.241 | 1.547 | 0 | 0 |
| 7 | 1.0493 | 1.1077 | 1.2156 | 0.425 | 1.859 | 0 | 0 |

Hardness is the out-of-fold model cost / the label-tree cost, the labels at depth 3 and the model at depth 2, with SAH below both. A weight is in proportion to hardness - 1 and has mean 1. A degenerate view has a refused split, or none: SAH from that node down.
