# 196_mip_residency_fair_baseline - fair re-time of 192 (quick run)

gate: idea 196: winner 192 re-timed against a feedback baseline written for speed (plan_196 section 3). On the coarse camera path (113's stored walk), the learned residency decision plus its stall uploads, against feedback_fast (the same plan rule as 192's feedback, float32 score, bucket plan step, whose plans equal 192's feedback on every row), at the same 1 % byte budget, timed by idea 196's tool on the RTX 3080 with the laptop on mains in the Turbo power plan. Per round the sum of decide and stall; the median of that sum per view gives the pooled ratio, with 3 model seeds x 3 fresh texture seeds per mesh (the worst of the 9 per mesh, then the median over 3 meshes per tier) and a 95 % bootstrap over the 36 direction ids. PASS needs the ratio below 1 and the CI upper end below 1 for every tier. The A/A control (feedback_fast timed against its twin) must be within 1.5 % on the ratio and on the half-width. Reported only: 192's feedback over feedback_fast, the learned arm over 192's feedback, prefetch time and bytes, the total with prefetch, and the time by part. A failed control, a parity failure, power not Turbo, a missing tier or a NaN ratio give INCOMPLETE. 192 is not edited.

STEP 1, timed, fair re-time of 192 (plan_196): gate A of 192 with feedback_fast as the baseline. Gated: decision plus stall of the learned arm over feedback_fast, per tier, coarse path. Reported only: feedback over feedback_fast (the baseline's own speed-up), the learned arm over 192's feedback, prefetch, the total with prefetch, the parts.

Gated (coarse path): decision plus stall of the learned arms over feedback_fast, median over meshes of the worst of 9.

| tier | ratio (median) | CI lower | CI upper | A/A median | A/A half-width | A/A pass |
|---|---:|---:|---:|---:|---:|---|
| T100k | 2.0995 | 2.0141 | 2.1976 | 0.9878 | 0.0089 | yes |

## Reported only (never gated)

| tier | feedback over feedback_fast (speed-up of the baseline, x) | learned over feedback_fast (gated) | learned over 192's feedback (this run) | 192's record (ratio, gate A) |
|---|---:|---:|---:|---:|
| T100k | 2.4091 | 2.0995 | 0.8715 | 0.8892 |

## Breakdown by part (microseconds per view; total = decide + stall + prefetch)

| tier | arm | score | plan | feature | forward | decide | stall | prefetch | total | total % of frame | decide % of total | stall % of total | prefetch % of total | feature % of decide | forward % of decide | score % of decide | plan % of decide | stall uploads | prefetch uploads | stall bytes | prefetch bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | feedback | 1.21 | 22.96 | 0.00 | 0.00 | 28.62 | 1.40 | 7.39 | 37.41 | 0.2240 | 76.5 | 3.7 | 19.8 | 0.0 | 0.0 | 5.0 | 95.0 | 0.78 | 12.03 | 26396 | 43266 |
| T100k | feedback_fast | 1.23 | 9.60 | 0.00 | 0.00 | 10.99 | 1.47 | 7.35 | 19.81 | 0.1186 | 55.5 | 7.4 | 37.1 | 0.0 | 0.0 | 11.4 | 88.6 | 0.78 | 12.03 | 26396 | 43266 |
| T100k | learned | 0.00 | 13.94 | 0.09 | 6.39 | 25.67 | 0.34 | 18.11 | 44.12 | 0.2642 | 58.2 | 0.8 | 41.1 | 0.5 | 31.3 | 0.0 | 68.3 | 0.16 | 20.72 | 1100 | 234937 |
| T100k | oracle | 1.22 | 22.98 | 0.00 | 0.00 | 28.77 | 0.17 | 8.74 | 37.68 | 0.2256 | 76.4 | 0.4 | 23.2 | 0.0 | 0.0 | 5.0 | 95.0 | 0.00 | 12.81 | 0 | 69662 |

One sentence per tier, naming the part that decides:

- In T100k, the part that decides the gated number is the decision: learned minus feedback_fast is +14.68 us in the decision and -1.13 us in the stall per view. Prefetch is +10.76 us per view, reported only and not gated.

Power plan readings: {"before": {"ok": true, "override": false, "message": "The power plan reads 'Turbo', timed runs may start.", "plan": "Turbo"}, "after": {"ok": true, "override": false, "message": "The power plan reads 'Turbo', timed runs may start.", "plan": "Turbo"}}

## What this does not say

- The timed number is decision plus stall on one laptop; GL uploads are replayed per round. It is not a frame time.
- Prefetch is reported and does not decide; the total with prefetch is in the table above.
- Synthetic textures; a centre-only visibility test, as in 113. 192 is not edited.
