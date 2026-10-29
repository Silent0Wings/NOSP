// RecursivePredictor implementation — see include/nosp/neural/RecursivePredictor.hpp
// for the cost accounting, the feature order, and the batch layout contracts.
//
// Contract: playground/09_recursive_node_wise_predictor/CONTRACT.md (§1, §2.2, §4).
//
// Two build configurations must both work end to end:
//   * ONNX Runtime present  -> Load() reads and validates a real step graph and
//     StepLevel() is one Ort::Session::Run over the persistent batch;
//   * ONNX Runtime absent   -> Load() installs the deterministic PCA mock step
//     (CONTRACT §2.2) and StepLevel() is pure local code.
// The macro used by CMake in this repository is NOSP_ENABLE_ONNXRUNTIME
// (OnnxRuntimeBridge.cpp, DynamicPartitionController.cpp); NOSP_HAVE_ONNXRUNTIME
// is accepted as well so either spelling selects the real runtime.

#include "nosp/neural/RecursivePredictor.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <numeric>
#include <string>
#include <utility>

#if defined(NOSP_HAVE_ONNXRUNTIME) || defined(NOSP_ENABLE_ONNXRUNTIME)
#define NOSP_RECURSIVE_PREDICTOR_HAS_ORT 1
#include <onnxruntime_cxx_api.h>
#else
#define NOSP_RECURSIVE_PREDICTOR_HAS_ORT 0
#endif

