# Idea 179 skip-share check: lucy_2m5 (a measurement aid: no frame timed, never a result)

2449662 triangles, 38276 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 1337; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | labels | 25.7 % | 9.6 % | 73.8 % | 0.040 % |
| ceiling: per-view fit of the view itself | labels | 37.7 % | 20.2 % | 64.3 % | 0.246 % |
| exact: every unseen unit skipped | labels | 70.3 % | 57.5 % | 97.0 % | 0.000 % |
| nearest-view stored mask | labels | 70.6 % | 57.7 % | 96.9 % | 8.673 % |

Of the camera-facing units the field skips 21.9 % (median); the per-view fit 32.8 %; the stored mask 64.6 %.
Fit: 20.4 s for the atlas; loss per view 0.973 at the start, 0.390 fitted (the anchors' own views), 0.426 on the held-out views with blended weights (their own fit: 0.392); held-out AUC 0.909; threshold -1.457; nearest anchor 3.3 degrees away (median).

Break-even: the field must skip 0.6 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 710 us).
Projected saving per frame: +178.0 us at the median view (+63.8 to +520.3; quarter marks +149.6 and +220.0).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
