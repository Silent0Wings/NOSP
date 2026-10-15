# Benchmark: View-Aligned Depth Sweep Latency

> Criterion (plan `plan_view_aligned_depth_slicing.md` §1.2): evaluating a
> 20-candidate depth sweep along the view ray on the Stanford Bunny must
> execute in **< 50 microseconds**.

**Verdict: NOT MET — 317x over budget (measured 15.8 ms warm, best case).**

---

## Measurement conditions

| Parameter | Value |
| --- | --- |
| Mesh | synthetic bunny stand-in, 1500 triangles, fixed seed 1337 |
| Ray grid | 64 x 64 = 4096 rays (the evaluator default) |
| Candidates | 19 (t = 0.05, 0.10, ... 0.95) |
| Compiler | g++ 16.1.0 (MSYS2 UCRT64), `-O2 -std=gnu++20`, Release build |
| Method | best-of-8 wall-clock, warm-up run discarded |

The Stanford Bunny is now loadable (`external/3d/bunny.obj.txt`, 4968 triangles),
but this criterion is measured on the 1500-triangle fixture the plan itself names
as bunny-scale for the evaluator suite, so the figure is comparable to the
historical 64-triangle and 1500-triangle measurements.

## Result

| Regime | Measured | vs 50 us budget |
| --- | --- | --- |
| Cold (fresh `BuildArena` per sweep) | 15271 us | 305x over |
| Warm (arena reused across candidates) | 15837 us | 317x over |

Per-candidate breakdown (averaged over 190 candidates, same fixture):

| Phase | us per candidate | Share |
| --- | --- | --- |
| `std::iota` + `MeshSplitter::ClassifyTriangles` | 16.5 | 1% |
| `SplitConstrainedBuilder::BuildWithSplit` (full binned-SAH rebuild) | 718.4 | 52% |
| `ViewpointMetricProfiler::ProfileViewpoint` (4096-ray trace) | 655.4 | 47% |
| **Total** | **1390.3** | |

## Why the budget is unreachable by optimisation

The sweep is defined as "score each candidate plane by building the tree that
plane forces, then tracing the ray set against it". That definition makes the
cost structurally **19 x (one BVH build + one full ray trace)**:

- The **BVH rebuild** is irreducible per candidate: `BuildWithSplit` forces the
  candidate plane at the root, which changes the root partition and therefore
  every descendant node's primitive range. Trees for different candidates are
  genuinely different trees, so no tree can be reused across candidates.
- The **ray trace** is likewise per-candidate: it is the quantity being measured,
  and the trees differ.

At 4096 rays over a 1500-triangle mesh, one build is ~718 us and one trace is
~655 us, so the floor is ~19 x 1373 us = **26 ms of real work**. Reaching 50 us
would require the whole 19-candidate sweep to cost less than a *single* candidate's
build does today — a factor of ~500.

Only a redesign that scores candidates **without constructing a tree** (for
example, estimating traversal cost analytically from the partition statistics)
could approach 50 us. That changes what the sweep computes and would invalidate
the existing ground-truth labels, so it is out of scope for this item.

## Optimisation landed

One real, correctness-preserving win was made: `SplitConstrainedBuilder`'s
per-primitive record derivation (a 3-way centroid division plus a 9-`isfinite`
vertex fold per primitive) is a pure function of the triangle span and NOT of the
candidate plane, yet `PrepareArena` recomputed it for every one of the 19
candidates. Caching it — keyed on data pointer, count, and a strided content
fingerprint that detects in-place mutation — cut per-candidate cost from
1830.7 us to 1390.3 us:

| | Before | After | Change |
| --- | --- | --- | --- |
| Per candidate (single sample, synthetic 1,500 tris; superseded below) | 1830.7 us | 1390.3 us | **-24.0%** |
| Full 19-candidate sweep | 34783 us | 26416 us | **-24.1%** |

All 38 CTest suites remain green after this change, including the oracle-parity,
conservation and determinism invariants that would catch a stale cache hit.

## Regression gate

