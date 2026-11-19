// Tests for oriented-bsp-builder Stage 1 --
// .ignore/implementation/plan_oriented_bsp_builder.md (Stage 3, items 9-12).
//
// House CHECK harness (same shape as tests/spatial/test_pca_oriented_index.cpp):
// local CHECK macro, own main(), exit 0/1. The zero-allocation gate uses the
// shared tests/NoAllocTestHarness.hpp counters.
//
// Coverage:
//   T1 sanitizer units (G1): zero / NaN / Inf / tiny / huge normals, canonical
//      sign, offset clamp and midpoint fallback, p_split NaN and range.
//   T2 limits sanitization and the pool bound.
//   T3 forced fallbacks (G2): an empty-child predicted split is replaced by the
//      median; an accepted predicted split keeps its plane.
//   T4 stop rule and depth cap leaves; Bsp mode rejected; empty / single input.
//   T5 degenerate scenes (identical centres) and the default (no proposal) path.
//   T6 Update() rebuilds and keeps the invariants and oracle parity.
//   T7 fuzz: 1000 seeded cases with NaN / Inf / extreme proposals and random
//      limits; every case must satisfy the tree invariants (G1-G4). Reduced
//      CI size; the full 100k run is a deferred HIGH PRIORITY run item.
//   T8 determinism: same input -> identical tree bytes, also after a builder
//      was used on another scene (no state leaks across rebuilds).
//   T9 oracle parity: Query (through SpatialIndex::QuerySorted) equals
//      BruteForceIndex on random frusta, for every scene kind and proposal mode.
//   T10 zero allocation: Build after Reserve, and Query after one warm-up.
//   T11 plan item 10: leaf membership parity with PCAOrientedIndex.
// CheckTree also holds the per-node minimum child ratio, so T7's fuzz checks it on every case.

#include "nosp/spatial/OrientedBSPBuilder.hpp"
#include "nosp/math/Geometry.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/PCAOrientedIndex.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/SymmetricEigen3.hpp"
#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <random>
#include <span>
#include <utility>
#include <vector>

using nosp::spatial::BruteForceIndex;
using nosp::spatial::Frustum;
using nosp::spatial::OrientedBSPBuilder;
using nosp::spatial::OrientedBSPNode;
using nosp::spatial::OrientedBuildLimits;
using nosp::spatial::OrientedBuildMode;
using nosp::spatial::OrientedBuildReport;
using nosp::spatial::OrientedLeafReason;
using nosp::spatial::OrientedNodePoolCapacity;
using nosp::spatial::OrientedPlane;
using nosp::spatial::OrientedSplitParams;
using nosp::spatial::OrientedSplitProposer;
using nosp::spatial::SanitizedSplit;
using nosp::spatial::SanitizeSplitParams;
using nosp::spatial::SpatialIndex;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

constexpr float kNaN = std::numeric_limits<float>::quiet_NaN();
constexpr float kInf = std::numeric_limits<float>::infinity();
constexpr float kFltMax = std::numeric_limits<float>::max();
constexpr std::uint32_t kSeedBase = 20261028u;
// CI size (plan Stage 3 item 11). The plan's 100k run: --fuzz-cases 100000.
int g_fuzzCases = 1000;
constexpr int kParityFrusta = 96;

// Scene kinds.
constexpr int kUniform = 0;
constexpr int kDiagonal = 1;
constexpr int kClustered = 2;
constexpr int kIdenticalCentres = 3;
constexpr int kFlat = 4;
constexpr int kSceneKinds = 5;

// ---- helpers ----------------------------------------------------------------

BoundingBox BoxAt(float cx, float cy, float cz, float half) {
    BoundingBox b;
    b.min = { cx - half, cy - half, cz - half };
    b.max = { cx + half, cy + half, cz + half };
    return b;
}

bool BoxContains(const BoundingBox& outer, const BoundingBox& inner) noexcept {
    return inner.min.x >= outer.min.x && inner.min.y >= outer.min.y && inner.min.z >= outer.min.z &&
           inner.max.x <= outer.max.x && inner.max.y <= outer.max.y && inner.max.z <= outer.max.z;
}

bool NearF(float a, float b, float eps) noexcept {
    return std::fabs(a - b) <= eps;
}

bool SameBits(float a, float b) noexcept {
    return std::memcmp(&a, &b, sizeof(float)) == 0;
}

bool SameVec(const Vector3& a, const Vector3& b) noexcept {
    return SameBits(a.x, b.x) && SameBits(a.y, b.y) && SameBits(a.z, b.z);
}

bool SameBox(const BoundingBox& a, const BoundingBox& b) noexcept {
    return SameVec(a.min, b.min) && SameVec(a.max, b.max);
}

std::array<std::size_t, 19> ReportKey(const OrientedBuildReport& r) {
    return { static_cast<std::size_t>(r.valid),
             r.primitiveCount,
             r.nodeCount,
             r.leafCount,
             r.maxDepthReached,
             r.poolCapacity,
             r.objectsPerLeafMax,
             r.normalFallbacks,
             r.offsetFallbacks,
             r.offsetClamps,
             r.probabilityClamps,
             r.predictedSplits,
             r.defaultSplits,
             r.medianFallbacks,
             r.emptyChildRecoveries,
             r.bucketLeaves,
             r.depthCapLeaves,
             r.stopLeaves,
             r.poolFullLeaves };
}

/// Bit-exact comparison of two built trees: nodes, primitive order, report.
bool SameTree(const OrientedBSPBuilder& a, const OrientedBSPBuilder& b) {
    const auto na = a.Nodes();
    const auto nb = b.Nodes();
    if (na.size() != nb.size()) return false;
    for (std::size_t i = 0; i < na.size(); ++i) {
        const OrientedBSPNode& x = na[i];
        const OrientedBSPNode& y = nb[i];
        if (!SameBox(x.box, y.box) || x.childOrFirst != y.childOrFirst || x.count != y.count ||
            x.axis != y.axis || x.reason != y.reason || !SameVec(x.plane.normal, y.plane.normal) ||
            !SameBits(x.plane.offset, y.plane.offset)) {
            return false;
        }
    }
    const auto pa = a.PrimIndices();
    const auto pb = b.PrimIndices();
    if (pa.size() != pb.size() || !std::equal(pa.begin(), pa.end(), pb.begin())) return false;
    return ReportKey(a.Report()) == ReportKey(b.Report());
}

