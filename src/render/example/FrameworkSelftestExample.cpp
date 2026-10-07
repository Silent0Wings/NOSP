// FrameworkSelftestExample -- the example the framework is proved on.
//
// A toy but REAL pipeline stage: for each candidate it splits the loaded mesh's
// AABB with an axis-aligned X plane at t = (k+1)/(N+1), then counts the
// triangles on each side and the box/triangle tests a naive traversal of the two
// child boxes would pay. Every number shown on screen and written to a snapshot
// comes from the actual mesh, and every invariant is a real property of that
// computation, so `--verify` checks precisely what the user is looking at.
//
// Levels:
//   * level 0 "per-candidate": 24 steps, one candidate each.
//   * level 1 "per-pass":      4 steps, six candidates each.
// The canonical position of a step is the underlying candidate/pass, so `[`/`]`
// keeps the user on the same object.

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/SceneDraw.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <ostream>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace {

using nosp::render::example::BuildSideColoredModel;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::Box3;
using nosp::render::example::CheckResult;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::IExampleHost;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::NarrationSink;
using nosp::render::example::Plane3;
using nosp::render::example::StepInfo;
using nosp::render::example::StepPlayer;
using nosp::render::example::ToBox3;
using nosp::render::example::ToVector3;

constexpr std::uint32_t kLevelPerCandidate = 0;
constexpr std::uint32_t kLevelPerPass = 1;
constexpr std::uint32_t kLevelCount = 2;
constexpr std::size_t kCandidateSteps = 24;
constexpr std::size_t kCandidatesPerPass = 6;

/// Deterministic fixed-precision float formatting for the snapshot JSON: a
/// default `operator<<` would depend on stream state and `%g` alone depends on
/// the value's magnitude in a way that is still stable, but fixing the precision
/// makes the bytes unambiguous.
std::string FormatFloat(float value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", static_cast<double>(value));
    return buffer;
}

class SelftestModel final : public IStepModel, public IExampleHost {
public:
    // -----------------------------------------------------------------------
    // IExampleHost
    // -----------------------------------------------------------------------

    bool SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) override {
        if (mesh.Empty()) return false;
        mesh_ = std::move(mesh);
        meshFile_ = std::filesystem::path(std::string(resolvedPath)).filename().string();

        bounds_ = BoundingBox{ mesh_.triangles.front().v0, mesh_.triangles.front().v0 };
        for (const nosp::spatial::Triangle& triangle : mesh_.triangles) {
            for (const Vector3& vertex : { triangle.v0, triangle.v1, triangle.v2 }) {
                bounds_.min.x = std::min(bounds_.min.x, vertex.x);
                bounds_.min.y = std::min(bounds_.min.y, vertex.y);
                bounds_.min.z = std::min(bounds_.min.z, vertex.z);
                bounds_.max.x = std::max(bounds_.max.x, vertex.x);
                bounds_.max.y = std::max(bounds_.max.y, vertex.y);
                bounds_.max.z = std::max(bounds_.max.z, vertex.z);
            }
        }

        const std::size_t count = mesh_.triangles.size();
        centroidX_.resize(count);
        minX_.resize(count);
        maxX_.resize(count);
        for (std::size_t i = 0; i < count; ++i) {
            const nosp::spatial::Triangle& triangle = mesh_.triangles[i];
            centroidX_[i] = (triangle.v0.x + triangle.v1.x + triangle.v2.x) / 3.0f;
            minX_[i] = std::min({ triangle.v0.x, triangle.v1.x, triangle.v2.x });
            maxX_[i] = std::max({ triangle.v0.x, triangle.v1.x, triangle.v2.x });
        }
        Reset();
        return true;
    }

    void SetSeed(std::uint64_t seed) override {
        seed_ = seed;
        Reset();
    }

    // -----------------------------------------------------------------------
    // IStepModel
    // -----------------------------------------------------------------------

    [[nodiscard]] std::size_t StepCount(std::uint32_t level) const override {
        if (level == kLevelPerPass) return kCandidateSteps / kCandidatesPerPass;
        return kCandidateSteps;
    }

    [[nodiscard]] std::uint32_t LevelCount() const override { return kLevelCount; }

    [[nodiscard]] std::string_view LevelName(std::uint32_t level) const override {
        return (level == kLevelPerPass) ? std::string_view("per-pass")
                                        : std::string_view("per-candidate");
    }

    void Reset() override {
        appliedCandidates_ = 0;
        level_ = kLevelPerCandidate;
        step_ = 0;
        t_ = 0.0f;
        previousT_ = -1.0f;
        splitX_ = bounds_.min.x;
        leftTriangles_ = 0;
        rightTriangles_ = 0;
        straddlingTriangles_ = 0;
        childBoxTests_ = 0;
        cost_ = 0.0f;
    }

    void Apply(std::uint32_t level, std::size_t k) override {
        level_ = level;
        step_ = k;
        if (level == kLevelPerPass) {
            const std::size_t first = k * kCandidatesPerPass;
            for (std::size_t candidate = first; candidate < first + kCandidatesPerPass;
                 ++candidate) {
                ScoreCandidate(candidate);
            }
        } else {
            ScoreCandidate(k);
        }
    }

    [[nodiscard]] bool Rewindable() const noexcept override { return false; }

    void Narrate(NarrationSink& out) const override {
        const StepInfo info = Describe(level_, step_);
        out.Field("stage", info.stage);
        out.Field("function", info.function);
        out.FieldF("seed", "%llu", static_cast<unsigned long long>(seed_));
        out.FieldF("candidate", "%zu / %zu", CandidateCount(), kCandidateSteps);
        out.FieldF("applied candidates", "%zu", appliedCandidates_);
        out.FieldF("split plane", "x = %.6f", static_cast<double>(splitX_));
        out.FieldF("normalised t", "%.6f", static_cast<double>(t_));
        out.FieldF("left triangles", "%zu", leftTriangles_);
        out.FieldF("right triangles", "%zu", rightTriangles_);
        out.FieldF("straddling triangles", "%zu", straddlingTriangles_);
        out.FieldF("child-box triangle tests", "%zu", childBoxTests_);
        out.FieldF("cost", "%.4f", static_cast<double>(cost_));
        out.FieldF("mesh triangles", "%zu", mesh_.TriangleCount());
        out.Field("mesh file", meshFile_);
    }

    void RegisterInvariants(InvariantRegistry& reg) override {
        reg.Add("partition is complete",
                [this]() -> CheckResult {
                    const std::size_t total = mesh_.TriangleCount();
                    if (leftTriangles_ + rightTriangles_ != total) {
                        char detail[192];
                        std::snprintf(detail, sizeof(detail),
                                      "left %zu + right %zu != %zu triangles", leftTriangles_,
                                      rightTriangles_, total);
                        return CheckResult::Fail(detail);
                    }
                    char detail[192];
                    std::snprintf(detail, sizeof(detail), "left %zu + right %zu = %zu triangles",
                                  leftTriangles_, rightTriangles_, total);
                    return CheckResult::Pass(detail);
                });

        reg.Add("split stays inside the mesh bounds",
                [this]() -> CheckResult {
                    if (!(t_ > 0.0f && t_ < 1.0f)) {
                        char detail[192];
                        std::snprintf(detail, sizeof(detail), "t = %.6f is not inside (0, 1)",
                                      static_cast<double>(t_));
                        return CheckResult::Fail(detail);
                    }
                    if (splitX_ < bounds_.min.x || splitX_ > bounds_.max.x) {
                        char detail[192];
                        std::snprintf(detail, sizeof(detail), "x = %.6f outside [%.6f, %.6f]",
                                      static_cast<double>(splitX_),
                                      static_cast<double>(bounds_.min.x),
                                      static_cast<double>(bounds_.max.x));
                        return CheckResult::Fail(detail);
                    }
                    char detail[192];
                    std::snprintf(detail, sizeof(detail), "t %.6f -> x %.6f in [%.6f, %.6f]",
                                  static_cast<double>(t_), static_cast<double>(splitX_),
                                  static_cast<double>(bounds_.min.x),
                                  static_cast<double>(bounds_.max.x));
                    return CheckResult::Pass(detail);
                });

        reg.Add("cost is finite and non-negative",
                [this]() -> CheckResult {
                    if (!std::isfinite(cost_) || cost_ < 0.0f) {
                        char detail[192];
                        std::snprintf(detail, sizeof(detail), "cost = %s",
                                      FormatFloat(cost_).c_str());
                        return CheckResult::Fail(detail);
                    }
                    char detail[192];
                    std::snprintf(detail, sizeof(detail), "cost = %.4f",
                                  static_cast<double>(cost_));
                    return CheckResult::Pass(detail);
                });

        reg.Add("candidate t strictly increases",
                [this]() -> CheckResult {
                    if (appliedCandidates_ > 1 && !(t_ > previousT_)) {
                        char detail[192];
                        std::snprintf(detail, sizeof(detail), "t %.6f <= previous %.6f",
                                      static_cast<double>(t_), static_cast<double>(previousT_));
                        return CheckResult::Fail(detail);
                    }
                    char detail[192];
                    std::snprintf(detail, sizeof(detail), "t %.6f > previous %.6f",
                                  static_cast<double>(t_), static_cast<double>(previousT_));
                    return CheckResult::Pass(detail);
                });

        reg.Add("steps cover every candidate exactly once",
                [this]() -> CheckResult {
                    const std::size_t expected = ExpectedApplied();
                    if (appliedCandidates_ != expected) {
                        char detail[192];
                        std::snprintf(detail, sizeof(detail), "applied %zu, level %u step %zu "
                                                              "requires %zu",
                                      appliedCandidates_, level_, step_, expected);
                        return CheckResult::Fail(detail);
                    }
                    char detail[192];
                    std::snprintf(detail, sizeof(detail), "applied %zu of %zu candidates",
                                  appliedCandidates_, kCandidateSteps);
                    return CheckResult::Pass(detail);
                });

        // Test-only vacuity probe (plan §3.2): an invariant that never applies,
        // so `--verify-all-levels` must fail naming it and a single-level
        // `--verify` must only warn. Registered only with --vacuity-probe.
        if (vacuityProbe_) {
            reg.Add("vacuity probe (always n/a)", [this]() -> CheckResult {
                (void)this;
                return CheckResult::NotApplicable("never applicable by construction");
            });
        }
    }

    void WriteSnapshotJson(std::ostream& os) const override {
        os << "{";
        os << "\"mesh_file\": \"" << meshFile_ << "\", ";
        os << "\"mesh_triangles\": " << mesh_.TriangleCount() << ", ";
        os << "\"mesh_bounds_min\": [" << FormatFloat(bounds_.min.x) << ", "
           << FormatFloat(bounds_.min.y) << ", " << FormatFloat(bounds_.min.z) << "], ";
        os << "\"mesh_bounds_max\": [" << FormatFloat(bounds_.max.x) << ", "
           << FormatFloat(bounds_.max.y) << ", " << FormatFloat(bounds_.max.z) << "], ";
        os << "\"seed\": " << seed_ << ", ";
        os << "\"level\": " << level_ << ", ";
        os << "\"step\": " << step_ << ", ";
        os << "\"applied_candidates\": " << appliedCandidates_ << ", ";
        os << "\"split_t\": " << FormatFloat(t_) << ", ";
        os << "\"split_x\": " << FormatFloat(splitX_) << ", ";
        os << "\"left_triangles\": " << leftTriangles_ << ", ";
        os << "\"right_triangles\": " << rightTriangles_ << ", ";
        os << "\"straddling_triangles\": " << straddlingTriangles_ << ", ";
        os << "\"child_box_triangle_tests\": " << childBoxTests_ << ", ";
        os << "\"cost\": " << FormatFloat(cost_);
        os << "}";
    }

    [[nodiscard]] StepInfo Describe(std::uint32_t level, std::size_t k) const override {
        (void)k;
        if (level == kLevelPerPass) {
            return StepInfo{ "candidates", "SelftestModel::ApplyPass", level };
        }
        return StepInfo{ "candidates", "SelftestModel::ScoreCandidateX", level };
    }

    /// The underlying object of step `k`: the candidate for level 0, the pass for
    /// level 1. Both levels therefore agree on what "the same position" means.
    [[nodiscard]] std::int64_t CanonicalIndexOf(std::uint32_t level,
                                                std::size_t k) const noexcept override {
        if (level == kLevelPerPass) return static_cast<std::int64_t>(k);
        return static_cast<std::int64_t>(k / kCandidatesPerPass);
    }

    [[nodiscard]] bool SupportsStateCheckpoints() const noexcept override { return true; }

    void SaveState(std::ostream& os) const override {
        os << level_ << ' ' << step_ << ' ' << appliedCandidates_ << ' ' << t_ << ' '
           << previousT_ << ' ' << splitX_ << ' ' << leftTriangles_ << ' ' << rightTriangles_
           << ' ' << straddlingTriangles_ << ' ' << childBoxTests_ << ' ' << cost_;
    }

    void LoadState(std::istream& is) override {
        is >> level_ >> step_ >> appliedCandidates_ >> t_ >> previousT_ >> splitX_ >>
            leftTriangles_ >> rightTriangles_ >> straddlingTriangles_ >> childBoxTests_ >> cost_;
    }

    // -----------------------------------------------------------------------
    // Accessors used by the view
    // -----------------------------------------------------------------------

    [[nodiscard]] std::span<const nosp::spatial::Triangle> Triangles() const noexcept {
        return mesh_.triangles;
    }
    [[nodiscard]] const BoundingBox& Bounds() const noexcept { return bounds_; }
    [[nodiscard]] Box3 SplitBox() const noexcept { return ToBox3(bounds_); }
    [[nodiscard]] Plane3 SplitPlane() const noexcept {
        return nosp::render::example::MakeAxisPlane(0, splitX_);
    }
    [[nodiscard]] float SplitX() const noexcept { return splitX_; }
    [[nodiscard]] float SplitT() const noexcept { return t_; }
    [[nodiscard]] std::size_t AppliedCandidates() const noexcept { return appliedCandidates_; }

    /// Test-only: when set, RegisterInvariants adds one invariant that always
    /// returns `NotApplicable`, so the `--verify` vacuity rule can be exercised
    /// end to end (plan §3.2). Never set in the shipped example.
    void SetVacuityProbe(bool on) noexcept { vacuityProbe_ = on; }

private:
    [[nodiscard]] std::size_t CandidateCount() const noexcept {
        if (level_ == kLevelPerPass) {
            return std::min((step_ + 1) * kCandidatesPerPass, kCandidateSteps);
        }
        return std::min(step_ + 1, kCandidateSteps);
    }

    [[nodiscard]] std::size_t ExpectedApplied() const noexcept {
        if (level_ == kLevelPerPass) {
            return std::min((step_ + 1) * kCandidatesPerPass, kCandidateSteps);
        }
        return std::min(step_ + 1, kCandidateSteps);
    }

    void ScoreCandidate(std::size_t candidate) {
        const std::size_t total = mesh_.TriangleCount();
        if (total == 0 || candidate >= kCandidateSteps) return;

        previousT_ = (appliedCandidates_ == 0) ? -1.0f : t_;
        t_ = static_cast<float>(candidate + 1) / static_cast<float>(kCandidateSteps + 1);
        splitX_ = bounds_.min.x + t_ * (bounds_.max.x - bounds_.min.x);

        const Box3 box = ToBox3(bounds_);
        Box3 leftBox = box;
        Box3 rightBox = box;
        leftBox.max.x = splitX_;
        rightBox.min.x = splitX_;

        std::size_t left = 0;
        std::size_t right = 0;
        std::size_t straddling = 0;
        std::size_t childBoxTests = 0;

        for (std::size_t i = 0; i < total; ++i) {
            const bool onLeft = centroidX_[i] >= splitX_;
            if (onLeft) {
                ++left;
            } else {
                ++right;
            }
            if (minX_[i] < splitX_ && maxX_[i] > splitX_) {
                ++straddling;
            }
            // A real traversal probe: the triangle is tested against the child
            // box its centroid landed in, and only counted when the two overlap.
            const Box3& child = onLeft ? leftBox : rightBox;
            if (minX_[i] <= child.max.x && maxX_[i] >= child.min.x) {
                ++childBoxTests;
            }
        }

        leftTriangles_ = left;
        rightTriangles_ = right;
        straddlingTriangles_ = straddling;
        childBoxTests_ = childBoxTests;
        const float balance = static_cast<float>(left > right ? left : right);
        cost_ = balance + 0.25f * static_cast<float>(straddling) +
                0.001f * static_cast<float>(childBoxTests);
        ++appliedCandidates_;
    }

    nosp::render::MeshData mesh_{};
    std::vector<float> centroidX_{};
    std::vector<float> minX_{};
    std::vector<float> maxX_{};
    std::string meshFile_{};
    BoundingBox bounds_{};
    std::uint64_t seed_ = 0;
    std::uint32_t level_ = kLevelPerCandidate;
    std::size_t step_ = 0;
    std::size_t appliedCandidates_ = 0;
    float t_ = 0.0f;
    float previousT_ = -1.0f;
    float splitX_ = 0.0f;
    std::size_t leftTriangles_ = 0;
    std::size_t rightTriangles_ = 0;
    std::size_t straddlingTriangles_ = 0;
    std::size_t childBoxTests_ = 0;
    float cost_ = 0.0f;
    bool vacuityProbe_ = false;
};

