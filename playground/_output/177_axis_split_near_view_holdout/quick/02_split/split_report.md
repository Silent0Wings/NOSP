# 177_axis_split_near_view_holdout - split by geometry (quick run, mesh high_depth_complexity)

240 directions x 6 distances. Training: 45 directions (270 views), median spacing 23.44 degrees (lattice 13.12). Validation: 15 directions closer than 22 degrees to a trained one, never tested. Holes: 2 discs of 40 degrees.

| band (degrees to the nearest trained direction) | test directions | scored directions | scored views |
|---|---:|---:|---:|
| 0-14 | 99 | 99 | 594 |
| 14-22 | 36 | 36 | 216 |
| 22-40 | 40 | 40 | 240 |
| over 40 | 5 | 5 | 30 |

Near views (the gate): bands 0-14, 14-22, pooled.
