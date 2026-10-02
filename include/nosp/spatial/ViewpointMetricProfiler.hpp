#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/SpatialIndex.hpp"    // Frustum, FrustumPlane, BoundingBox
#include "nosp/spatial/TraversalKernel.hpp" // Triangle
#include "nosp/spatial/MeshSplitter.hpp"    // SplitPlane, SplitReject, MeshSplitter

#include <cstdint>
#include <span>

namespace nosp::spatial {

/// Configuration for the headless software metric evaluator.
struct OverdrawConfig {
    /// M x M screen grid used by the rasterizer. Clamped to [16, 128] at the
    /// entry points; the metrics report the actually-used value.
    std::uint32_t gridResolution = 64;

    /// Degenerate-split-guard threshold (MeshSplitter::kDefaultMinTriangleRatio
    /// default), forwarded to MeshSplitter::ValidateSplit in EvaluateSplit.
    float minTriangleRatio = MeshSplitter::kDefaultMinTriangleRatio;
};

/// Right-handed perspective view frame recovered from a 6-plane frustum.
///
/// Recovery contract (see RecoverViewFrame): the Frustum must use the frozen
/// SpatialIndex.hpp plane order — [0]=Left, [1]=Right, [2]=Bottom, [3]=Top,
/// [4]=Near, [5]=Far — with INWARD normals (inside => SignedDistance >= 0),
/// exactly as produced by the shared frustum builders (test-local
/// BuildViewFrustum, Gribb-Hartmann). Orthographic frustums (parallel side
/// planes => no finite apex) and any non-conforming ordering yield `valid ==
/// false`; culling metrics remain computable, the rasterizer degrades to zero.
struct ViewFrame {
    Vector3 eye{ 0.0f, 0.0f, 0.0f };     ///< Frustum apex (camera position)
    Vector3 forward{ 0.0f, 0.0f, 1.0f }; ///< Unit, pointing into the scene
    Vector3 right{ 1.0f, 0.0f, 0.0f };   ///< Unit right axis
    Vector3 up{ 0.0f, 1.0f, 0.0f };      ///< Unit up axis (cross(right, forward))
    float nearDist = 0.0f;               ///< Near plane distance along forward (> 0)
    float farDist = 0.0f;                ///< Far plane distance along forward (> nearDist)
    float tanHalfH = 1.0f;               ///< Horizontal half-angle tangent (> 0)
    float tanHalfV = 1.0f;               ///< Vertical half-angle tangent (> 0)
    bool valid = false;                  ///< True only for a recoverable perspective frame
};

/// Software metric profile for one triangle set seen through one frustum.
///
/// All three quantities derive from a single pure-CPU pass: (1) per-triangle
/// AABB culling against the frustum, (2) software rasterization of the visible
/// triangles onto an M x M screen grid. No GPU, no windowing, no Raylib
/// function calls.
struct OverdrawMetrics {
    // --- Frustum culling (count-based, conservative AABB test) ---------------
    std::uint32_t totalTriangles = 0;   ///< Triangles in the profiled set
    std::uint32_t visibleTriangles = 0; ///< Triangles whose AABB intersects the frustum
    std::uint32_t culledTriangles = 0;  ///< Triangles entirely outside the frustum
    float cullingRatio = 0.0f;          ///< culledTriangles / totalTriangles, in [0, 1]

