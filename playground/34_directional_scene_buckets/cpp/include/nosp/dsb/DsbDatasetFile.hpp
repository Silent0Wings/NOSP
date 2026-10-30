#pragma once
// Directional Scene Buckets (idea 34), Stage 1 Item 8: .nospdsb v1 (little-endian).
//
// Header : char[8] "NOSPDSB\0" | u32 version=1 | u32 descriptorDims=35 | u32 candidateSpace=870 |
//          u32 rowCount | u8[32] configHash | u8[32] binarySha256
// Row    : char[16] sceneId | u8 face | u8[32] sceneHash | f32 descriptor[35] | u32 searchedCount |
//          searchedCount x { u32 candidateId | f64 rayComposite | f64 cullTests | u8 refused } |
//          u32 winnerCandidate | f64 staticRay | f64 staticCull | u32 tieCount + tieCount x u32 id (within 0.1 %)
// Save and Load refuse a row whose winner is a refused candidate, is not the lowest-rayComposite non-refused
// searched candidate (equal cost -> lowest id), or whose tieIds are not exactly the non-refused candidates within
// 0.1 % of the winner. Rows whose sceneId ends in "@E" (Gate-0 eval rows: searched[0] = static baseline on P_E,
// searched[1] = the P_L winner scored on P_E) are exempt from those rules; only structure is checked (ids in
// range, winner among the searched, exactly 2 searched entries).
// Footer : u32 crc32 (nosp::math::Crc32 over every preceding byte)
#include "nosp/dsb/DirectionalBuildParams.hpp"

#include <array>
#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>

namespace nosp::dsb {

inline constexpr char kDsbMagic[8] = {'N', 'O', 'S', 'P', 'D', 'S', 'B', '\0'};
inline constexpr std::uint32_t kDsbDatasetVersion = 1;

struct DsbCandidateCost {
    std::uint32_t candidateId = 0;
    double rayComposite = 0;
    double cullTests = 0;
    std::uint8_t refused = 0;
};

struct DsbRow {
    char sceneId[16] = {};
    std::uint8_t face = 0;
    std::array<std::uint8_t, 32> sceneHash{};
    std::array<float, kDescriptorV1Dims> descriptor{};
    std::vector<DsbCandidateCost> searched;
    std::uint32_t winnerCandidate = 0;
    double staticRay = 0;
    double staticCull = 0;
    std::vector<std::uint32_t> tieIds;       // within 0.1 % of the winner
};

struct DsbDataset {
    std::uint32_t version = kDsbDatasetVersion;
    std::uint32_t descriptorDims = kDescriptorV1Dims;
    std::uint32_t candidateSpace = kCandidateSpace;
    std::array<std::uint8_t, 32> configHash{};
    std::array<std::uint8_t, 32> binarySha256{};
    std::vector<DsbRow> rows;                // rowCount = rows.size()
};

[[nodiscard]] bool SaveDsbDataset(const std::filesystem::path& path, const DsbDataset& ds, std::string& err);
/// Verifies magic, version, descriptor dims, candidate space and CRC; refuses otherwise.
[[nodiscard]] bool LoadDsbDataset(const std::filesystem::path& path, DsbDataset& out, std::string& err);

} // namespace nosp::dsb
