#include "nosp/spatial/FamilyDatasetSchema.hpp"

#include <fstream>
#include <sstream>

namespace nosp::spatial {

bool FamilyDatasetFile::Write(const std::filesystem::path& path,
                              const std::vector<FamilyDescriptorRecord>& descriptors,
                              const std::vector<ViewFamilyRecord>& views,
                              std::string& outError) {
    if (descriptors.empty()) {
        outError = "Descriptors list is empty.";
        return false;
    }

    FamilyFileHeader header{};
    std::memcpy(header.magic, kFamilyFileMagic, sizeof(header.magic));
    header.version = kFamilyDatasetVersion;
    header.familyCount = static_cast<std::uint16_t>(descriptors.size());
    header.viewCount = static_cast<std::uint32_t>(views.size());

    // Serialize payload to memory buffer to compute CRC32
    std::vector<std::uint8_t> payload;

    // 1. Descriptors table
    const std::size_t descBytes = descriptors.size() * sizeof(FamilyDescriptorRecord);
    payload.resize(descBytes);
    std::memcpy(payload.data(), descriptors.data(), descBytes);

    // 2. View records
    for (const auto& view : views) {
        if (view.entries.size() != descriptors.size()) {
            outError = "View family count does not match header descriptor count.";
            return false;
        }

        // viewId (4 bytes)
        const std::size_t offset = payload.size();
        payload.resize(offset + sizeof(std::uint32_t));
        std::memcpy(payload.data() + offset, &view.viewId, sizeof(std::uint32_t));

        for (std::size_t f = 0; f < descriptors.size(); ++f) {
            const auto& entry = view.entries[f];
            if (entry.costs.size() != descriptors[f].candidateCount) {
                outError = "Candidate cost count mismatch for family '" + std::string(descriptors[f].name) + "'.";
                return false;
            }

            const std::size_t costBytes = entry.costs.size() * sizeof(float);
            const std::size_t entryOffset = payload.size();
            payload.resize(entryOffset + costBytes + sizeof(FamilyViewSummary));

            if (costBytes > 0) {
                std::memcpy(payload.data() + entryOffset, entry.costs.data(), costBytes);
            }
            std::memcpy(payload.data() + entryOffset + costBytes, &entry.summary, sizeof(FamilyViewSummary));
        }
    }

    header.payloadCrc32 = ComputeCRC32(payload.data(), payload.size());

    // Atomic write to disk via temporary file
    const std::filesystem::path tempPath = path.string() + ".tmp";
    std::ofstream os(tempPath, std::ios::binary);
    if (!os) {
        outError = "Failed to open temporary file for write: " + tempPath.string();
        return false;
    }

    os.write(reinterpret_cast<const char*>(&header), sizeof(header));
    if (!payload.empty()) {
        os.write(reinterpret_cast<const char*>(payload.data()), static_cast<std::streamsize>(payload.size()));
    }

    if (!os.good()) {
        outError = "I/O error while writing dataset file.";
        os.close();
        std::error_code removeEc;
        std::filesystem::remove(tempPath, removeEc);
        return false;
    }
    os.close();

    std::error_code ec;
    std::filesystem::rename(tempPath, path, ec);
    if (ec) {
        // Fallback for Windows file locks
        std::filesystem::remove(path, ec);
        std::filesystem::rename(tempPath, path, ec);
        if (ec) {
            outError = "Failed to rename temp file to target: " + ec.message();
            std::filesystem::remove(tempPath, ec);
            return false;
        }
    }

    return true;
}

bool FamilyDatasetFile::Read(const std::filesystem::path& path,
                             std::vector<FamilyDescriptorRecord>& descriptorsOut,
                             std::vector<ViewFamilyRecord>& viewsOut,
                             std::string& outError) {
    std::ifstream is(path, std::ios::binary);
    if (!is) {
        outError = "Failed to open dataset file for read: " + path.string();
        return false;
    }

    FamilyFileHeader header{};
    is.read(reinterpret_cast<char*>(&header), sizeof(header));
    if (is.gcount() != sizeof(header)) {
        outError = "File truncated: could not read header.";
        return false;
    }

    if (std::memcmp(header.magic, kFamilyFileMagic, sizeof(header.magic)) != 0) {
        outError = "Invalid magic: expected 'NOSPFAM\\0'.";
        return false;
    }

    if (header.version != kFamilyDatasetVersion) {
        std::ostringstream ss;
        ss << "Unsupported version: " << header.version << " (expected " << kFamilyDatasetVersion << ").";
        outError = ss.str();
        return false;
    }

    is.seekg(0, std::ios::end);
    const std::streamoff totalSize = is.tellg();
    is.seekg(sizeof(header), std::ios::beg);

    const std::size_t payloadSize = static_cast<std::size_t>(totalSize - sizeof(header));
    std::vector<std::uint8_t> payload(payloadSize);
    if (payloadSize > 0) {
        is.read(reinterpret_cast<char*>(payload.data()), static_cast<std::streamsize>(payloadSize));
        if (static_cast<std::size_t>(is.gcount()) != payloadSize) {
            outError = "File truncated: could not read full payload.";
            return false;
        }
    }

    const std::uint32_t computedCrc = ComputeCRC32(payload.data(), payload.size());
    if (computedCrc != header.payloadCrc32) {
        std::ostringstream ss;
        ss << "CRC32 checksum mismatch: expected " << header.payloadCrc32 << ", computed " << computedCrc;
        outError = ss.str();
        return false;
    }

    // Parse descriptors
    const std::size_t descBytes = header.familyCount * sizeof(FamilyDescriptorRecord);
    if (payload.size() < descBytes) {
        outError = "Payload smaller than descriptor table.";
        return false;
    }

    descriptorsOut.resize(header.familyCount);
    std::memcpy(descriptorsOut.data(), payload.data(), descBytes);

    // Parse views
    viewsOut.clear();
    viewsOut.reserve(header.viewCount);

    std::size_t cursor = descBytes;
    for (std::uint32_t v = 0; v < header.viewCount; ++v) {
        if (cursor + sizeof(std::uint32_t) > payload.size()) {
            outError = "Payload truncated while reading viewId.";
            return false;
        }

        ViewFamilyRecord view{};
        std::memcpy(&view.viewId, payload.data() + cursor, sizeof(std::uint32_t));
        cursor += sizeof(std::uint32_t);

        view.entries.resize(header.familyCount);
        for (std::size_t f = 0; f < header.familyCount; ++f) {
            auto& entry = view.entries[f];
            entry.familyId = descriptorsOut[f].familyId;

            const std::size_t candCount = descriptorsOut[f].candidateCount;
            const std::size_t costBytes = candCount * sizeof(float);
            const std::size_t needed = costBytes + sizeof(FamilyViewSummary);

            if (cursor + needed > payload.size()) {
                outError = "Payload truncated while reading family entry.";
                return false;
            }

            entry.costs.resize(candCount);
            if (candCount > 0) {
                std::memcpy(entry.costs.data(), payload.data() + cursor, costBytes);
            }
            cursor += costBytes;

            std::memcpy(&entry.summary, payload.data() + cursor, sizeof(FamilyViewSummary));
            cursor += sizeof(FamilyViewSummary);
        }

        viewsOut.push_back(std::move(view));
    }

    if (cursor != payload.size()) {
        outError = "Payload contains trailing unparsed bytes.";
        return false;
    }

    return true;
}

} // namespace nosp::spatial
