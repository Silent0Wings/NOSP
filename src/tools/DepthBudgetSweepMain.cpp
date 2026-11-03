// nosp_depth_budget_sweep: asymmetric split-depth experiment (plan
// .ignore/implementation/plan_asymmetric_split_depth_experiment.md, sections 1.2-1.4).
//
// Per camera view (one OrbitRig pose, shells x directions):
//   * far-share diagnostic on the default symmetric SAH tree (far_share.csv);
//   * mode (A) grid: for every (dNear, dFar) in {0..3}^2 the labeller places the
//     view-optimal root plane and dNear / dFar further labelled levels per side
//     (HierarchicalLabelerConfig::nearDepth / farDepth); BuildWithSplitSided builds
//     the tree with those planes forced and binned SAH below; ViewpointMetricProfiler
//     scores it on the view's ray grid (C = Ct*boxTests + Ci*triTests, Ct = 1, Ci = 1.2).
//   * equal-budget symmetric reference per cell: the diagonal cell (c, c) with the
//     largest plane count not exceeding the cell's own (ties: largest c). budget_exact
//     records whether the counts are equal (they often are not; see the plan).
//
// Mode (B) (--mode B|both): root = the view-optimal plane (labeller, no extra levels),
// then each side by SAH with its own termination: leafSize pairs {1,2,4,8,16,32}^2 at
// maxDepth 48 and maxDepth pairs {4,8,16,48}^2 at leafSize 4 (52 settings per view).
// Equal-budget reference = the same-family symmetric setting whose node count is within
// +-2 % (closest). Other root families are NOT swept (only the axis-aligned labeller
// root exists in the builder); they are listed as unavailable in REPORT.md.
//
// Output (--out DIR): rows.csv (mode A, one row per view x cell), rows_b.csv (mode B,
// only with --mode B|both) and far_share.csv (one row per view). Single-threaded, so
// the CSV is deterministic apart from build_ms. Defaults (--mode A, no new flag) produce
// the same rows.csv / far_share.csv / stdout as before mode B existed.
//
// Post-processing (no mesh needed, --out DIR required):
//   --pregate-from F1,F2,..   far_share.csv files -> verdict on stdout + pregate.json
//   --pareto-from  B1,B2,..   rows_b.csv files    -> pareto.csv + pareto.md (fronts + gate)
//   --report-from  D1,D2,..   run directories     -> REPORT.md (+ pregate.json, pareto.csv)
//   --report                  after a sweep, write REPORT.md from its own output

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CollectionCampaign.hpp"
#include "nosp/spatial/DepthBudgetSweep.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SidedSplitBuilder.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <vector>

