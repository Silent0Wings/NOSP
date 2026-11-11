# 89_view_culled_closed_meshes - gate summary (full run)

gate: for every gated mesh among idea 72's 9 meshes and the 72 Objaverse meshes of ideas 78 and 85, at least 5 gated meshes, taking the worst of 3 seeds: on the held-out unseen directions (cap_holdout) at distance shells 2, 4 and 8: pooled cost of the network arm (the exact back-face triangles plus the groups the network calls hidden) / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, pooled cost below bvh-index, below the better of the two fixed-plane arms (the best constant over SAH trees and the best static root over bvh-index, each chosen on training views only) and below the exact back-face arm, and on every one of those views at most 10 % of the rays that hit the full mesh, on a 64 x 64 grid aimed at the mesh's bounding disc, land on a removed triangle. A mesh is gated when at least 50 % of its triangles are in closed components, read before any label run; a gated mesh whose exact back-face arm has holes above the larger of 0.1 % and one ray on a view is treated as open; every other mesh is reported beside the gate, and fewer than 5 gated meshes ends the run INCOMPLETE.

Gate declared before any code or run (plan_view_culled_closed_meshes.md section 2, owner round 35, 2026-11-10).

Decision: FAIL, 24/35 meshes pass (every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and ratio_vs_bvh_index < 1 and ratio_vs_best_fixed < 1 and ratio_vs_backface < 1 and worst_view_hole_share <= 0.1: 24/35 pass).

## Gate criteria per mesh (worst of the seeds; demoted meshes shown, not gated)

| mesh | triangles | closed share | ratio vs SAH | CI upper | panel beaten | ratio vs bvh-index | ratio vs best fixed | ratio vs back-face | worst hole share | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| high_depth_complexity | 192 | 1.000000 | 0.874787 | 0.889671 | 1.000000 | 0.865928 | 0.856736 | 0.905307 | 0.141059 | fail |
| elongated_diagonal | 260 | 1.000000 | 0.945735 | 0.949200 | 1.000000 | 0.949179 | 0.946218 | 0.986669 | 0.085294 | pass |
| curved_torus | 768 | 1.000000 | 0.930443 | 0.933374 | 1.000000 | 0.945564 | 0.945602 | 0.987313 | 0.040436 | pass |
| architecture_31ef4e67a388429398846816a0556d7e | 2064 | 1.000000 | 0.995373 | 0.996076 | 1.000000 | 0.994810 | 0.995373 | 0.998315 | 0.125000 | fail |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | 4950 | 0.818586 | 0.894992 | 0.898758 | 1.000000 | 0.920046 | 0.927944 | 0.975287 | 0.051646 | pass |
| architecture_845816d6493147fab7a884d74c22c69b | 12920 | 0.767802 | 0.960685 | 0.964226 | 1.000000 | 0.946213 | 1.010309 | 0.973052 | 0.030606 | fail |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 32462 | 0.914546 | 0.888806 | 0.893418 | 1.000000 | 0.941705 | 0.949374 | 0.962792 | 0.023071 | pass |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | 7998 | 0.677169 | 0.986017 | 0.990027 | 1.000000 | 0.988599 | 1.008954 | 0.995625 | 0.025000 | fail |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 3008 | 0.583777 | 0.963774 | 0.967375 | 1.000000 | 0.971826 | 0.980482 | 0.981650 | 0.098676 | pass |
| clutter_6a7665623afa428a9cbed7e9187cb86d | 60591 | 0.742420 | 0.645829 | 0.656598 | 1.000000 | 0.942776 | 0.960380 | 0.957917 | 0.027885 | pass |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | 81067 | 0.770523 | 0.926407 | 0.929809 | 1.000000 | 0.927471 | 0.927862 | 0.967281 | 0.005906 | pass |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 16062 | 0.922550 | 0.936313 | 0.939577 | 1.000000 | 0.951892 | 0.951682 | 0.978145 | 0.058287 | demoted (not gated) |
| interior_64566aa3646e4b5e87ec45e7e2775def | 11757 | 0.561708 | 0.935926 | 0.940793 | 1.000000 | 0.957530 | 0.997897 | 0.969018 | 0.039553 | pass |
| interior_660b7c0022424891b548547bdd530ac9 | 83212 | 0.948373 | 0.883420 | 0.904713 | 0.500000 | 1.023689 | 1.023917 | 1.055359 | 0.011514 | fail |
| interior_8160094ef724462d80ad46660461f5d1 | 25292 | 0.896410 | 0.977809 | 0.984136 | 0.500000 | 1.019858 | 1.073008 | 1.021172 | 0.014327 | fail |
| interior_c2651a434cff49e0a2e41a3828d38a89 | 30902 | 0.590253 | 0.952395 | 0.954438 | 1.000000 | 0.952840 | 0.943611 | 0.991510 | 0.039720 | pass |
| interior_c58a848ec15f4179a6258bac5a922ed1 | 18616 | 0.596476 | 0.964032 | 0.965807 | 1.000000 | 0.974363 | 0.979797 | 0.994335 | 0.049664 | pass |
| interior_e6113364a9ce4495876a15af3e021606 | 13518 | 0.966859 | 0.943058 | 0.946014 | 1.000000 | 0.947746 | 0.969155 | 0.976120 | 0.060638 | pass |
| interior_f910a53a1f674b089d01d3b382efc6dc | 60861 | 0.575541 | 1.017428 | 1.027551 | 0.500000 | 0.969889 | 1.038654 | 0.978359 | 0.011370 | fail |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 1864 | 0.944206 | 0.980224 | 0.982304 | 1.000000 | 0.985270 | 0.986315 | 0.992995 | 0.029279 | pass |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 1296 | 0.790123 | 0.995185 | 0.996443 | 1.000000 | 0.931179 | 0.995185 | 0.940034 | 0.010309 | pass |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | 648 | 1.000000 | 0.942484 | 0.945536 | 1.000000 | 0.943712 | 0.943712 | 0.977572 | 0.078680 | pass |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | 3184 | 0.672111 | 0.951274 | 0.956297 | 1.000000 | 0.964937 | 0.966059 | 0.982553 | 0.037820 | pass |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | 892 | 1.000000 | 0.967565 | 0.970197 | 1.000000 | 0.971625 | 0.971625 | 0.984633 | 0.115063 | fail |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 576 | 1.000000 | 0.967364 | 0.970837 | 1.000000 | 0.973083 | 0.979906 | 0.990038 | 0.047393 | pass |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 2276 | 0.500000 | 0.988216 | 0.989557 | 1.000000 | 0.995742 | 0.995742 | 1.000000 | 0.000000 | fail |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | 584 | 1.000000 | 0.888742 | 0.894459 | 1.000000 | 0.945623 | 0.947583 | 0.975260 | 0.103310 | fail |
| organic_1cbaa543782c4a23ba09c5535653065d | 57174 | 0.546927 | 0.968825 | 0.970660 | 1.000000 | 0.975301 | 0.980106 | 0.990727 | 0.044335 | pass |
| organic_296e93b26e944102abf8f547a6fd68e3 | 72638 | 1.000000 | 0.956260 | 0.959311 | 1.000000 | 0.968483 | 0.971659 | 0.976493 | 0.039481 | demoted (not gated) |
| organic_5b4bf0763aee4e0485003526193bd5fb | 8970 | 1.000000 | 0.974884 | 0.977577 | 1.000000 | 0.979751 | 0.976661 | 0.987238 | 0.103774 | demoted (not gated) |
| organic_6fb9ded6d2694346abd221051987707f | 11440 | 0.500000 | 0.976235 | 0.977659 | 1.000000 | 0.998575 | 0.999521 | 1.000000 | 0.000000 | fail |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 100000 | 1.000000 | 0.978133 | 0.981170 | 1.000000 | 0.985956 | 0.987791 | 0.992474 | 0.013304 | demoted (not gated) |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | 48716 | 0.975860 | 0.892703 | 0.897712 | 1.000000 | 0.931093 | 0.931093 | 0.975342 | 0.031138 | pass |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 86328 | 1.000000 | 0.953755 | 0.956730 | 1.000000 | 0.962997 | 0.952935 | 0.980812 | 0.026786 | pass |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 43420 | 1.000000 | 0.973908 | 0.975960 | 1.000000 | 0.981286 | 0.983426 | 0.993121 | 0.025078 | pass |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 6208 | 0.618557 | 0.962277 | 0.965580 | 1.000000 | 0.975858 | 0.977232 | 0.985041 | 0.058156 | pass |
| thin_84d49dc0a9214b17ad48eda985f80dea | 73598 | 1.000000 | 0.971469 | 0.975415 | 1.000000 | 0.977382 | 0.977723 | 0.983053 | 0.077562 | pass |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | 8970 | 1.000000 | 0.913710 | 0.916859 | 1.000000 | 0.905760 | 0.924528 | 0.963868 | 0.025641 | pass |
| thin_de99909c8ede482dbd0e081936c97247 | 2000 | 0.912000 | 0.961595 | 0.963740 | 1.000000 | 0.969942 | 0.992242 | 0.984199 | 0.048701 | pass |

## Beside the gate and demoted meshes, with reasons

| mesh | status | reason |
|---|---|---|
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | demoted, gated mesh treated as open | backface arm holes above the larger of 0.001 of the hit rays and one ray on a view (worst share 0.002381); treated as open, reported beside the gate |
| organic_296e93b26e944102abf8f547a6fd68e3 | demoted, gated mesh treated as open | backface arm holes above the larger of 0.001 of the hit rays and one ray on a view (worst share 0.002355); treated as open, reported beside the gate |
| organic_5b4bf0763aee4e0485003526193bd5fb | demoted, gated mesh treated as open | backface arm holes above the larger of 0.001 of the hit rays and one ray on a view (worst share 0.004706); treated as open, reported beside the gate |
| organic_8a41705977b44e3f9fe3393b9dccc226 | demoted, gated mesh treated as open | backface arm holes above the larger of 0.001 of the hit rays and one ray on a view (worst share 0.002551); treated as open, reported beside the gate |
| ellipsoid_cluster | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| suzane_lvl_1 | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| bunny | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| dragon_res4 | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| dragon_res3 | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| crytek_sponza | beside the gate | closed share 0.109507 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| architecture_20ec027e13e84d74b82949dfe0765736 | beside the gate | closed share 0.476527 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| architecture_5f76ae90feec49138db773d634f5a8d5 | beside the gate | closed share 0.059397 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| architecture_71beaae082a44ee1b86d38ae0bfcb71b | beside the gate | closed share 0.060365 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | beside the gate | closed share 0.035723 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| architecture_d541383370f147bfbbd4930152b15c14 | beside the gate | closed share 0.007766 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | beside the gate | closed share 0.024075 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| architecture_e593681fdc3240a6b30d3153aed9dfe0 | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| clutter_17364d5099134979b6e54df14195d851 | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| clutter_1e670d29ab9f4415862722edc3ddd83c | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| clutter_a1bd2b1d94794464a8fe66763100fbda | beside the gate | closed share 0.266888 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| clutter_ad2698caa032486d80d4484f18f7141c | beside the gate | closed share 0.483082 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| clutter_ddc4513b011945ca996952bd1ff3204a | beside the gate | closed share 0.323011 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| clutter_efda3efcc76648238e71f33fa56fad1e | beside the gate | closed share 0.068500 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| clutter_f5b1e692c073474482962cb4d0b3420f | beside the gate | closed share 0.013103 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| clutter_fa4a3b8dc76a45c2a4688ef6a8e23345 | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| interior_0e8bae18369349a69017bdc2d7c26c59 | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| interior_229d686ed3c348808432d9093621eefd | beside the gate | closed share 0.017436 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | beside the gate | closed share 0.236202 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| interior_8e13a866ee184bed95bb5b59ddee62cd | beside the gate | closed share 0.274408 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| interior_f53c680e22044541b7ddcb5f712de4d0 | beside the gate | closed share 0.016260 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| lowpoly_3de893a0f1504fb2b43c8d8ece0f060e | beside the gate | closed share 0.438407 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| lowpoly_671a58125ac94b628079c62c9149fd66 | beside the gate | closed share 0.370757 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| lowpoly_d5f66e424c1d42f2883037e2bc87b0cc | beside the gate | closed share 0.454472 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| organic_7883f3408919459f9ad03647105bc292 | beside the gate | closed share 0.035480 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| organic_7a4b19a56ba04d9eb8687c645bdfaddc | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| organic_b76b73a65ec941588a232e64b311323a | beside the gate | closed share 0.001362 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | beside the gate | closed share 0.091809 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| organic_fa01dd548d3e4164bce483005d5c1f49 | beside the gate | closed share 0.270581 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| thin_04692fcaa26d429ebedc2b647dc19507 | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| thin_15d9b4775e264e0a8c88eae320d3c60b | beside the gate | closed share 0.006255 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| thin_30a91150d5924ba9bc3789330e6ba9a9 | beside the gate | closed share 0.007754 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| thin_3f5b5430e2ff490885dc36133ca4dd18 | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| thin_5ee9cee1757041be80ee370e4ae264a3 | beside the gate | closed share 0.001601 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| thin_75243354e58948d2869ced9f019a600a | beside the gate | closed share 0.000000 is below min_closed_share 0.5; no labels, no network, reported beside the gate |
| thin_a37b8b1b0b5a4ca8a84221364055f2bd | beside the gate | closed share 0.028278 is below min_closed_share 0.5; no labels, no network, reported beside the gate |

## Beside the gate (reported, not gated; cap_holdout far views)

| mesh | closed share | plain vs SAH | backface vs SAH | view_exact vs SAH | backface worst hole share |
|---|---:|---:|---:|---:|---:|
| ellipsoid_cluster | 0.000000 | 0.992639 | 0.992639 | 0.992639 | 0.000000 |
| suzane_lvl_1 | 0.000000 | 0.982993 | 0.982993 | 0.982993 | 0.000000 |
| bunny | 0.000000 | 0.992779 | 0.992779 | 0.992779 | 0.000000 |
| dragon_res4 | 0.000000 | 0.992696 | 0.992696 | 0.992696 | 0.000000 |
| dragon_res3 | 0.000000 | 0.994289 | 0.994289 | 0.994289 | 0.000000 |
| crytek_sponza | 0.109507 | 0.936089 | 0.925211 | 0.895382 | 0.001000 |
| architecture_20ec027e13e84d74b82949dfe0765736 | 0.476527 | 0.986332 | 0.989268 | 1.004081 | 0.000658 |
| architecture_5f76ae90feec49138db773d634f5a8d5 | 0.059397 | 0.980808 | 0.979719 | 0.979798 | 0.000000 |
| architecture_71beaae082a44ee1b86d38ae0bfcb71b | 0.060365 | 0.966227 | 0.963906 | 0.951110 | 0.006993 |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | 0.035723 | 0.984873 | 0.984688 | 0.983930 | 0.000000 |
| architecture_d541383370f147bfbbd4930152b15c14 | 0.007766 | 0.828161 | 0.825747 | 0.823813 | 0.001174 |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | 0.024075 | 0.102659 | 0.098363 | 0.097047 | 0.001145 |
| architecture_e593681fdc3240a6b30d3153aed9dfe0 | 0.000000 | 1.006850 | 1.006850 | 1.006850 | 0.000000 |
| clutter_17364d5099134979b6e54df14195d851 | 0.000000 | 0.896835 | 0.896835 | 0.896835 | 0.000000 |
| clutter_1e670d29ab9f4415862722edc3ddd83c | 0.000000 | 1.005935 | 1.005935 | 1.005935 | 0.000000 |
| clutter_a1bd2b1d94794464a8fe66763100fbda | 0.266888 | 0.989987 | 0.989333 | 0.988468 | 0.001653 |
| clutter_ad2698caa032486d80d4484f18f7141c | 0.483082 | 0.981511 | 0.958492 | 0.944264 | 0.001085 |
| clutter_ddc4513b011945ca996952bd1ff3204a | 0.323011 | 0.800803 | 0.768202 | 0.755609 | 0.002240 |
| clutter_efda3efcc76648238e71f33fa56fad1e | 0.068500 | 0.993914 | 0.992425 | 0.991905 | 0.000699 |
| clutter_f5b1e692c073474482962cb4d0b3420f | 0.013103 | 1.119064 | 1.119143 | 1.118423 | 0.000000 |
| clutter_fa4a3b8dc76a45c2a4688ef6a8e23345 | 0.000000 | 0.996081 | 0.996081 | 0.996081 | 0.000000 |
| interior_0e8bae18369349a69017bdc2d7c26c59 | 0.000000 | 0.980954 | 0.980954 | 0.980954 | 0.000000 |
| interior_229d686ed3c348808432d9093621eefd | 0.017436 | 0.985146 | 0.977084 | 0.964483 | 0.000000 |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | 0.236202 | 0.991353 | 0.986535 | 0.977343 | 0.000000 |
| interior_8e13a866ee184bed95bb5b59ddee62cd | 0.274408 | 0.980436 | 0.971849 | 0.960186 | 0.002320 |
| interior_f53c680e22044541b7ddcb5f712de4d0 | 0.016260 | 0.991737 | 0.991682 | 0.989584 | 0.000000 |
| lowpoly_3de893a0f1504fb2b43c8d8ece0f060e | 0.438407 | 1.004691 | 0.991379 | 0.981164 | 0.003195 |
| lowpoly_671a58125ac94b628079c62c9149fd66 | 0.370757 | 0.999419 | 0.997773 | 0.990557 | 0.004016 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | 0.000000 | 0.985118 | 0.985118 | 0.985118 | 0.000000 |
| lowpoly_d5f66e424c1d42f2883037e2bc87b0cc | 0.454472 | 0.984545 | 0.978971 | 0.972815 | 0.003125 |
| organic_7883f3408919459f9ad03647105bc292 | 0.035480 | 0.989618 | 0.989695 | 0.989662 | 0.000000 |
| organic_7a4b19a56ba04d9eb8687c645bdfaddc | 0.000000 | 0.984646 | 0.984646 | 0.984646 | 0.000000 |
| organic_b76b73a65ec941588a232e64b311323a | 0.001362 | 0.991922 | 0.991883 | 0.991859 | 0.000000 |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | 0.091809 | 0.982210 | 0.981384 | 0.981297 | 0.000000 |
| organic_fa01dd548d3e4164bce483005d5c1f49 | 0.270581 | 0.985170 | 0.981649 | 0.976451 | 0.000000 |
| thin_04692fcaa26d429ebedc2b647dc19507 | 0.000000 | 0.998986 | 0.998986 | 0.998986 | 0.000000 |
| thin_15d9b4775e264e0a8c88eae320d3c60b | 0.006255 | 0.983824 | 0.983716 | 0.983653 | 0.000898 |
| thin_30a91150d5924ba9bc3789330e6ba9a9 | 0.007754 | 0.972504 | 0.971861 | 0.971580 | 0.014455 |
| thin_3f5b5430e2ff490885dc36133ca4dd18 | 0.000000 | 0.993886 | 0.993886 | 0.993886 | 0.000000 |
| thin_5ee9cee1757041be80ee370e4ae264a3 | 0.001601 | 0.994167 | 0.994150 | 0.994126 | 0.000000 |
| thin_75243354e58948d2869ced9f019a600a | 0.000000 | 0.986304 | 0.986304 | 0.986304 | 0.000000 |
| thin_a37b8b1b0b5a4ca8a84221364055f2bd | 0.028278 | 0.979626 | 0.940586 | 0.939864 | 0.001274 |

