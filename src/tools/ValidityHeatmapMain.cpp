// nosp_validity_heatmap: measure how long a held split plane stays good around each
// orbit anchor, and write the per-anchor validity map (plan
// .ignore/implementation/plan_plane_validity_radius_heatmap.md, Stage 2 item 3).
//
// Outputs in --out DIR:
//   anchors.csv            one row per anchor: direction, r*, β*, noise floor, flags
//   retention_samples.csv  one row per neighbor pose
//   timing.csv             wall time per anchor (kept apart from the deterministic outputs)
//   map.nospvrm            runtime radius map consumed by RadiusMapGate
//   provenance.json        command, mesh identity, and the configuration used
//
// Exit codes: 0 PASS, 1 ERROR (bad arguments, mesh not loadable), 2 env
// (--held model needs the Model 1 predictor, which is not wired yet).

#include "nosp/camera/NeighborhoodSampler.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/neural/ValidityRadiusMap.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/PlaneRetentionProbe.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <limits>
#include <random>
#include <string>
#include <thread>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

constexpr int kExitPass = 0;
constexpr int kExitError = 1;
constexpr int kExitEnv = 2;
constexpr const char* kDefaultMesh = "external/3d/bunny.obj.txt";
constexpr const char* kSoupMesh = "soup";

struct Args {
    std::filesystem::path out;
    std::string mesh = kDefaultMesh;
    std::string held = "oracle";
    std::uint32_t anchors = 256;
    std::uint32_t rays = 64;
    std::uint64_t seed = 1337;
    float epsFlat = 0.005f;
    float retention = 0.97f;
    std::uint32_t threads = 1;
    std::vector<float> shells;
    bool smoke = false;
    std::string commandLine;
};

void PrintUsage() {
    std::fprintf(stderr,
        "usage: nosp_validity_heatmap --out DIR [--mesh PATH|bunny|soup] [--anchors N] [--rays M]\n"
        "                             [--seed S] [--held oracle|model] [--eps-flat E]\n"
        "                             [--retention R] [--threads T] [--shells S1,S2,...|N] [--smoke] [--help]\n");
}

bool ParseArgs(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        const std::string flag = argv[i];
        const auto next = [&](std::string& dst) {
            if (i + 1 >= argc) return false;
            dst = argv[++i];
            return true;
        };
        std::string value;
        if (flag == "--out") {
            if (!next(value)) return false;
            a.out = value;
        } else if (flag == "--mesh") {
            if (!next(a.mesh)) return false;
        } else if (flag == "--held") {
            if (!next(a.held)) return false;
        } else if (flag == "--anchors") {
            if (!next(value)) return false;
            a.anchors = static_cast<std::uint32_t>(std::strtoul(value.c_str(), nullptr, 10));
        } else if (flag == "--rays") {
            if (!next(value)) return false;
            a.rays = static_cast<std::uint32_t>(std::strtoul(value.c_str(), nullptr, 10));
        } else if (flag == "--seed") {
            if (!next(value)) return false;
            a.seed = std::strtoull(value.c_str(), nullptr, 10);
        } else if (flag == "--eps-flat") {
            if (!next(value)) return false;
            a.epsFlat = std::strtof(value.c_str(), nullptr);
        } else if (flag == "--retention") {
            if (!next(value)) return false;
            a.retention = std::strtof(value.c_str(), nullptr);
        } else if (flag == "--threads") {
            if (!next(value)) return false;
            a.threads = static_cast<std::uint32_t>(std::strtoul(value.c_str(), nullptr, 10));
        } else if (flag == "--shells") {
            if (!next(value)) return false;
            if (value.find(',') != std::string::npos) {
                std::size_t start = 0;
                while (start < value.size()) {
                    auto comma = value.find(',', start);
                    if (comma == std::string::npos) comma = value.size();
                    const float s = std::strtof(value.substr(start, comma - start).c_str(), nullptr);
                    if (s > 0.0f) a.shells.push_back(s);
                    start = comma + 1;
                }
            } else {
                const int n = std::atoi(value.c_str());
                if (n > 1) {
                    for (int s = 0; s < n; ++s) {
                        a.shells.push_back(1.0f + 0.25f * float(s));
                    }
                } else if (n == 1) {
                    a.shells.push_back(1.0f);
                }
            }
        } else if (flag == "--smoke") {
            a.smoke = true;
        } else if (flag == "--help" || flag == "-h") {
            PrintUsage();
            std::exit(kExitPass);
        } else {
            std::fprintf(stderr, "unknown argument: %s\n", flag.c_str());
            return false;
        }
    }
    if (a.out.empty() || a.anchors == 0 || a.rays < 16) {
        return false;
    }
    if (a.held != "oracle" && a.held != "model") {
        return false;
    }
    return true;
}

