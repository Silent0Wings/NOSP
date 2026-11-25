# 177_axis_split_near_view_holdout - headroom per band (full run)

Best fixed plane of the training views: cell 0 (axis 0, t 0). Label grid, all test directions of each band (not only the scored ones).

| band | test directions | views | oracle's gain over the fixed plane (%) | oracle's gain over SAH (%) | fixed plane / SAH |
|---|---:|---:|---:|---:|---:|
| 0-3 | 0 | 0 | no views | no views | no views |
| 3-6 | 2332 | 13992 | 5.851 | 5.851 | 1.00000 |
| 6-15 | 492 | 2952 | 1.965 | 1.965 | 1.00000 |
| over 15 | 95 | 570 | 1.491 | 1.491 | 1.00000 |
| near | 2332 | 13992 | 5.851 | 5.851 | 1.00000 |

Whole-dataset audit by nosp_headroom_audit: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\177_axis_split_near_view_holdout\full\03_headroom\headroom_audit.md` (learnable; reported only).