    // --- Overdraw & depth complexity (rasterized over the M x M grid) -------
    std::uint64_t coveredPixels = 0;    ///< Pixels hit by >= 1 fragment
    std::uint64_t totalFragments = 0;   ///< Sum of per-pixel fragment counts (raw, no z-test)
    float overdrawFactor = 0.0f;        ///< totalFragments / coveredPixels (1.0 = no overdraw)
    float depthComplexityAvg = 0.0f;    ///< totalFragments / (M*M): mean screen-space layers
    std::uint32_t depthComplexityMax = 0; ///< Peak fragment count over any single pixel
    std::uint32_t gridResolution = 0;   ///< M actually used (clamped config value)
};

/// Per-child + whole-scene profile of one candidate split plane.
///
/// The candidate plane partitions the triangles by centroid (h >= 0 -> left),
/// then each side and the full set are profiled independently. A good
/// view-dependent split concentrates frustum-culled geometry into one child
/// (high per-child cullingRatio) and/or separates occluders from occludees
/// (low per-child overdraw), so callers can rank candidates from these terms
/// plus their own weight vector (cf. arch section 3.1 cost function).
struct SplitMetrics {
    OverdrawMetrics left;      ///< Profile of the h >= 0 child
    OverdrawMetrics right;     ///< Profile of the h < 0 child
    OverdrawMetrics combined;  ///< Profile of the whole (unsplit) triangle set
    SplitReject reject = SplitReject::None; ///< Degenerate-split-guard verdict
    std::uint32_t leftCount = 0;   ///< Triangles classified to the left child
    std::uint32_t rightCount = 0;  ///< Triangles classified to the right child
};

/// Headless, thread-safe software metric evaluator: estimates triangle
/// overdraw, depth complexity, and frustum culling ratios for candidate split
/// planes without any GPU or windowing dependency.
///
/// Thread-safety contract: every method is `static` and holds no shared
/// mutable state; all scratch storage is caller-owned and passed by span, so
/// concurrent workers evaluating different candidates need only their own
/// `indices`/`fragmentGrid` buffers (the same per-worker-arena pattern as
/// BatchDataCollector). The only shared state is a thread-safe one-shot
/// diagnostic logger.
///
/// Relationship to nosp::camera::ViewpointMetricProfiler: that module scores
/// a FlatBVH by ray traversal (Ct*boxTests + Ci*triTests); THIS module scores
/// the raw geometry from a frustum by software rasterization (overdraw /
/// depth complexity) plus frustum culling, and takes a candidate split plane
/// directly — it never builds or traverses a BVH.
class ViewpointMetricProfiler {
public:
    /// Recover a right-handed perspective frame from an inward-normal frustum
    /// in the frozen SpatialIndex.hpp plane order. Returns false (and leaves
    /// `out` defaulted) for a degenerate, orthographic, or mis-ordered
    /// frustum. Pure matrix/vector math in double; no allocation.
    [[nodiscard]] static bool RecoverViewFrame(const Frustum& frustum, ViewFrame& out);

    /// Profile overdraw, depth complexity, and frustum culling for the whole
    /// triangle set. `fragmentGrid` must hold at least M*M entries (M =
    /// clamped gridResolution); a smaller buffer fails fast with a zeroed
    /// result (no silent allocation). The grid contents are overwritten.
    [[nodiscard]] static OverdrawMetrics ProfileOverdraw(
        std::span<const Triangle> tris,
        const Frustum& frustum,
        std::span<std::uint32_t> fragmentGrid,
        const OverdrawConfig& config = {});

    /// Evaluate one candidate split plane: classify triangles by centroid,
    /// run the degenerate-split guard, then profile left, right, and combined.
    ///
    /// \param indices Caller-owned scratch of at least tris.size() entries
    ///                (reused as the classification permutation buffer).
    /// \param fragmentGrid Caller-owned scratch of at least M*M entries.
    [[nodiscard]] static SplitMetrics EvaluateSplit(
        std::span<const Triangle> tris,
        const SplitPlane& plane,
        const Frustum& frustum,
        std::span<std::uint32_t> indices,
        std::span<std::uint32_t> fragmentGrid,
        const OverdrawConfig& config = {});

    /// Convenience overload: axis-aligned candidate (axis, offset) resolved to
    /// a world-space plane over `sceneBounds` via SplitPlane::AxisAligned.
    [[nodiscard]] static SplitMetrics EvaluateSplit(
        std::span<const Triangle> tris,
        int axis, float offset, const BoundingBox& sceneBounds,
        const Frustum& frustum,
        std::span<std::uint32_t> indices,
        std::span<std::uint32_t> fragmentGrid,
        const OverdrawConfig& config = {});
};

} // namespace nosp::spatial
