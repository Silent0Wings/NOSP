// Tests for nosp::spatial::BinnedSAHSplitter (Task 22).
//
// The splitter is an O(N) binned-SAH evaluator, so its correctness is pinned
// against an EXACT reference computed two ways:
//   * BinnedExactReference  — the same K uniform centroid bins and the same
//     K-1 boundary planes as the splitter, but with left/right AABBs rebuilt
//     from scratch per boundary (O(N*K)); it proves the splitter's incremental
//     prefix/suffix accumulation is exact (bit-identical areas/cost).
//   * ExactOptimalReference — the true O(N log N) SAH optimum: sort centroids,
//     try every distinct plane, evaluate the true SAH with exact per-side
//     AABBs. The binned search is a subset of this exhaustive one, so it can
//     never beat it; a tight quality tolerance then pins how close it gets.
//
// No raylib FUNCTION calls anywhere — only the BoundingBox/Vector3 PODs that
// nosp/Core.hpp pulls in via raylib.h (same policy as test_mesh_splitter.cpp).

#include "nosp/spatial/BinnedSAHSplitter.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <random>
#include <utility>
#include <vector>

using nosp::spatial::BinnedSAHSplitter;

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

// --- shared geometry helpers (double-then-cast, no raylib calls) ------------

bool IsFiniteBox(const BoundingBox& b) {
    return std::isfinite(b.min.x) && std::isfinite(b.min.y) && std::isfinite(b.min.z) &&
           std::isfinite(b.max.x) && std::isfinite(b.max.y) && std::isfinite(b.max.z);
}

void GrowBox(BoundingBox& dst, std::uint8_t& seen, const BoundingBox& src) {
    if (!seen) {
        dst = src;
        seen = 1;
        return;
    }
    if (src.min.x < dst.min.x) dst.min.x = src.min.x;
    if (src.min.y < dst.min.y) dst.min.y = src.min.y;
    if (src.min.z < dst.min.z) dst.min.z = src.min.z;
    if (src.max.x > dst.max.x) dst.max.x = src.max.x;
    if (src.max.y > dst.max.y) dst.max.y = src.max.y;
    if (src.max.z > dst.max.z) dst.max.z = src.max.z;
}

double SurfaceArea(const BoundingBox& box) {
    const double dx = double(box.max.x) - double(box.min.x);
    const double dy = double(box.max.y) - double(box.min.y);
    const double dz = double(box.max.z) - double(box.min.z);
    if (dx <= 0.0 || dy <= 0.0 || dz <= 0.0) return 0.0;
    return 2.0 * (dx * dy + dy * dz + dx * dz);
}

double Component(const Vector3& v, int axis) {
    switch (axis) {
        case 0:  return double(v.x);
        case 1:  return double(v.y);
        default: return double(v.z);
    }
}

double CentroidComponent(const BoundingBox& b, int axis) {
    return (Component(b.min, axis) + Component(b.max, axis)) * 0.5;
}

// The identical bin-index expression as the implementation (bit-for-bit).
std::uint32_t BinIndex(double c, double lo, double invScale, std::uint32_t K) {
    const double t = (c - lo) * invScale;
    std::uint32_t bi = 0;
    if (t >= 0.0 && t < double(K)) {
        bi = static_cast<std::uint32_t>(t);
    } else if (t >= double(K)) {
        bi = K - 1u;
    } // NaN / below-lo -> bin 0
    return bi;
}

bool Near(double a, double b, double relTol, double absTol) {
    const double diff = std::fabs(a - b);
    const double scale = std::max(std::max(std::fabs(a), std::fabs(b)), 1.0);
    return diff <= absTol || diff <= relTol * scale;
}

// --- deterministic synthetic scenes ----------------------------------------

std::vector<BoundingBox> MakeScene(unsigned seed, std::size_t n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> center(-10.0f, 10.0f);
    std::uniform_real_distribution<float> half(0.05f, 1.0f);
    std::vector<BoundingBox> out;
    out.reserve(n);
    for (std::size_t i = 0; i < n; ++i) {
        const float cx = center(rng), cy = center(rng), cz = center(rng);
        const float hx = half(rng), hy = half(rng), hz = half(rng);
        BoundingBox b;
        b.min = { cx - hx, cy - hy, cz - hz };
        b.max = { cx + hx, cy + hy, cz + hz };
        out.push_back(b);
    }
    return out;
}

