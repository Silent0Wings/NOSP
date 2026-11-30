# 178_path_swap_recheck -- stage 1 decision (quick run)

**Rule (owner, 2026-11-24):** Stage 1 decision rule (owner, 2026-11-24, option 1): CLOSE for good if the free-swap gain (lambda 0, the upper limit) is under 2 % on every dragon_res1 cell. OPEN stage 2 (PASS) only if, at the measured swap cost, some dragon_res1 cell gains at least 5 % over both the whole-path tree and the best single tree, with the low end of its 95 % range at least 2 %, and the ms saved above the total swap ms. Anything between is at rest and goes back to the owner (FAIL, with the reason). Gain = pooled cost of the oracle schedule against the baseline on the perturbed held-out runs; the bunny is a control only.

**Decision: AT_REST** -- 'ms per cost unit' is not one number on dragon_res4 (fit error 13.5 %), so gains in cost units do not stand for ms; traced-ms upper limit on the great circle: 5.42 % (the rule alone would say CLOSE); the owner decides

Mesh: `dragon_res4`. One ms of ray work = 78806 cost units (fit error 13.5 %, repeats differ by 1.2 %). Upper limit in traced ms on the great circle: 5.42 %.

Gains are in % of the baseline's pooled cost on the held-out runs. "priced" = swaps charged at the measured warm load. "not run" = the free-swap gain is under the close line, so a priced gain can only be smaller.

| cell | free vs whole-path % | free vs best single % | priced vs whole-path % | priced vs best single % | low end of 95 % range | ms saved per path | swap ms per path (warm) | (cold) | (warm + GPU upload) | swaps per path | warm load ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dragon_res4_great_circle_n16_a0.75 | -16.90 | 11.12 | -22.32 | 6.99 | -23.52 | -4.79 | 0.97 | 0.87 | 1.31 | 1.75 | 0.56 |

Limits: at most 5 trees per bucket (the tool's limit); the oracle is an upper limit on its own segment grid, so a close is safe and an open is not yet a win; ray work is timed on one thread with the counted traversal.

## Cost breakdown: where the ms go (quick run: wiring level, small mesh)

Reported only; no part of the rule. Per path = the mean over the held-out runs. Ray ms are the oracle's cost units converted at the mesh's one rate (fit error: bunny 14.4 %, dragon_res4 13.5 %), not traced. Swap ms are the measured median per tree times the schedule's swaps. Schedule: the oracle at the measured swap cost (priced) where it was run, else at free swaps. Shares are of ray work + tree load (warm) + GPU upload, the path with every swap paid on the frame. The last two columns are the upper limit: the cheaper of the two baselines against the oracle with free swaps.

| cell | segments | frames | schedule | ray ms per path: whole-path tree | best single tree | oracle schedule | ray ms per segment | ray ms per frame | swaps per path | tree load ms per path (warm) | (cold) | GPU upload ms per path | ms per swap (warm + upload) | swap ms per segment | share: ray traversal % | tree load % | GPU upload % | most a free, perfectly predicted swap saves: ms per path | % of the baseline |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dragon_res4_great_circle_n16_a0.75 | 16 | 675 | priced | 25.81 | 33.94 | 30.59 | 1.912 | 0.0453 | 1.75 | 0.97 | 0.87 | 0.33 | 0.748 | 0.082 | 95.9 | 3.1 | 1.0 | -4.36 | -16.9 |

The largest cost is ray traversal: 95.9 % of a path's ms (swapping, with the load and the GPU upload paid on the frame, is at most 4.1 %, 1.31 ms per path, on dragon_res4_great_circle_n16_a0.75); a free, perfectly predicted swap could save nothing: even at no swap cost the best schedule traces 4.36 ms more per path (16.9 %) than the whole-path tree, on dragon_res4_great_circle_n16_a0.75, the best cell.

Traced ms of the whole-path tree on the nominal path (`ray_work.csv`, one thread, the counted traversal): a direct timing, no conversion. The split between box tests and triangle tests is an estimate from a two-term fit over every tree and segment (ms = a x box tests + b x triangle tests); "not recorded" = the measurement was made before the tool wrote the two counts.

| measured cell | traced ms per path | per segment | per frame | slowest segment (ms, % of the path) | best tree of every segment, ms per path | box tests per path | triangle tests per path | box tests: % of the cost units | est. % of the ms | est. ns per box test | per triangle test | two-term fit error % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny_great_circle_n16_a0.75 | 16.57 | 1.036 | 0.0230 | segment 5: 1.223, 7.4 % | 15.85 | not recorded | not recorded | not recorded | not recorded | not recorded | not recorded | not recorded |
| dragon_res4_great_circle_n16_a0.75 | 15.84 | 0.990 | 0.0220 | segment 5: 1.106, 7.0 % | 14.98 | not recorded | not recorded | not recorded | not recorded | not recorded | not recorded | not recorded |

### Projection (not a measurement): the next tree prepared in the background

What the priced gain would be if the load ran on a background thread ahead of time, so only the activation (a pointer swap, a GPU buffer bind) is paid on the frame. Computed from the measured parts above; nothing here was run. Gains in % of the baseline's pooled cost (whole-path tree / best single tree). "Load on the frame" is the measured case. "Upload on the frame" re-prices the schedules at hand with the GPU upload alone and takes the better one (a low estimate: an oracle solved at that price could only do as well or better). "Activation free" is the oracle with free swaps: the upper limit of every case. Not counted: a wrong prediction, a load that is not ready in time, the background thread's own CPU time (the load ms are moved, not removed), the memory of a second tree. The activation itself was not timed and is taken as 0 ms.

| cell | measured: load on the frame, gain % (whole-path / best single) | on-frame swap ms per path | load + GPU upload on the frame, gain % | on-frame ms | PROJECTED: load in the background, upload on the frame, gain % | on-frame ms | PROJECTED: all prepared, activation free, gain % | load ms per path moved to the background |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dragon_res4_great_circle_n16_a0.75 | -22.32 / 6.99 | 0.97 | -23.62 / 6.01 | 1.31 | -19.84 / 8.88 | 0.33 | -16.90 / 11.12 | 2.48 |

Best cell for a background load: dragon_res4_great_circle_n16_a0.75. Against the whole-path tree the projected gain is -16.90 % at most (measured with the load on the frame: -22.32 %), so a perfect background load is worth at most 5.42 points there.

### Fairness check: the whole-path tree as one more candidate

Reported only; no part of the rule. Every tree is built by the same builder with the same settings; the schedulable trees see the rays of their own segments, the whole-path tree the rays of the whole path. The tool's oracle picks among the schedulable trees only (the whole-path tree is the baseline, never scheduled), so its schedule can cost more than the whole-path tree. Here the cheapest tree of every segment is taken with free swaps, first among the schedulable trees, then with the whole-path tree allowed too: an upper limit in both cases, and the second can never be under 0. Gains in % of the whole-path tree's pooled cost. Same path = the nominal path the trees were built on.

| cell | held-out runs: schedulable trees only, gain % | with the whole-path tree, gain % | segments where the whole-path tree is the cheapest % | same path: schedulable trees only, gain % | with the whole-path tree, gain % | segments where the whole-path tree is the cheapest % |
|---|---:|---:|---:|---:|---:|---:|
| dragon_res4_great_circle_n16_a0.75 | -16.90 | 0.00 | 100.0 | 6.30 | 6.30 | 0.0 |

**Quick run: wiring only. Nothing here is a result.**
