# 192_mip_residency_timed_retry - step 2 timed retry (full run)

gate: idea 192, step 2: the timed retry of loser 113 (plan_192 gate A, the owner's rule of 2026-11-25 without the upload cap): on the coarse camera path (113's stored walk), the learned residency decision plus its stall uploads, timed per view by idea 192's tool on the RTX 3080 with the laptop on mains in the Turbo power plan, against previous-frame feedback at the same 1 % byte budget. Per round, the sum of decide and stall is taken; the median of that sum per view gives the pooled ratio, with 3 model seeds x 3 fresh texture seeds per mesh (the worst of the 9 per mesh, then the median over 3 meshes per tier) and a 95 % bootstrap over the 36 direction ids. PASS needs the ratio below 1 and the CI upper end below 1 for every tier. Upload totals and the fine path are timed and reported only, never gated. Plan parity, power, the renderer, a failed A/A control in any coarse run, a tier with no runs or a NaN ratio, or a degenerate arm give INCOMPLETE.

STEP 2, timed, gate A without the upload cap (owner, 2026-11-25). The untimed count of step 1 is re-run inside this flow (stages source to count), then the timed stages. Gated: decision plus stall of the learned arm over feedback, per tier, coarse path. Reported only: upload totals (stall plus prefetch), the fine path, the oracle. The distance rule is not timed.

Coarse path, gated (per-round sum decide + stall, learned over feedback, worst of 9 per mesh, median over 3 meshes; A/A columns are the tier medians of the per-run controls):

| tier | ratio (median) | CI lower | CI upper | A/A median | A/A half-width | A/A pass |
|---|---:|---:|---:|---:|---:|---|
| T100k | 0.8892 | 0.8632 | 0.9159 | 1.0003 | 0.0016 | yes |
| T250k | 0.8676 | 0.8616 | 0.8797 | 0.9992 | 0.0011 | yes |
| T500k | 0.8084 | 0.8017 | 0.8151 | 0.9999 | 0.0006 | yes |

## Breakdown per tier and arm (microseconds per view)

Total = decide + stall + prefetch (the total is reported; only decide + stall is gated). Shares of the total are of decide, stall and prefetch; shares of decide are of its feature build, forward, score and plan parts. The frame budget is 16.7 ms per view.

| path | tier | arm | decide | stall | prefetch | total | total as % of frame | decide % of total | stall % of total | prefetch % of total | feature % of decide | forward % of decide | score % of decide | plan % of decide | stall calls per view | prefetch calls per view | stall bytes per view | prefetch bytes per view |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| coarse | T100k | feedback | 31.45 | 3.11 | 4.37 | 38.94 | 0.2332 | 80.8 | 8.0 | 11.2 | 0.0 | 0.0 | 4.9 | 95.1 | 0.96 | 6.59 | 54867 | 34441 |
| coarse | T100k | learned | 27.86 | 1.72 | 23.05 | 52.62 | 0.3151 | 52.9 | 3.3 | 43.8 | 0.4 | 29.5 | 0.0 | 70.1 | 0.27 | 19.36 | 20643 | 358462 |
| coarse | T100k | oracle | 31.45 | 0.59 | 7.08 | 39.12 | 0.2342 | 80.4 | 1.5 | 18.1 | 0.0 | 0.0 | 4.9 | 95.1 | 0.01 | 7.66 | 5496 | 84637 |
| coarse | T250k | feedback | 92.70 | 6.58 | 7.71 | 106.99 | 0.6407 | 86.6 | 6.1 | 7.2 | 0.0 | 0.0 | 3.7 | 96.3 | 2.23 | 10.94 | 111116 | 62677 |
| coarse | T250k | learned | 83.27 | 2.41 | 66.79 | 152.47 | 0.9130 | 54.6 | 1.6 | 43.8 | 0.2 | 18.8 | 0.0 | 81.1 | 0.86 | 28.09 | 29494 | 803010 |
| coarse | T250k | oracle | 92.73 | 0.17 | 14.44 | 107.33 | 0.6427 | 86.4 | 0.2 | 13.5 | 0.0 | 0.0 | 3.7 | 96.3 | 0.00 | 13.18 | 0 | 173964 |
| coarse | T500k | feedback | 234.07 | 16.24 | 15.03 | 265.34 | 1.5888 | 88.2 | 6.1 | 5.7 | 0.0 | 0.0 | 2.3 | 97.7 | 4.35 | 20.93 | 238186 | 109512 |
| coarse | T500k | learned | 194.66 | 4.58 | 136.50 | 335.74 | 2.0104 | 58.0 | 1.4 | 40.7 | 0.1 | 14.8 | 0.0 | 85.1 | 2.04 | 43.77 | 54406 | 1568458 |
| coarse | T500k | oracle | 234.07 | 0.29 | 31.72 | 266.08 | 1.5933 | 88.0 | 0.1 | 11.9 | 0.0 | 0.0 | 2.3 | 97.7 | 0.00 | 25.33 | 0 | 348557 |

Parts of the gated number, one sentence per tier (generated from the breakdown):

- In T100k (coarse path) the part that decides the timed number is the decision: learned minus feedback is -3.59 us in the decision and -1.40 us in the stall per view. Upload bytes are 4.24 times feedback's (reported, does not decide).
- In T250k (coarse path) the part that decides the timed number is the decision: learned minus feedback is -9.43 us in the decision and -4.17 us in the stall per view. Upload bytes are 4.79 times feedback's (reported, does not decide).
- In T500k (coarse path) the part that decides the timed number is the decision: learned minus feedback is -39.41 us in the decision and -11.66 us in the stall per view. Upload bytes are 4.67 times feedback's (reported, does not decide).

Fine path (reported only, not gated):

| tier | ratio (median) | CI upper | A/A median | A/A pass |
|---|---:|---:|---:|---|

Fine path note: fine path skipped: its estimate is above its limit (reported only)

Oracle (reported only, not gated): median ratio per tier, coarse path: T100k 0.9313, T250k 0.9412, T500k 0.9414

Step 1's decision cost table (count stage, measured on the GPU and the CPU, reused as the reference):

- T100k: network CPU batch 1 32.80 us, GPU batch 1 292.05 us, GPU batched 4.11 us per view (p50; power plan read: Turbo)
- T250k: network CPU batch 1 38.20 us, GPU batch 1 302.75 us, GPU batched 11.18 us per view (p50; power plan read: Turbo)
- T500k: network CPU batch 1 49.00 us, GPU batch 1 311.70 us, GPU batched 17.10 us per view (p50; power plan read: Turbo)

Power plan readings: {"power_coarse": {"before": {"ok": true, "override": false, "message": "The power plan reads 'Turbo', timed runs may start.", "plan": "Turbo"}, "after": {"ok": true, "override": false, "message": "The power plan reads 'Turbo', timed runs may start.", "plan": "Turbo"}}, "power_fine": {}}

## What this does not say

- The timed number is decision plus stall on one laptop, GL uploads replayed INNER times per round; it is not a frame time.
- The distance rule is not timed. Upload totals and the fine path are reported and do not decide.
- Synthetic textures; a centre-only visibility test, as in 113.
