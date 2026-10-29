// nosp_collect -- collection campaign runner, stage 1 (backlog
// collection-campaign-runner, plan_collection_campaign_runner.md). Own main():
// excluded from nosp_app by construction (src/tools is not in NOSP_CORE_SOURCES).
//
//   nosp_collect --out DIR [--meshes all|NAME|PATH,...] [--categories all|NAME,...]
//                [--views N] [--rays M] [--threads N] [--timing-repeats N]
//   nosp_collect --list
//   nosp_collect --smoke
//
//   --out DIR        campaign directory: DIR/<mesh>.nospds (+ .ckpt, .provenance.json,
//                    .nospfam when a family sidecar is active), DIR/<mesh>.poses.csv,
//                    DIR/<mesh>.winners.csv, DIR/campaign.json (the hash-verified manifest),
//                    and DIR/<mesh>.timing.csv when --timing-repeats > 0
//   --timing-repeats N  optional timing probe (default 0 = off), see WINNERS AND TIMING
//   --meshes LIST    'all' (default), catalog names (bunny, elongated_diagonal,
//                    high_depth_complexity), or existing OBJ file paths (hashed and
//                    recorded, not pinned)
//   --categories L   'all' (default), category names, or aliases (model_axes,
//                    algorithms); see --list
//   --views N        pose count per mesh (default 64, as nosp_datagen)
//   --rays M         M x M ray grid per view (default 64, as nosp_datagen)
//   --threads N      worker threads, 0 = hardware (default 0)
//   --list           print the mesh catalog (with pin status) and every category
//                    with its availability, then exit 0
//   --smoke          bunny only, 4 views, 16 rays, into a fresh temporary directory
//                    that is removed on exit (exit 0 on success)
//
// WHAT ONE MESH GETS. The DatasetGenConfig is built exactly as nosp_datagen builds
// it for the same flags (defaults, views/rays/threads, the mesh path and SHA-256,
// the --families list). Only the pose source differs: the poses are generated once
// per mesh by BatchDataCollector::GeneratePoses (the scatter layout nosp_datagen
// uses, auto-fit radius from that mesh's bounds), written to DIR/<mesh>.poses.csv
// with WritePosesCsv, and collected with orbitPath = "poses_file" -- the same path
// as `nosp_datagen --poses DIR/<mesh>.poses.csv`. A one-mesh campaign is therefore
// byte-identical to that nosp_datagen run (CTest `collect_campaign`).
//
// WINNERS AND TIMING. After every mesh (collected or resume-skipped) the winners are
// derived from the STORED DIR/<mesh>.nospds and its .nospfam only, by DeriveWinners
// (src/tools/CampaignWinners.cpp; the rules are in CampaignWinners.hpp): per pose the
// best candidate per category, the overall best, the 0.1 % ties, and a cross-check
// through CompareFamilies. The file is DIR/<mesh>.winners.csv; its sha256 goes into
// campaign.json as winners_csv_sha256. With --timing-repeats N > 0, the overall
// winner of each pose is then replayed N times (after W = 2 untimed warm-up calls)
// through OptimalSliceEvaluator::ScoreFixedPlane, single-threaded, and the median,
// MAD and min are written to DIR/<mesh>.timing.csv. Timing never changes the dataset,
// the winners or the manifest's config, so a campaign with and without timing has
// identical .nospds and .winners.csv bytes. Without the flag, a stale timing.csv is removed.
//
// SHARED POSE SET. Every mesh's pose list must have the same unit directions
// (only the auto-fit radius and the target differ). The campaign checks this at run
// time: the directions of each mesh are compared with the first mesh's (tolerance
// 1e-5) and a divergence fails the run (exit 2). The first mesh's direction table
// is hashed (SHA-256 over the directions rounded to 1e-6) and recorded as
// pose_set.directions_sha256 in campaign.json. Each mesh's CSV bytes are hashed too
// (pose_csv_sha256), because the provenance records the CSV it was collected from.
//
// CATEGORIES -> COLLECTION. axis is always in the main .nospds (no flag). Every other
// implemented plane family in the selection (view_depth, camera_frame, free_oriented,
// pca) is passed as --families, i.e. scored into DIR/<mesh>.nospfam. A category that
// is unavailable (structures: owned by per-view-structure-selection, no collector
// path) is listed by --list as "unavailable: <owning entry>"; `all` skips it with a
// note; naming it explicitly is exit 2. Nothing is ever substituted.
//
// RESUME. A rerun reads DIR/campaign.json. A mesh is skipped ("resume skip") when
// the manifest has the same config (views, rays, families), the same mesh SHA-256,
// the same pose CSV SHA-256, and the dataset on disk still hashes to the recorded
// dataset_sha256. Any other mesh is recollected from scratch (its stale dataset,
// checkpoint, provenance and family sidecar are removed first).
//
// Exit codes (nosp_datagen's convention, plus the backlog's hash decision):
//   0  success (also --list and --smoke)
//   1  other error: I/O failure while writing the campaign, unexpected exception
//   2  collection or availability failure: a category named explicitly that is
//      unavailable (its owning entry is printed), a catalog mesh asset missing or
//      unreadable or without triangles, a failed Collect, pose directions that
//      diverged between meshes, pose generation failure, no implemented category selected
//   3  usage error: bad flag or value, unknown mesh or category, a pinned mesh whose
//      SHA-256 differs from its pin (nothing is collected on it). NOTE: nosp_datagen
//      reports its canonical-bunny hash mismatch as 2; nosp_collect uses 3 as the
//      backlog entry requires.

