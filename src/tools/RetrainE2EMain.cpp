// nosp_retrain_e2e -- online-retraining-trigger, plan Stage 3 Item 3 (Done-when):
// an injected cost regression triggers retraining and recovery end to end.
//
//   nosp_retrain_e2e --good GOOD.onnx --bad BAD.onnx --datagen nosp_datagen.exe
//                    --python PY --trainer train_model1.py --work DIR
//                    [--epochs N] [--frames F] [--rays M] [--shard-capacity K]
//                    [--window W] [--threshold T] [--timeout-sec S] [--report OUT.md]
//
// Phases, all on the canonical bunny and the runtime replay path `slow_orbit`:
//   1. healthy:  GOOD deployed; every frame's (live tree cost, SAH cost on the
//                same rays) feeds the RetrainCoordinator -> drift baseline.
//   2. injected: BAD (e.g. inject_model1_regression.py output) is copied over the
//                live model file and deployed; replay continues until drift
//                triggers. The coordinator flushes the frames' cameras, labels
//                them with `nosp_datagen --poses`, runs the REAL trainer
//                (`PY TRAINER --epochs N --dataset SHARD --out-onnx TMP`) and
//                publishes TMP over the live model file.
//   3. recovered: ModelHotReload (strict CreateModel1Bridge factory) detects the
//                published file; the controller is rebuilt on it (the runtime
//                route is DynamicPartitionController::SetPredictor), the monitor
//                re-baselines, and one more pass measures the drift.
// Exit: 0 recovered (post drift <= healthy baseline + threshold), 4 not
// recovered / never triggered, 3 retrain failed, 2 bad arguments or setup.

#include "nosp/neural/DynamicPartitionController.hpp"
#include "nosp/neural/ModelHotReload.hpp"
#include "nosp/neural/OnnxRuntimeBridge.hpp"
#include "nosp/neural/RetrainCoordinator.hpp"
#include "nosp/neural/RuntimeReplay.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/LiveViewRescorer.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <memory>
#include <string>
#include <thread>
#include <vector>

namespace fs = std::filesystem;
using nosp::neural::DynamicPartitionController;
using nosp::neural::RetrainState;

namespace {

struct Args {
    std::string good, bad, datagen, python, trainer, work, report;
    int epochs = 20, frames = 300, rays = 32, shardCapacity = 256, window = 32;
    double threshold = 0.025;
    int timeoutSec = 600;
};

bool Parse(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        const std::string k = argv[i];
        auto next = [&](std::string& v) { if (i + 1 >= argc) return false; v = argv[++i]; return true; };
        auto nextInt = [&](int& v) { std::string s; if (!next(s)) return false; v = std::atoi(s.c_str()); return true; };
        std::string s;
        if (k == "--good") { if (!next(a.good)) return false; }
        else if (k == "--bad") { if (!next(a.bad)) return false; }
        else if (k == "--datagen") { if (!next(a.datagen)) return false; }
        else if (k == "--python") { if (!next(a.python)) return false; }
        else if (k == "--trainer") { if (!next(a.trainer)) return false; }
        else if (k == "--work") { if (!next(a.work)) return false; }
        else if (k == "--report") { if (!next(a.report)) return false; }
        else if (k == "--epochs") { if (!nextInt(a.epochs)) return false; }
        else if (k == "--frames") { if (!nextInt(a.frames)) return false; }
        else if (k == "--rays") { if (!nextInt(a.rays)) return false; }
        else if (k == "--shard-capacity") { if (!nextInt(a.shardCapacity)) return false; }
        else if (k == "--window") { if (!nextInt(a.window)) return false; }
        else if (k == "--timeout-sec") { if (!nextInt(a.timeoutSec)) return false; }
        else if (k == "--threshold") { if (!next(s)) return false; a.threshold = std::atof(s.c_str()); }
        else { std::fprintf(stderr, "nosp_retrain_e2e: unknown argument %s\n", k.c_str()); return false; }
    }
    return !a.good.empty() && !a.bad.empty() && !a.datagen.empty() && !a.python.empty() && !a.trainer.empty() &&
           !a.work.empty();
}

