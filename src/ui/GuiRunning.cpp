// The running screen of the GUI (plan_app_runnable_winners.md, "Added"). The chosen method and the plain pipeline
// each decide and draw the same camera into their own render texture, each with its own GPU timer. The chosen one
// is shown full screen; P swaps it for the plain one; V splits the window, plain on the left, chosen on the right.
// W, A, S, D, Q, E (and Space, Left Ctrl, the arrows, the right mouse button) only move the free camera: no other action
// uses them (kRunningKeys below, checked at compile time). H lists the keys (the shortcut panel).
#include "nosp/ui/GuiApp.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "raylib.h"

#include <algorithm>
#include <cstdio>
#include <cmath>
#include <string>
#include <vector>

namespace nosp::ui {

namespace {

constexpr Color kBackground{ 18, 20, 24, 255 };
constexpr Color kSlower{ 240, 120, 110, 255 };

// The running screen's keys: FrameRunning reads them from this table, and the shortcut panel (H) and the hint line list it.
enum RunKey { kRunDebug, kRunPlain, kRunSplit, kRunDiagram, kRunShortcuts, kRunMenu, kRunMainMenu, kRunKeyCount };
constexpr Shortcut kRunningKeys[kRunKeyCount] = {
    { KEY_G, "G", "show the decision (debug view)" },
    { KEY_P, "P", "plain / chosen" },
    { KEY_V, "V", "split view" },
    { KEY_F1, "F1", "the method's mechanism diagram" },
    { kShortcutsKey, "H", "this shortcut list on / off" },
    { KEY_ESCAPE, "Esc", "close a diagram, else back to the menu" },
    kMainMenuShortcut, // read by MainMenuControl (GuiApp.cpp)
};
// The free camera's keys: nothing else on this screen may use them.
constexpr int kCameraKeys[] = { KEY_W, KEY_A, KEY_S, KEY_D, KEY_Q, KEY_E, KEY_SPACE, KEY_LEFT_CONTROL, KEY_LEFT_SHIFT,
                                KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT };
constexpr bool NoActionOnACameraKey() {
    for (const Shortcut& k : kRunningKeys) {
        for (const int c : kCameraKeys) {
            if (k.key == c) return false;
        }
    }
    return true;
}
static_assert(NoActionOnACameraKey(), "a running-screen action uses a camera key (W A S D Q E, Space, Ctrl, Shift, arrows)");
const std::vector<std::string> kCameraHelp = {
    "Free camera: W / S forward / back, A / D left / right, E / Q up / down (also Space / Left Ctrl)",
    "Hold the right mouse button and move the mouse to look (turns all the way round), or the arrow keys; Shift: faster",
};

/// The hint line: every action of the table, "[G] show the decision   [P] plain / chosen ...".
std::string HintLine(bool hasDebug, bool hasPlain) {
    std::string out;
    for (int i = 0; i < kRunKeyCount; ++i) {
        if (i == kRunDebug && !hasDebug) continue;
        if ((i == kRunPlain || i == kRunSplit) && !hasPlain) continue;
        out += std::string("[") + kRunningKeys[i].label + "] " + kRunningKeys[i].what + "   ";
    }
    return out + "Shown, not recorded.";
}

std::string GpuText(const features::FrameStats& s) {
    return s.gpuUs > 0.0 ? std::string(TextFormat("%.0f us", s.gpuUs)) : std::string("pending");
}

} // namespace

const features::FrameStats& GuiApp::PlainStats() const { return plain_ ? plain_->Stats() : chosen_->Stats(); }

RenderTexture2D& GuiApp::PlainTarget() { return plain_ ? targetPlain_ : targetChosen_; }

void GuiApp::EnsureTargets(int width, int height) {
    const bool plainReady = !plain_ || targetPlain_.id != 0;
    if (targetChosen_.id != 0 && plainReady && width == targetW_ && height == targetH_) return;
    UnloadTargets();
    targetChosen_ = LoadRenderTexture(width, height);
    if (plain_) targetPlain_ = LoadRenderTexture(width, height);
    targetW_ = width;
    targetH_ = height;
}

void GuiApp::UnloadTargets() {
    if (targetChosen_.id != 0) UnloadRenderTexture(targetChosen_);
    if (targetPlain_.id != 0) UnloadRenderTexture(targetPlain_);
    targetChosen_ = RenderTexture2D{};
    targetPlain_ = RenderTexture2D{};
    targetW_ = 0;
    targetH_ = 0;
}

void GuiApp::SubmitTo(RenderTexture2D& target, features::SceneFeature& feature) {
    BeginTextureMode(target);
    ClearBackground(kBackground);
    feature.Submit();
    EndTextureMode();
}

void GuiApp::FrameRunning() {
    if (IsKeyPressed(kRunningKeys[kRunMenu].key)) {
        if (mouseLook_) {
            EnableCursor();
            mouseLook_ = false;
        }
        if (diagramIndex_ >= 0) {
            diagramIndex_ = -1; // Esc closes an open diagram first
        } else {
            ReleaseLoaded();
            screen_ = Screen::Menu;
            return;
        }
    }
    // P and V need the plain pipeline (an own-scene method has none, so they do nothing there).
    if (IsKeyPressed(kRunningKeys[kRunPlain].key) && plain_) showPlain_ = !showPlain_;
    if ((IsKeyPressed(kRunningKeys[kRunDebug].key) || (options_.smokeDebug && runFrames_ == 2)) && chosen_->DebugLegend() != nullptr) {
        debugView_ = !debugView_;
        chosen_->SetDebugView(debugView_);
    }
    if (IsKeyPressed(kRunningKeys[kRunSplit].key) && plain_) split_ = !split_;
    UpdateDiagram();
    // [F1]: the running method's mechanism diagram (--gui-smoke-key-d presses it at frame 30).
    const std::size_t runningIndex = feature_;
    const bool smokeKey = options_.smokeKeyD && runFrames_ == 30;
    if ((IsKeyPressed(kRunningKeys[kRunDiagram].key) || smokeKey) && HasDiagram(runningIndex)) {
        OpenDiagram(runningIndex);
    }

    if (freeCamera_) {
        // The fly camera (FlyCamera.hpp): yaw wraps, so turning never stops; pitch stops at +-89 degrees. The mouse turns
        // the camera while the right button is held (the cursor is hidden and locked then, so it never hits the window's edge).
        FlyInput in = ReadFlyInput(mouseLook_, 5.4f); // 5.4 world units a second, as raylib's own free camera moved
        if (options_.smokeSpin) in.turnRight += 2.0f * kFlyPi / 180.0f; // --gui-smoke-spin: 2 degrees a frame, right
        FlyStep(fly_, camera_, in);
        if (options_.smokeSpin && runFrames_ % 30 == 0) {
            std::printf("[NOSP] smoke spin: frame %d, turned %d degrees, yaw %.1f degrees, pitch %.1f degrees\n", runFrames_,
                        2 * (runFrames_ + 1), fly_.yaw * 180.0f / kFlyPi, fly_.pitch * 180.0f / kFlyPi);
        }
    } else if (ownPath_) {
        if (chosen_->CameraAt(pathFrame_, camera_)) pathFrame_ = (pathFrame_ + 1) % pathSize_;
    } else {
        camera_ = features::PlainPipeline::PathCamera(path_[pathFrame_]);
        pathFrame_ = (pathFrame_ + 1) % path_.size();
    }

    // Each half of the window is its own view: its size gives the aspect the camera is projected with.
    const int screenW = GetScreenWidth();
    const int screenH = GetScreenHeight();
    const int texW = std::max(1, split_ ? screenW / 2 : screenW);
    const int texH = std::max(1, screenH);
    EnsureTargets(texW, texH);
    const float aspect = static_cast<float>(texW) / static_cast<float>(texH);

    // Both methods decide the same camera and draw into their own textures (their own GPU timers).
    chosen_->Decide(camera_, aspect);
    SubmitTo(targetChosen_, *chosen_);
    if (plain_) {
        plain_->Decide(camera_, aspect);
        SubmitTo(targetPlain_, *plain_);
    }

    const features::FrameStats& cs = chosen_->Stats();
    const features::FrameStats& ps = PlainStats();

    BeginDrawing();
    ClearBackground(kBackground);
    const float w = static_cast<float>(texW);
    const float h = static_cast<float>(texH);
    if (split_) {
        // Textures are drawn flipped (negative source height): raylib's render textures are upside down.
        DrawTextureRec(PlainTarget().texture, Rectangle{ 0.0f, 0.0f, w, -h }, Vector2{ 0.0f, 0.0f }, WHITE);
        DrawTextureRec(targetChosen_.texture, Rectangle{ 0.0f, 0.0f, w, -h }, Vector2{ w, 0.0f }, WHITE);
        DrawRectangle(texW - 1, 0, 2, texH, WHITE);
        DrawText("PLAIN (baseline)", 20, texH - 34, 20, RAYWHITE);
        DrawText(TextFormat("CHOSEN: %s", chosen_->Title()), texW + 20, texH - 34, 20, ORANGE);
    } else {
        const RenderTexture2D& shown = showPlain_ ? PlainTarget() : targetChosen_;
        DrawTextureRec(shown.texture, Rectangle{ 0.0f, 0.0f, w, -h }, Vector2{ 0.0f, 0.0f }, WHITE);
        DrawText(showPlain_ ? "PLAIN (baseline)" : TextFormat("CHOSEN: %s", chosen_->Title()), 20, texH - 34, 20,
                 RAYWHITE);
    }

    // The live panel: numbers measured this frame (CPU) and a few frames back (GPU), never recorded. Its width
    // comes from its longest line (DrawTextPanel), so nothing runs past the edge.
    const std::size_t frames = std::max<std::size_t>(pathSize_, 1);
    const std::size_t shownFrame = (pathFrame_ + frames - 1) % frames;
    std::string cameraText = "free camera";
    if (ownPath_) {
        cameraText = std::string(TextFormat("its own path, frame %zu of %zu", shownFrame + 1, frames));
    } else if (!freeCamera_) {
        cameraText = std::string(TextFormat("recorded path %s, frame %zu of %zu", pathName_.c_str(), shownFrame + 1, frames));
    }
    std::vector<TextRow> rows;
    rows.push_back(TextRow{ std::string(TextFormat("Scene %s | camera: %s", sceneName_.c_str(), cameraText.c_str())), 16, RAYWHITE });
    rows.push_back(TextRow{ std::string(TextFormat("Chosen: %s", chosen_->Title())), 18, ORANGE });
    // What it wins on, as recorded (decisions file), then its limit.
    const features::RecordedResult rec = features::RecordedFor(chosen_->RecordedId());
    if (features::dataroot::ActiveFor(chosen_->Id())) {
        // Interactive mode: the network and tables are the user's own session, so the recorded line does not apply.
        const features::dataroot::Session& ses = features::dataroot::ActiveSession();
        rows.push_back(TextRow{ std::string(TextFormat("Your session: %s, trained %s", ses.meshName.c_str(), ses.created.c_str())), 16, GREEN });
        rows.push_back(TextRow{ std::string(TextFormat("Idea %s on your mesh. The numbers below are live, not recorded.", ses.idea.c_str())), 15, LIGHTGRAY });
        // what the session's own tool stored (a cache's hit rate, re-jittered costs, a timing, the structure picks)
        for (const std::string& line : ses.summary) rows.push_back(TextRow{ line, 15, YELLOW });
        // Export model (the button under Main menu): its one-line result
        if (!inter_.exportNote.empty())
            rows.push_back(TextRow{ inter_.exportNoteShort.empty() ? inter_.exportNote : inter_.exportNoteShort, 15, inter_.exportJob.valid() ? ORANGE : inter_.exportOk ? GREEN : kSlower });
    } else if (rec.winsOn[0] != '\0') {
        rows.push_back(TextRow{ std::string(TextFormat("Wins on: %s", rec.winsOn)), 16, GREEN });
        rows.push_back(TextRow{ rec.recorded, 15, LIGHTGRAY });
    }
    rows.push_back(TextRow{ std::string(TextFormat("Limit: %s", chosen_->Limit())), 15, GRAY });
    if (debugView_ && chosen_->DebugLegend() != nullptr)
        rows.push_back(TextRow{ std::string(TextFormat("Debug view: %s", chosen_->DebugLegend())), 15, YELLOW });
    // The baseline it is compared with live: its own recorded baseline when it has one (169: all casters),
    // else the plain pipeline.
    const features::FrameStats* own = chosen_->OwnBaselineStats();
    const features::FrameStats& bs = own != nullptr ? *own : ps;
    const char* baseName = own != nullptr && chosen_->OwnBaselineName() != nullptr ? chosen_->OwnBaselineName() : "plain";
    rows.push_back(TextRow{ std::string(TextFormat("Baseline (%s): decide %.1f us | GPU %s", baseName, bs.decideUs, GpuText(bs).c_str())), 16, LIGHTGRAY });
    rows.push_back(TextRow{ std::string(TextFormat("        kept %zu of %zu objects | %zu groups drawn", bs.objectsKept, bs.objectsTotal, bs.groupsDrawn)), 16, LIGHTGRAY });
    const double extraMb = static_cast<double>(chosen_->ExtraMemoryBytes()) / (1024.0 * 1024.0);
    rows.push_back(TextRow{ std::string(TextFormat("Memory: the chosen method keeps %.1f MB beyond the scene (tables, caches, "
                                                   "networks, extra maps); the plain pipeline keeps 0.", extraMb)), 15, LIGHTGRAY });
    rows.push_back(TextRow{ std::string(TextFormat("Chosen: decide %.1f us | GPU %s", cs.decideUs, GpuText(cs).c_str())), 16, SKYBLUE });
    rows.push_back(TextRow{ std::string(TextFormat("        kept %zu of %zu objects | %zu groups drawn", cs.objectsKept, cs.objectsTotal, cs.groupsDrawn)), 16, SKYBLUE });
    // The feature's own live rows (shown, not recorded), one line each.
    std::vector<std::string> liveRows;
    chosen_->LiveRows(liveRows);
    for (const std::string& line : liveRows) rows.push_back(TextRow{ line, 16, LIGHTGRAY });

    std::string verdict;
    Color verdictColor = GRAY;
    const bool countedIsQuality = chosen_->CountedCostIsQualityLimit();
    if (!plain_ && chosen_->OwnBaselineStats() == nullptr) {
        verdict = "The chosen method is the plain pipeline itself: nothing to compare.";
    } else if (cs.countedCost >= 0.0 && bs.countedCost > 0.0 && !countedIsQuality) {
        // A counted winner (ray tracing, structure choice) wins on a counted cost, never on time.
        verdict = "Its recorded gain is a counted cost, not time: see the 'Counted' line (no time verdict).";
    } else if (!(cs.gpuUs < 0.0 && bs.gpuUs < 0.0 && cs.decideUs > 0.0 && bs.decideUs > 0.0) &&
               (cs.gpuUs <= 0.0 || bs.gpuUs <= 0.0)) {
        verdict = "GPU timing pending: the timer reads a few frames late.";
    } else if (runFrames_ < 120) {
        // The first ~2 s are warm-up (driver, caches filling, shader compiles): averaging them in made the
        // first seconds read slower than the method is (found on 145: 138 vs 28 us at frame 30, 24 % faster
        // at frame 600).
        verdict = TextFormat("Live comparison warming up (%d of 120 frames)...", runFrames_);
    } else {
        // Exponential average with a time constant of about 120 frames (~2 s at 60 fps).
        constexpr double kAlpha = 1.0 / 120.0;
        // A CPU-only feature (164: the tile light lists) has no GPU time on either side: compare CPU time.
        const bool cpuOnly = cs.gpuUs < 0.0 && bs.gpuUs < 0.0;
        const double chosenUs = cpuOnly ? cs.decideUs : cs.gpuUs;
        const double baseUs = cpuOnly ? bs.decideUs : bs.gpuUs;
        const char* where = cpuOnly ? "on the CPU" : "on the GPU";
        avgChosenGpuUs_ = avgChosenGpuUs_ < 0.0 ? chosenUs : avgChosenGpuUs_ + kAlpha * (chosenUs - avgChosenGpuUs_);
        avgBaseGpuUs_ = avgBaseGpuUs_ < 0.0 ? baseUs : avgBaseGpuUs_ + kAlpha * (baseUs - avgBaseGpuUs_);
        const double ratio = avgChosenGpuUs_ / avgBaseGpuUs_;
        if (ratio <= 1.0) {
            verdict = TextFormat("Live, averaged over ~2 s: chosen %.0f us vs %s %.0f us %s: %.0f %% faster (not recorded)",
                                 avgChosenGpuUs_, baseName, avgBaseGpuUs_, where, (1.0 - ratio) * 100.0);
            verdictColor = GREEN;
        } else {
            verdict = TextFormat("Live, averaged over ~2 s: chosen %.0f us vs %s %.0f us %s: %.0f %% slower (not recorded)",
                                 avgChosenGpuUs_, baseName, avgBaseGpuUs_, where, (ratio - 1.0) * 100.0);
            verdictColor = kSlower;
        }
    }
    // Counted winners (ray tracing, structure choice): their gain is a counted cost, never a time.
    if (cs.countedCost >= 0.0 && bs.countedCost > 0.0 && !countedIsQuality) {  // a quality limit is shown by the feature's own live row
        const double r = cs.countedCost / bs.countedCost;
        rows.push_back(TextRow{ std::string(TextFormat("Counted %s: chosen %.0f vs %s %.0f: %.1f %% %s (counted, not time)",
                                                       cs.countedCostName != nullptr ? cs.countedCostName : "cost",
                                                       cs.countedCost, baseName, bs.countedCost, std::abs(1.0 - r) * 100.0,
                                                       r <= 1.0 ? "less" : "more")),
                                16, r <= 1.0 ? GREEN : kSlower });
    }
    rows.push_back(TextRow{ verdict, 18, verdictColor });
    rows.push_back(TextRow{ HintLine(chosen_->DebugLegend() != nullptr, plain_ != nullptr), 14, GRAY });
    // the panel stops short of the top-right Main menu button
    const int menuRoom = static_cast<int>(std::lround(180.0f * std::max(1.0f, UiScale())));
    // --gui-smoke-clean: a picture of the scene itself, so the panel, the buttons and the shortcut line are not drawn
    const bool clean = options_.smokeClean;
    if (!clean) DrawTextPanel(20, 20, std::max(200, screenW - 40 - menuRoom), rows);
    if (!clean) MainMenuControl();
    // a session's trained files, copied to a folder the user picks (--gui-smoke-export: once, 20 frames in)
    bool exportNow = clean ? false : ExportControl();
    if (!options_.smokeExportTo.empty() && !inter_.smokeExportStarted && features::dataroot::HasActiveSession() && runFrames_ >= 20)
        exportNow = true;
    if (diagramIndex_ < 0 && !clean) {
        std::vector<std::string> extra;
        if (freeCamera_) extra = kCameraHelp;
        else extra.push_back("The camera follows the recorded path (pick the free camera in the scene options to fly).");
        if (chosen_->KeysHelp() != nullptr) extra.push_back(std::string("This method: ") + chosen_->KeysHelp());
        DrawShortcuts(kRunningKeys, kRunKeyCount, extra);
    }
    DrawDiagram();

    EndDrawing();
    if (exportNow && !mainMenuAsked_) StartExport(features::dataroot::ActiveSession());

    ++runFrames_; // every frame (the live comparison's warm-up counts it too, not only smoke runs)
    if (options_.smokeFrames > 0 && runFrames_ >= options_.smokeFrames && options_.smokeMainMenuAfter <= 0.0) {
        std::printf("[NOSP] gui smoke: %d frames, %s view, scene %s, camera %s | chosen %s: decide %.1f us, GPU %s, "
                    "kept %zu of %zu, %zu groups | plain: decide %.1f us, GPU %s, kept %zu of %zu, %zu groups\n",
                    runFrames_, split_ ? "split" : "full", sceneName_.c_str(), freeCamera_ ? "free" : pathName_.c_str(),
                    chosen_->Id(), cs.decideUs, GpuText(cs).c_str(), cs.objectsKept, cs.objectsTotal, cs.groupsDrawn,
                    ps.decideUs, GpuText(ps).c_str(), ps.objectsKept, ps.objectsTotal, ps.groupsDrawn);
        smokeDone_ = true;
        quit_ = true;
    }
}

} // namespace nosp::ui
