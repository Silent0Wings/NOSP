// test_example_noalloc.cpp -- zero heap allocation in the framework's frame path.
//
// plan_example_step_player_framework.md section 2.3: "Zero per-frame allocation
// in the view loop after warm-up". This suite reproduces exactly the work
// ExampleShell does per frame -- advance the player, regenerate the narration,
// evaluate the invariants, lay out the pipeline strip and clip the split-plane
// quad -- with 300 frames of a toy model, under NOSP_EXPECT_NO_ALLOC.
//
// It is headless on purpose: Raylib's own text rasteriser (`DrawTextEx`) allocates
// internally via `LoadCodepoints`, which is a Raylib property, not this
// framework's. The gate here covers every line of framework code that runs per
// frame: fixed-capacity narration storage, fixed-capacity invariant results,
// fixed-capacity pipeline layout and the pure scene math, all over caller-owned
// buffers.

#include "nosp/render/example/InvariantPanel.hpp"
#include "nosp/render/example/NarrationPanel.hpp"
#include "nosp/render/example/PipelineStrip.hpp"
#include "nosp/render/example/SceneDrawMath.hpp"
#include "nosp/render/example/StepModel.hpp"
#include "nosp/render/example/StepPlayer.hpp"

// The shared harness lives at tests/NoAllocTestHarness.hpp; the include is
// relative exactly as the other allocation-gated suites do it, so the target
// needs no extra include directory.
#include "../NoAllocTestHarness.hpp"

#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <iosfwd>
#include <ostream>
#include <span>
#include <string_view>

using nosp::render::example::Box3;
using nosp::render::example::CheckResult;
using nosp::render::example::ClipPlaneQuadToAabb;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::kMaxPlaneQuadVertices;
using nosp::render::example::MakeAxisPlane;
using nosp::render::example::NarrationSink;
using nosp::render::example::PipelineStageCell;
using nosp::render::example::PipelineStages;
using nosp::render::example::PipelineStrip;
using nosp::render::example::StepInfo;
using nosp::render::example::StepPlayer;
using nosp::render::example::Vec3;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

constexpr std::size_t kSteps = 4096;

/// A toy model with no allocation anywhere on the step path: a pure function of
/// `k`, fixed narration, and two invariants whose details fit in the small-string
/// buffer.
class NoAllocModel final : public IStepModel {
public:
    [[nodiscard]] std::size_t StepCount(std::uint32_t) const override { return kSteps; }
    [[nodiscard]] std::uint32_t LevelCount() const override { return 1; }
    [[nodiscard]] std::string_view LevelName(std::uint32_t) const override {
        return "per-candidate";
    }

    void Reset() override {
        step_ = 0;
        value_ = 0.0f;
    }

    void Apply(std::uint32_t, std::size_t k) override {
        step_ = k;
        value_ = 0.5f * static_cast<float>(k) + 1.0f;
    }

    [[nodiscard]] bool Rewindable() const noexcept override { return true; }

    void Narrate(NarrationSink& out) const override {
        out.Field("stage", "candidates");
        out.FieldF("candidate", "%zu", step_ + 1);
        out.FieldF("value", "%.3f", static_cast<double>(value_));
        out.FieldF("scaled", "%.6f", static_cast<double>(value_) * 1.5);
    }

    void RegisterInvariants(InvariantRegistry& reg) override {
        reg.Add("value is finite", [this]() -> CheckResult {
            if (!std::isfinite(value_)) return CheckResult::Fail("value is not finite");
            return CheckResult::Pass("ok");
        });
        reg.Add("candidate in range", [this]() -> CheckResult {
            if (step_ >= kSteps) return CheckResult::Fail("step out of range");
            return CheckResult::Pass("ok");
        });
        // A n/a result present on every step: the fixed `InvariantResult`
        // storage must carry it without allocating (plan §3.5). The reason is
        // short enough for the small-string optimisation so the check stays
        // allocation-free on the per-frame path.
        reg.Add("n/a probe (not applicable here)", [this]() -> CheckResult {
            (void)this;
            return CheckResult::NotApplicable("no data");
        });
    }

    void WriteSnapshotJson(std::ostream& os) const override {
        os << "{\"step\": " << step_ << "}";
    }

