// Per-Instance View Bucket (idea 37), Stage 2 Item 2: the instance and its local view direction.
#include "nosp/pivb/InstanceRef.hpp"

#include "nosp/pivb/SharedBucket.hpp"

#include <algorithm>
#include <cmath>

namespace nosp::pivb {

namespace {
constexpr float kMaxScaleSpread = 1e-4f;   // relative, between the three axis lengths
constexpr float kMaxShear = 1e-3f;         // |cos| between two normalized axes
constexpr float kMinCentreDistance = 1e-6f;
} // namespace

bool MakeInstanceRef(const benchmark::SceneInstance& instance, const SharedBucket& bucket, InstanceRef& out,
                     std::string& err) {
    const Matrix& m = instance.transform;
    const Vector3 cx{m.m0, m.m1, m.m2}, cy{m.m4, m.m5, m.m6}, cz{m.m8, m.m9, m.m10};
    const float sx = Vector3Length(cx), sy = Vector3Length(cy), sz = Vector3Length(cz);
    const float largest = std::max({sx, sy, sz});
    if (!(largest > 0.0f) || !(std::min({sx, sy, sz}) > 0.0f)) {
        err = "MakeInstanceRef: singular transform";
        return false;
    }
    if (largest - std::min({sx, sy, sz}) > kMaxScaleSpread * largest) {
        err = "MakeInstanceRef: non-uniform scale";
        return false;
    }
    const Vector3 ux = Vector3Scale(cx, 1.0f / sx), uy = Vector3Scale(cy, 1.0f / sy), uz = Vector3Scale(cz, 1.0f / sz);
    if (std::fabs(Vector3DotProduct(ux, uy)) > kMaxShear || std::fabs(Vector3DotProduct(ux, uz)) > kMaxShear ||
        std::fabs(Vector3DotProduct(uy, uz)) > kMaxShear) {
        err = "MakeInstanceRef: sheared transform";
        return false;
    }
    out = InstanceRef{};
    out.bucket = &bucket;
    out.transform = m;
    out.invTransform = MatrixInvert(m);
    out.rotation.m[0] = ux.x; out.rotation.m[1] = ux.y; out.rotation.m[2] = ux.z;
    out.rotation.m[3] = uy.x; out.rotation.m[4] = uy.y; out.rotation.m[5] = uy.z;
    out.rotation.m[6] = uz.x; out.rotation.m[7] = uz.y; out.rotation.m[8] = uz.z;
    out.translation = {m.m12, m.m13, m.m14};
    out.scale = (sx + sy + sz) / 3.0f;
    out.worldBounds = instance.worldBounds;
    out.activeVariant = kUnassigned;
    return true;
}

bool LocalViewDirection(const InstanceRef& instance, Vector3 cameraPos, Vector3& v) noexcept {
    if (instance.bucket == nullptr) return false;
    // The full inverse is applied to a POINT. Applying it to (camera - position), as the first sketch did, would count
    // the translation twice; and the origin is the mesh centre, not the instance origin.
    const Vector3 p = Vector3Transform(cameraPos, instance.invTransform);
    const Vector3 d = Vector3Subtract(p, instance.bucket->localCentre);
    const float len = Vector3Length(d);
    if (!(len >= kMinCentreDistance)) return false;
    v = Vector3Scale(d, 1.0f / len);
    return true;
}

} // namespace nosp::pivb
