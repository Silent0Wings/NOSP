// nosp_runtime_replay -- the runtime loop with a real model along scripted
// camera paths (runtime-inference-replay-runner).
//
//   nosp_runtime_replay --model M.onnx [--model-type model1|model2] --out PREFIX
//                       [--path all|static|slow_orbit|fast_orbit|jitter|revisit|teleport]
//                       [--frames N=300] [--rays M=32] [--mesh OBJ] [--no-cache] [--no-stabilizer]
//                       [--visual [--smoke N] [--smoke-shot PNG]]
//   nosp_runtime_replay --baseline-only --out PREFIX ...   (SAH only, labelled; no model)
//   nosp_runtime_replay --predictor gradient --records records.bin [--workload ray|cull]
//                       [--switch-k K=3] [--switch-margin X=0] --out PREFIX ...
//       partitioner-gradient: no model, no rebuild. The lookup predictor over the labelled
//       records.bin picks the ACTIVE SLOT of a prebuilt PartitionerBucket per frame
//       (GradientSwitchIndex, K-frame hysteresis); cost_tree is that slot, cost_sah the
//       flatbvh-sah-leaf8 slot, on the same rays (cull: frustum). Also writes
//       PREFIX_<path>_gradient.csv (depth level, active slot, switched) and a switch-count
//       section in PREFIX.md. --predictor model (default) / baseline = the two forms above.
//   nosp_runtime_replay --predictor knn-proto --prototypes P.nospknn --out PREFIX ...
//       kNN prototype cache (onion-knn-prototype-solver): no model. Each frame's pose is looked up
//       in the .nospknn (KnnPrototypeSolver, the hit rule stored in the file); a hit builds the
//       tree with the looked-up plane bin (BuildWithSplit, rebuilt when the bin changes), a miss
//       counts as an inference NEEDED (none runs) and the tree falls back to SAH. Also writes
//       PREFIX_<path>_knnproto.csv and a hit/miss section in PREFIX.md. A .nospknn built for
//       another mesh is exit 4; missing / corrupt is exit 2.
//   nosp_runtime_replay --predictor oracle --refit-gate every-frame|fixed|radius-map [--map M.nospvrm]
//                       [--fixed-every N] [--fixed-pos R=0.05] [--fixed-angle DEG=2.5] --out PREFIX ...
//       plane-validity-radius-heatmap `path-test`: no model. The labeler (PlaneRetentionProbe::ScorePose)
//       is the "inference"; the gate decides per frame whether the held plane is re-inferred (every-frame:
//       always; fixed: past 0.05 R / 2.5 deg of the last inferred pose, or every N frames with --fixed-every;
//       radius-map: past the stored validity radius r* / look tolerance of the last inferred pose, fixed
//       thresholds outside the sampled band). Every frame is scored against the oracle: rho of the held
//       plane, pass at rho >= 0.97. Also writes PREFIX_<path>_gate.csv and a per-gate table in PREFIX.md.
//       --refit-gate defaults to every-frame; --map is required by (and only valid with) radius-map.
//       A map built for another mesh is exit 4; missing / corrupt is exit 2.
//   nosp_runtime_replay --predictor buckets --buckets PATH.nospbkt --out PREFIX ...
//       cached-partition-buckets `heldout-and-paths`: no model, no inference, no build. The camera
//       direction picks a bucket from the stored cube map (BucketPartitionCache, K = 3 hysteresis); the
//       active prebuilt tree is the live one. Also writes PREFIX_<path>_buckets.csv (lookup, active, flipped)
//       and a flips table in PREFIX.md. A .nospbkt for another mesh is exit 4; missing / corrupt is exit 2.
//
// Writes PREFIX_<path>.csv (deterministic columns), PREFIX_<path>_counts.csv (box and
// triangle test counts, plain model runs only), PREFIX_<path>_timing.csv and
// PREFIX.md. No stub: a missing model or one the predictor cannot load is exit
// 2, an ONNX without the nosp.dataset_sha256 stamp (unbound) is exit 4.
// --visual (runtime-inference-replay-runner `visual-mode`): after measuring and
// writing every file, play the measured rows in a raylib window
// (RuntimeReplayVisual.hpp); --smoke N draws N frames and exits.
// Exit codes: 0 ok, 2 model missing / not loadable / no ONNX Runtime / no window / records
// or prototypes missing or corrupt, 3 usage or I/O, 4 unbound model / records that do not match
// the bucket (slot table, mesh hash, non-whole-view) / prototypes built for another mesh.

