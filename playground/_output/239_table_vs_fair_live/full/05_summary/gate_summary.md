# 239_table_vs_fair_live - gate summary (full run)

gate: for every mesh of the short run (T100k_1, T250k_1, T500k_1), on its 108 held-out far cap views, with idea 145's tool and timing settings: the pooled A/A control of the frame cost (full_b over full, summed over the views, per mesh over its directions) within 0.25 % of 1 with a bootstrap CI half-width of at most 0.5 % (10000 resamples, seed 20261109), and the pinned inputs and every stage hold. PASS when every mesh holds these. The ratios of idea 145's table against the faster of its two live cullers (the headline, reproduced), the ratios of the table against the fair baseline live_prev (the live culler's previous-view visible set as one multi-draw, no query cost), and the holes of live_prev are reported and never gated.

Declared 2026-11-30 by the main session as idea 239's fair re-time of idea 145's headline (owner request), before any run: the same tool, arms and settings as idea 145 with one added mask arm; the gate here is validity only, the ratios are the measurement.

Decision: PASS, 3/3 meshes pass the validity gate (every mesh must satisfy aa_abs_dev <= 0.0025 and aa_half_width <= 0.005: 3/3 pass).

## Headline per mesh (a ratio below 1 means the table is faster; 95 % range over the view directions)

| mesh | tier | table / faster live (145's headline, reproduced) | 145 stored (worst seed) | table / live_prev (fair headline) | live_prev / faster live | holes of live_prev per view (mean, max) | A/A |
|---|---|---:|---:|---:|---:|---:|---:|
| T100k_1 | T100k | 0.0212 [0.0207, 0.0216] | 0.0127 | 1.5315 [1.5116, 1.5521] | 0.0138 [0.0135, 0.0142] | 133.574, 248 | 0.9999, 0.012 % |
| T250k_1 | T250k | 0.0149 [0.0144, 0.0154] | 0.0103 | 1.1344 [1.1172, 1.1520] | 0.0131 [0.0127, 0.0135] | 334.861, 662 | 1.0002, 0.146 % |
| T500k_1 | T500k | 0.0135 [0.0130, 0.0140] | 0.0097 | 1.1249 [1.0974, 1.1518] | 0.0120 [0.0116, 0.0125] | 564.444, 1333 | 0.9998, 0.223 % |

## How much the headline shrinks

- T100k_1: against the faster live culler the table saves 97.9 % of the frame time (ratio 0.0212, 97.9 % faster); against the fair live_prev it saves -53.2 % (ratio 1.5315, 53.2 % slower). The saving shrinks by -151.0 percentage points of the baseline's frame time.
- T250k_1: against the faster live culler the table saves 98.5 % of the frame time (ratio 0.0149, 98.5 % faster); against the fair live_prev it saves -13.4 % (ratio 1.1344, 13.4 % slower). The saving shrinks by -112.0 percentage points of the baseline's frame time.
- T500k_1: against the faster live culler the table saves 98.6 % of the frame time (ratio 0.0135, 98.6 % faster); against the fair live_prev it saves -12.5 % (ratio 1.1249, 12.5 % slower). The saving shrinks by -111.1 percentage points of the baseline's frame time.

## Time by part (microseconds per draw iteration, mean over the views)

| mesh | arm | GPU | CPU | decision | frame (max of GPU and CPU, plus decision) | queries per view | groups drawn |
|---|---|---:|---:|---:|---:|---:|---:|
| T100k_1 | full | 12.2 | 0.4 | 0.0 | 12.2 | 0 | 100.0 % |
| T100k_1 | full_b | 12.2 | 0.4 | 0.0 | 12.2 | 0 | 100.0 % |
| T100k_1 | live | 3000.0 | 3269.6 | 0.0 | 3270.9 | 1464 | 64.8 % |
| T100k_1 | live16 | 241.2 | 577.3 | 0.0 | 577.3 | 92 | 99.5 % |
| T100k_1 | live_prev | 8.0 | 3.1 | 0.0 | 8.0 | 0 | 65.0 % |
| T100k_1 | table | 12.2 | 0.9 | 0.0 | 12.2 | 0 | 100.0 % |
| T250k_1 | full | 29.1 | 0.4 | 0.0 | 29.1 | 0 | 100.0 % |
| T250k_1 | full_b | 29.1 | 0.4 | 0.0 | 29.1 | 0 | 100.0 % |
| T250k_1 | live | 5414.9 | 6125.7 | 0.0 | 6126.5 | 3315 | 73.0 % |
| T250k_1 | live16 | 874.7 | 1653.8 | 0.0 | 1653.8 | 208 | 99.7 % |
| T250k_1 | live_prev | 21.7 | 5.2 | 0.0 | 21.7 | 0 | 73.2 % |
| T250k_1 | table | 24.5 | 3.9 | 0.1 | 24.6 | 0 | 81.4 % |
| T500k_1 | full | 63.6 | 0.4 | 0.0 | 63.6 | 0 | 100.0 % |
| T500k_1 | full_b | 63.6 | 0.4 | 0.0 | 63.6 | 0 | 100.0 % |
| T500k_1 | live | 9629.2 | 11152.8 | 0.0 | 11153.0 | 6318 | 64.5 % |
| T500k_1 | live16 | 1727.0 | 3342.3 | 0.0 | 3342.3 | 395 | 92.0 % |
| T500k_1 | live_prev | 40.2 | 8.4 | 0.0 | 40.2 | 0 | 64.6 % |
| T500k_1 | table | 45.1 | 7.3 | 0.1 | 45.2 | 0 | 72.8 % |

## Holes of live_prev (reported only, never a criterion)

| mesh | mean per view | max | views with holes | mean groups visible per view | share of visible |
|---|---:|---:|---:|---:|---:|
| T100k_1 | 133.574 | 248 | 107 | 949.3 | 14.07 % |
| T250k_1 | 334.861 | 662 | 107 | 2420.8 | 13.83 % |
| T500k_1 | 564.444 | 1333 | 107 | 4073.8 | 13.86 % |

## What this does not say

- Frame cost is max(GPU, CPU) per draw of one isolated view on one mesh, hot caches; not a game frame.
- Draw ranges of the live cullers' pre-pass and of live_prev, and of the table's mask, are built before the timed region (the tool's rule). The table is charged its recorded lookup time; live_prev and the live cullers are charged no decision time, although a real live_prev frame must build its ranges from the previous result. That omission favours live_prev and is stated, not corrected.
- The A/A limit is idea 145's (0.25 % of 1, half-width 0.5 %), not 1.5 %.
- Only winner 145's deciding seed (1337) is timed for the table; it is the worst seed of the stored run on all three meshes, so the reproduced headline is 145's worst-seed headline.
- The stored 145 ratios are the full run's worst-seed values on 108 views of the same meshes.
- Quick runs use one mesh and a few views: wiring only, never a verdict.
- One laptop and GPU model (RTX 3080 Laptop). Power plan recorded in the source stage.
