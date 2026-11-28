# Idea 215 summary (full run): the splat pass timed with a constant cutoff

**Gate (B), deciding: PASS.** Faster than the full sort with the 95 % range below 1: yes; quality level holds on the fresh views: yes. const_d05 frame time over the full sort: 0.742 (95 % range 0.729 to 0.752, +25.75 % saving, 894 views; against full_lean: 0.753, range 0.741 to 0.764). Quality: 819 of 894 fresh views at 30 dB or more (91.61 %, 95 % range 89.61 % to 93.25 %; needed 90 %).

GATED: a PASS is a winner. Only the gate arm is judged; the other arms are reported.

Gate status: GATED (owner's picks, decision 345: renderer (a), quality level const_d05 at 90 % of views at 30 dB, gate (B)).

**Scope.** 50 000 splats, 256 x 256, 300 directions per shell (894 views), 7 repeats. CPU tile renderer only (the engine's reference renderer, copied with timers), one thread, Bunny splats. Frame = one view of the splat pass, camera to image.

**Validity lines:** pins_match yes, shell_medians_equal_185 yes, parity_exact yes, every_render_ok yes, anchor_equal_202 yes, view_counts_complete_and_range_finite yes, timed_frames_ok_and_keys_equal_quality yes, fresh_angle_floor yes, full_twin_within_tolerance yes, turbo_before_and_after yes.

Fresh views against idea 33's directions (1536 old views; dataset pinned): smallest angle to the nearest old direction 0.506 degrees, median 3.667 degrees (floor 0.5 degrees). 6 of 900 emitted views were under the floor and were dropped before any rendering (a guard of the main session).

Anchor (the old views, untimed): const_d05 280 of 309 views at 30 dB (0.9061; 202 recorded 0.9061), worst view 25.13 dB (202 recorded 25.13 dB); key sums equal 202's record.

## Time per frame, against the full sort (median per view, 95 % range over views)

Each time saving stands beside its quality cost. The share column is the views at 30 dB or more, with the count and a 95 % range (Wilson).

| arm | time ratio | 95 % range | saving | views at 30 dB | count | range of the share | worst view (dB) | keys removed (%) |
|---|---:|---|---:|---:|---:|---|---:|---:|
| full_lean | 0.985 | 0.984 to 0.986 | +1.53 % | 100.00 % | 894 of 894 | 99.57 % to 100.00 % | 200.00 | 0.00 |
| full_twin | 1.000 | 1.000 to 1.001 | -0.02 % | 100.00 % | 894 of 894 | 99.57 % to 100.00 % | 200.00 | 0.00 |
| const_inf | 1.001 | 1.000 to 1.001 | -0.06 % | 100.00 % | 894 of 894 | 99.57 % to 100.00 % | 200.00 | 0.00 |
| const_m00 | 0.824 | 0.815 to 0.834 | +17.57 % | 97.54 % | 872 of 894 | 96.30 % to 98.37 % | 26.35 | 27.96 |
| const_d05 | 0.742 | 0.729 to 0.752 | +25.75 % | 91.61 % | 819 of 894 | 89.61 % to 93.25 % | 25.18 | 37.31 |
| const_d10 | 0.650 | 0.639 to 0.663 | +34.99 % | 76.17 % | 681 of 894 | 73.27 % to 78.85 % | 24.08 | 46.92 |
| const_d15 | 0.559 | 0.545 to 0.566 | +44.12 % | 54.47 % | 487 of 894 | 51.20 % to 57.71 % | 22.36 | 56.46 |

const_d05 against full_lean (the full sort without the per-splat near-depth call, which only a cutoff needs; reported, not gated): ratio 0.753, 95 % range 0.741 to 0.764, +24.69 % saving, 894 views.

## Per shell, the gate arm (const_d05; reported, the gate reads all views together)

| shell | time ratio | 95 % range | saving | views at 30 dB | count | range of the share | worst view (dB) |
|---|---:|---|---:|---:|---:|---|---:|
| shell 0 (distance 1.5) | 0.829 | 0.816 to 0.845 | +17.07 % | 79.87 % | 238 of 298 | 74.95 % to 84.03 % | 25.18 |
| shell 1 (distance 2.5) | 0.744 | 0.723 to 0.762 | +25.55 % | 94.97 % | 283 of 298 | 91.86 % to 96.93 % | 28.61 |
| shell 2 (distance 4) | 0.629 | 0.614 to 0.652 | +37.05 % | 100.00 % | 298 of 298 | 98.73 % to 100.00 % | 31.52 |

Per shell, every arm (median time ratio against the full sort):

| arm | shell 0 (distance 1.5) | shell 1 (distance 2.5) | shell 2 (distance 4) |
|---|---:|---:|---:|
| full_lean | 0.983 | 0.985 | 0.986 |
| full_twin | 1.000 | 1.000 | 1.001 |
| const_inf | 1.000 | 1.001 | 1.001 |
| const_m00 | 0.894 | 0.815 | 0.720 |
| const_d05 | 0.829 | 0.744 | 0.629 |
| const_d10 | 0.761 | 0.668 | 0.541 |
| const_d15 | 0.674 | 0.574 | 0.448 |

## Time by part (median per frame in ms, with its share of the frame)

The frustum part includes clearing the buffers (image, transmittance, per-splat contribution). A share is the median of the part over the median of the frame, so the four shares need not add up to 100.

| arm | frame median (ms) | frame mean (ms) | frustum | cutoff, projection, emit | sort and tile ranges | blend |
|---|---:|---:|---:|---:|---:|---:|
| full | 28.165 | 28.748 | 1.598 (5.7 %) | 3.316 (11.8 %) | 1.225 (4.4 %) | 22.001 (78.1 %) |
| full_lean | 27.728 | 28.312 | 1.161 (4.2 %) | 3.317 (12.0 %) | 1.225 (4.4 %) | 21.983 (79.3 %) |
| full_twin | 28.171 | 28.745 | 1.597 (5.7 %) | 3.315 (11.8 %) | 1.225 (4.3 %) | 22.000 (78.1 %) |
| const_inf | 28.184 | 28.761 | 1.597 (5.7 %) | 3.326 (11.8 %) | 1.226 (4.3 %) | 22.001 (78.1 %) |
| const_m00 | 22.909 | 23.025 | 1.597 (7.0 %) | 2.433 (10.6 %) | 0.891 (3.9 %) | 18.022 (78.7 %) |
| const_d05 | 20.824 | 20.879 | 1.597 (7.7 %) | 2.134 (10.2 %) | 0.771 (3.7 %) | 16.333 (78.4 %) |
| const_d10 | 18.551 | 18.530 | 1.597 (8.6 %) | 1.820 (9.8 %) | 0.652 (3.5 %) | 14.458 (77.9 %) |
| const_d15 | 16.006 | 16.017 | 1.598 (10.0 %) | 1.485 (9.3 %) | 0.534 (3.3 %) | 12.360 (77.2 %) |

Where the saving comes from (const_d05 against the full sort; median per part, shares of the sum of the four part savings, 7.305 ms): frustum test (with clearing the buffers) 0.0 % (0.001 ms); cutoff, projection and key emit 16.2 % (1.181 ms); sort and tile ranges 6.2 % (0.455 ms); blend 77.6 % (5.668 ms). The largest share is the blend part.

## Quality at each level (fresh views; the 202 level is shown beside it)

| arm | 40 dB | 35 dB | 30 dB | 25 dB | worst (dB) | median (dB) | mean (dB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| full | 100.00 % | 100.00 % | 100.00 % | 100.00 % | 200.00 | 200.00 | 200.00 |
| full_lean | 100.00 % | 100.00 % | 100.00 % | 100.00 % | 200.00 | 200.00 | 200.00 |
| full_twin | 100.00 % | 100.00 % | 100.00 % | 100.00 % | 200.00 | 200.00 | 200.00 |
| const_inf | 100.00 % | 100.00 % | 100.00 % | 100.00 % | 200.00 | 200.00 | 200.00 |
| const_m00 | 52.01 % | 80.43 % | 97.54 % | 100.00 % | 26.35 | 40.44 | 45.90 |
| const_d05 | 26.96 % | 57.05 % | 91.61 % | 100.00 % | 25.18 | 35.76 | 37.53 |
| const_d10 | 9.84 % | 30.87 % | 76.17 % | 98.77 % | 24.08 | 32.72 | 33.48 |
| const_d15 | 2.68 % | 16.33 % | 54.47 % | 93.74 % | 22.36 | 30.57 | 30.89 |

202's levels (its 309 old views, for comparison): const_d05 90.61 % at 30 dB, worst 25.13 dB; const_d10 75.40 % at 30 dB, worst 24.22 dB; const_d15 92.23 % at 25 dB, worst 22.71 dB.

## Timer and order

Clock read cost (measured by the tool; five reads per frame): clock_read_ns_mean=19.823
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
