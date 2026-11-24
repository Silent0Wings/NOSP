// The GUI's state machine: entry menu, scene options and loading (see nosp/ui/GuiApp.hpp). The running screen is
// in GuiRunning.cpp.
#include "nosp/ui/GuiApp.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/ui/Raygui.hpp"

#include <algorithm>
#include <array>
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

// The entry menu's categories: the tab names are the registry's FeatureInfo::category, so a feature appears under
// the tab it names. The viewer is the last tab and holds only the bunny viewer (it is not a feature).
struct Category {
    const char* key;         ///< the name --gui-smoke-tab takes
    const char* label;       ///< the tab's text, equal to FeatureInfo::category
    const char* description; ///< the one line under the tabs
};
constexpr int kCategoryCount = 8;
constexpr int kCategoryViewer = 6;
constexpr int kCategoryInteractive = 7;
constexpr Category kCategories[kCategoryCount] = {
    { "hidden", "Hidden parts", "Skip what the camera cannot see. Plain is the baseline, which skips nothing." },
    { "shadows", "Shadows", "Which parts cast into the sun's shadow map. Its baseline casts all of them, shown inside the scene." },
    { "frame", "Whole frame", "Shadows and hidden parts together, shaded." },
    { "lights", "Lights", "Which lights touch each screen tile." },
    { "rays", "Ray tracing", "Learned splits of the search tree." },
    { "structure", "Structure choice", "The cheapest search structure per view." },
    { "viewer", "Viewer", "The first viewer: the spatial search methods on a bunny or dragon field. Shown, not recorded." },
    { "interactive", "Interactive", "Train a winner on your own mesh, keep it as a session, and run it again later." },
};
constexpr int kBunnyEntry = -1; ///< the viewer's one entry (it is not a feature)
constexpr int kInteractiveEntry = -2; ///< the Interactive tab's one entry
constexpr const char* kBunnyTitle = "Bunny/dragon search-method viewer";
constexpr const char* kBunnySummary = "The first viewer: the spatial search methods on a bunny or dragon field.";
constexpr const char* kInteractiveTitle = "Interactive: train on your mesh";
constexpr const char* kInteractiveSummary =
    "Pick a mesh and a winner, train it on that mesh, and run it. Each training is kept as a session you can load again.";
constexpr std::size_t kNone = static_cast<std::size_t>(-1);
constexpr int kTabTop = 100;      ///< the tab row's top
constexpr int kEntryRow = 54;     ///< one entry per row (its button is 46 high)
constexpr double kTabHoldS = 5.0; ///< --gui-smoke-tab holds the menu this long

// The menu's keys: FrameMenu reads them from this table, and the shortcut panel (H) lists the same table.
enum MenuKey { kMenuNext, kMenuPrev, kMenuDown, kMenuUp, kMenuPick, kMenuShortcuts, kMenuQuit, kMenuKeyCount };
constexpr Shortcut kMenuKeys[kMenuKeyCount] = {
    { KEY_RIGHT, "Right / Tab", "next category" },
    { KEY_LEFT, "Left / Shift+Tab", "previous category" },
    { KEY_DOWN, "Down", "next method" },
    { KEY_UP, "Up", "previous method" },
    { KEY_ENTER, "Enter", "open the method" },
    { kShortcutsKey, "H", "this shortcut list on / off" },
    { KEY_ESCAPE, "Esc", "close a diagram, else quit" },
};
// The scene options and the loading screen: Esc, and Backspace (main menu, MainMenuControl reads it from kMainMenuShortcut).
constexpr Shortcut kOptionsKeys[] = { { kShortcutsKey, "H", "this shortcut list on / off" }, { KEY_ESCAPE, "Esc", "back to the menu" },
                                      kMainMenuShortcut };
constexpr Shortcut kLoadingKeys[] = { { kShortcutsKey, "H", "this shortcut list on / off" }, { KEY_ESCAPE, "Esc", "cancel the load" },
                                      kMainMenuShortcut };
constexpr Color kDim{ 8, 10, 14, 255 };

int CategoryByKey(const std::string& key) {
    for (int i = 0; i < kCategoryCount; ++i) {
        if (key == kCategories[i].key) return i;
    }
    return -1;
}

/// The entries of a category: indices into the feature list, or kBunnyEntry for the viewer.
std::vector<int> EntriesOf(const std::vector<features::FeatureInfo>& features, int category) {
    std::vector<int> out;
    if (category == kCategoryViewer) {
        out.push_back(kBunnyEntry);
        return out;
    }
    if (category == kCategoryInteractive) {
        out.push_back(kInteractiveEntry);
        return out;
    }
    for (std::size_t i = 0; i < features.size(); ++i) {
        if (features[i].category == kCategories[category].label) out.push_back(static_cast<int>(i));
    }
    return out;
}

/// An entry can be picked when its feature is built (a not-built one is greyed); the viewer always can.
bool EntryReady(const std::vector<features::FeatureInfo>& features, int entry) {
    return entry < 0 || features[static_cast<std::size_t>(entry)].built;
}

/// The tab row: one row when every tab fits at 18, 16 or 14 px; else two rows (the first four, then the rest).
struct TabLayout {
    std::array<Rectangle, kCategoryCount> rect{};
    int size = 18;
    int bottom = 0; ///< y under the last row
};

