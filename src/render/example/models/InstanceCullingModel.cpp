// InstanceCullingModel -- see
// include/nosp/render/example/models/InstanceCullingModel.hpp for the contract
// and for the explicit list of what is real and what is unavailable.
//
// This translation unit makes no Raylib call and opens no window: it uses Raylib
// DATA TYPES (Camera3D, BoundingBox, Ray, Vector3) plus the pure math in
// `SceneDrawMath.hpp`, and drives only real headless modules (OrbitRig,
// NOSPNeuralIndex, BruteForceIndex).

#include "nosp/render/example/models/InstanceCullingModel.hpp"

#include "nosp/render/example/SceneDrawMath.hpp"

#include <algorithm>
#include <array>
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
/// This is the same local extraction the existing demos carry. It is a local
/// copy on purpose: the entry that promotes one shared implementation,
/// `shared-frustum-extractor` (`.ignore/todo/todo.md` line 244,
/// `include/nosp/render/FrustumExtractor.hpp`), has not landed, and this
/// example may not create new shared headers outside its own file set. The
/// extraction is not taken on trust: the "frustum contains the framework's
/// frustum corners" invariant below cross-checks every plane against the
/// independent, unit-tested `SceneDrawMath::FrustumCorners` from the example
/// framework, for every view.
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
    frustum.planes[1] = nosp::spatial::FrustumPlane{ ToVector3(rightPlane), -Dot(rightPlane, position) };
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
/// plane of `frustum`. Zero means the two implementations agree.
std::size_t CountCornerFailures(const nosp::spatial::Frustum& frustum, const Camera3D& camera,
                                float tolerance) noexcept {
    std::array<Vec3, 8> corners{};
    const std::size_t written =
        FrustumCorners(camera.fovy, InstanceCullingModel::kAspect, InstanceCullingModel::kNearDist,
                       InstanceCullingModel::kFarDist, ToVec3(camera.position),
                       ToVec3(camera.target), ToVec3(camera.up), corners);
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
/// which the backend contract guarantees is ascending; `b` may be in any order
/// (the view-depth mode submits NEAR-first), so it is sorted into `scratch`.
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

float Component(const Vector3& v, int axis) noexcept {
    return (axis == 0) ? v.x : ((axis == 1) ? v.y : v.z);
}

/// FNV-1a over the float bit patterns of every box, so "the object set did not
/// change between views" is a checkable number rather than a promise.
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

bool Contains(const BoundingBox& outer, const BoundingBox& inner, float epsilon) noexcept {
    return inner.min.x >= outer.min.x - epsilon && inner.min.y >= outer.min.y - epsilon &&
           inner.min.z >= outer.min.z - epsilon && inner.max.x <= outer.max.x + epsilon &&
           inner.max.y <= outer.max.y + epsilon && inner.max.z <= outer.max.z + epsilon;
}

} // namespace

// ---------------------------------------------------------------------------
// Construction / host wiring
// ---------------------------------------------------------------------------

InstanceCullingModel::InstanceCullingModel() = default;
InstanceCullingModel::~InstanceCullingModel() = default;

bool InstanceCullingModel::SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) {
    if (mesh.Empty()) return false;
    triangles_ = std::move(mesh.triangles);
    meshFile_ = std::string(resolvedPath);
    bounds_ = mesh.bounds;
    BuildObjectSet();

    // The shared view set: the real deterministic orbit generator over the real
    // bunny bounds. Relaxed (50 annealed repulsion steps) so the 12 views are a
    // real, well-spread sample rather than a raw spiral.
    //
    // The orbit radius is deliberately TIGHTER than the auto-fit: a culling
    // example whose frustum swallowed the whole scene would make the oracle
    // comparison below vacuous (every backend returning every instance would
    // agree). At this framing the frustum clips a strict, non-empty part of the
    // instance set, which is what "culled versus visible" has to mean, and the
    // invariant below pins that the set is a proper subset in both directions.
    nosp::camera::OrbitParams params{};
    params.count = static_cast<int>(kViewCount);
    params.fovyDeg = kFovyDeg;
    params.fitMargin = 1.25f;
    params.elevMinDeg = -70.0f;
    params.elevMaxDeg = 70.0f;
    params.relaxSteps = 50;
    params.relaxSeed = 1337;
    params.radius = kFramingFactor * nosp::camera::OrbitRig::AutoRadius(bounds_, kFovyDeg, 1.25f);
    poses_ = nosp::camera::OrbitRig::Generate(bounds_, params);

    viewCameras_.clear();
    viewFrusta_.clear();
    viewCameras_.reserve(poses_.size());
    viewFrusta_.reserve(poses_.size());
    for (const nosp::camera::OrbitPose& pose : poses_) {
        viewCameras_.push_back(pose.camera);
        viewFrusta_.push_back(MakeFrustumFromCamera(pose.camera, kAspect, kNearDist, kFarDist));
    }

    indicesBuilt_ = false;
    // Build both indices once, from the mesh-derived object set, before anything
    // can query them: the published counters are part of what this example
    // reports, and a lazy build would make them a function of call history.
    EnsureIndices();
    Reset();
    return true;
}