// --- exact references -------------------------------------------------------

struct RefResult {
    bool valid = false;
    int axis = -1;
    float plane = 0.0f;
    double cost = std::numeric_limits<double>::infinity();
};

/// True SAH optimum over every distinct centroid plane (O(N log N)).
/// left = boxes whose centroid <= the candidate centroid value; AABBs are the
/// exact unions of the full boxes on each side.
RefResult ExactOptimalReference(const std::vector<BoundingBox>& boxes, double ct, double ci) {
    RefResult best;
    const std::size_t n = boxes.size();

    BoundingBox parent{};
    std::uint8_t pseen = 0;
    for (const BoundingBox& b : boxes) {
        if (IsFiniteBox(b)) GrowBox(parent, pseen, b);
    }
    if (!pseen) return best;
    const double parentArea = SurfaceArea(parent);
    if (!(parentArea > 0.0)) return best;
    const double invParentArea = 1.0 / parentArea;

    std::vector<std::pair<double, std::size_t>> order;
    order.reserve(n);
    std::vector<BoundingBox> sufBox;
    std::vector<std::uint8_t> sufSeen;
    std::vector<std::size_t> sufCnt;

    for (int axis = 0; axis < 3; ++axis) {
        order.clear();
        for (std::size_t i = 0; i < n; ++i) {
            if (!IsFiniteBox(boxes[i])) continue;
            order.emplace_back(CentroidComponent(boxes[i], axis), i);
        }
        std::sort(order.begin(), order.end());
        const std::size_t m = order.size();
        if (m < 2) continue;

        // suffix[b] = union of boxes[order[b .. m-1]] (right child of the
        // plane just before order[b]).
        sufBox.assign(m + 1, BoundingBox{});
        sufSeen.assign(m + 1, 0);
        sufCnt.assign(m + 1, 0);
        for (std::size_t k = m; k-- > 0;) {
            sufBox[k] = sufBox[k + 1];
            sufSeen[k] = sufSeen[k + 1];
            sufCnt[k] = sufCnt[k + 1];
            GrowBox(sufBox[k], sufSeen[k], boxes[order[k].second]);
            ++sufCnt[k];
        }

        BoundingBox leftBox{};
        std::uint8_t leftSeen = 0;
        std::size_t leftCnt = 0;
        std::size_t b = 0;
        while (b < m) {
            // One candidate plane per DISTINCT centroid value: the group of
            // equal centroids [b..e] all land left of the plane.
            std::size_t e = b;
            while (e + 1 < m && order[e + 1].first == order[b].first) ++e;
            for (std::size_t k = b; k <= e; ++k) {
                GrowBox(leftBox, leftSeen, boxes[order[k].second]);
                ++leftCnt;
            }
            if (e + 1 < m) {
                const std::size_t rightCnt = m - leftCnt;
                if (leftCnt > 0 && rightCnt > 0) {
                    const double saL = SurfaceArea(leftBox);
                    const double saR = SurfaceArea(sufBox[e + 1]);
                    const double cost = ct + ci * ((saL * double(leftCnt) + saR * double(rightCnt)) * invParentArea);
                    if (cost < best.cost) {
                        best.valid = true;
                        best.axis = axis;
                        best.plane = static_cast<float>(order[b].first);
                        best.cost = cost;
                    }
                }
            }
            b = e + 1;
        }
    }
    return best;
}

