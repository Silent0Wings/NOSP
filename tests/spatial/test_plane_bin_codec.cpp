// Tests for nosp::spatial plane-bin codec (plan plan_onion_knn_prototype_solver.md,
// section 4.2, playground idea 32). Self-contained harness.

#include "nosp/spatial/PlaneBinCodec.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include "../NoAllocTestHarness.hpp"

#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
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

/// Bitwise equality of two SplitPlanes (normal and d).
bool SamePlaneBits(const SplitPlane& a, const SplitPlane& b) {
    return std::memcmp(&a.normal, &b.normal, sizeof(a.normal)) == 0 &&
           std::memcmp(&a.d, &b.d, sizeof(a.d)) == 0;
}

/// Reference: the AxisFamily(50) candidate list for `bounds` (153 entries).
std::vector<FamilyCandidate> AxisReference(const BoundingBox& bounds) {
    const AxisFamily family(kPlaneBinAxisSteps);
    const Camera3D cam{};
    const FamilyContext ctx{ cam, bounds, {}, nullptr, 0.05f };
    std::vector<FamilyCandidate> candidates(family.CandidateCount());
    family.Generate(ctx, candidates);
    return candidates;
}

// -----------------------------------------------------------------------------
// Constants match the 153-entry axis sweep.
// -----------------------------------------------------------------------------
void TestConstants() {
    CHECK(kPlaneBinAxisSteps == 50u);
    CHECK(kPlaneBinOffsetsPerAxis == 51u);
    CHECK(kPlaneBinCount == 153u);
    CHECK(kNoPlaneBin == 0xFFFFu);
    CHECK(AxisFamily(kPlaneBinAxisSteps).CandidateCount() == kPlaneBinCount);
}

// -----------------------------------------------------------------------------
// All 153 bins: encode/axis/offset round trip, and PlaneBinFromAxisOffset of the
// axis family's own offset float(step) / 50 lands back on the bin.
// -----------------------------------------------------------------------------
void TestRoundTripAllBins() {
    for (std::uint8_t axis = 0; axis < 3; ++axis) {
        for (std::uint8_t step = 0; step <= kPlaneBinAxisSteps; ++step) {
            const PlaneBin b = EncodeAxisPlane(axis, step);
            const std::uint16_t expectedId = static_cast<std::uint16_t>(axis * 51 + step);
            CHECK(b.id == expectedId);
            CHECK(IsValidPlaneBin(b));
            CHECK(PlaneBinAxis(b) == axis);
            CHECK(PlaneBinOffsetIndex(b) == step);

            const float offset = static_cast<float>(step) / static_cast<float>(kPlaneBinAxisSteps);
            const PlaneBin fromOffset = PlaneBinFromAxisOffset(axis, offset);
            CHECK(fromOffset.id == b.id);
        }
    }
    // Ids are dense: 0..152 each appear once.
    std::array<bool, kPlaneBinCount> seen{};
    for (std::uint8_t axis = 0; axis < 3; ++axis) {
        for (std::uint8_t step = 0; step <= kPlaneBinAxisSteps; ++step) {
            seen[EncodeAxisPlane(axis, step).id] = true;
        }
    }
    for (bool s : seen) CHECK(s);
}

// -----------------------------------------------------------------------------
// DecodePlaneBin equals AxisFamily(50) candidate b bit-for-bit, for non-trivial
// boxes (asymmetric, negative and mixed-sign extents).
// -----------------------------------------------------------------------------
void TestDecodeMatchesAxisFamily() {
    const std::array<BoundingBox, 3> boxes{
        BoundingBox{ Vector3{ -1.3f, 0.2f, -2.7f }, Vector3{ 3.1f, 4.4f, 0.9f } },
        BoundingBox{ Vector3{ 0.1f, -5.0f, 2.0f }, Vector3{ 0.7f, 5.0f, 9.5f } },
        BoundingBox{ Vector3{ -0.37f, -0.91f, -0.05f }, Vector3{ 0.53f, 0.27f, 0.61f } },
    };
    for (const BoundingBox& box : boxes) {
        const std::vector<FamilyCandidate> ref = AxisReference(box);
        CHECK(ref.size() == kPlaneBinCount);
        for (std::uint32_t b = 0; b < kPlaneBinCount; ++b) {
            const SplitPlane decoded = DecodePlaneBin(PlaneBin{ static_cast<std::uint16_t>(b) }, box);
            CHECK(SamePlaneBits(decoded, ref[b].plane));
        }
    }
}

