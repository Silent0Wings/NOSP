#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <bit>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <random>
#include <span>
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

constexpr std::uint32_t kStepCount = 50;             // 3 * 51 = 153 axis candidates
constexpr std::size_t kCandidateCount = 153;
constexpr std::size_t kOffsetsPerAxis = 51;
constexpr std::uint32_t kRayResolution = 16;         // profiler floor: keeps the test fast
constexpr unsigned kSceneSeed = 4242u;               // fixed-seed synthetic scene
constexpr unsigned kMaskSeed = 0x5EEDu;              // fixed-seed random masks
constexpr int kRandomMasks = 4;
constexpr int kPoseCount = 3;

/// Camera positions (target is the origin, up is +Y) for the pose fixtures.
constexpr float kPosePositions[kPoseCount][3] = {
    { 0.0f, 0.0f, 6.0f },
    { 4.0f, 1.0f, 4.0f },
    { -3.0f, 2.0f, 5.0f },
};

/// Small volumetric scene in the style of the depth-family fixture: triangle
/// centroids uniform in a 2x2x2 cube with a tiny vertex jitter.
std::vector<Triangle> MakeMaskScene(int triangleCount = 96) {
    std::mt19937 rng(kSceneSeed);
    std::uniform_real_distribution<float> pos(-1.0f, 1.0f);
    std::uniform_real_distribution<float> jitter(-0.02f, 0.02f);

    std::vector<Triangle> tris;
    tris.reserve(static_cast<std::size_t>(triangleCount));
    for (int i = 0; i < triangleCount; ++i) {
        const Vector3 c{ pos(rng), pos(rng), pos(rng) };
        Triangle t{};
        t.v0 = { c.x + jitter(rng), c.y + jitter(rng), c.z + jitter(rng) };
        t.v1 = { c.x + jitter(rng), c.y + jitter(rng), c.z + jitter(rng) };
        t.v2 = { c.x + jitter(rng), c.y + jitter(rng), c.z + jitter(rng) };
        tris.push_back(t);
    }
    return tris;
}

/// Everything one evaluation needs: scene, pose, cached rays and scratch.
struct Fixture {
    std::vector<Triangle> tris;
    Camera3D camera{};
    BoundingBox bounds{};
    EvaluatorConfig cfg{};
    std::vector<Ray> rays;
    std::vector<RayHit> hits;
    std::vector<std::uint32_t> indices;
    BuildArena arena;
};

void InitFixture(Fixture& f, int poseIndex) {
    f.tris = MakeMaskScene();
    f.bounds = OptimalSliceEvaluator::ComputeSceneBounds(f.tris);

    f.camera = Camera3D{};
    f.camera.position = { kPosePositions[poseIndex][0], kPosePositions[poseIndex][1],
                          kPosePositions[poseIndex][2] };
    f.camera.target   = { 0.0f, 0.0f, 0.0f };
    f.camera.up       = { 0.0f, 1.0f, 0.0f };
    f.camera.fovy     = 45.0f;
    f.camera.projection = CAMERA_PERSPECTIVE;

    f.cfg = EvaluatorConfig{};
    f.cfg.rayGridResolution = kRayResolution;
    f.cfg.stepCount = kStepCount;

    camera::ViewpointMetricProfiler::GenerateRayGrid(f.camera, f.cfg.rayGridResolution,
                                                     f.cfg.aspectRatio, f.rays);
    f.hits.resize(f.rays.size());
    f.indices.resize(f.tris.size());
    f.arena.Reserve(static_cast<std::uint32_t>(f.tris.size()));
}

EvaluationResult RunFull(Fixture& f) {
    return OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
        f.tris, f.camera, f.bounds, f.rays, f.hits, f.indices, f.arena, f.cfg);
}

EvaluationResult RunMasked(Fixture& f, std::span<const std::uint8_t> mask) {
    return OptimalSliceEvaluator::EvaluateMasked(
        f.tris, f.camera, f.bounds, f.rays, f.hits, f.indices, f.arena, mask, f.cfg);
}

/// Bit-exact float comparison: +inf == +inf, and no tolerance for real values.
bool SameFloat(float a, float b) {
    return std::bit_cast<std::uint32_t>(a) == std::bit_cast<std::uint32_t>(b);
}

bool SameCandidate(const CandidateSplit& a, const CandidateSplit& b) {
    return a.axis == b.axis && SameFloat(a.offset, b.offset) && SameFloat(a.cost, b.cost) &&
           a.boxTests == b.boxTests && a.triTests == b.triTests && a.valid == b.valid;
}

bool SameVector(const std::vector<float>& a, const std::vector<float>& b) {
    return a.size() == b.size() &&
           (a.empty() || std::memcmp(a.data(), b.data(), a.size() * sizeof(float)) == 0);
}

