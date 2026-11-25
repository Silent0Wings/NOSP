# Idea 179 skip-share check: dragon_res1 (a measurement aid: no frame timed, never a result)

871414 triangles, 13616 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 2024; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | tool | 30.2 % | 11.6 % | 54.5 % | 0.091 % |
| trained field | labels | 30.2 % | 11.6 % | 54.5 % | 0.091 % |
| ceiling: per-view fit of the view itself | labels | 42.1 % | 25.0 % | 67.0 % | 0.245 % |
| exact: every unseen unit skipped | labels | 65.1 % | 54.6 % | 80.1 % | 0.000 % |
| nearest-view stored mask | tool | 65.1 % | 54.5 % | 79.9 % | 1.290 % |
| nearest-view stored mask | labels | 65.1 % | 54.5 % | 79.9 % | 1.290 % |

Of the camera-facing units the field skips 20.0 % (median); the per-view fit 29.5 %; the stored mask 47.6 %.
Fit: 7.2 s for the atlas; loss per view 0.848 at the start, 0.299 fitted (the anchors' own views), 0.347 on the held-out views with blended weights (their own fit: 0.298); held-out AUC 0.942; threshold -1.277; nearest anchor 3.4 degrees away (median).

Break-even: the field must skip 1.7 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 253 us).
Projected saving per frame: +72.0 us at the median view (+25.0 to +133.4; quarter marks +57.5 and +93.7).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
