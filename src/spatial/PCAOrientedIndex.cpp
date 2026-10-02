// PCA-median oriented partitioner — todo `pca-oriented-partitioner`
// (plan .ignore/implementation/plan_pca_oriented_partitioner.md, stages 1-2).
//
// Sub-task mapping:
//   `covariance-eigen-solver`      -> CentroidCovariance + SymmetricEigen3 below
//                                     (self-contained cyclic Jacobi, no Eigen),
//                                     with the lambda1 ~= lambda2 fallback to
//                                     the largest-extent axis and the 0/1/2/identical/
//                                     collinear/coplanar degeneracy guards.
//   `oriented-halfspace-split`     -> std::nth_element on the projected
//                                     centroids (median, not n*pBar).
//   `recursive-node-builder`       -> RebuildTree: preallocated node pool of
//                                     ids, config-driven termination, child
//                                     AABBs unioned from the child's OWN
//                                     primitives only.
//   `oriented-frustum-traversal`   -> Query: node-level Frustum::Intersects
//                                     prune, exact per-object test at leaves.
//   `pca-spatial-index-adapter`    -> the SpatialIndex/IConfigurable wiring in
//                                     this file + tests/spatial/test_pca_oriented_index.cpp.
//
// `ray-traversal-variant` (stretch) is deliberately NOT implemented: a
// FlatBVH-compatible ray view is exactly what SplitConstrainedBuilder +
// TraversalKernel already own for triangle data, and a second copy of that
// builder inside this index would fork the SAH machinery for no independent
// measurement gain.

