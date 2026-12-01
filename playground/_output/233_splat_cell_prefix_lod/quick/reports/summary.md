# Idea 233: the first share of every cell's splats, per view (ceiling run) (quick run)

A ceiling run: per view the best setting of the knob that keeps the frame at 30 dB, found from a truth pass on that view. No cache, no model. Never graduated.

## Deciding numbers (arm cell_prefix against arm oracle_uniform, the ceiling of winner 232's own knob)

- **bonsai_trimmed**: cell_prefix is 49.69 % faster than oracle_uniform (median per-view ratio 0.5031, 95 % range 0.4842 to 0.5142); 49.95 % faster than winner 232's rule (frustum_level); 48.44 % faster than the best constant; 6 of 6 judged views at 30 dB or more (worst 30.64 dB)

Headroom (stated before the run: more than 1.5 % faster than oracle_uniform on at least 3 scenes): NO (1 of 1 scenes: bonsai_trimmed).

Validity: pins of the tool, the scene files and winner 232's files equal their pins: yes, every quality row ok, every view and arm rendered: yes, replay of const_best and frustum_level equals winner 232's rows: yes, const_twin: picture equal and time within 1.5 % of const_best: yes, every view of every knobs arm at 30 dB or more: yes, Turbo before and after each timed stage: yes.

Gate (FAIL): only 1/4 scene rows measured; an incomplete gate cannot pass.

## Arms (per scene)

### bonsai_trimmed (best constant stop 0.2)

| arm | ms per frame | ratio vs const_best | 95 % range | ratio vs frustum_level | ratio vs oracle_uniform | at 30 dB | worst dB | median dB |
|---|---|---|---|---|---|---|---|---|
| full | 148.87 | 1.3874 | 1.1908 to 1.4311 | 1.3467 | 1.3835 | 6/6 | 200.00 | 200.00 |
| const_best | 111.15 | 1.0000 | 1.0000 to 1.0000 | 1.0116 | 0.9972 | 6/6 | 31.67 | 36.90 |
| const_twin | 109.82 | 0.9903 | 0.9626 to 1.0140 | 0.9948 | 0.9966 | 6/6 | 31.67 | 36.90 |
| frustum_level | 110.46 | 0.9885 | 0.9676 to 1.0302 | 1.0000 | 1.0018 | 6/6 | 34.37 | 39.58 |
| oracle_uniform | 111.21 | 1.0028 | 0.9659 to 1.0289 | 0.9982 | 1.0000 | 6/6 | 31.67 | 36.90 |
| cell_prefix | 55.65 | 0.5156 | 0.4677 to 0.5176 | 0.5005 | 0.5031 | 6/6 | 30.64 | 33.42 |

## Time by part (ms per frame; share of the frame)

### bonsai_trimmed

| arm | decide | frustum | projection and emit | sort | blend | tile keys | splats walked |
|---|---|---|---|---|---|---|---|
| full | 0.00 (0.0 %) | 3.64 (2.4 %) | 12.57 (8.4 %) | 5.34 (3.6 %) | 127.32 (85.5 %) | 352519 | 175745 |
| const_best | 0.00 (0.0 %) | 3.69 (3.3 %) | 12.62 (11.4 %) | 5.40 (4.9 %) | 89.44 (80.5 %) | 352519 | 175745 |
| const_twin | 0.00 (0.0 %) | 3.62 (3.3 %) | 12.47 (11.4 %) | 5.33 (4.9 %) | 88.41 (80.5 %) | 352519 | 175745 |
| frustum_level | 0.01 (0.0 %) | 3.64 (3.3 %) | 12.28 (11.1 %) | 5.29 (4.8 %) | 89.25 (80.8 %) | 352519 | 175745 |
| oracle_uniform | 0.01 (0.0 %) | 3.60 (3.2 %) | 12.48 (11.2 %) | 5.35 (4.8 %) | 89.77 (80.7 %) | 352519 | 175745 |
| cell_prefix | 0.01 (0.0 %) | 1.91 (3.4 %) | 6.29 (11.3 %) | 2.81 (5.1 %) | 44.63 (80.2 %) | 182305 | 87937 |

## What the oracle chose, and predicted against measured

- bonsai_trimmed: settings {"uniform_rungs": [0, 0, 0, 0, 0, 0, 0, 6], "prefix": [6, 0, 0, 0, 0, 0], "rungs": [0, 0, 0, 0, 0, 0, 1, 5], "views_with_a_prefix": 6}; predicted cost ratio against oracle_uniform 0.5183 on the timed views (0.5196 on all judged views); measured blend time ratio 0.5026; views where no setting fits the floor: 0; worst region of a frame 27.25 dB (median over views 31.48 dB); weights {"ns_per_iter": 2.0948547813447522, "w_key": 22.71568967473133, "w_walk": 10.63938858759868, "rows": 3.0}

## Pictures to read before any result is accepted

- bonsai_trimmed: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\233_splat_cell_prefix_lod\quick\10_quality_bonsai\review_bonsai_trimmed.png`; 2 pictures

## Not claimed

Not a method: every setting comes from a truth pass on the view itself. No cache, no model, no GPU or multi-thread renderer, orbit views looking at the scene centre only.

