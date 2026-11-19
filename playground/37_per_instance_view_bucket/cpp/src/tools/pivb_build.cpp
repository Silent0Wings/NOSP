// Per-Instance View Bucket (idea 37), Stage 2 Item 7: builds one mesh's bucket, from the mesh alone.
//
//   pivb_build --mesh PATH --sha256 HEX --out DIR [--grid-m 32] [--shells 1,2,4] [--directions 256] [--seed 37]
//              [--search full|quick]
//
// Never opens configs/scenes.json, so nothing about a held-out scene can reach the variants, the keep cones or the best
// single variant. Counted runs are single-threaded. Every variant is checked against brute force on sampled view rays
// and frusta.
//
// Outputs in DIR: bucket.json and view_table.csv (deterministic), build_report.json (diagnostics; the "timing" object
// is wall clock and not deterministic).
// Exit codes: 0 ok, 1 build error, 2 bad arguments or missing / mismatched mesh, 5 oracle parity below 100 %.
#include "nosp/pivb/PivbScene.hpp"
#include "nosp/pivb/SharedBucket.hpp"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>

namespace fs = std::filesystem;
using namespace nosp;
using namespace nosp::pivb;

namespace {

int Fail(int code, const std::string& m) {
    std::fprintf(stderr, "pivb_build: %s\n", m.c_str());
    return code;
}

bool WriteText(const fs::path& path, const std::string& text) {
    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    f << text;
    return bool(f);
}

bool ParseArgs(int argc, char** argv, std::map<std::string, std::string>& kv, std::string& err) {
    static const char* const kKnown[] = {"directions", "grid-m", "mesh", "out", "search", "seed", "sha256", "shells"};
    for (int i = 1; i < argc; ++i) {
        const std::string k = argv[i];
        if (k.rfind("--", 0) != 0 || i + 1 >= argc) { err = "bad argument: " + k; return false; }
        // Unknown flags are refused: a mistyped one would otherwise be ignored silently.
        const std::string key = k.substr(2);
        if (std::find(std::begin(kKnown), std::end(kKnown), key) == std::end(kKnown)) { err = "unknown flag: " + k; return false; }
        kv[key] = argv[++i];
    }
    return true;
}

bool ParseShells(const std::string& text, std::array<float, 3>& out) {
    std::size_t pos = 0;
    for (std::size_t i = 0; i < out.size(); ++i) {
        const std::size_t comma = text.find(',', pos);
        if ((i + 1 < out.size()) != (comma != std::string::npos)) return false;
        out[i] = std::stof(text.substr(pos, comma == std::string::npos ? comma : comma - pos));
        if (!(out[i] > 0.0f)) return false;
        pos = comma + 1;
    }
    return true;
}

int Run(int argc, char** argv) {
    std::map<std::string, std::string> kv;
    std::string err;
    if (!ParseArgs(argc, argv, kv, err)) return Fail(2, err);
    for (const char* need : {"mesh", "sha256", "out"}) {
        if (kv.count(need) == 0) return Fail(2, std::string("missing --") + need);
    }
    BucketBuildConfig cfg;
    cfg.meshSha256 = kv["sha256"];
    if (kv.count("grid-m")) cfg.gridM = static_cast<std::uint32_t>(std::stoul(kv["grid-m"]));
    if (kv.count("directions")) cfg.viewDirections = static_cast<std::uint32_t>(std::stoul(kv["directions"]));
    if (kv.count("seed")) cfg.seed = std::stoull(kv["seed"]);
    if (kv.count("shells") && !ParseShells(kv["shells"], cfg.radiusScale)) return Fail(2, "--shells needs three positive numbers");
    if (kv.count("search")) {
        cfg.searchName = kv["search"];
        if (cfg.searchName == "quick") cfg.search = QuickSearchSpace();
        else if (cfg.searchName != "full") return Fail(2, "--search must be full or quick");
    }
    if (cfg.gridM < 16 || cfg.gridM > 128) return Fail(2, "--grid-m must be in [16,128]");
    if (cfg.viewDirections == 0) return Fail(2, "--directions must be >= 1");

    render::MeshData mesh;
    if (!LoadPivbMesh(kv["mesh"], cfg.meshSha256, mesh, err)) return Fail(2, err);

    const auto t0 = std::chrono::steady_clock::now();
    SharedBucket bucket;
    BucketBuildReport report;
    if (!BuildBucket(mesh.triangles, cfg, bucket, report, err)) return Fail(1, err);
    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();

    const fs::path out = kv["out"];
    std::error_code ec;
    fs::create_directories(out, ec);
    if (!WriteText(out / "bucket.json", BucketJsonText(cfg, bucket, report)) ||
        !WriteText(out / "view_table.csv", ViewTableCsv(report.table))) {
        return Fail(1, "cannot write " + out.string());
    }

    nlohmann::json j;
    j["schema"] = "pivb-build-report-v1";
    j["mesh_sha256"] = cfg.meshSha256;
    j["triangles"] = bucket.localTris.size();
    j["bucket_bytes"] = bucket.PartitionBytes();
    j["static_tree_bytes"] = TreeBytes(bucket.staticTree);
    j["refused_candidates"] = report.refusedCandidates;
    j["best_single_variant"] = bucket.bestSingleVariant;
    j["ceiling_gain"] = report.analysis.ceilingGain;
    j["nearest_gain"] = report.analysis.nearestGain;
    j["nearest_regret"] = report.analysis.nearestRegret;
    j["best_single_gain"] = report.analysis.bestSingleGain;
    j["mean_gain_at_normal"] = report.meanGainAtNormal;
    j["mean_gain_at_cell_edge"] = report.meanGainAtCellEdge;
    j["antipodal_diff"] = report.analysis.antipodalDiff;
    j["antipodal_regret"] = report.analysis.antipodalRegret;
    j["theta_deg"] = report.analysis.thetaDeg;
    j["mean_ray"] = report.analysis.meanRay;
    j["parity"] = {{"ray_n", report.parity.rayChecks}, {"ray_ok", report.parity.rayOk}, {"ray_hits", report.parity.rayHits},
                   {"cull_n", report.parity.cullChecks}, {"cull_ok", report.parity.cullOk}, {"full", report.parity.Full()}};
    j["timing"] = {{"build_seconds", seconds}};
    if (!WriteText(out / "build_report.json", j.dump(2) + "\n")) return Fail(1, "cannot write build_report.json");

    std::printf("pivb_build: %zu triangles, best single variant %d, ceiling gain %.4f, parity ray %llu/%llu cull %llu/%llu, %.1f s\n",
                bucket.localTris.size(), int(bucket.bestSingleVariant), report.analysis.ceilingGain,
                static_cast<unsigned long long>(report.parity.rayOk), static_cast<unsigned long long>(report.parity.rayChecks),
                static_cast<unsigned long long>(report.parity.cullOk), static_cast<unsigned long long>(report.parity.cullChecks),
                seconds);
    if (!report.parity.Full()) return Fail(5, "oracle parity below 100 %");
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    try {
        return Run(argc, argv);
    } catch (const std::invalid_argument& e) {   // std::stoul, std::stof on a bad number
        return Fail(2, e.what());
    } catch (const std::out_of_range& e) {
        return Fail(2, e.what());
    } catch (const std::exception& e) {
        return Fail(1, e.what());
    }
}
