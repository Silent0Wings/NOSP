#pragma once
// Directional Scene Buckets (idea 34), Stage 1 Item 7: counted ray + culling cost of a tree on a face workload.
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <cstdint>
#include <limits>
#include <span>
#include <vector>

namespace nosp::dsb {

struct FaceScore {
    double rayComposite = 0;                  // mean over poses of CompositeTraversalCost
    std::uint64_t boxTests = 0, triTests = 0; // summed over poses
    double cullTests = 0;                     // mean over poses of nodeTests + objectTests
    std::uint64_t nodeTests = 0, objectTests = 0;
    std::uint32_t poses = 0;
    /// false = refused: empty workload / empty tree, rays or frusta shorter than poses (* raysPerPose), or the
    /// culling export failed. A refused score has rayComposite = cullTests = NaN; never use its counters.
    bool ok = false;
};

/// Reusable buffers: reserved on first use, later calls allocate nothing.
struct DsbScratch {
    spatial::CountedTree counted;             // FlatBVH exported once per ScoreFace call
    spatial::CullScratch cull;
    std::vector<BoundingBox> objectBoxes;     // triangle AABBs (culling objects)
    std::vector<std::uint32_t> visible;       // visible object ids out-buffer
};

[[nodiscard]] FaceScore ScoreFace(const spatial::FlatBVH& tree, std::span<const spatial::Triangle> tris,
                                  const FaceWorkload& w, DsbScratch& scratch);

} // namespace nosp::dsb
