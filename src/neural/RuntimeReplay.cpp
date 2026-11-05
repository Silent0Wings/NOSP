#include "nosp/neural/RuntimeReplay.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/neural/OnnxMetadata.hpp"
#include "nosp/neural/PredictionCache.hpp"
#include "nosp/neural/SplitStabilizer.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <sstream>

namespace nosp::neural {
namespace {

constexpr double kPi = 3.14159265358979323846;

/// splitmix64: a stateless, per-frame deterministic stream.
std::uint64_t Mix(std::uint64_t x) noexcept {
    x += 0x9E3779B97F4A7C15ull;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
    return x ^ (x >> 31);
}

double Uniform01(std::uint64_t seed, std::uint64_t k) noexcept {
    return (double(Mix(seed ^ (k * 0x2545F4914F6CDD1Dull)) >> 11) + 0.5) / 9007199254740992.0;
}

/// Standard normal via Box-Muller on two per-(frame, stream) uniforms.
double Normal(std::uint64_t seed, std::uint32_t frame, std::uint32_t stream) noexcept {
    const double u1 = Uniform01(seed, 4ull * frame + 2ull * stream);
    const double u2 = Uniform01(seed, 4ull * frame + 2ull * stream + 1ull);
    return std::sqrt(-2.0 * std::log(u1)) * std::cos(2.0 * kPi * u2);
}

double Percentile(std::vector<double> v, double q) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const double pos = q * double(v.size() - 1);
    const std::size_t lo = std::size_t(pos);
    const std::size_t hi = std::min(v.size() - 1, lo + 1);
    return v[lo] + (pos - double(lo)) * (v[hi] - v[lo]);
}

} // namespace

Model1Setup ConfigureModel1(const std::string& path, DynamicPartitionController::Config& cc) {
    Model1Setup out;
    if (!std::filesystem::is_regular_file(path)) {
        out.exitCode = 2;
        out.error = "model '" + path + "' not found (no fallback predictor)";
        return out;
    }
    if (!LooksLikeOnnxModelFile(path)) {
        out.exitCode = 2;
        out.error = "model '" + path + "' is not an ONNX model (not loadable)";
        return out;
    }
    if (ReadOnnxMetadataStampFromFile(path, "nosp.dataset_sha256").empty()) {
        out.exitCode = 4;
        out.error = "model '" + path + "' is UNBOUND (no nosp.dataset_sha256 stamp); refusing to run it";
        return out;
    }
    if (ReadOnnxMetadataStampFromFile(path, "nosp.pose_features") == "p_hat_quat7") {
        const std::string center = ReadOnnxMetadataStampFromFile(path, "nosp.pose_norm_center");
        const std::string radius = ReadOnnxMetadataStampFromFile(path, "nosp.pose_norm_radius");
        double c[3] = { 0.0, 0.0, 0.0 };
        char* end = nullptr;
        const char* p = center.c_str();
        bool ok = !center.empty() && !radius.empty();
        for (int k = 0; k < 3 && ok; ++k) {
            c[k] = std::strtod(p, &end);
            ok = end != p && (k == 2 ? *end == '\0' : *end == ',');
            p = end + (k < 2 ? 1 : 0);
        }
        const double r = ok ? std::strtod(radius.c_str(), &end) : 0.0;
        if (!ok || !(r > 0.0)) {
            out.exitCode = 2;
            out.error = "model '" + path + "' is a 7D-pose model without a valid nosp.pose_norm_center / "
                        "nosp.pose_norm_radius stamp";
            return out;
        }
        cc.featureMode = DynamicPartitionController::FeatureMode::Pose7;
        cc.pose7Center = { c[0], c[1], c[2] };
        cc.pose7Radius = r;
        char buf[160];
        std::snprintf(buf, sizeof(buf), "pose7 (center %.9g %.9g %.9g, radius %.9g)", c[0], c[1], c[2], r);
        out.encoder = buf;
    } else {
        out.encoder = "default (PoseTensorEncoder)";
    }
    cc.onnx.modelPath = path;
    cc.onnxModelType = DynamicPartitionController::OnnxModelType::Model1;
    return out;
}

std::string_view ReplayPathName(ReplayPath p) noexcept {
    switch (p) {
        case ReplayPath::Static: return "static";
        case ReplayPath::SlowOrbit: return "slow_orbit";
        case ReplayPath::FastOrbit: return "fast_orbit";
        case ReplayPath::Jitter: return "jitter";
        case ReplayPath::Revisit: return "revisit";
        case ReplayPath::Teleport: return "teleport";
    }
    return "unknown";
}

bool ParseReplayPath(std::string_view name, ReplayPath& out) noexcept {
    for (ReplayPath p : kAllReplayPaths) {
        if (ReplayPathName(p) == name) {
            out = p;
            return true;
        }
    }
    return false;
}

