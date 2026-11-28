# 224_drift_picker_guarded - summary (full run)

Deciding number: the picker's update time over the growth rule's, worst of 3 timed seed models, median over 12 fresh meshes: 0.9384 (6.2 % faster; the 95 % range ends at 0.9610; both must be below 1). Tree cost against the growth rule: -1.83 % at the median (limit 1 %), +0.08 % on the worst mesh (limit 3 %). Worst single path of the worst model: +47.55 % (H2_T100k_1, path 0).

gate: Idea 224 gate C with four legs (decision 358), unchanged from idea 221. On the held paths of the fresh held meshes, timed with features, inference and the safety net inside the number, worst of the three timed seed models: for every run, every leg must hold. Legs: (1) faster_than_growth: the picker's time over the growth rule's (growth:2.5) has median below 1 over meshes and its 95 % range upper end below 1; (2) below_engine_time: median over meshes below 1 against the engine rule; (3) tree_within_tolerance: the tree cost (SAH sum over the 400 frames) of the picker against the growth rule has median over meshes at most 1.0 % worse and no mesh more than 3.0 % worse; (4) aa_control_ok: the engine rule timed twice has ratio within 1.5 % of 1 and half-width at most 1.5 %. A failed A/A control ends the run INCOMPLETE.

Gate C with four legs (decision 358), unchanged from idea 221. Held paths of fresh meshes; the gated arm is idea 221's picker with the safety net, (M, K) picked on validation meshes and paths by a rule fixed before the run.

Decision: PASS (every run must satisfy faster_than_growth == 1 and below_engine_time == 1 and tree_within_tolerance == 1 and aa_control_ok == 1: 1/1 pass).

- faster_than_growth: met
- below_engine_time: met
- tree_within_tolerance: met
- aa_control_ok: met

The net: M = 0.1, K = 32, R = 3, picked in the count on idea 217's validation meshes and paths by a rule fixed before the run: eligible when, on every one of the three seed models, the tree is at most 0.5 % worse at the median and 1.5 % on the worst validation mesh (idea 221's half tolerance) AND the worst single validation path is at most 10 % worse than the growth rule's on that path (the main session's guard, not the owner's gate); among the eligible with a predicted net saving of at least 3 % (idea 221's go rule), those within half a point of the best saving are taken as equal (the validation paths may hold no poor rebuild, so the saving cannot tell the settings apart) and the most protective is picked: the smallest M, then the largest K (the one repair on record came 32 frames after the poor rebuild). Oracle ratio R* 1.5. A/A control (engine rule twice): ratio 1.0016, half-width 0.0057.

## Every arm on the held paths (time over the growth rule: median over meshes, 95 % range; tree against growth)

| arm | time / growth | 95 % range | tree median | tree worst mesh | worst path | us per frame | rebuilt nodes per frame |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | 1.4121 | 1.3434 to 1.4493 | -2.00 % | -1.05 % | +9.4 % | 33.99 | 102.18 |
| picker_s1337 | 0.9299 | 0.9080 to 0.9517 | -1.83 % | -0.05 % | +47.8 % | 22.60 | 42.41 |
| picker_s2024 | 0.9384 | 0.9106 to 0.9610 | -2.22 % | +0.08 % | +47.6 % | 22.65 | 42.02 |
| picker_s7 | 0.9369 | 0.9122 to 0.9569 | -1.94 % | -0.30 % | +47.4 % | 22.65 | 42.02 |
| nonet_s1337 | 0.9140 | 0.8850 to 0.9280 | -2.06 % | -0.05 % | +47.8 % | 22.03 | 40.29 |
| nonet_s2024 | 0.9091 | 0.8826 to 0.9261 | -2.42 % | +0.08 % | +47.6 % | 22.00 | 39.56 |
| nonet_s7 | 0.9063 | 0.8799 to 0.9227 | -2.20 % | -0.17 % | +47.4 % | 21.91 | 39.41 |
| ref217_net | 0.9116 | 0.8827 to 0.9327 | -1.29 % | +1.81 % | +71.3 % | 22.01 | 37.40 |
| growth_net | 1.0222 | 1.0094 to 1.0347 | -0.02 % | +0.02 % | +0.9 % | 24.87 | 66.39 |
| perfect | 0.7309 | 0.7000 to 0.7538 | -9.79 % | +5.06 % | +33.8 % | 17.78 | 17.04 |
| growth | 1.0000 | 1.0000 to 1.0000 | +0.00 % | +0.00 % | +0.0 % | 24.34 | 65.46 |

Gap closed between the growth rule and the perfect picker: 26 %.

