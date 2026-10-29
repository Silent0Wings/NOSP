#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/HeadroomEvaluator.hpp"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>

// Vendored Raylib headers
#if defined(__GNUC__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wall"
#pragma GCC diagnostic ignored "-Wextra"
#pragma GCC diagnostic ignored "-Wmissing-field-initializers"
#endif
#include "raylib.h"
#include "raymath.h"
#if defined(__GNUC__)
#pragma GCC diagnostic pop
#endif

using nosp::spatial::DatasetFile;
using nosp::spatial::DatasetHeader;
using nosp::spatial::DatasetRecord;
using nosp::spatial::GroundTruthViewRecord;
using nosp::spatial::HeadroomEvaluator;
using nosp::spatial::HeadroomMetrics;
using nosp::spatial::PredictionRecord;

namespace {

/**
 * HeadroomEvaluatorDemo
 *
 * Shows the efficiency metrics of neural spatial split predictions. Both inputs
 * are required and are read from disk: the ground-truth views come from a
 * schema v2 .nospds dataset, the predictions from a headerless
 * "viewId,axis,offset" CSV. Views are joined by viewId; only views present in
 * both are shown. There is no fallback dataset.
 */

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr int kOffsetsPerAxis = 51;

constexpr int kExitUsage = 2;
constexpr int kExitIo = 3;

struct Options {
    std::string dataset;
    std::string predictions;
    int smokeFrames = -1;
};

struct DemoState {
    std::vector<GroundTruthViewRecord> gt;
    std::vector<PredictionRecord> preds; ///< index-aligned with gt
    HeadroomMetrics metrics;
    int currentViewIdx = 0;
    int focusAxis = 0; // 0: X, 1: Y, 2: Z
    float requiredEta = 0.85f;
    bool showHelp = true;

    int viewCount() const { return static_cast<int>(gt.size()); }
};

void PrintUsage(std::ostream& os) {
    os << "usage: nosp_headroom_evaluator_demo --dataset <path.nospds> --predictions <path.csv> [--smoke N]\n"
          "  --dataset      ground-truth dataset (schema v2 .nospds)\n"
          "  --predictions  HEADERLESS CSV, one 'viewId,axis,offset' row per evaluated view\n"
          "  --smoke N      run N frames, print SMOKE OK and exit\n"
          "Both --dataset and --predictions are required; the demo does not run without them.\n";
}

/// Returns true when the arguments are complete; otherwise sets error.
bool ParseArgs(int argc, char** argv, Options& opts, std::string& error) {
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        auto takeValue = [&](std::string& dst) -> bool {
            if (i + 1 >= argc) return false;
            dst = argv[++i];
            return !dst.empty();
        };
        if (arg == "--dataset") {
            if (!takeValue(opts.dataset)) { error = "--dataset needs a path"; return false; }
        } else if (arg == "--predictions") {
            if (!takeValue(opts.predictions)) { error = "--predictions needs a path"; return false; }
        } else if (arg == "--smoke") {
            std::string value;
            if (!takeValue(value)) { error = "--smoke needs a frame count"; return false; }
            opts.smokeFrames = std::atoi(value.c_str());
            if (opts.smokeFrames <= 0) { error = "--smoke needs a positive frame count"; return false; }
        } else {
            error = "unknown argument: " + arg;
            return false;
        }
    }
    if (opts.dataset.empty() || opts.predictions.empty()) {
        error = "--dataset and --predictions are both required";
        return false;
    }
    return true;
}

GroundTruthViewRecord ToGroundTruth(const DatasetRecord& record) {
    GroundTruthViewRecord gt;
    gt.viewId = record.pose.viewpointId;
    gt.sahCost = record.sahCost;
    gt.optCost = record.bestCost;
    gt.optAxis = static_cast<int>(record.bestAxis);
    gt.optOffset = record.bestT;
    std::copy_n(record.costVector, nosp::spatial::kCandidateCount, gt.candidateCosts.begin());
    return gt;
}

