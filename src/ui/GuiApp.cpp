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

TabLayout LayoutTabs(int width, int top) {
    constexpr int kGap = 6;
    constexpr int kPad = 14;
    constexpr int kRowH = 40;
    constexpr int kLeft = 40;
    const int avail = width - 2 * kLeft;
    const auto tabWidth = [](int i, int size) { return MeasureText(kCategories[i].label, size) + 2 * kPad; };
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
    for (const int size : { 18, 16, 14 }) {
        if (rowWidth(0, kCategoryCount, size) <= avail) {
            out.size = size;
            place(0, kCategoryCount, size, top);
            out.bottom = top + kRowH;
            return out;
        }
    }
    const int split = (kCategoryCount + 1) / 2;
    out.size = 14;
    for (const int size : { 16, 14 }) {
        if (rowWidth(0, split, size) <= avail && rowWidth(split, kCategoryCount, size) <= avail) {
            out.size = size;
            break;
        }
    }
    place(0, split, out.size, top);
    place(split, kCategoryCount, out.size, top + kRowH + 6);
    out.bottom = top + 2 * kRowH + 6;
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
        cameraIndex_ = 0;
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
    shotAtS_ = GetTime() + (options_.smokeScreen == "open" ? 3.5 : options_.smokeScreen == "idea" ? 4.0 : 1.0); // a session needs time to load; the estimates too
    const bool runSmoke = smoke || diagramSmoke_ || tabSmoke_ || trainSmoke_;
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
            case Screen::SessionStart: FrameSessionStart(); break;
            case Screen::PickMesh: FramePickMesh(); break;
            case Screen::PickIdea: FramePickIdea(); break;
            case Screen::Training: FrameTraining(); break;
            case Screen::LoadSession: FrameLoadSession(); break;
        }
        if (trainSmoke_) SmokeTrainTick();
        else if (!options_.smokeShot.empty()) MaybeTakeShot();
        if (diagramSmoke_ && diagramIndex_ < 0) smokeDone_ = true;
        if (tabSmoke_ && GetTime() - tabSmokeStartS_ >= kTabHoldS) smokeDone_ = true;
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
    // While a diagram is open the buttons under it are not drawn, so no click or key reaches them.
    const bool overlay = diagramIndex_ >= 0;
    const int screenW = GetScreenWidth();
    const int screenH = GetScreenHeight();
    const TabLayout tabs = LayoutTabs(screenW, kTabTop);
    const int listTop = tabs.bottom + 46;
    const int quitY = screenH - 100;
    const int listBottom = quitY - 12;
    const std::size_t visibleRows = static_cast<std::size_t>(std::max(1, (listBottom - listTop) / kEntryRow));

    const auto selectCategory = [this](int c) {
        if (c == tab_) return;
        tab_ = c;
        entrySel_ = 0;
        entryTop_ = 0;
    };
    // Keyboard and mouse on the tabs: Left/Right (or Tab, Shift+Tab) change the category.
    if (!overlay) {
        const bool shift = IsKeyDown(KEY_LEFT_SHIFT) || IsKeyDown(KEY_RIGHT_SHIFT);
        if (IsKeyPressed(KEY_RIGHT) || (IsKeyPressed(KEY_TAB) && !shift)) selectCategory((tab_ + 1) % kCategoryCount);
        if (IsKeyPressed(KEY_LEFT) || (IsKeyPressed(KEY_TAB) && shift)) {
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
        if (IsKeyPressed(KEY_DOWN)) entrySel_ = (entrySel_ + 1) % count;
        if (IsKeyPressed(KEY_UP)) entrySel_ = (entrySel_ + count - 1) % count;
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
    if (!overlay && count > 0 && (IsKeyPressed(KEY_ENTER) || IsKeyPressed(KEY_KP_ENTER)) &&
        EntryReady(features_, entries[entrySel_])) {
        picked = entrySel_;
    }

    BeginDrawing();
    ClearBackground(kBackground);
    DrawText("NOSP: the scene winners, runnable", 40, 26, 30, RAYWHITE);
    DrawText("Pick a category, then a method. Inside a scene, Esc returns here. Here, Esc quits.", 40, 68, 16, GRAY);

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
    DrawWrapped(kCategories[tab_].description, 40, tabs.bottom + 10, screenW - 80, 18, RAYWHITE);

    if (count == 0) DrawText("No method in this category yet.", 40, listTop + 4, 18, GRAY);
    const std::size_t last = std::min(count, entryTop_ + visibleRows);
    for (std::size_t k = entryTop_; k < last; ++k) {
        const int e = entries[k];
        const int y = listTop + static_cast<int>(k - entryTop_) * kEntryRow;
        const bool bunny = e < 0;
        const bool enabled = EntryReady(features_, e);
        const std::string title = e == kBunnyEntry ? std::string(kBunnyTitle)
                                  : e == kInteractiveEntry ? std::string(kInteractiveTitle)
                                                           : features_[static_cast<std::size_t>(e)].title;
        const std::string summary = e == kBunnyEntry ? std::string(kBunnySummary)
                                    : e == kInteractiveEntry ? std::string(kInteractiveSummary)
                                                             : features_[static_cast<std::size_t>(e)].summary;
        if (!overlay && k == entrySel_) DrawRectangleLinesEx(Rectangle{ 36.0f, y - 4.0f, 428.0f, 54.0f }, 2.0f, ORANGE);
        GuiSetState(enabled ? STATE_NORMAL : STATE_DISABLED);
        if (!overlay && GuiButton(Slot(40, y, 420, 46), title.c_str())) {
            entrySel_ = k;
            if (enabled) picked = k;
        }
        if (!bunny) {
            const std::size_t fi = static_cast<std::size_t>(e);
            GuiSetState(HasDiagram(fi) ? STATE_NORMAL : STATE_DISABLED);
            if (!overlay && GuiButton(Slot(470, y, 110, 46), "Diagram") && HasDiagram(fi)) OpenDiagram(fi);
        }
        GuiSetState(STATE_NORMAL);
        // Two lines at 14 px fit one row (kEntryRow); a third line needs 12 px; still too long: three lines and "...".
        {
            int size = 14;
            std::vector<std::string> lines = WrapText(summary, 640, size);
            if (lines.size() > 2) {
                size = 12;
                lines = WrapText(summary, 640, size);
            }
            if (lines.size() > 3) {
                lines.resize(3);
                lines[2] += "...";
            }
            const Color c = enabled ? RAYWHITE : GRAY;
            for (std::size_t li = 0; li < lines.size(); ++li)
                DrawText(lines[li].c_str(), 600, y + 1 + static_cast<int>(li) * (size + 3), size, c);
        }
    }

    if (!overlay && GuiButton(Slot(40, quitY, 180, 46), "Quit")) quit_ = true;
    if (!menuNote_.empty()) DrawText(menuNote_.c_str(), 240, quitY + 4, 16, ORANGE);
    if (!glReady_) {
        DrawText(TextFormat("OpenGL 4.3 helpers unavailable, the scene winners cannot load: %s", glError_.c_str()), 240,
                 quitY + 26, 16, kRed);
    }
    DrawText("Left/Right or Tab: category   Up/Down: method   Enter: pick   Esc: quit", 40, screenH - 34, 16, GRAY);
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
    if (IsKeyPressed(KEY_ESCAPE)) {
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
        if (isFree) text = "Free camera (WASD and mouse)";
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
    EndDrawing();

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
    loadLabel_ = "Reading the scene: nine meshes, checksums, groups and the GPU layout";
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
    debugView_ = options_.startDebugView && chosen_ && chosen_->DebugLegend() != nullptr;
    if (debugView_) chosen_->SetDebugView(true);
    split_ = options_.smokeSplit && plain_ != nullptr; // no plain pipeline (own scene): no split
    showPlain_ = false;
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

} // namespace nosp::ui
