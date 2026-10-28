// InferenceRebuildModel -- see
// include/nosp/render/example/models/InferenceRebuildModel.hpp for the contract
// and for the explicit list of what is real and what is unavailable.
//
// This translation unit makes no Raylib call and opens no window: it uses Raylib
// DATA TYPES (Camera3D, Vector3, BoundingBox) plus the pure math in
// `SceneDrawMath.hpp`, and drives only real headless modules
// (DynamicPartitionController, PredictionCache, ViewpointMetricProfiler,
// OrbitRig).

#include "nosp/render/example/models/InferenceRebuildModel.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/neural/OnnxMetadata.hpp"
#include "nosp/neural/RuntimeReplay.hpp"
#include "nosp/render/example/SceneDrawMath.hpp"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <cstdio>
#include <ostream>
#include <string>

namespace nosp::render::example {

namespace {

/// Fixed-precision formatting keeps the snapshot bytes unambiguous and
/// independent of any stream state.
std::string FormatFloat(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return buffer;
}

Vec3 ToVec3(const Vector3& v) noexcept { return Vec3{ v.x, v.y, v.z }; }
Vector3 ToVector3(const Vec3& v) noexcept { return Vector3{ v.x, v.y, v.z }; }

/// Rotate `v` about the unit axis `axis` by `degrees` (Rodrigues). Used only to
/// build the gate-order probe's cameras.
Vec3 RotateAbout(const Vec3& v, const Vec3& axis, float degrees) noexcept {
    const float radians = degrees * kDegToRad;
    const float c = std::cos(radians);
    const float s = std::sin(radians);
    return v * c + Cross(axis, v) * s + axis * (Dot(axis, v) * (1.0f - c));
}

} // namespace

// ---------------------------------------------------------------------------
// Construction / host wiring
// ---------------------------------------------------------------------------

InferenceRebuildModel::InferenceRebuildModel() {
    rayScratch_.reserve(kRayCount);
    hitScratch_.reserve(kRayCount);
    controller_ = std::make_unique<nosp::neural::DynamicPartitionController>(config_);
}

InferenceRebuildModel::~InferenceRebuildModel() = default;

bool InferenceRebuildModel::SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) {
    if (mesh.Empty()) return false;
    // Read before the move: MeshData::BoundingRadius() returns 0 once its
    // triangle list is empty, which would zero the refit gate's scene radius.
    const float sceneRadius = mesh.BoundingRadius();
    triangles_ = std::move(mesh.triangles);
    meshFile_ = std::string(resolvedPath);
    bounds_ = mesh.bounds;
    center_ = mesh.Center();

    // The orbit radius is the real `OrbitRig::AutoRadius` fit, so the scripted
    // path frames the whole bunny the same way every other camera example does.
    orbitRadius_ = nosp::camera::OrbitRig::AutoRadius(bounds_, kFovyDeg, 1.3f);

    // Controller configuration: the real scene sphere, the real pinched offsets
    // and the real feature mode. A bound Model 1 (if one was given) is wired in
    // by `LoadModel` below; without one no predictor is installed.
    config_ = nosp::neural::DynamicPartitionController::Config{};
    config_.bounds = nosp::neural::BoundingSphere{ center_, sceneRadius };
    config_.maxPositionDeltaR = 0.25f;  // in scene radii
    config_.maxDirectionAngleDeg = 3.0f;
    config_.featureMode = nosp::neural::DynamicPartitionController::FeatureMode::Fourier28;

    // The SAH reference for C / C_SAH: built once, on the same triangles.
    {
        nosp::spatial::BuildArena arena;
        sahReference_ = nosp::spatial::SplitConstrainedBuilder::BuildDefaultSAH(
            triangles_, nosp::spatial::BuildConfig{}, arena);
    }
    LoadModel();

    // Cache quantization is scaled to the real scene radius (the default is a
    // unit scene), so the revisit phase really does revisit cache keys.
    quantization_.positionVoxelSize = 0.05f * sceneRadius;
    quantization_.angularStepDeg = 2.5f;
    quantization_.sceneRadius = sceneRadius;
    cache_.SetConfig(quantization_);

    RunGateOrderProbe();
    Reset();
    return true;
}

void InferenceRebuildModel::LoadModel() {
    modelLoaded_ = false;
    modelDatasetStamp_.clear();
    modelEncoder_.clear();
    if (modelPath_.empty()) {
        modelStatus_ = "not requested";
        return;
    }
    // The production setup (shared with nosp_runtime_replay and the neural
    // runtime demo): a missing or UNBOUND model is refused, never replaced.
    nosp::neural::DynamicPartitionController::Config candidate = config_;
    const nosp::neural::Model1Setup setup = nosp::neural::ConfigureModel1(modelPath_, candidate);
    if (setup.exitCode != 0) {
        modelStatus_ = setup.error;
        return;
    }
    nosp::neural::DynamicPartitionController probe(candidate);
    if (!probe.HasModel1Predictor()) {
        modelStatus_ = "the model could not be loaded as Model 1 (contract mismatch or no ONNX Runtime)";
        return;
    }
    config_ = candidate;
    modelLoaded_ = true;
    modelStatus_ = "loaded";
    modelEncoder_ = setup.encoder;
    modelDatasetStamp_ = nosp::neural::ReadOnnxMetadataStampFromFile(modelPath_, "nosp.dataset_sha256");
}

void InferenceRebuildModel::SetSeed(std::uint64_t seed) {
    seed_ = seed;
    if (!triangles_.empty()) Reset();
}

// ---------------------------------------------------------------------------
// IStepModel -- shape
// ---------------------------------------------------------------------------

std::size_t InferenceRebuildModel::StepCount(std::uint32_t level) const {
    if (level == kLevelPerPhase) return kPhaseCount;
    return kFrameCount;
}

std::string_view InferenceRebuildModel::LevelName(std::uint32_t level) const {
    return (level == kLevelPerPhase) ? std::string_view("per-phase")
                                     : std::string_view("per-frame");
}

std::int64_t InferenceRebuildModel::CanonicalIndexOf(std::uint32_t level,
                                                     std::size_t k) const noexcept {
    if (level == kLevelPerPhase) return static_cast<std::int64_t>(k);
    return static_cast<std::int64_t>(k / kFramesPerPhase);
}

