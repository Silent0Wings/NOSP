#pragma once

// StructureSwitchController — the runtime half of `partitioner-gradient`
// (plan_partitioner_gradient.md Stage 1 Item 7, sub-task switch-controller-and-index).
//
// Every candidate structure is built ONCE (spatial::PartitionerBucket). Per cell
// a predictor scores the slots for the current camera pose and depth level; the
// controller turns those scores into an ACTIVE SLOT INDEX per cell, behind
// hysteresis. Switching is writing one uint16 into `ActiveSlots()`: no rebuild,
// no allocation after construction (BucketPartitionCache's contract, generalised
// from a cube-map region id to a predicted score vector).
//
// Rules, in the order they bite:
//   * A predictor returns SCORES (logits: higher wins; or costs: lower wins).
//     The winner of a cell is the argmax of its scores, ties to the LOWEST slot,
//     so the choice is deterministic. A non-finite score is treated as -inf (a
//     masked slot); a cell with no finite score holds its current slot.
//   * First prediction initialises the active slots at once (no history to
//     protect yet); it is not counted as a switch.
//   * After that a cell switches only when its winner differs from the active
//     slot for `hysteresis.consecutiveFrameThreshold` CONSECUTIVE frames AND the
//     softmax-probability margin  p(winner) - p(active)  is at least
//     `marginThreshold`. A frame whose winner changes resets the run, so a
//     prediction that alternates every frame never switches.
//   * Nothing here throws after construction. Bad construction input (empty
//     table, mismatched cell/slot counts, unknown slot in a label) throws
//     std::invalid_argument; there is no fallback to "slot 0".
//
// Two predictors ship: `LookupStructurePredictor` (the non-neural baseline:
// nearest labelled pose direction at the same depth level, from an in-memory
// `LabelTable`, filled by hand or from the `records.bin` that
// `nosp_partitioner_gradient` writes) and, later, an ONNX predictor over
// `OnnxRuntimeBridge` (NOT in this file: Model 4 does not exist yet).

#include "nosp/Core.hpp"
#include "nosp/neural/SplitStabilizer.hpp" // SplitStabilizerConfig (K-frame threshold)
#include "nosp/spatial/GradientCellLayout.hpp" // GradientWorkload

#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::neural {

/// How a predictor's scores are to be read.
enum class ScoreKind : std::uint8_t {
    Logits = 0, ///< higher is better (Model 4's `structure_logits`, the lookup one-hot)
    Costs = 1   ///< lower is better (predicted or measured cost per slot)
};

/// Source of per-slot scores. `Predict` must not allocate (the controller calls
/// it from its allocation-free `Update`).
class StructurePredictor {
public:
    virtual ~StructurePredictor() = default;

    [[nodiscard]] virtual std::uint32_t CellCount() const noexcept = 0;
    [[nodiscard]] virtual std::uint32_t SlotCount() const noexcept = 0;
    [[nodiscard]] virtual ScoreKind Kind() const noexcept { return ScoreKind::Logits; }

    /// Write `CellCount() * SlotCount()` scores to \p scoresOut, cell-major
    /// (`scoresOut[cell * SlotCount() + slot]`). Returns false when there is no
    /// prediction for this pose/level (the controller then holds every cell);
    /// \p scoresOut is unspecified in that case.
    [[nodiscard]] virtual bool Predict(const Camera3D& camera, std::uint8_t depthLevel,
                                       std::span<float> scoresOut) noexcept = 0;
};

// ---------------------------------------------------------------------------
// Lookup baseline
// ---------------------------------------------------------------------------

/// In-memory table of labelled poses: for each pose its depth level, camera
/// direction from \c Center() and the winning slot per cell. All validation
/// happens in `AddPose`, so a table that exists is consistent.
class LabelTable {
public:
    /// \throws std::invalid_argument for zero cells/slots/levels.
    LabelTable(std::uint32_t cellCount, std::uint32_t slotCount, std::uint32_t levelCount,
               Vector3 center);

    /// \throws std::invalid_argument for a level >= LevelCount(), a winner span
    ///         whose size is not CellCount(), a winner >= SlotCount() ("unknown
    ///         slot"), a non-finite position, or a position at the centre
    ///         (no direction).
    void AddPose(std::uint8_t depthLevel, Vector3 cameraPosition,
                 std::span<const std::uint16_t> winners);

