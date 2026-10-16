// Tests for nosp::spatial FlatBvhSerialize (plan_path_segment_swap_scheduler.md
// Stage 1 Item 4, Stage 3 rows for test_flatbvh_serialize):
//
//   round_trip | size | no_alloc_when_reserved | corrupt_refused | crc | empty_tree
//
// TEST DATA: no mesh files. A deterministic procedural triangle soup (2000
// small triangles, std::mt19937 with a fixed seed) is built into a real tree by
// SplitConstrainedBuilder::BuildDefaultSAH, so the serializer sees the same
// node and index shapes the swap bucket will store.
//
// Harness style copied from tests/spatial/test_split_constrained_builder.cpp
// (self-contained CHECK macro, own main(), PASS/FAIL). The zero-allocation
// gate comes from tests/NoAllocTestHarness.hpp, which needs its .cpp linked.

#include "nosp/spatial/FlatBvhSerialize.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include "../NoAllocTestHarness.hpp"

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <span>
#include <vector>

using nosp::spatial::BuildArena;
using nosp::spatial::BuildConfig;
using nosp::spatial::BvhNode;
using nosp::spatial::FlatBVH;
using nosp::spatial::RayHit;
using nosp::spatial::SplitConstrainedBuilder;
using nosp::spatial::TraversalStats;
using nosp::spatial::Triangle;

namespace {

int g_checks = 0;
int g_failures = 0;

#define CHECK(cond)                                                          \
    do {                                                                     \
        ++g_checks;                                                          \
        if (!(cond)) {                                                       \
            ++g_failures;                                                    \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                    \
    } while (0)

constexpr std::size_t kSoupTriangles = 2000;
constexpr std::size_t kOtherSoupTriangles = 300;
constexpr std::size_t kRayCount = 256;

/// Deterministic small-triangle soup scattered through a box near the origin.
std::vector<Triangle> MakeSoup(std::uint32_t seed, std::size_t count) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> cx(-2.0f, 2.0f);
    std::uniform_real_distribution<float> cy(-1.0f, 1.0f);
    std::uniform_real_distribution<float> cz(-2.0f, 2.0f);
    std::uniform_real_distribution<float> jitter(-0.12f, 0.12f);

    auto vertexNear = [&rng, &jitter](const Vector3& c) {
        return Vector3{c.x + jitter(rng), c.y + jitter(rng), c.z + jitter(rng)};
    };

    std::vector<Triangle> tris;
    tris.reserve(count);
    for (std::size_t i = 0; i < count; ++i) {
        const Vector3 c{cx(rng), cy(rng), cz(rng)};
        Triangle t{};
        t.v0 = vertexNear(c);
        t.v1 = vertexNear(c);
        t.v2 = vertexNear(c);
        tris.push_back(t);
    }
    return tris;
}

/// Deterministic rays from random origins toward random points in the soup box.
std::vector<Ray> MakeRays(std::uint32_t seed, std::size_t count) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> origin(-6.0f, 6.0f);
    std::uniform_real_distribution<float> tx(-2.0f, 2.0f);
    std::uniform_real_distribution<float> ty(-1.0f, 1.0f);
    std::uniform_real_distribution<float> tz(-2.0f, 2.0f);

    std::vector<Ray> rays;
    rays.reserve(count);
    for (std::size_t i = 0; i < count; ++i) {
        Ray r{};
        r.position = Vector3{origin(rng), origin(rng), origin(rng)};
        const Vector3 target{tx(rng), ty(rng), tz(rng)};
        const float dx = target.x - r.position.x;
        const float dy = target.y - r.position.y;
        const float dz = target.z - r.position.z;
        const float len = std::sqrt(dx * dx + dy * dy + dz * dz);
        r.direction = Vector3{dx / len, dy / len, dz / len};
        rays.push_back(r);
    }
    return rays;
}

/// Bitwise node comparison: the 32 bytes after zeroing the pad byte.
bool SameNode(const BvhNode& a, const BvhNode& b) {
    BvhNode ca = a;
    BvhNode cb = b;
    ca.pad = 0;
    cb.pad = 0;
    return std::memcmp(&ca, &cb, sizeof(BvhNode)) == 0;
}

bool SameTree(const FlatBVH& a, const FlatBVH& b) {
    if (a.nodes.size() != b.nodes.size() || a.primIndices.size() != b.primIndices.size()) {
        return false;
    }
    for (std::size_t i = 0; i < a.nodes.size(); ++i) {
        if (!SameNode(a.nodes[i], b.nodes[i])) return false;
    }
    for (std::size_t j = 0; j < a.primIndices.size(); ++j) {
        if (a.primIndices[j] != b.primIndices[j]) return false;
    }
    return true;
}

std::span<const std::byte> AsBytes(const std::vector<std::byte>& v) {
    return std::span<const std::byte>(v.data(), v.size());
}

std::span<const std::byte> AsBytes(const std::vector<std::byte>& v, std::size_t n) {
    return std::span<const std::byte>(v.data(), n);
}

