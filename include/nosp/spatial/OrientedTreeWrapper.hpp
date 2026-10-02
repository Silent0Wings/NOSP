// Rotated-frame wrapper — todo `oriented-coordinate-transform`
// (sub-tasks: frame-construction, geometry-transform, frustum-transform,
// wrapper-adapter, parity-tests).
//
// Lets ANY axis-aligned SpatialIndex backend emulate oriented splits by
// driving it in a rotated, scene-centroid-centred local frame. The backend
// and its third-party library stay untouched — the whole point of the todo
// ("run oriented-partition experiments without modifying third-party
// libraries").
//
// Split of responsibilities:
//   * nosp::spatial::detail — the non-template geometric core (frame
//     construction, AABB / frustum / point transforms). Declared here,
//     implemented once in src/spatial/OrientedTreeWrapper.cpp so the maths
//     compile once, link into the test TU, and stay independently testable
//     without instantiating the template.
//   * OrientedIndex<Inner> — template adapter plumbing (storage, stats,
//     world-space exact recheck) that must live in this header.
//
// NOTE: the hierarchical inner backends (BVHIndex / OctreeIndex /
// UniformGridIndex) are not implemented yet in this repo (stubs), so the
// wrapper's pruning payoff is currently demonstrated against the test-local
// tree in tests/spatial/test_oriented_tree_wrapper.cpp.

#pragma once

#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <algorithm>
#include <cstddef>
#include <span>
#include <string>
#include <type_traits>
#include <vector>

namespace nosp::spatial {

/// Diagnostics proving the conservative-AABB path actually runs: every number
/// here is a running total accumulated since the last Build(), so tests can
/// show that inflation creates extra inner candidates and that the world-space
/// exact recheck throws them away.
struct WrapperStats {
    std::size_t candidateCount = 0;  ///< ids the transformed frustum admitted from the inner index
    std::size_t exactRejected = 0;   ///< candidates the world-space exact recheck discarded
    std::size_t inflatedObjects = 0; ///< objects whose local AABB grew beyond their world AABB
};

namespace detail {

/// Orthonormal frame of the rotated local coordinate system. Columns of the
/// implied rotation R = [tangent bitangent normal] map local -> world, so
/// x_world = centroid + R * x_local and R^T is the inverse (rows are the
/// basis vectors). The frame's local +Z axis IS the requested split normal.
struct OrientedFrame {
    Vector3 centroid{0.0f, 0.0f, 0.0f};     ///< rotation pivot: centre of the scene AABB
    Vector3 normal{0.0f, 0.0f, 1.0f};      ///< sanitized, unit; local +Z
    Vector3 tangent{1.0f, 0.0f, 0.0f};     ///< unit, perpendicular to normal
    Vector3 bitangent{0.0f, 1.0f, 0.0f};   ///< = normal x tangent (right-handed)
    /// Angle between the frame normal and the NEAREST world axis: 0 means the
    /// frame is axis-aligned (nothing to absorb), the worst case is
    /// acos(1/sqrt(3)) ~ 54.7 deg. Quantifies how much AABB inflation a scene
    /// may suffer under this frame.
    float rotationHeadroomRadians = 0.0f;
};

/// Build the frame: sanitize + normalize \p normal (zero / non-finite input is
/// replaced with +Z, the identity orientation), Gram-Schmidt a pole-safe
/// tangent against the LEAST-aligned world axis, derive the bitangent, and
/// pivot about the centre of \p sceneBounds. noexcept: never throws, never
/// returns NaN geometry for any input at all.
[[nodiscard]] OrientedFrame BuildFrame(const BoundingBox& sceneBounds,
                                       const Vector3& normal) noexcept;

/// Conservative local AABB: all 8 world corners -> local min/max. A world
/// AABB rotated out of the frame becomes an OBB, so the local AABB INFLATES —
/// expected and measurable (WrapperStats::inflatedObjects), never a source of
/// false negatives, only of extra inner candidates.
[[nodiscard]] BoundingBox ToLocalAabb(const BoundingBox& worldBox,
                                      const OrientedFrame& frame) noexcept;

/// Plane transform from x_world = centroid + R x_local substituted into
/// n·x + d = 0:  n_local = R^T n_world,  d_local = d_world + n_world·centroid.
/// Orthogonal R preserves |n|, so unit normals stay unit.
[[nodiscard]] Frustum ToLocalFrustum(const Frustum& worldFrustum,
                                     const OrientedFrame& frame) noexcept;

[[nodiscard]] Vector3 ToLocalPoint(const Vector3& worldPoint,
                                   const OrientedFrame& frame) noexcept;

[[nodiscard]] Vector3 ToWorldPoint(const Vector3& localPoint,
                                   const OrientedFrame& frame) noexcept;

/// True when the conservative local AABB genuinely outgrew the world AABB on
/// at least one axis (per-axis test: a pure volume test has no floor for the
/// flat/point boxes the degenerate presets contain). The slack absorbs
/// centroid-translation round-off — at most ~2 ulp of the translated
/// coordinates, i.e. < 1e-5 for scene coordinates below ~1e5 — while real
/// rotation inflates by O(extent), far above that, so genuine inflation is
/// always detected.
[[nodiscard]] inline bool IsInflatedAabb(const BoundingBox& worldBox,
                                         const BoundingBox& localBox) noexcept {
    const auto grew = [](float worldExtent, float localExtent) noexcept {
        return localExtent > worldExtent * 1.0001f + 1e-5f;
    };
    return grew(worldBox.max.x - worldBox.min.x, localBox.max.x - localBox.min.x) ||
           grew(worldBox.max.y - worldBox.min.y, localBox.max.y - localBox.min.y) ||
           grew(worldBox.max.z - worldBox.min.z, localBox.max.z - localBox.min.z);
}

/// Uniform construction path: forward the config when Inner can take it,
/// otherwise default-construct — keeps the template ctor single-expression.
template <class Inner>
[[nodiscard]] Inner MakeInnerFromConfig(const PartitionConfig& cfg) {
    if constexpr (std::is_constructible_v<Inner, const PartitionConfig&>) {
        return Inner(cfg);
    } else {
        (void)cfg;
        return Inner{};
    }
}

} // namespace detail

/// Adapter that drives an axis-aligned Inner backend in a rotated local frame.
///
/// Contract (suite-wide, inherited): Query() REPLACES visibleOutput with the
/// oracle's exact visible set in ascending id order, performs zero heap
/// allocations after one warm-up call (all scratch is reserved in Build()),
/// and degenerate inputs never throw.
///
/// Correctness: the local boxes ENCLOSE the transformed world boxes (see
/// ToLocalAabb) and point classification is invariant under the frame, so the
/// inner index can never miss a visible object — it may only over-report.
/// Every candidate is therefore exact-rechecked against the object's TRUE
/// world AABB with Frustum::Intersects before being emitted, which restores
/// oracle parity regardless of how much the local AABBs inflated.
template <class Inner>
class OrientedIndex final : public SpatialIndex {
public:
    /// Identity frame (no rotation, origin pivot until Build): a drop-in
    /// SpatialIndex whose results are identical to a raw Inner.
    OrientedIndex() = default;

