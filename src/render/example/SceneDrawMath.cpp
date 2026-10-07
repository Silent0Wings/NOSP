// SceneDrawMath -- see include/nosp/render/example/SceneDrawMath.hpp.
//
// Pure geometry. No Raylib include, no window, no allocation.

#include "nosp/render/example/SceneDrawMath.hpp"

#include <algorithm>
#include <array>

namespace nosp::render::example {

namespace {

/// Sutherland-Hodgman scratch capacity: a quad clipped by six half-spaces yields
/// at most ten vertices (four corners plus one per face).
constexpr std::size_t kScratchCapacity = 16;

/// Clip a convex polygon by one half-space. `inside(p) <= 0` keeps `p`.
/// Returns the number of vertices written to `out`.
template <typename InsideFn>
std::size_t ClipHalfSpace(const Vec3* in, std::size_t inCount, Vec3* out,
                          InsideFn inside) noexcept {
    std::size_t outCount = 0;
    const auto emit = [&](const Vec3& p) {
        if (outCount < kScratchCapacity) out[outCount] = p;
        ++outCount;
    };

    for (std::size_t i = 0; i < inCount; ++i) {
        const Vec3 current = in[i];
        const Vec3 next = in[(i + 1) % inCount];
        const float distanceCurrent = inside(current);
        const float distanceNext = inside(next);

        if (distanceCurrent <= 0.0f) {
            emit(current);
        }
        const bool crossesInto = distanceCurrent < 0.0f && distanceNext > 0.0f;
        const bool crossesOutOf = distanceCurrent > 0.0f && distanceNext < 0.0f;
        if (crossesInto || crossesOutOf) {
            const float t = distanceCurrent / (distanceCurrent - distanceNext);
            emit(current + (next - current) * t);
        }
    }
    return std::min(outCount, kScratchCapacity);
}

/// Perspective basis: a unit forward, a unit right and a unit up.
struct FrustumBasis {
    Vec3 forward{ 0.0f, 0.0f, -1.0f };
    Vec3 right{ 1.0f, 0.0f, 0.0f };
    Vec3 up{ 0.0f, 1.0f, 0.0f };
    bool valid = false;
};

FrustumBasis MakeFrustumBasis(const Vec3& forward, const Vec3& up) noexcept {
    FrustumBasis basis{};
    basis.forward = Normalize(forward);
    if (LengthSq(basis.forward) < 0.5f) return basis;

    Vec3 right = Cross(basis.forward, up);
    if (LengthSq(right) < 1e-20f) return basis;
    basis.right = Normalize(right);
    basis.up = Cross(basis.right, basis.forward);
    basis.valid = true;
    return basis;
}

} // namespace

std::size_t ClipPlaneQuadToAabb(const Plane3& plane, const Box3& box,
                                std::span<Vec3> out) noexcept {
    if (out.size() < 3) return 0;

    const float normalLength = Length(plane.normal);
    if (!(normalLength > 1e-20f)) return 0;
    if (!(box.max.x >= box.min.x) || !(box.max.y >= box.min.y) || !(box.max.z >= box.min.z)) {
        return 0;
    }

    const float inverseLength = 1.0f / normalLength;
    const Vec3 normal = plane.normal * inverseLength;
    const float offset = plane.d * inverseLength; // plane: dot(normal, x) == offset

    const Vec3 boxCenter = BoxCenter(box);
    const float boxRadius = BoxRadius(box);
    if (!(boxRadius > 0.0f)) return 0;

    // Project the box centre onto the plane: the quad's centre.
    const Vec3 center = boxCenter - normal * (Dot(normal, boxCenter) - offset);

    const Vec3 helper = (std::fabs(normal.x) < 0.9f) ? Vec3{ 1.0f, 0.0f, 0.0f }
                                                     : Vec3{ 0.0f, 1.0f, 0.0f };
    const Vec3 axisU = Normalize(Cross(normal, helper));
    if (LengthSq(axisU) < 0.5f) return 0;
    const Vec3 axisV = Cross(normal, axisU);

    // Half-extent = the full box diagonal. Every cross-section point is within
    // that distance of `center` (its distance from the box centre is at most the
    // half diagonal, and so is the centre-to-plane distance when they meet), so
    // the quad contains the whole cross-section and clipping is exact.
    const float extent = 2.0f * boxRadius;

    std::array<Vec3, kScratchCapacity> bufferA{};
    std::array<Vec3, kScratchCapacity> bufferB{};
    bufferA[0] = center - axisU * extent - axisV * extent;
    bufferA[1] = center + axisU * extent - axisV * extent;
    bufferA[2] = center + axisU * extent + axisV * extent;
    bufferA[3] = center - axisU * extent + axisV * extent;
    std::size_t count = 4;

    // The six box faces as half-spaces: inside means `dot(n, p) + o <= 0`.
    struct Face {
        Vec3 normal;
        float offset;
    };
    const Face faces[6] = {
        { { 1.0f, 0.0f, 0.0f }, -box.max.x },
        { { -1.0f, 0.0f, 0.0f }, box.min.x },
        { { 0.0f, 1.0f, 0.0f }, -box.max.y },
        { { 0.0f, -1.0f, 0.0f }, box.min.y },
        { { 0.0f, 0.0f, 1.0f }, -box.max.z },
        { { 0.0f, 0.0f, -1.0f }, box.min.z },
    };

    Vec3* readBuffer = bufferA.data();
    Vec3* writeBuffer = bufferB.data();
    for (const Face& face : faces) {
        const Vec3 faceNormal = face.normal;
        const float faceOffset = face.offset;
        count = ClipHalfSpace(readBuffer, count, writeBuffer, [&](const Vec3& p) {
            return Dot(faceNormal, p) + faceOffset;
        });
        std::swap(readBuffer, writeBuffer);
        if (count < 3) return 0;
    }
    const Vec3* source = readBuffer;

    // Reject a degenerate cross-section: a plane that only grazes an edge or a
    // corner produces a polygon with no area, which is not a quad. The threshold
    // is a fraction of the box's cross-section scale so it never rejects a
    // genuinely thin cut.
    Vec3 areaNormal{};
    for (std::size_t i = 1; i + 1 < count; ++i) {
        areaNormal = areaNormal + Cross(source[i] - source[0], source[i + 1] - source[0]);
    }
    const float areaScale = std::max(boxRadius, 1.0e-6f);
    if (!(Length(areaNormal) > 1.0e-6f * areaScale * areaScale)) return 0;

    const std::size_t written = std::min(count, out.size());
    for (std::size_t i = 0; i < written; ++i) {
        out[i] = source[i];
    }
    return written;
}

std::size_t FrustumCorners(float fovyDeg, float aspect, float nearDist, float farDist,
                           const Vec3& position, const Vec3& target, const Vec3& up,
                           std::span<Vec3> out) noexcept {
    if (out.size() < 8) return 0;
    if (!(aspect > 0.0f) || !(nearDist > 0.0f) || !(farDist > 0.0f)) return 0;

    const FrustumBasis basis = MakeFrustumBasis(target - position, up);
    if (!basis.valid) return 0;

    const float tanHalfFovy = std::tan(fovyDeg * kDegToRad * 0.5f);

    for (std::size_t plane = 0; plane < 2; ++plane) {
        const float distance = (plane == 0) ? nearDist : farDist;
        const float halfHeight = tanHalfFovy * distance;
        const float halfWidth = halfHeight * aspect;
        const Vec3 center = position + basis.forward * distance;
        const Vec3 alongRight = basis.right * halfWidth;
        const Vec3 alongUp = basis.up * halfHeight;

        out[plane * 4 + 0] = center - alongRight - alongUp; // bottom-left
        out[plane * 4 + 1] = center + alongRight - alongUp; // bottom-right
        out[plane * 4 + 2] = center + alongRight + alongUp; // top-right
        out[plane * 4 + 3] = center - alongRight + alongUp; // top-left
    }
    return 8;
}

bool ApplyOrbitInput(OrbitCameraState& state, const OrbitInput& input,
                     const OrbitInputProfile& profile) noexcept {
    bool changed = false;

    // Rotation first (drag), then dolly (wheel), matching the legacy handler's
    // order. The yaw sign is the +X vs +Z origin conversion pinned by the parity
    // test; see OrbitInputProfile::yawSign.
    if ((input.buttonsDown & profile.buttonMask) != 0 &&
        (input.dx != 0.0f || input.dy != 0.0f)) {
        state.yawRad += profile.yawSign * input.dx * profile.radiansPerPixel;
        state.pitchRad = std::clamp(state.pitchRad + input.dy * profile.radiansPerPixel,
                                    -profile.pitchLimitRad, profile.pitchLimitRad);
        changed = true;
    }

    if (input.wheel != 0.0f) {
        if (profile.dolly == DollyMode::Additive) {
            state.distance = std::clamp(state.distance - input.wheel * profile.dollyStep,
                                        profile.minDistance, profile.maxDistance);
        } else {
            state.distance = std::clamp(state.distance * (1.0f - input.wheel * profile.dollyStep),
                                        profile.minDistance, profile.maxDistance);
        }
        changed = true;
    }

    return changed;
}

std::size_t BuildRayFan(float fovyDeg, float aspect, float nearDist, const Vec3& position,
                        const Vec3& target, const Vec3& up, std::uint32_t gridSide,
                        std::span<RayFanRay> out) noexcept {
    if (gridSide == 0) return 0;
    const std::size_t total = static_cast<std::size_t>(gridSide) * static_cast<std::size_t>(gridSide);
    if (out.size() < total) return 0;
    if (!(aspect > 0.0f) || !(nearDist > 0.0f)) return 0;

    const FrustumBasis basis = MakeFrustumBasis(target - position, up);
    if (!basis.valid) return 0;

    const float tanHalfFovy = std::tan(fovyDeg * kDegToRad * 0.5f);
    const float halfHeight = tanHalfFovy * nearDist;
    const float halfWidth = halfHeight * aspect;

    std::size_t written = 0;
    for (std::uint32_t row = 0; row < gridSide; ++row) {
        const float ty = (gridSide == 1)
                             ? 0.0f
                             : (2.0f * (static_cast<float>(row) + 0.5f) /
                                    static_cast<float>(gridSide) -
                                1.0f);
        for (std::uint32_t col = 0; col < gridSide; ++col) {
            const float tx = (gridSide == 1)
                                 ? 0.0f
                                 : (2.0f * (static_cast<float>(col) + 0.5f) /
                                        static_cast<float>(gridSide) -
                                    1.0f);
            const Vec3 point = position + basis.forward * nearDist + basis.right * (tx * halfWidth) +
                               basis.up * (ty * halfHeight);
            out[written].origin = position;
            out[written].direction = Normalize(point - position);
            ++written;
        }
    }
    return written;
}

} // namespace nosp::render::example
