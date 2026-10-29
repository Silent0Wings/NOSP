#include "nosp/neural/RefitGateReplay.hpp"

#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <exception>
#include <limits>
#include <sstream>
#include <utility>

namespace nosp::neural {
namespace {

RefitGateReplaySetup Refuse(RefitGateReplaySetup s, int code, std::string msg) {
    s.exitCode = code;
    s.error = std::move(msg);
    return s;
}

bool SamePlane(const nosp::spatial::SplitPlane& a, const nosp::spatial::SplitPlane& b) {
    return std::memcmp(&a.normal, &b.normal, sizeof(Vector3)) == 0 && std::memcmp(&a.d, &b.d, sizeof(float)) == 0;
}

double MsSince(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
}

/// "%.9g" with a stable spelling for nan / inf.
std::string Num(double v) {
    if (std::isnan(v)) return "nan";
    if (std::isinf(v)) return v > 0 ? "inf" : "-inf";
    char b[40];
    std::snprintf(b, sizeof b, "%.9g", v);
    return b;
}

} // namespace

RefitGateReplaySetup PrepareRefitGateReplay(std::span<const nosp::spatial::Triangle> tris,
                                            const RefitGateReplayOptions& options, std::uint32_t rayGrid) {
    RefitGateReplaySetup s;
    s.options = options;
    if (tris.empty()) return Refuse(std::move(s), 3, "the replay mesh has no triangles");
    if (rayGrid == 0) return Refuse(std::move(s), 3, "ray grid must be positive");
    const bool wantsMap = options.gate == RefitGateKind::RadiusMap;
    if (wantsMap && options.mapPath.empty()) {
        return Refuse(std::move(s), 3, "--refit-gate radius-map needs --map FILE.nospvrm");
    }
    if (!wantsMap && !options.mapPath.empty()) {
        return Refuse(std::move(s), 3, "--map only applies to --refit-gate radius-map");
    }
    if (options.gate != RefitGateKind::Fixed &&
        (options.fixedEveryFrames != 0 || options.fixedPositionR != 0.05f || options.fixedAngleDeg != 2.5f) &&
        !wantsMap) {
        return Refuse(std::move(s), 3, "--fixed-* options only apply to --refit-gate fixed (or the radius-map fallback)");
    }
    if (wantsMap && options.fixedEveryFrames != 0) {
        // The radius-map fallback uses the fixed THRESHOLDS only; a stride would be
        // silently ignored, so it is refused instead.
        return Refuse(std::move(s), 3, "--fixed-every only applies to --refit-gate fixed");
    }
    if (!(options.fixedPositionR > 0.0f) || !(options.fixedAngleDeg > 0.0f)) {
        return Refuse(std::move(s), 3, "fixed thresholds must be positive");
    }

    s.bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const float dx = s.bounds.max.x - s.bounds.min.x, dy = s.bounds.max.y - s.bounds.min.y,
                dz = s.bounds.max.z - s.bounds.min.z;
    s.sceneRadius = 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);

    if (wantsMap) {
        if (!std::filesystem::is_regular_file(options.mapPath)) {
            return Refuse(std::move(s), 2, "radius map \"" + options.mapPath.string() + "\" not found (no fallback gate)");
        }
        try {
            s.map = std::make_shared<const ValidityRadiusMap>(
                ValidityRadiusMap::Load(options.mapPath, ComputeMeshHash(tris)));
        } catch (const std::exception& e) {
            const std::string what = e.what();
            const bool stale = what.find("mesh mismatch") != std::string::npos;
            return Refuse(std::move(s), stale ? 4 : 2,
                          std::string(stale ? "radius map is STALE for this mesh: " : "radius map not loadable: ") + what);
        }
        if (s.map->Entries().empty()) return Refuse(std::move(s), 2, "radius map holds no entries");
    }

