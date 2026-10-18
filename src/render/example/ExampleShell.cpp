// ExampleShell -- see include/nosp/render/example/ExampleShell.hpp.
//
// Order of operations that the CLI contract depends on:
//   1. parse the flags (a bad value exits 3 before anything else happens),
//   2. resolve and load the mesh (a bad mesh exits 2 with NO window and NO
//      synthetic fallback),
//   3. validate the model-dependent values (unknown level / start-step past the
//      end exit 3),
//   4. only then create a window (or, for --verify, never create one).

#include "nosp/render/example/ExampleShell.hpp"

#include "nosp/render/example/InvariantPanel.hpp"
#include "nosp/render/example/NarrationPanel.hpp"
#include "nosp/render/example/PipelineStrip.hpp"
#include "nosp/render/example/SceneDraw.hpp"

#include "raylib.h"
#include "rlgl.h" // rlDrawRenderBatchActive: flush the batched frame before reading pixels

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <span>
#include <string>
#include <system_error>
#include <vector>

namespace nosp::render::example {

namespace {

// ---------------------------------------------------------------------------
// Flags
// ---------------------------------------------------------------------------

bool ParseDoubleValue(const char* text, double& out) noexcept {
    if (text == nullptr || *text == '\0') return false;
    char* end = nullptr;
    const double value = std::strtod(text, &end);
    if (end == text || end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

bool ParseUnsignedValue(const char* text, unsigned long long& out) noexcept {
    if (text == nullptr || *text == '\0') return false;
    if (text[0] == '-') return false; // strtoull would wrap a negative value
    char* end = nullptr;
    const unsigned long long value = std::strtoull(text, &end, 10);
    if (end == text || end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

// ---------------------------------------------------------------------------
// Snapshot writing
// ---------------------------------------------------------------------------

void WriteJsonString(std::ostream& os, std::string_view text) {
    os << '"';
    for (const char raw : text) {
        const unsigned char c = static_cast<unsigned char>(raw);
        switch (c) {
            case '"': os << "\\\""; break;
            case '\\': os << "\\\\"; break;
            case '\b': os << "\\b"; break;
            case '\f': os << "\\f"; break;
            case '\n': os << "\\n"; break;
            case '\r': os << "\\r"; break;
            case '\t': os << "\\t"; break;
            default:
                if (c < 0x20) {
                    char escape[8];
                    std::snprintf(escape, sizeof(escape), "\\u%04x", static_cast<unsigned>(c));
                    os << escape;
                } else {
                    os << raw;
                }
                break;
        }
    }
    os << '"';
}

std::string FormatDouble(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return buffer;
}

/// The snapshot envelope. Deterministic by construction: fixed key order, no
/// timestamp, no pointer, no unordered iteration and a fixed float format, so
/// the same step serialises byte-identically across runs.
void WriteSnapshotJson(std::ostream& os, const ExampleShellConfig& config,
                       const IStepModel& model, const StepPlayer& player,
                       const NarrationSink& narration, const InvariantRegistry& invariants) {
    const StepInfo info = model.Describe(player.Level(), player.StepIndex());

    os << "{\n";
    os << "  \"schema\": \"nosp.example.snapshot\",\n";
    os << "  \"version\": 1,\n";
    os << "  \"example\": ";
    WriteJsonString(os, config.exampleId);
    os << ",\n";
    os << "  \"step\": " << player.StepIndex() << ",\n";
    os << "  \"step_count\": " << player.StepCount() << ",\n";
    os << "  \"level\": " << player.Level() << ",\n";
    os << "  \"level_name\": ";
    WriteJsonString(os, model.LevelName(player.Level()));
    os << ",\n";
    os << "  \"stage\": ";
    WriteJsonString(os, info.stage);
    os << ",\n";
    os << "  \"function\": ";
    WriteJsonString(os, info.function);
    os << ",\n";
    os << "  \"delay_ms\": " << FormatDouble(player.DelayMs()) << ",\n";
    os << "  \"paused\": " << (player.Paused() ? "true" : "false") << ",\n";
    os << "  \"failed_step\": ";
    if (player.FailedStep() == StepPlayer::kNoStep) {
        os << "null";
    } else {
        os << player.FailedStep();
    }
    os << ",\n";
    os << "  \"model\": ";
    model.WriteSnapshotJson(os);
    os << ",\n";
    os << "  \"narration\": ";
    narration.WriteJsonArray(os);
    os << ",\n";
    os << "  \"invariants\": [";
    for (std::size_t i = 0; i < invariants.ResultCount(); ++i) {
        const InvariantResult& result = invariants.Result(i);
        os << (i == 0 ? "\n    { " : ",\n    { ");
        os << "\"name\": ";
        WriteJsonString(os, result.name);
        os << ", \"ok\": " << (result.ok() ? "true" : "false") << ", \"status\": ";
        WriteJsonString(os, result.status == CheckStatus::Pass
                                 ? "pass"
                                 : (result.status == CheckStatus::Fail ? "fail" : "n/a"));
        os << ", \"detail\": ";
        WriteJsonString(os, result.detail);
        os << ", \"step\": " << result.step << " }";
    }
    os << (invariants.ResultCount() == 0 ? "]\n}\n" : "\n  ]\n}\n");
}

struct ShellRuntime {
    const ExampleShellConfig* config = nullptr;
    const ExampleShell::Options* options = nullptr;
    IStepModel* model = nullptr;
    IStepView* view = nullptr;
    StepPlayer* player = nullptr;
    InvariantRegistry* invariants = nullptr;
    NarrationSink* narration = nullptr;
    std::ostream* out = nullptr;
    std::ostream* err = nullptr;
    /// TAB toggles the side panels so the 3D scene can be seen unobstructed.
    mutable bool hidePanels = false;
    /// The shell-owned HUD layout, recomputed on resize and on the TAB toggle and
    /// delivered to the view through `IStepView::OnLayout`. The per-frame draw
    /// path reads it and never recomputes it.
    mutable HudLayout hudLayout{};
};

bool WriteSnapshot(const ShellRuntime& rt, std::string& jsonPath, std::string& pngPath) {
    if (rt.options->snapshotDir.empty()) return false;

    std::error_code ec;
    std::filesystem::create_directories(rt.options->snapshotDir, ec);
    if (ec) {
        *rt.err << rt.config->exampleId << ": cannot create snapshot directory '"
                << rt.options->snapshotDir << "': " << ec.message() << "\n";
        return false;
    }

    const std::string base = rt.options->snapshotDir + "/" + rt.config->exampleId + "_step" +
                             std::to_string(rt.player->StepIndex());
    jsonPath = base + ".json";
    pngPath = base + ".png";

    std::ofstream json(jsonPath, std::ios::binary | std::ios::trunc);
    if (!json) {
        *rt.err << rt.config->exampleId << ": cannot write snapshot '" << jsonPath << "'\n";
        return false;
    }
    WriteSnapshotJson(json, *rt.config, *rt.model, *rt.player, *rt.narration, *rt.invariants);
    json.flush();
    json.close();

    // Report where the snapshot went on stdout rather than in the panel footer:
    // the footer is part of the rendered frame, and a footer that names the output
    // directory would make two captures of the same step in different directories
    // differ in pixels for a reason that has nothing to do with the simulation.
    *rt.out << rt.config->exampleId << ": wrote snapshot " << jsonPath;
    if (IsWindowReady()) *rt.out << " (+ .png)";
    *rt.out << "\n";
    rt.out->flush();

    if (IsWindowReady()) {
        // Inside the frame, before EndDrawing swaps buffers: the screenshot must
        // read the framebuffer that was just drawn. Every `Draw*` call is still
        // queued in rlgl's render batch at this point and `TakeScreenshot` does a
        // raw `glReadPixels`, so the batch has to be flushed first or the PNG
        // would contain only the cleared background.
        rlDrawRenderBatchActive();
        TakeScreenshot(pngPath.c_str());
    }
    return true;
}

// ---------------------------------------------------------------------------
// Panels
// ---------------------------------------------------------------------------

// "level i/N 'name'" for the level shown in the status line and the key hint.
// Levels are 1-based on screen; the CLI (--step-level) stays 0-based.
std::string LevelLabel(const IStepModel& model, std::uint32_t level, std::uint32_t levelCount) {
    const std::string_view name = model.LevelName(level);
    char text[160];
    std::snprintf(text, sizeof(text), "level %u/%u '%.*s'", level + 1u, levelCount,
                  static_cast<int>(name.size()), name.data());
    return text;
}

// Text width with a dark backing box, so HUD text stays readable over the 3D
// scene (pose spheres used to show through the status line).
void DrawBackedText(const char* text, int x, int y, int size, Color color) {
    const int w = MeasureText(text, size);
    DrawRectangle(x - 4, y - 3, w + 8, size + 6, Color{ 14, 16, 22, 200 });
    DrawText(text, x, y, size, color);
}

void DrawHelpOverlay(const ShellRuntime& rt, int width, int height, float scale) {
    const std::uint32_t levelCount = std::max<std::uint32_t>(1u, rt.player->LevelCount());
    std::string levels = "levels:";
    for (std::uint32_t i = 0; i < levelCount; ++i) {
        const std::string_view name = rt.model->LevelName(i);
        levels += "  " + std::to_string(i + 1u) + " '" + std::string(name) + "'";
    }
    const char* lines[] = {
        "Space pause/resume        N or -> step forward        B or <- step back",
        "-  slower (double the delay)        +  faster (halve the delay; 0 ms = instant)",
        "] next level        [ previous level        Home replay level        End jump to last step",
        levels.c_str(),
        "S snapshot (with --snapshot-dir)        F11 fullscreen        H toggle this help",
        "TAB hide side panels        ESC quit",
    };

    float textWidth = static_cast<float>(MeasureText(rt.config->title, 13));
    for (const char* line : lines) {
        textWidth = std::max(textWidth, static_cast<float>(MeasureText(line, 13)));
    }
    // Centred over the scene: the card is modal while H is on, and centring it
    // keeps it off the examples' bottom-centre readouts (it used to sit on the
    // bottom edge and cut them in half).
    const float panelWidth = std::min(textWidth + 24.0f, static_cast<float>(width) - 16.0f);
    const float panelHeight = 28.0f + 18.0f * static_cast<float>(std::size(lines)) + 30.0f;
    const Rectangle area{ (static_cast<float>(width) - panelWidth) * 0.5f,
                          (static_cast<float>(height) - panelHeight) * 0.5f, panelWidth,
                          panelHeight };
    DrawRectangleRec(area, Color{ 14, 16, 22, 245 });
    DrawRectangleLinesEx(area, 1.0f, Color{ 90, 100, 120, 255 });

    DrawText("keys", static_cast<int>(area.x + 10.0f), static_cast<int>(area.y + 8.0f), 15,
             Color{ 150, 200, 255, 255 });
    BeginHudScissor(area.x, area.y, area.width, area.height, scale);
    float y = area.y + 28.0f;
    for (const char* line : lines) {
        DrawText(line, static_cast<int>(area.x + 12.0f), static_cast<int>(y), 13,
                 Color{ 214, 220, 232, 255 });
        y += 18.0f;
    }
    DrawText(rt.config->title, static_cast<int>(area.x + 12.0f), static_cast<int>(y + 8.0f), 13,
             Color{ 140, 146, 160, 255 });
    EndScissorMode();
}

// True when rlgl's accumulated 2D transform is back to identity: every
// HudScaleScope / rlPushMatrix since BeginDrawing has been balanced.
bool HudTransformRestored() {
    const Matrix m = rlGetMatrixTransform();
    const float actual[16] = { m.m0, m.m1, m.m2,  m.m3,  m.m4,  m.m5,  m.m6,  m.m7,
                               m.m8, m.m9, m.m10, m.m11, m.m12, m.m13, m.m14, m.m15 };
    for (int i = 0; i < 16; ++i) {
        const float identity = (i % 5 == 0) ? 1.0f : 0.0f;
        if (actual[i] != identity) return false;
    }
    return true;
}

void DrawShellHud(const ShellRuntime& rt, bool showHelp) {
    if (!IsWindowReady()) return;

    const StepInfo info = rt.model->Describe(rt.player->Level(), rt.player->StepIndex());

    // The shell draws from the layout it computed on resize/TAB. The fallback
    // only matters if DrawShellHud is somehow reached before the layout is set.
    HudLayout layout = rt.hudLayout;
    if (layout.width <= 0.0f) {
        layout = ComputeScaledHudLayout(static_cast<float>(GetScreenWidth()),
                                        static_cast<float>(GetScreenHeight()), rt.hidePanels);
    }

    // Everything below is in logical pixels; the scope maps them onto the
    // window, so the HUD grows with it (fullscreen used to leave 13 px text).
    const HudScaleScope hudScale(layout.scale);
    const int width = static_cast<int>(layout.width);
    const int height = static_cast<int>(layout.height);

    // Pipeline strip across the top; it labels the stage the model is running.
    PipelineStrip::Draw(info.stage, info.function,
                        Rectangle{ layout.pipelineStrip.x, layout.pipelineStrip.y,
                                   layout.pipelineStrip.w, layout.pipelineStrip.h });

    // The step index and the total are always on screen. "done" replaces
    // "running" on the last step: auto-advance has stopped there, and "running"
    // made a finished level look frozen.
    const std::uint32_t levelCount = std::max<std::uint32_t>(1u, rt.player->LevelCount());
    const std::uint32_t level = rt.player->Level();
    const bool finished = rt.player->Finished();
    const std::string levelLabel = LevelLabel(*rt.model, level, levelCount);
    char status[320];
    std::snprintf(status, sizeof(status), "step %zu / %zu   %s   delay %.0f ms   %s   stage '%.*s'",
                  rt.player->StepIndex() + 1, rt.player->StepCount(), levelLabel.c_str(),
                  rt.player->DelayMs(),
                  rt.player->Paused() ? "PAUSED" : (finished ? "done" : "running"),
                  static_cast<int>(info.stage.size()), info.stage.data());
    DrawBackedText(status, static_cast<int>(layout.statusLine.x + 4.0f),
                   static_cast<int>(layout.statusLine.y), 16, Color{ 226, 232, 244, 255 });

    if (const InvariantResult* failure = rt.player->Failure()) {
        char banner[320];
        std::snprintf(banner, sizeof(banner),
                      "RED INVARIANT '%.*s' at step %zu -- %s: %.*s",
                      static_cast<int>(failure->name.size()), failure->name.data(),
                      rt.player->FailedStep(),
                      rt.player->Paused() ? "auto-advance paused" : "still red, playing on",
                      static_cast<int>(failure->detail.size()),
                      failure->detail.data());
        // Fitted to its band like every overlay line: it used to run past the
        // window's right edge, cut mid-word (e09-red-banner-unfitted). The full
        // detail stays in the invariant row and the --verify output.
        char fitted[320];
        const std::string_view shown =
            FitText(banner, 16, std::max(0.0f, layout.redBanner.w - 8.0f), std::span<char>(fitted));
        DrawText(shown.data(), static_cast<int>(layout.redBanner.x + 4.0f),
                 static_cast<int>(layout.redBanner.y), 16, Color{ 255, 120, 120, 255 });
    }

    // Layout (snapshot review 2026-10-07): the 3D scene is what the user came to
    // watch, so the panels are two NARROW side columns -- narration on the left,
    // invariants on the right, the latter only over the upper part so the
    // examples' own bottom-right plots (cost curves etc.) stay visible -- and
    // the centre is left free. Text is clipped to its column; TAB hides both.
    if (!rt.hidePanels) {
        const Rectangle narrationArea{ layout.narration.x, layout.narration.y,
                                       layout.narration.w, layout.narration.h };
        const Rectangle invariantArea{ layout.invariants.x, layout.invariants.y,
                                       layout.invariants.w, layout.invariants.h };
        const bool flash = std::fmod(GetTime(), 0.8) < 0.4;
        BeginHudScissor(narrationArea.x, narrationArea.y, narrationArea.width,
                        narrationArea.height, layout.scale);
        NarrationPanel::Draw(*rt.narration, narrationArea);
        EndScissorMode();
        BeginHudScissor(invariantArea.x, invariantArea.y, invariantArea.width,
                        invariantArea.height, layout.scale);
        InvariantPanel::Draw(*rt.invariants, invariantArea, rt.player->FailedStep(), flash);
        EndScissorMode();
    }
    // Key hint: always says which level this is and how to reach the others,
    // and at the end of a level says what to do next. The keys used to be
    // listed only behind H, so a finished level looked stuck.
    {
        const int hintX = static_cast<int>(layout.keyHint.x + 4.0f);
        const int hintY = height - 38;
        const int maxWidth = static_cast<int>(layout.keyHint.w) - 8;
        std::string hint;
        Color hintColor{ 170, 176, 190, 255 };
        if (finished && !rt.player->Paused()) {
            hintColor = Color{ 255, 226, 120, 255 };
            if (levelCount > 1u) {
                const std::uint32_t next = (level + 1u) % levelCount;
                hint = "done -- press ] for " + LevelLabel(*rt.model, next, levelCount) +
                       ", or Home to replay this level";
            } else {
                hint = "done -- press Home to replay";
            }
            hint += "      H all keys   F11 fullscreen";
        } else {
            hint = levelLabel + "   [ ] change level   Space pause   N/B step   - slower  + faster"
                                "   Home replay   H all keys   F11 fullscreen   TAB panels";
        }
        if (MeasureText(hint.c_str(), 13) > maxWidth) {
            // Narrow window: keep the part that tells the user where they are.
            hint = finished && !rt.player->Paused()
                       ? (levelCount > 1u ? "done -- ] next level   Home replay   H keys"
                                          : "done -- Home replay   H keys")
                       : levelLabel + "   [ ] level   - slower + faster   H keys";
        }
        DrawBackedText(hint.c_str(), hintX, hintY, 13, hintColor);
    }

    // Bottom status: which files `S` writes. Deliberately does NOT name the
    // output directory -- that path is echoed on stdout when a snapshot is
    // written, and keeping it out of the frame keeps the rendered pixels a
    // function of the simulation alone, so two captures of the same step in two
    // different directories are byte-identical.
    if (!rt.options->snapshotDir.empty()) {
        char footer[320];
        std::snprintf(footer, sizeof(footer), "S -> %s_step<k>.json + .png",
                      rt.config->exampleId);
        DrawText(footer, static_cast<int>(layout.footer.x + 4.0f), height - 20, 13,
                 Color{ 150, 156, 170, 255 });
    }

    if (showHelp) DrawHelpOverlay(rt, width, height, layout.scale);
}

// ---------------------------------------------------------------------------
// --verify (headless: no window is created on this path)
// ---------------------------------------------------------------------------

int RunVerify(const ShellRuntime& rt) {
    // Levels to walk (audit_20261006-182259, B2): --step-level N is honoured,
    // and --verify-all-levels walks every level the model declares -- the old
    // code silently ran level 0 whatever was asked.
    const std::uint32_t levelCount = std::max<std::uint32_t>(1u, rt.model->LevelCount());
    std::vector<std::uint32_t> levels;
    if (rt.options->verifyAllLevels) {
        for (std::uint32_t lv = 0; lv < levelCount; ++lv) levels.push_back(lv);
    } else {
        levels.push_back(rt.options->level);
    }

    std::ostream& out = *rt.out;
    char line[768];
    std::size_t totalSteps = 0;
    std::size_t checks = 0;
    std::size_t passCount = 0;
    std::size_t failureCount = 0;
    std::size_t notApplicableCount = 0;
    std::string failureReport;

    // Per-invariant applicability counters (plan §4 Stage 1 Item 3): the shell
    // owns these, not the registry, so the panel path stays unchanged. A slot is
    // "applicable" when the invariant returned Pass or Fail at least once.
    std::vector<std::uint32_t> applicableSteps(rt.invariants->Count(), 0u);

    for (const std::uint32_t level : levels) {
        if (rt.player->Level() != level) rt.player->SetLevel(level);
        const std::size_t steps = rt.model->StepCount(level);
        const std::string_view levelName = rt.model->LevelName(level);
        if (steps == 0) {
            *rt.err << rt.config->exampleId << ": --verify: level " << level << " '"
                    << levelName << "' has no steps\n";
            return ExampleShell::kExitVerifyFailed;
        }
        std::snprintf(line, sizeof(line), "verify %s: level %u '%.*s', %zu steps x %zu invariants\n",
                      rt.config->exampleId, level, static_cast<int>(levelName.size()),
                      levelName.data(), steps, rt.invariants->Count());
        out << line;
        out << "  step invariant                            result detail\n";

        for (std::size_t k = 0; k < steps; ++k) {
            // The player evaluates exactly the registry the on-screen panel draws.
            rt.player->SeekTo(k);
            for (std::size_t r = 0; r < rt.invariants->ResultCount(); ++r) {
                const InvariantResult& result = rt.invariants->Result(r);
                ++checks;
                const char* tag = "n/a";
                if (result.status == CheckStatus::Pass) {
                    tag = "ok";
                } else if (result.status == CheckStatus::Fail) {
                    tag = "RED";
                }
                std::snprintf(line, sizeof(line), "  %6zu %-36.*s %-6s %.*s\n", k,
                              static_cast<int>(result.name.size()), result.name.data(), tag,
                              static_cast<int>(result.detail.size()), result.detail.data());
                out << line;
                if (result.status == CheckStatus::Pass) {
                    ++passCount;
                    if (r < applicableSteps.size()) ++applicableSteps[r];
                } else if (result.status == CheckStatus::Fail) {
                    ++failureCount;
                    if (r < applicableSteps.size()) ++applicableSteps[r];
                    std::snprintf(line, sizeof(line),
                                  "FAIL invariant '%.*s' at level %u step %zu: %.*s\n",
                                  static_cast<int>(result.name.size()), result.name.data(), level,
                                  k, static_cast<int>(result.detail.size()), result.detail.data());
                    failureReport += line;
                } else {
                    ++notApplicableCount;
                }
            }
        }
        totalSteps += steps;
    }

    // Vacuity rule (plan §2 item 3): an invariant that never applied -- returned
    // neither Pass nor Fail on any step -- is a defect under --verify-all-levels,
    // and only a warning at a single level (a single level legitimately excludes
    // some checks).
    std::size_t vacuityFailures = 0;
    for (std::size_t r = 0; r < rt.invariants->ResultCount(); ++r) {
        if (applicableSteps[r] != 0) continue;
        if (rt.options->verifyAllLevels) {
            std::snprintf(line, sizeof(line),
                          "FAIL invariant '%.*s' never applicable in %zu steps over %zu levels\n",
                          static_cast<int>(rt.invariants->Result(r).name.size()),
                          rt.invariants->Result(r).name.data(), totalSteps, levels.size());
            failureReport += line;
            ++vacuityFailures;
        } else {
            std::snprintf(line, sizeof(line),
                          "WARN invariant '%.*s' not applicable at level %u\n",
                          static_cast<int>(rt.invariants->Result(r).name.size()),
                          rt.invariants->Result(r).name.data(), rt.options->level);
            out << line;
        }
    }

    const std::size_t totalFailures = failureCount + vacuityFailures;
    if (totalFailures == 0) {
        std::snprintf(line, sizeof(line),
                      "VERIFY OK (%zu steps, %zu checks: %zu pass, 0 red, %zu n/a, %zu level(s))\n",
                      totalSteps, checks, passCount, notApplicableCount, levels.size());
        out << line;
        out.flush();
        return ExampleShell::kExitOk;
    }

    out << failureReport;
    std::snprintf(line, sizeof(line),
                  "VERIFY FAILED: %zu red invariant(s) in %zu checks over %zu steps\n", totalFailures,
                  checks, totalSteps);
    out << line;
    out.flush();
    return ExampleShell::kExitVerifyFailed;
}

// ---------------------------------------------------------------------------
// Interactive / --smoke window loop
// ---------------------------------------------------------------------------

int RunWindowed(const ShellRuntime& rt) {
    const ExampleShellConfig& config = *rt.config;
    const ExampleShell::Options& options = *rt.options;
    StepPlayer& player = *rt.player;

    // Resizable, so the window can be maximised; F11 toggles borderless
    // fullscreen. Both land in the IsWindowResized() branch of the loop, which
    // recomputes the HUD layout and tells the view.
    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT | FLAG_WINDOW_RESIZABLE);
    const int initialWidth = (options.windowWidth > 0) ? options.windowWidth : config.width;
    const int initialHeight = (options.windowHeight > 0) ? options.windowHeight : config.height;
    InitWindow(initialWidth, initialHeight, config.title);
    if (!IsWindowReady()) {
        *rt.err << config.exampleId << ": could not create a window\n";
        return ExampleShell::kExitMeshUnavailable;
    }
    SetWindowMinSize(960, 600);
    SetTargetFPS(60);
    rt.view->OnResize(GetScreenWidth(), GetScreenHeight());
    rt.hudLayout = ComputeScaledHudLayout(static_cast<float>(GetScreenWidth()),
                                          static_cast<float>(GetScreenHeight()), rt.hidePanels);
    rt.view->OnLayout(rt.hudLayout);

    const bool smoke = options.smokeSteps >= 0;
    const int smokeFrames = smoke ? std::max(options.smokeSteps, 1) : 0;

    // Help starts CLOSED (snapshot review 2026-10-07): it covered the scene.
    bool showHelp = false;
    bool capturePending = false;
    bool matrixLeakReported = false;
    std::size_t shownStep = StepPlayer::kNoStep;
    std::uint32_t shownLevel = 0xFFFFFFFFu;
    bool narrationDirty = true;
    std::string snapshotJson;
    std::string snapshotPng;
    int frame = 0;

    while (true) {
        if (smoke) {
            if (frame >= smokeFrames) break;
        } else if (WindowShouldClose()) {
            break;
        }

        if (!smoke && IsKeyPressed(KEY_ESCAPE)) break;

        // ---- input ----
        if (IsKeyPressed(KEY_SPACE)) player.TogglePaused();
        if (IsKeyPressed(KEY_N) || IsKeyPressed(KEY_RIGHT)) player.StepForward();
        if (IsKeyPressed(KEY_B) || IsKeyPressed(KEY_LEFT)) player.StepBack();
        if (IsKeyPressed(KEY_EQUAL) || IsKeyPressed(KEY_KP_ADD)) player.NudgeDelay(+1);
        if (IsKeyPressed(KEY_MINUS) || IsKeyPressed(KEY_KP_SUBTRACT)) player.NudgeDelay(-1);
        if (IsKeyPressed(KEY_LEFT_BRACKET) || IsKeyPressed(KEY_RIGHT_BRACKET)) {
            const std::uint32_t levelCount = std::max<std::uint32_t>(1u, player.LevelCount());
            const std::uint32_t delta = IsKeyPressed(KEY_RIGHT_BRACKET) ? 1u : levelCount - 1u;
            player.SetLevel((player.Level() + delta) % levelCount);
        }
        if (IsKeyPressed(KEY_HOME)) player.Restart();
        if (IsKeyPressed(KEY_END) && player.StepCount() > 0) {
            player.SeekTo(player.StepCount() - 1);
        }
        if (IsKeyPressed(KEY_H)) showHelp = !showHelp;
        if (!smoke && IsKeyPressed(KEY_F11)) ToggleBorderlessWindowed();
        if (IsKeyPressed(KEY_TAB)) {
            rt.hidePanels = !rt.hidePanels;
            rt.hudLayout = ComputeScaledHudLayout(static_cast<float>(GetScreenWidth()),
                                                  static_cast<float>(GetScreenHeight()),
                                                  rt.hidePanels);
            rt.view->OnLayout(rt.hudLayout);
        }
        if (IsKeyPressed(KEY_S) && !options.snapshotDir.empty()) capturePending = true;

        // ---- resize ----
        if (IsWindowResized()) {
            rt.view->OnResize(GetScreenWidth(), GetScreenHeight());
            rt.hudLayout = ComputeScaledHudLayout(static_cast<float>(GetScreenWidth()),
                                                  static_cast<float>(GetScreenHeight()),
                                                  rt.hidePanels);
            rt.view->OnLayout(rt.hudLayout);
        }

        // ---- advance ----
        if (smoke) {
            // One step per frame: a deterministic walk through the whole example
            // with no dependence on frame timing.
            if (!player.Finished()) player.StepForward();
        } else {
            player.Tick(static_cast<double>(GetFrameTime()) * 1000.0);
        }

        if (player.StepIndex() != shownStep || player.Level() != shownLevel) {
            shownStep = player.StepIndex();
            shownLevel = player.Level();
            narrationDirty = true;
        }
        if (narrationDirty) {
            rt.player->Narrate(*rt.narration);
            narrationDirty = false;
        }

        if (smoke && frame + 1 >= smokeFrames && !options.snapshotDir.empty()) {
            capturePending = true;
        }

        // ---- draw ----
        BeginDrawing();
        ClearBackground(Color{ 22, 24, 30, 255 });
        rt.view->Draw(*rt.model, player, *rt.narration, *rt.invariants);
        const bool viewLeaked = !HudTransformRestored();
        DrawShellHud(rt, showHelp);
        const bool shellLeaked = !HudTransformRestored();
        if ((viewLeaked || shellLeaked) && !matrixLeakReported) {
            // A HUD pass that leaves rlgl's transform scaled makes every later
            // 2D draw inherit it (2026-10-16: the shell HUD drew at scale^2).
            // Reported once; a smoke run fails on it.
            matrixLeakReported = true;
            *rt.err << config.exampleId << ": HUD matrix leak after "
                    << (viewLeaked ? "the view's Draw" : "the shell HUD")
                    << ": rlgl transform is not identity (unbalanced HudScaleScope / "
                       "rlPushMatrix?)\n";
        }
        if (capturePending) {
            capturePending = false;
            if (WriteSnapshot(rt, snapshotJson, snapshotPng)) {
                rt.view->OnSnapshot(*rt.model, player);
            }
        }
        EndDrawing();

        ++frame;
    }

    // Deterministic teardown, in order: the view releases GPU resources while
    // the GL context still exists, then the window closes. "SMOKE OK" is printed
    // only after both, so a crash while unloading a Model/Mesh fails the gate.
    rt.view->OnShutdown();
    CloseWindow();

    if (smoke) {
        if (matrixLeakReported) return ExampleShell::kExitVerifyFailed;
        *rt.out << "SMOKE OK\n";
        rt.out->flush();
    }
    return ExampleShell::kExitOk;
}

} // namespace

// ---------------------------------------------------------------------------
// Public API
// ---------------------------------------------------------------------------

int ExampleShell::ParseArgs(int argc, char** argv, Options& out, std::string& error) {
    for (int i = 1; i < argc; ++i) {
        const std::string_view flag(argv[i]);
        const auto missingValue = [&](const char* what) {
            error = std::string(flag) + ": missing value for " + what;
            return kExitBadCli;
        };

        if (flag == "--smoke") {
            if (i + 1 >= argc) return missingValue("--smoke");
            unsigned long long steps = 0;
            if (!ParseUnsignedValue(argv[++i], steps)) {
                error = "--smoke " + std::string(argv[i]) + ": expected a non-negative step count";
                return kExitBadCli;
            }
            out.smokeSteps = static_cast<int>(std::min<unsigned long long>(steps, 1000000ull));
        } else if (flag == "--verify") {
            out.verify = true;
        } else if (flag == "--verify-all-levels") {
            out.verify = true;
            out.verifyAllLevels = true;
        } else if (flag == "--help" || flag == "-h") {
            out.help = true;
        } else if (flag == "--delay-ms") {
            if (i + 1 >= argc) return missingValue("--delay-ms");
            const char* text = argv[++i];
            double value = 0.0;
            if (!ParseDoubleValue(text, value) || value < StepPlayer::kMinDelayMs ||
                value > StepPlayer::kMaxDelayMs) {
                error = "--delay-ms " + std::string(text) + ": expected a value in [0, 10000]";
                return kExitBadCli;
            }
            out.delayMs = value;
        } else if (flag == "--step-level") {
            if (i + 1 >= argc) return missingValue("--step-level");
            const char* text = argv[++i];
            unsigned long long value = 0;
            if (!ParseUnsignedValue(text, value) || value > 0xFFFFFFFFull) {
                error = "--step-level " + std::string(text) + ": expected a non-negative level index";
                return kExitBadCli;
            }
            out.level = static_cast<std::uint32_t>(value);
        } else if (flag == "--start-step") {
            if (i + 1 >= argc) return missingValue("--start-step");
            const char* text = argv[++i];
            unsigned long long value = 0;
            if (!ParseUnsignedValue(text, value)) {
                error = "--start-step " + std::string(text) + ": expected a non-negative step index";
                return kExitBadCli;
            }
            out.startStep = static_cast<std::size_t>(value);
        } else if (flag == "--seed") {
            if (i + 1 >= argc) return missingValue("--seed");
            const char* text = argv[++i];
            unsigned long long value = 0;
            if (!ParseUnsignedValue(text, value)) {
                error = "--seed " + std::string(text) + ": expected a non-negative integer";
                return kExitBadCli;
            }
            out.seed = static_cast<std::uint64_t>(value);
        } else if (flag == "--window") {
            if (i + 1 >= argc) return missingValue("--window");
            const char* text = argv[++i];
            int w = 0;
            int h = 0;
            char tail = 0;
            if (std::sscanf(text, "%dx%d%c", &w, &h, &tail) != 2 || w < 960 || h < 600 ||
                w > 16384 || h > 16384) {
                error = "--window " + std::string(text) +
                        ": expected WIDTHxHEIGHT, at least 960x600 (e.g. 2560x1440)";
                return kExitBadCli;
            }
            out.windowWidth = w;
            out.windowHeight = h;
        } else if (flag == "--snapshot-dir") {
            if (i + 1 >= argc) return missingValue("--snapshot-dir");
            out.snapshotDir = argv[++i];
        } else if (flag == "--mesh") {
            if (i + 1 >= argc) return missingValue("--mesh");
            out.mesh = argv[++i];
        } else {
            error = "unknown flag '" + std::string(flag) + "'";
            return kExitBadCli;
        }
    }
    return kExitOk;
}

nosp::render::MeshLoadResult ExampleShell::LoadRequestedMesh(const std::string& spec) {
    using namespace nosp::render;
    if (spec.empty()) {
        return LoadBunnyMesh();
    }
    // Absolute, working-directory-relative or repository-relative path.
    const std::string resolved = ResolveAssetPath(spec);
    if (!resolved.empty()) {
        return LoadObjMesh(resolved);
    }
    // A bare catalog name resolves under external/3d/.
    if (spec.find_first_of("/\\") == std::string::npos) {
        const std::string catalog = ResolveAssetPath(std::string("external/3d/") + spec);
        if (!catalog.empty()) {
            return LoadObjMesh(catalog);
        }
    }
    return MeshLoadResult{};
}

void ExampleShell::PrintUsage(const ExampleShellConfig& config, std::ostream& out) {
    out << config.title << " (" << config.exampleId << ")\n"
        << "  --smoke N          run N frames, one step each, then print SMOKE OK (exit 0)\n"
        << "  --verify           headless: every step of --step-level (default 0), every invariant,\n"
        << "                     exit 1 on red\n"
        << "  --verify-all-levels  headless: like --verify, but walks every step of EVERY level\n"
        << "  --delay-ms N       auto-advance delay in ms, 0..10000 (default 500)\n"
        << "  --step-level N     step granularity level (default 0)\n"
        << "  --start-step N     first step shown (default 0)\n"
        << "  --seed N           model seed (default 0)\n"
        << "  --snapshot-dir D   write D/" << config.exampleId
        << "_step<k>.{json,png} on S, and at the end of --smoke\n"
        << "  --mesh NAME|PATH   OBJ path or catalog name; default: the canonical bunny\n"
        << "  --window WxH       initial window size (min 960x600); the HUD scales with it\n"
        << "  --help             this message\n"
        << "keys: SPACE pause  N/RIGHT step  B/LEFT back  - slower  + faster  ] next level  "
           "[ previous level  Home replay  End finish  S snapshot  F11 fullscreen  H help  "
           "ESC quit\n";
}

int ExampleShell::Run(int argc, char** argv, IStepModel& model, IStepView& view) {
    const ExampleShellConfig config{};
    return Run(argc, argv, model, view, config, nullptr);
}

int ExampleShell::Run(int argc, char** argv, IStepModel& model, IStepView& view,
                      const ExampleShellConfig& config, IExampleHost* host) {
    return RunWithStreams(argc, argv, model, view, config, host, std::cout, std::cerr);
}

int ExampleShell::RunWithStreams(int argc, char** argv, IStepModel& model, IStepView& view,
                                 const ExampleShellConfig& config, IExampleHost* host,
                                 std::ostream& out, std::ostream& err) {
    Options options;
    std::string parseError;
    const int parseRc = ParseArgs(argc, argv, options, parseError);
    if (parseRc != kExitOk) {
        err << config.exampleId << ": " << parseError << "\n";
        PrintUsage(config, err);
        return parseRc;
    }
    if (options.help) {
        PrintUsage(config, out);
        return kExitOk;
    }

    // --- 1. Real geometry only, resolved before any window exists. ---
    const std::string requested =
        options.mesh.empty() ? std::string(nosp::render::kBunnyAssetRelativePath) : options.mesh;
    nosp::render::MeshLoadResult mesh = LoadRequestedMesh(options.mesh);
    if (!mesh.ok || mesh.mesh.Empty()) {
        err << config.exampleId << ": cannot load mesh '" << requested
            << "': not found, unreadable, or it contains no triangles.\n"
            << config.exampleId
            << ": refusing to open a window and refusing to substitute synthetic geometry "
               "(exit "
            << kExitMeshUnavailable << ").\n";
        return kExitMeshUnavailable;
    }
    if (options.mesh.empty() &&
        mesh.mesh.TriangleCount() != nosp::render::kBunnyTriangleCount) {
        err << config.exampleId << ": the canonical bunny at '" << mesh.path << "' has "
            << mesh.mesh.TriangleCount() << " triangles, but the pinned identity is "
            << nosp::render::kBunnyTriangleCount
            << "; refusing to render a drifted asset (exit " << kExitMeshUnavailable << ").\n";
        return kExitMeshUnavailable;
    }
    if (host != nullptr) {
        host->SetSeed(options.seed);
        if (!host->SetMesh(std::move(mesh.mesh), mesh.path)) {
            err << config.exampleId << ": the model rejected mesh '" << mesh.path << "' (exit "
                << kExitMeshUnavailable << ").\n";
            return kExitMeshUnavailable;
        }
    }

    // --- 2. Model-dependent CLI values. ---
    const std::uint32_t levelCount = model.LevelCount();
    if (levelCount == 0) {
        err << config.exampleId << ": the model declares no step levels\n";
        return kExitBadCli;
    }
    if (options.level >= levelCount) {
        err << config.exampleId << ": --step-level " << options.level
            << ": unknown level (the model has " << levelCount << " levels, 0.."
            << (levelCount - 1) << ")\n";
        return kExitBadCli;
    }
    const std::size_t stepCount = model.StepCount(options.level);
    if (options.startStep >= stepCount) {
        err << config.exampleId << ": --start-step " << options.startStep
            << ": past the end of level " << options.level << " (" << stepCount
            << " steps, indices ";
        if (stepCount == 0) {
            err << "none)\n";
        } else {
            err << "0.." << (stepCount - 1) << ")\n";
        }
        return kExitBadCli;
    }

    // --- 3. Wire the player, the panels and the invariants. ---
    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);

    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.SetDelayMs(options.delayMs);
    if (options.level != player.Level()) player.SetLevel(options.level);
    player.SetPaused(config.startPaused);
    player.Restart();
    if (options.startStep != 0) player.SeekTo(options.startStep);

    NarrationSink narration;
    player.Narrate(narration);

    ShellRuntime runtime{};
    runtime.config = &config;
    runtime.options = &options;
    runtime.model = &model;
    runtime.view = &view;
    runtime.player = &player;
    runtime.invariants = &invariants;
    runtime.narration = &narration;
    runtime.out = &out;
    runtime.err = &err;

    if (options.verify) {
        return RunVerify(runtime);
    }
    return RunWindowed(runtime);
}

} // namespace nosp::render::example
