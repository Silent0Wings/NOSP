// Round-trip tests for nosp::camera::PoseSerializer (spec:
// .ignore/implementation/plan_pose_serializer.md section 3).
//
// Done-when: round-trips are bit-exact for 4,096 poses in all three formats;
// binary throughput > 1,000,000 poses/second; truncated binary rejected.

#include "nosp/camera/PoseSerializer.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "../PerfHarness.hpp"

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <vector>

using nosp::camera::OrbitParams;
using nosp::camera::OrbitRig;
using nosp::camera::PoseSerializer;

namespace {

namespace fs = std::filesystem;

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

/// Delete a test artifact unless NOSP_KEEP_TEST_FILES is set (used by the
/// Python-importer acceptance check in plan section 3).
void Cleanup(const fs::path& p) {
    const char* keep = std::getenv("NOSP_KEEP_TEST_FILES");
    if (keep && keep[0] == '1') {
        std::printf("kept: %s\n", p.string().c_str());
        return;
    }
    fs::remove(p);
}

/// Bit-exact record comparison (padding is deterministic: both come from
/// value-initialized records, but compare fields to be explicit).
bool SameRecord(const nosp::CameraPoseRecord& a, const nosp::CameraPoseRecord& b) {
    return a.posX == b.posX && a.posY == b.posY && a.posZ == b.posZ &&
           a.rotW == b.rotW && a.rotX == b.rotX && a.rotY == b.rotY &&
           a.rotZ == b.rotZ && a.fov == b.fov && a.viewpointId == b.viewpointId;
}

std::vector<nosp::CameraPoseRecord> MakePoses(int n) {
    // Real poses from the orbit generator, converted to records: position +
    // a stand-in quaternion identity + fov + id. Exercises realistic values.
    OrbitParams p;
    p.count = n;
    const auto poses = OrbitRig::Generate(
        BoundingBox{ Vector3{ -1.0f, -0.5f, -1.5f }, Vector3{ 1.0f, 0.5f, 1.5f } }, p);

    std::vector<nosp::CameraPoseRecord> records;
    records.reserve(poses.size());
    for (const auto& op : poses) {
        nosp::CameraPoseRecord r{};
        r.posX = op.position.x;
        r.posY = op.position.y;
        r.posZ = op.position.z;
        r.rotW = 1.0f;
        r.rotX = 0.0f;
        r.rotY = 0.0f;
        r.rotZ = 0.0f;
        r.fov = op.camera.fovy;
        r.viewpointId = static_cast<std::uint32_t>(op.index);
        records.push_back(r);
    }
    return records;
}

void TestBinaryRoundTrip(int n) {
    const auto in = MakePoses(n);
    const fs::path path = fs::temp_directory_path() / "nosp_pose_rt.bin";

    CHECK(PoseSerializer::WriteBinary(path, in));
    std::vector<nosp::CameraPoseRecord> out;
    CHECK(PoseSerializer::ReadBinary(path, out));
    CHECK(out.size() == in.size());
    for (size_t i = 0; i < in.size() && i < out.size(); ++i) {
        CHECK(SameRecord(in[i], out[i]));
    }
    Cleanup(path);
}

void TestCsvRoundTrip(int n) {
    const auto in = MakePoses(n);
    const fs::path path = fs::temp_directory_path() / "nosp_pose_rt.csv";

    CHECK(PoseSerializer::WriteCsv(path, in));
    std::vector<nosp::CameraPoseRecord> out;
    CHECK(PoseSerializer::ReadCsv(path, out));
    CHECK(out.size() == in.size());
    for (size_t i = 0; i < in.size() && i < out.size(); ++i) {
        CHECK(SameRecord(in[i], out[i]));
    }
    Cleanup(path);
}

void TestJsonRoundTrip(int n) {
    const auto in = MakePoses(n);
    const fs::path path = fs::temp_directory_path() / "nosp_pose_rt.json";
    const BoundingBox bounds{ Vector3{ -1.0f, -0.5f, -1.5f }, Vector3{ 1.0f, 0.5f, 1.5f } };

    CHECK(PoseSerializer::WriteJson(path, in, bounds));
    std::vector<nosp::CameraPoseRecord> out;
    CHECK(PoseSerializer::ReadJson(path, out));
    CHECK(out.size() == in.size());
    for (size_t i = 0; i < in.size() && i < out.size(); ++i) {
        CHECK(SameRecord(in[i], out[i]));
    }
    Cleanup(path);
}

void TestTruncatedRejected() {
    const auto in = MakePoses(16);
    const fs::path path = fs::temp_directory_path() / "nosp_pose_trunc.bin";

    CHECK(PoseSerializer::WriteBinary(path, in));

    // Chop 10 bytes off the payload: count no longer matches file size.
    {
        std::ifstream f(path, std::ios::binary);
        std::vector<char> bytes((std::istreambuf_iterator<char>(f)),
                                std::istreambuf_iterator<char>());
        f.close();
        bytes.resize(bytes.size() - 10);
        std::ofstream g(path, std::ios::binary | std::ios::trunc);
        g.write(bytes.data(), std::streamsize(bytes.size()));
    }

    std::vector<nosp::CameraPoseRecord> out;
    CHECK(!PoseSerializer::ReadBinary(path, out)); // rejected
    CHECK(out.empty());                            // untouched

    // Foreign file (bad magic) rejected.
    {
        std::ofstream g(path, std::ios::binary | std::ios::trunc);
        const char junk[64] = { 0 };
        g.write(junk, sizeof(junk));
    }
    CHECK(!PoseSerializer::ReadBinary(path, out));

    // Truncated header (< 16 bytes) rejected.
    {
        std::ofstream g(path, std::ios::binary | std::ios::trunc);
        g.write("NOSPPOSE", 8);
    }
    CHECK(!PoseSerializer::ReadBinary(path, out));

    Cleanup(path);
}

void TestCsvMalformedRejected() {
    const fs::path path = fs::temp_directory_path() / "nosp_pose_bad.csv";

    // Wrong header rejected.
    {
        std::ofstream g(path);
        g << "a,b,c\n1,2,3\n";
    }
    std::vector<nosp::CameraPoseRecord> out;
    CHECK(!PoseSerializer::ReadCsv(path, out));

    // Wrong field count rejected.
    {
        std::ofstream g(path);
        g << "id,pos_x,pos_y,pos_z,rot_w,rot_x,rot_y,rot_z,fov\n";
        g << "1,2,3\n";
    }
    CHECK(!PoseSerializer::ReadCsv(path, out));

    // Non-numeric field rejected.
    {
        std::ofstream g(path);
        g << "id,pos_x,pos_y,pos_z,rot_w,rot_x,rot_y,rot_z,fov\n";
        g << "1,2,3,4,5,6,7,8,zzz\n";
    }
    CHECK(!PoseSerializer::ReadCsv(path, out));

    Cleanup(path);
}

void TestJsonMalformedRejected() {
    const fs::path path = fs::temp_directory_path() / "nosp_pose_bad.json";
    std::vector<nosp::CameraPoseRecord> out;

    {
        std::ofstream g(path);
        g << "{ not json";
    }
    CHECK(!PoseSerializer::ReadJson(path, out));

    {
        std::ofstream g(path);
        g << R"({"version":1,"count":0})"; // no poses array
    }
    CHECK(!PoseSerializer::ReadJson(path, out));

    Cleanup(path);
}

// perf-budget-tests-serial: throughput floors are asserted only under --perf
// (pose_serializer_perf, LABELS perf, RUN_SERIAL); see tests/PerfHarness.hpp.
bool g_perf = false;
// Formula floors (PerfHarness.hpp), 20 serial --perf runs on 2026-10-15, AC power:
//   write best-of-5 min/median/max 1.10e7 / 1.24e7 / 1.31e7 poses/s -> 1.098e7 / 3 -> 3.6e6
//   read  best-of-5 min/median/max 9.79e6 / 1.08e7 / 1.14e7 poses/s -> 9.79e6 / 3 -> 3.2e6
constexpr double kWriteFloorPosesPerSec = 3600000.0;
constexpr double kReadFloorPosesPerSec = 3200000.0;

void TestThroughput() {
    const int n = 200000;
    const auto in = MakePoses(n);
    const fs::path path = fs::temp_directory_path() / "nosp_pose_perf.bin";
    const int runs = g_perf ? nosp::test::kPerfRuns : 1;

    bool wrote = true;
    const double writeMs = nosp::test::BestOfMs(runs, [&] { wrote = wrote && PoseSerializer::WriteBinary(path, in); });
    CHECK(wrote);
    const double rate = double(n) / (writeMs / 1000.0);

    // Read throughput too (same requirement applies to ingestion).
    std::vector<nosp::CameraPoseRecord> out;
    bool read = true;
    const double readMs = nosp::test::BestOfMs(runs, [&] { read = read && PoseSerializer::ReadBinary(path, out); });
    CHECK(read);
    CHECK(out.size() == static_cast<std::size_t>(n));
    const double readRate = double(n) / (readMs / 1000.0);

    std::printf("throughput%s: write %.0f poses/s, read %.0f poses/s (floors %.0f / %.0f, asserted only under --perf)\n",
                g_perf ? " [best of 5]" : " [informational]", rate, readRate,
                kWriteFloorPosesPerSec, kReadFloorPosesPerSec);
    if (g_perf) {
        CHECK(rate > kWriteFloorPosesPerSec);
        CHECK(readRate > kReadFloorPosesPerSec);
    }

    Cleanup(path);
}

} // namespace

