// Tests for nosp::spatial::RefittingPCAIndex (backlog `obvh-mode-hardening`).
//
//   Parity     visible sets equal BruteForceIndex's through moves, at any tolerance
//   Boxes      every node box contains its subtree after refits
//   Tolerance  small moves refit only; moves past 20 % trigger a rebuild; inflation restarts
//   Allocation refit Update and Query allocate nothing; a rebuild is measured and reported
//   Edges      empty scene, single object, unknown id, coplanar scene (zero baseline volume)

#include "nosp/spatial/RefittingPCAIndex.hpp"

#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <random>
#include <vector>

using nosp::spatial::BruteForceIndex;
using nosp::spatial::Frustum;
using nosp::spatial::RefittingPCAIndex;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                 \
    do {                                                                            \
        ++g_checks;                                                                 \
        if (!(cond)) {                                                              \
            ++g_failures;                                                           \
            std::printf("  FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);           \
        }                                                                           \
    } while (false)

BoundingBox BoxAt(float x, float y, float z, float h = 0.5f) {
    return BoundingBox{ Vector3{ x - h, y - h, z - h }, Vector3{ x + h, y + h, z + h } };
}

std::vector<BoundingBox> Scene(std::size_t n, std::uint32_t seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> pos(-50.0f, 50.0f);
    std::vector<BoundingBox> out;
    out.reserve(n);
    for (std::size_t i = 0; i < n; ++i) out.push_back(BoxAt(pos(rng), pos(rng), pos(rng)));
    return out;
}

std::vector<Frustum> Frusta() {
    std::vector<Frustum> out;
    const Vector3 eyes[]{ { 120.0f, 40.0f, 0.0f }, { 0.0f, 0.0f, 90.0f }, { -60.0f, 60.0f, -60.0f }, { 5.0f, 2.0f, 5.0f }, { 0.0f, -100.0f, 1.0f } };
    for (const Vector3& eye : eyes) {
        Camera3D cam{};
        cam.position = eye;
        cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
        cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;
        cam.projection = CAMERA_PERSPECTIVE;
        out.push_back(nosp::render::MakeFrustumFromCamera(cam, 16.0f / 9.0f, 0.1f, 400.0f));
    }
    return out;
}

bool Contains(const BoundingBox& outer, const BoundingBox& inner) {
    return outer.min.x <= inner.min.x && outer.min.y <= inner.min.y && outer.min.z <= inner.min.z &&
           outer.max.x >= inner.max.x && outer.max.y >= inner.max.y && outer.max.z >= inner.max.z;
}

void CheckBoxes(const RefittingPCAIndex& index, const std::vector<BoundingBox>& boxes) {
    bool ok = true;
    const auto nodes = index.Nodes();
    const auto prims = index.PrimIndices();
    for (const auto& n : nodes) {
        if (n.count > 0u) {
            for (std::uint32_t k = 0; k < n.count; ++k) ok = ok && Contains(n.box, boxes[prims[n.childOrFirst + k]]);
        } else {
            ok = ok && Contains(n.box, nodes[n.childOrFirst].box) && Contains(n.box, nodes[n.childOrFirst + 1u].box);
        }
    }
    CHECK(ok);
}

bool Parity(const RefittingPCAIndex& index, const BruteForceIndex& oracle, const std::vector<Frustum>& frusta) {
    std::vector<std::size_t> a;
    std::vector<std::size_t> b;
    for (const Frustum& f : frusta) {
        index.Query(f, a);
        oracle.QuerySorted(f, b);
        if (a != b) return false;
    }
    return true;
}

} // namespace

int main() {
    const std::vector<Frustum> frusta = Frusta();

    // Parity and containment through moves, at three tolerances.
    for (const double tolerance : { 0.0, 0.20, 1000.0 }) {
        std::vector<BoundingBox> boxes = Scene(5000u, 42u);
        RefittingPCAIndex index(nosp::spatial::PartitionConfig{}, tolerance);
        BruteForceIndex oracle;
        index.Build(boxes);
        oracle.Build(boxes);
        CHECK(Parity(index, oracle, frusta));

        std::mt19937 rng(7u);
        std::uniform_real_distribution<float> step(-30.0f, 30.0f);
        bool allParity = true;
        for (int m = 0; m < 300; ++m) {
            const std::size_t id = rng() % boxes.size();
            const Vector3 c{ (boxes[id].min.x + boxes[id].max.x) * 0.5f + step(rng), (boxes[id].min.y + boxes[id].max.y) * 0.5f + step(rng), (boxes[id].min.z + boxes[id].max.z) * 0.5f + step(rng) };
            boxes[id] = BoxAt(c.x, c.y, c.z);
            index.Update(id, boxes[id]);
            oracle.Update(id, boxes[id]);
            if (m % 25 == 0) allParity = allParity && Parity(index, oracle, frusta);
        }
        CHECK(allParity);
        CHECK(Parity(index, oracle, frusta));
        CheckBoxes(index, boxes);
        CHECK(index.Stats().updates == 300u);
        CHECK(index.Stats().refits + index.Stats().rebuilds == 300u);
        if (tolerance >= 1000.0) CHECK(index.Stats().rebuilds == 0u);
        if (tolerance == 0.0) CHECK(index.Stats().rebuilds > 0u);
    }

    // Tolerance: small moves stay under 20 % and refit only; sustained large ones rebuild,
    // and a rebuild restarts the measure.
    {
        std::vector<BoundingBox> boxes = Scene(5000u, 43u);
        RefittingPCAIndex index;
        index.Build(boxes);
        CHECK(index.Inflation() == 1.0);

        for (std::size_t id = 0; id < 50u; ++id) {
            boxes[id] = BoundingBox{ Vector3{ boxes[id].min.x + 0.01f, boxes[id].min.y, boxes[id].min.z },
                                     Vector3{ boxes[id].max.x + 0.01f, boxes[id].max.y, boxes[id].max.z } };
            index.Update(id, boxes[id]);
        }
        CHECK(index.Stats().rebuilds == 0u);
        CHECK(index.Stats().refits == 50u);
        CHECK(index.Inflation() <= 1.20);
        CheckBoxes(index, boxes);

        // Steady drift swells leaves gradually until the tolerance trips. The peak is read
        // before each Update, because the Update that trips also rebuilds and restarts.
        std::mt19937 rng(9u);
        std::uniform_real_distribution<float> drift(-0.3f, 0.3f);
        double highest = 0.0;
        std::size_t moved = 0u;
        while (index.Stats().rebuilds == 0u && moved < 2000000u) {
            highest = std::max(highest, index.Inflation());
            const std::size_t id = rng() % boxes.size();
            const Vector3 d{ drift(rng), drift(rng), drift(rng) };
            boxes[id] = BoundingBox{ Vector3{ boxes[id].min.x + d.x, boxes[id].min.y + d.y, boxes[id].min.z + d.z },
                                     Vector3{ boxes[id].max.x + d.x, boxes[id].max.y + d.y, boxes[id].max.z + d.z } };
            index.Update(id, boxes[id]);
            ++moved;
        }
        CHECK(index.Stats().rebuilds == 1u);
        CHECK(moved > 1u);       // gradual, not a single jump
        CHECK(highest > 1.0);    // the measure really rose
        CHECK(highest <= 1.20);  // every state kept before the trip was within tolerance
        CHECK(index.Inflation() == 1.0);
        CheckBoxes(index, boxes);
        std::printf("tolerance trip: after %zu drift moves, peak kept inflation %.4f\n", moved, highest);

        // One far jump stretches a leaf across the scene, which this measure counts at once.
        const std::size_t before = index.Stats().rebuilds;
        boxes[100] = BoxAt(60.0f, -60.0f, 60.0f);
        index.Update(100u, boxes[100]);
        CHECK(index.Stats().rebuilds == before + 1u);
        CheckBoxes(index, boxes);

        // A triggered rebuild: report what it allocates. PCAOrientedIndex::Build owns that
        // path, so this is a measurement of today's behaviour, not a promise.
        nosp::test::WarmUpAllocator();
        nosp::test::ResetAllocCounters();
        const std::size_t allocBefore = nosp::test::CaptureAllocSnapshot();
        boxes[200] = BoxAt(-60.0f, 60.0f, -60.0f);
        index.Update(200u, boxes[200]);
        const std::size_t allocAfter = nosp::test::CaptureAllocSnapshot();
        CHECK(index.Stats().rebuilds == before + 2u);
        std::printf("allocations during one triggered rebuild: %zu\n", allocAfter - allocBefore);
    }

    // Allocation.
    {
        std::vector<BoundingBox> boxes = Scene(5000u, 44u);
        RefittingPCAIndex index(nosp::spatial::PartitionConfig{}, 1000.0);
        index.Build(boxes);
        std::vector<std::size_t> visible;
        visible.reserve(boxes.size());
        index.Query(frusta[0], visible); // warm-up
        nosp::test::WarmUpAllocator();
        const BoundingBox moved = BoxAt(1.0f, 2.0f, 3.0f);
        NOSP_EXPECT_NO_ALLOC({
            for (std::size_t id = 0; id < 200u; ++id) index.Update(id, moved);
        });
        NOSP_EXPECT_NO_ALLOC({
            for (const Frustum& f : frusta) index.Query(f, visible);
        });
        CHECK(index.Stats().rebuilds == 0u);
    }

    // Edges.
    {
        RefittingPCAIndex empty;
        empty.Build({});
        std::vector<std::size_t> visible{ 1u };
        empty.Query(frusta[0], visible);
        CHECK(visible.empty());
        empty.Update(0u, BoxAt(0.0f, 0.0f, 0.0f)); // unknown id: ignored
        CHECK(empty.Stats().updates == 0u);

        std::vector<BoundingBox> one{ BoxAt(0.0f, 0.0f, 0.0f) };
        RefittingPCAIndex single;
        single.Build(one);
        single.Query(frusta[0], visible);
        CHECK(visible.size() == 1u);
        single.Update(5u, BoxAt(1.0f, 1.0f, 1.0f)); // out of range: ignored
        CHECK(single.Stats().updates == 0u);
        single.Update(0u, BoxAt(0.1f, 0.0f, 0.0f));
        CHECK(single.Stats().updates == 1u);
        single.Query(frusta[0], visible);
        CHECK(visible.size() == 1u);

        // Flat boxes: zero baseline volume. A move that gives a leaf volume must rebuild,
        // not divide by zero, and the sets must still match the oracle.
        std::vector<BoundingBox> flat;
        for (int i = 0; i < 200; ++i) {
            const float x = static_cast<float>(i % 20) - 10.0f;
            const float z = static_cast<float>(i / 20) - 5.0f;
            flat.push_back(BoundingBox{ Vector3{ x, 0.0f, z }, Vector3{ x + 0.5f, 0.0f, z + 0.5f } });
        }
        RefittingPCAIndex planar;
        BruteForceIndex oracle;
        planar.Build(flat);
        oracle.Build(flat);
        CHECK(planar.Inflation() == 1.0);
        flat[3] = BoxAt(0.0f, 5.0f, 0.0f);
        planar.Update(3u, flat[3]);
        oracle.Update(3u, flat[3]);
        CHECK(planar.Stats().rebuilds == 1u);
        CHECK(Parity(planar, oracle, frusta));
    }

    std::printf("refitting_pca_index: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0 && nosp::test::GetFailureCount() == 0) ? 0 : 1;
}
