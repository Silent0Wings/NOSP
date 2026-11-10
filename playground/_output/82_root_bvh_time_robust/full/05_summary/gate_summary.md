# 82_root_bvh_time_robust - gate summary (full run)

gate: for every configuration in the 20 configurations (bunny, dragon_res4, dragon_res3, crytek_sponza, each under three other arm-order seeds at 64 rays per side and under one seed at 32 and at 128 rays per side), on the held-out unseen directions (cap_holdout): pooled median traversal time of idea 75's per-view pick / pooled median traversal time of the default SAH tree < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the same two conditions against plain bvh-index. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 in every configuration; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

Gate declared before any code or run (plan_root_bvh_timing_sweep.md section 2).

| unit | category | pick/SAH | CI upper | pick/plain | CI upper | counted pick/SAH | A/A ratio | A/A half-width | gate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| crytek_sponza__seed1 | idea-80-mesh | 0.8108 | 0.8143 | 0.9653 | 0.9692 | 0.8452 | 0.9992 | 0.086 % | pass |
| crytek_sponza__seed2 | idea-80-mesh | 0.8114 | 0.8149 | 0.9647 | 0.9685 | 0.8452 | 1.0009 | 0.104 % | pass |
| crytek_sponza__seed3 | idea-80-mesh | 0.8124 | 0.8156 | 0.9660 | 0.9694 | 0.8452 | 0.9998 | 0.077 % | pass |
| crytek_sponza__rays32 | idea-80-mesh | 0.8149 | 0.8187 | 0.9653 | 0.9688 | 0.8449 | 1.0002 | 0.085 % | pass |
| crytek_sponza__rays128 | idea-80-mesh | 0.8169 | 0.8210 | 0.9663 | 0.9708 | 0.8453 | 1.0003 | 0.441 % | pass |
| dragon_res4__rays128 | idea-80-mesh | 0.9737 | 0.9764 | 0.9868 | 0.9885 | 0.9671 | 0.9997 | 0.062 % | pass |
| dragon_res4__seed3 | idea-80-mesh | 0.9767 | 0.9796 | 0.9867 | 0.9886 | 0.9672 | 0.9994 | 0.096 % | pass |
| dragon_res4__seed1 | idea-80-mesh | 0.9774 | 0.9802 | 0.9876 | 0.9894 | 0.9672 | 0.9998 | 0.075 % | pass |
| dragon_res4__seed2 | idea-80-mesh | 0.9776 | 0.9808 | 0.9881 | 0.9902 | 0.9672 | 0.9993 | 0.063 % | pass |
| bunny__rays128 | idea-80-mesh | 0.9778 | 0.9794 | 0.9820 | 0.9855 | 0.9744 | 0.9996 | 0.132 % | pass |
| dragon_res3__rays128 | idea-80-mesh | 0.9807 | 0.9828 | 0.9932 | 0.9956 | 0.9763 | 0.9995 | 0.096 % | pass |
| bunny__seed2 | idea-80-mesh | 0.9813 | 0.9833 | 0.9825 | 0.9864 | 0.9743 | 0.9996 | 0.097 % | pass |
| bunny__seed3 | idea-80-mesh | 0.9824 | 0.9844 | 0.9831 | 0.9869 | 0.9743 | 1.0006 | 0.074 % | pass |
| bunny__seed1 | idea-80-mesh | 0.9825 | 0.9844 | 0.9832 | 0.9873 | 0.9743 | 0.9996 | 0.068 % | pass |
| dragon_res3__seed3 | idea-80-mesh | 0.9829 | 0.9859 | 0.9948 | 0.9976 | 0.9761 | 1.0006 | 0.183 % | pass |
| dragon_res3__seed2 | idea-80-mesh | 0.9843 | 0.9868 | 0.9948 | 0.9968 | 0.9761 | 1.0008 | 0.151 % | pass |
| dragon_res3__seed1 | idea-80-mesh | 0.9851 | 0.9875 | 0.9949 | 0.9972 | 0.9761 | 1.0010 | 0.100 % | pass |
| dragon_res4__rays32 | idea-80-mesh | 0.9968 | 1.0005 | 0.9912 | 0.9942 | 0.9681 | 0.9997 | 0.124 % | fail |
| bunny__rays32 | idea-80-mesh | 0.9989 | 1.0022 | 0.9853 | 0.9894 | 0.9750 | 0.9998 | 0.110 % | fail |
| dragon_res3__rays32 | idea-80-mesh | 1.0000 | 1.0035 | 0.9987 | 1.0015 | 0.9765 | 1.0000 | 0.223 % | fail |