namespace {

using nosp::spatial::BuildArena;
using nosp::spatial::BuildConfig;
using nosp::spatial::FarShareStats;
using nosp::spatial::FlatBVH;
using nosp::spatial::HasUsableRoot;
using nosp::spatial::HierarchicalLabel;
using nosp::spatial::HierarchicalLabeler;
using nosp::spatial::HierarchicalLabelerConfig;
using nosp::spatial::SideBuildConfig;
using nosp::spatial::SideInfo;
using nosp::spatial::SidedSplitBuilder;
using nosp::spatial::SplitConstrainedBuilder;
using nosp::spatial::SplitPlane;
using nosp::spatial::Triangle;

constexpr int kBudgetCount = 4;                       // dNear, dFar in {0..3}
constexpr int kExitUsage = 2;
constexpr int kExitFailure = 1;

struct Options {
    std::string mesh = "bunny";
    std::string outDir;
    std::vector<float> shells{ 0.4f, 0.6f, 1.0f, 2.0f, 4.0f, 8.0f };
    int directions = 256;
    int rays = 64;
    bool farShareOnly = false;
    bool modeA = true;
    bool modeB = false;
    bool report = false;
    std::vector<std::string> pregateFrom;
    std::vector<std::string> paretoFrom;
    std::vector<std::string> reportFrom;
    std::string commandLine;
};

void PrintUsage() {
    std::fprintf(stderr,
                 "usage: nosp_depth_budget_sweep --out DIR [--mesh NAME]\n"
                 "                               [--shells S1,S2,...] [--directions N]\n"
                 "                               [--rays M] [--far-share-only]\n"
                 "                               [--mode A|B|both] [--report]\n"
                 "       nosp_depth_budget_sweep --out DIR (--pregate-from F,.. | --pareto-from F,.. | --report-from D,..)\n"
                 "  --mesh NAME       catalog mesh: bunny (default), elongated_diagonal,\n"
                 "                    high_depth_complexity (SHA-256 checked)\n"
                 "  --shells LIST     distance shells, multiples of the auto-fit radius\n"
                 "                    (default 0.4,0.6,1,2,4,8)\n"
                 "  --directions N    Fibonacci directions per shell (default 256)\n"
                 "  --rays M          ray grid side, 16..128 (default 64)\n"
                 "  --far-share-only  only the far-share diagnostic (pre-gate, seconds)\n"
                 "  --mode A|B|both   A = labelled plane levels (default), B = per-side leafSize/maxDepth\n"
                 "                    (rows_b.csv), both = A and B\n"
                 "  --report          write REPORT.md (+ pareto.csv) from this run's output\n"
                 "  --pregate-from L  far_share.csv list -> pregate.json + verdict (median f <= 0.2 on\n"
                 "                    the bunny and >= 1 contrast mesh)\n"
                 "  --pareto-from L   rows_b.csv list -> pareto.csv + pareto.md\n"
                 "  --report-from L   run directory list -> REPORT.md\n");
}

bool ParseShells(const char* text, std::vector<float>& out) {
    out.clear();
    const char* p = text;
    while (*p != '\0') {
        char* end = nullptr;
        const double v = std::strtod(p, &end);
        if (end == p || !std::isfinite(v) || v <= 0.0) return false;
        out.push_back(static_cast<float>(v));
        p = end;
        if (*p == ',') {
            ++p;
            if (*p == '\0') return false;
        } else if (*p != '\0') {
            return false;
        }
    }
    if (out.empty()) return false;
    std::vector<float> sorted = out;
    std::sort(sorted.begin(), sorted.end());
    return std::adjacent_find(sorted.begin(), sorted.end()) == sorted.end();
}

bool ParseArgs(int argc, char** argv, Options& o) {
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        const auto needValue = [&](const char* flag) -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "[depth_budget_sweep] %s needs a value\n", flag);
                return nullptr;
            }
            return argv[++i];
        };
        if (arg == "--mesh") {
            const char* v = needValue("--mesh");
            if (v == nullptr) return false;
            o.mesh = v;
        } else if (arg == "--out") {
            const char* v = needValue("--out");
            if (v == nullptr) return false;
            o.outDir = v;
        } else if (arg == "--shells") {
            const char* v = needValue("--shells");
            if (v == nullptr) return false;
            if (!ParseShells(v, o.shells)) {
                std::fprintf(stderr, "[depth_budget_sweep] invalid --shells '%s' (positive, unique)\n", v);
                return false;
            }
        } else if (arg == "--directions") {
            const char* v = needValue("--directions");
            if (v == nullptr) return false;
            o.directions = std::atoi(v);
            if (o.directions < 1) {
                std::fprintf(stderr, "[depth_budget_sweep] --directions must be >= 1\n");
                return false;
            }
        } else if (arg == "--rays") {
            const char* v = needValue("--rays");
            if (v == nullptr) return false;
            o.rays = std::atoi(v);
            if (o.rays < 16 || o.rays > 128) {
                std::fprintf(stderr, "[depth_budget_sweep] --rays must be in [16, 128]\n");
                return false;
            }
        } else if (arg == "--far-share-only") {
            o.farShareOnly = true;
        } else if (arg == "--mode") {
            const char* v = needValue("--mode");
            if (v == nullptr) return false;
            const std::string m = v;
            if (m != "A" && m != "B" && m != "both") {
                std::fprintf(stderr, "[depth_budget_sweep] --mode must be A, B or both\n");
                return false;
            }
            o.modeA = (m != "B");
            o.modeB = (m != "A");
        } else if (arg == "--report") {
            o.report = true;
        } else if (arg == "--pregate-from" || arg == "--pareto-from" || arg == "--report-from") {
            const char* v = needValue(arg.c_str());
            if (v == nullptr) return false;
            std::vector<std::string>& dst = (arg == "--pregate-from") ? o.pregateFrom
                                            : (arg == "--pareto-from") ? o.paretoFrom : o.reportFrom;
            std::string item;
            for (const char* q = v;; ++q) {
                if (*q == ',' || *q == '\0') {
                    if (!item.empty()) dst.push_back(item);
                    item.clear();
                    if (*q == '\0') break;
                } else {
                    item += *q;
                }
            }
            if (dst.empty()) {
                std::fprintf(stderr, "[depth_budget_sweep] %s needs at least one path\n", arg.c_str());
                return false;
            }
        } else if (arg == "--help" || arg == "-h") {
            PrintUsage();
            std::exit(0);
        } else {
            std::fprintf(stderr, "[depth_budget_sweep] unknown argument '%s'\n", arg.c_str());
            return false;
        }
    }
    if (o.outDir.empty()) {
        std::fprintf(stderr, "[depth_budget_sweep] --out DIR is required\n");
        return false;
    }
    return true;
}

/// One (dNear, dFar) measurement of a view.
struct Cell {
    bool ok = false;
    const char* status = "no_root_plane";
    int planeCount = 0;      // labelled planes: root + both sides
    int rootAxis = -1;
    float rootT = 0.0f;
    std::uint64_t nodeCount = 0;
    std::uint64_t leafCount = 0;
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    double cost = 0.0;       // C = Ct*boxTests + Ci*triTests
    double buildMs = 0.0;
};

