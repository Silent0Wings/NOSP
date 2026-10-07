// CompareBackendsModel -- see
// include/nosp/render/example/models/CompareBackendsModel.hpp for the contract
// and for the explicit list of what is real and what is unavailable.
//
// This translation unit makes no Raylib call and opens no window: it uses Raylib
// DATA TYPES (Camera3D, BoundingBox, Vector3) plus the pure math in
// `SceneDrawMath.hpp`, and drives only real headless modules (OrbitRig and the
// four `SpatialIndex` backends).

#include "nosp/render/example/models/CompareBackendsModel.hpp"

#include "nosp/render/example/SceneDrawMath.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <ostream>
#include <string>

namespace nosp::render::example {

namespace {

/// Fixed-precision formatting keeps the snapshot bytes unambiguous.
std::string FormatFloat(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return buffer;
}

Vec3 ToVec3(const Vector3& v) noexcept { return Vec3{ v.x, v.y, v.z }; }
Vector3 ToVector3(const Vec3& v) noexcept { return Vector3{ v.x, v.y, v.z }; }

/// Gribb-Hartmann frustum extraction, INWARD normals (inside => signed distance
/// >= 0), matching `nosp::spatial::Frustum::Intersects`.
///
/// Local copy on purpose: the entry that promotes one shared implementation,
/// `shared-frustum-extractor` (`.ignore/todo/todo.md` line 244,
/// `include/nosp/render/FrustumExtractor.hpp`), has not landed, and this example
/// may not create new shared headers outside its own file set. It is not taken
/// on trust: the "frustum planes contain the framework corners" invariant below
/// cross-checks every plane against the independent, unit-tested
/// `SceneDrawMath::FrustumCorners`, and the same six planes are what every
/// backend is fed (asserted per view by `FrustumUseCount`).
nosp::spatial::Frustum MakeFrustumFromCamera(const Camera3D& camera, float aspect, float nearDist,
                                            float farDist) noexcept {
    const Vec3 forward = Normalize(ToVec3(camera.target) - ToVec3(camera.position));
    const Vec3 up = ToVec3(camera.up);
    const Vec3 right = Normalize(Cross(forward, up));
    const Vec3 cameraUp = Cross(right, forward);
    const float tanHalfV = std::tan(camera.fovy * kDegToRad * 0.5f);
    const float tanHalfH = tanHalfV * aspect;

    nosp::spatial::Frustum frustum{};
    const Vec3 position = ToVec3(camera.position);
    const Vec3 left = Normalize(right + forward * tanHalfH);
    const Vec3 rightPlane = Normalize(-right + forward * tanHalfH);
    const Vec3 bottom = Normalize(cameraUp + forward * tanHalfV);
    const Vec3 top = Normalize(-cameraUp + forward * tanHalfV);

    frustum.planes[0] = nosp::spatial::FrustumPlane{ ToVector3(left), -Dot(left, position) };
    frustum.planes[1] =
        nosp::spatial::FrustumPlane{ ToVector3(rightPlane), -Dot(rightPlane, position) };
    frustum.planes[2] = nosp::spatial::FrustumPlane{ ToVector3(bottom), -Dot(bottom, position) };
    frustum.planes[3] = nosp::spatial::FrustumPlane{ ToVector3(top), -Dot(top, position) };
    frustum.planes[4] = nosp::spatial::FrustumPlane{
        ToVector3(forward), -(Dot(forward, position) + nearDist)
    };
    frustum.planes[5] = nosp::spatial::FrustumPlane{
        ToVector3(-forward), Dot(forward, position) + farDist
    };
    return frustum;
}

/// How many of the framework's 8 independent frustum corners fall outside any
/// plane of `frustum`.
std::size_t CountCornerFailures(const nosp::spatial::Frustum& frustum, const Camera3D& camera,
                                float tolerance) noexcept {
    std::array<Vec3, 8> corners{};
    const std::size_t written =
        FrustumCorners(camera.fovy, CompareBackendsModel::kAspect,
                       CompareBackendsModel::kNearDist, CompareBackendsModel::kFarDist,
                       ToVec3(camera.position), ToVec3(camera.target), ToVec3(camera.up), corners);
    if (written != corners.size()) return corners.size();

    std::size_t failures = 0;
    for (std::size_t i = 0; i < written; ++i) {
        const Vector3 point = ToVector3(corners[i]);
        for (const nosp::spatial::FrustumPlane& plane : frustum.planes) {
            if (plane.SignedDistance(point) < -tolerance) {
                ++failures;
                break;
            }
        }
    }
    return failures;
}

/// Number of ids in exactly one of the two sets. `a` is the oracle's output,
/// which the backend contract guarantees is ascending; `b` may be in any order,
/// so it is sorted into `scratch`.
std::size_t SymmetricDifferenceCount(std::span<const std::size_t> a,
                                     std::span<const std::size_t> b,
                                     std::vector<std::size_t>& scratch) {
    scratch.assign(b.begin(), b.end());
    std::sort(scratch.begin(), scratch.end());

    std::size_t i = 0;
    std::size_t j = 0;
    std::size_t difference = 0;
    while (i < a.size() && j < scratch.size()) {
        if (a[i] == scratch[j]) {
            ++i;
            ++j;
        } else if (a[i] < scratch[j]) {
            ++difference;
            ++i;
        } else {
            ++difference;
            ++j;
        }
    }
    difference += (a.size() - i) + (scratch.size() - j);
    return difference;
}

/// FNV-1a over the float bit patterns of every box: "every backend was built
/// over the identical object set" becomes a number the invariants can check.
std::uint64_t HashBoxes(std::span<const BoundingBox> boxes) noexcept {
    std::uint64_t hash = 1469598103934665603ull;
    const auto mix = [&hash](float value) {
        std::uint32_t bits = 0;
        std::memcpy(&bits, &value, sizeof(bits));
        hash ^= bits;
        hash *= 1099511628211ull;
    };
    for (const BoundingBox& box : boxes) {
        mix(box.min.x);
        mix(box.min.y);
        mix(box.min.z);
        mix(box.max.x);
        mix(box.max.y);
        mix(box.max.z);
    }
    return hash;
}

} // namespace

// ---------------------------------------------------------------------------
// Construction / host wiring
// ---------------------------------------------------------------------------

CompareBackendsModel::CompareBackendsModel() {
    backends_[0] = &bruteForce_;
    backends_[1] = &uniformGrid_;
    backends_[2] = &octree_;
    backends_[3] = &bvh_;
    memoryUsage_.fill(0);
    totalMismatches_.fill(0);
    viewMismatches_.fill(0);
    lastQueryMicros_.fill(0.0);
    meanQueryMicros_.fill(0.0);
    queryCounts_.fill(0);
}

CompareBackendsModel::~CompareBackendsModel() = default;

const char* CompareBackendsModel::ShortBackendName(std::size_t index) noexcept {
    static const char* const kNames[kBackendCount] = { "BruteForce", "UniformGrid", "Octree",
                                                       "BVH" };
    return (index < kBackendCount) ? kNames[index] : "unknown";
}

const char* CompareBackendsModel::BackendName(std::size_t index) const noexcept {
    if (index >= kBackendCount || backends_[index] == nullptr) return "unknown";
    return backends_[index]->Name();
}

bool CompareBackendsModel::SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) {
    if (mesh.Empty()) return false;
    triangles_ = std::move(mesh.triangles);
    meshFile_ = std::string(resolvedPath);
    bounds_ = mesh.bounds;
    BuildObjectSet();

    nosp::camera::OrbitParams params{};
    params.count = static_cast<int>(kViewCount);
    params.fovyDeg = kFovyDeg;
    params.fitMargin = 1.25f;
    params.elevMinDeg = -70.0f;
    params.elevMaxDeg = 70.0f;
    params.relaxSteps = 50;
    params.relaxSeed = 1337;
    // Tighter than the auto-fit on purpose: a frustum that swallowed the whole
    // scenario would make the oracle comparison vacuous (every backend returning
    // every instance would agree). At this framing the shared view set clips a
    // strict, non-empty part of the object set, and the invariant below pins it.
    params.radius = kFramingFactor * nosp::camera::OrbitRig::AutoRadius(bounds_, kFovyDeg, 1.25f);
    poses_ = nosp::camera::OrbitRig::Generate(bounds_, params);

    // ONE frustum per view, stored: every backend query for that view consumes
    // this very object, which is what makes the parity comparison meaningful.
    viewCameras_.clear();
    viewFrusta_.clear();
    viewCameras_.reserve(poses_.size());
    viewFrusta_.reserve(poses_.size());
    for (const nosp::camera::OrbitPose& pose : poses_) {
        viewCameras_.push_back(pose.camera);
        viewFrusta_.push_back(MakeFrustumFromCamera(pose.camera, kAspect, kNearDist, kFarDist));
    }

    indicesBuilt_ = false;
    // Build the indices once, from the mesh-derived object span, before anything
    // can ask about them: `MemoryUsage()` is part of what this example reports,
    // and a lazy build would make it a function of the call history.
    EnsureIndices();
    Reset();
    return true;
}