#include "nlohmann/json.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/spatial/CampaignWinners.hpp"
#include "nosp/spatial/CollectionCampaign.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/SplitFamily.hpp" // kFamilyIdAxis

#include <array>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <filesystem>
#include <fstream>
#include <map>
#include <span>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace {

namespace fs = std::filesystem;
using nosp::spatial::CategoryAlias;
using nosp::spatial::CategoryInfo;
using nosp::spatial::CategoryKind;
using nosp::spatial::CategorySelection;
using nosp::spatial::CatalogMesh;

constexpr int kExitOk = 0;
constexpr int kExitOther = 1;
constexpr int kExitCollectFailure = 2;
constexpr int kExitUsage = 3;

/// Max per-component difference allowed between two meshes' unit directions.
constexpr double kDirectionTolerance = 1e-5;

/// The commit the campaign RAN at (manifest tool_git_head): `git rev-parse HEAD`
/// in the current directory, or "unknown". Read at run time, as nosp_datagen does
/// (owner decision 2026-10-17, `unexplained-tool-relinks`).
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

void PrintUsage() {
    std::fprintf(stderr,
                 "usage: nosp_collect --out DIR [--meshes all|NAME|PATH,...]\n"
                 "                    [--categories all|NAME,...] [--views N] [--rays M]\n"
                 "                    [--threads N] [--timing-repeats N]\n"
                 "       nosp_collect --list\n"
                 "       nosp_collect --smoke\n");
}

[[nodiscard]] bool ParseU32(const char* text, std::uint32_t& out) {
    if (text == nullptr || *text == '\0') return false;
    if (*text == '-') return false; // strtoull would wrap a negative value
    errno = 0;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(text, &end, 10);
    if (end == text || *end != '\0') return false;
    if (errno == ERANGE || v > 0xFFFFFFFFull) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

struct Options {
    std::string outDir;
    bool outGiven = false;
    std::string meshes = "all";
    std::string categories = "all";
    std::uint32_t views = 64;
    std::uint32_t rays = 64;
    std::uint32_t threads = 0;
    std::uint32_t timingRepeats = 0; ///< 0 = no timing probe
    bool list = false;
    bool smoke = false;
    bool help = false;
};

/// Parses argv into \p o. False with \p err on a usage error.
[[nodiscard]] bool ParseArgs(int argc, char** argv, Options& o, std::string& err) {
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        // Consumes the next token as the value of `flag`; null (with err set) if absent.
        auto needValue = [&](const char* flag) -> const char* {
            if (i + 1 >= argc) {
                err = std::string("missing value for ") + flag;
                return nullptr;
            }
            return argv[++i];
        };
        if (arg == "--out") {
            const char* v = needValue("--out");
            if (!v) return false;
            o.outDir = v;
            o.outGiven = true;
        } else if (arg == "--meshes") {
            const char* v = needValue("--meshes");
            if (!v) return false;
            o.meshes = v;
        } else if (arg == "--categories") {
            const char* v = needValue("--categories");
            if (!v) return false;
            o.categories = v;
        } else if (arg == "--views") {
            const char* v = needValue("--views");
            if (!v) return false;
            if (!ParseU32(v, o.views) || o.views == 0) {
                err = std::string("invalid --views value (want N >= 1): ") + v;
                return false;
            }
        } else if (arg == "--rays") {
            const char* v = needValue("--rays");
            if (!v) return false;
            if (!ParseU32(v, o.rays) || o.rays == 0) {
                err = std::string("invalid --rays value (want M >= 1): ") + v;
                return false;
            }
        } else if (arg == "--threads") {
            const char* v = needValue("--threads");
            if (!v) return false;
            if (!ParseU32(v, o.threads)) {
                err = std::string("invalid --threads value: ") + v;
                return false;
            }
        } else if (arg == "--timing-repeats") {
            const char* v = needValue("--timing-repeats");
            if (!v) return false;
            if (!ParseU32(v, o.timingRepeats)) {
                err = std::string("invalid --timing-repeats value (want n >= 0): ") + v;
                return false;
            }
        } else if (arg == "--list") {
            o.list = true;
        } else if (arg == "--smoke") {
            o.smoke = true;
        } else if (arg == "--help" || arg == "-h") {
            o.help = true;
        } else {
            err = "unknown flag: " + arg;
            return false;
        }
    }
    return true;
}

