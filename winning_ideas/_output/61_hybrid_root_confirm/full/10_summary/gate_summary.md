# 61_hybrid_root_confirm - gate summary (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1024_r64_seed1337_fixed.nospds`  
seeds: [1337, 7, 42]  
held-out views: 256, predicted levels: 2  
fixed root: axis 1, t 0.4400 (from 768 training views)  
gate: for every seed: pooled H1 (fixed root + node-wise below) cost / pooled H0 (fully node-wise) cost on the held-out views <= 1.0, and pooled H1 cost / pooled depth-2 heuristic cost < 1.0  
gate declared under owner round 7 (owner_decisions.md, round 7 confirmation-idea gates, item 3).

**Verdict: PASS - 3/3 seeds pass**

| seed | H1 / H0 (GATE) | H1 / heuristic (GATE) | H1 / SAH | H0 / SAH | H2 / SAH | H2 / H0 | H1 labels / H0 labels | degenerate views (H0 / H1 / H2) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1337 | 0.98987 | 0.98103 | 1.01020 | 1.02055 | 1.00331 | 0.98311 | 1.00043 | 0 / 0 / 0 |
| 7 | 0.99177 | 0.98193 | 1.01114 | 1.01952 | 1.00557 | 0.98632 | 1.00043 | 0 / 0 / 0 |
| 42 | 0.99081 | 0.98197 | 1.01117 | 1.02055 | 1.00378 | 0.98357 | 1.00043 | 0 / 0 / 0 |

Heuristic / SAH: 1.02974. Sweep cost of the fixed root / each view's cheapest root: 1.00657 on the training views, 1.00671 on the held-out views.

Only H1 / H0 and H1 / heuristic decide. **The gate does not compare against SAH**, so a PASS with H1 / SAH above 1.0 means H1 kept up with the baselines and still cost more than a plain SAH tree. All costs here are nosp_pred_eval's: the predicted levels, then SAH below them. Idea 09's own ratios come from nosp_recursive_eval, which stops at the predicted levels, so they do not compare with these. H1's root is decided once on the training views and always splits, while H0's model may stop at the root and leave that view to SAH; H2's root is each view's own label root, an oracle choice no deployed model has. Label columns are the depth-3 label trees of each file. A view is degenerate when a split was refused or it has none: SAH from that node down.
