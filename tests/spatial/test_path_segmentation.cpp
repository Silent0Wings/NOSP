// Unit tests for nosp::spatial::PathSegmentation (plan_path_segment_swap_scheduler.md
// Stage 3). Plain CHECK counter style; the header is deliberately not included
// (it pulls render dependencies) so this file stays a pure math test.

#include "nosp/spatial/PathSegmentation.hpp"

#include "../NoAllocTestHarness.hpp"

#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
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

using nosp::spatial::PathSegmentation;
using nosp::spatial::SegmentationConfig;

/// Pose at `position` looking along `dir` (target = position + dir), up = +Y.
nosp::camera::OrbitPose MakePose(int index, Vector3 position, Vector3 dir) {
    nosp::camera::OrbitPose pose{};
    pose.index = index;
    pose.position = position;
    pose.target = { position.x + dir.x, position.y + dir.y, position.z + dir.z };
    pose.up = { 0.0f, 1.0f, 0.0f };
    pose.camera.position = pose.position;
    pose.camera.target = pose.target;
    pose.camera.up = pose.up;
    pose.camera.fovy = 45.0f;
    pose.camera.projection = CAMERA_PERSPECTIVE;
    return pose;
}

/// Straight path along +X with constant view direction -Z. Step 0.5 is exact in
/// float32 and the direction is exact, so the arc is reproduced without rounding.
std::vector<nosp::camera::OrbitPose> StraightPath(int frames, float step) {
    std::vector<nosp::camera::OrbitPose> poses;
    poses.reserve(static_cast<std::size_t>(frames));
    for (int f = 0; f < frames; ++f) {
        poses.push_back(MakePose(f, { step * static_cast<float>(f), 0.0f, 0.0f }, { 0.0f, 0.0f, -1.0f }));
    }
    return poses;
}

std::array<std::uint8_t, 32> ZeroDigest() {
    return std::array<std::uint8_t, 32>{};
}

// 1. Equal arc cut on a straight constant-speed path.
// Arc of frame f is f/639 (639 unit steps), so the frame at arc s/64 is the first
// frame f with f/639 >= s/64, i.e. f >= 9.984375 s. For s = 1..63 that is 10 s
// exactly, so every segment starts on frame 10 s and holds 10 frames (the last
// one ends at frame 640). arcStart(s) is FrameArc[10 s] exactly; it differs from
// s/64 by at most one frame step, 1/639.
void TestEqualArcCut() {
    const std::uint32_t N = 64;
    const std::vector<nosp::camera::OrbitPose> poses = StraightPath(640, 0.5f);
    SegmentationConfig cfg;
    cfg.segments = N;
    PathSegmentation seg;
    std::string err;
    const bool ok = PathSegmentation::Build(poses, 1.0f, cfg, seg, err);
    CHECK(ok);
    CHECK(seg.SegmentCount() == N);
    CHECK(seg.FrameCount() == 640u);

    const auto segs = seg.Segments();
    const auto frameArc = seg.FrameArc();
    for (std::uint32_t s = 0; s < N; ++s) {
        CHECK(segs[s].frameCount == 10u);
        CHECK(segs[s].firstFrame == 10u * s);
        CHECK(segs[s].arcStart == frameArc[10u * s]);
        CHECK(std::fabs(segs[s].arcStart - static_cast<float>(s) / 64.0f) <= 1.0f / 639.0f + 1e-6f);
        const float expectedEnd = (s + 1 < N) ? segs[s + 1].arcStart : 1.0f;
        CHECK(segs[s].arcEnd == expectedEnd);
    }
    CHECK(segs[N - 1].arcEnd == 1.0f);
}

// 2. Pure in-place rotation (fixed position, view direction sweeps 0.02 rad per
// frame over 100 frames) still advances the arc, so the cut is not degenerate.
void TestRotationAdvancesArc() {
    const std::uint32_t N = 10;
    std::vector<nosp::camera::OrbitPose> poses;
    for (int f = 0; f < 100; ++f) {
        const float phi = 0.02f * static_cast<float>(f);
        const Vector3 dir = { std::cos(phi), 0.0f, std::sin(phi) };
        poses.push_back(MakePose(f, { 0.0f, 0.0f, 0.0f }, dir));
    }
    SegmentationConfig cfg;
    cfg.segments = N;
    cfg.angularWeight = 1.0f;
    PathSegmentation seg;
    std::string err;
    const bool ok = PathSegmentation::Build(poses, 1.0f, cfg, seg, err);
    CHECK(ok);
    CHECK(seg.SegmentCount() == N);

    const auto frameArc = seg.FrameArc();
    CHECK(frameArc.size() == 100u);
    CHECK(frameArc[1] > frameArc[0]); // non-zero total arc
    CHECK(frameArc[99] == 1.0f);

    std::uint32_t total = 0;
    for (const auto& s : seg.Segments()) {
        CHECK(s.frameCount >= 1u);
        CHECK(s.frameCount >= 9u && s.frameCount <= 11u); // 10 +- 1
        total += s.frameCount;
    }
    CHECK(total == 100u);
}