/// One mesh named on the command line, before it is loaded and verified.
struct MeshSource {
    std::string name;                    ///< dataset file stem (catalog name, or the path's stem)
    std::string token;                   ///< as given on the command line
    const CatalogMesh* entry = nullptr;  ///< non-null for a pinned catalog mesh
};

/// A mesh that passed verification and is loaded for collection.
struct LoadedMesh {
    std::string name;
    std::string path;     ///< resolved path actually read (MeshLoadResult::path)
    std::string sha256;   ///< SHA-256 of the file
    bool pinned = false;  ///< true when the SHA-256 matched a catalog pin
    nosp::render::MeshData data;
};

[[nodiscard]] std::string StemOf(const std::string& token) {
    std::string name = fs::path(token).filename().string();
    const std::size_t dot = name.find('.');
    if (dot != std::string::npos && dot > 0) name.resize(dot);
    return name;
}

/// Resolves --meshes into \p out. 0 on success; 3 (usage) for an unknown name, a
/// bad list, or two different meshes that would share a dataset file name.
[[nodiscard]] int ParseMeshList(std::string_view csv, std::vector<MeshSource>& out, std::string& err) {
    if (csv == "all") {
        for (const CatalogMesh& m : nosp::spatial::MeshCatalogEntries()) {
            MeshSource s;
            s.name = std::string(m.name);
            s.token = std::string(m.name);
            s.entry = &m;
            out.push_back(std::move(s));
        }
        return 0;
    }
    std::size_t start = 0;
    while (true) {
        const std::size_t comma = csv.find(',', start);
        const std::string token(csv.substr(start, comma == std::string_view::npos ? std::string_view::npos
                                                                                  : comma - start));
        if (token.empty()) {
            err = "empty entry in --meshes list";
            return kExitUsage;
        }
        if (token == "all") {
            err = "'all' must be the only --meshes value";
            return kExitUsage;
        }
        MeshSource s;
        s.token = token;
        std::error_code ec;
        if (const CatalogMesh* entry = nosp::spatial::FindCatalogMesh(token)) {
            s.name = std::string(entry->name);
            s.entry = entry;
        } else if (fs::is_regular_file(token, ec)) {
            s.name = StemOf(token);
            if (s.name.empty()) {
                err = "cannot derive a dataset name from path: " + token;
                return kExitUsage;
            }
        } else {
            err = "unknown mesh '" + token + "': not a catalog name (bunny, elongated_diagonal, "
                  "high_depth_complexity) and not an existing file";
            return kExitUsage;
        }
        bool duplicate = false;
        for (const MeshSource& existing : out) {
            if (existing.token == s.token) {
                duplicate = true;
                break;
            }
            if (existing.name == s.name) {
                err = "two different meshes would both be named '" + s.name + "'";
                return kExitUsage;
            }
        }
        if (!duplicate) out.push_back(std::move(s));
        if (comma == std::string_view::npos) break;
        start = comma + 1;
    }
    return 0;
}

