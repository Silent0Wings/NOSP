#pragma once

// GradientCellLayout — the cell-layout interface shared by the three
// `partitioner-gradient` variants, plus variant A (`WholeViewLayout`).
// Contract owner: plan_partitioner_gradient.md Stage 1 Item 3.
// Variant A: plan_partitioner_gradient_whole_view.md Stage 1 Item 1.
//
// A "cell" is the unit that receives one structure label. The layout's whole
// job is to turn one camera pose into the pieces each workload is counted over:
//   * W_ray  — front-to-back segments of a ray, one per cell it crosses;
//   * W_cull — one sub-frustum per active cell.
//
// Golden rules this header exists to enforce:
//   * A layout NEVER increments a counter. Ray costs come only from
//     `TraverseCountedTree`, culling costs only from `QueryCountedTree`. What a
//     layout adds (segment restarts, extra box tests) it must charge through
//     `CountOverhead`, so the tournament sees its real price instead of a
//     discounted one.
//   * No allocation in any of these calls: every buffer is caller-provided and
//     sized to `CellCount()` (segments / frusta) or `DomainCount()`.
//   * Oracle parity is a layout's problem only in the sense that a layout may
//     not change the answer: the closest hit per ray and the visible object set
//     per frustum must equal `BruteForce` whatever the cell split is.

#include "nosp/Core.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp" // CullStats
#include "nosp/spatial/SpatialIndex.hpp"        // Frustum
#include "nosp/spatial/TraversalKernel.hpp"     // TraversalStats

#include <cstdint>
#include <span>

namespace nosp::spatial {

/// Which cell decomposition a dataset belongs to. Values are persisted in
/// `.nospgrad` headers, so they are frozen.
enum class GradientVariant : std::uint8_t {
    WholeView = 0,   ///< A: the cell IS the view (this file)
    MeshChunks = 1,  ///< B: cell = a centroid chunk of the mesh (own entry)
    FrustumCells = 2 ///< C: cell = screen tile x view-depth slice (own entry)
};

/// The two workloads, labeled and reported separately and NEVER blended
/// (plan_partitioner_gradient.md §1.2, "no silent workload merge").
enum class GradientWorkload : std::uint8_t {
    RayTraversal = 0,  ///< W_ray: triangle ray traversal cost
    FrustumCulling = 1 ///< W_cull: frustum culling cost
};

/// One linear piece of a ray that belongs to \p cell, in the ray's own
/// parameter space. Segments are emitted front-to-back (ascending `tMin`).
struct CellSegment {
    std::uint32_t cell = 0;
    float tMin = 0.0f;
    float tMax = 0.0f;
};

/// One sub-frustum belonging to \p cell. `active == false` means the cell has
/// no extent for this pose and must not be counted or labeled.
struct CellFrustum {
    std::uint32_t cell = 0;
    Frustum frustum{};
    bool active = false;
};

/// Everything one pose contributes that is independent of the structure set:
/// the camera, the full frustum extracted once, and the ray parameter range the
/// layout is allowed to address.
///
/// `nearT`/`farT` are RAY PARAMETERS, not near/far plane distances. For the
/// whole-view layout they stay at the full range `[0, 1e30]`, which is what
/// makes variant A's ray workload bit-equal to a bare-ray trace (the counted
/// kernel's `tMin == 0.0f` path is the label kernel's exact float path). A
/// layout whose cells clip the ray (variant C) narrows them instead.
struct LayoutFrame {
    Camera3D camera{};
    Frustum full{};
    float nearT = 0.0f;
    float farT = 1e30f;
    float aspect = 1.0f;     ///< Width / height the full frustum was extracted with

    /// VIEW DEPTHS (distance along the camera forward axis), not ray
    /// parameters: the mesh bounding sphere's entry and exit depth, clamped to
    /// the full frustum's near/far distances. Only depth-slicing layouts
    /// (variant C) read them; A and B ignore them.
    float sliceNear = 0.0f;
    float sliceFar = 0.0f;
    float sceneRadius = 0.0f; ///< Mesh bounding-sphere radius
};

/// Union of per-cell visible sets without allocation, through a dedicated
/// `CullScratch` (its `stamp`/`epoch` mailbox). It must NOT be the scratch the
/// culling kernel queries with: the kernel advances the epoch per query, which
/// would forget the union between cells.
///
/// `BeginCellUnion` starts a new union; `AddToCellUnion` appends the ids of one
/// cell that are not yet in it to `unionOut[unionCount..]` and returns how many
/// of the given ids were already present (the duplicates). Ids outside the
/// stamp range are ignored and counted as neither. No allocation.
void BeginCellUnion(CullScratch& unionScratch) noexcept;
[[nodiscard]] std::uint32_t AddToCellUnion(std::span<const std::uint32_t> cellVisible,
                                           CullScratch& unionScratch,
                                           std::span<std::uint32_t> unionOut,
                                           std::uint32_t& unionCount) noexcept;

/// Base class for a cell decomposition. One virtual call per pose per workload,
/// never per ray: the concrete layouts answer from precomputed state.
class GradientCellLayout {
public:
    virtual ~GradientCellLayout() = default;

