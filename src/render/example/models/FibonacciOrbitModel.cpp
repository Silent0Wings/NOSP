// FibonacciOrbitModel -- see include/nosp/render/example/models/FibonacciOrbitModel.hpp.
//
// REAL CODE PATH. Every pose set in this model is the return value of
// `nosp::camera::OrbitRig::Generate`, and every spacing number is
// `OrbitRig::ComputeSamplingStats` over that set:
//   * level 0 shows `Generate(..., relaxSteps = 0)` -- the raw golden-angle
//     spiral the sampler starts from;
//   * level 1 shows `Generate(..., relaxSteps = k)` -- the real pose set after k
//     of the annealed repulsion iterations, so watching the delay is watching the
//     sampler iterate;
//   * level 2 tours `Generate(..., relaxSteps = 50)`, the final relaxed set.
// The annealed repulsion kernel is NOT re-implemented here; the per-iteration
// movement the view draws is the observable displacement between two consecutive
// real outputs of the production generator.

#include "nosp/render/example/models/FibonacciOrbitModel.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <ostream>
#include <utility>

namespace nosp::render::example {

namespace {

using nosp::camera::OrbitParams;
using nosp::camera::OrbitPose;
using nosp::camera::OrbitRig;

void WriteFloat(std::ostream& os, double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    os << buffer;
}

bool SameVector(const Vector3& a, const Vector3& b) {
    return a.x == b.x && a.y == b.y && a.z == b.z;
}

/// Bit-exact comparison of two generated pose sequences (the determinism claim).
bool SamePoses(std::span<const OrbitPose> a, std::span<const OrbitPose> b) {
    if (a.size() != b.size()) return false;
    for (std::size_t i = 0; i < a.size(); ++i) {
        if (a[i].index != b[i].index) return false;
        if (!SameVector(a[i].position, b[i].position)) return false;
        if (!SameVector(a[i].target, b[i].target)) return false;
        if (!SameVector(a[i].up, b[i].up)) return false;
        if (a[i].azimuthDeg != b[i].azimuthDeg) return false;
        if (a[i].elevationDeg != b[i].elevationDeg) return false;
        if (a[i].radius != b[i].radius) return false;
        if (!SameVector(a[i].camera.position, b[i].camera.position)) return false;
        if (!SameVector(a[i].camera.target, b[i].camera.target)) return false;
        if (a[i].camera.fovy != b[i].camera.fovy) return false;
    }
    return true;
}

/// The effective sampler parameters this example pins.
OrbitParams MakeParams(std::uint64_t relaxSeed, int relaxSteps) {
    OrbitParams params{};
    params.count = FibonacciOrbitModel::kPoseCount;
    params.radius = 0.0f; // auto-fit from the real bunny bounds
    params.fovyDeg = FibonacciOrbitModel::kFovyDeg;
    params.fitMargin = FibonacciOrbitModel::kFitMargin;
    params.elevMinDeg = FibonacciOrbitModel::kElevMinDeg;
    params.elevMaxDeg = FibonacciOrbitModel::kElevMaxDeg;
    params.azimuthOffsetDeg = 0.0f;
    params.yUp = true;
    params.projection = CAMERA_PERSPECTIVE;
    params.relaxSteps = relaxSteps;
    params.relaxSeed = relaxSeed;
    return params;
}

} // namespace

// ---------------------------------------------------------------------------
// IExampleHost
// ---------------------------------------------------------------------------

bool FibonacciOrbitModel::SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) {
    if (mesh.Empty()) return false;
    mesh_ = std::move(mesh);
    meshPath_ = std::string(resolvedPath);
    prepared_ = false;
    ready_ = false;
    Reset();
    return true;
}

void FibonacciOrbitModel::SetSeed(std::uint64_t seed) {
    seed_ = seed;
    const OrbitParams defaults{};
    relaxSeed_ = (seed == 0) ? defaults.relaxSeed : seed;
    prepared_ = false;
    ready_ = false;
    Reset();
}

