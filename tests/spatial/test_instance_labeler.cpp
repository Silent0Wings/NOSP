// InstanceCullingLabeler: the per-candidate culling cost (AABB-frustum tests + returned
// instances) that the oracle split predictor learns from. Checks: exact counts on a
// hand-built 8-instance fixture; the labels equal an independent recount on a seeded
// scene; the labelled visible set equals BruteForceIndex's and NOSPNeuralIndex's for
// every candidate; the .nospinst round trip and every refusal path (CRC, magic,
// version, size); and deterministic bytes across two runs.

#include "nosp/spatial/InstanceCullingLabeler.hpp"
#include "nosp/math/Crc32.hpp"
#include "nosp/math/Geometry.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/NOSPNeuralIndex.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <random>
#include <set>
#include <string>
#include <vector>

using nosp::math::Frustum;
using nosp::math::FrustumPlane;
using nosp::spatial::BruteForceIndex;
using nosp::spatial::CandidateAxis;
using nosp::spatial::CandidateCost;
using nosp::spatial::CandidateCount;
using nosp::spatial::CandidateIndex;
using nosp::spatial::CandidateOffset;
using nosp::spatial::CandidateOffsetIndex;
using nosp::spatial::CountCandidate;
using nosp::spatial::InstanceLabelSet;
using nosp::spatial::LabelFrustum;
using nosp::spatial::LabelInstanceCulling;
using nosp::spatial::NOSPNeuralIndex;
using nosp::spatial::PoseLabel;
using nosp::SpatialSplit;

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

float Comp(const Vector3& v, int axis) {
    return axis == 0 ? v.x : (axis == 1 ? v.y : v.z);
}

/// Six planes; only plane 0 (x >= cut) is active, the rest always contain every box.
Frustum HalfSpaceX(float cut) {
    Frustum f{};
    f.planes[0] = FrustumPlane{ Vector3{ 1.0f, 0.0f, 0.0f }, -cut };
    for (int i = 1; i < 6; ++i) {
        f.planes[i] = FrustumPlane{ Vector3{ 0.0f, 1.0f, 0.0f }, 1.0e6f };
    }
    return f;
}

/// The eight unit boxes [i, i+1] x [0, 1] x [0, 1], i = 0..7.
std::vector<BoundingBox> EightBoxes() {
    std::vector<BoundingBox> boxes;
    for (int i = 0; i < 8; ++i) {
        boxes.push_back(BoundingBox{ Vector3{ float(i), 0.0f, 0.0f }, Vector3{ float(i + 1), 1.0f, 1.0f } });
    }
    return boxes;
}

/// Seeded scene of \p count random boxes inside [-extent, extent]^3.
std::vector<BoundingBox> SeededScene(std::size_t count, std::uint32_t seed, float extent) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> posDist(-extent, extent);
    std::uniform_real_distribution<float> sizeDist(0.5f, 3.0f);
    std::vector<BoundingBox> boxes(count);
    for (std::size_t i = 0; i < count; ++i) {
        const float cx = posDist(rng);
        const float cy = posDist(rng);
        const float cz = posDist(rng);
        const float sx = sizeDist(rng);
        const float sy = sizeDist(rng);
        const float sz = sizeDist(rng);
        boxes[i] = BoundingBox{ Vector3{ cx - sx, cy - sy, cz - sz }, Vector3{ cx + sx, cy + sy, cz + sz } };
    }
    return boxes;
}

