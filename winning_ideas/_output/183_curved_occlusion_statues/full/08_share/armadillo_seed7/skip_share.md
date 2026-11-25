# Idea 179 skip-share check: armadillo (a measurement aid: no frame timed, never a result)

345944 triangles, 5406 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 7; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | tool | 32.0 % | 16.0 % | 58.6 % | 0.086 % |
| trained field | labels | 32.0 % | 16.0 % | 58.6 % | 0.086 % |
| ceiling: per-view fit of the view itself | labels | 41.2 % | 29.4 % | 63.0 % | 0.244 % |
| exact: every unseen unit skipped | labels | 55.9 % | 46.3 % | 68.2 % | 0.000 % |
| nearest-view stored mask | tool | 56.1 % | 46.3 % | 68.9 % | 0.832 % |
| nearest-view stored mask | labels | 56.1 % | 46.3 % | 68.9 % | 0.832 % |

Of the camera-facing units the field skips 19.0 % (median); the per-view fit 26.3 %; the stored mask 37.8 %.
Fit: 3.0 s for the atlas; loss per view 0.817 at the start, 0.207 fitted (the anchors' own views), 0.262 on the held-out views with blended weights (their own fit: 0.207); held-out AUC 0.962; threshold -1.067; nearest anchor 3.4 degrees away (median).

Break-even: the field must skip 4.3 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 100 us).
Projected saving per frame: +27.8 us at the median view (+11.8 to +54.5; quarter marks +21.6 and +32.2).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