// ---------------------------------------------------------------------------
// Real orbit sampling
// ---------------------------------------------------------------------------

void FibonacciOrbitModel::EnsurePrepared() {
    if (prepared_) return;
    prepared_ = true;
    ready_ = false;

    if (mesh_.Empty()) return; // no geometry -> no orbit; the invariants go red

    // --- the raw golden-angle spiral (relaxSteps = 0) ----------------------
    rawPoses_ = OrbitRig::Generate(mesh_.bounds, MakeParams(relaxSeed_, 0));
    if (rawPoses_.empty()) return;

    // --- the final relaxed set (relaxSteps = 50) ---------------------------
    relaxedPoses_ = OrbitRig::Generate(mesh_.bounds, MakeParams(relaxSeed_, kRelaxSteps));
    if (relaxedPoses_.empty()) return;

    // --- one real Generate per relaxation iteration ------------------------
    iterationPoses_.clear();
    iterationPoses_.reserve(static_cast<std::size_t>(kRelaxSteps) + 1);
    iterationMinSpacing_.clear();
    iterationMeanSpacing_.clear();
    iterationMaxDisplacement_.clear();
    iterationMinSpacing_.reserve(static_cast<std::size_t>(kRelaxSteps) + 1);
    iterationMeanSpacing_.reserve(static_cast<std::size_t>(kRelaxSteps) + 1);
    iterationMaxDisplacement_.reserve(static_cast<std::size_t>(kRelaxSteps) + 1);

    for (int k = 0; k <= kRelaxSteps; ++k) {
        std::vector<OrbitPose> poses = OrbitRig::Generate(mesh_.bounds, MakeParams(relaxSeed_, k));
        if (poses.empty()) return;
        iterationPoses_.push_back(std::move(poses));

        const nosp::camera::SamplingStats stats =
            OrbitRig::ComputeSamplingStats(iterationPoses_.back());
        iterationMinSpacing_.push_back(stats.minAngularSpacingDeg);
        iterationMeanSpacing_.push_back(stats.meanNearestNeighbourDeg);

        double maxDisplacement = 0.0;
        if (k > 0) {
            const std::vector<OrbitPose>& previous = iterationPoses_[static_cast<std::size_t>(k - 1)];
            const std::vector<OrbitPose>& current = iterationPoses_.back();
            const std::size_t count = std::min(previous.size(), current.size());
            for (std::size_t i = 0; i < count; ++i) {
                const double dx = static_cast<double>(current[i].position.x - previous[i].position.x);
                const double dy = static_cast<double>(current[i].position.y - previous[i].position.y);
                const double dz = static_cast<double>(current[i].position.z - previous[i].position.z);
                maxDisplacement = std::max(maxDisplacement, std::sqrt(dx * dx + dy * dy + dz * dz));
            }
        }
        iterationMaxDisplacement_.push_back(maxDisplacement);
    }

    center_ = relaxedPoses_.front().target;
    radius_ = relaxedPoses_.front().radius;
    rawStats_ = OrbitRig::ComputeSamplingStats(rawPoses_);
    relaxedStats_ = OrbitRig::ComputeSamplingStats(relaxedPoses_);

    // --- determinism: an independent second generation ---------------------
    const std::vector<OrbitPose> rawAgain = OrbitRig::Generate(mesh_.bounds, MakeParams(relaxSeed_, 0));
    const std::vector<OrbitPose> relaxedAgain =
        OrbitRig::Generate(mesh_.bounds, MakeParams(relaxSeed_, kRelaxSteps));
    deterministic_ = SamePoses(rawAgain, rawPoses_) && SamePoses(relaxedAgain, relaxedPoses_);

    ready_ = !relaxedPoses_.empty();
}

// ---------------------------------------------------------------------------
// IStepModel
// ---------------------------------------------------------------------------

std::size_t FibonacciOrbitModel::StepCount(std::uint32_t level) const {
    if (level == kLevelPerRelaxIteration) return static_cast<std::size_t>(kRelaxSteps) + 1;
    return static_cast<std::size_t>(kPoseCount);
}