Camera3D ReplayCamera(const BoundingBox& bounds, const ReplayConfig& cfg, std::uint32_t frame, float* azimuthDeg,
                      float* elevationDeg) noexcept {
    double az = 30.0, el = cfg.elevationDeg;
    const std::uint32_t n = std::max<std::uint32_t>(1, cfg.frames);
    switch (cfg.path) {
        case ReplayPath::Static: break;
        case ReplayPath::SlowOrbit: az += 0.2 * frame; break;
        case ReplayPath::FastOrbit: az += 3.0 * frame; break;
        case ReplayPath::Jitter:
            az += 0.1 * Normal(cfg.seed, frame, 0);
            el += 0.1 * Normal(cfg.seed, frame, 1);
            break;
        case ReplayPath::Revisit: {
            const std::uint32_t half = std::max<std::uint32_t>(1, n / 2);
            const std::uint32_t k = frame < half ? frame : (2 * half - std::min(frame, 2 * half));
            az = 30.0 + 120.0 * double(k) / double(half);
            break;
        }
        case ReplayPath::Teleport: {
            static constexpr double kAz[6] = { 30.0, 140.0, 250.0, 75.0, 200.0, 320.0 };
            static constexpr double kEl[6] = { 20.0, -10.0, 35.0, 5.0, 50.0, -25.0 };
            const std::uint32_t j = (frame / 20) % 6;
            az = kAz[j];
            el = kEl[j];
            break;
        }
    }
    if (azimuthDeg) *azimuthDeg = float(az);
    if (elevationDeg) *elevationDeg = float(el);
    const Vector3 c{ (bounds.min.x + bounds.max.x) * 0.5f, (bounds.min.y + bounds.max.y) * 0.5f,
                     (bounds.min.z + bounds.max.z) * 0.5f };
    const float r = camera::OrbitRig::AutoRadius(bounds, 45.0f, 1.15f);
    const double a = az * kPi / 180.0, e = el * kPi / 180.0;
    Camera3D cam{};
    cam.position = { c.x + float(r * std::cos(e) * std::cos(a)), c.y + float(r * std::sin(e)),
                     c.z + float(r * std::cos(e) * std::sin(a)) };
    cam.target = c;
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

std::vector<ReplayRow> RunReplay(std::span<const nosp::spatial::Triangle> tris, const ReplayConfig& cfg,
                                 DynamicPartitionController& controller) {
    std::vector<ReplayRow> rows;
    rows.reserve(cfg.frames);
    const BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);

    PredictionCache cache;
    SplitStabilizer stabilizer;
    controller.SetPredictionCache(cfg.useCache ? &cache : nullptr);
    controller.SetStabilizer(cfg.useStabilizer ? &stabilizer : nullptr);
    controller.InvalidateRefit();
    // gate-p99-cold-start (owner decision 2026-10-17): warm the predictor before frame
    // 0, as an engine does at load, so the inference timing column measures steady
    // state; without it frame 0 carried the ORT first-run setup (5.0 ms vs <= 0.18 ms).
    (void)controller.WarmUpPredictor();

    nosp::spatial::BuildArena arena;
    const nosp::spatial::FlatBVH sah =
        nosp::spatial::SplitConstrainedBuilder::BuildDefaultSAH(tris, nosp::spatial::BuildConfig{}, arena);
    camera::ViewpointProfilerConfig prof;
    prof.gridResolution = cfg.rayGrid;
    std::vector<Ray> rays;
    std::vector<nosp::spatial::RayHit> hits;

    for (std::uint32_t i = 0; i < cfg.frames; ++i) {
        ReplayRow row;
        row.frame = i;
        const Camera3D cam = ReplayCamera(bounds, cfg, i, &row.azimuthDeg, &row.elevationDeg);
        controller.AdvanceFrame();
        controller.SetFrameTimeSec(cfg.hz > 0.0f ? double(i) / cfg.hz : 0.0);
        row.gate = controller.ShouldRefit(cam);
        if (row.gate) {
            (void)controller.Refit(tris, cam);
            const FrameTelemetry& t = controller.LastFrameTelemetry();
            row.cacheHit = t.cacheHit;
            row.inferenceRan = t.inferenceRan;
            row.stabilizerAccepted = t.stabilizerAccepted;
            row.rebuildRan = t.rebuildRan;
            row.axis = t.rebuildRan ? t.axis : -1;
            row.offset = t.rebuildRan ? t.offset : 0.0f;
            row.inferenceMs = t.inferenceMs;
            row.rebuildMs = t.rebuildMs;
        }
        // Benefit on the SAME rays: the live tree and the SAH tree.
        rays.clear();
        camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGrid, 1.0f, rays, 0);
        hits.assign(rays.size(), nosp::spatial::RayHit{});
        const camera::ViewpointMetrics treeMetrics =
            camera::ViewpointMetricProfiler::ProfileViewpoint(controller.CurrentTree(), tris, rays, hits, prof);
        row.costTree = float(treeMetrics.primaryCost);
        row.boxTestsTree = treeMetrics.boxTests;
        row.triTestsTree = treeMetrics.triTests;
        hits.assign(rays.size(), nosp::spatial::RayHit{});
        const camera::ViewpointMetrics sahMetrics =
            camera::ViewpointMetricProfiler::ProfileViewpoint(sah, tris, rays, hits, prof);
        row.costSah = float(sahMetrics.primaryCost);
        row.boxTestsSah = sahMetrics.boxTests;
        row.triTestsSah = sahMetrics.triTests;
        rows.push_back(row);
    }
    controller.SetPredictionCache(nullptr);
    controller.SetStabilizer(nullptr);
    return rows;
}

