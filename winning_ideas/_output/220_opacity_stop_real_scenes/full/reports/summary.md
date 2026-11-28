# Idea 220: opacity stop on real scenes (full run)

## Deciding numbers (gated arm stop_t03, gate A in every scene)

- **bonsai**: stop_t03 is 25.46 % faster than the full sort (median per-view ratio 0.7454, 95 % range 0.7317 to 0.7486); 96 of 96 judged views at 35 dB or more (worst 39.51 dB)
- **truck**: stop_t03 is 32.25 % faster than the full sort (median per-view ratio 0.6775, 95 % range 0.6707 to 0.6898); 96 of 96 judged views at 35 dB or more (worst 37.00 dB)
- **garden**: stop_t03 is 30.40 % faster than the full sort (median per-view ratio 0.6960, 95 % range 0.6916 to 0.7061); 96 of 96 judged views at 35 dB or more (worst 39.51 dB)
- **stump**: stop_t03 is 28.61 % faster than the full sort (median per-view ratio 0.7139, 95 % range 0.7001 to 0.7220); 96 of 96 judged views at 35 dB or more (worst 43.93 dB)

Validity: pins and decode hashes equal idea 219's yes, new views at least 2 degrees from idea 219's yes, full_twin within 1.5 % of full (time) yes, Turbo before and after each timed stage yes, every stage ran (renders, parity, counts) yes.

## Arms (per scene)

### bonsai
| arm | spec | time ratio | 95 % range | saving | at 40 dB | at 35 dB | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|---|
| full_twin | none | 0.9987 | 0.9961 to 1.0035 | 0.13 % | 96/96 | 96/96 | 96/96 | 200.00 |
| stop_t01 | stop:0.01 | 0.8108 | 0.8020 to 0.8192 | 18.92 % | 96/96 | 96/96 | 96/96 | 50.18 |
| stop_t02 | stop:0.02 | 0.7707 | 0.7567 to 0.7733 | 22.93 % | 96/96 | 96/96 | 96/96 | 43.40 |
| stop_t03 | stop:0.03 | 0.7454 | 0.7317 to 0.7486 | 25.46 % | 91/96 | 96/96 | 96/96 | 39.51 |
| stop_t05 | stop:0.05 | 0.7044 | 0.6955 to 0.7101 | 29.56 % | 24/96 | 93/96 | 96/96 | 34.74 |
| stop_t10 | stop:0.1 | 0.6444 | 0.6339 to 0.6541 | 35.56 % | 0/96 | 3/96 | 75/96 | 28.39 |

Full twin time ratio 0.9987 (tolerance 1.5 %).

### truck
| arm | spec | time ratio | 95 % range | saving | at 40 dB | at 35 dB | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|---|
| full_twin | none | 1.0004 | 0.9970 to 1.0021 | -0.04 % | 96/96 | 96/96 | 96/96 | 200.00 |
| stop_t01 | stop:0.01 | 0.7509 | 0.7449 to 0.7624 | 24.91 % | 96/96 | 96/96 | 96/96 | 47.19 |
| stop_t02 | stop:0.02 | 0.7054 | 0.6987 to 0.7155 | 29.46 % | 96/96 | 96/96 | 96/96 | 40.77 |
| stop_t03 | stop:0.03 | 0.6775 | 0.6707 to 0.6898 | 32.25 % | 22/96 | 96/96 | 96/96 | 37.00 |
| stop_t05 | stop:0.05 | 0.6391 | 0.6361 to 0.6574 | 36.09 % | 0/96 | 26/96 | 96/96 | 32.28 |
| stop_t10 | stop:0.1 | 0.5894 | 0.5814 to 0.6028 | 41.06 % | 0/96 | 0/96 | 6/96 | 25.89 |

Full twin time ratio 1.0004 (tolerance 1.5 %).

