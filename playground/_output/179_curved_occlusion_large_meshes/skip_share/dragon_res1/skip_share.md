# Idea 179 skip-share check: dragon_res1 (a measurement aid: no frame timed, never a result)

871414 triangles, 13616 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 1337; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | tool | 30.5 % | 11.0 % | 53.5 % | 0.081 % |
| trained field | labels | 30.5 % | 11.0 % | 53.5 % | 0.081 % |
| ceiling: per-view fit of the view itself | labels | 41.4 % | 21.3 % | 65.4 % | 0.246 % |
| exact: every unseen unit skipped | labels | 65.0 % | 54.7 % | 77.5 % | 0.000 % |
| nearest-view stored mask | tool | 64.9 % | 54.4 % | 78.4 % | 1.237 % |
| nearest-view stored mask | labels | 64.9 % | 54.4 % | 78.4 % | 1.237 % |

Of the camera-facing units the field skips 20.6 % (median); the per-view fit 28.9 %; the stored mask 48.2 %.
Fit: 7.1 s for the atlas; loss per view 0.848 at the start, 0.298 fitted (the anchors' own views), 0.351 on the held-out views with blended weights (their own fit: 0.300); held-out AUC 0.944; threshold -1.290; nearest anchor 3.3 degrees away (median).

Break-even: the field must skip 1.7 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 253 us).
Projected saving per frame: +72.8 us at the median view (+23.6 to +131.0; quarter marks +55.8 and +90.3).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
