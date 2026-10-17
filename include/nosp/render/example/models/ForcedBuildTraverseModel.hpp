#pragma once

// E05 -- forced-root build + traversal (plan_pipeline_stage_examples.md 1.2,
// row `nosp_ex_forced_build_and_traverse`).
//
// Window-free half of the example. It drives the REAL production code:
//   * `SplitConstrainedBuilder::BuildDefaultSAH` and `...::BuildWithSplit` for
//     the two trees (the SAH baseline and the forced-root partition);
//   * `TraversalKernel`'s `TraverseRay<true>` / `detail::SlabTestInv` /
//     `detail::TriIntersect` for the instrumented traversal;
//   * `ViewpointMetricProfiler::GenerateRayGrid` for the ray set.
//
// STEP LEVELS (reworked 2026-10-17 at the owner's request: one ray around the
// ear "is not really showing anything substantial")
//   * level 0 "whole-view": E04's 16 camera poses x 64 image rows. Each step
//     reveals one row of the pose's 64x64 ray grid traced through the SAH tree,
//     every ray costed (box tests x Ct + triangle tests x Ci); the 4096-ray sum
//     IS the cost the real scorer reports for that view (checked bit-for-bit).
//   * level 1 "sah-vs-best": one step per pose. The same 4096 rays through the
//     SAH tree and through the tree with the pose's BEST root plane forced (the
//     plane E04 crowns WINNER); per-ray costs of both and their difference.
//   * level 2 "per-traversal-step": one step per node the walk ray visits. The
//     walk ray is the MOST EXPENSIVE ray of pose 1 (it used to be the first ray
//     that hit, around an ear).
//   * level 3 "per-build-level": one step per depth level of the forced tree.
//
// LIVE INVARIANTS (the same ones `--verify` evaluates)
//   * forcing SAH's OWN root partition reproduces the SAH tree exactly -- node
//     for node and, ray by ray, box/triangle counters and closest hit;
//   * for every internal node of the forced tree, the LEFT (near) slot holds the
//     lower side along that node's ordering axis -- the child-order contract the
//     plan calls `e05_slot_contract_visible`;
//   * the closest hit found by the traversal equals the brute-force oracle
//     (`detail::TriIntersect` over every triangle);
//   * the instrumented walkthrough's box/triangle counters equal the production
//     kernel's `TraverseRay<true>` counters for the same ray.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/SceneDrawMath.hpp"
#include "nosp/render/example/StepModel.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::render::example {

class ForcedBuildTraverseModel final : public IStepModel, public IExampleHost {
public:
    static constexpr std::uint32_t kLevelWholeView = 0;
    static constexpr std::uint32_t kLevelSahVsBest = 1;
    static constexpr std::uint32_t kLevelPerTraversalStep = 2;
    static constexpr std::uint32_t kLevelPerBuildLevel = 3;
    static constexpr std::uint32_t kLevelCount = 4;

    /// E04's view set, so E05's numbers ARE E04's: the first 16 poses of the
    /// 5000-pose collector orbit, each scored on a 64 x 64 ray grid.
    static constexpr std::size_t kPoseCount = 16;
    static constexpr int kOrbitPoseCount = 5000;
    static constexpr std::uint32_t kViewGrid = 64;
    static constexpr std::size_t kViewRays = std::size_t{ kViewGrid } * kViewGrid;
    /// E04's candidate set: 3 x 51 axis offsets + 19 view-depth planes.
    static constexpr std::uint32_t kGridSteps = 50;
    static constexpr std::uint32_t kDepthSteps = 19;
    static constexpr std::size_t kCandidates = 3u * (kGridSteps + 1u) + kDepthSteps;

    /// The scorer's cost weights (EvaluatorConfig defaults).
    static constexpr float kCt = 1.0f;
    static constexpr float kCi = 1.2f;