### garden
| arm | spec | time ratio | 95 % range | saving | at 40 dB | at 35 dB | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|---|
| full_twin | none | 1.0017 | 0.9995 to 1.0040 | -0.17 % | 96/96 | 96/96 | 96/96 | 200.00 |
| stop_t01 | stop:0.01 | 0.7718 | 0.7660 to 0.7814 | 22.82 % | 96/96 | 96/96 | 96/96 | 49.39 |
| stop_t02 | stop:0.02 | 0.7279 | 0.7191 to 0.7380 | 27.21 % | 96/96 | 96/96 | 96/96 | 43.17 |
| stop_t03 | stop:0.03 | 0.6960 | 0.6916 to 0.7061 | 30.40 % | 89/96 | 96/96 | 96/96 | 39.51 |
| stop_t05 | stop:0.05 | 0.6648 | 0.6562 to 0.6711 | 33.52 % | 0/96 | 93/96 | 96/96 | 34.88 |
| stop_t10 | stop:0.1 | 0.6111 | 0.6028 to 0.6127 | 38.89 % | 0/96 | 0/96 | 21/96 | 28.56 |

Full twin time ratio 1.0017 (tolerance 1.5 %).

### stump
| arm | spec | time ratio | 95 % range | saving | at 40 dB | at 35 dB | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|---|
| full_twin | none | 0.9998 | 0.9978 to 1.0015 | 0.02 % | 96/96 | 96/96 | 96/96 | 200.00 |
| stop_t01 | stop:0.01 | 0.7906 | 0.7726 to 0.7943 | 20.94 % | 96/96 | 96/96 | 96/96 | 54.38 |
| stop_t02 | stop:0.02 | 0.7445 | 0.7285 to 0.7491 | 25.55 % | 96/96 | 96/96 | 96/96 | 47.77 |
| stop_t03 | stop:0.03 | 0.7139 | 0.7001 to 0.7220 | 28.61 % | 96/96 | 96/96 | 96/96 | 43.93 |
| stop_t05 | stop:0.05 | 0.6775 | 0.6641 to 0.6863 | 32.25 % | 88/96 | 96/96 | 96/96 | 39.08 |
| stop_t10 | stop:0.1 | 0.6210 | 0.6089 to 0.6285 | 37.90 % | 0/96 | 27/96 | 96/96 | 32.50 |

Full twin time ratio 0.9998 (tolerance 1.5 %).

## Time by part (share of the frame, measured, reported)

### bonsai
| arm | ms per frame | frustum | projection and emit | sort | blend |
|---|---|---|---|---|---|
| full | 680.48 | 2.75 % | 3.52 % | 2.55 % | 91.17 % |
| full_twin | 679.94 | 2.76 % | 3.52 % | 2.55 % | 91.17 % |
| stop_t01 | 551.40 | 3.40 % | 4.34 % | 3.17 % | 89.10 % |
| stop_t02 | 521.68 | 3.60 % | 4.59 % | 3.32 % | 88.49 % |
| stop_t03 | 502.62 | 3.73 % | 4.77 % | 3.47 % | 88.04 % |
| stop_t05 | 477.24 | 3.94 % | 5.02 % | 3.65 % | 87.39 % |
| stop_t10 | 438.12 | 4.28 % | 5.46 % | 3.97 % | 86.28 % |

### truck
| arm | ms per frame | frustum | projection and emit | sort | blend |
|---|---|---|---|---|---|
| full | 718.45 | 3.19 % | 2.44 % | 3.47 % | 90.90 % |
| full_twin | 718.77 | 3.20 % | 2.44 % | 3.46 % | 90.90 % |
| stop_t01 | 538.82 | 4.26 % | 3.25 % | 4.61 % | 87.87 % |
| stop_t02 | 506.31 | 4.53 % | 3.47 % | 4.93 % | 87.08 % |
| stop_t03 | 487.52 | 4.71 % | 3.60 % | 5.10 % | 86.59 % |
| stop_t05 | 461.28 | 4.98 % | 3.81 % | 5.39 % | 85.81 % |
| stop_t10 | 424.14 | 5.41 % | 4.13 % | 5.86 % | 84.60 % |

