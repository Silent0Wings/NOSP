// nosp_x178_swap_cost -- idea 178 (path swap re-check): the two measurements idea 26 never made, and a reader
// of the oracle's per-run numbers. It reads the files nosp_swap_scheduler writes; it never writes or changes one.
//
//   nosp_x178_swap_cost measure --bucket FILE --out DIR [--reps 31] [--ray-work 1|0] [--gpu 1|0]
//                               [--poses FILE --mesh bunny|PATH]   (needed with --ray-work 1)
//                               [--allow-battery]
//       ray work (--ray-work 1): every tree of the bucket traces the nominal path's rays, frame by frame, with the
//         same counted traversal the oracle's cost comes from. Per tree and segment: cost units and wall ms
//         (median and 99th percentile over the repeats). One thread.
//       swap cost: per tree, read + rebuild from the bucket file with the file cache warm (the label tool's own
//         load), the same with the file cache bypassed ("cold": every byte comes from the drive), and the upload
//         of the tree's two buffers to the GPU followed by glFinish.
//       writes ray_work.csv, ray_work_reps.csv, swap_cost.csv, measure.json and load_times_<warm|cold|warm_gpu>.csv
//       (the last three in the format `nosp_swap_scheduler label --load-ms` reads).
//
//   nosp_x178_swap_cost dump --dataset FILE [FILE ...] --out FILE.csv
//       one row per run of each .nospsws dataset: the tool's own J numbers, plus the oracle's swaps (count, target
//       trees, load ms), found by solving the same exact oracle again on the dataset's stored costs. The re-solved
//       cost must equal the stored one, or the dump is refused.
//
// Exit codes: 0 ok; 1 internal error (including a re-solve that differs); 2 usage or refused input; 3 I/O.

#include "x178_win.hpp"

#include "PowerStatus.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/FlatBvhSerialize.hpp"
#include "nosp/spatial/PathRaySet.hpp"
#include "nosp/spatial/PathSegmentation.hpp"
#include "nosp/spatial/SegmentCostMatrix.hpp"
#include "nosp/spatial/SwapBucket.hpp"
#include "nosp/spatial/SwapDataset.hpp"
#include "nosp/spatial/SwapProvenance.hpp"
#include "nosp/spatial/SwapScheduleOracle.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <nlohmann/json.hpp>

#include "raylib.h"
#include "rlgl.h"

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
#include <span>
#include <sstream>
#include <string>
#include <system_error>
#include <vector>