TabLayout LayoutTabs(int width, int top, float u) {
    const auto px = [u](float v) { return static_cast<int>(std::lround(v * u)); };
    const int kGap = px(6);
    const int kPad = px(14);
    const int kRowH = px(40);
    const int kLeft = px(40);
    const int avail = width - 2 * kLeft;
    const auto tabWidth = [kPad](int i, int size) { return MeasureText(kCategories[i].label, size) + 2 * kPad; };
    const auto rowWidth = [&](int first, int last, int size) {
        int w = (last - first - 1) * kGap;
        for (int i = first; i < last; ++i) w += tabWidth(i, size);
        return w;
    };
    TabLayout out;
    const auto place = [&](int first, int last, int size, int y) {
        int x = kLeft;
        for (int i = first; i < last; ++i) {
            const int w = tabWidth(i, size);
            out.rect[static_cast<std::size_t>(i)] = Rectangle{ static_cast<float>(x), static_cast<float>(y),
                                                                static_cast<float>(w), static_cast<float>(kRowH) };
            x += w + kGap;
        }
    };
    for (const int size : { px(18), px(16), px(14) }) {
        if (rowWidth(0, kCategoryCount, size) <= avail) {
            out.size = size;
            place(0, kCategoryCount, size, top);
            out.bottom = top + kRowH;
            return out;
        }
    }
    const int split = (kCategoryCount + 1) / 2;
    out.size = px(14);
    for (const int size : { px(16), px(14) }) {
        if (rowWidth(0, split, size) <= avail && rowWidth(split, kCategoryCount, size) <= avail) {
            out.size = size;
            break;
        }
    }
    place(0, split, out.size, top);
    place(split, kCategoryCount, out.size, top + kRowH + px(6));
    out.bottom = top + 2 * kRowH + px(6);
    return out;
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

void GuiApp::DrawShortcuts(const Shortcut* keys, std::size_t count, const std::vector<std::string>& extra) {
    // Bottom right: the hint always; the panel above it when H opened it. Drawn last, over the screen.
    const float u = std::max(1.0f, UiScale());
    const auto px = [u](float v) { return static_cast<int>(std::lround(v * u)); };
    const int size = px(14);
    const int screenW = GetScreenWidth();
    const int screenH = GetScreenHeight();
    const char* hint = showShortcuts_ ? "H: hide shortcuts" : "H: shortcuts";
    const int hintW = MeasureText(hint, size);
    DrawText(hint, screenW - hintW - px(14), screenH - size - px(4), size, LIGHTGRAY);
    if (!showShortcuts_) return;
    std::vector<std::string> lines;
    lines.reserve(count + extra.size());
    for (std::size_t i = 0; i < count; ++i) lines.push_back(std::string(keys[i].label) + ": " + keys[i].what);
    for (const std::string& e : extra) lines.push_back(e);
    int widest = MeasureText("Shortcuts", size);
    for (const std::string& l : lines) widest = std::max(widest, MeasureText(l.c_str(), size));
    const int pad = px(10);
    const int lineH = size + px(5);
    const int w = std::min(widest + 2 * pad, screenW - px(28));
    const int h = 2 * pad + lineH * static_cast<int>(lines.size() + 1);
    const int x = screenW - w - px(14);
    const int y = std::max(px(8), screenH - size - px(12) - h);
    DrawRectangle(x, y, w, h, Color{ 22, 26, 34, 240 });
    DrawRectangleLines(x, y, w, h, Color{ 90, 100, 120, 255 });
    DrawText("Shortcuts", x + pad, y + pad, size, ORANGE);
    for (std::size_t i = 0; i < lines.size(); ++i) {
        DrawText(lines[i].c_str(), x + pad, y + pad + lineH * static_cast<int>(i + 1), size, RAYWHITE);
    }
}

float UiScale() {
    const float k = std::min(static_cast<float>(GetScreenWidth()) / 1280.0f, static_cast<float>(GetScreenHeight()) / 720.0f);
    return std::clamp(k, 1.0f, 3.0f);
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
    // A runner still going when the window closes: killed with its tree, its session marked cancelled (not left "running").
    if (inter_.process && inter_.process->Running()) FinishCancel();
    StopEstimates();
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
    showShortcuts_ = options_.smokeShortcuts;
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
        cameraIndex_ = options_.smokeSpin ? kPathCount : 0; // --gui-smoke-spin: the free camera
        RefreshPathChoices(); // the own path, when there is none, falls back to the free camera
        std::printf("[NOSP] gui smoke: menu -> %s -> S10 -> mix_1, %d frames, %s view\n", options_.smokeFeature.c_str(),
                    options_.smokeFrames, options_.smokeSplit ? "split" : "full");
        StartLoading();
    }
    if (!options_.smokeTab.empty()) {
        // --gui-smoke-tab KEY: the menu opens on that category, held for the grab, then the run ends.
        const int c = CategoryByKey(options_.smokeTab);
        if (c < 0) {
            std::fprintf(stderr, "[NOSP] gui: unknown --gui-smoke-tab %s (hidden, shadows, frame, lights, rays, "
                                 "structure, viewer, interactive)\n", options_.smokeTab.c_str());
            return 2;
        }
        tab_ = c;
        entrySel_ = 0;
        entryTop_ = 0;
        tabSmoke_ = true;
        tabSmokeStartS_ = GetTime();
    }
    if (!options_.smokeScreen.empty()) {
        // --gui-smoke-screen NAME: opens that interactive screen, held for the grab, then the run ends.
        OpenSmokeScreen(options_.smokeScreen);
        tabSmoke_ = true; // the same hold-then-exit rule as --gui-smoke-tab
        tabSmokeStartS_ = GetTime();
    }
    if (!options_.smokeMesh.empty()) {
        // --gui-smoke-mesh PATH --gui-smoke-idea ID: the dialog's answer is the path, then the training runs for real.
        SmokeStartTraining();
        trainSmoke_ = true;
    }
    shotAtS_ = GetTime() + (options_.smokeScreen == "open" ? 3.5 : (options_.smokeScreen == "idea" || options_.smokeScreen == "training") ? 4.0 : 1.0); // a session needs time to load; the estimates too
    const bool menuSmoke = options_.smokeMainMenuAfter > 0.0;
    smokeMenuStartS_ = GetTime();
    if (options_.smokeCycles > 0) {
        // --gui-smoke-cycles N [--gui-smoke-cycle-ids A,B,C]: rounds of open winner -> Main menu (SmokeCycleTick)
        const std::string ids = options_.smokeCycleIds.empty() ? std::string("149,169,164") : options_.smokeCycleIds;
        for (std::size_t start = 0; start <= ids.size();) {
            std::size_t end = ids.find(',', start);
            if (end == std::string::npos) end = ids.size();
            if (end > start) cycleIds_.push_back(ids.substr(start, end - start));
            start = end + 1;
        }
        for (const std::string& id : cycleIds_) {
            if (std::none_of(features_.begin(), features_.end(), [&](const features::FeatureInfo& f) { return f.id == id && f.built; })) {
                std::fprintf(stderr, "[NOSP] gui: --gui-smoke-cycle-ids: %s is not a built feature\n", id.c_str());
                return 2;
            }
        }
        cycleMenuS_ = GetTime();
    }
    const bool runSmoke = smoke || diagramSmoke_ || tabSmoke_ || trainSmoke_ || options_.smokeCycles > 0;
    while (!quit_ && !WindowShouldClose()) {
        // The menu and the interactive screens scale with the window (UiScale); the scene screens keep raygui's 18 px.
        const bool scaled = screen_ == Screen::Menu || screen_ == Screen::SessionStart || screen_ == Screen::PickMesh ||
                            screen_ == Screen::PickIdea || screen_ == Screen::Training || screen_ == Screen::LoadSession ||
                            screen_ == Screen::TrainingDeps;
        GuiSetStyle(DEFAULT, TEXT_SIZE, scaled ? static_cast<int>(std::lround(18.0f * UiScale())) : 18);
        if (IsKeyPressed(kShortcutsKey)) showShortcuts_ = !showShortcuts_;
        PumpBackground();
        if (confirm_ != Confirm::None) FrameConfirm(); // the screen under it waits (the runner and the console keep going)
        else switch (screen_) {
            case Screen::Menu: {
                bool runBunny = false;
                FrameMenu(runBunny);
                if (runBunny) {
                    const int rc = bunny_();
                    if (IsCursorHidden()) EnableCursor(); // left while the right button still held the mouse look
                    menuNote_ = rc == 0 ? std::string() : "The bunny viewer ended with code " + std::to_string(rc) + ".";
                }
                break;
            }
            case Screen::Options: FrameOptions(); break;
            case Screen::Loading: FrameLoading(); break;
            case Screen::Running: FrameRunning(); break;
            case Screen::SessionStart: FrameSessionStart(); break;
            case Screen::PickMesh: FramePickMesh(); break;
            case Screen::PickIdea: FramePickIdea(); break;
            case Screen::Training: FrameTraining(); break;
            case Screen::LoadSession: FrameLoadSession(); break;
            case Screen::TrainingDeps: FrameTrainingDeps(); break;
        }
        HandleMainMenuAsk();
        if (options_.smokeCycles > 0) SmokeCycleTick();
        else if (menuSmoke) SmokeMainMenuTick();
        else if (trainSmoke_) SmokeTrainTick();
        else if (!options_.smokeShot.empty()) MaybeTakeShot();
        if (diagramSmoke_ && diagramIndex_ < 0) smokeDone_ = true;
        // an export smoke (--gui-smoke-export) holds until its export has ended and been photographed
        const bool exportPending = !options_.smokeExportTo.empty() && (!inter_.smokeExportStarted || inter_.exportJob.valid() || !shotTaken_);
        if (tabSmoke_ && !menuSmoke && GetTime() - tabSmokeStartS_ >= (exportPending ? 60.0 : kTabHoldS)) smokeDone_ = true;
        if (runSmoke && (failed_ || smokeDone_)) break;
    }
    if (!runSmoke || smokeDone_) return 0;
    return failed_ ? 4 : 6; // a load error, or the window closed before the smoke run ended
}

