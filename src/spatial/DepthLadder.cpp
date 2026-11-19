// DepthLadder: see DepthLadder.hpp for the contract.

#include "nosp/spatial/DepthLadder.hpp"

#include <algorithm>
#include <cstring>
#include <initializer_list>
#include <stdexcept>
#include <utility>

namespace nosp::spatial {
namespace {

constexpr std::size_t kGridLevelDefault = 4;
constexpr std::size_t kFanOutDefault = 8;

std::uint16_t NearestRung(const std::vector<DepthRung>& rungs, std::size_t wanted) {
    std::uint16_t best = 0;
    std::size_t bestDist = static_cast<std::size_t>(-1);
    for (std::size_t i = 0; i < rungs.size(); ++i) {
        const std::size_t v = rungs[i].requested;
        const std::size_t d = (v > wanted) ? (v - wanted) : (wanted - v);
        if (d < bestDist) { // ties keep the shallower rung
            bestDist = d;
            best = static_cast<std::uint16_t>(i);
        }
    }
    return best;
}

EntrantLadder Make(EntrantId id, DepthKnob knob, std::initializer_list<std::uint16_t> values,
                   std::size_t defaultValue) {
    EntrantLadder l;
    l.entrantId = static_cast<std::uint16_t>(id);
    l.knob = knob;
    for (std::uint16_t v : values) {
        DepthRung r;
        r.requested = v;
        l.rungs.push_back(r);
    }
    l.defaultRung = NearestRung(l.rungs, defaultValue);
    return l;
}

EntrantLadder MakeNone(EntrantId id, std::string reason) {
    EntrantLadder l;
    l.entrantId = static_cast<std::uint16_t>(id);
    l.knob = DepthKnob::None;
    l.reason = std::move(reason);
    l.rungs.push_back(DepthRung{});
    l.defaultRung = 0;
    return l;
}

} // namespace

std::string_view DepthKnobName(DepthKnob knob) noexcept {
    switch (knob) {
        case DepthKnob::None: return "none";
        case DepthKnob::MaxDepth: return "max-depth";
        case DepthKnob::FanOut: return "fan-out";
        case DepthKnob::GridLevel: return "grid-level";
    }
    return "unknown";
}

std::uint32_t EntrantLadder::SlotRungCount() const noexcept {
    std::uint32_t n = 0;
    for (const DepthRung& r : rungs) {
        if (!r.collapsedIntoPrevious) ++n;
    }
    return n;
}

std::vector<EntrantLadder> DefaultLadders(const PartitionConfig& cfg) {
    const std::size_t d = cfg.maxDepth;
    std::vector<EntrantLadder> out(kEntrantCount);
    const auto put = [&out](EntrantLadder l) {
        const std::size_t idx = l.entrantId;
        out[idx] = std::move(l);
    };

    put(MakeNone(EntrantId::BruteForce, "linear scan: no hierarchy, so no depth knob"));
    put(Make(EntrantId::BvhIndex, DepthKnob::MaxDepth, { 4, 6, 8, 10, 12, 16, 24, 32, 48 }, d));
    put(Make(EntrantId::TinyBvh, DepthKnob::MaxDepth, { 4, 6, 8, 10, 12, 16, 24, 32, 48 }, d));
    put(Make(EntrantId::FlatBvhSah, DepthKnob::MaxDepth, { 4, 6, 8, 10, 12, 16, 24, 32, 48 }, d));
    put(Make(EntrantId::Octree, DepthKnob::MaxDepth, { 2, 3, 4, 5, 6, 7, 8 }, d));
    put(Make(EntrantId::UniformGrid, DepthKnob::GridLevel, { 1, 2, 3, 4, 5, 6, 7 },
             kGridLevelDefault));
    put(Make(EntrantId::KdTree, DepthKnob::MaxDepth, { 4, 6, 8, 10, 12, 16, 24 }, d));
    put(Make(EntrantId::RTree, DepthKnob::FanOut, { 4, 8, 16, 32 }, kFanOutDefault));
    put(Make(EntrantId::PcaOriented, DepthKnob::MaxDepth, { 4, 6, 8, 10, 12, 16 }, d));
    put(MakeNone(EntrantId::NospOracle, "view-dependent root plane built per pose, never cached"));
    put(MakeNone(EntrantId::Quadtree, "2-D structure; not applicable to the 3-D workloads"));

    // Entrants the exporters cannot reach today: say so on the ladder itself.
    for (EntrantLadder& l : out) {
        if (l.knob == DepthKnob::None) continue;
        if (l.entrantId == static_cast<std::uint16_t>(EntrantId::FlatBvhSah) ||
            l.entrantId == static_cast<std::uint16_t>(EntrantId::PcaOriented)) {
            continue;
        }
        l.exportNote = "exporter is Uncounted today: rungs stay unmeasured until it exports";
    }
    return out;
}

PartitionConfig ApplyRung(const PartitionConfig& cfg, const EntrantLadder& ladder,
                          std::uint16_t rung) {
    if (rung >= ladder.rungs.size()) throw std::out_of_range("ApplyRung: rung out of range");
    PartitionConfig out = cfg;
    if (ladder.knob == DepthKnob::MaxDepth) out.maxDepth = ladder.rungs[rung].requested;
    return out;
}

ExportInputs ApplyRung(const ExportInputs& base, const EntrantLadder& ladder, std::uint16_t rung) {
    if (rung >= ladder.rungs.size()) throw std::out_of_range("ApplyRung: rung out of range");
    ExportInputs out = base;
    if (ladder.knob == DepthKnob::MaxDepth) out.maxDepth = ladder.rungs[rung].requested;
    return out;
}

std::uint32_t MeasuredEffectiveDepth(const CountedTree& tree) {
    if (tree.nodes.empty()) return 0;
    std::uint32_t deepest = 0;
    std::vector<std::pair<std::uint32_t, std::uint32_t>> stack;
    stack.emplace_back(0u, 0u);
    while (!stack.empty()) {
        const auto [idx, depth] = stack.back();
        stack.pop_back();
        if (idx >= tree.nodes.size()) continue;
        const CountedNode& node = tree.nodes[idx];
        if (node.childCount == 0) {
            deepest = std::max(deepest, depth);
            continue;
        }
        for (std::uint32_t k = 0; k < node.childCount; ++k) {
            stack.emplace_back(node.firstChild + k, depth + 1);
        }
    }
    return deepest;
}

bool CountedTreesIdentical(const CountedTree& a, const CountedTree& b) noexcept {
    if (a.nodes.size() != b.nodes.size() || a.primIndices != b.primIndices ||
        a.maxChildren != b.maxChildren || a.maxDepth != b.maxDepth) {
        return false;
    }
    for (std::size_t i = 0; i < a.nodes.size(); ++i) {
        const CountedNode& x = a.nodes[i];
        const CountedNode& y = b.nodes[i];
        if (std::memcmp(&x.box, &y.box, sizeof(x.box)) != 0 || x.firstChild != y.firstChild ||
            x.childCount != y.childCount || x.axis != y.axis || x.firstPrim != y.firstPrim ||
            x.primCount != y.primCount) {
            return false;
        }
    }
    return true;
}

void ApplyMeasurements(EntrantLadder& ladder, std::span<const CountedTree* const> trees) {
    const CountedTree* previous = nullptr;
    for (std::size_t i = 0; i < ladder.rungs.size(); ++i) {
        DepthRung& rung = ladder.rungs[i];
        const CountedTree* tree = (i < trees.size()) ? trees[i] : nullptr;
        rung.measured = (tree != nullptr);
        rung.collapsedIntoPrevious = false;
        rung.effectiveDepth = 0;
        if (tree == nullptr) {
            previous = nullptr;
            continue;
        }
        rung.effectiveDepth = static_cast<std::uint16_t>(MeasuredEffectiveDepth(*tree));
        if (previous != nullptr && CountedTreesIdentical(*previous, *tree)) {
            rung.collapsedIntoPrevious = true;
        }
        previous = tree;
    }
}

ExportResult BuildRungTree(const EntrantLadder& ladder, std::uint16_t rung,
                           const ExportInputs& base, CountedTree& out) {
    return BuildCountedEntrant(ladder.entrantId, ApplyRung(base, ladder, rung), out);
}

std::uint32_t MeasureLadder(EntrantLadder& ladder, const ExportInputs& base) {
    std::vector<CountedTree> built(ladder.rungs.size());
    std::vector<const CountedTree*> ptrs(ladder.rungs.size(), nullptr);
    std::uint32_t ok = 0;
    std::string firstReason;
    for (std::size_t i = 0; i < ladder.rungs.size(); ++i) {
        const ExportResult r = BuildRungTree(ladder, static_cast<std::uint16_t>(i), base, built[i]);
        if (r.ok()) {
            ptrs[i] = &built[i];
            ++ok;
        } else if (firstReason.empty()) {
            firstReason = r.reason;
        }
    }
    ApplyMeasurements(ladder, ptrs);
    ladder.exportNote = (ok == ladder.rungs.size()) ? std::string() : firstReason;
    return ok;
}

LadderExtension ExtendLadderAtBoundary(EntrantLadder& ladder, std::span<const double> winShare,
                                       double thresholdFraction) {
    LadderExtension ext;
    if (ladder.knob == DepthKnob::None || ladder.rungs.size() < 2 ||
        winShare.size() != ladder.rungs.size()) {
        return ext;
    }

    std::uint32_t lo = 1, hi = 64;
    const std::uint32_t first = ladder.rungs.front().requested;
    const std::uint32_t last = ladder.rungs.back().requested;
    std::uint32_t below = first, above = last;
    switch (ladder.knob) {
        case DepthKnob::MaxDepth:
            lo = 1;
            hi = 64;
            below = std::max(lo, first / 2);
            above = std::min(hi, last + std::max<std::uint32_t>(1, last / 2));
            break;
        case DepthKnob::FanOut:
            lo = 2;
            hi = 256;
            below = std::max(lo, first / 2);
            above = std::min(hi, last * 2);
            break;
        case DepthKnob::GridLevel:
            lo = 1;
            hi = 10;
            below = (first > lo) ? first - 1 : first;
            above = std::min(hi, last + 1);
            break;
        case DepthKnob::None: return ext;
    }

    const bool wantHigh = winShare.back() > thresholdFraction && above > last;
    const bool wantLow = winShare.front() > thresholdFraction && below < first;
    if (wantHigh) {
        DepthRung r;
        r.requested = static_cast<std::uint16_t>(above);
        ladder.rungs.push_back(r);
        ext.extendedHigh = true;
    }
    if (wantLow) {
        DepthRung r;
        r.requested = static_cast<std::uint16_t>(below);
        ladder.rungs.insert(ladder.rungs.begin(), r);
        ladder.defaultRung = static_cast<std::uint16_t>(ladder.defaultRung + 1);
        ext.extendedLow = true;
    }
    if (ext.Any()) {
        // Old measurements no longer line up with the new neighbours: re-measure.
        for (DepthRung& r : ladder.rungs) {
            r.measured = false;
            r.collapsedIntoPrevious = false;
            r.effectiveDepth = 0;
        }
    }
    return ext;
}

} // namespace nosp::spatial