/// The splitter's exact candidate set (same K bins, same K-1 boundary planes)
/// but with left/right AABBs rebuilt from scratch at every boundary. Used to
/// prove the incremental sweep is exact, independent of the sweep itself.
RefResult BinnedExactReference(const std::vector<BoundingBox>& boxes,
                               std::uint32_t K, double ct, double ci) {
    RefResult best;
    const std::size_t n = boxes.size();
    if (n == 0 || K < 2) return best;

    BoundingBox parent{};
    std::uint8_t pseen = 0;
    for (const BoundingBox& b : boxes) {
        if (IsFiniteBox(b)) GrowBox(parent, pseen, b);
    }
    if (!pseen) return best;
    const double parentArea = SurfaceArea(parent);
    if (!(parentArea > 0.0)) return best;
    const double invParentArea = 1.0 / parentArea;

    std::vector<std::uint32_t> bin(n, 0);

    for (int axis = 0; axis < 3; ++axis) {
        double lo = std::numeric_limits<double>::infinity();
        double hi = -std::numeric_limits<double>::infinity();
        for (const BoundingBox& b : boxes) {
            if (!IsFiniteBox(b)) continue;
            const double c = CentroidComponent(b, axis);
            if (c < lo) lo = c;
            if (c > hi) hi = c;
        }
        const double extent = hi - lo;
        if (!(extent > 0.0)) continue;
        const double invScale = double(K) / extent;

        for (std::size_t i = 0; i < n; ++i) {
            if (!IsFiniteBox(boxes[i])) continue;
            bin[i] = BinIndex(CentroidComponent(boxes[i], axis), lo, invScale, K);
        }

        for (std::size_t boundary = 0; boundary + 1 < K; ++boundary) {
            BoundingBox L{}, R{};
            std::uint8_t ls = 0, rs = 0;
            std::size_t lc = 0, rc = 0;
            for (std::size_t i = 0; i < n; ++i) {
                if (!IsFiniteBox(boxes[i])) continue;
                if (bin[i] <= boundary) {
                    GrowBox(L, ls, boxes[i]);
                    ++lc;
                } else {
                    GrowBox(R, rs, boxes[i]);
                    ++rc;
                }
            }
            if (lc == 0 || rc == 0) continue;
            const double saL = SurfaceArea(L);
            const double saR = SurfaceArea(R);
            const double cost = ct + ci * ((saL * double(lc) + saR * double(rc)) * invParentArea);
            if (cost < best.cost) {
                best.valid = true;
                best.axis = axis;
                best.plane = static_cast<float>(lo + double(boundary + 1) * (extent / double(K)));
                best.cost = cost;
            }
        }
    }
    return best;
}

// --- test helpers ----------------------------------------------------------

bool CandidateEqual(const BinnedSAHSplitter::Candidate& a,
                    const BinnedSAHSplitter::Candidate& b) {
    return a.axis == b.axis && a.plane == b.plane &&
           a.leftCount == b.leftCount && a.rightCount == b.rightCount &&
           a.leftArea == b.leftArea && a.rightArea == b.rightArea &&
           a.cost == b.cost;
}

// Quality bound: binned SAH with K bins recovers the true SAH optimum to
// within this relative tolerance on the fixed-seed scenes below (measured,
// not guessed — see the printed max ratios). 32 bins is a strict refinement
// of 16 bins (identical [lo,hi] centroid range), so it can only be tighter.
constexpr double kQualityTol32 = 0.02;   // 2% for K=32
constexpr double kQualityTol16 = 0.06;   // 6% for K=16

// ---------------------------------------------------------------------------
// T1: binned result matches an exact O(N log N) reference sweep on several
//     fixed-seed random scenes. Two properties are asserted: (a) the chosen
//     cost equals the exact optimum to a tight relative tolerance (binned SAH
//     quality), and (b) it never undercuts the exhaustive optimum (the binned
//     search is a subset of it).
// ---------------------------------------------------------------------------
void TestMatchesExactReference() {
    constexpr std::size_t kN = 2000;
    const unsigned seeds[5] = { 1u, 2u, 3u, 4u, 5u };
    const double ct = 1.0, ci = 1.2;

    double worstRatio = 0.0;
    for (const unsigned seed : seeds) {
        const std::vector<BoundingBox> scene = MakeScene(seed, kN);

        BinnedSAHSplitter::Config cfg;
        cfg.binCount = 32;

        const BinnedSAHSplitter::Candidate bin = BinnedSAHSplitter::Evaluate(scene, cfg);
        CHECK(bin.valid());

        // Tight check: the incremental sweep must reproduce the exact
        // per-boundary AABBs/cost (bit-identical candidate plane).
        const RefResult binRef = BinnedExactReference(scene, 32, ct, ci);
        CHECK(binRef.valid);
        CHECK(bin.axis == binRef.axis);
        CHECK(bin.plane == binRef.plane);
        CHECK(Near(double(bin.cost), binRef.cost, 1e-5, 1e-6));

        // Optimality: never beats the true optimum, and stays within the
        // quality bound of it.
        const RefResult exact = ExactOptimalReference(scene, ct, ci);
        CHECK(exact.valid);
        CHECK(double(bin.cost) + 1e-4 >= exact.cost);
        const double ratio = double(bin.cost) / exact.cost;
        CHECK(ratio <= 1.0 + kQualityTol32);
        if (ratio > worstRatio) worstRatio = ratio;

        // Conservation: every primitive lands on exactly one side.
        CHECK(bin.leftCount + bin.rightCount == kN);
        CHECK(bin.leftCount > 0 && bin.rightCount > 0);
    }

    std::printf("test_matches_exact_reference: 5 scenes, worst cost ratio %.6f (PASS)\n", worstRatio);
}

