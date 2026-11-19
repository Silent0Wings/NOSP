// nosp_swap_scheduler -- CLI of plan_path_segment_swap_scheduler.md (Stage 2 Item 8).
//
//   nosp_swap_scheduler write-path --kind great_circle|helix|front_arc|revisit [--mesh bunny|PATH]
//                                  --frames F --out FILE.csv
//   nosp_swap_scheduler build      --poses FILE --out DIR [--mesh bunny|PATH] [--segments 64] [--alpha 0.75]
//                                  [--rays 64] [--threads T] [--k 5] [--smoke]
//   nosp_swap_scheduler label      --bucket FILE --poses FILE --out DIR [--mesh bunny|PATH] [--runs 64]
//                                  [--val 8] [--heldout 32] [--lambda L | --lambda-sweep] [--store disk|ram]
//                                  [--horizon 8] [--load-reps 31] [--load-ms FILE] [--quick] [--allow-battery]
//   nosp_swap_scheduler gate1      --dataset FILE [FILE ...] --out DIR
//   nosp_swap_scheduler eval       --dataset FILE --bucket FILE --poses FILE --onnx MODEL.onnx --out DIR
//                                  [--mesh bunny|PATH] [--policy network|lookup]
//
// Seed blocks (disjoint): train 0.., validation 10000.., held-out test 20000..;
// --runs, --val and --heldout are each at most 10000.
//
// Exit codes: 0 ok / PASS; 1 internal error; 2 usage or refused input (bad
// arguments, fingerprint mismatch, battery power, unreadable pose file, a
// dataset/ONNX pairing that does not match, a regenerated run whose frame count
// differs, more than 10 % of held-out runs skipped); 3 I/O; 4 Gate 1 NOTHING TO LEARN.

#include "PowerStatus.hpp"

#include "nosp/camera/OrbitTrajectory.hpp"
#include "nosp/neural/OnnxMetadata.hpp"
#include "nosp/neural/SwapScheduler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/PathPerturber.hpp"
#include "nosp/spatial/PathRaySet.hpp"
#include "nosp/spatial/PathSegmentation.hpp"
#include "nosp/spatial/PathWeightedBuilder.hpp"
#include "nosp/spatial/SegmentCostMatrix.hpp"
#include "nosp/spatial/SwapBucket.hpp"
#include "nosp/spatial/SwapDataset.hpp"
#include "nosp/spatial/SwapProvenance.hpp"
#include "nosp/spatial/SwapScheduleOracle.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <limits>
#include <map>
#include <memory>
#include <span>
#include <sstream>
#include <stdexcept>
#include <string>
#include <system_error>
#include <thread>
#include <utility>
#include <vector>

namespace {

namespace fs = std::filesystem;
namespace sp = nosp::spatial;
namespace cam = nosp::camera;
namespace nn = nosp::neural;
namespace rnd = nosp::render;

using Clock = std::chrono::steady_clock;

constexpr int kExitOk = 0;
constexpr int kExitError = 1;
constexpr int kExitUsage = 2;
constexpr int kExitIo = 3;
constexpr int kExitNothingToLearn = 4;

constexpr double kGateThreshold = 0.01;     // D8: 1 % pooled gain
constexpr double kFrameMs = 1000.0 / 60.0;  // D4: 60 fps
constexpr std::uint32_t kValSeedBase = 10000;   // label: validation seeds
constexpr std::uint32_t kTestSeedBase = 20000;  // label: held-out test seeds
constexpr std::uint32_t kMaxRunsPerSeedBlock = 10000;  // train 0.., val 10000.., test 20000.. never overlap
constexpr double kMaxSkippedFraction = 0.10;  // gate1 refuses when more than this share of R2Test runs is skipped
constexpr std::uint32_t kMaxFrames = 1000000;
constexpr std::array<double, 5> kLambdaSweep{ 0.0, 0.25, 1.0, 4.0, 16.0 };  // D2 multipliers
constexpr std::size_t kRegimeCount = 5;
// Indexed by static_cast<size_t>(SwapRegime).
constexpr std::array<const char*, kRegimeCount> kRegimeNames{ "R1NominalTrain", "R1HalfFrameTest", "R2Train",
                                                              "R2Val", "R2Test" };

// ---------------------------------------------------------------------------
// Messages and arguments
// ---------------------------------------------------------------------------

void PrintUsage() {
    std::fprintf(stderr,
        "usage:\n"
        "  nosp_swap_scheduler write-path --kind great_circle|helix|front_arc|revisit [--mesh bunny|PATH]\n"
        "                                 --frames F --out FILE.csv\n"
        "  nosp_swap_scheduler build --poses FILE --out DIR [--mesh bunny|PATH] [--segments 64] [--alpha 0.75]\n"
        "                            [--rays 64] [--threads T] [--k 5] [--smoke]\n"
        "  nosp_swap_scheduler label --bucket FILE --poses FILE --out DIR [--mesh bunny|PATH] [--runs 64]\n"
        "                            [--val 8] [--heldout 32] [--lambda L | --lambda-sweep] [--store disk|ram]\n"
        "                            [--horizon 8] [--load-reps 31] [--load-ms FILE] [--quick] [--allow-battery]\n"
        "                            seed blocks are disjoint: train 0.., val 10000.., test 20000..\n"
        "                            (--runs, --val and --heldout must each be in [0, 10000])\n"
        "  nosp_swap_scheduler gate1 --dataset FILE [FILE ...] --out DIR\n"
        "  nosp_swap_scheduler eval  --dataset FILE --bucket FILE --poses FILE [--onnx MODEL.onnx] --out DIR\n"
        "                            [--mesh bunny|PATH] [--policy network|lookup]\n");
}

int Usage(const std::string& why) {
    std::fprintf(stderr, "nosp_swap_scheduler: %s\n", why.c_str());
    PrintUsage();
    return kExitUsage;
}

int Fail(int code, const std::string& msg) {
    std::fprintf(stderr, "nosp_swap_scheduler: %s\n", msg.c_str());
    return code;
}

/// `--key value...` and bare `--flag` arguments. argv[0] and the subcommand are skipped.
class Args {
public:
    Args(int argc, char** argv) {
        for (int i = 2; i < argc; ++i) {
            const std::string a = argv[i];
            if (a.rfind("--", 0) == 0) {
                key_ = a.substr(2);
                values_.emplace(key_, std::vector<std::string>{});
            } else if (key_.empty()) {
                bad_ = true;  // a value with no preceding flag
            } else {
                values_[key_].push_back(a);
            }
        }
    }

    [[nodiscard]] bool Has(const std::string& k) const { return values_.count(k) != 0; }

    [[nodiscard]] std::string Str(const std::string& k, const std::string& def = {}) const {
        const auto it = values_.find(k);
        if (it == values_.end() || it->second.empty()) return def;
        return it->second.front();
    }

    [[nodiscard]] const std::vector<std::string>& All(const std::string& k) const {
        static const std::vector<std::string> kNone;
        const auto it = values_.find(k);
        return it == values_.end() ? kNone : it->second;
    }

    long long Int(const std::string& k, long long def) {
        const std::string s = Str(k);
        if (s.empty()) return def;
        try {
            std::size_t pos = 0;
            const long long v = std::stoll(s, &pos);
            if (pos == s.size()) return v;
        } catch (const std::exception&) {
        }
        bad_ = true;
        return def;
    }

    double Num(const std::string& k, double def) {
        const std::string s = Str(k);
        if (s.empty()) return def;
        try {
            std::size_t pos = 0;
            const double v = std::stod(s, &pos);
            if (pos == s.size()) return v;
        } catch (const std::exception&) {
        }
        bad_ = true;
        return def;
    }