class SelftestView final : public IStepView {
public:
    explicit SelftestView(SelftestModel& model) : model_(&model) {
        orbit_.yawRad = 0.8f;
        orbit_.pitchRad = 0.35f;
        orbit_.fovyDeg = 45.0f;
    }

    void OnResize(int width, int height) override {
        width_ = (width > 0) ? width : 1;
        height_ = (height > 0) ? height : 1;
    }

    void Draw(const IStepModel&, const StepPlayer& player, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

        if (!meshModel_.Valid()) {
            meshModel_ = BuildTriangleModel(model_->Triangles(), Color{ 150, 172, 205, 255 });
            nosp::render::example::FitOrbitToBox(orbit_, model_->SplitBox(), 1.7f);
            nosp::render::example::ApplyOrbitCamera(orbit_, camera_);
        }
        if (nosp::render::example::HandleMouseOrbit(orbit_)) {
            nosp::render::example::ApplyOrbitCamera(orbit_, camera_);
        }

        // The split moves only when a step is applied, so the side-coloured
        // model is rebuilt once per step, never per frame (no per-frame GPU
        // allocation).
        if (!sideModel_.Valid() || model_->SplitX() != lastSplitX_) {
            lastSplitX_ = model_->SplitX();
            sideModel_ = nosp::render::example::BuildSideColoredModel(
                model_->Triangles(), model_->SplitPlane(), Color{ 120, 200, 255, 255 },
                Color{ 255, 170, 110, 255 }, colorScratch_);
        }

        const float aspect = static_cast<float>(width_) / static_cast<float>(height_);
        constexpr float kNear = 0.05f;
        constexpr float kFar = 20.0f;

        BeginMode3D(camera_);
        DrawGrid(12, 0.25f);
        if (sideModel_.Valid()) {
            DrawModel(sideModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
        } else if (meshModel_.Valid()) {
            DrawModel(meshModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
        }

        nosp::render::example::DrawPlaneQuad(model_->SplitPlane(), model_->SplitBox(),
                                             Color{ 255, 226, 120, 255 }, 2.0f);

        const Box3 box = model_->SplitBox();
        Box3 leftBox = box;
        Box3 rightBox = box;
        leftBox.max.x = model_->SplitX();
        rightBox.min.x = model_->SplitX();
        const std::array<BoundingBox, 2> children{ nosp::render::example::ToBoundingBox(leftBox),
                                                   nosp::render::example::ToBoundingBox(rightBox) };
        nosp::render::example::DrawChildBoxes(
            std::span<const BoundingBox>(children.data(), children.size()),
            Color{ 90, 220, 150, 255 });

        nosp::render::example::DrawFrustumWireframe(camera_, aspect, kNear, kFar,
                                                    Color{ 120, 140, 190, 180 });
        nosp::render::example::DrawRayFan(camera_, aspect, kNear, 6,
                                          Color{ 90, 200, 220, 60 });

        // The split plane's normal direction, drawn from the split point.
        DrawLine3D(Vector3{ model_->SplitX(), box.min.y, box.min.z },
                   Vector3{ model_->SplitX(), box.max.y, box.max.z }, Color{ 255, 226, 120, 200 });
        (void)player;
        EndMode3D();
    }

    void OnShutdown() override {
        sideModel_.Reset();
        meshModel_.Reset();
    }

private:
    SelftestModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    nosp::render::ModelHandle sideModel_{};
    std::vector<Color> colorScratch_{};
    nosp::render::example::OrbitCameraState orbit_{};
    Camera3D camera_{};
    float lastSplitX_ = 0.0f;
    int width_ = 1280;
    int height_ = 720;
};

} // namespace

int main(int argc, char** argv) {
    SelftestModel model;
    SelftestView view(model);

    // Test-only probe: --vacuity-probe registers an always-n/a invariant so the
    // vacuity rule can be exercised end to end. It is stripped before the shell
    // parses argv (the shell rejects unknown flags).
    std::vector<char*> forwarded;
    forwarded.reserve(static_cast<std::size_t>(argc));
    forwarded.push_back(argv[0]);
    for (int i = 1; i < argc; ++i) {
        if (std::string_view(argv[i]) == "--vacuity-probe") {
            model.SetVacuityProbe(true);
        } else {
            forwarded.push_back(argv[i]);
        }
    }

    ExampleShellConfig config{};
    config.title = "NOSP Example Framework Self-Test";
    config.exampleId = "selftest";

    return ExampleShell::Run(static_cast<int>(forwarded.size()), forwarded.data(), model, view,
                             config, &model);
}
