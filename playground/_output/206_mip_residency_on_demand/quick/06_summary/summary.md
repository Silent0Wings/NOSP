# 206_mip_residency_on_demand - untimed count (quick run)

gate: idea 206, the untimed count of plan_206 (texture level prefetch with the network run only when the camera has moved): validity of the count. Scope: the scoring walks are new camera path seeds (score_path_seed_base plus the mesh index; never read by ideas 192, 195 or 196), each on two path kinds (coarse, and slow = each step cut into 8 views), with idea 192's textures seeds 20280100, 20280200 and 20280300 and idea 192's stored networks; the tuning walks are idea 195's tuning walk, on both kinds. This is a measurement, not a win claim. Validity, for every run (one per mesh, texture seed and path kind, scoring walk): every pinned file matches its pin, and no view the rule marks as not needed has a changed plan. PASS means only that the count is valid. It never means that any arm is ahead. The bytes, the run fractions, the costs and the ratios are reported in the detail and the key metrics, never in the verdict.

MEASUREMENT ONLY, plan_206 (the untimed count) on new camera path seeds, coarse and slow paths, with idea 192's stored networks: not a win claim. PASS means the count is valid, never that an arm is ahead.

Scope: scoring walks are NEW camera path seeds (score_path_seed_base plus mesh index), never read by ideas 192, 195 or 196; textures are idea 192's texture seeds with its stored networks. Tuning walks: idea 195's tuning walk, on which idea 192's networks were trained, so the chosen settings are optimistic.

Hysteresis P: 4, read from idea 195's recorded table (the P of idea 195 below feedback on uploaded and stall bytes in every tier, lowest mean upload ratio).

Times (microseconds per view) from idea 196's recorded breakdown. Idea 196 timed them in a separate pass: its own recorded plan step differs from the derived t_plan (see the last two columns). The learned plan step is the slow sort step; feedback_fast uses the bucket step, so t_plan is conservative against every arm here.

| tier | t_net (us per run) | t_plan (us per view) | t_plan_feedback (us per view) | learned plan step recorded in 196 (us) | feedback_fast plan step recorded (us) | t_net share of learned decision |
|---|---:|---:|---:|---:|---:|---:|
| T100k | 6.53 | 21.32 | 11.86 | 14.99 | 10.40 | 23.5 % |

