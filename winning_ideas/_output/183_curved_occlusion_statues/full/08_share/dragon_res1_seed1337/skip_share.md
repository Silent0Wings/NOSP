# Idea 179 skip-share check: dragon_res1 (a measurement aid: no frame timed, never a result)

871414 triangles, 13616 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 1337; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | tool | 30.1 % | 12.9 % | 54.3 % | 0.086 % |
| trained field | labels | 30.1 % | 12.9 % | 54.3 % | 0.086 % |
| ceiling: per-view fit of the view itself | labels | 42.1 % | 25.0 % | 67.0 % | 0.245 % |
| exact: every unseen unit skipped | labels | 65.1 % | 54.6 % | 80.1 % | 0.000 % |
| nearest-view stored mask | tool | 65.0 % | 54.5 % | 79.9 % | 1.407 % |
| nearest-view stored mask | labels | 65.0 % | 54.5 % | 79.9 % | 1.407 % |

Of the camera-facing units the field skips 20.1 % (median); the per-view fit 29.5 %; the stored mask 48.3 %.
Fit: 7.5 s for the atlas; loss per view 0.848 at the start, 0.299 fitted (the anchors' own views), 0.358 on the held-out views with blended weights (their own fit: 0.298); held-out AUC 0.943; threshold -1.292; nearest anchor 3.6 degrees away (median).

Break-even: the field must skip 1.7 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 253 us).
Projected saving per frame: +71.8 us at the median view (+28.3 to +132.9; quarter marks +55.5 and +93.1).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
