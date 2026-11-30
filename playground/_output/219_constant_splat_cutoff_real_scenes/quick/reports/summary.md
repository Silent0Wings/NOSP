# Idea 219 summary (quick run): the constant splat cutoff on real captured scenes

**Gate: not judged** (quick run: wiring only). Numbers, as a description only: 0 of 1 scenes hold; per scene below.

- **bonsai_trimmed** (gated arm `const_floor`, t = 0.487069166): frame time over the full sort 0.672 (95 % range 0.191 to 0.928, +32.77 % saving, 3 timed views); also faster than `full_lean` (reported, not gated): yes (ratio 0.653, upper end of its range 0.932); 3 of 6 judged views at 30 dB or more (50.00 %, 95 % range 18.76 % to 81.24 %; needed 90 %); worst view 19.18 dB (floor 25); 4 views with a part lost. MISSES (share at the level, floor).

GATED: a PASS is a winner. Per scene only the best passing constant is judged; the other arms are reported. A scene where no constant holds on the tuning views is a FAIL in that scene.

Gate status: GATED (owner's picks, decisions 351 and 352: idea 215's gate in every scene; at least 90 % of the judged views at 30 dB and no view under 25 dB; the gated arm is the best passing constant of five candidates; a scene where no constant holds is a FAIL in that scene).

**Scope (QUICK run, wiring only).** Scene bonsai_trimmed only, 256 x 256, 4 tuning, 3 timed and 3 quality-only views, 2 repeats. The full run uses the four scenes at 512 x 512 with 32 tuning, 32 timed and 64 quality-only views per scene and 4 repeats. No number below is a result. CPU tile renderer only (the engine's reference renderer, copied with timers), one thread. Frame = one view of the splat pass, camera to image. Device: CPU; no network exists, so nothing is trained and there is no inference time on any device.

Image size: 256 x 256, decided before the timed stages: the pilot measured 1.43 s per full frame at 512 x 512 (garden); the rule is 384 x 384 above 3.5 s.

Scene reading (picked by eye from the decode pictures): rotation order wxyz, colour bytes taken as display values.

**Validity lines:** pins_match yes, reader_checks_pass yes, decode_pictures_confirmed yes, view_lists_unchanged yes, constants_unchanged yes, tuning_views_apart_from_judged yes, parity_exact yes, controls_equal_full yes, every_render_ok yes, view_counts_complete_and_range_finite yes, timed_frames_ok_and_keys_equal_quality yes, full_twin_within_tolerance yes, turbo_before_and_after yes, stop_guard_holds yes.

On the bunny, for comparison: Idea 215 on the bunny (50 000 splats, 256 x 256): const_d05 25.75 % faster, 819 of 894 fresh views at 30 dB or more (91.61 %), worst view 25.2 dB.

## bonsai_trimmed

175,745 splats in 14 section(s); demo camera distance 7.993, elevation 35.2 degrees. Near distance 0.1599: 2.0 % of the demo camera distance, 2.9 % of the closest camera band's distance (5.595); a splat whose centre is nearer than that is dropped by every arm. Depth scale of the cut: R = 1.8259, the distance from the look-at point that holds 95 % of the opacity-weighted splats. R is set largely by the background (33 % of the closest band's distance here); it is a unit for t, not the extent of the subject. Cut depth of a constant t on a view at distance d from the look-at point: (d - R) + t x 2R, so t = 0.5 is the depth of the look-at point. For scale only: idea 215's bounds-based interval for the demo camera would span 6.30 to 11.68 (set by stray far splats); t = 0 to 1 spans 6.17 to 9.82 here (a negative depth is behind the camera). Cross-checks, reported only: the opacity-weighted median centre is 0.824 from the look-at point; the up vector is 77.1 degrees from the direction of least spread.

Full frame: median 164.7 ms (mean 157.0 ms). Scene load and decode: 0.02 s, not in a frame.

Tuning (4 tuning views, oracle at 30 dB): oracle t smallest 0.280, quartiles 0.329 / 0.337 / 0.487, largest 0.487; no cut possible on 0.0 % of the views; the oracle removes 48.2 % of the tile keys.

Constants and what each removes (judged views), with their quality on the tuning views:

