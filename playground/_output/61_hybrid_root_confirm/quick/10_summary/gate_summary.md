# 61_hybrid_root_confirm - gate summary (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v24_r16_seed1337_fixed.nospds`  
seeds: [1337, 7]  
held-out views: 6, predicted levels: 2  
fixed root: axis 1, t 0.4400 (from 18 training views)  
gate: for every seed: pooled H1 (fixed root + node-wise below) cost / pooled H0 (fully node-wise) cost on the held-out views <= 1.0, and pooled H1 cost / pooled depth-2 heuristic cost < 1.0  
gate declared under owner round 7 (owner_decisions.md, round 7 confirmation-idea gates, item 3).

**Verdict: FAIL - 0/2 seeds pass**

| seed | H1 / H0 (GATE) | H1 / heuristic (GATE) | H1 / SAH | H0 / SAH | H2 / SAH | H2 / H0 | H1 labels / H0 labels | degenerate views (H0 / H1 / H2) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1337 | 1.00502 | 0.99503 | 1.01467 | 1.00960 | 0.97434 | 0.96508 | 1.02614 | 3 / 0 / 0 |
| 7 | 1.03186 | 1.00876 | 1.02867 | 0.99691 | 0.96176 | 0.96474 | 1.02614 | 4 / 0 / 0 |

Heuristic / SAH: 1.01974. Sweep cost of the fixed root / each view's cheapest root: 1.03550 on the training views, 1.05122 on the held-out views.

Only H1 / H0 and H1 / heuristic decide. **The gate does not compare against SAH**, so a PASS with H1 / SAH above 1.0 means H1 kept up with the baselines and still cost more than a plain SAH tree. All costs here are nosp_pred_eval's: the predicted levels, then SAH below them. Idea 09's own ratios come from nosp_recursive_eval, which stops at the predicted levels, so they do not compare with these. H1's root is decided once on the training views and always splits, while H0's model may stop at the root and leave that view to SAH; H2's root is each view's own label root, an oracle choice no deployed model has. Label columns are the depth-3 label trees of each file. A view is degenerate when a split was refused or it has none: SAH from that node down.
