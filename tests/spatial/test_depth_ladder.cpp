// Tests for nosp::spatial::DepthLadder (backlog partitioner-gradient-algorithm-depth,
// sub-task depth-ladders; plan HTP rows default_rung_equals_phase1,
// knob_changes_effective_depth, no_knob_reported).
//
// The mesh is a deterministic synthetic triangle soup (fixed LCG, no assets), so
// the test measures the ladders and the Phase 1 equality on a mesh that is the
// same on every machine. The bunny run is the labeler's job, not this unit's.

#include "nosp/spatial/DepthLadder.hpp"
#include "nosp/spatial/PartitionerBucket.hpp"

#include <cstdint>
#include <cstdio>
#include <stdexcept>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

struct Lcg {
    std::uint32_t s = 12345u;
    float Next() {
        s = s * 1664525u + 1013904223u;
        return static_cast<float>((s >> 8) & 0xFFFFu) / 65535.0f;
    }
};

std::vector<Triangle> SyntheticMesh(std::uint32_t count) {
    Lcg rng;
    std::vector<Triangle> tris;
    tris.reserve(count);
    for (std::uint32_t i = 0; i < count; ++i) {
        const Vector3 c = { rng.Next() * 10.0f, rng.Next() * 10.0f, rng.Next() * 10.0f };
        const auto jitter = [&rng, &c] {
            return Vector3{ c.x + (rng.Next() - 0.5f) * 0.4f, c.y + (rng.Next() - 0.5f) * 0.4f,
                            c.z + (rng.Next() - 0.5f) * 0.4f };
        };
        tris.push_back({ jitter(), jitter(), jitter() });
    }
    return tris;
}

const EntrantLadder& Find(const std::vector<EntrantLadder>& l, EntrantId id) {
    return l[static_cast<std::size_t>(id)];
}

void TestLadderTable() {
    const PartitionConfig cfg{};
    const std::vector<EntrantLadder> ladders = DefaultLadders(cfg);
    CHECK(ladders.size() == kEntrantCount);
    for (std::size_t i = 0; i < ladders.size(); ++i) {
        CHECK(ladders[i].entrantId == i);
        CHECK(!ladders[i].rungs.empty());
        CHECK(ladders[i].defaultRung < ladders[i].rungs.size());
        for (std::size_t r = 1; r < ladders[i].rungs.size(); ++r) {
            CHECK(ladders[i].rungs[r - 1].requested < ladders[i].rungs[r].requested);
        }
    }
    const EntrantLadder& sah = Find(ladders, EntrantId::FlatBvhSah);
    CHECK(sah.knob == DepthKnob::MaxDepth);
    CHECK(sah.rungs.size() == 9);
    CHECK(sah.rungs[sah.defaultRung].requested == cfg.maxDepth); // 12 is on the ladder
    CHECK(Find(ladders, EntrantId::Octree).rungs.size() == 7);
    CHECK(Find(ladders, EntrantId::KdTree).rungs.size() == 7);
    CHECK(Find(ladders, EntrantId::RTree).knob == DepthKnob::FanOut);
    CHECK(Find(ladders, EntrantId::RTree).rungs.size() == 4);
    CHECK(Find(ladders, EntrantId::PcaOriented).rungs.size() == 6);
    CHECK(Find(ladders, EntrantId::UniformGrid).knob == DepthKnob::GridLevel);
    CHECK(Find(ladders, EntrantId::UniformGrid).rungs.size() == 7);
}

// HTP N: an entrant without a knob has exactly one rung and a non-empty reason.
void TestNoKnobReported() {
    const std::vector<EntrantLadder> ladders = DefaultLadders(PartitionConfig{});
    for (const EntrantLadder& l : ladders) {
        if (l.knob == DepthKnob::None) {
            CHECK(l.rungs.size() == 1);
            CHECK(!l.reason.empty());
            CHECK(l.defaultRung == 0);
        } else {
            CHECK(l.reason.empty());
        }
    }
    CHECK(Find(ladders, EntrantId::BruteForce).knob == DepthKnob::None);
    CHECK(Find(ladders, EntrantId::NospOracle).knob == DepthKnob::None);
    CHECK(Find(ladders, EntrantId::Quadtree).knob == DepthKnob::None);
}

void TestApplyRung() {
    const PartitionConfig cfg{};
    const std::vector<EntrantLadder> ladders = DefaultLadders(cfg);
    const EntrantLadder& sah = Find(ladders, EntrantId::FlatBvhSah);
    CHECK(ApplyRung(cfg, sah, 0).maxDepth == 4);
    CHECK(ApplyRung(cfg, sah, 8).maxDepth == 48);
    CHECK(ApplyRung(cfg, sah, 8).bucketSize == cfg.bucketSize); // only the knob moves
    CHECK(ApplyRung(cfg, Find(ladders, EntrantId::UniformGrid), 2).maxDepth == cfg.maxDepth);
    bool threw = false;
    try {
        (void)ApplyRung(cfg, sah, 99);
    } catch (const std::out_of_range&) {
        threw = true;
    }
    CHECK(threw);
}

