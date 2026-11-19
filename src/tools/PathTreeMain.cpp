// nosp_path_tree -- CLI for one static path-weighted BVH per camera path
// (plan_path_specialized_partition.md, `path-files` + `path-tree-cli`).
//
//   nosp_path_tree write-path --kind great_circle|helix|front_arc|revisit [--mesh bunny|PATH]
//                             --frames F --out FILE.csv
//   nosp_path_tree build      --poses FILE --out FILE.nosppt [--mesh bunny|PATH] [--alpha 0.75]
//                             [--kmin 1] [--leaf-cold 64] [--rays 64] [--visual]
//                             [--csv FILE] [--per-frame-csv FILE] [--leaf-depth-csv FILE]
//                             [--alpha-sweep a1,a2,...] [--root-plane]
//   nosp_path_tree verify     --tree FILE.nosppt --poses FILE [--mesh bunny|PATH]
//
// build reports, on the same rays, C = Ct*boxTests + Ci*triTests for the path tree and
// for BuildDefaultSAH, on the Train rays (the frames of the pose file) and on the
// HalfFrame rays (the midpoint frames, D4 held-out). Nothing is claimed beyond the
// numbers printed.
//
// Report flags (all optional; without them the output is unchanged):
//   --csv FILE            one row per (tree, ray set): tree,alpha,raySet,rays,boxTests,triTests,
//                         cost,costRatioVsSah,leaves,maxDepth,buildMs. buildMs is WALL time
//                         (steady_clock) of the build call only. maxDepth is the deepest leaf.
//   --alpha-sweep LIST    one extra path tree per alpha (rows in every report file); --out still
//                         receives the tree for --alpha.
//   --per-frame-csv FILE  per path frame (Train rays): path-tree cost, SAH cost, ratio.
//   --leaf-depth-csv FILE depth, leafCount, primCount for SAH and every path tree.
//   --root-plane          also builds the 153 single-root-plane trees (3 axes x t=i/50), keeps the
//                         one with the lowest Train cost (ties: first), reports it as `root_plane`
//                         (its buildMs is the whole 153-candidate search). Slow; off by default.
// Report flags need no extra files: any of --csv / --per-frame-csv / --leaf-depth-csv enables the report.
//
// Not built: --visual (path-tree-visual) and the flythrough / pan generators (they need
// NeuralIndexDemoScene's DemoScene; see the backlog entry). Both are refused, exit 2.
//
// Exit codes: 0 ok; 1 internal error; 2 usage or refused input (bad arguments, mesh or
// pose sha256 mismatch, a rebuilt tree that differs from the file, a pose file with
// fewer than 2 poses, alpha outside [0, 1]); 3 I/O.

#include "nosp/camera/OrbitTrajectory.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/PathRaySet.hpp"
#include "nosp/spatial/PathTreeReport.hpp"
#include "nosp/spatial/PathTreeFile.hpp"
#include "nosp/spatial/PathWeightedBuilder.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SwapProvenance.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <array>
#include <chrono>
#include <fstream>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <map>
#include <span>
#include <sstream>
#include <string>
#include <vector>

namespace {

namespace fs = std::filesystem;
namespace sp = nosp::spatial;
namespace cam = nosp::camera;
namespace rnd = nosp::render;

constexpr int kExitOk = 0;
constexpr int kExitUsage = 2;
constexpr int kExitIo = 3;

constexpr long long kMaxFrames = 1000000;

int Fail(int code, const std::string& message) {
    std::fprintf(stderr, "nosp_path_tree: %s\n", message.c_str());
    return code;
}

int Usage(const std::string& message) {
    std::fprintf(stderr,
        "nosp_path_tree: %s\n"
        "usage:\n"
        "  nosp_path_tree write-path --kind great_circle|helix|front_arc|revisit [--mesh bunny|PATH]\n"
        "                            --frames F --out FILE.csv\n"
        "  nosp_path_tree build      --poses FILE --out FILE.nosppt [--mesh bunny|PATH] [--alpha 0.75]\n"
        "                            [--kmin 1] [--leaf-cold 64] [--rays 64] [--visual]\n"
        "                            [--csv FILE] [--per-frame-csv FILE] [--leaf-depth-csv FILE]\n"
        "                            [--alpha-sweep a1,a2,...] [--root-plane]\n"
        "  nosp_path_tree verify     --tree FILE.nosppt --poses FILE [--mesh bunny|PATH]\n",
        message.c_str());
    return kExitUsage;
}

// ---------------------------------------------------------------------------
// Arguments
// ---------------------------------------------------------------------------

class Args {
public:
    Args(int argc, char** argv, int first) {
        for (int i = first; i < argc; ++i) {
            const std::string tok = argv[i];
            if (tok.rfind("--", 0) != 0 || tok.size() <= 2) {
                malformed_ = true;
                continue;
            }
            std::string value;
            if (i + 1 < argc && std::string(argv[i + 1]).rfind("--", 0) != 0) {
                value = argv[++i];
            }
            opts_[tok.substr(2)] = value;
        }
    }

