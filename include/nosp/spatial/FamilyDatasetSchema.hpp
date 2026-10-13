#pragma once

#include "nosp/spatial/DatasetSchema.hpp" // ComputeCRC32
#include "nosp/spatial/SplitFamily.hpp"

#include <array>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <string>
#include <vector>

namespace nosp::spatial {

inline constexpr char kFamilyFileMagic[8] = { 'N', 'O', 'S', 'P', 'F', 'A', 'M', '\0' };
inline constexpr std::uint16_t kFamilyDatasetVersion = 1;

#pragma pack(push, 1)

/// Header of the .nospfam sidecar file (32 bytes).
struct FamilyFileHeader {
    char magic[8] = { 'N', 'O', 'S', 'P', 'F', 'A', 'M', '\0' };
    std::uint16_t version = kFamilyDatasetVersion;
    std::uint16_t familyCount = 0;
    std::uint32_t viewCount = 0;
    std::uint32_t payloadCrc32 = 0;
    std::uint8_t reserved[12] = { 0 };
};
static_assert(sizeof(FamilyFileHeader) == 32, "FamilyFileHeader must be exactly 32 bytes.");

/// Descriptor for each registered family stored in the header table (48 bytes).
struct FamilyDescriptorRecord {
    std::uint16_t familyId = 0;
    char name[32]{};
    std::uint32_t candidateCount = 0;
    std::uint32_t paramLayout = 0;
    std::uint8_t reserved[6] = { 0 };
};
static_assert(sizeof(FamilyDescriptorRecord) == 48, "FamilyDescriptorRecord must be exactly 48 bytes.");

/// Summary block stored per family within a view record (36 bytes).
struct FamilyViewSummary {
    float bestParams[4]{};
    std::uint32_t bestIndex = 0;
    float bestCost = 0.0f;
    float headroomPct = 0.0f;
    std::uint32_t degenerateCount = 0;
    std::uint8_t valid = 0;
    std::uint8_t reserved[3] = { 0 };
};
static_assert(sizeof(FamilyViewSummary) == 36, "FamilyViewSummary must be exactly 36 bytes.");

#pragma pack(pop)

/// In-memory representation of one view's multi-family evaluations.
struct ViewFamilyRecord {
    std::uint32_t viewId = 0;
    struct Entry {
        std::uint16_t familyId = 0;
        std::vector<float> costs;
        FamilyViewSummary summary{};
    };
    std::vector<Entry> entries;
};

/// Serializer / Deserializer for .nospfam files.
class FamilyDatasetFile {
public:
    static bool Write(const std::filesystem::path& path,
                      const std::vector<FamilyDescriptorRecord>& descriptors,
                      const std::vector<ViewFamilyRecord>& views,
                      std::string& outError);

    static bool Read(const std::filesystem::path& path,
                     std::vector<FamilyDescriptorRecord>& descriptorsOut,
                     std::vector<ViewFamilyRecord>& viewsOut,
                     std::string& outError);
};

} // namespace nosp::spatial