    nosp::spatial::ProbeConfig pc;
    pc.rayGridResolution = rayGrid;
    s.retentionThreshold = pc.retentionThreshold;
    s.epsilonFlat = pc.epsilonFlat;
    try {
        s.probe = std::make_shared<const nosp::spatial::PlaneRetentionProbe>(tris, pc);
    } catch (const std::exception& e) {
        return Refuse(std::move(s), 3, std::string("cannot build the oracle probe: ") + e.what());
    }

    char buf[256];
    if (wantsMap) {
        std::snprintf(buf, sizeof buf, "gate radius-map: %zu anchors, orbit band [%.3f, %.3f] R, fallback %.3f R / %.2f deg",
                      s.map->Entries().size(), double(s.map->MinOrbitRadius()), double(s.map->MaxOrbitRadius()),
                      double(options.fixedPositionR), double(options.fixedAngleDeg));
    } else if (options.gate == RefitGateKind::Fixed && options.fixedEveryFrames > 0) {
        std::snprintf(buf, sizeof buf, "gate fixed: re-infer every %u frames", unsigned(options.fixedEveryFrames));
    } else if (options.gate == RefitGateKind::Fixed) {
        std::snprintf(buf, sizeof buf, "gate fixed: re-infer past %.3f R or %.2f deg", double(options.fixedPositionR),
                      double(options.fixedAngleDeg));
    } else {
        std::snprintf(buf, sizeof buf, "gate every-frame: re-infer on every frame");
    }
    s.summary = buf;
    return s;
}

RefitGateReplayRun RunRefitGateReplay(std::span<const nosp::spatial::Triangle> tris, const ReplayConfig& cfg,
                                      const RefitGateReplaySetup& setup) {
    using namespace nosp::spatial;
    RefitGateReplayRun run;
    run.rows.reserve(cfg.frames);
    run.extra.reserve(cfg.frames);
    (void)tris; // the probe holds the span it was built over

    RefitGateConfig gc;
    gc.kind = setup.options.gate;
    gc.sceneRadius = setup.sceneRadius;
    gc.fixedPositionR = setup.options.fixedPositionR;
    gc.fixedAngleDeg = setup.options.fixedAngleDeg;
    gc.fixedEveryFrames = setup.options.fixedEveryFrames;
    gc.map = setup.map.get();
    RefitGate gate(gc);

    const PlaneRetentionProbe& probe = *setup.probe;
    PoseScoreScratch scratch;
    FlatBVH held;
    nosp::spatial::SplitPlane heldPlane{};
    bool hasPlane = false;
    double minRho = std::numeric_limits<double>::quiet_NaN();

    for (std::uint32_t i = 0; i < cfg.frames; ++i) {
        ReplayRow row;
        row.frame = i;
        RefitGateReplayRow ex;
        const Camera3D cam = ReplayCamera(setup.bounds, cfg, i, &row.azimuthDeg, &row.elevationDeg);

        // Ground truth for this frame, whatever the gate does.
        const auto t0 = std::chrono::steady_clock::now();
        const PoseScore score = probe.ScorePose(cam, scratch);
        const double scoreMs = MsSince(t0);

        ex.inferred = gate.ShouldInfer(cam, i);
        row.gate = ex.inferred;
        row.stabilizerAccepted = true;
        if (ex.inferred) {
            gate.OnInferred(cam, i);
            row.inferenceRan = true;
            row.inferenceMs = float(scoreMs);
            ++run.inferences;
            const nosp::spatial::SplitPlane next = WinningPlaneFromScore(score, cam, setup.bounds);
            if (!hasPlane || !SamePlane(next, heldPlane)) {
                const auto b0 = std::chrono::steady_clock::now();
                (void)probe.BuildHeldTree(next, held, scratch);
                row.rebuildMs = float(MsSince(b0));
                row.rebuildRan = true;
                ex.switched = true;
                heldPlane = next;
                hasPlane = true;
                ++run.switches;
            }
        }
        const double cHeld = probe.TraceHeld(held, scratch.rays, scratch.hits);
        const RetentionVerdict v =
            ComputeRetentionVerdict(cHeld, score.cOptRaw, score.cSah, setup.epsilonFlat, setup.retentionThreshold);
        ex.cHeld = cHeld;
        ex.cOpt = v.cOpt;
        ex.cSah = score.cSah;
        ex.rho = v.rho;
        ex.flat = v.flat;
        ex.pass = v.pass;
        ex.heldRejected = !std::isfinite(cHeld);
        if (ex.heldRejected) ++run.rejected;
        run.passFrames += v.pass ? 1u : 0u;
        run.flatFrames += v.flat ? 1u : 0u;
        if (!v.flat) {
            const double r = double(v.rho);
            if (std::isnan(minRho) || r < minRho) minRho = r;
        }
        row.costTree = float(ex.heldRejected ? score.cSah : cHeld);
        row.costSah = float(score.cSah);
        run.rows.push_back(row);
        run.extra.push_back(ex);
    }
    run.minRho = minRho;
    run.passRate = cfg.frames ? double(run.passFrames) / double(cfg.frames) : 0.0;
    run.gateInferences = gate.Inferences();
    run.gateSkips = gate.Skips();
    run.gateFallbacks = gate.Fallbacks();
    return run;
}

