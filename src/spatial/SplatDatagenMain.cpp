// nosp_splat_datagen -- Gaussian-splat view-cutoff dataset CLI (backlog entry
// `gaussian-splat-view-culling`, plan .ignore/implementation/plan_gaussian_splat_view_culling.md
// Stage 2 Item 6, Stage 1 Item 4 and the playground flow steps 01 and 05).
//
// Generate mode (default): for every OrbitRig pose, runs the oracle cutoff search
// (SplatCutoffOracle.hpp) and writes one dataset row plus its station records.
//   --mesh P          OBJ file (default: the canonical bunny, SHA-256 verified)
//   --splats N        target splat count (default 5000; density = DensityForSplatCount)
//   --views N         directions per shell (default 512; total = N x shells)
//   --distances a,b   shell radii as multiples of the auto-fit radius (default 1.0)
//   --res P           square image edge in pixels (default 256)
//   --stations S      quantile stations per view (default 64)
//   --psnr-floor dB   pass threshold (default 40)
//   --no-grid         skip the grid family (grid columns repeat the scalar)
//   --seed N          OrbitParams relaxSeed (default 1337)
//   --out DIR         output directory (required)
//   --smoke           16 views per shell, 5000 splats, res 128, 16 stations
//   Writes DIR/splat_dataset.csv, DIR/splat_stations.csv, DIR/splat_dataset.json.
//   splat_dataset.csv appends the absolute view-depth columns AFTER mesh_sha:
//   z_scalar, z_grid_00..z_grid_63 (uncovered grid cells carry the scalar z; +inf
//   is written as "inf"). Eval replays the oracle from these absolute depths.
//   Views with a render overflow are skipped (exit 5); degenerate views are
//   skipped (exit 6). The outputs of the other views are still written.
//
// Eval mode (--eval): replays a prediction CSV against the dataset.
//   --dataset splat_dataset.csv --predictions P.csv --out DIR
//   plus the --mesh / --splats / --res used at generation.
//   Methods per prediction row (file order = ring order): full, b0_frustum,
//   oracle_scalar (MakeScalar(z_scalar)), pred_scalar, pred_grid (if grid
//   columns exist), b1_ring, b1_teleport (std::mt19937 seed 7).
//   b1_ring = b1_nearest_pose: oracle t of the spatially nearest other held-out view.
//   Writes DIR/eval.csv and DIR/eval_summary.json only after every row has been
//   rendered; an error earlier in the run writes no eval outputs.
//
// Exit codes: 0 ok;
//   1 bad arguments, I/O error, unknown view_id or dataset lacking z_scalar;
//   2 mesh missing, unloadable or unverified;
//   5 a render overflowed the key buffer (generate writes the rest, eval stops);
//   6 a view is degenerate (no usable camera direction or depth interval).
//   Overflow (5) takes precedence over degenerate (6) when both occur.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/SplatCloud.hpp"
#include "nosp/render/SplatRasterizerRef.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/SplatCutoffOracle.hpp"
#include "nosp/spatial/SplatPoseNeighbour.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp" // ComputeViewDepthInterval

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <limits>
#include <fstream>
#include <map>
#include <optional>
#include <random>
#include <span>
#include <string>
#include <utility>
#include <vector>

namespace {

namespace camera = nosp::camera;
namespace render = nosp::render;
namespace spatial = nosp::spatial;

constexpr int kExitOk = 0;
constexpr int kExitBadArgs = 1;
constexpr int kExitMesh = 2;
constexpr int kExitOverflow = 5;
constexpr int kExitDegenerate = 6;

constexpr std::size_t kMaxTileKeys = 8000000;
constexpr float kNearFracOfRadius = 0.01f;
constexpr float kFarFracOfRadius = 100.0f;
constexpr float kFovyDeg = 45.0f;
constexpr int kMaxRes = 4096;
constexpr int kProgressEvery = 16;
constexpr std::uint64_t kTeleportSeed = 7;
constexpr const char* kDatasetSchema = "splat_dataset/1";
constexpr const char* kEvalSchema = "splat_eval/1";

constexpr int kDefaultViews = 512;
constexpr int kSmokeViews = 16;
constexpr long long kDefaultSplats = 5000;
constexpr int kDefaultRes = 256;
constexpr int kSmokeRes = 128;
constexpr int kDefaultStations = 64;
constexpr int kSmokeStations = 16;
constexpr long long kDefaultSeed = 1337;
constexpr double kDefaultFloorDb = 40.0;
constexpr const char* kDefaultDistances = "1.0";

constexpr float kInf = std::numeric_limits<float>::infinity();

void PrintUsage(std::FILE* f) {
    std::fprintf(f,
        "usage:\n"
        "  nosp_splat_datagen [--mesh OBJ] [--splats N] [--views N] [--distances a,b,c]\n"
        "      [--res P] [--stations S] [--psnr-floor dB] [--no-grid] [--seed N] [--smoke]\n"
        "      --out DIR\n"
        "  nosp_splat_datagen --eval --dataset splat_dataset.csv --predictions P.csv\n"
        "      [--mesh OBJ] [--splats N] [--res P] [--psnr-floor dB] [--smoke] --out DIR\n");
}

int Fail(int code, const std::string& message) {
    std::fprintf(stderr, "[splat_datagen] %s\n", message.c_str());
    return code;
}

int UsageFail(const std::string& message) {
    std::fprintf(stderr, "[splat_datagen] %s\n", message.c_str());
    PrintUsage(stderr);
    return kExitBadArgs;
}

// ---------------------------------------------------------------------------
// Text helpers
// ---------------------------------------------------------------------------

std::string Num(double v) {
    if (std::isnan(v)) {
        return "nan";
    }
    if (std::isinf(v)) {
        return v > 0.0 ? "inf" : "-inf";
    }
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%.9g", v);
    return buf;
}

std::string U(std::uint64_t v) {
    return std::to_string(static_cast<unsigned long long>(v));
}

std::string I(long long v) {
    return std::to_string(v);
}

/// psnr clamped to the finite cap used by every CSV and JSON writer.
double CapPsnr(double p) {
    return std::isnan(p) ? p : std::min(p, render::kSplatPsnrCapDb);
}

std::string Join(const std::vector<std::string>& fields) {
    std::string line;
    for (std::size_t i = 0; i < fields.size(); ++i) {
        if (i != 0) {
            line += ',';
        }
        line += fields[i];
    }
    return line;
}

std::string JsonEscape(const std::string& s) {
    std::string out;
    for (const char c : s) {
        if (c == '"' || c == '\\') {
            out += '\\';
            out += c;
        } else if (static_cast<unsigned char>(c) < 0x20) {
            char buf[8];
            std::snprintf(buf, sizeof(buf), "\\u%04x", static_cast<unsigned int>(static_cast<unsigned char>(c)));
            out += buf;
        } else {
            out += c;
        }
    }
    return out;
}

std::string JStr(const std::string& s) {
    return "\"" + JsonEscape(s) + "\"";
}

std::string JNum(double v) {
    return std::isfinite(v) ? Num(v) : "null";
}

/// Top-level JSON object, one key per line, in insertion order.
std::string JsonDocument(const std::vector<std::pair<std::string, std::string>>& fields) {
    std::string out = "{\n";
    for (std::size_t i = 0; i < fields.size(); ++i) {
        out += "  \"" + JsonEscape(fields[i].first) + "\": " + fields[i].second;
        out += (i + 1 == fields.size()) ? "\n" : ",\n";
    }
    out += "}\n";
    return out;
}

std::string Trim(const std::string& s) {
    const std::size_t b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) {
        return {};
    }
    const std::size_t e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
}

