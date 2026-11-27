# 206_mip_residency_on_demand - untimed count (full run)

gate: idea 206, the untimed count of plan_206 (texture level prefetch with the network run only when the camera has moved): validity of the count. Scope: the scoring walks are new camera path seeds (score_path_seed_base plus the mesh index; never read by ideas 192, 195 or 196), each on two path kinds (coarse, and slow = each step cut into 8 views), with idea 192's textures seeds 20280100, 20280200 and 20280300 and idea 192's stored networks; the tuning walks are idea 195's tuning walk, on both kinds. This is a measurement, not a win claim. Validity, for every run (one per mesh, texture seed and path kind, scoring walk): every pinned file matches its pin, and no view the rule marks as not needed has a changed plan. PASS means only that the count is valid. It never means that any arm is ahead. The bytes, the run fractions, the costs and the ratios are reported in the detail and the key metrics, never in the verdict.

MEASUREMENT ONLY, plan_206 (the untimed count) on new camera path seeds, coarse and slow paths, with idea 192's stored networks: not a win claim. PASS means the count is valid, never that an arm is ahead.

Scope: scoring walks are NEW camera path seeds (score_path_seed_base plus mesh index), never read by ideas 192, 195 or 196; textures are idea 192's texture seeds with its stored networks. Tuning walks: idea 195's tuning walk, on which idea 192's networks were trained, so the chosen settings are optimistic.

Hysteresis P: 4, read from idea 195's recorded table (the P of idea 195 below feedback on uploaded and stall bytes in every tier, lowest mean upload ratio).

Times (microseconds per view) from idea 196's recorded breakdown. Idea 196 timed them in a separate pass: its own recorded plan step differs from the derived t_plan (see the last two columns). The learned plan step is the slow sort step; feedback_fast uses the bucket step, so t_plan is conservative against every arm here.

| tier | t_net (us per run) | t_plan (us per view) | t_plan_feedback (us per view) | learned plan step recorded in 196 (us) | feedback_fast plan step recorded (us) | t_net share of learned decision |
|---|---:|---:|---:|---:|---:|---:|
| T100k | 6.53 | 21.32 | 11.86 | 14.99 | 10.40 | 23.5 % |
| T250k | 14.65 | 68.95 | 24.42 | 62.04 | 21.47 | 17.5 % |
| T500k | 30.59 | 165.22 | 49.97 | 173.41 | 44.42 | 15.6 % |