## Reported arms per mesh (not gated; cap_holdout)

| mesh | plain vs SAH | backface vs SAH | view_exact vs SAH | measured vs SAH | lookup vs SAH | margin vs SAH | measured vs plain | constant plane vs SAH | static root vs bvh-index | net vs SAH per seed | closed triangle share |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| high_depth_complexity | 1.010230 | 0.966287 | 0.915847 | 0.921801 | 0.922730 | 0.934538 | 0.912467 | 1.021069 | 1.010729 | 1337: 0.874787; 2024: 0.872997; 7: 0.874787 | 1.000000 |
| elongated_diagonal | 0.996372 | 0.958513 | 0.936885 | 0.946915 | 0.942081 | 0.948330 | 0.950363 | 1.000000 | 1.003129 | 1337: 0.942636; 2024: 0.942529; 7: 0.945735 | 1.000000 |
| curved_torus | 0.984009 | 0.942400 | 0.895125 | 0.907234 | 0.894117 | 0.920770 | 0.921977 | 0.999960 | 0.999960 | 1337: 0.930443; 2024: 0.925389; 7: 0.929607 | 1.000000 |
| architecture_31ef4e67a388429398846816a0556d7e | 1.000566 | 0.997053 | 0.992081 | 0.993623 | 0.993534 | 0.995972 | 0.993061 | 1.000000 | 1.000062 | 1337: 0.995202; 2024: 0.995208; 7: 0.995373 | 1.000000 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | 0.972769 | 0.917670 | 0.890579 | 0.889059 | 0.891012 | 0.904834 | 0.913947 | 0.990828 | 0.991489 | 1337: 0.894992; 2024: 0.893240; 7: 0.891516 | 0.818586 |
| architecture_845816d6493147fab7a884d74c22c69b | 1.015295 | 0.987291 | 0.961060 | 0.954565 | 0.955032 | 0.970126 | 0.940185 | 0.965890 | 0.936558 | 1337: 0.957190; 2024: 0.958083; 7: 0.960685 | 0.767802 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 0.943827 | 0.923155 | 0.910081 | 0.886378 | 0.885133 | 0.918445 | 0.939133 | 0.988867 | 0.991922 | 1337: 0.886432; 2024: 0.885298; 7: 0.888806 | 0.914546 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | 0.997388 | 0.990350 | 0.975752 | 0.971384 | 0.973273 | 0.981137 | 0.973928 | 0.980498 | 0.979826 | 1337: 0.986017; 2024: 0.985355; 7: 0.985235 | 0.677169 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 0.991714 | 0.981789 | 0.964520 | 0.965761 | 0.962562 | 0.974768 | 0.973830 | 0.990548 | 0.991172 | 1337: 0.962723; 2024: 0.960783; 7: 0.963774 | 0.583777 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | 0.685029 | 0.674202 | 0.660292 | 0.649475 | 0.658761 | 0.667798 | 0.948099 | 0.692435 | 0.981670 | 1337: 0.645670; 2024: 0.645829; 7: 0.643632 | 0.742420 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | 0.998853 | 0.957743 | 0.917532 | 0.893755 | 0.907524 | 0.907224 | 0.894781 | 0.998432 | 1.001391 | 1337: 0.925747; 2024: 0.925376; 7: 0.926407 | 0.770523 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 0.983633 | 0.957233 | 0.932295 | 0.937810 | 0.935610 | 0.949725 | 0.953414 | 1.000526 | 1.000221 | 1337: 0.934286; 2024: 0.936313; 7: 0.934011 | 0.922550 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 0.977438 | 0.965850 | 0.959888 | 0.918326 | 0.916324 | 0.957357 | 0.939523 | 0.937899 | 1.000000 | 1337: 0.933236; 2024: 0.930667; 7: 0.935926 | 0.561708 |
| interior_660b7c0022424891b548547bdd530ac9 | 0.862978 | 0.837080 | 0.816061 | 0.831665 | 0.834107 | 0.832539 | 0.963716 | 1.000000 | 0.999777 | 1337: 0.874506; 2024: 0.878192; 7: 0.883420 | 0.948373 |
| interior_8160094ef724462d80ad46660461f5d1 | 0.958769 | 0.957536 | 0.927146 | 0.948031 | 0.959787 | 0.939023 | 0.988800 | 0.911278 | 0.956292 | 1337: 0.977809; 2024: 0.971796; 7: 0.971560 | 0.896410 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | 0.999534 | 0.960550 | 0.951328 | 0.949256 | 0.951973 | 0.955702 | 0.949699 | 1.031984 | 1.009780 | 1337: 0.951577; 2024: 0.952395; 7: 0.950493 | 0.590253 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | 0.989398 | 0.969524 | 0.959142 | 0.959828 | 0.961754 | 0.962902 | 0.970114 | 0.989270 | 0.994454 | 1337: 0.964032; 2024: 0.963052; 7: 0.963554 | 0.596476 |
| interior_e6113364a9ce4495876a15af3e021606 | 0.995054 | 0.966129 | 0.935734 | 0.932509 | 0.925547 | 0.942847 | 0.937144 | 0.982781 | 0.977909 | 1337: 0.941872; 2024: 0.943058; 7: 0.942735 | 0.966859 |
| interior_f910a53a1f674b089d01d3b382efc6dc | 1.049015 | 1.039933 | 1.019179 | 1.010550 | 1.002236 | 1.023253 | 0.963332 | 0.979564 | 0.981484 | 1337: 1.017428; 2024: 1.017391; 7: 1.009964 | 0.575541 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.994879 | 0.987139 | 0.971250 | 0.973532 | 0.974004 | 0.980411 | 0.978543 | 0.996659 | 0.998940 | 1337: 0.980224; 2024: 0.980129; 7: 0.980110 | 0.944206 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 1.068736 | 1.058668 | 1.027403 | 1.010377 | 0.994581 | 1.012484 | 0.945394 | 1.000000 | 0.935883 | 1337: 0.995185; 2024: 0.995038; 7: 0.995074 | 0.790123 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | 0.998699 | 0.964106 | 0.935465 | 0.929025 | 0.922147 | 0.955040 | 0.930235 | 1.000000 | 1.000000 | 1337: 0.942484; 2024: 0.940818; 7: 0.935221 | 1.000000 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | 0.985840 | 0.968165 | 0.941392 | 0.944273 | 0.948758 | 0.952306 | 0.957836 | 0.998226 | 0.998838 | 1337: 0.947182; 2024: 0.951274; 7: 0.949770 | 0.672111 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | 0.995821 | 0.982666 | 0.945282 | 0.959717 | 0.956259 | 0.970983 | 0.963745 | 1.000000 | 1.000000 | 1337: 0.967510; 2024: 0.966379; 7: 0.967565 | 1.000000 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.994122 | 0.977097 | 0.952765 | 0.961363 | 0.956552 | 0.970873 | 0.967047 | 0.990131 | 0.993037 | 1337: 0.966794; 2024: 0.967154; 7: 0.967364 | 1.000000 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 0.992442 | 0.988216 | 0.982096 | 0.949907 | 0.942288 | 0.988216 | 0.957141 | 0.998348 | 1.000000 | 1337: 0.988216; 2024: 0.988216; 7: 0.988216 | 0.500000 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | 0.939849 | 0.911287 | 0.868205 | 0.885446 | 0.886963 | 0.894111 | 0.942115 | 1.031346 | 0.997931 | 1337: 0.886410; 2024: 0.888742; 7: 0.885523 | 1.000000 |
| organic_1cbaa543782c4a23ba09c5535653065d | 0.993360 | 0.977893 | 0.960400 | 0.964899 | 0.963946 | 0.972896 | 0.971349 | 0.993136 | 0.995097 | 1337: 0.968825; 2024: 0.967936; 7: 0.967607 | 0.546927 |
| organic_296e93b26e944102abf8f547a6fd68e3 | 0.987380 | 0.979280 | 0.945346 | 0.942458 | 0.930594 | 0.966818 | 0.954504 | 1.003041 | 0.996731 | 1337: 0.955736; 2024: 0.956260; 7: 0.955601 | 1.000000 |
| organic_5b4bf0763aee4e0485003526193bd5fb | 0.995032 | 0.987486 | 0.957335 | 0.966428 | 0.965102 | 0.975312 | 0.971253 | 1.005709 | 1.003163 | 1337: 0.974601; 2024: 0.974884; 7: 0.973523 | 1.000000 |
| organic_6fb9ded6d2694346abd221051987707f | 0.977628 | 0.976235 | 0.971737 | 0.943672 | 0.937235 | 0.976235 | 0.965267 | 0.981427 | 0.999054 | 1337: 0.976235; 2024: 0.976235; 7: 0.976235 | 0.500000 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 0.992065 | 0.985550 | 0.965783 | 0.964816 | 0.950276 | 0.982096 | 0.972532 | 1.000067 | 0.998143 | 1337: 0.978133; 2024: 0.977530; 7: 0.977972 | 1.000000 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | 0.958769 | 0.915272 | 0.880187 | 0.880471 | 0.879521 | 0.903483 | 0.918334 | 0.990417 | 1.000000 | 1337: 0.892703; 2024: 0.891867; 7: 0.887885 | 0.975860 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 0.990403 | 0.972414 | 0.932872 | 0.940682 | 0.939176 | 0.958736 | 0.949798 | 1.007005 | 1.010560 | 1337: 0.953755; 2024: 0.953692; 7: 0.951352 | 1.000000 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 0.992481 | 0.980654 | 0.951825 | 0.964476 | 0.959934 | 0.977767 | 0.971783 | 0.996398 | 0.997824 | 1337: 0.972332; 2024: 0.972805; 7: 0.973908 | 1.000000 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 0.986083 | 0.976891 | 0.948001 | 0.950881 | 0.939225 | 0.962915 | 0.964301 | 0.997164 | 0.998594 | 1337: 0.960263; 2024: 0.961408; 7: 0.962277 | 0.618557 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 0.993950 | 0.988217 | 0.954172 | 0.959702 | 0.949584 | 0.976838 | 0.965543 | 1.000000 | 0.999651 | 1337: 0.971469; 2024: 0.967357; 7: 0.968643 | 1.000000 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | 1.008777 | 0.947962 | 0.891378 | 0.893419 | 0.899394 | 0.925825 | 0.885645 | 0.988299 | 0.995678 | 1337: 0.913710; 2024: 0.909872; 7: 0.913466 | 1.000000 |
| thin_de99909c8ede482dbd0e081936c97247 | 0.991394 | 0.977033 | 0.945964 | 0.951511 | 0.955664 | 0.968180 | 0.959771 | 0.975757 | 0.977526 | 1337: 0.961595; 2024: 0.960141; 7: 0.960629 | 0.912000 |

## Precheck and parity (training views)

| mesh | measured vs plain | plain vs panel bvh-index (abs error) | default SAH vs sahCost (abs error) |
|---|---:|---:|---:|
| high_depth_complexity | 0.947086 | 0.000e+00 | 5.147e-09 |
| elongated_diagonal | 0.966635 | 0.000e+00 | 3.831e-10 |
| curved_torus | 0.956070 | 0.000e+00 | 4.793e-09 |
| architecture_31ef4e67a388429398846816a0556d7e | 0.990687 | 0.000e+00 | 0.000e+00 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | 0.945903 | 0.000e+00 | 0.000e+00 |
| architecture_845816d6493147fab7a884d74c22c69b | 0.933935 | 0.000e+00 | 0.000e+00 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 0.929354 | 0.000e+00 | 0.000e+00 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | 0.969049 | 0.000e+00 | 0.000e+00 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 0.971838 | 0.000e+00 | 0.000e+00 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | 0.944861 | 0.000e+00 | 0.000e+00 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | 0.961794 | 0.000e+00 | 0.000e+00 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 0.969981 | 0.000e+00 | 0.000e+00 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 0.962266 | 0.000e+00 | 0.000e+00 |
| interior_660b7c0022424891b548547bdd530ac9 | 0.986144 | 0.000e+00 | 0.000e+00 |
| interior_8160094ef724462d80ad46660461f5d1 | 0.968757 | 0.000e+00 | 0.000e+00 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | 0.921793 | 0.000e+00 | 0.000e+00 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | 0.982925 | 0.000e+00 | 0.000e+00 |
| interior_e6113364a9ce4495876a15af3e021606 | 0.929327 | 0.000e+00 | 0.000e+00 |
| interior_f910a53a1f674b089d01d3b382efc6dc | 0.969664 | 0.000e+00 | 0.000e+00 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.980778 | 0.000e+00 | 0.000e+00 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 0.946646 | 0.000e+00 | 0.000e+00 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | 0.955679 | 0.000e+00 | 0.000e+00 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | 0.962800 | 0.000e+00 | 0.000e+00 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | 0.962594 | 0.000e+00 | 0.000e+00 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.962546 | 0.000e+00 | 0.000e+00 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 0.945105 | 0.000e+00 | 0.000e+00 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | 0.953614 | 0.000e+00 | 0.000e+00 |
| organic_1cbaa543782c4a23ba09c5535653065d | 0.977050 | 0.000e+00 | 0.000e+00 |
| organic_296e93b26e944102abf8f547a6fd68e3 | 0.965606 | 0.000e+00 | 0.000e+00 |
| organic_5b4bf0763aee4e0485003526193bd5fb | 0.969958 | 0.000e+00 | 0.000e+00 |
| organic_6fb9ded6d2694346abd221051987707f | 0.953571 | 0.000e+00 | 0.000e+00 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 0.982156 | 0.000e+00 | 0.000e+00 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | 0.949660 | 0.000e+00 | 0.000e+00 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 0.961295 | 0.000e+00 | 0.000e+00 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 0.975792 | 0.000e+00 | 0.000e+00 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 0.977078 | 0.000e+00 | 0.000e+00 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 0.973620 | 0.000e+00 | 0.000e+00 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | 0.912684 | 0.000e+00 | 0.000e+00 |
| thin_de99909c8ede482dbd0e081936c97247 | 0.969541 | 0.000e+00 | 0.000e+00 |

## Calibration ring per seed (reported, not gated)

