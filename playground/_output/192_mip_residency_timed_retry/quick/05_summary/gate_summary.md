# 192_mip_residency_timed_retry - step 1 count (quick run)

gate: idea 192, step 1: validity of the untimed pre-check count for the timed retry of loser 113 (plan_192 sections 3 to 5, stages 1, 3, 4 and 5): for every mesh of idea 113's stored output (9 meshes), the need masks recomputed from the stored poses and patches equal the stored ones; the 1 % byte budget binds on every fresh texture seed (20280100, 20280200, 20280300) and on both camera paths (113's stored walk and each of its steps split into 8); and the learned arm is not degenerate for any of its 3 model seeds. PASS means only that the count is VALID. The room of the learned arm against the previous-frame feedback, the charged upload ratio against the cap of 1.5, the decision cost and the build rule are reported in the detail and the key metrics, never in the verdict.

COUNT ONLY, step 1 of plan 192. PASS means the count is VALID, never that 113 or any method wins. The build decision (room on the coarse path in every tier: build the tool; under 2 %: 192 rests; mixed: to the owner) is written in the detail. The fine path is reported only. Not built here: the C++ tool, the schedule and the timing stages.

Coarse-path build rule on the tier medians (2 % reads as room): rest. Outcome: under 2 % on the coarse path in every tier: 192 rests.
Waste cap (charged upload ratio against feedback, from the view after the first scored one): 1.5.

| path | tier | meshes | median room (%) | CI lower | CI upper | charge ratio median | charge ratio max | charge ratio max with cold fill | cap holds |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| coarse | quick | 1 | -44.342 | -80.080 | -28.160 | 3.370 | 3.370 | 3.265 | NO |
| fine | quick | 1 | -41.374 | -67.139 | -28.003 | 1.866 | 1.866 | 1.862 | NO |

Validity rows (GateSpec, one per mesh): quick_pair labels yes, budget binds yes, learned not degenerate yes

Room: the learned arm against the previous-frame feedback, in percent of the needed bytes. Per mesh the worst model seed, then the worst texture seed. CI: 95 % percentile bootstrap over the 36 direction ids, joint across the tier's meshes (10000 resamples, seed 20261109). Budget 1.0 % of all mip bytes.

Prefetch is planned and not present after the previous view; stall is needed and not planned (113's miss).


## Breakdown by part (bytes and calls summed over the tier's meshes and texture seeds)

| path | tier | arm | missed MB | prefetch MB | stall MB | charged MB | first view MB | share prefetch (%) | share stall (%) | missed calls/view | charged calls/view | peak resident MB |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| coarse | quick | feedback | 3.998 | 0.202 | 3.998 | 4.199 | 0.202 | 4.8 | 95.2 | 0.07 | 0.74 | 1.272 |
| coarse | quick | oracle | 3.932 | 0.267 | 3.932 | 4.199 | 0.202 | 6.4 | 93.6 | 0.06 | 0.74 | 1.272 |
| coarse | quick | distance | 4.129 | 0.431 | 4.129 | 4.560 | 0.202 | 9.5 | 90.5 | 0.08 | 0.86 | 1.272 |
| coarse | quick | constant | 6.291 | 0.202 | 6.291 | 6.493 | 0.202 | 3.1 | 96.9 | 0.40 | 1.07 | 1.272 |
| coarse | quick | learned | 7.160 | 4.474 | 7.160 | 11.634 | 0.240 | 38.5 | 61.5 | 1.81 | 7.74 | 1.276 |
| fine | quick | feedback | 37.290 | 0.202 | 37.290 | 37.492 | 0.202 | 0.5 | 99.5 | 0.07 | 0.15 | 1.272 |
| fine | quick | oracle | 37.224 | 0.267 | 37.224 | 37.492 | 0.202 | 0.7 | 99.3 | 0.06 | 0.15 | 1.272 |
| fine | quick | distance | 37.224 | 0.284 | 37.224 | 37.508 | 0.202 | 0.8 | 99.2 | 0.06 | 0.15 | 1.272 |
| fine | quick | constant | 55.837 | 0.202 | 55.837 | 56.038 | 0.202 | 0.4 | 99.6 | 0.40 | 0.48 | 1.272 |
| fine | quick | learned | 57.978 | 4.093 | 57.978 | 62.071 | 0.240 | 6.6 | 93.4 | 1.89 | 2.81 | 1.276 |

Decision cost per view, microseconds, one coarse combination per tier. Power plan: Turbo. Table is read as Turbo.

| tier | combination | part | p50 | p95 | n |
|---|---|---|---:|---:|---:|
| quick | quick_pair|20280100|coarse | network, GPU, batch 1 (input and answer moved, synchronized) | 314.15 | 358.37 | 200 |
| quick | quick_pair|20280100|coarse | network, CPU torch, batch 1, one thread | 31.65 | 42.30 | 200 |
| quick | quick_pair|20280100|coarse | network, GPU, all scored views batched, per view | 2.82 | 3.05 | 5 |
| quick | quick_pair|20280100|coarse | feedback plan step, Python (not the C++ tool) | 77.05 | 91.97 | 106 |

Largest part: of the learned arm's charged upload bytes on the coarse path, the largest part is quick stall (61.5 %). Decision cost per view, measured (p50, Turbo read): quick: network CPU batch 1 31.6 us, GPU batch 1 314.1 us, GPU batched 2.8 us per view. The feedback plan step is Python, not the C++ tool, and is not added to the network time here: quick: 77.1 us. Whether the decision cost is small or large against the upload it saves cannot be judged yet: upload time is not measured at this step (bytes and calls only); it is measured only once the tool exists.

## What this does not say

- Bytes and calls, not time. Upload time and stall cost per call are not measured at this step.
- Textures are synthetic; the visibility test is a centre test, as in 113.
- A room result is never a win. It only permits building the timed tool.
