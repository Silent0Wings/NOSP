#include "nosp/spatial/DatasetSchema.hpp"

#include <cstdio>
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

void TestStructSizes() {
    CHECK(sizeof(DatasetHeader) == 64);
    CHECK(sizeof(DatasetRecord) == 672);
    std::printf("test_struct_sizes: Header=64 bytes, Record=672 bytes (PASS)\n");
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
    }

    std::filesystem::remove(testFile);
    std::printf("test_write_read_roundtrip: 5 records round-trip bit-identical (PASS)\n");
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
    TestCorruptedPayloadRejection();
    TestInvalidMagicRejection();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