void GuiApp::FrameMenu(bool& runBunny) {
    // Esc closes an open diagram first; the menu's own Esc quits.
    if (IsKeyPressed(kMenuKeys[kMenuQuit].key)) {
        if (diagramIndex_ >= 0) diagramIndex_ = -1;
        else quit_ = true;
    }
    UpdateDiagram();
    // While a diagram is open the buttons under it are not drawn, so no click or key reaches them.
    const bool overlay = diagramIndex_ >= 0;
    const int screenW = GetScreenWidth();
    const int screenH = GetScreenHeight();
    const float u = UiScale();
    const auto px = [u](float v) { return static_cast<int>(std::lround(v * u)); };
    const TabLayout tabs = LayoutTabs(screenW, px(kTabTop), u);
    const int entryRow = px(kEntryRow);
    const int descSize = px(18);
    const int descLines = static_cast<int>(WrapText(kCategories[tab_].description, screenW - px(80), descSize).size());
    const int listTop = tabs.bottom + px(10) + descLines * (descSize + 4) + px(14);
    const int quitY = screenH - px(100);
    const int listBottom = quitY - px(12);
    const std::size_t visibleRows = static_cast<std::size_t>(std::max(1, (listBottom - listTop) / entryRow));

    const auto selectCategory = [this](int c) {
        if (c == tab_) return;
        tab_ = c;
        entrySel_ = 0;
        entryTop_ = 0;
    };
    // Keyboard and mouse on the tabs: Left/Right (or Tab, Shift+Tab) change the category.
    if (!overlay) {
        const bool shift = IsKeyDown(KEY_LEFT_SHIFT) || IsKeyDown(KEY_RIGHT_SHIFT);
        if (IsKeyPressed(kMenuKeys[kMenuNext].key) || (IsKeyPressed(KEY_TAB) && !shift)) selectCategory((tab_ + 1) % kCategoryCount);
        if (IsKeyPressed(kMenuKeys[kMenuPrev].key) || (IsKeyPressed(KEY_TAB) && shift)) {
            selectCategory((tab_ + kCategoryCount - 1) % kCategoryCount);
        }
        if (IsMouseButtonPressed(MOUSE_BUTTON_LEFT)) {
            for (int c = 0; c < kCategoryCount; ++c) {
                if (CheckCollisionPointRec(GetMousePosition(), tabs.rect[static_cast<std::size_t>(c)])) selectCategory(c);
            }
        }
    }

    // The entries of the selected category, and the keyboard's and wheel's place in them (scrolled into view).
    const std::vector<int> entries = EntriesOf(features_, tab_);
    const std::size_t count = entries.size();
    if (!overlay && count > 0) {
        if (IsKeyPressed(kMenuKeys[kMenuDown].key)) entrySel_ = (entrySel_ + 1) % count;
        if (IsKeyPressed(kMenuKeys[kMenuUp].key)) entrySel_ = (entrySel_ + count - 1) % count;
        const float wheel = GetMouseWheelMove();
        if (wheel < 0.0f && entryTop_ + visibleRows < count) ++entryTop_;
        if (wheel > 0.0f && entryTop_ > 0) --entryTop_;
    }
    if (entrySel_ >= count) entrySel_ = 0;
    if (entrySel_ < entryTop_) entryTop_ = entrySel_;
    if (entrySel_ >= entryTop_ + visibleRows) entryTop_ = entrySel_ + 1 - visibleRows;
    if (count <= visibleRows) entryTop_ = 0;
    else if (entryTop_ + visibleRows > count) entryTop_ = count - visibleRows;

    std::size_t picked = kNone;
    if (!overlay && count > 0 && (IsKeyPressed(kMenuKeys[kMenuPick].key) || IsKeyPressed(KEY_KP_ENTER)) &&
        EntryReady(features_, entries[entrySel_])) {
        picked = entrySel_;
    }

    BeginDrawing();
    ClearBackground(kBackground);
    DrawText("NOSP: the scene winners, runnable", px(40), px(26), px(30), RAYWHITE);
    DrawText("Pick a category, then a method. From any screen, Main menu (top right) or Backspace stops all work and returns "
             "here. Here, Esc quits.", px(40), px(68), px(16), GRAY);

    // The tab row: exactly one tab is selected (highlighted); hovering lights the others.
    const Vector2 mouse = GetMousePosition();
    for (int c = 0; c < kCategoryCount; ++c) {
        const Rectangle r = tabs.rect[static_cast<std::size_t>(c)];
        const bool selected = c == tab_;
        const bool hover = !overlay && CheckCollisionPointRec(mouse, r);
        DrawRectangleRec(r, selected ? Color{ 58, 110, 176, 255 } : hover ? Color{ 44, 50, 62, 255 } : Color{ 28, 32, 40, 255 });
        DrawRectangleLinesEx(r, 1.0f, selected ? Color{ 130, 180, 240, 255 } : Color{ 60, 68, 85, 255 });
        const int textW = MeasureText(kCategories[c].label, tabs.size);
        DrawText(kCategories[c].label, static_cast<int>(r.x) + (static_cast<int>(r.width) - textW) / 2,
                 static_cast<int>(r.y) + (static_cast<int>(r.height) - tabs.size) / 2, tabs.size,
                 selected ? RAYWHITE : LIGHTGRAY);
    }
    DrawWrapped(kCategories[tab_].description, px(40), tabs.bottom + px(10), screenW - px(80), descSize, RAYWHITE);

    if (count == 0) DrawText("No method in this category yet.", px(40), listTop + px(4), px(18), GRAY);
    const std::size_t last = std::min(count, entryTop_ + visibleRows);
    for (std::size_t k = entryTop_; k < last; ++k) {
        const int e = entries[k];
        const int y = listTop + static_cast<int>(k - entryTop_) * entryRow;
        const bool bunny = e < 0;
        const bool enabled = EntryReady(features_, e);
        const std::string title = e == kBunnyEntry ? std::string(kBunnyTitle)
                                  : e == kInteractiveEntry ? std::string(kInteractiveTitle)
                                                           : features_[static_cast<std::size_t>(e)].title;
        const std::string summary = e == kBunnyEntry ? std::string(kBunnySummary)
                                    : e == kInteractiveEntry ? std::string(kInteractiveSummary)
                                                             : features_[static_cast<std::size_t>(e)].summary;
        const int buttonH = entryRow - px(8);
        if (!overlay && k == entrySel_) {
            DrawRectangleLinesEx(Rectangle{ static_cast<float>(px(36)), static_cast<float>(y - px(4)), static_cast<float>(px(428)),
                                            static_cast<float>(buttonH + px(8)) }, 2.0f, ORANGE);
        }
        GuiSetState(enabled ? STATE_NORMAL : STATE_DISABLED);
        if (!overlay && GuiButton(Slot(px(40), y, px(420), buttonH), title.c_str())) {
            entrySel_ = k;
            if (enabled) picked = k;
        }
        if (!bunny) {
            const std::size_t fi = static_cast<std::size_t>(e);
            GuiSetState(HasDiagram(fi) ? STATE_NORMAL : STATE_DISABLED);
            if (!overlay && GuiButton(Slot(px(470), y, px(110), buttonH), "Diagram") && HasDiagram(fi)) OpenDiagram(fi);
        }
        GuiSetState(STATE_NORMAL);
        // Two lines at 14 px fit one row (kEntryRow); a third line needs 12 px; still too long: three lines and "...".
        // The text takes the width right of the buttons (to the window's right margin), at the window's scale.
        {
            const int textX = px(600);
            const int textW = std::max(px(200), std::min(screenW - textX - px(40), px(900)));
            int size = px(14);
            std::vector<std::string> lines = WrapText(summary, textW, size);
            if (lines.size() > 2) {
                size = px(12);
                lines = WrapText(summary, textW, size);
            }
            if (lines.size() > 3) {
                lines.resize(3);
                lines[2] += "...";
            }
            const Color c = enabled ? RAYWHITE : GRAY;
            for (std::size_t li = 0; li < lines.size(); ++li)
                DrawText(lines[li].c_str(), textX, y + 1 + static_cast<int>(li) * (size + 3), size, c);
        }
    }

    if (!overlay && GuiButton(Slot(px(40), quitY, px(180), px(46)), "Quit")) quit_ = true;
    if (!menuNote_.empty()) DrawText(menuNote_.c_str(), px(240), quitY + px(4), px(16), ORANGE);
    if (!glReady_) {
        DrawText(TextFormat("OpenGL 4.3 helpers unavailable, the scene winners cannot load: %s", glError_.c_str()), px(240),
                 quitY + px(26), px(16), kRed);
    }
    DrawText("Left/Right or Tab: category   Up/Down: method   Enter: pick   Esc: quit", px(40), screenH - px(34), px(16), GRAY);
    if (!overlay) DrawShortcuts(kMenuKeys, kMenuKeyCount);
    DrawDiagram();
    EndDrawing();

    if (picked != kNone) {
        const int e = entries[picked];
        if (e == kBunnyEntry) runBunny = true;
        else if (e == kInteractiveEntry) EnterSessionStart();
        else EnterOptions(static_cast<std::size_t>(e));
    }
}

