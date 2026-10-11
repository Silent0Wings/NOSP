#include "nosp/spatial/HeadroomEvaluator.hpp"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <random>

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

using nosp::spatial::HeadroomEvaluator;
using nosp::spatial::HeadroomMetrics;
using nosp::spatial::PredictionRecord;
using nosp::spatial::GroundTruthViewRecord;

namespace {

/**
 * HeadroomEvaluatorDemo (Synthetic Data Mode)
 * 
 * Demonstrates the efficiency metrics of neural spatial split predictions.
 * Data is synthesized using a deterministic fixed-seed family of 32 views
 * with smooth cost curves per axis to simulate realistic split-plane searches.
 */

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr int kViewCount = 32;
constexpr int kOffsetsPerAxis = 51;

struct DemoState {
    std::vector<GroundTruthViewRecord> gt;
    std::vector<PredictionRecord> preds;
    HeadroomMetrics metrics;
    int currentViewIdx = 0;
    int focusAxis = 0; // 0: X, 1: Y, 2: Z
    float requiredEta = 0.85f;
    uint32_t seed = 42;
    bool showHelp = true;
};

/// Synthesize a deterministic family of views with smooth cost curves.
void SynthesizeData(DemoState& state) {
    state.gt.clear();
    state.gt.reserve(kViewCount);
    std::mt19937 gen(state.seed);
    std::uniform_real_distribution<float> dist01(0.0f, 1.0f);
    
    for (int i = 0; i < kViewCount; ++i) {
        GroundTruthViewRecord r;
        r.viewId = static_cast<uint32_t>(i);
        
        // Base SAH cost between 80 and 120
        r.sahCost = 80.0f + 40.0f * dist01(gen);
        
        // Each axis has a smooth "bowl" cost curve: C(t) = C_opt + k*(t - t_opt)^2
        float globalOptCost = r.sahCost;
        int globalOptAxis = 0;
        float globalOptOffset = 0.5f;

        for (int axis = 0; axis < 3; ++axis) {
            float axisOptOffset = 0.2f + 0.6f * dist01(gen);
            float axisMinCost = r.sahCost * (0.5f + 0.3f * dist01(gen));
            float curvature = 100.0f + 200.0f * dist01(gen);
            
            for (int k = 0; k < kOffsetsPerAxis; ++k) {
                float t = static_cast<float>(k) / (kOffsetsPerAxis - 1);
                float cost = axisMinCost + curvature * std::pow(t - axisOptOffset, 2.0f);
                // Clamp to SAH to avoid weirdly high costs in demo
                r.candidateCosts[axis * kOffsetsPerAxis + k] = std::min(cost, r.sahCost * 1.5f);
                
                if (cost < globalOptCost) {
                    globalOptCost = cost;
                    globalOptAxis = axis;
                    globalOptOffset = t;
                }
            }
        }
        
        r.optCost = globalOptCost;
        r.optAxis = globalOptAxis;
        r.optOffset = globalOptOffset;
        state.gt.push_back(r);
    }
}

void UpdatePredictions(DemoState& state) {
    state.preds.clear();
    state.preds.reserve(kViewCount);
    std::mt19937 gen(state.seed + 1);
    std::uniform_real_distribution<float> jitter(-0.05f, 0.05f);
    std::uniform_real_distribution<float> failChance(0.0f, 1.0f);

    for (int i = 0; i < kViewCount; ++i) {
        PredictionRecord p;
        p.viewId = static_cast<uint32_t>(i);
        
        // Most predictions are near optimal, but some are jittered or fail.
        if (failChance(gen) < 0.15f) {
            // "Regression" or poor model choice
            p.axis = (state.gt[i].optAxis + 1) % 3;
            p.offset = 0.5f + jitter(gen);
        } else {
            p.axis = state.gt[i].optAxis;
            p.offset = std::clamp(state.gt[i].optOffset + jitter(gen), 0.0f, 1.0f);
        }
        state.preds.push_back(p);
    }
    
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

    std::snprintf(buf, sizeof(buf), "%u / %d", gt.viewId, kViewCount);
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
    DrawText("R          Re-seed (Jitter)", 30, py + 80, 16, RAYWHITE);
    DrawText("H          Toggle Help", 30, py + 100, 16, RAYWHITE);
    DrawText("ESC        Quit", 30, py + 120, 16, RAYWHITE);
}

} // namespace

int main(int argc, char** argv) {
    int smokeFrames = -1;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--smoke") == 0 && i + 1 < argc) {
            smokeFrames = std::atoi(argv[++i]);
        }
    }

    DemoState state;
    SynthesizeData(state);
    UpdatePredictions(state);

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP Headroom Evaluator Demo");
    SetTargetFPS(60);

    int frameCount = 0;
    while (!WindowShouldClose()) {
        if (IsKeyPressed(KEY_SPACE)) {
            state.currentViewIdx = (state.currentViewIdx + 1) % kViewCount;
        }
        if (IsKeyPressed(KEY_TAB)) {
            state.focusAxis = (state.focusAxis + 1) % 3;
        }
        if (IsKeyPressed(KEY_R)) {
            state.seed += 123;
            SynthesizeData(state);
            UpdatePredictions(state);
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

        if (smokeFrames > 0 && ++frameCount >= smokeFrames) break;
    }

    CloseWindow();
    if (smokeFrames > 0) std::printf("SMOKE OK\n");
    return 0;
}