std::string_view FibonacciOrbitModel::LevelName(std::uint32_t level) const {
    switch (level) {
        case kLevelPerRelaxIteration: return "per-relax-iteration";
        case kLevelPerPoseTour: return "per-pose-tour";
        default: return "per-pose";
    }
}

void FibonacciOrbitModel::Reset() {
    level_ = kLevelPerPose;
    step_ = 0;
    revealed_ = 0;
    iteration_ = static_cast<std::uint32_t>(kRelaxSteps);
    tourIndex_ = 0;
}

void FibonacciOrbitModel::Apply(std::uint32_t level, std::size_t k) {
    level_ = level;
    step_ = k;
    EnsurePrepared();

    const std::size_t poses = rawPoses_.empty() ? static_cast<std::size_t>(kPoseCount)
                                                : rawPoses_.size();
    switch (level) {
        case kLevelPerRelaxIteration:
            iteration_ = static_cast<std::uint32_t>(
                std::min(k, static_cast<std::size_t>(kRelaxSteps)));
            revealed_ = poses;
            tourIndex_ = 0;
            break;
        case kLevelPerPoseTour:
            tourIndex_ = std::min(k, poses == 0 ? std::size_t{ 0 } : poses - 1);
            revealed_ = poses;
            iteration_ = static_cast<std::uint32_t>(kRelaxSteps);
            break;
        default:
            revealed_ = std::min(k + 1, poses);
            iteration_ = static_cast<std::uint32_t>(kRelaxSteps);
            tourIndex_ = 0;
            break;
    }
}

std::int64_t FibonacciOrbitModel::CanonicalIndexOf(std::uint32_t level,
                                                   std::size_t k) const noexcept {
    if (level == kLevelPerRelaxIteration) {
        return static_cast<std::int64_t>(std::min(k, static_cast<std::size_t>(kRelaxSteps)));
    }
    return static_cast<std::int64_t>(k);
}

StepInfo FibonacciOrbitModel::Describe(std::uint32_t level, std::size_t k) const {
    (void)k;
    switch (level) {
        case kLevelPerRelaxIteration:
            return StepInfo{ "orbit",
                             "OrbitRig::Generate(relaxSteps=k) + OrbitRig::ComputeSamplingStats",
                             level };
        case kLevelPerPoseTour:
            return StepInfo{ "orbit", "OrbitPose::camera (tour in pose order)", level };
        default:
            return StepInfo{ "orbit", "OrbitRig::Generate(relaxSteps=0) golden-angle spiral",
                             level };
    }
}

std::span<const OrbitPose> FibonacciOrbitModel::ActivePoses() const noexcept {
    switch (level_) {
        case kLevelPerRelaxIteration:
            if (iteration_ < iterationPoses_.size()) return iterationPoses_[iteration_];
            return {};
        case kLevelPerPoseTour:
            return relaxedPoses_;
        default:
            if (revealed_ == 0 || rawPoses_.empty()) return {};
            return std::span<const OrbitPose>(rawPoses_.data(),
                                              std::min(revealed_, rawPoses_.size()));
    }
}

std::span<const OrbitPose> FibonacciOrbitModel::PreviousIterationPoses() const noexcept {
    if (level_ != kLevelPerRelaxIteration || iteration_ == 0) return {};
    const std::size_t index = static_cast<std::size_t>(iteration_) - 1;
    if (index < iterationPoses_.size()) return iterationPoses_[index];
    return {};
}

std::span<const OrbitPose> FibonacciOrbitModel::IterationPoses(std::size_t k) const noexcept {
    if (k < iterationPoses_.size()) return iterationPoses_[k];
    return {};
}

