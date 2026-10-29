// Tests for nosp::spatial plane-bin codec (plan plan_onion_knn_prototype_solver.md,
// section 4.2, playground idea 32). Self-contained harness.

#include "nosp/spatial/PlaneBinCodec.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <array>
#include <cmath>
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

// -----------------------------------------------------------------------------
// Oriented (octahedral) bins (knn-proto-octahedral-bins): additive, own id space.
// -----------------------------------------------------------------------------
float Dot3(const Vector3& a, const Vector3& b) { return a.x * b.x + a.y * b.y + a.z * b.z; }

/// Deterministic LCG in [0,1).
struct Lcg {
    std::uint64_t s = 0x9E3779B97F4A7C15ull;
    float Next() {
        s = s * 6364136223846793005ull + 1442695040888963407ull;
        return float((s >> 40) & 0xFFFFFF) / float(0x1000000);
    }
};

Vector3 RandomUnit(Lcg& r) {
    for (;;) {
        const Vector3 v{ r.Next() * 2.0f - 1.0f, r.Next() * 2.0f - 1.0f, r.Next() * 2.0f - 1.0f };
        const float l2 = Dot3(v, v);
        if (l2 > 1e-4f && l2 <= 1.0f) {
            const float l = std::sqrt(l2);
            return Vector3{ v.x / l, v.y / l, v.z / l };
        }
    }
}

BoundingBox TestBox() { return BoundingBox{ Vector3{ -1.0f, -2.0f, -0.5f }, Vector3{ 3.0f, 1.0f, 2.5f } }; }

void TestOctahedralRoundTrip() {
    // Continuous map: decode(encode(n)) = n for unit vectors, incl. the lower hemisphere and axes.
    Lcg rng;
    float worst = 0.0f;
    for (int i = 0; i < 20000; ++i) {
        const Vector3 n = RandomUnit(rng);
        float u = 0, v = 0;
        OctahedralEncodeUnit(n, u, v);
        CHECK(u >= 0.0f && u <= 1.0f && v >= 0.0f && v <= 1.0f);
        const Vector3 m = OctahedralDecodeUnit(u, v);
        worst = std::max(worst, std::fabs(1.0f - Dot3(n, m)));
    }
    CHECK(worst < 1e-5f);
    const Vector3 axes[6] = { { 1, 0, 0 }, { -1, 0, 0 }, { 0, 1, 0 }, { 0, -1, 0 }, { 0, 0, 1 }, { 0, 0, -1 } };
    for (const Vector3& a : axes) {
        float u = 0, v = 0;
        OctahedralEncodeUnit(a, u, v);
        const Vector3 m = OctahedralDecodeUnit(u, v);
        CHECK(Dot3(a, m) > 0.99999f);
    }
    float u = 0, v = 0;
    OctahedralEncodeUnit(Vector3{ 0, 0, 0 }, u, v);
    CHECK(u == 0.5f && v == 0.5f);

    // Every bin of several specs: Encode(Decode(id)) == id, decoded normal is unit.
    const OctahedralBinSpec specs[] = { { 1, 1 }, { 4, 3 }, { 8, 16 }, { 17, 5 } };
    const BoundingBox box = TestBox();
    for (const OctahedralBinSpec& sp : specs) {
        CHECK(sp.Valid());
        std::uint32_t bad = 0, nonUnit = 0;
        for (std::uint32_t id = 0; id < sp.BinCount(); ++id) {
            const SplitPlane p = DecodeOrientedBin(OrientedPlaneBin{ id }, box, sp);
            const float l = std::sqrt(Dot3(p.normal, p.normal));
            nonUnit += std::fabs(l - 1.0f) > 1e-5f;
            bad += EncodeOrientedPlane(p, box, sp).id != id;
        }
        CHECK(bad == 0 && nonUnit == 0);
    }
}