std::string RefitGateReplayCsv(const RefitGateReplayRun& run) {
    std::ostringstream os;
    os << "frame,inferred,switched,flat,pass,held_rejected,rho,c_held,c_opt,c_sah\n";
    for (std::size_t i = 0; i < run.extra.size(); ++i) {
        const RefitGateReplayRow& e = run.extra[i];
        os << run.rows[i].frame << ',' << int(e.inferred) << ',' << int(e.switched) << ',' << int(e.flat) << ','
           << int(e.pass) << ',' << int(e.heldRejected) << ',' << Num(double(e.rho)) << ',' << Num(e.cHeld) << ','
           << Num(e.cOpt) << ',' << Num(e.cSah) << '\n';
    }
    return os.str();
}

std::string RefitGateReplayMarkdown(const RefitGateReplaySetup& setup, std::span<const ReplaySummary> summaries,
                                    std::span<const RefitGateReplayRun> runs) {
    std::ostringstream os;
    os << "\n## Oracle refit-gate path test\n\n" << setup.summary << "  \n"
       << "Predictor = the labeler (no ONNX): when the gate fires, the held plane becomes that frame's oracle winner; "
          "otherwise the previous plane is held. rho = (C_SAH - C_held) / (C_SAH - C_opt) of the held plane against "
          "the same frame's oracle optimum; a frame passes at rho >= "
       << setup.retentionThreshold << " (flat frames: C_held <= C_opt (1 + " << setup.epsilonFlat
       << ")). Costs are the probe's (ray grid of --rays, jitter seed 0). Radius-map `fallbacks` count decisions taken "
          "with the fixed thresholds because the pose was outside the sampled band.\n\n"
       << "| path | frames | inferences | inferences/frame | plane switches | frames passing | pass rate | flat frames | "
          "min rho | gate fallbacks | mean C/C_SAH |\n"
       << "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n";
    char buf[320];
    for (std::size_t i = 0; i < runs.size() && i < summaries.size(); ++i) {
        const RefitGateReplayRun& r = runs[i];
        std::snprintf(buf, sizeof buf, "| %s | %u | %u | %.4f | %u | %u | %.4f | %u | %s | %llu | %.5f |\n",
                      summaries[i].path.c_str(), summaries[i].frames, r.inferences, summaries[i].inferencesPerFrame,
                      r.switches, r.passFrames, r.passRate, r.flatFrames, Num(r.minRho).c_str(),
                      static_cast<unsigned long long>(r.gateFallbacks), summaries[i].meanCostRatio);
        os << buf;
    }
    return os.str();
}

} // namespace nosp::neural
