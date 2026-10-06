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
| Per candidate | 1830.7 us | 1390.3 us | **-24.0%** |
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