void TestOrientedErrorBound() {
    // Angular error and offset error of a round trip stay within the documented bounds.
    const BoundingBox box = TestBox();
    for (const std::uint16_t res : { std::uint16_t(8), std::uint16_t(16), std::uint16_t(32), std::uint16_t(64) }) {
        const OctahedralBinSpec sp{ res, 64 };
        Lcg rng;
        float worstAngle = 0.0f;
        bool offsetOk = true;
        for (int i = 0; i < 20000; ++i) {
            const Vector3 n = RandomUnit(rng);
            float lo = 0, hi = 0;
            BoxExtentAlong(box, n, lo, hi);
            const float d = lo + rng.Next() * (hi - lo);
            const OrientedPlaneBin b = EncodeOrientedPlane(SplitPlane::Oriented(n, d), box, sp);
            CHECK(IsValidOrientedBin(b, sp));
            const SplitPlane out = DecodeOrientedBin(b, box, sp);
            worstAngle = std::max(worstAngle, std::acos(std::min(1.0f, Dot3(n, out.normal))));
            // |d' - d| <= half a bucket (along the cell normal) + the tilt of the normal over the box corners
            float olo = 0, ohi = 0;
            BoxExtentAlong(box, out.normal, olo, ohi);
            const float half = 0.5f * (ohi - olo) / float(sp.offsetBuckets);
            const float tilt = std::sqrt(Dot3(Vector3{ n.x - out.normal.x, n.y - out.normal.y, n.z - out.normal.z },
                                              Vector3{ n.x - out.normal.x, n.y - out.normal.y, n.z - out.normal.z })) *
                               3.5f;  // |corner| <= sqrt(3^2 + 2^2 + 2.5^2) < 3.5 ... cube corner bound
            offsetOk = offsetOk && std::fabs(out.d - d) <= 2.0f * half + tilt + 1e-4f;
        }
        CHECK(worstAngle <= sp.MaxNormalErrorRad());
        CHECK(offsetOk);
    }
    // Grid sweep over the octahedral square (hits cell corners and seams).
    const OctahedralBinSpec sp{ 16, 8 };
    float worst = 0.0f;
    for (int i = 0; i <= 160; ++i) {
        for (int j = 0; j <= 160; ++j) {
            const Vector3 n = OctahedralDecodeUnit(float(i) / 160.0f, float(j) / 160.0f);
            const OrientedPlaneBin b = EncodeOrientedPlane(SplitPlane::Oriented(n, 0.0f), TestBox(), sp);
            const SplitPlane o = DecodeOrientedBin(b, TestBox(), sp);
            worst = std::max(worst, std::acos(std::min(1.0f, Dot3(n, o.normal))));
        }
    }
    CHECK(worst <= sp.MaxNormalErrorRad());
}

void TestOrientedRhoPreservation() {
    // Synthetic cost with a known optimum: gain(p) = max(0, 1 - a*theta^2 - b*(dd/extent)^2),
    // cost = sah - gain; rho = gain(bin plane) / gain(exact plane) = gain(bin plane).
    // The default spec keeps rho >= 0.97 for every exact plane; a coarse spec does not.
    const BoundingBox box = TestBox();
    const float a = 1.5f, b = 4.0f;
    auto worstRho = [&](const OctahedralBinSpec& sp) {
        Lcg rng;
        float worst = 1.0f;
        for (int i = 0; i < 20000; ++i) {
            const Vector3 n = RandomUnit(rng);
            float lo = 0, hi = 0;
            BoxExtentAlong(box, n, lo, hi);
            const float d = lo + rng.Next() * (hi - lo);
            const SplitPlane out = DecodeOrientedBin(EncodeOrientedPlane(SplitPlane::Oriented(n, d), box, sp), box, sp);
            const float theta = std::acos(std::min(1.0f, Dot3(n, out.normal)));
            const float dd = (out.d - d) / (hi - lo);
            worst = std::min(worst, std::max(0.0f, 1.0f - a * theta * theta - b * dd * dd));
        }
        return worst;
    };
    const float fine = worstRho(OctahedralBinSpec{ 32, 64 });
    const float coarse = worstRho(OctahedralBinSpec{ 4, 4 });
    std::printf("oriented bins: worst synthetic rho fine(32x64) %.4f coarse(4x4) %.4f\n", double(fine), double(coarse));
    CHECK(fine >= 0.97f);
    CHECK(coarse < 0.97f);
}