OrientedSplitParams Params(Vector3 n, float offset, float p) {
    OrientedSplitParams s;
    s.normal = n;
    s.offset = offset;
    s.splitProbability = p;
    return s;
}

// ---- scenes -----------------------------------------------------------------

std::vector<BoundingBox> MakeScene(std::mt19937& rng, std::size_t n, int kind) {
    std::vector<BoundingBox> boxes;
    boxes.reserve(n);
    std::uniform_real_distribution<float> pos(-10.0f, 10.0f);
    std::uniform_real_distribution<float> half(0.05f, 1.0f);
    std::uniform_real_distribution<float> jitter(-0.3f, 0.3f);
    std::uniform_real_distribution<float> u01(0.0f, 1.0f);
    for (std::size_t i = 0; i < n; ++i) {
        switch (kind) {
            case kUniform:
                boxes.push_back(BoxAt(pos(rng), pos(rng), pos(rng), half(rng)));
                break;
            case kDiagonal: {
                const float base = -10.0f + 20.0f * u01(rng);
                boxes.push_back(BoxAt(base + jitter(rng), base + jitter(rng), base + jitter(rng),
                                      0.02f + 0.2f * half(rng)));
                break;
            }
            case kClustered: {
                const std::size_t k = i % 6;
                const float cx = -7.5f + 3.0f * static_cast<float>(k % 3);
                const float cy = -2.5f + 5.0f * static_cast<float>(k / 3);
                boxes.push_back(BoxAt(cx + 0.8f * jitter(rng), cy + 0.8f * jitter(rng),
                                      0.8f * jitter(rng), 0.1f + 0.3f * half(rng)));
                break;
            }
            case kIdenticalCentres:
                boxes.push_back(BoxAt(1.0f, 2.0f, 3.0f, 0.1f + 0.05f * static_cast<float>(i % 5)));
                break;
            case kFlat: {
                const float x = pos(rng);
                const float y = pos(rng);
                const float z = pos(rng);
                BoundingBox b;
                b.min = { x - half(rng), y, z - half(rng) };
                b.max = { x + half(rng), y, z + half(rng) };
                boxes.push_back(b);
                break;
            }
            default:
                break;
        }
    }
    return boxes;
}

// ---- random proposals (the untrusted predictor) -----------------------------

Vector3 RandomNormal(std::mt19937& rng) {
    std::uniform_int_distribution<int> pick(0, 9);
    std::uniform_real_distribution<float> unit(-1.0f, 1.0f);
    std::uniform_real_distribution<float> wide(-5.0f, 5.0f);
    std::uniform_real_distribution<float> tiny(-1e-9f, 1e-9f);
    switch (pick(rng)) {
        case 0:  return { unit(rng), unit(rng), unit(rng) };
        case 1:  return { 0.0f, 0.0f, 0.0f };
        case 2:  return { kNaN, unit(rng), unit(rng) };
        case 3:  return { unit(rng), kInf, -kInf };
        case 4:  return { 1e30f, -1e30f, 1e30f };
        case 5:  return { tiny(rng), tiny(rng), tiny(rng) };
        case 6:  return { wide(rng), wide(rng), wide(rng) };
        case 7:  return { 0.0f, 0.0f, -2.0f };
        case 8:  return { kFltMax, kFltMax, -kFltMax };
        default: return { -0.0f, 0.0f, -0.0f };
    }
}

float RandomOffset(std::mt19937& rng) {
    std::uniform_int_distribution<int> pick(0, 9);
    std::uniform_real_distribution<float> wide(-2.0f, 3.0f);
    std::uniform_real_distribution<float> unit(0.0f, 1.0f);
    switch (pick(rng)) {
        case 0:  return wide(rng);
        case 1:  return kNaN;
        case 2:  return kInf;
        case 3:  return -kInf;
        case 4:  return 0.0f;
        case 5:  return 1.0f;
        case 6:  return kFltMax;
        case 7:  return -kFltMax;
        case 8:  return unit(rng);
        default: return 0.5f;
    }
}

float RandomProbability(std::mt19937& rng) {
    std::uniform_int_distribution<int> pick(0, 9);
    std::uniform_real_distribution<float> wide(-1.0f, 2.0f);
    std::uniform_real_distribution<float> unit(0.0f, 1.0f);
    switch (pick(rng)) {
        case 0:  return wide(rng);
        case 1:  return kNaN;
        case 2:  return kInf;
        case 3:  return -kInf;
        case 4:  return 0.0f;
        case 5:  return 1.0f;
        case 6:  return 0.5f;
        case 7:  return unit(rng);
        case 8:  return 0.2f;
        default: return 0.9f;
    }
}

std::vector<OrientedSplitParams> RandomParamsVector(std::mt19937& rng, std::size_t count) {
    std::vector<OrientedSplitParams> out;
    out.reserve(count);
    for (std::size_t i = 0; i < count; ++i) {
        OrientedSplitParams p;
        p.normal = RandomNormal(rng);
        p.offset = RandomOffset(rng);
        p.splitProbability = RandomProbability(rng);
        out.push_back(p);
    }
    return out;
}

OrientedBuildLimits RandomLimits(std::mt19937& rng) {
    std::uniform_int_distribution<int> bucket(0, 16);
    std::uniform_int_distribution<int> depth(0, 20);
    std::uniform_int_distribution<int> pick(0, 4);
    std::uniform_real_distribution<float> unit(0.0f, 1.0f);
    OrientedBuildLimits l;
    l.bucketSize = static_cast<std::size_t>(bucket(rng));
    l.maxDepth = static_cast<std::size_t>(depth(rng));
    const int sCase = pick(rng);
    l.stopThreshold = (sCase == 0) ? kNaN : (sCase == 1) ? kInf : (sCase == 2) ? -1.0f
                    : (sCase == 3) ? 0.5f : unit(rng);
    const int rCase = pick(rng);
    l.minChildRatio = (rCase == 0) ? kNaN : (rCase == 1) ? 0.9f : (rCase == 2) ? -0.2f
                    : (rCase == 3) ? 0.5f : 0.5f * unit(rng);
    return l;
}

// ---- random frusta (shared extractor, same planes for oracle and index) -----

