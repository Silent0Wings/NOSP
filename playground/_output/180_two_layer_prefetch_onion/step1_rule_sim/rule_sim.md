# Idea 180, step 1: rule simulation (no GPU, no timing)

Meshes: 9. Views per mesh: 108. Each view: cold pass then warm pass, 64 frames each, cache reset per view. Counts only; nothing here is a time.

Layer 2 settings: {"_comment": "the improved rule (mode arc2, 2026-11-25), the arm two160; lead and share are tuned on tuning views and frozen before held-out timing; split is 1 (a prefetch runs in one frame). The first rule (mode arc, the arm two160_v1) reads lead, share, margin, use_accel, keep_retired and the switch-off numbers from here and nothing else.", "chain": 2, "chain_frames": 8, "keep_retired": true, "lead": 2, "margin": 0.1, "min_outcomes": 8, "miss_ahead": true, "retire_miss": true, "same_frame": true, "second_candidate": false, "share": 0.25, "sleep_frames": 64, "split": 1, "use_accel": true, "wide_steps": 1, "window": 64, "zone_max_deg": 4.0}

## Network runs per frame (prefetch runs counted)

| path | V2 | V2_k2 | V2_k3 | onion | onion_k5 | two160_v1 | two160 | two165_v1 | two165 | pf158 | two160 cut vs V2 | two165 cut vs onion | V2_k2 cut vs V2 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| own | 0.0976 | 0.0737 | 0.0650 | 0.0163 | 0.0163 | 0.0469 | 0.0245 | 0.0156 | 0.0156 | 0.1004 | 74.9 % | 4.1 % | 24.5 % |
| s0.125_nNone | 0.1250 | 0.1250 | 0.1250 | 0.0312 | 0.0312 | 0.0781 | 0.0706 | 0.0234 | 0.0234 | 0.1251 | 43.5 % | 25.0 % | 0.0 % |
| s0.5_nNone | 0.3925 | 0.3925 | 0.3925 | 0.2239 | 0.2239 | 0.2892 | 0.2736 | 0.1562 | 0.1420 | 0.3970 | 30.3 % | 36.6 % | 0.0 % |
| s2_nNone | 1.0000 | 1.0000 | 1.0000 | 0.6359 | 0.6359 | 1.0000 | 0.5469 | 0.5598 | 0.5334 | 1.0000 | 45.3 % | 16.1 % | 0.0 % |
| s0.125_n16 | 0.1170 | 0.1170 | 0.1170 | 0.0312 | 0.0312 | 0.1182 | 0.1107 | 0.0609 | 0.0516 | 0.1555 | 5.4 % | -65.3 % | 0.0 % |
| s0.5_n16 | 0.3520 | 0.3520 | 0.3520 | 0.2205 | 0.2205 | 0.2894 | 0.2972 | 0.1729 | 0.1747 | 0.3683 | 15.6 % | 20.8 % | 0.0 % |
| s0.125_n4 | 0.2500 | 0.2500 | 0.2500 | 0.2496 | 0.2496 | 0.2500 | 0.2422 | 0.2496 | 0.2339 | 0.2500 | 3.1 % | 6.3 % | 0.0 % |
| mom_s0.125 | 0.1249 | 0.1249 | 0.1249 | 0.0312 | 0.0312 | 0.0810 | 0.0718 | 0.0243 | 0.0242 | 0.1369 | 42.6 % | 22.3 % | 0.0 % |
| mom_s0.5 | 0.3438 | 0.3438 | 0.3438 | 0.2031 | 0.2031 | 0.2812 | 0.3009 | 0.1562 | 0.2033 | 0.4392 | 12.5 % | -0.1 % | 0.0 % |
| nomom | 0.9999 | 0.8228 | 0.7523 | 0.2739 | 0.2645 | 0.9999 | 0.8679 | 0.2744 | 0.2562 | 1.0000 | 13.2 % | 6.5 % | 17.7 % |

## Fast turns: before and after (network runs per frame, prefetch runs counted)

two160_v1 is the first rule (2026-11-24); two160 is the improved rule (2026-11-25). 'Frames that run the network' counts a frame once however many runs it holds: the runs of one frame go in one pass.