### garden
| arm | ms per frame | frustum | projection and emit | sort | blend |
|---|---|---|---|---|---|
| full | 1379.77 | 4.46 % | 4.10 % | 2.94 % | 88.50 % |
| full_twin | 1379.77 | 4.44 % | 4.10 % | 2.93 % | 88.53 % |
| stop_t01 | 1057.27 | 5.81 % | 5.36 % | 3.82 % | 85.01 % |
| stop_t02 | 994.78 | 6.17 % | 5.68 % | 4.05 % | 84.09 % |
| stop_t03 | 955.92 | 6.41 % | 5.91 % | 4.22 % | 83.46 % |
| stop_t05 | 909.09 | 6.77 % | 6.23 % | 4.44 % | 82.56 % |
| stop_t10 | 835.20 | 7.34 % | 6.76 % | 4.84 % | 81.05 % |

### stump
| arm | ms per frame | frustum | projection and emit | sort | blend |
|---|---|---|---|---|---|
| full | 939.90 | 5.77 % | 3.67 % | 2.76 % | 87.80 % |
| full_twin | 939.58 | 5.78 % | 3.68 % | 2.75 % | 87.79 % |
| stop_t01 | 737.29 | 7.36 % | 4.69 % | 3.52 % | 84.44 % |
| stop_t02 | 695.77 | 7.80 % | 4.97 % | 3.75 % | 83.48 % |
| stop_t03 | 670.27 | 8.11 % | 5.16 % | 3.88 % | 82.85 % |
| stop_t05 | 636.26 | 8.54 % | 5.44 % | 4.09 % | 81.93 % |
| stop_t10 | 584.38 | 9.28 % | 5.91 % | 4.42 % | 80.40 % |

## Lost parts (reported only, never a criterion)

### bonsai
| arm | views with a lost region | median lost share | largest lost share |
|---|---|---|---|
| full_twin | 0 of 96 | 0.00 % | 0.00 % |
| stop_t01 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t02 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t03 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t05 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t10 | 0 of 96 | 0.00 % | 0.00 % |

### truck
| arm | views with a lost region | median lost share | largest lost share |
|---|---|---|---|
| full_twin | 0 of 96 | 0.00 % | 0.00 % |
| stop_t01 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t02 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t03 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t05 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t10 | 0 of 96 | 0.00 % | 0.00 % |

### garden
| arm | views with a lost region | median lost share | largest lost share |
|---|---|---|---|
| full_twin | 0 of 96 | 0.00 % | 0.00 % |
| stop_t01 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t02 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t03 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t05 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t10 | 0 of 96 | 0.00 % | 0.00 % |

### stump
| arm | views with a lost region | median lost share | largest lost share |
|---|---|---|---|
| full_twin | 0 of 96 | 0.00 % | 0.00 % |
| stop_t01 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t02 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t03 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t05 | 0 of 96 | 0.00 % | 0.00 % |
| stop_t10 | 0 of 96 | 0.00 % | 0.00 % |

## Pictures to read before any result is accepted
- bonsai: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\220_opacity_stop_real_scenes\full\03_quality_bonsai\review_bonsai.png`; 30 screenshots (full | arm | difference, one row per worst, median, typical-band view)
- truck: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\220_opacity_stop_real_scenes\full\04_quality_truck\review_truck.png`; 30 screenshots (full | arm | difference, one row per worst, median, typical-band view)
- garden: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\220_opacity_stop_real_scenes\full\05_quality_garden\review_garden.png`; 30 screenshots (full | arm | difference, one row per worst, median, typical-band view)
- stump: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\220_opacity_stop_real_scenes\full\06_quality_stump\review_stump.png`; 30 screenshots (full | arm | difference, one row per worst, median, typical-band view)

## Limits
- A GPU renderer is not covered; the renderer is the CPU tile renderer, one thread, one scene at a time.
- No tuned or multi-thread CPU renderer; no flicker between frames; no views from inside the scene.
- Scenes with higher-order colour are not covered (degree 0 files only).
- One stop level for all four scenes; the gated level is fixed at 0.03 (owner's pick), not tuned.
- Lost parts are reported, never a criterion.
- No network, no training, no inference on any device.

Gate, deciding: PASS (4 of 4 scenes hold all three legs).
