# 178_path_swap_recheck -- stage 1 decision (quick run)

**Rule (owner, 2026-11-24):** Stage 1 decision rule (owner, 2026-11-24, option 1): CLOSE for good if the free-swap gain (lambda 0, the upper limit) is under 2 % on every dragon_res1 cell. OPEN stage 2 (PASS) only if, at the measured swap cost, some dragon_res1 cell gains at least 5 % over both the whole-path tree and the best single tree, with the low end of its 95 % range at least 2 %, and the ms saved above the total swap ms. Anything between is at rest and goes back to the owner (FAIL, with the reason). Gain = pooled cost of the oracle schedule against the baseline on the perturbed held-out runs; the bunny is a control only.

**Decision: AT_REST** -- 'ms per cost unit' is not one number on dragon_res4 (fit error 14.9 %), so gains in cost units do not stand for ms; traced-ms upper limit on the great circle: 5.23 % (the rule alone would say CLOSE); the owner decides

Mesh: `dragon_res4`. One ms of ray work = 104238 cost units (fit error 14.9 %, repeats differ by 1.0 %). Upper limit in traced ms on the great circle: 5.23 %.

Fit check (reported, not part of the rule): one number through zero, error 14.9 %; with a constant per frame added, error 8.07 % (the constant is -8.51 % of the ms; a negative constant means expensive segments cost more ms per cost unit, not a fixed cost per ray). The whole-path tree runs -13.36 % ms per cost unit against the schedulable trees. Same free-swap schedule on the great circle: 6.30 % gain in cost units, 5.23 % in traced ms; the converted ms saved are 1.38 x the traced ms saved (1.00 = cost units stand for ms).

Gains are in % of the baseline's pooled cost on the held-out runs. "priced" = swaps charged at the measured warm load. "not run" = the free-swap gain is under the close line, so a priced gain can only be smaller.

| cell | free vs whole-path % | free vs best single % | priced vs whole-path % | priced vs best single % | low end of 95 % range | ms saved per path | swap ms per path (warm) | (cold) | (warm + GPU upload) | swaps per path | warm load ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dragon_res4_great_circle_n16_a0.75 | -16.90 | 11.12 | -22.24 | 7.06 | -23.42 | -3.62 | 0.72 | 0.77 | 0.95 | 1.75 | 0.41 |

