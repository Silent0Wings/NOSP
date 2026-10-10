// nosp_operational_benchmark: replay scripted camera paths and score every frame
// against the oracle, for each re-inference gate (plan
// .ignore/implementation/plan_onion_operational_inference_layer.md, Phase 0).
//
// For every frame of every path, ScorePose computes the oracle ground truth once
// (cSah, cOpt over the axis and view-depth families). Each gate then decides
// whether to re-infer; on a re-infer it adopts the oracle winner at that frame
// (the Model 1 predictor is not wired, so the oracle stands in for inference),
// and the held plane is traced at every frame to give rho_actual.
//
// Gates:
//   every_frame  infer every frame (upper bound: rho = 1 or flat at every frame)
//   fixed        legacy runtime gate: PredictionCache::IsCameraDirty(cam, 0.05, 2.5)
//                against the last inference pose, with sceneRadius = R
//
// Outputs in --out DIR:
//   frames.csv       one row per (path, gate, frame)
//   summary.csv      one row per (path, gate)
//   provenance.json  command, mesh identity, configuration
//
// Column meanings (frames.csv):
//   decision     infer | skip
//   inferred_ms  oracle ScorePose wall time when decision = infer, else 0
//   rho_actual   retention of the held plane at this frame (nan when flat)
//   switch_cost  wall time (ms) of BuildHeldTree when the held plane changed, else 0
//   frame_ms     inferred_ms + switch_cost + held-tree trace time
//
// Exit codes: 0 PASS, 1 ERROR (bad arguments, mesh not loadable).

#include "nosp/camera/CameraPathScript.hpp"
#include "nosp/neural/PredictionCache.hpp"
#include "nosp/neural/ValidityRadiusMap.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/PlaneRetentionProbe.hpp"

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
constexpr const char* kDefaultMesh = "external/3d/bunny.obj.txt";
constexpr const char* kSoupMesh = "soup";

enum class GateKind : std::uint8_t { EveryFrame, Fixed };

const char* GateName(GateKind g) {
    return g == GateKind::EveryFrame ? "every_frame" : "fixed";
}

struct Args {
    std::filesystem::path out;
    std::string mesh = kDefaultMesh;
    std::vector<camera::PathKind> paths;
    std::vector<GateKind> gates;
    float hz = 60.0f;
    float duration = 10.0f;
    std::uint32_t rays = 64;
    std::uint64_t seed = 1337;
    float epsFlat = 0.005f;
    float retention = 0.97f;
    std::uint32_t threads = 1;
    bool smoke = false;
    std::string commandLine;
};

void PrintUsage() {
    std::fprintf(stderr,
        "usage: nosp_operational_benchmark --out DIR [--mesh PATH|bunny|soup]\n"
        "           [--paths slow_orbit,fly_through,subpixel_jitter,fast_flick]\n"
        "           [--gates every_frame,fixed] [--hz HZ] [--duration SEC] [--rays M]\n"
        "           [--seed S] [--eps-flat E] [--retention R] [--threads T] [--smoke] [--help]\n");
}

