# 194_growth_rule_small_meshes - gate summary (full run)

gate: On small meshes only (about 80k to 130k triangles): on the test set (every unit of it), the median over the test meshes of the pooled (sum over the test paths) single-thread update time of the growth rule (refit every box, rebuild only the subtrees of the top five levels whose box area has grown past one tau times its area at their last rebuild, with tau chosen once on the calibration meshes and paths 12 to 15 as the largest speed-up whose pooled SAH ratio is at most 1.02) divided by the same pooled sum of the engine rule (refit every box, rebuild the whole tree when its SAH sum has grown past 1.2 times its value after the last rebuild) is below 1, and the upper end of its 95 % bootstrap CI over whole motion paths (10000 resamples, seed 20261109), resampled jointly across the test meshes, is below 1; and the median over the test meshes of the pooled SAH sum of the growth rule divided by the engine rule's is at most 1.02 (the quality limit: a stated loss of at most 2 %). The test paths are ids 32 to 63 of a 64-path generator with the construction of idea 184's (ids 0 to 31 are idea 184's). The fresh meshes are new groupings drawn from the same pool of members as idea 184's meshes (idea 89's closed meshes), not new source models. A member can be in a test mesh and in a calibration mesh, because the calibration meshes are idea 184's groupings and the test meshes are new ones from the same pool. Each test mesh is drawn with idea 95's member rule and new seeds, and kept only if its triangle count is 80000 to 130000 and its member list differs from idea 184's three T100k meshes. All timed by idea 184's tool (build-variants/x184) on the CPU, five arms and 60 timed rounds per mesh. Per test mesh, the A/A control (the engine rule timed twice) must have a ratio within 1.5 % of 1 and a CI half-width of at most 1.5 %; if not, if a test mesh is degenerate, if fewer than 4 test meshes are kept, if the power plan is not Turbo, or if a pin is empty, the verdict is INCOMPLETE. No network is used, so no inference is timed. Reported, never gated: the T250k and T500k meshes of idea 184 on the same paths, the always-refit and interval ablations, the per-mesh spread, the rebuilds per frame and the time by part.

GROWTH RULE ON SMALL MESHES (idea 194, plan_194 sections 2 to 4), speed gate with a 2 % quality limit (owner's choice, decision 285, 2026-11-25); no network, so no inference; the claim is for small meshes only.

Decision: FAIL (every test set must satisfy median_time_ratio < 1 and ci_upper_time_ratio < 1 and median_sah_ratio <= 1.02: 0/1 pass).

The fresh meshes are new groupings drawn from the same pool of members as idea 184's meshes (idea 89's closed meshes), not new source models.

Scope: small meshes only (about 80k to 130k triangles). The quality loss is stated beside the gain: the growth rule may give a tree up to 2 % worse in SAH sum than the engine rule, and the gate allows exactly that much. A member can be in a test mesh and in a calibration mesh, because the calibration meshes are idea 184's groupings and the test meshes are new ones from the same pool.

Test set: median pooled time ratio growth / engine 0.3241 (CI upper 0.3498); median pooled SAH ratio growth / engine 1.0491 (limit 1.02).

| test mesh | triangles | time growth / engine (own CI upper) | SAH growth / engine | A/A ratio | A/A half-width |
|---|---:|---:|---:|---:|---:|
| F1_T100k_1 | 114114 | 0.4222 (0.5004) | 1.0220 | 0.9971 | 0.0010 |
| F1_T100k_2 | 120906 | 0.3655 (0.4170) | 1.0398 | 1.0011 | 0.0012 |
| F1_T100k_3 | 121230 | 0.2780 (0.3275) | 1.0583 | 1.0005 | 0.0013 |
| F2_T100k_1 | 101776 | 0.2408 (0.2838) | 1.0721 | 1.0020 | 0.0007 |
| F2_T100k_2 | 99516 | 0.2828 (0.3086) | 1.0749 | 0.9997 | 0.0009 |
| F3_T100k_1 | 118858 | 0.3845 (0.4636) | 1.0140 | 1.0033 | 0.0013 |
| F3_T100k_2 | 89702 | 0.4049 (0.4894) | 0.9999 | 1.0007 | 0.0011 |
| F3_T100k_3 | 112446 | 0.2263 (0.2535) | 1.1017 | 1.0028 | 0.0011 |

Fresh test meshes and their member lists (idea 89's member names):

- F1_T100k_1: interior_c2651a434cff49e0a2e41a3828d38a89, interior_660b7c0022424891b548547bdd530ac9
- F1_T100k_2: lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593, lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593, lowpoly_100ca2e9ec8143f5aebaa95f4feee42b, lowpoly_100ca2e9ec8143f5aebaa95f4feee42b, thin_5c833c5c09034a46b928f6fbef3f9999, thin_84d49dc0a9214b17ad48eda985f80dea
- F1_T100k_3: organic_1cbaa543782c4a23ba09c5535653065d, lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593, thin_718f759b61924936997ef0dc0ba0d7a2, thin_718f759b61924936997ef0dc0ba0d7a2, lowpoly_c789ae2785584256873929f3fd2621a2, organic_ca3ca69b0fdf496dac1f9a9cfb830c90
- F2_T100k_1: clutter_1060361948a049489e30ecfd98d0fcb0, interior_c58a848ec15f4179a6258bac5a922ed1, interior_8160094ef724462d80ad46660461f5d1, organic_6fb9ded6d2694346abd221051987707f, thin_5c833c5c09034a46b928f6fbef3f9999
- F2_T100k_2: organic_1cbaa543782c4a23ba09c5535653065d, organic_6fb9ded6d2694346abd221051987707f, interior_c2651a434cff49e0a2e41a3828d38a89
- F3_T100k_1: architecture_870f1367c3bd4f5fb2256513cd40402f, lowpoly_722cec53a18f40c89c574f92a7864cf2, interior_660b7c0022424891b548547bdd530ac9
- F3_T100k_2: architecture_845816d6493147fab7a884d74c22c69b, lowpoly_722cec53a18f40c89c574f92a7864cf2, thin_84d49dc0a9214b17ad48eda985f80dea
- F3_T100k_3: interior_c58a848ec15f4179a6258bac5a922ed1, lowpoly_9668b2004b8847b28232eab6d1f22068, interior_c58a848ec15f4179a6258bac5a922ed1, interior_c2651a434cff49e0a2e41a3828d38a89, thin_5c833c5c09034a46b928f6fbef3f9999

Dropped fresh meshes: {"F2_T100k_3": ["143867 triangles, outside 80000 to 130000"]}


One tau for all test meshes, chosen on the calibration meshes and paths 12 to 15: 3.

| tau | pooled calibration time ratio | pooled calibration SAH ratio |
|---:|---:|---:|
| 1.05 | 3.3090 | 0.9827 |
| 1.1 | 2.1967 | 0.9840 |
| 1.2 | 1.2693 | 0.9865 |
| 1.35 | 0.8921 | 0.9909 |
| 1.5 | 0.6368 | 0.9863 |
| 1.75 | 0.4273 | 0.9936 |
| 2 | 0.3483 | 0.9999 |
| 2.5 | 0.2963 | 1.0060 |
| 3 | 0.2765 | 1.0073 |

## Reported, never gated

| tier | time growth / engine (pooled) | CI upper | SAH growth / engine |
|---|---:|---:|---:|
| T250k (idea 184's meshes) | 0.2182 | 0.2486 | 1.0757 |
| T500k (idea 184's meshes) | 0.1805 | 0.2048 | 1.1345 |

| arm (test set, against the engine rule) | time (pooled) | CI upper | SAH (median) |
|---|---:|---:|---:|
| always_refit | 0.2405 | 0.2701 | 1.0708 |
| interval_8 | 1.7829 | 2.0024 | 0.9925 |
| growth | 0.3241 | 0.3498 | 1.0491 |

Rebuilt subtrees per frame (median over the test meshes): baseline 0.06, baseline_b 0.06, growth 0.13, always_refit 0.00, interval_8 0.12

## Time by part per frame (profile pass, test meshes; microseconds and share of the frame)

| arm | the refit | the SAH sum | the feature build | the network inference | the root choice | the subtree rebuilds | the second refit | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 11.51 us (26 %) | 3.30 us (7 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 28.50 us (65 %) | 0.71 us (2 %) | 0.03 us (0 %) | 44.04 us |
| growth | 10.59 us (79 %) | 0.09 us (1 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.05 us (0 %) | 1.72 us (13 %) | 1.00 us (7 %) | 0.03 us (0 %) | 13.49 us |

The growth rule is faster than the engine rule (13.49 against 44.04 us per frame). The part that decides is the subtree rebuilds: 1.72 against 28.50 us, -61 % of the engine rule's frame.

No network is used in this idea, so no inference is timed; the only inference is the tool's own tree work.

## What this does not say

- The test meshes are new groupings of idea 89's closed meshes, not new source models.
- The denominator is the engine rule (refit each frame, rebuild the whole tree past 1.2 times the SAH sum).
- Group boxes are cubes of side sqrt(area) around idea 79's centroid; the motion is synthetic (idea 118's).
- Quick runs use the same meshes and 3 timed rounds; never a verdict.