Camera3D OrbitCamera(float angleRadians, float radius, float height) {
    Camera3D cam{};
    cam.position = Vector3{ radius * std::cos(angleRadians), height, radius * std::sin(angleRadians) };
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

/// Independent recount of one candidate, written from the rule in the labeler's
/// header (explicit id lists and std::set, no flag array): a group costs one
/// box test when it is non-empty; each member of a passing group costs one test;
/// the right group skips ids the left group returned.
struct Reference {
    std::uint64_t tests = 0;
    std::set<std::size_t> visible;
};

Reference ReferenceCount(const std::vector<BoundingBox>& boxes, const BoundingBox& scene,
                         int axis, float offset, const Frustum& frustum) {
    const float lo = Comp(scene.min, axis);
    const float hi = Comp(scene.max, axis);
    const float cut = lo + offset * (hi - lo);

    std::vector<std::size_t> left;
    std::vector<std::size_t> right;
    for (std::size_t i = 0; i < boxes.size(); ++i) {
        if (Comp(boxes[i].min, axis) <= cut) left.push_back(i);
        if (Comp(boxes[i].max, axis) >= cut) right.push_back(i);
    }
    const auto boundsOf = [&boxes](const std::vector<std::size_t>& ids) {
        BoundingBox b = nosp::math::EmptyBox();
        for (const std::size_t id : ids) b = nosp::math::UnionBox(b, boxes[id]);
        return b;
    };

    Reference r;
    std::set<std::size_t> fromLeft;
    if (!left.empty()) {
        ++r.tests;
        if (frustum.Intersects(boundsOf(left))) {
            for (const std::size_t id : left) {
                ++r.tests;
                if (frustum.Intersects(boxes[id])) fromLeft.insert(id);
            }
        }
    }
    r.visible = fromLeft;
    if (!right.empty()) {
        ++r.tests;
        if (frustum.Intersects(boundsOf(right))) {
            for (const std::size_t id : right) {
                if (fromLeft.count(id) != 0) continue;
                ++r.tests;
                if (frustum.Intersects(boxes[id])) r.visible.insert(id);
            }
        }
    }
    return r;
}

std::vector<std::size_t> SortedVisible(const nosp::spatial::SpatialIndex& index, const Frustum& frustum) {
    std::vector<std::size_t> out;
    index.Query(frustum, out);
    std::sort(out.begin(), out.end());
    return out;
}

// ---------------------------------------------------------------------------

/// U: exact costs on a hand-built 8-instance fixture (see the comments for each count).
void TestHandFixtureCounts() {
    const std::vector<BoundingBox> boxes = EightBoxes();
    const BoundingBox scene = nosp::spatial::SceneBoundsOf(boxes);
    const Frustum frustum = HalfSpaceX(2.5f); // keeps boxes with max.x >= 2.5: ids 2..7

    // Along x, cut = 4 (offset 0.5): left {0..4} box [0,5], right {3..7} box [3,8].
    // Group tests 2; left scan 5 tests (returns 2,3,4); right scan skips 3,4 and
    // tests 5,6,7 (returns 5,6,7). Total 2 + 5 + 3 = 10 tests, 6 returned.
    CandidateCount c = CountCandidate(boxes, scene, SpatialSplit{ 0, 0.5f }, frustum);
    CHECK(c.aabbTests == 10);
    CHECK(c.returned == 6);

    // Cut = 0 (offset 0): left {0} box [0,1] fails the test; right is all 8 boxes.
    // Group tests 2 + 8 instance tests = 10, 6 returned.
    c = CountCandidate(boxes, scene, SpatialSplit{ 0, 0.0f }, frustum);
    CHECK(c.aabbTests == 10);
    CHECK(c.returned == 6);

    // Cut = 8 (offset 1): left is all 8 (box [0,8]); right {7} is skipped (returned
    // by the left scan). Group tests 2 + 8 = 10, 6 returned.
    c = CountCandidate(boxes, scene, SpatialSplit{ 0, 1.0f }, frustum);
    CHECK(c.aabbTests == 10);
    CHECK(c.returned == 6);

    // Along y (and z) every box spans the full cut: both groups hold all 8.
    // Left scan 8 tests (returns 2..7); right scan tests only 0 and 1. 2 + 8 + 2 = 12.
    c = CountCandidate(boxes, scene, SpatialSplit{ 1, 0.5f }, frustum);
    CHECK(c.aabbTests == 12);
    CHECK(c.returned == 6);
    c = CountCandidate(boxes, scene, SpatialSplit{ 2, 0.5f }, frustum);
    CHECK(c.aabbTests == 12);
    CHECK(c.returned == 6);

    // The returned count is the brute-force visible count.
    BruteForceIndex oracle;
    oracle.Build(boxes);
    std::vector<std::size_t> visible;
    oracle.Query(frustum, visible);
    CHECK(visible.size() == 6);
}

/// Candidate grid arithmetic: index <-> (axis, offset index) and the offset values.
void TestCandidateGrid() {
    CHECK(nosp::spatial::kCandidateCount == 3 * 51);
    for (std::size_t c = 0; c < nosp::spatial::kCandidateCount; ++c) {
        CHECK(CandidateIndex(CandidateAxis(c), CandidateOffsetIndex(c)) == c);
    }
    CHECK(CandidateOffset(0) == 0.0f);
    CHECK(CandidateOffset(25) == 0.5f);
    CHECK(CandidateOffset(50) == 1.0f);
    CHECK(CandidateAxis(0) == 0 && CandidateOffsetIndex(0) == 0);
    CHECK(CandidateAxis(152) == 2 && CandidateOffsetIndex(152) == 50);
}

/// U: every label equals the independent recount, and the labelled visible count
/// equals BruteForceIndex's and NOSPNeuralIndex's for every candidate.
void TestLabelsEqualRecount() {
    const std::vector<BoundingBox> boxes = SeededScene(300, 4242u, 20.0f);
    const BoundingBox scene = nosp::spatial::SceneBoundsOf(boxes);
    const LabelFrustum params{ 16.0f / 9.0f, 0.1f, 500.0f };

    std::vector<Camera3D> poses;
    for (int i = 0; i < 6; ++i) {
        poses.push_back(OrbitCamera(0.6f * float(i), 60.0f, 15.0f));
    }
    const InstanceLabelSet labels = LabelInstanceCulling(boxes, poses, params);
    CHECK(labels.poses.size() == poses.size());
    CHECK(labels.instanceCount == boxes.size());

    BruteForceIndex oracle;
    oracle.Build(boxes);
    NOSPNeuralIndex index;
    index.Build(boxes);

    for (std::size_t p = 0; p < poses.size(); ++p) {
        const Frustum frustum = nosp::render::MakeFrustumFromCamera(poses[p], params.aspect, params.nearDist, params.farDist);
        const PoseLabel& label = labels.poses[p];
        CHECK(label.aabbTests.size() == nosp::spatial::kCandidateCount);

        std::vector<std::size_t> oracleVisible;
        oracle.Query(frustum, oracleVisible);
        CHECK(label.visibleCount == oracleVisible.size());

        for (std::size_t c = 0; c < nosp::spatial::kCandidateCount; ++c) {
            const int axis = CandidateAxis(c);
            const float offset = CandidateOffset(CandidateOffsetIndex(c));
            const Reference ref = ReferenceCount(boxes, scene, axis, offset, frustum);

            CHECK(label.aabbTests[c] == ref.tests);
            CHECK(label.visibleCount == ref.visible.size());
            CHECK(CandidateCost(label, c) == ref.tests + ref.visible.size());

            // The partition the labels assume is the one NOSPNeuralIndex builds.
            index.SetSplit(SpatialSplit{ axis, offset });
            const std::vector<std::size_t> indexVisible = SortedVisible(index, frustum);
            const std::set<std::size_t> refSet = ref.visible;
            CHECK(std::vector<std::size_t>(refSet.begin(), refSet.end()) == indexVisible);
            CHECK(indexVisible == oracleVisible);
        }
    }
}

/// U: the oracle (argmin) cost is <= every candidate cost, and the argmin is the
/// first candidate of minimum cost.
void TestArgminIsMinimum() {
    const std::vector<BoundingBox> boxes = SeededScene(200, 99u, 20.0f);
    std::vector<Camera3D> poses;
    for (int i = 0; i < 4; ++i) poses.push_back(OrbitCamera(1.1f * float(i), 45.0f, 10.0f));
    const InstanceLabelSet labels = LabelInstanceCulling(boxes, poses, LabelFrustum{});

    for (const PoseLabel& label : labels.poses) {
        const std::size_t best = nosp::spatial::ArgminCandidate(label);
        const std::uint64_t bestCost = CandidateCost(label, best);
        std::uint64_t minCost = CandidateCost(label, 0);
        std::size_t firstMin = 0;
        for (std::size_t c = 0; c < nosp::spatial::kCandidateCount; ++c) {
            CHECK(bestCost <= CandidateCost(label, c));
            if (CandidateCost(label, c) < minCost) {
                minCost = CandidateCost(label, c);
                firstMin = c;
            }
        }
        CHECK(bestCost == minCost);
        CHECK(best == firstMin);
    }
}

/// N: a label set is a function of its inputs; two runs give identical bytes.
void TestDeterministicBytes() {
    const std::vector<BoundingBox> boxes = SeededScene(150, 7u, 20.0f);
    std::vector<Camera3D> poses;
    for (int i = 0; i < 3; ++i) poses.push_back(OrbitCamera(0.9f * float(i), 50.0f, 12.0f));
    const auto first = nosp::spatial::SerializeInstanceLabels(LabelInstanceCulling(boxes, poses, LabelFrustum{}));
    const auto second = nosp::spatial::SerializeInstanceLabels(LabelInstanceCulling(boxes, poses, LabelFrustum{}));
    CHECK(first == second);
}

void ExpectSameLabels(const InstanceLabelSet& a, const InstanceLabelSet& b) {
    CHECK(a.sceneFingerprint == b.sceneFingerprint);
    CHECK(a.instanceCount == b.instanceCount);
    CHECK(a.sphere.center.x == b.sphere.center.x && a.sphere.center.y == b.sphere.center.y &&
          a.sphere.center.z == b.sphere.center.z && a.sphere.radius == b.sphere.radius);
    CHECK(a.frustum.aspect == b.frustum.aspect && a.frustum.nearDist == b.frustum.nearDist &&
          a.frustum.farDist == b.frustum.farDist);
    CHECK(a.poses.size() == b.poses.size());
    if (a.poses.size() != b.poses.size()) return;
    for (std::size_t p = 0; p < a.poses.size(); ++p) {
        const PoseLabel& x = a.poses[p];
        const PoseLabel& y = b.poses[p];
        CHECK(x.visibleCount == y.visibleCount);
        CHECK(x.aabbTests == y.aabbTests);
        CHECK(x.pose.position.x == y.pose.position.x && x.pose.position.y == y.pose.position.y &&
              x.pose.position.z == y.pose.position.z);
        CHECK(x.pose.target.x == y.pose.target.x && x.pose.target.y == y.pose.target.y &&
              x.pose.target.z == y.pose.target.z);
        CHECK(x.pose.up.x == y.pose.up.x && x.pose.up.y == y.pose.up.y && x.pose.up.z == y.pose.up.z);
        CHECK(x.pose.fovy == y.pose.fovy);
        CHECK(x.pose.projection == y.pose.projection);
    }
}

/// D: serialise -> parse and write -> read both return the labels exactly.
void TestRoundTrip() {
    const std::vector<BoundingBox> boxes = SeededScene(120, 31u, 20.0f);
    std::vector<Camera3D> poses;
    for (int i = 0; i < 3; ++i) poses.push_back(OrbitCamera(0.7f * float(i), 55.0f, 9.0f));
    const InstanceLabelSet labels = LabelInstanceCulling(boxes, poses, LabelFrustum{ 1.25f, 0.2f, 300.0f });

    const std::vector<std::uint8_t> bytes = nosp::spatial::SerializeInstanceLabels(labels);
    CHECK(bytes.size() == nosp::spatial::kInstanceLabelHeaderBytes +
                              poses.size() * nosp::spatial::kInstanceLabelPoseBytes +
                              nosp::spatial::kInstanceLabelTrailerBytes);

    InstanceLabelSet parsed;
    std::string error;
    CHECK(nosp::spatial::ParseInstanceLabels(bytes, parsed, error));
    ExpectSameLabels(labels, parsed);
    CHECK(nosp::spatial::SerializeInstanceLabels(parsed) == bytes);

    const std::filesystem::path path = std::filesystem::temp_directory_path() / "nosp_instance_labeler_test.nospinst";
    std::string fileError;
    CHECK(nosp::spatial::WriteInstanceLabels(path, labels, fileError));
    InstanceLabelSet fromFile;
    CHECK(nosp::spatial::ReadInstanceLabels(path, fromFile, fileError));
    ExpectSameLabels(labels, fromFile);
    std::error_code ec;
    std::filesystem::remove(path, ec);
}

/// D: every refusal path leaves the output untouched and names the reason.
void TestRefusals() {
    const std::vector<BoundingBox> boxes = SeededScene(40, 5u, 10.0f);
    const std::vector<Camera3D> poses = { OrbitCamera(0.0f, 30.0f, 5.0f), OrbitCamera(1.0f, 30.0f, 5.0f) };
    const std::vector<std::uint8_t> good =
        nosp::spatial::SerializeInstanceLabels(LabelInstanceCulling(boxes, poses, LabelFrustum{}));

    // A flipped body byte fails the CRC.
    {
        std::vector<std::uint8_t> bad = good;
        std::uint8_t& target = bad[nosp::spatial::kInstanceLabelHeaderBytes + 50];
        target = static_cast<std::uint8_t>(target ^ 0x01u);
        InstanceLabelSet out;
        std::string error;
        CHECK(!nosp::spatial::ParseInstanceLabels(bad, out, error));
        CHECK(error.find("CRC") != std::string::npos);
    }
    // A flipped trailer byte fails the CRC.
    {
        std::vector<std::uint8_t> bad = good;
        bad.back() = static_cast<std::uint8_t>(bad.back() ^ 0x80u);
        InstanceLabelSet out;
        std::string error;
        CHECK(!nosp::spatial::ParseInstanceLabels(bad, out, error));
        CHECK(error.find("CRC") != std::string::npos);
    }
    // A truncated file is refused.
    {
        std::vector<std::uint8_t> bad(good.begin(), good.end() - 1);
        InstanceLabelSet out;
        std::string error;
        CHECK(!nosp::spatial::ParseInstanceLabels(bad, out, error));
        CHECK(!error.empty());
    }
    // Bad magic is refused (checked before the CRC).
    {
        std::vector<std::uint8_t> bad = good;
        bad[0] = 'X';
        InstanceLabelSet out;
        std::string error;
        CHECK(!nosp::spatial::ParseInstanceLabels(bad, out, error));
        CHECK(error.find("magic") != std::string::npos);
    }
    // With a valid CRC, a wrong pose count is refused on the size check.
    {
        std::vector<std::uint8_t> bad = good;
        const std::size_t poseCountOffset = 8 + 4 + 4 + 4 + 4 + 4 + 4 + 4; // magic..instanceCount
        bad[poseCountOffset] = 3; // pose count 2 -> 3
        const std::uint32_t crc = nosp::math::Crc32(bad.data(), bad.size() - 4);
        for (int i = 0; i < 4; ++i) bad[bad.size() - 4 + std::size_t(i)] = std::uint8_t((crc >> (8 * i)) & 0xFFu);
        InstanceLabelSet out;
        std::string error;
        CHECK(!nosp::spatial::ParseInstanceLabels(bad, out, error));
        CHECK(error.find("pose count") != std::string::npos);
    }
    // With a valid CRC, a wrong version is refused.
    {
        std::vector<std::uint8_t> bad = good;
        bad[8] = 2;
        const std::uint32_t crc = nosp::math::Crc32(bad.data(), bad.size() - 4);
        for (int i = 0; i < 4; ++i) bad[bad.size() - 4 + std::size_t(i)] = std::uint8_t((crc >> (8 * i)) & 0xFFu);
        InstanceLabelSet out;
        std::string error;
        CHECK(!nosp::spatial::ParseInstanceLabels(bad, out, error));
        CHECK(error.find("version") != std::string::npos);
    }
    // The untouched image still parses.
    {
        InstanceLabelSet out;
        std::string error;
        CHECK(nosp::spatial::ParseInstanceLabels(good, out, error));
    }
}

/// The fingerprint identifies the instance set: one moved box changes it.
void TestFingerprintSensitive() {
    std::vector<BoundingBox> boxes = SeededScene(50, 11u, 10.0f);
    const std::uint64_t before = nosp::spatial::SceneFingerprint(boxes);
    boxes[17].max.y += 0.25f;
    CHECK(nosp::spatial::SceneFingerprint(boxes) != before);
}

} // namespace

int main() {
    std::printf("Running instance culling labeler tests...\n");

    TestHandFixtureCounts();
    TestCandidateGrid();
    TestLabelsEqualRecount();
    TestArgminIsMinimum();
    TestDeterministicBytes();
    TestRoundTrip();
    TestRefusals();
    TestFingerprintSensitive();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