/// Controller on `model` (Model 1); nullptr with a message when it does not load.
std::unique_ptr<DynamicPartitionController> MakeController(const std::string& model,
                                                           const nosp::neural::BoundingSphere& sphere) {
    DynamicPartitionController::Config cc;
    cc.bounds = sphere;
    const nosp::neural::Model1Setup setup = nosp::neural::ConfigureModel1(model, cc);
    if (setup.exitCode != 0) {
        std::fprintf(stderr, "nosp_retrain_e2e: %s\n", setup.error.c_str());
        return nullptr;
    }
    auto c = std::make_unique<DynamicPartitionController>(cc);
    if (!c->HasModel1Predictor()) {
        std::fprintf(stderr, "nosp_retrain_e2e: %s did not load as Model 1\n", model.c_str());
        return nullptr;
    }
    return c;
}

nosp::camera::OrbitPose PoseOf(const Camera3D& cam, int index) {
    nosp::camera::OrbitPose p{};
    p.index = index;
    p.position = cam.position;
    p.target = cam.target;
    p.up = cam.up;
    const float dx = cam.position.x - cam.target.x, dy = cam.position.y - cam.target.y,
                dz = cam.position.z - cam.target.z;
    p.radius = std::sqrt(dx * dx + dy * dy + dz * dz);
    p.camera = cam;
    return p;
}

// Brute-force drift reference (reported, never part of the exit code): every Nth frame
// is also scored against that view's root-plane oracle (RescoreView), which costs far
// more than the replay itself, so it is sampled.
constexpr int kBruteForceEveryFrames = 30;

struct PassStats {
    double sumTree = 0.0, sumSah = 0.0;
    double sumTreeSampled = 0.0, sumOpt = 0.0;
    int frames = 0, bruteForceFrames = 0;
    [[nodiscard]] double Ratio() const { return sumSah > 0.0 ? sumTree / sumSah : 0.0; }
    [[nodiscard]] double BruteForceRatio() const { return sumOpt > 0.0 ? sumTreeSampled / sumOpt : 0.0; }
};

} // namespace

