# 94_pooled_culled_wide_tree - gate summary (full run)

gate: for the median over idea 89's 35 gated meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median traversal time of a tinybvh BVH8_CPU over idea 89's network-arm kept triangles of each view's entry / that of a BVH8_CPU over the full mesh, the median over the meshes < 1, and the upper end of its 95 % whole-direction bootstrap CI (10000 resamples, seed 20261109), resampled jointly across the meshes, < 1, with every arm traced from its own tree object and two arms of one tree never timed back to back. A pooled A/A control (the median over the meshes of full8_b / full8, the same statistic) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, or if fewer than 35 meshes are timed, the verdict is INCOMPLETE, recorded BLOCKED.

Gate declared 2026-11-12 by the owner (round 44, in the goal), before any code or run (plan_pooled_culled_wide_tree.md section 2).

Decision: PASS (every run must satisfy median_ratio_vs_full8 < 1 and ci_upper_vs_full8 < 1: 1/1 pass).

| pooled statistic over the meshes | median | CI lower | CI upper | half-width |
|---|---:|---:|---:|---:|
| net8 / full8, worst seed per mesh (gated) | 0.9935 | 0.9922 | 0.9948 | 0.128 % |
| A/A full8_b / full8 (control) | 1.0000 | 0.9998 | 1.0004 | 0.033 % |
| back8 / full8 (reported) | 0.9963 | 0.9952 | 0.9971 | 0.093 % |
| net8 / back8, worst seed (reported) | 0.9966 | 0.9962 | 0.9980 | 0.089 % |
| net8 / full8 without the 4 hole meshes (reported) | 0.9935 | 0.9922 | 0.9948 | 0.128 % |

35 meshes; CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the meshes (10000 resamples, seed 20261109). 64 x 64 rays, order seed 20261124.

## Per mesh (reported, never gated)

| mesh | triangles | net8/full8 (worst seed) | CI upper | A/A ratio | A/A half-width | back8/full8 | hole share (worst seed) |
|---|---:|---:|---:|---:|---:|---:|---:|
| high_depth_complexity | 192 | 0.9702 | 0.9749 | 0.9976 | 0.311 % | 0.9982 | 0.1411 |
| elongated_diagonal | 260 | 0.9893 | 0.9965 | 0.9988 | 0.128 % | 0.9929 | 0.0853 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 576 | 0.9942 | 0.9955 | 0.9998 | 0.055 % | 0.9963 | 0.0474 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | 584 | 0.9879 | 0.9901 | 1.0009 | 0.235 % | 0.9932 | 0.1033 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | 648 | 0.9890 | 0.9956 | 0.9996 | 0.103 % | 0.9940 | 0.0787 |
| curved_torus | 768 | 0.9791 | 0.9843 | 1.0026 | 0.430 % | 0.9815 | 0.0404 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | 892 | 0.9989 | 1.0068 | 1.0024 | 0.262 % | 0.9987 | 0.1151 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 1296 | 0.9977 | 0.9992 | 0.9978 | 0.137 % | 0.9977 | 0.0103 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 1864 | 1.0002 | 1.0056 | 1.0021 | 0.617 % | 0.9992 | 0.0293 |
| thin_de99909c8ede482dbd0e081936c97247 | 2000 | 0.9935 | 0.9952 | 1.0016 | 0.185 % | 0.9990 | 0.0487 |
| architecture_31ef4e67a388429398846816a0556d7e | 2064 | 0.9987 | 0.9999 | 1.0038 | 0.193 % | 0.9988 | 0.1250 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 2276 | 1.0081 | 1.0144 | 0.9995 | 0.076 % | 1.0081 | 0.0000 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 3008 | 0.9903 | 0.9917 | 1.0001 | 0.061 % | 0.9996 | 0.0987 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | 3184 | 0.9925 | 0.9995 | 1.0011 | 0.226 % | 0.9970 | 0.0378 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | 4950 | 0.9746 | 0.9786 | 1.0013 | 0.291 % | 0.9846 | 0.0516 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 6208 | 0.9973 | 1.0018 | 0.9996 | 0.080 % | 0.9983 | 0.0582 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | 7998 | 1.0015 | 1.0036 | 1.0015 | 0.172 % | 1.0006 | 0.0250 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | 8970 | 0.9792 | 0.9827 | 1.0021 | 0.199 % | 0.9848 | 0.0256 |
| organic_6fb9ded6d2694346abd221051987707f | 11440 | 1.0010 | 1.0017 | 1.0003 | 0.054 % | 1.0010 | 0.0000 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 11757 | 1.0041 | 1.0148 | 1.0008 | 0.117 % | 0.9929 | 0.0396 |
| architecture_845816d6493147fab7a884d74c22c69b | 12920 | 0.9816 | 0.9863 | 0.9991 | 0.573 % | 0.9858 | 0.0306 |
| interior_e6113364a9ce4495876a15af3e021606 | 13518 | 0.9810 | 0.9845 | 0.9984 | 0.276 % | 0.9882 | 0.0606 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | 18616 | 0.9920 | 0.9929 | 0.9998 | 0.160 % | 0.9950 | 0.0497 |
| interior_8160094ef724462d80ad46660461f5d1 | 25292 | 1.0022 | 1.0052 | 1.0011 | 0.190 % | 0.9957 | 0.0143 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | 30902 | 0.9818 | 0.9841 | 1.0008 | 0.161 % | 0.9880 | 0.0397 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 32462 | 0.9959 | 0.9985 | 0.9988 | 0.188 % | 0.9980 | 0.0231 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 43420 | 0.9941 | 0.9953 | 1.0002 | 0.117 % | 0.9976 | 0.0251 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | 48716 | 0.9766 | 0.9790 | 0.9994 | 0.196 % | 0.9843 | 0.0311 |
| organic_1cbaa543782c4a23ba09c5535653065d | 57174 | 0.9880 | 0.9896 | 0.9998 | 0.116 % | 0.9909 | 0.0443 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | 60591 | 0.9870 | 0.9891 | 0.9999 | 0.075 % | 0.9980 | 0.0279 |
| interior_f910a53a1f674b089d01d3b382efc6dc | 60861 | 0.9993 | 1.0019 | 1.0000 | 0.089 % | 0.9949 | 0.0114 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 73598 | 0.9963 | 0.9988 | 0.9996 | 0.200 % | 1.0013 | 0.0776 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | 81067 | 0.9793 | 0.9807 | 0.9991 | 0.100 % | 0.9893 | 0.0059 |
| interior_660b7c0022424891b548547bdd530ac9 | 83212 | 0.9990 | 1.0026 | 1.0013 | 0.180 % | 0.9901 | 0.0115 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 86328 | 0.9941 | 1.0023 | 0.9980 | 0.507 % | 0.9995 | 0.0268 |

Meshes with a worst-seed ratio below 1: 29 of 35.

## What this does not say

- A pooled median says the typical mesh traces faster; it does not say every mesh does.
- Idea 89's hole limit (10 %) is not gated here; 4 meshes are over it: architecture_31ef4e67a388429398846816a0556d7e, high_depth_complexity, lowpoly_9668b2004b8847b28232eab6d1f22068, lowpoly_da4100e56b114cc6bacb5d4c4b85f188. A claim built on this idea names them.
- Idea 91's reported median was seen before this gate: a confirmation on fresh timing, not a blind test.
- As idea 91: one laptop, one thread, AVX2; kept meshes are built per ball offline, tree switching is not timed.
- Quick runs time the cheapest gated mesh with one seed and 5 timed rounds, and are never a verdict.