namespace nosp::neural {
namespace {

// ---------------------------------------------------------------------------
// Ray/box penetration — semantic mirror of HierarchicalLabeler's slab test
// ---------------------------------------------------------------------------

/// Does `ray` penetrate `box`? Identical arithmetic and ordering to the
/// file-local `RayPenetratesBox` in src/spatial/HierarchicalLabeler.cpp (which
/// `HierarchicalLabeler::FilterRaysToBox` uses): forward half only
/// (`t` in [0, 1e30f]), IEEE-safe reciprocal direction, an origin inside the box
/// penetrates, NaN directions fail open. The labeler's own entry point returns a
/// freshly allocated std::vector per call, which the cost kernel's zero-allocation
/// rule forbids, so the test is mirrored here and driven into preallocated
/// scratch instead.
[[nodiscard]] bool RayPenetratesBox(const BoundingBox& box, const Ray& ray) noexcept {
    const float origin[3] = { ray.position.x, ray.position.y, ray.position.z };
    const float dir[3]    = { ray.direction.x, ray.direction.y, ray.direction.z };
    const float boxMin[3] = { box.min.x, box.min.y, box.min.z };
    const float boxMax[3] = { box.max.x, box.max.y, box.max.z };

    float tMin = 0.0f;
    float tMax = 1e30f;
    for (int a = 0; a < 3; ++a) {
        if (dir[a] == 0.0f) {
            if (origin[a] < boxMin[a] || origin[a] > boxMax[a]) return false;
            continue;
        }
        const float inv = 1.0f / dir[a];
        float t1 = (boxMin[a] - origin[a]) * inv;
        float t2 = (boxMax[a] - origin[a]) * inv;
        if (t1 > t2) std::swap(t1, t2);
        if (t1 > tMin) tMin = t1;
        if (t2 < tMax) tMax = t2;
        if (tMin > tMax) return false;
    }
    return true;
}

// ---------------------------------------------------------------------------
// Cost kernel scratch + recursion
// ---------------------------------------------------------------------------

/// Blocks of ray indices, one per tree depth: block d holds the rays filtering
/// down to the nodes at depth d, and a node at depth d writes its children's
/// filtered ray lists into block d + 1. A depth-kMaxDepth node still needs
/// block kMaxDepth + 1 for its (never expanded) children, hence + 2 blocks.
constexpr std::size_t kCostRayBlocks = PartitionTree::kMaxDepth + 2;

/// Thread-local scratch, grown on first use and reused forever after: repeated
/// RecursiveTreeCost calls with the same (or smaller) scene/ray sizes perform no
/// heap traffic at all, which is what makes the kernel usable from a test loop.
struct CostScratch {
    std::vector<std::uint32_t> triIndices; ///< |scene| permutation scratch
    std::vector<std::uint32_t> rayBlocks;  ///< kCostRayBlocks * rayStride
    std::size_t                rayStride = 0;
};

/// Per-thread cost scratch, reached through a trivially destructible thread_local
/// POINTER. The object is allocated on the thread's first kernel call and then
/// deliberately never freed: a thread_local std::vector would run its destructor
/// at thread exit, the MinGW g++ 14 crash path in backlog
/// mingw-thread-exit-heap-corruption. Cost: one small block per thread that ever
/// runs the kernel. Warm reuse across calls is what the zero-allocation contract
/// needs, and RecursiveTreeCost has no caller-owned scratch to thread through.
[[nodiscard]] CostScratch& CostBuffers() noexcept {
    static thread_local CostScratch* scratch = nullptr;
    if (scratch == nullptr) scratch = new CostScratch(); // intentionally never deleted
    return *scratch;
}

struct CostContext {
    std::span<const nosp::spatial::Triangle> scene;
    std::span<const Ray>                     rays;
    const PartitionTree*                     tree = nullptr;
    std::vector<std::uint32_t>*              rayBlocks = nullptr;
    std::size_t                              rayStride = 0;
    float                                    ct = 1.0f;
    float                                    ci = 1.2f;
};

/// `cost(T, R)` for one node, by direct simulation (see the header's accounting
/// section). `triIdx` is this node's triangle-index subset (permuted in place by
/// the classification — it is private scratch), `rayIdx` its penetrating rays.
[[nodiscard]] float CostSubtree(CostContext&                  ctx,
                               const std::uint32_t           node,
                               std::span<std::uint32_t>      triIdx,
                               std::span<const std::uint32_t> rayIdx,
                               const BoundingBox&            nodeBounds,
                               const std::uint32_t           depth) {
    const std::size_t triCount = triIdx.size();
    const std::size_t rayCount = rayIdx.size();
    // Leaf: ci * |T| * |R| — the ONLY place triangle tests are charged.
    const float leafCost = ctx.ci * static_cast<float>(triCount) * static_cast<float>(rayCount);

    const PartitionTree& tree = *ctx.tree;
    if (node >= tree.splits.size()) return leafCost;

    const NodeSplit split = tree.splits[node];
    // axis < 0 => leaf; anything outside the axis family is refused by the same
    // fallback (a predicted split the engine could not resolve is never a split).
    if (split.axis < 0 || split.axis > 2) return leafCost;
    // The frozen maximum depth is also the cost kernel's expansion limit: a tree
    // claiming deeper splits still measures them as leaves.
    if (depth >= PartitionTree::kMaxDepth) return leafCost;
    if (tree.child.size() < (static_cast<std::size_t>(node) + 1) * 2) return leafCost;

    const std::uint32_t leftChild  = tree.child[static_cast<std::size_t>(node) * 2];
    const std::uint32_t rightChild = tree.child[static_cast<std::size_t>(node) * 2 + 1];
    if (leftChild == PartitionTree::kInvalidNode || rightChild == PartitionTree::kInvalidNode) {
        return leafCost;
    }

    // Classify this node's triangles: h >= 0 side first (child[0]).
    const nosp::spatial::SplitPlane plane =
        nosp::spatial::SplitPlane::AxisAligned(split.axis, nodeBounds, split.t);
    std::uint32_t leftCount = 0;
    nosp::spatial::MeshSplitter::ClassifyTriangles(plane, ctx.scene, triIdx, leftCount);
    // Degenerate-split guard: a one-sided split is measured as a leaf, exactly as
    // SplitConstrainedBuilder::BuildWithSplit falls back to a single leaf for an
    // empty forced root.
    if (leftCount == 0 || static_cast<std::size_t>(leftCount) >= triCount) return leafCost;

    const nosp::spatial::SplitStats stats =
        nosp::spatial::MeshSplitter::ComputeStats(ctx.scene, triIdx, leftCount);

    const std::uint32_t childDepth = depth + 1;
    if (childDepth >= kCostRayBlocks) return leafCost;
    std::span<std::uint32_t> childBlock(ctx.rayBlocks->data() + childDepth * ctx.rayStride,
                                        ctx.rayStride);

    // Left child: filter this node's rays to the left tight box.
    std::size_t leftRays = 0;
    for (const std::uint32_t idx : rayIdx) {
        if (RayPenetratesBox(stats.leftBox, ctx.rays[idx])) childBlock[leftRays++] = idx;
    }
    const float leftCost = CostSubtree(ctx, leftChild, triIdx.subspan(0, leftCount),
                                       std::span<const std::uint32_t>(childBlock.data(), leftRays),
                                       stats.leftBox, childDepth);

    // Right child: the same block is refilled — the left subtree's frames are
    // gone by now, and the parent's own list lives in the previous block.
    const std::span<std::uint32_t> rightSubset = triIdx.subspan(leftCount);
    std::size_t rightRays = 0;
    for (const std::uint32_t idx : rayIdx) {
        if (RayPenetratesBox(stats.rightBox, ctx.rays[idx])) childBlock[rightRays++] = idx;
    }
    const float rightCost = CostSubtree(ctx, rightChild, rightSubset,
                                        std::span<const std::uint32_t>(childBlock.data(), rightRays),
                                        stats.rightBox, childDepth);

    // Every ray penetrating THIS node tests both children's boxes: 2 box tests
    // per penetrating ray per split level (CONTRACT §1).
    return ctx.ct * 2.0f * static_cast<float>(rayCount) + leftCost + rightCost;
}

// ---------------------------------------------------------------------------
// PCA (dominant axis of a 3x3 symmetric covariance) — deterministic Jacobi
// ---------------------------------------------------------------------------

/// Jacobi eigen-decomposition of a symmetric 3x3 matrix in double precision.
/// Cyclic sweeps over the fixed index pairs (0,1), (0,2), (1,2), each rotating
/// away the largest off-diagonal magnitude; deterministic for identical input
/// (no randomization, no tolerance-dependent iteration counts beyond the fixed
/// maximum). Eigenvalues land in `eval` and eigenvectors as COLUMNS of `evec`.
void JacobiEigen3(const double in[3][3], double eval[3], double evec[3][3]) noexcept {
    double a[3][3];
    for (int r = 0; r < 3; ++r) {
        for (int c = 0; c < 3; ++c) {
            a[r][c] = in[r][c];
            evec[r][c] = (r == c) ? 1.0 : 0.0;
        }
    }

    constexpr int kPairs[3][2] = { { 0, 1 }, { 0, 2 }, { 1, 2 } };
    constexpr int kSweeps = 24;
    for (int sweep = 0; sweep < kSweeps; ++sweep) {
        double off = 0.0;
        for (const auto& pair : kPairs) {
            off += std::fabs(a[pair[0]][pair[1]]);
        }
        if (off <= 0.0) break;

        for (const auto& pair : kPairs) {
            const int p = pair[0];
            const int q = pair[1];
            if (a[p][q] == 0.0) continue;
            const double theta = (a[q][q] - a[p][p]) / (2.0 * a[p][q]);
            const double t = (theta >= 0.0 ? 1.0 : -1.0) /
                             (std::fabs(theta) + std::sqrt(theta * theta + 1.0));
            const double c = 1.0 / std::sqrt(t * t + 1.0);
            const double s = t * c;

            for (int k = 0; k < 3; ++k) {
                const double akp = a[k][p];
                const double akq = a[k][q];
                a[k][p] = c * akp - s * akq;
                a[k][q] = s * akp + c * akq;
            }
            for (int k = 0; k < 3; ++k) {
                const double apk = a[p][k];
                const double aqk = a[q][k];
                a[p][k] = c * apk - s * aqk;
                a[q][k] = s * apk + c * aqk;
            }
            for (int k = 0; k < 3; ++k) {
                const double ekp = evec[k][p];
                const double ekq = evec[k][q];
                evec[k][p] = c * ekp - s * ekq;
                evec[k][q] = s * ekp + c * ekq;
            }
        }
    }

    for (int i = 0; i < 3; ++i) eval[i] = a[i][i];
}

/// Sign canonicalization (CONTRACT §3.3): the FIRST non-zero component becomes
/// positive. A zero vector is returned unchanged.
void CanonicalizeSign(float v[3]) noexcept {
    for (int i = 0; i < 3; ++i) {
        if (v[i] != 0.0f) {
            if (v[i] < 0.0f) {
                v[0] = -v[0];
                v[1] = -v[1];
                v[2] = -v[2];
            }
            return;
        }
    }
}

[[nodiscard]] Vector3 BoxCentre(const BoundingBox& box) noexcept {
    return Vector3{ (box.min.x + box.max.x) * 0.5f,
                    (box.min.y + box.max.y) * 0.5f,
                    (box.min.z + box.max.z) * 0.5f };
}

/// Half the AABB diagonal — the scene radius R every feature is normalized by
/// (the same radius nosp::render::MeshData::BoundingRadius reports).
[[nodiscard]] float BoxHalfDiagonal(const BoundingBox& box) noexcept {
    const double dx = static_cast<double>(box.max.x) - static_cast<double>(box.min.x);
    const double dy = static_cast<double>(box.max.y) - static_cast<double>(box.min.y);
    const double dz = static_cast<double>(box.max.z) - static_cast<double>(box.min.z);
    return static_cast<float>(0.5 * std::sqrt(dx * dx + dy * dy + dz * dz));
}

[[nodiscard]] Vector3 NormalizeOr(const Vector3& v, const Vector3& fallback) noexcept {
    const double len = std::sqrt(static_cast<double>(v.x) * v.x + static_cast<double>(v.y) * v.y +
                                 static_cast<double>(v.z) * v.z);
    if (!(len > 0.0)) return fallback;
    const float inv = static_cast<float>(1.0 / len);
    return Vector3{ v.x * inv, v.y * inv, v.z * inv };
}

} // namespace

// ===========================================================================
// Cost kernel
// ===========================================================================

float RecursiveTreeCost(std::span<const nosp::spatial::Triangle> scene,
                        const BoundingBox&                       sceneBounds,
                        const PartitionTree&                     tree,
                        std::span<const Ray>                     rays,
                        float                                    ct,
                        float                                    ci) {
    if (scene.empty() || rays.empty() || tree.splits.empty()) return 0.0f;
    if (!std::isfinite(ct) || !std::isfinite(ci)) return 0.0f;

    CostScratch& scratch = CostBuffers();
    // Grow-only: reserve() never shrinks, and every resize() below therefore
    // stays inside already-owned capacity after the first (worst-case) call.
    if (scratch.triIndices.size() < scene.size()) scratch.triIndices.reserve(scene.size());
    if (scratch.rayStride < rays.size()) {
        scratch.rayStride = rays.size();
        scratch.rayBlocks.reserve(kCostRayBlocks * scratch.rayStride);
    }
    scratch.triIndices.resize(scene.size());
    scratch.rayBlocks.resize(kCostRayBlocks * scratch.rayStride);

    std::iota(scratch.triIndices.begin(), scratch.triIndices.end(), 0u);
    // Block 0 = the rays that reach the root's CHILDREN, i.e. the rays penetrating
    // the root's tight AABB. The root's OWN box test is the separate term below,
    // charged once per ray in the whole span: TraceRaySet pushes node 0 for every
    // ray it is given and counts the box test before the slab test, so a ray that
    // misses the scene still pays for the root pop. Measured on the parity scene
    // with a 16x16 grid (256 rays, 16 penetrating): the profiler reports
    // boxTests = 288 = 256 + 2*16, which only the whole-span root term reproduces.
    std::size_t rootPenetrating = 0;
    for (std::size_t i = 0; i < rays.size(); ++i) {
        if (RayPenetratesBox(sceneBounds, rays[i])) {
            scratch.rayBlocks[rootPenetrating] = static_cast<std::uint32_t>(i);
            ++rootPenetrating;
        }
    }

    CostContext ctx{};
    ctx.scene = scene;
    ctx.rays = rays;
    ctx.tree = &tree;
    ctx.rayBlocks = &scratch.rayBlocks;
    ctx.rayStride = scratch.rayStride;
    ctx.ct = ct;
    ctx.ci = ci;

    const std::span<std::uint32_t> rootTris(scratch.triIndices.data(), scene.size());
    const std::span<const std::uint32_t> rootRays(scratch.rayBlocks.data(), rootPenetrating);

    const float rootBoxTest = ct * static_cast<float>(rays.size());
    const float subtree = CostSubtree(ctx, 0u, rootTris, rootRays, sceneBounds, 0u);
    return rootBoxTest + subtree;
}

PartitionTree BuildPredictedTree(std::span<const NodeSplit> levelMajorSplits,
                                 std::uint32_t              levels) {
    PartitionTree tree;
    const std::uint32_t maxLevels = std::min(levels, PartitionTree::kMaxDepth);

    // Preorder emission: a node is pushed, then its whole left subtree, then its
    // right subtree, so every child index exceeds its parent's (the layout the
    // frozen PartitionTree documents).
    std::uint32_t maxInternalDepth = 0;
    struct Emitter {
        PartitionTree*               tree;
        std::span<const NodeSplit>   splits;
        std::uint32_t                maxLevels;
        std::uint32_t*               maxInternalDepth;

        /// \p levelIndex is the node's position in the LEVEL-MAJOR (breadth-first)
        /// input array — 0 for the root, 2k+1 / 2k+2 for its children. Records are
        /// pushed in PREORDER instead, so the output carries explicit child links
        /// and stays compact when a subtree collapses (`2^(levels+1) - 1` records
        /// or fewer). The two orders differ as soon as a tree has a depth-2
        /// level (level-major 0,L,R,LL,... vs preorder 0,L,LL,...).
        [[nodiscard]] std::uint32_t Emit(std::uint32_t parent, std::uint32_t depth,
                                         std::uint32_t levelIndex) {
            const std::uint32_t index = static_cast<std::uint32_t>(tree->splits.size());
            NodeSplit split{};
            if (levelIndex < splits.size()) split = splits[levelIndex];

            const bool internal = split.axis >= 0 && split.axis <= 2 && depth < maxLevels;
            if (!internal) {
                split = NodeSplit{}; // axis -1, t 0.5 — an explicit leaf record
            } else {
                float t = split.t;
                if (!(t > 0.0f)) t = 0.0f; // NaN and negatives clamp to 0
                if (t > 1.0f) t = 1.0f;
                split.t = t;
            }

            tree->splits.push_back(split);
            tree->parent.push_back(parent);
            tree->child.push_back(PartitionTree::kInvalidNode);
            tree->child.push_back(PartitionTree::kInvalidNode);

            if (internal) {
                if (depth + 1u > *maxInternalDepth) *maxInternalDepth = depth + 1u;
                const std::uint32_t left  = Emit(index, depth + 1u, levelIndex * 2u + 1u);
                const std::uint32_t right = Emit(index, depth + 1u, levelIndex * 2u + 2u);
                tree->child[static_cast<std::size_t>(index) * 2]     = left;
                tree->child[static_cast<std::size_t>(index) * 2 + 1] = right;
            }
            return index;
        }
    };

    Emitter emitter{ &tree, levelMajorSplits, maxLevels, &maxInternalDepth };
    const std::uint32_t rootIndex = emitter.Emit(PartitionTree::kInvalidNode, 0u, 0u);
    (void)rootIndex; // the root is always record 0 by construction
    tree.depth = maxInternalDepth;
    return tree;
}

void AssignTreeSlots(std::span<const std::uint32_t> parentIndex,
                     std::span<std::uint32_t>       outSlots) noexcept {
    const std::size_t n = std::min(parentIndex.size(), outSlots.size());
    for (std::size_t i = 0; i < n; ++i) {
        outSlots[i] = PartitionTree::kInvalidNode;
        if (i == 0) {
            outSlots[i] = 0u;
            continue;
        }
        const std::uint32_t p = parentIndex[i];
        if (p == PartitionTree::kInvalidNode || p >= i) continue;
        const std::uint32_t parentSlot = outSlots[p];
        if (parentSlot == PartitionTree::kInvalidNode) continue;
        // Earlier siblings under the same parent (n <= 15: a scan, no scratch).
        std::uint32_t earlier = 0;
        for (std::size_t j = static_cast<std::size_t>(p) + 1u; j < i; ++j) {
            if (parentIndex[j] == p && outSlots[j] != PartitionTree::kInvalidNode) ++earlier;
        }
        if (earlier >= 2u) continue;
        const std::uint64_t slot = 2ull * parentSlot + 1ull + earlier;
        if (slot < PartitionTree::kInvalidNode) outSlots[i] = static_cast<std::uint32_t>(slot);
    }
}

// ===========================================================================
// Feature vectors (CONTRACT §3.3)
// ===========================================================================

void NodeFeatures::Fill(std::span<const nosp::spatial::Triangle> tris,
                        const BoundingBox&                      nodeBounds,
                        const Camera3D&                         camera,
                        float                                   sceneRadius) noexcept {
    for (float& v : values) v = 0.0f;

    const float radius = (std::isfinite(sceneRadius) && sceneRadius > 0.0f) ? sceneRadius : 1.0f;
    const float invR   = 1.0f / radius;

    // 0-2: local AABB centre, relative to the scene centre. The frame is
    // scene-centred (see the header), so the AABB centre IS the offset.
    const Vector3 centre = BoxCentre(nodeBounds);
    values[0] = centre.x * invR;
    values[1] = centre.y * invR;
    values[2] = centre.z * invR;

    // 3-5: local AABB extents.
    values[3] = (nodeBounds.max.x - nodeBounds.min.x) * invR;
    values[4] = (nodeBounds.max.y - nodeBounds.min.y) * invR;
    values[5] = (nodeBounds.max.z - nodeBounds.min.z) * invR;

    // 6: primitive count.
    values[6] = static_cast<float>(tris.size()) / 1000.0f;

    // 7-15: statistics of the node's triangle VERTICES (3 per triangle): the
    // centroid of that vertex set and its 3x3 population covariance in double
    // precision, then normalized by R (centroid) and R^2 (covariance).
    const std::size_t vertexCount = tris.size() * 3u;
    double mean[3] = { 0.0, 0.0, 0.0 };
    if (vertexCount > 0) {
        double sum[3] = { 0.0, 0.0, 0.0 };
        for (const auto& tri : tris) {
            const Vector3 pts[3] = { tri.v0, tri.v1, tri.v2 };
            for (const Vector3& p : pts) {
                sum[0] += static_cast<double>(p.x);
                sum[1] += static_cast<double>(p.y);
                sum[2] += static_cast<double>(p.z);
            }
        }
        const double inv = 1.0 / static_cast<double>(vertexCount);
        mean[0] = sum[0] * inv;
        mean[1] = sum[1] * inv;
        mean[2] = sum[2] * inv;
    }

    values[7] = static_cast<float>(mean[0]) * invR;
    values[8] = static_cast<float>(mean[1]) * invR;
    values[9] = static_cast<float>(mean[2]) * invR;

    double cov[3][3] = { { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 } };
    if (vertexCount > 0) {
        for (const auto& tri : tris) {
            const Vector3 pts[3] = { tri.v0, tri.v1, tri.v2 };
            for (const Vector3& p : pts) {
                const double d[3] = { static_cast<double>(p.x) - mean[0],
                                      static_cast<double>(p.y) - mean[1],
                                      static_cast<double>(p.z) - mean[2] };
                for (int r = 0; r < 3; ++r) {
                    for (int c = r; c < 3; ++c) cov[r][c] += d[r] * d[c];
                }
            }
        }
        const double inv = 1.0 / static_cast<double>(vertexCount);
        cov[0][0] *= inv; cov[1][1] *= inv; cov[2][2] *= inv;
        cov[0][1] *= inv; cov[0][2] *= inv; cov[1][2] *= inv;
        cov[1][0] = cov[0][1];
        cov[2][0] = cov[0][2];
        cov[2][1] = cov[1][2];
    }

    const float invR2 = invR * invR;
    values[10] = static_cast<float>(cov[0][0]) * invR2; // xx
    values[11] = static_cast<float>(cov[1][1]) * invR2; // yy
    values[12] = static_cast<float>(cov[2][2]) * invR2; // zz
    values[13] = static_cast<float>(cov[0][1]) * invR2; // xy
    values[14] = static_cast<float>(cov[0][2]) * invR2; // xz
    values[15] = static_cast<float>(cov[1][2]) * invR2; // yz

    // 16-19: dominant PCA direction of that covariance (largest eigenvalue;
    // ties resolve to the LOWEST index, so an isotropic node yields axis 0).
    double eval[3] = { 0.0, 0.0, 0.0 };
    double evec[3][3] = { { 1.0, 0.0, 0.0 }, { 0.0, 1.0, 0.0 }, { 0.0, 0.0, 1.0 } };
    JacobiEigen3(cov, eval, evec);

    int dominant = 0;
    for (int i = 1; i < 3; ++i) {
        if (eval[i] > eval[dominant]) dominant = i;
    }
    float axis[3] = { static_cast<float>(evec[0][dominant]),
                      static_cast<float>(evec[1][dominant]),
                      static_cast<float>(evec[2][dominant]) };
    CanonicalizeSign(axis);
    values[16] = axis[0];
    values[17] = axis[1];
    values[18] = axis[2];
    values[19] = static_cast<float>(std::sqrt(eval[dominant] > 0.0 ? eval[dominant] : 0.0)) * invR;

    // 21: projected screen size — the AABB diagonal against the vertical extent
    // the camera's FOV covers at the node centre's distance, clipped to [0, 1].
    {
        const double dx = static_cast<double>(nodeBounds.max.x) - nodeBounds.min.x;
        const double dy = static_cast<double>(nodeBounds.max.y) - nodeBounds.min.y;
        const double dz = static_cast<double>(nodeBounds.max.z) - nodeBounds.min.z;
        const double diag = std::sqrt(dx * dx + dy * dy + dz * dz);
        const double px = static_cast<double>(camera.position.x) - centre.x;
        const double py = static_cast<double>(camera.position.y) - centre.y;
        const double pz = static_cast<double>(camera.position.z) - centre.z;
        const double dist = std::sqrt(px * px + py * py + pz * pz);
        const double fovyRad = static_cast<double>(camera.fovy) * (3.14159265358979323846 / 180.0);
        // Same rule as nosp_hier_features.py: a node at (or containing) the eye,
        // or a degenerate FOV, subtends the whole viewport.
        float projected = 1.0f;
        const double tanHalf = std::tan(fovyRad * 0.5);
        if (dist > 1e-12 && tanHalf > 1e-12) {
            projected = static_cast<float>(diag / (2.0 * dist * tanHalf));
        }
        if (!(projected > 0.0f)) projected = 0.0f;
        if (projected > 1.0f) projected = 1.0f;
        values[21] = projected;
    }

    // 20 (node depth / maxDepth), 22 (rayCount / rays^2) and 23 (node volume /
    // scene volume) are label-record quantities, not geometry: left at their
    // documented 0.0f defaults for the caller to patch.
}

void CameraFeatures::Fill(const Camera3D& camera, const BoundingBox& sceneBounds) noexcept {
    for (float& v : values) v = 0.0f;

    const float halfDiag = BoxHalfDiagonal(sceneBounds);
    const float radius = (std::isfinite(halfDiag) && halfDiag > 0.0f) ? halfDiag : 1.0f;
    const float invR = 1.0f / radius;
    const Vector3 centre = BoxCentre(sceneBounds);

    // 0-2: position relative to the scene centre.
    values[0] = (camera.position.x - centre.x) * invR;
    values[1] = (camera.position.y - centre.y) * invR;
    values[2] = (camera.position.z - centre.z) * invR;

    // 3-5: normalized look direction; raylib's forward for a degenerate
    // position/target pair is -Z.
    const Vector3 dir = NormalizeOr(Vector3{ camera.target.x - camera.position.x,
                                             camera.target.y - camera.position.y,
                                             camera.target.z - camera.position.z },
                                    Vector3{ 0.0f, 0.0f, -1.0f });
    values[3] = dir.x;
    values[4] = dir.y;
    values[5] = dir.z;

    // 6-8: normalized up; the world up is the fallback for a degenerate value.
    const Vector3 up = NormalizeOr(camera.up, Vector3{ 0.0f, 1.0f, 0.0f });
    values[6] = up.x;
    values[7] = up.y;
    values[8] = up.z;

    // 9: distance to the scene centre.
    const double px = static_cast<double>(camera.position.x) - centre.x;
    const double py = static_cast<double>(camera.position.y) - centre.y;
    const double pz = static_cast<double>(camera.position.z) - centre.z;
    values[9] = static_cast<float>(std::sqrt(px * px + py * py + pz * pz)) * invR;

    // 10: vertical field of view in radians.
    values[10] = camera.fovy * static_cast<float>(3.14159265358979323846 / 180.0);

    // 11: the view record's footprint — caller-patched (a per-view label).
}

// ===========================================================================
// RecursivePredictor
// ===========================================================================

struct RecursivePredictor::Impl {
    Config cfg{};
    bool   ready = false;
    bool   mock  = false;
    std::string lastError;

