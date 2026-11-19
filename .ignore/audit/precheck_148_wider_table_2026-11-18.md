# Pre-check: wider table for idea 148 (2026-11-18)

Read-only. Stored numbers from `playground/_output/148_tiled_lights_binned_baseline/full/` and the idea's config and C++ source. Offline numpy replica of the table (in `.ignore/audit/scratch_precheck_148_wider_table/`, scripts `part1` to `part6`). The replica matches the stored pair counts exactly (0 difference on 3 meshes, served views). No flow, timed or tool run was made. Timing numbers are stored ones, so they are indicative only.

Sample: 9 meshes x 108 held-out views = 972 views; 321 served in the stored run.

## 1. Why 67 % miss

No held-out view is out of range in distance band (0 of 972) or in view axis (0 of 972). All misses come from the direction (cube) dimension:

| cause (first failing, pooled 972 views) | views | share |
|---|---:|---:|
| served (cell filled) | 321 | 33.0 % |
| cell above cap: `cap_y_max` 0.7 skips it | 518 | 53.3 % |
| cell touches a pole: skipped | 133 | 13.7 % |

Root cause: 99.7 % of held-out views have the eye above the light ball (elevation sine > 0.7). Training views: 0.35 %. The 0.7 limit is idea 106's CAP_Y_MAX, which assumes such directions are never viewed. The held-out views contradict it.

## 2. Range and cells for 80 / 90 / 95 %

Lift `cap_y_max` to 1.0 (no cap skip). Keep the distance and axis ranges as built. Memory: `MB = cells x (8 + f x (512 + 2K)) / 2^20`, where f = filled share and K = kept pairs per filled cell. This reproduces the stored 176.4 MB (f 0.906, K 913).

| target | cube cells per face x bands x angle cells | cells | coverage | table MB | fits 512 MB |
|---|---|---:|---:|---:|---|
| 80 % | 8 x 6 x 6 | 82 944 | 86.3 % | 188 | yes |
| 90 % | 12 x 6 x 6 | 186 624 | 94.1 % | 406 | yes |
| 95 % | 16 x 4 x 4 | 98 304 | 95.3 % | 269 | yes (16 x 6 x 6 = 659 MB, no) |

As built (cap 0.7) coverage is 33.0 %. Pole cells stay unfilled in all rows (they cap coverage near 86 to 95 %).

## 3. List growth against cell size

Pairs over exact pairs, on covered views:

- 8x6x6: 4.68x (stored served views: 3.88x; pooled over all views: 1.94x)
- 12x6x6: 4.20x; 16x6x6: 3.94x; 16x4x4: 5.53x
- Angle cells 4 / 6 / 12 (8x6): 5.68x / 4.68x / 3.83x
- Bands 6 / 12 (8x6x6-type): 4.68x / 4.17x
- 8x24x8 (590 k cells, 994 MB): 3.54x

Growth falls slowly with more cells. Nothing within 512 MB reaches the gate's 10 % limit. No setting gives both 80 % coverage and tight lists.

## 4. Whole list-path gain

Model: table time = 834 ns + 0.0898 ns per pair (fitted on 321 served views). Binned time is the stored per-view value. Miss overhead is 1.8 %. Check: the stored layout gives 0.798 against the stored gate median 0.80.

- 8x6x6, cap lifted (86.3 % covered): list-path gain 55.9 %
- 12x6x6 (94.1 %): 61.5 %
- 16x4x4 (95.3 %): 61.3 %

These are % of the list path only. Whole-frame % needs frame time, which this idea does not store. Extra pairs are not shaded, so shading cost is not counted. Growth above 10 % makes a PASS unearned under the idea's own rule.

## 5. Verdict

**Room: build a wider-table variant.** The table can cover most views inside 512 MB, so the GPU network fallback is not needed for coverage.

Sketch (5 lines):
1. Config: per_side 12, bands 6, angle_cells 6, `cap_y_max` 1.0; ranges from training views as built; about 406 MB per mesh.
2. Pole cells: keep lattice points off the exact pole (no basis there); not built here.
3. Misses (about 6 %) run the binned build; count them, do not gate them.
4. Time shading of the extra pairs (about 4.2x) in the timed path, or the PASS stays unearned.
5. Gate: as declared, with missed pairs 0 and growth reported.

The replica, stored numbers and all scripts are in `.ignore/audit/scratch_precheck_148_wider_table/`.
