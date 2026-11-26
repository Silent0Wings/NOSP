# 177_axis_split_near_view_holdout - headroom per band (quick run)

Best fixed plane of the training views: cell 0 (axis 0, t 0). Label grid, all test directions of each band (not only the scored ones).

| band | test directions | views | oracle's gain over the fixed plane (%) | oracle's gain over SAH (%) | fixed plane / SAH |
|---|---:|---:|---:|---:|---:|
| 0-14 | 99 | 594 | 5.399 | 5.399 | 1.00000 |
| 14-22 | 36 | 216 | 6.036 | 6.036 | 1.00000 |
| 22-40 | 40 | 240 | 6.755 | 6.755 | 1.00000 |
| over 40 | 5 | 30 | 2.435 | 2.435 | 1.00000 |
| near | 135 | 810 | 5.569 | 5.569 | 1.00000 |

Whole-dataset audit by nosp_headroom_audit: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\177_axis_split_near_view_holdout\quick\03_headroom\headroom_audit.md` (learnable; reported only).
