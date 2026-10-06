# Benchmark: View-Aligned Depth Traversal Headroom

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
| box tests vs median axis | -4.13164% | -5.8277% | -10.7586% | 13.4334% |
| box tests vs tuned axis | -6.54895% | -6.71209% | -11.4349% | -0.188857% |
| composite cost vs median axis | -2.92839% | -4.9753% | -8.9675% | 15.9638% |

## Results -- all poses (n=48)

| Family | n | Mean box red. vs median | Mean composite-cost red. |
| --- | --- | --- | --- |
| equatorial | 16 | -6.45356% | -5.64798% |
| helical | 16 | 5.07474% | 5.8544% |
| polar | 16 | -6.65495% | -5.53427% |
| **Overall** | 48 | **-2.67793%** | **-1.77595%** |

Median reduction across all poses: box tests -5.09114%, composite cost -3.8424%.

## Verdict

**VERDICT: UNMET** -- -4.13164% mean reduction in box traversal tests on the high-depth-complexity subset,
measured against the median world-axis baseline (threshold 15%).

Caveat to read alongside it: against the HARDER best-tuned world-axis baseline
the figure is -6.54895% (median -6.71209%), and on the composite cost metric it is -2.92839% (median -4.9753%).