/// Deterministic triangle soup for --smoke (no asset dependency).
std::vector<spatial::Triangle> MakeSoup(std::uint32_t count, std::uint32_t seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> u(-1.0f, 1.0f);
    std::vector<spatial::Triangle> tris;
    tris.reserve(count);
    for (std::uint32_t i = 0; i < count; ++i) {
        const Vector3 c{ u(rng), u(rng), u(rng) };
        const auto jitter = [&]() { return u(rng) * 0.15f; };
        spatial::Triangle t{};
        t.v0 = { c.x + jitter(), c.y + jitter(), c.z + jitter() };
        t.v1 = { c.x + jitter(), c.y + jitter(), c.z + jitter() };
        t.v2 = { c.x + jitter(), c.y + jitter(), c.z + jitter() };
        tris.push_back(t);
    }
    return tris;
}

std::uint64_t Fnv1a64(const std::string& text) {
    std::uint64_t h = 1469598103934665603ull;
    for (const unsigned char c : text) {
        h ^= c;
        h *= 1099511628211ull;
    }
    return h;
}

std::string Fmt(double v) {
    if (!std::isfinite(v)) {
        return std::isnan(v) ? "nan" : (v > 0 ? "inf" : "-inf");
    }
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%.9g", v);
    return buf;
}

std::string EscapeJson(std::string_view s) {
    std::string out;
    out.reserve(s.size() + 16);
    for (char c : s) {
        switch (c) {
        case '\\': out += "\\\\"; break;
        case '"':  out += "\\\""; break;
        case '\b': out += "\\b"; break;
        case '\f': out += "\\f"; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
        default:
            if (static_cast<unsigned char>(c) < 0x20) {
                char buf[8];
                std::snprintf(buf, sizeof(buf), "\\u%04x", static_cast<unsigned char>(c));
                out += buf;
            } else {
                out += c;
            }
            break;
        }
    }
    return out;
}

std::string ResolveMeshPath(const std::string& path) {
    if (path == kSoupMesh) return kSoupMesh;
    std::string candidate = (path == "bunny") ? kDefaultMesh : path;
    if (std::filesystem::exists(candidate)) {
        return candidate;
    }
    for (const auto& prefix : { "../", "../../", "../../../" }) {
        std::filesystem::path p = std::filesystem::path(prefix) / candidate;
        if (std::filesystem::exists(p)) {
            return p.generic_string();
        }
    }
    return candidate;
}