std::vector<std::string> SplitCsv(const std::string& line) {
    std::vector<std::string> cells;
    std::size_t start = 0;
    while (true) {
        const std::size_t comma = line.find(',', start);
        if (comma == std::string::npos) {
            cells.push_back(Trim(line.substr(start)));
            break;
        }
        cells.push_back(Trim(line.substr(start, comma - start)));
        start = comma + 1;
    }
    return cells;
}

bool ParseDoubleText(const std::string& text, double& out) {
    if (text.empty()) {
        return false;
    }
    char* end = nullptr;
    out = std::strtod(text.c_str(), &end);
    return end == text.c_str() + text.size() && std::isfinite(out);
}

/// A cutoff depth: finite, or "inf" / "-inf" as written by Num(). NaN is refused.
bool ParseCutoffText(const std::string& text, double& out) {
    if (text.empty()) {
        return false;
    }
    char* end = nullptr;
    out = std::strtod(text.c_str(), &end);
    return end == text.c_str() + text.size() && !std::isnan(out);
}

bool ParseLongText(const std::string& text, long long& out) {
    if (text.empty()) {
        return false;
    }
    char* end = nullptr;
    out = std::strtoll(text.c_str(), &end, 10);
    return end == text.c_str() + text.size();
}

bool WriteText(const std::filesystem::path& path, const std::string& text, std::string& err) {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) {
        err = "cannot open for writing: " + path.string();
        return false;
    }
    out << text;
    out.flush();
    if (!out) {
        err = "write failed: " + path.string();
        return false;
    }
    return true;
}

// ---------------------------------------------------------------------------
// Arguments
// ---------------------------------------------------------------------------

struct Options {
    bool eval = false;
    bool noGrid = false;
    bool smoke = false;
    bool help = false;
    std::string mesh;
    std::string out;
    std::string distances;
    std::string dataset;
    std::string predictions;
    std::optional<long long> splats;
    std::optional<long long> views;
    std::optional<long long> res;
    std::optional<long long> stations;
    std::optional<long long> seed;
    std::optional<double> psnrFloor;
};

bool ParseArgs(int argc, char** argv, Options& o, std::string& err) {
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--eval") {
            o.eval = true;
        } else if (a == "--no-grid") {
            o.noGrid = true;
        } else if (a == "--smoke") {
            o.smoke = true;
        } else if (a == "--help" || a == "-h") {
            o.help = true;
        } else if (a == "--mesh" || a == "--distances" || a == "--out" || a == "--dataset" ||
                   a == "--predictions" || a == "--splats" || a == "--views" || a == "--res" ||
                   a == "--stations" || a == "--seed" || a == "--psnr-floor") {
            if (i + 1 >= argc) {
                err = "missing value for " + a;
                return false;
            }
            const std::string v = argv[++i];
            long long n = 0;
            double d = 0.0;
            if (a == "--mesh") {
                o.mesh = v;
            } else if (a == "--distances") {
                o.distances = v;
            } else if (a == "--out") {
                o.out = v;
            } else if (a == "--dataset") {
                o.dataset = v;
            } else if (a == "--predictions") {
                o.predictions = v;
            } else if (a == "--psnr-floor") {
                if (!ParseDoubleText(v, d)) {
                    err = "bad value for --psnr-floor: " + v;
                    return false;
                }
                o.psnrFloor = d;
            } else {
                if (!ParseLongText(v, n)) {
                    err = "bad integer for " + a + ": " + v;
                    return false;
                }
                if (a == "--splats") {
                    o.splats = n;
                } else if (a == "--views") {
                    o.views = n;
                } else if (a == "--res") {
                    o.res = n;
                } else if (a == "--stations") {
                    o.stations = n;
                } else {
                    o.seed = n;
                }
            }
        } else {
            err = "unknown argument " + a;
            return false;
        }
    }
    return true;
}

