# Idea 179 skip-share check: thai_statue_2m5 (a measurement aid: no frame timed, never a result)

2479962 triangles, 38750 units of 64; 2048 training views, 1792 anchors, 108 held-out views, seed 2024; trained on cuda.

Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.

| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |
|---|---|---:|---:|---:|---:|
| trained field | labels | 28.9 % | 15.1 % | 64.0 % | 0.051 % |
| ceiling: per-view fit of the view itself | labels | 37.8 % | 18.9 % | 56.9 % | 0.246 % |
| exact: every unseen unit skipped | labels | 73.6 % | 57.7 % | 96.6 % | 0.000 % |
| nearest-view stored mask | labels | 72.7 % | 57.9 % | 96.7 % | 6.325 % |

Of the camera-facing units the field skips 24.8 % (median); the per-view fit 33.4 %; the stored mask 68.6 %.
Fit: 20.1 s for the atlas; loss per view 1.004 at the start, 0.423 fitted (the anchors' own views), 0.451 on the held-out views with blended weights (their own fit: 0.424); held-out AUC 0.9; threshold -1.338; nearest anchor 3.5 degrees away (median).

Break-even: the field must skip 0.6 % of this mesh (4.3 us per frame against 0.29 us per thousand triangles; whole mesh about 719 us).
Projected saving per frame: +203.5 us at the median view (+104.5 to +456.1; quarter marks +167.2 and +245.5).
Does the field skip enough here? **YES** (projection from the quick run's rates, not a timing).
