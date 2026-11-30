# Idea 215 summary (quick run): the splat pass timed with a constant cutoff

**Gate (B): not judged** (quick run: wiring only). Numbers, as a description only: const_d05 frame time over the full sort: 0.718 (95 % range 0.651 to 0.756, +28.18 % saving, 48 views; against full_lean: 0.725, range 0.656 to 0.765). Quality: 44 of 48 fresh views at 30 dB or more (91.67 %, 95 % range 80.45 % to 96.71 %; needed 90 %).

GATED: a PASS is a winner. Only the gate arm is judged; the other arms are reported.

Gate status: GATED (owner's picks, decision 345: renderer (a), quality level const_d05 at 90 % of views at 30 dB, gate (B)).

**Scope (QUICK run, wiring only).** 5 000 splats, 128 x 128, 16 directions per shell (48 views), 2 repeats. The full run uses 50 000 splats, 256 x 256, 300 directions per shell and 7 repeats. No number below is a result. CPU tile renderer only (the engine's reference renderer, copied with timers), one thread, Bunny splats. Frame = one view of the splat pass, camera to image.

**Validity lines:** pins_match yes, shell_medians_equal_185 not run (quick), parity_exact yes, every_render_ok yes, anchor_equal_202 not run (quick), view_counts_complete_and_range_finite yes, timed_frames_ok_and_keys_equal_quality yes, fresh_angle_floor yes, full_twin_within_tolerance yes, turbo_before_and_after yes.

Fresh views against idea 33's directions (1536 old views; dataset read, not pinned in quick): smallest angle to the nearest old direction 0.790 degrees, median 3.674 degrees (floor 0.5 degrees). 0 of 48 emitted views were under the floor and were dropped before any rendering (a guard of the main session).

Anchor (the old views): not run (quick).

## Time per frame, against the full sort (median per view, 95 % range over views)

Each time saving stands beside its quality cost. The share column is the views at 30 dB or more, with the count and a 95 % range (Wilson).

| arm | time ratio | 95 % range | saving | views at 30 dB | count | range of the share | worst view (dB) | keys removed (%) |
|---|---:|---|---:|---:|---:|---|---:|---:|
| full_lean | 0.987 | 0.984 to 0.991 | +1.29 % | 100.00 % | 48 of 48 | 92.59 % to 100.00 % | 200.00 | 0.00 |
| full_twin | 0.997 | 0.995 to 1.001 | +0.29 % | 100.00 % | 48 of 48 | 92.59 % to 100.00 % | 200.00 | 0.00 |
| const_inf | 1.000 | 0.996 to 1.004 | +0.03 % | 100.00 % | 48 of 48 | 92.59 % to 100.00 % | 200.00 | 0.00 |
| const_m00 | 0.789 | 0.732 to 0.826 | +21.13 % | 97.92 % | 47 of 48 | 89.10 % to 99.63 % | 29.46 | 27.64 |
| const_d05 | 0.718 | 0.651 to 0.756 | +28.18 % | 91.67 % | 44 of 48 | 80.45 % to 96.71 % | 26.01 | 36.54 |
| const_d10 | 0.630 | 0.575 to 0.672 | +36.95 % | 75.00 % | 36 of 48 | 61.22 % to 85.08 % | 24.88 | 45.37 |
| const_d15 | 0.549 | 0.459 to 0.583 | +45.12 % | 58.33 % | 28 of 48 | 44.28 % to 71.15 % | 23.82 | 54.04 |

const_d05 against full_lean (the full sort without the per-splat near-depth call, which only a cutoff needs; reported, not gated): ratio 0.725, 95 % range 0.656 to 0.765, +27.51 % saving, 48 views.

## Per shell, the gate arm (const_d05; reported, the gate reads all views together)

| shell | time ratio | 95 % range | saving | views at 30 dB | count | range of the share | worst view (dB) |
|---|---:|---|---:|---:|---:|---|---:|
| shell 0 (distance 1.5) | 0.778 | 0.705 to 0.835 | +22.15 % | 81.25 % | 13 of 16 | 56.99 % to 93.41 % | 26.01 |
| shell 1 (distance 2.5) | 0.742 | 0.616 to 0.799 | +25.76 % | 93.75 % | 15 of 16 | 71.67 % to 98.89 % | 29.65 |
| shell 2 (distance 4) | 0.606 | 0.483 to 0.709 | +39.45 % | 100.00 % | 16 of 16 | 80.64 % to 100.00 % | 32.37 |

Per shell, every arm (median time ratio against the full sort):

| arm | shell 0 (distance 1.5) | shell 1 (distance 2.5) | shell 2 (distance 4) |
|---|---:|---:|---:|
| full_lean | 0.989 | 0.984 | 0.990 |
| full_twin | 0.999 | 0.996 | 0.999 |
| const_inf | 1.001 | 0.998 | 1.000 |
| const_m00 | 0.852 | 0.773 | 0.690 |
| const_d05 | 0.778 | 0.742 | 0.606 |
| const_d10 | 0.698 | 0.646 | 0.511 |
| const_d15 | 0.603 | 0.555 | 0.419 |

## Time by part (median per frame in ms, with its share of the frame)

The frustum part includes clearing the buffers (image, transmittance, per-splat contribution). A share is the median of the part over the median of the frame, so the four shares need not add up to 100.

| arm | frame median (ms) | frame mean (ms) | frustum | cutoff, projection, emit | sort and tile ranges | blend |
|---|---:|---:|---:|---:|---:|---:|
| full | 4.634 | 4.535 | 0.163 (3.5 %) | 0.353 (7.6 %) | 0.128 (2.8 %) | 3.984 (86.0 %) |
| full_lean | 4.595 | 4.471 | 0.117 (2.5 %) | 0.352 (7.7 %) | 0.125 (2.7 %) | 3.995 (86.9 %) |
| full_twin | 4.633 | 4.520 | 0.164 (3.5 %) | 0.355 (7.7 %) | 0.124 (2.7 %) | 3.994 (86.2 %) |
| const_inf | 4.670 | 4.526 | 0.164 (3.5 %) | 0.355 (7.6 %) | 0.128 (2.7 %) | 4.030 (86.3 %) |
| const_m00 | 3.393 | 3.516 | 0.163 (4.8 %) | 0.271 (8.0 %) | 0.089 (2.6 %) | 2.843 (83.8 %) |
| const_d05 | 3.104 | 3.167 | 0.164 (5.3 %) | 0.241 (7.8 %) | 0.080 (2.6 %) | 2.603 (83.9 %) |
| const_d10 | 2.725 | 2.807 | 0.164 (6.0 %) | 0.209 (7.7 %) | 0.069 (2.5 %) | 2.259 (82.9 %) |
| const_d15 | 2.412 | 2.418 | 0.164 (6.8 %) | 0.178 (7.4 %) | 0.059 (2.4 %) | 1.975 (81.9 %) |

Where the saving comes from (const_d05 against the full sort; median per part, shares of the sum of the four part savings, 1.540 ms): frustum test (with clearing the buffers) -0.1 % (-0.001 ms); cutoff, projection and key emit 7.3 % (0.112 ms); sort and tile ranges 3.1 % (0.048 ms); blend 89.7 % (1.381 ms). The largest share is the blend part.

## Quality at each level (fresh views; the 202 level is shown beside it)

| arm | 40 dB | 35 dB | 30 dB | 25 dB | worst (dB) | median (dB) | mean (dB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| full | 100.00 % | 100.00 % | 100.00 % | 100.00 % | 200.00 | 200.00 | 200.00 |
| full_lean | 100.00 % | 100.00 % | 100.00 % | 100.00 % | 200.00 | 200.00 | 200.00 |
| full_twin | 100.00 % | 100.00 % | 100.00 % | 100.00 % | 200.00 | 200.00 | 200.00 |
| const_inf | 100.00 % | 100.00 % | 100.00 % | 100.00 % | 200.00 | 200.00 | 200.00 |
| const_m00 | 60.42 % | 83.33 % | 97.92 % | 100.00 % | 29.46 | 41.99 | 44.08 |
| const_d05 | 22.92 % | 62.50 % | 91.67 % | 100.00 % | 26.01 | 35.81 | 37.33 |
| const_d10 | 8.33 % | 31.25 % | 75.00 % | 97.92 % | 24.88 | 32.93 | 33.58 |
| const_d15 | 2.08 % | 18.75 % | 58.33 % | 93.75 % | 23.82 | 30.83 | 31.16 |

202's levels (its 309 old views, for comparison): const_d05 90.61 % at 30 dB, worst 25.13 dB; const_d10 75.40 % at 30 dB, worst 24.22 dB; const_d15 92.23 % at 25 dB, worst 22.71 dB.

## Timer and order

Clock read cost (measured by the tool; five reads per frame): clock_read_ns_mean=20.3191
reads=1000000

Arm order: a seeded shuffle of the arms per (view, repeat) inside the tool (seed 21502). The first 1 repeat(s) are dropped as warm-up. For a cutoff arm the view's depth interval and the denormalize run inside the timed frame.

## Limits

- One mesh (Bunny splats), one thread, the CPU renderer only; no GPU renderer is timed.
- Fresh views only: the 309 old views were read before and are used as the anchor only.
- The 95 % range of a time ratio is a bootstrap over views that treats the views as independent, although each direction appears in all three shells; the true range may be wider. The range of a share (Wilson) makes the same assumption.
- No thread is pinned to a core and no priority is set; the system may move the thread between frames. The twin arm shows the noise this leaves.
- The power check reads the name of the power plan only (Turbo), before and after the timed stage; it does not read the clock speed or the temperature.
- full_lean shows how much of the gap to `full` is the near-depth call that the full sort makes without needing it; the gate still reads `full`, as written before the run.
- Screenshots are written for the worst, median and one view per shell; they must be read before any result is accepted.
