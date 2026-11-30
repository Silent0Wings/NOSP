# 225_drift_picker_confirm - summary (quick run)

Deciding number: draws where all four legs hold for the picker with the net: 0 of 1 (all must). The picker's update time over the growth rule's, worst of 3 seed models, median over each draw's meshes: Q: 1.0078 (0.8 % slower, range end 1.2251, tree -7.49 % median and -5.16 % worst mesh).

gate: Idea 225 confirms idea 224 (decision 370). Gate C with four legs (decision 358), as in ideas 221 and 224, on three NEW draws of 12 fresh held meshes each (new mesh seeds, new held path ids), timed as idea 224 timed its draw, with features, inference and the safety net inside the number, the picker with the net, worst of the three timed seed models within a draw: on every draw of the 3 draws, every leg must hold. Legs: (1) faster_than_growth: the picker's time over the growth rule's (growth:2.5) has median below 1 over the draw's 12 meshes and its 95 % range upper end below 1; (2) below_engine_time: median over the draw's meshes below 1 against the engine rule; (3) tree_within_tolerance: the tree cost (SAH sum over the 400 frames) of the picker against the growth rule has median over the draw's meshes at most 1.0 % worse and no mesh more than 3.0 % worse; (4) aa_control_ok: the engine rule timed twice has ratio within 1.5 % of 1 and half-width at most 1.5 %. A failed A/A control on any draw ends the run INCOMPLETE. The picker without the net gets the same four legs per draw, reported beside the gate and never deciding.

Gate C with four legs (decision 358), unchanged from ideas 221 and 224, on every one of three new draws of 12 fresh held meshes; the gated arm is idea 224's picker with the safety net, fixed (M = 0.1, K = 32, R = 3), nothing picked here.

Decision: not judged (quick run: wiring only, one draw of 2 meshes of the quick seed, never a result).

## The picker WITH the net, per draw (the gate; worst of the three seed models within the draw)

| draw | time over growth (median) | 95 % range end | tree median | tree worst mesh | faster than growth | below engine | tree within limits | A/A control | draw result |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Q | 1.0078 | 1.2251 | -7.49 % | -5.16 % | fail | pass | pass | pass | fail |

## The picker WITHOUT the net, per draw (the same four legs, reported only, never decides)

| draw | time over growth (median) | 95 % range end | tree median | tree worst mesh | faster than growth | below engine | tree within limits | A/A control | draw result |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Q | 0.9657 | 1.1698 | -7.49 % | -5.16 % | fail | pass | pass | pass | fail |

Verdict: not judged. What it means: a pass graduates idea 224 (confirmed by idea 225); a fail on any draw leaves idea 224 a recorded pass that is not a winner.

