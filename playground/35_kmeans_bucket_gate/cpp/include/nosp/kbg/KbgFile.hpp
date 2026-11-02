#pragma once
// k-means Bucket Gate (idea 35), Stage 1 Item 6: .nospkbg v1 (little-endian), the fitted gate.
//
// char[8] "NOSPKBG\0" | u32 version=1 | u32 featureDims=24 | u32 k | u8[32] trainDatasetSha256 | u8[32] trainConfigHash |
// f64 mean[24] | f64 invStd[24] |
// k x { f64 centroid[24] | u32 rows | u32 bases | f64 radius | u8 tier | u32 candidateId |
//       f64 gainMean | f64 gainP90 | f64 regretP90 | f64 cullRatioMean } |
// u32 crc32 (nosp::math::Crc32 over every preceding byte)
//
// Load (and Save) refuse: bad magic / version / dims / CRC, k == 0, tier > 2, or a candidateId that is not a Sah
// candidate (dsb::FromCandidateIndex(id).rootMode != RootMode::Sah, or id >= dsb::kCandidateSpace).
#include "nosp/kbg/ClusterLabels.hpp"
#include "nosp/kbg/GateFeatures.hpp"

#include <array>
#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>

namespace nosp::kbg {

inline constexpr char kKbgMagic[8] = {'N', 'O', 'S', 'P', 'K', 'B', 'G', '\0'};
inline constexpr std::uint32_t kKbgVersion = 1;

struct KbgModel {
    FeatureScaler scaler;
    std::vector<GateFeatures> centroids;    // scaled space; same size as clusters
    std::vector<ClusterRecord> clusters;
    std::array<std::uint8_t, 32> trainDatasetSha256{};
    std::array<std::uint8_t, 32> trainConfigHash{};
};

[[nodiscard]] bool SaveKbg(const std::filesystem::path& path, const KbgModel& model, std::string& err);
[[nodiscard]] bool LoadKbg(const std::filesystem::path& path, KbgModel& out, std::string& err);

} // namespace nosp::kbg