## Per model of the gated arm and per mesh (time over growth / tree against growth)

| model arm | median time | range end | tree median | worst path | H1_T100k_1 | H1_T100k_3 | H2_T100k_1 | H2_T100k_2 | H3_T100k_1 | H3_T100k_2 | H3_T100k_3 | H4_T100k_1 | H4_T100k_2 | HS1_T100k_1 | HS1_T100k_2 | HS1_T100k_3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| picker_s1337 | 0.9299 | 0.9517 | -1.83 % | +47.8 % | 0.950 / -2.5 % | 0.936 / -2.4 % | 0.894 / -2.5 % | 0.954 / -2.0 % | 0.941 / -1.5 % | 0.904 / -0.7 % | 0.931 / -8.6 % | 0.928 / -0.1 % | 0.939 / -5.1 % | 0.928 / -1.5 % | 0.929 / -1.7 % | 0.917 / -1.6 % |
| picker_s2024 (worst) | 0.9384 | 0.9610 | -2.22 % | +47.6 % | 0.959 / -2.7 % | 0.941 / -2.4 % | 0.895 / -2.7 % | 0.950 / -2.0 % | 0.945 / -1.5 % | 0.901 / -0.6 % | 0.941 / -8.1 % | 0.921 / +0.1 % | 0.946 / -5.5 % | 0.931 / -1.9 % | 0.927 / -1.9 % | 0.936 / -2.4 % |
| picker_s7 | 0.9369 | 0.9569 | -1.94 % | +47.4 % | 0.962 / -2.0 % | 0.948 / -2.5 % | 0.906 / -2.8 % | 0.936 / -1.3 % | 0.940 / -1.8 % | 0.896 / -0.7 % | 0.944 / -7.4 % | 0.922 / -0.3 % | 0.938 / -3.9 % | 0.935 / -1.6 % | 0.928 / -1.7 % | 0.940 / -2.4 % |

## Worst single path (percent worse than the growth rule's tree on that path): with the net and without it

| arm | worst path | mesh | path index | paths over the guard |
|---|---:|---|---:|---:|
| picker_s1337 (net) | +47.81 % | H2_T100k_1 | 0 | 1 |
| picker_s2024 (net) | +47.55 % | H2_T100k_1 | 0 | 1 |
| picker_s7 (net) | +47.40 % | H2_T100k_1 | 0 | 1 |
| nonet_s1337 (no net) | +47.81 % | H2_T100k_1 | 0 | 1 |
| nonet_s2024 (no net) | +47.55 % | H2_T100k_1 | 0 | 1 |
| nonet_s7 (no net) | +47.40 % | H2_T100k_1 | 0 | 1 |

## The net's counters on the held paths (summed over meshes and paths; from the untimed replay)

| arm | rebuilds checked | marked poor | retries | repaired | gave up |
|---|---:|---:|---:|---:|---:|
| picker_s1337 | 3045 | 62 | 73 | 6 | 19 |
| picker_s2024 | 2994 | 65 | 75 | 3 | 21 |
| picker_s7 | 3013 | 69 | 83 | 3 | 23 |
| ref217_net | 2887 | 63 | 74 | 0 | 19 |
| growth_net | 5639 | 200 | 79 | 3 | 21 |

## Time by part per frame (profile pass; microseconds and share of the arm's frame; `net` is its own part)

