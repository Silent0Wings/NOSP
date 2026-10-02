// Tests for the rotated-frame wrapper — todo `oriented-coordinate-transform`
// (sub-tasks: frame-construction, geometry-transform, frustum-transform,
// wrapper-adapter, parity-tests).
//
// House CHECK harness (pattern: tests/spatial/test_baseline_static_partitioner.cpp
// — own main(), g_checks/g_failures, process-wide operator new counter,
// fixed-seed mt19937, frusta synthesized locally and handed BYTE-EQUAL to
// every index under test). No GoogleTest, no raylib/raymath FUNCTION calls —
// POD types (Vector3 / BoundingBox) only.
//
// Backends under test:
//   * BruteForceIndex (src/spatial/BruteForceIndex.cpp) — the real
//     world-space oracle AND one wrapped inner (identity-frame equivalence);
//   * MedianSplitIndex — a test-local median-split tree defined in this file.
//     The repo's hierarchical adapters (BVHIndex / OctreeIndex /
//     UniformGridIndex) are still stub placeholders, so the wrapper's
//     pruning + conservative-recheck payoff is proven against this tree.

#include "nosp/spatial/OrientedTreeWrapper.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <new>
#include <random>
#include <span>
#include <string>
#include <vector>

using nosp::spatial::BruteForceIndex;
using nosp::spatial::Frustum;
using nosp::spatial::FrustumPlane;
using nosp::spatial::OrientedIndex;
using nosp::spatial::PartitionConfig;
using nosp::spatial::SpatialIndex;
using nosp::spatial::WrapperStats;
namespace detail = nosp::spatial::detail;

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

// ---- process-wide heap allocation counter (profiler/baseline-suite copy) -----
// Constant-initialized (valid before any dynamic init).
static std::size_t g_allocCount = 0;

} // namespace

void* operator new(std::size_t n) {
    ++g_allocCount;
    if (void* p = std::malloc(n ? n : 1)) return p;
    throw std::bad_alloc();
}
void* operator new[](std::size_t n) {
    ++g_allocCount;
    if (void* p = std::malloc(n ? n : 1)) return p;
    throw std::bad_alloc();
}
void operator delete(void* p) noexcept { std::free(p); }
void operator delete(void* p, std::size_t) noexcept { std::free(p); }
void operator delete[](void* p) noexcept { std::free(p); }
void operator delete[](void* p, std::size_t) noexcept { std::free(p); }

// ---------------------------------------------------------------------------
// Test-local hierarchical SpatialIndex: a median-split AABB tree over the
// boxes it is built over. It exists to prove OrientedIndex actually
//   (a) drives a hierarchical inner structure,
//   (b) prunes via the transformed frustum, and
//   (c) discards conservative-AABB false positives via the world-space
//       exact recheck —
// because the repo's own hierarchical adapters are unimplemented stubs, so it
// lives here and nowhere else. Deliberately dumb and obviously correct:
//   * Build permutes order_ by recursive median splits until a node holds
//     <= kLeafSize boxes; every node stores the union of its boxes' bounds,
//   * Query is an explicit-stack (fixed array — heap-free) walk: skip a node
//     iff its bounds miss the frustum (conservative: the bounds CONTAIN every
//     box below), exact-test boxes at leaves, then sort ascending (suite
//     contract; std::sort is in-place, allocation-free),
//   * Update overwrites the box and RECOMPUTES every node bound from its
//     actual range — stale median ordering only degrades pruning quality,
//     never correctness: bounds stay conservative and the static ranges keep
//     partitioning every id exactly once.
// ---------------------------------------------------------------------------
class MedianSplitIndex final : public SpatialIndex {
public:
    MedianSplitIndex() = default;
    // Config accepted (and inert) so OrientedIndex can forward its cfg to
    // any inner backend uniformly.
    explicit MedianSplitIndex(const PartitionConfig&) {}

    void Build(std::span<const BoundingBox> objects) override {
        if (objects.empty()) {
            // Release buffers so MemoryUsage() honestly reports 0 (the
            // baseline-suite accounting pattern).
            std::vector<BoundingBox>().swap(boxes_);
            std::vector<std::uint32_t>().swap(order_);
            std::vector<Node>().swap(nodes_);
            return;
        }
        boxes_.assign(objects.begin(), objects.end());
        order_.resize(boxes_.size());
        for (std::size_t i = 0; i < order_.size(); ++i) {
            order_[i] = static_cast<std::uint32_t>(i);
        }
        nodes_.clear();
        nodes_.reserve(boxes_.size() * 2);
        nodes_.push_back(Node{});
        Subdivide(0, 0, static_cast<std::uint32_t>(order_.size()), 0);
    }

    void Update(std::size_t id, const BoundingBox& bounds) override {
        if (id >= boxes_.size()) return;
        boxes_[id] = bounds;
        for (Node& node : nodes_) {
            node.bounds = RangeBounds(node.begin, node.end);
        }
    }

    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override {
        visibleOutput.clear(); // suite contract: REPLACE, not append
        if (nodes_.empty()) return;

        // Median splits halve the range each level, so depth <= ceil(log2 N)
        // and the stack (<= depth + 1 entries) cannot overflow kMaxStack for
        // any N below 2^62 — no heap, no dynamic growth.
        std::uint32_t stack[kMaxStack];
        int sp = 0;
        stack[sp++] = 0;
        while (sp > 0) {
            const Node node = nodes_[stack[--sp]];
            if (!frustum.Intersects(node.bounds)) continue;
            if (node.left < 0) {
                for (std::uint32_t i = node.begin; i < node.end; ++i) {
                    const std::size_t id = order_[i];
                    if (frustum.Intersects(boxes_[id])) visibleOutput.push_back(id);
                }
            } else {
                stack[sp++] = static_cast<std::uint32_t>(node.left);
                stack[sp++] = static_cast<std::uint32_t>(node.right);
            }
        }
        std::sort(visibleOutput.begin(), visibleOutput.end());
    }

    [[nodiscard]] std::size_t MemoryUsage() const override {
        return boxes_.capacity() * sizeof(BoundingBox) +
               order_.capacity() * sizeof(std::uint32_t) +
               nodes_.capacity() * sizeof(Node);
    }

    [[nodiscard]] const char* Name() const noexcept override {
        return "MedianSplitIndex (test-local median tree; direct box update, bounds refit)";
    }

private:
    static constexpr std::uint32_t kLeafSize = 4;
    static constexpr int kMaxDepth = 24;
    static constexpr int kMaxStack = 64;

    struct Node {
        BoundingBox bounds{};
        std::uint32_t begin = 0;
        std::uint32_t end = 0;
        std::int32_t left = -1; // -1 => leaf
        std::int32_t right = -1;
    };

    [[nodiscard]] static float AxisCenter(const BoundingBox& b, int axis) noexcept {
        return axis == 0 ? (b.min.x + b.max.x) * 0.5f
             : axis == 1 ? (b.min.y + b.max.y) * 0.5f
                         : (b.min.z + b.max.z) * 0.5f;
    }