void TestOrientedInvalidAndNoAlloc() {
    const BoundingBox box = TestBox();
    const OctahedralBinSpec sp{ 8, 8 };
    const OrientedPlaneBin none{ kNoOrientedBin };
    // A spec whose bin count does not fit below kNoOrientedBin is invalid (ids would wrap).
    CHECK(!(OctahedralBinSpec{ 65535, 2 }.Valid()));
    CHECK((OctahedralBinSpec{ 4096, 255 }.Valid()));
    CHECK(EncodeOrientedPlane(SplitPlane::Oriented(Vector3{ 1, 0, 0 }, 0.0f), box, OctahedralBinSpec{ 65535, 2 }).id ==
          kNoOrientedBin);
    CHECK(EncodeOrientedPlane(SplitPlane::Oriented(Vector3{ 0, 0, 0 }, 0.0f), box, sp).id == kNoOrientedBin);
    CHECK(EncodeOrientedPlane(SplitPlane::Oriented(Vector3{ 1, 0, 0 }, std::numeric_limits<float>::quiet_NaN()),
                              box, sp).id == kNoOrientedBin);
    CHECK(EncodeOrientedPlane(SplitPlane::Oriented(Vector3{ 1, 0, 0 }, 0.0f), box, OctahedralBinSpec{ 0, 4 }).id ==
          kNoOrientedBin);
    CHECK(!IsValidOrientedBin(none, sp));
    CHECK(!IsValidOrientedBin(OrientedPlaneBin{ sp.BinCount() }, sp));
    CHECK(IsValidOrientedBin(OrientedPlaneBin{ sp.BinCount() - 1 }, sp));
    const SplitPlane d = DecodeOrientedBin(none, box, sp);
    CHECK(d.normal.x == 1.0f && d.normal.y == 0.0f && d.d == 0.0f);
    // A non-unit normal bins like its unit version (d scales with it).
    const OrientedPlaneBin b1 = EncodeOrientedPlane(SplitPlane::Oriented(Vector3{ 0, 2, 0 }, 1.0f), box, sp);
    const OrientedPlaneBin b2 = EncodeOrientedPlane(SplitPlane::Oriented(Vector3{ 0, 1, 0 }, 0.5f), box, sp);
    CHECK(b1.id == b2.id);
    // d outside the box extent clamps to the first / last bucket.
    const OrientedPlaneBin lo = EncodeOrientedPlane(SplitPlane::Oriented(Vector3{ 0, 0, 1 }, -100.0f), box, sp);
    const OrientedPlaneBin hi = EncodeOrientedPlane(SplitPlane::Oriented(Vector3{ 0, 0, 1 }, 100.0f), box, sp);
    CHECK(lo.id % sp.offsetBuckets == 0 && hi.id % sp.offsetBuckets == std::uint32_t(sp.offsetBuckets - 1));
    // Additive: the axis encoding is untouched by the new API.
    CHECK(EncodeAxisPlane(1, 7).id == 58 && kPlaneBinCount == 153u);

    volatile std::uint32_t sink = 0;
    NOSP_EXPECT_NO_ALLOC({
        const OrientedPlaneBin e = EncodeOrientedPlane(SplitPlane::Oriented(Vector3{ 0.6f, 0.0f, 0.8f }, 0.3f), box, sp);
        const SplitPlane p = DecodeOrientedBin(e, box, sp);
        sink = sink + e.id + std::uint32_t(p.d > 0.0f);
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
    TestOctahedralRoundTrip();
    TestOrientedErrorBound();
    TestOrientedRhoPreservation();
    TestOrientedInvalidAndNoAlloc();

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    const int allocFailures = nosp::test::GetFailureCount();
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