int main(int argc, char** argv) {
    Args a;
    if (!Parse(argc, argv, a)) {
        std::fprintf(stderr, "usage: nosp_retrain_e2e --good M --bad M --datagen EXE --python PY --trainer SCRIPT "
                             "--work DIR [--epochs N] [--frames F] [--rays M] [--shard-capacity K] [--window W] "
                             "[--threshold T] [--timeout-sec S] [--report OUT.md]\n");
        return 2;
    }
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadBunnyMesh();
    if (!mesh.ok) {
        std::fprintf(stderr, "nosp_retrain_e2e: cannot load the bunny\n");
        return 2;
    }
    const auto& tris = mesh.mesh.triangles;
    const BoundingBox b = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const Vector3 c{ (b.min.x + b.max.x) * 0.5f, (b.min.y + b.max.y) * 0.5f, (b.min.z + b.max.z) * 0.5f };
    const float dx = b.max.x - c.x, dy = b.max.y - c.y, dz = b.max.z - c.z;
    const nosp::neural::BoundingSphere sphere{ c, std::sqrt(dx * dx + dy * dy + dz * dz) };

    std::error_code ec;
    fs::create_directories(a.work, ec);
    const fs::path live = fs::path(a.work) / "live_model1.onnx";

    nosp::neural::DriftConfig drift;
    drift.window = static_cast<std::size_t>(a.window);
    drift.threshold = a.threshold;
    drift.consecutive = 2;
    drift.cooldownWindows = 2;
    nosp::neural::RetrainCommands cmds;
    cmds.datagenExe = a.datagen;
    cmds.trainerExe = a.python;
    cmds.trainerPrefix = { a.trainer, "--epochs", std::to_string(a.epochs) };
    cmds.workDir = fs::path(a.work) / "retrain";
    cmds.modelPath = live;
    cmds.rays = 64;
    nosp::neural::RetrainCoordinator coord(drift, cmds, static_cast<std::size_t>(a.shardCapacity));

    nosp::neural::ReplayConfig rc;
    rc.path = nosp::neural::ReplayPath::SlowOrbit;
    rc.frames = static_cast<std::uint32_t>(a.frames);
    rc.rayGrid = static_cast<std::uint32_t>(a.rays);
    nosp::spatial::EvaluatorConfig bruteCfg;
    bruteCfg.rayGridResolution = rc.rayGrid;
    bruteCfg.aspectRatio = 1.0f;
    nosp::spatial::RescoreScratch bruteScratch;
    int poseId = 0;
    auto pass = [&](DynamicPartitionController& ctl, bool feed) {
        PassStats st;
        const auto rows = nosp::neural::RunReplay(tris, rc, ctl);
        for (const auto& r : rows) {
            st.sumTree += r.costTree;
            st.sumSah += r.costSah;
            ++st.frames;
            if (r.frame % kBruteForceEveryFrames == 0) {
                nosp::spatial::RescoreRequest req;
                req.camera = nosp::neural::ReplayCamera(b, rc, r.frame);
                const nosp::spatial::RescoreResult brute = nosp::spatial::RescoreView(tris, b, req, bruteCfg, bruteScratch);
                if (brute.valid) {
                    st.sumTreeSampled += r.costTree;
                    st.sumOpt += brute.optCost;
                    ++st.bruteForceFrames;
                }
            }
            if (feed) {
                coord.OnScoredView(PoseOf(nosp::neural::ReplayCamera(b, rc, r.frame), poseId++), r.costTree,
                                   r.costSah);
                coord.Tick();
            }
        }
        return st;
    };

    // 1. healthy
    auto ctl = MakeController(a.good, sphere);
    if (!ctl) return 2;
    const PassStats healthy = pass(*ctl, true);
    const double baseline = coord.Monitor().Baseline();
    const bool falseAlarm = coord.RetrainsStarted() > 0;
    std::printf("healthy: %d frames, C/C_SAH %.5f, drift baseline %.5f%s\n", healthy.frames, healthy.Ratio(), baseline,
                falseAlarm ? " (FALSE ALARM: retrain started)" : "");

    // 2. injected regression
    fs::copy_file(a.bad, live, fs::copy_options::overwrite_existing, ec);
    if (ec) {
        std::fprintf(stderr, "nosp_retrain_e2e: cannot deploy %s: %s\n", a.bad.c_str(), ec.message().c_str());
        return 2;
    }
    nosp::neural::ModelHotReload reloader([](const fs::path& p) -> std::shared_ptr<nosp::neural::OnnxRuntimeBridge> {
        return nosp::neural::CreateModel1Bridge(p.string());
    });
    nosp::neural::HotReloadConfig hc;
    hc.modelPath = live;
    hc.pollIntervalMs = std::chrono::milliseconds(50);
    reloader.Start(hc);
    ctl = MakeController(live.string(), sphere);
    if (!ctl) return 2;
    PassStats injected;
    int injectedPasses = 0;
    while (coord.State() == RetrainState::Monitoring && coord.RetrainsStarted() == 0 && injectedPasses < 4) {
        const PassStats s = pass(*ctl, true);
        injected.sumTree += s.sumTree;
        injected.sumSah += s.sumSah;
        injected.frames += s.frames;
        injected.sumTreeSampled += s.sumTreeSampled;
        injected.sumOpt += s.sumOpt;
        injected.bruteForceFrames += s.bruteForceFrames;
        ++injectedPasses;
    }
    const bool triggered = coord.RetrainsStarted() > 0;
    std::printf("injected: %d pass(es), C/C_SAH %.5f, last window drift %.5f, retrain %s\n", injectedPasses,
                injected.Ratio(), coord.Monitor().LastDrift(), triggered ? "TRIGGERED" : "not triggered");
    if (!triggered) {
        reloader.Stop();
        return 4;
    }

    // Retrain (subprocesses) -- the frame thread would keep rendering; here we poll.
    const auto t0 = std::chrono::steady_clock::now();
    while (coord.State() != RetrainState::AwaitingSwap && coord.RetrainsFailed() == 0 &&
           std::chrono::steady_clock::now() - t0 < std::chrono::seconds(a.timeoutSec)) {
        coord.Tick();
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
    }
    const double retrainSec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    if (coord.State() != RetrainState::AwaitingSwap) {
        std::fprintf(stderr, "nosp_retrain_e2e: retrain did not complete (%s) after %.1f s\n",
                     coord.LastError().c_str(), retrainSec);
        reloader.Stop();
        return 3;
    }
    std::printf("retrain: shard %s, trainer done, model published in %.1f s\n", coord.LastShard().string().c_str(),
                retrainSec);

    // 3. hot reload + recovery
    for (int w = 0; w < 400 && !reloader.HasPendingReload(); ++w) {
        std::this_thread::sleep_for(std::chrono::milliseconds(25));
    }
    std::shared_ptr<nosp::neural::OnnxRuntimeBridge> bridge;
    const bool reloaded = reloader.CheckAndApplySwap(bridge) && bridge != nullptr;
    reloader.Stop();
    if (!reloaded) {
        std::fprintf(stderr, "nosp_retrain_e2e: the watcher did not validate the published model (%s)\n",
                     reloader.GetTelemetry().lastError.c_str());
        return 3;
    }
    ctl = MakeController(live.string(), sphere);
    if (!ctl) return 3;
    coord.NotifyModelSwapped();
    const PassStats recovered = pass(*ctl, false);
    const double recoveredDrift = recovered.Ratio() - 1.0;
    const double healthyDrift = healthy.Ratio() - 1.0;
    const bool ok = !falseAlarm && recoveredDrift <= healthyDrift + a.threshold;
    std::printf("recovered: C/C_SAH %.5f (drift %.5f vs healthy %.5f + threshold %.3f) -> %s\n", recovered.Ratio(),
                recoveredDrift, healthyDrift, a.threshold, ok ? "RECOVERED" : "NOT RECOVERED");

    // retrain-e2e-generalization (2026-10-17): the shard came from slow_orbit, so the
    // recovery above is in-distribution. Report the same three models on paths the
    // shard never saw (reported, never part of the exit code).
    std::printf("brute-force reference (slow_orbit, every %d frames, C/C_opt): healthy %.5f, injected %.5f, "
                "recovered %.5f\n", kBruteForceEveryFrames, healthy.BruteForceRatio(), injected.BruteForceRatio(),
                recovered.BruteForceRatio());
    std::string heldOutRows;
    for (const nosp::neural::ReplayPath p : { nosp::neural::ReplayPath::FastOrbit, nosp::neural::ReplayPath::Jitter }) {
        rc.path = p;
        auto g = MakeController(a.good, sphere);
        auto bd = MakeController(a.bad, sphere);
        if (!g || !bd) break;
        const PassStats sg = pass(*g, false), sb = pass(*bd, false), sr = pass(*ctl, false);
        const std::string name(nosp::neural::ReplayPathName(p));
        std::printf("held-out %s: healthy %.5f, injected %.5f, retrained %.5f\n", name.c_str(), sg.Ratio(),
                    sb.Ratio(), sr.Ratio());
        char row[256];
        std::snprintf(row, sizeof(row), "| %s (held out) | %.5f | %.5f | %.5f |\n", name.c_str(), sg.Ratio(), sb.Ratio(),
                      sr.Ratio());
        heldOutRows += row;
    }
    rc.path = nosp::neural::ReplayPath::SlowOrbit;

    if (!a.report.empty()) {
        std::ofstream md(a.report, std::ios::binary | std::ios::trunc);
        md << "# Online retraining end-to-end (nosp_retrain_e2e)\n\n"
           << "Bunny, runtime replay `slow_orbit`, " << a.frames << " frames per pass, " << a.rays << "^2 rays; "
           << "drift window " << a.window << ", threshold " << a.threshold << ", 2 consecutive windows; trainer "
           << a.trainer << " --epochs " << a.epochs << " on the collected shard (64^2 rays).\n\n"
           << "| phase | frames | mean C/C_SAH | note |\n|---|---:|---:|---|\n"
           << "| healthy (" << fs::path(a.good).filename().string() << ") | " << healthy.frames << " | "
           << healthy.Ratio() << " | baseline drift " << baseline << " |\n"
           << "| injected (" << fs::path(a.bad).filename().string() << ") | " << injected.frames << " | "
           << injected.Ratio() << " | retrain triggered after " << injectedPasses << " pass(es) |\n"
           << "| recovered (retrained) | " << recovered.frames << " | " << recovered.Ratio() << " | "
           << (ok ? "RECOVERED" : "NOT RECOVERED") << " |\n\n"
           << "Retrain wall time (datagen shard + trainer): " << retrainSec << " s. Shard: `"
           << coord.LastShard().filename().string() << "`.\n";
        md << "\n## Brute-force drift reference (slow_orbit; reported, not gated)\n\n"
           << "Every " << kBruteForceEveryFrames << " frames the live tree's cost is compared with that view's "
           << "root-plane oracle (`RescoreView`, same rays and cost weights).\n\n"
           << "| phase | sampled frames | C/C_opt |\n|---|---:|---:|\n"
           << "| healthy | " << healthy.bruteForceFrames << " | " << healthy.BruteForceRatio() << " |\n"
           << "| injected | " << injected.bruteForceFrames << " | " << injected.BruteForceRatio() << " |\n"
           << "| recovered | " << recovered.bruteForceFrames << " | " << recovered.BruteForceRatio() << " |\n";
        if (!heldOutRows.empty()) {
            md << "\n## Held-out paths (the shard came from slow_orbit; reported, not gated)\n\n"
               << "| path | healthy | injected | retrained |\n|---|---:|---:|---:|\n" << heldOutRows;
        }
    }
    return ok ? 0 : 4;
}
