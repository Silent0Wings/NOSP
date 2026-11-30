# 217_drift_node_picker - summary (quick run)

Deciding number: the picker's update time over the growth rule's, worst of 1 seeds, median over 2 new meshes: 0.6473 (+35.3 % faster; the 95 % range ends at 0.8040; both must be below 1). Against the drift-tuned plain threshold (growth:2.5): 0.6472 (range end 0.8072). Tree cost against the growth rule: +7.69 % at the median, +13.76 % on the worst mesh (limits 1 % and 3 %); against the plain threshold: +7.69 % (limit 0).

gate: Idea 217 gate C (owner's pick, decision 345). On the held paths of the newly drawn meshes, timed with features and inference inside the number, worst of 3 seeds: for every run, every leg must hold. Legs: (1) faster_than_growth: the picker's time over the growth rule's (growth:2.5) has median below 1 over meshes and its 95 % range upper end below 1; (2) below_engine_time: median over meshes below 1 against the engine rule; (3) tree_within_tolerance: the tree cost (SAH sum over the 400 frames) of the picker against the growth rule has median over meshes at most 1.0 % worse and no mesh more than 3.0 % worse; (4) faster_than_tau_drift: the picker's time over the drift-tuned plain threshold has median and range upper end below 1; (5) tree_no_worse_than_tau: the picker's tree cost against tau_drift has median at most 0.0 % worse; (6) aa_control_ok: the engine rule timed twice has ratio within 1.5 % of 1 and half-width at most 1.5 %. A failed A/A control ends the run INCOMPLETE.

Gate C, owner's pick (decision 345, 2026-11-27). Held paths of newly drawn meshes; the gated arm is the best on validation.

Decision: not judged (quick run: wiring only, 2 meshes of the quick seed, never a result).

- faster_than_growth: wiring only, not judged (the value reads met)
- below_engine_time: wiring only, not judged (the value reads met)
- tree_within_tolerance: wiring only, not judged (the value reads not met)
- faster_than_tau_drift: wiring only, not judged (the value reads met)
- tree_no_worse_than_tau: wiring only, not judged (the value reads not met)
- aa_control_ok: wiring only, not judged (the value reads met)

The drift-tuned plain threshold is 2.5, the growth rule's own value: legs 4 and 5 repeat legs 1 and 3 (the plain threshold arm is the growth rule timed a second time), so this run tests four separate legs, not six. That arm is a second A/A control at the gate's own reference: ratio 1.0008, 95 % range 0.9948 to 1.0139, half-width 0.0095.

Gated arm: rf, setting rf_choice_t4_d3, threshold 0.3262 (the best on validation among rf, gbt, gnn; the count predicted 6.62 % net saving). Oracle ratio R* 1.35. A/A control (engine rule timed twice): ratio 0.9945, half-width 0.0028.

## Every arm on the held paths (time over the growth rule: median over meshes, 95 % range; tree against growth)

| arm | time / growth | 95 % range | tree median | tree worst mesh | us per frame | rebuilt nodes per frame |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 1.5121 | 1.4080 to 1.7146 | -17.43 % | -15.20 % | 52.60 | 238.93 |
| tau_drift | 1.0008 | 0.9948 to 1.0139 | +0.00 % | +0.00 % | 34.66 | 191.63 |
| picker_s1337 | 0.6473 | 0.4975 to 0.8040 | +7.69 % | +13.76 % | 22.06 | 73.56 |
| gbt | 0.8492 | 0.6754 to 1.1505 | -5.82 % | -4.64 % | 29.07 | 130.14 |
| mlp | 0.7890 | 0.7335 to 0.8344 | -2.49 % | -0.20 % | 27.26 | 125.36 |
| gnn | 0.7625 | 0.6989 to 0.8391 | -6.49 % | -6.15 % | 26.31 | 112.29 |
| perfect | 0.6971 | 0.6305 to 0.8247 | -12.59 % | -10.39 % | 24.08 | 107.03 |
| always_refit | 0.2680 | 0.2383 to 0.3286 | +134.08 % | +183.57 % | 9.26 | 0.00 |
| growth | 1.0000 | 1.0000 to 1.0000 | +0.00 % | +0.00 % | 34.63 | 191.63 |

Gap closed between the growth rule and the perfect picker (the oracle's roots replayed at no decision cost): 119 %.

## Per seed and per mesh (time over growth; tree against growth)

| seed arm | median time | range end | tree median | Q1_T100k_1 | Q1_T100k_3 |
|---|---:|---:|---:|---:|---:|
| picker_s1337 (worst) | 0.6473 | 0.8040 | +7.69 % | 0.522 / +13.8 % | 0.772 / +1.6 % |

## Time by part per frame (profile pass; microseconds and share of the arm's frame)

| arm | the refit | the area terms | the input build | the inference | the root choice | the subtree rebuilds | the second refit | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 11.39 (21 %) | 2.71 (5 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 38.78 (72 %) | 0.97 (2 %) | 0.04 (0 %) | 53.89 |
| growth | 9.57 (28 %) | 0.10 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.06 (0 %) | 21.09 (61 %) | 3.77 (11 %) | 0.04 (0 %) | 34.64 |
| tau_drift | 9.50 (28 %) | 0.10 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.06 (0 %) | 21.01 (61 %) | 3.73 (11 %) | 0.04 (0 %) | 34.44 |
| picker_s1337 | 9.37 (42 %) | 0.12 (1 %) | 0.54 (2 %) | 0.74 (3 %) | 0.06 (0 %) | 10.11 (45 %) | 1.21 (5 %) | 0.11 (0 %) | 22.25 |
| perfect | 9.44 (39 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 12.60 (52 %) | 2.20 (9 %) | 0.04 (0 %) | 24.28 |

The picker (worst seed) is faster than the growth rule (22.25 against 34.64 us per frame in the profile pass). The part that decides is the subtree rebuilds: 10.11 against 21.09 us.

## Inference (reported, never gated; the gated path is the CPU one inside the tool)

- CPU, inside the frame (profile pass, worst seed): inputs 0.67 us + model 0.74 us = 1.41 us per frame (limit 1.5).

| arm | CPU inputs, us | CPU model p50 | p95 | p99 | GPU batch 1 p50 | p95 | p99 | GPU batched, us per frame |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| rf | 0.62 | 0.53 | 0.53 | 0.53 | 860 | 939 | 1021 | 2.540 |
| gbt | 0.64 | 0.76 | 0.77 | 0.85 | 838 | 899 | 943 | 2.360 |
| mlp | 0.65 | 0.17 | 0.18 | 0.18 | 273 | 316 | 347 | 1.087 |
| gnn | 0.64 | 0.44 | 0.44 | 0.44 | 595 | 651 | 695 | 2.122 |

The fastest GPU round trip for one frame (273 us) is 7.9 times the whole update of the growth rule (34.63 us), so the CPU is where this inference belongs.

## The plain threshold on the training paths (every value of winner 205's grid, against growth at 2.5)

| tau | median time ratio | median tree ratio | worst mesh tree ratio | status |
|---:|---:|---:|---:|---|
| 1.05 | 8.7089 | 0.8692 | 0.8797 | eligible |
| 1.1 | 5.5109 | 0.8734 | 0.8826 | eligible |
| 1.2 | 3.2275 | 0.8749 | 0.8860 | eligible |
| 1.35 | 2.3759 | 0.8911 | 0.8933 | eligible |
| 1.5 | 1.9401 | 0.8998 | 0.9063 | eligible |
| 1.75 | 1.4727 | 0.9227 | 0.9256 | eligible |
| 2 | 1.3568 | 0.9377 | 0.9427 | eligible |
| 2.5 | 1.0289 | 1.0000 | 1.0000 | chosen |
| 3 | 0.8231 | 1.0572 | 1.0602 | rejected: tree |
| 4 | 0.6333 | 1.1382 | 1.1611 | rejected: tree |
| 6 | 0.5308 | 1.2551 | 1.3414 | rejected: tree |

## Tree cost and rebuilds per frame bin (pooled over meshes and paths)

| arm | frames | tree against growth | tree against the engine rule | rebuilt nodes per frame | rebuilt subtrees per frame |
|---|---|---:|---:|---:|---:|
| picker_s1337 | 1-32 | +28.46 % | +64.76 % | 63.750 | 0.1875 |
| picker_s1337 | 33-64 | -1.12 % | +10.98 % | 83.375 | 0.0312 |
| growth | 1-32 | +0.00 % | +28.26 % | 146.062 | 0.5469 |
| growth | 33-64 | +0.00 % | +12.24 % | 237.195 | 0.2891 |
| tau_drift | 1-32 | +0.00 % | +28.26 % | 146.062 | 0.5469 |
| tau_drift | 33-64 | +0.00 % | +12.24 % | 237.195 | 0.2891 |
| perfect | 1-32 | -16.46 % | +7.15 % | 143.656 | 0.3438 |
| perfect | 33-64 | -6.69 % | +4.73 % | 70.398 | 0.0859 |

## Fallbacks on the held paths (frames, summed over meshes and paths)

- picker_s1337: safety rule 15 frames (15 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- gbt: safety rule 0 frames (0 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- mlp: safety rule 1 frames (1 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- gnn: safety rule 3 frames (4 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames

## Notes

- 1 timed blocks are shorter than 5 ms (a precision note, not a gate rule)
- tree of the three timed seed models of rf on validation (fitted on all meshes, so these meshes were seen): worst seed +9.75 % at the median, +16.05 % on the worst mesh; OUTSIDE the tolerance (1 % and 3 %). Reported only: the go rule reads the cross-fitted numbers
- cost of the three timed seed models (inputs + model, us per frame): seed 1337 1.16; worst 1.16, limit 1.5

## Real time per stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.9 |
| meshes | 9.0 |
| motion | 0.1 |
| ceiling | 26.4 |
| dump | 5.5 |
| train_trees | 11.8 |
| train_networks | 70.8 |
| second_round | 82.4 |
| count | 20.9 |
| inference | 1.6 |
| timing | 5.9 |
| score | 3.2 |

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
- An earlier quick run (2026-11-27) drew held seed 20261931 and read its first two meshes (H1_T100k_1, H1_T100k_2) on path ids 124 and 125. That seed was then retired and replaced by 20261937 before any full run; the held meshes of this run come from seeds 20261941.
- Largest member overlap of a held mesh with a calibration mesh: Q1_T100k_1 29 % (C3_T100k_1); Q1_T100k_3 0 % (C1_T100k_1). Held meshes share source models with the calibration meshes (new groupings of one pool).
