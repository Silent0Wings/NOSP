# Benchmark: View-Aligned Depth Traversal Headroom

> Published with `NOSP_PUBLISH_EVIDENCE=1 build/tests/nosp_bunny_headroom_tests.exe` (a plain CTest run writes to build/bench_out/ instead).

> Criterion (plan_view_aligned_depth_slicing.md section 4.3): view-aligned depth
> partition achieves >= 15% fewer box traversal tests on the Stanford Bunny for
> views with high depth complexity.

## Run soundness

Soundness gate PASSED: every candidate's root is a real two-sided split, every
build is deterministic, and both families agree with a brute-force oracle for
every ray in the set (misses included).

## Mesh identity

| Property | Value |
| --- | --- |
| Path | `external/3d/bunny.obj.txt` |
| Resolved | `C:\Users\silent\Github\NOSP-\external/3d/bunny.obj.txt` |
| Vertices | 2503 |
| Triangles | 4968 |
| Bounding radius | 0.124688 |

## Methodology

- 48 poses (16 equatorial, 16 helical, 16 polar)
- 256 rays per pose (16x16 grid)
- One builder (`SplitConstrainedBuilder::BuildWithSplit`) and one traversal
  kernel (`TraceRaySet`) for every family, so the only variable is the root plane
- Depth family: all 19 candidates of `kViewDepthSweep` (t in [0.05, 0.95])
- Median baseline: `SplitPlane::AxisAligned(axis, box, 0.5f)` for each axis
- Tuned baseline: 3 axes x 19 offsets (a HARDER baseline than the criterion asks for)
- Depth complexity: mean triangle intersections per ray, brute force
- High-depth-complexity threshold: 1.35938 (top quartile, 14 poses) -- computed before any tree exists
- Composite cost: Ct*boxTests + Ci*triTests, with Ct=1, Ci=1.2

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

## Results -- high-depth-complexity subset (n=14)

| Reduction in | Mean | Median | Min | Max |
| --- | --- | --- | --- | --- |
| box tests vs median axis | -1.48091% | -1.4436% | -5.05105% | 3.26245% |
| box tests vs tuned axis | -4.7339% | -4.97368% | -6.92157% | -2.45184% |
| composite cost vs median axis | -0.860225% | -0.803294% | -3.55807% | 3.29697% |

## Results -- all poses (n=48)

| Family | n | Mean box red. vs median | Mean composite-cost red. |
| --- | --- | --- | --- |
| equatorial | 16 | -2.68021% | -1.8969% |
| helical | 16 | -2.93052% | -2.3502% |
| polar | 16 | -0.697051% | -0.222357% |
| **Overall** | 48 | **-2.1026%** | **-1.48982%** |

Median reduction across all poses: box tests -2.33388%, composite cost -1.91763%.

## Verdict

**VERDICT: UNMET** -- -1.48091% mean reduction in box traversal tests on the high-depth-complexity subset,
measured against the median world-axis baseline (threshold 15%).

Caveat to read alongside it: against the HARDER best-tuned world-axis baseline
the figure is -4.7339% (median -4.97368%), and on the composite cost metric it is -0.860225% (median -0.803294%).
