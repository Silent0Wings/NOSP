# Idea 219 summary (full run): the constant splat cutoff on real captured scenes

**Gate, deciding: FAIL** (0 of 4 scenes hold all three legs: faster, the share at the level, no view under the floor). 0 of 4 scenes hold; per scene below.

- **bonsai**: no cut possible on this scene's tuning views. Nothing is gated for this scene and it counts as a FAIL of the idea in this scene. The most cautious candidate `const_floor` (t = no cut) has 32 of 32 tuning views at 30 dB or more, worst tuning view 200.00 dB. The reported arms were still timed (for example `stop_t03`: +25.82 % saving). MISSES.
- **truck**: no cut possible on this scene's tuning views. Nothing is gated for this scene and it counts as a FAIL of the idea in this scene. The most cautious candidate `const_floor` (t = no cut) has 32 of 32 tuning views at 30 dB or more, worst tuning view 200.00 dB. The reported arms were still timed (for example `stop_t03`: +31.91 % saving). MISSES.
- **garden**: no cut possible on this scene's tuning views. Nothing is gated for this scene and it counts as a FAIL of the idea in this scene. The most cautious candidate `const_floor` (t = 0.649934407) has 26 of 32 tuning views at 30 dB or more, worst tuning view 24.42 dB. The reported arms were still timed (for example `stop_t03`: +30.22 % saving). MISSES.
- **stump**: no cut possible on this scene's tuning views. Nothing is gated for this scene and it counts as a FAIL of the idea in this scene. The most cautious candidate `const_floor` (t = 0.705870796) has 24 of 32 tuning views at 30 dB or more, worst tuning view 20.16 dB. The reported arms were still timed (for example `stop_t03`: +28.36 % saving). MISSES.

GATED: a PASS is a winner. Per scene only the best passing constant is judged; the other arms are reported. A scene where no constant holds on the tuning views is a FAIL in that scene.

Gate status: GATED (owner's picks, decisions 351 and 352: idea 215's gate in every scene; at least 90 % of the judged views at 30 dB and no view under 25 dB; the gated arm is the best passing constant of five candidates; a scene where no constant holds is a FAIL in that scene).

**Scope.** Four scenes, 512 x 512, 32 tuning, 32 timed and 64 quality-only views per scene, 4 repeats (the first 1 dropped). CPU tile renderer only (the engine's reference renderer, copied with timers), one thread. Frame = one view of the splat pass, camera to image. Device: CPU; no network exists, so nothing is trained and there is no inference time on any device.

Image size: 512 x 512, decided before the timed stages: the pilot measured 1.43 s per full frame at 512 x 512 (garden); the rule is 384 x 384 above 3.5 s.

Scene reading (picked by eye from the decode pictures): rotation order wxyz, colour bytes taken as display values.

**Validity lines:** pins_match yes, reader_checks_pass yes, decode_pictures_confirmed yes, view_lists_unchanged yes, constants_unchanged yes, tuning_views_apart_from_judged yes, parity_exact yes, controls_equal_full yes, every_render_ok yes, view_counts_complete_and_range_finite yes, timed_frames_ok_and_keys_equal_quality yes, full_twin_within_tolerance yes, turbo_before_and_after yes, stop_guard_holds yes.

On the bunny, for comparison: Idea 215 on the bunny (50 000 splats, 256 x 256): const_d05 25.75 % faster, 819 of 894 fresh views at 30 dB or more (91.61 %), worst view 25.2 dB.

## bonsai

866,002 splats in 1 section(s); demo camera distance 7.993, elevation 35.2 degrees. Near distance 0.1599: 2.0 % of the demo camera distance, 2.9 % of the closest camera band's distance (5.595); a splat whose centre is nearer than that is dropped by every arm. Depth scale of the cut: R = 16.9708, the distance from the look-at point that holds 95 % of the opacity-weighted splats. R is set largely by the background (303 % of the closest band's distance here); it is a unit for t, not the extent of the subject. Cut depth of a constant t on a view at distance d from the look-at point: (d - R) + t x 2R, so t = 0.5 is the depth of the look-at point. For scale only: idea 215's bounds-based interval for the demo camera would span -26.47 to 32.26 (set by stray far splats); t = 0 to 1 spans -8.98 to 24.96 here (a negative depth is behind the camera). Cross-checks, reported only: the opacity-weighted median centre is 2.504 from the look-at point; the up vector is 19.5 degrees from the direction of least spread.

