# Idea 179 skip-share check: happy_buddha (a measurement aid: no frame timed, never a result)

1087474 triangles, 16992 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 2024; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | tool | 37.1 % | 18.0 % | 75.6 % | 0.111 % |
| trained field | labels | 37.1 % | 18.0 % | 75.7 % | 0.113 % |
| ceiling: per-view fit of the view itself | labels | 44.4 % | 26.9 % | 79.7 % | 0.246 % |
| exact: every unseen unit skipped | labels | 67.4 % | 52.2 % | 88.9 % | 0.000 % |
| nearest-view stored mask | tool | 67.2 % | 52.5 % | 89.9 % | 1.534 % |
| nearest-view stored mask | labels | 67.2 % | 52.5 % | 89.9 % | 1.534 % |

Of the camera-facing units the field skips 26.0 % (median); the per-view fit 32.1 %; the stored mask 54.8 %.
Fit: 8.9 s for the atlas; loss per view 0.880 at the start, 0.354 fitted (the anchors' own views), 0.393 on the held-out views with blended weights (their own fit: 0.353); held-out AUC 0.932; threshold -1.166; nearest anchor 3.4 degrees away (median).

Break-even: the field must skip 1.4 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 315 us).
Projected saving per frame: +112.7 us at the median view (+52.6 to +234.3; quarter marks +95.8 and +126.3).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
