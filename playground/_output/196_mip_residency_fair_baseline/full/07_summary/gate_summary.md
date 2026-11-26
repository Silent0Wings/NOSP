# 196_mip_residency_fair_baseline - fair re-time of 192 (full run)

gate: idea 196: winner 192 re-timed against a feedback baseline written for speed (plan_196 section 3). On the coarse camera path (113's stored walk), the learned residency decision plus its stall uploads, against feedback_fast (the same plan rule as 192's feedback, float32 score, bucket plan step, whose plans equal 192's feedback on every row), at the same 1 % byte budget, timed by idea 196's tool on the RTX 3080 with the laptop on mains in the Turbo power plan. Per round the sum of decide and stall; the median of that sum per view gives the pooled ratio, with 3 model seeds x 3 fresh texture seeds per mesh (the worst of the 9 per mesh, then the median over 3 meshes per tier) and a 95 % bootstrap over the 36 direction ids. PASS needs the ratio below 1 and the CI upper end below 1 for every tier. The A/A control (feedback_fast timed against its twin) must be within 1.5 % on the ratio and on the half-width. Reported only: 192's feedback over feedback_fast, the learned arm over 192's feedback, prefetch time and bytes, the total with prefetch, and the time by part. A failed control, a parity failure, power not Turbo, a missing tier or a NaN ratio give INCOMPLETE. 192 is not edited.

STEP 1, timed, fair re-time of 192 (plan_196): gate A of 192 with feedback_fast as the baseline. Gated: decision plus stall of the learned arm over feedback_fast, per tier, coarse path. Reported only: feedback over feedback_fast (the baseline's own speed-up), the learned arm over 192's feedback, prefetch, the total with prefetch, the parts.

Gated (coarse path): decision plus stall of the learned arms over feedback_fast, median over meshes of the worst of 9.

| tier | ratio (median) | CI lower | CI upper | A/A median | A/A half-width | A/A pass |
|---|---:|---:|---:|---:|---:|---|
| T100k | 2.0300 | 1.9960 | 2.2462 | 0.9999 | 0.0014 | yes |
| T250k | 2.9867 | 2.9347 | 3.1017 | 1.0014 | 0.0018 | yes |
| T500k | 3.3184 | 3.2572 | 3.4393 | 1.0002 | 0.0013 | yes |

## Reported only (never gated)

| tier | feedback over feedback_fast (speed-up of the baseline, x) | learned over feedback_fast (gated) | learned over 192's feedback (this run) | 192's record (ratio, gate A) |
|---|---:|---:|---:|---:|
| T100k | 2.3101 | 2.0300 | 0.8914 | 0.8892 |
| T250k | 3.2054 | 2.9867 | 0.8926 | 0.8676 |
| T500k | 4.0616 | 3.3184 | 0.8057 | 0.8084 |

## Breakdown by part (microseconds per view; total = decide + stall + prefetch)

| tier | arm | score | plan | feature | forward | decide | stall | prefetch | total | total % of frame | decide % of total | stall % of total | prefetch % of total | feature % of decide | forward % of decide | score % of decide | plan % of decide | stall uploads | prefetch uploads | stall bytes | prefetch bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | feedback | 1.31 | 25.29 | 0.00 | 0.00 | 31.37 | 3.11 | 4.46 | 38.95 | 0.2332 | 80.5 | 8.0 | 11.5 | 0.0 | 0.0 | 4.9 | 95.1 | 0.96 | 6.59 | 54867 | 34441 |
| T100k | feedback_fast | 1.31 | 10.40 | 0.00 | 0.00 | 11.86 | 3.02 | 4.39 | 19.27 | 0.1154 | 61.6 | 15.7 | 22.8 | 0.0 | 0.0 | 11.2 | 88.8 | 0.96 | 6.59 | 54867 | 34441 |
| T100k | learned | 0.00 | 14.99 | 0.09 | 6.44 | 27.85 | 1.68 | 22.77 | 52.30 | 0.3132 | 53.3 | 3.2 | 43.5 | 0.4 | 29.9 | 0.0 | 69.6 | 0.27 | 19.36 | 20643 | 358462 |
| T100k | oracle | 1.31 | 25.30 | 0.00 | 0.00 | 31.34 | 0.57 | 7.17 | 39.09 | 0.2341 | 80.2 | 1.5 | 18.4 | 0.0 | 0.0 | 4.9 | 95.1 | 0.01 | 7.66 | 5496 | 84637 |
| T250k | feedback | 2.68 | 68.18 | 0.00 | 0.00 | 92.07 | 9.23 | 7.74 | 109.05 | 0.6530 | 84.4 | 8.5 | 7.1 | 0.0 | 0.0 | 3.8 | 96.2 | 2.23 | 10.94 | 111116 | 62677 |
| T250k | feedback_fast | 2.68 | 21.47 | 0.00 | 0.00 | 24.42 | 8.78 | 7.44 | 40.64 | 0.2433 | 60.1 | 21.6 | 18.3 | 0.0 | 0.0 | 11.1 | 88.9 | 2.23 | 10.94 | 111116 | 62677 |
| T250k | learned | 0.00 | 62.04 | 0.14 | 14.52 | 83.61 | 3.82 | 85.95 | 173.38 | 1.0382 | 48.2 | 2.2 | 49.6 | 0.2 | 18.9 | 0.0 | 80.9 | 0.86 | 28.09 | 29494 | 803010 |
| T250k | oracle | 2.69 | 68.24 | 0.00 | 0.00 | 92.10 | 0.17 | 17.13 | 109.40 | 0.6551 | 84.2 | 0.2 | 15.7 | 0.0 | 0.0 | 3.8 | 96.2 | 0.00 | 13.18 | 0 | 173964 |
| T500k | feedback | 5.36 | 224.61 | 0.00 | 0.00 | 235.16 | 14.21 | 15.41 | 264.77 | 1.5855 | 88.8 | 5.4 | 5.8 | 0.0 | 0.0 | 2.3 | 97.7 | 4.35 | 20.93 | 238186 | 109512 |
| T500k | feedback_fast | 5.34 | 44.42 | 0.00 | 0.00 | 49.97 | 12.11 | 14.78 | 76.86 | 0.4602 | 65.0 | 15.8 | 19.2 | 0.0 | 0.0 | 10.7 | 89.3 | 4.35 | 20.93 | 238186 | 109512 |
| T500k | learned | 0.00 | 173.41 | 0.15 | 30.44 | 195.80 | 4.26 | 119.06 | 319.12 | 1.9109 | 61.4 | 1.3 | 37.3 | 0.1 | 14.9 | 0.0 | 85.0 | 2.04 | 43.77 | 54406 | 1568458 |
| T500k | oracle | 5.41 | 227.58 | 0.00 | 0.00 | 235.22 | 0.27 | 30.05 | 265.54 | 1.5900 | 88.6 | 0.1 | 11.3 | 0.0 | 0.0 | 2.3 | 97.7 | 0.00 | 25.33 | 0 | 348557 |

One sentence per tier, naming the part that decides:

- In T100k, the part that decides the gated number is the decision: learned minus feedback_fast is +15.99 us in the decision and -1.33 us in the stall per view. Prefetch is +18.38 us per view, reported only and not gated.
- In T250k, the part that decides the gated number is the decision: learned minus feedback_fast is +59.19 us in the decision and -4.96 us in the stall per view. Prefetch is +78.51 us per view, reported only and not gated.
- In T500k, the part that decides the gated number is the decision: learned minus feedback_fast is +145.83 us in the decision and -7.85 us in the stall per view. Prefetch is +104.27 us per view, reported only and not gated.

Power plan readings: {"before": {"ok": true, "override": false, "message": "The power plan reads 'Turbo', timed runs may start.", "plan": "Turbo"}, "after": {"ok": true, "override": false, "message": "The power plan reads 'Turbo', timed runs may start.", "plan": "Turbo"}}

## What this does not say

- The timed number is decision plus stall on one laptop; GL uploads are replayed per round. It is not a frame time.
- Prefetch is reported and does not decide; the total with prefetch is in the table above.
- Synthetic textures; a centre-only visibility test, as in 113. 192 is not edited.
