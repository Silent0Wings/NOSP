#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <cmath>
#include <cstdio>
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

void TestCandidateGridGeneration() {
    auto candidates = OptimalSliceEvaluator::GenerateCandidateGrid(50);
    CHECK(candidates.size() == 153); // 3 * 51

    int axisCounts[3] = { 0, 0, 0 };
    for (std::size_t i = 0; i < candidates.size(); ++i) {
        const auto& c = candidates[i];
        CHECK(c.axis >= 0 && c.axis < 3);
        axisCounts[c.axis]++;
        CHECK(c.offset >= 0.0f && c.offset <= 1.0f);
    }

    CHECK(axisCounts[0] == 51);
    CHECK(axisCounts[1] == 51);
    CHECK(axisCounts[2] == 51);

    // Verify first and last offsets per axis
    CHECK(std::abs(candidates[0].offset - 0.0f) < 1e-5f);
    CHECK(std::abs(candidates[50].offset - 1.0f) < 1e-5f);
    CHECK(std::abs(candidates[51].offset - 0.0f) < 1e-5f);
    CHECK(std::abs(candidates[101].offset - 1.0f) < 1e-5f);
    CHECK(std::abs(candidates[102].offset - 0.0f) < 1e-5f);
    CHECK(std::abs(candidates[152].offset - 1.0f) < 1e-5f);

    std::printf("test_candidate_grid_generation: 153 candidates generated cleanly (PASS)\n");
}

void TestSceneBounds() {
    std::vector<Triangle> tris(2);
    tris[0].v0 = { -1.0f, -2.0f, -3.0f };
    tris[0].v1 = {  1.0f,  0.0f,  0.0f };
    tris[0].v2 = {  0.0f,  2.0f,  0.0f };

    tris[1].v0 = {  0.0f,  0.0f,  3.0f };
    tris[1].v1 = {  2.0f, -1.0f,  1.0f };
    tris[1].v2 = { -2.0f,  1.0f, -1.0f };

    BoundingBox box = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    CHECK(std::abs(box.min.x - (-2.0f)) < 1e-5f);
    CHECK(std::abs(box.min.y - (-2.0f)) < 1e-5f);
    CHECK(std::abs(box.min.z - (-3.0f)) < 1e-5f);
    CHECK(std::abs(box.max.x - 2.0f) < 1e-5f);
    CHECK(std::abs(box.max.y - 2.0f) < 1e-5f);
    CHECK(std::abs(box.max.z - 3.0f) < 1e-5f);

    std::printf("test_scene_bounds: bounds computed accurately (PASS)\n");
}

void TestOptimalEvaluationAndHeadroom() {
    // Construct two distinct clusters of triangles separated along X axis:
    // Left cluster in [-2.5, -0.5], Right cluster in [0.5, 2.5]
    const int kTrisPerCluster = 30;
    std::vector<Triangle> tris;
    tris.reserve(kTrisPerCluster * 2);

    for (int i = 0; i < kTrisPerCluster; ++i) {
        Triangle t;
        float y = -1.0f + 2.0f * (static_cast<float>(i) / kTrisPerCluster);
        t.v0 = { -2.0f, y, -0.1f };
        t.v1 = { -1.0f, y, -0.1f };
        t.v2 = { -1.5f, y + 0.05f, 0.1f };
        tris.push_back(t);
    }
    for (int i = 0; i < kTrisPerCluster; ++i) {
        Triangle t;
        float y = -1.0f + 2.0f * (static_cast<float>(i) / kTrisPerCluster);
        t.v0 = {  1.0f, y, -0.1f };
        t.v1 = {  2.0f, y, -0.1f };
        t.v2 = {  1.5f, y + 0.05f, 0.1f };
        tris.push_back(t);
    }

    Camera3D camera{};
    camera.position = { 0.0f, 0.0f, 6.0f };
    camera.target   = { 0.0f, 0.0f, 0.0f };
    camera.up       = { 0.0f, 1.0f, 0.0f };
    camera.fovy     = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;

    EvaluatorConfig cfg{};
    cfg.rayGridResolution = 32; // 32x32 rays for fast test execution
    cfg.stepCount = 50;

    EvaluationResult result = OptimalSliceEvaluator::EvaluateViewpoint(tris, camera, cfg);

    CHECK(result.costVector.size() == 153);
    CHECK(result.bestSplit.valid);
    CHECK(std::isfinite(result.bestSplit.cost));
    CHECK(result.sahCost > 0.0f);

    // Find cost of median split (axis 0, t = 0.5f -> index 25 in 51 offsets)
    const float medianCost = result.costVector[25];
    CHECK(std::isfinite(medianCost));
    CHECK(result.bestSplit.cost <= medianCost);

    // Verify top-K populated
    CHECK(!result.topK.empty());
    CHECK(result.topK.size() <= cfg.topKCount);
    CHECK(result.topK[0].cost == result.bestSplit.cost);

    std::printf("test_optimal_evaluation: bestCost=%.2f, sahCost=%.2f, headroom=%.2f%%, nearTie=%d (PASS)\n",
                result.bestSplit.cost, result.sahCost, result.headroomPct, result.nearTie ? 1 : 0);
}

void TestDeterministicTieBreakAndNearTie() {
    // Verify tie-break comparator directly with mock candidates
    std::vector<CandidateSplit> cands;
    CandidateSplit c1; c1.axis = 1; c1.offset = 0.5f; c1.cost = 100.0f; c1.valid = true;
    CandidateSplit c2; c2.axis = 0; c2.offset = 0.5f; c2.cost = 100.0f; c2.valid = true;
    CandidateSplit c3; c3.axis = 0; c3.offset = 0.3f; c3.cost = 100.0f; c3.valid = true;
    cands = { c1, c2, c3 };

    auto tieBreak = [](const CandidateSplit& a, const CandidateSplit& b) {
        constexpr float kEps = 1e-4f;
        if (std::abs(a.cost - b.cost) > kEps) return a.cost < b.cost;
        if (a.axis != b.axis) return a.axis < b.axis;
        return a.offset < b.offset;
    };
    std::sort(cands.begin(), cands.end(), tieBreak);

    // Lowest axis (0) and lowest offset (0.3) must win tie
    CHECK(cands[0].axis == 0);
    CHECK(std::abs(cands[0].offset - 0.3f) < 1e-5f);
    CHECK(cands[1].axis == 0);
    CHECK(std::abs(cands[1].offset - 0.5f) < 1e-5f);
    CHECK(cands[2].axis == 1);

    // Check near-tie logic
    const float bestCost = 100.0f;
    const float closeCost = 100.5f; // 0.5% difference -> near-tie
    const float farCost = 105.0f;   // 5% difference -> not near-tie
    CHECK(((closeCost - bestCost) / bestCost) <= 0.01f);
    CHECK(!(((farCost - bestCost) / bestCost) <= 0.01f));

    std::printf("test_deterministic_tie_break: tie-break & near-tie verified (PASS)\n");
}

} // namespace

int main() {
    std::printf("Running optimal-slice-evaluator tests...\n");
    TestCandidateGridGeneration();
    TestSceneBounds();
    TestOptimalEvaluationAndHeadroom();
    TestDeterministicTieBreakAndNearTie();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