void CompareBackendsModel::SetSeed(std::uint64_t seed) { seed_ = seed; }

void CompareBackendsModel::BuildObjectSet() {
    boxes_.clear();
    boxes_.reserve(triangles_.size());
    for (const nosp::spatial::Triangle& triangle : triangles_) {
        BoundingBox box{ triangle.v0, triangle.v0 };
        for (const Vector3& vertex : { triangle.v1, triangle.v2 }) {
            box.min.x = std::min(box.min.x, vertex.x);
            box.min.y = std::min(box.min.y, vertex.y);
            box.min.z = std::min(box.min.z, vertex.z);
            box.max.x = std::max(box.max.x, vertex.x);
            box.max.y = std::max(box.max.y, vertex.y);
            box.max.z = std::max(box.max.z, vertex.z);
        }
        boxes_.push_back(box);
    }
    objectSetHash_ = HashBoxes(boxes_);
}

void CompareBackendsModel::EnsureIndices() {
    if (indicesBuilt_) return;
    for (std::size_t b = 0; b < kBackendCount; ++b) {
        backends_[b]->Build(boxes_);
        memoryUsage_[b] = backends_[b]->MemoryUsage();
        visibleBuffers_[b].reserve(boxes_.size());
    }
    sortScratch_.reserve(boxes_.size());
    viewVisibleCount_.assign(viewCameras_.size(), std::array<std::size_t, kBackendCount>{});
    frustumUseCount_.assign(viewCameras_.size(), 0);
    indicesBuilt_ = true;
}

