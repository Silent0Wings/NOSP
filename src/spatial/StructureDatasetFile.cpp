#include "nosp/spatial/StructureDatasetSchema.hpp"

#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <span>
#include <string>
#include <system_error>
#include <utility>
#include <vector>

namespace nosp::spatial {

// The writer stores raw host values. The layout is little-endian and the only
// supported hosts are little-endian (MSVC on x64 today).
static_assert(std::endian::native == std::endian::little,
              ".nospstruct stores raw little-endian values; big-endian hosts are not supported");

namespace {

constexpr std::size_t kHeaderSize = sizeof(StructFileHeader);
constexpr std::size_t kViewRecordSize = sizeof(StructViewRecordV1);
constexpr std::size_t kMaxStringBytes = 0xFFFFu; // length prefix is a u16
constexpr std::uint8_t kMaxStatus = static_cast<std::uint8_t>(ExportStatus::NotApplicable);

/// Reflected CRC-32 table for polynomial 0xEDB88320 (IEEE / zlib).
[[nodiscard]] constexpr std::array<std::uint32_t, 256> MakeCrcTable() noexcept {
    std::array<std::uint32_t, 256> table{};
    for (std::uint32_t n = 0; n < 256; ++n) {
        std::uint32_t c = n;
        for (int k = 0; k < 8; ++k) {
            c = ((c & 1u) != 0u) ? (0xEDB88320u ^ (c >> 1)) : (c >> 1);
        }
        table[n] = c;
    }
    return table;
}

constexpr std::array<std::uint32_t, 256> kCrcTable = MakeCrcTable();

void AppendBytes(std::vector<std::uint8_t>& out, const void* src, std::size_t count) {
    const auto* p = static_cast<const std::uint8_t*>(src);
    out.insert(out.end(), p, p + count);
}

template <typename T>
void AppendValue(std::vector<std::uint8_t>& out, const T& value) {
    AppendBytes(out, &value, sizeof(T));
}

/// u16 length prefix followed by the bytes. The caller checks the length first.
void AppendString(std::vector<std::uint8_t>& out, const std::string& text) {
    AppendValue(out, static_cast<std::uint16_t>(text.size()));
    AppendBytes(out, text.data(), text.size());
}

/// Bounds-checked sequential reader over the payload bytes.
class ByteCursor {
public:
    explicit ByteCursor(std::span<const std::uint8_t> bytes) noexcept : bytes_(bytes) {}

    [[nodiscard]] std::size_t Remaining() const noexcept { return bytes_.size() - pos_; }

    [[nodiscard]] bool Take(void* dst, std::size_t count) noexcept {
        if (count > Remaining()) {
            return false;
        }
        if (count > 0) {
            std::memcpy(dst, bytes_.data() + pos_, count);
        }
        pos_ += count;
        return true;
    }

    template <typename T>
    [[nodiscard]] bool ReadValue(T& value) noexcept {
        return Take(&value, sizeof(T));
    }