`tests/spatial/test_optimal_slice_evaluator.cpp` (`test_view_depth_sweep_budget`)
enforces a **2.0 ms** bound on a 64-triangle fixture, tightened from the previous
5.0 ms. This is deliberately not the 50 us plan figure: the gate exists to catch
the sweep becoming accidentally quadratic or allocating per candidate, and the
fixture measures 0.49 ms, so the bound is ~4x headroom while still failing loudly
on a genuine slowdown. The plan's 50 us goal is recorded here as NOT MET rather
than asserted falsely in the suite.

## Reproduce

The measurement harness is in `build/agent_latency/` (build artifacts, not
tracked source):

```
g++ -O2 -std=gnu++20 -Iinclude -Iexternal -Iexternal/raylib/src \
    build/agent_latency/bench_verdict.cpp \
    src/spatial/OptimalSliceEvaluator.cpp src/spatial/MeshSplitter.cpp \
    src/spatial/SplitConstrainedBuilder.cpp src/spatial/TraversalKernel.cpp \
    src/spatial/ViewAlignedSplitter.cpp src/camera/ViewpointMetricProfiler.cpp \
    -o bench_verdict.exe build/external/raylib/raylib/libraylib.a \
    -lwinmm -lopengl32 -lgdi32
./bench_verdict.exe
```

## Record cache, re-measured (2026-10-14, `depth-sweep-cache-perf-recheck`)

**Instrument:** `nosp_benchmark` cases `BM_DepthSweep19_Bunny` and `BM_PrimRecCompare` (`src/benchmark/BenchmarkMain.cpp`), run as
`build/bin/nosp_benchmark.exe --benchmark_filter="DepthSweep19|PrimRecCompare" --benchmark_repetitions=12 --benchmark_report_aggregates_only=true --benchmark_min_time=0.5s`.
Release (`-O3 -DNDEBUG -std=gnu++20`, g++ 16.1.0 MSYS2 UCRT64), 14 × 2688 MHz. The sweep is 19 view-depth candidates on the **real bunny** (4,968 triangles), first pose of the 48-pose Fixed orbit, 64×64 rays, each candidate scored by `OptimalSliceEvaluator::ScoreFixedPlane` (classify + validate + `BuildWithSplit` + trace).

**Variants.** Arg 0: the same span every candidate, so the prim-record cache hits. Arg 1: the span alternates with a reversed-order copy of the **same** triangles, so the work is identical but every lookup misses (the key is the byte content and `memcmp` stops at the first triangle). The old fingerprint scheme no longer exists as code; it appears only through its historical single samples below.

| Variant (N = 12) | median | min | max | CV |
|---|---|---|---|---|
| cache-eligible (hits) | **121 ms** | 118 ms | 125 ms | 1.69 % |
| cache-ineligible (misses, same work) | **125 ms** | 122 ms | 126 ms | 0.96 % |

| Hit-path compare (N = 12) | median | min | max |
|---|---|---|---|
| `memcmp`, 4,968 triangles (bunny span, 179 KB) | **17.5 µs** | 17.1 µs | 17.8 µs |
| `memcmp`, 70,000 triangles (**synthetic** span; bounds the cost, not a mesh result) | 293 µs | 287 µs | 297 µs |

**Verdict: the −24 % claim is CORRECTED.** On the bunny, at the current code, the record cache saves about **3 %** of the sweep (4 ms of 125 ms). The medians are separated, but the ranges touch (118-125 vs 122-126 ms). The exact-compare hit path costs **17.5 µs per build, ≈0.27 % of a 6.4 ms candidate**: measurable, small, and not "free". Why it differs from 2026-10-07: the old figures were single samples on the 1,500-triangle synthetic fixture with ~2× run-to-run spread, and the record derivation has since been hoisted and simplified, so a miss itself is cheaper now. Not varied: other poses, the synthetic fixture (the old harness is gone), thread count.

The original table above (1830.7 → 1390.3 µs, −24.0 % / −24.1 %) is kept as history: **single samples, synthetic 1,500-triangle fixture, no N, no spread.**

## Real-bunny throughput (re-scope, 2026-10-14, `depth-sweep-latency-budget`)

The goal is now **offline throughput, no threshold** (plan §1.2 reworded). **Instrument:** `nosp_benchmark` `BM_DepthSweepThroughput_Bunny48`, run as `--benchmark_filter=DepthSweepThroughput --benchmark_repetitions=10 --benchmark_report_aggregates_only=true`. Each repetition sweeps all 48 Fixed-orbit poses × 19 view-depth candidates, makes exactly `ScorePlaneOnRays`' calls and times each phase separately. Real bunny, 4,968 triangles, 64×64 rays, single thread, Release g++ 16.1 `-O3`.

