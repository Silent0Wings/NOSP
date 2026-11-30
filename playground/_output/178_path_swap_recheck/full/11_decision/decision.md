# 178_path_swap_recheck -- stage 1 decision (full run)

**Rule (owner, 2026-11-24):** Stage 1 decision rule (owner, 2026-11-24, option 1): CLOSE for good if the free-swap gain (lambda 0, the upper limit) is under 2 % on every dragon_res1 cell. OPEN stage 2 (PASS) only if, at the measured swap cost, some dragon_res1 cell gains at least 5 % over both the whole-path tree and the best single tree, with the low end of its 95 % range at least 2 %, and the ms saved above the total swap ms. Anything between is at rest and goes back to the owner (FAIL, with the reason). Gain = pooled cost of the oracle schedule against the baseline on the perturbed held-out runs; the bunny is a control only.

**Decision: AT_REST** -- 'ms per cost unit' is not one number on dragon_res1 (fit error 18.9 %), so gains in cost units do not stand for ms; traced-ms upper limit on the great circle: 5.67 % (the rule alone would say CLOSE); the owner decides

Mesh: `dragon_res1`. One ms of ray work = 66933 cost units (fit error 18.9 %, repeats differ by 4.7 %). Upper limit in traced ms on the great circle: 5.67 %.

Fit check (reported, not part of the rule): one number through zero, error 18.9 %; with a constant per frame added, error 6.18 % (the constant is -16.82 % of the ms; a negative constant means expensive segments cost more ms per cost unit, not a fixed cost per ray). The whole-path tree runs -15.85 % ms per cost unit against the schedulable trees. Same free-swap schedule on the great circle: 4.64 % gain in cost units, 5.67 % in traced ms; the converted ms saved are 0.97 x the traced ms saved (1.00 = cost units stand for ms).

Gains are in % of the baseline's pooled cost on the held-out runs. "priced" = swaps charged at the measured warm load. "not run" = the free-swap gain is under the close line, so a priced gain can only be smaller.

| cell | free vs whole-path % | free vs best single % | priced vs whole-path % | priced vs best single % | low end of 95 % range | ms saved per path | swap ms per path (warm) | (cold) | (warm + GPU upload) | swaps per path | warm load ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dragon_res1_great_circle_n64_a0.75 | -13.38 | 15.51 | not run | not run | not run | not run | not run | not run | not run | 6.62 | 30.04 |
| dragon_res1_revisit_n64_a0.75 | -23.52 | 3.25 | not run | not run | not run | not run | not run | not run | not run | 9.00 | 24.66 |
| dragon_res1_helix_n64_a0.75 | -5.85 | 17.16 | not run | not run | not run | not run | not run | not run | not run | 12.00 | 46.08 |
| dragon_res1_skim_n64_a0.75 | -5.52 | 8.55 | not run | not run | not run | not run | not run | not run | not run | 3.31 | 18.38 |
| dragon_res1_two_sides_n64_a0.75 | -11.07 | 19.06 | not run | not run | not run | not run | not run | not run | not run | 10.62 | 32.14 |
| dragon_res1_great_circle_n128_a0.75 | -12.35 | 15.55 | not run | not run | not run | not run | not run | not run | not run | 11.75 | 30.74 |