// 3. Fewer frames than segments is refused, with an error and an empty result.
void TestTooFewFramesRefused() {
    const std::vector<nosp::camera::OrbitPose> poses = StraightPath(5, 0.5f);
    SegmentationConfig cfg;
    cfg.segments = 8;
    PathSegmentation seg;
    std::string err;
    const bool ok = PathSegmentation::Build(poses, 1.0f, cfg, seg, err);
    CHECK(!ok);
    CHECK(!err.empty());
    CHECK(seg.SegmentCount() == 0u);
    CHECK(seg.FrameCount() == 0u);
}

// 4. Frame and arc lookups agree on a path with non-uniform speed (accelerating
// along +X), and the segment frame ranges are contiguous and cover every frame.
void TestFrameArcConsistency() {
    const std::uint32_t N = 16;
    const int frames = 200;
    std::vector<nosp::camera::OrbitPose> poses;
    for (int f = 0; f < frames; ++f) {
        const float x = 0.01f * static_cast<float>(f) * static_cast<float>(f);
        poses.push_back(MakePose(f, { x, 0.0f, 0.0f }, { 0.0f, 0.0f, -1.0f }));
    }
    SegmentationConfig cfg;
    cfg.segments = N;
    PathSegmentation seg;
    std::string err;
    const bool ok = PathSegmentation::Build(poses, 1.0f, cfg, seg, err);
    CHECK(ok);
    CHECK(seg.FrameCount() == static_cast<std::uint32_t>(frames));

    const auto segs = seg.Segments();
    const auto frameArc = seg.FrameArc();
    for (std::uint32_t f = 0; f < seg.FrameCount(); ++f) {
        CHECK(seg.SegmentOfFrame(f) == seg.SegmentOfArc(frameArc[f]));
    }

    std::uint32_t covered = 0;
    for (std::uint32_t s = 0; s < N; ++s) {
        CHECK(segs[s].frameCount >= 1u);
        CHECK(segs[s].firstFrame == covered);
        for (std::uint32_t f = segs[s].firstFrame; f < segs[s].firstFrame + segs[s].frameCount; ++f) {
            CHECK(seg.SegmentOfFrame(f) == s);
        }
        covered += segs[s].frameCount;
    }
    CHECK(covered == static_cast<std::uint32_t>(frames));

    // Speed grows along the path, so arc-equal segments hold more frames early on.
    CHECK(segs[0].frameCount > segs[N - 1].frameCount);
}

// 5. Fingerprint: identical input gives an identical digest; changing one pose
// coordinate or the segment count gives a different one.
void TestFingerprint() {
    const std::vector<nosp::camera::OrbitPose> poses = StraightPath(20, 0.5f);
    SegmentationConfig cfg;
    cfg.segments = 4;

    PathSegmentation a;
    PathSegmentation b;
    std::string err;
    CHECK(PathSegmentation::Build(poses, 1.0f, cfg, a, err));
    CHECK(PathSegmentation::Build(poses, 1.0f, cfg, b, err));
    CHECK(a.Fingerprint() == b.Fingerprint());
    CHECK(a.Fingerprint() != ZeroDigest());

    std::vector<nosp::camera::OrbitPose> moved = poses;
    moved[7].position.y += 0.25f;
    moved[7].camera.position.y += 0.25f;
    PathSegmentation c;
    CHECK(PathSegmentation::Build(moved, 1.0f, cfg, c, err));
    CHECK(c.Fingerprint() != a.Fingerprint());

    SegmentationConfig cfg5 = cfg;
    cfg5.segments = 5;
    PathSegmentation d;
    CHECK(PathSegmentation::Build(poses, 1.0f, cfg5, d, err));
    CHECK(d.Fingerprint() != a.Fingerprint());
}

