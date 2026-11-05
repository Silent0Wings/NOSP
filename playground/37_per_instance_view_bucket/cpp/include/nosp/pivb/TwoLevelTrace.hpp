#pragma once
// Per-Instance View Bucket (idea 37), Stage 1 Item 6: counted two-level ray traversal and culling.
//
// Local traversal is TraverseCountedTree<true> and all culling is QueryCountedTree<true>. The only new counting site
// is the top-level ray walk, which copies the kernel's slab test, near-child rule and tmax shrink, and is pinned by
// test_two_level_trace. BuildCountedSahTree refuses an empty triangle span, so the top-level tree is built here with
// BinnedSAHSplitter::Evaluate over the instance boxes (plan Stage 2 Item 5, its stated fallback).
//
// World rays must have a unit direction: `t` is then a world distance, and tLocal = t / scale.
#include "nosp/Core.hpp"
#include "nosp/math/Frustum.hpp"
#include "nosp/pivb/InstanceRef.hpp"
#include "nosp/pivb/SharedBucket.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/CountedTree.hpp"

#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::pivb {

inline constexpr std::uint16_t kTopLeafSize = 4;    // the engine's default leaf
inline constexpr std::uint32_t kTopMaxDepth = 48;   // the engine's default depth cap

struct TwoLevelStats {
    std::uint64_t topNodeTests = 0, instanceBoxTests = 0, localBoxTests = 0, triTests = 0;
    [[nodiscard]] double Composite() const noexcept;      // every box test at Ct, every triangle test at Ci
    [[nodiscard]] double TopComposite() const noexcept;   // top-level part only
    [[nodiscard]] double LocalComposite() const noexcept; // local part only
};

struct TwoLevelHit {
    float t = -1.0f;
    std::uint32_t instance = 0, prim = 0;
};

struct TopLevel {
    spatial::CountedTree tree;
    std::vector<BoundingBox> instanceBoxes;
};

enum class RayVariantRule : std::uint8_t { InstanceActive, PerRay, StaticTree };

struct TwoLevelScratch {
    spatial::CountedScratch top, local;
    spatial::CullScratch topCull, localCull;
    std::vector<std::uint32_t> visibleInstances, visibleLocal;

    /// Sized for the top tree and the largest tree of the bucket. Frame paths then allocate nothing.
    void Reserve(const TopLevel& topLevel, const SharedBucket& bucket);
    [[nodiscard]] bool IsReservedFor(const TopLevel& topLevel, const SharedBucket& bucket) const noexcept;
};

/// false: no instances, or an instance without a valid world box.
[[nodiscard]] bool BuildTopLevel(std::span<const InstanceRef> instances, TopLevel& out, std::string& err);

/// o' = invTransform * o, d' = normalize(R^T d). Normalized on purpose: an unnormalized direction would keep t equal
/// to the world t, but it would scale the determinant inside TriIntersect (design_intent.md section 3.1).
[[nodiscard]] Ray ToLocalRay(const InstanceRef& instance, const Ray& worldRay) noexcept;

[[nodiscard]] TwoLevelHit TraceTwoLevel(const TopLevel& topLevel, std::span<const InstanceRef> instances,
                                        const Ray& worldRay, RayVariantRule rule, TwoLevelScratch& scratch,
                                        TwoLevelStats& stats) noexcept;

/// Oracle: the closest hit over all instances and all triangles, through the same ray conversion and TriIntersect.
[[nodiscard]] TwoLevelHit BruteForceTwoLevel(std::span<const InstanceRef> instances, const Ray& worldRay) noexcept;

/// n_l = R^T n, d_l = (n . t + d) / s, so the local signed distance is the world one over s.
[[nodiscard]] math::Frustum LocalFrustum(const math::Frustum& world, const InstanceRef& instance) noexcept;

/// Visible instances, then one local query per visible instance on its active variant (or the static tree).
/// `top` receives the first level's counters, `local` the sum of the second level's.
void CullTwoLevel(const TopLevel& topLevel, std::span<const InstanceRef> instances, const math::Frustum& world,
                  bool useStatic, TwoLevelScratch& scratch, spatial::CullStats& top, spatial::CullStats& local) noexcept;

/// One instance's local query, for the oracle check: ids land in scratch.visibleLocal[0 .. visibleCount).
void CullOneInstance(const InstanceRef& instance, const math::Frustum& world, bool useStatic, TwoLevelScratch& scratch,
                     std::uint32_t& visibleCount, spatial::CullStats* stats) noexcept;

} // namespace nosp::pivb
