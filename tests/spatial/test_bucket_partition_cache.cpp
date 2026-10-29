// Tests for nosp::spatial::BucketPartitionCache (backlog cached-partition-buckets,
// sub-task bucket-partition-cache): cube-map lookup = labelled assignment, trees
// bit-equal to a fresh BuildWithSplit, K-frame hysteresis with no flicker on a
// border, the one-cell margin rule, allocation-free Lookup and Update.

#include "nosp/spatial/BucketPartitionCache.hpp"

#include "../NoAllocTestHarness.hpp"

#include <cmath>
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

constexpr std::uint32_t kR = kBucketCubeResolution;

/// Deterministic small triangles in [-1, 1]^3 (LCG).
std::vector<Triangle> MakeMesh(std::uint32_t count) {
    std::uint32_t state = 777u;
    auto nextF = [&state]() {
        state = state * 1664525u + 1013904223u;
        return static_cast<float>(state >> 8) / static_cast<float>(1u << 24) * 2.0f - 1.0f;
    };
    std::vector<Triangle> tris;
    tris.reserve(count);
    for (std::uint32_t t = 0; t < count; ++t) {
        const Vector3 c{ nextF(), nextF(), nextF() };
        Triangle tri{};
        tri.v0 = Vector3{ c.x + 0.10f * nextF(), c.y + 0.10f * nextF(), c.z + 0.10f * nextF() };
        tri.v1 = Vector3{ c.x + 0.10f * nextF(), c.y + 0.10f * nextF(), c.z + 0.10f * nextF() };
        tri.v2 = Vector3{ c.x + 0.10f * nextF(), c.y + 0.10f * nextF(), c.z + 0.10f * nextF() };
        tris.push_back(tri);
    }
    return tris;
}

BoundingBox BoundsOf(const std::vector<Triangle>& tris) {
    BoundingBox b{ Vector3{ 1e30f, 1e30f, 1e30f }, Vector3{ -1e30f, -1e30f, -1e30f } };
    for (const Triangle& t : tris) {
        for (const Vector3* v : { &t.v0, &t.v1, &t.v2 }) {
            b.min.x = std::fmin(b.min.x, v->x);
            b.min.y = std::fmin(b.min.y, v->y);
            b.min.z = std::fmin(b.min.z, v->z);
            b.max.x = std::fmax(b.max.x, v->x);
            b.max.y = std::fmax(b.max.y, v->y);
            b.max.z = std::fmax(b.max.z, v->z);
        }
    }
    return b;
}

Camera3D CameraAt(Vector3 p) {
    Camera3D cam{};
    cam.position = p;
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 60.0f;
    return cam;
}

Vector3 Scaled(Vector3 v, float s) { return Vector3{ v.x * s, v.y * s, v.z * s }; }

/// Two labels on opposite sides of the x axis: bucket 0 at +x, bucket 1 at -x.
/// The region border is the plane x = 0; the cube map cuts it on faces +-y, +-z.
struct TwoRegionFixture {
    std::vector<Triangle> tris = MakeMesh(96);
    std::vector<SplitPlane> planes;
    std::vector<Vector3> labels;
    std::vector<std::uint8_t> labelBuckets;
    BucketPartitionCache cache;

    TwoRegionFixture() {
        const BoundingBox bounds = BoundsOf(tris);
        planes.push_back(SplitPlane::AxisAligned(0, bounds, 0.5f));
        planes.push_back(SplitPlane::AxisAligned(1, bounds, 0.5f));
        labels = { Vector3{ 3.0f, 0.0f, 0.0f }, Vector3{ -3.0f, 0.0f, 0.0f } };
        labelBuckets = { 0, 1 };
        cache = BucketPartitionCache::Build(tris, planes, labels, labelBuckets, Vector3{ 0.0f, 0.0f, 0.0f });
    }
};

/// First vertically adjacent cell pair (same face, j and j+1) with different buckets.
bool FindBorderPair(const BucketPartitionCache& cache, std::uint32_t& face, std::uint32_t& i, std::uint32_t& j) {
    for (std::uint32_t f = 0; f < kBucketCubeFaces; ++f) {
        for (std::uint32_t ii = 0; ii < kR; ++ii) {
            for (std::uint32_t jj = 0; jj + 1 < kR; ++jj) {
                if (cache.LookupCell(f, ii, jj) != cache.LookupCell(f, ii, jj + 1)) {
                    face = f;
                    i = ii;
                    j = jj;
                    return true;
                }
            }
        }
    }
    return false;
}

/// A cell of face `face` whose four in-face neighbours share its bucket, with bucket `slot`.
bool FindInteriorCell(const BucketPartitionCache& cache, std::uint32_t face, std::uint8_t slot,
                      std::uint32_t& i, std::uint32_t& j) {
    for (std::uint32_t ii = 1; ii + 1 < kR; ++ii) {
        for (std::uint32_t jj = 1; jj + 1 < kR; ++jj) {
            if (cache.LookupCell(face, ii, jj) != slot) continue;
            if (cache.LookupCell(face, ii - 1, jj) == slot && cache.LookupCell(face, ii + 1, jj) == slot &&
                cache.LookupCell(face, ii, jj - 1) == slot && cache.LookupCell(face, ii, jj + 1) == slot) {
                i = ii;
                j = jj;
                return true;
            }
        }
    }
    return false;
}

