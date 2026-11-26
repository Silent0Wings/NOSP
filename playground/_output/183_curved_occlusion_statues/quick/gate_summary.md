# Idea 183 step 2: timed flow (quick run)

**Verdict: INCOMPLETE.** quick run: wiring and rates only, never a result

Gate: option A: field faster than the whole-mesh draw on at least 4 of 5 large self-hiding meshes. Stored masks are timed and reported beside the field, never gated. Holes (wrongly hidden pixels) are reported only.

## Per mesh: field against the whole-mesh draw

Ratio = median over the held-out views of field frame time / whole-mesh frame time, for the worst seed (below 1 is faster); the 95 % bootstrap upper end must also be below 1. A/A twin = whole_b against whole.

| mesh | statue | triangles | ratio (worst seed) | upper end | mesh passes | A/A error / half-width | A/A ok | widened mask k |
|---|---|---:|---:|---:|---|---|---|---:|
| armadillo | Armadillo | 345,944 | 1.108 | 1.126 | - | 0.0001 / 0.0002 | yes | 12 |
| dragon_res1 | Stanford Dragon | 871,414 | 1.055 | 1.077 | - | 0.0000 / 0.0001 | yes | 4 |

## Masks beside the field (timed, reported, not gated)

Triangles not drawn (skipped) and wrongly hidden pixels, from the timed runs' stats pass, first seed. The last three columns are the widened stored mask that was actually timed. Holes are reported only.

| mesh | field skipped | field wrong px | stored mask skipped | stored mask wrong px | widened k | widened mask skipped | widened mask wrong px |
|---|---:|---:|---:|---:|---:|---:|---:|
| armadillo | 1.816 % | 0.000 % | 55.428 % | 1.908 % | 12 | 32.292 % | 0.001 % |
| dragon_res1 | 4.648 % | 0.005 % | 64.492 % | 3.424 % | 4 | 51.618 % | 0.569 % |

The widened stored mask is an APPROXIMATION of step 1's equal-quality rule: a unit is drawn when any of the k nearest anchors of each anchor saw it (the union of each anchor's k nearest anchors), where step 1 unions the camera's own k nearest stored views; the tool has no arm for the latter.

## Reported arms (never gated)

Median over the held-out views of each ratio, worst seed (the largest). Below 1 means the first arm is faster.

| mesh | stored mask / whole | widened mask / whole | field / widened mask | field / stored mask |
|---|---:|---:|---:|---:|
| armadillo | 0.648 | 0.843 | 1.311 | 1.698 |
| dragon_res1 | 0.548 | 0.670 | 1.574 | 1.902 |


## Cost breakdown per mesh (idea 179's --mode profile; reported, a measurement aid)

**armadillo**

| stage | GPU us | GPU us minus draw |
|---|---:|---:|
| whole | 99.7 | 1.8 |
| whole_mdi_one | 99.8 | 1.8 |
| whole_mdi_units | 99.7 | 1.7 |
| draw_only | 98.0 | 0.0 |
| upload_buffer | 117.8 | 19.8 |
| upload_uniform | 98.1 | 0.1 |
| compute_side | 188.8 | 90.8 |
| compute_side_d2 | 119.8 | 21.9 |
| compute_side_barrier | 195.1 | 97.1 |
| uniform_compute_side | 149.5 | 51.5 |
| vertex_side | 156.4 | 58.4 |
| vertex_side_d2 | 97.9 | -0.1 |
| vertex_side_barrier | 193.6 | 95.6 |
| uniform_vertex_side | 113.0 | 15.0 |
| old_compute | 194.7 | 96.7 |
| old_vertex | 198.6 | 100.7 |
| uniform_compute | 155.2 | 57.3 |
| uniform_vertex | 149.2 | 51.3 |
| list_subdata | 139.5 | 41.5 |
| list_new_store | 121.1 | 23.1 |

**dragon_res1**

| stage | GPU us | GPU us minus draw |
|---|---:|---:|
| whole | 231.5 | 11.0 |
| whole_mdi_one | 231.5 | 11.1 |
| whole_mdi_units | 231.5 | 11.0 |
| draw_only | 220.4 | 0.0 |
| upload_buffer | 241.2 | 20.8 |
| upload_uniform | 220.4 | 0.0 |
| compute_side | 368.8 | 148.3 |
| compute_side_d2 | 243.0 | 22.6 |
| compute_side_barrier | 375.0 | 154.6 |
| uniform_compute_side | 320.9 | 100.5 |
| vertex_side | 332.3 | 111.8 |
| vertex_side_d2 | 220.6 | 0.2 |
| vertex_side_barrier | 363.5 | 143.1 |
| uniform_vertex_side | 273.7 | 53.3 |
| old_compute | 375.2 | 154.8 |
| old_vertex | 369.9 | 149.5 |
| uniform_compute | 328.3 | 107.8 |
| uniform_vertex | 309.6 | 89.1 |
| list_subdata | 311.0 | 90.6 |
| list_new_store | 266.9 | 46.5 |

## Pictures (whole, field, stored masks; 3 views per mesh; read and confirmed before a result counts)

- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\armadillo_seed1337_timed_whole_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\armadillo_seed1337_timed_field_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\armadillo_seed1337_timed_stored_mask_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\armadillo_seed1337_timed_stored_mask_wide_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\armadillo_seed1337_timed_whole_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\armadillo_seed1337_timed_field_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\armadillo_seed1337_timed_stored_mask_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\armadillo_seed1337_timed_stored_mask_wide_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\armadillo_seed1337_timed_whole_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\armadillo_seed1337_timed_field_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\armadillo_seed1337_timed_stored_mask_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\armadillo_seed1337_timed_stored_mask_wide_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\dragon_res1_seed1337_timed_whole_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\dragon_res1_seed1337_timed_field_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\dragon_res1_seed1337_timed_stored_mask_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\dragon_res1_seed1337_timed_stored_mask_wide_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\dragon_res1_seed1337_timed_whole_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\dragon_res1_seed1337_timed_field_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\dragon_res1_seed1337_timed_stored_mask_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\dragon_res1_seed1337_timed_stored_mask_wide_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\dragon_res1_seed1337_timed_whole_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\dragon_res1_seed1337_timed_field_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\dragon_res1_seed1337_timed_stored_mask_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\quick\pictures\dragon_res1_seed1337_timed_stored_mask_wide_v2.png

## Limitation

a graduation says in its first lines: (1) the method helps on large meshes that hide much of themselves and does not help on meshes with little self-hiding (idea 179: 3.0 % of T500k_1 skipped, below break-even); (2) Lucy and the Thai Statue were run as simplified copies (about 2.5 million triangles, vertex clustering), not at full size; (3) how the stored mask at equal wrong pixels compared in the timed run

