// nosp_knn_active_label -- label only the listed pose ids of a collected pool
// dataset with the collector's exact evaluation (backlog `knn-active-labelling`,
// sub-task `knn-active-label-tool`; plan_knn_active_labelling.md Stage 1 Item 2).
//
//   nosp_knn_active_label --pool P.nospds --ids IDS.txt --out OUT.nospds
//                         [--mesh OBJ] [--threads N] [--require-pool-match]
//
// The pool's provenance regenerates the collector poses. Every id in IDS.txt is
// re-evaluated through EvaluatePoseForDataset (the per-pose path the collector and
// the verifier share) and written to OUT in ids-file order, so OUT is byte-identical
// for every thread count. Each live label is also compared with the pool's stored
// record of the same id (the reveal-honesty check): match and mismatch counts go to
// stdout, the first 50 mismatches by id and field.
//
// IDS.txt: one decimal pose id per line. Surrounding spaces, tabs and '\r' are
// trimmed; empty lines and lines whose first non-blank character is '#' are skipped.
//
// Sidecar OUT + ".active_label.json": one flat JSON object, fixed key order, no
// timestamp, no thread count, no timing (byte-identical across thread counts).
// pool_mismatch_ids lists only the first 50 mismatching ids, while
// pool_mismatch_count is the full count. payload_crc32 is a decimal JSON number:
// the CRC32 over the written record bytes (the same value as the header payloadCrc32).
//
// The pool is never overwritten: --out must not resolve to the pool file, the pool's
// provenance sidecar, the ids file or the mesh file, and the sidecar path must not
// resolve to the pool or its provenance sidecar. Every such refusal is exit 3 and
// happens before anything is written.
//
// Exit codes: 0 written (mismatches tolerated and reported), 1 written but
// --require-pool-match was given and mismatches > 0, 2 mesh missing, unhashable or
// not the collected bytes, or unloadable, 3 usage / I/O / bad ids / unsupported
// provenance / evaluation error.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/DatasetVerifier.hpp"

#include <atomic>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <span>
#include <string>
#include <thread>
#include <unordered_map>
#include <utility>
#include <vector>