// ---------------------------------------------------------------------------
// IStepModel -- shape
// ---------------------------------------------------------------------------

std::size_t CompareBackendsModel::StepCount(std::uint32_t level) const {
    if (level == kLevelPerView) return kViewCount;
    return kViewCount * kBackendCount;
}

std::string_view CompareBackendsModel::LevelName(std::uint32_t level) const {
    return (level == kLevelPerView) ? std::string_view("per-view")
                                    : std::string_view("per-backend");
}

std::int64_t CompareBackendsModel::CanonicalIndexOf(std::uint32_t level,
                                                    std::size_t k) const noexcept {
    if (level == kLevelPerView) return static_cast<std::int64_t>(k);
    return static_cast<std::int64_t>(k / kBackendCount);
}

StepInfo CompareBackendsModel::Describe(std::uint32_t level, std::size_t k) const {
    (void)k;
    if (level == kLevelPerView) {
        return StepInfo{ "compare",
                         "SpatialIndex::Query -- all backends on one shared view", level };
    }
    if (focusedBackend_ < kBackendCount) {
        return StepInfo{ "compare", "SpatialIndex::Query -- focused backend vs the oracle", level };
    }
    return StepInfo{ "compare", "SpatialIndex::Query", level };
}

void CompareBackendsModel::Reset() {
    level_ = kLevelPerBackend;
    step_ = 0;
    viewIndex_ = 0;
    focusedBackend_ = 0;
    totalMismatches_.fill(0);
    viewMismatches_.fill(0);
    lastQueryMicros_.fill(0.0);
    meanQueryMicros_.fill(0.0);
    queryCounts_.fill(0);
    if (indicesBuilt_) {
        viewVisibleCount_.assign(viewCameras_.size(), std::array<std::size_t, kBackendCount>{});
        frustumUseCount_.assign(viewCameras_.size(), 0);
    }
}