| Metric (N = 10) | median | min | max | CV |
|---|---|---|---|---|
| 48-view pass | 5,911 ms | 5,872 ms | 5,997 ms | 0.74 % |
| **views / s** (depth family only) | **8.13** | 8.04 | 8.18 | 0.62 % |
| build per candidate | 4,926 µs (76 %) | 4,901 | 4,999 | 0.75 % |
| trace per candidate (4,096 rays) | 1,392 µs (22 %) | 1,379 | 1,413 | 0.81 % |
| classify + validate per candidate | 130 µs (2 %) | 126 | 133 | 1.62 % |
| ray generation per view | 0.41 ms | 0.38 | 0.47 | 6.1 % |

19 candidates per view, 0 rejected. Compared with the synthetic breakdown at the top of this file, the build share rose from 52 % to 76 % on the real mesh. The figures above that section (15.8 ms warm, 1,500 triangles) are the **synthetic history**; the original 50 µs criterion is superseded, not met.

**Scaling-guard observation (2026-10-14):** `TestViewDepthSweepBudget` (64-triangle fixture, bound 2.0 ms) printed 1.28 ms in one run today, against 0.37-0.48 ms recorded on 2026-10-08. That is 1.6× headroom, not 4-5×. It is single-sample and not investigated; tracked as `scaling-guard-headroom-drift`.

> **Measurement-conditions caveat (2026-10-14):** every absolute timing measured on 2026-10-14 in this session (perf budgets, `nosp_benchmark` figures, the jitter-study runtimes, load runs) was taken **on battery power (8 % and discharging at the time it was noticed), with ~3× throttling** relative to the 2026-10-06/08 measurements. Ratios inside one run (cache hit vs miss, phase shares, seed-0 vs averaged regret) are unaffected; absolute ms / µs / views-per-second are battery-throttled figures. Re-measure on AC power before quoting absolutes. Tracked as `perf-remeasure-on-ac-power`.

## AC-power re-measurement (2026-10-15, `perf-remeasure-on-ac-power`): these supersede every absolute timing above

Conditions: AC power (Win32_Battery status 2, 70-72 % charging), Balanced plan; same binaries and commands as above, `--benchmark_repetitions=10`.

| Case (N = 10) | median | min | max | CV |
|---|---|---|---|---|
| `BM_DepthSweep19_Bunny/0` (cache hits) | **41.7 ms** | 41.2 | 43.4 | 1.6 % |
| `BM_DepthSweep19_Bunny/1` (forced misses, same work) | **43.5 ms** | 42.0 | 44.2 | 1.5 % |
| `BM_DepthSweepThroughput_Bunny48`: views / s | **22.9** | 22.5 | 23.4 | 1.2 % |
| ↳ build per candidate | 1,732 µs (76 %) | 1,703 | 1,784 | 1.3 % |
| ↳ trace per candidate (4,096 rays) | 500 µs (22 %) | 491 | 510 | 1.4 % |
| ↳ classify + validate per candidate | 47 µs (2 %) | 46 | 49 | 1.9 % |
| `BM_PrimRecCompare/4968` (bunny span) | **5.7 µs** | 5.5 | 5.8 | 1.9 % |
| `BM_PrimRecCompare/70000` (synthetic span) | 115 µs | 102 | 124 | 6.0 % |
| `BM_ForcedSplitSweep153_Bunny` | 257 ms | n/a | n/a | 1.8 % |

**Restated verdicts on AC:** record cache ≈ **4 %** (43.5 → 41.7 ms; the battery run's ratio was ≈3 %, same conclusion: not 24 %); hit-path memcmp **5.7 µs ≈ 0.25 %** of a 2.28 ms candidate; offline throughput **22.9 views/s** single-threaded (depth family only). **Caveat refinement:** `BM_ForcedSplitSweep153_Bunny` read 246 ms in the earlier run and 257 ms here, so that earlier run was NOT throttled. When throttling began on 2026-10-14 is unknown, so treat every earlier absolute as unverified, not as uniformly 3× off.