    /// One ray of a pose's grid traced through one tree.
    struct RayCost {
        std::uint32_t box = 0;
        std::uint32_t tri = 0;
        float t = -1.0f; ///< closest hit distance, -1 on a miss
    };

    /// Everything levels 0 and 1 show for one pose, computed on first use.
    struct PoseView {
        bool sahReady = false;
        bool bestReady = false;
        Camera3D camera{};
        std::vector<Ray> rays{};     ///< kViewRays, row-major (row r = rays[r*64 .. r*64+63])
        std::vector<RayCost> sah{};  ///< per ray, through the SAH tree
        std::uint64_t sahBox = 0;
        std::uint64_t sahTri = 0;
        float sahCost = 0.0f;          ///< Ct * sahBox + Ci * sahTri (the scorer's formula)
        float scorerSahCost = 0.0f;    ///< OptimalSliceEvaluator::ScoreDefaultSah, independently
        float sahMaxRayCost = 0.0f;    ///< for the heat-map scale

        std::size_t bestIndex = 0;     ///< 0-based candidate index (E04 numbering)
        int bestAxis = -1;             ///< 0/1/2, or -1 for a view-depth plane
        float bestT = 0.0f;            ///< axis offset or view-depth parameter
        nosp::spatial::SplitPlane bestPlane{};
        float scorerBestCost = 0.0f;   ///< the scorer's cost for that candidate
        float scorerSahAgain = 0.0f;   ///< the scorer's SAH cost from the same full pass
        std::vector<RayCost> best{};   ///< per ray, through the best-plane tree
        std::uint64_t bestBox = 0;
        std::uint64_t bestTri = 0;
        float bestCost = 0.0f;         ///< Ct * bestBox + Ci * bestTri
        std::size_t raysCheaper = 0;   ///< rays the best plane makes cheaper
        std::size_t raysCostlier = 0;
        float maxAbsDelta = 0.0f;      ///< for the difference heat-map scale
    };

    /// One visited node of the instrumented walkthrough of the chosen ray.
    struct Visit {
        std::uint32_t node = 0;
        float tNear = -1.0f;
        bool boxPassed = false;
        bool leaf = false;
        std::uint32_t nearChild = 0;
        std::uint32_t farChild = 0;
        std::uint32_t triTests = 0;
        float bestTAfter = -1.0f;
    };

    // --- IStepModel -------------------------------------------------------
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

