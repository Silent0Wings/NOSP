#pragma once

// OccluderSelection — idea U3 of plan_svm_curved_occlusion_split.md (§4.7,
// Stage 1 Item 8, Stage 2 Item 9, Stage 3 Item 12): LOSSLESS two-pass occlusion
// culling whose pass-1 occluders come from one of eight sources, the curved SVM
// field among them.
//
//   pass 1  draw the occluder clusters O; build a Hi-Z pyramid from the depth.
//   pass 2  test every other candidate cluster's box against the pyramid
//           (CpuHiZ::MayBeVisible, conservative) and draw the survivors.
//
// The field only decides WHAT IS DRAWN FIRST. A bad occluder choice costs draws
// (more pass-2 survivors, or wasted pass-1 draws), never pixels: a rejected box
// is strictly behind a pass-1 surface at every pixel centre it covers. RunTwoPass
// does not trust that argument. It re-renders the final drawn set and diffs it
// against the full-mesh ID buffer, pixel by pixel, on every frame.
//
// COUNTS (per frame; §4.7):
//   N1  = |O|                       W1  = pass-1 clusters with no visible pixel
//   N2t = pass-2 tests              N2d = pass-2 draws
//   V   = clusters owning >= 1 pixel of the full render
//   drawn = N1 + N2d                E = V / drawn  (1 = only visible clusters drawn)
//
// Pass-2 order. The plan orders pass 2 by descending key. The CPU reference
// tests every remaining candidate against the pass-1 pyramid only (the pyramid
// is not updated between pass-2 draws, as in the standard GPU two-phase scheme),
// so the order cannot change any count, and no sort is done.
//
// CLUSTERS ARE GENERIC. A cluster is "the triangles t with clusterOf[t] == c"
// plus a box. That decouples the counts from TriangleClusterSet (hand-built
// scenes in the tests); `MakeClusterView` adapts a TriangleClusterSet.
//
// Zero allocation in Select and RunTwoPass: every buffer is caller-owned
// (TwoPassScratch::Allocate is the load-time helper).

#include "nosp/Core.hpp"
#include "nosp/spatial/CpuHiZ.hpp"
#include "nosp/spatial/TraversalKernel.hpp"         // Triangle
#include "nosp/spatial/ViewpointMetricProfiler.hpp" // ViewFrame
#include "nosp/spatial/VisibilityIdBuffer.hpp"      // IdBufferView, IdBufferConfig

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

class TriangleClusterSet;

enum class OccluderSource : std::uint8_t {
    None,                 ///< (a) no occluders: everything goes through pass 2 against an empty pyramid
    Temporal,             ///< (b) previous frame's visible set; cold start falls back to DepthHeuristic
    DepthHeuristic,       ///< (c) nearest `depthFraction` of the candidates by view depth
    Planar,               ///< (d) planar near part: normalised depth t <= planarT (constant plane)
    Curved,               ///< (e) U1 field: f_j >= curvedTau
    KnnLookup,            ///< (f) majority vote of the k nearest training views' visible sets
    Oracle,               ///< (g) the true visible set (upper bound)
    HybridTemporalCurved, ///< (h) Temporal union Curved (cold start: Curved alone)
};
inline constexpr std::size_t kOccluderSourceCount = 8;

[[nodiscard]] const char* OccluderSourceName(OccluderSource s) noexcept;

/// Per-cluster inputs (span length = cluster count, or empty when the source
/// does not need it).
struct OccluderInputs {
    std::span<const std::uint8_t> candidate;     ///< required: frustum survivors (1 = candidate)
    std::span<const float> normalizedDepth;      ///< Depth/Planar: t in [0, 1], 0 = nearest to the camera
    std::span<const float> curvedKey;            ///< Curved/Hybrid: field value f_j
    std::span<const std::uint8_t> prevVisible;   ///< Temporal/Hybrid: empty = no previous frame
    std::span<const std::uint8_t> knnVote;       ///< KnnLookup: 1 = predicted visible
    std::span<const std::uint8_t> oracleVisible; ///< Oracle: 1 = owns >= 1 pixel
};

struct OccluderParams {
    float depthFraction = 0.3f; ///< DepthHeuristic: fraction of the candidates
    float planarT = 0.5f;       ///< Planar: cut at normalised depth t
    float curvedTau = 0.0f;     ///< Curved/Hybrid: front iff f >= tau
};