#include "nosp/neural/BucketReplay.hpp"
#include "nosp/neural/DynamicPartitionController.hpp"
#include "nosp/neural/GradientReplay.hpp"
#include "nosp/neural/KnnProtoReplay.hpp"
#include "nosp/neural/OnnxMetadata.hpp"
#include "nosp/neural/RefitGateReplay.hpp"
#include "nosp/neural/RuntimeReplay.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "RuntimeReplayVisual.hpp"

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace {
void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_runtime_replay (--model M.onnx [--model-type model1|model2] | --baseline-only)\n"
                 "       --out PREFIX [--path all|static|slow_orbit|fast_orbit|jitter|revisit|teleport]\n"
                 "       [--frames N] [--rays M] [--mesh OBJ] [--no-cache] [--no-stabilizer]\n"
                 "       [--visual [--smoke N] [--smoke-shot PNG]]\n"
                 "       nosp_runtime_replay --predictor gradient --records records.bin [--workload ray|cull]\n"
                 "       [--switch-k K] [--switch-margin X] --out PREFIX [--path ...] [--frames N] [--rays M] [--mesh OBJ]\n"
                 "       nosp_runtime_replay --predictor knn-proto --prototypes P.nospknn --out PREFIX [--path ...]\n"
                 "       [--frames N] [--rays M] [--mesh OBJ]\n"
                 "       nosp_runtime_replay --predictor oracle [--refit-gate every-frame|fixed|radius-map] [--map M.nospvrm]\n"
                 "       [--fixed-every N] [--fixed-pos R] [--fixed-angle DEG] --out PREFIX [--path ...] [--frames N] [--rays M] [--mesh OBJ]\n"
                 "       nosp_runtime_replay --predictor buckets --buckets PATH.nospbkt --out PREFIX [--path ...]\n"
                 "       [--frames N] [--rays M] [--mesh OBJ]\n");
}

bool WriteText(const std::string& path, const std::string& text) {
    std::ofstream o(path, std::ios::binary);
    o << text;
    return bool(o);
}
} // namespace

