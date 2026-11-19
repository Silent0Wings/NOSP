// Tests for nosp::spatial SegmentCostMatrix, PerFrameCost and the SwapProvenance
// helpers (plan_path_segment_swap_scheduler.md Stage 1 Items 2 and 3, Stage 3
// rows for test_segment_cost_matrix):
//
//   costs_from_trace_ray_set | thread_invariant | save_load | provenance |
//   diag_and_from_data | per_frame_no_alloc
//
// TEST DATA: the real bunny (svmtest::Bunny, winding-repaired), a 32-pose great
// circle path, 16 x 16 Train rays per frame and 8 equal-arc segments.
//
// Harness style follows tests/spatial/SvmSurfaceTestUtil.hpp (CHECK counter,
// Finish). The zero-allocation gate comes from tests/NoAllocTestHarness.hpp.

#include "SvmSurfaceTestUtil.hpp"

#include "nosp/camera/OrbitTrajectory.hpp"
#include "nosp/spatial/PathRaySet.hpp"
#include "nosp/spatial/PathSegmentation.hpp"
#include "nosp/spatial/PathWeightedBuilder.hpp"
#include "nosp/spatial/SegmentCostMatrix.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SwapProvenance.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include "../NoAllocTestHarness.hpp"

#include <array>
#include <bit>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <span>
#include <string>
#include <utility>
#include <vector>

using nosp::camera::GreatCircleParams;
using nosp::camera::OrbitTrajectory;
using nosp::spatial::BuildArena;
using nosp::spatial::CompositeTraversalCost;
using nosp::spatial::DecodeSwapProvenance;
using nosp::spatial::DigestToHex;
using nosp::spatial::EncodeSwapProvenance;
using nosp::spatial::FirstProvenanceMismatch;
using nosp::spatial::FlatBVH;
using nosp::spatial::HexToDigest;
using nosp::spatial::kSwapProvenanceBytes;
using nosp::spatial::PathRayConfig;
using nosp::spatial::PathRaySet;
using nosp::spatial::PathSegmentation;
using nosp::spatial::PathWeightedBuilder;
using nosp::spatial::PerFrameCost;
using nosp::spatial::RayHit;
using nosp::spatial::SegmentationConfig;
using nosp::spatial::SegmentCostConfig;
using nosp::spatial::SegmentCostMatrix;
using nosp::spatial::SwapProvenance;
using nosp::spatial::TraceRaySet;
using nosp::spatial::TraversalStats;
using nosp::spatial::Triangle;