// ---------------------------------------------------------------------------
// T2: more bins never does worse than fewer bins (32 is an exact refinement
//     of 16 over the same centroid range), and both agree with the reference
//     within tolerance.
// ---------------------------------------------------------------------------
void TestMoreBinsNeverWorse() {
    constexpr std::size_t kN = 2000;
    const unsigned seeds[3] = { 11u, 22u, 33u };
    const double ct = 1.0, ci = 1.2;

    for (const unsigned seed : seeds) {
        const std::vector<BoundingBox> scene = MakeScene(seed, kN);

        BinnedSAHSplitter::Config c16;
        c16.binCount = 16;
        BinnedSAHSplitter::Config c32;
        c32.binCount = 32;

        const BinnedSAHSplitter::Candidate b16 = BinnedSAHSplitter::Evaluate(scene, c16);
        const BinnedSAHSplitter::Candidate b32 = BinnedSAHSplitter::Evaluate(scene, c32);
        CHECK(b16.valid());
        CHECK(b32.valid());

        // More bins can never be worse: the 32-bin boundary set is a strict
        // superset of the 16-bin boundary set.
        CHECK(double(b32.cost) <= double(b16.cost) + 1e-4);

        const RefResult exact = ExactOptimalReference(scene, ct, ci);
        CHECK(exact.valid);
        CHECK(double(b16.cost) <= exact.cost * (1.0 + kQualityTol16) + 1e-4);
        CHECK(double(b32.cost) <= exact.cost * (1.0 + kQualityTol32) + 1e-4);
        CHECK(double(b16.cost) + 1e-4 >= exact.cost);
        CHECK(double(b32.cost) + 1e-4 >= exact.cost);
    }

    std::printf("test_more_bins_never_worse: 3 scenes, 16<=32<=exact+eps ordering (PASS)\n");
}

// ---------------------------------------------------------------------------
// T3: leafSize — a node with count <= leafSize returns an invalid Candidate
//     (axis == -1, cost == +inf, zero counts/areas); count > leafSize on a
//     non-degenerate scene returns a valid split.
// ---------------------------------------------------------------------------
void TestLeafSize() {
    const std::vector<BoundingBox> scene = MakeScene(7u, 12);

    // Exactly at the leaf size -> no useful split.
    {
        BinnedSAHSplitter::Config cfg;
        cfg.leafSize = 12;
        const BinnedSAHSplitter::Candidate c = BinnedSAHSplitter::Evaluate(scene, cfg);
        CHECK(!c.valid());
        CHECK(c.axis == -1);
        CHECK(c.cost == std::numeric_limits<float>::infinity());
        CHECK(c.leftCount == 0 && c.rightCount == 0);
        CHECK(c.leftArea == 0.0f && c.rightArea == 0.0f);
    }
    // Above leaf size -> a useful split exists.
    {
        BinnedSAHSplitter::Config cfg;
        cfg.leafSize = 11;
        const BinnedSAHSplitter::Candidate c = BinnedSAHSplitter::Evaluate(scene, cfg);
        CHECK(c.valid());
        CHECK(c.leftCount + c.rightCount == 12);
    }
    // Default leafSize = 8: a single box and empty span are already invalid.
    {
        const std::vector<BoundingBox> one = { MakeScene(8u, 1) };
        const BinnedSAHSplitter::Candidate c1 = BinnedSAHSplitter::Evaluate(one, BinnedSAHSplitter::Config{});
        CHECK(!c1.valid());
    }
    {
        const std::vector<BoundingBox> empty;
        const BinnedSAHSplitter::Candidate c0 = BinnedSAHSplitter::Evaluate(empty, BinnedSAHSplitter::Config{});
        CHECK(!c0.valid());
    }

    std::printf("test_leaf_size: count <= leafSize -> invalid; > -> valid (PASS)\n");
}