double FibonacciOrbitModel::CurrentMaxDriftFromRaw() const noexcept {
    if (level_ != kLevelPerRelaxIteration || iterationPoses_.empty()) return 0.0;
    const std::span<const OrbitPose> raw = IterationPoses(0);
    const std::span<const OrbitPose> now = IterationPoses(iteration_);
    const std::size_t count = std::min(raw.size(), now.size());
    double worst = 0.0;
    for (std::size_t i = 0; i < count; ++i) {
        const double dx = static_cast<double>(now[i].position.x - raw[i].position.x);
        const double dy = static_cast<double>(now[i].position.y - raw[i].position.y);
        const double dz = static_cast<double>(now[i].position.z - raw[i].position.z);
        worst = std::max(worst, std::sqrt(dx * dx + dy * dy + dz * dz));
    }
    return worst;
}

const Camera3D& FibonacciOrbitModel::TourCamera() const noexcept {
    static const Camera3D kFallback{};
    if (relaxedPoses_.empty()) return kFallback;
    const std::size_t index = std::min(tourIndex_, relaxedPoses_.size() - 1);
    return relaxedPoses_[index].camera;
}

double FibonacciOrbitModel::CurrentMinSpacingDeg() const noexcept {
    if (iteration_ < iterationMinSpacing_.size()) return iterationMinSpacing_[iteration_];
    return 0.0;
}

double FibonacciOrbitModel::CurrentMeanSpacingDeg() const noexcept {
    if (iteration_ < iterationMeanSpacing_.size()) return iterationMeanSpacing_[iteration_];
    return 0.0;
}

double FibonacciOrbitModel::CurrentMaxDisplacement() const noexcept {
    if (iteration_ < iterationMaxDisplacement_.size()) return iterationMaxDisplacement_[iteration_];
    return 0.0;
}

void FibonacciOrbitModel::Narrate(NarrationSink& out) const {
    const std::span<const OrbitPose> active = ActivePoses();

    out.Field("stage", "orbit");
    out.Field("level", LevelName(level_));
    out.FieldF("seed (relax)", "%llu", static_cast<unsigned long long>(relaxSeed_));
    out.FieldF("poses", "%zu", relaxedPoses_.size() == 0 ? std::size_t{ kPoseCount }
                                                         : relaxedPoses_.size());
    out.FieldF("relax steps", "%d", kRelaxSteps);
    out.FieldF("radius R", "%.6f", static_cast<double>(radius_));
    out.FieldF("sphere center", "%.6f %.6f %.6f", static_cast<double>(center_.x),
               static_cast<double>(center_.y), static_cast<double>(center_.z));
    out.FieldF("elevation band", "[%.0f, %.0f] deg", static_cast<double>(kElevMinDeg),
               static_cast<double>(kElevMaxDeg));

    if (level_ == kLevelPerPose) {
        out.FieldF("raw pose", "%zu / %zu", revealed_, static_cast<std::size_t>(kPoseCount));
        if (!active.empty()) {
            const OrbitPose& pose = active.back();
            out.FieldF("pose az/el", "%7.2f / %7.2f deg", static_cast<double>(pose.azimuthDeg),
                       static_cast<double>(pose.elevationDeg));
            out.FieldF("pose radius", "%.6f", static_cast<double>(pose.radius));
            out.FieldF("pose position", "%.6f %.6f %.6f", static_cast<double>(pose.position.x),
                       static_cast<double>(pose.position.y),
                       static_cast<double>(pose.position.z));
        }
    } else if (level_ == kLevelPerRelaxIteration) {
        out.FieldF("relax iteration", "%u / %d", iteration_, kRelaxSteps);
        out.FieldF("iteration max displacement", "%.6f",
                   CurrentMaxDisplacement());
        out.FieldF("max displacement / R", "%.6f",
                   (radius_ > 0.0f) ? CurrentMaxDisplacement() / static_cast<double>(radius_)
                                    : 0.0);
        out.FieldF("yellow lines", "each pose's path, iteration 0 -> %u", iteration_);
        out.FieldF("max drift from raw / R", "%.6f",
                   (radius_ > 0.0f) ? CurrentMaxDriftFromRaw() / static_cast<double>(radius_)
                                    : 0.0);
    } else {
        // 1-based like the status line's "step k / N" ("raw pose" too), so the
        // last tour pose reads 64 / 64, not 63 / 63.
        out.FieldF("tour pose", "%zu / %zu",
                   relaxedPoses_.empty() ? std::size_t{ 0 } : tourIndex_ + 1,
                   relaxedPoses_.size());
        const Camera3D& camera = TourCamera();
        out.FieldF("tour camera", "%.6f %.6f %.6f", static_cast<double>(camera.position.x),
                   static_cast<double>(camera.position.y), static_cast<double>(camera.position.z));
        if (!relaxedPoses_.empty()) {
            const OrbitPose& pose = relaxedPoses_[std::min(tourIndex_, relaxedPoses_.size() - 1)];
            out.FieldF("tour az/el", "%7.2f / %7.2f deg", static_cast<double>(pose.azimuthDeg),
                       static_cast<double>(pose.elevationDeg));
        }
    }

    out.FieldF("raw min spacing", "%.6f deg", rawStats_.minAngularSpacingDeg);
    out.FieldF("relaxed min spacing", "%.6f deg", relaxedStats_.minAngularSpacingDeg);
    out.FieldF("shown min spacing", "%.6f deg", CurrentMinSpacingDeg());
    out.FieldF("shown mean spacing", "%.6f deg", CurrentMeanSpacingDeg());
    out.Field("deterministic replay", deterministic_ ? "yes (same seed -> bit-identical)"
                                                    : "NO");
    out.Field("multi-distance shells", MultiDistanceShellsAvailable()
                                           ? "available"
                                           : "not built yet: one sphere only "
                                             "(task multi-distance-orbit-sampling)");
}

