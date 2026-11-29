# 226_drift_picker_keep_better - summary (full run)

Deciding number: draws where all four legs hold for the picker with keep-better: 3 of 3 (all must). The picker's update time over the growth rule's, worst of 3 seed models, median over each draw's meshes: A: 0.9354 (6.5 % faster, range end 0.9553, tree -3.77 % median and -1.52 % worst mesh); B: 0.9457 (5.4 % faster, range end 0.9653, tree -4.32 % median and -0.86 % worst mesh); C: 0.9413 (5.9 % faster, range end 0.9600, tree -5.92 % median and +0.59 % worst mesh).

gate: Idea 226 (decision 373): the drift picker keeps the old subtree when its rebuild comes out worse. Gate C with four legs (decision 358), as in ideas 221, 224 and 225, on three NEW draws of 12 fresh held meshes each (new mesh seeds, new held path ids), timed as idea 225 timed its draws, with features, inference and the keep-better reads, copies and rejected builds inside the number, the picker with keep-better, worst of the three timed seed models within a draw: on every draw of the 3 draws, every leg must hold. Legs: (1) faster_than_growth: the picker's time over the growth rule's (growth:2.5) has median below 1 over the draw's 12 meshes and its 95 % range upper end below 1; (2) below_engine_time: median over the draw's meshes below 1 against the engine rule; (3) tree_within_tolerance: the tree cost (SAH sum over the 400 frames) of the picker against the growth rule has median over the draw's meshes at most 1.0 % worse and no mesh more than 3.0 % worse; (4) aa_control_ok: the engine rule timed twice has ratio within 1.5 % of 1 and half-width at most 1.5 %. A failed A/A control on any draw ends the run INCOMPLETE. The same picker without keep-better and with idea 224's retry net get the same four legs per draw, reported beside the gate and never deciding.

Gate C with four legs (decision 358), unchanged from ideas 221, 224 and 225, on every one of three new draws of 12 fresh held meshes; the gated arm is idea 217's picker (mlp_ratio_h8_k0 at 0.4055) with keep-better, a rule with no parameter; nothing is trained or picked here.

## The picker WITH keep-better, per draw (the gate; worst of the three seed models within the draw)

| draw | time over growth (median) | 95 % range end | tree median | tree worst mesh | faster than growth | below engine | tree within limits | A/A control | draw result |
|---|---:|---:|---:|---:|---|---|---|---|---|
| A | 0.9354 | 0.9553 | -3.77 % | -1.52 % | pass | pass | pass | pass | pass |
| B | 0.9457 | 0.9653 | -4.32 % | -0.86 % | pass | pass | pass | pass | pass |
| C | 0.9413 | 0.9600 | -5.92 % | +0.59 % | pass | pass | pass | pass | pass |

## The same picker WITHOUT keep-better (no suffix), per draw (the same four legs, reported only, never decides)

| draw | time over growth (median) | 95 % range end | tree median | tree worst mesh | faster than growth | below engine | tree within limits | A/A control | draw result |
|---|---:|---:|---:|---:|---|---|---|---|---|
| A | 0.9176 | 0.9366 | -2.50 % | -0.51 % | pass | pass | pass | pass | pass |
| B | 0.9202 | 0.9432 | -1.86 % | +2.55 % | pass | pass | pass | pass | pass |
| C | 0.9232 | 0.9392 | -1.77 % | +1.35 % | pass | pass | pass | pass | pass |

## The same picker with idea 224's retry net (M = 0.1, K = 32, R = 3), per draw (the same four legs, reported only, never decides)

| draw | time over growth (median) | 95 % range end | tree median | tree worst mesh | faster than growth | below engine | tree within limits | A/A control | draw result |
|---|---:|---:|---:|---:|---|---|---|---|---|
| A | 0.9351 | 0.9532 | -2.50 % | -0.51 % | pass | pass | pass | pass | pass |
| B | 0.9396 | 0.9702 | -2.05 % | +2.55 % | pass | pass | pass | pass | pass |
| C | 0.9494 | 0.9697 | -1.73 % | +1.22 % | pass | pass | pass | pass | pass |

## The growth rule WITH keep-better (`growth_keep`), per draw (reported; shows whether the rule helps the growth rule as much)