/// Parse "a,b,c" into finite positive, unique radius scales.
bool ParseScales(const std::string& text, std::vector<float>& scales, std::string& err) {
    scales.clear();
    for (const std::string& cell : SplitCsv(text)) {
        double d = 0.0;
        if (!ParseDoubleText(cell, d) || !(d > 0.0)) {
            err = "bad --distances entry '" + cell + "' (need finite values > 0)";
            return false;
        }
        scales.push_back(static_cast<float>(d));
    }
    std::vector<float> sorted = scales;
    std::sort(sorted.begin(), sorted.end());
    if (std::adjacent_find(sorted.begin(), sorted.end()) != sorted.end()) {
        err = "--distances contains duplicates";
        return false;
    }
    return !scales.empty();
}

struct Config {
    std::size_t splats = 0;
    int views = 0;          ///< directions per shell
    int res = 0;
    int stations = 0;
    double psnrFloorDb = kDefaultFloorDb;
    bool grid = true;
    std::uint64_t seed = 0;
    std::string distances;
    std::vector<float> scales;
};

bool ResolveConfig(const Options& o, Config& c, std::string& err) {
    const long long splats = o.splats.value_or(kDefaultSplats);
    const long long views = o.views.value_or(o.smoke ? kSmokeViews : kDefaultViews);
    const long long res = o.res.value_or(o.smoke ? kSmokeRes : kDefaultRes);
    const long long stations = o.stations.value_or(o.smoke ? kSmokeStations : kDefaultStations);
    const long long seed = o.seed.value_or(kDefaultSeed);
    if (splats < 1) {
        err = "--splats must be >= 1";
        return false;
    }
    if (views < 1) {
        err = "--views must be >= 1";
        return false;
    }
    if (res < 1 || res > kMaxRes) {
        err = "--res must be in [1, " + std::to_string(kMaxRes) + "]";
        return false;
    }
    if (stations < 1 || stations > 4096) {
        err = "--stations must be in [1, 4096]";
        return false;
    }
    if (seed < 0) {
        err = "--seed must be >= 0";
        return false;
    }
    c.splats = static_cast<std::size_t>(splats);
    c.views = static_cast<int>(views);
    c.res = static_cast<int>(res);
    c.stations = static_cast<int>(stations);
    c.seed = static_cast<std::uint64_t>(seed);
    c.psnrFloorDb = o.psnrFloor.value_or(kDefaultFloorDb);
    c.grid = !o.noGrid;
    c.distances = o.distances.empty() ? kDefaultDistances : o.distances;
    return ParseScales(c.distances, c.scales, err);
}

// ---------------------------------------------------------------------------
// Scene: mesh, splat cloud, auto-fit radius
// ---------------------------------------------------------------------------

struct Scene {
    render::MeshLoadResult mesh;
    std::string meshPath;
    std::string meshSha;
    float radius = 0.0f;
    float splatsPerUnitArea = 0.0f;
    render::SplatCloud cloud;
};

int LoadScene(const Options& o, std::size_t splats, Scene& scene) {
    if (o.mesh.empty()) {
        scene.mesh = render::LoadBunnyMesh();
        if (!scene.mesh.ok) {
            return Fail(kExitMesh, std::string("canonical bunny not found: ") + render::kBunnyAssetRelativePath +
                                       " (run scripts/setup_dependencies.ps1, or pass --mesh)");
        }
    } else {
        std::error_code ec;
        if (!std::filesystem::is_regular_file(o.mesh, ec)) {
            return Fail(kExitMesh, "mesh not found: " + o.mesh);
        }
        scene.mesh = render::LoadObjMesh(o.mesh);
        if (!scene.mesh.ok) {
            return Fail(kExitMesh, "mesh cannot be read: " + o.mesh);
        }
    }
    if (scene.mesh.mesh.Empty()) {
        return Fail(kExitMesh, "mesh has no usable triangles: " + (o.mesh.empty() ? std::string("bunny") : o.mesh));
    }

    scene.meshPath = scene.mesh.path.empty() ? o.mesh : scene.mesh.path;
    std::string err;
    if (!spatial::ComputeFileSha256Hex(scene.meshPath, scene.meshSha, &err)) {
        return Fail(kExitMesh, "cannot hash mesh: " + err);
    }
    if (o.mesh.empty() && scene.meshSha != render::kBunnyAssetSha256) {
        return Fail(kExitMesh, "canonical bunny at " + scene.meshPath + " has SHA-256 " + scene.meshSha +
                                   ", expected " + render::kBunnyAssetSha256 + " -- refusing an unverified mesh");
    }

    scene.radius = scene.mesh.mesh.BoundingRadius();
    if (!(scene.radius > 0.0f) || !std::isfinite(scene.radius)) {
        return Fail(kExitMesh, "mesh has a degenerate bounding radius");
    }

    scene.splatsPerUnitArea = render::DensityForSplatCount(scene.mesh.mesh, splats);
    render::MeshSplatParams params;
    params.splatsPerUnitArea = scene.splatsPerUnitArea;
    scene.cloud = render::BuildSplatsFromMesh(scene.mesh.mesh, params);
    if (scene.cloud.Size() == 0) {
        return Fail(kExitMesh, "splat builder produced no splats");
    }
    return kExitOk;
}

render::SplatView MakeView(const Camera3D& cam, int res, float radius) {
    render::SplatView view;
    view.cam = cam;
    view.width = res;
    view.height = res;
    view.nearDist = kNearFracOfRadius * radius;
    view.farDist = kFarFracOfRadius * radius;
    return view;
}

// ---------------------------------------------------------------------------
// Generate mode
// ---------------------------------------------------------------------------

