// knn-active-labelling, sub-task knn-active-label-tool: black-box tests for the
// `nosp_knn_active_label` tool (src/tools/KnnActiveLabelMain.cpp). The tool
// re-labels a chosen id list of a pool dataset with the collector's own per-pose
// path, so an honest pool re-evaluates byte for byte. This file covers the tool
// only; the PoseKnnIndex tests will be added to it later.
//
// The tool is exercised through its frozen CLI contract:
//   nosp_knn_active_label --pool P --ids IDS --out OUT [--mesh OBJ] [--threads N]
//                         [--require-pool-match]
// Exit codes: 0 written, 1 written with --require-pool-match and mismatches,
// 2 mesh problem, 3 usage / I/O / bad ids.
//
//   nosp_knn_active_selection_tests <nosp_datagen> <nosp_knn_active_label> <repo_root>

#include "nosp/neural/ProcessLauncher.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <thread>
#include <vector>

using nosp::neural::ProcessLauncher;
using nosp::neural::ProcessState;
using nosp::spatial::DatasetFile;
using nosp::spatial::DatasetHeader;
using nosp::spatial::DatasetRecord;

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

/// Write \p text verbatim (binary, so \r survives). False on I/O failure.
bool WriteBytes(const std::filesystem::path& p, const std::string& text) {
    std::ofstream out(p, std::ios::binary | std::ios::trunc);
    if (!out.is_open()) return false;
    out.write(text.data(), static_cast<std::streamsize>(text.size()));
    out.flush();
    return out.good();
}

bool Exists(const std::filesystem::path& p) {
    std::error_code ec;
    return std::filesystem::exists(p, ec);
}

/// The tool's sidecar: OUT path string + ".active_label.json".
std::filesystem::path SidecarPath(const std::filesystem::path& out) {
    return std::filesystem::path(out.string() + ".active_label.json");
}

/// Byte-for-byte comparison of two dataset records.
bool RecordBytesEqual(const DatasetRecord& a, const DatasetRecord& b) {
    return std::memcmp(&a, &b, sizeof(DatasetRecord)) == 0;
}

/// Position just after `"key":` and any spaces/tabs; false when the key is absent.
bool JsonValueStart(const std::string& text, const std::string& key, std::size_t& pos) {
    const std::string needle = "\"" + key + "\"";
    std::size_t at = text.find(needle);
    if (at == std::string::npos) return false;
    at = text.find(':', at + needle.size());
    if (at == std::string::npos) return false;
    pos = at + 1;
    while (pos < text.size() && (text[pos] == ' ' || text[pos] == '\t')) ++pos;
    return pos < text.size();
}

/// Integer value of a flat-JSON key; false when absent or not an integer.
bool JsonInt(const std::string& text, const std::string& key, long long& out) {
    std::size_t pos = 0;
    if (!JsonValueStart(text, key, pos)) return false;
    std::size_t end = pos;
    if (text[end] == '-') ++end;
    const std::size_t digitsStart = end;
    while (end < text.size() && text[end] >= '0' && text[end] <= '9') ++end;
    if (end == digitsStart) return false;
    out = std::stoll(text.substr(pos, end - pos));
    return true;
}

/// String value of a flat-JSON key (no escape handling needed for this tool's keys).
bool JsonString(const std::string& text, const std::string& key, std::string& out) {
    std::size_t pos = 0;
    if (!JsonValueStart(text, key, pos)) return false;
    if (text[pos] != '"') return false;
    const std::size_t close = text.find('"', pos + 1);
    if (close == std::string::npos) return false;
    out = text.substr(pos + 1, close - pos - 1);
    return true;
}

/// Exit-code check that dumps the child's log on mismatch so CTest output is diagnosable.
void ExpectExit(int rc, int want, const std::filesystem::path& log) {
    ++g_checks;
    if (rc == want) return;
    ++g_failures;
    std::fprintf(stderr, "FAIL exit code %d, expected %d (log %s)\n", rc, want, log.string().c_str());
    std::fprintf(stderr, "%s\n", ReadText(log).c_str());
}

int Finish(const std::filesystem::path& dir) {
    std::printf("knn_active_selection: %d checks, %d failures\n", g_checks, g_failures);
    if (g_failures == 0) {
        std::error_code ec;
        std::filesystem::remove_all(dir, ec);
    }
    return g_failures == 0 ? 0 : 1;
}

} // namespace