#include "nosp/spatial/PCAOrientedIndex.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace nosp::spatial {
namespace {

/// Depth ceiling (PartitionConfigSchema::kMaxMaxDepth). Both the builder and
/// the traversal stacks are sized from it, which is what makes their
/// overflow bounds provable rather than hopeful.
constexpr std::size_t kMaxTreeDepth = 64;

/// One frame of the iterative builder. Root depth is 1 (so depth <= maxDepth
/// reads naturally against the config field).
struct BuildFrame {
    std::uint32_t node;
    std::uint32_t begin; ///< range start into primIndices_
    std::uint32_t end;   ///< range end (exclusive)
    std::uint32_t depth;
};

/// Stack slack. Popping an internal frame pushes two children (net +1) and
/// popping a leaf pushes none (net -1), so a descent to depth d leaves
/// exactly d entries — sp <= kMaxTreeDepth. The +2 absorbs a future change
/// to the depth convention instead of silently overflowing the array.
constexpr std::size_t kStackSlack = 2;

/// Eigen-gap ambiguity threshold (todo `covariance-eigen-solver`): when
/// lambda2 sits within 0.1% of lambda1 the leading eigenvector is
/// noise-driven — exactly-equal eigenvalues admit ANY axis in their span, so
/// "the principal direction" does not actually exist as a stable fact about
/// the data. We then fall back to the largest-extent axis of the node's
/// centroid AABB: deterministic, axis-aligned, and directly comparable to the
/// KD-style baselines this index benchmarks against. Using |lambda1| on the
/// right-hand side folds the all-identical-points case (lambda1 = lambda2 = 0)
/// into the same test instead of needing a special branch.
constexpr double kAmbiguousEigenGapRatio = 1e-3;

/// Hard cap on cyclic Jacobi sweeps. 3x3 converges quadratically and
/// normally exits via the tolerance long before this; the cap exists so the
/// iteration count is bounded a priori. Input is a pure function of the
/// scene, so the whole solve is deterministic — no randomness anywhere.
constexpr int kMaxJacobiSweeps = 8;

[[nodiscard]] Vector3 Centroid(const BoundingBox& box) noexcept {
    return { (box.min.x + box.max.x) * 0.5f,
             (box.min.y + box.max.y) * 0.5f,
             (box.min.z + box.max.z) * 0.5f };
}

/// Tight union of the boxes referenced by prims[begin, end): the conservative
/// child AABB covering ONLY this node's primitives (todo `recursive-node-builder`).
/// Caller invariant: end > begin — guaranteed because a split only happens
/// when count > bucketSize >= 1 and the median index lands strictly inside.
[[nodiscard]] BoundingBox UnionRange(const std::vector<BoundingBox>& boxes,
                                     const std::vector<std::uint32_t>& prims,
                                     std::uint32_t begin, std::uint32_t end) {
    BoundingBox box = boxes[prims[begin]];
    for (std::uint32_t i = begin + 1; i < end; ++i) {
        const BoundingBox& b = boxes[prims[i]];
        box.min.x = std::min(box.min.x, b.min.x);
        box.min.y = std::min(box.min.y, b.min.y);
        box.min.z = std::min(box.min.z, b.min.z);
        box.max.x = std::max(box.max.x, b.max.x);
        box.max.y = std::max(box.max.y, b.max.y);
        box.max.z = std::max(box.max.z, b.max.z);
    }
    return box;
}

/// Self-contained symmetric 3x3 eigen-solver (todo `covariance-eigen-solver`):
/// cyclic Jacobi rotations, eigenvalues returned descending, eigenvectors as
/// the COLUMNS of evec (unit length, sign-canonical only insofar as the
/// rotations are — sign never matters to a median split).
///
/// Jacobi over the closed-form analytic solution on purpose: the rotation
/// form has no branch/trig/cbrt blowup paths, degrades gracefully when the
/// input carries NaNs, and its exit (fixed sweep cap + scale-relative
/// tolerance) is a pure function of the input matrix — deterministic
/// iteration, no randomness.
void SymmetricEigen3(double a[3][3], double eval[3], double evec[3][3]) {
    double v[3][3] = { { 1.0, 0.0, 0.0 }, { 0.0, 1.0, 0.0 }, { 0.0, 0.0, 1.0 } };

    double scale = 0.0;
    for (int r = 0; r < 3; ++r) {
        for (int c = 0; c < 3; ++c) scale = std::max(scale, std::abs(a[r][c]));
    }

    for (int sweep = 0; sweep < kMaxJacobiSweeps; ++sweep) {
        const double off = std::abs(a[0][1]) + std::abs(a[0][2]) + std::abs(a[1][2]);
        // Scale-relative exit: meaningful for the all-zero covariance of a
        // single/identical-points node (0 <= 0 holds), meaningless as an
        // absolute epsilon for wildly different scene scales.
        if (off <= 1e-15 * scale) break;

        static constexpr int kPairs[3][2] = { { 0, 1 }, { 0, 2 }, { 1, 2 } };
        for (const auto& pair : kPairs) {
            const int p = pair[0];
            const int q = pair[1];
            // Converged pair guard; also the escape hatch for the zero matrix
            // (scale == 0), where tau below would be 0/0.
            if (!(std::abs(a[p][q]) > 1e-16 * scale)) continue;

            const double tau = (a[q][q] - a[p][p]) / (2.0 * a[p][q]);
            const double mag = std::abs(tau);
            const double t = (tau >= 0.0 ? 1.0 : -1.0) / (mag + std::sqrt(mag * mag + 1.0));
            const double c = 1.0 / std::sqrt(t * t + 1.0);
            const double s = t * c;

            for (int i = 0; i < 3; ++i) {
                if (i == p || i == q) continue;
                const double aip = a[i][p];
                const double aiq = a[i][q];
                a[i][p] = a[p][i] = c * aip - s * aiq;
                a[i][q] = a[q][i] = s * aip + c * aiq;
            }
            const double apq = a[p][q];
            a[p][p] -= t * apq; // exact-zeroing identity: A'[p][q] becomes 0
            a[q][q] += t * apq;
            a[p][q] = a[q][p] = 0.0;

            for (int i = 0; i < 3; ++i) { // V <- V * J (columns rotate)
                const double vip = v[i][p];
                const double viq = v[i][q];
                v[i][p] = c * vip - s * viq;
                v[i][q] = s * vip + c * viq;
            }
        }
    }

    // Descending sort of the three eigenpairs. Insertion with a strict <
    // keeps exact ties in place, so the output is a pure function of the
    // input matrix (the fallback test compares eval[0] vs eval[1]).
    const double diag[3] = { a[0][0], a[1][1], a[2][2] };
    int order[3] = { 0, 1, 2 };
    for (int i = 1; i < 3; ++i) {
        const int key = order[i];
        int j = i;
        while (j > 0 && diag[order[j - 1]] < diag[key]) {
            order[j] = order[j - 1];
            --j;
        }
        order[j] = key;
    }
    for (int k = 0; k < 3; ++k) {
        eval[k] = diag[order[k]];
        for (int r = 0; r < 3; ++r) evec[r][k] = v[r][order[k]];
    }
}

/// World axis (0/1/2) most aligned with \p direction; strict comparisons
/// keep the lowest index on ties so Node::axis stays a pure function of the
/// split (the structure tests and any log comparison rely on that).
[[nodiscard]] std::uint8_t DominantComponent(Vector3 direction) noexcept {
    std::uint8_t best = 0;
    float bestMag = std::abs(direction.x);
    const float magY = std::abs(direction.y);
    const float magZ = std::abs(direction.z);
    if (magY > bestMag) { best = 1; bestMag = magY; }
    if (magZ > bestMag) { best = 2; }
    return best;
}

} // namespace