The net: M = 0.1, K = 32, R = 3, fixed (picked by idea 224's count, read from playground/_output/224_drift_picker_guarded/full/04_count/count.json); the picker mlp_ratio_h8_k0 at 0.4055; nothing is picked here. Oracle ratio R* 1.5.

## Draw Q (2 meshes: Q1_T100k_1, Q1_T100k_3; held path ids 228 to 229)

A/A control (engine rule twice): ratio 0.9986, half-width 0.0076.

### Every arm (time over the growth rule: median over meshes, 95 % range; tree against growth)

| arm | time / growth | 95 % range | tree median | tree worst mesh | worst path | us per frame | rebuilt nodes per frame |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | 1.4738 | 1.2124 to 1.7689 | -17.23 % | -17.00 % | -10.6 % | 60.17 | 302.89 |
| picker_s1337 | 0.9521 | 0.9134 to 0.9776 | -9.56 % | -7.53 % | -1.0 % | 37.58 | 199.24 |
| picker_s2024 | 1.0078 | 0.9083 to 1.2251 | -9.11 % | -8.86 % | -2.8 % | 39.10 | 207.81 |
| picker_s7 | 0.9304 | 0.7914 to 1.0539 | -7.49 % | -5.16 % | -0.6 % | 35.95 | 189.84 |
| nonet_s1337 | 0.9136 | 0.8756 to 0.9387 | -9.56 % | -7.53 % | -1.0 % | 36.07 | 199.24 |
| nonet_s2024 | 0.9657 | 0.8644 to 1.1698 | -9.11 % | -8.86 % | -2.8 % | 37.50 | 207.81 |
| nonet_s7 | 0.9099 | 0.7777 to 1.0380 | -7.49 % | -5.16 % | -0.6 % | 35.18 | 189.84 |
| perfect | 0.6786 | 0.5855 to 0.7459 | -4.87 % | -4.00 % | -0.9 % | 26.51 | 133.34 |
| growth | 1.0000 | 1.0000 to 1.0000 | +0.00 % | +0.00 % | +0.0 % | 39.38 | 246.46 |

### Worst single path (percent worse than the growth rule's tree on that path), with the net and without it

| arm | worst path | mesh | path index | paths over the guard |
|---|---:|---|---:|---:|
| picker_s1337 (net) | -1.02 % | Q1_T100k_1 | 1 | 0 |
| picker_s2024 (net) | -2.79 % | Q1_T100k_1 | 1 | 0 |
| picker_s7 (net) | -0.63 % | Q1_T100k_3 | 1 | 0 |
| nonet_s1337 (no net) | -1.02 % | Q1_T100k_1 | 1 | 0 |
| nonet_s2024 (no net) | -2.79 % | Q1_T100k_1 | 1 | 0 |
| nonet_s7 (no net) | -0.63 % | Q1_T100k_3 | 1 | 0 |

### The net's counters (summed over the draw's meshes and paths; from the untimed replay)

| arm | rebuilds checked | marked poor | retries | repaired | gave up |
|---|---:|---:|---:|---:|---:|
| picker_s1337 | 71 | 0 | 0 | 0 | 0 |
| picker_s2024 | 73 | 0 | 0 | 0 | 0 |
| picker_s7 | 68 | 0 | 0 | 0 | 0 |

Gap closed between the growth rule and the perfect picker: 2 %.

## Time by part per frame (profile pass of draw Q only; microseconds and share of the arm's frame; `net` is its own part)

| arm | the refit | the area terms | the input build | the inference | the root choice | the subtree rebuilds | the second refit | the safety net (two SAH reads) | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 12.83 (22 %) | 2.85 (5 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 41.00 (71 %) | 1.05 (2 %) | 0.00 (0 %) | 0.03 (0 %) | 57.77 |
| growth | 9.75 (27 %) | 0.10 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.06 (0 %) | 22.70 (62 %) | 3.74 (10 %) | 0.00 (0 %) | 0.04 (0 %) | 36.38 |
| picker_s2024 | 9.61 (26 %) | 0.11 (0 %) | 0.53 (1 %) | 0.36 (1 %) | 0.09 (0 %) | 22.15 (60 %) | 3.05 (8 %) | 1.06 (3 %) | 0.10 (0 %) | 37.05 |
| nonet_s2024 | 9.59 (27 %) | 0.11 (0 %) | 0.53 (1 %) | 0.33 (1 %) | 0.06 (0 %) | 22.14 (62 %) | 3.01 (8 %) | 0.00 (0 %) | 0.10 (0 %) | 35.87 |
| perfect | 9.55 (39 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 12.98 (53 %) | 2.11 (9 %) | 0.00 (0 %) | 0.04 (0 %) | 24.67 |

Draw Q: the picker with the net (worst model) is slower than the growth rule (37.05 against 36.38 us per frame in the profile pass). The part that decides is the safety net (two SAH reads): 1.06 against 0.00 us. The net itself costs 1.06 us per frame (2.8 %).

## Inference (reported; the picker's answer is used on the CPU, inside the frame)

- CPU, inside the frame (profile pass of draw Q, worst model): inputs 0.63 us + model 0.36 us = 0.99 us per frame; the net's SAH reads 1.06 us per frame on top. No separate cost limit; everything is inside the timed number.

| arm | CPU inputs, us | CPU model p50 | p95 | p99 |
|---|---:|---:|---:|---:|
| nonet_s1337 | 0.61 | 0.17 | 0.17 | 0.23 |
| nonet_s2024 | 0.62 | 0.17 | 0.19 | 0.29 |
| nonet_s7 | 0.60 | 0.18 | 0.19 | 0.29 |

GPU numbers, QUOTED from idea 217's record (playground/_output/217_drift_node_picker/full/10_inference/inference.json), not measured here:

| family | GPU batch 1 p50, us | p95 | p99 | batched, us per frame |
|---|---:|---:|---:|---:|
| rf | 1052 | 1154 | 1275 | 1.542 |
| gbt | 811 | 891 | 972 | 3.712 |
| mlp | 267 | 296 | 340 | 0.333 |

The fastest GPU round trip for one frame (267 us) is 6.8 times the whole update of the growth rule (39.38 us), so the CPU is where this inference belongs.

## Pooled reading over all 2 meshes (reported only, never decides)

- Meshes more than 3 % worse than the growth rule's tree (any of the three seed models), WITH the net: 0 of 2.
- The same WITHOUT the net: 0 of 2.

## Notes

- none

## Real time per stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.0 |
| meshes | 8.8 |
| motion | 0.0 |
| inference | 0.4 |
| timing | 3.5 |
| score | 5.0 |

## Not verified

- Rays: none are traced. The tree cost (SAH sum) stands in for traversal cost, as in ideas 205, 214, 217, 221 and 224.
- Drift only, synthetic translation; T100k meshes only; larger meshes not run.
- The draws are new groupings of idea 89's closed meshes (new seeds), not new source models.
- The picker's models are idea 217's, fitted on all calibration meshes; nothing is refitted or picked here.
- The net counters come from the untimed replay of the held paths, not from the timed blocks.
- The profile pass adds one clock read per timed part; its numbers run slightly high; one draw's profile is shown.
- GPU inference is quoted from idea 217's record, not re-measured.
- No picture is produced, so there are no screenshots.
