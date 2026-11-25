# Idea 190: winner 183 re-timed in Turbo (full run)

Verdict: PASS. field faster than the whole mesh on 5 of 5 large meshes
Power plan read by the flow: Turbo.
Gate: idea 190: winner 183's gate option A in Turbo: field faster than the whole-mesh draw on at least 4 of 5 large self-hiding meshes.
Meshes passing: 5 of 5 (the gate needs 4).

## Turbo field against the whole-mesh draw, per mesh

| mesh | triangles | Turbo worst-seed median (field / whole) | Turbo faster by | 95 % upper end | mesh passes | Silent (183) faster by |
|---|---|---|---|---|---|---|
| armadillo | 345944 | 0.8645 | 13.6 % faster | 0.8847 | yes | 20.0 % faster |
| happy_buddha | 1087474 | 0.7821 | 21.8 % faster | 0.8035 | yes | 24.4 % faster |
| lucy_2m5 | 2449662 | 0.8599 | 14.0 % faster | 0.8826 | yes | 16.6 % faster |
| thai_statue_2m5 | 2479962 | 0.8318 | 16.8 % faster | 0.8487 | yes | 19.3 % faster |
| dragon_res1 | 871414 | 0.8223 | 17.8 % faster | 0.8456 | yes | 20.1 % faster |

## A/A control (whole_b against whole)

| mesh | ratio | error from 1 | half-width | ok |
|---|---|---|---|---|
| armadillo | 1.00014 | 0.00014 | 0.00019 | yes |
| dragon_res1 | 1.00003 | 0.00003 | 0.00014 | yes |
| happy_buddha | 1.00000 | 0.00000 | 0.00019 | yes |
| lucy_2m5 | 1.00006 | 0.00006 | 0.00022 | yes |
| thai_statue_2m5 | 0.99996 | 0.00004 | 0.00017 | yes |

## Reported, never gated: stored masks (median per seed)

- armadillo, stored_mask/whole: seed 1337: 0.5688, seed 2024: 0.5693, seed 7: 0.5700
- armadillo, field/stored_mask: seed 1337: 1.4800, seed 2024: 1.5101, seed 7: 1.4862
- armadillo, stored_mask_wide/whole: seed 1337: 0.5998, seed 2024: 0.6211, seed 7: 0.5989
- armadillo, field/stored_mask_wide: seed 1337: 1.3879, seed 2024: 1.3527, seed 7: 1.3942
- happy_buddha, stored_mask/whole: seed 1337: 0.4938, seed 2024: 0.4928, seed 7: 0.4939
- happy_buddha, field/stored_mask: seed 1337: 1.5622, seed 2024: 1.5415, seed 7: 1.5478
- happy_buddha, stored_mask_wide/whole: seed 1337: 0.5446, seed 2024: 0.5293, seed 7: 0.5305
- happy_buddha, field/stored_mask_wide: seed 1337: 1.4200, seed 2024: 1.4315, seed 7: 1.4494
- lucy_2m5, stored_mask/whole: seed 1337: 0.4784, seed 2024: 0.4779, seed 7: 0.4759
- lucy_2m5, field/stored_mask: seed 1337: 1.7639, seed 2024: 1.7750, seed 7: 1.7496
- lucy_2m5, stored_mask_wide/whole: seed 1337: 0.6114, seed 2024: 0.5897, seed 7: 0.5900
- lucy_2m5, field/stored_mask_wide: seed 1337: 1.3964, seed 2024: 1.4344, seed 7: 1.4267
- thai_statue_2m5, stored_mask/whole: seed 1337: 0.4707, seed 2024: 0.4702, seed 7: 0.4674
- thai_statue_2m5, field/stored_mask: seed 1337: 1.6894, seed 2024: 1.6904, seed 7: 1.6947
- thai_statue_2m5, stored_mask_wide/whole: seed 1337: 0.5774, seed 2024: 0.5777, seed 7: 0.5770
- thai_statue_2m5, field/stored_mask_wide: seed 1337: 1.4319, seed 2024: 1.4333, seed 7: 1.4383
- dragon_res1, stored_mask/whole: seed 1337: 0.5216, seed 2024: 0.5196, seed 7: 0.5190
- dragon_res1, field/stored_mask: seed 1337: 1.5817, seed 2024: 1.5835, seed 7: 1.5895
- dragon_res1, stored_mask_wide/whole: seed 1337: 0.5582, seed 2024: 0.5589, seed 7: 0.5604
- dragon_res1, field/stored_mask_wide: seed 1337: 1.4723, seed 2024: 1.4558, seed 7: 1.4659

