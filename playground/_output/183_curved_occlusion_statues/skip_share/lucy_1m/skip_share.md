# Idea 179 skip-share check: lucy_1m (a measurement aid: no frame timed, never a result)

996938 triangles, 15578 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 1337; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | tool | 26.5 % | 14.4 % | 69.1 % | 0.066 % |
| trained field | labels | 26.5 % | 14.4 % | 69.1 % | 0.066 % |
| ceiling: per-view fit of the view itself | labels | 37.3 % | 17.3 % | 53.8 % | 0.244 % |
| exact: every unseen unit skipped | labels | 63.5 % | 52.6 % | 93.3 % | 0.000 % |
| nearest-view stored mask | tool | 63.3 % | 52.8 % | 93.1 % | 2.623 % |
| nearest-view stored mask | labels | 63.3 % | 52.8 % | 93.1 % | 2.623 % |

Of the camera-facing units the field skips 23.9 % (median); the per-view fit 32.9 %; the stored mask 58.3 %.
Fit: 8.1 s for the atlas; loss per view 0.943 at the start, 0.367 fitted (the anchors' own views), 0.410 on the held-out views with blended weights (their own fit: 0.368); held-out AUC 0.93; threshold -1.385; nearest anchor 3.3 degrees away (median).

Break-even: the field must skip 1.5 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 289 us).
Projected saving per frame: +72.3 us at the median view (+37.2 to +195.5; quarter marks +59.4 and +88.2).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
