# Idea 179 skip-share check: armadillo (a measurement aid: no frame timed, never a result)

345944 triangles, 5406 units of 64; 256 training views, 224 anchors, 12 held-out views, seed 1337; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | tool | 1.4 % | 0.0 % | 5.0 % | 0.000 % |
| trained field | labels | 1.4 % | 0.0 % | 5.0 % | 0.000 % |
| ceiling: per-view fit of the view itself | labels | 40.6 % | 32.5 % | 47.4 % | 0.244 % |
| exact: every unseen unit skipped | labels | 54.3 % | 49.1 % | 66.6 % | 0.000 % |
| nearest-view stored mask | tool | 54.4 % | 49.3 % | 64.0 % | 2.301 % |
| nearest-view stored mask | labels | 54.4 % | 49.3 % | 64.0 % | 2.301 % |

Of the camera-facing units the field skips 0.2 % (median); the per-view fit 24.4 %; the stored mask 34.9 %.
Fit: 0.9 s for the atlas; loss per view 0.816 at the start, 0.206 fitted (the anchors' own views), 0.754 on the held-out views with blended weights (their own fit: 0.215); held-out AUC 0.856; threshold -4.280; nearest anchor 9.9 degrees away (median).

Break-even: the field must skip 4.3 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 100 us).
Projected saving per frame: -2.9 us at the median view (-4.3 to +0.7; quarter marks -3.8 and -1.8).
Does the field skip enough here? **NO** (projection from the quick run's rates, not a timing).