    [[nodiscard]] bool Malformed() const noexcept { return malformed_; }
    [[nodiscard]] bool Has(const std::string& key) const { return opts_.count(key) != 0; }

    [[nodiscard]] std::string Str(const std::string& key, const std::string& def = {}) const {
        const auto it = opts_.find(key);
        return it == opts_.end() ? def : it->second;
    }

    /// False when the value is present but not an integer.
    [[nodiscard]] bool Int(const std::string& key, long long def, long long& out) const {
        const auto it = opts_.find(key);
        if (it == opts_.end()) {
            out = def;
            return true;
        }
        char* end = nullptr;
        const long long v = std::strtoll(it->second.c_str(), &end, 10);
        if (end == it->second.c_str() || *end != '\0') return false;
        out = v;
        return true;
    }

    /// False when the value is present but not a finite number.
    [[nodiscard]] bool Num(const std::string& key, double def, double& out) const {
        const auto it = opts_.find(key);
        if (it == opts_.end()) {
            out = def;
            return true;
        }
        char* end = nullptr;
        const double v = std::strtod(it->second.c_str(), &end);
        if (end == it->second.c_str() || *end != '\0' || !std::isfinite(v)) return false;
        out = v;
        return true;
    }

private:
    std::map<std::string, std::string> opts_;
    bool malformed_ = false;
};

// ---------------------------------------------------------------------------
// Inputs
// ---------------------------------------------------------------------------

bool EnsureParentDir(const fs::path& file, std::string& err) {
    const fs::path parent = file.parent_path();
    if (parent.empty()) return true;
    std::error_code ec;
    fs::create_directories(parent, ec);
    if (ec) {
        err = "cannot create directory " + parent.string() + ": " + ec.message();
        return false;
    }
    return true;
}

struct MeshInput {
    std::string spec;
    std::vector<sp::Triangle> tris;
    BoundingBox bounds{};
    std::array<std::uint8_t, 32> sha{};
};

/// `bunny` is the canonical asset; any other value is a path (resolved by walking up if needed).
/// Same loader and triangle-byte hash as nosp_swap_scheduler, so fingerprints agree across tools.
int LoadMeshInput(const std::string& spec, MeshInput& out) {
    const std::string path = spec == "bunny" ? std::string(rnd::kBunnyAssetRelativePath) : spec;
    rnd::MeshLoadResult r = rnd::LoadObjMesh(path);
    if (!r.ok) {
        const std::string resolved = rnd::ResolveAssetPath(path);
        if (!resolved.empty()) r = rnd::LoadObjMesh(resolved);
    }
    if (!r.ok || r.mesh.Empty()) return Usage("cannot load a non-empty mesh from '" + spec + "'");
    out.spec = spec;
    out.bounds = r.mesh.bounds;
    out.tris = std::move(r.mesh.triangles);
    const auto* bytes = reinterpret_cast<const std::uint8_t*>(out.tris.data());
    const std::string hex = sp::ComputeSha256Hex(
        std::span<const std::uint8_t>(bytes, out.tris.size() * sizeof(sp::Triangle)));
    if (!sp::HexToDigest(hex, out.sha)) return Fail(kExitIo, "mesh sha256 digest failed");
    return kExitOk;
}

struct PoseInput {
    std::vector<cam::OrbitPose> poses;
    std::string hex;
    std::array<std::uint8_t, 32> sha{};
};

int LoadPoseInput(const std::string& path, PoseInput& out) {
    std::string err;
    if (!sp::ReadPosesCsv(fs::path(path), out.poses, err)) {
        return Usage("cannot read poses '" + path + "': " + err);
    }
    if (out.poses.empty()) return Usage("pose file '" + path + "' has no poses");
    if (!sp::ComputeFileSha256Hex(fs::path(path), out.hex, &err)) return Fail(kExitIo, err);
    if (!sp::HexToDigest(out.hex, out.sha)) return Fail(kExitIo, "pose sha256 digest failed");
    return kExitOk;
}

// ---------------------------------------------------------------------------
// write-path (path generators)
// ---------------------------------------------------------------------------

// Same definitions as nosp_swap_scheduler write-path (kept in step by hand: that
// code lives in an anonymous namespace and is not shared).
std::vector<cam::OrbitPose> MakeWritePathPoses(const std::string& kind, std::uint32_t frames,
                                               const BoundingBox& bounds) {
    if (kind == "helix") {
        cam::HelixParams hp;
        hp.count = static_cast<int>(frames);
        return cam::OrbitTrajectory::Helix(bounds, hp);
    }
    cam::GreatCircleParams gp;
    gp.count = static_cast<int>(kind == "great_circle" ? frames : 3 * frames);
    std::vector<cam::OrbitPose> circle = cam::OrbitTrajectory::GreatCircle(bounds, gp);
    if (kind == "great_circle") return circle;
    circle.resize(frames);  // front_arc: the first third of a 3F-pose circle, F frames
    if (kind == "front_arc") return circle;
    // revisit: forward along the arc, then back to its start (turnaround not repeated)
    std::vector<cam::OrbitPose> out = circle;
    for (std::uint32_t i = frames - 1; i > 0; --i) out.push_back(circle[i - 1]);
    return out;
}

int RunWritePath(const Args& a) {
    const std::string kind = a.Str("kind");
    const std::string meshSpec = a.Str("mesh", "bunny");
    long long frames = 0;
    if (!a.Int("frames", 0, frames)) return Usage("--frames must be an integer");
    const std::string outPath = a.Str("out");
    if (kind != "great_circle" && kind != "helix" && kind != "front_arc" && kind != "revisit") {
        return Usage("--kind must be great_circle, helix, front_arc or revisit");
    }
    if (frames < 2 || frames > kMaxFrames) return Usage("--frames must be in [2, 1000000]");
    if (outPath.empty()) return Usage("--out is required");

    MeshInput mesh;
    if (const int c = LoadMeshInput(meshSpec, mesh); c != kExitOk) return c;

    std::vector<cam::OrbitPose> poses = MakeWritePathPoses(kind, static_cast<std::uint32_t>(frames), mesh.bounds);
    for (std::size_t i = 0; i < poses.size(); ++i) poses[i].index = static_cast<int>(i);

    std::ostringstream comment;
    comment << "kind=" << kind << " mesh=" << meshSpec << " frames=" << poses.size()
            << " requested_frames=" << frames
            << " great_circle_inclination_deg=0 great_circle_phase_deg=0"
            << " helix_turns=4 helix_band_deg=80";
    std::string err;
    if (!EnsureParentDir(fs::path(outPath), err)) return Fail(kExitIo, err);
    if (!sp::WritePosesCsv(fs::path(outPath), poses, comment.str(), err)) return Fail(kExitIo, err);
    std::printf("wrote %zu poses (%s) to %s\n", poses.size(), kind.c_str(), outPath.c_str());
    return kExitOk;
}

// ---------------------------------------------------------------------------
// build / verify
// ---------------------------------------------------------------------------

/// Builder and file provenance for one tree; the Train ray set supplies the fingerprint.
sp::PathTreeProvenance MakeProvenance(const MeshInput& mesh, const PoseInput& poses,
                                      const sp::PathBuildConfig& cfg, const sp::PathRaySet& train,
                                      std::uint32_t gridResolution) {
    sp::PathTreeProvenance p;
    p.meshSha256 = mesh.sha;
    p.poseSha256 = poses.sha;
    p.trainRayFp = train.Fingerprint();
    p.alpha = cfg.alpha;
    p.kMin = cfg.kMin;
    p.leafSizeCold = cfg.leafSizeCold;
    p.leafSize = cfg.base.leafSize;
    p.binCount = cfg.base.binCount;
    p.maxDepth = cfg.base.maxDepth;
    p.traversalCost = cfg.base.traversalCost;
    p.intersectionCost = cfg.base.intersectionCost;
    p.gridResolution = gridResolution;
    p.frameCount = train.FrameCount();
    return p;
}

/// C = Ct*boxTests + Ci*triTests of one tree over one ray span (the ground-truth cost).
double TreeCost(const sp::FlatBVH& tree, std::span<const sp::Triangle> tris, std::span<const Ray> rays,
                const sp::BuildConfig& base) {
    const sp::TraversalStats stats = sp::TraceRaySet(tree, tris, rays);
    return sp::CompositeTraversalCost(stats, static_cast<double>(base.traversalCost),
                                      static_cast<double>(base.intersectionCost));
}

std::string Ratio(double numerator, double denominator) {
    if (!(denominator > 0.0)) return "n/a";
    std::ostringstream s;
    s.precision(6);
    s << numerator / denominator;
    return s.str();
}

using Clock = std::chrono::steady_clock;

double ElapsedMs(Clock::time_point t0) {
    return std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
}

/// One tree under report: label, alpha (negative = not applicable), tree, wall build time.
struct ReportTree {
    std::string name;
    double alpha = -1.0;
    sp::FlatBVH tree;
    double buildMs = 0.0;
};

std::string AlphaText(double alpha) { return alpha < 0.0 ? std::string() : sp::CsvNum(alpha); }

bool WriteTextFile(const std::string& path, const std::string& text, std::string& err) {
    if (!EnsureParentDir(fs::path(path), err)) return false;
    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    if (!f) { err = "cannot open " + path; return false; }
    f << text;
    f.flush();
    if (!f) { err = "write failed: " + path; return false; }
    return true;
}

/// Flag that takes a path: absent is fine; present without a value is not.
bool PathFlag(const Args& a, const std::string& key, std::string& out) {
    out = a.Str(key);
    return !a.Has(key) || !out.empty();
}

int RunBuild(const Args& a) {
    if (a.Has("visual")) return Fail(kExitUsage, "not built: path-tree-visual");

    const std::string posesPath = a.Str("poses");
    const std::string outPath = a.Str("out");
    const std::string meshSpec = a.Str("mesh", "bunny");
    double alpha = 0.75;
    long long kmin = 1;
    long long leafCold = 64;
    long long rays = 64;
    if (!a.Num("alpha", 0.75, alpha)) return Usage("--alpha must be a number");
    if (!a.Int("kmin", 1, kmin) || kmin < 0 || kmin > 1000000000LL) return Usage("--kmin must be an integer >= 0");
    if (!a.Int("leaf-cold", 64, leafCold) || leafCold < 1 || leafCold > 65535) return Usage("--leaf-cold must be an integer in [1, 65535]");
    if (!a.Int("rays", 64, rays)) return Usage("--rays must be an integer");
    if (posesPath.empty()) return Usage("--poses is required");
    if (outPath.empty()) return Usage("--out is required");
    if (!(alpha >= 0.0 && alpha <= 1.0)) return Usage("--alpha must lie in [0, 1]");
    if (rays < 16 || rays > 128) return Usage("--rays must be in [16, 128]");
    std::string csvPath, perFramePath, leafDepthPath;
    if (!PathFlag(a, "csv", csvPath)) return Usage("--csv needs a file path");
    if (!PathFlag(a, "per-frame-csv", perFramePath)) return Usage("--per-frame-csv needs a file path");
    if (!PathFlag(a, "leaf-depth-csv", leafDepthPath)) return Usage("--leaf-depth-csv needs a file path");
    std::vector<double> sweep;
    if (a.Has("alpha-sweep")) {
        std::string aerr;
        if (!sp::ParseAlphaList(a.Str("alpha-sweep"), sweep, aerr)) return Usage("--alpha-sweep: " + aerr);
    }
    const bool rootPlane = a.Has("root-plane");
    if (rootPlane && !a.Str("root-plane").empty()) return Usage("--root-plane takes no value");
    if ((rootPlane || !sweep.empty()) && csvPath.empty() && perFramePath.empty() && leafDepthPath.empty()) {
        return Usage("--alpha-sweep / --root-plane need --csv, --per-frame-csv or --leaf-depth-csv");
    }

    MeshInput mesh;
    if (const int c = LoadMeshInput(meshSpec, mesh); c != kExitOk) return c;
    PoseInput poses;
    if (const int c = LoadPoseInput(posesPath, poses); c != kExitOk) return c;
    if (poses.poses.size() < 2) return Usage("the path needs at least 2 poses (HalfFrame rays need midpoints)");

    std::string err;
    sp::PathRayConfig trainCfg;
    trainCfg.gridResolution = static_cast<std::uint32_t>(rays);
    trainCfg.mode = sp::PathRayMode::Train;
    sp::PathRaySet train;
    if (!sp::PathRaySet::Build(poses.poses, trainCfg, poses.hex, train, err)) return Usage(err);

    sp::PathRayConfig heldCfg = trainCfg;
    heldCfg.mode = sp::PathRayMode::HalfFrame;
    sp::PathRaySet held;
    if (!sp::PathRaySet::Build(poses.poses, heldCfg, poses.hex, held, err)) return Usage(err);

    sp::PathBuildConfig cfg;
    cfg.alpha = static_cast<float>(alpha);
    cfg.kMin = static_cast<std::uint32_t>(kmin);
    cfg.leafSizeCold = static_cast<std::uint16_t>(leafCold);

    sp::BuildArena arena;
    sp::FlatBVH pathTree;
    sp::PathBuildStats stats;
    const Clock::time_point tPath = Clock::now();
    if (!sp::PathWeightedBuilder::Build(mesh.tris, train.Rays(), cfg, arena, pathTree, err, &stats)) {
        return Usage(err);
    }
    const double pathMs = ElapsedMs(tPath);
    sp::FlatBVH sah;
    const Clock::time_point tSah = Clock::now();
    sp::SplitConstrainedBuilder::BuildDefaultSAH(mesh.tris, cfg.base, arena, sah);
    const double sahMs = ElapsedMs(tSah);

    const std::span<const sp::Triangle> tris(mesh.tris);
    const double trainPath = TreeCost(pathTree, tris, train.Rays(), cfg.base);
    const double trainSah = TreeCost(sah, tris, train.Rays(), cfg.base);
    const double heldPath = TreeCost(pathTree, tris, held.Rays(), cfg.base);
    const double heldSah = TreeCost(sah, tris, held.Rays(), cfg.base);

    std::printf("path_tree poses=%zu rays_per_frame=%u alpha=%.4f kmin=%u leaf_cold=%u\n",
                poses.poses.size(), train.RaysPerFrame(), static_cast<double>(cfg.alpha), cfg.kMin,
                static_cast<unsigned>(cfg.leafSizeCold));
    std::printf("train   C_path=%.6g C_sah=%.6g C_path/C_sah=%s\n", trainPath, trainSah,
                Ratio(trainPath, trainSah).c_str());
    std::printf("heldout C_path=%.6g C_sah=%.6g C_path/C_sah=%s (HalfFrame rays)\n", heldPath, heldSah,
                Ratio(heldPath, heldSah).c_str());
    std::printf("leaves  cold=%u hot=%u reference_hits=%llu\n", stats.coldLeaves, stats.hotLeaves,
                static_cast<unsigned long long>(stats.referenceHits));
    if (stats.referenceHits == 0) {
        std::printf("note: the path never hits the mesh; no gain is claimed\n");
    }

    // ---- optional report files (no effect on the output above) ----
    if (!csvPath.empty() || !perFramePath.empty() || !leafDepthPath.empty()) {
        std::vector<ReportTree> trees;
        trees.push_back({"sah", -1.0, std::move(sah), sahMs});
        trees.push_back({"path", alpha, pathTree, pathMs});  // copy: pathTree is saved below
        for (const double sa : sweep) {
            sp::PathBuildConfig sc = cfg;
            sc.alpha = static_cast<float>(sa);
            ReportTree rt;
            rt.name = "path";
            rt.alpha = sa;
            const Clock::time_point t0 = Clock::now();
            if (!sp::PathWeightedBuilder::Build(mesh.tris, train.Rays(), sc, arena, rt.tree, err)) return Usage(err);
            rt.buildMs = ElapsedMs(t0);
            trees.push_back(std::move(rt));
        }
        if (rootPlane) {
            double bestCost = 0.0;
            bool have = false;
            ReportTree best;
            const Clock::time_point t0 = Clock::now();
            for (int axis = 0; axis < 3; ++axis) {
                for (int i = 0; i <= 50; ++i) {
                    const sp::SplitPlane plane =
                        sp::SplitPlane::AxisAligned(axis, mesh.bounds, static_cast<float>(i) / 50.0f);
                    sp::FlatBVH t = sp::SplitConstrainedBuilder::BuildWithSplit(mesh.tris, plane, cfg.base, arena);
                    if (!sp::HasUsableRoot(t)) continue;  // degenerate plane fell back to a single leaf
                    const double c = TreeCost(t, tris, train.Rays(), cfg.base);
                    if (!have || c < bestCost) {
                        have = true;
                        bestCost = c;
                        best.tree = std::move(t);
                    }
                }
            }
            best.name = "root_plane";
            best.buildMs = ElapsedMs(t0);  // the whole 153-candidate search, not one build
            if (have) trees.push_back(std::move(best));
            else std::printf("note: no usable single root plane; root_plane omitted\n");
        }

        std::string csv = std::string(sp::kPathTreeCsvHeader) + "\n";
        std::string depthCsv = std::string(sp::kPathTreeLeafDepthHeader) + "\n";
        std::string frameCsv = std::string(sp::kPathTreePerFrameHeader) + "\n";
        struct Set { const char* name; const sp::PathRaySet* rs; };
        const Set sets[2] = {{"train", &train}, {"heldout", &held}};
        double sahSetCost[2];
        for (int s2 = 0; s2 < 2; ++s2) sahSetCost[s2] = TreeCost(trees[0].tree, tris, sets[s2].rs->Rays(), cfg.base);
        for (const ReportTree& rt : trees) {
            const std::vector<sp::DepthBin> hist = sp::LeafDepthHistogram(rt.tree);
            for (int s2 = 0; s2 < 2; ++s2) {
                const std::span<const Ray> r = sets[s2].rs->Rays();
                const sp::TraversalStats ts = sp::TraceRaySet(rt.tree, tris, r);
                const double cost = sp::CompositeTraversalCost(ts, static_cast<double>(cfg.base.traversalCost),
                                                               static_cast<double>(cfg.base.intersectionCost));
                csv += rt.name + "," + AlphaText(rt.alpha) + "," + sets[s2].name + "," +
                       std::to_string(r.size()) + "," + std::to_string(ts.boxTests) + "," +
                       std::to_string(ts.triTests) + "," + sp::CsvNum(cost) + "," +
                       sp::CsvRatio(cost, sahSetCost[s2]) + "," + std::to_string(sp::HistogramLeafTotal(hist)) +
                       "," + std::to_string(sp::HistogramMaxDepth(hist)) + "," + sp::CsvNum(rt.buildMs) + "\n";
            }
            for (const sp::DepthBin& b : hist) {
                depthCsv += rt.name + "," + AlphaText(rt.alpha) + "," + std::to_string(b.depth) + "," +
                            std::to_string(b.leafCount) + "," + std::to_string(b.primCount) + "\n";
            }
            if (!perFramePath.empty() && rt.name != "sah") {
                for (std::uint32_t f = 0; f < train.FrameCount(); ++f) {
                    const std::span<const Ray> fr = train.FrameRange(f, 1);
                    const double pc = TreeCost(rt.tree, tris, fr, cfg.base);
                    const double sc2 = TreeCost(trees[0].tree, tris, fr, cfg.base);
                    frameCsv += rt.name + "," + AlphaText(rt.alpha) + "," + std::to_string(f) + "," +
                                sp::CsvNum(pc) + "," + sp::CsvNum(sc2) + "," + sp::CsvRatio(pc, sc2) + "\n";
                }
            }
        }
        if (!csvPath.empty()) {
            if (!WriteTextFile(csvPath, csv, err)) return Fail(kExitIo, err);
            std::printf("wrote %s (buildMs is wall time)\n", csvPath.c_str());
        }
        if (!leafDepthPath.empty()) {
            if (!WriteTextFile(leafDepthPath, depthCsv, err)) return Fail(kExitIo, err);
            std::printf("wrote %s\n", leafDepthPath.c_str());
        }
        if (!perFramePath.empty()) {
            if (!WriteTextFile(perFramePath, frameCsv, err)) return Fail(kExitIo, err);
            std::printf("wrote %s\n", perFramePath.c_str());
        }
    }

    const sp::PathTreeProvenance prov = MakeProvenance(mesh, poses, cfg, train, trainCfg.gridResolution);
    if (!EnsureParentDir(fs::path(outPath), err)) return Fail(kExitIo, err);
    if (!sp::SavePathTree(fs::path(outPath), prov, pathTree, err)) return Fail(kExitIo, err);
    std::printf("wrote %s (%zu nodes, %zu primitives, %zu bytes)\n", outPath.c_str(), pathTree.nodes.size(),
                pathTree.primIndices.size(), sp::PathTreeFileSize(pathTree));
    return kExitOk;
}

int RunVerify(const Args& a) {
    const std::string treePath = a.Str("tree");
    const std::string posesPath = a.Str("poses");
    const std::string meshSpec = a.Str("mesh", "bunny");
    if (treePath.empty()) return Usage("--tree is required");
    if (posesPath.empty()) return Usage("--poses is required");
    if (!fs::exists(fs::path(treePath))) return Fail(kExitIo, "no such file: " + treePath);

    sp::PathTreeProvenance prov;
    sp::FlatBVH tree;
    std::string err;
    if (!sp::LoadPathTree(fs::path(treePath), prov, tree, err)) return Usage(err);

    MeshInput mesh;
    if (const int c = LoadMeshInput(meshSpec, mesh); c != kExitOk) return c;
    if (mesh.sha != prov.meshSha256) return Usage("mesh sha256 mismatch: the tree was built on another mesh");
    PoseInput poses;
    if (const int c = LoadPoseInput(posesPath, poses); c != kExitOk) return c;
    if (poses.sha != prov.poseSha256) return Usage("pose sha256 mismatch: the tree was built on another pose file");

    // Regenerate the Train rays from the provenance and rebuild; the file is accepted only
    // when the rebuilt tree encodes to exactly the bytes that were stored.
    sp::PathRayConfig trainCfg;
    trainCfg.gridResolution = prov.gridResolution;
    trainCfg.mode = sp::PathRayMode::Train;
    sp::PathRaySet train;
    if (!sp::PathRaySet::Build(poses.poses, trainCfg, poses.hex, train, err)) return Usage(err);
    if (train.Fingerprint() != prov.trainRayFp) return Usage("train ray fingerprint mismatch");

    sp::PathBuildConfig cfg;
    cfg.alpha = prov.alpha;
    cfg.kMin = prov.kMin;
    cfg.leafSizeCold = prov.leafSizeCold;
    cfg.base.leafSize = prov.leafSize;
    cfg.base.binCount = prov.binCount;
    cfg.base.maxDepth = prov.maxDepth;
    cfg.base.traversalCost = prov.traversalCost;
    cfg.base.intersectionCost = prov.intersectionCost;

    sp::BuildArena arena;
    sp::FlatBVH rebuilt;
    if (!sp::PathWeightedBuilder::Build(mesh.tris, train.Rays(), cfg, arena, rebuilt, err)) return Usage(err);
    if (sp::EncodePathTree(prov, rebuilt) != sp::EncodePathTree(prov, tree)) {
        return Usage("rebuilt tree differs from the stored tree (not the build this file claims)");
    }

    std::printf("ok %s: nodes=%zu primitives=%zu alpha=%.4f; provenance matches mesh and poses; "
                "rebuild is byte-identical\n",
                treePath.c_str(), tree.nodes.size(), tree.primIndices.size(), static_cast<double>(prov.alpha));
    return kExitOk;
}

} // namespace

int main(int argc, char** argv) {
    if (argc < 2) return Usage("missing command (write-path, build or verify)");
    const std::string cmd = argv[1];
    const Args a(argc, argv, 2);
    if (a.Malformed()) return Usage("options must be --name [value]");
    if (cmd == "write-path") return RunWritePath(a);
    if (cmd == "build") return RunBuild(a);
    if (cmd == "verify") return RunVerify(a);
    return Usage("unknown command '" + cmd + "'");
}