StepInfo InferenceRebuildModel::Describe(std::uint32_t level, std::size_t k) const {
    // The stage follows what the step REALLY did (2026-10-17: it used to be a
    // fixed "rebuild" per frame and "infer" per phase, so the strip lit
    // "rebuild" on the 16 frames where nothing was rebuilt): "rebuild" when a
    // tree was built, "infer" when the network ran or the cache answered and
    // the tree was kept, "rebuild" (the gate) on a held frame. A phase reports
    // the furthest stage any of its frames reached.
    bool built = false;
    bool inferred = false;
    if (level == kLevelPerPhase) {
        const std::size_t first = std::min(k, kPhaseCount - 1) * kFramesPerPhase;
        for (std::size_t f = first; f < first + kFramesPerPhase; ++f) {
            built = built || history_[f].rebuilt;
            inferred = inferred || history_[f].inference || history_[f].cacheHit;
        }
        if (built) {
            return StepInfo{ "rebuild", "runtime chain (phase): gate -> cache -> network -> stabilizer -> REBUILD", level };
        }
        if (inferred) {
            return StepInfo{ "infer", "runtime chain (phase): gate -> cache/network -> stabilizer kept the tree", level };
        }
        return StepInfo{ "rebuild", "runtime chain (phase): the gate held on every frame", level };
    }
    (void)k;
    if (refitRan_) return StepInfo{ "rebuild", "DynamicPartitionController::Refit (tree rebuilt)", level };
    if (inferenceRan_ || cacheHit_) {
        return StepInfo{ "infer",
                         inferenceRan_ ? "DynamicPartitionController::Refit (network asked; tree kept)"
                                       : "DynamicPartitionController::Refit (cache answered; tree kept)",
                         level };
    }
    return StepInfo{ "rebuild",
                     gateFired_ ? "DynamicPartitionController::Refit" : "DynamicPartitionController::ShouldRefit (held)",
                     level };
}

const char* InferenceRebuildModel::PhaseName() const noexcept {
    static const char* const kNames[kPhaseCount] = { "static",    "slow orbit", "fast orbit",
                                                     "jitter",    "revisit",    "teleport" };
    return (phase_ < kPhaseCount) ? kNames[phase_] : "unknown";
}

// ---------------------------------------------------------------------------
// Scripted camera path -- a pure function of (seed, frame)
// ---------------------------------------------------------------------------

float InferenceRebuildModel::Jitter(std::size_t f, std::uint32_t channel) const noexcept {
    // splitmix64: deterministic, seed-driven, no state carried between frames.
    std::uint64_t x = seed_ + 0x9E3779B97F4A7C15ull * (static_cast<std::uint64_t>(f) + 1ull) +
                      0xBF58476D1CE4E5B9ull * (static_cast<std::uint64_t>(channel) + 1ull);
    x += 0x9E3779B97F4A7C15ull;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
    x = x ^ (x >> 31);
    const double unit = static_cast<double>(x >> 11) * (1.0 / 9007199254740992.0); // [0, 1)
    return static_cast<float>(unit * 2.0 - 1.0);
}

ScriptedPose InferenceRebuildModel::PoseForFrame(std::size_t f) const noexcept {
    if (f >= kFrameCount) f = kFrameCount - 1;
    const std::size_t phase = f / kFramesPerPhase;
    const std::size_t inPhase = f % kFramesPerPhase;

    ScriptedPose pose{};
    pose.radius = orbitRadius_;
    switch (phase) {
        case 0: // static: six identical frames -> the gate fires exactly once
            pose.azimuthDeg = 0.0f;
            pose.elevationDeg = 20.0f;
            break;
        case 1: // slow orbit: +1.2 deg per frame, under both gate thresholds
            pose.azimuthDeg = 10.0f + 1.2f * static_cast<float>(inPhase);
            pose.elevationDeg = 20.0f;
            break;
        case 2: // fast orbit: +45 deg per frame, over both gate thresholds
            pose.azimuthDeg = 30.0f + 45.0f * static_cast<float>(inPhase);
            pose.elevationDeg = 20.0f;
            break;
        case 3: // jitter: sub-threshold wobble around the last fast-orbit pose
            // Bounded so the WORST-CASE pairwise deviation stays well under the
            // gate thresholds: |delta elevation| <= 2.0 deg and
            // |delta azimuth| <= 0.6 deg combine to < 2.1 deg (< 3.0 deg), and
            // the radius wobble keeps the position delta <= 0.06 (< 0.25).
            pose.azimuthDeg = 30.0f + 45.0f * static_cast<float>(kFramesPerPhase - 1) +
                              0.30f * Jitter(f, 0);
            pose.elevationDeg = 20.0f + 1.00f * Jitter(f, 1);
            pose.radius = orbitRadius_ + 0.03f * Jitter(f, 2);
            break;
        case 4: { // revisit: the EXACT slow-orbit poses, so cache keys recur
            const ScriptedPose revisited = PoseForFrame(kFramesPerPhase + inPhase);
            pose.azimuthDeg = revisited.azimuthDeg;
            pose.elevationDeg = revisited.elevationDeg;
            pose.radius = revisited.radius;
            break;
        }
        case 5: // teleport: large azimuth jump and a large elevation sweep
            pose.azimuthDeg = 180.0f + 30.0f * static_cast<float>(inPhase);
            pose.elevationDeg = -60.0f + 24.0f * static_cast<float>(inPhase);
            break;
        default:
            break;
    }
    return pose;
}

Camera3D InferenceRebuildModel::CameraFromPose(const ScriptedPose& pose) const noexcept {
    // `OrbitRig::SphericalToCartesian` is the real production spherical->camera
    // conversion; only the (phase, frame) schedule above belongs to this example.
    const Vector3 offset = nosp::camera::OrbitRig::SphericalToCartesian(
        pose.radius, pose.azimuthDeg * kDegToRad, pose.elevationDeg * kDegToRad, true);
    Camera3D camera{};
    camera.position = Vector3{ center_.x + offset.x, center_.y + offset.y, center_.z + offset.z };
    camera.target = center_;
    camera.up = Vector3{ 0.0f, 1.0f, 0.0f };
    camera.fovy = kFovyDeg;
    camera.projection = CAMERA_PERSPECTIVE;
    return camera;
}

// ---------------------------------------------------------------------------
// Reset / apply
// ---------------------------------------------------------------------------

