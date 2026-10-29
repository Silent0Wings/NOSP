#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <vector>
#include <cstdint>
#include <span>

namespace nosp::neural {
class SplitPredictor; // DynamicPartitionController.hpp (full type needed only in the .cpp)
} // namespace nosp::neural

namespace nosp::spatial {

/// Interface for view-dependent spatial acceleration structures whose
/// partitioning adapts dynamically to the camera viewpoint or neural predictions.
class IViewDependent {
public:
    virtual ~IViewDependent() = default;

    /// Update view camera pose
    virtual void SetView(const Camera3D& camera) = 0;

    /// Update active partitioning split plane directly
    virtual void SetSplit(const SpatialSplit& split) = 0;
};

/// Cost accounting for NOSPNeuralIndex, in three buckets kept apart (AGENTS.md
/// profiling segregation). Times are wall-clock microseconds. Nothing in the
/// unit tests asserts on these values; they are for the benchmark and demo.
///  - inference: the split choice SetView() makes: pose encoding plus the
///    injected SplitPredictor's Predict(), including the sanity checks on its
///    answer. DominantAxisIndex's closed-form heuristic is timed the same way.
///  - repartition: every pass that re-derives the group lists and the view-depth
///    partition (Build, SetView, SetSplit, Update, the view-depth setters).
///  - query: every Query() call, timed inside Query() with one clock pair.
/// The clock reads do not allocate, so the zero-allocation contract holds.
struct NOSPNeuralTelemetry {
    std::uint64_t inferenceCalls = 0;
    double inferenceUs = 0.0;          ///< accumulated split-choice time
    double lastInferenceUs = 0.0;      ///< split-choice time of the last SetView()
    std::uint64_t rejectedPredictions = 0; ///< SetView() answers refused (valid == false, axis out of range,
                                           ///< non-finite offset, Predict() == false); the split is kept

    std::uint64_t repartitionCalls = 0;
    double repartitionUs = 0.0;        ///< accumulated repartition time
    double lastRepartitionUs = 0.0;    ///< repartition time of the last pass
    std::uint64_t groupRebuilds = 0;   ///< group lists rebuilt, accumulated (0..2 per pass)
    std::uint64_t unchangedPasses = 0; ///< passes that rebuilt no group list
    std::uint64_t membershipFlips = 0; ///< objects whose left/right membership changed, accumulated
    std::size_t lastGroupRebuilds = 0; ///< group lists rebuilt by the last pass

    std::uint64_t queryCalls = 0;
    double queryUs = 0.0;              ///< accumulated query time
    double lastQueryUs = 0.0;          ///< query time of the last Query()
};

/// Neural Optimal Spatial Partitioning (NOSP) View-Dependent Spatial Index.
///
/// Features:
/// - Implements both `SpatialIndex` and `IViewDependent`.
/// - SetView() asks an injected, borrowed `neural::SplitPredictor` for the split.
///   No predictor installed means SetView() throws std::logic_error: there is no
///   silent heuristic fallback. The closed-form dominant-axis heuristic lives in
///   `DominantAxisIndex`, which is the named baseline.
/// - SetSplit() bypasses the predictor and works with or without one.
/// - Partitions scene geometry into view-adaptive dual sub-volumes ($V_L$ and $V_R$) along the optimal axis.
/// - Hierarchical frustum culling: rejects entire sub-volume with a single 6-plane AABB intersection test.
/// - Group repartition: a split change re-derives each object's left/right
///   membership and rebuilds only the group(s) whose membership or member boxes
///   changed. A pass with an unchanged split and no box edits does no work.
/// - Generation-stamp deduplication ensures zero heap allocations during `Query()`.
/// - 100% mathematical oracle parity with `BruteForceIndex`.
/// - Optional view-aligned depth mode (see below); OFF by default, so every
///   pre-existing behaviour is bit-identical unless a caller opts in.
///
/// Inner index: each group is currently a flat object list tested per object
/// after its group AABB passes. The plan's BVH-per-group option is not built
/// (open question Q2 in plan_nosp_neural_index.md).
class NOSPNeuralIndex : public SpatialIndex, public IViewDependent {
public:
    /// No predictor: Build/Query/SetSplit work, SetView() throws std::logic_error.
    NOSPNeuralIndex();
    explicit NOSPNeuralIndex(const PartitionConfig& cfg);
    /// \p predictor is BORROWED and must outlive the index (or be replaced with
    /// SetPredictor first). nullptr is the same as the default constructor.
    explicit NOSPNeuralIndex(neural::SplitPredictor* predictor);
    ~NOSPNeuralIndex() override = default;

