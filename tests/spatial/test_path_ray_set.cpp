// path_ray_set (plan_path_specialized_partition.md Stage 1 Item 1; reused by
// plan_path_segment_swap_scheduler.md).
//
//   deterministic   two builds -> bit-identical rays and fingerprint
//   offsets         FrameCount, RaysPerFrame = M*M, FrameRange = GenerateRayGrid per frame,
//                   out-of-range FrameRange -> empty
//   modes           HalfFrame has F-1 frames and shares no ray with Train; Jitter differs
//                   from Train on every frame; jitter seed and pose sha text change the
//                   fingerprint
//   refusals        empty path, HalfFrame with 1 pose, grid 8 and 200 -> false with err,
//                   and `out` stays empty
//   no_alloc        FrameRange is noexcept and allocation-free

#include "nosp/spatial/PathRaySet.hpp"

#include "nosp/camera/OrbitTrajectory.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/PathPerturber.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <span>
#include <string>
#include <vector>

using nosp::camera::OrbitPose;
using nosp::spatial::PathRayConfig;
using nosp::spatial::PathRayMode;
using nosp::spatial::PathRaySet;

namespace {

int g_checks = 0;
int g_failures = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

constexpr std::uint32_t kFrames = 24;
constexpr std::uint32_t kGrid = 16;
constexpr std::size_t kPerFrame = static_cast<std::size_t>(kGrid) * kGrid;

const std::string kShaA(64, 'a');
const std::string kShaB(64, 'b');

/// Bit-pattern key of a ray: a ray is "identical" when all six float32 bit patterns match.
using RayKey = std::array<std::uint32_t, 6>;

RayKey KeyOf(const Ray& r) {
    return RayKey{ std::bit_cast<std::uint32_t>(r.position.x), std::bit_cast<std::uint32_t>(r.position.y),
                   std::bit_cast<std::uint32_t>(r.position.z), std::bit_cast<std::uint32_t>(r.direction.x),
                   std::bit_cast<std::uint32_t>(r.direction.y), std::bit_cast<std::uint32_t>(r.direction.z) };
}

bool SameRays(std::span<const Ray> a, std::span<const Ray> b) {
    if (a.size() != b.size()) return false;
    for (std::size_t i = 0; i < a.size(); ++i) {
        if (KeyOf(a[i]) != KeyOf(b[i])) return false;
    }
    return true;
}

/// Unit box around the origin, orbited by a closed great circle (OrbitTrajectory).
std::vector<OrbitPose> MakePoses() {
    const BoundingBox bounds{ Vector3{ -0.5f, -0.5f, -0.5f }, Vector3{ 0.5f, 0.5f, 0.5f } };
    nosp::camera::GreatCircleParams params;
    params.count = static_cast<int>(kFrames);
    params.radius = 3.0f;
    return nosp::camera::OrbitTrajectory::GreatCircle(bounds, params);
}

PathRayConfig MakeCfg(PathRayMode mode, std::uint32_t seed = 0) {
    PathRayConfig cfg;
    cfg.gridResolution = kGrid;
    cfg.aspectRatio = 1.0f;
    cfg.mode = mode;
    cfg.seed = seed;
    return cfg;
}

void TestDeterministic(const std::vector<OrbitPose>& poses) {
    std::string err;
    PathRaySet a;
    PathRaySet b;
    CHECK(PathRaySet::Build(poses, MakeCfg(PathRayMode::Train), kShaA, a, err));
    CHECK(PathRaySet::Build(poses, MakeCfg(PathRayMode::Train), kShaA, b, err));
    CHECK(!a.Rays().empty());
    CHECK(SameRays(a.Rays(), b.Rays()));
    CHECK(a.Fingerprint() == b.Fingerprint());

    std::array<std::uint8_t, 32> zero{};
    CHECK(a.Fingerprint() != zero);

    PathRaySet ja;
    PathRaySet jb;
    CHECK(PathRaySet::Build(poses, MakeCfg(PathRayMode::Jitter, 5), kShaA, ja, err));
    CHECK(PathRaySet::Build(poses, MakeCfg(PathRayMode::Jitter, 5), kShaA, jb, err));
    CHECK(SameRays(ja.Rays(), jb.Rays()));
    CHECK(ja.Fingerprint() == jb.Fingerprint());
}

void TestOffsets(const std::vector<OrbitPose>& poses) {
    std::string err;
    PathRaySet set;
    CHECK(PathRaySet::Build(poses, MakeCfg(PathRayMode::Train), kShaA, set, err));
    CHECK(set.FrameCount() == kFrames);
    CHECK(set.RaysPerFrame() == kPerFrame);
    CHECK(set.Rays().size() == kFrames * kPerFrame);
    CHECK(set.Config().gridResolution == kGrid);
    CHECK(set.FrameWeight() == 1.0 / static_cast<double>(kFrames));

    std::vector<Ray> expected;
    bool everyFrameMatches = true;
    for (std::uint32_t f = 0; f < kFrames; ++f) {
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(poses[f].camera, kGrid, 1.0f, expected, 0);
        if (!SameRays(set.FrameRange(f, 1), expected)) everyFrameMatches = false;
    }
    CHECK(everyFrameMatches);
    CHECK(SameRays(set.FrameRange(0, kFrames), set.Rays()));
    CHECK(set.FrameRange(1, 23).size() == 23 * kPerFrame);

    CHECK(set.FrameRange(kFrames, 1).empty());
    CHECK(set.FrameRange(20, 5).empty());
    CHECK(set.FrameRange(0, kFrames + 1).empty());
}

void TestModes(const std::vector<OrbitPose>& poses) {
    std::string err;
    PathRaySet train;
    CHECK(PathRaySet::Build(poses, MakeCfg(PathRayMode::Train), kShaA, train, err));

    // HalfFrame: F-1 midpoint frames, none of whose rays equals a Train ray.
    PathRaySet half;
    CHECK(PathRaySet::Build(poses, MakeCfg(PathRayMode::HalfFrame), kShaA, half, err));
    CHECK(half.FrameCount() == kFrames - 1);
    CHECK(half.Rays().size() == (kFrames - 1) * kPerFrame);

    std::vector<RayKey> trainKeys;
    trainKeys.reserve(train.Rays().size());
    for (const Ray& r : train.Rays()) trainKeys.push_back(KeyOf(r));
    std::sort(trainKeys.begin(), trainKeys.end());
    std::size_t shared = 0;
    for (const Ray& r : half.Rays()) {
        if (std::binary_search(trainKeys.begin(), trainKeys.end(), KeyOf(r))) ++shared;
    }
    CHECK(shared == 0);

    // HalfFrame frame f is the grid of HalfFramePath midpoint f.
    const std::vector<OrbitPose> midpoints = nosp::spatial::HalfFramePath(poses);
    CHECK(midpoints.size() == kFrames - 1);
    std::vector<Ray> expected;
    nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(midpoints[3].camera, kGrid, 1.0f, expected, 0);
    CHECK(SameRays(half.FrameRange(3, 1), expected));

    // Jitter: same frame count and ray count, every frame differs from Train.
    PathRaySet jit7;
    CHECK(PathRaySet::Build(poses, MakeCfg(PathRayMode::Jitter, 7), kShaA, jit7, err));
    CHECK(jit7.FrameCount() == train.FrameCount());
    CHECK(jit7.Rays().size() == train.Rays().size());
    bool everyFrameDiffers = true;
    for (std::uint32_t f = 0; f < kFrames; ++f) {
        if (SameRays(jit7.FrameRange(f, 1), train.FrameRange(f, 1))) everyFrameDiffers = false;
    }
    CHECK(everyFrameDiffers);
    CHECK(jit7.Fingerprint() != train.Fingerprint());

    // Different seeds -> different rays and fingerprints.
    PathRaySet jit8;
    CHECK(PathRaySet::Build(poses, MakeCfg(PathRayMode::Jitter, 8), kShaA, jit8, err));
    CHECK(!SameRays(jit7.Rays(), jit8.Rays()));
    CHECK(jit7.Fingerprint() != jit8.Fingerprint());

    // Pose sha text is folded into the fingerprint, not into the rays.
    PathRaySet trainB;
    CHECK(PathRaySet::Build(poses, MakeCfg(PathRayMode::Train), kShaB, trainB, err));
    CHECK(SameRays(trainB.Rays(), train.Rays()));
    CHECK(trainB.Fingerprint() != train.Fingerprint());
}

void TestRefusals(const std::vector<OrbitPose>& poses) {
    std::string err;
    PathRaySet out;
    CHECK(PathRaySet::Build(poses, MakeCfg(PathRayMode::Train), kShaA, out, err));
    CHECK(out.FrameCount() == kFrames);

    // Empty path: refused, out reset to empty.
    const std::span<const OrbitPose> empty;
    err.clear();
    CHECK(!PathRaySet::Build(empty, MakeCfg(PathRayMode::Train), kShaA, out, err));
    CHECK(!err.empty());
    CHECK(out.FrameCount() == 0);
    CHECK(out.Rays().empty());

    // HalfFrame with a single pose: refused.
    const std::span<const OrbitPose> one(poses.data(), 1);
    CHECK(PathRaySet::Build(poses, MakeCfg(PathRayMode::Train), kShaA, out, err));
    err.clear();
    CHECK(!PathRaySet::Build(one, MakeCfg(PathRayMode::HalfFrame), kShaA, out, err));
    CHECK(!err.empty());
    CHECK(out.FrameCount() == 0);
    CHECK(out.Rays().empty());

    // Grid resolution outside [16, 128]: refused for 8 and 200.
    PathRayConfig tooSmall = MakeCfg(PathRayMode::Train);
    tooSmall.gridResolution = 8;
    CHECK(PathRaySet::Build(poses, MakeCfg(PathRayMode::Train), kShaA, out, err));
    err.clear();
    CHECK(!PathRaySet::Build(poses, tooSmall, kShaA, out, err));
    CHECK(!err.empty());
    CHECK(out.Rays().empty());

    PathRayConfig tooLarge = MakeCfg(PathRayMode::Train);
    tooLarge.gridResolution = 200;
    err.clear();
    CHECK(!PathRaySet::Build(poses, tooLarge, kShaA, out, err));
    CHECK(!err.empty());
    CHECK(out.Rays().empty());
}

void TestNoAlloc(const PathRaySet& set) {
    CHECK(noexcept(set.FrameRange(0, 1)));

    std::size_t sink = 0;
    NOSP_EXPECT_NO_ALLOC(sink += set.FrameRange(3, 4).size());
    CHECK(sink == 4 * kPerFrame);
    NOSP_EXPECT_NO_ALLOC(sink += set.FrameRange(kFrames, 1).size());
    CHECK(sink == 4 * kPerFrame);
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();

    const std::vector<OrbitPose> poses = MakePoses();
    CHECK(poses.size() == kFrames);

    TestDeterministic(poses);
    TestOffsets(poses);
    TestModes(poses);
    TestRefusals(poses);

    PathRaySet set;
    std::string err;
    CHECK(PathRaySet::Build(poses, MakeCfg(PathRayMode::Train), kShaA, set, err));
    TestNoAlloc(set);

    std::printf("path_ray_set: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0 && nosp::test::GetFailureCount() == 0) ? 0 : 1;
}
