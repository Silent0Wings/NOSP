# Idea 223, shadow rays with the learned surface on small statues (full run)

Gate reading: at least 4 statue must satisfy surface_median_ratio_worst_seed < 1 and surface_upper_ratio_worst_seed < 1: 5/5 pass

Size limit of the claim, stated before the run: statues up to 1100000 triangles. Nothing above 1.1 million triangles is claimed.

Scoring pass of the surface arm: vertex. Renderer: NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2 (GL 4.3).

## Gate: per statue, the gated set (on_range, filled frame of 3 moving lights), worst of the model seeds

5 of 5 statues pass; the gate needs at least 4 of 5 statues.

| statue | triangles | cells | largest median (surface / any_hit per frame) | largest upper end (95 %) | pass |
|---|---:|---:|---:|---:|---|
| armadillo | 345944 | 5406 | 0.9480 (seed 1337) | 0.9645 (seed 2024) | pass |
| dragon_res1 | 871414 | 13616 | 0.8704 (seed 1337) | 0.8921 (seed 7) | pass |
| happy_buddha | 1087474 | 16992 | 0.8731 (seed 7) | 0.9145 (seed 1337) | pass |
| lucy_1m | 996938 | 15578 | 0.9339 (seed 2024) | 0.9548 (seed 2024) | pass |
| thai_statue_1m | 1018158 | 15909 | 0.9695 (seed 1337) | 0.9873 (seed 1337) | pass |

## Controls

A/A control (any_hit_b / any_hit, on_range frames; per statue and seed):

- armadillo|1337: ratio 0.99972, half-width 0.00101, clean
- armadillo|2024: ratio 0.99890, half-width 0.00103, clean
- armadillo|7: ratio 0.99957, half-width 0.00124, clean
- dragon_res1|1337: ratio 0.99976, half-width 0.00069, clean
- dragon_res1|2024: ratio 1.00077, half-width 0.00137, clean
- dragon_res1|7: ratio 1.00106, half-width 0.00078, clean
- happy_buddha|1337: ratio 0.99962, half-width 0.00083, clean
- happy_buddha|2024: ratio 1.00004, half-width 0.00149, clean
- happy_buddha|7: ratio 0.99955, half-width 0.00085, clean
- lucy_1m|1337: ratio 1.00039, half-width 0.00099, clean
- lucy_1m|2024: ratio 0.99948, half-width 0.00114, clean
- lucy_1m|7: ratio 0.99923, half-width 0.00120, clean
- thai_statue_1m|1337: ratio 1.00078, half-width 0.00060, clean
- thai_statue_1m|2024: ratio 1.00017, half-width 0.00078, clean
- thai_statue_1m|7: ratio 0.99976, half-width 0.00115, clean

Pins checked: 45; hashes of the two new statues' files checked by every later stage: 18 files.
Turbo before the timing: yes; after: yes (Turbo).

Checks before timing, per statue:

- armadillo: GPU answers equal the CPU walk (26079799 rays); ray floor: median 238714 rays per light (filled); nearest camera to winner 183's held views 5.03 deg, to idea 216's views 5.34 deg; check 2: 12.71 % of weighted tests skipped, idea 197's record 12.71 %, difference +0.00 points
- dragon_res1: GPU answers equal the CPU walk (25270933 rays); ray floor: median 238593 rays per light (filled); nearest camera to winner 183's held views 5.01 deg, to idea 216's views 6.77 deg; check 2: 16.86 % of weighted tests skipped, idea 197's record 16.86 %, difference +0.00 points
- happy_buddha: GPU answers equal the CPU walk (31291770 rays); ray floor: median 223908 rays per light (filled); nearest camera to winner 183's held views 5.74 deg, to idea 216's views 5.95 deg; check 2: 19.20 % of weighted tests skipped, idea 197's record 19.20 %, difference +0.00 points
- lucy_1m: GPU answers equal the CPU walk (27453133 rays); ray floor: median 240064 rays per light (filled); nearest camera to winner 183's held views 5.33 deg, to idea 216's views n/a; check 2: 14.39 % of weighted tests skipped, counted, not compared
- thai_statue_1m: GPU answers equal the CPU walk (25487896 rays); ray floor: median 227353 rays per light (filled); nearest camera to winner 183's held views 5.20 deg, to idea 216's views n/a; check 2: 15.97 % of weighted tests skipped, counted, not compared