/// Verifies and loads one mesh. 0 ok; 2 missing/unreadable/empty asset; 3 pinned
/// SHA-256 mismatch (nothing collected on it).
[[nodiscard]] int LoadMesh(const MeshSource& s, LoadedMesh& m) {
    std::string path;
    if (s.entry != nullptr) {
        path = nosp::render::ResolveAssetPath(std::string(s.entry->relPath));
        if (path.empty()) {
            std::fprintf(stderr,
                         "[collect] mesh asset not found: %s\n"
                         "          run scripts/setup_dependencies.ps1 to fetch it\n",
                         std::string(s.entry->relPath).c_str());
            return kExitCollectFailure;
        }
    } else {
        path = s.token;
    }
    std::string sha;
    std::string shaErr;
    if (!nosp::spatial::ComputeFileSha256Hex(path, sha, &shaErr)) {
        std::fprintf(stderr, "[collect] cannot hash mesh %s: %s\n", path.c_str(), shaErr.c_str());
        return kExitCollectFailure;
    }
    if (s.entry != nullptr && std::string_view(sha) != s.entry->sha256) {
        std::fprintf(stderr,
                     "[collect] mesh '%s' at %s has SHA-256 %s\n"
                     "          pinned %s -- refusing to collect on an unverified mesh\n",
                     s.name.c_str(), path.c_str(), sha.c_str(), std::string(s.entry->sha256).c_str());
        return kExitUsage;
    }
    nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(path);
    if (!loaded.ok || loaded.mesh.Empty()) {
        std::fprintf(stderr, "[collect] mesh has no usable triangles: %s\n", path.c_str());
        return kExitCollectFailure;
    }
    m.name = s.name;
    m.path = loaded.path.empty() ? path : loaded.path;
    m.sha256 = sha;
    m.pinned = s.entry != nullptr;
    m.data = std::move(loaded.mesh);
    return 0;
}

[[nodiscard]] std::string JoinCsv(const std::vector<std::string>& items) {
    std::string out;
    for (const std::string& item : items) {
        if (!out.empty()) out += ',';
        out += item;
    }
    return out;
}

/// Unit view directions (position - target, normalized) of a pose list.
[[nodiscard]] std::vector<std::array<double, 3>> UnitDirections(const nosp::spatial::CollectorPoses& gen) {
    std::vector<std::array<double, 3>> dirs;
    dirs.reserve(gen.poses.size());
    for (const auto& p : gen.poses) {
        const double dx = double(p.position.x) - double(p.target.x);
        const double dy = double(p.position.y) - double(p.target.y);
        const double dz = double(p.position.z) - double(p.target.z);
        const double len = std::sqrt(dx * dx + dy * dy + dz * dz);
        if (len > 0.0) {
            dirs.push_back({dx / len, dy / len, dz / len});
        } else {
            dirs.push_back({0.0, 0.0, 0.0});
        }
    }
    return dirs;
}

/// The direction table as text, one "x,y,z" line per pose, 6 decimals: the bytes
/// hashed into pose_set.directions_sha256.
[[nodiscard]] std::string DirectionsText(const std::vector<std::array<double, 3>>& dirs) {
    std::string text;
    char buf[96];
    for (const auto& d : dirs) {
        std::snprintf(buf, sizeof(buf), "%.6f,%.6f,%.6f\n", d[0], d[1], d[2]);
        text += buf;
    }
    return text;
}

[[nodiscard]] bool SameDirections(const std::vector<std::array<double, 3>>& a,
                                  const std::vector<std::array<double, 3>>& b) {
    if (a.size() != b.size()) return false;
    for (std::size_t i = 0; i < a.size(); ++i) {
        for (std::size_t k = 0; k < 3; ++k) {
            if (std::fabs(a[i][k] - b[i][k]) > kDirectionTolerance) return false;
        }
    }
    return true;
}

/// campaign.json entries of a previous run, keyed by mesh name. Empty unless the
/// manifest exists, parses, and was written with the same config (views, rays,
/// families): only then may its datasets be skipped.
[[nodiscard]] std::map<std::string, nlohmann::json> LoadResumable(const fs::path& manifestPath,
                                                                 const nlohmann::json& config) {
    std::map<std::string, nlohmann::json> out;
    std::error_code ec;
    if (!fs::is_regular_file(manifestPath, ec)) return out;
    std::ifstream in(manifestPath, std::ios::binary);
    if (!in) return out;
    nlohmann::json j = nlohmann::json::parse(in, nullptr, /*allow_exceptions=*/false);
    if (j.is_discarded() || !j.is_object() || !j.contains("config") || !(j["config"] == config) ||
        !j.contains("meshes") || !j["meshes"].is_array()) {
        std::printf("[collect] campaign.json at %s is not reusable (other config or format): "
                    "every mesh is recollected\n",
                    manifestPath.string().c_str());
        return out;
    }
    for (const auto& entry : j["meshes"]) {
        if (entry.is_object() && entry.contains("name") && entry["name"].is_string()) {
            out[entry["name"].get<std::string>()] = entry;
        }
    }
    return out;
}