void FibonacciOrbitModel::WriteSnapshotJson(std::ostream& os) const {
    os << "{";
    os << "\"level\": " << level_ << ", ";
    os << "\"step\": " << step_ << ", ";
    os << "\"pose_count\": " << relaxedPoses_.size() << ", ";
    os << "\"relax_steps\": " << kRelaxSteps << ", ";
    os << "\"relax_seed\": " << relaxSeed_ << ", ";
    os << "\"revealed\": " << revealed_ << ", ";
    os << "\"iteration\": " << iteration_ << ", ";
    os << "\"tour_index\": " << tourIndex_ << ", ";
    os << "\"radius\": ";
    WriteFloat(os, static_cast<double>(radius_));
    os << ", \"center\": [";
    WriteFloat(os, static_cast<double>(center_.x)); os << ", ";
    WriteFloat(os, static_cast<double>(center_.y)); os << ", ";
    WriteFloat(os, static_cast<double>(center_.z)); os << "], ";
    os << "\"elev_min_deg\": ";
    WriteFloat(os, static_cast<double>(kElevMinDeg));
    os << ", \"elev_max_deg\": ";
    WriteFloat(os, static_cast<double>(kElevMaxDeg));
    os << ", \"raw_min_spacing_deg\": ";
    WriteFloat(os, rawStats_.minAngularSpacingDeg);
    os << ", \"raw_mean_spacing_deg\": ";
    WriteFloat(os, rawStats_.meanNearestNeighbourDeg);
    os << ", \"relaxed_min_spacing_deg\": ";
    WriteFloat(os, relaxedStats_.minAngularSpacingDeg);
    os << ", \"relaxed_mean_spacing_deg\": ";
    WriteFloat(os, relaxedStats_.meanNearestNeighbourDeg);
    os << ", \"shown_min_spacing_deg\": ";
    WriteFloat(os, CurrentMinSpacingDeg());
    os << ", \"shown_mean_spacing_deg\": ";
    WriteFloat(os, CurrentMeanSpacingDeg());
    os << ", \"max_displacement\": ";
    WriteFloat(os, CurrentMaxDisplacement());
    os << ", \"deterministic_replay\": " << (deterministic_ ? "true" : "false");
    os << ", \"multi_distance_shells\": false";
    os << "}";
}

// ---------------------------------------------------------------------------
// Invariants
// ---------------------------------------------------------------------------