std::string DatasetHeader() {
    std::vector<std::string> cols = { "view_id", "shell", "pos_x", "pos_y", "pos_z", "tgt_x", "tgt_y", "tgt_z",
                                      "up_x", "up_y", "up_z", "z_min", "z_max", "t_scalar" };
    for (std::size_t k = 0; k < render::kSplatGridCells; ++k) {
        char buf[16];
        std::snprintf(buf, sizeof(buf), "t_grid_%02zu", k);
        cols.push_back(buf);
    }
    const char* tail[] = { "full_splats_frustum", "full_tile_keys", "full_blend_ops",
                           "scalar_splats_cutoff", "scalar_tile_keys", "scalar_blend_ops",
                           "grid_splats_cutoff", "grid_tile_keys", "grid_blend_ops",
                           "psnr_scalar", "psnr_grid", "splat_count", "mesh_sha" };
    for (const char* name : tail) {
        cols.emplace_back(name);
    }
    // Appended last (existing columns keep their positions): absolute view depths.
    cols.emplace_back("z_scalar");
    for (std::size_t k = 0; k < render::kSplatGridCells; ++k) {
        char buf[16];
        std::snprintf(buf, sizeof(buf), "z_grid_%02zu", k);
        cols.emplace_back(buf);
    }
    return Join(cols);
}

std::string CountersTriple(const render::SplatRenderCounters& c) {
    return U(c.splatsAfterCutoff) + "," + U(c.tileKeys) + "," + U(c.blendOps);
}

int RunGenerate(const Options& o, const Config& cfg) {
    Scene scene;
    if (const int rc = LoadScene(o, cfg.splats, scene); rc != kExitOk) {
        return rc;
    }

    camera::OrbitParams orbit;
    orbit.count = cfg.views;
    orbit.fovyDeg = kFovyDeg;
    orbit.relaxSeed = cfg.seed;
    orbit.radiusMode = camera::RadiusMode::Shells;
    orbit.radiusScales = cfg.scales;
    orbit.radiusAbsolute = false;
    const std::vector<camera::OrbitPose> poses = camera::OrbitRig::Generate(scene.cloud.bounds, orbit);
    if (poses.empty()) {
        return UsageFail("orbit generation rejected the parameters");
    }

    if (o.out.empty()) {
        return UsageFail("--out DIR is required");
    }
    const std::filesystem::path outDir = o.out;
    std::error_code ec;
    std::filesystem::create_directories(outDir, ec);
    if (ec) {
        return Fail(kExitBadArgs, "cannot create output directory " + o.out + ": " + ec.message());
    }

    render::SplatRasterizerRef raster;
    raster.Init(scene.cloud.Size(), cfg.res, cfg.res, kMaxTileKeys);

    spatial::SplatOracleParams params;
    params.psnrFloorDb = static_cast<float>(cfg.psnrFloorDb);
    params.scalarStations = cfg.stations;
    params.runGrid = cfg.grid;

    const std::filesystem::path datasetPath = outDir / "splat_dataset.csv";
    const std::filesystem::path stationsPath = outDir / "splat_stations.csv";
    std::ofstream dataset(datasetPath, std::ios::binary | std::ios::trunc);
    std::ofstream stations(stationsPath, std::ios::binary | std::ios::trunc);
    if (!dataset || !stations) {
        return Fail(kExitBadArgs, "cannot open CSV outputs in " + o.out);
    }
    dataset << DatasetHeader() << '\n';
    stations << "view_id,station,z,t,psnr,splats_cutoff,tile_keys,blend_ops\n";

    const std::string meshShaField = scene.meshSha;
    const std::size_t splatCount = scene.cloud.Size();
    std::size_t rowsWritten = 0;
    std::size_t overflowViews = 0;
    std::size_t degenerateViews = 0;
    std::size_t gridFallbacks = 0;

    for (std::size_t i = 0; i < poses.size(); ++i) {
        const camera::OrbitPose& pose = poses[i];
        const render::SplatView view = MakeView(pose.camera, cfg.res, scene.radius);
        const spatial::SplatOracleResult r = spatial::FindOracleCutoffs(raster, scene.cloud, view, params);

        if (!r.ok) {
            if (spatial::ComputeViewDepthInterval(pose.camera, scene.cloud.bounds).degenerate) {
                ++degenerateViews;
                std::fprintf(stderr, "[splat_datagen] view %d skipped: degenerate view (exit 6)\n", pose.index);
            } else {
                ++overflowViews;
                std::fprintf(stderr, "[splat_datagen] view %d skipped: render overflow (exit 5)\n", pose.index);
            }
        } else {
            if (r.gridFellBackToScalar) {
                ++gridFallbacks;
            }
            const float zMin = r.zMin;
            const float zMax = r.zMax;
            const long long shell = pose.index / cfg.views;

            std::vector<std::string> f;
            f.push_back(I(pose.index));
            f.push_back(I(shell));
            for (const float v : { pose.position.x, pose.position.y, pose.position.z,
                                   pose.target.x, pose.target.y, pose.target.z,
                                   pose.up.x, pose.up.y, pose.up.z }) {
                f.push_back(Num(v));
            }
            f.push_back(Num(zMin));
            f.push_back(Num(zMax));
            f.push_back(Num(spatial::NormalizeCutoff(r.scalar.scalar, zMin, zMax)));
            for (std::size_t k = 0; k < render::kSplatGridCells; ++k) {
                f.push_back(Num(spatial::NormalizeCutoff(r.grid.grid[k], zMin, zMax)));
            }
            f.push_back(U(r.full.splatsAfterFrustum));
            f.push_back(U(r.full.tileKeys));
            f.push_back(U(r.full.blendOps));
            f.push_back(CountersTriple(r.atScalar));
            f.push_back(CountersTriple(r.atGrid));
            f.push_back(Num(CapPsnr(r.psnrScalar)));
            f.push_back(Num(CapPsnr(r.psnrGrid)));
            f.push_back(U(splatCount));
            f.push_back(meshShaField);
            // Appended columns: absolute depths, replayed verbatim by eval.
            f.push_back(Num(r.scalar.scalar));
            for (std::size_t k = 0; k < render::kSplatGridCells; ++k) {
                f.push_back(Num(r.grid.grid[k]));
            }
            dataset << Join(f) << '\n';
            ++rowsWritten;

            const std::size_t S = static_cast<std::size_t>(cfg.stations);
            for (std::size_t j = 0; j < r.stations.size(); ++j) {
                const spatial::SplatStationRecord& rec = r.stations[j];
                const std::size_t k = S - 1 - j; // quantile rank, 0 = nearest
                stations << pose.index << ',' << k << ',' << Num(rec.z) << ','
                         << Num(spatial::NormalizeCutoff(rec.z, zMin, zMax)) << ','
                         << Num(CapPsnr(rec.psnrDb)) << ',' << U(rec.counters.splatsAfterCutoff) << ','
                         << U(rec.counters.tileKeys) << ',' << U(rec.counters.blendOps) << '\n';
            }
        }

        if ((i + 1) % kProgressEvery == 0 || i + 1 == poses.size()) {
            std::printf("[splat_datagen] %zu/%zu views\n", i + 1, poses.size());
            std::fflush(stdout);
        }
    }

    dataset.close();
    stations.close();
    if (!dataset || !stations) {
        return Fail(kExitBadArgs, "CSV write failed in " + o.out);
    }

    std::string csvSha;
    std::string err;
    if (!spatial::ComputeFileSha256Hex(datasetPath, csvSha, &err)) {
        return Fail(kExitBadArgs, "cannot hash dataset CSV: " + err);
    }

    std::string radiusList = "[";
    for (std::size_t s = 0; s < cfg.scales.size(); ++s) {
        radiusList += (s == 0 ? "" : ", ") + Num(cfg.scales[s]);
    }
    radiusList += "]";

    const std::vector<std::pair<std::string, std::string>> sidecar = {
        { "tool", JStr("nosp_splat_datagen") },
        { "schema_version", JStr(kDatasetSchema) },
        { "mode", JStr("generate") },
        { "dataset_csv", JStr("splat_dataset.csv") },
        { "dataset_csv_sha256", JStr(csvSha) },
        { "stations_csv", JStr("splat_stations.csv") },
        { "mesh_path", JStr(scene.meshPath) },
        { "mesh_sha256", JStr(scene.meshSha) },
        { "mesh_bounding_radius", JNum(scene.radius) },
        { "splat_count", U(splatCount) },
        { "splat_target", U(cfg.splats) },
        { "splats_per_unit_area", JNum(scene.splatsPerUnitArea) },
        { "views_per_shell", I(cfg.views) },
        { "shells", U(cfg.scales.size()) },
        { "distances", JStr(cfg.distances) },
        { "radius_scales", radiusList },
        { "radius_mode", JStr("shells") },
        { "radius_absolute", "false" },
        { "poses_total", U(poses.size()) },
        { "rows_written", U(rowsWritten) },
        { "failures_overflow", U(overflowViews) },
        { "failures_degenerate", U(degenerateViews) },
        { "grid_fallbacks_to_scalar", U(gridFallbacks) },
        { "absolute_depth_columns", JStr("z_scalar,z_grid_00..z_grid_63 (appended after mesh_sha)") },
        { "resolution", I(cfg.res) },
        { "stations", I(cfg.stations) },
        { "psnr_floor_db", JNum(cfg.psnrFloorDb) },
        { "grid", cfg.grid ? "true" : "false" },
        { "seed", U(cfg.seed) },
        { "near_dist_over_radius", JNum(kNearFracOfRadius) },
        { "far_dist_over_radius", JNum(kFarFracOfRadius) },
        { "fovy_deg", JNum(kFovyDeg) },
        { "max_tile_keys", U(kMaxTileKeys) },
        { "psnr_cap_db", JNum(render::kSplatPsnrCapDb) },
    };
    if (!WriteText(outDir / "splat_dataset.json", JsonDocument(sidecar), err)) {
        return Fail(kExitBadArgs, err);
    }

    std::printf("[splat_datagen] wrote %s (%zu rows, %zu overflow, %zu degenerate)\n",
                datasetPath.string().c_str(), rowsWritten, overflowViews, degenerateViews);
    if (overflowViews > 0) {
        return kExitOverflow;
    }
    return degenerateViews > 0 ? kExitDegenerate : kExitOk;
}

