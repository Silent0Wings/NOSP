# Idea 183 step 2: timed flow (full run)

**Verdict: PASS.** field faster than the whole mesh on 5 of 5 large meshes

Gate: option A: field faster than the whole-mesh draw on at least 4 of 5 large self-hiding meshes. Stored masks are timed and reported beside the field, never gated. Holes (wrongly hidden pixels) are reported only.

Meshes passing: 5 of 5 (needs 4). Passed: armadillo, dragon_res1, happy_buddha, lucy_2m5, thai_statue_2m5. Not passed: none.

## Per mesh: field against the whole-mesh draw

Ratio = median over the held-out views of field frame time / whole-mesh frame time, for the worst seed (below 1 is faster); the 95 % bootstrap upper end must also be below 1. A/A twin = whole_b against whole.

| mesh | statue | triangles | ratio (worst seed) | upper end | mesh passes | A/A error / half-width | A/A ok | widened mask k |
|---|---|---:|---:|---:|---|---|---|---:|
| armadillo | Armadillo | 345,944 | 0.800 | 0.817 | yes | 0.0000 / 0.0000 | yes | 2 |
| happy_buddha | Happy Buddha | 1,087,474 | 0.756 | 0.777 | yes | 0.0000 / 0.0000 | yes | 4 |
| lucy_2m5 | Lucy | 2,449,662 (simplified) | 0.834 | 0.852 | yes | 0.0000 / 0.0000 | yes | 12 |
| thai_statue_2m5 | Thai Statue | 2,479,962 (simplified) | 0.807 | 0.822 | yes | 0.0000 / 0.0000 | yes | 8 |
| dragon_res1 | Stanford Dragon | 871,414 | 0.799 | 0.819 | yes | 0.0000 / 0.0000 | yes | 3 |

## Masks beside the field (timed, reported, not gated)

Triangles not drawn (skipped) and wrongly hidden pixels, from the timed runs' stats pass, first seed. The last three columns are the widened stored mask that was actually timed. Holes are reported only.

| mesh | field skipped | field wrong px | stored mask skipped | stored mask wrong px | widened k | widened mask skipped | widened mask wrong px |
|---|---:|---:|---:|---:|---:|---:|---:|
| armadillo | 31.286 % | 0.090 % | 55.804 % | 0.595 % | 2 | 52.446 % | 0.330 % |
| happy_buddha | 35.477 % | 0.097 % | 68.047 % | 1.217 % | 4 | 60.079 % | 0.171 % |
| lucy_2m5 | 26.466 % | 0.091 % | 74.422 % | 5.110 % | 12 | 56.861 % | 0.065 % |
| thai_statue_2m5 | 30.462 % | 0.138 % | 75.354 % | 3.844 % | 8 | 61.930 % | 0.144 % |
| dragon_res1 | 31.144 % | 0.087 % | 65.742 % | 0.966 % | 3 | 59.816 % | 0.237 % |

The widened stored mask is an APPROXIMATION of step 1's equal-quality rule: a unit is drawn when any of the k nearest anchors of each anchor saw it (the union of each anchor's k nearest anchors), where step 1 unions the camera's own k nearest stored views; the tool has no arm for the latter.

## Reported arms (never gated)

Median over the held-out views of each ratio, worst seed (the largest). Below 1 means the first arm is faster.

| mesh | stored mask / whole | widened mask / whole | field / widened mask | field / stored mask |
|---|---:|---:|---:|---:|
| armadillo | 0.579 | 0.631 | 1.310 | 1.389 |
| happy_buddha | 0.457 | 0.534 | 1.436 | 1.580 |
| lucy_2m5 | 0.446 | 0.589 | 1.435 | 1.823 |
| thai_statue_2m5 | 0.425 | 0.561 | 1.445 | 1.830 |
| dragon_res1 | 0.482 | 0.553 | 1.453 | 1.603 |


## Cost breakdown per mesh (idea 179's --mode profile; reported, a measurement aid)

**armadillo**

| stage | GPU us | GPU us minus draw |
|---|---:|---:|
| whole | 100.4 | 23.9 |
| whole_mdi_one | 100.4 | 23.9 |
| whole_mdi_units | 100.5 | 24.0 |
| draw_only | 76.5 | 0.0 |
| upload_buffer | 95.8 | 19.3 |
| upload_uniform | 76.6 | 0.1 |
| compute_side | 169.1 | 92.6 |
| compute_side_d2 | 98.7 | 22.2 |
| compute_side_barrier | 174.9 | 98.4 |
| uniform_compute_side | 129.0 | 52.5 |
| vertex_side | 133.5 | 57.0 |
| vertex_side_d2 | 77.1 | 0.6 |
| vertex_side_barrier | 169.3 | 92.8 |
| uniform_vertex_side | 90.4 | 13.9 |
| old_compute | 173.6 | 97.1 |
| old_vertex | 176.3 | 99.8 |
| uniform_compute | 134.7 | 58.2 |
| uniform_vertex | 124.8 | 48.3 |
| list_subdata | 141.6 | 65.1 |
| list_new_store | 118.5 | 42.0 |