| arm | t | depth behind the look-at point (share of R) | splats removed | tile keys removed | blends removed | tuning views at 30 dB | worst tuning view (dB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| const_floor (gated) | 0.4871 | -0.026 | 45.9 % | 45.4 % | 31.0 % | 4 of 4 | 30.35 |
| const_p90 | 0.4871 | -0.026 | 45.9 % | 45.4 % | 31.0 % | 4 of 4 | 30.35 |
| const_p75 | 0.3372 | -0.326 | 71.5 % | 70.2 % | 54.3 % | 3 of 4 | 24.70 |
| const_p50 | 0.3286 | -0.343 | 72.4 % | 71.1 % | 55.4 % | 3 of 4 | 24.49 |
| const_p25 | 0.2804 | -0.439 | 78.4 % | 77.7 % | 62.1 % | 1 of 4 | 24.17 |

### Time per frame, against the full sort (median per view, 95 % range over views)

| arm | time ratio | 95 % range | saving | views at 30 dB | count | range of the share | worst view (dB) | tile keys removed |
|---|---:|---|---:|---:|---:|---|---:|---:|
| full_lean | 0.996 | 0.943 to 1.029 | +0.40 % | 100.00 % | 6 of 6 | 60.97 % to 100.00 % | 200.00 | 0.0 % |
| full_twin | 1.000 | 0.945 to 1.009 | -0.01 % | 100.00 % | 6 of 6 | 60.97 % to 100.00 % | 200.00 | 0.0 % |
| const_inf | 1.011 | 0.959 to 1.031 | -1.10 % | 100.00 % | 6 of 6 | 60.97 % to 100.00 % | 200.00 | 0.0 % |
| const_floor (gated) | 0.672 | 0.191 to 0.928 | +32.77 % | 50.00 % | 3 of 6 | 18.76 % to 81.24 % | 19.18 | 45.4 % |
| const_p90 | 0.671 | 0.197 to 0.933 | +32.90 % | 50.00 % | 3 of 6 | 18.76 % to 81.24 % | 19.18 | 45.4 % |
| const_p75 | 0.284 | 0.035 to 0.742 | +71.58 % | 33.33 % | 2 of 6 | 9.68 % to 70.00 % | 16.54 | 70.2 % |
| const_p50 | 0.272 | 0.035 to 0.737 | +72.83 % | 0.00 % | 0 of 6 | 0.00 % to 39.03 % | 16.40 | 71.1 % |
| const_p25 | 0.192 | 0.035 to 0.660 | +80.78 % | 0.00 % | 0 of 6 | 0.00 % to 39.03 % | 15.65 | 77.7 % |
| stop_t03 | 0.821 | 0.730 to 0.852 | +17.89 % | 100.00 % | 6 of 6 | 60.97 % to 100.00 % | 49.29 | 0.0 % |

const_floor against full_lean (the full sort without the per-splat near-depth call, which only a cutoff needs; reported, not gated): ratio 0.653, 95 % range 0.202 to 0.932, +34.68 % saving; faster than full_lean with the upper end below 1: yes.

Per distance band, `const_floor` (band = share of the demo distance: 0.7, 1, 1.4; reported only):

| band | time ratio (median) | judged views at 30 dB | worst view (dB) |
|---|---:|---:|---:|
| 0 | 0.928 | 1 of 2 | 19.18 |
| 1 | 0.672 | 2 of 2 | 33.32 |
| 2 | 0.191 | 0 of 2 | 24.16 |

### Time by part (median per frame in ms, with its share of the frame)

The frustum part includes clearing the buffers. A share is the median of the part over the median of the frame, so the four shares need not add up to 100.

| arm | frame median (ms) | frame mean (ms) | frustum | cutoff, projection, emit | sort and tile ranges | blend |
|---|---:|---:|---:|---:|---:|---:|
| full | 164.7 | 157.0 | 5.7 (3.4 %) | 12.5 (7.6 %) | 6.0 (3.7 %) | 139.8 (84.9 %) |
| full_lean | 155.4 | 155.0 | 3.5 (2.2 %) | 12.4 (8.0 %) | 5.7 (3.6 %) | 133.8 (86.1 %) |
| full_twin | 155.6 | 154.4 | 5.6 (3.6 %) | 12.4 (8.0 %) | 5.1 (3.3 %) | 132.6 (85.2 %) |
| const_inf | 158.0 | 156.8 | 5.6 (3.6 %) | 12.5 (7.9 %) | 5.8 (3.7 %) | 134.1 (84.9 %) |
| const_floor | 93.9 | 93.3 | 5.6 (6.0 %) | 6.9 (7.3 %) | 2.6 (2.8 %) | 78.8 (83.9 %) |
| const_p90 | 93.7 | 93.9 | 5.6 (6.0 %) | 6.5 (6.9 %) | 2.5 (2.6 %) | 79.2 (84.5 %) |
| const_p75 | 39.7 | 56.3 | 5.6 (14.1 %) | 2.7 (6.7 %) | 1.0 (2.5 %) | 30.5 (76.8 %) |
| const_p50 | 38.0 | 55.5 | 5.6 (14.8 %) | 2.6 (6.7 %) | 0.9 (2.4 %) | 29.0 (76.3 %) |
| const_p25 | 26.9 | 47.5 | 5.6 (20.9 %) | 1.7 (6.3 %) | 0.5 (2.0 %) | 19.0 (70.9 %) |
| stop_t03 | 121.6 | 125.5 | 5.6 (4.6 %) | 12.6 (10.3 %) | 5.5 (4.5 %) | 98.1 (80.7 %) |

Where the saving of const_floor comes from (against the full sort; median per part, shares of the sum of the four part savings, 70.1 ms): frustum test (with clearing the buffers) 0.0 % (0.0 ms); cutoff, projection and key emit 8.0 % (5.6 ms); sort and tile ranges 4.9 % (3.4 ms); blend 87.1 % (61.0 ms). The largest share is the blend part.

Where the saving of stop_t03 comes from (against the full sort; median per part, shares of the sum of the four part savings, 42.3 ms): frustum test (with clearing the buffers) 0.1 % (0.0 ms); cutoff, projection and key emit -0.1 % (-0.0 ms); sort and tile ranges 1.3 % (0.6 ms); blend 98.7 % (41.8 ms). The largest share is the blend part.

### Quality at each level (judged views; count, share and its 95 % range)

| arm | 40 dB | 35 dB | 30 dB | 25 dB | worst (dB) | median (dB) | mean (dB) |
|---|---|---|---|---|---:|---:|---:|
| full_lean | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| full_twin | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_inf | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_floor | 1 of 6 (16.7 %; 3.0 % to 56.4 %) | 2 of 6 (33.3 %; 9.7 % to 70.0 %) | 3 of 6 (50.0 %; 18.8 % to 81.2 %) | 4 of 6 (66.7 %; 30.0 % to 90.3 %) | 19.18 | 30.96 | 37.92 |
| const_p90 | 1 of 6 (16.7 %; 3.0 % to 56.4 %) | 2 of 6 (33.3 %; 9.7 % to 70.0 %) | 3 of 6 (50.0 %; 18.8 % to 81.2 %) | 4 of 6 (66.7 %; 30.0 % to 90.3 %) | 19.18 | 30.96 | 37.92 |
| const_p75 | 0 of 6 (0.0 %; 0.0 % to 39.0 %) | 0 of 6 (0.0 %; 0.0 % to 39.0 %) | 2 of 6 (33.3 %; 9.7 % to 70.0 %) | 3 of 6 (50.0 %; 18.8 % to 81.2 %) | 16.54 | 25.35 | 24.93 |
| const_p50 | 0 of 6 (0.0 %; 0.0 % to 39.0 %) | 0 of 6 (0.0 %; 0.0 % to 39.0 %) | 0 of 6 (0.0 %; 0.0 % to 39.0 %) | 3 of 6 (50.0 %; 18.8 % to 81.2 %) | 16.40 | 25.18 | 24.61 |
| const_p25 | 0 of 6 (0.0 %; 0.0 % to 39.0 %) | 0 of 6 (0.0 %; 0.0 % to 39.0 %) | 0 of 6 (0.0 %; 0.0 % to 39.0 %) | 2 of 6 (33.3 %; 9.7 % to 70.0 %) | 15.65 | 23.99 | 23.45 |
| stop_t03 | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 6 of 6 (100.0 %; 61.0 % to 100.0 %) | 49.29 | 52.96 | 52.88 |

### Lost parts (reported, never a criterion)

Bad pixel: the largest channel error is above 0.1. Largest lost region: the largest connected group of bad pixels, as a share of the picture. A view is flagged "part lost" when that region is above 0.5 % of the picture. Lost coverage: pixels at least half opaque in the full picture and under half opaque in the arm's.

| arm | views with a part lost | largest lost region (worst view) | median bad-pixel share | worst lost coverage | flagged views |
|---|---:|---:|---:|---:|---|
| full_lean | 0 of 6 (0.0 %) | 0.00 % (view 2002) | 0.00 % | 0.00 % | none |
| full_twin | 0 of 6 (0.0 %) | 0.00 % (view 2002) | 0.00 % | 0.00 % | none |
| const_inf | 0 of 6 (0.0 %) | 0.00 % (view 2002) | 0.00 % | 0.00 % | none |
| const_floor | 4 of 6 (66.7 %) | 13.53 % (view 2000) | 1.65 % | 15.32 % | 1001, 1002, 2000, 2002 |
| const_p90 | 4 of 6 (66.7 %) | 13.53 % (view 2000) | 1.65 % | 15.32 % | 1001, 1002, 2000, 2002 |
| const_p75 | 6 of 6 (100.0 %) | 17.81 % (view 2000) | 4.09 % | 19.74 % | 1000, 1001, 1002, 2000, 2001, 2002 |
| const_p50 | 6 of 6 (100.0 %) | 18.02 % (view 2000) | 4.26 % | 19.95 % | 1000, 1001, 1002, 2000, 2001, 2002 |
| const_p25 | 6 of 6 (100.0 %) | 18.94 % (view 2000) | 4.97 % | 20.91 % | 1000, 1001, 1002, 2000, 2001, 2002 |
| stop_t03 | 0 of 6 (0.0 %) | 0.00 % (view 2002) | 0.00 % | 0.00 % | none |

Screenshots (36 files; full | arm | difference x 4 with the largest lost region outlined): the worst view by PSNR, the worst by lost region, the median view and one typical view per band, for const_floor, const_p90, const_p75, const_p50, const_p25, stop_t03. Review sheet (the worst view of each cut): `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\219_constant_splat_cutoff_real_scenes\quick\10_quality_bonsai\review_bonsai_trimmed.png`. Clock read cost: clock_read_ns_mean=20.5517, reads=1000000.

## Timer and order

Arm order: a seeded shuffle of the arms per (view, repeat) inside the tool (seed 21904 plus the scene's index). The first 1 repeat(s) are dropped as warm-up. For a constant arm the cut depth (the camera's distance to the look-at point, then the constant turned into a view depth) is computed inside the timed frame. The timed frame makes no heap allocation; a tile key overflow is an error, never a resize.

## Limits

- The engine's one-thread CPU reference renderer only: not a GPU renderer and not a tuned CPU one.
- One colour per splat (the four files hold degree 0 only); the `_high` files are not used.
- Views are still frames on an orbit round the demo's look-at point; the files carry no capture cameras; views from deep inside the scene or looking outward are not tested; flicker between frames is not measured.
- The reference picture is the full sort's picture of the same renderer, not a photograph.
- One constant per scene, tuned on that scene's own tuning views; nothing says it carries over to another scene.
- The gated arm is picked among 5 candidate constants on the tuning views, before any judged view is rendered; the judged views take no part in the pick. There is no fallback: a scene where no finite candidate holds the level on the tuning views has no gated arm and is a FAIL in that scene.
- The near distance is 2.0 % of the demo camera distance; splats nearer than that are dropped by every arm alike. The robust radius R is only the unit of the constant t; it is set largely by the background and says nothing about the size of the subject.
- With 32 timed and 96 judged views per scene the ranges are wide: a share truly at 90 % misses by chance about half the time. The range of a time ratio is a bootstrap over views and the range of a share is a Wilson range; both take the views as independent.
- The tile key reserve is 3 times the largest tuning view (at least 10,000,000 keys); a judged or timed view above it ends the run ERROR.
- No thread is pinned to a core and no priority is set; the twin arm shows the noise this leaves. The power check reads the name of the power plan only (Turbo).
- Wrongly hidden parts are reported in the lost-part table and the screenshots; they are not a gate criterion.