void GuiApp::EnterOptions(std::size_t featureIndex) {
    feature_ = featureIndex;
    ownFrames_ = 0;
    if (features_[feature_].ownScene) {
        // Its own path length comes from a fresh, unloaded feature: no scene is read for it here.
        if (const auto probe = features::MakeFeature(features_[feature_].id)) ownFrames_ = probe->OwnPathLength();
    }
    RefreshPathChoices();
    screen_ = Screen::Options;
}

void GuiApp::RefreshPathChoices() {
    const bool own = features_[feature_].ownScene;
    for (int i = 0; i < kPathCount; ++i) {
        const auto idx = static_cast<std::size_t>(i);
        if (own) {
            // Its own recorded path is entry 0. Most features learn their path's length only in Load, so an
            // unloaded probe reports 0: offer the entry anyway; after the load, a feature with no path falls back
            // to the free camera (164's table covers only its own 45-degree path: the free camera missed it).
            pathAvailable_[idx] = i == 0;
        } else {
            const std::string path = scene::CameraPathFilePath(kSceneNames[sceneIndex_], kPathNames[i]);
            pathAvailable_[idx] = !render::ResolveAssetPath(path).empty();
        }
    }
    pathAvailable_[kPathCount] = true;
    if (!pathAvailable_[static_cast<std::size_t>(cameraIndex_)]) cameraIndex_ = kPathCount;
}