    [[nodiscard]] bool Bad() const { return bad_; }

private:
    std::map<std::string, std::vector<std::string>> values_;
    std::string key_;
    bool bad_ = false;
};

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

double Quantile(std::vector<double> v, double q) {
    if (v.empty()) return std::numeric_limits<double>::quiet_NaN();
    std::sort(v.begin(), v.end());
    const double pos = std::clamp(q, 0.0, 1.0) * double(v.size() - 1);
    const auto lo = static_cast<std::size_t>(std::floor(pos));
    const std::size_t hi = (std::min)(lo + 1, v.size() - 1);
    const double t = pos - double(lo);
    return v[lo] * (1.0 - t) + v[hi] * t;
}

double SecondsSince(Clock::time_point t0) {
    return std::chrono::duration<double>(Clock::now() - t0).count();
}

/// 1 - num / den: the pooled gain of `num` over the baseline `den` (positive = better).
double Gain(double num, double den) {
    return den > 0.0 ? 1.0 - num / den : std::numeric_limits<double>::quiet_NaN();
}

std::string Fmt6(double v) {
    if (!std::isfinite(v)) return "nan";
    char buf[64];
    std::snprintf(buf, sizeof buf, "%.6f", v);
    return buf;
}

std::string FormatLambda(double x) {
    std::ostringstream o;
    o << x;  // 0, 0.25, 1, 4, 16
    return o.str();
}

/// Whole-string finite double; false on any trailing text or overflow.
bool ParseDouble(const std::string& s, double& out) {
    try {
        std::size_t pos = 0;
        out = std::stod(s, &pos);
        return pos == s.size() && std::isfinite(out);
    } catch (const std::exception&) {
        return false;
    }
}

/// Whole-string unsigned decimal; false on signs, trailing text or overflow.
bool ParseUnsigned(const std::string& s, std::uint64_t& out) {
    if (s.empty() || s[0] < '0' || s[0] > '9') return false;
    try {
        std::size_t pos = 0;
        out = std::stoull(s, &pos);
        return pos == s.size();
    } catch (const std::exception&) {
        return false;
    }
}

/// Splits one CSV line on commas (no quoting: the files written here have none).
std::vector<std::string> SplitCsvLine(std::string line) {
    if (!line.empty() && line.back() == '\r') line.pop_back();
    std::vector<std::string> cells;
    std::istringstream in(line);
    std::string cell;
    while (std::getline(in, cell, ',')) cells.push_back(cell);
    return cells;
}

/// Index of the column called `name`, or -1.
int ColumnIndex(const std::vector<std::string>& columns, const std::string& name) {
    for (std::size_t i = 0; i < columns.size(); ++i) {
        if (columns[i] == name) return static_cast<int>(i);
    }
    return -1;
}

bool EnsureDir(const fs::path& dir, std::string& err) {
    std::error_code ec;
    fs::create_directories(dir, ec);
    if (ec) {
        err = "cannot create " + dir.string() + ": " + ec.message();
        return false;
    }
    return true;
}

bool EnsureParentDir(const fs::path& file, std::string& err) {
    const fs::path parent = file.parent_path();
    return parent.empty() ? true : EnsureDir(parent, err);
}

bool WriteTextFile(const fs::path& file, const std::string& text, std::string& err) {
    std::ofstream out(file, std::ios::binary | std::ios::trunc);
    if (!out) {
        err = "cannot open " + file.string() + " for writing";
        return false;
    }
    out << text;
    if (!out) {
        err = "write failed: " + file.string();
        return false;
    }
    return true;
}

// ---------------------------------------------------------------------------
// Mesh and pose inputs (fingerprints: plan rule 9)
// ---------------------------------------------------------------------------

struct MeshInput {
    std::string spec;
    std::string path;
    std::vector<sp::Triangle> tris;
    BoundingBox bounds{};
    Vector3 center{};
    float radius = 0.0f;
    std::array<std::uint8_t, 32> sha{};
};

/// `bunny` is the canonical asset; any other value is a path (resolved by walking up if needed).
int LoadMeshInput(const std::string& spec, MeshInput& out) {
    const std::string path = spec == "bunny" ? std::string(rnd::kBunnyAssetRelativePath) : spec;
    rnd::MeshLoadResult r = rnd::LoadObjMesh(path);
    if (!r.ok) {
        const std::string resolved = rnd::ResolveAssetPath(path);
        if (!resolved.empty()) r = rnd::LoadObjMesh(resolved);
    }
    if (!r.ok || r.mesh.Empty()) return Fail(kExitUsage, "cannot load a non-empty mesh from '" + spec + "'");
    out.spec = spec;
    out.path = r.path;
    out.bounds = r.mesh.bounds;
    out.center = r.mesh.Center();
    out.radius = r.mesh.BoundingRadius();
    if (!(out.radius > 0.0f) || !std::isfinite(out.radius)) return Fail(kExitUsage, "mesh radius is not positive");
    out.tris = std::move(r.mesh.triangles);
    const auto* bytes = reinterpret_cast<const std::uint8_t*>(out.tris.data());
    const std::string hex = sp::ComputeSha256Hex(
        std::span<const std::uint8_t>(bytes, out.tris.size() * sizeof(sp::Triangle)));
    if (!sp::HexToDigest(hex, out.sha)) return Fail(kExitIo, "mesh sha256 digest failed");
    return kExitOk;
}

struct PoseInput {
    std::string path;
    std::vector<cam::OrbitPose> poses;
    std::string hex;
    std::array<std::uint8_t, 32> sha{};
};

int LoadPoseInput(const std::string& path, PoseInput& out) {
    out.path = path;
    std::string err;
    if (!sp::ReadPosesCsv(fs::path(path), out.poses, err)) {
        return Fail(kExitUsage, "cannot read poses '" + path + "': " + err);
    }
    if (out.poses.empty()) return Fail(kExitUsage, "pose file '" + path + "' has no poses");
    if (!sp::ComputeFileSha256Hex(fs::path(path), out.hex, &err)) return Fail(kExitIo, err);
    if (!sp::HexToDigest(out.hex, out.sha)) return Fail(kExitIo, "pose sha256 digest failed");
    return kExitOk;
}

// ---------------------------------------------------------------------------
// write-path
// ---------------------------------------------------------------------------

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

int RunWritePath(Args& a) {
    const std::string kind = a.Str("kind");
    const std::string meshSpec = a.Str("mesh", "bunny");
    const long long frames = a.Int("frames", 0);
    const std::string outPath = a.Str("out");
    if (a.Bad()) return Usage("malformed numeric argument");
    if (kind != "great_circle" && kind != "helix" && kind != "front_arc" && kind != "revisit") {
        return Usage("--kind must be great_circle, helix, front_arc or revisit");
    }
    if (frames < 2 || frames > static_cast<long long>(kMaxFrames)) return Usage("--frames must be in [2, 1000000]");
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
// build
// ---------------------------------------------------------------------------

int RunBuild(Args& a) {
    const std::string posesPath = a.Str("poses");
    const std::string meshSpec = a.Str("mesh", "bunny");
    const std::string outDir = a.Str("out");
    const bool smoke = a.Has("smoke");
    long long segments = a.Int("segments", 64);
    const double alpha = a.Num("alpha", 0.75);
    long long rays = a.Int("rays", 64);
    const long long threads = a.Int("threads", static_cast<long long>((std::max)(1u, std::thread::hardware_concurrency())));
    const long long k = a.Int("k", static_cast<long long>(sp::kSwapBucketK));
    if (smoke) {
        segments = 16;
        rays = 16;
    }
    if (a.Bad()) return Usage("malformed numeric argument");
    if (posesPath.empty() || outDir.empty()) return Usage("--poses and --out are required");
    if (segments < 1 || segments > 65535) return Usage("--segments must be in [1, 65535]");
    if (rays < 16 || rays > 128) return Usage("--rays must be in [16, 128]");
    if (!(alpha >= 0.0 && alpha <= 1.0)) return Usage("--alpha must be in [0, 1]");
    if (threads < 1 || threads > 256) return Usage("--threads must be in [1, 256]");
    if (k < 1 || k > static_cast<long long>(sp::kMaxSwapTrees)) return Usage("--k must be in [1, 5]");

    MeshInput mesh;
    if (const int c = LoadMeshInput(meshSpec, mesh); c != kExitOk) return c;
    PoseInput poses;
    if (const int c = LoadPoseInput(posesPath, poses); c != kExitOk) return c;

    const auto segCount = static_cast<std::uint32_t>(segments);
    const auto gridRes = static_cast<std::uint32_t>(rays);
    const auto threadCount = static_cast<std::uint32_t>(threads);
    std::string err;

    const Clock::time_point tStart = Clock::now();
    sp::SegmentationConfig segCfg;
    segCfg.segments = segCount;
    sp::PathSegmentation seg;
    if (!sp::PathSegmentation::Build(poses.poses, mesh.radius, segCfg, seg, err)) {
        return Fail(kExitUsage, "segmentation refused: " + err);
    }
    const double tSegmentation = SecondsSince(tStart);

    const Clock::time_point tRays0 = Clock::now();
    sp::PathRayConfig rayCfg;
    rayCfg.gridResolution = gridRes;
    sp::PathRaySet rayset;
    if (!sp::PathRaySet::Build(poses.poses, rayCfg, poses.hex, rayset, err)) {
        return Fail(kExitUsage, "ray set refused: " + err);
    }
    const double tRays = SecondsSince(tRays0);

    sp::SwapProvenance prov;
    prov.meshSha256 = mesh.sha;
    prov.poseSha256 = poses.sha;
    prov.segmentationFp = seg.Fingerprint();
    prov.rayFp = rayset.Fingerprint();
    prov.segments = seg.SegmentCount();
    prov.gridResolution = gridRes;
    prov.alpha = static_cast<float>(alpha);
    prov.kMin = 1;
    prov.builderKind = 0;  // PathWeightedBuilder

    sp::SegmentCostConfig costCfg;
    costCfg.build.alpha = static_cast<float>(alpha);
    costCfg.build.kMin = 1;

    const Clock::time_point tMatrix0 = Clock::now();
    sp::SegmentCostMatrix matrix;
    if (!sp::SegmentCostMatrix::Compute(mesh.tris, rayset, seg, costCfg, prov, threadCount, matrix, err)) {
        return Fail(kExitError, "cost matrix failed: " + err);
    }
    const double tMatrix = SecondsSince(tMatrix0);

    if (!EnsureDir(fs::path(outDir), err)) return Fail(kExitIo, err);
    if (!matrix.Save(fs::path(outDir) / "cost_matrix.nospscm", err)) return Fail(kExitIo, err);

    const Clock::time_point tBucket0 = Clock::now();
    sp::SwapBucket bucket;
    std::vector<sp::FlatBVH> trees;
    if (!sp::BuildSwapBucket(mesh.tris, rayset, seg, matrix, costCfg, static_cast<std::uint32_t>(k), bucket, trees,
                             err)) {
        return Fail(kExitError, "bucket build failed: " + err);
    }
    const double tBucket = SecondsSince(tBucket0);

    const Clock::time_point tSave0 = Clock::now();
    if (!sp::SaveSwapBucket(fs::path(outDir) / "bucket.nospswb", bucket, trees, err)) return Fail(kExitIo, err);
    const double tSave = SecondsSince(tSave0);
    const double tTotal = SecondsSince(tStart);

    nlohmann::json entries = nlohmann::json::array();
    for (const sp::SwapBucketEntry& e : bucket.entries) {
        entries.push_back(nlohmann::json{ { "medoid_segment", e.medoidSegment },
                                          { "pooled_tree_kept", (e.flags & 1u) != 0u },
                                          { "whole_path_reference", (e.flags & 2u) != 0u },
                                          { "bytes", e.byteSize },
                                          { "crc32", e.crc32 } });
    }
    nlohmann::json j;
    j["tool"] = "nosp_swap_scheduler";
    j["subcommand"] = "build";
    j["smoke"] = smoke;
    j["mesh"] = meshSpec;
    j["mesh_path"] = mesh.path;
    j["mesh_sha256"] = sp::DigestToHex(mesh.sha);
    j["pose_file"] = posesPath;
    j["pose_sha256"] = poses.hex;
    j["frames_N_path"] = poses.poses.size();
    j["segments_N"] = seg.SegmentCount();
    j["K"] = bucket.k;
    j["alpha"] = alpha;
    j["grid_resolution_M"] = gridRes;
    j["threads"] = threadCount;
    j["builder"] = "PathWeightedBuilder";
    j["ct"] = costCfg.ct;
    j["ci"] = costCfg.ci;
    j["segmentation_fp"] = sp::DigestToHex(prov.segmentationFp);
    j["ray_fp"] = sp::DigestToHex(prov.rayFp);
    j["group_of_segment"] = bucket.group;
    j["entries"] = entries;
    j["timings_s"] = nlohmann::json{ { "segmentation", tSegmentation }, { "rays", tRays },
                                     { "cost_matrix", tMatrix }, { "bucket", tBucket },
                                     { "save", tSave }, { "total", tTotal } };
    j["power_ac_line_status"] = nosp::tools::AcLineStatus();
    if (!WriteTextFile(fs::path(outDir) / "provenance.json", j.dump(2) + "\n", err)) return Fail(kExitIo, err);

    std::printf("build: N=%u segments, M=%u rays/side, alpha=%.3f, K=%u trees + whole path, %.2f s total\n",
                seg.SegmentCount(), gridRes, alpha, bucket.k, tTotal);
    for (std::size_t i = 0; i < bucket.entries.size(); ++i) {
        const sp::SwapBucketEntry& e = bucket.entries[i];
        std::printf("  entry %zu: medoid=%u flags=%u bytes=%llu\n", i, e.medoidSegment, e.flags,
                    static_cast<unsigned long long>(e.byteSize));
    }
    std::printf("wrote %s\n", (fs::path(outDir) / "bucket.nospswb").string().c_str());
    return kExitOk;
}

// ---------------------------------------------------------------------------
// Bucket verification and the nominal reference (shared by label and eval)
// ---------------------------------------------------------------------------

/// One path's frames: poses, its segmentation and its Train ray set.
struct RunCase {
    sp::SwapRegime regime = sp::SwapRegime::R1NominalTrain;
    std::uint32_t seed = 0;
    std::vector<cam::OrbitPose> poses;
    sp::PathSegmentation seg;
    sp::PathRaySet rays;
};

std::size_t RegimeIndex(sp::SwapRegime r) { return static_cast<std::size_t>(r); }

/// { "R1NominalTrain": n, ... } for the five regimes, in enum order.
template <typename T>
nlohmann::json RegimeCountsJson(const std::array<T, kRegimeCount>& counts) {
    nlohmann::json out = nlohmann::json::object();
    for (std::size_t r = 0; r < kRegimeCount; ++r) out[kRegimeNames[r]] = counts[r];
    return out;
}

/// Builds the nominal case from the pose file and computes the provenance
/// fingerprints the bucket must carry (segments and grid from `base`).
int BuildReference(const sp::SwapProvenance& base, const MeshInput& mesh, const PoseInput& poses,
                   RunCase& nominal, sp::SwapProvenance& expected) {
    std::string err;
    sp::SegmentationConfig segCfg;
    segCfg.segments = base.segments;
    if (!sp::PathSegmentation::Build(poses.poses, mesh.radius, segCfg, nominal.seg, err)) {
        return Fail(kExitUsage, "nominal segmentation refused: " + err);
    }
    nominal.regime = sp::SwapRegime::R1NominalTrain;
    nominal.seed = 0;
    nominal.poses = poses.poses;
    sp::PathRayConfig rayCfg;
    rayCfg.gridResolution = base.gridResolution;
    if (!sp::PathRaySet::Build(poses.poses, rayCfg, poses.hex, nominal.rays, err)) {
        return Fail(kExitUsage, "nominal ray set refused: " + err);
    }
    expected = base;
    expected.meshSha256 = mesh.sha;
    expected.poseSha256 = poses.sha;
    expected.segmentationFp = nominal.seg.Fingerprint();
    expected.rayFp = nominal.rays.Fingerprint();
    return kExitOk;
}

/// R1 half-frame case: F-1 midpoints; half-frame f sits at the mean nominal arc of frames f and f+1.
bool MakeHalfCase(const PoseInput& poses, const sp::PathSegmentation& nominalSeg, std::uint32_t grid,
                  RunCase& out, std::string& err) {
    out.regime = sp::SwapRegime::R1HalfFrameTest;
    out.seed = 0;
    out.poses = sp::HalfFramePath(poses.poses);
    if (out.poses.empty()) {
        err = "half-frame path needs at least two poses";
        return false;
    }
    const auto arc = nominalSeg.FrameArc();
    const std::size_t count = out.poses.size();
    std::vector<std::uint32_t> frameSeg(count);
    std::vector<float> frameArc(count);
    for (std::size_t f = 0; f < count; ++f) {
        const float a = 0.5f * (arc[f] + arc[f + 1]);
        frameArc[f] = a;
        frameSeg[f] = nominalSeg.SegmentOfArc(a);
    }
    if (!sp::PathSegmentation::FromFrameSegments(frameSeg, frameArc, nominalSeg.SegmentCount(), out.seg, err)) {
        return false;
    }
    sp::PathRayConfig rayCfg;
    rayCfg.gridResolution = grid;
    rayCfg.mode = sp::PathRayMode::HalfFrame;
    return sp::PathRaySet::Build(poses.poses, rayCfg, poses.hex, out.rays, err);
}

/// R2 perturbed run: PerturbPath(seed); each frame's nominal position is the lerp of the nominal arc at u.
bool MakePerturbedCase(sp::SwapRegime regime, std::uint32_t seed, const PoseInput& poses,
                       const sp::PathSegmentation& nominalSeg, float radius, std::uint32_t grid, RunCase& out,
                       std::string& err) {
    out.regime = regime;
    out.seed = seed;
    std::vector<float> u;
    out.poses = sp::PerturbPath(poses.poses, radius, sp::PerturbConfig{}, seed, &u);
    if (out.poses.empty() || u.size() != out.poses.size()) {
        err = "perturbed run is empty";
        return false;
    }
    const auto nArc = nominalSeg.FrameArc();
    const std::size_t nf = nArc.size();
    const std::size_t count = out.poses.size();
    std::vector<std::uint32_t> frameSeg(count);
    std::vector<float> frameArc(count);
    for (std::size_t f = 0; f < count; ++f) {
        const float uf = std::clamp(u[f], 0.0f, float(nf - 1));
        const std::size_t i = (std::min)(static_cast<std::size_t>(std::floor(uf)), nf - 1);
        const std::size_t j = (std::min)(i + 1, nf - 1);
        const float t = uf - float(i);
        const float a = std::clamp(nArc[i] + (nArc[j] - nArc[i]) * t, 0.0f, 1.0f);
        frameArc[f] = a;
        frameSeg[f] = nominalSeg.SegmentOfArc(a);
    }
    if (!sp::PathSegmentation::FromFrameSegments(frameSeg, frameArc, nominalSeg.SegmentCount(), out.seg, err)) {
        return false;
    }
    sp::PathRayConfig rayCfg;
    rayCfg.gridResolution = grid;
    return sp::PathRaySet::Build(out.poses, rayCfg, "", out.rays, err);
}

/// Dispatches on the regime. The nominal case is BuildReference's output (never built here).
bool BuildRunCase(sp::SwapRegime regime, std::uint32_t seed, const PoseInput& poses,
                  const sp::PathSegmentation& nominalSeg, float radius, std::uint32_t grid, RunCase& out,
                  std::string& err) {
    if (regime == sp::SwapRegime::R1HalfFrameTest) return MakeHalfCase(poses, nominalSeg, grid, out, err);
    if (regime == sp::SwapRegime::R1NominalTrain) {
        err = "the nominal case comes from BuildReference";
        return false;
    }
    return MakePerturbedCase(regime, seed, poses, nominalSeg, radius, grid, out, err);
}

/// Opens the bucket header only (no expectation), for K, N and the stored provenance.
int ProbeBucket(const fs::path& path, sp::BucketStore store, sp::SwapBucket& header) {
    sp::SwapBucketFile probe;
    std::string err;
    if (!probe.Open(path, store, nullptr, err)) return Fail(kExitUsage, "bucket refused: " + err);
    header = probe.Header();
    return kExitOk;
}

// ---------------------------------------------------------------------------
// Per-run costs from the bucket
// ---------------------------------------------------------------------------

struct SegPose {
    Vector3 position{};
    Vector3 target{};
};

struct RunCosts {
    sp::SwapRegime regime = sp::SwapRegime::R1NominalTrain;
    std::uint32_t seed = 0;
    std::uint32_t frames = 0;
    sp::PathSegmentation seg;
    std::vector<SegPose> segPose;     ///< N: first-frame pose of each segment
    std::vector<double> frameCost;    ///< (K+1) x F, row K = whole path
    std::vector<double> segmentCost;  ///< (K+1) x N, row K = whole path
};

/// Traversal cost of every bucket tree (loaded one at a time into one slot) on one run's rays.
bool ComputeRunCosts(sp::SwapBucketFile& bucket, const MeshInput& mesh, const RunCase& rc, std::uint32_t k,
                     RunCosts& out, std::string& err) {
    const sp::SegmentCostConfig costCfg{};
    const std::uint32_t frames = rc.rays.FrameCount();
    const std::uint32_t n = rc.seg.SegmentCount();
    out.regime = rc.regime;
    out.seed = rc.seed;
    out.frames = frames;
    out.seg = rc.seg;
    out.segPose.assign(n, SegPose{});
    const auto segs = rc.seg.Segments();
    for (std::uint32_t s = 0; s < n; ++s) {
        const cam::OrbitPose& first = rc.poses[segs[s].firstFrame];
        out.segPose[s].position = first.position;
        out.segPose[s].target = first.target;
    }
    out.frameCost.assign((std::size_t(k) + 1) * frames, 0.0);
    out.segmentCost.assign((std::size_t(k) + 1) * n, 0.0);

    std::vector<sp::RayHit> hits(rc.rays.RaysPerFrame());
    std::vector<std::byte> scratch(static_cast<std::size_t>(bucket.Header().MaxTreeBytes()));
    sp::FlatBVH tree;
    bucket.ReserveSlot(tree);
    for (std::uint32_t j = 0; j <= k; ++j) {
        if (!bucket.LoadTree(j, scratch, tree)) {
            err = "load of tree " + std::to_string(j) + " failed";
            return false;
        }
        const std::span<double> row(out.frameCost.data() + std::size_t(j) * frames, frames);
        sp::PerFrameCost(tree, mesh.tris, rc.rays, costCfg.ct, costCfg.ci, hits, row);
        for (std::uint32_t s = 0; s < n; ++s) {
            double sum = 0.0;
            const std::uint32_t last = segs[s].firstFrame + segs[s].frameCount;
            for (std::uint32_t f = segs[s].firstFrame; f < last; ++f) sum += row[f];
            out.segmentCost[std::size_t(j) * n + s] = sum;
        }
    }
    return true;
}

double RowSum(const std::vector<double>& segCost, std::uint32_t row, std::uint32_t n) {
    double sum = 0.0;
    for (std::uint32_t s = 0; s < n; ++s) sum += segCost[std::size_t(row) * n + s];
    return sum;
}

/// Lowest-index tree among the k schedulable trees with the smallest static row sum.
std::uint32_t BestStaticTree(const std::vector<double>& segCost, std::uint32_t k, std::uint32_t n) {
    std::uint32_t best = 0;
    double bestSum = std::numeric_limits<double>::infinity();
    for (std::uint32_t j = 0; j < k; ++j) {
        const double sum = RowSum(segCost, j, n);
        if (sum < bestSum) {
            bestSum = sum;
            best = j;
        }
    }
    return best;
}

// ---------------------------------------------------------------------------
// label
// ---------------------------------------------------------------------------

struct TreeTiming {
    std::uint32_t tree = 0;
    bool wholePath = false;
    std::uint64_t bytes = 0;
    double medianMs = 0.0;
    double p99Ms = 0.0;
};

/// Times `reps` loads of every tree (after one warm-up) through the open bucket.
int TimeLoads(sp::SwapBucketFile& bucket, std::uint32_t k, std::uint32_t reps, std::vector<TreeTiming>& out) {
    std::vector<std::byte> scratch(static_cast<std::size_t>(bucket.Header().MaxTreeBytes()));
    sp::FlatBVH slot;
    bucket.ReserveSlot(slot);
    for (std::uint32_t j = 0; j <= k; ++j) {
        if (!bucket.LoadTree(j, scratch, slot)) return Fail(kExitIo, "warm-up load of tree " + std::to_string(j) + " failed");
        std::vector<double> ms;
        ms.reserve(reps);
        for (std::uint32_t r = 0; r < reps; ++r) {
            const Clock::time_point t0 = Clock::now();
            const bool ok = bucket.LoadTree(j, scratch, slot);
            const Clock::time_point t1 = Clock::now();
            if (!ok) return Fail(kExitIo, "timed load of tree " + std::to_string(j) + " failed");
            ms.push_back(std::chrono::duration<double, std::milli>(t1 - t0).count());
        }
        TreeTiming t;
        t.tree = j;
        t.wholePath = (j == k);
        t.bytes = bucket.Header().entries[j].byteSize;
        t.medianMs = Quantile(ms, 0.5);
        t.p99Ms = Quantile(ms, 0.99);
        out.push_back(t);
    }
    return kExitOk;
}

int WriteLoadTimes(const fs::path& outDir, const std::vector<TreeTiming>& timing, std::uint32_t reps,
                   const std::string& store, int ac) {
    std::ostringstream csv;
    csv << "tree,role,bytes,reps,median_ms,p99_ms,store,ac_line_status\n";
    for (const TreeTiming& t : timing) {
        csv << t.tree << ',' << (t.wholePath ? "whole_path" : "schedulable") << ',' << t.bytes << ',' << reps << ','
            << Fmt6(t.medianMs) << ',' << Fmt6(t.p99Ms) << ',' << store << ',' << ac << '\n';
    }
    std::string err;
    if (!WriteTextFile(outDir / "load_times.csv", csv.str(), err)) return Fail(kExitIo, err);
    return kExitOk;
}

/// A load_times.csv measured earlier, pinned by `label --load-ms FILE` in place of timing.
struct PinnedLoads {
    std::string path;
    std::string sha256;
    std::string text;               ///< verbatim, copied to the output directory
    std::uint64_t reps = 0;
    long long acLineStatus = -1;
    std::vector<TreeTiming> timing;  ///< trees 0..K
};

/// Reads a load_times.csv written by `label` (columns found by name: tree, role, bytes, reps,
/// median_ms, p99_ms, ac_line_status). Every tree 0..K must appear exactly once, with the byte
/// size and role the bucket has.
int ReadPinnedLoads(const std::string& path, std::uint32_t k, const sp::SwapBucket& bucketHeader, PinnedLoads& out) {
    std::string err;
    std::ifstream in(fs::path(path), std::ios::binary);
    if (!in) return Fail(kExitUsage, "cannot read --load-ms '" + path + "'");
    std::ostringstream buf;
    buf << in.rdbuf();
    out.path = path;
    out.text = buf.str();
    if (!sp::ComputeFileSha256Hex(fs::path(path), out.sha256, &err)) return Fail(kExitIo, err);

    std::istringstream lines(out.text);
    std::string line;
    if (!std::getline(lines, line)) return Fail(kExitUsage, "--load-ms '" + path + "' is empty");
    const std::vector<std::string> columns = SplitCsvLine(line);
    const int cTree = ColumnIndex(columns, "tree");
    const int cRole = ColumnIndex(columns, "role");
    const int cBytes = ColumnIndex(columns, "bytes");
    const int cReps = ColumnIndex(columns, "reps");
    const int cMedian = ColumnIndex(columns, "median_ms");
    const int cP99 = ColumnIndex(columns, "p99_ms");
    const int cAc = ColumnIndex(columns, "ac_line_status");
    if (cTree < 0 || cRole < 0 || cBytes < 0 || cReps < 0 || cMedian < 0 || cP99 < 0 || cAc < 0) {
        return Fail(kExitUsage, "--load-ms '" + path + "' lacks a required column");
    }

    out.timing.assign(std::size_t(k) + 1, TreeTiming{});
    std::vector<bool> seen(std::size_t(k) + 1, false);
    while (std::getline(lines, line)) {
        if (line.empty() || line == "\r") continue;
        const std::vector<std::string> cells = SplitCsvLine(line);
        if (cells.size() < columns.size()) return Fail(kExitUsage, "--load-ms '" + path + "': short row");
        std::uint64_t tree = 0, bytes = 0, reps = 0, ac = 0;
        double median = 0.0, p99 = 0.0;
        if (!ParseUnsigned(cells[cTree], tree) || tree > k || !ParseUnsigned(cells[cBytes], bytes) ||
            !ParseUnsigned(cells[cReps], reps) || !ParseDouble(cells[cMedian], median) ||
            !ParseDouble(cells[cP99], p99) || !ParseUnsigned(cells[cAc], ac) || median < 0.0 || p99 < 0.0) {
            return Fail(kExitUsage, "--load-ms '" + path + "': malformed row");
        }
        if (seen[tree]) return Fail(kExitUsage, "--load-ms '" + path + "': tree " + std::to_string(tree) + " listed twice");
        seen[tree] = true;
        const bool wholePath = tree == k;
        if (tree >= bucketHeader.entries.size() || bytes != bucketHeader.entries[tree].byteSize) {
            return Fail(kExitUsage, "--load-ms '" + path + "': byte size of tree " + std::to_string(tree) +
                                        " does not match the bucket");
        }
        if (cells[cRole] != (wholePath ? "whole_path" : "schedulable")) {
            return Fail(kExitUsage, "--load-ms '" + path + "': role of tree " + std::to_string(tree) + " is wrong");
        }
        if (tree == 0) {
            out.reps = reps;
            out.acLineStatus = static_cast<long long>(ac);
        }
        TreeTiming& t = out.timing[tree];
        t.tree = static_cast<std::uint32_t>(tree);
        t.wholePath = wholePath;
        t.bytes = bytes;
        t.medianMs = median;
        t.p99Ms = p99;
    }
    for (std::size_t j = 0; j < seen.size(); ++j) {
        if (!seen[j]) return Fail(kExitUsage, "--load-ms '" + path + "' lacks tree " + std::to_string(j));
    }
    return kExitOk;
}

/// Greedy entrant: at each free segment start, switch to the cheapest tree now, activate at once.
/// A new load waits until the previous one would be ready under the same frame model.
std::vector<sp::SwapEvent> GreedyEvents(std::span<const double> costKxN, std::uint32_t k,
                                        const sp::PathSegmentation& seg, const sp::SwapCostModel& model,
                                        std::uint8_t initial) {
    std::vector<sp::SwapEvent> events;
    const std::uint32_t n = seg.SegmentCount();
    const auto segs = seg.Segments();
    std::uint8_t active = initial;
    std::uint32_t busyUntil = 0;  // first segment at which the staged load is ready
    for (std::uint32_t s = 0; s < n; ++s) {
        if (s < busyUntil) continue;
        std::uint32_t best = 0;
        for (std::uint32_t j = 1; j < k; ++j) {
            if (costKxN[std::size_t(j) * n + s] < costKxN[std::size_t(best) * n + s]) best = j;
        }
        if (best == active) continue;
        const std::uint32_t loadFrames = sp::LoadFrames(model.loadMs[best], model.frameMs);
        const std::uint64_t start = segs[s].firstFrame;
        std::uint32_t ready = s;
        while (ready < n && std::uint64_t(segs[ready].firstFrame) - start < loadFrames) ++ready;
        sp::SwapEvent e;
        e.issueSegment = s;
        e.activateSegment = s;
        e.from = active;
        e.to = static_cast<std::uint8_t>(best);
        events.push_back(e);
        active = e.to;
        busyUntil = ready;
    }
    return events;
}

struct LambdaContext {
    sp::SwapCostModel model{};
    std::uint8_t initial = 0;
    std::uint32_t k = 0;
    std::uint32_t n = 0;
    std::uint32_t horizon = 8;
    std::vector<sp::SwapEvent> nominalEvents;  ///< The nominal oracle, replayed as the lookup entrant
};

/// One run's scored policies, regret table and dataset rows for one lambda. `lookupDropped`
/// receives the lookup entrant's dropped events (the same drop rule the scheduler replays).
bool BuildSwapRun(const RunCosts& run, const LambdaContext& ctx, const MeshInput& mesh, sp::SwapRun& out,
                  std::uint32_t& lookupDropped, std::string& err) {
    const std::uint32_t k = ctx.k;
    const std::uint32_t n = ctx.n;
    const std::uint32_t h = ctx.horizon;
    const std::uint32_t frames = run.frames;
    const std::span<const double> costs(run.segmentCost.data(), std::size_t(k) * n);
    const std::span<const double> perFrame(run.frameCost.data(), std::size_t(k) * frames);

    out.regime = run.regime;
    out.seed = run.seed;
    out.frames = frames;
    out.segmentCost = run.segmentCost;
    out.frameCost = run.frameCost;
    out.framesPerSegment.resize(n);
    const auto segs = run.seg.Segments();
    for (std::uint32_t s = 0; s < n; ++s) out.framesPerSegment[s] = segs[s].frameCount;

    out.bestSingleTree = BestStaticTree(run.segmentCost, k, n);
    out.bestSingleJ = RowSum(run.segmentCost, out.bestSingleTree, n);
    out.wholePathJ = RowSum(run.segmentCost, k, n);

    const sp::OracleSchedule oracle = sp::SolveSwapSchedule(costs, run.seg, ctx.model, ctx.initial);
    if (oracle.active.empty()) {
        err = "oracle infeasible for a run";
        return false;
    }
    std::uint32_t stall = 0;
    out.oracleJ = sp::RealizedCost(perFrame, oracle.events, run.seg, ctx.model, ctx.initial, &stall);
    out.oracleStallFrames = stall;

    const std::vector<sp::SwapEvent> greedy = GreedyEvents(costs, k, run.seg, ctx.model, ctx.initial);
    std::uint32_t greedyDropped = 0;
    out.greedyJ = sp::RealizedCost(perFrame, greedy, run.seg, ctx.model, ctx.initial, &stall, &greedyDropped);
    out.greedyStallFrames = stall;

    lookupDropped = 0;
    out.lookupJ = sp::RealizedCost(perFrame, ctx.nominalEvents, run.seg, ctx.model, ctx.initial, &stall, &lookupDropped);
    out.lookupStallFrames = stall;

    const std::size_t rowLen = std::size_t(h + 1) * k;
    std::vector<float> regret(std::size_t(n) * k * rowLen);
    sp::RegretTable(costs, run.seg, ctx.model, h, regret);

    // sinceSwap follows the oracle's active tree (SwapDataset.hpp rule)
    std::vector<std::uint32_t> since(n, 0);
    std::uint32_t lastChange = 0;
    for (std::uint32_t s = 0; s < n; ++s) {
        if (s > 0 && oracle.active[s] != oracle.active[s - 1]) lastChange = s;
        since[s] = s - lastChange;
    }

    out.rows.clear();
    out.rows.reserve(std::size_t(n) * k);
    for (std::uint32_t s = 0; s < n; ++s) {
        for (std::uint32_t j = 0; j < k; ++j) {
            sp::SwapFeatureInput in;
            in.position = run.segPose[s].position;
            in.target = run.segPose[s].target;
            in.hasPrevious = s > 0;
            if (s > 0) in.previousSegmentPosition = run.segPose[s - 1].position;
            in.meshCenter = mesh.center;
            in.meshRadius = mesh.radius;
            in.arc01 = segs[s].arcStart;
            in.activeTree = j;
            in.k = k;
            const bool oracleActiveHere = static_cast<std::uint32_t>(oracle.active[s]) == j;
            in.segmentsSinceSwap = oracleActiveHere ? since[s] : h;
            in.horizon = h;
            in.inFlight = false;

            sp::SwapRow row;
            row.features.resize(sp::SwapFeatureCount(k));
            sp::EncodeSwapFeaturesV1(in, row.features);
            row.active = static_cast<std::uint8_t>(j);
            const std::size_t off = (std::size_t(s) * k + j) * rowLen;
            row.regret.assign(regret.data() + off, regret.data() + off + rowLen);
            std::uint8_t delta = 0;
            std::uint8_t to = 0;
            const bool valid = sp::LabelFromRegret(row.regret, k, h, delta, to);
            row.valid = static_cast<std::uint8_t>(valid ? 1 : 0);
            row.labelDelta = valid ? delta : static_cast<std::uint8_t>(0);
            row.labelTo = valid ? to : static_cast<std::uint8_t>(0);
            out.rows.push_back(std::move(row));
        }
    }
    return true;
}

/// Builds every run's dataset entry; `lookupDropped` totals the lookup entrant's dropped events per regime.
bool BuildDataset(const std::vector<RunCosts>& runs, const MeshInput& mesh, const LambdaContext& ctx,
                  const sp::SwapProvenance& prov, sp::SwapDataset& ds,
                  std::array<std::uint64_t, kRegimeCount>& lookupDropped, std::string& err) {
    ds.k = ctx.k;
    ds.n = ctx.n;
    ds.horizon = ctx.horizon;
    ds.lambda = ctx.model.lambda;
    ds.frameMs = ctx.model.frameMs;
    ds.loadMs.assign(ctx.model.loadMs.begin(), ctx.model.loadMs.begin() + ctx.k);
    ds.prov = prov;
    ds.runs.clear();
    ds.runs.reserve(runs.size());
    lookupDropped.fill(0);
    for (const RunCosts& run : runs) {
        sp::SwapRun out;
        std::uint32_t dropped = 0;
        if (!BuildSwapRun(run, ctx, mesh, out, dropped, err)) return false;
        lookupDropped[RegimeIndex(run.regime)] += dropped;
        ds.runs.push_back(std::move(out));
    }
    return true;
}

struct Spec {
    sp::SwapRegime regime;
    std::uint32_t seed;
};

int RunLabel(Args& a) {
    const std::string bucketPath = a.Str("bucket");
    const std::string posesPath = a.Str("poses");
    const std::string meshSpec = a.Str("mesh", "bunny");
    const std::string outDir = a.Str("out");
    const bool quick = a.Has("quick");
    const bool allowBattery = a.Has("allow-battery");
    const bool sweepFlag = a.Has("lambda-sweep");
    const bool singleLambda = a.Has("lambda");
    const double lambdaArg = a.Num("lambda", 1.0);
    const long long runCount = quick ? 8 : a.Int("runs", 64);
    const long long valCount = quick ? 2 : a.Int("val", 8);
    const long long heldCount = quick ? 4 : a.Int("heldout", 32);
    const long long horizon = a.Int("horizon", 8);
    const long long loadReps = a.Int("load-reps", 31);
    const std::string storeArg = a.Str("store", "disk");
    const bool pinnedLoads = a.Has("load-ms");
    const std::string loadMsPath = a.Str("load-ms");
    if (a.Bad()) return Usage("malformed numeric argument");
    if (bucketPath.empty() || posesPath.empty() || outDir.empty()) return Usage("--bucket, --poses and --out are required");
    if (pinnedLoads && loadMsPath.empty()) return Usage("--load-ms needs the FILE of a load_times.csv");
    if (singleLambda && sweepFlag) return Usage("use either --lambda L or --lambda-sweep, not both");
    if (singleLambda && !(lambdaArg >= 0.0 && std::isfinite(lambdaArg))) return Usage("--lambda must be finite and >= 0");
    if (storeArg != "disk" && storeArg != "ram") return Usage("--store must be disk or ram");
    const auto seedBlockMax = static_cast<long long>(kMaxRunsPerSeedBlock);
    if (runCount < 0 || valCount < 0 || heldCount < 0 || runCount > seedBlockMax || valCount > seedBlockMax ||
        heldCount > seedBlockMax) {
        return Usage("--runs, --val and --heldout must each be in [0, 10000] (seed blocks: train 0.., val 10000.., test 20000..)");
    }
    if (horizon < 1 || horizon > 64) return Usage("--horizon must be in [1, 64]");
    if (loadReps < 1 || loadReps > 10000) return Usage("--load-reps must be in [1, 10000]");
    const sp::BucketStore store = storeArg == "ram" ? sp::BucketStore::Ram : sp::BucketStore::Disk;

    const int ac = nosp::tools::AcLineStatus();
    // Pinned loads are not timed here, so the power state does not matter for them.
    if (!pinnedLoads && ac == 0 && !allowBattery) {
        return Fail(kExitUsage, "refusing to time loads on battery power (plug in, or pass --allow-battery)");
    }

    MeshInput mesh;
    if (const int c = LoadMeshInput(meshSpec, mesh); c != kExitOk) return c;
    PoseInput poses;
    if (const int c = LoadPoseInput(posesPath, poses); c != kExitOk) return c;

    sp::SwapBucket header;
    if (const int c = ProbeBucket(fs::path(bucketPath), store, header); c != kExitOk) return c;
    const std::uint32_t k = header.k;
    const std::uint32_t n = header.n;
    const auto h = static_cast<std::uint32_t>(horizon);
    if (k < 1 || k > sp::kMaxSwapTrees) return Fail(kExitUsage, "bucket K is outside [1, 5]");

    RunCase nominal;
    sp::SwapProvenance expected;
    if (const int c = BuildReference(header.prov, mesh, poses, nominal, expected); c != kExitOk) return c;
    std::string err;
    sp::SwapBucketFile bucket;
    if (!bucket.Open(fs::path(bucketPath), store, &expected, err)) return Fail(kExitUsage, "bucket refused: " + err);

    if (!EnsureDir(fs::path(outDir), err)) return Fail(kExitIo, err);

    // (a) load timing: measured on the chosen store with the power state recorded, or pinned from
    //     a previously measured load_times.csv (--load-ms) so the datasets regenerate byte-identically.
    std::vector<TreeTiming> timing;
    PinnedLoads pinned;
    if (pinnedLoads) {
        if (const int c = ReadPinnedLoads(loadMsPath, k, header, pinned); c != kExitOk) return c;
        timing = pinned.timing;
        if (!WriteTextFile(fs::path(outDir) / "load_times.csv", pinned.text, err)) return Fail(kExitIo, err);
    } else {
        if (const int c = TimeLoads(bucket, k, static_cast<std::uint32_t>(loadReps), timing); c != kExitOk) return c;
        if (const int c = WriteLoadTimes(fs::path(outDir), timing, static_cast<std::uint32_t>(loadReps), storeArg, ac);
            c != kExitOk) {
            return c;
        }
    }
    std::vector<double> loadMs(k);
    for (std::uint32_t j = 0; j < k; ++j) loadMs[j] = timing[j].medianMs;

    // (c) runs: nominal first (its costs fix the lambda unit and the initial tree)
    std::vector<RunCosts> runs;
    runs.emplace_back();
    if (!ComputeRunCosts(bucket, mesh, nominal, k, runs.back(), err)) return Fail(kExitIo, err);
    const std::uint32_t bestTree = BestStaticTree(runs.front().segmentCost, k, n);
    const auto bestBegin = runs.front().segmentCost.begin() + std::ptrdiff_t(std::size_t(bestTree) * n);
    const std::vector<double> bestRow(bestBegin, bestBegin + std::ptrdiff_t(n));

    // (b) lambda unit (D2): median per-segment cost of the best static tree / median load time
    const double medLoad = Quantile(loadMs, 0.5);
    if (!(medLoad > 0.0)) std::printf("warning: median load time is not positive; lambda unit set to 0\n");
    const double lambdaUnit = medLoad > 0.0 ? Quantile(bestRow, 0.5) / medLoad : 0.0;

    std::vector<Spec> specs;
    specs.push_back(Spec{ sp::SwapRegime::R1HalfFrameTest, 0u });
    for (long long i = 0; i < runCount; ++i) specs.push_back(Spec{ sp::SwapRegime::R2Train, static_cast<std::uint32_t>(i) });
    for (long long i = 0; i < valCount; ++i) {
        specs.push_back(Spec{ sp::SwapRegime::R2Val, kValSeedBase + static_cast<std::uint32_t>(i) });
    }
    for (long long i = 0; i < heldCount; ++i) {
        specs.push_back(Spec{ sp::SwapRegime::R2Test, kTestSeedBase + static_cast<std::uint32_t>(i) });
    }
    std::array<std::uint32_t, kRegimeCount> built{};
    std::array<std::uint32_t, kRegimeCount> skipped{};
    for (const Spec& item : specs) {
        RunCase rc;
        const std::size_t idx = RegimeIndex(item.regime);
        if (!BuildRunCase(item.regime, item.seed, poses, nominal.seg, mesh.radius, header.prov.gridResolution, rc,
                          err)) {
            ++skipped[idx];
            continue;
        }
        RunCosts rcost;
        if (!ComputeRunCosts(bucket, mesh, rc, k, rcost, err)) return Fail(kExitIo, err);
        runs.push_back(std::move(rcost));
        ++built[idx];
    }

    const std::uint8_t initial = static_cast<std::uint8_t>(bestTree);
    std::vector<double> multipliers;
    if (singleLambda) {
        multipliers.push_back(lambdaArg);
    } else {
        multipliers.assign(kLambdaSweep.begin(), kLambdaSweep.end());
    }

    nlohmann::json lambdaReport = nlohmann::json::array();
    for (const double x : multipliers) {
        LambdaContext ctx;
        ctx.model.lambda = x * lambdaUnit;
        ctx.model.frameMs = kFrameMs;
        for (std::uint32_t j = 0; j < k; ++j) ctx.model.loadMs[j] = loadMs[j];
        ctx.initial = initial;
        ctx.k = k;
        ctx.n = n;
        ctx.horizon = h;
        const sp::OracleSchedule nominalOracle =
            sp::SolveSwapSchedule(std::span<const double>(runs.front().segmentCost.data(), std::size_t(k) * n),
                                  nominal.seg, ctx.model, initial);
        if (nominalOracle.active.empty()) return Fail(kExitError, "nominal oracle infeasible");
        ctx.nominalEvents = nominalOracle.events;

        sp::SwapDataset ds;
        std::array<std::uint64_t, kRegimeCount> lookupDropped{};
        if (!BuildDataset(runs, mesh, ctx, bucket.Header().prov, ds, lookupDropped, err)) return Fail(kExitError, err);
        const fs::path file = fs::path(outDir) / ("schedule_lambda" + FormatLambda(x) + ".nospsws");
        if (!ds.Save(file, err)) return Fail(kExitIo, err);
        std::printf("lambda x%s: lambda=%.6g ms^-1 cost, %zu runs, %zu nominal swap events -> %s\n",
                    FormatLambda(x).c_str(), ctx.model.lambda, ds.runs.size(), ctx.nominalEvents.size(),
                    file.string().c_str());
        lambdaReport.push_back(nlohmann::json{ { "multiplier", x },
                                               { "lambda", ctx.model.lambda },
                                               { "dataset", file.filename().string() },
                                               { "runs", ds.runs.size() },
                                               { "nominal_events", ctx.nominalEvents.size() },
                                               { "skipped_runs", RegimeCountsJson(skipped) },
                                               { "lookup_dropped_events", RegimeCountsJson(lookupDropped) } });
    }

    nlohmann::json j;
    j["tool"] = "nosp_swap_scheduler";
    j["subcommand"] = "label";
    j["quick"] = quick;
    j["mesh_sha256"] = sp::DigestToHex(mesh.sha);
    j["pose_sha256"] = poses.hex;
    j["bucket"] = bucketPath;
    j["K"] = k;
    j["N"] = n;
    j["H"] = h;
    j["grid_resolution_M"] = header.prov.gridResolution;
    j["store"] = storeArg;
    j["load_timing"] = pinnedLoads ? "pinned" : "measured";
    j["load_reps"] = pinnedLoads ? static_cast<long long>(pinned.reps) : loadReps;
    j["load_ms_pinned_file"] = pinnedLoads ? nlohmann::json(loadMsPath) : nlohmann::json();
    j["load_ms_pinned_sha256"] = pinnedLoads ? nlohmann::json(pinned.sha256) : nlohmann::json();
    j["power_ac_line_status"] = ac;
    j["allow_battery"] = allowBattery;
    j["median_load_ms"] = medLoad;
    j["best_static_tree_nominal"] = bestTree;
    j["lambda_unit_cost_per_ms"] = lambdaUnit;
    j["lambda_multipliers"] = multipliers;
    j["built_runs"] = nlohmann::json{ { "R1NominalTrain", 1 },
                                      { "R1HalfFrameTest", built[RegimeIndex(sp::SwapRegime::R1HalfFrameTest)] },
                                      { "R2Train", built[RegimeIndex(sp::SwapRegime::R2Train)] },
                                      { "R2Val", built[RegimeIndex(sp::SwapRegime::R2Val)] },
                                      { "R2Test", built[RegimeIndex(sp::SwapRegime::R2Test)] } };
    j["skipped_runs"] = nlohmann::json{ { "R1HalfFrameTest", skipped[RegimeIndex(sp::SwapRegime::R1HalfFrameTest)] },
                                        { "R2Train", skipped[RegimeIndex(sp::SwapRegime::R2Train)] },
                                        { "R2Val", skipped[RegimeIndex(sp::SwapRegime::R2Val)] },
                                        { "R2Test", skipped[RegimeIndex(sp::SwapRegime::R2Test)] } };
    j["datasets"] = lambdaReport;
    if (!WriteTextFile(fs::path(outDir) / "label_summary.json", j.dump(2) + "\n", err)) return Fail(kExitIo, err);
    return kExitOk;
}

// ---------------------------------------------------------------------------
// gate1
// ---------------------------------------------------------------------------

struct GateCell {
    std::string regime;
    std::string dataset;
    double lambda = 0.0;
    std::uint32_t runs = 0;
    double sumOracle = 0.0, sumBest = 0.0, sumWhole = 0.0, sumGreedy = 0.0, sumLookup = 0.0;
    double gainBest = 0.0, gainWhole = 0.0, gainGreedyBest = 0.0, gainLookupBest = 0.0;
    double lambdaMultiplier = std::numeric_limits<double>::quiet_NaN();  ///< x of schedule_lambda<x>.nospsws
    bool pass = false;
};

/// x of a dataset file named schedule_lambda<x>.nospsws; NaN when the name does not follow that pattern.
double MultiplierFromName(const std::string& path) {
    const std::string fileName = fs::path(path).filename().string();
    const std::string prefix = "schedule_lambda";
    const std::string suffix = ".nospsws";
    const double nan = std::numeric_limits<double>::quiet_NaN();
    if (fileName.size() <= prefix.size() + suffix.size() || fileName.compare(0, prefix.size(), prefix) != 0 ||
        fileName.compare(fileName.size() - suffix.size(), suffix.size(), suffix) != 0) {
        return nan;
    }
    const std::string middle = fileName.substr(prefix.size(), fileName.size() - prefix.size() - suffix.size());
    double x = 0.0;
    if (!ParseDouble(middle, x) || x < 0.0) return nan;
    return x;
}

/// Skipped runs of one dataset per regime index, and where the numbers came from.
struct SkipReport {
    std::array<std::uint64_t, kRegimeCount> skipped{};
    std::string source;  ///< "label_summary" or "counted"
};

std::uint64_t CountRegime(const sp::SwapDataset& ds, sp::SwapRegime regime) {
    std::uint64_t count = 0;
    for (const sp::SwapRun& run : ds.runs) {
        if (run.regime == regime) ++count;
    }
    return count;
}

/// Reads the skipped counts from the label_summary.json next to the dataset (its entry named after
/// the dataset file). False when there is no such file or entry.
bool ReadSkipsFromSummary(const fs::path& datasetPath, SkipReport& out) {
    std::ifstream in(datasetPath.parent_path() / "label_summary.json", std::ios::binary);
    if (!in) return false;
    std::ostringstream buf;
    buf << in.rdbuf();
    const std::string text = buf.str();
    const nlohmann::json doc = nlohmann::json::parse(text, nullptr, false);
    if (doc.is_discarded() || !doc.is_object() || !doc.contains("datasets") || !doc["datasets"].is_array()) return false;
    const std::string name = datasetPath.filename().string();
    for (const nlohmann::json& entry : doc["datasets"]) {
        if (!entry.is_object() || entry.value("dataset", std::string()) != name) continue;
        if (!entry.contains("skipped_runs") || !entry["skipped_runs"].is_object()) return false;
        const nlohmann::json& skips = entry["skipped_runs"];
        for (std::size_t r = 0; r < kRegimeCount; ++r) out.skipped[r] = skips.value(kRegimeNames[r], std::uint64_t(0));
        out.source = "label_summary";
        return true;
    }
    return false;
}

/// Counted fallback: expected runs of each seed block are (highest seed index + 1), so skips inside a
/// block show as gaps; trailing skips in a block are invisible to counting.
SkipReport CountSkips(const sp::SwapDataset& ds) {
    SkipReport report;
    report.source = "counted";
    std::array<std::uint64_t, kRegimeCount> present{};
    std::array<std::uint64_t, kRegimeCount> expected{};
    for (const sp::SwapRun& run : ds.runs) ++present[RegimeIndex(run.regime)];
    expected[RegimeIndex(sp::SwapRegime::R1NominalTrain)] = 1;
    expected[RegimeIndex(sp::SwapRegime::R1HalfFrameTest)] = 1;
    const auto blockExtent = [&ds](sp::SwapRegime regime, std::uint32_t base) {
        std::uint64_t top = 0;
        for (const sp::SwapRun& run : ds.runs) {
            if (run.regime == regime && run.seed >= base) top = (std::max)(top, std::uint64_t(run.seed - base) + 1);
        }
        return top;
    };
    expected[RegimeIndex(sp::SwapRegime::R2Train)] = blockExtent(sp::SwapRegime::R2Train, 0);
    expected[RegimeIndex(sp::SwapRegime::R2Val)] = blockExtent(sp::SwapRegime::R2Val, kValSeedBase);
    expected[RegimeIndex(sp::SwapRegime::R2Test)] = blockExtent(sp::SwapRegime::R2Test, kTestSeedBase);
    for (std::size_t r = 0; r < kRegimeCount; ++r) {
        report.skipped[r] = expected[r] > present[r] ? expected[r] - present[r] : 0;
    }
    return report;
}

int RunGate1(Args& a) {
    const std::vector<std::string> paths = a.All("dataset");
    const std::string outDir = a.Str("out");
    if (paths.empty() || outDir.empty()) return Usage("gate1 needs --dataset FILE [FILE ...] and --out DIR");

    std::vector<sp::SwapDataset> datasets(paths.size());
    std::string err;
    for (std::size_t i = 0; i < paths.size(); ++i) {
        if (!sp::SwapDataset::Load(fs::path(paths[i]), datasets[i], err)) return Fail(kExitIo, "'" + paths[i] + "': " + err);
    }
    for (std::size_t i = 1; i < datasets.size(); ++i) {
        const sp::SwapDataset& d0 = datasets[0];
        const sp::SwapDataset& d = datasets[i];
        if (!(d.prov == d0.prov) || d.k != d0.k || d.n != d0.n || d.horizon != d0.horizon) {
            return Fail(kExitUsage, "datasets come from different buckets, poses or grids: '" + paths[i] + "'");
        }
    }

    // Skipped runs (finding 7): refuse when more than kMaxSkippedFraction of the held-out runs is missing.
    std::vector<SkipReport> skips(datasets.size());
    for (std::size_t i = 0; i < datasets.size(); ++i) {
        if (!ReadSkipsFromSummary(fs::path(paths[i]), skips[i])) skips[i] = CountSkips(datasets[i]);
        const std::uint64_t r2Skipped = skips[i].skipped[RegimeIndex(sp::SwapRegime::R2Test)];
        const std::uint64_t r2Expected = r2Skipped + CountRegime(datasets[i], sp::SwapRegime::R2Test);
        if (static_cast<double>(r2Skipped) > kMaxSkippedFraction * static_cast<double>(r2Expected)) {
            return Fail(kExitUsage, "refusing Gate 1: " + std::to_string(r2Skipped) + " of " +
                                        std::to_string(r2Expected) + " R2Test runs were skipped for '" + paths[i] +
                                        "' (more than 10 %)");
        }
    }

    const std::array<sp::SwapRegime, 2> regimes{ sp::SwapRegime::R1HalfFrameTest, sp::SwapRegime::R2Test };
    std::vector<GateCell> cells;
    for (std::size_t i = 0; i < datasets.size(); ++i) {
        const sp::SwapDataset& ds = datasets[i];
        for (const sp::SwapRegime regime : regimes) {
            GateCell c;
            c.regime = regime == sp::SwapRegime::R1HalfFrameTest ? "R1HalfFrameTest" : "R2Test";
            c.dataset = paths[i];
            c.lambda = ds.lambda;
            c.lambdaMultiplier = MultiplierFromName(paths[i]);
            for (const sp::SwapRun& run : ds.runs) {
                if (run.regime != regime) continue;
                ++c.runs;
                c.sumOracle += run.oracleJ;
                c.sumBest += run.bestSingleJ;
                c.sumWhole += run.wholePathJ;
                c.sumGreedy += run.greedyJ;
                c.sumLookup += run.lookupJ;
            }
            c.gainBest = Gain(c.sumOracle, c.sumBest);
            c.gainWhole = Gain(c.sumOracle, c.sumWhole);
            c.gainGreedyBest = Gain(c.sumGreedy, c.sumBest);
            c.gainLookupBest = Gain(c.sumLookup, c.sumBest);
            c.pass = c.runs > 0 && c.gainBest >= kGateThreshold && c.gainWhole >= kGateThreshold;
            cells.push_back(c);
        }
    }
    const bool anyPass = std::any_of(cells.begin(), cells.end(), [](const GateCell& c) { return c.pass; });

    std::printf("%-16s %-10s %5s %12s %12s %12s %12s  %s\n", "regime", "lambda", "runs", "vs_best_1x",
                "vs_whole", "greedy_best", "lookup_best", "pass");
    for (const GateCell& c : cells) {
        std::printf("%-16s %-10.6g %5u %12s %12s %12s %12s  %s\n", c.regime.c_str(), c.lambda, c.runs,
                    Fmt6(c.gainBest).c_str(), Fmt6(c.gainWhole).c_str(), Fmt6(c.gainGreedyBest).c_str(),
                    Fmt6(c.gainLookupBest).c_str(), c.pass ? "yes" : "no");
    }

    // Lambda multipliers x whose cell passes in some regime (each once, in dataset order).
    std::vector<double> passingLambdas;
    for (const GateCell& c : cells) {
        if (!c.pass || !std::isfinite(c.lambdaMultiplier)) continue;
        if (std::find(passingLambdas.begin(), passingLambdas.end(), c.lambdaMultiplier) == passingLambdas.end()) {
            passingLambdas.push_back(c.lambdaMultiplier);
        }
    }

    nlohmann::json jcells = nlohmann::json::array();
    for (const GateCell& c : cells) {
        jcells.push_back(nlohmann::json{ { "regime", c.regime },
                                         { "lambda", c.lambda },
                                         { "lambda_multiplier", c.lambdaMultiplier },
                                         { "dataset", c.dataset },
                                         { "runs", c.runs },
                                         { "sum_oracle_J", c.sumOracle },
                                         { "sum_best_single_J", c.sumBest },
                                         { "sum_whole_path_J", c.sumWhole },
                                         { "sum_greedy_J", c.sumGreedy },
                                         { "sum_lookup_J", c.sumLookup },
                                         { "gain_vs_best_single", c.gainBest },
                                         { "gain_vs_whole_path", c.gainWhole },
                                         { "gain_greedy_vs_best_single", c.gainGreedyBest },
                                         { "gain_lookup_vs_best_single", c.gainLookupBest },
                                         { "pass", c.pass } });
    }
    const sp::SwapDataset& first = datasets.front();
    nlohmann::json j;
    j["gate"] = "path_segment_swap_scheduler Gate 1";
    j["verdict"] = anyPass ? "PASS" : "NOTHING TO LEARN";
    j["threshold"] = kGateThreshold;
    j["rule"] = "PASS if for some regime and lambda the pooled oracle J is >= 1% below the best single tree AND >= 1% below the whole-path tree (D8)";
    j["mesh_sha256"] = sp::DigestToHex(first.prov.meshSha256);
    j["pose_sha256"] = sp::DigestToHex(first.prov.poseSha256);
    j["N"] = first.n;
    j["K"] = first.k;
    j["H"] = first.horizon;
    j["frame_ms"] = first.frameMs;
    j["passing_lambdas"] = passingLambdas;
    // skipped_runs: per regime, then per dataset path (counts); skipped_runs_source: per dataset path.
    nlohmann::json skippedJson = nlohmann::json::object();
    for (std::size_t r = 0; r < kRegimeCount; ++r) {
        nlohmann::json perDataset = nlohmann::json::object();
        for (std::size_t i = 0; i < paths.size(); ++i) perDataset[paths[i]] = skips[i].skipped[r];
        skippedJson[kRegimeNames[r]] = perDataset;
    }
    j["skipped_runs"] = skippedJson;
    nlohmann::json sourceJson = nlohmann::json::object();
    for (std::size_t i = 0; i < paths.size(); ++i) sourceJson[paths[i]] = skips[i].source;
    j["skipped_runs_source"] = sourceJson;
    j["cells"] = jcells;
    if (!EnsureDir(fs::path(outDir), err)) return Fail(kExitIo, err);
    if (!WriteTextFile(fs::path(outDir) / "gate1.json", j.dump(2) + "\n", err)) return Fail(kExitIo, err);
    std::printf("Gate 1: %s\n", anyPass ? "PASS" : "NOTHING TO LEARN");
    return anyPass ? kExitOk : kExitNothingToLearn;
}

// ---------------------------------------------------------------------------
// eval
// ---------------------------------------------------------------------------

struct ReplayResult {
    double policyJ = 0.0;
    std::uint32_t stallFrames = 0;
    std::uint32_t swaps = 0;
    std::uint32_t droppedEvents = 0;  ///< Fixed events the replay dropped (RealizedCost's drop rule)
    double inferP99Us = 0.0;
    std::size_t residentBytes = 0;
};

/// Replays one run through neural::SwapScheduler (Simulated timing) and scores the returned
/// tree of every frame on the run's rays. J = sum of frame costs + lambda * loadMs per issued event.
/// The scheduler always gets the NOMINAL segmentation (the bucket's fingerprint); a run's frames
/// reach it as nominal arc positions (rc.seg.FrameArc() is in nominal arc space by construction).
int ReplayRun(const std::string& bucketPath, const std::string& onnxPath, const sp::SwapDataset& ds,
              const sp::PathSegmentation& nominalSeg, const RunCase& rc, const MeshInput& mesh, const std::vector<sp::SwapEvent>& fixedEvents,
              std::uint8_t initial, bool network, ReplayResult& out, std::ostream* trace = nullptr,
              std::uint32_t runIndex = 0, const char* policy = "") {
    nn::SwapSchedulerConfig cfg;
    cfg.horizon = ds.horizon;
    cfg.policy = network ? nn::SwapPolicy::Network : nn::SwapPolicy::Fixed;
    cfg.timing = nn::SwapTiming::Simulated;
    cfg.store = sp::BucketStore::Disk;
    cfg.fixedEvents = fixedEvents;
    cfg.initialTree = initial;
    for (std::uint32_t j = 0; j < ds.k; ++j) cfg.cost.loadMs[j] = ds.loadMs[j];
    cfg.cost.lambda = ds.lambda;
    cfg.cost.frameMs = ds.frameMs;
    cfg.meshCenter = mesh.center;
    cfg.meshRadius = mesh.radius;

    std::string err;
    std::unique_ptr<nn::SwapScheduler> sched =
        nn::SwapScheduler::Load(fs::path(bucketPath), fs::path(onnxPath), nominalSeg, &ds.prov, cfg, err);
    if (!sched) return Fail(kExitUsage, "scheduler refused: " + err);

    const sp::SegmentCostConfig costCfg{};
    const auto arcs = rc.seg.FrameArc();
    const std::uint32_t frames = rc.rays.FrameCount();
    double frameSum = 0.0;
    std::uint32_t stallSeen = 0;
    for (std::uint32_t f = 0; f < frames; ++f) {
        const sp::FlatBVH& tree = sched->Update(rc.poses[f].camera, arcs[f]);
        const sp::TraversalStats stats = sp::TraceRaySet(tree, mesh.tris, rc.rays.FrameRange(f, 1));
        const double frameCost = sp::CompositeTraversalCost(stats, costCfg.ct, costCfg.ci);
        frameSum += frameCost;
        if (trace) {
            // Per-frame trace (plan Stage 2 Item 7): resident tree, cost, stall flag.
            const std::uint32_t stallNow = sched->StallFrames();
            *trace << policy << ',' << runIndex << ',' << f << ',' << rc.seg.SegmentOfFrame(f) << ','
                   << unsigned(sched->ActiveTree()) << ',' << Fmt6(frameCost) << ','
                   << (stallNow > stallSeen ? 1 : 0) << '\n';
            stallSeen = stallNow;
        }
    }
    double j = frameSum;
    for (const sp::SwapEvent& e : sched->IssuedEvents()) j += cfg.cost.lambda * cfg.cost.loadMs[e.to];
    const nn::SwapTelemetry tel = sched->Telemetry();
    out.policyJ = j;
    out.stallFrames = tel.stallFrames;
    out.swaps = tel.swaps;
    out.droppedEvents = sched->DroppedEvents();
    out.inferP99Us = tel.inferP99Us;
    out.residentBytes = sched->ResidentBytes();
    return kExitOk;
}

int RunEval(Args& a) {
    const std::string datasetPath = a.Str("dataset");
    const std::string bucketPath = a.Str("bucket");
    const std::string posesPath = a.Str("poses");
    const std::string meshSpec = a.Str("mesh", "bunny");
    const std::string onnxPath = a.Str("onnx");
    const std::string outDir = a.Str("out");
    const std::string policyName = a.Str("policy", "network");
    if (a.Bad()) return Usage("malformed numeric argument");
    if (datasetPath.empty() || bucketPath.empty() || posesPath.empty() || outDir.empty()) {
        return Usage("--dataset, --bucket, --poses and --out are required");
    }
    if (policyName != "network" && policyName != "lookup") return Usage("--policy must be network or lookup");
    const bool network = policyName == "network";
    if (network && onnxPath.empty()) return Usage("--onnx is required for --policy network");

    std::string err;
    sp::SwapDataset ds;
    if (!sp::SwapDataset::Load(fs::path(datasetPath), ds, err)) return Fail(kExitIo, err);
    if (network) {
        // The ONNX must have been trained on this exact dataset file (stamped by the training export).
        std::string datasetSha;
        if (!sp::ComputeFileSha256Hex(fs::path(datasetPath), datasetSha, &err)) return Fail(kExitIo, err);
        const std::string stamped = nn::ReadOnnxMetadataStampFromFile(onnxPath, "nosp.swap.dataset_sha256");
        if (stamped.empty()) return Fail(kExitUsage, "'" + onnxPath + "' has no nosp.swap.dataset_sha256 stamp");
        if (stamped != datasetSha) {
            return Fail(kExitUsage, "ONNX dataset_sha256 does not match --dataset (the model was trained on another dataset)");
        }
    }
    MeshInput mesh;
    if (const int c = LoadMeshInput(meshSpec, mesh); c != kExitOk) return c;
    PoseInput poses;
    if (const int c = LoadPoseInput(posesPath, poses); c != kExitOk) return c;
    if (mesh.sha != ds.prov.meshSha256) return Fail(kExitUsage, "mesh does not match the dataset (fingerprint mismatch)");
    if (poses.sha != ds.prov.poseSha256) return Fail(kExitUsage, "pose file does not match the dataset (fingerprint mismatch)");

    RunCase nominal;
    sp::SwapProvenance expected;
    if (const int c = BuildReference(ds.prov, mesh, poses, nominal, expected); c != kExitOk) return c;
    const std::string mismatch = sp::FirstProvenanceMismatch(ds.prov, expected);
    if (!mismatch.empty()) return Fail(kExitUsage, "fingerprint mismatch: " + mismatch);
    {
        sp::SwapBucketFile check;
        if (!check.Open(fs::path(bucketPath), sp::BucketStore::Disk, &ds.prov, err)) {
            return Fail(kExitUsage, "bucket refused: " + err);
        }
    }

    const sp::SwapRun* nomRun = nullptr;
    for (const sp::SwapRun& run : ds.runs) {
        if (run.regime == sp::SwapRegime::R1NominalTrain) {
            nomRun = &run;
            break;
        }
    }
    if (nomRun == nullptr) return Fail(kExitUsage, "dataset has no nominal run");
    const std::uint32_t k = ds.k;
    const std::uint32_t n = ds.n;
    if (k < 1 || k > sp::kMaxSwapTrees || nomRun->bestSingleTree >= k) return Fail(kExitUsage, "dataset K / initial tree out of range");

    sp::SwapCostModel model;
    for (std::uint32_t j = 0; j < k; ++j) model.loadMs[j] = ds.loadMs[j];
    model.lambda = ds.lambda;
    model.frameMs = ds.frameMs;
    const auto initial = static_cast<std::uint8_t>(nomRun->bestSingleTree);
    const sp::OracleSchedule nominalOracle = sp::SolveSwapSchedule(
        std::span<const double>(nomRun->segmentCost.data(), std::size_t(k) * n), nominal.seg, model, initial);
    if (nominalOracle.active.empty()) return Fail(kExitError, "nominal oracle infeasible");

    if (!EnsureDir(fs::path(outDir), err)) return Fail(kExitIo, err);
    // eval_r1.csv / eval_r2.csv: the playground flow and plot_swap_schedule.py read these
    // names and columns (realized_J = the replayed policy's realized J).
    const std::string policyLabel = network ? "network" : "lookup";
    const std::array<std::pair<sp::SwapRegime, const char*>, 2> regimes{
        std::pair{ sp::SwapRegime::R1HalfFrameTest, "r1" }, std::pair{ sp::SwapRegime::R2Test, "r2" } };

    nlohmann::json summary = nlohmann::json::object();
    for (const auto& [regime, name] : regimes) {
        std::ostringstream trace;
        trace << "policy,run,frame,segment,resident_tree,cost,stall\n";
        std::ostringstream csv;
        csv << "run,seed,policy,realized_J,oracle_J,lookup_J,greedy_J,best_single_J,whole_path_J,regret,stall_frames,frames,swaps,infer_p99_ms,lookup_dropped\n";
        double sumPolicy = 0.0, sumOracle = 0.0, sumLookup = 0.0, sumGreedy = 0.0, sumBest = 0.0, sumWhole = 0.0;
        double maxDiff = 0.0;
        std::uint64_t stallTotal = 0, swapTotal = 0, droppedTotal = 0;
        double inferMax = 0.0;
        std::size_t residentBytes = 0;
        std::uint32_t runCount = 0;
        for (std::size_t i = 0; i < ds.runs.size(); ++i) {
            const sp::SwapRun& run = ds.runs[i];
            if (run.regime != regime) continue;
            RunCase rc;
            if (!BuildRunCase(regime, run.seed, poses, nominal.seg, mesh.radius, ds.prov.gridResolution, rc, err)) {
                return Fail(kExitError, "run " + std::to_string(i) + " cannot be regenerated: " + err);
            }
            if (rc.rays.FrameCount() != run.frames) {
                return Fail(kExitUsage, "run " + std::to_string(i) + " regenerates " +
                                            std::to_string(rc.rays.FrameCount()) + " frames but the dataset stores " +
                                            std::to_string(run.frames));
            }
            ReplayResult rr;
            if (const int c = ReplayRun(bucketPath, onnxPath, ds, nominal.seg, rc, mesh, nominalOracle.events, initial, network, rr,
                                        &trace, runCount, policyLabel.c_str());
                c != kExitOk) {
                return c;
            }
            const double regretValue = (rr.policyJ - run.oracleJ) / run.oracleJ;
            csv << runCount << ',' << run.seed << ',' << policyLabel << ',' << Fmt6(rr.policyJ) << ','
                << Fmt6(run.oracleJ) << ',' << Fmt6(run.lookupJ) << ',' << Fmt6(run.greedyJ) << ','
                << Fmt6(run.bestSingleJ) << ',' << Fmt6(run.wholePathJ) << ',' << Fmt6(regretValue) << ','
                << rr.stallFrames << ',' << rc.rays.FrameCount() << ',' << rr.swaps << ','
                << Fmt6(rr.inferP99Us / 1000.0) << ',' << rr.droppedEvents << '\n';
            droppedTotal += rr.droppedEvents;
            sumPolicy += rr.policyJ;
            sumOracle += run.oracleJ;
            sumLookup += run.lookupJ;
            sumGreedy += run.greedyJ;
            sumBest += run.bestSingleJ;
            sumWhole += run.wholePathJ;
            maxDiff = (std::max)(maxDiff, std::fabs(rr.policyJ - run.lookupJ));
            stallTotal += rr.stallFrames;
            swapTotal += rr.swaps;
            inferMax = (std::max)(inferMax, rr.inferP99Us);
            residentBytes = rr.residentBytes;
            ++runCount;
        }
        const std::string fileName = std::string("eval_") + name + ".csv";
        if (!WriteTextFile(fs::path(outDir) / fileName, csv.str(), err)) return Fail(kExitIo, err);
        const std::string traceName = std::string("trace_") + name + ".csv";
        if (!WriteTextFile(fs::path(outDir) / traceName, trace.str(), err)) return Fail(kExitIo, err);

        // Resident bytes: the scheduler reserves two slots, so one slot is half of it.
        const std::size_t oneSlot = residentBytes / 2;
        const double pooledRegret = sumOracle > 0.0 ? (sumPolicy - sumOracle) / sumOracle
                                                    : std::numeric_limits<double>::quiet_NaN();
        summary[name] = nlohmann::json{
            { "runs", runCount },
            { "no_runs", runCount == 0 },
            { "sum_policy_J", sumPolicy },
            { "sum_oracle_J", sumOracle },
            { "sum_lookup_J", sumLookup },
            { "sum_greedy_J", sumGreedy },
            { "sum_best_single_J", sumBest },
            { "sum_whole_path_J", sumWhole },
            { "pooled_regret_vs_oracle", pooledRegret },
            { "gain_vs_best_single", Gain(sumPolicy, sumBest) },
            { "gain_vs_whole_path", Gain(sumPolicy, sumWhole) },
            { "gain_vs_lookup", Gain(sumPolicy, sumLookup) },
            { "stall_frames_total", stallTotal },
            { "swaps_total", swapTotal },
            { "lookup_dropped_total", droppedTotal },
            { "inference_p99_us_max", inferMax },
            { "resident_bytes_2_slots", residentBytes },
            { "resident_bytes_all_K", oneSlot * k },
            { "max_abs_diff_policy_vs_dataset_lookup", (network ? nlohmann::json(nullptr) : nlohmann::json(maxDiff)) },
        };
        std::printf("%s: %u runs, pooled policy J %.6g vs oracle %.6g vs lookup %.6g vs best single %.6g vs whole path %.6g\n",
                    name, runCount, sumPolicy, sumOracle, sumLookup, sumBest, sumWhole);
    }

    nlohmann::json j;
    j["tool"] = "nosp_swap_scheduler";
    j["subcommand"] = "eval";
    j["policy"] = policyName;
    j["timing"] = "Simulated";
    j["lambda"] = ds.lambda;
    j["N"] = n;
    j["K"] = k;
    j["H"] = ds.horizon;
    j["frame_ms"] = ds.frameMs;
    j["mesh_sha256"] = sp::DigestToHex(ds.prov.meshSha256);
    j["pose_sha256"] = sp::DigestToHex(ds.prov.poseSha256);
    j["regimes"] = summary;
    if (!WriteTextFile(fs::path(outDir) / "eval_summary.json", j.dump(2) + "\n", err)) return Fail(kExitIo, err);
    return kExitOk;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) return Usage("missing subcommand");
    const std::string cmd = argv[1];
    if (cmd == "--help" || cmd == "-h" || cmd == "help") {
        PrintUsage();
        return kExitOk;
    }
    Args a(argc, argv);
    if (cmd == "write-path") return RunWritePath(a);
    if (cmd == "build") return RunBuild(a);
    if (cmd == "label") return RunLabel(a);
    if (cmd == "gate1") return RunGate1(a);
    if (cmd == "eval") return RunEval(a);
    return Usage("unknown subcommand '" + cmd + "'");
}