// Allocation-free loops for NOSP_EXPECT_NO_ALLOC (the macro takes one statement).
void RunUpdates(BucketPartitionCache& cache, const std::vector<Camera3D>& cams, std::uint64_t& sink) {
    for (const Camera3D& cam : cams) {
        const FlatBVH& tree = cache.Update(cam);
        sink += tree.nodes.size();
    }
}

void RunLookups(const BucketPartitionCache& cache, const std::vector<Camera3D>& cams, std::uint64_t& sink) {
    for (const Camera3D& cam : cams) sink += cache.Lookup(cam);
}

// -----------------------------------------------------------------------------
// Construction
// -----------------------------------------------------------------------------
void TestDegenerateBucketRefused() {
    const std::vector<Triangle> tris = MakeMesh(64);
    const BoundingBox bounds = BoundsOf(tris);
    const std::vector<SplitPlane> planes = { SplitPlane::AxisAligned(0, bounds, -1.0f) }; // every triangle on one side
    const std::vector<Vector3> labels = { Vector3{ 1.0f, 0.0f, 0.0f } };
    const std::vector<std::uint8_t> buckets = { 0 };
    bool threw = false;
    try {
        (void)BucketPartitionCache::Build(tris, planes, labels, buckets, Vector3{ 0.0f, 0.0f, 0.0f });
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);
}

void TestLabelRefusals() {
    const std::vector<Triangle> tris = MakeMesh(64);
    const BoundingBox bounds = BoundsOf(tris);
    const std::vector<SplitPlane> planes = { SplitPlane::AxisAligned(0, bounds, 0.5f) };
    const std::vector<Vector3> labels = { Vector3{ 1.0f, 0.0f, 0.0f } };
    const std::vector<std::uint8_t> badBucket = { 1 };
    bool threw = false;
    try {
        (void)BucketPartitionCache::Build(tris, planes, labels, badBucket, Vector3{ 0.0f, 0.0f, 0.0f });
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);
}

// -----------------------------------------------------------------------------
// Lookup = labelled assignment; trees = fresh builder output
// -----------------------------------------------------------------------------
void TestLookupMatchesAssignment() {
    const std::vector<Triangle> tris = MakeMesh(96);
    const BoundingBox bounds = BoundsOf(tris);
    const std::vector<SplitPlane> planes = { SplitPlane::AxisAligned(0, bounds, 0.5f),
                                             SplitPlane::AxisAligned(2, bounds, 0.5f),
                                             SplitPlane::AxisAligned(1, bounds, 0.25f) };
    std::vector<Vector3> labels;
    std::vector<std::uint8_t> buckets;
    for (std::uint32_t k = 0; k < 40; ++k) {
        const std::uint32_t face = k % 6u;
        const std::uint32_t i = (7u * k) % kR;
        const std::uint32_t j = (13u * k + 5u) % kR;
        labels.push_back(Scaled(BucketPartitionCache::CellDirection(face, i, j), 3.0f));
        buckets.push_back(static_cast<std::uint8_t>(k % 3u));
    }
    const BucketPartitionCache cache =
        BucketPartitionCache::Build(tris, planes, labels, buckets, Vector3{ 0.0f, 0.0f, 0.0f });

    CHECK(cache.BucketCount() == 3);
    bool allMatch = true;
    for (std::size_t k = 0; k < labels.size(); ++k) {
        if (cache.Lookup(CameraAt(labels[k])) != buckets[k]) allMatch = false;
    }
    CHECK(allMatch);
    CHECK(cache.TreeMemoryBytes() >= static_cast<std::size_t>(6) * kR * kR);
}

void TestTreeBitEqualToFreshBuild() {
    TwoRegionFixture fx;
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(fx.tris.size()));
    for (std::uint8_t slot = 0; slot < fx.planes.size(); ++slot) {
        const FlatBVH fresh = SplitConstrainedBuilder::BuildWithSplit(fx.tris, fx.planes[slot], BuildConfig{}, arena);
        const FlatBVH& held = fx.cache.Tree(slot);
        bool same = fresh.nodes.size() == held.nodes.size() && fresh.primIndices == held.primIndices;
        for (std::size_t n = 0; same && n < fresh.nodes.size(); ++n) {
            const BvhNode& a = fresh.nodes[n];
            const BvhNode& b = held.nodes[n];
            same = a.leftOrFirst == b.leftOrFirst && a.count == b.count && a.axis == b.axis &&
                   a.box.min.x == b.box.min.x && a.box.min.y == b.box.min.y && a.box.min.z == b.box.min.z &&
                   a.box.max.x == b.box.max.x && a.box.max.y == b.box.max.y && a.box.max.z == b.box.max.z;
        }
        CHECK(same);
    }
}