| arm | the refit | the area terms | the input build | the inference | the root choice | the subtree rebuilds | the second refit | the safety net (two SAH reads) | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 17.49 (50 %) | 2.88 (8 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 14.10 (40 %) | 0.37 (1 %) | 0.00 (0 %) | 0.03 (0 %) | 34.87 |
| growth | 15.57 (65 %) | 0.09 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.05 (0 %) | 7.29 (31 %) | 0.83 (3 %) | 0.00 (0 %) | 0.03 (0 %) | 23.87 |
| picker_s2024 | 15.16 (69 %) | 0.11 (0 %) | 0.50 (2 %) | 0.31 (1 %) | 0.08 (0 %) | 5.08 (23 %) | 0.48 (2 %) | 0.21 (1 %) | 0.09 (0 %) | 22.02 |
| nonet_s2024 | 14.40 (70 %) | 0.11 (1 %) | 0.49 (2 %) | 0.31 (1 %) | 0.05 (0 %) | 4.73 (23 %) | 0.47 (2 %) | 0.00 (0 %) | 0.09 (0 %) | 20.64 |
| ref217_net | 14.36 (69 %) | 0.11 (1 %) | 0.50 (2 %) | 0.57 (3 %) | 0.08 (0 %) | 4.38 (21 %) | 0.45 (2 %) | 0.19 (1 %) | 0.09 (0 %) | 20.73 |
| growth_net | 14.29 (62 %) | 0.10 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.05 (0 %) | 7.43 (32 %) | 0.83 (4 %) | 0.33 (1 %) | 0.03 (0 %) | 23.05 |
| perfect | 14.08 (87 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 1.91 (12 %) | 0.25 (2 %) | 0.00 (0 %) | 0.03 (0 %) | 16.27 |

The picker with the net (worst model) is faster than the growth rule (22.02 against 23.87 us per frame in the profile pass). The part that decides is the subtree rebuilds: 5.08 against 7.29 us. The net itself costs 0.21 us per frame (0.9 %).

## Inference (reported; the picker's answer is used on the CPU, inside the frame)

- CPU, inside the frame (profile pass, worst model): inputs 0.61 us + model 0.31 us = 0.93 us per frame; the net's SAH reads 0.21 us per frame on top. No separate cost limit; everything is inside the timed number.

| arm | CPU inputs, us | CPU model p50 | p95 | p99 |
|---|---:|---:|---:|---:|
| nonet_s1337 | 0.59 | 0.16 | 0.16 | 0.22 |
| nonet_s2024 | 0.60 | 0.16 | 0.17 | 0.19 |
| nonet_s7 | 0.60 | 0.16 | 0.16 | 0.22 |
| ref217_net | 0.60 | 0.42 | 0.43 | 0.51 |

GPU numbers, QUOTED from idea 217's record (playground/_output/217_drift_node_picker/full/10_inference/inference.json), not measured here:

| family | GPU batch 1 p50, us | p95 | p99 | batched, us per frame |
|---|---:|---:|---:|---:|
| rf | 1052 | 1154 | 1275 | 1.542 |
| gbt | 811 | 891 | 972 | 3.712 |
| mlp | 267 | 296 | 340 | 0.333 |

The fastest GPU round trip for one frame (267 us) is 11.0 times the whole update of the growth rule (24.34 us), so the CPU is where this inference belongs.

## Eligibility table of the count (validation meshes and paths; worst seed model of each column)

| M | K | R | eligible | tree median | tree worst mesh | worst path | checks | poor | retries | repaired | gave up | predicted net saving |
|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.1 | 4 | 3 | yes | -2.02 % | -0.01 % | +6.52 % | 3109 | 56 | 119 | 4 | 35 | 7.10 % |
| 0.1 | 16 | 3 | yes | -2.08 % | -0.01 % | +6.52 % | 3068 | 56 | 90 | 4 | 26 | 7.63 % |
| 0.1 | 32 | 3 | yes | -2.08 % | +0.00 % | +6.52 % | 3057 | 56 | 81 | 4 | 20 | 7.61 % |
| 0.25 | 4 | 3 | yes | -2.00 % | -0.01 % | +6.52 % | 3079 | 31 | 79 | 1 | 25 | 7.35 % |
| 0.25 | 16 | 3 | yes | -2.08 % | -0.01 % | +6.52 % | 3062 | 31 | 75 | 1 | 24 | 7.63 % |
| 0.25 | 32 | 3 | yes | -2.08 % | +0.00 % | +6.52 % | 3051 | 31 | 69 | 1 | 18 | 7.61 % |
| 0.5 | 4 | 3 | yes | -2.08 % | -0.01 % | +6.52 % | 3076 | 26 | 73 | 0 | 24 | 7.30 % |
| 0.5 | 16 | 3 | yes | -2.08 % | -0.01 % | +6.52 % | 3063 | 26 | 72 | 0 | 24 | 7.53 % |
| 0.5 | 32 | 3 | yes | -2.08 % | +0.00 % | +6.52 % | 3051 | 26 | 66 | 0 | 18 | 7.61 % |

## Fallbacks on the held paths (frames, summed over meshes and paths)

- picker_s1337: safety rule 609 frames (780 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- picker_s2024: safety rule 657 frames (829 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- picker_s7: safety rule 647 frames (830 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- nonet_s1337: safety rule 635 frames (807 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- nonet_s2024: safety rule 678 frames (853 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- nonet_s7: safety rule 667 frames (851 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- ref217_net: safety rule 831 frames (1071 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames

## Notes

- 7 timed blocks are shorter than 5 ms (a precision note, not a gate rule)

## Real time per stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.0 |
| meshes | 47.9 |
| motion | 5.2 |
| count | 24.9 |
| inference | 1.5 |
| timing | 829.9 |
| score | 6.8 |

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