/// Removes everything a previous collection of \p dataset may have left, so
/// Collect starts clean (the campaign never resumes a partial mesh).
void RemoveStaleOutputs(const fs::path& dataset) {
    std::error_code ec;
    fs::remove(dataset, ec);
    fs::remove(fs::path(dataset.string() + ".ckpt"), ec);
    fs::remove(nosp::spatial::ProvenancePathFor(dataset), ec);
    fs::remove(fs::path(dataset.string() + ".nospfam"), ec);
}

[[nodiscard]] bool WriteManifest(const fs::path& path, const nlohmann::json& manifest, std::string& err) {
    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    if (!f) {
        err = "cannot write " + path.string();
        return false;
    }
    f << manifest.dump(2) << '\n';
    if (!f) {
        err = "write failed: " + path.string();
        return false;
    }
    return true;
}

/// Collects every verified mesh of \p meshes into o.outDir and writes campaign.json
/// after each mesh. Returns an exit code.
int RunCampaign(const Options& o, const CategorySelection& sel, std::vector<LoadedMesh>& meshes) {
    std::error_code ec;
    const fs::path outDir(o.outDir);
    fs::create_directories(outDir, ec);
    if (ec) {
        std::fprintf(stderr, "[collect] cannot create --out directory %s: %s\n", o.outDir.c_str(),
                     ec.message().c_str());
        return kExitOther;
    }

    // Plane families scored into the sidecar: every implemented category except
    // axis, which is always in the main file. Registry order.
    std::vector<std::string> extras;
    std::vector<std::string> activeNames;
    for (const CategoryInfo* c : sel.active) {
        activeNames.emplace_back(c->name);
        if (c->kind == CategoryKind::PlaneFamily && c->familyId != nosp::spatial::kFamilyIdAxis) {
            extras.emplace_back(c->name);
        }
    }

    nlohmann::json config = nlohmann::json::object();
    config["views"] = o.views;
    config["rays"] = o.rays;
    config["extra_families"] = JoinCsv(extras);

    nlohmann::json categoriesJson = nlohmann::json::object();
    categoriesJson["requested"] = o.categories;
    categoriesJson["active"] = activeNames;
    categoriesJson["skipped"] = nlohmann::json::array();
    for (const CategoryInfo* c : sel.skipped) {
        nlohmann::json s = nlohmann::json::object();
        s["name"] = std::string(c->name);
        s["owning_entry"] = std::string(c->owningEntry);
        categoriesJson["skipped"].push_back(std::move(s));
    }

    const fs::path manifestPath = outDir / "campaign.json";
    const std::map<std::string, nlohmann::json> previous = LoadResumable(manifestPath, config);
    const std::string gitHead = RunTimeGitHead();

    nlohmann::json meshesJson = nlohmann::json::array();
    std::string refName;
    std::string directionsSha;
    std::vector<std::array<double, 3>> refDirs;

    for (LoadedMesh& m : meshes) {
        nosp::spatial::DatasetGenConfig cfg; // defaults as nosp_datagen
        cfg.viewCount = o.views;
        cfg.rayGrid = o.rays;
        cfg.threadCount = o.threads;
        cfg.extraFamilies = extras;
        cfg.meshPath = m.path;
        cfg.meshSha256 = m.sha256;
        cfg.tool = "nosp_collect";
        cfg.buildGitCommit = gitHead;
        const fs::path dataset = outDir / (m.name + ".nospds");
        cfg.outputPath = dataset;

        // Shared-pose stage: scatter poses for this mesh, the same generator
        // nosp_datagen uses; the CSV is what Collect reads (orbitPath poses_file).
        const BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(m.data.triangles);
        nosp::spatial::CollectorPoses gen;
        std::string poseErr;
        if (!nosp::spatial::BatchDataCollector::GeneratePoses(cfg, bounds, gen, poseErr)) {
            std::fprintf(stderr, "[collect] %s: pose generation failed: %s\n", m.name.c_str(), poseErr.c_str());
            return kExitCollectFailure;
        }
        const fs::path poseCsv = outDir / (m.name + ".poses.csv");
        const std::string comment = "nosp_collect mesh=" + m.name + " mesh_sha256=" + m.sha256 +
                                    " poses=" + std::to_string(gen.poses.size()) +
                                    " radius=auto-fit-per-mesh directions=shared";
        std::string ioErr;
        if (!nosp::spatial::WritePosesCsv(poseCsv, gen.poses, comment, ioErr)) {
            std::fprintf(stderr, "[collect] %s\n", ioErr.c_str());
            return kExitOther;
        }
        std::string poseCsvSha;
        if (!nosp::spatial::ComputeFileSha256Hex(poseCsv, poseCsvSha, &ioErr)) {
            std::fprintf(stderr, "[collect] cannot hash %s: %s\n", poseCsv.string().c_str(), ioErr.c_str());
            return kExitOther;
        }

        // Shared-direction check: every mesh must see the same unit directions.
        std::vector<std::array<double, 3>> dirs = UnitDirections(gen);
        if (refDirs.empty()) {
            refDirs = dirs;
            refName = m.name;
            const std::string text = DirectionsText(refDirs);
            directionsSha = nosp::spatial::ComputeSha256Hex(std::span<const std::uint8_t>(
                reinterpret_cast<const std::uint8_t*>(text.data()), text.size()));
        } else if (!SameDirections(refDirs, dirs)) {
            std::fprintf(stderr,
                         "[collect] %s: pose directions differ from '%s' by more than %g -- "
                         "the shared pose set is broken\n",
                         m.name.c_str(), refName.c_str(), kDirectionTolerance);
            return kExitCollectFailure;
        }

        // Per-mesh resume.
        nlohmann::json rec = nlohmann::json::object();
        bool skip = false;
        const auto prev = previous.find(m.name);
        if (prev != previous.end()) {
            const nlohmann::json& p = prev->second;
            const std::string expected = p.value("dataset_sha256", std::string());
            std::string actual;
            if (p.value("mesh_sha256", std::string()) == m.sha256 &&
                p.value("pose_csv_sha256", std::string()) == poseCsvSha && !expected.empty() &&
                fs::is_regular_file(dataset, ec) &&
                nosp::spatial::ComputeFileSha256Hex(dataset, actual) && actual == expected) {
                // The sidecars are part of the mesh's output: a missing provenance
                // (or family sidecar, when families are active) forces a recollect.
                skip = fs::is_regular_file(nosp::spatial::ProvenancePathFor(dataset), ec) &&
                       (extras.empty() || fs::is_regular_file(fs::path(dataset.string() + ".nospfam"), ec));
            }
        }
        if (skip) {
            rec = prev->second;
            rec["status"] = "resumed";
            std::printf("[collect] %s: resume skip (dataset sha256 matches campaign.json, %llu records)\n",
                        m.name.c_str(), static_cast<unsigned long long>(rec.value("records", std::uint64_t{0})));
        } else {
            RemoveStaleOutputs(dataset);
            cfg.orbitPath = "poses_file";
            cfg.posesFile = poseCsv.string();
            std::printf("[collect] %s: collecting %zu poses on %zu triangles\n", m.name.c_str(),
                        gen.poses.size(), m.data.TriangleCount());
            std::fflush(stdout);
            const nosp::spatial::CollectStats stats =
                nosp::spatial::BatchDataCollector::Collect(cfg, m.data.triangles, nullptr);
            if (!stats.ok) {
                std::fprintf(stderr, "[collect] %s: FAILED: %s\n", m.name.c_str(), stats.errorMessage.c_str());
                return kExitCollectFailure;
            }
            std::string dsSha;
            if (!nosp::spatial::ComputeFileSha256Hex(dataset, dsSha, &ioErr)) {
                std::fprintf(stderr, "[collect] cannot hash %s: %s\n", dataset.string().c_str(), ioErr.c_str());
                return kExitOther;
            }
            rec["name"] = m.name;
            rec["path"] = m.path;
            rec["mesh_sha256"] = m.sha256;
            rec["pinned"] = m.pinned;
            rec["triangles"] = m.data.TriangleCount();
            rec["dataset"] = dataset.filename().string();
            rec["dataset_sha256"] = dsSha;
            rec["records"] = stats.recordsWritten;
            rec["crc32"] = stats.crc32;
            rec["pose_csv"] = poseCsv.filename().string();
            rec["pose_csv_sha256"] = poseCsvSha;
            rec["pose_radius"] = gen.poses.empty() ? 0.0 : double(gen.poses.front().radius);
            rec["status"] = "collected";
            std::printf("[collect] %s: ok records=%llu crc32=0x%08X sha256=%s\n", m.name.c_str(),
                        static_cast<unsigned long long>(stats.recordsWritten), stats.crc32, dsSha.c_str());
        }
        // Winners: derived from the stored dataset and sidecar only, on collect AND on
        // resume, so a resumed mesh still gets its table.
        nosp::spatial::WinnersTable winners;
        {
            std::string winErr;
            if (!nosp::spatial::DeriveWinners(dataset, !extras.empty(), winners, winErr)) {
                std::fprintf(stderr, "[collect] %s: winners: %s\n", m.name.c_str(), winErr.c_str());
                return kExitCollectFailure;
            }
        }
        const fs::path winnersPath = outDir / (m.name + ".winners.csv");
        std::string winnersSha;
        std::string winnersErr;
        if (!nosp::spatial::WriteWinnersCsv(winnersPath, winners, winnersSha, winnersErr)) {
            std::fprintf(stderr, "[collect] %s: winners: %s\n", m.name.c_str(), winnersErr.c_str());
            return kExitOther;
        }
        rec["winners_csv"] = winnersPath.filename().string();
        rec["winners_csv_sha256"] = winnersSha;
        std::printf("[collect] %s: winners %zu poses sha256=%s\n", m.name.c_str(), winners.rows.size(),
                    winnersSha.c_str());

        // Timing probe: after labelling, single-threaded. It reads the winners and
        // the poses and writes only its own file.
        const fs::path timingPath = outDir / (m.name + ".timing.csv");
        if (o.timingRepeats > 0) {
            nosp::spatial::TimingConfig tc;
            tc.repeats = o.timingRepeats;
            tc.gridSteps = cfg.gridSteps;
            tc.rayGrid = cfg.rayGrid;
            tc.aspectRatio = cfg.aspectRatio;
            std::string timingErr;
            if (!nosp::spatial::WriteTimingCsv(timingPath, winners, m.data.triangles, gen.poses, tc, timingErr)) {
                std::fprintf(stderr, "[collect] %s: timing: %s\n", m.name.c_str(), timingErr.c_str());
                return kExitCollectFailure;
            }
            rec["timing_csv"] = timingPath.filename().string();
            rec["timing_repeats"] = o.timingRepeats;
            std::printf("[collect] %s: timing %u repeats per pose -> %s\n", m.name.c_str(), o.timingRepeats,
                        timingPath.filename().string().c_str());
        } else {
            fs::remove(timingPath, ec); // a stale probe from an earlier run would mislead
            rec.erase("timing_csv");
            rec.erase("timing_repeats");
        }
        meshesJson.push_back(std::move(rec));

        // campaign.json after every mesh: an interrupted run keeps its finished meshes.
        nlohmann::json manifest = nlohmann::json::object();
        manifest["schema"] = "nosp.collect.campaign";
        manifest["schema_version"] = 1;
        manifest["tool"] = "nosp_collect";
        manifest["tool_git_head"] = gitHead;
        manifest["config"] = config;
        manifest["categories"] = categoriesJson;
        manifest["pose_set"] = nlohmann::json::object();
        manifest["pose_set"]["reference_mesh"] = refName;
        manifest["pose_set"]["directions_sha256"] = directionsSha;
        manifest["pose_set"]["direction_rounding"] = "6 decimals";
        manifest["pose_set"]["direction_tolerance"] = kDirectionTolerance;
        manifest["pose_set"]["radius_policy"] = "per mesh: OrbitRig auto-fit from that mesh's bounds";
        manifest["meshes"] = meshesJson;
        std::string writeErr;
        if (!WriteManifest(manifestPath, manifest, writeErr)) {
            std::fprintf(stderr, "[collect] %s\n", writeErr.c_str());
            return kExitOther;
        }
    }

    std::printf("[collect] campaign ok: %zu mesh(es), categories %s, manifest %s\n", meshes.size(),
                JoinCsv(activeNames).c_str(), manifestPath.string().c_str());
    return kExitOk;
}

