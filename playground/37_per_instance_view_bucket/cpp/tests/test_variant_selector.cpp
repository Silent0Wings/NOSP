// Per-Instance View Bucket (idea 37), Stage 3 Item 1: selection rules and the group-by.
#include "NoAllocTestHarness.hpp"
#include "PivbTestMesh.hpp"
#include "nosp/pivb/SharedBucket.hpp"
#include "nosp/pivb/VariantSelector.hpp"

#include <cmath>
#include <cstdio>
#include <vector>

using namespace nosp;
using namespace nosp::pivb;

PIVB_TEST_PREAMBLE

namespace {

InstanceRef Identity(const SharedBucket& b) {
    InstanceRef r;
    r.bucket = &b;
    r.transform = MatrixIdentity();
    r.invTransform = MatrixIdentity();
    return r;
}

/// Index of a normal adjacent to `a` (the lowest one).
std::uint8_t AdjacentTo(const ViewAxes& axes, std::uint8_t a) {
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        if (k != a && std::fabs(Vector3DotProduct(axes.normals[a], axes.normals[k]) - 0.4472136f) < 1e-3f) {
            return static_cast<std::uint8_t>(k);
        }
    }
    return kUnassigned;
}

} // namespace

int main() {
    SharedBucket bucket;
    bucket.axes = MakeDodecahedronAxes();
    bucket.localCentre = {0.0f, 0.0f, 0.0f};
    bucket.bestSingleVariant = 7;
    for (float& c : bucket.cosKeep) c = 0.9f;
    const ViewAxes& axes = bucket.axes;
    SelectorConfig cfg;

    // ---- nearest and the tie rule ----
    for (std::uint32_t k = 0; k < kVariantCount; ++k) CHECK(NearestVariant(axes, axes.normals[k]) == k);
    const std::uint8_t a = 0, b = AdjacentTo(axes, a);
    CHECK(b != kUnassigned);
    ViewAxes doubled = axes;
    doubled.normals[5] = doubled.normals[9];                         // an exact tie
    CHECK(NearestVariant(doubled, doubled.normals[9]) == 5);

    // ---- a path oscillating around the boundary of two cells, within the margin ----
    const Vector3 na = axes.normals[a], nb = axes.normals[b];
    const Vector3 bisector = Vector3Normalize(Vector3Add(na, nb));
    const Vector3 across = Vector3Normalize(Vector3Subtract(na, nb));
    const auto offset = [&](float e) { return Vector3Normalize(Vector3Add(bisector, Vector3Scale(across, e))); };
    const Vector3 towardsA = offset(0.008f), towardsB = offset(-0.008f);
    CHECK(NearestVariant(axes, towardsA) == a);
    CHECK(NearestVariant(axes, towardsB) == b);
    // Inside the margin: dot difference is about 2 * 0.008 * |na - nb| / 1 = 0.017, below 0.03.
    CHECK(Vector3DotProduct(towardsB, nb) - Vector3DotProduct(towardsB, na) < cfg.hysteresisDot);

    const auto oscillate = [&](SelectPolicy policy) {
        std::vector<InstanceRef> one{Identity(bucket)};
        SelectTelemetry t;
        SelectVariants(policy, towardsA, cfg, one, t);
        CHECK(one[0].activeVariant == a);
        CHECK(t.assigned == 1);
        CHECK(t.flips == 0);
        for (int i = 0; i < 10; ++i) {
            SelectVariants(policy, (i % 2 == 0) ? towardsB : towardsA, cfg, one, t);
        }
        return t.flips;
    };
    CHECK(oscillate(SelectPolicy::Nearest) == 10);
    CHECK(oscillate(SelectPolicy::Hysteresis) == 0);

    // Past the margin, hysteresis does switch.
    {
        std::vector<InstanceRef> one{Identity(bucket)};
        SelectTelemetry t;
        SelectVariants(SelectPolicy::Hysteresis, na, cfg, one, t);
        SelectVariants(SelectPolicy::Hysteresis, nb, cfg, one, t);
        CHECK(one[0].activeVariant == b);
        CHECK(t.flips == 1);
    }

    // ---- keep cone: stay and exit ----
    {
        // Inside the cone of n_a: stays even when another normal is nearer.
        bucket.cosKeep[a] = 0.5f;
        std::vector<InstanceRef> one{Identity(bucket)};
        SelectTelemetry t;
        SelectVariants(SelectPolicy::KeepCone, na, cfg, one, t);
        CHECK(one[0].activeVariant == a);
        SelectVariants(SelectPolicy::KeepCone, towardsB, cfg, one, t);     // nearest is b, the cone still holds
        CHECK(one[0].activeVariant == a);
        CHECK(t.flips == 0);
        // n_b is at dot 0.447 < 0.5: out of the cone.
        SelectVariants(SelectPolicy::KeepCone, nb, cfg, one, t);
        CHECK(one[0].activeVariant == b);
        CHECK(t.flips == 1);
        bucket.cosKeep[a] = 0.9f;
    }

    // ---- controls ----
    {
        std::vector<InstanceRef> many(5, Identity(bucket));
        SelectTelemetry t;
        SelectVariants(SelectPolicy::BestSingle, nb, cfg, many, t);
        for (const InstanceRef& i : many) CHECK(i.activeVariant == 7);
        SelectVariants(SelectPolicy::BestSingle, na, cfg, many, t);
        CHECK(t.flips == 0);

        std::vector<InstanceRef> r1(64, Identity(bucket)), r2(64, Identity(bucket));
        AssignRandomFixed(r1, 123);
        AssignRandomFixed(r2, 123);
        std::array<int, kVariantCount> seen{};
        for (std::size_t i = 0; i < r1.size(); ++i) {
            CHECK(r1[i].activeVariant == r2[i].activeVariant);
            CHECK(r1[i].activeVariant < kVariantCount);
            ++seen[r1[i].activeVariant];
        }
        int distinct = 0;
        for (int s : seen) distinct += s > 0 ? 1 : 0;
        CHECK(distinct > 3);
        const std::uint8_t kept = r1[3].activeVariant;
        SelectTelemetry t2;
        SelectVariants(SelectPolicy::RandomFixed, na, cfg, r1, t2);
        SelectVariants(SelectPolicy::RandomFixed, nb, cfg, r1, t2);
        CHECK(r1[3].activeVariant == kept);
        CHECK(t2.flips == 0);
        ResetSelection(r1);
        CHECK(r1[3].activeVariant == kUnassigned);
    }

    // ---- camera at the centre: keeps its variant, 0 if unassigned ----
    {
        std::vector<InstanceRef> one{Identity(bucket)};
        SelectTelemetry t;
        SelectVariants(SelectPolicy::Hysteresis, bucket.localCentre, cfg, one, t);
        CHECK(one[0].activeVariant == 0);
        one[0].activeVariant = 4;
        SelectVariants(SelectPolicy::Nearest, bucket.localCentre, cfg, one, t);
        CHECK(one[0].activeVariant == 4);
    }

    // ---- group-by: stable counting sort ----
    {
        std::vector<InstanceRef> many(9, Identity(bucket));
        const std::uint8_t vars[9] = {3, 1, 3, kUnassigned, 11, 1, 3, 0, 11};
        for (std::size_t i = 0; i < many.size(); ++i) many[i].activeVariant = vars[i];
        VariantGroups g;
        g.Reserve(many.size());
        GroupByVariant(many, g);
        CHECK(g.nonEmpty == 4);
        CHECK(g.nonEmpty <= kVariantCount);
        const std::vector<std::uint32_t> want{7, 1, 5, 0, 2, 6, 4, 8};
        CHECK(g.order == want);
        CHECK(g.offsets[0] == 0);
        CHECK(g.offsets[1] == 1);
        CHECK(g.offsets[2] == 3);
        CHECK(g.offsets[4] == 6);
        CHECK(g.offsets[kVariantCount] == 8);
    }

    // ---- zero allocation in frame paths ----
    {
        std::vector<InstanceRef> many(256, Identity(bucket));
        VariantGroups g;
        g.Reserve(many.size());
        SelectTelemetry t;
        const Vector3 cam{3.0f, 1.0f, -2.0f};
        nosp::test::WarmUpAllocator();
        nosp::test::ResetAllocCounters();
        const auto frame = [&] {
            SelectVariants(SelectPolicy::Hysteresis, cam, cfg, many, t);
            SelectVariants(SelectPolicy::KeepCone, cam, cfg, many, t);
            SelectVariants(SelectPolicy::Nearest, cam, cfg, many, t);
            GroupByVariant(many, g);
        };
        NOSP_EXPECT_NO_ALLOC(frame());
        CHECK(nosp::test::GetFailureCount() == 0);
    }

    std::printf("pivb_variant_selector: %d checks, %d failures\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}
