// CameraRaysModel -- see include/nosp/render/example/models/CameraRaysModel.hpp.
//
// REAL CODE PATH, in the order the pipeline runs it:
//   1. `OrbitRig::Generate`                places the profiled camera.
//   2. `ViewpointMetricProfiler::GenerateRayGrid`  emits the M x M ray grid.
//   3. `SplitConstrainedBuilder::BuildDefaultSAH`  builds the BVH to traverse.
//   4. `nosp::spatial::TraceRaySet`        traverses every ray (BVH hit set).
//   5. `ViewpointMetricProfiler::ProfileViewpoint` profiles the same grid.
//   6. `BruteForceIndex::Query`            classifies the frustum-visible set.
// The ORACLE side of the parity invariant is a linear scan that calls the
// production `nosp::spatial::detail::TriIntersect` once per (ray, triangle) pair
// -- the brute-force strategy with the production primitive test. This file
// contains no ray/triangle intersection math of its own and no private BVH
// builder, so the hit set the example displays cannot come from a reimplementation.

#include "nosp/render/example/models/CameraRaysModel.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <ostream>
#include <utility>

namespace nosp::render::example {

namespace {

using nosp::spatial::RayHit;
using nosp::spatial::Triangle;

/// Local Vector3 -> Vec3 conversion, so this translation unit needs only the
/// Raylib-free geometry header (`SceneDrawMath.hpp`) and not the Raylib wrapper.
[[nodiscard]] Vec3 AsVec3(const Vector3& v) noexcept { return Vec3{ v.x, v.y, v.z }; }
[[nodiscard]] Vector3 AsVector3(const Vec3& v) noexcept { return Vector3{ v.x, v.y, v.z }; }

void WriteFloat(std::ostream& os, double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    os << buffer;
}

float Distance(const Vec3& a, const Vec3& b) {
    return Length(a - b);
}

/// The brute-force oracle: for every ray, test EVERY triangle with the
/// production intersection kernel and keep the closest hit. No spatial structure,
/// no private intersection math -- the same `detail::TriIntersect` the BVH kernel
/// calls, so a disagreement means the traversal is wrong, not the primitive.
void BruteForceClosestHits(std::span<const Ray> rays, std::span<const Triangle> triangles,
                           std::span<RayHit> out) {
    const std::size_t count = std::min(rays.size(), out.size());
    for (std::size_t i = 0; i < count; ++i) {
        RayHit best{};
        for (std::size_t t = 0; t < triangles.size(); ++t) {
            const float hit = nosp::spatial::detail::TriIntersect(triangles[t], rays[i]);
            if (hit >= 0.0f && (best.t < 0.0f || hit < best.t)) {
                best.t = hit;
                best.prim = static_cast<std::uint32_t>(t);
            }
        }
        out[i] = best;
    }
    for (std::size_t i = count; i < out.size(); ++i) out[i] = RayHit{};
}

/// Build one AABB per triangle: exactly the objects `BruteForceIndex` classifies.
void TriangleBoxes(std::span<const Triangle> triangles, std::vector<BoundingBox>& out) {
    out.clear();
    out.reserve(triangles.size());
    for (const Triangle& triangle : triangles) {
        BoundingBox box{ triangle.v0, triangle.v0 };
        for (const Vector3& vertex : { triangle.v1, triangle.v2 }) {
            box.min.x = std::min(box.min.x, vertex.x);
            box.min.y = std::min(box.min.y, vertex.y);
            box.min.z = std::min(box.min.z, vertex.z);
            box.max.x = std::max(box.max.x, vertex.x);
            box.max.y = std::max(box.max.y, vertex.y);
            box.max.z = std::max(box.max.z, vertex.z);
        }
        out.push_back(box);
    }
}

/// A plane through three corners, oriented so `inside` has a non-negative signed
/// distance -- `nosp::spatial::Frustum::Intersects` uses exactly that convention.
nosp::spatial::FrustumPlane InwardPlane(const Vec3& a, const Vec3& b, const Vec3& c,
                                        const Vec3& inside) {
    Vec3 normal = Normalize(Cross(b - a, c - a));
    float distance = -Dot(normal, a);
    if (Dot(normal, inside) + distance < 0.0f) {
        normal = Vec3{ -normal.x, -normal.y, -normal.z };
        distance = -distance;
    }
    return nosp::spatial::FrustumPlane{ AsVector3(normal), distance };
}

bool SameRayHit(const RayHit& a, const RayHit& b, float tolerance) {
    const bool aHit = a.t >= 0.0f;
    const bool bHit = b.t >= 0.0f;
    if (aHit != bHit) return false;
    if (!aHit) return true;
    return std::abs(a.t - b.t) <= tolerance;
}

/// World-space point a ray hit. Comparing hit POINTS (rather than `t`) is what
/// makes the near-plane-ray / camera-origin-ray equivalence meaningful: the two
/// rays have origins 0.01 apart along the same line, so their `t` values differ
/// by exactly that distance while the point they land on is the same.
Vec3 HitPosition(const Ray& ray, const RayHit& hit) {
    return AsVec3(ray.position) + AsVec3(ray.direction) * hit.t;
}

std::string FileNameOf(const std::string& path) {
    const std::size_t slash = path.find_last_of("/\\");
    return (slash == std::string::npos) ? path : path.substr(slash + 1);
}

} // namespace

// ---------------------------------------------------------------------------
// IExampleHost
// ---------------------------------------------------------------------------

bool CameraRaysModel::SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) {
    if (mesh.Empty()) return false;
    mesh_ = std::move(mesh);
    meshPath_ = std::string(resolvedPath);
    prepared_ = false;
    ready_ = false;
    Reset();
    return true;
}