std::vector<std::string> SplitList(const std::string& value) {
    std::vector<std::string> parts;
    std::size_t start = 0;
    while (start <= value.size()) {
        auto comma = value.find(',', start);
        if (comma == std::string::npos) comma = value.size();
        if (comma > start) parts.push_back(value.substr(start, comma - start));
        start = comma + 1;
    }
    return parts;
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
        } else if (flag == "--paths") {
            if (!next(value)) return false;
            for (const std::string& name : SplitList(value)) {
                camera::PathKind kind{};
                if (!camera::ParsePathKind(name, kind)) {
                    std::fprintf(stderr, "unknown path: %s\n", name.c_str());
                    return false;
                }
                a.paths.push_back(kind);
            }
        } else if (flag == "--gates") {
            if (!next(value)) return false;
            for (const std::string& name : SplitList(value)) {
                if (name == "every_frame") {
                    a.gates.push_back(GateKind::EveryFrame);
                } else if (name == "fixed") {
                    a.gates.push_back(GateKind::Fixed);
                } else {
                    std::fprintf(stderr, "unknown gate: %s\n", name.c_str());
                    return false;
                }
            }
        } else if (flag == "--hz") {
            if (!next(value)) return false;
            a.hz = std::strtof(value.c_str(), nullptr);
        } else if (flag == "--duration") {
            if (!next(value)) return false;
            a.duration = std::strtof(value.c_str(), nullptr);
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
    if (a.paths.empty()) {
        a.paths = { camera::PathKind::SlowOrbit, camera::PathKind::FlyThrough,
                    camera::PathKind::SubpixelJitter, camera::PathKind::FastFlick };
    }
    if (a.gates.empty()) {
        a.gates = { GateKind::EveryFrame, GateKind::Fixed };
    }
    return !a.out.empty() && a.rays >= 16 && a.hz > 0.0f && a.duration > 0.0f;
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

double MsSince(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
}

bool SamePlane(const SplitPlane& a, const SplitPlane& b) {
    return std::memcmp(&a.normal, &b.normal, sizeof(Vector3)) == 0 &&
           std::memcmp(&a.d, &b.d, sizeof(float)) == 0;
}

struct FrameRow {
    std::uint32_t frame = 0;
    float t = 0.0f;
    bool infer = false;
    double inferredMs = 0.0;
    float rho = 0.0f;
    bool flat = false;
    bool pass = false;
    bool switched = false;
    double switchMs = 0.0;
    double frameMs = 0.0;
    double cHeld = 0.0;
    double cOpt = 0.0;
    double cSah = 0.0;
};

/// Per-gate replay state: the held plane, its tree, and the gate's memory.
struct GateState {
    GateKind kind = GateKind::EveryFrame;
    neural::PredictionCache cache;
    SplitPlane plane{};
    FlatBVH held;
    bool hasPlane = false;
    std::vector<FrameRow> rows;
};

struct PathResult {
    camera::PathKind path{};
    std::vector<GateState> gates;
    double seconds = 0.0;
};

void ReplayPath(const PlaneRetentionProbe& probe, const BoundingBox& bounds, float R,
                const Args& args, camera::PathKind kind, PathResult& out) {
    const auto start = std::chrono::steady_clock::now();
    camera::PathScriptConfig pcfg{};
    pcfg.kind = kind;
    pcfg.hz = args.hz;
    pcfg.durationSec = args.duration;
    pcfg.seed = args.seed;
    const std::uint32_t frames = camera::PathFrameCount(pcfg);

    neural::QuantizationConfig qcfg{};
    qcfg.sceneRadius = R;
    out.path = kind;
    out.gates.clear();
    for (const GateKind g : args.gates) {
        GateState state;
        state.kind = g;
        state.cache.SetConfig(qcfg);
        state.rows.reserve(frames);
        out.gates.push_back(std::move(state));
    }

    const ProbeConfig& cfg = probe.Config();
    PoseScoreScratch scratch;
    for (std::uint32_t i = 0; i < frames; ++i) {
        const camera::PathFrame pf = camera::GeneratePathFrame(bounds, pcfg, i);
        const Camera3D& cam = pf.camera;

        // Oracle ground truth for this frame: shared by every gate.
        const auto tScore = std::chrono::steady_clock::now();
        const PoseScore score = probe.ScorePose(cam, scratch);
        const double scoreMs = MsSince(tScore);

        for (GateState& g : out.gates) {
            FrameRow row{};
            row.frame = i;
            row.t = pf.t;
            row.infer = g.kind == GateKind::EveryFrame || !g.hasPlane ||
                        g.cache.IsCameraDirty(cam, 0.05f, 2.5f);
            if (row.infer) {
                row.inferredMs = scoreMs;
                g.cache.UpdateLastCamera(cam);
                const SplitPlane next = WinningPlaneFromScore(score, cam, bounds);
                if (!g.hasPlane || !SamePlane(next, g.plane)) {
                    const auto tSwitch = std::chrono::steady_clock::now();
                    (void)probe.BuildHeldTree(next, g.held, scratch);
                    row.switchMs = MsSince(tSwitch);
                    row.switched = true;
                    g.plane = next;
                    g.hasPlane = true;
                }
            }
            const auto tTrace = std::chrono::steady_clock::now();
            row.cHeld = probe.TraceHeld(g.held, scratch.rays, scratch.hits);
            const double traceMs = MsSince(tTrace);

            const RetentionVerdict v = ComputeRetentionVerdict(row.cHeld, score.cOptRaw, score.cSah,
                                                               cfg.epsilonFlat, cfg.retentionThreshold);
            row.rho = v.rho;
            row.flat = v.flat;
            row.pass = v.pass;
            row.cOpt = v.cOpt;
            row.cSah = score.cSah;
            row.frameMs = row.inferredMs + row.switchMs + traceMs;
            g.rows.push_back(row);
        }
    }
    out.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
}

/// Nearest-rank percentile of the non-NaN values (NaN when none).
float Percentile(std::vector<float> values, double q) {
    values.erase(std::remove_if(values.begin(), values.end(), [](float v) { return std::isnan(v); }),
                 values.end());
    if (values.empty()) return std::numeric_limits<float>::quiet_NaN();
    std::sort(values.begin(), values.end());
    const auto idx = static_cast<std::size_t>(std::floor(q * static_cast<double>(values.size() - 1)));
    return values[idx];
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

    std::vector<spatial::Triangle> tris;
    const std::string resolvedMesh = ResolveMeshPath(args.mesh);
    std::string meshLabel = resolvedMesh;
    if (resolvedMesh == kSoupMesh || (args.smoke && (args.mesh == kDefaultMesh || args.mesh == "bunny"))) {
        if (resolvedMesh != kSoupMesh) {
            std::fprintf(stderr, "nosp_operational_benchmark: --smoke uses the built-in soup instead of %s\n",
                         args.mesh.c_str());
        }
        tris = MakeSoup(300, 7u);
        meshLabel = kSoupMesh;
    } else {
        const render::MeshLoadResult loaded = render::LoadObjMesh(resolvedMesh);
        if (!loaded.ok || loaded.mesh.Empty()) {
            std::fprintf(stderr, "nosp_operational_benchmark: cannot load mesh %s\n", resolvedMesh.c_str());
            return kExitError;
        }
        tris = loaded.mesh.triangles;
        meshLabel = loaded.path;
    }
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const float R = 0.5f * std::sqrt((bounds.max.x - bounds.min.x) * (bounds.max.x - bounds.min.x) +
                                     (bounds.max.y - bounds.min.y) * (bounds.max.y - bounds.min.y) +
                                     (bounds.max.z - bounds.min.z) * (bounds.max.z - bounds.min.z));
    if (!(R > 0.0f)) {
        std::fprintf(stderr, "nosp_operational_benchmark: degenerate mesh bounds\n");
        return kExitError;
    }

    ProbeConfig cfg{};
    cfg.rayGridResolution = args.rays;
    cfg.epsilonFlat = args.epsFlat;
    cfg.retentionThreshold = args.retention;
    if (args.smoke) {
        cfg.viewDepthSteps = 0;
    }

    std::error_code ec;
    std::filesystem::create_directories(args.out, ec);
    std::ofstream framesCsv(args.out / "frames.csv");
    std::ofstream summaryCsv(args.out / "summary.csv");
    if (!framesCsv || !summaryCsv) {
        std::fprintf(stderr, "nosp_operational_benchmark: cannot write to %s\n", args.out.string().c_str());
        return kExitError;
    }

    const PlaneRetentionProbe probe(tris, cfg);
    std::vector<PathResult> results(args.paths.size());

    const auto runStart = std::chrono::steady_clock::now();
    const std::uint32_t threadCount =
        std::clamp<std::uint32_t>(args.threads, 1u, static_cast<std::uint32_t>(args.paths.size()));
    if (threadCount <= 1) {
        for (std::size_t p = 0; p < args.paths.size(); ++p) {
            ReplayPath(probe, bounds, R, args, args.paths[p], results[p]);
        }
    } else {
        std::atomic<std::size_t> nextIndex{0};
        std::vector<std::thread> workers;
        workers.reserve(threadCount);
        for (std::uint32_t t = 0; t < threadCount; ++t) {
            workers.emplace_back([&]() {
                while (true) {
                    const std::size_t p = nextIndex.fetch_add(1);
                    if (p >= args.paths.size()) break;
                    ReplayPath(probe, bounds, R, args, args.paths[p], results[p]);
                }
            });
        }
        for (auto& w : workers) {
            w.join();
        }
    }
    const double totalSeconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - runStart).count();

    framesCsv << "path,gate,frame,t,decision,inferred_ms,rho_actual,flat,pass,switch_cost,frame_ms,"
                 "c_held,c_opt,c_sah\n";
    summaryCsv << "path,gate,frames,infers,switches,skip_rate,violation_rate,rho_p05,rho_median,"
                  "mean_frame_ms,max_frame_ms,path_seconds\n";
    for (const PathResult& pr : results) {
        const std::string pathName(camera::PathKindName(pr.path));
        for (const GateState& g : pr.gates) {
            std::uint32_t infers = 0, switches = 0, violations = 0;
            double sumFrameMs = 0.0, maxFrameMs = 0.0;
            std::vector<float> rhos;
            rhos.reserve(g.rows.size());
            for (const FrameRow& r : g.rows) {
                framesCsv << pathName << ',' << GateName(g.kind) << ',' << r.frame << ',' << Fmt(r.t) << ','
                          << (r.infer ? "infer" : "skip") << ',' << Fmt(r.inferredMs) << ','
                          << Fmt(r.rho) << ',' << (r.flat ? 1 : 0) << ',' << (r.pass ? 1 : 0) << ','
                          << Fmt(r.switchMs) << ',' << Fmt(r.frameMs) << ',' << Fmt(r.cHeld) << ','
                          << Fmt(r.cOpt) << ',' << Fmt(r.cSah) << '\n';
                infers += r.infer ? 1u : 0u;
                switches += r.switched ? 1u : 0u;
                violations += r.pass ? 0u : 1u;
                sumFrameMs += r.frameMs;
                maxFrameMs = std::max(maxFrameMs, r.frameMs);
                rhos.push_back(r.rho);
            }
            const double n = g.rows.empty() ? 1.0 : static_cast<double>(g.rows.size());
            summaryCsv << pathName << ',' << GateName(g.kind) << ',' << g.rows.size() << ',' << infers << ','
                       << switches << ',' << Fmt(1.0 - infers / n) << ',' << Fmt(violations / n) << ','
                       << Fmt(Percentile(rhos, 0.05)) << ',' << Fmt(Percentile(rhos, 0.5)) << ','
                       << Fmt(sumFrameMs / n) << ',' << Fmt(maxFrameMs) << ',' << Fmt(pr.seconds) << '\n';
            std::printf("  %-16s %-12s frames=%zu infers=%u violation_rate=%.4f\n", pathName.c_str(),
                        GateName(g.kind), g.rows.size(), infers, violations / n);
        }
    }

    std::ofstream prov(args.out / "provenance.json");
    prov << "{\n"
         << "  \"command\": \"" << EscapeJson(args.commandLine) << "\",\n"
         << "  \"mesh\": \"" << EscapeJson(meshLabel) << "\",\n"
         << "  \"mesh_hash\": \"" << std::hex << neural::ComputeMeshHash(tris) << std::dec << "\",\n"
         << "  \"triangles\": " << tris.size() << ",\n"
         << "  \"scene_radius_R\": " << Fmt(R) << ",\n"
         << "  \"hz\": " << Fmt(args.hz) << ",\n"
         << "  \"duration_sec\": " << Fmt(args.duration) << ",\n"
         << "  \"rays\": " << args.rays << ",\n"
         << "  \"view_depth_steps\": " << cfg.viewDepthSteps << ",\n"
         << "  \"eps_flat\": " << Fmt(args.epsFlat) << ",\n"
         << "  \"retention_threshold\": " << Fmt(args.retention) << ",\n"
         << "  \"fixed_gate\": {\"pos_delta_R\": 0.05, \"angle_delta_deg\": 2.5},\n"
         << "  \"inference\": \"oracle stand-in (Model 1 predictor not wired)\",\n"
         << "  \"smoke\": " << (args.smoke ? "true" : "false") << ",\n"
         << "  \"seed\": " << args.seed << ",\n"
         << "  \"threads\": " << threadCount << ",\n"
         << "  \"wall_seconds\": " << Fmt(totalSeconds) << "\n"
         << "}\n";

    std::printf("nosp_operational_benchmark: %zu paths, %.2f s -> %s\n", args.paths.size(), totalSeconds,
                args.out.string().c_str());
    return kExitPass;
}
