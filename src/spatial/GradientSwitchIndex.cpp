#include "nosp/spatial/GradientSwitchIndex.hpp"

#include <stdexcept>
#include <utility>

namespace nosp::spatial {

namespace {

// Validates BEFORE the controller member is constructed (it reads the predictor).
neural::StructurePredictor& CheckedPredictor(const PartitionerBucket& bucket,
                                             const std::unique_ptr<neural::StructurePredictor>& predictor) {
    if (bucket.Size() == 0) {
        throw std::invalid_argument("GradientSwitchIndex: bucket has no Ok slot");
    }
    if (!predictor) {
        throw std::invalid_argument("GradientSwitchIndex: predictor is null");
    }
    if (predictor->CellCount() != 1) {
        throw std::invalid_argument("GradientSwitchIndex: only single-cell (whole-view) predictors are supported");
    }
    return *predictor;
}

} // namespace

GradientSwitchIndex::GradientSwitchIndex(PartitionerBucket bucket,
                                         std::unique_ptr<neural::StructurePredictor> predictor,
                                         const neural::SwitchConfig& config)
    : bucket_(std::move(bucket)),
      predictor_(std::move(predictor)),
      controller_(CheckedPredictor(bucket_, predictor_), bucket_.Size(), config) {
    const auto trees = bucket_.Trees();
    scratch_.resize(trees.size());
    for (std::size_t s = 0; s < trees.size(); ++s) {
        scratch_[s].Reserve(trees[s], bucket_.ObjectBoxes().size());
    }
    visibleIds_.assign(bucket_.ObjectBoxes().size(), 0u);
}

bool GradientSwitchIndex::SetView(const Camera3D& camera, std::uint8_t depthLevel) noexcept {
    return controller_.Update(camera, depthLevel) != 0;
}

void GradientSwitchIndex::QuerySlot(std::uint16_t slot, const Frustum& frustum,
                                    std::vector<std::size_t>& visibleOutput) const {
    visibleOutput.clear();
    const CountedTree* tree = bucket_.Tree(slot);
    if (!tree) return;
    std::uint32_t count = 0;
    QueryCountedTree<false>(*tree, bucket_.ObjectBoxes(), frustum, scratch_[slot], visibleIds_, count);
    for (std::uint32_t i = 0; i < count; ++i) visibleOutput.push_back(visibleIds_[i]);
}

void GradientSwitchIndex::Build(std::span<const BoundingBox>) {
    // Intentionally a no-op: see the header. The bucket was built from triangles.
}

void GradientSwitchIndex::Update(std::size_t, const BoundingBox&) {
    // Static bucket: nothing to update.
}

void GradientSwitchIndex::Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const {
    QuerySlot(ActiveSlot(), frustum, visibleOutput);
}

std::size_t GradientSwitchIndex::MemoryUsage() const {
    std::size_t bytes = bucket_.TotalMemoryBytes() + visibleIds_.capacity() * sizeof(std::uint32_t);
    for (const CullScratch& s : scratch_) {
        bytes += s.stack.capacity() * sizeof(std::uint32_t) + s.stamp.capacity() * sizeof(std::uint32_t);
    }
    return bytes;
}

const char* GradientSwitchIndex::Name() const noexcept {
    return "GradientSwitch";
}

} // namespace nosp::spatial