    /// Rotation fixed at construction from a FULL normal vector (any
    /// direction, not just yaw). The pivot still depends on the object set, so
    /// the frame itself is realized in Build(); see SetOrientation for
    /// re-orienting afterwards.
    explicit OrientedIndex(const Vector3& localNormal, const PartitionConfig& cfg = {})
        : inner_(detail::MakeInnerFromConfig<Inner>(cfg)),
          requestedNormal_(localNormal) {}

    void Build(std::span<const BoundingBox> objects) override {
        if (objects.empty()) {
            // Release every buffer so MemoryUsage() honestly reports 0 for an
            // empty index (baseline-suite accounting pattern), and reset the
            // frame so a later Query cannot transform against a stale pivot.
            std::vector<BoundingBox>().swap(worldBoxes_);
            std::vector<BoundingBox>().swap(localBoxes_);
            std::vector<std::size_t>().swap(candidates_);
            stats_ = WrapperStats{};
            frame_ = detail::OrientedFrame{};
            inner_.Build({});
            return;
        }

        worldBoxes_.assign(objects.begin(), objects.end());

        // Scene centroid = centre of the UNION AABB of the object boxes:
        // derived from the object set, order-independent, one pass. (The mean
        // of box centres would weight a point box and a mansion box equally
        // and drift whenever ids duplicate geometry.)
        BoundingBox scene{};
        scene.min = worldBoxes_[0].min;
        scene.max = worldBoxes_[0].max;
        for (const BoundingBox& b : worldBoxes_) {
            scene.min.x = std::min(scene.min.x, b.min.x);
            scene.min.y = std::min(scene.min.y, b.min.y);
            scene.min.z = std::min(scene.min.z, b.min.z);
            scene.max.x = std::max(scene.max.x, b.max.x);
            scene.max.y = std::max(scene.max.y, b.max.y);
            scene.max.z = std::max(scene.max.z, b.max.z);
        }
        frame_ = detail::BuildFrame(scene, requestedNormal_);

        localBoxes_.resize(worldBoxes_.size());
        stats_ = WrapperStats{};
        for (std::size_t i = 0; i < worldBoxes_.size(); ++i) {
            localBoxes_[i] = detail::ToLocalAabb(worldBoxes_[i], frame_);
            if (detail::IsInflatedAabb(worldBoxes_[i], localBoxes_[i])) {
                ++stats_.inflatedObjects;
            }
        }

        // Scratch growth happens HERE and only here: Query() reuses this
        // reserve, and the inner index can never emit more than one id per
        // object, so candidates_.capacity() >= object count covers every
        // future query. That is the zero-allocation guarantee's foundation.
        candidates_.clear();
        candidates_.reserve(worldBoxes_.size());

        inner_.Build(std::span<const BoundingBox>(localBoxes_));
    }