namespace {

constexpr std::size_t kMaxListedMismatches = 50;

enum class ArgStatus { Ok, Help, Usage };

struct Args {
    std::string pool;
    std::string ids;
    std::string out;
    std::string mesh;
    std::uint32_t threads = 0;
    bool requirePoolMatch = false;
};

struct MismatchEntry {
    std::uint32_t id = 0;
    std::string field;
};

struct LabelRun {
    std::vector<nosp::spatial::DatasetRecord> records; ///< out[k] = label of ids[k]
    std::vector<std::string> errors;                   ///< per slot; empty = ok
    double elapsedMs = 0.0;
};

/// The commit the labelling RAN at (sidecar `build_git_commit`): `git rev-parse
/// HEAD` in the current directory, or "unknown". Read at run time, like
/// nosp_datagen, so the binary does not relink on every commit.
std::string RunTimeGitHead() {
#ifdef _WIN32
    FILE* pipe = _popen("git rev-parse HEAD 2>nul", "r");
#else
    FILE* pipe = popen("git rev-parse HEAD 2>/dev/null", "r");
#endif
    if (!pipe) return "unknown";
    char buf[128] = {};
    std::string head;
    if (std::fgets(buf, sizeof(buf), pipe)) head = buf;
#ifdef _WIN32
    _pclose(pipe);
#else
    pclose(pipe);
#endif
    while (!head.empty() && (head.back() == '\n' || head.back() == '\r' || head.back() == ' ')) head.pop_back();
    if (head.size() != 40 || head.find_first_not_of("0123456789abcdef") != std::string::npos) return "unknown";
    return head;
}

[[nodiscard]] bool ParseU32(const char* text, std::uint32_t& out) {
    if (text == nullptr || *text == '\0') return false;
    // strtoul wraps "-1" to 0xFFFFFFFF without ERANGE, so reject a sign prefix outright.
    if (*text == '-') return false;
    errno = 0;
    char* end = nullptr;
    const unsigned long v = std::strtoul(text, &end, 10);
    if (end == text || *end != '\0') return false;
    if (errno == ERANGE || v > 0xFFFFFFFFul) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

void PrintUsage(std::FILE* to) {
    std::fprintf(to,
                 "usage: nosp_knn_active_label --pool P.nospds --ids IDS.txt --out OUT.nospds\n"
                 "                             [--mesh OBJ] [--threads N] [--require-pool-match]\n"
                 "\n"
                 "  --pool P       collected pool dataset; its provenance sits beside it (required)\n"
                 "  --ids IDS.txt  pose ids to label, one decimal id per line (required)\n"
                 "  --out OUT      labelled output .nospds; must not be the pool file (required)\n"
                 "  --mesh OBJ     mesh to label on (default: the provenance mesh path); its SHA-256\n"
                 "                 must equal the provenance meshSha256\n"
                 "  --threads N    worker threads, 0 = hardware (default 0)\n"
                 "  --require-pool-match\n"
                 "                 exit 1 when any live label differs from the stored pool record\n");
}

[[nodiscard]] ArgStatus ParseArgs(int argc, char** argv, Args& args) {
    for (int i = 1; i < argc; ++i) {
        const std::string flag = argv[i];
        if (flag == "--help" || flag == "-h") return ArgStatus::Help;
        if (flag == "--require-pool-match") {
            args.requirePoolMatch = true;
            continue;
        }
        const bool takesValue = flag == "--pool" || flag == "--ids" || flag == "--out" || flag == "--mesh" ||
                                flag == "--threads";
        if (!takesValue || i + 1 >= argc) return ArgStatus::Usage;
        const char* value = argv[++i];
        if (flag == "--pool") {
            args.pool = value;
        } else if (flag == "--ids") {
            args.ids = value;
        } else if (flag == "--out") {
            args.out = value;
        } else if (flag == "--mesh") {
            args.mesh = value;
        } else if (!ParseU32(value, args.threads)) {
            return ArgStatus::Usage;
        }
    }
    if (args.pool.empty() || args.ids.empty() || args.out.empty()) return ArgStatus::Usage;
    return ArgStatus::Ok;
}

/// True when \p a and \p b name the same file: equal weakly_canonical paths, or
/// (both existing) the same file under std::filesystem::equivalent.
[[nodiscard]] bool IsSameFile(const std::filesystem::path& a, const std::filesystem::path& b) {
    std::error_code ecA;
    std::error_code ecB;
    const std::filesystem::path canonA = std::filesystem::weakly_canonical(a, ecA);
    const std::filesystem::path canonB = std::filesystem::weakly_canonical(b, ecB);
    if (!ecA && !ecB && canonA == canonB) return true;
    std::error_code ecSame;
    const bool same = std::filesystem::equivalent(a, b, ecSame);
    return !ecSame && same;
}

[[nodiscard]] std::string TrimBlanks(const std::string& s) {
    const std::size_t first = s.find_first_not_of(" \t\r");
    if (first == std::string::npos) return {};
    const std::size_t last = s.find_last_not_of(" \t\r");
    return s.substr(first, last - first + 1);
}

/// Read the ids file: one strict decimal id per line, each < poolRecordCount, no
/// duplicates, at least one id. False with `err` (naming the line) otherwise.
[[nodiscard]] bool ReadIdsFile(const std::string& path, std::uint32_t poolRecordCount,
                               std::vector<std::uint32_t>& ids, std::string& err) {
    std::ifstream in(path);
    if (!in.is_open()) {
        err = "cannot open ids file '" + path + "'";
        return false;
    }
    std::unordered_map<std::uint32_t, std::size_t> firstLineOf;
    std::string raw;
    std::size_t lineNo = 0;
    while (std::getline(in, raw)) {
        ++lineNo;
        const std::string token = TrimBlanks(raw);
        if (token.empty() || token.front() == '#') continue;
        const std::string where = "ids line " + std::to_string(lineNo) + " ('" + token + "')";
        std::uint32_t id = 0;
        if (token.find_first_not_of("0123456789") != std::string::npos || !ParseU32(token.c_str(), id)) {
            err = where + ": not a plain non-negative decimal integer";
            return false;
        }
        if (id >= poolRecordCount) {
            err = where + ": id " + std::to_string(id) + " >= pool record count " + std::to_string(poolRecordCount);
            return false;
        }
        const auto inserted = firstLineOf.emplace(id, lineNo);
        if (!inserted.second) {
            err = "ids line " + std::to_string(lineNo) + ": duplicate id " + std::to_string(id) +
                  " (first on line " + std::to_string(inserted.first->second) + ")";
            return false;
        }
        ids.push_back(id);
    }
    if (in.bad()) {
        err = "read error on ids file '" + path + "'";
        return false;
    }
    if (ids.empty()) {
        err = "ids file '" + path + "' lists no pose ids";
        return false;
    }
    return true;
}

/// Label ids[k] into run.records[k] with EvaluatePoseForDataset. Workers claim
/// slots from an atomic counter and each owns one reused PoseEvalScratch; a slot is
/// written by exactly one worker, so the output does not depend on the thread count.
[[nodiscard]] LabelRun LabelIds(const nosp::spatial::LoadedDataset& ds,
                                std::span<const nosp::spatial::Triangle> tris,
                                const std::vector<std::uint32_t>& ids, std::size_t threads) {
    LabelRun run;
    const std::size_t n = ids.size();
    run.records.resize(n);
    run.errors.resize(n);

    std::size_t workerCount = threads == 0 ? static_cast<std::size_t>(std::thread::hardware_concurrency()) : threads;
    if (workerCount == 0) workerCount = 1;
    if (workerCount > n) workerCount = n;

    std::vector<nosp::spatial::PoseEvalScratch> scratches(workerCount);
    for (auto& s : scratches) s.arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    const BoundingBox& bounds = ds.provenance.sceneBounds;
    std::atomic<std::size_t> nextSlot{0};
    const auto start = std::chrono::steady_clock::now();
    {
        std::vector<std::jthread> workers;
        workers.reserve(workerCount);
        for (std::size_t w = 0; w < workerCount; ++w) {
            workers.emplace_back([&, w] {
                nosp::spatial::PoseEvalScratch& scratch = scratches[w];
                float sahCost = 0.0f;
                for (;;) {
                    const std::size_t k = nextSlot.fetch_add(1, std::memory_order_relaxed);
                    if (k >= n) break;
                    const std::uint32_t id = ids[k];
                    const bool ok = nosp::spatial::EvaluatePoseForDataset(
                        tris, ds.poses[id], id, bounds, ds.provenance.rayGrid, ds.provenance.aspectRatio,
                        ds.evalCfg, scratch, run.records[k], sahCost, run.errors[k]);
                    if (!ok && run.errors[k].empty()) run.errors[k] = "evaluation failed";
                }
            });
        }
    } // jthreads join here
    const auto end = std::chrono::steady_clock::now();
    run.elapsedMs = std::chrono::duration<double, std::milli>(end - start).count();
    return run;
}

/// JSON string literal with the escapes a path or hash can need.
[[nodiscard]] std::string JsonString(const std::string& s) {
    std::string out = "\"";
    for (const char c : s) {
        switch (c) {
        case '\\': out += "\\\\"; break;
        case '"': out += "\\\""; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
        default:
            if (static_cast<unsigned char>(c) < 0x20) {
                char buf[8] = {};
                std::snprintf(buf, sizeof(buf), "\\u%04x", static_cast<unsigned>(static_cast<unsigned char>(c)));
                out += buf;
            } else {
                out += c;
            }
            break;
        }
    }
    out += '"';
    return out;
}

[[nodiscard]] std::string JsonFloat9g(float v) {
    char buf[64] = {};
    std::snprintf(buf, sizeof(buf), "%.9g", static_cast<double>(v));
    return std::string(buf);
}

[[nodiscard]] std::string JsonIdArray(const std::vector<MismatchEntry>& entries) {
    std::string out = "[";
    for (std::size_t i = 0; i < entries.size(); ++i) {
        if (i > 0) out += ", ";
        out += std::to_string(entries[i].id);
    }
    out += ']';
    return out;
}

/// Remove a half-written or rejected output and its sidecar. Errors are ignored:
/// this runs on a failure path that already has a message.
void RemoveOutputs(const std::filesystem::path& out, const std::filesystem::path& sidecar) {
    std::error_code ec;
    static_cast<void>(std::filesystem::remove(out, ec));
    static_cast<void>(std::filesystem::remove(sidecar, ec));
}

} // namespace

int main(int argc, char** argv) {
    Args args;
    const ArgStatus status = ParseArgs(argc, argv, args);
    if (status == ArgStatus::Help) {
        PrintUsage(stdout);
        return 0;
    }
    if (status == ArgStatus::Usage) {
        PrintUsage(stderr);
        return 3;
    }

    const std::filesystem::path poolPath = args.pool;
    const std::filesystem::path outPath = args.out;
    const std::filesystem::path sidecarPath = args.out + ".active_label.json";
    if (IsSameFile(poolPath, outPath)) {
        std::fprintf(stderr, "nosp_knn_active_label: --out must not be the pool file '%s'\n", args.pool.c_str());
        return 3;
    }

    nosp::spatial::DatasetProvenance prov;
    std::string err;
    if (!nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(poolPath), prov, &err)) {
        std::fprintf(stderr, "nosp_knn_active_label: provenance: %s\n", err.c_str());
        return 3;
    }