    [[nodiscard]] StepInfo Describe(std::uint32_t level, std::size_t) const override {
        return StepInfo{ "candidates", "NoAllocModel::Apply", level };
    }

private:
    std::size_t step_ = 0;
    float value_ = 0.0f;
};

/// The view half of one frame: exactly the framework calls a real view makes,
/// over buffers owned by the view and reserved once.
class NoAllocView final : public IStepView {
public:
    void Draw(const IStepModel&, const StepPlayer& player, const NarrationSink& narration,
              const InvariantRegistry& invariants) override {
        ++frame_;

        // 1. Pipeline strip layout (pure, caller-owned cells).
        const std::size_t cells = PipelineStrip::BuildLayout(
            PipelineStages(), "candidates", Rectangle{ 0.0f, 0.0f, 1280.0f, 26.0f },
            std::span<PipelineStageCell>(cells_.data(), cells_.size()));
        checksum_ += static_cast<float>(cells);

        // 2. Split-plane quad clipped to the mesh box (pure).
        const Box3 box{ Vec3{ -1.0f, -1.0f, -1.0f }, Vec3{ 1.0f, 1.0f, 1.0f } };
        const float split = -0.9f + 1.8f * static_cast<float>(player.Progress());
        quadCount_ = ClipPlaneQuadToAabb(MakeAxisPlane(0, split), box,
                                         std::span<Vec3>(quad_.data(), quad_.size()));
        checksum_ += static_cast<float>(quadCount_);

        // 3. Walk the narration and the invariant results the way the panels do.
        for (std::size_t i = 0; i < narration.LineCount(); ++i) {
            checksum_ += static_cast<float>(narration.Line(i).size());
        }
        for (std::size_t i = 0; i < invariants.ResultCount(); ++i) {
            const nosp::render::example::InvariantResult& result = invariants.Result(i);
            if (result.status == nosp::render::example::CheckStatus::Fail) ++redRows_;
            checksum_ += static_cast<float>(result.name.size() + result.detail.size());
        }
    }

    [[nodiscard]] std::size_t Frames() const noexcept { return frame_; }
    [[nodiscard]] std::size_t RedRows() const noexcept { return redRows_; }
    [[nodiscard]] std::size_t QuadCount() const noexcept { return quadCount_; }
    [[nodiscard]] float Checksum() const noexcept { return checksum_; }

private:
    std::array<PipelineStageCell, PipelineStrip::kMaxStages> cells_{};
    std::array<Vec3, kMaxPlaneQuadVertices> quad_{};
    std::size_t frame_ = 0;
    std::size_t redRows_ = 0;
    std::size_t quadCount_ = 0;
    float checksum_ = 0.0f;
};

} // namespace

int main() {
    nosp::test::WarmUpAllocator();

    NoAllocModel model;
    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);

    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.SetDelayMs(32.0);
    player.SetPaused(false);
    player.Restart();

    NarrationSink narration;
    player.Narrate(narration);

    NoAllocView view;

    const auto frame = [&]() {
        player.Tick(16.0);
        player.Narrate(narration);
        view.Draw(model, player, narration, invariants);
    };

    // Warm-up: every lazy initialisation (invariant slots, narration slots, the
    // player's accumulators) has happened by the time the gate starts.
    constexpr int kWarmUpFrames = 64;
    for (int i = 0; i < kWarmUpFrames; ++i) frame();

    const std::size_t stepBefore = player.StepIndex();
    const float checksumBefore = view.Checksum();

    nosp::test::ResetAllocCounters();

    // 300 view frames of the toy model, after warm-up.
    NOSP_EXPECT_NO_ALLOC({
        for (int i = 0; i < 300; ++i) frame();
    });

    const int allocFailures = nosp::test::GetFailureCount();
    CHECK(allocFailures == 0);
    CHECK(view.Frames() == static_cast<std::size_t>(kWarmUpFrames + 300));
    CHECK(player.StepIndex() > stepBefore);
    CHECK(view.Checksum() > checksumBefore);
    CHECK(view.RedRows() == 0);
    CHECK(view.QuadCount() >= 3);
    CHECK(narration.LineCount() == 4);
    CHECK(!narration.Truncated());
    CHECK(invariants.AllPass());

    std::printf("example_noalloc: %d checks, %d failures, %d allocation violations\n", g_checks,
                g_failures, allocFailures);
    return (g_failures == 0) ? 0 : 1;
}