ReplaySummary Summarize(const ReplayConfig& cfg, std::span<const ReplayRow> rows) {
    ReplaySummary s;
    s.path = std::string(ReplayPathName(cfg.path));
    s.frames = std::uint32_t(rows.size());
    std::vector<double> inf, reb;
    double ratio = 0.0;
    for (const ReplayRow& r : rows) {
        s.gateOpen += r.gate;
        s.inferences += r.inferenceRan;
        s.cacheHits += r.cacheHit;
        s.rebuilds += r.rebuildRan;
        s.suppressed += (r.gate && !r.stabilizerAccepted);
        if (r.inferenceRan) inf.push_back(r.inferenceMs);
        if (r.rebuildRan) reb.push_back(r.rebuildMs);
        ratio += r.costSah > 0.0f ? double(r.costTree) / r.costSah : 1.0;
    }
    if (!rows.empty()) {
        s.inferencesPerFrame = double(s.inferences) / double(rows.size());
        s.meanCostRatio = ratio / double(rows.size());
        const double seconds = cfg.hz > 0.0f ? double(rows.size()) / cfg.hz : 0.0;
        s.rebuildsPerSec = seconds > 0.0 ? double(s.rebuilds) / seconds : 0.0;
    }
    const std::uint32_t lookups = s.cacheHits + s.inferences;
    s.cacheHitRate = lookups ? double(s.cacheHits) / lookups : 0.0;
    s.p50InferenceMs = Percentile(inf, 0.5);
    s.p99InferenceMs = Percentile(inf, 0.99);
    s.p50RebuildMs = Percentile(reb, 0.5);
    s.p99RebuildMs = Percentile(reb, 0.99);
    return s;
}

std::string ReplayCsv(std::span<const ReplayRow> rows) {
    std::ostringstream os;
    os << "frame,azimuth_deg,elevation_deg,refit_gate,cache_hit,inference_ran,stabilizer_accepted,rebuild_ran,"
          "axis,offset,cost_tree,cost_sah\n";
    char buf[256];
    for (const ReplayRow& r : rows) {
        std::snprintf(buf, sizeof(buf), "%u,%.6f,%.6f,%d,%d,%d,%d,%d,%d,%.9g,%.9g,%.9g\n", r.frame,
                      double(r.azimuthDeg), double(r.elevationDeg), r.gate, r.cacheHit, r.inferenceRan,
                      r.stabilizerAccepted, r.rebuildRan, r.axis, double(r.offset), double(r.costTree),
                      double(r.costSah));
        os << buf;
    }
    return os.str();
}

std::string ReplayTimingCsv(std::span<const ReplayRow> rows) {
    std::ostringstream os;
    os << "frame,inference_ms,rebuild_ms\n";
    char buf[96];
    for (const ReplayRow& r : rows) {
        std::snprintf(buf, sizeof(buf), "%u,%.6f,%.6f\n", r.frame, double(r.inferenceMs), double(r.rebuildMs));
        os << buf;
    }
    return os.str();
}

std::string ReplayCountsCsv(std::span<const ReplayRow> rows) {
    std::ostringstream os;
    os << "frame,box_tests_tree,tri_tests_tree,box_tests_sah,tri_tests_sah\n";
    for (const ReplayRow& r : rows) {
        os << r.frame << ',' << r.boxTestsTree << ',' << r.triTestsTree << ',' << r.boxTestsSah << ','
           << r.triTestsSah << '\n';
    }
    return os.str();
}

std::string ReplaySummaryMarkdown(std::span<const ReplaySummary> rows, const std::string& model) {
    std::ostringstream os;
    os << "# Runtime replay\n\nmodel: `" << model << "`  \n"
       << "gating order: refit gate -> cache -> inference -> stabilizer -> rebuild. Costs: the live tree and SAH "
          "on the same rays each frame. Timing columns are wall clock (not compared across runs).\n\n"
       << "| path | frames | gate open | inferences | inferences/frame | cache hits | hit rate | rebuilds | "
          "rebuilds/s | suppressed | mean C/C_SAH | inference ms p50 / p99 | rebuild ms p50 / p99 |\n"
       << "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n";
    char buf[512];
    for (const ReplaySummary& s : rows) {
        std::snprintf(buf, sizeof(buf),
                      "| %s | %u | %u | %u | %.4f | %u | %.3f | %u | %.2f | %u | %.5f | %.3f / %.3f | %.3f / %.3f |\n",
                      s.path.c_str(), s.frames, s.gateOpen, s.inferences, s.inferencesPerFrame, s.cacheHits,
                      s.cacheHitRate, s.rebuilds, s.rebuildsPerSec, s.suppressed, s.meanCostRatio, s.p50InferenceMs,
                      s.p99InferenceMs, s.p50RebuildMs, s.p99RebuildMs);
        os << buf;
    }
    return os.str();
}

} // namespace nosp::neural
