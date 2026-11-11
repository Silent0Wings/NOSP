# 81_root_bvh_time_wider - gate summary (full run)

gate: for every mesh in the pre-listed set of 26 meshes (the meshes of ideas 75 and 78, other than idea 80's four, whose recorded counted pick / default SAH is below 0.98), on the held-out unseen directions (cap_holdout): pooled median traversal time of the per-view pick / pooled median traversal time of the default SAH tree < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

Gate declared before any code or run (plan_root_bvh_timing_sweep.md section 2).

| unit | category | pick/SAH | CI upper | pick/plain | CI upper | counted pick/SAH | A/A ratio | A/A half-width | gate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| architecture_db92d31d66a24188a6ce2edf806f36a8 | architecture | 0.1328 | 0.1386 | 0.9599 | 0.9638 | 0.1185 | 1.0012 | 0.138 % | pass |
| clutter_ddc4513b011945ca996952bd1ff3204a | clutter | 0.7340 | 0.7391 | 0.9855 | 0.9899 | 0.7380 | 1.0001 | 0.106 % | pass |
| architecture_d541383370f147bfbbd4930152b15c14 | architecture | 0.7722 | 0.7755 | 0.9814 | 0.9871 | 0.7818 | 1.0003 | 0.101 % | pass |
| clutter_17364d5099134979b6e54df14195d851 | clutter | 0.8046 | 0.8185 | 0.9704 | 0.9726 | 0.8123 | 1.0002 | 0.152 % | pass |
| interior_8160094ef724462d80ad46660461f5d1 | interior | 0.8253 | 0.8349 | 0.8854 | 0.8928 | 0.7809 | 1.0001 | 0.061 % | pass |
| architecture_870f1367c3bd4f5fb2256513cd40402f | architecture | 0.9069 | 0.9118 | 0.9753 | 0.9788 | 0.8885 | 1.0002 | 0.151 % | pass |
| clutter_1060361948a049489e30ecfd98d0fcb0 | clutter | 0.9123 | 0.9197 | 0.9230 | 0.9298 | 0.8618 | 0.9990 | 0.322 % | pass |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | interior | 0.9136 | 0.9243 | 0.9246 | 0.9377 | 0.8902 | 1.0002 | 0.071 % | pass |
| thin_de99909c8ede482dbd0e081936c97247 | thin | 0.9272 | 0.9328 | 0.9310 | 0.9361 | 0.8897 | 1.0004 | 0.073 % | pass |
| organic_fa01dd548d3e4164bce483005d5c1f49 | organic | 0.9351 | 0.9398 | 0.9800 | 0.9841 | 0.9196 | 0.9993 | 0.250 % | pass |
| interior_e6113364a9ce4495876a15af3e021606 | interior | 0.9494 | 0.9518 | 0.9653 | 0.9677 | 0.9416 | 0.9999 | 0.074 % | pass |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | organic | 0.9518 | 0.9542 | 0.9941 | 0.9962 | 0.9415 | 1.0006 | 0.128 % | pass |
| curved_torus | test-mesh | 0.9523 | 0.9540 | 0.9982 | 0.9994 | 0.9530 | 0.9991 | 0.112 % | pass |
| uneven_detail_scene | generated | 0.9541 | 0.9561 | 1.0015 | 1.0027 | 0.9331 | 1.0000 | 0.069 % | pass |
| high_depth_complexity | test-mesh | 0.9574 | 0.9636 | 0.9477 | 0.9520 | 0.9443 | 1.0011 | 0.212 % | pass |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | organic | 0.9604 | 0.9626 | 0.9842 | 0.9876 | 0.9557 | 1.0006 | 0.163 % | pass |
| interior_64566aa3646e4b5e87ec45e7e2775def | interior | 0.9606 | 0.9685 | 0.9806 | 0.9869 | 0.9403 | 1.0002 | 0.090 % | pass |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | clutter | 0.9609 | 0.9625 | 0.9984 | 0.9999 | 0.9653 | 0.9998 | 0.071 % | pass |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | architecture | 0.9616 | 0.9634 | 0.9973 | 0.9990 | 0.9548 | 1.0004 | 0.084 % | pass |
| suzane_lvl_1 | test-mesh | 0.9640 | 0.9688 | 0.9957 | 0.9986 | 0.9439 | 0.9999 | 0.056 % | pass |
| thin_5c833c5c09034a46b928f6fbef3f9999 | thin | 0.9706 | 0.9729 | 0.9850 | 0.9886 | 0.9555 | 1.0002 | 0.113 % | pass |
| thin_718f759b61924936997ef0dc0ba0d7a2 | thin | 0.9710 | 0.9731 | 0.9931 | 0.9957 | 0.9613 | 1.0023 | 0.291 % | pass |
| thin_84d49dc0a9214b17ad48eda985f80dea | thin | 0.9771 | 0.9790 | 0.9970 | 0.9987 | 0.9780 | 0.9999 | 0.152 % | pass |
| lowpoly_9750bf6006a340988972e718f2c262f7 | lowpoly | 0.9774 | 0.9834 | 0.9822 | 0.9866 | 0.9372 | 0.9998 | 0.080 % | pass |
| lowpoly_c789ae2785584256873929f3fd2621a2 | lowpoly | 0.9787 | 0.9805 | 0.9862 | 0.9887 | 0.9651 | 0.9994 | 0.112 % | pass |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | lowpoly | 0.9855 | 0.9899 | 0.9982 | 1.0022 | 0.9731 | 0.9992 | 0.163 % | pass |

## Cost of the pick and counted against time (reported, not gated)

| unit | Pearson r | median joined build ms | usable trees MB | picked trees MB | distinct picked | rejected picks | pick ns/ray | break-even rays vs SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| architecture_db92d31d66a24188a6ce2edf806f36a8 | 0.999 | 59.04 | 159.04 | 14.68 | 6 | 0 | 258.75 | 34952 |
| clutter_ddc4513b011945ca996952bd1ff3204a | 0.994 | 14.14 | 65.98 | 7.06 | 12 | 51 | 304.23 | 128261 |
| architecture_d541383370f147bfbbd4930152b15c14 | 0.995 | 7.12 | 32.34 | 1.26 | 4 | 77 | 229.00 | 105365 |
| clutter_17364d5099134979b6e54df14195d851 | 0.985 | 31.42 | 197.94 | 4.13 | 3 | 0 | 216.16 | 598682 |
| interior_8160094ef724462d80ad46660461f5d1 | 0.997 | 16.34 | 52.59 | 5.46 | 8 | 0 | 90.93 | 848728 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 0.989 | 22.21 | 90.32 | 18.04 | 20 | 3 | 157.90 | 1369727 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 0.975 | 1.77 | 11.07 | 1.09 | 13 | 0 | 62.45 | 294354 |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | 0.988 | 33.72 | 125.85 | 14.94 | 12 | 0 | 113.83 | 3131750 |
| thin_de99909c8ede482dbd0e081936c97247 | 0.988 | 1.37 | 6.34 | 0.33 | 6 | 0 | 49.59 | 352908 |
| organic_fa01dd548d3e4164bce483005d5c1f49 | 0.973 | 15.33 | 77.04 | 12.19 | 19 | 8 | 103.22 | 2141357 |
| interior_e6113364a9ce4495876a15af3e021606 | 0.971 | 8.54 | 41.74 | 0.75 | 2 | 0 | 167.50 | 957215 |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | 0.973 | 8.04 | 38.97 | 4.13 | 12 | 65 | 109.72 | 1448072 |
| curved_torus | 0.985 | 0.38 | 2.71 | 0.02 | 1 | 104 | 99.62 | 75955 |
| uneven_detail_scene | 0.975 | 4.02 | 6.54 | 0.00 | 0 | 216 | 99.75 | 836776 |
| high_depth_complexity | 0.985 | 0.08 | 0.83 | 0.03 | 4 | 0 | 68.65 | 25572 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 0.972 | 59.05 | 266.59 | 88.04 | 36 | 5 | 178.28 | 8031291 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 0.940 | 8.26 | 26.91 | 1.00 | 3 | 103 | 96.18 | 2091961 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 0.972 | 10.32 | 41.24 | 2.24 | 5 | 42 | 160.76 | 1575630 |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | 0.983 | 19.24 | 96.63 | 12.38 | 15 | 85 | 126.28 | 3810314 |
| suzane_lvl_1 | 0.975 | 2.29 | 12.96 | 1.23 | 11 | 45 | 110.48 | 555010 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 0.961 | 30.98 | 145.37 | 35.39 | 28 | 2 | 119.43 | 8559959 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 0.971 | 3.71 | 20.62 | 2.40 | 14 | 46 | 123.29 | 1007308 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 0.942 | 48.18 | 263.87 | 35.57 | 17 | 5 | 127.21 | 16194227 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.967 | 0.33 | 1.98 | 0.15 | 9 | 0 | 51.31 | 279781 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 0.959 | 1.35 | 7.33 | 0.71 | 12 | 54 | 97.97 | 634424 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.916 | 1.06 | 5.30 | 0.25 | 5 | 7 | 57.92 | 1239766 |

Traversal only, one thread, one laptop. Trees are prebuilt and builds are outside every timed loop.
