#pragma once

// GradientSwitchIndex — a SpatialIndex over a PartitionerBucket whose active
// structure is chosen per view by a StructureSwitchController
// (plan_partitioner_gradient.md Stage 1 Item 8).
//
// All structures are built once (PartitionerBucket). `SetView` feeds the camera
// and depth level to the controller; `Query` runs the counted frustum kernel on
// the ACTIVE slot's tree. Switching is an index swap inside the controller:
// nothing is rebuilt and nothing allocates after construction.
//
// Scope: single-cell layouts only (variant A, whole view). The constructor
// refuses a predictor with CellCount() != 1; per-cell dispatch (variants B and
// C) needs the layout's sub-frusta and the union dedup and is a separate piece.
//
// Differences from the static backends that follow from "built from triangles":
//   * `Build(boxes)` cannot build a bucket (the exporters need triangles) and is
//     a NO-OP; the object set is whatever the bucket was built over. Build the
//     bucket with `PartitionerBucket::Build` and hand it to the constructor.
//   * `Update(id, bounds)` is a no-op: the bucket is static.
//   * Query ids are the bucket's object ids (triangle order), identical to the
//     oracle over `bucket.ObjectBoxes()`.

#include "nosp/neural/StructureSwitchController.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/PartitionerBucket.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <cstdint>
#include <memory>
#include <vector>

namespace nosp::spatial {

class GradientSwitchIndex final : public SpatialIndex {
public:
    /// \throws std::invalid_argument for an empty bucket (no `Ok` slot), a null
    ///         predictor, a predictor with CellCount() != 1, or a predictor
    ///         whose slot count differs from `bucket.Size()`.
    GradientSwitchIndex(PartitionerBucket bucket,
                        std::unique_ptr<neural::StructurePredictor> predictor,
                        const neural::SwitchConfig& config = {});

    GradientSwitchIndex(const GradientSwitchIndex&) = delete;
    GradientSwitchIndex& operator=(const GradientSwitchIndex&) = delete;

    /// Per-frame hook: runs the controller. Returns true when the active slot
    /// changed on this call. Allocation-free.
    bool SetView(const Camera3D& camera, std::uint8_t depthLevel) noexcept;

    [[nodiscard]] std::uint16_t ActiveSlot() const noexcept { return controller_.ActiveSlots()[0]; }
    [[nodiscard]] const neural::StructureSwitchController& Controller() const noexcept { return controller_; }
    [[nodiscard]] const PartitionerBucket& Bucket() const noexcept { return bucket_; }

    /// Query one explicit slot regardless of the controller (used for per-slot
    /// parity tests and oracle sweeps). Output is ascending. An out-of-range slot
    /// yields an empty result.
    void QuerySlot(std::uint16_t slot, const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const;

    // SpatialIndex
    void Build(std::span<const BoundingBox> objects) override;
    void Update(std::size_t id, const BoundingBox& bounds) override;
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override;
    [[nodiscard]] std::size_t MemoryUsage() const override;
    [[nodiscard]] const char* Name() const noexcept override;

private:
    PartitionerBucket bucket_;
    std::unique_ptr<neural::StructurePredictor> predictor_; // declared before controller_: it must outlive it
    neural::StructureSwitchController controller_;
    // Query scratch, mutated by const queries like the other backends (a
    // concurrent Query on one index races; use one index per thread).
    mutable std::vector<CullScratch> scratch_;           // one per slot
    mutable std::vector<std::uint32_t> visibleIds_;      // object-count capacity
};

} // namespace nosp::spatial
