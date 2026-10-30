#include "nosp/neural/AlgoDepthDecoder.hpp"

#include <cmath>
#include <limits>
#include <stdexcept>
#include <utility>

namespace nosp::neural {

namespace {

constexpr double kNegInf = -std::numeric_limits<double>::infinity();

double Clean(float v) noexcept { return std::isfinite(v) ? static_cast<double>(v) : kNegInf; }

/// log(sum(exp(x))) over cleaned values; -inf when nothing is finite.
double LogSumExp(std::span<const float> x) noexcept {
    double m = kNegInf;
    for (float v : x) m = std::fmax(m, Clean(v));
    if (!std::isfinite(m)) return kNegInf;
    double s = 0.0;
    for (float v : x) s += std::exp(Clean(v) - m);
    return m + std::log(s);
}

} // namespace

AlgoDepthDecoder::AlgoDepthDecoder(AlgoDepthLayout layout, std::span<const std::uint16_t> cachedSlots)
    : layout_(std::move(layout)) {
    if (layout_.cellCount == 0 || layout_.entrantCount == 0 || layout_.rungMax == 0)
        throw std::invalid_argument("AlgoDepthDecoder: zero cells, entrants or rungs");
    const std::size_t pairs = static_cast<std::size_t>(layout_.entrantCount) * layout_.rungMax;
    if (layout_.slotOf.size() != pairs)
        throw std::invalid_argument("AlgoDepthDecoder: slotOf size != entrants * rungMax");

    std::int32_t maxSlot = -1;
    for (std::int32_t s : layout_.slotOf) maxSlot = s > maxSlot ? s : maxSlot;
    // Slots are reported as uint16_t: a larger id would be truncated, not decoded.
    if (maxSlot > 0xFFFF) throw std::invalid_argument("AlgoDepthDecoder: slot id above 65535");
    // pair index per slot (-1 when absent); also catches one slot used by two pairs
    std::vector<std::int32_t> pairOfSlot(static_cast<std::size_t>(maxSlot + 1), -1);
    for (std::size_t i = 0; i < pairs; ++i) {
        const std::int32_t s = layout_.slotOf[i];
        if (s < 0) continue;
        if (pairOfSlot[static_cast<std::size_t>(s)] >= 0)
            throw std::invalid_argument("AlgoDepthDecoder: a slot appears twice in the ladder table");
        pairOfSlot[static_cast<std::size_t>(s)] = static_cast<std::int32_t>(i);
    }

    cachedPair_.assign(pairs, 0);
    if (cachedSlots.empty()) {
        for (std::size_t i = 0; i < pairs; ++i) cachedPair_[i] = layout_.slotOf[i] >= 0 ? 1 : 0;
    } else {
        for (std::uint16_t s : cachedSlots) {
            if (s >= pairOfSlot.size() || pairOfSlot[s] < 0)
                throw std::invalid_argument("AlgoDepthDecoder: cached slot is not in the ladder table");
            cachedPair_[static_cast<std::size_t>(pairOfSlot[s])] = 1;
        }
    }
}

AlgoDepthDecoded AlgoDepthDecoder::DecodeCell(std::span<const float> algorithmLogits,
                                              std::span<const float> rungLogits) const noexcept {
    AlgoDepthDecoded out;
    const std::uint32_t E = layout_.entrantCount;
    const std::uint32_t R = layout_.rungMax;
    if (algorithmLogits.size() != E || rungLogits.size() != static_cast<std::size_t>(E) * R) return out;

    // 1. plain argmax decode (ties to the lowest index, non-finite = -inf)
    std::uint32_t bestV = 0;
    double bestA = kNegInf;
    for (std::uint32_t v = 0; v < E; ++v) {
        const double a = Clean(algorithmLogits[v]);
        if (a > bestA) { bestA = a; bestV = v; }
    }
    if (std::isfinite(bestA)) {
        const auto row = rungLogits.subspan(static_cast<std::size_t>(bestV) * R, R);
        std::uint32_t bestR = 0;
        double bestL = kNegInf;
        for (std::uint32_t r = 0; r < R; ++r) {
            const double l = Clean(row[r]);
            if (l > bestL) { bestL = l; bestR = r; }
        }
        if (std::isfinite(bestL) && cachedPair_[static_cast<std::size_t>(bestV) * R + bestR]) {
            out.valid = true;
            out.entrant = bestV;
            out.rung = bestR;
            out.slot = static_cast<std::uint16_t>(layout_.slotOf[static_cast<std::size_t>(bestV) * R + bestR]);
            return out;
        }
    }

    // 2. fallback: the cached pair with the highest joint log-probability
    out.uncached = true;
    const double lseA = LogSumExp(algorithmLogits);
    double bestJ = kNegInf;
    bool found = false;
    for (std::uint32_t v = 0; v < E; ++v) {
        const double a = Clean(algorithmLogits[v]);
        if (!std::isfinite(a)) continue;
        const auto row = rungLogits.subspan(static_cast<std::size_t>(v) * R, R);
        const double lseR = LogSumExp(row);
        if (!std::isfinite(lseR)) continue;
        for (std::uint32_t r = 0; r < R; ++r) {
            if (!cachedPair_[static_cast<std::size_t>(v) * R + r]) continue;
            const double l = Clean(row[r]);
            if (!std::isfinite(l)) continue;
            const double joint = (a - lseA) + (l - lseR);
            if (!found || joint > bestJ) { // strict: ties keep the lowest (v, r)
                found = true;
                bestJ = joint;
                out.entrant = v;
                out.rung = r;
            }
        }
    }
    if (found) {
        out.valid = true;
        out.slot = static_cast<std::uint16_t>(layout_.slotOf[static_cast<std::size_t>(out.entrant) * R + out.rung]);
    }
    return out;
}

std::uint32_t AlgoDepthDecoder::DecodeAll(std::span<const float> algorithmLogits,
                                          std::span<const float> rungLogits,
                                          std::span<std::uint16_t> slotsOut) const noexcept {
    const std::size_t E = layout_.entrantCount, R = layout_.rungMax, C = layout_.cellCount;
    if (algorithmLogits.size() != C * E || rungLogits.size() != C * E * R || slotsOut.size() != C) return 0;
    std::uint32_t uncached = 0;
    for (std::size_t c = 0; c < C; ++c) {
        const AlgoDepthDecoded d =
            DecodeCell(algorithmLogits.subspan(c * E, E), rungLogits.subspan(c * E * R, E * R));
        if (d.uncached) ++uncached;
        if (d.valid) slotsOut[c] = d.slot;
    }
    return uncached;
}

} // namespace nosp::neural