## Time by part, seed 1337, on_range (median per frame, microseconds; share of the arm's frame)

| statue | arm | host | scoring pass | shadow dispatch | total | scoring pass as share of the frame |
|---|---|---:|---:|---:|---:|---:|
| armadillo | any_hit | 0.5 (0.0 %) | 0.0 (0.0 %) | 1944.6 (100.0 %) | 1945.1 | - |
| armadillo | surface | 9.7 (0.5 %) | 55.3 (3.1 %) | 1736.7 (96.4 %) | 1801.7 | 3.1 % |
| dragon_res1 | any_hit | 0.5 (0.0 %) | 0.0 (0.0 %) | 2849.8 (100.0 %) | 2850.3 | - |
| dragon_res1 | surface | 10.2 (0.4 %) | 97.3 (3.8 %) | 2420.2 (95.7 %) | 2527.7 | 3.8 % |
| happy_buddha | any_hit | 0.5 (0.0 %) | 0.0 (0.0 %) | 3420.2 (100.0 %) | 3420.7 | - |
| happy_buddha | surface | 10.4 (0.4 %) | 127.0 (4.4 %) | 2750.0 (95.2 %) | 2887.3 | 4.4 % |
| lucy_1m | any_hit | 0.5 (0.0 %) | 0.0 (0.0 %) | 3128.3 (100.0 %) | 3128.8 | - |
| lucy_1m | surface | 10.4 (0.4 %) | 109.6 (4.2 %) | 2495.0 (95.4 %) | 2615.0 | 4.2 % |
| thai_statue_1m | any_hit | 0.5 (0.0 %) | 0.0 (0.0 %) | 2213.9 (100.0 %) | 2214.4 | - |
| thai_statue_1m | surface | 10.1 (0.5 %) | 112.6 (5.4 %) | 1979.9 (94.2 %) | 2102.6 | 5.4 % |

Break-even of the surface arm (its host step and scoring pass, over the shadow-dispatch time it saves; below 1 the scoring pays for itself):

- armadillo|1337: 0.310
- armadillo|2024: 0.354
- armadillo|7: 0.270
- dragon_res1|1337: 0.249
- dragon_res1|2024: 0.235
- dragon_res1|7: 0.223
- happy_buddha|1337: 0.204
- happy_buddha|2024: 0.192
- happy_buddha|7: 0.202
- lucy_1m|1337: 0.189
- lucy_1m|2024: 0.212
- lucy_1m|7: 0.206
- thai_statue_1m|1337: 0.522
- thai_statue_1m|2024: 0.585
- thai_statue_1m|7: 0.492

## Inference

The scoring pass runs on the GPU inside the timed frame (the answer is used on the GPU). Beside it, the same scoring on the CPU (AVX2) from the profile stage:

- armadillo: GPU scoring pass 55.3 microseconds per frame of 3 lights
- dragon_res1: GPU scoring pass 97.3 microseconds per frame of 3 lights
- happy_buddha: GPU scoring pass 127.0 microseconds per frame of 3 lights
- lucy_1m: GPU scoring pass 109.6 microseconds per frame of 3 lights
- thai_statue_1m: GPU scoring pass 112.6 microseconds per frame of 3 lights
- profile statue armadillo: scoring pass for a frame on the GPU, vertex build 52.2 and compute build 59.4 microseconds; the CPU scoring of one light 154.7 microseconds (464.1 for the 3 lights of a frame)

## Every arm against any_hit, on_range, per frame (reported; time ratio first, wrong answers beside it)

