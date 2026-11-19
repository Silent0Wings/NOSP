// k-means Bucket Gate (idea 35), Stage 1 Item 7: the allocation-free decision for one bucket.
#include "nosp/kbg/BucketGate.hpp"

#include "nosp/kbg/KMeans.hpp"

#include <utility>

namespace nosp::kbg {

BucketGate::BucketGate(KbgModel model) : model_(std::move(model)) {}

void BucketGate::Decide(std::span<const float, dsb::kDescriptorV1Dims> descriptor, GateDecision& out) const noexcept {
    out = GateDecision{};

    GateFeatures f = ExtractFeatures(descriptor);
    model_.scaler.Apply(f);
    double dist = 0.0;
    const std::uint32_t c = NearestCentroid(model_.centroids, f, dist);
    out.cluster = c;
    out.distance = dist;

    const ClusterRecord& rec = model_.clusters[c];
    if (dist > rec.radius) {
        out.tier = Tier::RunModel;
        out.outsideRadius = true;
        return;
    }
    out.tier = rec.tier;
    if (rec.tier == Tier::ReuseStatic) {
        out.params = dsb::FromCandidateIndex(kStaticCandidateId);
    } else if (rec.tier == Tier::CentroidParams) {
        out.params = dsb::FromCandidateIndex(rec.candidateId);
    }
}

} // namespace nosp::kbg
