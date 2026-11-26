# 192_mip_residency_timed_retry - step 1 count (full run)

gate: idea 192, step 1: validity of the untimed pre-check count for the timed retry of loser 113 (plan_192 sections 3 to 5, stages 1, 3, 4 and 5): for every mesh of idea 113's stored output (9 meshes), the need masks recomputed from the stored poses and patches equal the stored ones; the 1 % byte budget binds on every fresh texture seed (20280100, 20280200, 20280300) and on both camera paths (113's stored walk and each of its steps split into 8); and the learned arm is not degenerate for any of its 3 model seeds. PASS means only that the count is VALID. The room of the learned arm against the previous-frame feedback, the charged upload ratio against the cap of 1.5, the decision cost and the build rule are reported in the detail and the key metrics, never in the verdict.

COUNT ONLY, step 1 of plan 192. PASS means the count is VALID, never that 113 or any method wins. The build decision (room on the coarse path in every tier: build the tool; under 2 %: 192 rests; mixed: to the owner) is written in the detail. The fine path is reported only. Not built here: the C++ tool, the schedule and the timing stages.

Coarse-path build rule on the tier medians (2 % reads as room): room. Outcome: room on the coarse path in every tier: build the tool (the owner decides the next step).
Waste cap (charged upload ratio against feedback, from the view after the first scored one): 1.5.

| path | tier | meshes | median room (%) | CI lower | CI upper | charge ratio median | charge ratio max | charge ratio max with cold fill | cap holds |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| coarse | T100k | 3 | 9.166 | 5.271 | 11.646 | 4.842 | 9.079 | 7.482 | NO |
| coarse | T250k | 3 | 11.291 | 7.930 | 13.998 | 5.142 | 10.756 | 8.502 | NO |
| coarse | T500k | 3 | 13.294 | 10.379 | 15.052 | 5.342 | 6.335 | 5.631 | NO |
| fine | T100k | 3 | -18.949 | -28.630 | -9.689 | 6.864 | 10.872 | 9.316 | NO |
| fine | T250k | 3 | -20.724 | -25.246 | -15.972 | 5.305 | 10.947 | 9.280 | NO |
| fine | T500k | 3 | -30.696 | -32.535 | -28.712 | 8.393 | 13.045 | 12.176 | NO |

Validity rows (GateSpec, one per mesh): T100k_1 labels yes, budget binds yes, learned not degenerate yes, T100k_2 labels yes, budget binds yes, learned not degenerate yes, T100k_3 labels yes, budget binds yes, learned not degenerate yes, T250k_1 labels yes, budget binds yes, learned not degenerate yes, T250k_2 labels yes, budget binds yes, learned not degenerate yes, T250k_3 labels yes, budget binds yes, learned not degenerate yes, T500k_1 labels yes, budget binds yes, learned not degenerate yes, T500k_2 labels yes, budget binds yes, learned not degenerate yes, T500k_3 labels yes, budget binds yes, learned not degenerate yes

Room: the learned arm against the previous-frame feedback, in percent of the needed bytes. Per mesh the worst model seed, then the worst texture seed. CI: 95 % percentile bootstrap over the 36 direction ids, joint across the tier's meshes (10000 resamples, seed 20261109). Budget 1.0 % of all mip bytes.

