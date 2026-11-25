# Idea 179 skip-share check: thai_statue_2m5 (a measurement aid: no frame timed, never a result)

2479962 triangles, 38750 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 7; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | labels | 29.4 % | 15.3 % | 64.2 % | 0.056 % |
| ceiling: per-view fit of the view itself | labels | 37.8 % | 18.9 % | 56.9 % | 0.246 % |
| exact: every unseen unit skipped | labels | 73.6 % | 57.7 % | 96.6 % | 0.000 % |
| nearest-view stored mask | labels | 73.5 % | 57.9 % | 96.7 % | 6.209 % |

Of the camera-facing units the field skips 26.0 % (median); the per-view fit 33.4 %; the stored mask 69.2 %.
Fit: 20.2 s for the atlas; loss per view 1.003 at the start, 0.424 fitted (the anchors' own views), 0.449 on the held-out views with blended weights (their own fit: 0.424); held-out AUC 0.905; threshold -1.329; nearest anchor 3.4 degrees away (median).

Break-even: the field must skip 0.6 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 719 us).
Projected saving per frame: +206.8 us at the median view (+105.7 to +457.4; quarter marks +168.6 and +245.6).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
