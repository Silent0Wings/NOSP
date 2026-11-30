# 221_drift_picker_cautious - summary (quick run)

Deciding number: the picker's update time over the growth rule's, worst of 3 timed model(s), median over 2 fresh meshes: 1.0899 (-9.0 % faster; the 95 % range ends at 1.1782; both must be below 1). Tree cost against the growth rule: -4.58 % at the median, -3.45 % on the worst mesh (limits 1 % and 3 %).

gate: Idea 221 gate C with four legs (owner pick, decision 358). On the held paths of the fresh held meshes, timed with features and inference inside the number, worst of the timed seeds: for every run, every leg must hold. Legs: (1) faster_than_growth: the picker's time over the growth rule's (growth:2.5) has median below 1 over meshes and its 95 % range upper end below 1; (2) below_engine_time: median over meshes below 1 against the engine rule; (3) tree_within_tolerance: the tree cost (SAH sum over the 400 frames) of the picker against the growth rule has median over meshes at most 1.0 % worse and no mesh more than 3.0 % worse; (4) aa_control_ok: the engine rule timed twice has ratio within 1.5 % of 1 and half-width at most 1.5 %. A failed A/A control ends the run INCOMPLETE.

Gate C with four legs, owner's pick (decision 358, 2026-11-28). Held paths of fresh meshes; the gated arm is picked on the timed models with half the tolerance on validation.

Decision: not judged (quick run: wiring only, 2 meshes of the quick seed, never a result).

- faster_than_growth: wiring only, not judged (the value reads not met)
- below_engine_time: wiring only, not judged (the value reads met)
- tree_within_tolerance: wiring only, not judged (the value reads met)
- aa_control_ok: wiring only, not judged (the value reads not met)

Gated arm: single::gbt_ratio_t8_l4_r10::1 (single arm, setting gbt_ratio_t8_l4_r10, threshold 0.1862); picked on the timed models (tree at most 0.5 % at the median and 1.5 % on the worst validation mesh, every seed); the count predicted 3.56 % net saving. Oracle ratio R* 1.5. A/A control (engine rule timed twice): ratio 0.9941, half-width 0.0271.

## Every arm on the held paths (time over the growth rule: median over meshes, 95 % range; tree against growth)

| arm | time / growth | 95 % range | tree median | tree worst mesh | us per frame | rebuilt nodes per frame |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 1.7372 | 1.4029 to 2.3103 | -9.71 % | -6.62 % | 83.90 | 335.55 |
| picker_s1337 | 1.0868 | 1.0295 to 1.1687 | -4.58 % | -4.26 % | 52.64 | 223.78 |
| picker_s2024 | 1.0759 | 0.9566 to 1.1782 | -4.84 % | -3.45 % | 52.26 | 222.11 |
| picker_s7 | 1.0899 | 1.0590 to 1.1403 | -4.95 % | -3.69 % | 52.84 | 213.21 |
| other_mlp | 1.6150 | 1.3664 to 1.9804 | -8.15 % | -6.25 % | 78.29 | 346.84 |
| other_rf | 1.2109 | 1.1443 to 1.4084 | -5.29 % | -4.10 % | 58.64 | 261.24 |
| idea217_rf_ratio_t2_d4 | 0.8432 | 0.6754 to 1.0830 | +0.82 % | +2.80 % | 40.87 | 148.64 |
| perfect | 0.6768 | 0.5560 to 0.8413 | +1.03 % | +1.71 % | 32.70 | 113.82 |
| growth | 1.0000 | 1.0000 to 1.0000 | +0.00 % | +0.00 % | 48.54 | 222.26 |