    // --- persistent batch buffers (allocated once, reused forever) ----------
    std::vector<float>        nodeFeatureBuf;  ///< [maxNodes * kNodeFeatureCount]
    std::vector<float>        cameraFeatureBuf;///< [maxNodes * kCameraFeatureCount]
    std::vector<std::int64_t> parentBuf;       ///< [maxNodes], -1 for roots
    std::vector<float>        axisLogitsBuf;   ///< [maxNodes * 3]
    std::vector<float>        tOffsetBuf;      ///< [maxNodes]
    std::vector<float>        isLeafBuf;       ///< [maxNodes]
    std::vector<NodeSplit>    splitScratch;    ///< [maxNodes]
    std::vector<NodeSplit>    levelMajorScratch; ///< [maxNodes]
    std::vector<float>        hiddenScratch;   ///< [maxNodes * kHiddenSize]
    std::vector<std::uint32_t> parentViewScratch; ///< [maxNodes] sentinel-form parent links
    std::vector<std::uint32_t> slotScratch;    ///< [maxNodes] row -> level-major slot (Predict)
    std::vector<double>       latencySamples;  ///< MeasureLatency, reserved up front

    void AllocateBatch() {
        const std::size_t n = cfg.maxNodes;
        nodeFeatureBuf.assign(n * kNodeFeatureCount, 0.0f);
        cameraFeatureBuf.assign(n * kCameraFeatureCount, 0.0f);
        parentBuf.assign(n, -1);
        axisLogitsBuf.assign(n * 3u, 0.0f);
        tOffsetBuf.assign(n, 0.5f);
        isLeafBuf.assign(n, 1.0f);
        splitScratch.assign(n, NodeSplit{});
        levelMajorScratch.assign(n, NodeSplit{});
        hiddenScratch.assign(n * kHiddenSize, 0.0f);
        parentViewScratch.assign(n, PartitionTree::kInvalidNode);
        slotScratch.assign(n, PartitionTree::kInvalidNode);
        latencySamples.reserve(4096);
    }

#if NOSP_RECURSIVE_PREDICTOR_HAS_ORT
    // --- ONNX Runtime session (RAII; the ORT headers never reach the header) --
    std::unique_ptr<Ort::Env>            env;
    std::unique_ptr<Ort::SessionOptions> sessionOptions;
    std::unique_ptr<Ort::Session>        session;
    std::unique_ptr<Ort::MemoryInfo>     memoryInfo;
    /// Persistent run options: constructing an Ort::RunOptions per call is both a
    /// heap allocation and an ORT API round trip, and StepLevel must do neither.
    std::unique_ptr<Ort::RunOptions>     runOptions;

