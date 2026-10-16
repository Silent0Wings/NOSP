// nosp_runtime_replay -- the runtime loop with a real model along scripted
// camera paths (runtime-inference-replay-runner).
//
//   nosp_runtime_replay --model M.onnx [--model-type model1|model2] --out PREFIX
//                       [--path all|static|slow_orbit|fast_orbit|jitter|revisit|teleport]
//                       [--frames N=300] [--rays M=32] [--mesh OBJ] [--no-cache] [--no-stabilizer]
//                       [--visual [--smoke N] [--smoke-shot PNG]]
//   nosp_runtime_replay --baseline-only --out PREFIX ...   (SAH only, labelled; no model)
//
// Writes PREFIX_<path>.csv (deterministic columns), PREFIX_<path>_timing.csv and
// PREFIX.md. No stub: a missing model or one the predictor cannot load is exit
// 2, an ONNX without the nosp.dataset_sha256 stamp (unbound) is exit 4.
// --visual (runtime-inference-replay-runner `visual-mode`): after measuring and
// writing every file, play the measured rows in a raylib window
// (RuntimeReplayVisual.hpp); --smoke N draws N frames and exits.
// Exit codes: 0 ok, 2 model missing / not loadable / no ONNX Runtime / no window, 3 usage or
// I/O, 4 unbound model.

#include "nosp/neural/DynamicPartitionController.hpp"
#include "nosp/neural/OnnxMetadata.hpp"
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
                 "       [--visual [--smoke N] [--smoke-shot PNG]]\n");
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
    if (out.empty() || base.frames == 0 || base.rayGrid == 0 || (model.empty() && !baselineOnly) ||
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
            !WriteText(stem + "_timing.csv", nosp::neural::ReplayTimingCsv(rows))) {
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