    /// Installs (or clears, with nullptr) the borrowed split predictor used by
    /// SetView(). Takes effect on the next SetView().
    void SetPredictor(neural::SplitPredictor* predictor) noexcept { predictor_ = predictor; }
    [[nodiscard]] neural::SplitPredictor* GetPredictor() const noexcept { return predictor_; }

    // SpatialIndex interface overrides
    void Build(std::span<const BoundingBox> objects) override;
    void Update(std::size_t id, const BoundingBox& bounds) override;
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override;
    [[nodiscard]] std::size_t MemoryUsage() const override;
    [[nodiscard]] const char* Name() const noexcept override;

    // IViewDependent interface overrides
    void SetView(const Camera3D& camera) override;
    void SetSplit(const SpatialSplit& split) override;

    // Telemetry and inspector queries
    [[nodiscard]] const SpatialSplit& GetActiveSplit() const noexcept { return split_; }
    [[nodiscard]] const BoundingBox& GetSceneBounds() const noexcept { return sceneBounds_; }
    [[nodiscard]] const BoundingBox& GetLeftBounds() const noexcept { return boundsLeft_; }
    [[nodiscard]] const BoundingBox& GetRightBounds() const noexcept { return boundsRight_; }
    [[nodiscard]] std::size_t GetLeftCount() const noexcept { return indicesLeft_.size(); }
    [[nodiscard]] std::size_t GetRightCount() const noexcept { return indicesRight_.size(); }
    [[nodiscard]] std::size_t GetTotalObjects() const noexcept { return boxes_.size(); }

    /// Inference / repartition / query accounting; see NOSPNeuralTelemetry.
    [[nodiscard]] const NOSPNeuralTelemetry& GetTelemetry() const noexcept { return telemetry_; }
    /// Repartition time of the most recent repartition pass, microseconds
    /// (the same figure as GetTelemetry().lastRepartitionUs). Excludes the
    /// split choice and Query() time.
    [[nodiscard]] double GetLastRepartitionUs() const noexcept { return telemetry_.lastRepartitionUs; }

    // --- View-aligned depth mode (view-aligned-depth-slicing) ----------------
    //
    // When enabled, the object set is additionally partitioned by the frozen
    // view-aligned splitter: a plane whose normal is -viewForward, placed at the
    // camera-relative distance `t` of ComputeViewDepthInterval(camera,
    // sceneBounds). Query() then culls the NEAR and FAR child sub-boxes
    // independently and submits the survivors NEAR-first.
    //
    // INVARIANT (the reason this mode is safe to switch on at runtime): the
    // returned visible candidate ID SET is exactly BruteForceIndex's for the
    // same frustum. View-depth partitioning changes traversal and submission
    // ORDER only -- never membership. The disabled path still sorts ascending,
    // so switching the mode off restores the historical sequence bit-for-bit.
    void SetViewDepthEnabled(bool enabled);
    [[nodiscard]] bool IsViewDepthEnabled() const noexcept { return viewDepthEnabled_; }

    /// Normalized depth slider for the split position. Clamped to
    /// [kMinViewDepthT, kMaxViewDepthT] by ClampViewDepthT, so non-finite input
    /// lands on the band midpoint instead of poisoning the plane. No effect
    /// while the mode is disabled (it is stored and applied on enable).
    void SetViewDepthT(float tDepth);
    /// Effective (clamped) slider value currently in use.
    [[nodiscard]] float GetViewDepthT() const noexcept { return viewDepthT_; }

    /// Camera-relative depth band the partition was built against. Degenerate
    /// (`interval.degenerate`) when no camera has been supplied yet or the scene
    /// has no depth extent; every object then stays on the NEAR side.
    [[nodiscard]] const ViewDepthInterval& GetViewDepthInterval() const noexcept { return viewInterval_; }
    /// Full partition result: side counts, child boxes, plane and split distance.
    [[nodiscard]] const ViewDepthPartitionResult& GetViewDepthPartition() const noexcept { return viewPartition_; }