PCAOrientedIndex::PCAOrientedIndex() = default;

PCAOrientedIndex::PCAOrientedIndex(const PartitionConfig& cfg) : config_(cfg) {}

void PCAOrientedIndex::Build(std::span<const BoundingBox> objects) {
    boxes_.assign(objects.begin(), objects.end());
    RebuildTree();
}

void PCAOrientedIndex::Update(std::size_t id, const BoundingBox& bounds) {
    // Out-of-range ids are ignored, never treated as inserts: the index is
    // built over a fixed object set (same contract as the BruteForce oracle,
    // so parity survives unknown-id updates).
    if (id >= boxes_.size()) return;

    boxes_[id] = bounds;
    // Rebuild-ON-UPDATE, performed eagerly HERE: Query() is const and must
    // perform zero heap allocations after warm-up, so there is no legal place
    // to repair the tree lazily — see the class documentation.
    RebuildTree();
}

void PCAOrientedIndex::Configure(const PartitionConfig& config) {
    config_ = config;
    // Same eager policy as Update: once objects exist, the tree and
    // Stats() must describe config_, not the config that happened to be
    // active when Build ran.
    if (!boxes_.empty()) RebuildTree();
}

PartitionConfig PCAOrientedIndex::GetConfig() const {
    return config_;
}