// ---------------------------------------------------------------------------
// Eval mode
// ---------------------------------------------------------------------------

struct DatasetRow {
    float pos[3] = { 0.0f, 0.0f, 0.0f };
    float tgt[3] = { 0.0f, 0.0f, 0.0f };
    float up[3] = { 0.0f, 0.0f, 0.0f };
    float zMin = 0.0f;
    float zMax = 0.0f;
    float tScalar = 1.0f;
    float zScalar = kInf; ///< absolute oracle depth (replayed verbatim; +inf = no cut)
};

struct Prediction {
    long long viewId = 0;
    float tScalar = 1.0f;
    std::array<float, render::kSplatGridCells> tGrid{};
};

struct EvalRow {
    long long viewId = 0;
    std::string method;
    double psnr = 0.0;
    render::SplatRenderCounters counters{};
    std::uint64_t fullTileKeys = 0;
};

using ColumnMap = std::map<std::string, std::size_t>;

ColumnMap MakeColumnMap(const std::vector<std::string>& header) {
    ColumnMap col;
    for (std::size_t i = 0; i < header.size(); ++i) {
        col[header[i]] = i;
    }
    return col;
}

bool CellNumber(const std::vector<std::string>& cells, const ColumnMap& col, const std::string& name,
                double& out) {
    const auto it = col.find(name);
    if (it == col.end() || it->second >= cells.size()) {
        return false;
    }
    return ParseDoubleText(cells[it->second], out);
}

bool CellCutoff(const std::vector<std::string>& cells, const ColumnMap& col, const std::string& name,
                double& out) {
    const auto it = col.find(name);
    if (it == col.end() || it->second >= cells.size()) {
        return false;
    }
    return ParseCutoffText(cells[it->second], out);
}