## Cost of the pick and counted against time (reported, not gated)

| unit | Pearson r | median joined build ms | usable trees MB | picked trees MB | distinct picked | rejected picks | pick ns/ray | break-even rays vs SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| crytek_sponza__seed1 | 0.994 | 196.23 | 564.37 | 14.09 | 2 | 81 | 221.53 | 3796786 |
| crytek_sponza__seed2 | 0.995 | 191.70 | 564.37 | 14.09 | 2 | 81 | 221.34 | 3726703 |
| crytek_sponza__seed3 | 0.995 | 194.30 | 564.37 | 14.09 | 2 | 81 | 221.50 | 3798180 |
| crytek_sponza__rays32 | 0.997 | 205.82 | 564.37 | 14.09 | 2 | 81 | 242.33 | 3738560 |
| crytek_sponza__rays128 | 0.984 | 194.73 | 564.37 | 14.09 | 2 | 81 | 203.01 | 4279837 |
| dragon_res4__rays128 | 0.965 | 7.31 | 36.11 | 3.87 | 12 | 0 | 118.30 | 2284060 |
| dragon_res4__seed3 | 0.972 | 7.50 | 36.11 | 3.87 | 12 | 0 | 132.49 | 2372704 |
| dragon_res4__seed1 | 0.971 | 7.54 | 36.11 | 3.87 | 12 | 0 | 132.03 | 2471239 |
| dragon_res4__seed2 | 0.970 | 7.62 | 36.11 | 3.87 | 12 | 0 | 132.49 | 2510578 |
| bunny__rays128 | 0.941 | 3.07 | 17.45 | 3.60 | 25 | 12 | 123.67 | 1095860 |
| dragon_res3__rays128 | 0.954 | 33.72 | 153.04 | 45.48 | 33 | 12 | 142.66 | 12023284 |
| bunny__seed2 | 0.947 | 2.98 | 17.45 | 3.60 | 25 | 12 | 139.95 | 1118667 |
| bunny__seed3 | 0.943 | 3.05 | 17.45 | 3.60 | 25 | 12 | 142.03 | 1198113 |
| bunny__seed1 | 0.951 | 3.12 | 17.45 | 3.60 | 25 | 12 | 140.52 | 1247407 |
| dragon_res3__seed3 | 0.816 | 33.09 | 153.04 | 45.48 | 33 | 12 | 155.12 | 12278576 |
| dragon_res3__seed2 | 0.913 | 34.55 | 153.04 | 45.48 | 33 | 12 | 153.84 | 14083009 |
| dragon_res3__seed1 | 0.946 | 33.80 | 153.04 | 45.48 | 33 | 12 | 155.09 | 14403870 |
| dragon_res4__rays32 | 0.832 | 7.15 | 36.11 | 3.87 | 12 | 0 | 142.74 | 15426775 |
| bunny__rays32 | 0.685 | 3.11 | 17.45 | 3.60 | 25 | 12 | 153.81 | 17920230 |
| dragon_res3__rays32 | 0.705 | 32.92 | 153.04 | 45.48 | 33 | 12 | 159.22 | never |

Traversal only, one thread, one laptop. Trees are prebuilt and builds are outside every timed loop.