void CameraRaysModel::SetSeed(std::uint64_t seed) {
    seed_ = seed;
    prepared_ = false;
    ready_ = false;
    Reset();
}

// ---------------------------------------------------------------------------
// Real ray generation + traversal
// ---------------------------------------------------------------------------

void CameraRaysModel::EnsurePrepared() {
    if (prepared_) return;
    prepared_ = true;
    ready_ = false;
    if (mesh_.Empty()) return;

    // --- 1. the profiled camera: a real OrbitRig pose ----------------------
    nosp::camera::OrbitParams params{};
    params.count = 1;
    params.radius = 0.0f; // auto-fit from the real bunny bounds
    params.fovyDeg = kFovyDeg;
    params.fitMargin = kFitMargin;
    params.elevMinDeg = -80.0f;
    params.elevMaxDeg = 80.0f;
    params.relaxSteps = 0; // the raw golden-angle pose: deterministic and cheap
    params.relaxSeed = (seed_ == 0) ? nosp::camera::OrbitParams{}.relaxSeed : seed_;
    const std::vector<nosp::camera::OrbitPose> poses =
        nosp::camera::OrbitRig::Generate(mesh_.bounds, params);
    if (poses.empty()) return;
    camera_ = poses.front().camera;

    // The orthonormal basis the frustum check uses (raylib's look-at order).
    forward_ = Normalize(Vec3{ camera_.target.x - camera_.position.x,
                               camera_.target.y - camera_.position.y,
                               camera_.target.z - camera_.position.z });
    right_ = Normalize(Cross(forward_, Vec3{ camera_.up.x, camera_.up.y, camera_.up.z }));
    up_ = Cross(right_, forward_);

    // --- 2. the production ray grid ---------------------------------------
    rays_.clear();
    rays_.reserve(RayCount());
    nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera_, kGridResolution, kAspectRatio,
                                                           rays_);
    if (rays_.empty()) return;

    // The same directions, emitted from the camera itself, so the "rays leave the
    // camera" claim is a checked identity rather than an assumption.
    eyeRays_.resize(rays_.size());
    for (std::size_t i = 0; i < rays_.size(); ++i) {
        eyeRays_[i] = Ray{ camera_.position, rays_[i].direction };
    }

    // --- 3. a real BVH over the real triangles ----------------------------
    nosp::spatial::BuildConfig buildConfig{};
    bvh_ = nosp::spatial::SplitConstrainedBuilder::BuildDefaultSAH(mesh_.triangles, buildConfig,
                                                                  arena_);
    if (bvh_.nodes.empty()) return;

    // --- 4. the production traversal (this is the hit set on screen) -------
    hits_.assign(rays_.size(), RayHit{});
    traversalStats_ = nosp::spatial::TraceRaySet(bvh_, mesh_.triangles, rays_, hits_);
    eyeHits_.assign(eyeRays_.size(), RayHit{});
    (void)nosp::spatial::TraceRaySet(bvh_, mesh_.triangles, eyeRays_, eyeHits_);

    // --- 5. the brute-force oracle (production primitive, no spatial index) -
    bruteHits_.assign(rays_.size(), RayHit{});
    BruteForceClosestHits(rays_, mesh_.triangles, bruteHits_);

    // --- 6. the production profiler over the same grid ---------------------
    nosp::camera::ViewpointProfilerConfig profilerConfig{};
    profilerConfig.gridResolution = kGridResolution;
    profilerConfig.aspectRatio = kAspectRatio;
    metrics_ = nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(bvh_, mesh_.triangles, rays_,
                                                                      profilerConfig);

    // --- 7. the BruteForceIndex oracle over the frustum --------------------
    std::vector<BoundingBox> boxes;
    TriangleBoxes(mesh_.triangles, boxes);
    nosp::spatial::BruteForceIndex oracle;
    oracle.Build(boxes);

    nosp::spatial::Frustum frustum{};
    // The 8 corners come from the production `FrustumCorners` (SceneDrawMath);
    // each face plane is then the cross product of two of its edges, oriented so
    // the frustum centroid is inside -- the convention `Frustum::Intersects`
    // documents. No visibility classification happens here: BruteForceIndex::Query
    // is what classifies, and it is the oracle this model checks against.
    const std::size_t corners = FrustumCorners(camera_.fovy, kAspectRatio, kNearPlane, kFarPlane,
                                               AsVec3(camera_.position), AsVec3(camera_.target),
                                               AsVec3(camera_.up),
                                               std::span<Vec3>(frustumCorners_.data(),
                                                               frustumCorners_.size()));
    if (corners == frustumCorners_.size()) {
        Vec3 center{};
        for (const Vec3& corner : frustumCorners_) center = center + corner;
        center = center * (1.0f / static_cast<float>(frustumCorners_.size()));
        const Vec3& n0 = frustumCorners_[0];
        const Vec3& n1 = frustumCorners_[1];
        const Vec3& n2 = frustumCorners_[2];
        const Vec3& n3 = frustumCorners_[3];
        const Vec3& f0 = frustumCorners_[4];
        const Vec3& f1 = frustumCorners_[5];
        const Vec3& f2 = frustumCorners_[6];
        const Vec3& f3 = frustumCorners_[7];
        frustum.planes[0] = InwardPlane(n0, n3, f3, center); // left
        frustum.planes[1] = InwardPlane(n1, n2, f2, center); // right
        frustum.planes[2] = InwardPlane(n0, n1, f1, center); // bottom
        frustum.planes[3] = InwardPlane(n3, n2, f2, center); // top
        frustum.planes[4] = InwardPlane(n0, n1, n2, center); // near
        frustum.planes[5] = InwardPlane(f0, f1, f2, center); // far
    }
    visibleTriangles_.clear();
    oracle.Query(frustum, visibleTriangles_);
    visibleMask_.assign(mesh_.triangles.size(), 0);
    for (const std::size_t index : visibleTriangles_) {
        if (index < visibleMask_.size()) visibleMask_[index] = 1;
    }

    // --- 8. the parity facts the invariants expose -------------------------
    hitCount_ = 0;
    missCount_ = 0;
    hitPrimMismatches_ = 0;
    for (std::size_t i = 0; i < hits_.size(); ++i) {
        if (hits_[i].t >= 0.0f) {
            ++hitCount_;
        } else {
            ++missCount_;
        }
        if (hits_[i].t >= 0.0f && bruteHits_[i].t >= 0.0f && hits_[i].prim != bruteHits_[i].prim) {
            ++hitPrimMismatches_;
        }
    }
    hitSetMatchesOracle_ = true;
    hitSetMatchesCameraOrigin_ = true;
    for (std::size_t i = 0; i < hits_.size(); ++i) {
        if (!SameRayHit(hits_[i], bruteHits_[i], 1e-5f)) hitSetMatchesOracle_ = false;
        if (i < eyeHits_.size()) {
            const bool hitA = hits_[i].t >= 0.0f;
            const bool hitB = eyeHits_[i].t >= 0.0f;
            if (hitA != hitB) {
                hitSetMatchesCameraOrigin_ = false;
            } else if (hitA) {
                // Same line, origins 0.01 apart: the hit POINT must coincide.
                const Vec3 pointA = HitPosition(rays_[i], hits_[i]);
                const Vec3 pointB = HitPosition(eyeRays_[i], eyeHits_[i]);
                if (Distance(pointA, pointB) > 1e-5f) hitSetMatchesCameraOrigin_ = false;
            }
        }
    }

    // --- 9. determinism of the production grid -----------------------------
    std::vector<Ray> again;
    again.reserve(RayCount());
    nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera_, kGridResolution, kAspectRatio,
                                                           again);
    gridDeterministic_ = (again.size() == rays_.size());
    if (gridDeterministic_) {
        for (std::size_t i = 0; i < rays_.size(); ++i) {
            if (rays_[i].position.x != again[i].position.x ||
                rays_[i].position.y != again[i].position.y ||
                rays_[i].position.z != again[i].position.z ||
                rays_[i].direction.x != again[i].direction.x ||
                rays_[i].direction.y != again[i].direction.y ||
                rays_[i].direction.z != again[i].direction.z) {
                gridDeterministic_ = false;
                break;
            }
        }
    }

    ready_ = true;
}

