# Idea 220: opacity stop on real scenes (quick run)

## Deciding numbers (gated arm stop_t03, gate A in every scene)

- **bonsai_trimmed**: stop_t03 is 14.40 % faster than the full sort (median per-view ratio 0.8560, 95 % range 0.8116 to 0.9160); 6 of 6 judged views at 35 dB or more (worst 50.91 dB)

Validity: pins and decode hashes equal idea 219's yes, new views at least 2 degrees from idea 219's yes, full_twin within 1.5 % of full (time) yes, Turbo before and after each timed stage yes, every stage ran (renders, parity, counts) yes.

## Arms (per scene)

### bonsai_trimmed
| arm | spec | time ratio | 95 % range | saving | at 40 dB | at 35 dB | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|---|
| full_twin | none | 1.0016 | 0.9963 to 1.0969 | -0.16 % | 6/6 | 6/6 | 6/6 | 200.00 |
| stop_t01 | stop:0.01 | 0.9200 | 0.8630 to 1.0290 | 8.00 % | 6/6 | 6/6 | 6/6 | 60.90 |
| stop_t02 | stop:0.02 | 0.8691 | 0.8293 to 0.9183 | 13.09 % | 6/6 | 6/6 | 6/6 | 54.62 |
| stop_t03 | stop:0.03 | 0.8560 | 0.8116 to 0.9160 | 14.40 % | 6/6 | 6/6 | 6/6 | 50.91 |
| stop_t05 | stop:0.05 | 0.8383 | 0.7510 to 0.8898 | 16.17 % | 6/6 | 6/6 | 6/6 | 46.20 |
| stop_t10 | stop:0.1 | 0.8748 | 0.7274 to 0.9425 | 12.52 % | 5/6 | 6/6 | 6/6 | 39.75 |

Full twin time ratio 1.0016 (tolerance 1.5 %).

## Time by part (share of the frame, measured, reported)

### bonsai_trimmed
| arm | ms per frame | frustum | projection and emit | sort | blend |
|---|---|---|---|---|---|
| full | 187.65 | 3.57 % | 7.73 % | 3.08 % | 85.62 % |
| full_twin | 193.38 | 3.61 % | 7.92 % | 3.25 % | 85.22 % |
| stop_t01 | 175.47 | 3.98 % | 8.65 % | 3.39 % | 83.98 % |
| stop_t02 | 163.47 | 4.12 % | 8.97 % | 3.60 % | 83.31 % |
| stop_t03 | 161.38 | 4.19 % | 9.11 % | 3.84 % | 82.86 % |
| stop_t05 | 154.70 | 4.27 % | 9.27 % | 3.77 % | 82.69 % |
| stop_t10 | 158.53 | 4.37 % | 9.44 % | 3.65 % | 82.54 % |

## Lost parts (reported only, never a criterion)

### bonsai_trimmed
| arm | views with a lost region | median lost share | largest lost share |
|---|---|---|---|
| full_twin | 0 of 6 | 0.00 % | 0.00 % |
| stop_t01 | 0 of 6 | 0.00 % | 0.00 % |
| stop_t02 | 0 of 6 | 0.00 % | 0.00 % |
| stop_t03 | 0 of 6 | 0.00 % | 0.00 % |
| stop_t05 | 0 of 6 | 0.00 % | 0.00 % |
| stop_t10 | 0 of 6 | 0.00 % | 0.00 % |

## Pictures to read before any result is accepted
- bonsai_trimmed: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\220_opacity_stop_real_scenes\quick\03_quality_bonsai\review_bonsai_trimmed.png`; 30 screenshots (full | arm | difference, one row per worst, median, typical-band view)

## Limits
- A GPU renderer is not covered; the renderer is the CPU tile renderer, one thread, one scene at a time.
- No tuned or multi-thread CPU renderer; no flicker between frames; no views from inside the scene.
- Scenes with higher-order colour are not covered (degree 0 files only).
- One stop level for all four scenes; the gated level is fixed at 0.03 (owner's pick), not tuned.
- Lost parts are reported, never a criterion.
- No network, no training, no inference on any device.

Gate: not judged (quick run: wiring only).