    // --- IExampleHost -----------------------------------------------------
    bool SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) override;
    void SetSeed(std::uint64_t seed) override;

    // --- accessors used by the view and the unit test ---------------------
    [[nodiscard]] std::span<const nosp::spatial::Triangle> Triangles() const noexcept {
        return triangles_;
    }
    [[nodiscard]] const BoundingBox& Bounds() const noexcept { return bounds_; }
    [[nodiscard]] Box3 SplitBox() const noexcept;
    [[nodiscard]] const std::string& MeshFile() const noexcept { return meshFile_; }

    [[nodiscard]] const nosp::spatial::FlatBVH& ForcedTree() const noexcept { return forcedTree_; }
    [[nodiscard]] const nosp::spatial::FlatBVH& DefaultTree() const noexcept { return defaultTree_; }
    [[nodiscard]] const nosp::spatial::SplitPlane& SahRootPlane() const noexcept {
        return sahRootPlane_;
    }
    [[nodiscard]] bool SahRootPlaneDerived() const noexcept { return sahRootPlaneDerived_; }
    [[nodiscard]] const std::string& SahRootPlaneNote() const noexcept { return sahRootPlaneNote_; }

    [[nodiscard]] std::size_t ParityNodesMatched() const noexcept { return parityNodesMatched_; }
    [[nodiscard]] std::size_t ParityNodesTotal() const noexcept { return parityNodesTotal_; }
    [[nodiscard]] std::size_t RaysCompared() const noexcept { return raysCompared_; }
    [[nodiscard]] std::size_t RaysIdentical() const noexcept { return raysIdentical_; }

    [[nodiscard]] std::size_t SlotContractViolations() const noexcept {
        return slotContractViolations_;
    }
    [[nodiscard]] std::size_t SlotContractNodesChecked() const noexcept {
        return slotContractNodesChecked_;
    }

    [[nodiscard]] std::size_t VisitCount() const noexcept { return visits_.size(); }
    /// The step level last applied (kLevelPerTraversalStep / kLevelPerBuildLevel).
    [[nodiscard]] std::uint32_t CurrentLevel() const noexcept { return level_; }
    /// The visit shown at the traversal level (the last one past the end).
    [[nodiscard]] std::size_t CurrentVisitIndex() const noexcept {
        return visits_.empty() ? 0 : std::min(step_, visits_.size() - 1);
    }
    [[nodiscard]] const Visit& VisitAt(std::size_t index) const noexcept {
        static const Visit kEmpty{};
        if (visits_.empty()) return kEmpty;
        return visits_[index < visits_.size() ? index : visits_.size() - 1];
    }
    [[nodiscard]] std::uint32_t WalkBoxTests() const noexcept { return walkBoxTests_; }
    [[nodiscard]] std::uint32_t WalkTriTests() const noexcept { return walkTriTests_; }
    [[nodiscard]] std::uint32_t KernelBoxTests() const noexcept { return kernelHit_.boxTests; }
    [[nodiscard]] std::uint32_t KernelTriTests() const noexcept { return kernelHit_.triTests; }
    [[nodiscard]] float WalkHitT() const noexcept { return walkHitT_; }
    [[nodiscard]] std::uint32_t WalkHitPrim() const noexcept { return walkHitPrim_; }
    [[nodiscard]] float BruteForceHitT() const noexcept { return bruteHitT_; }
    [[nodiscard]] std::uint32_t BruteForceHitPrim() const noexcept { return bruteHitPrim_; }

    /// World-space ray and hit used by the view.
    [[nodiscard]] const Ray& ChosenRay() const noexcept { return chosenRay_; }
    /// Grid index of the walk ray in pose 1's 64 x 64 grid, and its SAH cost.
    [[nodiscard]] std::size_t ChosenRayIndex() const noexcept { return chosenRayIndex_; }
    [[nodiscard]] const Camera3D& Camera() const noexcept { return camera_; }

    // --- levels 0 / 1: the whole view --------------------------------------
    /// The pose levels 0/1 are on (0-based; levels 2/3 use pose 0).
    [[nodiscard]] std::size_t CurrentPose() const noexcept { return pose_; }
    /// Image rows revealed at level 0 (all 64 at level 1).
    [[nodiscard]] std::size_t RevealedRows() const noexcept { return revealedRows_; }
    /// The current pose's data (computed on first use; `Apply` guarantees the
    /// SAH half at levels 0/1 and the best-plane half at level 1).
    [[nodiscard]] const PoseView& CurrentPoseView() const noexcept { return poses_[pose_]; }
    /// Sums over the revealed rows of the current pose (level 0's running total).
    [[nodiscard]] std::uint64_t RevealedBox() const noexcept { return revealedBox_; }
    [[nodiscard]] std::uint64_t RevealedTri() const noexcept { return revealedTri_; }
    [[nodiscard]] std::size_t RevealedHits() const noexcept { return revealedHits_; }
    /// Ct * box + Ci * tri, in the scorer's double-then-float arithmetic.
    [[nodiscard]] static float Cost(std::uint64_t box, std::uint64_t tri) noexcept {
        return static_cast<float>(double(kCt) * double(box) + double(kCi) * double(tri));
    }
    [[nodiscard]] static float RayCostOf(const RayCost& r) noexcept { return Cost(r.box, r.tri); }

    /// Number of depth levels of the forced tree (level 1 step count).
    [[nodiscard]] std::size_t BuildLevelCount() const noexcept { return buildLevelCount_; }
    /// Nodes revealed at build level `b` (level 1 state).
    [[nodiscard]] std::size_t RevealedNodes() const noexcept { return revealedNodes_; }
    /// The tree depth currently revealed (both levels keep this consistent with
    /// the step on screen, so the two levels show the same object).
    [[nodiscard]] std::size_t CurrentDepth() const noexcept { return currentDepth_; }
    /// Depth of every node of the forced tree (parallel to `ForcedTree().nodes`).
    [[nodiscard]] std::span<const std::uint32_t> NodeDepths() const noexcept {
        return nodeDepths_;
    }
    /// Sum of the revealed nodes' surface areas at the current build level
    /// ("SAH expansion growing level by level").
    [[nodiscard]] float CumulativeNodeArea() const noexcept { return cumulativeArea_; }
    /// Cumulative SAH leaf/interior cost of the revealed nodes: the Ct term per
    /// interior node plus the Ci * N term per revealed leaf.
    [[nodiscard]] float CumulativeSahCost() const noexcept { return cumulativeSahCost_; }

