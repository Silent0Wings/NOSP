# 224_drift_picker_guarded - summary (quick run)

Deciding number: the picker's update time over the growth rule's, worst of 3 timed seed models, median over 2 fresh meshes: 1.1822 (18.2 % slower; the 95 % range ends at 1.4065; both must be below 1). Tree cost against the growth rule: -8.95 % at the median (limit 1 %), -7.55 % on the worst mesh (limit 3 %). Worst single path of the worst model: -4.40 % (Q1_T100k_3, path 1).

gate: Idea 224 gate C with four legs (decision 358), unchanged from idea 221. On the held paths of the fresh held meshes, timed with features, inference and the safety net inside the number, worst of the three timed seed models: for every run, every leg must hold. Legs: (1) faster_than_growth: the picker's time over the growth rule's (growth:2.5) has median below 1 over meshes and its 95 % range upper end below 1; (2) below_engine_time: median over meshes below 1 against the engine rule; (3) tree_within_tolerance: the tree cost (SAH sum over the 400 frames) of the picker against the growth rule has median over meshes at most 1.0 % worse and no mesh more than 3.0 % worse; (4) aa_control_ok: the engine rule timed twice has ratio within 1.5 % of 1 and half-width at most 1.5 %. A failed A/A control ends the run INCOMPLETE.

Gate C with four legs (decision 358), unchanged from idea 221. Held paths of fresh meshes; the gated arm is idea 221's picker with the safety net, (M, K) picked on validation meshes and paths by a rule fixed before the run.

Decision: not judged (quick run: wiring only, 2 meshes of the quick seed, never a result).

- faster_than_growth: wiring only, not judged (the value reads not met)
- below_engine_time: wiring only, not judged (the value reads met)
- tree_within_tolerance: wiring only, not judged (the value reads met)
- aa_control_ok: wiring only, not judged (the value reads met)

The net: M = 0.1, K = 4, R = 3, picked in the count on idea 217's validation meshes and paths by a rule fixed before the run: eligible when, on every one of the three seed models, the tree is at most 0.5 % worse at the median and 1.5 % on the worst validation mesh (idea 221's half tolerance) AND the worst single validation path is at most 10 % worse than the growth rule's on that path (the main session's guard, not the owner's gate); among the eligible with a predicted net saving of at least 3 % (idea 221's go rule), those within half a point of the best saving are taken as equal (the validation paths may hold no poor rebuild, so the saving cannot tell the settings apart) and the most protective is picked: the smallest M, then the largest K (the one repair on record came 32 frames after the poor rebuild). Oracle ratio R* 1.5. A/A control (engine rule twice): ratio 0.9928, half-width 0.0053.

## Every arm on the held paths (time over the growth rule: median over meshes, 95 % range; tree against growth)

| arm | time / growth | 95 % range | tree median | tree worst mesh | worst path | us per frame | rebuilt nodes per frame |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | 1.5022 | 1.0553 to 2.2632 | -10.89 % | -7.72 % | -6.4 % | 33.98 | 161.30 |
| picker_s1337 | 1.1197 | 0.9102 to 1.3427 | -8.95 % | -8.06 % | -4.8 % | 24.87 | 128.39 |
| picker_s2024 | 1.1267 | 0.9498 to 1.4065 | -10.06 % | -9.86 % | -4.3 % | 25.09 | 125.85 |
| picker_s7 | 1.1822 | 0.9563 to 1.3850 | -9.09 % | -7.55 % | -4.4 % | 26.31 | 138.43 |
| nonet_s1337 | 1.0958 | 0.8994 to 1.3029 | -8.95 % | -8.06 % | -4.8 % | 24.34 | 128.39 |
| nonet_s2024 | 1.0688 | 0.8883 to 1.3723 | -10.05 % | -9.86 % | -4.3 % | 23.87 | 123.97 |
| nonet_s7 | 1.1737 | 0.9541 to 1.3615 | -9.08 % | -7.55 % | -4.4 % | 26.14 | 136.55 |
| ref217_net | 0.9361 | 0.7760 to 1.0498 | -0.31 % | +0.19 % | +2.5 % | 20.89 | 100.64 |
| growth_net | 1.0268 | 0.9824 to 1.0811 | +0.00 % | +0.00 % | +0.0 % | 22.85 | 134.61 |
| perfect | 0.6471 | 0.5907 to 0.7224 | -7.44 % | -5.75 % | -1.3 % | 14.42 | 57.87 |
| growth | 1.0000 | 1.0000 to 1.0000 | +0.00 % | +0.00 % | +0.0 % | 22.29 | 133.35 |

