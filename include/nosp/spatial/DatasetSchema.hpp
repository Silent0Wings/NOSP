#pragma once

#include "nosp/Core.hpp"

#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

constexpr std::uint16_t kDatasetSchemaVersion = 1;
constexpr std::size_t kCandidateCount = 153;

/// IEEE 802.3 CRC32 calculation matching Python zlib.crc32.
inline std::uint32_t ComputeCRC32(const void* data, std::size_t size, std::uint32_t initialCrc = 0) {
    std::uint32_t crc = ~initialCrc;
    const auto* p = static_cast<const std::uint8_t*>(data);
    for (std::size_t i = 0; i < size; ++i) {
        crc ^= p[i];
        for (int k = 0; k < 8; ++k) {
            crc = (crc >> 1) ^ (0xEDB88320u * (crc & 1));
        }
    }
    return ~crc;
}

#pragma pack(push, 1)

/// Binary header preceding training dataset records (exactly 64 bytes).
struct DatasetHeader {
    char magic[8] = { 'N', 'O', 'S', 'P', 'D', 'S', '\0', '\0' }; ///< File identifier "NOSPDS\0\0"
    std::uint16_t version = kDatasetSchemaVersion;                ///< Schema version (1)
    std::uint16_t reserved16 = 0;                                 ///< Alignment padding
    std::uint32_t recordCount = 0;                                ///< Number of DatasetRecord elements
    std::uint32_t candidateCount = static_cast<std::uint32_t>(kCandidateCount); ///< Default 153
    std::uint32_t axesCount = 3;                                  ///< Number of split axes (3: X, Y, Z)
    float tMin = 0.0f;                                            ///< Minimum sweep offset
    float tMax = 1.0f;                                            ///< Maximum sweep offset
    float tStep = 0.02f;                                          ///< Step size between candidates
    float ct = 1.0f;                                              ///< Traversal box test cost weight
    float ci = 1.2f;                                              ///< Primitive intersection cost weight
    std::uint32_t recordSize = 0;                                 ///< Size in bytes of one DatasetRecord
    std::uint32_t payloadCrc32 = 0;                               ///< CRC32 checksum over records payload
    std::uint8_t reserved[12] = { 0 };                            ///< Reserved expansion padding
};
static_assert(sizeof(DatasetHeader) == 64, "DatasetHeader must be exactly 64 bytes.");

/// Single camera viewpoint training record with ground-truth split label and cost vector.
struct DatasetRecord {
    CameraPoseRecord pose{};            ///< 36 bytes: position, orientation quaternion, fov, id
    std::uint32_t bestAxis = 0;         ///< Optimal axis (0: X, 1: Y, 2: Z)
    float bestT = 0.5f;                 ///< Optimal normalized offset [0.0, 1.0]
    float bestCost = 0.0f;              ///< Minimum measured viewpoint traversal cost
    float sahCost = 0.0f;               ///< Baseline unconstrained SAH traversal cost
    float headroomPct = 0.0f;           ///< Relative headroom delta: (sahCost - bestCost) / sahCost * 100
    std::uint8_t nearTie = 0;           ///< 1 if 2nd candidate is within 1% of best, 0 otherwise
    std::uint8_t reserved8[3] = { 0 };  ///< Alignment padding to 4 bytes
    float costVector[kCandidateCount] = { 0.0f }; ///< Full sweep cost vector (153 floats)
};
static_assert(sizeof(DatasetRecord) == 672, "DatasetRecord must be exactly 672 bytes.");

#pragma pack(pop)

/// Binary dataset file reader and writer with strict schema validation and CRC32 verification.
class DatasetFile {
public:
    [[nodiscard]] static bool Write(const std::filesystem::path& path,
                                    const std::vector<DatasetRecord>& records,
                                    float ct = 1.0f,
                                    float ci = 1.2f) {
        DatasetHeader header{};
        header.recordCount = static_cast<std::uint32_t>(records.size());
        header.recordSize = static_cast<std::uint32_t>(sizeof(DatasetRecord));
        header.ct = ct;
        header.ci = ci;

        const std::size_t payloadBytes = records.size() * sizeof(DatasetRecord);
        if (!records.empty()) {
            header.payloadCrc32 = ComputeCRC32(records.data(), payloadBytes);
        } else {
            header.payloadCrc32 = 0;
        }

        std::ofstream out(path, std::ios::binary | std::ios::trunc);
        if (!out.is_open()) return false;

        out.write(reinterpret_cast<const char*>(&header), sizeof(DatasetHeader));
        if (!records.empty()) {
            out.write(reinterpret_cast<const char*>(records.data()), payloadBytes);
        }
        return out.good();
    }

    [[nodiscard]] static bool Read(const std::filesystem::path& path,
                                   DatasetHeader& outHeader,
                                   std::vector<DatasetRecord>& outRecords,
                                   std::string* outError = nullptr) {
        auto setError = [&](const std::string& err) {
            if (outError) *outError = err;
        };

        if (!std::filesystem::exists(path)) {
            setError("File does not exist: " + path.string());
            return false;
        }

        const auto fileSize = std::filesystem::file_size(path);
        if (fileSize < sizeof(DatasetHeader)) {
            setError("File size smaller than header (" + std::to_string(fileSize) + " bytes)");
            return false;
        }

        std::ifstream in(path, std::ios::binary);
        if (!in.is_open()) {
            setError("Failed to open file: " + path.string());
            return false;
        }

        DatasetHeader header{};
        in.read(reinterpret_cast<char*>(&header), sizeof(DatasetHeader));
        if (!in.good()) {
            setError("Failed to read header");
            return false;
        }

        // Validate magic identifier
        const char expectedMagic[8] = { 'N', 'O', 'S', 'P', 'D', 'S', '\0', '\0' };
        if (std::memcmp(header.magic, expectedMagic, 8) != 0) {
            setError("Invalid magic identifier");
            return false;
        }

        // Validate version
        if (header.version != kDatasetSchemaVersion) {
            setError("Unsupported schema version (" + std::to_string(header.version) +
                     "), expected " + std::to_string(kDatasetSchemaVersion));
            return false;
        }

        // Validate recordSize
        if (header.recordSize != sizeof(DatasetRecord)) {
            setError("Record size mismatch: header says " + std::to_string(header.recordSize) +
                     ", compiled record is " + std::to_string(sizeof(DatasetRecord)));
            return false;
        }

        // Validate expected file size
        const std::size_t expectedPayloadBytes = static_cast<std::size_t>(header.recordCount) * header.recordSize;
        if (fileSize != sizeof(DatasetHeader) + expectedPayloadBytes) {
            setError("File size corruption: expected " +
                     std::to_string(sizeof(DatasetHeader) + expectedPayloadBytes) +
                     " bytes, got " + std::to_string(fileSize));
            return false;
        }

        std::vector<DatasetRecord> records(header.recordCount);
        if (header.recordCount > 0) {
            in.read(reinterpret_cast<char*>(records.data()), expectedPayloadBytes);
            if (!in.good()) {
                setError("Failed to read records payload");
                return false;
            }

            // Verify CRC32 checksum
            const std::uint32_t actualCrc = ComputeCRC32(records.data(), expectedPayloadBytes);
            if (actualCrc != header.payloadCrc32) {
                setError("CRC32 checksum mismatch: header says " + std::to_string(header.payloadCrc32) +
                         ", calculated " + std::to_string(actualCrc));
                return false;
            }
        }

        outHeader = header;
        outRecords = std::move(records);
        return true;
    }
};

} // namespace nosp::spatial