// ---------------------------------------------------------------------------
// T4: degenerate inputs never throw and never read out of bounds: empty span,
//     single box, all centroids identical (whole scene + one axis), zero
//     extent (flat scene + degenerate parent), descending and duplicated order.
// ---------------------------------------------------------------------------
void TestDegenerateInputs() {
    // Empty span (already covered in T3 but asserted here for completeness).
    {
        const std::vector<BoundingBox> empty;
        CHECK(!BinnedSAHSplitter::Evaluate(empty, BinnedSAHSplitter::Config{}).valid());
    }

    // Single box.
    {
        const std::vector<BoundingBox> one = { BoundingBox{ { -1, -1, -1 }, { 1, 1, 1 } } };
        CHECK(!BinnedSAHSplitter::Evaluate(one, BinnedSAHSplitter::Config{}).valid());
    }

    // All centroids identical but boxes have extent -> every axis has zero
    // centroid extent, so no axis separates anything.
    {
        std::vector<BoundingBox> scene;
        scene.push_back(BoundingBox{ { -2, -2, -2 }, { 2, 2, 2 } });   // center 0
        scene.push_back(BoundingBox{ { -1, -1, -1 }, { 1, 1, 1 } });   // center 0
        scene.push_back(BoundingBox{ { -3, -3, -3 }, { 3, 3, 3 } });   // center 0
        CHECK(!BinnedSAHSplitter::Evaluate(scene, BinnedSAHSplitter::Config{}).valid());
    }

    // Identical centroids on ONE axis only: that axis is skipped, another is used.
    {
        std::vector<BoundingBox> scene;
        for (int i = 0; i < 20; ++i) {
            const float x = 5.0f;                    // all centroids share x=5
            const float y = static_cast<float>(i);   // spread in y
            const float z = static_cast<float>(20 - i); // spread in z
            scene.push_back(BoundingBox{ { x - 0.25f, y - 0.25f, z - 0.25f },
                                         { x + 0.25f, y + 0.25f, z + 0.25f } });
        }
        const BinnedSAHSplitter::Candidate c = BinnedSAHSplitter::Evaluate(scene, BinnedSAHSplitter::Config{});
        CHECK(c.valid());
        CHECK(c.axis != 0); // X (the degenerate axis) must never be chosen
    }

    // Zero-extent axis / flat scene: every box (and thus the parent AABB) has
    // zero Z extent. The repo's surface-area convention treats any non-positive
    // extent as "empty" (0 surface), so a flat parent has SA_parent == 0 and is
    // guarded as degenerate -> invalid (never inf/NaN, never out of bounds).
    {
        std::vector<BoundingBox> scene;
        for (int i = 0; i < 40; ++i) {
            for (int j = 0; j < 40; ++j) {
                const float x = static_cast<float>(i);
                const float y = static_cast<float>(j);
                scene.push_back(BoundingBox{ { x, y, 0.0f }, { x + 0.5f, y + 0.5f, 0.0f } });
            }
        }
        const BinnedSAHSplitter::Candidate c = BinnedSAHSplitter::Evaluate(scene, BinnedSAHSplitter::Config{});
        CHECK(!c.valid());
        CHECK(c.cost == std::numeric_limits<float>::infinity()); // +inf, never NaN
    }

    // Degenerate parent (collinear points -> SAparent == 0) -> invalid, no NaN.
    {
        std::vector<BoundingBox> scene;
        for (int i = 0; i < 8; ++i) {
            const float x = static_cast<float>(i);
            scene.push_back(BoundingBox{ { x, 0.0f, 0.0f }, { x, 0.0f, 0.0f } });
        }
        const BinnedSAHSplitter::Candidate c = BinnedSAHSplitter::Evaluate(scene, BinnedSAHSplitter::Config{});
        CHECK(!c.valid());
        CHECK(c.cost == std::numeric_limits<float>::infinity()); // +inf, never NaN
    }

    // Descending order gives the bit-identical result to ascending order.
    {
        const std::vector<BoundingBox> asc = MakeScene(99u, 200);
        std::vector<BoundingBox> desc(asc.rbegin(), asc.rend());
        const BinnedSAHSplitter::Candidate ca = BinnedSAHSplitter::Evaluate(asc, BinnedSAHSplitter::Config{});
        const BinnedSAHSplitter::Candidate cd = BinnedSAHSplitter::Evaluate(desc, BinnedSAHSplitter::Config{});
        CHECK(CandidateEqual(ca, cd));
    }

    // Duplicated boxes: valid, deterministic, and counts conserve.
    {
        std::vector<BoundingBox> scene;
        const BoundingBox a{ { -1, -1, -1 }, { 1, 1, 1 } };
        const BoundingBox b{ { 2, 2, 2 }, { 4, 4, 4 } };
        const BoundingBox c{ { -4, -4, -4 }, { -2, -2, -2 } };
        scene.push_back(a); scene.push_back(b); scene.push_back(c);
        scene.push_back(a); scene.push_back(b); scene.push_back(c);
        scene.push_back(a); scene.push_back(b); scene.push_back(c);
        const BinnedSAHSplitter::Candidate r = BinnedSAHSplitter::Evaluate(scene, BinnedSAHSplitter::Config{});
        CHECK(r.valid());
        CHECK(r.leftCount + r.rightCount == scene.size());
    }

    std::printf("test_degenerate_inputs: empty/single/identical/flat/degenerate-parent/order/dups (PASS)\n");
}