Frustum RandomFrustum(std::mt19937& rng, bool& degenerate) {
    std::uniform_real_distribution<float> posD(-15.0f, 15.0f);
    std::uniform_real_distribution<float> tgtD(-10.0f, 10.0f);
    std::uniform_real_distribution<float> fovD(20.0f, 100.0f);
    std::uniform_real_distribution<float> aspD(0.5f, 2.0f);
    std::uniform_real_distribution<float> nearD(0.05f, 1.0f);
    std::uniform_real_distribution<float> farD(10.0f, 60.0f);

    Camera3D cam{};
    cam.position = { posD(rng), posD(rng), posD(rng) };
    cam.target = { tgtD(rng), tgtD(rng), tgtD(rng) };
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = fovD(rng);
    cam.projection = CAMERA_PERSPECTIVE;
    // Sequenced locals: argument evaluation order is unspecified in a call.
    const float aspect = aspD(rng);
    const float nearZ = nearD(rng);
    const float farZ = farD(rng);
    const Frustum f = nosp::render::MakeFrustumFromCamera(cam, aspect, nearZ, farZ);
    degenerate = nosp::render::IsDegenerateFrustum(f);
    return f;
}

// ---- invariant checker (G1-G4 as seen from outside the builder) -------------

/// Returns the number of violated invariants (0 = valid). Prints the first few.
int CheckTree(const OrientedBSPBuilder& builder, std::span<const BoundingBox> boxes, const char* tag) {
    int bad = 0;
    const auto fail = [&bad, tag](const char* what) {
        if (bad < 5) std::fprintf(stderr, "  [%s] violation: %s\n", tag, what);
        ++bad;
    };

    const std::span<const OrientedBSPNode> nodes = builder.Nodes();
    const std::span<const std::uint32_t> prims = builder.PrimIndices();
    const OrientedBuildReport& rep = builder.Report();
    const OrientedBuildLimits& lim = builder.Limits();
    const std::size_t n = boxes.size();

    if (n == 0) {
        if (!nodes.empty() || !prims.empty()) fail("tree not empty for empty input");
        return bad;
    }
    if (nodes.empty()) {
        fail("no nodes for non-empty input");
        return bad;
    }
    if (nodes.size() > OrientedNodePoolCapacity(n, lim.maxDepth)) fail("node count exceeds pool bound");
    if (nodes.size() != rep.nodeCount) fail("report nodeCount mismatch");
    if (!rep.valid) fail("report.valid is false");
    if (prims.size() != n) fail("PrimIndices size differs from primitive count");

    // G4/G3: every primitive exactly once in PrimIndices.
    std::vector<std::uint8_t> seen(n, 0);
    for (const std::uint32_t id : prims) {
        if (id >= n) {
            fail("primitive index out of range");
            continue;
        }
        if (seen[id] != 0) fail("primitive listed twice");
        seen[id] = 1;
    }

    struct Item {
        std::uint32_t node;
        std::uint32_t depth;
    };
    std::vector<Item> work;
    work.push_back(Item{ 0, 1 });
    std::vector<std::uint8_t> visited(nodes.size(), 0);
    std::vector<std::pair<std::size_t, std::size_t>> leafRanges;
    std::size_t leafPrimTotal = 0;
    std::size_t visitedCount = 0;

    while (!work.empty()) {
        const Item item = work.back();
        work.pop_back();
        if (item.node >= nodes.size()) {
            fail("child id outside pool");
            continue;
        }
        if (visited[item.node] != 0) {
            fail("node reached twice (not a tree)");
            continue;
        }
        visited[item.node] = 1;
        ++visitedCount;
        if (item.depth > lim.maxDepth) fail("depth exceeds maxDepth");

        const OrientedBSPNode& node = nodes[item.node];
        if (node.count == 0) {
            // Internal node: finite unit plane (G1), two children, boxes nest (G4).
            if (node.reason != OrientedLeafReason::None) fail("internal node carries a leaf reason");
            const OrientedPlane& pl = node.plane;
            if (!(std::isfinite(pl.normal.x) && std::isfinite(pl.normal.y) &&
                  std::isfinite(pl.normal.z) && std::isfinite(pl.offset))) {
                fail("non-finite split plane");
            } else {
                const float len = std::sqrt(pl.normal.x * pl.normal.x + pl.normal.y * pl.normal.y +
                                            pl.normal.z * pl.normal.z);
                if (std::fabs(len - 1.0f) > 1e-4f) fail("split normal not unit length");
            }
            if (node.axis > 2) fail("axis out of range");
            const std::uint64_t left = node.childOrFirst;
            if (left + 1 >= nodes.size()) {
                fail("children outside pool");
                continue;
            }
            for (std::uint64_t c = left; c <= left + 1; ++c) {
                if (!BoxContains(node.box, nodes[static_cast<std::size_t>(c)].box)) {
                    fail("child box escapes parent box");
                }
            }
            work.push_back(Item{ static_cast<std::uint32_t>(left), item.depth + 1 });
            work.push_back(Item{ static_cast<std::uint32_t>(left + 1), item.depth + 1 });
        } else {
            // Leaf: non-empty (G2), box holds its primitives (G4), size rule (G2/G3).
            if (node.reason == OrientedLeafReason::None) fail("leaf without a reason");
            if (node.count > lim.bucketSize) {
                const bool forced = node.reason == OrientedLeafReason::DepthCap ||
                                    node.reason == OrientedLeafReason::Stop ||
                                    node.reason == OrientedLeafReason::PoolFull;
                if (!forced) fail("leaf over bucketSize without a forced reason");
            }
            if (node.reason == OrientedLeafReason::DepthCap && item.depth != lim.maxDepth) {
                fail("depth-cap leaf not at maxDepth");
            }
            const std::size_t begin = node.childOrFirst;
            const std::size_t end = begin + node.count;
            if (end > n) {
                fail("leaf range outside PrimIndices");
                continue;
            }
            for (std::size_t k = begin; k < end; ++k) {
                if (!BoxContains(node.box, boxes[prims[k]])) fail("primitive box escapes leaf box");
            }
            leafRanges.emplace_back(begin, end);
            leafPrimTotal += node.count;
        }
    }

    if (visitedCount != nodes.size()) fail("unreachable nodes in pool");
    if (leafPrimTotal != n) fail("leaves do not hold every primitive exactly once");

    // Leaf ranges must tile PrimIndices with no gap and no overlap.
    std::sort(leafRanges.begin(), leafRanges.end());
    std::size_t cursor = 0;
    for (const auto& r : leafRanges) {
        if (r.first != cursor) {
            fail("leaf ranges overlap or leave a gap");
            break;
        }
        cursor = r.second;
    }
    if (cursor != n) fail("leaf ranges do not cover PrimIndices");
    if (rep.leafCount != leafRanges.size()) fail("report leafCount mismatch");
    if (rep.maxDepthReached > lim.maxDepth) fail("report maxDepthReached above maxDepth");

    // G2, per node: every split leaves each child at least max(1, floor(ratio * count))
    // primitives. Child ids are always above their parent's, so one reverse pass gets
    // each subtree's primitive count before its parent needs it.
    if (visitedCount == nodes.size()) {
        std::vector<std::size_t> below(nodes.size(), 0);
        for (std::size_t id = nodes.size(); id-- > 0;) {
            const OrientedBSPNode& node = nodes[id];
            if (node.count != 0) {
                below[id] = node.count;
                continue;
            }
            const std::size_t left = below[node.childOrFirst];
            const std::size_t right = below[node.childOrFirst + 1];
            below[id] = left + right;
            const double scaled = std::floor(static_cast<double>(lim.minChildRatio) * static_cast<double>(below[id]));
            const std::size_t minChild = std::max<std::size_t>(1, static_cast<std::size_t>(scaled));
            if (left < minChild || right < minChild) fail("a child is below the minimum child ratio");
        }
    }
    return bad;
}