/// Expands the categories, resolves and verifies the meshes, then runs the
/// campaign. Everything that can be refused is refused here, before any collection.
int RunSelection(const Options& o) {
    const CategorySelection sel = nosp::spatial::ExpandCategories(o.categories);
    if (!sel.error.empty()) {
        std::fprintf(stderr, "[collect] %s\n", sel.error.c_str());
        return sel.exitCode;
    }
    for (const CategoryInfo* c : sel.skipped) {
        std::printf("[collect] category '%s' skipped: unavailable: %s ('all' never substitutes)\n",
                    std::string(c->name).c_str(), std::string(c->owningEntry).c_str());
    }
    if (sel.active.empty()) {
        std::fprintf(stderr, "[collect] no implemented category selected\n");
        return kExitCollectFailure;
    }

    std::vector<MeshSource> sources;
    std::string meshErr;
    const int meshRc = ParseMeshList(o.meshes, sources, meshErr);
    if (meshRc != 0) {
        std::fprintf(stderr, "[collect] %s\n", meshErr.c_str());
        return meshRc;
    }
    std::vector<LoadedMesh> meshes;
    meshes.reserve(sources.size());
    for (const MeshSource& s : sources) {
        LoadedMesh m;
        const int rc = LoadMesh(s, m);
        if (rc != 0) return rc;
        std::printf("[collect] mesh %s sha256 %s pinned=%s triangles %zu\n", m.name.c_str(), m.sha256.c_str(),
                    m.pinned ? "yes" : "no", m.data.TriangleCount());
        meshes.push_back(std::move(m));
    }
    return RunCampaign(o, sel, meshes);
}

