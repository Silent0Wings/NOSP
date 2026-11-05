// nosp_cache_blend_compare: measures nearest-cell against blended cache lookup on a real
// Model 2 graph (backlog `cache-interpolation-and-hysteresis`; modes in
// cache_blend_core.hpp).
//
//   nosp_cache_blend_compare --model M.onnx --out-md PATH.md [--mesh OBJ]
//       [--bake-counts 512,4096,32768] [--held-out 1000] [--replay-frames 2000]
//
// Bake: the model's answer over `count` orbit directions, on the mesh's auto-fit radius.
// Held-out: other directions on the same radius; each answer is compared with live
// inference on that pose and its split is built and traced on the mesh, so the cost
// column is C_cached / C_live on full trees. Replay: a great circle, with and without
// the pose-delta rule (PredictionCache::IsCameraDirty at its default 0.05R and 2.5 deg,
// anchored on the last pose where the rule fired, the plan's R1). A miss falls back to
// live inference, as the controller does. The plan's R2 is not run: the entry says to
// reuse the pose-delta rule, and the plan's Q5 leaves R2's cell undefined.
//
// Exit codes: 0 = success, 3 = usage error, 2 = mesh or model error, 1 = I/O failure.

#include "cache_blend_core.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/OrbitTrajectory.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/neural/BatchPrecompute.hpp"
#include "nosp/neural/OnnxRuntimeBridge.hpp"
#include "nosp/neural/PoseTensorEncoder.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <sstream>
#include <string>
#include <vector>

using nosp::bench::BlendCacheTable;
using nosp::bench::BlendOutcome;
using nosp::bench::CachedAnswer;
using nosp::neural::BoundingSphere;
using nosp::neural::OnnxRuntimeBridge;
using nosp::neural::PoseTensorEncoder;
using nosp::neural::QuantizationConfig;
using nosp::neural::SplitPrediction;
using namespace nosp::spatial;

namespace {

/// Decoded like the controller's Model 2 predictor, and sanitised by its rules.
bool Live(const OnnxRuntimeBridge& model, const BoundingSphere& sphere, const Camera3D& pose, CachedAnswer& out) {
    std::array<float, PoseTensorEncoder::kFourierFeatureDim> row{};
    PoseTensorEncoder::Encode(pose, sphere, std::span<float>(row.data(), row.size()), true);
    float ax = 0.0f;
    float ay = 0.0f;
    float az = 0.0f;
    float offset = 0.0f;
    float depth = 0.0f;
    if (!model.RunModel2Inference(row.data(), std::vector<std::int64_t>{ 1, 28 }, ax, ay, az, offset, depth)) return false;
    SplitPrediction p;
    const std::array<float, 3> logits{ ax, ay, az };
    int best = 0;
    for (int i = 1; i < 3; ++i) {
        if (logits[static_cast<std::size_t>(i)] > logits[static_cast<std::size_t>(best)]) best = i;
    }
    p.axis = best;
    p.offset = offset;
    p.viewDepthDistance = depth;
    p.axisLogits = logits;
    p.axisLogitCount = 3;
    p.valid = true;
    bool clamped = false;
    if (nosp::neural::SanitizeSplitPrediction(p, true, clamped) != nosp::neural::SplitPredictionCheck::Accepted) return false;
    out.axis = p.axis;
    out.offset = p.offset;
    return true;
}

struct ModeStats {
    std::size_t lookups = 0;
    std::size_t hits = 0;
    std::size_t axisAgree = 0;
    std::size_t disagreeFallbacks = 0;
    std::vector<double> absDt;   ///< |t_cached - t_live| where the axis agrees
    std::vector<double> costRatio;

    [[nodiscard]] double Mean(const std::vector<double>& v) const {
        double s = 0.0;
        for (const double x : v) s += x;
        return v.empty() ? 0.0 : s / static_cast<double>(v.size());
    }
};

double P90(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    return v[static_cast<std::size_t>(0.9 * static_cast<double>(v.size() - 1u))];
}

struct ReplayStats {
    std::size_t lookups = 0;      ///< frames where a new answer was sought
    std::size_t hits = 0;
    std::size_t liveFallbacks = 0;
    std::size_t answerChanges = 0;
    std::size_t axisFlips = 0;
};

} // namespace