Limits: at most 5 trees per bucket (the tool's limit); the oracle is an upper limit on its own segment grid, so a close is safe and an open is not yet a win; ray work is timed on one thread with the counted traversal.

## Cost breakdown: where the ms go

Reported only; no part of the rule. Per path = the mean over the held-out runs. Ray ms are the oracle's cost units converted at the mesh's one rate (fit error: bunny 11.0 %, dragon_res1 18.9 %), not traced. Swap ms are the measured median per tree times the schedule's swaps. Schedule: the oracle at the measured swap cost (priced) where it was run, else at free swaps. Shares are of ray work + tree load (warm) + GPU upload, the path with every swap paid on the frame. The last two columns are the upper limit: the cheaper of the two baselines against the oracle with free swaps.

| cell | segments | frames | schedule | ray ms per path: whole-path tree | best single tree | oracle schedule | ray ms per segment | ray ms per frame | swaps per path | tree load ms per path (warm) | (cold) | GPU upload ms per path | ms per swap (warm + upload) | swap ms per segment | share: ray traversal % | tree load % | GPU upload % | most a free, perfectly predicted swap saves: ms per path | % of the baseline |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dragon_res1_great_circle_n64_a0.75 | 64 | 664 | free | 546.23 | 733.01 | 619.31 | 9.677 | 0.9334 | 6.62 | 201.55 | 117.65 | 9.29 | 31.824 | 3.294 | 74.6 | 24.3 | 1.1 | -73.08 | -13.4 |
| dragon_res1_revisit_n64_a0.75 | 64 | 1327 | free | 1198.84 | 1530.59 | 1480.83 | 23.138 | 1.1163 | 9.00 | 220.78 | 128.58 | 10.15 | 25.659 | 3.608 | 86.5 | 12.9 | 0.6 | -281.99 | -23.5 |
| dragon_res1_helix_n64_a0.75 | 64 | 664 | free | 480.71 | 614.23 | 508.84 | 7.951 | 0.7669 | 12.00 | 545.29 | 315.85 | 20.99 | 47.190 | 8.848 | 47.3 | 50.7 | 2.0 | -28.12 | -5.8 |
| dragon_res1_skim_n64_a0.75 | 64 | 664 | free | 181.70 | 209.67 | 191.74 | 2.996 | 0.2890 | 3.31 | 85.35 | 50.02 | 3.91 | 26.946 | 1.395 | 68.2 | 30.4 | 1.4 | -10.04 | -5.5 |
| dragon_res1_two_sides_n64_a0.75 | 64 | 664 | free | 459.88 | 631.06 | 510.79 | 7.981 | 0.7698 | 10.62 | 338.70 | 196.95 | 15.95 | 33.378 | 5.541 | 59.0 | 39.1 | 1.8 | -50.91 | -11.1 |
| dragon_res1_great_circle_n128_a0.75 | 128 | 664 | free | 546.23 | 726.67 | 613.67 | 4.794 | 0.9249 | 11.75 | 368.52 | 213.98 | 17.85 | 32.882 | 3.019 | 61.4 | 36.9 | 1.8 | -67.44 | -12.3 |

The largest cost is swapping on dragon_res1_helix_n64_a0.75: 52.7 % of the path's ms (566.28 ms per path) against 47.3 % for ray traversal; a free, perfectly predicted swap could save nothing: even at no swap cost the best schedule traces 10.04 ms more per path (5.5 %) than the whole-path tree, on dragon_res1_skim_n64_a0.75, the best cell.

Traced ms of the whole-path tree on the nominal path (`ray_work.csv`, one thread, the counted traversal): a direct timing, no conversion. The split between box tests and triangle tests is an estimate from a two-term fit over every tree and segment (ms = a x box tests + b x triangle tests); "not recorded" = the measurement was made before the tool wrote the two counts.

| measured cell | traced ms per path | per segment | per frame | slowest segment (ms, % of the path) | best tree of every segment, ms per path | box tests per path | triangle tests per path | box tests: % of the cost units | est. % of the ms | est. ns per box test | per triangle test | two-term fit error % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny_great_circle_n64_a0.75 | 273.68 | 4.276 | 0.3801 | segment 21: 5.213, 1.9 % | 270.69 | 23,000,012 | 3,173,440 | 85.8 | 80.0 | 9.6 | 17.3 | 0.8 |
| dragon_res1_great_circle_n64_a0.75 | 387.52 | 6.055 | 0.5382 | segment 21: 7.725, 2.0 % | 365.53 | 28,095,204 | 2,289,988 | 91.1 | 87.3 | 12.1 | 21.6 | 1.8 |

### Projection (not a measurement): the next tree prepared in the background

What the priced gain would be if the load ran on a background thread ahead of time, so only the activation (a pointer swap, a GPU buffer bind) is paid on the frame. Computed from the measured parts above; nothing here was run. Gains in % of the baseline's pooled cost (whole-path tree / best single tree). "Load on the frame" is the measured case. "Upload on the frame" re-prices the schedules at hand with the GPU upload alone and takes the better one (a low estimate: an oracle solved at that price could only do as well or better). "Activation free" is the oracle with free swaps: the upper limit of every case. Not counted: a wrong prediction, a load that is not ready in time, the background thread's own CPU time (the load ms are moved, not removed), the memory of a second tree. The activation itself was not timed and is taken as 0 ms.

| cell | measured: load on the frame, gain % (whole-path / best single) | on-frame swap ms per path | load + GPU upload on the frame, gain % | on-frame ms | PROJECTED: load in the background, upload on the frame, gain % | on-frame ms | PROJECTED: all prepared, activation free, gain % | load ms per path moved to the background |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dragon_res1_great_circle_n64_a0.75 | not run / not run | not run | not run / not run | not run | -15.08 / 14.24 | 9.29 | -13.38 / 15.51 | 201.55 |
| dragon_res1_revisit_n64_a0.75 | not run / not run | not run | not run / not run | not run | -24.37 / 2.59 | 10.15 | -23.52 / 3.25 | 220.78 |
| dragon_res1_helix_n64_a0.75 | not run / not run | not run | not run / not run | not run | -10.22 / 13.74 | 20.99 | -5.85 / 17.16 | 545.29 |
| dragon_res1_skim_n64_a0.75 | not run / not run | not run | not run / not run | not run | -7.68 / 6.69 | 3.91 | -5.52 / 8.55 | 85.35 |
| dragon_res1_two_sides_n64_a0.75 | not run / not run | not run | not run / not run | not run | -14.54 / 16.53 | 15.95 | -11.07 / 19.06 | 338.70 |
| dragon_res1_great_circle_n128_a0.75 | not run / not run | not run | not run / not run | not run | -15.61 / 13.09 | 17.85 | -12.35 / 15.55 | 368.52 |

Best cell for a background load: dragon_res1_skim_n64_a0.75: at most -5.52 % against the whole-path tree (the priced case was not run there: the free-swap gain is under the close line).

### Fairness check: the whole-path tree as one more candidate

Reported only; no part of the rule. Every tree is built by the same builder with the same settings; the schedulable trees see the rays of their own segments, the whole-path tree the rays of the whole path. The tool's oracle picks among the schedulable trees only (the whole-path tree is the baseline, never scheduled), so its schedule can cost more than the whole-path tree. Here the cheapest tree of every segment is taken with free swaps, first among the schedulable trees, then with the whole-path tree allowed too: an upper limit in both cases, and the second can never be under 0. Gains in % of the whole-path tree's pooled cost. Same path = the nominal path the trees were built on.

| cell | held-out runs: schedulable trees only, gain % | with the whole-path tree, gain % | segments where the whole-path tree is the cheapest % | same path: schedulable trees only, gain % | with the whole-path tree, gain % | segments where the whole-path tree is the cheapest % |
|---|---:|---:|---:|---:|---:|---:|
| dragon_res1_great_circle_n64_a0.75 | -13.08 | 0.00 | 100.0 | 4.64 | 4.64 | 0.0 |
| dragon_res1_revisit_n64_a0.75 | -23.42 | 0.00 | 100.0 | 5.37 | 5.37 | 0.0 |
| dragon_res1_helix_n64_a0.75 | -4.73 | 0.03 | 95.4 | 4.09 | 4.09 | 0.0 |
| dragon_res1_skim_n64_a0.75 | -5.49 | 0.37 | 73.9 | 1.88 | 1.88 | 3.1 |
| dragon_res1_two_sides_n64_a0.75 | -10.89 | 0.00 | 100.0 | 4.20 | 4.20 | 0.0 |
| dragon_res1_great_circle_n128_a0.75 | -12.20 | 0.00 | 100.0 | 4.51 | 4.51 | 0.0 |