void CompareBackendsModel::Apply(std::uint32_t level, std::size_t k) {
    level_ = level;
    step_ = k;
    if (viewCameras_.empty()) return;
    EnsureIndices();

    std::size_t targetView = 0;
    std::size_t focus = kBackendCount; // "all"
    if (level == kLevelPerView) {
        targetView = std::min(k, viewCameras_.size() - 1);
    } else {
        targetView = std::min(k / kBackendCount, viewCameras_.size() - 1);
        focus = k % kBackendCount;
    }

    QueryAll(targetView);
    viewIndex_ = targetView;
    focusedBackend_ = focus;
}

void CompareBackendsModel::QueryAll(std::size_t throughView) {
    // Recompute views 0..throughView from scratch: the model declares itself
    // rewindable, so every published number must be a pure function of `k`.
    totalMismatches_.fill(0);
    viewMismatches_.fill(0);
    for (std::vector<std::size_t>& buffer : visibleBuffers_) buffer.clear();
    viewVisibleCount_.assign(viewCameras_.size(), std::array<std::size_t, kBackendCount>{});
    frustumUseCount_.assign(viewCameras_.size(), 0);

    for (std::size_t view = 0; view <= throughView; ++view) {
        // The one shared Frustum object for this view. Nothing rebuilds it and
        // nothing copies it: every backend below consumes this reference.
        const nosp::spatial::Frustum& frustum = viewFrusta_[view];
        for (std::size_t b = 0; b < kBackendCount; ++b) {
            ++frustumUseCount_[view];
            const auto start = std::chrono::steady_clock::now();
            backends_[b]->Query(frustum, visibleBuffers_[b]);
            const auto finish = std::chrono::steady_clock::now();
            const double micros =
                std::chrono::duration<double, std::micro>(finish - start).count();
            lastQueryMicros_[b] = micros;
            ++queryCounts_[b];
            meanQueryMicros_[b] += (micros - meanQueryMicros_[b]) / static_cast<double>(queryCounts_[b]);
            viewVisibleCount_[view][b] = visibleBuffers_[b].size();
        }
        // The oracle is backend 0; parity is set equality against it.
        for (std::size_t b = 1; b < kBackendCount; ++b) {
            const std::size_t difference =
                SymmetricDifferenceCount(visibleBuffers_[0], visibleBuffers_[b], sortScratch_);
            viewMismatches_[b] = difference;
            totalMismatches_[b] += difference;
        }
    }
    viewMismatches_[0] = 0;
}

// ---------------------------------------------------------------------------
// Narration
// ---------------------------------------------------------------------------