bool CellInt(const std::vector<std::string>& cells, const ColumnMap& col, const std::string& name,
             long long& out) {
    const auto it = col.find(name);
    if (it == col.end() || it->second >= cells.size()) {
        return false;
    }
    return ParseLongText(cells[it->second], out);
}

bool LoadDataset(const std::string& path, std::map<long long, DatasetRow>& rows, long long& splatCount,
                 std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open dataset " + path;
        return false;
    }
    std::string line;
    if (!std::getline(in, line)) {
        err = "dataset is empty: " + path;
        return false;
    }
    const ColumnMap col = MakeColumnMap(SplitCsv(line));
    const char* required[] = { "view_id", "pos_x", "pos_y", "pos_z", "tgt_x", "tgt_y", "tgt_z",
                               "up_x", "up_y", "up_z", "z_min", "z_max", "t_scalar", "z_scalar", "splat_count" };
    for (const char* name : required) {
        if (col.find(name) == col.end()) {
            err = std::string("dataset column missing: ") + name;
            return false;
        }
    }
    bool haveCount = false;
    while (std::getline(in, line)) {
        if (Trim(line).empty()) {
            continue;
        }
        const std::vector<std::string> cells = SplitCsv(line);
        DatasetRow row;
        long long id = 0;
        long long count = 0;
        double v[13] = {};
        const char* names[13] = { "pos_x", "pos_y", "pos_z", "tgt_x", "tgt_y", "tgt_z", "up_x",
                                  "up_y", "up_z", "z_min", "z_max", "t_scalar", "splat_count" };
        if (!CellInt(cells, col, "view_id", id)) {
            err = "bad view_id in dataset row: " + line;
            return false;
        }
        for (std::size_t i = 0; i < 13; ++i) {
            if (!CellNumber(cells, col, names[i], v[i])) {
                err = std::string("bad ") + names[i] + " for view " + std::to_string(id);
                return false;
            }
        }
        count = static_cast<long long>(v[12]);
        for (std::size_t i = 0; i < 3; ++i) {
            row.pos[i] = static_cast<float>(v[i]);
            row.tgt[i] = static_cast<float>(v[3 + i]);
            row.up[i] = static_cast<float>(v[6 + i]);
        }
        row.zMin = static_cast<float>(v[9]);
        row.zMax = static_cast<float>(v[10]);
        row.tScalar = static_cast<float>(v[11]);
        double zScalar = 0.0;
        if (!CellCutoff(cells, col, "z_scalar", zScalar)) {
            err = "bad z_scalar for view " + std::to_string(id) + " (regenerate the dataset)";
            return false;
        }
        row.zScalar = static_cast<float>(zScalar);
        if (rows.find(id) != rows.end()) {
            err = "duplicate view_id in dataset: " + std::to_string(id);
            return false;
        }
        rows[id] = row;
        if (!haveCount) {
            splatCount = count;
            haveCount = true;
        }
    }
    if (rows.empty()) {
        err = "dataset has no rows: " + path;
        return false;
    }
    return true;
}

bool LoadPredictions(const std::string& path, std::vector<Prediction>& preds, bool& hasGrid,
                     std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open predictions " + path;
        return false;
    }
    std::string line;
    if (!std::getline(in, line)) {
        err = "predictions file is empty: " + path;
        return false;
    }
    const ColumnMap col = MakeColumnMap(SplitCsv(line));
    if (col.find("view_id") == col.end() || col.find("t_scalar_pred") == col.end()) {
        err = "predictions need columns view_id,t_scalar_pred";
        return false;
    }
    std::size_t gridColumns = 0;
    std::array<std::string, render::kSplatGridCells> gridNames{};
    for (std::size_t k = 0; k < render::kSplatGridCells; ++k) {
        char buf[32];
        std::snprintf(buf, sizeof(buf), "t_grid_pred_%02zu", k);
        gridNames[k] = buf;
        if (col.find(buf) != col.end()) {
            ++gridColumns;
        }
    }
    if (gridColumns != 0 && gridColumns != render::kSplatGridCells) {
        err = "predictions must have all 64 t_grid_pred_NN columns or none";
        return false;
    }
    hasGrid = gridColumns == render::kSplatGridCells;

    while (std::getline(in, line)) {
        if (Trim(line).empty()) {
            continue;
        }
        const std::vector<std::string> cells = SplitCsv(line);
        Prediction p;
        double t = 0.0;
        if (!CellInt(cells, col, "view_id", p.viewId) || !CellNumber(cells, col, "t_scalar_pred", t)) {
            err = "bad prediction row: " + line;
            return false;
        }
        p.tScalar = static_cast<float>(t);
        if (hasGrid) {
            for (std::size_t k = 0; k < render::kSplatGridCells; ++k) {
                double g = 0.0;
                if (!CellNumber(cells, col, gridNames[k], g)) {
                    err = "bad " + gridNames[k] + " in prediction row: " + line;
                    return false;
                }
                p.tGrid[k] = static_cast<float>(g);
            }
        }
        preds.push_back(p);
    }
    if (preds.empty()) {
        err = "predictions file has no rows: " + path;
        return false;
    }
    return true;
}

