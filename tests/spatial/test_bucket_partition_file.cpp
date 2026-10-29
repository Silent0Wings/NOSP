// Tests for the `.nospbkt` codec of nosp::spatial::BucketPartitionCache (backlog
// cached-partition-buckets, sub-task bucket-partition-cache): Save / Load.
//
//  round_trip         planes, cube map, centre and hashes survive; the loaded trees are bit-equal to
//                     the built ones; Lookup agrees on a camera sweep; Update (hysteresis) replays equal
//  layout             size = header + 16 B per plane + 6*64*64 cube bytes + 4 CRC; magic "NOSPBKT\0"
//  crc_refusal        a flipped byte anywhere (header, plane, cube map, CRC itself) is refused
//  version_refusal    version 2 with a valid CRC is refused as "unsupported version"
//  bad_magic          wrong magic with a valid CRC is refused as "bad magic"
//  dimension_refusal  a 6x32x32 cube header with a valid CRC is refused
//  range_refusal      a cube byte >= bucket count with a valid CRC is refused
//  truncation         every prefix length of a few sizes is refused (never reads past the end)
//  mesh_mismatch      a wrong expected mesh hash is refused with "mesh mismatch"; 0 skips the check
//  missing_file       an absent path throws
//  reset_state        ResetRuntimeState re-initialises hysteresis and telemetry, keeps trees and cube map

#include "nosp/math/Crc32.hpp"
#include "nosp/spatial/BucketPartitionCache.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;
namespace fs = std::filesystem;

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

/// Evaluates `expr`; true when it threw std::runtime_error whose message contains `needle`.
#define THROWS_WITH(expr, needle)                                                                \
    [&]() {                                                                                      \
        try {                                                                                    \
            (void)(expr);                                                                        \
        } catch (const std::runtime_error& e) {                                                  \
            return std::string(e.what()).find(needle) != std::string::npos;                      \
        } catch (...) {                                                                          \
            return false;                                                                        \
        }                                                                                        \
        return false;                                                                            \
    }()