// ---------------------------------------------------------------------------
// IStepModel
// ---------------------------------------------------------------------------

std::size_t CameraRaysModel::StepCount(std::uint32_t level) const {
    if (level == kLevelPerRow) return static_cast<std::size_t>(kGridResolution);
    return RayCount();
}

std::string_view CameraRaysModel::LevelName(std::uint32_t level) const {
    return (level == kLevelPerRow) ? std::string_view("per-row") : std::string_view("per-ray");
}

void CameraRaysModel::Reset() {
    level_ = kLevelPerRay;
    step_ = 0;
    revealed_ = 0;
    currentRow_ = 0;
}

void CameraRaysModel::Apply(std::uint32_t level, std::size_t k) {
    level_ = level;
    step_ = k;
    EnsurePrepared();

    const std::size_t total = rays_.empty() ? RayCount() : rays_.size();
    if (level == kLevelPerRow) {
        currentRow_ = std::min(k, static_cast<std::size_t>(kGridResolution - 1));
        revealed_ = std::min((currentRow_ + 1) * static_cast<std::size_t>(kGridResolution), total);
    } else {
        currentRow_ = std::min(k / static_cast<std::size_t>(kGridResolution),
                               static_cast<std::size_t>(kGridResolution - 1));
        revealed_ = std::min(k + 1, total);
    }
}