    void Update(std::size_t id, const BoundingBox& bounds) override {
        // Unknown ids are ignored (same contract as the oracle): the index is
        // built over a fixed object set, silently growing it would break
        // id/index correspondence.
        if (id >= worldBoxes_.size()) return;

        const bool wasInflated = detail::IsInflatedAabb(worldBoxes_[id], localBoxes_[id]);
        worldBoxes_[id] = bounds;
        localBoxes_[id] = detail::ToLocalAabb(bounds, frame_);
        const bool nowInflated = detail::IsInflatedAabb(worldBoxes_[id], localBoxes_[id]);
        if (nowInflated && !wasInflated) {
            ++stats_.inflatedObjects;
        } else if (wasInflated && !nowInflated) {
            --stats_.inflatedObjects;
        }

        // The frame stays FROZEN across updates: recentering on the moved
        // geometry would shift every local box at once and invalidate the
        // inner structure wholesale. Correctness does not depend on the pivot
        // staying tight — the world-space exact recheck below tolerates any
        // (even stale) frame; only the amount of extra candidates drifts.
        inner_.Update(id, localBoxes_[id]);
    }

    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override {
        // Suite contract: Query REPLACES the output, never appends. clear()
        // keeps the caller's capacity, so this never allocates.
        visibleOutput.clear();

        const Frustum localFrustum = detail::ToLocalFrustum(frustum, frame_);
        inner_.Query(localFrustum, candidates_);

        stats_.candidateCount += candidates_.size();
        for (const std::size_t id : candidates_) {
            // Exact recheck in WORLD space against the object's true AABB —
            // this is what discards the conservative-AABB false positives and
            // preserves oracle parity no matter how much the frame inflated
            // the local geometry.
            if (id < worldBoxes_.size() && frustum.Intersects(worldBoxes_[id])) {
                visibleOutput.push_back(id);
            } else {
                ++stats_.exactRejected;
            }
        }
        // No dedupe pass: ids are object slots, so a correct inner index emits
        // each id at most once (both suite contract and the test-local tree's
        // ranges partition the id space). The sort only reorders what the
        // inner index returned, in place, allocation-free.
        std::sort(visibleOutput.begin(), visibleOutput.end());
    }

    [[nodiscard]] std::size_t MemoryUsage() const override {
        return inner_.MemoryUsage() +
               (worldBoxes_.capacity() + localBoxes_.capacity()) * sizeof(BoundingBox) +
               candidates_.capacity() * sizeof(std::size_t);
    }

    /// Storage-lifetime contract: the returned pointer must outlive the call,
    /// so the composed name lives in a thread_local string — never a
    /// temporary's c_str(). The inner name is re-compared each call (cheap for
    /// the per-type constant literals every backend here returns) so a future
    /// per-instance inner name cannot go stale; allocation failure inside the
    /// noexcept surface is caught and mapped to a static literal instead of
    /// calling std::terminate. The pointer stays valid until a later Name()
    /// call on this thread changes the composed string.
    [[nodiscard]] const char* Name() const noexcept override {
        static thread_local std::string composed;
        try {
            std::string wanted = "OrientedIndex(";
            wanted += inner_.Name();
            wanted += ")";
            if (composed != wanted) composed = std::move(wanted);
        } catch (...) {
            return "OrientedIndex";
        }
        return composed.c_str();
    }

    /// Running totals since the last Build() (mutable diagnostics counters —
    /// Query is const, but observing candidate/rejection traffic must not
    /// force callers into non-const handles).
    [[nodiscard]] const WrapperStats& Stats() const noexcept { return stats_; }

    /// Replace the requested normal. INVALIDATES the current build: the frame
    /// is realized against the object set in Build(), so the inner index is
    /// reset empty here and a stale oriented structure can never answer the
    /// next query — call Build() again to reorient.
    void SetOrientation(const Vector3& localNormal) {
        requestedNormal_ = localNormal;
        worldBoxes_.clear();
        localBoxes_.clear();
        candidates_.clear();
        stats_ = WrapperStats{};
        frame_ = detail::OrientedFrame{};
        inner_.Build({});
    }

private:
    Inner inner_{};
    Vector3 requestedNormal_{0.0f, 0.0f, 1.0f}; ///< +Z == identity rotation
    detail::OrientedFrame frame_{};             ///< identity until Build()
    std::vector<BoundingBox> worldBoxes_;       ///< true geometry for the exact recheck
    std::vector<BoundingBox> localBoxes_;       ///< conservative geometry fed to inner_
    mutable std::vector<std::size_t> candidates_; ///< inner Query scratch (reserved in Build)
    mutable WrapperStats stats_{};
};

} // namespace nosp::spatial
