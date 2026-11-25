# Idea 190: winner 183 re-timed in Turbo (quick run)

Verdict: INCOMPLETE. quick run: wiring and rates only, never a result
Power plan read by the flow: Turbo.
Gate: idea 190: winner 183's gate option A in Turbo: field faster than the whole-mesh draw on at least 4 of 5 large self-hiding meshes.

## Turbo field against the whole-mesh draw, per mesh

| mesh | triangles | Turbo worst-seed median (field / whole) | Turbo faster by | 95 % upper end | mesh passes | Silent (183) faster by |
|---|---|---|---|---|---|---|
| armadillo | 345944 | 0.9703 | 3.0 % faster | 0.9876 | yes | 20.0 % faster |
| dragon_res1 | 871414 | 0.8956 | 10.4 % faster | 0.9206 | yes | 20.1 % faster |

## A/A control (whole_b against whole)

| mesh | ratio | error from 1 | half-width | ok |
|---|---|---|---|---|
| armadillo | 1.00015 | 0.00015 | 0.00092 | yes |
| dragon_res1 | 0.99998 | 0.00002 | 0.00070 | yes |

## Reported, never gated: stored masks (median per seed)

- armadillo, stored_mask/whole: seed 1337: 0.7033
- armadillo, field/stored_mask: seed 1337: 1.3836
- armadillo, stored_mask_wide/whole: seed 1337: 0.7268
- armadillo, field/stored_mask_wide: seed 1337: 1.3207
- dragon_res1, stored_mask/whole: seed 1337: 0.5881
- dragon_res1, field/stored_mask: seed 1337: 1.5151
- dragon_res1, stored_mask_wide/whole: seed 1337: 0.6378
- dragon_res1, field/stored_mask_wide: seed 1337: 1.4148

## Incomplete reasons

- none

## Screenshots (to be read before the result is accepted)

- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\armadillo_seed1337_timed_whole_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\armadillo_seed1337_timed_field_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\armadillo_seed1337_timed_stored_mask_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\armadillo_seed1337_timed_stored_mask_wide_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\armadillo_seed1337_timed_whole_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\armadillo_seed1337_timed_field_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\armadillo_seed1337_timed_stored_mask_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\armadillo_seed1337_timed_stored_mask_wide_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\armadillo_seed1337_timed_whole_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\armadillo_seed1337_timed_field_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\armadillo_seed1337_timed_stored_mask_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\armadillo_seed1337_timed_stored_mask_wide_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\dragon_res1_seed1337_timed_whole_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\dragon_res1_seed1337_timed_field_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\dragon_res1_seed1337_timed_stored_mask_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\dragon_res1_seed1337_timed_stored_mask_wide_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\dragon_res1_seed1337_timed_whole_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\dragon_res1_seed1337_timed_field_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\dragon_res1_seed1337_timed_stored_mask_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\dragon_res1_seed1337_timed_stored_mask_wide_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\dragon_res1_seed1337_timed_whole_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\dragon_res1_seed1337_timed_field_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\dragon_res1_seed1337_timed_stored_mask_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\190_curved_statues_turbo_confirm\quick\pictures\dragon_res1_seed1337_timed_stored_mask_wide_v2.png

Holes (wrongly hidden parts) are reported only; they are never a criterion.
