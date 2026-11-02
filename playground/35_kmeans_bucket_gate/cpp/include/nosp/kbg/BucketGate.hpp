#pragma once
// k-means Bucket Gate (idea 35), Stage 1 Item 7: the allocation-free decision for one bucket.
//
// Extract + scale the features, find the nearest centroid. distance > radius -> T2 with outsideRadius = true, so unseen
// geometry defaults to asking the model. Otherwise the cluster's tier applies. T0 and T1 set
// params = dsb::FromCandidateIndex(candidateId); T2 leaves params at its default (Model D supplies them).
#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/kbg/KbgFile.hpp"

#include <cstdint>
#include <span>

namespace nosp::kbg {

struct GateDecision {
    Tier tier = Tier::RunModel;
    std::uint32_t cluster = 0;
    double distance = 0;
    bool outsideRadius = false;
    dsb::DirectionalBuildParams params{};
};

class BucketGate {
public:
    /// Precondition: the model has at least one centroid and clusters.size() == centroids.size() (LoadKbg guarantees it).
    explicit BucketGate(KbgModel model);
    void Decide(std::span<const float, dsb::kDescriptorV1Dims> descriptor, GateDecision& out) const noexcept;   // zero alloc
    [[nodiscard]] const KbgModel& Model() const noexcept { return model_; }

private:
    KbgModel model_;
};

} // namespace nosp::kbg