int main(int argc, char** argv) {
    std::string modelPath;
    std::string outMd;
    std::string meshPath;
    std::vector<int> bakeCounts{ 512, 4096, 32768 };
    int heldOut = 1000;
    int replayFrames = 2000;
    for (int i = 1; i + 1 < argc; i += 2) {
        const std::string k = argv[i];
        const char* v = argv[i + 1];
        if (k == "--model") modelPath = v;
        else if (k == "--out-md") outMd = v;
        else if (k == "--mesh") meshPath = v;
        else if (k == "--held-out") heldOut = std::atoi(v);
        else if (k == "--replay-frames") replayFrames = std::atoi(v);
        else if (k == "--bake-counts") {
            bakeCounts.clear();
            std::stringstream ss(v);
            std::string item;
            while (std::getline(ss, item, ',')) bakeCounts.push_back(std::atoi(item.c_str()));
        } else {
            std::fprintf(stderr, "unknown argument %s\n", k.c_str());
            return 3;
        }
    }
    if (modelPath.empty() || outMd.empty() || (argc % 2) == 0 || heldOut <= 0 || replayFrames <= 0 || bakeCounts.empty()) {
        std::fprintf(stderr, "usage: nosp_cache_blend_compare --model M.onnx --out-md PATH.md [--mesh OBJ]\n"
                             "       [--bake-counts A,B,..] [--held-out N] [--replay-frames N]\n");
        return 3;
    }
    if (meshPath.empty()) meshPath = nosp::render::ResolveBunnyAssetPath();
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::fprintf(stderr, "[cache_blend] mesh has no usable triangles: %s\n", meshPath.c_str());
        return 2;
    }
    const std::span<const Triangle> tris{ mesh.mesh.triangles };
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const Vector3 center{ (bounds.min.x + bounds.max.x) * 0.5f, (bounds.min.y + bounds.max.y) * 0.5f, (bounds.min.z + bounds.max.z) * 0.5f };
    const float ex = bounds.max.x - center.x;
    const float ey = bounds.max.y - center.y;
    const float ez = bounds.max.z - center.z;
    const BoundingSphere sphere{ center, std::sqrt(ex * ex + ey * ey + ez * ez) };

    std::unique_ptr<OnnxRuntimeBridge> model = OnnxRuntimeBridge::CreateModel2LUTBridge(modelPath);
    if (model == nullptr) {
        std::fprintf(stderr, "[cache_blend] cannot load model %s\n", modelPath.c_str());
        return 2;
    }

    QuantizationConfig quant;
    quant.sceneRadius = sphere.radius;

    // Held-out poses and their live answers: shared by every bake size.
    nosp::camera::OrbitParams heldParams;
    heldParams.count = heldOut;
    heldParams.relaxSteps = 0;
    heldParams.azimuthOffsetDeg = 13.7f; // not a bake direction
    const std::vector<nosp::camera::OrbitPose> held = nosp::camera::OrbitRig::Generate(bounds, heldParams);

    EvaluatorConfig eval{};
    BuildConfig build = eval.buildConfig;
    build.minTriangleRatio = eval.minTriangleRatio;
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    std::vector<Ray> rays;
    std::vector<RayHit> hits;
    nosp::camera::ViewpointProfilerConfig prof;
    prof.gridResolution = eval.rayGridResolution;
    prof.aspectRatio = eval.aspectRatio;
    prof.ct = eval.ct;
    prof.ci = eval.ci;
    const auto traceCost = [&](const nosp::camera::OrbitPose& pose, const CachedAnswer& a) {
        const SplitPlane plane = SplitPlane::AxisAligned(a.axis, bounds, a.offset);
        const FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplit(tris, plane, build, arena);
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, eval.rayGridResolution, eval.aspectRatio, rays, 0u);
        hits.assign(rays.size(), RayHit{});
        return nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(bvh, tris, rays, hits, prof).primaryCost;
    };

    std::vector<CachedAnswer> liveHeld(held.size());
    std::vector<double> liveCost(held.size(), 0.0);
    std::vector<char> liveOk(held.size(), 0);
    for (std::size_t i = 0; i < held.size(); ++i) {
        liveOk[i] = Live(*model, sphere, held[i].camera, liveHeld[i]) ? 1 : 0;
        if (liveOk[i] != 0) liveCost[i] = traceCost(held[i], liveHeld[i]);
    }

    nosp::camera::GreatCircleParams gc{};
    gc.count = replayFrames;
    const std::vector<nosp::camera::OrbitPose> replay = nosp::camera::OrbitTrajectory::GreatCircle(bounds, gc);

    std::FILE* md = std::fopen(outMd.c_str(), "wb");
    if (md == nullptr) {
        std::fprintf(stderr, "[cache_blend] cannot write %s\n", outMd.c_str());
        return 1;
    }
    std::fprintf(md, "# Nearest-cell versus blended cache lookup\n\nWritten by `nosp_cache_blend_compare`.\n\n");
    std::fprintf(md, "- Model: %s\n- Mesh: %s (%zu triangles)\n", modelPath.c_str(), meshPath.c_str(), tris.size());
    std::fprintf(md, "- Cell: position %.3f R, angle %.2f deg; held-out %zu poses; replay %zu frames\n\n",
                 static_cast<double>(quant.positionVoxelSize), static_cast<double>(quant.angularStepDeg), held.size(), replay.size());
    std::fprintf(md, "## Held-out poses against live inference\n\n");
    std::fprintf(md, "| Bake | Cells | Mode | Coverage | Axis match on hits | Mean abs dt | P90 abs dt | Mean C_cached / C_live | P90 | Axis-split fallbacks |\n");
    std::fprintf(md, "|---|---|---|---|---|---|---|---|---|---|\n");

    std::string replayTable;
    std::string timingTable;
    for (const int count : bakeCounts) {
        nosp::camera::OrbitParams bakeParams;
        bakeParams.count = count;
        bakeParams.relaxSteps = 0;
        const std::vector<nosp::camera::OrbitPose> bakePoses = nosp::camera::OrbitRig::Generate(bounds, bakeParams);
        BlendCacheTable table(quant);
        for (const nosp::camera::OrbitPose& p : bakePoses) {
            CachedAnswer a;
            if (Live(*model, sphere, p.camera, a)) table.Insert(p.camera, a);
        }

        std::array<ModeStats, 2> modes;
        for (std::size_t i = 0; i < held.size(); ++i) {
            if (liveOk[i] == 0) continue;
            for (std::size_t m = 0; m < 2u; ++m) {
                ModeStats& s = modes[m];
                ++s.lookups;
                CachedAnswer a;
                bool hit = false;
                if (m == 0u) {
                    hit = table.Nearest(held[i].camera, a);
                } else {
                    const BlendOutcome o = table.Blend(held[i].camera, a);
                    hit = o != BlendOutcome::Miss;
                    if (o == BlendOutcome::AxisDisagreeNearest) ++s.disagreeFallbacks;
                }
                if (!hit) continue;
                ++s.hits;
                if (a.axis == liveHeld[i].axis) {
                    ++s.axisAgree;
                    s.absDt.push_back(std::fabs(static_cast<double>(a.offset) - static_cast<double>(liveHeld[i].offset)));
                }
                s.costRatio.push_back(traceCost(held[i], a) / liveCost[i]);
            }
        }
        for (std::size_t m = 0; m < 2u; ++m) {
            const ModeStats& s = modes[m];
            const char* name = m == 0u ? "A nearest" : "B blend";
            const double coverage = s.lookups > 0u ? 100.0 * static_cast<double>(s.hits) / static_cast<double>(s.lookups) : 0.0;
            if (s.hits == 0u) {
                // No hit means nothing was compared: say so rather than print zeros.
                std::fprintf(md, "| %d | %zu | %s | %.2f %% | 0 of 0 | n/a | n/a | n/a | n/a | 0 |\n", count, table.Size(), name, coverage);
            } else {
                std::fprintf(md, "| %d | %zu | %s | %.2f %% | %zu of %zu | %.5f | %.5f | %.5f | %.5f | %zu |\n", count, table.Size(), name,
                             coverage, s.axisAgree, s.hits, s.Mean(s.absDt), P90(s.absDt), s.Mean(s.costRatio), P90(s.costRatio), s.disagreeFallbacks);
            }
        }

        // Lookup time on the held-out poses, single-threaded. Run this tool under
        // tools/bench/run_measured.py for a valid number.
        {
            constexpr int kRepeats = 400;
            std::size_t sink = 0u;
            CachedAnswer a;
            const auto t0 = std::chrono::steady_clock::now();
            for (int rep = 0; rep < kRepeats; ++rep) {
                for (const nosp::camera::OrbitPose& p : held) sink += table.Nearest(p.camera, a) ? 1u : 0u;
            }
            const auto t1 = std::chrono::steady_clock::now();
            for (int rep = 0; rep < kRepeats; ++rep) {
                for (const nosp::camera::OrbitPose& p : held) sink += table.Blend(p.camera, a) != BlendOutcome::Miss ? 1u : 0u;
            }
            const auto t2 = std::chrono::steady_clock::now();
            const double n = static_cast<double>(kRepeats) * static_cast<double>(held.size());
            char line[160];
            std::snprintf(line, sizeof(line), "| %d | %.0f | %.0f | %zu |\n", count,
                          std::chrono::duration<double, std::nano>(t1 - t0).count() / n,
                          std::chrono::duration<double, std::nano>(t2 - t1).count() / n, sink);
            timingTable += line;
        }

        // Replay: A and B, with and without the rule.
        for (std::size_t m = 0; m < 2u; ++m) {
            for (const bool hysteresis : { false, true }) {
                nosp::neural::PredictionCache anchor(quant);
                ReplayStats r;
                CachedAnswer current;
                bool haveCurrent = false;
                for (const nosp::camera::OrbitPose& p : replay) {
                    if (hysteresis && !anchor.IsCameraDirty(p.camera)) continue;
                    anchor.UpdateLastCamera(p.camera);
                    ++r.lookups;
                    CachedAnswer a;
                    const bool hit = m == 0u ? table.Nearest(p.camera, a) : table.Blend(p.camera, a) != BlendOutcome::Miss;
                    if (hit) ++r.hits;
                    else if (Live(*model, sphere, p.camera, a)) ++r.liveFallbacks;
                    else continue;
                    if (haveCurrent) {
                        if (a.axis != current.axis || a.offset != current.offset) ++r.answerChanges;
                        if (a.axis != current.axis) ++r.axisFlips;
                    }
                    current = a;
                    haveCurrent = true;
                }
                const double per100 = 100.0 / static_cast<double>(replay.size());
                char line[256];
                std::snprintf(line, sizeof(line), "| %d | %s | %s | %zu | %zu | %zu | %.2f | %.2f |\n", count,
                              m == 0u ? "A nearest" : "B blend", hysteresis ? "pose-delta" : "none", r.lookups, r.hits, r.liveFallbacks,
                              per100 * static_cast<double>(r.answerChanges), per100 * static_cast<double>(r.axisFlips));
                replayTable += line;
            }
        }
    }

    std::fprintf(md, "\n## Great-circle replay\n\n");
    std::fprintf(md, "| Bake | Mode | Rule | Lookups | Hits | Live fallbacks | Answer changes per 100 frames | Axis flips per 100 frames |\n");
    std::fprintf(md, "|---|---|---|---|---|---|---|---|\n%s", replayTable.c_str());
    std::fprintf(md, "\n## Lookup time, ns per lookup\n\n");
    std::fprintf(md, "| Bake | A nearest | B blend | Hit count (keeps the loops alive) |\n|---|---|---|---|\n%s", timingTable.c_str());
    std::fclose(md);
    return 0;
}