void InstanceCullingModel::SetSeed(std::uint64_t seed) { seed_ = seed; }

void InstanceCullingModel::BuildObjectSet() {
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

void InstanceCullingModel::EnsureIndices() {
    if (indicesBuilt_) return;
    oracle_.Build(boxes_);
    neural_.Build(boxes_);
    oracleVisible_.reserve(boxes_.size());
    neuralAxisVisible_.reserve(boxes_.size());
    neuralDepthVisible_.reserve(boxes_.size());
    scratch_.reserve(boxes_.size());
    indicesBuilt_ = true;
}

// ---------------------------------------------------------------------------
// IStepModel -- shape
// ---------------------------------------------------------------------------

std::size_t InstanceCullingModel::StepCount(std::uint32_t level) const {
    if (level == kLevelPerView) return kViewCount;
    return kViewCount * kSubVolumesPerView;
}

std::string_view InstanceCullingModel::LevelName(std::uint32_t level) const {
    return (level == kLevelPerView) ? std::string_view("per-view")
                                    : std::string_view("per-sub-volume");
}

std::int64_t InstanceCullingModel::CanonicalIndexOf(std::uint32_t level,
                                                   std::size_t k) const noexcept {
    if (level == kLevelPerView) return static_cast<std::int64_t>(k);
    return static_cast<std::int64_t>(k / kSubVolumesPerView);
}

StepInfo InstanceCullingModel::Describe(std::uint32_t level, std::size_t k) const {
    if (level == kLevelPerView) {
        return StepInfo{ "render / cull",
                         "NOSPNeuralIndex::Query vs BruteForceIndex::Query (per view)", level };
    }
    (void)k;
    const char* function = (subVolumeIndex_ == 0)
                               ? "Frustum::Intersects (NEAR view-depth sub-volume)"
                               : "Frustum::Intersects (FAR view-depth sub-volume)";
    return StepInfo{ "render / cull", function, level };
}

void InstanceCullingModel::Reset() {
    level_ = kLevelPerSubVolume;
    step_ = 0;
    viewIndex_ = 0;
    subVolumeIndex_ = 0;
    axisMismatches_ = 0;
    depthMismatches_ = 0;
    totalAxisMismatches_ = 0;
    totalDepthMismatches_ = 0;
    subVolumeAccepted_ = false;
    testedSubVolume_ = BoundingBox{ { 0.0f, 0.0f, 0.0f }, { 0.0f, 0.0f, 0.0f } };
    cornerFailures_ = 0;
    if (!viewCameras_.empty()) {
        camera_ = viewCameras_.front();
        frustum_ = viewFrusta_.front();
    }
}

void InstanceCullingModel::Apply(std::uint32_t level, std::size_t k) {
    level_ = level;
    step_ = k;
    if (viewCameras_.empty()) return;
    EnsureIndices();

    std::size_t targetView = 0;
    std::uint32_t side = kSubVolumesPerView; // "whole view"
    if (level == kLevelPerView) {
        targetView = std::min(k, viewCameras_.size() - 1);
    } else {
        targetView = std::min(k / kSubVolumesPerView, viewCameras_.size() - 1);
        side = static_cast<std::uint32_t>(k % kSubVolumesPerView);
    }

    // Recompute views 0..targetView so the published totals are a pure function
    // of `k` (the model declares itself rewindable, so this must hold).
    totalAxisMismatches_ = 0;
    totalDepthMismatches_ = 0;
    for (std::size_t view = 0; view <= targetView; ++view) {
        QueryView(view);
        totalAxisMismatches_ += axisMismatches_;
        totalDepthMismatches_ += depthMismatches_;
    }

    viewIndex_ = targetView;
    subVolumeIndex_ = side;
    PublishSubVolume(targetView, side);
}

void InstanceCullingModel::QueryView(std::size_t view) {
    camera_ = viewCameras_[view];
    frustum_ = viewFrusta_[view];

    // --- mode A: the dominant-axis sub-volumes ------------------------------
    neural_.SetViewDepthEnabled(false);
    neural_.SetView(camera_);

    oracleVisible_.clear();
    oracle_.Query(frustum_, oracleVisible_);

    neuralAxisVisible_.clear();
    neural_.Query(frustum_, neuralAxisVisible_);
    axisMismatches_ = SymmetricDifferenceCount(oracleVisible_, neuralAxisVisible_, scratch_);

    // --- mode B: the view-aligned depth (NEAR/FAR) sub-volumes --------------
    neural_.SetViewDepthEnabled(true);
    neural_.SetViewDepthT(0.5f);
    neural_.SetView(camera_);

    neuralDepthVisible_.clear();
    neural_.Query(frustum_, neuralDepthVisible_);
    depthMismatches_ = SymmetricDifferenceCount(oracleVisible_, neuralDepthVisible_, scratch_);

    const float tolerance = 1e-4f * std::max(bounds_.max.x - bounds_.min.x, 1e-3f);
    cornerFailures_ = CountCornerFailures(frustum_, camera_, tolerance);
}

void InstanceCullingModel::PublishSubVolume(std::size_t view, std::uint32_t side) {
    camera_ = viewCameras_[view];
    frustum_ = viewFrusta_[view];
    if (side == 0) {
        testedSubVolume_ = neural_.GetNearBounds();
    } else if (side == 1) {
        testedSubVolume_ = neural_.GetFarBounds();
    } else {
        testedSubVolume_ = neural_.GetSceneBounds();
    }
    subVolumeAccepted_ = frustum_.Intersects(testedSubVolume_);
}

// ---------------------------------------------------------------------------
// Narration
// ---------------------------------------------------------------------------

void InstanceCullingModel::Narrate(NarrationSink& out) const {
    const StepInfo info = Describe(level_, step_);
    out.Field("stage", info.stage);
    out.Field("function", info.function);
    out.FieldF("view", "%zu / %zu (level %u)", viewIndex_, kViewCount - 1, level_);
    out.FieldF("seed", "%llu", static_cast<unsigned long long>(seed_));
    // audit_20261006-182259, M1: say what the object set IS before any number.
    out.Field("object set", "STAND-IN: one AABB per bunny triangle -- NOT placed instances "
                            "(unavailable: test-scene-generator)");

    const char* sideName = (subVolumeIndex_ == 0)   ? "NEAR"
                           : (subVolumeIndex_ == 1) ? "FAR"
                                                    : "both (per-view)";
    out.FieldF("sub-volume test", "%s: %s", sideName, subVolumeAccepted_ ? "accept" : "reject");
    out.FieldF("sub-volume box", "min %.5f %.5f %.5f  max %.5f %.5f %.5f",
               static_cast<double>(testedSubVolume_.min.x),
               static_cast<double>(testedSubVolume_.min.y),
               static_cast<double>(testedSubVolume_.min.z),
               static_cast<double>(testedSubVolume_.max.x),
               static_cast<double>(testedSubVolume_.max.y),
               static_cast<double>(testedSubVolume_.max.z));
    out.FieldF("view-depth members", "near %zu, far %zu, sum %zu of %zu", neural_.GetNearCount(),
               neural_.GetFarCount(), neural_.GetNearCount() + neural_.GetFarCount(),
               boxes_.size());
    out.FieldF("axis members", "left %zu, right %zu", neural_.GetLeftCount(),
               neural_.GetRightCount());

    out.FieldF("visible (oracle)", "%zu", oracleVisible_.size());
    out.FieldF("culled", "%zu of %zu", boxes_.size() - oracleVisible_.size(), boxes_.size());
    out.FieldF("visible (neural axis)", "%zu, mismatches %zu", neuralAxisVisible_.size(),
               axisMismatches_);
    out.FieldF("visible (neural depth)", "%zu, mismatches %zu", neuralDepthVisible_.size(),
               depthMismatches_);
    out.FieldF("oracle parity (this view)", "axis %s, view-depth %s",
               (axisMismatches_ == 0) ? "EXACT" : "BROKEN",
               (depthMismatches_ == 0) ? "EXACT" : "BROKEN");
    out.FieldF("oracle parity (cumulative)", "views 0..%zu: axis %zu, view-depth %zu mismatches",
               viewIndex_, totalAxisMismatches_, totalDepthMismatches_);
    out.FieldF("frustum corner check", "%zu of 8 corners outside any plane", cornerFailures_);

    // ---- the unavailable halves: named, never substituted -------------------
    out.Line("unavailable: test-scene-generator");
    out.Line("  reason: no deterministic multi-instance scene generator");
    out.Line("  not produced: placed bunny instances (count = 0)");
    out.Line("  not produced: per-instance culling of placed copies");
    out.Line("unavailable: neural-index-real-predictor");
    out.Line("  reason: NOSPNeuralIndex still uses its dominant-axis heuristic");
    out.Line("  produced instead: nothing -- the oracle comparison above is real");
}

// ---------------------------------------------------------------------------
// Invariants
// ---------------------------------------------------------------------------

void InstanceCullingModel::RegisterInvariants(InvariantRegistry& reg) {
    // M1: the instance stage itself is unavailable; this pins that the example
    // never presents the per-triangle stand-in as placed instances.
    reg.Add("placed instances reported unavailable", [this]() -> CheckResult {
        if (PlacedInstanceCount() != 0) {
            return CheckResult::Fail("placed instances exist: the stand-in label must be removed");
        }
        return CheckResult::Pass("0 placed instances; culling runs on a per-triangle AABB "
                                 "stand-in, labelled 'unavailable: test-scene-generator'");
    });

    reg.Add("visible set == oracle (axis sub-volumes)", [this]() -> CheckResult {
        if (axisMismatches_ != 0) {
            char detail[192];
            std::snprintf(detail, sizeof(detail),
                          "view %zu: %zu ids differ from BruteForceIndex (%zu vs %zu)",
                          viewIndex_, axisMismatches_, oracleVisible_.size(),
                          neuralAxisVisible_.size());
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "view %zu: %zu ids identical to the oracle",
                      viewIndex_, oracleVisible_.size());
        return CheckResult::Pass(detail);
    });

    reg.Add("visible set == oracle (view-depth)", [this]() -> CheckResult {
        if (depthMismatches_ != 0) {
            char detail[192];
            std::snprintf(detail, sizeof(detail),
                          "view %zu: %zu ids differ from BruteForceIndex (%zu vs %zu)",
                          viewIndex_, depthMismatches_, oracleVisible_.size(),
                          neuralDepthVisible_.size());
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "view %zu: %zu ids identical to the oracle",
                      viewIndex_, oracleVisible_.size());
        return CheckResult::Pass(detail);
    });

    reg.Add("oracle parity holds for every view so far", [this]() -> CheckResult {
        if (totalAxisMismatches_ != 0 || totalDepthMismatches_ != 0) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "views 0..%zu: axis %zu, depth %zu mismatches",
                          viewIndex_, totalAxisMismatches_, totalDepthMismatches_);
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "views 0..%zu: 0 mismatches in both modes",
                      viewIndex_);
        return CheckResult::Pass(detail);
    });

    reg.Add("the oracle output is ascending and unique", [this]() -> CheckResult {
        for (std::size_t i = 1; i < oracleVisible_.size(); ++i) {
            if (oracleVisible_[i] <= oracleVisible_[i - 1]) {
                char detail[192];
                std::snprintf(detail, sizeof(detail), "ids %zu, %zu out of ascending order",
                              oracleVisible_[i - 1], oracleVisible_[i]);
                return CheckResult::Fail(detail);
            }
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "%zu ascending unique ids", oracleVisible_.size());
        return CheckResult::Pass(detail);
    });

    reg.Add("the view-depth partition keeps every instance", [this]() -> CheckResult {
        const std::size_t nearCount = neural_.GetNearCount();
        const std::size_t farCount = neural_.GetFarCount();
        if (nearCount + farCount != boxes_.size()) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "near %zu + far %zu != %zu instances", nearCount,
                          farCount, boxes_.size());
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "near %zu + far %zu = %zu instances", nearCount,
                      farCount, boxes_.size());
        return CheckResult::Pass(detail);
    });

    reg.Add("the axis partition covers every instance", [this]() -> CheckResult {
        // The published counts must satisfy the documented rule
        // (left: min <= splitCoord, right: max >= splitCoord), which is what
        // makes the two sub-volumes a cover with an overlap band.
        const nosp::SpatialSplit& split = neural_.GetActiveSplit();
        const BoundingBox& scene = neural_.GetSceneBounds();
        const int axis = std::clamp(split.axis, 0, 2);
        const float minValue = Component(scene.min, axis);
        const float maxValue = Component(scene.max, axis);
        const float coordinate =
            minValue + std::clamp(split.offset, 0.0f, 1.0f) * (maxValue - minValue);

        std::size_t straddling = 0;
        for (const BoundingBox& box : boxes_) {
            if (Component(box.min, axis) <= coordinate && Component(box.max, axis) >= coordinate) {
                ++straddling;
            }
        }
        const std::size_t expected = boxes_.size() + straddling;
        if (neural_.GetLeftCount() + neural_.GetRightCount() != expected) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "left %zu + right %zu != %zu + %zu straddling",
                          neural_.GetLeftCount(), neural_.GetRightCount(), boxes_.size(),
                          straddling);
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "left %zu + right %zu = %zu + %zu straddling",
                      neural_.GetLeftCount(), neural_.GetRightCount(), boxes_.size(), straddling);
        return CheckResult::Pass(detail);
    });

    reg.Add("a rejected sub-volume hides nothing", [this]() -> CheckResult {
        if (subVolumeAccepted_) {
            return CheckResult::Pass("the sub-volume was accepted; nothing to hide");
        }
        const float epsilon = 1e-6f * std::max(bounds_.max.x - bounds_.min.x, 1e-3f);
        std::size_t hidden = 0;
        for (const std::size_t id : oracleVisible_) {
            if (id < boxes_.size() && Contains(testedSubVolume_, boxes_[id], epsilon)) ++hidden;
        }
        if (hidden != 0) {
            char detail[192];
            std::snprintf(detail, sizeof(detail),
                          "%zu oracle-visible instances inside the rejected sub-volume", hidden);
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "rejected sub-volume contains none of the %zu visible",
                      oracleVisible_.size());
        return CheckResult::Pass(detail);
    });

    reg.Add("every view sees the identical instance set", [this]() -> CheckResult {
        if (boxes_.size() != triangles_.size()) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "%zu instance boxes for %zu triangles",
                          boxes_.size(), triangles_.size());
            return CheckResult::Fail(detail);
        }
        if (HashBoxes(boxes_) != objectSetHash_) {
            return CheckResult::Fail("the object set changed after it was built");
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "%zu instances, hash %016llx unchanged", boxes_.size(),
                      static_cast<unsigned long long>(objectSetHash_));
        return CheckResult::Pass(detail);
    });

    reg.Add("the frustum planes contain the framework corners", [this]() -> CheckResult {
        if (cornerFailures_ != 0) {
            char detail[192];
            std::snprintf(detail, sizeof(detail),
                          "%zu of 8 SceneDrawMath::FrustumCorners outside the extracted planes",
                          cornerFailures_);
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "view %zu: all 8 framework corners inside all 6 planes",
                      viewIndex_);
        return CheckResult::Pass(detail);
    });

    reg.Add("the frustum culls a proper non-empty subset", [this]() -> CheckResult {
        // Without this the oracle comparison would be vacuous: a backend that
        // returned every instance would agree with every other one.
        if (oracleVisible_.empty()) {
            return CheckResult::Fail("the oracle sees nothing: no parity to check");
        }
        if (oracleVisible_.size() >= boxes_.size()) {
            char detail[192];
            std::snprintf(detail, sizeof(detail),
                          "the oracle sees all %zu instances: parity would be vacuous",
                          boxes_.size());
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "view %zu: %zu visible of %zu (%zu culled)",
                      viewIndex_, oracleVisible_.size(), boxes_.size(),
                      boxes_.size() - oracleVisible_.size());
        return CheckResult::Pass(detail);
    });

    reg.Add("missing dependencies are reported, never substituted", [this]() -> CheckResult {
        if (PlacedInstanceSceneAvailable() || RealPredictorAvailable()) {
            return CheckResult::Fail("the model claims a generated scene or a real predictor");
        }
        if (PlacedInstanceCount() != 0) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "placed instance count %zu must be 0",
                          PlacedInstanceCount());
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "entries '%s' and '%s'; 0 placed instances",
                      kInstanceCullingSceneEntry, kInstanceCullingPredictorEntry);
        return CheckResult::Pass(detail);
    });
}

