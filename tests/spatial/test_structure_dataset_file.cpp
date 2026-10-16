// Verification for the `.nospstruct` sidecar writer and reader
// (include/nosp/spatial/StructureDatasetSchema.hpp).
//
// WHAT THIS FILE GATES
//
//   * `struct_crc32_check_value`   — StructCrc32("123456789") == 0xCBF43926
//                                    (IEEE / zlib, the value Python zlib.crc32 gives).
//   * `struct_round_trip`          — every header, entrant, grid and view field
//                                    survives Write then Read.
//   * `struct_double_write_bytes`  — two writes of the same dataset are byte-identical.
//   * `struct_read_rejects`        — bad magic, bad version, bad CRC (one payload byte
//                                    flipped), truncation, trailing bytes and an
//                                    unknown entrant id each make Read return false
//                                    with a non-empty reason.
//   * `struct_write_rejects_gap`   — a view index gap is refused and no file appears.
//
// NO MESH IS NEEDED. Fixtures are built by hand. Temp files live in a unique
// directory under std::filesystem::temp_directory_path() and are removed at exit.
//
// STYLE. Same as tests/spatial/test_counted_tree.cpp: a plain `CHECK` macro
// counting into `g_failures`, `main` returning non-zero when anything failed.

#include "nosp/spatial/StructureDatasetSchema.hpp"
#include "nosp/spatial/StructureExporters.hpp"

#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <span>
#include <string>
#include <system_error>
#include <vector>

namespace fs = std::filesystem;
using nosp::spatial::EntrantCost;
using nosp::spatial::ExportStatus;
using nosp::spatial::StructCrc32;
using nosp::spatial::StructEntrantRow;
using nosp::spatial::StructFileHeader;
using nosp::spatial::StructureDataset;
using nosp::spatial::StructureDatasetFile;
using nosp::spatial::StructViewEntry;
using nosp::spatial::kEntrantCount;
using nosp::spatial::kGridVariantCount;