| mesh | seed | ring AUC | removed fraction | best step | steps run | calibration failed |
|---|---:|---:|---:|---:|---:|---|
| high_depth_complexity | 1337 | 1.000000 | 0.333333 | 500 | 1000 | no |
| high_depth_complexity | 2024 | 1.000000 | 0.333333 | 200 | 700 | no |
| high_depth_complexity | 7 | 1.000000 | 0.333333 | 200 | 700 | no |
| elongated_diagonal | 1337 | 0.992857 | 0.296296 | 600 | 1100 | no |
| elongated_diagonal | 2024 | 0.992857 | 0.296296 | 600 | 1100 | no |
| elongated_diagonal | 7 | 0.992857 | 0.277778 | 1300 | 1800 | no |
| curved_torus | 1337 | 0.998841 | 0.319444 | 200 | 700 | no |
| curved_torus | 2024 | 0.999006 | 0.347222 | 100 | 600 | no |
| curved_torus | 7 | 0.998841 | 0.324074 | 100 | 600 | no |
| architecture_31ef4e67a388429398846816a0556d7e | 1337 | 0.975819 | 0.412698 | 600 | 1100 | no |
| architecture_31ef4e67a388429398846816a0556d7e | 2024 | 0.966869 | 0.412698 | 400 | 900 | no |
| architecture_31ef4e67a388429398846816a0556d7e | 7 | 0.952580 | 0.419048 | 200 | 700 | no |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | 1337 | 0.987226 | 0.397260 | 300 | 800 | no |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | 2024 | 0.985064 | 0.414003 | 200 | 700 | no |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | 7 | 0.988216 | 0.404871 | 600 | 1100 | no |
| architecture_845816d6493147fab7a884d74c22c69b | 1337 | 0.922624 | 0.805213 | 700 | 1200 | no |
| architecture_845816d6493147fab7a884d74c22c69b | 2024 | 0.918722 | 0.796982 | 500 | 1000 | no |
| architecture_845816d6493147fab7a884d74c22c69b | 7 | 0.917696 | 0.806584 | 400 | 900 | no |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 1337 | 0.928624 | 0.665490 | 1100 | 1600 | no |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 2024 | 0.932472 | 0.664548 | 2100 | 2600 | no |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 7 | 0.934199 | 0.648070 | 1700 | 2200 | no |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | 1337 | 0.861191 | 0.855670 | 300 | 800 | no |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | 2024 | 0.879132 | 0.870561 | 300 | 800 | no |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | 7 | 0.862596 | 0.861397 | 300 | 800 | no |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 1337 | 0.984489 | 0.481481 | 100 | 600 | no |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 2024 | 0.986221 | 0.498575 | 100 | 600 | no |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 7 | 0.985545 | 0.470085 | 100 | 600 | no |
| clutter_6a7665623afa428a9cbed7e9187cb86d | 1337 | 0.982468 | 0.985310 | 300 | 800 | no |
| clutter_6a7665623afa428a9cbed7e9187cb86d | 2024 | 0.989721 | 0.984998 | 800 | 1300 | no |
| clutter_6a7665623afa428a9cbed7e9187cb86d | 7 | 0.992580 | 0.985310 | 1000 | 1500 | no |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | 1337 | 0.935825 | 0.797949 | 2400 | 2900 | no |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | 2024 | 0.933746 | 0.797160 | 1500 | 2000 | no |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | 7 | 0.934100 | 0.807753 | 2700 | 3000 | no |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 1337 | 0.988570 | 0.304527 | 800 | 1300 | no |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 2024 | 0.989017 | 0.301783 | 600 | 1100 | no |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 7 | 0.987742 | 0.308642 | 1200 | 1700 | no |
| interior_64566aa3646e4b5e87ec45e7e2775def | 1337 | 0.891086 | 0.816126 | 200 | 700 | no |
| interior_64566aa3646e4b5e87ec45e7e2775def | 2024 | 0.882521 | 0.831858 | 200 | 700 | no |
| interior_64566aa3646e4b5e87ec45e7e2775def | 7 | 0.892923 | 0.823992 | 200 | 700 | no |
| interior_660b7c0022424891b548547bdd530ac9 | 1337 | 0.935571 | 0.872812 | 1300 | 1800 | no |
| interior_660b7c0022424891b548547bdd530ac9 | 2024 | 0.929098 | 0.877099 | 900 | 1400 | no |
| interior_660b7c0022424891b548547bdd530ac9 | 7 | 0.935267 | 0.891122 | 2200 | 2700 | no |
| interior_8160094ef724462d80ad46660461f5d1 | 1337 | 0.949238 | 0.526636 | 1200 | 1700 | no |
| interior_8160094ef724462d80ad46660461f5d1 | 2024 | 0.945640 | 0.529072 | 800 | 1300 | no |
| interior_8160094ef724462d80ad46660461f5d1 | 7 | 0.946414 | 0.520548 | 700 | 1200 | no |
| interior_c2651a434cff49e0a2e41a3828d38a89 | 1337 | 0.951491 | 0.515900 | 1200 | 1700 | no |
| interior_c2651a434cff49e0a2e41a3828d38a89 | 2024 | 0.950301 | 0.514029 | 1700 | 2200 | no |
| interior_c2651a434cff49e0a2e41a3828d38a89 | 7 | 0.946140 | 0.508418 | 1300 | 1800 | no |
| interior_c58a848ec15f4179a6258bac5a922ed1 | 1337 | 0.976585 | 0.457126 | 1800 | 2300 | no |
| interior_c58a848ec15f4179a6258bac5a922ed1 | 2024 | 0.980754 | 0.448671 | 300 | 800 | no |
| interior_c58a848ec15f4179a6258bac5a922ed1 | 7 | 0.977849 | 0.455314 | 3000 | 3000 | no |
| interior_e6113364a9ce4495876a15af3e021606 | 1337 | 0.955695 | 0.445478 | 500 | 1000 | no |
| interior_e6113364a9ce4495876a15af3e021606 | 2024 | 0.958530 | 0.452196 | 800 | 1300 | no |
| interior_e6113364a9ce4495876a15af3e021606 | 7 | 0.957055 | 0.445995 | 800 | 1300 | no |
| interior_f910a53a1f674b089d01d3b382efc6dc | 1337 | 0.932614 | 0.755596 | 1900 | 2400 | no |
| interior_f910a53a1f674b089d01d3b382efc6dc | 2024 | 0.935858 | 0.760192 | 2400 | 2900 | no |
| interior_f910a53a1f674b089d01d3b382efc6dc | 7 | 0.930079 | 0.769584 | 1700 | 2200 | no |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 1337 | 0.992680 | 0.365079 | 300 | 800 | no |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 2024 | 0.992680 | 0.368254 | 300 | 800 | no |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 7 | 0.992092 | 0.365079 | 300 | 800 | no |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 1337 | 0.875321 | 0.929293 | 100 | 600 | no |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 2024 | 0.921261 | 0.939394 | 500 | 1000 | no |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 7 | 0.914637 | 0.939394 | 100 | 600 | no |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | 1337 | 0.990938 | 0.434783 | 200 | 700 | no |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | 2024 | 0.989030 | 0.425121 | 300 | 800 | no |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | 7 | 0.990620 | 0.449275 | 500 | 1000 | no |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | 1337 | 0.988338 | 0.439153 | 1700 | 2200 | no |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | 2024 | 0.990114 | 0.444444 | 600 | 1100 | no |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | 7 | 0.989058 | 0.444444 | 900 | 1400 | no |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | 1337 | 0.962670 | 0.486111 | 100 | 600 | no |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | 2024 | 0.967841 | 0.490741 | 100 | 600 | no |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | 7 | 0.968811 | 0.481481 | 100 | 600 | no |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 1337 | 0.995333 | 0.355556 | 200 | 700 | no |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 2024 | 0.995111 | 0.350000 | 200 | 700 | no |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 7 | 0.994000 | 0.350000 | 200 | 700 | no |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 1337 | 0.895455 | 0.000000 | 800 | 1300 | yes |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 2024 | 0.827273 | 0.000000 | 800 | 1300 | yes |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 7 | 0.882231 | 0.000000 | 700 | 1200 | yes |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | 1337 | 0.963404 | 0.444444 | 100 | 600 | no |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | 2024 | 0.967098 | 0.444444 | 100 | 600 | no |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | 7 | 0.966594 | 0.454545 | 100 | 600 | no |
| organic_1cbaa543782c4a23ba09c5535653065d | 1337 | 0.863681 | 0.291080 | 2000 | 2500 | no |
| organic_1cbaa543782c4a23ba09c5535653065d | 2024 | 0.864719 | 0.306953 | 2800 | 3000 | no |
| organic_1cbaa543782c4a23ba09c5535653065d | 7 | 0.850061 | 0.304494 | 1300 | 1800 | no |
| organic_296e93b26e944102abf8f547a6fd68e3 | 1337 | 0.977508 | 0.405206 | 2900 | 3000 | no |
| organic_296e93b26e944102abf8f547a6fd68e3 | 2024 | 0.976489 | 0.396368 | 3000 | 3000 | no |
| organic_296e93b26e944102abf8f547a6fd68e3 | 7 | 0.976047 | 0.398407 | 3000 | 3000 | no |
| organic_5b4bf0763aee4e0485003526193bd5fb | 1337 | 0.988085 | 0.415362 | 800 | 1300 | no |
| organic_5b4bf0763aee4e0485003526193bd5fb | 2024 | 0.988198 | 0.411633 | 500 | 1000 | no |
| organic_5b4bf0763aee4e0485003526193bd5fb | 7 | 0.988433 | 0.418345 | 1700 | 2200 | no |
| organic_6fb9ded6d2694346abd221051987707f | 1337 | 0.808449 | 0.000000 | 400 | 900 | yes |
| organic_6fb9ded6d2694346abd221051987707f | 2024 | 0.803128 | 0.000000 | 200 | 700 | yes |
| organic_6fb9ded6d2694346abd221051987707f | 7 | 0.806957 | 0.000000 | 200 | 700 | yes |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 1337 | 0.977322 | 0.287320 | 1600 | 2100 | no |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 2024 | 0.977138 | 0.292833 | 500 | 1000 | no |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 7 | 0.977348 | 0.289582 | 800 | 1300 | no |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | 1337 | 0.959586 | 0.533392 | 1700 | 2200 | no |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | 2024 | 0.958082 | 0.541371 | 1500 | 2000 | no |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | 7 | 0.962222 | 0.544474 | 2900 | 3000 | no |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 1337 | 0.957910 | 0.382888 | 1000 | 1500 | no |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 2024 | 0.959335 | 0.380766 | 1400 | 1900 | no |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 7 | 0.957781 | 0.383950 | 800 | 1300 | no |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 1337 | 0.986311 | 0.345481 | 2200 | 2700 | no |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 2024 | 0.986216 | 0.348073 | 800 | 1300 | no |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 7 | 0.985971 | 0.344509 | 800 | 1300 | no |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 1337 | 0.985384 | 0.478873 | 500 | 1000 | no |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 2024 | 0.986212 | 0.475743 | 1200 | 1700 | no |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 7 | 0.986049 | 0.475743 | 700 | 1200 | no |
| thin_84d49dc0a9214b17ad48eda985f80dea | 1337 | 0.993205 | 0.401054 | 700 | 1200 | no |
| thin_84d49dc0a9214b17ad48eda985f80dea | 2024 | 0.993239 | 0.404406 | 1200 | 1700 | no |
| thin_84d49dc0a9214b17ad48eda985f80dea | 7 | 0.993137 | 0.401149 | 1000 | 1500 | no |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | 1337 | 0.985698 | 0.407905 | 300 | 800 | no |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | 2024 | 0.986277 | 0.412379 | 700 | 1200 | no |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | 7 | 0.985460 | 0.387770 | 200 | 700 | no |
| thin_de99909c8ede482dbd0e081936c97247 | 1337 | 0.968182 | 0.509972 | 100 | 600 | no |
| thin_de99909c8ede482dbd0e081936c97247 | 2024 | 0.981292 | 0.544160 | 600 | 1100 | no |
| thin_de99909c8ede482dbd0e081936c97247 | 7 | 0.976938 | 0.541311 | 500 | 1000 | no |

## Views left out and rank among the panel (reported, not gated)

| mesh | seed | views left out (no hit ray) | rank among panel |
|---|---:|---:|---:|
| high_depth_complexity | 1337 | 0 | 1 |
| high_depth_complexity | 2024 | 0 | 1 |
| high_depth_complexity | 7 | 0 | 1 |
| elongated_diagonal | 1337 | 0 | 1 |
| elongated_diagonal | 2024 | 0 | 1 |
| elongated_diagonal | 7 | 0 | 1 |
| curved_torus | 1337 | 0 | 1 |
| curved_torus | 2024 | 0 | 1 |
| curved_torus | 7 | 0 | 1 |
| architecture_31ef4e67a388429398846816a0556d7e | 1337 | 0 | 1 |
| architecture_31ef4e67a388429398846816a0556d7e | 2024 | 0 | 1 |
| architecture_31ef4e67a388429398846816a0556d7e | 7 | 0 | 1 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | 1337 | 0 | 1 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | 2024 | 0 | 1 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | 7 | 0 | 1 |
| architecture_845816d6493147fab7a884d74c22c69b | 1337 | 0 | 1 |
| architecture_845816d6493147fab7a884d74c22c69b | 2024 | 0 | 1 |
| architecture_845816d6493147fab7a884d74c22c69b | 7 | 0 | 1 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 1337 | 0 | 1 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 2024 | 0 | 1 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 7 | 0 | 1 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | 1337 | 0 | 1 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | 2024 | 0 | 1 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | 7 | 0 | 1 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 1337 | 0 | 1 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 2024 | 0 | 1 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 7 | 0 | 1 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | 1337 | 0 | 1 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | 2024 | 0 | 1 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | 7 | 0 | 1 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | 1337 | 0 | 1 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | 2024 | 0 | 1 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | 7 | 0 | 1 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 1337 | 0 | 1 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 2024 | 0 | 1 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 7 | 0 | 1 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 1337 | 0 | 1 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 2024 | 0 | 1 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 7 | 0 | 1 |
| interior_660b7c0022424891b548547bdd530ac9 | 1337 | 0 | 2 |
| interior_660b7c0022424891b548547bdd530ac9 | 2024 | 0 | 2 |
| interior_660b7c0022424891b548547bdd530ac9 | 7 | 0 | 2 |
| interior_8160094ef724462d80ad46660461f5d1 | 1337 | 0 | 2 |
| interior_8160094ef724462d80ad46660461f5d1 | 2024 | 0 | 2 |
| interior_8160094ef724462d80ad46660461f5d1 | 7 | 0 | 2 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | 1337 | 0 | 1 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | 2024 | 0 | 1 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | 7 | 0 | 1 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | 1337 | 0 | 1 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | 2024 | 0 | 1 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | 7 | 0 | 1 |
| interior_e6113364a9ce4495876a15af3e021606 | 1337 | 0 | 1 |
| interior_e6113364a9ce4495876a15af3e021606 | 2024 | 0 | 1 |
| interior_e6113364a9ce4495876a15af3e021606 | 7 | 0 | 1 |
| interior_f910a53a1f674b089d01d3b382efc6dc | 1337 | 0 | 2 |
| interior_f910a53a1f674b089d01d3b382efc6dc | 2024 | 0 | 2 |
| interior_f910a53a1f674b089d01d3b382efc6dc | 7 | 0 | 2 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 1337 | 0 | 1 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 2024 | 0 | 1 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 7 | 0 | 1 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 1337 | 0 | 1 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 2024 | 0 | 1 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 7 | 0 | 1 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | 1337 | 0 | 1 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | 2024 | 0 | 1 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | 7 | 0 | 1 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | 1337 | 0 | 1 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | 2024 | 0 | 1 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | 7 | 0 | 1 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | 1337 | 0 | 1 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | 2024 | 0 | 1 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | 7 | 0 | 1 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 1337 | 0 | 1 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 2024 | 0 | 1 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 7 | 0 | 1 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 1337 | 0 | 1 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 2024 | 0 | 1 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 7 | 0 | 1 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | 1337 | 0 | 1 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | 2024 | 0 | 1 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | 7 | 0 | 1 |
| organic_1cbaa543782c4a23ba09c5535653065d | 1337 | 0 | 1 |
| organic_1cbaa543782c4a23ba09c5535653065d | 2024 | 0 | 1 |
| organic_1cbaa543782c4a23ba09c5535653065d | 7 | 0 | 1 |
| organic_296e93b26e944102abf8f547a6fd68e3 | 1337 | 0 | 1 |
| organic_296e93b26e944102abf8f547a6fd68e3 | 2024 | 0 | 1 |
| organic_296e93b26e944102abf8f547a6fd68e3 | 7 | 0 | 1 |
| organic_5b4bf0763aee4e0485003526193bd5fb | 1337 | 0 | 1 |
| organic_5b4bf0763aee4e0485003526193bd5fb | 2024 | 0 | 1 |
| organic_5b4bf0763aee4e0485003526193bd5fb | 7 | 0 | 1 |
| organic_6fb9ded6d2694346abd221051987707f | 1337 | 0 | 1 |
| organic_6fb9ded6d2694346abd221051987707f | 2024 | 0 | 1 |
| organic_6fb9ded6d2694346abd221051987707f | 7 | 0 | 1 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 1337 | 0 | 1 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 2024 | 0 | 1 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 7 | 0 | 1 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | 1337 | 0 | 1 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | 2024 | 0 | 1 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | 7 | 0 | 1 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 1337 | 0 | 1 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 2024 | 0 | 1 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 7 | 0 | 1 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 1337 | 0 | 1 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 2024 | 0 | 1 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 7 | 0 | 1 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 1337 | 0 | 1 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 2024 | 0 | 1 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 7 | 0 | 1 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 1337 | 0 | 1 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 2024 | 0 | 1 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 7 | 0 | 1 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | 1337 | 0 | 1 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | 2024 | 0 | 1 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | 7 | 0 | 1 |
| thin_de99909c8ede482dbd0e081936c97247 | 1337 | 0 | 1 |
| thin_de99909c8ede482dbd0e081936c97247 | 2024 | 0 | 1 |
| thin_de99909c8ede482dbd0e081936c97247 | 7 | 0 | 1 |

## Label stage (reported, not gated; wall-clock under the machine's load)

| mesh | label seconds | threads |
|---|---:|---:|
| high_depth_complexity | 0.400000 | 16 |
| elongated_diagonal | 0.300000 | 16 |
| curved_torus | 0.600000 | 16 |
| architecture_31ef4e67a388429398846816a0556d7e | 0.200000 | 16 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | 0.600000 | 16 |
| architecture_845816d6493147fab7a884d74c22c69b | 0.500000 | 16 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 0.700000 | 16 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | 0.300000 | 16 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 0.400000 | 16 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | 0.600000 | 16 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | 0.900000 | 16 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 0.700000 | 16 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 0.500000 | 16 |
| interior_660b7c0022424891b548547bdd530ac9 | 0.700000 | 16 |
| interior_8160094ef724462d80ad46660461f5d1 | 0.600000 | 16 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | 0.500000 | 16 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | 0.500000 | 16 |
| interior_e6113364a9ce4495876a15af3e021606 | 0.500000 | 16 |
| interior_f910a53a1f674b089d01d3b382efc6dc | 0.700000 | 16 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.400000 | 16 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 0.400000 | 16 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | 0.400000 | 16 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | 0.600000 | 16 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | 0.400000 | 16 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.400000 | 16 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 0.600000 | 16 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | 0.400000 | 16 |
| organic_1cbaa543782c4a23ba09c5535653065d | 0.600000 | 16 |
| organic_296e93b26e944102abf8f547a6fd68e3 | 1.500000 | 16 |
| organic_5b4bf0763aee4e0485003526193bd5fb | 0.500000 | 16 |
| organic_6fb9ded6d2694346abd221051987707f | 0.800000 | 16 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 0.800000 | 16 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | 1.000000 | 16 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 1.100000 | 16 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 0.600000 | 16 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 0.500000 | 16 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 0.700000 | 16 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | 0.500000 | 16 |
| thin_de99909c8ede482dbd0e081936c97247 | 0.300000 | 16 |

## Interleaved split, far held rows (reported, not gated)

| mesh | rows | net vs SAH per seed |
|---|---:|---|
| high_depth_complexity | 72 | 1337: 0.935522; 2024: 0.934413; 7: 0.935426 |
| elongated_diagonal | 72 | 1337: 0.962252; 2024: 0.962023; 7: 0.962987 |
| curved_torus | 72 | 1337: 0.953008; 2024: 0.951353; 7: 0.953201 |
| architecture_31ef4e67a388429398846816a0556d7e | 72 | 1337: 0.992356; 2024: 0.992221; 7: 0.992637 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | 72 | 1337: 0.933190; 2024: 0.930883; 7: 0.931022 |
| architecture_845816d6493147fab7a884d74c22c69b | 72 | 1337: 0.942674; 2024: 0.942895; 7: 0.940311 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 72 | 1337: 0.889943; 2024: 0.890693; 7: 0.892854 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | 72 | 1337: 0.976433; 2024: 0.975385; 7: 0.977064 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 72 | 1337: 0.971183; 2024: 0.970554; 7: 0.972421 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | 72 | 1337: 0.733320; 2024: 0.732200; 7: 0.731062 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | 72 | 1337: 0.948389; 2024: 0.948082; 7: 0.948666 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 72 | 1337: 0.951235; 2024: 0.952314; 7: 0.950017 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 72 | 1337: 0.944155; 2024: 0.942470; 7: 0.943901 |
| interior_660b7c0022424891b548547bdd530ac9 | 72 | 1337: 0.959206; 2024: 0.956606; 7: 0.963868 |
| interior_8160094ef724462d80ad46660461f5d1 | 72 | 1337: 0.961486; 2024: 0.958621; 7: 0.959781 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | 72 | 1337: 0.965565; 2024: 0.965275; 7: 0.965983 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | 72 | 1337: 0.971127; 2024: 0.971016; 7: 0.970538 |
| interior_e6113364a9ce4495876a15af3e021606 | 72 | 1337: 0.944879; 2024: 0.944043; 7: 0.945533 |
| interior_f910a53a1f674b089d01d3b382efc6dc | 72 | 1337: 1.021373; 2024: 1.022016; 7: 1.021722 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 72 | 1337: 0.978807; 2024: 0.978583; 7: 0.978594 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 72 | 1337: 0.993363; 2024: 0.993260; 7: 0.993290 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | 72 | 1337: 0.956818; 2024: 0.955630; 7: 0.952593 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | 72 | 1337: 0.949365; 2024: 0.948486; 7: 0.947946 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | 72 | 1337: 0.963647; 2024: 0.963787; 7: 0.964278 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 72 | 1337: 0.962162; 2024: 0.963211; 7: 0.963005 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 72 | 1337: 0.985239; 2024: 0.985239; 7: 0.985239 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | 72 | 1337: 0.908655; 2024: 0.909942; 7: 0.908001 |
| organic_1cbaa543782c4a23ba09c5535653065d | 72 | 1337: 0.975354; 2024: 0.974148; 7: 0.975601 |
| organic_296e93b26e944102abf8f547a6fd68e3 | 72 | 1337: 0.960853; 2024: 0.960599; 7: 0.961415 |
| organic_5b4bf0763aee4e0485003526193bd5fb | 72 | 1337: 0.966508; 2024: 0.966983; 7: 0.966003 |
| organic_6fb9ded6d2694346abd221051987707f | 72 | 1337: 0.976043; 2024: 0.976043; 7: 0.976043 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 72 | 1337: 0.981053; 2024: 0.980768; 7: 0.980585 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | 72 | 1337: 0.903448; 2024: 0.902533; 7: 0.900742 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 72 | 1337: 0.960037; 2024: 0.960508; 7: 0.960079 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 72 | 1337: 0.980003; 2024: 0.979710; 7: 0.980310 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 72 | 1337: 0.964332; 2024: 0.964430; 7: 0.965107 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 72 | 1337: 0.968792; 2024: 0.967298; 7: 0.968131 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | 72 | 1337: 0.929262; 2024: 0.928512; 7: 0.930186 |
| thin_de99909c8ede482dbd0e081936c97247 | 72 | 1337: 0.962840; 2024: 0.961110; 7: 0.961905 |