void InferenceRebuildModel::InternalReset() {
    controller_ = std::make_unique<nosp::neural::DynamicPartitionController>(config_);
    cache_.Clear();
    cache_.SetConfig(quantization_);
    stabilizer_ = nosp::neural::SplitStabilizer{};
    if (modelLoaded_) {
        // Hooked in exactly as RunReplay hooks its own; warmed up before frame 0
        // as an engine does at load.
        controller_->SetPredictionCache(&cache_);
        controller_->SetStabilizer(&stabilizer_);
        (void)controller_->WarmUpPredictor();
    }
    inferenceRan_ = false;
    stabilizerAccepted_ = true;
    splitNeural_ = false;
    splitAxis_ = -1;
    splitOffset_ = 0.0f;
    proposedAxis_ = -1;
    proposedOffset_ = 0.0f;
    inferenceCount_ = 0;
    cacheHitCount_ = 0;
    suppressedCount_ = 0;
    staticPhaseInferences_ = 0;
    costSahSameRays_ = 0.0;
    costRatioSum_ = 0.0;
    history_.fill(FrameRecord{});

    level_ = kLevelPerFrame;
    step_ = 0;
    appliedFrames_ = 0;
    refitsPerformed_ = 0;
    gateTrueFrames_ = 0;
    staticPhaseGateCount_ = 0;
    staticPhaseRefitCount_ = 0;
    jitterPhaseGateCount_ = 0;
    jitterPhaseFrames_ = 0;
    teleportPhaseGateCount_ = 0;
    teleportPhaseFrames_ = 0;
    hasLastRefitPose_ = false;
    costMeasured_ = false;
    costPrimary_ = 0.0;
    costBoxTests_ = 0;
    costTriTests_ = 0;
    costHits_ = 0;
    costRays_ = 0;
    gateFired_ = false;
    refitRan_ = false;
    refitNeural_ = false;
    cacheHit_ = false;
    cameraDirty_ = false;
    cacheKey_ = 0;
    lastPosDelta_ = 0.0f;
    lastDirAngleDeg_ = 0.0f;

    frame_ = 0;
    phase_ = 0;
    frameInPhase_ = 0;
    camera_ = CameraFromPose(PoseForFrame(0));
}

void InferenceRebuildModel::Reset() { InternalReset(); }

void InferenceRebuildModel::Apply(std::uint32_t level, std::size_t k) {
    level_ = level;
    step_ = k;

    std::size_t first = k;
    std::size_t last = k;
    if (level == kLevelPerPhase) {
        first = k * kFramesPerPhase;
        last = first + kFramesPerPhase - 1;
    }
    if (first >= kFrameCount) {
        first = kFrameCount - 1;
        last = kFrameCount - 1;
    }
    if (last >= kFrameCount) last = kFrameCount - 1;

    // The model accumulates, so the player replays from `Reset()` for a
    // back-step. This guard also makes a direct `Apply(level, k)` after a seek
    // land on a clean state instead of continuing from the wrong frame.
    if (appliedFrames_ != first) InternalReset();

    for (std::size_t f = first; f <= last; ++f) ApplyFrame(f);
}

void InferenceRebuildModel::ApplyFrame(std::size_t f) {
    ++appliedFrames_;
    frame_ = f;
    phase_ = f / kFramesPerPhase;
    frameInPhase_ = f % kFramesPerPhase;

    camera_ = CameraFromPose(PoseForFrame(f));

    // Deltas relative to the camera that produced the live tree. They describe
    // what the gate is looking at; they are narration, not the decision itself.
    if (hasLastRefitPose_) {
        lastPosDelta_ = Length(ToVec3(camera_.position) - ToVec3(lastRefitCamera_.position));
        const Vec3 d0 = Normalize(ToVec3(camera_.target) - ToVec3(camera_.position));
        const Vec3 d1 = Normalize(ToVec3(lastRefitCamera_.target) - ToVec3(lastRefitCamera_.position));
        const float cosAngle = std::clamp(Dot(d0, d1), -1.0f, 1.0f);
        lastDirAngleDeg_ = static_cast<float>(std::acos(static_cast<double>(cosAngle))) / kDegToRad;
    } else {
        lastPosDelta_ = 0.0f;
        lastDirAngleDeg_ = 0.0f;
    }

    // ---- 1. refit gate (the real decision, in the real order) --------------
    controller_->AdvanceFrame();
    controller_->SetFrameTimeSec(static_cast<double>(f) / kFrameHz);
    gateFired_ = controller_->ShouldRefit(camera_);
    if (gateFired_) {
        ++gateTrueFrames_;
        if (phase_ == 0) ++staticPhaseGateCount_;
        if (phase_ == 3) ++jitterPhaseGateCount_;
        if (phase_ == 5) ++teleportPhaseGateCount_;
    }
    if (phase_ == 3) ++jitterPhaseFrames_;
    if (phase_ == 5) ++teleportPhaseFrames_;

    cacheKey_ = cache_.ComputeHashKey(camera_);
    cameraDirty_ = cache_.IsCameraDirty(camera_);
    refitRan_ = false;
    refitNeural_ = false;
    inferenceRan_ = false;
    stabilizerAccepted_ = true;
    cacheHit_ = false;
    proposedAxis_ = -1;
    proposedOffset_ = 0.0f;

    if (modelLoaded_) {
        // ---- 2.-5. the REAL chain, inside Refit (cache -> inference ->
        // stabilizer -> rebuild), read back from its telemetry -- the same
        // calls RunReplay makes on a gated frame.
        if (gateFired_) {
            const std::uint64_t before = controller_->Stats().refitCount;
            refitNeural_ = controller_->Refit(triangles_, camera_);
            const nosp::neural::FrameTelemetry& t = controller_->LastFrameTelemetry();
            cacheHit_ = t.cacheHit;
            inferenceRan_ = t.inferenceRan;
            stabilizerAccepted_ = t.stabilizerAccepted;
            proposedAxis_ = t.proposedAxis;
            proposedOffset_ = t.proposedOffset;
            refitRan_ = controller_->Stats().refitCount > before;
            if (t.rebuildRan) {
                splitNeural_ = t.neural && t.axis >= 0;
                splitAxis_ = t.axis;
                splitOffset_ = t.offset;
            }
            if (inferenceRan_) {
                ++inferenceCount_;
                if (phase_ == 0) ++staticPhaseInferences_;
            }
            if (cacheHit_) ++cacheHitCount_;
            if (!stabilizerAccepted_) ++suppressedCount_;
        }
    } else {
        // ---- 2. prediction cache (driven by hand: nothing to insert) --------
        nosp::SpatialSplit cachedSplit{};
        float cachedConfidence = 0.0f;
        cacheHit_ = cache_.Lookup(camera_, cachedSplit, cachedConfidence);
        (void)cachedSplit;
        (void)cachedConfidence;
        // ---- 3./4. no model: no inference, no stabilizer decision ----------
        // ---- 5. rebuild (the controller's SAH fallback) --------------------
        if (gateFired_) {
            const std::uint64_t before = controller_->Stats().refitCount;
            refitNeural_ = controller_->Refit(triangles_, camera_);
            refitRan_ = controller_->Stats().refitCount > before;
        }
        cache_.UpdateLastCamera(camera_);
    }

    if (refitRan_) {
        ++refitsPerformed_;
        if (phase_ == 0) ++staticPhaseRefitCount_;
    }
    if (gateFired_) {
        // The gate compares against the camera of its last ACCEPTED decision,
        // which advances on a gated frame even when the stabilizer keeps the
        // tree (DynamicPartitionController: "the refit camera still advances").
        lastRefitCamera_ = camera_;
        hasLastRefitPose_ = true;
    }
    // Every frame: the live tree and the SAH tree on this frame's rays.
    MeasureCost();

    FrameRecord& record = history_[f];
    record.applied = true;
    record.gate = gateFired_;
    record.cacheHit = cacheHit_;
    record.inference = inferenceRan_;
    record.rebuilt = refitRan_;
    record.kept = gateFired_ && !refitRan_;
    record.proposedAxis = proposedAxis_;
    record.proposedOffset = proposedOffset_;
    record.costRatio = (costSahSameRays_ > 0.0) ? costPrimary_ / costSahSameRays_ : 1.0;
}