/// Sets of primitive ids per leaf, sorted, so two trees compare by membership alone.
template <typename Tree>
std::vector<std::vector<std::uint32_t>> LeafMembership(const Tree& tree) {
    std::vector<std::vector<std::uint32_t>> leaves;
    for (const auto& node : tree.Nodes()) {
        if (node.count == 0) continue;
        const auto first = tree.PrimIndices().begin() + static_cast<std::ptrdiff_t>(node.childOrFirst);
        std::vector<std::uint32_t> ids(first, first + static_cast<std::ptrdiff_t>(node.count));
        std::sort(ids.begin(), ids.end());
        leaves.push_back(std::move(ids));
    }
    std::sort(leaves.begin(), leaves.end());
    return leaves;
}

/// The frame PCAOrientedIndex::RebuildTree computes for a node: the leading eigenvector
/// of its centroids' covariance, or the largest-extent axis when the eigen-gap is
/// ambiguous. Offset 0 sits below every centroid, so the plane is refused and the
/// builder takes the median along that normal: PCAOrientedIndex's own split.
class PcaFrameProposer final : public OrientedSplitProposer {
public:
    explicit PcaFrameProposer(std::span<const BoundingBox> boxes) : boxes_(boxes) {}

    OrientedSplitParams Propose(std::uint32_t, std::span<const std::uint32_t> primIds,
                                const BoundingBox&) noexcept override {
        double sum[3] = { 0.0, 0.0, 0.0 };
        float extMin[3] = { kFltMax, kFltMax, kFltMax };
        float extMax[3] = { -kFltMax, -kFltMax, -kFltMax };
        for (const std::uint32_t id : primIds) {
            const Vector3 c = nosp::math::Centroid(boxes_[id]);
            const float cx[3] = { c.x, c.y, c.z };
            for (int k = 0; k < 3; ++k) {
                sum[k] += static_cast<double>(cx[k]);
                extMin[k] = std::min(extMin[k], cx[k]);
                extMax[k] = std::max(extMax[k], cx[k]);
            }
        }
        const double inv = 1.0 / static_cast<double>(primIds.size());
        double s00 = 0.0, s01 = 0.0, s02 = 0.0, s11 = 0.0, s12 = 0.0, s22 = 0.0;
        for (const std::uint32_t id : primIds) {
            const Vector3 c = nosp::math::Centroid(boxes_[id]);
            const double d0 = static_cast<double>(c.x) - sum[0] * inv;
            const double d1 = static_cast<double>(c.y) - sum[1] * inv;
            const double d2 = static_cast<double>(c.z) - sum[2] * inv;
            s00 += d0 * d0; s01 += d0 * d1; s02 += d0 * d2;
            s11 += d1 * d1; s12 += d1 * d2; s22 += d2 * d2;
        }
        double cov[3][3] = { { s00 * inv, s01 * inv, s02 * inv },
                             { s01 * inv, s11 * inv, s12 * inv },
                             { s02 * inv, s12 * inv, s22 * inv } };
        double eval[3];
        double evec[3][3];
        nosp::spatial::detail::SymmetricEigen3(cov, eval, evec);

        OrientedSplitParams proposal;
        if (eval[0] - eval[1] <= 1e-3 * std::abs(eval[0])) {
            const float ext[3] = { extMax[0] - extMin[0], extMax[1] - extMin[1], extMax[2] - extMin[2] };
            int axis = 0;
            if (ext[1] > ext[axis]) axis = 1;
            if (ext[2] > ext[axis]) axis = 2;
            proposal.normal = { axis == 0 ? 1.0f : 0.0f, axis == 1 ? 1.0f : 0.0f, axis == 2 ? 1.0f : 0.0f };
        } else {
            proposal.normal = { static_cast<float>(evec[0][0]), static_cast<float>(evec[1][0]),
                                static_cast<float>(evec[2][0]) };
        }
        proposal.offset = 0.0f;
        proposal.splitProbability = 1.0f;
        return proposal;
    }

private:
    std::span<const BoundingBox> boxes_;
};

/// Oracle parity through the SpatialIndex contract (QuerySorted on both sides).
int CheckParity(SpatialIndex& index, std::span<const BoundingBox> boxes, std::mt19937& rng,
                int frusta, std::size_t& visibleTotal, const char* tag) {
    BruteForceIndex oracle;
    oracle.Build(boxes);
    int bad = 0;
    for (int f = 0; f < frusta; ++f) {
        bool degenerate = false;
        const Frustum fr = RandomFrustum(rng, degenerate);
        if (degenerate) continue;
        std::vector<std::size_t> got;
        std::vector<std::size_t> want;
        index.QuerySorted(fr, got);
        oracle.QuerySorted(fr, want);
        visibleTotal += want.size();
        if (got != want) {
            if (bad < 3) {
                std::fprintf(stderr, "  [%s] parity mismatch: got %zu ids, oracle %zu\n", tag,
                             got.size(), want.size());
            }
            ++bad;
        }
    }
    return bad;
}