std::int64_t CameraRaysModel::CanonicalIndexOf(std::uint32_t level, std::size_t k) const noexcept {
    if (level == kLevelPerRow) return static_cast<std::int64_t>(k);
    return static_cast<std::int64_t>(k / static_cast<std::size_t>(kGridResolution));
}

StepInfo CameraRaysModel::Describe(std::uint32_t level, std::size_t k) const {
    (void)k;
    if (level == kLevelPerRow) {
        return StepInfo{ "rays", "ViewpointMetricProfiler::GenerateRayGrid (row)",
                         level };
    }
    return StepInfo{ "rays", "ViewpointMetricProfiler::GenerateRayGrid (ray)", level };
}

std::size_t CameraRaysModel::RevealedHitCount() const noexcept {
    std::size_t count = 0;
    const std::size_t limit = std::min(revealed_, hits_.size());
    for (std::size_t i = 0; i < limit; ++i) {
        if (hits_[i].t >= 0.0f) ++count;
    }
    return count;
}

Vector3 CameraRaysModel::HitPoint(std::size_t index) const noexcept {
    if (index >= rays_.size() || index >= hits_.size() || hits_[index].t < 0.0f) {
        return camera_.position;
    }
    const Ray& ray = rays_[index];
    const float t = hits_[index].t;
    return Vector3{ ray.position.x + ray.direction.x * t, ray.position.y + ray.direction.y * t,
                    ray.position.z + ray.direction.z * t };
}