void InferenceRebuildModel::MeasureCost() {
    // Real rays from the very camera the rebuild was framed with, then the real
    // composite traversal cost through the instrumented kernel. The tree is the
    // one the controller just published (the SAH baseline, today).
    nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera_, kRayGridSide, kAspect,
                                                           rayScratch_);
    if (hitScratch_.size() < rayScratch_.size()) hitScratch_.resize(rayScratch_.size());
    const nosp::camera::ViewpointMetrics metrics =
        nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(
            controller_->CurrentTree(), triangles_, rayScratch_,
            std::span<nosp::spatial::RayHit>(hitScratch_.data(), rayScratch_.size()));

    costPrimary_ = metrics.primaryCost;
    costBoxTests_ = metrics.boxTests;
    costTriTests_ = metrics.triTests;
    costHits_ = metrics.hitCount;
    costRays_ = rayScratch_.size();
    costCamera_ = camera_;
    costMeasured_ = true;

    // The SAH reference on the SAME rays (fresh hit records).
    std::fill(hitScratch_.begin(), hitScratch_.begin() + static_cast<std::ptrdiff_t>(rayScratch_.size()),
              nosp::spatial::RayHit{});
    costSahSameRays_ = nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(
                           sahReference_, triangles_, rayScratch_,
                           std::span<nosp::spatial::RayHit>(hitScratch_.data(), rayScratch_.size()))
                           .primaryCost;
    costRatioSum_ += (costSahSameRays_ > 0.0) ? costPrimary_ / costSahSameRays_ : 1.0;
}

// ---------------------------------------------------------------------------
// Gate-order probe: a differential check of the REAL gate on a probe controller
// ---------------------------------------------------------------------------

void InferenceRebuildModel::RunGateOrderProbe() {
    gateOrderOk_ = false;
    gateOrderDetail_[0] = '\0';
    const auto setDetail = [&](const char* message) {
        std::snprintf(gateOrderDetail_, sizeof(gateOrderDetail_), "%s", message);
    };

    if (triangles_.empty()) {
        setDetail("no mesh: probe not run");
        return;
    }

    // A SEPARATE controller, so the probe never perturbs the live loop.
    nosp::neural::DynamicPartitionController probe(config_);
    const Camera3D c0 = CameraFromPose(PoseForFrame(0));

    // Rule 1: nothing built yet -> refit, whatever the camera says.
    if (!probe.ShouldRefit(c0)) {
        setDetail("fresh controller did not request the first refit");
        return;
    }
    probe.Refit(triangles_, c0);

    // Rule 1 again: an unchanged camera must not refit once a tree exists.
    if (probe.ShouldRefit(c0)) {
        setDetail("an unchanged camera still requested a refit");
        return;
    }

    const Vec3 position = ToVec3(c0.position);
    const Vec3 target = ToVec3(c0.target);
    const Vec3 forward = Normalize(target - position);
    const Vec3 up = ToVec3(c0.up);
    const Vec3 right = Normalize(Cross(forward, up));
    const float distance = Length(target - position);

    // Rule 2: a large POSITION delta with an UNCHANGED direction must refit.
    const Vec3 shift = right * (10.0f * config_.maxPositionDeltaR * config_.bounds.radius);
    Camera3D moved{};
    moved.up = c0.up;
    moved.fovy = c0.fovy;
    moved.projection = c0.projection;
    moved.position = ToVector3(position + shift);
    moved.target = ToVector3(target + shift);
    if (!probe.ShouldRefit(moved)) {
        setDetail("a 10x position move with no pivot did not request a refit");
        return;
    }

    // Rule 3: a large DIRECTION pivot with an unchanged position must refit.
    Camera3D pivoted = c0;
    pivoted.target = ToVector3(position + RotateAbout(forward, right, 20.0f) * distance);
    if (!probe.ShouldRefit(pivoted)) {
        setDetail("a 20 deg pivot with no translation did not request a refit");
        return;
    }

    // Rule 4: both metrics under their thresholds -> no refit.
    Camera3D sub{};
    sub.up = c0.up;
    sub.fovy = c0.fovy;
    sub.projection = c0.projection;
    const Vec3 tinyShift = right * (0.1f * config_.maxPositionDeltaR * config_.bounds.radius);
    sub.position = ToVector3(position + tinyShift);
    sub.target = ToVector3(position + tinyShift + RotateAbout(forward, right, 0.5f) * distance);
    if (probe.ShouldRefit(sub)) {
        setDetail("a sub-threshold move+pivot requested a refit");
        return;
    }

    // Rule 5: a direction that cannot be computed counts as changed.
    Camera3D degenerate = c0;
    degenerate.target = degenerate.position;
    if (!probe.ShouldRefit(degenerate)) {
        setDetail("a degenerate view direction did not request a refit");
        return;
    }

    gateOrderOk_ = true;
    setDetail("order holds: never-built -> position -> direction -> unchanged; "
         "degenerate direction refits");
}