private:
    void EnsurePoseSah(std::size_t pose);
    void EnsurePoseBest(std::size_t pose);
    void UpdateRevealedSums();
    bool BuildEverything();
    bool DeriveSahRootPlane();
    void BuildWalkthrough();
    void ComputeParityAndCosts();
    void ComputeSlotContract();
    void ComputeNodeDepths();
    void UpdateBuildLevelState(std::size_t level);

    nosp::render::MeshData mesh_{};
    std::vector<nosp::spatial::Triangle> triangles_{};
    std::string meshFile_{};
    BoundingBox bounds_{};
    std::uint64_t seed_ = 0;

    nosp::spatial::BuildArena arena_{};
    nosp::spatial::FlatBVH defaultTree_{};
    nosp::spatial::FlatBVH forcedTree_{};
    nosp::spatial::SplitPlane sahRootPlane_{};
    bool sahRootPlaneDerived_ = false;
    std::string sahRootPlaneNote_{ "not derived" };

    Camera3D camera_{};           ///< pose 0's camera (walk + parity)
    std::vector<Ray> rays_{};     ///< pose 0's 64 x 64 rays (walk + parity)

    std::vector<nosp::camera::OrbitPose> orbit_{};
    std::vector<PoseView> poses_ = std::vector<PoseView>(kPoseCount);
    std::vector<nosp::spatial::RayHit> scratchHits_{};
    std::vector<std::uint32_t> scratchIndices_{};
    std::size_t pose_ = 0;
    std::size_t revealedRows_ = 0;
    std::uint64_t revealedBox_ = 0;
    std::uint64_t revealedTri_ = 0;
    std::size_t revealedHits_ = 0;

    std::size_t chosenRayIndex_ = 0;
    Ray chosenRay_{};
    std::vector<Visit> visits_{};
    std::uint32_t walkBoxTests_ = 0;
    std::uint32_t walkTriTests_ = 0;
    float walkHitT_ = -1.0f;
    std::uint32_t walkHitPrim_ = 0;
    nosp::spatial::RayHit kernelHit_{};
    float bruteHitT_ = -1.0f;
    std::uint32_t bruteHitPrim_ = 0;

    std::size_t parityNodesMatched_ = 0;
    std::size_t parityNodesTotal_ = 0;
    std::size_t raysCompared_ = 0;
    std::size_t raysIdentical_ = 0;
    std::size_t slotContractViolations_ = 0;
    std::size_t slotContractNodesChecked_ = 0;

    std::vector<std::uint32_t> nodeDepths_{};
    std::size_t buildLevelCount_ = 1;
    std::size_t revealedNodes_ = 0;
    std::size_t currentDepth_ = 0;
    float cumulativeArea_ = 0.0f;
    float cumulativeSahCost_ = 0.0f;

    std::uint32_t level_ = kLevelWholeView;
    std::size_t step_ = 0;
};

} // namespace nosp::render::example
