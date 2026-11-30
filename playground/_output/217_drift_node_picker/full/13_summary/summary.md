# 217_drift_node_picker - summary (full run)

Deciding number: the picker's update time over the growth rule's, worst of 3 seeds, median over 12 new meshes: 0.8889 (+11.1 % faster; the 95 % range ends at 0.9022; both must be below 1). Against the drift-tuned plain threshold (growth:2.5): 0.8899 (range end 0.9023). Tree cost against the growth rule: +2.75 % at the median, +8.04 % on the worst mesh (limits 1 % and 3 %); against the plain threshold: +2.75 % (limit 0).

gate: Idea 217 gate C (owner's pick, decision 345). On the held paths of the newly drawn meshes, timed with features and inference inside the number, worst of 3 seeds: for every run, every leg must hold. Legs: (1) faster_than_growth: the picker's time over the growth rule's (growth:2.5) has median below 1 over meshes and its 95 % range upper end below 1; (2) below_engine_time: median over meshes below 1 against the engine rule; (3) tree_within_tolerance: the tree cost (SAH sum over the 400 frames) of the picker against the growth rule has median over meshes at most 1.0 % worse and no mesh more than 3.0 % worse; (4) faster_than_tau_drift: the picker's time over the drift-tuned plain threshold has median and range upper end below 1; (5) tree_no_worse_than_tau: the picker's tree cost against tau_drift has median at most 0.0 % worse; (6) aa_control_ok: the engine rule timed twice has ratio within 1.5 % of 1 and half-width at most 1.5 %. A failed A/A control ends the run INCOMPLETE.

Gate C, owner's pick (decision 345, 2026-11-27). Held paths of newly drawn meshes; the gated arm is the best on validation.

Decision: FAIL (every run must satisfy faster_than_growth == 1 and below_engine_time == 1 and tree_within_tolerance == 1 and faster_than_tau_drift == 1 and tree_no_worse_than_tau == 1 and aa_control_ok == 1: 0/1 pass).

- faster_than_growth: met
- below_engine_time: met
- tree_within_tolerance: not met
- faster_than_tau_drift: met
- tree_no_worse_than_tau: not met
- aa_control_ok: met

The drift-tuned plain threshold is 2.5, the growth rule's own value: legs 4 and 5 repeat legs 1 and 3 (the plain threshold arm is the growth rule timed a second time), so this run tests four separate legs, not six. That arm is a second A/A control at the gate's own reference: ratio 1.0007, 95 % range 0.9901 to 1.0082, half-width 0.0090.

Gated arm: rf, setting rf_ratio_t2_d4, threshold 0.6405 (the best on validation among rf, gbt, gnn; the count predicted 9.96 % net saving). Oracle ratio R* 1.5. A/A control (engine rule timed twice): ratio 1.0019, half-width 0.0063.

## Every arm on the held paths (time over the growth rule: median over meshes, 95 % range; tree against growth)

| arm | time / growth | 95 % range | tree median | tree worst mesh | us per frame | rebuilt nodes per frame |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 1.3873 | 1.3450 to 1.4356 | -3.13 % | -0.23 % | 32.14 | 99.47 |
| tau_drift | 1.0007 | 0.9901 to 1.0082 | +0.00 % | +0.00 % | 23.18 | 66.95 |
| picker_s1337 | 0.8765 | 0.8602 to 0.8923 | +2.75 % | +7.93 % | 20.25 | 34.17 |
| picker_s2024 | 0.8889 | 0.8721 to 0.9022 | -0.31 % | +3.48 % | 20.51 | 35.74 |
| picker_s7 | 0.8740 | 0.8591 to 0.8860 | +2.60 % | +8.04 % | 20.17 | 34.20 |
| gbt | 0.8939 | 0.8806 to 0.9156 | -0.70 % | +3.49 % | 20.77 | 36.84 |
| mlp | 0.8577 | 0.8433 to 0.8694 | +1.97 % | +5.38 % | 19.84 | 33.78 |
| gnn | 1.0344 | 0.9956 to 1.1048 | -3.33 % | -1.17 % | 25.32 | 78.11 |
| perfect | 0.7270 | 0.7151 to 0.7398 | -3.34 % | +0.63 % | 16.92 | 18.29 |
| always_refit | 0.6088 | 0.5856 to 0.6349 | +2852.39 % | +4186.06 % | 14.19 | 0.00 |
| growth | 1.0000 | 1.0000 to 1.0000 | +0.00 % | +0.00 % | 23.20 | 66.95 |

Gap closed between the growth rule and the perfect picker (the oracle's roots replayed at no decision cost): 43 %.

## Per seed and per mesh (time over growth; tree against growth)

| seed arm | median time | range end | tree median | H1_T100k_2 | H1_T100k_3 | H2_T100k_1 | H2_T100k_2 | H3_T100k_2 | H3_T100k_3 | H4_T100k_1 | H4_T100k_2 | H4_T100k_3 | HS1_T100k_2 | HS2_T100k_1 | HS2_T100k_2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| picker_s1337 | 0.8765 | 0.8923 | +2.75 % | 0.878 / -0.3 % | 0.871 / +7.9 % | 0.864 / +6.6 % | 0.881 / +1.5 % | 0.896 / +1.3 % | 0.896 / +3.5 % | 0.866 / +1.4 % | 0.887 / +4.1 % | 0.872 / +2.4 % | 0.879 / -0.5 % | 0.875 / +3.2 % | 0.841 / +3.1 % |
| picker_s2024 (worst) | 0.8889 | 0.9022 | -0.31 % | 0.890 / -0.4 % | 0.879 / -2.5 % | 0.875 / -0.9 % | 0.893 / -0.2 % | 0.911 / -1.5 % | 0.894 / +0.3 % | 0.887 / +0.7 % | 0.894 / +3.5 % | 0.883 / +0.4 % | 0.891 / -2.1 % | 0.878 / -2.3 % | 0.859 / +1.2 % |
| picker_s7 | 0.8740 | 0.8860 | +2.60 % | 0.864 / +1.0 % | 0.864 / +2.2 % | 0.874 / +8.0 % | 0.874 / +5.3 % | 0.886 / +2.7 % | 0.864 / +5.0 % | 0.876 / +2.1 % | 0.881 / +5.9 % | 0.880 / +4.0 % | 0.889 / +0.1 % | 0.868 / +1.8 % | 0.839 / +2.5 % |

## Time by part per frame (profile pass; microseconds and share of the arm's frame)

| arm | the refit | the area terms | the input build | the inference | the root choice | the subtree rebuilds | the second refit | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 16.11 (49 %) | 2.78 (8 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 13.41 (41 %) | 0.36 (1 %) | 0.03 (0 %) | 32.68 |
| growth | 14.21 (63 %) | 0.09 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.05 (0 %) | 7.23 (32 %) | 0.85 (4 %) | 0.03 (0 %) | 22.47 |
| tau_drift | 13.80 (63 %) | 0.08 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.05 (0 %) | 7.22 (33 %) | 0.85 (4 %) | 0.03 (0 %) | 22.04 |
| picker_s2024 | 13.55 (70 %) | 0.11 (1 %) | 0.49 (3 %) | 0.57 (3 %) | 0.05 (0 %) | 4.08 (21 %) | 0.45 (2 %) | 0.09 (0 %) | 19.39 |
| perfect | 13.05 (85 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 2.04 (13 %) | 0.28 (2 %) | 0.03 (0 %) | 15.40 |

The picker (worst seed) is faster than the growth rule (19.39 against 22.47 us per frame in the profile pass). The part that decides is the subtree rebuilds: 4.08 against 7.23 us.

## Inference (reported, never gated; the gated path is the CPU one inside the tool)

- CPU, inside the frame (profile pass, worst seed): inputs 0.60 us + model 0.57 us = 1.17 us per frame (limit 1.5).

| arm | CPU inputs, us | CPU model p50 | p95 | p99 | GPU batch 1 p50 | p95 | p99 | GPU batched, us per frame |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| rf | 0.59 | 0.42 | 0.45 | 0.50 | 1052 | 1154 | 1275 | 1.542 |
| gbt | 0.59 | 0.44 | 0.58 | 0.62 | 811 | 891 | 972 | 3.712 |
| mlp | 0.60 | 0.17 | 0.18 | 0.20 | 267 | 296 | 340 | 0.333 |
| gnn | 0.60 | 0.46 | 0.47 | 0.55 | 602 | 648 | 735 | 0.693 |

The fastest GPU round trip for one frame (267 us) is 11.5 times the whole update of the growth rule (23.20 us), so the CPU is where this inference belongs.

## The plain threshold on the training paths (every value of winner 205's grid, against growth at 2.5)

| tau | median time ratio | median tree ratio | worst mesh tree ratio | status |
|---:|---:|---:|---:|---|
| 1.05 | 4.6109 | 0.9846 | 1.0082 | eligible |
| 1.1 | 3.1262 | 0.9853 | 1.0045 | eligible |
| 1.2 | 2.1054 | 0.9858 | 1.0129 | eligible |
| 1.35 | 1.5949 | 0.9855 | 1.0131 | eligible |
| 1.5 | 1.3769 | 0.9855 | 1.0092 | eligible |
| 1.75 | 1.2048 | 0.9908 | 1.0186 | eligible |
| 2 | 1.0888 | 0.9922 | 1.0101 | eligible |
| 2.5 | 0.9964 | 1.0000 | 1.0000 | chosen |
| 3 | 0.9513 | 1.0052 | 1.0466 | rejected: tree |
| 4 | 0.8996 | 1.0405 | 1.0669 | rejected: tree |
| 6 | 0.8585 | 1.1085 | 1.2163 | rejected: tree |

## Tree cost and rebuilds per frame bin (pooled over meshes and paths)

| arm | frames | tree against growth | tree against the engine rule | rebuilt nodes per frame | rebuilt subtrees per frame |
|---|---|---:|---:|---:|---:|
| picker_s2024 | 1-32 | -4.82 % | +15.73 % | 123.201 | 0.2938 |
| picker_s2024 | 33-100 | -2.68 % | +17.68 % | 80.103 | 0.0600 |
| picker_s2024 | 101-200 | -3.39 % | +1.72 % | 13.229 | 0.0072 |
| picker_s2024 | 201-400 | +0.25 % | -0.05 % | 17.920 | 0.0090 |
| growth | 1-32 | +0.00 % | +21.60 % | 183.504 | 0.5075 |
| growth | 33-100 | +0.00 % | +20.92 % | 140.705 | 0.1480 |
| growth | 101-200 | +0.00 % | +5.28 % | 52.839 | 0.0317 |
| growth | 201-400 | +0.00 % | -0.30 % | 30.284 | 0.0155 |
| tau_drift | 1-32 | +0.00 % | +21.60 % | 183.504 | 0.5075 |
| tau_drift | 33-100 | +0.00 % | +20.92 % | 140.705 | 0.1480 |
| tau_drift | 101-200 | +0.00 % | +5.28 % | 52.839 | 0.0317 |
| tau_drift | 201-400 | +0.00 % | -0.30 % | 30.284 | 0.0155 |
| perfect | 1-32 | -9.71 % | +9.79 % | 97.619 | 0.2568 |
| perfect | 33-100 | -14.07 % | +3.92 % | 57.018 | 0.0364 |
| perfect | 101-200 | -5.41 % | -0.41 % | 2.189 | 0.0009 |
| perfect | 201-400 | -4.10 % | -4.39 % | 0.482 | 0.0002 |

## Fallbacks on the held paths (frames, summed over meshes and paths)

- picker_s1337: safety rule 720 frames (786 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- picker_s2024: safety rule 750 frames (838 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- picker_s7: safety rule 820 frames (913 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- gbt: safety rule 559 frames (614 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- mlp: safety rule 727 frames (799 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- gnn: safety rule 449 frames (479 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames

## Notes

- 12 timed blocks are shorter than 5 ms (a precision note, not a gate rule)
- tree of the three timed seed models of rf on validation (fitted on all meshes, so these meshes were seen): worst seed -0.02 % at the median, +8.47 % on the worst mesh; OUTSIDE the tolerance (1 % and 3 %). Reported only: the go rule reads the cross-fitted numbers
- cost of the three timed seed models (inputs + model, us per frame): seed 1337 1.01, seed 2024 1.01, seed 7 1.01; worst 1.01, limit 1.5

## Real time per stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.9 |
| meshes | 50.8 |
| motion | 9.2 |
| ceiling | 1634.4 |
| dump | 563.4 |
| train_trees | 274.3 |
| train_networks | 3862.4 |
| second_round | 5801.7 |
| count | 1839.8 |
| inference | 4.6 |
| timing | 869.3 |
| score | 7.7 |

## Not verified

- Rays: none are traced. The tree cost (SAH sum) stands in for traversal cost, as in ideas 205 and 214.
- The held meshes are new groupings of idea 89's closed meshes (new seeds), not new source models.
- Group boxes are cubes around idea 79's centroids, not triangle boxes; drift is translation only, synthetic.
- Growing and short motion: not trained on, not timed. Outside drift the growth rule at 2.5 stays the rule.
- Larger meshes (T250k, T500k): not run.
- The count's predicted net saving is a model from idea 214's part times, not a measurement.
- The profile pass and the inference bench add one clock read per timed part; their numbers run slightly high.
- No picture is produced (no rendering), so there are no screenshots.
- A quick run uses 2 meshes of its own seed, its own path ids (140 to 145) and 64 frames; never a result.
- An earlier quick run (2026-11-27) drew held seed 20261931 and read its first two meshes (H1_T100k_1, H1_T100k_2) on path ids 124 and 125. That seed was then retired and replaced by 20261937 before any full run; the held meshes of this run come from seeds 20261937, 20261932, 20261933, 20261934, 20261935, 20261936.
- Largest member overlap of a held mesh with a calibration mesh: H1_T100k_2 20 % (C2_T100k_3); H1_T100k_3 17 % (C3_T100k_1); H2_T100k_1 33 % (C3_T100k_3); H2_T100k_2 20 % (C1_T100k_1); H3_T100k_2 43 % (C3_T100k_2); H3_T100k_3 29 % (C2_T100k_3); H4_T100k_1 33 % (C2_T100k_2); H4_T100k_2 67 % (C3_T100k_3); H4_T100k_3 20 % (C1_T100k_2); HS1_T100k_2 25 % (C2_T100k_2); HS2_T100k_1 30 % (C1_T100k_1); HS2_T100k_2 50 % (C1_T100k_1). Held meshes share source models with the calibration meshes (new groupings of one pool).
