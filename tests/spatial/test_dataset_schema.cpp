#include "nosp/spatial/DatasetSchema.hpp"

#include <cstddef>
#include <cstdio>
#include <fstream>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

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

// The three schema-v2 view-depth floats are pinned by OFFSET, not just by
// total size: the Python reader mirrors this layout field by field, so an
// accidental reorder inside the 684 bytes (which a size check alone cannot
// see) would silently swap two columns of the training data.
constexpr std::size_t kCostVectorOffset = 60;
constexpr std::size_t kViewDepthTOffset = kCostVectorOffset + kCandidateCount * sizeof(float);
static_assert(kViewDepthTOffset == 672, "costVector must end at byte 672 in schema v2.");

void TestStructSizes() {
    CHECK(sizeof(DatasetHeader) == 64);
    CHECK(sizeof(DatasetRecord) == 684);
    CHECK(kDatasetSchemaVersion == 2);
    CHECK(kCandidateCount == 153);

    CHECK(offsetof(DatasetRecord, costVector) == kCostVectorOffset);
    CHECK(offsetof(DatasetRecord, viewDepthBestT) == kViewDepthTOffset);
    CHECK(offsetof(DatasetRecord, viewDepthBestDistance) == kViewDepthTOffset + 4);
    CHECK(offsetof(DatasetRecord, viewDepthHeadroomPct) == kViewDepthTOffset + 8);

    std::printf("test_struct_sizes: Header=64 bytes, Record=684 bytes, view-depth floats at "
                "672/676/680 (PASS)\n");
}

void TestWriteAndReadRoundTrip() {
    const std::filesystem::path testFile = "test_dataset_fixture.bin";

    std::vector<DatasetRecord> records(5);
    for (std::size_t i = 0; i < records.size(); ++i) {
        auto& r = records[i];
        r.pose.posX = 1.0f + static_cast<float>(i);
        r.pose.posY = 2.0f;
        r.pose.posZ = 3.0f;
        r.pose.rotW = 1.0f;
        r.pose.rotX = 0.0f;
        r.pose.rotY = 0.0f;
        r.pose.rotZ = 0.0f;
        r.pose.fov = 60.0f;
        r.pose.viewpointId = static_cast<std::uint32_t>(i);

        r.bestAxis = static_cast<std::uint32_t>(i % 3);
        r.bestT = 0.1f * static_cast<float>(i);
        r.bestCost = 100.0f + static_cast<float>(i);
        r.sahCost = 150.0f;
        r.headroomPct = 33.33f;
        r.nearTie = (i % 2 == 0) ? 1 : 0;

        for (std::size_t k = 0; k < kCandidateCount; ++k) {
            r.costVector[k] = static_cast<float>(i * 1000 + k);
        }

        // Distinct, non-default values per record: a round-trip that silently
        // dropped the v2 tail would still pass if these stayed at the defaults.
        r.viewDepthBestT = 0.05f + 0.1f * static_cast<float>(i);
        r.viewDepthBestDistance = 3.5f + static_cast<float>(i);
        r.viewDepthHeadroomPct = 12.5f * static_cast<float>(i + 1);
    }

    CHECK(DatasetFile::Write(testFile, records, 1.0f, 1.2f));

    DatasetHeader headerRead{};
    std::vector<DatasetRecord> recordsRead;
    std::string errorMsg;
    CHECK(DatasetFile::Read(testFile, headerRead, recordsRead, &errorMsg));
    CHECK(errorMsg.empty());

    CHECK(headerRead.recordCount == 5);
    CHECK(headerRead.recordSize == sizeof(DatasetRecord));
    CHECK(headerRead.version == kDatasetSchemaVersion);
    CHECK(headerRead.candidateCount == 153);
    CHECK(recordsRead.size() == 5);

    for (std::size_t i = 0; i < records.size(); ++i) {
        CHECK(recordsRead[i].pose.viewpointId == records[i].pose.viewpointId);
        CHECK(recordsRead[i].pose.posX == records[i].pose.posX);
        CHECK(recordsRead[i].bestAxis == records[i].bestAxis);
        CHECK(recordsRead[i].bestT == records[i].bestT);
        CHECK(recordsRead[i].bestCost == records[i].bestCost);
        CHECK(recordsRead[i].nearTie == records[i].nearTie);
        CHECK(recordsRead[i].costVector[0] == records[i].costVector[0]);
        CHECK(recordsRead[i].costVector[152] == records[i].costVector[152]);
        CHECK(recordsRead[i].viewDepthBestT == records[i].viewDepthBestT);
        CHECK(recordsRead[i].viewDepthBestDistance == records[i].viewDepthBestDistance);
        CHECK(recordsRead[i].viewDepthHeadroomPct == records[i].viewDepthHeadroomPct);
    }

    std::filesystem::remove(testFile);
    std::printf("test_write_read_roundtrip: 5 records round-trip bit-identical, including the "
                "3 view-depth floats (PASS)\n");
}