## Tree size and holes (reported, not gated; cap_holdout, far shells)

Frustum culling clips nothing at shells 2, 4 and 8, so these columns are tree sizes, not culling. The normal-cone row uses the exact eye (radius 0) and reports no hole share.

| mesh | arm | kept triangles / plain | nodes / plain | mean hole share | worst hole share | fallback views | mean triangles removed per entry | mean build seconds (concurrent, not a cost) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| high_depth_complexity | backface | 0.737558 | 0.486323 | 0.000005 | 0.000535 | 0 | 51.166667 | 0.000172 |
| high_depth_complexity | lookup | 0.501447 | 0.308279 | 0.003456 | 0.037257 | 0 | 79.770833 | 0.000097 |
| high_depth_complexity | margin | 0.587963 | 0.370976 | 0.000110 | 0.008091 | 0 | 72.666667 | 0.000101 |
| high_depth_complexity | measured | 0.521605 | 0.330913 | 0.009128 | 0.123961 | 0 | 79.812500 | 0.000090 |
| high_depth_complexity | net_seed1337 | 0.314815 | 0.190995 | 0.038153 | 0.141059 | 0 | 101.875000 | 0.000065 |
| high_depth_complexity | net_seed2024 | 0.296296 | 0.179375 | 0.043629 | 0.141059 | 0 | 104.458333 | 0.000077 |
| high_depth_complexity | net_seed7 | 0.314815 | 0.190995 | 0.038153 | 0.141059 | 0 | 103.208333 | 0.000073 |
| high_depth_complexity | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| high_depth_complexity | view_exact | 0.466049 | 0.285887 | 0.000005 | 0.000535 | 0 | n/a | n/a |
| high_depth_complexity | per-view normal cones (exact eye, radius 0) | 0.533951 | n/a | n/a | n/a | n/a | n/a | n/a |
| elongated_diagonal | backface | 0.723647 | 0.582130 | 0.000000 | 0.000000 | 0 | 63.187500 | 0.000227 |
| elongated_diagonal | lookup | 0.531766 | 0.458778 | 0.013803 | 0.233645 | 0 | 79.395833 | 0.000180 |
| elongated_diagonal | margin | 0.605698 | 0.507742 | 0.000031 | 0.003344 | 0 | 90.270833 | 0.000172 |
| elongated_diagonal | measured | 0.595655 | 0.501883 | 0.005194 | 0.030691 | 0 | 84.166667 | 0.000176 |
| elongated_diagonal | net_seed1337 | 0.560755 | 0.476983 | 0.008179 | 0.085294 | 0 | 88.312500 | 0.000171 |
| elongated_diagonal | net_seed2024 | 0.544801 | 0.466729 | 0.008966 | 0.085294 | 0 | 90.333333 | 0.000149 |
| elongated_diagonal | net_seed7 | 0.560755 | 0.476983 | 0.008247 | 0.085294 | 0 | 88.312500 | 0.000138 |
| elongated_diagonal | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| elongated_diagonal | view_exact | 0.491952 | 0.433982 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| elongated_diagonal | per-view normal cones (exact eye, radius 0) | 0.537749 | n/a | n/a | n/a | n/a | n/a | n/a |
| curved_torus | backface | 0.676553 | 0.688391 | 0.000009 | 0.000505 | 0 | 203.562500 | 0.000595 |
| curved_torus | lookup | 0.539858 | 0.552603 | 0.095613 | 0.255752 | 0 | 294.177083 | 0.000568 |
| curved_torus | margin | 0.572217 | 0.600354 | 0.005200 | 0.023155 | 0 | 293.979167 | 0.000502 |
| curved_torus | measured | 0.551276 | 0.565975 | 0.051832 | 0.175922 | 0 | 294.489583 | 0.000448 |
| curved_torus | net_seed1337 | 0.597234 | 0.620813 | 0.002153 | 0.009960 | 0 | 264.489583 | 0.000680 |
| curved_torus | net_seed2024 | 0.581079 | 0.604277 | 0.010614 | 0.040436 | 0 | 269.468750 | 0.000649 |
| curved_torus | net_seed7 | 0.593907 | 0.617270 | 0.002373 | 0.009960 | 0 | 263.177083 | 0.000711 |
| curved_torus | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| curved_torus | view_exact | 0.494117 | 0.510883 | 0.000013 | 0.000505 | 0 | n/a | n/a |
| curved_torus | per-view normal cones (exact eye, radius 0) | 0.677566 | n/a | n/a | n/a | n/a | n/a | n/a |
| architecture_31ef4e67a388429398846816a0556d7e | backface | 0.695001 | 0.722803 | 0.000000 | 0.000000 | 0 | 536.520833 | 0.002047 |
| architecture_31ef4e67a388429398846816a0556d7e | lookup | 0.504832 | 0.526969 | 0.047683 | 0.250000 | 0 | 981.291667 | 0.001191 |
| architecture_31ef4e67a388429398846816a0556d7e | margin | 0.655555 | 0.681054 | 0.001600 | 0.029703 | 0 | 655.197917 | 0.001755 |
| architecture_31ef4e67a388429398846816a0556d7e | measured | 0.541312 | 0.563865 | 0.041435 | 0.215385 | 0 | 978.770833 | 0.001149 |
| architecture_31ef4e67a388429398846816a0556d7e | net_seed1337 | 0.593934 | 0.624572 | 0.030625 | 0.125000 | 0 | 921.010417 | 0.002568 |
| architecture_31ef4e67a388429398846816a0556d7e | net_seed2024 | 0.604992 | 0.639981 | 0.020219 | 0.125000 | 0 | 911.135417 | 0.001324 |
| architecture_31ef4e67a388429398846816a0556d7e | net_seed7 | 0.607136 | 0.639572 | 0.020829 | 0.102941 | 0 | 909.385417 | 0.001534 |
| architecture_31ef4e67a388429398846816a0556d7e | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| architecture_31ef4e67a388429398846816a0556d7e | view_exact | 0.500000 | 0.494157 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| architecture_31ef4e67a388429398846816a0556d7e | per-view normal cones (exact eye, radius 0) | 0.689241 | n/a | n/a | n/a | n/a | n/a | n/a |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | backface | 0.719828 | 0.712229 | 0.000012 | 0.000688 | 0 | 1068.843750 | 0.005121 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | lookup | 0.526433 | 0.519355 | 0.077923 | 0.172564 | 0 | 2169.843750 | 0.004129 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | margin | 0.648633 | 0.639063 | 0.003509 | 0.012690 | 0 | 1486.562500 | 0.005359 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | measured | 0.539063 | 0.526355 | 0.045361 | 0.148372 | 0 | 2168.406250 | 0.005231 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | net_seed1337 | 0.552995 | 0.541815 | 0.018244 | 0.035179 | 0 | 1884.208333 | 0.004308 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | net_seed2024 | 0.549828 | 0.539023 | 0.023938 | 0.051646 | 0 | 1944.062500 | 0.004461 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | net_seed7 | 0.543403 | 0.531204 | 0.021701 | 0.047773 | 0 | 1944.750000 | 0.005424 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | view_exact | 0.581403 | 0.568830 | 0.000012 | 0.000688 | 0 | n/a | n/a |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | per-view normal cones (exact eye, radius 0) | 0.753547 | n/a | n/a | n/a | n/a | n/a | n/a |
| architecture_845816d6493147fab7a884d74c22c69b | backface | 0.789804 | 0.800514 | 0.000000 | 0.000000 | 0 | 2624.854167 | 0.016874 |
| architecture_845816d6493147fab7a884d74c22c69b | lookup | 0.335928 | 0.336476 | 0.014344 | 0.064658 | 0 | 8501.968750 | 0.005666 |
| architecture_845816d6493147fab7a884d74c22c69b | margin | 0.677978 | 0.686786 | 0.000698 | 0.027280 | 0 | 3766.552083 | 0.012058 |
| architecture_845816d6493147fab7a884d74c22c69b | measured | 0.395454 | 0.394414 | 0.021612 | 0.144784 | 0 | 8428.833333 | 0.006233 |
| architecture_845816d6493147fab7a884d74c22c69b | net_seed1337 | 0.339140 | 0.340896 | 0.010461 | 0.028237 | 0 | 8191.125000 | 0.009939 |
| architecture_845816d6493147fab7a884d74c22c69b | net_seed2024 | 0.340011 | 0.341516 | 0.011020 | 0.030606 | 0 | 8147.718750 | 0.005745 |
| architecture_845816d6493147fab7a884d74c22c69b | net_seed7 | 0.350623 | 0.352940 | 0.007993 | 0.021350 | 0 | 8133.135417 | 0.005907 |
| architecture_845816d6493147fab7a884d74c22c69b | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| architecture_845816d6493147fab7a884d74c22c69b | view_exact | 0.576164 | 0.582829 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| architecture_845816d6493147fab7a884d74c22c69b | per-view normal cones (exact eye, radius 0) | 0.857749 | n/a | n/a | n/a | n/a | n/a | n/a |
| architecture_870f1367c3bd4f5fb2256513cd40402f | backface | 0.777456 | 0.779271 | 0.000000 | 0.000000 | 0 | 7612.739583 | 0.044591 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | lookup | 0.285132 | 0.283532 | 0.037421 | 0.185496 | 0 | 23996.197917 | 0.012925 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | margin | 0.711313 | 0.711093 | 0.000345 | 0.004042 | 0 | 9942.270833 | 0.043699 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | measured | 0.343870 | 0.344063 | 0.025446 | 0.168854 | 0 | 23699.177083 | 0.011245 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | net_seed1337 | 0.311099 | 0.309148 | 0.007697 | 0.023071 | 0 | 21557.197917 | 0.025437 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | net_seed2024 | 0.311336 | 0.308096 | 0.005897 | 0.015748 | 0 | 21443.114583 | 0.014968 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | net_seed7 | 0.322472 | 0.320021 | 0.005639 | 0.021480 | 0 | 21252.291667 | 0.019758 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| architecture_870f1367c3bd4f5fb2256513cd40402f | view_exact | 0.551864 | 0.536360 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| architecture_870f1367c3bd4f5fb2256513cd40402f | per-view normal cones (exact eye, radius 0) | 0.805437 | n/a | n/a | n/a | n/a | n/a | n/a |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | backface | 0.872103 | 0.875377 | 0.000000 | 0.000000 | 0 | 1377.145833 | 0.008857 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | lookup | 0.378745 | 0.387221 | 0.013940 | 0.294964 | 0 | 4937.520833 | 0.004444 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | margin | 0.773164 | 0.776066 | 0.000121 | 0.005952 | 0 | 1915.697917 | 0.009659 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | measured | 0.470527 | 0.479701 | 0.023887 | 0.712329 | 0 | 4814.479167 | 0.003591 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | net_seed1337 | 0.401155 | 0.409243 | 0.004637 | 0.022989 | 0 | 4671.291667 | 0.004049 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | net_seed2024 | 0.390370 | 0.398274 | 0.005466 | 0.025000 | 0 | 4774.468750 | 0.004528 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | net_seed7 | 0.393772 | 0.401416 | 0.005251 | 0.022989 | 0 | 4753.625000 | 0.004249 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | view_exact | 0.658839 | 0.656351 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | per-view normal cones (exact eye, radius 0) | 0.861864 | n/a | n/a | n/a | n/a | n/a | n/a |
| clutter_1060361948a049489e30ecfd98d0fcb0 | backface | 0.865682 | 0.871129 | 0.000000 | 0.000000 | 0 | 461.437500 | 0.003434 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | lookup | 0.724817 | 0.732148 | 0.035152 | 0.114620 | 0 | 793.562500 | 0.003489 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | margin | 0.790137 | 0.796218 | 0.001554 | 0.017632 | 0 | 650.770833 | 0.002891 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | measured | 0.734483 | 0.741782 | 0.029843 | 0.130389 | 0 | 797.135417 | 0.002497 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | net_seed1337 | 0.706548 | 0.714593 | 0.035265 | 0.087719 | 0 | 781.083333 | 0.002995 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | net_seed2024 | 0.690831 | 0.697884 | 0.039882 | 0.098676 | 0 | 809.562500 | 0.002959 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | net_seed7 | 0.710559 | 0.717863 | 0.030206 | 0.098676 | 0 | 764.500000 | 0.004082 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| clutter_1060361948a049489e30ecfd98d0fcb0 | view_exact | 0.708001 | 0.714408 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| clutter_1060361948a049489e30ecfd98d0fcb0 | per-view normal cones (exact eye, radius 0) | 0.918307 | n/a | n/a | n/a | n/a | n/a | n/a |
| clutter_6a7665623afa428a9cbed7e9187cb86d | backface | 0.807395 | 0.810415 | 0.000000 | 0.000000 | 0 | 11591.510417 | 0.087229 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | lookup | 0.265192 | 0.270003 | 0.002905 | 0.010700 | 0 | 44616.072917 | 0.025844 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | margin | 0.698063 | 0.703062 | 0.000020 | 0.000750 | 0 | 18474.770833 | 0.077430 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | measured | 0.372856 | 0.377201 | 0.010036 | 0.029253 | 0 | 43596.770833 | 0.028704 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | net_seed1337 | 0.262283 | 0.266845 | 0.006942 | 0.025020 | 0 | 44512.927083 | 0.028244 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | net_seed2024 | 0.262439 | 0.266989 | 0.006443 | 0.021617 | 0 | 44517.677083 | 0.025647 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | net_seed7 | 0.262094 | 0.266756 | 0.007547 | 0.027885 | 0 | 44538.093750 | 0.027858 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| clutter_6a7665623afa428a9cbed7e9187cb86d | view_exact | 0.635037 | 0.639156 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| clutter_6a7665623afa428a9cbed7e9187cb86d | per-view normal cones (exact eye, radius 0) | 0.805710 | n/a | n/a | n/a | n/a | n/a | n/a |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | backface | 0.815263 | 0.813250 | 0.000012 | 0.000639 | 0 | 16091.322917 | 0.104481 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | lookup | 0.314418 | 0.320480 | 0.008305 | 0.016837 | 0 | 58430.791667 | 0.035133 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | margin | 0.561802 | 0.561536 | 0.004259 | 0.012563 | 0 | 36270.083333 | 0.073915 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | measured | 0.381587 | 0.386324 | 0.012030 | 0.054462 | 0 | 57360.895833 | 0.036940 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | net_seed1337 | 0.330935 | 0.338934 | 0.002507 | 0.005906 | 0 | 55220.531250 | 0.041960 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | net_seed2024 | 0.324745 | 0.332619 | 0.002742 | 0.005906 | 0 | 55273.833333 | 0.039049 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | net_seed7 | 0.321859 | 0.329920 | 0.002811 | 0.005906 | 0 | 55588.520833 | 0.053894 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | view_exact | 0.628883 | 0.624923 | 0.000045 | 0.000639 | 0 | n/a | n/a |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | per-view normal cones (exact eye, radius 0) | 0.836962 | n/a | n/a | n/a | n/a | n/a | n/a |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | backface | 0.791919 | 0.783444 | 0.000042 | 0.000816 | 0 | 3839.072917 | 0.016453 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | lookup | 0.542927 | 0.544234 | 0.041163 | 0.098529 | 0 | 7072.625000 | 0.012238 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | margin | 0.717242 | 0.713329 | 0.000536 | 0.008352 | 0 | 5062.479167 | 0.019022 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | measured | 0.585292 | 0.587062 | 0.026067 | 0.102195 | 0 | 7035.572917 | 0.015650 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | net_seed1337 | 0.561532 | 0.564066 | 0.017710 | 0.046196 | 0 | 6608.729167 | 0.012908 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | net_seed2024 | 0.578072 | 0.580320 | 0.014573 | 0.043659 | 0 | 6523.875000 | 0.012386 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | net_seed7 | 0.554373 | 0.557210 | 0.020721 | 0.058287 | 0 | 6714.614583 | 0.012469 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | view_exact | 0.559974 | 0.561497 | 0.000064 | 0.000826 | 0 | n/a | n/a |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | per-view normal cones (exact eye, radius 0) | 0.775466 | n/a | n/a | n/a | n/a | n/a | n/a |
| interior_64566aa3646e4b5e87ec45e7e2775def | backface | 0.854696 | 0.860746 | 0.000000 | 0.000000 | 0 | 1678.958333 | 0.015118 |
| interior_64566aa3646e4b5e87ec45e7e2775def | lookup | 0.494418 | 0.498153 | 0.047901 | 0.148534 | 0 | 6030.510417 | 0.010037 |
| interior_64566aa3646e4b5e87ec45e7e2775def | margin | 0.763261 | 0.760615 | 0.001012 | 0.032167 | 0 | 2715.385417 | 0.014557 |
| interior_64566aa3646e4b5e87ec45e7e2775def | measured | 0.558355 | 0.562578 | 0.042211 | 0.148534 | 0 | 5929.072917 | 0.008336 |
| interior_64566aa3646e4b5e87ec45e7e2775def | net_seed1337 | 0.522302 | 0.525612 | 0.013372 | 0.032203 | 0 | 5461.677083 | 0.011061 |
| interior_64566aa3646e4b5e87ec45e7e2775def | net_seed2024 | 0.517922 | 0.520931 | 0.016341 | 0.039553 | 0 | 5529.656250 | 0.007867 |
| interior_64566aa3646e4b5e87ec45e7e2775def | net_seed7 | 0.523764 | 0.526581 | 0.011547 | 0.029810 | 0 | 5507.135417 | 0.008920 |
| interior_64566aa3646e4b5e87ec45e7e2775def | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| interior_64566aa3646e4b5e87ec45e7e2775def | view_exact | 0.722788 | 0.711798 | 0.000009 | 0.000966 | 0 | n/a | n/a |
| interior_64566aa3646e4b5e87ec45e7e2775def | per-view normal cones (exact eye, radius 0) | 0.853633 | n/a | n/a | n/a | n/a | n/a | n/a |
| interior_660b7c0022424891b548547bdd530ac9 | backface | 0.802852 | 0.794294 | 0.000000 | 0.000000 | 0 | 19841.572917 | 0.095770 |
| interior_660b7c0022424891b548547bdd530ac9 | lookup | 0.085906 | 0.083439 | 0.147132 | 0.869833 | 0 | 76535.208333 | 0.009275 |
| interior_660b7c0022424891b548547bdd530ac9 | margin | 0.736610 | 0.729091 | 0.000023 | 0.001147 | 0 | 24953.843750 | 0.112695 |
| interior_660b7c0022424891b548547bdd530ac9 | measured | 0.216336 | 0.213235 | 0.044937 | 0.436520 | 0 | 74873.875000 | 0.011327 |
| interior_660b7c0022424891b548547bdd530ac9 | net_seed1337 | 0.110686 | 0.107834 | 0.003805 | 0.009528 | 0 | 72826.614583 | 0.014344 |
| interior_660b7c0022424891b548547bdd530ac9 | net_seed2024 | 0.112097 | 0.109386 | 0.003969 | 0.009531 | 0 | 73003.614583 | 0.018756 |
| interior_660b7c0022424891b548547bdd530ac9 | net_seed7 | 0.110463 | 0.107440 | 0.003713 | 0.011514 | 0 | 73561.145833 | 0.015461 |
| interior_660b7c0022424891b548547bdd530ac9 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| interior_660b7c0022424891b548547bdd530ac9 | view_exact | 0.537169 | 0.525407 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| interior_660b7c0022424891b548547bdd530ac9 | per-view normal cones (exact eye, radius 0) | 0.645117 | n/a | n/a | n/a | n/a | n/a | n/a |
| interior_8160094ef724462d80ad46660461f5d1 | backface | 0.770662 | 0.776825 | 0.000000 | 0.000000 | 0 | 5894.187500 | 0.024834 |
| interior_8160094ef724462d80ad46660461f5d1 | lookup | 0.383596 | 0.393390 | 0.027310 | 0.080208 | 0 | 16979.645833 | 0.012610 |
| interior_8160094ef724462d80ad46660461f5d1 | margin | 0.653364 | 0.665660 | 0.001764 | 0.015814 | 0 | 8663.645833 | 0.025037 |
| interior_8160094ef724462d80ad46660461f5d1 | measured | 0.397641 | 0.403804 | 0.023956 | 0.097287 | 0 | 17021.281250 | 0.012668 |
| interior_8160094ef724462d80ad46660461f5d1 | net_seed1337 | 0.420671 | 0.432825 | 0.006597 | 0.013372 | 0 | 14325.020833 | 0.015080 |
| interior_8160094ef724462d80ad46660461f5d1 | net_seed2024 | 0.441863 | 0.454800 | 0.004938 | 0.010762 | 0 | 14213.468750 | 0.018651 |
| interior_8160094ef724462d80ad46660461f5d1 | net_seed7 | 0.430127 | 0.442779 | 0.005967 | 0.014327 | 0 | 14256.510417 | 0.014337 |
| interior_8160094ef724462d80ad46660461f5d1 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| interior_8160094ef724462d80ad46660461f5d1 | view_exact | 0.550975 | 0.556656 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| interior_8160094ef724462d80ad46660461f5d1 | per-view normal cones (exact eye, radius 0) | 0.816146 | n/a | n/a | n/a | n/a | n/a | n/a |
| interior_c2651a434cff49e0a2e41a3828d38a89 | backface | 0.752842 | 0.769808 | 0.000032 | 0.000993 | 0 | 4706.677083 | 0.035045 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | lookup | 0.649777 | 0.670613 | 0.045232 | 0.149804 | 0 | 12987.427083 | 0.027941 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | margin | 0.719517 | 0.735149 | 0.001194 | 0.015464 | 0 | 6615.104167 | 0.034164 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | measured | 0.652432 | 0.672871 | 0.037284 | 0.130980 | 0 | 12958.197917 | 0.031487 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | net_seed1337 | 0.677079 | 0.693350 | 0.012801 | 0.034268 | 0 | 11738.739583 | 0.025247 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | net_seed2024 | 0.680343 | 0.696575 | 0.009661 | 0.027200 | 0 | 11769.822917 | 0.024150 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | net_seed7 | 0.673582 | 0.689956 | 0.014531 | 0.039720 | 0 | 11651.937500 | 0.024022 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| interior_c2651a434cff49e0a2e41a3828d38a89 | view_exact | 0.692532 | 0.706067 | 0.000032 | 0.000993 | 0 | n/a | n/a |
| interior_c2651a434cff49e0a2e41a3828d38a89 | per-view normal cones (exact eye, radius 0) | 0.761569 | n/a | n/a | n/a | n/a | n/a | n/a |
| interior_c58a848ec15f4179a6258bac5a922ed1 | backface | 0.857172 | 0.850493 | 0.000000 | 0.000000 | 0 | 2921.468750 | 0.018802 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | lookup | 0.680264 | 0.676065 | 0.044888 | 0.115486 | 0 | 5929.187500 | 0.015275 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | margin | 0.756931 | 0.749761 | 0.003300 | 0.016878 | 0 | 4581.343750 | 0.019333 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | measured | 0.688717 | 0.683265 | 0.030753 | 0.101655 | 0 | 5929.666667 | 0.016026 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | net_seed1337 | 0.697186 | 0.689861 | 0.016422 | 0.033376 | 0 | 5396.145833 | 0.016902 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | net_seed2024 | 0.698562 | 0.690757 | 0.012409 | 0.040268 | 0 | 5396.572917 | 0.015920 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | net_seed7 | 0.684047 | 0.676489 | 0.017540 | 0.049664 | 0 | 5491.093750 | 0.016191 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| interior_c58a848ec15f4179a6258bac5a922ed1 | view_exact | 0.700068 | 0.692606 | 0.000012 | 0.001261 | 0 | n/a | n/a |
| interior_c58a848ec15f4179a6258bac5a922ed1 | per-view normal cones (exact eye, radius 0) | 0.874035 | n/a | n/a | n/a | n/a | n/a | n/a |
| interior_e6113364a9ce4495876a15af3e021606 | backface | 0.774554 | 0.780261 | 0.000030 | 0.000907 | 0 | 3422.104167 | 0.011776 |
| interior_e6113364a9ce4495876a15af3e021606 | lookup | 0.433302 | 0.435761 | 0.160572 | 0.417760 | 0 | 8222.916667 | 0.006064 |
| interior_e6113364a9ce4495876a15af3e021606 | margin | 0.677827 | 0.686136 | 0.005039 | 0.048170 | 0 | 5282.718750 | 0.009545 |
| interior_e6113364a9ce4495876a15af3e021606 | measured | 0.509723 | 0.512555 | 0.054771 | 0.229741 | 0 | 7943.781250 | 0.006257 |
| interior_e6113364a9ce4495876a15af3e021606 | net_seed1337 | 0.513381 | 0.517789 | 0.028932 | 0.060638 | 0 | 7026.083333 | 0.007688 |
| interior_e6113364a9ce4495876a15af3e021606 | net_seed2024 | 0.528103 | 0.534554 | 0.020197 | 0.048936 | 0 | 7046.083333 | 0.007720 |
| interior_e6113364a9ce4495876a15af3e021606 | net_seed7 | 0.520396 | 0.526116 | 0.024428 | 0.055319 | 0 | 6989.177083 | 0.007858 |
| interior_e6113364a9ce4495876a15af3e021606 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| interior_e6113364a9ce4495876a15af3e021606 | view_exact | 0.618639 | 0.628263 | 0.000030 | 0.000907 | 0 | n/a | n/a |
| interior_e6113364a9ce4495876a15af3e021606 | per-view normal cones (exact eye, radius 0) | 0.803192 | n/a | n/a | n/a | n/a | n/a | n/a |
| interior_f910a53a1f674b089d01d3b382efc6dc | backface | 0.842043 | 0.841141 | 0.000005 | 0.000548 | 0 | 9006.364583 | 0.072096 |
| interior_f910a53a1f674b089d01d3b382efc6dc | lookup | 0.477942 | 0.485249 | 0.046593 | 0.143022 | 0 | 32442.552083 | 0.041705 |
| interior_f910a53a1f674b089d01d3b382efc6dc | margin | 0.747607 | 0.747986 | 0.000864 | 0.016724 | 0 | 15317.625000 | 0.063438 |
| interior_f910a53a1f674b089d01d3b382efc6dc | measured | 0.538498 | 0.544507 | 0.022016 | 0.085308 | 0 | 31888.062500 | 0.041330 |
| interior_f910a53a1f674b089d01d3b382efc6dc | net_seed1337 | 0.574514 | 0.581884 | 0.001576 | 0.007150 | 0 | 27757.604167 | 0.045403 |
| interior_f910a53a1f674b089d01d3b382efc6dc | net_seed2024 | 0.566954 | 0.573790 | 0.001979 | 0.010438 | 0 | 27493.500000 | 0.049964 |
| interior_f910a53a1f674b089d01d3b382efc6dc | net_seed7 | 0.555195 | 0.562712 | 0.002474 | 0.011370 | 0 | 28310.885417 | 0.043200 |
| interior_f910a53a1f674b089d01d3b382efc6dc | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| interior_f910a53a1f674b089d01d3b382efc6dc | view_exact | 0.715719 | 0.715587 | 0.000011 | 0.000691 | 0 | n/a | n/a |
| interior_f910a53a1f674b089d01d3b382efc6dc | per-view normal cones (exact eye, radius 0) | 0.844050 | n/a | n/a | n/a | n/a | n/a | n/a |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | backface | 0.746086 | 0.784993 | 0.000000 | 0.000000 | 0 | 460.375000 | 0.001637 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | lookup | 0.552809 | 0.578741 | 0.079113 | 0.227273 | 0 | 742.125000 | 0.001266 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | margin | 0.629714 | 0.661205 | 0.004521 | 0.029279 | 0 | 679.354167 | 0.001165 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | measured | 0.570547 | 0.597508 | 0.040006 | 0.219178 | 0 | 734.104167 | 0.001132 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | net_seed1337 | 0.625437 | 0.657399 | 0.005933 | 0.027397 | 0 | 645.562500 | 0.001329 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | net_seed2024 | 0.617633 | 0.649853 | 0.006996 | 0.029279 | 0 | 654.104167 | 0.001340 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | net_seed7 | 0.620991 | 0.652964 | 0.006889 | 0.029279 | 0 | 653.750000 | 0.001284 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | view_exact | 0.499901 | 0.515242 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | per-view normal cones (exact eye, radius 0) | 0.830477 | n/a | n/a | n/a | n/a | n/a | n/a |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | backface | 0.811085 | 0.834644 | 0.000000 | 0.000000 | 0 | 267.729167 | 0.001134 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | lookup | 0.226066 | 0.251656 | 0.004821 | 0.079245 | 0 | 1002.104167 | 0.000315 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | margin | 0.506301 | 0.532413 | 0.025314 | 0.258934 | 0 | 634.416667 | 0.000748 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | measured | 0.345207 | 0.372921 | 0.002414 | 0.039441 | 0 | 978.229167 | 0.000307 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | net_seed1337 | 0.241212 | 0.268364 | 0.001449 | 0.010309 | 0 | 990.729167 | 0.000307 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | net_seed2024 | 0.229552 | 0.255184 | 0.001449 | 0.010309 | 0 | 998.333333 | 0.000335 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | net_seed7 | 0.233482 | 0.259664 | 0.001449 | 0.010309 | 0 | 995.166667 | 0.000342 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | view_exact | 0.596493 | 0.619834 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | per-view normal cones (exact eye, radius 0) | 0.687914 | n/a | n/a | n/a | n/a | n/a | n/a |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | backface | 0.718736 | 0.699594 | 0.000024 | 0.001292 | 0 | 171.302083 | 0.000485 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | lookup | 0.509088 | 0.487716 | 0.073162 | 0.244975 | 0 | 250.864583 | 0.000419 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | margin | 0.648362 | 0.630692 | 0.002965 | 0.033462 | 0 | 237.010417 | 0.000426 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | measured | 0.506016 | 0.478803 | 0.042658 | 0.164179 | 0 | 258.291667 | 0.000385 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | net_seed1337 | 0.571016 | 0.549183 | 0.009286 | 0.048223 | 0 | 235.031250 | 0.000416 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | net_seed2024 | 0.562186 | 0.538099 | 0.012408 | 0.048346 | 0 | 237.979167 | 0.000419 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | net_seed7 | 0.533150 | 0.509098 | 0.017471 | 0.078680 | 0 | 250.645833 | 0.000368 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | view_exact | 0.492084 | 0.481112 | 0.000024 | 0.001292 | 0 | n/a | n/a |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | per-view normal cones (exact eye, radius 0) | 0.800997 | n/a | n/a | n/a | n/a | n/a | n/a |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | backface | 0.795808 | 0.790587 | 0.000000 | 0.000000 | 0 | 565.052083 | 0.003080 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | lookup | 0.646118 | 0.645240 | 0.100202 | 0.289474 | 0 | 1010.958333 | 0.002857 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | margin | 0.730615 | 0.725930 | 0.002599 | 0.017422 | 0 | 831.166667 | 0.002886 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | measured | 0.656526 | 0.656074 | 0.039681 | 0.174185 | 0 | 1013.208333 | 0.002392 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | net_seed1337 | 0.686918 | 0.684386 | 0.010708 | 0.037077 | 0 | 895.291667 | 0.002855 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | net_seed2024 | 0.668830 | 0.667178 | 0.013662 | 0.037820 | 0 | 925.270833 | 0.002784 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | net_seed7 | 0.673614 | 0.672097 | 0.012886 | 0.037820 | 0 | 923.770833 | 0.002726 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | view_exact | 0.667754 | 0.664844 | 0.000010 | 0.001098 | 0 | n/a | n/a |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | per-view normal cones (exact eye, radius 0) | 0.859340 | n/a | n/a | n/a | n/a | n/a | n/a |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | backface | 0.744270 | 0.720286 | 0.000000 | 0.000000 | 0 | 249.250000 | 0.000770 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | lookup | 0.484596 | 0.500840 | 0.123156 | 0.359404 | 0 | 475.604167 | 0.000422 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | margin | 0.678853 | 0.668164 | 0.001380 | 0.044397 | 0 | 340.260417 | 0.000565 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | measured | 0.550158 | 0.549894 | 0.056837 | 0.242086 | 0 | 455.958333 | 0.000401 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | net_seed1337 | 0.603118 | 0.597633 | 0.030113 | 0.084746 | 0 | 430.062500 | 0.000496 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | net_seed2024 | 0.593236 | 0.591205 | 0.040597 | 0.115063 | 0 | 436.156250 | 0.000451 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | net_seed7 | 0.599132 | 0.595953 | 0.034678 | 0.084746 | 0 | 429.697917 | 0.000575 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | view_exact | 0.563901 | 0.568157 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | per-view normal cones (exact eye, radius 0) | 0.798912 | n/a | n/a | n/a | n/a | n/a | n/a |
| lowpoly_9750bf6006a340988972e718f2c262f7 | backface | 0.721547 | 0.702742 | 0.000000 | 0.000000 | 0 | 152.479167 | 0.000460 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | lookup | 0.524129 | 0.511111 | 0.143528 | 0.489607 | 0 | 232.770833 | 0.000390 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | margin | 0.628890 | 0.611207 | 0.000536 | 0.005415 | 0 | 189.750000 | 0.000435 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | measured | 0.530768 | 0.519288 | 0.037626 | 0.263708 | 0 | 233.614583 | 0.000362 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | net_seed1337 | 0.504806 | 0.495623 | 0.014876 | 0.047393 | 0 | 226.677083 | 0.000387 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | net_seed2024 | 0.511028 | 0.501828 | 0.015354 | 0.045234 | 0 | 221.864583 | 0.000433 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | net_seed7 | 0.521557 | 0.512410 | 0.013234 | 0.042918 | 0 | 221.322917 | 0.000368 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| lowpoly_9750bf6006a340988972e718f2c262f7 | view_exact | 0.428884 | 0.415536 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| lowpoly_9750bf6006a340988972e718f2c262f7 | per-view normal cones (exact eye, radius 0) | 0.794946 | n/a | n/a | n/a | n/a | n/a | n/a |
| lowpoly_c789ae2785584256873929f3fd2621a2 | backface | 0.865615 | 0.906701 | 0.000000 | 0.000000 | 0 | 299.625000 | 0.002177 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | lookup | 0.500000 | 0.560641 | 0.000035 | 0.001393 | 0 | 1138.000000 | 0.001373 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | margin | 0.865615 | 0.906701 | 0.000000 | 0.000000 | 0 | 299.625000 | 0.002294 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | measured | 0.574753 | 0.630350 | 0.000035 | 0.001393 | 0 | 1110.656250 | 0.001254 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | net_seed1337 | 0.865615 | 0.906701 | 0.000000 | 0.000000 | 0 | 299.625000 | 0.002211 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | net_seed2024 | 0.865615 | 0.906701 | 0.000000 | 0.000000 | 0 | 299.625000 | 0.002490 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | net_seed7 | 0.865615 | 0.906701 | 0.000000 | 0.000000 | 0 | 299.625000 | 0.002326 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| lowpoly_c789ae2785584256873929f3fd2621a2 | view_exact | 0.748299 | 0.804687 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| lowpoly_c789ae2785584256873929f3fd2621a2 | per-view normal cones (exact eye, radius 0) | 0.897436 | n/a | n/a | n/a | n/a | n/a | n/a |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | backface | 0.800292 | 0.775332 | 0.000017 | 0.000948 | 0 | 152.739583 | 0.000557 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | lookup | 0.579306 | 0.567785 | 0.055843 | 0.132017 | 0 | 278.833333 | 0.000284 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | margin | 0.694001 | 0.666617 | 0.002871 | 0.051370 | 0 | 219.177083 | 0.000352 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | measured | 0.625745 | 0.612609 | 0.040720 | 0.104313 | 0 | 266.937500 | 0.000309 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | net_seed1337 | 0.641933 | 0.623141 | 0.032982 | 0.101980 | 0 | 250.489583 | 0.000353 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | net_seed2024 | 0.651287 | 0.628382 | 0.029784 | 0.099325 | 0 | 249.750000 | 0.000359 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | net_seed7 | 0.628758 | 0.618449 | 0.041155 | 0.103310 | 0 | 256.541667 | 0.000334 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | view_exact | 0.578513 | 0.520216 | 0.000017 | 0.000948 | 0 | n/a | n/a |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | per-view normal cones (exact eye, radius 0) | 0.816051 | n/a | n/a | n/a | n/a | n/a | n/a |
| organic_1cbaa543782c4a23ba09c5535653065d | backface | 0.850952 | 0.816423 | 0.000016 | 0.001706 | 0 | 8061.854167 | 0.070502 |
| organic_1cbaa543782c4a23ba09c5535653065d | lookup | 0.687659 | 0.647590 | 0.072540 | 0.183740 | 0 | 17085.687500 | 0.056740 |
| organic_1cbaa543782c4a23ba09c5535653065d | margin | 0.806015 | 0.763831 | 0.001934 | 0.012638 | 0 | 10637.500000 | 0.069848 |
| organic_1cbaa543782c4a23ba09c5535653065d | measured | 0.709972 | 0.669831 | 0.032126 | 0.217608 | 0 | 16720.333333 | 0.057571 |
| organic_1cbaa543782c4a23ba09c5535653065d | net_seed1337 | 0.773942 | 0.727085 | 0.007497 | 0.044335 | 0 | 11377.312500 | 0.071027 |
| organic_1cbaa543782c4a23ba09c5535653065d | net_seed2024 | 0.763237 | 0.715429 | 0.009880 | 0.044335 | 0 | 11960.218750 | 0.075004 |
| organic_1cbaa543782c4a23ba09c5535653065d | net_seed7 | 0.762665 | 0.716050 | 0.011416 | 0.034483 | 0 | 11817.135417 | 0.066270 |
| organic_1cbaa543782c4a23ba09c5535653065d | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| organic_1cbaa543782c4a23ba09c5535653065d | view_exact | 0.734691 | 0.675068 | 0.000030 | 0.001706 | 0 | n/a | n/a |
| organic_1cbaa543782c4a23ba09c5535653065d | per-view normal cones (exact eye, radius 0) | 0.875872 | n/a | n/a | n/a | n/a | n/a | n/a |
| organic_296e93b26e944102abf8f547a6fd68e3 | backface | 0.712216 | 0.713655 | 0.000015 | 0.000675 | 0 | 19252.427083 | 0.084774 |
| organic_296e93b26e944102abf8f547a6fd68e3 | lookup | 0.473344 | 0.474811 | 0.142930 | 0.421920 | 0 | 34733.687500 | 0.053463 |
| organic_296e93b26e944102abf8f547a6fd68e3 | margin | 0.609211 | 0.610732 | 0.001211 | 0.006159 | 0 | 26734.312500 | 0.071555 |
| organic_296e93b26e944102abf8f547a6fd68e3 | measured | 0.471725 | 0.472898 | 0.039407 | 0.211175 | 0 | 35088.625000 | 0.059854 |
| organic_296e93b26e944102abf8f547a6fd68e3 | net_seed1337 | 0.495451 | 0.497143 | 0.006996 | 0.039481 | 0 | 30116.666667 | 0.062790 |
| organic_296e93b26e944102abf8f547a6fd68e3 | net_seed2024 | 0.505885 | 0.507450 | 0.004950 | 0.026517 | 0 | 29499.625000 | 0.063611 |
| organic_296e93b26e944102abf8f547a6fd68e3 | net_seed7 | 0.503717 | 0.505052 | 0.005568 | 0.031672 | 0 | 29840.187500 | 0.071001 |
| organic_296e93b26e944102abf8f547a6fd68e3 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| organic_296e93b26e944102abf8f547a6fd68e3 | view_exact | 0.471401 | 0.473003 | 0.000038 | 0.000675 | 0 | n/a | n/a |
| organic_296e93b26e944102abf8f547a6fd68e3 | per-view normal cones (exact eye, radius 0) | 0.731662 | n/a | n/a | n/a | n/a | n/a | n/a |
| organic_5b4bf0763aee4e0485003526193bd5fb | backface | 0.768866 | 0.775258 | 0.000101 | 0.004706 | 0 | 2352.302083 | 0.007588 |
| organic_5b4bf0763aee4e0485003526193bd5fb | lookup | 0.518753 | 0.520172 | 0.086854 | 0.377119 | 0 | 3897.614583 | 0.012012 |
| organic_5b4bf0763aee4e0485003526193bd5fb | margin | 0.621322 | 0.626340 | 0.008607 | 0.080189 | 0 | 3460.854167 | 0.006602 |
| organic_5b4bf0763aee4e0485003526193bd5fb | measured | 0.555328 | 0.559764 | 0.036725 | 0.285714 | 0 | 3825.114583 | 0.006019 |
| organic_5b4bf0763aee4e0485003526193bd5fb | net_seed1337 | 0.578303 | 0.583409 | 0.015707 | 0.084906 | 0 | 3512.270833 | 0.006780 |
| organic_5b4bf0763aee4e0485003526193bd5fb | net_seed2024 | 0.587112 | 0.592293 | 0.013397 | 0.077626 | 0 | 3478.416667 | 0.006485 |
| organic_5b4bf0763aee4e0485003526193bd5fb | net_seed7 | 0.566296 | 0.570810 | 0.019554 | 0.103774 | 0 | 3541.177083 | 0.006435 |
| organic_5b4bf0763aee4e0485003526193bd5fb | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| organic_5b4bf0763aee4e0485003526193bd5fb | view_exact | 0.459039 | 0.461039 | 0.000101 | 0.004706 | 0 | n/a | n/a |
| organic_5b4bf0763aee4e0485003526193bd5fb | per-view normal cones (exact eye, radius 0) | 0.853110 | n/a | n/a | n/a | n/a | n/a | n/a |
| organic_6fb9ded6d2694346abd221051987707f | backface | 0.886926 | 0.906651 | 0.000000 | 0.000000 | 0 | 1525.020833 | 0.011584 |
| organic_6fb9ded6d2694346abd221051987707f | lookup | 0.500000 | 0.551083 | 0.000017 | 0.001029 | 0 | 5720.000000 | 0.006835 |
| organic_6fb9ded6d2694346abd221051987707f | margin | 0.886926 | 0.906651 | 0.000000 | 0.000000 | 0 | 1525.020833 | 0.013018 |
| organic_6fb9ded6d2694346abd221051987707f | measured | 0.577347 | 0.622002 | 0.000017 | 0.001029 | 0 | 5577.791667 | 0.006742 |
| organic_6fb9ded6d2694346abd221051987707f | net_seed1337 | 0.886926 | 0.906651 | 0.000000 | 0.000000 | 0 | 1525.020833 | 0.013155 |
| organic_6fb9ded6d2694346abd221051987707f | net_seed2024 | 0.886926 | 0.906651 | 0.000000 | 0.000000 | 0 | 1525.020833 | 0.012355 |
| organic_6fb9ded6d2694346abd221051987707f | net_seed7 | 0.886926 | 0.906651 | 0.000000 | 0.000000 | 0 | 1525.020833 | 0.011930 |
| organic_6fb9ded6d2694346abd221051987707f | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| organic_6fb9ded6d2694346abd221051987707f | view_exact | 0.751501 | 0.788011 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| organic_6fb9ded6d2694346abd221051987707f | per-view normal cones (exact eye, radius 0) | 0.925775 | n/a | n/a | n/a | n/a | n/a | n/a |
| organic_8a41705977b44e3f9fe3393b9dccc226 | backface | 0.701189 | 0.704342 | 0.000048 | 0.001374 | 0 | 26996.843750 | 0.106720 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | lookup | 0.493648 | 0.496532 | 0.139280 | 0.366817 | 0 | 44010.510417 | 0.082121 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | margin | 0.648382 | 0.650703 | 0.000316 | 0.002301 | 0 | 32946.729167 | 0.098040 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | measured | 0.535663 | 0.538175 | 0.039891 | 0.227008 | 0 | 43064.437500 | 0.086861 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | net_seed1337 | 0.610172 | 0.613012 | 0.001507 | 0.008909 | 0 | 34519.083333 | 0.098246 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | net_seed2024 | 0.604707 | 0.607430 | 0.001933 | 0.012195 | 0 | 34948.625000 | 0.093885 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | net_seed7 | 0.605792 | 0.608484 | 0.001883 | 0.013304 | 0 | 34741.354167 | 0.099416 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| organic_8a41705977b44e3f9fe3393b9dccc226 | view_exact | 0.502360 | 0.505044 | 0.000048 | 0.001374 | 0 | n/a | n/a |
| organic_8a41705977b44e3f9fe3393b9dccc226 | per-view normal cones (exact eye, radius 0) | 0.730851 | n/a | n/a | n/a | n/a | n/a | n/a |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | backface | 0.746075 | 0.747994 | 0.000006 | 0.000601 | 0 | 12236.802083 | 0.052196 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | lookup | 0.352631 | 0.352718 | 0.048357 | 0.135056 | 0 | 31213.260417 | 0.024090 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | margin | 0.661809 | 0.662964 | 0.000580 | 0.005508 | 0 | 16313.927083 | 0.046288 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | measured | 0.386313 | 0.387067 | 0.031250 | 0.174045 | 0 | 31205.489583 | 0.021752 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | net_seed1337 | 0.356098 | 0.357856 | 0.014392 | 0.031138 | 0 | 28721.531250 | 0.029247 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | net_seed2024 | 0.357116 | 0.358561 | 0.013431 | 0.029940 | 0 | 29722.645833 | 0.024455 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | net_seed7 | 0.355617 | 0.356348 | 0.012612 | 0.029904 | 0 | 29549.843750 | 0.026747 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | view_exact | 0.495590 | 0.492067 | 0.000011 | 0.000601 | 0 | n/a | n/a |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | per-view normal cones (exact eye, radius 0) | 0.705175 | n/a | n/a | n/a | n/a | n/a | n/a |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | backface | 0.756253 | 0.760386 | 0.000055 | 0.001064 | 0 | 22738.458333 | 0.092177 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | lookup | 0.488751 | 0.492087 | 0.127407 | 0.385294 | 0 | 40353.166667 | 0.071113 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | margin | 0.643110 | 0.647099 | 0.002707 | 0.011988 | 0 | 32246.343750 | 0.080603 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | measured | 0.524770 | 0.528460 | 0.047271 | 0.289683 | 0 | 39512.916667 | 0.063719 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | net_seed1337 | 0.580146 | 0.583673 | 0.007463 | 0.022817 | 0 | 34186.447917 | 0.079281 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | net_seed2024 | 0.581993 | 0.585494 | 0.007065 | 0.024802 | 0 | 33592.562500 | 0.076738 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | net_seed7 | 0.580857 | 0.584370 | 0.007313 | 0.026786 | 0 | 33958.958333 | 0.078327 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | view_exact | 0.509305 | 0.512687 | 0.000103 | 0.001732 | 0 | n/a | n/a |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | per-view normal cones (exact eye, radius 0) | 0.752349 | n/a | n/a | n/a | n/a | n/a | n/a |
| thin_5c833c5c09034a46b928f6fbef3f9999 | backface | 0.771499 | 0.771855 | 0.000023 | 0.002433 | 0 | 11320.322917 | 0.041790 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | lookup | 0.553854 | 0.554594 | 0.085920 | 0.382759 | 0 | 17295.510417 | 0.035688 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | margin | 0.696716 | 0.698449 | 0.001467 | 0.012539 | 0 | 14369.739583 | 0.039974 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | measured | 0.595520 | 0.596372 | 0.033887 | 0.220497 | 0 | 16893.156250 | 0.045656 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | net_seed1337 | 0.634007 | 0.635449 | 0.004716 | 0.025078 | 0 | 14975.197917 | 0.035223 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | net_seed2024 | 0.640815 | 0.642492 | 0.003919 | 0.025078 | 0 | 15020.364583 | 0.038740 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | net_seed7 | 0.647625 | 0.649184 | 0.003423 | 0.018462 | 0 | 14793.718750 | 0.037995 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| thin_5c833c5c09034a46b928f6fbef3f9999 | view_exact | 0.482154 | 0.482507 | 0.000072 | 0.002857 | 0 | n/a | n/a |
| thin_5c833c5c09034a46b928f6fbef3f9999 | per-view normal cones (exact eye, radius 0) | 0.777381 | n/a | n/a | n/a | n/a | n/a | n/a |
| thin_718f759b61924936997ef0dc0ba0d7a2 | backface | 0.796028 | 0.795683 | 0.000000 | 0.000000 | 0 | 1041.791667 | 0.007753 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | lookup | 0.645088 | 0.643002 | 0.091072 | 0.239067 | 0 | 1921.833333 | 0.005402 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | margin | 0.725268 | 0.721557 | 0.003696 | 0.016529 | 0 | 1497.375000 | 0.005577 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | measured | 0.648360 | 0.647126 | 0.039861 | 0.189270 | 0 | 1932.812500 | 0.004888 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | net_seed1337 | 0.655340 | 0.654150 | 0.020215 | 0.058156 | 0 | 1863.958333 | 0.005144 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | net_seed2024 | 0.665541 | 0.665132 | 0.017453 | 0.049180 | 0 | 1831.510417 | 0.005172 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | net_seed7 | 0.669705 | 0.669261 | 0.015937 | 0.048921 | 0 | 1828.156250 | 0.005612 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| thin_718f759b61924936997ef0dc0ba0d7a2 | view_exact | 0.655337 | 0.649122 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| thin_718f759b61924936997ef0dc0ba0d7a2 | per-view normal cones (exact eye, radius 0) | 0.815602 | n/a | n/a | n/a | n/a | n/a | n/a |
| thin_84d49dc0a9214b17ad48eda985f80dea | backface | 0.809625 | 0.812413 | 0.000052 | 0.002381 | 0 | 19868.479167 | 0.076959 |
| thin_84d49dc0a9214b17ad48eda985f80dea | lookup | 0.553233 | 0.554198 | 0.106735 | 0.645777 | 0 | 31612.458333 | 0.058308 |
| thin_84d49dc0a9214b17ad48eda985f80dea | margin | 0.661093 | 0.662998 | 0.001747 | 0.013333 | 0 | 28471.343750 | 0.065790 |
| thin_84d49dc0a9214b17ad48eda985f80dea | measured | 0.615655 | 0.617747 | 0.046631 | 0.440443 | 0 | 30419.281250 | 0.065816 |
| thin_84d49dc0a9214b17ad48eda985f80dea | net_seed1337 | 0.612537 | 0.614475 | 0.008724 | 0.068493 | 0 | 28624.187500 | 0.064497 |
| thin_84d49dc0a9214b17ad48eda985f80dea | net_seed2024 | 0.600328 | 0.602155 | 0.011595 | 0.076087 | 0 | 28958.333333 | 0.062936 |
| thin_84d49dc0a9214b17ad48eda985f80dea | net_seed7 | 0.602185 | 0.604107 | 0.011783 | 0.077562 | 0 | 28798.135417 | 0.060322 |
| thin_84d49dc0a9214b17ad48eda985f80dea | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| thin_84d49dc0a9214b17ad48eda985f80dea | view_exact | 0.482735 | 0.484714 | 0.000135 | 0.004566 | 0 | n/a | n/a |
| thin_84d49dc0a9214b17ad48eda985f80dea | per-view normal cones (exact eye, radius 0) | 0.688210 | n/a | n/a | n/a | n/a | n/a | n/a |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | backface | 0.748720 | 0.758661 | 0.000000 | 0.000000 | 0 | 2293.114583 | 0.007787 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | lookup | 0.481689 | 0.494080 | 0.054808 | 0.224490 | 0 | 4286.218750 | 0.006302 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | margin | 0.656509 | 0.666696 | 0.000512 | 0.004950 | 0 | 3025.729167 | 0.008516 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | measured | 0.486007 | 0.494681 | 0.029433 | 0.209184 | 0 | 4239.822917 | 0.005536 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | net_seed1337 | 0.560314 | 0.571010 | 0.003811 | 0.020408 | 0 | 3748.333333 | 0.005890 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | net_seed2024 | 0.528564 | 0.537947 | 0.006335 | 0.025641 | 0 | 3900.447917 | 0.005943 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | net_seed7 | 0.569019 | 0.579046 | 0.003489 | 0.020492 | 0 | 3607.031250 | 0.006506 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | view_exact | 0.493119 | 0.501189 | 0.000101 | 0.004016 | 0 | n/a | n/a |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | per-view normal cones (exact eye, radius 0) | 0.796657 | n/a | n/a | n/a | n/a | n/a | n/a |
| thin_de99909c8ede482dbd0e081936c97247 | backface | 0.719574 | 0.720643 | 0.000000 | 0.000000 | 0 | 475.145833 | 0.001614 |
| thin_de99909c8ede482dbd0e081936c97247 | lookup | 0.490139 | 0.495938 | 0.086326 | 0.249158 | 0 | 968.760417 | 0.001180 |
| thin_de99909c8ede482dbd0e081936c97247 | margin | 0.657157 | 0.655414 | 0.001075 | 0.012723 | 0 | 599.114583 | 0.001663 |
| thin_de99909c8ede482dbd0e081936c97247 | measured | 0.503403 | 0.505521 | 0.055542 | 0.257576 | 0 | 958.312500 | 0.000997 |
| thin_de99909c8ede482dbd0e081936c97247 | net_seed1337 | 0.590653 | 0.588531 | 0.015971 | 0.034591 | 0 | 769.822917 | 0.001525 |
| thin_de99909c8ede482dbd0e081936c97247 | net_seed2024 | 0.570273 | 0.568583 | 0.020478 | 0.048701 | 0 | 840.427083 | 0.001666 |
| thin_de99909c8ede482dbd0e081936c97247 | net_seed7 | 0.580625 | 0.578121 | 0.015129 | 0.034913 | 0 | 812.104167 | 0.001164 |
| thin_de99909c8ede482dbd0e081936c97247 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| thin_de99909c8ede482dbd0e081936c97247 | view_exact | 0.542824 | 0.546710 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| thin_de99909c8ede482dbd0e081936c97247 | per-view normal cones (exact eye, radius 0) | 0.792537 | n/a | n/a | n/a | n/a | n/a | n/a |