    const std::string meshPath = args.mesh.empty() ? prov.meshPath : args.mesh;

    // Refuse before any output is written or any input is hashed: OUT and the
    // sidecar must not alias an input file (pool, pool provenance, ids, mesh).
    const std::filesystem::path provPath = nosp::spatial::ProvenancePathFor(poolPath);
    const std::filesystem::path idsPath = args.ids;
    const std::filesystem::path meshFile = meshPath;
    const bool meshNamed = !meshPath.empty();
    const bool outAliasesInput = IsSameFile(outPath, provPath) || IsSameFile(outPath, idsPath) ||
                                 (meshNamed && IsSameFile(outPath, meshFile));
    const bool sidecarAliasesPool = IsSameFile(sidecarPath, poolPath) || IsSameFile(sidecarPath, provPath);
    if (outAliasesInput || sidecarAliasesPool) {
        std::fprintf(stderr,
                     "nosp_knn_active_label: --out / its sidecar '%s' must not be the pool, its provenance, "
                     "the ids file or the mesh file\n",
                     sidecarPath.string().c_str());
        return 3;
    }

    std::string meshSha;
    if (meshPath.empty() || !nosp::spatial::ComputeFileSha256Hex(meshPath, meshSha, &err) ||
        meshSha != prov.meshSha256) {
        std::fprintf(stderr, "nosp_knn_active_label: mesh '%s' missing or not the collected bytes\n",
                     meshPath.c_str());
        return 2;
    }
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
    if (!mesh.ok) {
        std::fprintf(stderr, "nosp_knn_active_label: cannot load %s\n", meshPath.c_str());
        return 2;
    }
    const std::span<const nosp::spatial::Triangle> tris = mesh.mesh.triangles;

