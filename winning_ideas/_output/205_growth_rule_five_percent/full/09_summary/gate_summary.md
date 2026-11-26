# 205_growth_rule_five_percent - gate summary (full run)

gate: On small meshes only (about 80k to 130k triangles): on the test set (every unit of it), the median over the test meshes of the pooled (sum over the test paths) single-thread update time of the growth rule (refit every box, rebuild only the subtrees of the top five levels whose box area has grown past one tau times its area at their last rebuild) divided by the same pooled sum of the engine rule (refit every box, rebuild the whole tree when its SAH sum has grown past 1.2 times its value after the last rebuild) is below 1, and the upper end of its 95 % bootstrap CI over whole motion paths (10000 resamples, seed 20261109), resampled jointly across the test meshes, is below 1; and the median over the test meshes of the pooled SAH sum of the growth rule divided by the engine rule's is at most 1.05 (the quality limit: a stated loss of at most 5 %). Calibration is an addition of this idea (not in idea 194; the margin is an addition of the main session): tau is chosen on fresh calibration meshes (new seeds 20261921 to 20261923, drawn and kept by the same rule as the test meshes; no test mesh and no test path is used) over path ids 0 to 31, as the lowest median (over the calibration meshes) pooled time ratio among the taus whose median pooled SAH ratio is at most 1.04, the quality limit 1.05 less a margin of 0.01; it is frozen before the test. The test paths are ids 64 to 95 of a 96-path generator with the construction of idea 184's (ids 0 to 31 are idea 184's; ids 32 to 63 were read by idea 194). The fresh meshes are new groupings drawn from the same pool of members as idea 184's meshes (idea 89's closed meshes), not new source models. A member can be in a test mesh and in a calibration mesh, since both are new groupings from the same pool; a member can also be in a test mesh of this idea and in one of idea 194's. Idea 194 read test ids 32 to 63 and its own eight meshes; this idea reads neither. Each test mesh is drawn with idea 95's member rule and new seeds (20261911 to 20261914), and kept only if its triangle count is 80000 to 130000, its member list differs from idea 184's three T100k meshes, from idea 194's kept test meshes and from every calibration mesh. All timed by idea 184's tool (build-variants/x184) on the CPU, five arms and 60 timed rounds per mesh. Per test mesh, the A/A control (the engine rule timed twice) must have a ratio within 1.5 % of 1 and a CI half-width of at most 1.5 %; if not, if a test mesh is degenerate, if fewer than 4 test meshes or fewer than 4 calibration meshes are kept, if no threshold meets the calibration limit, if the power plan is not Turbo, or if a pin is empty, the verdict is INCOMPLETE. No network is used, so no inference is timed. Reported, never gated: the T250k and T500k meshes of idea 184 on the same paths, the always-refit and interval ablations, the per-mesh spread, the rebuilds per frame, the time by part, and the calibration and test SAH ratios side by side.

GROWTH RULE ON SMALL MESHES WITH A 5 % QUALITY LIMIT (idea 205, a variant of idea 194; owner's choice 2026-11-26, 'Raise the quality limit to 5 %'); no network, so no inference; the claim is for small meshes only.

Decision: PASS (every test set must satisfy median_time_ratio < 1 and ci_upper_time_ratio < 1 and median_sah_ratio <= 1.05: 1/1 pass).

The fresh meshes are new groupings drawn from the same pool of members as idea 184's meshes (idea 89's closed meshes), not new source models.

Scope: small meshes only (about 80k to 130k triangles). The quality loss is stated beside the gain: the growth rule may give a tree up to 5 % worse in SAH sum than the engine rule, and the gate allows exactly that much. A member can be in a test mesh and in a calibration mesh, since both are new groupings from the same pool; a member can also be in a test mesh of this idea and in one of idea 194's. Idea 194 read test ids 32 to 63 and its own eight meshes; this idea reads neither.

Calibration is an addition of this idea (not in idea 194; the margin is an addition of the main session): tau is chosen on fresh calibration meshes (new seeds 20261921 to 20261923, drawn and kept by the same rule as the test meshes; no test mesh and no test path is used) over path ids 0 to 31, as the lowest median (over the calibration meshes) pooled time ratio among the taus whose median pooled SAH ratio is at most 1.04, the quality limit 1.05 less a margin of 0.01; it is frozen before the test.

Test set: median pooled time ratio growth / engine 0.4022 (CI upper 0.4333); median pooled SAH ratio growth / engine 1.0264 (limit 1.05).

| test mesh | triangles | time growth / engine (own CI upper) | SAH growth / engine | A/A ratio | A/A half-width |
|---|---:|---:|---:|---:|---:|
| F1_T100k_1 | 93534 | 0.4003 (0.4626) | 1.0117 | 1.0021 | 0.0053 |
| F1_T100k_2 | 102536 | 0.2784 (0.3181) | 1.0471 | 1.0005 | 0.0082 |
| F1_T100k_3 | 83343 | 0.4109 (0.4643) | 1.0267 | 1.0034 | 0.0054 |
| F2_T100k_1 | 113526 | 0.4041 (0.4492) | 1.0812 | 0.9934 | 0.0099 |
| F2_T100k_2 | 86041 | 0.2775 (0.3113) | 1.0615 | 0.9989 | 0.0053 |
| F2_T100k_3 | 80773 | 0.2846 (0.3148) | 0.9907 | 1.0009 | 0.0065 |
| F3_T100k_1 | 105875 | 0.4817 (0.6026) | 1.0858 | 0.9988 | 0.0078 |
| F3_T100k_2 | 85883 | 0.6836 (0.8884) | 1.0196 | 0.9990 | 0.0065 |
| F3_T100k_3 | 81207 | 0.5048 (0.6373) | 1.0261 | 0.9970 | 0.0072 |
| F4_T100k_1 | 113502 | 0.3172 (0.3507) | 1.0072 | 1.0019 | 0.0059 |
| F4_T100k_2 | 89512 | 0.2543 (0.2934) | 1.0519 | 1.0017 | 0.0051 |
| F4_T100k_3 | 83212 | 0.7415 (0.8818) | 0.9934 | 1.0081 | 0.0055 |

Fresh test meshes and their member lists (idea 89's member names):

- F1_T100k_1: lowpoly_da4100e56b114cc6bacb5d4c4b85f188, lowpoly_da4100e56b114cc6bacb5d4c4b85f188, thin_718f759b61924936997ef0dc0ba0d7a2, lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593, lowpoly_100ca2e9ec8143f5aebaa95f4feee42b, thin_c4809405c7f54c85aa3ed910a8f8b33d, lowpoly_c789ae2785584256873929f3fd2621a2, lowpoly_c789ae2785584256873929f3fd2621a2, interior_e6113364a9ce4495876a15af3e021606, organic_1cbaa543782c4a23ba09c5535653065d
- F1_T100k_2: interior_c58a848ec15f4179a6258bac5a922ed1, organic_6fb9ded6d2694346abd221051987707f, lowpoly_da4100e56b114cc6bacb5d4c4b85f188, thin_5c833c5c09034a46b928f6fbef3f9999, lowpoly_722cec53a18f40c89c574f92a7864cf2, interior_8160094ef724462d80ad46660461f5d1
- F1_T100k_3: lowpoly_c789ae2785584256873929f3fd2621a2, clutter_8019ed6efcaf4425a7d8db0c3b2be78e
- F2_T100k_1: interior_8160094ef724462d80ad46660461f5d1, lowpoly_da4100e56b114cc6bacb5d4c4b85f188, lowpoly_722cec53a18f40c89c574f92a7864cf2, interior_8160094ef724462d80ad46660461f5d1, thin_de99909c8ede482dbd0e081936c97247, organic_1cbaa543782c4a23ba09c5535653065d
- F2_T100k_2: architecture_e5b1cdbc006f45928ed3b3d4b4043304, interior_f910a53a1f674b089d01d3b382efc6dc, lowpoly_9668b2004b8847b28232eab6d1f22068, clutter_1060361948a049489e30ecfd98d0fcb0, lowpoly_c789ae2785584256873929f3fd2621a2, clutter_1060361948a049489e30ecfd98d0fcb0, architecture_e5b1cdbc006f45928ed3b3d4b4043304
- F2_T100k_3: interior_c58a848ec15f4179a6258bac5a922ed1, interior_f910a53a1f674b089d01d3b382efc6dc, lowpoly_100ca2e9ec8143f5aebaa95f4feee42b
- F3_T100k_1: clutter_6a7665623afa428a9cbed7e9187cb86d, lowpoly_08f98aacb6dd4fe2944db7d93624d12b, thin_5c833c5c09034a46b928f6fbef3f9999
- F3_T100k_2: interior_8160094ef724462d80ad46660461f5d1, clutter_6a7665623afa428a9cbed7e9187cb86d
- F3_T100k_3: thin_de99909c8ede482dbd0e081936c97247, clutter_6a7665623afa428a9cbed7e9187cb86d, interior_c58a848ec15f4179a6258bac5a922ed1
- F4_T100k_1: interior_64566aa3646e4b5e87ec45e7e2775def, interior_c2651a434cff49e0a2e41a3828d38a89, architecture_62609419e7fc4ac78882bc1d1b5b78e9, lowpoly_9668b2004b8847b28232eab6d1f22068, lowpoly_c789ae2785584256873929f3fd2621a2, lowpoly_08f98aacb6dd4fe2944db7d93624d12b, interior_f910a53a1f674b089d01d3b382efc6dc
- F4_T100k_2: lowpoly_722cec53a18f40c89c574f92a7864cf2, organic_cefd12d475764ecd9b21c6abdb77d7eb
- F4_T100k_3: interior_660b7c0022424891b548547bdd530ac9

Fresh calibration meshes (kept) and their member lists:

- C1_T100k_1: lowpoly_08f98aacb6dd4fe2944db7d93624d12b, organic_1cbaa543782c4a23ba09c5535653065d, interior_64566aa3646e4b5e87ec45e7e2775def, organic_ca3ca69b0fdf496dac1f9a9cfb830c90
- C1_T100k_2: organic_6fb9ded6d2694346abd221051987707f, organic_ca3ca69b0fdf496dac1f9a9cfb830c90, interior_f910a53a1f674b089d01d3b382efc6dc
- C1_T100k_3: organic_ca3ca69b0fdf496dac1f9a9cfb830c90, interior_f910a53a1f674b089d01d3b382efc6dc
- C2_T100k_2: interior_c2651a434cff49e0a2e41a3828d38a89, interior_e6113364a9ce4495876a15af3e021606, lowpoly_9668b2004b8847b28232eab6d1f22068, organic_1cbaa543782c4a23ba09c5535653065d
- C2_T100k_3: clutter_1060361948a049489e30ecfd98d0fcb0, architecture_31ef4e67a388429398846816a0556d7e, interior_660b7c0022424891b548547bdd530ac9
- C3_T100k_1: organic_1cbaa543782c4a23ba09c5535653065d, thin_de99909c8ede482dbd0e081936c97247, architecture_31ef4e67a388429398846816a0556d7e, lowpoly_100ca2e9ec8143f5aebaa95f4feee42b, interior_8160094ef724462d80ad46660461f5d1
- C3_T100k_2: interior_c58a848ec15f4179a6258bac5a922ed1, architecture_845816d6493147fab7a884d74c22c69b, lowpoly_c789ae2785584256873929f3fd2621a2, architecture_845816d6493147fab7a884d74c22c69b, architecture_870f1367c3bd4f5fb2256513cd40402f, interior_c2651a434cff49e0a2e41a3828d38a89
- C3_T100k_3: interior_c2651a434cff49e0a2e41a3828d38a89, lowpoly_9750bf6006a340988972e718f2c262f7, architecture_e5b1cdbc006f45928ed3b3d4b4043304, interior_660b7c0022424891b548547bdd530ac9

Dropped fresh meshes: {"C2_T100k_1": ["137556 triangles, outside 80000 to 130000"]}


Calibration (an addition of this idea; fresh meshes, path ids 0 to 31; the median over the 8 calibration meshes of each ratio; the chosen tau is the lowest median time ratio among the taus whose median SAH ratio is at most 1.04, i.e. the quality limit 1.05 less the margin 0.01 added by the main session): tau 2.5. The choice lands at the interior value of the grid, inside the grid.

| tau | median calibration time ratio | median calibration SAH ratio | min SAH | max SAH |
|---:|---:|---:|---:|---:|
| 1.05 | 3.0992 | 0.9805 | 0.9779 | 0.9945 |
| 1.1 | 2.0977 | 0.9870 | 0.9851 | 0.9907 |
| 1.2 | 1.3313 | 0.9958 | 0.9851 | 0.9996 |
| 1.35 | 0.8576 | 1.0066 | 0.9856 | 1.0151 |
| 1.5 | 0.6238 | 1.0142 | 0.9821 | 1.0202 |
| 1.75 | 0.4351 | 1.0213 | 0.9802 | 1.0254 |
| 2 | 0.3444 | 1.0271 | 0.9844 | 1.0399 |
| 2.5 | 0.2848 | 1.0380 | 0.9899 | 1.0571 |
| 3 | 0.2630 | 1.0436 | 0.9939 | 1.0730 |
| 4 | 0.2459 | 1.0537 | 1.0007 | 1.0866 |
| 6 | 0.2456 | 1.0592 | 1.0022 | 1.0887 |

Per calibration mesh at the chosen tau (SAH ratio growth / engine):

- C1_T100k_1: 1.0513
- C1_T100k_2: 1.0314
- C1_T100k_3: 1.0571
- C2_T100k_2: 1.0383
- C2_T100k_3: 1.0098
- C3_T100k_1: 1.0377
- C3_T100k_2: 1.0447
- C3_T100k_3: 0.9899

Calibration said median SAH 1.0380 at this tau; the test reads median 1.0264 over the test meshes (limit 1.05).

## Reported, never gated

| tier | time growth / engine (pooled) | CI upper | SAH growth / engine |
|---|---:|---:|---:|
| T250k (idea 184's meshes) | 0.3005 | 0.3386 | 1.0500 |
| T500k (idea 184's meshes) | 0.2860 | 0.3216 | 1.0949 |

| arm (test set, against the engine rule) | time (pooled) | CI upper | SAH (median) |
|---|---:|---:|---:|
| always_refit | 0.2733 | 0.3031 | 1.0414 |
| interval_8 | 1.9311 | 2.1014 | 0.9913 |
| growth | 0.4022 | 0.4333 | 1.0264 |

Rebuilt subtrees per frame (median over the test meshes): baseline 0.05, baseline_b 0.05, growth 0.15, always_refit 0.00, interval_8 0.12

## Time by part per frame (profile pass, test meshes; microseconds and share of the frame)

| arm | the refit | the SAH sum | the feature build | the network inference | the root choice | the subtree rebuilds | the second refit | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 15.99 us (38 %) | 3.18 us (8 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 21.86 us (52 %) | 0.60 us (1 %) | 0.03 us (0 %) | 41.67 us |
| growth | 12.21 us (76 %) | 0.11 us (1 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.07 us (0 %) | 2.38 us (15 %) | 1.30 us (8 %) | 0.04 us (0 %) | 16.11 us |

The growth rule is faster than the engine rule (16.11 against 41.67 us per frame). The part that decides is the subtree rebuilds: 2.38 against 21.86 us, -47 % of the engine rule's frame.

No network is used in this idea, so no inference is timed; the only inference is the tool's own tree work.

## What this does not say

- The test and calibration meshes are new groupings of idea 89's closed meshes, not new source models.
- The denominator is the engine rule (refit each frame, rebuild the whole tree past 1.2 times the SAH sum).
- Group boxes are cubes of side sqrt(area) around idea 79's centroid; the motion is synthetic (idea 118's).
- Quick runs use the same meshes and 3 timed rounds; never a verdict.