// ---- tests ------------------------------------------------------------------

void TestSanitizer() {
    const BoundingBox node = BoxAt(1.0f, 1.0f, 1.0f, 1.0f); // [0,2]^3
    const Vector3 fallbackZ{ 0.0f, 0.0f, 1.0f };

    // G1a: unusable normals fall back to the supplied axis.
    SanitizedSplit s = SanitizeSplitParams(Params({ 0.0f, 0.0f, 0.0f }, 0.5f, 1.0f), node, fallbackZ);
    CHECK(s.normalFellBack);
    CHECK(SameVec(s.normal, fallbackZ));

    s = SanitizeSplitParams(Params({ kNaN, 1.0f, 0.0f }, 0.5f, 1.0f), node, fallbackZ);
    CHECK(s.normalFellBack);
    s = SanitizeSplitParams(Params({ kInf, 0.0f, 0.0f }, 0.5f, 1.0f), node, fallbackZ);
    CHECK(s.normalFellBack);
    s = SanitizeSplitParams(Params({ 1e-9f, 0.0f, 0.0f }, 0.5f, 1.0f), node, fallbackZ);
    CHECK(s.normalFellBack);

    // Huge but finite normals are accepted (scaled before squaring).
    s = SanitizeSplitParams(Params({ 1e30f, 0.0f, 0.0f }, 0.5f, 1.0f), node, fallbackZ);
    CHECK(!s.normalFellBack);
    CHECK(NearF(s.normal.x, 1.0f, 1e-6f) && NearF(s.normal.y, 0.0f, 1e-6f));

    // Canonical sign: n and -n are the same plane.
    s = SanitizeSplitParams(Params({ 0.0f, 0.0f, -2.0f }, 0.5f, 1.0f), node, fallbackZ);
    CHECK(!s.normalFellBack);
    CHECK(SameVec(s.normal, Vector3{ 0.0f, 0.0f, 1.0f }));
    s = SanitizeSplitParams(Params({ -3.0f, 4.0f, 0.0f }, 0.5f, 1.0f), node, fallbackZ);
    CHECK(NearF(s.normal.x, 0.6f, 1e-6f) && NearF(s.normal.y, -0.8f, 1e-6f));
    CHECK(s.normal.x > 0.0f);
    const float len = std::sqrt(s.normal.x * s.normal.x + s.normal.y * s.normal.y + s.normal.z * s.normal.z);
    CHECK(NearF(len, 1.0f, 1e-6f));

    // G1b: offset is a fraction of the projected extent; out of range is clamped.
    s = SanitizeSplitParams(Params({ 0.0f, 0.0f, 1.0f }, 0.25f, 1.0f), node, fallbackZ);
    CHECK(!s.offsetFellBack && !s.offsetClamped);
    CHECK(NearF(s.planeOffset, 0.5f, 1e-6f));
    s = SanitizeSplitParams(Params({ 0.0f, 0.0f, 1.0f }, kNaN, 1.0f), node, fallbackZ);
    CHECK(s.offsetFellBack);
    CHECK(NearF(s.planeOffset, 1.0f, 1e-6f)); // midpoint of [0, 2]
    s = SanitizeSplitParams(Params({ 0.0f, 0.0f, 1.0f }, kInf, 1.0f), node, fallbackZ);
    CHECK(s.offsetFellBack);
    s = SanitizeSplitParams(Params({ 0.0f, 0.0f, 1.0f }, 5.0f, 1.0f), node, fallbackZ);
    CHECK(s.offsetClamped);
    CHECK(NearF(s.planeOffset, 2.0f, 1e-6f));
    s = SanitizeSplitParams(Params({ 0.0f, 0.0f, 1.0f }, -1.0f, 1.0f), node, fallbackZ);
    CHECK(s.offsetClamped);
    CHECK(NearF(s.planeOffset, 0.0f, 1e-6f));

    // Diagonal normal: extent of [0,2]^3 along (1,1,1)/sqrt(3) is [0, 2*sqrt(3)].
    s = SanitizeSplitParams(Params({ 1.0f, 1.0f, 1.0f }, 0.5f, 1.0f), node, fallbackZ);
    CHECK(NearF(s.planeOffset, std::sqrt(3.0f), 1e-4f));

    // p_split: NaN -> 0 (stop), range clamp, pass-through inside [0, 1].
    s = SanitizeSplitParams(Params({ 0.0f, 0.0f, 1.0f }, 0.5f, kNaN), node, fallbackZ);
    CHECK(s.splitProbability == 0.0f && s.probabilityClamped);
    s = SanitizeSplitParams(Params({ 0.0f, 0.0f, 1.0f }, 0.5f, 7.0f), node, fallbackZ);
    CHECK(s.splitProbability == 1.0f && s.probabilityClamped);
    s = SanitizeSplitParams(Params({ 0.0f, 0.0f, 1.0f }, 0.5f, -3.0f), node, fallbackZ);
    CHECK(s.splitProbability == 0.0f && s.probabilityClamped);
    s = SanitizeSplitParams(Params({ 0.0f, 0.0f, 1.0f }, 0.5f, 0.3f), node, fallbackZ);
    CHECK(NearF(s.splitProbability, 0.3f, 1e-7f) && !s.probabilityClamped);
}

void TestLimitsAndPool() {
    OrientedBuildLimits raw;
    raw.bucketSize = 0;
    raw.maxDepth = 0;
    raw.stopThreshold = kNaN;
    raw.minChildRatio = kNaN;
    OrientedBSPBuilder low(raw);
    CHECK(low.Limits().bucketSize == 1);
    CHECK(low.Limits().maxDepth == 1);
    CHECK(low.Limits().stopThreshold == 0.5f);
    CHECK(low.Limits().minChildRatio == 0.0f);

    raw.maxDepth = 1000;
    raw.minChildRatio = 0.9f;
    raw.stopThreshold = kInf;
    OrientedBSPBuilder high(raw);
    CHECK(high.Limits().maxDepth == 64);
    CHECK(high.Limits().minChildRatio == 0.5f);
    CHECK(high.Limits().stopThreshold == 0.5f);

    CHECK(OrientedNodePoolCapacity(0, 12) == 0);
    CHECK(OrientedNodePoolCapacity(1, 12) == 1);
    CHECK(OrientedNodePoolCapacity(10, 12) == 19);   // min(4095, 2*10-1)
    CHECK(OrientedNodePoolCapacity(1000, 3) == 7);   // min(7, 1999)
}

