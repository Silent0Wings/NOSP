// test_subframe_refit.cpp -- sub-frame-refit-criterion kernel tests.
// Partition vs brute force, exact child boxes, swap only at the frame
// boundary, zero allocation on the steady-state call, determinism.
// No wall-clock assertions (timing lives in nosp_subframe_refit_bench).

#include "nosp/neural/SubFrameRefit.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cfloat>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <random>
#include <vector>

using namespace nosp::neural;

namespace {

int g_failures = 0, g_checks = 0;
#define CHECK(c) do { ++g_checks; if (!(c)) { ++g_failures; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

std::vector<BoundingBox> MakeBoxes(std::size_t n, unsigned seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> pos(-10.f, 10.f), ext(0.05f, 1.5f);
    std::vector<BoundingBox> v(n);
    for (auto& b : v) {
        const Vector3 c{ pos(rng), pos(rng), pos(rng) };
        const Vector3 e{ ext(rng), ext(rng), ext(rng) };
        b.min = { c.x - e.x, c.y - e.y, c.z - e.z };
        b.max = { c.x + e.x, c.y + e.y, c.z + e.z };
    }
    return v;
}

float Ax(const Vector3& v, int a) { return a == 0 ? v.x : (a == 1 ? v.y : v.z); }

bool BoxEq(const BoundingBox& a, const BoundingBox& b) {
    return a.min.x == b.min.x && a.min.y == b.min.y && a.min.z == b.min.z &&
           a.max.x == b.max.x && a.max.y == b.max.y && a.max.z == b.max.z;
}

void CheckAgainstBruteForce(const std::vector<BoundingBox>& boxes, const SubFrameRefit& k, const RefitPlane& pl) {
    const RefitPartition& p = k.Published();
    const auto idx = k.PublishedIndices();
    CHECK(idx.size() == boxes.size());
    std::vector<char> seen(boxes.size(), 0);
    BoundingBox lb{ { FLT_MAX, FLT_MAX, FLT_MAX }, { -FLT_MAX, -FLT_MAX, -FLT_MAX } }, rb = lb;
    std::uint32_t expectLeft = 0;
    for (const BoundingBox& b : boxes)
        if (0.5f * (Ax(b.min, pl.axis) + Ax(b.max, pl.axis)) < pl.position) ++expectLeft;
    CHECK(p.leftCount == expectLeft);
    CHECK(p.leftCount + p.rightCount == boxes.size());
    for (std::size_t i = 0; i < idx.size(); ++i) {
        CHECK(idx[i] < boxes.size() && !seen[idx[i]]);
        seen[idx[i]] = 1;
        const BoundingBox& b = boxes[idx[i]];
        const bool left = 0.5f * (Ax(b.min, pl.axis) + Ax(b.max, pl.axis)) < pl.position;
        CHECK(left == (i < p.leftCount));
        BoundingBox& acc = (i < p.leftCount) ? lb : rb;
        acc.min = { std::min(acc.min.x, b.min.x), std::min(acc.min.y, b.min.y), std::min(acc.min.z, b.min.z) };
        acc.max = { std::max(acc.max.x, b.max.x), std::max(acc.max.y, b.max.y), std::max(acc.max.z, b.max.z) };
    }
    CHECK(BoxEq(p.leftBox, lb));
    CHECK(BoxEq(p.rightBox, rb));
}

void TestPartitionCorrectness() {
    for (std::size_t n : { std::size_t{0}, std::size_t{1}, std::size_t{2}, std::size_t{97}, std::size_t{1000} }) {
        const auto boxes = MakeBoxes(n, 7u + static_cast<unsigned>(n));
        SubFrameRefit k;
        k.Setup(boxes);
        for (int f = 0; f < 12; ++f) {
            const RefitPlane pl{ f % 3, -9.f + 1.7f * static_cast<float>(f) };
            k.StageAndSwap(pl);
            CheckAgainstBruteForce(boxes, k, pl);
        }
        k.StageAndSwap(RefitPlane{ 0, 1e9f });
        CHECK(k.Published().rightCount == 0);
        if (n > 0) CHECK(k.Published().rightBox.min.x == FLT_MAX && k.Published().rightBox.max.x == -FLT_MAX);
        k.StageAndSwap(RefitPlane{ 0, -1e9f });
        CHECK(k.Published().leftCount == 0);
    }
}

void TestSwapOnlyAtBoundary() {
    const auto boxes = MakeBoxes(200, 3);
    SubFrameRefit k;
    k.Setup(boxes);
    CHECK(k.Published().generation == 0);
    CHECK(!k.SwapAtFrameBoundary());
    CHECK(k.Published().generation == 0);

    k.Stage(RefitPlane{ 0, 0.f });
    CHECK(k.HasStaged());
    CHECK(k.Published().generation == 0);
    CHECK(k.PublishedIndices()[0] == 0 && k.PublishedIndices()[199] == 199);
    CHECK(k.SwapAtFrameBoundary());
    CHECK(k.Published().generation == 1);
    const std::vector<std::uint32_t> g1(k.PublishedIndices().begin(), k.PublishedIndices().end());
    const RefitPartition p1 = k.Published();

    k.Stage(RefitPlane{ 1, 2.f });
    CHECK(k.Published().generation == 1 && k.Published().leftCount == p1.leftCount);
    CHECK(std::equal(g1.begin(), g1.end(), k.PublishedIndices().begin()));
    CHECK(k.SwapAtFrameBoundary());
    CHECK(k.Published().generation == 2);
    CHECK(!k.SwapAtFrameBoundary());
    CHECK(k.Counters().swaps == 2 && k.Counters().stages == 2);
}

void TestPredictionPlane() {
    SplitPrediction p;
    p.axis = 1;
    p.offset = 0.5f;
    const BoundingBox parent{ { 0, 10, 0 }, { 1, 20, 1 } };
    CHECK(PlaneFromPrediction(p, parent).axis == 1);
    CHECK(PlaneFromPrediction(p, parent).position == 15.f);
    p.offset = 0.f;
    CHECK(std::fabs(PlaneFromPrediction(p, parent).position - 10.5f) < 1e-5f);
    p.axis = 9;
    CHECK(PlaneFromPrediction(p, parent).axis == 2);
}

void TestDeterminism() {
    const auto boxes = MakeBoxes(500, 11);
    SubFrameRefit a, b;
    a.Setup(boxes);
    b.Setup(boxes);
    for (int f = 0; f < 20; ++f) {
        const RefitPlane pl{ f % 3, -5.f + 0.6f * static_cast<float>(f) };
        a.StageAndSwap(pl);
        b.StageAndSwap(pl);
        CHECK(std::equal(a.PublishedIndices().begin(), a.PublishedIndices().end(), b.PublishedIndices().begin()));
        CHECK(BoxEq(a.Published().leftBox, b.Published().leftBox));
        CHECK(a.Published().leftCount == b.Published().leftCount);
    }
}

void TestNoAlloc() {
    const auto boxes = MakeBoxes(1000, 5);
    SubFrameRefit k;
    k.Setup(boxes);
    k.StageAndSwap(RefitPlane{ 0, 0.f });
    nosp::test::WarmUpAllocator();
    const int failuresBefore = nosp::test::GetFailureCount();
    for (int f = 0; f < 50; ++f) {
        const RefitPlane pl{ f % 3, -4.f + 0.2f * static_cast<float>(f) };
        NOSP_EXPECT_NO_ALLOC(k.Stage(pl));
        NOSP_EXPECT_NO_ALLOC((void)k.SwapAtFrameBoundary());
    }
    NOSP_EXPECT_NO_ALLOC(k.StageAndSwap(RefitPlane{ 2, 1.f }));
    CHECK(nosp::test::GetFailureCount() == failuresBefore);
}

} // namespace

int main() {
    TestPartitionCorrectness();
    TestSwapOnlyAtBoundary();
    TestPredictionPlane();
    TestDeterminism();
    TestNoAlloc();
    g_failures += nosp::test::GetFailureCount();
    std::printf("test_subframe_refit: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