| draw | time over growth (median) | 95 % range | tree median | tree worst mesh |
|---|---:|---:|---:|---:|
| A | 1.0370 | 1.0247 to 1.0508 | -3.37 % | -0.52 % |
| B | 1.0419 | 1.0277 to 1.0511 | -6.04 % | -0.31 % |
| C | 1.0408 | 1.0292 to 1.0513 | -1.38 % | -0.28 % |

Decision: PASS (every draw must satisfy faster_than_growth == 1 and below_engine_time == 1 and tree_within_tolerance == 1 and aa_control_ok == 1: 3/3 pass).

Verdict: PASS. What it means: a pass makes keep-better the first rule on this line that holds on three fresh draws; a fail on any draw leaves the picker a recorded speed-up whose worst mesh keep-better did not bound.

The rule: keep-better has no parameter (plain comparison of the subtree's SAH sum before and after the rebuild); the picker mlp_ratio_h8_k0 at 0.4055; nothing is trained or picked here. The retry net of the reported family is idea 224's (read from playground/_output/224_drift_picker_guarded/full/04_count/count.json). Oracle ratio R* 1.5.

This is the fourth idea on this line; ideas 217 and 221 failed and idea 224 did not confirm.

## Draw A (12 meshes: HA1_T100k_3, HA2_T100k_1, HA2_T100k_3, HA3_T100k_2, HA3_T100k_3, HA4_T100k_1, HA4_T100k_2, HA4_T100k_3, HAS1_T100k_1, HAS1_T100k_3, HAS2_T100k_1, HAS2_T100k_2; held path ids 230 to 245)

A/A control (engine rule twice): ratio 0.9974, half-width 0.0085.

### Every arm (time over the growth rule: median over meshes, 95 % range; tree against growth)

| arm | time / growth | 95 % range | tree median | tree worst mesh | worst path | us per frame | rebuilt nodes per frame |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | 1.4042 | 1.3621 to 1.4543 | -2.14 % | +0.25 % | +18.8 % | 33.14 | 101.70 |
| keep_s1337 | 0.9344 | 0.9176 to 0.9527 | -3.98 % | -2.06 % | +9.9 % | 22.12 | 40.16 |
| keep_s2024 | 0.9354 | 0.9143 to 0.9553 | -3.77 % | -1.52 % | +20.6 % | 22.14 | 40.16 |
| keep_s7 | 0.9293 | 0.9106 to 0.9503 | -5.38 % | -2.17 % | +12.9 % | 22.03 | 39.91 |
| nonet_s1337 | 0.9168 | 0.9021 to 0.9365 | -2.73 % | -0.95 % | +5.9 % | 21.75 | 40.00 |
| nonet_s2024 | 0.9176 | 0.8980 to 0.9366 | -2.50 % | -1.07 % | +13.6 % | 21.72 | 39.80 |
| nonet_s7 | 0.9107 | 0.8922 to 0.9283 | -2.80 % | -0.51 % | +15.6 % | 21.55 | 39.64 |
| net_s1337 | 0.9351 | 0.9122 to 0.9532 | -2.73 % | -0.98 % | +5.9 % | 22.07 | 41.20 |
| net_s2024 | 0.9295 | 0.9117 to 0.9480 | -2.50 % | -1.07 % | +13.6 % | 21.99 | 40.80 |
| net_s7 | 0.9328 | 0.9092 to 0.9467 | -2.80 % | -0.51 % | +14.6 % | 21.96 | 40.59 |
| growth_keep | 1.0370 | 1.0247 to 1.0508 | -3.37 % | -0.52 % | +2.6 % | 24.53 | 65.50 |
| perfect | 0.7448 | 0.7280 to 0.7643 | -3.92 % | +5.04 % | +29.6 % | 17.72 | 17.66 |
| growth | 1.0000 | 1.0000 to 1.0000 | +0.00 % | +0.00 % | +0.0 % | 23.67 | 65.60 |

### Worst single path (percent worse than the growth rule's tree on that path), per family

| arm | worst path | mesh | path index | paths over the guard |
|---|---:|---|---:|---:|
| keep_s1337 (keep-better) | +9.93 % | HAS2_T100k_1 | 11 | 0 |
| keep_s2024 (keep-better) | +20.64 % | HAS2_T100k_1 | 11 | 2 |
| keep_s7 (keep-better) | +12.91 % | HA2_T100k_3 | 8 | 1 |
| nonet_s1337 (no suffix) | +5.88 % | HA2_T100k_3 | 8 | 0 |
| nonet_s2024 (no suffix) | +13.59 % | HA2_T100k_3 | 8 | 1 |
| nonet_s7 (no suffix) | +15.64 % | HA2_T100k_3 | 8 | 1 |
| net_s1337 (retry net) | +5.88 % | HA2_T100k_3 | 8 | 0 |
| net_s2024 (retry net) | +13.59 % | HA2_T100k_3 | 8 | 1 |
| net_s7 (retry net) | +14.59 % | HA2_T100k_3 | 8 | 1 |

### The keep counters (summed over the draw's meshes and paths; from the untimed replay)

| arm | rebuilds judged | rejected | share rejected | nodes of rejected rebuilds | per frame | share of all rebuilt nodes |
|---|---:|---:|---:|---:|---:|---:|
| keep_s1337 | 3406 | 307 | 9.0 % | 453585 | 5.906 | 14.7 % |
| keep_s2024 | 3381 | 321 | 9.5 % | 478725 | 6.233 | 15.5 % |
| keep_s7 | 3387 | 307 | 9.1 % | 462577 | 6.023 | 15.1 % |
| growth_keep | 6108 | 1180 | 19.3 % | 1240728 | 16.155 | 24.7 % |

### The retry net's counters (reported family; summed over the draw's meshes and paths)

| arm | rebuilds checked | marked poor | retries | repaired | gave up |
|---|---:|---:|---:|---:|---:|
| net_s1337 | 3427 | 53 | 51 | 1 | 13 |
| net_s2024 | 3369 | 47 | 47 | 0 | 12 |
| net_s7 | 3394 | 47 | 43 | 0 | 10 |

Gap closed between the growth rule and the perfect picker: 26 %.

## Draw B (12 meshes: HB1_T100k_1, HB1_T100k_2, HB1_T100k_3, HB2_T100k_1, HB2_T100k_2, HB2_T100k_3, HB3_T100k_1, HB3_T100k_2, HB3_T100k_3, HB4_T100k_2, HB4_T100k_3, HBS1_T100k_1; held path ids 246 to 261)

A/A control (engine rule twice): ratio 0.9975, half-width 0.0094.

### Every arm (time over the growth rule: median over meshes, 95 % range; tree against growth)

| arm | time / growth | 95 % range | tree median | tree worst mesh | worst path | us per frame | rebuilt nodes per frame |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | 1.3997 | 1.3346 to 1.4499 | -2.11 % | +1.07 % | +49.5 % | 30.25 | 92.39 |
| keep_s1337 | 0.9413 | 0.9163 to 0.9634 | -4.32 % | -1.43 % | +8.1 % | 20.49 | 38.76 |
| keep_s2024 | 0.9457 | 0.9194 to 0.9653 | -5.31 % | -0.86 % | +20.0 % | 20.54 | 38.65 |
| keep_s7 | 0.9326 | 0.9105 to 0.9513 | -4.68 % | -1.18 % | +11.2 % | 20.32 | 37.98 |
| nonet_s1337 | 0.9202 | 0.8954 to 0.9432 | -2.12 % | +2.55 % | +57.8 % | 20.06 | 38.44 |
| nonet_s2024 | 0.9186 | 0.8935 to 0.9380 | -1.86 % | +2.27 % | +63.8 % | 20.01 | 38.36 |
| nonet_s7 | 0.9109 | 0.8909 to 0.9325 | -2.12 % | +0.45 % | +15.6 % | 19.95 | 37.82 |
| net_s1337 | 0.9396 | 0.9193 to 0.9702 | -2.12 % | +2.55 % | +57.8 % | 20.62 | 40.59 |
| net_s2024 | 0.9315 | 0.9108 to 0.9580 | -2.05 % | +2.19 % | +63.8 % | 20.44 | 40.68 |
| net_s7 | 0.9323 | 0.9125 to 0.9546 | -2.12 % | +0.45 % | +15.6 % | 20.42 | 39.60 |
| growth_keep | 1.0419 | 1.0277 to 1.0511 | -6.04 % | -0.31 % | +2.7 % | 22.74 | 62.31 |
| perfect | 0.7301 | 0.7058 to 0.7573 | -4.35 % | +0.30 % | +19.6 % | 16.07 | 16.42 |
| growth | 1.0000 | 1.0000 to 1.0000 | +0.00 % | +0.00 % | +0.0 % | 21.87 | 62.67 |

### Worst single path (percent worse than the growth rule's tree on that path), per family

| arm | worst path | mesh | path index | paths over the guard |
|---|---:|---|---:|---:|
| keep_s1337 (keep-better) | +8.11 % | HB4_T100k_2 | 13 | 0 |
| keep_s2024 (keep-better) | +20.00 % | HB2_T100k_3 | 8 | 1 |
| keep_s7 (keep-better) | +11.25 % | HB4_T100k_2 | 13 | 2 |
| nonet_s1337 (no suffix) | +57.83 % | HBS1_T100k_1 | 15 | 3 |
| nonet_s2024 (no suffix) | +63.76 % | HBS1_T100k_1 | 15 | 3 |
| nonet_s7 (no suffix) | +15.61 % | HB4_T100k_2 | 13 | 2 |
| net_s1337 (retry net) | +57.83 % | HBS1_T100k_1 | 15 | 3 |
| net_s2024 (retry net) | +63.76 % | HBS1_T100k_1 | 15 | 4 |
| net_s7 (retry net) | +15.61 % | HB4_T100k_2 | 13 | 2 |

### The keep counters (summed over the draw's meshes and paths; from the untimed replay)

| arm | rebuilds judged | rejected | share rejected | nodes of rejected rebuilds | per frame | share of all rebuilt nodes |
|---|---:|---:|---:|---:|---:|---:|
| keep_s1337 | 3260 | 318 | 9.8 % | 498556 | 6.492 | 16.7 % |
| keep_s2024 | 3242 | 345 | 10.6 % | 548657 | 7.144 | 18.5 % |
| keep_s7 | 3233 | 308 | 9.5 % | 492774 | 6.416 | 16.9 % |
| growth_keep | 5877 | 1132 | 19.3 % | 1229518 | 16.009 | 25.7 % |

### The retry net's counters (reported family; summed over the draw's meshes and paths)

| arm | rebuilds checked | marked poor | retries | repaired | gave up |
|---|---:|---:|---:|---:|---:|
| net_s1337 | 3287 | 54 | 68 | 3 | 20 |
| net_s2024 | 3271 | 65 | 84 | 6 | 23 |
| net_s7 | 3254 | 47 | 64 | 4 | 18 |

Gap closed between the growth rule and the perfect picker: 23 %.

## Draw C (12 meshes: HC1_T100k_2, HC1_T100k_3, HC2_T100k_1, HC2_T100k_2, HC2_T100k_3, HC3_T100k_2, HC3_T100k_3, HC4_T100k_1, HC4_T100k_2, HC4_T100k_3, HCS1_T100k_2, HCS2_T100k_1; held path ids 262 to 277)

A/A control (engine rule twice): ratio 0.9989, half-width 0.0079.

### Every arm (time over the growth rule: median over meshes, 95 % range; tree against growth)

| arm | time / growth | 95 % range | tree median | tree worst mesh | worst path | us per frame | rebuilt nodes per frame |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | 1.3802 | 1.3355 to 1.4380 | -2.14 % | -0.97 % | +4.6 % | 34.44 | 101.55 |
| keep_s1337 | 0.9413 | 0.9238 to 0.9600 | -6.92 % | -1.47 % | +9.8 % | 23.47 | 41.88 |
| keep_s2024 | 0.9382 | 0.9191 to 0.9592 | -6.94 % | -0.93 % | +28.4 % | 23.41 | 41.24 |
| keep_s7 | 0.9342 | 0.9189 to 0.9537 | -5.92 % | +0.59 % | +44.8 % | 23.32 | 41.27 |
| nonet_s1337 | 0.9232 | 0.9061 to 0.9392 | -2.07 % | -1.43 % | +9.7 % | 22.99 | 41.28 |
| nonet_s2024 | 0.9201 | 0.9025 to 0.9384 | -1.77 % | -0.24 % | +29.5 % | 22.95 | 40.89 |
| nonet_s7 | 0.9121 | 0.8961 to 0.9332 | -1.81 % | +1.35 % | +44.8 % | 22.78 | 40.73 |
| net_s1337 | 0.9484 | 0.9264 to 0.9695 | -2.11 % | -0.85 % | +9.7 % | 23.61 | 43.96 |
| net_s2024 | 0.9408 | 0.9173 to 0.9625 | -1.73 % | -0.26 % | +29.5 % | 23.41 | 43.56 |
| net_s7 | 0.9494 | 0.9223 to 0.9697 | -2.08 % | +1.22 % | +44.8 % | 23.55 | 43.50 |
| growth_keep | 1.0408 | 1.0292 to 1.0513 | -1.38 % | -0.28 % | +3.0 % | 25.94 | 67.00 |
| perfect | 0.7568 | 0.7360 to 0.7769 | -9.86 % | -0.60 % | +28.4 % | 18.85 | 18.48 |
| growth | 1.0000 | 1.0000 to 1.0000 | +0.00 % | +0.00 % | +0.0 % | 24.94 | 66.70 |

### Worst single path (percent worse than the growth rule's tree on that path), per family

| arm | worst path | mesh | path index | paths over the guard |
|---|---:|---|---:|---:|
| keep_s1337 (keep-better) | +9.76 % | HC1_T100k_2 | 2 | 0 |
| keep_s2024 (keep-better) | +28.36 % | HC1_T100k_2 | 2 | 4 |
| keep_s7 (keep-better) | +44.79 % | HCS1_T100k_2 | 2 | 8 |
| nonet_s1337 (no suffix) | +9.72 % | HC1_T100k_2 | 2 | 0 |
| nonet_s2024 (no suffix) | +29.49 % | HC1_T100k_2 | 2 | 4 |
| nonet_s7 (no suffix) | +44.79 % | HCS1_T100k_2 | 2 | 7 |
| net_s1337 (retry net) | +9.72 % | HC1_T100k_2 | 2 | 0 |
| net_s2024 (retry net) | +29.49 % | HC1_T100k_2 | 2 | 4 |
| net_s7 (retry net) | +44.79 % | HCS1_T100k_2 | 2 | 8 |

### The keep counters (summed over the draw's meshes and paths; from the untimed replay)

| arm | rebuilds judged | rejected | share rejected | nodes of rejected rebuilds | per frame | share of all rebuilt nodes |
|---|---:|---:|---:|---:|---:|---:|
| keep_s1337 | 3203 | 290 | 9.1 % | 504330 | 6.567 | 15.7 % |
| keep_s2024 | 3152 | 259 | 8.2 % | 457665 | 5.959 | 14.5 % |
| keep_s7 | 3217 | 276 | 8.6 % | 489810 | 6.378 | 15.5 % |
| growth_keep | 5943 | 1136 | 19.1 % | 1145646 | 14.917 | 22.3 % |

### The retry net's counters (reported family; summed over the draw's meshes and paths)

| arm | rebuilds checked | marked poor | retries | repaired | gave up |
|---|---:|---:|---:|---:|---:|
| net_s1337 | 3250 | 72 | 88 | 5 | 24 |
| net_s2024 | 3207 | 70 | 87 | 2 | 23 |
| net_s7 | 3263 | 57 | 85 | 4 | 25 |

Gap closed between the growth rule and the perfect picker: 24 %.

## Time by part per frame (profile pass of draw A only; microseconds and share of the arm's frame; `keep` is its own part)

| arm | the refit | the area terms | the input build | the inference | the root choice | the subtree rebuilds | the second refit | the safety net (two SAH reads) | keep-better (cost reads, copy aside, copy back) | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 17.52 (51 %) | 2.83 (8 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 13.62 (40 %) | 0.37 (1 %) | 0.00 (0 %) | 0.00 (0 %) | 0.03 (0 %) | 34.38 |
| growth | 15.93 (67 %) | 0.09 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.05 (0 %) | 6.96 (29 %) | 0.84 (4 %) | 0.00 (0 %) | 0.00 (0 %) | 0.03 (0 %) | 23.90 |
| keep_s2024 | 15.01 (70 %) | 0.11 (1 %) | 0.49 (2 %) | 0.31 (1 %) | 0.05 (0 %) | 4.56 (21 %) | 0.62 (3 %) | 0.00 (0 %) | 0.32 (1 %) | 0.09 (0 %) | 21.57 |
| nonet_s2024 | 14.72 (71 %) | 0.11 (1 %) | 0.49 (2 %) | 0.32 (2 %) | 0.05 (0 %) | 4.50 (22 %) | 0.49 (2 %) | 0.00 (0 %) | 0.00 (0 %) | 0.09 (0 %) | 20.76 |
| net_s2024 | 14.46 (69 %) | 0.11 (1 %) | 0.50 (2 %) | 0.32 (2 %) | 0.07 (0 %) | 4.65 (22 %) | 0.49 (2 %) | 0.21 (1 %) | 0.00 (0 %) | 0.09 (0 %) | 20.91 |
| growth_keep | 14.52 (62 %) | 0.09 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.05 (0 %) | 6.97 (30 %) | 1.06 (5 %) | 0.00 (0 %) | 0.55 (2 %) | 0.03 (0 %) | 23.27 |
| perfect | 14.33 (87 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 1.85 (11 %) | 0.27 (2 %) | 0.00 (0 %) | 0.00 (0 %) | 0.04 (0 %) | 16.48 |

Draw A: the picker with keep-better (worst model) is faster than the growth rule (21.57 against 23.90 us per frame in the profile pass). The part that decides is the subtree rebuilds: 4.56 against 6.96 us. Keep-better itself costs 0.32 us per frame (1.5 %).

What a rejected rebuild wastes (draw A, worst model; the build time per node is taken as the same for every rebuild, so this is an estimate): 6.233 of 40.16 built nodes per frame are thrown away, about 0.707 of the 4.56 us per frame spent building. Keep-better's own reads and copies cost 0.32 us per frame on top.

## Inference (reported; the picker's answer is used on the CPU, inside the frame)

- CPU, inside the frame (profile pass of draw A, worst model): inputs 0.60 us + model 0.31 us = 0.92 us per frame; keep-better's reads and copies 0.32 us per frame on top. No separate cost limit; everything is inside the timed number.

| arm | CPU inputs, us | CPU model p50 | p95 | p99 |
|---|---:|---:|---:|---:|
| nonet_s1337 | 0.62 | 0.16 | 0.17 | 0.26 |
| nonet_s2024 | 0.62 | 0.16 | 0.17 | 0.26 |
| nonet_s7 | 0.61 | 0.18 | 0.19 | 0.30 |

GPU numbers, QUOTED from idea 217's record (playground/_output/217_drift_node_picker/full/10_inference/inference.json), not measured here:

| family | GPU batch 1 p50, us | p95 | p99 | batched, us per frame |
|---|---:|---:|---:|---:|
| rf | 1052 | 1154 | 1275 | 1.542 |
| gbt | 811 | 891 | 972 | 3.712 |
| mlp | 267 | 296 | 340 | 0.333 |

The fastest GPU round trip for one frame (267 us) is 11.3 times the whole update of the growth rule (23.67 us), so the CPU is where this inference belongs.

## Pooled reading over all 36 meshes (reported only, never decides)

- Meshes more than 3 % worse than the growth rule's tree (any of the three seed models), WITH keep-better: 0 of 36.
- Meshes more than 3 % worse than the growth rule's tree (any of the three seed models), WITHOUT it (no suffix): 0 of 36.
- Meshes more than 3 % worse than the growth rule's tree (any of the three seed models), with the retry net: 0 of 36.

## Notes

- draw A: 5 timed blocks are shorter than 5 ms (a precision note, not a gate rule)
- draw B: 7 timed blocks are shorter than 5 ms (a precision note, not a gate rule)

## Real time per stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.0 |
| meshes | 148.6 |
| motion | 17.0 |
| inference | 2.0 |
| timing | 2693.5 |
| score | 31.2 |

## Not verified

- Rays: none are traced. The tree cost (SAH sum) stands in for traversal cost, as in ideas 205, 214, 217, 221, 224 and 225.
- Drift only, synthetic translation; T100k meshes only; larger meshes not run.
- The draws are new groupings of idea 89's closed meshes (new seeds), not new source models.
- The picker's models are idea 217's, fitted on all calibration meshes; nothing is refitted or picked here.
- Keep-better never makes a subtree worse on the frame it rebuilds; it does not promise the worst-mesh limit, because the old subtree keeps degrading until a later rebuild is accepted.
- The keep counters come from the untimed replay of the held paths, not from the timed blocks.
- The profile pass adds one clock read per timed part; its numbers run slightly high; one draw's profile is shown. The wasted build is an estimate from the rebuild part and the node counts.
- GPU inference is quoted from idea 217's record, not re-measured.
- No picture is produced, so there are no screenshots.
