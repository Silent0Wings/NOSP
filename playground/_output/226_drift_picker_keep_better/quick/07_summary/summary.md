# 226_drift_picker_keep_better - summary (quick run)

Deciding number: draws where all four legs hold for the picker with keep-better: 0 of 1 (all must). The picker's update time over the growth rule's, worst of 3 seed models, median over each draw's meshes: Q: 1.1378 (13.8 % slower, range end 1.3283, tree -6.88 % median and -4.10 % worst mesh).

gate: Idea 226 (decision 373): the drift picker keeps the old subtree when its rebuild comes out worse. Gate C with four legs (decision 358), as in ideas 221, 224 and 225, on three NEW draws of 12 fresh held meshes each (new mesh seeds, new held path ids), timed as idea 225 timed its draws, with features, inference and the keep-better reads, copies and rejected builds inside the number, the picker with keep-better, worst of the three timed seed models within a draw: on every draw of the 3 draws, every leg must hold. Legs: (1) faster_than_growth: the picker's time over the growth rule's (growth:2.5) has median below 1 over the draw's 12 meshes and its 95 % range upper end below 1; (2) below_engine_time: median over the draw's meshes below 1 against the engine rule; (3) tree_within_tolerance: the tree cost (SAH sum over the 400 frames) of the picker against the growth rule has median over the draw's meshes at most 1.0 % worse and no mesh more than 3.0 % worse; (4) aa_control_ok: the engine rule timed twice has ratio within 1.5 % of 1 and half-width at most 1.5 %. A failed A/A control on any draw ends the run INCOMPLETE. The same picker without keep-better and with idea 224's retry net get the same four legs per draw, reported beside the gate and never deciding.

Gate C with four legs (decision 358), unchanged from ideas 221, 224 and 225, on every one of three new draws of 12 fresh held meshes; the gated arm is idea 217's picker (mlp_ratio_h8_k0 at 0.4055) with keep-better, a rule with no parameter; nothing is trained or picked here.

## The picker WITH keep-better, per draw (the gate; worst of the three seed models within the draw)

| draw | time over growth (median) | 95 % range end | tree median | tree worst mesh | faster than growth | below engine | tree within limits | A/A control | draw result |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Q | 1.1378 | 1.3283 | -6.88 % | -4.10 % | fail | pass | pass | fail | fail |

## The same picker WITHOUT keep-better (no suffix), per draw (the same four legs, reported only, never decides)

| draw | time over growth (median) | 95 % range end | tree median | tree worst mesh | faster than growth | below engine | tree within limits | A/A control | draw result |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Q | 1.0836 | 1.2056 | -6.83 % | -4.00 % | fail | pass | pass | fail | fail |

## The same picker with idea 224's retry net (M = 0.1, K = 32, R = 3), per draw (the same four legs, reported only, never decides)

| draw | time over growth (median) | 95 % range end | tree median | tree worst mesh | faster than growth | below engine | tree within limits | A/A control | draw result |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Q | 1.0978 | 1.2535 | -6.83 % | -4.00 % | fail | pass | pass | fail | fail |

## The growth rule WITH keep-better (`growth_keep`), per draw (reported; shows whether the rule helps the growth rule as much)

| draw | time over growth (median) | 95 % range | tree median | tree worst mesh |
|---|---:|---:|---:|---:|
| Q | 1.0849 | 1.0592 to 1.1082 | -0.13 % | -0.09 % |

Decision: not judged (quick run: wiring only, one draw of 2 meshes of the quick seed, never a result).

Verdict: not judged. What it means: a pass makes keep-better the first rule on this line that holds on three fresh draws; a fail on any draw leaves the picker a recorded speed-up whose worst mesh keep-better did not bound.

