# 241_table_vs_nonblocking_live - gate summary (full run)

gate: for every path of every mesh of the short run (two camera paths of 108 consecutive frames on each of T100k_1, T250k_1, T500k_1), with idea 145's tool and timing settings: the pooled A/A control of the frame cost (full_b over full, summed over the frames, per path over its frames) within 0.25 % of 1 with a bootstrap CI half-width of at most 0.5 % (10000 resamples, seed 20261109), and the pinned inputs and every stage hold. PASS when every path holds these. The ratios of the table against the never-waiting live cullers live_nw and live_nw16 (the measurement of this idea), against the mask baselines live_prev and live_prev2, against the faster of the two waiting live cullers, and the holes of each arm are reported and never gated.

Declared 2026-12-01 by the main session as idea 241 (the owner's answer: build the arm and run), before any run: idea 240's paths, frames and timing settings, with a copy of winner 145's tool that adds live culling that never waits for a query (live_nw, live_nw16); the reading rule, fixed here: the table is compared with the FASTER of live_nw and live_nw16 on each mesh and path; the gate is validity only, the ratios are the measurement.

Decision: PASS, 6/6 paths pass the validity gate (every path must satisfy aa_abs_dev <= 0.0025 and aa_half_width <= 0.005: 6/6 pass).

## The measurement: the table against live culling that never waits (ratio below 1 = the table is faster; 95 % range over the frames)

| mesh | path | faster never-waiting arm | table / that arm | in words | table / live_nw | table / live_nw16 | that arm / faster waiting live | A/A |
|---|---|---|---:|---|---:|---:|---:|---:|
| T100k_1 | slow (0.5 deg per frame) | live_nw16 | 0.0398 [0.0374, 0.0425] | 96.0 % faster | 0.0073 [0.0073, 0.0074] | 0.0398 [0.0374, 0.0425] | 0.6073 [0.5656, 0.6517] | 1.0001, 0.022 % |
| T100k_1 | fast (2.0 deg per frame) | live_nw16 | 0.0412 [0.0387, 0.0439] | 95.9 % faster | 0.0065 [0.0063, 0.0067] | 0.0412 [0.0387, 0.0439] | 0.5360 [0.4990, 0.5751] | 1.0001, 0.016 % |
| T250k_1 | slow (0.5 deg per frame) | live_nw16 | 0.0348 [0.0324, 0.0377] | 96.5 % faster | 0.0059 [0.0058, 0.0061] | 0.0348 [0.0324, 0.0377] | 0.5180 [0.4710, 0.5654] | 1.0001, 0.092 % |
| T250k_1 | fast (2.0 deg per frame) | live_nw16 | 0.0289 [0.0264, 0.0320] | 97.1 % faster | 0.0051 [0.0049, 0.0052] | 0.0289 [0.0264, 0.0320] | 0.3963 [0.3552, 0.4508] | 1.0011, 0.219 % |
| T500k_1 | slow (0.5 deg per frame) | live_nw16 | 0.0331 [0.0305, 0.0361] | 96.7 % faster | 0.0062 [0.0061, 0.0063] | 0.0331 [0.0305, 0.0361] | 0.5322 [0.4788, 0.5879] | 0.9994, 0.493 % |
| T500k_1 | fast (2.0 deg per frame) | live_nw16 | 0.0321 [0.0295, 0.0351] | 96.8 % faster | 0.0057 [0.0055, 0.0059] | 0.0321 [0.0295, 0.0351] | 0.5087 [0.4572, 0.5620] | 1.0011, 0.109 % |

Holes of the never-waiting arms (reported only): groups the waiting live culler found visible on a frame that the arm did not draw (it drew the previous frame's visible set).

| mesh | path | live_nw per frame (mean, max, share) | live_nw16 per frame (mean, max, share) |
|---|---|---:|---:|
| T100k_1 | slow | 83.66, 195, 8.96 % | 0.00, 0, 0.00 % |
| T100k_1 | fast | 34.23, 137, 5.18 % | 0.12, 10, 0.02 % |
| T250k_1 | slow | 126.18, 224, 5.46 % | 0.00, 0, 0.00 % |
| T250k_1 | fast | 70.01, 209, 3.41 % | 0.07, 2, 0.00 % |
| T500k_1 | slow | 280.96, 499, 6.91 % | 3.79, 34, 0.09 % |
| T500k_1 | fast | 199.60, 436, 6.05 % | 3.06, 26, 0.09 % |

## Idea 240's headline again (ratio below 1 = the table is faster; 95 % range over the frames)

| mesh | path | table / live_prev (fair headline) | in words | table / live_prev2 | in words | table / faster live (145's headline) | in words | A/A |
|---|---|---:|---|---:|---|---:|---|---:|
| T100k_1 | slow (0.5 deg per frame) | 1.5325 [1.5226, 1.5428] | 53.3 % slower | 1.4111 [1.4020, 1.4206] | 41.1 % slower | 0.0242 [0.0235, 0.0248] | 97.6 % faster | 1.0001, 0.022 % |
| T100k_1 | fast (2.0 deg per frame) | 1.8272 [1.7683, 1.8938] | 82.7 % slower | 1.7335 [1.6683, 1.8075] | 73.4 % slower | 0.0221 [0.0213, 0.0228] | 97.8 % faster | 1.0001, 0.016 % |
| T250k_1 | slow (0.5 deg per frame) | 1.1089 [1.1005, 1.1173] | 10.9 % slower | 1.0560 [1.0498, 1.0624] | 5.6 % slower | 0.0180 [0.0175, 0.0186] | 98.2 % faster | 1.0001, 0.092 % |
| T250k_1 | fast (2.0 deg per frame) | 1.0817 [1.0717, 1.0921] | 8.2 % slower | 1.0473 [1.0372, 1.0577] | 4.7 % slower | 0.0115 [0.0100, 0.0136] | 98.9 % faster | 1.0011, 0.219 % |
| T500k_1 | slow (0.5 deg per frame) | 1.1483 [1.1328, 1.1645] | 14.8 % slower | 1.0723 [1.0588, 1.0861] | 7.2 % slower | 0.0176 [0.0169, 0.0184] | 98.2 % faster | 0.9994, 0.493 % |
| T500k_1 | fast (2.0 deg per frame) | 1.2431 [1.2212, 1.2656] | 24.3 % slower | 1.1626 [1.1444, 1.1810] | 16.3 % slower | 0.0163 [0.0156, 0.0171] | 98.4 % faster | 1.0011, 0.109 % |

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

- T100k_1 slow: against the faster live culler the table saves 97.6 % of the frame time; against the consecutive-frame live_prev it saves -53.3 % (53.3 % slower).
- T100k_1 fast: against the faster live culler the table saves 97.8 % of the frame time; against the consecutive-frame live_prev it saves -82.7 % (82.7 % slower).
- T250k_1 slow: against the faster live culler the table saves 98.2 % of the frame time; against the consecutive-frame live_prev it saves -10.9 % (10.9 % slower).
- T250k_1 fast: against the faster live culler the table saves 98.9 % of the frame time; against the consecutive-frame live_prev it saves -8.2 % (8.2 % slower).
- T500k_1 slow: against the faster live culler the table saves 98.2 % of the frame time; against the consecutive-frame live_prev it saves -14.8 % (14.8 % slower).
- T500k_1 fast: against the faster live culler the table saves 98.4 % of the frame time; against the consecutive-frame live_prev it saves -24.3 % (24.3 % slower).

## Time by part (microseconds per draw iteration, mean over the frames)

| mesh | path | arm | GPU | CPU | decision | frame | queries per frame | groups drawn |
|---|---|---|---:|---:|---:|---:|---:|---:|
| T100k_1 | slow | full | 12.0 | 0.4 | 0.0 | 12.0 | 0 | 100.0 % |
| T100k_1 | slow | full_b | 12.0 | 0.4 | 0.0 | 12.0 | 0 | 100.0 % |
| T100k_1 | slow | live | 2977.0 | 3126.0 | 0.0 | 3136.6 | 1464 | 63.8 % |
| T100k_1 | slow | live16 | 245.2 | 497.4 | 0.0 | 497.4 | 92 | 100.0 % |
| T100k_1 | slow | live_nw | 1460.0 | 1634.8 | 0.0 | 1635.8 | 1464 | 63.8 % |
| T100k_1 | slow | live_nw16 | 120.1 | 302.0 | 0.0 | 302.1 | 92 | 100.0 % |
| T100k_1 | slow | live_prev | 7.8 | 3.4 | 0.0 | 7.8 | 0 | 63.8 % |
| T100k_1 | slow | live_prev2 | 8.5 | 3.2 | 0.0 | 8.5 | 0 | 69.4 % |
| T100k_1 | slow | table | 12.0 | 0.8 | 0.0 | 12.0 | 0 | 100.0 % |
| T100k_1 | fast | full | 11.8 | 0.4 | 0.0 | 11.8 | 0 | 100.0 % |
| T100k_1 | fast | full_b | 11.8 | 0.4 | 0.0 | 11.8 | 0 | 100.0 % |
| T100k_1 | fast | live | 2936.2 | 3050.3 | 0.0 | 3061.5 | 1464 | 45.1 % |
| T100k_1 | fast | live16 | 249.5 | 462.9 | 0.0 | 462.9 | 92 | 88.9 % |
| T100k_1 | fast | live_nw | 1434.7 | 1573.1 | 0.0 | 1574.2 | 1464 | 45.4 % |
| T100k_1 | fast | live_nw16 | 120.9 | 247.7 | 0.0 | 248.1 | 92 | 89.1 % |
| T100k_1 | fast | live_prev | 5.6 | 2.8 | 0.0 | 5.6 | 0 | 45.4 % |
| T100k_1 | fast | live_prev2 | 5.9 | 2.8 | 0.0 | 5.9 | 0 | 48.0 % |
| T100k_1 | fast | table | 10.2 | 2.0 | 0.0 | 10.2 | 0 | 86.7 % |
| T250k_1 | slow | full | 29.1 | 0.5 | 0.0 | 29.1 | 0 | 100.0 % |
| T250k_1 | slow | full_b | 29.1 | 0.5 | 0.0 | 29.1 | 0 | 100.0 % |
| T250k_1 | slow | live | 5831.2 | 6272.2 | 0.0 | 6283.7 | 3315 | 69.8 % |
| T250k_1 | slow | live16 | 853.7 | 1310.3 | 0.0 | 1310.3 | 208 | 100.0 % |
| T250k_1 | slow | live_nw | 3526.8 | 3973.0 | 0.0 | 3980.8 | 3315 | 69.8 % |
| T250k_1 | slow | live_nw16 | 283.1 | 678.1 | 0.0 | 678.8 | 208 | 100.0 % |
| T250k_1 | slow | live_prev | 21.3 | 6.4 | 0.0 | 21.3 | 0 | 69.8 % |
| T250k_1 | slow | live_prev2 | 22.4 | 6.1 | 0.0 | 22.4 | 0 | 73.7 % |
| T250k_1 | slow | table | 23.6 | 4.6 | 0.1 | 23.6 | 0 | 78.0 % |
| T250k_1 | fast | full | 32.3 | 0.5 | 0.0 | 32.3 | 0 | 100.0 % |
| T250k_1 | fast | full_b | 32.3 | 0.5 | 0.0 | 32.3 | 0 | 100.0 % |
| T250k_1 | fast | live | 7622.9 | 8188.8 | 0.0 | 8190.9 | 3315 | 61.9 % |
| T250k_1 | fast | live16 | 1644.9 | 1726.2 | 0.0 | 2035.2 | 208 | 92.8 % |
| T250k_1 | fast | live_nw | 4050.9 | 4590.7 | 0.0 | 4593.2 | 3315 | 62.2 % |
| T250k_1 | fast | live_nw16 | 324.5 | 806.1 | 0.0 | 806.6 | 208 | 92.9 % |
| T250k_1 | fast | live_prev | 21.6 | 5.8 | 0.0 | 21.6 | 0 | 62.2 % |
| T250k_1 | fast | live_prev2 | 22.3 | 5.6 | 0.0 | 22.3 | 0 | 64.6 % |
| T250k_1 | fast | table | 23.3 | 4.0 | 0.1 | 23.3 | 0 | 67.2 % |
| T500k_1 | slow | full | 63.7 | 0.4 | 0.0 | 63.7 | 0 | 100.0 % |
| T500k_1 | slow | full_b | 63.7 | 0.4 | 0.0 | 63.7 | 0 | 100.0 % |
| T500k_1 | slow | live | 10244.9 | 11120.8 | 0.0 | 11135.8 | 6318 | 64.4 % |
| T500k_1 | slow | live16 | 1729.7 | 2632.4 | 0.0 | 2632.6 | 395 | 98.5 % |
| T500k_1 | slow | live_nw | 6583.1 | 7462.4 | 0.0 | 7467.8 | 6318 | 64.4 % |
| T500k_1 | slow | live_nw16 | 573.4 | 1398.5 | 0.0 | 1401.0 | 395 | 98.6 % |
| T500k_1 | slow | live_prev | 40.4 | 10.9 | 0.0 | 40.4 | 0 | 64.4 % |
| T500k_1 | slow | live_prev2 | 43.2 | 10.6 | 0.0 | 43.2 | 0 | 68.9 % |
| T500k_1 | slow | table | 46.3 | 7.9 | 0.1 | 46.4 | 0 | 74.4 % |
| T500k_1 | fast | full | 63.1 | 0.4 | 0.0 | 63.1 | 0 | 100.0 % |
| T500k_1 | fast | full_b | 63.1 | 0.4 | 0.0 | 63.1 | 0 | 100.0 % |
| T500k_1 | fast | live | 9535.1 | 10191.4 | 0.0 | 10215.2 | 6318 | 52.2 % |
| T500k_1 | fast | live16 | 1690.0 | 2443.5 | 0.0 | 2443.5 | 395 | 91.4 % |
| T500k_1 | fast | live_nw | 6314.4 | 6997.7 | 0.0 | 7014.6 | 6318 | 52.4 % |
| T500k_1 | fast | live_nw16 | 554.6 | 1241.0 | 0.0 | 1242.9 | 395 | 91.6 % |
| T500k_1 | fast | live_prev | 32.1 | 9.0 | 0.0 | 32.1 | 0 | 52.4 % |
| T500k_1 | fast | live_prev2 | 34.4 | 8.8 | 0.0 | 34.4 | 0 | 55.8 % |
| T500k_1 | fast | table | 39.9 | 6.5 | 0.1 | 39.9 | 0 | 65.4 % |

## What this does not say

- live_nw and live_nw16 carry their whole frame inside the timed numbers: reading the previous frame's results without waiting, building the draw ranges, one multi-draw, and issuing this frame's queries. The results they read were complete before the timed region (the previous frame is long finished), so no read ever falls back to drawing a cluster whose result is late; a real frame can.
- Each draw iteration of a never-waiting arm re-issues the same frame's queries; the result read is always the previous frame's.
- live_prev and live_prev2 are charged no decision time. A real frame must build their draw ranges from the previous frames' results (the tool builds them before the timed region, as for the live cullers). That omission favours the fair baselines, and is stated, not corrected.
- The table is charged its recorded lookup time (idea 132's, added per frame).
- Frame cost is max(GPU, CPU) per draw of one isolated mesh, hot caches; not a game frame.
- One laptop and GPU model (RTX 3080 Laptop).
- The 95 % ranges resample frames, which are consecutive; the ranges ignore that correlation and are narrower than a correlated bootstrap would give.
- The table keep is idea 132's lookup on each frame's pose (its fill and nearest rule), not the served per-frame path of idea 145's stored mask; the validation in the masks stage compares the two on the held-out views (reported only).
- The 1.5 % in the brief's A/A question is not used; idea 145's 0.25 % and 0.5 % limits are.