void TestForcedFallbacks() {
    // 40 boxes spread along x. A plane at the lower extreme leaves the left child empty.
    std::vector<BoundingBox> boxes;
    for (int i = 0; i < 40; ++i) {
        boxes.push_back(BoxAt(0.25f * static_cast<float>(i), 0.0f, 0.0f, 0.1f));
    }

    OrientedBSPBuilder builder;
    const std::vector<OrientedSplitParams> lowPlane{ Params({ 1.0f, 0.0f, 0.0f }, 0.0f, 1.0f) };
    const OrientedBuildReport rep = builder.Build(boxes, lowPlane, OrientedBuildMode::Obvh);
    CHECK(rep.valid);
    CHECK(rep.emptyChildRecoveries >= 1);   // G2: the predicted plane would have emptied a child
    CHECK(rep.medianFallbacks >= 1);
    CHECK(rep.predictedSplits == 0);
    CHECK(CheckTree(builder, boxes, "forced-low") == 0);
    // The root plane is the median (about x = 5), not the rejected extreme.
    CHECK(builder.Nodes()[0].plane.offset > 4.0f);

    // A plane through the middle of the extent is accepted and kept.
    const std::vector<OrientedSplitParams> midPlane{ Params({ 1.0f, 0.0f, 0.0f }, 0.5f, 1.0f) };
    const OrientedBuildReport rep2 = builder.Build(boxes, midPlane, OrientedBuildMode::Obvh);
    CHECK(rep2.valid);
    CHECK(rep2.predictedSplits >= 1);
    CHECK(rep2.medianFallbacks == 0);
    CHECK(NearF(builder.Nodes()[0].plane.offset, 4.875f, 1e-3f));
    CHECK(CheckTree(builder, boxes, "forced-mid") == 0);
}

void TestStopAndDepthCapAndModes() {
    std::vector<BoundingBox> boxes;
    for (int i = 0; i < 40; ++i) {
        boxes.push_back(BoxAt(0.25f * static_cast<float>(i), 0.0f, 0.0f, 0.1f));
    }

    // p_split below the stop threshold at the root: one Stop leaf holds everything.
    OrientedBSPBuilder stopper;
    const std::vector<OrientedSplitParams> stopParams{ Params({ 0.0f, 0.0f, 1.0f }, 0.5f, 0.1f) };
    const OrientedBuildReport stopRep = stopper.Build(boxes, stopParams, OrientedBuildMode::Obvh);
    CHECK(stopRep.valid);
    CHECK(stopper.Nodes().size() == 1);
    CHECK(stopper.Nodes()[0].reason == OrientedLeafReason::Stop);
    CHECK(stopper.Nodes()[0].count == 40);
    CHECK(stopRep.stopLeaves == 1);
    CHECK(CheckTree(stopper, boxes, "stop") == 0);

    // Depth cap 1: the root itself is a DepthCap leaf that exceeds bucketSize.
    OrientedBuildLimits shallow;
    shallow.maxDepth = 1;
    OrientedBSPBuilder capped(shallow);
    capped.Build(std::span<const BoundingBox>(boxes)); // SpatialIndex override returns void
    const OrientedBuildReport capRep = capped.Report();
    CHECK(capRep.valid);
    CHECK(capped.Nodes().size() == 1);
    CHECK(capped.Nodes()[0].reason == OrientedLeafReason::DepthCap);
    CHECK(capRep.depthCapLeaves == 1);
    CHECK(CheckTree(capped, boxes, "depth-cap") == 0);

    // Bsp mode is reserved: rejected, no tree, no silent OBVH fallback.
    OrientedBSPBuilder bsp;
    const OrientedBuildReport bspRep = bsp.Build(boxes, {}, OrientedBuildMode::Bsp);
    CHECK(!bspRep.valid);
    CHECK(bsp.Nodes().empty());

    // Empty input: no nodes, zero memory, empty query.
    OrientedBSPBuilder empty;
    empty.Build(std::span<const BoundingBox>{});
    CHECK(empty.Nodes().empty());
    CHECK(empty.PrimIndices().empty());
    CHECK(empty.MemoryUsage() == 0);
    std::vector<std::size_t> out;
    empty.Query(Frustum{}, out);
    CHECK(out.empty());

    // One primitive: a single Bucket leaf.
    const std::vector<BoundingBox> one{ BoxAt(0.0f, 0.0f, 0.0f, 1.0f) };
    OrientedBSPBuilder single;
    single.Build(one, {}, OrientedBuildMode::Obvh);
    CHECK(single.Nodes().size() == 1);
    CHECK(single.Nodes()[0].reason == OrientedLeafReason::Bucket);
    CHECK(single.Nodes()[0].count == 1);
    CHECK(CheckTree(single, one, "single") == 0);
}

void TestDegenerateAndDefaultPath() {
    std::mt19937 rng(4242);

    // All centres identical: every predicted plane leaves a child empty, so the
    // median fallback must take over at every node and the tree stays valid.
    const std::vector<BoundingBox> same = MakeScene(rng, 64, kIdenticalCentres);
    OrientedBSPBuilder identical;
    const std::vector<OrientedSplitParams> sameParams = RandomParamsVector(rng, 128);
    const OrientedBuildReport sameRep = identical.Build(same, sameParams, OrientedBuildMode::Obvh);
    CHECK(sameRep.valid);
    CHECK(sameRep.medianFallbacks > 0);
    CHECK(CheckTree(identical, same, "identical") == 0);

    // No proposals: median along the dominant extent axis everywhere, no fallbacks needed.
    const std::vector<BoundingBox> scene = MakeScene(rng, 200, kUniform);
    OrientedBSPBuilder plain;
    const OrientedBuildReport plainRep = plain.Build(scene, {}, OrientedBuildMode::Obvh);
    CHECK(plainRep.valid);
    CHECK(plainRep.predictedSplits == 0);
    CHECK(plainRep.medianFallbacks == 0);
    CHECK(plainRep.defaultSplits > 0);
    CHECK(CheckTree(plain, scene, "default") == 0);
}

