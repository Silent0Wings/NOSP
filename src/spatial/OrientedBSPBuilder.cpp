// OrientedBSPBuilder -- todo `oriented-bsp-builder`, Stages 1 and 2
// (header carries the guarantees and the Q1-Q7 decisions).
//
// Sub-task mapping (plan_oriented_bsp_builder.md, Stage 2):
//   parameter-sanitizer      -> SanitizeSplitParams (G1)
//   fixed-node-pool          -> OrientedNodePoolCapacity + the fixed nodes_ pool
//   empty-child-recovery     -> RebuildTree: predicted partition, min-ratio check,
//                               median fallback (G2)
//   bsp-vs-obvh-mode         -> Build(mode): Bsp rejected, Obvh only
//   conservative bounds      -> UnionRange over each node's own primitives (G4)
//   traversal                -> Query: PCAOrientedIndex traversal

#include "nosp/spatial/OrientedBSPBuilder.hpp"
#include "nosp/math/Geometry.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <vector>

namespace nosp::spatial {
namespace {

/// Depth ceiling (PartitionConfigSchema::kMaxMaxDepth). The build stack and the
/// query stack are sized from it, so their overflow bounds are provable.
constexpr std::size_t kMaxTreeDepth = 64;

/// Stack slack: a split pops one frame and pushes two (net +1), a leaf pops one
/// (net -1), so the stack never holds more than depth + 1 frames. The +2 covers
/// a future change of depth convention.
constexpr std::size_t kStackSlack = 2;

constexpr float kDefaultStopThreshold = 0.5f;
constexpr float kMaxMinChildRatio = 0.5f;

/// A normal whose largest component is below this is treated as zero. This is
/// the same magnitude floor as NormalizeSafe's |n|^2 < 1e-12 test (|n| ~ 1e-6).
constexpr float kMinNormalMaxComponent = 1e-6f;

/// One frame of the iterative builder (root depth is 1).
struct BuildFrame {
    std::uint32_t node;
    std::uint32_t begin; ///< range start into primIndices_
    std::uint32_t end;   ///< range end, exclusive
    std::uint32_t depth;
};

[[nodiscard]] Vector3 AxisVector(std::uint8_t axis) noexcept {
    return { axis == 0 ? 1.0f : 0.0f,
             axis == 1 ? 1.0f : 0.0f,
             axis == 2 ? 1.0f : 0.0f };
}

/// World axis with the largest box extent; ties keep the lowest index. A NaN
/// extent compares false and leaves the choice at axis 0 (deterministic).
[[nodiscard]] std::uint8_t DominantAxisOfExtent(const BoundingBox& box) noexcept {
    const float ex = box.max.x - box.min.x;
    const float ey = box.max.y - box.min.y;
    const float ez = box.max.z - box.min.z;
    std::uint8_t best = 0;
    float bestExtent = ex;
    if (ey > bestExtent) { best = 1; bestExtent = ey; }
    if (ez > bestExtent) { best = 2; }
    return best;
}

/// World axis most aligned with \p v (ties keep the lowest index).
[[nodiscard]] std::uint8_t DominantComponent(const Vector3& v) noexcept {
    std::uint8_t best = 0;
    float bestMag = std::abs(v.x);
    const float magY = std::abs(v.y);
    const float magZ = std::abs(v.z);
    if (magY > bestMag) { best = 1; bestMag = magY; }
    if (magZ > bestMag) { best = 2; }
    return best;
}

/// Minimum primitives each child must hold for a predicted split to be accepted
/// (G2). ratio is sanitized to [0, 0.5], so floor(ratio * count) <= count / 2
/// and the median split always satisfies it.
[[nodiscard]] std::size_t MinChildCount(std::size_t count, float ratio) noexcept {
    const double scaled = std::floor(static_cast<double>(ratio) * static_cast<double>(count));
    return std::max<std::size_t>(1, static_cast<std::size_t>(scaled));
}

/// Tight union of the boxes referenced by prims[begin, end) (G4). Caller
/// guarantees end > begin.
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

[[nodiscard]] OrientedBuildLimits LimitsFromConfig(const PartitionConfig& cfg) noexcept {
    OrientedBuildLimits limits;
    limits.bucketSize = cfg.bucketSize;
    limits.maxDepth = cfg.maxDepth;
    return limits;
}

} // namespace

OrientedBuildLimits SanitizeBuildLimits(const OrientedBuildLimits& in) noexcept {
    OrientedBuildLimits out = in;
    out.bucketSize = std::max<std::size_t>(in.bucketSize, 1);
    out.maxDepth = std::clamp<std::size_t>(in.maxDepth, 1, kMaxTreeDepth);
    // std::clamp is undefined for NaN, so non-finite thresholds are handled first.
    out.stopThreshold = std::isfinite(in.stopThreshold)
                            ? std::clamp(in.stopThreshold, 0.0f, 1.0f)
                            : kDefaultStopThreshold;
    out.minChildRatio = std::isnan(in.minChildRatio)
                            ? 0.0f
                            : std::clamp(in.minChildRatio, 0.0f, kMaxMinChildRatio);
    return out;
}

SanitizedSplit SanitizeSplitParams(const OrientedSplitParams& in,
                                   const BoundingBox& nodeBounds,
                                   const Vector3& fallbackNormal) noexcept {
    SanitizedSplit out{};

    // --- G1a: normal ----------------------------------------------------------
    // Scale by the largest component first, so a huge but finite normal cannot
    // overflow |n|^2 and a tiny one is rejected by its magnitude, not by a
    // squared underflow.
    const bool finite = std::isfinite(in.normal.x) && std::isfinite(in.normal.y) &&
                        std::isfinite(in.normal.z);
    const float maxComponent = finite
        ? std::max({ std::abs(in.normal.x), std::abs(in.normal.y), std::abs(in.normal.z) })
        : 0.0f;

    Vector3 n = fallbackNormal;
    if (finite && maxComponent >= kMinNormalMaxComponent) {
        const float sx = in.normal.x / maxComponent;
        const float sy = in.normal.y / maxComponent;
        const float sz = in.normal.z / maxComponent;
        const float inv = 1.0f / std::sqrt(sx * sx + sy * sy + sz * sz); // >= 1 in the sum: no division by zero
        n = { sx * inv, sy * inv, sz * inv };
    } else {
        out.normalFellBack = true;
    }

    // Canonical sign: n and -n describe the same plane; the first non-zero
    // component is made positive. `0 - x` (not `-x`) so a zero component stays
    // +0.0f: the canonical normal is then unique bit for bit (determinism).
    if (n.x < 0.0f || (n.x == 0.0f && (n.y < 0.0f || (n.y == 0.0f && n.z < 0.0f)))) {
        n = { 0.0f - n.x, 0.0f - n.y, 0.0f - n.z };
    }
    // Squash any remaining -0.0f (non-flipped components): x + 0.0f maps -0 to +0
    // and leaves every other value unchanged.
    n = { n.x + 0.0f, n.y + 0.0f, n.z + 0.0f };
    out.normal = n;

    // --- G1b: offset ----------------------------------------------------------
    // Projected extent of the node box along n, in double so that the sum of
    // six products cannot overflow for float-range boxes.
    const double comp[3] = { n.x, n.y, n.z };
    const double lo3[3] = { nodeBounds.min.x, nodeBounds.min.y, nodeBounds.min.z };
    const double hi3[3] = { nodeBounds.max.x, nodeBounds.max.y, nodeBounds.max.z };
    double lo = 0.0;
    double hi = 0.0;
    for (int k = 0; k < 3; ++k) {
        const double a = comp[k] * lo3[k];
        const double b = comp[k] * hi3[k];
        lo += std::min(a, b);
        hi += std::max(a, b);
    }

    double frac = 0.5;
    if (!std::isfinite(in.offset)) {
        out.offsetFellBack = true; // NaN / Inf -> midpoint of the extent
    } else {
        frac = static_cast<double>(in.offset);
        if (frac < 0.0 || frac > 1.0) {
            out.offsetClamped = true;
            frac = std::clamp(frac, 0.0, 1.0);
        }
    }

    const double d = lo + frac * (hi - lo);
    const double floatLimit = static_cast<double>(std::numeric_limits<float>::max());
    if (std::isfinite(d) && std::fabs(d) <= floatLimit) {
        out.planeOffset = static_cast<float>(d); // inside [lo, hi] up to float rounding
    } else {
        out.planeOffset = 0.0f;                  // extent not representable: plane at origin
        out.offsetFellBack = true;
    }

    // --- p_split ----------------------------------------------------------------
    const float p = in.splitProbability;
    if (std::isnan(p)) {
        out.splitProbability = 0.0f; // NaN -> stop: the conservative choice
        out.probabilityClamped = true;
    } else if (p < 0.0f || p > 1.0f) {
        out.splitProbability = std::clamp(p, 0.0f, 1.0f);
        out.probabilityClamped = true;
    } else {
        out.splitProbability = p;
    }
    return out;
}

std::size_t OrientedNodePoolCapacity(std::size_t primitiveCount, std::size_t maxDepth) noexcept {
    if (primitiveCount == 0) return 0;
    // Each leaf holds >= 1 primitive and every internal node has exactly two
    // children, so a tree has at most 2N - 1 nodes.
    const std::size_t byCount = 2 * primitiveCount - 1;
    const std::size_t depth = std::clamp<std::size_t>(maxDepth, 1, kMaxTreeDepth);
    // A full binary tree of depth D has at most 2^D - 1 nodes.
    if (depth >= 63) return byCount;
    const std::size_t byDepth = (std::size_t{ 1 } << depth) - 1;
    return std::min(byDepth, byCount);
}

OrientedBSPBuilder::OrientedBSPBuilder() : OrientedBSPBuilder(OrientedBuildLimits{}) {}

OrientedBSPBuilder::OrientedBSPBuilder(const OrientedBuildLimits& limits)
    : limits_(SanitizeBuildLimits(limits)) {}

OrientedBSPBuilder::OrientedBSPBuilder(const PartitionConfig& cfg)
    : limits_(SanitizeBuildLimits(LimitsFromConfig(cfg))) {}

void OrientedBSPBuilder::Reserve(std::size_t primitiveCount) {
    const std::size_t pool = OrientedNodePoolCapacity(primitiveCount, limits_.maxDepth);
    boxes_.reserve(primitiveCount);
    primIndices_.reserve(primitiveCount);
    projection_.reserve(primitiveCount);
    params_.reserve(pool);
    nodes_.reserve(pool);
}

OrientedBuildReport OrientedBSPBuilder::Build(std::span<const BoundingBox> prims,
                                              std::span<const OrientedSplitParams> params,
                                              OrientedBuildMode mode) {
    if (mode == OrientedBuildMode::Bsp) {
        // Q2: reserved. No tree and no silent OBVH fallback.
        boxes_.clear();
        params_.clear();
        nodeUsed_ = 0;
        report_ = OrientedBuildReport{};
        report_.primitiveCount = prims.size();
        report_.valid = false;
        return report_;
    }

    boxes_.assign(prims.begin(), prims.end());
    // Proposals beyond the pool can never be addressed, so they are not kept.
    const std::size_t keep =
        std::min(params.size(), OrientedNodePoolCapacity(prims.size(), limits_.maxDepth));
    const std::span<const OrientedSplitParams> kept = params.first(keep);
    params_.assign(kept.begin(), kept.end());

    if (prims.empty()) {
        // Release the buffers so an emptied builder reports MemoryUsage() == 0.
        std::vector<BoundingBox>().swap(boxes_);
        std::vector<OrientedSplitParams>().swap(params_);
        std::vector<OrientedBSPNode>().swap(nodes_);
        std::vector<std::uint32_t>().swap(primIndices_);
        std::vector<float>().swap(projection_);
        nodeUsed_ = 0;
        report_ = OrientedBuildReport{};
        report_.valid = true;
        return report_;
    }

    RebuildTree();
    return report_;
}

OrientedBuildReport OrientedBSPBuilder::Build(std::span<const BoundingBox> prims,
                                              OrientedSplitProposer& proposer,
                                              OrientedBuildMode mode) {
    if (mode == OrientedBuildMode::Bsp || prims.empty()) {
        return Build(prims, std::span<const OrientedSplitParams>{}, mode);
    }

    boxes_.assign(prims.begin(), prims.end());
    // A zero normal sanitizes to the node's extent axis: the slot of a node id the
    // proposer was never asked about, reachable only through a later Update().
    OrientedSplitParams unasked;
    unasked.normal = Vector3{ 0.0f, 0.0f, 0.0f };
    params_.assign(OrientedNodePoolCapacity(prims.size(), limits_.maxDepth), unasked);

    proposer_ = &proposer;
    RebuildTree();
    proposer_ = nullptr;
    return report_;
}

void OrientedBSPBuilder::Build(std::span<const BoundingBox> objects) {
    (void)Build(objects, std::span<const OrientedSplitParams>{}, OrientedBuildMode::Obvh);
}

void OrientedBSPBuilder::Update(std::size_t id, const BoundingBox& bounds) {
    // Out-of-range ids are ignored, never treated as inserts (same contract as
    // PCAOrientedIndex and the BruteForce oracle).
    if (id >= boxes_.size()) return;
    boxes_[id] = bounds;
    RebuildTree(); // eager: Query() is const and allocation-free
}

void OrientedBSPBuilder::RebuildTree() {
    report_ = OrientedBuildReport{};
    nodeUsed_ = 0;

    const std::size_t objectCount = boxes_.size();
    report_.primitiveCount = objectCount;
    if (objectCount == 0) {
        report_.valid = true;
        return;
    }

    const std::size_t bucketSize = limits_.bucketSize;
    const std::size_t maxDepth = limits_.maxDepth;
    const std::size_t pool = OrientedNodePoolCapacity(objectCount, maxDepth);
    report_.poolCapacity = pool;

    // All of these stay within the capacity reserved by Reserve(), so a rebuild
    // after Reserve() performs no allocation.
    nodes_.resize(pool);
    primIndices_.resize(objectCount);
    projection_.resize(objectCount);
    for (std::size_t i = 0; i < objectCount; ++i) {
        primIndices_[i] = static_cast<std::uint32_t>(i);
    }

    const auto makeLeaf = [this](const BuildFrame& f, OrientedLeafReason reason) {
        OrientedBSPNode& leaf = nodes_[f.node];
        const std::size_t size = static_cast<std::size_t>(f.end - f.begin);
        leaf.childOrFirst = f.begin;
        leaf.count = static_cast<std::uint32_t>(size);
        leaf.axis = 0;
        leaf.reason = reason;
        leaf.plane = OrientedPlane{};
        ++report_.leafCount;
        report_.objectsPerLeafMax = std::max(report_.objectsPerLeafMax, size);
        switch (reason) {
            case OrientedLeafReason::Bucket:   ++report_.bucketLeaves; break;
            case OrientedLeafReason::DepthCap: ++report_.depthCapLeaves; break;
            case OrientedLeafReason::Stop:     ++report_.stopLeaves; break;
            case OrientedLeafReason::PoolFull: ++report_.poolFullLeaves; break;
            case OrientedLeafReason::None:     break;
        }
    };

    nodes_[0] = OrientedBSPNode{ UnionRange(boxes_, primIndices_, 0,
                                            static_cast<std::uint32_t>(objectCount)),
                                 0, 0, 0, OrientedLeafReason::None, OrientedPlane{} };
    nodeUsed_ = 1;

    std::array<BuildFrame, kMaxTreeDepth + kStackSlack> stack{};
    std::size_t sp = 0;
    stack[sp++] = BuildFrame{ 0, 0, static_cast<std::uint32_t>(objectCount), 1 };

    while (sp > 0) {
        const BuildFrame frame = stack[--sp];
        const std::size_t count = static_cast<std::size_t>(frame.end - frame.begin);
        report_.maxDepthReached =
            std::max(report_.maxDepthReached, static_cast<std::size_t>(frame.depth));

        // Termination: fits in a bucket, depth cap reached. These are the only
        // leaves that may hold more than bucketSize without a predicted stop.
        if (count <= bucketSize) {
            makeLeaf(frame, OrientedLeafReason::Bucket);
            continue;
        }
        if (static_cast<std::size_t>(frame.depth) >= maxDepth) {
            makeLeaf(frame, OrientedLeafReason::DepthCap);
            continue;
        }
        // Guard (Q4): unreachable while the pool bound holds, kept so a future
        // change cannot write past the pool.
        if (nodeUsed_ + 2 > pool) {
            makeLeaf(frame, OrientedLeafReason::PoolFull);
            continue;
        }

        // --- G1: sanitize the proposal (or take the default) ------------------
        const Vector3 fallbackNormal = AxisVector(DominantAxisOfExtent(nodes_[frame.node].box));
        if (proposer_ != nullptr) {
            params_[frame.node] = proposer_->Propose(
                frame.node,
                std::span<const std::uint32_t>(primIndices_).subspan(frame.begin, count),
                nodes_[frame.node].box);
        }
        const bool predicted = frame.node < params_.size();
        SanitizedSplit split{};
        if (predicted) {
            split = SanitizeSplitParams(params_[frame.node], nodes_[frame.node].box, fallbackNormal);
            if (split.normalFellBack) ++report_.normalFallbacks;
            if (split.offsetFellBack) ++report_.offsetFallbacks;
            if (split.offsetClamped) ++report_.offsetClamps;
            if (split.probabilityClamped) ++report_.probabilityClamps;
            // p_split below the threshold turns the node into a leaf (spec §2).
            if (split.splitProbability < limits_.stopThreshold) {
                makeLeaf(frame, OrientedLeafReason::Stop);
                continue;
            }
        } else {
            split.normal = fallbackNormal;
            split.planeOffset = 0.0f; // unused: the default split is the median
        }

        // Projection along the sanitized normal, indexed by primitive id so the
        // values stay valid while a range is permuted. NaN or Inf (only possible
        // for non-finite boxes, which are outside the contract) folds to 0, which
        // keeps the partition and nth_element preconditions valid.
        const Vector3 nrm = split.normal;
        for (std::uint32_t i = frame.begin; i < frame.end; ++i) {
            const std::uint32_t prim = primIndices_[i];
            const Vector3 c = nosp::math::Centroid(boxes_[prim]);
            float p = nrm.x * c.x + nrm.y * c.y + nrm.z * c.z;
            if (!std::isfinite(p)) p = 0.0f;
            projection_[prim] = p;
        }

        // --- G2: predicted split with empty-child / min-ratio recovery ---------
        const auto first = primIndices_.begin() + static_cast<std::ptrdiff_t>(frame.begin);
        const auto last = primIndices_.begin() + static_cast<std::ptrdiff_t>(frame.end);
        const auto byProjection = [this](std::uint32_t a, std::uint32_t b) {
            return projection_[a] < projection_[b];
        };

        std::uint32_t mid = frame.begin + static_cast<std::uint32_t>(count / 2);
        float planeD = 0.0f;
        bool usePredicted = false;
        if (predicted) {
            const float offsetD = split.planeOffset;
            // Predicted plane: centroids strictly below d go left (in place, no allocation).
            const auto pivot = std::partition(first, last, [this, offsetD](std::uint32_t prim) {
                return projection_[prim] < offsetD;
            });
            const std::size_t leftCount = static_cast<std::size_t>(pivot - first);
            const std::size_t rightCount = count - leftCount;
            if (leftCount == 0 || rightCount == 0) {
                ++report_.emptyChildRecoveries;
            }
            if (leftCount >= MinChildCount(count, limits_.minChildRatio) &&
                rightCount >= MinChildCount(count, limits_.minChildRatio)) {
                usePredicted = true;
                mid = frame.begin + static_cast<std::uint32_t>(leftCount);
                planeD = offsetD;
                ++report_.predictedSplits;
            } else {
                // Predicted plane rejected: the median along n is the fallback. For
                // count >= 2 and ratio <= 0.5 the median always satisfies G2.
                ++report_.medianFallbacks;
            }
        } else {
            ++report_.defaultSplits;
        }

        if (!usePredicted) {
            std::nth_element(first, first + static_cast<std::ptrdiff_t>(count / 2), last,
                             byProjection);
            mid = frame.begin + static_cast<std::uint32_t>(count / 2);
            planeD = projection_[primIndices_[mid]];
        }

        // --- children: fixed pool, ids assigned at split time -----------------
        const std::uint32_t leftId = static_cast<std::uint32_t>(nodeUsed_);
        const std::uint32_t rightId = leftId + 1;
        nodeUsed_ += 2;
        nodes_[leftId] = OrientedBSPNode{ UnionRange(boxes_, primIndices_, frame.begin, mid),
                                          0, 0, 0, OrientedLeafReason::None, OrientedPlane{} };
        nodes_[rightId] = OrientedBSPNode{ UnionRange(boxes_, primIndices_, mid, frame.end),
                                           0, 0, 0, OrientedLeafReason::None, OrientedPlane{} };

        OrientedBSPNode& parent = nodes_[frame.node];
        parent.childOrFirst = leftId;
        parent.count = 0;
        parent.axis = DominantComponent(nrm);
        parent.reason = OrientedLeafReason::None;
        parent.plane = OrientedPlane{ nrm, planeD };

        // Right pushed first so the left subtree is processed first (deterministic).
        stack[sp++] = BuildFrame{ rightId, mid, frame.end, frame.depth + 1 };
        stack[sp++] = BuildFrame{ leftId, frame.begin, mid, frame.depth + 1 };
    }

    report_.nodeCount = nodeUsed_;
    report_.valid = (report_.poolFullLeaves == 0);
}

void OrientedBSPBuilder::Query(const Frustum& frustum,
                               std::vector<std::size_t>& visibleOutput) const {
    // Replace semantics; clear() keeps the caller's capacity.
    visibleOutput.clear();
    if (nodeUsed_ == 0) return;

    // Same traversal as PCAOrientedIndex::Query: the stack never exceeds the
    // tree depth + 1 <= 65 entries.
    std::array<std::uint32_t, kMaxTreeDepth + kStackSlack> stack{};
    std::size_t sp = 0;
    stack[sp++] = 0;

    while (sp > 0) {
        const OrientedBSPNode& node = nodes_[stack[--sp]];

        // Node-level prune: the node box is the exact union of its subtree.
        if (!frustum.Intersects(node.box)) continue;

        if (node.count == 0) {
            stack[sp++] = node.childOrFirst + 1;
            stack[sp++] = node.childOrFirst;
        } else {
            // Leaf: exact per-object test. Each object lives in exactly one
            // leaf, so no duplicate can be emitted.
            for (std::uint32_t k = 0; k < node.count; ++k) {
                const std::uint32_t id = primIndices_[node.childOrFirst + k];
                if (frustum.Intersects(boxes_[id])) {
                    visibleOutput.push_back(static_cast<std::size_t>(id));
                }
            }
        }
    }

    // std::sort is in place and allocates nothing.
    std::sort(visibleOutput.begin(), visibleOutput.end());
}

std::size_t OrientedBSPBuilder::MemoryUsage() const {
    return boxes_.capacity() * sizeof(BoundingBox) +
           params_.capacity() * sizeof(OrientedSplitParams) +
           nodes_.capacity() * sizeof(OrientedBSPNode) +
           primIndices_.capacity() * sizeof(std::uint32_t) +
           projection_.capacity() * sizeof(float);
}

const char* OrientedBSPBuilder::Name() const noexcept {
    return "OrientedBSPBuilder (OBVH, predicted-plane split, median fallback, rebuild-on-update)";
}

} // namespace nosp::spatial
