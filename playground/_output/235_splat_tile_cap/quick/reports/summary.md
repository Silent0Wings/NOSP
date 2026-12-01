# Idea 235: a cap on each tile's sorted list per screen region, per view (ceiling run) (quick run)

A ceiling run: per view the best setting of the knob that keeps the frame at 30 dB, found from a truth pass on that view. No cache, no model. Never graduated.

## Deciding numbers (arm region_cap against arm oracle_uniform, the ceiling of winner 232's own knob)

- **bonsai_trimmed**: region_cap is 15.28 % faster than oracle_uniform (median per-view ratio 0.8472, 95 % range 0.4692 to 1.0216); 14.66 % faster than winner 232's rule (frustum_level); 12.98 % faster than the best constant; 6 of 6 judged views at 30 dB or more (worst 30.05 dB)

Headroom (stated before the run: more than 1.5 % faster than oracle_uniform on at least 3 scenes): NO (1 of 1 scenes: bonsai_trimmed).

Validity: pins of the tool, the scene files and winner 232's files equal their pins: yes, every quality row ok, every view and arm rendered: yes, replay of const_best and frustum_level equals winner 232's rows: yes, const_twin: picture equal and time within 1.5 % of const_best: NO, every view of every knobs arm at 30 dB or more: yes, Turbo before and after each timed stage: yes.

Gate (FAIL): only 1/4 scene rows measured; an incomplete gate cannot pass.

## Arms (per scene)

### bonsai_trimmed (best constant stop 0.2)

| arm | ms per frame | ratio vs const_best | 95 % range | ratio vs frustum_level | ratio vs oracle_uniform | at 30 dB | worst dB | median dB |
|---|---|---|---|---|---|---|---|---|
| full | 144.97 | 1.3365 | 1.1227 to 1.3951 | 1.2815 | 1.3582 | 6/6 | 200.00 | 200.00 |
| const_best | 113.40 | 1.0000 | 1.0000 to 1.0000 | 0.9807 | 0.9735 | 6/6 | 31.67 | 36.90 |
| const_twin | 110.09 | 0.9749 | 0.9208 to 1.0263 | 1.0025 | 0.9991 | 6/6 | 31.67 | 36.90 |
| frustum_level | 112.55 | 1.0197 | 0.9185 to 1.0429 | 1.0000 | 0.9927 | 6/6 | 34.37 | 39.58 |
| oracle_uniform | 124.06 | 1.0272 | 0.9727 to 1.2733 | 1.0073 | 1.0000 | 6/6 | 31.67 | 36.90 |
| region_cap | 92.84 | 0.8702 | 0.5974 to 0.9937 | 0.8534 | 0.8472 | 6/6 | 30.05 | 30.21 |
| region_stop_cap | 96.23 | 0.8453 | 0.7128 to 0.9843 | 0.8290 | 0.8229 | 6/6 | 30.05 | 30.07 |

## Time by part (ms per frame; share of the frame)

### bonsai_trimmed

| arm | decide | frustum | projection and emit | sort | blend | tile keys | splats walked |
|---|---|---|---|---|---|---|---|
| full | 0.00 (0.0 %) | 4.20 (2.9 %) | 12.26 (8.5 %) | 5.32 (3.7 %) | 123.19 (85.0 %) | 352519 | 175745 |
| const_best | 0.00 (0.0 %) | 4.54 (4.0 %) | 12.58 (11.1 %) | 5.70 (5.0 %) | 90.58 (79.9 %) | 352519 | 175745 |
| const_twin | 0.00 (0.0 %) | 4.21 (3.8 %) | 12.50 (11.4 %) | 5.25 (4.8 %) | 88.12 (80.0 %) | 352519 | 175745 |
| frustum_level | 0.01 (0.0 %) | 3.70 (3.3 %) | 12.64 (11.2 %) | 5.41 (4.8 %) | 90.79 (80.7 %) | 352519 | 175745 |
| oracle_uniform | 0.01 (0.0 %) | 4.07 (3.3 %) | 13.06 (10.5 %) | 5.92 (4.8 %) | 101.01 (81.4 %) | 352519 | 175745 |
| region_cap | 0.00 (0.0 %) | 3.68 (4.0 %) | 12.50 (13.5 %) | 5.39 (5.8 %) | 71.28 (76.8 %) | 352519 | 175745 |
| region_stop_cap | 0.01 (0.0 %) | 4.06 (4.2 %) | 13.84 (14.4 %) | 6.66 (6.9 %) | 71.66 (74.5 %) | 352519 | 175745 |

## What the oracle chose, and predicted against measured

- bonsai_trimmed: settings {"uniform_rungs": [0, 0, 0, 0, 0, 0, 0, 6], "region_caps": [6, 0, 6, 7, 2, 0, 3], "rungs": [0, 0, 0, 1, 0, 1, 0, 4], "views_with_a_cap": 6}; predicted cost ratio against oracle_uniform 0.8073 on the timed views (0.7265 on all judged views); measured blend time ratio 0.8038; views where no setting fits the floor: 0; worst region of a frame 25.72 dB (median over views 27.48 dB)

## Pictures to read before any result is accepted

- bonsai_trimmed: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\235_splat_tile_cap\quick\10_quality_bonsai\review_bonsai_trimmed.png`; 2 pictures

## Not claimed

Not a method: every setting comes from a truth pass on the view itself. No cache, no model, no GPU or multi-thread renderer, orbit views looking at the scene centre only.