void TestUpdateRebuilds() {
    std::mt19937 rng(777);
    std::vector<BoundingBox> boxes = MakeScene(rng, 120, kUniform);
    OrientedBSPBuilder builder;
    builder.Build(boxes);
    CHECK(CheckTree(builder, boxes, "update-before") == 0);

    const BoundingBox moved = BoxAt(50.0f, 50.0f, 50.0f, 0.5f);
    builder.Update(3, moved);
    boxes[3] = moved;
    CHECK(CheckTree(builder, boxes, "update-after") == 0);

    builder.Update(100000, moved); // out-of-range id is ignored, never an insert
    CHECK(CheckTree(builder, boxes, "update-ignored") == 0);

    std::size_t visible = 0;
    CHECK(CheckParity(builder, boxes, rng, 32, visible, "update-parity") == 0);
}

void TestFuzzInvariants() {
    int violatingCases = 0;
    std::size_t totalNormalFallbacks = 0;
    std::size_t totalMedianFallbacks = 0;
    std::size_t totalStopLeaves = 0;
    std::size_t totalPredicted = 0;
    std::size_t totalParityFrusta = 0;
    std::size_t visibleTotal = 0;
    int parityFailures = 0;

    for (int c = 0; c < g_fuzzCases; ++c) {
        std::mt19937 caseRng(kSeedBase + static_cast<std::uint32_t>(c));
        std::uniform_int_distribution<int> sizeDist(0, 300);
        std::uniform_int_distribution<int> kindDist(0, kSceneKinds - 1);

        const std::size_t n = static_cast<std::size_t>(sizeDist(caseRng));
        const int kind = kindDist(caseRng);
        const std::vector<BoundingBox> boxes = MakeScene(caseRng, n, kind);
        const OrientedBuildLimits limits = RandomLimits(caseRng);

        // One case in four has no proposals at all; the rest carry 0..2N+3 random ones.
        const std::size_t paramCount =
            (caseRng() % 4u == 0u) ? 0u : static_cast<std::size_t>(caseRng() % (2u * n + 4u));
        const std::vector<OrientedSplitParams> params = RandomParamsVector(caseRng, paramCount);

        char tag[48];
        std::snprintf(tag, sizeof tag, "fuzz %d", c);

        OrientedBSPBuilder builder(limits);
        const OrientedBuildReport rep = builder.Build(boxes, params, OrientedBuildMode::Obvh);
        totalNormalFallbacks += rep.normalFallbacks;
        totalMedianFallbacks += rep.medianFallbacks;
        totalStopLeaves += rep.stopLeaves;
        totalPredicted += rep.predictedSplits;

        int bad = CheckTree(builder, boxes, tag);

        // Determinism inside the fuzz loop: an identical input yields identical bytes.
        OrientedBSPBuilder twin(limits);
        twin.Build(boxes, params, OrientedBuildMode::Obvh);
        if (!SameTree(builder, twin)) {
            std::fprintf(stderr, "  [%s] rebuild is not bit-identical\n", tag);
            ++bad;
        }

        // Oracle parity on every 8th case (it is O(frusta * N), so sampled).
        if (c % 8 == 0) {
            SpatialIndex& index = builder;
            std::mt19937 frustumRng(kSeedBase ^ static_cast<std::uint32_t>(c));
            const int mismatch = CheckParity(index, boxes, frustumRng, 8, visibleTotal, tag);
            if (mismatch != 0) ++parityFailures;
            totalParityFrusta += 8;
            bad += mismatch;
        }

        if (bad != 0) ++violatingCases;
    }

    std::printf("  fuzz: %d cases, %d with violations; parity frusta %zu, visible ids %zu\n",
                g_fuzzCases, violatingCases, totalParityFrusta, visibleTotal);
    std::printf("  fuzz paths exercised: normal fallbacks %zu, median fallbacks %zu, stop leaves %zu, predicted splits %zu\n",
                totalNormalFallbacks, totalMedianFallbacks, totalStopLeaves, totalPredicted);
    CHECK(violatingCases == 0);
    CHECK(parityFailures == 0);
    // The fuzz must actually reach the recovery paths, or it proves nothing about them.
    CHECK(totalNormalFallbacks > 0);
    CHECK(totalMedianFallbacks > 0);
    CHECK(totalStopLeaves > 0);
    CHECK(totalPredicted > 0);
}

void TestDeterminism() {
    std::mt19937 rng(9001);
    std::uniform_int_distribution<int> sizeDist(0, 300);
    std::uniform_int_distribution<int> kindDist(0, kSceneKinds - 1);
    int mismatches = 0;

    for (int c = 0; c < 200; ++c) {
        const std::size_t n = static_cast<std::size_t>(sizeDist(rng));
        const std::vector<BoundingBox> boxes = MakeScene(rng, n, kindDist(rng));
        const std::vector<OrientedSplitParams> params = RandomParamsVector(rng, 2 * n + 2);
        const OrientedBuildLimits limits = RandomLimits(rng);

        // A: reserved up front. B: fresh builder. C: previously used on another scene.
        OrientedBSPBuilder a(limits);
        a.Reserve(n);
        a.Build(boxes, params, OrientedBuildMode::Obvh);

        OrientedBSPBuilder b(limits);
        b.Build(boxes, params, OrientedBuildMode::Obvh);

        const std::vector<BoundingBox> other = MakeScene(rng, n + 7, kUniform);
        const std::vector<OrientedSplitParams> otherParams = RandomParamsVector(rng, 5);
        OrientedBSPBuilder used(limits);
        used.Build(other, otherParams, OrientedBuildMode::Obvh);
        used.Build(boxes, params, OrientedBuildMode::Obvh);

        if (!SameTree(a, b) || !SameTree(a, used)) ++mismatches;
    }
    CHECK(mismatches == 0);
}