void TestCrc() {
    const char* text = "123456789";
    const auto bytes = std::span<const std::byte>(reinterpret_cast<const std::byte*>(text), 9);
    CHECK(nosp::spatial::FlatBvhCrc32(bytes) == 0xCBF43926u);
    CHECK(nosp::spatial::FlatBvhCrc32(std::span<const std::byte>{}) == 0u);
}

void TestRoundTrip() {
    const std::vector<Triangle> tris = MakeSoup(0x5EED0001u, kSoupTriangles);
    BuildConfig cfg{};
    BuildArena arena;
    const FlatBVH src = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);

    CHECK(nosp::spatial::HasUsableRoot(src));
    CHECK(src.primIndices.size() == kSoupTriangles);

    std::vector<std::byte> buf(static_cast<std::size_t>(nosp::spatial::SerializedSize(src)));
    CHECK(nosp::spatial::SerializeInto(src, std::span<std::byte>(buf)));

    FlatBVH copy;
    copy.nodes.reserve(src.nodes.size());
    copy.primIndices.reserve(src.primIndices.size());
    CHECK(nosp::spatial::DeserializeInto(AsBytes(buf), copy));
    CHECK(SameTree(src, copy));

    const std::vector<Ray> rays = MakeRays(0xBEEF0002u, kRayCount);
    std::vector<RayHit> hitsA(rays.size());
    std::vector<RayHit> hitsB(rays.size());
    const TraversalStats statsA =
        nosp::spatial::TraceRaySet(src, tris, rays, std::span<RayHit>(hitsA));
    const TraversalStats statsB =
        nosp::spatial::TraceRaySet(copy, tris, rays, std::span<RayHit>(hitsB));

    CHECK(statsA.boxTests > 0);
    CHECK(statsA.boxTests == statsB.boxTests);
    CHECK(statsA.triTests == statsB.triTests);
    CHECK(statsA.maxDepth == statsB.maxDepth);

    std::size_t hitCount = 0;
    bool perRayEqual = true;
    for (std::size_t i = 0; i < rays.size(); ++i) {
        if (hitsA[i].t >= 0.0f) ++hitCount;
        if (hitsA[i].t != hitsB[i].t || hitsA[i].prim != hitsB[i].prim ||
            hitsA[i].boxTests != hitsB[i].boxTests || hitsA[i].triTests != hitsB[i].triTests) {
            perRayEqual = false;
        }
    }
    CHECK(hitCount > 0);
    CHECK(perRayEqual);
}

void TestSize() {
    const std::vector<Triangle> tris = MakeSoup(0x5EED0001u, kSoupTriangles);
    BuildConfig cfg{};
    BuildArena arena;
    const FlatBVH src = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);

    const std::uint64_t n = src.nodes.size();
    const std::uint64_t p = src.primIndices.size();
    const std::uint64_t expected = 24 + 32 * n + 4 * p;
    CHECK(nosp::spatial::SerializedSize(src) == expected);

    // Too small by one byte: must refuse and write nothing.
    std::vector<std::byte> tiny(static_cast<std::size_t>(expected - 1), std::byte{0xAB});
    CHECK(!nosp::spatial::SerializeInto(src, std::span<std::byte>(tiny)));
    bool untouched = true;
    for (const std::byte b : tiny) {
        if (b != std::byte{0xAB}) untouched = false;
    }
    CHECK(untouched);

    // Exact size: succeeds.
    std::vector<std::byte> exact(static_cast<std::size_t>(expected));
    CHECK(nosp::spatial::SerializeInto(src, std::span<std::byte>(exact)));
}

void TestNoAllocWhenReserved() {
    const std::vector<Triangle> tris = MakeSoup(0x5EED0001u, kSoupTriangles);
    BuildConfig cfg{};
    BuildArena arena;
    const FlatBVH src = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);

    // Reference bytes, produced outside the gate.
    std::vector<std::byte> ref(static_cast<std::size_t>(nosp::spatial::SerializedSize(src)));
    CHECK(nosp::spatial::SerializeInto(src, std::span<std::byte>(ref)));

    // Reserving slots and pre-sizing the buffer are setup and may allocate.
    std::vector<std::byte> out(ref.size());
    FlatBVH slot;
    slot.nodes.reserve(src.nodes.size());
    slot.primIndices.reserve(src.primIndices.size());

    bool wrote = false;
    NOSP_EXPECT_NO_ALLOC(wrote = nosp::spatial::SerializeInto(src, std::span<std::byte>(out)));
    CHECK(wrote);
    CHECK(out == ref);

    bool read = false;
    NOSP_EXPECT_NO_ALLOC(read = nosp::spatial::DeserializeInto(AsBytes(out), slot));
    CHECK(read);
    CHECK(SameTree(src, slot));
}