// -----------------------------------------------------------------------------
// Hysteresis
// -----------------------------------------------------------------------------
void TestNoFlickerOnBorder() {
    TwoRegionFixture fx;
    std::uint32_t face = 0, i = 0, j = 0;
    CHECK(FindBorderPair(fx.cache, face, i, j));
    const std::uint8_t bucketA = fx.cache.LookupCell(face, i, j);
    const std::uint8_t bucketB = fx.cache.LookupCell(face, i, j + 1);
    CHECK(bucketA != bucketB);

    const Camera3D camA = CameraAt(Scaled(BucketPartitionCache::CellDirection(face, i, j), 3.0f));
    const Camera3D camB = CameraAt(Scaled(BucketPartitionCache::CellDirection(face, i, j + 1), 3.0f));
    (void)fx.cache.Update(camA); // initialises on A
    for (int f = 0; f < 100; ++f) {
        (void)fx.cache.Update((f % 2) == 0 ? camB : camA);
    }
    CHECK(fx.cache.Telemetry().flips == 0);
    CHECK(fx.cache.ActiveBucket() == bucketA);
    CHECK(fx.cache.Telemetry().heldFrames > 0);
}

void TestCrossingFlipsAfterKFrames() {
    TwoRegionFixture fx;
    std::uint32_t face = 0, i = 0, j = 0;
    CHECK(FindBorderPair(fx.cache, face, i, j));
    const std::uint8_t bucketA = fx.cache.LookupCell(face, i, j);
    const std::uint8_t bucketB = fx.cache.LookupCell(face, i, j + 1);
    const Camera3D camA = CameraAt(Scaled(BucketPartitionCache::CellDirection(face, i, j), 3.0f));
    const Camera3D camB = CameraAt(Scaled(BucketPartitionCache::CellDirection(face, i, j + 1), 3.0f));

    (void)fx.cache.Update(camA);
    (void)fx.cache.Update(camB);
    (void)fx.cache.Update(camB);
    CHECK(fx.cache.ActiveBucket() == bucketA); // two frames inside B: still held
    (void)fx.cache.Update(camB);
    CHECK(fx.cache.ActiveBucket() == bucketB); // third consecutive frame: flip
    CHECK(fx.cache.Telemetry().flips == 1);
    CHECK(fx.cache.Telemetry().marginFlips == 0);
}

void TestMarginFlipsAtOnce() {
    TwoRegionFixture fx;
    // Start in A on the +x face, then jump to a B cell one cell inside its region.
    const Camera3D camA = CameraAt(Scaled(BucketPartitionCache::CellDirection(0, 32, 32), 3.0f));
    std::uint32_t i = 0, j = 0;
    const std::uint8_t bucketB = 1;
    CHECK(FindInteriorCell(fx.cache, 1, bucketB, i, j));
    const Camera3D camInside = CameraAt(Scaled(BucketPartitionCache::CellDirection(1, i, j), 3.0f));

    (void)fx.cache.Update(camA);
    CHECK(fx.cache.ActiveBucket() == 0);
    (void)fx.cache.Update(camInside);
    CHECK(fx.cache.ActiveBucket() == bucketB);
    CHECK(fx.cache.Telemetry().flips == 1);
    CHECK(fx.cache.Telemetry().marginFlips == 1);
}

// -----------------------------------------------------------------------------
// Allocation-free lookup and flips
// -----------------------------------------------------------------------------
void TestFlipsAndLookupAllocationFree() {
    TwoRegionFixture fx;
    std::uint32_t face = 0, i = 0, j = 0;
    CHECK(FindBorderPair(fx.cache, face, i, j));
    const Camera3D camA = CameraAt(Scaled(BucketPartitionCache::CellDirection(face, i, j), 3.0f));
    const Camera3D camB = CameraAt(Scaled(BucketPartitionCache::CellDirection(face, i, j + 1), 3.0f));

    // 10k frames in blocks of 5: every block boundary forces a flip after K = 3 frames.
    std::vector<Camera3D> cams;
    cams.reserve(10000);
    for (int f = 0; f < 10000; ++f) cams.push_back(((f / 5) % 2) == 0 ? camA : camB);

    std::uint64_t sink = 0;
    (void)fx.cache.Update(camA); // initialise outside the measured region
    NOSP_EXPECT_NO_ALLOC(RunUpdates(fx.cache, cams, sink));
    CHECK(fx.cache.Telemetry().flips > 0);
    CHECK(sink > 0);

    // The returned tree is the stored tree of the active slot: a flip is an index swap.
    const FlatBVH& active = fx.cache.Update(camA);
    CHECK(&active == &fx.cache.Tree(fx.cache.ActiveBucket()));

    std::uint64_t lookupSink = 0;
    NOSP_EXPECT_NO_ALLOC(RunLookups(fx.cache, cams, lookupSink));
    CHECK(lookupSink > 0);
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    TestDegenerateBucketRefused();
    TestLabelRefusals();
    TestLookupMatchesAssignment();
    TestTreeBitEqualToFreshBuild();
    TestNoFlickerOnBorder();
    TestCrossingFlipsAfterKFrames();
    TestMarginFlipsAtOnce();
    TestFlipsAndLookupAllocationFree();

    std::printf("bucket_partition_cache: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0 && nosp::test::GetFailureCount() == 0) ? 0 : 1;
}