// ---------------------------------------------------------------------------
// Narration
// ---------------------------------------------------------------------------

void InferenceRebuildModel::Narrate(NarrationSink& out) const {
    const StepInfo info = Describe(level_, step_);
    out.Field("stage", info.stage);
    out.Field("function", info.function);
    out.FieldF("frame", "%zu / %zu (level %u)", frame_, kFrameCount - 1, level_);
    out.FieldF("phase", "%zu '%s' frame %zu / %zu", phase_, PhaseName(), frameInPhase_,
               kFramesPerPhase - 1);
    out.FieldF("seed", "%llu", static_cast<unsigned long long>(seed_));
    out.FieldF("camera position", "%.6f %.6f %.6f", static_cast<double>(camera_.position.x),
               static_cast<double>(camera_.position.y), static_cast<double>(camera_.position.z));
    out.FieldF("orbit radius / fovy", "%.6f / %.1f deg", static_cast<double>(orbitRadius_),
               static_cast<double>(kFovyDeg));

    // ---- gate ---------------------------------------------------------------
    out.FieldF("refit gate", "%s (posDelta %.6f, dirAngle %.4f deg)",
               gateFired_ ? "REFIT" : "hold", static_cast<double>(lastPosDelta_),
               static_cast<double>(lastDirAngleDeg_));
    out.FieldF("gate thresholds", "pos %.3f R, dir %.3f deg",
               static_cast<double>(config_.maxPositionDeltaR),
               static_cast<double>(config_.maxDirectionAngleDeg));

    // ---- cache --------------------------------------------------------------
    out.FieldF("cache lookup", "%s (key %016llx, dirty %s)", cacheHit_ ? "hit" : "miss",
               static_cast<unsigned long long>(cacheKey_), cameraDirty_ ? "yes" : "no");
    const nosp::neural::CacheTelemetry& telemetry = cache_.GetTelemetry();
    out.FieldF("cache telemetry", "lookups %llu hits %llu misses %llu inserts %llu",
               static_cast<unsigned long long>(telemetry.lookups),
               static_cast<unsigned long long>(telemetry.hits),
               static_cast<unsigned long long>(telemetry.misses),
               static_cast<unsigned long long>(telemetry.insertions));

    // ---- rebuild ------------------------------------------------------------
    const nosp::neural::DynamicPartitionController::ControllerStats& stats = controller_->Stats();
    out.FieldF("rebuild", "%s",
               refitRan_ ? (refitNeural_ ? "neural forced root" : "SAH baseline")
                         : (gateFired_ ? "not run (stabilizer kept the tree)" : "not run (gate held)"));
    out.FieldF("refits (total / neural / sah)", "%llu / %llu / %llu",
               static_cast<unsigned long long>(stats.refitCount),
               static_cast<unsigned long long>(stats.neuralRefitCount),
               static_cast<unsigned long long>(stats.sahFallbackCount));
    out.FieldF("controller error", "%s", controller_->LastError());
    out.FieldF("tree nodes / prims", "%zu / %zu", controller_->CurrentTree().nodes.size(),
               controller_->CurrentTree().primIndices.size());

    // ---- cost ---------------------------------------------------------------
    if (costMeasured_) {
        out.FieldF("cost (Ct*box + Ci*tri)", "%.3f  [box %llu, tri %llu, %zu rays, %u hits]",
                   costPrimary_, static_cast<unsigned long long>(costBoxTests_),
                   static_cast<unsigned long long>(costTriTests_), costRays_,
                   static_cast<unsigned>(costHits_));
    } else {
        out.Field("cost (Ct*box + Ci*tri)", "not measured yet (no rebuild)");
    }

    out.FieldF("NOSP tree / static SAH", "%.4f (mean %.4f)",
               costSahSameRays_ > 0.0 ? costPrimary_ / costSahSameRays_ : 1.0, MeanCostRatio());

    if (modelLoaded_) {
        static const char* const kAxis[3] = { "X", "Y", "Z" };
        const auto axisName = [](int a) { return (a >= 0 && a < 3) ? kAxis[a] : "-"; };
        out.Field("model", std::filesystem::path(modelPath_).filename().string());
        out.FieldF("model dataset", "%.16s...", modelDatasetStamp_.c_str());
        out.FieldF("this frame", "cache %s, inference %s, stabilizer %s", cacheHit_ ? "hit" : "-",
                   inferenceRan_ ? "ran" : "-", gateFired_ ? (stabilizerAccepted_ ? "accept" : "keep") : "-");
        if (proposedAxis_ >= 0) {
            out.FieldF("proposed split", "%s @ %.4f", axisName(proposedAxis_), static_cast<double>(proposedOffset_));
        }
        out.FieldF("built split", "%s @ %.4f", axisName(splitAxis_), static_cast<double>(splitOffset_));
        out.FieldF("totals", "%zu inferences, %zu hits, %zu kept, %zu rebuilt", inferenceCount_, cacheHitCount_,
                   suppressedCount_, refitsPerformed_);
        // The stabilizer's own rebuild budget (SplitStabilizer::GetTelemetry).
        const nosp::neural::StabilizerTelemetry& stab = stabilizer_.GetTelemetry();
        out.FieldF("stabilizer", "%llu rebuilds, %llu suppressed, %llu axis switches",
                   static_cast<unsigned long long>(stab.rebuildCount),
                   static_cast<unsigned long long>(stab.suppressedRebuildCount),
                   static_cast<unsigned long long>(stab.axisSwitches));
        return;
    }
    // ---- no model: named, never substituted ---------------------------------
    out.Line("no model: gate + SAH rebuild only");
    out.Field("  reason", modelStatus_);
    out.Line("  not produced: axis logits, split offset, stabilizer decision");
}

// ---------------------------------------------------------------------------
// Invariants -- every one is a property of real state, none of a substitute
// ---------------------------------------------------------------------------

