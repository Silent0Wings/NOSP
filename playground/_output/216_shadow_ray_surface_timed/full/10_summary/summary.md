# Idea 216, shadow rays with the learned surface from the light's side (full run)

Gate option A (owner, decision 345): faster than plain any-hit shadow rays on at least 4 of 5 statues. Wrongly shadowed lit points are reported only. Decision 347 (changed after quick numbers were seen): the frame is filled and the timed unit is one frame of 3 lights with one scoring pass.

Gate reading: at least 4 statue must satisfy surface_median_ratio_worst_seed < 1 and surface_upper_ratio_worst_seed < 1: 3/5 pass

Limits, stated first: point lights inside the trained distance range only (3 to 12 bounding radii); one statue per run, self-shadowing only; a light closer than 3 radii gets no saving.

Scoring pass of the surface arm: vertex. Renderer: NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2 (GL 4.3).

## Per statue, the gated set (on_range, filled frame), over the model seeds

The largest median and the largest upper end over the seeds, each on its own; the wrong-shadow columns are of the seed with the largest median.

| statue | seeds | surface / any_hit per frame (largest median) | largest upper end of 95 % range | lit points wrongly shadowed | of the declared points | facing points that skipped the walk | median rays per light |
|---|---:|---:|---:|---:|---:|---:|---:|
| armadillo | 3 | 0.9481 (seed 2024) | 0.9708 (seed 2024) | 0.22 % | 1.87 % | 9.18 % | 239271 |
| happy_buddha | 3 | 0.9015 (seed 1337) | 0.9240 (seed 1337) | 0.31 % | 1.58 % | 13.79 % | 238287 |
| lucy_2m5 | 3 | 0.9777 (seed 1337) | 1.0251 (seed 1337) | 0.29 % | 1.92 % | 10.72 % | 239030 |
| thai_statue_2m5 | 3 | 0.9784 (seed 7) | 1.0364 (seed 7) | 2.70 % | 12.43 % | 14.64 % | 218984 |
| dragon_res1 | 3 | 0.8917 (seed 7) | 0.9270 (seed 2024) | 0.38 % | 2.09 % | 13.22 % | 239856 |

