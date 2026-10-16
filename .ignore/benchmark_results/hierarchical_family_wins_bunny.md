# Hierarchical mixed-family label trees on the bunny (2026-10-15)

Source: the idea 06 quick run (`playground/_output/06_multi_level_mixed_family_labels/quick/`). Data: 40 fixed-radius orbit views, 16×16 rays, depth 3, all 5 families at every node, node-local scoring and node-local PCA frame. Costs are whole trees (`BuildWithSplitTree` with the label planes, SAH below), traced on every ray of the view by `nosp_pred_eval` tree mode. This is quick (smoke-scale) data, not a full-run result; no timing claims.

## Whole-tree cost of the label trees

| label tree | mean C/C_SAH | mean headroom % | pooled headroom % |
|---|---:|---:|---:|
| depth ≤ 1 (root only) | 0.95566 | 4.434 | 4.419 |
| depth ≤ 2 | 0.93467 | 6.533 | 6.498 |
| depth ≤ 3 | 0.91812 | 8.188 | 8.108 |

## Family wins per depth (internal nodes)

| depth | axis | view_depth | camera_frame | free_oriented | pca |
|---:|---:|---:|---:|---:|---:|
| 0 | 30 | 0 | 1 | 9 | 0 |
| 1 | 48 | 1 | 5 | 20 | 6 |
| 2 | 94 | 1 | 10 | 42 | 13 |

## Unit-test scale (CTest `hierarchical_labeler`, 4 poses, 16×16 rays, D ≤ 2)

- **Root:** axis 4/4.
- **Depth 1:** axis 5, free_oriented 2, camera_frame 1.

## Reading

- Each extra level lowers the label tree's whole-tree cost: −2.1 points of C/C_SAH from depth 1 to 2, and −1.7 from 2 to 3.
- Axis wins most nodes at every depth.
- free_oriented is the main alternative, and its share grows below the root: 9 of 40 roots (22.5 %), 20 of 80 depth-1 nodes (25 %), 42 of 160 depth-2 nodes (26.3 %).
- view_depth almost never wins: 2 nodes in total.
