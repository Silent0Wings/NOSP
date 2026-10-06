#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace nosp::spatial {
namespace {

/// Depth of \p p along \p forward, measured from \p origin:
/// z = dot(forward, p - origin), written out component-wise.
///
/// Spelled out rather than routed through raymath so the arithmetic order is
/// fixed and visible: the unit tests recompute this projection with their own
/// local math and compare exactly, and a library helper may reassociate.
[[nodiscard]] constexpr float ProjectDepth(const Vector3& forward,
                                           const Vector3& origin,
                                           const Vector3& p) noexcept {
    return forward.x * (p.x - origin.x)
         + forward.y * (p.y - origin.y)
         + forward.z * (p.z - origin.z);
}

/// Unit camera look direction. Returns false when the pose carries no usable
/// direction: position == target, or either end is non-finite.
[[nodiscard]] bool TryUnitForward(const Camera3D& camera, Vector3& out) noexcept {
    const float dx = camera.target.x - camera.position.x;
    const float dy = camera.target.y - camera.position.y;
    const float dz = camera.target.z - camera.position.z;
    const float lenSq = dx * dx + dy * dy + dz * dz;
    if (!std::isfinite(lenSq) || lenSq <= 0.0f) return false;

    const float len = std::sqrt(lenSq);
    if (!std::isfinite(len) || len <= kMinViewDepthExtent) return false;

    const float inv = 1.0f / len;
    out = Vector3{ dx * inv, dy * inv, dz * inv };
    return true;
}

[[nodiscard]] bool IsFiniteBox(const BoundingBox& box) noexcept {
    return std::isfinite(box.min.x) && std::isfinite(box.min.y) && std::isfinite(box.min.z)
        && std::isfinite(box.max.x) && std::isfinite(box.max.y) && std::isfinite(box.max.z);
}

} // namespace

// --- ViewDepthInterval -----------------------------------------------------

float ViewDepthInterval::DepthOf(const Vector3& x) const noexcept {
    return ProjectDepth(viewForward, cameraPos, x);
}

float ViewDepthInterval::DepthAt(float tDepth) const noexcept {
    // No clamping: a caller extrapolating on purpose (a sweep that runs past
    // the band, say) gets the honest linear extension rather than a surprise
    // at the boundary. BuildViewDepthSplit is where the band is enforced.
    return zNear + tDepth * depthExtent;
}

float ViewDepthInterval::NormalizedDepth(float distance) const noexcept {
    if (!(depthExtent > kMinViewDepthExtent)) {
        return 0.5f * (kMinViewDepthT + kMaxViewDepthT); // band midpoint (0.5)
    }
    return (distance - zNear) / depthExtent;
}

// --- Sweep generation ------------------------------------------------------

std::uint32_t BuildViewDepthSweep(std::span<float> out, std::uint32_t numSteps) noexcept {
    if (numSteps == 0 || out.empty()) return 0;

    const std::uint32_t n = std::min<std::uint32_t>(
        numSteps, static_cast<std::uint32_t>(out.size()));
    if (n == 1) {
        out[0] = kMinViewDepthT;
        return 1;
    }

    const float span = kMaxViewDepthT - kMinViewDepthT;
    const float inv = 1.0f / static_cast<float>(n - 1);
    for (std::uint32_t i = 0; i < n; ++i) {
        out[i] = kMinViewDepthT + span * (static_cast<float>(i) * inv);
    }
    // Pin both endpoints: the last sample would otherwise land one ULP off
    // kMaxViewDepthT for step counts whose reciprocal is inexact.
    out[0] = kMinViewDepthT;
    out[n - 1] = kMaxViewDepthT;
    return n;
}

// --- Camera / bounds ingestion ---------------------------------------------

Vector3 ComputeViewForward(const Camera3D& camera) noexcept {
    Vector3 forward{};
    if (TryUnitForward(camera, forward)) return forward;
    // Raylib's own convention for "no direction": looking down world -Z.
    // Deterministic and unit-length, so every downstream projection stays
    // finite even though the pose itself is unusable.
    return Vector3{ 0.0f, 0.0f, -1.0f };
}

float ClampViewDepthT(float tDepth) noexcept {
    // NaN first: `std::clamp` propagates NaN (both comparisons are false), and a
    // NaN slider would make every signed-distance comparison false, silently
    // collapsing the partition to one side instead of failing loudly.
    if (!std::isfinite(tDepth)) return 0.5f * (kMinViewDepthT + kMaxViewDepthT);
    if (tDepth < kMinViewDepthT) return kMinViewDepthT;
    if (tDepth > kMaxViewDepthT) return kMaxViewDepthT;
    return tDepth;
}