    [[nodiscard]] BoundingBox RangeBounds(std::uint32_t begin, std::uint32_t end) const {
        // Ranges are never empty: the root covers all boxes and every split
        // takes mid strictly inside (count >= 2 at a split).
        BoundingBox r = boxes_[order_[begin]];
        for (std::uint32_t i = begin + 1; i < end; ++i) {
            const BoundingBox& b = boxes_[order_[i]];
            r.min.x = std::min(r.min.x, b.min.x);
            r.min.y = std::min(r.min.y, b.min.y);
            r.min.z = std::min(r.min.z, b.min.z);
            r.max.x = std::max(r.max.x, b.max.x);
            r.max.y = std::max(r.max.y, b.max.y);
            r.max.z = std::max(r.max.z, b.max.z);
        }
        return r;
    }

    void Subdivide(std::uint32_t node, std::uint32_t begin, std::uint32_t end, int depth) {
        const std::uint32_t count = end - begin;
        nodes_[node].bounds = RangeBounds(begin, end);
        nodes_[node].begin = begin;
        nodes_[node].end = end;
        if (count <= kLeafSize || depth >= kMaxDepth) return; // leaf

        const BoundingBox& b = nodes_[node].bounds;
        int axis = 0;
        float extent = b.max.x - b.min.x;
        if (b.max.y - b.min.y > extent) { extent = b.max.y - b.min.y; axis = 1; }
        if (b.max.z - b.min.z > extent) { axis = 2; }

        const std::uint32_t mid = begin + count / 2; // count >= 2 => begin < mid < end
        std::nth_element(order_.begin() + begin, order_.begin() + mid, order_.begin() + end,
                         [this, axis](std::uint32_t x, std::uint32_t y) {
                             return AxisCenter(boxes_[x], axis) < AxisCenter(boxes_[y], axis);
                         });

        // Compute child indices BEFORE the push_backs: a reallocation would
        // dangle any Node& held across them.
        const std::uint32_t leftIdx = static_cast<std::uint32_t>(nodes_.size());
        const std::uint32_t rightIdx = leftIdx + 1;
        nodes_[node].left = static_cast<std::int32_t>(leftIdx);
        nodes_[node].right = static_cast<std::int32_t>(rightIdx);
        nodes_.push_back(Node{});
        nodes_.push_back(Node{});

        Subdivide(leftIdx, begin, mid, depth + 1);
        Subdivide(rightIdx, mid, end, depth + 1);
    }

    std::vector<BoundingBox> boxes_;
    std::vector<std::uint32_t> order_;
    std::vector<Node> nodes_;
};