Gap closed between the growth rule and the perfect picker: -51 %.

## Per model of the gated arm and per mesh (time over growth / tree against growth)

| model arm | median time | range end | tree median | worst path | Q1_T100k_1 | Q1_T100k_3 |
|---|---:|---:|---:|---:|---:|---:|
| picker_s1337 | 1.1197 | 1.3427 | -8.95 % | -4.8 % | 1.145 / -9.8 % | 1.094 / -8.1 % |
| picker_s2024 | 1.1267 | 1.4065 | -10.06 % | -4.3 % | 1.134 / -10.3 % | 1.119 / -9.9 % |
| picker_s7 (worst) | 1.1822 | 1.3850 | -9.09 % | -4.4 % | 1.195 / -10.6 % | 1.170 / -7.6 % |

## Worst single path (percent worse than the growth rule's tree on that path): with the net and without it

| arm | worst path | mesh | path index | paths over the guard |
|---|---:|---|---:|---:|
| picker_s1337 (net) | -4.79 % | Q1_T100k_3 | 1 | 0 |
| picker_s2024 (net) | -4.29 % | Q1_T100k_3 | 1 | 0 |
| picker_s7 (net) | -4.40 % | Q1_T100k_3 | 1 | 0 |
| nonet_s1337 (no net) | -4.79 % | Q1_T100k_3 | 1 | 0 |
| nonet_s2024 (no net) | -4.29 % | Q1_T100k_3 | 1 | 0 |
| nonet_s7 (no net) | -4.40 % | Q1_T100k_3 | 1 | 0 |

## The net's counters on the held paths (summed over meshes and paths; from the untimed replay)

| arm | rebuilds checked | marked poor | retries | repaired | gave up |
|---|---:|---:|---:|---:|---:|
| picker_s1337 | 57 | 0 | 0 | 0 | 0 |
| picker_s2024 | 58 | 2 | 5 | 0 | 1 |
| picker_s7 | 64 | 2 | 5 | 0 | 1 |
| ref217_net | 57 | 3 | 5 | 0 | 1 |
| growth_net | 85 | 3 | 3 | 0 | 1 |

## Time by part per frame (profile pass; microseconds and share of the arm's frame; `net` is its own part)

