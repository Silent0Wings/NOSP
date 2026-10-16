// Swap bucket builder suite (plan_path_segment_swap_scheduler.md Stage 3):
// K-medoids fixture, bucket selection on the bunny (K = 5), tree equality with
// fresh builds (Disk and Ram stores), the cost table, zero-allocation tree
// loads, and corruption / provenance refusals.

#include "../NoAllocTestHarness.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/OrbitTrajectory.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/MeshWindingCheck.hpp"
#include "nosp/spatial/PathRaySet.hpp"
#include "nosp/spatial/PathSegmentation.hpp"
#include "nosp/spatial/PathWeightedBuilder.hpp"
#include "nosp/spatial/SegmentCostMatrix.hpp"
#include "nosp/spatial/SwapBucket.hpp"
#include "nosp/spatial/SwapProvenance.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <span>
#include <string>
#include <vector>

namespace {

int g_checks = 0;
int g_failures = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

namespace fs = std::filesystem;
namespace spatial = nosp::spatial;
namespace camera = nosp::camera;

constexpr std::uint32_t kNoSegment = 0xFFFFFFFFu;
constexpr std::size_t kEntry0FlagsOffset = 168 + 4;  // header entry 0, flags field

struct BunnyMesh {
    std::vector<spatial::Triangle> tris;
    BoundingBox bounds{};
    float radius = 1.0f;
};

BunnyMesh LoadBunny() {
    BunnyMesh m;
    const std::string path = nosp::render::ResolveAssetPath("external/3d/bunny.obj.txt");
    if (path.empty()) return m;
    auto load = nosp::render::LoadObjMesh(path);
    if (!load.ok || load.mesh.Empty()) return m;
    m.bounds = load.mesh.bounds;
    m.radius = load.mesh.BoundingRadius();
    (void)spatial::MeshWindingCheck::CheckAndRepair(load.mesh.triangles, m.tris);
    return m;
}

struct Fixture {
    BunnyMesh mesh;
    spatial::PathRaySet rays;
    spatial::PathSegmentation seg;
    spatial::SegmentCostConfig cfg{};
    spatial::SegmentCostMatrix matrix;
    spatial::SwapBucket bucket;
    std::vector<spatial::FlatBVH> trees;
};

spatial::SwapProvenance MakeProvenance(const Fixture& f) {
    spatial::SwapProvenance p;
    p.segmentationFp = f.seg.Fingerprint();
    p.rayFp = f.rays.Fingerprint();
    p.segments = f.seg.SegmentCount();
    p.gridResolution = f.rays.Config().gridResolution;
    p.alpha = f.cfg.build.alpha;
    p.kMin = static_cast<std::uint16_t>(std::min<std::uint32_t>(f.cfg.build.kMin, 0xFFFFu));
    p.builderKind = 0;
    return p;
}

// Bunny, GreatCircle 40 poses, 16 x 16 grid, N = 10 segments, K = 5 bucket.
bool BuildFixture(Fixture& f, std::string& err) {
    f.mesh = LoadBunny();
    if (f.mesh.tris.empty()) {
        err = "bunny failed to load";
        return false;
    }
    camera::GreatCircleParams gp;
    gp.count = 40;
    const std::vector<camera::OrbitPose> poses = camera::OrbitTrajectory::GreatCircle(f.mesh.bounds, gp);

    spatial::PathRayConfig rc;
    rc.gridResolution = 16;
    if (!spatial::PathRaySet::Build(poses, rc, "", f.rays, err)) return false;

    spatial::SegmentationConfig sc;
    sc.segments = 10;
    if (!spatial::PathSegmentation::Build(poses, f.mesh.radius, sc, f.seg, err)) return false;

    const spatial::SwapProvenance prov = MakeProvenance(f);
    if (!spatial::SegmentCostMatrix::Compute(f.mesh.tris, f.rays, f.seg, f.cfg, prov, 2, f.matrix, err)) {
        return false;
    }
    return spatial::BuildSwapBucket(f.mesh.tris, f.rays, f.seg, f.matrix, f.cfg, spatial::kSwapBucketK, f.bucket,
                                    f.trees, err);
}

/// Node-by-node equality (box compared bitwise).
bool SameTree(const spatial::FlatBVH& a, const spatial::FlatBVH& b) {
    if (a.nodes.size() != b.nodes.size() || a.primIndices != b.primIndices) return false;
    for (std::size_t i = 0; i < a.nodes.size(); ++i) {
        const spatial::BvhNode& x = a.nodes[i];
        const spatial::BvhNode& y = b.nodes[i];
        if (std::memcmp(&x.box, &y.box, sizeof(BoundingBox)) != 0) return false;
        if (x.leftOrFirst != y.leftOrFirst || x.count != y.count || x.axis != y.axis || x.pad != y.pad) {
            return false;
        }
    }
    return true;
}

/// Concatenation of the group's segment rays in segment order.
std::vector<Ray> PooledRays(const Fixture& f, std::uint32_t group) {
    std::vector<Ray> out;
    const auto segs = f.seg.Segments();
    for (std::uint32_t s = 0; s < f.seg.SegmentCount(); ++s) {
        if (f.bucket.group[s] != group) continue;
        const auto r = f.rays.FrameRange(segs[s].firstFrame, segs[s].frameCount);
        out.insert(out.end(), r.begin(), r.end());
    }
    return out;
}

bool FreshBuild(const Fixture& f, std::span<const Ray> rays, spatial::FlatBVH& out) {
    spatial::BuildArena arena;
    std::string err;
    return spatial::PathWeightedBuilder::Build(f.mesh.tris, rays, f.cfg.build, arena, out, err);
}

std::vector<char> ReadAll(const fs::path& p) {
    std::ifstream in(p, std::ios::binary);
    return std::vector<char>(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
}

void WriteAll(const fs::path& p, const std::vector<char>& bytes) {
    std::ofstream out(p, std::ios::binary);
    out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
}

// ---- tests ----------------------------------------------------------------

void TestPamFixture() {
    // Two clusters {0..3} and {4..7}. d(i, s) = 0 on the diagonal, 0.1 + 0.01 i
    // within a cluster, 1.0 across clusters. Expected: medoids {0, 4}.
    constexpr std::uint32_t kN = 8;
    std::vector<double> d(std::size_t{kN} * kN);
    const auto cluster = [](std::uint32_t x) { return x < 4 ? 0 : 1; };
    for (std::uint32_t i = 0; i < kN; ++i) {
        for (std::uint32_t s = 0; s < kN; ++s) {
            double v = 1.0;
            if (i == s) {
                v = 0.0;
            } else if (cluster(i) == cluster(s)) {
                v = 0.1 + 0.01 * double(i);
            }
            d[std::size_t{i} * kN + s] = v;
        }
    }

    const spatial::PamResult r1 = spatial::KMedoids(d, kN, 1);
    const std::vector<std::uint32_t> want1m = {0};
    const std::vector<std::uint32_t> want1a(kN, 0u);
    CHECK(r1.medoids == want1m);
    CHECK(r1.assignment == want1a);

    const spatial::PamResult r2 = spatial::KMedoids(d, kN, 2);
    const std::vector<std::uint32_t> want2m = {0, 4};
    const std::vector<std::uint32_t> want2a = {0, 0, 0, 0, 1, 1, 1, 1};
    CHECK(r2.medoids == want2m);
    CHECK(r2.assignment == want2a);

    const spatial::PamResult r8 = spatial::KMedoids(d, kN, 8);
    std::vector<std::uint32_t> ident(kN, 0u);
    for (std::uint32_t i = 0; i < kN; ++i) ident[i] = i;
    CHECK(r8.medoids == ident);
    CHECK(r8.assignment == ident);

    CHECK(spatial::KMedoids(d, kN, 0).medoids.empty());
    CHECK(spatial::KMedoids(d, kN, 0).assignment.empty());
    CHECK(spatial::KMedoids(d, kN, kN + 1).medoids.empty());
    CHECK(spatial::KMedoids(d, kN, kN + 1).assignment.empty());
}

void TestKIsFive(const Fixture& f) {
    const std::uint32_t n = f.seg.SegmentCount();
    CHECK(f.bucket.k == 5);
    CHECK(f.bucket.n == n);
    CHECK(f.bucket.entries.size() == 6);
    CHECK(f.trees.size() == 6);
    CHECK(f.bucket.group.size() == n);

    std::vector<std::uint32_t> members(5, 0u);
    bool groupsInRange = true;
    for (std::uint32_t s = 0; s < n; ++s) {
        if (f.bucket.group[s] >= 5) {
            groupsInRange = false;
        } else {
            ++members[f.bucket.group[s]];
        }
    }
    CHECK(groupsInRange);
    std::uint32_t total = 0;
    for (const std::uint32_t c : members) total += c;
    CHECK(total == n);

    bool medoidsDistinct = true;
    for (std::uint32_t i = 0; i < 5; ++i) {
        if (f.bucket.entries[i].medoidSegment >= n) medoidsDistinct = false;
        for (std::uint32_t j = 0; j < i; ++j) {
            if (f.bucket.entries[i].medoidSegment == f.bucket.entries[j].medoidSegment) medoidsDistinct = false;
        }
    }
    CHECK(medoidsDistinct);
    CHECK(f.bucket.entries[5].medoidSegment == kNoSegment);
    CHECK((f.bucket.entries[5].flags & 0x2u) != 0u);
}

void TestBucketTreesEqualFreshBuild(Fixture& f, const fs::path& file) {
    std::string err;
    const spatial::SwapProvenance expected = f.bucket.prov;
    const std::uint32_t K = f.bucket.k;
    const auto segs = f.seg.Segments();

    for (const spatial::BucketStore store : {spatial::BucketStore::Disk, spatial::BucketStore::Ram}) {
        spatial::SwapBucketFile reader;
        const bool opened = reader.Open(file, store, &expected, err);
        CHECK(opened);
        if (!opened) {
            std::fprintf(stderr, "Open: %s\n", err.c_str());
            continue;
        }

        spatial::FlatBVH slot;
        reader.ReserveSlot(slot);
        std::vector<std::byte> scratch(static_cast<std::size_t>(reader.Header().MaxTreeBytes()));
        for (std::uint32_t i = 0; i <= K; ++i) {
            CHECK(reader.LoadTree(i, scratch, slot));
            CHECK(SameTree(slot, f.trees[i]));

            const spatial::SwapBucketEntry& e = f.bucket.entries[i];
            std::vector<Ray> src;
            if (i == K) {
                const auto all = f.rays.Rays();
                src.assign(all.begin(), all.end());
            } else if ((e.flags & 0x1u) != 0u) {
                src = PooledRays(f, i);
            } else {
                const auto r = f.rays.FrameRange(segs[e.medoidSegment].firstFrame, segs[e.medoidSegment].frameCount);
                src.assign(r.begin(), r.end());
            }
            spatial::FlatBVH fresh;
            CHECK(FreshBuild(f, src, fresh));
            CHECK(SameTree(slot, fresh));
        }
    }
}

void TestCostTable(const Fixture& f) {
    const std::uint32_t n = f.seg.SegmentCount();
    const auto segs = f.seg.Segments();
    std::vector<spatial::RayHit> hits(f.rays.RaysPerFrame());
    std::vector<double> frameCost(f.rays.FrameCount(), 0.0);

    for (std::uint32_t k = 0; k <= f.bucket.k; ++k) {
        spatial::PerFrameCost(f.trees[k], f.mesh.tris, f.rays, f.cfg.ct, f.cfg.ci, hits, frameCost);
        for (std::uint32_t s = 0; s < n; ++s) {
            double acc = 0.0;
            const std::uint32_t end = segs[s].firstFrame + segs[s].frameCount;
            for (std::uint32_t fr = segs[s].firstFrame; fr < end; ++fr) acc += frameCost[fr];
            CHECK(acc == f.bucket.cost[std::size_t{k} * n + s]);
        }
    }
}

void TestNoAllocLoads(const Fixture& f, const fs::path& file) {
    const std::uint32_t K = f.bucket.k;
    for (const spatial::BucketStore store : {spatial::BucketStore::Disk, spatial::BucketStore::Ram}) {
        spatial::SwapBucketFile reader;
        std::string err;
        const bool opened = reader.Open(file, store, nullptr, err);
        CHECK(opened);
        if (!opened) continue;

        spatial::FlatBVH slot;
        reader.ReserveSlot(slot);
        std::vector<std::byte> scratch(static_cast<std::size_t>(reader.Header().MaxTreeBytes()));
        bool ok = true;
        NOSP_EXPECT_NO_ALLOC({
            for (std::uint32_t i = 0; i <= K; ++i) {
                ok = reader.LoadTree(i, scratch, slot) && ok;
            }
        });
        CHECK(ok);
        CHECK(SameTree(slot, f.trees[K]));
    }
}

void TestCorruption(const Fixture& f, const fs::path& dir, const fs::path& good) {
    const std::vector<char> bytes = ReadAll(good);
    CHECK(!bytes.empty());
    std::string err;

    {
        // Flipped header byte (flags of entry 0, covered by the header CRC).
        std::vector<char> bad = bytes;
        bad[kEntry0FlagsOffset] = static_cast<char>(bad[kEntry0FlagsOffset] ^ 0x01);
        const fs::path p = dir / "bad_header.nospswb";
        WriteAll(p, bad);
        spatial::SwapBucketFile reader;
        CHECK(!reader.Open(p, spatial::BucketStore::Disk, nullptr, err));
        CHECK(!err.empty());
    }

    {
        // Flipped byte inside the last tree (the whole-path entry). The header
        // CRC does not cover trees, so Open succeeds and LoadTree refuses.
        std::vector<char> bad = bytes;
        bad.back() = static_cast<char>(bad.back() ^ 0xFF);
        const fs::path p = dir / "bad_tree.nospswb";
        WriteAll(p, bad);
        spatial::SwapBucketFile reader;
        const bool opened = reader.Open(p, spatial::BucketStore::Disk, nullptr, err);
        CHECK(opened);
        if (!opened) return;

        spatial::FlatBVH slot;
        reader.ReserveSlot(slot);
        std::vector<std::byte> scratch(static_cast<std::size_t>(reader.Header().MaxTreeBytes()));
        CHECK(reader.LoadTree(0, scratch, slot));
        const spatial::FlatBVH before = slot;
        CHECK(!reader.LoadTree(f.bucket.k, scratch, slot));
        CHECK(SameTree(slot, before));
    }

    {
        // Expected provenance differs in one field: refused, error names it.
        spatial::SwapProvenance expected = f.bucket.prov;
        expected.segments += 1;
        spatial::SwapBucketFile reader;
        CHECK(!reader.Open(good, spatial::BucketStore::Disk, &expected, err));
        CHECK(err.find("segments") != std::string::npos);
    }
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    TestPamFixture();

    Fixture f;
    std::string err;
    if (!BuildFixture(f, err)) {
        std::fprintf(stderr, "fixture failed: %s\n", err.c_str());
        return 1;
    }
    TestKIsFive(f);

    const fs::path dir = fs::temp_directory_path() / "nosp_swap_bucket_test";
    std::error_code ec;
    fs::create_directories(dir, ec);
    const fs::path file = dir / "bunny_k5.nospswb";
    if (!spatial::SaveSwapBucket(file, f.bucket, f.trees, err)) {
        std::fprintf(stderr, "save failed: %s\n", err.c_str());
        fs::remove_all(dir, ec);
        return 1;
    }

    TestBucketTreesEqualFreshBuild(f, file);
    TestCostTable(f);
    TestNoAllocLoads(f, file);
    TestCorruption(f, dir, file);

    fs::remove_all(dir, ec);
    std::printf("swap_bucket_builder: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0 && nosp::test::GetFailureCount() == 0) ? 0 : 1;
}
