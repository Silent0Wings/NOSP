# 225_drift_picker_confirm - summary (full run)

Deciding number: draws where all four legs hold for the picker with the net: 2 of 3 (all must). The picker's update time over the growth rule's, worst of 3 seed models, median over each draw's meshes: A: 0.9457 (5.4 % faster, range end 0.9672, tree -1.13 % median and +0.84 % worst mesh); B: 0.9426 (5.7 % faster, range end 0.9695, tree -1.42 % median and +1.55 % worst mesh); C: 0.9369 (6.3 % faster, range end 0.9592, tree -2.40 % median and +10.30 % worst mesh).

gate: Idea 225 confirms idea 224 (decision 370). Gate C with four legs (decision 358), as in ideas 221 and 224, on three NEW draws of 12 fresh held meshes each (new mesh seeds, new held path ids), timed as idea 224 timed its draw, with features, inference and the safety net inside the number, the picker with the net, worst of the three timed seed models within a draw: on every draw of the 3 draws, every leg must hold. Legs: (1) faster_than_growth: the picker's time over the growth rule's (growth:2.5) has median below 1 over the draw's 12 meshes and its 95 % range upper end below 1; (2) below_engine_time: median over the draw's meshes below 1 against the engine rule; (3) tree_within_tolerance: the tree cost (SAH sum over the 400 frames) of the picker against the growth rule has median over the draw's meshes at most 1.0 % worse and no mesh more than 3.0 % worse; (4) aa_control_ok: the engine rule timed twice has ratio within 1.5 % of 1 and half-width at most 1.5 %. A failed A/A control on any draw ends the run INCOMPLETE. The picker without the net gets the same four legs per draw, reported beside the gate and never deciding.

Gate C with four legs (decision 358), unchanged from ideas 221 and 224, on every one of three new draws of 12 fresh held meshes; the gated arm is idea 224's picker with the safety net, fixed (M = 0.1, K = 32, R = 3), nothing picked here.

Decision: FAIL (every draw must satisfy faster_than_growth == 1 and below_engine_time == 1 and tree_within_tolerance == 1 and aa_control_ok == 1: 2/3 pass).

## The picker WITH the net, per draw (the gate; worst of the three seed models within the draw)

| draw | time over growth (median) | 95 % range end | tree median | tree worst mesh | faster than growth | below engine | tree within limits | A/A control | draw result |
|---|---:|---:|---:|---:|---|---|---|---|---|
| A | 0.9457 | 0.9672 | -1.13 % | +0.84 % | pass | pass | pass | pass | pass |
| B | 0.9426 | 0.9695 | -1.42 % | +1.55 % | pass | pass | pass | pass | pass |
| C | 0.9369 | 0.9592 | -2.40 % | +10.30 % | pass | pass | fail | pass | fail |

## The picker WITHOUT the net, per draw (the same four legs, reported only, never decides)

| draw | time over growth (median) | 95 % range end | tree median | tree worst mesh | faster than growth | below engine | tree within limits | A/A control | draw result |
|---|---:|---:|---:|---:|---|---|---|---|---|
| A | 0.9247 | 0.9411 | -1.13 % | +6.04 % | pass | pass | fail | pass | fail |
| B | 0.9133 | 0.9353 | -1.45 % | +1.55 % | pass | pass | pass | pass | pass |
| C | 0.8992 | 0.9225 | -2.70 % | +16.97 % | pass | pass | fail | pass | fail |

Verdict: FAIL. What it means: a pass graduates idea 224 (confirmed by idea 225); a fail on any draw leaves idea 224 a recorded pass that is not a winner.