namespace {

constexpr std::uint32_t kPoses = 32;
constexpr std::uint32_t kSegments = 8;
constexpr std::uint32_t kGrid = 16;

namespace fs = std::filesystem;

struct Fixture {
    svmtest::Mesh mesh;
    std::vector<nosp::camera::OrbitPose> poses;
    PathRaySet rays;
    PathSegmentation seg;
    SegmentCostConfig cfg{};
    SwapProvenance prov{};
};

bool MakeFixture(Fixture& fx, std::string& err) {
    fx.mesh = svmtest::Bunny();
    if (fx.mesh.tris.empty()) {
        err = "bunny mesh did not load";
        return false;
    }

    GreatCircleParams gp;
    gp.count = static_cast<int>(kPoses);
    fx.poses = OrbitTrajectory::GreatCircle(fx.mesh.bounds, gp);

    PathRayConfig rc;
    rc.gridResolution = kGrid;
    if (!PathRaySet::Build(fx.poses, rc, "", fx.rays, err)) return false;

    SegmentationConfig sc;
    sc.segments = kSegments;
    if (!PathSegmentation::Build(fx.poses, fx.mesh.radius, sc, fx.seg, err)) return false;

    fx.prov.meshSha256.fill(0x11);
    fx.prov.poseSha256.fill(0x22);
    fx.prov.segmentationFp = fx.seg.Fingerprint();
    fx.prov.rayFp = fx.rays.Fingerprint();
    fx.prov.segments = kSegments;
    fx.prov.gridResolution = kGrid;
    fx.prov.alpha = fx.cfg.build.alpha;
    fx.prov.kMin = static_cast<std::uint16_t>(fx.cfg.build.kMin);
    fx.prov.builderKind = 0;
    return true;
}

std::span<const Triangle> TrisOf(const Fixture& fx) {
    return std::span<const Triangle>(fx.mesh.tris);
}

bool ReadAll(const fs::path& p, std::vector<char>& bytes) {
    std::ifstream f(p, std::ios::binary);
    if (!f) return false;
    bytes.assign(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
    return true;
}

bool WriteAll(const fs::path& p, const std::vector<char>& bytes) {
    std::ofstream f(p, std::ios::binary | std::ios::trunc);
    if (!f) return false;
    f.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    return static_cast<bool>(f);
}

bool SameBits(std::span<const double> a, std::span<const double> b) {
    if (a.size() != b.size()) return false;
    return a.empty() || std::memcmp(a.data(), b.data(), a.size_bytes()) == 0;
}

/// Builds U_i exactly as Compute does: PathWeightedBuilder on the segment's Train rays.
bool BuildSegmentTree(const Fixture& fx, std::uint32_t i, FlatBVH& tree, std::string& err) {
    const nosp::spatial::PathSegment& ps = fx.seg.Segments()[i];
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(fx.mesh.tris.size()));
    return PathWeightedBuilder::Build(TrisOf(fx), fx.rays.FrameRange(ps.firstFrame, ps.frameCount),
                                      fx.cfg.build, arena, tree, err);
}

void TestCostsFromTraceRaySet(const Fixture& fx) {
    SegmentCostMatrix m;
    std::string err;
    const bool ok = SegmentCostMatrix::Compute(TrisOf(fx), fx.rays, fx.seg, fx.cfg, fx.prov, 1, m, err);
    CHECK(ok);
    if (!ok) {
        std::fprintf(stderr, "compute: %s\n", err.c_str());
        return;
    }

    // Eight (tree, segment) cells, including the diagonal and off-diagonal ones.
    constexpr std::array<std::pair<std::uint32_t, std::uint32_t>, 8> cells = {{
        {0, 0}, {1, 5}, {2, 2}, {3, 7}, {4, 1}, {5, 3}, {6, 6}, {7, 0},
    }};
    const std::uint32_t frames = fx.rays.FrameCount();
    for (const auto& [i, s] : cells) {
        FlatBVH tree;
        CHECK(BuildSegmentTree(fx, i, tree, err));

        // Same order as Compute: frames ascending, each cost summed into its segment.
        double sum = 0.0;
        for (std::uint32_t f = 0; f < frames; ++f) {
            if (fx.seg.SegmentOfFrame(f) != s) continue;
            const TraversalStats st = TraceRaySet(tree, TrisOf(fx), fx.rays.FrameRange(f, 1));
            sum += CompositeTraversalCost(st, fx.cfg.ct, fx.cfg.ci);
        }
        CHECK(std::bit_cast<std::uint64_t>(sum) == std::bit_cast<std::uint64_t>(m.Cost(i, s)));
    }
}

void TestThreadInvariant(const Fixture& fx) {
    SegmentCostMatrix m1, m4;
    std::string err;
    CHECK(SegmentCostMatrix::Compute(TrisOf(fx), fx.rays, fx.seg, fx.cfg, fx.prov, 1, m1, err));
    CHECK(SegmentCostMatrix::Compute(TrisOf(fx), fx.rays, fx.seg, fx.cfg, fx.prov, 4, m4, err));
    CHECK(SameBits(m1.Data(), m4.Data()));

    const fs::path p1 = fs::temp_directory_path() / "nosp_test_scm_threads1.nospscm";
    const fs::path p4 = fs::temp_directory_path() / "nosp_test_scm_threads4.nospscm";
    CHECK(m1.Save(p1, err));
    CHECK(m4.Save(p4, err));

    std::vector<char> b1, b4;
    CHECK(ReadAll(p1, b1));
    CHECK(ReadAll(p4, b4));
    CHECK(!b1.empty() && b1 == b4);

    std::error_code ec;
    (void)fs::remove(p1, ec);
    (void)fs::remove(p4, ec);
}

void TestSaveLoad(const Fixture& fx) {
    SegmentCostMatrix m;
    std::string err;
    CHECK(SegmentCostMatrix::Compute(TrisOf(fx), fx.rays, fx.seg, fx.cfg, fx.prov, 2, m, err));

    const fs::path good = fs::temp_directory_path() / "nosp_test_scm_good.nospscm";
    CHECK(m.Save(good, err));

    SegmentCostMatrix back;
    CHECK(SegmentCostMatrix::Load(good, back, err));
    CHECK(back.Size() == m.Size());
    CHECK(back.Ct() == m.Ct());
    CHECK(back.Ci() == m.Ci());
    CHECK(back.Provenance() == m.Provenance());
    CHECK(SameBits(back.Data(), m.Data()));

    std::vector<char> bytes;
    CHECK(ReadAll(good, bytes));

    // A flipped byte inside the cost payload fails the CRC.
    std::vector<char> flipped = bytes;
    flipped[200] = static_cast<char>(flipped[200] ^ 0x5A);
    const fs::path bad = fs::temp_directory_path() / "nosp_test_scm_flipped.nospscm";
    CHECK(WriteAll(bad, flipped));
    SegmentCostMatrix rejected;
    CHECK(!SegmentCostMatrix::Load(bad, rejected, err));
    CHECK(rejected.Size() == 0);

    // Wrong magic is refused before anything else is read.
    std::vector<char> wrongMagic = bytes;
    wrongMagic[0] = 'X';
    CHECK(WriteAll(bad, wrongMagic));
    CHECK(!SegmentCostMatrix::Load(bad, rejected, err));

    // A truncated file no longer matches 176 + 8 N^2 + 4.
    std::vector<char> truncated = bytes;
    truncated.pop_back();
    CHECK(WriteAll(bad, truncated));
    CHECK(!SegmentCostMatrix::Load(bad, rejected, err));

    std::error_code ec;
    (void)fs::remove(good, ec);
    (void)fs::remove(bad, ec);
}

void TestProvenance() {
    SwapProvenance p;
    for (std::size_t i = 0; i < 32; ++i) {
        p.meshSha256[i] = static_cast<std::uint8_t>(i * 7 + 1);
        p.poseSha256[i] = static_cast<std::uint8_t>(i * 5 + 2);
        p.segmentationFp[i] = static_cast<std::uint8_t>(i * 3 + 3);
        p.rayFp[i] = static_cast<std::uint8_t>(i * 11 + 4);
    }
    p.segments = 64;
    p.gridResolution = 64;
    p.alpha = 0.75f;
    p.kMin = 65535;
    p.builderKind = 1;

    // Encode / decode round trip over the fixed 144-byte block.
    std::array<std::byte, kSwapProvenanceBytes> block{};
    EncodeSwapProvenance(p, block);
    CHECK(block[143] == std::byte{0});
    SwapProvenance q;
    CHECK(DecodeSwapProvenance(block, q));
    CHECK(q == p);

    // Too short, or a non-zero reserved byte, is refused.
    CHECK(!DecodeSwapProvenance(std::span<const std::byte>(block).first(kSwapProvenanceBytes - 1), q));
    block[143] = std::byte{1};
    CHECK(!DecodeSwapProvenance(block, q));

    // Mismatch names the first differing field; equal blocks give "".
    CHECK(FirstProvenanceMismatch(p, p).empty());
    {
        SwapProvenance b = p; b.meshSha256[0] = static_cast<std::uint8_t>(b.meshSha256[0] ^ 1u);
        CHECK(FirstProvenanceMismatch(p, b) == "meshSha256");
    }
    {
        SwapProvenance b = p; b.poseSha256[31] = static_cast<std::uint8_t>(b.poseSha256[31] ^ 1u);
        CHECK(FirstProvenanceMismatch(p, b) == "poseSha256");
    }
    {
        SwapProvenance b = p; b.segmentationFp[5] = static_cast<std::uint8_t>(b.segmentationFp[5] ^ 1u);
        CHECK(FirstProvenanceMismatch(p, b) == "segmentationFp");
    }
    {
        SwapProvenance b = p; b.rayFp[9] = static_cast<std::uint8_t>(b.rayFp[9] ^ 1u);
        CHECK(FirstProvenanceMismatch(p, b) == "rayFp");
    }
    {
        SwapProvenance b = p; b.segments += 1;
        CHECK(FirstProvenanceMismatch(p, b) == "segments");
    }
    {
        SwapProvenance b = p; b.gridResolution += 1;
        CHECK(FirstProvenanceMismatch(p, b) == "gridResolution");
    }
    {
        SwapProvenance b = p; b.alpha = std::nextafter(p.alpha, 1.0f);
        CHECK(FirstProvenanceMismatch(p, b) == "alpha");
    }
    {
        SwapProvenance b = p; b.kMin = 1;
        CHECK(FirstProvenanceMismatch(p, b) == "kMin");
    }
    {
        SwapProvenance b = p; b.builderKind = 0;
        CHECK(FirstProvenanceMismatch(p, b) == "builderKind");
    }

    // Digest hex round trip (lowercase, 64 chars).
    std::array<std::uint8_t, 32> d{};
    for (std::size_t i = 0; i < d.size(); ++i) d[i] = static_cast<std::uint8_t>(i * 9 + 0x80);
    const std::string hex = DigestToHex(d);
    CHECK(hex.size() == 64);
    CHECK(hex.find_first_not_of("0123456789abcdef") == std::string::npos);
    std::array<std::uint8_t, 32> back{};
    CHECK(HexToDigest(hex, back));
    CHECK(back == d);

    // Bad hex is refused: wrong length, or a non-hex character.
    CHECK(!HexToDigest("abc", back));
    CHECK(!HexToDigest(hex.substr(0, 63), back));
    std::string bad = hex;
    bad[10] = 'g';
    CHECK(!HexToDigest(bad, back));
}

void TestDiagAndFromData(const Fixture& fx) {
    SegmentCostMatrix m;
    std::string err;
    CHECK(SegmentCostMatrix::Compute(TrisOf(fx), fx.rays, fx.seg, fx.cfg, fx.prov, 1, m, err));

    CHECK(m.Size() == kSegments);
    CHECK(m.Data().size() == std::size_t(kSegments) * kSegments);
    for (std::uint32_t i = 0; i < m.Size(); ++i) {
        const double diag = m.Cost(i, i);
        CHECK(std::isfinite(diag));
        CHECK(diag > 0.0);
    }

    // FromData accepts exactly n * n values.
    const std::vector<double> nine = {1, 2, 3, 4, 5, 6, 7, 8, 9};
    const std::vector<double> eight(8, 1.0);
    SegmentCostMatrix f;
    CHECK(!SegmentCostMatrix::FromData(3, eight, 1.0, 1.2, SwapProvenance{}, f));
    CHECK(f.Size() == 0);
    CHECK(SegmentCostMatrix::FromData(3, nine, 1.0, 1.2, SwapProvenance{}, f));
    CHECK(f.Size() == 3);
    CHECK(f.Cost(2, 2) == 9.0);
    CHECK(f.Cost(0, 1) == 2.0);
}

void TestPerFrameNoAlloc(const Fixture& fx) {
    std::string err;
    FlatBVH tree;
    CHECK(BuildSegmentTree(fx, 0, tree, err));

    const std::uint32_t frames = fx.rays.FrameCount();
    std::vector<RayHit> hits(fx.rays.RaysPerFrame());
    std::vector<double> out(frames, 0.0);
    const std::span<const Triangle> tris = TrisOf(fx);
    const std::span<RayHit> hitSpan(hits);
    const std::span<double> outSpan(out);

    // First call outside the gate, so any lazy one-time setup is done.
    PerFrameCost(tree, tris, fx.rays, fx.cfg.ct, fx.cfg.ci, hitSpan, outSpan);

    nosp::test::WarmUpAllocator();
    NOSP_EXPECT_NO_ALLOC(PerFrameCost(tree, tris, fx.rays, fx.cfg.ct, fx.cfg.ci, hitSpan, outSpan));
    CHECK(nosp::test::GetFailureCount() == 0);

    // Every frame cost is finite and positive: each ray tests at least the root box.
    for (double v : out) {
        CHECK(std::isfinite(v));
        CHECK(v > 0.0);
    }
}

} // namespace

int main() {
    Fixture fx;
    std::string err;
    if (!MakeFixture(fx, err)) {
        std::fprintf(stderr, "fixture: %s\n", err.c_str());
        return 1;
    }

    TestCostsFromTraceRaySet(fx);
    TestThreadInvariant(fx);
    TestSaveLoad(fx);
    TestProvenance();
    TestDiagAndFromData(fx);
    TestPerFrameNoAlloc(fx);

    const int svmFailures = svmtest::Finish("test_segment_cost_matrix");
    return (svmFailures != 0 || nosp::test::GetFailureCount() > 0) ? 1 : 0;
}
