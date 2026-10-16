# 06_multi_level_mixed_family_labels

**Status: FAIL (full run 2026-10-16, measured): G1 passed (+2.19 %), but the trained predictor clears meanEta >= 0.85 on 0/6 seed × split runs and is costlier than SAH.** Output: `playground/_output/06_multi_level_mixed_family_labels/full/`.

**Idea:** Depth 1–3 greedy label trees in which **each node picks the cheapest split across all 5 families** (axis, view_depth, camera_frame, free_oriented, pca). The idea asks whether choosing per view pays off below the root.

- todo.md entries: `multi-level-mixed-family-labels`, `fake-data-idea-06`
- Plans: [`plan_multi_level_mixed_family_labels.md`](../../.ignore/implementation/plan_multi_level_mixed_family_labels.md), [`plan_fake_data_idea_06.md`](../../.ignore/implementation/plan_fake_data_idea_06.md)

**Owner decisions (2026-10-15):**
- Nodes are scored node-locally, with today's labeler semantics.
- All 5 families compete at every node.
- The PCA frame below the root is node-local.

## Gate (declared)

*hierarchical headroom >= 1 % over SAH (audit), then a trained multi-level predictor clearing mean eta >= 0.85 on all 3 seeds x 2 splits.*

- **G1** is the mean per-view headroom of the full (depth ≤ 3) label tree over SAH. The tree is built whole and traced on every ray.
- **G2** is `meanEta` from `nosp_pred_eval` tree mode. C_opt is the label tree's whole-tree cost, C_pred the predicted tree's.
- "all" was added 2026-10-15 for GateSpec C4 (owner to confirm).

## Run

```
run_all.bat [--quick] [--dataset P]
```

| # | Stage | What it does |
|---|---|---|
| 1 | dataset | `nosp_datagen`, fixed radius (the hierarchical labeler supports the fixed-radius scatter orbit only) |
| 2 | hier | `nosp_hier_datagen --families axis,view_depth,camera_frame,free_oriented,pca --dataset P` → NOSPHIE v2 label trees for the same poses (pose parity checked) |
| 3 | audit | label trees truncated at depth 1/2/3, each scored by `nosp_pred_eval` tree mode; per-depth family wins |
| 4 | reaudit | G1 go/no-go |
| 5 | train | one-shot MLP (pose → per-slot present / family / family params), 3 seeds × {interleaved, cap_holdout}; ONNX |
| 6 | predict | ONNX on held-out views → tree-mode CSV v1. A node is kept only under a kept parent; a view with no root split gets an explicit "no split" row |
| 7 | eval | `nosp_pred_eval --hier` (tree mode) |
| 8 | baselines | best fixed tree: the label trees of 16 train views are each scored on all train views, and the cheapest is scored on held-out views. Also the label root alone |
| 9 | summary | `09_summary/gate_summary.md` |

## Full-run result (2026-10-16)

Data: 1000 fixed-radius views, 64×64 rays, depth 3, all 5 families at every node. Run time: labeling 7957 s, about 2.4 h for the whole run.

**G1 passed.** The whole-tree cost of the label trees (C/C_SAH, mean):

| label tree | mean C/C_SAH | mean headroom % | pooled % |
|---|---:|---:|---:|
| depth ≤ 1 | 0.99282 | 0.718 | 0.688 |
| depth ≤ 2 | 0.98527 | 1.473 | 1.434 |
| depth ≤ 3 | 0.97810 | **2.190** | 2.154 |

**Family wins per depth:**

| depth | axis | view_depth | camera_frame | free_oriented | pca |
|---:|---:|---:|---:|---:|---:|
| 0 | 826 | 1 | 16 | 157 | 0 |
| 1 | 1288 | 2 | 53 | 484 | 173 |
| 2 | 2563 | 10 | 145 | 996 | 286 |

**G2 failed (0/6).** On held-out views, by split:

| split | model meanEta (3 seeds) | model costRatio | best fixed tree costRatio | label root only costRatio |
|---|---|---|---|---|
| interleaved | −1.59 ± 0.10 | 1.020–1.022 | 0.998 | 0.993 |
| cap_holdout | −2.84 ± 0.47 | 1.039–1.059 | 1.009 | 0.989 |

The one-shot predictor is costlier than SAH, costlier than one fixed tree, and costlier than the per-view label root alone. The label trees show real per-view headroom: 2.2 % at depth 3, most of it from levels below the root. The one-shot MLP does not capture it. Open: the comparison with idea 09's recursive predictor.

**crosscheck_08 (full run, 2026-10-16):** the axis-only tree from this labeler and idea 08's budget ladder (`nosp_depthplane_datagen`, one shell at scale 1) score the same 1000 views (poses bit-identical, SAH max rel diff 0) at 0.99321 / 0.98686 / 0.98076 x SAH at depth 1 / 2 / 3, with a gap of 0.000 points at every depth. The mixed-family ladder is 0.99282 / 0.98527 / 0.97810, so the 4 extra families add 0.04 / 0.16 / 0.27 points over axis-only.

## Quick-run observations (2026-10-15, smoke only, never a result)

These come from 40 views at 16×16 rays, depth 3; labeling took 168 s.

- Label-tree whole-tree cost: 0.956 / 0.935 / 0.918 × SAH at depth ≤ 1 / 2 / 3. G1 mean headroom is 8.19 %.
- Root wins: axis 30, free_oriented 9, camera_frame 1. Below the root, free_oriented wins 62 of 240 internal nodes.
- The 5-epoch models (28–32 train views) score meanEta between −0.59 and −0.45, worse than the best fixed tree.
- `crosscheck_08` was printed as not run at the time; it now runs (see the full results above).
- **Run length:** a full run (1000 views, 64×64 rays) would make labeling take many hours. That is extrapolated from the quick rate, not measured. Ask before running.