void GuiApp::FrameOptions() {
    if (IsKeyPressed(kOptionsKeys[1].key)) {
        screen_ = Screen::Menu;
        return;
    }
    bool start = false;
    bool back = false;
    const features::FeatureInfo& method = features_[feature_];
    const bool own = method.ownScene;

    BeginDrawing();
    ClearBackground(kBackground);
    DrawText("Scene options", 40, 26, 30, RAYWHITE);
    DrawText(TextFormat("Method: %s", method.title.c_str()), 40, 66, 18, ORANGE);

    if (own) {
        DrawWrapped("This method loads its own scene (its own mesh or ray set): the scene size does not apply.", 40, 104,
                    240, 18, GRAY);
    } else {
        GuiGroupBox(Slot(40, 104, 240, 180), "Scene size");
        for (int i = 0; i < kSceneCount; ++i) {
            bool on = sceneIndex_ == i;
            GuiToggle(Slot(60, 140 + i * 44, 200, 34), kSceneNames[i], &on);
            if (on && sceneIndex_ != i) {
                sceneIndex_ = i;
                RefreshPathChoices();
            }
        }
    }

    GuiGroupBox(Slot(300, 104, 380, 480), "Camera");
    for (int i = 0; i <= kPathCount; ++i) {
        const bool isFree = i == kPathCount;
        if (own && !isFree && i != 0) continue; // an own-scene method has its own path (0) or the free camera
        const int row = own && isFree ? 1 : i;
        const bool available = pathAvailable_[static_cast<std::size_t>(i)];
        std::string text;
        if (isFree) text = "Free camera (WASD, right-drag to look)";
        else if (own) text = std::string(TextFormat("Its own recorded path (%zu frames)", ownFrames_));
        else text = std::string("Recorded path ") + kPathNames[i];
        bool on = cameraIndex_ == i;
        GuiSetState(available ? STATE_NORMAL : STATE_DISABLED);
        GuiToggle(Slot(320, 140 + row * 42, 340, 34), text.c_str(), &on);
        GuiSetState(STATE_NORMAL);
        if (on && available && cameraIndex_ != i) cameraIndex_ = i;
    }

    DrawWrapped("The chosen method and the plain pipeline draw the same camera side by side. The live panel shows "
                "both costs. Numbers are shown, not recorded.",
                720, 104, 520, 18, RAYWHITE);
    DrawWrapped(method.summary, 720, 200, 520, 18, GRAY);
    if (GuiButton(Slot(40, 628, 160, 44), "Back")) back = true;
    if (GuiButton(Slot(220, 628, 200, 44), "Start")) start = true;
    MainMenuControl();
    DrawShortcuts(kOptionsKeys, sizeof(kOptionsKeys) / sizeof(kOptionsKeys[0]));
    EndDrawing();
    if (mainMenuAsked_) return;

    if (back) screen_ = Screen::Menu;
    if (start) StartLoading();
}