void InferenceRebuildModel::RegisterInvariants(InvariantRegistry& reg) {
    reg.Add("the model state is honest", [this]() -> CheckResult {
        const nosp::neural::DynamicPartitionController::ControllerStats& stats =
            controller_->Stats();
        const nosp::neural::CacheTelemetry& telemetry = cache_.GetTelemetry();
        if (modelLoaded_) {
            // A bound model: installed as a READY predictor and stamped with the
            // dataset it was trained on (ConfigureModel1 refuses anything else).
            if (!controller_->HasModel1Predictor()) {
                return CheckResult::Fail("a model is reported loaded but no Model 1 predictor is ready");
            }
            if (modelDatasetStamp_.size() != 64) {
                return CheckResult::Fail("the loaded model carries no 64-hex nosp.dataset_sha256 stamp");
            }
            char detail[192];
            std::snprintf(detail, sizeof(detail), "bound Model 1 installed (dataset %.12s...); %llu neural trees",
                          modelDatasetStamp_.c_str(), static_cast<unsigned long long>(stats.neuralRefitCount));
            return CheckResult::Pass(detail);
        }
        if (BoundModelAvailable() || NeuralTreeAvailable()) {
            return CheckResult::Fail("the model claims a bound Model 1 / neural tree");
        }
        if (stats.neuralRefitCount != 0) {
            char detail[192];
            std::snprintf(detail, sizeof(detail),
                          "neuralRefitCount %llu with no predictor installed",
                          static_cast<unsigned long long>(stats.neuralRefitCount));
            return CheckResult::Fail(detail);
        }
        if (telemetry.insertions != 0) {
            char detail[192];
            std::snprintf(detail, sizeof(detail),
                          "cache insertions %llu with no prediction source",
                          static_cast<unsigned long long>(telemetry.insertions));
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "no model (%.80s); neuralRefits 0, cache inserts 0",
                      modelStatus_.c_str());
        return CheckResult::Pass(detail);
    });

    reg.Add("static path gates exactly once", [this]() -> CheckResult {
        if (staticPhaseGateCount_ != 1 || staticPhaseRefitCount_ != 1) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "static phase gates %zu, rebuilds %zu",
                          staticPhaseGateCount_, staticPhaseRefitCount_);
            return CheckResult::Fail(detail);
        }
        if (modelLoaded_ && staticPhaseInferences_ != 1) {
            // The plan's HTP row: a static camera costs exactly one inference.
            char detail[192];
            std::snprintf(detail, sizeof(detail), "static phase ran %zu inferences (plan: exactly 1)",
                          staticPhaseInferences_);
            return CheckResult::Fail(detail);
        }
        char detail[192];
        if (modelLoaded_) {
            std::snprintf(detail, sizeof(detail), "6 identical frames: %zu gate, %zu inference, %zu rebuild",
                          staticPhaseGateCount_, staticPhaseInferences_, staticPhaseRefitCount_);
        } else {
            std::snprintf(detail, sizeof(detail), "6 identical frames: %zu gate, %zu rebuild (no model: no inference)",
                          staticPhaseGateCount_, staticPhaseRefitCount_);
        }
        return CheckResult::Pass(detail);
    });

    reg.Add("sub-threshold motion never refits", [this]() -> CheckResult {
        if (jitterPhaseGateCount_ != 0) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "jitter phase gated %zu of %zu frames",
                          jitterPhaseGateCount_, jitterPhaseFrames_);
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "jitter: %zu frames, 0 gate (all under threshold)",
                      jitterPhaseFrames_);
        return CheckResult::Pass(detail);
    });

    reg.Add("large motion always refits", [this]() -> CheckResult {
        if (teleportPhaseGateCount_ != teleportPhaseFrames_) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "teleport gated %zu of %zu frames",
                          teleportPhaseGateCount_, teleportPhaseFrames_);
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "teleport: %zu of %zu frames gate",
                      teleportPhaseGateCount_, teleportPhaseFrames_);
        return CheckResult::Pass(detail);
    });

    reg.Add("gate order is fixed (live probe)", [this]() -> CheckResult {
        if (!gateOrderOk_) return CheckResult::Fail(gateOrderDetail_);
        return CheckResult::Pass(gateOrderDetail_);
    });

    reg.Add("every gated frame is decided once", [this]() -> CheckResult {
        const nosp::neural::CacheTelemetry& telemetry = cache_.GetTelemetry();
        if (modelLoaded_) {
            // With a model the chain runs inside Refit, on gated frames only:
            // each gated frame is answered by the cache OR by an inference, and
            // ends in a rebuild OR a stabilizer suppression -- never both,
            // never neither (the order RunReplay measures).
            if (inferenceCount_ + cacheHitCount_ != gateTrueFrames_) {
                char detail[192];
                std::snprintf(detail, sizeof(detail), "gated %zu != inferences %zu + cache hits %zu",
                              gateTrueFrames_, inferenceCount_, cacheHitCount_);
                return CheckResult::Fail(detail);
            }
            if (refitsPerformed_ + suppressedCount_ != gateTrueFrames_) {
                char detail[192];
                std::snprintf(detail, sizeof(detail), "gated %zu != rebuilds %zu + suppressed %zu",
                              gateTrueFrames_, refitsPerformed_, suppressedCount_);
                return CheckResult::Fail(detail);
            }
            char detail[192];
            std::snprintf(detail, sizeof(detail), "%zu gated = %zu inferences + %zu hits = %zu rebuilds + %zu kept",
                          gateTrueFrames_, inferenceCount_, cacheHitCount_, refitsPerformed_, suppressedCount_);
            return CheckResult::Pass(detail);
        }
        if (refitsPerformed_ != gateTrueFrames_) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "rebuilds %zu != gated frames %zu",
                          refitsPerformed_, gateTrueFrames_);
            return CheckResult::Fail(detail);
        }
        if (telemetry.lookups != appliedFrames_) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "cache lookups %llu != frames %zu",
                          static_cast<unsigned long long>(telemetry.lookups), appliedFrames_);
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "%zu frames: %zu gated, %zu rebuilt, %llu lookups",
                      appliedFrames_, gateTrueFrames_, refitsPerformed_,
                      static_cast<unsigned long long>(telemetry.lookups));
        return CheckResult::Pass(detail);
    });

    reg.Add("no cache hit without a prediction", [this]() -> CheckResult {
        const nosp::neural::CacheTelemetry& telemetry = cache_.GetTelemetry();
        if (modelLoaded_) {
            // A hit returns a split some earlier inference stored.
            if (telemetry.hits != cacheHitCount_ || (telemetry.hits > 0 && telemetry.insertions == 0)) {
                char detail[192];
                std::snprintf(detail, sizeof(detail), "hits %llu (frames %zu) with %llu insertions",
                              static_cast<unsigned long long>(telemetry.hits), cacheHitCount_,
                              static_cast<unsigned long long>(telemetry.insertions));
                return CheckResult::Fail(detail);
            }
            char detail[192];
            std::snprintf(detail, sizeof(detail), "%llu hits, each on a stored prediction (%llu inserted)",
                          static_cast<unsigned long long>(telemetry.hits),
                          static_cast<unsigned long long>(telemetry.insertions));
            return CheckResult::Pass(detail);
        }
        if (telemetry.hits != 0 || cacheHit_) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "hits %llu",
                          static_cast<unsigned long long>(telemetry.hits));
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "0 hits in %llu lookups (nothing to retrieve)",
                      static_cast<unsigned long long>(telemetry.lookups));
        return CheckResult::Pass(detail);
    });

    reg.Add("refit accounting is consistent", [this]() -> CheckResult {
        const nosp::neural::DynamicPartitionController::ControllerStats& stats =
            controller_->Stats();
        if (stats.refitCount != stats.neuralRefitCount + stats.sahFallbackCount) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "refit %llu != neural %llu + sah %llu",
                          static_cast<unsigned long long>(stats.refitCount),
                          static_cast<unsigned long long>(stats.neuralRefitCount),
                          static_cast<unsigned long long>(stats.sahFallbackCount));
            return CheckResult::Fail(detail);
        }
        if (stats.refitCount != refitsPerformed_) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "controller refits %llu != observed %zu",
                          static_cast<unsigned long long>(stats.refitCount), refitsPerformed_);
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "refit %llu == neural %llu + sah %llu",
                      static_cast<unsigned long long>(stats.refitCount),
                      static_cast<unsigned long long>(stats.neuralRefitCount),
                      static_cast<unsigned long long>(stats.sahFallbackCount));
        return CheckResult::Pass(detail);
    });

    reg.Add("the tree covers every triangle once", [this]() -> CheckResult {
        const nosp::spatial::FlatBVH& tree = controller_->CurrentTree();
        if (!HasTree()) return CheckResult::Fail("no tree has been built yet");
        if (tree.primIndices.size() != triangles_.size()) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "primIndices %zu != triangles %zu",
                          tree.primIndices.size(), triangles_.size());
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "%zu nodes, %zu prims for %zu triangles",
                      tree.nodes.size(), tree.primIndices.size(), triangles_.size());
        return CheckResult::Pass(detail);
    });

    reg.Add("cost rays belong to this frame's camera", [this]() -> CheckResult {
        if (!costMeasured_) {
            return CheckResult::NotApplicable("no cost measurement yet (no rebuild)");
        }
        if (rayScratch_.empty()) return CheckResult::Fail("cost ray set is empty");
        // `ViewpointMetricProfiler::GenerateRayGrid` unprojects a NEAR-PLANE grid,
        // so a correct ray set is: every origin on the rebuild camera's near
        // plane, every direction a unit vector pointing forward. Checked here so
        // "the cost was measured on this camera's rays" is a real assertion.
        const Vec3 forward = Normalize(ToVec3(costCamera_.target) - ToVec3(costCamera_.position));
        const float planeTolerance = 1e-3f * kNearDist + 1e-5f * orbitRadius_;
        std::size_t offPlane = 0;
        std::size_t notUnit = 0;
        std::size_t backwards = 0;
        for (const Ray& ray : rayScratch_) {
            const float depth = Dot(forward, ToVec3(ray.position) - ToVec3(costCamera_.position));
            if (std::fabs(depth - kNearDist) > planeTolerance) ++offPlane;
            if (std::fabs(Length(ToVec3(ray.direction)) - 1.0f) > 1e-4f) ++notUnit;
            if (Dot(forward, ToVec3(ray.direction)) <= 0.0f) ++backwards;
        }
        if (offPlane != 0 || notUnit != 0 || backwards != 0) {
            char detail[192];
            std::snprintf(detail, sizeof(detail),
                          "%zu off the near plane, %zu non-unit, %zu backwards (of %zu rays)",
                          offPlane, notUnit, backwards, rayScratch_.size());
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "%zu rays on this camera's near plane", rayScratch_.size());
        return CheckResult::Pass(detail);
    });

    reg.Add("cost is finite and non-negative", [this]() -> CheckResult {
        if (!costMeasured_) return CheckResult::Pass("no cost measurement yet (no rebuild)");
        if (!std::isfinite(costPrimary_) || costPrimary_ < 0.0) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "cost %s", FormatFloat(costPrimary_).c_str());
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "cost %.3f = 1.0*%llu + 1.2*%llu", costPrimary_,
                      static_cast<unsigned long long>(costBoxTests_),
                      static_cast<unsigned long long>(costTriTests_));
        return CheckResult::Pass(detail);
    });

    reg.Add("the live tree and SAH are scored on the same rays", [this]() -> CheckResult {
        if (!costMeasured_) return CheckResult::Fail("no cost measured this frame");
        if (!std::isfinite(costSahSameRays_) || !(costSahSameRays_ > 0.0)) {
            char detail[96];
            std::snprintf(detail, sizeof(detail), "C_SAH %s", FormatFloat(costSahSameRays_).c_str());
            return CheckResult::Fail(detail);
        }
        if (!modelLoaded_ && costPrimary_ != costSahSameRays_) {
            // No model: the live tree IS the SAH build, so the two must agree.
            char detail[128];
            std::snprintf(detail, sizeof(detail), "no model, yet C_tree %s != C_SAH %s",
                          FormatFloat(costPrimary_).c_str(), FormatFloat(costSahSameRays_).c_str());
            return CheckResult::Fail(detail);
        }
        char detail[128];
        std::snprintf(detail, sizeof(detail), "%zu rays: C_tree / C_SAH = %.4f (mean so far %.4f)", costRays_,
                      costPrimary_ / costSahSameRays_, MeanCostRatio());
        return CheckResult::Pass(detail);
    });

    reg.Add("revisit reproduces the slow-orbit poses", [this]() -> CheckResult {
        if (phase_ != 4) {
            return CheckResult::NotApplicable("not in the revisit phase");
        }
        const ScriptedPose expected = PoseForFrame(kFramesPerPhase + frameInPhase_);
        const Camera3D expectedCamera = CameraFromPose(expected);
        const Vec3 dp = ToVec3(camera_.position) - ToVec3(expectedCamera.position);
        const Vec3 dt = ToVec3(camera_.target) - ToVec3(expectedCamera.target);
        if (Length(dp) != 0.0f || Length(dt) != 0.0f) {
            char detail[192];
            std::snprintf(detail, sizeof(detail), "revisit frame %zu differs from slow-orbit frame",
                          frameInPhase_);
            return CheckResult::Fail(detail);
        }
        char detail[192];
        std::snprintf(detail, sizeof(detail), "revisit frame %zu == slow-orbit frame %zu exactly",
                      frameInPhase_, frameInPhase_);
        return CheckResult::Pass(detail);
    });
}