int main(int argc, char** argv) {
    g_perf = nosp::test::HasPerfFlag(argc, argv);
    if (g_perf) {
        // pose_serializer_perf: timed section only (serial, LABELS perf).
        TestThroughput();
        std::printf("%s: %d checks, %d failures (perf mode)\n", g_failures ? "FAILED" : "PASS", g_checks, g_failures);
        return g_failures == 0 ? 0 : 1;
    }
    // Spec done-when: 4,096 poses round-trip bit-exactly in all 3 formats.
    TestBinaryRoundTrip(4096);
    TestCsvRoundTrip(4096);
    TestJsonRoundTrip(4096);

    // Edge: empty payload is a valid container.
    {
        const fs::path path = fs::temp_directory_path() / "nosp_pose_empty.bin";
        const std::vector<nosp::CameraPoseRecord> none;
        CHECK(PoseSerializer::WriteBinary(path, none));
        std::vector<nosp::CameraPoseRecord> out;
        CHECK(PoseSerializer::ReadBinary(path, out));
        CHECK(out.empty());
        fs::remove(path);
    }

    TestTruncatedRejected();
    TestCsvMalformedRejected();
    TestJsonMalformedRejected();
    TestThroughput();

    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks\n", g_failures, g_checks);
    return 1;
}