The net: M = 0.1, K = 32, R = 3, fixed (picked by idea 224's count, read from playground/_output/224_drift_picker_guarded/full/04_count/count.json); the picker mlp_ratio_h8_k0 at 0.4055; nothing is picked here. Oracle ratio R* 1.5.

## Draw A (12 meshes: HA1_T100k_1, HA1_T100k_2, HA1_T100k_3, HA2_T100k_1, HA2_T100k_2, HA3_T100k_2, HA3_T100k_3, HA4_T100k_1, HAS1_T100k_1, HAS1_T100k_2, HAS1_T100k_3, HAS2_T100k_1; held path ids 180 to 195)

A/A control (engine rule twice): ratio 0.9916, half-width 0.0096.

### Every arm (time over the growth rule: median over meshes, 95 % range; tree against growth)

| arm | time / growth | 95 % range | tree median | tree worst mesh | worst path | us per frame | rebuilt nodes per frame |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | 1.4209 | 1.3757 to 1.4796 | -2.11 % | +0.16 % | +37.5 % | 32.61 | 100.08 |
| picker_s1337 | 0.9457 | 0.9272 to 0.9655 | -1.13 % | +0.84 % | +52.6 % | 21.54 | 40.09 |
| picker_s2024 | 0.9367 | 0.9178 to 0.9612 | -2.04 % | +0.41 % | +33.3 % | 21.44 | 39.78 |
| picker_s7 | 0.9430 | 0.9195 to 0.9672 | -1.78 % | -0.18 % | +52.5 % | 21.49 | 39.89 |
| nonet_s1337 | 0.9213 | 0.9022 to 0.9394 | -1.13 % | +6.04 % | +52.6 % | 20.95 | 39.00 |
| nonet_s2024 | 0.9213 | 0.9017 to 0.9380 | -2.10 % | +0.66 % | +33.3 % | 21.00 | 38.66 |
| nonet_s7 | 0.9247 | 0.9017 to 0.9411 | -1.90 % | +0.08 % | +52.5 % | 21.04 | 38.59 |
| perfect | 0.7544 | 0.7160 to 0.7878 | -5.64 % | -2.83 % | +38.4 % | 17.19 | 18.06 |
| growth | 1.0000 | 1.0000 to 1.0000 | +0.00 % | +0.00 % | +0.0 % | 22.81 | 61.86 |

### Worst single path (percent worse than the growth rule's tree on that path), with the net and without it

| arm | worst path | mesh | path index | paths over the guard |
|---|---:|---|---:|---:|
| picker_s1337 (net) | +52.58 % | HA2_T100k_2 | 12 | 4 |
| picker_s2024 (net) | +33.33 % | HA1_T100k_1 | 15 | 2 |
| picker_s7 (net) | +52.49 % | HA2_T100k_2 | 12 | 2 |
| nonet_s1337 (no net) | +52.58 % | HA2_T100k_2 | 12 | 5 |
| nonet_s2024 (no net) | +33.33 % | HA1_T100k_1 | 15 | 2 |
| nonet_s7 (no net) | +52.49 % | HA2_T100k_2 | 12 | 2 |

### The net's counters (summed over the draw's meshes and paths; from the untimed replay)

| arm | rebuilds checked | marked poor | retries | repaired | gave up |
|---|---:|---:|---:|---:|---:|
| picker_s1337 | 3304 | 43 | 40 | 3 | 12 |
| picker_s2024 | 3191 | 38 | 38 | 4 | 11 |
| picker_s7 | 3256 | 37 | 44 | 3 | 13 |

Gap closed between the growth rule and the perfect picker: 23 %.

## Draw B (12 meshes: HB1_T100k_1, HB1_T100k_2, HB1_T100k_3, HB2_T100k_1, HB2_T100k_2, HB2_T100k_3, HB3_T100k_1, HB3_T100k_2, HB4_T100k_1, HB4_T100k_2, HB4_T100k_3, HBS1_T100k_1; held path ids 196 to 211)

A/A control (engine rule twice): ratio 0.9943, half-width 0.0088.

### Every arm (time over the growth rule: median over meshes, 95 % range; tree against growth)

| arm | time / growth | 95 % range | tree median | tree worst mesh | worst path | us per frame | rebuilt nodes per frame |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | 1.4263 | 1.3508 to 1.5025 | -1.70 % | +1.25 % | +60.1 % | 32.12 | 103.12 |
| picker_s1337 | 0.9426 | 0.9247 to 0.9695 | -1.42 % | +1.55 % | +59.1 % | 21.45 | 43.92 |
| picker_s2024 | 0.9312 | 0.9137 to 0.9579 | -1.44 % | +0.86 % | +56.4 % | 21.24 | 43.76 |
| picker_s7 | 0.9422 | 0.9186 to 0.9680 | -1.50 % | +0.85 % | +60.5 % | 21.39 | 43.62 |
| nonet_s1337 | 0.9106 | 0.8925 to 0.9312 | -1.45 % | +1.55 % | +51.5 % | 20.68 | 41.84 |
| nonet_s2024 | 0.9118 | 0.8897 to 0.9353 | -1.51 % | +0.81 % | +48.9 % | 20.69 | 41.53 |
| nonet_s7 | 0.9133 | 0.8928 to 0.9317 | -1.48 % | +0.43 % | +52.7 % | 20.71 | 41.49 |
| perfect | 0.7352 | 0.7190 to 0.7559 | -5.09 % | +1.22 % | +38.1 % | 16.88 | 19.73 |
| growth | 1.0000 | 1.0000 to 1.0000 | +0.00 % | +0.00 % | +0.0 % | 22.71 | 66.65 |

### Worst single path (percent worse than the growth rule's tree on that path), with the net and without it

| arm | worst path | mesh | path index | paths over the guard |
|---|---:|---|---:|---:|
| picker_s1337 (net) | +59.13 % | HB2_T100k_2 | 7 | 3 |
| picker_s2024 (net) | +56.38 % | HB2_T100k_2 | 7 | 2 |
| picker_s7 (net) | +60.48 % | HB2_T100k_2 | 7 | 2 |
| nonet_s1337 (no net) | +51.54 % | HB2_T100k_2 | 7 | 3 |
| nonet_s2024 (no net) | +48.91 % | HB2_T100k_2 | 7 | 2 |
| nonet_s7 (no net) | +52.67 % | HB2_T100k_2 | 7 | 2 |

### The net's counters (summed over the draw's meshes and paths; from the untimed replay)

| arm | rebuilds checked | marked poor | retries | repaired | gave up |
|---|---:|---:|---:|---:|---:|
| picker_s1337 | 3876 | 62 | 75 | 2 | 20 |
| picker_s2024 | 3816 | 59 | 82 | 3 | 23 |
| picker_s7 | 3910 | 64 | 76 | 4 | 20 |

Gap closed between the growth rule and the perfect picker: 22 %.

## Draw C (12 meshes: HC1_T100k_1, HC1_T100k_2, HC1_T100k_3, HC2_T100k_1, HC2_T100k_2, HC2_T100k_3, HC3_T100k_1, HC3_T100k_2, HC3_T100k_3, HC4_T100k_1, HC4_T100k_2, HC4_T100k_3; held path ids 212 to 227)

A/A control (engine rule twice): ratio 0.9931, half-width 0.0074.

### Every arm (time over the growth rule: median over meshes, 95 % range; tree against growth)

| arm | time / growth | 95 % range | tree median | tree worst mesh | worst path | us per frame | rebuilt nodes per frame |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | 1.4205 | 1.3729 to 1.4925 | -1.58 % | +2.43 % | +59.0 % | 35.43 | 112.63 |
| picker_s1337 | 0.9369 | 0.9103 to 0.9592 | -2.40 % | +10.29 % | +124.5 % | 23.07 | 44.52 |
| picker_s2024 | 0.9148 | 0.8999 to 0.9395 | -2.65 % | +9.03 % | +133.1 % | 22.77 | 43.33 |
| picker_s7 | 0.9180 | 0.8992 to 0.9414 | -2.42 % | +10.30 % | +131.8 % | 22.74 | 42.89 |
| nonet_s1337 | 0.8980 | 0.8831 to 0.9188 | -2.70 % | +16.58 % | +124.5 % | 22.31 | 42.57 |
| nonet_s2024 | 0.8992 | 0.8779 to 0.9225 | -3.04 % | +15.43 % | +133.1 % | 22.28 | 41.74 |
| nonet_s7 | 0.8987 | 0.8808 to 0.9209 | -2.74 % | +16.97 % | +131.8 % | 22.28 | 41.30 |
| perfect | 0.7324 | 0.7019 to 0.7583 | -10.64 % | -2.85 % | +24.3 % | 18.14 | 19.10 |
| growth | 1.0000 | 1.0000 to 1.0000 | +0.00 % | +0.00 % | +0.0 % | 24.76 | 70.34 |

### Worst single path (percent worse than the growth rule's tree on that path), with the net and without it

| arm | worst path | mesh | path index | paths over the guard |
|---|---:|---|---:|---:|
| picker_s1337 (net) | +124.47 % | HC3_T100k_1 | 0 | 10 |
| picker_s2024 (net) | +133.14 % | HC3_T100k_1 | 0 | 7 |
| picker_s7 (net) | +131.84 % | HC3_T100k_1 | 0 | 10 |
| nonet_s1337 (no net) | +124.47 % | HC3_T100k_1 | 0 | 11 |
| nonet_s2024 (no net) | +133.14 % | HC3_T100k_1 | 0 | 8 |
| nonet_s7 (no net) | +131.84 % | HC3_T100k_1 | 0 | 11 |

### The net's counters (summed over the draw's meshes and paths; from the untimed replay)

| arm | rebuilds checked | marked poor | retries | repaired | gave up |
|---|---:|---:|---:|---:|---:|
| picker_s1337 | 3343 | 66 | 78 | 7 | 20 |
| picker_s2024 | 3240 | 56 | 64 | 5 | 14 |
| picker_s7 | 3280 | 54 | 59 | 6 | 16 |

Gap closed between the growth rule and the perfect picker: 26 %.

## Time by part per frame (profile pass of draw A only; microseconds and share of the arm's frame; `net` is its own part)

| arm | the refit | the area terms | the input build | the inference | the root choice | the subtree rebuilds | the second refit | the safety net (two SAH reads) | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 16.63 (50 %) | 2.74 (8 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 13.54 (41 %) | 0.36 (1 %) | 0.00 (0 %) | 0.03 (0 %) | 33.29 |
| growth | 14.85 (66 %) | 0.09 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.05 (0 %) | 6.72 (30 %) | 0.80 (4 %) | 0.00 (0 %) | 0.03 (0 %) | 22.54 |
| picker_s1337 | 14.44 (69 %) | 0.11 (1 %) | 0.50 (2 %) | 0.31 (1 %) | 0.08 (0 %) | 4.66 (22 %) | 0.47 (2 %) | 0.20 (1 %) | 0.09 (0 %) | 20.85 |
| nonet_s1337 | 14.06 (70 %) | 0.11 (1 %) | 0.50 (2 %) | 0.31 (2 %) | 0.05 (0 %) | 4.52 (22 %) | 0.46 (2 %) | 0.00 (0 %) | 0.09 (0 %) | 20.10 |
| perfect | 13.77 (86 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 1.93 (12 %) | 0.27 (2 %) | 0.00 (0 %) | 0.03 (0 %) | 16.00 |

Draw A: the picker with the net (worst model) is faster than the growth rule (20.85 against 22.54 us per frame in the profile pass). The part that decides is the subtree rebuilds: 4.66 against 6.72 us. The net itself costs 0.20 us per frame (0.9 %).

## Inference (reported; the picker's answer is used on the CPU, inside the frame)

- CPU, inside the frame (profile pass of draw A, worst model): inputs 0.61 us + model 0.31 us = 0.92 us per frame; the net's SAH reads 0.20 us per frame on top. No separate cost limit; everything is inside the timed number.

| arm | CPU inputs, us | CPU model p50 | p95 | p99 |
|---|---:|---:|---:|---:|
| nonet_s1337 | 0.61 | 0.16 | 0.18 | 0.28 |
| nonet_s2024 | 0.60 | 0.16 | 0.17 | 0.28 |
| nonet_s7 | 0.60 | 0.16 | 0.16 | 0.28 |

GPU numbers, QUOTED from idea 217's record (playground/_output/217_drift_node_picker/full/10_inference/inference.json), not measured here:

| family | GPU batch 1 p50, us | p95 | p99 | batched, us per frame |
|---|---:|---:|---:|---:|
| rf | 1052 | 1154 | 1275 | 1.542 |
| gbt | 811 | 891 | 972 | 3.712 |
| mlp | 267 | 296 | 340 | 0.333 |

The fastest GPU round trip for one frame (267 us) is 11.7 times the whole update of the growth rule (22.81 us), so the CPU is where this inference belongs.

## Pooled reading over all 36 meshes (reported only, never decides)

- Meshes more than 3 % worse than the growth rule's tree (any of the three seed models), WITH the net: 2 of 36 (C/HC2_T100k_3, C/HC3_T100k_1).
- The same WITHOUT the net: 3 of 36 (A/HA2_T100k_2, C/HC2_T100k_3, C/HC3_T100k_1).

## Notes

- draw A: 4 timed blocks are shorter than 5 ms (a precision note, not a gate rule)
- draw B: 4 timed blocks are shorter than 5 ms (a precision note, not a gate rule)
- draw C: 4 timed blocks are shorter than 5 ms (a precision note, not a gate rule)

## Real time per stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.0 |
| meshes | 124.8 |
| motion | 15.8 |
| inference | 2.0 |
| timing | 2086.6 |
| score | 22.2 |

## Not verified

- Rays: none are traced. The tree cost (SAH sum) stands in for traversal cost, as in ideas 205, 214, 217, 221 and 224.
- Drift only, synthetic translation; T100k meshes only; larger meshes not run.
- The draws are new groupings of idea 89's closed meshes (new seeds), not new source models.
- The picker's models are idea 217's, fitted on all calibration meshes; nothing is refitted or picked here.
- The net counters come from the untimed replay of the held paths, not from the timed blocks.
- The profile pass adds one clock read per timed part; its numbers run slightly high; one draw's profile is shown.
- GPU inference is quoted from idea 217's record, not re-measured.
- No picture is produced, so there are no screenshots.
