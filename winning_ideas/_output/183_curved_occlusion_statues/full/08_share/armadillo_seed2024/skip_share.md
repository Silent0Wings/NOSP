# Idea 179 skip-share check: armadillo (a measurement aid: no frame timed, never a result)

345944 triangles, 5406 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 2024; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | tool | 31.0 % | 15.2 % | 58.1 % | 0.089 % |
| trained field | labels | 31.0 % | 15.2 % | 58.1 % | 0.089 % |
| ceiling: per-view fit of the view itself | labels | 41.2 % | 29.4 % | 63.0 % | 0.244 % |
| exact: every unseen unit skipped | labels | 55.9 % | 46.3 % | 68.2 % | 0.000 % |
| nearest-view stored mask | tool | 56.1 % | 46.3 % | 68.9 % | 0.845 % |
| nearest-view stored mask | labels | 56.1 % | 46.3 % | 68.9 % | 0.845 % |

Of the camera-facing units the field skips 18.9 % (median); the per-view fit 26.3 %; the stored mask 37.5 %.
Fit: 3.0 s for the atlas; loss per view 0.815 at the start, 0.207 fitted (the anchors' own views), 0.273 on the held-out views with blended weights (their own fit: 0.207); held-out AUC 0.962; threshold -1.112; nearest anchor 3.4 degrees away (median).

Break-even: the field must skip 4.3 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 100 us).
Projected saving per frame: +26.8 us at the median view (+10.9 to +54.0; quarter marks +21.4 and +31.9).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