| statue | seed | arm | time ratio (median) | 95 % range (views resampled) | ratio on wall time | lit wrongly shadowed (of lit) | shadowed wrongly lit (of shadowed) |
|---|---:|---|---:|---|---:|---:|---:|
| armadillo | 1337 | any_hit_b | 0.9997 | 0.9989 to 1.0010 | 0.9985 | 0.00 % | 0.00 % |
| armadillo | 1337 | surface | 0.9480 | 0.9308 to 0.9642 | 0.9579 | 0.25 % | 0.00 % |
| armadillo | 1337 | surface_per_light | 1.0010 | 0.9826 to 1.0218 | 1.0110 | 0.25 % | 0.00 % |
| armadillo | 1337 | surface_static | 0.9134 | 0.8965 to 0.9326 | 0.9144 | 0.25 % | 0.00 % |
| armadillo | 1337 | best_possible | 0.8575 | 0.8040 to 0.8737 | 0.8613 | 0.00 % | 0.00 % |
| armadillo | 1337 | stored_mask | 0.7940 | 0.7614 to 0.8392 | 0.8012 | 2.92 % | 0.00 % |
| armadillo | 1337 | shadow_map_1024 | 0.1986 | 0.1837 to 0.2163 | 0.2426 | 2.08 % | 1.74 % |
| armadillo | 1337 | shadow_map_2048 | 0.2626 | 0.2409 to 0.2867 | 0.3095 | 0.69 % | 1.02 % |
| armadillo | 1337 | shadow_map_4096 | 0.5254 | 0.4854 to 0.6004 | 0.5717 | 0.23 % | 0.60 % |
| armadillo | 2024 | any_hit_b | 0.9989 | 0.9982 to 1.0003 | 0.9996 | 0.00 % | 0.00 % |
| armadillo | 2024 | surface | 0.9467 | 0.9239 to 0.9645 | 0.9582 | 0.22 % | 0.00 % |
| armadillo | 2024 | surface_per_light | 0.9951 | 0.9840 to 1.0144 | 1.0071 | 0.22 % | 0.00 % |
| armadillo | 2024 | surface_static | 0.9137 | 0.8853 to 0.9338 | 0.9145 | 0.22 % | 0.00 % |
| armadillo | 2024 | best_possible | 0.8553 | 0.8017 to 0.8750 | 0.8550 | 0.00 % | 0.00 % |
| armadillo | 2024 | stored_mask | 0.7930 | 0.7635 to 0.8304 | 0.7969 | 2.84 % | 0.00 % |
| armadillo | 2024 | shadow_map_1024 | 0.1988 | 0.1851 to 0.2154 | 0.2455 | 2.08 % | 1.74 % |
| armadillo | 2024 | shadow_map_2048 | 0.2632 | 0.2412 to 0.2872 | 0.3086 | 0.69 % | 1.02 % |
| armadillo | 2024 | shadow_map_4096 | 0.5259 | 0.4834 to 0.6015 | 0.5701 | 0.23 % | 0.60 % |
| armadillo | 7 | any_hit_b | 0.9996 | 0.9981 to 1.0005 | 1.0005 | 0.00 % | 0.00 % |
| armadillo | 7 | surface | 0.9435 | 0.9183 to 0.9635 | 0.9565 | 0.31 % | 0.00 % |
| armadillo | 7 | surface_per_light | 0.9919 | 0.9799 to 1.0091 | 1.0033 | 0.31 % | 0.00 % |
| armadillo | 7 | surface_static | 0.9136 | 0.8849 to 0.9276 | 0.9138 | 0.31 % | 0.00 % |
| armadillo | 7 | best_possible | 0.8542 | 0.8034 to 0.8743 | 0.8576 | 0.00 % | 0.00 % |
| armadillo | 7 | stored_mask | 0.7787 | 0.7530 to 0.8437 | 0.7865 | 3.15 % | 0.00 % |
| armadillo | 7 | shadow_map_1024 | 0.1985 | 0.1848 to 0.2153 | 0.2468 | 2.08 % | 1.74 % |
| armadillo | 7 | shadow_map_2048 | 0.2601 | 0.2408 to 0.2879 | 0.3096 | 0.69 % | 1.02 % |
| armadillo | 7 | shadow_map_4096 | 0.5207 | 0.4781 to 0.6049 | 0.5675 | 0.23 % | 0.60 % |
| dragon_res1 | 1337 | any_hit_b | 0.9998 | 0.9996 to 1.0009 | 0.9991 | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | surface | 0.8704 | 0.8195 to 0.8921 | 0.8802 | 0.42 % | 0.00 % |
| dragon_res1 | 1337 | surface_per_light | 0.9378 | 0.8892 to 0.9652 | 0.9474 | 0.42 % | 0.00 % |
| dragon_res1 | 1337 | surface_static | 0.8190 | 0.7874 to 0.8492 | 0.8256 | 0.42 % | 0.00 % |
| dragon_res1 | 1337 | best_possible | 0.7139 | 0.6837 to 0.7343 | 0.7184 | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | stored_mask | 0.6295 | 0.6140 to 0.6582 | 0.6371 | 6.61 % | 0.00 % |
| dragon_res1 | 1337 | shadow_map_1024 | 0.2213 | 0.1997 to 0.2545 | 0.2543 | 2.87 % | 0.92 % |
| dragon_res1 | 1337 | shadow_map_2048 | 0.2588 | 0.2317 to 0.2989 | 0.2918 | 0.97 % | 0.52 % |
| dragon_res1 | 1337 | shadow_map_4096 | 0.4070 | 0.3673 to 0.4465 | 0.4426 | 0.32 % | 0.29 % |
| dragon_res1 | 2024 | any_hit_b | 1.0008 | 0.9990 to 1.0017 | 1.0004 | 0.00 % | 0.00 % |
| dragon_res1 | 2024 | surface | 0.8580 | 0.8320 to 0.8859 | 0.8696 | 0.48 % | 0.00 % |
| dragon_res1 | 2024 | surface_per_light | 0.9368 | 0.8978 to 0.9597 | 0.9458 | 0.48 % | 0.00 % |
| dragon_res1 | 2024 | surface_static | 0.8234 | 0.7838 to 0.8469 | 0.8250 | 0.48 % | 0.00 % |
| dragon_res1 | 2024 | best_possible | 0.7166 | 0.6817 to 0.7386 | 0.7187 | 0.00 % | 0.00 % |
| dragon_res1 | 2024 | stored_mask | 0.6230 | 0.6004 to 0.6624 | 0.6276 | 7.04 % | 0.00 % |
| dragon_res1 | 2024 | shadow_map_1024 | 0.2217 | 0.1991 to 0.2540 | 0.2543 | 2.87 % | 0.92 % |
| dragon_res1 | 2024 | shadow_map_2048 | 0.2594 | 0.2318 to 0.2993 | 0.2919 | 0.97 % | 0.52 % |
| dragon_res1 | 2024 | shadow_map_4096 | 0.4094 | 0.3667 to 0.4453 | 0.4441 | 0.32 % | 0.29 % |
| dragon_res1 | 7 | any_hit_b | 1.0011 | 1.0000 to 1.0016 | 1.0002 | 0.00 % | 0.00 % |
| dragon_res1 | 7 | surface | 0.8685 | 0.8254 to 0.8921 | 0.8778 | 0.43 % | 0.00 % |
| dragon_res1 | 7 | surface_per_light | 0.9385 | 0.8984 to 0.9661 | 0.9469 | 0.43 % | 0.00 % |
| dragon_res1 | 7 | surface_static | 0.8283 | 0.7896 to 0.8536 | 0.8327 | 0.43 % | 0.00 % |
| dragon_res1 | 7 | best_possible | 0.7148 | 0.6833 to 0.7391 | 0.7191 | 0.00 % | 0.00 % |
| dragon_res1 | 7 | stored_mask | 0.6310 | 0.5989 to 0.6580 | 0.6369 | 6.77 % | 0.00 % |
| dragon_res1 | 7 | shadow_map_1024 | 0.2214 | 0.1998 to 0.2539 | 0.2523 | 2.87 % | 0.92 % |
| dragon_res1 | 7 | shadow_map_2048 | 0.2588 | 0.2314 to 0.2985 | 0.2904 | 0.97 % | 0.52 % |
| dragon_res1 | 7 | shadow_map_4096 | 0.4059 | 0.3689 to 0.4470 | 0.4400 | 0.32 % | 0.29 % |
| happy_buddha | 1337 | any_hit_b | 0.9996 | 0.9987 to 1.0003 | 0.9995 | 0.00 % | 0.00 % |
| happy_buddha | 1337 | surface | 0.8718 | 0.8282 to 0.9145 | 0.8829 | 0.23 % | 0.00 % |
| happy_buddha | 1337 | surface_per_light | 0.9726 | 0.9075 to 1.0036 | 0.9778 | 0.23 % | 0.00 % |
| happy_buddha | 1337 | surface_static | 0.8354 | 0.7847 to 0.8722 | 0.8369 | 0.23 % | 0.00 % |
| happy_buddha | 1337 | best_possible | 0.7081 | 0.6597 to 0.7556 | 0.7107 | 0.00 % | 0.00 % |
| happy_buddha | 1337 | stored_mask | 0.5786 | 0.5185 to 0.6124 | 0.5833 | 8.84 % | 0.00 % |
| happy_buddha | 1337 | shadow_map_1024 | 0.2418 | 0.2239 to 0.2977 | 0.2695 | 2.68 % | 0.87 % |
| happy_buddha | 1337 | shadow_map_2048 | 0.2475 | 0.2274 to 0.3054 | 0.2765 | 1.09 % | 0.48 % |
| happy_buddha | 1337 | shadow_map_4096 | 0.3679 | 0.3359 to 0.4545 | 0.4007 | 0.49 % | 0.27 % |
| happy_buddha | 2024 | any_hit_b | 1.0000 | 0.9984 to 1.0014 | 1.0004 | 0.00 % | 0.00 % |
| happy_buddha | 2024 | surface | 0.8522 | 0.8065 to 0.9010 | 0.8601 | 0.34 % | 0.00 % |
| happy_buddha | 2024 | surface_per_light | 0.9364 | 0.8876 to 0.9997 | 0.9428 | 0.34 % | 0.00 % |
| happy_buddha | 2024 | surface_static | 0.8122 | 0.7642 to 0.8573 | 0.8156 | 0.34 % | 0.00 % |
| happy_buddha | 2024 | best_possible | 0.7057 | 0.6604 to 0.7540 | 0.7058 | 0.00 % | 0.00 % |
| happy_buddha | 2024 | stored_mask | 0.5859 | 0.5245 to 0.6077 | 0.5921 | 9.23 % | 0.00 % |
| happy_buddha | 2024 | shadow_map_1024 | 0.2423 | 0.2235 to 0.2979 | 0.2712 | 2.68 % | 0.87 % |
| happy_buddha | 2024 | shadow_map_2048 | 0.2483 | 0.2278 to 0.3049 | 0.2793 | 1.09 % | 0.48 % |
| happy_buddha | 2024 | shadow_map_4096 | 0.3693 | 0.3365 to 0.4550 | 0.4036 | 0.49 % | 0.27 % |
| happy_buddha | 7 | any_hit_b | 0.9995 | 0.9988 to 1.0005 | 1.0000 | 0.00 % | 0.00 % |
| happy_buddha | 7 | surface | 0.8731 | 0.8273 to 0.9101 | 0.8804 | 0.21 % | 0.00 % |
| happy_buddha | 7 | surface_per_light | 0.9688 | 0.9008 to 1.0065 | 0.9731 | 0.21 % | 0.00 % |
| happy_buddha | 7 | surface_static | 0.8314 | 0.7784 to 0.8676 | 0.8324 | 0.21 % | 0.00 % |
| happy_buddha | 7 | best_possible | 0.7068 | 0.6602 to 0.7531 | 0.7110 | 0.00 % | 0.00 % |
| happy_buddha | 7 | stored_mask | 0.5759 | 0.5228 to 0.6227 | 0.5805 | 8.80 % | 0.00 % |
| happy_buddha | 7 | shadow_map_1024 | 0.2428 | 0.2236 to 0.2988 | 0.2708 | 2.68 % | 0.87 % |
| happy_buddha | 7 | shadow_map_2048 | 0.2478 | 0.2281 to 0.3063 | 0.2784 | 1.09 % | 0.48 % |
| happy_buddha | 7 | shadow_map_4096 | 0.3691 | 0.3362 to 0.4563 | 0.4015 | 0.49 % | 0.27 % |
| lucy_1m | 1337 | any_hit_b | 1.0004 | 0.9992 to 1.0012 | 0.9996 | 0.00 % | 0.00 % |
| lucy_1m | 1337 | surface | 0.9261 | 0.9058 to 0.9529 | 0.9401 | 0.31 % | 0.00 % |
| lucy_1m | 1337 | surface_per_light | 1.0031 | 0.9718 to 1.0319 | 1.0105 | 0.31 % | 0.00 % |
| lucy_1m | 1337 | surface_static | 0.8819 | 0.8557 to 0.9121 | 0.8825 | 0.31 % | 0.00 % |
| lucy_1m | 1337 | best_possible | 0.7402 | 0.6918 to 0.7893 | 0.7441 | 0.00 % | 0.00 % |
| lucy_1m | 1337 | stored_mask | 0.6194 | 0.5675 to 0.6581 | 0.6252 | 14.77 % | 0.00 % |
| lucy_1m | 1337 | shadow_map_1024 | 0.2540 | 0.2285 to 0.2901 | 0.2802 | 2.28 % | 1.46 % |
| lucy_1m | 1337 | shadow_map_2048 | 0.2744 | 0.2473 to 0.3107 | 0.3033 | 0.78 % | 0.95 % |
| lucy_1m | 1337 | shadow_map_4096 | 0.3786 | 0.3395 to 0.4328 | 0.4109 | 0.25 % | 0.66 % |
| lucy_1m | 2024 | any_hit_b | 0.9995 | 0.9983 to 1.0006 | 0.9984 | 0.00 % | 0.00 % |
| lucy_1m | 2024 | surface | 0.9339 | 0.9006 to 0.9548 | 0.9437 | 0.22 % | 0.00 % |
| lucy_1m | 2024 | surface_per_light | 1.0095 | 0.9787 to 1.0352 | 1.0167 | 0.22 % | 0.00 % |
| lucy_1m | 2024 | surface_static | 0.8891 | 0.8668 to 0.9141 | 0.8906 | 0.22 % | 0.00 % |
| lucy_1m | 2024 | best_possible | 0.7394 | 0.6920 to 0.7872 | 0.7458 | 0.00 % | 0.00 % |
| lucy_1m | 2024 | stored_mask | 0.6227 | 0.5785 to 0.6643 | 0.6279 | 14.49 % | 0.00 % |
| lucy_1m | 2024 | shadow_map_1024 | 0.2485 | 0.2291 to 0.2901 | 0.2791 | 2.28 % | 1.46 % |
| lucy_1m | 2024 | shadow_map_2048 | 0.2675 | 0.2462 to 0.3105 | 0.2995 | 0.78 % | 0.95 % |
| lucy_1m | 2024 | shadow_map_4096 | 0.3760 | 0.3400 to 0.4322 | 0.4145 | 0.25 % | 0.66 % |
| lucy_1m | 7 | any_hit_b | 0.9992 | 0.9985 to 1.0009 | 0.9999 | 0.00 % | 0.00 % |
| lucy_1m | 7 | surface | 0.9148 | 0.8982 to 0.9366 | 0.9320 | 0.49 % | 0.00 % |
| lucy_1m | 7 | surface_per_light | 1.0006 | 0.9720 to 1.0216 | 1.0043 | 0.49 % | 0.00 % |
| lucy_1m | 7 | surface_static | 0.8760 | 0.8503 to 0.9024 | 0.8804 | 0.49 % | 0.00 % |
| lucy_1m | 7 | best_possible | 0.7387 | 0.6908 to 0.7896 | 0.7452 | 0.00 % | 0.00 % |
| lucy_1m | 7 | stored_mask | 0.6163 | 0.5719 to 0.6570 | 0.6214 | 15.26 % | 0.00 % |
| lucy_1m | 7 | shadow_map_1024 | 0.2485 | 0.2288 to 0.2897 | 0.2775 | 2.28 % | 1.46 % |
| lucy_1m | 7 | shadow_map_2048 | 0.2674 | 0.2464 to 0.3099 | 0.2995 | 0.78 % | 0.95 % |
| lucy_1m | 7 | shadow_map_4096 | 0.3765 | 0.3399 to 0.4326 | 0.4110 | 0.25 % | 0.66 % |
| thai_statue_1m | 1337 | any_hit_b | 1.0008 | 1.0002 to 1.0015 | 0.9997 | 0.00 % | 0.00 % |
| thai_statue_1m | 1337 | surface | 0.9695 | 0.9385 to 0.9873 | 0.9870 | 0.08 % | 0.00 % |
| thai_statue_1m | 1337 | surface_per_light | 1.0732 | 1.0397 to 1.0983 | 1.0788 | 0.08 % | 0.00 % |
| thai_statue_1m | 1337 | surface_static | 0.8987 | 0.8660 to 0.9391 | 0.9016 | 0.08 % | 0.00 % |
| thai_statue_1m | 1337 | best_possible | 0.7474 | 0.6958 to 0.7901 | 0.7523 | 0.00 % | 0.00 % |
| thai_statue_1m | 1337 | stored_mask | 0.6633 | 0.6223 to 0.7035 | 0.6689 | 9.84 % | 0.00 % |
| thai_statue_1m | 1337 | shadow_map_1024 | 0.3363 | 0.2983 to 0.3755 | 0.3671 | 2.51 % | 2.16 % |
| thai_statue_1m | 1337 | shadow_map_2048 | 0.3611 | 0.3207 to 0.4157 | 0.3971 | 0.91 % | 1.54 % |
| thai_statue_1m | 1337 | shadow_map_4096 | 0.5146 | 0.4571 to 0.5902 | 0.5540 | 0.26 % | 1.19 % |
| thai_statue_1m | 2024 | any_hit_b | 1.0002 | 0.9992 to 1.0007 | 0.9992 | 0.00 % | 0.00 % |
| thai_statue_1m | 2024 | surface | 0.9614 | 0.9301 to 0.9819 | 0.9790 | 0.13 % | 0.00 % |
| thai_statue_1m | 2024 | surface_per_light | 1.0674 | 1.0259 to 1.0934 | 1.0724 | 0.13 % | 0.00 % |
| thai_statue_1m | 2024 | surface_static | 0.8920 | 0.8520 to 0.9286 | 0.8922 | 0.13 % | 0.00 % |
| thai_statue_1m | 2024 | best_possible | 0.7450 | 0.6959 to 0.7881 | 0.7503 | 0.00 % | 0.00 % |
| thai_statue_1m | 2024 | stored_mask | 0.6651 | 0.6124 to 0.6936 | 0.6675 | 9.92 % | 0.00 % |
| thai_statue_1m | 2024 | shadow_map_1024 | 0.3285 | 0.2983 to 0.3754 | 0.3683 | 2.51 % | 2.16 % |
| thai_statue_1m | 2024 | shadow_map_2048 | 0.3550 | 0.3204 to 0.4148 | 0.3960 | 0.91 % | 1.54 % |
| thai_statue_1m | 2024 | shadow_map_4096 | 0.5112 | 0.4563 to 0.5904 | 0.5517 | 0.26 % | 1.19 % |
| thai_statue_1m | 7 | any_hit_b | 0.9998 | 0.9988 to 1.0011 | 1.0000 | 0.00 % | 0.00 % |
| thai_statue_1m | 7 | surface | 0.9529 | 0.9128 to 0.9702 | 0.9718 | 0.19 % | 0.00 % |
| thai_statue_1m | 7 | surface_per_light | 1.0543 | 1.0165 to 1.0803 | 1.0621 | 0.19 % | 0.00 % |
| thai_statue_1m | 7 | surface_static | 0.8773 | 0.8346 to 0.9145 | 0.8766 | 0.19 % | 0.00 % |
| thai_statue_1m | 7 | best_possible | 0.7450 | 0.6970 to 0.7917 | 0.7511 | 0.00 % | 0.00 % |
| thai_statue_1m | 7 | stored_mask | 0.6555 | 0.6231 to 0.6929 | 0.6602 | 10.10 % | 0.00 % |
| thai_statue_1m | 7 | shadow_map_1024 | 0.3276 | 0.2993 to 0.3755 | 0.3653 | 2.51 % | 2.16 % |
| thai_statue_1m | 7 | shadow_map_2048 | 0.3530 | 0.3194 to 0.4139 | 0.3953 | 0.91 % | 1.54 % |
| thai_statue_1m | 7 | shadow_map_4096 | 0.5098 | 0.4559 to 0.5902 | 0.5517 | 0.26 % | 1.19 % |