/// Loads both inputs and joins them by viewId into state.gt / state.preds.
/// Follows nosp_eval's join rules: a repeated dataset viewId takes its last
/// record, a repeated prediction viewId takes its last row. Returns false with
/// error set on any read, parse, range or join failure.
bool LoadViews(const Options& opts, DemoState& state, std::string& error) {
    DatasetHeader header{};
    std::vector<DatasetRecord> records;
    std::string readError;
    if (!DatasetFile::Read(opts.dataset, header, records, &readError)) {
        error = "dataset refused: " + readError + " (" + opts.dataset + ")";
        return false;
    }

    std::ifstream predFile(opts.predictions, std::ios::binary);
    if (!predFile.is_open()) {
        error = "cannot open predictions file: " + opts.predictions;
        return false;
    }
    std::ostringstream predText;
    predText << predFile.rdbuf();
    predFile.close();

    std::vector<PredictionRecord> predictions;
    try {
        predictions = HeadroomEvaluator::ParsePredictionsCsv(predText.str());
    } catch (const std::exception& e) {
        error = std::string("predictions CSV parse failure (") + opts.predictions + "): " + e.what();
        return false;
    } catch (...) {
        error = "predictions CSV parse failure (" + opts.predictions + "): unknown error";
        return false;
    }

    std::unordered_map<std::uint32_t, PredictionRecord> predById;
    for (const auto& pred : predictions) {
        if (pred.axis < 0 || pred.axis > 2 || !std::isfinite(pred.offset) ||
            pred.offset < 0.0f || pred.offset > 1.0f) {
            error = "prediction out of range for viewId " + std::to_string(pred.viewId) +
                    " (axis must be 0..2, offset within [0,1])";
            return false;
        }
        predById[pred.viewId] = pred;
    }

    std::unordered_map<std::uint32_t, std::size_t> lastIndexById;
    for (std::size_t i = 0; i < records.size(); ++i) {
        lastIndexById[records[i].pose.viewpointId] = i;
    }

    std::size_t unmatchedDataset = 0;
    for (std::size_t i = 0; i < records.size(); ++i) {
        const std::uint32_t viewId = records[i].pose.viewpointId;
        if (lastIndexById[viewId] != i) continue;
        const auto it = predById.find(viewId);
        if (it == predById.end()) {
            ++unmatchedDataset;
            continue;
        }
        state.gt.push_back(ToGroundTruth(records[i]));
        state.preds.push_back(it->second);
    }
    const std::size_t unmatchedPred = predById.size() - state.preds.size();

    if (state.gt.empty()) {
        error = "no predicted viewId matches a dataset record (the CSV must use the dataset's viewIds)";
        return false;
    }

    std::cout << "nosp_headroom_evaluator_demo: " << state.gt.size() << " matched view(s); "
              << unmatchedPred << " prediction(s) without a dataset record; "
              << unmatchedDataset << " dataset view(s) without a prediction\n"
              << "nosp_headroom_evaluator_demo: fingerprint binding is not checked here; "
                 "use nosp_eval for a gate-grade result\n";
    return true;
}

void ComputeMetrics(DemoState& state) {
    HeadroomEvaluator eval(state.requiredEta);
    eval.SetGroundTruth(state.gt);
    state.metrics = eval.Evaluate(state.preds);
}

