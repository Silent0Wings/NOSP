# 93_pooled_gpu_draw - gate summary (full run)

gate: for the median over idea 89's 35 gated meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of idea 89's network arm / that of its exact back-face arm, the median over the meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions, resampled jointly across the meshes, < 1, with two draws of one mesh never timed back to back. A pooled A/A control, the median over the same meshes of two separate uploads of the full mesh, must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if fewer than 35 meshes are drawn, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED.

Gate declared 2026-11-11 by the owner (round 43), before any code or run (plan_pooled_gpu_draw.md section 2).

Decision: PASS (every run must satisfy median_ratio_vs_backface < 1 and ci_upper_vs_backface < 1: 1/1 pass).

| pooled statistic over the meshes | median | CI lower | CI upper | half-width |
|---|---:|---:|---:|---:|
| net / back-face, worst seed per mesh (gated) | 0.9818 | 0.9792 | 0.9853 | 0.301 % |
| A/A full_b / full (control) | 0.9999 | 0.9997 | 1.0001 | 0.023 % |
| net / full, worst seed (reported) | 0.9439 | 0.9397 | 0.9504 | 0.537 % |
| back-face / full (reported) | 0.9827 | 0.9787 | 0.9843 | 0.280 % |
| net / back-face without the 4 hole meshes (reported) | 0.9548 | 0.9494 | 0.9624 | 0.651 % |

35 meshes; CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the meshes (10000 resamples, seed 20261109). N = 512 draws per query, order seed 20261123.

## Per mesh (reported, never gated)

| mesh | triangles | net/back-face (worst seed) | CI upper | A/A ratio | A/A half-width | over idea 89's hole limit |
|---|---:|---:|---:|---:|---:|---|
| high_depth_complexity | 192 | 0.9943 | 1.0027 | 0.9968 | 0.507 % | yes |
| elongated_diagonal | 260 | 1.0036 | 1.0104 | 0.9973 | 0.665 % | no |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 576 | 1.0023 | 1.0084 | 0.9997 | 0.748 % | no |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | 584 | 1.0006 | 1.0067 | 0.9973 | 0.520 % | yes |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | 648 | 0.9991 | 1.0046 | 1.0040 | 0.509 % | no |
| curved_torus | 768 | 1.0008 | 1.0060 | 0.9994 | 0.519 % | no |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | 892 | 0.9965 | 1.0002 | 1.0000 | 0.499 % | yes |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 1296 | 1.0042 | 1.0131 | 0.9995 | 0.457 % | no |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 1864 | 0.9959 | 1.0037 | 1.0035 | 0.674 % | no |
| thin_de99909c8ede482dbd0e081936c97247 | 2000 | 0.9947 | 1.0001 | 1.0010 | 0.503 % | no |
| architecture_31ef4e67a388429398846816a0556d7e | 2064 | 0.9926 | 0.9981 | 1.0000 | 0.410 % | yes |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 2276 | 1.0000 | 1.0000 | 1.0028 | 0.965 % | no |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 3008 | 0.9880 | 0.9931 | 0.9989 | 0.373 % | no |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | 3184 | 0.9958 | 1.0017 | 0.9960 | 0.392 % | no |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | 4950 | 0.9818 | 0.9853 | 0.9979 | 0.372 % | no |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 6208 | 0.9876 | 0.9924 | 0.9983 | 0.421 % | no |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | 7998 | 0.9548 | 0.9616 | 1.0002 | 0.389 % | no |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | 8970 | 0.9734 | 0.9779 | 1.0002 | 0.332 % | no |
| organic_6fb9ded6d2694346abd221051987707f | 11440 | 1.0000 | 1.0000 | 1.0011 | 0.277 % | no |
| interior_64566aa3646e4b5e87ec45e7e2775def | 11757 | 0.9224 | 0.9298 | 0.9981 | 0.417 % | no |
| architecture_845816d6493147fab7a884d74c22c69b | 12920 | 0.8803 | 0.8867 | 1.0015 | 0.285 % | no |
| interior_e6113364a9ce4495876a15af3e021606 | 13518 | 0.8974 | 0.9044 | 0.9994 | 0.182 % | no |
| interior_c58a848ec15f4179a6258bac5a922ed1 | 18616 | 0.8802 | 0.8932 | 1.0002 | 0.053 % | no |
| interior_8160094ef724462d80ad46660461f5d1 | 25292 | 0.6791 | 0.6906 | 0.9999 | 0.029 % | no |
| interior_c2651a434cff49e0a2e41a3828d38a89 | 30902 | 0.9908 | 0.9950 | 0.9998 | 0.044 % | no |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 32462 | 0.5644 | 0.5792 | 1.0001 | 0.027 % | no |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 43420 | 0.8708 | 0.8791 | 1.0000 | 0.017 % | no |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | 48716 | 0.6214 | 0.6400 | 0.9998 | 0.041 % | no |
| organic_1cbaa543782c4a23ba09c5535653065d | 57174 | 0.9356 | 0.9392 | 0.9999 | 0.035 % | no |
| clutter_6a7665623afa428a9cbed7e9187cb86d | 60591 | 0.3402 | 0.3442 | 1.0001 | 0.018 % | no |
| interior_f910a53a1f674b089d01d3b382efc6dc | 60861 | 0.7129 | 0.7226 | 1.0004 | 0.031 % | no |
| thin_84d49dc0a9214b17ad48eda985f80dea | 73598 | 0.7973 | 0.8175 | 1.0000 | 0.050 % | no |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | 81067 | 0.4825 | 0.4908 | 0.9995 | 0.057 % | no |
| interior_660b7c0022424891b548547bdd530ac9 | 83212 | 0.1534 | 0.1579 | 1.0001 | 0.063 % | no |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 86328 | 0.8233 | 0.8325 | 0.9998 | 0.073 % | no |

Meshes with a worst-seed ratio below 1: 28 of 35.

## What this does not say

- A pooled median says the typical mesh draws faster; it does not say every mesh does.
- Idea 89's hole limit (10 %) is not gated here; 4 meshes are over it: architecture_31ef4e67a388429398846816a0556d7e, high_depth_complexity, lowpoly_9668b2004b8847b28232eab6d1f22068, lowpoly_da4100e56b114cc6bacb5d4c4b85f188. A claim built on this idea names them.
- Idea 92's reported median was seen before this gate: a confirmation on fresh timing, not a blind test.
- As idea 92: one laptop and GPU model, the default material, a fixed 1024 x 1024 target, hot buffers.
- Quick runs measure the cheapest gated mesh with one seed and 3 timed rounds, and are never a verdict.