struct SelectResult {
    std::uint32_t count = 0;   ///< occluders written
    bool fellBack = false;     ///< Temporal/Hybrid had no previous frame
    bool missingInput = false; ///< a required input span was empty or short (count = 0)
};

class OccluderSelection {
public:
    /// Writes the pass-1 occluder cluster ids (ascending) into `out` (>= cluster
    /// count). `rankScratch` (>= cluster count) is used by DepthHeuristic.
    /// Zero allocation.
    [[nodiscard]] static SelectResult Select(OccluderSource source, const OccluderInputs& in,
                                             const OccluderParams& params,
                                             std::span<std::uint32_t> rankScratch,
                                             std::span<std::uint32_t> out) noexcept;
};

/// Generic cluster description used by RunTwoPass.
struct ClusterView {
    std::span<const std::uint32_t> clusterOf; ///< per triangle (size = triangle count)
    std::span<const BoundingBox> boxes;       ///< per cluster
};

/// Load-time adapter: boxes of a TriangleClusterSet (the clusterOf span is the
/// set's own ClusterOfTriangle()).
[[nodiscard]] std::vector<BoundingBox> ClusterBoxes(const TriangleClusterSet& set);

/// Caller-owned per-frame scratch, sized once.
struct TwoPassScratch {
    std::vector<std::uint8_t> triInclude;      ///< triangle count
    std::vector<std::uint8_t> clusterState;    ///< cluster count
    std::vector<std::uint8_t> clusterVisible;  ///< cluster count
    std::vector<std::uint32_t> ids;            ///< R*R
    std::vector<float> depth;                  ///< R*R
    std::vector<float> hizLevels;              ///< CpuHiZ::RequiredFloats(R)
    CpuHiZ hiz;

    /// Load time (allocates).
    void Allocate(std::size_t triangles, std::size_t clusters, std::uint32_t resolution);
};

struct TwoPassCounts {
    std::uint32_t candidates = 0;
    std::uint32_t n1 = 0;            ///< pass-1 occluders
    std::uint32_t w1 = 0;            ///< wasted occluders (no visible pixel)
    std::uint32_t n2Tested = 0;
    std::uint32_t n2Drawn = 0;
    std::uint32_t visible = 0;       ///< V
    std::uint32_t drawn = 0;         ///< n1 + n2Drawn
    double efficiency = 1.0;         ///< V / drawn (1 when nothing is drawn and nothing is visible)
    std::uint64_t coveredPixels = 0; ///< pixels with a triangle in the full render
    std::uint64_t lostPixels = 0;    ///< pixels whose id differs from the full render
    bool lossless = false;           ///< lostPixels == 0 and every raster succeeded
    bool rasterOk = false;
};

struct TwoPassOptions {
    bool exactHiZ = false; ///< test against level 0 only (CpuHiZ::MayBeVisibleExact)
};

/// One frame of the two-pass scheme on the CPU raster. `full` is the full-mesh
/// render of the same frame (VisibilityIdBuffer::Render), computed once by the
/// caller and shared by every source. Zero allocation.
[[nodiscard]] TwoPassCounts RunTwoPass(std::span<const Triangle> tris, const ClusterView& clusters,
                                       const ViewFrame& frame, const IdBufferConfig& cfg,
                                       std::span<const std::uint32_t> occluders,
                                       std::span<const std::uint8_t> candidate,
                                       std::span<const std::uint32_t> fullIds,
                                       TwoPassScratch& scratch,
                                       const TwoPassOptions& options = {}) noexcept;

/// Per-cluster visibility of a full render (1 = owns >= 1 pixel). Zero alloc.
void ClusterVisibilityFromIds(std::span<const std::uint32_t> ids,
                              std::span<const std::uint32_t> clusterOf,
                              std::span<std::uint8_t> clusterVisible) noexcept;

/// Frustum candidates: 1 where the cluster box passes the shared frustum test.
void FrustumCandidates(const Frustum& frustum, std::span<const BoundingBox> boxes,
                       std::span<std::uint8_t> candidate) noexcept;

/// Normalised view depth of each cluster centre over the depth range of the
/// candidate boxes (0 = nearest box corner, 1 = farthest). Zero alloc.
void NormalizedClusterDepth(const ViewFrame& frame, std::span<const BoundingBox> boxes,
                            std::span<const std::uint8_t> candidate,
                            std::span<float> normalizedDepth) noexcept;

} // namespace nosp::spatial
