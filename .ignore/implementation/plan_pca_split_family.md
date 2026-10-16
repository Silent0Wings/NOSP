# Implementation Plan: PCA-Oriented Split Family

**Feature Name:** `pca-split-family`
**Playground folder:** `playground/05_pca_split_family/`
**Plan Status:** ✅ Done (2026-10-16)
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry C10
**Family id:** 4 (`pca`)
**Depends on:** `split-family-registry`
**Target Files:**
- `include/nosp/spatial/PcaFrame.hpp`, `src/spatial/PcaFrame.cpp` (new: hoisted from `PCAOrientedIndex.cpp`)
- `src/spatial/PCAOrientedIndex.cpp` (consume the hoisted helper; behaviour unchanged)
- `src/spatial/families/PcaFamily.cpp`, `include/nosp/spatial/families/PcaFamily.hpp` (new)
- `tests/spatial/test_pca_family.cpp` (new), `tests/spatial/test_pca_oriented_index.cpp` (regression)

---

## 1. Problem Statement & Scope

### 1.1 Problem
PCA orientation exists only inside an instance-culling index (`PCAOrientedIndex`, a median split along the principal axis of instance centroids). It has never been scored as a **root split of the mesh** under the shared ray-traversal metric, so it cannot be compared with the axis, camera-frame or free families.

### 1.2 Scope
- Hoist `CentroidCovariance` + `SymmetricEigen3` (cyclic Jacobi, `PCAOrientedIndex.cpp:5-6,102-119`) into `PcaFrame ComputePcaFrame(std::span<const Triangle>)` → `{e0, e1, e2 (descending eigenvalue), lambda[3], stable flag}`.
- The stable flag carries over the existing "principal direction does not exist as a stable fact" logic (`PCAOrientedIndex.cpp:61`) for near-equal eigenvalues.
- The family is view-independent: 3 axes × K = 25 offsets (centroid-range uniform t ∈ [0.02, 0.98]) = **75 candidates**, identical planes for every pose. Costs still vary by view, because the rays do.
- Compute the frame once per mesh (cache it in `FamilyContext::pca`), not per pose.

### 1.3 Non-Goals
- No change to `PCAOrientedIndex` behaviour (median split, culling). It only consumes the hoisted helper.

## 2. Golden Rules
1. **Hoisting is behaviour-preserving.** `test_pca_oriented_index.cpp` must pass unmodified.
2. **Instability is surfaced.** When the frame is unstable (eigen-gap below threshold), the family still emits planes but provenance records `pca_stable=false`, and the comparison report flags the family's results as orientation-ambiguous.

## 3. Baseline State (verified 2026-10-06)
- Jacobi solver with `kMaxJacobiSweeps = 8` (`PCAOrientedIndex.cpp:73`).

## 4. Implementation Stages
1. Hoist into `PcaFrame` + switch `PCAOrientedIndex` over to it.
2. `PcaFamily::Generate`.
3. Register as id 4; CLI.

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_pca_family.cpp :: frame_orthonormal_descending` | the bunny frame is orthonormal ± 1e-6 and λ0 ≥ λ1 ≥ λ2 |
| U | `... :: elongated_beam_principal_axis` | `assets/models/elongated_diagonal.obj.txt`: \|e0 · beam direction\| > 0.99 (a known answer) |
| U | `... :: frame_rotates_with_mesh` | rotating the mesh by R → e_i' = ±R e_i |
| G | `test_pca_oriented_index.cpp` (unchanged) | passes byte-for-byte after the hoist |
| G | `test_pca_family.cpp :: planes_view_independent` | two poses → identical plane lists |
| N | `... :: isotropic_cloud_flags_unstable` | points on a regular icosahedron (equal eigenvalues) → stable == false, no NaN |
| D | `... :: deterministic` | bit-identical frame and costs on rerun |
| I | `... :: family_in_collector` | 16-view bunny collection writes 75-wide family-4 vectors |
| E | family comparison report row `pca` | |

## 6. Risks & Mitigations
- **The bunny's PCA frame may be near-degenerate on one pair of axes.** That is surfaced by the stable flag, not hidden.

## 7. Verification Commands
```
ctest --test-dir build -C Release -R pca --output-on-failure
```

## 8. Done When
- PCA planes are scored on the bunny under the shared metric, with the frame's stability recorded.

## Execution log 2026-10-16
- Done-when verified on the idea-05 full dataset: 75 PCA planes x 6000 bunny views, all with a finite best; frame stability params[3] = 0.1751008 on every view. Idea 05 verdict FAIL (G1 mean -2.052 %).
