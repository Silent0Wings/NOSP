// online-retraining-trigger, plan Stage 2 Items 1-3: RetrainCoordinator's state
// machine with FAKE children (this executable re-run as `--fake-datagen` /
// `--fake-trainer`), so the cycle is deterministic and needs no Python:
//   * a stable stream never leaves Monitoring;
//   * a step regression runs Labeling -> Training -> AwaitingSwap, publishes the
//     trainer's output over the watched model path, and NotifyModelSwapped
//     re-baselines the monitor;
//   * a failing trainer (exit 5) is counted, the old model file is untouched;
//   * views arriving during a retrain are ignored.

#include "nosp/neural/RetrainCoordinator.hpp"

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <thread>

using nosp::neural::DriftConfig;
using nosp::neural::RetrainCommands;
using nosp::neural::RetrainCoordinator;
using nosp::neural::RetrainState;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

std::string ArgAfter(int argc, char** argv, const char* flag) {
    for (int i = 1; i + 1 < argc; ++i) {
        if (std::strcmp(argv[i], flag) == 0) return argv[i + 1];
    }
    return {};
}

std::string ReadText(const std::filesystem::path& p) {
    std::ifstream in(p, std::ios::binary);
    return { std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>() };
}

nosp::camera::OrbitPose Pose(int i) {
    nosp::camera::OrbitPose p{};
    p.index = i;
    p.position = { 1.0f + 0.01f * static_cast<float>(i), 0.5f, 1.0f };
    p.target = { 0.0f, 0.0f, 0.0f };
    p.up = { 0.0f, 1.0f, 0.0f };
    p.radius = 1.5f;
    p.camera.position = p.position;
    p.camera.target = p.target;
    p.camera.up = p.up;
    p.camera.fovy = 45.0f;
    p.camera.projection = 0;
    return p;
}

/// Feed `windows` windows of `w` views at predicted = opt * (1 + ratio).
void Feed(RetrainCoordinator& rc, int windows, int w, double ratio, int& poseId) {
    for (int i = 0; i < windows * w; ++i) {
        const double opt = 100.0 + static_cast<double>(i % 7);
        rc.OnScoredView(Pose(poseId++), opt * (1.0 + ratio), opt);
    }
}

bool TickUntil(RetrainCoordinator& rc, RetrainState target, int timeoutMs) {
    for (int t = 0; t < timeoutMs; t += 5) {
        rc.Tick();
        if (rc.State() == target) return true;
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    return rc.State() == target;
}

} // namespace

int main(int argc, char** argv) {
    // Fake children.
    if (argc > 1 && std::strcmp(argv[1], "--fake-datagen") == 0) {
        std::ofstream(ArgAfter(argc, argv, "--out"), std::ios::binary) << "shard from " << ArgAfter(argc, argv, "--poses");
        return 0;
    }
    if (argc > 1 && std::strcmp(argv[1], "--fake-trainer") == 0) {
        const int code = std::atoi(ArgAfter(argc, argv, "--exit").c_str());
        if (code != 0) return code;
        std::ofstream(ArgAfter(argc, argv, "--out-onnx"), std::ios::binary)
            << "model trained on " << ArgAfter(argc, argv, "--dataset");
        return 0;
    }

    const std::filesystem::path self = std::filesystem::absolute(argv[0]);
    std::error_code ec;
    const std::filesystem::path dir = std::filesystem::temp_directory_path() / "nosp_retrain_coordinator";
    std::filesystem::remove_all(dir, ec);
    std::filesystem::create_directories(dir, ec);
    const std::filesystem::path model = dir / "live_model.onnx";
    std::ofstream(model, std::ios::binary) << "original model";

    DriftConfig drift;
    drift.window = 16;
    drift.threshold = 0.05;
    drift.consecutive = 2;
    drift.cooldownWindows = 2;
    auto commands = [&](const char* exitCode) {
        RetrainCommands c;
        c.datagenExe = self;
        c.datagenPrefix = { "--fake-datagen" };
        c.trainerExe = self;
        c.trainerPrefix = { "--fake-trainer", "--exit", exitCode };
        c.workDir = dir / "work";
        c.modelPath = model;
        c.rays = 16;
        return c;
    };

    // 1. Stable: no retrain.
    {
        RetrainCoordinator rc(drift, commands("0"), 64);
        int id = 0;
        Feed(rc, 10, 16, 0.02, id);
        rc.Tick();
        CHECK(rc.State() == RetrainState::Monitoring && rc.RetrainsStarted() == 0);
        std::printf("stable: 10 windows at +2 %%, no retrain (PASS)\n");
    }

    // 2. Regression -> full cycle -> published -> rebaselined.
    {
        RetrainCoordinator rc(drift, commands("0"), 64);
        int id = 0;
        Feed(rc, 3, 16, 0.02, id);  // baseline
        Feed(rc, 2, 16, 0.20, id);  // two regressed windows -> trigger
        rc.Tick();
        CHECK(rc.RetrainsStarted() == 1);
        CHECK(rc.State() == RetrainState::Labeling || rc.State() == RetrainState::Training);
        Feed(rc, 4, 16, 0.20, id);  // ignored while retraining
        CHECK(TickUntil(rc, RetrainState::AwaitingSwap, 20000));
        CHECK(rc.RetrainsSucceeded() == 1 && rc.RetrainsFailed() == 0);
        const std::string published = ReadText(model);
        CHECK(published.find("model trained on") != std::string::npos);
        CHECK(published.find(rc.LastShard().string()) != std::string::npos);
        CHECK(ReadText(rc.LastShard()).find("shard_0.poses.csv") != std::string::npos);
        rc.NotifyModelSwapped();
        CHECK(rc.State() == RetrainState::Monitoring && !rc.Monitor().HasBaseline());
        Feed(rc, 4, 16, 0.01, id);  // the recovered model sets the new baseline
        rc.Tick();
        CHECK(rc.Monitor().HasBaseline() && rc.RetrainsStarted() == 1);
        std::printf("cycle: trigger -> fake datagen -> fake trainer -> model published over the watched path -> "
                    "rebaselined at %.4f; views during the retrain ignored (PASS)\n", rc.Monitor().Baseline());
    }

    // 3. Failing trainer: counted, old model untouched, back to Monitoring.
    {
        std::ofstream(model, std::ios::binary | std::ios::trunc) << "original model";
        RetrainCoordinator rc(drift, commands("5"), 64);
        int id = 0;
        Feed(rc, 3, 16, 0.02, id);
        Feed(rc, 2, 16, 0.20, id);
        rc.Tick();
        for (int t = 0; t < 20000 && rc.RetrainsFailed() == 0; t += 5) {
            rc.Tick();
            std::this_thread::sleep_for(std::chrono::milliseconds(5));
        }
        CHECK(rc.RetrainsFailed() == 1 && rc.RetrainsSucceeded() == 0);
        CHECK(rc.State() == RetrainState::Monitoring);
        CHECK(rc.LastError() == "trainer exited 5");
        CHECK(ReadText(model) == "original model");
        std::printf("trainer-fail: exit 5 counted (\"%s\"), old model kept, back to Monitoring (PASS)\n",
                    rc.LastError().c_str());
    }

    std::filesystem::remove_all(dir, ec);
    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