Limits: at most 5 trees per bucket (the tool's limit); the oracle is an upper limit on its own segment grid, so a close is safe and an open is not yet a win; ray work is timed on one thread with the counted traversal.

## Cost breakdown: where the ms go (quick run: wiring level, small mesh)

Reported only; no part of the rule. Per path = the mean over the held-out runs. Ray ms are the oracle's cost units converted at the mesh's one rate (fit error: bunny 16.7 %, dragon_res4 14.9 %), not traced. Swap ms are the measured median per tree times the schedule's swaps. Schedule: the oracle at the measured swap cost (priced) where it was run, else at free swaps. Shares are of ray work + tree load (warm) + GPU upload, the path with every swap paid on the frame. The last two columns are the upper limit: the cheaper of the two baselines against the oracle with free swaps.

| cell | segments | frames | schedule | ray ms per path: whole-path tree | best single tree | oracle schedule | ray ms per segment | ray ms per frame | swaps per path | tree load ms per path (warm) | (cold) | GPU upload ms per path | ms per swap (warm + upload) | swap ms per segment | share: ray traversal % | tree load % | GPU upload % | most a free, perfectly predicted swap saves: ms per path | % of the baseline |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dragon_res4_great_circle_n16_a0.75 | 16 | 675 | priced | 19.51 | 25.66 | 23.13 | 1.446 | 0.0343 | 1.75 | 0.72 | 0.77 | 0.23 | 0.541 | 0.059 | 96.1 | 3.0 | 0.9 | -3.30 | -16.9 |

The largest cost is ray traversal: 96.1 % of a path's ms (swapping, with the load and the GPU upload paid on the frame, is at most 3.9 %, 0.95 ms per path, on dragon_res4_great_circle_n16_a0.75); a free, perfectly predicted swap could save nothing: even at no swap cost the best schedule traces 3.30 ms more per path (16.9 %) than the whole-path tree, on dragon_res4_great_circle_n16_a0.75, the best cell.

Traced ms of the whole-path tree on the nominal path (`ray_work.csv`, one thread, the counted traversal): a direct timing, no conversion. The split between box tests and triangle tests is an estimate from a two-term fit over every tree and segment (ms = a x box tests + b x triangle tests); "not recorded" = the measurement was made before the tool wrote the two counts.

| measured cell | traced ms per path | per segment | per frame | slowest segment (ms, % of the path) | best tree of every segment, ms per path | box tests per path | triangle tests per path | box tests: % of the cost units | est. % of the ms | est. ns per box test | per triangle test | two-term fit error % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny_great_circle_n16_a0.75 | 12.32 | 0.770 | 0.0171 | segment 5: 0.911, 7.4 % | 11.81 | 1,303,794 | 179,179 | 85.8 | 79.8 | 7.3 | 13.5 | 5.1 |
| dragon_res4_great_circle_n16_a0.75 | 11.83 | 0.740 | 0.0164 | segment 5: 0.844, 7.1 % | 11.21 | 1,240,228 | 147,646 | 87.5 | 83.2 | 7.9 | 13.4 | 6.3 |

### Projection (not a measurement): the next tree prepared in the background

What the priced gain would be if the load ran on a background thread ahead of time, so only the activation (a pointer swap, a GPU buffer bind) is paid on the frame. Computed from the measured parts above; nothing here was run. Gains in % of the baseline's pooled cost (whole-path tree / best single tree). "Load on the frame" is the measured case. "Upload on the frame" re-prices the schedules at hand with the GPU upload alone and takes the better one (a low estimate: an oracle solved at that price could only do as well or better). "Activation free" is the oracle with free swaps: the upper limit of every case. Not counted: a wrong prediction, a load that is not ready in time, the background thread's own CPU time (the load ms are moved, not removed), the memory of a second tree. The activation itself was not timed and is taken as 0 ms.

| cell | measured: load on the frame, gain % (whole-path / best single) | on-frame swap ms per path | load + GPU upload on the frame, gain % | on-frame ms | PROJECTED: load in the background, upload on the frame, gain % | on-frame ms | PROJECTED: all prepared, activation free, gain % | load ms per path moved to the background |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dragon_res4_great_circle_n16_a0.75 | -22.24 / 7.06 | 0.72 | -23.40 / 6.18 | 0.95 | -19.71 / 8.98 | 0.23 | -16.90 / 11.12 | 1.84 |

Best cell for a background load: dragon_res4_great_circle_n16_a0.75. Against the whole-path tree the projected gain is -16.90 % at most (measured with the load on the frame: -22.24 %), so a perfect background load is worth at most 5.34 points there.

### Fairness check: the whole-path tree as one more candidate

Reported only; no part of the rule. Every tree is built by the same builder with the same settings; the schedulable trees see the rays of their own segments, the whole-path tree the rays of the whole path. The tool's oracle picks among the schedulable trees only (the whole-path tree is the baseline, never scheduled), so its schedule can cost more than the whole-path tree. Here the cheapest tree of every segment is taken with free swaps, first among the schedulable trees, then with the whole-path tree allowed too: an upper limit in both cases, and the second can never be under 0. Gains in % of the whole-path tree's pooled cost. Same path = the nominal path the trees were built on.

| cell | held-out runs: schedulable trees only, gain % | with the whole-path tree, gain % | segments where the whole-path tree is the cheapest % | same path: schedulable trees only, gain % | with the whole-path tree, gain % | segments where the whole-path tree is the cheapest % |
|---|---:|---:|---:|---:|---:|---:|
| dragon_res4_great_circle_n16_a0.75 | -16.90 | 0.00 | 100.0 | 6.30 | 6.30 | 0.0 |

**Quick run: wiring only. Nothing here is a result.**