| arm | the refit | the area terms | the input build | the inference | the root choice | the subtree rebuilds | the second refit | the safety net (two SAH reads) | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 11.21 (31 %) | 2.36 (7 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 22.07 (61 %) | 0.58 (2 %) | 0.00 (0 %) | 0.03 (0 %) | 36.25 |
| growth | 8.23 (39 %) | 0.09 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.06 (0 %) | 10.24 (49 %) | 2.28 (11 %) | 0.00 (0 %) | 0.03 (0 %) | 20.94 |
| picker_s7 | 8.52 (32 %) | 0.11 (0 %) | 0.51 (2 %) | 0.32 (1 %) | 0.09 (0 %) | 14.16 (53 %) | 2.04 (8 %) | 0.70 (3 %) | 0.12 (0 %) | 26.58 |
| nonet_s7 | 7.96 (32 %) | 0.11 (0 %) | 0.52 (2 %) | 0.34 (1 %) | 0.05 (0 %) | 13.67 (55 %) | 1.98 (8 %) | 0.00 (0 %) | 0.09 (0 %) | 24.72 |
| ref217_net | 7.80 (40 %) | 0.11 (1 %) | 0.50 (3 %) | 0.57 (3 %) | 0.08 (0 %) | 8.47 (43 %) | 1.62 (8 %) | 0.50 (3 %) | 0.10 (0 %) | 19.74 |
| growth_net | 7.91 (37 %) | 0.11 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.05 (0 %) | 10.29 (48 %) | 2.35 (11 %) | 0.67 (3 %) | 0.03 (0 %) | 21.41 |
| perfect | 7.89 (58 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 4.72 (35 %) | 1.00 (7 %) | 0.00 (0 %) | 0.04 (0 %) | 13.66 |

The picker with the net (worst model) is slower than the growth rule (26.58 against 20.94 us per frame in the profile pass). The part that decides is the subtree rebuilds: 14.16 against 10.24 us. The net itself costs 0.70 us per frame (2.6 %).

## Inference (reported; the picker's answer is used on the CPU, inside the frame)

- CPU, inside the frame (profile pass, worst model): inputs 0.62 us + model 0.32 us = 0.95 us per frame; the net's SAH reads 0.70 us per frame on top. No separate cost limit; everything is inside the timed number.

| arm | CPU inputs, us | CPU model p50 | p95 | p99 |
|---|---:|---:|---:|---:|
| nonet_s1337 | 0.61 | 0.18 | 0.24 | 0.31 |
| nonet_s2024 | 0.61 | 0.17 | 0.18 | 0.24 |
| nonet_s7 | 0.63 | 0.17 | 0.18 | 0.25 |
| ref217_net | 0.62 | 0.44 | 0.45 | 0.52 |

GPU numbers, QUOTED from idea 217's record (playground/_output/217_drift_node_picker/full/10_inference/inference.json), not measured here:

| family | GPU batch 1 p50, us | p95 | p99 | batched, us per frame |
|---|---:|---:|---:|---:|
| rf | 1052 | 1154 | 1275 | 1.542 |
| gbt | 811 | 891 | 972 | 3.712 |
| mlp | 267 | 296 | 340 | 0.333 |

The fastest GPU round trip for one frame (267 us) is 12.0 times the whole update of the growth rule (22.29 us), so the CPU is where this inference belongs.

## Eligibility table of the count (validation meshes and paths; worst seed model of each column)

| M | K | R | eligible | tree median | tree worst mesh | worst path | checks | poor | retries | repaired | gave up | predicted net saving |
|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.1 | 4 | 3 | no | -1.24 % | +2.06 % | +4.12 % | 196 | 6 | 13 | 0 | 4 | 4.21 % |

## Fallbacks on the held paths (frames, summed over meshes and paths)

- picker_s1337: safety rule 6 frames (16 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- picker_s2024: safety rule 8 frames (19 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- picker_s7: safety rule 6 frames (15 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- nonet_s1337: safety rule 6 frames (16 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- nonet_s2024: safety rule 9 frames (20 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- nonet_s7: safety rule 7 frames (16 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- ref217_net: safety rule 11 frames (28 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames

## Notes

- quick run only: the first setting is taken so the wiring can continue; it is NOT eligible and not a result

## Real time per stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.0 |
| meshes | 6.8 |
| motion | 0.0 |
| count | 0.8 |
| inference | 0.4 |
| timing | 3.8 |
| score | 3.9 |

## Not verified

- Rays: none are traced. The tree cost (SAH sum) stands in for traversal cost, as in ideas 205, 214, 217 and 221.
- Drift only, synthetic translation; T100k meshes only; larger meshes not run.
- The held meshes are new groupings of idea 89's closed meshes (new seeds), not new source models.
- The picker's models are idea 217's, fitted on all calibration meshes; nothing is refitted here. (M, K) was picked on the validation meshes, which those models saw; that is why the pick uses half the tolerance.
- The path guard (10 %) is the main session's, not the owner's gate.
- The net counters come from the untimed replay of the held paths, not from the timed blocks.
- The count's predicted net saving is a model from idea 214's part times; it does not include the net's SAH reads.
- The profile pass adds one clock read per timed part; its numbers run slightly high.
- GPU inference is quoted from idea 217's record, not re-measured.
- No picture is produced, so there are no screenshots.
