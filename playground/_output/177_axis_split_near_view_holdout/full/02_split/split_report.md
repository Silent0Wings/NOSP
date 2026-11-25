# 177_axis_split_near_view_holdout - split by geometry (full run, mesh high_depth_complexity)

4000 directions x 6 distances. Training: 822 directions (4932 views), median spacing 5.06 degrees (lattice 3.18). Validation: 259 directions closer than 6 degrees to a trained one, never tested. Holes: 6 discs of 20 degrees.

| band (degrees to the nearest trained direction) | test directions | scored directions | scored views |
|---|---:|---:|---:|
| 0-3 | 0 | 0 | 0 |
| 3-6 | 2332 | 300 | 1800 |
| 6-15 | 492 | 300 | 1800 |
| over 15 | 95 | 95 | 570 |

Near views (the gate): bands 0-3, 3-6, pooled.

Bands with fewer than 300 test directions (reported with wide ranges, or empty): 0-3 (0), over 15 (95).