// ---------------------------------------------------------------------------
// Snapshot
// ---------------------------------------------------------------------------

void InstanceCullingModel::WriteSnapshotJson(std::ostream& os) const {
    os << "{";
    os << "\"scene_entry\": \"" << kInstanceCullingSceneEntry << "\", ";
    os << "\"predictor_entry\": \"" << kInstanceCullingPredictorEntry << "\", ";
    os << "\"placed_instance_scene_available\": "
       << (PlacedInstanceSceneAvailable() ? "true" : "false") << ", ";
    os << "\"real_predictor_available\": " << (RealPredictorAvailable() ? "true" : "false") << ", ";
    os << "\"placed_instance_count\": " << PlacedInstanceCount() << ", ";
    os << "\"mesh_file\": \"" << meshFile_ << "\", ";
    os << "\"mesh_triangles\": " << triangles_.size() << ", ";
    os << "\"instance_count\": " << boxes_.size() << ", ";
    os << "\"object_set_hash\": " << objectSetHash_ << ", ";
    os << "\"view_count\": " << viewCameras_.size() << ", ";
    os << "\"view_index\": " << viewIndex_ << ", ";
    os << "\"sub_volume_index\": " << subVolumeIndex_ << ", ";
    os << "\"sub_volume_accepted\": " << (subVolumeAccepted_ ? "true" : "false") << ", ";
    os << "\"sub_volume_min\": [" << FormatFloat(testedSubVolume_.min.x) << ", "
       << FormatFloat(testedSubVolume_.min.y) << ", " << FormatFloat(testedSubVolume_.min.z)
       << "], ";
    os << "\"sub_volume_max\": [" << FormatFloat(testedSubVolume_.max.x) << ", "
       << FormatFloat(testedSubVolume_.max.y) << ", " << FormatFloat(testedSubVolume_.max.z)
       << "], ";
    os << "\"camera_position\": [" << FormatFloat(camera_.position.x) << ", "
       << FormatFloat(camera_.position.y) << ", " << FormatFloat(camera_.position.z) << "], ";
    os << "\"camera_target\": [" << FormatFloat(camera_.target.x) << ", "
       << FormatFloat(camera_.target.y) << ", " << FormatFloat(camera_.target.z) << "], ";
    os << "\"frustum_planes\": [";
    for (std::size_t i = 0; i < 6; ++i) {
        const nosp::spatial::FrustumPlane& plane = frustum_.planes[i];
        if (i != 0) os << ", ";
        os << "{ \"normal\": [" << FormatFloat(plane.normal.x) << ", "
           << FormatFloat(plane.normal.y) << ", " << FormatFloat(plane.normal.z)
           << "], \"distance\": " << FormatFloat(plane.distance) << " }";
    }
    os << "], ";
    os << "\"visible_oracle\": " << oracleVisible_.size() << ", ";
    os << "\"visible_neural_axis\": " << neuralAxisVisible_.size() << ", ";
    os << "\"visible_neural_depth\": " << neuralDepthVisible_.size() << ", ";
    os << "\"axis_mismatches\": " << axisMismatches_ << ", ";
    os << "\"depth_mismatches\": " << depthMismatches_ << ", ";
    os << "\"total_axis_mismatches\": " << totalAxisMismatches_ << ", ";
    os << "\"total_depth_mismatches\": " << totalDepthMismatches_ << ", ";
    os << "\"near_count\": " << neural_.GetNearCount() << ", ";
    os << "\"far_count\": " << neural_.GetFarCount() << ", ";
    os << "\"left_count\": " << neural_.GetLeftCount() << ", ";
    os << "\"right_count\": " << neural_.GetRightCount() << ", ";
    os << "\"frustum_corner_failures\": " << cornerFailures_;
    os << "}";
}

} // namespace nosp::render::example