// 6. SegmentOfArc and SegmentOfFrame never allocate.
void TestNoAlloc() {
    const std::vector<nosp::camera::OrbitPose> poses = StraightPath(640, 0.5f);
    SegmentationConfig cfg;
    cfg.segments = 64;
    PathSegmentation seg;
    std::string err;
    CHECK(PathSegmentation::Build(poses, 1.0f, cfg, seg, err));

    // Out-of-range arc values are clamped and must not change the outcome.
    CHECK(seg.SegmentOfArc(-1.0f) == 0u);
    CHECK(seg.SegmentOfArc(2.0f) == 63u);
    CHECK(seg.SegmentOfArc(1.0f) == 63u);

    const std::uint32_t frameCount = seg.FrameCount();
    std::uint32_t sink = 0;
    nosp::test::WarmUpAllocator();
    NOSP_EXPECT_NO_ALLOC({
        for (int i = 0; i < 1000; ++i) {
            const float arc = static_cast<float>(i) / 999.0f;
            sink += seg.SegmentOfArc(arc);
            sink += seg.SegmentOfFrame(static_cast<std::uint32_t>(i) % frameCount);
        }
    });
    CHECK(sink != 0xFFFFFFFFu); // keeps the loop observable
}

// 7. Zero-arc path (all poses identical): cut by frame index, remainder to the last.
// F = 10, N = 3 gives frame counts {3, 3, 4}, and every FrameArc entry is zero.
void TestZeroArcPath() {
    std::vector<nosp::camera::OrbitPose> poses;
    for (int f = 0; f < 10; ++f) {
        poses.push_back(MakePose(f, { 1.0f, 2.0f, 3.0f }, { 0.0f, 0.0f, -1.0f }));
    }
    SegmentationConfig cfg;
    cfg.segments = 3;
    PathSegmentation seg;
    std::string err;
    CHECK(PathSegmentation::Build(poses, 1.0f, cfg, seg, err));
    CHECK(seg.SegmentCount() == 3u);

    const auto segs = seg.Segments();
    CHECK(segs[0].frameCount == 3u);
    CHECK(segs[1].frameCount == 3u);
    CHECK(segs[2].frameCount == 4u);
    CHECK(segs[0].firstFrame == 0u);
    CHECK(segs[1].firstFrame == 3u);
    CHECK(segs[2].firstFrame == 6u);
    for (float v : seg.FrameArc()) CHECK(v == 0.0f);
}

/// FromFrameSegments: an explicit non-decreasing table becomes the segment
/// list; skipped or reversed segments and bad arcs are refused.
void TestFromFrameSegments() {
    const std::vector<std::uint32_t> table{ 0, 0, 1, 1, 1, 2 };
    const std::vector<float> arc{ 0.0f, 0.1f, 0.3f, 0.4f, 0.6f, 1.0f };
    PathSegmentation seg;
    std::string err;
    CHECK(PathSegmentation::FromFrameSegments(table, arc, 3, seg, err));
    CHECK(seg.SegmentCount() == 3u && seg.FrameCount() == 6u);
    const auto segs = seg.Segments();
    CHECK(segs[0].firstFrame == 0u && segs[0].frameCount == 2u);
    CHECK(segs[1].firstFrame == 2u && segs[1].frameCount == 3u);
    CHECK(segs[2].firstFrame == 5u && segs[2].frameCount == 1u);
    CHECK(segs[1].arcStart == 0.3f && segs[0].arcEnd == 0.3f && segs[2].arcEnd == 1.0f);
    for (std::uint32_t f = 0; f < 6; ++f) CHECK(seg.SegmentOfFrame(f) == table[f]);

    PathSegmentation again;
    CHECK(PathSegmentation::FromFrameSegments(table, arc, 3, again, err));
    CHECK(again.Fingerprint() == seg.Fingerprint());

    PathSegmentation bad;
    const std::vector<std::uint32_t> skip{ 0, 0, 2, 2, 2, 2 };
    CHECK(!PathSegmentation::FromFrameSegments(skip, arc, 3, bad, err) && !err.empty() && bad.SegmentCount() == 0u);
    const std::vector<std::uint32_t> back{ 0, 1, 0, 1, 2, 2 };
    CHECK(!PathSegmentation::FromFrameSegments(back, arc, 3, bad, err));
    const std::vector<std::uint32_t> shortEnd{ 0, 0, 1, 1, 1, 1 };
    CHECK(!PathSegmentation::FromFrameSegments(shortEnd, arc, 3, bad, err));
    std::vector<float> badArc = arc;
    badArc[3] = 1.5f;
    CHECK(!PathSegmentation::FromFrameSegments(table, badArc, 3, bad, err));
    CHECK(!PathSegmentation::FromFrameSegments(table, std::span<const float>(arc).first(5), 3, bad, err));
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();

    TestEqualArcCut();
    TestRotationAdvancesArc();
    TestTooFewFramesRefused();
    TestFrameArcConsistency();
    TestFromFrameSegments();
    TestFingerprint();
    TestNoAlloc();
    TestZeroArcPath();

    const int allocFailures = nosp::test::GetFailureCount();
    std::printf("path_segmentation: %d checks, %d failures, %d allocation violations\n", g_checks, g_failures,
                allocFailures);
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