std::vector<Triangle> MakeMesh(std::uint32_t count) {
    std::uint32_t state = 777u;
    auto nextF = [&state]() {
        state = state * 1664525u + 1013904223u;
        return static_cast<float>(state >> 8) / static_cast<float>(1u << 24) * 2.0f - 1.0f;
    };
    std::vector<Triangle> tris;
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

std::vector<std::uint8_t> ReadAll(const fs::path& p) {
    std::ifstream in(p, std::ios::binary);
    return std::vector<std::uint8_t>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

void WriteAll(const fs::path& p, const std::vector<std::uint8_t>& bytes) {
    std::ofstream out(p, std::ios::binary | std::ios::trunc);
    out.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
}

/// Recomputes the trailing CRC so a deliberately edited payload reaches the field checks.
void FixCrc(std::vector<std::uint8_t>& bytes) {
    const std::uint32_t crc = nosp::math::Crc32(bytes.data(), bytes.size() - 4);
    std::memcpy(bytes.data() + bytes.size() - 4, &crc, 4);
}

constexpr std::uint64_t kMeshHash = 0x1122334455667788ull;
constexpr std::uint64_t kProvenance = 0xAABBCCDDull;
constexpr std::size_t kHeader = 8 + 4 + 8 + 8 + 12 + 4 + 4 + 4; // magic, version, 2 hashes, centre, faces, res, count

struct Fixture {
    std::vector<Triangle> tris = MakeMesh(96);
    std::vector<SplitPlane> planes;
    std::vector<Vector3> labels;
    std::vector<std::uint8_t> labelBuckets;
    BucketPartitionCache cache;
    fs::path dir = fs::temp_directory_path() / "nosp_bucket_file_test";
    fs::path file;

    Fixture() {
        fs::create_directories(dir);
        file = dir / "fixture.nospbkt";
        const BoundingBox bounds = BoundsOf(tris);
        planes.push_back(SplitPlane::AxisAligned(0, bounds, 0.5f));
        planes.push_back(SplitPlane::AxisAligned(1, bounds, 0.4f));
        planes.push_back(SplitPlane::AxisAligned(2, bounds, 0.6f));
        labels = { Vector3{ 3.0f, 0.0f, 0.0f }, Vector3{ -3.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 3.0f, 0.0f },
                   Vector3{ 0.0f, 0.0f, -3.0f } };
        labelBuckets = { 0, 1, 2, 0 };
        cache = BucketPartitionCache::Build(tris, planes, labels, labelBuckets, Vector3{ 0.1f, 0.2f, 0.3f });
        cache.Save(file, kMeshHash, kProvenance);
    }
};

void TestRoundTripAndLayout(const Fixture& f) {
    const std::vector<std::uint8_t> bytes = ReadAll(f.file);
    CHECK(bytes.size() == kHeader + 3 * 16 + 6 * 64 * 64 + 4);
    CHECK(std::memcmp(bytes.data(), "NOSPBKT\0", 8) == 0);

    const BucketPartitionCache loaded = BucketPartitionCache::Load(f.file, f.tris, kMeshHash);
    CHECK(loaded.BucketCount() == 3);
    CHECK(loaded.FileMeshHash() == kMeshHash);
    CHECK(loaded.FileProvenanceHash() == kProvenance);
    CHECK(loaded.Center().x == 0.1f && loaded.Center().y == 0.2f && loaded.Center().z == 0.3f);
    CHECK(loaded.Planes().size() == 3);
    for (std::size_t k = 0; k < 3; ++k) {
        CHECK(std::memcmp(&loaded.Planes()[k].normal, &f.planes[k].normal, sizeof(Vector3)) == 0);
        CHECK(loaded.Planes()[k].d == f.planes[k].d);
    }
    CHECK(loaded.CubeMap().size() == f.cache.CubeMap().size());
    CHECK(std::memcmp(loaded.CubeMap().data(), f.cache.CubeMap().data(), loaded.CubeMap().size()) == 0);

    // Trees are rebuilt from the planes with the same builder: bit-equal to the built ones.
    for (std::uint8_t s = 0; s < 3; ++s) {
        const FlatBVH& a = loaded.Tree(s);
        const FlatBVH& b = f.cache.Tree(s);
        CHECK(a.nodes.size() == b.nodes.size());
        CHECK(a.primIndices == b.primIndices);
        CHECK(a.nodes.size() == b.nodes.size() &&
              std::memcmp(a.nodes.data(), b.nodes.data(), a.nodes.size() * sizeof(BvhNode)) == 0);
    }
    CHECK(loaded.TreeMemoryBytes() == f.cache.TreeMemoryBytes());

    // Lookup and hysteresis agree on a camera sweep around the centre.
    BucketPartitionCache a = f.cache;
    BucketPartitionCache b = BucketPartitionCache::Load(f.file, f.tris);
    int lookupAgree = 0, activeAgree = 0, total = 0;
    for (int i = 0; i < 400; ++i) {
        const float az = 0.07f * static_cast<float>(i);
        const float el = 0.9f * std::sin(0.031f * static_cast<float>(i));
        const Camera3D cam = CameraAt(Vector3{ 4.0f * std::cos(el) * std::cos(az), 4.0f * std::sin(el),
                                               4.0f * std::cos(el) * std::sin(az) });
        ++total;
        lookupAgree += a.Lookup(cam) == b.Lookup(cam);
        (void)a.Update(cam);
        (void)b.Update(cam);
        activeAgree += a.ActiveBucket() == b.ActiveBucket();
    }
    CHECK(lookupAgree == total);
    CHECK(activeAgree == total);
    CHECK(a.Telemetry().flips == b.Telemetry().flips);
    CHECK(a.Telemetry().flips > 0); // the sweep does cross region borders
}

void TestCrcRefusal(const Fixture& f) {
    const std::vector<std::uint8_t> good = ReadAll(f.file);
    const std::size_t offsets[] = { 0, 9, 12, 21, 30, 40, 52, kHeader, kHeader + 5, kHeader + 3 * 16,
                                    kHeader + 3 * 16 + 1000, good.size() - 5, good.size() - 4, good.size() - 1 };
    int refused = 0;
    for (const std::size_t off : offsets) {
        std::vector<std::uint8_t> bad = good;
        bad[off] ^= 0x40u;
        const fs::path p = f.dir / "bad_crc.nospbkt";
        WriteAll(p, bad);
        try {
            (void)BucketPartitionCache::Load(p, f.tris);
        } catch (const std::runtime_error&) {
            ++refused;
        }
    }
    CHECK(refused == static_cast<int>(sizeof(offsets) / sizeof(offsets[0])));
    // The message names the CRC when the magic is intact.
    std::vector<std::uint8_t> bad = good;
    bad[kHeader + 7] ^= 0x01u;
    const fs::path p = f.dir / "bad_crc2.nospbkt";
    WriteAll(p, bad);
    CHECK(THROWS_WITH(BucketPartitionCache::Load(p, f.tris), "CRC"));
}

void TestVersionAndFieldRefusals(const Fixture& f) {
    const std::vector<std::uint8_t> good = ReadAll(f.file);
    const fs::path p = f.dir / "edited.nospbkt";

    { // version 2, CRC recomputed: only the version check can refuse it
        std::vector<std::uint8_t> v = good;
        const std::uint32_t two = 2;
        std::memcpy(v.data() + 8, &two, 4);
        FixCrc(v);
        WriteAll(p, v);
        CHECK(THROWS_WITH(BucketPartitionCache::Load(p, f.tris), "unsupported version 2"));
    }
    { // version 0
        std::vector<std::uint8_t> v = good;
        const std::uint32_t zero = 0;
        std::memcpy(v.data() + 8, &zero, 4);
        FixCrc(v);
        WriteAll(p, v);
        CHECK(THROWS_WITH(BucketPartitionCache::Load(p, f.tris), "unsupported version 0"));
    }
    { // bad magic, valid CRC
        std::vector<std::uint8_t> v = good;
        v[0] = 'X';
        FixCrc(v);
        WriteAll(p, v);
        CHECK(THROWS_WITH(BucketPartitionCache::Load(p, f.tris), "bad magic"));
    }
    { // resolution 32 in the header, valid CRC
        std::vector<std::uint8_t> v = good;
        const std::uint32_t res = 32;
        std::memcpy(v.data() + 8 + 4 + 8 + 8 + 12 + 4, &res, 4);
        FixCrc(v);
        WriteAll(p, v);
        CHECK(THROWS_WITH(BucketPartitionCache::Load(p, f.tris), "cube map is"));
    }
    { // bucket count 0 / 256, valid CRC
        for (const std::uint32_t count : { 0u, 256u }) {
            std::vector<std::uint8_t> v = good;
            std::memcpy(v.data() + kHeader - 4, &count, 4);
            FixCrc(v);
            WriteAll(p, v);
            CHECK(THROWS_WITH(BucketPartitionCache::Load(p, f.tris), "out of range"));
        }
    }
    { // a cube byte naming bucket 3 when only 3 exist (ids 0..2), valid CRC
        std::vector<std::uint8_t> v = good;
        v[kHeader + 3 * 16 + 17] = 3;
        FixCrc(v);
        WriteAll(p, v);
        CHECK(THROWS_WITH(BucketPartitionCache::Load(p, f.tris), "cube map names bucket 3"));
    }
    { // size not matching the declared count (one extra byte before the CRC), valid CRC
        std::vector<std::uint8_t> v = good;
        v.insert(v.end() - 4, std::uint8_t{ 0 });
        FixCrc(v);
        WriteAll(p, v);
        CHECK(THROWS_WITH(BucketPartitionCache::Load(p, f.tris), "size"));
    }
}

void TestTruncation(const Fixture& f) {
    const std::vector<std::uint8_t> good = ReadAll(f.file);
    const fs::path p = f.dir / "trunc.nospbkt";
    int refused = 0, tried = 0;
    for (const std::size_t len : { std::size_t{ 0 }, std::size_t{ 7 }, std::size_t{ 8 }, kHeader - 1, kHeader, kHeader + 4,
                                   good.size() / 2, good.size() - 1 }) {
        std::vector<std::uint8_t> cut(good.begin(), good.begin() + static_cast<std::ptrdiff_t>(len));
        WriteAll(p, cut);
        ++tried;
        try {
            (void)BucketPartitionCache::Load(p, f.tris);
        } catch (const std::runtime_error&) {
            ++refused;
        }
    }
    CHECK(refused == tried);
}

void TestMeshMismatchAndMissing(const Fixture& f) {
    CHECK(THROWS_WITH(BucketPartitionCache::Load(f.file, f.tris, kMeshHash + 1), "mesh mismatch"));
    // 0 = no expectation: loads (this is how the unit fixtures load)
    const BucketPartitionCache ok = BucketPartitionCache::Load(f.file, f.tris, 0);
    CHECK(ok.BucketCount() == 3);
    CHECK(THROWS_WITH(BucketPartitionCache::Load(f.dir / "does_not_exist.nospbkt", f.tris), "cannot open"));
}

void TestResetState(const Fixture& f) {
    BucketPartitionCache c = BucketPartitionCache::Load(f.file, f.tris);
    const Camera3D plusX = CameraAt(Vector3{ 4.0f, 0.2f, 0.1f });
    const Camera3D minusX = CameraAt(Vector3{ -4.0f, 0.2f, 0.1f });
    (void)c.Update(plusX);
    const std::uint8_t first = c.ActiveBucket();
    for (int i = 0; i < 6; ++i) (void)c.Update(minusX);
    CHECK(c.Telemetry().flips >= 1);
    CHECK(c.ActiveBucket() != first);
    const std::size_t cubeBefore = c.CubeMap().size();
    c.ResetRuntimeState();
    CHECK(c.Telemetry().lookups == 0 && c.Telemetry().flips == 0 && c.Telemetry().heldFrames == 0);
    CHECK(c.CubeMap().size() == cubeBefore && c.BucketCount() == 3);
    // After a reset the next Update initialises straight to the camera's bucket (no hysteresis hold).
    (void)c.Update(plusX);
    CHECK(c.ActiveBucket() == first);
    CHECK(c.Telemetry().flips == 0);
}

} // namespace

int main() {
    const Fixture f;
    TestRoundTripAndLayout(f);
    TestCrcRefusal(f);
    TestVersionAndFieldRefusals(f);
    TestTruncation(f);
    TestMeshMismatchAndMissing(f);
    TestResetState(f);
    std::error_code ec;
    fs::remove_all(f.dir, ec);
    std::printf("bucket_partition_file: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