    [[nodiscard]] std::uint32_t CellCount() const noexcept { return cellCount_; }
    [[nodiscard]] std::uint32_t SlotCount() const noexcept { return slotCount_; }
    [[nodiscard]] std::uint32_t LevelCount() const noexcept { return levelCount_; }
    [[nodiscard]] Vector3 Center() const noexcept { return center_; }
    [[nodiscard]] std::size_t PoseCount() const noexcept { return levels_.size(); }

    // Raw rows in insertion order (read by LookupStructurePredictor).
    [[nodiscard]] std::span<const std::uint8_t> Levels() const noexcept { return levels_; }
    [[nodiscard]] std::span<const Vector3> Directions() const noexcept { return directions_; }
    [[nodiscard]] std::span<const std::uint16_t> Winners() const noexcept { return winners_; } ///< PoseCount() x CellCount()

private:
    std::uint32_t cellCount_;
    std::uint32_t slotCount_;
    std::uint32_t levelCount_;
    Vector3 center_;
    std::vector<std::uint8_t> levels_;
    std::vector<Vector3> directions_; ///< unit vectors
    std::vector<std::uint16_t> winners_;
};

/// Load a `LabelTable` from the `records.bin` written by `nosp_partitioner_gradient`
/// (magic NSPGRD01, CRC32 trailer). \p workload picks the ray or the cull label.
/// The table centre is the mean of the poses' look targets (the rig centre).
/// Returns false and fills \p error on a missing file, bad CRC/magic/size, or
/// an unknown slot; \p out is untouched on failure.
[[nodiscard]] bool LoadLabelTableFromRecords(const std::filesystem::path& recordsFile,
                                             spatial::GradientWorkload workload,
                                             LabelTable& out, std::string& error);

/// The header fields of a `records.bin` a consumer needs to check the file
/// against the structures it is about to switch between (the slot table the
/// labels index into, the mesh they were measured on, the depth shells and the
/// cost weights). Filled by the overload below.
struct RecordsInfo {
    std::uint32_t version = 0, variant = 0, cellCount = 0, slotCount = 0, poseCount = 0, levelCount = 0;
    double ct = 1.0, ci = 1.2, cn = 1.0, co = 1.0;
    std::uint64_t meshHash = 0;                 ///< FNV-1a over the mesh triangles' raw bytes
    std::vector<float> radiusScales;            ///< levelCount entries: shell radius / auto-fit radius
    std::vector<std::string> slotLabels;        ///< slotCount entries
    std::vector<std::uint16_t> slotEntrantIds;  ///< slotCount entries
    // ---- records v2 (pair slots; empty / zero for a v1 file, where a slot is one
    // entrant at its default build and every rung index is 0) ----
    std::vector<std::uint16_t> slotRungs;           ///< slotCount: rung index in the entrant's ladder
    std::vector<std::uint16_t> slotRequested;       ///< slotCount: requested knob value
    std::vector<std::uint16_t> slotEffectiveDepth;  ///< slotCount: measured max leaf depth
    std::vector<std::uint8_t> slotIsDefaultRung;    ///< slotCount: 1 = the Phase 1 setting
    std::vector<std::uint64_t> slotMemoryBytes;     ///< slotCount
    std::vector<std::uint16_t> entrantIds;          ///< distinct entrants, ascending (pairs only)
    std::vector<std::uint16_t> entrantDefaultRung;  ///< parallel to entrantIds
    std::vector<std::uint16_t> entrantRungCount;    ///< parallel to entrantIds
    /// bestRungPerEntrant of the loaded workload: [pose][cell][entrant] row-major
    /// (empty for v1). Rung index within the entrant's ladder.
    std::vector<std::uint8_t> bestRungPerEntrant;
    [[nodiscard]] bool IsPairs() const noexcept { return version == 2; }
};

/// As above, and additionally reports the validated header in \p info (left
/// untouched on failure). Same failure contract.
[[nodiscard]] bool LoadLabelTableFromRecords(const std::filesystem::path& recordsFile,
                                             spatial::GradientWorkload workload,
                                             LabelTable& out, RecordsInfo& info, std::string& error);

/// Score vector = one-hot logits of the nearest labelled pose: the winning slot
/// of each cell gets `kLookupWinnerLogit`, every other slot 0. Nearest is by
/// camera DIRECTION from the table centre (radius ignored; the depth level
/// carries it), highest dot product, ties to the earliest-inserted pose. O(poses
/// at that level) per call, no allocation.
class LookupStructurePredictor final : public StructurePredictor {
public:
    static constexpr float kLookupWinnerLogit = 1.0f;

    /// \throws std::invalid_argument if \p table has no poses.
    explicit LookupStructurePredictor(const LabelTable& table);