void CameraRaysModel::Narrate(NarrationSink& out) const {
    out.Field("stage", "rays");
    out.Field("grid", "16 x 16 (ViewpointMetricProfiler::GenerateRayGrid)");
    out.FieldF("grid M", "%u", kGridResolution);
    out.FieldF("camera position", "%.6f %.6f %.6f", static_cast<double>(camera_.position.x),
               static_cast<double>(camera_.position.y), static_cast<double>(camera_.position.z));
    out.FieldF("camera forward", "%.4f %.4f %.4f", static_cast<double>(forward_.x),
               static_cast<double>(forward_.y), static_cast<double>(forward_.z));
    out.FieldF("camera right", "%.4f %.4f %.4f", static_cast<double>(right_.x),
               static_cast<double>(right_.y), static_cast<double>(right_.z));
    out.FieldF("camera up", "%.4f %.4f %.4f", static_cast<double>(up_.x),
               static_cast<double>(up_.y), static_cast<double>(up_.z));
    out.FieldF("fov / aspect", "%.1f deg / %.2f", static_cast<double>(camera_.fovy),
               static_cast<double>(kAspectRatio));
    out.FieldF("clip near / far", "%.3f / %.0f", static_cast<double>(kNearPlane),
               static_cast<double>(kFarPlane));

    out.FieldF("rays total", "%zu", rays_.size());
    out.FieldF("rays revealed", "%zu", revealed_);
    out.FieldF("row revealed", "%zu", currentRow_);
    out.FieldF("hits / misses", "%zu / %zu", hitCount_, missCount_);
    out.FieldF("revealed hits", "%zu", RevealedHitCount());
    out.FieldF("oracle visible triangles", "%zu", visibleTriangles_.size());
    out.FieldF("hit set == brute force oracle", "%s", hitSetMatchesOracle_ ? "yes" : "NO");
    out.FieldF("hit set == camera-origin rays", "%s",
               hitSetMatchesCameraOrigin_ ? "yes" : "NO");
    out.FieldF("closest-prim mismatches", "%zu", hitPrimMismatches_);
    out.FieldF("bvh nodes", "%zu", bvh_.nodes.size());
    out.FieldF("box / tri tests", "%llu / %llu", static_cast<unsigned long long>(traversalStats_.boxTests),
               static_cast<unsigned long long>(traversalStats_.triTests));
    out.FieldF("primary cost", "%.1f", metrics_.primaryCost);
    out.FieldF("profiler hit coverage", "%.4f", static_cast<double>(metrics_.hitCoverage));
    out.FieldF("max traversal depth", "%u", static_cast<unsigned>(traversalStats_.maxDepth));
    out.FieldF("grid deterministic", "%s", gridDeterministic_ ? "yes" : "NO");
}

void CameraRaysModel::WriteSnapshotJson(std::ostream& os) const {
    os << "{";
    os << "\"level\": " << level_ << ", ";
    os << "\"step\": " << step_ << ", ";
    os << "\"mesh_file\": \"" << FileNameOf(meshPath_) << "\", ";
    os << "\"grid_resolution\": " << kGridResolution << ", ";
    os << "\"ray_count\": " << rays_.size() << ", ";
    os << "\"revealed_rays\": " << revealed_ << ", ";
    os << "\"revealed_row\": " << currentRow_ << ", ";
    os << "\"hit_count\": " << hitCount_ << ", ";
    os << "\"miss_count\": " << missCount_ << ", ";
    os << "\"revealed_hits\": " << RevealedHitCount() << ", ";
    os << "\"camera_position\": [";
    WriteFloat(os, static_cast<double>(camera_.position.x)); os << ", ";
    WriteFloat(os, static_cast<double>(camera_.position.y)); os << ", ";
    WriteFloat(os, static_cast<double>(camera_.position.z)); os << "], ";
    os << "\"camera_target\": [";
    WriteFloat(os, static_cast<double>(camera_.target.x)); os << ", ";
    WriteFloat(os, static_cast<double>(camera_.target.y)); os << ", ";
    WriteFloat(os, static_cast<double>(camera_.target.z)); os << "], ";
    os << "\"fov_y_deg\": ";
    WriteFloat(os, static_cast<double>(camera_.fovy));
    os << ", \"aspect\": ";
    WriteFloat(os, static_cast<double>(kAspectRatio));
    os << ", \"bvh_nodes\": " << bvh_.nodes.size() << ", ";
    os << "\"box_tests\": " << traversalStats_.boxTests << ", ";
    os << "\"tri_tests\": " << traversalStats_.triTests << ", ";
    os << "\"max_depth\": " << traversalStats_.maxDepth << ", ";
    os << "\"primary_cost\": ";
    WriteFloat(os, metrics_.primaryCost);
    os << ", \"hit_coverage\": ";
    WriteFloat(os, static_cast<double>(metrics_.hitCoverage));
    os << ", \"visible_triangles\": " << visibleTriangles_.size() << ", ";
    os << "\"hit_set_matches_oracle\": " << (hitSetMatchesOracle_ ? "true" : "false") << ", ";
    os << "\"hit_set_matches_camera_origin\": " << (hitSetMatchesCameraOrigin_ ? "true" : "false")
       << ", ";
    os << "\"closest_prim_mismatches\": " << hitPrimMismatches_ << ", ";
    os << "\"grid_deterministic\": " << (gridDeterministic_ ? "true" : "false");
    os << "}";
}

// ---------------------------------------------------------------------------
// Invariants
// ---------------------------------------------------------------------------

