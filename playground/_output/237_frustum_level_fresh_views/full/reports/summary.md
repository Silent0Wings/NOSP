# Idea 237: fresh views for winner 232's 30 dB floor (full run)

Quality only. No time is measured and none is claimed. Winner 232 is not changed.

## Deciding numbers (arm frustum_level, winner 232's deciding arm)

- **bonsai**: 192 of 192 fresh views at 30 dB or more; worst 30.35 dB, median 32.77 dB, room above the floor 0.35 dB. Winner 232 on its 96 judged views: worst 30.64 dB, median 32.45 dB, cache hit share 81 %.
- **truck**: 192 of 192 fresh views at 30 dB or more; worst 30.22 dB, median 32.28 dB, room above the floor 0.22 dB. Winner 232 on its 96 judged views: worst 30.36 dB, median 32.25 dB, cache hit share 88 %.
- **garden**: 192 of 192 fresh views at 30 dB or more; worst 30.55 dB, median 31.66 dB, room above the floor 0.55 dB. Winner 232 on its 96 judged views: worst 30.45 dB, median 31.51 dB, cache hit share 84 %.
- **stump**: 192 of 192 fresh views at 30 dB or more; worst 30.41 dB, median 33.52 dB, room above the floor 0.41 dB. Winner 232 on its 96 judged views: worst 30.63 dB, median 33.32 dB, cache hit share 84 %.

Gate (PASS): every scene must satisfy all_views_at_level == 1: 4/4 pass.

Validity: pins of the tool, the parent scripts, the scene files and winner 232's outputs equal their pins: yes, winner 232's policy file equals its recorded sha256: yes, rebuilt cells file equals winner 232's cells file (sha256): yes, decode radius equals winner 232's decode report: yes, replay on winner 232's own judged views equals its rows (PSNR, hit, rung): yes, fresh views: full count, unique ids, equal per band, 2 degrees from every avoided list: yes, every quality row ok, full equals the engine, const_best and frustum_level at their floors: yes, review pictures written (the main session reads them before the result is accepted): yes.

## Constant baseline (const_best, reported, not the gate)

- bonsai: stop 0.065 (rung 3); 192 of 192 fresh views at 30 dB or more; worst 32.05 dB, median 36.47 dB. The constant is under 30 dB on 0 views where frustum_level holds 30 dB (0).
- truck: stop 0.05 (rung 2); 192 of 192 fresh views at 30 dB or more; worst 32.07 dB, median 34.08 dB. The constant is under 30 dB on 0 views where frustum_level holds 30 dB (0).
- garden: stop 0.08 (rung 4); 192 of 192 fresh views at 30 dB or more; worst 30.55 dB, median 31.70 dB. The constant is under 30 dB on 0 views where frustum_level holds 30 dB (0).
- stump: stop 0.1 (rung 5); 192 of 192 fresh views at 30 dB or more; worst 32.90 dB, median 34.44 dB. The constant is under 30 dB on 0 views where frustum_level holds 30 dB (0).

## Levels used by frustum_level

- bonsai: rung histogram {0: 0, 3: 3, 4: 54, 5: 135} (3 distinct); looser than the constant on 189 of 192 views (98 %), equal on 3 (2 %), tighter on 0 (0 %).
- truck: rung histogram {0: 0, 2: 68, 3: 76, 4: 48} (3 distinct); looser than the constant on 124 of 192 views (65 %), equal on 68 (35 %), tighter on 0 (0 %).
- garden: rung histogram {0: 0, 3: 2, 4: 181, 5: 9} (3 distinct); looser than the constant on 9 of 192 views (5 %), equal on 181 (94 %), tighter on 2 (1 %).
- stump: rung histogram {0: 0, 5: 114, 6: 78} (2 distinct); looser than the constant on 78 of 192 views (41 %), equal on 114 (59 %), tighter on 0 (0 %).

## Cache hits and misses

- bonsai: hit share 73 %; hit views worst 30.43 dB, median 32.82 dB; miss views worst 30.35 dB, median 32.62 dB.
- truck: hit share 90 %; hit views worst 30.22 dB, median 32.28 dB; miss views worst 30.60 dB, median 32.28 dB.
- garden: hit share 83 %; hit views worst 30.55 dB, median 31.74 dB; miss views worst 30.74 dB, median 31.27 dB.
- stump: hit share 82 %; hit views worst 30.41 dB, median 33.52 dB; miss views worst 30.86 dB, median 33.40 dB.

## Views under 30 dB


### bonsai

No fresh view under 30 dB.

### truck

No fresh view under 30 dB.

### garden

No fresh view under 30 dB.

### stump

No fresh view under 30 dB.

## Smallest angles and seeds

- bonsai: smallest angle to the avoided lists 2.0006 degrees (floor 2). To winner 230 and 231 views (measured, not avoided): 230_train 0.0356 deg, 111 fresh views nearer than 2 deg; 230_calib 0.2796 deg, 31 fresh views nearer than 2 deg; 231_train 0.1005 deg, 108 fresh views nearer than 2 deg; 231_calib 0.3725 deg, 28 fresh views nearer than 2 deg. Seed used 23701; seeds that did not fill the bands: none.
- truck: smallest angle to the avoided lists 2.0051 degrees (floor 2). To winner 230 and 231 views (measured, not avoided): 230_train 0.1210 deg, 110 fresh views nearer than 2 deg; 230_calib 0.2954 deg, 17 fresh views nearer than 2 deg; 231_train 0.1184 deg, 105 fresh views nearer than 2 deg; 231_calib 0.3913 deg, 16 fresh views nearer than 2 deg. Seed used 23701; seeds that did not fill the bands: none.
- garden: smallest angle to the avoided lists 2.0027 degrees (floor 2). To winner 230 and 231 views (measured, not avoided): 230_train 0.0617 deg, 102 fresh views nearer than 2 deg; 230_calib 0.1500 deg, 21 fresh views nearer than 2 deg; 231_train 0.0541 deg, 106 fresh views nearer than 2 deg; 231_calib 0.5464 deg, 17 fresh views nearer than 2 deg. Seed used 23702; seeds that did not fill the bands: 23701.
- stump: smallest angle to the avoided lists 2.0027 degrees (floor 2). To winner 230 and 231 views (measured, not avoided): 230_train 0.1202 deg, 109 fresh views nearer than 2 deg; 230_calib 0.2943 deg, 21 fresh views nearer than 2 deg; 231_train 0.1184 deg, 103 fresh views nearer than 2 deg; 231_calib 0.3899 deg, 22 fresh views nearer than 2 deg. Seed used 23701; seeds that did not fill the bands: none.

## Pictures

- bonsai: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\237_frustum_level_fresh_views\full\03_quality_bonsai\review_bonsai.png`; contact sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\237_frustum_level_fresh_views\full\02_views\views_bonsai.png`; 3 pictures.
- truck: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\237_frustum_level_fresh_views\full\04_quality_truck\review_truck.png`; contact sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\237_frustum_level_fresh_views\full\02_views\views_truck.png`; 3 pictures.
- garden: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\237_frustum_level_fresh_views\full\05_quality_garden\review_garden.png`; contact sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\237_frustum_level_fresh_views\full\02_views\views_garden.png`; 3 pictures.
- stump: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\237_frustum_level_fresh_views\full\06_quality_stump\review_stump.png`; contact sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\237_frustum_level_fresh_views\full\02_views\views_stump.png`; 3 pictures.

## Not claimed

No speed (winner 232's timing stands as recorded). Not a free camera: orbit views in three distance bands, looking at the centre. Not a GPU renderer. The app's own numbers are not part of this check.

