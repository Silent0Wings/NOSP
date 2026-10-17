#pragma once
// tinybvh-backend `sbvh-ray-cost-baseline`: build a triangle BVH with the
// vendored jbikker/tinybvh and re-lay it out as the project's FlatBVH, so it is
// traced and counted by the SAME TraversalKernel (Ct*boxTests + Ci*triTests)
// as every other tree in the comparison reports.
//
// tinybvh already stores children side by side (leftFirst, leftFirst + 1) with
// the root at node 0, but node 1 is an unused pad; the conversion re-allocates
// child pairs in breadth-first order so every node is reachable exactly once.
// Binned SAH output satisfies the full FlatBVH layout contract
// (CheckFlatBVHLayout). SBVH output does not: spatial splits reference a
// triangle from more than one leaf (PrimIndexDuplicated) -- the kernel still
// traces it correctly, and callers must report that it is not contract-valid.

#include "nosp/spatial/TraversalKernel.hpp"

#include <cstdint>
#include <span>

namespace nosp::spatial {

enum class TinyBuildMode : std::uint8_t {
    BinnedSah, ///< tinybvh::BVH::Build (binned SAH, BVHBINS bins)
    Sbvh       ///< tinybvh::BVH::BuildHQ (spatial splits)
};

struct TinyFlatResult {
    FlatBVH bvh;
    std::uint32_t tinyNodesUsed = 0;    ///< tinybvh's usedNodes (includes the node-1 pad)
    std::uint32_t primReferences = 0;   ///< tinybvh's idxCount (> triangles for SBVH)
    bool ok = false;                    ///< false: empty input or a leaf over the FlatBVH 16-bit count
};

/// Build with tinybvh over \p tris and convert. Never throws; ok=false on failure.
[[nodiscard]] TinyFlatResult BuildTinyFlatBVH(std::span<const Triangle> tris, TinyBuildMode mode);

} // namespace nosp::spatial