## Wrong shadows of the surface arm (reported only)

| statue | seed | lit points wrongly shadowed | of the declared points | facing points that skipped the walk |
|---|---:|---:|---:|---:|
| armadillo | 1337 | 0.25 % | 2.04 % | 9.66 % |
| armadillo | 2024 | 0.22 % | 1.84 % | 9.45 % |
| armadillo | 7 | 0.31 % | 2.38 % | 9.93 % |
| dragon_res1 | 1337 | 0.42 % | 2.06 % | 14.42 % |
| dragon_res1 | 2024 | 0.48 % | 2.33 % | 14.58 % |
| dragon_res1 | 7 | 0.43 % | 2.10 % | 14.46 % |
| happy_buddha | 1337 | 0.23 % | 1.03 % | 14.81 % |
| happy_buddha | 2024 | 0.34 % | 1.48 % | 15.47 % |
| happy_buddha | 7 | 0.21 % | 0.96 % | 14.99 % |
| lucy_1m | 1337 | 0.31 % | 1.81 % | 11.70 % |
| lucy_1m | 2024 | 0.22 % | 1.35 % | 11.25 % |
| lucy_1m | 7 | 0.49 % | 2.70 % | 12.37 % |
| thai_statue_1m | 1337 | 0.08 % | 0.47 % | 11.40 % |
| thai_statue_1m | 2024 | 0.13 % | 0.70 % | 12.11 % |
| thai_statue_1m | 7 | 0.19 % | 0.96 % | 13.35 % |

