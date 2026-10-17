#pragma once

// FibonacciOrbitModel -- the window-free half of example E02
// (`nosp_ex_fibonacci_orbit`).
//
// Pipeline piece: ORBIT SAMPLING. The model calls the real `OrbitRig::Generate`
// for every state it shows -- the raw golden-angle spiral (`relaxSteps == 0`),
// each intermediate relaxation iteration (`relaxSteps == 1..N`), and the final
// relaxed pose set -- and measures every spacing claim with the real
// `OrbitRig::ComputeSamplingStats`. It never re-implements the Fibonacci seed or
// the annealed repulsion kernel.
//
// Step levels (coarse -> fine as the player's `[` / `]` cycles them):
//   Level 0 "per-pose"              N steps: the raw golden-angle poses appear
//                                   one at a time.
//   Level 1 "per-relax-iteration"   relaxSteps+1 steps: the pose set of each
//                                   real relaxation iteration, with the maximum
//                                   displacement that iteration applied and the
//                                   minimum-spacing history the view plots.
//   Level 2 "per-pose-tour"         N steps: the camera flies to each final pose
//                                   in order; the view renders an inset through
//                                   that pose's camera.
//
// THE DISTANCE SHELLS ARE NOT IMPLEMENTED. `multi-distance-orbit-sampling` has
// not landed, so this example declares no shell data at all (see
// `MultiDistanceShellsAvailable()`) and its view draws an explicit
// "unavailable: multi-distance-orbit-sampling" panel instead of a stand-in.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/ExampleShell.hpp"  // IExampleHost
#include "nosp/render/example/StepModel.hpp"

#include <cstddef>
#include <cstdint>
#include <ostream>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::render::example {

class FibonacciOrbitModel final : public IStepModel, public IExampleHost {
public:
    // -----------------------------------------------------------------------
    // Step levels
    // -----------------------------------------------------------------------

    static constexpr std::uint32_t kLevelPerPose = 0;
    static constexpr std::uint32_t kLevelPerRelaxIteration = 1;
    static constexpr std::uint32_t kLevelPerPoseTour = 2;
    static constexpr std::uint32_t kLevelCount = 3;

    /// Number of poses in the orbit.
    static constexpr int kPoseCount = 64;
    /// Annealed repulsion iterations (OrbitParams::relaxSteps).
    static constexpr int kRelaxSteps = 50;
    /// Declared elevation band, in degrees (the sampler lerps sin(elevation)).
    static constexpr float kElevMinDeg = -80.0f;
    static constexpr float kElevMaxDeg = 80.0f;
    /// Orbit sampling parameters (fovy / fit margin), reported by the narration.
    static constexpr float kFovyDeg = 45.0f;
    static constexpr float kFitMargin = 1.15f;

    /// `multi-distance-orbit-sampling` has not landed: always false, so the view
    /// can never draw a stand-in shell.
    [[nodiscard]] static constexpr bool MultiDistanceShellsAvailable() noexcept { return false; }

    // -----------------------------------------------------------------------
    // IExampleHost
    // -----------------------------------------------------------------------

