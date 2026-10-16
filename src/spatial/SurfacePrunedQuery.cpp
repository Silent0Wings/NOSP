#include "nosp/spatial/SurfacePrunedQuery.hpp"

#include "nosp/spatial/ConditionalSurfaceField.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"

#include <algorithm>
#include <array>
#include <cfloat>
#include <cmath>

namespace nosp::spatial {

namespace {

/// Fixed traversal stack. A binary DFS that pushes both children holds at most
/// depth + 1 entries; 2 * kMaxStackDepth leaves room for any builder that obeys
/// the kernel's depth cap. Overflow is COUNTED (stats), never silent.
constexpr std::uint32_t kStackSize = 2u * kMaxStackDepth;
constexpr std::uint32_t kAcceptedBit = 0x80000000u;

[[nodiscard]] Vector3 BoxCenter(const BoundingBox& b) noexcept {
    return { 0.5f * (b.min.x + b.max.x), 0.5f * (b.min.y + b.max.y), 0.5f * (b.min.z + b.max.z) };
}

[[nodiscard]] float HalfDiagonal(const BoundingBox& b) noexcept {
    const float dx = b.max.x - b.min.x;
    const float dy = b.max.y - b.min.y;
    const float dz = b.max.z - b.min.z;
    return 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
}

[[nodiscard]] std::vector<BoundingBox> ClusterBoxes(const TriangleClusterSet& clusters) {
    std::vector<BoundingBox> boxes;
    boxes.reserve(clusters.Clusters().size());
    for (const Cluster& c : clusters.Clusters()) boxes.push_back(c.box);
    return boxes;
}

} // namespace

SurfaceRowSource MakeRowSource(const ConditionalSurfaceField& field, std::size_t weightSet) {
    const FieldParams& p = field.Params();
    SurfaceRowSource src;
    src.D = p.D;
    src.center = p.frame.center;
    src.radius = p.frame.radius;
    src.lipschitzX = weightSet < p.WeightSetCount() ? field.LipschitzX(p.WeightSet(weightSet)) : 0.0f;
    // The lambda holds the field by pointer: the field outlives row construction
    // (the query's constructor is the only caller).
    const ConditionalSurfaceField* f = &field;
    src.rowFeatures = [f](Vector3 x, std::span<float> out) {
        const FieldParams& fp = f->Params();
        const std::size_t D = fp.D;
        const Vector3 xn = f->Normalize(x);
        for (std::size_t k = 0; k < D; ++k) {
            const float a = fp.G[3 * k] * xn.x + fp.G[3 * k + 1] * xn.y + fp.G[3 * k + 2] * xn.z;
            out[k] = std::cos(a);
            out[D + k] = std::sin(a);
        }
    };
    return src;
}

SurfacePrunedQuery::SurfacePrunedQuery(const TriangleClusterSet& clusters,
                                       const ConditionalSurfaceField& field, std::size_t weightSet)
    : SurfacePrunedQuery(clusters.ClusterBvh(), ClusterBoxes(clusters), clusters.Centroids(),
                         MakeRowSource(field, weightSet)) {}

SurfacePrunedQuery::SurfacePrunedQuery(const FlatBVH& clusterBvh,
                                       std::span<const BoundingBox> clusterBoxes,
                                       std::span<const Vector3> clusterCentroids,
                                       const SurfaceRowSource& source)
    : D_(source.D),
      center_(source.center),
      invRadius_(source.radius > 0.0f ? 1.0f / source.radius : 1.0f),
      lipschitz_(source.lipschitzX),
      nodes_(clusterBvh.nodes),
      primIndices_(clusterBvh.primIndices),
      clusterBoxes_(clusterBoxes.begin(), clusterBoxes.end()) {
    const std::size_t nodeCount = nodes_.size();
    const std::size_t clusterCount = clusterBoxes_.size();
    const std::size_t rows = nodeCount + clusterCount;
    const std::size_t width = 2u * static_cast<std::size_t>(D_);

    nodeRadius_.resize(nodeCount);
    nodeClusters_.assign(nodeCount, 0u);
    nodeDepth_.assign(nodeCount, 0u);
    rowPointN_.resize(rows);
    rowCosSin_.assign(rows * width, 0.0f);

    auto fillRow = [&](std::size_t row, Vector3 world) {
        rowPointN_[row] = { (world.x - center_.x) * invRadius_, (world.y - center_.y) * invRadius_,
                            (world.z - center_.z) * invRadius_ };
        if (width > 0 && source.rowFeatures) {
            source.rowFeatures(world, std::span<float>(rowCosSin_.data() + row * width, width));
        }
    };

    for (std::size_t n = 0; n < nodeCount; ++n) {
        nodeRadius_[n] = HalfDiagonal(nodes_[n].box) * invRadius_;
        fillRow(n, BoxCenter(nodes_[n].box));
    }
    for (std::size_t j = 0; j < clusterCount; ++j) {
        fillRow(nodeCount + j, clusterCentroids[j]);
    }

    // Subtree cluster counts and depths. Preorder: a child always follows its
    // parent, so one forward pass sets depths and one backward pass sums counts.
    for (std::size_t n = 0; n < nodeCount; ++n) {
        const BvhNode& node = nodes_[n];
        if (node.count == 0 && node.leftOrFirst + 1u < nodeCount) {
            const auto d = static_cast<std::uint8_t>(std::min<int>(nodeDepth_[n] + 1, 255));
            nodeDepth_[node.leftOrFirst] = d;
            nodeDepth_[node.leftOrFirst + 1u] = d;
        }
    }
    for (std::size_t i = nodeCount; i-- > 0;) {
        const BvhNode& node = nodes_[i];
        if (node.count > 0) {
            nodeClusters_[i] = node.count;
        } else if (node.leftOrFirst + 1u < nodeCount) {
            nodeClusters_[i] = nodeClusters_[node.leftOrFirst] + nodeClusters_[node.leftOrFirst + 1u];
        }
    }

    // NodeDeviation tables: for every node, the largest |row(centroid j) -
    // row(node centre)| per feature over the centroids j of its subtree, and the
    // largest normalized distance (for the eta term). Built from the SAME float
    // rows the queries read, so the bound covers exactly what a leaf evaluates.
    nodeCentroidDist_.assign(nodeCount, 0.0f);
    nodeDev_.assign(nodeCount * width, 0.0f);
    std::vector<std::uint32_t> walk;
    walk.reserve(2u * kMaxStackDepth);
    for (std::size_t n = 0; n < nodeCount; ++n) {
        const Vector3 pn = rowPointN_[n];
        const float* rn = rowCosSin_.data() + n * width;
        float* dev = nodeDev_.data() + n * width;
        float dist = 0.0f;
        walk.clear();
        walk.push_back(static_cast<std::uint32_t>(n));
        while (!walk.empty()) {
            const BvhNode& node = nodes_[walk.back()];
            walk.pop_back();
            if (node.count == 0) {
                if (node.leftOrFirst + 1u < nodeCount) {
                    walk.push_back(node.leftOrFirst);
                    walk.push_back(node.leftOrFirst + 1u);
                }
                continue;
            }
            for (std::uint32_t s = node.leftOrFirst; s < node.leftOrFirst + node.count; ++s) {
                const std::size_t row = nodeCount + primIndices_[s];
                const Vector3 pj = rowPointN_[row];
                const float dx = pj.x - pn.x, dy = pj.y - pn.y, dz = pj.z - pn.z;
                dist = std::max(dist, std::sqrt(dx * dx + dy * dy + dz * dz));
                const float* rj = rowCosSin_.data() + row * width;
                for (std::size_t k = 0; k < width; ++k) dev[k] = std::max(dev[k], std::fabs(rj[k] - rn[k]));
            }
        }
        nodeCentroidDist_[n] = dist;
    }
}

float SurfacePrunedQuery::NodeHalfWidth(std::size_t node, std::span<const float> theta) const noexcept {
    if (bound_ == BoundKind::Lipschitz) return lipschitz_ * nodeRadius_[node];
    const std::size_t D = D_;
    const float* dev = nodeDev_.data() + node * 2u * D;
    const float* alpha = theta.data() + 2;
    const float* beta = alpha + D;
    float acc = std::fabs(theta[0]) * nodeCentroidDist_[node];
    for (std::size_t k = 0; k < D; ++k) acc += std::fabs(alpha[k]) * dev[k] + std::fabs(beta[k]) * dev[D + k];
    return acc;
}

Vector3 SurfacePrunedQuery::Omega(Vector3 eye) const noexcept {
    const Vector3 v{ eye.x - center_.x, eye.y - center_.y, eye.z - center_.z };
    const float len = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
    if (!(len > 0.0f)) return { 0.0f, 0.0f, 0.0f };
    return { v.x / len, v.y / len, v.z / len };
}

float SurfacePrunedQuery::RowValue(std::size_t row, Vector3 omega,
                                   std::span<const float> theta) const noexcept {
    const Vector3 p = rowPointN_[row];
    const float eta = p.x * omega.x + p.y * omega.y + p.z * omega.z;
    const std::size_t D = D_;
    const float* cs = rowCosSin_.data() + row * 2u * D;
    const float* alpha = theta.data() + 2;
    const float* beta = alpha + D;
    float acc = theta[0] * eta + theta[1];
    for (std::size_t k = 0; k < D; ++k) {
        acc += cs[k] * alpha[k] - cs[D + k] * beta[k];
    }
    return acc;
}

float SurfacePrunedQuery::Slack(std::span<const float> theta) const noexcept {
    // |f| is at most S = |a| * max|eta| + |b0| + sum |alpha| + sum |beta|; a float
    // dot product of n terms errs by at most about n * eps * S. Bound points lie
    // within the mesh bounding sphere, so |eta| <= 1 up to box-corner overshoot
    // (<= sqrt(3)); the factor 4 covers both.
    double s = 4.0 * std::fabs(theta[0]) + std::fabs(theta[1]);
    for (std::size_t k = 2; k < theta.size(); ++k) s += std::fabs(theta[k]);
    const double terms = 2.0 * static_cast<double>(D_) + 4.0;
    return static_cast<float>(4.0 * terms * static_cast<double>(FLT_EPSILON) * s);
}

void SurfacePrunedQuery::Query(const Frustum& frustum, Vector3 eye, std::span<const float> theta,
                               float tau, std::span<std::uint32_t> clustersOut,
                               std::uint32_t& count, CullQueryStats& stats) const noexcept {
    count = 0;
    stats = {};
    if (nodes_.empty() || theta.size() < CoeffCount() || clustersOut.size() < clusterBoxes_.size()) {
        return;
    }
    const Vector3 omega = Omega(eye);
    const float slack = Slack(theta);
    const std::size_t clusterRow0 = nodes_.size();

    std::array<std::uint32_t, kStackSize> stack{};
    std::uint32_t sp = 0;
    stack[sp++] = 0u;
    while (sp > 0) {
        const std::uint32_t entry = stack[--sp];
        const std::uint32_t n = entry & ~kAcceptedBit;
        bool accepted = (entry & kAcceptedBit) != 0u;
        const BvhNode& node = nodes_[n];
        ++stats.nodesVisited;
        if (!frustum.Intersects(node.box)) continue;

        if (!accepted) {
            const float f = RowValue(n, omega, theta);
            ++stats.nodeEvals;
            if (bound_ == BoundKind::NodeDeviation) ++stats.boundEvals;
            const float bound = NodeHalfWidth(n, theta) + slack;
            if (f + bound < tau) {
                ++stats.subtreesPruned;
                if (node.count == 0) stats.unitsPrunedInternal += nodeClusters_[n];
                else stats.unitsPrunedLeaf += nodeClusters_[n];
                continue;
            }
            if (f - bound >= tau) {
                accepted = true;
                ++stats.subtreesAccepted;
                if (node.count == 0) stats.unitsAcceptedInternal += nodeClusters_[n];
            }
        }

        if (node.count > 0) {
            const std::uint32_t end = node.leftOrFirst + node.count;
            for (std::uint32_t s = node.leftOrFirst; s < end; ++s) {
                const std::uint32_t j = primIndices_[s];
                if (!frustum.Intersects(clusterBoxes_[j])) continue;
                if (!accepted) {
                    ++stats.unitEvals;
                    if (!(RowValue(clusterRow0 + j, omega, theta) >= tau)) {
                        ++stats.unitsPrunedAtUnit;
                        continue;
                    }
                }
                clustersOut[count++] = j;
            }
            continue;
        }
        if (sp + 2u > kStackSize) {
            ++stats.stackOverflows;
            continue;
        }
        const std::uint32_t flag = accepted ? kAcceptedBit : 0u;
        stack[sp++] = (node.leftOrFirst + 1u) | flag;
        stack[sp++] = node.leftOrFirst | flag;
    }
    stats.unitsOut = count;
}

void SurfacePrunedQuery::QueryMasked(const Frustum& frustum, std::span<const std::uint64_t> frontMask,
                                     std::span<std::uint32_t> clustersOut, std::uint32_t& count,
                                     CullQueryStats& stats) const noexcept {
    count = 0;
    stats = {};
    if (nodes_.empty() || frontMask.size() < MaskWords() || clustersOut.size() < clusterBoxes_.size()) {
        return;
    }
    std::array<std::uint32_t, kStackSize> stack{};
    std::uint32_t sp = 0;
    stack[sp++] = 0u;
    while (sp > 0) {
        const std::uint32_t n = stack[--sp];
        const BvhNode& node = nodes_[n];
        ++stats.nodesVisited;
        if (!frustum.Intersects(node.box)) continue;
        if (node.count > 0) {
            const std::uint32_t end = node.leftOrFirst + node.count;
            for (std::uint32_t s = node.leftOrFirst; s < end; ++s) {
                const std::uint32_t j = primIndices_[s];
                if (((frontMask[j >> 6u] >> (j & 63u)) & 1u) == 0u) continue;
                if (!frustum.Intersects(clusterBoxes_[j])) continue;
                clustersOut[count++] = j;
            }
            continue;
        }
        if (sp + 2u > kStackSize) {
            ++stats.stackOverflows;
            continue;
        }
        stack[sp++] = node.leftOrFirst + 1u;
        stack[sp++] = node.leftOrFirst;
    }
    stats.unitsOut = count;
}

void SurfacePrunedQuery::EvaluateClustersFlat(Vector3 eye, std::span<const float> theta,
                                              std::span<float> fOut) const noexcept {
    if (theta.size() < CoeffCount() || fOut.size() < clusterBoxes_.size()) return;
    const Vector3 omega = Omega(eye);
    const std::size_t row0 = nodes_.size();
    for (std::size_t j = 0; j < clusterBoxes_.size(); ++j) {
        fOut[j] = RowValue(row0 + j, omega, theta);
    }
}

void SurfacePrunedQuery::QueryFlat(const Frustum& frustum, Vector3 eye, std::span<const float> theta,
                                   float tau, std::span<std::uint32_t> clustersOut,
                                   std::uint32_t& count) const noexcept {
    count = 0;
    if (theta.size() < CoeffCount() || clustersOut.size() < clusterBoxes_.size()) return;
    const Vector3 omega = Omega(eye);
    const std::size_t row0 = nodes_.size();
    for (std::size_t j = 0; j < clusterBoxes_.size(); ++j) {
        if (!frustum.Intersects(clusterBoxes_[j])) continue;
        if (!(RowValue(row0 + j, omega, theta) >= tau)) continue;
        clustersOut[count++] = static_cast<std::uint32_t>(j);
    }
}

std::vector<std::uint64_t> SurfacePrunedQuery::BakeFrontMask(Vector3 eye, std::span<const float> theta,
                                                             float tau) const {
    std::vector<std::uint64_t> mask(MaskWords(), 0u);
    if (theta.size() < CoeffCount()) return mask;
    const Vector3 omega = Omega(eye);
    const std::size_t row0 = nodes_.size();
    for (std::size_t j = 0; j < clusterBoxes_.size(); ++j) {
        if (RowValue(row0 + j, omega, theta) >= tau) mask[j >> 6u] |= (std::uint64_t{ 1 } << (j & 63u));
    }
    return mask;
}

std::vector<BoundTightnessLevel> SurfacePrunedQuery::BoundTightness(const Frustum& frustum, Vector3 eye,
                                                                    std::span<const float> theta,
                                                                    float tau) const {
    std::vector<BoundTightnessLevel> levels;
    if (nodes_.empty() || theta.size() < CoeffCount()) return levels;
    const Vector3 omega = Omega(eye);
    const float slack = Slack(theta);
    const std::size_t nodeCount = nodes_.size();

    // Exact per-node f range over its clusters, bottom-up (preorder reversed).
    std::vector<float> fMin(nodeCount, 0.0f);
    std::vector<float> fMax(nodeCount, 0.0f);
    for (std::size_t i = nodeCount; i-- > 0;) {
        const BvhNode& node = nodes_[i];
        if (node.count > 0) {
            float lo = std::numeric_limits<float>::infinity();
            float hi = -std::numeric_limits<float>::infinity();
            for (std::uint32_t s = node.leftOrFirst; s < node.leftOrFirst + node.count; ++s) {
                const float f = RowValue(nodeCount + primIndices_[s], omega, theta);
                lo = std::min(lo, f);
                hi = std::max(hi, f);
            }
            fMin[i] = lo;
            fMax[i] = hi;
        } else if (node.leftOrFirst + 1u < nodeCount) {
            fMin[i] = std::min(fMin[node.leftOrFirst], fMin[node.leftOrFirst + 1u]);
            fMax[i] = std::max(fMax[node.leftOrFirst], fMax[node.leftOrFirst + 1u]);
        }
    }

    for (std::size_t n = 0; n < nodeCount; ++n) {
        const BvhNode& node = nodes_[n];
        if (node.count > 0 || !frustum.Intersects(node.box)) continue;
        const std::uint32_t depth = nodeDepth_[n];
        if (levels.size() <= depth) {
            const std::size_t old = levels.size();
            levels.resize(depth + 1u);
            for (std::size_t d = old; d < levels.size(); ++d) levels[d].depth = static_cast<std::uint32_t>(d);
        }
        BoundTightnessLevel& lv = levels[depth];
        const float f = RowValue(n, omega, theta);
        const float half = NodeHalfWidth(n, theta);
        const float bound = half + slack;
        ++lv.nodes;
        if (f + bound < tau || f - bound >= tau) ++lv.resolved;
        lv.meanBoundHalfWidth += static_cast<double>(half);
        lv.meanActualHalfRange += 0.5 * static_cast<double>(fMax[n] - fMin[n]);
    }
    for (auto& lv : levels) {
        if (lv.nodes == 0) continue;
        lv.meanBoundHalfWidth /= lv.nodes;
        lv.meanActualHalfRange /= lv.nodes;
    }
    return levels;
}

} // namespace nosp::spatial
