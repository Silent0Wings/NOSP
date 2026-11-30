# Idea 237: fresh views for winner 232's 30 dB floor (quick run)

Quality only. No time is measured and none is claimed. Winner 232 is not changed.

## Deciding numbers (arm frustum_level, winner 232's deciding arm)

- **bonsai_trimmed**: 6 of 6 fresh views at 30 dB or more; worst 37.20 dB, median 38.64 dB, room above the floor 7.20 dB. Winner 232 on its 96 judged views: worst not recorded dB, median not recorded dB, cache hit share not recorded.

Gate (FAIL): only 1/4 scene rows measured; an incomplete gate cannot pass.

Validity: pins of the tool, the parent scripts, the scene files and winner 232's outputs equal their pins: yes, winner 232's policy file equals its recorded sha256: yes, rebuilt cells file equals winner 232's cells file (sha256): yes, decode radius equals winner 232's decode report: yes, replay on winner 232's own judged views equals its rows (PSNR, hit, rung): yes, fresh views: full count, unique ids, equal per band, 2 degrees from every avoided list: NO, every quality row ok, full equals the engine, const_best and frustum_level at their floors: yes, review pictures written (the main session reads them before the result is accepted): yes.

## Constant baseline (const_best, reported, not the gate)

- bonsai_trimmed: stop 0.2 (rung 7); 6 of 6 fresh views at 30 dB or more; worst 34.50 dB, median 35.98 dB. The constant is under 30 dB on 0 views where frustum_level holds 30 dB (0).

## Levels used by frustum_level

- bonsai_trimmed: rung histogram {0: 0, 6: 6} (1 distinct); looser than the constant on 0 of 6 views (0 %), equal on 0 (0 %), tighter on 6 (100 %).

## Cache hits and misses

- bonsai_trimmed: hit share 0 %; hit views worst not recorded dB, median not recorded dB; miss views worst 37.20 dB, median 38.64 dB.

## Views under 30 dB


### bonsai_trimmed

No fresh view under 30 dB.

## Smallest angles and seeds

- bonsai_trimmed: smallest angle to the avoided lists 2.3596 degrees (floor 2). To winner 230 and 231 views (measured, not avoided): not measured in this run. Seed used 23701; seeds that did not fill the bands: none.

## Pictures

- bonsai_trimmed: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\237_frustum_level_fresh_views\quick\03_quality_bonsai\review_bonsai_trimmed.png`; contact sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\237_frustum_level_fresh_views\quick\02_views\views_bonsai_trimmed.png`; 3 pictures.

## Not claimed

No speed (winner 232's timing stands as recorded). Not a free camera: orbit views in three distance bands, looking at the centre. Not a GPU renderer. The app's own numbers are not part of this check.