/// Plan item 10: PCA-frame proposals at the median reproduce PCAOrientedIndex's leaves,
/// and both match the oracle.
///
/// Where this holds exactly: every node count even (256 objects, bucket 8), or a scene
/// whose frames are all the positive axis. The builder canonicalizes the normal's sign
/// (n and -n are one plane) and PCAOrientedIndex keeps the eigenvector's sign, so at an
/// odd count with a flipped frame the extra median object lands on the other side. The
/// tree is valid and parity with the oracle still holds; only the leaf split differs.
void TestPcaLeafMembershipParity() {
    nosp::spatial::PartitionConfig cfg;
    cfg.bucketSize = 8;
    cfg.maxDepth = 12;
    OrientedBuildLimits limits;
    limits.bucketSize = cfg.bucketSize;
    limits.maxDepth = cfg.maxDepth;

    std::mt19937 rng(6060);
    std::size_t visibleTotal = 0;
    const auto check = [&](std::size_t n, int kind, const char* tag) {
        const std::vector<BoundingBox> boxes = MakeScene(rng, n, kind);
        nosp::spatial::PCAOrientedIndex pca(cfg);
        pca.Build(boxes);

        PcaFrameProposer proposer(boxes);
        OrientedBSPBuilder builder(limits);
        const OrientedBuildReport rep = builder.Build(boxes, proposer, OrientedBuildMode::Obvh);
        CHECK(CheckTree(builder, boxes, tag) == 0);
        CHECK(rep.predictedSplits == 0);  // every split is the median, as in PCAOrientedIndex
        CHECK(rep.medianFallbacks == rep.leafCount - 1);
        CHECK(LeafMembership(builder) == LeafMembership(pca));

        SpatialIndex& index = builder;
        CHECK(CheckParity(index, boxes, rng, 32, visibleTotal, tag) == 0);
        SpatialIndex& pcaIndex = pca;
        CHECK(CheckParity(pcaIndex, boxes, rng, 32, visibleTotal, tag) == 0);
    };
    check(256, kUniform, "pca-parity-uniform");
    check(256, kDiagonal, "pca-parity-diagonal");
    check(256, kClustered, "pca-parity-clustered");
    check(256, kFlat, "pca-parity-flat");
    check(300, kIdenticalCentres, "pca-parity-identical"); // odd counts: every frame is +x
    CHECK(visibleTotal > 0);
}

void QueryAll(const SpatialIndex& index, const std::vector<Frustum>& frusta,
              std::vector<std::size_t>& out) {
    for (const Frustum& f : frusta) {
        index.Query(f, out);
    }
}

void TestOracleParity() {
    std::mt19937 rng(31337);
    std::size_t visibleTotal = 0;
    std::size_t casesChecked = 0;
    int mismatches = 0;

    for (int kind = 0; kind < kSceneKinds; ++kind) {
        for (int variant = 0; variant < 2; ++variant) {
            const std::vector<BoundingBox> boxes = MakeScene(rng, 300, kind);
            OrientedBSPBuilder builder;
            SpatialIndex& index = builder;
            if (variant == 0) {
                // Default proposals through the SpatialIndex contract.
                index.Build(boxes);
            } else {
                // Predicted proposals (full random mix of valid and invalid).
                const std::vector<OrientedSplitParams> params = RandomParamsVector(rng, 600);
                builder.Build(boxes, params, OrientedBuildMode::Obvh);
            }
            CHECK(CheckTree(builder, boxes, "parity-scene") == 0);
            const int bad = CheckParity(index, boxes, rng, kParityFrusta, visibleTotal, "parity");
            mismatches += bad;
            ++casesChecked;
        }
    }
    CHECK(casesChecked == static_cast<std::size_t>(2 * kSceneKinds));
    CHECK(mismatches == 0);
    CHECK(visibleTotal > 0);
}

void TestZeroAllocation() {
    std::mt19937 rng(555);
    const std::vector<BoundingBox> boxes = MakeScene(rng, 1500, kUniform);
    const std::vector<OrientedSplitParams> params = RandomParamsVector(rng, 3000);

    // All frusta and buffers are created outside the measured block.
    std::vector<Frustum> frusta;
    frusta.reserve(64);
    for (int i = 0; i < 64; ++i) {
        bool degenerate = false;
        frusta.push_back(RandomFrustum(rng, degenerate));
    }

    OrientedBSPBuilder builder;
    builder.Reserve(boxes.size());
    NOSP_EXPECT_NO_ALLOC(builder.Build(boxes, params, OrientedBuildMode::Obvh));

    std::vector<std::size_t> out;
    out.reserve(boxes.size());
    QueryAll(builder, frusta, out); // warm-up
    NOSP_EXPECT_NO_ALLOC(QueryAll(builder, frusta, out));

    // Default-proposal path behaves the same way.
    OrientedBSPBuilder plain;
    plain.Reserve(boxes.size());
    SpatialIndex& index = plain;
    NOSP_EXPECT_NO_ALLOC(index.Build(boxes));
    QueryAll(plain, frusta, out);
    NOSP_EXPECT_NO_ALLOC(QueryAll(plain, frusta, out));
    CHECK(out.capacity() >= boxes.size());
}

} // namespace

int main(int argc, char** argv) {
    for (int i = 1; i + 1 < argc; ++i) {
        if (std::strcmp(argv[i], "--fuzz-cases") == 0) g_fuzzCases = std::atoi(argv[i + 1]);
    }
    if (g_fuzzCases <= 0) {
        std::fprintf(stderr, "--fuzz-cases must be a positive integer\n");
        return 2;
    }
    std::printf("Running oriented-bsp-builder tests...\n");
    std::fflush(nullptr); // warm stdio before any allocation-counting test

    TestSanitizer();          // T1
    TestLimitsAndPool();      // T2
    TestForcedFallbacks();    // T3
    TestStopAndDepthCapAndModes(); // T4
    TestDegenerateAndDefaultPath(); // T5
    TestUpdateRebuilds();     // T6
    TestFuzzInvariants();     // T7
    TestDeterminism();        // T8
    TestOracleParity();       // T9
    TestZeroAllocation();     // T10
    TestPcaLeafMembershipParity(); // T11

    const int harnessFailures = nosp::test::GetFailureCount();
    const int failures = g_failures + harnessFailures;
    std::printf("%d checks, %d failures (harness allocation violations: %d)\n", g_checks, failures,
                harnessFailures);
    return failures == 0 ? 0 : 1;
}