    [[nodiscard]] std::uint32_t CellCount() const noexcept override { return cellCount_; }
    [[nodiscard]] std::uint32_t SlotCount() const noexcept override { return slotCount_; }
    [[nodiscard]] bool Predict(const Camera3D& camera, std::uint8_t depthLevel,
                               std::span<float> scoresOut) noexcept override;

    /// Index (into insertion order) of the pose nearest to \p camera at \p depthLevel,
    /// or -1 when the level has no poses / the camera sits at the centre.
    [[nodiscard]] std::int64_t NearestPose(const Camera3D& camera, std::uint8_t depthLevel) const noexcept;

private:
    std::uint32_t cellCount_;
    std::uint32_t slotCount_;
    Vector3 center_;
    // Poses regrouped by level (stable), so a call scans only its own level.
    std::vector<std::uint32_t> levelBegin_; ///< levelCount + 1 offsets into the rows below
    std::vector<Vector3> directions_;
    std::vector<std::uint16_t> winners_;    ///< rows x cellCount
    std::vector<std::uint32_t> originalIndex_;
};

/// Depth level for a camera distance: the shell whose radius is nearest in
/// LOG-radius (plan Item 7). A distance outside the shell range clamps to the
/// end shell and sets \p outOfBand. Returns 0 for an empty or non-positive table.
[[nodiscard]] std::uint8_t DepthLevelForDistance(float distance,
                                                 std::span<const float> shellRadii,
                                                 bool* outOfBand = nullptr) noexcept;

// ---------------------------------------------------------------------------
// Controller
// ---------------------------------------------------------------------------

struct SwitchConfig {
    SplitStabilizerConfig hysteresis{}; ///< only `consecutiveFrameThreshold` (default 3) is read; 0 acts as 1
    float marginThreshold = 0.0f;       ///< switch only if p(winner) - p(active) >= margin (softmax); swept {0, 0.05, 0.1}
};

struct SwitchTelemetry {
    std::uint64_t frames = 0;        ///< Update calls
    std::uint64_t inferences = 0;    ///< Predict calls that produced scores
    std::uint64_t noPrediction = 0;  ///< Predict returned false (all cells held)
    std::uint64_t switches = 0;      ///< cell active-slot changes after initialisation
    std::uint64_t heldFrames = 0;    ///< (cell, frame) pairs where a different winner was held back
    std::uint64_t marginHolds = 0;   ///< subset of heldFrames: run was long enough, margin was not
};

class StructureSwitchController {
public:
    /// \p predictor must outlive the controller. \p slotCount is the number of
    /// built structures (`PartitionerBucket::Size()`).
    /// \throws std::invalid_argument when slotCount or the predictor's cell count
    ///         is 0, or the predictor's slot count differs from \p slotCount.
    StructureSwitchController(StructurePredictor& predictor, std::uint32_t slotCount,
                              const SwitchConfig& config = {});

    /// Predict, apply hysteresis, update the active slots. Allocation-free.
    /// Returns the number of cells that switched on this frame.
    std::uint32_t Update(const Camera3D& camera, std::uint8_t depthLevel) noexcept;

    /// Active slot per cell (all 0 until the first successful prediction).
    [[nodiscard]] std::span<const std::uint16_t> ActiveSlots() const noexcept { return active_; }
    [[nodiscard]] bool Initialised() const noexcept { return initialised_; }
    [[nodiscard]] std::uint32_t CellCount() const noexcept { return cellCount_; }
    [[nodiscard]] std::uint32_t SlotCount() const noexcept { return slotCount_; }
    [[nodiscard]] const SwitchTelemetry& Telemetry() const noexcept { return telemetry_; }
    [[nodiscard]] const SwitchConfig& Config() const noexcept { return config_; }

    /// Argmax of one cell's scores (ties to the lowest slot; non-finite = -inf).
    /// Returns -1 when no score is finite. Exposed so tests pin the tie rule.
    [[nodiscard]] static std::int32_t ArgBest(std::span<const float> cellScores,
                                              ScoreKind kind) noexcept;

private:
    StructurePredictor* predictor_;
    SwitchConfig config_;
    std::uint32_t cellCount_;
    std::uint32_t slotCount_;
    bool initialised_ = false;
    std::vector<float> scores_;           ///< cellCount x slotCount scratch
    std::vector<std::uint16_t> active_;   ///< per cell
    std::vector<std::uint16_t> pending_;  ///< per cell: candidate being held
    std::vector<std::uint32_t> run_;      ///< per cell: consecutive frames pending_ led
    SwitchTelemetry telemetry_{};
};

} // namespace nosp::neural