    nosp::spatial::LoadedDataset ds;
    if (nosp::spatial::LoadDatasetForReplay(poolPath, tris, ds, err) != nosp::spatial::DatasetVerifyStatus::Ok) {
        std::fprintf(stderr, "nosp_knn_active_label: %s\n", err.c_str());
        return 3;
    }
    if (ds.poses.size() != ds.records.size()) {
        std::fprintf(stderr, "nosp_knn_active_label: pool regenerates %zu poses for %zu records\n", ds.poses.size(),
                     ds.records.size());
        return 3;
    }
    const auto poolRecordCount = static_cast<std::uint32_t>(ds.records.size());

    std::vector<std::uint32_t> ids;
    if (!ReadIdsFile(args.ids, poolRecordCount, ids, err)) {
        std::fprintf(stderr, "nosp_knn_active_label: %s\n", err.c_str());
        return 3;
    }
    std::string idsSha;
    std::string poolSha;
    std::string provSha;
    if (!nosp::spatial::ComputeFileSha256Hex(args.ids, idsSha, &err) ||
        !nosp::spatial::ComputeFileSha256Hex(poolPath, poolSha, &err) ||
        !nosp::spatial::ComputeFileSha256Hex(nosp::spatial::ProvenancePathFor(poolPath), provSha, &err)) {
        std::fprintf(stderr, "nosp_knn_active_label: hash: %s\n", err.c_str());
        return 3;
    }

    const LabelRun run = LabelIds(ds, tris, ids, static_cast<std::size_t>(args.threads));
    for (std::size_t k = 0; k < ids.size(); ++k) {
        if (!run.errors[k].empty()) {
            std::fprintf(stderr, "nosp_knn_active_label: pose id %u: %s\n", ids[k], run.errors[k].c_str());
            RemoveOutputs(outPath, sidecarPath);
            return 3;
        }
    }