Gap closed between the growth rule and the perfect picker (the oracle's roots replayed at no decision cost): -27 %.

## Per model of the gated arm and per mesh (time over growth; tree against growth)

| model arm | median time | range end | tree median | Q1_T100k_1 | Q1_T100k_2 |
|---|---:|---:|---:|---:|---:|
| picker_s1337 | 1.0868 | 1.1687 | -4.58 % | 1.042 / -4.9 % | 1.132 / -4.3 % |
| picker_s2024 | 1.0759 | 1.1782 | -4.84 % | 1.091 / -3.4 % | 1.061 / -6.2 % |
| picker_s7 (worst) | 1.0899 | 1.1403 | -4.95 % | 1.064 / -6.2 % | 1.116 / -3.7 % |

## Time by part per frame (profile pass; microseconds and share of the arm's frame)

| arm | the refit | the area terms | the input build | the inference | the root choice | the subtree rebuilds | the second refit | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 19.45 (21 %) | 3.92 (4 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 65.24 (72 %) | 1.82 (2 %) | 0.06 (0 %) | 90.48 |
| growth | 16.46 (32 %) | 0.12 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.08 (0 %) | 30.39 (59 %) | 4.77 (9 %) | 0.05 (0 %) | 51.86 |
| picker_s7 | 15.58 (29 %) | 0.15 (0 %) | 0.67 (1 %) | 1.03 (2 %) | 0.08 (0 %) | 32.80 (60 %) | 4.23 (8 %) | 0.13 (0 %) | 54.67 |
| other_mlp | 17.32 (21 %) | 0.14 (0 %) | 0.69 (1 %) | 0.45 (1 %) | 0.09 (0 %) | 58.29 (71 %) | 5.22 (6 %) | 0.13 (0 %) | 82.33 |
| other_rf | 15.89 (26 %) | 0.15 (0 %) | 0.69 (1 %) | 0.79 (1 %) | 0.09 (0 %) | 39.03 (63 %) | 4.98 (8 %) | 0.13 (0 %) | 61.74 |
| idea217_rf_ratio_t2_d4 | 15.96 (37 %) | 0.14 (0 %) | 0.67 (2 %) | 0.78 (2 %) | 0.07 (0 %) | 22.83 (52 %) | 3.06 (7 %) | 0.12 (0 %) | 43.65 |
| perfect | 14.70 (44 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 16.02 (48 %) | 2.52 (8 %) | 0.05 (0 %) | 33.29 |

The picker (worst model) is slower than the growth rule (54.67 against 51.86 us per frame in the profile pass). The part that decides is the subtree rebuilds: 32.80 against 30.39 us.

## Inference (reported; the picker's answer is used on the CPU, inside the frame)

- CPU, inside the frame (profile pass, worst model): inputs 0.82 us + model 1.03 us = 1.85 us per frame. There is no separate cost limit (owner pick, decision 358); the cost is inside the timed number.

| arm | CPU inputs, us | CPU model p50 | p95 | p99 |
|---|---:|---:|---:|---:|
| picker_s1337 | 0.74 | 0.48 | 0.69 | 0.72 |
| picker_s2024 | 0.75 | 0.47 | 0.71 | 0.73 |
| picker_s7 | 0.76 | 0.48 | 0.68 | 0.72 |
| other_mlp | 0.74 | 0.19 | 0.20 | 0.33 |
| other_rf | 0.72 | 0.51 | 0.52 | 0.63 |
| idea217_rf_ratio_t2_d4 | 0.71 | 0.50 | 0.53 | 0.60 |

GPU numbers, QUOTED from idea 217's record (playground/_output/217_drift_node_picker/full/10_inference/inference.json), not measured here; they are for idea 217's own chosen settings, not for the arms above:

| family | GPU batch 1 p50, us | p95 | p99 | batched, us per frame |
|---|---:|---:|---:|---:|
| rf | 1052 | 1154 | 1275 | 1.542 |
| gbt | 811 | 891 | 972 | 3.712 |
| mlp | 267 | 296 | 340 | 0.333 |

The fastest GPU round trip for one frame (267 us) is 5.5 times the whole update of the growth rule (48.54 us), so the CPU is where this inference belongs.
The picker's answer is used on the CPU (the update is CPU work), so the CPU numbers are the ones inside the timed frame.

## Eligibility table of the count (validation paths, the timed models)

| arm | setting | threshold | eligible | rebuilt nodes avoided | tree median | tree worst mesh | cost, us | predicted net saving |
|---|---|---:|---|---:|---:|---:|---:|---:|
| single | rf_ratio_t2_d3 | 0.0007815 | no | -4984.9 % | -3.61 % | -1.71 % | 1.09 | -1510.61 % |
| vote | rf_ratio_t2_d3 | 0.0007815 | yes | -1926.3 % | -3.61 % | -1.71 % | 1.62 | -589.63 % |
| single | rf_ratio_t2_d3 | 0.1475 | yes | -647.4 % | -3.05 % | -1.20 % | 1.09 | -200.86 % |
| vote | rf_ratio_t2_d3 | 0.1475 | yes | -448.8 % | -3.89 % | -1.29 % | 1.62 | -143.48 % |
| single | rf_ratio_t2_d4 | 0.0001591 | yes | -2079.6 % | -3.61 % | -1.71 % | 1.22 | -633.94 % |
| vote | rf_ratio_t2_d4 | 0.0001591 | yes | -2079.6 % | -3.61 % | -1.71 % | 2.00 | -637.76 % |
| single | rf_ratio_t2_d4 | 0.2527 | yes | 19.4 % | -1.84 % | +1.16 % | 1.22 | -0.11 % |
| vote | rf_ratio_t2_d4 | 0.2527 | yes | 20.7 % | -1.95 % | +1.28 % | 2.00 | -3.53 % |
| single | rf_ratio_t2_d6 | 0.0001683 | no | -4984.7 % | -3.77 % | -3.07 % | 1.52 | -1512.65 % |
| vote | rf_ratio_t2_d6 | 0.0001683 | no | -4984.7 % | -4.29 % | -3.07 % | 2.97 | -1519.72 % |
| single | rf_ratio_t2_d6 | 0.2613 | yes | 15.8 % | -2.25 % | +0.34 % | 1.52 | -2.71 % |
| vote | rf_ratio_t2_d6 | 0.2613 | yes | 17.6 % | -2.64 % | +0.09 % | 2.97 | -9.23 % |
| single | rf_ratio_t4_d3 | 0.0007123 | yes | -1926.3 % | -3.61 % | -1.71 % | 1.33 | -588.21 % |
| vote | rf_ratio_t4_d3 | 0.0007123 | yes | -1991.7 % | -4.07 % | -2.64 % | 2.40 | -613.19 % |
| single | rf_ratio_t4_d3 | 0.1469 | yes | -600.1 % | -2.47 % | -0.19 % | 1.33 | -187.73 % |
| vote | rf_ratio_t4_d3 | 0.1469 | yes | -569.9 % | -2.47 % | -1.20 % | 2.40 | -183.85 % |
| single | rf_ratio_t4_d4 | 0.0001399 | yes | -2079.6 % | -3.61 % | -1.71 % | 1.63 | -635.98 % |
| vote | rf_ratio_t4_d4 | 0.0001399 | yes | -2289.5 % | -4.22 % | -2.95 % | 3.27 | -707.35 % |
| single | rf_ratio_t4_d4 | 0.2471 | yes | 8.8 % | -1.74 % | +1.33 % | 1.63 | -5.37 % |
| vote | rf_ratio_t4_d4 | 0.2471 | yes | 14.9 % | -2.49 % | -0.32 % | 3.27 | -11.53 % |
| single | gbt_ratio_t8_l4_r10 | 0.01406 | no | -4984.9 % | -4.29 % | -3.07 % | 1.19 | -1511.06 % |
| vote | gbt_ratio_t8_l4_r10 | 0.01406 | no | -4984.9 % | -4.29 % | -3.07 % | 1.93 | -1514.71 % |
| single (gated) | gbt_ratio_t8_l4_r10 | 0.1862 | no | 31.0 % | -1.30 % | +2.77 % | 1.19 | 3.56 % |
| vote | gbt_ratio_t8_l4_r10 | 0.1862 | no | 31.0 % | -1.27 % | +2.79 % | 1.93 | -0.11 % |
| single | gbt_ratio_t8_l4_r30 | 0.001812 | no | -4984.9 % | -4.29 % | -3.07 % | 1.24 | -1511.33 % |
| vote | gbt_ratio_t8_l4_r30 | 0.001812 | no | -4984.7 % | -4.29 % | -3.07 % | 2.09 | -1515.45 % |
| single | gbt_ratio_t8_l4_r30 | 0.2428 | yes | 24.9 % | -1.83 % | +0.15 % | 1.24 | 1.44 % |
| vote | gbt_ratio_t8_l4_r30 | 0.2428 | no | 25.5 % | -0.88 % | +1.70 % | 2.09 | -2.56 % |
| single | gbt_ratio_t16_l4_r10 | 0.006005 | no | -4984.9 % | -4.29 % | -3.07 % | 1.63 | -1513.23 % |
| vote | gbt_ratio_t16_l4_r10 | 0.006005 | no | -4984.9 % | -4.29 % | -3.07 % | 3.18 | -1520.81 % |
| single | gbt_ratio_t16_l4_r10 | 0.2332 | no | 25.6 % | -1.09 % | +1.76 % | 1.63 | -0.25 % |
| vote | gbt_ratio_t16_l4_r10 | 0.2332 | yes | 27.1 % | -1.60 % | +1.03 % | 3.18 | -7.37 % |
| single | gbt_ratio_t16_l4_r30 | 0.0001359 | no | -4899.0 % | -3.77 % | -2.04 % | 1.86 | -1488.43 % |
| vote | gbt_ratio_t16_l4_r30 | 0.0001359 | no | -4843.0 % | -4.27 % | -3.04 % | 3.87 | -1481.40 % |
| single | gbt_ratio_t16_l4_r30 | 0.2558 | yes | 29.9 % | -2.03 % | +1.47 % | 1.86 | -0.10 % |
| vote | gbt_ratio_t16_l4_r30 | 0.2558 | no | 29.7 % | -1.91 % | +1.70 % | 3.87 | -10.03 % |
| single | mlp_ratio_h8_k0 | 0.001926 | no | -4808.7 % | -3.87 % | -3.04 % | 0.92 | -1456.56 % |
| single | mlp_ratio_h8_k0 | 0.242 | yes | 15.0 % | -3.13 % | -0.21 % | 0.92 | 0.02 % |

## Fallbacks on the held paths (frames, summed over meshes and paths)

- picker_s1337: safety rule 1 frames (1 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- picker_s2024: safety rule 1 frames (1 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- picker_s7: safety rule 3 frames (3 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- other_mlp: safety rule 0 frames (0 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- other_rf: safety rule 1 frames (1 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- idea217_rf_ratio_t2_d4: safety rule 7 frames (7 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames

## Notes

- quick run only: wiring arm, NOT eligible, not a result (the largest predicted saving among usable arms, taken so the wiring can continue)

## Real time per stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.0 |
| meshes | 10.2 |
| motion | 0.0 |
| merge | 1.0 |
| count | 39.6 |
| inference | 0.8 |
| timing | 4.3 |
| score | 4.6 |

## Not verified

- Rays: none are traced. The tree cost (SAH sum) stands in for traversal cost, as in ideas 205, 214 and 217.
- Drift only, synthetic translation; T100k meshes only; larger meshes (T250k, T500k) not run.
- The held meshes are new groupings of idea 89's closed meshes (new seeds), not new source models, and share source models with the calibration meshes.
- The models were trained by idea 217 with its held meshes unseen; nothing is refitted here. The timed models were fitted on all calibration meshes, so the validation meshes were seen by them; that is why the pick uses half the tolerance.
- The count's predicted net saving is a model from idea 214's part times, not a measurement.
- The profile pass and the inference bench add one clock read per timed part; their numbers run slightly high.
- GPU inference is quoted from idea 217's record, not re-measured.
- No picture is produced (no rendering), so there are no screenshots.
- A quick run reads idea 217's record for the count side (2 meshes, 2 validation paths, 2 thresholds per setting), uses 2 meshes of its own seed, 64 frames and its own held path ids; never a result.