    std::string  inputNames[3];
    std::string  outputNames[3];
    const char*  inputNamePtrs[3]  = { nullptr, nullptr, nullptr };
    const char*  outputNamePtrs[3] = { nullptr, nullptr, nullptr };
    std::vector<Ort::Value> inputs;
    std::vector<Ort::Value> outputs;
    std::int64_t shapeN24[2] = { 0, 24 };
    std::int64_t shapeN12[2] = { 0, 12 };
    std::int64_t shapeN[1]   = { 0 };
    std::int64_t shapeN3[2]  = { 0, 3 };
    std::int64_t shapeN1[2]  = { 0, 1 };
#endif
};

RecursivePredictor::RecursivePredictor() : impl_(std::make_unique<Impl>()) {
    impl_->AllocateBatch();
}

RecursivePredictor::RecursivePredictor(const Config& config) : impl_(std::make_unique<Impl>()) {
    Config cfg = config;
    // A graph batch of zero rows is not a batch, and the unrolled depth is
    // bounded by the frozen structure.
    if (cfg.maxNodes == 0) cfg.maxNodes = Config{}.maxNodes;
    if (cfg.maxDepth == 0) cfg.maxDepth = Config{}.maxDepth;
    if (cfg.maxDepth > PartitionTree::kMaxDepth) cfg.maxDepth = PartitionTree::kMaxDepth;
    impl_->cfg = cfg;
    impl_->AllocateBatch();
}

RecursivePredictor::~RecursivePredictor() = default;

RecursivePredictor::RecursivePredictor(RecursivePredictor&&) noexcept = default;
RecursivePredictor& RecursivePredictor::operator=(RecursivePredictor&&) noexcept = default;

const RecursivePredictor::Config& RecursivePredictor::GetConfig() const noexcept {
    return impl_->cfg;
}

bool RecursivePredictor::UsingMockStep() const noexcept {
    // No step function installed at all reports the mock as well: a consumer must
    // never mistake "nothing loaded" for a real session.
    if (impl_->mock || !impl_->ready) return true;
#if NOSP_RECURSIVE_PREDICTOR_HAS_ORT
    return impl_->session == nullptr;
#else
    return true; // no ONNX Runtime in this build: there is never a real session
#endif
}

bool RecursivePredictor::Load(const std::filesystem::path& onnxPath, std::string* outError) {
    impl_->lastError.clear();
    if (outError) outError->clear();

#if NOSP_RECURSIVE_PREDICTOR_HAS_ORT
    auto fail = [&](const std::string& message) {
        if (outError) *outError = message;
        impl_->lastError = message;
        impl_->ready = false;
        return false;
    };
    if (onnxPath.empty()) {
        impl_->mock = true;
        impl_->ready = true;
        return true;
    }
    if (!std::filesystem::exists(onnxPath)) {
        return fail("RecursivePredictor::Load: no such file: " + onnxPath.string() +
                    " (pass the exported step-graph model.onnx, or an empty path for the mock step).");
    }

    const std::size_t n = impl_->cfg.maxNodes;
    try {
        impl_->env = std::make_unique<Ort::Env>(ORT_LOGGING_LEVEL_WARNING,
                                                "nosp_recursive_predictor");
        impl_->sessionOptions = std::make_unique<Ort::SessionOptions>();
        impl_->sessionOptions->SetIntraOpNumThreads(1);
        impl_->sessionOptions->SetInterOpNumThreads(1);
        impl_->sessionOptions->SetGraphOptimizationLevel(
            GraphOptimizationLevel::ORT_ENABLE_ALL);
        // ONNX Runtime's file-path entry point takes ORTCHAR_T, which is wchar_t
        // on Windows: hand it the native wide form of the path (OnnxRuntimeBridge
        // does the same).
#if defined(_WIN32)
        const std::wstring modelPathWide = onnxPath.wstring();
        impl_->session = std::make_unique<Ort::Session>(*impl_->env,
                                                        modelPathWide.c_str(),
                                                        *impl_->sessionOptions);
#else
        const std::string modelPathNarrow = onnxPath.string();
        impl_->session = std::make_unique<Ort::Session>(*impl_->env,
                                                        modelPathNarrow.c_str(),
                                                        *impl_->sessionOptions);
#endif
        impl_->memoryInfo = std::make_unique<Ort::MemoryInfo>(
            Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault));
        impl_->runOptions = std::make_unique<Ort::RunOptions>();
    } catch (const Ort::Exception& e) {
        return fail(std::string("RecursivePredictor::Load: ONNX Runtime refused ") +
                    onnxPath.string() + ": " + e.what() +
                    " (expected the step graph of CONTRACT §4, opset 17, "
                    "nosp.contract=recursive-node-step/v1).");
    } catch (const std::exception& e) {
        return fail(std::string("RecursivePredictor::Load: cannot open ") + onnxPath.string() +
                    ": " + e.what() + ".");
    }

