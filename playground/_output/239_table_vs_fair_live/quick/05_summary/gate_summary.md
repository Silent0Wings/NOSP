# 239_table_vs_fair_live - gate summary (quick run)

gate: for every mesh of the short run (T100k_1, T250k_1, T500k_1), on its 108 held-out far cap views, with idea 145's tool and timing settings: the pooled A/A control of the frame cost (full_b over full, summed over the views, per mesh over its directions) within 0.25 % of 1 with a bootstrap CI half-width of at most 0.5 % (10000 resamples, seed 20261109), and the pinned inputs and every stage hold. PASS when every mesh holds these. The ratios of idea 145's table against the faster of its two live cullers (the headline, reproduced), the ratios of the table against the fair baseline live_prev (the live culler's previous-view visible set as one multi-draw, no query cost), and the holes of live_prev are reported and never gated.

Declared 2026-11-30 by the main session as idea 239's fair re-time of idea 145's headline (owner request), before any run: the same tool, arms and settings as idea 145 with one added mask arm; the gate here is validity only, the ratios are the measurement.

Decision: PASS, 1/1 meshes pass the validity gate (every mesh must satisfy aa_abs_dev <= 0.0025 and aa_half_width <= 0.005: 1/1 pass).

## Headline per mesh (a ratio below 1 means the table is faster; 95 % range over the view directions)

| mesh | tier | table / faster live (145's headline, reproduced) | 145 stored (worst seed) | table / live_prev (fair headline) | live_prev / faster live | holes of live_prev per view (mean, max) | A/A |
|---|---|---:|---:|---:|---:|---:|---:|
| T100k_1 | T100k | 0.0203 [0.0162, 0.0257] | 0.0127 | 1.3000 [1.2608, 1.3418] | 0.0156 [0.0127, 0.0194] | 134.000, 242 | 1.0001, 0.044 % |

## How much the headline shrinks

- T100k_1: against the faster live culler the table saves 98.0 % of the frame time (ratio 0.0203, 98.0 % faster); against the fair live_prev it saves -30.0 % (ratio 1.3000, 30.0 % slower). The saving shrinks by -128.0 percentage points of the baseline's frame time.

## Time by part (microseconds per draw iteration, mean over the views)

| mesh | arm | GPU | CPU | decision | frame (max of GPU and CPU, plus decision) | queries per view | groups drawn |
|---|---|---:|---:|---:|---:|---:|---:|
| T100k_1 | full | 13.1 | 0.0 | 0.0 | 13.1 | 0 | 100.0 % |
| T100k_1 | full_b | 13.1 | 0.0 | 0.0 | 13.1 | 0 | 100.0 % |
| T100k_1 | live | 2938.1 | 3142.6 | 0.0 | 3178.8 | 1464 | 77.1 % |
| T100k_1 | live16 | 267.9 | 647.9 | 0.0 | 647.9 | 92 | 100.0 % |
| T100k_1 | live_prev | 10.1 | 4.0 | 0.0 | 10.1 | 0 | 77.0 % |
| T100k_1 | table | 13.1 | 1.7 | 0.0 | 13.1 | 0 | 100.0 % |

## Holes of live_prev (reported only, never a criterion)

| mesh | mean per view | max | views with holes | mean groups visible per view | share of visible |
|---|---:|---:|---:|---:|---:|
| T100k_1 | 134.000 | 242 | 11 | 1128.6 | 11.87 % |

## What this does not say

- Frame cost is max(GPU, CPU) per draw of one isolated view on one mesh, hot caches; not a game frame.
- Draw ranges of the live cullers' pre-pass and of live_prev, and of the table's mask, are built before the timed region (the tool's rule). The table is charged its recorded lookup time; live_prev and the live cullers are charged no decision time, although a real live_prev frame must build its ranges from the previous result. That omission favours live_prev and is stated, not corrected.
- The A/A limit is idea 145's (0.25 % of 1, half-width 0.5 %), not 1.5 %.
- Only winner 145's deciding seed (1337) is timed for the table; it is the worst seed of the stored run on all three meshes, so the reproduced headline is 145's worst-seed headline.
- The stored 145 ratios are the full run's worst-seed values on 108 views of the same meshes.
- Quick runs use one mesh and a few views: wiring only, never a verdict.
- One laptop and GPU model (RTX 3080 Laptop). Power plan recorded in the source stage.
