# 47_hybrid_global_local_split - gate summary (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v240_r64_seed1337_fixed.nospds`  
seeds: [1337, 7, 42]  
held-out views: 60, predicted levels: 2  
fixed root: axis 1, t 0.4400 (from 180 training views)  
gate: for every seed: pooled H1 (fixed root + node-wise below) cost / pooled H0 (fully node-wise) cost on the held-out views <= 1.0, and pooled H1 cost / pooled depth-2 heuristic cost < 1.0  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: PASS - 3/3 seeds pass**

| seed | H1 / H0 (GATE) | H1 / heuristic (GATE) | H1 / SAH | H0 / SAH | H2 / SAH | H2 / H0 | H1 labels / H0 labels | degenerate views (H0 / H1 / H2) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1337 | 0.99292 | 0.98632 | 1.01319 | 1.02041 | 1.00942 | 0.98923 | 0.99900 | 0 / 0 / 0 |
| 7 | 0.99346 | 0.98397 | 1.01077 | 1.01743 | 1.01130 | 0.99397 | 0.99900 | 0 / 0 / 0 |
| 42 | 0.99331 | 0.98691 | 1.01379 | 1.02061 | 1.00780 | 0.98745 | 0.99900 | 0 / 0 / 0 |

Heuristic / SAH: 1.02724. Sweep cost of the fixed root / each view's cheapest root: 1.00683 on the training views, 1.00735 on the held-out views.

Only H1 / H0 and H1 / heuristic decide. **The gate does not compare against SAH**, so a PASS with H1 / SAH above 1.0 means H1 kept up with the baselines and still cost more than a plain SAH tree. All costs here are nosp_pred_eval's: the predicted levels, then SAH below them. Idea 09's own ratios come from nosp_recursive_eval, which stops at the predicted levels, so they do not compare with these. H1's root is decided once on the training views and always splits, while H0's model may stop at the root and leave that view to SAH; H2's root is each view's own label root, an oracle choice no deployed model has. Label columns are the depth-3 label trees of each file. A view is degenerate when a split was refused or it has none: SAH from that node down.