void WriteNumber(std::FILE* f, double v, const char* format = "%.9g") {
    if (std::isfinite(v)) std::fprintf(f, format, v); // blank field when unavailable
}

std::uint64_t CountLeaves(const FlatBVH& bvh) {
    std::uint64_t leaves = 0;
    for (const nosp::spatial::BvhNode& node : bvh.nodes) {
        if (node.count > 0) ++leaves;
    }
    return leaves;
}

namespace sw = nosp::spatial::sweep;

bool WriteText(const std::filesystem::path& path, const std::string& text) {
    std::FILE* f = std::fopen(path.string().c_str(), "wb");
    if (f == nullptr) return false;
    const bool ok = std::fwrite(text.data(), 1, text.size(), f) == text.size();
    std::fclose(f);
    return ok;
}

bool ReadAll(const std::vector<std::string>& paths, std::vector<std::string>& texts, bool required) {
    for (const std::string& p : paths) {
        std::string t;
        if (!sw::ReadTextFile(p, t)) {
            if (!required) continue;
            std::fprintf(stderr, "[depth_budget_sweep] cannot read %s\n", p.c_str());
            return false;
        }
        texts.push_back(std::move(t));
    }
    return true;
}

std::string ParetoMarkdown(std::vector<sw::BAgg> rows) {
    sw::MarkParetoFronts(rows);
    std::string md = "# Mode B Pareto readout\n\nFull table: pareto.csv. Rows on a front: ";
    std::size_t n = 0;
    for (const sw::BAgg& r : rows) if (r.onFrontNodes || r.onFrontBuild) ++n;
    md += std::to_string(n) + " of " + std::to_string(rows.size()) + ".\n\n**Pareto gate:** " +
          sw::ParetoGate(rows).text + "\n";
    return md;
}

/// One mesh's decision-gate fields as JSON, from its rows.csv: gatePassed (mode A winning shells
/// >= kMinWinningShells), the best off-diagonal gain over its exact-budget reference on any shell, and
/// that cell's build time against its references. A gain or time with no data is null, never 0.
std::string ModeAVerdictJson(const std::string& rowsCsv) {
    const std::vector<sw::ModeAShell> shells = sw::AggregateModeA({ rowsCsv });
    int passing = 0;
    double bestRatio = sw::Nan();
    int bestShell = -1, bestNear = -1, bestFar = -1;
    for (const sw::ModeAShell& s : shells) {
        passing += s.win ? 1 : 0;
        for (int dn = 0; dn < 4; ++dn) {
            for (int df = 0; df < 4; ++df) {
                const sw::CellAgg& c = s.cell[static_cast<std::size_t>(dn)][static_cast<std::size_t>(df)];
                if (dn == df || c.nExact == 0) continue;
                if (!std::isfinite(bestRatio) || c.meanRatioRefExact < bestRatio) {
                    bestRatio = c.meanRatioRefExact;
                    bestShell = s.shell;
                    bestNear = dn;
                    bestFar = df;
                }
            }
        }
    }

    // Paired by view: the best cell's build_ms against the same view's reference diagonal cell.
    const sw::CsvTable t = sw::ParseCsv(rowsCsv);
    const int cPose = t.Col("pose_index"), cShell = t.Col("shell"), cDn = t.Col("d_near"), cDf = t.Col("d_far"),
              cSt = t.Col("status"), cEx = t.Col("budget_exact"), cRef = t.Col("sym_ref_c"), cMs = t.Col("build_ms");
    std::map<std::pair<long long, int>, double> diagonalMs;
    for (const auto& r : t.rows) {
        const int dn = static_cast<int>(sw::ToDouble(r, cDn));
        if (dn == static_cast<int>(sw::ToDouble(r, cDf)) && sw::ToStr(r, cSt) == "ok") {
            diagonalMs[{ static_cast<long long>(sw::ToDouble(r, cPose)), dn }] = sw::ToDouble(r, cMs);
        }
    }
    double cellMs = 0.0, refMs = 0.0;
    for (const auto& r : t.rows) {
        if (static_cast<int>(sw::ToDouble(r, cShell)) != bestShell || sw::ToStr(r, cSt) != "ok" ||
            static_cast<int>(sw::ToDouble(r, cDn)) != bestNear || static_cast<int>(sw::ToDouble(r, cDf)) != bestFar ||
            sw::ToDouble(r, cEx) != 1.0) continue;
        const auto ref = diagonalMs.find({ static_cast<long long>(sw::ToDouble(r, cPose)),
                                           static_cast<int>(sw::ToDouble(r, cRef)) });
        const double ms = sw::ToDouble(r, cMs);
        if (ref == diagonalMs.end() || !std::isfinite(ms) || !std::isfinite(ref->second)) continue;
        cellMs += ms;
        refMs += ref->second;
    }

    const auto number = [](double v) {
        char b[64];
        std::snprintf(b, sizeof b, "%.6f", v);
        return std::isfinite(v) ? std::string(b) : std::string("null");
    };
    const double gainPct = (1.0 - bestRatio) * 100.0;
    const double buildPct = refMs > 0.0 ? (cellMs / refMs - 1.0) * 100.0 : sw::Nan();
    std::string json = "{\n  \"gatePassed\": ";
    json += passing >= sw::kMinWinningShells ? "true" : "false";
    json += ",\n  \"bestGainPct\": " + number(gainPct);
    json += ",\n  \"passingShells\": " + std::to_string(passing);
    json += ",\n  \"totalShells\": " + std::to_string(shells.size());
    json += ",\n  \"buildTimeIncreasePct\": " + number(buildPct);
    json += ",\n  \"bestShell\": " + std::to_string(bestShell);
    json += ",\n  \"bestNear\": " + std::to_string(bestNear);
    json += ",\n  \"bestFar\": " + std::to_string(bestFar);
    json += "\n}\n";
    return json;
}