| path | V2 | two160_v1 | two160 | cut vs V2, before | cut vs V2, after | frames that run the network: V2 | two160_v1 | two160 | cut vs V2, after |
|---|---|---|---|---|---|---|---|---|---|
| own | 0.0976 | 0.0469 | 0.0245 | 52.0 % | 74.9 % | 0.0976 | 0.0469 | 0.0245 | 74.9 % |
| s0.125_nNone | 0.1250 | 0.0781 | 0.0706 | 37.5 % | 43.5 % | 0.1250 | 0.0781 | 0.0706 | 43.5 % |
| s0.5_nNone | 0.3925 | 0.2892 | 0.2736 | 26.3 % | 30.3 % | 0.3925 | 0.2892 | 0.1486 | 62.1 % |
| s2_nNone | 1.0000 | 1.0000 | 0.5469 | 0.0 % | 45.3 % | 1.0000 | 1.0000 | 0.2812 | 71.9 % |
| s0.125_n16 | 0.1170 | 0.1182 | 0.1107 | -1.0 % | 5.4 % | 0.1170 | 0.1182 | 0.1107 | 5.4 % |
| s0.5_n16 | 0.3520 | 0.2894 | 0.2972 | 17.8 % | 15.6 % | 0.3520 | 0.2894 | 0.1874 | 46.8 % |
| s0.125_n4 | 0.2500 | 0.2500 | 0.2422 | 0.0 % | 3.1 % | 0.2500 | 0.2500 | 0.2422 | 3.1 % |
| mom_s0.125 | 0.1249 | 0.0810 | 0.0718 | 35.1 % | 42.6 % | 0.1249 | 0.0810 | 0.0718 | 42.6 % |
| mom_s0.5 | 0.3438 | 0.2812 | 0.3009 | 18.2 % | 12.5 % | 0.3438 | 0.2812 | 0.1584 | 53.9 % |
| nomom | 0.9999 | 0.9999 | 0.8679 | 0.0 % | 13.2 % | 0.9999 | 0.9999 | 0.8530 | 14.7 % |

## The improved rule's switches, one by one (winner 160's cache)

centred: anchors centred on the frames they serve, no other switch. miss_ahead: + a confident miss computes the ahead-centred anchor. wide1 / wide2: + a new anchor's zone widens to hold 1 / 2 steps (never above 4.0 degrees). same_frame: wide1 + layer 2 may run in a layer-1 frame. chain2: wide1 + two spare lists. chain2_same, chain3_same, chain4_same16: + zones after the next one in a frame that already runs the network (2, 3, 4 lists; 4 looks 16 frames further). two160 = chain2_same + a miss keeps the list it replaces.

### Network runs per frame

| path | V2 | two160_v1 | centred | miss_ahead | wide1 | wide2 | same_frame | chain2 | chain2_same | chain3_same | chain4_same16 | two160 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| own | 0.0976 | 0.0469 | 0.0472 | 0.0472 | 0.0472 | 0.0472 | 0.0472 | 0.0245 | 0.0245 | 0.0238 | 0.0237 | 0.0245 |
| s0.125_nNone | 0.1250 | 0.0781 | 0.0784 | 0.0784 | 0.0784 | 0.0784 | 0.0784 | 0.0706 | 0.0706 | 0.0550 | 0.0397 | 0.0706 |
| s0.5_nNone | 0.3925 | 0.2892 | 0.2748 | 0.2656 | 0.2656 | 0.2656 | 0.2656 | 0.2736 | 0.2736 | 0.2809 | 0.2736 | 0.2736 |
| s2_nNone | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.5312 | 0.5312 | 0.5312 | 0.5469 | 0.5469 | 0.5625 | 0.5469 | 0.5469 |
| s0.125_n16 | 0.1170 | 0.1182 | 0.1185 | 0.1185 | 0.1185 | 0.1185 | 0.1185 | 0.1104 | 0.1104 | 0.0999 | 0.1263 | 0.1107 |
| s0.5_n16 | 0.3520 | 0.2894 | 0.2811 | 0.2718 | 0.2718 | 0.2718 | 0.2718 | 0.2972 | 0.2972 | 0.3441 | 0.2984 | 0.2972 |
| s0.125_n4 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2422 |
| mom_s0.125 | 0.1249 | 0.0810 | 0.0797 | 0.0797 | 0.0797 | 0.0797 | 0.0797 | 0.0712 | 0.0712 | 0.0566 | 0.0966 | 0.0718 |
| mom_s0.5 | 0.3438 | 0.2812 | 0.2656 | 0.2656 | 0.2656 | 0.2656 | 0.2656 | 0.3009 | 0.3009 | 0.3802 | 0.4301 | 0.3009 |
| nomom | 0.9999 | 0.9999 | 0.9999 | 0.9982 | 0.9980 | 0.9914 | 1.0009 | 0.9980 | 1.0068 | 1.0114 | 1.0161 | 0.8679 |