// -----------------------------------------------------------------------------
// Off-grid and invalid inputs map to kNoPlaneBin.
// -----------------------------------------------------------------------------
void TestInvalidInputs() {
    CHECK(EncodeAxisPlane(3, 0).id == kNoPlaneBin);
    CHECK(EncodeAxisPlane(255, 255).id == kNoPlaneBin);
    CHECK(EncodeAxisPlane(0, 51).id == kNoPlaneBin);
    CHECK(EncodeAxisPlane(2, 200).id == kNoPlaneBin);
    CHECK(!IsValidPlaneBin(EncodeAxisPlane(3, 0)));

    const float nan = std::numeric_limits<float>::quiet_NaN();
    const float inf = std::numeric_limits<float>::infinity();
    CHECK(PlaneBinFromAxisOffset(3, 0.5f).id == kNoPlaneBin);
    CHECK(PlaneBinFromAxisOffset(-1, 0.5f).id == kNoPlaneBin);
    CHECK(PlaneBinFromAxisOffset(0, nan).id == kNoPlaneBin);
    CHECK(PlaneBinFromAxisOffset(1, inf).id == kNoPlaneBin);
    CHECK(PlaneBinFromAxisOffset(2, -inf).id == kNoPlaneBin);
    CHECK(PlaneBinFromAxisOffset(0, -0.1f).id == kNoPlaneBin);
    CHECK(PlaneBinFromAxisOffset(0, 1.1f).id == kNoPlaneBin);
    CHECK(PlaneBinFromAxisOffset(0, 1.0e30f).id == kNoPlaneBin);

    // Endpoints are in range; so is an offset that rounds to index 50 from above.
    CHECK(PlaneBinFromAxisOffset(0, 0.0f).id == 0u);
    CHECK(PlaneBinFromAxisOffset(2, 1.0f).id == 2u * 51u + 50u);
    CHECK(PlaneBinFromAxisOffset(1, 1.0f / 50.0f * 0.4f).id == 51u);  // index 0.4 rounds to 0

    // An invalid bin decodes to a default plane.
    const BoundingBox box{ Vector3{ -1.0f, -1.0f, -1.0f }, Vector3{ 1.0f, 1.0f, 1.0f } };
    CHECK(SamePlaneBits(DecodePlaneBin(PlaneBin{ kNoPlaneBin }, box), SplitPlane{}));
    CHECK(SamePlaneBits(DecodePlaneBin(PlaneBin{ static_cast<std::uint16_t>(kPlaneBinCount) }, box),
                        SplitPlane{}));
    CHECK(!IsValidPlaneBin(PlaneBin{ kNoPlaneBin }));
    CHECK(!IsValidPlaneBin(PlaneBin{ static_cast<std::uint16_t>(kPlaneBinCount) }));
}

// -----------------------------------------------------------------------------
// Encode, offset lookup and decode are allocation-free.
// -----------------------------------------------------------------------------
void TestNoAlloc() {
    const BoundingBox box{ Vector3{ -1.3f, 0.2f, -2.7f }, Vector3{ 3.1f, 4.4f, 0.9f } };
    // Warm up.
    (void)EncodeAxisPlane(0, 0);
    (void)PlaneBinFromAxisOffset(0, 0.5f);
    (void)DecodePlaneBin(PlaneBin{ 0 }, box);

    volatile std::uint32_t sink = 0;
    NOSP_EXPECT_NO_ALLOC({
        for (std::uint8_t axis = 0; axis < 3; ++axis) {
            for (std::uint8_t step = 0; step <= kPlaneBinAxisSteps; ++step) {
                const PlaneBin b = EncodeAxisPlane(axis, step);
                const PlaneBin fromOffset =
                    PlaneBinFromAxisOffset(axis, static_cast<float>(step) / static_cast<float>(kPlaneBinAxisSteps));
                const SplitPlane plane = DecodePlaneBin(b, box);
                sink = sink + fromOffset.id + static_cast<std::uint32_t>(plane.d != 0.0f);
            }
        }
    });
    (void)sink;
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    TestConstants();
    TestRoundTripAllBins();
    TestDecodeMatchesAxisFamily();
    TestInvalidInputs();
    TestNoAlloc();

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    const int allocFailures = nosp::test::GetFailureCount();
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
