#pragma once

// Gradient predictor path of the runtime replay (backlog `partitioner-gradient`,
// sub-task switch-controller-and-index, plan_partitioner_gradient.md Item 7/8).
//
// `nosp_runtime_replay --predictor gradient --records records.bin` plays the same
// scripted camera paths as the model paths, but the "predictor" is the lookup
// baseline over the labelled `records.bin` and the "tree" is the ACTIVE SLOT of a
// prebuilt PartitionerBucket, chosen per frame by GradientSwitchIndex (hysteresis
// included). Nothing is rebuilt during the replay: a switch is an index write.
//
// Refusals (exit codes follow nosp_runtime_replay: 2 input missing / not
// loadable, 4 input does not match what it is bound to):
//   2  records.bin missing, truncated, bad CRC/magic, unknown slot in a label
//   4  the records' slot table (labels / entrant ids / slot count) differs from the
//      bucket the replay mesh builds under the default slot table; the records'
//      mesh hash differs from the replay mesh; the records are not whole-view
//      (cellCount != 1; GradientSwitchIndex is single-cell).
// The refusal is the point: labels index into a slot table, and a table that has
// shifted would silently route frames to the wrong structure.

#include "nosp/neural/RuntimeReplay.hpp"
#include "nosp/neural/StructureSwitchController.hpp"
#include "nosp/spatial/GradientCellLayout.hpp"
#include "nosp/spatial/PartitionerBucket.hpp"

#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::neural {

/// FNV-1a over the triangles' raw bytes: the `meshHash` nosp_partitioner_gradient
/// stamps into records.bin.
[[nodiscard]] std::uint64_t RecordsMeshHash(std::span<const nosp::spatial::Triangle> tris) noexcept;

/// Everything built once per run: the bucket (default slot table), the label
/// table, the validated header. `exitCode != 0` means refused, `error` says why.
struct GradientReplaySetup {
    int exitCode = 0;
    std::string error;
    spatial::GradientWorkload workload = spatial::GradientWorkload::RayTraversal;
    spatial::PartitionerBucket bucket;
    LabelTable table{ 1, 1, 1, Vector3{ 0.0f, 0.0f, 0.0f } };
    RecordsInfo info;
    std::vector<float> shellRadii;   ///< world units: AutoRadius(bounds, 45, 1.15) * radiusScales[l]
    std::uint16_t referenceSlot = 0; ///< the SAH reference column (flatbvh-sah-leaf8, else slot 0)
    std::string slotSummary;         ///< "N slots: label, label, ..." for the report
};

[[nodiscard]] GradientReplaySetup PrepareGradientReplay(std::span<const nosp::spatial::Triangle> tris,
                                                        const std::filesystem::path& recordsFile,
                                                        spatial::GradientWorkload workload);

struct GradientReplayRow {
    std::uint8_t depthLevel = 0;
    std::uint16_t activeSlot = 0;
    bool switched = false;
    bool outOfBand = false;     ///< camera distance outside the shell range (clamped to the end shell)
    bool queryMismatch = false; ///< cull workload only: GradientSwitchIndex::Query count != counted visible count
};

struct GradientReplayRun {
    std::vector<ReplayRow> rows;          ///< same columns as every other predictor (cost_tree = ACTIVE slot, cost_sah = reference slot)
    std::vector<GradientReplayRow> extra; ///< parallel to rows
    SwitchTelemetry telemetry;
    std::uint32_t slotsUsed = 0;          ///< distinct active slots seen
};

/// Run one path. A fresh GradientSwitchIndex (copy of setup.bucket) per call, so
/// paths do not share hysteresis state. \p sw is the controller's hysteresis K and margin.
[[nodiscard]] GradientReplayRun RunGradientReplay(std::span<const nosp::spatial::Triangle> tris,
                                                  const ReplayConfig& cfg, const GradientReplaySetup& setup,
                                                  const SwitchConfig& sw = {});

/// frame,depth_level,active_slot,switched,out_of_band (deterministic).
[[nodiscard]] std::string GradientReplayCsv(const GradientReplayRun& run);
/// Markdown block: slot table, workload, per-path switch counts.
[[nodiscard]] std::string GradientReplayMarkdown(const GradientReplaySetup& setup,
                                                 std::span<const ReplaySummary> summaries,
                                                 std::span<const GradientReplayRun> runs,
                                                 const std::string& recordsFile);

} // namespace nosp::neural