// HTP U: effective depth is non-decreasing over rungs and bounded by the request;
// identical consecutive builds collapse and are recorded.
void TestKnobChangesEffectiveDepth(const std::vector<Triangle>& tris) {
    std::vector<BoundingBox> boxes;
    ComputeTriangleBounds(tris, boxes);
    ExportInputs in{};
    in.triangles = tris;
    in.objectBoxes = boxes;

    std::vector<EntrantLadder> ladders = DefaultLadders(PartitionConfig{});
    bool sawCollapse = false;
    bool sawDistinctDepths = false;
    for (EntrantId id : { EntrantId::FlatBvhSah, EntrantId::PcaOriented }) {
        EntrantLadder& l = ladders[static_cast<std::size_t>(id)];
        const std::uint32_t built = MeasureLadder(l, in);
        CHECK(built == l.rungs.size());
        CHECK(l.exportNote.empty());
        for (std::size_t r = 0; r < l.rungs.size(); ++r) {
            CHECK(l.rungs[r].measured);
            CHECK(l.rungs[r].effectiveDepth <= l.rungs[r].requested);
            CHECK(l.rungs[r].effectiveDepth > 0);
            if (r > 0) {
                CHECK(l.rungs[r].effectiveDepth >= l.rungs[r - 1].effectiveDepth);
                // Collapse implies the same effective depth.
                if (l.rungs[r].collapsedIntoPrevious) {
                    CHECK(l.rungs[r].effectiveDepth == l.rungs[r - 1].effectiveDepth);
                    sawCollapse = true;
                }
                if (l.rungs[r].effectiveDepth != l.rungs[r - 1].effectiveDepth) sawDistinctDepths = true;
            }
        }
        CHECK(!l.rungs.front().collapsedIntoPrevious);
        CHECK(l.SlotRungCount() >= 1);
    }
    CHECK(sawDistinctDepths);
    std::printf("depth_ladder: collapse observed on synthetic mesh = %d\n", sawCollapse ? 1 : 0);

    // Unexportable entrants keep the ladder but claim nothing.
    EntrantLadder& octree = ladders[static_cast<std::size_t>(EntrantId::Octree)];
    CHECK(MeasureLadder(octree, in) == 0);
    for (const DepthRung& r : octree.rungs) CHECK(!r.measured);
    CHECK(!octree.exportNote.empty());

    // A knob-less entrant builds its single rung.
    EntrantLadder& brute = ladders[static_cast<std::size_t>(EntrantId::BruteForce)];
    CHECK(MeasureLadder(brute, in) == 1);
    CHECK(brute.rungs[0].effectiveDepth == 0); // one leaf
}

// Collapse detection on hand-built trees, independent of any backend.
void TestCollapseDetectionSynthetic() {
    CountedTree a;
    a.nodes.resize(3);
    a.nodes[0].childCount = 2;
    a.nodes[0].firstChild = 1;
    a.nodes[1].primCount = 1;
    a.nodes[2].firstPrim = 1;
    a.nodes[2].primCount = 1;
    a.primIndices = { 0, 1 };
    a.maxDepth = 1;
    CountedTree same = a;
    CountedTree deeper = a;
    deeper.nodes.resize(5);
    deeper.nodes[2].childCount = 2;
    deeper.nodes[2].firstChild = 3;
    deeper.nodes[2].primCount = 0;
    deeper.nodes[3].primCount = 1;
    deeper.nodes[4].firstPrim = 1;
    deeper.nodes[4].primCount = 1;
    deeper.maxDepth = 2;

    CHECK(MeasuredEffectiveDepth(a) == 1);
    CHECK(MeasuredEffectiveDepth(deeper) == 2);
    CHECK(CountedTreesIdentical(a, same));
    CHECK(!CountedTreesIdentical(a, deeper));

    EntrantLadder l;
    l.knob = DepthKnob::MaxDepth;
    l.rungs.resize(4);
    for (std::uint16_t i = 0; i < 4; ++i) l.rungs[i].requested = static_cast<std::uint16_t>(2 + i);
    const CountedTree* trees[4] = { &a, &same, &deeper, nullptr };
    ApplyMeasurements(l, trees);
    CHECK(!l.rungs[0].collapsedIntoPrevious);
    CHECK(l.rungs[1].collapsedIntoPrevious);
    CHECK(!l.rungs[2].collapsedIntoPrevious);
    CHECK(!l.rungs[3].measured);
    CHECK(l.rungs[2].effectiveDepth == 2);
    CHECK(l.SlotRungCount() == 3);
}