    const std::size_t inputCount  = impl_->session->GetInputCount();
    const std::size_t outputCount = impl_->session->GetOutputCount();
    if (inputCount != 3 || outputCount != 3) {
        return fail("RecursivePredictor::Load: the step graph must declare exactly 3 inputs "
                    "(node_features, camera_features, parent_index) and 3 outputs "
                    "(axis_logits, t_offset, is_leaf), but " + onnxPath.string() + " declares " +
                    std::to_string(inputCount) + " and " + std::to_string(outputCount) + ".");
    }

    Ort::AllocatorWithDefaultOptions allocator;
    const char* const kExpectedInputs[3]  = { "node_features", "camera_features", "parent_index" };
    const char* const kExpectedOutputs[3] = { "axis_logits", "t_offset", "is_leaf" };

    // Bind BY NAME, not by position (same policy as OnnxRuntimeBridge).
    int inputSlot[3]  = { -1, -1, -1 };
    int outputSlot[3] = { -1, -1, -1 };
    for (std::size_t i = 0; i < 3; ++i) {
        const std::string name = impl_->session->GetInputNameAllocated(i, allocator).get();
        for (int k = 0; k < 3; ++k) {
            if (name == kExpectedInputs[k]) inputSlot[k] = static_cast<int>(i);
        }
    }
    for (std::size_t i = 0; i < 3; ++i) {
        const std::string name = impl_->session->GetOutputNameAllocated(i, allocator).get();
        for (int k = 0; k < 3; ++k) {
            if (name == kExpectedOutputs[k]) outputSlot[k] = static_cast<int>(i);
        }
    }
    for (int k = 0; k < 3; ++k) {
        if (inputSlot[k] < 0) {
            return fail(std::string("RecursivePredictor::Load: the step graph has no input named '") +
                        kExpectedInputs[k] + "' (CONTRACT §4 freezes node_features[N,24] float32, "
                        "camera_features[N,12] float32, parent_index[N] int64).");
        }
        if (outputSlot[k] < 0) {
            return fail(std::string("RecursivePredictor::Load: the step graph has no output named '") +
                        kExpectedOutputs[k] + "' (CONTRACT §4 freezes axis_logits[N,3] float32, "
                        "t_offset[N,1] float32, is_leaf[N,1] float32).");
        }
    }