Full frame: median 723.4 ms (mean 715.1 ms). Scene load and decode: 0.08 s, not in a frame.

Tuning (32 tuning views, oracle at 30 dB): oracle t smallest n/a, quartiles n/a / n/a / n/a, largest n/a; no cut possible on 100.0 % of the views; the oracle removes 0.0 % of the tile keys. That is under 10 %: no constant can do better on this scene.

Constants and what each removes (judged views), with their quality on the tuning views:

| arm | t | depth behind the look-at point (share of R) | splats removed | tile keys removed | blends removed | tuning views at 30 dB | worst tuning view (dB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| const_floor | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |
| const_p90 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |
| const_p75 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |
| const_p50 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |
| const_p25 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |

### Time per frame, against the full sort (median per view, 95 % range over views)

| arm | time ratio | 95 % range | saving | views at 30 dB | count | range of the share | worst view (dB) | tile keys removed |
|---|---:|---|---:|---:|---:|---|---:|---:|
| full_lean | 0.994 | 0.991 to 0.998 | +0.62 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| full_twin | 1.000 | 0.999 to 1.002 | -0.02 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_inf | 1.000 | 0.998 to 1.003 | -0.00 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_floor | 1.000 | 0.998 to 1.001 | +0.03 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_p90 | 1.000 | 0.999 to 1.002 | +0.02 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_p75 | 1.001 | 0.999 to 1.003 | -0.12 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_p50 | 1.002 | 1.000 to 1.005 | -0.23 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_p25 | 1.001 | 0.998 to 1.006 | -0.07 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| stop_t03 | 0.742 | 0.734 to 0.752 | +25.82 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 38.98 | 0.0 % |

No gated arm in this scene (no cut possible on this scene's tuning views); the rows above are reported arms only.

Per distance band, `const_floor` (band = share of the demo distance: 0.7, 1, 1.4; reported only):

| band | time ratio (median) | judged views at 30 dB | worst view (dB) |
|---|---:|---:|---:|
| 0 | 0.999 | 33 of 33 | 200.00 |
| 1 | 0.998 | 32 of 32 | 200.00 |
| 2 | 1.000 | 31 of 31 | 200.00 |

### Time by part (median per frame in ms, with its share of the frame)

The frustum part includes clearing the buffers. A share is the median of the part over the median of the frame, so the four shares need not add up to 100.

| arm | frame median (ms) | frame mean (ms) | frustum | cutoff, projection, emit | sort and tile ranges | blend |
|---|---:|---:|---:|---:|---:|---:|
| full | 723.4 | 715.1 | 19.5 (2.7 %) | 27.1 (3.7 %) | 19.4 (2.7 %) | 659.3 (91.1 %) |
| full_lean | 722.6 | 711.4 | 14.9 (2.1 %) | 27.3 (3.8 %) | 19.6 (2.7 %) | 661.7 (91.6 %) |
| full_twin | 721.3 | 715.0 | 19.5 (2.7 %) | 27.5 (3.8 %) | 19.2 (2.7 %) | 655.3 (90.9 %) |
| const_inf | 727.1 | 715.5 | 19.5 (2.7 %) | 27.3 (3.8 %) | 19.5 (2.7 %) | 661.0 (90.9 %) |
| const_floor | 722.3 | 715.2 | 19.4 (2.7 %) | 27.3 (3.8 %) | 19.4 (2.7 %) | 659.4 (91.3 %) |
| const_p90 | 725.6 | 715.3 | 19.4 (2.7 %) | 27.4 (3.8 %) | 19.6 (2.7 %) | 661.2 (91.1 %) |
| const_p75 | 727.5 | 720.0 | 19.5 (2.7 %) | 27.4 (3.8 %) | 19.3 (2.7 %) | 662.4 (91.1 %) |
| const_p50 | 723.2 | 715.8 | 19.5 (2.7 %) | 27.5 (3.8 %) | 19.5 (2.7 %) | 656.4 (90.8 %) |
| const_p25 | 724.9 | 716.4 | 19.5 (2.7 %) | 27.3 (3.8 %) | 19.5 (2.7 %) | 657.0 (90.6 %) |
| stop_t03 | 544.5 | 529.7 | 19.4 (3.6 %) | 27.4 (5.0 %) | 19.5 (3.6 %) | 478.2 (87.8 %) |

Where the saving of stop_t03 comes from (against the full sort; median per part, shares of the sum of the four part savings, 180.7 ms): frustum test (with clearing the buffers) 0.0 % (0.0 ms); cutoff, projection and key emit -0.2 % (-0.3 ms); sort and tile ranges -0.1 % (-0.1 ms); blend 100.2 % (181.0 ms). The largest share is the blend part.

### Quality at each level (judged views; count, share and its 95 % range)

| arm | 40 dB | 35 dB | 30 dB | 25 dB | worst (dB) | median (dB) | mean (dB) |
|---|---|---|---|---|---:|---:|---:|
| full_lean | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| full_twin | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_inf | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_floor | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_p90 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_p75 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_p50 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_p25 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| stop_t03 | 89 of 96 (92.7 %; 85.7 % to 96.4 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 38.98 | 43.65 | 43.23 |

### Lost parts (reported, never a criterion)

Bad pixel: the largest channel error is above 0.1. Largest lost region: the largest connected group of bad pixels, as a share of the picture. A view is flagged "part lost" when that region is above 0.5 % of the picture. Lost coverage: pixels at least half opaque in the full picture and under half opaque in the arm's.

| arm | views with a part lost | largest lost region (worst view) | median bad-pixel share | worst lost coverage | flagged views |
|---|---:|---:|---:|---:|---|
| full_lean | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| full_twin | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_inf | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_floor | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_p90 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_p75 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_p50 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_p25 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| stop_t03 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |

Screenshots (36 files; full | arm | difference x 4 with the largest lost region outlined): the worst view by PSNR, the worst by lost region, the median view and one typical view per band, for const_floor, const_p90, const_p75, const_p50, const_p25, stop_t03. Review sheet (the worst view of each cut): `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\219_constant_splat_cutoff_real_scenes\full\10_quality_bonsai\review_bonsai.png`. Clock read cost: clock_read_ns_mean=19.9885, reads=1000000.

## truck

1,214,167 splats in 1 section(s); demo camera distance 3.583, elevation 19.7 degrees. Near distance 0.0717: 2.0 % of the demo camera distance, 2.9 % of the closest camera band's distance (2.508); a splat whose centre is nearer than that is dropped by every arm. Depth scale of the cut: R = 44.8644, the distance from the look-at point that holds 95 % of the opacity-weighted splats. R is set largely by the background (1789 % of the closest band's distance here); it is a unit for t, not the extent of the subject. Cut depth of a constant t on a view at distance d from the look-at point: (d - R) + t x 2R, so t = 0.5 is the depth of the look-at point. For scale only: idea 215's bounds-based interval for the demo camera would span -103.38 to 61.15 (set by stray far splats); t = 0 to 1 spans -41.28 to 48.45 here (a negative depth is behind the camera). Cross-checks, reported only: the opacity-weighted median centre is 1.744 from the look-at point; the up vector is 7.4 degrees from the direction of least spread.

Full frame: median 698.5 ms (mean 725.6 ms). Scene load and decode: 0.11 s, not in a frame.

Tuning (32 tuning views, oracle at 30 dB): oracle t smallest n/a, quartiles n/a / n/a / n/a, largest n/a; no cut possible on 100.0 % of the views; the oracle removes 0.0 % of the tile keys. That is under 10 %: no constant can do better on this scene.

Constants and what each removes (judged views), with their quality on the tuning views:

| arm | t | depth behind the look-at point (share of R) | splats removed | tile keys removed | blends removed | tuning views at 30 dB | worst tuning view (dB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| const_floor | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |
| const_p90 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |
| const_p75 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |
| const_p50 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |
| const_p25 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |

### Time per frame, against the full sort (median per view, 95 % range over views)

| arm | time ratio | 95 % range | saving | views at 30 dB | count | range of the share | worst view (dB) | tile keys removed |
|---|---:|---|---:|---:|---:|---|---:|---:|
| full_lean | 0.995 | 0.993 to 0.998 | +0.47 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| full_twin | 1.001 | 0.999 to 1.004 | -0.14 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_inf | 1.000 | 0.998 to 1.002 | -0.04 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_floor | 1.000 | 0.997 to 1.001 | +0.04 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_p90 | 0.999 | 0.997 to 1.002 | +0.08 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_p75 | 1.000 | 0.996 to 1.002 | +0.01 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_p50 | 1.000 | 0.997 to 1.002 | +0.01 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_p25 | 1.000 | 0.997 to 1.001 | +0.02 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| stop_t03 | 0.681 | 0.674 to 0.694 | +31.91 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 36.98 | 0.0 % |

No gated arm in this scene (no cut possible on this scene's tuning views); the rows above are reported arms only.

Per distance band, `const_floor` (band = share of the demo distance: 0.7, 1, 1.4; reported only):

| band | time ratio (median) | judged views at 30 dB | worst view (dB) |
|---|---:|---:|---:|
| 0 | 1.000 | 33 of 33 | 200.00 |
| 1 | 0.997 | 32 of 32 | 200.00 |
| 2 | 0.999 | 31 of 31 | 200.00 |

### Time by part (median per frame in ms, with its share of the frame)

The frustum part includes clearing the buffers. A share is the median of the part over the median of the frame, so the four shares need not add up to 100.

| arm | frame median (ms) | frame mean (ms) | frustum | cutoff, projection, emit | sort and tile ranges | blend |
|---|---:|---:|---:|---:|---:|---:|
| full | 698.5 | 725.6 | 23.3 (3.3 %) | 16.6 (2.4 %) | 24.0 (3.4 %) | 635.0 (90.9 %) |
| full_lean | 695.0 | 722.9 | 20.2 (2.9 %) | 16.4 (2.4 %) | 23.5 (3.4 %) | 635.0 (91.4 %) |
| full_twin | 702.8 | 726.8 | 23.1 (3.3 %) | 16.5 (2.4 %) | 23.8 (3.4 %) | 639.4 (91.0 %) |
| const_inf | 698.6 | 726.1 | 23.2 (3.3 %) | 16.7 (2.4 %) | 23.8 (3.4 %) | 635.8 (91.0 %) |
| const_floor | 702.0 | 726.2 | 23.1 (3.3 %) | 16.5 (2.3 %) | 23.8 (3.4 %) | 637.9 (90.9 %) |
| const_p90 | 699.3 | 725.3 | 23.1 (3.3 %) | 16.6 (2.4 %) | 23.6 (3.4 %) | 634.0 (90.7 %) |
| const_p75 | 700.7 | 726.1 | 23.1 (3.3 %) | 16.5 (2.4 %) | 23.9 (3.4 %) | 635.8 (90.7 %) |
| const_p50 | 701.4 | 726.5 | 23.2 (3.3 %) | 16.6 (2.4 %) | 24.1 (3.4 %) | 637.9 (90.9 %) |
| const_p25 | 700.0 | 725.9 | 23.2 (3.3 %) | 16.7 (2.4 %) | 23.6 (3.4 %) | 636.0 (90.9 %) |
| stop_t03 | 486.0 | 495.1 | 23.2 (4.8 %) | 16.5 (3.4 %) | 23.7 (4.9 %) | 421.8 (86.8 %) |

Where the saving of stop_t03 comes from (against the full sort; median per part, shares of the sum of the four part savings, 213.6 ms): frustum test (with clearing the buffers) 0.0 % (0.0 ms); cutoff, projection and key emit 0.0 % (0.1 ms); sort and tile ranges 0.2 % (0.3 ms); blend 99.8 % (213.2 ms). The largest share is the blend part.

### Quality at each level (judged views; count, share and its 95 % range)

| arm | 40 dB | 35 dB | 30 dB | 25 dB | worst (dB) | median (dB) | mean (dB) |
|---|---|---|---|---|---:|---:|---:|
| full_lean | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| full_twin | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_inf | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_floor | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_p90 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_p75 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_p50 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_p25 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| stop_t03 | 28 of 96 (29.2 %; 21.0 % to 38.9 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 36.98 | 38.96 | 39.23 |

### Lost parts (reported, never a criterion)

Bad pixel: the largest channel error is above 0.1. Largest lost region: the largest connected group of bad pixels, as a share of the picture. A view is flagged "part lost" when that region is above 0.5 % of the picture. Lost coverage: pixels at least half opaque in the full picture and under half opaque in the arm's.

| arm | views with a part lost | largest lost region (worst view) | median bad-pixel share | worst lost coverage | flagged views |
|---|---:|---:|---:|---:|---|
| full_lean | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| full_twin | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_inf | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_floor | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_p90 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_p75 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_p50 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_p25 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| stop_t03 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |

Screenshots (36 files; full | arm | difference x 4 with the largest lost region outlined): the worst view by PSNR, the worst by lost region, the median view and one typical view per band, for const_floor, const_p90, const_p75, const_p50, const_p25, stop_t03. Review sheet (the worst view of each cut): `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\219_constant_splat_cutoff_real_scenes\full\11_quality_truck\review_truck.png`. Clock read cost: clock_read_ns_mean=19.9355, reads=1000000.

## garden

3,135,539 splats in 1 section(s); demo camera distance 5.716, elevation 33.9 degrees. Near distance 0.1143: 2.0 % of the demo camera distance, 2.9 % of the closest camera band's distance (4.001); a splat whose centre is nearer than that is dropped by every arm. Depth scale of the cut: R = 32.1563, the distance from the look-at point that holds 95 % of the opacity-weighted splats. R is set largely by the background (804 % of the closest band's distance here); it is a unit for t, not the extent of the subject. Cut depth of a constant t on a view at distance d from the look-at point: (d - R) + t x 2R, so t = 0.5 is the depth of the look-at point. For scale only: idea 215's bounds-based interval for the demo camera would span -57.91 to 68.00 (set by stray far splats); t = 0 to 1 spans -26.44 to 37.87 here (a negative depth is behind the camera). Cross-checks, reported only: the opacity-weighted median centre is 1.547 from the look-at point; the up vector is 1.6 degrees from the direction of least spread.

Full frame: median 1332.3 ms (mean 1369.0 ms). Scene load and decode: 0.28 s, not in a frame.

Tuning (32 tuning views, oracle at 30 dB): oracle t smallest 0.570, quartiles 0.571 / 0.571 / 0.572, largest 0.572; no cut possible on 87.5 % of the views; the oracle removes 0.3 % of the tile keys. That is under 10 %: no constant can do better on this scene.

Constants and what each removes (judged views), with their quality on the tuning views:

| arm | t | depth behind the look-at point (share of R) | splats removed | tile keys removed | blends removed | tuning views at 30 dB | worst tuning view (dB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| const_floor | 0.6499 | 0.300 | 1.1 % | 1.0 % | 1.0 % | 26 of 32 | 24.42 |
| const_p90 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |
| const_p75 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |
| const_p50 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |
| const_p25 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |

### Time per frame, against the full sort (median per view, 95 % range over views)

| arm | time ratio | 95 % range | saving | views at 30 dB | count | range of the share | worst view (dB) | tile keys removed |
|---|---:|---|---:|---:|---:|---|---:|---:|
| full_lean | 0.992 | 0.988 to 0.995 | +0.82 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| full_twin | 0.999 | 0.997 to 1.000 | +0.15 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_inf | 0.999 | 0.997 to 1.004 | +0.05 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_floor | 0.996 | 0.991 to 0.998 | +0.39 % | 79.17 % | 76 of 96 | 70.00 % to 86.09 % | 18.95 | 1.0 % |
| const_p90 | 1.000 | 0.997 to 1.003 | -0.05 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_p75 | 1.000 | 0.998 to 1.002 | +0.04 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_p50 | 0.998 | 0.996 to 1.000 | +0.21 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_p25 | 0.999 | 0.998 to 1.004 | +0.06 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| stop_t03 | 0.698 | 0.691 to 0.705 | +30.22 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 39.30 | 0.0 % |

No gated arm in this scene (no cut possible on this scene's tuning views); the rows above are reported arms only.

Per distance band, `const_floor` (band = share of the demo distance: 0.7, 1, 1.4; reported only):

| band | time ratio (median) | judged views at 30 dB | worst view (dB) |
|---|---:|---:|---:|
| 0 | 0.999 | 28 of 33 | 20.81 |
| 1 | 0.996 | 24 of 32 | 20.45 |
| 2 | 0.994 | 24 of 31 | 18.95 |

### Time by part (median per frame in ms, with its share of the frame)

The frustum part includes clearing the buffers. A share is the median of the part over the median of the frame, so the four shares need not add up to 100.

| arm | frame median (ms) | frame mean (ms) | frustum | cutoff, projection, emit | sort and tile ranges | blend |
|---|---:|---:|---:|---:|---:|---:|
| full | 1332.3 | 1369.0 | 60.0 (4.5 %) | 50.0 (3.8 %) | 38.3 (2.9 %) | 1181.0 (88.6 %) |
| full_lean | 1313.5 | 1354.1 | 51.9 (4.0 %) | 49.6 (3.8 %) | 37.9 (2.9 %) | 1172.6 (89.3 %) |
| full_twin | 1316.5 | 1364.1 | 59.5 (4.5 %) | 49.5 (3.8 %) | 37.5 (2.8 %) | 1168.5 (88.8 %) |
| const_inf | 1317.7 | 1365.1 | 59.7 (4.5 %) | 50.2 (3.8 %) | 37.7 (2.9 %) | 1165.0 (88.4 %) |
| const_floor | 1292.3 | 1344.9 | 59.9 (4.6 %) | 48.5 (3.8 %) | 37.0 (2.9 %) | 1147.0 (88.8 %) |
| const_p90 | 1325.8 | 1366.9 | 60.1 (4.5 %) | 50.1 (3.8 %) | 38.1 (2.9 %) | 1174.1 (88.6 %) |
| const_p75 | 1313.1 | 1364.9 | 59.7 (4.5 %) | 49.5 (3.8 %) | 37.8 (2.9 %) | 1165.2 (88.7 %) |
| const_p50 | 1319.4 | 1363.4 | 59.7 (4.5 %) | 49.9 (3.8 %) | 37.5 (2.8 %) | 1168.4 (88.6 %) |
| const_p25 | 1326.9 | 1367.5 | 60.3 (4.5 %) | 50.0 (3.8 %) | 38.3 (2.9 %) | 1177.1 (88.7 %) |
| stop_t03 | 916.4 | 950.6 | 60.3 (6.6 %) | 49.7 (5.4 %) | 38.0 (4.1 %) | 766.8 (83.7 %) |

Where the saving of stop_t03 comes from (against the full sort; median per part, shares of the sum of the four part savings, 414.5 ms): frustum test (with clearing the buffers) -0.1 % (-0.3 ms); cutoff, projection and key emit 0.1 % (0.3 ms); sort and tile ranges 0.1 % (0.3 ms); blend 99.9 % (414.2 ms). The largest share is the blend part.

### Quality at each level (judged views; count, share and its 95 % range)

| arm | 40 dB | 35 dB | 30 dB | 25 dB | worst (dB) | median (dB) | mean (dB) |
|---|---|---|---|---|---:|---:|---:|
| full_lean | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| full_twin | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_inf | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_floor | 59 of 96 (61.5 %; 51.5 % to 70.6 %) | 66 of 96 (68.8 %; 58.9 % to 77.1 %) | 76 of 96 (79.2 %; 70.0 % to 86.1 %) | 87 of 96 (90.6 %; 83.1 % to 95.0 %) | 18.95 | 69.49 | 100.72 |
| const_p90 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_p75 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_p50 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_p25 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| stop_t03 | 84 of 96 (87.5 %; 79.4 % to 92.7 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 39.30 | 40.82 | 40.84 |

### Lost parts (reported, never a criterion)

Bad pixel: the largest channel error is above 0.1. Largest lost region: the largest connected group of bad pixels, as a share of the picture. A view is flagged "part lost" when that region is above 0.5 % of the picture. Lost coverage: pixels at least half opaque in the full picture and under half opaque in the arm's.

| arm | views with a part lost | largest lost region (worst view) | median bad-pixel share | worst lost coverage | flagged views |
|---|---:|---:|---:|---:|---|
| full_lean | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| full_twin | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_inf | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_floor | 26 of 96 (27.1 %) | 8.54 % (view 1031) | 0.00 % | 11.06 % | 1001, 1005, 1008, 1011, 1014, 1016, 1017, 1020, 1023, 1025, 1030, 1031 ... |
| const_p90 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_p75 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_p50 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_p25 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| stop_t03 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |

Screenshots (36 files; full | arm | difference x 4 with the largest lost region outlined): the worst view by PSNR, the worst by lost region, the median view and one typical view per band, for const_floor, const_p90, const_p75, const_p50, const_p25, stop_t03. Review sheet (the worst view of each cut): `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\219_constant_splat_cutoff_real_scenes\full\12_quality_garden\review_garden.png`. Clock read cost: clock_read_ns_mean=20.4208, reads=1000000.

## stump

3,060,987 splats in 1 section(s); demo camera distance 4.427, elevation 21.2 degrees. Near distance 0.0885: 2.0 % of the demo camera distance, 2.9 % of the closest camera band's distance (3.099); a splat whose centre is nearer than that is dropped by every arm. Depth scale of the cut: R = 93.2509, the distance from the look-at point that holds 95 % of the opacity-weighted splats. R is set largely by the background (3009 % of the closest band's distance here); it is a unit for t, not the extent of the subject. Cut depth of a constant t on a view at distance d from the look-at point: (d - R) + t x 2R, so t = 0.5 is the depth of the look-at point. For scale only: idea 215's bounds-based interval for the demo camera would span -208.56 to 164.97 (set by stray far splats); t = 0 to 1 spans -88.82 to 97.68 here (a negative depth is behind the camera). Cross-checks, reported only: the opacity-weighted median centre is 4.194 from the look-at point; the up vector is 16.1 degrees from the direction of least spread.

Full frame: median 995.9 ms (mean 971.6 ms). Scene load and decode: 0.26 s, not in a frame.

Tuning (32 tuning views, oracle at 30 dB): oracle t smallest n/a, quartiles n/a / n/a / n/a, largest n/a; no cut possible on 100.0 % of the views; the oracle removes 0.0 % of the tile keys. That is under 10 %: no constant can do better on this scene.

Constants and what each removes (judged views), with their quality on the tuning views:

| arm | t | depth behind the look-at point (share of R) | splats removed | tile keys removed | blends removed | tuning views at 30 dB | worst tuning view (dB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| const_floor | 0.7059 | 0.412 | 1.6 % | 1.4 % | 1.7 % | 24 of 32 | 20.16 |
| const_p90 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |
| const_p75 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |
| const_p50 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |
| const_p25 | no cut | no cut | 0.0 % | 0.0 % | 0.0 % | 32 of 32 | 200.00 |

### Time per frame, against the full sort (median per view, 95 % range over views)

| arm | time ratio | 95 % range | saving | views at 30 dB | count | range of the share | worst view (dB) | tile keys removed |
|---|---:|---|---:|---:|---:|---|---:|---:|
| full_lean | 0.992 | 0.990 to 0.994 | +0.79 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| full_twin | 0.999 | 0.996 to 1.003 | +0.05 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_inf | 0.999 | 0.995 to 1.003 | +0.08 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_floor | 0.987 | 0.978 to 0.994 | +1.29 % | 68.75 % | 66 of 96 | 58.91 % to 77.15 % | 18.46 | 1.4 % |
| const_p90 | 0.999 | 0.997 to 1.002 | +0.14 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_p75 | 1.000 | 0.997 to 1.003 | -0.01 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_p50 | 0.999 | 0.996 to 1.003 | +0.05 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| const_p25 | 1.000 | 0.996 to 1.001 | +0.03 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 200.00 | 0.0 % |
| stop_t03 | 0.716 | 0.709 to 0.721 | +28.36 % | 100.00 % | 96 of 96 | 96.15 % to 100.00 % | 44.16 | 0.0 % |

No gated arm in this scene (no cut possible on this scene's tuning views); the rows above are reported arms only.

Per distance band, `const_floor` (band = share of the demo distance: 0.7, 1, 1.4; reported only):

| band | time ratio (median) | judged views at 30 dB | worst view (dB) |
|---|---:|---:|---:|
| 0 | 0.986 | 24 of 33 | 18.46 |
| 1 | 0.987 | 23 of 32 | 22.12 |
| 2 | 0.988 | 19 of 31 | 20.01 |

### Time by part (median per frame in ms, with its share of the frame)

The frustum part includes clearing the buffers. A share is the median of the part over the median of the frame, so the four shares need not add up to 100.

| arm | frame median (ms) | frame mean (ms) | frustum | cutoff, projection, emit | sort and tile ranges | blend |
|---|---:|---:|---:|---:|---:|---:|
| full | 995.9 | 971.6 | 54.3 (5.4 %) | 37.6 (3.8 %) | 27.3 (2.7 %) | 881.1 (88.5 %) |
| full_lean | 990.3 | 964.5 | 48.4 (4.9 %) | 37.6 (3.8 %) | 27.0 (2.7 %) | 880.9 (89.0 %) |
| full_twin | 1002.2 | 971.5 | 54.4 (5.4 %) | 37.6 (3.8 %) | 27.3 (2.7 %) | 884.8 (88.3 %) |
| const_inf | 1001.4 | 971.7 | 54.5 (5.4 %) | 37.7 (3.8 %) | 27.2 (2.7 %) | 884.1 (88.3 %) |
| const_floor | 972.3 | 953.1 | 54.3 (5.6 %) | 37.7 (3.9 %) | 26.3 (2.7 %) | 853.8 (87.8 %) |
| const_p90 | 1006.3 | 972.3 | 54.3 (5.4 %) | 37.7 (3.7 %) | 27.3 (2.7 %) | 888.0 (88.2 %) |
| const_p75 | 1003.4 | 971.8 | 54.5 (5.4 %) | 37.9 (3.8 %) | 27.2 (2.7 %) | 885.4 (88.2 %) |
| const_p50 | 1008.2 | 972.2 | 54.4 (5.4 %) | 37.7 (3.7 %) | 27.1 (2.7 %) | 887.9 (88.1 %) |
| const_p25 | 1002.4 | 971.1 | 54.5 (5.4 %) | 37.7 (3.8 %) | 27.2 (2.7 %) | 883.2 (88.1 %) |
| stop_t03 | 710.4 | 696.0 | 54.4 (7.7 %) | 37.8 (5.3 %) | 27.1 (3.8 %) | 594.6 (83.7 %) |

Where the saving of stop_t03 comes from (against the full sort; median per part, shares of the sum of the four part savings, 286.4 ms): frustum test (with clearing the buffers) -0.0 % (-0.1 ms); cutoff, projection and key emit -0.0 % (-0.1 ms); sort and tile ranges 0.0 % (0.1 ms); blend 100.0 % (286.5 ms). The largest share is the blend part.

### Quality at each level (judged views; count, share and its 95 % range)

| arm | 40 dB | 35 dB | 30 dB | 25 dB | worst (dB) | median (dB) | mean (dB) |
|---|---|---|---|---|---:|---:|---:|
| full_lean | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| full_twin | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_inf | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_floor | 43 of 96 (44.8 %; 35.2 % to 54.7 %) | 53 of 96 (55.2 %; 45.3 % to 64.8 %) | 66 of 96 (68.8 %; 58.9 % to 77.1 %) | 81 of 96 (84.4 %; 75.8 % to 90.3 %) | 18.46 | 37.47 | 53.61 |
| const_p90 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_p75 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_p50 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| const_p25 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 200.00 | 200.00 | 200.00 |
| stop_t03 | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 96 of 96 (100.0 %; 96.2 % to 100.0 %) | 44.16 | 46.17 | 46.18 |

### Lost parts (reported, never a criterion)

Bad pixel: the largest channel error is above 0.1. Largest lost region: the largest connected group of bad pixels, as a share of the picture. A view is flagged "part lost" when that region is above 0.5 % of the picture. Lost coverage: pixels at least half opaque in the full picture and under half opaque in the arm's.

| arm | views with a part lost | largest lost region (worst view) | median bad-pixel share | worst lost coverage | flagged views |
|---|---:|---:|---:|---:|---|
| full_lean | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| full_twin | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_inf | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_floor | 37 of 96 (38.5 %) | 9.08 % (view 2010) | 0.57 % | 14.02 % | 1001, 1003, 1004, 1005, 1006, 1008, 1010, 1011, 1013, 1014, 1015, 1019 ... |
| const_p90 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_p75 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_p50 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| const_p25 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |
| stop_t03 | 0 of 96 (0.0 %) | 0.00 % (view 2063) | 0.00 % | 0.00 % | none |

Screenshots (36 files; full | arm | difference x 4 with the largest lost region outlined): the worst view by PSNR, the worst by lost region, the median view and one typical view per band, for const_floor, const_p90, const_p75, const_p50, const_p25, stop_t03. Review sheet (the worst view of each cut): `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\219_constant_splat_cutoff_real_scenes\full\13_quality_stump\review_stump.png`. Clock read cost: clock_read_ns_mean=19.9988, reads=1000000.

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