bool NodesEqual(const CountedTree& a, const CountedTree& b) {
    return CountedTreesIdentical(a, b);
}

// HTP G: the default rung of every exportable entrant is bit-identical to the
// Phase 1 bucket slot built from the same PartitionConfig.
void TestDefaultRungEqualsPhase1(const std::vector<Triangle>& tris) {
    const PartitionConfig cfg{};
    const std::vector<EntrantLadder> ladders = DefaultLadders(cfg);

    const BucketSlotSpec specs[] = {
        { static_cast<std::uint16_t>(EntrantId::BruteForce), 0, "bruteforce" },
        { static_cast<std::uint16_t>(EntrantId::FlatBvhSah), 0, "flatbvh-sah-default" },
        { static_cast<std::uint16_t>(EntrantId::PcaOriented), 0, "pca-oriented" },
    };
    const PartitionerBucket bucket = PartitionerBucket::Build(tris, specs, cfg);
    CHECK(bucket.Size() == 3);

    ExportInputs in{};
    in.triangles = tris;
    in.objectBoxes = bucket.ObjectBoxes();
    in.bucketSize = cfg.bucketSize;
    in.maxDepth = cfg.maxDepth;
    in.binCount = cfg.binCount;
    in.traversalCost = cfg.traversalCost;
    in.intersectionCost = cfg.intersectionCost;

    for (std::uint16_t slot = 0; slot < bucket.Size(); ++slot) {
        const EntrantLadder& l = ladders[bucket.EntrantIds()[slot]];
        CountedTree viaRung;
        const ExportResult r = BuildRungTree(l, l.defaultRung, in, viaRung);
        CHECK(r.ok());
        CHECK(NodesEqual(viaRung, *bucket.Tree(slot)));
        // Same through the PartitionConfig route, to prove ApplyRung(cfg) agrees.
        const PartitionConfig applied = ApplyRung(cfg, l, l.defaultRung);
        CHECK(applied.maxDepth == cfg.maxDepth);
    }

    // And a non-default rung must differ from the Phase 1 slot (the test can fail).
    const EntrantLadder& sah = ladders[static_cast<std::size_t>(EntrantId::FlatBvhSah)];
    CountedTree shallow;
    CHECK(BuildRungTree(sah, 0, in, shallow).ok());
    CHECK(!NodesEqual(shallow, *bucket.Tree(1)));
}

void TestBoundaryRule() {
    std::vector<EntrantLadder> ladders = DefaultLadders(PartitionConfig{});
    EntrantLadder l = ladders[static_cast<std::size_t>(EntrantId::FlatBvhSah)]; // 4..48
    const std::size_t n = l.rungs.size();
    std::vector<double> share(n, 0.0);

    CHECK(!ExtendLadderAtBoundary(l, share).Any()); // nothing wins at an end
    share.back() = 0.05;                            // exactly 5 % is not "more than"
    CHECK(!ExtendLadderAtBoundary(l, share).Any());

    share.back() = 0.2;
    const std::uint16_t oldDefaultReq = l.rungs[l.defaultRung].requested;
    LadderExtension e = ExtendLadderAtBoundary(l, share);
    CHECK(e.extendedHigh && !e.extendedLow);
    CHECK(l.rungs.size() == n + 1);
    CHECK(l.rungs.back().requested == 64); // 48 * 1.5 = 72, clamped to the 64 ceiling
    CHECK(l.rungs[l.defaultRung].requested == oldDefaultReq);

    // Already at the ceiling: no further extension.
    share.assign(l.rungs.size(), 0.0);
    share.back() = 0.5;
    CHECK(!ExtendLadderAtBoundary(l, share).Any());

    // Low end.
    share.assign(l.rungs.size(), 0.0);
    share.front() = 0.3;
    e = ExtendLadderAtBoundary(l, share);
    CHECK(e.extendedLow && !e.extendedHigh);
    CHECK(l.rungs.front().requested == 2); // 4 / 2
    CHECK(l.rungs[l.defaultRung].requested == oldDefaultReq); // re-indexed

    // Knob-less ladders never extend.
    EntrantLadder brute = ladders[static_cast<std::size_t>(EntrantId::BruteForce)];
    const double one[1] = { 1.0 };
    CHECK(!ExtendLadderAtBoundary(brute, one).Any());
}

} // namespace

int main() {
    const std::vector<Triangle> tris = SyntheticMesh(1500);
    TestLadderTable();
    TestNoKnobReported();
    TestApplyRung();
    TestCollapseDetectionSynthetic();
    TestKnobChangesEffectiveDepth(tris);
    TestDefaultRungEqualsPhase1(tris);
    TestBoundaryRule();
    std::printf("depth_ladder: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