## Training of the two new statues (idea 179's stages, GPU)

Device: cuda (NVIDIA GeForce RTX 3080 Laptop GPU); training views 2048, view seed 20261798 (offset 7); positions in the run's mesh list {'lucy_1m': 0, 'thai_statue_1m': 1}.

| statue | triangles | cells | labels seconds (training views, held views) | fit seconds per seed |
|---|---:|---:|---|---|
| lucy_1m | 996938 | 15578 | 5.8, 0.3 | 1337: 6.0, 2024: 6.2, 7: 6.2 |
| thai_statue_1m | 1018158 | 15909 | 6.7, 0.4 | 1337: 6.5, 2024: 6.4, 7: 6.3 |

## Run time by stage (seconds)

- source: 8.4
- train_new: 139.5
- tool: 0.5
- views: 109.6
- truth: 34.8
- verify: 106.9
- timing: 301.9
- profile: 2.6
- shots: 15.6
- quality: 0.1
- summary: n/a

## Cautions

- One statue per run, self-shadowing only; point lights inside 3 to 12 bounding radii only; a light closer than 3 radii gets no saving.
- lucy_1m and thai_statue_1m are decimated copies (uniform vertex clustering) of shapes that lost at 2.5 million triangles in idea 216; they tell size apart from shape, they are not the original scans.
- Nothing above 1.1 million triangles is claimed. Idea 216's record (3 of 5, the two large statues failed) stays.
- The far-camera load and the between and outside light sets of idea 216 are not timed here.
- Screenshots: the shots stage; read them before accepting a result.

