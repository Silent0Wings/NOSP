// The GUI's state machine: entry menu, scene options and loading (see nosp/ui/GuiApp.hpp). The running screen is
// in GuiRunning.cpp.
#include "nosp/ui/GuiApp.hpp"

#include "nosp/features/PlainPipeline.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/ui/Raygui.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <exception>
#include <string_view>

namespace nosp::ui {

namespace {

constexpr Color kBackground{ 18, 20, 24, 255 };
constexpr Color kRed{ 240, 120, 110, 255 };
constexpr int kSceneCount = 3;
constexpr const char* kSceneNames[kSceneCount] = { "S10", "S40", "S160" };
constexpr const char* kPathNames[kPathCount] = { "mix_1", "mix_2", "mix_3", "mix_4", "slow_5",
                                                  "slow_6", "fast_7", "fast_8", "inplace_9" };

Rectangle Slot(int x, int y, int w, int h) {
    return Rectangle{ static_cast<float>(x), static_cast<float>(y), static_cast<float>(w), static_cast<float>(h) };
}

} // namespace

std::vector<std::string> WrapText(const std::string& text, int maxWidth, int size) {
    std::vector<std::string> lines;
    std::string line;
    std::size_t start = 0;
    while (start <= text.size()) {
        std::size_t end = text.find(' ', start);
        if (end == std::string::npos) end = text.size();
        const std::string word = text.substr(start, end - start);
        const std::string candidate = line.empty() ? word : line + " " + word;
        if (!line.empty() && MeasureText(candidate.c_str(), size) > maxWidth) {
            lines.push_back(line);
            line = word;
        } else {
            line = candidate;
        }
        start = end + 1;
    }
    if (!line.empty()) lines.push_back(line);
    return lines;
}

int DrawWrapped(const std::string& text, int x, int y, int maxWidth, int size, Color color) {
    const int lineHeight = size + 4;
    const std::vector<std::string> lines = WrapText(text, maxWidth, size);
    for (std::size_t i = 0; i < lines.size(); ++i) {
        DrawText(lines[i].c_str(), x, y + static_cast<int>(i) * lineHeight, size, color);
    }
    return static_cast<int>(lines.size()) * lineHeight;
}

int DrawTextPanel(int x, int y, int maxWidth, const std::vector<TextRow>& rows) {
    constexpr int kPad = 14;
    const int innerMax = std::max(1, maxWidth - 2 * kPad);
    // Wrap first, then size the panel from the longest line that is actually drawn.
    std::vector<TextRow> lines;
    int widest = 0;
    for (const TextRow& row : rows) {
        for (const std::string& line : WrapText(row.text, innerMax, row.size)) {
            lines.push_back(TextRow{ line, row.size, row.color });
            widest = std::max(widest, MeasureText(line.c_str(), row.size));
        }
    }
    const int width = std::min(maxWidth, widest + 2 * kPad);
    int height = 2 * kPad;
    for (const TextRow& line : lines) height += line.size + 6;
    DrawRectangle(x, y, width, height, Color{ 28, 32, 40, 235 });
    DrawRectangleLines(x, y, width, height, Color{ 60, 68, 85, 255 });
    int cy = y + kPad;
    for (const TextRow& line : lines) {
        DrawText(line.text.c_str(), x + kPad, cy, line.size, line.color);
        cy += line.size + 6;
    }
    return height;
}

GuiApp::GuiApp(GuiOptions options, bool glReady, std::string glError, BunnyViewerFn bunnyViewer)
    : options_(options),
      glReady_(glReady),
      glError_(std::move(glError)),
      bunny_(std::move(bunnyViewer)),
      features_(features::FeatureList()) {
    RefreshPathChoices();
}

GuiApp::~GuiApp() {
    ReleaseLoaded();
    for (Texture2D& t : diagrams_) {
        if (t.id != 0) UnloadTexture(t);
    }
}

void GuiApp::LoadDiagrams() {
    diagrams_.assign(features_.size(), Texture2D{});
    for (std::size_t i = 0; i < features_.size(); ++i) {
        const std::string path = render::ResolveAssetPath("assets/ideas/" + features_[i].id + "_mechanism.png");
        if (path.empty()) continue; // a missing picture: its button is greyed
        diagrams_[i] = LoadTexture(path.c_str());
        if (diagrams_[i].id == 0) std::fprintf(stderr, "[NOSP] gui: could not load %s\n", path.c_str());
    }
}

bool GuiApp::HasDiagram(std::size_t index) const { return index < diagrams_.size() && diagrams_[index].id != 0; }

void GuiApp::OpenDiagram(std::size_t index) {
    diagramIndex_ = static_cast<int>(index);
    diagramUntil_ = GetTime() + diagramHold_;
}

void GuiApp::UpdateDiagram() {
    if (diagramIndex_ < 0) return;
    if (GetTime() >= diagramUntil_ || IsMouseButtonPressed(MOUSE_BUTTON_LEFT)) diagramIndex_ = -1;
}

void GuiApp::DrawDiagram() {
    if (diagramIndex_ < 0) return;
    const Texture2D& tex = diagrams_[static_cast<std::size_t>(diagramIndex_)];
    const double left = diagramUntil_ - GetTime();
    const float alpha = left < 0.3 ? static_cast<float>(std::max(0.0, left) / 0.3) : 1.0f;
    const float sw = static_cast<float>(GetScreenWidth());
    const float sh = static_cast<float>(GetScreenHeight());
    DrawRectangle(0, 0, GetScreenWidth(), GetScreenHeight(), Fade(Color{ 8, 10, 14, 255 }, 0.88f * alpha));
    // The picture is scaled to fit 80 % of the window, centred.
    const float tw = static_cast<float>(tex.width);
    const float th = static_cast<float>(tex.height);
    const float scale = std::min(0.8f * sw / tw, 0.8f * sh / th);
    const float dw = tw * scale;
    const float dh = th * scale;
    DrawTexturePro(tex, Rectangle{ 0.0f, 0.0f, tw, th }, Rectangle{ (sw - dw) / 2.0f, (sh - dh) / 2.0f, dw, dh },
                   Vector2{ 0.0f, 0.0f }, 0.0f, Fade(WHITE, alpha));
    DrawText("Click or Esc to close", 40, GetScreenHeight() - 30, 16, Fade(GRAY, alpha));
}

int GuiApp::Run() {
    GuiSetStyle(DEFAULT, TEXT_SIZE, 18);
    LoadDiagrams();
    const bool smoke = options_.smokeFrames > 0;
    if (!options_.smokeDiagram.empty()) {
        // --gui-smoke-diagram ID: the menu shows that diagram, held for the grab, then the run ends.
        const auto it = std::find_if(features_.begin(), features_.end(),
                                     [&](const features::FeatureInfo& f) { return f.id == options_.smokeDiagram; });
        if (it == features_.end() || !HasDiagram(static_cast<std::size_t>(it - features_.begin()))) {
            std::fprintf(stderr, "[NOSP] gui: no diagram for --gui-smoke-diagram %s\n", options_.smokeDiagram.c_str());
            return 2;
        }
        diagramHold_ = 10.0;
        diagramSmoke_ = true;
        OpenDiagram(static_cast<std::size_t>(it - features_.begin()));
    }
    if (smoke) {
        if (options_.smokeKeyD) diagramHold_ = 10.0;
        // The menu's choices, made by the app itself: the feature, S10, mix_1 (plan step 2b's smoke run).
        const auto picked = std::find_if(features_.begin(), features_.end(),
                                         [&](const features::FeatureInfo& f) { return f.id == options_.smokeFeature; });
        if (picked == features_.end()) {
            std::fprintf(stderr, "[NOSP] gui: unknown --gui-smoke-feature %s\n", options_.smokeFeature.c_str());
            return 2;
        }
        EnterOptions(static_cast<std::size_t>(picked - features_.begin()));
        sceneIndex_ = 0;
        RefreshPathChoices();
        cameraIndex_ = 0;
        std::printf("[NOSP] gui smoke: menu -> %s -> S10 -> mix_1, %d frames, %s view\n", options_.smokeFeature.c_str(),
                    options_.smokeFrames, options_.smokeSplit ? "split" : "full");
        StartLoading();
    }
    const bool runSmoke = smoke || diagramSmoke_;
    while (!quit_ && !WindowShouldClose()) {
        switch (screen_) {
            case Screen::Menu: {
                bool runBunny = false;
                FrameMenu(runBunny);
                if (runBunny) {
                    const int rc = bunny_();
                    menuNote_ = rc == 0 ? std::string() : "The bunny viewer ended with code " + std::to_string(rc) + ".";
                }
                break;
            }
            case Screen::Options: FrameOptions(); break;
            case Screen::Loading: FrameLoading(); break;
            case Screen::Running: FrameRunning(); break;
        }
        if (diagramSmoke_ && diagramIndex_ < 0) smokeDone_ = true;
        if (runSmoke && (failed_ || smokeDone_)) break;
    }
    if (!runSmoke || smokeDone_) return 0;
    return failed_ ? 4 : 6; // a load error, or the window closed before the smoke run ended
}

void GuiApp::FrameMenu(bool& runBunny) {
    // Esc closes an open diagram first; the menu's own Esc quits.
    if (IsKeyPressed(KEY_ESCAPE)) {
        if (diagramIndex_ >= 0) diagramIndex_ = -1;
        else quit_ = true;
    }
    UpdateDiagram();
    // While a diagram is open the buttons under it are not drawn, so no click reaches them.
    const bool overlay = diagramIndex_ >= 0;
    BeginDrawing();
    ClearBackground(kBackground);
    DrawText("NOSP: the scene winners, runnable", 40, 26, 30, RAYWHITE);
    DrawText("Pick a method. Inside a scene, Esc returns here. Here, Esc quits.", 40, 68, 16, GRAY);

    constexpr int kTop = 110;
    constexpr int kRow = 62;
    for (std::size_t i = 0; i < features_.size(); ++i) {
        const features::FeatureInfo& f = features_[i];
        const int y = kTop + static_cast<int>(i) * kRow;
        if (!overlay) {
            GuiSetState(f.built ? STATE_NORMAL : STATE_DISABLED);
            if (GuiButton(Slot(40, y, 420, 46), f.title.c_str()) && f.built) EnterOptions(i);
            GuiSetState(HasDiagram(i) ? STATE_NORMAL : STATE_DISABLED);
            if (GuiButton(Slot(470, y, 110, 46), "Diagram") && HasDiagram(i)) OpenDiagram(i);
            GuiSetState(STATE_NORMAL);
        }
        DrawWrapped(f.summary, 600, y + 4, 640, 16, f.built ? RAYWHITE : GRAY);
    }
    const int bunnyY = kTop + static_cast<int>(features_.size()) * kRow;
    if (!overlay && GuiButton(Slot(40, bunnyY, 420, 46), "Bunny/dragon search-method viewer")) runBunny = true;
    DrawWrapped("The first viewer: the spatial search methods on a bunny or dragon field. Shown, not recorded.", 600,
                bunnyY + 4, 640, 16, RAYWHITE);
    const int quitY = bunnyY + kRow;
    if (!overlay && GuiButton(Slot(40, quitY, 180, 46), "Quit")) quit_ = true;

    if (!menuNote_.empty()) DrawText(menuNote_.c_str(), 40, quitY + 60, 16, ORANGE);
    if (!glReady_) {
        DrawText(TextFormat("OpenGL 4.3 helpers unavailable, the scene winners cannot load: %s", glError_.c_str()), 40,
                 quitY + 84, 16, kRed);
    }
    DrawDiagram();
    EndDrawing();
}

void GuiApp::EnterOptions(std::size_t featureIndex) {
    feature_ = featureIndex;
    RefreshPathChoices();
    screen_ = Screen::Options;
}

void GuiApp::RefreshPathChoices() {
    for (int i = 0; i < kPathCount; ++i) {
        const std::string path = scene::CameraPathFilePath(kSceneNames[sceneIndex_], kPathNames[i]);
        pathAvailable_[static_cast<std::size_t>(i)] = !render::ResolveAssetPath(path).empty();
    }
    pathAvailable_[kPathCount] = true;
    if (!pathAvailable_[static_cast<std::size_t>(cameraIndex_)]) cameraIndex_ = kPathCount;
}

void GuiApp::FrameOptions() {
    if (IsKeyPressed(KEY_ESCAPE)) {
        screen_ = Screen::Menu;
        return;
    }
    bool start = false;
    bool back = false;
    const features::FeatureInfo& method = features_[feature_];

    BeginDrawing();
    ClearBackground(kBackground);
    DrawText("Scene options", 40, 26, 30, RAYWHITE);
    DrawText(TextFormat("Method: %s", method.title.c_str()), 40, 66, 18, ORANGE);

    GuiGroupBox(Slot(40, 104, 240, 180), "Scene size");
    for (int i = 0; i < kSceneCount; ++i) {
        bool on = sceneIndex_ == i;
        GuiToggle(Slot(60, 140 + i * 44, 200, 34), kSceneNames[i], &on);
        if (on && sceneIndex_ != i) {
            sceneIndex_ = i;
            RefreshPathChoices();
        }
    }

    GuiGroupBox(Slot(300, 104, 380, 480), "Camera");
    for (int i = 0; i <= kPathCount; ++i) {
        const bool isFree = i == kPathCount;
        const bool available = pathAvailable_[static_cast<std::size_t>(i)];
        const std::string text = isFree ? std::string("Free camera (WASD and mouse)")
                                        : std::string("Recorded path ") + kPathNames[i];
        bool on = cameraIndex_ == i;
        GuiSetState(available ? STATE_NORMAL : STATE_DISABLED);
        GuiToggle(Slot(320, 140 + i * 42, 340, 34), text.c_str(), &on);
        GuiSetState(STATE_NORMAL);
        if (on && available && cameraIndex_ != i) cameraIndex_ = i;
    }

    DrawWrapped("The chosen method and the plain pipeline draw the same camera side by side. The live panel shows "
                "both costs. Numbers are shown, not recorded.",
                720, 104, 520, 18, RAYWHITE);
    DrawWrapped(method.summary, 720, 200, 520, 18, GRAY);
    if (GuiButton(Slot(40, 628, 160, 44), "Back")) back = true;
    if (GuiButton(Slot(220, 628, 200, 44), "Start")) start = true;
    EndDrawing();

    if (back) screen_ = Screen::Menu;
    if (start) StartLoading();
}

void GuiApp::StartLoading() {
    sceneName_ = kSceneNames[sceneIndex_];
    freeCamera_ = cameraIndex_ == kPathCount;
    pathName_ = freeCamera_ ? std::string("mix_1") : std::string(kPathNames[cameraIndex_]); // free: start on mix_1
    failed_ = false;
    cancel_ = false;
    loadError_.clear();
    loadLabel_ = "Reading the scene: nine meshes, checksums, groups and the GPU layout";
    loadFraction_ = 0.0f;
    loadStartS_ = GetTime();
    stage_ = Stage::WaitScene;
    sceneFuture_ = std::async(std::launch::async, [name = sceneName_]() -> SceneLoad {
        SceneLoad result;
        try {
            result.ok = scene::LoadWinnerScene(name, result.scene, result.error);
        } catch (const std::exception& e) {
            result.ok = false;
            result.error = e.what();
        }
        if (!result.ok && result.error.empty()) result.error = "the scene " + name + " did not load";
        return result;
    });
    screen_ = Screen::Loading;
}

void GuiApp::FrameLoading() {
    if (IsKeyPressed(KEY_ESCAPE)) {
        if (failed_) {
            ReleaseLoaded();
            screen_ = Screen::Options;
            return;
        }
        cancel_ = true;
    }
    if (stage_ == Stage::WaitScene) {
        // The scene reader reports no progress, so this bar pulses while it works.
        loadFraction_ = 0.5f + 0.5f * std::sin(static_cast<float>(GetTime() - loadStartS_) * 3.0f);
    }
    if (DrawLoadingScreen()) {
        ReleaseLoaded();
        screen_ = Screen::Options;
        return;
    }
    if (!failed_) StepLoading();
}

features::ProgressFn GuiApp::ProgressFor(float base, float span) {
    return [this, base, span](std::string_view label, float fraction) {
        loadLabel_.assign(label.data(), label.size());
        loadFraction_ = base + span * std::clamp(fraction, 0.0f, 1.0f);
        DrawLoadingScreen(); // the bar moves while a method loads (the loader runs on this thread)
    };
}

void GuiApp::StepLoading() {
    if (stage_ == Stage::WaitScene) {
        if (sceneFuture_.wait_for(std::chrono::seconds(0)) != std::future_status::ready) return;
        SceneLoad loaded = sceneFuture_.get();
        if (cancel_) {
            screen_ = Screen::Menu; // nothing else is loaded yet
            return;
        }
        if (!loaded.ok) {
            FailLoading(loaded.error);
            return;
        }
        scene_ = std::move(loaded.scene);
        stage_ = Stage::LoadChosen;
        return;
    }
    if (cancel_) {
        ReleaseLoaded();
        screen_ = Screen::Menu;
        return;
    }

    const features::FeatureInfo& method = features_[feature_];
    std::string error;
    switch (stage_) {
        case Stage::LoadChosen: {
            loadLabel_ = "Building " + method.title;
            chosen_ = features::MakeFeature(method.id);
            if (!chosen_) {
                FailLoading("unknown method " + method.id);
                return;
            }
            if (!chosen_->Load(scene_, error, ProgressFor(0.4f, 0.3f))) {
                FailLoading(error);
                return;
            }
            stage_ = method.id == "plain" ? Stage::ReadPath : Stage::LoadPlain;
            return;
        }
        case Stage::LoadPlain: {
            loadLabel_ = "Building the plain pipeline (the baseline)";
            plain_ = features::MakeFeature("plain");
            if (!plain_ || !plain_->Load(scene_, error, ProgressFor(0.7f, 0.3f))) {
                FailLoading(error.empty() ? std::string("the plain pipeline could not be built") : error);
                return;
            }
            stage_ = Stage::ReadPath;
            return;
        }
        case Stage::ReadPath: {
            if (!scene::ReadCameraPath(scene::CameraPathFilePath(sceneName_, pathName_), path_, error) || path_.empty()) {
                FailLoading(error.empty() ? std::string("the camera path has no frames") : error);
                return;
            }
            pathFrame_ = 0;
            camera_ = features::PlainPipeline::PathCamera(path_[0]);
            loadFraction_ = 1.0f;
            loadLabel_ = "Ready";
            EnterRunning();
            return;
        }
        case Stage::WaitScene: return;
    }
}

void GuiApp::FailLoading(const std::string& error) {
    failed_ = true;
    loadError_ = error;
    std::fprintf(stderr, "[NOSP] gui: %s\n", error.c_str());
}

bool GuiApp::DrawLoadingScreen() {
    BeginDrawing();
    ClearBackground(kBackground);
    DrawText(("Loading scene " + sceneName_ + " with " + features_[feature_].title).c_str(), 40, 26, 26, RAYWHITE);
    DrawText(TextFormat("Elapsed %.1f s", GetTime() - loadStartS_), 40, 62, 16, GRAY);
    float value = std::clamp(loadFraction_, 0.0f, 1.0f);
    GuiProgressBar(Slot(40, 110, 880, 28), "", "", &value, 0.0f, 1.0f);
    DrawText(loadLabel_.c_str(), 40, 150, 18, RAYWHITE);
    bool back = false;
    if (failed_) {
        DrawWrapped(loadError_, 40, 200, 880, 18, kRed);
        back = GuiButton(Slot(40, 340, 160, 44), "Back");
    } else if (cancel_) {
        DrawText("Cancelled: the scene read finishes first, then the menu comes back.", 40, 200, 16, ORANGE);
    } else {
        DrawText("Esc cancels.", 40, 200, 16, GRAY);
    }
    EndDrawing();
    return back;
}

void GuiApp::EnterRunning() {
    screen_ = Screen::Running;
    runFrames_ = 0;
    avgChosenGpuUs_ = -1.0;
    avgBaseGpuUs_ = -1.0;
    split_ = options_.smokeSplit;
    showPlain_ = false;
}

void GuiApp::ReleaseLoaded() {
    if (chosen_) chosen_->Unload();
    if (plain_) plain_->Unload();
    chosen_.reset();
    plain_.reset();
    scene_ = scene::WinnerScene{};
    path_.clear();
    UnloadTargets();
    failed_ = false;
}

} // namespace nosp::ui