### Frames that run the network, per frame

| path | V2 | two160_v1 | centred | miss_ahead | wide1 | wide2 | same_frame | chain2 | chain2_same | chain3_same | chain4_same16 | two160 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| own | 0.0976 | 0.0469 | 0.0472 | 0.0472 | 0.0472 | 0.0472 | 0.0472 | 0.0245 | 0.0245 | 0.0238 | 0.0158 | 0.0245 |
| s0.125_nNone | 0.1250 | 0.0781 | 0.0784 | 0.0784 | 0.0784 | 0.0784 | 0.0784 | 0.0706 | 0.0706 | 0.0550 | 0.0239 | 0.0706 |
| s0.5_nNone | 0.3925 | 0.2892 | 0.2748 | 0.2656 | 0.2656 | 0.2656 | 0.2656 | 0.1486 | 0.1486 | 0.1094 | 0.0861 | 0.1486 |
| s2_nNone | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.5312 | 0.5312 | 0.5156 | 0.2969 | 0.2812 | 0.2031 | 0.1562 | 0.2812 |
| s0.125_n16 | 0.1170 | 0.1182 | 0.1185 | 0.1185 | 0.1185 | 0.1185 | 0.1185 | 0.1104 | 0.1104 | 0.0999 | 0.1095 | 0.1107 |
| s0.5_n16 | 0.3520 | 0.2894 | 0.2811 | 0.2718 | 0.2718 | 0.2718 | 0.2718 | 0.1874 | 0.1874 | 0.1794 | 0.1325 | 0.1874 |
| s0.125_n4 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2500 | 0.2422 |
| mom_s0.125 | 0.1249 | 0.0810 | 0.0797 | 0.0797 | 0.0797 | 0.0797 | 0.0797 | 0.0712 | 0.0712 | 0.0566 | 0.0609 | 0.0718 |
| mom_s0.5 | 0.3438 | 0.2812 | 0.2656 | 0.2656 | 0.2656 | 0.2656 | 0.2656 | 0.1584 | 0.1584 | 0.1445 | 0.1568 | 0.1584 |
| nomom | 0.9999 | 0.9999 | 0.9999 | 0.9982 | 0.9980 | 0.9914 | 0.9928 | 0.9980 | 0.9917 | 0.9912 | 0.9918 | 0.8530 |

### Wasted share of prefetches, %

| path | V2 | two160_v1 | centred | miss_ahead | wide1 | wide2 | same_frame | chain2 | chain2_same | chain3_same | chain4_same16 | two160 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| own | n/a | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 1.8 | 1.0 | 0.0 |
| s0.125_nNone | n/a | 0.0 | 0.0 | 0.2 | 0.2 | 0.2 | 0.2 | 0.0 | 0.0 | 0.0 | 0.5 | 0.0 |
| s0.5_nNone | n/a | 3.0 | 3.2 | 0.0 | 0.0 | 0.0 | 0.0 | 3.2 | 3.2 | 5.9 | 3.2 | 3.2 |
| s2_nNone | n/a | n/a | n/a | n/a | 3.2 | 3.2 | 3.2 | 6.2 | 6.2 | 9.1 | 6.2 | 6.2 |
| s0.125_n16 | n/a | 2.1 | 2.6 | 2.6 | 2.6 | 2.6 | 2.6 | 1.3 | 1.3 | 1.3 | 24.6 | 1.5 |
| s0.5_n16 | n/a | 8.8 | 5.5 | 1.7 | 1.7 | 1.7 | 1.7 | 12.7 | 12.7 | 27.7 | 13.2 | 12.7 |
| s0.125_n4 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| mom_s0.125 | n/a | 3.6 | 2.1 | 2.1 | 2.1 | 2.1 | 2.1 | 1.2 | 1.2 | 1.6 | 33.3 | 1.1 |
| mom_s0.5 | n/a | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 11.2 | 11.2 | 30.5 | 41.4 | 11.2 |
| nomom | n/a | n/a | n/a | n/a | n/a | n/a | 69.6 | n/a | 78.5 | 82.0 | 85.8 | 77.5 |

