# Idea 179 skip-share check: happy_buddha (a measurement aid: no frame timed, never a result)

1087474 triangles, 16992 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 7; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | tool | 36.5 % | 14.6 % | 75.2 % | 0.096 % |
| trained field | labels | 36.5 % | 14.6 % | 75.2 % | 0.096 % |
| ceiling: per-view fit of the view itself | labels | 44.4 % | 26.9 % | 79.7 % | 0.246 % |
| exact: every unseen unit skipped | labels | 67.4 % | 52.2 % | 88.9 % | 0.000 % |
| nearest-view stored mask | tool | 67.6 % | 52.0 % | 89.9 % | 1.642 % |
| nearest-view stored mask | labels | 67.6 % | 52.0 % | 89.9 % | 1.642 % |

Of the camera-facing units the field skips 25.2 % (median); the per-view fit 32.1 %; the stored mask 54.8 %.
Fit: 8.9 s for the atlas; loss per view 0.880 at the start, 0.354 fitted (the anchors' own views), 0.393 on the held-out views with blended weights (their own fit: 0.353); held-out AUC 0.934; threshold -1.195; nearest anchor 3.5 degrees away (median).

Break-even: the field must skip 1.4 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 315 us).
Projected saving per frame: +110.9 us at the median view (+41.9 to +232.9; quarter marks +95.2 and +125.4).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
