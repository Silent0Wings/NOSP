# Idea 234: a pixel stop level per screen region, per view (ceiling run) (quick run)

A ceiling run: per view the best setting of the knob that keeps the frame at 30 dB, found from a truth pass on that view. No cache, no model. Never graduated.

## Deciding numbers (arm region_stop against arm oracle_uniform, the ceiling of winner 232's own knob)

- **bonsai_trimmed**: region_stop is -1.72 % faster than oracle_uniform (median per-view ratio 1.0172, 95 % range 0.9900 to 1.0220); 1.85 % faster than winner 232's rule (frustum_level); -1.55 % faster than the best constant; 6 of 6 judged views at 30 dB or more (worst 31.67 dB)

Headroom (stated before the run: more than 1.5 % faster than oracle_uniform on at least 3 scenes): NO (0 of 1 scenes: none).

Validity: pins of the tool, the scene files and winner 232's files equal their pins: yes, every quality row ok, every view and arm rendered: yes, replay of const_best and frustum_level equals winner 232's rows: yes, const_twin: picture equal and time within 1.5 % of const_best: NO, every view of every knobs arm at 30 dB or more: yes, Turbo before and after each timed stage: yes.

Gate (FAIL): only 1/4 scene rows measured; an incomplete gate cannot pass.

## Arms (per scene)

### bonsai_trimmed (best constant stop 0.2)

| arm | ms per frame | ratio vs const_best | 95 % range | ratio vs frustum_level | ratio vs oracle_uniform | at 30 dB | worst dB | median dB |
|---|---|---|---|---|---|---|---|---|
| full | 144.80 | 1.3945 | 1.2296 to 1.4166 | 1.3118 | 1.3661 | 6/6 | 200.00 | 200.00 |
| const_best | 107.30 | 1.0000 | 1.0000 to 1.0000 | 0.9659 | 0.9821 | 6/6 | 31.67 | 36.90 |
| const_twin | 110.13 | 1.0198 | 0.9963 to 1.0577 | 1.0019 | 0.9990 | 6/6 | 31.67 | 36.90 |
| frustum_level | 110.56 | 1.0353 | 0.9944 to 1.0630 | 1.0000 | 1.0168 | 6/6 | 34.37 | 39.58 |
| oracle_uniform | 108.64 | 1.0182 | 0.9983 to 1.0208 | 0.9835 | 1.0000 | 6/6 | 31.67 | 36.90 |
| region_stop | 109.56 | 1.0155 | 1.0080 to 1.0433 | 0.9815 | 1.0172 | 6/6 | 31.67 | 36.90 |

## Time by part (ms per frame; share of the frame)

### bonsai_trimmed

| arm | decide | frustum | projection and emit | sort | blend | tile keys | splats walked |
|---|---|---|---|---|---|---|---|
| full | 0.00 (0.0 %) | 4.25 (2.9 %) | 12.50 (8.6 %) | 5.06 (3.5 %) | 122.98 (84.9 %) | 352519 | 175745 |
| const_best | 0.00 (0.0 %) | 4.09 (3.8 %) | 12.10 (11.3 %) | 5.15 (4.8 %) | 85.96 (80.1 %) | 352519 | 175745 |
| const_twin | 0.00 (0.0 %) | 4.16 (3.8 %) | 12.27 (11.1 %) | 5.12 (4.7 %) | 88.57 (80.4 %) | 352519 | 175745 |
| frustum_level | 0.01 (0.0 %) | 3.64 (3.3 %) | 12.42 (11.2 %) | 5.25 (4.7 %) | 89.24 (80.7 %) | 352519 | 175745 |
| oracle_uniform | 0.01 (0.0 %) | 3.63 (3.3 %) | 12.28 (11.3 %) | 5.49 (5.1 %) | 87.23 (80.3 %) | 352519 | 175745 |
| region_stop | 0.01 (0.0 %) | 3.69 (3.4 %) | 12.49 (11.4 %) | 5.50 (5.0 %) | 87.88 (80.2 %) | 352519 | 175745 |

## What the oracle chose, and predicted against measured

- bonsai_trimmed: settings {"uniform_rungs": [0, 0, 0, 0, 0, 0, 0, 6], "region_rungs": [0, 0, 0, 0, 0, 0, 0, 24], "views_with_mixed_rungs": 0}; predicted cost ratio against oracle_uniform 1.0000 on the timed views (1.0000 on all judged views); measured blend time ratio 1.0142; views where no setting fits the floor: 0; worst region of a frame 27.23 dB (median over views 34.11 dB)

## Pictures to read before any result is accepted

- bonsai_trimmed: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\234_splat_tile_region_stop\quick\10_quality_bonsai\review_bonsai_trimmed.png`; 2 pictures

## Not claimed

Not a method: every setting comes from a truth pass on the view itself. No cache, no model, no GPU or multi-thread renderer, orbit views looking at the scene centre only.