// ---------------------------------------------------------------------------
// Snapshot
// ---------------------------------------------------------------------------

void InferenceRebuildModel::WriteSnapshotJson(std::ostream& os) const {
    const nosp::neural::DynamicPartitionController::ControllerStats& stats = controller_->Stats();
    const nosp::neural::CacheTelemetry& telemetry = cache_.GetTelemetry();

    os << "{";
    os << "\"blocking_entry\": \"" << BlockingEntry() << "\", ";
    os << "\"model_status\": \"" << (modelLoaded_ ? "loaded" : "none") << "\", ";
    os << "\"model_dataset_sha256\": \"" << modelDatasetStamp_ << "\", ";
    os << "\"inference_ran\": " << (inferenceRan_ ? "true" : "false") << ", ";
    os << "\"stabilizer_accepted\": " << (stabilizerAccepted_ ? "true" : "false") << ", ";
    os << "\"proposed_axis\": " << proposedAxis_ << ", ";
    os << "\"proposed_offset\": " << FormatFloat(proposedOffset_) << ", ";
    os << "\"split_axis\": " << splitAxis_ << ", ";
    os << "\"split_offset\": " << FormatFloat(splitOffset_) << ", ";
    os << "\"inferences\": " << inferenceCount_ << ", ";
    os << "\"runtime_cache_hits\": " << cacheHitCount_ << ", ";
    os << "\"suppressed\": " << suppressedCount_ << ", ";
    os << "\"cost_sah_same_rays\": " << FormatFloat(costSahSameRays_) << ", ";
    os << "\"mean_cost_ratio\": " << FormatFloat(MeanCostRatio()) << ", ";
    os << "\"bound_model_available\": " << (BoundModelAvailable() ? "true" : "false") << ", ";
    os << "\"neural_tree_available\": " << (NeuralTreeAvailable() ? "true" : "false") << ", ";
    os << "\"mesh_file\": \"" << meshFile_ << "\", ";
    os << "\"mesh_triangles\": " << triangles_.size() << ", ";
    os << "\"seed\": " << seed_ << ", ";
    os << "\"level\": " << level_ << ", ";
    os << "\"step\": " << step_ << ", ";
    os << "\"applied_frames\": " << appliedFrames_ << ", ";
    os << "\"frame\": " << frame_ << ", ";
    os << "\"phase\": " << phase_ << ", ";
    os << "\"phase_name\": \"" << PhaseName() << "\", ";
    os << "\"frame_in_phase\": " << frameInPhase_ << ", ";
    os << "\"camera_position\": [" << FormatFloat(camera_.position.x) << ", "
       << FormatFloat(camera_.position.y) << ", " << FormatFloat(camera_.position.z) << "], ";
    os << "\"camera_target\": [" << FormatFloat(camera_.target.x) << ", "
       << FormatFloat(camera_.target.y) << ", " << FormatFloat(camera_.target.z) << "], ";
    os << "\"orbit_radius\": " << FormatFloat(orbitRadius_) << ", ";
    os << "\"gate_fired\": " << (gateFired_ ? "true" : "false") << ", ";
    os << "\"gate_true_frames\": " << gateTrueFrames_ << ", ";
    os << "\"static_phase_gates\": " << staticPhaseGateCount_ << ", ";
    os << "\"static_phase_refits\": " << staticPhaseRefitCount_ << ", ";
    os << "\"jitter_phase_gates\": " << jitterPhaseGateCount_ << ", ";
    os << "\"teleport_phase_gates\": " << teleportPhaseGateCount_ << ", ";
    os << "\"refit_ran\": " << (refitRan_ ? "true" : "false") << ", ";
    os << "\"refit_neural\": " << (refitNeural_ ? "true" : "false") << ", ";
    os << "\"refits_performed\": " << refitsPerformed_ << ", ";
    os << "\"controller_refit_count\": " << stats.refitCount << ", ";
    os << "\"controller_neural_refit_count\": " << stats.neuralRefitCount << ", ";
    os << "\"controller_sah_fallback_count\": " << stats.sahFallbackCount << ", ";
    os << "\"controller_clamp_count\": " << stats.clampCount << ", ";
    os << "\"controller_rejected_predictions\": " << stats.rejectedPredictionCount << ", ";
    os << "\"cache_key\": " << cacheKey_ << ", ";
    os << "\"cache_lookups\": " << telemetry.lookups << ", ";
    os << "\"cache_hits\": " << telemetry.hits << ", ";
    os << "\"cache_misses\": " << telemetry.misses << ", ";
    os << "\"cache_insertions\": " << telemetry.insertions << ", ";
    os << "\"cache_hit\": " << (cacheHit_ ? "true" : "false") << ", ";
    os << "\"tree_nodes\": " << controller_->CurrentTree().nodes.size() << ", ";
    os << "\"cost_measured\": " << (costMeasured_ ? "true" : "false") << ", ";
    os << "\"cost_primary\": " << FormatFloat(costPrimary_) << ", ";
    os << "\"cost_box_tests\": " << costBoxTests_ << ", ";
    os << "\"cost_tri_tests\": " << costTriTests_ << ", ";
    os << "\"cost_rays\": " << costRays_ << ", ";
    os << "\"cost_hits\": " << costHits_ << ", ";
    os << "\"gate_order_probe_passed\": " << (gateOrderOk_ ? "true" : "false");
    os << "}";
}

bool InferenceRebuildModel::HasTree() const noexcept {
    return controller_ != nullptr && !controller_->CurrentTree().nodes.empty();
}

} // namespace nosp::render::example