    [[nodiscard]] bool ReadString(std::string& text) {
        std::uint16_t length = 0;
        if (!ReadValue(length)) {
            return false;
        }
        if (length > Remaining()) {
            return false;
        }
        text.assign(reinterpret_cast<const char*>(bytes_.data() + pos_), length);
        pos_ += length;
        return true;
    }

private:
    std::span<const std::uint8_t> bytes_;
    std::size_t pos_ = 0;
};

[[nodiscard]] StructCostV1 ToCostV1(const EntrantCost& cost) noexcept {
    StructCostV1 out{};
    out.nodeTests = cost.nodeTests;
    out.triTests = cost.triTests;
    out.composite = cost.composite;
    out.status = static_cast<std::uint8_t>(cost.status);
    return out;
}

/// False when the status byte is not a known ExportStatus. Passed by value so no
/// reference into the packed record is ever bound.
[[nodiscard]] bool FromCostV1(StructCostV1 src, EntrantCost& dst) noexcept {
    if (src.status > kMaxStatus) {
        return false;
    }
    dst.nodeTests = src.nodeTests;
    dst.triTests = src.triTests;
    dst.composite = src.composite;
    dst.status = static_cast<ExportStatus>(src.status);
    return true;
}

} // namespace

std::uint32_t StructCrc32(std::span<const std::uint8_t> bytes) noexcept {
    std::uint32_t crc = 0xFFFFFFFFu;
    for (const std::uint8_t byte : bytes) {
        crc = kCrcTable[(crc ^ byte) & 0xFFu] ^ (crc >> 8);
    }
    return crc ^ 0xFFFFFFFFu;
}

bool StructureDatasetFile::Write(const std::filesystem::path& path,
                                 const StructureDataset& data,
                                 std::string* why) {
    auto fail = [why](std::string message) {
        if (why != nullptr) {
            *why = std::move(message);
        }
        return false;
    };

    // --- Validation: the reader rejects anything this refuses to write. ---
    if (data.entrants.size() != kEntrantCount) {
        return fail("Entrant table must have exactly kEntrantCount (" + std::to_string(kEntrantCount) +
                    ") rows, got " + std::to_string(data.entrants.size()) + ".");
    }
    for (std::size_t i = 0; i < data.entrants.size(); ++i) {
        const StructEntrantRow& row = data.entrants[i];
        if (static_cast<std::size_t>(row.id) != i) {
            return fail("Entrant row " + std::to_string(i) + " has id " + std::to_string(row.id) +
                        "; ids must be 0..kEntrantCount-1 ascending.");
        }
        if (static_cast<std::uint8_t>(row.status) > kMaxStatus) {
            return fail("Entrant " + std::to_string(row.id) + " has an unknown ExportStatus.");
        }
        if (row.name.size() > kMaxStringBytes || row.configString.size() > kMaxStringBytes ||
            row.reason.size() > kMaxStringBytes) {
            return fail("Entrant " + std::to_string(row.id) + " has a string longer than 65535 bytes.");
        }
    }
    if (data.views.size() > 0xFFFFFFFFull) {
        return fail("Too many views for a u32 viewCount.");
    }
    for (std::size_t v = 0; v < data.views.size(); ++v) {
        const StructViewEntry& view = data.views[v];
        if (view.viewIndex != v) {
            return fail("View at position " + std::to_string(v) + " has viewIndex " +
                        std::to_string(view.viewIndex) + "; indices must be 0..n-1 ascending with no gaps.");
        }
        for (const EntrantCost& cost : view.result.costs) {
            if (static_cast<std::uint8_t>(cost.status) > kMaxStatus) {
                return fail("View " + std::to_string(v) + " has a cost with an unknown ExportStatus.");
            }
        }
        for (const EntrantCost& cost : view.gridVariants) {
            if (static_cast<std::uint8_t>(cost.status) > kMaxStatus) {
                return fail("View " + std::to_string(v) + " has a grid variant with an unknown ExportStatus.");
            }
        }
    }

    // --- Payload: entrant rows, grid cell sizes, view records. ---
    std::vector<std::uint8_t> payload;
    for (const StructEntrantRow& row : data.entrants) {
        AppendValue(payload, row.id);
        AppendValue(payload, static_cast<std::uint8_t>(row.status));
        AppendValue(payload, static_cast<std::uint8_t>(0)); // pad, always zero
        AppendString(payload, row.name);
        AppendString(payload, row.configString);
        AppendString(payload, row.reason);
    }
    for (const float cellSize : data.gridVariantCellSizes) {
        AppendValue(payload, cellSize);
    }
    for (const StructViewEntry& view : data.views) {
        // Zero-initialised so every byte of the record is deterministic.
        StructViewRecordV1 record{};
        record.viewIndex = view.viewIndex;
        for (std::size_t e = 0; e < kEntrantCount; ++e) {
            record.costs[e] = ToCostV1(view.result.costs[e]);
        }
        record.winner = view.result.winner;
        record.marginPct = view.result.marginPct;
        record.tieMask = view.result.tieMask;
        for (std::size_t g = 0; g < kGridVariantCount; ++g) {
            record.gridVariants[g] = ToCostV1(view.gridVariants[g]);
        }
        AppendValue(payload, record);
    }

    // --- Header: caller's measurement fields, writer-owned fields filled here. ---
    StructFileHeader header = data.header;
    header.magic = kStructMagic;
    header.version = kStructVersion;
    header.entrantCount = static_cast<std::uint32_t>(kEntrantCount);
    header.gridVariantCount = static_cast<std::uint32_t>(kGridVariantCount);
    header.viewCount = static_cast<std::uint32_t>(data.views.size());
    header.payloadCrc32 = StructCrc32(payload);

    // --- Atomic write: `<path>.tmp`, then rename over the target. ---
    std::filesystem::path tempPath = path;
    tempPath += ".tmp";
    {
        std::ofstream os(tempPath, std::ios::binary | std::ios::trunc);
        if (!os) {
            return fail("Failed to open temporary file for write: " + tempPath.string());
        }
        os.write(reinterpret_cast<const char*>(&header), static_cast<std::streamsize>(kHeaderSize));
        if (!payload.empty()) {
            os.write(reinterpret_cast<const char*>(payload.data()),
                     static_cast<std::streamsize>(payload.size()));
        }
        os.flush();
        const bool written = os.good();
        os.close();
        if (!written || os.fail()) {
            std::error_code removeEc;
            std::filesystem::remove(tempPath, removeEc);
            return fail("I/O error while writing dataset file: " + tempPath.string());
        }
    }

    std::error_code ec;
    std::filesystem::rename(tempPath, path, ec);
    if (ec) {
        // Windows may refuse to rename over an existing file: remove the target and retry.
        std::error_code removeEc;
        std::filesystem::remove(path, removeEc);
        ec.clear();
        std::filesystem::rename(tempPath, path, ec);
        if (ec) {
            std::error_code cleanEc;
            std::filesystem::remove(tempPath, cleanEc);
            return fail("Failed to rename temp file to target: " + ec.message());
        }
    }
    return true;
}

bool StructureDatasetFile::Read(const std::filesystem::path& path,
                                StructureDataset& out,
                                std::string* why) {
    auto fail = [why](std::string message) {
        if (why != nullptr) {
            *why = std::move(message);
        }
        return false;
    };

    std::ifstream is(path, std::ios::binary);
    if (!is) {
        return fail("Failed to open dataset file for read: " + path.string());
    }
    is.seekg(0, std::ios::end);
    const std::streamoff totalSize = is.tellg();
    is.seekg(0, std::ios::beg);
    if (totalSize < 0) {
        return fail("Failed to determine the size of: " + path.string());
    }
    std::vector<std::uint8_t> bytes(static_cast<std::size_t>(totalSize));
    if (!bytes.empty()) {
        is.read(reinterpret_cast<char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
        if (static_cast<std::size_t>(is.gcount()) != bytes.size()) {
            return fail("I/O error while reading dataset file: " + path.string());
        }
    }

    // --- Header. ---
    if (bytes.size() < kHeaderSize) {
        return fail("File truncated: header needs " + std::to_string(kHeaderSize) + " bytes, file has " +
                    std::to_string(bytes.size()) + ".");
    }
    StructFileHeader header{};
    std::memcpy(&header, bytes.data(), kHeaderSize);

    const std::array<char, 8> magic = header.magic;
    if (std::memcmp(magic.data(), kStructMagic.data(), kStructMagic.size()) != 0) {
        return fail("Invalid magic: expected 'NOSPSTRC'.");
    }
    const std::uint32_t version = header.version;
    if (version != kStructVersion) {
        return fail("Unsupported version " + std::to_string(version) + " (expected " +
                    std::to_string(kStructVersion) + ").");
    }
    const std::uint32_t entrantCount = header.entrantCount;
    if (entrantCount != kEntrantCount) {
        return fail("Entrant count " + std::to_string(entrantCount) + " (expected " +
                    std::to_string(kEntrantCount) + ").");
    }
    const std::uint32_t gridVariantCount = header.gridVariantCount;
    if (gridVariantCount != kGridVariantCount) {
        return fail("Grid variant count " + std::to_string(gridVariantCount) + " (expected " +
                    std::to_string(kGridVariantCount) + ").");
    }

    // --- CRC over every byte after the header. ---
    const std::span<const std::uint8_t> payload(bytes.data() + kHeaderSize, bytes.size() - kHeaderSize);
    const std::uint32_t computedCrc = StructCrc32(payload);
    const std::uint32_t storedCrc = header.payloadCrc32;
    if (computedCrc != storedCrc) {
        return fail("payload crc32 mismatch: header " + std::to_string(storedCrc) + ", computed " +
                    std::to_string(computedCrc) + ".");
    }

    // --- Payload parse into a local object; `out` is only touched on success. ---
    ByteCursor cursor(payload);
    StructureDataset ds;
    ds.header = header;

    ds.entrants.reserve(kEntrantCount);
    for (std::size_t i = 0; i < kEntrantCount; ++i) {
        StructEntrantRow row;
        std::uint8_t status = 0;
        std::uint8_t pad = 0;
        if (!cursor.ReadValue(row.id) || !cursor.ReadValue(status) || !cursor.ReadValue(pad)) {
            return fail("File truncated while reading entrant row " + std::to_string(i) + ".");
        }
        if (static_cast<std::size_t>(row.id) >= kEntrantCount) {
            return fail("Entrant row " + std::to_string(i) + " has unknown entrant id " +
                        std::to_string(row.id) + " (kEntrantCount = " + std::to_string(kEntrantCount) + ").");
        }
        if (static_cast<std::size_t>(row.id) != i) {
            return fail("Entrant row " + std::to_string(i) + " has id " + std::to_string(row.id) +
                        "; ids must ascend 0..kEntrantCount-1 with no gaps.");
        }
        if (status > kMaxStatus) {
            return fail("Entrant " + std::to_string(row.id) + " has invalid status " + std::to_string(status) + ".");
        }
        row.status = static_cast<ExportStatus>(status);
        if (!cursor.ReadString(row.name) || !cursor.ReadString(row.configString) ||
            !cursor.ReadString(row.reason)) {
            return fail("File truncated while reading strings of entrant row " + std::to_string(i) + ".");
        }
        ds.entrants.push_back(std::move(row));
    }

    for (std::size_t g = 0; g < kGridVariantCount; ++g) {
        float cellSize = 0.0f;
        if (!cursor.ReadValue(cellSize)) {
            return fail("File truncated while reading grid variant cell sizes.");
        }
        ds.gridVariantCellSizes[g] = cellSize;
    }

    const std::uint32_t viewCount = header.viewCount;
    if (cursor.Remaining() / kViewRecordSize < viewCount) {
        return fail("File truncated: " + std::to_string(viewCount) + " view records do not fit in the remaining " +
                    std::to_string(cursor.Remaining()) + " bytes.");
    }
    ds.views.reserve(viewCount);
    for (std::uint32_t v = 0; v < viewCount; ++v) {
        StructViewRecordV1 record{};
        if (!cursor.ReadValue(record)) {
            return fail("File truncated while reading view record " + std::to_string(v) + ".");
        }
        if (record.viewIndex != v) {
            return fail("View record " + std::to_string(v) + " has viewIndex " + std::to_string(record.viewIndex) +
                        "; indices must be 0..n-1 ascending with no gaps.");
        }

        StructViewEntry view;
        view.viewIndex = record.viewIndex;
        for (std::size_t e = 0; e < kEntrantCount; ++e) {
            if (!FromCostV1(record.costs[e], view.result.costs[e])) {
                return fail("View " + std::to_string(v) + " has an invalid cost status for entrant " +
                            std::to_string(e) + ".");
            }
        }
        view.result.winner = record.winner;
        view.result.marginPct = record.marginPct;
        view.result.tieMask = record.tieMask;
        for (std::size_t g = 0; g < kGridVariantCount; ++g) {
            if (!FromCostV1(record.gridVariants[g], view.gridVariants[g])) {
                return fail("View " + std::to_string(v) + " has an invalid cost status for grid variant " +
                            std::to_string(g) + ".");
            }
        }
        ds.views.push_back(view);
    }

    if (cursor.Remaining() != 0) {
        return fail("Payload contains " + std::to_string(cursor.Remaining()) + " trailing unparsed bytes.");
    }

    out = std::move(ds);
    return true;
}

} // namespace nosp::spatial
