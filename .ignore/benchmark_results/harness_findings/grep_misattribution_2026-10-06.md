# Harness Finding: Grep Tool Result Misattribution (2026-10-06)

**Target:** DeepSeek Harness Tooling (Grep / Context Retrieval Compression)
**Status:** Documented & Mitigated (Local Discipline Rule)

---

## 1. Description of Artifact / Bug

During the 2026-10-06 audit, a harness `grep` invocation returned spurious matches attributed to `src/render/PartitionGizmoVisualizer.cpp` with line numbers 268–382.
However:
- The actual file `src/render/PartitionGizmoVisualizer.cpp` has only 340 lines total.
- The returned snippet contained fabricated symbols: `gizmo_.SetViewDepthPlane` and `gizmo_.AddBoundingBox`.
- Repo-wide search confirms 0 occurrences of both symbols.

## 2. Evidence & Verification

1. **File Length:**
   `src/render/PartitionGizmoVisualizer.cpp` line count is 340. Matches for lines 341–382 are impossible and indicate context retrieval / token decompression misalignment.

2. **Symbol Search:**
   - `gizmo_.SetViewDepthPlane`: 0 hits across repository.
   - `gizmo_.AddBoundingBox`: 0 hits across repository.

3. **Actual Member Interface (`include/nosp/render/PartitionGizmoVisualizer.hpp`):**
   `PartitionGizmoVisualizer` is an independent, self-contained visualizer:
   - `AddBoundingBox(const BoundingBox& box, Color color)` (standalone method, no `gizmo_` prefix)
   - `Render(const Camera3D& camera)`
   - It contains NO `ViewDepth` methods or fields.

4. **Build Graph Isolation:**
   `CMakeLists.txt` links `nosp_partition_gizmo_demo` against `PartitionGizmoVisualizer.cpp` and `PartitionGizmoDemo.cpp` only, never `PartitionGizmo.cpp` or spatial splitters.

## 3. Mitigation & Operational Rule
- **Rule:** Any surprising grep result or dependency implication must be confirmed by a direct file `read` and AST/symbol check before concluding architectural coupling.
- **Upstream Channel:** Recorded as internal harness artifact; no external public tracker available.