### Mean angle between the camera and its serving anchor, degrees

| path | V2 | two160_v1 | centred | miss_ahead | wide1 | wide2 | same_frame | chain2 | chain2_same | chain3_same | chain4_same16 | two160 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| own | 0.447 | 0.458 | 0.469 | 0.469 | 0.469 | 0.469 | 0.469 | 0.470 | 0.470 | 0.470 | 0.455 | 0.470 |
| s0.125_nNone | 0.458 | 0.460 | 0.472 | 0.472 | 0.472 | 0.472 | 0.472 | 0.472 | 0.472 | 0.472 | 0.469 | 0.472 |
| s0.5_nNone | 0.414 | 0.468 | 0.495 | 0.498 | 0.498 | 0.498 | 0.498 | 0.498 | 0.498 | 0.498 | 0.498 | 0.498 |
| s2_nNone | 0.000 | 0.000 | 0.000 | 0.000 | 0.969 | 0.969 | 0.969 | 0.969 | 0.969 | 0.969 | 0.969 | 0.969 |
| s0.125_n16 | 0.413 | 0.465 | 0.474 | 0.474 | 0.474 | 0.474 | 0.474 | 0.474 | 0.474 | 0.474 | 0.474 | 0.474 |
| s0.5_n16 | 0.416 | 0.459 | 0.480 | 0.483 | 0.483 | 0.483 | 0.483 | 0.484 | 0.484 | 0.485 | 0.487 | 0.484 |
| s0.125_n4 | 0.150 | 0.150 | 0.150 | 0.150 | 0.150 | 0.150 | 0.150 | 0.150 | 0.150 | 0.150 | 0.150 | 0.150 |
| mom_s0.125 | 0.491 | 0.491 | 0.505 | 0.505 | 0.505 | 0.505 | 0.505 | 0.505 | 0.505 | 0.505 | 0.529 | 0.505 |
| mom_s0.5 | 0.492 | 0.481 | 0.511 | 0.511 | 0.511 | 0.511 | 0.511 | 0.557 | 0.557 | 0.567 | 0.561 | 0.557 |
| nomom | 0.000 | 0.000 | 0.000 | 0.009 | 0.011 | 0.026 | 0.014 | 0.011 | 0.015 | 0.015 | 0.014 | 0.092 |

### Largest such angle, degrees

| path | V2 | two160_v1 | centred | miss_ahead | wide1 | wide2 | same_frame | chain2 | chain2_same | chain3_same | chain4_same16 | two160 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| own | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| s0.125_nNone | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| s0.5_nNone | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| s2_nNone | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| s0.125_n16 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| s0.5_n16 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| s0.125_n4 | 0.375 | 0.375 | 0.375 | 0.375 | 0.375 | 0.375 | 0.375 | 0.375 | 0.375 | 0.375 | 0.375 | 0.375 |
| mom_s0.125 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| mom_s0.5 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| nomom | 0.942 | 0.942 | 0.942 | 0.998 | 0.998 | 1.943 | 1.089 | 0.998 | 1.089 | 1.089 | 1.089 | 1.089 |

### Share of frames served by a widened zone, %

| path | V2 | two160_v1 | centred | miss_ahead | wide1 | wide2 | same_frame | chain2 | chain2_same | chain3_same | chain4_same16 | two160 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| own | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| s0.125_nNone | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| s0.5_nNone | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| s2_nNone | 0.0 | 0.0 | 0.0 | 0.0 | 96.9 | 96.9 | 96.9 | 96.9 | 96.9 | 96.9 | 96.9 | 96.9 |
| s0.125_n16 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| s0.5_n16 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| s0.125_n4 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mom_s0.125 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| mom_s0.5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| nomom | 0.0 | 0.0 | 0.0 | 0.0 | 0.2 | 1.9 | 0.3 | 0.2 | 0.3 | 0.4 | 0.3 | 0.4 |