void GuiApp::StartLoading() {
    const bool own = features_[feature_].ownScene;
    sceneName_ = own ? std::string("own") : std::string(kSceneNames[sceneIndex_]);
    freeCamera_ = cameraIndex_ == kPathCount;
    ownPath_ = own && cameraIndex_ == 0;
    if (ownPath_) {
        pathName_ = "own";
    } else {
        pathName_ = freeCamera_ ? std::string("mix_1") : std::string(kPathNames[cameraIndex_]); // free: start on mix_1
    }
    failed_ = false;
    cancel_ = false;
    loadError_.clear();
    loadFraction_ = 0.0f;
    loadStartS_ = GetTime();
    if (own) {
        // An own-scene method loads its own scene inside Load: the nine-mesh scene is not read.
        loadLabel_ = "Starting";
        scene_ = scene::WinnerScene{};
        stage_ = Stage::LoadChosen;
        screen_ = Screen::Loading;
        return;
    }
    loadLabel_ = "Reading the scene: its meshes, checksums, groups and the GPU layout";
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
    if (IsKeyPressed(kLoadingKeys[1].key)) {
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
    if (mainMenuAsked_) return; // the menu, not one more load step (HandleMainMenuAsk follows this frame)
    if (!failed_) StepLoading();
}

features::ProgressFn GuiApp::ProgressFor(float base, float span) {
    return [this, base, span](std::string_view label, float fraction) {
        loadLabel_.assign(label.data(), label.size());
        loadFraction_ = base + span * std::clamp(fraction, 0.0f, 1.0f);
        // --gui-smoke-cycles, mode 2: Main menu pressed while the method loads (it is honoured when Load returns)
        if (options_.smokeCycles > 0 && cycleInRound_ && cycleMode_ == 2) cycleLoadAsk_ = true;
        DrawLoadingScreen(); // the bar moves while a method loads (the loader runs on this thread); its Main menu is read too
        if (cycleLoadAsk_) mainMenuAsked_ = true;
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
            // The plain pipeline needs the nine-mesh scene: an own-scene method has no plain baseline here.
            stage_ = (method.id == "plain" || method.ownScene) ? Stage::ReadPath : Stage::LoadPlain;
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
            pathFrame_ = 0;
            if (method.ownScene) {
                if (ownPath_) {
                    pathSize_ = chosen_->OwnPathLength();
                    if (pathSize_ == 0 || !chosen_->CameraAt(0, camera_)) {
                        // No path of its own after all: the free camera, as if it had been picked.
                        ownPath_ = false;
                        freeCamera_ = true;
                        pathSize_ = 0;
                        camera_ = Camera3D{ Vector3{ 0.0f, 10.0f, 20.0f }, Vector3{ 0.0f, 0.0f, 0.0f },
                                            Vector3{ 0.0f, 1.0f, 0.0f }, 60.0f, CAMERA_PERSPECTIVE };
                    }
                } else {
                    // The free camera, from a fixed start (the method has no path to start from).
                    pathSize_ = 0;
                    camera_ = Camera3D{ Vector3{ 0.0f, 10.0f, 20.0f }, Vector3{ 0.0f, 0.0f, 0.0f },
                                        Vector3{ 0.0f, 1.0f, 0.0f }, 60.0f, CAMERA_PERSPECTIVE };
                }
            } else {
                if (!scene::ReadCameraPath(scene::CameraPathFilePath(sceneName_, pathName_), path_, error) || path_.empty()) {
                    FailLoading(error.empty() ? std::string("the camera path has no frames") : error);
                    return;
                }
                pathSize_ = path_.size();
                camera_ = features::PlainPipeline::PathCamera(path_[0]);
            }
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
    const std::string heading = features_[feature_].ownScene
                                    ? "Loading " + features_[feature_].title
                                    : "Loading scene " + sceneName_ + " with " + features_[feature_].title;
    DrawText(heading.c_str(), 40, 26, 26, RAYWHITE);
    DrawText(TextFormat("Elapsed %.1f s", GetTime() - loadStartS_), 40, 62, 16, GRAY);
    float value = std::clamp(loadFraction_, 0.0f, 1.0f);
    GuiProgressBar(Slot(40, 110, 880, 28), "", "", &value, 0.0f, 1.0f);
    DrawText(loadLabel_.c_str(), 40, 150, 18, RAYWHITE);
    bool back = false;
    MainMenuControl();
    if (failed_) {
        DrawWrapped(loadError_, 40, 200, 880, 18, kRed);
        back = GuiButton(Slot(40, 340, 160, 44), "Back");
    } else if (mainMenuAsked_) {
        // inside a method's Load (this screen is drawn from its progress callback): the step cannot stop half way
        DrawText("Main menu: the method ends this load step, then everything is released and the menu comes back.", 40, 200, 16,
                 ORANGE);
    } else if (cancel_) {
        DrawText("Cancelled: the scene read finishes first, then the menu comes back.", 40, 200, 16, ORANGE);
    } else {
        DrawText("Esc cancels. Main menu (Backspace) stops the load and goes to the main menu.", 40, 200, 16, GRAY);
    }
    DrawShortcuts(kLoadingKeys, sizeof(kLoadingKeys) / sizeof(kLoadingKeys[0]));
    EndDrawing();
    return back;
}

void GuiApp::EnterRunning() {
    screen_ = Screen::Running;
    runFrames_ = 0;
    avgChosenGpuUs_ = -1.0;
    avgBaseGpuUs_ = -1.0;
    debugView_ = options_.startDebugView && chosen_ && chosen_->DebugLegend() != nullptr;
    if (debugView_) chosen_->SetDebugView(true);
    split_ = options_.smokeSplit && plain_ != nullptr; // no plain pipeline (own scene): no split
    showPlain_ = false;
    fly_ = FlyCamera{}; // the free camera takes its angles from the scene's first camera
    if (mouseLook_) EnableCursor();
    mouseLook_ = false;
}

void GuiApp::ReleaseLoaded() {
    if (chosen_) chosen_->Unload();
    if (plain_) plain_->Unload();
    chosen_.reset();
    plain_.reset();
    scene_ = scene::WinnerScene{};
    path_.clear();
    ownPath_ = false;
    pathSize_ = 0;
    UnloadTargets();
    failed_ = false;
    features::dataroot::ClearActiveSession(); // back to the recorded run's files
}

// ---- Main menu from anywhere ------------------------------------------------------------------------

void GuiApp::MainMenuControl() {
    // Top right, the same place on every screen but the menu; drawn inside the screen's frame. Not over an open diagram
    // (a click there closes the diagram); the key works always.
    if (IsKeyPressed(kMainMenuKey)) mainMenuAsked_ = true;
    if (diagramIndex_ >= 0) return;
    const float u = std::max(1.0f, UiScale());
    const auto px = [u](float v) { return static_cast<int>(std::lround(v * u)); };
    const int w = px(150);
    const int h = px(36);
    const int size = GuiGetStyle(DEFAULT, TEXT_SIZE);
    GuiSetStyle(DEFAULT, TEXT_SIZE, px(16));
    if (GuiButton(Slot(GetScreenWidth() - w - px(14), px(12), w, h), "Main menu")) mainMenuAsked_ = true;
    GuiSetStyle(DEFAULT, TEXT_SIZE, size);
}

bool GuiApp::ExportControl() {
    // Under Main menu, same size; only for a session (a recorded winner has nothing of the user's to export).
    if (diagramIndex_ >= 0 || !features::dataroot::HasActiveSession()) return false;
    const float u = std::max(1.0f, UiScale());
    const auto px = [u](float v) { return static_cast<int>(std::lround(v * u)); };
    const int w = px(150);
    const int h = px(36);
    const int size = GuiGetStyle(DEFAULT, TEXT_SIZE);
    GuiSetStyle(DEFAULT, TEXT_SIZE, px(16));
    GuiSetState(inter_.exportJob.valid() ? STATE_DISABLED : STATE_NORMAL);
    const bool pressed = GuiButton(Slot(GetScreenWidth() - w - px(14), px(12) + h + px(8), w, h), "Export model");
    GuiSetState(STATE_NORMAL);
    GuiSetStyle(DEFAULT, TEXT_SIZE, size);
    return pressed && !inter_.exportJob.valid();
}

void GuiApp::HandleMainMenuAsk() {
    if (!mainMenuAsked_) return;
    mainMenuAsked_ = false;
    if (screen_ == Screen::Menu || confirm_ != Confirm::None) return;
    if (inter_.process && !inter_.cancelling) {
        confirm_ = Confirm::Training;
        return;
    }
    if (inter_.depsProcess) {
        confirm_ = Confirm::Deps;
        return;
    }
    GoToMainMenu(false);
}

void GuiApp::FrameConfirm() {
    // One question, drawn instead of the screen; Enter = the first answer, Esc = stay.
    const bool training = confirm_ == Confirm::Training;
    const bool removing = inter_.depsRemoving;
    const float u = std::max(1.0f, UiScale());
    const auto px = [u](float v) { return static_cast<int>(std::lround(v * u)); };
    const int screenW = GetScreenWidth();
    const int screenH = GetScreenHeight();
    const int boxW = std::min(screenW - px(40), px(760));
    const int boxH = px(training ? 230.0f : 250.0f);
    const int x = (screenW - boxW) / 2;
    const int y = (screenH - boxH) / 2;
    const std::string title = training ? "Stop training and go to the main menu?" : removing ? "Stop the removal?" : "Stop the install?";
    const std::string text =
        training ? "Idea " + inter_.ideaId + " is training on " + inter_.meshLabel +
                       ". Yes stops the runner and its tools; the session is kept, marked cancelled. No stays here."
        : removing ? "The training dependencies are being removed in their console window. Stop it now, or let it finish in "
                     "its window and go to the main menu anyway."
                   : "The training dependencies are still installing in their console window (pip install). Stop it now (it "
                     "can be started again later), or let it finish in its window and go to the main menu anyway.";
    int answer = -1;
    BeginDrawing();
    ClearBackground(kDim);
    DrawRectangle(x, y, boxW, boxH, Color{ 28, 32, 40, 255 });
    DrawRectangleLinesEx(Rectangle{ static_cast<float>(x), static_cast<float>(y), static_cast<float>(boxW), static_cast<float>(boxH) },
                         2.0f, ORANGE);
    DrawText(title.c_str(), x + px(24), y + px(22), px(24), RAYWHITE);
    DrawWrapped(text, x + px(24), y + px(62), boxW - px(48), px(18), LIGHTGRAY);
    const int by = y + boxH - px(66);
    const int size = GuiGetStyle(DEFAULT, TEXT_SIZE);
    GuiSetStyle(DEFAULT, TEXT_SIZE, px(18));
    if (training) {
        if (GuiButton(Slot(x + px(24), by, px(160), px(44)), "Yes")) answer = 0;
        if (GuiButton(Slot(x + px(204), by, px(160), px(44)), "No")) answer = 2;
    } else {
        if (GuiButton(Slot(x + px(24), by, px(220), px(44)), removing ? "Stop the removal" : "Stop the install")) answer = 0;
        if (GuiButton(Slot(x + px(264), by, px(220), px(44)), "Keep it running")) answer = 1;
        if (GuiButton(Slot(x + px(504), by, px(180), px(44)), "Stay here")) answer = 2;
    }
    GuiSetStyle(DEFAULT, TEXT_SIZE, size);
    DrawText("Enter: the first answer   Esc: stay here", x + px(24), y + boxH + px(10), px(14), GRAY);
    EndDrawing();
    if (IsKeyPressed(KEY_ENTER) || IsKeyPressed(KEY_KP_ENTER)) answer = 0;
    if (IsKeyPressed(KEY_ESCAPE)) answer = 2;
    if (answer >= 0) AnswerConfirm(answer);
}

void GuiApp::AnswerConfirm(int choice) {
    const Confirm asked = confirm_;
    confirm_ = Confirm::None;
    if (choice == 2) return; // stay
    if (asked == Confirm::Training) {
        CancelTraining(); // CTRL_BREAK now; PumpBackground kills the tree 3 s later if it is still running
        menuNote_ = "Training stopped: its session is kept, marked cancelled.";
        if (inter_.depsProcess) {
            confirm_ = Confirm::Deps; // the install is the next question
            return;
        }
        GoToMainMenu(false);
        return;
    }
    GoToMainMenu(choice == 0);
}

void GuiApp::GoToMainMenu(bool stopDeps) {
    InteractiveState& s = inter_;
    if (s.process && !s.cancelling) {
        CancelTraining();
        menuNote_ = "Training stopped: its session is kept, marked cancelled.";
    }
    StopEstimates();
    if (s.depsProcess) {
        if (stopDeps) StopDepsInstaller();
        else if (menuNote_.empty()) menuNote_ = "The training dependencies keep installing in their console window.";
    }
    // A scene read still going: kept aside and dropped when it finishes (a std::async future would block here).
    if (sceneFuture_.valid()) abandonedLoads_.push_back(std::move(sceneFuture_));
    ReleaseLoaded(); // the features' Unload (GPU buffers, textures, networks), the render targets, the active session
    cancel_ = false;
    loadError_.clear();
    loadFraction_ = 0.0f;
    stage_ = Stage::WaitScene;
    if (mouseLook_ || IsCursorHidden()) EnableCursor();
    mouseLook_ = false;
    diagramIndex_ = -1;
    showPlain_ = false;
    split_ = false;
    debugView_ = false;
    runFrames_ = 0;
    // Interactive: the picks start over; finished estimates stay (a cache of answers, no process); a cancelling runner
    // keeps its folder until PumpBackground ends it.
    s.meshes.clear();
    s.meshSel = -1;
    s.meshPath.clear();
    s.meshLabel.clear();
    s.meshTriangles = 0;
    s.meshError.clear();
    s.ideaSel = -1;
    s.sessions.clear();
    s.sessionSel = -1;
    s.sessionTop = 0;
    s.loadNote.clear();
    s.baseCands.clear();
    s.baseSel = -1;
    s.depsConfirmRemove = false;
    screen_ = Screen::Menu;
    std::printf("[NOSP] gui: main menu: all work stopped (runner %s, %zu estimate jobs, install %s)\n",
                s.process ? "stopping" : "none", s.estJobs.size(), s.depsProcess ? "left running" : s.depsState == "stopped" ? "stopped" : "none");
}

void GuiApp::PumpBackground() {
    // The cancel's 3 s: CTRL_BREAK first, then the tree is killed; on any screen (the menu too, after Main menu).
    InteractiveState& s = inter_;
    if (s.cancelling && (!s.process || !s.process->Running() || GetTime() - s.cancelSentS >= 3.0)) FinishCancel();
    PollExport(); // an export's worker: its one-line result once it is done
    for (std::size_t i = 0; i < abandonedLoads_.size();) {
        if (abandonedLoads_[i].wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
            abandonedLoads_.erase(abandonedLoads_.begin() + static_cast<std::ptrdiff_t>(i)); // its scene's memory goes with it
        } else {
            ++i;
        }
    }
}

void GuiApp::SmokeMainMenuTick() {
    // --gui-smoke-main-menu-after S [--gui-smoke-confirm yes|no|keep] [--gui-smoke-shot BASE]: shots <base>_before.png (the
    // screen with its button), <base>_confirm.png (when one opens) and <base>_menu.png, then a line of what is still running.
    const double now = GetTime();
    std::string base = options_.smokeShot.empty() ? std::string("smoke_main_menu") : options_.smokeShot;
    if (base.size() > 4 && base.compare(base.size() - 4, 4, ".png") == 0) base.resize(base.size() - 4);
    const auto shot = [&](const char* tag) {
        const std::string name = base + "_" + tag + ".png";
        TakeScreenshot(name.c_str());
        std::printf("[NOSP] smoke: screenshot %s\n", name.c_str());
    };
    if (!smokeMenuPressed_) {
        if (now - smokeMenuStartS_ < options_.smokeMainMenuAfter) return;
        if (screen_ == Screen::Menu) {
            std::printf("[NOSP] smoke: main menu: nothing to leave (already at the menu)\n");
            failed_ = true;
            return;
        }
        shot("before");
        std::printf("[NOSP] smoke: Main menu pressed at t = %.1f s on screen %d (runner %s, %zu estimate jobs, install %s)\n",
                    now - smokeMenuStartS_, static_cast<int>(screen_), inter_.process ? "running" : "none", inter_.estJobs.size(),
                    inter_.depsProcess ? "running" : "none");
        if (inter_.depsProcess) std::printf("[NOSP] smoke: install console pid %lu\n", inter_.depsProcess->Pid());
        if (inter_.process) std::printf("[NOSP] smoke: runner pid %lu, session %s\n", inter_.process->Pid(), inter_.outDir.c_str());
        mainMenuAsked_ = true; // handled after the next frame, as a click would be
        smokeMenuPressed_ = true;
        smokeMenuAtS_ = now;
        return;
    }
    if (confirm_ != Confirm::None) {
        if (!smokeConfirmShot_) {
            if (now - smokeMenuAtS_ < 0.5) return; // a few frames of the dialog first
            shot("confirm");
            smokeConfirmShot_ = true;
            return;
        }
        const int answer = options_.smokeConfirm == "no" ? 2 : options_.smokeConfirm == "keep" ? 1 : 0;
        std::printf("[NOSP] smoke: confirm answered %s\n", options_.smokeConfirm.c_str());
        AnswerConfirm(answer);
        smokeMenuAtS_ = now;
        return;
    }
    if (smokeDone_) return;
    if (screen_ != Screen::Menu) {
        if (options_.smokeConfirm == "no" && now - smokeMenuAtS_ >= 1.5) {
            shot("stayed");
            std::printf("[NOSP] smoke: main menu: stayed on screen %d, runner %s\n", static_cast<int>(screen_),
                        inter_.process ? "running" : "none");
            smokeDone_ = true;
        } else if (now - smokeMenuAtS_ > 15.0) {
            std::printf("[NOSP] smoke: main menu: still not at the menu after 15 s\n");
            failed_ = true;
        }
        return;
    }
    if (inter_.process) { // the runner gets 3 s after CTRL_BREAK, then its tree is killed
        if (now - smokeMenuAtS_ > 15.0) {
            std::printf("[NOSP] smoke: main menu: the runner still runs 15 s later\n");
            failed_ = true;
        }
        return;
    }
    if (now - smokeMenuAtS_ < 1.0) return;
    shot("menu");
    std::string status = "none";
    if (!inter_.outDir.empty()) {
        features::dataroot::Session ses;
        std::string error;
        status = features::dataroot::ReadSession(inter_.outDir, ses, error) ? ses.status : "unreadable (" + error + ")";
    }
    std::printf("[NOSP] smoke: main menu: at the menu; runner none, session status %s, %zu estimate jobs, install %s, "
                "active session %s, scene %s\n",
                status.c_str(), inter_.estJobs.size(),
                inter_.depsProcess ? "running" : inter_.depsState.empty() ? "none" : inter_.depsState.c_str(),
                features::dataroot::ActiveSession().root.empty() ? "none" : features::dataroot::ActiveSession().root.c_str(),
                chosen_ ? "loaded" : "unloaded");
    smokeDone_ = true;
}

void GuiApp::SmokeCycleTick() {
    // Round r opens cycleIds_[r % n] (S10, its first path) and leaves it with Main menu: mode 0 after 60 running frames,
    // mode 1 at the loading screen's first frame (the scene read still going), mode 2 while the method loads. After each
    // round, at the menu for 1 s with no scene read left, the process's private and GPU memory are printed.
    const double now = GetTime();
    const auto memoryLine = [&](const char* what) {
        double priv = -1.0, gpu = -1.0;
        QueryProcessMemory(priv, gpu);
        std::printf("[NOSP] smoke cycle %d %s: private %.0f MB, GPU %.0f MB\n", cycleRound_, what, priv, gpu);
        std::fflush(stdout);
    };
    if (!cycleInRound_) {
        if (screen_ != Screen::Menu || now - cycleMenuS_ < 1.0 || !abandonedLoads_.empty()) return;
        memoryLine(cycleRound_ == 0 ? "at start (menu)" : "back at the menu");
        if (cycleRound_ >= options_.smokeCycles) {
            smokeDone_ = true;
            return;
        }
        const std::string& id = cycleIds_[static_cast<std::size_t>(cycleRound_) % cycleIds_.size()];
        cycleMode_ = cycleRound_ % 3;
        const auto it = std::find_if(features_.begin(), features_.end(), [&](const features::FeatureInfo& f) { return f.id == id; });
        static constexpr const char* kModes[] = { "after 60 running frames", "during the scene read", "during the method's load" };
        std::printf("[NOSP] smoke cycle %d: open %s, leave %s\n", cycleRound_ + 1, id.c_str(), kModes[cycleMode_]);
        EnterOptions(static_cast<std::size_t>(it - features_.begin()));
        sceneIndex_ = 0;
        cameraIndex_ = 0;
        RefreshPathChoices();
        StartLoading();
        cycleInRound_ = true;
        cycleLoadAsk_ = false;
        return;
    }
    if (screen_ == Screen::Menu) {
        cycleInRound_ = false;
        cycleLoadAsk_ = false;
        cycleMenuS_ = now;
        ++cycleRound_;
        return;
    }
    if (failed_) {
        std::printf("[NOSP] smoke cycle %d: the load failed: %s\n", cycleRound_ + 1, loadError_.c_str());
        return; // failed_ ends the run (rc 4)
    }
    const bool leave = (cycleMode_ == 0 && screen_ == Screen::Running && runFrames_ >= 60) ||
                       (cycleMode_ == 1 && screen_ == Screen::Loading) ||
                       (cycleMode_ == 2 && screen_ == Screen::Running); // a method that reported no progress: leave once it runs
    if (leave) mainMenuAsked_ = true;
}

} // namespace nosp::ui