    bool SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) override;
    void SetSeed(std::uint64_t seed) override;

    // -----------------------------------------------------------------------
    // IStepModel
    // -----------------------------------------------------------------------

    [[nodiscard]] std::size_t StepCount(std::uint32_t level) const override;
    [[nodiscard]] std::uint32_t LevelCount() const override { return kLevelCount; }
    [[nodiscard]] std::string_view LevelName(std::uint32_t level) const override;

    void Reset() override;
    void Apply(std::uint32_t level, std::size_t k) override;
    [[nodiscard]] bool Rewindable() const noexcept override { return true; }

    void Narrate(NarrationSink& out) const override;
    void RegisterInvariants(InvariantRegistry& reg) override;
    void WriteSnapshotJson(std::ostream& os) const override;
    [[nodiscard]] StepInfo Describe(std::uint32_t level, std::size_t k) const override;
    [[nodiscard]] std::int64_t CanonicalIndexOf(std::uint32_t level,
                                                std::size_t k) const noexcept override;

    // -----------------------------------------------------------------------
    // Accessors used by the view and by the unit test
    // -----------------------------------------------------------------------

    [[nodiscard]] std::uint32_t CurrentLevel() const noexcept { return level_; }
    [[nodiscard]] std::size_t CurrentStep() const noexcept { return step_; }
    [[nodiscard]] std::size_t PoseCount() const noexcept { return relaxedPoses_.size(); }
    [[nodiscard]] std::uint32_t RelaxSteps() const noexcept { return kRelaxSteps; }

    [[nodiscard]] Vector3 Center() const noexcept { return center_; }
    [[nodiscard]] float Radius() const noexcept { return radius_; }
    [[nodiscard]] float ElevMinDeg() const noexcept { return kElevMinDeg; }
    [[nodiscard]] float ElevMaxDeg() const noexcept { return kElevMaxDeg; }
    [[nodiscard]] std::uint64_t RelaxSeed() const noexcept { return relaxSeed_; }

    [[nodiscard]] std::span<const nosp::camera::OrbitPose> RawPoses() const noexcept {
        return rawPoses_;
    }
    [[nodiscard]] std::span<const nosp::camera::OrbitPose> RelaxedPoses() const noexcept {
        return relaxedPoses_;
    }
    /// The poses the CURRENT step displays: the revealed raw prefix at level 0,
    /// the current relaxation iteration at level 1, the final set at level 2.
    [[nodiscard]] std::span<const nosp::camera::OrbitPose> ActivePoses() const noexcept;

    /// The iteration BEFORE the one currently shown at level 1, so the view can
    /// draw the displacement the production sampler applied (empty at level 0/2
    /// and at iteration 0).
    [[nodiscard]] std::span<const nosp::camera::OrbitPose> PreviousIterationPoses() const noexcept;

    /// The pose set after relaxation iteration `k` (0 = the raw golden-angle
    /// seed, kRelaxSteps = the final relaxed set), in the same pose order at
    /// every iteration; empty when `k` is out of range. Lets the view draw each
    /// pose's path from its seed to iteration k.
    [[nodiscard]] std::span<const nosp::camera::OrbitPose> IterationPoses(std::size_t k) const noexcept;

    /// Largest distance any pose has moved from its raw seed by the iteration
    /// shown at level 1 (0 at the other levels and at iteration 0).
    [[nodiscard]] double CurrentMaxDriftFromRaw() const noexcept;

    /// Number of raw poses revealed so far at level 0.
    [[nodiscard]] std::size_t RevealedCount() const noexcept { return revealed_; }
    /// Relaxation iteration shown at level 1.
    [[nodiscard]] std::uint32_t CurrentIteration() const noexcept { return iteration_; }
    /// Pose the tour camera has reached at level 2.
    [[nodiscard]] std::size_t TourIndex() const noexcept { return tourIndex_; }
    [[nodiscard]] const Camera3D& TourCamera() const noexcept;

    [[nodiscard]] double RawMinSpacingDeg() const noexcept { return rawStats_.minAngularSpacingDeg; }
    [[nodiscard]] double RawMeanSpacingDeg() const noexcept {
        return rawStats_.meanNearestNeighbourDeg;
    }
    [[nodiscard]] double RelaxedMinSpacingDeg() const noexcept {
        return relaxedStats_.minAngularSpacingDeg;
    }
    [[nodiscard]] double RelaxedMeanSpacingDeg() const noexcept {
        return relaxedStats_.meanNearestNeighbourDeg;
    }
    /// Min / mean nearest-neighbour spacing of the iteration currently shown.
    [[nodiscard]] double CurrentMinSpacingDeg() const noexcept;
    [[nodiscard]] double CurrentMeanSpacingDeg() const noexcept;
    /// Largest per-pose displacement the shown iteration applied (0 at k == 0).
    [[nodiscard]] double CurrentMaxDisplacement() const noexcept;

    /// Per-iteration minimum-spacing history (length relaxSteps+1).
    [[nodiscard]] std::span<const double> IterationMinSpacing() const noexcept {
        return iterationMinSpacing_;
    }
    [[nodiscard]] std::span<const double> IterationMeanSpacing() const noexcept {
        return iterationMeanSpacing_;
    }

    /// True when a second `Generate` with the identical parameters reproduced the
    /// poses bit-for-bit.
    [[nodiscard]] bool DeterministicReplay() const noexcept { return deterministic_; }
    [[nodiscard]] bool Prepared() const noexcept { return prepared_; }
    [[nodiscard]] bool Ready() const noexcept { return ready_; }

    /// The bunny, only so the view can render context and the tour inset.
    [[nodiscard]] std::span<const nosp::spatial::Triangle> Triangles() const noexcept {
        return mesh_.triangles;
    }
    [[nodiscard]] const BoundingBox& Bounds() const noexcept { return mesh_.bounds; }

private:
    void EnsurePrepared();

    nosp::render::MeshData mesh_{};
    std::string meshPath_{};
    std::uint64_t seed_ = 0;
    std::uint64_t relaxSeed_ = nosp::camera::OrbitParams{}.relaxSeed;

    Vector3 center_{};
    float radius_ = 0.0f;

    std::vector<nosp::camera::OrbitPose> rawPoses_{};
    std::vector<std::vector<nosp::camera::OrbitPose>> iterationPoses_{};
    std::vector<nosp::camera::OrbitPose> relaxedPoses_{};
    std::vector<double> iterationMinSpacing_{};
    std::vector<double> iterationMeanSpacing_{};
    std::vector<double> iterationMaxDisplacement_{};
    nosp::camera::SamplingStats rawStats_{};
    nosp::camera::SamplingStats relaxedStats_{};

    bool prepared_ = false;
    bool ready_ = false;
    bool deterministic_ = false;

    std::uint32_t level_ = kLevelPerPose;
    std::size_t step_ = 0;
    std::size_t revealed_ = 0;
    std::uint32_t iteration_ = 0;
    std::size_t tourIndex_ = 0;
};

} // namespace nosp::render::example