/// Masked result against a full sweep of the same inputs: with every entry set,
/// all axis-family outputs must be bit-identical.
void CheckFullMaskMatchesFullSweep(const EvaluationResult& full, const EvaluationResult& masked) {
    // G1: scalar outputs.
    CHECK(SameFloat(masked.sahCost, full.sahCost));
    CHECK(SameFloat(masked.headroomPct, full.headroomPct));
    CHECK(masked.nearTie == full.nearTie);

    // G1: full cost vector, +inf entries included.
    CHECK(masked.costVector.size() == kCandidateCount);
    CHECK(SameVector(masked.costVector, full.costVector));

    // G1: winner.
    CHECK(SameCandidate(masked.bestSplit, full.bestSplit));

    // G1: topK size and every field.
    CHECK(masked.topK.size() == full.topK.size());
    if (masked.topK.size() == full.topK.size()) {
        for (std::size_t i = 0; i < full.topK.size(); ++i) {
            CHECK(SameCandidate(masked.topK[i], full.topK[i]));
        }
    }

    // G1: evaluated counts.
    CHECK(full.evaluatedCount == 153u);
    CHECK(masked.evaluatedCount == 153u);

    // View-depth family is not swept by EvaluateMasked: fields keep defaults.
    CHECK(!masked.viewDepthValid);
    CHECK(masked.viewDepthCostVector.empty());
    CHECK(masked.viewDepthDegenerateCount == 0u);
    CHECK(!std::isfinite(masked.viewDepthBestCost));
    CHECK(masked.viewDepthBestIndex == 0u);
    CHECK(masked.familyResults.size() == 1u);
}

/// G1: full mask reproduces EvaluateViewpointWithCachedRays exactly.
void CheckG1FullMask(Fixture& f, const EvaluationResult& full) {
    const std::vector<std::uint8_t> mask(kCandidateCount, 1);
    const EvaluationResult masked = RunMasked(f, mask);
    CheckFullMaskMatchesFullSweep(full, masked);
}

/// G2: random masks. Set entries equal the full sweep bit-exactly, unset
/// entries are +inf, and the winner is the minimum over the mask (lowest index
/// within the 1e-4 tie band, matching the evaluator's cost -> axis -> offset rule).
void CheckG2RandomMasks(Fixture& f, const EvaluationResult& full) {
    const std::vector<CandidateSplit> grid = OptimalSliceEvaluator::GenerateCandidateGrid(kStepCount);
    CHECK(grid.size() == kCandidateCount);

    std::mt19937 rng(kMaskSeed);
    std::bernoulli_distribution pick(0.3);

    for (int m = 0; m < kRandomMasks; ++m) {
        std::vector<std::uint8_t> mask(kCandidateCount, 0);
        for (auto& bit : mask) bit = pick(rng) ? 1 : 0;

        std::size_t setCount = 0;
        float minCost = std::numeric_limits<float>::infinity();
        for (std::size_t k = 0; k < kCandidateCount; ++k) {
            if (mask[k] == 0) continue;
            ++setCount;
            const float c = full.costVector[k];
            if (std::isfinite(c) && c < minCost) minCost = c;
        }

        // Lowest set index whose full cost lies within the tie band of the minimum.
        std::size_t winner = kCandidateCount;
        if (std::isfinite(minCost)) {
            for (std::size_t k = 0; k < kCandidateCount; ++k) {
                if (mask[k] != 0 && std::isfinite(full.costVector[k]) &&
                    full.costVector[k] <= minCost + 1e-4f) {
                    winner = k;
                    break;
                }
            }
        }

        const EvaluationResult masked = RunMasked(f, mask);
        CHECK(masked.costVector.size() == kCandidateCount);
        CHECK(masked.evaluatedCount == setCount);

        for (std::size_t k = 0; k < kCandidateCount; ++k) {
            if (mask[k] != 0) {
                CHECK(SameFloat(masked.costVector[k], full.costVector[k]));
            } else {
                CHECK(std::isinf(masked.costVector[k]) && masked.costVector[k] > 0.0f);
            }
        }

        if (winner != kCandidateCount) {
            CHECK(masked.bestSplit.valid);
            CHECK(SameFloat(masked.bestSplit.cost, full.costVector[winner]));
            CHECK(masked.bestSplit.axis == grid[winner].axis);
            CHECK(SameFloat(masked.bestSplit.offset, grid[winner].offset));
        } else {
            CHECK(!masked.bestSplit.valid);
        }
    }
}