## Incomplete reasons

- none

## Screenshots (to be read before the result is accepted)

- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\armadillo_seed1337_timed_whole_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\armadillo_seed1337_timed_field_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\armadillo_seed1337_timed_stored_mask_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\armadillo_seed1337_timed_stored_mask_wide_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\armadillo_seed1337_timed_whole_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\armadillo_seed1337_timed_field_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\armadillo_seed1337_timed_stored_mask_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\armadillo_seed1337_timed_stored_mask_wide_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\armadillo_seed1337_timed_whole_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\armadillo_seed1337_timed_field_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\armadillo_seed1337_timed_stored_mask_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\armadillo_seed1337_timed_stored_mask_wide_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\happy_buddha_seed1337_timed_whole_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\happy_buddha_seed1337_timed_field_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\happy_buddha_seed1337_timed_stored_mask_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\happy_buddha_seed1337_timed_stored_mask_wide_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\happy_buddha_seed1337_timed_whole_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\happy_buddha_seed1337_timed_field_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\happy_buddha_seed1337_timed_stored_mask_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\happy_buddha_seed1337_timed_stored_mask_wide_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\happy_buddha_seed1337_timed_whole_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\happy_buddha_seed1337_timed_field_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\happy_buddha_seed1337_timed_stored_mask_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\happy_buddha_seed1337_timed_stored_mask_wide_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\lucy_2m5_seed1337_timed_whole_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\lucy_2m5_seed1337_timed_field_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\lucy_2m5_seed1337_timed_stored_mask_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\lucy_2m5_seed1337_timed_stored_mask_wide_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\lucy_2m5_seed1337_timed_whole_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\lucy_2m5_seed1337_timed_field_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\lucy_2m5_seed1337_timed_stored_mask_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\lucy_2m5_seed1337_timed_stored_mask_wide_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\lucy_2m5_seed1337_timed_whole_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\lucy_2m5_seed1337_timed_field_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\lucy_2m5_seed1337_timed_stored_mask_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\lucy_2m5_seed1337_timed_stored_mask_wide_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\thai_statue_2m5_seed1337_timed_whole_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\thai_statue_2m5_seed1337_timed_field_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\thai_statue_2m5_seed1337_timed_stored_mask_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\thai_statue_2m5_seed1337_timed_stored_mask_wide_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\thai_statue_2m5_seed1337_timed_whole_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\thai_statue_2m5_seed1337_timed_field_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\thai_statue_2m5_seed1337_timed_stored_mask_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\thai_statue_2m5_seed1337_timed_stored_mask_wide_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\thai_statue_2m5_seed1337_timed_whole_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\thai_statue_2m5_seed1337_timed_field_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\thai_statue_2m5_seed1337_timed_stored_mask_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\thai_statue_2m5_seed1337_timed_stored_mask_wide_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\dragon_res1_seed1337_timed_whole_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\dragon_res1_seed1337_timed_field_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\dragon_res1_seed1337_timed_stored_mask_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\dragon_res1_seed1337_timed_stored_mask_wide_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\dragon_res1_seed1337_timed_whole_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\dragon_res1_seed1337_timed_field_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\dragon_res1_seed1337_timed_stored_mask_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\dragon_res1_seed1337_timed_stored_mask_wide_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\dragon_res1_seed1337_timed_whole_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\dragon_res1_seed1337_timed_field_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\dragon_res1_seed1337_timed_stored_mask_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\full\pictures\dragon_res1_seed1337_timed_stored_mask_wide_v2.png

Holes (wrongly hidden parts) are reported only; they are never a criterion.
