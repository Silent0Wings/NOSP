# Idea 179 skip-share check: dragon_res1 (a measurement aid: no frame timed, never a result)

871414 triangles, 13616 units of 64; 256 training views, 224 anchors, 12 held-out views, seed 1337; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | tool | 3.1 % | 0.0 % | 14.7 % | 0.000 % |
| trained field | labels | 3.1 % | 0.0 % | 14.6 % | 0.000 % |
| ceiling: per-view fit of the view itself | labels | 39.9 % | 27.7 % | 53.1 % | 0.245 % |
| exact: every unseen unit skipped | labels | 63.4 % | 56.5 % | 74.7 % | 0.000 % |
| nearest-view stored mask | tool | 63.3 % | 57.1 % | 73.9 % | 4.924 % |
| nearest-view stored mask | labels | 63.3 % | 57.1 % | 73.9 % | 4.924 % |

Of the camera-facing units the field skips 2.1 % (median); the per-view fit 27.6 %; the stored mask 44.7 %.
Fit: 1.2 s for the atlas; loss per view 0.852 at the start, 0.301 fitted (the anchors' own views), 0.841 on the held-out views with blended weights (their own fit: 0.317); held-out AUC 0.815; threshold -3.168; nearest anchor 8.4 degrees away (median).

Break-even: the field must skip 1.7 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 253 us).
Projected saving per frame: +3.5 us at the median view (-4.3 to +32.7; quarter marks +0.3 and +9.6).
Does the field skip enough here? **borderline** (projection from the quick run's rates, not a timing).