void PCAOrientedIndex::RebuildTree() {
    nodes_.clear();
    primIndices_.clear();
    visibleScratch_.clear();
    stats_ = BuildStats{};

    const std::size_t objectCount = boxes_.size();
    if (objectCount == 0) {
        // Swap-with-empty really releases the buffers (shrink_to_fit is a
        // non-binding request), so an emptied index reports
        // MemoryUsage() == 0 the way the suite's memory-accounting test
        // expects of every backend.
        std::vector<Node>().swap(nodes_);
        std::vector<std::uint32_t>().swap(primIndices_);
        std::vector<BoundingBox>().swap(boxes_);
        std::vector<std::size_t>().swap(visibleScratch_);
        return;
    }

    // Defensive clamps: PartitionConfigSchema documents the valid ranges but
    // Validate() is advisory, and degenerate configs must not throw or hang.
    // bucketSize 0 would let count == 1 "split" into [b,b) + [b,e) — no
    // progress, infinite loop; maxDepth 0 would defeat the ceiling entirely.
    const std::size_t bucketSize = std::max<std::size_t>(config_.bucketSize, 1);
    const std::size_t maxDepth = std::clamp<std::size_t>(config_.maxDepth, 1, kMaxTreeDepth);

    primIndices_.resize(objectCount);
    for (std::size_t i = 0; i < objectCount; ++i) {
        primIndices_[i] = static_cast<std::uint32_t>(i);
    }
    visibleScratch_.reserve(objectCount);
    // <= 2N - 1 nodes for N leaves, which also pins the buffer so parent
    // references and child ids stay stable across the whole build.
    nodes_.reserve(objectCount * 2);
    nodes_.push_back(Node{ UnionRange(boxes_, primIndices_, 0,
                                      static_cast<std::uint32_t>(objectCount)),
                           0, 0, 0 });

    // ONE projection buffer for the whole build (the "no per-node heap
    // allocation mid-build" rule). Indexed by GLOBAL primitive id, so a
    // node's fill stays valid while nth_element permutes that node's range.
    std::vector<float> projection(objectCount);

    std::array<BuildFrame, kMaxTreeDepth + kStackSlack> stack{};
    std::uint32_t sp = 0;
    stack[sp++] = BuildFrame{ 0, 0, static_cast<std::uint32_t>(objectCount), 1 };

    while (sp > 0) {
        const BuildFrame frame = stack[--sp];
        const std::size_t count = static_cast<std::size_t>(frame.end - frame.begin);
        stats_.maxDepthReached =
            std::max(stats_.maxDepthReached, static_cast<std::size_t>(frame.depth));

        // Termination rule: fits in a bucket, or the depth ceiling is hit.
        // The depth ceiling is the ONLY way a leaf can exceed bucketSize —
        // the structure test asserts exactly this disjunction.
        if (count <= bucketSize || frame.depth >= maxDepth) {
            Node& leaf = nodes_[frame.node];
            leaf.childOrFirst = frame.begin;
            leaf.count = static_cast<std::uint32_t>(count);
            ++stats_.leafCount;
            stats_.objectsPerLeafMax = std::max(stats_.objectsPerLeafMax, count);
            continue;
        }

        // --- covariance-eigen-solver -------------------------------------
        // Pass 1: mean of this node's primitive centroids + the centroid
        // AABB (extent feeds the ambiguity fallback). Doubles throughout:
        // float covariance would drown the tiny eigenvalues the lambda1 vs
        // lambda2 comparison depends on.
        double sum[3] = { 0.0, 0.0, 0.0 };
        float extMin[3];
        float extMax[3];
        {
            const Vector3 first = Centroid(boxes_[primIndices_[frame.begin]]);
            extMin[0] = extMax[0] = first.x;
            extMin[1] = extMax[1] = first.y;
            extMin[2] = extMax[2] = first.z;
        }
        for (std::uint32_t i = frame.begin; i < frame.end; ++i) {
            const Vector3 c = Centroid(boxes_[primIndices_[i]]);
            const float cx[3] = { c.x, c.y, c.z };
            for (int k = 0; k < 3; ++k) {
                sum[k] += static_cast<double>(cx[k]);
                extMin[k] = std::min(extMin[k], cx[k]);
                extMax[k] = std::max(extMax[k], cx[k]);
            }
        }
        const double invCount = 1.0 / static_cast<double>(count);
        const double mean[3] = { sum[0] * invCount, sum[1] * invCount, sum[2] * invCount };

        // Pass 2: C = (1/N) * sum (p - pBar)(p - pBar)^T (symmetric half).
        double s00 = 0.0, s01 = 0.0, s02 = 0.0, s11 = 0.0, s12 = 0.0, s22 = 0.0;
        for (std::uint32_t i = frame.begin; i < frame.end; ++i) {
            const Vector3 c = Centroid(boxes_[primIndices_[i]]);
            const double d0 = static_cast<double>(c.x) - mean[0];
            const double d1 = static_cast<double>(c.y) - mean[1];
            const double d2 = static_cast<double>(c.z) - mean[2];
            s00 += d0 * d0; s01 += d0 * d1; s02 += d0 * d2;
            s11 += d1 * d1; s12 += d1 * d2; s22 += d2 * d2;
        }
        double cov[3][3] = {
            { s00 * invCount, s01 * invCount, s02 * invCount },
            { s01 * invCount, s11 * invCount, s12 * invCount },
            { s02 * invCount, s12 * invCount, s22 * invCount },
        };

        double eval[3];
        double evec[3][3];
        SymmetricEigen3(cov, eval, evec);

        Vector3 direction;
        std::uint8_t nodeAxis = 0;
        const double gap = eval[0] - eval[1];
        if (gap <= kAmbiguousEigenGapRatio * std::abs(eval[0])) {
            // Ambiguous orientation -> largest-extent axis fallback.
            ++stats_.degenerateAxisFallbacks;
            const float ext[3] = { extMax[0] - extMin[0],
                                   extMax[1] - extMin[1],
                                   extMax[2] - extMin[2] };
            nodeAxis = 0;
            if (ext[1] > ext[nodeAxis]) nodeAxis = 1;
            if (ext[2] > ext[nodeAxis]) nodeAxis = 2;
            direction = { (nodeAxis == 0) ? 1.0f : 0.0f,
                          (nodeAxis == 1) ? 1.0f : 0.0f,
                          (nodeAxis == 2) ? 1.0f : 0.0f };
        } else {
            direction = { static_cast<float>(evec[0][0]),
                          static_cast<float>(evec[1][0]),
                          static_cast<float>(evec[2][0]) };
            nodeAxis = DominantComponent(direction);
        }

        // --- oriented-halfspace-split ------------------------------------
        for (std::uint32_t i = frame.begin; i < frame.end; ++i) {
            const std::uint32_t prim = primIndices_[i];
            const Vector3 c = Centroid(boxes_[prim]);
            float p = direction.x * c.x + direction.y * c.y + direction.z * c.z;
            // Non-finite boxes yield non-finite projections, and a single NaN
            // would violate nth_element's strict-weak-ordering precondition
            // (undefined behaviour). Folding NaN to 0 keeps the build total;
            // note that parity with the oracle is NOT claimed for non-finite
            // boxes — their node unions cannot be trusted either.
            if (!(p == p)) p = 0.0f;
            projection[prim] = p;
        }
        // Median position (not n*pBar): nth_element guarantees both sides
        // hold ~count/2 primitives regardless of how skewed the projected
        // distribution is. mid lies strictly inside (begin, end) because
        // count > bucketSize >= 1 here, so every split makes progress.
        const std::uint32_t mid =
            frame.begin + static_cast<std::uint32_t>(count / 2);
        std::nth_element(primIndices_.begin() + frame.begin,
                         primIndices_.begin() + mid,
                         primIndices_.begin() + frame.end,
                         [&projection](std::uint32_t a, std::uint32_t b) {
                             return projection[a] < projection[b];
                         });

        // Conservative child AABBs: each covers only its own half of the
        // node's primitives, so child unions refine the parent exactly
        // (no loose bounds, no spatial splits, no duplicated references).
        const BoundingBox leftBox =
            UnionRange(boxes_, primIndices_, frame.begin, mid);
        const BoundingBox rightBox =
            UnionRange(boxes_, primIndices_, mid, frame.end);

        const std::uint32_t leftId = static_cast<std::uint32_t>(nodes_.size());
        nodes_.push_back(Node{ leftBox, 0, 0, 0 });
        nodes_.push_back(Node{ rightBox, 0, 0, 0 });
        // Reference taken AFTER the pushes: a (defensive) reallocation would
        // dangle a reference captured earlier.
        Node& parent = nodes_[frame.node];
        parent.childOrFirst = leftId;
        parent.axis = nodeAxis;

        // Right pushed first so the left subtree pops first: deterministic
        // preorder-ish construction order for identical inputs.
        stack[sp++] = BuildFrame{ leftId + 1, mid, frame.end,
                                  frame.depth + 1 };
        stack[sp++] = BuildFrame{ leftId, frame.begin, mid, frame.depth + 1 };
    }

    stats_.nodeCount = nodes_.size();
}