int main(int argc, char** argv) {
    std::string model, modelType = "model1", out, pathArg = "all", meshArg;
    bool baselineOnly = false, visual = false;
    std::string predictor = "model", recordsArg, workloadArg = "ray", prototypesArg;
    std::string refitGateArg, mapArg, bucketsArg;
    nosp::neural::RefitGateReplayOptions gateOpts;
    bool gateOptsTouched = false;
    nosp::neural::SwitchConfig switchCfg;
    nosp::tools::ReplayVisualOptions visualOpts;
    nosp::neural::ReplayConfig base;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&]() -> const char* { return i + 1 < argc ? argv[++i] : nullptr; };
        if (a == "--model") { const char* v = next(); if (!v) { Usage(); return 3; } model = v; }
        else if (a == "--model-type") { const char* v = next(); if (!v) { Usage(); return 3; } modelType = v; }
        else if (a == "--out") { const char* v = next(); if (!v) { Usage(); return 3; } out = v; }
        else if (a == "--path") { const char* v = next(); if (!v) { Usage(); return 3; } pathArg = v; }
        else if (a == "--mesh") { const char* v = next(); if (!v) { Usage(); return 3; } meshArg = v; }
        else if (a == "--frames") { const char* v = next(); if (!v) { Usage(); return 3; } base.frames = std::uint32_t(std::strtoul(v, nullptr, 10)); }
        else if (a == "--rays") { const char* v = next(); if (!v) { Usage(); return 3; } base.rayGrid = std::uint32_t(std::strtoul(v, nullptr, 10)); }
        else if (a == "--predictor") { const char* v = next(); if (!v) { Usage(); return 3; } predictor = v; }
        else if (a == "--records") { const char* v = next(); if (!v) { Usage(); return 3; } recordsArg = v; }
        else if (a == "--prototypes") { const char* v = next(); if (!v) { Usage(); return 3; } prototypesArg = v; }
        else if (a == "--workload") { const char* v = next(); if (!v) { Usage(); return 3; } workloadArg = v; }
        else if (a == "--switch-k") { const char* v = next(); if (!v) { Usage(); return 3; } switchCfg.hysteresis.consecutiveFrameThreshold = std::uint32_t(std::strtoul(v, nullptr, 10)); }
        else if (a == "--switch-margin") { const char* v = next(); if (!v) { Usage(); return 3; } switchCfg.marginThreshold = std::strtof(v, nullptr); }
        else if (a == "--refit-gate") { const char* v = next(); if (!v) { Usage(); return 3; } refitGateArg = v; }
        else if (a == "--map") { const char* v = next(); if (!v) { Usage(); return 3; } mapArg = v; }
        else if (a == "--buckets") { const char* v = next(); if (!v) { Usage(); return 3; } bucketsArg = v; }
        else if (a == "--fixed-every") { const char* v = next(); if (!v) { Usage(); return 3; } gateOpts.fixedEveryFrames = std::uint32_t(std::strtoul(v, nullptr, 10)); gateOptsTouched = true; }
        else if (a == "--fixed-pos") { const char* v = next(); if (!v) { Usage(); return 3; } gateOpts.fixedPositionR = std::strtof(v, nullptr); gateOptsTouched = true; }
        else if (a == "--fixed-angle") { const char* v = next(); if (!v) { Usage(); return 3; } gateOpts.fixedAngleDeg = std::strtof(v, nullptr); gateOptsTouched = true; }
        else if (a == "--no-cache") base.useCache = false;
        else if (a == "--no-stabilizer") base.useStabilizer = false;
        else if (a == "--baseline-only") baselineOnly = true;
        else if (a == "--visual") visual = true;
        else if (a == "--smoke") {
            const char* v = next();
            if (!v) { Usage(); return 3; }
            visualOpts.smokeFrames = int(std::strtol(v, nullptr, 10));
            if (visualOpts.smokeFrames <= 0) { Usage(); return 3; }
        }
        else if (a == "--smoke-shot") { const char* v = next(); if (!v) { Usage(); return 3; } visualOpts.screenshot = v; }
        else { Usage(); return 3; }
    }
    if (predictor != "model" && predictor != "baseline" && predictor != "gradient" && predictor != "knn-proto" &&
        predictor != "oracle" && predictor != "buckets") {
        Usage();
        return 3;
    }
    const bool oracle = predictor == "oracle";
    const bool buckets = predictor == "buckets";
    // The oracle / buckets modes take no model, records, prototypes or window; their own flags belong to them alone.
    if (oracle || buckets) {
        if (!model.empty() || baselineOnly || visual || !recordsArg.empty() || !prototypesArg.empty() ||
            workloadArg != "ray") {
            Usage();
            return 3;
        }
    }
    if (!oracle && (!refitGateArg.empty() || !mapArg.empty() || gateOptsTouched)) {
        Usage();
        return 3;
    }
    if (buckets ? bucketsArg.empty() : !bucketsArg.empty()) {
        Usage();
        return 3;
    }
    if (oracle) {
        if (refitGateArg.empty()) refitGateArg = "every-frame";
        if (!nosp::neural::ParseRefitGateKind(refitGateArg, gateOpts.gate)) {
            Usage();
            return 3;
        }
        gateOpts.mapPath = mapArg;
    }
    if (predictor == "baseline") baselineOnly = true;
    const bool gradient = predictor == "gradient";
    const bool knnProto = predictor == "knn-proto";
    if (knnProto ? (prototypesArg.empty() || !model.empty() || baselineOnly || visual || !recordsArg.empty() ||
                    workloadArg != "ray")
                 : !prototypesArg.empty()) {
        Usage();
        return 3;
    }
    if (gradient ? (recordsArg.empty() || !model.empty() || baselineOnly || visual ||
                    (workloadArg != "ray" && workloadArg != "cull"))
                 : (!recordsArg.empty() || workloadArg != "ray")) {
        Usage();
        return 3;
    }
    if (out.empty() || base.frames == 0 || base.rayGrid == 0 || (model.empty() && !baselineOnly && !gradient && !knnProto && !oracle && !buckets) ||
        (modelType != "model1" && modelType != "model2")) {
        Usage();
        return 3;
    }
    std::vector<nosp::neural::ReplayPath> paths;
    if (pathArg == "all") {
        paths.assign(std::begin(nosp::neural::kAllReplayPaths), std::end(nosp::neural::kAllReplayPaths));
    } else {
        nosp::neural::ReplayPath p{};
        if (!nosp::neural::ParseReplayPath(pathArg, p)) { Usage(); return 3; }
        paths.push_back(p);
    }

    const nosp::render::MeshLoadResult mesh =
        meshArg.empty() ? nosp::render::LoadBunnyMesh() : nosp::render::LoadObjMesh(meshArg);
    if (!mesh.ok) {
        std::fprintf(stderr, "nosp_runtime_replay: cannot load the mesh\n");
        return 3;
    }
    if (oracle) {
        const nosp::neural::RefitGateReplaySetup setup =
            nosp::neural::PrepareRefitGateReplay(mesh.mesh.triangles, gateOpts, base.rayGrid);
        if (setup.exitCode != 0) {
            std::fprintf(stderr, "nosp_runtime_replay: %s\n", setup.error.c_str());
            return setup.exitCode;
        }
        std::printf("oracle: %s\n", setup.summary.c_str());
        std::vector<nosp::neural::ReplaySummary> osummaries;
        std::vector<nosp::neural::RefitGateReplayRun> oruns;
        for (const nosp::neural::ReplayPath p : paths) {
            nosp::neural::ReplayConfig cfg = base;
            cfg.path = p;
            nosp::neural::RefitGateReplayRun run = nosp::neural::RunRefitGateReplay(mesh.mesh.triangles, cfg, setup);
            const std::string stem = out + "_" + std::string(nosp::neural::ReplayPathName(p));
            if (!WriteText(stem + ".csv", nosp::neural::ReplayCsv(run.rows)) ||
                !WriteText(stem + "_timing.csv", nosp::neural::ReplayTimingCsv(run.rows)) ||
                !WriteText(stem + "_gate.csv", nosp::neural::RefitGateReplayCsv(run))) {
                std::fprintf(stderr, "nosp_runtime_replay: cannot write %s.csv\n", stem.c_str());
                return 3;
            }
            osummaries.push_back(nosp::neural::Summarize(cfg, run.rows));
            const auto& s = osummaries.back();
            std::printf("%-10s frames %u  inferences %u (%.4f/frame)  switches %u  pass %.4f  fallbacks %llu  mean C/C_SAH %.5f\n",
                        s.path.c_str(), s.frames, run.inferences, s.inferencesPerFrame, run.switches, run.passRate,
                        static_cast<unsigned long long>(run.gateFallbacks), s.meanCostRatio);
            oruns.push_back(std::move(run));
        }
        const std::string md =
            nosp::neural::ReplaySummaryMarkdown(osummaries, "(oracle, gate " + refitGateArg + ")") +
            nosp::neural::RefitGateReplayMarkdown(setup, osummaries, oruns);
        if (!WriteText(out + ".md", md)) {
            std::fprintf(stderr, "nosp_runtime_replay: cannot write %s.md\n", out.c_str());
            return 3;
        }
        return 0;
    }
    if (buckets) {
        const nosp::neural::BucketReplaySetup setup = nosp::neural::PrepareBucketReplay(mesh.mesh.triangles, bucketsArg);
        if (setup.exitCode != 0) {
            std::fprintf(stderr, "nosp_runtime_replay: %s\n", setup.error.c_str());
            return setup.exitCode;
        }
        std::printf("buckets: %s\n", setup.summary.c_str());
        std::vector<nosp::neural::ReplaySummary> bsummaries;
        std::vector<nosp::neural::BucketReplayRun> bruns;
        for (const nosp::neural::ReplayPath p : paths) {
            nosp::neural::ReplayConfig cfg = base;
            cfg.path = p;
            nosp::neural::BucketReplayRun run = nosp::neural::RunBucketReplay(mesh.mesh.triangles, cfg, setup);
            const std::string stem = out + "_" + std::string(nosp::neural::ReplayPathName(p));
            if (!WriteText(stem + ".csv", nosp::neural::ReplayCsv(run.rows)) ||
                !WriteText(stem + "_timing.csv", nosp::neural::ReplayTimingCsv(run.rows)) ||
                !WriteText(stem + "_buckets.csv", nosp::neural::BucketReplayCsv(run))) {
                std::fprintf(stderr, "nosp_runtime_replay: cannot write %s.csv\n", stem.c_str());
                return 3;
            }
            bsummaries.push_back(nosp::neural::Summarize(cfg, run.rows));
            const auto& s = bsummaries.back();
            std::printf("%-10s frames %u  flips %llu (%.3f/s)  buckets used %u  held %llu  mean C/C_SAH %.5f\n",
                        s.path.c_str(), s.frames, static_cast<unsigned long long>(run.flips), run.flipsPerSec,
                        run.distinctBuckets, static_cast<unsigned long long>(run.heldFrames), s.meanCostRatio);
            bruns.push_back(std::move(run));
        }
        const std::string md = nosp::neural::ReplaySummaryMarkdown(bsummaries, "(buckets: " + bucketsArg + ")") +
                               nosp::neural::BucketReplayMarkdown(setup, bsummaries, bruns, bucketsArg);
        if (!WriteText(out + ".md", md)) {
            std::fprintf(stderr, "nosp_runtime_replay: cannot write %s.md\n", out.c_str());
            return 3;
        }
        return 0;
    }
    if (knnProto) {
        const nosp::neural::KnnProtoReplaySetup setup = nosp::neural::PrepareKnnProtoReplay(mesh.mesh.triangles, prototypesArg);
        if (setup.exitCode != 0) {
            std::fprintf(stderr, "nosp_runtime_replay: %s\n", setup.error.c_str());
            return setup.exitCode;
        }
        std::printf("knn-proto: %s\n", setup.summary.c_str());
        std::vector<nosp::neural::ReplaySummary> ksummaries;
        std::vector<nosp::neural::KnnProtoReplayRun> kruns;
        for (const nosp::neural::ReplayPath p : paths) {
            nosp::neural::ReplayConfig cfg = base;
            cfg.path = p;
            nosp::neural::KnnProtoReplayRun run = nosp::neural::RunKnnProtoReplay(mesh.mesh.triangles, cfg, setup);
            const std::string stem = out + "_" + std::string(nosp::neural::ReplayPathName(p));
            if (!WriteText(stem + ".csv", nosp::neural::ReplayCsv(run.rows)) ||
                !WriteText(stem + "_timing.csv", nosp::neural::ReplayTimingCsv(run.rows)) ||
                !WriteText(stem + "_knnproto.csv", nosp::neural::KnnProtoReplayCsv(run))) {
                std::fprintf(stderr, "nosp_runtime_replay: cannot write %s.csv\n", stem.c_str());
                return 3;
            }
            ksummaries.push_back(nosp::neural::Summarize(cfg, run.rows));
            const auto& s = ksummaries.back();
            std::printf("%-10s frames %u  hits %u  misses %u  tree builds %u  distinct bins %u  mean C/C_SAH %.5f\n",
                        s.path.c_str(), s.frames, run.hits, run.misses, run.rebuilds, run.distinctBins,
                        s.meanCostRatio);
            kruns.push_back(std::move(run));
        }
        const std::string md = nosp::neural::ReplaySummaryMarkdown(ksummaries, "(kNN prototypes: " + prototypesArg + ")") +
                               nosp::neural::KnnProtoReplayMarkdown(setup, ksummaries, kruns, prototypesArg);
        if (!WriteText(out + ".md", md)) {
            std::fprintf(stderr, "nosp_runtime_replay: cannot write %s.md\n", out.c_str());
            return 3;
        }
        return 0;
    }
    if (gradient) {
        const nosp::spatial::GradientWorkload workload = workloadArg == "cull"
                                                             ? nosp::spatial::GradientWorkload::FrustumCulling
                                                             : nosp::spatial::GradientWorkload::RayTraversal;
        const nosp::neural::GradientReplaySetup setup =
            nosp::neural::PrepareGradientReplay(mesh.mesh.triangles, recordsArg, workload);
        if (setup.exitCode != 0) {
            std::fprintf(stderr, "nosp_runtime_replay: %s\n", setup.error.c_str());
            return setup.exitCode;
        }
        std::printf("gradient: %s, %s, reference slot %u\n", workloadArg.c_str(), setup.slotSummary.c_str(),
                    unsigned(setup.referenceSlot));
        std::vector<nosp::neural::ReplaySummary> gsummaries;
        std::vector<nosp::neural::GradientReplayRun> gruns;
        for (const nosp::neural::ReplayPath p : paths) {
            nosp::neural::ReplayConfig cfg = base;
            cfg.path = p;
            nosp::neural::GradientReplayRun run =
                nosp::neural::RunGradientReplay(mesh.mesh.triangles, cfg, setup, switchCfg);
            const std::string stem = out + "_" + std::string(nosp::neural::ReplayPathName(p));
            if (!WriteText(stem + ".csv", nosp::neural::ReplayCsv(run.rows)) ||
                !WriteText(stem + "_timing.csv", nosp::neural::ReplayTimingCsv(run.rows)) ||
                !WriteText(stem + "_gradient.csv", nosp::neural::GradientReplayCsv(run))) {
                std::fprintf(stderr, "nosp_runtime_replay: cannot write %s.csv\n", stem.c_str());
                return 3;
            }
            gsummaries.push_back(nosp::neural::Summarize(cfg, run.rows));
            const auto& s = gsummaries.back();
            std::printf("%-10s frames %u  switches %llu  slots used %u  held %llu  mean C/C_ref %.5f\n", s.path.c_str(),
                        s.frames, static_cast<unsigned long long>(run.telemetry.switches), run.slotsUsed,
                        static_cast<unsigned long long>(run.telemetry.heldFrames), s.meanCostRatio);
            gruns.push_back(std::move(run));
        }
        const std::string md = nosp::neural::ReplaySummaryMarkdown(gsummaries, "(gradient switch: " + recordsArg + ")") +
                               nosp::neural::GradientReplayMarkdown(setup, gsummaries, gruns, recordsArg);
        if (!WriteText(out + ".md", md)) {
            std::fprintf(stderr, "nosp_runtime_replay: cannot write %s.md\n", out.c_str());
            return 3;
        }
        return 0;
    }
    const BoundingBox b = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(mesh.mesh.triangles);
    nosp::neural::DynamicPartitionController::Config cc;
    const Vector3 c{ (b.min.x + b.max.x) * 0.5f, (b.min.y + b.max.y) * 0.5f, (b.min.z + b.max.z) * 0.5f };
    const float dx = b.max.x - c.x, dy = b.max.y - c.y, dz = b.max.z - c.z;
    cc.bounds = nosp::neural::BoundingSphere{ c, std::sqrt(dx * dx + dy * dy + dz * dz) };
    if (!baselineOnly) {
#ifndef NOSP_ENABLE_ONNXRUNTIME
        std::fprintf(stderr, "nosp_runtime_replay: built without ONNX Runtime; only --baseline-only can run\n");
        return 2;
#endif
        const nosp::neural::Model1Setup setup = nosp::neural::ConfigureModel1(model, cc);
        if (setup.exitCode != 0) {
            std::fprintf(stderr, "nosp_runtime_replay: %s\n", setup.error.c_str());
            return setup.exitCode;
        }
        if (modelType == "model2") {
            cc.onnxModelType = nosp::neural::DynamicPartitionController::OnnxModelType::Model2LUT;
        }
        std::printf("encoder: %s\n", setup.encoder.c_str());
    }
    nosp::neural::DynamicPartitionController controller(cc);
    if (baselineOnly) {
        controller.SetModelSource(nosp::neural::ModelSource::BaselineSAH);
    } else if (!controller.HasModel1Predictor()) {
        std::fprintf(stderr, "nosp_runtime_replay: model '%s' could not be loaded as %s (contract mismatch or ORT "
                             "error; see above). No fallback predictor.\n", model.c_str(), modelType.c_str());
        return 2;
    }

    if (!visual && (visualOpts.smokeFrames > 0 || !visualOpts.screenshot.empty())) {
        std::fprintf(stderr, "nosp_runtime_replay: --smoke / --smoke-shot need --visual\n");
        return 3;
    }
    std::vector<nosp::neural::ReplaySummary> summaries;
    std::vector<nosp::tools::ReplayTrack> tracks;
    for (const nosp::neural::ReplayPath p : paths) {
        nosp::neural::ReplayConfig cfg = base;
        cfg.path = p;
        const auto rows = nosp::neural::RunReplay(mesh.mesh.triangles, cfg, controller);
        const std::string stem = out + "_" + std::string(nosp::neural::ReplayPathName(p));
        if (!WriteText(stem + ".csv", nosp::neural::ReplayCsv(rows)) ||
            !WriteText(stem + "_timing.csv", nosp::neural::ReplayTimingCsv(rows)) ||
            !WriteText(stem + "_counts.csv", nosp::neural::ReplayCountsCsv(rows))) {
            std::fprintf(stderr, "nosp_runtime_replay: cannot write %s.csv\n", stem.c_str());
            return 3;
        }
        summaries.push_back(nosp::neural::Summarize(cfg, rows));
        if (visual) tracks.push_back(nosp::tools::ReplayTrack{ cfg, rows });
        const auto& s = summaries.back();
        std::printf("%-10s frames %u  inferences %u (%.4f/frame)  cache hits %u  rebuilds %u (%.2f/s)  mean C/C_SAH %.5f\n",
                    s.path.c_str(), s.frames, s.inferences, s.inferencesPerFrame, s.cacheHits, s.rebuilds,
                    s.rebuildsPerSec, s.meanCostRatio);
    }
    if (!WriteText(out + ".md", nosp::neural::ReplaySummaryMarkdown(summaries, baselineOnly ? "(baseline SAH only)" : model))) {
        std::fprintf(stderr, "nosp_runtime_replay: cannot write %s.md\n", out.c_str());
        return 3;
    }
    if (visual) {
        visualOpts.modelLabel = baselineOnly ? "(baseline SAH only)" : model;
        return nosp::tools::PlayReplayVisual(mesh.mesh.triangles, tracks, visualOpts);
    }
    return 0;
}
