// Per-Instance View Bucket (idea 37), Stage 3 Item 1: the instance and the local view direction.
#include "PivbTestMesh.hpp"
#include "nosp/math/Geometry.hpp"
#include "nosp/pivb/InstanceRef.hpp"
#include "nosp/pivb/SharedBucket.hpp"

#include <cmath>
#include <cstdio>
#include <string>

using namespace nosp;
using namespace nosp::pivb;

PIVB_TEST_PREAMBLE

namespace {

benchmark::SceneInstance Make(float s, Vector3 axis, float angle, Vector3 t, const BoundingBox& local) {
    const Matrix m = MatrixMultiply(MatrixMultiply(MatrixScale(s, s, s), MatrixRotate(axis, angle)),
                                    MatrixTranslate(t.x, t.y, t.z));
    return benchmark::SceneInstance{m, math::TransformAABB(local, m)};
}

bool Near(Vector3 a, Vector3 b, float eps = 2e-4f) {
    return std::fabs(a.x - b.x) < eps && std::fabs(a.y - b.y) < eps && std::fabs(a.z - b.z) < eps;
}

} // namespace

int main() {
    SharedBucket bucket;
    bucket.localCentre = {-0.0168f, 0.1102f, -0.0015f};     // the bunny's off-origin centre
    bucket.localBounds = BoundingBox{{-0.1f, 0.03f, -0.06f}, {0.06f, 0.19f, 0.06f}};
    const Vector3 axis = Vector3Normalize({1.0f, 2.0f, -0.5f});
    std::string err;

    // ---- decomposition ----
    InstanceRef inst;
    const Vector3 t{3.0f, -2.0f, 5.0f};
    CHECK(MakeInstanceRef(Make(1.5f, axis, 0.7f, t, bucket.localBounds), bucket, inst, err));
    CHECK(inst.bucket == &bucket);
    CHECK(inst.activeVariant == kUnassigned);
    CHECK(std::fabs(inst.scale - 1.5f) < 1e-5f);
    CHECK(Near(inst.translation, t));
    const Vector3 p{0.4f, -0.2f, 0.9f};
    const Vector3 viaMatrix = Vector3Transform(p, inst.transform);
    const Vector3 viaParts = Vector3Add(Vector3Scale(inst.rotation.Apply(p), inst.scale), inst.translation);
    CHECK(Near(viaMatrix, viaParts));
    CHECK(Near(inst.rotation.ApplyTranspose(inst.rotation.Apply(p)), p));

    // ---- invariance: translating, uniformly scaling or rotating instance and camera together ----
    const Vector3 camera{9.0f, 4.0f, -6.0f};
    InstanceRef base;
    CHECK(MakeInstanceRef(Make(1.0f, axis, 0.7f, {0, 0, 0}, bucket.localBounds), bucket, base, err));
    Vector3 v0{};
    CHECK(LocalViewDirection(base, camera, v0));
    CHECK(std::fabs(Vector3Length(v0) - 1.0f) < 1e-5f);

    InstanceRef moved;
    const Vector3 shift{-7.0f, 11.0f, 2.5f};
    CHECK(MakeInstanceRef(Make(1.0f, axis, 0.7f, shift, bucket.localBounds), bucket, moved, err));
    Vector3 v1{};
    CHECK(LocalViewDirection(moved, Vector3Add(camera, shift), v1));
    CHECK(Near(v0, v1));

    InstanceRef scaled;
    CHECK(MakeInstanceRef(Make(2.0f, axis, 0.7f, {0, 0, 0}, bucket.localBounds), bucket, scaled, err));
    Vector3 v2{};
    CHECK(LocalViewDirection(scaled, Vector3Scale(camera, 2.0f), v2));
    CHECK(Near(v0, v2));

    const Matrix extra = MatrixRotate(Vector3Normalize({0.3f, -1.0f, 0.2f}), 1.1f);
    const Matrix combined = MatrixMultiply(base.transform, extra);
    InstanceRef rotated;
    CHECK(MakeInstanceRef({combined, math::TransformAABB(bucket.localBounds, combined)}, bucket, rotated, err));
    Vector3 v3{};
    CHECK(LocalViewDirection(rotated, Vector3Transform(camera, extra), v3));
    CHECK(Near(v0, v3));

    // ---- regression for the sketch's bug: normalize(invTransform * (camera - position)) ----
    // Identity rotation and scale, translated instance: the local camera is camera - t, and the direction starts at
    // the mesh centre, not at the instance origin.
    InstanceRef plain;
    const Vector3 place{20.0f, 0.0f, 0.0f};
    CHECK(MakeInstanceRef(Make(1.0f, {0, 1, 0}, 0.0f, place, bucket.localBounds), bucket, plain, err));
    const Vector3 close = Vector3Add(place, {0.3f, 0.2f, 0.1f});
    Vector3 v{};
    CHECK(LocalViewDirection(plain, close, v));
    const Vector3 expected = Vector3Normalize(Vector3Subtract(Vector3Subtract(close, place), bucket.localCentre));
    CHECK(Near(v, expected));
    const Vector3 sketch = Vector3Normalize(Vector3Transform(Vector3Subtract(close, place), plain.invTransform));
    CHECK(Vector3Length(Vector3Subtract(v, sketch)) > 0.5f);   // translation counted twice

    // ---- refusals ----
    const Matrix nonUniform = MatrixMultiply(MatrixScale(1.0f, 1.2f, 1.0f), MatrixTranslate(1.0f, 0.0f, 0.0f));
    InstanceRef refused;
    err.clear();
    CHECK(!MakeInstanceRef({nonUniform, bucket.localBounds}, bucket, refused, err));
    CHECK(!err.empty());
    const Matrix almost = MatrixScale(1.0f, 1.00002f, 1.0f);       // inside the 1e-4 limit
    CHECK(MakeInstanceRef({almost, bucket.localBounds}, bucket, refused, err));
    Matrix shear = MatrixIdentity();
    shear.m4 = 0.3f;
    shear.m5 = 0.95394f;                                           // unit length, not orthogonal to the x axis
    err.clear();
    CHECK(!MakeInstanceRef({shear, bucket.localBounds}, bucket, refused, err));
    CHECK(!err.empty());
    Matrix singular = MatrixIdentity();
    singular.m0 = 0.0f;
    CHECK(!MakeInstanceRef({singular, bucket.localBounds}, bucket, refused, err));

    // ---- camera at the centre ----
    const Vector3 centreWorld = Vector3Transform(bucket.localCentre, plain.transform);
    Vector3 untouched{1.0f, 2.0f, 3.0f};
    CHECK(!LocalViewDirection(plain, centreWorld, untouched));
    CHECK(untouched.x == 1.0f);
    InstanceRef noBucket;
    CHECK(!LocalViewDirection(noBucket, camera, untouched));

    static_assert(sizeof(InstanceRef) == 216, "sizeof pinned: no tree data in an instance");

    std::printf("pivb_instance_ref: %d checks, %d failures\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}
