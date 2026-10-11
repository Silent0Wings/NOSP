#pragma once

// MeshWindingCheck — triangle-soup winding consistency check, BFS orientation
// repair and outward test. Contract owner: plan_occlusion_aware_near_far_split.md
// Stage 1 Item 3b, built under plan_svm_curved_occlusion_split.md U0.
//
// Vertices are welded by exact position (bit-identical floats). Then, for each
// edge used by exactly two faces, a consistent orientation traverses it in
// opposite directions. Each connected component is flood-filled from its
// lowest-index face, and faces that disagree are flipped. A component is
// then made outward by the sign of its enclosed volume
// (sum of v0 . (v1 x v2) / 6 > 0).
// Boundary edges (one face) and non-manifold edges (three or more faces) are
// counted and reported; the BFS does not cross non-manifold edges. Load time
// only: this allocates freely. The input is never modified, and the repaired
// copy lives in memory only.

#include "nosp/Core.hpp"
#include "nosp/spatial/TraversalKernel.hpp" // Triangle

#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

struct WindingReport {
    bool consistent = false;          ///< input already consistent (before repair)
    bool outward = false;             ///< every closed-ish component has volume >= 0 after repair
    std::uint32_t flippedCount = 0;   ///< faces flipped by the repair (consistency + outward)
    std::uint32_t nonManifoldEdges = 0;
    std::uint32_t boundaryEdges = 0;
    std::uint32_t components = 0;
    std::uint32_t degenerateFaces = 0; ///< faces with a repeated welded vertex (left as is)
    double signedVolume = 0.0;        ///< total after repair
};

class MeshWindingCheck {
public:
    /// Check and repair. `repaired` receives tris.size() triangles (a copy with
    /// flipped faces swapped v1 <-> v2; indices are preserved).
    [[nodiscard]] static WindingReport CheckAndRepair(std::span<const Triangle> tris,
                                                      std::vector<Triangle>& repaired);
};

} // namespace nosp::spatial