namespace {

// ---------------------------------------------------------------------------

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

// ---------------------------------------------------------------------------

/// A dataset with 11 entrant rows (mixed statuses, reasons on the non-Ok ones),
/// 6 grid cell sizes and 3 views whose costs and grid variants vary.
StructureDataset MakeDataset() {
    StructureDataset ds;
    ds.header.raysPerView = 4096;
    ds.header.triangleCount = 12;
    ds.header.traversalCost = 1.0f;
    ds.header.intersectionCost = 1.2f;
    ds.header.meshFingerprint = 0xDEADBEEFu;

    for (std::size_t id = 0; id < kEntrantCount; ++id) {
        StructEntrantRow row;
        row.id = static_cast<std::uint16_t>(id);
        row.name = std::string(nosp::spatial::EntrantName(row.id));
        row.configString = "bucket=8 depth=12 bins=16";
        row.status = ExportStatus::Ok;
        if (id == 4) {
            row.status = ExportStatus::Uncounted;
            row.reason = "attcs/OrthoTree parks stucked boxes on INTERNAL nodes";
            row.configString.clear();
        } else if (id == 10) {
            row.status = ExportStatus::NotApplicable;
            row.reason = "2-D; NotApplicable for both 3-D workloads";
            row.configString.clear();
        }
        ds.entrants.push_back(row);
    }

    const std::array<float, kGridVariantCount> cellSizes = { 0.5f, 0.75f, 1.0f, 1.5f, 2.0f, 1.25f };
    ds.gridVariantCellSizes = cellSizes;

    for (std::uint32_t v = 0; v < 3; ++v) {
        StructViewEntry view;
        view.viewIndex = v;
        for (std::size_t e = 0; e < kEntrantCount; ++e) {
            EntrantCost& cost = view.result.costs[e];
            cost.status = ds.entrants[e].status;
            if (cost.status == ExportStatus::Ok) {
                cost.nodeTests = 100 + 10 * e + v;
                cost.triTests = 40 + e + 2 * v;
                cost.composite = static_cast<double>(cost.nodeTests) + 1.2 * static_cast<double>(cost.triTests);
            }
        }
        // Winner is entrant 1 on view 0 and 2, entrant 3 on view 1.
        view.result.winner = static_cast<std::uint16_t>(v == 1 ? 3 : 1);
        view.result.marginPct = 3.5f + static_cast<float>(v);
        view.result.tieMask = 1u << view.result.winner;
        if (v == 2) {
            view.result.tieMask |= 1u << 5;
        }
        for (std::size_t g = 0; g < kGridVariantCount; ++g) {
            EntrantCost& grid = view.gridVariants[g];
            grid.status = ExportStatus::Ok;
            grid.nodeTests = 200 + 7 * g + v;
            grid.triTests = 60 + g + v;
            grid.composite = static_cast<double>(grid.nodeTests) + 1.2 * static_cast<double>(grid.triTests);
        }
        ds.views.push_back(view);
    }
    return ds;
}

bool SameCost(const EntrantCost& a, const EntrantCost& b) {
    return a.nodeTests == b.nodeTests && a.triTests == b.triTests && a.composite == b.composite &&
           a.status == b.status;
}

fs::path MakeTempDir() {
    const auto stamp = std::chrono::steady_clock::now().time_since_epoch().count();
    fs::path dir = fs::temp_directory_path() / ("nosp_struct_test_" + std::to_string(stamp));
    std::error_code ec;
    fs::create_directories(dir, ec);
    return dir;
}

std::vector<std::uint8_t> ReadBytes(const fs::path& path) {
    std::ifstream is(path, std::ios::binary);
    return std::vector<std::uint8_t>((std::istreambuf_iterator<char>(is)), std::istreambuf_iterator<char>());
}

void WriteBytes(const fs::path& path, const std::vector<std::uint8_t>& bytes) {
    std::ofstream os(path, std::ios::binary | std::ios::trunc);
    os.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
}

/// Recompute the payload CRC over everything after the 48-byte header and store it
/// in the header, so a test can damage the payload structurally and still pass the CRC.
void PatchCrc(std::vector<std::uint8_t>& bytes) {
    const std::size_t headerSize = sizeof(StructFileHeader);
    const std::uint32_t crc =
        StructCrc32(std::span<const std::uint8_t>(bytes.data() + headerSize, bytes.size() - headerSize));
    std::memcpy(bytes.data() + offsetof(StructFileHeader, payloadCrc32), &crc, sizeof(crc));
}

/// Writes MakeDataset() to \p name under \p dir and returns the path.
fs::path WriteFixture(const fs::path& dir, const std::string& name) {
    const fs::path file = dir / name;
    std::string why;
    CHECK(StructureDatasetFile::Write(file, MakeDataset(), &why));
    return file;
}

// ---------------------------------------------------------------------------

void TestCrc32CheckValue() {
    const std::string digits = "123456789";
    const auto* data = reinterpret_cast<const std::uint8_t*>(digits.data());
    CHECK(StructCrc32(std::span<const std::uint8_t>(data, digits.size())) == 0xCBF43926u);
    CHECK(StructCrc32(std::span<const std::uint8_t>()) == 0u);
}

void TestRoundTrip(const fs::path& dir) {
    const StructureDataset in = MakeDataset();
    const fs::path file = dir / "roundtrip.nospstruct";
    std::string why;
    CHECK(StructureDatasetFile::Write(file, in, &why));

    StructureDataset out;
    CHECK(StructureDatasetFile::Read(file, out, &why));

    const StructFileHeader h = out.header;
    CHECK(h.version == nosp::spatial::kStructVersion);
    CHECK(h.entrantCount == kEntrantCount);
    CHECK(h.gridVariantCount == kGridVariantCount);
    CHECK(h.viewCount == 3);
    CHECK(h.raysPerView == 4096);
    CHECK(h.triangleCount == 12);
    CHECK(h.traversalCost == 1.0f);
    CHECK(h.intersectionCost == 1.2f);
    CHECK(h.meshFingerprint == 0xDEADBEEFu);

    CHECK(out.entrants.size() == kEntrantCount);
    for (std::size_t i = 0; i < out.entrants.size() && i < in.entrants.size(); ++i) {
        CHECK(out.entrants[i].id == in.entrants[i].id);
        CHECK(out.entrants[i].status == in.entrants[i].status);
        CHECK(out.entrants[i].name == in.entrants[i].name);
        CHECK(out.entrants[i].configString == in.entrants[i].configString);
        CHECK(out.entrants[i].reason == in.entrants[i].reason);
    }
    CHECK(out.entrants[4].status == ExportStatus::Uncounted);
    CHECK(!out.entrants[4].reason.empty());
    CHECK(out.entrants[10].status == ExportStatus::NotApplicable);

    for (std::size_t g = 0; g < kGridVariantCount; ++g) {
        CHECK(out.gridVariantCellSizes[g] == in.gridVariantCellSizes[g]);
    }

    CHECK(out.views.size() == in.views.size());
    for (std::size_t v = 0; v < out.views.size() && v < in.views.size(); ++v) {
        const StructViewEntry& a = in.views[v];
        const StructViewEntry& b = out.views[v];
        CHECK(b.viewIndex == a.viewIndex);
        CHECK(b.result.winner == a.result.winner);
        CHECK(b.result.marginPct == a.result.marginPct);
        CHECK(b.result.tieMask == a.result.tieMask);
        for (std::size_t e = 0; e < kEntrantCount; ++e) {
            CHECK(SameCost(a.result.costs[e], b.result.costs[e]));
        }
        for (std::size_t g = 0; g < kGridVariantCount; ++g) {
            CHECK(SameCost(a.gridVariants[g], b.gridVariants[g]));
        }
    }
}

void TestDoubleWriteIsByteIdentical(const fs::path& dir) {
    const StructureDataset ds = MakeDataset();
    const fs::path a = dir / "double_a.nospstruct";
    const fs::path b = dir / "double_b.nospstruct";
    std::string why;
    CHECK(StructureDatasetFile::Write(a, ds, &why));
    CHECK(StructureDatasetFile::Write(b, ds, &why));
    CHECK(ReadBytes(a) == ReadBytes(b));
    CHECK(!ReadBytes(a).empty());
}

void TestReadRejectsBadMagic(const fs::path& dir) {
    const fs::path good = WriteFixture(dir, "magic_src.nospstruct");
    std::vector<std::uint8_t> bytes = ReadBytes(good);
    bytes[0] = static_cast<std::uint8_t>(bytes[0] ^ 0xFFu);
    const fs::path bad = dir / "magic_bad.nospstruct";
    WriteBytes(bad, bytes);

    StructureDataset out;
    std::string why;
    CHECK(!StructureDatasetFile::Read(bad, out, &why));
    CHECK(!why.empty());
    CHECK(why.find("magic") != std::string::npos);
}

void TestReadRejectsBadVersion(const fs::path& dir) {
    const fs::path good = WriteFixture(dir, "version_src.nospstruct");
    std::vector<std::uint8_t> bytes = ReadBytes(good);
    bytes[8] = 2; // version u32 lives at offset 8
    const fs::path bad = dir / "version_bad.nospstruct";
    WriteBytes(bad, bytes);

    StructureDataset out;
    std::string why;
    CHECK(!StructureDatasetFile::Read(bad, out, &why));
    CHECK(!why.empty());
}

void TestReadRejectsBadCrc(const fs::path& dir) {
    const fs::path good = WriteFixture(dir, "crc_src.nospstruct");
    std::vector<std::uint8_t> bytes = ReadBytes(good);
    CHECK(bytes.size() > sizeof(StructFileHeader) + 1);
    // Flip one byte in the last view record; no CRC patch, so the CRC must catch it.
    bytes.back() = static_cast<std::uint8_t>(bytes.back() ^ 0x01u);
    const fs::path bad = dir / "crc_bad.nospstruct";
    WriteBytes(bad, bytes);

    StructureDataset out;
    std::string why;
    CHECK(!StructureDatasetFile::Read(bad, out, &why));
    CHECK(!why.empty());
    CHECK(why.find("crc") != std::string::npos);
}

void TestReadRejectsTruncated(const fs::path& dir) {
    const fs::path good = WriteFixture(dir, "trunc_src.nospstruct");
    std::vector<std::uint8_t> bytes = ReadBytes(good);

    const fs::path cut = dir / "trunc_cut.nospstruct";
    std::vector<std::uint8_t> oneShort = bytes;
    oneShort.pop_back();
    WriteBytes(cut, oneShort);
    StructureDataset out;
    std::string why;
    CHECK(!StructureDatasetFile::Read(cut, out, &why));
    CHECK(!why.empty());

    const fs::path headerOnly = dir / "trunc_header.nospstruct";
    std::vector<std::uint8_t> tiny(bytes.begin(), bytes.begin() + 10);
    WriteBytes(headerOnly, tiny);
    why.clear();
    CHECK(!StructureDatasetFile::Read(headerOnly, out, &why));
    CHECK(!why.empty());
}

void TestReadRejectsTrailingBytes(const fs::path& dir) {
    const fs::path good = WriteFixture(dir, "trail_src.nospstruct");
    std::vector<std::uint8_t> bytes = ReadBytes(good);
    bytes.push_back(0x00);
    PatchCrc(bytes); // CRC is valid, so only the trailing-bytes rule can reject it
    const fs::path bad = dir / "trail_bad.nospstruct";
    WriteBytes(bad, bytes);

    StructureDataset out;
    std::string why;
    CHECK(!StructureDatasetFile::Read(bad, out, &why));
    CHECK(!why.empty());
    CHECK(why.find("trailing") != std::string::npos);
}

void TestReadRejectsUnknownEntrant(const fs::path& dir) {
    const fs::path good = WriteFixture(dir, "entrant_src.nospstruct");
    std::vector<std::uint8_t> bytes = ReadBytes(good);
    // First entrant row starts right after the header; its id is the first u16.
    const std::size_t idOffset = sizeof(StructFileHeader);
    bytes[idOffset] = static_cast<std::uint8_t>(kEntrantCount); // id 11, low byte
    bytes[idOffset + 1] = 0;
    PatchCrc(bytes);
    const fs::path bad = dir / "entrant_bad.nospstruct";
    WriteBytes(bad, bytes);

    StructureDataset out;
    std::string why;
    CHECK(!StructureDatasetFile::Read(bad, out, &why));
    CHECK(!why.empty());
    CHECK(why.find("unknown entrant") != std::string::npos);
}

void TestReadRejectsOutOfOrderEntrant(const fs::path& dir) {
    const fs::path good = WriteFixture(dir, "order_src.nospstruct");
    std::vector<std::uint8_t> bytes = ReadBytes(good);
    bytes[sizeof(StructFileHeader)] = 1; // row 0 claims id 1
    PatchCrc(bytes);
    const fs::path bad = dir / "order_bad.nospstruct";
    WriteBytes(bad, bytes);

    StructureDataset out;
    std::string why;
    CHECK(!StructureDatasetFile::Read(bad, out, &why));
    CHECK(!why.empty());
}

void TestWriteRefusesViewGap(const fs::path& dir) {
    StructureDataset ds = MakeDataset();
    ds.views[2].viewIndex = 3; // indices become 0, 1, 3
    const fs::path file = dir / "gap.nospstruct";
    std::string why;
    CHECK(!StructureDatasetFile::Write(file, ds, &why));
    CHECK(!why.empty());
    CHECK(!fs::exists(file));
}

} // namespace

int main() {
    const fs::path dir = MakeTempDir();

    TestCrc32CheckValue();
    TestRoundTrip(dir);
    TestDoubleWriteIsByteIdentical(dir);
    TestReadRejectsBadMagic(dir);
    TestReadRejectsBadVersion(dir);
    TestReadRejectsBadCrc(dir);
    TestReadRejectsTruncated(dir);
    TestReadRejectsTrailingBytes(dir);
    TestReadRejectsUnknownEntrant(dir);
    TestReadRejectsOutOfOrderEntrant(dir);
    TestWriteRefusesViewGap(dir);

    std::error_code ec;
    fs::remove_all(dir, ec);

    std::printf("structure dataset file: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