/// Runs the no-mesh post-processing modes. Returns an exit code.
int RunPostProcess(const Options& o) {
    const std::filesystem::path outDir(o.outDir);
    std::error_code ec;
    std::filesystem::create_directories(outDir, ec);
    if (!o.pregateFrom.empty()) {
        std::vector<std::string> texts;
        if (!ReadAll(o.pregateFrom, texts, true)) return kExitFailure;
        const sw::PreGateVerdict v = sw::ComputePreGate(sw::FarShareMedians(texts));
        if (!WriteText(outDir / "pregate.json", sw::PreGateJson(v))) return kExitFailure;
        std::printf("[depth_budget_sweep] pregate %s\n", v.text.c_str());
    }
    if (!o.paretoFrom.empty()) {
        std::vector<std::string> texts;
        if (!ReadAll(o.paretoFrom, texts, true)) return kExitFailure;
        std::vector<sw::BAgg> rows = sw::AggregateModeB(texts);
        sw::MarkParetoFronts(rows);
        if (!WriteText(outDir / "pareto.csv", sw::ParetoCsv(rows)) ||
            !WriteText(outDir / "pareto.md", ParetoMarkdown(rows))) return kExitFailure;
        std::printf("[depth_budget_sweep] pareto %s\n", sw::ParetoGate(rows).text.c_str());
    }
    if (!o.reportFrom.empty()) {
        sw::ReportInput in;
        in.command = o.commandLine;
        for (const std::string& d : o.reportFrom) {
            ReadAll({ (std::filesystem::path(d) / "far_share.csv").string() }, in.farShareCsv, false);
            ReadAll({ (std::filesystem::path(d) / "rows.csv").string() }, in.modeACsv, false);
            ReadAll({ (std::filesystem::path(d) / "rows_b.csv").string() }, in.modeBCsv, false);
        }
        if (in.farShareCsv.empty() && in.modeACsv.empty() && in.modeBCsv.empty()) {
            std::fprintf(stderr, "[depth_budget_sweep] --report-from: no CSV found in the given directories\n");
            return kExitFailure;
        }
        if (!WriteText(outDir / "REPORT.md", sw::BuildReport(in))) return kExitFailure;
        if (!in.modeBCsv.empty()) {
            std::vector<sw::BAgg> rows = sw::AggregateModeB(in.modeBCsv);
            sw::MarkParetoFronts(rows);
            WriteText(outDir / "pareto.csv", sw::ParetoCsv(rows));
        }
        if (!in.farShareCsv.empty()) {
            WriteText(outDir / "pregate.json", sw::PreGateJson(sw::ComputePreGate(sw::FarShareMedians(in.farShareCsv))));
        }
        // Only for --report: one run is one mesh. --report-from may pool several meshes.
        if (o.report && in.modeACsv.size() == 1 &&
            !WriteText(outDir / "verdict.json", ModeAVerdictJson(in.modeACsv.front()))) return kExitFailure;
        std::printf("[depth_budget_sweep] report %s\n", (outDir / "REPORT.md").string().c_str());
    }
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    Options o;
    if (!ParseArgs(argc, argv, o)) {
        PrintUsage();
        return kExitUsage;
    }
    for (int i = 0; i < argc; ++i) o.commandLine += (i ? " " : "") + std::string(argv[i]);
    // Combinations that would silently drop part of the request are refused.
    if (o.farShareOnly && o.modeB) {
        std::fprintf(stderr, "[depth_budget_sweep] --far-share-only cannot be combined with --mode B|both\n");
        PrintUsage();
        return kExitUsage;
    }
    if (o.report && (!o.pregateFrom.empty() || !o.paretoFrom.empty() || !o.reportFrom.empty())) {
        std::fprintf(stderr, "[depth_budget_sweep] --report applies to a sweep; use --report-from DIR with the -from modes\n");
        PrintUsage();
        return kExitUsage;
    }
    if (!o.pregateFrom.empty() || !o.paretoFrom.empty() || !o.reportFrom.empty()) {
        return RunPostProcess(o);
    }

    const nosp::spatial::CatalogMesh* entry = nosp::spatial::FindCatalogMesh(o.mesh);
    if (entry == nullptr) {
        std::fprintf(stderr, "[depth_budget_sweep] unknown mesh '%s' (bunny, elongated_diagonal, high_depth_complexity)\n",
                     o.mesh.c_str());
        return kExitUsage;
    }
    const std::string meshPath = nosp::render::ResolveAssetPath(std::string(entry->relPath));
    if (meshPath.empty()) {
        std::fprintf(stderr, "[depth_budget_sweep] mesh asset not found: %s\n", std::string(entry->relPath).c_str());
        return kExitFailure;
    }
    std::string sha;
    std::string shaErr;
    if (!nosp::spatial::ComputeFileSha256Hex(meshPath, sha, &shaErr) ||
        sha != std::string(entry->sha256)) {
        std::fprintf(stderr, "[depth_budget_sweep] mesh '%s' fails its pinned SHA-256 (%s)\n",
                     o.mesh.c_str(), shaErr.c_str());
        return kExitFailure;
    }
    nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(meshPath);
    if (!loaded.ok || loaded.mesh.Empty()) {
        std::fprintf(stderr, "[depth_budget_sweep] mesh has no usable triangles: %s\n", meshPath.c_str());
        return kExitFailure;
    }
    const std::vector<Triangle>& tris = loaded.mesh.triangles;

    const BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    nosp::camera::OrbitParams params;
    params.count = o.directions;
    params.radiusMode = nosp::camera::RadiusMode::Shells;
    params.radiusScales = o.shells;
    // Shells mode: pose index = shell * directions + direction (same set of directions per shell).
    const std::vector<nosp::camera::OrbitPose> poses = nosp::camera::OrbitRig::Generate(bounds, params);
    const std::size_t dirs = static_cast<std::size_t>(o.directions);
    if (poses.size() != dirs * o.shells.size()) {
        std::fprintf(stderr, "[depth_budget_sweep] orbit generation returned %zu poses, expected %zu\n",
                     poses.size(), dirs * o.shells.size());
        return kExitFailure;
    }

    const std::filesystem::path outDir(o.outDir);
    std::error_code ec;
    std::filesystem::create_directories(outDir, ec);
    const std::string rowsPath = (outDir / "rows.csv").string();
    const std::string farPath = (outDir / "far_share.csv").string();
    const std::string rowsBPath = (outDir / "rows_b.csv").string();
    const bool wantA = o.modeA && !o.farShareOnly;
    const bool wantB = o.modeB && !o.farShareOnly;
    std::FILE* rows = wantA ? std::fopen(rowsPath.c_str(), "w") : nullptr;
    std::FILE* rowsB = wantB ? std::fopen(rowsBPath.c_str(), "w") : nullptr;
    std::FILE* farCsv = std::fopen(farPath.c_str(), "w");
    if (farCsv == nullptr || (wantA && rows == nullptr) || (wantB && rowsB == nullptr)) {
        std::fprintf(stderr, "[depth_budget_sweep] cannot open output under %s\n", o.outDir.c_str());
        if (rows != nullptr) std::fclose(rows);
        if (rowsB != nullptr) std::fclose(rowsB);
        if (farCsv != nullptr) std::fclose(farCsv);
        return kExitFailure;
    }
    if (rows != nullptr) {
        std::fprintf(rows,
                     "mesh,pose_index,shell,shell_scale,direction,d_near,d_far,status,root_axis,root_t,"
                     "plane_count,node_count,leaf_count,box_tests,tri_tests,cost_c,sah_cost,root_only_cost,"
                     "ratio_to_sah,sym_ref_c,sym_ref_planes,sym_ref_cost,ratio_to_sym_ref,budget_exact,"
                     "plane_gap,build_ms\n");
    }
    if (rowsB != nullptr) {
        std::fprintf(rowsB,
                     "mesh,pose_index,shell,shell_scale,direction,kind,near_param,far_param,status,"
                     "node_count,leaf_count,box_tests,tri_tests,cost_c,sah_cost,ratio_to_sah,"
                     "sym_ref_param,sym_ref_nodes,sym_ref_cost,ratio_to_sym_ref,budget_within_tol,"
                     "far_share,build_ms\n");
    }
    std::fprintf(farCsv,
                 "mesh,pose_index,shell,shell_scale,direction,near_is_left,box_root,box_near,box_far,"
                 "tri_near,tri_far,cost_root,cost_near,cost_far,cost_total,far_share\n");

    const BuildConfig base{}; // datagen defaults: leafSize 4, binCount 16, maxDepth 48
    nosp::camera::ViewpointProfilerConfig prof;
    prof.ct = 1.0f;
    prof.ci = 1.2f;

    std::vector<float> farShares;
    farShares.reserve(poses.size());
    std::size_t viewsDone = 0;
    for (std::size_t pi = 0; pi < poses.size(); ++pi) {
        const std::size_t shell = pi / dirs;
        const std::size_t direction = pi % dirs;
        const nosp::camera::OrbitPose& pose = poses[pi];
        const float scale = o.shells[shell];

        std::vector<Ray> rays;
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(
            pose.camera, static_cast<std::uint32_t>(o.rays), 1.0f, rays, 0u);
        if (rays.empty()) continue;
        std::vector<nosp::spatial::RayHit> hits(rays.size());

        // Symmetric SAH tree: the far-share diagnostic runs on it.
        BuildArena arena;
        const FlatBVH sah = SplitConstrainedBuilder::BuildDefaultSAH(tris, base, arena);
        const double sahCost =
            nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(sah, tris, rays, hits, prof).primaryCost;
        const FarShareStats fs = SidedSplitBuilder::MeasureFarShare(sah, tris, rays, pose.camera);
        farShares.push_back(static_cast<float>(fs.farShare));
        std::fprintf(farCsv, "%s,%zu,%zu,%.6g,%zu,%d,", o.mesh.c_str(), pi, shell,
                     static_cast<double>(scale), direction, fs.nearIsLeft ? 1 : 0);
        std::fprintf(farCsv, "%llu,%llu,%llu,%llu,%llu,",
                     static_cast<unsigned long long>(fs.boxRoot),
                     static_cast<unsigned long long>(fs.boxNear),
                     static_cast<unsigned long long>(fs.boxFar),
                     static_cast<unsigned long long>(fs.triNear),
                     static_cast<unsigned long long>(fs.triFar));
        WriteNumber(farCsv, fs.rootCost); std::fputc(',', farCsv);
        WriteNumber(farCsv, fs.nearCost); std::fputc(',', farCsv);
        WriteNumber(farCsv, fs.farCost);  std::fputc(',', farCsv);
        WriteNumber(farCsv, fs.totalCost); std::fputc(',', farCsv);
        WriteNumber(farCsv, fs.farShare, "%.6f");
        std::fputc('\n', farCsv);

        // Mode (B): view-optimal root, then per-side SAH granularity (rows_b.csv).
        if (rowsB != nullptr) {
            HierarchicalLabelerConfig lcfg0;
            lcfg0.nearDepth = 0;
            lcfg0.farDepth = 0;
            const HierarchicalLabel label0 =
                HierarchicalLabeler::LabelViewpointWithCachedRays(tris, pose.camera, bounds, rays, lcfg0);
            const bool haveRoot = label0.valid && !label0.nodes.empty() && !label0.nodes[0].isLeaf &&
                                  label0.nodes[0].axis >= 0 && label0.nodes[0].axis <= 2;
            struct BCell {
                bool ok = false;
                const char* status = "no_root_plane";
                std::uint64_t nodeCount = 0, leafCount = 0, boxTests = 0, triTests = 0;
                double cost = 0.0, buildMs = 0.0, farShare = std::nan("");
            };
            const std::vector<sw::GridPoint> grid = sw::EnumerateModeB();
            std::vector<BCell> bc(grid.size());
            if (haveRoot) {
                const SplitPlane rootPlane = SplitPlane::AxisAligned(label0.nodes[0].axis, bounds, label0.nodes[0].t);
                const std::vector<SplitConstrainedBuilder::PlaneNode> emptyTable;
                for (std::size_t gi = 0; gi < grid.size(); ++gi) {
                    BuildConfig nc = base;
                    BuildConfig fc = base;
                    if (grid[gi].kind == 0) {
                        nc.leafSize = static_cast<std::uint16_t>(grid[gi].nearParam);
                        fc.leafSize = static_cast<std::uint16_t>(grid[gi].farParam);
                    } else {
                        nc.maxDepth = static_cast<std::uint16_t>(grid[gi].nearParam);
                        fc.maxDepth = static_cast<std::uint16_t>(grid[gi].farParam);
                    }
                    SideBuildConfig sideCfg{ nc, fc };
                    SideInfo info{};
                    const auto t0 = std::chrono::steady_clock::now();
                    const FlatBVH bvh = SidedSplitBuilder::BuildWithSplitSided(
                        tris, rootPlane, pose.camera, sideCfg, emptyTable, arena, &info);
                    const auto t1 = std::chrono::steady_clock::now();
                    BCell& c = bc[gi];
                    c.buildMs = std::chrono::duration<double, std::milli>(t1 - t0).count();
                    if (info.degenerateRoot || !HasUsableRoot(bvh)) {
                        c.status = "degenerate_root";
                        continue;
                    }
                    const nosp::camera::ViewpointMetrics m =
                        nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(bvh, tris, rays, hits, prof);
                    c.ok = true;
                    c.status = "ok";
                    c.cost = m.primaryCost;
                    c.boxTests = m.boxTests;
                    c.triTests = m.triTests;
                    c.nodeCount = bvh.nodes.size();
                    c.leafCount = CountLeaves(bvh);
                    c.farShare = SidedSplitBuilder::MeasureFarShare(bvh, tris, rays, pose.camera).farShare;
                }
            }
            for (std::size_t gi = 0; gi < grid.size(); ++gi) {
                const sw::GridPoint& g = grid[gi];
                const BCell& c = bc[gi];
                // Equal-node-budget symmetric reference within the same family.
                std::vector<double> diagNodes;
                std::vector<std::size_t> diagIdx;
                for (std::size_t k = 0; k < grid.size(); ++k) {
                    if (grid[k].kind == g.kind && grid[k].nearParam == grid[k].farParam) {
                        diagNodes.push_back(bc[k].ok ? static_cast<double>(bc[k].nodeCount) : 0.0);
                        diagIdx.push_back(k);
                    }
                }
                const int pick = c.ok ? sw::PickNodeRef(diagNodes, static_cast<double>(c.nodeCount)) : -1;
                const BCell* ref = pick >= 0 ? &bc[diagIdx[static_cast<std::size_t>(pick)]] : nullptr;
                const double ratio = (c.ok && sahCost > 0.0) ? c.cost / sahCost : std::nan("");
                std::fprintf(rowsB, "%s,%zu,%zu,%.6g,%zu,%s,%d,%d,%s,", o.mesh.c_str(), pi, shell,
                             static_cast<double>(scale), direction, sw::ModeBKindName(g.kind), g.nearParam,
                             g.farParam, c.status);
                if (c.ok) {
                    std::fprintf(rowsB, "%llu,%llu,%llu,%llu,",
                                 static_cast<unsigned long long>(c.nodeCount),
                                 static_cast<unsigned long long>(c.leafCount),
                                 static_cast<unsigned long long>(c.boxTests),
                                 static_cast<unsigned long long>(c.triTests));
                    WriteNumber(rowsB, c.cost); std::fputc(',', rowsB);
                } else {
                    std::fputs(",,,,,", rowsB);
                }
                WriteNumber(rowsB, sahCost); std::fputc(',', rowsB);
                WriteNumber(rowsB, ratio); std::fputc(',', rowsB);
                if (ref != nullptr) {
                    const int refParam = grid[diagIdx[static_cast<std::size_t>(pick)]].nearParam;
                    std::fprintf(rowsB, "%d,%llu,", refParam, static_cast<unsigned long long>(ref->nodeCount));
                    WriteNumber(rowsB, ref->cost); std::fputc(',', rowsB);
                    WriteNumber(rowsB, ref->cost > 0.0 ? c.cost / ref->cost : std::nan(""));
                    std::fputs(",1,", rowsB);
                } else {
                    std::fputs(",,,,0,", rowsB);
                }
                WriteNumber(rowsB, c.farShare, "%.6f"); std::fputc(',', rowsB);
                WriteNumber(rowsB, c.ok ? c.buildMs : std::nan(""), "%.6g");
                std::fputc('\n', rowsB);
            }
        }

        if (rows == nullptr) { // mode A not requested (or far-share only)
            ++viewsDone;
            continue;
        }

        // Mode (A): labelled levels per side, all sixteen cells.
        std::array<std::array<Cell, kBudgetCount>, kBudgetCount> cells{};
        for (int dn = 0; dn < kBudgetCount; ++dn) {
            for (int df = 0; df < kBudgetCount; ++df) {
                Cell& c = cells[dn][df];
                HierarchicalLabelerConfig lcfg;
                lcfg.nearDepth = static_cast<std::uint32_t>(dn);
                lcfg.farDepth = static_cast<std::uint32_t>(df);
                const HierarchicalLabel label =
                    HierarchicalLabeler::LabelViewpointWithCachedRays(tris, pose.camera, bounds, rays, lcfg);
                if (!label.valid || label.nodes.empty() || label.nodes[0].isLeaf ||
                    label.nodes[0].axis < 0 || label.nodes[0].axis > 2) {
                    c.status = "no_root_plane";
                    continue;
                }
                for (const auto& node : label.nodes) {
                    if (!node.isLeaf) ++c.planeCount;
                }
                c.rootAxis = label.nodes[0].axis;
                c.rootT = label.nodes[0].t;

                const SplitPlane rootPlane = SplitPlane::AxisAligned(c.rootAxis, bounds, c.rootT);
                const std::vector<SplitConstrainedBuilder::PlaneNode> table =
                    SidedSplitBuilder::PlaneTableFromLabel(label);
                SideBuildConfig sideCfg{ base, base };
                SideInfo info{};
                const auto t0 = std::chrono::steady_clock::now();
                const FlatBVH bvh = SidedSplitBuilder::BuildWithSplitSided(
                    tris, rootPlane, pose.camera, sideCfg, table, arena, &info);
                const auto t1 = std::chrono::steady_clock::now();
                c.buildMs = std::chrono::duration<double, std::milli>(t1 - t0).count();
                if (info.degenerateRoot || !HasUsableRoot(bvh)) {
                    c.status = "degenerate_root";
                    continue;
                }
                const nosp::camera::ViewpointMetrics m =
                    nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(bvh, tris, rays, hits, prof);
                c.ok = true;
                c.status = "ok";
                c.cost = m.primaryCost;
                c.boxTests = m.boxTests;
                c.triTests = m.triTests;
                c.nodeCount = bvh.nodes.size();
                c.leafCount = CountLeaves(bvh);
            }
        }

        // Equal-budget symmetric reference: the largest c whose diagonal cell has
        // no more planes than this cell.
        for (int dn = 0; dn < kBudgetCount; ++dn) {
            for (int df = 0; df < kBudgetCount; ++df) {
                const Cell& c = cells[dn][df];
                int refC = -1;
                if (c.ok) {
                    for (int k = 0; k < kBudgetCount; ++k) {
                        const Cell& d = cells[k][k];
                        if (d.ok && d.planeCount <= c.planeCount) refC = k;
                    }
                }
                const bool haveRef = refC >= 0;
                const Cell* ref = haveRef ? &cells[refC][refC] : nullptr;
                const double rootOnly = cells[0][0].ok ? cells[0][0].cost : std::nan("");
                const double sahRatio = (c.ok && sahCost > 0.0) ? c.cost / sahCost : std::nan("");
                const double refRatio = (c.ok && ref != nullptr && ref->cost > 0.0) ? c.cost / ref->cost : std::nan("");

                std::fprintf(rows, "%s,%zu,%zu,%.6g,%zu,%d,%d,%s,", o.mesh.c_str(), pi, shell,
                             static_cast<double>(scale), direction, dn, df, c.status);
                if (c.ok) std::fprintf(rows, "%d,%.9g,", c.rootAxis, static_cast<double>(c.rootT));
                else std::fputs(",,", rows);
                if (c.ok) std::fprintf(rows, "%d,", c.planeCount); else std::fputc(',', rows);
                if (c.ok) {
                    std::fprintf(rows, "%llu,%llu,%llu,%llu,",
                                 static_cast<unsigned long long>(c.nodeCount),
                                 static_cast<unsigned long long>(c.leafCount),
                                 static_cast<unsigned long long>(c.boxTests),
                                 static_cast<unsigned long long>(c.triTests));
                    WriteNumber(rows, c.cost); std::fputc(',', rows);
                } else {
                    std::fputs(",,,,,", rows);
                }
                WriteNumber(rows, sahCost); std::fputc(',', rows);
                WriteNumber(rows, rootOnly); std::fputc(',', rows);
                WriteNumber(rows, sahRatio); std::fputc(',', rows);
                if (haveRef) std::fprintf(rows, "%d,%d,", refC, ref->planeCount); else std::fputs(",,", rows);
                if (haveRef) WriteNumber(rows, ref->cost);
                std::fputc(',', rows);
                WriteNumber(rows, refRatio); std::fputc(',', rows);
                if (haveRef) {
                    std::fprintf(rows, "%d,%d,", ref->planeCount == c.planeCount ? 1 : 0,
                                 c.planeCount - ref->planeCount);
                } else {
                    std::fputs(",,", rows);
                }
                WriteNumber(rows, c.ok ? c.buildMs : std::nan(""), "%.6g");
                std::fputc('\n', rows);
            }
        }
        ++viewsDone;
    }

    if (rows != nullptr) std::fclose(rows);
    if (rowsB != nullptr) std::fclose(rowsB);
    std::fclose(farCsv);

    std::sort(farShares.begin(), farShares.end());
    double median = std::nan("");
    if (!farShares.empty()) {
        const std::size_t mid = farShares.size() / 2;
        median = (farShares.size() % 2 == 1)
                     ? static_cast<double>(farShares[mid])
                     : 0.5 * (static_cast<double>(farShares[mid - 1]) + static_cast<double>(farShares[mid]));
    }
    std::printf("[depth_budget_sweep] mesh=%s views=%zu far_share_median=%.6f csv=%s%s\n",
                o.mesh.c_str(), viewsDone, median, farPath.c_str(),
                !wantA ? "" : (" rows=" + rowsPath).c_str());
    if (wantB) std::printf("[depth_budget_sweep] rows_b=%s\n", rowsBPath.c_str());
    if (o.report) {
        Options post = o;
        post.reportFrom = { o.outDir };
        post.pregateFrom.clear();
        post.paretoFrom.clear();
        return RunPostProcess(post);
    }
    return 0;
}