void TestCorruptRefused() {
    const std::vector<Triangle> tris = MakeSoup(0x5EED0001u, kSoupTriangles);
    const std::vector<Triangle> otherTris = MakeSoup(0x5EED0003u, kOtherSoupTriangles);
    BuildConfig cfg{};
    BuildArena arena;
    const FlatBVH src = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);
    const FlatBVH other = SplitConstrainedBuilder::BuildDefaultSAH(otherTris, cfg, arena);

    std::vector<std::byte> buf(static_cast<std::size_t>(nosp::spatial::SerializedSize(src)));
    CHECK(nosp::spatial::SerializeInto(src, std::span<std::byte>(buf)));

    // A slot that already holds a different, valid tree. Every refusal below
    // must leave it exactly as it was.
    FlatBVH slot;
    slot.nodes.reserve(src.nodes.size());
    slot.primIndices.reserve(src.primIndices.size());
    slot.nodes.assign(other.nodes.begin(), other.nodes.end());
    slot.primIndices.assign(other.primIndices.begin(), other.primIndices.end());
    const FlatBVH snapshot = slot;
    const std::size_t nodeCap = slot.nodes.capacity();
    const std::size_t primCap = slot.primIndices.capacity();

    // Flipped payload byte (inside the first node's box): CRC mismatch.
    std::vector<std::byte> flipped = buf;
    flipped[nosp::spatial::kFlatBvhHeaderBytes + 5] ^= std::byte{0x40};
    CHECK(!nosp::spatial::DeserializeInto(AsBytes(flipped), slot));
    CHECK(SameTree(slot, snapshot));

    // Flipped last payload byte (inside the prim index array).
    std::vector<std::byte> flippedTail = buf;
    flippedTail.back() ^= std::byte{0x01};
    CHECK(!nosp::spatial::DeserializeInto(AsBytes(flippedTail), slot));
    CHECK(SameTree(slot, snapshot));

    // Bad magic.
    std::vector<std::byte> badMagic = buf;
    badMagic[0] ^= std::byte{0xFF};
    CHECK(!nosp::spatial::DeserializeInto(AsBytes(badMagic), slot));
    CHECK(SameTree(slot, snapshot));

    // Bad version.
    std::vector<std::byte> badVersion = buf;
    badVersion[8] = std::byte{0x02};
    CHECK(!nosp::spatial::DeserializeInto(AsBytes(badVersion), slot));
    CHECK(SameTree(slot, snapshot));

    // Truncated: one byte short, and shorter than the header.
    CHECK(!nosp::spatial::DeserializeInto(AsBytes(buf, buf.size() - 1), slot));
    CHECK(SameTree(slot, snapshot));
    CHECK(!nosp::spatial::DeserializeInto(AsBytes(buf, 23), slot));
    CHECK(SameTree(slot, snapshot));

    // Capacity too small for the stored node count.
    FlatBVH smallNodes;
    smallNodes.nodes.reserve(src.nodes.size() / 2);
    smallNodes.primIndices.reserve(src.primIndices.size());
    CHECK(smallNodes.nodes.capacity() < src.nodes.size());
    const std::size_t smallNodeCap = smallNodes.nodes.capacity();
    CHECK(!nosp::spatial::DeserializeInto(AsBytes(buf), smallNodes));
    CHECK(smallNodes.nodes.empty());
    CHECK(smallNodes.nodes.capacity() == smallNodeCap);

    // Capacity too small for the stored prim count.
    FlatBVH smallPrims;
    smallPrims.nodes.reserve(src.nodes.size());
    smallPrims.primIndices.reserve(src.primIndices.size() / 2);
    CHECK(smallPrims.primIndices.capacity() < src.primIndices.size());
    const std::size_t smallPrimCap = smallPrims.primIndices.capacity();
    CHECK(!nosp::spatial::DeserializeInto(AsBytes(buf), smallPrims));
    CHECK(smallPrims.primIndices.empty());
    CHECK(smallPrims.primIndices.capacity() == smallPrimCap);

    // The untouched slot still decodes the good buffer afterwards.
    CHECK(nosp::spatial::DeserializeInto(AsBytes(buf), slot));
    CHECK(SameTree(slot, src));
    CHECK(slot.nodes.capacity() == nodeCap);
    CHECK(slot.primIndices.capacity() == primCap);
}

void TestEmptyTree() {
    const FlatBVH empty;
    CHECK(nosp::spatial::SerializedSize(empty) == 24);

    std::vector<std::byte> buf(24);
    CHECK(nosp::spatial::SerializeInto(empty, std::span<std::byte>(buf)));

    FlatBVH copy;
    CHECK(nosp::spatial::DeserializeInto(AsBytes(buf), copy));
    CHECK(copy.nodes.empty());
    CHECK(copy.primIndices.empty());
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();

    TestCrc();
    TestRoundTrip();
    TestSize();
    TestNoAllocWhenReserved();
    TestCorruptRefused();
    TestEmptyTree();

    const int allocFailures = nosp::test::GetFailureCount();
    std::printf("test_flatbvh_serialize: %d checks, %d failures, %d allocation violations\n",
                g_checks, g_failures, allocFailures);
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