Prefetch is planned and not present after the previous view; stall is needed and not planned (113's miss).


## Breakdown by part (bytes and calls summed over the tier's meshes and texture seeds)

| path | tier | arm | missed MB | prefetch MB | stall MB | charged MB | first view MB | share prefetch (%) | share stall (%) | missed calls/view | charged calls/view | peak resident MB |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| coarse | T100k | feedback | 52.343 | 32.857 | 52.343 | 85.200 | 11.031 | 38.6 | 61.4 | 0.96 | 7.55 | 2.808 |
| coarse | T100k | oracle | 5.243 | 80.743 | 5.243 | 85.986 | 10.867 | 93.9 | 6.1 | 0.01 | 7.67 | 2.251 |
| coarse | T100k | distance | 68.145 | 105.496 | 68.145 | 173.641 | 11.195 | 60.8 | 39.2 | 1.40 | 10.42 | 3.087 |
| coarse | T100k | constant | 177.406 | 11.948 | 177.406 | 189.354 | 13.390 | 6.3 | 93.7 | 4.49 | 8.68 | 3.218 |
| coarse | T100k | learned | 19.693 | 341.973 | 19.693 | 361.667 | 10.795 | 94.6 | 5.4 | 0.27 | 19.63 | 2.743 |
| coarse | T250k | feedback | 106.004 | 59.794 | 106.004 | 165.798 | 21.922 | 36.1 | 63.9 | 2.23 | 13.17 | 4.261 |
| coarse | T250k | oracle | 0.000 | 165.962 | 0.000 | 165.962 | 22.119 | 100.0 | 0.0 | 0.00 | 13.18 | 2.950 |
| coarse | T250k | distance | 144.564 | 212.292 | 144.564 | 356.856 | 22.413 | 59.5 | 40.5 | 3.29 | 19.33 | 4.375 |
| coarse | T250k | constant | 379.601 | 24.920 | 379.601 | 404.521 | 28.263 | 6.2 | 93.8 | 10.58 | 19.29 | 4.621 |
| coarse | T250k | learned | 28.137 | 766.071 | 28.137 | 794.209 | 21.491 | 96.5 | 3.5 | 0.86 | 28.95 | 4.240 |
| coarse | T500k | feedback | 227.230 | 104.475 | 227.230 | 331.705 | 41.151 | 31.5 | 68.5 | 4.35 | 25.28 | 8.052 |
| coarse | T500k | oracle | 0.000 | 332.524 | 0.000 | 332.524 | 40.757 | 100.0 | 0.0 | 0.00 | 25.33 | 6.152 |
| coarse | T500k | distance | 326.484 | 433.351 | 326.484 | 759.835 | 44.280 | 57.0 | 43.0 | 6.30 | 36.96 | 8.576 |
| coarse | T500k | constant | 886.964 | 50.195 | 886.964 | 937.159 | 61.385 | 5.4 | 94.6 | 19.75 | 37.21 | 9.035 |
| coarse | T500k | learned | 51.903 | 1496.309 | 51.903 | 1548.212 | 39.589 | 96.6 | 3.4 | 2.04 | 45.81 | 7.630 |
| fine | T100k | feedback | 71.835 | 44.268 | 71.835 | 116.103 | 11.039 | 38.1 | 61.9 | 0.14 | 1.13 | 2.743 |
| fine | T100k | oracle | 13.107 | 102.684 | 13.107 | 115.791 | 10.924 | 88.7 | 11.3 | 0.00 | 1.13 | 2.251 |
| fine | T100k | distance | 54.698 | 145.713 | 54.698 | 200.411 | 10.924 | 72.7 | 27.3 | 0.04 | 1.56 | 2.726 |
| fine | T100k | constant | 1416.479 | 11.940 | 1416.479 | 1428.419 | 13.054 | 0.8 | 99.2 | 4.48 | 5.00 | 3.218 |
| fine | T100k | learned | 345.682 | 244.346 | 345.682 | 590.028 | 11.714 | 41.4 | 58.6 | 1.54 | 4.18 | 2.997 |
| fine | T250k | feedback | 150.831 | 102.776 | 150.831 | 253.607 | 21.387 | 40.5 | 59.5 | 0.34 | 2.10 | 4.048 |
| fine | T250k | oracle | 0.000 | 253.591 | 0.000 | 253.591 | 21.420 | 100.0 | 0.0 | 0.00 | 2.10 | 2.950 |
| fine | T250k | distance | 40.468 | 308.612 | 40.468 | 349.081 | 21.420 | 88.4 | 11.6 | 0.08 | 2.64 | 4.080 |
| fine | T250k | constant | 3093.987 | 24.828 | 3093.987 | 3118.815 | 28.269 | 0.8 | 99.2 | 10.58 | 11.66 | 5.511 |
| fine | T250k | learned | 873.544 | 448.043 | 873.544 | 1321.587 | 22.081 | 33.9 | 66.1 | 5.62 | 9.31 | 5.294 |
| fine | T500k | feedback | 312.738 | 202.672 | 312.738 | 515.410 | 39.979 | 39.3 | 60.7 | 0.67 | 4.05 | 7.528 |
| fine | T500k | oracle | 0.000 | 515.377 | 0.000 | 515.377 | 39.946 | 100.0 | 0.0 | 0.00 | 4.05 | 6.152 |
| fine | T500k | distance | 89.653 | 592.792 | 89.653 | 682.445 | 39.946 | 86.9 | 13.1 | 0.15 | 4.94 | 7.764 |
| fine | T500k | constant | 7218.446 | 50.055 | 7218.446 | 7268.502 | 60.295 | 0.7 | 99.3 | 19.71 | 21.87 | 9.035 |
| fine | T500k | learned | 3151.242 | 697.049 | 3151.242 | 3848.291 | 48.734 | 18.1 | 81.9 | 16.57 | 22.13 | 8.918 |

Decision cost per view, microseconds, one coarse combination per tier. Power plan: Turbo. Table is read as Turbo.

| tier | combination | part | p50 | p95 | n |
|---|---|---|---:|---:|---:|
| T100k | T100k_2|20280100|coarse | network, GPU, batch 1 (input and answer moved, synchronized) | 299.90 | 330.62 | 200 |
| T100k | T100k_2|20280100|coarse | network, CPU torch, batch 1, one thread | 33.30 | 39.53 | 200 |
| T100k | T100k_2|20280100|coarse | network, GPU, all scored views batched, per view | 4.20 | 8.75 | 5 |
| T100k | T100k_2|20280100|coarse | feedback plan step, Python (not the C++ tool) | 367.50 | 392.92 | 106 |
| T250k | T250k_1|20280100|coarse | network, GPU, batch 1 (input and answer moved, synchronized) | 303.80 | 362.65 | 200 |
| T250k | T250k_1|20280100|coarse | network, CPU torch, batch 1, one thread | 37.90 | 46.63 | 200 |
| T250k | T250k_1|20280100|coarse | network, GPU, all scored views batched, per view | 11.35 | 12.24 | 5 |
| T250k | T250k_1|20280100|coarse | feedback plan step, Python (not the C++ tool) | 664.45 | 712.57 | 106 |
| T500k | T500k_2|20280100|coarse | network, GPU, batch 1 (input and answer moved, synchronized) | 305.55 | 327.95 | 200 |
| T500k | T500k_2|20280100|coarse | network, CPU torch, batch 1, one thread | 47.90 | 56.54 | 200 |
| T500k | T500k_2|20280100|coarse | network, GPU, all scored views batched, per view | 17.14 | 17.20 | 5 |
| T500k | T500k_2|20280100|coarse | feedback plan step, Python (not the C++ tool) | 1238.55 | 1284.30 | 106 |

Largest part: of the learned arm's charged upload bytes on the coarse path, the largest part is T100k prefetch (94.6 %), T250k prefetch (96.5 %), T500k prefetch (96.6 %). Decision cost per view, measured (p50, Turbo read): T100k: network CPU batch 1 33.3 us, GPU batch 1 299.9 us, GPU batched 4.2 us per view; T250k: network CPU batch 1 37.9 us, GPU batch 1 303.8 us, GPU batched 11.3 us per view; T500k: network CPU batch 1 47.9 us, GPU batch 1 305.5 us, GPU batched 17.1 us per view. The feedback plan step is Python, not the C++ tool, and is not added to the network time here: T100k: 367.5 us; T250k: 664.4 us; T500k: 1238.6 us. Whether the decision cost is small or large against the upload it saves cannot be judged yet: upload time is not measured at this step (bytes and calls only); it is measured only once the tool exists.

## What this does not say

- Bytes and calls, not time. Upload time and stall cost per call are not measured at this step.
- Textures are synthetic; the visibility test is a centre test, as in 113.
- A room result is never a win. It only permits building the timed tool.