void DrawPlot(const DemoState& state) {
    const int px = 50;
    const int py = 450;
    const int pw = 600;
    const int ph = 220;

    DrawRectangle(px - 10, py - 10, pw + 20, ph + 40, Color{ 20, 20, 25, 200 });
    DrawRectangleLines(px - 10, py - 10, pw + 20, ph + 40, Color{ 100, 100, 120, 255 });

    const auto& gt = state.gt[state.currentViewIdx];
    const auto& pred = state.preds[state.currentViewIdx];

    const char* axisLabels[] = { "Axis X", "Axis Y", "Axis Z" };
    DrawText(axisLabels[state.focusAxis], px, py - 30, 20, GOLD);

    // Draw Y axis (Cost)
    DrawLine(px, py, px, py + ph, GRAY);
    DrawText("Cost", px - 40, py - 10, 15, GRAY);

    // Draw X axis (t)
    DrawLine(px, py + ph, px + pw, py + ph, GRAY);
    DrawText("t [0,1]", px + pw - 40, py + ph + 10, 15, GRAY);

    // Find max cost for scaling
    float maxCost = gt.sahCost;
    for (int k = 0; k < kOffsetsPerAxis; ++k) {
        maxCost = std::max(maxCost, gt.candidateCosts[state.focusAxis * kOffsetsPerAxis + k]);
    }
    maxCost *= 1.1f;

    auto ToScreen = [&](float t, float cost) -> Vector2 {
        return {
            px + t * pw,
            py + ph - (cost / maxCost) * ph
        };
    };

    // Plot cost curve for focused axis
    for (int k = 0; k < kOffsetsPerAxis - 1; ++k) {
        float t0 = static_cast<float>(k) / (kOffsetsPerAxis - 1);
        float t1 = static_cast<float>(k + 1) / (kOffsetsPerAxis - 1);
        float c0 = gt.candidateCosts[state.focusAxis * kOffsetsPerAxis + k];
        float c1 = gt.candidateCosts[state.focusAxis * kOffsetsPerAxis + k + 1];
        DrawLineV(ToScreen(t0, c0), ToScreen(t1, c1), SKYBLUE);
    }

    // Mark C_SAH
    Vector2 sahStart = ToScreen(0.0f, gt.sahCost);
    Vector2 sahEnd = ToScreen(1.0f, gt.sahCost);
    DrawLineV(sahStart, sahEnd, RED);
    DrawText("C_SAH", px + pw + 5, static_cast<int>(sahStart.y) - 10, 15, RED);

    // Mark C_opt (if on this axis)
    if (gt.optAxis == state.focusAxis) {
        Vector2 optPos = ToScreen(gt.optOffset, gt.optCost);
        DrawCircleV(optPos, 5, GREEN);
        DrawText("C_opt", static_cast<int>(optPos.x) - 20, static_cast<int>(optPos.y) + 10, 15, GREEN);
    }

    // Mark C_pred (if on this axis)
    if (pred.axis == state.focusAxis) {
        float predCost = HeadroomEvaluator::LookupCandidateCost(gt.candidateCosts, pred.axis, pred.offset);
        Vector2 predPos = ToScreen(pred.offset, predCost);
        DrawCircleV(predPos, 5, ORANGE);
        DrawText("C_pred", static_cast<int>(predPos.x) - 20, static_cast<int>(predPos.y) - 25, 15, ORANGE);
    }
}

void DrawHUD(const DemoState& state) {
    const int px = 700;
    const int py = 50;
    const int pw = 530;
    const int ph = 620;

    DrawRectangle(px, py, pw, ph, Color{ 0, 0, 0, 160 });
    DrawRectangleLines(px, py, pw, ph, Color{ 70, 80, 100, 255 });

    DrawText("Headroom Evaluation Metrics", px + 20, py + 20, 24, GOLD);

    char buf[256];
    const auto& m = state.metrics;

    int ty = py + 70;
    auto AddLine = [&](const char* label, const char* val, Color color = RAYWHITE) {
        DrawText(label, px + 20, ty, 20, LIGHTGRAY);
        DrawText(val, px + 300, ty, 20, color);
        ty += 35;
    };

    std::snprintf(buf, sizeof(buf), "%zu", m.totalViews);
    AddLine("Total Views:", buf);

    std::snprintf(buf, sizeof(buf), "%.3f", m.meanEta);
    AddLine("Mean Eta:", buf, m.meanEta >= state.requiredEta ? LIME : ORANGE);

    std::snprintf(buf, sizeof(buf), "%.3f", m.medianEta);
    AddLine("Median Eta:", buf);

    std::snprintf(buf, sizeof(buf), "%.3f / %.3f", m.p10Eta, m.p90Eta);
    AddLine("P10 / P90 Eta:", buf);

    std::snprintf(buf, sizeof(buf), "%zu (%.1f%%)", m.regressionCount, m.regressionPct);
    AddLine("Regressions:", buf, m.regressionCount > 0 ? RED : LIME);

    std::snprintf(buf, sizeof(buf), "%.1f%%", m.meanCostReductionPct);
    AddLine("Avg Cost Reduction:", buf);

    ty += 20;
    DrawLine(px + 20, ty, px + pw - 20, ty, GRAY);
    ty += 30;

    DrawText("M2 EXIT GATE", px + 20, ty, 22, SKYBLUE);
    if (m.passesGate) {
        DrawRectangle(px + 300, ty - 5, 120, 35, LIME);
        DrawText("PASS", px + 335, ty + 2, 22, BLACK);
    } else {
        DrawRectangle(px + 300, ty - 5, 120, 35, RED);
        DrawText("FAIL", px + 338, ty + 2, 22, RAYWHITE);
    }

    ty += 60;
    DrawText("Current View Detail", px + 20, ty, 22, GOLD);
    ty += 40;

    const auto& gt = state.gt[state.currentViewIdx];
    const auto& pred = state.preds[state.currentViewIdx];
    float predCost = HeadroomEvaluator::LookupCandidateCost(gt.candidateCosts, pred.axis, pred.offset);
    float eta = HeadroomEvaluator::ComputeEta(gt.sahCost, gt.optCost, predCost);

    std::snprintf(buf, sizeof(buf), "%u / %d", gt.viewId, state.viewCount());
    AddLine("View ID:", buf);

    std::snprintf(buf, sizeof(buf), "%.3f (Axis %d, t=%.2f)", eta, pred.axis, pred.offset);
    AddLine("View Eta:", buf, eta >= 0.0f ? LIME : RED);

    std::snprintf(buf, sizeof(buf), "%.2f", gt.sahCost);
    AddLine("C_SAH:", buf, RED);

    std::snprintf(buf, sizeof(buf), "%.2f (Axis %d, t=%.2f)", gt.optCost, gt.optAxis, gt.optOffset);
    AddLine("C_opt:", buf, GREEN);

    std::snprintf(buf, sizeof(buf), "%.2f", predCost);
    AddLine("C_pred:", buf, ORANGE);
}