## Stress poses and scripted paths (reported, not gated)

| mesh | arm | stress worst hole share | path swaps | path fallback frames | path worst hole share | path cost (raw sum; no full-tree baseline) |
|---|---|---:|---:|---:|---:|---:|
| high_depth_complexity | backface | 0.000605 | 39 | 0 | 0.000000 | 4929911.226742 |
| high_depth_complexity | lookup | 0.188055 | 39 | 0 | 0.089385 | 4819756.826884 |
| high_depth_complexity | margin | 0.816312 | 39 | 0 | 0.190436 | 4851225.627264 |
| high_depth_complexity | measured | 0.188055 | 39 | 0 | 0.045259 | 4824926.427123 |
| high_depth_complexity | net_seed1337 | 0.445592 | 39 | 0 | 0.095511 | 4787778.026613 |
| high_depth_complexity | net_seed2024 | 0.222059 | 39 | 0 | 0.095511 | 4785416.426714 |
| high_depth_complexity | net_seed7 | 0.445592 | 39 | 0 | 0.095511 | 4787034.026607 |
| elongated_diagonal | backface | 0.005076 | 39 | 0 | 0.002899 | 3396662.803744 |
| elongated_diagonal | lookup | 0.320700 | 39 | 0 | 0.116822 | 3380106.403568 |
| elongated_diagonal | margin | 0.473684 | 39 | 0 | 0.045872 | 3359876.403515 |
| elongated_diagonal | measured | 0.145522 | 39 | 0 | 0.116822 | 3363389.203447 |
| elongated_diagonal | net_seed1337 | 0.216216 | 39 | 0 | 0.116822 | 3363226.003445 |
| elongated_diagonal | net_seed2024 | 0.216216 | 39 | 0 | 0.116822 | 3363226.003445 |
| elongated_diagonal | net_seed7 | 0.178378 | 39 | 0 | 0.065693 | 3363227.203445 |
| curved_torus | backface | 0.000816 | 39 | 0 | 0.000716 | 4195631.211899 |
| curved_torus | lookup | 0.287825 | 39 | 0 | 0.098639 | 4150638.811433 |
| curved_torus | margin | 0.117871 | 39 | 0 | 0.084746 | 4139272.011422 |
| curved_torus | measured | 0.195090 | 39 | 0 | 0.070298 | 4149115.611487 |
| curved_torus | net_seed1337 | 0.048234 | 39 | 0 | 0.043011 | 4169079.611585 |
| curved_torus | net_seed2024 | 0.071169 | 39 | 0 | 0.044215 | 4165453.211559 |
| curved_torus | net_seed7 | 0.048234 | 39 | 0 | 0.043011 | 4170194.011569 |
| architecture_31ef4e67a388429398846816a0556d7e | backface | 0.008264 | 39 | 0 | 0.006803 | 3392365.601927 |
| architecture_31ef4e67a388429398846816a0556d7e | lookup | 0.382353 | 39 | 0 | 0.162011 | 3378526.801932 |
| architecture_31ef4e67a388429398846816a0556d7e | margin | 0.089947 | 39 | 0 | 0.131944 | 3387123.201922 |
| architecture_31ef4e67a388429398846816a0556d7e | measured | 0.352113 | 39 | 0 | 0.089655 | 3377460.801930 |
| architecture_31ef4e67a388429398846816a0556d7e | net_seed1337 | 0.161765 | 39 | 0 | 0.056338 | 3378000.401920 |
| architecture_31ef4e67a388429398846816a0556d7e | net_seed2024 | 0.161765 | 39 | 0 | 0.056338 | 3377674.001924 |
| architecture_31ef4e67a388429398846816a0556d7e | net_seed7 | 0.126761 | 39 | 0 | 0.056338 | 3378574.001922 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | backface | 0.000909 | 39 | 0 | 0.001003 | 5232448.016443 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | lookup | 0.196815 | 39 | 0 | 0.068709 | 5141061.216053 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | margin | 0.104895 | 39 | 0 | 0.124638 | 5158016.815945 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | measured | 0.161629 | 39 | 0 | 0.068709 | 5131398.015935 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | net_seed1337 | 0.053664 | 39 | 0 | 0.044444 | 5158647.216086 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | net_seed2024 | 0.065455 | 39 | 0 | 0.060353 | 5151374.816065 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | net_seed7 | 0.061125 | 39 | 0 | 0.044902 | 5152196.016069 |
| architecture_845816d6493147fab7a884d74c22c69b | backface | 0.000884 | 39 | 0 | 0.000737 | 5784813.223693 |
| architecture_845816d6493147fab7a884d74c22c69b | lookup | 0.227785 | 39 | 0 | 0.290062 | 5496527.622141 |
| architecture_845816d6493147fab7a884d74c22c69b | margin | 0.070388 | 39 | 0 | 0.079818 | 5660959.221766 |
| architecture_845816d6493147fab7a884d74c22c69b | measured | 0.176937 | 39 | 0 | 0.059328 | 5486500.022276 |
| architecture_845816d6493147fab7a884d74c22c69b | net_seed1337 | 0.058231 | 39 | 0 | 0.057350 | 5474949.221129 |
| architecture_845816d6493147fab7a884d74c22c69b | net_seed2024 | 0.081237 | 39 | 0 | 0.039474 | 5470998.820460 |
| architecture_845816d6493147fab7a884d74c22c69b | net_seed7 | 0.049543 | 39 | 0 | 0.037671 | 5452236.019580 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | backface | 0.001099 | 39 | 0 | 0.001114 | 6275082.422037 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | lookup | 0.206066 | 39 | 0 | 0.202190 | 6018081.220913 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | margin | 0.068342 | 39 | 0 | 0.010112 | 6245839.221804 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | measured | 0.199822 | 39 | 0 | 0.075401 | 6010034.821007 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | net_seed1337 | 0.033167 | 39 | 0 | 0.026144 | 6058919.621454 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | net_seed2024 | 0.033981 | 39 | 0 | 0.028011 | 6072228.821384 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | net_seed7 | 0.038835 | 39 | 0 | 0.016807 | 6093846.821391 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | backface | 0.000962 | 39 | 0 | 0.000714 | 4390274.809760 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | lookup | 0.503722 | 39 | 0 | 0.045171 | 4333582.010666 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | margin | 0.245810 | 39 | 0 | 0.013304 | 4372364.810019 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | measured | 0.979592 | 39 | 0 | 0.042341 | 4327161.610624 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | net_seed1337 | 0.029304 | 39 | 0 | 0.022173 | 4369994.409877 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | net_seed2024 | 0.086957 | 39 | 0 | 0.023256 | 4367855.209894 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | net_seed7 | 0.048309 | 39 | 0 | 0.022822 | 4372016.009867 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | backface | 0.002639 | 39 | 0 | 0.001764 | 4304337.210398 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | lookup | 0.215652 | 39 | 0 | 0.324645 | 4268495.610200 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | margin | 0.179293 | 39 | 0 | 0.098993 | 4285132.810369 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | measured | 0.167038 | 39 | 0 | 0.136213 | 4262104.010190 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | net_seed1337 | 0.135279 | 39 | 0 | 0.068792 | 4265779.210142 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | net_seed2024 | 0.121606 | 39 | 0 | 0.068792 | 4262735.610159 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | net_seed7 | 0.109395 | 39 | 0 | 0.053541 | 4269577.210151 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | backface | 0.002457 | 39 | 0 | 0.001572 | 4457513.216686 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | lookup | 0.089041 | 39 | 0 | 0.052288 | 4422732.016126 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | margin | 0.409091 | 39 | 0 | 0.026022 | 4435950.416317 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | measured | 0.089041 | 39 | 0 | 0.052288 | 4418529.616105 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | net_seed1337 | 0.033759 | 39 | 0 | 0.046053 | 4429948.016372 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | net_seed2024 | 0.033759 | 39 | 0 | 0.046053 | 4418741.216125 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | net_seed7 | 0.033759 | 39 | 0 | 0.046053 | 4424086.816213 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | backface | 0.000855 | 39 | 0 | 0.001978 | 5724758.818035 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | lookup | 0.042692 | 39 | 0 | 0.015029 | 5591802.816831 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | margin | 0.019956 | 39 | 0 | 0.031083 | 5644903.216502 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | measured | 0.056894 | 39 | 0 | 0.013251 | 5594977.616816 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | net_seed1337 | 0.014644 | 39 | 0 | 0.005842 | 5619643.217147 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | net_seed2024 | 0.010724 | 39 | 0 | 0.006018 | 5625770.417295 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | net_seed7 | 0.012552 | 39 | 0 | 0.006018 | 5644140.417261 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | backface | 0.002381 | 39 | 0 | 0.001592 | 4410566.806556 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | lookup | 0.167825 | 39 | 0 | 0.049904 | 4384670.406325 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | margin | 0.120950 | 39 | 0 | 0.060550 | 4391186.006371 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | measured | 0.144427 | 39 | 0 | 0.050685 | 4384636.806308 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | net_seed1337 | 0.112238 | 39 | 0 | 0.023352 | 4392632.806412 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | net_seed2024 | 0.096206 | 39 | 0 | 0.024725 | 4394618.006407 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | net_seed7 | 0.118564 | 39 | 0 | 0.030220 | 4390395.206405 |
| interior_64566aa3646e4b5e87ec45e7e2775def | backface | 0.001186 | 39 | 0 | 0.000000 | 4869838.413200 |
| interior_64566aa3646e4b5e87ec45e7e2775def | lookup | 0.189316 | 39 | 0 | 0.045691 | 4699610.410708 |
| interior_64566aa3646e4b5e87ec45e7e2775def | margin | 0.120898 | 39 | 0 | 0.087459 | 4853504.012670 |
| interior_64566aa3646e4b5e87ec45e7e2775def | measured | 0.193065 | 39 | 0 | 0.045691 | 4712826.410802 |
| interior_64566aa3646e4b5e87ec45e7e2775def | net_seed1337 | 0.036441 | 39 | 0 | 0.022508 | 4761631.611343 |
| interior_64566aa3646e4b5e87ec45e7e2775def | net_seed2024 | 0.038576 | 39 | 0 | 0.024802 | 4761134.411348 |
| interior_64566aa3646e4b5e87ec45e7e2775def | net_seed7 | 0.036145 | 39 | 0 | 0.025284 | 4758284.411319 |
| interior_660b7c0022424891b548547bdd530ac9 | backface | 0.001420 | 39 | 0 | 0.000677 | 5456466.023127 |
| interior_660b7c0022424891b548547bdd530ac9 | lookup | 0.840550 | 39 | 0 | 0.062714 | 5492963.623970 |
| interior_660b7c0022424891b548547bdd530ac9 | margin | 0.018135 | 39 | 0 | 0.003354 | 5442425.223572 |
| interior_660b7c0022424891b548547bdd530ac9 | measured | 0.469613 | 39 | 0 | 0.049275 | 5483081.623688 |
| interior_660b7c0022424891b548547bdd530ac9 | net_seed1337 | 0.011772 | 39 | 0 | 0.009403 | 5663661.224960 |
| interior_660b7c0022424891b548547bdd530ac9 | net_seed2024 | 0.012266 | 39 | 0 | 0.010118 | 5664002.025192 |
| interior_660b7c0022424891b548547bdd530ac9 | net_seed7 | 0.012150 | 39 | 0 | 0.009766 | 5703822.025299 |
| interior_8160094ef724462d80ad46660461f5d1 | backface | 0.001094 | 39 | 0 | 0.001129 | 5350160.415982 |
| interior_8160094ef724462d80ad46660461f5d1 | lookup | 0.125234 | 39 | 0 | 0.104902 | 5343871.615839 |
| interior_8160094ef724462d80ad46660461f5d1 | margin | 0.052308 | 39 | 0 | 0.062378 | 5333866.416080 |
| interior_8160094ef724462d80ad46660461f5d1 | measured | 0.107660 | 39 | 0 | 0.045276 | 5362391.615917 |
| interior_8160094ef724462d80ad46660461f5d1 | net_seed1337 | 0.023490 | 39 | 0 | 0.017513 | 5348426.015757 |
| interior_8160094ef724462d80ad46660461f5d1 | net_seed2024 | 0.024854 | 39 | 0 | 0.013937 | 5346158.015774 |
| interior_8160094ef724462d80ad46660461f5d1 | net_seed7 | 0.023916 | 39 | 0 | 0.016717 | 5341722.415638 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | backface | 0.002421 | 39 | 0 | 0.001616 | 4171360.406513 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | lookup | 0.152529 | 39 | 0 | 0.090764 | 4005704.005961 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | margin | 0.171687 | 39 | 0 | 0.061224 | 4154616.406389 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | measured | 0.133074 | 39 | 0 | 0.033163 | 4005497.605942 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | net_seed1337 | 0.081325 | 39 | 0 | 0.029316 | 4038384.006191 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | net_seed2024 | 0.087349 | 39 | 0 | 0.033333 | 4032460.806195 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | net_seed7 | 0.088957 | 39 | 0 | 0.026059 | 4041373.606230 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | backface | 0.001629 | 39 | 0 | 0.001626 | 4495428.807092 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | lookup | 0.143032 | 39 | 0 | 0.051454 | 4464767.206832 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | margin | 0.098972 | 39 | 0 | 0.070444 | 4470540.806893 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | measured | 0.131054 | 39 | 0 | 0.042623 | 4465222.406852 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | net_seed1337 | 0.071629 | 39 | 0 | 0.029096 | 4475144.406957 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | net_seed2024 | 0.070248 | 39 | 0 | 0.024510 | 4477780.406965 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | net_seed7 | 0.066116 | 39 | 0 | 0.031046 | 4474123.206944 |
| interior_e6113364a9ce4495876a15af3e021606 | backface | 0.001160 | 39 | 0 | 0.000766 | 4960025.213653 |
| interior_e6113364a9ce4495876a15af3e021606 | lookup | 0.478175 | 39 | 0 | 0.061660 | 4860677.213207 |
| interior_e6113364a9ce4495876a15af3e021606 | margin | 0.231041 | 39 | 0 | 0.076271 | 4870324.013191 |
| interior_e6113364a9ce4495876a15af3e021606 | measured | 0.214286 | 39 | 0 | 0.037302 | 4867228.813275 |
| interior_e6113364a9ce4495876a15af3e021606 | net_seed1337 | 0.073826 | 39 | 0 | 0.038156 | 4896732.813466 |
| interior_e6113364a9ce4495876a15af3e021606 | net_seed2024 | 0.067953 | 39 | 0 | 0.037361 | 4891793.213449 |
| interior_e6113364a9ce4495876a15af3e021606 | net_seed7 | 0.069631 | 39 | 0 | 0.033469 | 4902037.613373 |
| interior_f910a53a1f674b089d01d3b382efc6dc | backface | 0.000903 | 39 | 0 | 0.001471 | 6031915.223999 |
| interior_f910a53a1f674b089d01d3b382efc6dc | lookup | 0.154997 | 39 | 0 | 0.088252 | 5839736.823766 |
| interior_f910a53a1f674b089d01d3b382efc6dc | margin | 0.039654 | 39 | 0 | 0.036386 | 5930781.623559 |
| interior_f910a53a1f674b089d01d3b382efc6dc | measured | 0.087103 | 39 | 0 | 0.039365 | 5837689.623745 |
| interior_f910a53a1f674b089d01d3b382efc6dc | net_seed1337 | 0.022419 | 39 | 0 | 0.027027 | 5877287.224071 |
| interior_f910a53a1f674b089d01d3b382efc6dc | net_seed2024 | 0.024779 | 39 | 0 | 0.028202 | 5878353.223948 |
| interior_f910a53a1f674b089d01d3b382efc6dc | net_seed7 | 0.034522 | 39 | 0 | 0.028790 | 5874564.023983 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | backface | 0.002165 | 39 | 0 | 0.001869 | 3925010.806175 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | lookup | 0.282258 | 39 | 0 | 0.164966 | 3880355.205708 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | margin | 0.078394 | 39 | 0 | 0.057522 | 3888376.805816 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | measured | 0.284848 | 39 | 0 | 0.058491 | 3881252.005718 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | net_seed1337 | 0.049020 | 39 | 0 | 0.048059 | 3893984.005857 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | net_seed2024 | 0.051661 | 39 | 0 | 0.041431 | 3891946.005842 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | net_seed7 | 0.051661 | 39 | 0 | 0.039927 | 3891249.205831 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | backface | 0.000000 | 39 | 0 | 0.000000 | 4742988.419523 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | lookup | 0.178608 | 39 | 0 | 0.046053 | 4644837.619497 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | margin | 0.291045 | 39 | 0 | 0.262814 | 4664898.419099 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | measured | 0.096911 | 39 | 0 | 0.046053 | 4644456.819497 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | net_seed1337 | 0.077739 | 39 | 0 | 0.019760 | 4645458.419521 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | net_seed2024 | 0.067079 | 39 | 0 | 0.039641 | 4645253.219504 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | net_seed7 | 0.077739 | 39 | 0 | 0.039641 | 4645178.419512 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | backface | 0.001290 | 39 | 0 | 0.001441 | 4151734.011247 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | lookup | 0.294856 | 39 | 0 | 0.104777 | 4079740.010523 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | margin | 0.088483 | 39 | 0 | 0.071646 | 4091609.210497 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | measured | 0.179234 | 39 | 0 | 0.104777 | 4065972.010422 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | net_seed1337 | 0.064560 | 39 | 0 | 0.051873 | 4090979.610769 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | net_seed2024 | 0.068664 | 39 | 0 | 0.051873 | 4086182.010682 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | net_seed7 | 0.082803 | 39 | 0 | 0.051873 | 4075370.410544 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | backface | 0.001166 | 39 | 0 | 0.001091 | 4941753.215369 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | lookup | 0.376398 | 39 | 0 | 0.073363 | 4855979.214457 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | margin | 0.064171 | 39 | 0 | 0.068966 | 4883023.614585 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | measured | 0.192623 | 39 | 0 | 0.073363 | 4862252.814516 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | net_seed1337 | 0.063879 | 39 | 0 | 0.057586 | 4893715.214723 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | net_seed2024 | 0.056842 | 39 | 0 | 0.057239 | 4881004.014652 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | net_seed7 | 0.063879 | 39 | 0 | 0.058960 | 4883388.414702 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | backface | 0.001056 | 39 | 0 | 0.000861 | 4176198.011888 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | lookup | 0.476793 | 39 | 0 | 0.130584 | 4099564.411248 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | margin | 0.078045 | 39 | 0 | 0.082906 | 4107252.011512 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | measured | 0.364444 | 39 | 0 | 0.061329 | 4102070.811299 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | net_seed1337 | 0.111693 | 39 | 0 | 0.061329 | 4095828.811389 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | net_seed2024 | 0.137615 | 39 | 0 | 0.061329 | 4105585.611353 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | net_seed7 | 0.137615 | 39 | 0 | 0.061329 | 4102397.611377 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | backface | 0.002469 | 39 | 0 | 0.001650 | 3993223.209311 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | lookup | 0.608519 | 39 | 0 | 0.225681 | 3927819.208708 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | margin | 0.072816 | 39 | 0 | 0.049505 | 3959697.209008 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | measured | 0.323462 | 39 | 0 | 0.118280 | 3921689.208729 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | net_seed1337 | 0.072816 | 39 | 0 | 0.052782 | 3932126.008824 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | net_seed2024 | 0.065714 | 39 | 0 | 0.045780 | 3939644.008884 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | net_seed7 | 0.072816 | 39 | 0 | 0.048780 | 3936642.408863 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | backface | 0.000000 | 39 | 0 | 0.000000 | 4660269.216988 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | lookup | 0.002999 | 39 | 0 | 0.001186 | 4429446.413036 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | margin | 0.000000 | 39 | 0 | 0.000000 | 4660269.216988 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | measured | 0.002999 | 39 | 0 | 0.001186 | 4429446.413036 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | net_seed1337 | 0.000000 | 39 | 0 | 0.000000 | 4660269.216988 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | net_seed2024 | 0.000000 | 39 | 0 | 0.000000 | 4660269.216988 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | net_seed7 | 0.000000 | 39 | 0 | 0.000000 | 4660269.216988 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | backface | 0.002174 | 39 | 0 | 0.001563 | 3846804.008540 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | lookup | 0.559203 | 39 | 0 | 0.250326 | 3779568.807760 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | margin | 0.105204 | 39 | 0 | 0.098194 | 3804850.807884 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | measured | 0.171875 | 39 | 0 | 0.075321 | 3779147.607719 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | net_seed1337 | 0.130478 | 39 | 0 | 0.082508 | 3778137.207547 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | net_seed2024 | 0.103783 | 39 | 0 | 0.085246 | 3784509.607572 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | net_seed7 | 0.171875 | 39 | 0 | 0.089617 | 3775606.407455 |
| organic_1cbaa543782c4a23ba09c5535653065d | backface | 0.003401 | 39 | 0 | 0.002703 | 3909470.005480 |
| organic_1cbaa543782c4a23ba09c5535653065d | lookup | 0.248366 | 39 | 0 | 0.083933 | 3872775.605097 |
| organic_1cbaa543782c4a23ba09c5535653065d | margin | 0.031579 | 39 | 0 | 0.025840 | 3892802.805256 |
| organic_1cbaa543782c4a23ba09c5535653065d | measured | 0.245902 | 39 | 0 | 0.036745 | 3873020.405103 |
| organic_1cbaa543782c4a23ba09c5535653065d | net_seed1337 | 0.039024 | 39 | 0 | 0.022161 | 3890564.405303 |
| organic_1cbaa543782c4a23ba09c5535653065d | net_seed2024 | 0.045381 | 39 | 0 | 0.019284 | 3888145.205268 |
| organic_1cbaa543782c4a23ba09c5535653065d | net_seed7 | 0.054329 | 39 | 0 | 0.021333 | 3891742.805302 |
| organic_296e93b26e944102abf8f547a6fd68e3 | backface | 0.001486 | 39 | 0 | 0.000706 | 6227360.016442 |
| organic_296e93b26e944102abf8f547a6fd68e3 | lookup | 0.478955 | 39 | 0 | 0.128842 | 6089145.615985 |
| organic_296e93b26e944102abf8f547a6fd68e3 | margin | 0.023936 | 39 | 0 | 0.021132 | 6163242.016185 |
| organic_296e93b26e944102abf8f547a6fd68e3 | measured | 0.238621 | 39 | 0 | 0.038375 | 6093686.816049 |
| organic_296e93b26e944102abf8f547a6fd68e3 | net_seed1337 | 0.063231 | 39 | 0 | 0.027248 | 6165224.016197 |
| organic_296e93b26e944102abf8f547a6fd68e3 | net_seed2024 | 0.056160 | 39 | 0 | 0.015856 | 6173259.216240 |
| organic_296e93b26e944102abf8f547a6fd68e3 | net_seed7 | 0.053046 | 39 | 0 | 0.018237 | 6166909.616203 |
| organic_5b4bf0763aee4e0485003526193bd5fb | backface | 0.004505 | 39 | 0 | 0.001610 | 4443114.009488 |
| organic_5b4bf0763aee4e0485003526193bd5fb | lookup | 0.517007 | 39 | 0 | 0.102190 | 4357402.808885 |
| organic_5b4bf0763aee4e0485003526193bd5fb | margin | 0.101770 | 39 | 0 | 0.055092 | 4380860.409094 |
| organic_5b4bf0763aee4e0485003526193bd5fb | measured | 0.381974 | 39 | 0 | 0.047710 | 4365534.808994 |
| organic_5b4bf0763aee4e0485003526193bd5fb | net_seed1337 | 0.115044 | 39 | 0 | 0.040336 | 4384545.209161 |
| organic_5b4bf0763aee4e0485003526193bd5fb | net_seed2024 | 0.115044 | 39 | 0 | 0.030875 | 4386721.609185 |
| organic_5b4bf0763aee4e0485003526193bd5fb | net_seed7 | 0.128319 | 39 | 0 | 0.042017 | 4388621.209162 |
| organic_6fb9ded6d2694346abd221051987707f | backface | 0.000000 | 39 | 0 | 0.000000 | 5666642.019560 |
| organic_6fb9ded6d2694346abd221051987707f | lookup | 0.001211 | 39 | 0 | 0.000747 | 5415385.216177 |
| organic_6fb9ded6d2694346abd221051987707f | margin | 0.000000 | 39 | 0 | 0.000000 | 5666642.019560 |
| organic_6fb9ded6d2694346abd221051987707f | measured | 0.001211 | 39 | 0 | 0.000747 | 5415385.216177 |
| organic_6fb9ded6d2694346abd221051987707f | net_seed1337 | 0.000000 | 39 | 0 | 0.000000 | 5666642.019560 |
| organic_6fb9ded6d2694346abd221051987707f | net_seed2024 | 0.000000 | 39 | 0 | 0.000000 | 5666642.019560 |
| organic_6fb9ded6d2694346abd221051987707f | net_seed7 | 0.000000 | 39 | 0 | 0.000000 | 5666642.019560 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | backface | 0.002551 | 39 | 0 | 0.002004 | 4883765.610129 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | lookup | 0.426117 | 39 | 0 | 0.167203 | 4834500.809901 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | margin | 0.023018 | 39 | 0 | 0.012000 | 4866446.410027 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | measured | 0.268830 | 39 | 0 | 0.058000 | 4837258.009951 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | net_seed1337 | 0.020460 | 39 | 0 | 0.012384 | 4866588.010043 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | net_seed2024 | 0.020460 | 39 | 0 | 0.014315 | 4865600.010047 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | net_seed7 | 0.023018 | 39 | 0 | 0.014056 | 4867032.410045 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | backface | 0.001284 | 39 | 0 | 0.000857 | 5312854.412417 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | lookup | 0.210099 | 39 | 0 | 0.078792 | 5195674.811978 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | margin | 0.063849 | 39 | 0 | 0.021685 | 5281335.212317 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | measured | 0.191411 | 39 | 0 | 0.021087 | 5192813.611956 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | net_seed1337 | 0.038283 | 39 | 0 | 0.018619 | 5228831.212152 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | net_seed2024 | 0.040603 | 39 | 0 | 0.021513 | 5230249.212173 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | net_seed7 | 0.042368 | 39 | 0 | 0.021898 | 5221093.612115 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | backface | 0.001540 | 39 | 0 | 0.001649 | 5711206.014134 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | lookup | 0.450718 | 39 | 0 | 0.083639 | 5608179.613736 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | margin | 0.031434 | 39 | 0 | 0.033969 | 5629283.613767 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | measured | 0.346680 | 39 | 0 | 0.034188 | 5613138.813751 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | net_seed1337 | 0.041561 | 39 | 0 | 0.019426 | 5623368.813861 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | net_seed2024 | 0.049289 | 39 | 0 | 0.019426 | 5623690.013842 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | net_seed7 | 0.040758 | 39 | 0 | 0.020270 | 5624330.013863 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | backface | 0.003650 | 39 | 0 | 0.002427 | 4661356.008015 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | lookup | 0.488055 | 39 | 0 | 0.106335 | 4607930.407733 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | margin | 0.026128 | 39 | 0 | 0.020408 | 4636239.207885 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | measured | 0.286517 | 39 | 0 | 0.037862 | 4613847.607744 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | net_seed1337 | 0.039344 | 39 | 0 | 0.015982 | 4634967.607918 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | net_seed2024 | 0.036066 | 39 | 0 | 0.016548 | 4633468.807898 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | net_seed7 | 0.039344 | 39 | 0 | 0.015521 | 4635366.807920 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | backface | 0.001815 | 39 | 0 | 0.001698 | 4783811.613016 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | lookup | 0.273128 | 39 | 0 | 0.057348 | 4695921.612603 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | margin | 0.043478 | 39 | 0 | 0.040747 | 4716816.812652 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | measured | 0.230885 | 39 | 0 | 0.057348 | 4701690.812611 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | net_seed1337 | 0.066879 | 39 | 0 | 0.057348 | 4716196.812678 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | net_seed2024 | 0.058011 | 39 | 0 | 0.057348 | 4716042.012688 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | net_seed7 | 0.059066 | 39 | 0 | 0.057348 | 4715328.012658 |
| thin_84d49dc0a9214b17ad48eda985f80dea | backface | 0.004992 | 39 | 0 | 0.001597 | 4912689.610551 |
| thin_84d49dc0a9214b17ad48eda985f80dea | lookup | 0.765363 | 39 | 0 | 0.152431 | 4815966.010066 |
| thin_84d49dc0a9214b17ad48eda985f80dea | margin | 0.158730 | 39 | 0 | 0.033661 | 4852062.410329 |
| thin_84d49dc0a9214b17ad48eda985f80dea | measured | 0.538168 | 39 | 0 | 0.053147 | 4829375.610205 |
| thin_84d49dc0a9214b17ad48eda985f80dea | net_seed1337 | 0.216450 | 39 | 0 | 0.032258 | 4847292.010311 |
| thin_84d49dc0a9214b17ad48eda985f80dea | net_seed2024 | 0.251082 | 39 | 0 | 0.033661 | 4846994.410354 |
| thin_84d49dc0a9214b17ad48eda985f80dea | net_seed7 | 0.251082 | 39 | 0 | 0.031148 | 4848802.810340 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | backface | 0.005831 | 39 | 0 | 0.003344 | 4554058.018721 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | lookup | 0.335000 | 39 | 0 | 0.057751 | 4397716.415460 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | margin | 0.039568 | 39 | 0 | 0.022284 | 4478372.017110 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | measured | 0.335000 | 39 | 0 | 0.054313 | 4406227.215645 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | net_seed1337 | 0.035714 | 39 | 0 | 0.033333 | 4438699.616163 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | net_seed2024 | 0.035714 | 39 | 0 | 0.027119 | 4437184.016236 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | net_seed7 | 0.031034 | 39 | 0 | 0.033333 | 4449022.816330 |
| thin_de99909c8ede482dbd0e081936c97247 | backface | 0.002703 | 39 | 0 | 0.001919 | 4057732.807379 |
| thin_de99909c8ede482dbd0e081936c97247 | lookup | 0.327044 | 39 | 0 | 0.115385 | 4005777.206992 |
| thin_de99909c8ede482dbd0e081936c97247 | margin | 0.098246 | 39 | 0 | 0.113402 | 4035782.007293 |
| thin_de99909c8ede482dbd0e081936c97247 | measured | 0.305031 | 39 | 0 | 0.051056 | 4002468.807020 |
| thin_de99909c8ede482dbd0e081936c97247 | net_seed1337 | 0.041872 | 39 | 0 | 0.037433 | 4030461.207218 |
| thin_de99909c8ede482dbd0e081936c97247 | net_seed2024 | 0.058824 | 39 | 0 | 0.045455 | 4021675.207145 |
| thin_de99909c8ede482dbd0e081936c97247 | net_seed7 | 0.044586 | 39 | 0 | 0.037433 | 4026964.407188 |