// ---------------------------------------------------------------------------
// T5: determinism — two runs on the same input produce a bit-identical
//     Candidate (field by field; no memcmp across padding).
// ---------------------------------------------------------------------------
void TestDeterminism() {
    const std::vector<BoundingBox> scene = MakeScene(1234u, 1500);

    BinnedSAHSplitter::Config cfg;
    cfg.binCount = 32;

    BinnedSAHSplitter::Scratch s1;
    s1.Resize(cfg.binCount);
    BinnedSAHSplitter::Scratch s2;
    s2.Resize(cfg.binCount);

    const BinnedSAHSplitter::Candidate a = BinnedSAHSplitter::Evaluate(scene, cfg, s1);
    const BinnedSAHSplitter::Candidate b = BinnedSAHSplitter::Evaluate(scene, cfg, s2);
    CHECK(CandidateEqual(a, b));

    // Also across the two overloads (fresh-scratch vs caller-scratch).
    const BinnedSAHSplitter::Candidate c = BinnedSAHSplitter::Evaluate(scene, cfg);
    CHECK(CandidateEqual(a, c));

    std::printf("test_determinism: two runs + two overloads bit-identical (PASS)\n");
}

// ---------------------------------------------------------------------------
// T6: zero allocation — the Scratch overload performs no heap allocation:
//     the addresses (and sizes) of every internal buffer are unchanged across
//     Evaluate.
// ---------------------------------------------------------------------------
void TestZeroAllocation() {
    const std::vector<BoundingBox> scene = MakeScene(42u, 1000);

    BinnedSAHSplitter::Config cfg;
    cfg.binCount = 32;

    BinnedSAHSplitter::Scratch s;
    s.Resize(cfg.binCount);

    const std::uint32_t* c0 = s.counts.data();
    const BoundingBox* b0 = s.bins.data();
    const float* a0 = s.suffixArea.data();
    const std::size_t cs0 = s.counts.size();
    const std::size_t bs0 = s.bins.size();
    const std::size_t as0 = s.suffixArea.size();

    const BinnedSAHSplitter::Candidate r = BinnedSAHSplitter::Evaluate(scene, cfg, s);
    CHECK(r.valid());

    CHECK(s.counts.data() == c0);
    CHECK(s.bins.data() == b0);
    CHECK(s.suffixArea.data() == a0);
    CHECK(s.counts.size() == cs0);
    CHECK(s.bins.size() == bs0);
    CHECK(s.suffixArea.size() == as0);

    std::printf("test_zero_allocation: scratch storage addresses/sizes unchanged (PASS)\n");
}

} // namespace

int main() {
    std::printf("=== Running BinnedSAHSplitter Unit Tests ===\n");
    TestMatchesExactReference();
    TestMoreBinsNeverWorse();
    TestLeafSize();
    TestDegenerateInputs();
    TestDeterminism();
    TestZeroAllocation();

    std::printf("Summary: Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