namespace {

namespace fs = std::filesystem;
namespace sp = nosp::spatial;
namespace rnd = nosp::render;

using Clock = std::chrono::steady_clock;

constexpr int kExitOk = 0;
constexpr int kExitError = 1;
constexpr int kExitUsage = 2;
constexpr int kExitIo = 3;

constexpr double kResolveTolerance = 1e-9;  // relative: re-solved oracle cost against the dataset's stored one

int Fail(int code, const std::string& msg) {
    std::fprintf(stderr, "nosp_x178_swap_cost: %s\n", msg.c_str());
    return code;
}

int Usage(const std::string& why) {
    std::fprintf(stderr,
                 "nosp_x178_swap_cost: %s\n"
                 "usage:\n"
                 "  nosp_x178_swap_cost measure --bucket FILE --out DIR [--reps 31] [--ray-work 1|0] [--gpu 1|0]\n"
                 "                              [--poses FILE --mesh bunny|PATH] [--allow-battery]\n"
                 "  nosp_x178_swap_cost dump --dataset FILE [FILE ...] --out FILE.csv\n",
                 why.c_str());
    return kExitUsage;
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
                bad_ = true;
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

    [[nodiscard]] std::vector<std::string> All(const std::string& k) const {
        const auto it = values_.find(k);
        return it == values_.end() ? std::vector<std::string>{} : it->second;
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

    [[nodiscard]] bool Bad() const { return bad_; }

private:
    std::map<std::string, std::vector<std::string>> values_;
    std::string key_;
    bool bad_ = false;
};

/// Linear-interpolated quantile, the same rule as nosp_swap_scheduler's load timing.
double Quantile(std::vector<double> v, double q) {
    if (v.empty()) return std::numeric_limits<double>::quiet_NaN();
    std::sort(v.begin(), v.end());
    const double pos = std::clamp(q, 0.0, 1.0) * double(v.size() - 1);
    const auto lo = static_cast<std::size_t>(std::floor(pos));
    const std::size_t hi = (std::min)(lo + 1, v.size() - 1);
    const double t = pos - double(lo);
    return v[lo] * (1.0 - t) + v[hi] * t;
}

double MsBetween(Clock::time_point t0, Clock::time_point t1) {
    return std::chrono::duration<double, std::milli>(t1 - t0).count();
}

std::string Fmt6(double v) {
    if (!std::isfinite(v)) return "nan";
    char buf[64];
    std::snprintf(buf, sizeof buf, "%.6f", v);
    return buf;
}

std::string Fmt17(double v) {
    if (!std::isfinite(v)) return "nan";
    char buf[64];
    std::snprintf(buf, sizeof buf, "%.17g", v);
    return buf;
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

bool EnsureDir(const fs::path& dir, std::string& err) {
    if (dir.empty()) return true;
    std::error_code ec;
    fs::create_directories(dir, ec);
    if (ec) {
        err = "cannot create " + dir.string() + ": " + ec.message();
        return false;
    }
    return true;
}

// ---------------------------------------------------------------------------
// measure
// ---------------------------------------------------------------------------

struct Stat {
    double median = std::numeric_limits<double>::quiet_NaN();
    double p99 = std::numeric_limits<double>::quiet_NaN();
};

Stat StatOf(const std::vector<double>& ms) { return Stat{ Quantile(ms, 0.5), Quantile(ms, 0.99) }; }

struct TreeSwap {
    std::uint64_t bytes = 0;
    std::uint64_t nodes = 0;
    std::uint64_t prims = 0;
    Stat warm, cold, gpu;
};

/// The nominal path's rays and segments, and the provenance a bucket built from them must carry
/// (the same steps as nosp_swap_scheduler's BuildReference).
struct Nominal {
    std::vector<sp::Triangle> tris;
    sp::PathSegmentation seg;
    sp::PathRaySet rays;
    sp::SwapProvenance expected;
    std::string meshShaHex;
    std::string poseShaHex;
};

int LoadNominal(const std::string& meshSpec, const std::string& posesPath, const sp::SwapProvenance& base,
                Nominal& out) {
    const std::string path = meshSpec == "bunny" ? std::string(rnd::kBunnyAssetRelativePath) : meshSpec;
    rnd::MeshLoadResult r = rnd::LoadObjMesh(path);
    if (!r.ok) {
        const std::string resolved = rnd::ResolveAssetPath(path);
        if (!resolved.empty()) r = rnd::LoadObjMesh(resolved);
    }
    if (!r.ok || r.mesh.Empty()) return Fail(kExitUsage, "cannot load a non-empty mesh from '" + meshSpec + "'");
    const float radius = r.mesh.BoundingRadius();
    if (!(radius > 0.0f) || !std::isfinite(radius)) return Fail(kExitUsage, "mesh radius is not positive");
    out.tris = std::move(r.mesh.triangles);
    const auto* bytes = reinterpret_cast<const std::uint8_t*>(out.tris.data());
    out.meshShaHex = sp::ComputeSha256Hex(std::span<const std::uint8_t>(bytes, out.tris.size() * sizeof(sp::Triangle)));

    std::vector<nosp::camera::OrbitPose> poses;
    std::string err;
    if (!sp::ReadPosesCsv(fs::path(posesPath), poses, err)) {
        return Fail(kExitUsage, "cannot read poses '" + posesPath + "': " + err);
    }
    if (poses.empty()) return Fail(kExitUsage, "pose file '" + posesPath + "' has no poses");
    if (!sp::ComputeFileSha256Hex(fs::path(posesPath), out.poseShaHex, &err)) return Fail(kExitIo, err);

    sp::SegmentationConfig segCfg;
    segCfg.segments = base.segments;
    if (!sp::PathSegmentation::Build(poses, radius, segCfg, out.seg, err)) {
        return Fail(kExitUsage, "segmentation refused: " + err);
    }
    sp::PathRayConfig rayCfg;
    rayCfg.gridResolution = base.gridResolution;
    if (!sp::PathRaySet::Build(poses, rayCfg, out.poseShaHex, out.rays, err)) {
        return Fail(kExitUsage, "ray set refused: " + err);
    }
    out.expected = base;
    if (!sp::HexToDigest(out.meshShaHex, out.expected.meshSha256) ||
        !sp::HexToDigest(out.poseShaHex, out.expected.poseSha256)) {
        return Fail(kExitIo, "sha256 digest failed");
    }
    out.expected.segmentationFp = out.seg.Fingerprint();
    out.expected.rayFp = out.rays.Fingerprint();
    return kExitOk;
}

struct RayWork {
    std::uint32_t frames = 0;
    std::uint32_t raysPerFrame = 0;
    std::uint32_t segments = 0;
    std::vector<std::uint32_t> segFrames;         ///< N
    std::vector<double> segCost;                  ///< (K+1) x N cost units
    std::vector<std::uint64_t> segBoxTests;       ///< (K+1) x N box tests (the two counts the cost units are made of)
    std::vector<std::uint64_t> segTriTests;       ///< (K+1) x N triangle tests
    std::vector<Stat> segMs;                      ///< (K+1) x N
    std::vector<std::vector<double>> repTotalMs;  ///< (K+1) x reps
};

/// Traces the nominal rays with every tree, `reps` times after one untimed pass. Repeats are the outer loop,
/// so a slow moment of the machine touches every tree alike.
int MeasureRayWork(const sp::SwapBucketFile& bucket, const Nominal& nom, std::uint32_t k, std::uint32_t reps,
                   RayWork& out) {
    const sp::SegmentCostConfig costCfg{};
    const std::uint32_t frames = nom.rays.FrameCount();
    const std::uint32_t n = nom.seg.SegmentCount();
    if (frames != nom.seg.FrameCount()) return Fail(kExitError, "ray frames differ from segmentation frames");
    const std::size_t treeCount = std::size_t(k) + 1;
    const auto segs = nom.seg.Segments();

    std::vector<std::byte> scratch(static_cast<std::size_t>(bucket.Header().MaxTreeBytes()));
    std::vector<sp::FlatBVH> trees(treeCount);
    for (std::size_t j = 0; j < treeCount; ++j) {
        bucket.ReserveSlot(trees[j]);
        if (!bucket.LoadTree(static_cast<std::uint32_t>(j), scratch, trees[j])) {
            return Fail(kExitIo, "load of tree " + std::to_string(j) + " failed");
        }
    }

    out.frames = frames;
    out.raysPerFrame = nom.rays.RaysPerFrame();
    out.segments = n;
    out.segFrames.resize(n);
    for (std::uint32_t s = 0; s < n; ++s) out.segFrames[s] = segs[s].frameCount;
    out.segCost.assign(treeCount * n, 0.0);
    out.segBoxTests.assign(treeCount * n, 0);
    out.segTriTests.assign(treeCount * n, 0);
    out.segMs.assign(treeCount * n, Stat{});
    out.repTotalMs.assign(treeCount, std::vector<double>{});

    std::vector<sp::RayHit> hits(nom.rays.RaysPerFrame());
    std::vector<double> frameMs(frames);
    std::vector<std::vector<double>> samples(treeCount * n);
    for (auto& v : samples) v.reserve(reps);

    for (std::uint32_t rep = 0; rep <= reps; ++rep) {  // rep 0 is the untimed pass that also fills the costs
        for (std::size_t j = 0; j < treeCount; ++j) {
            for (std::uint32_t s = 0; s < n; ++s) {
                double cost = 0.0;
                double ms = 0.0;
                std::uint64_t boxTests = 0, triTests = 0;
                const std::uint32_t last = segs[s].firstFrame + segs[s].frameCount;
                for (std::uint32_t f = segs[s].firstFrame; f < last; ++f) {
                    const Clock::time_point t0 = Clock::now();
                    const sp::TraversalStats st = sp::TraceRaySet(trees[j], nom.tris, nom.rays.FrameRange(f, 1), hits);
                    const Clock::time_point t1 = Clock::now();
                    frameMs[f] = MsBetween(t0, t1);
                    ms += frameMs[f];
                    cost += sp::CompositeTraversalCost(st, costCfg.ct, costCfg.ci);
                    boxTests += st.boxTests;
                    triTests += st.triTests;
                }
                if (rep == 0) {
                    out.segCost[j * n + s] = cost;
                    out.segBoxTests[j * n + s] = boxTests;
                    out.segTriTests[j * n + s] = triTests;
                } else {
                    samples[j * n + s].push_back(ms);
                }
            }
            if (rep > 0) {
                double total = 0.0;
                for (std::uint32_t s = 0; s < n; ++s) total += samples[j * n + s].back();
                out.repTotalMs[j].push_back(total);
            }
        }
    }
    for (std::size_t i = 0; i < samples.size(); ++i) out.segMs[i] = StatOf(samples[i]);
    return kExitOk;
}

/// Warm loads: the label tool's own load (seek + read through the open bucket + rebuild), file cache warm.
int MeasureWarm(const sp::SwapBucketFile& bucket, std::uint32_t k, std::uint32_t reps, std::vector<TreeSwap>& out) {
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
            ms.push_back(MsBetween(t0, t1));
        }
        out[j].bytes = bucket.Header().entries[j].byteSize;
        out[j].nodes = slot.nodes.size();
        out[j].prims = slot.primIndices.size();
        out[j].warm = StatOf(ms);
    }
    return kExitOk;
}

/// Cold loads: the same bytes read with the file cache bypassed, then the same rebuild. False (with the cold
/// columns left empty) when the file cannot be opened unbuffered; a failed read or rebuild is an error.
int MeasureCold(const std::string& bucketPath, const sp::SwapBucketFile& bucket, std::uint32_t k, std::uint32_t reps,
                std::vector<TreeSwap>& out, bool& available) {
    available = false;
    void* handle = x178::OpenUnbuffered(bucketPath.c_str());
    if (handle == nullptr) return kExitOk;
    const std::uint64_t capacity = x178::UnbufferedCapacity(bucket.Header().MaxTreeBytes());
    std::byte* buffer = x178::AllocAligned(capacity);
    if (buffer == nullptr) {
        x178::CloseUnbuffered(handle);
        return Fail(kExitError, "cannot allocate the unbuffered read buffer");
    }
    sp::FlatBVH slot;
    bucket.ReserveSlot(slot);
    int code = kExitOk;
    for (std::uint32_t j = 0; j <= k && code == kExitOk; ++j) {
        const sp::SwapBucketEntry& e = bucket.Header().entries[j];
        std::vector<double> ms;
        ms.reserve(reps);
        for (std::uint32_t r = 0; r <= reps; ++r) {  // r 0 is untimed
            std::uint64_t delta = 0;
            const Clock::time_point t0 = Clock::now();
            const bool readOk = x178::ReadUnbuffered(handle, e.byteOffset, e.byteSize, buffer, capacity, &delta);
            const bool ok = readOk && sp::DeserializeInto(std::span<const std::byte>(buffer + delta,
                                                                                     static_cast<std::size_t>(e.byteSize)),
                                                          slot);
            const Clock::time_point t1 = Clock::now();
            if (!ok) {
                code = Fail(kExitIo, "unbuffered load of tree " + std::to_string(j) + " failed");
                break;
            }
            if (slot.nodes.size() != out[j].nodes || slot.primIndices.size() != out[j].prims) {
                code = Fail(kExitError, "unbuffered load of tree " + std::to_string(j) + " gave a different tree");
                break;
            }
            if (r > 0) ms.push_back(MsBetween(t0, t1));
        }
        if (code == kExitOk) out[j].cold = StatOf(ms);
    }
    x178::FreeAligned(buffer);
    x178::CloseUnbuffered(handle);
    available = code == kExitOk;
    return code;
}

/// GPU upload: the tree's node buffer and index buffer go to two new GL buffers, then glFinish. A hidden window
/// gives the context. `renderer` receives GL_RENDERER; false `available` when no context could be made.
int MeasureGpu(const sp::SwapBucketFile& bucket, std::uint32_t k, std::uint32_t reps, std::vector<TreeSwap>& out,
               bool& available, std::string& renderer) {
    available = false;
    SetTraceLogLevel(LOG_WARNING);
    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(64, 64, "nosp_x178_swap_cost");
    if (!IsWindowReady()) return kExitOk;
    renderer = x178::GlRenderer();

    std::vector<std::byte> scratch(static_cast<std::size_t>(bucket.Header().MaxTreeBytes()));
    sp::FlatBVH slot;
    bucket.ReserveSlot(slot);
    int code = kExitOk;
    for (std::uint32_t j = 0; j <= k; ++j) {
        if (!bucket.LoadTree(j, scratch, slot)) {
            code = Fail(kExitIo, "load of tree " + std::to_string(j) + " failed");
            break;
        }
        const std::size_t nodeBytes = slot.nodes.size() * sizeof(sp::BvhNode);
        const std::size_t primBytes = slot.primIndices.size() * sizeof(std::uint32_t);
        if (nodeBytes > 0x7FFFFFFFull || primBytes > 0x7FFFFFFFull) {
            code = Fail(kExitError, "tree " + std::to_string(j) + " is too large for one GL buffer");
            break;
        }
        std::vector<double> ms;
        ms.reserve(reps);
        for (std::uint32_t r = 0; r <= reps; ++r) {  // r 0 is untimed
            const Clock::time_point t0 = Clock::now();
            const unsigned int a = rlLoadVertexBuffer(slot.nodes.data(), static_cast<int>(nodeBytes), false);
            const unsigned int b = rlLoadVertexBuffer(slot.primIndices.data(), static_cast<int>(primBytes), false);
            x178::GlFinish();
            const Clock::time_point t1 = Clock::now();
            rlUnloadVertexBuffer(a);
            rlUnloadVertexBuffer(b);
            x178::GlFinish();
            if (a == 0 || b == 0) {
                code = Fail(kExitError, "GL buffer creation failed for tree " + std::to_string(j));
                break;
            }
            if (r > 0) ms.push_back(MsBetween(t0, t1));
        }
        if (code != kExitOk) break;
        out[j].gpu = StatOf(ms);
    }
    CloseWindow();
    available = code == kExitOk;
    return code;
}

/// One file in the format `nosp_swap_scheduler label --load-ms` reads.
std::string LoadTimesCsv(const std::vector<TreeSwap>& trees, std::uint32_t k, std::uint32_t reps, int ac,
                         const std::vector<Stat>& stat) {
    std::ostringstream csv;
    csv << "tree,role,bytes,reps,median_ms,p99_ms,store,ac_line_status\n";
    for (std::uint32_t j = 0; j <= k; ++j) {
        csv << j << ',' << (j == k ? "whole_path" : "schedulable") << ',' << trees[j].bytes << ',' << reps << ','
            << Fmt6(stat[j].median) << ',' << Fmt6(stat[j].p99) << ",disk," << (ac > 0 ? 1 : 0) << '\n';
    }
    return csv.str();
}

int RunMeasure(Args& a) {
    const std::string bucketPath = a.Str("bucket");
    const std::string outDir = a.Str("out");
    const std::string posesPath = a.Str("poses");
    const std::string meshSpec = a.Str("mesh", "bunny");
    const long long reps = a.Int("reps", 31);
    const long long rayWork = a.Int("ray-work", 1);
    const long long gpu = a.Int("gpu", 1);
    const bool allowBattery = a.Has("allow-battery");
    if (a.Bad()) return Usage("malformed numeric argument");
    if (bucketPath.empty() || outDir.empty()) return Usage("--bucket and --out are required");
    if (reps < 1 || reps > 10000) return Usage("--reps must be in [1, 10000]");
    if ((rayWork != 0 && rayWork != 1) || (gpu != 0 && gpu != 1)) return Usage("--ray-work and --gpu take 0 or 1");
    if (rayWork == 1 && posesPath.empty()) return Usage("--ray-work 1 needs --poses (and --mesh)");

    const int ac = nosp::tools::AcLineStatus();
    if (ac == 0 && !allowBattery) {
        return Fail(kExitUsage, "refusing to time on battery power (plug in, or pass --allow-battery)");
    }
    const auto repCount = static_cast<std::uint32_t>(reps);

    std::string err;
    sp::SwapBucket header;
    {
        sp::SwapBucketFile probe;
        if (!probe.Open(fs::path(bucketPath), sp::BucketStore::Disk, nullptr, err)) {
            return Fail(kExitUsage, "bucket refused: " + err);
        }
        header = probe.Header();
    }
    const std::uint32_t k = header.k;
    const std::uint32_t n = header.n;
    if (k < 1 || k > sp::kMaxSwapTrees || header.entries.size() != std::size_t(k) + 1) {
        return Fail(kExitUsage, "bucket K is outside [1, 5]");
    }

    Nominal nominal;
    if (rayWork == 1) {
        if (const int c = LoadNominal(meshSpec, posesPath, header.prov, nominal); c != kExitOk) return c;
    }
    sp::SwapBucketFile bucket;
    if (!bucket.Open(fs::path(bucketPath), sp::BucketStore::Disk, rayWork == 1 ? &nominal.expected : nullptr, err)) {
        return Fail(kExitUsage, "bucket refused: " + err);
    }
    if (!EnsureDir(fs::path(outDir), err)) return Fail(kExitIo, err);

    // Swap cost first (short), then the ray work.
    std::vector<TreeSwap> swap(std::size_t(k) + 1);
    if (const int c = MeasureWarm(bucket, k, repCount, swap); c != kExitOk) return c;
    bool coldAvailable = false;
    if (const int c = MeasureCold(bucketPath, bucket, k, repCount, swap, coldAvailable); c != kExitOk) return c;
    bool gpuAvailable = false;
    std::string renderer;
    if (gpu == 1) {
        if (const int c = MeasureGpu(bucket, k, repCount, swap, gpuAvailable, renderer); c != kExitOk) return c;
        if (!gpuAvailable) return Fail(kExitIo, "no OpenGL context for the upload timing (pass --gpu 0 to skip it)");
    }

    RayWork work;
    if (rayWork == 1) {
        if (const int c = MeasureRayWork(bucket, nominal, k, repCount, work); c != kExitOk) return c;
    }

    // -- files --
    std::ostringstream swapCsv;
    swapCsv << "tree,role,bytes,nodes,prims,reps,warm_median_ms,warm_p99_ms,cold_median_ms,cold_p99_ms,"
               "gpu_upload_median_ms,gpu_upload_p99_ms\n";
    for (std::uint32_t j = 0; j <= k; ++j) {
        const TreeSwap& t = swap[j];
        swapCsv << j << ',' << (j == k ? "whole_path" : "schedulable") << ',' << t.bytes << ',' << t.nodes << ','
                << t.prims << ',' << repCount << ',' << Fmt6(t.warm.median) << ',' << Fmt6(t.warm.p99) << ','
                << Fmt6(t.cold.median) << ',' << Fmt6(t.cold.p99) << ',' << Fmt6(t.gpu.median) << ','
                << Fmt6(t.gpu.p99) << '\n';
    }
    const fs::path dir(outDir);
    if (!WriteTextFile(dir / "swap_cost.csv", swapCsv.str(), err)) return Fail(kExitIo, err);

    std::vector<Stat> warm(swap.size()), cold(swap.size()), warmGpu(swap.size());
    for (std::size_t j = 0; j < swap.size(); ++j) {
        warm[j] = swap[j].warm;
        cold[j] = swap[j].cold;
        warmGpu[j] = Stat{ swap[j].warm.median + swap[j].gpu.median, swap[j].warm.p99 + swap[j].gpu.p99 };
    }
    if (!WriteTextFile(dir / "load_times_warm.csv", LoadTimesCsv(swap, k, repCount, ac, warm), err)) return Fail(kExitIo, err);
    if (coldAvailable &&
        !WriteTextFile(dir / "load_times_cold.csv", LoadTimesCsv(swap, k, repCount, ac, cold), err)) {
        return Fail(kExitIo, err);
    }
    if (gpuAvailable &&
        !WriteTextFile(dir / "load_times_warm_gpu.csv", LoadTimesCsv(swap, k, repCount, ac, warmGpu), err)) {
        return Fail(kExitIo, err);
    }

    nlohmann::json j;
    j["tool"] = "nosp_x178_swap_cost";
    j["subcommand"] = "measure";
    j["bucket"] = bucketPath;
    j["K"] = k;
    j["N"] = n;
    j["reps"] = repCount;
    j["power_ac_line_status"] = ac;
    j["allow_battery"] = allowBattery;
    j["cold_available"] = coldAvailable;
    j["cold_method"] = "FILE_FLAG_NO_BUFFERING read of the tree's bytes (Windows file cache bypassed) + rebuild";
    j["gpu_measured"] = gpuAvailable;
    j["gpu_method"] = "glBufferData of the node buffer and the index buffer (two new buffers) + glFinish";
    j["gl_renderer"] = renderer;
    j["ray_work_measured"] = rayWork == 1;
    j["threads"] = 1;

    if (rayWork == 1) {
        const std::size_t treeCount = std::size_t(k) + 1;
        std::ostringstream workCsv;
        workCsv << "tree,role,segment,frames,cost_units,median_ms,p99_ms,box_tests,tri_tests\n";
        std::ostringstream repsCsv;
        repsCsv << "tree,rep,total_ms\n";
        nlohmann::json trees = nlohmann::json::array();
        double allCost = 0.0, allMs = 0.0;
        for (std::size_t t = 0; t < treeCount; ++t) {
            double cost = 0.0, ms = 0.0;
            for (std::uint32_t s = 0; s < work.segments; ++s) {
                const std::size_t i = t * work.segments + s;
                workCsv << t << ',' << (t == k ? "whole_path" : "schedulable") << ',' << s << ',' << work.segFrames[s]
                        << ',' << Fmt17(work.segCost[i]) << ',' << Fmt6(work.segMs[i].median) << ','
                        << Fmt6(work.segMs[i].p99) << ',' << work.segBoxTests[i] << ',' << work.segTriTests[i]
                        << '\n';
                cost += work.segCost[i];
                ms += work.segMs[i].median;
            }
            for (std::size_t r = 0; r < work.repTotalMs[t].size(); ++r) {
                repsCsv << t << ',' << r << ',' << Fmt6(work.repTotalMs[t][r]) << '\n';
            }
            allCost += cost;
            allMs += ms;
            trees.push_back(nlohmann::json{ { "tree", t },
                                            { "cost_units", cost },
                                            { "sum_of_segment_median_ms", ms },
                                            { "path_total_median_ms", Quantile(work.repTotalMs[t], 0.5) },
                                            { "path_total_min_ms", Quantile(work.repTotalMs[t], 0.0) },
                                            { "path_total_max_ms", Quantile(work.repTotalMs[t], 1.0) } });
        }
        if (!WriteTextFile(dir / "ray_work.csv", workCsv.str(), err)) return Fail(kExitIo, err);
        if (!WriteTextFile(dir / "ray_work_reps.csv", repsCsv.str(), err)) return Fail(kExitIo, err);
        j["mesh"] = meshSpec;
        j["mesh_sha256"] = nominal.meshShaHex;
        j["pose_file"] = posesPath;
        j["pose_sha256"] = nominal.poseShaHex;
        j["frames"] = work.frames;
        j["rays_per_frame"] = work.raysPerFrame;
        j["ray_work_trees"] = trees;
        j["cost_unit_weights"] = { { "box_test", sp::SegmentCostConfig{}.ct },
                                   { "triangle_test", sp::SegmentCostConfig{}.ci } };
        j["cost_units_per_ms_all_trees"] = allMs > 0.0 ? allCost / allMs : 0.0;
    }
    if (!WriteTextFile(dir / "measure.json", j.dump(2) + "\n", err)) return Fail(kExitIo, err);

    std::printf("measure: K=%u trees + whole path, N=%u, %u repeats, cold %s, gpu %s%s%s\n", k, n, repCount,
                coldAvailable ? "yes" : "no", gpuAvailable ? "yes" : "no", renderer.empty() ? "" : " on ",
                renderer.c_str());
    for (std::uint32_t t = 0; t <= k; ++t) {
        std::printf("  tree %u: %llu bytes, warm %s ms, cold %s ms, gpu upload %s ms\n", t,
                    static_cast<unsigned long long>(swap[t].bytes), Fmt6(swap[t].warm.median).c_str(),
                    Fmt6(swap[t].cold.median).c_str(), Fmt6(swap[t].gpu.median).c_str());
    }
    std::printf("wrote %s\n", (dir / "measure.json").string().c_str());
    return kExitOk;
}

// ---------------------------------------------------------------------------
// dump
// ---------------------------------------------------------------------------

const char* RegimeName(sp::SwapRegime r) {
    switch (r) {
        case sp::SwapRegime::R1NominalTrain: return "R1NominalTrain";
        case sp::SwapRegime::R1HalfFrameTest: return "R1HalfFrameTest";
        case sp::SwapRegime::R2Train: return "R2Train";
        case sp::SwapRegime::R2Val: return "R2Val";
        case sp::SwapRegime::R2Test: return "R2Test";
    }
    return "unknown";
}

/// The run's segments as a PathSegmentation. The oracle reads only the frame ranges, so the arc values are
/// plain frame fractions; the caller checks the re-solved cost against the stored one.
bool SegmentationOf(const sp::SwapRun& run, std::uint32_t n, sp::PathSegmentation& out, std::string& err) {
    if (run.framesPerSegment.size() != n) {
        err = "frames-per-segment table has the wrong size";
        return false;
    }
    std::vector<std::uint32_t> frameSeg;
    std::vector<float> frameArc;
    frameSeg.reserve(run.frames);
    frameArc.reserve(run.frames);
    for (std::uint32_t s = 0; s < n; ++s) {
        for (std::uint32_t c = 0; c < run.framesPerSegment[s]; ++c) frameSeg.push_back(s);
    }
    if (frameSeg.size() != run.frames) {
        err = "frames-per-segment table does not add up to the frame count";
        return false;
    }
    for (std::uint32_t f = 0; f < run.frames; ++f) {
        frameArc.push_back(run.frames > 1 ? float(f) / float(run.frames - 1) : 0.0f);
    }
    return sp::PathSegmentation::FromFrameSegments(frameSeg, frameArc, n, out, err);
}

int RunDump(Args& a) {
    const std::vector<std::string> paths = a.All("dataset");
    const std::string outPath = a.Str("out");
    if (paths.empty() || outPath.empty()) return Usage("dump needs --dataset FILE [FILE ...] and --out FILE.csv");

    std::ostringstream csv;
    csv << "dataset,lambda,frame_ms,K,N,regime,seed,frames,oracle_J,best_single_J,whole_path_J,best_single_tree,"
           "oracle_ray_cost,oracle_swaps,oracle_swap_load_ms,oracle_stall_frames";
    for (std::uint32_t j = 0; j < sp::kMaxSwapTrees; ++j) csv << ",swaps_to_" << j;
    for (std::uint32_t j = 0; j < sp::kMaxSwapTrees; ++j) csv << ",load_ms_" << j;
    csv << '\n';

    std::string err;
    std::size_t rows = 0;
    for (const std::string& path : paths) {
        sp::SwapDataset ds;
        if (!sp::SwapDataset::Load(fs::path(path), ds, err)) return Fail(kExitIo, "'" + path + "': " + err);
        const std::uint32_t k = ds.k;
        const std::uint32_t n = ds.n;
        if (k < 1 || k > sp::kMaxSwapTrees || ds.loadMs.size() != k) return Fail(kExitUsage, "'" + path + "': bad K");

        // The label tool starts every run on the nominal run's best single tree.
        const sp::SwapRun* nominal = nullptr;
        for (const sp::SwapRun& run : ds.runs) {
            if (run.regime == sp::SwapRegime::R1NominalTrain) {
                nominal = &run;
                break;
            }
        }
        if (nominal == nullptr || nominal->bestSingleTree >= k) {
            return Fail(kExitUsage, "'" + path + "': no nominal run to take the starting tree from");
        }
        const auto initial = static_cast<std::uint8_t>(nominal->bestSingleTree);

        sp::SwapCostModel model;
        model.lambda = ds.lambda;
        model.frameMs = ds.frameMs;
        for (std::uint32_t j = 0; j < k; ++j) model.loadMs[j] = ds.loadMs[j];

        const std::string name = fs::path(path).filename().string();
        for (const sp::SwapRun& run : ds.runs) {
            if (run.segmentCost.size() != (std::size_t(k) + 1) * n ||
                run.frameCost.size() != (std::size_t(k) + 1) * run.frames) {
                return Fail(kExitUsage, "'" + path + "': a run's cost tables have the wrong size");
            }
            sp::PathSegmentation seg;
            if (!SegmentationOf(run, n, seg, err)) return Fail(kExitError, "'" + path + "': " + err);
            const std::span<const double> costs(run.segmentCost.data(), std::size_t(k) * n);
            const std::span<const double> perFrame(run.frameCost.data(), std::size_t(k) * run.frames);
            const sp::OracleSchedule oracle = sp::SolveSwapSchedule(costs, seg, model, initial);
            if (oracle.active.empty()) return Fail(kExitError, "'" + path + "': the oracle is infeasible for a run");
            std::uint32_t stall = 0;
            std::uint32_t dropped = 0;
            const double realized = sp::RealizedCost(perFrame, oracle.events, seg, model, initial, &stall, &dropped);
            const double scale = (std::max)(1.0, std::fabs(run.oracleJ));
            if (!(std::fabs(realized - run.oracleJ) <= kResolveTolerance * scale) || dropped != 0) {
                return Fail(kExitError, "'" + path + "': the re-solved oracle cost " + Fmt17(realized) +
                                            " differs from the stored " + Fmt17(run.oracleJ) + " (" +
                                            RegimeName(run.regime) + " seed " + std::to_string(run.seed) + ")");
            }
            std::array<std::uint32_t, sp::kMaxSwapTrees> toTree{};
            double loadMs = 0.0;
            for (const sp::SwapEvent& e : oracle.events) {
                if (e.to >= k) return Fail(kExitError, "'" + path + "': an oracle event names a tree outside the bucket");
                ++toTree[e.to];
                loadMs += model.loadMs[e.to];
            }
            csv << name << ',' << Fmt17(ds.lambda) << ',' << Fmt17(ds.frameMs) << ',' << k << ',' << n << ','
                << RegimeName(run.regime) << ',' << run.seed << ',' << run.frames << ',' << Fmt17(run.oracleJ) << ','
                << Fmt17(run.bestSingleJ) << ',' << Fmt17(run.wholePathJ) << ',' << run.bestSingleTree << ','
                << Fmt17(run.oracleJ - ds.lambda * loadMs) << ',' << oracle.events.size() << ',' << Fmt17(loadMs)
                << ',' << stall;
            for (std::uint32_t j = 0; j < sp::kMaxSwapTrees; ++j) csv << ',' << toTree[j];
            for (std::uint32_t j = 0; j < sp::kMaxSwapTrees; ++j) csv << ',' << Fmt17(j < k ? ds.loadMs[j] : 0.0);
            csv << '\n';
            ++rows;
        }
    }
    const fs::path out(outPath);
    if (!EnsureDir(out.parent_path(), err)) return Fail(kExitIo, err);
    if (!WriteTextFile(out, csv.str(), err)) return Fail(kExitIo, err);
    std::printf("dump: %zu runs of %zu datasets -> %s\n", rows, paths.size(), outPath.c_str());
    return kExitOk;
}

} // namespace

int main(int argc, char** argv) {
    if (argc < 2) return Usage("missing subcommand");
    const std::string cmd = argv[1];
    try {
        Args args(argc, argv);
        if (args.Bad()) return Usage("a value came before any --flag");
        if (cmd == "measure") return RunMeasure(args);
        if (cmd == "dump") return RunDump(args);
        return Usage("unknown subcommand '" + cmd + "'");
    } catch (const std::exception& e) {
        return Fail(kExitError, std::string("unhandled exception: ") + e.what());
    }
}