void CompareBackendsModel::Narrate(NarrationSink& out) const {
    const StepInfo info = Describe(level_, step_);
    out.Field("stage", info.stage);
    out.Field("function", info.function);
    out.FieldF("view", "%zu / %zu (level %u)", viewIndex_, kViewCount - 1, level_);
    out.FieldF("focused backend", "%s",
               (focusedBackend_ < kBackendCount) ? ShortBackendName(focusedBackend_)
                                                 : "all four");
    // audit_20261006-182259, M1: per-triangle stand-in, not placed instances.
    out.FieldF("object set", "STAND-IN: %zu per-triangle AABBs (placed instances unavailable: "
               "test-scene-generator), hash %016llx", boxes_.size(),
               static_cast<unsigned long long>(objectSetHash_));
    out.FieldF("shared frustum use", "view %zu fed %zu times (one per backend)", viewIndex_,
               frustumUseCount_[viewIndex_]);
    out.FieldF("visible (oracle)", "%zu of %zu", visibleBuffers_[0].size(), boxes_.size());
    for (std::size_t b = 1; b < kBackendCount; ++b) {
        out.FieldF(ShortBackendName(b),
                   "visible %zu, this view %zu mismatches, cumulative %zu, mem %zu B",
                   visibleBuffers_[b].size(), viewMismatches_[b], totalMismatches_[b],
                   memoryUsage_[b]);
    }
    out.FieldF("oracle parity", "view %s, cumulative %s",
               (viewMismatches_[1] == 0 && viewMismatches_[2] == 0 && viewMismatches_[3] == 0)
                   ? "EXACT"
                   : "BROKEN",
               (totalMismatches_[1] == 0 && totalMismatches_[2] == 0 && totalMismatches_[3] == 0)
                   ? "EXACT"
                   : "BROKEN");

    // ---- the unavailable half: named, never substituted ---------------------
    out.Line("unavailable: comparison-harness");
    out.Line("  reason: no src/benchmark/ComparisonHarness.cpp (dead declarations)");
    out.Line("  not produced: scenario catalogue, viewpoint/update phases");
    out.Line("  not produced: aggregated harness report");
    out.Line("  produced instead: nothing -- the parity table above is real");
}

// ---------------------------------------------------------------------------
// Invariants
// ---------------------------------------------------------------------------