void DrawHelp(bool show) {
    if (!show) return;
    const int py = kScreenH - 180;
    DrawRectangle(20, py, 400, 160, Color{ 0, 0, 0, 180 });
    DrawRectangleLines(20, py, 400, 160, Color{ 70, 80, 100, 255 });

    DrawText("CONTROLS", 30, py + 10, 18, GOLD);
    DrawText("SPACE      Next View", 30, py + 40, 16, RAYWHITE);
    DrawText("TAB        Cycle Axis Plot", 30, py + 60, 16, RAYWHITE);
    DrawText("H          Toggle Help", 30, py + 80, 16, RAYWHITE);
    DrawText("ESC        Quit", 30, py + 100, 16, RAYWHITE);
}

} // namespace

int main(int argc, char** argv) {
    Options opts;
    std::string error;
    if (!ParseArgs(argc, argv, opts, error)) {
        std::cerr << "nosp_headroom_evaluator_demo: " << error << "\n";
        PrintUsage(std::cerr);
        return kExitUsage;
    }

    DemoState state;
    if (!LoadViews(opts, state, error)) {
        std::cerr << "nosp_headroom_evaluator_demo: " << error << "\n";
        return kExitIo;
    }
    ComputeMetrics(state);

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP Headroom Evaluator Demo");
    SetTargetFPS(60);

    int frameCount = 0;
    while (!WindowShouldClose()) {
        if (IsKeyPressed(KEY_SPACE)) {
            state.currentViewIdx = (state.currentViewIdx + 1) % state.viewCount();
        }
        if (IsKeyPressed(KEY_TAB)) {
            state.focusAxis = (state.focusAxis + 1) % 3;
        }
        if (IsKeyPressed(KEY_H)) state.showHelp = !state.showHelp;
        if (IsKeyPressed(KEY_ESCAPE)) break;

        BeginDrawing();
        ClearBackground(Color{ 30, 35, 45, 255 });

        // Draw some background "smoke" decoration
        for (int i = 0; i < 5; ++i) {
            float t = (float)GetTime() * 0.5f + (float)i;
            DrawCircleGradient(
                Vector2{ kScreenW/2.0f + std::sin(t)*300.0f,
                         kScreenH/2.0f + std::cos(t*0.7f)*200.0f },
                200.0f,
                Color{ 50, 60, 80, 40 },
                Color{ 0, 0, 0, 0 }
            );
        }

        DrawPlot(state);
        DrawHUD(state);
        DrawHelp(state.showHelp);

        EndDrawing();

        if (opts.smokeFrames > 0 && ++frameCount >= opts.smokeFrames) break;
    }

    CloseWindow();
    if (opts.smokeFrames > 0) std::printf("SMOKE OK\n");
    return 0;
}