ViewDepthInterval ComputeViewDepthInterval(const Camera3D& camera,
                                           const BoundingBox& bounds) noexcept {
    ViewDepthInterval interval;
    interval.cameraPos = camera.position;

    Vector3 forward{};
    const bool haveForward = TryUnitForward(camera, forward);
    interval.viewForward = haveForward ? forward : Vector3{ 0.0f, 0.0f, -1.0f };

    const bool inverted = bounds.min.x > bounds.max.x
                       || bounds.min.y > bounds.max.y
                       || bounds.min.z > bounds.max.z;
    if (!haveForward || !IsFiniteBox(bounds) || inverted) {
        // No usable direction, or a box with no interior to project. Report a
        // zeroed interval; `degenerate` tells the partitioner to keep every
        // primitive on one side rather than invent a plane.
        interval.zNear = 0.0f;
        interval.zFar = 0.0f;
        interval.depthExtent = 0.0f;
        interval.degenerate = true;
        return interval;
    }

    // All 8 corners, not just the two along the forward axis: for an arbitrary
    // look direction the extremes of the projection are attained at corners
    // that vary with the direction's sign pattern, so every corner is visited.
    float zMin = std::numeric_limits<float>::infinity();
    float zMax = -std::numeric_limits<float>::infinity();
    for (int c = 0; c < 8; ++c) {
        const Vector3 corner{
            (c & 1) ? bounds.max.x : bounds.min.x,
            (c & 2) ? bounds.max.y : bounds.min.y,
            (c & 4) ? bounds.max.z : bounds.min.z,
        };
        const float z = ProjectDepth(interval.viewForward, interval.cameraPos, corner);
        zMin = std::min(zMin, z);
        zMax = std::max(zMax, z);
    }

    interval.zNear = zMin;
    interval.zFar = zMax;
    interval.depthExtent = zMax - zMin;
    // A camera inside the box is NOT degenerate: zNear is simply negative,
    // which is a perfectly good interval to slide a plane through.
    interval.degenerate = !(interval.depthExtent > kMinViewDepthExtent);
    return interval;
}

// --- Plane construction ----------------------------------------------------

SplitPlane BuildViewDepthSplit(const ViewDepthInterval& interval, float tDepth) noexcept {
    const float t = ClampViewDepthT(tDepth);
    const float dSplit = interval.DepthAt(t);

    // n = -viewForward gives h(x) = dot(n, x) - d = dSplit - z(x), so h >= 0 is
    // the NEAR side and MeshSplitter's "left = h >= 0" convention applies
    // unchanged. d = -(dot(viewForward, cameraPos) + dSplit).
    const Vector3 n{ -interval.viewForward.x, -interval.viewForward.y, -interval.viewForward.z };
    const float d = -(ProjectDepth(interval.viewForward,
                                   Vector3{ 0.0f, 0.0f, 0.0f },
                                   interval.cameraPos) + dSplit);
    return SplitPlane::Oriented(n, d);
}

// --- Point classification --------------------------------------------------

ViewDepthSide ClassifyViewDepthPoint(const ViewDepthInterval& interval,
                                    float tDepth,
                                    const Vector3& point) noexcept {
    const float dSplit = interval.DepthAt(ClampViewDepthT(tDepth));
    // h = dSplit - z, matching BuildViewDepthSplit. Exactly-on-plane is NEAR;
    // a NaN depth fails the >= test and lands FAR, which is MeshSplitter's
    // NaN policy (a NaN primitive must not silently join the culled side).
    const float h = dSplit - interval.DepthOf(point);
    return (h >= 0.0f) ? ViewDepthSide::Near : ViewDepthSide::Far;
}

// --- Partitioning ----------------------------------------------------------

ViewDepthPartitionResult PartitionTrianglesViewDepth(std::span<const Triangle> tris,
                                                     std::span<std::uint32_t> indices,
                                                     const ViewDepthInterval& interval,
                                                     float tDepth) noexcept {
    ViewDepthPartitionResult result;
    result.tDepth = ClampViewDepthT(tDepth);
    result.splitDistance = interval.DepthAt(result.tDepth);
    result.plane = BuildViewDepthSplit(interval, result.tDepth);
    result.degenerate = interval.degenerate;

    const std::uint32_t total = static_cast<std::uint32_t>(indices.size());

    if (interval.degenerate) {
        // Keep every index on the NEAR side instead of dropping or stranding
        // any: the union of the two child ranges must always be the complete
        // input set, which is what oracle parity against BruteForceIndex rests
        // on. Nothing is reordered, so the input order survives intact.
        result.stats = MeshSplitter::ComputeStats(tris, indices, total);
        return result;
    }

    // The whole partition is one std::partition over the caller's index buffer
    // (zero heap allocation, deterministic for identical inputs) plus one tight
    // box pass -- both reused from MeshSplitter rather than reimplemented.
    std::uint32_t nearCount = 0;
    MeshSplitter::ClassifyTriangles(result.plane, tris, indices, nearCount);
    result.stats = MeshSplitter::ComputeStats(tris, indices, nearCount);
    return result;
}

} // namespace nosp::spatial
