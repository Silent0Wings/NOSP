# Implementation Plan: Camera-Frame Split Family (right / up / forward normals)

**Feature Name:** `camera-frame-split-family`
**Playground folder:** `playground/03_camera_frame_split_family/`
**Plan Status:** ✅ Done (2026-10-16)
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry C7
**Family id:** 2 (`camera_frame`)
**Depends on:** `split-family-registry`
**Target Files:**
- `src/spatial/families/CameraFrameFamily.cpp`, `include/nosp/spatial/families/CameraFrameFamily.hpp` (new)
- `tests/spatial/test_camera_frame_family.cpp` (new)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The user asked whether partitioning is "only per axis, or per plane aligned with the camera". Today there are only world-axis planes and one camera-relative family, view-depth (normal = −forward). Two camera-aligned orientations are missing:
- **normal = camera right** → a plane that *contains* the view ray and splits the screen **left | right**;
- **normal = camera up** → a plane that contains the view ray and splits the screen **top | bottom**.

For primary rays these are the cuts most likely to help: each ray falls almost entirely on one side, so a two-child root lets most rays skip a whole subtree. The view-depth cut is the opposite (every ray crosses near then far), which is a plausible reason it measured −5.5% on the bunny (`design_intent.md` §1.3). This family tests that hypothesis directly.

### 1.2 Scope
- Camera basis: `f = normalize(target − position)`, `r = normalize(f × worldUp)` (fallback `worldUp = +Z` when |f·Y| > 0.999, matching `OrbitRig::SafeUp`), `u = r × f`.
- Three sub-families: `right` (n = r), `up` (n = u), `forward` (n = −f, which overlaps the view-depth family but is parameterized here on the **same uniform offset grid** as the other two, for a like-for-like comparison).
- Offsets: project all triangle **centroids** onto n, take [min, max], and sweep **K = 25** offsets uniformly in t ∈ [0.02, 0.98] of that centroid range (centroid range rather than AABB, so the endpoints are less often degenerate). Candidates = 3 × 25 = 75.
- `params = {subfamily, t, d_world, 0}`.

### 1.3 Non-Goals
- No rotation about the view axis (roll) beyond right/up. Arbitrary in-screen angles belong to `free-oriented-split-family`.

## 2. Golden Rules
1. **The geometry is camera-relative and the scorer is shared.** This family emits planes only.
2. **Equivariance.** Rotating the mesh **and** the camera by the same rigid transform must yield identical per-candidate costs, up to float tolerance. That is the defining property of a camera-frame family, and the test that proves the basis is implemented correctly.
3. **Same 5% guard** as every family.

## 3. Baseline State (verified 2026-10-06)
- `SplitPlane::Oriented(n, d)` (`MeshSplitter.hpp:47`) and `BuildWithSplit` with an oriented root (`SplitConstrainedBuilder.hpp:83-90`) already exist and are tested (`oriented-split-plane-contract` [x]).
- `SafeUp` exists in `OrbitRig.cpp`. Reuse its fallback rule; do not invent a second one.

## 4. Implementation Stages
1. `ComputeCameraBasis(camera) -> {r, u, f, valid}` (shared helper; exported for the viewers).
2. `CameraFrameFamily::Generate`: per sub-family, project centroids, sweep offsets, emit `SplitPlane::Oriented(n, d)`.
3. Register as id 2; add `camera_frame` to the `--families` CLI.

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_camera_frame_family.cpp :: basis_orthonormal` | 64 orbit poses: \|r\|=\|u\|=\|f\|=1 ± 1e-6, pairwise dots < 1e-6, r × u = −f handedness |
| U | `... :: basis_at_poles` | camera looking straight down/up → valid basis, no NaN |
| U | `... :: right_plane_contains_view_ray` | for the `right` sub-family, the camera position's signed distance to the plane at the projected camera offset is 0, and the view direction is ⊥ n (n·f = 0) |
| U | `... :: candidate_count_75` | exactly 75 per pose |
| G | `... :: equivariance_under_rigid_rotation` | bunny + pose P vs (R·bunny, R·P) for 5 random rotations: per-candidate cost difference ≤ 1e-4 relative (the ray grid is regenerated from the rotated camera) |
| G | `... :: guard_applied` | every finite candidate has ≥ 5% triangles per side |
| N | `... :: degenerate_camera` | position == target → all `+inf`, `degenerateCount == 75`, no crash |
| D | `... :: deterministic` | two evaluations → bit-identical costs |
| I | `... :: family_in_collector` | 32-view bunny collection with `--families axis,camera_frame` → sidecar family 2 present and finite on ≥ 90% of candidates |
| E | `family-comparison-report` row for `camera_frame` | the per-sub-family best cost vs SAH on the bunny |

## 6. Risks & Mitigations
- **Cost.** 75 more forced builds per view, about a 44% increase over 172. Acceptable; record it.

## 7. Verification Commands
```
ctest --test-dir build -C Release -R camera_frame --output-on-failure
```

## 8. Done When
- Family 2 is labeled on the bunny, passes the equivariance gate, and appears in the family comparison report.

## Execution log 2026-10-16
- Owner decision: the equivariance gate is COUNT equivariance (root-split left/right counts, `split_families_ext` G(b): equal on all 75 candidates over 5 random rotations, within +-2 from float rounding). Cost equivariance does not hold (up to 39.0 %) because the shared children builder is world-axis SAH; it is not required.
- Done-when verified: 75 x 6000 bunny views labeled (idea-03 full dataset, all valid); report row in `family_comparison_bunny.md`.
