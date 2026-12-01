# 240_table_vs_fair_live_path - gate summary (full run)

gate: for every path of every mesh of the short run (two camera paths of 108 consecutive frames on each of T100k_1, T250k_1, T500k_1), with idea 145's tool and timing settings: the pooled A/A control of the frame cost (full_b over full, summed over the frames, per path over its frames) within 0.25 % of 1 with a bootstrap CI half-width of at most 0.5 % (10000 resamples, seed 20261109), and the pinned inputs and every stage hold. PASS when every path holds these. The ratios of the table against the fair baselines live_prev and live_prev2, against the faster of the two live cullers, and the holes of each mask are reported and never gated.

Declared 2026-11-30 by the main session as idea 240's comparison of idea 239 on camera paths (owner request), before any run: the same tool and settings as idea 239, with the mask arms built from consecutive frames of a path; the gate here is validity only, the ratios are the measurement.

Decision: PASS, 6/6 paths pass the validity gate (every path must satisfy aa_abs_dev <= 0.0025 and aa_half_width <= 0.005: 6/6 pass).

## Headline per mesh and path (ratio below 1 = the table is faster; 95 % range over the frames)

| mesh | path | table / live_prev (fair headline) | in words | table / live_prev2 | in words | table / faster live (145's headline) | in words | A/A |
|---|---|---:|---|---:|---|---:|---|---:|
| T100k_1 | slow (0.5 deg per frame) | 1.5335 [1.5234, 1.5437] | 53.3 % slower | 1.4114 [1.4022, 1.4210] | 41.1 % slower | 0.0201 [0.0196, 0.0207] | 98.0 % faster | 1.0002, 0.020 % |
| T100k_1 | fast (2.0 deg per frame) | 1.8284 [1.7696, 1.8949] | 82.8 % slower | 1.7345 [1.6694, 1.8086] | 73.5 % slower | 0.0187 [0.0181, 0.0194] | 98.1 % faster | 1.0001, 0.016 % |
| T250k_1 | slow (0.5 deg per frame) | 1.1090 [1.1005, 1.1176] | 10.9 % slower | 1.0551 [1.0488, 1.0613] | 5.5 % slower | 0.0134 [0.0129, 0.0138] | 98.7 % faster | 1.0001, 0.011 % |
| T250k_1 | fast (2.0 deg per frame) | 1.0844 [1.0741, 1.0949] | 8.4 % slower | 1.0495 [1.0410, 1.0584] | 4.9 % slower | 0.0121 [0.0117, 0.0126] | 98.8 % faster | 0.9999, 0.011 % |
| T500k_1 | slow (0.5 deg per frame) | 1.1517 [1.1370, 1.1669] | 15.2 % slower | 1.0728 [1.0601, 1.0863] | 7.3 % slower | 0.0129 [0.0124, 0.0133] | 98.7 % faster | 1.0004, 0.134 % |
| T500k_1 | fast (2.0 deg per frame) | 1.2427 [1.2200, 1.2659] | 24.3 % slower | 1.1611 [1.1424, 1.1799] | 16.1 % slower | 0.0119 [0.0114, 0.0124] | 98.8 % faster | 1.0007, 0.130 % |

## Holes (reported only, never a criterion): groups visible on a frame that the mask does not draw

| mesh | path | live_prev per frame (mean, max, share) | live_prev2 per frame (mean, max, share) | table per frame (mean, max, share) | visible per frame |
|---|---|---:|---:|---:|---:|
| T100k_1 | slow | 83.66, 195, 8.96 % | 42.56, 125, 4.56 % | 0.00, 0, 0.00 % | 933.3 |
| T100k_1 | fast | 34.23, 137, 5.18 % | 21.32, 123, 3.23 % | 32.19, 64, 4.87 % | 660.6 |
| T250k_1 | slow | 126.18, 224, 5.46 % | 67.53, 123, 2.92 % | 259.55, 328, 11.22 % | 2313.0 |
| T250k_1 | fast | 70.02, 209, 3.41 % | 43.39, 153, 2.11 % | 245.19, 386, 11.94 % | 2052.7 |
| T500k_1 | slow | 280.96, 499, 6.91 % | 177.91, 331, 4.38 % | 540.53, 656, 13.29 % | 4066.2 |
| T500k_1 | fast | 199.60, 436, 6.05 % | 124.13, 313, 3.76 % | 458.30, 658, 13.89 % | 3298.3 |

## How much the headline shrinks (per mesh and path)

- T100k_1 slow: against the faster live culler the table saves 98.0 % of the frame time; against the consecutive-frame live_prev it saves -53.3 % (53.3 % slower).
- T100k_1 fast: against the faster live culler the table saves 98.1 % of the frame time; against the consecutive-frame live_prev it saves -82.8 % (82.8 % slower).
- T250k_1 slow: against the faster live culler the table saves 98.7 % of the frame time; against the consecutive-frame live_prev it saves -10.9 % (10.9 % slower).
- T250k_1 fast: against the faster live culler the table saves 98.8 % of the frame time; against the consecutive-frame live_prev it saves -8.4 % (8.4 % slower).
- T500k_1 slow: against the faster live culler the table saves 98.7 % of the frame time; against the consecutive-frame live_prev it saves -15.2 % (15.2 % slower).
- T500k_1 fast: against the faster live culler the table saves 98.8 % of the frame time; against the consecutive-frame live_prev it saves -24.3 % (24.3 % slower).

## Time by part (microseconds per draw iteration, mean over the frames)

| mesh | path | arm | GPU | CPU | decision | frame | queries per frame | groups drawn |
|---|---|---|---:|---:|---:|---:|---:|---:|
| T100k_1 | slow | full | 12.0 | 0.4 | 0.0 | 12.0 | 0 | 100.0 % |
| T100k_1 | slow | full_b | 12.0 | 0.4 | 0.0 | 12.0 | 0 | 100.0 % |
| T100k_1 | slow | live | 2988.1 | 3325.3 | 0.0 | 3326.5 | 1464 | 63.8 % |
| T100k_1 | slow | live16 | 231.9 | 596.3 | 0.0 | 596.3 | 92 | 100.0 % |
| T100k_1 | slow | live_prev | 7.8 | 3.2 | 0.0 | 7.8 | 0 | 63.8 % |
| T100k_1 | slow | live_prev2 | 8.5 | 3.1 | 0.0 | 8.5 | 0 | 69.4 % |
| T100k_1 | slow | table | 12.0 | 0.8 | 0.0 | 12.0 | 0 | 100.0 % |
| T100k_1 | fast | full | 11.8 | 0.4 | 0.0 | 11.8 | 0 | 100.0 % |
| T100k_1 | fast | full_b | 11.8 | 0.4 | 0.0 | 11.8 | 0 | 100.0 % |
| T100k_1 | fast | live | 2956.5 | 3231.3 | 0.0 | 3233.0 | 1464 | 45.1 % |
| T100k_1 | fast | live16 | 233.9 | 544.6 | 0.0 | 544.6 | 92 | 88.9 % |
| T100k_1 | fast | live_prev | 5.6 | 2.7 | 0.0 | 5.6 | 0 | 45.4 % |
| T100k_1 | fast | live_prev2 | 5.9 | 2.7 | 0.0 | 5.9 | 0 | 48.0 % |
| T100k_1 | fast | table | 10.2 | 1.9 | 0.0 | 10.2 | 0 | 86.7 % |
| T250k_1 | slow | full | 29.1 | 0.4 | 0.0 | 29.1 | 0 | 100.0 % |
| T250k_1 | slow | full_b | 29.1 | 0.4 | 0.0 | 29.1 | 0 | 100.0 % |
| T250k_1 | slow | live | 5340.2 | 6204.1 | 0.0 | 6204.6 | 3315 | 69.8 % |
| T250k_1 | slow | live16 | 863.8 | 1766.2 | 0.0 | 1766.2 | 208 | 100.0 % |
| T250k_1 | slow | live_prev | 21.3 | 5.1 | 0.0 | 21.3 | 0 | 69.8 % |
| T250k_1 | slow | live_prev2 | 22.4 | 4.8 | 0.0 | 22.4 | 0 | 73.7 % |
| T250k_1 | slow | table | 23.5 | 3.8 | 0.1 | 23.6 | 0 | 78.0 % |
| T250k_1 | fast | full | 28.9 | 0.4 | 0.0 | 28.9 | 0 | 100.0 % |
| T250k_1 | fast | full_b | 28.9 | 0.4 | 0.0 | 28.9 | 0 | 100.0 % |
| T250k_1 | fast | live | 5301.3 | 6122.8 | 0.0 | 6123.7 | 3315 | 61.9 % |
| T250k_1 | fast | live16 | 869.2 | 1713.4 | 0.0 | 1713.4 | 208 | 92.8 % |
| T250k_1 | fast | live_prev | 19.1 | 4.5 | 0.0 | 19.1 | 0 | 62.2 % |
| T250k_1 | fast | live_prev2 | 19.8 | 4.3 | 0.0 | 19.8 | 0 | 64.6 % |
| T250k_1 | fast | table | 20.7 | 3.1 | 0.1 | 20.7 | 0 | 67.2 % |
| T500k_1 | slow | full | 63.0 | 0.4 | 0.0 | 63.0 | 0 | 100.0 % |
| T500k_1 | slow | full_b | 63.0 | 0.4 | 0.0 | 63.0 | 0 | 100.0 % |
| T500k_1 | slow | live | 9570.3 | 11493.3 | 0.0 | 11494.2 | 6318 | 64.4 % |
| T500k_1 | slow | live16 | 1730.4 | 3571.8 | 0.0 | 3571.8 | 395 | 98.5 % |
| T500k_1 | slow | live_prev | 39.9 | 9.6 | 0.0 | 39.9 | 0 | 64.4 % |
| T500k_1 | slow | live_prev2 | 42.8 | 9.4 | 0.0 | 42.8 | 0 | 68.9 % |
| T500k_1 | slow | table | 45.9 | 7.0 | 0.1 | 46.0 | 0 | 74.4 % |
| T500k_1 | fast | full | 63.6 | 0.4 | 0.0 | 63.6 | 0 | 100.0 % |
| T500k_1 | fast | full_b | 63.6 | 0.4 | 0.0 | 63.6 | 0 | 100.0 % |
| T500k_1 | fast | live | 9520.7 | 11284.8 | 0.0 | 11285.2 | 6318 | 52.2 % |
| T500k_1 | fast | live16 | 1716.4 | 3380.3 | 0.0 | 3380.3 | 395 | 91.4 % |
| T500k_1 | fast | live_prev | 32.4 | 9.0 | 0.0 | 32.4 | 0 | 52.4 % |
| T500k_1 | fast | live_prev2 | 34.6 | 8.7 | 0.0 | 34.6 | 0 | 55.8 % |
| T500k_1 | fast | table | 40.1 | 6.5 | 0.1 | 40.2 | 0 | 65.4 % |

## What this does not say

- live_prev and live_prev2 are charged no decision time. A real frame must build their draw ranges from the previous frames' results (the tool builds them before the timed region, as for the live cullers). That omission favours the fair baselines, and is stated, not corrected.
- The table is charged its recorded lookup time (idea 132's, added per frame).
- Frame cost is max(GPU, CPU) per draw of one isolated mesh, hot caches; not a game frame.
- One laptop and GPU model (RTX 3080 Laptop).
- The 95 % ranges resample frames, which are consecutive; the ranges ignore that correlation and are narrower than a correlated bootstrap would give.
- The table keep is idea 132's lookup on each frame's pose (its fill and nearest rule), not the served per-frame path of idea 145's stored mask; the validation in the masks stage compares the two on the held-out views (reported only).
- The 1.5 % in the brief's A/A question is not used; idea 145's 0.25 % and 0.5 % limits are.
