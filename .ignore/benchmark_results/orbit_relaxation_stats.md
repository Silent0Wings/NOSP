# Orbit Repulsion Relaxation — Sampling Statistics

**Entry:** `orbit-repulsion-relaxation` (`.ignore/todo/todo.md`) · **Plan:** `.ignore/implementation/plan_orbit_repulsion_relaxation.md`
**Date:** 2026-10-06 · **Code:** `src/camera/OrbitRig.cpp` (`RelaxAngles`, `ComputeSamplingStats`)

## Method
Fibonacci (golden-angle) seed, then `relaxSteps` annealed steps of a truncated Coulomb kernel `w(d) = 1/d² − 1/rc²` (`rc = 3·s`, `s = sqrt(4π/N)`). Points move along the tangential force, normalized by the step's largest force, with step length `0.5·s·(1 − k/K)`, then are re-projected onto the sphere and the elevation band. Neighbours come from a uniform 3D grid, which makes each step roughly O(N·k). The relaxation runs in double precision, with Jacobi updates and a fixed iteration order, and is deterministic.

Metrics are great-circle angles between unit view directions. "Max poses within ±0.05° latitude" is the ring-collinearity probe (a panel-② ring layout would put ~√N poses on one latitude).

## Command
Probe program compiled against `src/camera/OrbitRig.cpp` (`-O2`, MinGW-w64 GCC, UCRT64), with bounds `[-1,-0.5,-1.5]..[1,0.5,1.5]` and the full elevation band:
```
c++ -std=c++20 -O2 -Iinclude -Iexternal/raylib/src orbit_probe.cpp src/camera/OrbitRig.cpp -o orbit_probe.exe && orbit_probe.exe
```

## Results
| N | relaxSteps | min NN (deg) | mean NN (deg) | min/mean | NN CV | max poses within ±0.05° latitude | generate (ms) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 64 | 0 | 22.267 | 23.966 | 0.9291 | 0.0210 | 1 | 0.0 |
| 64 | 50 | 24.780 | 25.565 | 0.9693 | 0.0209 | 1 | 0.9 |
| 64 | 75 | 24.974 | 25.599 | 0.9756 | 0.0199 | 2 | 1.1 |
| 64 | 100 | 24.950 | 25.598 | 0.9747 | 0.0198 | 2 | 1.3 |
| 256 | 0 | 11.087 | 12.120 | 0.9148 | 0.0159 | 1 | 0.0 |
| 256 | 50 | 12.238 | 12.707 | 0.9631 | 0.0220 | 3 | 7.2 |
| 256 | 75 | 12.043 | 12.725 | 0.9464 | 0.0257 | 3 | 13.1 |
| 256 | 100 | 12.111 | 12.780 | 0.9476 | 0.0279 | 3 | 12.2 |
| 1024 | 0 | 5.538 | 6.042 | 0.9166 | 0.0104 | 1 | 0.1 |
| 1024 | 50 | 6.056 | 6.253 | 0.9684 | 0.0184 | 4 | 26.5 |
| 1024 | 75 | 6.002 | 6.293 | 0.9538 | 0.0197 | 5 | 38.8 |
| 1024 | 100 | 6.035 | 6.329 | 0.9535 | 0.0216 | 5 | 54.3 |
| 4096 | 0 | 2.768 | 3.069 | 0.9020 | 0.0160 | 3 | 0.2 |
| 4096 | 50 | 3.047 | 3.137 | 0.9713 | 0.0124 | 11 | 114.5 |
| 4096 | 75 | 2.945 | 3.171 | 0.9288 | 0.0208 | 10 | 181.5 |
| 4096 | 100 | 2.898 | 3.192 | 0.9078 | 0.0275 | 12 | 274.4 |
| 5000 | 0 | 2.506 | 2.756 | 0.9092 | 0.0140 | 5 | 0.2 |
| 5000 | 50 | 2.741 | 2.813 | 0.9743 | 0.0181 | 10 | 187.6 |
| 5000 | 75 | 2.681 | 2.829 | 0.9475 | 0.0226 | 13 | 233.4 |
| 5000 | 100 | 2.633 | 2.856 | 0.9221 | 0.0278 | 12 | 279.4 |