    // Shape/dtype validation. A dynamic batch dimension (-1) is accepted where
    // the static batch N is expected because this predictor always runs exactly
    // `maxNodes` rows; every other dimension must match exactly.
    auto tensorInfo = [&](bool isInput, std::size_t index, std::vector<std::int64_t>& shape,
                          int& elementType) -> bool {
        try {
            const Ort::TypeInfo info = isInput ? impl_->session->GetInputTypeInfo(index)
                                               : impl_->session->GetOutputTypeInfo(index);
            const auto tensor = info.GetTensorTypeAndShapeInfo();
            shape = tensor.GetShape();
            elementType = static_cast<int>(tensor.GetElementType());
            return true;
        } catch (const Ort::Exception&) {
            return false;
        }
    };
    // A dynamic batch dimension (-1) is accepted in the first position: this
    // predictor always runs exactly `maxNodes` rows. Every other dimension must
    // match the frozen shape exactly.
    auto shapeMatches = [](const std::vector<std::int64_t>& shape,
                           const std::vector<std::int64_t>& expected) {
        if (shape.size() != expected.size()) return false;
        for (std::size_t k = 0; k < expected.size(); ++k) {
            if (k == 0) {
                if (shape[k] != expected[k] && shape[k] != -1) return false;
            } else if (shape[k] != expected[k]) {
                return false;
            }
        }
        return true;
    };
    auto describe = [](const std::vector<std::int64_t>& shape) {
        std::string out = "[";
        for (std::size_t i = 0; i < shape.size(); ++i) {
            if (i != 0) out += ", ";
            out += std::to_string(shape[i]);
        }
        return out + "]";
    };

    struct TensorSpec {
        std::string               name;
        int                       slot = 0;
        std::vector<std::int64_t> shape;
        int                       dtype = 0;
    };

    const std::int64_t batch  = static_cast<std::int64_t>(n);
    const int          kFloat = static_cast<int>(ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT);
    const int          kInt64 = static_cast<int>(ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64);

    const std::vector<TensorSpec> expectedInputs = {
        { std::string(kExpectedInputs[0]),  inputSlot[0],  { batch, 24 }, kFloat },
        { std::string(kExpectedInputs[1]),  inputSlot[1],  { batch, 12 }, kFloat },
        { std::string(kExpectedInputs[2]),  inputSlot[2],  { batch },     kInt64 },
    };
    const std::vector<TensorSpec> expectedOutputs = {
        { std::string(kExpectedOutputs[0]), outputSlot[0], { batch, 3 }, kFloat },
        { std::string(kExpectedOutputs[1]), outputSlot[1], { batch, 1 }, kFloat },
        { std::string(kExpectedOutputs[2]), outputSlot[2], { batch, 1 }, kFloat },
    };