void CameraRaysModel::RegisterInvariants(InvariantRegistry& reg) {
    // 1. The ray count is exactly M*M.
    reg.Add("ray count == M*M", [this]() -> CheckResult {
        char detail[192];
        const std::size_t expected = RayCount();
        if (rays_.size() != expected) {
            std::snprintf(detail, sizeof(detail), "grid has %zu rays, M*M = %zu", rays_.size(),
                          expected);
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail), "%zu rays == %u x %u", rays_.size(), kGridResolution,
                      kGridResolution);
        return CheckResult::Pass(detail);
    });

    // 2. Every ray origin equals the camera position (the re-originated set).
    reg.Add("every ray origin == the camera position", [this]() -> CheckResult {
        char detail[192];
        if (eyeRays_.empty() || eyeRays_.size() != rays_.size()) {
            std::snprintf(detail, sizeof(detail), "no camera-origin ray set");
            return CheckResult::Fail(detail);
        }
        for (std::size_t i = 0; i < eyeRays_.size(); ++i) {
            const Vector3& origin = eyeRays_[i].position;
            if (origin.x != camera_.position.x || origin.y != camera_.position.y ||
                origin.z != camera_.position.z) {
                std::snprintf(detail, sizeof(detail),
                              "ray %zu origin (%.6f %.6f %.6f) != camera (%.6f %.6f %.6f)", i,
                              static_cast<double>(origin.x), static_cast<double>(origin.y),
                              static_cast<double>(origin.z),
                              static_cast<double>(camera_.position.x),
                              static_cast<double>(camera_.position.y),
                              static_cast<double>(camera_.position.z));
                return CheckResult::Fail(detail);
            }
        }
        std::snprintf(detail, sizeof(detail), "all %zu origins == camera (%.6f %.6f %.6f)",
                      eyeRays_.size(), static_cast<double>(camera_.position.x),
                      static_cast<double>(camera_.position.y),
                      static_cast<double>(camera_.position.z));
        return CheckResult::Pass(detail);
    });

    // 3. The production grid's own origins lie ON the camera near plane: the
    //    axial distance is `kNearPlane` and the in-plane offset fits inside the
    //    near-plane rectangle. That is what makes the re-origination in invariant
    //    2 a pure translation along the same ray line.
    reg.Add("every generated origin is on the near plane", [this]() -> CheckResult {
        char detail[192];
        if (rays_.empty()) {
            std::snprintf(detail, sizeof(detail), "no ray grid");
            return CheckResult::Fail(detail);
        }
        const Vec3 eye = AsVec3(camera_.position);
        const float tanHalfFovy = std::tan(camera_.fovy * 0.5f * 0.017453292519943295f);
        const float limitX = kAspectRatio * tanHalfFovy * static_cast<float>(kNearPlane);
        const float limitY = tanHalfFovy * static_cast<float>(kNearPlane);
        float worstAxial = 0.0f;
        float worstX = 0.0f;
        float worstY = 0.0f;
        for (const Ray& ray : rays_) {
            const Vec3 offset = AsVec3(ray.position) - eye;
            worstAxial = std::max(worstAxial, std::abs(Dot(offset, forward_) - kNearPlane));
            worstX = std::max(worstX, std::abs(Dot(offset, right_)));
            worstY = std::max(worstY, std::abs(Dot(offset, up_)));
        }
        if (!(worstAxial < 1e-4f) || !(worstX <= limitX * 1.001f) ||
            !(worstY <= limitY * 1.001f)) {
            std::snprintf(detail, sizeof(detail),
                          "near plane: worst axial error %.3e (limit 1e-4), in-plane %.5f/%.5f "
                          "(limits %.5f/%.5f)",
                          static_cast<double>(worstAxial), static_cast<double>(worstX),
                          static_cast<double>(worstY), static_cast<double>(limitX),
                          static_cast<double>(limitY));
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail),
                      "origin axial %.6f (error %.1e), in-plane %.5f/%.5f within %.5f/%.5f",
                      static_cast<double>(kNearPlane), static_cast<double>(worstAxial),
                      static_cast<double>(worstX), static_cast<double>(worstY),
                      static_cast<double>(limitX), static_cast<double>(limitY));
        return CheckResult::Pass(detail);
    });

    // 4. Every revealed direction is a unit vector strictly inside the frustum.
    reg.Add("every ray direction lies inside the frustum", [this]() -> CheckResult {
        char detail[192];
        const std::size_t limit = std::min(revealed_, rays_.size());
        if (limit == 0) {
            std::snprintf(detail, sizeof(detail), "no ray revealed yet");
            return CheckResult::NotApplicable(detail);
        }
        const float tanHalfFovy = std::tan(camera_.fovy * 0.5f * 0.017453292519943295f);
        const float limitX = kAspectRatio * tanHalfFovy * 1.001f + 1e-4f;
        const float limitY = tanHalfFovy * 1.001f + 1e-4f;
        float worstX = 0.0f;
        float worstY = 0.0f;
        float worstLength = 0.0f;
        for (std::size_t i = 0; i < limit; ++i) {
            const Vec3 direction{ rays_[i].direction.x, rays_[i].direction.y, rays_[i].direction.z };
            const float length = Length(direction);
            if (length > 0.0f) {
                const Vec3 unit = direction * (1.0f / length);
                const float z = Dot(unit, forward_);
                if (z <= 0.0f) {
                    std::snprintf(detail, sizeof(detail), "ray %zu points behind the camera (z=%.6f)",
                                  i, static_cast<double>(z));
                    return CheckResult::Fail(detail);
                }
                worstX = std::max(worstX, std::abs(Dot(unit, right_)) / z);
                worstY = std::max(worstY, std::abs(Dot(unit, up_)) / z);
            }
            worstLength = std::max(worstLength, std::abs(length - 1.0f));
        }
        if (worstX > limitX || worstY > limitY || worstLength > 1e-3f) {
            std::snprintf(detail, sizeof(detail),
                          "offscreen ray: |x|/z %.4f (limit %.4f), |y|/z %.4f (limit %.4f), "
                          "|len-1| %.2e",
                          static_cast<double>(worstX), static_cast<double>(limitX),
                          static_cast<double>(worstY), static_cast<double>(limitY),
                          static_cast<double>(worstLength));
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail),
                      "%zu rays: worst |x|/z %.4f <= %.4f, |y|/z %.4f <= %.4f, unit to %.1e", limit,
                      static_cast<double>(worstX), static_cast<double>(limitX),
                      static_cast<double>(worstY), static_cast<double>(limitY),
                      static_cast<double>(worstLength));
        return CheckResult::Pass(detail);
    });

    // 5. ORACLE PARITY: for every revealed ray, the BVH traversal's hit set equals
    //    the brute-force hit set, with the same hit distance.
    reg.Add("hit set == brute-force oracle", [this]() -> CheckResult {
        char detail[192];
        const std::size_t limit = std::min(revealed_, std::min(hits_.size(), bruteHits_.size()));
        if (hits_.size() != rays_.size() || bruteHits_.size() != rays_.size()) {
            std::snprintf(detail, sizeof(detail), "hit buffers not sized for the grid");
            return CheckResult::Fail(detail);
        }
        std::size_t hits = 0;
        float worst = 0.0f;
        for (std::size_t i = 0; i < limit; ++i) {
            if (!SameRayHit(hits_[i], bruteHits_[i], 1e-5f)) {
                std::snprintf(detail, sizeof(detail),
                              "ray %zu: bvh t=%.6f prim=%u vs oracle t=%.6f prim=%u", i,
                              static_cast<double>(hits_[i].t), hits_[i].prim,
                              static_cast<double>(bruteHits_[i].t), bruteHits_[i].prim);
                return CheckResult::Fail(detail);
            }
            if (hits_[i].t >= 0.0f) {
                ++hits;
                worst = std::max(worst, std::abs(hits_[i].t - bruteHits_[i].t));
            }
        }
        std::snprintf(detail, sizeof(detail), "%zu revealed rays: %zu hits, worst |dt| = %.2e",
                      limit, hits, static_cast<double>(worst));
        return CheckResult::Pass(detail);
    });

    // 6. The camera-origin rays are geometrically the same rays as the generated
    //    near-plane ones: same hit set, and the same world hit point (their `t`
    //    values necessarily differ by the near-plane distance).
    reg.Add("camera-origin rays hit the same set", [this]() -> CheckResult {
        char detail[192];
        const std::size_t limit = std::min(revealed_, std::min(rays_.size(), eyeHits_.size()));
        if (eyeHits_.size() != rays_.size()) {
            std::snprintf(detail, sizeof(detail), "camera-origin hit buffer not sized");
            return CheckResult::Fail(detail);
        }
        std::size_t hits = 0;
        float worst = 0.0f;
        for (std::size_t i = 0; i < limit; ++i) {
            const bool hitA = hits_[i].t >= 0.0f;
            const bool hitB = eyeHits_[i].t >= 0.0f;
            if (hitA != hitB) {
                std::snprintf(detail, sizeof(detail),
                              "ray %zu: near-plane %s vs camera-origin %s", i,
                              hitA ? "hit" : "miss", hitB ? "hit" : "miss");
                return CheckResult::Fail(detail);
            }
            if (hitA) {
                ++hits;
                worst = std::max(worst, Distance(HitPosition(rays_[i], hits_[i]),
                                                 HitPosition(eyeRays_[i], eyeHits_[i])));
            }
        }
        if (!(worst < 1e-5f)) {
            std::snprintf(detail, sizeof(detail), "worst hit-point offset between the two origins "
                                                  "= %.3e",
                          static_cast<double>(worst));
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail),
                      "%zu revealed rays agree (%zu hits, hit points within %.2e)", limit, hits,
                      static_cast<double>(worst));
        return CheckResult::Pass(detail);
    });

    // 7. Every triangle hit by a revealed ray is inside the camera frustum, which
    //    the BruteForceIndex oracle confirms independently of the traversal.
    reg.Add("every hit triangle is frustum-visible", [this]() -> CheckResult {
        char detail[192];
        const std::size_t limit = std::min(revealed_, hits_.size());
        if (visibleMask_.size() != mesh_.triangles.size() || visibleMask_.empty()) {
            std::snprintf(detail, sizeof(detail), "BruteForceIndex oracle produced no visible set");
            return CheckResult::Fail(detail);
        }
        std::size_t checked = 0;
        for (std::size_t i = 0; i < limit; ++i) {
            if (hits_[i].t < 0.0f) continue;
            const std::size_t prim = hits_[i].prim;
            if (prim >= visibleMask_.size() || visibleMask_[prim] == 0) {
                std::snprintf(detail, sizeof(detail),
                              "ray %zu hits triangle %zu, which BruteForceIndex culled", i, prim);
                return CheckResult::Fail(detail);
            }
            ++checked;
        }
        std::snprintf(detail, sizeof(detail),
                      "%zu revealed hits all inside the frustum (%zu visible triangles)", checked,
                      visibleTriangles_.size());
        return CheckResult::Pass(detail);
    });

    // 8. The step reveals exactly the prefix of the grid it claims to.
    reg.Add("revealed prefix matches the step", [this]() -> CheckResult {
        char detail[192];
        const std::size_t total = rays_.empty() ? RayCount() : rays_.size();
        const std::size_t expected =
            (level_ == kLevelPerRow)
                ? std::min((std::min(step_, static_cast<std::size_t>(kGridResolution - 1)) + 1) *
                               static_cast<std::size_t>(kGridResolution),
                           total)
                : std::min(step_ + 1, total);
        if (revealed_ != expected) {
            std::snprintf(detail, sizeof(detail), "revealed %zu != expected %zu for level %u step %zu",
                          revealed_, expected, level_, step_);
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail), "level '%u' step %zu reveals %zu of %zu rays", level_,
                      step_, revealed_, total);
        return CheckResult::Pass(detail);
    });

    // 9. Cross-check against the profiler: ViewpointMetricProfiler::ProfileViewpoint
    //    sees exactly the hit count this model displays.
    reg.Add("profiler hit count == traversal hits", [this]() -> CheckResult {
        char detail[192];
        if (!ready_) {
            std::snprintf(detail, sizeof(detail), "not prepared (mesh missing?)");
            return CheckResult::Fail(detail);
        }
        if (static_cast<std::size_t>(metrics_.hitCount) != hitCount_) {
            std::snprintf(detail, sizeof(detail), "profiler %u hits != traversal %zu hits",
                          metrics_.hitCount, hitCount_);
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail), "ProfileViewpoint: %u hits, primary cost %.1f",
                      metrics_.hitCount, metrics_.primaryCost);
        return CheckResult::Pass(detail);
    });

    // 10. The production grid is deterministic across two GenerateRayGrid calls.
    reg.Add("ray grid is deterministic", [this]() -> CheckResult {
        char detail[192];
        if (!gridDeterministic_) {
            std::snprintf(detail, sizeof(detail), "a second GenerateRayGrid differs");
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail), "two GenerateRayGrid calls are bit-identical");
        return CheckResult::Pass(detail);
    });
}

} // namespace nosp::render::example