/// U1: a single-candidate mask returns exactly that candidate's cost, for the
/// full-sweep winner and for one other finite index.
void CheckU1SingleCandidate(Fixture& f, const EvaluationResult& full) {
    const std::vector<CandidateSplit> grid = OptimalSliceEvaluator::GenerateCandidateGrid(kStepCount);

    std::size_t winner = kCandidateCount;
    for (std::size_t k = 0; k < kCandidateCount; ++k) {
        if (std::isfinite(full.costVector[k]) &&
            (winner == kCandidateCount || full.costVector[k] < full.costVector[winner])) {
            winner = k;
        }
    }
    CHECK(winner != kCandidateCount);
    if (winner == kCandidateCount) return;

    std::size_t other = kCandidateCount;
    for (std::size_t k = 0; k < kCandidateCount; ++k) {
        if (k != winner && std::isfinite(full.costVector[k])) {
            other = k;
            break;
        }
    }
    CHECK(other != kCandidateCount);

    const std::size_t picks[2] = { winner, other };
    for (const std::size_t idx : picks) {
        if (idx == kCandidateCount) continue;
        std::vector<std::uint8_t> mask(kCandidateCount, 0);
        mask[idx] = 1;
        const EvaluationResult masked = RunMasked(f, mask);

        CHECK(masked.evaluatedCount == 1u);
        CHECK(masked.bestSplit.valid);
        CHECK(SameFloat(masked.bestSplit.cost, full.costVector[idx]));
        CHECK(SameFloat(masked.costVector[idx], full.costVector[idx]));
        CHECK(masked.bestSplit.axis == grid[idx].axis);
        CHECK(SameFloat(masked.bestSplit.offset, grid[idx].offset));
        for (std::size_t k = 0; k < kCandidateCount; ++k) {
            if (k != idx) CHECK(std::isinf(masked.costVector[k]));
        }
    }
}

/// N1: empty span and all-zero mask score nothing, while sahCost still matches.
void CheckN1NothingScored(Fixture& f, const EvaluationResult& full) {
    const std::span<const std::uint8_t> emptySpan;
    const std::vector<std::uint8_t> zeros(kCandidateCount, 0);

    const EvaluationResult results[2] = {
        RunMasked(f, emptySpan),
        RunMasked(f, std::span<const std::uint8_t>(zeros)),
    };
    for (const EvaluationResult& r : results) {
        CHECK(r.evaluatedCount == 0u);
        CHECK(r.costVector.size() == kCandidateCount);
        for (const float c : r.costVector) CHECK(std::isinf(c) && c > 0.0f);
        CHECK(!r.bestSplit.valid);
        CHECK(r.headroomPct == 0.0f);
        CHECK(r.topK.empty());
        CHECK(SameFloat(r.sahCost, full.sahCost));
    }
}

/// N2: a mask shorter than the candidate count scores only the indices it covers.
void CheckN2ShortMask(Fixture& f, const EvaluationResult& full) {
    const std::vector<std::uint8_t> mask(kOffsetsPerAxis, 1); // axis X only
    const EvaluationResult masked = RunMasked(f, mask);

    CHECK(masked.evaluatedCount == kOffsetsPerAxis);
    CHECK(masked.costVector.size() == kCandidateCount);
    for (std::size_t k = 0; k < kCandidateCount; ++k) {
        if (k < kOffsetsPerAxis) {
            CHECK(SameFloat(masked.costVector[k], full.costVector[k]));
        } else {
            CHECK(std::isinf(masked.costVector[k]) && masked.costVector[k] > 0.0f);
        }
    }

    // Winner must be the minimum over the covered indices.
    float minCost = std::numeric_limits<float>::infinity();
    for (std::size_t k = 0; k < kOffsetsPerAxis; ++k) {
        if (std::isfinite(full.costVector[k]) && full.costVector[k] < minCost) {
            minCost = full.costVector[k];
        }
    }
    if (std::isfinite(minCost)) {
        CHECK(masked.bestSplit.valid);
        CHECK(masked.bestSplit.axis == 0);
        CHECK(SameFloat(masked.bestSplit.cost, minCost));
    }
}

/// D1: two calls with the same mask give bit-identical outputs.
void CheckD1Determinism(Fixture& f) {
    std::mt19937 rng(kMaskSeed + 1u);
    std::bernoulli_distribution pick(0.5);
    std::vector<std::uint8_t> mask(kCandidateCount, 0);
    for (auto& bit : mask) bit = pick(rng) ? 1 : 0;

    const EvaluationResult first = RunMasked(f, mask);
    const EvaluationResult second = RunMasked(f, mask);

    CHECK(SameVector(first.costVector, second.costVector));
    CHECK(SameCandidate(first.bestSplit, second.bestSplit));
    CHECK(first.evaluatedCount == second.evaluatedCount);
    CHECK(SameFloat(first.headroomPct, second.headroomPct));
}

void RunPoseChecks(int poseIndex) {
    Fixture f;
    InitFixture(f, poseIndex);

    const EvaluationResult full = RunFull(f);
    CHECK(full.costVector.size() == kCandidateCount);
    CHECK(full.bestSplit.valid);

    CheckG1FullMask(f, full);
    CheckG2RandomMasks(f, full);
    CheckU1SingleCandidate(f, full);
    CheckN1NothingScored(f, full);
    CheckN2ShortMask(f, full);
    CheckD1Determinism(f);

    std::printf("test_masked_slice_evaluator: pose %d (G1, G2, U1, N1, N2, D1) (PASS)\n",
                poseIndex);
}

} // namespace

int main() {
    std::printf("Running masked-slice-evaluator tests...\n");
    for (int p = 0; p < kPoseCount; ++p) {
        RunPoseChecks(p);
    }
    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