Cap, checked on every frame of every arm and path: the first rule and the winners at most 1 network run per frame; the improved rule at most `chain` prefetches per frame, none in a frame where layer 1 ran unless same_frame is on (then at most 1 + chain runs). Frames over the cap: 0.

## Prefetches of two160

| path | started | used | wasted | left at the end | wasted share | judged | zone-prediction hit rate | retired-anchor hits | sleeps |
|---|---|---|---|---|---|---|---|---|---|
| own | 2071 | 2071 | 0 | 0 | 0.0 % | 2071 | 99.7 % | 5778 | 0 |
| s0.125_nNone | 6816 | 6815 | 0 | 1 | 0.0 % | 6816 | 99.5 % | 964 | 0 |
| s0.5_nNone | 31104 | 30112 | 496 | 496 | 3.2 % | 15552 | 100.0 % | 0 | 0 |
| s2_nNone | 62208 | 58320 | 1944 | 1944 | 6.2 % | 29160 | 100.0 % | 0 | 0 |
| s0.125_n16 | 5957 | 5866 | 1 | 90 | 1.5 % | 5921 | 99.1 % | 882 | 0 |
| s0.5_n16 | 28206 | 24622 | 3134 | 450 | 12.7 % | 14364 | 98.2 % | 0 | 0 |
| s0.125_n4 | 0 | 0 | 0 | 0 | n/a % | 0 | n/a % | 972 | 0 |
| mom_s0.125 | 7047 | 6966 | 0 | 81 | 1.1 % | 6939 | 100.0 % | 927 | 0 |
| mom_s0.5 | 35460 | 31482 | 3150 | 828 | 11.2 % | 17208 | 99.9 % | 0 | 0 |
| nomom | 1881 | 423 | 639 | 819 | 77.5 % | 990 | 0.9 % | 16920 | 18 |

Zone-prediction hit rate: of the prefetches whose camera later left the serving zone in the same pass, the share where the camera was inside the prefetched zone at that frame. Wasted share: prefetches never used (overwritten, or left at the end of the view) over all prefetches. Retired-anchor hits: frames served, with no network run, by the list a promoted prefetch replaced (it stays in the spare slot).

## Prefetches of pf158 (idea 158's rule) and two165

| path | pf158 started | pf158 wasted share | pf158 cut vs V2 | two165 started | two165 wasted share | two165 hit rate |
|---|---|---|---|---|---|---|
| own | 11517 | 17.2 % | -2.8 % | 972 | 0.0 % | 100.0 % |
| s0.125_nNone | 13622 | 0.1 % | -0.1 % | 1944 | 0.0 % | 100.0 % |
| s0.5_nNone | 47444 | 11.7 % | -1.1 % | 15552 | 0.0 % | 97.8 % |
| s2_nNone | 0 | n/a % | 0.0 % | 62208 | 5.1 % | 100.0 % |
| s0.125_n16 | 11511 | 41.5 % | -32.8 % | 2538 | 100.0 % | 0.0 % |
| s0.5_n16 | 38048 | 19.9 % | -4.6 % | 13812 | 8.3 % | 91.4 % |
| s0.125_n4 | 0 | n/a % | 0.0 % | 0 | n/a % | n/a % |
| mom_s0.125 | 15102 | 9.7 % | -9.6 % | 2043 | 2.6 % | 100.0 % |
| mom_s0.5 | 30528 | 48.3 % | -27.8 % | 23346 | 32.9 % | 99.8 % |
| nomom | 18 | 50.0 % | -0.0 % | 963 | 68.2 % | 23.3 % |

## Why idea 126's predictor missed (replay of its recorded paths)

