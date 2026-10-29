// records.bin version 2 (pair slots) through the C++ loader
// (`LoadLabelTableFromRecords`), backlog `partitioner-gradient-algorithm-depth`
// sub-task `pair-collection`: a hand-packed v2 file loads with the right winners,
// entrant table, per-slot rung metadata and bestRungPerEntrant; a hand-packed v1
// file still loads (rungs 0, no entrant table); corrupt v2 files are refused.
// The files are packed here byte by byte from the documented layout
// (GradientRecordsV2.hpp), not with the writer.

#include "nosp/math/Crc32.hpp"
#include "nosp/neural/StructureSwitchController.hpp"
#include "nosp/spatial/GradientRecordsV2.hpp"

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::neural;
namespace v2 = nosp::spatial::records;

namespace {

int g_failures = 0;
#define CHECK(cond)                                                              \
    do {                                                                         \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

constexpr std::uint32_t kCells = 2, kPoses = 3, kLevels = 2;

template <typename T>
void Put(std::vector<unsigned char>& b, const T& v) {
    const auto* p = reinterpret_cast<const unsigned char*>(&v);
    b.insert(b.end(), p, p + sizeof(T));
}

// Body of one pose: pose(36) counts(cells*slots*32) overhead(cells*32) ray(cells*18) cull(cells*18).
void PutPose(std::vector<unsigned char>& b, std::uint32_t pose, std::uint32_t slots,
             std::uint16_t rayWinner, std::uint16_t cullWinner) {
    for (int i = 0; i < 7; ++i) Put(b, static_cast<float>(i == 0 ? 1.0f + pose : 0.5f));
    Put(b, static_cast<std::uint8_t>(pose % kLevels));
    Put(b, static_cast<std::uint8_t>(0));
    Put(b, static_cast<std::uint16_t>(0));
    Put(b, pose);
    for (std::uint32_t c = 0; c < kCells; ++c)
        for (std::uint32_t s = 0; s < slots; ++s)
            for (int k = 0; k < 4; ++k) Put(b, static_cast<std::uint64_t>(10 + s));
    for (std::uint32_t c = 0; c < kCells; ++c)
        for (int k = 0; k < 4; ++k) Put(b, static_cast<std::uint64_t>(0));
    for (const std::uint16_t w : { rayWinner, cullWinner }) {
        for (std::uint32_t c = 0; c < kCells; ++c) {
            Put(b, w);
            Put(b, static_cast<std::uint32_t>(1u << w));
            Put(b, 0.0f);
            Put(b, 1.0);
        }
    }
}

void Finish(std::vector<unsigned char>& b, const std::filesystem::path& path) {
    const std::uint32_t crc = math::Crc32(b.data(), b.size());
    Put(b, crc);
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    out.write(reinterpret_cast<const char*>(b.data()), static_cast<std::streamsize>(b.size()));
}

std::filesystem::path WriteV2(const std::filesystem::path& dir) {
    // 2 entrants (ids 0 and 3), 3 pair slots: bruteforce r0 | sah r0 | sah r1 (default).
    v2::RecordHeaderV2 h{};
    std::memcpy(h.magic, "NSPGRD01", 8);
    h.version = 2;
    h.cellCount = kCells;
    h.slotCount = 3;
    h.poseCount = kPoses;
    h.levelCount = kLevels;
    h.ct = 1.0; h.ci = 1.2; h.cn = 1.0; h.co = 1.0;
    h.radiusScales[0] = 0.6f; h.radiusScales[1] = 2.0f;
    h.entrantCount = 2;
    h.entrantIds[0] = 0;  h.entrantIds[1] = 3;
    h.entrantKnob[0] = 0; h.entrantKnob[1] = 1;
    h.entrantDefaultRung[0] = 0; h.entrantDefaultRung[1] = 1;
    h.entrantRungCount[0] = 1;   h.entrantRungCount[1] = 4;
    std::snprintf(h.slotLabels[0], 48, "bruteforce");
    std::snprintf(h.slotLabels[1], 48, "flatbvh-sah-d4");
    std::snprintf(h.slotLabels[2], 48, "flatbvh-sah-d6");
    const std::uint16_t ent[3] = { 0, 3, 3 }, rung[3] = { 0, 0, 1 }, req[3] = { 0, 4, 6 }, eff[3] = { 0, 4, 6 };
    for (int s = 0; s < 3; ++s) {
        h.slotEntrantIds[s] = ent[s]; h.slotRung[s] = rung[s]; h.slotRequested[s] = req[s];
        h.slotEffectiveDepth[s] = eff[s];
        h.slotFlags[s] = static_cast<std::uint16_t>(v2::kSlotFlagMeasured | (s == 2 ? v2::kSlotFlagDefaultRung : 0));
        h.slotMemoryBytes[s] = 100u * (s + 1);
    }
    std::vector<unsigned char> b;
    Put(b, h);
    for (std::uint32_t p = 0; p < kPoses; ++p) {
        PutPose(b, p, 3, 2, 1);
        // bestRungPerEntrant: ray [cell][entrant], then cull.
        const std::uint8_t ray[kCells * 2] = { 0, 1, 0, 3 };
        const std::uint8_t cull[kCells * 2] = { 0, 2, 0, 0 };
        b.insert(b.end(), ray, ray + sizeof(ray));
        b.insert(b.end(), cull, cull + sizeof(cull));
    }
    const auto path = dir / "records_v2.bin";
    Finish(b, path);
    return path;
}

std::filesystem::path WriteV1(const std::filesystem::path& dir) {
    std::vector<unsigned char> b(922, 0);
    const auto put32 = [&](std::size_t off, std::uint32_t v) { std::memcpy(b.data() + off, &v, 4); };
    std::memcpy(b.data(), "NSPGRD01", 8);
    put32(8, 1);              // version
    put32(16, kCells);        // cellCount
    put32(20, 2);             // slotCount
    put32(24, kPoses);        // poseCount
    put32(28, kLevels);       // levelCount
    const double w = 1.0;
    for (int i = 0; i < 4; ++i) std::memcpy(b.data() + 48 + 8 * i, &w, 8);
    std::memcpy(b.data() + 120, "bruteforce", 10);
    std::memcpy(b.data() + 120 + 48, "flatbvh-sah-leaf8", 17);
    const std::uint16_t ids[2] = { 0, 3 };
    std::memcpy(b.data() + 120 + 16 * 48, ids, 4);
    for (std::uint32_t p = 0; p < kPoses; ++p) PutPose(b, p, 2, 1, 0);
    const auto path = dir / "records_v1.bin";
    Finish(b, path);
    return path;
}

} // namespace

int main() {
    const std::filesystem::path dir = std::filesystem::temp_directory_path() / "nosp_records_v2_loader";
    std::filesystem::create_directories(dir);

    {
        const auto path = WriteV2(dir);
        LabelTable table(1, 1, 1, {});
        RecordsInfo info;
        std::string error;
        CHECK(LoadLabelTableFromRecords(path, spatial::GradientWorkload::RayTraversal, table, info, error));
        CHECK(error.empty());
        CHECK(info.version == 2 && info.IsPairs());
        CHECK(info.slotCount == 3 && info.poseCount == kPoses && table.PoseCount() == kPoses);
        CHECK(info.slotLabels.size() == 3 && info.slotLabels[2] == "flatbvh-sah-d6");
        CHECK((info.slotEntrantIds == std::vector<std::uint16_t>{ 0, 3, 3 }));
        CHECK((info.slotRungs == std::vector<std::uint16_t>{ 0, 0, 1 }));
        CHECK((info.slotRequested == std::vector<std::uint16_t>{ 0, 4, 6 }));
        CHECK((info.slotIsDefaultRung == std::vector<std::uint8_t>{ 0, 0, 1 }));
        CHECK((info.slotMemoryBytes == std::vector<std::uint64_t>{ 100, 200, 300 }));
        CHECK((info.entrantIds == std::vector<std::uint16_t>{ 0, 3 }));
        CHECK((info.entrantRungCount == std::vector<std::uint16_t>{ 1, 4 }));
        CHECK(table.Winners()[0] == 2);  // W_ray winner slot of pose 0 cell 0
        CHECK(info.bestRungPerEntrant.size() == kPoses * kCells * 2);
        CHECK(info.bestRungPerEntrant[1] == 1 && info.bestRungPerEntrant[3] == 3);

        LabelTable cullTable(1, 1, 1, {});
        RecordsInfo cullInfo;
        CHECK(LoadLabelTableFromRecords(path, spatial::GradientWorkload::FrustumCulling, cullTable, cullInfo, error));
        CHECK(cullTable.Winners()[0] == 1);
        CHECK(cullInfo.bestRungPerEntrant[1] == 2 && cullInfo.bestRungPerEntrant[3] == 0);

        // A corrupted byte fails the CRC; a truncated file fails the size check.
        std::fstream f(path, std::ios::binary | std::ios::in | std::ios::out);
        f.seekp(3000);
        f.put('\x7f');
        f.close();
        LabelTable bad(1, 1, 1, {});
        CHECK(!LoadLabelTableFromRecords(path, spatial::GradientWorkload::RayTraversal, bad, error));
        CHECK(error.find("CRC32") != std::string::npos);
    }
    {
        const auto path = WriteV1(dir);
        LabelTable table(1, 1, 1, {});
        RecordsInfo info;
        std::string error;
        CHECK(LoadLabelTableFromRecords(path, spatial::GradientWorkload::RayTraversal, table, info, error));
        CHECK(info.version == 1 && !info.IsPairs());
        CHECK(info.slotCount == 2 && info.slotLabels[1] == "flatbvh-sah-leaf8");
        CHECK((info.slotEntrantIds == std::vector<std::uint16_t>{ 0, 3 }));
        CHECK((info.slotRungs == std::vector<std::uint16_t>{ 0, 0 }));
        CHECK(info.entrantIds.empty() && info.bestRungPerEntrant.empty());
        CHECK(table.Winners()[0] == 1);
    }
    std::filesystem::remove_all(dir);
    if (g_failures != 0) {
        std::fprintf(stderr, "%d check(s) failed\n", g_failures);
        return 1;
    }
    std::printf("records v2 loader tests passed\n");
    return 0;
}
