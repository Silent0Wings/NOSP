# 84_root_bvh_low_ray_twins - gate summary (full run)

gate: for every mesh (bunny, dragon_res4, dragon_res3), at 32 rays per side on the held-out unseen directions (cap_holdout), with the default SAH tree, plain bvh-index and the picked tree each timed as two separate copies: pooled median traversal time of idea 75's per-view pick / pooled median traversal time of the default SAH tree < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1, with two arms of one tree never timed back to back. An A/A control of the two copies of each of the three trees must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

Gate declared before any code or run (plan_root_bvh_low_ray_twins.md section 2).

The gated units time every tree as two copies at 32 rays per side. Below 1 is better. A control reads the second copy over the first, with its CI half-width.

| mesh | pick/SAH | CI upper | A/A SAH | A/A plain | A/A pick | gate |
|---|---:|---:|---:|---:|---:|---|
| bunny | 0.9790 | 0.9811 | 0.9996 +/- 0.171 % | 1.0007 +/- 0.206 % | 1.0014 +/- 0.276 % | pass |
| dragon_res4 | 0.9717 | 0.9753 | 0.9998 +/- 0.145 % | 0.9999 +/- 0.114 % | 0.9998 +/- 0.132 % | pass |
| dragon_res3 | 0.9805 | 0.9834 | 0.9984 +/- 0.277 % | 0.9978 +/- 0.320 % | 0.9983 +/- 0.259 % | pass |

## Every unit (reported, not gated)

`sym` times every tree as two copies; `onetwin` is idea 82's design, where only the default SAH tree has a second copy. Time ratios carry the upper end of their 95 % CI in brackets.

| mesh | design | rays | pick/SAH | plain/SAH | pick/plain | counted pick/SAH | counted plain/SAH | A/A SAH | A/A plain | A/A pick | controls |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| bunny | onetwin | 32 | 0.9964 (1.0007) | 1.0128 (1.0187) | 0.9838 (0.9874) | 0.9750 | 0.9940 | 1.0008 +/- 0.158 % | n/a | n/a | ok |
| bunny | sym | 16 | 0.9748 (0.9786) | 0.9885 (0.9940) | 0.9861 (0.9906) | 0.9735 | 0.9937 | 0.9995 +/- 0.183 % | 1.0007 +/- 0.355 % | 1.0018 +/- 0.308 % | ok |
| bunny | sym | 32 | 0.9790 (0.9811) | 0.9930 (0.9972) | 0.9859 (0.9901) | 0.9750 | 0.9940 | 0.9996 +/- 0.171 % | 1.0007 +/- 0.206 % | 1.0014 +/- 0.276 % | ok |
| bunny | sym | 64 | 0.9760 (0.9780) | 0.9922 (0.9969) | 0.9836 (0.9873) | 0.9743 | 0.9936 | 0.9986 +/- 0.182 % | 1.0000 +/- 0.233 % | 0.9993 +/- 0.138 % | ok |
| bunny | sym | 128 | 0.9764 (0.9783) | 0.9971 (1.0043) | 0.9793 (0.9851) | 0.9744 | 0.9939 | 0.9973 +/- 0.483 % | 1.0016 +/- 0.480 % | 1.0012 +/- 0.272 % | FAILED |
| dragon_res4 | onetwin | 32 | 0.9990 (1.0047) | 1.0041 (1.0071) | 0.9950 (0.9999) | 0.9681 | 0.9879 | 1.0002 +/- 0.323 % | n/a | n/a | ok |
| dragon_res4 | sym | 16 | 0.9724 (0.9781) | 0.9866 (0.9947) | 0.9856 (0.9943) | 0.9657 | 0.9881 | 1.0020 +/- 0.481 % | 0.9985 +/- 0.622 % | 1.0016 +/- 0.428 % | FAILED |
| dragon_res4 | sym | 32 | 0.9717 (0.9753) | 0.9817 (0.9843) | 0.9898 (0.9919) | 0.9681 | 0.9879 | 0.9998 +/- 0.145 % | 0.9999 +/- 0.114 % | 0.9998 +/- 0.132 % | ok |
| dragon_res4 | sym | 64 | 0.9701 (0.9729) | 0.9830 (0.9849) | 0.9868 (0.9885) | 0.9672 | 0.9872 | 1.0004 +/- 0.142 % | 1.0008 +/- 0.142 % | 1.0011 +/- 0.131 % | ok |
| dragon_res4 | sym | 128 | 0.9714 (0.9741) | 0.9839 (0.9853) | 0.9873 (0.9891) | 0.9671 | 0.9871 | 0.9997 +/- 0.126 % | 0.9999 +/- 0.108 % | 1.0008 +/- 0.183 % | ok |
| dragon_res3 | onetwin | 32 | 0.9999 (1.0031) | 1.0016 (1.0039) | 0.9983 (1.0010) | 0.9765 | 0.9877 | 0.9995 +/- 0.101 % | n/a | n/a | ok |
| dragon_res3 | sym | 16 | 0.9895 (0.9945) | 0.9826 (0.9864) | 1.0071 (1.0113) | 0.9783 | 0.9875 | 0.9997 +/- 0.111 % | 0.9997 +/- 0.121 % | 1.0004 +/- 0.139 % | ok |
| dragon_res3 | sym | 32 | 0.9805 (0.9834) | 0.9841 (0.9868) | 0.9963 (0.9992) | 0.9765 | 0.9877 | 0.9984 +/- 0.277 % | 0.9978 +/- 0.320 % | 0.9983 +/- 0.259 % | ok |
| dragon_res3 | sym | 64 | 0.9796 (0.9832) | 0.9847 (0.9875) | 0.9949 (0.9980) | 0.9761 | 0.9878 | 1.0019 +/- 0.432 % | 1.0007 +/- 0.363 % | 0.9980 +/- 0.511 % | FAILED |
| dragon_res3 | sym | 128 | 0.9790 (0.9811) | 0.9845 (0.9860) | 0.9944 (0.9958) | 0.9763 | 0.9878 | 0.9994 +/- 0.118 % | 1.0001 +/- 0.134 % | 1.0006 +/- 0.112 % | ok |

## The two designs at 32 rays per side (reported, not gated)

If the one-twin design reads higher than the symmetric one, the second SAH copy is what moved idea 82's figures. `one-twin / symmetric` divides the two point estimates and has no CI.

| mesh | one-twin pick/SAH | symmetric pick/SAH | one-twin / symmetric | one-twin plain/SAH | symmetric plain/SAH |
|---|---:|---:|---:|---:|---:|
| bunny | 0.9964 (1.0007) | 0.9790 (0.9811) | 1.0177 | 1.0128 (1.0187) | 0.9930 (0.9972) |
| dragon_res4 | 0.9990 (1.0047) | 0.9717 (0.9753) | 1.0281 | 1.0041 (1.0071) | 0.9817 (0.9843) |
| dragon_res3 | 0.9999 (1.0031) | 0.9805 (0.9834) | 1.0198 | 1.0016 (1.0039) | 0.9841 (0.9868) |

## What this does not say

- A PASS shows the gain is there when every tree is replayed equally. It does not prove which part of the processor causes the asymmetry.
- A renderer traces a tree once per frame, with no replay. Neither design is that case.
- Idea 82's verdict stands as FAIL 17/20.
- Traversal only, one thread, one laptop, three single-object meshes. Picks come from 64-ray costs.
- Quick runs time one unit with 5 rounds and are never a verdict.
