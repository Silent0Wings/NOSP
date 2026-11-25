# Idea 179 skip-share check: thai_statue (a measurement aid: no frame timed, never a result)

10000000 triangles, 156250 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 1337; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | labels | 25.4 % | 3.3 % | 69.1 % | 0.046 % |
| ceiling: per-view fit of the view itself | labels | 36.5 % | 19.8 % | 65.2 % | 0.247 % |
| exact: every unseen unit skipped | labels | 87.3 % | 70.0 % | 98.8 % | 0.000 % |
| nearest-view stored mask | labels | 87.1 % | 70.1 % | 98.7 % | 31.870 % |

Of the camera-facing units the field skips 18.6 % (median); the per-view fit 28.3 %; the stored mask 82.4 %.
Fit: 136.6 s for the atlas; loss per view 1.063 at the start, 0.388 fitted (the anchors' own views), 0.402 on the held-out views with blended weights (their own fit: 0.389); held-out AUC 0.826; threshold -1.442; nearest anchor 3.3 degrees away (median).

Break-even: the field must skip 0.1 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 2900 us).
Projected saving per frame: +732.9 us at the median view (+92.0 to +1998.3; quarter marks +535.9 and +922.1).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
