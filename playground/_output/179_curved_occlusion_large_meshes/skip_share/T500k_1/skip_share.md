# Idea 179 skip-share check: T500k_1 (a measurement aid: no frame timed, never a result)

403068 triangles, 6298 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 1337; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | tool | 3.0 % | 0.0 % | 17.5 % | 0.002 % |
| trained field | labels | 3.0 % | 0.0 % | 17.5 % | 0.002 % |
| ceiling: per-view fit of the view itself | labels | 13.1 % | 0.4 % | 28.8 % | 0.197 % |
| exact: every unseen unit skipped | labels | 75.4 % | 61.9 % | 88.1 % | 0.000 % |
| nearest-view stored mask | tool | 75.4 % | 62.1 % | 88.4 % | 5.014 % |
| nearest-view stored mask | labels | 75.4 % | 62.1 % | 88.4 % | 5.014 % |
| winner 145's table | tool | 28.6 % | 27.5 % | 33.9 % | 0.019 % |

Of the camera-facing units the field skips 3.0 % (median); the per-view fit 13.5 %; the stored mask 74.5 %.
Fit: 3.5 s for the atlas; loss per view 1.062 at the start, 0.330 fitted (the anchors' own views), 0.498 on the held-out views with blended weights (their own fit: 0.458); held-out AUC 0.86; threshold -1.545; nearest anchor 3.3 degrees away (median).

Break-even: the field must skip 3.7 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 117 us).
Projected saving per frame: -0.8 us at the median view (-4.3 to +16.2; quarter marks -3.9 and +9.2).
Does the field skip enough here? **NO** (projection from the quick run's rates, not a timing).