## Arm bytes of the entry trees (not charged; rows that built a tree only; the shared full tree is not counted)

| mesh | entry-tree bytes by arm |
|---|---|
| high_depth_complexity | backface 334960, lookup 259576, margin 277184, measured 260040, net_seed1337 207168, net_seed2024 201216, net_seed7 204096 |
| elongated_diagonal | backface 535016, lookup 495352, margin 460136, measured 479200, net_seed1337 468728, net_seed2024 463872, net_seed7 468808 |
| curved_torus | backface 1477704, lookup 1252428, margin 1254024, measured 1250308, net_seed1337 1333908, net_seed2024 1320396, net_seed7 1337932 |
| architecture_31ef4e67a388429398846816a0556d7e | backface 4061272, lookup 2912400, margin 3705540, measured 2924648, net_seed1337 3075788, net_seed2024 3107420, net_seed7 3112012 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | backface 10869164, lookup 7763340, margin 9682440, measured 7749972, net_seed1337 8560304, net_seed2024 8398120, net_seed7 8390256 |
| architecture_845816d6493147fab7a884d74c22c69b | backface 26314376, lookup 11203564, margin 23375164, measured 11372288, net_seed1337 12053968, net_seed2024 12166236, net_seed7 12197036 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | backface 69608516, lookup 23516948, margin 62752296, measured 24357084, net_seed1337 30278724, net_seed2024 30545252, net_seed7 31093728 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | backface 18701128, lookup 8800104, margin 17178884, measured 9151992, net_seed1337 9534016, net_seed2024 9247436, net_seed7 9302400 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | backface 7204680, lookup 6314104, margin 6705656, measured 6306092, net_seed1337 6350416, net_seed2024 6274920, net_seed7 6399504 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | backface 140953964, lookup 46527252, margin 121352952, measured 49437144, net_seed1337 46826780, net_seed2024 46807916, net_seed7 46751916 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | backface 182437300, lookup 64720624, margin 125482656, measured 67701304, net_seed1337 73815124, net_seed2024 73710416, net_seed7 72827976 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | backface 34175764, lookup 25447200, margin 30833176, measured 25541028, net_seed1337 26693336, net_seed2024 26938960, net_seed7 26403956 |
| interior_64566aa3646e4b5e87ec45e7e2775def | backface 28791888, lookup 16393052, margin 25695500, measured 16674484, net_seed1337 18025484, net_seed2024 17825220, net_seed7 17885468 |
| interior_660b7c0022424891b548547bdd530ac9 | backface 177727844, lookup 18454048, margin 163201612, measured 23123120, net_seed1337 28962708, net_seed2024 28496500, net_seed7 26847848 |
| interior_8160094ef724462d80ad46660461f5d1 | backface 53260360, lookup 23105864, margin 45879928, measured 22960836, net_seed1337 30422280, net_seed2024 30745276, net_seed7 30634028 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | backface 69469564, lookup 48256956, margin 64647928, measured 48321460, net_seed1337 51463172, net_seed2024 51380836, net_seed7 51712424 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | backface 42247340, lookup 34188776, margin 37786908, measured 34171312, net_seed1337 35576424, net_seed2024 35550660, net_seed7 35314604 |
| interior_e6113364a9ce4495876a15af3e021606 | backface 27949064, lookup 14634112, margin 22811388, measured 15425060, net_seed1337 17918256, net_seed2024 17878016, net_seed7 18024668 |
| interior_f910a53a1f674b089d01d3b382efc6dc | backface 141985380, lookup 78905244, margin 124863696, measured 80415608, net_seed1337 91715544, net_seed2024 92390320, net_seed7 90182284 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | backface 3910352, lookup 3140720, margin 3304104, measured 3162920, net_seed1337 3408440, net_seed2024 3383880, net_seed7 3386416 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | backface 2803496, lookup 865736, margin 1875808, measured 930904, net_seed1337 898904, net_seed2024 876064, net_seed7 885840 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | backface 1312332, lookup 1075700, margin 1125100, measured 1053168, net_seed1337 1118180, net_seed2024 1110888, net_seed7 1075624 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | backface 7511996, lookup 6250288, margin 6758528, measured 6246544, net_seed1337 6583344, net_seed2024 6498232, net_seed7 6504008 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | backface 1705856, lookup 1121176, margin 1458268, measured 1162000, net_seed1337 1226024, net_seed2024 1213924, net_seed7 1229284 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | backface 1227672, lookup 994760, margin 1125760, measured 991236, net_seed1337 1011980, net_seed2024 1026868, net_seed7 1028916 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | backface 5348608, lookup 3259392, margin 5348608, measured 3326292, net_seed1337 5348608, net_seed2024 5348608, net_seed7 5348608 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | backface 1171444, lookup 842064, margin 990412, measured 874072, net_seed1337 920868, net_seed2024 922752, net_seed7 905584 |
| organic_1cbaa543782c4a23ba09c5535653065d | backface 138939624, lookup 111010872, margin 130279536, measured 112099168, net_seed1337 128206888, net_seed2024 126277612, net_seed7 126773116 |
| organic_296e93b26e944102abf8f547a6fd68e3 | backface 155999980, lookup 110857416, margin 134166936, measured 109796560, net_seed1337 124351792, net_seed2024 126170576, net_seed7 125144440 |
| organic_5b4bf0763aee4e0485003526193bd5fb | backface 18870476, lookup 14486836, margin 15739432, measured 14706916, net_seed1337 15599848, net_seed2024 15686368, net_seed7 15498668 |
| organic_6fb9ded6d2694346abd221051987707f | backface 26060152, lookup 15970560, margin 26060152, measured 16310048, net_seed1337 26060152, net_seed2024 26060152, net_seed7 26060152 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | backface 213449452, lookup 163854364, margin 196064136, measured 166585176, net_seed1337 191509952, net_seed2024 190241408, net_seed7 190849720 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | backface 104679772, lookup 50311612, margin 92845356, measured 50332676, net_seed1337 57466516, net_seed2024 54604808, net_seed7 55063404 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | backface 181672304, lookup 131475216, margin 154576476, measured 133924992, net_seed1337 148967236, net_seed2024 150691688, net_seed7 149626752 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | backface 93984996, lookup 76534764, margin 85089860, measured 77719508, net_seed1337 83287924, net_seed2024 83180340, net_seed7 83830252 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | backface 14402944, lookup 11977088, margin 13133440, measured 11950872, net_seed1337 12143552, net_seed2024 12231292, net_seed7 12247220 |
| thin_84d49dc0a9214b17ad48eda985f80dea | backface 153971576, lookup 120278928, margin 129270556, measured 123726068, net_seed1337 128793864, net_seed2024 127848912, net_seed7 128305788 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | backface 19055684, lookup 13463452, margin 17003160, measured 13579188, net_seed1337 14976960, net_seed2024 14545828, net_seed7 15365380 |
| thin_de99909c8ede482dbd0e081936c97247 | backface 4212824, lookup 2869276, margin 3876660, measured 2893768, net_seed1337 3414868, net_seed2024 3217916, net_seed7 3292792 |

## What this does not say

- Counted cost only. Nothing is timed. The label seconds are wall-clock under the machine's load and feed the skip rule alone.
- Camera rays only. Shadow and reflection rays start outside the balls and are not covered.
- The 96 trees per mesh and their fallback tree are not charged; the arm bytes count the entry trees that built a tree, not the shared full tree, and are reported only.
- Tree size, not culling: at shells 2, 4 and 8 the frustum clips nothing. The normal-cone row uses the exact eye and reports no hole share.
- The network's interleaved rows were part of its training.
- Not measured: break-even rays against default SAH, near shells 0.4, 0.6 and 1 (served by the fallback), and a full-tree baseline for the path cost, which is a raw sum.
- The entry lookup and the swap of a tree on leaving a ball are not timed (no per-exit cost).
- Stress poses sit at 0.9 x the ball radius only; rim poses between 0.9 and 1.0 are not sampled.
- A demoted gated mesh is treated as open and reported beside the gate; a mesh beside the gate has no labels and no network.
- Quick runs measure curved_torus only, with 16 directions per shell, and are never a verdict.