    const auto n = static_cast<std::uint32_t>(ids.size());
    std::uint32_t matches = 0;
    std::uint32_t mismatchCount = 0;
    std::string firstField;
    std::vector<MismatchEntry> mismatches;
    for (std::size_t k = 0; k < ids.size(); ++k) {
        const std::string diff = nosp::spatial::FirstDatasetRecordDifference(run.records[k], ds.records[ids[k]]);
        if (diff.empty()) {
            ++matches;
            continue;
        }
        if (mismatchCount == 0) firstField = diff;
        ++mismatchCount;
        if (mismatches.size() < kMaxListedMismatches) mismatches.push_back(MismatchEntry{ids[k], diff});
    }

    if (!nosp::spatial::DatasetFile::Write(outPath, run.records, ds.header.ct, ds.header.ci)) {
        std::fprintf(stderr, "nosp_knn_active_label: cannot write '%s'\n", args.out.c_str());
        RemoveOutputs(outPath, sidecarPath);
        return 3;
    }

    const std::uint32_t payloadCrc = nosp::spatial::ComputeCRC32(
        run.records.data(), run.records.size() * sizeof(nosp::spatial::DatasetRecord));

    // Sidecar: fixed key order, no timestamp, thread count or timing.
    using Field = std::pair<std::string, std::string>;
    const std::vector<Field> fields = {
        {"format_version", "1"},
        {"tool", JsonString("nosp_knn_active_label")},
        {"build_git_commit", JsonString(RunTimeGitHead())},
        {"pool_path", JsonString(args.pool)},
        {"pool_sha256", JsonString(poolSha)},
        {"pool_provenance_sha256", JsonString(provSha)},
        {"pool_record_count", std::to_string(poolRecordCount)},
        {"mesh_path", JsonString(meshPath)},
        {"mesh_sha256", JsonString(meshSha)},
        {"scene_geometry_sha256", JsonString(prov.sceneGeometrySha256)},
        {"pose_quat_convention", JsonString(prov.poseQuatConvention)},
        {"radius_mode", JsonString(prov.radiusMode)},
        {"seed", std::to_string(prov.seed)},
        {"grid_steps", std::to_string(prov.gridSteps)},
        {"ray_grid", std::to_string(prov.rayGrid)},
        {"aspect_ratio", JsonFloat9g(prov.aspectRatio)},
        {"ids_path", JsonString(args.ids)},
        {"ids_sha256", JsonString(idsSha)},
        {"id_count", std::to_string(n)},
        {"record_size", std::to_string(sizeof(nosp::spatial::DatasetRecord))},
        {"record_count", std::to_string(n)},
        {"payload_crc32", std::to_string(payloadCrc)},
        {"pool_match_count", std::to_string(matches)},
        {"pool_mismatch_count", std::to_string(mismatchCount)},
        {"pool_mismatch_ids", JsonIdArray(mismatches)},
        {"first_mismatch_field", JsonString(firstField)},
    };
    std::string json = "{\n";
    for (std::size_t i = 0; i < fields.size(); ++i) {
        json += "  \"" + fields[i].first + "\": " + fields[i].second;
        json += (i + 1 < fields.size()) ? ",\n" : "\n";
    }
    json += "}\n";

    std::ofstream sidecar(sidecarPath, std::ios::binary | std::ios::trunc);
    if (!sidecar.is_open()) {
        std::fprintf(stderr, "nosp_knn_active_label: cannot write sidecar '%s'\n", sidecarPath.string().c_str());
        RemoveOutputs(outPath, sidecarPath);
        return 3;
    }
    sidecar.write(json.data(), static_cast<std::streamsize>(json.size()));
    sidecar.close();
    if (sidecar.fail()) {
        std::fprintf(stderr, "nosp_knn_active_label: cannot write sidecar '%s'\n", sidecarPath.string().c_str());
        RemoveOutputs(outPath, sidecarPath);
        return 3;
    }

    for (const MismatchEntry& m : mismatches) {
        std::printf("MISMATCH id %u: %s\n", m.id, m.field.c_str());
    }
    std::printf("[knn_active_label] ok: out=%s labels=%u pool_match=%u/%u elapsed_ms=%.1f ms_per_label=%.3f\n",
                args.out.c_str(), n, matches, n, run.elapsedMs, run.elapsedMs / static_cast<double>(n));

    if (args.requirePoolMatch && mismatchCount > 0) return 1;
    return 0;
}