    [[nodiscard]] virtual GradientVariant Variant() const noexcept = 0;
    [[nodiscard]] virtual std::uint32_t CellCount() const noexcept = 0;

    /// Number of structure buckets this layout needs. One domain = the whole
    /// mesh (A and C); variant B has one per mesh chunk.
    [[nodiscard]] virtual std::uint32_t DomainCount() const noexcept = 0;

    /// Which domain's bucket a cell is labeled from. Must be `< DomainCount()`.
    [[nodiscard]] virtual std::uint32_t DomainOf(std::uint32_t cell) const noexcept = 0;

    /// True when the cell decomposition itself depends on where the camera
    /// looks (variant C). A and B are false.
    [[nodiscard]] virtual bool ViewDependentCells() const noexcept = 0;

    /// True when every cell queries the SAME bucket over the same domain, so the
    /// decomposition's price is repeated kernel work (variant C): a ray segment
    /// after the ray's first traversed segment re-tests the root, every cell
    /// query after the pose's first re-tests the root, and an object visible in
    /// several cells is object-tested in each. The labeler then moves the
    /// slot-independent part of that work (one root test per restart, one
    /// object test per duplicate visible object) from the slot counts to the
    /// cell's overhead. Net cost is unchanged; gross excludes it. A and B: false.
    [[nodiscard]] virtual bool ChargesRepeatQueriesAsOverhead() const noexcept { return false; }

    /// Front-to-back segments of one ray that the layout addresses, written to
    /// `out[0 .. return)`. `out` is sized to `CellCount()`; no allocation.
    [[nodiscard]] virtual std::uint32_t SegmentRay(const Ray& ray,
                                                   const LayoutFrame& frame,
                                                   std::span<CellSegment> out) const noexcept = 0;

    /// One sub-frustum per cell, written to `out[0 .. CellCount())` with the
    /// `active` flag set. Inactive entries are skipped by the caller. No
    /// allocation. The active frusta must jointly cover `frame.full`, so their
    /// union sees exactly what a whole-frustum query sees.
    virtual void CellFrusta(const LayoutFrame& frame,
                            std::span<CellFrustum> out) const noexcept = 0;

    /// Extra ray-side work this layout causes (segment restarts, per-cell box
    /// tests), charged to the layout by the shared kernel.
    virtual void CountOverhead(const Ray& ray,
                               const LayoutFrame& frame,
                               TraversalStats& stats) const noexcept = 0;

    /// Extra culling-side work this layout causes (duplicate object tests
    /// across cells, per-cell dispatches), charged the same way.
    virtual void CountOverhead(const LayoutFrame& frame,
                               CullStats& stats) const noexcept = 0;
};

/// Variant A: the cell IS the whole view.
///
/// One cell, one domain, no view dependence, no overhead: the structure the
/// labeler picks is used for the entire mesh, and the measurement of that
/// choice is exactly a whole-mesh trace (W_ray) or a whole-frustum query
/// (W_cull). It is the literal input/label contract
/// `[camera position, orientation, depth level] -> x_0V` from
/// plan_partitioner_gradient.md §1.1, and the status quo every other variant
/// has to beat — which is why its costs are required to be bit-equal to the
/// bare kernels rather than merely close.
///
/// It is also the control case for the Separatability rule: with a single cell
/// the per-cell argmin is trivially the joint optimum over all label
/// combinations.
class WholeViewLayout final : public GradientCellLayout {
public:
    static constexpr std::uint32_t kCellCount = 1;
    static constexpr std::uint32_t kDomainCount = 1;

    [[nodiscard]] GradientVariant Variant() const noexcept override {
        return GradientVariant::WholeView;
    }
    [[nodiscard]] std::uint32_t CellCount() const noexcept override { return kCellCount; }
    [[nodiscard]] std::uint32_t DomainCount() const noexcept override { return kDomainCount; }
    [[nodiscard]] std::uint32_t DomainOf(std::uint32_t cell) const noexcept override;
    [[nodiscard]] bool ViewDependentCells() const noexcept override { return false; }

    /// Emits the single segment `[frame.nearT, frame.farT]` for cell 0 and
    /// returns 1. With the frame's default full range this is the bare ray, so
    /// the counted kernel takes its `tMin == 0.0f` path and reproduces the
    /// label kernel bit-for-bit.
    [[nodiscard]] std::uint32_t SegmentRay(const Ray& ray,
                                           const LayoutFrame& frame,
                                           std::span<CellSegment> out) const noexcept override;

    /// Emits `frame.full` as the one active cell-0 frustum.
    void CellFrusta(const LayoutFrame& frame,
                    std::span<CellFrustum> out) const noexcept override;

    /// Both overloads add nothing: a whole-view "dispatch" is the call itself.
    void CountOverhead(const Ray& ray,
                       const LayoutFrame& frame,
                       TraversalStats& stats) const noexcept override;
    void CountOverhead(const LayoutFrame& frame,
                       CullStats& stats) const noexcept override;
};

} // namespace nosp::spatial