The rule: keep-better has no parameter (plain comparison of the subtree's SAH sum before and after the rebuild); the picker mlp_ratio_h8_k0 at 0.4055; nothing is trained or picked here. The retry net of the reported family is idea 224's (read from playground/_output/224_drift_picker_guarded/full/04_count/count.json). Oracle ratio R* 1.5.

This is the fourth idea on this line; ideas 217 and 221 failed and idea 224 did not confirm.

## Draw Q (2 meshes: Q1_T100k_1, Q1_T100k_2; held path ids 278 to 279)

A/A control (engine rule twice): ratio 1.0294, half-width 0.0113.

### Every arm (time over the growth rule: median over meshes, 95 % range; tree against growth)

| arm | time / growth | 95 % range | tree median | tree worst mesh | worst path | us per frame | rebuilt nodes per frame |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | 1.6992 | 1.4049 to 1.9685 | -14.85 % | -14.55 % | -14.4 % | 70.80 | 320.69 |
| keep_s1337 | 1.1133 | 1.0121 to 1.2161 | -6.88 % | -4.10 % | -0.7 % | 46.43 | 208.43 |
| keep_s2024 | 1.1378 | 0.8700 to 1.3283 | -8.24 % | -7.86 % | -7.3 % | 47.43 | 212.61 |
| keep_s7 | 1.0976 | 0.9780 to 1.2125 | -9.16 % | -8.93 % | -8.5 % | 45.80 | 203.99 |
| nonet_s1337 | 1.0836 | 1.0389 to 1.1435 | -6.83 % | -4.00 % | -0.5 % | 45.21 | 208.43 |
| nonet_s2024 | 1.0736 | 0.8076 to 1.2056 | -7.98 % | -7.85 % | -6.4 % | 44.77 | 214.29 |
| nonet_s7 | 0.9977 | 0.9347 to 1.0725 | -9.00 % | -8.92 % | -8.3 % | 41.63 | 203.99 |
| net_s1337 | 1.0857 | 0.9090 to 1.2535 | -6.83 % | -4.00 % | -0.5 % | 45.26 | 208.43 |
| net_s2024 | 1.0978 | 0.8252 to 1.2308 | -7.98 % | -7.85 % | -6.4 % | 45.78 | 214.29 |
| net_s7 | 1.0654 | 0.9549 to 1.1467 | -9.00 % | -8.92 % | -8.3 % | 44.46 | 203.99 |
| growth_keep | 1.0849 | 1.0592 to 1.1082 | -0.13 % | -0.09 % | +0.0 % | 45.28 | 222.22 |
| perfect | 0.5717 | 0.4664 to 0.6556 | -2.37 % | -1.51 % | -1.0 % | 23.84 | 93.28 |
| growth | 1.0000 | 1.0000 to 1.0000 | +0.00 % | +0.00 % | +0.0 % | 41.73 | 222.22 |

### Worst single path (percent worse than the growth rule's tree on that path), per family

| arm | worst path | mesh | path index | paths over the guard |
|---|---:|---|---:|---:|
| keep_s1337 (keep-better) | -0.67 % | Q1_T100k_1 | 1 | 0 |
| keep_s2024 (keep-better) | -7.33 % | Q1_T100k_1 | 1 | 0 |
| keep_s7 (keep-better) | -8.50 % | Q1_T100k_2 | 1 | 0 |
| nonet_s1337 (no suffix) | -0.48 % | Q1_T100k_1 | 1 | 0 |
| nonet_s2024 (no suffix) | -6.42 % | Q1_T100k_1 | 1 | 0 |
| nonet_s7 (no suffix) | -8.31 % | Q1_T100k_1 | 1 | 0 |
| net_s1337 (retry net) | -0.48 % | Q1_T100k_1 | 1 | 0 |
| net_s2024 (retry net) | -6.42 % | Q1_T100k_1 | 1 | 0 |
| net_s7 (retry net) | -8.31 % | Q1_T100k_1 | 1 | 0 |

### The keep counters (summed over the draw's meshes and paths; from the untimed replay)

| arm | rebuilds judged | rejected | share rejected | nodes of rejected rebuilds | per frame | share of all rebuilt nodes |
|---|---:|---:|---:|---:|---:|---:|
| keep_s1337 | 66 | 4 | 6.1 % | 2778 | 10.852 | 5.2 % |
| keep_s2024 | 63 | 4 | 6.3 % | 3234 | 12.633 | 5.9 % |
| keep_s7 | 61 | 4 | 6.6 % | 3232 | 12.625 | 6.2 % |
| growth_keep | 90 | 4 | 4.4 % | 3444 | 13.453 | 6.1 % |

### The retry net's counters (reported family; summed over the draw's meshes and paths)

| arm | rebuilds checked | marked poor | retries | repaired | gave up |
|---|---:|---:|---:|---:|---:|
| net_s1337 | 66 | 0 | 0 | 0 | 0 |
| net_s2024 | 64 | 1 | 0 | 0 | 0 |
| net_s7 | 61 | 1 | 0 | 0 | 0 |

Gap closed between the growth rule and the perfect picker: -32 %.

## Time by part per frame (profile pass of draw Q only; microseconds and share of the arm's frame; `keep` is its own part)

| arm | the refit | the area terms | the input build | the inference | the root choice | the subtree rebuilds | the second refit | the safety net (two SAH reads) | keep-better (cost reads, copy aside, copy back) | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 13.85 (20 %) | 3.16 (5 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 51.35 (74 %) | 1.17 (2 %) | 0.00 (0 %) | 0.00 (0 %) | 0.03 (0 %) | 69.55 |
| growth | 10.63 (27 %) | 0.10 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.06 (0 %) | 25.02 (64 %) | 3.40 (9 %) | 0.00 (0 %) | 0.00 (0 %) | 0.04 (0 %) | 39.25 |
| keep_s2024 | 10.83 (25 %) | 0.11 (0 %) | 0.52 (1 %) | 0.35 (1 %) | 0.06 (0 %) | 26.26 (61 %) | 3.48 (8 %) | 0.00 (0 %) | 1.60 (4 %) | 0.10 (0 %) | 43.30 |
| nonet_s2024 | 11.02 (27 %) | 0.11 (0 %) | 0.51 (1 %) | 0.33 (1 %) | 0.06 (0 %) | 26.33 (64 %) | 2.82 (7 %) | 0.00 (0 %) | 0.00 (0 %) | 0.10 (0 %) | 41.29 |
| net_s2024 | 10.71 (26 %) | 0.11 (0 %) | 0.51 (1 %) | 0.34 (1 %) | 0.08 (0 %) | 26.28 (63 %) | 2.84 (7 %) | 1.02 (2 %) | 0.00 (0 %) | 0.11 (0 %) | 42.01 |
| growth_keep | 10.92 (26 %) | 0.10 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.06 (0 %) | 25.03 (60 %) | 4.14 (10 %) | 0.00 (0 %) | 1.74 (4 %) | 0.04 (0 %) | 42.03 |
| perfect | 10.84 (51 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 8.50 (40 %) | 1.92 (9 %) | 0.00 (0 %) | 0.00 (0 %) | 0.05 (0 %) | 21.31 |

Draw Q: the picker with keep-better (worst model) is slower than the growth rule (43.30 against 39.25 us per frame in the profile pass). The part that decides is keep-better (cost reads, copy aside, copy back): 1.60 against 0.00 us. Keep-better itself costs 1.60 us per frame (3.7 %).

What a rejected rebuild wastes (draw Q, worst model; the build time per node is taken as the same for every rebuild, so this is an estimate): 12.633 of 212.61 built nodes per frame are thrown away, about 1.560 of the 26.26 us per frame spent building. Keep-better's own reads and copies cost 1.60 us per frame on top.

## Inference (reported; the picker's answer is used on the CPU, inside the frame)

- CPU, inside the frame (profile pass of draw Q, worst model): inputs 0.63 us + model 0.35 us = 0.98 us per frame; keep-better's reads and copies 1.60 us per frame on top. No separate cost limit; everything is inside the timed number.

| arm | CPU inputs, us | CPU model p50 | p95 | p99 |
|---|---:|---:|---:|---:|
| nonet_s1337 | 0.61 | 0.16 | 0.17 | 0.27 |
| nonet_s2024 | 0.61 | 0.16 | 0.17 | 0.28 |
| nonet_s7 | 0.61 | 0.25 | 0.26 | 0.35 |

GPU numbers, QUOTED from idea 217's record (playground/_output/217_drift_node_picker/full/10_inference/inference.json), not measured here:

| family | GPU batch 1 p50, us | p95 | p99 | batched, us per frame |
|---|---:|---:|---:|---:|
| rf | 1052 | 1154 | 1275 | 1.542 |
| gbt | 811 | 891 | 972 | 3.712 |
| mlp | 267 | 296 | 340 | 0.333 |

The fastest GPU round trip for one frame (267 us) is 6.4 times the whole update of the growth rule (41.73 us), so the CPU is where this inference belongs.

## Pooled reading over all 2 meshes (reported only, never decides)

- Meshes more than 3 % worse than the growth rule's tree (any of the three seed models), WITH keep-better: 0 of 2.
- Meshes more than 3 % worse than the growth rule's tree (any of the three seed models), WITHOUT it (no suffix): 0 of 2.
- Meshes more than 3 % worse than the growth rule's tree (any of the three seed models), with the retry net: 0 of 2.

## Notes

- none

## Real time per stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.0 |
| meshes | 8.4 |
| motion | 0.0 |
| inference | 0.4 |
| timing | 6.0 |
| score | 7.2 |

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