**happy_buddha**

| stage | GPU us | GPU us minus draw |
|---|---:|---:|
| whole | 297.8 | 105.2 |
| whole_mdi_one | 297.8 | 105.2 |
| whole_mdi_units | 297.8 | 105.2 |
| draw_only | 192.6 | 0.0 |
| upload_buffer | 213.6 | 21.0 |
| upload_uniform | 192.6 | 0.1 |
| compute_side | 367.8 | 175.2 |
| compute_side_d2 | 218.1 | 25.5 |
| compute_side_barrier | 375.5 | 182.9 |
| uniform_compute_side | 327.2 | 134.6 |
| vertex_side | 340.5 | 147.9 |
| vertex_side_d2 | 192.6 | -0.0 |
| vertex_side_barrier | 371.8 | 179.2 |
| uniform_vertex_side | 265.9 | 73.3 |
| old_compute | 378.2 | 185.6 |
| old_vertex | 382.1 | 189.5 |
| uniform_compute | 336.0 | 143.4 |
| uniform_vertex | 306.8 | 114.2 |
| list_subdata | 379.1 | 186.6 |
| list_new_store | 344.8 | 152.2 |

**lucy_2m5**

| stage | GPU us | GPU us minus draw |
|---|---:|---:|
| whole | 720.8 | 123.2 |
| whole_mdi_one | 720.9 | 123.2 |
| whole_mdi_units | 720.8 | 123.2 |
| draw_only | 597.7 | 0.0 |
| upload_buffer | 619.0 | 21.3 |
| upload_uniform | 597.6 | -0.1 |
| compute_side | 1144.9 | 547.2 |
| compute_side_d2 | 626.0 | 28.4 |
| compute_side_barrier | 1151.1 | 553.5 |
| uniform_compute_side | 973.1 | 375.4 |
| vertex_side | 1098.7 | 501.0 |
| vertex_side_d2 | 597.9 | 0.2 |
| vertex_side_barrier | 1129.3 | 531.7 |
| uniform_vertex_side | 796.9 | 199.2 |
| old_compute | 1152.5 | 554.8 |
| old_vertex | 1139.1 | 541.5 |
| uniform_compute | 980.1 | 382.5 |
| uniform_vertex | 827.5 | 229.9 |
| list_subdata | 875.3 | 277.6 |
| list_new_store | 866.4 | 268.8 |

**thai_statue_2m5**

| stage | GPU us | GPU us minus draw |
|---|---:|---:|
| whole | 721.4 | 198.0 |
| whole_mdi_one | 721.4 | 198.0 |
| whole_mdi_units | 721.3 | 197.9 |
| draw_only | 523.4 | 0.0 |
| upload_buffer | 561.5 | 38.1 |
| upload_uniform | 524.1 | 0.7 |
| compute_side | 1078.1 | 554.7 |
| compute_side_d2 | 567.8 | 44.4 |
| compute_side_barrier | 1085.4 | 562.0 |
| uniform_compute_side | 915.7 | 392.3 |
| vertex_side | 1024.5 | 501.1 |
| vertex_side_d2 | 523.5 | 0.1 |
| vertex_side_barrier | 1072.2 | 548.8 |
| uniform_vertex_side | 724.5 | 201.1 |
| old_compute | 1098.5 | 575.1 |
| old_vertex | 1093.6 | 570.2 |
| uniform_compute | 935.6 | 412.2 |
| uniform_vertex | 783.2 | 259.8 |
| list_subdata | 881.5 | 358.1 |
| list_new_store | 861.0 | 337.7 |

**dragon_res1**

