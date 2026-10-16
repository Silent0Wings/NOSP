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

/// Triangle centroid c = (v0 + v1 + v2) / 3, summed in double and cast once.
/// Byte-for-byte the same formula as MeshSplitter.cpp's and
/// SplitConstrainedBuilder.cpp's local Centroid: MeshSplitter::ClassifyTriangles
/// decides a triangle's side from THIS centroid, so a band derived from any
/// other centroid definition could disagree with the partition it predicts.
[[nodiscard]] Vector3 BandCentroid(const Triangle& t) noexcept {
    const double x = (double(t.v0.x) + double(t.v1.x) + double(t.v2.x)) / 3.0;
    const double y = (double(t.v0.y) + double(t.v1.y) + double(t.v2.y)) / 3.0;
    const double z = (double(t.v0.z) + double(t.v1.z) + double(t.v2.z)) / 3.0;
    return Vector3{ float(x), float(y), float(z) };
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

// --- Geometry-derived band --------------------------------------------------

ViewDepthBand ComputeViewDepthBand(const ViewDepthInterval& interval,
                                   std::span<const Triangle> tris,
                                   float minRatio) noexcept {
    ViewDepthBand band;
    const float kMid = 0.5f * (kMinViewDepthT + kMaxViewDepthT);
    const auto degenerate = [&]() noexcept {
        band.tMin = kMid;
        band.tMax = kMid;
        band.degenerate = true;
        return band;
    };

    if (interval.degenerate || tris.empty()) return degenerate();

    // 1. Centroid depth extrema -- the exact quantity the partitioner tests
    //    (MeshSplitter::ClassifyTriangles partitions on centroid signed
    //    distance, i.e. on dSplit - z(centroid)). A non-finite centroid depth
    //    (NaN vertex) must not poison the extrema; classification routes it to
    //    the FAR side either way, so ignoring it here cannot hide a triangle
    //    from the partition.
    float zMin = std::numeric_limits<float>::infinity();
    float zMax = -std::numeric_limits<float>::infinity();
    for (const Triangle& tri : tris) {
        const float z = interval.DepthOf(BandCentroid(tri));
        if (!std::isfinite(z)) continue;
        zMin = std::min(zMin, z);
        zMax = std::max(zMax, z);
    }
    if (!(zMax > zMin)) return degenerate(); // no centroid depth range -> unsplittable

    // 2. Keep kViewDepthBandMargin (2%) of the geometry depth range clear of
    //    each end so float round-trip error in NormalizedDepth/DepthAt cannot
    //    push a plane ON a centroid depth, then express the window in slider
    //    space of THIS interval (t = 0 is the AABB-projected zNear, so the
    //    runtime's ClampViewDepthT/BuildViewDepthSplit contract is unchanged)
    //    and intersect it with the public outer clamp.
    const float margin = kViewDepthBandMargin * (zMax - zMin);
    const float tLo = interval.NormalizedDepth(zMin + margin);
    const float tHi = interval.NormalizedDepth(zMax - margin);
    if (!std::isfinite(tLo) || !std::isfinite(tHi)) return degenerate();
    band.tMin = std::clamp(tLo, kMinViewDepthT, kMaxViewDepthT);
    band.tMax = std::clamp(tHi, kMinViewDepthT, kMaxViewDepthT);
    if (!(band.tMin < band.tMax)) return degenerate(); // window outside the outer clamp

    // 3. Verify both endpoints against the REAL signed-distance arithmetic
    //    (BuildViewDepthSplit + SplitPlane::SignedDistance, exactly what
    //    ClassifyTriangles evaluates) and clamp inward until each side keeps
    //    at least minRatio of the triangles -- the SAME threshold
    //    MeshSplitter::ValidateSplit applies, so a band candidate passes the
    //    evaluator's whole pre-scoring guard, not just its non-emptiness half.
    //    left(t) is nondecreasing and right(t) nonincreasing in t -- both
    //    follow from IEEE-monotone dSplit(t) -- so proving
    //    left(tMin)/n >= minRatio and right(tMax)/n >= minRatio proves BOTH
    //    sides hold their share for EVERY t in [tMin, tMax], which is the
    //    band's contract. 24 inward halvings reach float resolution of the
    //    window; a window still failing then has no usable plane inside the
    //    outer clamp.
    const auto sideOk = [](std::uint32_t side, std::uint32_t total,
                           float ratio) noexcept {
        // Same float-division convention as MeshSplitter::ValidateSplit: a
        // share exactly equal to the ratio PASSES.
        return !(float(side) / float(total) < ratio);
    };
    const auto countAt = [&](float t, std::uint32_t& left, std::uint32_t& right) noexcept {
        const SplitPlane plane = BuildViewDepthSplit(interval, t);
        left = 0;
        right = 0;
        for (const Triangle& tri : tris) {
            if (plane.SignedDistance(BandCentroid(tri)) >= 0.0f) ++left;
            else ++right; // NaN lands right, matching ClassifyTriangles
        }
    };

    const float ratio = std::max(minRatio, 0.0f);
    const auto total = static_cast<std::uint32_t>(tris.size());
    std::uint32_t left = 0;
    std::uint32_t right = 0;
    bool lowerOk = false;
    bool upperOk = false;
    for (int iter = 0; iter < 24; ++iter) {
        countAt(band.tMin, left, right);
        lowerOk = sideOk(left, total, ratio);
        countAt(band.tMax, left, right);
        upperOk = sideOk(right, total, ratio);
        if (lowerOk && upperOk) break;
        if (!lowerOk) band.tMin = 0.5f * (band.tMin + band.tMax); // floor too low: raise it
        if (!upperOk) band.tMax = 0.5f * (band.tMin + band.tMax); // ceiling too high: lower it
        if (!(band.tMin < band.tMax)) break;
    }
    if (!lowerOk || !upperOk || !(band.tMin < band.tMax)) return degenerate();

    band.degenerate = false;
    return band;
}

std::uint32_t BuildViewDepthSweep(std::span<float> out, std::uint32_t numSteps,
                                  const ViewDepthBand& band) noexcept {
    // A degenerate band yields NO candidates rather than a row of planes that
    // would all fold the tree into one leaf: silence beats a poisoned sweep.
    if (band.degenerate || numSteps == 0 || out.empty()) return 0;

    const std::uint32_t n = std::min<std::uint32_t>(
        numSteps, static_cast<std::uint32_t>(out.size()));
    if (n == 1) {
        out[0] = band.tMin;
        return 1;
    }

    // Identical operation order to the outer-clamp overload (base + span *
    // (i * inv), endpoints pinned), so a band equal to the outer clamp
    // reproduces kViewDepthSweep bit-for-bit.
    const float span = band.tMax - band.tMin;
    const float inv = 1.0f / static_cast<float>(n - 1);
    for (std::uint32_t i = 0; i < n; ++i) {
        out[i] = band.tMin + span * (static_cast<float>(i) * inv);
    }
    out[0] = band.tMin;
    out[n - 1] = band.tMax;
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
    return BuildViewDepthSplitAtDistance(interval, interval.DepthAt(t));
}

SplitPlane BuildViewDepthSplitAtDistance(const ViewDepthInterval& interval, float dSplit) noexcept {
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

ViewDepthBoxSide ClassifyViewDepthBox(const ViewDepthInterval& interval,
                                      float tDepth,
                                      const BoundingBox& box) noexcept {
    if (interval.degenerate) return ViewDepthBoxSide::Near;
    if (!std::isfinite(box.min.x) || !std::isfinite(box.min.y) || !std::isfinite(box.min.z) ||
        !std::isfinite(box.max.x) || !std::isfinite(box.max.y) || !std::isfinite(box.max.z)) {
        return ViewDepthBoxSide::Near;
    }
    const Vector3 centre{ (box.min.x + box.max.x) * 0.5f, (box.min.y + box.max.y) * 0.5f,
                          (box.min.z + box.max.z) * 0.5f };
    const float ex = std::fabs(box.max.x - box.min.x) * 0.5f;
    const float ey = std::fabs(box.max.y - box.min.y) * 0.5f;
    const float ez = std::fabs(box.max.z - box.min.z) * 0.5f;
    const Vector3& v = interval.viewForward;
    const float radius = std::fabs(v.x) * ex + std::fabs(v.y) * ey + std::fabs(v.z) * ez;
    const float zc = interval.DepthOf(centre);
    const float dSplit = interval.DepthAt(ClampViewDepthT(tDepth));
    if (dSplit - (zc + radius) >= 0.0f) return ViewDepthBoxSide::Near;
    if (dSplit - (zc - radius) < 0.0f) return ViewDepthBoxSide::Far;
    return ViewDepthBoxSide::Straddle;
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