    auto validate = [&](const std::vector<TensorSpec>& specs, bool isInput) {
        for (const TensorSpec& spec : specs) {
            std::vector<std::int64_t> shape;
            int elementType = 0;
            if (!tensorInfo(isInput, static_cast<std::size_t>(spec.slot), shape, elementType)) {
                return fail(std::string("RecursivePredictor::Load: cannot read the tensor type of ") +
                            (isInput ? "input '" : "output '") + spec.name + "' in " +
                            onnxPath.string() + ".");
            }
            if (!shapeMatches(shape, spec.shape) || elementType != spec.dtype) {
                return fail(std::string("RecursivePredictor::Load: ") +
                            (isInput ? "input '" : "output '") + spec.name + "' is " +
                            describe(shape) + " dtype " + std::to_string(elementType) +
                            ", but CONTRACT §4 freezes it at " + describe(spec.shape) +
                            " dtype " + std::to_string(spec.dtype) + ".");
            }
        }
        return true;
    };
    if (!validate(expectedInputs, true)) return false;
    if (!validate(expectedOutputs, false)) return false;

    // Names are copied out of the session-owned allocator strings so the
    // const char* handed to Run() stays valid for the session's lifetime.
    impl_->inputNames[0]  = kExpectedInputs[0];
    impl_->inputNames[1]  = kExpectedInputs[1];
    impl_->inputNames[2]  = kExpectedInputs[2];
    impl_->outputNames[0] = kExpectedOutputs[0];
    impl_->outputNames[1] = kExpectedOutputs[1];
    impl_->outputNames[2] = kExpectedOutputs[2];
    for (int k = 0; k < 3; ++k) {
        impl_->inputNamePtrs[k]  = impl_->inputNames[k].c_str();
        impl_->outputNamePtrs[k] = impl_->outputNames[k].c_str();
    }

    impl_->shapeN24[0] = batch;
    impl_->shapeN12[0] = batch;
    impl_->shapeN[0]   = batch;
    impl_->shapeN3[0]  = batch;
    impl_->shapeN1[0]  = batch;

    try {
        // Pre-created input/output Values over the persistent buffers: after this
        // point StepLevel only memcpy()s into them and calls Run().
        impl_->inputs.clear();
        impl_->inputs.reserve(3);
        impl_->inputs.emplace_back(Ort::Value::CreateTensor<float>(
            *impl_->memoryInfo, impl_->nodeFeatureBuf.data(), impl_->nodeFeatureBuf.size(),
            impl_->shapeN24, 2));
        impl_->inputs.emplace_back(Ort::Value::CreateTensor<float>(
            *impl_->memoryInfo, impl_->cameraFeatureBuf.data(), impl_->cameraFeatureBuf.size(),
            impl_->shapeN12, 2));
        impl_->inputs.emplace_back(Ort::Value::CreateTensor<std::int64_t>(
            *impl_->memoryInfo, impl_->parentBuf.data(), impl_->parentBuf.size(),
            impl_->shapeN, 1));

        impl_->outputs.clear();
        impl_->outputs.reserve(3);
        impl_->outputs.emplace_back(Ort::Value::CreateTensor<float>(
            *impl_->memoryInfo, impl_->axisLogitsBuf.data(), impl_->axisLogitsBuf.size(),
            impl_->shapeN3, 2));
        impl_->outputs.emplace_back(Ort::Value::CreateTensor<float>(
            *impl_->memoryInfo, impl_->tOffsetBuf.data(), impl_->tOffsetBuf.size(),
            impl_->shapeN1, 2));
        impl_->outputs.emplace_back(Ort::Value::CreateTensor<float>(
            *impl_->memoryInfo, impl_->isLeafBuf.data(), impl_->isLeafBuf.size(),
            impl_->shapeN1, 2));
    } catch (const Ort::Exception& e) {
        return fail(std::string("RecursivePredictor::Load: cannot bind the batch buffers of ") +
                    onnxPath.string() + ": " + e.what() + ".");
    }

    impl_->mock = false;
    impl_->ready = true;
    return true;
#else
    // No ONNX Runtime in this build: the contract's deterministic mock step is
    // the step function, for any path (including a path that does not exist, so
    // the flow can smoke-test without a model).
    (void)onnxPath;
    impl_->mock = true;
    impl_->ready = true;
    return true;
#endif
}

bool RecursivePredictor::Ready() const noexcept {
    return impl_->ready;
}

bool RecursivePredictor::StepLevel(std::span<const float>         nodeFeatures,
                                   std::span<const float>         cameraFeatures,
                                   std::span<const std::uint32_t> parentIndex,
                                   std::span<float>               hiddenInOut,
                                   std::span<NodeSplit>           outSplits) noexcept {
    Impl& im = *impl_;
    if (!im.ready) return false;

    const std::size_t n = im.cfg.maxNodes;
    if (nodeFeatures.size() != n * kNodeFeatureCount) return false;
    if (cameraFeatures.size() != n * kCameraFeatureCount) return false;
    if (parentIndex.size() != n) return false;
    if (hiddenInOut.size() != n * kHiddenSize) return false;
    if (outSplits.size() != n) return false;

    // Parent links: kInvalidNode marks a root and becomes the graph's -1
    // (CONTRACT §4); any other link must address a row of this batch.
    for (std::size_t i = 0; i < n; ++i) {
        const std::uint32_t parent = parentIndex[i];
        if (parent == PartitionTree::kInvalidNode) {
            im.parentBuf[i] = -1;
        } else if (parent < n) {
            im.parentBuf[i] = static_cast<std::int64_t>(parent);
        } else {
            return false;
        }
    }

    if (im.mock) {
        // CONTRACT §2.2 mock step: a root splits along its dominant PCA axis at
        // t = 0.5; every non-root row is a leaf. Pure function of the batch.
        for (std::size_t i = 0; i < n; ++i) {
            NodeSplit split{};
            if (im.parentBuf[i] == -1) {
                const float* f = nodeFeatures.data() + i * kNodeFeatureCount;
                int axis = 0;
                for (int a = 1; a < 3; ++a) {
                    if (std::fabs(f[16 + a]) > std::fabs(f[16 + axis])) axis = a;
                }
                split.axis = axis;
                split.t = 0.5f;
            }
            outSplits[i] = split;
        }
        // hiddenInOut is documented as untouched (the §4 graph carries no hidden
        // tensor); the mock honours the same interface.
        (void)hiddenInOut;
        return true;
    }

#if NOSP_RECURSIVE_PREDICTOR_HAS_ORT
    // MeasureLatency hands in spans over these very buffers; std::copy onto its
    // own source range is undefined, so an aliased input is used in place.
    if (nodeFeatures.data() != im.nodeFeatureBuf.data()) {
        std::copy(nodeFeatures.begin(), nodeFeatures.end(), im.nodeFeatureBuf.begin());
    }
    if (cameraFeatures.data() != im.cameraFeatureBuf.data()) {
        std::copy(cameraFeatures.begin(), cameraFeatures.end(), im.cameraFeatureBuf.begin());
    }

    try {
        // The user-buffer Run overload: no output Values are created, no results
        // are copied, and the persistent RunOptions is reused.
        im.session->Run(*im.runOptions, im.inputNamePtrs, im.inputs.data(), 3,
                        im.outputNamePtrs, im.outputs.data(), 3);
    } catch (const Ort::Exception&) {
        return false;
    } catch (...) {
        return false;
    }

    for (std::size_t i = 0; i < n; ++i) {
        const float* logits = im.axisLogitsBuf.data() + i * 3u;
        const float  tRaw   = im.tOffsetBuf[i];
        const float  leaf   = im.isLeafBuf[i];
        if (!std::isfinite(logits[0]) || !std::isfinite(logits[1]) || !std::isfinite(logits[2]) ||
            !std::isfinite(tRaw) || !std::isfinite(leaf)) {
            return false; // a step graph that emits non-finite values is broken
        }
        NodeSplit split{};
        if (leaf < 0.5f) {
            int axis = 0;
            for (int a = 1; a < 3; ++a) {
                if (logits[a] > logits[axis]) axis = a; // ties keep the lowest axis
            }
            split.axis = axis;
            float t = tRaw;
            if (!(t > 0.0f)) t = 0.0f;
            if (t > 1.0f) t = 1.0f;
            split.t = t;
        }
        outSplits[i] = split;
    }
    (void)hiddenInOut; // §4 declares no hidden tensor; see the header.
    return true;
#else
    return false; // unreachable: the mock branch above always returns
#endif
}

