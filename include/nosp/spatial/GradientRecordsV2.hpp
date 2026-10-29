#pragma once

// records.bin version 2: the pair-slot layout written by
// `nosp_partitioner_gradient --pairs` (plan_partitioner_gradient_algorithm_depth.md
// Stage 1 Item 3; backlog sub-task `pair-collection`).
//
// Shared by the writer (src/tools/PartitionerGradientMain.cpp) and the loader
// (src/neural/StructureSwitchController.cpp), because the writer is an executable
// and cannot be included. The Python reader (tools/training/nosp_gradient_schema.py)
// mirrors it by hand; the size assert below and the Python one pin the same number.
//
// What is the same as version 1 (magic "NSPGRD01", little-endian, pack(1)):
//   * the magic, the first 10 u32 fields, the four cost weights, the mesh hash and
//     the depth-shell radii (header bytes 0..119);
//   * the per-pose body: PoseRecordDisk, then cellCount*slotCount raw counters,
//     cellCount overhead counters, cellCount W_ray labels, cellCount W_cull
//     labels (the label structs are unchanged: `winner` is the PAIR WINNER slot,
//     `tieMask` the pair tie mask, one bit per pair slot);
//   * the trailing CRC32 over every byte before it.
//
// What version 2 adds:
//   * header: the entrant table (distinct entrant ids, knob, default rung, rung
//     count) and, per pair slot, its entrant id, its rung INDEX in that
//     entrant's ladder, the requested knob value, the measured effective depth,
//     flags (bit 0: default rung = the Phase 1 setting; bit 1: effective depth
//     measured) and the exported-tree memory;
//   * per pose, after the W_cull labels: `bestRungPerEntrant` for W_ray then
//     W_cull, each `cellCount * entrantCount` u8, row-major `cell * E + e`, the
//     ladder rung index with the lowest cost for entrant `e` in that cell (ties to
//     the lower rung). It is available even when `e` is not the cell's winner.
//   * `algoWinner` (the entrant of the pair winner) is not stored: it is
//     `slotEntrantIds[winner]`.
//
// Slot order is entrant id, then rung. A rung that built a tree identical to the
// previous rung's collapses into it and gets no slot (the entrant's rung count
// still counts it, so rung indices stay ladder indices).

#include <cstddef>
#include <cstdint>

namespace nosp::spatial::records {

inline constexpr std::uint32_t kVersionPairs = 2;
inline constexpr std::size_t kMaxPairSlots = 32;  ///< Bounded by the u32 tie mask
inline constexpr std::size_t kMaxEntrants = 16;
inline constexpr std::size_t kMaxLevelsV2 = 8;
inline constexpr std::size_t kLabelBytes = 48;
inline constexpr std::uint16_t kSlotFlagDefaultRung = 1u << 0;
inline constexpr std::uint16_t kSlotFlagMeasured = 1u << 1;

#pragma pack(push, 1)
struct RecordHeaderV2 {
    char magic[8];
    std::uint32_t version, variant, cellCount, slotCount, poseCount, levelCount;
    std::uint32_t directions, rays, lookOffsetCount, lookAzimuths;
    double ct, ci, cn, co;
    std::uint64_t meshHash;
    float radiusScales[kMaxLevelsV2];
    std::uint32_t entrantCount;
    std::uint32_t reserved; ///< Zero
    std::uint16_t entrantIds[kMaxEntrants];
    std::uint16_t entrantKnob[kMaxEntrants];        ///< `DepthKnob` value
    std::uint16_t entrantDefaultRung[kMaxEntrants]; ///< Ladder rung index of the Phase 1 setting
    std::uint16_t entrantRungCount[kMaxEntrants];   ///< Ladder length, collapsed rungs included
    char slotLabels[kMaxPairSlots][kLabelBytes];
    std::uint16_t slotEntrantIds[kMaxPairSlots];
    std::uint16_t slotRung[kMaxPairSlots];
    std::uint16_t slotRequested[kMaxPairSlots];
    std::uint16_t slotEffectiveDepth[kMaxPairSlots];
    std::uint16_t slotFlags[kMaxPairSlots];
    std::uint64_t slotMemoryBytes[kMaxPairSlots];
};
#pragma pack(pop)

inline constexpr std::size_t kHeaderV2Bytes = 2368;
static_assert(sizeof(RecordHeaderV2) == kHeaderV2Bytes, "records.bin v2 header layout drifted");

} // namespace nosp::spatial::records
