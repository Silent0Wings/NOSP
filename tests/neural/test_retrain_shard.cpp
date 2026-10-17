// online-retraining-trigger, plan Stage 2 Item 2: buffered live poses become a
// collector-labelled shard. Real bunny poses (`nosp_datagen --dump-poses`) are
// buffered (capacity enforced), flushed to a poses CSV, labelled by
// `nosp_datagen --poses` launched through ProcessLauncher, and the shard is
// re-checked byte for byte by `nosp_dataset_verify`.
//
//   nosp_retrain_shard_tests <nosp_datagen> <nosp_dataset_verify>

#include "nosp/neural/ProcessLauncher.hpp"
#include "nosp/neural/RetrainShard.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"

#include <chrono>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <thread>
#include <vector>

using nosp::neural::ProcessLauncher;
using nosp::neural::ProcessState;
using nosp::neural::RetrainSampleBuffer;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

/// Run a child to completion (polling, never blocking on the child) and return its exit code.
int RunChild(const std::filesystem::path& exe, const std::vector<std::string>& args,
             const std::filesystem::path& log) {
    ProcessLauncher p;
    if (!p.Launch(exe, args, log)) {
        std::fprintf(stderr, "launch failed: %s\n", p.LastError().c_str());
        return -1;
    }
    for (int i = 0; i < 12000 && p.Poll() == ProcessState::Running; ++i) {
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    return p.Poll() == ProcessState::Exited ? p.ExitCode() : -2;
}

std::string ReadText(const std::filesystem::path& p) {
    std::ifstream in(p, std::ios::binary);
    return { std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>() };
}

} // namespace

int main(int argc, char** argv) {
    if (argc != 3) {
        std::fprintf(stderr, "usage: nosp_retrain_shard_tests <nosp_datagen> <nosp_dataset_verify>\n");
        return 2;
    }
    const std::filesystem::path datagen = argv[1];
    const std::filesystem::path verify = argv[2];
    std::error_code ec;
    const std::filesystem::path dir = std::filesystem::temp_directory_path() / "nosp_retrain_shard";
    std::filesystem::remove_all(dir, ec);
    std::filesystem::create_directories(dir, ec);

    // Real bunny camera poses, standing in for sampled live views.
    const std::filesystem::path dumped = dir / "live_poses.csv";
    CHECK(RunChild(datagen, { "--dump-poses", dumped.string(), "--views", "10", "--seed", "1337" },
                   dir / "dump.log") == 0);
    std::vector<nosp::camera::OrbitPose> live;
    std::string err;
    CHECK(nosp::spatial::ReadPosesCsv(dumped, live, err));
    CHECK(live.size() == 10);

    // Capacity 8: two of the ten live views are dropped and counted.
    RetrainSampleBuffer buf(8);
    for (const auto& pose : live) buf.Add(pose);
    CHECK(buf.Size() == 8 && buf.Full() && buf.Dropped() == 2);

    const std::filesystem::path posesCsv = dir / "shard_0.poses.csv";
    CHECK(buf.Flush(posesCsv, "retrain shard 0 (test)", err));
    CHECK(buf.Size() == 0);
    std::string emptyErr;
    CHECK(!buf.Flush(dir / "empty.csv", "x", emptyErr) && !emptyErr.empty());

    // Label the shard with the collector, launched as a subprocess.
    const std::filesystem::path shard = dir / "shard_0.nospds";
    const int rc = RunChild(datagen, nosp::neural::ShardDatagenArgs(posesCsv, shard, 16), dir / "shard.log");
    CHECK(rc == 0);
    nosp::spatial::DatasetHeader hdr{};
    std::vector<nosp::spatial::DatasetRecord> recs;
    CHECK(nosp::spatial::DatasetFile::Read(shard, hdr, recs, &err));
    CHECK(recs.size() == 8);
    nosp::spatial::DatasetProvenance prov;
    CHECK(nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(shard), prov, &err));
    CHECK(prov.complete && prov.recordCount == 8);
    CHECK(prov.orbitPathKind == "poses_file");

    // The shard re-evaluates byte for byte (labels are the collector's own).
    const std::filesystem::path verifyLog = dir / "verify.log";
    CHECK(RunChild(verify, { "--dataset", shard.string() }, verifyLog) == 0);
    const std::string vtext = ReadText(verifyLog);
    CHECK(vtext.find("8 records, 8 MATCH, 0 MISMATCH") != std::string::npos);
    if (vtext.find("8 MATCH") == std::string::npos) std::fprintf(stderr, "%s\n", vtext.c_str());

    std::printf("retrain-shard: 10 live poses, capacity 8 (2 dropped), flushed, labelled by nosp_datagen --poses "
                "(exit %d), %zu records, provenance poses_file, verify 8/8 MATCH (%s)\n",
                rc, recs.size(), g_failures == 0 ? "PASS" : "FAIL");
    std::filesystem::remove_all(dir, ec);
    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
