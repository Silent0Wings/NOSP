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
// STEP LEVELS
//   * level 0 "per-traversal-step": one step per node the chosen ray visits.
//     This is the level `--verify` walks.
//   * level 1 "per-build-level": one step per depth level of the forced tree.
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
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::render::example {

class ForcedBuildTraverseModel final : public IStepModel, public IExampleHost {
public:
    static constexpr std::uint32_t kLevelPerTraversalStep = 0;
    static constexpr std::uint32_t kLevelPerBuildLevel = 1;
    static constexpr std::uint32_t kLevelCount = 2;

    /// M x M ray grid for the forced-vs-SAH cost comparison and the chosen ray.
    static constexpr std::uint32_t kRayGrid = 16;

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
    [[nodiscard]] const Camera3D& Camera() const noexcept { return camera_; }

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

    Camera3D camera_{};
    std::vector<Ray> rays_{};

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

    std::uint32_t level_ = kLevelPerTraversalStep;
    std::size_t step_ = 0;
};

} // namespace nosp::render::example
