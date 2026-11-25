# Idea 180, step 1: rule simulation (no GPU, no timing)

Meshes: 9. Views per mesh: 108. Each view: cold pass then warm pass, 64 frames each, cache reset per view. Counts only; nothing here is a time.

Layer 2 settings: {"_comment": "start values of the plan; lead, split and share are tuned on tuning views and frozen before held-out timing", "keep_retired": true, "lead": 2, "margin": 0.1, "min_outcomes": 8, "second_candidate": false, "share": 0.25, "sleep_frames": 64, "split": 1, "use_accel": true, "window": 64}

## Network runs per frame (prefetch runs counted)

| path | V2 | V2_k2 | onion | onion_k5 | two160 | two165 | pf158 | two160 cut vs V2 | two165 cut vs onion | V2_k2 cut vs V2 |
|---|---|---|---|---|---|---|---|---|---|---|
| own | 0.0976 | 0.0737 | 0.0163 | 0.0163 | 0.0469 | 0.0156 | 0.1004 | 52.0 % | 4.1 % | 24.5 % |
| s0.125_nNone | 0.1250 | 0.1250 | 0.0312 | 0.0312 | 0.0781 | 0.0234 | 0.1251 | 37.5 % | 25.0 % | 0.0 % |
| s0.5_nNone | 0.3925 | 0.3925 | 0.2239 | 0.2239 | 0.2892 | 0.1562 | 0.3970 | 26.3 % | 30.2 % | 0.0 % |
| s2_nNone | 1.0000 | 1.0000 | 0.6359 | 0.6359 | 1.0000 | 0.5598 | 1.0000 | 0.0 % | 12.0 % | 0.0 % |
| s0.125_n16 | 0.1170 | 0.1170 | 0.0312 | 0.0312 | 0.1182 | 0.0609 | 0.1555 | -1.0 % | -94.9 % | 0.0 % |
| s0.5_n16 | 0.3520 | 0.3520 | 0.2205 | 0.2205 | 0.2894 | 0.1729 | 0.3683 | 17.8 % | 21.6 % | 0.0 % |
| s0.125_n4 | 0.2500 | 0.2500 | 0.2496 | 0.2496 | 0.2500 | 0.2496 | 0.2500 | 0.0 % | 0.0 % | 0.0 % |
| mom_s0.125 | 0.1249 | 0.1249 | 0.0312 | 0.0312 | 0.0810 | 0.0243 | 0.1369 | 35.1 % | 22.0 % | 0.0 % |
| mom_s0.5 | 0.3438 | 0.3438 | 0.2031 | 0.2031 | 0.2812 | 0.1562 | 0.4392 | 18.2 % | 23.1 % | 0.0 % |
| nomom | 0.9999 | 0.8228 | 0.2739 | 0.2645 | 0.9999 | 0.2744 | 1.0000 | 0.0 % | -0.2 % | 17.7 % |

## Prefetches of two160

| path | started | used | wasted | left at the end | wasted share | judged | zone-prediction hit rate | retired-anchor hits | sleeps |
|---|---|---|---|---|---|---|---|---|---|
| own | 4860 | 4860 | 0 | 0 | 0.0 % | 4860 | 100.0 % | 2916 | 0 |
| s0.125_nNone | 7776 | 7776 | 0 | 0 | 0.0 % | 7776 | 100.0 % | 0 | 0 |
| s0.5_nNone | 33048 | 32056 | 496 | 496 | 3.0 % | 32056 | 100.0 % | 0 | 0 |
| s2_nNone | 0 | 0 | 0 | 0 | n/a % | 0 | n/a % | 0 | 0 |
| s0.125_n16 | 6930 | 6786 | 108 | 36 | 2.1 % | 6858 | 99.0 % | 0 | 0 |
| s0.5_n16 | 27234 | 24838 | 2135 | 261 | 8.8 % | 26712 | 93.0 % | 0 | 0 |
| s0.125_n4 | 0 | 0 | 0 | 0 | n/a % | 0 | n/a % | 0 | 0 |
| mom_s0.125 | 8199 | 7902 | 144 | 153 | 3.6 % | 7875 | 100.0 % | 0 | 0 |
| mom_s0.5 | 33048 | 33048 | 0 | 0 | 0.0 % | 33048 | 100.0 % | 0 | 0 |
| nomom | 0 | 0 | 0 | 0 | n/a % | 0 | n/a % | 0 | 0 |

Zone-prediction hit rate: of the prefetches whose camera later left the serving zone in the same pass, the share where the camera was inside the prefetched zone at that frame. Wasted share: prefetches never used (overwritten, or left at the end of the view) over all prefetches. Retired-anchor hits: frames served, with no network run, by the list a promoted prefetch replaced (it stays in the spare slot).

## Prefetches of pf158 (idea 158's rule) and two165

| path | pf158 started | pf158 wasted share | pf158 cut vs V2 | two165 started | two165 wasted share | two165 hit rate |
|---|---|---|---|---|---|---|
| own | 11517 | 17.2 % | -2.8 % | 972 | 0.0 % | 100.0 % |
| s0.125_nNone | 13622 | 0.1 % | -0.1 % | 1944 | 0.0 % | 100.0 % |
| s0.5_nNone | 47444 | 11.7 % | -1.1 % | 17496 | 11.1 % | 100.0 % |
| s2_nNone | 0 | n/a % | 0.0 % | 64696 | 3.0 % | 100.0 % |
| s0.125_n16 | 11511 | 41.5 % | -32.8 % | 3690 | 100.0 % | 0.0 % |
| s0.5_n16 | 38048 | 19.9 % | -4.6 % | 13734 | 4.3 % | 96.8 % |
| s0.125_n4 | 0 | n/a % | 0.0 % | 0 | n/a % | n/a % |
| mom_s0.125 | 15102 | 9.7 % | -9.6 % | 2052 | 3.1 % | 100.0 % |
| mom_s0.5 | 30528 | 48.3 % | -27.8 % | 17496 | 10.6 % | 100.0 % |
| nomom | 18 | 50.0 % | -0.0 % | 522 | 37.9 % | 34.5 % |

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

- Cut of network runs, two160 vs V2: own path 52.0 %, 0.5 degrees per frame 26.3 %. Stop when both are under 10 %: no stop.
- Zone-prediction hit rate on constant turns: s0.125_nNone 100.0 %, s0.5_nNone 100.0 %, s2_nNone n/a %. Stop when under 80 %: no stop.
- Result: CONTINUE to step 2.

Wall time of this simulation: 168 s on one CPU core.
