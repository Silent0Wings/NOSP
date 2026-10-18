#pragma once

// PartitionerGradientLabeler — turns camera poses into the per-(pose, cell, slot)
// cost counts that the partitioner-gradient dataset and its Gate 1 tournament are
// built from (plan_partitioner_gradient.md Stage 1 Item 4, Stage 2 Item 3).
//
// The measurement discipline, in one place:
//
//   * BOTH workloads are counted for every pose, in the same pass, and stored in
//     SEPARATE fields. They are never blended into one number: a blended cost
//     would hide the fact that a structure can be good at ray traversal and bad
//     at culling, which is exactly the question the user asked.
//   * A layout only splits (rays into segments, the frustum into sub-frusta).
//     All counting happens in the one counted ray kernel and the one counted
//     culling kernel. Whatever a layout ADDS is charged through
//     `CountOverhead`, so a decomposition is never measured as if its dispatch
//     were free.
//   * Per-cell counts are independent per slot. That is what makes per-cell
//     labels exact rather than greedy: for any correct structure the closest hit
//     of a ray is the same, so the ray's `tMax` entering a cell does not depend
//     on which structure handled an earlier cell. The separability test pins
//     this.
//   * Zero allocation per pose: `ReserveScratch` and `ResizeRecord` run once,
//     `LabelPose` afterwards only writes into them.

#include "nosp/Core.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/GradientCellLayout.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/PartitionerBucket.hpp"

#include <array>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

/// Everything the collection run is parameterised by. Stored in the manifest so
/// a later reader can recompute a cost without recollecting: only raw counts are
/// persisted, never a cost.
struct GradientConfig {
    /// Depth levels: camera distance shells as a multiple of the mesh auto-fit
    /// radius. The shell index IS the dataset's `depthLevel`.
    std::vector<float> radiusScales{ 0.4f, 0.6f, 1.0f, 2.0f, 4.0f, 8.0f };
    std::uint32_t directions = 512;      ///< Poses per shell (relaxed Fibonacci)
    std::vector<float> lookOffsetsDeg{ 0.0f };
    std::uint32_t lookAzimuths = 4;      ///< Azimuths per non-zero look offset
    std::uint32_t rays = 32;             ///< M; each pose uses an M x M ray grid

    float aspect = 1.0f;
    float nearDist = 1e-3f;
    float farDist = 1e3f;

    /// Cost weights. Ray: Ct*nodeTests + Ci*triTests (TraversalKernel defaults).
    /// Culling: Cn*nodeTests + Co*objectTests.
    double ct = 1.0, ci = 1.2, cn = 1.0, co = 1.0;

    std::uint64_t seed = 1337;           ///< Framework relaxation seed

    /// View-depth range the frustum cells slice (`LayoutFrame::sliceNear/Far`).
    /// Sphere: the bounding sphere's entry and exit along the view axis -- never
    /// wrong, but it spans empty depth (bunny: the mesh fills a median 72 % of it,
    /// findings 6.48); the default every recorded collection used. Exact: the
    /// min / max vertex depth along the view axis (idea 25).
    enum class SliceRange : std::uint8_t { Sphere, Exact };
    SliceRange sliceRange = SliceRange::Sphere;
};

/// Raw counters for one (pose, cell, slot). Stored raw, so the weight ratios can
/// be swept later without recollecting anything.
struct CellCounts {
    std::uint64_t rayNodeTests = 0;
    std::uint64_t rayTriTests = 0;
    std::uint64_t cullNodeTests = 0;
    std::uint64_t cullObjectTests = 0;
};

/// The label of one (pose, cell) under one workload.
struct CellLabel {
    std::uint16_t winner = 0;      ///< Slot index
    std::uint32_t tieMask = 0;     ///< Bit per slot within 0.1% of the winner
    float marginPct = 0.0f;        ///< Winner vs runner-up, percent
    double oracleCost = 0.0;       ///< The winner's cost, layout overhead included
};

/// One labeled pose. `counts` is `cells * slots` row-major
/// (`cell * slotCount + slot`); `ray` / `cull` have one entry per cell.
struct GradientPoseRecord {
    /// The pose, as the eye and the point it looks at. That pair reconstructs the
    /// camera completely, so nothing downstream needs a quaternion convention it
    /// might disagree about. Model 4's frozen 7-D `camera_pose` encoding (p + q,
    /// the same one Model 1 uses) is applied at training time from these two
    /// vectors; it is NOT stored here, because at this stage the pose is only
    /// needed to regenerate the view, never as a network input.
    Vector3 cameraPosition{};
    Vector3 cameraTarget{};
    float distance = 0.0f;
    std::uint8_t depthLevel = 0;
    std::uint8_t lookOffsetIdx = 0;
    std::uint16_t lookAzimuthIdx = 0;
    std::uint32_t poseId = 0;

    std::vector<CellCounts> counts;    ///< cells * slots
    std::vector<CellCounts> overhead;  ///< Per cell; slot-independent layout cost
    std::vector<CellLabel> ray;        ///< Per cell, W_ray
    std::vector<CellLabel> cull;       ///< Per cell, W_cull

