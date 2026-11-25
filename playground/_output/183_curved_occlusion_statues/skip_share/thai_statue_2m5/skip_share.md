# Idea 179 skip-share check: thai_statue_2m5 (a measurement aid: no frame timed, never a result)

2479962 triangles, 38750 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 1337; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | labels | 27.4 % | 9.3 % | 66.1 % | 0.037 % |
| ceiling: per-view fit of the view itself | labels | 37.4 % | 22.1 % | 65.1 % | 0.245 % |
| exact: every unseen unit skipped | labels | 74.0 % | 57.8 % | 95.4 % | 0.000 % |
| nearest-view stored mask | labels | 74.0 % | 57.8 % | 95.1 % | 6.312 % |

Of the camera-facing units the field skips 23.2 % (median); the per-view fit 32.9 %; the stored mask 68.9 %.
Fit: 22.1 s for the atlas; loss per view 1.005 at the start, 0.422 fitted (the anchors' own views), 0.447 on the held-out views with blended weights (their own fit: 0.423); held-out AUC 0.895; threshold -1.425; nearest anchor 3.3 degrees away (median).

Break-even: the field must skip 0.6 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 719 us).
Projected saving per frame: +192.6 us at the median view (+62.5 to +470.7; quarter marks +154.9 and +233.8).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