    /// Tight NEAR/FAR child boxes the view-depth query culls against.
    [[nodiscard]] const BoundingBox& GetNearBounds() const noexcept { return boundsNear_; }
    [[nodiscard]] const BoundingBox& GetFarBounds() const noexcept { return boundsFar_; }
    [[nodiscard]] std::size_t GetNearCount() const noexcept { return viewPartition_.stats.leftCount; }
    [[nodiscard]] std::size_t GetFarCount() const noexcept { return viewPartition_.stats.rightCount; }
    /// Objects whose box the plane cut on the last recompute (each placed on
    /// its centre's side).
    [[nodiscard]] std::size_t GetStraddleCount() const noexcept { return straddleCount_; }

private:
    static constexpr std::uint8_t kLeftGroupBit = 1u;
    static constexpr std::uint8_t kRightGroupBit = 2u;

    /// One timed partition pass: the group lists, then the view-depth partition.
    /// Every entry point that changes the split, the boxes or the view-depth
    /// configuration goes through it.
    void Repartition();
    /// Re-derive group membership from the current split, and rebuild only the
    /// group lists whose membership or member boxes changed. Allocates nothing:
    /// the lists were reserved to N in Build().
    void RecomputeSubVolumes();
    /// Rebuild the view-depth permutation, split plane and child boxes from the
    /// stored camera, slider and scene bounds. Outside Query(), so the O(N)
    /// passes it performs are allowed to exceed the zero-allocation budget --
    /// but they still allocate nothing, which keeps the buffer set constant.
    void RecomputeViewDepth();
    /// Body of Query(), without the timing wrapper.
    void QueryImpl(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const;

    neural::SplitPredictor* predictor_ = nullptr; ///< BORROWED; SetView() needs it

    std::vector<BoundingBox> boxes_;
    BoundingBox sceneBounds_{};
    SpatialSplit split_{ 0, 0.5f };

    // Sub-volume hierarchical bounds and object index lists
    BoundingBox boundsLeft_{};
    BoundingBox boundsRight_{};
    std::vector<std::size_t> indicesLeft_;
    std::vector<std::size_t> indicesRight_;

    // Group membership, one byte per object (kLeftGroupBit | kRightGroupBit).
    // It is the state the group lists are derived from: a split change compares
    // new membership against these bits, so only real flips count as changes.
    std::vector<std::uint8_t> flags_;
    bool groupsValid_ = false;   ///< false until the first repartition after Build()
    bool flagsStale_ = false;    ///< an object box changed: membership is re-derived for all
    bool leftStale_ = false;     ///< a left member's box changed: left bounds need rebuilding
    bool rightStale_ = false;    ///< a right member's box changed: right bounds need rebuilding
    int appliedAxis_ = 0;        ///< split axis the group lists currently reflect
    float appliedCoord_ = 0.0f;  ///< split coordinate the group lists currently reflect

    // Generation-stamp deduplication buffer for zero-alloc query
    mutable std::vector<std::uint32_t> stamps_;
    mutable std::uint32_t currentStamp_ = 1;

    // View-aligned depth scratch: `depthIndices_` is the [NEAR | FAR]
    // permutation of object ids, classified by each object's REAL box
    // (ClassifyViewDepthBox; a straddler goes to its centre's side, owner
    // decision 2026-10-15). It is sized in
    // Build() and only rewritten afterwards, so enabling the mode, sliding the
    // plane or moving the camera stays allocation-free and Query() inherits
    // that. (Until 2026-10-15 a second buffer held one degenerate "centre
    // proxy" triangle per object for the triangle partitioner, which put a
    // straddling box wholly on its centre's side.)
    bool viewDepthEnabled_ = false;
    float viewDepthT_ = 0.5f;
    Camera3D viewCamera_{};
    ViewDepthInterval viewInterval_{};
    ViewDepthPartitionResult viewPartition_{};
    std::vector<std::uint32_t> depthIndices_;
    std::size_t straddleCount_ = 0; ///< objects the plane cut on the last recompute
    BoundingBox boundsNear_{};
    BoundingBox boundsFar_{};

    // mutable: Query() is const and records its own timing and count.
    mutable NOSPNeuralTelemetry telemetry_{};
};

} // namespace nosp::spatial