## Findings
- **Relaxation raises the worst-case spacing at every N:** min NN +8.4% to +11.3% at 50 steps, and min/mean rises from 0.90–0.93 to 0.96–0.97.
- **50 steps is the measured optimum** (within design_intent §2's 50–100 band). More steps slowly re-roughen the lattice at large N (N = 4096: min/mean 0.971 → 0.908 at 100 steps). The default is therefore `relaxSteps = 50`.
- **The NN coefficient of variation is not a useful quality metric here.** The raw spiral already has CV ≈ 0.01–0.02, and relaxed sets carry lattice defects that keep CV at a similar or slightly higher level. The plan's original "relax reduces NN CV" test expectation was wrong and was replaced by the min/mean criterion (recorded in the plan).
- **No ring layouts:** the worst latitude crowding is 10 poses at N = 5000 (√N ≈ 71 for a ring layout).
- **Cost:** 5,000 poses relax in ≈ 190 ms (Release); the raw spiral path (relaxSteps = 0) is unchanged (≈ 0.2 ms) and is bit-identical to the pre-relaxation generator (test `TestZeroStepsEqualsLegacySpiral`).

## Seed stability of the 50-step default (2026-10-14, `default-50-seed-stability`)

**Producer:** `tests/camera/test_orbit_rig.cpp::MeasureRelaxSeedStability`, run as `NOSP_ORBIT_SEED_SWEEP=1 build/tests/nosp_tests.exe` (Release, MinGW-w64 GCC 16.1). Same bounds `[-1,-0.5,-1.5]..[1,0.5,1.5]`, full elevation band and metrics as above; relax seeds {1337, 7, 2027}. **Instrument check:** the seed-1337 rows reproduce the 2026-10-06 table above exactly (every metric). The raw rows (`relaxSteps = 0`) are identical across seeds, as expected, because the seed only drives the relaxation. Hard check in the run: relaxed min NN ≥ raw min NN in all 27 relaxed cells (passed). The `ms` column was measured on a busier machine than the 2026-10-06 run, so compare timings only within this table.

| N | relaxSeed | relaxSteps | min NN deg | mean NN deg | min/mean | NN CV | ms |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 256 | 1337 | 0 | 11.087 | 12.120 | 0.9148 | 0.0159 | 0.1 |
| 256 | 1337 | 50 | 12.238 | 12.707 | 0.9631 | 0.0220 | 19.7 |
| 256 | 1337 | 75 | 12.043 | 12.725 | 0.9464 | 0.0257 | 30.4 |
| 256 | 1337 | 100 | 12.111 | 12.780 | 0.9476 | 0.0279 | 44.9 |
| 256 | 7 | 0 | 11.087 | 12.120 | 0.9148 | 0.0159 | 0.0 |
| 256 | 7 | 50 | 12.175 | 12.709 | 0.9580 | 0.0227 | 22.9 |
| 256 | 7 | 75 | 12.024 | 12.725 | 0.9449 | 0.0258 | 30.4 |
| 256 | 7 | 100 | 12.105 | 12.783 | 0.9470 | 0.0273 | 41.0 |
| 256 | 2027 | 0 | 11.087 | 12.120 | 0.9148 | 0.0159 | 0.1 |
| 256 | 2027 | 50 | 12.244 | 12.707 | 0.9635 | 0.0215 | 19.5 |
| 256 | 2027 | 75 | 12.049 | 12.726 | 0.9468 | 0.0256 | 31.4 |
| 256 | 2027 | 100 | 12.114 | 12.776 | 0.9481 | 0.0281 | 39.4 |
| 1024 | 1337 | 0 | 5.538 | 6.042 | 0.9166 | 0.0104 | 0.2 |
| 1024 | 1337 | 50 | 6.056 | 6.253 | 0.9684 | 0.0184 | 87.3 |
| 1024 | 1337 | 75 | 6.002 | 6.293 | 0.9538 | 0.0197 | 126.0 |
| 1024 | 1337 | 100 | 6.035 | 6.329 | 0.9535 | 0.0216 | 173.0 |
| 1024 | 7 | 0 | 5.538 | 6.042 | 0.9166 | 0.0104 | 0.1 |
| 1024 | 7 | 50 | 6.035 | 6.257 | 0.9645 | 0.0188 | 83.8 |
| 1024 | 7 | 75 | 5.985 | 6.301 | 0.9498 | 0.0203 | 133.0 |
| 1024 | 7 | 100 | 6.030 | 6.347 | 0.9501 | 0.0226 | 169.5 |
| 1024 | 2027 | 0 | 5.538 | 6.042 | 0.9166 | 0.0104 | 0.1 |
| 1024 | 2027 | 50 | 6.060 | 6.263 | 0.9676 | 0.0182 | 84.4 |
| 1024 | 2027 | 75 | 6.023 | 6.278 | 0.9595 | 0.0186 | 130.4 |
| 1024 | 2027 | 100 | 6.025 | 6.367 | 0.9463 | 0.0235 | 170.9 |
| 4096 | 1337 | 0 | 2.768 | 3.069 | 0.9020 | 0.0160 | 0.6 |
| 4096 | 1337 | 50 | 3.047 | 3.137 | 0.9713 | 0.0124 | 359.6 |
| 4096 | 1337 | 75 | 2.945 | 3.171 | 0.9288 | 0.0208 | 571.9 |
| 4096 | 1337 | 100 | 2.898 | 3.192 | 0.9078 | 0.0275 | 731.8 |
| 4096 | 7 | 0 | 2.768 | 3.069 | 0.9020 | 0.0160 | 0.5 |
| 4096 | 7 | 50 | 3.046 | 3.140 | 0.9699 | 0.0126 | 361.5 |
| 4096 | 7 | 75 | 2.958 | 3.169 | 0.9336 | 0.0201 | 546.1 |
| 4096 | 7 | 100 | 2.892 | 3.187 | 0.9076 | 0.0266 | 744.0 |
| 4096 | 2027 | 0 | 2.768 | 3.069 | 0.9020 | 0.0160 | 0.5 |
| 4096 | 2027 | 50 | 3.028 | 3.140 | 0.9644 | 0.0126 | 349.1 |
| 4096 | 2027 | 75 | 2.929 | 3.170 | 0.9241 | 0.0206 | 550.7 |
| 4096 | 2027 | 100 | 2.894 | 3.184 | 0.9088 | 0.0254 | 773.0 |

**Result at this scope (3 seeds × N ∈ {256, 1024, 4096}, one bounding box, full elevation band):** among {50, 75, 100} steps, **50 gives the largest min NN in 9/9 (seed, N) cells** and the best min/mean ratio in 9/9, at roughly half to two-thirds of the 100-step time. The default 50 is therefore justified across seeds, not only for seed 1337. Not varied: bounding-box shape, elevation clamps, N outside {256, 1024, 4096}.

> **Measurement-conditions caveat (2026-10-14):** every absolute timing measured on 2026-10-14 in this session (perf budgets, `nosp_benchmark` figures, the jitter-study runtimes, load runs) was taken **on battery power (8 % and discharging at the time it was noticed), with ~3× throttling** relative to the 2026-10-06/08 measurements. Ratios inside one run (cache hit vs miss, phase shares, seed-0 vs averaged regret) are unaffected; absolute ms / µs / views-per-second are battery-throttled figures. Re-measure on AC power before quoting absolutes. Tracked as `perf-remeasure-on-ac-power`.