Caveats, read before the tables:
- slow steps (each step cut into 8 views) are OUTSIDE what the networks were trained on: the training walk has the coarse steps. The network's inputs on the slow path are built from the two previous poses, as on any path.
- the hysteresis arms (every_view_P, on_demand, on_demand_P_runs) do not include the hysteresis step itself: their costs are LOWER BOUNDS.
- on_demand (plain): a reused decision passes the hysteresis after P views with no new network evidence, because the streak advances on every view. on_demand_P_runs: the streak advances only on run views.
- feedback is charged its full per-view plan (no skipping), so the feedback reference is generous to it.
- cost_plan_when_needed is my addition (the main session's): it counts the plan step only on views the rule cannot skip; cost_plan_every_view is the original cost.
- the setting is chosen by the unchanged rule (lowest cost_plan_every_view among those with upload and stall below feedback on the tuning walk).

Network scores: ["CUDA, idea 192's predict_stacked (torch, inference only)"].

### Path kind: coarse

Median per-view motion of the scoring walk (per tier): T100k 4.05 deg, 3.84 % of the radius; T250k 9.32 deg, 4.70 % of the radius; T500k 8.11 deg, 6.48 % of the radius

Tuning walk motion (per tier): T100k 6.37 deg, 5.14 % of the radius; T250k 6.23 deg, 4.64 % of the radius; T500k 6.43 deg, 5.00 % of the radius

| arm | tier | network runs (share of views) | plan needed (share of views) | plan changed (share of non-run views) | cost_plan_every_view / feedback | cost_plan_when_needed / feedback (my addition) | upload / feedback | stall / feedback | upload MB | stall MB | lower bound |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| feedback | T100k | 0.000 | 1.000 | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 | 50.906 | 28.576 |  |
| feedback | T250k | 0.000 | 1.000 | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 | 101.078 | 60.129 |  |
| feedback | T500k | 0.000 | 1.000 | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 | 234.227 | 147.317 |  |
| learned_192 | T100k | 1.000 | 1.000 | 0.000 | 2.348 | 2.348 | 2.545 | 0.369 | 129.535 | 10.549 |  |
| learned_192 | T250k | 1.000 | 1.000 | 0.000 | 3.424 | 3.424 | 3.534 | 0.082 | 357.241 | 4.948 |  |
| learned_192 | T500k | 1.000 | 1.000 | 0.000 | 3.918 | 3.918 | 2.786 | 0.257 | 652.544 | 37.843 |  |
| every_view_P | T100k | 1.000 | 1.000 | 0.000 | 2.348 | 2.348 | 1.241 | 1.166 | 63.194 | 33.319 | LOWER BOUND (no hysteresis step) |
| every_view_P | T250k | 1.000 | 1.000 | 0.000 | 3.424 | 3.424 | 1.472 | 1.368 | 148.789 | 82.262 | LOWER BOUND (no hysteresis step) |
| every_view_P | T500k | 1.000 | 1.000 | 0.000 | 3.918 | 3.918 | 1.562 | 1.652 | 365.798 | 243.325 | LOWER BOUND (no hysteresis step) |
| on_demand | T100k | 0.264 | 0.813 | 0.195 | 1.943 | 1.607 | 1.170 | 1.197 | 59.577 | 34.213 | LOWER BOUND (no hysteresis step) |
| on_demand | T250k | 0.381 | 0.994 | 0.375 | 3.052 | 3.034 | 1.518 | 1.510 | 153.454 | 90.785 | LOWER BOUND (no hysteresis step) |
| on_demand | T500k | 0.469 | 0.837 | 0.253 | 3.594 | 3.056 | 1.503 | 1.619 | 352.019 | 238.439 | LOWER BOUND (no hysteresis step) |
| on_demand_no_P | T100k | 0.264 | 0.264 | 0.000 | 1.943 | 0.620 | 2.103 | 0.445 | 107.077 | 12.726 |  |
| on_demand_no_P | T250k | 0.381 | 0.381 | 0.000 | 3.052 | 1.303 | 2.989 | 0.112 | 302.142 | 6.713 |  |
| on_demand_no_P | T500k | 0.469 | 0.469 | 0.000 | 3.594 | 1.839 | 2.497 | 0.271 | 584.790 | 39.915 |  |
| on_demand_P_runs | T100k | 0.264 | 0.753 | 0.001 | 1.943 | 1.499 | 1.101 | 1.325 | 56.032 | 37.864 | LOWER BOUND (no hysteresis step) |
| on_demand_P_runs | T250k | 0.381 | 0.981 | 0.001 | 3.052 | 2.999 | 1.587 | 1.953 | 160.414 | 117.430 | LOWER BOUND (no hysteresis step) |
| on_demand_P_runs | T500k | 0.469 | 0.814 | 0.000 | 3.594 | 2.978 | 1.183 | 1.253 | 277.067 | 184.655 | LOWER BOUND (no hysteresis step) |

Tuning grid, tier T100k, coarse path (reference row: every view, hysteresis P 4):
| theta (deg) | d (% of radius) | run fraction | plan needed | cost every view / feedback | cost when needed / feedback | upload / feedback | stall / feedback | rule |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 0 | 1.000 | 1.000 | 2.348 | 2.348 | 1.596 | 1.499 | reference |
| 20 | 10 | 0.472 | 0.881 | 2.058 | 1.843 | 1.571 | 1.543 |  |
| 20 | 25 | 0.304 | 0.819 | 1.965 | 1.639 | 1.495 | 1.484 | CHOSEN (rule not met: lowest stall) |
| 20 | 50 | 0.273 | 0.807 | 1.948 | 1.601 | 1.554 | 1.568 |  |
| 20 | 100 | 0.268 | 0.796 | 1.945 | 1.578 | 1.586 | 1.648 |  |
| 30 | 10 | 0.463 | 0.862 | 2.052 | 1.804 | 1.544 | 1.509 |  |
| 30 | 25 | 0.254 | 0.756 | 1.938 | 1.499 | 1.508 | 1.549 |  |
| 30 | 50 | 0.186 | 0.691 | 1.900 | 1.345 | 1.515 | 1.619 |  |
| 30 | 100 | 0.177 | 0.666 | 1.895 | 1.295 | 1.662 | 1.876 |  |
| 45 | 10 | 0.463 | 0.862 | 2.052 | 1.804 | 1.544 | 1.509 |  |
| 45 | 25 | 0.237 | 0.726 | 1.928 | 1.435 | 1.534 | 1.608 |  |
| 45 | 50 | 0.149 | 0.620 | 1.880 | 1.197 | 1.570 | 1.724 |  |
| 45 | 100 | 0.116 | 0.572 | 1.861 | 1.092 | 1.656 | 1.887 |  |
| 60 | 10 | 0.463 | 0.862 | 2.052 | 1.804 | 1.544 | 1.509 |  |
| 60 | 25 | 0.227 | 0.699 | 1.922 | 1.381 | 1.540 | 1.628 |  |
| 60 | 50 | 0.128 | 0.561 | 1.868 | 1.080 | 1.566 | 1.776 |  |
| 60 | 100 | 0.082 | 0.483 | 1.843 | 0.914 | 1.698 | 2.064 |  |
| 90 | 10 | 0.463 | 0.862 | 2.052 | 1.804 | 1.544 | 1.509 |  |
| 90 | 25 | 0.227 | 0.699 | 1.922 | 1.381 | 1.540 | 1.628 |  |
| 90 | 50 | 0.117 | 0.516 | 1.862 | 0.992 | 1.577 | 1.835 |  |
| 90 | 100 | 0.056 | 0.373 | 1.829 | 0.701 | 1.828 | 2.372 |  |

Tuning grid, tier T250k, coarse path (reference row: every view, hysteresis P 4):
| theta (deg) | d (% of radius) | run fraction | plan needed | cost every view / feedback | cost when needed / feedback | upload / feedback | stall / feedback | rule |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 0 | 1.000 | 1.000 | 3.424 | 3.424 | 1.453 | 1.297 | reference |
| 20 | 10 | 0.431 | 0.878 | 3.082 | 2.738 | 1.481 | 1.369 |  |
| 20 | 25 | 0.298 | 0.822 | 3.002 | 2.501 | 1.420 | 1.312 | CHOSEN (rule not met: lowest stall) |
| 20 | 50 | 0.273 | 0.802 | 2.987 | 2.428 | 1.502 | 1.438 |  |
| 20 | 100 | 0.268 | 0.803 | 2.984 | 2.427 | 1.558 | 1.516 |  |
| 30 | 10 | 0.419 | 0.865 | 3.075 | 2.692 | 1.454 | 1.339 |  |
| 30 | 25 | 0.233 | 0.742 | 2.963 | 2.235 | 1.444 | 1.390 |  |
| 30 | 50 | 0.186 | 0.690 | 2.935 | 2.059 | 1.502 | 1.515 |  |
| 30 | 100 | 0.178 | 0.665 | 2.930 | 1.984 | 1.596 | 1.678 |  |
| 45 | 10 | 0.419 | 0.865 | 3.075 | 2.692 | 1.454 | 1.339 |  |
| 45 | 25 | 0.209 | 0.709 | 2.949 | 2.127 | 1.529 | 1.517 |  |
| 45 | 50 | 0.139 | 0.614 | 2.907 | 1.819 | 1.587 | 1.654 |  |
| 45 | 100 | 0.114 | 0.562 | 2.892 | 1.654 | 1.815 | 1.970 |  |
| 60 | 10 | 0.419 | 0.865 | 3.075 | 2.692 | 1.454 | 1.339 |  |
| 60 | 25 | 0.195 | 0.680 | 2.940 | 2.038 | 1.592 | 1.628 |  |
| 60 | 50 | 0.112 | 0.551 | 2.891 | 1.623 | 1.619 | 1.769 |  |
| 60 | 100 | 0.081 | 0.484 | 2.872 | 1.415 | 2.109 | 2.500 |  |
| 90 | 10 | 0.419 | 0.865 | 3.075 | 2.692 | 1.454 | 1.339 |  |
| 90 | 25 | 0.195 | 0.680 | 2.940 | 2.038 | 1.592 | 1.628 |  |
| 90 | 50 | 0.096 | 0.486 | 2.881 | 1.431 | 1.812 | 2.076 |  |
| 90 | 100 | 0.048 | 0.338 | 2.853 | 0.984 | 2.278 | 2.864 |  |

Tuning grid, tier T500k, coarse path (reference row: every view, hysteresis P 4):
| theta (deg) | d (% of radius) | run fraction | plan needed | cost every view / feedback | cost when needed / feedback | upload / feedback | stall / feedback | rule |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 0 | 1.000 | 1.000 | 3.918 | 3.918 | 1.463 | 1.391 | reference |
| 20 | 10 | 0.469 | 0.895 | 3.593 | 3.245 | 1.399 | 1.333 | CHOSEN (rule not met: lowest stall) |
| 20 | 25 | 0.304 | 0.826 | 3.492 | 2.918 | 1.419 | 1.393 |  |
| 20 | 50 | 0.277 | 0.810 | 3.476 | 2.846 | 1.515 | 1.537 |  |
| 20 | 100 | 0.269 | 0.803 | 3.471 | 2.820 | 1.567 | 1.610 |  |
| 30 | 10 | 0.458 | 0.888 | 3.587 | 3.217 | 1.401 | 1.342 |  |
| 30 | 25 | 0.248 | 0.761 | 3.458 | 2.669 | 1.416 | 1.426 |  |
| 30 | 50 | 0.187 | 0.693 | 3.421 | 2.404 | 1.583 | 1.703 |  |
| 30 | 100 | 0.177 | 0.670 | 3.415 | 2.322 | 1.676 | 1.835 |  |
| 45 | 10 | 0.458 | 0.888 | 3.587 | 3.217 | 1.401 | 1.342 |  |
| 45 | 25 | 0.229 | 0.739 | 3.447 | 2.583 | 1.453 | 1.473 |  |
| 45 | 50 | 0.146 | 0.631 | 3.396 | 2.177 | 1.671 | 1.816 |  |
| 45 | 100 | 0.114 | 0.560 | 3.376 | 1.923 | 1.881 | 2.085 |  |
| 60 | 10 | 0.458 | 0.888 | 3.587 | 3.217 | 1.401 | 1.342 |  |
| 60 | 25 | 0.219 | 0.719 | 3.440 | 2.511 | 1.514 | 1.567 |  |
| 60 | 50 | 0.125 | 0.588 | 3.383 | 2.022 | 1.776 | 1.988 |  |
| 60 | 100 | 0.082 | 0.488 | 3.356 | 1.663 | 2.068 | 2.403 |  |
| 90 | 10 | 0.458 | 0.888 | 3.587 | 3.217 | 1.401 | 1.342 |  |
| 90 | 25 | 0.219 | 0.719 | 3.440 | 2.511 | 1.514 | 1.567 |  |
| 90 | 50 | 0.113 | 0.541 | 3.375 | 1.857 | 1.862 | 2.132 |  |
| 90 | 100 | 0.053 | 0.362 | 3.338 | 1.230 | 2.270 | 2.761 |  |

### Path kind: slow

Median per-view motion of the scoring walk (per tier): T100k 0.51 deg, 0.48 % of the radius; T250k 1.17 deg, 0.59 % of the radius; T500k 1.01 deg, 0.81 % of the radius

Tuning walk motion (per tier): T100k 0.80 deg, 0.64 % of the radius; T250k 0.78 deg, 0.58 % of the radius; T500k 0.80 deg, 0.62 % of the radius

| arm | tier | network runs (share of views) | plan needed (share of views) | plan changed (share of non-run views) | cost_plan_every_view / feedback | cost_plan_when_needed / feedback (my addition) | upload / feedback | stall / feedback | upload MB | stall MB | lower bound |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| feedback | T100k | 0.000 | 1.000 | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 | 61.712 | 35.622 |  |
| feedback | T250k | 0.000 | 1.000 | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 | 134.211 | 77.087 |  |
| feedback | T500k | 0.000 | 1.000 | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 | 381.092 | 224.678 |  |
| learned_192 | T100k | 1.000 | 1.000 | 0.000 | 2.348 | 2.348 | 3.794 | 2.052 | 234.146 | 73.092 |  |
| learned_192 | T250k | 1.000 | 1.000 | 0.000 | 3.424 | 3.424 | 3.921 | 0.631 | 526.257 | 48.668 |  |
| learned_192 | T500k | 1.000 | 1.000 | 0.000 | 3.918 | 3.918 | 3.107 | 1.382 | 1183.918 | 310.487 |  |
| every_view_P | T100k | 1.000 | 1.000 | 0.000 | 2.348 | 2.348 | 4.090 | 5.755 | 252.398 | 205.019 | LOWER BOUND (no hysteresis step) |
| every_view_P | T250k | 1.000 | 1.000 | 0.000 | 3.424 | 3.424 | 4.088 | 5.712 | 548.654 | 440.336 | LOWER BOUND (no hysteresis step) |
| every_view_P | T500k | 1.000 | 1.000 | 0.000 | 3.918 | 3.918 | 4.471 | 6.635 | 1703.730 | 1490.786 | LOWER BOUND (no hysteresis step) |
| on_demand | T100k | 0.198 | 0.771 | 0.086 | 1.907 | 1.496 | 3.875 | 5.454 | 239.104 | 194.273 | LOWER BOUND (no hysteresis step) |
| on_demand | T250k | 0.172 | 0.885 | 0.139 | 2.927 | 2.603 | 4.197 | 5.943 | 563.250 | 458.118 | LOWER BOUND (no hysteresis step) |
| on_demand | T500k | 0.189 | 0.701 | 0.137 | 3.422 | 2.433 | 4.410 | 6.576 | 1680.658 | 1477.439 | LOWER BOUND (no hysteresis step) |
| on_demand_no_P | T100k | 0.198 | 0.198 | 0.000 | 1.907 | 0.465 | 3.282 | 1.910 | 202.527 | 68.041 |  |
| on_demand_no_P | T250k | 0.172 | 0.172 | 0.000 | 2.927 | 0.589 | 3.072 | 0.629 | 412.299 | 48.516 |  |
| on_demand_no_P | T500k | 0.189 | 0.189 | 0.000 | 3.422 | 0.741 | 2.654 | 1.350 | 1011.301 | 303.414 |  |
| on_demand_P_runs | T100k | 0.198 | 0.724 | 0.001 | 1.907 | 1.410 | 4.248 | 6.336 | 262.155 | 225.695 | LOWER BOUND (no hysteresis step) |
| on_demand_P_runs | T250k | 0.172 | 0.753 | 0.000 | 2.927 | 2.230 | 4.826 | 7.447 | 647.703 | 574.093 | LOWER BOUND (no hysteresis step) |
| on_demand_P_runs | T500k | 0.189 | 0.610 | 0.000 | 3.422 | 2.133 | 4.993 | 7.766 | 1902.740 | 1744.908 | LOWER BOUND (no hysteresis step) |

Tuning grid, tier T100k, slow path (reference row: every view, hysteresis P 4):
| theta (deg) | d (% of radius) | run fraction | plan needed | cost every view / feedback | cost when needed / feedback | upload / feedback | stall / feedback | rule |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 0 | 1.000 | 1.000 | 2.348 | 2.348 | 4.193 | 5.008 | reference |
| 1 | 0.5 | 0.738 | 0.981 | 2.204 | 2.171 | 4.214 | 5.039 |  |
| 1 | 1 | 0.657 | 0.967 | 2.160 | 2.100 | 4.255 | 5.103 |  |
| 1 | 2 | 0.613 | 0.955 | 2.135 | 2.054 | 4.250 | 5.093 |  |
| 1 | 4 | 0.610 | 0.955 | 2.134 | 2.053 | 4.247 | 5.091 |  |
| 2 | 0.5 | 0.724 | 0.976 | 2.196 | 2.154 | 4.231 | 5.065 |  |
| 2 | 1 | 0.565 | 0.933 | 2.109 | 1.987 | 4.311 | 5.180 |  |
| 2 | 2 | 0.442 | 0.896 | 2.041 | 1.854 | 4.205 | 5.037 |  |
| 2 | 4 | 0.352 | 0.877 | 1.991 | 1.770 | 4.264 | 5.136 |  |
| 4 | 0.5 | 0.724 | 0.976 | 2.196 | 2.154 | 4.231 | 5.065 |  |
| 4 | 1 | 0.552 | 0.926 | 2.102 | 1.968 | 4.262 | 5.115 |  |
| 4 | 2 | 0.386 | 0.852 | 2.010 | 1.744 | 4.443 | 5.373 |  |
| 4 | 4 | 0.249 | 0.801 | 1.935 | 1.577 | 4.184 | 5.036 | CHOSEN (rule not met: lowest stall) |
| 8 | 0.5 | 0.724 | 0.976 | 2.196 | 2.154 | 4.231 | 5.065 |  |
| 8 | 1 | 0.552 | 0.926 | 2.102 | 1.968 | 4.262 | 5.115 |  |
| 8 | 2 | 0.379 | 0.842 | 2.006 | 1.722 | 4.235 | 5.095 |  |
| 8 | 4 | 0.216 | 0.743 | 1.916 | 1.455 | 4.221 | 5.098 |  |
| 16 | 0.5 | 0.724 | 0.976 | 2.196 | 2.154 | 4.231 | 5.065 |  |
| 16 | 1 | 0.552 | 0.926 | 2.102 | 1.968 | 4.262 | 5.115 |  |
| 16 | 2 | 0.379 | 0.842 | 2.006 | 1.722 | 4.235 | 5.095 |  |
| 16 | 4 | 0.212 | 0.733 | 1.914 | 1.434 | 4.222 | 5.107 |  |

Tuning grid, tier T250k, slow path (reference row: every view, hysteresis P 4):
| theta (deg) | d (% of radius) | run fraction | plan needed | cost every view / feedback | cost when needed / feedback | upload / feedback | stall / feedback | rule |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 0 | 1.000 | 1.000 | 3.424 | 3.424 | 4.429 | 5.639 | reference |
| 1 | 0.5 | 0.730 | 0.980 | 3.261 | 3.206 | 4.409 | 5.603 |  |
| 1 | 1 | 0.648 | 0.970 | 3.213 | 3.128 | 4.390 | 5.575 |  |
| 1 | 2 | 0.612 | 0.960 | 3.191 | 3.079 | 4.437 | 5.649 |  |
| 1 | 4 | 0.609 | 0.961 | 3.189 | 3.078 | 4.394 | 5.588 |  |
| 2 | 0.5 | 0.711 | 0.974 | 3.250 | 3.178 | 4.382 | 5.558 |  |
| 2 | 1 | 0.529 | 0.934 | 3.141 | 2.956 | 4.361 | 5.534 |  |
| 2 | 2 | 0.409 | 0.903 | 3.069 | 2.794 | 4.450 | 5.670 |  |
| 2 | 4 | 0.352 | 0.887 | 3.035 | 2.716 | 4.466 | 5.700 |  |
| 4 | 0.5 | 0.711 | 0.974 | 3.250 | 3.178 | 4.382 | 5.558 |  |
| 4 | 1 | 0.513 | 0.925 | 3.131 | 2.918 | 4.417 | 5.618 |  |
| 4 | 2 | 0.337 | 0.858 | 3.026 | 2.625 | 4.411 | 5.619 |  |
| 4 | 4 | 0.235 | 0.811 | 2.964 | 2.431 | 4.409 | 5.631 |  |
| 8 | 0.5 | 0.711 | 0.974 | 3.250 | 3.178 | 4.382 | 5.558 |  |
| 8 | 1 | 0.513 | 0.925 | 3.131 | 2.918 | 4.417 | 5.618 |  |
| 8 | 2 | 0.328 | 0.848 | 3.020 | 2.591 | 4.428 | 5.647 |  |
| 8 | 4 | 0.191 | 0.750 | 2.938 | 2.233 | 4.310 | 5.504 | CHOSEN (rule not met: lowest stall) |
| 16 | 0.5 | 0.711 | 0.974 | 3.250 | 3.178 | 4.382 | 5.558 |  |
| 16 | 1 | 0.513 | 0.925 | 3.131 | 2.918 | 4.417 | 5.618 |  |
| 16 | 2 | 0.328 | 0.848 | 3.020 | 2.591 | 4.428 | 5.647 |  |
| 16 | 4 | 0.186 | 0.735 | 2.935 | 2.186 | 4.457 | 5.735 |  |

Tuning grid, tier T500k, slow path (reference row: every view, hysteresis P 4):
| theta (deg) | d (% of radius) | run fraction | plan needed | cost every view / feedback | cost when needed / feedback | upload / feedback | stall / feedback | rule |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 0 | 1.000 | 1.000 | 3.918 | 3.918 | 4.837 | 6.416 | reference |
| 1 | 0.5 | 0.752 | 0.988 | 3.767 | 3.728 | 4.760 | 6.294 |  |
| 1 | 1 | 0.661 | 0.973 | 3.711 | 3.621 | 4.836 | 6.409 |  |
| 1 | 2 | 0.613 | 0.965 | 3.682 | 3.566 | 4.803 | 6.361 |  |
| 1 | 4 | 0.610 | 0.965 | 3.680 | 3.564 | 4.749 | 6.280 |  |
| 2 | 0.5 | 0.738 | 0.985 | 3.758 | 3.710 | 4.695 | 6.198 |  |
| 2 | 1 | 0.566 | 0.950 | 3.653 | 3.489 | 4.819 | 6.382 |  |
| 2 | 2 | 0.425 | 0.913 | 3.567 | 3.280 | 4.774 | 6.314 |  |
| 2 | 4 | 0.354 | 0.899 | 3.523 | 3.188 | 4.738 | 6.267 |  |
| 4 | 0.5 | 0.738 | 0.985 | 3.758 | 3.710 | 4.695 | 6.198 |  |
| 4 | 1 | 0.555 | 0.945 | 3.646 | 3.466 | 4.664 | 6.149 |  |
| 4 | 2 | 0.368 | 0.883 | 3.532 | 3.144 | 4.724 | 6.245 |  |
| 4 | 4 | 0.244 | 0.829 | 3.456 | 2.891 | 4.693 | 6.207 |  |
| 8 | 0.5 | 0.738 | 0.985 | 3.758 | 3.710 | 4.695 | 6.198 |  |
| 8 | 1 | 0.555 | 0.945 | 3.646 | 3.466 | 4.664 | 6.149 |  |
| 8 | 2 | 0.361 | 0.877 | 3.527 | 3.120 | 4.676 | 6.179 |  |
| 8 | 4 | 0.210 | 0.783 | 3.435 | 2.716 | 4.625 | 6.103 |  |
| 16 | 0.5 | 0.738 | 0.985 | 3.758 | 3.710 | 4.695 | 6.198 |  |
| 16 | 1 | 0.555 | 0.945 | 3.646 | 3.466 | 4.664 | 6.149 |  |
| 16 | 2 | 0.361 | 0.877 | 3.527 | 3.120 | 4.676 | 6.179 |  |
| 16 | 4 | 0.206 | 0.773 | 3.432 | 2.681 | 4.545 | 5.987 | CHOSEN (rule not met: lowest stall) |

Chosen setting per tier and path kind (tuning walks):
- T100k coarse: theta 20 deg, d 25 % of the radius; rule met: no (lowest stall ratio)
- T100k slow: theta 4 deg, d 4 % of the radius; rule met: no (lowest stall ratio)
- T250k coarse: theta 20 deg, d 25 % of the radius; rule met: no (lowest stall ratio)
- T250k slow: theta 8 deg, d 4 % of the radius; rule met: no (lowest stall ratio)
- T500k coarse: theta 20 deg, d 10 % of the radius; rule met: no (lowest stall ratio)
- T500k slow: theta 16 deg, d 4 % of the radius; rule met: no (lowest stall ratio)

Ahead on all three in every tier (one line per path kind):
- coarse path: ahead on all three in every tier: no (on_demand arm; cost_plan_when_needed (my addition), upload bytes and stall bytes all below feedback's in every tier; a lower bound on cost, see the caveats).
- slow path: ahead on all three in every tier: no (on_demand arm; cost_plan_when_needed (my addition), upload bytes and stall bytes all below feedback's in every tier; a lower bound on cost, see the caveats).
- Scoring paths left out because the 1 % budget does not bind on them (every plan is the same): 3: T100k_1|20280200|score|coarse, T100k_1|20280200|score|slow, T500k_3|20280100|score|coarse. My setup choice, not in the plan.

GPU batch (inference only, reported): {"status": "measured", "device_name": "NVIDIA GeForce RTX 3080 Laptop GPU", "torch": "2.8.0+cu126", "batches": {"1": {"per_call_us": 303.4999999727006, "per_view_us": 303.4999999727006}, "2": {"per_call_us": 304.3000000388929, "per_view_us": 152.15000001944645}, "4": {"per_call_us": 310.44999991536315, "per_view_us": 77.61249997884079}, "8": {"per_call_us": 322.60000011774537, "per_view_us": 40.32.

## What this does not say

- Bytes, counts and per-part times; no frame time is measured in this step (the timed step is not built).
- The decision cost is a model of idea 196's recorded times, not a measurement here.
- The scoring walks have no stored count to check parity against.
- A valid count is never a win.