    // ---- per-pose diagnostics (in memory and in the side tables; NOT part of
    // the records.bin layout, so older record files stay readable) ----------
    /// W_ray: segments traversed after a ray's first one (each re-tests the root).
    std::uint64_t rayRestarts = 0;
    /// W_cull: active cell queries after the pose's first one (each re-tests the root).
    std::uint64_t cullRestarts = 0;
    /// W_cull: visible ids already in the union when a later cell returned them.
    std::uint64_t duplicateVisible = 0;
    /// Union of the per-cell visible sets vs one query on `frame.full`.
    std::uint32_t unionVisible = 0;
    std::uint32_t fullVisible = 0;
    std::uint32_t unionMissing = 0;    ///< In the full-frustum set, absent from the union
    std::uint32_t unionExtra = 0;      ///< In the union, absent from the full-frustum set
    /// W_ray: traversed segments on which two slots returned different closest
    /// hits (must stay 0: every correct structure finds the same hit, which is
    /// what makes the front-to-back clamp slot-independent).
    std::uint32_t rayHitMismatches = 0;
};

/// Per-worker scratch, sized once. Nothing in `LabelPose` allocates after this.
struct GradientScratch {
    CountedScratch trace;
    CullScratch cull;
    std::vector<Ray> rays;             ///< M * M
    std::vector<CellSegment> segments; ///< CellCount()
    std::vector<CellFrustum> frusta;   ///< CellCount()
    std::vector<std::uint32_t> visible;///< At most ObjectBoxes().size()
    CullScratch unionCull;             ///< Union mailbox ONLY (never queried with)
    std::vector<std::uint32_t> unionIds;    ///< At most ObjectBoxes().size()
    std::vector<std::uint32_t> fullVisible; ///< At most ObjectBoxes().size()
};

/// Apply the dataset's LOOK-OFFSET dimension to a generated orbit pose: tilt the
/// view direction away from the mesh centre by `offsetDeg`, about an axis
/// perpendicular to it, chosen by `azimuthIdx` out of `azimuths` equally spaced
/// azimuths.
///
/// This exists because with look-at-centre poses the camera quaternion is a
/// function of the position, so it carries no information the position does not
/// already carry. Offsetting the look direction is what makes "orientation" a
/// real input, and its effect is MEASURED (a zero offset is the canonical set),
/// never assumed. `offsetDeg == 0` returns the camera unchanged, bit-for-bit.
[[nodiscard]] Camera3D ApplyLookOffset(const Camera3D& camera,
                                       float offsetDeg,
                                       std::uint32_t azimuthIdx,
                                       std::uint32_t azimuths) noexcept;

class PartitionerGradientLabeler {
public:
    /// \param domainTris the whole mesh (one domain: variant A has `DomainCount() == 1`).
    /// \param layout     must outlive this labeler.
    /// \param gcfg       ray-grid and camera parameters.
    PartitionerGradientLabeler(std::span<const Triangle> domainTris,
                               const GradientCellLayout& layout,
                               const PartitionConfig& partitionCfg,
                               std::span<const BucketSlotSpec> specs,
                               const GradientConfig& gcfg);

    /// Build the per-pose frame: camera + the ONE shared frustum extraction +
    /// the ray parameter range the layout may address.
    void MakeFrame(const Camera3D& camera, LayoutFrame& out) const noexcept;

    /// Deterministic M x M ray grid over the frame, matching the frustum's own
    /// geometry as extracted by `MakeFrustumFromCamera` with this labeler's
    /// aspect. Writes `m * m` rays into \p out; no allocation.
    void BuildRayGrid(const LayoutFrame& frame, std::uint32_t m,
                      std::span<Ray> out) const noexcept;

    /// Reserve every buffer this labeler needs. Call once before labeling.
    void ReserveScratch(GradientScratch& scratch) const;

    /// Size a record's vectors for `CellCount()` / `SlotCount()`. Call once per
    /// record before handing it to `LabelPose`.
    void ResizeRecord(GradientPoseRecord& record) const;

    /// Count one pose for every cell and every slot, under both workloads, then
    /// fill `record.ray` / `record.cull` with the per-cell winners.
    /// `record`, `scratch` and `frame` must already be sized/valid; NO allocation
    /// happens here after the first call.
    void LabelPose(const LayoutFrame& frame,
                   std::uint8_t depthLevel,
                   std::uint8_t lookOffsetIdx,
                   std::uint16_t lookAzimuthIdx,
                   std::uint32_t poseId,
                   GradientPoseRecord& record,
                   GradientScratch& scratch) const;

    [[nodiscard]] const PartitionerBucket& Bucket() const noexcept { return bucket_; }
    [[nodiscard]] std::uint32_t CellCount() const noexcept { return layout_.CellCount(); }
    [[nodiscard]] std::uint32_t SlotCount() const noexcept { return bucket_.Size(); }
    [[nodiscard]] const GradientConfig& Config() const noexcept { return gcfg_; }

    /// Ray cost of one cell/slot count block, weights included.
    [[nodiscard]] double RayCost(const CellCounts& counts,
                                 const CellCounts& overhead) const noexcept;
    /// Culling cost of one cell/slot count block, weights included.
    [[nodiscard]] double CullCost(const CellCounts& counts,
                                  const CellCounts& overhead) const noexcept;

private:
    const GradientCellLayout& layout_;
    GradientConfig gcfg_;
    PartitionerBucket bucket_;
    /// Own copy of the domain's triangles: the counted ray kernel needs the
    /// triangle soup on every trace, and a bucket that stored a caller span could
    /// be left dangling. 4968 triangles is ~180 KB, paid once.
    std::vector<Triangle> triangles_;
    std::vector<std::uint32_t> cellDomain_; ///< cell -> domain
    /// Bounding sphere of the domain (AABB centre, farthest vertex), for the
    /// frame's slice range. Computed once in the constructor.
    Vector3 sceneCenter_{};
    float sceneRadius_ = 0.0f;
    /// True when every slot has a tree, which the repeat-work bookkeeping needs
    /// (it moves one test from EVERY slot of a cell).
    bool allSlotsHaveTrees_ = false;
};

} // namespace nosp::spatial
