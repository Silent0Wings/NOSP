# Idea 179 skip-share check: thai_statue_1m (a measurement aid: no frame timed, never a result)

1018158 triangles, 15909 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 1337; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | tool | 28.6 % | 18.0 % | 67.7 % | 0.054 % |
| trained field | labels | 28.6 % | 18.0 % | 67.7 % | 0.054 % |
| ceiling: per-view fit of the view itself | labels | 38.4 % | 21.3 % | 77.1 % | 0.244 % |
| exact: every unseen unit skipped | labels | 68.0 % | 52.2 % | 93.3 % | 0.000 % |
| nearest-view stored mask | tool | 68.0 % | 52.1 % | 93.0 % | 2.031 % |
| nearest-view stored mask | labels | 68.0 % | 52.1 % | 93.0 % | 2.031 % |

Of the camera-facing units the field skips 27.2 % (median); the per-view fit 36.4 %; the stored mask 65.6 %.
Fit: 8.3 s for the atlas; loss per view 0.982 at the start, 0.382 fitted (the anchors' own views), 0.413 on the held-out views with blended weights (their own fit: 0.383); held-out AUC 0.925; threshold -1.357; nearest anchor 3.3 degrees away (median).

Break-even: the field must skip 1.5 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 295 us).
Projected saving per frame: +80.1 us at the median view (+48.7 to +195.7; quarter marks +69.0 and +99.6).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
