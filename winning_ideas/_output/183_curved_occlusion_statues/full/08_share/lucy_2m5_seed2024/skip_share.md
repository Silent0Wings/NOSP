# Idea 179 skip-share check: lucy_2m5 (a measurement aid: no frame timed, never a result)

2449662 triangles, 38276 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 2024; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | labels | 26.2 % | 13.8 % | 61.3 % | 0.052 % |
| ceiling: per-view fit of the view itself | labels | 37.3 % | 15.4 % | 64.3 % | 0.246 % |
| exact: every unseen unit skipped | labels | 70.6 % | 57.5 % | 95.3 % | 0.000 % |
| nearest-view stored mask | labels | 70.9 % | 57.5 % | 94.2 % | 9.143 % |

Of the camera-facing units the field skips 22.2 % (median); the per-view fit 32.9 %; the stored mask 65.1 %.
Fit: 20.3 s for the atlas; loss per view 0.972 at the start, 0.391 fitted (the anchors' own views), 0.438 on the held-out views with blended weights (their own fit: 0.391); held-out AUC 0.901; threshold -1.410; nearest anchor 3.6 degrees away (median).

Break-even: the field must skip 0.6 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 710 us).
Projected saving per frame: +181.7 us at the median view (+93.8 to +431.5; quarter marks +146.3 and +225.8).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