void FibonacciOrbitModel::RegisterInvariants(InvariantRegistry& reg) {
    // 1. Every relaxed pose lies on the orbit sphere: | ||p - c|| - R | < 1e-5 R.
    reg.Add("every relaxed pose lies on the sphere", [this]() -> CheckResult {
        char detail[192];
        if (relaxedPoses_.empty() || !(radius_ > 0.0f)) {
            std::snprintf(detail, sizeof(detail), "no relaxed pose set (mesh missing or invalid)");
            return CheckResult::Fail(detail);
        }
        const double tolerance = 1e-5 * static_cast<double>(radius_);
        double worst = 0.0;
        for (const OrbitPose& pose : relaxedPoses_) {
            const double dx = static_cast<double>(pose.position.x - center_.x);
            const double dy = static_cast<double>(pose.position.y - center_.y);
            const double dz = static_cast<double>(pose.position.z - center_.z);
            const double error =
                std::abs(std::sqrt(dx * dx + dy * dy + dz * dz) - static_cast<double>(radius_));
            worst = std::max(worst, error);
        }
        if (worst >= tolerance) {
            std::snprintf(detail, sizeof(detail), "worst |dist - R| = %.3e >= 1e-5*R = %.3e", worst,
                          tolerance);
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail), "worst |dist - R| = %.3e < %.3e (R = %.6f)", worst,
                      tolerance, static_cast<double>(radius_));
        return CheckResult::Pass(detail);
    });

    // 2. Every pose the current step shows lies on the sphere too (the prefix the
    //    user is looking at is a real subset of the generated sets).
    reg.Add("every shown pose lies on the sphere", [this]() -> CheckResult {
        const std::span<const OrbitPose> active = ActivePoses();
        char detail[192];
        if (active.empty()) {
            std::snprintf(detail, sizeof(detail), "no pose shown yet (before step 0)");
            return CheckResult::NotApplicable(detail);
        }
        const double tolerance = 1e-5 * static_cast<double>(radius_);
        double worst = 0.0;
        for (const OrbitPose& pose : active) {
            const double dx = static_cast<double>(pose.position.x - center_.x);
            const double dy = static_cast<double>(pose.position.y - center_.y);
            const double dz = static_cast<double>(pose.position.z - center_.z);
            worst = std::max(
                worst,
                std::abs(std::sqrt(dx * dx + dy * dy + dz * dz) - static_cast<double>(radius_)));
        }
        if (worst >= tolerance) {
            std::snprintf(detail, sizeof(detail), "shown set: worst |dist - R| = %.3e >= %.3e",
                          worst, tolerance);
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail), "shown %zu poses, worst |dist - R| = %.3e",
                      active.size(), worst);
        return CheckResult::Pass(detail);
    });

    // 3. Every pose stays inside the declared elevation band.
    reg.Add("every pose is inside the elevation band", [this]() -> CheckResult {
        char detail[192];
        if (rawPoses_.empty() || relaxedPoses_.empty()) {
            std::snprintf(detail, sizeof(detail), "no pose set");
            return CheckResult::Fail(detail);
        }
        constexpr float kTolerance = 1e-4f;
        float lowest = 180.0f;
        float highest = -180.0f;
        const auto scan = [&](std::span<const OrbitPose> poses) {
            for (const OrbitPose& pose : poses) {
                lowest = std::min(lowest, pose.elevationDeg);
                highest = std::max(highest, pose.elevationDeg);
            }
        };
        scan(rawPoses_);
        scan(relaxedPoses_);
        for (const std::vector<OrbitPose>& iteration : iterationPoses_) {
            scan(iteration);
        }
        if (lowest < kElevMinDeg - kTolerance || highest > kElevMaxDeg + kTolerance) {
            std::snprintf(detail, sizeof(detail),
                          "elevation [%.4f, %.4f] outside declared [%.0f, %.0f]",
                          static_cast<double>(lowest), static_cast<double>(highest),
                          static_cast<double>(kElevMinDeg), static_cast<double>(kElevMaxDeg));
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail), "elevation [%.4f, %.4f] within [%.0f, %.0f]",
                      static_cast<double>(lowest), static_cast<double>(highest),
                      static_cast<double>(kElevMinDeg), static_cast<double>(kElevMaxDeg));
        return CheckResult::Pass(detail);
    });

    // 4. Relaxation never lowers the minimum nearest-neighbour spacing below the
    //    raw golden-angle spiral's.
    reg.Add("min spacing after relax >= raw", [this]() -> CheckResult {
        char detail[192];
        if (rawPoses_.empty() || relaxedPoses_.empty()) {
            std::snprintf(detail, sizeof(detail), "no pose set");
            return CheckResult::Fail(detail);
        }
        constexpr double kTolerance = 1e-9;
        if (relaxedStats_.minAngularSpacingDeg + kTolerance < rawStats_.minAngularSpacingDeg) {
            std::snprintf(detail, sizeof(detail), "relaxed %.6f deg < raw %.6f deg",
                          relaxedStats_.minAngularSpacingDeg, rawStats_.minAngularSpacingDeg);
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail), "relaxed %.6f deg >= raw %.6f deg",
                      relaxedStats_.minAngularSpacingDeg, rawStats_.minAngularSpacingDeg);
        return CheckResult::Pass(detail);
    });

    // 5. Replaying the same seed reproduces the same poses.
    reg.Add("same seed reproduces the same poses", [this]() -> CheckResult {
        char detail[192];
        if (!ready_) {
            std::snprintf(detail, sizeof(detail), "not prepared (mesh missing?)");
            return CheckResult::Fail(detail);
        }
        if (!deterministic_) {
            std::snprintf(detail, sizeof(detail),
                          "a second Generate with relaxSeed %llu differed",
                          static_cast<unsigned long long>(relaxSeed_));
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail), "re-Generate with relaxSeed %llu is bit-identical",
                      static_cast<unsigned long long>(relaxSeed_));
        return CheckResult::Pass(detail);
    });

    // 6. The tour visits the final poses in order: the camera shown at step k is
    //    the final pose k. Only meaningful on the tour level, and the detail says
    //    so at the other levels rather than pretending to check something else.
    reg.Add("tour visits the final poses in order", [this]() -> CheckResult {
        char detail[192];
        if (level_ != kLevelPerPoseTour) {
            // Says WHERE it is checked (the old "n/a at level 'per-pose'" read
            // like a failure). Levels are 1-based on screen.
            const std::string_view tour = LevelName(kLevelPerPoseTour);
            std::snprintf(detail, sizeof(detail), "checked on level %u/%u '%.*s' only",
                          kLevelPerPoseTour + 1u, kLevelCount,
                          static_cast<int>(tour.size()), tour.data());
            return CheckResult::NotApplicable(detail);
        }
        if (relaxedPoses_.empty()) {
            std::snprintf(detail, sizeof(detail), "no relaxed pose set");
            return CheckResult::Fail(detail);
        }
        const std::size_t expected = std::min(step_, relaxedPoses_.size() - 1);
        if (tourIndex_ != expected) {
            std::snprintf(detail, sizeof(detail), "tour index %zu != step %zu", tourIndex_,
                          expected);
            return CheckResult::Fail(detail);
        }
        if (!SameVector(TourCamera().position, relaxedPoses_[expected].position)) {
            std::snprintf(detail, sizeof(detail), "tour camera at step %zu is not final pose %zu",
                          expected + 1, expected + 1);
            return CheckResult::Fail(detail);
        }
        // 1-based, like the status line's "step k / N" and the narration.
        std::snprintf(detail, sizeof(detail), "step %zu -> final pose %zu (%.3f, %.3f, %.3f)",
                      expected + 1, expected + 1,
                      static_cast<double>(relaxedPoses_[expected].position.x),
                      static_cast<double>(relaxedPoses_[expected].position.y),
                      static_cast<double>(relaxedPoses_[expected].position.z));
        return CheckResult::Pass(detail);
    });
}

} // namespace nosp::render::example