Camera3D CameraFromRow(const DatasetRow& row) {
    Camera3D cam{};
    cam.position = Vector3{ row.pos[0], row.pos[1], row.pos[2] };
    cam.target = Vector3{ row.tgt[0], row.tgt[1], row.tgt[2] };
    cam.up = Vector3{ row.up[0], row.up[1], row.up[2] };
    cam.fovy = kFovyDeg;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

/// Renders one method for one view and scores it against the reference image.
bool RunMethod(render::SplatRasterizerRef& raster, const render::SplatCloud& cloud,
               const render::SplatView& view, const render::DepthCutoff& cutoff,
               const std::vector<float>& reference, render::SplatRenderCounters& counters, double& psnr) {
    if (!raster.Render(cloud, view, cutoff, counters)) {
        return false;
    }
    psnr = render::Psnr(raster.Image(), reference);
    return true;
}

render::DepthCutoff GridFromPrediction(const Prediction& p, float zMin, float zMax) {
    render::DepthCutoff c = render::DepthCutoff::MakeGridUniform(kInf);
    c.kind = render::DepthCutoff::Kind::Grid8x8;
    for (std::size_t k = 0; k < render::kSplatGridCells; ++k) {
        c.grid[k] = spatial::DenormalizeCutoff(p.tGrid[k], zMin, zMax);
    }
    return c;
}

render::DepthCutoff ScalarAt(float t, float zMin, float zMax) {
    return render::DepthCutoff::MakeScalar(spatial::DenormalizeCutoff(t, zMin, zMax));
}

struct MethodSummary {
    std::size_t rows = 0;
    std::vector<double> psnr;      ///< capped
    std::vector<double> rawPsnr;   ///< for the floor fraction
    std::vector<double> tileKeys;
    std::vector<double> reduction; ///< vs full, rows with full tile keys > 0
    std::vector<double> frustum;
};

int RunEval(const Options& o, const Config& cfg) {
    if (o.dataset.empty() || o.predictions.empty()) {
        return UsageFail("--eval needs --dataset and --predictions");
    }
    if (o.out.empty()) {
        return UsageFail("--out DIR is required");
    }

    std::map<long long, DatasetRow> dataset;
    long long datasetSplatCount = -1;
    std::string err;
    if (!LoadDataset(o.dataset, dataset, datasetSplatCount, err)) {
        return Fail(kExitBadArgs, err);
    }
    std::vector<Prediction> preds;
    bool hasGrid = false;
    if (!LoadPredictions(o.predictions, preds, hasGrid, err)) {
        return Fail(kExitBadArgs, err);
    }

    // Resolve every prediction row to its dataset row before any rendering.
    std::vector<const DatasetRow*> rowOf(preds.size(), nullptr);
    for (std::size_t i = 0; i < preds.size(); ++i) {
        const auto it = dataset.find(preds[i].viewId);
        if (it == dataset.end()) {
            return Fail(kExitBadArgs, "unknown view_id in predictions: " + std::to_string(preds[i].viewId));
        }
        rowOf[i] = &it->second;
    }

    Scene scene;
    if (const int rc = LoadScene(o, cfg.splats, scene); rc != kExitOk) {
        return rc;
    }
    if (datasetSplatCount != static_cast<long long>(scene.cloud.Size())) {
        return Fail(kExitBadArgs, "splat count mismatch: dataset " + std::to_string(datasetSplatCount) +
                                      ", rebuilt cloud " + std::to_string(scene.cloud.Size()) +
                                      " (use the --mesh/--splats of the generation run)");
    }

    std::error_code ec;
    const std::filesystem::path outDir = o.out;
    std::filesystem::create_directories(outDir, ec);
    if (ec) {
        return Fail(kExitBadArgs, "cannot create output directory " + o.out + ": " + ec.message());
    }

    render::SplatRasterizerRef raster;
    raster.Init(scene.cloud.Size(), cfg.res, cfg.res, kMaxTileKeys);

    std::mt19937 rng(static_cast<std::mt19937::result_type>(kTeleportSeed));
    std::vector<EvalRow> evalRows;
    const std::size_t n = preds.size();
    const std::vector<std::string> methodOrder = { "full", "b0_frustum", "oracle_scalar", "pred_scalar",
                                                   "pred_grid", "b1_ring", "b1_teleport" };

    std::vector<spatial::SplatPoseKey> poseKeys(n);
    for (std::size_t i = 0; i < n; ++i) {
        for (std::size_t k = 0; k < 3; ++k) {
            poseKeys[i].pos[k] = rowOf[i]->pos[k];
            poseKeys[i].tgt[k] = rowOf[i]->tgt[k];
        }
    }

    for (std::size_t i = 0; i < n; ++i) {
        const DatasetRow& cur = *rowOf[i];
        const Prediction& pred = preds[i];
        const render::SplatView view = MakeView(CameraFromRow(cur), cfg.res, scene.radius);
        const float zMin = cur.zMin;
        const float zMax = cur.zMax;

        // Reference: the unculled render of this view.
        render::SplatRenderCounters fullCounters{};
        if (!raster.Render(scene.cloud, view, render::DepthCutoff::MakeNone(), fullCounters)) {
            return Fail(kExitOverflow, "render overflow on view " + std::to_string(pred.viewId));
        }
        const std::span<const float> image = raster.Image();
        const std::vector<float> reference(image.begin(), image.end());
        const std::uint64_t fullKeys = fullCounters.tileKeys;

        auto record = [&](const std::string& method, const render::DepthCutoff& cutoff) -> bool {
            render::SplatRenderCounters counters{};
            double psnr = 0.0;
            if (!RunMethod(raster, scene.cloud, view, cutoff, reference, counters, psnr)) {
                return false;
            }
            evalRows.push_back(EvalRow{ pred.viewId, method, psnr, counters, fullKeys });
            return true;
        };

        evalRows.push_back(EvalRow{ pred.viewId, "full", render::Psnr(reference, reference), fullCounters, fullKeys });
        if (!record("b0_frustum", render::DepthCutoff::MakeNone()) ||
            !record("oracle_scalar", render::DepthCutoff::MakeScalar(cur.zScalar)) ||
            !record("pred_scalar", ScalarAt(pred.tScalar, zMin, zMax))) {
            return Fail(kExitOverflow, "render overflow on view " + std::to_string(pred.viewId));
        }
        if (hasGrid && !record("pred_grid", GridFromPrediction(pred, zMin, zMax))) {
            return Fail(kExitOverflow, "render overflow on view " + std::to_string(pred.viewId));
        }

        // b1_ring (b1_nearest_pose): the oracle t of the spatially NEAREST other
        // held-out view (position + target distance), re-denormalised with this
        // view's z range. Fibonacci-adjacent ids are not spatial neighbours, so
        // the previous row is NOT used.
        const std::size_t nnIdx = spatial::NearestPoseNeighbour(poseKeys, i);
        const render::DepthCutoff ring = (nnIdx == spatial::kNoPoseNeighbour)
            ? render::DepthCutoff::MakeNone()
            : ScalarAt(rowOf[nnIdx]->tScalar, zMin, zMax);
        if (!record("b1_ring", ring)) {
            return Fail(kExitOverflow, "render overflow on view " + std::to_string(pred.viewId));
        }

        // B1 teleport: oracle cutoff of a seeded-random other view of the prediction set.
        render::DepthCutoff teleport = render::DepthCutoff::MakeNone();
        if (n >= 2) {
            std::uniform_int_distribution<std::size_t> pick(0, n - 2);
            std::size_t j = pick(rng);
            if (j >= i) {
                ++j;
            }
            teleport = ScalarAt(rowOf[j]->tScalar, zMin, zMax);
        } else {
            (void)rng();
        }
        if (!record("b1_teleport", teleport)) {
            return Fail(kExitOverflow, "render overflow on view " + std::to_string(pred.viewId));
        }
    }

    // eval.csv
    std::string csv = "view_id,method,psnr,splats_frustum,splats_cutoff,tile_keys,blend_ops\n";
    for (const EvalRow& r : evalRows) {
        csv += I(r.viewId) + "," + r.method + "," + Num(CapPsnr(r.psnr)) + "," +
               U(r.counters.splatsAfterFrustum) + "," + U(r.counters.splatsAfterCutoff) + "," +
               U(r.counters.tileKeys) + "," + U(r.counters.blendOps) + "\n";
    }
    if (!WriteText(outDir / "eval.csv", csv, err)) {
        return Fail(kExitBadArgs, err);
    }

    // eval_summary.json
    std::string methodsJson = "{\n";
    bool firstMethod = true;
    for (const std::string& name : methodOrder) {
        MethodSummary s;
        for (const EvalRow& r : evalRows) {
            if (r.method != name) {
                continue;
            }
            ++s.rows;
            s.psnr.push_back(CapPsnr(r.psnr));
            s.rawPsnr.push_back(r.psnr);
            s.tileKeys.push_back(static_cast<double>(r.counters.tileKeys));
            s.frustum.push_back(static_cast<double>(r.counters.splatsAfterFrustum));
            if (r.fullTileKeys > 0) {
                s.reduction.push_back(1.0 - static_cast<double>(r.counters.tileKeys) /
                                                static_cast<double>(r.fullTileKeys));
            }
        }
        if (s.rows == 0) {
            continue;
        }
        auto mean = [](const std::vector<double>& v) {
            double sum = 0.0;
            for (const double x : v) {
                sum += x;
            }
            return v.empty() ? std::numeric_limits<double>::quiet_NaN() : sum / static_cast<double>(v.size());
        };
        double psnrMin = s.psnr.front();
        std::size_t passing = 0;
        for (std::size_t k = 0; k < s.psnr.size(); ++k) {
            psnrMin = std::min(psnrMin, s.psnr[k]);
            if (s.rawPsnr[k] >= cfg.psnrFloorDb) {
                ++passing;
            }
        }
        const std::string entry = "{\"rows\": " + U(s.rows) +
            ", \"psnr_mean\": " + JNum(mean(s.psnr)) +
            ", \"psnr_min\": " + JNum(psnrMin) +
            ", \"frac_ge_floor\": " + JNum(static_cast<double>(passing) / static_cast<double>(s.rows)) +
            ", \"tile_keys_mean\": " + JNum(mean(s.tileKeys)) +
            ", \"splats_frustum_mean\": " + JNum(mean(s.frustum)) +
            ", \"reduction_vs_full_mean\": " + JNum(s.reduction.empty() ? std::numeric_limits<double>::quiet_NaN() : mean(s.reduction)) +
            "}";
        methodsJson += (firstMethod ? "" : ",\n") + std::string("    ") + JStr(name) + ": " + entry;
        firstMethod = false;
    }
    methodsJson += "\n  }";

    const std::vector<std::pair<std::string, std::string>> summary = {
        { "tool", JStr("nosp_splat_datagen") },
        { "schema_version", JStr(kEvalSchema) },
        { "mode", JStr("eval") },
        { "dataset", JStr(o.dataset) },
        { "predictions", JStr(o.predictions) },
        { "predictions_rows", U(n) },
        { "pred_grid_present", hasGrid ? "true" : "false" },
        { "splat_count", U(scene.cloud.Size()) },
        { "mesh_path", JStr(scene.meshPath) },
        { "mesh_sha256", JStr(scene.meshSha) },
        { "resolution", I(cfg.res) },
        { "psnr_floor_db", JNum(cfg.psnrFloorDb) },
        { "teleport_seed", U(kTeleportSeed) },
        { "b1_ring_note", JStr("b1_nearest_pose: nearest other held-out view by (position,target) distance") },
        { "methods", methodsJson },
    };
    if (!WriteText(outDir / "eval_summary.json", JsonDocument(summary), err)) {
        return Fail(kExitBadArgs, err);
    }

    std::printf("[splat_datagen] eval: %zu views, %zu rows -> %s\n", n, evalRows.size(),
                (outDir / "eval.csv").string().c_str());
    return kExitOk;
}

} // namespace

int main(int argc, char** argv) {
    Options o;
    std::string err;
    if (!ParseArgs(argc, argv, o, err)) {
        return UsageFail(err);
    }
    if (o.help) {
        PrintUsage(stdout);
        return kExitOk;
    }
    Config cfg;
    if (!ResolveConfig(o, cfg, err)) {
        return UsageFail(err);
    }
    return o.eval ? RunEval(o, cfg) : RunGenerate(o, cfg);
}