namespace {

// --- test constants ----------------------------------------------------------
constexpr int kFrusta = 128;      // seeded frusta per parity sweep
constexpr int kOrientations = 16; // random orientations per preset (parity-tests)
constexpr int kUpdates = 64;      // seeded updates per update-parity run
constexpr float kPi = 3.14159265358979323846f;

// --- small local math (no raylib/raymath FUNCTION may be called) --------------
float Dot3(const Vector3& a, const Vector3& b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

Vector3 Sub3(const Vector3& a, const Vector3& b) {
    return { a.x - b.x, a.y - b.y, a.z - b.z };
}

Vector3 Cross3(const Vector3& a, const Vector3& b) {
    return { a.y * b.z - a.z * b.y,
             a.z * b.x - a.x * b.z,
             a.x * b.y - a.y * b.x };
}

float Len3(const Vector3& v) {
    return std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
}

Vector3 Norm3(const Vector3& v) {
    const float len = Len3(v);
    return { v.x / len, v.y / len, v.z / len };
}

bool IsFinite3(const Vector3& v) {
    return std::isfinite(v.x) && std::isfinite(v.y) && std::isfinite(v.z);
}

/// Exact component compare — tests must not rely on raylib's operator==.
bool SameVec(const Vector3& a, const Vector3& b) {
    return a.x == b.x && a.y == b.y && a.z == b.z;
}

int Sgn(float v) {
    return v > 0.0f ? 1 : (v < 0.0f ? -1 : 0);
}

bool ContainsNoCi(const char* haystack, const char* needle) {
    auto lower = [](char c) { return (c >= 'A' && c <= 'Z') ? char(c - 'A' + 'a') : c; };
    for (const char* h = haystack; *h; ++h) {
        const char* a = h;
        const char* b = needle;
        while (*a && *b && lower(*a) == lower(*b)) { ++a; ++b; }
        if (!*b) return true;
    }
    return false;
}

std::span<const BoundingBox> SpanOf(const std::vector<BoundingBox>& v) {
    return std::span<const BoundingBox>(v.data(), v.size());
}

// ---------------------------------------------------------------------------
// Frustum-builder helper (copied from the baseline harness's structure — all
// frusta are synthesized locally; plan §5 of the baseline suite records that
// no shared frustum extractor exists). Local camera -> 6 planes via
// Gribb-Hartmann with an identity projection; normals point INWARD, matching
// Frustum::Intersects' p-vertex convention (reject when the p-vertex signed
// distance is < 0).
// ---------------------------------------------------------------------------
Frustum BuildViewFrustum(const Vector3& position, const Vector3& target,
                         const Vector3& up, float fovyDeg, float aspect,
                         float nearZ, float farZ) {
    const Vector3 zAxis = Norm3(Sub3(position, target)); // backward (view -Z)
    const Vector3 xAxis = Norm3(Cross3(up, zAxis));      // right
    const Vector3 yAxis = Cross3(zAxis, xAxis);          // up (right-handed)

    const float t  = static_cast<float>(std::tan(
                        static_cast<double>(fovyDeg) * 0.5 * kPi / 180.0));
    const float tx = t * aspect;
    const float ty = t;

    struct Row { float a, b, c, k; };
    const Row rows[6] = {
        {  1.0f,  0.0f, -tx, 0.0f       }, // left
        { -1.0f,  0.0f, -tx, 0.0f       }, // right
        {  0.0f,  1.0f, -ty, 0.0f       }, // bottom
        {  0.0f, -1.0f, -ty, 0.0f       }, // top
        {  0.0f,  0.0f, -1.0f, -nearZ   }, // near
        {  0.0f,  0.0f,  1.0f,  farZ    }, // far
    };

    Frustum f{};
    for (int i = 0; i < 6; ++i) {
        const Row& r = rows[i];
        Vector3 nRaw = { r.a * xAxis.x + r.b * yAxis.x + r.c * zAxis.x,
                         r.a * xAxis.y + r.b * yAxis.y + r.c * zAxis.y,
                         r.a * xAxis.z + r.b * yAxis.z + r.c * zAxis.z };
        const float len = std::sqrt(r.a * r.a + r.b * r.b + r.c * r.c);
        f.planes[i].normal = { nRaw.x / len, nRaw.y / len, nRaw.z / len };
        f.planes[i].distance = (-Dot3(nRaw, position) + r.k) / len;
    }
    return f;
}

// --- scene presets ------------------------------------------------------------
std::vector<BoundingBox> MakeUniformScene(unsigned seed, int n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> pos(0.5f, 9.5f);
    std::uniform_real_distribution<float> sz(0.3f, 1.0f);
    std::vector<BoundingBox> boxes(static_cast<std::size_t>(n));
    for (BoundingBox& b : boxes) {
        const float h = 0.5f * sz(rng);
        const float cx = pos(rng), cy = pos(rng), cz = pos(rng);
        b.min = { cx - h, cy - h, cz - h };
        b.max = { cx + h, cy + h, cz + h };
    }
    return boxes;
}

std::vector<BoundingBox> MakeClusteredScene(unsigned seed, int n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> cc(1.5f, 8.5f);
    std::uniform_real_distribution<float> off(-1.2f, 1.2f);
    std::uniform_real_distribution<float> sz(0.4f, 0.9f);
    constexpr int kClusters = 8;
    float cx[kClusters], cy[kClusters], cz[kClusters];
    for (int k = 0; k < kClusters; ++k) { cx[k] = cc(rng); cy[k] = cc(rng); cz[k] = cc(rng); }

    std::vector<BoundingBox> boxes(static_cast<std::size_t>(n));
    for (int i = 0; i < n; ++i) {
        const int k = i % kClusters;
        const float h = 0.5f * sz(rng);
        const float px = cx[k] + off(rng);
        const float py = cy[k] + off(rng);
        const float pz = cz[k] + off(rng);
        boxes[static_cast<std::size_t>(i)].min = { px - h, py - h, pz - h };
        boxes[static_cast<std::size_t>(i)].max = { px + h, py + h, pz + h };
    }
    return boxes;
}

/// Adversarial preset: long thin rods along +X. Under a 45 deg frame each
/// (L, t, t) rod becomes a ~(t, 0.7L, 0.7L) slab locally — a ~2 orders of
/// magnitude volume inflation — so the conservative local AABBs admit plenty
/// of false candidates for the world-space exact recheck to discard.
std::vector<BoundingBox> MakeLongThinScene(unsigned seed, int n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> px(-2.0f, 5.0f);
    std::uniform_real_distribution<float> py(0.5f, 7.5f);
    std::uniform_real_distribution<float> len(6.0f, 10.0f);
    std::uniform_real_distribution<float> th(0.04f, 0.08f);
    std::vector<BoundingBox> boxes(static_cast<std::size_t>(n));
    for (BoundingBox& b : boxes) {
        const float L = len(rng), t = th(rng);
        const float x = px(rng), y = py(rng), z = py(rng);
        b.min = { x, y, z };
        b.max = { x + L, y + t, z + t };
    }
    return boxes;
}

/// Degenerate preset (baseline harness structure): duplicates, zero-size
/// points, a slab, an epsilon box.
std::vector<BoundingBox> MakeDegenerateScene() {
    std::vector<BoundingBox> boxes;
    auto mk = [&boxes](float x0, float y0, float z0, float x1, float y1, float z1) {
        BoundingBox b;
        b.min = { x0, y0, z0 };
        b.max = { x1, y1, z1 };
        boxes.push_back(b);
    };
    mk(0.0f, 0.0f, 0.0f, 2.0f, 2.0f, 2.0f);             // 0: normal
    mk(8.0f, 0.0f, 0.0f, 10.0f, 2.0f, 2.0f);            // 1: normal
    boxes.push_back(boxes[0]);                           // 2: exact duplicate
    mk(5.0f, 5.0f, 5.0f, 5.0f, 5.0f, 5.0f);             // 3: zero-size point
    mk(1.0f, 8.0f, 3.0f, 1.0f, 8.0f, 3.0f);             // 4: zero-size point
    mk(3.0f, 3.0f, 3.0f, 7.0f, 7.0f, 7.0f);             // 5: contains scene center
    mk(0.0f, 9.0f, 0.0f, 10.0f, 10.0f, 10.0f);          // 6: thin slab
    mk(4.9f, 4.9f, 4.9f, 5.1f, 5.1f, 5.1f);             // 7: tiny, straddles center
    mk(12.0f, 12.0f, 12.0f, 12.001f, 12.001f, 12.001f); // 8: epsilon box, far corner
    mk(0.0f, 0.0f, 8.0f, 4.0f, 4.0f, 10.0f);            // 9: normal
    return boxes;
}

BoundingBox SceneBox(const std::vector<BoundingBox>& boxes) {
    BoundingBox r;
    r.min = {  1e30f,  1e30f,  1e30f };
    r.max = { -1e30f, -1e30f, -1e30f };
    for (const BoundingBox& b : boxes) {
        r.min.x = std::min(r.min.x, b.min.x); r.max.x = std::max(r.max.x, b.max.x);
        r.min.y = std::min(r.min.y, b.min.y); r.max.y = std::max(r.max.y, b.max.y);
        r.min.z = std::min(r.min.z, b.min.z); r.max.z = std::max(r.max.z, b.max.z);
    }
    return r;
}

Vector3 SceneCenter(const BoundingBox& b) {
    return { (b.min.x + b.max.x) * 0.5f,
             (b.min.y + b.max.y) * 0.5f,
             (b.min.z + b.max.z) * 0.5f };
}

// --- seeded orbit frusta (baseline harness structure: camera on a sphere of
// 3x the scene extent, target = scene center, varied fovy) --------------------
enum class FrustumShape { kMixed, kNarrow };

std::vector<Frustum> MakeOrbitFrusta(const BoundingBox& scene, unsigned seed,
                                     int count, FrustumShape shape) {
    static constexpr float kMixedFovy[]  = { 12.0f, 25.0f, 40.0f, 60.0f, 80.0f };
    static constexpr float kNarrowFovy[] = { 1.0f, 1.5f, 2.0f };
    static constexpr float kAspect[]     = { 1.0f, 4.0f / 3.0f, 16.0f / 9.0f };

    const Vector3 center = SceneCenter(scene);
    const float extent = Len3(Sub3(scene.max, scene.min));
    const float radius = 3.0f * extent;

    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> u01(0.0f, 1.0f);

    std::vector<Frustum> out;
    out.reserve(static_cast<std::size_t>(count));
    for (int i = 0; i < count; ++i) {
        const float azim = u01(rng) * 2.0f * kPi;
        const float elev = (2.0f * u01(rng) - 1.0f) * (kPi / 3.0f); // +-60 deg
        const float ce = std::cos(elev);
        const Vector3 pos = { center.x + radius * ce * std::cos(azim),
                              center.y + radius * std::sin(elev),
                              center.z + radius * ce * std::sin(azim) };

        float fovy, nearZ, farZ;
        if (shape == FrustumShape::kMixed) {
            fovy = kMixedFovy[i % 5];
            if (i % 4 == 3) {           // near plane beyond every scene point
                nearZ = radius + extent;
                farZ  = nearZ + 4.0f * extent;
            } else {
                nearZ = 0.02f * extent;
                farZ  = 4.0f * radius;
            }
        } else {
            fovy  = kNarrowFovy[i % 3]; // thin beams -> graze the scene
            nearZ = 0.02f * extent;
            farZ  = 4.0f * radius;
        }
        out.push_back(BuildViewFrustum(pos, center, { 0.0f, 1.0f, 0.0f },
                                       fovy, kAspect[i % 3], nearZ, farZ));
    }
    return out;
}

/// 16 seeded unit normals: uniform on the sphere (Marsaglia), fixed seed.
std::vector<Vector3> RandomUnitVectors(unsigned seed, int count) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> u01(0.0f, 1.0f);
    std::vector<Vector3> out;
    out.reserve(static_cast<std::size_t>(count));
    for (int i = 0; i < count; ++i) {
        const float z = 2.0f * u01(rng) - 1.0f;
        const float phi = 2.0f * kPi * u01(rng);
        const float r = std::sqrt(std::max(0.0f, 1.0f - z * z));
        out.push_back({ r * std::cos(phi), r * std::sin(phi), z });
    }
    return out;
}

bool IsAscending(const std::vector<std::size_t>& v) {
    for (std::size_t i = 1; i < v.size(); ++i) {
        if (v[i - 1] > v[i]) return false;
    }
    return true;
}

/// Run every frustum through oracle then candidate. Each candidate output must
/// already be ascending (suite contract) and vector-identical to the oracle.
void ExpectParity(SpatialIndex& oracle, SpatialIndex& candidate,
                  const std::vector<Frustum>& frusta, const char* label,
                  std::vector<std::size_t>& want, std::vector<std::size_t>& got) {
    int mismatches = 0;
    for (std::size_t f = 0; f < frusta.size(); ++f) {
        oracle.Query(frusta[f], want);
        candidate.Query(frusta[f], got);
        CHECK(IsAscending(got));
        if (got != want) {
            if (++mismatches <= 2) {
                std::fprintf(stderr,
                    "  parity mismatch [%s] frustum=%zu oracle=%zu ids got=%zu ids\n",
                    label, f, want.size(), got.size());
            }
        }
    }
    CHECK(mismatches == 0);
}

// ---------------------------------------------------------------------------
// frame-construction: centroid pivoting, orthonormal + right-handed basis,
// pole safety, zero/NaN normal replacement, headroom, round-trip, and the
// conservative-AABB guarantee.
// ---------------------------------------------------------------------------
void TestFrameConstruction() {
    const BoundingBox scene{ { 0.0f, 0.0f, 0.0f }, { 10.0f, 4.0f, 6.0f } };
    const Vector3 center = SceneCenter(scene);

    const detail::OrientedFrame base = detail::BuildFrame(scene, { 0.70710678f, 0.0f, 0.70710678f });
    CHECK(std::fabs(base.centroid.x - center.x) < 1e-5f);
    CHECK(std::fabs(base.centroid.y - center.y) < 1e-5f);
    CHECK(std::fabs(base.centroid.z - center.z) < 1e-5f);

    const float kMaxHeadroom = std::acos(1.0f / std::sqrt(3.0f)) + 1e-4f;
    const Vector3 probes[] = {
        { 0.0f, 0.0f, 1.0f },   { 0.0f, 1.0f, 0.0f },   { 1.0f, 0.0f, 0.0f },
        { 0.0f, 0.0f, -1.0f },  { 0.70710678f, 0.0f, 0.70710678f }, // 45 deg about Y
        { 1e-7f, 0.9999999f, 0.0f },                                 // near-pole
        { 3.0f, -4.0f, 12.0f },  { -1.0f, 1.0f, -1.0f },
        { 0.0f, 0.0f, 0.0f },                                        // zero -> replaced
        { std::numeric_limits<float>::quiet_NaN(),
          std::numeric_limits<float>::quiet_NaN(),
          std::numeric_limits<float>::quiet_NaN() },                 // NaN -> replaced
    };
    for (const Vector3& n : probes) {
        const detail::OrientedFrame f = detail::BuildFrame(scene, n);
        CHECK(IsFinite3(f.centroid) && IsFinite3(f.normal) &&
              IsFinite3(f.tangent) && IsFinite3(f.bitangent));
        CHECK(std::fabs(Len3(f.normal) - 1.0f) < 1e-4f);
        CHECK(std::fabs(Len3(f.tangent) - 1.0f) < 1e-4f);
        CHECK(std::fabs(Len3(f.bitangent) - 1.0f) < 1e-4f);
        CHECK(std::fabs(Dot3(f.normal, f.tangent)) < 1e-4f);
        CHECK(std::fabs(Dot3(f.normal, f.bitangent)) < 1e-4f);
        CHECK(std::fabs(Dot3(f.tangent, f.bitangent)) < 1e-4f);
        const Vector3 handed = Cross3(f.tangent, f.bitangent); // must equal +normal
        CHECK(Len3(Sub3(handed, f.normal)) < 1e-4f);
        CHECK(f.rotationHeadroomRadians >= 0.0f);
        CHECK(f.rotationHeadroomRadians <= kMaxHeadroom);
    }
    // Replacement contract: zero and non-finite normals become +Z exactly.
    CHECK(SameVec(detail::BuildFrame(scene, { 0.0f, 0.0f, 0.0f }).normal,
                  { 0.0f, 0.0f, 1.0f }));
    CHECK(SameVec(detail::BuildFrame(scene, probes[9]).normal, { 0.0f, 0.0f, 1.0f }));

    // Headroom meaning: axis-aligned -> 0, the 45 deg frame -> 45 deg.
    CHECK(std::fabs(detail::BuildFrame(scene, { 0.0f, 0.0f, 1.0f })
                        .rotationHeadroomRadians) < 1e-5f);
    CHECK(std::fabs(detail::BuildFrame(scene, { 0.70710678f, 0.0f, 0.70710678f })
                        .rotationHeadroomRadians - kPi / 4.0f) < 1e-4f);

    // Round-trip: world -> local -> world is the identity for a valid frame.
    float worstRoundTrip = 0.0f;
    for (float s = -3.0f; s <= 3.0f; s += 1.5f) {
        const Vector3 p{ 5.0f + s, 2.0f - s, 3.0f + 0.5f * s };
        const Vector3 back = detail::ToWorldPoint(detail::ToLocalPoint(p, base), base);
        worstRoundTrip = std::max(worstRoundTrip, Len3(Sub3(back, p)));
    }
    CHECK(worstRoundTrip < 1e-4f);

    // Conservative enclosure: every world corner maps inside the local AABB,
    // and the rotated local AABB is no SMALLER than the world AABB.
    const BoundingBox rod{ { 1.0f, 1.0f, 1.0f }, { 9.0f, 1.1f, 1.1f } };
    const detail::OrientedFrame f45 = detail::BuildFrame(scene, { 0.70710678f, 0.0f, 0.70710678f });
    const BoundingBox local = detail::ToLocalAabb(rod, f45);
    bool inside = true;
    float worldVol = 1.0f, localVol = 1.0f;
    for (int corner = 0; corner < 8; ++corner) {
        const Vector3 w = { (corner & 1) ? rod.max.x : rod.min.x,
                            (corner & 2) ? rod.max.y : rod.min.y,
                            (corner & 4) ? rod.max.z : rod.min.z };
        const Vector3 l = detail::ToLocalPoint(w, f45);
        inside = inside && l.x >= local.min.x - 1e-4f && l.x <= local.max.x + 1e-4f &&
                        l.y >= local.min.y - 1e-4f && l.y <= local.max.y + 1e-4f &&
                        l.z >= local.min.z - 1e-4f && l.z <= local.max.z + 1e-4f;
    }
    worldVol *= (rod.max.x - rod.min.x) * (rod.max.y - rod.min.y) * (rod.max.z - rod.min.z);
    localVol *= (local.max.x - local.min.x) * (local.max.y - local.min.y) * (local.max.z - local.min.z);
    CHECK(inside);
    CHECK(localVol >= worldVol - 1e-6f);
    CHECK(detail::IsInflatedAabb(rod, local)); // inflation IS measurable

    std::printf("frame-construction: centroid pivot, %zu probes orthonormal + "
                "pole-safe, round-trip %.1e, 45deg rod inflation %.1fx (PASS)\n",
                sizeof(probes) / sizeof(probes[0]), double(worstRoundTrip),
                double(localVol / worldVol));
}

// ---------------------------------------------------------------------------
// frustum-transform: point-classification invariance. sign(n_w·x + d) must
// equal sign(n_l·ToLocalPoint(x) + d_l) for random planes/points and for all
// 6 planes of a synthesized frustum.
// ---------------------------------------------------------------------------
void TestPointClassificationInvariance() {
    std::mt19937 rng(202501u);
    std::uniform_real_distribution<float> pos(-12.0f, 12.0f);
    std::uniform_real_distribution<float> dir(-1.0f, 1.0f);
    std::uniform_real_distribution<float> dd(-8.0f, 8.0f);

    const BoundingBox scene{ { -4.0f, -4.0f, -4.0f }, { 12.0f, 10.0f, 8.0f } };
    int strict = 0;

    // Points exactly on a plane carry no sign to preserve (round-off owns
    // them); for those invariance means the local distance stays on the
    // plane. Everything else must match signs EXACTLY.
    auto checkPoint = [&](const FrustumPlane& planeW, const FrustumPlane& planeL,
                          const Vector3& p, const detail::OrientedFrame& frame) {
        const float sdW = planeW.SignedDistance(p);
        const float sdL = planeL.SignedDistance(detail::ToLocalPoint(p, frame));
        if (std::fabs(sdW) < 1e-3f) {
            CHECK(std::fabs(sdL) < 1e-3f);
        } else {
            CHECK(Sgn(sdW) == Sgn(sdL));
            CHECK(std::fabs(sdW - sdL) <= 1e-3f * (1.0f + std::fabs(sdW)));
            ++strict;
        }
    };

    // (a) 64 seeded random planes x points, each under a fresh random frame.
    for (int i = 0; i < 64; ++i) {
        Vector3 n;
        do {
            n = { dir(rng), dir(rng), dir(rng) };
        } while (Len3(n) < 0.25f);
        n = Norm3(n);

        Frustum probe{};
        probe.planes[0] = FrustumPlane{ n, dd(rng) };

        Vector3 axis{ dir(rng), dir(rng), dir(rng) };
        if (Len3(axis) < 0.25f) axis = { 1.0f, 0.0f, 0.0f };
        const detail::OrientedFrame frame = detail::BuildFrame(scene, Norm3(axis));
        const Frustum localProbe = detail::ToLocalFrustum(probe, frame);

        for (int k = 0; k < 4; ++k) {
            Vector3 p{ pos(rng), pos(rng), pos(rng) };
            if (std::fabs(probe.planes[0].SignedDistance(p)) < 1e-3f) {
                // Nudge strictly off the plane so the sign comparison is
                // meaningful rather than a coin flip on round-off.
                p = { p.x + n.x * 0.5f, p.y + n.y * 0.5f, p.z + n.z * 0.5f };
            }
            checkPoint(probe.planes[0], localProbe.planes[0], p, frame);
        }
    }

    // (b) all 6 planes of a synthesized frustum vs its own corner points.
    const Vector3 camPos{ 10.0f, 8.0f, 14.0f };
    const Vector3 camTarget{ 4.0f, 3.0f, 4.0f };
    const float fovyDeg = 55.0f, aspect = 4.0f / 3.0f, nearZ = 0.5f, farZ = 40.0f;
    const Frustum fr = BuildViewFrustum(camPos, camTarget, { 0.0f, 1.0f, 0.0f },
                                        fovyDeg, aspect, nearZ, farZ);
    const detail::OrientedFrame frame = detail::BuildFrame(scene, Norm3({ 0.4f, -0.7f, 0.3f }));
    const Frustum localFr = detail::ToLocalFrustum(fr, frame);

    const Vector3 zAxis = Norm3(Sub3(camPos, camTarget));
    const Vector3 xAxis = Norm3(Cross3({ 0.0f, 1.0f, 0.0f }, zAxis));
    const Vector3 yAxis = Cross3(zAxis, xAxis);
    const float tt = static_cast<float>(std::tan(static_cast<double>(fovyDeg) * 0.5 * kPi / 180.0));
    const float tx = tt * aspect, ty = tt;

    for (int depth = 0; depth < 2; ++depth) {
        const float d = depth == 0 ? nearZ : farZ;
        for (int sy = -1; sy <= 1; sy += 2) {
            for (int sx = -1; sx <= 1; sx += 2) {
                const Vector3 corner = {
                    camPos.x - zAxis.x * d + xAxis.x * (sx * d * tx) + yAxis.x * (sy * d * ty),
                    camPos.y - zAxis.y * d + xAxis.y * (sx * d * tx) + yAxis.y * (sy * d * ty),
                    camPos.z - zAxis.z * d + xAxis.z * (sx * d * tx) + yAxis.z * (sy * d * ty) };
                for (int i = 0; i < 6; ++i) {
                    checkPoint(fr.planes[i], localFr.planes[i], corner, frame);
                }
            }
        }
    }

    // Strict probes: the frustum centre is strictly inside all 6 planes, and a
    // point pushed outward from a corner is strictly outside its plane.
    const Vector3 center = { camPos.x - zAxis.x * 0.5f * (nearZ + farZ),
                             camPos.y - zAxis.y * 0.5f * (nearZ + farZ),
                             camPos.z - zAxis.z * 0.5f * (nearZ + farZ) };
    for (int i = 0; i < 6; ++i) {
        CHECK(fr.planes[i].SignedDistance(center) > 0.0f); // precondition
        checkPoint(fr.planes[i], localFr.planes[i], center, frame);
    }
    const Vector3 nearCorner = {
        camPos.x - zAxis.x * nearZ + xAxis.x * (nearZ * tx),
        camPos.y - zAxis.y * nearZ + xAxis.y * (nearZ * tx),
        camPos.z - zAxis.z * nearZ + xAxis.z * (nearZ * tx) };
    for (int i = 0; i < 6; ++i) {
        Vector3 out = { nearCorner.x - fr.planes[i].normal.x * 0.5f,
                        nearCorner.y - fr.planes[i].normal.y * 0.5f,
                        nearCorner.z - fr.planes[i].normal.z * 0.5f };
        float sdW = fr.planes[i].SignedDistance(out);
        int guard = 0;
        while (std::fabs(sdW) < 1e-3f && guard++ < 4) {
            out = { out.x - fr.planes[i].normal.x * 0.5f,
                    out.y - fr.planes[i].normal.y * 0.5f,
                    out.z - fr.planes[i].normal.z * 0.5f };
            sdW = fr.planes[i].SignedDistance(out);
        }
        checkPoint(fr.planes[i], localFr.planes[i], out, frame);
    }

    CHECK(strict >= 64 * 4); // the strict-sign path really ran
    std::printf("point-classification-invariance: %d strict sign checks + "
                "on-plane corner guards (PASS)\n", strict);
}

// ---------------------------------------------------------------------------
// identity orientation: rotation by 0 must be IDENTICAL to the raw inner
// backend (both the real BruteForceIndex and the test-local tree), on 128
// seeded frusta.
// ---------------------------------------------------------------------------
void TestIdentityOrientation() {
    const std::vector<BoundingBox> boxes = MakeUniformScene(1001u, 512);
    const std::vector<Frustum> frusta =
        MakeOrbitFrusta(SceneBox(boxes), 24680u, kFrusta, FrustumShape::kMixed);

    BruteForceIndex oracle;
    oracle.Build(SpanOf(boxes));
    BruteForceIndex rawBrute;
    rawBrute.Build(SpanOf(boxes));
    MedianSplitIndex rawTree;
    rawTree.Build(SpanOf(boxes));

    OrientedIndex<BruteForceIndex> wrapBrute; // default ctor = identity frame
    wrapBrute.Build(SpanOf(boxes));
    OrientedIndex<MedianSplitIndex> wrapTree;
    wrapTree.Build(SpanOf(boxes));

    std::vector<std::size_t> want, got, wantB, gotB;
    for (const Frustum& fr : frusta) {
        oracle.Query(fr, want);
        CHECK(IsAscending(want)); // oracle contract, asserted once per frustum

        rawBrute.Query(fr, got);
        wrapBrute.Query(fr, gotB);
        CHECK(gotB == got); // identity wrapper == raw backend, exactly

        rawTree.Query(fr, wantB);
        wrapTree.Query(fr, gotB);
        CHECK(gotB == wantB);

        CHECK(wantB == want); // precondition: the test-local tree is oracle-correct
    }
    // Identity frame => nothing inflated, nothing for the exact recheck to
    // drop: the wrapper is a pure pass-through.
    CHECK(wrapBrute.Stats().inflatedObjects == 0);
    CHECK(wrapTree.Stats().inflatedObjects == 0);
    CHECK(wrapBrute.Stats().exactRejected == 0);
    CHECK(wrapTree.Stats().exactRejected == 0);
    CHECK(wrapBrute.Stats().candidateCount > 0);

    std::printf("identity-orientation: 2 wrappers x %d frusta byte-identical to "
                "raw backends, 0 inflated, 0 rejected (PASS)\n", kFrusta);
}

// ---------------------------------------------------------------------------
// parity-tests: 16 random orientations x 3 scene presets x 2 wrapper types vs
// the world-space BruteForceIndex oracle; logs the extra candidates the AABB
// inflation produced (and that the exact recheck discarded).
// ---------------------------------------------------------------------------
void TestOrientedParity() {
    const std::vector<Vector3> normals = RandomUnitVectors(777u, kOrientations);

    struct Preset {
        const char* name;
        std::vector<BoundingBox> boxes;
    };
    std::vector<Preset> presets;
    presets.push_back(Preset{ "uniform-256",   MakeUniformScene(3101u, 256) });
    presets.push_back(Preset{ "clustered-256", MakeClusteredScene(3102u, 256) });
    presets.push_back(Preset{ "longthin-64",   MakeLongThinScene(3103u, 64) });

    std::vector<std::size_t> want, got;
    for (std::size_t pi = 0; pi < presets.size(); ++pi) {
        const std::vector<BoundingBox>& boxes = presets[pi].boxes;
        const std::vector<Frustum> frusta = MakeOrbitFrusta(
            SceneBox(boxes), 5000u + static_cast<unsigned>(pi), 64, FrustumShape::kMixed);

        BruteForceIndex oracle;
        oracle.Build(SpanOf(boxes));

        std::size_t totalCand = 0, totalRejected = 0, totalVisible = 0;
        std::size_t maxInflated = 0;
        for (int o = 0; o < kOrientations; ++o) {
            OrientedIndex<MedianSplitIndex> tree(normals[static_cast<std::size_t>(o)]);
            tree.Build(SpanOf(boxes));
            OrientedIndex<BruteForceIndex> brute(normals[static_cast<std::size_t>(o)]);
            brute.Build(SpanOf(boxes));

            ExpectParity(oracle, tree, frusta,
                         (presets[pi].name + std::string("-tree")).c_str(), want, got);
            ExpectParity(oracle, brute, frusta,
                         (presets[pi].name + std::string("-brute")).c_str(), want, got);

            const WrapperStats& st = tree.Stats();
            CHECK(st.candidateCount >= st.exactRejected);
            totalCand += st.candidateCount;
            totalRejected += st.exactRejected;
            maxInflated = std::max(maxInflated, st.inflatedObjects);
            for (const Frustum& fr : frusta) {
                oracle.Query(fr, want);
                totalVisible += want.size();
            }
        }
        CHECK(totalCand > 0);
        CHECK(maxInflated > 0);           // rotations really inflated geometry
        CHECK(totalCand >= totalRejected);

        const double extra = totalVisible == 0 ? 0.0
            : static_cast<double>(totalRejected) / static_cast<double>(totalVisible);
        std::printf("parity[%s]: %d orientations x 64 frusta x 2 wrappers == "
                    "world-space oracle; inflation log: candidates=%zu rejected=%zu "
                    "visible=%zu (extra %.2fx), max inflated objects %zu/%zu (PASS)\n",
                    presets[pi].name, kOrientations, totalCand, totalRejected,
                    totalVisible, extra, maxInflated, boxes.size());
    }
}

// ---------------------------------------------------------------------------
// inflation accounting (adversarial): long thin rods + 45 deg frame. Proves
// candidateCount > 0, candidateCount >= exactRejected, that false positives
// were REALLY produced and REALLY discarded, and that parity survives.
// ---------------------------------------------------------------------------
void TestInflationAccounting() {
    const std::vector<BoundingBox> boxes = MakeLongThinScene(4242u, 96);
    const Vector3 n45 = Norm3({ 1.0f, 0.0f, 1.0f }); // 45 deg about Y
    const BoundingBox sb = SceneBox(boxes);

    BruteForceIndex oracle;
    oracle.Build(SpanOf(boxes));
    OrientedIndex<MedianSplitIndex> tree(n45);
    tree.Build(SpanOf(boxes));
    OrientedIndex<BruteForceIndex> brute(n45);
    brute.Build(SpanOf(boxes));

    // Narrow beams through the scene graze the fat local slabs: the inner
    // test admits boxes the world-space test then rejects.
    const std::vector<Frustum> frusta =
        MakeOrbitFrusta(sb, 6060u, kFrusta, FrustumShape::kNarrow);

    std::size_t oracleNonempty = 0;
    std::vector<std::size_t> want, got;
    for (const Frustum& fr : frusta) {
        oracle.Query(fr, want);
        if (!want.empty()) ++oracleNonempty;
    }
    CHECK(oracleNonempty > 0); // precondition: the beams really hit boxes

    ExpectParity(oracle, tree, frusta, "inflation-45-tree", want, got);
    ExpectParity(oracle, brute, frusta, "inflation-45-brute", want, got);

    const WrapperStats& st = tree.Stats();
    CHECK(st.candidateCount > 0);
    CHECK(st.candidateCount >= st.exactRejected);
    CHECK(st.exactRejected > 0);   // false positives actually occurred AND were dropped
    CHECK(st.inflatedObjects > 0); // the adversarial rotation really inflated

    // Print the inflation ratio (sum of local AABB volumes / world AABB
    // volumes), recomputed from the same public helpers the wrapper uses.
    const detail::OrientedFrame frame = detail::BuildFrame(sb, n45);
    double worldVol = 0.0, localVol = 0.0;
    for (const BoundingBox& b : boxes) {
        const BoundingBox l = detail::ToLocalAabb(b, frame);
        worldVol += static_cast<double>(b.max.x - b.min.x) *
                    (b.max.y - b.min.y) * (b.max.z - b.min.z);
        localVol += static_cast<double>(l.max.x - l.min.x) *
                    (l.max.y - l.min.y) * (l.max.z - l.min.z);
    }
    const double accepted = static_cast<double>(st.candidateCount - st.exactRejected);
    const double candRatio = accepted > 0.0
        ? static_cast<double>(st.candidateCount) / accepted : 0.0;
    std::printf("inflation[45deg-longthin]: local/world volume ratio %.1fx, "
                "candidates=%zu rejected=%zu accepted=%zu (candidate ratio %.2fx), "
                "inflated=%zu/%zu (PASS)\n",
                localVol / (worldVol > 0.0 ? worldVol : 1.0),
                st.candidateCount, st.exactRejected,
                st.candidateCount - st.exactRejected, candRatio,
                st.inflatedObjects, boxes.size());
}

// ---------------------------------------------------------------------------
// update() correctness: move boxes (including far outside the original
// scene), then parity vs a freshly-usable oracle over the moved set. The
// frame stays frozen at Build() — the exact recheck must carry correctness.
// ---------------------------------------------------------------------------
void TestUpdateParity() {
    const std::vector<BoundingBox> boxes = MakeUniformScene(7001u, 256);
    const BoundingBox sb = SceneBox(boxes);

    BruteForceIndex oracle;
    oracle.Build(SpanOf(boxes));
    const Vector3 n = Norm3({ 0.6f, 0.1f, 0.8f });
    OrientedIndex<BruteForceIndex> brute(n);
    brute.Build(SpanOf(boxes));
    OrientedIndex<MedianSplitIndex> tree(n);
    tree.Build(SpanOf(boxes));

    struct UpdateOp { std::size_t id; BoundingBox box; };
    std::mt19937 rng(90901u);
    std::uniform_int_distribution<int> uid(0, static_cast<int>(boxes.size()) - 1);
    std::uniform_real_distribution<float> inside(0.0f, 1.0f);
    std::uniform_real_distribution<float> spread(-3.0f, 3.0f); // some land FAR out
    std::uniform_real_distribution<float> h(0.1f, 0.6f);

    std::vector<UpdateOp> ops;
    ops.reserve(kUpdates);
    for (int i = 0; i < kUpdates; ++i) {
        const bool inScene = (i % 2) == 0;
        const float cx = inScene ? sb.min.x + inside(rng) * (sb.max.x - sb.min.x)
                                 : SceneCenter(sb).x + spread(rng) * 4.0f;
        const float cy = inScene ? sb.min.y + inside(rng) * (sb.max.y - sb.min.y)
                                 : SceneCenter(sb).y + spread(rng) * 4.0f;
        const float cz = inScene ? sb.min.z + inside(rng) * (sb.max.z - sb.min.z)
                                 : SceneCenter(sb).z + spread(rng) * 4.0f;
        const float hh = h(rng);
        UpdateOp op;
        op.id = static_cast<std::size_t>(uid(rng));
        op.box.min = { cx - hh, cy - hh, cz - hh };
        op.box.max = { cx + hh, cy + hh, cz + hh };
        ops.push_back(op);
    }
    for (const UpdateOp& op : ops) {
        oracle.Update(op.id, op.box);
        brute.Update(op.id, op.box);
        tree.Update(op.id, op.box);
    }
    // Unknown ids ignored everywhere (suite contract), parity must survive.
    oracle.Update(boxes.size(), sb);
    brute.Update(boxes.size(), sb);
    tree.Update(boxes.size(), sb);

    const std::vector<Frustum> frusta =
        MakeOrbitFrusta(sb, 7171u, 64, FrustumShape::kMixed);
    std::vector<std::size_t> want, got;
    ExpectParity(oracle, brute, frusta, "update-brute", want, got);
    ExpectParity(oracle, tree, frusta, "update-tree", want, got);

    const WrapperStats& st = tree.Stats();
    CHECK(st.inflatedObjects <= boxes.size()); // counter stays in range
    CHECK(st.candidateCount >= st.exactRejected);
    std::printf("update-parity: %d moves + unknown-id updates, frozen frame, "
                "2 wrappers still oracle-equal on %zu frusta (PASS)\n",
                kUpdates, frusta.size());
}

// ---------------------------------------------------------------------------
// degenerate inputs: query before build, empty build, single box, zero/NaN
// normal, degenerate scene, Name() sanity. Nothing throws, nothing NaNs.
// ---------------------------------------------------------------------------
void TestDegenerate() {
    const float nan = std::numeric_limits<float>::quiet_NaN();
    const Vector3 nanNormal{ nan, nan, nan };
    const std::vector<Frustum> probeFrusta = MakeOrbitFrusta(
        BoundingBox{ { 0.0f, 0.0f, 0.0f }, { 10.0f, 10.0f, 10.0f } },
        7777u, 32, FrustumShape::kMixed);
    std::vector<std::size_t> want, got;

    // (a) Query before any Build: pre-filled output must come back EMPTY
    // (clear-then-append contract), no crash, nothing allocated.
    {
        OrientedIndex<BruteForceIndex> nb;
        OrientedIndex<MedianSplitIndex> nm;
        got.assign(3, 123u);
        nb.Query(probeFrusta[0], got);
        CHECK(got.empty());
        got.assign(3, 123u);
        nm.Query(probeFrusta[0], got);
        CHECK(got.empty());
        CHECK(nb.MemoryUsage() == 0);
        CHECK(nm.MemoryUsage() == 0);
        // Updates before Build are ignored, not inserted.
        const BoundingBox any{ { 0.0f, 0.0f, 0.0f }, { 1.0f, 1.0f, 1.0f } };
        nb.Update(0, any);
        nm.Update(0, any);
        nb.Query(probeFrusta[1], got);
        CHECK(got.empty());
        std::printf("degenerate[query-before-build]: empty output, 0 memory (PASS)\n");
    }

    // (b) empty Build releases everything (MemoryUsage() == 0) and stays empty.
    {
        const std::vector<BoundingBox> boxes = MakeUniformScene(1001u, 64);
        OrientedIndex<MedianSplitIndex> w(Norm3({ 1.0f, 1.0f, 0.0f }));
        w.Build(SpanOf(boxes));
        CHECK(w.MemoryUsage() > 0);
        w.Build({});
        CHECK(w.MemoryUsage() == 0);
        std::size_t nonempty = 0;
        for (const Frustum& fr : probeFrusta) {
            w.Query(fr, got);
            if (!got.empty()) ++nonempty;
        }
        CHECK(nonempty == 0);
        std::printf("degenerate[empty-build]: MemoryUsage 0, all queries empty (PASS)\n");
    }

    // (c) single box: parity for identity and rotated frames.
    {
        // Explicitly tagged element: a bare `{ {3,3,3}, {5,5,5} }` inside a
        // vector init-list brace-elides EACH inner list into a BoundingBox
        // (min filled, max value-initialized) — two inverted boxes instead.
        const std::vector<BoundingBox> one = {
            BoundingBox{ { 3.0f, 3.0f, 3.0f }, { 5.0f, 5.0f, 5.0f } } };
        BruteForceIndex oracle;
        oracle.Build(SpanOf(one));
        OrientedIndex<BruteForceIndex> id; // default identity
        id.Build(SpanOf(one));
        OrientedIndex<MedianSplitIndex> rot(Norm3({ 1.0f, -2.0f, 0.5f }));
        rot.Build(SpanOf(one));
        const std::vector<Frustum> frusta =
            MakeOrbitFrusta(SceneBox(one), 4711u, 32, FrustumShape::kMixed);
        ExpectParity(oracle, id, frusta, "single-identity", want, got);
        ExpectParity(oracle, rot, frusta, "single-rotated", want, got);
        std::printf("degenerate[single-box]: identity + rotated parity (PASS)\n");
    }

    // (d) zero normal and NaN normal: Build never throws, the frame stays
    // finite, and results still match the world-space oracle.
    {
        const std::vector<BoundingBox> boxes = MakeUniformScene(5150u, 128);
        const std::vector<Frustum> frusta =
            MakeOrbitFrusta(SceneBox(boxes), 4712u, 32, FrustumShape::kMixed);
        const Vector3 badNormals[2] = { { 0.0f, 0.0f, 0.0f }, nanNormal };
        for (const Vector3& bn : badNormals) {
            const detail::OrientedFrame f = detail::BuildFrame(SceneBox(boxes), bn);
            CHECK(IsFinite3(f.centroid) && IsFinite3(f.normal) &&
                  IsFinite3(f.tangent) && IsFinite3(f.bitangent));
            CHECK(SameVec(f.normal, { 0.0f, 0.0f, 1.0f })); // replaced by +Z

            BruteForceIndex oracle;
            oracle.Build(SpanOf(boxes));
            OrientedIndex<BruteForceIndex> wb(bn);
            wb.Build(SpanOf(boxes));
            OrientedIndex<MedianSplitIndex> wm(bn);
            wm.Build(SpanOf(boxes));
            ExpectParity(oracle, wb, frusta, "badnormal-brute", want, got);
            ExpectParity(oracle, wm, frusta, "badnormal-tree", want, got);
        }
        std::printf("degenerate[zero-nan-normal]: frame finite (+Z), parity held (PASS)\n");
    }

    // (e) degenerate scene (duplicate / zero-size / epsilon boxes) under a
    // 45 deg frame: parity holds for both wrapper types.
    {
        const std::vector<BoundingBox> deg = MakeDegenerateScene();
        BruteForceIndex oracle;
        oracle.Build(SpanOf(deg));
        const Vector3 n45 = Norm3({ 1.0f, 0.0f, 1.0f });
        OrientedIndex<BruteForceIndex> wb(n45);
        wb.Build(SpanOf(deg));
        OrientedIndex<MedianSplitIndex> wm(n45);
        wm.Build(SpanOf(deg));
        const std::vector<Frustum> frusta =
            MakeOrbitFrusta(SceneBox(deg), 4713u, 64, FrustumShape::kMixed);
        ExpectParity(oracle, wb, frusta, "degen-brute", want, got);
        ExpectParity(oracle, wm, frusta, "degen-tree", want, got);
        std::printf("degenerate[degenerate-scene]: 45deg parity on 10 boxes "
                    "(PASS)\n");
    }

    // (f) Name(): static storage lifetime, non-empty, never carries NaN text,
    // stable across repeated calls.
    auto checkName = [&](SpatialIndex& idx, const char* what) {
        const char* n1 = idx.Name();
        CHECK(n1 != nullptr);
        if (n1 == nullptr) return;
        CHECK(n1[0] != '\0');
        CHECK(!ContainsNoCi(n1, "nan"));
        const char* n2 = idx.Name();
        CHECK(n2 != nullptr && std::strcmp(n1, n2) == 0);
        std::printf("degenerate[name-%s]: \"%s\"\n", what, n1);
    };
    {
        const std::vector<BoundingBox> boxes = MakeUniformScene(6161u, 32);
        OrientedIndex<BruteForceIndex> wb(nanNormal); // NaN normal on the Name() path too
        wb.Build(SpanOf(boxes));
        OrientedIndex<MedianSplitIndex> wm({ 0.0f, 0.0f, 0.0f });
        wm.Build(SpanOf(boxes));
        checkName(wb, "brute");
        checkName(wm, "tree");
    }
}

// ---------------------------------------------------------------------------
// zero-alloc Query: one warm-up per wrapper, then kFrusta measured queries ->
// operator-new delta == 0, and MemoryUsage() unchanged (every byte of scratch
// was reserved inside Build(), never grown in Query()).
// ---------------------------------------------------------------------------
void TestZeroAllocQuery() {
    const std::vector<BoundingBox> boxes = MakeUniformScene(1001u, 1000);
    const std::vector<Frustum> frusta =
        MakeOrbitFrusta(SceneBox(boxes), 80808u, kFrusta, FrustumShape::kMixed);

    OrientedIndex<BruteForceIndex> brute;
    brute.Build(SpanOf(boxes));
    OrientedIndex<MedianSplitIndex> tree(Norm3({ 0.3f, 0.9f, 0.2f }));
    tree.Build(SpanOf(boxes));

    SpatialIndex* wrappers[2] = { &brute, &tree };
    std::vector<std::size_t> out;
    out.reserve(boxes.size()); // worst case: every id visible

    std::fflush(nullptr); // warm lazily-allocated stdio state before measuring
    for (int w = 0; w < 2; ++w) {
        out.clear();
        wrappers[w]->Query(frusta[0], out); // warm-up
        const std::size_t memBefore = wrappers[w]->MemoryUsage();

        std::fflush(nullptr);
        const std::size_t before = g_allocCount;
        std::size_t acc = 0;
        for (const Frustum& fr : frusta) {
            wrappers[w]->Query(fr, out);
            acc += out.size();
        }
        const std::size_t delta = g_allocCount - before;
        CHECK(delta == 0);
        CHECK(wrappers[w]->MemoryUsage() == memBefore); // scratch only grows in Build()
        std::printf("zero-alloc-query: %s warm-up + %d queries -> %zu heap "
                    "allocations, %zu visible total (PASS)\n",
                    wrappers[w]->Name(), kFrusta, delta, acc);
    }
}

} // namespace

int main() {
    std::printf("Running oriented-tree-wrapper tests...\n");
    std::fflush(nullptr); // warm stdio before any allocation-counting test

    TestFrameConstruction();
    TestPointClassificationInvariance();
    TestIdentityOrientation();
    TestOrientedParity();
    TestInflationAccounting();
    TestUpdateParity();
    TestDegenerate();
    TestZeroAllocQuery();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
