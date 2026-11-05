// Per-Instance View Bucket (idea 37), Stage 2 Item 3: selection policies and the group-by.
#include "nosp/pivb/VariantSelector.hpp"

#include "nosp/pivb/SharedBucket.hpp"

#include <random>

namespace nosp::pivb {

std::uint8_t NearestVariant(const ViewAxes& axes, Vector3 v) noexcept {
    std::uint8_t best = 0;
    float bestDot = Vector3DotProduct(v, axes.normals[0]);
    for (std::uint32_t k = 1; k < kVariantCount; ++k) {
        const float d = Vector3DotProduct(v, axes.normals[k]);
        if (d > bestDot) {   // strict: ties keep the lowest id
            bestDot = d;
            best = static_cast<std::uint8_t>(k);
        }
    }
    return best;
}

void SelectVariants(SelectPolicy policy, Vector3 cameraPos, const SelectorConfig& cfg, std::span<InstanceRef> instances,
                    SelectTelemetry& telemetry) noexcept {
    for (InstanceRef& inst : instances) {
        ++telemetry.evaluated;
        if (inst.bucket == nullptr) continue;
        const SharedBucket& bucket = *inst.bucket;
        const std::uint8_t before = inst.activeVariant;
        std::uint8_t next = before;
        if (policy == SelectPolicy::BestSingle) {
            next = bucket.bestSingleVariant;
        } else if (policy == SelectPolicy::RandomFixed && before != kUnassigned) {
            next = before;
        } else {
            Vector3 v{};
            if (!LocalViewDirection(inst, cameraPos, v)) {
                if (before == kUnassigned) next = 0;
            } else {
                const std::uint8_t nearest = NearestVariant(bucket.axes, v);
                if (before == kUnassigned) {
                    next = nearest;
                } else {
                    const float dotActive = Vector3DotProduct(v, bucket.axes.normals[before]);
                    switch (policy) {
                        case SelectPolicy::Hysteresis:
                            if (Vector3DotProduct(v, bucket.axes.normals[nearest]) - dotActive > cfg.hysteresisDot) {
                                next = nearest;
                            }
                            break;
                        case SelectPolicy::KeepCone:
                            if (!(dotActive >= bucket.cosKeep[before])) next = nearest;
                            break;
                        default:
                            next = nearest;
                            break;
                    }
                }
            }
        }
        if (next != before) {
            if (before == kUnassigned) ++telemetry.assigned;
            else ++telemetry.flips;
            inst.activeVariant = next;
        }
    }
}

void ResetSelection(std::span<InstanceRef> instances) noexcept {
    for (InstanceRef& inst : instances) inst.activeVariant = kUnassigned;
}

void AssignRandomFixed(std::span<InstanceRef> instances, std::uint64_t seed) noexcept {
    std::mt19937_64 rng(seed);
    for (InstanceRef& inst : instances) inst.activeVariant = static_cast<std::uint8_t>(rng() % kVariantCount);
}

void GroupByVariant(std::span<const InstanceRef> instances, VariantGroups& groups) noexcept {
    std::array<std::uint32_t, kVariantCount> counts{};
    std::uint32_t total = 0;
    for (const InstanceRef& inst : instances) {
        if (inst.activeVariant < kVariantCount) {
            ++counts[inst.activeVariant];
            ++total;
        }
    }
    groups.nonEmpty = 0;
    groups.offsets[0] = 0;
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        groups.offsets[k + 1] = groups.offsets[k] + counts[k];
        if (counts[k] > 0) ++groups.nonEmpty;
    }
    groups.order.resize(total);   // within the reserved capacity
    std::array<std::uint32_t, kVariantCount> next{};
    for (std::uint32_t k = 0; k < kVariantCount; ++k) next[k] = groups.offsets[k];
    for (std::uint32_t i = 0; i < instances.size(); ++i) {
        const std::uint8_t k = instances[i].activeVariant;
        if (k < kVariantCount) groups.order[next[k]++] = i;
    }
}

} // namespace nosp::pivb