- idea 126's recorded paths (no momentum): predicted pose within tolerance on 0.14 % of 16848 frames; median position error 0.466 radii (3.12 steps) against 0.266 radii (1.78 steps) for 'the camera stays put'; a one-frame-old pose is outside the position tolerance on 100.0 % of frames; mean cosine between successive steps -0.010.
- constant turn, 0.125 degrees per frame (idea 163): predicted pose within tolerance on 100.00 % of 56376 frames; median position error 0.000 radii (0.03 steps) against 0.035 radii (4.00 steps) for 'the camera stays put'; a one-frame-old pose is outside the position tolerance on 0.0 % of frames; mean cosine between successive steps 1.000.
- constant turn, 0.5 degrees per frame (idea 163): predicted pose within tolerance on 100.00 % of 56376 frames; median position error 0.004 radii (0.10 steps) against 0.140 radii (4.00 steps) for 'the camera stays put'; a one-frame-old pose is outside the position tolerance on 33.3 % of frames; mean cosine between successive steps 1.000.
- Tolerance: 0.05 radii and 3.0 degrees, horizon 4 frames (idea 126's config).

## Sensitivity on the tuning views (two160's cut of network runs vs V2)

| lead | margin | share | own path | 0.5 degrees per frame |
|---|---|---|---|---|
| 1 | 0.05 | 0.1 | 48.4 % | 32.9 % |
| 1 | 0.05 | 0.25 | 48.4 % | 32.9 % |
| 1 | 0.05 | 0.5 | 48.4 % | 32.9 % |
| 1 | 0.1 | 0.1 | 48.4 % | 30.4 % |
| 1 | 0.1 | 0.25 | 48.4 % | 30.4 % |
| 1 | 0.1 | 0.5 | 48.4 % | 30.4 % |
| 1 | 0.2 | 0.1 | 48.4 % | 26.5 % |
| 1 | 0.2 | 0.25 | 48.4 % | 26.5 % |
| 1 | 0.2 | 0.5 | 48.4 % | 26.5 % |
| 2 | 0.05 | 0.1 | 51.9 % | 31.5 % |
| 2 | 0.05 | 0.25 | 51.9 % | 31.5 % |
| 2 | 0.05 | 0.5 | 51.9 % | 31.5 % |
| 2 | 0.1 | 0.1 | 51.9 % | 29.8 % |
| 2 | 0.1 | 0.25 | 51.9 % | 29.8 % |
| 2 | 0.1 | 0.5 | 51.9 % | 29.8 % |
| 2 | 0.2 | 0.1 | 51.9 % | 27.7 % |
| 2 | 0.2 | 0.25 | 51.9 % | 27.7 % |
| 2 | 0.2 | 0.5 | 51.9 % | 27.7 % |
| 4 | 0.05 | 0.1 | 51.9 % | 29.8 % |
| 4 | 0.05 | 0.25 | 51.9 % | 29.8 % |
| 4 | 0.05 | 0.5 | 51.9 % | 29.8 % |
| 4 | 0.1 | 0.1 | 51.9 % | 27.7 % |
| 4 | 0.1 | 0.25 | 51.9 % | 27.7 % |
| 4 | 0.1 | 0.5 | 51.9 % | 27.7 % |
| 4 | 0.2 | 0.1 | 51.9 % | 26.0 % |
| 4 | 0.2 | 0.25 | 51.9 % | 26.0 % |
| 4 | 0.2 | 0.5 | 51.9 % | 26.0 % |
| 8 | 0.05 | 0.1 | 11.7 % | 29.8 % |
| 8 | 0.05 | 0.25 | 11.7 % | 29.8 % |
| 8 | 0.05 | 0.5 | 11.7 % | 29.8 % |
| 8 | 0.1 | 0.1 | 11.7 % | 27.7 % |
| 8 | 0.1 | 0.25 | 11.7 % | 27.7 % |
| 8 | 0.1 | 0.5 | 11.7 % | 27.7 % |
| 8 | 0.2 | 0.1 | 11.7 % | 26.0 % |
| 8 | 0.2 | 0.25 | 11.7 % | 26.0 % |
| 8 | 0.2 | 0.5 | 11.7 % | 26.0 % |

## Early-stop checks of the plan

- Cut of network runs, two160 vs V2: own path 74.9 %, 0.5 degrees per frame 30.3 %. Stop when both are under 10 %: no stop.
- Zone-prediction hit rate on constant turns: s0.125_nNone 99.5 %, s0.5_nNone 100.0 %, s2_nNone 100.0 %. Stop when under 80 %: no stop.
- The same cuts with the first rule (two160_v1): own path 52.0 %, 0.5 degrees per frame 26.3 %.
- Result: CONTINUE to step 2.

Wall time of this simulation: 1182 s on one CPU core.