void PrintList() {
    std::printf("meshes (--meshes accepts these names, 'all', or existing OBJ paths):\n");
    for (const CatalogMesh& m : nosp::spatial::MeshCatalogEntries()) {
        const std::string resolved = nosp::render::ResolveAssetPath(std::string(m.relPath));
        std::string state;
        if (resolved.empty()) {
            state = "NOT FOUND";
        } else {
            std::string sha;
            std::string err;
            if (!nosp::spatial::ComputeFileSha256Hex(resolved, sha, &err)) {
                state = "unreadable";
            } else if (std::string_view(sha) == m.sha256) {
                state = "found, pin ok";
            } else {
                state = "found, PIN MISMATCH (sha256 " + sha + ")";
            }
        }
        std::printf("  %-22s %-38s %s\n", std::string(m.name).c_str(), std::string(m.relPath).c_str(),
                    state.c_str());
    }
    std::printf("categories (--categories accepts these names, aliases, or 'all'):\n");
    for (const CategoryInfo& c : nosp::spatial::CategoryRegistry()) {
        if (c.available) {
            std::printf("  %-14s available    (owner: %s)\n", std::string(c.name).c_str(),
                        std::string(c.owningEntry).c_str());
        } else {
            std::printf("  %-14s unavailable: %s\n", std::string(c.name).c_str(),
                        std::string(c.owningEntry).c_str());
        }
    }
    std::printf("aliases:\n");
    for (const CategoryAlias& a : nosp::spatial::CategoryAliases()) {
        std::printf("  %-14s = %s\n", std::string(a.name).c_str(), std::string(a.members).c_str());
    }
}