Caveats, read before the tables:
- slow steps (each step cut into 8 views) are OUTSIDE what the networks were trained on: the training walk has the coarse steps. The network's inputs on the slow path are built from the two previous poses, as on any path.
- the hysteresis arms (every_view_P, on_demand, on_demand_P_runs) do not include the hysteresis step itself: their costs are LOWER BOUNDS.
- on_demand (plain): a reused decision passes the hysteresis after P views with no new network evidence, because the streak advances on every view. on_demand_P_runs: the streak advances only on run views.
- feedback is charged its full per-view plan (no skipping), so the feedback reference is generous to it.
- cost_plan_when_needed is my addition (the main session's): it counts the plan step only on views the rule cannot skip; cost_plan_every_view is the original cost.
- the setting is chosen by the unchanged rule (lowest cost_plan_every_view among those with upload and stall below feedback on the tuning walk).

Network scores: ["CUDA, idea 192's predict_stacked (torch, inference only)"].

### Path kind: coarse

Median per-view motion of the scoring walk (per tier): T100k 4.05 deg, 3.84 % of the radius

Tuning walk motion (per tier): T100k 6.56 deg, 4.95 % of the radius

| arm | tier | network runs (share of views) | plan needed (share of views) | plan changed (share of non-run views) | cost_plan_every_view / feedback | cost_plan_when_needed / feedback (my addition) | upload / feedback | stall / feedback | upload MB | stall MB | lower bound |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| feedback | T100k | 0.000 | 1.000 | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 | 7.630 | 3.629 |  |
| learned_192 | T100k | 1.000 | 1.000 | 0.000 | 2.348 | 2.348 | 3.073 | 0.291 | 23.449 | 1.057 |  |
| every_view_P | T100k | 1.000 | 1.000 | 0.000 | 2.348 | 2.348 | 1.412 | 0.724 | 10.774 | 2.628 | LOWER BOUND (no hysteresis step) |
| on_demand | T100k | 0.358 | 0.789 | 0.248 | 1.995 | 1.616 | 1.334 | 0.778 | 10.176 | 2.822 | LOWER BOUND (no hysteresis step) |
| on_demand_no_P | T100k | 0.358 | 0.358 | 0.000 | 1.995 | 0.842 | 2.670 | 0.339 | 20.368 | 1.232 |  |
| on_demand_P_runs | T100k | 0.358 | 0.726 | 0.000 | 1.995 | 1.503 | 1.227 | 0.947 | 9.359 | 3.438 | LOWER BOUND (no hysteresis step) |

Tuning grid, tier T100k, coarse path (reference row: every view, hysteresis P 4):
| theta (deg) | d (% of radius) | run fraction | plan needed | cost every view / feedback | cost when needed / feedback | upload / feedback | stall / feedback | rule |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 0 | 1.000 | 1.000 | 2.348 | 2.348 | 2.023 | 2.050 | reference |
| 20 | 10 | 0.455 | 0.876 | 2.048 | 1.825 | 1.897 | 1.971 | CHOSEN (rule not met: lowest stall) |

### Path kind: slow

Median per-view motion of the scoring walk (per tier): T100k 0.51 deg, 0.48 % of the radius

Tuning walk motion (per tier): T100k 0.82 deg, 0.62 % of the radius

| arm | tier | network runs (share of views) | plan needed (share of views) | plan changed (share of non-run views) | cost_plan_every_view / feedback | cost_plan_when_needed / feedback (my addition) | upload / feedback | stall / feedback | upload MB | stall MB | lower bound |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| feedback | T100k | 0.000 | 1.000 | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.625 | 5.387 |  |
| learned_192 | T100k | 1.000 | 1.000 | 0.000 | 2.348 | 2.348 | 4.064 | 2.121 | 43.183 | 11.424 |  |
| every_view_P | T100k | 1.000 | 1.000 | 0.000 | 2.348 | 2.348 | 3.255 | 4.187 | 34.581 | 22.555 | LOWER BOUND (no hysteresis step) |
| on_demand | T100k | 0.653 | 0.964 | 0.077 | 2.157 | 2.092 | 3.249 | 4.187 | 34.524 | 22.555 | LOWER BOUND (no hysteresis step) |
| on_demand_no_P | T100k | 0.653 | 0.653 | 0.000 | 2.157 | 1.533 | 4.039 | 2.121 | 42.911 | 11.424 |  |
| on_demand_P_runs | T100k | 0.653 | 0.956 | 0.001 | 2.157 | 2.077 | 3.242 | 4.187 | 34.450 | 22.555 | LOWER BOUND (no hysteresis step) |

Tuning grid, tier T100k, slow path (reference row: every view, hysteresis P 4):
| theta (deg) | d (% of radius) | run fraction | plan needed | cost every view / feedback | cost when needed / feedback | upload / feedback | stall / feedback | rule |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 0 | 1.000 | 1.000 | 2.348 | 2.348 | 5.195 | 6.224 | reference |
| 1 | 0.5 | 0.731 | 0.983 | 2.200 | 2.169 | 5.191 | 6.221 | CHOSEN (rule not met: lowest stall) |

Chosen setting per tier and path kind (tuning walks):
- T100k coarse: theta 20 deg, d 10 % of the radius; rule met: no (lowest stall ratio)
- T100k slow: theta 1 deg, d 0.5 % of the radius; rule met: no (lowest stall ratio)

Ahead on all three in every tier (one line per path kind):
- coarse path: ahead on all three in every tier: no (on_demand arm; cost_plan_when_needed (my addition), upload bytes and stall bytes all below feedback's in every tier; a lower bound on cost, see the caveats).
- slow path: ahead on all three in every tier: no (on_demand arm; cost_plan_when_needed (my addition), upload bytes and stall bytes all below feedback's in every tier; a lower bound on cost, see the caveats).
- Scoring paths left out because the 1 % budget does not bind on them (every plan is the same): 2: T100k_1|20280200|score|coarse, T100k_1|20280200|score|slow. My setup choice, not in the plan.

GPU batch (inference only, reported): {"status": "measured", "device_name": "NVIDIA GeForce RTX 3080 Laptop GPU", "torch": "2.8.0+cu126", "batches": {"1": {"per_call_us": 302.09999999897263, "per_view_us": 302.09999999897263}, "2": {"per_call_us": 302.8000000000475, "per_view_us": 151.40000000002374}, "4": {"per_call_us": 308.7499999985255, "per_view_us": 77.18749999963137}, "8": {"per_call_us": 323.50000000036516, "per_view_us": 40.4.

## What this does not say

- Bytes, counts and per-part times; no frame time is measured in this step (the timed step is not built).
- The decision cost is a model of idea 196's recorded times, not a measurement here.
- The scoring walks have no stored count to check parity against.
- A valid count is never a win.