void CompareBackendsModel::RegisterInvariants(InvariantRegistry& reg) {
    reg.Add("every backend returns the oracle's set", [this]() -> CheckResult {
        for (std::size_t b = 1; b < kBackendCount; ++b) {
            if (viewMismatches_[b] != 0) {
                char detail[192];
                std::snprintf(detail, sizeof(detail), "view %zu: %s differs from the oracle in %zu ids",
                              viewIndex_, ShortBackendName(b), viewMismatches_[b]);
                return CheckResult::Fail(detail);
            }
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "view %zu: %s, %s, %s all set-equal to BruteForce",
                      viewIndex_, ShortBackendName(1), ShortBackendName(2), ShortBackendName(3));
        return CheckResult::Pass(detail);
    });

    reg.Add("oracle parity holds for every view so far", [this]() -> CheckResult {
        for (std::size_t b = 1; b < kBackendCount; ++b) {
            if (totalMismatches_[b] != 0) {
                char detail[192];
                std::snprintf(detail, sizeof(detail), "views 0..%zu: %s cumulative %zu mismatches",
                              viewIndex_, ShortBackendName(b), totalMismatches_[b]);
                return CheckResult::Fail(detail);
            }
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "views 0..%zu: 0 mismatches for all 3 backends",
                      viewIndex_);
        return CheckResult::Pass(detail);
    });

    reg.Add("one shared frustum per view", [this]() -> CheckResult {
        if (frustumUseCount_[viewIndex_] != kBackendCount) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "view %zu was fed to %zu backends, expected %zu",
                          viewIndex_, frustumUseCount_[viewIndex_], kBackendCount);
            return CheckResult::Fail(detail);
        }
        for (std::size_t view = 0; view <= viewIndex_; ++view) {
            if (frustumUseCount_[view] != kBackendCount) {
                char detail[192];
                std::snprintf(detail, sizeof(detail), "view %zu was fed to %zu backends",
                              view, frustumUseCount_[view]);
                return CheckResult::Fail(detail);
            }
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "views 0..%zu each fed once per backend (%zu)",
                      viewIndex_, kBackendCount);
        return CheckResult::Pass(detail);
    });

    reg.Add("every backend sees the identical object set", [this]() -> CheckResult {
        if (boxes_.size() != triangles_.size()) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "%zu boxes for %zu triangles", boxes_.size(),
                          triangles_.size());
            return CheckResult::Fail(detail);
        }
        if (HashBoxes(boxes_) != objectSetHash_) {
            return CheckResult::Fail("the object set changed after the backends were built");
        }
        for (std::size_t b = 0; b < kBackendCount; ++b) {
            if (memoryUsage_[b] == 0) {
                char detail[192];
                std::snprintf(detail, sizeof(detail), "%s reports 0 bytes for %zu objects",
                              ShortBackendName(b), boxes_.size());
                return CheckResult::Fail(detail);
            }
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "%zu boxes, hash %016llx, all 4 backends sized",
                      boxes_.size(), static_cast<unsigned long long>(objectSetHash_));
        return CheckResult::Pass(detail);
    });

    reg.Add("the oracle is the brute-force backend", [this]() -> CheckResult {
        const char* name = backends_[0]->Name();
        if (name == nullptr || std::string_view(name).find("brute-force") == std::string_view::npos) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "backend 0 names itself '%s'",
                          (name != nullptr) ? name : "<null>");
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "backend 0 is '%s'", name);
        return CheckResult::Pass(detail);
    });

    reg.Add("the view set is the real orbit generator's", [this]() -> CheckResult {
        if (viewCameras_.size() != kViewCount) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "%zu views, expected %zu", viewCameras_.size(),
                          kViewCount);
            return CheckResult::Fail(detail);
        }
        const Camera3D& camera = viewCameras_[viewIndex_];
        const float radius = Length(ToVec3(camera.position) - ToVec3(camera.target));
        if (!(radius > 0.0f) || !std::isfinite(radius)) {
            return CheckResult::Fail("the view's camera radius is not finite and positive");
        }
        const float tolerance = 1e-3f * radius;
        for (const Camera3D& other : viewCameras_) {
            const float otherRadius = Length(ToVec3(other.position) - ToVec3(other.target));
            if (std::fabs(otherRadius - radius) > tolerance) {
                char detail[192];
                std::snprintf(detail, sizeof(detail), "radii differ: %.6f vs %.6f",
                              static_cast<double>(radius), static_cast<double>(otherRadius));
                return CheckResult::Fail(detail);
            }
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "%zu views on one radius %.6f", viewCameras_.size(),
                      static_cast<double>(radius));
        return CheckResult::Pass(detail);
    });

    reg.Add("the frustum planes contain the framework corners", [this]() -> CheckResult {
        const float tolerance = 1e-4f * std::max(bounds_.max.x - bounds_.min.x, 1e-3f);
        const std::size_t failures =
            CountCornerFailures(viewFrusta_[viewIndex_], viewCameras_[viewIndex_], tolerance);
        if (failures != 0) {
            char detail[192];
            std::snprintf(detail, sizeof(detail),
                          "view %zu: %zu of 8 framework corners outside the shared frustum planes",
                          viewIndex_, failures);
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "view %zu: all 8 framework corners inside all 6 planes",
                      viewIndex_);
        return CheckResult::Pass(detail);
    });

    reg.Add("the oracle output is ascending and unique", [this]() -> CheckResult {
        const std::vector<std::size_t>& oracle = visibleBuffers_[0];
        for (std::size_t i = 1; i < oracle.size(); ++i) {
            if (oracle[i] <= oracle[i - 1]) {
                char detail[192];
                std::snprintf(detail, sizeof(detail), "ids %zu, %zu out of ascending order",
                              oracle[i - 1], oracle[i]);
                return CheckResult::Fail(detail);
            }
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "%zu ascending unique ids", oracle.size());
        return CheckResult::Pass(detail);
    });

    reg.Add("the view set culls a proper non-empty subset", [this]() -> CheckResult {
        // Without this the oracle comparison would be vacuous: a backend that
        // returned every instance would agree with every other one.
        const std::size_t visible = visibleBuffers_[0].size();
        if (visible == 0) {
            return CheckResult::Fail("the oracle sees nothing: no parity to check");
        }
        if (visible >= boxes_.size()) {
            char detail[192];
            std::snprintf(detail, sizeof(detail),
                          "the oracle sees all %zu instances: parity would be vacuous",
                          boxes_.size());
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "view %zu: %zu visible of %zu (%zu culled)",
                      viewIndex_, visible, boxes_.size(), boxes_.size() - visible);
        return CheckResult::Pass(detail);
    });

    reg.Add("the missing scenario catalogue is reported", [this]() -> CheckResult {
        if (ScenarioCatalogueAvailable() || ScenarioCount() != 0) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "scenario count %zu with no harness",
                          ScenarioCount());
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "entry '%s' reported; 0 scenarios invented",
                      kCompareBackendsScenarioEntry);
        return CheckResult::Pass(detail);
    });
}