void PCAOrientedIndex::Query(const Frustum& frustum,
                             std::vector<std::size_t>& visibleOutput) const {
    // Replace semantics (suite contract): clear() keeps the caller's
    // capacity, so this never allocates.
    visibleOutput.clear();
    visibleScratch_.clear();
    if (nodes_.empty()) return;

    // Fixed-size traversal stack (`oriented-frustum-traversal`): same
    // net-push accounting as the builder — internal pops grow the stack by
    // net +1, leaves shrink it — so sp <= tree depth <= maxDepth <= 64,
    // strictly inside kMaxTreeDepth + kStackSlack entries.
    std::array<std::uint32_t, kMaxTreeDepth + kStackSlack> stack{};
    std::uint32_t sp = 0;
    stack[sp++] = 0;

    while (sp > 0) {
        const Node& node = nodes_[stack[--sp]];

        // Node-level prune: the node box is the union of its whole subtree,
        // so rejecting it rejects every primitive below it in one test.
        if (!frustum.Intersects(node.box)) continue;

        if (node.count == 0) {
            // Internal: push right first so the left child pops first.
            stack[sp++] = node.childOrFirst + 1;
            stack[sp++] = node.childOrFirst;
        } else {
            // Leaf: exact per-object test — the prune is conservative, the
            // leaf test is authoritative, which is what keeps output
            // identical to the BruteForce oracle.
            for (std::uint32_t k = 0; k < node.count; ++k) {
                const std::uint32_t id = primIndices_[node.childOrFirst + k];
                if (frustum.Intersects(boxes_[id])) visibleScratch_.push_back(id);
            }
        }
    }

    // Sort on the reserved member vector (std::sort does not allocate),
    // then hand the ascending id list to the caller. Each object lives in
    // exactly one leaf, so there are no duplicates to remove.
    std::sort(visibleScratch_.begin(), visibleScratch_.end());
    visibleOutput.assign(visibleScratch_.begin(), visibleScratch_.end());
}

std::size_t PCAOrientedIndex::MemoryUsage() const {
    // Reserved capacity of every persistent member: the pool, the id ranges,
    // the authoritative box set, and the Query scratch.
    return nodes_.capacity() * sizeof(Node) +
           primIndices_.capacity() * sizeof(std::uint32_t) +
           boxes_.capacity() * sizeof(BoundingBox) +
           visibleScratch_.capacity() * sizeof(std::size_t);
}

const char* PCAOrientedIndex::Name() const noexcept {
    // Static storage (string literal), and it carries the suite's
    // documented update-semantics tag plus the split policy, as required by
    // the pca-spatial-index-adapter sub-task.
    return "PCAOrientedIndex (PCA median split, rebuild-on-update)";
}

} // namespace nosp::spatial
