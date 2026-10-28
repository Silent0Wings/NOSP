# Benchmark: View-Aligned Depth Traversal Headroom

> Published with `NOSP_PUBLISH_EVIDENCE=1 build/tests/nosp_bunny_headroom_tests.exe` (a plain CTest run writes to <test exe dir>/../bench_out/ instead).

> Criterion (plan_view_aligned_depth_slicing.md section 4.3): view-aligned depth
> partition achieves >= 15% fewer box traversal tests on the Stanford Bunny for
> views with high depth complexity.

## Run soundness

Soundness gate PASSED: every candidate's root is a real two-sided split, every
production-config candidate passes the 5% `ValidateSplit` guard the evaluator applies
before scoring, every build is deterministic, and every family's winner agrees with a
brute-force oracle for every ray in the set (misses included).

## Mesh identity

| Property | Value |
| --- | --- |
| Path | `external/3d/bunny.obj.txt` |
| Resolved | `C:\Users\Gica\Github_Clones\NOSP-\external/3d/bunny.obj.txt` |
| Vertices | 2503 |
| Triangles | 4968 |
| Bounding radius | 0.124688 |

## Methodology

- 48 poses (16 equatorial, 16 helical, 16 polar)
- 256 rays per pose (16x16 grid)
- One builder (`SplitConstrainedBuilder::BuildWithSplit`) and one traversal
  kernel (`TraceRaySet`) for every family, so the only variable is the root plane
- Depth family, PRODUCTION config (the headline): 19 candidates uniform INSIDE the geometry band, `BuildViewDepthSweep(steps, band)`
  with `band = ComputeViewDepthBand(interval, tris)` (5% guard ratio). These are the
  planes `OptimalSliceEvaluator` scores for a dataset label.
- Depth family, HISTORICAL: all 19 candidates of `kViewDepthSweep` (t in [0.05, 0.95], uniform over the outer clamp).
  Kept only so the published -4.13% / -6.55% series stays comparable.
- Depth family, GUARDED: the historical outer candidates re-selected after refusing
  every candidate that `MeshSplitter::ValidateSplit` (5%) would refuse before scoring.
- Median baseline: `SplitPlane::AxisAligned(axis, box, 0.5f)` for each axis
- Tuned baseline: 3 axes x 19 offsets (a HARDER baseline than the criterion asks for)
- Depth complexity: mean triangle intersections per ray, brute force
- High-depth-complexity threshold: 1.35938 (top quartile, 14 poses) -- computed before any tree exists
- Composite cost: Ct*boxTests + Ci*triTests, with Ct=1, Ci=1.2
- **Winner selection: minimum composite cost Ct*boxTests + Ci*triTests**, the same rule
  `OptimalSliceEvaluator` uses for dataset labels (strict less-than, first minimum wins).
  Every reduction below is computed from the cost-selected winner of each family. The
  former box-test-minimum winner is reported only as a labeled diagnostic.

## Degenerate candidates excluded

A forced root that leaves one side empty makes `BuildWithSplit` fall back to a
single-leaf tree, whose box-test count is exactly the ray count -- the minimum
possible value, bought by removing the hierarchy entirely. Such candidates are
rejected from BOTH families:

| Family | Rejected candidates |
| --- | --- |
| View-depth | 133 |
| World-axis | 0 |

Geometry-derived band (view-depth-degenerate-split-guard): the depth
candidates are now sampled from ComputeViewDepthBand's centroid-depth
window instead of the raw AABB sweep, so single-leaf roots fall from 133 of 912 candidates (pre-fix, raw sweep on this ring) to 0 of 912.

## Production 5% guard (refusal counts of the quoted winners)

`OptimalSliceEvaluator` refuses a split whose side holds under 5% of the triangles
BEFORE scoring it. The two-sided gate above is weaker, so the refusals are counted here
for every winner the report quotes (`MeshSplitter::ValidateSplit`, default 5% ratio).

| Winner | Refused by the 5% guard | Mean worst-side share |
| --- | --- | --- |
| Outer clamp, two-sided winner (historical) | 8 / 48 | 22.8122% |
| Production config (geometry band) winner | 0 / 48 | 31.1754% |
| Tuned world-axis box winner | 0 / 48 | -- |

The outer family re-selected under the guard (its cost winner among guard-clean
candidates) is reported in the results below, side by side with the two-sided winner.

## Results -- high-depth-complexity subset (n=14)

**Production config (geometry-band uniform family) -- the headline series.**

| Reduction in | Mean | Median | Min | Max |
| --- | --- | --- | --- | --- |
| box tests vs median axis | -1.30048% | -1.15764% | -6.4984% | 5.27236% |
| box tests vs tuned axis | -4.64908% | -4.66361% | -9.61481% | -0.26824% |
| composite cost vs median axis | -1.19642% | -1.338% | -4.53586% | 4.83101% |

**Historical: uniform over the outer clamp (two-sided winner, n=14).** Not the production configuration; kept for comparability.

| Reduction in | Mean | Median |
| --- | --- | --- |
| box tests vs median axis | -1.28385% | -1.36139% |
| box tests vs tuned axis | -4.62672% | -4.97368% |
| composite cost vs median axis | -1.09591% | -1.34209% |

**Outer clamp re-selected under the production 5% guard (n=14).**

| Reduction in | Mean | Median |
| --- | --- | --- |
| box tests vs median axis | -1.54104% | -1.36139% |
| box tests vs tuned axis | -4.88987% | -4.97368% |
| composite cost vs median axis | -1.33912% | -1.34209% |

Diagnostic only (not a headline): the box-test-minimum winner of the production-config
family, box tests vs median axis over all poses: mean -2.97482%, median -3.25294%.

## Results -- all poses (n=48)

| Family | n | Mean box red. vs median (production config) | Mean composite-cost red. (production config) | Mean box red. vs median (historical outer clamp) |
| --- | --- | --- | --- | --- |
| equatorial | 16 | -4.0124% | -3.14196% | -2.5843% |
| helical | 16 | -4.4619% | -3.76409% | -2.88942% |
| polar | 16 | -0.723597% | -0.676526% | -0.654358% |
| **Overall** | 48 | **-3.06597%** | **-2.52753%** | **-2.04269%** |

Median reduction across all poses: box tests -3.25294%, composite cost -2.55498%.

## Verdict

**VERDICT: UNMET** -- -1.30048% mean reduction in box traversal tests on the high-depth-complexity subset,
measured against the median world-axis baseline (threshold 15%), using the
PRODUCTION-CONFIG depth family (uniform inside the geometry band, the planes the
evaluator scores for a label), with winners selected by minimum composite cost.

Caveat to read alongside it: against the HARDER best-tuned world-axis baseline
the figure is -4.64908% (median -4.66361%), and on the composite cost metric it is -1.19642% (median -1.338%).

Historical figures, NOT the criterion: the uniform-over-outer-clamp family gives -1.28385% (box vs median, high subset), and the same family under the
production 5% guard gives -1.54104%. The historical series is kept for comparability with earlier reports.
