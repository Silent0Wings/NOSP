# Idea 179 skip-share check: happy_buddha (a measurement aid: no frame timed, never a result)

1087474 triangles, 16992 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 1337; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | tool | 35.1 % | 16.4 % | 80.0 % | 0.080 % |
| trained field | labels | 35.1 % | 16.4 % | 80.0 % | 0.080 % |
| ceiling: per-view fit of the view itself | labels | 44.2 % | 22.5 % | 85.0 % | 0.245 % |
| exact: every unseen unit skipped | labels | 66.6 % | 52.0 % | 89.9 % | 0.000 % |
| nearest-view stored mask | tool | 66.9 % | 52.2 % | 89.8 % | 1.598 % |
| nearest-view stored mask | labels | 66.9 % | 52.2 % | 89.8 % | 1.598 % |

Of the camera-facing units the field skips 24.2 % (median); the per-view fit 32.0 %; the stored mask 54.8 %.
Fit: 8.9 s for the atlas; loss per view 0.881 at the start, 0.353 fitted (the anchors' own views), 0.392 on the held-out views with blended weights (their own fit: 0.356); held-out AUC 0.931; threshold -1.225; nearest anchor 3.3 degrees away (median).

Break-even: the field must skip 1.4 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 315 us).
Projected saving per frame: +106.5 us at the median view (+47.4 to +248.1; quarter marks +90.0 and +127.7).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