/// A v1 payload must be refused loudly. Reinterpreting it would either misalign
/// every record (672 vs 684 bytes) or invent a view-depth label, so the reader
/// has to name both versions and tell the caller to regenerate.
void TestVersion1Rejection() {
    const std::filesystem::path testFile = "test_version1.bin";

    std::vector<DatasetRecord> records(2);
    records[0].viewDepthBestT = 0.4f;
    records[1].viewDepthBestT = 0.6f;
    CHECK(DatasetFile::Write(testFile, records));

    // Downgrade the version field in place: magic occupies bytes 0..7, so the
    // uint16 version sits at offset 8. The payload CRC does not cover the
    // header, which is what lets this file reach the version check at all.
    {
        std::fstream file(testFile, std::ios::in | std::ios::out | std::ios::binary);
        const std::uint16_t v1 = 1;
        file.seekp(8);
        file.write(reinterpret_cast<const char*>(&v1), sizeof(v1));
        file.flush();
        CHECK(file.good());
    }

    DatasetHeader headerRead{};
    std::vector<DatasetRecord> recordsRead;
    std::string errorMsg;
    const bool success = DatasetFile::Read(testFile, headerRead, recordsRead, &errorMsg);
    CHECK(!success);
    CHECK(recordsRead.empty());
    // Names the found and the expected version...
    CHECK(errorMsg.find("1 (found)") != std::string::npos);
    CHECK(errorMsg.find("2 (expected") != std::string::npos);
    // ...and states the remedy rather than leaving the caller guessing.
    CHECK(errorMsg.find("regenerate") != std::string::npos);
    std::printf("test_version1_rejection: v1 file rejected with \"%s\" (PASS)\n", errorMsg.c_str());

    std::filesystem::remove(testFile);
}

void TestCorruptedPayloadRejection() {
    const std::filesystem::path testFile = "test_corrupted.bin";

    std::vector<DatasetRecord> records(2);
    records[0].bestCost = 42.0f;
    records[1].bestCost = 84.0f;
    CHECK(DatasetFile::Write(testFile, records));

    // Corrupt one byte in the payload
    {
        std::fstream file(testFile, std::ios::in | std::ios::out | std::ios::binary);
        file.seekp(sizeof(DatasetHeader) + 10);
        char badByte = 'X';
        file.write(&badByte, 1);
    }

    DatasetHeader headerRead{};
    std::vector<DatasetRecord> recordsRead;
    std::string errorMsg;
    bool success = DatasetFile::Read(testFile, headerRead, recordsRead, &errorMsg);
    CHECK(!success);
    CHECK(!errorMsg.empty());
    CHECK(errorMsg.find("CRC32") != std::string::npos);

    std::filesystem::remove(testFile);
    std::printf("test_corrupted_payload_rejection: CRC mismatch detected and rejected (PASS)\n");
}

void TestInvalidMagicRejection() {
    const std::filesystem::path testFile = "test_bad_magic.bin";

    std::vector<DatasetRecord> records(1);
    CHECK(DatasetFile::Write(testFile, records));

    // Corrupt magic identifier
    {
        std::fstream file(testFile, std::ios::in | std::ios::out | std::ios::binary);
        file.seekp(0);
        char badMagic[8] = { 'B', 'A', 'D', 'M', 'A', 'G', 'I', 'C' };
        file.write(badMagic, 8);
    }

    DatasetHeader headerRead{};
    std::vector<DatasetRecord> recordsRead;
    std::string errorMsg;
    bool success = DatasetFile::Read(testFile, headerRead, recordsRead, &errorMsg);
    CHECK(!success);
    CHECK(errorMsg.find("magic") != std::string::npos);

    std::filesystem::remove(testFile);
    std::printf("test_invalid_magic_rejection: bad magic rejected (PASS)\n");
}

} // namespace

int main() {
    std::printf("Running dataset-schema-contract tests...\n");
    TestStructSizes();
    TestWriteAndReadRoundTrip();
    TestVersion1Rejection();
    TestCorruptedPayloadRejection();
    TestInvalidMagicRejection();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