int main(int argc, char** argv) {
    if (argc != 4) {
        std::fprintf(stderr, "usage: nosp_knn_active_selection_tests <nosp_datagen> <nosp_knn_active_label> <repo_root>\n");
        return 2;
    }
    const std::filesystem::path datagen = argv[1];
    const std::filesystem::path tool = argv[2];
    const std::filesystem::path repoRoot = argv[3];
    std::error_code ec;
    const std::filesystem::path dir = std::filesystem::temp_directory_path() / "nosp_knn_active_selection";
    std::filesystem::remove_all(dir, ec);
    std::filesystem::create_directories(dir, ec);

    // Multi-shell pool: 8 views x 3 radius shells = 24 records.
    const std::filesystem::path pool = dir / "pool.nospds";
    const int fixtureRc = RunChild(datagen,
                                   { "--out", pool.string(), "--views", "8", "--rays", "16", "--seed", "1337",
                                     "--radius-scales", "0.4,1,4",
                                     "--mesh", (repoRoot / "external" / "3d" / "bunny.obj.txt").string() },
                                   dir / "datagen.log");
    CHECK(fixtureRc == 0);
    if (fixtureRc != 0) {
        std::fprintf(stderr, "%s\n", ReadText(dir / "datagen.log").c_str());
        return Finish(dir);
    }

    DatasetHeader poolHdr{};
    std::vector<DatasetRecord> poolRecs;
    std::string err;
    const bool poolRead = DatasetFile::Read(pool, poolHdr, poolRecs, &err);
    CHECK(poolRead);
    CHECK(poolRecs.size() == 24u);
    if (!poolRead || poolRecs.size() != 24u) {
        std::fprintf(stderr, "pool read: %s\n", err.c_str());
        return Finish(dir);
    }

    // G: bit-equality. Unsorted ids, both ends, all three shells, comments and CRLF.
    const std::filesystem::path idsG = dir / "ids_g.txt";
    CHECK(WriteBytes(idsG, "17\n0\n# comment\n\n5\r\n23\n8\n12\n3\n20\n"));
    const std::vector<std::size_t> orderG = { 17, 0, 5, 23, 8, 12, 3, 20 };
    const std::filesystem::path outG = dir / "out_g.nospds";
    const std::filesystem::path logG1 = dir / "g_threads1.log";
    const int rcG1 = RunChild(tool,
                              { "--pool", pool.string(), "--ids", idsG.string(), "--out", outG.string(),
                                "--threads", "1" },
                              logG1);
    ExpectExit(rcG1, 0, logG1);

    DatasetHeader outHdr{};
    std::vector<DatasetRecord> outRecs;
    CHECK(DatasetFile::Read(outG, outHdr, outRecs, &err));
    CHECK(outRecs.size() == orderG.size());
    CHECK(outHdr.recordCount == 8u);
    for (std::size_t k = 0; k < orderG.size() && k < outRecs.size(); ++k) {
        CHECK(RecordBytesEqual(outRecs[k], poolRecs[orderG[k]]));
    }

    const std::string outBytesG1 = ReadText(outG);
    const std::string sideG1 = ReadText(SidecarPath(outG));
    long long num = -1;
    std::string str;
    CHECK(JsonInt(sideG1, "pool_match_count", num) && num == 8);
    CHECK(JsonInt(sideG1, "pool_mismatch_count", num) && num == 0);
    CHECK(JsonString(sideG1, "tool", str) && str == "nosp_knn_active_label");

    // D: determinism. Same ids with four threads must give identical output and sidecar.
    std::filesystem::remove(outG, ec);
    std::filesystem::remove(SidecarPath(outG), ec);
    const std::filesystem::path logG4 = dir / "g_threads4.log";
    const int rcG4 = RunChild(tool,
                              { "--pool", pool.string(), "--ids", idsG.string(), "--out", outG.string(),
                                "--threads", "4" },
                              logG4);
    ExpectExit(rcG4, 0, logG4);
    CHECK(ReadText(outG) == outBytesG1);
    CHECK(ReadText(SidecarPath(outG)) == sideG1);

    // D: an honest pool passes --require-pool-match.
    const std::filesystem::path outD = dir / "out_d_strict.nospds";
    const std::filesystem::path logD = dir / "d_strict.log";
    const int rcD = RunChild(tool,
                             { "--pool", pool.string(), "--ids", idsG.string(), "--out", outD.string(),
                               "--threads", "4", "--require-pool-match" },
                             logD);
    ExpectExit(rcD, 0, logD);

    // N: tampered pool. Record 5 gets a shifted cost; live labelling must still
    // reproduce the ORIGINAL record, and the mismatch must be reported.
    // Flip the lowest bit of the float's bytes: `+= 1.0f` is a no-op on +inf candidates.
    std::vector<DatasetRecord> tamperedRecs = poolRecs;
    float tamperedCost = tamperedRecs[5].costVector[7];
    std::uint32_t tamperedBits = 0;
    std::memcpy(&tamperedBits, &tamperedCost, sizeof(tamperedBits));
    tamperedBits ^= 1u;
    std::memcpy(&tamperedCost, &tamperedBits, sizeof(tamperedBits));
    tamperedRecs[5].costVector[7] = tamperedCost;
    CHECK(std::memcmp(&tamperedRecs[5], &poolRecs[5], sizeof(DatasetRecord)) != 0);
    const std::filesystem::path tampered = dir / "tampered.nospds";
    CHECK(DatasetFile::Write(tampered, tamperedRecs, poolHdr.ct, poolHdr.ci));
    std::filesystem::copy_file(nosp::spatial::ProvenancePathFor(pool),
                               nosp::spatial::ProvenancePathFor(tampered),
                               std::filesystem::copy_options::overwrite_existing, ec);
    CHECK(!ec);

    const std::filesystem::path idsN = dir / "ids_n.txt";
    CHECK(WriteBytes(idsN, "5\n6\n"));
    const std::filesystem::path outN1 = dir / "out_n1.nospds";
    const std::filesystem::path logN1 = dir / "n_lenient.log";
    const int rcN1 = RunChild(tool,
                              { "--pool", tampered.string(), "--ids", idsN.string(), "--out", outN1.string() },
                              logN1);
    ExpectExit(rcN1, 0, logN1);
    const std::string sideN1 = ReadText(SidecarPath(outN1));
    CHECK(JsonInt(sideN1, "pool_match_count", num) && num == 1);
    CHECK(JsonInt(sideN1, "pool_mismatch_count", num) && num == 1);
    CHECK(ReadText(logN1).find("MISMATCH id 5") != std::string::npos);

    std::vector<DatasetRecord> outN1Recs;
    CHECK(DatasetFile::Read(outN1, outHdr, outN1Recs, &err));
    CHECK(outN1Recs.size() == 2u);
    if (outN1Recs.size() == 2u) {
        CHECK(RecordBytesEqual(outN1Recs[0], poolRecs[5]));
        CHECK(RecordBytesEqual(outN1Recs[1], poolRecs[6]));
    }

    const std::filesystem::path outN2 = dir / "out_n2_strict.nospds";
    const std::filesystem::path logN2 = dir / "n_strict.log";
    const int rcN2 = RunChild(tool,
                              { "--pool", tampered.string(), "--ids", idsN.string(), "--out", outN2.string(),
                                "--require-pool-match" },
                              logN2);
    ExpectExit(rcN2, 1, logN2);
    CHECK(Exists(outN2));

    // N: bad ids are refused with exit 3 and leave no output file.
    const auto refuse = [&](const std::string& name, const std::filesystem::path& idsPath) {
        const std::filesystem::path out = dir / ("bad_" + name + ".nospds");
        const std::filesystem::path log = dir / ("bad_" + name + ".log");
        const int rc = RunChild(tool,
                                { "--pool", pool.string(), "--ids", idsPath.string(), "--out", out.string() },
                                log);
        ExpectExit(rc, 3, log);
        CHECK(!Exists(out));
    };
    const auto badCase = [&](const std::string& name, const std::string& text) {
        const std::filesystem::path ids = dir / ("ids_" + name + ".txt");
        CHECK(WriteBytes(ids, text));
        refuse(name, ids);
    };
    badCase("range", "24\n");
    badCase("duplicate", "3\n3\n");
    badCase("nonnumeric", "abc\n");
    badCase("negative", "-1\n");
    badCase("empty", "");
    badCase("comments_only", "# nothing here\n\n# still nothing\n");
    refuse("missing", dir / "ids_does_not_exist.txt");

    // N: mesh mismatch against the pool provenance -> exit 2, no output.
    const std::filesystem::path torus = repoRoot / "assets" / "models" / "curved_torus.obj.txt";
    const std::filesystem::path outM = dir / "out_mesh.nospds";
    const std::filesystem::path logM = dir / "mesh.log";
    const int rcM = RunChild(tool,
                             { "--pool", pool.string(), "--ids", idsG.string(), "--out", outM.string(),
                               "--mesh", torus.string() },
                             logM);
    ExpectExit(rcM, 2, logM);
    CHECK(!Exists(outM));

    // N: OUT resolving to the pool file -> exit 3 and the pool bytes are untouched.
    const std::string poolBefore = ReadText(pool);
    const std::filesystem::path logP = dir / "pool_safety.log";
    const int rcP = RunChild(tool,
                             { "--pool", pool.string(), "--ids", idsG.string(), "--out", pool.string() },
                             logP);
    ExpectExit(rcP, 3, logP);
    CHECK(ReadText(pool) == poolBefore);

    // U: usage errors -> exit 3.
    const std::filesystem::path logU1 = dir / "usage_no_ids.log";
    const int rcU1 = RunChild(tool,
                              { "--pool", pool.string(), "--out", (dir / "out_u1.nospds").string() },
                              logU1);
    ExpectExit(rcU1, 3, logU1);

    const std::filesystem::path logU2 = dir / "usage_bogus.log";
    const int rcU2 = RunChild(tool,
                              { "--pool", pool.string(), "--ids", idsG.string(),
                                "--out", (dir / "out_u2.nospds").string(), "--bogus" },
                              logU2);
    ExpectExit(rcU2, 3, logU2);

    std::printf("knn-active-label-tool: 8 ids, threads 1 vs 4 byte-identical, tampered pool gives "
                "1 match / 1 mismatch (strict exit 1), bad ids and mesh and pool-safety refusals checked\n");
    return Finish(dir);
}