/// Fresh temporary directory for --smoke (never an existing path).
fs::path MakeSmokeDir() {
    const auto stamp = std::chrono::steady_clock::now().time_since_epoch().count();
    return fs::temp_directory_path() / ("nosp_collect_smoke_" + std::to_string(stamp));
}

int Run(Options o) {
    if (!o.smoke) return RunSelection(o);

    // --smoke: bunny only, 4 views, 16 rays, scratch directory removed on exit.
    if (o.outGiven) {
        std::fprintf(stderr, "[collect] --smoke takes no --out (it uses its own temporary directory)\n");
        return kExitUsage;
    }
    const fs::path smokeDir = MakeSmokeDir();
    std::error_code ec;
    if (fs::exists(smokeDir, ec)) {
        std::fprintf(stderr, "[collect] smoke directory already exists: %s\n", smokeDir.string().c_str());
        return kExitOther;
    }
    o.outDir = smokeDir.string();
    o.outGiven = true;
    o.meshes = "bunny";
    o.views = 4;
    o.rays = 16;
    const int rc = RunSelection(o);
    fs::remove_all(smokeDir, ec);
    if (rc == kExitOk) {
        std::printf("[collect] smoke ok: bunny, 4 views, 16 rays; scratch output removed\n");
    }
    return rc;
}

} // namespace

int main(int argc, char** argv) {
    Options o;
    std::string err;
    if (!ParseArgs(argc, argv, o, err)) {
        std::fprintf(stderr, "[collect] %s\n", err.c_str());
        PrintUsage();
        return kExitUsage;
    }
    if (o.help) {
        PrintUsage();
        return kExitOk;
    }
    if (o.list) {
        PrintList();
        return kExitOk;
    }
    if (!o.smoke && !o.outGiven) {
        std::fprintf(stderr, "[collect] missing required --out DIR\n");
        PrintUsage();
        return kExitUsage;
    }
    try {
        return Run(std::move(o));
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[collect] EXCEPTION: %s\n", e.what());
        return kExitOther;
    }
}