The filled frame, per statue (the zoom is fitted from a ray count, untimed; the frame is 1 / zoom of the bounding sphere's height):

- armadillo: zoom 1.701, median 239271 rays per gated light, 20.8 % of the statue's picture cut off (median view)
- happy_buddha: zoom 1.552, median 238287 rays per gated light, 26.5 % of the statue's picture cut off (median view)
- lucy_2m5: zoom 1.963, median 239030 rays per gated light, 8.5 % of the statue's picture cut off (median view)
- thai_statue_2m5: zoom 2.000, median 218984 rays per gated light, 45.4 % of the statue's picture cut off (median view)
- dragon_res1: zoom 1.391, median 239856 rays per gated light, 0.9 % of the statue's picture cut off (median view)

## Every arm against any_hit, per frame (reported; time ratio first, wrong answers beside it)

Light set on_range:

| statue | seed | arm | time ratio (median) | 95 % range (views resampled) | ratio on wall time | lit wrongly shadowed (of lit) | shadowed wrongly lit (of shadowed) | worst light, wrongly shadowed |
|---|---:|---|---:|---|---:|---:|---:|---:|
| armadillo | 1337 | any_hit_b | 1.0004 | 0.9991 to 1.0013 | 0.9994 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | surface | 0.9407 | 0.9229 to 0.9682 | 0.9520 | 0.30 % | 0.00 % | 3.55 % |
| armadillo | 1337 | surface_per_light | 0.9971 | 0.9684 to 1.0162 | 1.0046 | 0.30 % | 0.00 % | 3.55 % |
| armadillo | 1337 | surface_static | 0.9023 | 0.8832 to 0.9249 | 0.9060 | 0.30 % | 0.00 % | 3.55 % |
| armadillo | 1337 | best_possible | 0.8466 | 0.8182 to 0.8871 | 0.8536 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | stored_mask | 0.7937 | 0.7761 to 0.8100 | 0.7957 | 3.54 % | 0.00 % | 38.87 % |
| armadillo | 1337 | shadow_map_1024 | 0.1982 | 0.1724 to 0.2208 | 0.2446 | 2.23 % | 1.94 % | 18.68 % |
| armadillo | 1337 | shadow_map_2048 | 0.2556 | 0.2193 to 0.2906 | 0.3041 | 0.75 % | 1.12 % | 7.90 % |
| armadillo | 1337 | shadow_map_4096 | 0.4934 | 0.4250 to 0.5760 | 0.5535 | 0.25 % | 0.66 % | 2.99 % |
| armadillo | 2024 | any_hit_b | 0.9991 | 0.9981 to 1.0007 | 1.0017 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 2024 | surface | 0.9481 | 0.9262 to 0.9708 | 0.9657 | 0.22 % | 0.00 % | 2.90 % |
| armadillo | 2024 | surface_per_light | 1.0048 | 0.9688 to 1.0193 | 1.0180 | 0.22 % | 0.00 % | 2.90 % |
| armadillo | 2024 | surface_static | 0.9081 | 0.8973 to 0.9348 | 0.9103 | 0.22 % | 0.00 % | 2.90 % |
| armadillo | 2024 | best_possible | 0.8524 | 0.8148 to 0.8860 | 0.8555 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 2024 | stored_mask | 0.8092 | 0.7847 to 0.8256 | 0.8097 | 3.09 % | 0.00 % | 38.87 % |
| armadillo | 2024 | shadow_map_1024 | 0.1985 | 0.1732 to 0.2134 | 0.2454 | 2.23 % | 1.94 % | 18.68 % |
| armadillo | 2024 | shadow_map_2048 | 0.2564 | 0.2232 to 0.2796 | 0.3046 | 0.75 % | 1.12 % | 7.90 % |
| armadillo | 2024 | shadow_map_4096 | 0.4940 | 0.4205 to 0.5728 | 0.5495 | 0.25 % | 0.66 % | 2.99 % |
| armadillo | 7 | any_hit_b | 0.9991 | 0.9981 to 1.0001 | 0.9983 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 7 | surface | 0.9383 | 0.9203 to 0.9548 | 0.9513 | 0.31 % | 0.00 % | 7.48 % |
| armadillo | 7 | surface_per_light | 0.9927 | 0.9671 to 1.0096 | 1.0068 | 0.31 % | 0.00 % | 7.48 % |
| armadillo | 7 | surface_static | 0.8987 | 0.8904 to 0.9193 | 0.9058 | 0.31 % | 0.00 % | 7.48 % |
| armadillo | 7 | best_possible | 0.8520 | 0.8181 to 0.8881 | 0.8552 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 7 | stored_mask | 0.7942 | 0.7664 to 0.8132 | 0.7990 | 3.38 % | 0.00 % | 38.87 % |
| armadillo | 7 | shadow_map_1024 | 0.1977 | 0.1737 to 0.2146 | 0.2467 | 2.23 % | 1.94 % | 18.68 % |
| armadillo | 7 | shadow_map_2048 | 0.2545 | 0.2215 to 0.2806 | 0.3055 | 0.75 % | 1.12 % | 7.90 % |
| armadillo | 7 | shadow_map_4096 | 0.4908 | 0.4178 to 0.5716 | 0.5509 | 0.25 % | 0.66 % | 2.99 % |
| happy_buddha | 1337 | any_hit_b | 0.9996 | 0.9985 to 1.0008 | 0.9999 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 1337 | surface | 0.9015 | 0.8319 to 0.9240 | 0.9121 | 0.31 % | 0.00 % | 99.85 % |
| happy_buddha | 1337 | surface_per_light | 0.9707 | 0.9229 to 1.0075 | 0.9780 | 0.31 % | 0.00 % | 99.85 % |
| happy_buddha | 1337 | surface_static | 0.8540 | 0.7864 to 0.8769 | 0.8540 | 0.31 % | 0.00 % | 99.85 % |
| happy_buddha | 1337 | best_possible | 0.7152 | 0.6719 to 0.7587 | 0.7212 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 1337 | stored_mask | 0.5933 | 0.5607 to 0.6440 | 0.6002 | 9.05 % | 0.00 % | 99.85 % |
| happy_buddha | 1337 | shadow_map_1024 | 0.2547 | 0.2346 to 0.2759 | 0.2841 | 2.50 % | 0.89 % | 71.43 % |
| happy_buddha | 1337 | shadow_map_2048 | 0.2606 | 0.2401 to 0.2807 | 0.2925 | 0.92 % | 0.49 % | 78.57 % |
| happy_buddha | 1337 | shadow_map_4096 | 0.3906 | 0.3559 to 0.4238 | 0.4170 | 0.42 % | 0.28 % | 71.05 % |
| happy_buddha | 2024 | any_hit_b | 0.9994 | 0.9982 to 1.0012 | 1.0008 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 2024 | surface | 0.8830 | 0.8252 to 0.9181 | 0.8939 | 0.32 % | 0.00 % | 99.85 % |
| happy_buddha | 2024 | surface_per_light | 0.9658 | 0.9101 to 1.0016 | 0.9742 | 0.32 % | 0.00 % | 99.85 % |
| happy_buddha | 2024 | surface_static | 0.8349 | 0.7799 to 0.8760 | 0.8401 | 0.32 % | 0.00 % | 99.85 % |
| happy_buddha | 2024 | best_possible | 0.7202 | 0.6746 to 0.7598 | 0.7237 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 2024 | stored_mask | 0.5969 | 0.5723 to 0.6490 | 0.6027 | 9.04 % | 0.00 % | 99.85 % |
| happy_buddha | 2024 | shadow_map_1024 | 0.2524 | 0.2347 to 0.2755 | 0.2868 | 2.50 % | 0.89 % | 71.43 % |
| happy_buddha | 2024 | shadow_map_2048 | 0.2565 | 0.2391 to 0.2809 | 0.2935 | 0.92 % | 0.49 % | 78.57 % |
| happy_buddha | 2024 | shadow_map_4096 | 0.3806 | 0.3577 to 0.4229 | 0.4178 | 0.42 % | 0.28 % | 71.05 % |
| happy_buddha | 7 | any_hit_b | 0.9999 | 0.9987 to 1.0015 | 0.9996 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 7 | surface | 0.8976 | 0.8417 to 0.9132 | 0.9086 | 0.27 % | 0.00 % | 99.85 % |
| happy_buddha | 7 | surface_per_light | 0.9746 | 0.9282 to 1.0012 | 0.9799 | 0.27 % | 0.00 % | 99.85 % |
| happy_buddha | 7 | surface_static | 0.8365 | 0.7876 to 0.8677 | 0.8370 | 0.27 % | 0.00 % | 99.85 % |
| happy_buddha | 7 | best_possible | 0.7204 | 0.6730 to 0.7575 | 0.7246 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 7 | stored_mask | 0.5914 | 0.5604 to 0.6522 | 0.5974 | 9.19 % | 0.00 % | 99.85 % |
| happy_buddha | 7 | shadow_map_1024 | 0.2540 | 0.2345 to 0.2753 | 0.2897 | 2.50 % | 0.89 % | 71.43 % |
| happy_buddha | 7 | shadow_map_2048 | 0.2575 | 0.2399 to 0.2804 | 0.2948 | 0.92 % | 0.49 % | 78.57 % |
| happy_buddha | 7 | shadow_map_4096 | 0.3814 | 0.3567 to 0.4236 | 0.4199 | 0.42 % | 0.28 % | 71.05 % |
| lucy_2m5 | 1337 | any_hit_b | 0.9997 | 0.9984 to 1.0006 | 0.9996 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 1337 | surface | 0.9777 | 0.9399 to 1.0251 | 0.9812 | 0.29 % | 0.00 % | 8.23 % |
| lucy_2m5 | 1337 | surface_per_light | 1.2219 | 1.1473 to 1.2788 | 1.2255 | 0.29 % | 0.00 % | 8.23 % |
| lucy_2m5 | 1337 | surface_static | 0.8664 | 0.8192 to 0.9055 | 0.8694 | 0.29 % | 0.00 % | 8.23 % |
| lucy_2m5 | 1337 | best_possible | 0.6655 | 0.6289 to 0.7018 | 0.6722 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 1337 | stored_mask | 0.4841 | 0.4606 to 0.5398 | 0.4903 | 29.24 % | 0.00 % | 91.88 % |
| lucy_2m5 | 1337 | shadow_map_1024 | 0.3849 | 0.3530 to 0.4866 | 0.4112 | 3.04 % | 1.51 % | 23.08 % |
| lucy_2m5 | 1337 | shadow_map_2048 | 0.3785 | 0.3446 to 0.4788 | 0.4039 | 1.05 % | 0.91 % | 8.94 % |
| lucy_2m5 | 1337 | shadow_map_4096 | 0.4689 | 0.4136 to 0.5813 | 0.4976 | 0.35 % | 0.57 % | 3.91 % |
| lucy_2m5 | 2024 | any_hit_b | 1.0003 | 0.9991 to 1.0012 | 1.0001 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 2024 | surface | 0.9766 | 0.9276 to 1.0201 | 0.9834 | 0.30 % | 0.00 % | 8.44 % |
| lucy_2m5 | 2024 | surface_per_light | 1.2096 | 1.1450 to 1.2780 | 1.2133 | 0.30 % | 0.00 % | 8.44 % |
| lucy_2m5 | 2024 | surface_static | 0.8691 | 0.8056 to 0.8968 | 0.8690 | 0.30 % | 0.00 % | 8.44 % |
| lucy_2m5 | 2024 | best_possible | 0.6681 | 0.6302 to 0.7027 | 0.6709 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 2024 | stored_mask | 0.4892 | 0.4638 to 0.5520 | 0.4937 | 29.46 % | 0.00 % | 92.31 % |
| lucy_2m5 | 2024 | shadow_map_1024 | 0.3881 | 0.3530 to 0.4883 | 0.4116 | 3.04 % | 1.51 % | 23.08 % |
| lucy_2m5 | 2024 | shadow_map_2048 | 0.3811 | 0.3464 to 0.4777 | 0.4045 | 1.05 % | 0.91 % | 8.94 % |
| lucy_2m5 | 2024 | shadow_map_4096 | 0.4692 | 0.4135 to 0.5805 | 0.4977 | 0.35 % | 0.57 % | 3.91 % |
| lucy_2m5 | 7 | any_hit_b | 1.0003 | 0.9987 to 1.0011 | 1.0004 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 7 | surface | 0.9746 | 0.9327 to 1.0208 | 0.9806 | 0.29 % | 0.00 % | 8.36 % |
| lucy_2m5 | 7 | surface_per_light | 1.2223 | 1.1435 to 1.2785 | 1.2244 | 0.29 % | 0.00 % | 8.36 % |
| lucy_2m5 | 7 | surface_static | 0.8603 | 0.8043 to 0.8906 | 0.8610 | 0.29 % | 0.00 % | 8.36 % |
| lucy_2m5 | 7 | best_possible | 0.6671 | 0.6284 to 0.7005 | 0.6706 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 7 | stored_mask | 0.4782 | 0.4578 to 0.5373 | 0.4827 | 29.28 % | 0.00 % | 92.31 % |
| lucy_2m5 | 7 | shadow_map_1024 | 0.3869 | 0.3523 to 0.4879 | 0.4139 | 3.04 % | 1.51 % | 23.08 % |
| lucy_2m5 | 7 | shadow_map_2048 | 0.3801 | 0.3425 to 0.4801 | 0.4086 | 1.05 % | 0.91 % | 8.94 % |
| lucy_2m5 | 7 | shadow_map_4096 | 0.4694 | 0.4133 to 0.5786 | 0.4998 | 0.35 % | 0.57 % | 3.91 % |
| thai_statue_2m5 | 1337 | any_hit_b | 1.0003 | 0.9979 to 1.0017 | 0.9996 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 1337 | surface | 0.9764 | 0.9409 to 1.0228 | 0.9861 | 2.97 % | 0.00 % | 57.33 % |
| thai_statue_2m5 | 1337 | surface_per_light | 1.2830 | 1.2349 to 1.3207 | 1.2847 | 2.97 % | 0.00 % | 57.33 % |
| thai_statue_2m5 | 1337 | surface_static | 0.8030 | 0.7557 to 0.8786 | 0.8050 | 2.97 % | 0.00 % | 57.33 % |
| thai_statue_2m5 | 1337 | best_possible | 0.6398 | 0.5857 to 0.7089 | 0.6451 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 1337 | stored_mask | 0.5191 | 0.4442 to 0.5787 | 0.5227 | 19.66 % | 0.00 % | 89.83 % |
| thai_statue_2m5 | 1337 | shadow_map_1024 | 0.5915 | 0.4976 to 0.6381 | 0.6331 | 2.90 % | 1.82 % | 29.93 % |
| thai_statue_2m5 | 1337 | shadow_map_2048 | 0.5818 | 0.4868 to 0.6245 | 0.6150 | 0.95 % | 1.24 % | 11.27 % |
| thai_statue_2m5 | 1337 | shadow_map_4096 | 0.7312 | 0.6062 to 0.7839 | 0.7707 | 0.23 % | 0.92 % | 1.62 % |
| thai_statue_2m5 | 2024 | any_hit_b | 1.0001 | 0.9992 to 1.0011 | 0.9994 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 2024 | surface | 0.9763 | 0.9373 to 1.0224 | 0.9859 | 2.66 % | 0.00 % | 57.30 % |
| thai_statue_2m5 | 2024 | surface_per_light | 1.2757 | 1.2340 to 1.3144 | 1.2800 | 2.66 % | 0.00 % | 57.30 % |
| thai_statue_2m5 | 2024 | surface_static | 0.8064 | 0.7545 to 0.8861 | 0.8081 | 2.66 % | 0.00 % | 57.30 % |
| thai_statue_2m5 | 2024 | best_possible | 0.6403 | 0.5867 to 0.7128 | 0.6469 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 2024 | stored_mask | 0.5295 | 0.4556 to 0.5765 | 0.5349 | 18.08 % | 0.00 % | 89.83 % |
| thai_statue_2m5 | 2024 | shadow_map_1024 | 0.5937 | 0.4971 to 0.6387 | 0.6281 | 2.90 % | 1.82 % | 29.93 % |
| thai_statue_2m5 | 2024 | shadow_map_2048 | 0.5841 | 0.4876 to 0.6259 | 0.6238 | 0.95 % | 1.24 % | 11.27 % |
| thai_statue_2m5 | 2024 | shadow_map_4096 | 0.7313 | 0.6098 to 0.7837 | 0.7708 | 0.23 % | 0.92 % | 1.62 % |
| thai_statue_2m5 | 7 | any_hit_b | 1.0002 | 0.9989 to 1.0021 | 0.9991 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 7 | surface | 0.9784 | 0.9337 to 1.0364 | 0.9868 | 2.70 % | 0.00 % | 57.30 % |
| thai_statue_2m5 | 7 | surface_per_light | 1.2874 | 1.2423 to 1.3251 | 1.2910 | 2.70 % | 0.00 % | 57.30 % |
| thai_statue_2m5 | 7 | surface_static | 0.8062 | 0.7612 to 0.8813 | 0.8090 | 2.70 % | 0.00 % | 57.30 % |
| thai_statue_2m5 | 7 | best_possible | 0.6388 | 0.5868 to 0.7097 | 0.6481 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 7 | stored_mask | 0.5207 | 0.4481 to 0.5825 | 0.5249 | 18.02 % | 0.00 % | 89.83 % |
| thai_statue_2m5 | 7 | shadow_map_1024 | 0.5938 | 0.4976 to 0.6375 | 0.6235 | 2.90 % | 1.82 % | 29.93 % |
| thai_statue_2m5 | 7 | shadow_map_2048 | 0.5811 | 0.4840 to 0.6226 | 0.6194 | 0.95 % | 1.24 % | 11.27 % |
| thai_statue_2m5 | 7 | shadow_map_4096 | 0.7294 | 0.6082 to 0.7803 | 0.7681 | 0.23 % | 0.92 % | 1.62 % |
| dragon_res1 | 1337 | any_hit_b | 1.0000 | 0.9991 to 1.0011 | 1.0003 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | surface | 0.8846 | 0.8501 to 0.9197 | 0.8920 | 0.30 % | 0.00 % | 19.38 % |
| dragon_res1 | 1337 | surface_per_light | 0.9348 | 0.9026 to 0.9852 | 0.9410 | 0.30 % | 0.00 % | 19.38 % |
| dragon_res1 | 1337 | surface_static | 0.8428 | 0.8155 to 0.8780 | 0.8420 | 0.30 % | 0.00 % | 19.38 % |
| dragon_res1 | 1337 | best_possible | 0.7212 | 0.7021 to 0.7585 | 0.7280 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | stored_mask | 0.6571 | 0.5940 to 0.6788 | 0.6594 | 7.09 % | 0.00 % | 64.31 % |
| dragon_res1 | 1337 | shadow_map_1024 | 0.2057 | 0.1864 to 0.2247 | 0.2358 | 2.74 % | 0.96 % | 26.20 % |
| dragon_res1 | 1337 | shadow_map_2048 | 0.2421 | 0.2189 to 0.2676 | 0.2774 | 0.91 % | 0.55 % | 13.73 % |
| dragon_res1 | 1337 | shadow_map_4096 | 0.3732 | 0.3363 to 0.4245 | 0.4094 | 0.30 % | 0.30 % | 5.29 % |
| dragon_res1 | 2024 | any_hit_b | 0.9990 | 0.9982 to 1.0005 | 1.0002 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 2024 | surface | 0.8871 | 0.8457 to 0.9270 | 0.8944 | 0.29 % | 0.00 % | 19.38 % |
| dragon_res1 | 2024 | surface_per_light | 0.9401 | 0.9033 to 0.9914 | 0.9457 | 0.29 % | 0.00 % | 19.38 % |
| dragon_res1 | 2024 | surface_static | 0.8490 | 0.8159 to 0.8795 | 0.8508 | 0.29 % | 0.00 % | 19.38 % |
| dragon_res1 | 2024 | best_possible | 0.7232 | 0.7003 to 0.7611 | 0.7268 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 2024 | stored_mask | 0.6627 | 0.5965 to 0.6823 | 0.6666 | 6.70 % | 0.00 % | 64.31 % |
| dragon_res1 | 2024 | shadow_map_1024 | 0.2049 | 0.1865 to 0.2243 | 0.2415 | 2.74 % | 0.96 % | 26.20 % |
| dragon_res1 | 2024 | shadow_map_2048 | 0.2427 | 0.2178 to 0.2679 | 0.2745 | 0.91 % | 0.55 % | 13.73 % |
| dragon_res1 | 2024 | shadow_map_4096 | 0.3706 | 0.3385 to 0.4210 | 0.4077 | 0.30 % | 0.30 % | 5.29 % |
| dragon_res1 | 7 | any_hit_b | 1.0000 | 0.9984 to 1.0024 | 1.0004 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 7 | surface | 0.8917 | 0.8412 to 0.9131 | 0.8991 | 0.38 % | 0.00 % | 19.38 % |
| dragon_res1 | 7 | surface_per_light | 0.9368 | 0.8994 to 0.9906 | 0.9435 | 0.38 % | 0.00 % | 19.38 % |
| dragon_res1 | 7 | surface_static | 0.8549 | 0.8124 to 0.8740 | 0.8572 | 0.38 % | 0.00 % | 19.38 % |
| dragon_res1 | 7 | best_possible | 0.7247 | 0.7012 to 0.7632 | 0.7275 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 7 | stored_mask | 0.6596 | 0.5849 to 0.6792 | 0.6655 | 7.37 % | 0.00 % | 64.31 % |
| dragon_res1 | 7 | shadow_map_1024 | 0.2053 | 0.1864 to 0.2250 | 0.2360 | 2.74 % | 0.96 % | 26.20 % |
| dragon_res1 | 7 | shadow_map_2048 | 0.2425 | 0.2190 to 0.2676 | 0.2803 | 0.91 % | 0.55 % | 13.73 % |
| dragon_res1 | 7 | shadow_map_4096 | 0.3742 | 0.3361 to 0.4256 | 0.4081 | 0.30 % | 0.30 % | 5.29 % |

Light set between:

| statue | seed | arm | time ratio (median) | 95 % range (views resampled) | ratio on wall time | lit wrongly shadowed (of lit) | shadowed wrongly lit (of shadowed) | worst light, wrongly shadowed |
|---|---:|---|---:|---|---:|---:|---:|---:|
| armadillo | 1337 | any_hit_b | 0.9998 | 0.9986 to 1.0019 | 0.9991 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | surface | 0.9139 | 0.8932 to 0.9611 | 0.9228 | 2.72 % | 0.00 % | 51.38 % |
| armadillo | 1337 | surface_per_light | 0.9555 | 0.9313 to 0.9963 | 0.9668 | 2.72 % | 0.00 % | 51.38 % |
| armadillo | 1337 | surface_static | 0.8900 | 0.8649 to 0.9232 | 0.8913 | 2.72 % | 0.00 % | 51.38 % |
| armadillo | 1337 | best_possible | 0.8638 | 0.8021 to 0.8760 | 0.8634 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | stored_mask | 0.7928 | 0.7501 to 0.8369 | 0.7933 | 3.61 % | 0.00 % | 60.36 % |
| armadillo | 1337 | shadow_map_1024 | 0.1782 | 0.1717 to 0.1922 | 0.2194 | 2.27 % | 1.85 % | 27.93 % |
| armadillo | 1337 | shadow_map_2048 | 0.2280 | 0.2218 to 0.2487 | 0.2719 | 0.75 % | 1.08 % | 17.57 % |
| armadillo | 1337 | shadow_map_4096 | 0.4497 | 0.4199 to 0.4888 | 0.4951 | 0.24 % | 0.63 % | 4.95 % |
| armadillo | 2024 | any_hit_b | 0.9997 | 0.9990 to 1.0004 | 0.9999 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 2024 | surface | 0.9137 | 0.8990 to 0.9530 | 0.9241 | 2.72 % | 0.00 % | 25.46 % |
| armadillo | 2024 | surface_per_light | 0.9567 | 0.9315 to 0.9919 | 0.9664 | 2.72 % | 0.00 % | 25.46 % |
| armadillo | 2024 | surface_static | 0.8884 | 0.8715 to 0.9133 | 0.8894 | 2.72 % | 0.00 % | 25.46 % |
| armadillo | 2024 | best_possible | 0.8615 | 0.8021 to 0.8812 | 0.8642 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 2024 | stored_mask | 0.7887 | 0.7382 to 0.8261 | 0.7902 | 3.77 % | 0.00 % | 60.36 % |
| armadillo | 2024 | shadow_map_1024 | 0.1776 | 0.1728 to 0.1920 | 0.2164 | 2.27 % | 1.85 % | 27.93 % |
| armadillo | 2024 | shadow_map_2048 | 0.2289 | 0.2213 to 0.2481 | 0.2717 | 0.75 % | 1.08 % | 17.57 % |
| armadillo | 2024 | shadow_map_4096 | 0.4502 | 0.4194 to 0.4881 | 0.4959 | 0.24 % | 0.63 % | 4.95 % |
| armadillo | 7 | any_hit_b | 1.0003 | 0.9992 to 1.0020 | 0.9998 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 7 | surface | 0.9132 | 0.8946 to 0.9397 | 0.9250 | 2.81 % | 0.00 % | 20.20 % |
| armadillo | 7 | surface_per_light | 0.9552 | 0.9398 to 0.9848 | 0.9643 | 2.81 % | 0.00 % | 20.20 % |
| armadillo | 7 | surface_static | 0.8877 | 0.8675 to 0.8997 | 0.8883 | 2.81 % | 0.00 % | 20.20 % |
| armadillo | 7 | best_possible | 0.8611 | 0.7999 to 0.8801 | 0.8616 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 7 | stored_mask | 0.7885 | 0.7378 to 0.8174 | 0.7922 | 4.03 % | 0.00 % | 60.36 % |
| armadillo | 7 | shadow_map_1024 | 0.1776 | 0.1724 to 0.1924 | 0.2178 | 2.27 % | 1.85 % | 27.93 % |
| armadillo | 7 | shadow_map_2048 | 0.2274 | 0.2217 to 0.2472 | 0.2676 | 0.75 % | 1.08 % | 17.57 % |
| armadillo | 7 | shadow_map_4096 | 0.4508 | 0.4207 to 0.4874 | 0.4947 | 0.24 % | 0.63 % | 4.95 % |
| happy_buddha | 1337 | any_hit_b | 1.0005 | 0.9989 to 1.0014 | 1.0002 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 1337 | surface | 0.8965 | 0.8536 to 0.9233 | 0.9059 | 1.74 % | 0.00 % | 60.00 % |
| happy_buddha | 1337 | surface_per_light | 0.9874 | 0.9503 to 1.0149 | 0.9965 | 1.74 % | 0.00 % | 60.00 % |
| happy_buddha | 1337 | surface_static | 0.8486 | 0.8009 to 0.8817 | 0.8495 | 1.74 % | 0.00 % | 60.00 % |
| happy_buddha | 1337 | best_possible | 0.7224 | 0.6517 to 0.7560 | 0.7276 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 1337 | stored_mask | 0.5872 | 0.5128 to 0.6348 | 0.5941 | 10.45 % | 0.00 % | 80.00 % |
| happy_buddha | 1337 | shadow_map_1024 | 0.2715 | 0.2390 to 0.2814 | 0.3074 | 1.99 % | 0.86 % | 80.00 % |
| happy_buddha | 1337 | shadow_map_2048 | 0.2770 | 0.2481 to 0.2881 | 0.3115 | 0.77 % | 0.47 % | 80.00 % |
| happy_buddha | 1337 | shadow_map_4096 | 0.4185 | 0.3602 to 0.4420 | 0.4550 | 0.37 % | 0.27 % | 100.00 % |
| happy_buddha | 2024 | any_hit_b | 1.0004 | 0.9993 to 1.0018 | 1.0007 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 2024 | surface | 0.8843 | 0.8343 to 0.9225 | 0.8947 | 2.38 % | 0.00 % | 60.00 % |
| happy_buddha | 2024 | surface_per_light | 0.9811 | 0.9451 to 1.0011 | 0.9917 | 2.38 % | 0.00 % | 60.00 % |
| happy_buddha | 2024 | surface_static | 0.8394 | 0.7886 to 0.8759 | 0.8401 | 2.38 % | 0.00 % | 60.00 % |
| happy_buddha | 2024 | best_possible | 0.7260 | 0.6457 to 0.7545 | 0.7289 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 2024 | stored_mask | 0.5948 | 0.5222 to 0.6401 | 0.5972 | 10.86 % | 0.00 % | 75.45 % |
| happy_buddha | 2024 | shadow_map_1024 | 0.2725 | 0.2398 to 0.2817 | 0.3065 | 1.99 % | 0.86 % | 80.00 % |
| happy_buddha | 2024 | shadow_map_2048 | 0.2771 | 0.2409 to 0.2875 | 0.3113 | 0.77 % | 0.47 % | 80.00 % |
| happy_buddha | 2024 | shadow_map_4096 | 0.4180 | 0.3571 to 0.4388 | 0.4553 | 0.37 % | 0.27 % | 100.00 % |
| happy_buddha | 7 | any_hit_b | 0.9993 | 0.9987 to 1.0003 | 0.9998 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 7 | surface | 0.8783 | 0.8616 to 0.9280 | 0.8902 | 2.26 % | 0.00 % | 35.16 % |
| happy_buddha | 7 | surface_per_light | 0.9894 | 0.9523 to 1.0079 | 0.9983 | 2.26 % | 0.00 % | 35.16 % |
| happy_buddha | 7 | surface_static | 0.8363 | 0.8058 to 0.8915 | 0.8397 | 2.26 % | 0.00 % | 35.16 % |
| happy_buddha | 7 | best_possible | 0.7258 | 0.6512 to 0.7543 | 0.7298 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 7 | stored_mask | 0.5938 | 0.5250 to 0.6385 | 0.5976 | 10.68 % | 0.00 % | 80.00 % |
| happy_buddha | 7 | shadow_map_1024 | 0.2729 | 0.2391 to 0.2799 | 0.3108 | 1.99 % | 0.86 % | 80.00 % |
| happy_buddha | 7 | shadow_map_2048 | 0.2785 | 0.2426 to 0.2873 | 0.3156 | 0.77 % | 0.47 % | 80.00 % |
| happy_buddha | 7 | shadow_map_4096 | 0.4191 | 0.3612 to 0.4398 | 0.4585 | 0.37 % | 0.27 % | 100.00 % |
| lucy_2m5 | 1337 | any_hit_b | 0.9994 | 0.9987 to 1.0016 | 1.0004 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 1337 | surface | 0.9559 | 0.9374 to 1.0134 | 0.9613 | 2.83 % | 0.00 % | 18.15 % |
| lucy_2m5 | 1337 | surface_per_light | 1.1598 | 1.1352 to 1.2186 | 1.1640 | 2.83 % | 0.00 % | 18.15 % |
| lucy_2m5 | 1337 | surface_static | 0.8450 | 0.8240 to 0.8840 | 0.8433 | 2.83 % | 0.00 % | 18.15 % |
| lucy_2m5 | 1337 | best_possible | 0.6860 | 0.6122 to 0.7134 | 0.6891 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 1337 | stored_mask | 0.4449 | 0.3962 to 0.4938 | 0.4524 | 32.26 % | 0.00 % | 91.80 % |
| lucy_2m5 | 1337 | shadow_map_1024 | 0.4170 | 0.3885 to 0.5005 | 0.4415 | 2.86 % | 1.43 % | 17.67 % |
| lucy_2m5 | 1337 | shadow_map_2048 | 0.4104 | 0.3807 to 0.4899 | 0.4354 | 0.94 % | 0.87 % | 5.82 % |
| lucy_2m5 | 1337 | shadow_map_4096 | 0.5029 | 0.4617 to 0.6033 | 0.5329 | 0.30 % | 0.55 % | 2.42 % |
| lucy_2m5 | 2024 | any_hit_b | 0.9998 | 0.9985 to 1.0010 | 1.0002 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 2024 | surface | 0.9447 | 0.9167 to 0.9846 | 0.9529 | 3.74 % | 0.00 % | 20.06 % |
| lucy_2m5 | 2024 | surface_per_light | 1.1524 | 1.1210 to 1.2181 | 1.1574 | 3.74 % | 0.00 % | 20.06 % |
| lucy_2m5 | 2024 | surface_static | 0.8278 | 0.7977 to 0.8633 | 0.8266 | 3.74 % | 0.00 % | 20.06 % |
| lucy_2m5 | 2024 | best_possible | 0.6857 | 0.6097 to 0.7167 | 0.6888 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 2024 | stored_mask | 0.4487 | 0.3899 to 0.4964 | 0.4553 | 33.33 % | 0.00 % | 90.03 % |
| lucy_2m5 | 2024 | shadow_map_1024 | 0.4160 | 0.3834 to 0.5012 | 0.4451 | 2.86 % | 1.43 % | 17.67 % |
| lucy_2m5 | 2024 | shadow_map_2048 | 0.4083 | 0.3738 to 0.4932 | 0.4375 | 0.94 % | 0.87 % | 5.82 % |
| lucy_2m5 | 2024 | shadow_map_4096 | 0.5007 | 0.4561 to 0.6043 | 0.5331 | 0.30 % | 0.55 % | 2.42 % |
| lucy_2m5 | 7 | any_hit_b | 1.0000 | 0.9985 to 1.0008 | 0.9993 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 7 | surface | 0.9500 | 0.8908 to 0.9914 | 0.9567 | 3.68 % | 0.00 % | 19.06 % |
| lucy_2m5 | 7 | surface_per_light | 1.1706 | 1.1359 to 1.2047 | 1.1753 | 3.68 % | 0.00 % | 19.06 % |
| lucy_2m5 | 7 | surface_static | 0.8338 | 0.7843 to 0.8679 | 0.8339 | 3.68 % | 0.00 % | 19.06 % |
| lucy_2m5 | 7 | best_possible | 0.6844 | 0.6092 to 0.7148 | 0.6867 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 7 | stored_mask | 0.4308 | 0.3877 to 0.4905 | 0.4362 | 33.44 % | 0.00 % | 90.03 % |
| lucy_2m5 | 7 | shadow_map_1024 | 0.4144 | 0.3817 to 0.5008 | 0.4402 | 2.86 % | 1.43 % | 17.67 % |
| lucy_2m5 | 7 | shadow_map_2048 | 0.4074 | 0.3741 to 0.4889 | 0.4335 | 0.94 % | 0.87 % | 5.82 % |
| lucy_2m5 | 7 | shadow_map_4096 | 0.4987 | 0.4526 to 0.6023 | 0.5269 | 0.30 % | 0.55 % | 2.42 % |
| thai_statue_2m5 | 1337 | any_hit_b | 0.9987 | 0.9979 to 1.0003 | 0.9989 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 1337 | surface | 1.0242 | 0.9997 to 1.0752 | 1.0316 | 2.56 % | 0.00 % | 38.45 % |
| thai_statue_2m5 | 1337 | surface_per_light | 1.3158 | 1.2766 to 1.3611 | 1.3185 | 2.56 % | 0.00 % | 38.45 % |
| thai_statue_2m5 | 1337 | surface_static | 0.8720 | 0.8354 to 0.9315 | 0.8750 | 2.56 % | 0.00 % | 38.45 % |
| thai_statue_2m5 | 1337 | best_possible | 0.6526 | 0.6244 to 0.6883 | 0.6540 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 1337 | stored_mask | 0.4896 | 0.4482 to 0.5291 | 0.4944 | 25.17 % | 0.00 % | 82.47 % |
| thai_statue_2m5 | 1337 | shadow_map_1024 | 0.5786 | 0.4475 to 0.6495 | 0.6109 | 3.00 % | 1.81 % | 21.29 % |
| thai_statue_2m5 | 1337 | shadow_map_2048 | 0.5672 | 0.4405 to 0.6363 | 0.6019 | 0.61 % | 1.23 % | 12.15 % |
| thai_statue_2m5 | 1337 | shadow_map_4096 | 0.7096 | 0.5560 to 0.8087 | 0.7497 | 0.23 % | 0.91 % | 5.13 % |
| thai_statue_2m5 | 2024 | any_hit_b | 0.9999 | 0.9987 to 1.0008 | 0.9997 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 2024 | surface | 1.0334 | 0.9908 to 1.0805 | 1.0426 | 2.53 % | 0.00 % | 41.27 % |
| thai_statue_2m5 | 2024 | surface_per_light | 1.3049 | 1.2722 to 1.3693 | 1.3099 | 2.53 % | 0.00 % | 41.27 % |
| thai_statue_2m5 | 2024 | surface_static | 0.8730 | 0.8431 to 0.9289 | 0.8743 | 2.53 % | 0.00 % | 41.27 % |
| thai_statue_2m5 | 2024 | best_possible | 0.6536 | 0.6267 to 0.6851 | 0.6581 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 2024 | stored_mask | 0.4920 | 0.4518 to 0.5302 | 0.4985 | 24.66 % | 0.00 % | 83.99 % |
| thai_statue_2m5 | 2024 | shadow_map_1024 | 0.5794 | 0.4510 to 0.6538 | 0.6127 | 3.00 % | 1.81 % | 21.29 % |
| thai_statue_2m5 | 2024 | shadow_map_2048 | 0.5674 | 0.4421 to 0.6403 | 0.6082 | 0.61 % | 1.23 % | 12.15 % |
| thai_statue_2m5 | 2024 | shadow_map_4096 | 0.7096 | 0.5615 to 0.8125 | 0.7525 | 0.23 % | 0.91 % | 5.13 % |
| thai_statue_2m5 | 7 | any_hit_b | 0.9996 | 0.9970 to 1.0007 | 1.0000 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 7 | surface | 1.0430 | 0.9930 to 1.0771 | 1.0495 | 2.80 % | 0.00 % | 38.77 % |
| thai_statue_2m5 | 7 | surface_per_light | 1.3170 | 1.2818 to 1.3658 | 1.3215 | 2.80 % | 0.00 % | 38.77 % |
| thai_statue_2m5 | 7 | surface_static | 0.8760 | 0.8337 to 0.9276 | 0.8773 | 2.80 % | 0.00 % | 38.77 % |
| thai_statue_2m5 | 7 | best_possible | 0.6507 | 0.6242 to 0.6841 | 0.6527 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 7 | stored_mask | 0.5020 | 0.4506 to 0.5460 | 0.5065 | 24.91 % | 0.00 % | 88.61 % |
| thai_statue_2m5 | 7 | shadow_map_1024 | 0.5776 | 0.4499 to 0.6524 | 0.6102 | 3.00 % | 1.81 % | 21.29 % |
| thai_statue_2m5 | 7 | shadow_map_2048 | 0.5652 | 0.4395 to 0.6401 | 0.5974 | 0.61 % | 1.23 % | 12.15 % |
| thai_statue_2m5 | 7 | shadow_map_4096 | 0.7066 | 0.5629 to 0.8114 | 0.7444 | 0.23 % | 0.91 % | 5.13 % |
| dragon_res1 | 1337 | any_hit_b | 0.9996 | 0.9980 to 1.0010 | 1.0002 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | surface | 0.8773 | 0.8484 to 0.9001 | 0.8869 | 2.70 % | 0.00 % | 25.08 % |
| dragon_res1 | 1337 | surface_per_light | 0.9224 | 0.9034 to 0.9562 | 0.9305 | 2.70 % | 0.00 % | 25.08 % |
| dragon_res1 | 1337 | surface_static | 0.8437 | 0.8140 to 0.8629 | 0.8447 | 2.70 % | 0.00 % | 25.08 % |
| dragon_res1 | 1337 | best_possible | 0.7161 | 0.6880 to 0.7327 | 0.7201 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | stored_mask | 0.6318 | 0.6134 to 0.6686 | 0.6341 | 6.75 % | 0.00 % | 61.78 % |
| dragon_res1 | 1337 | shadow_map_1024 | 0.1717 | 0.1642 to 0.1947 | 0.1981 | 2.14 % | 0.93 % | 21.87 % |
| dragon_res1 | 1337 | shadow_map_2048 | 0.2030 | 0.1947 to 0.2313 | 0.2294 | 0.71 % | 0.52 % | 9.47 % |
| dragon_res1 | 1337 | shadow_map_4096 | 0.3216 | 0.2954 to 0.3610 | 0.3483 | 0.25 % | 0.29 % | 3.60 % |
| dragon_res1 | 2024 | any_hit_b | 0.9998 | 0.9980 to 1.0014 | 0.9996 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 2024 | surface | 0.8736 | 0.8570 to 0.9003 | 0.8794 | 2.56 % | 0.00 % | 25.08 % |
| dragon_res1 | 2024 | surface_per_light | 0.9261 | 0.9076 to 0.9639 | 0.9328 | 2.56 % | 0.00 % | 25.08 % |
| dragon_res1 | 2024 | surface_static | 0.8391 | 0.8298 to 0.8530 | 0.8423 | 2.56 % | 0.00 % | 25.08 % |
| dragon_res1 | 2024 | best_possible | 0.7172 | 0.6864 to 0.7312 | 0.7210 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 2024 | stored_mask | 0.6541 | 0.6140 to 0.6641 | 0.6568 | 6.84 % | 0.00 % | 61.78 % |
| dragon_res1 | 2024 | shadow_map_1024 | 0.1710 | 0.1647 to 0.1949 | 0.1970 | 2.14 % | 0.93 % | 21.87 % |
| dragon_res1 | 2024 | shadow_map_2048 | 0.2029 | 0.1946 to 0.2305 | 0.2302 | 0.71 % | 0.52 % | 9.47 % |
| dragon_res1 | 2024 | shadow_map_4096 | 0.3197 | 0.2922 to 0.3584 | 0.3482 | 0.25 % | 0.29 % | 3.60 % |
| dragon_res1 | 7 | any_hit_b | 1.0002 | 0.9995 to 1.0010 | 0.9996 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 7 | surface | 0.8781 | 0.8510 to 0.9034 | 0.8867 | 2.52 % | 0.00 % | 24.97 % |
| dragon_res1 | 7 | surface_per_light | 0.9321 | 0.9139 to 0.9602 | 0.9423 | 2.52 % | 0.00 % | 24.97 % |
| dragon_res1 | 7 | surface_static | 0.8488 | 0.8218 to 0.8704 | 0.8477 | 2.52 % | 0.00 % | 24.97 % |
| dragon_res1 | 7 | best_possible | 0.7191 | 0.6879 to 0.7337 | 0.7212 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 7 | stored_mask | 0.6497 | 0.6183 to 0.6669 | 0.6507 | 6.69 % | 0.00 % | 61.78 % |
| dragon_res1 | 7 | shadow_map_1024 | 0.1722 | 0.1654 to 0.1954 | 0.1994 | 2.14 % | 0.93 % | 21.87 % |
| dragon_res1 | 7 | shadow_map_2048 | 0.2031 | 0.1951 to 0.2308 | 0.2305 | 0.71 % | 0.52 % | 9.47 % |
| dragon_res1 | 7 | shadow_map_4096 | 0.3230 | 0.2939 to 0.3614 | 0.3547 | 0.25 % | 0.29 % | 3.60 % |

Light set outside:

| statue | seed | arm | time ratio (median) | 95 % range (views resampled) | ratio on wall time | lit wrongly shadowed (of lit) | shadowed wrongly lit (of shadowed) | worst light, wrongly shadowed |
|---|---:|---|---:|---|---:|---:|---:|---:|
| armadillo | 1337 | any_hit_b | 1.0006 | 0.9992 to 1.0011 | 1.0005 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | surface | 1.0070 | 1.0063 to 1.0086 | 1.0131 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | surface_per_light | 1.0067 | 1.0055 to 1.0083 | 1.0105 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | surface_static | 1.0062 | 1.0045 to 1.0072 | 1.0060 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | best_possible | 0.8281 | 0.7893 to 0.8481 | 0.8285 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | stored_mask | 1.0060 | 1.0049 to 1.0071 | 1.0060 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | shadow_map_1024 | 0.1783 | 0.1704 to 0.1893 | 0.2214 | 2.17 % | 1.88 % | 16.92 % |
| armadillo | 1337 | shadow_map_2048 | 0.2342 | 0.2212 to 0.2500 | 0.2834 | 0.73 % | 1.13 % | 8.00 % |
| armadillo | 1337 | shadow_map_4096 | 0.4280 | 0.4058 to 0.4728 | 0.4783 | 0.25 % | 0.69 % | 2.84 % |
| armadillo | 2024 | any_hit_b | 0.9990 | 0.9982 to 1.0016 | 1.0003 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 2024 | surface | 1.0067 | 1.0056 to 1.0090 | 1.0137 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 2024 | surface_per_light | 1.0073 | 1.0056 to 1.0088 | 1.0100 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 2024 | surface_static | 1.0055 | 1.0044 to 1.0063 | 1.0054 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 2024 | best_possible | 0.8277 | 0.7902 to 0.8494 | 0.8316 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 2024 | stored_mask | 1.0066 | 1.0044 to 1.0085 | 1.0065 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 2024 | shadow_map_1024 | 0.1776 | 0.1704 to 0.1908 | 0.2203 | 2.17 % | 1.88 % | 16.92 % |
| armadillo | 2024 | shadow_map_2048 | 0.2338 | 0.2207 to 0.2504 | 0.2801 | 0.73 % | 1.13 % | 8.00 % |
| armadillo | 2024 | shadow_map_4096 | 0.4241 | 0.4061 to 0.4693 | 0.4737 | 0.25 % | 0.69 % | 2.84 % |
| armadillo | 7 | any_hit_b | 1.0000 | 0.9976 to 1.0010 | 0.9993 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 7 | surface | 1.0067 | 1.0053 to 1.0080 | 1.0114 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 7 | surface_per_light | 1.0057 | 1.0049 to 1.0070 | 1.0093 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 7 | surface_static | 1.0048 | 1.0034 to 1.0063 | 1.0050 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 7 | best_possible | 0.8274 | 0.7894 to 0.8489 | 0.8296 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 7 | stored_mask | 1.0056 | 1.0046 to 1.0068 | 1.0059 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 7 | shadow_map_1024 | 0.1768 | 0.1692 to 0.1913 | 0.2199 | 2.17 % | 1.88 % | 16.92 % |
| armadillo | 7 | shadow_map_2048 | 0.2332 | 0.2203 to 0.2502 | 0.2807 | 0.73 % | 1.13 % | 8.00 % |
| armadillo | 7 | shadow_map_4096 | 0.4220 | 0.4035 to 0.4721 | 0.4712 | 0.25 % | 0.69 % | 2.84 % |
| happy_buddha | 1337 | any_hit_b | 1.0001 | 0.9995 to 1.0012 | 1.0012 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 1337 | surface | 1.0058 | 1.0050 to 1.0074 | 1.0105 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 1337 | surface_per_light | 1.0070 | 1.0058 to 1.0077 | 1.0085 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 1337 | surface_static | 1.0069 | 1.0054 to 1.0077 | 1.0068 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 1337 | best_possible | 0.6735 | 0.6286 to 0.7424 | 0.6782 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 1337 | stored_mask | 1.0062 | 1.0049 to 1.0074 | 1.0054 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 1337 | shadow_map_1024 | 0.2641 | 0.2427 to 0.2847 | 0.2912 | 2.20 % | 0.87 % | 66.67 % |
| happy_buddha | 1337 | shadow_map_2048 | 0.2671 | 0.2466 to 0.2857 | 0.2961 | 0.87 % | 0.48 % | 66.67 % |
| happy_buddha | 1337 | shadow_map_4096 | 0.3874 | 0.3568 to 0.4107 | 0.4112 | 0.42 % | 0.28 % | 66.67 % |
| happy_buddha | 2024 | any_hit_b | 1.0005 | 0.9997 to 1.0026 | 1.0015 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 2024 | surface | 1.0061 | 1.0049 to 1.0083 | 1.0093 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 2024 | surface_per_light | 1.0066 | 1.0060 to 1.0079 | 1.0094 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 2024 | surface_static | 1.0066 | 1.0052 to 1.0075 | 1.0044 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 2024 | best_possible | 0.6744 | 0.6321 to 0.7450 | 0.6796 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 2024 | stored_mask | 1.0062 | 1.0048 to 1.0073 | 1.0057 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 2024 | shadow_map_1024 | 0.2603 | 0.2424 to 0.2829 | 0.2929 | 2.20 % | 0.87 % | 66.67 % |
| happy_buddha | 2024 | shadow_map_2048 | 0.2626 | 0.2458 to 0.2873 | 0.2964 | 0.87 % | 0.48 % | 66.67 % |
| happy_buddha | 2024 | shadow_map_4096 | 0.3783 | 0.3572 to 0.4120 | 0.4133 | 0.42 % | 0.28 % | 66.67 % |
| happy_buddha | 7 | any_hit_b | 1.0005 | 0.9995 to 1.0019 | 1.0020 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 7 | surface | 1.0069 | 1.0051 to 1.0077 | 1.0094 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 7 | surface_per_light | 1.0065 | 1.0048 to 1.0079 | 1.0090 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 7 | surface_static | 1.0057 | 1.0041 to 1.0076 | 1.0062 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 7 | best_possible | 0.6760 | 0.6320 to 0.7466 | 0.6822 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 7 | stored_mask | 1.0066 | 1.0055 to 1.0084 | 1.0061 | 0.00 % | 0.00 % | 0.00 % |
| happy_buddha | 7 | shadow_map_1024 | 0.2609 | 0.2418 to 0.2845 | 0.2932 | 2.20 % | 0.87 % | 66.67 % |
| happy_buddha | 7 | shadow_map_2048 | 0.2634 | 0.2454 to 0.2881 | 0.2998 | 0.87 % | 0.48 % | 66.67 % |
| happy_buddha | 7 | shadow_map_4096 | 0.3797 | 0.3575 to 0.4130 | 0.4152 | 0.42 % | 0.28 % | 66.67 % |
| lucy_2m5 | 1337 | any_hit_b | 0.9992 | 0.9980 to 1.0012 | 0.9999 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 1337 | surface | 1.0039 | 1.0016 to 1.0052 | 1.0066 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 1337 | surface_per_light | 1.0031 | 1.0018 to 1.0048 | 1.0056 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 1337 | surface_static | 1.0034 | 1.0012 to 1.0053 | 1.0036 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 1337 | best_possible | 0.6479 | 0.5951 to 0.6999 | 0.6499 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 1337 | stored_mask | 1.0034 | 1.0023 to 1.0043 | 1.0022 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 1337 | shadow_map_1024 | 0.4058 | 0.3692 to 0.4828 | 0.4306 | 2.41 % | 1.50 % | 31.41 % |
| lucy_2m5 | 1337 | shadow_map_2048 | 0.3975 | 0.3610 to 0.4752 | 0.4218 | 0.86 % | 0.94 % | 19.27 % |
| lucy_2m5 | 1337 | shadow_map_4096 | 0.4589 | 0.4225 to 0.5574 | 0.4871 | 0.26 % | 0.62 % | 8.30 % |
| lucy_2m5 | 2024 | any_hit_b | 1.0000 | 0.9987 to 1.0015 | 0.9995 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 2024 | surface | 1.0041 | 1.0034 to 1.0052 | 1.0072 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 2024 | surface_per_light | 1.0040 | 1.0035 to 1.0059 | 1.0057 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 2024 | surface_static | 1.0044 | 1.0024 to 1.0051 | 1.0039 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 2024 | best_possible | 0.6465 | 0.5933 to 0.7008 | 0.6499 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 2024 | stored_mask | 1.0046 | 1.0037 to 1.0058 | 1.0034 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 2024 | shadow_map_1024 | 0.4042 | 0.3604 to 0.4844 | 0.4299 | 2.41 % | 1.50 % | 31.41 % |
| lucy_2m5 | 2024 | shadow_map_2048 | 0.3966 | 0.3539 to 0.4755 | 0.4228 | 0.86 % | 0.94 % | 19.27 % |
| lucy_2m5 | 2024 | shadow_map_4096 | 0.4577 | 0.4140 to 0.5596 | 0.4855 | 0.26 % | 0.62 % | 8.30 % |
| lucy_2m5 | 7 | any_hit_b | 0.9995 | 0.9991 to 1.0008 | 0.9993 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 7 | surface | 1.0038 | 1.0032 to 1.0051 | 1.0059 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 7 | surface_per_light | 1.0047 | 1.0043 to 1.0055 | 1.0063 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 7 | surface_static | 1.0033 | 1.0018 to 1.0049 | 1.0031 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 7 | best_possible | 0.6447 | 0.5929 to 0.7018 | 0.6484 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 7 | stored_mask | 1.0039 | 1.0023 to 1.0054 | 1.0027 | 0.00 % | 0.00 % | 0.00 % |
| lucy_2m5 | 7 | shadow_map_1024 | 0.4052 | 0.3612 to 0.4818 | 0.4311 | 2.41 % | 1.50 % | 31.41 % |
| lucy_2m5 | 7 | shadow_map_2048 | 0.3955 | 0.3533 to 0.4715 | 0.4220 | 0.86 % | 0.94 % | 19.27 % |
| lucy_2m5 | 7 | shadow_map_4096 | 0.4570 | 0.4111 to 0.5573 | 0.4858 | 0.26 % | 0.62 % | 8.30 % |
| thai_statue_2m5 | 1337 | any_hit_b | 0.9995 | 0.9976 to 1.0011 | 0.9992 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 1337 | surface | 1.0038 | 1.0031 to 1.0058 | 1.0074 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 1337 | surface_per_light | 1.0047 | 1.0031 to 1.0065 | 1.0083 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 1337 | surface_static | 1.0048 | 1.0022 to 1.0061 | 1.0045 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 1337 | best_possible | 0.6539 | 0.6270 to 0.7520 | 0.6574 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 1337 | stored_mask | 1.0045 | 1.0038 to 1.0068 | 1.0047 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 1337 | shadow_map_1024 | 0.5787 | 0.5336 to 0.6177 | 0.6094 | 2.91 % | 2.61 % | 38.01 % |
| thai_statue_2m5 | 1337 | shadow_map_2048 | 0.5730 | 0.5221 to 0.6047 | 0.6055 | 1.75 % | 1.89 % | 39.22 % |
| thai_statue_2m5 | 1337 | shadow_map_4096 | 0.7077 | 0.6305 to 0.7242 | 0.7466 | 0.90 % | 1.44 % | 26.69 % |
| thai_statue_2m5 | 2024 | any_hit_b | 0.9998 | 0.9991 to 1.0022 | 1.0009 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 2024 | surface | 1.0049 | 1.0032 to 1.0061 | 1.0090 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 2024 | surface_per_light | 1.0063 | 1.0047 to 1.0077 | 1.0078 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 2024 | surface_static | 1.0044 | 1.0034 to 1.0059 | 1.0045 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 2024 | best_possible | 0.6554 | 0.6221 to 0.7556 | 0.6592 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 2024 | stored_mask | 1.0046 | 1.0031 to 1.0057 | 1.0026 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 2024 | shadow_map_1024 | 0.5812 | 0.5333 to 0.6191 | 0.6138 | 2.91 % | 2.61 % | 38.01 % |
| thai_statue_2m5 | 2024 | shadow_map_2048 | 0.5752 | 0.5244 to 0.6100 | 0.6075 | 1.75 % | 1.89 % | 39.22 % |
| thai_statue_2m5 | 2024 | shadow_map_4096 | 0.7062 | 0.6377 to 0.7296 | 0.7487 | 0.90 % | 1.44 % | 26.69 % |
| thai_statue_2m5 | 7 | any_hit_b | 1.0006 | 0.9983 to 1.0018 | 0.9994 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 7 | surface | 1.0053 | 1.0037 to 1.0074 | 1.0085 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 7 | surface_per_light | 1.0062 | 1.0041 to 1.0075 | 1.0076 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 7 | surface_static | 1.0042 | 1.0032 to 1.0056 | 1.0039 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 7 | best_possible | 0.6539 | 0.6234 to 0.7509 | 0.6569 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 7 | stored_mask | 1.0063 | 1.0049 to 1.0072 | 1.0057 | 0.00 % | 0.00 % | 0.00 % |
| thai_statue_2m5 | 7 | shadow_map_1024 | 0.5798 | 0.5345 to 0.6149 | 0.6118 | 2.91 % | 2.61 % | 38.01 % |
| thai_statue_2m5 | 7 | shadow_map_2048 | 0.5728 | 0.5235 to 0.6057 | 0.6085 | 1.75 % | 1.89 % | 39.22 % |
| thai_statue_2m5 | 7 | shadow_map_4096 | 0.7040 | 0.6341 to 0.7284 | 0.7399 | 0.90 % | 1.44 % | 26.69 % |
| dragon_res1 | 1337 | any_hit_b | 1.0005 | 0.9989 to 1.0012 | 1.0001 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | surface | 1.0063 | 1.0048 to 1.0077 | 1.0095 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | surface_per_light | 1.0054 | 1.0032 to 1.0071 | 1.0064 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | surface_static | 1.0049 | 1.0040 to 1.0075 | 1.0052 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | best_possible | 0.7295 | 0.6808 to 0.7734 | 0.7319 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | stored_mask | 1.0052 | 1.0039 to 1.0068 | 1.0043 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | shadow_map_1024 | 0.2090 | 0.1784 to 0.2273 | 0.2382 | 2.43 % | 1.07 % | 17.61 % |
| dragon_res1 | 1337 | shadow_map_2048 | 0.2351 | 0.2038 to 0.2563 | 0.2641 | 0.80 % | 0.61 % | 7.45 % |
| dragon_res1 | 1337 | shadow_map_4096 | 0.3640 | 0.3027 to 0.3944 | 0.3980 | 0.28 % | 0.34 % | 2.99 % |
| dragon_res1 | 2024 | any_hit_b | 0.9998 | 0.9974 to 1.0012 | 0.9987 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 2024 | surface | 1.0060 | 1.0043 to 1.0077 | 1.0073 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 2024 | surface_per_light | 1.0054 | 1.0043 to 1.0067 | 1.0068 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 2024 | surface_static | 1.0047 | 1.0033 to 1.0065 | 1.0031 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 2024 | best_possible | 0.7295 | 0.6809 to 0.7774 | 0.7317 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 2024 | stored_mask | 1.0053 | 1.0036 to 1.0073 | 1.0045 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 2024 | shadow_map_1024 | 0.2070 | 0.1777 to 0.2239 | 0.2378 | 2.43 % | 1.07 % | 17.61 % |
| dragon_res1 | 2024 | shadow_map_2048 | 0.2332 | 0.2034 to 0.2558 | 0.2681 | 0.80 % | 0.61 % | 7.45 % |
| dragon_res1 | 2024 | shadow_map_4096 | 0.3643 | 0.3007 to 0.3937 | 0.3978 | 0.28 % | 0.34 % | 2.99 % |
| dragon_res1 | 7 | any_hit_b | 1.0014 | 0.9993 to 1.0023 | 1.0014 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 7 | surface | 1.0049 | 1.0042 to 1.0068 | 1.0091 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 7 | surface_per_light | 1.0066 | 1.0057 to 1.0083 | 1.0092 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 7 | surface_static | 1.0055 | 1.0042 to 1.0070 | 1.0055 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 7 | best_possible | 0.7308 | 0.6835 to 0.7775 | 0.7315 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 7 | stored_mask | 1.0059 | 1.0047 to 1.0079 | 1.0044 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 7 | shadow_map_1024 | 0.2084 | 0.1786 to 0.2251 | 0.2418 | 2.43 % | 1.07 % | 17.61 % |
| dragon_res1 | 7 | shadow_map_2048 | 0.2341 | 0.2037 to 0.2562 | 0.2682 | 0.80 % | 0.61 % | 7.45 % |
| dragon_res1 | 7 | shadow_map_4096 | 0.3662 | 0.3035 to 0.3933 | 0.4004 | 0.28 % | 0.34 % | 2.99 % |

## The far camera (6 radii, 45 degrees), reported only: the first version's load, first model seed

| statue | seed | arm | time ratio on_range (median) | 95 % range | ratio on wall time |
|---|---:|---|---:|---|---:|
| armadillo | 1337 | any_hit_b | 0.9998 | 0.9992 to 1.0009 | 0.9998 |
| armadillo | 1337 | surface | 1.0130 | 0.9860 to 1.0212 | 1.0480 |
| armadillo | 1337 | surface_per_light | 1.1307 | 1.1138 to 1.1580 | 1.1622 |
| armadillo | 1337 | surface_static | 0.9308 | 0.9052 to 0.9454 | 0.9303 |
| armadillo | 1337 | best_possible | 0.8368 | 0.8239 to 0.8517 | 0.8422 |
| armadillo | 1337 | stored_mask | 0.8036 | 0.7792 to 0.8247 | 0.8096 |
| armadillo | 1337 | shadow_map_1024 | 0.3461 | 0.3370 to 0.3708 | 0.4530 |
| armadillo | 1337 | shadow_map_2048 | 0.4915 | 0.4751 to 0.5075 | 0.5977 |
| armadillo | 1337 | shadow_map_4096 | 1.1588 | 1.1124 to 1.1851 | 1.2501 |
| happy_buddha | 1337 | any_hit_b | 1.0000 | 0.9994 to 1.0004 | 0.9989 |
| happy_buddha | 1337 | surface | 0.9744 | 0.9239 to 0.9955 | 1.0006 |
| happy_buddha | 1337 | surface_per_light | 1.1630 | 1.1359 to 1.1792 | 1.1803 |
| happy_buddha | 1337 | surface_static | 0.8677 | 0.8221 to 0.8962 | 0.8697 |
| happy_buddha | 1337 | best_possible | 0.7128 | 0.6946 to 0.7698 | 0.7178 |
| happy_buddha | 1337 | stored_mask | 0.6472 | 0.6027 to 0.6960 | 0.6548 |
| happy_buddha | 1337 | shadow_map_1024 | 0.4855 | 0.4601 to 0.5079 | 0.5545 |
| happy_buddha | 1337 | shadow_map_2048 | 0.5006 | 0.4708 to 0.5160 | 0.5677 |
| happy_buddha | 1337 | shadow_map_4096 | 0.7792 | 0.7418 to 0.8036 | 0.8447 |
| lucy_2m5 | 1337 | any_hit_b | 0.9997 | 0.9992 to 1.0002 | 1.0006 |
| lucy_2m5 | 1337 | surface | 1.2611 | 1.2026 to 1.2898 | 1.2769 |
| lucy_2m5 | 1337 | surface_per_light | 1.8926 | 1.7668 to 2.0194 | 1.8874 |
| lucy_2m5 | 1337 | surface_static | 0.9368 | 0.8963 to 0.9533 | 0.9355 |
| lucy_2m5 | 1337 | best_possible | 0.7303 | 0.6981 to 0.7553 | 0.7401 |
| lucy_2m5 | 1337 | stored_mask | 0.5656 | 0.5193 to 0.6008 | 0.5800 |
| lucy_2m5 | 1337 | shadow_map_1024 | 0.9579 | 0.8700 to 1.0664 | 1.0144 |
| lucy_2m5 | 1337 | shadow_map_2048 | 0.9369 | 0.8496 to 1.0432 | 0.9940 |
| lucy_2m5 | 1337 | shadow_map_4096 | 1.1481 | 1.0249 to 1.2796 | 1.1973 |
| thai_statue_2m5 | 1337 | any_hit_b | 0.9999 | 0.9994 to 1.0017 | 1.0004 |
| thai_statue_2m5 | 1337 | surface | 1.2741 | 1.2091 to 1.2843 | 1.2858 |
| thai_statue_2m5 | 1337 | surface_per_light | 1.9463 | 1.9093 to 2.0260 | 1.9424 |
| thai_statue_2m5 | 1337 | surface_static | 0.8660 | 0.8258 to 0.8993 | 0.8705 |
| thai_statue_2m5 | 1337 | best_possible | 0.6483 | 0.6183 to 0.6774 | 0.6599 |
| thai_statue_2m5 | 1337 | stored_mask | 0.5336 | 0.4927 to 0.5790 | 0.5451 |
| thai_statue_2m5 | 1337 | shadow_map_1024 | 1.1458 | 1.0694 to 1.1866 | 1.1986 |
| thai_statue_2m5 | 1337 | shadow_map_2048 | 1.1237 | 1.0366 to 1.1736 | 1.1832 |
| thai_statue_2m5 | 1337 | shadow_map_4096 | 1.3933 | 1.3108 to 1.4965 | 1.4394 |
| dragon_res1 | 1337 | any_hit_b | 1.0000 | 0.9995 to 1.0009 | 1.0001 |
| dragon_res1 | 1337 | surface | 0.9644 | 0.9138 to 0.9899 | 0.9860 |
| dragon_res1 | 1337 | surface_per_light | 1.1230 | 1.0509 to 1.1517 | 1.1372 |
| dragon_res1 | 1337 | surface_static | 0.8882 | 0.8373 to 0.8962 | 0.8891 |
| dragon_res1 | 1337 | best_possible | 0.7510 | 0.6958 to 0.7684 | 0.7553 |
| dragon_res1 | 1337 | stored_mask | 0.6647 | 0.6356 to 0.7018 | 0.6694 |
| dragon_res1 | 1337 | shadow_map_1024 | 0.3994 | 0.3780 to 0.4258 | 0.4704 |
| dragon_res1 | 1337 | shadow_map_2048 | 0.4737 | 0.4508 to 0.5093 | 0.5431 |
| dragon_res1 | 1337 | shadow_map_4096 | 0.7860 | 0.7538 to 0.9066 | 0.8545 |

## Time against the ray count, on_range frames (a flat pass shows as a large fixed share)

| statue | seed | arm | microseconds per 1000 rays | fixed microseconds | fixed share of the median frame | r2 |
|---|---:|---|---:|---:|---:|---:|
| armadillo | 1337 | any_hit | 1.636 | 786.6 | 37.3 % | 0.817 |
| armadillo | 1337 | surface | 1.447 | 786.4 | 39.1 % | 0.909 |
| armadillo | 1337 | shadow_map_2048 | 0.126 | 425.2 | 79.5 % | 0.851 |
| armadillo | 2024 | any_hit | 1.624 | 802.3 | 38.3 % | 0.816 |
| armadillo | 2024 | surface | 1.455 | 798.1 | 39.8 % | 0.908 |
| armadillo | 2024 | shadow_map_2048 | 0.124 | 426.1 | 79.9 % | 0.953 |
| armadillo | 7 | any_hit | 1.603 | 812.9 | 38.6 % | 0.816 |
| armadillo | 7 | surface | 1.444 | 783.5 | 39.7 % | 0.910 |
| armadillo | 7 | shadow_map_2048 | 0.121 | 427.3 | 80.2 % | 0.956 |
| happy_buddha | 1337 | any_hit | 2.091 | 1626.7 | 49.8 % | 0.571 |
| happy_buddha | 1337 | surface | 2.111 | 1196.8 | 44.4 % | 0.686 |
| happy_buddha | 1337 | shadow_map_2048 | 0.149 | 715.5 | 86.1 % | 0.798 |
| happy_buddha | 2024 | any_hit | 2.069 | 1659.2 | 50.7 % | 0.566 |
| happy_buddha | 2024 | surface | 2.039 | 1228.8 | 45.6 % | 0.690 |
| happy_buddha | 2024 | shadow_map_2048 | 0.140 | 724.5 | 87.0 % | 0.853 |
| happy_buddha | 7 | any_hit | 2.036 | 1652.6 | 51.0 % | 0.569 |
| happy_buddha | 7 | surface | 2.101 | 1177.1 | 43.6 % | 0.694 |
| happy_buddha | 7 | shadow_map_2048 | 0.132 | 723.8 | 87.7 % | 0.860 |
| lucy_2m5 | 1337 | any_hit | 3.585 | 1465.8 | 33.2 % | 0.779 |
| lucy_2m5 | 1337 | surface | 3.220 | 1580.1 | 38.4 % | 0.796 |
| lucy_2m5 | 1337 | shadow_map_2048 | 0.187 | 1534.4 | 91.2 % | 0.712 |
| lucy_2m5 | 2024 | any_hit | 3.551 | 1480.2 | 33.5 % | 0.778 |
| lucy_2m5 | 2024 | surface | 3.175 | 1576.5 | 38.7 % | 0.797 |
| lucy_2m5 | 2024 | shadow_map_2048 | 0.162 | 1545.9 | 92.2 % | 0.720 |
| lucy_2m5 | 7 | any_hit | 3.552 | 1463.8 | 33.4 % | 0.776 |
| lucy_2m5 | 7 | surface | 3.186 | 1556.0 | 38.5 % | 0.803 |
| lucy_2m5 | 7 | shadow_map_2048 | 0.170 | 1528.2 | 91.6 % | 0.747 |
| thai_statue_2m5 | 1337 | any_hit | 2.230 | 1563.8 | 53.9 % | 0.475 |
| thai_statue_2m5 | 1337 | surface | 2.276 | 1433.1 | 50.0 % | 0.530 |
| thai_statue_2m5 | 1337 | shadow_map_2048 | 0.145 | 1577.2 | 93.7 % | 0.503 |
| thai_statue_2m5 | 2024 | any_hit | 2.219 | 1573.4 | 54.4 % | 0.481 |
| thai_statue_2m5 | 2024 | surface | 2.250 | 1459.3 | 49.8 % | 0.528 |
| thai_statue_2m5 | 2024 | shadow_map_2048 | 0.147 | 1579.3 | 93.7 % | 0.590 |
| thai_statue_2m5 | 7 | any_hit | 2.202 | 1563.3 | 54.3 % | 0.479 |
| thai_statue_2m5 | 7 | surface | 2.246 | 1448.5 | 49.9 % | 0.531 |
| thai_statue_2m5 | 7 | shadow_map_2048 | 0.156 | 1559.0 | 93.3 % | 0.651 |
| dragon_res1 | 1337 | any_hit | 2.609 | 1350.9 | 39.8 % | 0.809 |
| dragon_res1 | 1337 | surface | 2.356 | 1107.8 | 37.4 % | 0.834 |
| dragon_res1 | 1337 | shadow_map_2048 | 0.148 | 698.8 | 85.6 % | 0.922 |
| dragon_res1 | 2024 | any_hit | 2.587 | 1374.1 | 40.2 % | 0.807 |
| dragon_res1 | 2024 | surface | 2.307 | 1145.8 | 38.6 % | 0.830 |
| dragon_res1 | 2024 | shadow_map_2048 | 0.142 | 703.0 | 87.0 % | 0.898 |
| dragon_res1 | 7 | any_hit | 2.562 | 1372.0 | 40.6 % | 0.804 |
| dragon_res1 | 7 | surface | 2.287 | 1140.1 | 38.4 % | 0.836 |
| dragon_res1 | 7 | shadow_map_2048 | 0.144 | 697.3 | 87.1 % | 0.916 |

## Time by part, on_range (median per frame, microseconds; share of the arm's frame)

For a ray arm: host step, scoring passes, shadow dispatches. For a shadow map: host step, depth passes, compare passes.

| statue | seed | arm | host | prepare passes | answer passes | total | part that costs most against any_hit |
|---|---:|---|---:|---:|---:|---:|---|
| armadillo | 1337 | any_hit | 0.6 (0.0 %) | 0.0 (0.0 %) | 2109.4 (100.0 %) | 2110.0 | none |
| armadillo | 1337 | any_hit_b | 0.6 (0.0 %) | 0.0 (0.0 %) | 2110.5 (100.0 %) | 2111.1 | gpu_shadow_us |
| armadillo | 1337 | surface | 12.8 (0.6 %) | 56.3 (2.8 %) | 1951.2 (96.6 %) | 2020.3 | gpu_score_us |
| armadillo | 1337 | surface_per_light | 12.1 (0.6 %) | 155.6 (7.4 %) | 1944.6 (92.1 %) | 2112.3 | gpu_score_us |
| armadillo | 1337 | surface_static | 0.6 (0.0 %) | 0.0 (0.0 %) | 1946.6 (100.0 %) | 1947.2 | none |
| armadillo | 1337 | best_possible | 0.6 (0.0 %) | 0.0 (0.0 %) | 1866.8 (100.0 %) | 1867.4 | none |
| armadillo | 1337 | stored_mask | 0.6 (0.0 %) | 0.0 (0.0 %) | 1745.4 (100.0 %) | 1746.0 | none |
| armadillo | 1337 | shadow_map_1024 | 1.4 (0.3 %) | 286.7 (69.5 %) | 124.4 (30.2 %) | 412.5 | gpu_score_us |
| armadillo | 1337 | shadow_map_2048 | 1.4 (0.3 %) | 399.4 (74.7 %) | 134.1 (25.1 %) | 534.9 | gpu_score_us |
| armadillo | 1337 | shadow_map_4096 | 1.5 (0.1 %) | 892.9 (85.1 %) | 154.6 (14.7 %) | 1049.1 | gpu_score_us |
| armadillo | 2024 | any_hit | 0.5 (0.0 %) | 0.0 (0.0 %) | 2097.2 (100.0 %) | 2097.7 | none |
| armadillo | 2024 | any_hit_b | 0.5 (0.0 %) | 0.0 (0.0 %) | 2097.7 (100.0 %) | 2098.2 | gpu_shadow_us |
| armadillo | 2024 | surface | 12.8 (0.6 %) | 56.3 (2.8 %) | 1942.0 (96.6 %) | 2011.1 | gpu_score_us |
| armadillo | 2024 | surface_per_light | 12.5 (0.6 %) | 154.6 (7.3 %) | 1940.0 (92.1 %) | 2107.1 | gpu_score_us |
| armadillo | 2024 | surface_static | 0.6 (0.0 %) | 0.0 (0.0 %) | 1944.6 (100.0 %) | 1945.2 | cpu_us |
| armadillo | 2024 | best_possible | 0.6 (0.0 %) | 0.0 (0.0 %) | 1846.3 (100.0 %) | 1846.9 | cpu_us |
| armadillo | 2024 | stored_mask | 0.6 (0.0 %) | 0.0 (0.0 %) | 1741.3 (100.0 %) | 1741.9 | cpu_us |
| armadillo | 2024 | shadow_map_1024 | 1.3 (0.3 %) | 287.7 (69.5 %) | 124.9 (30.2 %) | 414.0 | gpu_score_us |
| armadillo | 2024 | shadow_map_2048 | 1.3 (0.2 %) | 400.9 (74.7 %) | 134.1 (25.0 %) | 536.3 | gpu_score_us |
| armadillo | 2024 | shadow_map_4096 | 1.4 (0.1 %) | 894.5 (85.1 %) | 155.6 (14.8 %) | 1051.5 | gpu_score_us |
| armadillo | 7 | any_hit | 0.5 (0.0 %) | 0.0 (0.0 %) | 2098.7 (100.0 %) | 2099.2 | none |
| armadillo | 7 | any_hit_b | 0.5 (0.0 %) | 0.0 (0.0 %) | 2101.2 (100.0 %) | 2101.7 | gpu_shadow_us |
| armadillo | 7 | surface | 13.0 (0.7 %) | 56.3 (2.8 %) | 1907.2 (96.5 %) | 1976.5 | gpu_score_us |
| armadillo | 7 | surface_per_light | 12.5 (0.6 %) | 154.6 (7.5 %) | 1907.2 (91.9 %) | 2074.3 | gpu_score_us |
| armadillo | 7 | surface_static | 0.6 (0.0 %) | 0.0 (0.0 %) | 1904.6 (100.0 %) | 1905.2 | cpu_us |
| armadillo | 7 | best_possible | 0.6 (0.0 %) | 0.0 (0.0 %) | 1840.1 (100.0 %) | 1840.7 | cpu_us |
| armadillo | 7 | stored_mask | 0.6 (0.0 %) | 0.0 (0.0 %) | 1686.5 (100.0 %) | 1687.1 | cpu_us |
| armadillo | 7 | shadow_map_1024 | 1.3 (0.3 %) | 286.7 (69.3 %) | 125.4 (30.3 %) | 413.5 | gpu_score_us |
| armadillo | 7 | shadow_map_2048 | 1.4 (0.3 %) | 399.4 (74.7 %) | 134.1 (25.1 %) | 534.9 | gpu_score_us |
| armadillo | 7 | shadow_map_4096 | 1.4 (0.1 %) | 894.0 (85.1 %) | 154.6 (14.7 %) | 1050.0 | gpu_score_us |
| happy_buddha | 1337 | any_hit | 0.6 (0.0 %) | 0.0 (0.0 %) | 3262.5 (100.0 %) | 3263.1 | none |
| happy_buddha | 1337 | any_hit_b | 0.6 (0.0 %) | 0.0 (0.0 %) | 3263.0 (100.0 %) | 3263.6 | gpu_shadow_us |
| happy_buddha | 1337 | surface | 13.2 (0.5 %) | 127.0 (4.7 %) | 2584.6 (94.9 %) | 2724.8 | gpu_score_us |
| happy_buddha | 1337 | surface_per_light | 12.7 (0.4 %) | 378.9 (12.6 %) | 2604.0 (86.9 %) | 2995.6 | gpu_score_us |
| happy_buddha | 1337 | surface_static | 0.6 (0.0 %) | 0.0 (0.0 %) | 2592.3 (100.0 %) | 2592.9 | none |
| happy_buddha | 1337 | best_possible | 0.6 (0.0 %) | 0.0 (0.0 %) | 2165.8 (100.0 %) | 2166.4 | none |
| happy_buddha | 1337 | stored_mask | 0.6 (0.0 %) | 0.0 (0.0 %) | 1835.5 (100.0 %) | 1836.1 | none |
| happy_buddha | 1337 | shadow_map_1024 | 1.5 (0.2 %) | 700.9 (86.6 %) | 107.0 (13.2 %) | 809.4 | gpu_score_us |
| happy_buddha | 1337 | shadow_map_2048 | 1.5 (0.2 %) | 707.6 (85.8 %) | 115.7 (14.0 %) | 824.8 | gpu_score_us |
| happy_buddha | 1337 | shadow_map_4096 | 1.6 (0.1 %) | 1101.8 (89.0 %) | 135.2 (10.9 %) | 1238.6 | gpu_score_us |
| happy_buddha | 2024 | any_hit | 0.5 (0.0 %) | 0.0 (0.0 %) | 3265.5 (100.0 %) | 3266.0 | none |
| happy_buddha | 2024 | any_hit_b | 0.6 (0.0 %) | 0.0 (0.0 %) | 3267.1 (100.0 %) | 3267.7 | gpu_shadow_us |
| happy_buddha | 2024 | surface | 13.6 (0.5 %) | 126.0 (4.7 %) | 2554.9 (94.8 %) | 2694.4 | gpu_score_us |
| happy_buddha | 2024 | surface_per_light | 12.8 (0.4 %) | 380.9 (12.9 %) | 2550.3 (86.6 %) | 2944.0 | gpu_score_us |
| happy_buddha | 2024 | surface_static | 0.6 (0.0 %) | 0.0 (0.0 %) | 2557.4 (100.0 %) | 2558.0 | cpu_us |
| happy_buddha | 2024 | best_possible | 0.6 (0.0 %) | 0.0 (0.0 %) | 2177.0 (100.0 %) | 2177.6 | cpu_us |
| happy_buddha | 2024 | stored_mask | 0.6 (0.0 %) | 0.0 (0.0 %) | 1804.3 (100.0 %) | 1804.9 | cpu_us |
| happy_buddha | 2024 | shadow_map_1024 | 1.5 (0.2 %) | 704.5 (86.7 %) | 107.0 (13.2 %) | 813.0 | gpu_score_us |
| happy_buddha | 2024 | shadow_map_2048 | 1.5 (0.2 %) | 711.7 (85.9 %) | 115.7 (14.0 %) | 828.9 | gpu_score_us |
| happy_buddha | 2024 | shadow_map_4096 | 1.5 (0.1 %) | 1105.4 (89.1 %) | 134.1 (10.8 %) | 1241.1 | gpu_score_us |
| happy_buddha | 7 | any_hit | 0.6 (0.0 %) | 0.0 (0.0 %) | 3231.7 (100.0 %) | 3232.3 | none |
| happy_buddha | 7 | any_hit_b | 0.6 (0.0 %) | 0.0 (0.0 %) | 3232.3 (100.0 %) | 3232.9 | gpu_shadow_us |
| happy_buddha | 7 | surface | 14.3 (0.5 %) | 127.0 (4.7 %) | 2563.6 (94.8 %) | 2704.9 | gpu_score_us |
| happy_buddha | 7 | surface_per_light | 13.4 (0.5 %) | 379.9 (12.9 %) | 2561.5 (86.7 %) | 2954.8 | gpu_score_us |
| happy_buddha | 7 | surface_static | 0.6 (0.0 %) | 0.0 (0.0 %) | 2560.5 (100.0 %) | 2561.1 | none |
| happy_buddha | 7 | best_possible | 0.6 (0.0 %) | 0.0 (0.0 %) | 2151.4 (100.0 %) | 2152.0 | none |
| happy_buddha | 7 | stored_mask | 0.7 (0.0 %) | 0.0 (0.0 %) | 1809.4 (100.0 %) | 1810.1 | cpu_us |
| happy_buddha | 7 | shadow_map_1024 | 1.7 (0.2 %) | 697.3 (86.6 %) | 106.5 (13.2 %) | 805.5 | gpu_score_us |
| happy_buddha | 7 | shadow_map_2048 | 1.7 (0.2 %) | 702.5 (85.7 %) | 115.7 (14.1 %) | 819.9 | gpu_score_us |
| happy_buddha | 7 | shadow_map_4096 | 1.7 (0.1 %) | 1093.6 (89.0 %) | 134.1 (10.9 %) | 1229.5 | gpu_score_us |
| lucy_2m5 | 1337 | any_hit | 0.6 (0.0 %) | 0.0 (0.0 %) | 4417.5 (100.0 %) | 4418.1 | none |
| lucy_2m5 | 1337 | any_hit_b | 0.6 (0.0 %) | 0.0 (0.0 %) | 4415.0 (100.0 %) | 4415.6 | none |
| lucy_2m5 | 1337 | surface | 14.2 (0.3 %) | 440.3 (10.7 %) | 3674.6 (89.0 %) | 4129.1 | gpu_score_us |
| lucy_2m5 | 1337 | surface_per_light | 13.6 (0.3 %) | 1354.8 (26.6 %) | 3724.8 (73.1 %) | 5093.1 | gpu_score_us |
| lucy_2m5 | 1337 | surface_static | 0.7 (0.0 %) | 0.0 (0.0 %) | 3737.1 (100.0 %) | 3737.8 | cpu_us |
| lucy_2m5 | 1337 | best_possible | 0.7 (0.0 %) | 0.0 (0.0 %) | 2677.8 (100.0 %) | 2678.5 | cpu_us |
| lucy_2m5 | 1337 | stored_mask | 0.7 (0.0 %) | 0.0 (0.0 %) | 2095.6 (100.0 %) | 2096.3 | cpu_us |
| lucy_2m5 | 1337 | shadow_map_1024 | 1.7 (0.1 %) | 1604.6 (93.6 %) | 108.0 (6.3 %) | 1714.3 | gpu_score_us |
| lucy_2m5 | 1337 | shadow_map_2048 | 1.7 (0.1 %) | 1565.7 (93.1 %) | 114.7 (6.8 %) | 1682.1 | gpu_score_us |
| lucy_2m5 | 1337 | shadow_map_4096 | 1.7 (0.1 %) | 1906.2 (93.3 %) | 134.1 (6.6 %) | 2042.0 | gpu_score_us |
| lucy_2m5 | 2024 | any_hit | 0.6 (0.0 %) | 0.0 (0.0 %) | 4418.0 (100.0 %) | 4418.6 | none |
| lucy_2m5 | 2024 | any_hit_b | 0.7 (0.0 %) | 0.0 (0.0 %) | 4431.9 (100.0 %) | 4432.6 | gpu_shadow_us |
| lucy_2m5 | 2024 | surface | 15.1 (0.4 %) | 443.4 (10.9 %) | 3614.2 (88.7 %) | 4072.7 | gpu_score_us |
| lucy_2m5 | 2024 | surface_per_light | 14.5 (0.3 %) | 1360.9 (27.2 %) | 3621.9 (72.5 %) | 4997.3 | gpu_score_us |
| lucy_2m5 | 2024 | surface_static | 0.8 (0.0 %) | 0.0 (0.0 %) | 3623.4 (100.0 %) | 3624.2 | cpu_us |
| lucy_2m5 | 2024 | best_possible | 0.7 (0.0 %) | 0.0 (0.0 %) | 2683.4 (100.0 %) | 2684.1 | cpu_us |
| lucy_2m5 | 2024 | stored_mask | 0.7 (0.0 %) | 0.0 (0.0 %) | 1964.5 (100.0 %) | 1965.2 | cpu_us |
| lucy_2m5 | 2024 | shadow_map_1024 | 1.8 (0.1 %) | 1601.0 (93.6 %) | 108.5 (6.3 %) | 1711.4 | gpu_score_us |
| lucy_2m5 | 2024 | shadow_map_2048 | 1.7 (0.1 %) | 1560.6 (93.0 %) | 115.7 (6.9 %) | 1678.0 | gpu_score_us |
| lucy_2m5 | 2024 | shadow_map_4096 | 1.9 (0.1 %) | 1900.5 (93.4 %) | 133.1 (6.5 %) | 2035.6 | gpu_score_us |
| lucy_2m5 | 7 | any_hit | 0.7 (0.0 %) | 0.0 (0.0 %) | 4406.3 (100.0 %) | 4407.0 | none |
| lucy_2m5 | 7 | any_hit_b | 0.7 (0.0 %) | 0.0 (0.0 %) | 4366.3 (100.0 %) | 4367.0 | none |
| lucy_2m5 | 7 | surface | 14.9 (0.4 %) | 442.4 (10.9 %) | 3589.6 (88.7 %) | 4046.9 | gpu_score_us |
| lucy_2m5 | 7 | surface_per_light | 14.1 (0.3 %) | 1356.8 (27.4 %) | 3589.1 (72.4 %) | 4960.0 | gpu_score_us |
| lucy_2m5 | 7 | surface_static | 0.7 (0.0 %) | 0.0 (0.0 %) | 3594.8 (100.0 %) | 3595.5 | none |
| lucy_2m5 | 7 | best_possible | 0.7 (0.0 %) | 0.0 (0.0 %) | 2661.4 (100.0 %) | 2662.1 | none |
| lucy_2m5 | 7 | stored_mask | 0.7 (0.0 %) | 0.0 (0.0 %) | 1930.8 (100.0 %) | 1931.5 | none |
| lucy_2m5 | 7 | shadow_map_1024 | 1.8 (0.1 %) | 1585.2 (93.4 %) | 109.6 (6.5 %) | 1696.5 | gpu_score_us |
| lucy_2m5 | 7 | shadow_map_2048 | 1.7 (0.1 %) | 1546.2 (92.9 %) | 115.7 (7.0 %) | 1663.7 | gpu_score_us |
| lucy_2m5 | 7 | shadow_map_4096 | 1.8 (0.1 %) | 1884.7 (93.2 %) | 134.7 (6.7 %) | 2021.1 | gpu_score_us |
| thai_statue_2m5 | 1337 | any_hit | 0.6 (0.0 %) | 0.0 (0.0 %) | 2935.3 (100.0 %) | 2935.9 | none |
| thai_statue_2m5 | 1337 | any_hit_b | 0.6 (0.0 %) | 0.0 (0.0 %) | 2914.8 (100.0 %) | 2915.4 | none |
| thai_statue_2m5 | 1337 | surface | 13.6 (0.5 %) | 452.6 (15.8 %) | 2401.3 (83.7 %) | 2867.5 | gpu_score_us |
| thai_statue_2m5 | 1337 | surface_per_light | 13.0 (0.3 %) | 1355.8 (35.8 %) | 2416.6 (63.8 %) | 3785.4 | gpu_score_us |
| thai_statue_2m5 | 1337 | surface_static | 0.6 (0.0 %) | 0.0 (0.0 %) | 2414.6 (100.0 %) | 2415.2 | none |
| thai_statue_2m5 | 1337 | best_possible | 0.6 (0.0 %) | 0.0 (0.0 %) | 1975.3 (100.0 %) | 1975.9 | none |
| thai_statue_2m5 | 1337 | stored_mask | 0.6 (0.0 %) | 0.0 (0.0 %) | 1538.0 (100.0 %) | 1538.6 | none |
| thai_statue_2m5 | 1337 | shadow_map_1024 | 1.5 (0.1 %) | 1615.9 (94.2 %) | 98.3 (5.7 %) | 1715.7 | gpu_score_us |
| thai_statue_2m5 | 1337 | shadow_map_2048 | 1.6 (0.1 %) | 1578.0 (93.8 %) | 103.4 (6.1 %) | 1683.0 | gpu_score_us |
| thai_statue_2m5 | 1337 | shadow_map_4096 | 1.6 (0.1 %) | 1994.8 (94.4 %) | 116.2 (5.5 %) | 2112.6 | gpu_score_us |
| thai_statue_2m5 | 2024 | any_hit | 0.6 (0.0 %) | 0.0 (0.0 %) | 2906.1 (100.0 %) | 2906.7 | none |
| thai_statue_2m5 | 2024 | any_hit_b | 0.6 (0.0 %) | 0.0 (0.0 %) | 2895.4 (100.0 %) | 2896.0 | none |
| thai_statue_2m5 | 2024 | surface | 14.3 (0.5 %) | 450.6 (15.4 %) | 2461.7 (84.1 %) | 2926.6 | gpu_score_us |
| thai_statue_2m5 | 2024 | surface_per_light | 13.7 (0.4 %) | 1345.5 (35.2 %) | 2468.4 (64.5 %) | 3827.6 | gpu_score_us |
| thai_statue_2m5 | 2024 | surface_static | 0.7 (0.0 %) | 0.0 (0.0 %) | 2461.7 (100.0 %) | 2462.4 | cpu_us |
| thai_statue_2m5 | 2024 | best_possible | 0.6 (0.0 %) | 0.0 (0.0 %) | 1972.7 (100.0 %) | 1973.3 | none |
| thai_statue_2m5 | 2024 | stored_mask | 0.6 (0.0 %) | 0.0 (0.0 %) | 1536.5 (100.0 %) | 1537.1 | none |
| thai_statue_2m5 | 2024 | shadow_map_1024 | 1.6 (0.1 %) | 1615.9 (94.2 %) | 98.3 (5.7 %) | 1715.8 | gpu_score_us |
| thai_statue_2m5 | 2024 | shadow_map_2048 | 1.6 (0.1 %) | 1580.0 (93.8 %) | 102.4 (6.1 %) | 1684.0 | gpu_score_us |
| thai_statue_2m5 | 2024 | shadow_map_4096 | 1.6 (0.1 %) | 1996.8 (94.4 %) | 116.7 (5.5 %) | 2115.1 | gpu_score_us |
| thai_statue_2m5 | 7 | any_hit | 0.6 (0.0 %) | 0.0 (0.0 %) | 2879.0 (100.0 %) | 2879.6 | none |
| thai_statue_2m5 | 7 | any_hit_b | 0.6 (0.0 %) | 0.0 (0.0 %) | 2874.4 (100.0 %) | 2875.0 | none |
| thai_statue_2m5 | 7 | surface | 14.8 (0.5 %) | 453.6 (15.6 %) | 2433.0 (83.9 %) | 2901.5 | gpu_score_us |
| thai_statue_2m5 | 7 | surface_per_light | 13.9 (0.4 %) | 1356.8 (35.5 %) | 2450.4 (64.1 %) | 3821.1 | gpu_score_us |
| thai_statue_2m5 | 7 | surface_static | 0.7 (0.0 %) | 0.0 (0.0 %) | 2437.6 (100.0 %) | 2438.3 | cpu_us |
| thai_statue_2m5 | 7 | best_possible | 0.7 (0.0 %) | 0.0 (0.0 %) | 1951.2 (100.0 %) | 1951.9 | cpu_us |
| thai_statue_2m5 | 7 | stored_mask | 0.7 (0.0 %) | 0.0 (0.0 %) | 1516.5 (100.0 %) | 1517.2 | cpu_us |
| thai_statue_2m5 | 7 | shadow_map_1024 | 1.6 (0.1 %) | 1601.0 (94.1 %) | 98.3 (5.8 %) | 1700.9 | gpu_score_us |
| thai_statue_2m5 | 7 | shadow_map_2048 | 1.6 (0.1 %) | 1563.6 (93.8 %) | 102.4 (6.1 %) | 1667.6 | gpu_score_us |
| thai_statue_2m5 | 7 | shadow_map_4096 | 1.7 (0.1 %) | 1978.4 (94.4 %) | 115.7 (5.5 %) | 2095.8 | gpu_score_us |
| dragon_res1 | 1337 | any_hit | 0.6 (0.0 %) | 0.0 (0.0 %) | 3406.3 (100.0 %) | 3406.9 | none |
| dragon_res1 | 1337 | any_hit_b | 0.6 (0.0 %) | 0.0 (0.0 %) | 3410.4 (100.0 %) | 3411.0 | gpu_shadow_us |
| dragon_res1 | 1337 | surface | 13.3 (0.4 %) | 98.3 (3.3 %) | 2852.9 (96.2 %) | 2964.5 | gpu_score_us |
| dragon_res1 | 1337 | surface_per_light | 12.8 (0.4 %) | 294.9 (9.2 %) | 2886.7 (90.4 %) | 3194.4 | gpu_score_us |
| dragon_res1 | 1337 | surface_static | 0.7 (0.0 %) | 0.0 (0.0 %) | 2887.2 (100.0 %) | 2887.9 | cpu_us |
| dragon_res1 | 1337 | best_possible | 0.6 (0.0 %) | 0.0 (0.0 %) | 2478.6 (100.0 %) | 2479.2 | none |
| dragon_res1 | 1337 | stored_mask | 0.7 (0.0 %) | 0.0 (0.0 %) | 2346.5 (100.0 %) | 2347.2 | cpu_us |
| dragon_res1 | 1337 | shadow_map_1024 | 1.5 (0.2 %) | 577.5 (83.3 %) | 114.7 (16.5 %) | 693.7 | gpu_score_us |
| dragon_res1 | 1337 | shadow_map_2048 | 1.5 (0.2 %) | 691.2 (84.6 %) | 123.9 (15.2 %) | 816.6 | gpu_score_us |
| dragon_res1 | 1337 | shadow_map_4096 | 1.6 (0.1 %) | 1127.9 (88.4 %) | 146.4 (11.5 %) | 1276.0 | gpu_score_us |
| dragon_res1 | 2024 | any_hit | 0.6 (0.0 %) | 0.0 (0.0 %) | 3424.3 (100.0 %) | 3424.9 | none |
| dragon_res1 | 2024 | any_hit_b | 0.6 (0.0 %) | 0.0 (0.0 %) | 3413.5 (100.0 %) | 3414.1 | none |
| dragon_res1 | 2024 | surface | 13.8 (0.5 %) | 97.3 (3.3 %) | 2861.1 (96.3 %) | 2972.1 | gpu_score_us |
| dragon_res1 | 2024 | surface_per_light | 13.4 (0.4 %) | 297.5 (9.4 %) | 2850.3 (90.2 %) | 3161.2 | gpu_score_us |
| dragon_res1 | 2024 | surface_static | 0.7 (0.0 %) | 0.0 (0.0 %) | 2848.3 (100.0 %) | 2849.0 | cpu_us |
| dragon_res1 | 2024 | best_possible | 0.6 (0.0 %) | 0.0 (0.0 %) | 2473.5 (100.0 %) | 2474.1 | none |
| dragon_res1 | 2024 | stored_mask | 0.7 (0.0 %) | 0.0 (0.0 %) | 2202.6 (100.0 %) | 2203.3 | cpu_us |
| dragon_res1 | 2024 | shadow_map_1024 | 1.6 (0.2 %) | 577.5 (83.1 %) | 115.7 (16.7 %) | 694.8 | gpu_score_us |
| dragon_res1 | 2024 | shadow_map_2048 | 1.5 (0.2 %) | 691.2 (84.5 %) | 124.9 (15.3 %) | 817.6 | gpu_score_us |
| dragon_res1 | 2024 | shadow_map_4096 | 1.7 (0.1 %) | 1123.3 (88.3 %) | 146.4 (11.5 %) | 1271.5 | gpu_score_us |
| dragon_res1 | 7 | any_hit | 0.6 (0.0 %) | 0.0 (0.0 %) | 3381.8 (100.0 %) | 3382.4 | none |
| dragon_res1 | 7 | any_hit_b | 0.6 (0.0 %) | 0.0 (0.0 %) | 3396.6 (100.0 %) | 3397.2 | gpu_shadow_us |
| dragon_res1 | 7 | surface | 14.4 (0.5 %) | 97.3 (3.3 %) | 2862.6 (96.2 %) | 2974.2 | gpu_score_us |
| dragon_res1 | 7 | surface_per_light | 13.5 (0.4 %) | 292.9 (9.3 %) | 2849.3 (90.3 %) | 3155.6 | gpu_score_us |
| dragon_res1 | 7 | surface_static | 0.7 (0.0 %) | 0.0 (0.0 %) | 2846.2 (100.0 %) | 2846.9 | cpu_us |
| dragon_res1 | 7 | best_possible | 0.6 (0.0 %) | 0.0 (0.0 %) | 2455.6 (100.0 %) | 2456.2 | none |
| dragon_res1 | 7 | stored_mask | 0.7 (0.0 %) | 0.0 (0.0 %) | 2179.6 (100.0 %) | 2180.3 | cpu_us |
| dragon_res1 | 7 | shadow_map_1024 | 1.6 (0.2 %) | 573.4 (83.1 %) | 114.7 (16.6 %) | 689.7 | gpu_score_us |
| dragon_res1 | 7 | shadow_map_2048 | 1.6 (0.2 %) | 687.1 (84.4 %) | 124.9 (15.4 %) | 813.6 | gpu_score_us |
| dragon_res1 | 7 | shadow_map_4096 | 1.7 (0.1 %) | 1121.8 (88.3 %) | 147.5 (11.6 %) | 1270.9 | gpu_score_us |

Break-even of the surface arm (its host step and scoring pass, over the shadow-dispatch time it saves; below 1 the scoring pays for itself):

- armadillo|1337: 0.433
- armadillo|2024: 0.442
- armadillo|7: 0.359
- happy_buddha|1337: 0.206
- happy_buddha|2024: 0.196
- happy_buddha|7: 0.211
- lucy_2m5|1337: 0.611
- lucy_2m5|2024: 0.570
- lucy_2m5|7: 0.559
- thai_statue_2m5|1337: 0.872
- thai_statue_2m5|2024: 1.045
- thai_statue_2m5|7: 1.049
- dragon_res1|1337: 0.201
- dragon_res1|2024: 0.196
- dragon_res1|7: 0.214

A/A control (any_hit_b / any_hit, on_range frames; per statue and seed):

- armadillo|1337: ratio 1.00039, half-width 0.00112, clean
- armadillo|2024: ratio 0.99905, half-width 0.00127, clean
- armadillo|7: ratio 0.99906, half-width 0.00099, clean
- happy_buddha|1337: ratio 0.99959, half-width 0.00118, clean
- happy_buddha|2024: ratio 0.99939, half-width 0.00149, clean
- happy_buddha|7: ratio 0.99991, half-width 0.00140, clean
- lucy_2m5|1337: ratio 0.99974, half-width 0.00109, clean
- lucy_2m5|2024: ratio 1.00026, half-width 0.00105, clean
- lucy_2m5|7: ratio 1.00032, half-width 0.00121, clean
- thai_statue_2m5|1337: ratio 1.00031, half-width 0.00189, clean
- thai_statue_2m5|2024: ratio 1.00007, half-width 0.00096, clean
- thai_statue_2m5|7: ratio 1.00019, half-width 0.00164, clean
- dragon_res1|1337: ratio 0.99996, half-width 0.00100, clean
- dragon_res1|2024: ratio 0.99901, half-width 0.00112, clean
- dragon_res1|7: ratio 0.99998, half-width 0.00200, clean

Gated lights against idea 183's eyes on the same distance shell (smallest and median angle, degrees):

- armadillo: training eyes 0.40 / 2.95, held eyes 1.44 / 13.79 (108 lights)
- happy_buddha: training eyes 0.59 / 2.91, held eyes 2.59 / 14.12 (108 lights)
- lucy_2m5: training eyes 0.19 / 3.12, held eyes 0.89 / 13.72 (108 lights)
- thai_statue_2m5: training eyes 0.54 / 3.37, held eyes 1.46 / 13.60 (108 lights)
- dragon_res1: training eyes 0.40 / 2.97, held eyes 1.94 / 13.81 (108 lights)

Checks before timing (the verify stage):

- armadillo: 94542314 rays, GPU answers equal the CPU walk; on idea 197's lights 12.71 % of weighted tests skipped, idea 197's record 12.71 %, difference +0.00 points; 0 rays with other test counts than the CPU walk; 0 cells scored in a step unlike scored once
- happy_buddha: 79448975 rays, GPU answers equal the CPU walk; on idea 197's lights 19.20 % of weighted tests skipped, idea 197's record 19.20 %, difference +0.00 points; 0 rays with other test counts than the CPU walk; 0 cells scored in a step unlike scored once
- lucy_2m5: 82799339 rays, GPU answers equal the CPU walk; on idea 197's lights 15.66 % of weighted tests skipped, idea 197's record 15.66 %, difference +0.00 points; 0 rays with other test counts than the CPU walk; 0 cells scored in a step unlike scored once
- thai_statue_2m5: 76652121 rays, GPU answers equal the CPU walk; on idea 197's lights 18.30 % of weighted tests skipped, idea 197's record 18.30 %, difference +0.00 points; 0 rays with other test counts than the CPU walk; 0 cells scored in a step unlike scored once
- dragon_res1: 99489804 rays, GPU answers equal the CPU walk; on idea 197's lights 16.86 % of weighted tests skipped, idea 197's record 16.86 %, difference +0.00 points; 0 rays with other test counts than the CPU walk; 0 cells scored in a step unlike scored once

The scoring pass in its builds, the scoring on the CPU beside the GPU, and the host maths in two parts: see the profile stage (profile_shares.json). Screenshots: the shots stage; read them before accepting a result.