| stage | GPU us | GPU us minus draw |
|---|---:|---:|
| whole | 231.7 | 65.5 |
| whole_mdi_one | 231.7 | 65.6 |
| whole_mdi_units | 231.7 | 65.6 |
| draw_only | 166.1 | 0.0 |
| upload_buffer | 193.3 | 27.2 |
| upload_uniform | 166.1 | -0.0 |
| compute_side | 318.7 | 152.5 |
| compute_side_d2 | 194.1 | 27.9 |
| compute_side_barrier | 326.8 | 160.7 |
| uniform_compute_side | 274.9 | 108.8 |
| vertex_side | 273.9 | 107.7 |
| vertex_side_d2 | 166.3 | 0.2 |
| vertex_side_barrier | 315.3 | 149.1 |
| uniform_vertex_side | 216.2 | 50.0 |
| old_compute | 327.7 | 161.5 |
| old_vertex | 321.3 | 155.2 |
| uniform_compute | 282.1 | 115.9 |
| uniform_vertex | 262.0 | 95.9 |
| list_subdata | 311.6 | 145.5 |
| list_new_store | 267.7 | 101.5 |

## Pictures (whole, field, stored masks; 3 views per mesh; read and confirmed before a result counts)

- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\armadillo_seed1337_timed_whole_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\armadillo_seed1337_timed_field_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\armadillo_seed1337_timed_stored_mask_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\armadillo_seed1337_timed_stored_mask_wide_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\armadillo_seed1337_timed_whole_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\armadillo_seed1337_timed_field_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\armadillo_seed1337_timed_stored_mask_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\armadillo_seed1337_timed_stored_mask_wide_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\armadillo_seed1337_timed_whole_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\armadillo_seed1337_timed_field_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\armadillo_seed1337_timed_stored_mask_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\armadillo_seed1337_timed_stored_mask_wide_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\happy_buddha_seed1337_timed_whole_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\happy_buddha_seed1337_timed_field_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\happy_buddha_seed1337_timed_stored_mask_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\happy_buddha_seed1337_timed_stored_mask_wide_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\happy_buddha_seed1337_timed_whole_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\happy_buddha_seed1337_timed_field_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\happy_buddha_seed1337_timed_stored_mask_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\happy_buddha_seed1337_timed_stored_mask_wide_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\happy_buddha_seed1337_timed_whole_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\happy_buddha_seed1337_timed_field_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\happy_buddha_seed1337_timed_stored_mask_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\happy_buddha_seed1337_timed_stored_mask_wide_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\lucy_2m5_seed1337_timed_whole_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\lucy_2m5_seed1337_timed_field_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\lucy_2m5_seed1337_timed_stored_mask_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\lucy_2m5_seed1337_timed_stored_mask_wide_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\lucy_2m5_seed1337_timed_whole_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\lucy_2m5_seed1337_timed_field_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\lucy_2m5_seed1337_timed_stored_mask_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\lucy_2m5_seed1337_timed_stored_mask_wide_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\lucy_2m5_seed1337_timed_whole_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\lucy_2m5_seed1337_timed_field_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\lucy_2m5_seed1337_timed_stored_mask_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\lucy_2m5_seed1337_timed_stored_mask_wide_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\thai_statue_2m5_seed1337_timed_whole_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\thai_statue_2m5_seed1337_timed_field_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\thai_statue_2m5_seed1337_timed_stored_mask_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\thai_statue_2m5_seed1337_timed_stored_mask_wide_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\thai_statue_2m5_seed1337_timed_whole_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\thai_statue_2m5_seed1337_timed_field_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\thai_statue_2m5_seed1337_timed_stored_mask_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\thai_statue_2m5_seed1337_timed_stored_mask_wide_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\thai_statue_2m5_seed1337_timed_whole_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\thai_statue_2m5_seed1337_timed_field_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\thai_statue_2m5_seed1337_timed_stored_mask_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\thai_statue_2m5_seed1337_timed_stored_mask_wide_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\dragon_res1_seed1337_timed_whole_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\dragon_res1_seed1337_timed_field_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\dragon_res1_seed1337_timed_stored_mask_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\dragon_res1_seed1337_timed_stored_mask_wide_v0.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\dragon_res1_seed1337_timed_whole_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\dragon_res1_seed1337_timed_field_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\dragon_res1_seed1337_timed_stored_mask_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\dragon_res1_seed1337_timed_stored_mask_wide_v1.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\dragon_res1_seed1337_timed_whole_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\dragon_res1_seed1337_timed_field_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\dragon_res1_seed1337_timed_stored_mask_v2.png
- C:\Users\Gica\Github_Clones\NOSP-\playground\_output\183_curved_occlusion_statues\full\pictures\dragon_res1_seed1337_timed_stored_mask_wide_v2.png

## Limitation

a graduation says in its first lines: (1) the method helps on large meshes that hide much of themselves and does not help on meshes with little self-hiding (idea 179: 3.0 % of T500k_1 skipped, below break-even); (2) Lucy and the Thai Statue were run as simplified copies (about 2.5 million triangles, vertex clustering), not at full size; (3) how the stored mask at equal wrong pixels compared in the timed run