// ---------------------------------------------------------------------------
// Snapshot
// ---------------------------------------------------------------------------

void CompareBackendsModel::WriteSnapshotJson(std::ostream& os) const {
    os << "{";
    os << "\"scenario_entry\": \"" << kCompareBackendsScenarioEntry << "\", ";
    os << "\"scenario_catalogue_available\": "
       << (ScenarioCatalogueAvailable() ? "true" : "false") << ", ";
    os << "\"scenario_count\": " << ScenarioCount() << ", ";
    os << "\"mesh_file\": \"" << meshFile_ << "\", ";
    os << "\"mesh_triangles\": " << triangles_.size() << ", ";
    os << "\"instance_count\": " << boxes_.size() << ", ";
    os << "\"object_set_hash\": " << objectSetHash_ << ", ";
    os << "\"seed\": " << seed_ << ", ";
    os << "\"view_count\": " << viewCameras_.size() << ", ";
    os << "\"view_index\": " << viewIndex_ << ", ";
    os << "\"focused_backend\": " << focusedBackend_ << ", ";
    os << "\"frustum_use_count\": " << frustumUseCount_[viewIndex_] << ", ";
    os << "\"camera_position\": [" << FormatFloat(viewCameras_[viewIndex_].position.x) << ", "
       << FormatFloat(viewCameras_[viewIndex_].position.y) << ", "
       << FormatFloat(viewCameras_[viewIndex_].position.z) << "], ";
    os << "\"camera_target\": [" << FormatFloat(viewCameras_[viewIndex_].target.x) << ", "
       << FormatFloat(viewCameras_[viewIndex_].target.y) << ", "
       << FormatFloat(viewCameras_[viewIndex_].target.z) << "], ";
    os << "\"frustum_planes\": [";
    for (std::size_t i = 0; i < 6; ++i) {
        const nosp::spatial::FrustumPlane& plane = viewFrusta_[viewIndex_].planes[i];
        if (i != 0) os << ", ";
        os << "{ \"normal\": [" << FormatFloat(plane.normal.x) << ", "
           << FormatFloat(plane.normal.y) << ", " << FormatFloat(plane.normal.z)
           << "], \"distance\": " << FormatFloat(plane.distance) << " }";
    }
    os << "], ";
    os << "\"backends\": [";
    for (std::size_t b = 0; b < kBackendCount; ++b) {
        if (b != 0) os << ", ";
        os << "{ \"index\": " << b << ", \"name\": \"" << backends_[b]->Name()
           << "\", \"memory_bytes\": " << memoryUsage_[b] << ", \"visible\": "
           << visibleBuffers_[b].size() << ", \"view_mismatches\": " << viewMismatches_[b]
           << ", \"total_mismatches\": " << totalMismatches_[b] << " }";
    }
    os << "], ";
    os << "\"oracle_visible\": " << visibleBuffers_[0].size();
    os << "}";
}

} // namespace nosp::render::example
