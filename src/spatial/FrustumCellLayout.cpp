// Variant C of the partitioner-gradient cell layout: screen tile x view-depth slice
// (plan_partitioner_gradient_frustum_cells.md Stage 1 Item 1, Stage 2 Items 1-3).
// See FrustumCellLayout.hpp for the geometry and the overhead contract.

#include "nosp/spatial/FrustumCellLayout.hpp"

#include <cmath>

namespace nosp::spatial {
namespace {

constexpr float kPi = 3.14159265358979323846f;
constexpr float kMinDirectionLength = 1e-12f;

/// A ray whose direction has less forward component than this never crosses a
/// slice plane in practice; it is kept in the slice of its origin.
constexpr float kMinForwardComponent = 1e-12f;

[[nodiscard]] inline Vector3 Sub(Vector3 a, Vector3 b) noexcept {
    return Vector3{ a.x - b.x, a.y - b.y, a.z - b.z };
}

[[nodiscard]] inline float Dot(Vector3 a, Vector3 b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

[[nodiscard]] inline Vector3 Cross(Vector3 a, Vector3 b) noexcept {
    return Vector3{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}

[[nodiscard]] inline Vector3 Normalize(Vector3 v, bool& ok) noexcept {
    const float len = std::sqrt(Dot(v, v));
    if (!(len > kMinDirectionLength)) {
        ok = false;
        return Vector3{ 0.0f, 0.0f, 0.0f };
    }
    const float inv = 1.0f / len;
    ok = true;
    return Vector3{ v.x * inv, v.y * inv, v.z * inv };
}

[[nodiscard]] inline Vector3 AddScaled(Vector3 a, Vector3 b, float s) noexcept {
    return Vector3{ a.x + b.x * s, a.y + b.y * s, a.z + b.z * s };
}

[[nodiscard]] inline Vector3 Negate(Vector3 v) noexcept {
    return Vector3{ -v.x, -v.y, -v.z };
}

/// The camera basis exactly as the shared extractor builds it
/// (`MakeFrustumFromCamera`), so tile planes and the full frustum agree.
struct CameraBasis {
    Vector3 forward{};
    Vector3 right{};
    Vector3 up{};
    float tanHalfV = 0.0f;
    float tanHalfH = 0.0f;
    bool ok = false;
};

[[nodiscard]] CameraBasis MakeBasis(const LayoutFrame& frame) noexcept {
    CameraBasis basis;
    if (!(frame.camera.fovy > 0.0f)) return basis;
    bool ok = false;
    basis.forward = Normalize(Sub(frame.camera.target, frame.camera.position), ok);
    if (!ok) return basis;
    basis.right = Normalize(Cross(basis.forward, frame.camera.up), ok);
    if (!ok) return basis;
    basis.up = Cross(basis.right, basis.forward);
    basis.tanHalfV = std::tan(frame.camera.fovy * kPi / 180.0f * 0.5f);
    basis.tanHalfH = basis.tanHalfV * ((frame.aspect > 0.0f) ? frame.aspect : 1.0f);
    basis.ok = true;
    return basis;
}

[[nodiscard]] inline FrustumPlane PlaneThroughEye(Vector3 normal, Vector3 eye) noexcept {
    return FrustumPlane{ normal, -Dot(normal, eye) };
}

[[nodiscard]] inline std::uint32_t ClampIndex(float scaled, std::uint32_t count) noexcept {
    if (!(scaled > 0.0f)) return 0; // also catches NaN
    const float top = static_cast<float>(count - 1);
    if (scaled >= top + 1.0f) return count - 1;
    const auto index = static_cast<std::uint32_t>(std::floor(scaled));
    return (index < count) ? index : count - 1;
}

} // namespace

FrustumCellLayout::FrustumCellLayout(const FrustumCellConfig& config)
    : config_(config) {
    if (config_.tiles < kFrustumCellMinTiles) config_.tiles = kFrustumCellMinTiles;
    if (config_.tiles > kFrustumCellMaxTiles) config_.tiles = kFrustumCellMaxTiles;
    if (config_.slices < kFrustumCellMinSlices) config_.slices = kFrustumCellMinSlices;
    if (config_.slices > kFrustumCellMaxSlices) config_.slices = kFrustumCellMaxSlices;
    if (config_.spacing != SliceSpacing::Uniform && config_.spacing != SliceSpacing::Log) {
        config_.spacing = SliceSpacing::Uniform;
    }
}

std::uint32_t FrustumCellLayout::CellOf(std::uint32_t tileX,
                                        std::uint32_t tileY,
                                        std::uint32_t slice) const noexcept {
    const std::uint32_t tx = (tileX < config_.tiles) ? tileX : (config_.tiles - 1);
    const std::uint32_t ty = (tileY < config_.tiles) ? tileY : (config_.tiles - 1);
    const std::uint32_t s = (slice < config_.slices) ? slice : (config_.slices - 1);
    return (ty * config_.tiles + tx) * config_.slices + s;
}

std::uint32_t FrustumCellLayout::TileXOf(std::uint32_t cell) const noexcept {
    return (cell / config_.slices) % config_.tiles;
}

std::uint32_t FrustumCellLayout::TileYOf(std::uint32_t cell) const noexcept {
    return (cell / config_.slices / config_.tiles) % config_.tiles;
}

std::uint32_t FrustumCellLayout::SliceOf(std::uint32_t cell) const noexcept {
    return cell % config_.slices;
}

float FrustumCellLayout::SliceBoundary(const LayoutFrame& frame, std::uint32_t s) const noexcept {
    const float nearD = frame.sliceNear;
    const float farD = frame.sliceFar;
    if (s == 0) return nearD;
    if (s >= config_.slices) return (farD > nearD) ? farD : nearD;
    if (!(farD > nearD)) return nearD; // degenerate range: every interior boundary collapses

    const float fraction = static_cast<float>(s) / static_cast<float>(config_.slices);
    if (config_.spacing == SliceSpacing::Log) {
        const float floorD = kLogSliceEpsilon * frame.sceneRadius;
        const float base = (nearD > floorD) ? nearD : floorD;
        if (base > 0.0f && farD > base) {
            return base * std::pow(farD / base, fraction);
        }
        // No room for a geometric progression: fall back to uniform.
    }
    return nearD + (farD - nearD) * fraction;
}

void FrustumCellLayout::TileOfRay(const Ray& ray, const LayoutFrame& frame,
                                  std::uint32_t& tileX, std::uint32_t& tileY) const noexcept {
    tileX = 0;
    tileY = 0;
    const CameraBasis basis = MakeBasis(frame);
    if (!basis.ok) return;
    const float dz = Dot(ray.direction, basis.forward);
    if (!(dz > kMinForwardComponent)) return;

    // Normalized window coordinates in [-1, 1]; screen x grows to the right,
    // tile rows grow DOWNWARD (row 0 is the top), matching CellFrusta.
    const float u = Dot(ray.direction, basis.right) / (dz * basis.tanHalfH);
    const float v = Dot(ray.direction, basis.up) / (dz * basis.tanHalfV);
    const float T = static_cast<float>(config_.tiles);
    tileX = ClampIndex((u + 1.0f) * 0.5f * T, config_.tiles);
    tileY = ClampIndex((1.0f - v) * 0.5f * T, config_.tiles);
}

std::uint32_t FrustumCellLayout::SegmentRay(const Ray& ray,
                                            const LayoutFrame& frame,
                                            std::span<CellSegment> out) const noexcept {
    const std::uint32_t S = config_.slices;
    if (out.size() < S) return 0; // a truncated list would under-count: refuse

    std::uint32_t tileX = 0;
    std::uint32_t tileY = 0;
    TileOfRay(ray, frame, tileX, tileY);

    // View depth along the ray: depth(t) = depth0 + t * dz.
    const CameraBasis basis = MakeBasis(frame);
    const Vector3 forward = basis.ok ? basis.forward : Vector3{ 0.0f, 0.0f, -1.0f };
    const float depth0 = Dot(Sub(ray.position, frame.camera.position), forward);
    const float dz = Dot(ray.direction, forward);

    if (!(dz > kMinForwardComponent)) {
        // The ray never advances in depth: it stays in the slice of its origin.
        std::uint32_t slice = 0;
        while (slice + 1 < S && depth0 >= SliceBoundary(frame, slice + 1)) ++slice;
        if (!(frame.farT > frame.nearT)) return 0;
        out[0] = CellSegment{ CellOf(tileX, tileY, slice), frame.nearT, frame.farT };
        return 1;
    }

    std::uint32_t written = 0;
    float segMin = frame.nearT;
    for (std::uint32_t s = 0; s < S; ++s) {
        float segMax = frame.farT;
        if (s + 1 < S) {
            const float crossing = (SliceBoundary(frame, s + 1) - depth0) / dz;
            if (crossing < segMax) segMax = crossing;
        }
        if (segMax > segMin) {
            out[written++] = CellSegment{ CellOf(tileX, tileY, s), segMin, segMax };
            segMin = segMax;
        }
        // An empty slice leaves segMin where it was, so the next segment starts
        // exactly where the previous non-empty one ended: no gap, no overlap.
    }
    return written;
}

void FrustumCellLayout::CellFrusta(const LayoutFrame& frame,
                                   std::span<CellFrustum> out) const noexcept {
    const std::uint32_t total = CellCount();
    if (out.size() < total) return;

    const CameraBasis basis = MakeBasis(frame);
    if (!basis.ok) {
        for (std::uint32_t i = 0; i < total; ++i) {
            out[i].cell = i;
            out[i].frustum = frame.full;
            out[i].active = false;
        }
        return;
    }

    const Vector3 eye = frame.camera.position;
    const Vector3 forward = basis.forward;
    const float eyeDepth = Dot(forward, eye);
    const std::uint32_t T = config_.tiles;
    const std::uint32_t S = config_.slices;
    const float invT = 1.0f / static_cast<float>(T);
    bool ok = false;

    for (std::uint32_t ty = 0; ty < T; ++ty) {
        // Row 0 is the top of the window: v runs from +1 (top) to -1 (bottom).
        const float vTop = 1.0f - 2.0f * static_cast<float>(ty) * invT;
        const float vBottom = 1.0f - 2.0f * static_cast<float>(ty + 1) * invT;
        // Outer edges reuse the shared extractor's planes verbatim.
        const FrustumPlane top = (ty == 0)
            ? frame.full.planes[3]
            : PlaneThroughEye(Normalize(AddScaled(Negate(basis.up), forward, vTop * basis.tanHalfV), ok), eye);
        const FrustumPlane bottom = (ty + 1 == T)
            ? frame.full.planes[2]
            : PlaneThroughEye(Normalize(AddScaled(basis.up, forward, -vBottom * basis.tanHalfV), ok), eye);

        for (std::uint32_t tx = 0; tx < T; ++tx) {
            const float uLeft = -1.0f + 2.0f * static_cast<float>(tx) * invT;
            const float uRight = -1.0f + 2.0f * static_cast<float>(tx + 1) * invT;
            const FrustumPlane left = (tx == 0)
                ? frame.full.planes[0]
                : PlaneThroughEye(Normalize(AddScaled(basis.right, forward, -uLeft * basis.tanHalfH), ok), eye);
            const FrustumPlane right = (tx + 1 == T)
                ? frame.full.planes[1]
                : PlaneThroughEye(Normalize(AddScaled(Negate(basis.right), forward, uRight * basis.tanHalfH), ok), eye);

            for (std::uint32_t s = 0; s < S; ++s) {
                const std::uint32_t cell = CellOf(tx, ty, s);
                const float tNear = SliceBoundary(frame, s);
                const float tFar = SliceBoundary(frame, s + 1);

                CellFrustum& cf = out[cell];
                cf.cell = cell;
                cf.frustum.planes[0] = left;
                cf.frustum.planes[1] = right;
                cf.frustum.planes[2] = bottom;
                cf.frustum.planes[3] = top;
                cf.frustum.planes[4] = (s == 0)
                    ? frame.full.planes[4]
                    : FrustumPlane{ forward, -(eyeDepth + tNear) };
                cf.frustum.planes[5] = (s + 1 == S)
                    ? frame.full.planes[5]
                    : FrustumPlane{ Negate(forward), eyeDepth + tFar };
                // An interior slab of zero thickness holds no volume. The first
                // and last slabs extend to the full near/far planes and are
                // always kept, so the active cells still cover the full frustum.
                const bool interior = (s > 0) && (s + 1 < S);
                cf.active = !(interior && !(tFar > tNear));
            }
        }
    }
}

void FrustumCellLayout::CountOverhead(const Ray& ray,
                                      const LayoutFrame& frame,
                                      TraversalStats& stats) const noexcept {
    // No test of its own: the per-slice restarts are kernel work, booked as
    // overhead by the labeler (ChargesRepeatQueriesAsOverhead).
    (void)ray;
    (void)frame;
    (void)stats;
}

void FrustumCellLayout::CountOverhead(const LayoutFrame& frame,
                                      CullStats& stats) const noexcept {
    // Same: per-cell root re-tests and duplicate object tests are kernel work.
    (void)frame;
    (void)stats;
}

} // namespace nosp::spatial
