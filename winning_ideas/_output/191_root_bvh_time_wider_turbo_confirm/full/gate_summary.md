# Idea 191: winner 81 re-timed in Turbo (full run)

Verdict: PASS. every mesh must satisfy ratio_vs_sah < 1 and ci_upper_vs_sah < 1: 26/26 pass
Power plan read by the flow: Turbo. 81's record was read in Performance.
Gate: for every mesh in the pre-listed set of 26 meshes (the meshes of ideas 75 and 78, other than idea 80's four, whose recorded counted pick / default SAH is below 0.98), on the held-out unseen directions (cap_holdout): pooled median traversal time of the per-view pick / pooled median traversal time of the default SAH tree < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.
Units passing: 26 of 26.

## Turbo against 81's record, per mesh

| mesh | triangles | Turbo pick / SAH | Turbo faster by | Turbo 95 % upper end | mesh passes | record pick / SAH (Performance) | record 95 % upper end | kNN fit and predict per view, ms (81's record, Performance; reported, never gated) |
|---|---:|---:|---:|---:|---|---:|---:|---:|
| high_depth_complexity | 192 | 0.9552 | 4.5 % faster | 0.9625 | yes | 0.9574 | 0.9636 | 0.0905 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 576 | 0.9782 | 2.2 % faster | 0.9843 | yes | 0.9774 | 0.9834 | 0.0845 |
| curved_torus | 768 | 0.9531 | 4.7 % faster | 0.9550 | yes | 0.9523 | 0.9540 | 0.0916 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 1864 | 0.9856 | 1.4 % faster | 0.9905 | yes | 0.9855 | 0.9899 | 0.0903 |
| suzane_lvl_1 | 1968 | 0.9641 | 3.6 % faster | 0.9688 | yes | 0.9640 | 0.9688 | 0.0923 |
| thin_de99909c8ede482dbd0e081936c97247 | 2000 | 0.9272 | 7.3 % faster | 0.9333 | yes | 0.9272 | 0.9328 | 0.0960 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 2276 | 0.9788 | 2.1 % faster | 0.9807 | yes | 0.9787 | 0.9805 | 0.0894 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 3008 | 0.9119 | 8.8 % faster | 0.9184 | yes | 0.9123 | 0.9197 | 0.0865 |
| uneven_detail_scene | 5776 | 0.9452 | 5.5 % faster | 0.9478 | yes | 0.9541 | 0.9561 | 0.0857 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 6208 | 0.9703 | 3.0 % faster | 0.9724 | yes | 0.9710 | 0.9731 | 0.0884 |
| architecture_d541383370f147bfbbd4930152b15c14 | 10816 | 0.7722 | 22.8 % faster | 0.7755 | yes | 0.7722 | 0.7755 | 0.0890 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 11757 | 0.9593 | 4.1 % faster | 0.9668 | yes | 0.9606 | 0.9685 | 0.0888 |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | 13332 | 0.9520 | 4.8 % faster | 0.9549 | yes | 0.9518 | 0.9542 | 0.0825 |
| interior_e6113364a9ce4495876a15af3e021606 | 13518 | 0.9498 | 5.0 % faster | 0.9524 | yes | 0.9494 | 0.9518 | 0.0892 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 16062 | 0.9609 | 3.9 % faster | 0.9626 | yes | 0.9609 | 0.9625 | 0.1234 |
| clutter_ddc4513b011945ca996952bd1ff3204a | 20408 | 0.7342 | 26.6 % faster | 0.7394 | yes | 0.7340 | 0.7391 | 0.0838 |
| organic_fa01dd548d3e4164bce483005d5c1f49 | 24148 | 0.9360 | 6.4 % faster | 0.9407 | yes | 0.9351 | 0.9398 | 0.0958 |
| interior_8160094ef724462d80ad46660461f5d1 | 25292 | 0.8247 | 17.5 % faster | 0.8345 | yes | 0.8253 | 0.8349 | 0.0874 |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | 29561 | 0.9604 | 4.0 % faster | 0.9625 | yes | 0.9616 | 0.9634 | 0.0877 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 32462 | 0.9057 | 9.4 % faster | 0.9106 | yes | 0.9069 | 0.9118 | 0.0887 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 43420 | 0.9707 | 2.9 % faster | 0.9734 | yes | 0.9706 | 0.9729 | 0.0858 |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | 45114 | 0.9128 | 8.7 % faster | 0.9236 | yes | 0.9136 | 0.9243 | 0.0909 |
| clutter_17364d5099134979b6e54df14195d851 | 51120 | 0.8058 | 19.4 % faster | 0.8198 | yes | 0.8046 | 0.8185 | 0.0920 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 73598 | 0.9800 | 2.0 % faster | 0.9837 | yes | 0.9771 | 0.9790 | 0.1013 |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | 82574 | 0.1255 | 87.4 % faster | 0.1308 | yes | 0.1328 | 0.1386 | 0.0965 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 86328 | 0.9598 | 4.0 % faster | 0.9620 | yes | 0.9604 | 0.9626 | 0.0861 |

## A/A control (sah_b against sah)

| mesh | ratio | error from 1 | half-width | ok |
|---|---:|---:|---:|---|
| high_depth_complexity | 0.99772 | 0.00228 | 0.00251 | yes |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.99992 | 0.00008 | 0.00047 | yes |
| curved_torus | 0.99946 | 0.00054 | 0.00148 | yes |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.99899 | 0.00101 | 0.00276 | yes |
| suzane_lvl_1 | 1.00110 | 0.00110 | 0.00135 | yes |
| thin_de99909c8ede482dbd0e081936c97247 | 1.00019 | 0.00019 | 0.00056 | yes |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 0.99954 | 0.00046 | 0.00110 | yes |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 0.99989 | 0.00011 | 0.00086 | yes |
| uneven_detail_scene | 0.99936 | 0.00064 | 0.00098 | yes |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 0.99999 | 0.00001 | 0.00072 | yes |
| architecture_d541383370f147bfbbd4930152b15c14 | 0.99970 | 0.00030 | 0.00071 | yes |
| interior_64566aa3646e4b5e87ec45e7e2775def | 0.99992 | 0.00008 | 0.00114 | yes |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | 1.00012 | 0.00012 | 0.00085 | yes |
| interior_e6113364a9ce4495876a15af3e021606 | 1.00010 | 0.00010 | 0.00080 | yes |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 0.99977 | 0.00023 | 0.00135 | yes |
| clutter_ddc4513b011945ca996952bd1ff3204a | 1.00100 | 0.00100 | 0.00123 | yes |
| organic_fa01dd548d3e4164bce483005d5c1f49 | 1.00031 | 0.00031 | 0.00085 | yes |
| interior_8160094ef724462d80ad46660461f5d1 | 1.00008 | 0.00008 | 0.00071 | yes |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | 0.99957 | 0.00043 | 0.00128 | yes |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 0.99883 | 0.00117 | 0.00074 | yes |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 1.00010 | 0.00010 | 0.00069 | yes |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | 0.99971 | 0.00029 | 0.00127 | yes |
| clutter_17364d5099134979b6e54df14195d851 | 0.99996 | 0.00004 | 0.00057 | yes |
| thin_84d49dc0a9214b17ad48eda985f80dea | 0.99912 | 0.00088 | 0.00200 | yes |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | 0.99990 | 0.00010 | 0.00032 | yes |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 0.99941 | 0.00059 | 0.00088 | yes |

## Incomplete reasons

- none

Traversal only, one thread, one laptop. Trees are prebuilt and builds are outside every timed loop.