bool RecursivePredictor::Predict(std::span<const float>   nodeFeatures,
                                 std::span<const float>   cameraFeatures,
                                 std::span<std::uint32_t> parentIndex,
                                 std::uint32_t            levels,
                                 PartitionTree&           outTree) noexcept {
    outTree.splits.clear();
    outTree.parent.clear();
    outTree.child.clear();
    outTree.depth = 0;

    Impl& im = *impl_;
    if (!im.ready) return false;
    if (levels == 0 || levels > PartitionTree::kMaxDepth) return false;

    const std::uint32_t internalNodes = (1u << levels) - 1u;
    if (internalNodes > im.cfg.maxNodes) return false;
    if (nodeFeatures.size() != static_cast<std::size_t>(im.cfg.maxNodes) * kNodeFeatureCount) {
        return false;
    }
    if (cameraFeatures.size() != static_cast<std::size_t>(im.cfg.maxNodes) * kCameraFeatureCount) {
        return false;
    }
    if (parentIndex.size() != im.cfg.maxNodes) return false;

    // Rows are laid out in the caller's order (preorder for a label tree), NOT
    // level-major: each row's tree slot comes from the parent links. Every slot
    // no row maps to stays a leaf.
    const std::uint32_t n = im.cfg.maxNodes;
    std::fill(im.levelMajorScratch.begin(), im.levelMajorScratch.begin() + internalNodes, NodeSplit{});
    AssignTreeSlots(std::span<const std::uint32_t>(parentIndex.data(), parentIndex.size()),
                    std::span<std::uint32_t>(im.slotScratch.data(), im.slotScratch.size()));

    // One StepLevel call per level, each over the caller's whole batch; the
    // rows whose slot lies on that level take that run's split. For a
    // stateless §4 graph every run yields the same per-row splits.
    const std::span<float> hidden(im.hiddenScratch.data(), im.hiddenScratch.size());
    const std::span<NodeSplit> splits(im.splitScratch.data(), im.splitScratch.size());
    for (std::uint32_t level = 0; level < levels; ++level) {
        if (!StepLevel(nodeFeatures, cameraFeatures, parentIndex, hidden, splits)) return false;
        const std::uint32_t first = (1u << level) - 1u;
        const std::uint32_t last  = (1u << (level + 1u)) - 1u;
        for (std::uint32_t i = 0; i < n; ++i) {
            const std::uint32_t slot = im.slotScratch[i];
            if (slot >= first && slot < last && slot < internalNodes) {
                im.levelMajorScratch[slot] = im.splitScratch[i];
            }
        }
    }

    outTree = BuildPredictedTree(
        std::span<const NodeSplit>(im.levelMajorScratch.data(), internalNodes), levels);
    return true;
}

bool RecursivePredictor::MeasureLatency(std::uint32_t levels, std::uint32_t iterations,
                                        LatencyStats& out) noexcept {
    out = LatencyStats{};
    Impl& im = *impl_;
    if (!im.ready) return false;
    if (levels == 0 || levels > PartitionTree::kMaxDepth || iterations == 0) return false;

    // Neutral batch: zero features, and only row 0 is a root. The measurement is
    // the inference path (one Run per level over N rows), not model quality.
    std::fill(im.nodeFeatureBuf.begin(), im.nodeFeatureBuf.end(), 0.0f);
    std::fill(im.cameraFeatureBuf.begin(), im.cameraFeatureBuf.end(), 0.0f);
    std::fill(im.parentViewScratch.begin(), im.parentViewScratch.end(), 0u);
    im.parentViewScratch[0] = PartitionTree::kInvalidNode;

    const std::span<const float> nodeFeat(im.nodeFeatureBuf.data(), im.nodeFeatureBuf.size());
    const std::span<const float> camFeat(im.cameraFeatureBuf.data(), im.cameraFeatureBuf.size());
    const std::span<const std::uint32_t> parentView(im.parentViewScratch.data(),
                                                    im.parentViewScratch.size());

    const std::span<float> hidden(im.hiddenScratch.data(), im.hiddenScratch.size());
    const std::span<NodeSplit> splits(im.splitScratch.data(), im.splitScratch.size());

    const std::uint32_t warmup = (im.cfg.warmupRuns == 0) ? 1u : im.cfg.warmupRuns;
    for (std::uint32_t w = 0; w < warmup; ++w) {
        if (!StepLevel(nodeFeat, camFeat, parentView, hidden, splits)) return false;
    }

    im.latencySamples.clear();
    im.latencySamples.reserve(iterations);
    for (std::uint32_t it = 0; it < iterations; ++it) {
        const auto start = std::chrono::steady_clock::now();
        for (std::uint32_t level = 0; level < levels; ++level) {
            if (!StepLevel(nodeFeat, camFeat, parentView, hidden, splits)) return false;
        }
        const auto stop = std::chrono::steady_clock::now();
        const double us =
            std::chrono::duration<double, std::micro>(stop - start).count();
        im.latencySamples.push_back(us);
    }

    // Nearest-rank percentiles on the sorted samples: index = ceil(p * n) - 1.
    std::vector<double>& s = im.latencySamples;
    std::sort(s.begin(), s.end());
    const auto percentile = [&s](double p) {
        if (s.empty()) return 0.0;
        const double rank = std::ceil(p * static_cast<double>(s.size()));
        std::size_t index = (rank <= 1.0) ? 0u : static_cast<std::size_t>(rank) - 1u;
        if (index >= s.size()) index = s.size() - 1u;
        return s[index];
    };
    double sum = 0.0;
    for (const double v : s) sum += v;
    out.meanUs = sum / static_cast<double>(s.size());
    out.p50Us = percentile(0.50);
    out.p99Us = percentile(0.99);
    return true;
}

} // namespace nosp::neural