/// Held plane = the labeler's winner at the anchor, across both candidate families.
/// A view-depth winner is rebuilt with the same interval and slider the labeler used,
/// so its world plane is exactly the one that was scored.
SplitPlane WinningPlane(const EvaluationResult& labeled, const Camera3D& camera, const BoundingBox& bounds) {
    const bool depthWins = labeled.viewDepthValid &&
                           (!labeled.bestSplit.valid || labeled.viewDepthBestCost < labeled.bestSplit.cost);
    if (depthWins) {
        return BuildViewDepthSplit(ComputeViewDepthInterval(camera, bounds), labeled.viewDepthBestT);
    }
    return SplitPlane::AxisAligned(labeled.bestSplit.axis, bounds, labeled.bestSplit.offset);
}

} // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args)) {
        PrintUsage();
        return kExitError;
    }
    for (int i = 0; i < argc; ++i) {
        if (i) args.commandLine += ' ';
        args.commandLine += argv[i];
    }

    if (args.held == "model") {
        std::fprintf(stderr,
            "nosp_validity_heatmap: --held model needs the Model 1 predictor, which is not wired "
            "(runtime-inference-replay-runner is not built). No fallback is used.\n");
        return kExitEnv;
    }

    // Mesh: a file, or the built-in soup for --smoke.
    std::vector<spatial::Triangle> tris;
    Vector3 center{};
    float R = 1.0f;
    BoundingBox bounds{};
    const std::string resolvedMesh = ResolveMeshPath(args.mesh);
    std::string meshLabel = resolvedMesh;
    if (resolvedMesh == kSoupMesh || (args.smoke && (args.mesh == kDefaultMesh || args.mesh == "bunny"))) {
        if (resolvedMesh != kSoupMesh) {
            // --smoke replaces the bunny with the built-in soup for speed. Say so on
            // stderr; provenance.json records mesh = "soup".
            std::fprintf(stderr, "nosp_validity_heatmap: --smoke uses the built-in soup instead of %s\n",
                         args.mesh.c_str());
        }
        tris = MakeSoup(300, 7u);
        meshLabel = kSoupMesh;
    } else {
        const render::MeshLoadResult loaded = render::LoadObjMesh(resolvedMesh);
        if (!loaded.ok || loaded.mesh.Empty()) {
            std::fprintf(stderr, "nosp_validity_heatmap: cannot load mesh %s\n", resolvedMesh.c_str());
            return kExitError;
        }
        tris = loaded.mesh.triangles;
        meshLabel = loaded.path;
    }
    bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    center = { (bounds.min.x + bounds.max.x) * 0.5f, (bounds.min.y + bounds.max.y) * 0.5f,
               (bounds.min.z + bounds.max.z) * 0.5f };
    R = 0.5f * std::sqrt((bounds.max.x - bounds.min.x) * (bounds.max.x - bounds.min.x) +
                         (bounds.max.y - bounds.min.y) * (bounds.max.y - bounds.min.y) +
                         (bounds.max.z - bounds.min.z) * (bounds.max.z - bounds.min.z));
    if (!(R > 0.0f)) {
        std::fprintf(stderr, "nosp_validity_heatmap: degenerate mesh bounds\n");
        return kExitError;
    }

    // Probe configuration. Smoke uses a coarser neighborhood so CTest finishes quickly.
    ProbeConfig cfg{};
    cfg.rayGridResolution = args.rays;
    cfg.epsilonFlat = args.epsFlat;
    cfg.retentionThreshold = args.retention;
    cfg.neighborhood.seed = args.seed;
    if (args.smoke) {
        cfg.neighborhood.directionsPerShell = 4;
        cfg.neighborhood.lookBearings = 2;
        cfg.neighborhood.noiseJitters = 2;
        cfg.viewDepthSteps = 0;
    }
    const std::uint32_t neighborCount = camera::NeighborCount(cfg.neighborhood);

    camera::OrbitParams orbit{};
    orbit.count = static_cast<int>(args.anchors);
    if (!args.shells.empty()) {
        orbit.radiusMode = camera::RadiusMode::Shells;
        orbit.radiusScales = args.shells;
    }
    const std::vector<camera::OrbitPose> poses = camera::OrbitRig::Generate(bounds, orbit);
    if (poses.empty()) {
        std::fprintf(stderr, "nosp_validity_heatmap: orbit generation produced no anchors\n");
        return kExitError;
    }

    std::error_code ec;
    std::filesystem::create_directories(args.out, ec);
    std::ofstream anchorsCsv(args.out / "anchors.csv");
    std::ofstream samplesCsv(args.out / "retention_samples.csv");
    std::ofstream timingCsv(args.out / "timing.csv");
    if (!anchorsCsv || !samplesCsv || !timingCsv) {
        std::fprintf(stderr, "nosp_validity_heatmap: cannot write to %s\n", args.out.string().c_str());
        return kExitError;
    }
    anchorsCsv << "anchor_id,az_deg,el_deg,orbit_radius_R,valid_radius_R,look_tolerance_deg,"
                  "noise_floor_rho,noise_limited,flat_count,out_of_view_count\n";
    samplesCsv << "anchor_id,neighbor_index,kind,shell,c_held,c_opt,c_sah,rho,flat,pass\n";
    timingCsv << "anchor_id,seconds\n";

    const PlaneRetentionProbe probe(tris, cfg);

    struct AnchorResult {
        std::uint32_t index = 0;
        double azDeg = 0.0;
        double elDeg = 0.0;
        float distOverR = 0.0f;
        AnchorRetention ret{};
        std::vector<RetentionSample> samples;
        neural::RadiusMapEntry mapEntry{};
        double seconds = 0.0;
    };
    std::vector<AnchorResult> results(poses.size());

    auto processAnchor = [&](const camera::OrbitPose& pose, AnchorResult& res,
                             ProbeScratch& scratch,
                             std::vector<Ray>& anchorRays,
                             std::vector<RayHit>& anchorHits,
                             std::vector<std::uint32_t>& anchorIndices,
                             BuildArena& anchorArena) {
        const auto t0 = std::chrono::steady_clock::now();
        const Camera3D& cam = pose.camera;

        camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGridResolution, cfg.aspectRatio, anchorRays, 0);
        anchorHits.resize(anchorRays.size());
        const EvaluationResult labeled = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
            tris, cam, bounds, anchorRays, anchorHits, anchorIndices, anchorArena, cfg);
        const SplitPlane held = WinningPlane(labeled, cam, bounds);

        res.samples.resize(neighborCount);
        res.ret = probe.ProbeAnchor(
            cam, held, center, R, static_cast<std::uint32_t>(pose.index), res.samples, scratch);

        const Vector3 offset{ cam.position.x - center.x, cam.position.y - center.y, cam.position.z - center.z };
        const float dist = std::sqrt(offset.x * offset.x + offset.y * offset.y + offset.z * offset.z);
        const Vector3 dir = dist > 0.0f ? Vector3{ offset.x / dist, offset.y / dist, offset.z / dist }
                                        : Vector3{ 0.0f, 0.0f, 1.0f };
        res.index = static_cast<std::uint32_t>(pose.index);
        res.distOverR = dist / R;
        res.azDeg = std::atan2(dir.z, dir.x) * 180.0 / 3.14159265358979323846;
        res.elDeg = std::asin(std::clamp(dir.y, -1.0f, 1.0f)) * 180.0 / 3.14159265358979323846;

        res.mapEntry.dir = dir;
        res.mapEntry.orbitRadius = dist / R;
        res.mapEntry.validRadius = res.ret.validRadius;
        res.mapEntry.lookToleranceDeg = res.ret.lookToleranceDeg;
        res.mapEntry.flags = res.ret.noiseLimited ? neural::kRadiusMapNoiseLimited : 0;

        const auto t1 = std::chrono::steady_clock::now();
        res.seconds = std::chrono::duration<double>(t1 - t0).count();
    };

    const auto runStart = std::chrono::steady_clock::now();
    const std::uint32_t threadCount = std::clamp(args.threads, 1u, 64u);
    if (threadCount <= 1 || poses.size() <= 1) {
        ProbeScratch scratch;
        std::vector<Ray> anchorRays;
        std::vector<RayHit> anchorHits(static_cast<std::size_t>(args.rays) * args.rays);
        std::vector<std::uint32_t> anchorIndices(tris.size());
        BuildArena anchorArena;
        anchorArena.Reserve(static_cast<std::uint32_t>(tris.size()));

        for (std::size_t i = 0; i < poses.size(); ++i) {
            processAnchor(poses[i], results[i], scratch, anchorRays, anchorHits, anchorIndices, anchorArena);
        }
    } else {
        std::atomic<std::size_t> nextIndex{0};
        std::vector<std::thread> workers;
        workers.reserve(threadCount);
        for (std::uint32_t t = 0; t < threadCount; ++t) {
            workers.emplace_back([&]() {
                ProbeScratch scratch;
                std::vector<Ray> anchorRays;
                std::vector<RayHit> anchorHits(static_cast<std::size_t>(args.rays) * args.rays);
                std::vector<std::uint32_t> anchorIndices(tris.size());
                BuildArena anchorArena;
                anchorArena.Reserve(static_cast<std::uint32_t>(tris.size()));

                while (true) {
                    const std::size_t idx = nextIndex.fetch_add(1);
                    if (idx >= poses.size()) break;
                    processAnchor(poses[idx], results[idx], scratch, anchorRays, anchorHits, anchorIndices, anchorArena);
                }
            });
        }
        for (auto& w : workers) {
            w.join();
        }
    }

    std::vector<neural::RadiusMapEntry> mapEntries;
    mapEntries.reserve(poses.size());

    // Deterministic ordered write: output order is strictly anchor index ascending.
    for (const auto& res : results) {
        anchorsCsv << res.index << ',' << Fmt(res.azDeg) << ',' << Fmt(res.elDeg) << ','
                   << Fmt(res.distOverR) << ',' << Fmt(res.ret.validRadius) << ','
                   << Fmt(res.ret.lookToleranceDeg) << ',' << Fmt(res.ret.noiseFloorRho)
                   << ',' << (res.ret.noiseLimited ? 1 : 0) << ',' << res.ret.flatCount << ','
                   << res.ret.outOfViewCount << '\n';

        const std::uint32_t written = neighborCount - res.ret.outOfViewCount;
        for (std::uint32_t i = 0; i < written; ++i) {
            const RetentionSample& s = res.samples[i];
            const char* kind = s.kind == camera::NeighborKind::Noise ? "noise"
                             : s.kind == camera::NeighborKind::Position ? "position" : "look";
            samplesCsv << res.index << ',' << i << ',' << kind << ',' << static_cast<int>(s.shell) << ','
                       << Fmt(s.cHeld) << ',' << Fmt(s.cOpt) << ',' << Fmt(s.cSah) << ','
                       << Fmt(s.rho) << ',' << (s.flat ? 1 : 0) << ',' << (s.pass ? 1 : 0) << '\n';
        }

        mapEntries.push_back(res.mapEntry);
        timingCsv << res.index << ',' << Fmt(res.seconds) << '\n';
    }
    const double totalSeconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - runStart).count();

    const std::uint64_t meshHash = neural::ComputeMeshHash(tris);
    std::string inputConfigStr = "mesh=" + std::to_string(meshHash) +
        ";anchors=" + std::to_string(poses.size()) +
        ";rays=" + std::to_string(args.rays) +
        ";epsFlat=" + std::to_string(args.epsFlat) +
        ";retention=" + std::to_string(args.retention) +
        ";seed=" + std::to_string(args.seed) +
        ";vdSteps=" + std::to_string(cfg.viewDepthSteps) +
        ";dirPerShell=" + std::to_string(cfg.neighborhood.directionsPerShell) +
        ";lookBearings=" + std::to_string(cfg.neighborhood.lookBearings) +
        ";noiseJitters=" + std::to_string(cfg.neighborhood.noiseJitters);
    for (float s : args.shells) {
        inputConfigStr += ";shell=" + std::to_string(s);
    }
    const std::uint64_t provenanceHash = Fnv1a64(inputConfigStr);

    const float sampledDeltaR = cfg.neighborhood.positionShells.empty()
                                    ? 0.4f
                                    : cfg.neighborhood.positionShells.back();
    const neural::ValidityRadiusMap map(center, R, meshHash, provenanceHash,
                                        std::move(mapEntries), sampledDeltaR);
    map.Save(args.out / "map.nospvrm");

    std::ofstream prov(args.out / "provenance.json");
    prov << "{\n"
         << "  \"command\": \"" << EscapeJson(args.commandLine) << "\",\n"
         << "  \"mesh\": \"" << EscapeJson(meshLabel) << "\",\n"
         << "  \"mesh_hash\": \"" << std::hex << meshHash << std::dec << "\",\n"
         << "  \"triangles\": " << tris.size() << ",\n"
         << "  \"scene_radius_R\": " << Fmt(R) << ",\n"
         << "  \"anchors\": " << poses.size() << ",\n";
    if (!args.shells.empty()) {
        prov << "  \"shells\": [";
        for (std::size_t i = 0; i < args.shells.size(); ++i) {
            if (i) prov << ", ";
            prov << Fmt(args.shells[i]);
        }
        prov << "],\n  \"anchors_per_shell\": " << args.anchors << ",\n";
    }
    prov << "  \"rays\": " << args.rays << ",\n"
         << "  \"neighbors_per_anchor\": " << neighborCount << ",\n"
         << "  \"directions_per_shell\": " << cfg.neighborhood.directionsPerShell << ",\n"
         << "  \"look_bearings\": " << cfg.neighborhood.lookBearings << ",\n"
         << "  \"noise_jitters\": " << cfg.neighborhood.noiseJitters << ",\n"
         << "  \"eps_flat\": " << Fmt(args.epsFlat) << ",\n"
         << "  \"retention_threshold\": " << Fmt(args.retention) << ",\n"
         << "  \"view_depth_steps\": " << cfg.viewDepthSteps << ",\n"
         << "  \"smoke\": " << (args.smoke ? "true" : "false") << ",\n"
         << "  \"seed\": " << args.seed << ",\n"
         << "  \"wall_seconds\": " << Fmt(totalSeconds) << "\n"
         << "}\n";

    std::printf("nosp_validity_heatmap: %zu anchors, %u neighbors each, %.2f s -> %s\n",
                poses.size(), neighborCount, totalSeconds, args.out.string().c_str());
    return kExitPass;
}
